# Stage 3 — Finite-point magnetic field linearity audit

**Status:** Twentieth Stage 3 increment, pending approval in stacked PR #138 on branch \`stage3/field-map-linearity-audit\`; exact-head run [#807](https://github.com/mintymelinda/midi-pickup/actions/runs/47448859760) passed all 77 workflow steps. It is not completed on `main` until PR #138 and its prerequisite are merged and post-merge validation passes.

## Purpose

PR #134 defined the strict measured/FEA field-map contract. PR #136 consumes that contract to generate sensor-axis field intervals, but the contract's \`verified_with_error_bound\` flag is still an externally supplied claim. The existing structural validator checks geometry, units, ordering and provenance; it does not independently compare the first-order model with full-field observations.

This increment adds an auditable finite-point comparison between:

\[
\mathbf B_i^{\mathrm{linear}}(\mathbf x)
=
\mathbf B_{i,0}
+
\sum_{j=1}^{7}
\left(\frac{\partial \mathbf B_i}{\partial x_j}\right)x_j
\]

and independently supplied full-field vectors for all nine sensor locations.

## Deterministic sampling plan

For the seven displacement intervals already declared by the field-map dataset, the default plan contains 99 states:

- 1 all-zero baseline state.
- 14 single-string endpoints: minimum and maximum for each of seven strings.
- 84 pairwise endpoints: every one of the 21 string pairs, with all four minimum/maximum combinations.

All nine full 3D field vectors are required at every sample. The validation JSON is bound to the exact canonical field-map document SHA-256 and generated plan SHA-256. Sample IDs, ordering, dimensions, finite values, declared displacement endpoints, evidence class and source provenance are checked before calculations.

The plan deliberately targets first-order slopes and pairwise interaction witnesses. It is not a full factorial sweep and does not cover interior extrema or all simultaneous seven-string states.

## Reported residuals

The report contains:

- Per-sensor and overall Euclidean vector residuals between observed full-field samples and the first-order model.
- A per-sensor normalization against the largest observed dynamic field change in the supplied sample set. A zero dynamic scale with a nonzero residual is explicitly marked undefined rather than divided by zero.
- Pairwise-additivity residuals. Each two-string full-field sample is compared with the baseline plus the two corresponding single-string full-field deltas.
- The worst sample and channel for both residual classes, together with sample counts and provenance references.

No numeric pass threshold is invented. These are reported engineering measurements for review; the tool does not call a dataset acceptable merely because it produced a report.

## Critical evidence boundary

**A finite-point audit is not a continuous-domain certificate.** Even zero residual at all 99 points cannot prove that the local model is bounded between those points, that an interior nonlinear extremum is absent, or that higher-order seven-string interactions are negligible.

The report always emits:

- \`continuous_domain_certificate.status = not_established\`
- \`continuous_domain_certificate.contract_promotion_allowed = false\`

The tool never mutates the field-map document and never sets \`response_model.validation_status\` or \`validation_error_fraction\`. Promotion to \`verified_with_error_bound\` still requires a separately reviewed method that bounds the nonlinear residual over the complete declared domain, plus traceable provenance. It also requires an acceptance criterion tied to minimum-string signal and noise evidence.

Synthetic fixtures are used only in unit tests. They are explicitly not physical field data, not FEA results and not validation evidence. No magnet geometry, calibration or field values are fabricated.

## Input format and execution

The independent sample document follows \`hardware/magnetic-model/field-response-validation.schema.json\`. Its provenance describes the source of the full-field validation samples, which may be a measured dataset or an FEA dataset; it is distinct from the source/configuration hashes already carried in the field-map contract.

Run:

~~~sh
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_validation.py' --verbose
python signal_processing/magnetic_field_map_validation.py \
  --field-map path/to/reviewed-field-map.json \
  --plan-output artifacts/stage3-field-map-linearity/sample-plan.json

# Populate the 99 sample vectors, then add schema_version, evidence_class and provenance.
python signal_processing/magnetic_field_map_validation.py \
  --field-map path/to/reviewed-field-map.json \
  --validation-samples path/to/independent-full-field-samples.json \
  --report artifacts/stage3-field-map-linearity/linearity-audit-report.json
~~~

The `--plan-output` mode writes a fillable validation-document scaffold bound to the exact field-map document digest and deterministic plan digest. It includes the fixed schema version plus null placeholders for `evidence_class`, `provenance` and each `sensor_field_vector_t`; replace those placeholders with traceable source details and nine full-field vectors per state. The command requires the exact 99-point plan in deterministic order. A validation source that cannot provide the required states should not be silently interpolated or padded; revise and version the sampling plan explicitly instead.

## Review package

CI builds \`stage3-field-map-linearity-review-package\`, a deterministic ZIP containing the sample schema, audit implementation, tests, dependencies, roadmap and relevant field-map guides. A SHA-256 source manifest verifies exact package membership and file contents. The package contains no field dataset.


## CI review artifact

The deterministic review package is [available from exact-head run #807](https://github.com/mintymelinda/midi-pickup/actions/runs/47448859760/artifacts/15900957592). ZIP SHA-256: `34a0dc70649d01787db30ad2205d1096d2b18463a0642da04527f068976b75e8`.
