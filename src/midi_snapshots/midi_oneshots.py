#!/usr/bin/env python3
"""
One-shot MIDI 1.0 actions for the command line
Each action builds a list of (seconds from start, mido.Message)
"""

import argparse

import mido

NOTE_OFFSETS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MMC_COMMANDS = {"stop": 1, "play": 2, "forward": 4, "rewind": 5,
                "record": 6, "record-exit": 7, "pause": 9}


def note_number(text):
    """Accept 60 or a name such as C4, F#3 or Bb2 (C4 = 60)"""
    try:
        if text.lstrip("-").isdigit():
            number = int(text)
        else:
            name, rest = text[0].upper(), text[1:]
            shift = {"#": 1, "b": -1}.get(rest[:1], 0)
            octave = int(rest[1:] if shift else rest)
            number = (octave + 1) * 12 + NOTE_OFFSETS[name] + shift
    except (KeyError, ValueError, IndexError):
        raise argparse.ArgumentTypeError(f"not a note: {text}")
    if not 0 <= number <= 127:
        raise argparse.ArgumentTypeError(f"note out of range: {text}")
    return number


def ranged(low, high, kind=int):
    def parse(text):
        value = kind(text)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be {low} to {high}, got {text}")
        return value
    parse.__name__ = "number"
    return parse


data7 = ranged(0, 127)
data14 = ranged(0, 16383)
seconds = ranged(0, 3600, float)


def msg(kind, args=None, **values):
    if args is not None:
        values["channel"] = args.channel - 1
    return mido.Message(kind, **values)


def control(args, number, value):
    return msg("control_change", args, control=number, value=value)


def build_note(args):
    return [(0, msg("note_on", args, note=args.note, velocity=args.velocity)),
            (args.length, msg("note_off", args, note=args.note, velocity=0))]


def build_chord(args):
    return ([(0, msg("note_on", args, note=n, velocity=args.velocity)) for n in args.notes]
            + [(args.length, msg("note_off", args, note=n, velocity=0)) for n in args.notes])


def build_parameter(args):
    """RPN or NRPN: select, set the value, then deselect"""
    msb_cc, lsb_cc = (101, 100) if args.action == "rpn" else (99, 98)
    messages = [control(args, msb_cc, args.number >> 7), control(args, lsb_cc, args.number & 0x7F),
                control(args, 6, args.value >> 7), control(args, 38, args.value & 0x7F),
                control(args, 101, 127), control(args, 100, 127)]
    return [(0, m) for m in messages]


def build_program(args):
    messages = []
    if args.bank is not None:
        messages += [control(args, 0, args.bank >> 7), control(args, 32, args.bank & 0x7F)]
    messages.append(msg("program_change", args, program=args.program))
    return [(0, m) for m in messages]


def build_sweep(args):
    """Move a slider, wheel or pressure smoothly from one value to another"""
    low, high = (-8192, 8191) if args.target == "bend" else (0, 127)
    for value in (args.start, args.end):
        if not low <= value <= high:
            raise ValueError(f"{args.target} values must be {low} to {high}")
    if args.target == "cc" and args.cc is None:
        raise ValueError("sweep cc needs --cc NUMBER")
    make = {"cc": lambda v: control(args, args.cc, v),
            "bend": lambda v: msg("pitchwheel", args, pitch=v),
            "pressure": lambda v: msg("aftertouch", args, value=v)}[args.target]
    steps = max(1, round(args.time * args.rate))
    result, last = [], None
    for i in range(steps + 1):
        value = round(args.start + (args.end - args.start) * i / steps)
        if value != last:
            result.append((args.time * i / steps, make(value)))
            last = value
    return result


def build_clock(args):
    """MIDI beat clock: 24 ticks per quarter note"""
    tick = 60 / args.bpm / 24
    count = round(args.time / tick)
    result = [(i * tick, msg("clock")) for i in range(count)]
    if not args.no_transport:
        result = [(0, msg("start"))] + result + [(count * tick, msg("stop"))]
    return result


def build_locate(args):
    """MTC full frame: jump to a timecode position"""
    hh, mm, ss, ff = (int(part) for part in args.timecode.replace(";", ":").split(":"))
    if not (hh < 24 and mm < 60 and ss < 60 and ff < 30 and min(hh, mm, ss, ff) >= 0):
        raise ValueError(f"timecode out of range: {args.timecode}")
    rate = {"24": 0, "25": 1, "29.97df": 2, "30": 3}[args.fps]
    return [(0, msg("sysex", data=[0x7F, 0x7F, 1, 1, (rate << 5) | hh, mm, ss, ff]))]


def build_sysex(args):
    data = [int(b, 16) for b in " ".join(args.bytes).replace(",", " ").split()]
    if data[:1] == [0xF0]:
        data = data[1:]
    if data[-1:] == [0xF7]:
        data = data[:-1]
    return [(0, msg("sysex", data=data))]


def build_raw(args):
    data = [int(b, 16) for b in " ".join(args.bytes).replace(",", " ").split()]
    return [(0, mido.Message.from_bytes(data))]


