# Physical Characterization and Experimental Hardware Roadmap

**Status:** Owner-approved parallel workstream (2026-12-04). PR #145 established the roadmap scope. PR #146 (merge `d88af7b`) delivered the first two P0 planning artifacts; exact-head run #1016 and post-merge `main` run #1017 passed all 88 workflow steps. PR #147 (merge `cb6b808`) documented the current firmware/Stage 1 channel-map mismatch; exact-head run #1020 and post-merge `main` run #1021 passed all 88 workflow steps. The first two P0 planning deliverables are complete on `main`. PR #149 (merge `941f2b8`) added the source-level Teensy 4.0 FlexIO feasibility study. PR #150 (merge `40bd97c`) recorded the owner-approved ADS9324 nine-Hall-plus-AIN10 experimental acquisition target; its exact-head run #1050 and post-merge `main` run #1051 both passed all 88 workflow steps. This approves the experimental acquisition target only: the ADS9324 driver/parser, target capture, measurement interface and complete P0 gate remain open. P0 remains **not accepted**. No experimental board or mechanical fixture has been designed, fabricated, or validated yet.  
**Purpose:** Produce traceable physical evidence for the current nine-sensor / seven-string Hall pickup and its analog/ADC observation path.  
**Authority:** This roadmap authorizes requirements work, mechanical fixture design, experimental PCB schematic/layout, fabrication, assembly, and controlled bench characterization for the specific purpose of validating the current circuit and signal models. It does **not** authorize a production PCB, production BOM, manufacturing release, or revival of an obsolete board design.

## Relationship to the synthetic roadmap

The [synthetic circuit and oscillator validation roadmap](synthetic-validation-roadmap.md) remains authoritative for the schematic-level circuit, synthetic models, SPICE work, DSP research, and synthetic acceptance gates. This document is a separate, parallel source of truth for the physical experiments needed to replace assumptions with measured evidence.

The two roadmaps have deliberately different scopes:

- The synthetic roadmap defines what must be modelled and which software/schematic claims can be demonstrated without hardware.
- This roadmap defines the experimental fixture and measurement process needed to establish facts that a synthetic model cannot establish.
- A physical result may be used by the synthetic work only after its provenance, conditions, calibration, uncertainty and applicability have been reviewed and the result has been imported through the appropriate evidence contract.
- Physical evidence does not automatically complete a synthetic checklist item. The relevant model, report, tests and post-merge validation must also be updated.
- Missing physical evidence must remain visibly missing. No assumed, synthetic or unreviewed data may be promoted to measured/FEA evidence.

The synthetic roadmap's prohibition on physical implementation applies to that roadmap's deliverables. This parallel roadmap is the explicit, limited authorization for an experimental characterization assembly. It does not relax the synthetic roadmap's exit criteria or move its open items to completed.

## Non-goals and retained constraints

- No production-ready PCB, mechanical product, enclosure, fabrication release or manufacturing BOM.
- No resurrection of Rev A, split-board, integrated-master, pickup-side-ADC, FPGA, or other archived designs as an active baseline. All remain obsolete historical research.
- No silent changes to the current product objective: seven-string polyphonic guitar-to-USB-MIDI with independent per-string pitch expression.
- No pre-conversion summing of string observations; preserve seven independent string channels and two outer reference observations.
- No unsupported claim that the 10.2 mm sensor-centre concept is a released mechanical dimension. It must be reconciled with the actual string, magnet and sensor geometry before layout.
- No permanent selection of DRV5055 suffix, ADC, regulator, filter values, connectors, or MCU based solely on the present candidate model. Experimental choices must be recorded as prototype-specific decisions with source, rationale and consequences.
- The Teensy 4.0 remains the firmware/capture feasibility baseline unless measured target constraints justify a review; this roadmap does not authorize an FPGA migration.

## Current baseline and first action

**Active experimental hardware revision:** None.  
**Current candidate electrical baseline:** Nine DRV5055 Hall observations, the ADS9324 16-channel simultaneous ADC in the documented single-ended candidate mode, the existing passive AFE candidate, AIN10 sensor-rail monitoring, and the Teensy 4.0 capture baseline. These remain candidates, not released production selections.  
**Current physical evidence:** No measured sensor/magnet geometry, displacement-to-field calibration, minimum-string signal, PCB multiport impedance, physical AC crosstalk, or MCU capture-timing result is claimed by this roadmap.

