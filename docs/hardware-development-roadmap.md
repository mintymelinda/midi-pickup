> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Hardware Development Roadmap

**Status:** Active engineering plan  
**Scope:** Nine-sensor native Hall Rev A architecture (seven string sensors plus two outer ambient-reference sensors), three-source differential AIN7 diagnostics, Teensy acquisition firmware, signal processing, a separately gated Cycfi Nu Multi 7 compatibility investigation, mechanical assembly, and manufacturing outputs.

This roadmap describes work that can be completed in the development environment before physical parts or a test guitar are available. Calculations, CAD checks, circuit simulations, and synthetic-signal tests are useful engineering evidence, but they are not substitutes for bench measurements or a final instrument fit check. Each result must be labelled by its evidence class.

## Active Rev A integrated master-assembly direction

The current hardware CAD deliverable is now governed by the [Rev A Integrated Master Assembly Roadmap](rev-a-integrated-master-assembly-roadmap.md). It requires one integrated schematic project and one authoritative master PCB file containing the nine-sensor pickup/acquisition region and the Teensy/controller region, both fully routed and populated before the master is separated at assembly time. The prior separate controller/sensor-strip placement files and the pickup-side ADC studies remain engineering references only; they are not a substitute for this integrated design. The rejected auto-packed PR #73 layout is explicitly not a placement baseline.

This roadmap remains the system-level plan for firmware, signal processing, simulation, and validation. Where earlier hardware CAD sequencing or physical-partition text conflicts with the integrated master-assembly document, the integrated master-assembly document governs the hardware implementation.

## Engineering principles

- Keep the seven string channels independent from sensor to ADC; do not sum them before conversion. The current Rev A CAD passively averages the two outer Hall sensors, but the latest architecture review prefers retaining their signals independently if a dedicated ambient ADC is added. Do not treat the current averaging network as an immutable requirement.
- Keep guitar-specific sensor spacing, board outline, magnet geometry, and mounting details adjustable until the target instrument is measured.
- Prefer reproducible, headless tools in CI. Pin tool versions or container digests when practical, and record tool versions in reports.
- Make early CI informative rather than pretending an unrouted PCB can pass fabrication-grade DRC.
- Do not suppress genuine errors to make a workflow green. Document intentional exceptions with a reason and a review owner.
- Avoid hardware-dependent CI requirements. Use host-side models, generated stimuli, and simulation until physical hardware becomes available.
- Distinguish **calculated**, **simulated**, **synthetically tested**, **CAD-checked**, and **bench-validated** results in documentation and generated reports.

## Compatibility branch and rollback boundary

The native Hall Rev A design is the protected baseline for the Nu Multi 7 investigation: [baseline commit and rollback instructions](baselines/2026-11-30-hall-rev-a-pre-nu-multi.md). Compatibility work is additive and must not silently alter Hall-specific sensor topology, analog conditioning, PCB layout, or native firmware defaults. A dedicated baseline branch points to the exact pre-investigation commit. A Git tag is still to be created when tag-write access is available.

