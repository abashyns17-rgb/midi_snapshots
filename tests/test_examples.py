import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from midi_snapshots.engine_core import SnapshotEngine, summarize_command
from midi_snapshots.midi_io import MidiIO
from midi_snapshots.snapshot_cli import Scheduler, load_session


class ExampleTests(unittest.TestCase):
    def test_examples_are_playable(self):
        files = sorted((ROOT / "examples").glob("*.json"))
        self.assertEqual(len(files), 8)
        for path in files:
            with self.subTest(path.name):
                session = load_session(path)
                midi, sent, log = MidiIO(), [], []
                midi.out = type("Out", (), {"send": staticmethod(sent.append)})()
                engine = SnapshotEngine(Scheduler(), midi, log.append)
                engine.session = session
                held = set()
                for i, event in enumerate(session["events"]):
                    self.assertLess(event["time"], session["cycle_duration"])
                    for cmd in event["commands"]:
                        self.assertNotIn("unknown", summarize_command(cmd))
                    engine.play_action_now(i)
                for msg in sent:
                    if msg.type == "note_on":
                        held.add((msg.channel, msg.note))
                    elif msg.type == "note_off":
                        held.discard((msg.channel, msg.note))
                self.assertFalse(held, "notes left on")
                self.assertFalse([line for line in log if "UNKNOWN" in line])


if __name__ == "__main__":
    unittest.main()
