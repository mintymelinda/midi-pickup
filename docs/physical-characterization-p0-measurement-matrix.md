# Physical Characterization P0 — Requirements-to-Measurement Matrix

**Status:** Draft for engineering review in the P0 workstream. This document defines what must be measured and how the evidence will be captured; it does not claim any measurements, instrument purchases, physical geometry, board revision, or numeric acceptance limit.  
**Authority:** [Physical Characterization and Experimental Hardware Roadmap](physical-characterization-roadmap.md).  
**Depends on:** The current [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md), the [measured/FEA field-map input contract](stage3-magnetic-field-map-contract.md), the [shared-rail impedance evidence contract](stage3-shared-rail-impedance-evidence.md), and the [ADS9324 AC-crosstalk evidence path](stage3-ads9324-ac-crosstalk-measurement.md).

## 1. Purpose and evidence rules

The experimental assembly exists to replace specific unverified physical assumptions with traceable observations. Each campaign must answer one identified question, retain the raw observations, and name the analysis contract that consumes them.

The current nine Hall observations, seven-string model, ADS9324 candidate and Teensy 4.0 feasibility baseline remain candidates. Nothing in this matrix approves a production component, PCB, mechanical dimension, field limit, noise threshold or signal-detection threshold.

Every result must be labelled as **measured**, **FEA**, **calculated**, **datasheet-derived**, **synthetic**, or **SPICE simulated**. Only the existing field-map and impedance evidence routes accept measured/FEA input. Synthetic fixtures are for software regression only. A file hash proves file identity, not instrument calibration, correct assembly, fixture accuracy or the truth of the source.

No measurement can be accepted without:
- Exact board/fixture/device identities and revisions, plus the source commit and configuration used.
- UTC acquisition time, instrument make/model/serial, probe/accessory identity, calibration reference and calibration status.
- Raw native files, unmodified exports, normalized derivatives (if any), SHA-256 digests and a reproducible conversion description.
- Supply, reference, sample-rate, ADC register, input-mode, bandwidth, temperature and termination settings relevant to that test.
- Measurement boundary, reference plane, cable/fixture description, loading and any de-embedding method.
- Repeat count, uncertainty estimate/budget, known limitations, exclusions and review disposition.

Raw data must be retained independently from processed reports. Do not overwrite raw captures with normalized CSV, derived coordinates, corrected samples or plots.

## 2. Requirements-to-measurement matrix

