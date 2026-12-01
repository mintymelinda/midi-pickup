# Temporal note-tracking benchmark

This stage extends the deterministic pitch corpus with causal note-activity
sequences: onset/release, note transitions, simultaneous seven-string activity,
adjacent-channel crosstalk, and a noise-only negative control.

Run with `python signal_processing/temporal_benchmark.py`; generated sequences
and JSON report are written under `artifacts/temporal-corpus/` and
`artifacts/temporal-benchmark.json`.

## Timing

The ADS131M08 high-resolution mode remains 32 kSPS (31.25 µs/sample), OSR 128,
fMOD 4.096 MHz, and 46.5088 µs sinc³ group delay. This benchmark uses a
2048-sample (64 ms) causal window and a 256-sample (8 ms) hop. That gives
roughly four periods of open low B while reducing analysis-window duration
from the initial 128 ms.

Frames are right-aligned to the newest available ADC output sample. Pitch
timestamps refer to the window center mapped to input time by subtracting the
sinc³ group delay. Detection availability is separately reported as frame-end
time plus ADC group delay. A pitch timestamp and the time at which a decision
can be acted upon are not interchangeable.

## Baseline detector

A common RMS gate measures only the newest 8 ms hop, using a 0.035
normalized-sample threshold, two consecutive above-threshold frames to open,
and three below-threshold frames to close. The full 64 ms window is reserved
for pitch estimation so its historical samples do not smear activity release.
This is intentionally simple baseline logic, not a production-tuned detector.
It does not claim calibrated confidence or universal sympathetic-string
rejection.

## Metrics

The report includes per-channel missed-active and false-active frame rates,
onset/release detection delays, pitch error for frames whose window-center
ground truth contains an active note, and host processing time for YIN-FFT and
harmonic summation. Transition-contaminated windows are excluded from stable
pitch-error summaries. Frame-level rates are not event-level precision/recall.

## Evidence limits

All signals are synthetic and use the existing normalized signal model and
zero-padded analog/ADC frequency response. Crosstalk is a controlled scenario,
not a measured property. Host timings are not Teensy 4.1 measurements. The
DRV5055A2 transfer function, string mechanics, magnet geometry, and real noise
remain unvalidated.

## Fixture correction and diagnostic baseline

The original fixture named `low_b_to_e2_transition` was incorrectly authored
as two low-B events on channel 0. It therefore did not represent a string
transition, and its previously reported 19.7% false-active frame rate must not
be interpreted as low-B energy being mistaken for E2.

The corrected fixture places low B on channel 0 and E2 on channel 1, with the
same explicit 7.5% adjacent-channel leakage used by the crosstalk scenario.
A separate `same_channel_rearticulation` fixture retains two low-B events on
channel 0 with a 100 ms gap. These scenarios separate string-to-string
transitions from same-string note re-articulation.

Frame diagnostics now expose the RMS gate's above/below confirmation counters,
actual rising/falling state edges, and the active ground-truth event label.
Onset and release delays are scored against edges, not simply the first frame
whose detector state happens to be high/low after an event boundary. This
means a detector that stays active across two notes cannot receive credit for
detecting the second note onset.

No threshold or detector behavior is tuned in this diagnostic increment.

## Corrected CI baseline

The corrected deterministic ADS131M08 run reports:

| Scenario / channel | Onset delay | Release delay | Missed active frames | False active frames | Note-on edges |
|---|---:|---:|---:|---:|---:|
| Single open low B | 12.05 ms | 60.05 ms | 1.33% | 6.25% | 1/1 |
| Low B → E2, B1 channel | 16.05 ms | 52.05 ms | 3.45% | 4.65% | 1/1 |
| Low B → E2, E2 channel | 16.05 ms | 60.05 ms | 3.17% | 5.65% | 1/1 |
| Same-channel B1 re-articulation | 16.05 ms median | 56.05 ms median | 3.31% | 19.70% | 2/2 |
| Seven-string chord | 16.05 ms median | 54.05–62.05 ms | 1.87% | 7.5–8.75% per channel | 1/1 per channel |
| Noise-only negative control | — | — | — | 0% | 0 |

These are deterministic synthetic results, not physical pickup measurements.
The 19.70% same-channel re-articulation false-active frame rate is **not** a
19.70% false-note-on rate: the gate produced two rising edges for the two
scheduled notes and zero extra rising edges. The high frame rate is sustained
active-state occupancy in the 100 ms inter-note gap. In the trace, the first
note ends at 0.620 s, the gate falls at about 0.672 s, and the second note
starts at 0.720 s. The detector therefore remains active for roughly 52 ms
after the first note's nominal end, then re-opens for the second note.

This separates two different problems:

1. **Note-on detection:** the two-frame confirmation plus 8 ms hop produces
   about 16.05 ms median delay in the transition fixtures. That is slightly
   above the project's initial <15 ms note-on target. A 1-frame provisional
   onset path may be worth testing, but must be guarded against noise and
   adjacent-string leakage.
2. **Note-off / release:** the synthetic 20 ms exponential signal envelope
   remains above the 0.035 RMS threshold for roughly 36 ms after the event
   boundary; the three-frame release confirmation adds further delay. Median
   observed release delay is about 56 ms. This is the main cause of the
   inter-note false-active occupancy in the re-articulation fixture.

The next detector experiments should isolate these effects rather than simply
lowering the global threshold:

- Compare one-frame provisional onset with two-frame confirmed onset, measuring
  false rising edges on noise-only, leakage, and chord fixtures.
- Sweep release confirmation count and an adaptive/falling-envelope threshold
  while holding the generated note envelope fixed. Record missed sustained
  notes and note-off delay, not just false-active frame percentage.
- Add amplitude-scaled quiet-note and decaying-note fixtures so a faster release
  cannot pass by truncating real string sustain.
- Use per-string pitch continuity/confidence to decide whether a falling RMS
  trace is a note release, a quiet sustained fundamental, or a transient.
- Keep note-event precision/recall, active-frame occupancy, and note-on/off
  latency as separate metrics.

The 64 ms pitch window is still not a 64 ms note-on detector. A fast provisional
onset decision can be emitted independently, while a longer pitch estimate
refines the note identity and pitch. That staged behavior needs its own causal
benchmark before implementation.

The open-low-B YIN median absolute pitch error with the 64 ms window remains
22.81 cents in the historical baseline run; the longer 128 ms tracker result
was more accurate but too slow for the initial latency budget. This is a
separate pitch-estimation trade-off and should not be conflated with activity
gate timing.

All values above are synthetic baselines from the corrected deterministic
fixtures. They are not production acceptance claims and do not establish
Teensy execution timing or real pickup behavior.


## Additional detector stress fixtures

The temporal corpus now also includes a quiet low-B sustain (25% modeled note
amplitude with additive noise unchanged) and an isolated 1 ms, 3 kHz damped
sinusoid on one channel with no note ground truth. The latter is a controlled
pick/click transient stressor, not a measured pickup or pick waveform.

These two cases are consumed by the separate
[transient gate parameter study](transient_gate_study.md), which sweeps RMS
thresholds and onset/release confirmation counts. The standard temporal
benchmark continues to report the baseline detector only; the sweep does not
change those defaults.
