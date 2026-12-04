# MIDI Pickup

**Product:** Seven-string polyphonic guitar-to-USB-MIDI with independent per-string pitch expression.  
**Current development phase:** Stage 3 — schematic-level circuit and SPICE co-validation (synthetic-only; no physical design).  
**Active hardware revision:** None. All previous Rev A and alternative PCB/assembly designs are obsolete and retained only as historical reference.

## Current direction

The physical strings are the oscillators. The nine-sensor Hall array observes seven strings independently plus two outer reference channels. DSP research will maintain an adaptive harmonic oscillator state for each string and convert the state into MIDI note, pitch-bend and release events. The product remains MIDI; direct audio synthesis is not a goal.

The project will finish and synthetically validate the circuit and end-to-end signal model before starting component-footprint, mechanical-fit, or PCB-layout work. No PCB geometry, placement, routing, panelization, fabrication, or physical hardware design is currently in scope.

**Main-branch status:** Stage 2 is complete on `main` at merge commit `33e7e58`; the first thirteen Stage 3 increments are merged. PR #123 reconciled the conflicting DRV5055 Rev C current scenarios; PR #124 added the ADS9324 digital-filter cadence/response/latency study. PR #126 merged as `e21d987943301929b1ba346b7b2ddef1d3242528`; post-merge main workflow [#428](https://github.com/mintymelinda/midi-pickup/actions/runs/47374144533) passed all 53 steps and uploaded the 10,368-case input-range artifact. A2 clipping/overrange witnesses remain visible; no sensor suffix, ADC range or attenuation stage is selected. Stage 3 remains active and its exit criteria have not been met. PR #127 is pending approval: its current exact-head run [#457](https://github.com/mintymelinda/midi-pickup/actions/runs/47377305383) passed all 59 steps and uploaded `stage3-ads9324-channel-mismatch` (SHA-256 `afbf09ed502dc7fa6b4e84f2f8c428d4bb5a63139a7e5314da4e90a103b346e7`). It quantifies Hall quiescent spread versus ADC system offset trim, ADC_CAL acquisition gaps, passive-RC mismatch and DC-only crosstalk. All results remain datasheet-derived, calculated, synthetic or SPICE evidence, not physical validation.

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
- [Hall AFE circuit model](signal_processing/hall_afe_design.py) — loaded RC ladder including ADS9324 input resistance and capacitance, Hall/ADC range, noise, alias and data-rate checks.
- [Stage 3 one-channel SPICE reference cell](hardware/spice/hall_afe_one_channel.cir) and [simulation guide](docs/stage3-spice-reference-cell.md) — differential AINP/AINM pin-level SPICE, with the shared TI digitized typical ADC magnitude and separate scalar bulk delay applied offline. Exact-head run 46979725450: passive AC error 6.06×10⁻⁸ dB / 3.24×10⁻⁷°; composite transient error 0.1179%.
- [Stage 3 nine-channel SPICE cell](hardware/spice/hall_afe_nine_channel.cir) and [nine-channel validation guide](docs/stage3-nine-channel-spice.md) — nine independent AINP/AINM pairs plus AIN10, with ADC magnitude and scalar delay applied offline. Exact-head run 46979725450: worst Hall/AIN10 DC error 0.4998/0.4080 µV across the three supply cases.
- [Stage 3 Hall AFE tolerance study](signal_processing/hall_afe_tolerance_spice.py) and [tolerance guide](docs/stage3-hall-afe-tolerance-sensitivity.md) — 30 ngspice cases covering Hall filter R/C, source-resistance and AIN10 divider/return sensitivity.
- [Stage 3 return/load sensitivity](signal_processing/hall_afe_return_load_spice.py) and [guide](docs/stage3-hall-afe-return-load-sensitivity.md) — exact-head run 46975904216 passed all 54 combinations. Existing fixed returns had 11.45% max Hall / 0.424% max AIN10 Thevenin mismatch; selectable nearest-10 Ω had 0% / 0.098% by construction. This is not a CMRR result.
- [Stage 3 ADS9324 differential-input guide](docs/stage3-ads9324-differential-input.md) — the shared Stage 2 magnitude-only ADC model, scalar delay, differential pin comparison and explicit no-phase-curve limitation. Hall sensor-noise ENBW integration is capped at the digitized curve's 500 kHz limit; out-of-range noise is not extrapolated.
- [Stage 3 ADS9324 input-resistance temperature study](signal_processing/hall_afe_input_resistance_temperature_spice.py) and [temperature guide](docs/stage3-ads9324-input-resistance-temperature.md) — 162 ngspice cases apply TI's 10/30 ppm/°C R_IN drift around 1 MΩ typical without stacking the full-temperature 0.8/1.2 MΩ bounds. Exact-head run 46982964163 passed; worst Hall/AIN10 DC errors were 0.496/0.447 µV and transient error 0.1195%. The 649-file artifact passed ZIP integrity.
- [Stage 3 ADC calibration and independent temperature model](signal_processing/temperature_calibration_model.py) and [study guide](docs/stage3-ads9324-calibration-temperature.md) — PR #119 merged to main; exact-head run 47031716230 and merge-commit-associated run 47032045476 passed. The 73,728-case report passed all 14 checks, keeping Hall sensor, magnet, ADC-core offset/gain and internal-reference drift separate; the 3.3 MB ZIP evidence artifact passed integrity.
- [Stage 3 Hall rail, AIN10 monitor and passive-RC temperature study](signal_processing/hall_rail_passive_temperature.py) and [study guide](docs/stage3-hall-rail-passive-temperature.md) — merged PR #120; exact-head run #259 and post-merge main run #262 passed all checks, including independent rail/divider/ADC temperatures, 1,048,576 X7R/C0G passive thermal cases and separate R1/R2 Johnson-noise temperatures; rail/regulator and dielectric remain unselected.
- [Stage 3 ADS9324 open-wire mode and pull-down study](signal_processing/ads9324_open_wire_study.py) and [study guide](docs/stage3-ads9324-open-wire.md) — ninth increment completed on main in merged PR #121 (`86c4ace`); exact-head run #292 and final handoff-head run #300 passed, and the report's 20 checks plus strict 2 nV ngspice DC comparison were independently inspected. It compares TI Table 7-4 pull-down candidates against connected Hall attenuation, AINP/AINM source balance and AIN10 divider loading; no mode or RPD value is selected.
- [Stage 3 DRV5055 wire-fault pull-up study](signal_processing/drv5055_wire_fault_study.py) and [study guide](docs/stage3-drv5055-wire-fault.md) — tenth increment completed on main in merged PR #122; exact-head PR run #331 and post-merge main run #333 passed. The inspected ZIP-clean report passed 132/132 checks over 161,280 cases and 118 ngspice comparisons; it separately classifies sensor-side OUT and receiver-side AINP states, exposes A2 clipping at 36 mT, and finds 20 kΩ as the only evaluated candidate meeting the receiver-side high-impedance threshold across 4.5–5.5 V. The pull-up and sensor suffix remain unselected because TI's wire-break method is application guidance, not a guaranteed specification.
- [Stage 3 DRV5055 supply-current budget study](signal_processing/drv5055_supply_current_study.py) and [study guide](docs/stage3-drv5055-supply-current.md) — eleventh increment completed on main in merged PR #123 (`ad13cafa`); exact-head run #359 passed all 50 steps and the inspected report passed 10/10 checks. The report preserves Rev C Table 5-5 and Figure 5-13 as separate evidence classes, computes both per-sensor and nine-sensor rail budgets, and keeps the regulator current rating unselected.
- [Stage 3 ADS9324 digital-filter cadence study](signal_processing/ads9324_digital_filter_study.py) and [study guide](docs/stage3-ads9324-digital-filter-cadence.md) — twelfth increment completed on `main` in merged PR #124 (`f0b213ba`); post-merge main run #386 passed all 50 workflow steps and uploaded the report artifact. The study compares block-average cadence/SNR, moving-average response/group delay, FIR timing and the four-lane data-only readout bound; no filter path or OSR is selected. The FIR7 printed cutoff conflict remains explicit, and the SCLK lower bound does not establish a valid DRDY/readout schedule.
- [Stage 3 ADS9324 single-ended input-range and common-mode study](signal_processing/ads9324_input_range_study.py) and [study guide](docs/stage3-ads9324-input-range.md) — thirteenth increment in PR #126, pending approval after exact-head run #413 passed all 53 steps; 10,368 A2/A3/A4 corner cases preserve A2 overrange witnesses and compare A3/A4 without selecting a suffix.
- [Stage 3 ADS9324 channel mismatch, calibration and crosstalk study](signal_processing/ads9324_channel_mismatch_crosstalk_study.py) and [study guide](docs/stage3-ads9324-channel-mismatch-crosstalk.md) — fourteenth increment in PR #127, pending approval after exact-head run #450 passed all 59 steps; quantifies Hall quiescent spread versus ADC system offset trim, ADC_CAL acquisition gaps, nine-channel passive-RC mismatch, and the DC-only ADS9324 isolation crosstalk limit.
- [Offline harmonic-state prototype](signal_processing/harmonic_state_model.py) and [short-window study](signal_processing/harmonic_state_study.py) — finite-window weighted-least-squares research; the current study corpus is explicitly marked as a legacy acquisition model, not the active #78 AFE.
- [DSP-aligned parts audit](docs/dsp-aligned-parts-audit.md) — current Hall suffix, ADC, sample-rate, and analog-front-end trade study; no part is released by the audit.

