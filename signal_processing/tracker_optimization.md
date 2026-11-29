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
| Low-B median absolute error | ≤ 12 cents |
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


## First synthetic study result

The first completed GitHub Actions run selected the 64 ms window under the
published thresholds:

| Window | Low-B median / p95 | Bend median | Bend jitter RMS | Octave errors | Window + ADC delay | Result |
|---|---:|---:|---:|---:|---:|---|
| 64 ms | 11.13 / 15.24 cents | 1.20 cents | 0.0208 cents | 0% | 64.05 ms | Pass |
| 96 ms | 6.63 / 9.93 cents | 0.53 cents | 0.0180 cents | 0% | 96.05 ms | Latency fail |
| 128 ms | 3.99 / 6.07 cents | 0.27 cents | 0.0168 cents | 0% | 128.05 ms | Latency fail |

The 64 ms configuration is the shortest passing configuration. The longer
windows improve synthetic pitch accuracy and bend residuals, but exceed the
70 ms full-window latency budget. The octave-up guard compares harmonic
salience before accepting a doubled period, avoiding a false octave-down
correction on the clean bend fixtures.

These values are benchmark results from the deterministic synthetic corpus;
they are not measured pickup performance. The report artifact remains the
machine-readable source for per-window details and host timing.
