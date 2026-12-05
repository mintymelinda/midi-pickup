# Stage 3 — Conditional whole-domain Hessian remainder envelope

**Status:** Twenty-first Stage 3 increment, pending approval in PR #139; exact-head run [#877](https://github.com/mintymelinda/midi-pickup/actions/runs/47453336693) passed all 80 workflow steps. PR #139 is based directly on `main`.

## Purpose

The finite-point audit in increment 20 reports how the measured/FEA full-field vectors differ from the 9×7 first-order local response at a deterministic 99-state sample set. That is useful evidence, but it cannot bound the residual between sampled states.

This increment defines and calculates a conservative Taylor-remainder envelope **conditional on an externally supplied absolute Hessian supremum** for every sensor and field component over the complete declared seven-dimensional displacement box.

For sensor \(i\), field component \(c\), and displacement vector \(\mathbf x\):

\[
|R_{ic}(\mathbf x)| \leq
\frac{1}{2}\sum_{j=1}^{7}\sum_{k=1}^{7}
M_{icjk}|\mathbf x_j||\mathbf x_k|
\]

where \(M_{icjk}\) is the supplied upper bound on
\(\left|\partial^2 B_{ic}/\partial x_j\partial x_k\right|\) at **every point in the entire domain**. For each string, \(a_j = \max(|x_{j,\min}|, |x_{j,\max}|)\); the implementation substitutes \(a_j\) and \(a_k\) to calculate one conservative component-wise bound for the whole box. The three component bounds are combined using the Euclidean norm to bound the 3D field-vector remainder at each sensor.

The sum includes all 49 ordered Hessian entries per field component. No unverified symmetry assumption is used to remove terms. All non-negative source inputs are expanded upward by one binary64 ULP after JSON parsing; each multiplication, accumulation and square-root stage is also rounded upward with `math.nextafter`. Exact zeros remain zero. This avoids silently rounding a reported upper bound downward in floating-point arithmetic.

## Input contract

The input follows \`hardware/magnetic-model/field-response-hessian-bound.schema.json\`. It is bound to:

- The canonical field-map document SHA-256.
- A SHA-256 of the exact ordered seven-string displacement intervals.
- Exactly nine ordered sensor records using the fixed channel sequence: outer reference left, seven string observations in order, and outer reference right. Each contains a non-negative 3×7×7 Hessian absolute-bound tensor in T/m². The schema and runtime validator both reject FEA-only metadata on analytical records and analytical proof metadata on FEA records.
- An explicit whole-domain coverage declaration.
- FEA or analytical provenance, including source/configuration hashes and the solver/model/mesh/convergence or proof/review references.

The command's \`--template-output\` mode writes a fillable document with all nine sensor tensors present and null placeholders for evidence class, method, provenance and numeric bounds. Populate those values only from a reviewed FEA or analytical enclosure; do not infer them from finite samples or synthetic fixtures.

## Critical evidence boundary

**This code does not prove the supplied Hessian suprema.** It validates document structure, exact map/domain binding, provenance shape and numerical bounds, then performs the conservative Taylor calculation. The output status is always \`calculated_from_declared_hessian_suprema_not_independently_verified\`; \`contract_promotion.allowed\` is always false.

A declared \`entire_declared_displacement_box\` value is a claim by the source producer, not evidence that this program has verified the claim. An actual continuous-domain certificate still requires independent review of the method and proof that each Hessian bound covers the whole box, with solver convergence or analytical proof evidence.

The report does not calculate a relative error fraction because no traceable minimum-string dynamic field bound exists. It never writes to or mutates \`response_model.validation_status\` or \`validation_error_fraction\`, and does not infer an acceptance threshold.

Synthetic fixtures are software tests only. No physical magnet geometry, FEA field result, measured field vector, or calibrated displacement is fabricated or included.

## Run

~~~sh
python -m unittest discover --start-directory signal_processing --pattern 'test_field_response_hessian_envelope.py' --verbose

# Export a fillable nine-sensor / 3x7x7 template from a reviewed field-map contract.
python signal_processing/field_response_hessian_envelope.py \\
  --field-map path/to/reviewed-field-map.json \\
  --template-output artifacts/stage3-hessian-envelope/hessian-bounds-template.json

# Populate traceable whole-domain upper bounds, then calculate the conditional envelope.
python signal_processing/field_response_hessian_envelope.py \\
  --field-map path/to/reviewed-field-map.json \\
  --hessian-bounds path/to/reviewed-hessian-suprema.json \\
  --report artifacts/stage3-hessian-envelope/remainder-envelope-report.json
~~~

The result is an absolute field-vector remainder bound in tesla, conditional on the supplied Hessian suprema being true. It is not a signal-to-noise or pickup acceptance result.

## Review package

CI builds \`stage3-field-response-hessian-envelope-review-package\`, a deterministic ZIP with the schema, implementation, tests, required field-map contract dependency, roadmap and review guide. A SHA-256 source manifest verifies package membership and file content. No FEA or physical measurement data is packaged.


## CI review artifact

The deterministic review package is [available from exact-head run #877](https://github.com/mintymelinda/midi-pickup/actions/runs/47453336693/artifacts/15904240632). ZIP SHA-256: `4fe6f7a8e78d11910678cc83f01551f2bfabb7e73d926bd28f5912cd25a03a2a`.