The first action is to complete Phase P0 and freeze the experimental interfaces. Do not begin placement/routing before sensor/string/magnet geometry, the test fixture envelope, and the prototype measurement-access requirements are agreed. Electrical schematic preparation and test-instrument planning may proceed in parallel with mechanical fixture definition.

## Phase P0 — Experimental requirements and interface freeze

**Goal:** Convert the existing logical circuit and field-map contracts into a measurable experimental specification without pretending unresolved candidates have been selected.

- [x] Draft the [requirements-to-measurement matrix](physical-characterization-p0-measurement-matrix.md), linking each physical question to its evidence contract, measurement boundary/method, raw data, provenance/uncertainty and review output.
- [x] Define the [canonical coordinate/mechanical interface](physical-characterization-coordinate-interface.md): right-handed fixture frame, functional datum hierarchy, field-map channel order, explicit translation to Stage 1 H/AIN channels, sensor-axis and string-displacement sign conventions.
- [ ] Populate the actual nine sensor active-point positions, sensitive axes, seven string centre-lines, magnet pose/orientation and per-string displacement vectors/ranges from the physical assembly and metrology. (requires P1 fixture and geometry)
- [ ] Reconcile the nine sensing positions and two outer reference observations with the actual string spacing, string envelope, magnet geometry and mechanical mounting concept. Treat 10.2 mm as a concept constraint until this reconciliation is complete.
- [ ] Define a repeatable displacement reference and how string displacement or a calibrated surrogate is measured at every test point.
- [ ] Select prototype-only parts and operating conditions for Hall sensors, ADC, regulator, references, passive AFE, decoupling and controller. Record each choice as experimental-only, including datasheet revision, orderable manufacturer part number, voltage/current limits, tolerance, lifecycle check and unselected alternatives.
- [ ] Define test bandwidths, sample rates, input/output ranges, instrument loading, environmental ranges and required calibration checks for each planned measurement. Do not invent acceptance limits where the source signal or geometry is not yet known.
- [ ] Define safe board operating limits, current-limited bring-up procedure, fault-injection boundaries and explicit stop conditions.
- [ ] Review and approve the experimental electrical and mechanical interface baseline before starting PCB placement/routing.

**P0 status:** The requirements-to-measurement matrix and coordinate/mechanical interface are complete as planning artifacts. The owner approved the ADS9324 nine-Hall-plus-AIN10 interface as the experimental target in PR #150. The current ADS131M08 firmware remains a different eight-input implementation (seven strings plus one auxiliary sample); it is preserved separately and does not implement the approved experimental target. The ADS9324 native channel schema, driver, frame parser and field-map export path are not yet implemented or validated. Physical coordinates, instrument/calibration selections, safe operating limits and independent review remain open. P0 remains **not accepted**.

**P0 acceptance:** The versioned experiment matrix and interface-baseline package are independently reviewed; field-map and electrical channel identifiers are confirmed against firmware/native acquisition; the datum and displacement measurement method is mechanically realizable; instruments, ranges, bandwidths, sample rates, calibration and uncertainty are selected; safe operating/injection limits are approved; and all unresolved decisions have owners/dispositions. No board-layout task may be marked ready before this gate passes.

## Phase P1 — Mechanical and magnetic characterization fixture

**Goal:** Make sensor-to-string geometry controlled, adjustable where needed, and independently measurable.

- [ ] Design a rigid fixture that locates the seven strings, magnet assembly and nine Hall sensing positions in the agreed coordinate frame.
- [ ] Provide repeatable adjustment and measurement of string-to-sensor displacement over the declared operating envelope without relying on hand-position estimates.
- [ ] Define how the magnet is retained, oriented, identified and replaced without losing coordinate traceability.
- [ ] Provide access for a calibrated 3-axis field probe and define the probe's position/orientation registration and calibration record.
- [ ] Quantify fixture repeatability, alignment uncertainty, backlash, thermal drift and sensor/magnet repositioning uncertainty.
- [ ] Define reproducible pluck, sustain, mute and release conditions for measuring real string signals, including a declared minimum-string test case rather than an assumed amplitude.
- [ ] Record materials and nearby ferromagnetic components that could perturb the field.

**P1 acceptance:** Fixture drawings/CAD, datum definitions, assembly procedure, calibration records and an uncertainty budget are reviewed. Repeated measurements demonstrate that sensor positions and string displacements can be reconstructed within the declared uncertainty. No field-map claim is accepted from geometry alone.

