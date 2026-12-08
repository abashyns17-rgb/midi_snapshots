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
import time

import mido

from engine_core import SnapshotEngine, default_session, summarize_command
from midi_io import MidiIO
from timecode_generator import TimecodeGenerator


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


def load_session(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise ValueError("not a session file (no 'events' list)")
    return {**default_session(), **data}


def find_port(wanted, names):
    """Match a port by list number, exact name or unique part of the name"""
    if wanted in names:
        return wanted
    if wanted.isdigit() and int(wanted) < len(names):
        return names[int(wanted)]
    matches = [n for n in names if wanted.lower() in n.lower()]
    if len(matches) == 1:
        return matches[0]
    problem = "matches several" if matches else "matches no"
    raise ValueError(f"'{wanted}' {problem} output ports (see: snapshot_cli.py ports)")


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
    if args.duration is not None:
        engine.set_duration(args.duration)
    if args.repeats is not None:
        engine.set_repeats(args.repeats)

    try:
        engine.start()
        scheduler.run_while(lambda: engine.state == "running")
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        engine.stop()
        engine.timecode_generator.stop()
        midi.all_notes_off()
        midi.close_output()


def main():
    parser = argparse.ArgumentParser(description="Snapshot MIDI Engine command line")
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
    play.add_argument("--dry-run", action="store_true", help="log messages without sending")
    play.set_defaults(func=cmd_play)

    args = parser.parse_args()
    try:
        args.func(args)
    except (OSError, ValueError) as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
