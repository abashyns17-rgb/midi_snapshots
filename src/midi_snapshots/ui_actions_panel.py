#!/usr/bin/env python3
"""
Actions panel UI module for Snapshot MIDI Engine
Reusable Actions editor widget that manages action creation and command editing
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional
from .engine_core import summarize_command, Command


class ActionsPanel(ttk.Frame):
    """Reusable Actions editor widget"""
    
    def __init__(self, master, engine, on_session_changed: Callable[[], None]):
        """
        Args:
            master: Parent widget
            engine: SnapshotEngine instance
            on_session_changed: Callback for parent to refresh timeline tree, etc.
        """
        super().__init__(master)
        self.engine = engine
        self.on_session_changed = on_session_changed
        self.selected_event_index: Optional[int] = None
        
        self._build_ui()
        self._show_param_frame()

    def _build_ui(self):
        """Build the actions panel UI"""
        # Create Action button at the top
        create_frame = ttk.Frame(self)
        create_frame.pack(fill="x", padx=8, pady=(8, 6))
        ttk.Button(create_frame, text="Create Action", command=self.create_action_at_zero).pack(side="left")
        
        # Action creation / selection
        act_hdr = ttk.Labelframe(self, text="Action Controls")
        act_hdr.pack(fill="x", padx=8, pady=(8, 6))
        
        self.selected_event_label = ttk.Label(act_hdr, text="Selected action: (none)")
        self.selected_event_label.pack(side="left", padx=6, pady=6)

        # Action name editing
        name_frame = ttk.Frame(act_hdr)
        name_frame.pack(side="left", padx=(20, 4), pady=6)
        ttk.Label(name_frame, text="Action Name:").pack(side="left")
        self.action_name_var = tk.StringVar()
        self.action_name_entry = ttk.Entry(name_frame, textvariable=self.action_name_var, width=20)
        self.action_name_entry.pack(side="left", padx=(4, 8))
        ttk.Button(name_frame, text="Apply Name", command=self.apply_action_name).pack(side="left", padx=2)

        # Action editing
        edit_frame = ttk.Frame(act_hdr)
        edit_frame.pack(side="left", padx=(20, 4), pady=6)
        ttk.Label(edit_frame, text="Time (s):").pack(side="left")
        self.event_time_var = tk.DoubleVar(value=0.0)
        ttk.Spinbox(edit_frame, from_=0.0, to=3600.0, increment=0.01, width=10,
                    textvariable=self.event_time_var).pack(side="left", padx=(4, 8))
        ttk.Button(edit_frame, text="Apply Time", command=self.apply_action_time).pack(side="left", padx=4)
        ttk.Button(edit_frame, text="Delete Action", command=self.delete_selected_action).pack(side="left", padx=4)
        ttk.Button(edit_frame, text="Play Selected Action", command=self.play_selected_action_now).pack(side="left", padx=(20, 4))

        # Commands list + editor
        cmd_frame = ttk.Labelframe(self, text="Commands in Selected Action")
        cmd_frame.pack(fill="both", expand=True, padx=8, pady=(0, 10))

        left_cmd = ttk.Frame(cmd_frame)
        left_cmd.pack(side="left", fill="y", padx=8, pady=8)
        ttk.Label(left_cmd, text="Commands").pack(anchor="w")
        self.cmd_list = tk.Listbox(left_cmd, height=14, width=60)  # Made much wider
        self.cmd_list.pack(fill="y", expand=False)
        self.cmd_list.bind("<<ListboxSelect>>", self.on_cmd_select)

        btns = ttk.Frame(left_cmd)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Add Command", command=self.add_command_from_editor).pack(side="left", padx=3)
        ttk.Button(btns, text="Delete Command", command=self.delete_selected_command).pack(side="left", padx=3)

        right_editor = ttk.Frame(cmd_frame)
        right_editor.pack(side="left", fill="both", expand=True, padx=10, pady=8)

        # Command editor
        row = 0
        ttk.Label(right_editor, text="Type:").grid(row=row, column=0, sticky="e", padx=6, pady=6)
        self.cmd_type_var = tk.StringVar(value="note")
        self.cmd_type_combo = ttk.Combobox(right_editor, textvariable=self.cmd_type_var,
                                           values=["note", "cc", "channel_pressure", "pitch_bend", "poly_aftertouch", "program_change", "start_tc", "stop_tc"],
                                           state="readonly", width=22)
        self.cmd_type_combo.grid(row=row, column=1, sticky="w", padx=6, pady=6)
        self.cmd_type_combo.bind("<<ComboboxSelected>>", lambda e: self._show_param_frame())

        row += 1
        self.cmd_channel_label = ttk.Label(right_editor, text="Channel (1-16):")
        self.cmd_channel_label.grid(row=row, column=0, sticky="e", padx=6, pady=6)
        self.cmd_channel_var = tk.IntVar(value=1)
        self.cmd_channel_spinbox = ttk.Spinbox(right_editor, from_=1, to=16, textvariable=self.cmd_channel_var, width=6)
        self.cmd_channel_spinbox.grid(row=row, column=1, sticky="w", padx=6, pady=6)

        row += 1
        self.param_container = ttk.Frame(right_editor)
        self.param_container.grid(row=row, column=0, columnspan=2, sticky="nsew", padx=4, pady=4)
        right_editor.columnconfigure(1, weight=1)
        right_editor.rowconfigure(row, weight=1)

        # Parameter frames
        self._create_parameter_frames()

        # Removed redundant buttons - only Add Command and Delete Command are needed

    def _create_parameter_frames(self):
        """Create parameter frames for different command types"""
        # Note parameters
        self.p_note = ttk.Frame(self.param_container)
        self.note_note_var = tk.IntVar(value=60)
        self.note_vel_var = tk.IntVar(value=100)
        self.note_on_var = tk.BooleanVar(value=True)
        
        # Note number input with name display
        note_frame = ttk.Frame(self.p_note)
        note_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        ttk.Label(note_frame, text="Note (0-127):").pack(side="left")
        ttk.Spinbox(note_frame, from_=0, to=127, textvariable=self.note_note_var, width=6, 
                    command=self._update_note_name).pack(side="left", padx=(4, 8))
        self.note_name_label = ttk.Label(note_frame, text="C4", font=("Segoe UI", 9, "bold"))
        self.note_name_label.pack(side="left")
        
        # Bind the spinbox to update note name
        self.note_note_var.trace_add('write', lambda *args: self._update_note_name())
        
        ttk.Label(self.p_note, text="Velocity (0-127):").grid(row=1, column=0, sticky="e", padx=4, pady=4)
        ttk.Spinbox(self.p_note, from_=0, to=127, textvariable=self.note_vel_var, width=6).grid(row=1, column=1, sticky="w", padx=4, pady=4)
        ttk.Checkbutton(self.p_note, text="Note On (unchecked = Note Off)", variable=self.note_on_var).grid(row=2, column=0, columnspan=2, sticky="w", padx=4, pady=4)

        # CC parameters
        self.p_cc = ttk.Frame(self.param_container)
        self.cc_num_var = tk.IntVar(value=74)
        self.cc_val_var = tk.IntVar(value=100)
        ttk.Label(self.p_cc, text="CC number (0-127):").grid(row=0, column=0, sticky="e", padx=4, pady=4)
        ttk.Spinbox(self.p_cc, from_=0, to=127, textvariable=self.cc_num_var, width=6).grid(row=0, column=1, sticky="w", padx=4, pady=4)
        ttk.Label(self.p_cc, text="Value (0-127):").grid(row=1, column=0, sticky="e", padx=4, pady=4)
        ttk.Spinbox(self.p_cc, from_=0, to=127, textvariable=self.cc_val_var, width=6).grid(row=1, column=1, sticky="w", padx=4, pady=4)

        # Channel pressure parameters
        self.p_chp = ttk.Frame(self.param_container)
        self.chp_val_var = tk.IntVar(value=0)
        ttk.Label(self.p_chp, text="Pressure (0-127):").grid(row=0, column=0, sticky="e", padx=4, pady=4)
        ttk.Spinbox(self.p_chp, from_=0, to=127, textvariable=self.chp_val_var, width=6).grid(row=0, column=1, sticky="w", padx=4, pady=4)

        # Pitch bend parameters
        self.p_pb = ttk.Frame(self.param_container)
        self.pb_val14_var = tk.IntVar(value=8192)
        ttk.Label(self.p_pb, text="Pitch (0..16383, center=8192):").grid(row=0, column=0, sticky="e", padx=4, pady=4)
        ttk.Spinbox(self.p_pb, from_=0, to=16383, textvariable=self.pb_val14_var, width=8).grid(row=0, column=1, sticky="w", padx=4, pady=4)

        # Poly aftertouch parameters
        self.p_pat = ttk.Frame(self.param_container)
        self.pat_note_var = tk.IntVar(value=60)
        self.pat_val_var = tk.IntVar(value=0)
        
        # Note number input with name display for poly aftertouch
        pat_note_frame = ttk.Frame(self.p_pat)
        pat_note_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        ttk.Label(pat_note_frame, text="Note (0-127):").pack(side="left")
        ttk.Spinbox(pat_note_frame, from_=0, to=127, textvariable=self.pat_note_var, width=6, 
                    command=self._update_pat_note_name).pack(side="left", padx=(4, 8))
        self.pat_note_name_label = ttk.Label(pat_note_frame, text="C4", font=("Segoe UI", 9, "bold"))
        self.pat_note_name_label.pack(side="left")
        
        # Bind the spinbox to update note name
        self.pat_note_var.trace_add('write', lambda *args: self._update_pat_note_name())
        
        ttk.Label(self.p_pat, text="Pressure (0-127):").grid(row=1, column=0, sticky="e", padx=4, pady=4)
        ttk.Spinbox(self.p_pat, from_=0, to=127, textvariable=self.pat_val_var, width=6).grid(row=1, column=1, sticky="w", padx=4, pady=4)

        # Program Change parameters
        self.p_pc = ttk.Frame(self.param_container)
        self.pc_program_var = tk.IntVar(value=0)
        self.pc_use_bank_var = tk.BooleanVar(value=False)
        self.pc_bank_msb_var = tk.IntVar(value=0)
        self.pc_bank_lsb_var = tk.IntVar(value=0)
        
        # Program number input with 1-128 display
        prog_frame = ttk.Frame(self.p_pc)
        prog_frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        ttk.Label(prog_frame, text="Program (0-127):").pack(side="left")
        ttk.Spinbox(prog_frame, from_=0, to=127, textvariable=self.pc_program_var, width=6, 
                    command=self._update_program_display).pack(side="left", padx=(4, 8))
        self.program_display_label = ttk.Label(prog_frame, text="1", font=("Segoe UI", 9, "bold"))
        self.program_display_label.pack(side="left")
        ttk.Label(prog_frame, text="(shows 1-128; sends 0-127)", font=("Segoe UI", 8)).pack(side="left", padx=(8, 0))
        
        # Bind the spinbox to update program display
        self.pc_program_var.trace_add('write', lambda *args: self._update_program_display())
        
        # Bank select checkbox
        ttk.Checkbutton(self.p_pc, text="Use Bank Select", variable=self.pc_use_bank_var, 
                       command=self._toggle_bank_select).grid(row=1, column=0, columnspan=2, sticky="w", padx=4, pady=4)
        
        # Bank MSB
        ttk.Label(self.p_pc, text="Bank MSB (0-127):").grid(row=2, column=0, sticky="e", padx=4, pady=4)
        self.pc_msb_spinbox = ttk.Spinbox(self.p_pc, from_=0, to=127, textvariable=self.pc_bank_msb_var, width=6)
        self.pc_msb_spinbox.grid(row=2, column=1, sticky="w", padx=4, pady=4)
        
        # Bank LSB
        ttk.Label(self.p_pc, text="Bank LSB (0-127):").grid(row=3, column=0, sticky="e", padx=4, pady=4)
        self.pc_lsb_spinbox = ttk.Spinbox(self.p_pc, from_=0, to=127, textvariable=self.pc_bank_lsb_var, width=6)
        self.pc_lsb_spinbox.grid(row=3, column=1, sticky="w", padx=4, pady=4)
        
        # Initially disable bank select controls
        self._toggle_bank_select()

        # Start TC parameters
        self.p_start_tc = ttk.Frame(self.param_container)
        self.start_tc_timecode_var = tk.StringVar(value="00:00:00:00")
        ttk.Label(self.p_start_tc, text="Start Timecode:", 
                 font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="e", padx=4, pady=4)
        ttk.Entry(self.p_start_tc, textvariable=self.start_tc_timecode_var, width=15).grid(row=0, column=1, sticky="w", padx=4, pady=4)
        ttk.Label(self.p_start_tc, text="Format: HH:MM:SS:FF or HH:MM:SS;FF (drop-frame)", 
                 font=("Segoe UI", 8)).grid(row=1, column=0, columnspan=2, sticky="w", padx=4, pady=2)
        ttk.Label(self.p_start_tc, text="Internal command - no MIDI channel required", 
                 font=("Segoe UI", 8), foreground="gray").grid(row=2, column=0, columnspan=2, sticky="w", padx=4, pady=2)

        # Stop TC parameters
        self.p_stop_tc = ttk.Frame(self.param_container)
        ttk.Label(self.p_stop_tc, text="Stop Timecode Generator", 
                 font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=4, pady=4)
        ttk.Label(self.p_stop_tc, text="Internal command - no MIDI channel required", 
                 font=("Segoe UI", 8), foreground="gray").grid(row=1, column=0, columnspan=2, sticky="w", padx=4, pady=2)

        self.param_frames = {
            "note": self.p_note,
            "cc": self.p_cc,
            "channel_pressure": self.p_chp,
            "pitch_bend": self.p_pb,
            "poly_aftertouch": self.p_pat,
            "program_change": self.p_pc,
            "start_tc": self.p_start_tc,
            "stop_tc": self.p_stop_tc
        }

    # Selection API (called by parent when user selects an Action in the left tree)
    def load_action(self, action_index: int) -> None:
        """Load an action into the editor"""
        try:
            evt = self.engine.session["events"][action_index]
        except Exception:
            self.clear()
            return
        self.selected_event_index = action_index
        
        # Update action name and label
        action_name = evt.get("name", "")
        if action_name:
            self.selected_event_label.config(text=f"Selected action: {action_name}")
        else:
            # Use original_index if available, otherwise use current position
            original_index = evt.get("original_index", action_index)
            self.selected_event_label.config(text=f"Selected action: Action {original_index + 1}")
        
        self.action_name_var.set(action_name)
        self.event_time_var.set(float(evt.get("time", 0.0)))
        self.cmd_list.delete(0, "end")
        for cmd in evt.get("commands", []):
            self.cmd_list.insert("end", summarize_command(cmd))

    def clear(self) -> None:
        """Clear the actions panel"""
        self.selected_event_index = None
        self.selected_event_label.config(text="Selected action: (none)")
        self.action_name_var.set("")
        self.event_time_var.set(0.0)
        self.cmd_list.delete(0, "end")

    # Action management
    def create_action_at_zero(self):
        """Create a new action at time 0.0s"""
        from .engine_core import create_action
        # Assign original_index based on current position in the list
        original_index = len(self.engine.session["events"])
        self.engine.session["events"].append(create_action(0.0, original_index=original_index))
        self._refresh_and_select(self.engine.session["events"][-1])

    def _refresh_and_select(self, action):
        """Refresh the parent, which re-sorts events, then reselect the same action"""
        self.on_session_changed()
        events = self.engine.session["events"]
        self.load_action(next(i for i, evt in enumerate(events) if evt is action))

    def apply_action_name(self):
        """Apply the name change to the selected action"""
        if self.selected_event_index is None:
            return
        new_name = self.action_name_var.get().strip()
        action = self.engine.session["events"][self.selected_event_index]
        action["name"] = new_name
        self._refresh_and_select(action)

    def apply_action_time(self):
        """Apply the time change to the selected action"""
        if self.selected_event_index is None:
            return
        t = float(self.event_time_var.get())
        
        # Validate that the time doesn't exceed cycle duration
        cycle_duration = self.engine.get_duration()
        if t > cycle_duration:
            messagebox.showwarning("Invalid Time", 
                                 f"Action start time ({t:.3f}s) exceeds cycle duration ({cycle_duration:.3f}s).\n"
                                 f"Actions can only be created within the cycle duration.")
            return
            
        action = self.engine.session["events"][self.selected_event_index]
        action["time"] = t
        self._refresh_and_select(action)

    def delete_selected_action(self):
        """Delete the selected action"""
        if self.selected_event_index is None:
            return
        del self.engine.session["events"][self.selected_event_index]
        self.on_session_changed()
        self.clear()

    def play_selected_action_now(self):
        """Play the selected action immediately"""
        if self.selected_event_index is None:
            return
        self.engine.play_action_now(self.selected_event_index)

    # Command management
    def on_cmd_select(self, event=None):
        """Handle command selection"""
        self.load_selected_command_into_editor()

    def load_selected_command_into_editor(self):
        """Load the selected command into the editor"""
        if self.selected_event_index is None:
            return
        sel = self.cmd_list.curselection()
        if not sel:
            return
        j = sel[0]
        cmds = self.engine.session["events"][self.selected_event_index].get("commands", [])
        if not (0 <= j < len(cmds)):
            return
        cmd = cmds[j]
        self.cmd_type_var.set(cmd.get("type", "note"))
        # Only set channel for MIDI commands
        if cmd.get("type") not in ["start_tc", "stop_tc"]:
            self.cmd_channel_var.set(int(cmd.get("channel", 0)) + 1)
        self._show_param_frame()
        t = self.cmd_type_var.get()
        if t == "note":
            self.note_note_var.set(int(cmd.get("note", 60)))
            self.note_vel_var.set(int(cmd.get("velocity", 100)))
            self.note_on_var.set(bool(cmd.get("on", True)))
            self._update_note_name()
        elif t == "cc":
            self.cc_num_var.set(int(cmd.get("cc", 74)))
            self.cc_val_var.set(int(cmd.get("value", 100)))
        elif t == "channel_pressure":
            self.chp_val_var.set(int(cmd.get("value", 0)))
        elif t == "pitch_bend":
            self.pb_val14_var.set(int(cmd.get("value14", 8192)))
        elif t == "poly_aftertouch":
            self.pat_note_var.set(int(cmd.get("note", 60)))
            self.pat_val_var.set(int(cmd.get("pressure", 0)))
            self._update_pat_note_name()
        elif t == "program_change":
            self.pc_program_var.set(int(cmd.get("program", 0)))
            self.pc_use_bank_var.set(bool(cmd.get("use_bank_select", False)))
            self.pc_bank_msb_var.set(int(cmd.get("bank_msb", 0)))
            self.pc_bank_lsb_var.set(int(cmd.get("bank_lsb", 0)))
            self._update_program_display()
            self._toggle_bank_select()
        elif t == "start_tc":
            self.start_tc_timecode_var.set(cmd.get("timecode", "00:00:00:00"))
        elif t == "stop_tc":
            # No parameters to load for stop_tc
            pass

    def build_cmd_from_editor(self) -> Optional[Command]:
        """Build a command dict from the current editor state"""
        t = self.cmd_type_var.get()
        ch = max(1, min(16, int(self.cmd_channel_var.get()))) - 1
        if t == "note":
            return {"type": "note", "channel": ch,
                    "note": int(self.note_note_var.get()),
                    "velocity": int(self.note_vel_var.get()),
                    "on": bool(self.note_on_var.get())}
        if t == "cc":
            return {"type": "cc", "channel": ch,
                    "cc": int(self.cc_num_var.get()),
                    "value": int(self.cc_val_var.get())}
        if t == "channel_pressure":
            return {"type": "channel_pressure", "channel": ch,
                    "value": int(self.chp_val_var.get())}
        if t == "pitch_bend":
            return {"type": "pitch_bend", "channel": ch,
                    "value14": int(self.pb_val14_var.get())}
        if t == "poly_aftertouch":
            return {"type": "poly_aftertouch", "channel": ch,
                    "note": int(self.pat_note_var.get()),
                    "pressure": int(self.pat_val_var.get())}
        if t == "program_change":
            cmd = {"type": "program_change", "channel": ch,
                   "program": int(self.pc_program_var.get())}
            if self.pc_use_bank_var.get():
                cmd["use_bank_select"] = True
                cmd["bank_msb"] = int(self.pc_bank_msb_var.get())
                cmd["bank_lsb"] = int(self.pc_bank_lsb_var.get())
            return cmd
        if t == "start_tc":
            return {"type": "start_tc", "timecode": self.start_tc_timecode_var.get().strip()}
        if t == "stop_tc":
            return {"type": "stop_tc"}
        return None

    def add_command_from_editor(self):
        """Add a command from the editor to the selected action"""
        if self.selected_event_index is None:
            messagebox.showinfo("Select Action", "Select an action first.")
            return
        cmd = self.build_cmd_from_editor()
        if not cmd:
            return
        
        # Check for duplicate commands
        if self._is_duplicate_command(cmd):
            messagebox.showwarning("Duplicate Command", "This command already exists in the action. Each action can only contain unique commands.")
            return
            
        # Add the command
        self.engine.session["events"][self.selected_event_index].setdefault("commands", []).append(cmd)
        
        # Refresh the command list without losing focus
        self._refresh_command_list()
        
        # Notify parent to refresh timeline tree
        self.on_session_changed()
        
        # Select the newly added command in the list
        new_cmd_index = len(self.engine.session["events"][self.selected_event_index]["commands"]) - 1
        self.cmd_list.selection_clear(0, "end")
        self.cmd_list.selection_set(new_cmd_index)
        self.cmd_list.see(new_cmd_index)

    def delete_selected_command(self):
        """Delete the selected command"""
        if self.selected_event_index is None:
            return
        sel = self.cmd_list.curselection()
        if not sel:
            return
        j = sel[0]
        del self.engine.session["events"][self.selected_event_index]["commands"][j]
        
        # Refresh the command list
        self._refresh_command_list()
        
        # Notify parent to refresh timeline tree
        self.on_session_changed()
        
        # Select the next command if available, or the previous one
        if j < self.cmd_list.size():
            self.cmd_list.selection_set(j)
        elif j > 0:
            self.cmd_list.selection_set(j - 1)

    def _is_duplicate_command(self, new_cmd: Command) -> bool:
        """Check if a command already exists in the current action"""
        if self.selected_event_index is None:
            return False
        
        existing_commands = self.engine.session["events"][self.selected_event_index].get("commands", [])
        
        for existing_cmd in existing_commands:
            if self._commands_are_equal(new_cmd, existing_cmd):
                return True
        return False

    def _commands_are_equal(self, cmd1: Command, cmd2: Command) -> bool:
        """Check if two commands are functionally identical"""
        # Compare all relevant fields based on command type
        if cmd1.get("type") != cmd2.get("type"):
            return False
        if cmd1.get("channel") != cmd2.get("channel"):
            return False
            
        cmd_type = cmd1.get("type")
        if cmd_type == "note":
            return (cmd1.get("note") == cmd2.get("note") and 
                    cmd1.get("velocity") == cmd2.get("velocity") and
                    cmd1.get("on") == cmd2.get("on"))
        elif cmd_type == "cc":
            return (cmd1.get("cc") == cmd2.get("cc") and 
                    cmd1.get("value") == cmd2.get("value"))
        elif cmd_type == "channel_pressure":
            return cmd1.get("value") == cmd2.get("value")
        elif cmd_type == "pitch_bend":
            return cmd1.get("value14") == cmd2.get("value14")
        elif cmd_type == "poly_aftertouch":
            return (cmd1.get("note") == cmd2.get("note") and 
                    cmd1.get("pressure") == cmd2.get("pressure"))
        elif cmd_type == "program_change":
            return (cmd1.get("program") == cmd2.get("program") and
                    cmd1.get("use_bank_select") == cmd2.get("use_bank_select") and
                    cmd1.get("bank_msb") == cmd2.get("bank_msb") and
                    cmd1.get("bank_lsb") == cmd2.get("bank_lsb"))
        
        return False

    def _update_note_name(self):
        """Update the note name display for regular notes"""
        from .engine_core import midi_note_to_name
        note_num = self.note_note_var.get()
        note_name = midi_note_to_name(note_num)
        self.note_name_label.config(text=note_name)

    def _update_pat_note_name(self):
        """Update the note name display for poly aftertouch"""
        from .engine_core import midi_note_to_name
        note_num = self.pat_note_var.get()
        note_name = midi_note_to_name(note_num)
        self.pat_note_name_label.config(text=note_name)

    def _update_program_display(self):
        """Update the program display to show 1-128 range"""
        program_num = self.pc_program_var.get()
        display_num = program_num + 1  # Convert 0-127 to 1-128
        self.program_display_label.config(text=str(display_num))

    def _toggle_bank_select(self):
        """Enable/disable bank select controls based on checkbox"""
        use_bank = self.pc_use_bank_var.get()
        state = "normal" if use_bank else "disabled"
        self.pc_msb_spinbox.config(state=state)
        self.pc_lsb_spinbox.config(state=state)

    def _refresh_command_list(self):
        """Refresh the command list without changing the selected action"""
        if self.selected_event_index is None:
            return
        
        # Store current selection
        current_selection = self.cmd_list.curselection()
        
        # Clear and repopulate the list
        self.cmd_list.delete(0, "end")
        for cmd in self.engine.session["events"][self.selected_event_index].get("commands", []):
            from .engine_core import summarize_command
            self.cmd_list.insert("end", summarize_command(cmd))
        
        # Restore selection if it was valid
        if current_selection and current_selection[0] < self.cmd_list.size():
            self.cmd_list.selection_set(current_selection[0])

    def _show_param_frame(self):
        """Show the appropriate parameter frame for the selected command type"""
        for f in self.param_frames.values():
            f.grid_forget()
        t = self.cmd_type_var.get()
        self.param_frames[t].grid(row=0, column=0, columnspan=2, sticky="nsew")
        
        # Hide channel field for internal commands
        if t in ["start_tc", "stop_tc"]:
            self.cmd_channel_label.grid_remove()
            self.cmd_channel_var.set(1)  # Set default channel
            self.cmd_channel_spinbox.grid_remove()
        else:
            self.cmd_channel_label.grid()
            self.cmd_channel_spinbox.grid()
        
        # Update note names when switching frames
        if t == "note":
            self._update_note_name()
        elif t == "poly_aftertouch":
            self._update_pat_note_name()
        elif t == "program_change":
            self._update_program_display()
            self._toggle_bank_select()
