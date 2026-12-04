# Stage 3 — Measured/FEA magnetic field-response input contract

**Status:** Eighteenth Stage 3 increment, merged to `main` in PR #134 as `42ad49a`; post-merge `main` run [#683](https://github.com/mintymelinda/midi-pickup/actions/runs/47443322309) passed all 71 workflow steps.

## Purpose

Stage 2 and the current Stage 3 field-envelope study use a nine-sensor / seven-string Gaussian overlap proxy. That proxy is useful for deterministic stress testing, but it is not a magnetostatic solution and cannot establish the permanent-magnet bias at each sensor or the field change produced by string displacement.

This increment defines the data boundary for replacing that proxy with a measured or finite-element-derived dataset. It deliberately does **not** supply magnet dimensions, sensor coordinates, string positions, magnetic values, displacement calibration or solver results. No placeholder numbers are presented as physical evidence.

## Data contract

The JSON Schema at `hardware/magnetic-model/field-response-input.schema.json` and validator at `signal_processing/magnetic_field_map_contract.py` define the version 1.0 input.

Every dataset must contain:

- Evidence class `fea` or `measured`; synthetic and Gaussian proxy datasets are rejected as physical field-map evidence.
- Provenance: source reference and SHA-256, configuration SHA-256, producer/version and UTC creation time. FEA additionally requires solver/version, model and mesh hashes, and a convergence reference. Measurement additionally requires instrument/model, calibration reference and measurement method.
- One right-handed Cartesian frame using metres and tesla, with explicit origin and axis descriptions.
- Exactly nine ordered sensor records (left reference, seven string observations, right reference), each with a 3D position and normalized 3D sensitive-axis vector.
- Exactly seven ordered string records, each with a 3D centreline position, normalized displacement axis and a validated displacement interval spanning zero.
- A 9×3 array of static 3D field vectors in tesla, plus a 9×7×3 tensor of local vector derivatives \(d\mathbf B_i/dx_j\) in tesla per metre.
- The response model's combination rule, validation state, any measured/FEA error bound and a traceable validation reference.
- An explicit uncertainty status and notes. Standard-deviation arrays are required when uncertainty is claimed as quantified.

The projected scalar response matrix is formed by taking the dot product of each 3D derivative with that sensor's sensitive axis. It is a 9×7 local derivative matrix in T/m; it is not a calibrated full-range signal transfer until displacement range and linearity have been validated.

## Important model boundary

The first contract version represents a local first-order derivative for each string moved independently around the nominal seven-string configuration. The model's explicit combination rule is additive superposition of those single-string perturbations. That assumption may fail when multiple ferromagnetic strings move together or when displacement is large. The validator therefore permits structural inspection and axis projection without asserting that the model is valid for prediction.

A predicted field is only allowed when the input explicitly records `verified_with_error_bound`, a finite non-negative error fraction and a validation reference. Prediction outside any string's validated displacement interval is rejected. This is a guardrail, not a substitute for reviewing how the error bound was established.

The first-order format does not capture nonlinear per-string displacement curves or a fully coupled seven-string chord state. A later schema version may add joint-state field samples if FEA or measurement demonstrates that the additive local model is insufficient.

## Validation

Run:

~~~sh
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_contract.py' --verbose
~~~

The test fixture is marked in source as test-only synthetic data. It verifies parser/contract behavior; it is not uploaded as a magnetic dataset and is never counted as an engineering result.

## One-file review package

CI builds and uploads a single review archive named `stage3-magnetic-field-map-contract-review-package`. Run [#677](https://github.com/mintymelinda/midi-pickup/actions/runs/47441290821) uploaded the [14-file archive](https://github.com/mintymelinda/midi-pickup/actions/runs/47441290821/artifacts/15896723249); its SHA-256 is `aeef3578cef40a90ede249e155928b8001f1a6bc5986f2a34366a1b3d8dc829e`. The ZIP contains this guide, the JSON Schema, validator and tests, the Stage 3 field-envelope/noise guides and source studies, the roadmap and README, plus a SHA-256 source manifest. It contains no invented or placeholder physical field dataset.

To build and verify it locally:

~~~sh
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_contract_package.py' --verbose
python signal_processing/build_magnetic_field_map_contract_package.py --output artifacts/stage3-magnetic-field-map-contract-review-package.zip
~~~

## What this closes — and what it does not

This increment closes the **data interchange, units, ordering, provenance and validation guardrails** needed to accept a future magnetic dataset. It does not close the physical geometry blocker. The following still must be supplied and reviewed:

1. Magnet geometry/material configuration and coordinate datum.
2. Measured or FEA sensor positions and sensitive axes.
3. Nine static 3D field vectors and the 9×7×3 displacement derivative tensor, with source files and hashes.
4. Sensor/instrument calibration or FEA mesh/convergence evidence.
5. A quantified local-model error bound and a test of multi-string superposition over the intended displacement range.

Only after those inputs exist can the field-envelope model replace the Gaussian proxy, derive minimum-string signal bounds, and support a numeric noise acceptance threshold. The Stage 3 exit gate remains open; no sensor suffix, ADC range, attenuation or PCB design is authorized by this contract.
