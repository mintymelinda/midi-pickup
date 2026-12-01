# Oscillator-State Estimation Research for MIDI Pickup

**Status:** Research direction selected for prototyping; no production estimator or hardware revision is approved.  
**Scope:** Seven independent string-state trackers, sensor/circuit co-modelling, and MIDI event interpretation. The product remains a USB-MIDI instrument; direct audio synthesis is out of scope.

## Executive decision

Investigate **model-based harmonic oscillator state estimation** as the primary alternative to fixed-window pitch detection. The physical guitar strings remain the oscillators. The pickup measures their magnetic-field signatures; DSP maintains an estimated state for each string and derives MIDI note and expression events from that state.

This is not a proposal to synthesize audio from digital strings. MIDI remains the product output. The oscillator model is an estimator and explanatory model for measured string behaviour, not an audio engine.

The first candidate is a per-string adaptive harmonic oscillator observer, with an Extended Kalman Filter (EKF) as the best-founded initial state-estimation formulation. A harmonic resonator bank can provide acquisition/initialization evidence; a phase-locked loop (PLL) is a simpler tracking baseline and a possible special case. Digital waveguides remain a secondary research option, not the initial implementation.

## Why change the estimation model?

The current synthetic studies show that the problem is not merely selecting a faster pitch algorithm:

- The existing causal YIN reference uses a 64 ms window. That is the shortest current synthetic candidate that passed its stated pitch study, but it misses the initial less-than-15-ms note-on objective.
- The early note-validator study's latest reported synthetic acceptance evaluation has 40% note-on recall (6/15), 18.05 ms provisional note-on p95 latency, and only one of seven notes detected in the chord fixture at the tested harmonic threshold. These are synthetic fixture results, not physical performance claims.
- The current harmonic fallback and pitch plausibility rules expose an octave/partial trade-off and cannot resolve in-range adjacent-string leakage by pitch range alone.

A continuously updated oscillator state offers a different basis for the estimate: phase continuity, instantaneous frequency, frequency slope, harmonic amplitudes/phases, damping, and model residual can be tracked together instead of repeatedly re-estimating pitch from a long isolated window.

## Research evidence

### 1. Harmonic state estimation with an EKF

Parker and Anderson's 1990 paper, *Frequency Tracking of Nonsinusoidal Periodic Signals in Noise*, applies extended Kalman filtering to estimate the frequency plus amplitudes and phases of multiple harmonic components. The paper specifically treats time-varying frequency, amplitude, and phase. It also shows that, for a sinusoid with known amplitude, the estimator reduces to a conventional PLL. This is unusually close to the estimator structure required here.

Hajimolahoseini, Taban, and Soltanian-Zadeh (2012) extend EKF frequency tracking for nonstationary harmonic signals with time-varying amplitudes in broadband noise and discuss adaptive noise-variance estimation. That is relevant to plucked strings whose modal amplitudes decay and change substantially during an event.

**Implication:** model a string as a common fundamental phase trajectory with multiple harmonic modes. Estimate phase/frequency and mode amplitudes/phases together. Treat EKF covariance and residual as confidence evidence, not as a calibrated probability until calibration tests prove that interpretation.

### 2. PLL and adaptive resonator bank

A PLL provides a useful low-complexity baseline for continuous phase/frequency tracking once a plausible fundamental has been initialized. A bank of harmonic resonators can provide parallel evidence at integer multiples of a candidate fundamental. The modes must share one fundamental state; independent unconstrained resonators can drift into inconsistent frequencies.

**Implication:** compare (a) a harmonic oscillator observer, (b) an EKF state update, and (c) a PLL/resonator implementation using the same sample streams and truth labels. The acquisition/initialization problem must be measured separately from steady-state tracking.

### 3. Digital waveguides

Digital waveguides represent travelling waves and boundary interactions along a physical string. Published guitar models include plucking, touch, fret/fingerboard collisions, and nonlinear interactions. These are valuable physical-synthesis models, but they are not automatically the best estimator for this pickup.

Our proposed sensor row measures across the strings; it does not provide a set of sensors distributed along each string's length. We therefore do not directly observe the complete spatial travelling-wave state needed to identify all waveguide delay-line variables. A waveguide observer would need substantial assumptions and should not be the first implementation.

**Implication:** retain waveguides as an optional model for future comparison, not as a prerequisite or an audio-synthesis objective.

### 4. Sensor observation matters

The Hall sensor does not directly measure string displacement. It measures magnetic flux density at the sensing axis, converted to an analog voltage. Its observation function depends on magnet bias, geometry, sensor orientation, string position, and local field gradients. A digital oscillator state must therefore be linked to a parameterized sensor observation model; it must not assume that the Hall waveform is a perfect displacement waveform.