| ID | Physical question / requirement | Measurement method and access | Required raw data and provenance | Evidence destination and review output |
|---|---|---|---|---|
| GEO-01 | Where are all nine Hall sensitive points and axes, seven string centre-lines and displacement axes, and the magnet's position/orientation? | Register the assembled sensor carrier, strings and magnet to the common fixture datums. Use a CMM, calibrated optical metrology or equivalent traceable coordinate instrument. Survey each sensor's active point and package orientation; do not substitute a footprint origin for the magnetic active point. | Native metrology output; datum/feature IDs; measured coordinates; sensor part/lot and package-orientation reference; string identity, construction, gauge and tuning; magnet manufacturer, grade/material, dimensions, magnetization direction and lot; instrument calibration and uncertainty; CAD/configuration file hashes. | [Field-map input contract](../hardware/magnetic-model/field-response-input.schema.json). Output: reviewed coordinate/mechanical manifest and transform between fixture, CAD and instrument frames. |
| MAG-01 | What static 3D field vector exists at each Hall sensitive point at the nominal rest geometry? | Map the field with a calibrated 3-axis teslameter/gaussmeter probe registered to the fixture frame. Measure the probe's active volume/orientation and its positional offset; assess probe perturbation and repeatability. | Three signed field components at each of nine sensor points; probe path and orientation; sensor positions/axes; magnet configuration and temperature; instrument range/resolution/calibration; repeat readings and uncertainty. | Field-map contract: `static_field_vector_t`. Output: nine 3D vectors in tesla, with an independently reviewed uncertainty statement. |
| MAG-02 | How does each string's displacement change the vector field at all nine sensors? | Move one string at a time with a repeatable actuator or calibrated displacement stage. Measure actual string displacement independently (laser displacement sensor, interferometer, calibrated encoder or equivalent); sample vector field at every sensor over a declared interval that includes zero. | Synchronous commanded and measured displacement; nine 3D field vectors per state; exact actuator and probe positions; direction and sign; calibration; repeatability; temperature; raw captures and hashes. | Field-map contract: `strings[].displacement_axis_unit`, `validated_displacement_range_m`, and 9×7×3 `dB_vector_d_displacement_t_per_m`. Output: local derivatives derived from a documented fit over the measured states, not from commanded displacement alone. |
| MAG-03 | Does the first-order single-string model and additive multi-string approximation describe the measured field over the intended domain? | Execute the existing deterministic 99-state validation plan: all-zero baseline; both endpoints for each of seven single-string moves; and four endpoint combinations for each of the 21 string pairs. Measure all nine full 3D field vectors at every state. | 99 states in the exact versioned plan; seven measured displacements per state; nine field vectors per state; calibration, configuration and source provenance; repeatability and uncertainty; plan and field-map SHA-256. | [Finite-point validation schema](../hardware/magnetic-model/field-response-validation.schema.json) and [linearity audit](stage3-field-map-linearity-audit.md). Output: per-sensor vector residuals, pairwise-additivity residuals, worst witnesses and explicit limitations. This is not a continuous-domain certificate. |
| SIG-01 | What real dynamic field and Hall signal are produced by each physical string, including a defensible quiet/minimum-string case and low B? | Use a repeatable pluck/actuation procedure and record actual string displacement or velocity with an independent calibrated measurement. Capture each string separately, then relevant simultaneous combinations, across pluck, sustain, bend/vibrato, mute, release and re-articulation states. Preserve all nine simultaneous Hall observations. | Raw time series; string identity/material/gauge/tuning; actual displacement/velocity trace; pluck location and excitation protocol; magnet/sensor geometry; rail and temperature; ADC mode/range/rate; sample timestamps; repeated trials and uncertainty. | Stage 2 plant/model reconciliation and the Stage 3 noise budget. Output: per-string signal distributions and a reviewed lower-bound/minimum-useful-signal statement. A single low-amplitude sample is not a minimum-string bound; no numeric detection threshold is set in advance. |
| HALL-01 | What are the real Hall output operating point, sensitivity, source impedance, noise, frequency response, channel spread and stable-output/startup behaviour? | Probe the sensor output at a documented low-loading boundary. Use a calibrated high-impedance digitizer/oscilloscope for time/noise/response, a controlled field source or registered magnet/displacement fixture for sensitivity, and an appropriate small-signal impedance method for source impedance. Characterize the complete nine-channel candidate and identify device lot/temperature. | Raw time/frequency captures; field and displacement references; measured load/probe impedance; excitation waveform and source impedance; sensor serial/lot; supply; thermal state; calibration; uncertainty; instrument bandwidth and noise floor. | Stage 2 Hall observation model, Stage 3 Hall/AFE/noise/startup studies. Output: observed response and uncertainty by channel/condition, clearly separated from datasheet limits and typical values. |
| PWR-01 | What current, voltage droop, startup transient and thermal behaviour occur on the sensor and ADC supply branches? | Bring up from current-limited programmable supplies. Measure current and voltage at the defined branch/reference points with calibrated DMM/SMU/current probe and differential probes; capture startup and representative activity. Record the actual regulator/source and decoupling configuration. | Supply setpoints and measured waveforms; per-branch current; inrush/steady state; rail ripple/droop; temperature; load activity; probe burden; instrument calibration; assembled option population and raw file hashes. | Stage 3 rail budget and shared supply/return analysis. Output: board-specific current and transient records. Preserve the unresolved DRV5055 Rev C table-versus-typical-graph discrepancy; measurement does not rewrite datasheet conditions. |
| PI-01 | What is the board's frequency-dependent shared sensor supply/return impedance? | Measure or validate an EM extraction of the complete 18-port network with a calibrated multiport impedance/VNA setup or equivalent. Inject a traceable small-signal current at each defined port in turn and record all port voltages under the exact ADC_AGND reference and documented board terminations. Use Kelvin access and characterize fixture/adapter parasitics. | Raw multiport sweeps; 18-port calibration/de-embedding; board and CAD revision; stackup and copper; exact reference plane and port convention; regulator termination; sensor rail voltage; temperature; local/shared decoupling and AIN10 loading; current/voltage amplitudes; source files and hashes; uncertainty and repeatability. | [18-port shared-rail evidence schema](../hardware/measurements/shared-rail-impedance-evidence.schema.json) and [analyzer](../signal_processing/stage3_shared_impedance_evidence.py). Output: complex 18×18 Z(f), then reviewed 9×9 differential-supply, Hall-output and AIN transfer matrices. No droop or mismatch budget is accepted until traceable current spectra and minimum-string signal bounds exist. |
| XTALK-01 | What directed AC aggressor-to-victim coupling exists across the nine active ADC channels and through the full Hall/AFE/ADC path? | Inject one low-distortion sinusoid at a time at a declared boundary (`adc_input_pins` or `hall_sensor_outputs`). Capture all nine channels simultaneously and a matched no-aggressor baseline. Repeat all nine aggressors at each selected frequency/configuration; preserve the source/termination network on every victim. | Native captures plus normalized nine-channel sample files; actual aggressor amplitude; baseline and victim detection floors; sample rate/count; ADC mode/range/bandwidth/calibration; temperature; source/termination network; injection boundary; all file hashes and normalization tool/version. | Preferred [raw-capture v2 schema/analyzer](../hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json) and [measurement guide](stage3-ads9324-ac-crosstalk-measurement.md). Output: all 72 directed pairs per frequency with uncertainty/detection bounds. Do not convert below-floor results to zero or treat the −100 dB DC isolation figure as AC evidence. |
| ADC-01 | Does the actual ADC-to-MCU interface meet sample timing, framing, alignment and sustained-throughput needs? | Probe CONVST, DRDY, CS, SCLK and data lanes at the ADC and MCU pins with a calibrated oscilloscope/logic analyzer. Record firmware timestamps, DMA/interrupt activity and worst-case DSP/MIDI load on the actual Teensy 4.0 feasibility target. | Raw pin captures; ADC register dump; frame/sample indices; firmware commit/build; MCU/clock/board identity; lane/data-length configuration; supply/IO levels; input threshold/probe load; calibration; dropped-frame and CPU-load logs. | [Stage 1 interface contract](stage1-electrical-interface-contract.md) and [startup/sample-alignment study](stage3-ads9324-startup-sample-alignment.md). Output: measured setup/hold, data-valid, previous-data-valid, frame cadence, jitter, throughput and dropped-frame evidence at the receiver pins. |
| FIX-01 | Are physical coordinates and actuator displacements repeatable enough to support the field-map and minimum-signal claims? | Re-register the same datum targets and sensor/string positions after disassembly/reassembly, magnet replacement, string replacement and thermal cycles. Compare independent measurements using the selected metrology chain. | Repeated datum/coordinate/displacement readings; operator and assembly procedure; tool calibration; temperature; fixture revision; alignment residuals; uncertainty budget; raw records. | P1 fixture acceptance. Output: a reviewed repeatability and uncertainty budget against the measurement resolution required by MAG-01 through SIG-01. |
| TH-01 | How do sensor response, rail behaviour and measurement results vary with temperature? | Use a controlled environmental chamber or thermal fixture with calibrated probes at the sensor, magnet, PCB and ambient locations. Allow and document soak/gradient conditions; repeat the applicable MAG, HALL, PWR, PI and ADC captures. | Temperature time series and gradients; soak/stability criteria; sensor/magnet/board IDs; rail conditions; instrument calibration; raw repeats; fixture materials and thermal expansion references. | Stage 2/3 thermal models and the applicable evidence contract. Output: measured temperature dependencies and uncertainty, not a replacement for datasheet guaranteed limits. |