## Phase P2 — Instrumented experimental electronics

**Goal:** Build a measurement-ready implementation of the current circuit candidate without contaminating the normal signal path or confusing prototype options with production decisions.

### Schematic and access requirements

- [ ] Produce a new experimental schematic revision from the current Stage 1 interface and Stage 3 circuit baseline; do not reuse obsolete PCB layouts as the design source.
- [ ] Preserve nine independent Hall outputs, two outer reference observations, AIN10 rail monitoring, ADC reference/clock/reset/CONVST/data interfaces and the documented signal-to-channel mapping.
- [ ] Provide accessible, low-loading observation points at each Hall output, each AFE output/ADC input, AIN10, sensor rail, ADC rails/references, ADC_AGND and relevant digital timing signals.
- [ ] Provide Kelvin-capable access for each of the nine sensor supply/return pairs so the shared-rail evidence contract's ordered 18-port impedance matrix can be measured or independently extracted. Document the exact port reference and return-current convention on the schematic.
- [ ] Provide a safe, documented way to inject calibrated current into the defined rail ports and to measure corresponding port voltages without changing the declared test termination. Record any fixture or adapter parasitics.
- [ ] Provide a controlled per-channel Hall-output/AFE injection and isolation method for AC crosstalk tests. The normal assembled signal path must be restorable and every test configuration must be unambiguous.
- [ ] Make decoupling, sensor-rail feed, optional pull-up/return candidates and relevant passive filter choices inspectable/configurable through documented prototype options. Do not populate mutually exclusive options simultaneously.
- [ ] Expose ADC and MCU timing signals so CONVST, DRDY, SCLK, CS and data-valid timing can be measured at the actual receiving pins.
- [ ] Ensure test pads and probe access do not introduce unanalysed loading into high-impedance analog nodes; include probe/load assumptions in the circuit model.

### Layout, build and identity

- [ ] Select and review exact prototype footprints/packages against manufacturer land patterns and assembly constraints.
- [ ] Place the sensor array from the approved mechanical datum and preserve the measured sensor axes and channel order.
- [ ] Separate sensitive analog observation paths from switching/digital return paths according to the schematic and documented current loops; record stackup, copper weights, plane references and via assumptions.
- [ ] Route the supply/return network so its actual geometry can be exported and tied to the impedance evidence package; avoid layout choices that make the test network inaccessible.
- [ ] Add board identity, revision, test-point labels, probe clearances, safe connector keying and documented configuration links.
- [ ] Complete schematic ERC, PCB DRC, netlist consistency, assembly checks and an independent layout review before fabrication.
- [ ] Archive native CAD, manufacturing outputs, stackup, BOM, assembly drawings, source commit and SHA-256 manifest. Mark the assembly **experimental / not for production**.

**P2 acceptance:** The prototype's schematic, PCB geometry, stackup, BOM and measurement-access plan correspond to one identified revision. The complete 18-port network is accessible under a defined reference/termination convention; all nine analog channels and required ADC timing signals are probeable; ERC/DRC and independent reviews pass; and the manufacturing package is reproducible. This authorizes fabrication of the experiment only, not production.

## Phase P3 — Safe bring-up and fixture correlation

**Goal:** Prove that the assembled experiment matches its documented configuration before collecting performance evidence.

- [ ] Verify assembly identity, polarity, orientation, solder joints, continuity, shorts and isolation before applying power.
- [ ] Bring up each supply with current limits and record rail sequence, inrush, steady-state current and rail voltages.
- [ ] Verify sensor quiescent outputs, ADC references/common-mode, AIN10 monitoring, reset/startup behavior and channel mapping.
- [ ] Confirm that the measurement probes, adapters and fixtures do not materially change the circuit response; document de-embedding or loading corrections where applicable.
- [ ] Exercise test links, injection paths and isolation configurations; verify return to the normal signal path.
- [ ] Capture a baseline raw dataset and preserve instrument configuration, calibration, environmental conditions, board identity and source hashes.

**P3 acceptance:** No unexplained current, rail, clipping, channel-map, startup, continuity or configuration failures remain. The raw baseline dataset is traceable to the assembled board and the reviewed test fixture. Failed or modified boards receive a distinct identity/revision and are not silently pooled with prior results.

