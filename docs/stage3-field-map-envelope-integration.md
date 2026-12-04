# Stage 3 — Validated field-map envelope integration

**Status:** Nineteenth Stage 3 increment, pending approval in stacked PR #136 on `stage3/field-map-envelope-integration`; exact-head run [#698](https://github.com/mintymelinda/midi-pickup/actions/runs/47443890931) passed the full workflow.

## Purpose

PR #134 established a strict measured/FEA field-response input contract. This increment makes that contract useful to circuit analysis by consuming a validated dataset and calculating a conservative Hall-sensitive-axis field interval for each of the nine observations across the seven declared string displacement domains.

This is a data-driven integration path only. It does not create magnet geometry, physical field values, measured calibration, or FEA output. The existing Gaussian 9×7 overlap matrix remains the synthetic stress proxy until a real dataset is supplied and reviewed.

## Method

Run:

~~~sh
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_envelope.py' --verbose
python signal_processing/magnetic_field_map_envelope.py --input path/to/reviewed-field-map.json --report artifacts/stage3-field-map-envelope/field-map-envelope-report.json
~~~

The tool validates the complete contract, requires an explicit verified-with-error-bound state and traceable reference, projects each 3D derivative onto its Hall sensor axis, and uses independent interval arithmetic over the seven validated string displacement ranges. It reports static Hall-axis field, minimum/maximum field for all nine sensors, each string's contribution, and validation metadata.

The error fraction is reported verbatim. It is not treated as a standard deviation or silently applied as a multiplier because the contract does not define that interpretation. Uncertainty metadata is retained as supplied.

## Acceptance boundary

Tests use only the existing clearly labelled synthetic unit-test fixture. They verify arithmetic, negative derivative ordering, projection consistency, invalid-input rejection and the fail-closed validation gate. Test fixtures are not engineering field data.

Passing this increment proves that a reviewed field-map dataset can be propagated into a reproducible sensor-axis field envelope. It does not prove that any available dataset is physically correct, that additive superposition holds outside its validation domain, or that a minimum string signal/noise threshold has been established. No Hall suffix, ADC range, attenuation or physical implementation is selected.
\n\n## One-file review package\n\nCI builds a deterministic review archive named `stage3-field-map-envelope-review-package`. It includes the contract schema/validator, envelope implementation, tests, roadmap and guides, plus a SHA-256 source manifest. It contains no physical field dataset.\n\nBuild locally:\n\n~~~sh\npython -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_envelope_package.py' --verbose\npython signal_processing/build_magnetic_field_map_envelope_package.py --output artifacts/stage3-field-map-envelope-review-package.zip\n~~~\n