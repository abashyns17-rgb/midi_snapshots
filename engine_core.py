#!/usr/bin/env python3
"""
Engine core module for Snapshot MIDI Engine
Handles timing, scheduling, and command execution
"""

import time
from typing import Callable, Dict, List, Any, Optional

# Type definitions
Session = Dict[str, Any]  # Session schema
Command = Dict[str, Any]  # Command schema (typed by "type" field)

# Constants
APP_FILE_VERSION = 1


def default_session() -> Session:
    """Create a default empty session"""
    return {
        "file_version": APP_FILE_VERSION, 
        "cycle_duration": 8.0, 
        "repeats": 1, 
        "events": [],
        "timecode_config": {
            "fps": 30.0,
            "drop_frame": False,
            "start_timecode": "00:00:00:00"
        }
    }


def create_action(time: float, name: str = "", original_index: int = None) -> Dict[str, Any]:
    """Create a new action with the given time and optional name"""
    action = {
        "time": time,
        "name": name,
        "commands": []
    }
    if original_index is not None:
        action["original_index"] = original_index
    return action


def midi_note_to_name(note_num: int) -> str:
    """
    Convert MIDI note number to note name using scientific pitch notation (SPN).
    
    Args:
        note_num: MIDI note number (0-127)
        
    Returns:
        Note name in SPN format (e.g., "C4", "F#3", "G9")
    """
    # Clamp to valid MIDI range
    note_num = max(0, min(127, int(note_num)))
    
    # Pitch class table (0-11)
    pitch_classes = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    
    # Get pitch class and octave
    pitch_class = note_num % 12
    octave = (note_num // 12) - 1  # SPN: middle C (60) = C4
    
    return f"{pitch_classes[pitch_class]}{octave}"


def summarize_command(cmd: Command) -> str:
    """Create a human-readable summary of a command"""
    t = cmd.get("type")
    ch = cmd.get("channel", 0) + 1
    if t == "note":
        note_name = midi_note_to_name(cmd.get('note', 60))
        return f"NOTE ch{ch} {note_name} vel={cmd.get('velocity', 100)} {'On' if cmd.get('on', True) else 'Off'}"
    if t == "cc":
        return f"CC ch{ch} #{cmd.get('cc')} val={cmd.get('value')}"
    if t == "channel_pressure":
        return f"CHAN PRESS ch{ch} val={cmd.get('value')}"
    if t == "pitch_bend":
        return f"PITCH ch{ch} v14={cmd.get('value14')}"
    if t == "poly_aftertouch":
        note_name = midi_note_to_name(cmd.get('note', 60))
        return f"POLY AT ch{ch} {note_name} pres={cmd.get('pressure')}"
    if t == "program_change":
        return f"PROG ch{ch} prog={cmd.get('program')} " + \
               (f"(bank {cmd.get('bank_msb','-')}/{cmd.get('bank_lsb','-')})" if cmd.get('use_bank_select') else "")
    if t == "start_tc":
        return f"START TC from {cmd.get('timecode', '00:00:00:00')}"
    if t == "stop_tc":
        return f"STOP TC"
    return f"{t} (unknown)"


class SnapshotEngine:
    """Core engine for timing, scheduling, and command execution"""
    
    def __init__(self,
                 tk_root,  # Tk root (for .after scheduling)
                 midi_io,  # midi_io.MidiIO instance
                 on_send_log: Callable[[str], None]):  # callback for "sent" logs
        self.root = tk_root
        self.midi = midi_io
        self.log_send = on_send_log
        self.session = default_session()
        self.state = "stopped"
        self.start_time = None
        self.pause_time = None
        self.elapsed_prior_pause = 0.0
        self.scheduled = []
        self.progress_timer_id = None
        self.on_progress: Callable[[float, float], None] = lambda e, d: None
        self.current_repeat = 0  # Track current repeat cycle

    # Session management
    @property
    def session(self) -> Session:
        return self._session

    @session.setter
    def session(self, s: Session):
        self._session = s

    def set_duration(self, seconds: float) -> None:
        """Set the cycle duration in seconds"""
        try:
            self.session["cycle_duration"] = max(0.01, float(seconds))
        except Exception:
            pass

    def get_duration(self) -> float:
        """Get the current cycle duration in seconds"""
        return float(self.session["cycle_duration"])

    def set_repeats(self, repeats: int) -> None:
        """Set the number of repeats (1 = single play, 2+ = loop)"""
        try:
            self.session["repeats"] = max(1, int(repeats))
        except Exception:
            pass

    def get_repeats(self) -> int:
        """Get the current number of repeats"""
        return int(self.session.get("repeats", 1))

    def sort_events(self) -> None:
        """Sort events by time"""
        self.session["events"].sort(key=lambda e: float(e.get("time", 0.0)))

    # Transport controls
    def start(self) -> None:
        """Start the engine"""
        if self.state == "running":
            return
        if self.state == "paused":
            paused_for = time.perf_counter() - self.pause_time
            self.start_time += paused_for
            self.state = "running"
            self._schedule_remaining_events()
            self._start_progress_timer()
            return
        self.state = "running"
        self.sort_events()
        self.start_time = time.perf_counter()
        self.elapsed_prior_pause = 0.0
        self.current_repeat = 0  # Reset repeat counter
        self._cancel_all()
        self._schedule_all_events()
        self._start_progress_timer()

    def pause(self) -> None:
        """Pause the engine"""
        if self.state != "running":
            return
        self.state = "paused"
        self.pause_time = time.perf_counter()
        self.elapsed_prior_pause = self.pause_time - self.start_time
        self._cancel_all()
        self._stop_progress_timer()
        self.midi.all_notes_off()

    def stop(self) -> None:
        """Stop the engine and reset to start position"""
        if self.state == "stopped":
            return
        self.state = "stopped"
        self._cancel_all()
        self._stop_progress_timer()
        self.start_time = None
        self.pause_time = None
        self.elapsed_prior_pause = 0.0
        self.current_repeat = 0  # Reset repeat counter
        self.midi.all_notes_off()
        # Reset progress to 0 when stopping
        self.on_progress(0.0, self.get_duration())

    def restart(self) -> None:
        """Restart the engine"""
        self.stop()
        self.start()

    # Immediate testing
    def play_action_now(self, idx: int) -> None:
        """Play a specific action immediately (for testing)"""
        try:
            cmds = self.session["events"][idx].get("commands", [])
        except Exception:
            return
        for cmd in cmds:
            self._send_command(cmd)

    # Internal scheduling methods
    def _schedule_all_events(self):
        """Schedule all events from the beginning"""
        now = time.perf_counter()
        base = self.start_time
        dur = self.get_duration()
        for idx, evt in enumerate(self.session["events"]):
            t = float(evt.get("time", 0.0))
            if t < 0 or t > dur:
                continue
            delay_ms = int(max(0, (base + t - now) * 1000))
            after_id = self.root.after(delay_ms, self._run_event, idx)
            self.scheduled.append((after_id, idx))

    def _schedule_remaining_events(self):
        """Schedule remaining events after pause"""
        now = time.perf_counter()
        base = self.start_time
        elapsed = self.elapsed_prior_pause
        dur = self.get_duration()
        for idx, evt in enumerate(self.session["events"]):
            t = float(evt.get("time", 0.0))
            if t < elapsed or t > dur:
                continue
            delay_ms = int(max(0, (base + t - now) * 1000))
            after_id = self.root.after(delay_ms, self._run_event, idx)
            self.scheduled.append((after_id, idx))

    def _cancel_all(self):
        """Cancel all scheduled events"""
        for after_id, _ in self.scheduled:
            try:
                self.root.after_cancel(after_id)
            except Exception:
                pass
        self.scheduled.clear()

    def _run_event(self, idx):
        """Execute an event by index"""
        try:
            evt = self.session["events"][idx]
        except Exception:
            return
        for cmd in evt.get("commands", []):
            self._send_command(cmd)

    def _send_command(self, cmd: Command):
        """Send a command via MIDI"""
        t = cmd.get("type")
        ch = int(cmd.get("channel", 0))
        if t == "note":
            self.midi.send_note(ch, int(cmd.get("note", 60)), int(cmd.get("velocity", 100)), bool(cmd.get("on", True)))
        elif t == "cc":
            self.midi.send_cc(ch, int(cmd.get("cc", 1)), int(cmd.get("value", 0)))
        elif t == "channel_pressure":
            self.midi.send_channel_pressure(ch, int(cmd.get("value", 0)))
        elif t == "pitch_bend":
            self.midi.send_pitch_bend_raw14(ch, int(cmd.get("value14", 8192)))
        elif t == "poly_aftertouch":
            self.midi.send_poly_aftertouch(ch, int(cmd.get("note", 60)), int(cmd.get("pressure", 0)))
        elif t == "program_change":
            if cmd.get("use_bank_select"):
                self.midi.send_bank_select(ch, cmd.get("bank_msb"), cmd.get("bank_lsb"))
            self.midi.send_program_change(ch, int(cmd.get("program", 0)))
        elif t == "start_tc":
            # Start timecode generator with specified timecode (internal command)
            start_tc = cmd.get("timecode", "00:00:00:00")
            self.log_send(f"START TC from {start_tc}")
            # Control the timecode generator if it's available
            if hasattr(self, 'timecode_generator') and self.timecode_generator:
                try:
                    # Configure with the specified timecode, using current session settings
                    tc_config = self.session.get("timecode_config", {})
                    fps = tc_config.get("fps", 30.0)
                    drop_frame = tc_config.get("drop_frame", False)
                    self.timecode_generator.configure(fps, drop_frame, start_tc)
                    self.timecode_generator.start()
                    self.log_send(f"Timecode generator started from {start_tc}")
                except Exception as e:
                    self.log_send(f"Error starting timecode generator: {e}")
            return  # Don't send as MIDI command
        elif t == "stop_tc":
            # Stop timecode generator (internal command)
            self.log_send("STOP TC")
            # Control the timecode generator if it's available
            if hasattr(self, 'timecode_generator') and self.timecode_generator:
                try:
                    self.timecode_generator.stop()
                    self.log_send("Timecode generator stopped")
                except Exception as e:
                    self.log_send(f"Error stopping timecode generator: {e}")
            return  # Don't send as MIDI command
        else:
            self.log_send(f"UNKNOWN COMMAND: {cmd}")
            return
        self.log_send(f"SEND {summarize_command(cmd)}")

    # Progress timer management
    def _start_progress_timer(self):
        self._stop_progress_timer()  # never run two tick chains
        self._tick_progress()

    def _stop_progress_timer(self):
        if self.progress_timer_id:
            try:
                self.root.after_cancel(self.progress_timer_id)
            except Exception:
                pass
        self.progress_timer_id = None

    def _tick_progress(self):
        """Update progress and schedule next tick"""
        if self.state == "running" and self.start_time is not None:
            elapsed = time.perf_counter() - self.start_time
            duration = self.get_duration()
            remaining = max(0.0, duration - elapsed)
            
            delay_ms = 50
            
            if remaining <= 0.0:
                # Cycle completed
                self.current_repeat += 1
                repeats = self.get_repeats()
                
                if self.current_repeat < repeats:
                    # More repeats needed - restart the cycle
                    # Advance by exactly one cycle so lateness does not add up
                    now = time.perf_counter()
                    self.start_time += duration
                    if now - self.start_time >= duration:
                        self.start_time = now  # stalled too long to catch up
                    self._cancel_all()
                    self._schedule_all_events()
                    self.on_progress(0.0, duration)
                else:
                    # All repeats completed - stop
                    self.state = "stopped"
                    self._stop_progress_timer()
                    self.current_repeat = 0
            else:
                self.on_progress(elapsed, duration)
                # Wake at the cycle boundary rather than up to 50 ms after it
                delay_ms = max(1, min(50, int(remaining * 1000)))
                
            self.progress_timer_id = self.root.after(delay_ms, self._tick_progress)
        elif self.state == "paused":
            self.on_progress(self.elapsed_prior_pause, self.get_duration())
            self.progress_timer_id = self.root.after(200, self._tick_progress)
        else:
            self.on_progress(0.0, self.get_duration())
            self.progress_timer_id = self.root.after(500, self._tick_progress)
