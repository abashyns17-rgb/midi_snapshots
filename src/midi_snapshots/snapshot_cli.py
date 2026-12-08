#!/usr/bin/env python3
"""
Command-line interface for Snapshot MIDI Engine
Lists ports, shows saved sessions and plays them without the GUI
"""

import argparse
import heapq
import itertools
import json
import sys
import threading
import time

import mido

from . import midi_monitor
from . import midi_oneshots
from .engine_core import SnapshotEngine, default_session, summarize_command
from .midi_io import MidiIO
from .timecode_generator import TimecodeGenerator, TimecodeGeneratorConfig


class Scheduler:
    """Stand-in for the Tk root: provides after() and after_cancel()"""

    def __init__(self):
        self._queue = []
        self._cancelled = set()
        self._ids = itertools.count(1)

    def after(self, delay_ms, func, *args):
        after_id = next(self._ids)
        due = time.perf_counter() + delay_ms / 1000
        heapq.heappush(self._queue, (due, after_id, func, args))
        return after_id

    def after_cancel(self, after_id):
        self._cancelled.add(after_id)

    def run_while(self, condition):
        while condition() and self._queue:
            wait = self._queue[0][0] - time.perf_counter()
            if wait > 0:
                time.sleep(min(wait, 0.001))
                continue
            _, after_id, func, args = heapq.heappop(self._queue)
            if after_id not in self._cancelled:
                func(*args)


class Timing:
    """Times each session message: when due, when sent, when heard on the listen port"""

    def __init__(self, out, engine=None):
        self.engine = engine
        self.out = out
        self.due = None  # set only while a session event is running
        self.pending = []  # (message, due) waiting to be heard
        self.lock = threading.Lock()
        self.began = None
        if engine:
            self._run_event = engine._run_event
            engine._run_event = self.run_event

    def run_event(self, idx):
        offset = float(self.engine.session["events"][idx].get("time", 0.0))
        self.due = self.engine.start_time + offset
        if self.began is None:
            self.began = self.engine.start_time
        try:
            self._run_event(idx)
        finally:
            self.due = None

    def send(self, msg):
        due = self.due
        if due is not None:
            # Recorded before sending: a loopback can answer immediately
            with self.lock:
                self.pending.append((msg, due))
            self.report("SENT ", msg, due)
        self.out.send(msg)

    def receive(self, msg):
        with self.lock:
            for i, (sent, due) in enumerate(self.pending):
                if sent == msg:
                    del self.pending[i]
                    break
            else:
                return
        self.report("HEARD", msg, due)

    def report(self, label, msg, due):
        now = time.perf_counter()
        print(f"{label} at {now - self.began:9.4f}s  due {due - self.began:9.4f}s  "
              f"late {(now - due) * 1000:7.2f}ms  {msg.hex()}", flush=True)

    def close(self):
        self.out.close()


def player_status(engine, scheduler, interval):
    """Print player and timecode state now and then every interval seconds"""
    duration = engine.get_duration()
    elapsed = min(duration, time.perf_counter() - engine.start_time)
    generator = engine.timecode_generator
    tc = "running" if generator.is_running else "stopped"
    if generator.timecode:
        tc += f" {generator.get_current_timecode()}"
    print(f"STATUS player={engine.state} repeat={engine.current_repeat + 1}/{engine.get_repeats()} "
          f"elapsed={elapsed:.2f}/{duration:.2f}s tc={tc}", flush=True)
    scheduler.after(int(interval * 1000), player_status, engine, scheduler, interval)


