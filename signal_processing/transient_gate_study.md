# Transient gate parameter study

Run:

```sh
python signal_processing/transient_gate_study.py
```

The script evaluates 32 RMS-gate configurations across eight deterministic
fixtures (256 fixture/configuration runs). It uses the existing ADS131M08
32 kSPS sample cadence, 8 ms activity hop, and 46.5088 µs sinc³ group delay.

## Fixtures

The original temporal fixtures are retained, with two additional stress cases:

- **Quiet low B sustain:** the modeled note amplitude is scaled to 25% while
  additive noise remains unchanged. This is a sensitivity case, not a
  calibrated DRV5055A2 output level.
- **Isolated pick transient:** a 1 ms, 3 kHz damped sinusoid is injected into
  one channel with no sustained note ground truth. This is a controlled
  detector stressor, not a measured pick waveform.

The transient is intentionally shorter than the 8 ms hop. It tests whether
one-frame onset logic mistakes a brief broadband-like event for a sustained
string activation. The quiet note tests whether a higher threshold or faster
release causes a quiet sustained fundamental to be missed.

## Parameter grid

| Parameter | Values |
|---|---|
| RMS threshold | 0.025, 0.035, 0.050, 0.070 |
| Onset confirmation | 1 or 2 consecutive 8 ms frames |
| Release confirmation | 1, 2, 3, or 4 consecutive 8 ms frames |

The baseline remains 0.035 RMS, two onset frames, and three release frames.
The sweep does not alter production defaults or select a winning configuration.

## Metrics

For each channel/configuration the report records:

- Missed-active and false-active frame rates
- False rising edges when no note is expected
- Detected and missed note-on/note-off events
- Median note-on and note-off delays
- Per-event detection and timing results

Event scoring is edge-based and bounded by the next same-channel event. A
detector that remains active across two events cannot claim to have detected
the second note-on. Frame occupancy and false note-on edges are kept separate.

## First observed CI finding

The baseline configuration (0.035 RMS, two onset frames, three release frames)
does detect the quiet low-B event's onset, but misses 16.79% of its expected
active frames in the 25%-amplitude fixture. This is a useful sensitivity
failure: the baseline gate is not robust to this controlled quiet-signal case,
even though the nominal open-low-B fixture passes. The full sweep artifact is
needed to determine which lower thresholds recover the quiet signal and what
they cost on noise and transient negatives.

## Parameter-sweep findings

The completed 32-configuration CI sweep gives a clear trade-off:

| Configuration (threshold / onset / release) | Quiet B1 missed frames | Quiet B1 onset | Quiet B1 release | Pick-transient false onset |
|---|---:|---:|---:|---:|
| Baseline 0.035 / 2 / 3 | 16.79% | 188.05 ms | 32.05 ms | 0 |
| 0.025 / 2 / 1 | 1.46% | 20.05 ms | 16.05 ms | 0 |
| 0.025 / 1 / 1 | 0.73% | 12.05 ms | 16.05 ms | 1 |
| 0.050 / 2 / 1 | 100% | no onset | no release | 0 |

For a full-amplitude single low-B event, 0.025 / 2 / 1 gives a 12.05 ms
onset and 44.05 ms release. The quiet-note onset is slower (20.05 ms) because
the weaker signal crosses the threshold later. The 0.050 threshold shortens
the full-amplitude note's release to 28.05 ms, but completely rejects the
quiet-note fixture.

The important result is that **no tested plain-RMS configuration provides
both a sub-15 ms quiet-note onset and zero isolated-transient false note-ons**.
One-frame confirmation reaches 12.05 ms for quiet B1 but also opens on the
1 ms pick transient. Two-frame confirmation rejects that transient, but the
quiet-note onset is 20.05 ms. Lowering the threshold to 0.025 largely recovers
quiet sustain; raising it to 0.050 makes quiet sustain disappear.

The parameter sweep therefore supports a staged detector rather than a
single tuned RMS gate:

1. A one-frame onset may set an internal *candidate* state quickly.
2. A note-on should wait for a second, independent discriminator such as
   short-window periodicity, channel-specific pitch plausibility, or temporal
   continuity. A transient-only candidate must be rejected without emitting
   MIDI.
3. Use a lower sustain threshold / separate release policy to retain quiet
   fundamentals; do not use a high global threshold just to accelerate note-off.
4. Keep pitch refinement asynchronous to the provisional onset so a longer
   pitch window does not block activity detection.

These are next-stage design hypotheses, not yet implemented production logic.
The tests do not yet establish a real pick-transient distribution or a
calibrated quiet-note amplitude range.

## Decision rules for interpreting results

- A one-frame onset may be useful as an internal provisional activity signal,
  but it must not become a MIDI note-on unless pitch/continuity evidence rejects
  isolated transients and neighboring-string leakage.
- Shorter release confirmation can reduce gate delay after the RMS envelope
  crosses threshold, but it cannot remove the modeled signal-envelope decay
  before that crossing.
- A threshold that reduces false activity but misses the quiet-note fixture is
  not a valid general improvement.
- Compare note-on and note-off event rates alongside frame rates; do not select
  a configuration from a single headline percentage.

## Evidence limits

The note release uses the existing 20 ms exponential envelope assumption. It
is not a measured string decay constant. The pick transient, quiet-note
amplitude, additive noise, and crosstalk are controlled synthetic scenarios.
This study does not model the DRV5055A2 magnetic transfer function, guitar
mechanics, instrument-specific sympathetic vibration, calibrated confidence,
MIDI scheduling, or Teensy execution time. Physical characterization remains
necessary before production thresholds can be selected.
