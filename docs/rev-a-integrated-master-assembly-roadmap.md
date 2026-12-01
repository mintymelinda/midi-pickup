> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Rev A Integrated Master Assembly Roadmap

**Status:** Active architecture and implementation roadmap; this document does not authorize a new PCB layout.  
**Revision:** 2026-12-01  
**Scope:** Nine-sensor native Hall pickup, pickup-side analog acquisition, Teensy controller/UI, Nu Multi 7 alternate-input support, witness-coil input, and one populated breakaway master assembly.

This roadmap replaces the earlier assumption that the controller and pickup should be designed and manufactured as unrelated PCB projects. The required deliverable is **one integrated master assembly** containing two functional board regions:

1. **Pickup/sensor board:** nine identical Hall-sensor assemblies, their local analog circuitry, and the ADC/acquisition interface.
2. **Main/controller board:** Teensy, pickup-board connection, user controls/display connections, witness-coil interface, and Nu Multi 7 input and source-selection support.

The two regions are designed, fabricated, and populated together as one master assembly, then separated at the defined breakaway features during assembly. After separation, the two boards remain electrically connected through a deliberate connector or short interconnect. The release design has **one authoritative KiCad PCB file and one integrated schematic project**. Both functional regions must be fully placed, routed, checked, and populated. A footprint arrangement or unrouted placement study is not a completion state.

This is a documentation increment. It does not authorize copying, extending, or cosmetically repairing the rejected generated footprint packing from PR #73. The open ADC study in PR #72 is research input only, not an approved mechanical layout or a dependency of this roadmap.

---

## 1. Product outcome and non-negotiable requirements

### 1.1 Pickup/sensor board

- Exactly **nine identical Hall-sensor assemblies**: seven string sensors plus two outer reference/ambient sensors.
- Sensor centre-to-centre pitch is **10.2 mm**. The nine-device row therefore spans **81.6 mm** from the first sensor centre to the ninth.
- Every position uses the same sensor part/package, orientation convention, local power decoupling, and analog-support topology. The outer sensors remain independent channels; do not passively average them or make their analog circuits a different design.
- Every Hall output has its required analog support close to its sensor. The final network must be calculated for the selected sensor and ADC rather than copied blindly from the current placement study. The repeated channel cell must include the needed local decoupling, bias/coupling or level-conditioning, filtering, protection where required, and accessible test/probe points.
- The nine channels remain independently observable through conversion: seven string channels and two outer reference channels. No pre-ADC summing.
- ADC conversion is on the pickup/sensor board. The board sends sampled data and required control/status signals to the main board over the selected high-speed digital interface. Do not carry nine unconditioned analog Hall signals to the Teensy board.
- The preferred architecture target is one **16-channel simultaneous-sampling ADC**. The exact converter, input mapping, data format, lane count, sample rate, filter delay, power, and lifecycle status must pass the gates in Section 4. The ADS9308V8I is a candidate under study, not a selected or fabrication-approved part while its PREVIEW status and interface feasibility remain unresolved.

### 1.2 Main/controller board

The controller region must reserve and implement all of the following in the same integrated design:

- PJRC Teensy 4.0 module and its complete socket/header arrangement, USB/programming access, and mechanical keepouts.
- A defined connection to the pickup/sensor board, including high-speed ADC data, clock/control, power, returns, and any analog paths required by the witness or Nu input architecture.
- Two separate encoder headers. Each supports quadrature A/B, common/reference, and its pushbutton contact(s), with pull-ups/filtering or other conditioning where the selected encoder requires it.
- A dedicated OLED header. The bus, supply voltage, pin order, and connector orientation must be explicit; I²C is the current candidate, subject to the Teensy pin budget.
- TRRS witness-coil jack and all required ESD, bias, gain/conditioning, filtering, source-selection, and test components. The jack remains on the controller board.
- A controller-side 19-contact Nu/Nexus-compatible input connector, its protection, analog input conditioning, dedicated Nu supply support, and the components/control required to select Nu input versus the native Hall pickup.
- A deliberate shield/chassis/ground strategy for the TRRS and 19-contact interfaces. Connector shells and cable shields must not be left as accidental current-return paths.

