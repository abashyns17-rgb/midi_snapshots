import argparse
import contextlib
import io
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from midi_snapshots import snapshot_app
from midi_snapshots import snapshot_cli
from midi_snapshots.engine_core import SnapshotEngine, default_session
from midi_snapshots.midi_monitor import Monitor
from midi_snapshots.timecode_generator import TimecodeGenerator
from midi_snapshots.snapshot_cli import Scheduler
from midi_snapshots.timecode import Timecode


class FakeMidi:
    def __init__(self):
        self.silenced = 0

    def all_notes_off(self):
        self.silenced += 1


class DropFrameTests(unittest.TestCase):
    def test_every_frame_of_an_hour(self):
        for fps, drop, total in ((29.97, 2, 107892), (59.94, 4, 215784)):
            tc = Timecode(fps, True)
            for n in range(total):
                tc.set_frames(n)
                self.assertEqual(tc.to_frames(), n)
                self.assertFalse(tc._mm % 10 and tc._ss == 0 and tc._ff < drop, tc.to_string())


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.scheduler, self.midi = Scheduler(), FakeMidi()
        self.engine = SnapshotEngine(self.scheduler, self.midi, lambda text: None)

    def test_loops_do_not_drift(self):
        self.engine.session.update(cycle_duration=0.2, repeats=10)
        began = time.perf_counter()
        self.engine.start()
        self.scheduler.run_while(lambda: self.engine.state == "running")
        self.assertAlmostEqual(time.perf_counter() - began, 2.0, delta=0.1)

    def test_pause_and_stop_silence_notes(self):
        self.engine.start()
        self.engine.pause()
        self.assertEqual(self.midi.silenced, 1)
        self.engine.stop()
        self.assertEqual(self.midi.silenced, 2)


class TimingTests(unittest.TestCase):
    def test_sent_and_heard_are_reported(self):
        session = {"cycle_duration": 0.2, "repeats": 2, "events": [
            {"time": 0.05, "commands": [{"type": "cc", "channel": 0, "cc": 7, "value": 9}]}]}
        loop = {}
        out = mock.Mock(send=lambda msg: loop["cb"](msg.copy()))

        def open_input(name, callback):
            loop["cb"] = callback
            return mock.Mock()

        args = argparse.Namespace(session="s", port="Loop", listen="Loop",
                                  dry_run=False, repeats=None, duration=None, status=None)
        with mock.patch.object(snapshot_cli, "load_session",
                               return_value={**default_session(), **session}),              mock.patch("mido.get_output_names", return_value=["Loop"]),              mock.patch("mido.get_input_names", return_value=["Loop"]),              mock.patch("mido.open_output", return_value=out),              mock.patch("mido.open_input", open_input),              contextlib.redirect_stdout(io.StringIO()) as text:
            snapshot_cli.cmd_play(args)
        text = text.getvalue()
        self.assertEqual((text.count("SENT "), text.count("HEARD")), (2, 2), text)
        self.assertIn("Not heard: 0", text)
        print(text, file=sys.__stderr__)


class OneShotTests(unittest.TestCase):
    def run_cli(self, line):
        with mock.patch.object(sys, "argv", ["cli", "send", *line.split(), "--dry-run"]),              contextlib.redirect_stdout(io.StringIO()) as text:
            snapshot_cli.main()
        return [row.split("s  ")[1].split("  ")[0] for row in text.getvalue().splitlines()]

    def test_bytes_on_the_wire(self):
        cases = {
            "note C4": ["90 3C 64", "80 3C 00"],
            "cc 7 100 -c 16": ["BF 07 64"],
            "cc14 1 8192": ["B0 01 40", "B0 21 00"],
            "rpn 0 256": ["B0 65 00", "B0 64 00", "B0 06 02", "B0 26 00", "B0 65 7F", "B0 64 7F"],
            "program 5 --bank 129": ["B0 00 01", "B0 20 01", "C0 05"],
            "bend 0": ["E0 00 40"],
            "start": ["FA"],
            "continue": ["FB"],
            "song-position 130": ["F2 02 01"],
            "mmc play": ["F0 7F 7F 06 02 F7"],
            "locate 01:02:03:04 --fps 25": ["F0 7F 7F 01 01 21 02 03 04 F7"],
            "sysex F0 7E 7F 06 01 F7": ["F0 7E 7F 06 01 F7"],
            "raw 90 3C 40": ["90 3C 40"],
        }
        for line, expected in cases.items():
            with self.subTest(line):
                self.assertEqual(self.run_cli(line), expected)

    def test_sweep_and_clock(self):
        sweep = self.run_cli("sweep cc 0 127 --cc 7")
        self.assertEqual((sweep[0], sweep[-1]), ("B0 07 00", "B0 07 7F"))
        clock = self.run_cli("clock 120 --time 1")
        self.assertEqual((clock[0], clock.count("F8"), clock[-1]), ("FA", 48, "FC"))


