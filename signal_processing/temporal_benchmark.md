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