### 1.3 Master assembly and release format

- One KiCad PCB file is the manufacturing source of truth. It contains both functional board regions and their common master-assembly/breakaway geometry.
- One integrated KiCad schematic project/root describes both regions and every electrical path between them. Hierarchical functional sheets are acceptable; two independently maintained board schematics are not.
- One netlist, one reference-designator namespace, one BOM, and one assembly definition cover the complete master.
- Both regions are fully routed before release. There must be no unexplained unconnected nets, airwires, hidden routing gaps, or components represented only as layout placeholders.
- All required components are populated on the master assembly. Any genuinely optional production variant must be explicitly approved, documented, and represented in the BOM/assembly data; it must not be used to disguise missing circuitry.
- Mechanical breakaway tabs are not electrical connections. After depanelization, the sensor and controller boards must still connect through the designed connector/cable interface.

---

## 2. Mechanical definition: fit the pickup before drawing the board

The current 95.55 × 20 mm sensor-strip outline is a legacy study dimension, **not an accepted target envelope**. The depth/height of the pickup board must be reduced to the minimum practical dimension that fits the actual sensor packages, local analog circuitry, mounting features, connector/strain relief, and assembly clearances.

There is no universal seven-string pickup cavity dimension that can safely be assumed for every instrument. Before freezing the outline, define a representative target seven-string mounting and cavity envelope from a real instrument, verified drawing, or physical gauge. The plan must capture both the pickup mounting footprint and the cavity below it; a mounting-ring outline alone does not prove that the assembled PCB, components, connector, and cable fit.

### Mechanical work

1. Create a parameterized mechanical datum drawing for the target seven-string pickup: string centre-lines, string spacing, pickup mounting points, mounting-ring/guard boundary, cavity boundary and depth, adjustment range, cable exit, and nearby hardware.
2. Preserve the exact 10.2 mm sensor pitch and the 81.6 mm nine-sensor centre span. Confirm how the seven string sensors align to the actual string centre-lines and where the two outer reference sensors sit relative to the string array.
3. Establish the maximum permitted pickup-board depth perpendicular to the sensor row. Minimize the outline within that envelope; do not retain a 20 mm depth merely because the old board used it.
4. Model the complete sensor stack: Hall package orientation/sensing axis, magnet and pole-piece geometry, sensor-to-string distance, board thickness, component heights on both faces, solder access, mounting hardware, adjustment range, string excursion, and cable bend radius.
5. Define the board's mounting features and datums from the target instrument. The PCB must not be the unsupported structural member for magnets or pole pieces.
6. Check every component and solder joint against the pickup cavity and any metal mounting hardware. Include the connector mating body and tool access, not just the footprint courtyard.
7. Produce a full 3D assembly view and dimensioned mechanical drawing for review before schematic-driven placement is frozen.

### Mechanical exit criteria

- A dimensioned target mounting/cavity envelope is approved and its source is recorded.
- The sensor board fits that envelope with clearance for the complete populated assembly, adjustment, string motion, hardware, cable, and service access.
- Nine sensor centres remain on 10.2 mm pitch and the string assignments are unambiguous.
- The final board depth is demonstrably smaller than the legacy 20 mm study where the real package/analog/mechanical constraints permit. Any remaining depth is explained by actual components or mechanical requirements, not arbitrary margins.
- Hall die orientation, magnet/polepiece arrangement, and sensor-to-string stack-up are dimensioned. Magnetic operating point and adjacent-string coupling remain separate electrical/physical validation items; a 3D fit alone does not prove magnetic performance.

---

## 3. Functional architecture and physical partition

### 3.1 Pickup/sensor board zones

The pickup region is a compact, repeated nine-channel analog/acquisition design.

**Sensor row:** place all nine identical Hall packages on the mechanically controlled 10.2 mm centres. Make sensor identity, channel number, string/reference role, package pin orientation, and magnetic sensing axis unmistakable in silkscreen and assembly drawings.

