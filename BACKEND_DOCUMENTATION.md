# Snapshot MIDI Engine - Backend Documentation

## Overview

The Snapshot MIDI Engine is a modular MIDI sequencer application with real-time timecode generation capabilities. The backend consists of several core modules that handle MIDI I/O, timing, scheduling, and session management.

## Architecture

The backend follows a clean separation of concerns with the following modules:

```
midi_snapshots/
├── engine_core.py          # Core timing and scheduling engine
├── midi_io.py              # MIDI I/O operations and port management
├── timecode.py             # SMPTE timecode implementation
├── timecode_generator.py   # Real-time timecode generator
├── ui_actions_panel.py     # Actions editor (UI component)
└── snapshot_app.py         # Main application shell
```

## Core Backend Modules

### 1. engine_core.py - Timing and Scheduling Engine

**Purpose**: Handles timing, scheduling, and command execution for MIDI sequences.

**Key Classes**:
- `SnapshotEngine`: Main engine class that manages session state and transport controls

**Key Features**:
- **Session Management**: Manages session data structure with events, timing, and configuration
- **Transport Controls**: Start, pause, stop, restart functionality
- **Event Scheduling**: Schedules MIDI events at precise timestamps using Tkinter's `after()` method
- **Command Execution**: Dispatches MIDI commands to the MIDI I/O layer
- **Progress Tracking**: Monitors playback progress and handles repeat cycles
- **Timecode Integration**: Controls timecode generator start/stop commands

**Session Schema**:
```python
{
    "file_version": 1,
    "cycle_duration": 8.0,  # Duration in seconds
    "repeats": 1,            # Number of repeat cycles
    "events": [              # List of timed actions
        {
            "time": 1.25,    # Timestamp in seconds
            "name": "Action Name",  # Optional action name
            "original_index": 0,     # Original creation index
            "commands": [            # List of MIDI commands
                {
                    "type": "note",
                    "channel": 0,
                    "note": 60,
                    "velocity": 100,
                    "on": True
                }
            ]
        }
    ],
    "timecode_config": {     # Timecode generator settings
        "fps": 30.0,
        "drop_frame": False,
        "start_timecode": "00:00:00:00"
    }
}
```

**Supported Command Types**:
- `note`: Note on/off messages
- `cc`: Control change messages
- `channel_pressure`: Channel pressure (aftertouch)
- `pitch_bend`: Pitch wheel messages
- `poly_aftertouch`: Polyphonic aftertouch
- `program_change`: Program change with optional bank select
- `start_tc`: Start timecode generator (internal command)
- `stop_tc`: Stop timecode generator (internal command)

### 2. midi_io.py - MIDI I/O Operations

**Purpose**: Encapsulates all MIDI I/O operations including port discovery, opening/closing, and message sending/receiving.

**Key Classes**:
- `MidiIO`: Main MIDI I/O handler

**Key Features**:
- **Port Discovery**: Lists available MIDI input and output ports
- **Port Management**: Opens/closes MIDI ports with error handling
- **Message Sending**: Sends various MIDI message types with parameter validation
- **Input Queue**: Thread-safe queue for incoming MIDI messages
- **Parameter Validation**: Clamps all parameters to valid MIDI ranges

**Supported MIDI Messages**:
- Note On/Off (with velocity)
- Control Change (CC)
- Channel Pressure (Aftertouch)
- Pitch Bend (14-bit values)
- Polyphonic Aftertouch
- Program Change (with optional bank select)
- All Notes Off (CC 123)

### 3. timecode.py - SMPTE Timecode Implementation

**Purpose**: Core SMPTE timecode implementation with drop-frame and non-drop-frame support.

**Key Classes**:
- `Timecode`: Main timecode class
- `TimecodeConfig`: Configuration dataclass

**Key Features**:
- **SMPTE Compliance**: Full SMPTE timecode specification implementation
- **Drop-Frame Support**: Handles 29.97 and 59.94 fps drop-frame modes
- **Multiple Frame Rates**: Supports 24, 25, 30, 48, 50, 60 fps and fractional rates
- **Precise Calculations**: Uses Fraction class for exact frame rate calculations
- **Frame Conversion**: Converts between timecode strings and frame counts
- **Validation**: Comprehensive input validation for timecode components

**Supported Frame Rates**:
- 24 fps (Film)
- 25 fps (PAL video)
- 30 fps (NTSC video)
- 48, 50, 60 fps (High frame rates)
- 23.976 fps (Film pull-down)
- 29.97 fps (NTSC video)
- 59.94 fps (NTSC high frame rate)

**Drop-Frame Behavior**:
- **29.97 DF**: Skips frames 00 and 01 at start of minutes 1-9 (except multiples of 10)
- **59.94 DF**: Skips frames 00-03 at start of minutes 1-9 (except multiples of 10)

### 4. timecode_generator.py - Real-Time Timecode Generator

**Purpose**: Real-time timecode generation with MIDI output capabilities.

**Key Classes**:
- `TimecodeGenerator`: Main generator class
- `TimecodeGeneratorConfig`: Configuration helper