def load_session(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise ValueError("not a session file (no 'events' list)")
    return {**default_session(), **data}


def find_port(wanted, names, kind="output"):
    """Match a port by list number, exact name or unique part of the name"""
    if wanted in names:
        return wanted
    if wanted.isdigit() and int(wanted) < len(names):
        return names[int(wanted)]
    matches = [n for n in names if wanted.lower() in n.lower()]
    if len(matches) == 1:
        return matches[0]
    problem = "matches several" if matches else "matches no"
    raise ValueError(f"'{wanted}' {problem} {kind} ports (see: midi-snapshots ports)")


def cmd_ports(args):
    midi = MidiIO()
    for title, names in (("Outputs", midi.list_outputs()), ("Inputs", midi.list_inputs())):
        print(f"{title}:")
        for i, name in enumerate(names):
            print(f"  {i}: {name}")
        if not names:
            print("  (none)")


def cmd_show(args):
    session = load_session(args.session)
    print(f"Cycle: {session['cycle_duration']}s  Repeats: {session['repeats']}")
    for evt in sorted(session["events"], key=lambda e: float(e.get("time", 0.0))):
        print(f"{float(evt.get('time', 0.0)):8.3f}s  {evt.get('name', '')}")
        for cmd in evt.get("commands", []):
            print(f"           {summarize_command(cmd)}")


def cmd_play(args):
    session = load_session(args.session)
    midi = MidiIO()
    if not args.dry_run:
        if args.port is None:
            raise ValueError("give an output with --port, or use --dry-run")
        # Opened directly: MidiIO.open_output reports errors in a Tk dialog
        midi.out = mido.open_output(find_port(args.port, midi.list_outputs()))

    scheduler = Scheduler()
    engine = SnapshotEngine(scheduler, midi, lambda text: print(text, flush=True))
    engine.session = session
    engine.timecode_generator = TimecodeGenerator(midi)
    timing = listener = None
    if args.listen is not None:
        if args.dry_run:
            raise ValueError("--listen needs a real output, not --dry-run")
        name = find_port(args.listen, midi.list_inputs(), "input")
        timing = midi.out = Timing(midi.out, engine)
        listener = mido.open_input(name, callback=timing.receive)
        time.sleep(0.2)  # the first message can be lost without this
    if args.duration is not None:
        engine.set_duration(args.duration)
    if args.repeats is not None:
        engine.set_repeats(args.repeats)

    try:
        engine.start()
        if args.status:
            player_status(engine, scheduler, args.status)
        scheduler.run_while(lambda: engine.state == "running")
        if timing:
            time.sleep(0.5)  # allow the last messages to arrive
            print(f"Not heard: {len(timing.pending)}")
        if args.status:
            print("STATUS player=finished", flush=True)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        engine.stop()
        engine.timecode_generator.stop()
        midi.all_notes_off()
        midi.close_output()
        if listener:
            # Closing while messages are still arriving can hang the driver
            time.sleep(0.2)
            listener.close()


def send_timed(timeline, send, timing=None):
    """Send (offset, message) pairs on schedule; release held notes if interrupted"""
    held = {}
    began = time.perf_counter()
    if timing:
        timing.began = began
    try:
        for offset, message in sorted(timeline, key=lambda item: item[0]):
            due = began + offset
            while (wait := due - time.perf_counter()) > 0:
                time.sleep(min(wait, 0.001))
            if timing:
                timing.due = due
            send(message)
            if message.type == "note_on":
                held[message.channel, message.note] = True
            elif message.type == "note_off":
                held.pop((message.channel, message.note), None)
    except KeyboardInterrupt:
        for channel, note in held:
            send(mido.Message("note_off", channel=channel, note=note))
        raise


def cmd_send(args):
    timeline = args.build(args)
    if args.dry_run:
        for offset, message in timeline:
            print(f"{offset:9.4f}s  {message.hex()}  {message}")
        return
    if args.port is None:
        raise ValueError("give an output with --port, or use --dry-run")
    midi = MidiIO()
    port_name = find_port(args.port, midi.list_outputs())
    listen_name = (None if args.listen is None
                   else find_port(args.listen, midi.list_inputs(), "input"))
    out = mido.open_output(port_name)
    timing = listener = None
    try:
        if listen_name:
            timing = Timing(out)
            listener = mido.open_input(listen_name, callback=timing.receive)
            time.sleep(0.2)  # the first message can be lost without this
            send_timed(timeline, timing.send, timing)
            time.sleep(0.5)  # allow the last messages to arrive
            print(f"Not heard: {len(timing.pending)}")
        else:
            send_timed(timeline, out.send)
            print(f"Sent {len(timeline)} message(s) to {port_name}")
    finally:
        out.close()
        if listener:
            time.sleep(0.2)  # closing while messages arrive can hang the driver
            listener.close()
    if timing and timing.pending:
        sys.exit(1)


def cmd_timecode(args):
    drop_frame = args.fps.endswith("df")
    fps = float(args.fps.removesuffix("df"))
    start = TimecodeGeneratorConfig.normalize_start_timecode(args.start, drop_frame)
    midi = MidiIO()
    generator = TimecodeGenerator(midi)
    generator.configure(fps, drop_frame, start)  # rejects a bad start time
    port_name = find_port(args.port, midi.list_outputs())
    midi.out = mido.open_output(port_name)
    length = f"for {args.time}s" if args.time else "until Ctrl+C"
    print(f"Timecode {args.fps} fps from {start} to {port_name}, {length}", flush=True)
    try:
        generator.start()
        began = time.perf_counter()
        while args.time is None or time.perf_counter() - began < args.time:
            time.sleep(0.05)
            print(f"\r{generator.get_current_timecode()}", end="", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        generator.stop()
        midi.close_output()
        print(f"\nStopped at {generator.get_current_timecode()}")


def cmd_monitor(args):
    midi_monitor.run(find_port(args.port, MidiIO().list_inputs(), "input"),
                     args.all, args.status, args.time)


def main():
    parser = argparse.ArgumentParser(prog="midi-snapshots", description="Snapshot MIDI Engine command line")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ports", help="list MIDI ports").set_defaults(func=cmd_ports)

    show = sub.add_parser("show", help="print the timeline of a session")
    show.add_argument("session", help="session JSON file")
    show.set_defaults(func=cmd_show)

    play = sub.add_parser("play", help="play a session")
    play.add_argument("session", help="session JSON file")
    play.add_argument("-p", "--port", help="output port: number or name")
    play.add_argument("-r", "--repeats", type=int, help="override repeat count")
    play.add_argument("-d", "--duration", type=float, help="override cycle length in seconds")
    play.add_argument("-l", "--listen", help="input port to time messages on, e.g. the same loopback")
    play.add_argument("--dry-run", action="store_true", help="log messages without sending")
    play.add_argument("--status", type=midi_oneshots.ranged(0.1, 3600, float), nargs="?",
                      const=1.0, help="print player and timecode state every N seconds (default 1)")
    play.set_defaults(func=cmd_play)

    mon = sub.add_parser("monitor", help="watch an input port")
    mon.add_argument("-p", "--port", required=True, help="input port: number or name")
    mon.add_argument("--all", action="store_true", help="print every message, timecode included")
    mon.add_argument("--status", type=float, default=1.0, help="summary every N seconds, 0 = off")
    mon.add_argument("--time", type=float, help="seconds to run (default: until Ctrl+C)")
    mon.set_defaults(func=cmd_monitor)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-p", "--port", help="output port: number or name")
    common.add_argument("-l", "--listen", help="input port to time messages on")
    common.add_argument("--dry-run", action="store_true", help="print bytes without sending")
    send = sub.add_parser("send", help="send a one-shot action")
    midi_oneshots.add_actions(send, common)
    send.set_defaults(func=cmd_send)

    tc = sub.add_parser("timecode", help="run MIDI timecode")
    tc.add_argument("-p", "--port", required=True, help="output port: number or name")
    tc.add_argument("--fps", default="30", choices=["23.976", "24", "25", "29.97", "29.97df", "30"])
    tc.add_argument("--start", default="00:00:00:00", help="HH:MM:SS:FF")
    tc.add_argument("--time", type=float, help="seconds to run (default: until Ctrl+C)")
    tc.set_defaults(func=cmd_timecode)

    args = parser.parse_args()
    try:
        args.func(args)
    except (OSError, ValueError) as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