## 3. Campaign boundaries and required configurations

The matrix deliberately distinguishes different electrical boundaries:

- **Sensor field geometry:** the field probe measures the physical field in the fixture coordinate frame. A field-map dataset needs field vectors at sensor positions and their actual sensitive-axis directions.
- **Hall output boundary:** measures the sensor output before the AFE. Its load, cable, probe and injection source must be declared.
- **ADC input boundary:** measures ADC/evaluation-board and interconnect behaviour at the ADC pins. It does not isolate silicon-only coupling unless other paths are demonstrated negligible or de-embedded.
- **Board rail impedance:** the 18-port network is referenced to `ADC_AGND`, with ports ordered `VCC1,GND1,...,VCC9,GND9`. Regulator output impedance is outside the passive board matrix and must be modelled separately.
- **ADC/MCU timing boundary:** timing at the MCU pin is the acceptance point for capture setup/hold and valid-data margin; a scope trace at the ADC output alone is insufficient.

A change in sensor/ADC part, board revision, stackup, source network, decoupling, termination, ADC mode, filter option, sample rate, firmware, temperature or fixture boundary creates a distinct configuration. Do not pool different configurations into one averaged dataset unless a reviewed model explicitly supports that combination.

## 4. Frequency, sample-rate and range selection

P0 does not select arbitrary sweep limits. Each campaign must state its required lower and upper frequency bounds, amplitudes, sample rates, ADC settings and ranges before data collection. The selected bounds must cover:
- The intended string-signal band and the current Hall/AFE/ADC response path.
- The frequencies and out-of-band energy that can affect aliasing or settling at the chosen acquisition cadence.
- The Stage 3 analysis bandwidth and its documented limits, without mistaking a model truncation for a physical filter boundary.
- Instrument noise floor, dynamic range, calibration uncertainty and fixture resonances relevant to the measurement.

