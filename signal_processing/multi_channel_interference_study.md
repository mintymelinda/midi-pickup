# Multi-channel spectral interference study

This follow-on study tests whether a **causal seven-channel linear transfer
model**, calibrated from isolated single-string captures, can explain and
remove cross-channel energy in simultaneous seven-string signals.

Run from the repository root:

```sh
python signal_processing/multi_channel_interference_study.py
python -m unittest discover -s signal_processing -p 'test_*.py' -v
```

The report is written to
`artifacts/multichannel-interference-study.json` by default. Generated
artifacts are not committed.

## Model and method

The synthetic observation is

```
observed[n, receiver] = sum(transfer[receiver, source] * clean[n, source])
```

The transfer matrix includes asymmetric nearest-neighbor coupling and weaker
second-neighbor coupling. Each matrix column is estimated from an isolated
single-string capture. The seven-string chord is held out from calibration.
The estimated matrix is inverted independently at each sample; this is causal
and uses no future samples, event labels, or chord-specific fitting.

The study reports:
- calibration matrix error and condition number;
- per-string reconstruction error before and after correction;
- per-string pitch/harmonic evidence for clean, mixed, and corrected chord
  channels;
- residual candidate evidence in the six inactive channels of an isolated
  source capture.

Every string remains independently represented. There is no dominant-source
selection, winner-take-all policy, or hard channel suppression.

## Interpretation

The generated JSON is the source of measured values for this experiment.
Do not infer physical pickup performance from the nominal coupling values or
from the synthetic transfer matrix. The key question is whether an isolated
calibration can recover a known, stable, linear coupling matrix when applied
to a held-out chord—not whether this model is already suitable for firmware.

A positive result justifies a more demanding next experiment: frequency-
dependent complex transfer functions, phase and amplitude variation, model
drift, sensor/noise covariance, quantization, and ill-conditioned matrix
behavior. A negative result would indicate that even this simplified inverse
is too sensitive or that the chosen calibration signal does not identify the
cross-channel coefficients well enough.

## Scope and limitations

This is a host-side synthetic study at the benchmark's 32 kSPS sample cadence.
It does not alter `note_validator.py`, firmware, ADC configuration, PCB
layout, sensor geometry, or CI workflows. The existing note-on and note-off
acceptance metrics remain unchanged. CI passing means the deterministic
study and its regression tests execute; it does not mean physical hardware
acceptance has been achieved.

The transfer model is memoryless and linear. Real magnetic pickup coupling
may depend on frequency, phase, string position, fret, dynamics, neighboring
string motion, mechanical interaction, temperature, sensor tolerances, and
mounting geometry. Calibration repeatability and real-time MCU cost are not
measured here.
