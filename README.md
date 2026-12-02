# MIDI Pickup

**Product:** Seven-string polyphonic guitar-to-USB-MIDI with independent per-string pitch expression.  
**Current development phase:** Schematic-level circuit definition and synthetic signal/circuit validation.  
**Active hardware revision:** None. All previous Rev A and alternative PCB/assembly designs are obsolete and retained only as historical reference.

## Current direction

The physical strings are the oscillators. The nine-sensor Hall array observes seven strings independently plus two outer reference channels. DSP research will maintain an adaptive harmonic oscillator state for each string and convert the state into MIDI note, pitch-bend and release events. The product remains MIDI; direct audio synthesis is not a goal.

The project will finish and synthetically validate the circuit and end-to-end signal model before starting component-footprint, mechanical-fit, or PCB-layout work. No PCB geometry, placement, routing, panelization, fabrication, or physical hardware design is currently in scope.

**Main-branch status:** The verified `main` baseline includes PR #95's six-point Hall-source resistance sensitivity propagated through the R1/R2 noise budget; post-merge main validation passed run 46811010119. PRs #96, #97 and #98 are open proposals and their implementation is **not yet on main**. PR #96 proposes the 8 mT reference-based magnetic operating point and bipolar A2 headroom checks; draft PR #97 (stacked on #96) proposes DRV5055 supply ratiometry and four bipolar ±42 mT supply/headroom cases; draft PR #98 (stacked on #97) verifies AIN10 sensor-rail monitor observability across nine supply/input-resistance cases. Their exact-head branch CI and review-package audits have passed, but main must not count them as completed until they merge and are independently revalidated there. FEA, bench field mapping, output-impedance measurement, displacement calibration and production-capture distributions are a non-blocking physical-evidence path; Stage 2 synthetic exit is governed by the authoritative roadmap.
The Stage 2 report propagates the existing 0/50/100/150/200/300 Ω Hall-source resistance analysis points through the R1/R2 in-band and alias-folded noise budget; 100 Ω remains an explicit engineering assumption, not a TI specification. PR #96 adds a reference-based 8 mT nominal magnetic bias (6–10 mT working range from measurements above a different commercial pickup), keeps ±36 mT as a separate conservative sensor stress, and adds bipolar Hall headroom and common-mode ambient-field tests. PR #97 (stacked on PR #96) now models DRV5055 supply ratiometry from 4.5–5.5 V, with the ±2.5% sensitivity-ratiometry min/max and ±0.2% typical-only quiescent-ratiometry stress, plus four bipolar ±42 mT supply/headroom cases that identify the sensor and ADC limiting stages. PR #98 (stacked on #97) is adding nine AIN10 sensor-rail monitor cases across 4.5/5.0/5.5 V and ADS9324 input-resistance min/typ/max, with a half-LSB reconstruction target. Its exact-head CI passed and the 20-file Stage 2 review ZIP passed its 19-entry SHA-256 manifest audit; worst monitor reconstruction error was 74.396 µV (below the 76.3 µV half-LSB limit), with zero monitor ADC clips. PR #98 remains draft until #97 and #96 are merged and validated on main. Its exact-head CI and review-artifact hash audit passed; it remains draft until PR #96 is merged and validated on main. FEA, bench mapping and displacement calibration remain non-blocking physical evidence improvements, not prerequisites to the synthetic Stage 2 exit.

**Handoff requirement:** the `main` branch must always be independently handoff-ready for a new engineer. The [main-branch handoff standard](docs/main-branch-handoff-standard.md) defines the required project context, accurate status, actionable next work, and reproducible development/validation guidance. This is a continuous constraint on every merged change.

## Source of truth

