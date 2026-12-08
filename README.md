# Snapshot MIDI Engine

A modular MIDI sequencer application with modern theming support.

## Project Structure

```
midi_snapshots/
├─ engine_core.py        # Timing/scheduling + snapshot engine (no UI)
├─ midi_io.py            # MIDI port discovery, open/close, send helpers, input queue
├─ ui_actions_panel.py   # Actions/Commands editor as a reusable ttk.Frame
└─ snapshot_app.py       # Tk app shell: ports, logs, timeline tree, theme, save/load
```

## Features

- **Modular Architecture**: Clean separation of concerns with reusable components
- **Modern Theming**: Support for ttkbootstrap themes (darkly, flatly, cyborg, morph, superhero, vapor)
- **MIDI Sequencing**: Create timed actions with multiple MIDI commands
- **Real-time Monitoring**: Monitor incoming MIDI messages
- **Session Management**: Save/load sessions as JSON files
- **Command Types**: Support for notes, CC, channel pressure, pitch bend, poly aftertouch

## Installation

```bash
pip install ttkbootstrap mido python-rtmidi
# or fallback:
pip install sv-ttk mido python-rtmidi
```

## Usage

```bash
python snapshot_app.py
```

## Architecture

### engine_core.py
- Owns the session model and transport controls
- Schedules "actions" at timestamps within a cycle
- Dispatches commands to MidiIO
- No Tk widgets - just logic plus minimal callbacks

### midi_io.py
- Encapsulates all MIDI I/O operations
- Port discovery, opening/closing, message sending/receiving
- Thread-safe input queue for incoming messages
- Parameter validation and clamping

### ui_actions_panel.py
- Reusable Actions editor widget (ttk.Frame)
- Manages action creation, command editing, and testing
- Mutates engine.session and calls engine.play_action_now() for tests
- Raises on_session_changed() callback for parent refresh

### snapshot_app.py
- Top-level Tkinter GUI shell
- Composes all components together
- Handles theming, file I/O, and UI coordination
- Polls incoming MIDI queue and updates logs

## Session Schema

```json
{
  "file_version": 1,
  "cycle_duration": 8.0,
  "events": [
    {
      "time": 1.25,
      "commands": [
        {"type":"note","channel":0,"note":60,"velocity":100,"on":true},
        {"type":"cc","channel":0,"cc":74,"value":64},
        {"type":"channel_pressure","channel":0,"value":32},
        {"type":"pitch_bend","channel":0,"value14":8192},
        {"type":"poly_aftertouch","channel":0,"note":64,"pressure":45}
      ]
    }
  ]
}
```

## Extensibility

- **Add Program Change**: Extend midi_io.py, engine_core.py, and ui_actions_panel.py
- **Add Looping**: Reset start_time after cycle completion
- **Add Tempo Sync**: Convert bars/beats to seconds via BPM
- **Add Drag-to-Reorder**: Reorder session["events"], then engine.sort_events()