The compatibility target is the Cycfi [Nu Multi 7](https://www.cycfi.com/product/nu-multi-7/). The design goal is direct integration into a compact, self-contained controller, not a Nexus-style external breakout. See [design note 014](../hardware/design-notes/014-nu-multi-7-compatibility.md) for documented facts, unknowns, and staged acceptance gates.

## Current baseline

- **Nine physical Hall sensors:** U_H1/U_H9 are the left/right outer ambient-reference sensors; U_H2–U_H8 are the seven string sensors (high E through low B). The seven string outputs remain independent on ADS131M08 AIN0–AIN6.
- **Ambient sensing — current CAD:** R100/R101 are matched 10 kΩ, 0.1% resistors from the two outer Hall outputs to HALL_AMBIENT, with nominal 5 kΩ Thevenin source resistance on sensor-strip J1 pin 17. **Latest preferred direction, not yet implemented:** remove the passive average and route HALL_AMB_L and HALL_AMB_R independently to a dedicated second ADS131M08, subject to connector/header, clock/synchronization, SPI/DRDY, power, and placement review.
- **AIN7 and witness:** the current CAD multiplexes calibration, TRRS witness, and averaged Hall ambient onto AIN7 through U4/U6. The latest preferred direction is to keep the existing ADS131M08 for seven strings plus the witness on AIN7 (with calibration retained as an optional diagnostic mode), and move the two outer Hall references to a second, identical ADS131M08. The witness is intended to contribute during normal playing by sensing secondary guitar sounds (for example pick attack and tapping), not merely to serve as an environmental-interference diagnostic. This is an architecture direction, not yet a schematic/PCB implementation. See design notes 005 and 016.
- **Controller PCB:** current Rev A Teensy 4.0/ADS131M08 controller placement includes the channel-8/UI circuitry and the U4/U6 ambient selection additions. It is unrouted and not fabrication-ready. The latest PR #57 CAD report retains 240 unconnected items; these are expected to remain under review while routing is incomplete.
- **Sensor-strip PCB:** the nine-sensor placement study includes nine DRV5055A2 footprints, nine local bypass capacitors, R100/R101, and the 2×10 connector. The nine sensor centres use 10.2 mm pitch (81.6 mm first-to-ninth span); the middle seven string sensors span 61.2 mm. It is unrouted and not fabrication-ready. PR #57 reports 57 unconnected items and a connector footprint-library mismatch requiring follow-up review, not a reason to regress the accepted placement.
- **Ambient simulation:** the dedicated ngspice study now passes its numerical checks. It covers 24 averaging/source-impedance corners, eight ambient AC cases, nine headroom cases and 12 selector transitions. It reports a 1.393–2.336 kHz ambient-path −3 dB corner, 0.181–0.902 ms analog settling, and a differential-headroom warning at the DRV5055 output endpoints. Physical Hall output / magnetic-field measurements and AIN7 bench validation remain open; see [Design Note 016](../hardware/design-notes/016-nine-sensor-ambient-reference.md).
- **Nu Multi 7:** a separate compatibility investigation only. No Nu-specific electrical connections are authorized until the actual interface is verified. The Hall topology and benchmark remain protected regression references.
- KiCad ERC/DRC and netlist/parity checks are automated review evidence, not proof of fabrication readiness. DRC remains report-only while the boards are unrouted.

## Agreed next-stage sequence

The active execution order is:

1. **Architecture documentation reconciliation — complete**. The README and roadmap now reflect the nine-sensor topology, two-sensor ambient averaging, three-source AIN7 path, and actual controller/sensor-strip CAD status. No PCB or schematic changes were made.
2. **FPGA versus MCU architecture feasibility — desk study complete; decision deferred**. Design Note 017 records falsifiable hypotheses, calculated dual-ADC bus load, candidate architectures, a complete-system cost model, measurable acceptance criteria, and the gated experiment plan. The current Teensy 4.0 remains the baseline. No FPGA, dual-ADC, PCB, firmware, or pin-map change is authorized. The dual-ADC Teensy experiment is deferred until an appropriate, orderable hardware fixture exists; do not treat desk calculations as bench validation.
3. **Ambient/AIN7 analog simulation** — extend the ngspice test coverage for the two-sensor averaging network, nominal 5 kΩ Thevenin source resistance, AIN7 common-mode/differential headroom, mux switching in both directions, and settling. Keep modeled assumptions distinct from datasheet limits and physical measurements.
4. **Physical ADC acquisition validation — next hardware gate**. Use the Teensy 4.0 and ADS131M08 hardware to measure MCLK, SPI, DRDY, CRC, DMA timing, frame continuity, fault recovery, and calibrated signals at all ADC inputs, including ambient AIN7 headroom and settling. Host tests and target compilation are not physical validation.
5. **Seven-string pitch-to-MIDI pipeline** — reconcile the 64 ms shortest passing synthetic analysis window with the initial <15 ms note-on target; implement causal onset/early pitch, refinement trackers, independent bend output, note lifecycle, MPE and USB MIDI. Preserve the existing Hall synthetic corpus and 64 ms benchmark as regression references.

   **Current investigation gate:** correct and instrument the temporal detector corpus before tuning production behavior. Keep distinct fixtures for same-string re-articulation, cross-string transitions, adjacent-channel leakage, chords, and noise-only negatives. Score note-on/note-off edges and event-level misses separately from frame-level activity. Use the resulting traces to justify hysteresis, per-string state, pitch-confidence gating, and early-note/refinement policies; do not treat the old 19.7% transition result as valid because its fixture used channel 0 for both notes.

   **Parameter-study increment:** sweep RMS thresholds, onset confirmation, and release confirmation against quiet sustained notes and isolated pick-transient stress fixtures. Treat one-frame activity as provisional only unless pitch/continuity evidence rejects transient and neighboring-string triggers. Do not select production values from synthetic sweeps alone; require recorded pickup data and instrument-specific characterization.

   **Early note-validator increment:** compare 8/16/24/32/64 ms harmonic and periodicity evidence, apply open-string-anchored channel pitch bounds, and compare early estimates with the existing 64 ms YIN reference. Score note-on and note-off precision, recall, and latency independently. Explicitly retain the in-range adjacent-string leakage ambiguity (D3 fret 5 and G3 open are frequency-compatible); pitch bounds alone are not a universal crosstalk solution. Proposed acceptance targets are recorded in `signal_processing/note_validator_study.md` and remain unvalidated.
6. **Nu Multi compatibility, separately** — complete the actual Nu Multi interface investigation before any Nu-specific electrical connections. Preserve the Hall electrical profile and benchmark as regression references.

This order supersedes older parallel/overlapping execution suggestions below. Historical PR notes remain useful as provenance but must not override this current sequence.


## Latest architecture review — common ADC parts and continuous witness role (2026-11-30)

This section records the decisions and preferred direction from the latest design review. It supersedes earlier cost-led suggestions to add a smaller, different ADC, but it does **not** claim that the schematic or PCB has already been changed.

### Component-commonality decision

- Prefer fewer unique BOM line items and repeated, familiar packages over minimizing the unit price of an individual IC.
- Do **not** introduce an ADS131M02 solely to save cost for the two outer Hall sensors.
- If a dedicated ambient converter is adopted, the preferred candidate is a second **ADS131M08 in the same exact orderable part/package** as the existing U1. The extra channels may remain unused; that is acceptable if it materially simplifies sourcing, assembly, spares, and design maintenance.
- This is a preferred architecture direction, not yet a fully approved electrical implementation. Confirm exact MPN/package, availability, power/reference requirements, PCB area, and total BOM impact before changing CAD.

### Preferred signal partition to evaluate

- Existing ADS131M08 U1: AIN0–AIN6 remain the seven independent string channels; AIN7 is reserved for the external witness coil during normal operation, with the existing calibration stimulus retained as an optional engineering diagnostic.
- Additional identical ADS131M08: acquire HALL_AMB_L and HALL_AMB_R as two independent outer Hall channels. Do not average them together on the pickup strip if this topology is adopted.
- Keep all nine physical DRV5055A2 sensors and the accepted 10.2 mm string pitch / 81.6 mm outer span unchanged.
- The witness coil is a performance input intended to capture secondary guitar sounds such as pick sounds and tapping. It is distinct from the outer Hall ambient references and from the controller's electrical calibration stimulus. Its useful bandwidth, sensitivity, placement, coupling, and susceptibility to interference still require characterization; do not assume cancellation or a specific acoustic response before measurement.

### Required engineering checks before schematic/PCB changes

1. Verify whether both ADS131M08 devices can share the intended master clock and SPI bus while retaining correct independent chip-select, DRDY, reset/sync, configuration, and fault handling.
2. Establish whether simultaneous sampling and deterministic phase alignment are supported by the exact clock/SYNC arrangement; do not assume shared MCLK alone guarantees phase alignment.
3. Quantify the two ADCs' filter/group delay and synchronization behavior, and how firmware aligns ambient samples with the seven string channels and witness data.
4. Rework the pickup-strip 2×10 connector pin allocation to carry both outer sensor outputs independently, preserving adequate power and ground returns. Audit the mating controller connector, header count, pin count, pinout, and physical connector availability as one interface.
5. Audit controller Teensy headers and spare GPIO/CS/DRDY/reset resources; do not silently repurpose committed Teensy pins or change the ADC SPI/DRDY/RESET/MCLK assignments.
6. Recalculate analog supply current, decoupling, reference strategy, routing/return paths, board area, and BOM.
7. Update netlist invariants, firmware acquisition model/tests, simulation, and manufacturing documentation together with any approved CAD revision.

Until those checks are complete, the committed Rev A CAD remains the nine-sensor / averaged-ambient / three-source-AIN7 implementation described in Design Note 016. No PCB regression or implicit architecture migration is authorized by this documentation update.

## Workstreams and sequence

### 0. Rev A nine-sensor Hall and three-source AIN7 architecture — captured

**Purpose:** Preserve the completed Rev A topology as the native Hall baseline before advancing validation. This workstream records the design state; it does not authorize further PCB changes during the documentation-reconciliation stage.

Completed in PR #57 and documented in [design note 016](../hardware/design-notes/016-nine-sensor-ambient-reference.md):
1. Nine DRV5055A2 physical sensors: seven independent string sensors plus left/right outer ambient-reference sensors.
2. Seven string outputs remain independent on ADS131M08 AIN0–AIN6.
3. R100/R101 form a passive average of the two outer sensor outputs; each is 10 kΩ, 0.1%, giving a nominal 5 kΩ Thevenin source resistance. HALL_AMBIENT is routed over J1 pin 17.
4. AIN7 is differential and selects calibration, TRRS witness, or ambient relative to buffered VCM_1V65 through the U4/U6 TMUX1136 selector arrangement.
5. AUX_SOURCE_SEL and active-low AUX_AMBIENT_SEL have pull-up reset defaults that retain the calibration-safe selection.
6. The controller and sensor-strip PCB placement studies include the new topology but remain unrouted and not fabrication-ready.

**Remaining acceptance:** dedicated ambient-path simulation; physical ADC/analog bench validation; complete routing and subsequent electrical/mechanical review. Do not alter the accepted PCB placement in the next documentation-only stage.


### 1. CAD validation and review artifacts

**Purpose:** Make schematic and PCB changes reviewable and catch structural mistakes before layout progresses.

Tasks:
1. Inspect the first real KiCad ERC and DRC JSON outputs. Confirm the workflow actually retains downloadable reports; fix artifact publication if necessary.
2. Record the current baseline findings, separating genuine schematic errors, intentional unused pins, and expected unrouted-board DRC findings.
3. Add machine-readable design invariants for the seven-channel architecture:
   - exactly seven assigned Hall signal nets;
   - expected mapping from each Hall signal to its ADS131M08 input pair;
   - channels 0–6 remain seven independent string inputs; channel 8 is the approved selectable calibration/witness diagnostic path;
   - required supply and ground nets reach the intended components;
   - matched channel component values remain consistent;
   - footprint references and schematic/PCB parity remain valid.
4. Generate schematic PDF/SVG previews and a PCB render or 3D view in CI where supported.
5. Publish a concise design summary: component/footprint counts, net counts, unconnected items, board dimensions, and tool versions.
6. Keep DRC in report-only mode while routing is incomplete. Once the board is routed, resolve genuine findings and document intentional exceptions before enabling violation-based failure.

Acceptance:
- KiCad CLI opens both schematics and the PCB in the official container.
- ERC/DRC reports are accessible from the workflow run.
- Invariant checks fail on deliberate test mutations and pass on the current design.
- The auxiliary-channel placeholder is explicit: CI must not silently accept a partially wired or accidentally repurposed channel 8.
- Generated review artifacts correspond to the exact commit being reviewed.

### 2. Circuit simulation with ngspice

**Purpose:** Quantify analog assumptions without waiting for components or a bench setup.

Build reproducible ngspice testbenches for:
- the 10 kΩ / 10 kΩ VCM divider and filtering;
- OPA320 unity buffer, 15 Ω isolation resistor, and reservoir capacitor;
- one representative AC-coupled Hall input channel;
- the differential input RC network and its seven-channel matching;
- supply startup and load-step behavior where adequate device models exist.

Evaluate:
- VCM startup, settling, ripple, and load response;
- buffer stability and transient response with the post-isolation reservoir capacitor;
- AC-coupling and differential-filter frequency response;
- component-tolerance sensitivity and effective capacitor-value assumptions;
- headroom at the ADC pins for bounded sensor-output scenarios;
- noise contributions where model quality supports a defensible estimate.

Model policy:
- Use vendor macromodels when available and compatible; record their source and revision.
- Use explicit idealized or behavioral models only for the behavior they represent.
- Do not invent a noise model or claim realistic noise performance from an ideal source.
- Label model limitations and parameters that still require datasheet or bench confirmation.

Acceptance:
- Simulation decks run reproducibly in a versioned container.
- CI stores raw simulation outputs and plots.
- Key operating points and frequency-response limits are checked automatically.
- Reports clearly distinguish model output from measured circuit behavior.

### 3. Electrical design invariants and power/timing budgets

**Purpose:** Catch cross-file errors that ERC/DRC cannot understand.

Automate checks for:
- sensor-to-ADC channel mapping and connector pinout;
- VCM network topology and matched per-channel component values;
- regulator input/output and rail consumers;
- ADC reference, clock, reset, chip-select, and DRDY connectivity;
- Teensy 4.0 pin assignments and voltage-domain assumptions;
- connector pin numbering and ground-return adjacency;
- expected component values, package identifiers, and footprint assignments.

Add calculation scripts or documented notebooks for:
- 3.3 V rail current and regulator thermal margin;
- ADC SPI frame bandwidth including status/CRC configuration;
- Teensy buffering and DMA service budget at the target frame rate;
- ADC digital-filter group delay and end-to-end latency budget.

Acceptance:
- Each check is traceable to a design requirement or datasheet constraint.
- A deliberately broken mapping, missing rail, or changed channel value causes CI to fail with an actionable message.
- Derived numbers include their assumptions and source references.

### 4. Teensy firmware CI and ADC host model

**Purpose:** Develop and test acquisition firmware without a physical Teensy or ADS131M08.

Tasks:
1. Establish a reproducible Teensy 4.0 build using the selected toolchain and board support package.
2. Separate hardware register/SPI access from acquisition framing and higher-level logic so the latter can be compiled and tested on the host.
3. Add host-side unit tests for ADS131M08 frame parsing, sign extension, channel ordering, status/CRC handling, reset/configuration sequences, and fault reporting.
4. **First deterministic model increment:** model reset/release, MODE/CLOCK WREG and RREG command/response pipelining, 32 kSPS DRDY cadence from 8.192 MHz CLKIN, four post-SYNC settling conversions, deterministic eight-channel frames, output CRC generation, missing-DRDY injection, CRC/padding corruption, and late-transfer/overrun invalidation. It uses production register-frame builders and the production frame decoder. Undocumented register reset defaults and unsupported analog/silicon timing claims are intentionally excluded.
5. **Completed in PR #44:** connect the production Teensy DRDY/DMA path to a shared host-testable acquisition lifecycle. Ticketed transfers preserve sequence/timestamps; pending DRDY replacement and in-flight invalidation are counted; DMA start rejection, uncertain completion, and a wrap-safe 63 µs timeout latch fail-closed recovery (DRDY detached, CS high, ADC RESET low). Host tests cover normal sequence continuity, pending replacement, active overrun, start failure, stale callback suppression, timeout across micros rollover, and bounded queue pressure. Automatic DMA-channel reinitialization and in-place command-pipeline resynchronization remain intentionally unimplemented; runtime recovery requires a full MCU restart.
6. Add static analysis and sanitizers to host tests where supported.

Acceptance:
- CI builds the Teensy firmware from a clean checkout.
- Host tests run without physical hardware.
- Simulated SPI tests cover register command pipelining, normal frame acquisition, DRDY cadence, settling, CRC faults, missing DRDY, and in-flight overrun invalidation.
- Host acquisition lifecycle tests exercise the same state machine used by the Teensy ISR/service/DMA callback, including timeout, uncertain DMA start, stale completion, queue pressure, and fail-closed recovery.
- The firmware reports dropped frames and buffer overruns rather than silently losing alignment.
- Hardware-specific timing claims remain provisional until measured on a real Teensy.

### 5. Signal-processing research and synthetic test corpus

**Purpose:** Develop pitch tracking against known ground truth before pickup recordings exist. The current temporal benchmark's shortest passing analysis window is 2048 samples (64 ms) at 32 kSPS with an 8 ms hop. This is a synthetic-study result, not a product note-on implementation or proof of the <15 ms target. The next pipeline must separate early causal onset/initial pitch from subsequent longer-window refinement, and preserve the 64 ms result as a regression reference.

Generate deterministic seven-channel signals with configurable:
- fundamental frequency across the instrument's range, including low B;
- harmonic balance and strong second/third harmonics;
- pluck attack, decay, sustain, and release;
- vibrato, bends, slides, and pitch transitions;
- noise, hum, clipping, and amplitude variation;
- simultaneous notes, sympathetic components, and controlled channel crosstalk.

Benchmark candidate algorithms rather than committing prematurely to one:
- autocorrelation and YIN-family estimators;
- harmonic product/spectral approaches;
- hybrid time/frequency estimators and confidence logic.

Measure:
- pitch error in cents and octave-error rate;
- onset and release detection latency;
- bend tracking error, jitter, and update cadence;
- missed and false notes;
- CPU time and worst-case processing budget per block;
- behavior under low fundamentals and dominant upper harmonics.

Acceptance:
- Every generated fixture carries machine-readable ground truth.
- Tests include single-string and seven-string simultaneous cases.
- Performance thresholds are explicit and versioned.
- Synthetic results are not described as real-pickup performance; recorded-instrument validation remains a later milestone.

### 6. Parametric mechanical CAD

**Purpose:** Explore assembly and clearances without locking the design to an unmeasured guitar.

Use a scriptable CAD workflow (for example, FreeCAD or OpenSCAD) to model:
- adjustable nine-sensor carrier with seven string positions and two outer ambient-reference positions;
- replaceable sensor pockets and package-orientation references;
- provisional magnet/pole-piece placeholders;
- height-adjustment and mounting concepts;
- controller-board and connector envelopes;
- cable exits, keep-outs, and assembly access.

Keep string spacing, sensor row position, pickup envelope, magnet dimensions, and mounting datums as named parameters. Use example dimensions only as clearly labelled scenarios, never as the assumed target guitar.

Acceptance:
- Parametric source files are version-controlled.
- CI can regenerate neutral exchange meshes or STEP/STL outputs where tool support permits.
- Clearance checks run against parameterized scenarios.
- Final coordinates and manufacturing dimensions remain blocked on actual target-instrument measurements and magnetic design calculations.

### 7. Manufacturing and release automation

**Purpose:** Produce a consistent, reviewable output bundle only after design checks are satisfied.

Generate:
- BOM with manufacturer part numbers and lifecycle/availability notes where known;
- Gerbers and drill files;
- pick-and-place/centroid data;
- schematic PDFs and assembly drawings;
- 3D board and assembly renders;
- firmware binaries and build metadata;
- a revision manifest linking every output to a Git commit and tool versions.

Release gates:
- no unresolved electrical invariants;
- KiCad ERC findings reviewed;
- routed-board DRC findings resolved or explicitly waived;
- footprints and orderable packages reviewed;
- schematic/PCB parity confirmed;
- mechanical dimensions and magnetic calculations reviewed;
- manufacturing outputs regenerated from the release commit.

Do not produce or label a fabrication release while the PCB is unrouted or the guitar-specific sensor/magnetic assembly remains undefined.

## CI evidence and reporting

Every hardware PR should aim to produce a compact evidence bundle:
- ERC/DRC summaries and raw reports;
- schematic previews and PCB/3D renders;
- netlist and architecture-invariant results;
- simulation plots and numerical summaries;
- firmware build/test results when firmware exists;
- synthetic pitch-tracking benchmark results when the signal-processing code exists.

A green workflow means only that the checks configured for that workflow passed. It does not imply that the hardware has been physically validated.

### 8. Alternate sensor input compatibility — Cycfi Nu Multi 7

**Purpose:** Support an existing seven-string Nu Multi installation without changing the primary Hall design or adding an external breakout box.

Tasks:
1. **Baseline protection:** retain the exact pre-compatibility Hall Rev A commit and regression tests. Do not modify the native Hall path as an incidental part of Nu support.
2. **Interface discovery:** review the official Nu7_Multi drawing, adapter schematic/BOM, connector pinout and orientation, power input, signal reference, and intended cable arrangement. Do not infer pin assignments from product photos or capsule-level diagrams.
3. **Electrical design:** determine actual output topology, voltage range, source impedance, common-mode/reference, power requirements, and protection. Check ADS131M08 absolute/common-mode/differential limits, gain, input network, anti-alias response, and supply-noise coupling before making a PCB connection.
4. **Compact integration:** keep the adaptation on the self-contained controller or a small in-guitar interface. A Nexus-style floor/external breakout is explicitly out of scope.
5. **Firmware abstraction:** add sensor-profile metadata at the acquisition/preprocessing boundary while preserving the seven-channel simultaneous frame and independent channel-8 diagnostic path. Keep pitch tracking shared.
6. **Synthetic validation:** create Nu-like seven-channel waveform cases and compare them against the unchanged Hall benchmark baseline. Label all such results synthetic.
7. **Bench gate:** obtain real Nu Multi 7 hardware or a verified installation, measure all seven signals and power behavior, then validate pitch/latency before claiming compatibility.

Acceptance:
- Every connector conductor and supply requirement is sourced from the exact vendor drawing/revision.
- No unverified signal or power connection reaches the ADC or Nu pickup.
- Hall regression tests and native defaults remain unchanged.
- Nu profile and synthetic tests are separately identifiable.
- No external breakout enclosure is introduced.
- Compatibility is not claimed until real hardware bench evidence exists.

**Design note:** [Nu Multi 7 compatibility investigation](../hardware/design-notes/014-nu-multi-7-compatibility.md).

## Immediate execution order

1. **Documentation reconciliation:** update the top-level README and this roadmap to match the merged nine-sensor Rev A architecture, two-sensor ambient averaging, three-source differential AIN7 path, and actual PCB placement status. This stage is documentation-only.
2. **Ambient/AIN7 simulation:** add explicit ngspice coverage for the 5 kΩ nominal Thevenin network, AIN7 headroom, mux transitions, and settling. Do not change PCB placement.
3. **Physical ADC acquisition validation:** measure the Teensy 4.0/ADS131M08 clock, SPI, DRDY, CRC, DMA, frame continuity, recovery, and calibrated analog input behavior on hardware.
4. **Seven-string pitch-to-MIDI:** resolve the 64 ms synthetic analysis-window result against the <15 ms note-on target, then implement early causal onset, refinement tracking, independent bends, note lifecycle, MPE, and USB MIDI.
5. **Nu Multi compatibility:** continue separately after the native validation/pipeline work, beginning with exact interface discovery. No Nu-specific electrical connections before that investigation is complete.

The Hall baseline and its synthetic corpus remain protected throughout. Do not interpret historical PR notes below as a newer execution order.

1. **Completed:** KiCad ERC/DRC reports and ngspice outputs are published as downloadable CI artifacts; the main-branch baseline findings are recorded below.
2. **Completed (PR #20):** export the controller's KiCad XML netlist, enforce seven-string differential input mapping and distinctness, check required analog rails, and explicitly lock the current grounded channel-8 placeholder until its auxiliary schematic is reviewed.
3. **Completed (PR #24):** capture the channel-8 differential input, break-before-make source selector, current-limited calibration stimulus, TRRS jack/module-detect interface, and controller/UI connectors in KiCad. The architecture checker now enforces the selector, calibration, witness, and ADC filter connections.
4. **Completed (PR #31):** add the 54-case channel-8 parasitic/source-switch transient study, including TMUX1136 resistance/leakage/capacitance, ESD341 leakage/capacitance stress, witness input resistors, cable capacitance, and charge-injection sensitivities. These are bounded model scenarios, not measured coil/cable data or an ADC frame-discard recommendation.
5. **Completed for the current placement snapshot (PRs #32, #33, #35):** clear the J3.12 no-connect conflict, register the custom symbol library, align schematic geometry, and resolve current ERC/DRC/parity findings. The latest KiCad 9.0.9 run has zero controller/sensor ERC violations, zero non-unconnected PCB DRC violations, and zero schematic/PCB parity findings. Keep DRC report-only while the board is unrouted; 227 unconnected items remain.
6. **Completed as a first-pass calculation (PR #36):** document the +3V3_A reference load, TPS7A2033 thermal estimate, ADS131M08 full ten-word/30-byte frame throughput, 32 kSPS SPI occupancy, filter delay, and reset timing. The 32 kSPS active-SPI ADC current remains unbounded by the 4 kSPS datasheet current table and needs measurement.
7. **Completed as firmware transport (PR #38) and ADC startup (PR #39):** configure SPI0 mode 1 at 16 MHz, asynchronous DMA, D-cache-safe 30-byte/10-word transfers, and a bounded seven-frame raw queue. Startup waits for the DRDY SPI-ready edge, writes and reads back MODE/CLOCK for 32 kSPS high-resolution operation, synchronizes filters, discards four settling frames, and enables DRDY DMA capture. **Next:** validate live frame acquisition, MCLK/SPI waveforms, physical output-CRC behavior and worst-case service on the physical Teensy 4.0.
7. **PR #44 completed; owned-DMA prototype in progress:** the stock SPIClass async API has no public cancellation/abort contract, so runtime faults remain fail-closed. The isolated `OwnedSpiDmaTransport` prototype owns both DMAChannel instances and LPSPI4 TDR/RDR descriptors, uses bounded ACTIVE-bit quiescence, resets/reconfigures LPSPI4, clears interrupt/error/FIFO state, and retains buffer leases unless recovery succeeds. Host tests enforce the recovery operation order. Do not integrate it into the active acquisition driver until the Teensy build and host tests pass review, then complete target fault-injection tests for in-progress DMA, late IRQs, repeated recovery, buffer/cache safety, and ADS131M08 command-pipeline restart. Physical DRDY/DMA latency, MCLK/SPI waveforms, output CRC, and queue-overrun measurements remain bench gates.
8. Add parametric mechanical CAD after defining a parameter schema, without choosing final guitar dimensions. Include a detachable witness-coil placement envelope and enclosure control/connector keep-outs.
8. Add manufacturing exports only after electrical and mechanical release gates can be enforced.

**Already established foundations:** the pinned Teensy 4.0 PlatformIO compile target, host-tested 24-bit eight-channel frame decoder, bounded SPSC queue, three-source ambient/calibration/witness selection state machine, deterministic seven-string pitch corpus and temporal benchmark, adaptive confidence tracker study, ADS131M08 sinc³ response/group-delay calculations, and first-pass ngspice/OPA320 model workflows are in the repository. Physical MCLK/SPI/DRDY/DMA acquisition and calibrated ADC input measurements remain unvalidated. The new two-sensor ambient averaging path still needs its dedicated simulation. Real pickup recordings and end-to-end pitch-to-MIDI performance remain unvalidated.

## Related design references

- [System architecture](../README.md)
- [Rev A hardware design](../hardware/README.md)
- [KiCad project and validation status](../hardware/kicad/README.md)
- [VCM and input-network design note](../hardware/design-notes/002-vcm-and-input-network.md)


- **ngspice first-pass CI:** the Dockerized ngspice 39.0 testbench checks the AC-coupled Hall input and VCM divider/reservoir startup. The first run passed with a 0.6337 Hz high-pass corner, an 8.067 kHz low-pass corner, and 233.5 ms VCM output settling to 1%. The ideal-buffer model deliberately does not validate OPA320 stability/noise/output drive, DRV5055 noise/output impedance, or ADS131M08 switched-capacitor behavior. See [simulations/ngspice](../simulations/ngspice/README.md).


- **KiCad report handoff:** the main-based hardware workflow now runs KiCad as the host runner UID/GID, asserts that all three JSON reports are non-empty, and fails if upload finds no files. Workflow run 26 confirms both `kicad-reports` and `ngspice-results` are downloadable artifacts.
- **Historical Teensy 4.0 CAD baseline (PR #22, workflow run 92):** both schematics have zero ERC errors, but 114 controller warnings and 34 sensor-strip warnings remain. The controller PCB has 5 DRC errors from C8 overlapping U1 (two shorts, two solder-mask bridges, one courtyard overlap), 109 DRC warnings (55 silk-text-height and 54 library-footprint mismatch), 124 expected unconnected items while unrouted, and 188 schematic-parity findings, all net-name path conflicts. The new controller connector pin-map checker and all seven architecture unit tests passed. The DRC workflow remains report-only for design violations; these results do not establish fabrication readiness.


- **OPA320-family VCM model qualification:** [PR #10](https://github.com/mintymelinda/midi-pickup/pull/10) adds the TI OPAx320 Rev G PSpice model with a return-ratio sweep and VCM startup/load-step transient. TI's official non-Q1 [OPA320 product page](https://www.ti.com/product/OPA320) lists the exact SBOM437G archive; the [OPA320-Q1 page](https://www.ti.com/product/OPA320-Q1) also lists it and separately lists the Q1-specific SBOMBW3 archive. This confirms SBOM437G's catalog applicability to non-Q1 OPA320 despite its internal `OPAx320-Q1` subcircuit label. The runner pins the TI archive SHA-256 and asserts the five-terminal pin order before simulation.


- **OPA320-family VCM simulation result:** workflow run 35 passed all nine model checks. The TI catalog-listed OPAx320 Rev G model produced an estimated 87.18° phase margin at 2.924 MHz unity-loop gain; VCM startup settled to 1% in 233.38 ms; a 2 mA / 10 ms load pulse caused 29.97 mV droop and returned to within 1% in 45 µs. The downloadable artifact includes raw data, logs, model identity/hash, JSON, and SVG plots. These remain vendor-model simulation results, not measured performance or proof of exact silicon correlation.


- **OPA320 model applicability and corner qualification:** TI's official non-Q1 OPA320 product page lists the exact OPAx320 PSpice Model Rev G archive SBOM437G; the Q1 page also lists that family model and separately lists Q1-specific SBOMBW3. This is direct TI catalog evidence for non-Q1 OPA320 applicability despite the SBOM437G archive's internal OPAx320-Q1 subcircuit label. The expanded CI testbench sweeps 3.267/3.300/3.333 V at -40/25/85/125°C, retaining per-corner AC and transient evidence. TI's model guidance says temperature effects are generally not explicitly modeled in PSpice/TINA-TI macromodels, so the .temp runs are diagnostic only and do not qualify silicon temperature behavior. See [OPA320 simulation notes](../simulations/ngspice/opa320/README.md).


- **ADS131M08 input-loading model:** the next ngspice stage models the clock-dependent differential PGA input impedance from TI SBAS950B Equation 4 for gains 1/2/4: 330 kΩ at 8.192 MHz CLKIN, 660 kΩ at 4.096 MHz, and 1.32 MΩ at 2.048 MHz. It applies these loads to the Rev A 1 µF coupling / 1 MΩ bias / 1 kΩ-per-leg / 10 nF differential input network and checks the -3 dB corners in all three clock modes. The model is the time-averaged equivalent of the switched-capacitor input, not an edge-resolved sample/hold model: TI does not publish the sampling capacitance or switch timing needed to create a defensible kickback waveform. The runner retains each raw AC sweep and log plus a machine-readable summary. The first successful ngspice job (workflow run 43) passed all 12 checks: simulated high-pass corners were 0.6337/0.3965/0.2774 Hz and low-pass corners were 8.067/8.043/8.031 kHz for high-resolution/low-power/very-low-power modes, respectively. These are model results only; instantaneous charge kickback and ADC conversion behavior remain unmodeled. See [ADS131M08 input-loading simulation](../simulations/ngspice/README.md#ads131m08-input-loading-model) and [design note 002](../hardware/design-notes/002-vcm-and-input-network.md#9-ads131m08-clock-dependent-input-impedance-model).


- **Firmware acquisition foundation (PR #14):** host tests cover 24-bit sample sign extension, seven-channel ordering, malformed frame rejection, bounded FIFO behavior, wraparound, and overflow counting. The Teensy 4.0 target configures nominal 8.192 MHz MCLK1, SPI0 DMA, and the ADS131M08 register/startup sequence for 32 kSPS. The firmware enables data capture after register readback and filter settling; physical acquisition capability and timing remain unverified. See [firmware/README.md](../firmware/README.md).


- **Channel-8/UI PCB placement and follow-up (PRs #26–#35):** the controller PCB carries 106 footprints and the expanded 184 mm × 104 mm placement outline, including the TMUX1136/OPA2320 circuitry, encoder/OLED interfaces, Same Sky SJ2-35894D-SMT jack, and two ESD341 devices. PR #27 addressed the U1/C8 placement conflict; PR #28 reconciled 106 cached footprints to KiCad 9.0.9 library definitions and restored both J4 locating holes; PR #29 recorded the manufacturer-layout and unresolved enclosure-orientation boundary; PR #32 cleared the C100 silkscreen overlap and J3.12 no-connect conflict; PR #33 registered the 14 custom symbols; PR #35 aligned schematic geometry and cleared all remaining ERC warnings, including two stale no-connect markers on live J3.7/J3.10 signals. PR #34 recorded TI's non-Q1 OPA320 catalog evidence and the 12-corner supply/temperature model sweep. The latest KiCad report has zero controller/sensor ERC violations, zero non-unconnected PCB DRC violations, and zero schematic/PCB parity findings. The 227 unconnected items remain because the PCB is unrouted. The board is not fabrication-ready. See [PR #26](https://github.com/mintymelinda/midi-pickup/pull/26), [PR #27](https://github.com/mintymelinda/midi-pickup/pull/27), [PR #28](https://github.com/mintymelinda/midi-pickup/pull/28), [PR #29](https://github.com/mintymelinda/midi-pickup/pull/29), [PR #32](https://github.com/mintymelinda/midi-pickup/pull/32), [PR #33](https://github.com/mintymelinda/midi-pickup/pull/33), [PR #35](https://github.com/mintymelinda/midi-pickup/pull/35), [KiCad status](../hardware/kicad/README.md), and [channel-8 design note 005](../hardware/design-notes/005-channel-8-diagnostics.md).


- **Power and acquisition timing budget (PR #36):** the first-pass reference calculation gives a 48.039 mA +3V3_A load at the ADS131M08 datasheet's 4 kSPS current-test condition, with the 32 kSPS active-SPI ADC current explicitly left unbounded pending measurement. The full ADS131M08 frame is ten 24-bit words (30 bytes / 240 SCLKs), including the always-present output CRC word. At the ADC's 25 MHz SCLK ceiling the idealized transfer plus datasheet CS timing allowances is 9.641 µs (30.85% of the 31.25 µs sample period). The Teensy clock/DMA/DRDY path and worst-case processing remain unimplemented and unmeasured. See [design note 006](../hardware/design-notes/006-power-and-acquisition-budget.md).


- **Teensy 4.0 ADC clock output (PR #37):** implement the exact 8.192 MHz SAI1 MCLK1 plan from PLL4 (688.128 MHz / 84), compile it in the pinned PlatformIO teensy40 target, and hold the ADS131M08 in reset with CS inactive. Host tests validate the rational clock plan. Physical MCLK frequency/duty/jitter and startup behavior still require scope validation; SPI0 DMA transport is addressed by PR #38. See [design note 007](../hardware/design-notes/007-teensy4-mclk.md).


- **Teensy SPI0 DMA transport (PR #38):** add a 16 MHz mode-1 SPI0 transfer path using the Teensy SPI library's asynchronous DMA API. The DRDY ISR hook only records a pending event and is not attached until register configuration is complete; the main loop starts DMA because the library calls yield(). DMA buffers are 32-byte aligned in DMAMEM, with explicit M7 D-cache maintenance. A DMA-completion callback raises CS, rejects frames invalidated by a new DRDY, and queues raw 30-byte/10-word frames for main-loop decoding, including the trailing output CRC word. The queue has seven usable frames (218.75 µs at 32 kSPS), provisional until hardware overrun testing. PR #39 adds checked MODE/CLOCK configuration and releases the ADC only after SPI-ready, acknowledgement, and readback checks. See [design note 008](../hardware/design-notes/008-teensy4-spi-dma.md).


- **ADS131M08 register startup (PR #39):** configure MODE=0x0110 (24-bit words, input CRC disabled, timeout enabled, reset flag cleared) and CLOCK=0xFF82 (all eight channels enabled, external CLKIN, internal reference, OSR128, high-resolution mode). At 8.192 MHz MCLK1 this gives 32 kSPS. Firmware waits for the DRDY SPI-ready rising edge, sends a two-register WREG, verifies the acknowledgement, reads MODE/CLOCK back with RREG, checks the reset status flag, pulses SYNC for 1 µs, discards four settling frames, and then enables falling-edge DRDY DMA capture. Channel gain/mux/filter settings remain at documented reset defaults: gain1, differential AINxP-AINxN, no phase delay, and digital DC block disabled. Output CRC verification is implemented in software; physical confirmation remains open. See [design note 009](../hardware/design-notes/009-ads131m08-register-startup.md).
\n\n- **ADS131M08 register startup:** the firmware now writes and reads back MODE=0x0110 and CLOCK=0xFF82, verifies the WREG acknowledgement and reset status, synchronizes the digital filters, and discards four complete frames based on TI SBAS950B Table 8-3 (856 CLKIN cycles at OSR=128). This is compile-tested only; the next acquisition gate is physical output-CRC confirmation and MCLK/SPI/DRDY validation.\n\n\n- **ADS131M08 output CRC validation (PR #41):** implement the non-reflected CRC-16/CCITT algorithm (seed `0xFFFF`, polynomial `0x1021`, no final XOR) over the first nine 24-bit output words. Verify the MSB-aligned 16-bit CRC in the tenth word and require its low padding byte to be zero. Reject invalid frames before decoding and keep a separate CRC-error counter; startup fails closed on an invalid command-response frame. Synthetic vectors pass; physical confirmation remains outstanding. See [design note 010](../hardware/design-notes/010-output-crc-validation.md).\n

- **Owned Teensy SPI/DMA prototype (PR #46):** an isolated SPI0/LPSPI4 transport prototype allocates application-owned TX/RX DMAChannel objects and configures direct TDR/RDR descriptors. Completion requires both DMA channels DONE and LPSPI MBF clear. Recovery masks the RX interrupt, disables peripheral requests and DMAMUX routes, disables both channels, waits boundedly for both TCD ACTIVE bits to clear, clears DMA state, resets/reconfigures LPSPI4, rebuilds descriptors, and restores the IRQ. Buffer pointers remain leased after any failed recovery; a successful recovery increments the generation token. The existing SPIClass-backed production path is unchanged. Host tests check recovery ordering/failure gates; Teensy CI is compile-only evidence, and physical abort/recovery remains unvalidated. See [design note 012](../hardware/design-notes/012-owned-teensy-spi-dma-prototype.md).


- **Owned-DMA fault-injection preparation:** the deterministic scenario model and physical bench acceptance matrix are added in [design note 013](../hardware/design-notes/013-owned-dma-fault-injection-harness.md). Host model coverage includes independent TX/RX active-state scenarios, fail-closed stuck-channel behavior, pending/late IRQ rejection, 10,000 repeated modeled recoveries, buffer canaries, and the ADC MODE/CLOCK/SYNC/four-frame restart contract. This is not hardware validation. The next implementation gate is a separate Teensy test image with safe test-only controls for independent DMAMUX gating, stale/pending IRQ injection, and ADS131M08 command-pipeline restart over the owned transport; then run and archive the five physical scenarios. Production acquisition remains unchanged.


- **Dedicated Teensy DMA fault-test image:** `teensy40-dma-fault-test` now builds a separate image that excludes production `main.cpp`. Test-only hooks exercise the owned TX and RX eDMA channels independently with software-triggered SRAM transfers, real NVIC pending/late interrupt behavior, 10,000 repeated target DMA start/complete/abort/reinitialize cycles, 32-byte cache-line canaries, and the ADS131M08 MODE/CLOCK/SYNC/four-frame CRC-checked restart sequence over the owned LPSPI4 transport. CI compiles this image; no physical run is claimed. The channel-isolation tests do not yet emulate independent LPSPI4 TX-only/RX-only request routes. See [design note 013](../hardware/design-notes/013-owned-dma-fault-injection-harness.md).


- **LPSPI4 request-level fault injection (next dedicated-image increment):** the
  test-only transport now arms the real LPSPI4 TX and RX DMAMUX request sources
  independently. TX-only requires observable CITER progress with RX DMA and
  RDDE disabled; RX-only supplies paced CPU TDR writes and requires eight
  corresponding RX DMA beats with TX DMA and TDDE disabled. Both cases abort
  through the owned recovery path and check DER/DMAMUX/HRS/ACTIVE quiescence,
  CS high, lease release, Idle state, and generation advancement. The ADC
  RESET pin remains low during these request-path cases. This extends the
  dedicated image but is still compile evidence only: run it on the physical
  Teensy 4.0 + ADS131M08 fixture and archive serial plus logic-analyzer evidence
  before calling the DMA path bench-validated. Production SPIClass acquisition
  remains untouched. See [design note 013](../hardware/design-notes/013-owned-dma-fault-injection-harness.md).


## Current Rev A CAD and acquisition status (PR #57)

PR #57 adds the nine-sensor strip and three-source differential AIN7 topology. The controller placement study is unrouted and reports 240 unconnected items; the sensor-strip placement study is unrouted and reports 57 unconnected items plus a connector footprint-library mismatch. These are current review findings, not permission to discard or regress the accepted placement. Keep DRC/report findings visible and resolve them in the appropriate later CAD review; this documentation and analog-simulation sequence does not change the boards. The sensor strip uses nine footprints, nine bypass capacitors, two averaging resistors, and the 2×10 connector, with 10.2 mm sensor pitch. Neither board is a fabrication output.


## FPGA versus MCU architecture feasibility study (2026-11-30)

The desk study is recorded in [Design Note 017](../hardware/design-notes/017-fpga-vs-mcu-architecture-study.md). Its current conclusion is to retain the Teensy 4.0 as the baseline and defer an FPGA decision until dual-ADS131M08 acquisition and the actual seven-string pitch workload have been measured against explicit timing, alignment, latency, headroom, power, area, and complete-BOM criteria.

The key calculated constraint is that two complete ADS131M08 frames require 480 SPI bits per 31.25 µs sample period. Sequential reads at the documented 16 MHz rate occupy approximately 96.3% of the period, leaving only 1.168 µs before firmware overhead. Concurrent independent SPI transfers on the Teensy's available SPI peripherals are a viable experiment; they are not yet demonstrated. A shared-bus 25 MHz option is also only a calculated possibility, not a selected or bench-validated operating point.

A follow-on single-chip ADC screen is now recorded in Design Note 017. The ten current analog sources fit within a 16-channel device; 24 channels are unnecessary for the present architecture. The TI ADS9324 is the primary general-purpose candidate to investigate because it offers sixteen simultaneous, configurable single-ended/differential 16-bit inputs. Its 16-bit SAR performance and integrated analog front end are not yet proven suitable for the Hall/witness signals. The ADS9308V8I is 24-bit and simultaneous but divides its inputs into eight voltage-sense and eight specialized current-sense channels, so it is not a direct ten-voltage-input replacement. The ADS125P08 offers up to sixteen single-ended inputs but multiplexes them rather than sampling them simultaneously. No ADC selection, schematic/PCB change, pin reassignment, or architecture migration is authorized. The next step is the documented input-range, signal-quality, filter-delay, simultaneity, Teensy-interface, power/layout, and complete-BOM comparison.

The FPGA study is documentation-only. It does not supersede the current single-ADC Rev A CAD baseline or authorize the proposed second ADS131M08, a new FPGA, a companion MCU, connector changes, or any pin reassignment. The next hardware-dependent comparison must wait until a suitable fixture/board is orderable. Preserve the existing Hall geometry and all accepted PCB placement work.


The ADS9324 now has a first-order input-network and datasheet-bounded noise/filter model in `simulations/ngspice/ads9324/`. At the candidate 1 MSPS / 32 block-average point it produces a calculated 31.25 kSPS output cadence and 15.5 µs boxcar group delay. TI's typical 82 dB SNR at the ±2.5 V range corresponds to about 140.4 µV RMS at maximum throughput; ideal independent-white-noise averaging would reduce this to about 24.8 µV RMS, about 1.3 dB noisier than the ADS131M08's specified 21.31 µV RMS at 32 kSPS/gain 1. The ±5 V and ±6.25 V ranges are estimated at 27.9 µV and 34.9 µV RMS respectively after averaging. This is an optimistic model assumption, not a guaranteed OSR=32 noise specification. The ngspice deck covers external passive input loading; TI's available ADS9324 IBIS model is digital I/O only, not an analog converter model. The next gate is converter-specific synthetic pitch/temporal testing and OSR-dependent noise validation; no CAD changes are authorized.


## ADS9324 seven-string signal-corpus comparison

**Status:** historical first-pass floating-point comparison; superseded for conversion quantization, block averaging, and noise assumptions by the ADS9324 quantization and block-average refinement section below.

The candidate-specific paired signal-path model is implemented and its CI run passed. It evaluates the same deterministic seven-string pitch fixtures and causal temporal sequences through both ADC paths; see [Design Note 017, section 11C](../hardware/design-notes/017-fpga-vs-mcu-architecture-study.md).

The synthetic result is effectively tied for YIN pitch accuracy: median of fixture median absolute errors is 1.480 cents for ADS131M08 and 1.468 cents for ADS9324; worst fixture p95 is 6.621 and 6.623 cents respectively, with zero octave-error frames in either 48-frame set. ADS9324's modeled onset and release decisions are about 0.032 ms earlier, explained by its 15.5 µs boxcar delay versus the ADS131M08 model's 46.5088 µs sinc³ delay. The common 8 ms hop and confirmation logic dominate, so this is not a meaningful system-latency advantage. Missed/false activity rates are unchanged, including the transition fixture's 19.70% false-active rate.

The comparison does not select ADS9324. Its OSR32 noise estimate remains an optimistic independent-white-noise calculation; the internal analog LPF is first-order approximated, and actual Hall signal levels, converter noise, input loading in the waveform path, serial interface, Teensy transport, and physical transient behavior remain unvalidated. Keep the ADS131M08 Rev A baseline and all accepted PCB placements unchanged. Next gates are actual sensor-level electrical compatibility, noise characterization, and exact ADS9324/Teensy interface feasibility before any CAD decision.


## ADS9324 quantization and block-average refinement

The first floating-point ADS9324 signal-corpus model has been superseded by a more explicit SAR/averaging model in [Design Note 017, section 11D](../hardware/design-notes/017-fpga-vs-mcu-architecture-study.md). The new runner models each 1 MSPS conversion as a signed 16-bit SAR code, applies integer non-overlapping OSR32 accumulation, and compares both the ADS9324 16-bit and 24-bit output data-length modes against the ADS131M08's explicit signed 24-bit output quantization. The 24-bit output interpretation preserves five fractional SAR-code bits for OSR32 in the model; its exact fractional word alignment remains an assumption to confirm against EVM captures or TI. The 16-bit output path selects the high 16 bits of the averaged fixed-point result, discarding fractional average bits.

The noise model now fits both TI-published typical SNR points in the ±5 V range: 87.5 dB without averaging and 96.7 dB at OSR32 (31.25 kSPS). It combines independent per-conversion Gaussian noise with a block-correlated residual, because the datasheet's 9.2 dB SNR improvement is smaller than the 15.05 dB ideal white-noise square-root-of-32 gain. Since Table 7-8 does not specify DOUT_LENGTH, both 16-bit and 24-bit interpretations are modeled as separate scenarios. This is a compact fitted decomposition, not a claim about TI's internal noise mechanisms, a guaranteed noise specification, or a physical measurement. The ADS9324 timing comparison includes the 15.5 µs boxcar group delay and the datasheet's typical 6.2 µs low-bandwidth analog-filter phase delay.

CI now exercises 50 pitch fixture/candidate and 25 temporal fixture/candidate runs, crossing both output widths with both SNR-table output-width assumptions, with dedicated tests for signed quantization, saturation, output scaling, fractional average retention/loss, signed high-word extraction, and noise-budget consistency. A deterministic 128,000-sample 1 kHz simulation through the integer SAR/OSR32 model reproduces the two TI SNR points within 0.3 dB; this checks the fitted model implementation, not physical silicon. These are synthetic results only. The accepted ADS131M08 Rev A hardware baseline, nine-sensor geometry, and PCB placements remain unchanged; no ADC selection or CAD/firmware migration is authorized by this refinement.


The passing refined comparison artifact reports 50 pitch and 25 temporal fixture/candidate rows across ADS131M08 and four ADS9324 output-width/noise-table-width combinations. YIN median-of-fixture-median error is 1.482 cents for ADS131M08 and 1.480 cents across ADS9324; worst fixture p95 is 6.621 and 6.624 cents respectively, with zero octave errors in all 48-frame candidate sets. ADS9324 harmonic-summation median errors range from 11.50532 to 11.50544 cents versus 17.748 for ADS131M08, but the worst fixture p95 is 26.749 versus 20.085. There is no consistent candidate advantage.

Causal activity metrics are identical across all four ADS9324 scenarios and ADS131M08: open low B missed/false frames 1.33%/6.25%; low B-to-E2 transition false-active rate 19.70%; chord missed/false frames 1.87%/7.86%; adjacent-channel crosstalk missed/false frames 1.87%/7.50%; noise-only false-active rate 0%. ADS9324 onset/release decisions are about 0.025 ms earlier after including its modeled 21.7 µs analog-plus-boxcar delay; this is not a material latency gain compared with the shared 8 ms analysis hop.

The ADS9324 noise fit brackets both interpretations of the datasheet's 87.5 dB OSR1 and 96.7 dB OSR32 SNR values at ±5 V because Table 7-8 does not state DOUT_LENGTH. If the table used 16-bit output, modeled noise is about 51.7 µV RMS (16-bit) and 28.2 µV RMS (24-bit); if it used 24-bit output, modeled noise is about 67.5 µV RMS (16-bit) and 51.7 µV RMS (24-bit). These are fitted model scenarios, not physical measurements.


## Pickup-side ADC architecture review — 2026-12-01

The architecture study has been revised around the user's mechanical and electrical constraints: **one two-sided sensor/acquisition PCB**, with Hall sensors on the top and low-profile acquisition electronics evaluated on the underside. The TRRS witness jack, ESD, source selection, and calibration driver remain on the controller. See [Design Note 018](../hardware/design-notes/018-pickup-side-adc-architecture.md).

**Protected geometry:** retain the 95.55 × 20 mm sensor PCB, nine Hall sensors, exact 10.2 mm pitch, mounting holes, and existing top-side sensor placements. Backside component placement is a study only; clearances, Hall-field coupling, current-loop coupling, thermal behavior, and solder access must be checked. No second pickup-side board is currently proposed.

**ADC direction:** investigate one 16-channel simultaneous-sampling ADC to reduce SPI pressure. The ADS131M08 is an eight-channel part, not a 16-channel variant. TI's ADS9308V8I is a promising 16-channel, 24-bit, 125 kSPS candidate, but has eight voltage-sense plus eight current-sense inputs and is currently marked PREVIEW. Compare its channel suitability, noise/effective resolution, input range, digital filtering, SPI lane/frame format, package, power, and orderability against the 16-bit ADS9324 and existing ADS131M08 baseline. Sixteen 24-bit channels at 32 kSPS represent 12.288 Mbit/s raw payload before status/CRC/framing—the same raw sample payload as two eight-channel 24-bit ADCs. The single-device advantage is reduced duplicated frame overhead and the option of multi-lane output, not fewer sample bits.

**Witness path:** the TRRS jack stays on the controller. The design must either return a conditioned differential analog witness pair to the pickup-side ADC or retain a separate controller-side witness conversion path. Do not move the jack to the pickup assembly or silently drop witness functionality.

**Digital connection:** evaluate a compact keyed board-to-board connector first; 8P8C/RJ45 is a candidate cable interface only after all four pairs, signal direction, differential transceivers (if used), power, returns, ESD, and termination are specified. RJ45 does not itself make SPI differential or noise-immune.

**No CAD change is included.** The next gate is underside placement feasibility, ADC comparison and TI availability confirmation, witness-path definition, and complete connector/power/SI budget. Preserve the existing controller and sensor PCB placements until the new schematic and physical validation are ready.

