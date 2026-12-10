# Code layout

Modules are in `src/midi_snapshots/`; `tests/` and `examples/` are at the top level.

| File | Role |
|---|---|
| `engine_core.py` | Session model, transport and scheduling (`SnapshotEngine`) |
| `midi_io.py` | Port listing, open and close, send helpers, input queue (`MidiIO`) |
| `timecode.py` | Timecode and frame count conversion (`Timecode`) |
| `timecode_generator.py` | Real-time MTC output on a background thread |
| `snapshot_app.py` | Tk application window |
| `ui_actions_panel.py` | Action and command editor |
| `snapshot_cli.py` | `ports`, `show`, `play`, `send`, and message timing |
| `midi_oneshots.py` | The `send` actions |
| `midi_monitor.py` | The `monitor` command |
| `midi_sniffer.py` | Standalone script that prints incoming messages |
| `tests/` | `unittest` suite |
| `examples/` | Sample sessions |

## Scheduling

`SnapshotEngine` only needs an object with `after(ms, func, *args)` and
`after_cancel(id)`. The UI passes the Tk root. The command line passes
`snapshot_cli.Scheduler`, so playback needs no window.

Each repeat starts exactly one cycle length after the previous one. `pause()`
and `stop()` send All Notes Off. A run that finishes by itself does not.

## One-shot actions

Each action in `midi_oneshots.py` builds a list of `(seconds, mido.Message)`.
`snapshot_cli.send_timed` plays that list. To add an action, register it in
`add_actions` with a build function.

## Using the engine from Python

```python
from midi_snapshots.engine_core import SnapshotEngine, create_action
from midi_snapshots.midi_io import MidiIO
from midi_snapshots.snapshot_cli import Scheduler

midi = MidiIO()
midi.open_output(midi.list_outputs()[0])
scheduler = Scheduler()
engine = SnapshotEngine(scheduler, midi, on_send_log=print)

action = create_action(1.0, "My action")
action["commands"] = [{"type": "note", "channel": 0, "note": 60, "velocity": 100, "on": True}]
engine.session["events"].append(action)

engine.start()
scheduler.run_while(lambda: engine.state == "running")
midi.all_notes_off()
midi.close_output()
```

`MidiIO.open_output` and `open_input` return `False` on failure and print the
error to stderr. Pass `on_error(title, message)` to `MidiIO` to handle it
yourself.

`MidiIO` send helpers limit values to valid MIDI ranges.
