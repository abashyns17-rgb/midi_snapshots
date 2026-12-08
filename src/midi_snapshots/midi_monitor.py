#!/usr/bin/env python3
"""
Incoming MIDI monitor for the command line
Rolls the stream of timecode and clock messages into one status line
"""

import queue
import time

import mido

MTC_RATES = ["24", "25", "29.97df", "30"]


class Monitor:
    """Turns messages into printable lines"""

    def __init__(self, show_all=False):
        self.show_all = show_all
        self.pieces = {}
        self.timecode = None  # last complete position
        self.rate = None
        self.last_quarter = None
        self.running = False
        self.quarters = 0
        self.clocks = 0
        self.others = 0

    def feed(self, msg, now):
        """Return the lines to print for one message"""
        lines = []
        if msg.type == "quarter_frame":
            self.quarters += 1
            self.last_quarter = now
            if msg.frame_type == 0:
                self.pieces = {}
            self.pieces[msg.frame_type] = msg.frame_value
            if msg.frame_type == 7 and len(self.pieces) == 8:
                self._assemble()
                if not self.running:
                    self.running = True
                    lines.append(f"TC running from {self.timecode} @ {self.rate} fps")
        elif msg.type == "clock":
            self.clocks += 1
        else:
            self.others += 1
            if msg.type == "sysex" and msg.data[:4] == (0x7F, 0x7F, 1, 1) and len(msg.data) == 8:
                hours, mm, ss, ff = msg.data[4:]
                lines.append(f"TC locate {hours & 31:02d}:{mm:02d}:{ss:02d}:{ff:02d} "
                             f"@ {MTC_RATES[hours >> 5 & 3]} fps")
            elif not self.show_all:
                lines.append(f"{msg.hex():<24} {msg}")
        if self.show_all:
            lines.insert(0, f"{msg.hex():<24} {msg}")
        return lines

    def _assemble(self):
        p = self.pieces
        frames, seconds, minutes, hours = (p[i] | p[i + 1] << 4 for i in (0, 2, 4, 6))
        self.rate = MTC_RATES[hours >> 5 & 3]
        separator = ";" if self.rate == "29.97df" else ":"
        self.timecode = f"{hours & 31:02d}:{minutes:02d}:{seconds:02d}{separator}{frames:02d}"

    def check_stopped(self, now):
        if self.running and now - self.last_quarter > 0.5:
            self.running = False
            return [f"TC stopped at {self.timecode}"]
        return []

    def status(self, elapsed):
        """One summary line for the last interval, then reset the counters"""
        tc = "stopped" if not self.running else f"running {self.timecode} @ {self.rate} fps"
        line = (f"STATUS tc={tc} | quarter-frames/s={self.quarters / elapsed:.0f} "
                f"clock/s={self.clocks / elapsed:.0f} other={self.others}")
        self.quarters = self.clocks = self.others = 0
        return line


def run(port_name, show_all=False, interval=1.0, duration=None):
    """Print what arrives on an input port until the time is up or Ctrl+C"""
    monitor = Monitor(show_all)
    incoming = queue.Queue()
    # The driver thread only queues, so slow printing cannot stall it
    port = mido.open_input(port_name, callback=lambda m: incoming.put((m, time.perf_counter())))
    print(f"Monitoring {port_name}", flush=True)
    began = reported = time.perf_counter()
    try:
        while duration is None or time.perf_counter() - began < duration:
            try:
                msg, at = incoming.get(timeout=0.05)
                lines = monitor.feed(msg, at)
            except queue.Empty:
                lines = []
            now = time.perf_counter()
            if incoming.empty():
                lines += monitor.check_stopped(now)
            if interval and now - reported >= interval:
                lines.append(monitor.status(now - reported))
                reported = now
            for line in lines:
                print(f"{now - began:9.3f}s  {line}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        port.close()