**Local analog cells:** place the supporting components for each Hall channel immediately beside the associated sensor output and supply pins. Keep the nine cells electrically equivalent and physically consistent. Match values, package types, trace geometry, and reference returns across channels where the circuit requires matching. Use short sensor-output paths and a quiet local analog return. Keep ADC clocks, high-speed data, switching nodes, and high-current loops away from Hall outputs and sensing elements.

**ADC/acquisition zone:** place the chosen converter and its reference, clock, supply decoupling, input components, and digital interface as one coherent functional block. Keep input networks short and matched. Do not put a switching regulator, inductor, or fast-current loop underneath a Hall die or pole-piece region without a documented coupling analysis and evidence.

**Power zone:** size the sensor and ADC rails from the full nine-sensor worst-case current plus ADC/reference/interface loads. Define filtering, sequencing, startup, fault behavior, thermal dissipation, and returns. Avoid routing sensor supply current through ADC reference or sensitive input returns.

### 3.2 Provisional ADC channel intent

The preferred single-16-channel direction should be evaluated against this functional use, not selected by channel count alone:

| Channel group | Intended function |
|---|---|
| 0–6 | Seven independent string Hall channels |
| 7–8 | Left and right outer Hall reference channels, independently sampled |
| 9 | Witness-coil channel, if its conditioned analog path is returned to the pickup-side ADC |
| 10–15 | Spare/diagnostic capacity; retain until a justified use is approved |

This is a planning allocation, not a pin-level ADC net assignment. The selected converter may divide its inputs into different electrical classes (for example, current-sense and voltage-sense inputs). Prove that each Hall, reference, and witness signal fits the actual input class, common-mode range, full-scale range, bandwidth, noise, and protection limits. The seven Nu channels are an alternate source for the seven string paths; they should not be counted as seven additional continuously sampled channels unless the chosen architecture explicitly supports that use.

### 3.3 Main/controller board zones

Organize the controller by signal flow and physical constraints, not by automatic footprint packing:

1. **Teensy zone:** module headers, USB/programming access, reset/service access, and GPIO escape routes.
2. **Pickup interconnect zone:** mating connector and any required analog/digital/power protection. Place it to give a short, unambiguous path to the Teensy and to the pickup-board connection after separation.
3. **Witness zone:** TRRS jack, ESD devices, input protection, bias/common-mode, gain/filter components, and witness test points. Keep this analog path away from Nu boost switching nodes, display/encoder edges, and ADC digital clocks.
4. **Nu input/power zone:** 19-contact connector, analog audio input conditioning, dedicated Nu power generation/filtering/current limiting, source-selection circuitry or control, and cable-shield termination.
5. **UI zone:** two encoder headers and OLED header, with labeled pin order, mechanical access, and no conflict with Teensy USB, pickup connectors, or enclosure walls.

The final placement review must show complete signal and return paths, connector access, mounting points, and the populated 3D envelope. A DRC-clean shelf-packed component list is not a placement review.

---

## 4. Architecture decisions that must close before detailed CAD

These are real design gates. The plan must not hide them by choosing footprints first.

### 4.1 ADC selection and acquisition contract

Compare the single 16-channel candidate(s) against the existing ADS131M08 baseline and other credible options using:

- Simultaneous-sampling behavior for the seven string channels and two outer references.
- Correct electrical input type for all nine Hall signals and the witness signal.
- Input range, common-mode, PGA/input impedance, noise and effective resolution over the required signal bandwidth.
- Sample cadence target (32 kSPS/channel remains the initial project reference unless a measured/quantified alternative is approved).
- Digital filter response, group delay, settling, and end-to-end event latency.
- Exact output word/frame format, status/CRC overhead, number of data lanes, clocking, control timing, and maximum clock.
- Teensy 4.0 pin-mux/peripheral/DMA feasibility for the actual lane count. Do not equate a multi-lane ADC output with ordinary single-MISO SPI support.
- Power, package height/footprint, thermal behavior, reference requirements, lifecycle/orderability, and complete BOM risk.

**Exit:** one exact orderable part/package and operating mode are approved; a complete ADC timing/frame/pin budget is checked against the Teensy; host/firmware acquisition tests model the actual frame and cadence. If the PREVIEW ADS9308V8I cannot be confirmed as orderable and suitable, select a validated alternative rather than building the PCB around an unavailable part.

