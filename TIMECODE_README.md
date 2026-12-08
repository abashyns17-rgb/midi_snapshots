# Timecode Generator Integration

This document describes the timecode generator functionality that has been integrated into the Snapshot MIDI Engine.

## Overview

The timecode generator provides real-time SMPTE timecode generation with MIDI output, supporting both drop-frame and non-drop-frame modes. It integrates seamlessly with the existing MIDI engine and provides a user-friendly interface for configuration and control.

## Features

### Core Functionality
- **SMPTE Timecode Generation**: Supports standard timecode formats (HH:MM:SS:FF)
- **Drop-Frame Support**: Full support for 29.97 and 59.94 fps drop-frame modes
- **Multiple Frame Rates**: Supports 24, 25, 30, 48, 50, 60 fps and fractional rates (23.976, 29.97, 59.94)
- **Real-Time Generation**: Precise timing using monotonic clocks to avoid drift
- **MIDI Output**: Sends MIDI Timecode Quarter Frame messages via MIDI output

### User Interface
- **Start Time Configuration**: Set any starting timecode (HH:MM:SS:FF or HH:MM:SS;FF for drop-frame)
- **Timebase Selection**: Dropdown with common frame rates including drop-frame options
- **Transport Controls**: Start, Stop, and Configure buttons
- **Real-Time Display**: Shows current timecode with live updates
- **MIDI Console Integration**: Timecode events appear in MIDI logs with filtering option

## Files Added

### `timecode.py`
Core timecode implementation following the SMPTE specification:
- `Timecode` class with full drop-frame and non-drop-frame support
- `TimecodeConfig` dataclass for configuration
- Precise frame-to-timecode conversion algorithms
- Validation for drop-frame constraints

### `timecode_generator.py`
Real-time timecode generator with MIDI output:
- `TimecodeGenerator` class for real-time generation
- `TimecodeGeneratorConfig` helper class with common frame rate options
- MIDI Timecode Quarter Frame message generation
- Threading support for non-blocking operation

### Updated `snapshot_app.py`
Integration with the main application:
- New timecode controls panel in the UI
- Integration with existing MIDI I/O system
- Timecode event logging with filtering
- Status display and configuration validation

## Usage

### Starting the Application
```bash
cd midi_snapshots
python snapshot_app.py
```

### Using the Timecode Generator

1. **Configure MIDI Output**: Select and open a MIDI output port in the main interface

2. **Configure Timecode**:
   - Enter start time in format `HH:MM:SS:FF` (or `HH:MM:SS;FF` for drop-frame)
   - Select timebase from dropdown (includes drop-frame options)
   - Click "Configure" to apply settings

3. **Start Generation**:
   - Click "Start TC" to begin timecode generation
   - Current timecode displays in real-time
   - Status shows "Running" when active

4. **Monitor Output**:
   - Timecode events appear in MIDI logs
   - Use "Show Timecode" checkbox to filter timecode messages
   - MIDI Timecode Quarter Frame messages sent to selected output

### Supported Frame Rates

| Frame Rate | Drop-Frame | Use Case |
|------------|------------|----------|
| 24 fps | No | Film |
| 25 fps | No | PAL video |
| 30 fps | No | NTSC video |
| 48 fps | No | High frame rate |
| 50 fps | No | PAL high frame rate |
| 60 fps | No | NTSC high frame rate |
| 23.976 fps | No | Film (pull-down) |
| 29.97 fps | No | NTSC video |
| 29.97 fps | Yes | NTSC video (timecode) |
| 59.94 fps | No | NTSC high frame rate |
| 59.94 fps | Yes | NTSC high frame rate (timecode) |

### MIDI Timecode Output

The generator sends MIDI Timecode Quarter Frame messages (SysEx F0 7F 7F 01 01 xx F7) where:
- 8 quarter-frame messages encode complete timecode
- Frame count, seconds, minutes, hours encoded in 7-bit values
- Drop-frame flag included in hours byte
- Messages sent at precise frame intervals

### Drop-Frame Behavior

Drop-frame timecode skips specific frame numbers to maintain synchronization with wall-clock time:
- **29.97 DF**: Skips frames 00 and 01 at the start of minutes 1-9 (except multiples of 10)
- **59.94 DF**: Skips frames 00-03 at the start of minutes 1-9 (except multiples of 10)
- **Validation**: Invalid frame numbers are rejected with clear error messages

## Technical Details

### Timing Precision
- Uses `time.perf_counter()` for monotonic timing
- Calculates expected frame count based on elapsed time
- Avoids drift from sleep inaccuracies
- Updates at precise frame intervals

### Threading
- Generator runs in separate daemon thread
- Non-blocking operation for main UI
- Clean start/stop with thread synchronization
- Safe shutdown on application exit

### Error Handling
- Comprehensive input validation
- Clear error messages for invalid configurations
- Graceful handling of MIDI output errors
- Robust parsing of timecode strings

## Testing

Run the test suite to verify functionality:

```bash
# Test core timecode implementation
python timecode.py

# Test timecode generator
python timecode_generator.py

# Test complete integration
python test_app_import.py
```

## Integration Notes

The timecode generator integrates with the existing MIDI engine architecture:
- Uses the same `MidiIO` class for output
- Follows the same logging patterns
- Maintains consistent UI theming
- Compatible with existing session management

The implementation follows the provided specification exactly, including:
- Precise drop-frame mathematics
- Fractional frame rate support
- MIDI Timecode Quarter Frame message format
- Real-time generation without drift
- Comprehensive validation and error handling
