# MIDI file round-trip benchmark

This is the final host-side integration step for the synthetic signal corpus.
It accepts a Standard MIDI File, renders its notes as seven independent
synthetic string channels, applies the existing Rev A analog/ADS131M08 response
at 32 kSPS, runs the current Python note validator, serializes the detected
note events as a second MIDI file, then parses that output file again before
scoring it against the input.

## Run

Install the existing pinned NumPy dependency:

```sh
python -m pip install -r signal_processing/requirements.txt
python signal_processing/midi_round_trip.py input.mid \
  --output-midi artifacts/midi-round-trip/captured.mid \
  --report artifacts/midi-round-trip/report.json
python -m unittest discover -s signal_processing -p 'test_*.py' -v
```

The report records the captured MIDI notes and event-level precision/recall,
pitch error, note-on latency, note-off latency, and velocity error. The output
SMF is re-opened and parsed before scoring, so the result includes the file
serialization boundary rather than comparing in-memory event objects only.

## Input mapping and limits

- MIDI channels 1 through 7 (zero-based channels 0 through 6 in the file) map
  directly to strings B1, E2, A2, D3, G3, B3, and E4.
- Each string is monophonic. Overlapping notes on the same mapped channel are
  rejected rather than silently reassigned.
- The supported pitch range is open string through 24 semitones above it.
- Format-0 and format-1 SMF files using PPQ timing are supported. Tempo changes
  are honored. SMPTE timing, format 2, sysex payload interpretation, and MIDI
  channel assignments outside the seven string channels are not supported.
- Velocity affects synthesized signal amplitude. Captured velocity is estimated
  from measured synthetic channel RMS; it is not copied from the reference.

## Evidence boundary

This is a synthetic host-validator round trip, not a physical hardware or
firmware MIDI test. The current firmware acquires and decodes ADS131M08 frames;
the firmware pitch tracker and MIDI output path are not implemented yet. The
signal renderer is a controlled harmonic approximation, not a measured string
or pickup transfer model. ADC cadence and the modeled analog/ADC filtering are
real architecture parameters, but the samples are generated, not recorded.

The benchmark deliberately preserves missed notes, extra candidates, and
unclosed detections. It does not manufacture note events to make recall look
better. The previously measured seven-string chord recall limitation remains
visible and is not relaxed by this integration test.
