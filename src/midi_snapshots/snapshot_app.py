#!/usr/bin/env python3
"""
Snapshot MIDI Engine — Main Application
Tkinter GUI shell that composes all components together
"""

import json
import time
import queue
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# Optional modern theme
try:
    from ttkbootstrap import Style
    ttkbootstrap_available = True
except ImportError:
    ttkbootstrap_available = False

try:
    import sv_ttk  # pip install sv-ttk
except Exception:
    sv_ttk = None

# Import our modules
from .midi_io import MidiIO
from .engine_core import SnapshotEngine, default_session, APP_FILE_VERSION
from .ui_actions_panel import ActionsPanel
from .timecode_generator import TimecodeGenerator, TimecodeGeneratorConfig

APP_TITLE = "Snapshot MIDI Engine"


class SnapshotApp(tk.Tk):
    """Main application window"""
    
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1220x760")

        # Initialize theming
        self._setup_theming()

        # Initialize core components
        self.midi = MidiIO(on_error=messagebox.showerror)
        self.engine = SnapshotEngine(self, self.midi, on_send_log=self.log_sent)
        self.engine.on_progress = self.update_progress
        
        # Initialize timecode generator
        self.timecode_generator = TimecodeGenerator(self.midi, on_timecode_callback=self.log_timecode)
        self.timecode_enabled = False
        
        # Connect timecode generator to engine for event control
        self.engine.timecode_generator = self.timecode_generator

        # Build UI
        self._build_ui()
        self._apply_theme_default()
        
        # Initialize
        self.refresh_ports()
        self.poll_incoming_queue()
        
        # Load timecode configuration from session
        self.load_timecode_from_session()
        
        # Set up cleanup on window close
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def _setup_theming(self):
        """Setup theming system"""
        if ttkbootstrap_available:
            self.style = Style(theme="darkly")  # Default to darkly theme
            # Configure ttkbootstrap-compatible font settings
            self.style.configure("TLabel", font=("Segoe UI", 10))
            self.style.configure("TButton", font=("Segoe UI", 10), padding=(10, 6))
            self.style.configure("TCombobox", font=("Segoe UI", 10), padding=4)
            self.style.configure("TSpinbox", font=("Segoe UI", 10), padding=4)
            self.style.configure("Treeview", font=("Segoe UI", 10), rowheight=26)
        else:
            self.style = None
            # Modern font polish (Windows: Segoe UI) - fallback for non-ttkbootstrap
            self.option_add("*Font", "{Segoe UI} 10")
            self.option_add("*TButton.Padding", "10 6")
            self.option_add("*TNotebook.TabPadding", "12 6")

    def _apply_theme_default(self):
        """Apply default theme settings"""
        if ttkbootstrap_available:
            # ttkbootstrap Style is already initialized in _setup_theming
            pass
        elif sv_ttk:
            try:
                sv_ttk.set_theme("dark")
            except Exception:
                pass
            # tweak widget sizes for sv-ttk fallback
            style = ttk.Style(self)
            style.configure("Treeview", rowheight=26)
            style.configure("TButton", padding=(10, 6))
            style.configure("TCombobox", padding=4)
            style.configure("TSpinbox", padding=4)
        else:
            # System theme fallback - configure basic styles
            style = ttk.Style(self)
            style.configure("Treeview", rowheight=26)
            style.configure("TButton", padding=(10, 6))
            style.configure("TCombobox", padding=4)
            style.configure("TSpinbox", padding=4)

    def _build_ui(self):
        """Build the main UI"""
        # Top: Ports + Theme
        self._build_header_ports()
        
        # Transport + Duration + Session
        self._build_transport_bar()
        
        # Timecode Generator Controls
        self._build_timecode_controls()
        
        # Progress
        self._build_progress()
        
        # Split view: left tree + right notebook
        self._build_split_view()

    def _build_header_ports(self):
        """Build the MIDI ports and theme header"""
        top = ttk.Frame(self)
        top.pack(fill="x", padx=12, pady=10)
        
        ttk.Label(top, text="MIDI OUT:").pack(side="left")
        self.out_var = tk.StringVar()
        self.out_combo = ttk.Combobox(top, textvariable=self.out_var, width=40, state="readonly")
        self.out_combo.pack(side="left", padx=6)
        self.out_button = ttk.Button(top, text="Connect OUT", command=self.toggle_out)
        self.out_button.pack(side="left", padx=(0, 14))

        ttk.Label(top, text="MIDI IN (monitor):").pack(side="left")
        self.in_var = tk.StringVar()
        self.in_combo = ttk.Combobox(top, textvariable=self.in_var, width=40, state="readonly")
        self.in_combo.pack(side="left", padx=6)
        self.in_button = ttk.Button(top, text="Connect IN", command=self.toggle_in)
        self.in_button.pack(side="left", padx=(0, 14))
        ttk.Button(top, text="Refresh Ports", command=self.refresh_ports).pack(side="left", padx=10)

        # Theme toggle
        ttk.Label(top, text="Theme:").pack(side="left", padx=(20, 4))
        if ttkbootstrap_available:
            self.theme_var = tk.StringVar(value="darkly")
            theme_combo = ttk.Combobox(top, textvariable=self.theme_var, state="readonly",
                                       values=["darkly", "flatly", "cyborg", "morph", "superhero", "vapor"], width=10)
        elif sv_ttk:
            self.theme_var = tk.StringVar(value="Dark")
            theme_combo = ttk.Combobox(top, textvariable=self.theme_var, state="readonly",
                                       values=["Light", "Dark"], width=8)
        else:
            self.theme_var = tk.StringVar(value="System")
            theme_combo = ttk.Combobox(top, textvariable=self.theme_var, state="readonly",
                                       values=["System"], width=8)
        theme_combo.pack(side="left")
        theme_combo.bind("<<ComboboxSelected>>", self.on_theme_change)

    def _build_transport_bar(self):
        """Build the transport controls"""
        transport = ttk.Frame(self)
        transport.pack(fill="x", padx=12, pady=6)
        
        ttk.Button(transport, text="Start", command=self.engine.start).pack(side="left", padx=4)
        ttk.Button(transport, text="Pause", command=self.engine.pause).pack(side="left", padx=4)
        ttk.Button(transport, text="Stop", command=self.engine.stop).pack(side="left", padx=4)
        ttk.Button(transport, text="Restart", command=self.engine.restart).pack(side="left", padx=4)

        ttk.Label(transport, text="Cycle duration (s):").pack(side="left", padx=(20, 6))
        self.duration_var = tk.DoubleVar(value=self.engine.get_duration())
        self.duration_spinbox = ttk.Spinbox(transport, from_=0.1, to=3600.0, increment=0.1, width=10,
                                           textvariable=self.duration_var)
        self.duration_spinbox.pack(side="left", padx=(0, 6))
        
        # Apply button for duration changes
        ttk.Button(transport, text="Apply", command=self.on_duration_change).pack(side="left", padx=(0, 12))
        
        # Bind Enter key to apply duration changes
        self.duration_spinbox.bind('<Return>', self.on_duration_change)

        # Repeat controls
        ttk.Label(transport, text="Repeats:").pack(side="left", padx=(20, 6))
        self.repeat_var = tk.IntVar(value=self.engine.get_repeats())
        
        # Repeat decrease button
        ttk.Button(transport, text="-", width=3, command=self.decrease_repeats).pack(side="left", padx=(0, 4))
        
        # Repeat display
        self.repeat_label = ttk.Label(transport, textvariable=self.repeat_var, width=3)
        self.repeat_label.pack(side="left", padx=4)
        
        # Repeat increase button
        ttk.Button(transport, text="+", width=3, command=self.increase_repeats).pack(side="left", padx=(4, 12))

        ttk.Button(transport, text="New Session", command=self.new_session).pack(side="left", padx=4)
        ttk.Button(transport, text="Save Session", command=self.save_session).pack(side="left", padx=4)
        ttk.Button(transport, text="Load Session", command=self.load_session).pack(side="left", padx=4)

    def _build_timecode_controls(self):
        """Build the timecode generator controls"""
        tc_frame = ttk.Labelframe(self, text="Timecode Generator")
        tc_frame.pack(fill="x", padx=12, pady=6)
        
        # Top row: Start time and FPS selection
        top_row = ttk.Frame(tc_frame)
        top_row.pack(fill="x", padx=8, pady=4)
        
        # Start time
        ttk.Label(top_row, text="Start Time:").pack(side="left")
        self.tc_start_var = tk.StringVar(value="00:00:00:00")
        self.tc_start_entry = ttk.Entry(top_row, textvariable=self.tc_start_var, width=12)
        self.tc_start_entry.pack(side="left", padx=(4, 12))
        self.tc_start_var.trace_add("write", self.on_start_time_changed)
        
        # FPS selection
        ttk.Label(top_row, text="Timebase:").pack(side="left")
        self.tc_fps_var = tk.StringVar(value="30 fps")
        fps_options = [name for name, _, _ in TimecodeGeneratorConfig.get_common_fps_options()]
        self.tc_fps_combo = ttk.Combobox(top_row, textvariable=self.tc_fps_var, 
                                        values=fps_options, state="readonly", width=15)
        self.tc_fps_combo.pack(side="left", padx=(4, 12))
        self.tc_fps_combo.bind("<<ComboboxSelected>>", self.on_timebase_changed)
        
        # Transport controls
        ttk.Button(top_row, text="Start TC", command=self.start_timecode).pack(side="left", padx=4)
        ttk.Button(top_row, text="Stop TC", command=self.stop_timecode).pack(side="left", padx=4)
        
        # Bottom row: Current timecode display and status
        bottom_row = ttk.Frame(tc_frame)
        bottom_row.pack(fill="x", padx=8, pady=4)
        
        ttk.Label(bottom_row, text="Current TC:").pack(side="left")
        self.tc_current_var = tk.StringVar(value="00:00:00:00")
        self.tc_current_label = ttk.Label(bottom_row, textvariable=self.tc_current_var, 
                                         font=("Courier New", 12, "bold"))
        self.tc_current_label.pack(side="left", padx=(4, 12))
        
        # Status indicator
        self.tc_status_var = tk.StringVar(value="Stopped")
        self.tc_status_label = ttk.Label(bottom_row, textvariable=self.tc_status_var)
        self.tc_status_label.pack(side="left", padx=(20, 0))
        
        # Start timecode display update timer
        self.update_timecode_display()

    def _build_progress(self):
        """Build the progress bar"""
        prog = ttk.Frame(self)
        prog.pack(fill="x", padx=12, pady=(0, 10))
        
        self.elapsed_label = ttk.Label(prog, text="Elapsed: 0.00 s / 0.00 s")
        self.elapsed_label.pack(side="left")
        self.progress = ttk.Progressbar(prog, orient="horizontal", mode="determinate", length=420, maximum=1000)
        self.progress.pack(side="left", padx=12)

    def _build_split_view(self):
        """Build the split view with timeline tree and notebook"""
        split = ttk.Panedwindow(self, orient="horizontal")
        split.pack(fill="both", expand=True, padx=12, pady=10)

        # Left: Actions timeline tree
        left = ttk.Labelframe(split, text="Actions (timeline)")
        split.add(left, weight=1)
        
        self.tree = ttk.Treeview(left, columns=("time", "desc"), show="tree headings", selectmode="browse", height=22)
        self.tree.heading("#0", text="Item")
        self.tree.heading("time", text="Time (s)")
        self.tree.heading("desc", text="Description")
        self.tree.column("#0", width=160)
        self.tree.column("time", width=90, anchor="e")
        self.tree.column("desc", width=480)
        self.tree.pack(fill="both", expand=True, side="top", padx=8, pady=8)
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        # Right tabs (3x wider than left)
        right = ttk.Notebook(split)
        split.add(right, weight=3)

        # Logs tab
        self._build_logs_tab(right)
        
        # Actions tab
        self._build_actions_tab(right)

        # Fill tree
        self.refresh_tree()

    def _build_logs_tab(self, parent):
        """Build the MIDI logs tab"""
        logs_tab = ttk.Frame(parent)
        parent.add(logs_tab, text="MIDI Logs")
        
        # Add clear buttons and timecode filter at the top
        clear_frame = ttk.Frame(logs_tab)
        clear_frame.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Button(clear_frame, text="Clear Sent", command=self.clear_sent_logs).pack(side="left", padx=4)
        ttk.Button(clear_frame, text="Clear Received", command=self.clear_received_logs).pack(side="left", padx=4)
        ttk.Button(clear_frame, text="Clear All", command=self.clear_all_logs).pack(side="left", padx=4)
        
        # Timecode filter checkbox
        self.tc_filter_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(clear_frame, text="Show Timecode", variable=self.tc_filter_var).pack(side="left", padx=(20, 4))
        
        logs_nb = ttk.Notebook(logs_tab)
        logs_nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        
        # Sent and Received tabs
        self.sent_text = tk.Text(logs_nb, height=10, wrap="none")
        self.recv_text = tk.Text(logs_nb, height=10, wrap="none")
        logs_nb.add(self.sent_text, text="Sent")
        logs_nb.add(self.recv_text, text="Received")
        
        # MIDI I/O tab
        self._build_midi_io_tab(logs_nb)

    def _build_midi_io_tab(self, parent):
        """Build the MIDI I/O monitoring tab"""
        io_tab = ttk.Frame(parent)
        parent.add(io_tab, text="MIDI I/O")
        
        # Control frame for port selection and monitoring controls
        control_frame = ttk.Frame(io_tab)
        control_frame.pack(fill="x", padx=8, pady=(8, 4))
        
        # Port selection
        ttk.Label(control_frame, text="Monitor Port:").pack(side="left")
        self.monitor_var = tk.StringVar()
        self.monitor_combo = ttk.Combobox(control_frame, textvariable=self.monitor_var, 
                                         width=30, state="readonly")
        self.monitor_combo.pack(side="left", padx=6)
        
        # Monitor controls
        ttk.Button(control_frame, text="Start Monitor", command=self.start_monitoring).pack(side="left", padx=4)
        ttk.Button(control_frame, text="Stop Monitor", command=self.stop_monitoring).pack(side="left", padx=4)
        ttk.Button(control_frame, text="Clear I/O", command=self.clear_midi_io_logs).pack(side="left", padx=4)
        
        # Status label
        self.monitor_status_var = tk.StringVar(value="Stopped")
        ttk.Label(control_frame, textvariable=self.monitor_status_var).pack(side="left", padx=(20, 0))
        
        # MIDI I/O log text widget
        self.midi_io_text = tk.Text(io_tab, height=10, wrap="none", font=("Courier New", 9))
        self.midi_io_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        
        # Initialize monitoring state
        self.monitor_port = None
        self.monitor_input = None
        self.monitoring = False
        
        # Refresh monitor port list
        self.refresh_monitor_ports()

    def _build_actions_tab(self, parent):
        """Build the actions tab with ActionsPanel"""
        actions_tab = ttk.Frame(parent)
        parent.add(actions_tab, text="Actions")
        
        # Create the actions panel and pack it
        self.actions_panel = ActionsPanel(actions_tab, self.engine, on_session_changed=self.refresh_tree)
        self.actions_panel.pack(fill="both", expand=True, padx=8, pady=8)

    # Theme handling
    def on_theme_change(self, event=None):
        """Handle theme changes"""
        if ttkbootstrap_available:
            theme = self.theme_var.get()
            try:
                self.style.theme_use(theme)
            except Exception:
                pass
        elif sv_ttk:
            mode = self.theme_var.get().lower()
            try:
                sv_ttk.set_theme("dark" if mode.startswith("dark") else "light")
            except Exception:
                pass

    # Ports & transport
    def refresh_ports(self):
        """Refresh MIDI port lists"""
        outs = self.midi.list_outputs()
        ins = self.midi.list_inputs()
        self.out_combo['values'] = outs
        self.in_combo['values'] = ins
        
        # Auto-select virtual MIDI ports (cross-platform)
        for n in outs:
            if any(virtual in n.lower() for virtual in ["loopmidi", "loopbe", "iac", "virtual"]):
                self.out_var.set(n)
                break
        for n in ins:
            if any(virtual in n.lower() for virtual in ["loopmidi", "loopbe", "iac", "virtual"]):
                self.in_var.set(n)
                break
        
        # Also refresh monitor ports
        self.refresh_monitor_ports()
        
        # Update button states to reflect current connections
        self.update_button_states()

    def on_closing(self):
        """Handle application closing - cleanup resources"""
        # Stop monitoring if active
        self.stop_monitoring()
        # Silence playback and timecode, then release the ports
        self.engine.stop()
        self.timecode_generator.on_timecode_callback = None
        self.timecode_generator.stop()
        self.midi.all_notes_off()
        # Closing while messages are still arriving can hang the driver
        time.sleep(0.2)
        self.midi.close_input()
        self.midi.close_output()
        # Stop the application
        self.destroy()

    def toggle_out(self):
        """Toggle MIDI output port connection"""
        if self.midi.out is not None:
            # Currently connected - disconnect
            self.midi.close_output()
            self.out_button.config(text="Connect OUT")
            self.log_sent("Disconnected OUT port")
        else:
            # Not connected - connect
            name = self.out_var.get()
            if name and self.midi.open_output(name):
                self.out_button.config(text="Disconnect OUT")
                self.log_sent(f"Connected OUT: {name}")
            else:
                self.log_sent("Failed to connect OUT port")

    def toggle_in(self):
        """Toggle MIDI input port connection"""
        if self.midi.inport is not None:
            # Currently connected - disconnect
            self.midi.close_input()
            self.in_button.config(text="Connect IN")
            self.log_recv("Disconnected IN port")
        else:
            # Not connected - connect
            name = self.in_var.get()
            if name and self.midi.open_input(name):
                self.in_button.config(text="Disconnect IN")
                self.log_recv(f"Connected IN: {name}")
            else:
                self.log_recv("Failed to connect IN port")

    def update_button_states(self):
        """Update button text based on current connection state"""
        # Update OUT button
        if self.midi.out is not None:
            self.out_button.config(text="Disconnect OUT")
        else:
            self.out_button.config(text="Connect OUT")
        
        # Update IN button
        if self.midi.inport is not None:
            self.in_button.config(text="Disconnect IN")
        else:
            self.in_button.config(text="Connect IN")

    # Session management
    def new_session(self):
        """Create a new session"""
        if self.engine.state == "running":
            messagebox.showinfo("Stop First", "Stop the engine before creating a new session.")
            return
        self.engine.session = default_session()
        self.duration_var.set(self.engine.get_duration())
        self.repeat_var.set(self.engine.get_repeats())
        self.load_timecode_from_session()
        self.refresh_tree()
        self.actions_panel.clear()

    def save_session(self):
        """Save current session to file"""
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")], title="Save Session")
        if not path:
            return
        
        # Save timecode configuration to session
        self.save_timecode_to_session()
        
        data = self.engine.session.copy()
        data["file_version"] = APP_FILE_VERSION
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            messagebox.showinfo("Saved", f"Session saved to:\n{path}")
        except Exception as e:
            messagebox.showerror("Save Failed", str(e))

    def load_session(self):
        """Load session from file"""
        if self.engine.state == "running":
            messagebox.showinfo("Stop First", "Stop the engine before loading a session.")
            return
        path = filedialog.askopenfilename(defaultextension=".json", filetypes=[("JSON", "*.json")], title="Load Session")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.engine.session = data
            self.duration_var.set(self.engine.get_duration())
            self.repeat_var.set(self.engine.get_repeats())
            self.load_timecode_from_session()
            self.refresh_tree()
            self.actions_panel.clear()
            messagebox.showinfo("Loaded", f"Loaded session:\n{path}")
        except Exception as e:
            messagebox.showerror("Load Failed", str(e))

    # Timeline management
    def refresh_tree(self):
        """Refresh the timeline tree"""
        self.tree.delete(*self.tree.get_children())
        self.engine.sort_events()
        
        for i, evt in enumerate(self.engine.session["events"]):
            # Use action name if available, otherwise use default "Action[index]" based on original index
            action_name = evt.get("name", "")
            if action_name:
                action_text = action_name
            else:
                # Use the original index stored in the event, or fall back to current position
                original_index = evt.get("original_index", i)
                action_text = f"Action {original_index + 1}"
            
            parent = self.tree.insert("", "end", iid=f"evt{i}", text=action_text,
                                      values=(f"{evt.get('time', 0.0):.3f}", f"{len(evt.get('commands', []))} command(s)"))
            for j, cmd in enumerate(evt.get("commands", [])):
                from .engine_core import summarize_command
                self.tree.insert(parent, "end", iid=f"evt{i}_cmd{j}", text=f"Cmd {j+1}",
                                 values=("", summarize_command(cmd)))
            self.tree.item(parent, open=True)

        # No longer need to update time suggestion since we create actions at 0s

    def on_tree_select(self, event=None):
        """Handle tree selection"""
        sel = self.tree.selection()
        if not sel:
            self.actions_panel.clear()
            return
        iid = sel[0]
        if "_cmd" in iid:
            i, j = self._parse_cmd_iids(iid)
            self.actions_panel.load_action(i)
            self.actions_panel.cmd_list.selection_clear(0, "end")
            if 0 <= j < self.actions_panel.cmd_list.size():
                self.actions_panel.cmd_list.selection_set(j)
            self.actions_panel.load_selected_command_into_editor()
        else:
            i = int(iid.replace("evt", ""))
            self.actions_panel.load_action(i)

    def _parse_cmd_iids(self, iid):
        """Parse command IIDs from tree selection"""
        parts = iid.split("_cmd")
        i = int(parts[0].replace("evt", ""))
        j = int(parts[1])
        return i, j

    # Progress & logs
    def on_duration_change(self, event=None):
        """Handle duration change"""
        try:
            self.engine.set_duration(self.duration_var.get())
        except Exception:
            pass

    def increase_repeats(self):
        """Increase the number of repeats"""
        current = self.repeat_var.get()
        new_value = current + 1
        self.repeat_var.set(new_value)
        self.engine.set_repeats(new_value)

    def decrease_repeats(self):
        """Decrease the number of repeats (minimum 1)"""
        current = self.repeat_var.get()
        new_value = max(1, current - 1)
        self.repeat_var.set(new_value)
        self.engine.set_repeats(new_value)

    def update_progress(self, elapsed, duration):
        """Update progress display"""
        # Show repeat information if we have more than 1 repeat
        try:
            repeats = self.engine.get_repeats()
            if repeats > 1:
                current_repeat = self.engine.current_repeat + 1  # Display 1-based
                self.elapsed_label.config(text=f"Elapsed: {elapsed:.2f} s / {duration:.2f} s (Repeat {current_repeat}/{repeats})")
            else:
                self.elapsed_label.config(text=f"Elapsed: {elapsed:.2f} s / {duration:.2f} s")
        except Exception:
            # Fallback if engine is not accessible
            self.elapsed_label.config(text=f"Elapsed: {elapsed:.2f} s / {duration:.2f} s")
        pct = 0 if duration <= 0 else int(max(0, min(1000, 1000 * elapsed / duration)))
        self.progress['value'] = pct

    def log_sent(self, text):
        """Log sent MIDI messages"""
        timestamp = time.strftime("%H:%M:%S")
        milliseconds = int(time.time() * 1000) % 1000
        self.sent_text.insert("end", f"[{timestamp}.{milliseconds:03d}] {text}\n")
        self.sent_text.see("end")

    def log_recv(self, text):
        """Log received MIDI messages"""
        timestamp = time.strftime("%H:%M:%S")
        milliseconds = int(time.time() * 1000) % 1000
        self.recv_text.insert("end", f"[{timestamp}.{milliseconds:03d}] {text}\n")
        self.recv_text.see("end")

    def clear_sent_logs(self):
        """Clear the sent MIDI logs"""
        self.sent_text.delete(1.0, tk.END)

    def clear_received_logs(self):
        """Clear the received MIDI logs"""
        self.recv_text.delete(1.0, tk.END)

    def clear_all_logs(self):
        """Clear all MIDI logs"""
        self.clear_sent_logs()
        self.clear_received_logs()

    def refresh_monitor_ports(self):
        """Refresh the monitor port list"""
        ports = self.midi.list_inputs()
        self.monitor_combo['values'] = ports
        
        # Auto-select virtual MIDI ports (cross-platform)
        for port in ports:
            if any(virtual in port.lower() for virtual in ["loopmidi", "loopbe", "iac", "virtual"]):
                self.monitor_var.set(port)
                break

    def start_monitoring(self):
        """Start monitoring the selected MIDI port"""
        if self.monitoring:
            return
        
        port_name = self.monitor_var.get()
        if not port_name:
            messagebox.showwarning("No Port", "Please select a port to monitor.")
            return
        
        try:
            import mido
            def monitor_callback(msg):
                if self.monitoring:
                    self.log_midi_io(msg)
            
            self.monitor_input = mido.open_input(port_name, callback=monitor_callback)
            self.monitor_port = port_name
            self.monitoring = True
            self.monitor_status_var.set(f"Monitoring: {port_name}")
            self.log_midi_io(f"Started monitoring: {port_name}")
            
        except Exception as e:
            messagebox.showerror("Monitor Error", f"Could not start monitoring '{port_name}'.\n\n{e}")

    def stop_monitoring(self):
        """Stop MIDI monitoring"""
        if not self.monitoring:
            return
        
        self.monitoring = False
        
        if self.monitor_input:
            try:
                self.monitor_input.close()
            except Exception:
                pass
            self.monitor_input = None
        
        self.monitor_port = None
        self.monitor_status_var.set("Stopped")
        self.log_midi_io("Stopped monitoring")

    def clear_midi_io_logs(self):
        """Clear the MIDI I/O logs"""
        self.midi_io_text.delete(1.0, tk.END)

    def log_midi_io(self, msg_or_text):
        """Log MIDI I/O messages or text"""
        if isinstance(msg_or_text, str):
            # Direct text logging
            timestamp = time.strftime("%H:%M:%S")
            milliseconds = int(time.time() * 1000) % 1000
            self.midi_io_text.insert("end", f"[{timestamp}.{milliseconds:03d}] {msg_or_text}\n")
        else:
            # MIDI message logging
            timestamp = time.strftime("%H:%M:%S")
            milliseconds = int(time.time() * 1000) % 1000
            formatted_msg = self._fmt_midi_io_msg(msg_or_text)
            self.midi_io_text.insert("end", f"[{timestamp}.{milliseconds:03d}] {formatted_msg}\n")
        
        self.midi_io_text.see("end")

    def _fmt_midi_io_msg(self, msg):
        """Format MIDI message for I/O display"""
        b = msg.bytes()
        ch = getattr(msg, "channel", None)
        chs = f"ch={ch+1}" if ch is not None else "-"
        base = f"{msg.type:>12} {chs} bytes={b}"
        if msg.type in ('note_on', 'note_off'):
            return f"{base} note={msg.note} vel={msg.velocity}"
        if msg.type == 'control_change':
            return f"{base} cc={msg.control} val={msg.value}"
        if msg.type == 'program_change':
            return f"{base} program={msg.program}"
        if msg.type == 'aftertouch':
            return f"{base} chan_pressure={msg.value}"
        if msg.type == 'polytouch':
            return f"{base} note={msg.note} pressure={msg.value}"
        if msg.type == 'pitchwheel':
            raw14 = msg.pitch + 8192
            return f"{base} pitch={msg.pitch:+5d} raw14={raw14}"
        return base

    def _fmt_msg(self, msg):
        """Format MIDI message for display"""
        b = msg.bytes()
        ch = getattr(msg, "channel", None)
        chs = f"ch={ch+1}" if ch is not None else "-"
        base = f"{msg.type:>12} {chs} bytes={b}"
        if msg.type in ('note_on', 'note_off'):
            return f"{base} note={msg.note} vel={msg.velocity}"
        if msg.type == 'control_change':
            return f"{base} cc={msg.control} val={msg.value}"
        if msg.type == 'program_change':
            return f"{base} program={msg.program}"
        if msg.type == 'aftertouch':
            return f"{base} chan_pressure={msg.value}"
        if msg.type == 'polytouch':
            return f"{base} note={msg.note} pressure={msg.value}"
        if msg.type == 'pitchwheel':
            raw14 = msg.pitch + 8192
            return f"{base} pitch={msg.pitch:+5d} raw14={raw14}"
        return base

    def poll_incoming_queue(self):
        """Poll for incoming MIDI messages"""
        try:
            while True:
                msg = self.midi.recv_queue.get_nowait()
                self.log_recv(self._fmt_msg(msg))
        except queue.Empty:
            pass
        self.after(50, self.poll_incoming_queue)

    # Timecode Generator Methods
    def start_timecode(self):
        """Start the timecode generator"""
        try:
            if not self.timecode_generator.timecode:
                messagebox.showwarning("Not Configured", "Please configure the timecode generator first.")
                return
            
            self.timecode_generator.start()
            self.tc_status_var.set("Running")
            self.log_sent("Timecode generator started")
            
        except Exception as e:
            messagebox.showerror("Start Error", str(e))
    
    def stop_timecode(self):
        """Stop the timecode generator"""
        try:
            self.timecode_generator.stop()
            self.tc_status_var.set("Stopped")
            self.log_sent("Timecode generator stopped")
            
        except Exception as e:
            messagebox.showerror("Stop Error", str(e))
    
    def on_timebase_changed(self, event=None):
        """Handle timebase dropdown change - auto-configure timecode"""
        self.auto_configure_timecode()
    
    def on_start_time_changed(self, *args):
        """Handle start time entry change - auto-configure timecode"""
        self.auto_configure_timecode()
    
    def auto_configure_timecode(self):
        """Automatically configure timecode when settings change"""
        try:
            start_tc = self.tc_start_var.get().strip()
            fps_option = self.tc_fps_var.get()
            
            if not start_tc or not fps_option:
                return
            
            # Parse fps option to get drop_frame setting
            fps, drop_frame = TimecodeGeneratorConfig.parse_fps_option(fps_option)
            
            normalized = TimecodeGeneratorConfig.normalize_start_timecode(start_tc, drop_frame)
            if normalized != start_tc:
                start_tc = normalized
                self.tc_start_var.set(start_tc)  # Update UI with corrected format
            
            # Validate start timecode format
            if not TimecodeGeneratorConfig.validate_start_timecode(start_tc, drop_frame, fps):
                # Don't show error dialog for auto-configuration, just don't configure
                return
            
            # Configure the generator
            self.timecode_generator.configure(fps, drop_frame, start_tc)
            self.tc_status_var.set("Configured")
            
        except Exception as e:
            # Silently handle errors during auto-configuration
            pass
    
    def update_timecode_display(self):
        """Update the current timecode display"""
        if self.timecode_generator.is_running:
            current_tc = self.timecode_generator.get_current_timecode()
            self.tc_current_var.set(current_tc)
        else:
            if self.timecode_generator.timecode:
                current_tc = self.timecode_generator.get_current_timecode()
                self.tc_current_var.set(current_tc)
            else:
                self.tc_current_var.set("00:00:00:00")
        
        # Schedule next update
        self.after(100, self.update_timecode_display)
    
    def log_timecode(self, timecode_str: str):
        """Log timecode updates (callback from generator)"""
        if self.tc_filter_var.get():  # Only log if timecode filter is enabled
            timestamp = time.strftime("%H:%M:%S")
            milliseconds = int(time.time() * 1000) % 1000
            self.sent_text.insert("end", f"[{timestamp}.{milliseconds:03d}] TC: {timecode_str}\n")
            self.sent_text.see("end")
    
    def save_timecode_to_session(self):
        """Save current timecode configuration to session data"""
        try:
            # Get current timecode settings from UI
            start_tc = self.tc_start_var.get().strip()
            fps_option = self.tc_fps_var.get()
            
            # Parse fps option to get fps and drop_frame
            fps, drop_frame = TimecodeGeneratorConfig.parse_fps_option(fps_option)
            
            # Ensure session has timecode_config
            if "timecode_config" not in self.engine.session:
                self.engine.session["timecode_config"] = {}
            
            # Save current configuration
            self.engine.session["timecode_config"] = {
                "fps": fps,
                "drop_frame": drop_frame,
                "start_timecode": start_tc
            }
        except Exception as e:
            print(f"Error saving timecode configuration: {e}")
    
    def load_timecode_from_session(self):
        """Load timecode configuration from session data"""
        try:
            # Get timecode config from session, with defaults
            tc_config = self.engine.session.get("timecode_config", {})
            fps = tc_config.get("fps", 30.0)
            drop_frame = tc_config.get("drop_frame", False)
            start_tc = tc_config.get("start_timecode", "00:00:00:00")
            
            # Find matching fps option in dropdown
            fps_options = TimecodeGeneratorConfig.get_common_fps_options()
            for name, option_fps, option_df in fps_options:
                if abs(fps - option_fps) < 0.001 and drop_frame == option_df:
                    self.tc_fps_var.set(name)
                    break
            else:
                # Fallback to default if no match found
                self.tc_fps_var.set("30 fps")
            
            self.tc_start_var.set(start_tc)
            
            # Configure the timecode generator if it has valid settings
            if fps and start_tc:
                self.timecode_generator.configure(fps, drop_frame, start_tc)
                self.tc_status_var.set("Configured")
                
        except Exception as e:
            print(f"Error loading timecode configuration: {e}")
            # Set defaults on error
            self.tc_start_var.set("00:00:00:00")
            self.tc_fps_var.set("30 fps")
            self.tc_status_var.set("Stopped")


def main():
    app = SnapshotApp()
    app.mainloop()


if __name__ == "__main__":
    main()
