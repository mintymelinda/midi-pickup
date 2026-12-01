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

## Initial CI baseline

The first passing temporal run reports the following controlled synthetic
results for the simple RMS gate (historical values from the pre-correction
fixture set):

| Scenario | Onset delay | Release delay | Missed active frames | False active frames |
|---|---:|---:|---:|---:|
| Open low B | 12.05 ms | 60.05 ms | 1.33% | 6.25% |
| Seven-string chord | 16.05 ms median | 54.05 ms median | 1.87% | 7.5–8.75% per channel |
| Noise-only negative control | — | — | — | 0% |

The open-low-B YIN median absolute pitch error with the 64 ms window is
22.81 cents in this run. This is notably worse than the first benchmark's
128 ms window, and is a real latency/accuracy trade-off to investigate rather
than something to hide. The historical 19.7% transition false-active result is invalidated by the
fixture correction above. Re-run the corrected benchmark artifact before
drawing conclusions about inter-string leakage or note transitions. These
numbers are synthetic baselines from one deterministic fixture set, not
production acceptance claims.