A 2025 comparative study of acoustic, magnetic-pickup, and optical measurements of plucked/struck guitar strings is useful background on the differences between sensing methods. It studies conventional magnetic pickups, not this project's Hall architecture, so its measured transfer functions must not be copied as Hall-sensor data.

## Proposed state model

For each of the seven strings, begin with a state containing:

- Fundamental phase `phi` and frequency `f0`.
- Frequency rate / bend trajectory `df0/dt`, with later support for more general frequency dynamics.
- Harmonic modal amplitudes `A_k` and phases `theta_k`.
- Per-mode damping/decay rates.
- Sensor-observation gain/offset and noise parameters, initially calibrated per channel.
- Model residual, covariance/uncertainty, and signal-quality indicators.

A useful observation equation is:

```text
y[n] = b + sum(k = 1..K, A_k[n] * g_k[n] * sin(k * phi[n] + theta_k[n])) + epsilon[n]
```

where `g_k` represents the calibrated sensor/front-end transfer for the mode and `epsilon` includes noise and unmodelled interference. The model should allow modal amplitude decay and changing frequency without forcing all harmonics to have identical amplitude envelopes.

The state transition is phase-continuous:

```text
phi[n + 1] = phi[n] + 2 * pi * f0[n] / fs
```

with frequency dynamics and damping modelled separately. A production implementation may use a numerically stable state-space, PLL, or recursive least-squares formulation; the equations above define the modelling problem, not a locked implementation.

## Mapping oscillator state to MIDI

The DSP tracker and MIDI event policy must remain separate modules.

- **Note identity:** map the estimated fundamental to the nearest permitted note for the assigned string, with explicit handling for tuning/calibration and octave ambiguity.
- **Note-on:** require new-excitation evidence and adequate model confidence. Do not require a long full-window pitch estimate if an earlier harmonic/phase observation already establishes a safe candidate.
- **Pitch bend:** retain one MIDI note identity during a bend; express continuous frequency movement as pitch bend rather than semitone note retriggers.
- **Note-off:** infer damping/release independently from note-on and pitch estimation. A quiet sustained note must not be mistaken for a release.
- **Re-articulation:** detect a new excitation even while the preceding note's decay tail remains present.
- **Polyphony:** all seven strings keep independent oscillator and event states. Shared analysis may estimate ambient/common-mode interference and cross-channel coupling, but must not suppress a legitimate simultaneous note simply because another string is active.

## Latency and observability constraints

The existing 32 kSPS analysis cadence corresponds to 31.25 µs per output sample. The previous ADS131M08 high-resolution model reports a 46.5088 µs sinc³ group delay at its specified configuration; this is a historical acquisition reference, not an active ADC selection. The final circuit/ADC model must use the selected converter's actual filter delay and settling behaviour.

The low-B1 open-string fundamental is approximately 61.7 Hz, with a period of about 16.2 ms. Its second harmonic is about 123.5 Hz, with a period of about 8.1 ms. Early estimation may therefore be possible when the second and higher harmonics carry sufficient coherent evidence. It is not guaranteed: if those harmonics are weak, absent, or obscured by transients/noise, the available signal may not support a reliable sub-15-ms note decision.

Report separately:
1. Time to provisional note-on.
2. Time to reliable note identity.
3. Time to pitch accuracy within the required tolerance.
4. Bend-tracking lag/jitter.
5. Note-off latency.

Do not hide an inaccurate pitch behind a fast event timestamp, or hide a missed event behind good conditional pitch accuracy.

## Candidate comparison

| Candidate | Role | Main question |
|---|---|---|
| Adaptive multi-harmonic oscillator observer | Primary prototype | Can one continuous string state explain the fundamental and its partials through attack, sustain, bend and decay? |
| EKF harmonic tracker | First state-space implementation | Can phase, frequency, harmonic amplitudes and noise adapt with stable covariance and low latency? |
| PLL with shared harmonic resonators | Low-complexity baseline | Can a locked phase/frequency trajectory follow bends and vibrato without excess lag or octave slips? |
| Digital waveguide observer | Deferred comparison | Does a richer physical string model add measurable information despite the pickup's limited spatial observability? |
| Existing YIN / harmonic-summation | Regression baselines | Does the new model materially improve event-level outcomes over current approaches? |

## Required synthetic evidence

All candidate algorithms must be evaluated with identical deterministic fixtures and explicit truth tracks:

- All seven open strings and fretted pitch ranges, including low B.
- Fundamental-dominant and upper-harmonic-dominant signals.
- Short/soft plucks, strong attacks, 1 ms transients, and muted strings.
- Quiet sustained notes with independent noise floors.
- Bends, bend releases, vibrato, and note re-articulation.
- Seven-note chords and asynchronous multi-string note lifecycles.
- Adjacent-channel leakage, both out-of-range and in-range same-pitch ambiguity.
- Common-mode ambient signals, sensor gain mismatch, DC offset, clipping, quantization and analog filter corners.
- Noise-only and transient-only negative controls.

