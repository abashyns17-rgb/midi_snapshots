# Timecode generator

Generates SMPTE timecode in real time and sends it as MIDI Timecode (MTC).

## Using it in the UI

1. Connect a **MIDI OUT** port.
2. Enter the **Start Time** and choose a **Timebase**. Settings apply as you
   type; there is no separate Configure step. Invalid values are ignored.
3. Click **Start TC** and **Stop TC**.

For drop-frame timebases the separator before the frames becomes `;`
(`00:00:00;00`). **Show Timecode** controls whether it appears in the log.

The transport **Stop** button does not stop timecode. Closing the window does.

## From a session or the command line

A session can contain `start_tc` and `stop_tc` commands, using the frame rate
in its `timecode_config`. See `examples/07_timecode.json`. Stop the generator
before starting it again from another position.

To run timecode on its own:

```bash
midi-snapshots timecode --fps 25 --start 01:00:00:00 -p "loopMIDI Port"
```

To jump a receiver to a position with a single full-frame message:

```bash
midi-snapshots send locate 01:00:00:00 --fps 25 -p "loopMIDI Port"
```

## Frame rates

24, 25, 30, 48, 50, 60, 23.976, 29.97, 29.97 drop-frame, 59.94 and 59.94
drop-frame. Drop-frame skips frame numbers 00-01 (29.97) or 00-03 (59.94) at the
start of every minute except each tenth.

## Known limitations of the MIDI output

- The generator sends all eight quarter-frame messages (`F1 xx`) on every frame.
  The MTC standard spreads them over two frames, so receivers may not lock.
- MTC only defines 24, 25, 29.97 drop and 30 fps. At 48 fps and above, frame
  numbers over 31 are cut off.
- Output has not been verified against a receiving device.

## Tests

```bash
python -m midi_snapshots.timecode
python -m midi_snapshots.timecode_generator
python -m unittest discover -s tests
```