## Fast pull-request validation

The `Synthetic model validation` GitHub Actions workflow runs on each relevant pull-request update. It checks the deterministic plant, Stage 1 contract, Hall AFE and Stage 2 observation model, the offline harmonic-state regression, and all four Hall AFE behavioural SPICE regressions: one channel, nine channels plus AIN10, the 30-case R/C/source/monitor tolerance sweep, and the 54-case return-policy/ADC-input-resistance study, plus the 162-case ADS9324 R_IN temperature-drift study. The workflow pins ngspice 42 from Ubuntu 24.04, compares SPICE operating points and external differential-pin AC response against the matching passive analytical model, then applies the shared TI ADC magnitude-only response and scalar bulk delay offline to transient comparisons. The ADS9324 digital-filter cadence report compares block-average, moving-average and FIR paths against the 96 kSPS candidate, preserving unlisted SNR values and the FIR7 cutoff inconsistency. The ADS9324 input-range report adds the 10,368-case A2/A3/A4 supply/quiescent/sensitivity/magnet-temperature/field matrix, preserving A2 clipping and ADC overrange witnesses. The ADS9324 channel mismatch/crosstalk report adds nine-channel RC corner patterns, Hall quiescent-offset versus ADC system-trim range, internal ADC_CAL mismatch/acquisition-gap accounting, and DC-only crosstalk arithmetic without inventing an AC specification. It also runs the 73,728-case Stage 3 calibration/temperature matrix and uploads its report alongside the simulator and Stage 1/Stage 2 package artifacts. The Stage 3 rail/monitor and passive-RC study adds 524,288 rail/monitor cases, 1,048,576 passive/ADC thermal cases, a 288-case sensor/magnet/qV sweep and a 64-case independent resistor-noise sweep; it archives one compact report. The ADS9324 open-wire regression checks TI's four documented pull-down rows and uses ngspice to cross-check connected/disconnected Hall and AIN10 resistor networks against analytical DC loading; the ADC's internal open-wire code behaviour remains datasheet evidence, not a fabricated SPICE macromodel. The DRV5055 wire-fault regression crosses A2/A3 output headroom and independent sensor/magnet temperatures, then cross-checks 24 connected, 30 high-impedance and five receiver-side fault cases (118 scalar voltage nodes) against the 100 Ω assumed Hall source / pull-up / 680 Ω + 680 Ω filter / 1 MΩ ADS9324 external network. It reports A2 clipping at the 36 mT design-envelope candidate instead of suppressing it; neither A2/A3 nor a pull-up value is selected. Exact-head run 46979725450 passed all checks, including the 500 kHz-bounded noise estimate and Stage 1/Stage 2 archive gates. It also uploads the Stage 1 and Stage 2 one-ZIP review packages with their validation reports and source manifests. The harmonic-state study remains a research diagnostic on its documented legacy 32 kSPS corpus; it is not ADS9324 end-to-end validation. Archived CAD, PCB-render, mechanical, ADC and firmware jobs are not part of this gate.