def build_panic(args):
    """All sound off, reset controllers and all notes off on every channel"""
    return [(0, mido.Message("control_change", channel=ch, control=cc, value=0))
            for ch in range(16) for cc in (120, 121, 123)]


def add_actions(parser, common):
    """Register every one-shot under the given parser"""
    actions = parser.add_subparsers(dest="action", required=True, metavar="ACTION")

    def add(name, help_text, build, channel=True):
        p = actions.add_parser(name, help=help_text, parents=[common])
        p.set_defaults(build=build)
        if channel:
            p.add_argument("-c", "--channel", type=ranged(1, 16), default=1, help="1-16 (default 1)")
        return p

    p = add("note", "play a note, then release it", build_note)
    p.add_argument("note", type=note_number)
    p = add("chord", "play several notes together", build_chord)
    p.add_argument("notes", type=note_number, nargs="+")
    for name in ("note", "chord"):
        actions.choices[name].add_argument("-v", "--velocity", type=ranged(1, 127), default=100)
        actions.choices[name].add_argument("--length", type=seconds, default=0.5, help="seconds held")

    p = add("note-on", "press a note and leave it held",
            lambda a: [(0, msg("note_on", a, note=a.note, velocity=a.velocity))])
    p.add_argument("note", type=note_number)
    p.add_argument("-v", "--velocity", type=ranged(1, 127), default=100)
    p = add("note-off", "release a note",
            lambda a: [(0, msg("note_off", a, note=a.note, velocity=0))])
    p.add_argument("note", type=note_number)

    p = add("cc", "set a controller", lambda a: [(0, control(a, a.number, a.value))])
    p.add_argument("number", type=data7)
    p.add_argument("value", type=data7)
    p = add("cc14", "set a 14-bit controller (0-31)",
            lambda a: [(0, control(a, a.number, a.value >> 7)),
                       (0, control(a, a.number + 32, a.value & 0x7F))])
    p.add_argument("number", type=ranged(0, 31))
    p.add_argument("value", type=data14)
    for name in ("rpn", "nrpn"):
        p = add(name, f"set an {name.upper()} parameter", build_parameter)
        p.add_argument("number", type=data14)
        p.add_argument("value", type=data14, help="14-bit value")

    p = add("program", "change program", build_program)
    p.add_argument("program", type=data7)
    p.add_argument("--bank", type=data14, help="bank number, sent first")
    p = add("bend", "set pitch bend (0 is centre)",
            lambda a: [(0, msg("pitchwheel", a, pitch=a.value))])
    p.add_argument("value", type=ranged(-8192, 8191))
    p = add("pressure", "channel aftertouch", lambda a: [(0, msg("aftertouch", a, value=a.value))])
    p.add_argument("value", type=data7)
    p = add("poly-pressure", "per-note aftertouch",
            lambda a: [(0, msg("polytouch", a, note=a.note, value=a.value))])
    p.add_argument("note", type=note_number)
    p.add_argument("value", type=data7)

    p = add("sweep", "move a controller, bend or pressure over time", build_sweep)
    p.add_argument("target", choices=["cc", "bend", "pressure"])
    p.add_argument("start", type=int)
    p.add_argument("end", type=int)
    p.add_argument("--cc", type=data7, help="controller number for 'sweep cc'")
    p.add_argument("--time", type=seconds, default=1.0, help="seconds (default 1)")
    p.add_argument("--rate", type=ranged(1, 1000), default=50, help="steps per second")

    for name, kind in (("start", "start"), ("stop", "stop"), ("continue", "continue"),
                       ("reset", "reset"), ("tune", "tune_request")):
        add(name, f"system message: {kind}", lambda a, k=kind: [(0, msg(k))], channel=False)
    p = add("clock", "run MIDI beat clock", build_clock, channel=False)
    p.add_argument("bpm", type=ranged(20, 400, float))
    p.add_argument("--time", type=seconds, default=2.0, help="seconds (default 2)")
    p.add_argument("--no-transport", action="store_true", help="ticks only, no start/stop")
    p = add("song-position", "position in sixteenth notes",
            lambda a: [(0, msg("songpos", pos=a.position))], channel=False)
    p.add_argument("position", type=data14)
    p = add("song-select", "choose a song", lambda a: [(0, msg("song_select", song=a.song))],
            channel=False)
    p.add_argument("song", type=data7)

    p = add("mmc", "MIDI Machine Control",
            lambda a: [(0, msg("sysex", data=[0x7F, 0x7F, 6, MMC_COMMANDS[a.command]]))],
            channel=False)
    p.add_argument("command", choices=list(MMC_COMMANDS))
    p = add("locate", "jump to a timecode (MTC full frame)", build_locate, channel=False)
    p.add_argument("timecode", help="HH:MM:SS:FF")
    p.add_argument("--fps", choices=["24", "25", "29.97df", "30"], default="30")

    p = add("sysex", "system exclusive, hex bytes", build_sysex, channel=False)
    p.add_argument("bytes", nargs="+")
    p = add("raw", "any single message, hex bytes", build_raw, channel=False)
    p.add_argument("bytes", nargs="+")
    add("panic", "silence everything on all channels", build_panic, channel=False)
