#!/usr/bin/env python3
"""
Real-time Timecode Generator
Generates SMPTE timecode in real-time with MIDI output
"""

import contextlib
import ctypes
import sys
import time
import threading
import mido
from typing import Optional, Callable, Union
from fractions import Fraction

from .timecode import Timecode, TimecodeConfig


@contextlib.contextmanager
def _fine_sleep():
    """Ask Windows for 1 ms sleeps; its default can be about 15 ms"""
    winmm = ctypes.WinDLL("winmm") if sys.platform == "win32" else None
    if winmm:
        winmm.timeBeginPeriod(1)
    try:
        yield
    finally:
        if winmm:
            winmm.timeEndPeriod(1)


class TimecodeGenerator:
    """Real-time timecode generator with MIDI output"""
    
    def __init__(self, midi_io, on_timecode_callback: Optional[Callable[[str], None]] = None):
        """
        Initialize timecode generator
        
        Args:
            midi_io: MidiIO instance for MIDI output
            on_timecode_callback: Optional callback for timecode updates (receives timecode string)
        """
        self.midi_io = midi_io
        self.on_timecode_callback = on_timecode_callback
        
        # Generator state
        self.is_running = False
        self.start_time = None
        self.timecode = None
        self.start_offset_frames = 0
        
        # Threading
        self.generator_thread = None
        self.stop_event = threading.Event()
        
        # Configuration
        self.fps = 30.0
        self.drop_frame = False
        self.start_timecode = "00:00:00:00"
        
    def configure(self, fps: Union[float, Fraction, int], drop_frame: bool = False, 
                 start_timecode: str = "00:00:00:00"):
        """
        Configure the timecode generator
        
        Args:
            fps: Frames per second
            drop_frame: Enable drop-frame mode (only valid for 29.97 and 59.94)
            start_timecode: Starting timecode as "HH:MM:SS:FF" or "HH:MM:SS;FF"
        """
        if self.is_running:
            raise RuntimeError("Cannot configure while generator is running")
        
        self.fps = fps
        self.drop_frame = drop_frame
        self.start_timecode = start_timecode
        
        # Initialize timecode object
        self.timecode = Timecode(fps, drop_frame, start_timecode)
        self.start_offset_frames = self.timecode.to_frames()
    
    def start(self):
        """Start the timecode generator"""
        if self.is_running:
            return
        
        if self.timecode is None:
            raise RuntimeError("Generator not configured. Call configure() first.")
        
        self.is_running = True
        self.start_time = time.perf_counter()
        self.stop_event.clear()
        
        # Start generator thread
        self.generator_thread = threading.Thread(target=self._generator_loop, daemon=True)
        self.generator_thread.start()
    
    def stop(self):
        """Stop the timecode generator"""
        if not self.is_running:
            return
        
        self.is_running = False
        self.stop_event.set()
        
        if self.generator_thread and self.generator_thread.is_alive():
            self.generator_thread.join(timeout=1.0)
    
    def pause(self):
        """Pause the timecode generator (maintains current position)"""
        if not self.is_running:
            return
        
        self.is_running = False
        self.stop_event.set()
    
    def resume(self):
        """Resume the timecode generator from current position"""
        if self.is_running:
            return
        
        if self.timecode is None:
            raise RuntimeError("Generator not configured. Call configure() first.")
        
        self.is_running = True
        self.start_time = time.perf_counter() - (self.timecode.to_frames() - self.start_offset_frames) / float(self.timecode.fps)
        self.stop_event.clear()
        
        # Start generator thread
        self.generator_thread = threading.Thread(target=self._generator_loop, daemon=True)
        self.generator_thread.start()
    
    def get_current_timecode(self) -> str:
        """Get current timecode string"""
        if self.timecode is None:
            return "00:00:00:00"
        return self.timecode.to_string()
    
    def get_current_frames(self) -> int:
        """Get current frame count"""
        if self.timecode is None:
            return 0
        return self.timecode.to_frames()
    
    def _generator_loop(self):
        """
        Send one quarter-frame message every quarter of a frame.
        Eight of them carry one position, so a position spans two frames.
        MTC stops at 30 fps: faster timebases are sent at half their rate.
        """
        divisor = 2 if self.timecode.fps > 30 else 1
        fps = self.timecode.fps / divisor
        wire = Timecode(fps, self.drop_frame)
        wire_start = self.start_offset_frames // divisor
        quarters_per_second = float(fps) * 4

        elapsed = time.perf_counter() - self.start_time
        quarter = int(elapsed * quarters_per_second) // 8 * 8
        shown = None
        messages = []

        with _fine_sleep():
            while not self.stop_event.is_set():
                wait = self.start_time + quarter / quarters_per_second - time.perf_counter()
                if wait > 0:
                    time.sleep(min(wait, 0.001))
                    continue
                if wait < -1.0:
                    # Stalled (e.g. the PC slept): rejoin rather than send a burst
                    elapsed = time.perf_counter() - self.start_time
                    quarter = int(elapsed * quarters_per_second) // 8 * 8
                    continue

                if quarter % 8 == 0:
                    wire.set_frames(wire_start + quarter // 4)
                    messages = self._quarter_frames(wire.to_string())
                self._send(messages[quarter % 8])

                frame = self.start_offset_frames + quarter * divisor // 4
                if frame != shown:
                    shown = frame
                    self.timecode.set_frames(frame)
                    if self.on_timecode_callback:
                        try:
                            self.on_timecode_callback(self.timecode.to_string())
                        except Exception as e:
                            print(f"Error in timecode callback: {e}")
                quarter += 1

    def _mtc_rate_code(self):
        """Map selected fps to MTC's 4 legal rate codes"""
        f = float(self.timecode.fps)
        if f > 30:
            f /= 2
        if abs(f - 24.0) < 1e-2 or abs(f - 23.976) < 1e-2:
            return 0b00  # 24 fps (23.976 is signaled as 24)
        if abs(f - 25.0) < 1e-3:
            return 0b01  # 25 fps
        if self.drop_frame and abs(f - 29.97) < 1e-2:
            return 0b10  # 29.97 drop-frame
        # 30 fps (and 29.97 non-drop is signaled as 30)
        return 0b11

    def _quarter_frames(self, timecode_str: str) -> list:
        """The eight quarter-frame messages that encode one position"""
        hh, mm, ss, ff = map(int, timecode_str.replace(";", ":").split(":"))
        hh |= self._mtc_rate_code() << 5  # 0rrhhhhh: rate code + hours
        values = [nibble for part in (ff, ss, mm, hh) for nibble in (part & 0x0F, part >> 4)]
        return [mido.Message('quarter_frame', frame_type=i, frame_value=v)
                for i, v in enumerate(values)]

    def _send(self, msg):
        """Send to the MIDI output, if one is connected"""
        out = self.midi_io.out
        if not out:
            return
        try:
            out.send(msg)
        except Exception as e:
            print(f"Could not send timecode quarter-frame: {e}")


class TimecodeGeneratorConfig:
    """Configuration helper for timecode generator"""
    
    @staticmethod
    def get_common_fps_options():
        """Get list of common fps options"""
        return [
            ("24 fps", 24, False),
            ("25 fps", 25, False),
            ("30 fps", 30, False),
            ("48 fps", 48, False),
            ("50 fps", 50, False),
            ("60 fps", 60, False),
            ("23.976 fps (Film)", 23.976, False),
            ("29.97 fps (NTSC)", 29.97, False),
            ("29.97 fps DF (NTSC)", 29.97, True),
            ("59.94 fps", 59.94, False),
            ("59.94 fps DF", 59.94, True),
        ]
    
    @staticmethod
    def parse_fps_option(option_text: str) -> tuple:
        """Parse fps option text to get (fps, drop_frame)"""
        for name, fps, drop_frame in TimecodeGeneratorConfig.get_common_fps_options():
            if name == option_text:
                return fps, drop_frame
        raise ValueError(f"Unknown fps option: {option_text}")
    
    @staticmethod
    def normalize_start_timecode(timecode_str: str, drop_frame: bool = False) -> str:
        """Use ';' before the frames for drop-frame and ':' everywhere else"""
        tc_str = timecode_str.strip()
        parts = tc_str.replace(";", ":").split(":")
        if len(parts) != 4:
            return tc_str
        return ":".join(parts[:3]) + (";" if drop_frame else ":") + parts[3]

    @staticmethod
    def validate_start_timecode(timecode_str: str, drop_frame: bool = False,
                                fps: Union[float, Fraction, int] = None) -> bool:
        """Validate start timecode string format"""
        if fps is None:
            fps = 29.97 if drop_frame else 30
        try:
            tc_str = TimecodeGeneratorConfig.normalize_start_timecode(timecode_str, drop_frame)
            Timecode(fps, drop_frame, tc_str)
            return True
        except Exception:
            return False


# Test function
def test_timecode_generator():
    """Test the timecode generator"""
    print("Testing timecode generator...")
    
    # Mock MIDI I/O for testing
    class MockMidiIO:
        def __init__(self):
            self.out = None
            self.messages = []
        
        def send(self, msg):
            self.messages.append(msg)
    
    class MockMidiIOWrapper:
        def __init__(self):
            self.out = MockMidiIO()
    
    # Create generator
    midi_io = MockMidiIOWrapper()
    generator = TimecodeGenerator(midi_io)
    
    # Configure and test
    generator.configure(30.0, False, "00:00:00:00")
    assert generator.get_current_timecode() == "00:00:00:00"
    print("[OK] Initial timecode test passed")
    
    # Test start/stop
    generator.start()
    time.sleep(0.1)  # Let it run briefly
    generator.stop()
    print("[OK] Start/stop test passed")
    
    print("All timecode generator tests passed!")


if __name__ == "__main__":
    test_timecode_generator()
