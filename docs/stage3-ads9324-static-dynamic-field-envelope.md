# Stage 3 — Static magnet bias and dynamic string-field envelope

**Status:** Completed on `main` in PR #132 (merge commit `b0d74bd`). Original PR #133 was stacked into PR #132. Standalone run #646 and combined-branch run #649 passed all 68 steps; post-merge `main` run #656 passed all 68 steps. No magnet, sensor suffix, ADC input range, attenuation network or physical operating envelope is selected.

## Why the split matters

The earlier ADS9324 input-range study applied an unpartitioned ±36 mT field stress through the magnet-temperature factor. That was a useful conservative headroom test, but it did not distinguish the permanent-magnet operating point from the string-motion modulation observed by the Hall array.

The Stage 2 capture equation already keeps the two modeled sources distinct. In this study, one signed static-bias scalar is applied uniformly to all nine observation axes within each scenario; there is no spatially varying permanent-magnet bias map:

    B_sensor(t) = (B_static + B_string(t)) × f_magnet(T_magnet) + B_ambient(t)

The ambient term is added after the permanent-magnet temperature factor. The existing implementation uses this shared-factor equation. This study also calculates a second sensitivity bracket:

    B_sensor_alt(t) = B_static × f_magnet(T_magnet) + B_string(t) + B_ambient(t)

This alternate equation asks how much the envelope changes if only the permanent-magnet bias is temperature-scaled. It is **not** asserted to be physically correct. Which field components share temperature dependence depends on the actual magnet, string, sensor geometry and temperature distribution, none of which is validated by this synthetic model.

## Dynamic-string proxy

The study uses the existing Stage 2 default 9×7 Gaussian spatial response matrix and its named seven-string magnetic-equivalent pluck-amplitude fixture. The matrix is normalized per string and remains an explicit spatial overlap/crosstalk stress proxy, not a field solver.

For sensor observation i, the signed dynamic-field bound is calculated with a triangle inequality:

    B_dynamic,max[i] = A_scale,max × Σ_j ( |M[i,j]| × A_reference[j] )

The maximum declared Stage 2 amplitude scale is 2×. The sum permits all seven string contributions to align in sign at once, so it is conservative relative to phase cancellation in a real capture. It is not a simulated instantaneous waveform peak and is not calibrated from physical string displacement, magnet dimensions, sensor height or a measured response matrix.

The static-bias candidates are 6, 8 and 10 mT (the current Stage 2 working-reference range), plus 15 mT as a higher reference stress. For each scenario, the same signed static-bias scalar is applied uniformly to all nine observation axes; there is no spatially varying permanent-magnet bias model. Ambient field is kept separate at ±0.10 mT. Magnet material and temperature scenarios use the same first-order typical coefficients already present in the Stage 2 thermal model: NdFeB −0.12%/°C and ferrite −0.20%/°C around 25°C. They are scenario inputs, not guaranteed bounds.

## First complete report results

The initial full 31,104-case report passed. Each variant has 10,368 cases and includes 5,184 rows under each thermal-coupling policy.

| Report quantity | Calculated result |
|---|---:|
| Largest per-observation dynamic-field triangle bound | 0.904376 mT |
| Maximum absolute split-field sum over all rows | 18.071945 mT |
| A2 Hall-output clipping in the new split-field envelope | 0 |
| A3 Hall-output clipping in the new split-field envelope | 0 |
| A4 Hall-output clipping in the new split-field envelope | 0 |
| ADC differential/common-mode overrange in the new envelope | 0 for all variants |
| AINP/AINM operating-limit violations in the new envelope | 0 for all variants |

The conservative raw Hall output intervals from the report are 0.8583–4.1657 V (A2), 1.5014–3.5226 V (A3) and 1.8192–3.2048 V (A4). A2 therefore has only about 0.1343 V of modeled headroom to the conservative 4.3 V output ceiling at its highest corner; zero modeled clipping is not a large-margin claim. Those ranges are arithmetic results from independently combined datasheet/stress corners, not measured output distributions or a production guarantee.

