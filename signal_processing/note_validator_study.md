# Early per-string note validator study

Run:

```sh
python signal_processing/note_validator.py
python -m unittest discover -s signal_processing -p 'test_*.py' -v
```

This is a host-side synthetic experiment. It does not change firmware or the
existing ADS131M08 acquisition path.

## Purpose

The RMS sweep showed that one-frame activity can be fast but mistakes a
short transient for a note. This study separates a fast provisional onset
from later periodicity confirmation and pitch refinement:

- harmonic-comb evidence in short windows;
- candidate fundamental periodicity when enough cycles are present;
- open-string-anchored per-channel pitch plausibility;
- comparison of provisional pitch with the existing 64 ms YIN reference;
- independently measured provisional note-on, confirmed note-on, and note-off.

## Candidate analysis

The study evaluates trailing windows of 8, 16, 24, 32, and 64 ms at 32 kSPS
and an 8 ms hop. Early windows use the receiving channel's pitch range as a prior because they
cannot yet distinguish a low fundamental from its upper harmonics. Once at
least 1.5 signal-bearing cycles at the instrument's lowest supported pitch are
available, the estimator searches the full 40–1000 Hz fundamental range and
applies the channel's open-string-to-24-semitone study range to that
unconstrained estimate. A 20-cent boundary tolerance allows small tuning and
frequency-grid differences. The 24-semitone span is not a confirmed playable
fret range.

Harmonic evidence is a normalized weighted sum at integer multiples of a
candidate fundamental. Periodicity is normalized autocorrelation around the
candidate period. The experiment separates two outcomes:

1. **Provisional candidate:** harmonic score at least 0.008, plus the RMS
   candidate/rising-onset gate. This can be available before a full fundamental
   period is observed.
2. **Confirmed candidate:** harmonic score at least 0.008 and periodicity at
   least 0.35. This requires at least 1.5 signal-bearing candidate periods.

The provisional RMS rise ratio is 1.50 frame-to-frame. The analysis estimates
the signal-bearing portion of a trailing window so pre-onset padding does not
count as periodic cycles. Note-off is independent: its release threshold is
the larger of a 0.004 RMS floor and 30% of the active note's peak RMS, followed
by three below-threshold frames.

These are experimental thresholds, not production settings. The report keeps
harmonic-only and periodicity evidence counts separate so a fast provisional
candidate is not misrepresented as a fully confirmed pitch.

Low B is the limiting case: 61.7 Hz has a period of about 16.2 ms. An 8 ms
window cannot contain even one complete cycle, so periodicity cannot validate
a low-B fundamental at the initial note-on target. Harmonic structure may
provide an earlier provisional estimate, but its pitch accuracy must be
checked independently against the later 64 ms YIN result and synthetic truth.

## Crosstalk interpretation

Two cases are distinguished:

1. **Out-of-range leakage:** low B leaking into E2 is below the E2 channel's
   configured open-string lower bound. The global fundamental estimate
   should remain below the E2 channel's open-string lower bound, causing the
   per-channel plausibility gate to reject the candidate. A clean E2 control
   fixture verifies that the broader search still accepts a legitimate
   in-range fundamental.
2. **In-range leakage:** D3 at fret 5 is approximately G3 open. The same
   frequency is valid on both channels, so pitch-range gating cannot establish
   which string produced it. In the synthetic fixture, 7.5% leakage is below
   the activity gate's candidate threshold, but the pitch estimator itself
   accepts the leaked 64 ms G3 segment as a valid periodic/harmonic candidate.
   A quieter candidate threshold or stronger coupling can expose the ambiguity.

Resolving in-range leakage may require independent channel onset, amplitude
ratio, waveform coherence, or other spatial evidence. Those discriminators
are not selected or claimed here. The seven-string chord remains a regression
condition: adjacent channels must not be globally suppressed merely because
another string is active.

## Early estimate versus 64 ms YIN

For each event the report records:

