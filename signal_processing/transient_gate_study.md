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