The separately embedded legacy ±36 mT stress retains 288 A2 Hall-output clipping cases out of 3,456 A2 cases, 40 ADC differential-overrange cases and 40 ADC common-mode-overrange cases. Its explicit low-sensor-clip, maximum-differential and maximum-common-mode witnesses remain present. The new split-field no-clipping result does not overwrite, suppress or relabel those earlier witnesses.

## Electrical headroom

For each signed total field, the report computes a conservative Hall output interval using independent extrema for:

- DRV5055 A2/A3/A4 sensitivity min/max.
- 4.5–5.5 V sensor supply and ±2.5% sensitivity-ratiometry corners.
- −40°C to +125°C sensor temperature and the existing A-variant sensitivity-compensation range.
- 5 V / 25°C quiescent-ratio endpoints and separate ±1% × VCC quiescent-temperature drift.

The model convention is the same as Stage 2: sensitivity scales as S_variant × (VCC / 5 V) × (1 − SRE) × sensor_temperature_factor. The resulting output interval is checked against the DRV5055 0.2 V to VCC−0.2 V output limits, then against ADS9324 differential full-scale, single-ended common-mode and pin operating limits. Independent extremes are deliberately combined conservatively; these rows are not a correlated manufacturing distribution.

## Preserving the former ±36 mT result

The prior ads9324_input_range_study.py is rerun and its full 10,368-case report summary and A2 witnesses are embedded in this new report. The A2 sensor-output clipping, ADC differential-overrange and common-mode-overrange witnesses remain explicit.

That legacy ±36 mT input remains a separate, unpartitioned total-field stress. It is not added to the new dynamic-string bound. The two reports answer different questions: the new model builds a plausible synthetic split from the existing Stage 2 fixture, while the old stress continues to catch severe headroom failures. Removing the old witnesses would incorrectly turn a modelling refinement into an apparent safety improvement.

## Reproduction

~~~sh
python signal_processing/ads9324_static_dynamic_field_envelope_study.py --report artifacts/stage3-static-dynamic-field-envelope/static-dynamic-field-envelope-report.json
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_static_dynamic_field_envelope_study.py' --verbose
~~~

The JSON report preserves every scenario row, per-variant summary, dynamic bound by sensor, thermal-coupling policy counts, A2 legacy witnesses, acceptance assertions and explicit limitations. PR #133 final standalone run #646 and combined PR #132 branch run #649 verified the 31,104 split-field cases and uploaded the stage3-static-dynamic-field-envelope report (PR #133 final archive SHA-256 `b060527b68edc5bc3c35867c5cde9e14aded6db0aa41cfc2c797a890696bc3eb`).

## Current branch and approval state

The sixteenth and seventeenth increments are completed on `main` in merged PR #132. The combined PR-head run [#649](https://github.com/mintymelinda/midi-pickup/actions/runs/47433087086) and post-merge `main` run [#656](https://github.com/mintymelinda/midi-pickup/actions/runs/47437479097) each passed all 68 workflow steps.

## Decisions deliberately left open

No magnet geometry or grade, magnet-to-string gap, sensor axis, production bias distribution, spatially varying nine-sensor static-bias map, magnetostatic FEA/measurement, 9×7 measured field matrix or displacement-to-field calibration is available. The static-bias uniformity assumption is a modeling convenience, not an array-field prediction. The Gaussian matrix and Stage 2 field-equivalent amplitudes remain stress inputs. No DRV5055 suffix, ADS9324 input range, attenuation/level shift, numeric minimum-string signal or noise/detection threshold is selected. Stage 3 cannot exit on this evidence alone; the combined corner set must still pass its explicit numerical assertions, unexplained clipping/instability must be zero, and every SPICE/model limitation must be documented. No physical validation is claimed.
