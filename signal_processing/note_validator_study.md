# Early per-string note validator study

Run:

```sh
python signal_processing/note_validator.py
python -m unittest discover -s signal_processing -p 'test_*.py' -v
```

This is a host-side synthetic experiment. It does not change firmware or the
existing ADS131M08 acquisition path.

## Purpose

The preceding RMS sweep showed that one-frame onset is fast enough for quiet
low B but can open on a 1 ms transient, while two-frame confirmation rejects
that transient at the cost of quiet-note latency. This study evaluates a
second-stage note validator before MIDI note-on:

- harmonic-comb evidence in short windows;
- candidate fundamental periodicity when enough cycles are present;
- a channel-specific pitch range anchored at each open string;
- comparison of early estimates with the existing 64 ms YIN estimate;
- independent note-on and note-off event scoring.

## Candidate analysis

The study evaluates trailing windows of 8, 16, 24, 32, and 64 ms at the
existing 32 kSPS sample rate and 8 ms hop. The validator searches each channel
from its open-string frequency through a configurable 24-semitone span. The
24-semitone span is a study bound only; it is not a claim about the final
instrument's fret count or playable range.

Harmonic evidence is a normalized weighted sum at integer multiples of each
candidate fundamental. Periodicity is a normalized autocorrelation around the
candidate period. The initial study accepts a candidate only when both the
harmonic score (at least 0.008) and periodicity (at least 0.35) pass. A provisional 1.10 frame-to-frame RMS rise ratio prevents a decaying release tail from immediately reopening a candidate. Note-off uses an independent adaptive hysteresis threshold: the larger of a 0.004 RMS floor and 30% of the active note's peak RMS, followed by three below-threshold frames. These
are experimental thresholds, not production settings.

The periodicity metric is unavailable when a window contains fewer than 1.5
signal-bearing candidate periods. The implementation estimates the start of
the signal-bearing portion of a trailing window so pre-onset padding cannot
count as additional cycles. This matters especially for low B: an 8 ms window
cannot contain even one 61.7 Hz cycle (about 16.2 ms). Harmonic evidence may be
available earlier, but the study does not silently treat that as a complete
periodicity measurement.

## Crosstalk interpretation

Two cases are intentionally distinguished:

1. **Out-of-range leakage:** low B leaking into the E2 channel should be
   rejected because 61.7 Hz is below the E2 channel's configured open-string
   lower bound.
2. **In-range leakage:** D3 at fret 5 is approximately G3 open. The same
   frequency is valid on both channels, so pitch-range gating alone cannot
   establish which string produced it. This is a known ambiguity, not a test
   failure to hide. Resolving it may require independent channel onset,
   amplitude-ratio, waveform-coherence, or other spatial evidence; those
   discriminators are not selected or claimed here.

The seven-string chord remains an important regression condition: adjacent
channels must not be globally suppressed merely because another string is
active.

## Early estimate versus 64 ms YIN

For each detected event, the report records:

- early candidate pitch, analysis-window length, harmonic score and periodicity;
- early pitch error against the synthetic event frequency;
- the first available 64 ms trailing-window YIN estimate at or after 64 ms
  from event onset;
- the difference between the early candidate and that later YIN reference.

The 64 ms YIN value is a comparator, not ground truth. Both estimates are
scored independently against the known synthetic frequency. Note-event
precision/recall is scored by channel and onset timing; pitch error is a
separate metric, so a correctly detected event with a bad early pitch is not
misreported as a missed onset. The comparison does not imply that the early
estimate is as accurate as YIN or that YIN is physically calibrated.

## Independent event metrics

Note-on and note-off have separate state and event accounting:

- Note-on is emitted only when a provisional RMS candidate passes harmonic
  and periodicity validation.
- Note-off uses its own peak-relative RMS threshold and release confirmation counter. The release threshold is the larger of a 0.004 RMS floor and 30% of the note's observed peak RMS.
- Ground-truth events are matched one-to-one by channel and pitch within
  50 cents; onset matching is restricted to the event's active interval.
- Unmatched detections count as false positives; unmatched ground-truth events
  count as false negatives.
- Precision, recall, median latency and p95 latency are reported separately
  for note-on and note-off.
- Active-frame occupancy is retained as a diagnostic and is not substituted
  for event precision or recall.

## Proposed acceptance targets

These are engineering gates to evaluate, not claims that the current study
passes:

| Metric | Proposed target |
|---|---:|
| Note-on precision | ≥99% |
| Note-on recall | ≥99% |
| Note-on p95 latency | ≤15 ms |
| Note-off precision | ≥99% |
| Note-off recall | ≥99% |
| Note-off p95 latency | ≤50 ms |
| Quiet-note missed-active frames | ≤2% |
| False note-ons on isolated transient | 0 |

The report aggregates event-level note-on and note-off true/false positives,
false negatives, precision, recall, median latency and p95 latency across the
fixtures. It also records per-channel missed/false active-frame rates and
per-event early-pitch errors. A fixture with no ground-truth events and no
predictions reports precision/recall as not applicable rather than a perfect
score.

The report labels these targets as proposed. They must be assessed across the
full seven-string corpus, including chords, re-articulation, quiet sustain,
noise-only negatives, cross-string transitions and leakage. Passing the
synthetic suite is necessary but not sufficient for physical acceptance.

## Evidence limits

All waveforms are deterministic synthetic fixtures. The 1 ms, 3 kHz transient
is a controlled stressor, not a measured pick waveform. Crosstalk is a
synthetic 7.5% adjacent-channel model. The channel pitch span is configurable
and provisional. There are no physical pickup recordings, measured sensor
transfer functions, instrument recordings, calibrated confidence values, or
Teensy timing measurements. Do not promote the thresholds or architecture to
production firmware based on this study alone.