### 4.2 Witness-coil path

Keep the TRRS jack and its supporting analog circuitry on the main board. The witness signal must still reach a defined acquisition channel and be time-aligned with the string samples.

Evaluate and document the preferred path: condition the witness signal on the main board, then carry a protected differential analog pair across the master interconnect to an appropriate pickup-side ADC input. Verify signal range, common-mode, grounding, noise pickup, return path, filtering, and settling. A separate controller-side conversion path is a fallback only if its sample alignment and firmware contract are explicitly designed and tested.

**Exit:** a complete schematic path exists from every TRRS contact through ESD and analog conditioning to a specific sampled channel (or documented separate converter); no witness feature is left as a jack plus placeholder footprints.

### 4.3 Nu Multi 7 input and source selection

The controller includes the 19-contact Nu/Nexus-compatible connector and the complete alternate-input support. The existing design notes identify the 19-contact connector as the Nexus-GK cable interface, not as a proven direct connector on every Nu Multi 7 assembly. Before selecting a footprint or applying power, verify the exact mating plug, gender, keying, pin-view orientation, installed adapter revision, and cable continuity.

The published Nexus-GK reference assignment is a starting point only:

- Pins 1–7 are candidate audio inputs for the seven strings.
- Pins 8–9 remain reserved until the exact installed assembly/harness mapping is verified.
- Pins 10–15 remain reserved for control/switch functions.
- Pins 16–17 are the documented 12–18 V supply conductors; a nominal 12 V supply is only a candidate pending load and cable verification.
- Pins 18–19 are the documented main return.
- The shell/shield connection needs an intentional chassis/ground plan.

Do not interpret this table as permission to connect power or infer the user's direct Nu pickup pinout. No Nu power is enabled until the cable and pickup wiring have been continuity-checked against the exact installation and a current-limited test is complete.

The architecture must provide seven matched source-selection paths so the system can select **all seven Nu channels or all seven native Hall string channels** as one input profile. Do not silently mix sources string-by-string. Selection must have a safe reset/default state, prevent both sources from being tied together, avoid back-powering either pickup, and define whether switching is only allowed while acquisition is stopped or is safe during operation.

The preferred topology to evaluate is to route protected/conditioned Nu audio from the controller to the pickup-side acquisition board and select Nu versus local Hall at the seven ADC string inputs. This makes the native Hall conversion and Nu conversion share one ADC/acquisition contract. It is conditional on the interconnect pin budget, analog signal integrity, ADC input topology, and ground/return design. If that cannot be made robust, compare a separately converted Nu path and document the extra converter/synchronization/firmware costs. The final design must implement one complete, testable path—not only reserve a 19-pin footprint.

Nu power must use a dedicated, filtered, current-limited domain that cannot contaminate or collapse the Hall/ADC analog rails. Its supply range and current budget must be grounded in the exact installed assembly, not capsule-family figures alone. Switching converter placement and return currents must be isolated from Hall input, witness, ADC reference, and VCM-sensitive zones.

**Exit:** exact connector/cable mapping and supply limits are verified; seven-channel source selection and safe power behavior are captured in the schematic; protection and signal conditioning are calculated; the pickup interconnect carries the required Nu signals/returns without compromising the ADC digital link.

### 4.4 Sensor-to-controller interconnect

The interconnect remains a real electrical subsystem. Produce a pin-level table with direction, voltage level, edge rate/data rate, return assignment, power, connector contact, and test point for every signal. Include, as applicable:

- ADC clock(s), data lane(s), frame/clocking controls, DRDY/interrupt, chip select, reset/sync, and fault/status lines.
- Digital control for source selection and any required mode/status indication.
- Conditioned Nu analog channels travelling to the pickup-side ADC if the selected mux topology requires them.
- Conditioned witness analog pair from the controller to the pickup-side ADC if that is the approved witness topology.
- Sensor/ADC power rails, grounds/returns, shield/chassis connections, and spare contacts with stated future purpose.

