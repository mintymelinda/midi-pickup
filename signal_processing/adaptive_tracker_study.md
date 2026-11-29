# Confidence-gated adaptive tracker study

Run:

```sh
python -m unittest discover -s signal_processing -p 'test_*.py' -v
python signal_processing/adaptive_tracker_study.py --report artifacts/adaptive-tracker-study.json
```

This study follows the fixed-window comparison. It evaluates a per-string policy
that always makes a provisional estimate with the 64 ms window, then requests
longer 96/128 ms refinement only when the 64 ms YIN CMNDF confidence score is
below 0.80. YIN remains the first tracker; harmonic summation is selected as a
fallback when YIN confidence is below the threshold.

## Timing contract

- Each channel makes its own confidence and refinement decision. A difficult
  low-B frame must not force the other six strings to wait.
- The provisional estimate remains available after the 64 ms window plus the
  modeled 46.5088 µs ADS131M08 sinc³ group delay (64.0465 ms lower bound).
- Optional 96/128 ms estimates are later refinements. They may improve later
  pitch updates, but must never delay the initial note-on or pitch result.
- Refinement timestamps and availability must remain distinct: a longer
  window's estimate belongs to its own window center and becomes available
  only at that window's end.

The benchmark reports provisional and selected pitch error, confidence,
fallback tracker use, refinement request rate, and selected window counts.
The confidence threshold is an explicit study parameter, not a calibrated
probability or production constant.

## Evidence boundary

All measurements use deterministic synthetic fixtures at the ADS131M08's
32 kSPS cadence. The study does not establish Teensy execution time, real
pickup noise robustness, or a production scheduling design. Harmonic-summation
fallback behavior, confidence calibration, per-string independence, and
refinement usefulness require recorded pickup data and embedded profiling.

Do not trade away the 64 ms provisional result to improve an offline accuracy
summary. A policy is only useful if the first result stays within the latency
budget and optional refinement is genuinely better on difficult real signals.


## First synthetic run

The first completed workflow analyzed 86 frames. 84 used the 64 ms path and
two low-confidence low-B frames requested 96 ms refinement (2.33% of frames).
In the two single-frame low-B fixtures:

| Fixture | 64 ms provisional error | 96 ms refined error |
|---|---:|---:|
| Low-B fundamental | 20.72 cents | 10.46 cents |
| Low-B upper-harmonic dominant | 20.48 cents | 2.88 cents |

The bend and vibrato fixtures had high 64 ms YIN confidence and did not request
longer windows. This is encouraging evidence that selective refinement can
concentrate extra work on difficult low-B frames instead of increasing the
window for every string.

Important qualification: each static low-B fixture contributes only one
scored frame in this first study. These values are diagnostic examples, not
statistically meaningful accuracy claims or proof that the 96 ms refinement
meets a production acceptance threshold. The aggregate median is dominated by
the many easier dynamic frames; the report therefore includes per-fixture
metrics, fallback counts, and per-fixture window selections. The first run
also selected YIN for all 86 final estimates; the harmonic-summation fallback
was invoked on two provisional frames but did not win the confidence-based
refinement selection.

The provisional 64 ms estimate remains unchanged and available first. The
96 ms refinement is later; it must be treated as a subsequent pitch update,
not as a faster note-on or as a replacement timestamp for the original
64 ms estimate.