## Phase P4 — Physical characterization campaigns

Run campaigns with independent raw captures and configuration manifests. Do not collapse distinct physical questions into one summary score.

### P4a — Magnetic field map and displacement calibration

- [ ] Measure the static 3D field vector at all nine sensor locations in the agreed coordinate frame.
- [ ] Measure field changes over each of the seven string tracks and declared displacement axes/ranges, with calibrated displacement and uncertainty.
- [ ] Generate the canonical 9×7×3 displacement-gradient input and validation samples required by the existing field-response contracts.
- [ ] Test single-string response, pairwise response/additivity and the declared multi-string combinations; retain raw observations and worst-case residuals.
- [ ] Compare the measured response with the Gaussian stress proxy without treating the proxy as ground truth.

**P4a evidence:** Provenance-linked field-map document, coordinate and geometry files, calibration certificates, raw samples, uncertainty, validation plan and review report. The continuous-domain error-bound contract remains unverified unless independent source bounds are supplied and validated.

### P4b — Minimum-string signal and sensor response

- [ ] Capture representative real pluck, sustain, bend, vibrato, mute and release behaviour on all seven strings, including the declared quiet/minimum-string and low-B conditions.
- [ ] Measure dynamic field and Hall-output amplitudes against calibrated displacement and the static operating point.
- [ ] Measure Hall output noise, source impedance and frequency response over the intended signal band, including channel-to-channel and temperature variation where practical.
- [ ] Measure startup, stable-output and recovery behavior at the actual operating conditions and record whether the result is guaranteed, typical or observed-only.
- [ ] Establish a defensible minimum-string signal distribution with provenance and uncertainty before proposing any numeric noise/detection threshold or choosing a Hall suffix from that threshold.

**P4b evidence:** Per-string raw captures, measurement conditions, sensor identity/lot, displacement trace, spectrum/noise analysis, uncertainty and a reviewed lower-bound signal statement. A single convenient pluck is not a minimum-string bound.

### P4c — Shared supply/return impedance and AC crosstalk

- [ ] Measure or independently validate the board's 18-port complex impedance matrix over the required frequency band using the exact port convention, ADC_AGND reference, board revision and documented terminations.
- [ ] Preserve calibration/de-embedding records, current injection, all port voltages, instrument/fixture configuration, raw sweeps, repeatability and uncertainty.
- [ ] Validate reciprocity/passivity and source hashes with the existing [shared-rail impedance evidence contract](../hardware/measurements/shared-rail-impedance-evidence.schema.json) and analyze the transfer matrices with [the Stage 3 analyzer](../signal_processing/stage3_shared_impedance_evidence.py).
- [ ] Measure aggressor-to-victim AC crosstalk across frequency, amplitude, channel combinations, source impedances and relevant board configurations. Preserve raw synchronized channel captures and fixture calibration.
- [ ] Separate direct electrical coupling, shared supply/return coupling, sensor/magnetic coupling, ADC channel behavior and fixture/instrument feedthrough wherever the test design permits.
- [ ] Combine measured transfer functions with traceable sensor-current and signal spectra before calculating voltage error or mismatch contribution.

**P4c evidence:** Board-specific measured/extracted matrix and crosstalk datasets tied to exact board/CAD/stackup revisions, source hashes, calibration, terminations, frequency coverage, uncertainty and independent review. The analyzer's mathematical checks alone do not authenticate the assembly, instrument calibration or measurement method.

### P4d — ADC/controller capture and timing

- [ ] Capture CONVST, DRDY, SCLK, CS and all active data lanes at the actual ADC and MCU pins under the selected operating mode.
- [ ] Measure setup/hold, data-valid, previous-data-valid, frame integrity, channel ordering, sample alignment, dropped-frame behavior and sustained throughput.
- [ ] Verify DMA/interrupt/firmware timing and processing headroom on the actual Teensy 4.0 baseline, including worst-case concurrent MIDI/DSP load.
- [ ] Measure end-to-end acquisition latency and jitter from sample trigger through the firmware's timestamped sample buffer.
- [ ] Update timing assumptions only from captured traces tied to firmware, clock and hardware revisions.

**P4d evidence:** Raw logic-analyzer/oscilloscope captures, firmware commit/build identity, MCU and ADC revisions, acquisition logs and a reviewed timing budget. Datasheet timing calculations remain separate from actual target validation.