Choose a compact keyed connector/cable only after the full pin budget and signal-integrity review. Define mating orientation, latch/retention, insertion direction, strain relief, cable length, impedance/termination where applicable, ESD protection, and post-separation access. Do not default to RJ45/8P8C or label single-ended SPI as differential.

**Exit:** connector pinout, cable/connector MPNs, pin mapping, power budget, return strategy, and digital/analog coexistence review are complete. The link is tested at the target data rate with margin and fault reporting.

### 4.5 Teensy and UI resource budget

Create one authoritative Teensy pin map for ADC capture, data/clock lanes, DRDY, reset/sync, source select, Nu enable/fault, two encoders and their pushbuttons, OLED bus, service/debug, and any remaining GPIO. Check every pin against the Teensy 4.0's actual mux/peripheral capability. Preserve USB access and do not silently reuse an assigned SPI, MCLK, DRDY, or reset pin.

**Exit:** no duplicate pin assignments; every external header has a documented keyed pin order, voltage, ground, signal direction, and firmware owner.

---

## 5. Implementation sequence

Work proceeds in this order. Each stage produces reviewable evidence and has a stop/go gate; later geometry is not used to conceal unresolved electrical or mechanical decisions.

### Stage 0 — Requirements and baseline reconciliation

- Record the nine-sensor topology, 10.2 mm pitch, 81.6 mm centre span, seven-string mapping, two independent outer references, and native Hall baseline.
- Record the main-board user-interface, witness, Nu connector, and source-selection requirements in one interface-control document.
- Mark existing separate controller/sensor-strip PCB files and the PR #72 ADC arrangement as historical/reference studies until their circuits are reconciled with this integrated requirement.
- Keep the rejected PR #73 auto-packed breakaway layout out of the new design baseline.
- Define the source-of-truth KiCad project, naming/reference scheme, net naming, mechanical coordinate system, and test/evidence directories.

**Deliverables:** system block diagram, initial requirements matrix, interface-control document, baseline/rollback note.  
**Gate:** all required functions and their physical/electrical boundaries are represented; no conflict remains between nine Hall inputs, witness, Nu, and the high-speed ADC link.

**Initial implementation evidence (2026-12-01):** [Rev A Master Assembly — System and Interface Control](rev-a-master-interface-control.md) captures the initial signal boundaries, nine-channel role map, external interfaces, Nu connector caveats, and interconnect groups. [The mechanical reference package](../hardware/mechanical/README.md) adds source-backed seven-string pickup envelopes and an executable nine-sensor reference model. This closes the first documentation/modeling deliverables only. The target guitar cavity, mount details, ADC selection, witness/Nu routing and connector pinout remain open; no board outline or schematic is frozen.

### Stage 1 — Pickup envelope and sensor mechanical design

- Measure or obtain the target seven-string pickup mounting/cavity envelope and create a dimensioned datum model.
- Generate the smallest viable sensor board around the fixed nine-sensor row and the complete local circuit/connector stack.
- Resolve mounting points, magnet/pole-piece stack, height adjustment, package orientation, sensor-to-string gap, string excursion, and cable exit.
- Place components in a 3D mechanical assembly and check cavity, hardware, solder, and tool clearances.

**Deliverables:** parametric mechanical CAD, sensor-board outline/datum drawing, 3D fit review, mechanical risk list.  
**Gate:** pickup board geometry is approved against the target mounting and cavity envelope; the old 20 mm board depth is not carried forward without justification.

### Stage 2 — Analog, ADC, witness, Nu, and power architecture

- Complete the nine repeated Hall analog cells, including component values, bias/headroom, bandwidth, noise, decoupling, protection, matching, and test access.
- Select the exact 16-channel ADC or formally document the best validated alternative. Prove input suitability for Hall, outer references, and witness.
- Finalize sample rate, ADC filter, group delay, frame/CRC, lane mode, clocking, and Teensy capture strategy.
- Close the witness path from TRRS to a defined conversion channel and timestamp domain.
- Close Nu connector, signal reference, source-selection, protection, supply, current-limit, and power sequencing.
- Complete power-tree, analog/digital return, thermal, and interconnect pin-budget analyses.