For AC crosstalk, use coherent or otherwise traceable sine-fit acquisition with matched baselines and enough samples/cycles for the declared detection bound. The current raw-capture contract requires at least 1,024 samples per capture; the ADS9324 EVM guide recommends at least 32,000 samples for frequency-domain work, but the final count is a test-plan decision tied to frequency resolution, coherence and noise floor. Do not assume an EVM's native CSV is compatible with the project-normalized format.

For dynamic string and Hall tests, sample rate and analog bandwidth must be justified together. Keep the candidate 96 kSPS CONVST cadence separate from the ADS9324's serial output framing, and retain the actual capture sample rate in every data manifest.

## 5. Measurement uncertainty and evidence acceptance

Before a campaign, define an uncertainty budget for the measurand, not just the instrument's headline accuracy. Include as applicable:
- Calibration uncertainty, resolution, linearity and drift.
- Probe loading, active-volume dimensions and orientation error.
- Fixture datum registration, actuator backlash, displacement scale and alignment.
- Cable/adapter parasitics, source impedance, termination, reference-plane placement and de-embedding.
- Repeatability, channel-to-channel spread, thermal gradients and sample-to-sample variability.
- Data normalization, timebase error, trigger jitter, noise-floor estimation and fit residuals.

The instrument range and uncertainty must be capable of resolving the physical question at the intended confidence. If the uncertainty is too large, the result is inconclusive; do not widen a pass threshold after seeing the data.

A measurement campaign is accepted for model integration only when an independent reviewer can reproduce the configuration from its manifest, verify raw file hashes and calibration references, inspect the uncertainty method, regenerate the analysis, and trace every output to an identified board/fixture/device revision. Acceptance of the data package is not the same as acceptance of a product-performance threshold.

## 6. P0 blockers and no-go conditions

The following items remain unresolved and prevent the P0 interface from being frozen:

1. **Physical channel-to-sensor mapping review.** The field-map dataset order is left reference, string observations 1–7, right reference; Stage 1's electrical AIN order is string observations 1–7, left reference, right reference. The coordinate document proposes an explicit translation. Confirm it against the native channel definitions, firmware mapping and the final fixture before acquisition.
2. Actual instrument models, probes, adapters, calibration services and their uncertainty budgets.
3. Actual string set, string identities/order, gauge, material/construction, tuning and excitation protocol for the minimum-string campaign.
4. Magnet manufacturer/grade/material, physical geometry, magnetization direction, lot and mechanical retention approach.
5. Physical sensor locations, active-point offsets, package orientation and sensitive-axis directions.
6. A mechanically realizable datum/actuator scheme, displacement axes and useful displacement ranges.
7. Required test frequency bands, stimulus amplitudes, sample counts, capture rates and voltage/current ranges for each campaign.
8. Experimental-only component and operating-condition selections, with a documented check against the current datasheet revisions and the unresolved DRV5055 supply-current conflict.
9. Safe current limits, injection amplitudes, power sequencing and stop conditions for first power-on and fault tests.

**No-go:** Do not begin PCB placement/routing or fabricate an experimental board while any item above remains unresolved. Requirements or instrument planning may proceed, but the P0 acceptance gate is not passed until the owner/reviewer signs the interface baseline and measurement plan.

## 7. P0 acceptance checklist

- [x] Requirements-to-measurement rows cover geometry, static field, displacement response, nonlinearity/additivity, real string signals, Hall transfer/noise/startup, supply behaviour, 18-port impedance, AC crosstalk, ADC/MCU timing, fixture repeatability and temperature.
- [x] Each row names a measurement boundary, method, raw-data/provenance record, existing analysis/evidence destination and review output.
- [ ] Field-map sensor order and Stage 1 H/AIN mapping confirmed against firmware/native interfaces.
- [ ] Physical fixture datum features and the magnet/string/sensor registration method selected.
- [ ] Instrument/probe/adapter selections and measurement uncertainty budgets reviewed.
- [ ] String set and repeatable pluck/displacement protocol agreed for minimum-string characterization.
- [ ] Frequency bands, sample rates, stimulus ranges and safe injection/bring-up limits approved.
- [ ] Experimental-only candidate components and option population documented.
- [ ] P0 interface baseline independently reviewed and approved before any layout work.

The first two checkboxes mean the planning artifacts are drafted, not that P0 has passed. The remaining gates require physical/interface decisions and independent review.