- provisional harmonic-only pitch, window length, score and latency;
- confirmed harmonic-plus-periodicity pitch and latency;
- each pitch estimate's error against synthetic ground truth;
- the first available 64 ms trailing-window YIN estimate at or after 64 ms
  from event onset;
- the difference between provisional/confirmed pitch and the later YIN value.

The 64 ms YIN value is a comparator, not ground truth. Both estimates are
scored independently against the known synthetic frequency. Event detection
is matched one-to-one by channel and onset time; pitch error is a separate
metric. A timely note-on with an inaccurate pitch is therefore still counted
as an onset, but fails the separate pitch-accuracy measure.

## Independent event metrics

- **Provisional note-on:** harmonic-only candidate event.
- **Confirmed note-on:** harmonic plus periodicity candidate event.
- **Note-off:** peak-relative RMS release state, independently measured.
- Each event type reports true/false positives, false negatives, precision,
  recall, median latency and p95 latency.
- Event matching is one-to-one by channel and event interval. Pitch error is
  reported separately; it is not silently folded into onset recall.
- Active-frame occupancy and missed-active-frame rate remain separate
  diagnostics, not substitutes for event precision/recall.

## Proposed acceptance targets

These are engineering gates, not claims that this experiment passes:

| Metric | Proposed target |
|---|---:|
| Provisional note-on precision | ≥99% |
| Provisional note-on recall | ≥99% |
| Provisional note-on p95 latency | ≤15 ms |
| Confirmed pitch absolute error, p95 | ≤50 cents |
| Note-off precision | ≥99% |
| Note-off recall | ≥99% |
| Note-off p95 latency | ≤50 ms |
| Quiet-note missed-active frames | ≤2% |
| False provisional note-ons on isolated transient | 0 |

The JSON report aggregates provisional note-on, confirmed note-on, note-off,
and early-pitch comparison metrics. A fixture with no ground-truth events and
no predictions reports precision/recall as not applicable rather than a
perfect score.

These targets must be assessed across all seven strings, chords,
re-articulation, quiet sustain, noise-only negatives, cross-string transitions
and both out-of-range and in-range leakage. Synthetic success is necessary
but not sufficient for physical acceptance.

## Evidence limits

All waveforms are deterministic synthetic fixtures. The 1 ms, 3 kHz transient
is a controlled stressor, not a measured pick waveform. Crosstalk is a
synthetic 7.5% adjacent-channel model. The channel pitch span is configurable
and provisional. There are no physical pickup recordings, measured sensor
transfer functions, instrument recordings, calibrated confidence values, or
Teensy timing measurements. Do not promote the thresholds or architecture to
production firmware based on this study alone.


## Acceptance report investigation (2026-11-30)

The first generated report did not meet the proposed gates. It measured
provisional pitch within 50 cents on 75% of matched provisional events;
provisional note-on precision/recall were 50%/66.7%; confirmed note-on
precision/recall were 100%/66.7%; confirmed pitch p95 absolute error was
103.5 cents; note-off precision/recall were 100%/66.7%; note-off p95 latency
was 47.45 ms; quiet low-B missed-active frames were 2.19%. The isolated
transient produced no provisional note-on. Counts are small and synthetic.

The first report's selected fixture list omitted both the seven-string chord
and same-channel re-articulation despite the acceptance plan naming chords.
They are now included in the evaluation set. Per-channel diagnostics now
record the number of RMS candidate triggers and the distribution/coverage of
ground-truth active-frame RMS against the candidate threshold. This is needed
to distinguish a signal-level gate miss from a pitch/periodicity rejection.

A D3-fret-5 to G3-open leakage sweep now records the receiving/source RMS
ratio, waveform correlation, peak 8 ms receiving-channel RMS, candidate-gate
crossing, and pitch-estimator acceptance across 2.5%–50% synthetic coupling.
This quantifies where amplitude gating begins to expose the leaked signal.
It does not select a threshold: the sweep is a controlled single-source
coupling model, and a production discriminator must also be tested against
independent simultaneous notes, varying pickup coupling, phase, dynamics,
and physical recordings.

