# Three-sheet schematic engineering handoff

This directory contains the active KiCad schematic deliverable. The target is one coherent electrical design that a PCB-layout engineer can review and implement without reconstructing circuit intent from retired revisions, disconnected notes, or chat history.

## Active hierarchy

| Page | File | Responsibility | External nets |
|---|---|---|---|
| 1 — system | [active-multipickup.kicad_sch](active-multipickup.kicad_sch) | ADS9324 logical interface, Teensy 4.0 logical interface, USB/power boundaries and system I/O | AIN1–AIN11, controller I/O, rails and ground |
| 2 — Hall / ADC | [hall-adc-inputs.kicad_sch](hall-adc-inputs.kicad_sch) | Nine independent DRV5055-family sensor channels, nine matched two-pole input networks and the separate AIN10 sensor-rail monitor | V5_SENSOR, GND, AIN1P/M–AIN10P/M |
| 3 — witness | [witness-coil.kicad_sch](witness-coil.kicad_sch) | TRRS witness interface, ESD candidates, module ID, buffered VCM, calibration source, source mux and differential input filter | AIN11P/M, CAL_PWM, AUX_SOURCE_SEL, MODULE_ID_ADC, IOVDD_3V3, GND |

There are exactly three active `.kicad_sch` files. AIN10 is a separate circuit block inside the Hall / ADC sheet; it is not a fourth page. The child sheets currently use matching project-wide global labels for their interfaces. The parent sheet deliberately shows the matching ADC and controller nets at the device pins.

## Channel allocation

| ADS9324 input | Purpose | Schematic treatment |
|---|---|---|
| AIN1–AIN7 | Seven string Hall observations | Seven independent string paths; no analog summing |
| AIN8–AIN9 | Two outer Hall reference observations | Independent paths; no averaging |
| AIN10 | Sensor-rail monitor | Separate divider and ADC return path |
| AIN11P / AIN11M | Witness-coil auxiliary signal | Proposed fully differential input; **not released or firmware-locked** |
| AIN12–AIN16 | Reserved | No active assignment |

The ADS9324 supports per-channel input-type and input-range configuration. The proposed AIN11 setting is fully differential, ±5 V; the device's input impedance is 1 MΩ at each analog input pin. This is an allocation proposal only. It must be reflected in the machine-readable interface contract, acquisition firmware and ADS9324-specific analog validation before release. See the [TI ADS9324 data sheet](https://www.ti.com/lit/ds/symlink/ads9324.pdf), register `PGA_CONFIG_AIN11_12` at address `0x0A`.

## Current circuit authority

Read these sources in order:

1. [Synthetic circuit contract](synthetic-circuit-contract.md) — current electrical interface assumptions, net naming and provenance rules.
2. [Hall AFE candidate](hall-afe-candidate.md) — DRV5055 and ADS9324 Hall input values, source-impedance assumptions and simulation evidence.
3. [Witness-coil candidate](witness-coil-candidate.md) — candidate devices, connector pinout, VCM/calibration network, AIN11 proposal and required re-validation.
4. [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md) — ADC supply, startup, timing and data-frame contract.
5. [Stage 3 SPICE reference](../../docs/stage3-spice-reference-cell.md) and [nine-channel SPICE status](../../docs/stage3-nine-channel-spice.md) — scope and limits of existing circuit simulations.
6. [Synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) — authoritative sequence and acceptance gates.

Simulation evidence under `hardware/spice/`, `simulations/ngspice/` and the signal-processing studies is retained where it still supports an active circuit decision. Old ADS131M08 witness simulations are explicitly historical evidence: they used a different ADC input load and do not validate the ADS9324 adaptation.

## What is decided versus still open

**Current baseline candidates shown in the sheets**
- ADS9324 16-channel ADC and Teensy 4.0 controller modules.
- Nine independent DRV5055-family sensor paths and AIN10 rail monitor.
- Hall AFE candidate values and net names as recorded in the current contract.
- Witness candidate devices: Same Sky SJ2-35894D-SMT-TR, two TI ESD341DPLR devices, TMUX1136DGSR, OPA2320AIDR and OPA320AIDBVR.
- Witness VCM divider/buffer, PWM calibration driver, selector and differential AIN11 filter values.

**Not ready for PCB layout or fabrication**
- DRV5055 suffix (A2/A3) and final sensor-source impedance are not yet frozen; 100 Ω remains an explicit model assumption, not a sourced device limit.
- The witness AIN11 allocation and ADS9324 input model require a new ADS9324-specific SPICE run. Existing witness simulations target ADS131M08 loading and must not be treated as validation of this circuit.
- The Same Sky jack has no checked-in, dimension-verified KiCad footprint. The ESD341 DPL/X2SON footprint also remains unassigned; the earlier DPY footprint guess has been removed.
- ADS9324 and Teensy symbols are logical interfaces, not package pinouts. The final ADC package pins, Teensy module pads/headers and physical GPIO assignments must be mapped and checked.
- Power entry, analog/logic rail generation, sequencing, protection, current budget and external power connector still require a complete reviewed circuit.
- USB, user-control and auxiliary I/O implementation must be reconciled with the final Teensy pin budget.
- All footprints, pin numbers, no-connects, ERC output, exported netlist and schematic print/export still require review.

These are real release gates, not optional polish. Do not treat the current project as a fabrication package until they close.

## PCB-layout handoff checklist

A junior engineer should be able to open the project and determine, without guessing:

- the exact device/orderable part for every IC, connector and protection component;
- every pin number, net, rail and intentionally unused pin;
- the nine Hall channel identities and their mapping to AIN1–AIN9;
- the separate sensor-rail monitor path to AIN10;
- the witness signal path, connector contacts, calibration selector and AIN11 configuration;
- the complete Teensy / ADS9324 digital interface, physical module connectors and reserved pins;
- all supply sources, rail voltage/current limits, return paths and protection;
- every package and footprint, including project-owned footprints verified against manufacturer land patterns;
- which values are datasheet limits, typicals, calculations, candidates or assumptions; and
- the required SPICE, ERC, netlist and documentation checks and their results.

A visually attractive page is not sufficient. The hierarchy, connectivity, part values, pin map, footprints, bill of materials and validation evidence must all agree.