**Deliverables:** reviewed block/signal-flow diagrams, calculations, ngspice models where applicable, ADC timing/frame model, interface pinout, power budget, exact MPN/package list.  
**Gate:** every analog and digital signal has a complete path, bounded operating range, defined return, and selected component; no architecture-critical placeholder remains.

### Stage 3 — One integrated schematic

Create one system schematic project/root with functional sheets for:

- Nine repeated Hall sensor/analog channels.
- ADC, reference, clock, power, and high-speed output.
- Pickup-to-controller connector and its analog/digital/power assignments.
- Teensy 4.0 module interface and pin map.
- Two encoder/button headers and OLED header.
- TRRS witness jack, ESD, and analog support.
- Nu 19-contact input, audio conditioning, power, protection, and seven-channel source selection.
- Shared power entry, regulators, monitoring, programming, test points, and grounds/shield.

Use one global reference namespace and one netlist. Every connector pin must be assigned, explicitly marked NC/reserved, or connected to a documented shield/power function. Generate the schematic BOM and netlist from the same project that will own the master PCB.

**Deliverables:** integrated schematic project, exported netlist, BOM, ERC report, pin/net tables, analog simulation reports.  
**Gate:** ERC is reviewed; all functional blocks and connector pins are wired; netlist invariants verify nine identical Hall channel circuits and the approved channel/source mapping; no board-only or schematic-only components remain.

### Stage 4 — Functional placement review

Place the complete master design by signal flow and physical constraints:

- Keep each Hall sensor and its analog support physically close.
- Keep the nine sensor cells matched and consistent.
- Place ADC input/reference/clock/power parts as a coherent acquisition block, outside Hall die/pole-piece keepouts.
- Keep high-speed clocks/data and power switching away from Hall and witness analog paths.
- Place the Teensy and all headers for actual cable and enclosure access.
- Place the TRRS and 19-contact connectors for mating access, retention, and cable bend radius.
- Place Nu power switching and current loops away from analog input/reference zones.
- Place source-selection parts where the selected electrical topology requires them; minimize analog path length and keep seven channels consistent.
- Reserve breakaway edges, tab/tool access, mounting holes, screw heads, board-to-board connector mating, and depanelization clearance before routing.

Review a functional block placement drawing, copper-free board render, 3D populated assembly, connector access views, and key current/return paths. Every component must have an electrical reason and a physical reason for its location. Automatic shelf packing or footprint-count/DRC-only placement is not acceptable.

**Deliverables:** reviewed placement revision, 2D/3D views, keepout/clearance report, written placement rationale, updated schematic/PCB parity report.  
**Gate:** the placement is approved as an engineering layout before routing begins.

### Stage 5 — Complete routing of the master PCB

- Route all nine analog sensor channels with matched topology and controlled return paths.
- Route ADC inputs, reference, clock, power, decoupling, and high-speed output according to device layout guidance.
- Route Nu analog channels and source selection without degrading Hall input noise or ADC headroom.
- Route witness analog path and its return, keeping it isolated from Nu switching and digital edge activity.
- Route Teensy, encoder, OLED, TRRS, 19-contact connector, source control, power/fault signals, and the sensor-board interconnect.
- Review high-speed timing, lane skew, impedance/termination where applicable, return continuity, crosstalk, ESD paths, and connector pin assignments.
- Add test points and probe access required for bring-up and fault diagnosis.
- Re-run netlist comparison after layout changes; do not waive an unconnected pad because the intended path “looks obvious.”

**Deliverables:** fully routed one-file master PCB, schematic/PCB netlist parity, unrouted-net report, ERC/DRC reports, signal-integrity and power-integrity evidence appropriate to the selected interface.  
**Gate:** all intended nets are routed; zero unexplained unconnected items; no unresolved electrical-rule, clearance, solder-mask, courtyard, thermal, or manufacturing violations.

### Stage 6 — Master-assembly breakaway and depanelization design

Only after both functional regions have approved placement and complete routing:

- Define the physical seam between the sensor and controller regions.
- Add mechanical breakaway tabs, mouse-bites, V-score, or a reviewed combination based on board thickness, component proximity, connector geometry, and the selected fabricator's process.
- Keep all components, pads, vias, copper pours, and sensitive traces clear of the cutter/break line and depanelization tool.
- Do not run electrical nets through sacrificial tabs. The tabs are mechanical only.
- Provide the mating connector or short harness that remains usable after the two regions are separated.
- Make the master assembly manufacturable and panel-processible while preserving the final individual board profiles.
- Define whether the boards are populated while still connected and the exact separation/inspection sequence. Provide support points so depanelization does not flex the sensor row or crack nearby ceramic/passive components.
- Encode actual profile and internal breakaway geometry on the correct manufacturing layer(s), with a fabricator-approved CAM interpretation. Do not hide internal cutter paths on Dwgs.User and assume the board house will infer that they are milling instructions.

**Deliverables:** one master PCB file, one integrated schematic project, final manufacturing profile definition, fabrication notes, breakaway drawing, depanelization procedure, connector/harness drawing, and CAM review evidence.  
**Gate:** the fabricator confirms the master outline, routing/V-score/mouse-bite method, minimum web, clearances, and assembly sequence. Both separated boards remain mechanically sound and electrically connectable.

### Stage 7 — Manufacturing package and populated assembly validation

Generate all release outputs from the same approved master commit:

- Gerber/ODB++ or fabricator-approved copper, mask, silkscreen, paste, and profile layers.
- Drill files and plated/non-plated hole table.
- Complete BOM with manufacturer part numbers, approved alternates, package/footprint, quantity, and sourcing status.
- Pick-and-place data for all components on both regions.
- Assembly drawings identifying sensor orientation, channel order, connector pin 1, polarized parts, test points, and populated breakaway regions.
- Stack-up, copper weight, finish, thickness, impedance requirements where applicable, and controlled fabrication notes.
- Programming/configuration and bring-up instructions.
- Final ERC/DRC, netlist-parity, BOM consistency, 3D clearance, and manufacturing-rule reports.

After fabrication, validate the complete populated master before separation, then inspect both separated boards and reconnect them using the designed interconnect. Bench validation must cover:

- Nine Hall channels and all local analog cells: DC operating point, headroom, noise, channel matching, clipping, and response.
- ADC timing/frame integrity at target cadence: clock, DRDY, all data lanes, CRC/status, missed/duplicated frames, reset/sync, DMA and fault recovery under UI/USB/DSP load.
- Digital-link operation with the final connector/cable and realistic cable length.
- Witness-coil signal, ESD behavior, noise, gain/filter response, and alignment with string samples.
- Nu power-up/down, current limit, protection, source selection, output range, and no back-powering; first power tests must use verified wiring and current limiting.
- Encoder direction/buttons, OLED communication, reset/startup defaults, USB access, and enclosure fit.
- Mechanical fit in the target pickup mounting/cavity and safe clearance from strings, magnets, hardware, and cable.

**Deliverables:** approved fabrication package, populated master assembly, separated-board inspection records, bring-up logs, measured signal/acquisition reports, and release decision.  
**Gate:** both boards pass electrical and mechanical validation after separation and reconnect. Only then is the design a released hardware assembly.

---

## 6. Project-wide acceptance checklist

The integrated master assembly is complete only when every item below is true.

### Pickup and analog

- [ ] Nine identical Hall sensors and nine equivalent local support circuits.
- [ ] Exact 10.2 mm centre-to-centre sensor pitch; 81.6 mm first-to-ninth centre span.
- [ ] Seven independent string signals and two independent outer reference signals; no pre-ADC averaging.
- [ ] Pickup board fits the measured seven-string mounting/cavity envelope and has minimized depth.
- [ ] Hall bias, signal headroom, noise, filter response, channel matching, magnetic operating range, and crosstalk have documented evidence.
- [ ] One selected ADC/acquisition topology meets channel, simultaneous-sampling, cadence, delay, data-lane, Teensy, power, and sourcing requirements.
- [ ] Witness coil has a complete and time-aligned path into acquisition.

### Main/controller and alternate pickup