class MonitorTests(unittest.TestCase):
    def test_timecode_stream_becomes_status(self):
        sent = []
        generator = TimecodeGenerator(mock.Mock(out=mock.Mock(send=sent.append)))
        generator.configure(25, False, "01:02:03:04")
        sent += generator._quarter_frames("01:02:03:04")
        monitor = Monitor()
        lines = [line for m in sent for line in monitor.feed(m, 0.0)]
        self.assertEqual(lines, ["TC running from 01:02:03:04 @ 25 fps"])
        self.assertIn("tc=running 01:02:03:04 @ 25 fps", monitor.status(1.0))
        self.assertEqual(monitor.check_stopped(1.0), ["TC stopped at 01:02:03:04"])


class QuarterFrameTests(unittest.TestCase):
    def run_generator(self, fps, drop, start, length=1.0):
        sent = []
        out = mock.Mock(send=lambda m: sent.append((time.perf_counter(), m)))
        generator = TimecodeGenerator(mock.Mock(out=out))
        generator.configure(fps, drop, start)
        generator.start()
        time.sleep(length)
        generator.stop()
        return sent

    def test_standard_spacing_and_positions(self):
        cases = ((24, False, "00:00:00:00", 24, "24"), (25, False, "00:00:00:00", 25, "25"),
                 (29.97, True, "00:00:59;00", 29.97, "29.97df"), (30, False, "23:59:59:00", 30, "30"),
                 (50, False, "00:00:00:00", 25, "25"), (59.94, True, "00:00:00;00", 29.97, "29.97df"))
        for fps, drop, start, wire_fps, rate in cases:
            with self.subTest(fps=fps):
                sent = self.run_generator(fps, drop, start, 1.2)
                self.assertEqual([m.frame_type for _, m in sent], [i % 8 for i in range(len(sent))])
                span = sent[-1][0] - sent[0][0]
                self.assertAlmostEqual((len(sent) - 1) / span, wire_fps * 4, delta=wire_fps * 0.1)

                monitor, positions = Monitor(), []
                for at, m in sent:
                    monitor.feed(m, at)
                    if m.frame_type == 7:
                        positions.append(monitor.timecode)
                self.assertEqual(monitor.rate, rate)
                tc = Timecode(wire_fps, drop)
                frames = []
                for text in positions:
                    tc.set(text)
                    frames.append(tc.to_frames())
                day = Timecode(wire_fps, drop, "23:59:59" + (";" if drop else ":") + "00").to_frames()
                day += round(wire_fps)
                self.assertEqual({(b - a) % day for a, b in zip(frames, frames[1:])}, {2})


class GuiTests(unittest.TestCase):
    # One window for all tests: ttkbootstrap does not cope with several
    @classmethod
    def setUpClass(cls):
        cls.app = snapshot_app.SnapshotApp()
        cls.app.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.app.on_closing()

    def setUp(self):
        self.app.new_session()
        self.panel = self.app.actions_panel

    def selected(self):
        return self.app.engine.session["events"][self.panel.selected_event_index]

    def test_selection_follows_action_through_sorting(self):
        later = {"time": 5.0, "name": "later", "commands": []}
        self.app.engine.session["events"].append(later)
        self.app.refresh_tree()
        self.panel.create_action_at_zero()
        new = self.selected()
        self.assertIsNot(new, later)
        self.panel.event_time_var.set(7.0)
        self.panel.apply_action_time()
        self.assertIs(self.selected(), new)
        self.assertEqual((new["time"], later["time"]), (7.0, 5.0))

    def test_drop_frame_can_be_selected(self):
        for option in ("29.97 fps DF (NTSC)", "59.94 fps DF"):
            self.app.tc_fps_var.set(option)
            self.app.on_timebase_changed()
            self.assertEqual(self.app.tc_start_var.get(), "00:00:00;00")
            self.assertTrue(self.app.timecode_generator.drop_frame)
        self.app.tc_fps_var.set("30 fps")
        self.app.on_timebase_changed()
        self.assertEqual(self.app.tc_start_var.get(), "00:00:00:00")


if __name__ == "__main__":
    unittest.main()
