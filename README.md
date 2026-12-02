# MIDI Pickup

**Product:** Seven-string polyphonic guitar-to-USB-MIDI with independent per-string pitch expression.  
**Current development phase:** Schematic-level circuit definition and synthetic signal/circuit validation.  
**Active hardware revision:** None. All previous Rev A and alternative PCB/assembly designs are obsolete and retained only as historical reference.

## Current direction

The physical strings are the oscillators. The nine-sensor Hall array observes seven strings independently plus two outer reference channels. DSP research will maintain an adaptive harmonic oscillator state for each string and convert the state into MIDI note, pitch-bend and release events. The product remains MIDI; direct audio synthesis is not a goal.

The project will finish and synthetically validate the circuit and end-to-end signal model before starting component-footprint, mechanical-fit, or PCB-layout work. No PCB geometry, placement, routing, panelization, fabrication, or physical hardware design is currently in scope.

**Main-branch status:** PRs #95–#100 are merged. The Hall-source-resistance sensitivity from #95, the 8 mT magnetic reference and bipolar field tests from #96, DRV5055 supply ratiometry and ±42 mT field-headroom cases from #97, and the nine-case AIN10 monitor verification from #98 are present on `main`. Post-merge main CI run 46820292614 passed on commit `a1acace036c3db0eb5938868ad82c04e098fef10`; its Stage 2 report was `completed`, and the 20-file review ZIP passed all 19 SHA-256 manifest checks. PR #100's handoff reconciliation also merged to main; post-merge CI run 46823132220 passed on `3e80d85561f766433cb531687ed56ba84c68a8ff`. Stage 2 remains in progress. PR #101 is ready for review against `main`; its final exact-head CI run 46823516864 passed and the 20-file Stage 2 review artifact 15576551659 passed all 19 SHA-256 manifest checks. Its 57-case report shows 6.25032 mT maximum uncorrected field error, 0.305887 mT maximum AIN10-corrected error, 0.149536 mV maximum supply-estimation error, and 18.37× minimum per-case improvement across off-nominal conditions. This is a synthetic static-field result using simulated 0/10 mT calibration captures, not physical accuracy validation. PR #102 (draft, stacked on #101) now quantifies ADS9324 AINnP/AINnM external DC source-impedance matching with 162 Hall-channel and 27 AIN10 tolerance cases. The 100 Ω nominal Hall source assumption gives a 10 Ω (−0.6803%) P−M mismatch; exact nominal balance occurs at 110 Ω source resistance. The PR's exact-head CI run 46825343054 passed and its Stage 2 review artifact 15577008249 passed all 19 manifest hashes. It reports external DC Thevenin balance only and does not invent PGA bias-current, offset or CMRR results. FEA, bench field mapping, output-impedance measurement, displacement calibration and production-capture distributions remain non-blocking physical-evidence improvements.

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