- [ ] Teensy 4.0 socket/header, USB access, and pin allocation are complete.
- [ ] Two encoder/button headers and OLED header are populated, labeled, and tested.
- [ ] TRRS witness jack, ESD, and all witness supporting circuitry are populated and tested.
- [ ] 19-contact Nu/Nexus-compatible jack and all required input, protection, power, and source-selection support are populated.
- [ ] Exact Nu cable/adapter pinout and supply limits are verified before power is applied.
- [ ] Seven-channel Hall-versus-Nu selection is coordinated, safe, and tested; no accidental mixed-source mode or back-powering.
- [ ] All connector pinouts, grounds, shields, and cable directions are documented.

### CAD, manufacturing, and assembly

- [ ] One authoritative integrated schematic project and one authoritative master PCB file.
- [ ] One global reference namespace, one netlist, one BOM, and one assembly definition.
- [ ] Both functional board regions are fully placed and fully routed.
- [ ] No unexplained unconnected pads/nets or airwires.
- [ ] ERC and DRC findings are resolved or individually dispositioned with evidence; no hidden/ignored violations.
- [ ] The two board regions are held by a fabricator-approved breakaway process, with no electrical nets through sacrificial tabs.
- [ ] Board-to-board connector/harness remains functional after physical separation.
- [ ] All required components are included in BOM and pick-and-place; the delivered master is fully populated.
- [ ] Fabrication and assembly outputs derive from the exact reviewed commit and match the master PCB.
- [ ] Fit, analog performance, ADC timing, digital interconnect, Nu switching/power, witness, UI, and separated-board operation have been bench validated.

A passing unit test, KiCad parser, footprint count, render, or panel-outline DRC is supporting evidence only. None is a substitute for functional placement review, complete routing, netlist parity, manufacturing review, and physical validation.

---

## 7. Explicitly rejected shortcuts

- Do not use the generated footprint shelf-packing from PR #73 as a starting placement.
- Do not call a component arrangement a layout because footprints are on-board or panel DRC is clean.
- Do not create separate authoritative sensor and controller PCB files for the released master.
- Do not leave one board unrouted while calling the combined assembly complete.
- Do not create an unrouted “master panel” first and defer functional placement/routing until after.
- Do not move the TRRS witness jack to the pickup board.
- Do not route nine raw analog Hall signals to the controller and convert them there.
- Do not average the two outer Hall references or silently reuse them as string inputs.
- Do not treat the ADS9308V8I as approved until exact lifecycle/orderability and electrical/interface feasibility are confirmed.
- Do not assume the 19-contact Nexus-GK assignment proves the direct connector pinout of every Nu Multi 7 installation.
- Do not power the Nu connector before exact cable continuity and wiring are verified.
- Do not use mechanical breakaway tabs as electrical interconnects.
- Do not place hidden cutter paths on a documentation layer and assume CAM will interpret them.

---

## 8. Related design records

These existing records are useful engineering provenance, but this roadmap governs the new integrated master deliverable:

- [Hardware development roadmap](hardware-development-roadmap.md) — system-level signal-processing, firmware, simulation, and validation plan.
- [Design Note 014 — Nu Multi 7 compatibility](../hardware/design-notes/014-nu-multi-7-compatibility.md) — vendor evidence, Nexus-GK 19-contact interface, and compatibility caveats.
- [Design Note 015 — dual-input controller/native pickup](../hardware/design-notes/015-rev-a-dual-input-and-native-pickup-pcb.md) — historical dual-input and source-selection concept; its eight-sensor intermediate revision is superseded by this nine-sensor requirement.
- [Design Note 018 — pickup-side ADC architecture](../hardware/design-notes/018-pickup-side-adc-architecture.md) — pickup-side conversion, ADC alternatives, witness path, power, and high-speed interconnect study.
- [Hardware design baseline](../hardware/README.md) — current Rev A component and circuit provenance; historical placement files are not manufacturing releases.

**Release principle:** design the complete electronics and mechanical system first; then create one coherent, routed, populated master assembly that can be separated cleanly. Manufacturing geometry is the last layer of that design, not a substitute for it.