The current aggregate is therefore a baseline, not a pass/fail verdict for
the physical instrument. In particular, note-off latency is within the
proposed 50 ms bound on matched events, but note-off recall is not; a latency
pass cannot conceal missed releases. The same applies to confirmed note-on
latency versus recall.


## Interpretation after signal-tail correction and expanded fixture coverage

The estimator now applies its spectral taper and periodicity calculation to the
signal-bearing tail rather than tapering pre-onset silence together with the
new note. Provisional note-on also requires the candidate to be inside the
receiving channel's pitch range whenever an unconstrained range check is
available. This removes repeated provisional false triggers from the
out-of-range low-B-to-E2 leakage fixture. These are host-study corrections,
not production firmware changes.

The expanded run adds the seven-string chord and same-channel re-articulation.
Re-articulation detects both events, but only B1 is confirmed in the chord
fixture with the current 0.008 harmonic-score threshold. The measured
per-channel candidate RMS is high across the chord, so the other misses are
not caused by insufficient signal amplitude at the RMS gate.

The observed-trace harmonic threshold sweep illustrates the tradeoff:
- 0.008: 40% confirmed-event candidate recall and zero negative-channel
  candidates in the sampled negative observations.
- 0.004: 80% candidate recall, but a 20% false-candidate rate in those
  negative observations.
No tested global threshold meets both high recall and high rejection. This is
evidence for improving harmonic-score normalization and adding independent
channel evidence, not justification to simply lower the threshold.

The single-source D3-fret-5 to G3-open sweep shows the estimator accepting
the in-range leaked pitch at 5% coupling and above. At 7.5% coupling the
receiving/source RMS ratio is about 7.5% and waveform correlation is about
0.996 in this deterministic copy-leak model. An additional same-pitch
independent-G3 control is included to compare amplitude ratio and correlation
when the receiving channel also contains a legitimate note. These are
diagnostic features only; no amplitude or coherence threshold is selected.

The latest report contains a machine-evaluated acceptance verdict. Passing
the workflow means the analysis and tests ran; it does not mean the proposed
engineering acceptance targets passed.


## Latest acceptance evaluation

The latest CI-generated report (including the active-tail correction, expanded
chord/re-articulation fixtures, threshold sweep, and independent same-pitch
control) evaluates the proposed targets as **not met**:

| Metric | Latest measurement | Target | Verdict |
|---|---:|---:|---|
| Provisional pitch within 50 cents | 100% (6/6) | 100% | Pass on matched events only |
| Provisional note-on precision | 100% | ≥99% | Pass |
| Provisional note-on recall | 40% (6/15) | ≥99% | Fail |
| Provisional note-on p95 latency | 18.05 ms | ≤15 ms | Fail |
| Confirmed pitch error p95 | 0 cents (6/6) | ≤50 cents | Pass on matched events only |
| Confirmed note-on precision | 100% | ≥99% | Pass |
| Confirmed note-on recall | 40% (6/15) | ≥99% | Fail |
| Independent note-off precision | 100% (15/15) | ≥99% | Pass |
| Independent note-off recall | 100% (15/15) | ≥99% | Pass |
| Independent note-off p95 latency | 46.65 ms | ≤50 ms | Pass |
| End-to-end note-off recall (includes missed note-ons) | 40% (6/15) | Diagnostic | Note-on-limited |
| Quiet low-B missed-active frames | 2.19% | ≤2% | Fail |
| False provisional note-ons on 1 ms transient | 0 | 0 | Pass |

The pitch p95 values are conditional on the six events that were actually
detected; they must not be interpreted as 100% instrument-wide pitch
performance while nine of fifteen events are missed. The chord fixture detects
only B1 (1/7); E2, A2, D3, G3, B3, and E4 are missed at the current harmonic
threshold. The same-channel re-articulation fixture detects both notes.

The active-tail correction resolves the original partial-window pitch bias:
matched early pitch estimates are now within 50 cents, with zero-cent p95
against the synthetic frequencies in this run. It does not solve the
sensitivity problem. The 0.008 harmonic threshold is still too conservative
for five of seven strings in the chord case.

