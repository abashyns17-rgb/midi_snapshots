#!/usr/bin/env python3
"""
Timecode Generator - Core implementation
Supports SMPTE timecode with drop-frame and non-drop-frame modes
"""

from fractions import Fraction
from dataclasses import dataclass
from typing import Union, Optional


@dataclass
class TimecodeConfig:
    """Configuration for timecode generation"""
    fps: Fraction              # e.g., Fraction(30000,1001) for 29.97
    drop_frame: bool           # only valid for 29.97/59.94
    df_semicolon: bool = True  # render ;FF when DF
    wrap_24h: bool = True      # if True, HH%=24 in formatting


class Timecode:
    """SMPTE timecode implementation with drop-frame support"""
    
    def __init__(self, fps: Union[float, Fraction, int], drop_frame: bool = False, 
                 start: str = "00:00:00:00", use_semicolon_for_df: bool = True):
        """
        Initialize timecode generator
        
        Args:
            fps: Frames per second (supports fractional rates like 29.97, 23.976)
            drop_frame: Enable drop-frame mode (only valid for 29.97 and 59.94)
            start: Starting timecode as "HH:MM:SS:FF" or "HH:MM:SS;FF" (for DF)
            use_semicolon_for_df: Use semicolon for frames when in drop-frame mode
        """
        # Convert fps to Fraction for precision
        if isinstance(fps, (int, float)):
            if fps == 29.97:
                self.fps = Fraction(30000, 1001)
            elif fps == 23.976:
                self.fps = Fraction(24000, 1001)
            elif fps == 59.94:
                self.fps = Fraction(60000, 1001)
            else:
                self.fps = Fraction(fps)
        else:
            self.fps = fps
        
        # Validate drop-frame settings
        self.drop_frame = drop_frame
        if self.drop_frame:
            if self.fps not in [Fraction(30000, 1001), Fraction(60000, 1001)]:
                raise ValueError("Drop-frame only valid for 29.97 or 59.94 fps")
        
        self.use_semicolon_for_df = use_semicolon_for_df
        
        # Initialize with start time
        self.set(start)
    
    def set(self, hh_or_str, mm=None, ss=None, ff=None) -> None:
        """Set timecode from string 'HH:MM:SS:FF' or individual int components (hh, mm, ss, ff)"""
        if isinstance(hh_or_str, str):
            self._parse_timecode_string(hh_or_str)
        else:
            self._validate_timecode_components(hh_or_str, mm, ss, ff)
            self._hh, self._mm, self._ss, self._ff = hh_or_str, mm, ss, ff
    
    def set_frames(self, total_frames: int) -> None:
        """Set timecode from total frame count since 00:00:00:00"""
        if self.drop_frame:
            self._frames_to_df_timecode(total_frames)
        else:
            self._frames_to_ndf_timecode(total_frames)
    
    def to_string(self) -> str:
        """Return timecode as formatted string"""
        frame_separator = ";" if (self.drop_frame and self.use_semicolon_for_df) else ":"
        return f"{self._hh:02d}:{self._mm:02d}:{self._ss:02d}{frame_separator}{self._ff:02d}"
    
    def to_frames(self) -> int:
        """Return absolute frame count since 00:00:00:00"""
        if self.drop_frame:
            return self._df_timecode_to_frames()
        else:
            return self._ndf_timecode_to_frames()
    
    def add_frames(self, n: int) -> None:
        """Move forward/backward by n frames"""
        current_frames = self.to_frames()
        new_frames = current_frames + n
        self.set_frames(new_frames)
    
    def add_seconds(self, s: float) -> None:
        """Move forward/backward by s seconds (converts to frames, rounded)"""
        frames = round(s * float(self.fps))
        self.add_frames(frames)
    
    def _validate_timecode_components(self, hh: int, mm: int, ss: int, ff: int) -> None:
        """Validate timecode components"""
        if not (0 <= hh <= 23):
            raise ValueError(f"Hours must be 0-23, got {hh}")
        if not (0 <= mm <= 59):
            raise ValueError(f"Minutes must be 0-59, got {mm}")
        if not (0 <= ss <= 59):
            raise ValueError(f"Seconds must be 0-59, got {ss}")
        
        # Get nominal fps for frame validation
        nominal_fps = self._get_nominal_fps()
        if not (0 <= ff < nominal_fps):
            raise ValueError(f"Frames must be 0-{nominal_fps-1}, got {ff}")
        
        # Drop-frame validation
        if self.drop_frame:
            self._validate_drop_frame_components(mm, ss, ff)
    
    def _validate_drop_frame_components(self, mm: int, ss: int, ff: int) -> None:
        """Validate drop-frame specific constraints"""
        drop = self._get_drop_count()
        
        # Check if this minute should have dropped frames
        if mm % 10 != 0 and ss == 0:  # Minutes 1-9 of each 10-minute block
            if ff < drop:
                raise ValueError(f"Frame {ff} is dropped in minute {mm} (drop-frame mode)")
    
    def _parse_timecode_string(self, tc_str: str) -> None:
        """Parse timecode string HH:MM:SS:FF or HH:MM:SS;FF"""
        tc_str = tc_str.strip()
        
        # Determine separator
        if ";" in tc_str:
            if not self.drop_frame:
                raise ValueError("Semicolon separator only valid in drop-frame mode")
            parts = tc_str.split(";")
            if len(parts) != 2:
                raise ValueError("Invalid timecode format")
            time_part, ff_part = parts
            ff = int(ff_part)
            # Parse time components
            time_components = time_part.split(":")
            if len(time_components) != 3:
                raise ValueError("Invalid timecode format")
        else:
            parts = tc_str.split(":")
            if len(parts) != 4:
                raise ValueError("Invalid timecode format")
            time_components = parts[:-1]
            ff = int(parts[-1])
        
        hh, mm, ss = map(int, time_components)
        self._validate_timecode_components(hh, mm, ss, ff)
        self._hh, self._mm, self._ss, self._ff = hh, mm, ss, ff
    
    def _get_nominal_fps(self) -> int:
        """Get the nominal integer fps for counting"""
        if self.fps == Fraction(30000, 1001):  # 29.97
            return 30
        elif self.fps == Fraction(60000, 1001):  # 59.94
            return 60
        elif self.fps == Fraction(24000, 1001):  # 23.976
            return 24
        else:
            return int(round(float(self.fps)))
    
    def _get_drop_count(self) -> int:
        """Get number of frames dropped per minute in drop-frame mode"""
        if self.fps == Fraction(30000, 1001):  # 29.97
            return 2
        elif self.fps == Fraction(60000, 1001):  # 59.94
            return 4
        else:
            return 0
    
    def _frames_to_ndf_timecode(self, total_frames: int) -> None:
        """Convert total frames to non-drop-frame timecode"""
        fps_i = self._get_nominal_fps()
        
        frames_per_hour = fps_i * 3600
        frames_per_minute = fps_i * 60
        frames_per_second = fps_i
        
        hh = (total_frames // frames_per_hour) % 24
        rem = total_frames % frames_per_hour
        
        mm = rem // frames_per_minute
        rem = rem % frames_per_minute
        
        ss = rem // frames_per_second
        ff = rem % frames_per_second
        
        self._hh, self._mm, self._ss, self._ff = hh, mm, ss, ff
    
    def _ndf_timecode_to_frames(self) -> int:
        """Convert non-drop-frame timecode to total frames"""
        fps_i = self._get_nominal_fps()
        return ((self._hh * 3600) + (self._mm * 60) + self._ss) * fps_i + self._ff
    
    def _frames_to_df_timecode(self, total_frames: int) -> None:
        """Convert total frames to drop-frame timecode"""
        nominal_fps = self._get_nominal_fps()
        drop = self._get_drop_count()
        
        # Precompute constants
        frames_per_hour = nominal_fps * 60 * 60 - drop * 54
        frames_per_10_minutes = nominal_fps * 60 * 10 - drop * 9
        frames_per_minute_dropped = nominal_fps * 60 - drop
        
        F = total_frames
        
        # Calculate 10-minute blocks
        n10 = F // frames_per_10_minutes
        rem = F % frames_per_10_minutes
        
        # Calculate minutes within current 10-minute block
        mm10 = rem // frames_per_minute_dropped
        if mm10 > 9:
            mm10 = 9
        
        # Calculate frames consumed by these minutes
        f_mm = mm10 * frames_per_minute_dropped
        rem2 = rem - f_mm
        
        # Calculate seconds and frames within current minute
        ss = rem2 // nominal_fps
        ff = rem2 % nominal_fps
        
        # Calculate hours and minutes
        hh = (n10 // 6) % 24
        mm = (n10 % 6) * 10 + mm10
        
        self._hh, self._mm, self._ss, self._ff = hh, mm, ss, ff
    
    def _df_timecode_to_frames(self) -> int:
        """Convert drop-frame timecode to total frames"""
        nominal_fps = self._get_nominal_fps()
        drop = self._get_drop_count()
        
        hh, mm, ss, ff = self._hh, self._mm, self._ss, self._ff
        
        # Calculate 10-minute blocks
        n10 = hh * 6 + (mm // 10)
        mm_in10 = mm % 10
        
        # Calculate dropped frames
        dropped_minutes = min(mm_in10, 9)  # Minutes 0..9 (drop active on 1..9)
        drop_total = dropped_minutes * drop
        
        # Precompute frames per 10-minute block
        frames_per_10_minutes = nominal_fps * 60 * 10 - drop * 9
        
        F = (n10 * frames_per_10_minutes) \
            + (mm_in10 * nominal_fps * 60) \
            - drop_total \
            + (ss * nominal_fps) \
            + ff
        
        return F
    
    def get_config(self) -> TimecodeConfig:
        """Get current configuration"""
        return TimecodeConfig(
            fps=self.fps,
            drop_frame=self.drop_frame,
            df_semicolon=self.use_semicolon_for_df,
            wrap_24h=True
        )


# Convenience functions for common timecode operations
def create_timecode(fps: Union[float, Fraction, int], drop_frame: bool = False, 
                   start: str = "00:00:00:00") -> Timecode:
    """Create a timecode instance with common parameters"""
    return Timecode(fps, drop_frame, start)


def frames_to_timecode_string(fps: Union[float, Fraction, int], frames: int, 
                            drop_frame: bool = False) -> str:
    """Convert frame count to timecode string"""
    tc = Timecode(fps, drop_frame)
    tc.set_frames(frames)
    return tc.to_string()


def timecode_string_to_frames(tc_str: str, fps: Union[float, Fraction, int], 
                            drop_frame: bool = False) -> int:
    """Convert timecode string to frame count"""
    tc = Timecode(fps, drop_frame, tc_str)
    return tc.to_frames()


# Test cases for validation
def test_timecode():
    """Run basic validation tests"""
    print("Testing timecode implementation...")
    
    # Test NDF 30 fps
    tc = Timecode(30, False, "00:10:00:00")
    assert tc.to_frames() == 18000, f"Expected 18000 frames, got {tc.to_frames()}"
    print("[OK] NDF 30 fps test passed")
    
    # Test DF 29.97
    tc = Timecode(29.97, True, "00:10:00;00")
    expected_frames = 17982  # 10 minutes in 29.97 DF
    assert tc.to_frames() == expected_frames, f"Expected {expected_frames} frames, got {tc.to_frames()}"
    print("[OK] DF 29.97 test passed")
    
    # Test DF 29.97 - 1 hour
    tc = Timecode(29.97, True, "01:00:00;00")
    expected_frames = 107892  # 1 hour in 29.97 DF
    assert tc.to_frames() == expected_frames, f"Expected {expected_frames} frames, got {tc.to_frames()}"
    print("[OK] DF 29.97 1-hour test passed")
    
    # Test frame addition
    tc = Timecode(30, False, "00:00:00:00")
    tc.add_frames(30)
    assert tc.to_string() == "00:00:01:00", f"Expected '00:00:01:00', got '{tc.to_string()}'"
    print("[OK] Frame addition test passed")
    
    print("All tests passed!")


if __name__ == "__main__":
    test_timecode()