Every report must include event-level precision/recall and latency distributions, pitch error in cents, octave errors, bend lag/jitter, model residual/confidence calibration, per-string missed/false events, cross-channel false triggers, and host execution cost. Later embedded work must measure Teensy worst-case execution time and headroom; host time is not MCU timing.

## Initial synthetic model in this repository

`signal_processing/synthetic_model.py` introduces a deterministic ground-truth oscillator, nine-sensor mixing, parameterized Hall transfer, first-order analog-front-end, and ideal ADC quantizer. `signal_processing/oscillator_model_study.py` exercises a seven-string chord and writes a machine-readable report.

This is a **known-truth plant/model harness**, not yet a pitch estimator, EKF, PLL, MIDI detector, detailed SPICE simulation, or physical validation. It exists so later observers and circuit models can be compared against a stable input and measurement model.

## Offline harmonic-state fitting prototype (research only)

The repository now contains a first executable reference prototype in
`signal_processing/harmonic_state_model.py`. For a finite window and a
caller-supplied fundamental-frequency interval, it evaluates a shared
fundamental with integer-related cosine/sine modes and solves the linear
coefficients by weighted least squares. A coarse frequency grid is refined
around the best candidate. The result reports per-mode amplitudes and phases,
explained energy, residual RMS, design-matrix condition number, and a
competing-fit ambiguity ratio.

This is deliberately an **offline finite-window fit**, not a streaming
oscillator observer. It does not yet carry phase state between updates, model
frequency dynamics recursively, or implement an EKF/PLL. The diagnostics are
not calibrated probabilities and must not be treated as confidence scores
without separate calibration evidence.

The deterministic unit tests cover invalid input, silence, weak low-B
observability in an upper-harmonic-dominant short window, longer-window
fundamental recovery, a missing-fundamental octave competitor, noise-only
input, and independent seven-string chord fits. The companion
`signal_processing/harmonic_state_study.py` evaluates 8, 12, 16, 24, 32,
and 64 ms windows over five synthetic fixtures (30 summary rows). Its
frequency interval is centred on the known synthetic semitone with a ±100-cent
prior. It therefore measures **within-note harmonic fitting**, not initial
note/fret recognition.

**Important circuit-provenance limit:** this research study currently consumes
the older 32 kSPS `pitch_benchmark.py` synthetic corpus, whose acquisition
metadata models an ADS131M08 sinc³ response and legacy front-end transfer. It
does not consume the current DRV5055A2 / ADS9324 candidate added by PR #78.
The study report says so explicitly. Its results are DSP diagnostics only and
must not be presented as end-to-end validation of the current Hall AFE/ADC.
Retargeting the corpus to the current candidate, including a measured
96 kSPS versus 32 kSPS/decimation comparison, remains open work.

The active synthetic CI runs the prototype's deterministic unit tests and
generates the research report. A successful run verifies reproducibility and
model behaviour only; it does not close Stage 4, establish streaming latency,
prove initial-note acquisition, or demonstrate Teensy execution time.

## Research references

1. P. J. Parker and B. D. O. Anderson, “Frequency tracking of nonsinusoidal periodic signals in noise,” *Signal Processing*, 20(2), 127–152, June 1990. [DOI: 10.1016/0165-1684(90)90124-H](https://doi.org/10.1016/0165-1684(90)90124-H).
2. H. Hajimolahoseini, M. R. Taban, and H. Soltanian-Zadeh, “Extended Kalman Filter frequency tracker for nonstationary harmonic signals,” *Measurement*, 45(1), 126–132, January 2012. [DOI: 10.1016/j.measurement.2011.09.008](https://doi.org/10.1016/j.measurement.2011.09.008).
3. G. Evangelista and F. Eckerholm, “Player–Instrument Interaction Models for Digital Waveguide Synthesis of Guitar: Touch and Collisions,” *IEEE Transactions on Audio, Speech, and Language Processing*, 18(4), 822–832, May 2010. [DOI: 10.1109/TASL.2009.2038822](https://doi.org/10.1109/TASL.2009.2038822).
4. J. Jasiński, M. Pluta, R. Trojanowski, J. Grygiel, and J. Wiciak, “Performance of Acoustic, Electro-Acoustic and Optical Sensors in Precise Waveform Analysis of a Plucked and Struck Guitar String,” *Sensors*, 25(21), 6514, 22 October 2025. [DOI: 10.3390/s25216514](https://doi.org/10.3390/s25216514). This is comparative sensor background; its conventional pickup measurements are not Hall-sensor measurements.