The harmonic threshold sweep demonstrates why simply lowering the threshold
is unsafe. At 0.008, observed confirmed-candidate recall is 40% with no
negative-channel candidates in the five sampled negative observations. At
0.004, recall rises to 80%, but one of five negative-channel observations
also produces a candidate (20%). These small deterministic counts are not a
statistical performance guarantee.

The in-range crosstalk sweep gives a strong synthetic separation signal:
- Single-source 7.5% D3-to-G3 leakage produces a receiver/source RMS ratio of
  7.51%, waveform correlation of 0.996, and a valid G3-range pitch candidate.
- A simultaneous independent G3-open note at the same pitch produces a
  receiver/source RMS ratio near 1.0 and correlation of 0.424 in the
  deliberately phase-offset control.
- The 5% single-source coupling case already passes the pitch estimator.

This makes a combined amplitude-ratio/coherence discriminator a worthwhile
next experiment. The control is deliberately idealized; real pickup coupling,
sensor transfer functions, phase relationships, fret position, string
dynamics, and simultaneous independent notes must be measured before choosing
a discriminator or threshold.

Note-off is scored in two ways. The end-to-end metric retains the real
detector dependency: if note-on is missed, no release event can follow. The
independent note-off oracle activates the release state machine 24 ms after
each known synthetic onset, without requiring harmonic pitch validation, then
measures premature release, missed release, and release latency. This isolates
the release logic from note-on recall. In the latest run it detected all 15
releases with no premature releases and 46.65 ms p95 latency. End-to-end
release recall remains 40% because nine notes never became active.

The JSON report now includes a machine-generated `acceptance_evaluation`
object with per-target pass/fail results. The independent note-off criteria
pass, but overall acceptance remains **not met** because provisional and
confirmed note-on recall, provisional latency, and quiet-note missed frames
still fail. CI success means the deterministic study ran and its tests
passed; it does not mean the engineering targets passed.


## Follow-on: calibration and persistence experiments

This increment adds two diagnostic experiments without changing the active
note-validator decision path.

### Per-string harmonic reference profile

A deterministic isolated open-string reference is generated for each of the
seven channels. Each reference records the clean 64 ms harmonic score and
estimated pitch. Fixture candidate scores are then divided by their matching
channel's reference score, and a normalized-threshold sweep reports event
coverage against negative-channel false-candidate observations.

This is a calibration hypothesis, not an adopted threshold. The reference
fixture currently uses the same synthetic timbre and nominal amplitude model
as the test corpus; it does not represent a measured per-string pickup
response. A real implementation would need a repeatable per-string
calibration or an online baseline that can distinguish gain variation from
quiet playing and sensor coupling. Do not interpret normalized scores as
probabilities.

### Amplitude/coherence discriminator stress test

The original 7.5% single-source leakage control is expanded with independent
same-pitch receiving notes at amplitude scales from 5% to 100% and five phase
offsets. The report evaluates an illustrative rule (receiver/source RMS ratio
at most 15%, correlation at least 0.95) to expose false suppression, not to
select a production threshold.

The stress test deliberately includes quiet independent notes. If an
independent G3 note is weak and phase-aligned with the leaking D3 source, its
receiver/source ratio and correlation can resemble leakage. Thus amplitude
ratio plus coherence is informative only when combined with independent
onset, temporal evolution, calibrated channel coupling, and evidence that
the receiving channel is not producing its own note. A single static ratio
and correlation gate is unsafe.

### Candidate persistence

The report now compares one-, two-, and three-consecutive-hop evidence
requirements at several per-string-normalized harmonic thresholds. It groups
candidate evidence by 8 ms availability time and requires consecutive
observations, rather than counting multiple analysis windows from one hop as
independent confirmation. Event recall and negative-channel false-candidate
rates are reported side by side.

This is still a diagnostic sweep, not an adopted detector policy. The
candidate trace is only populated when the RMS/onset logic invokes the pitch
estimator, so it measures persistence conditional on candidate evaluation.
A future implementation must also measure end-to-end note-on latency and
recall, including candidate triggers that never reach the estimator.

