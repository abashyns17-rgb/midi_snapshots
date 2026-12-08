# Snapshot MIDI Engine

A test tool that sends timed MIDI to a device or to an application under test.
It has a desktop UI for building sessions and a command line for automation.

## Install

Requires Python 3.10 or newer (tested on 3.10, 3.12 and 3.15).

```bash
python -m pip install .
```

On Windows, `python-rtmidi` has no prebuilt package for Python 3.13 and newer,
so pip compiles it. That needs the "Desktop development with C++" workload from
Visual Studio or its Build Tools. Python 3.12 installs without a compiler.

For timing tests use Python 3.12 or newer: on Windows, 3.10 can send about
15 ms late.

This installs the `midi-snapshots` (command line), `midi-snapshots-ui` and
`midi-sniffer` commands. `python -m midi_snapshots` also runs the command line,
which helps if Python's Scripts folder is not on `PATH`. When working on the
code, install with `python -m pip install -e .`.

## Choosing a MIDI device

The tool sends to ports that already exist. It does not create its own.

To reach another application on the same PC, create a port in
[loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html). Choose it as
the **output** here and as the **input** in the other application.

Use plain English letters in port names; other characters can show up garbled.

## Quick start

```bash
midi-snapshots ports
midi-snapshots play examples/01_scale.json -p wavetable
midi-snapshots-ui
```

## Desktop UI

1. Pick a port under **MIDI OUT** and click **Connect OUT**. Until you connect,
   nothing is sent, although the log still shows `SEND` lines.
2. **Load Session** to open a file, for example one from [examples](examples/).
3. **Start**, **Pause**, **Stop** and **Restart** control playback. Pause and
   Stop send All Notes Off.
4. Edit actions and commands on the **Actions** tab.

**MIDI IN** and the **MIDI I/O** tab only monitor incoming messages.

The timecode generator is described in [TIMECODE_README.md](TIMECODE_README.md).

## Command line

`-p` and `-l` accept a port's number from `ports`, its full name, or a part of
the name that matches only one port.

### Sessions

```bash
midi-snapshots show examples/02_chords.json
midi-snapshots play examples/02_chords.json -p "loopMIDI Port"
midi-snapshots play examples/02_chords.json --dry-run
```

| Option | Meaning |
|---|---|
| `-r`, `--repeats N` | Override the repeat count |
| `-d`, `--duration S` | Override the cycle length in seconds. Events after it are skipped |
| `-l`, `--listen PORT` | Time each message (see below) |
| `--dry-run` | Log without sending |

Ctrl+C stops playback and sends All Notes Off.

### One-shot actions

```bash
midi-snapshots send note C4 --length 1 -p "loopMIDI Port"
midi-snapshots send sweep cc 0 127 --cc 7 --time 2 -p "loopMIDI Port"
midi-snapshots send program 5 --bank 129 -c 2 -p "loopMIDI Port"
midi-snapshots send note C4 --dry-run
```

| Group | Actions |
|---|---|
| Notes | `note`, `chord`, `note-on`, `note-off` |
| Controllers | `cc`, `cc14`, `sweep`, `bend` |
| Expression | `pressure`, `poly-pressure` |
| Sounds and parameters | `program`, `rpn`, `nrpn` |
| Transport and sync | `start`, `stop`, `continue`, `clock`, `song-position`, `song-select`, `mmc`, `locate` |
| Other | `sysex`, `raw`, `tune`, `reset`, `panic` |

`midi-snapshots send --help` lists them, and
`send ACTION --help` shows the arguments. Channels are 1-16. Notes are numbers
or names (`C4` is 60).

### Timecode

```bash
midi-snapshots timecode --fps 29.97df --time 10 -p "loopMIDI Port"
```

Without `--time` it runs until Ctrl+C.

### Status and monitoring

```bash
# player and timecode state once a second while a session plays
midi-snapshots play examples/07_timecode.json -p loopmidi --status

# in a second terminal: watch what arrives on the port
midi-snapshots monitor -p loopmidi
```

`monitor` prints ordinary messages as they arrive. Timecode and clock messages
are summarised once a second (`--status N` changes the interval, `--all` prints
every message). It reports when timecode starts, jumps by full frame, and stops.

### Timing

```bash
midi-snapshots play examples/08_timing_check.json -p "loopMIDI Port" -l "loopMIDI Port"
```

```
SENT  at    0.2501s  due    0.2500s  late    0.13ms  B0 07 09
HEARD at    0.2502s  due    0.2500s  late    0.23ms  B0 07 09
```

`SENT` is when the tool sent the message and `HEARD` is when it arrived on the
listen port. `HEARD` is **not** when another application received or processed
it. Timecode messages are not timed. The run ends with `Not heard: N`.

For CI: `send --listen` exits with code 1 if a message is not heard.
`play --listen` only reports it. Give CI steps a timeout.

## Examples

| File | Shows |
|---|---|
| `01_scale.json` | Note on and off |
| `02_chords.json` | Several notes per action, with repeats |
| `03_drum_loop.json` | Looped pattern on channel 10 |
| `04_slider_sweep.json` | A controller moving up and down (CC 74) |
| `05_expression.json` | Pitch bend, pressure, aftertouch, mod wheel |
| `06_program_change.json` | Program change and bank select |
| `07_timecode.json` | Starting and stopping timecode from a session |
| `08_timing_check.json` | Evenly spaced markers on channel 16 for timing runs |

## Session format

```json
{
  "file_version": 1,
  "cycle_duration": 8.0,
  "repeats": 1,
  "events": [
    {"time": 1.25, "name": "Hit", "commands": [
      {"type": "note", "channel": 0, "note": 60, "velocity": 100, "on": true}
    ]}
  ],
  "timecode_config": {"fps": 30, "drop_frame": false, "start_timecode": "00:00:00:00"}
}
```

In files, `channel` is **0-15** (the UI and `send` show 1-16). A note stays on
until a command with `"on": false` releases it.

| `type` | Fields besides `channel` |
|---|---|
| `note` | `note`, `velocity`, `on` |
| `cc` | `cc`, `value` |
| `channel_pressure` | `value` |
| `pitch_bend` | `value14` (0-16383, centre 8192) |
| `poly_aftertouch` | `note`, `pressure` |
| `program_change` | `program`, optionally `use_bank_select`, `bank_msb`, `bank_lsb` |
| `start_tc` | `timecode` (no channel) |
| `stop_tc` | none |

## Tests

```bash
python -m unittest discover -s tests
```

The UI tests open a hidden window, so they need a desktop session.

## Known limitations

- MIDI timecode output does not follow the standard quarter-frame spacing (see
  [TIMECODE_README.md](TIMECODE_README.md)).
- The monitor and timecode threads update the UI directly, which can crash it.
- No virtual port is created by the tool.

Code layout is in [BACKEND_DOCUMENTATION.md](BACKEND_DOCUMENTATION.md).