- [Synthetic circuit and oscillator validation roadmap](docs/synthetic-validation-roadmap.md) — authoritative work sequence, scope boundary, acceptance gates and CI policy.
- [Main-branch handoff standard](docs/main-branch-handoff-standard.md) — permanent requirement that `main` remains independently understandable and actionable for a new engineer.
- [Oscillator-state estimation research](docs/oscillator-state-estimation-research.md) — literature findings, proposed state model and estimator comparison.
- [Synthetic circuit contract](hardware/schematics/synthetic-circuit-contract.md) — logical circuit/signal contract with parameter provenance; no footprints or layout.
- [Stage 1 electrical interface contract](docs/stage1-electrical-interface-contract.md) and [machine-readable JSON](hardware/schematics/stage1-electrical-interface.json) — named nets, power/reference domains, complete ADC framing, startup and fault semantics.
- [Stage 1 review package index](docs/stage1-review-package-index.md) — one-ZIP review handoff and open-decision checklist.
- [Hall AFE candidate schematic](hardware/schematics/hall-afe-candidate.md) — nine DRV5055 channels (A2 baseline, A3 comparison), ADS9324 ADC candidate, passive filter and 96 kSPS trade study.
- [Synthetic string model](signal_processing/synthetic_model.py) — deterministic string, sensor-array and ideal ADC ground-truth model.
- [Stage 2 plant and Hall observation model](signal_processing/stage2_model.py) — pluck/decay/mute/sympathetic string events, nine-channel spatial response proxy, DRV5055A2/A3/A4 variants, channel variation, reference-based 8 mT magnetic bias, 4.5–5.5 V supply ratiometry, 10 µs typical sensor base delay, loaded AFE/ADC capture, resistor thermal noise and ADC-response sensitivity reporting.
- [DRV5055 sensor-response limits](docs/drv5055-sensor-response-limits.md) — TI's 20 kHz typical bandwidth and 10 µs typical propagation delay, the corrected per-channel timing model, and the still-assumed one-pole response shape.
- [Stage 2 noise model](docs/stage2-noise-model.md) — source-specific R1/R2 Johnson-noise transfer functions, sampled alias-folding through 500 kHz, ADS9324 response-envelope and input-load sensitivities, Hall-source resistance noise sensitivity, ADC SNR decomposition, and explicit reference-noise/interference gaps.
- [ADS9324 low-bandwidth response digitization record](docs/ads9324-low-bandwidth-response.md) — TI Figures 6-32/6-33 source points, channel-envelope estimate, uncertainty, separate 6.2 µs bulk delay and offline-filter limitations.
- [Stage 2 model study](signal_processing/stage2_model_study.py) and [review package index](docs/stage2-review-package-index.md) — reproducible variant/field/spatial sweeps and one downloadable review ZIP.
- [Magnet and Hall temperature response](signal_processing/magnetic_temperature.py) — TI-bounded DRV5055A sensitivity compensation, separate magnet-temperature coefficients and quiescent-drift corners.
- [Hall AFE circuit model](signal_processing/hall_afe_design.py) — loaded RC ladder, Hall/ADC range, noise, alias and data-rate checks.
- [Offline harmonic-state prototype](signal_processing/harmonic_state_model.py) and [short-window study](signal_processing/harmonic_state_study.py) — finite-window weighted-least-squares research; the current study corpus is explicitly marked as a legacy acquisition model, not the active #78 AFE.
- [DSP-aligned parts audit](docs/dsp-aligned-parts-audit.md) — current Hall suffix, ADC, sample-rate, and analog-front-end trade study; no part is released by the audit.

## Fast pull-request validation

The `Synthetic model validation` GitHub Actions workflow runs on each relevant pull-request update. It checks the deterministic plant, Stage 1 contract, Hall AFE and Stage 2 observation model plus the offline harmonic-state regression. It uploads the Stage 1 and Stage 2 one-ZIP review packages with their validation reports and source manifests. The harmonic-state study remains a research diagnostic on its documented legacy 32 kSPS corpus; it is not ADS9324 end-to-end validation. Archived CAD, PCB-render, mechanical, ADC and firmware jobs are not part of this gate.

Run locally:

```sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_synthetic_model.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_design.py' -v
python -m unittest discover -s signal_processing -p 'test_stage1_electrical_contract.py' -v
python -m unittest discover -s signal_processing -p 'test_harmonic_state_model.py' -v
python signal_processing/harmonic_state_study.py --report artifacts/harmonic-state-study.json
python -m unittest discover -s signal_processing -p 'test_stage2_model.py' -v
python -m unittest discover -s signal_processing -p 'test_magnetic_temperature.py' -v
python signal_processing/stage2_model_study.py --report artifacts/stage2-plant-observation-study.json
python signal_processing/build_stage2_review_package.py --output artifacts/stage2-plant-observation-review-package.zip
python signal_processing/hall_afe_study.py --report artifacts/hall-afe-design-study.json
python signal_processing/build_stage1_review_package.py --output artifacts/stage1-electrical-interface-review-package.zip
```

## Historical designs

All previous Rev A controller/sensor-strip layouts, integrated-master plans, pickup-side ADC alternatives, FPGA/MCU architecture studies, mechanical reference models and legacy schematic drafts are obsolete as active designs. Their files remain in the repository for provenance and research only. See [the historical design register](hardware/design-notes/README.md).

**Important:** synthetic-model success is not bench validation. Physical sensor response, magnet geometry, actual component noise, device stability, ADC performance, mechanical fit and real-instrument behaviour remain unproven until later physical validation is authorized.