**Key Features**:
- **Real-Time Generation**: Precise timing using monotonic clocks
- **MIDI Output**: Sends MIDI Timecode Quarter Frame messages
- **Threading**: Runs in separate daemon thread for non-blocking operation
- **Transport Controls**: Start, stop, pause, resume functionality
- **Configuration**: Supports all standard frame rates and drop-frame modes
- **Callback Support**: Optional callback for timecode updates

**MIDI Timecode Output**:
- Sends MIDI Timecode Quarter Frame messages (0xF1)
- 8 quarter-frame messages encode complete timecode
- Frame count, seconds, minutes, hours encoded in 7-bit values
- Drop-frame flag included in hours byte
- Messages sent at precise frame intervals

### 5. ui_actions_panel.py - Actions Editor

**Purpose**: Reusable UI component for editing MIDI actions and commands.

**Key Classes**:
- `ActionsPanel`: Main actions editor widget

**Key Features**:
- **Action Management**: Create, edit, delete actions with timing
- **Command Editor**: Visual editor for all MIDI command types
- **Parameter Validation**: Real-time validation of command parameters
- **Duplicate Prevention**: Prevents duplicate commands within actions
- **Live Testing**: Play actions immediately for testing
- **Note Name Display**: Shows MIDI note names (e.g., C4, F#3)

## Backend Features

### Session Management
- **JSON-based Sessions**: Save/load sessions as JSON files
- **Version Control**: File version tracking for compatibility
- **State Persistence**: Maintains all session state including timecode configuration

### Timing and Scheduling
- **Precise Timing**: Uses Tkinter's `after()` method for accurate scheduling
- **Cycle Management**: Supports configurable cycle duration and repeat counts
- **Progress Tracking**: Real-time progress monitoring with repeat information
- **Pause/Resume**: Full pause and resume functionality

### MIDI I/O
- **Cross-Platform**: Works on Windows, macOS, and Linux
- **Port Discovery**: Automatic detection of available MIDI ports
- **Error Handling**: Comprehensive error handling for port operations
- **Message Validation**: All MIDI parameters validated and clamped to valid ranges

### Timecode Generation
- **SMPTE Compliance**: Full SMPTE timecode specification support
- **Real-Time Output**: Precise real-time generation without drift
- **MIDI Integration**: Seamless integration with MIDI output system
- **Drop-Frame Support**: Complete drop-frame implementation for broadcast standards

### Extensibility
- **Modular Design**: Clean separation allows easy extension
- **Command System**: Easy to add new MIDI command types
- **Plugin Architecture**: Components can be used independently
- **Type Safety**: Full type hints for better development experience

## Installation and Setup

### Prerequisites
- Python 3.7 or higher
- MIDI hardware or virtual MIDI ports (e.g., loopMIDI, LoopBe)

### Installation
```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python snapshot_app.py
```

### Dependencies
- **mido**: MIDI I/O library
- **python-rtmidi**: Cross-platform MIDI backend
- **ttkbootstrap**: Modern theming (optional)
- **sv-ttk**: Alternative theming (optional)

## Usage Examples

### Creating a Simple MIDI Sequence
```python
from engine_core import SnapshotEngine, create_action
from midi_io import MidiIO

# Initialize components
midi = MidiIO()
engine = SnapshotEngine(root, midi, on_send_log=print)

# Create an action at 1 second
action = create_action(1.0, "My Action")
action["commands"] = [
    {"type": "note", "channel": 0, "note": 60, "velocity": 100, "on": True}
]

# Add to session
engine.session["events"].append(action)

# Start playback
engine.start()
```

### Using the Timecode Generator
```python
from timecode_generator import TimecodeGenerator

# Initialize generator
generator = TimecodeGenerator(midi_io)

# Configure for 30 fps
generator.configure(30.0, False, "00:00:00:00")

# Start generation
generator.start()

# Get current timecode
current_tc = generator.get_current_timecode()
print(f"Current timecode: {current_tc}")
```

## Error Handling

The backend includes comprehensive error handling:

- **MIDI Port Errors**: Clear error messages for port opening failures
- **Timecode Validation**: Invalid timecode formats are rejected with helpful messages
- **Parameter Validation**: All MIDI parameters are validated and clamped
- **Thread Safety**: Proper synchronization for multi-threaded operations
- **Resource Cleanup**: Proper cleanup of MIDI ports and threads

## Performance Considerations

- **Timing Precision**: Uses monotonic clocks for accurate timing
- **Memory Efficiency**: Minimal memory footprint with efficient data structures
- **Thread Safety**: Thread-safe operations for MIDI I/O and timecode generation
- **Resource Management**: Proper resource cleanup to prevent memory leaks

## Testing

The backend includes comprehensive test suites:

```bash
# Test core timecode implementation
python timecode.py

# Test timecode generator
python timecode_generator.py

# Test MIDI I/O (requires MIDI hardware)
python midi_sniffer.py
```

## Future Enhancements

Potential areas for extension:

- **Tempo Sync**: BPM-based timing instead of absolute time
- **MIDI Clock**: MIDI clock synchronization
- **Plugin System**: Support for custom command types
- **Network MIDI**: Network MIDI support
- **Audio Integration**: Audio playback synchronization
- **Automation**: Parameter automation curves
- **Patterns**: Reusable pattern libraries
