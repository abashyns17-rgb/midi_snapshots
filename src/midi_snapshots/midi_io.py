#!/usr/bin/env python3
"""
MIDI I/O module for Snapshot MIDI Engine
Handles port discovery, opening/closing, and message sending/receiving
"""

import queue
import sys
import mido
from typing import Optional, List


class MidiIO:
    """Encapsulates all MIDI I/O operations"""
    
    def __init__(self, on_recv_callback=None, on_error=None):
        self.out_port_name: Optional[str] = None
        self.out: Optional[mido.ports.BaseOutput] = None
        self.in_port_name: Optional[str] = None
        self.inport: Optional[mido.ports.BaseInput] = None
        self.recv_queue: queue.Queue = queue.Queue()  # of mido.Message
        self._on_recv_callback = on_recv_callback
        # on_error(title, message): the UI shows a dialog, everything else prints
        self._on_error = on_error or (
            lambda title, message: print(f"{title}: {message}", file=sys.stderr))

    def list_outputs(self) -> List[str]:
        """Get list of available MIDI output ports"""
        try:
            return mido.get_output_names()
        except Exception:
            return []

    def list_inputs(self) -> List[str]:
        """Get list of available MIDI input ports"""
        try:
            return mido.get_input_names()
        except Exception:
            return []

    def open_output(self, name: str) -> bool:
        """Open a MIDI output port by name"""
        self.close_output()
        if not name:
            return False
        try:
            self.out = mido.open_output(name)
            self.out_port_name = name
            return True
        except Exception as e:
            self._on_error("MIDI Output Error", f"Could not open output '{name}'.\n\n{e}")
            self.out = None
            self.out_port_name = None
            return False

    def close_output(self) -> None:
        """Close the current MIDI output port"""
        if self.out:
            try:
                self.out.close()
            except Exception:
                pass
        self.out = None
        self.out_port_name = None

    def open_input(self, name: str) -> bool:
        """Open a MIDI input port by name"""
        self.close_input()
        if not name:
            return False
        try:
            def cb(msg):
                self.recv_queue.put(msg)
                if self._on_recv_callback:
                    pass  # Callback can be used for additional processing
            self.inport = mido.open_input(name, callback=cb)
            self.in_port_name = name
            return True
        except Exception as e:
            self._on_error("MIDI Input Error", f"Could not open input '{name}'.\n\n{e}")
            self.inport = None
            self.in_port_name = None
            return False

    def close_input(self) -> None:
        """Close the current MIDI input port"""
        if self.inport:
            try:
                self.inport.close()
            except Exception:
                pass
        self.inport = None
        self.in_port_name = None

    # ---- Send helpers (all clamp params into valid ranges) ----
    
    def send_note(self, channel: int, note: int, velocity: int, on: bool) -> None:
        """Send a note on/off message"""
        if not self.out:
            return
        channel = max(0, min(15, int(channel)))
        self.out.send(mido.Message('note_on' if on else 'note_off',
                                   channel=channel, note=note & 0x7F,
                                   velocity=max(0, min(127, int(velocity)))))

    def send_cc(self, channel: int, cc: int, value: int) -> None:
        """Send a control change message"""
        if not self.out:
            return
        channel = max(0, min(15, int(channel)))
        self.out.send(mido.Message('control_change', channel=channel,
                                   control=cc & 0x7F, value=max(0, min(127, int(value)))))

    def send_channel_pressure(self, channel: int, pressure: int) -> None:
        """Send a channel pressure (aftertouch) message"""
        if not self.out:
            return
        channel = max(0, min(15, int(channel)))
        self.out.send(mido.Message('aftertouch', channel=channel,
                                   value=max(0, min(127, int(pressure)))))

    def send_pitch_bend_raw14(self, channel: int, value14: int) -> None:
        """Send a pitch bend message (raw 14-bit value)"""
        if not self.out:
            return
        channel = max(0, min(15, int(channel)))
        v14 = max(0, min(16383, int(value14)))
        pitch = v14 - 8192
        self.out.send(mido.Message('pitchwheel', channel=channel, pitch=pitch))

    def send_poly_aftertouch(self, channel: int, note: int, pressure: int) -> None:
        """Send a polyphonic aftertouch message"""
        if not self.out:
            return
        channel = max(0, min(15, int(channel)))
        self.out.send(mido.Message('polytouch', channel=channel,
                                   note=note & 0x7F, value=max(0, min(127, int(pressure)))))

    def send_program_change(self, channel: int, program: int) -> None:
        """Send a program change message"""
        if not self.out:
            return
        ch = max(0, min(15, int(channel)))
        prg = max(0, min(127, int(program)))
        self.out.send(mido.Message('program_change', channel=ch, program=prg))

    def send_bank_select(self, channel: int, msb: Optional[int], lsb: Optional[int]) -> None:
        """Send bank select messages (CC0 for MSB, CC32 for LSB)"""
        if not self.out:
            return
        ch = max(0, min(15, int(channel)))
        if msb is not None:
            self.send_cc(ch, 0, max(0, min(127, int(msb))))   # CC0
        if lsb is not None:
            self.send_cc(ch, 32, max(0, min(127, int(lsb))))  # CC32

    def all_notes_off(self, channel: Optional[int] = None) -> None:
        """Send all notes off message (CC 123)"""
        if not self.out:
            return
        if channel is None:
            for ch in range(16):
                self.send_cc(ch, 123, 0)
        else:
            self.send_cc(channel, 123, 0)
