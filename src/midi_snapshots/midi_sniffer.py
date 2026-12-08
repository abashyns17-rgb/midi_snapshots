#!/usr/bin/env python3
"""
midi_sniffer.py2
---------------
Prints all MIDI messages arriving at a selected input port (e.g., a loopMIDI port your DAW is receiving from).
Windows-friendly. Requires: pip install mido python-rtmidi

Usage:
    python midi_sniffer.py                  # interactive selection
    python midi_sniffer.py "loopMIDI Port"  # auto-select by substring
"""
import sys
import time
import mido

def choose_port(want=None):
    names = mido.get_input_names()
    if not names:
        print("No MIDI input ports available.")
        sys.exit(1)
    if want:
        want_low = want.lower()
        for n in names:
            if want_low in n.lower():
                return n
        print(f"No input matched '{want}'. Available:")
        for i, n in enumerate(names):
            print(f"  [{i}] {n}")
        sys.exit(2)
    print("Available MIDI input ports:")
    for i, n in enumerate(names):
        print(f"  [{i}] {n}")
    while True:
        try:
            idx = int(input("Select port index: "))
            return names[idx]
        except Exception:
            print("Invalid selection. Try again.")

def fmt_msg(msg):
    t = time.strftime("%H:%M:%S")
    b = msg.bytes()
    base = f"{t} | {msg.type:>12} ch={getattr(msg, 'channel', '-'):<2} bytes={b}"
    if msg.type in ('note_on','note_off'):
        return f"{base} note={msg.note} vel={msg.velocity}"
    if msg.type == 'control_change':
        return f"{base} cc={msg.control} val={msg.value}"
    if msg.type == 'program_change':
        return f"{base} program={msg.program}"
    if msg.type == 'aftertouch':
        return f"{base} chan_pressure={msg.value}"
    if msg.type == 'polytouch':
        return f"{base} note={msg.note} pressure={msg.value}"
    if msg.type == 'pitchwheel':
        raw14 = msg.pitch + 8192
        return f"{base} pitch={msg.pitch:+5d} raw14={raw14}"
    return base

def main():
    want = sys.argv[1] if len(sys.argv) > 1 else None
    port_name = choose_port(want)
    print(f"Opening input: {port_name}")
    with mido.open_input(port_name) as inport:
        print("Listening... Ctrl+C to stop.")
        try:
            for msg in inport:
                print(fmt_msg(msg))
        except KeyboardInterrupt:
            print("\nStopped.")

if __name__ == "__main__":
    main()