Run locally:

```sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_synthetic_model.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_design.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_spice.py' -v
python signal_processing/hall_afe_spice.py --output-dir artifacts/hall-afe-spice-reference
python -m unittest discover -s signal_processing -p 'test_hall_afe_nine_channel_spice.py' -v
python signal_processing/hall_afe_nine_channel_spice.py --output-dir artifacts/hall-afe-nine-channel-spice
python -m unittest discover -s signal_processing -p 'test_hall_afe_tolerance_spice.py' -v
python signal_processing/hall_afe_tolerance_spice.py --output-dir artifacts/hall-afe-tolerance-spice
python -m unittest discover -s signal_processing -p 'test_hall_afe_return_load_spice.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_input_resistance_temperature_spice.py' -v
python signal_processing/hall_afe_input_resistance_temperature_spice.py --output-dir artifacts/hall-afe-input-resistance-temperature-spice
python signal_processing/hall_afe_return_load_spice.py --output-dir artifacts/hall-afe-return-load-spice
python -m unittest discover -s signal_processing -p 'test_stage1_electrical_contract.py' -v
python -m unittest discover -s signal_processing -p 'test_harmonic_state_model.py' -v
python signal_processing/harmonic_state_study.py --report artifacts/harmonic-state-study.json
python -m unittest discover -s signal_processing -p 'test_stage2_model.py' -v
python -m unittest discover -s signal_processing -p 'test_magnetic_temperature.py' -v
python -m unittest discover -s signal_processing -p 'test_ads9324_temperature_calibration.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_rail_passive_temperature.py' -v
python -m unittest discover -s signal_processing -p 'test_ads9324_open_wire_study.py' -v
python signal_processing/ads9324_open_wire_study.py --output-dir artifacts/stage3-ads9324-open-wire
python -m unittest discover -s signal_processing -p 'test_drv5055_wire_fault_study.py' -v
python -m unittest discover -s signal_processing -p 'test_ads9324_digital_filter_study.py' -v
python -m unittest discover -s signal_processing -p 'test_ads9324_input_range_study.py' -v
python signal_processing/ads9324_input_range_study.py --report artifacts/stage3-ads9324-input-range/ads9324-input-range-report.json
python signal_processing/ads9324_digital_filter_study.py --output-dir artifacts/stage3-ads9324-digital-filter
python signal_processing/drv5055_wire_fault_study.py --output-dir artifacts/stage3-drv5055-wire-fault
python signal_processing/hall_rail_passive_temperature_study.py --report artifacts/stage3-hall-rail-passive-temperature/hall-rail-passive-temperature-report.json
python signal_processing/temperature_calibration_study.py --report artifacts/stage3-temperature-calibration/temperature-calibration-report.json
python signal_processing/stage2_model_study.py --report artifacts/stage2-plant-observation-study.json
python signal_processing/build_stage2_review_package.py --output artifacts/stage2-plant-observation-review-package.zip
python signal_processing/hall_afe_study.py --report artifacts/hall-afe-design-study.json
python signal_processing/build_stage1_review_package.py --output artifacts/stage1-electrical-interface-review-package.zip
```

## Historical designs

All previous Rev A controller/sensor-strip layouts, integrated-master plans, pickup-side ADC alternatives, FPGA/MCU architecture studies, mechanical reference models and legacy schematic drafts are obsolete as active designs. Their files remain in the repository for provenance and research only. See [the historical design register](hardware/design-notes/README.md).

**Important:** synthetic-model success is not bench validation. Physical sensor response, magnet geometry, actual component noise, device stability, ADC performance, mechanical fit and real-instrument behaviour remain unproven until later physical validation is authorized.