## Phase P5 — Evidence integration and model reconciliation

**Goal:** Feed physical results back into the existing analysis without losing provenance or overstating what one experiment proves.

- [ ] Import only reviewed physical/FEA inputs that satisfy their current JSON Schemas and evidence contracts; preserve source files and SHA-256 digests.
- [ ] Replace the Gaussian spatial stress proxy only after field-map geometry, calibration, validation samples and applicable error bounds are accepted.
- [ ] Recalculate minimum-string signal/noise and headroom budgets only after the minimum-string and field geometry evidence is reviewed.
- [ ] Add measured AC crosstalk and shared-rail transfer effects without extrapolating DC isolation specifications or using unmeasured spectra.
- [ ] Reconcile measured ADC/controller timing with the interface contract and the DSP capture assumptions.
- [ ] Update the synthetic models, regression tests, reports, review packages and relevant Stage 3 checklist entries. Keep every item open until its own acceptance criteria pass on merged `main`.
- [ ] Record deviations between prediction and measurement, including failed hypotheses and model limitations; do not tune parameters solely to hide unexplained residuals.

**P5 acceptance:** Every imported physical datum has traceable origin, revision, units, calibration, uncertainty, conditions and reviewer disposition. Re-running the updated analysis from archived inputs reproduces its report. Model changes and Stage 3 status changes are separately validated on `main`.

## Experimental-workstream exit gate

This roadmap is complete only when:

- The experimental fixture and board revisions are identified and reproducible.
- The field/displacement, minimum-string, shared impedance/crosstalk and ADC/controller timing campaigns have traceable evidence or explicitly documented justified non-applicability.
- Raw measurements, calibration records, source CAD/geometry/stackup, BOM, firmware identity and report artifacts are archived with hashes.
- Independent review accepts the measurement methods, uncertainty and evidence contracts.
- The resulting model changes and corresponding synthetic Stage 3 checklist updates pass on merged `main`.

Passing this gate demonstrates that the current models have been reconciled with the measured experimental assembly to the stated limits. It does **not** establish production readiness, manufacturing yield, long-term reliability, environmental qualification, mechanical product readiness, or authorization for a production PCB.

## Immediate handoff

A new engineer starting this work should:

1. Read the [main-branch handoff standard](main-branch-handoff-standard.md), the [synthetic roadmap](synthetic-validation-roadmap.md), the [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md), the [field-response validation schema](../hardware/magnetic-model/field-response-validation.schema.json), and the [shared-rail impedance evidence guide](stage3-shared-rail-impedance-evidence.md).
2. Complete Phase P0 before starting placement/routing.
3. Keep the sensor/magnet geometry and measurement fixture as the mechanical source of truth; do not derive them from obsolete Rev A board files.
4. Keep experimental BOM choices, physical observations and model assumptions separately labelled.
5. Hand off all results with exact board, fixture, instrument, firmware and source identities so another engineer can reproduce or reject them.

The matrix and coordinate/mechanical interface are the first two completed P0 planning deliverables. The owner-approved experimental acquisition target is the Stage 1 ADS9324 nine-Hall-plus-AIN10 interface (PR #150, merge `40bd97c`); the ADS131M08 seven-plus-auxiliary firmware remains a separate, unchanged implementation. A separate test-only Teensy 4.0 FlexIO1 GPIO/DMA prototype is now implemented in PR #152, with a dedicated PlatformIO environment, host-side plan tests and a 10,000-capture repeated-pattern stress pass. It is intentionally not an ADS9324 driver and does not link the ADS131M08 main firmware image. **Next P0 action:** run the prototype on an actual Teensy 4.0 and verify the 120 MHz root, bounded 64-cycle SCLK burst, frame-trigger start/stop, SHIFTER7→6…0 lane ordering, complete eight-word/32-byte SHIFTBUF bank, DMA request cadence, cache-safe buffer turnover and re-arm using a scope/logic analyzer plus the serial summary. The source-level study and a successful cross-compile are not physical proof. The 24-bit/96-SCLK partial-bank path remains unimplemented and unqualified. Only after the physical loopback is deterministic should the separate ADS9324 channel schema, driver and parser be implemented; ADC mode/timing closure and the other P0 acceptance items remain open. Do not connect the ADC, begin data acquisition, or start PCB placement/routing until the loopback is deterministic and the full P0 acceptance list is approved.