All new sweeps remain synthetic. The current note-on acceptance verdict is
still **not met** until recall, latency, and quiet low-B missed-frame targets
are demonstrated together.


## Follow-on experiment results (2026-12-01)

The new experiments ran on the deterministic corpus at 32 kSPS with 8 ms
hops. They do not change the active validator, and the original acceptance
verdict remains **not met** (40% provisional/confirmed note-on recall).

### Per-string normalization result

All seven isolated open-string reference profiles were valid. Their raw
harmonic scores ranged only from 0.02107 to 0.02146 (about a 1.8% spread).
That is too little channel-to-channel variation to explain the chord misses;
the current corpus does not support per-string scalar gain normalization as
the main fix.

Dividing candidate scores by each channel's solo reference and sweeping a
normalized threshold produced:
- 0.05–0.15: 80% event recall, but 100% false candidates in the five sampled
  negative-channel observations.
- 0.20: 80% event recall and 20% negative-channel false-candidate rate.
- 0.30: 40% event recall and 20% negative-channel false-candidate rate.
- 0.40: 40% event recall and zero false candidates in those five observations.

The profile is useful as a diagnostic baseline, but does not create a
separating threshold. A more meaningful normalization likely needs to account
for multi-string spectral interference and noise floor, not just isolated
channel gain.

### Candidate persistence result

The one/two/three-hop sweep shows a sharp sensitivity/rejection tradeoff:

| Normalized score | Required hops | Event recall | Negative false-candidate rate |
|---:|---:|---:|---:|
| 0.05 | 1 | 100% | 46.7% |
| 0.05 | 2 | 93.3% | 46.7% |
| 0.05 | 3 | 40% | 0% |
| 0.15 | 1 | 100% | 46.7% |
| 0.15 | 2 | 80% | 20% |
| 0.15 | 3 | 40% | 0% |
| 0.20 | 1 | 93.3% | 20% |
| 0.20 | 2 | 60% | 6.7% |
| 0.20 | 3 | 40% | 0% |

Requiring three hops suppresses the sampled negative observations but drops
event recall back to the original 40%. Two hops improves recall at some
thresholds, but does not reach a useful precision/recall operating point.
This says persistence by itself is not the missing signal feature. The sweep
is conditional on candidate-trace frames that reached the estimator and does
not yet include the added 8–16 ms latency in an end-to-end detector simulation.

### Crosstalk discriminator result

At 7.5% single-source coupling, the illustrative ratio/correlation rule
(ratio ≤15%, correlation ≥0.95) classifies pure leakage as leakage. But it
also misclassifies 2 of 25 independent same-pitch controls at 5% independent
note amplitude when the independent signal is phase-aligned or nearly
phase-aligned with the leakage. The receiving/source ratios are 12.5% and
11.7%, with correlations 0.999 and 0.960.

The rule therefore cannot be safely used as a hard suppression gate. For
same-pitch, phase-aligned independent and leaked signals, one receiver
waveform can be nearly indistinguishable from a scaled source waveform.
Amplitude and coherence remain useful confidence features, but the detector
needs additional evidence such as an independent receiver onset, calibrated
cross-channel transfer model, multi-sensor spatial evidence, or temporal
changes in the coupling relationship. A hard gate risks suppressing a quiet
legitimate string.

### Engineering decision

- Do not adopt per-string scalar normalization alone.
- Do not adopt a fixed two- or three-hop persistence requirement as the
  validator policy.
- Do not hard-reject a channel based only on amplitude ratio and coherence.
- Keep all three measurements in the report as regression tools.
- The next useful algorithm study should focus on separating a string's
  harmonic structure from the other six simultaneously active strings, with
  per-channel spectral interference measurements and a causal multi-channel
  model. Continue scoring every string independently so a chord is never
  treated as one dominant source.

These results are synthetic and deterministic. The seven reference scores,
the coupling fractions, and the independent-note phase grid are not physical
pickup measurements.
