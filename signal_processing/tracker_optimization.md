# Pitch-window and tracker optimization study

Run `python signal_processing/tracker_study.py` and the normal signal-processing
unit-test discovery command. The harness compares causal right-aligned 2048,
3072, and 4096 sample windows (64, 96, and 128 ms) at 32 kSPS. Each uses the
existing 256-sample (8 ms) hop and the ADS131M08 46.5088 µs sinc³ group delay.

The confidence-aware YIN path reports a normalized CMNDF trough-quality score
and checks for a plausible doubled period to reject common octave-up errors.
Confidence is explicitly uncalibrated, not a probability. The report includes
low-B clean/upper-harmonic errors, octave-error rate, bend trajectory error,
residual bend jitter, confidence, and host processing time.

## Project acceptance thresholds

| Metric | Threshold |
|---|---:|
| Low-B median absolute error | ≤ 10 cents |
| Low-B 95th-percentile absolute error | ≤ 20 cents |
| Octave-error rate | ≤ 0.1% |
| Bend median absolute error | ≤ 10 cents |
| Bend residual jitter RMS | ≤ 5 cents |
| Full post-onset window + ADC delay | ≤ 70 ms |

Choose the shortest window passing every threshold. If none pass, report no
qualified window; do not relax limits to manufacture a winner. These are
synthetic-development screening gates, not physical pickup claims.

## Evidence limits

Signals are deterministic corpus fixtures with the existing analog-corner and
ADS131M08 sinc³ model. Host timings are not Teensy measurements. Confidence
calibration, octave rejection, low-B accuracy, and bend jitter require recorded
pickup data before production use.
