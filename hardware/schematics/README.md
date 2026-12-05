# Reusable hierarchical schematic engineering handoff

This directory contains the active KiCad schematic deliverable. The intent is one coherent, reviewable electrical design whose hierarchy makes repeated circuitry explicit without drawing or maintaining nine copies of the same circuit.

## Hierarchy and pages

The project has **four unique schematic source files** and **twelve hierarchical page instances**:

| Page | Parent-sheet identity | Source file | Responsibility |
|---|---|---|---|
| 1 | System | [active-multipickup.kicad_sch](active-multipickup.kicad_sch) | ADS9324 logical device, Teensy 4.0 logical device, USB and power boundaries, system-level input routing |
| 2–10 | H1–H9 | [hall-adc-channel.kicad_sch](hall-adc-channel.kicad_sch) | One reusable DRV5055 sensor, local bypass and identical two-pole AFE plus matched ADC return |
| 11 | AIN10 rail monitor | [ain10-rail-monitor.kicad_sch](ain10-rail-monitor.kicad_sch) | Dedicated sensor-rail divider and negative-input return |
| 12 | Witness coil | [witness-coil.kicad_sch](witness-coil.kicad_sch) | TRRS witness interface, ESD candidates, module ID, buffered VCM, calibration source, source mux and differential input filter |

The nine Hall pages are **nine instances of the same child schematic file**. The DRV5055, bypass capacitor, two series resistors, two shunt capacitors and matching return resistor are authored once. Each hierarchical instance receives its own component references (U101–U109, C101–C109, R201–R209, C201–C209, R211–R219, C211–C219 and R301–R309). The child has two hierarchical output ports named AIN_P and AIN_M; each instance is isolated as its own channel at the parent.

AIN10 is deliberately not part of the repeated cell. It has one independent page and one unique pair of hierarchical outputs, AIN10_P and AIN10_M. The witness page remains a separate auxiliary path.

### Witness-sheet hierarchy and external connections

The witness sheet rectangle on page 1 is a KiCad hierarchical-sheet container, not a place where the child circuit is drawn inline. The complete witness circuit is on child page 12. The parent container exposes five real hierarchical pins; the child uses matching hierarchical labels for those same five interfaces:

| Child interface | Direction at child sheet | Parent connection |
|---|---|---|
| AIN11P | Output | ADS9324 logical input U200 / L21 |
| AIN11M | Output | ADS9324 logical input U200 / L22 |
| CAL_PWM | Input | Teensy logical output U300 / M16 |
| AUX_SOURCE_SEL | Input | Teensy logical output U300 / M17 |
| MODULE_ID_ADC | Output | Teensy logical input U300 / M18 |

The AIN11P/M pins are connected with explicit orthogonal wire segments to the ADS9324 logical inputs U200/L21 and U200/L22. The three Teensy-side control signals use short parent-page wire stubs from the sheet pins to functional global-net labels; those labels match the existing labels on U300/M16–M18. This avoids drawing long wires through the U300/J300 logical-symbol cluster while preserving one electrically connected net for each signal. The child-to-parent interface itself is hierarchical for all five signals. Shared supply and local circuit nets remain global labels where appropriate.

On child page 12, the lower-left **TRRS / PROTECTION / DETECTION** frame contains the TRRS connector, ESD devices, witness-series resistors, shield bond components and module-ID network. That boundary is a child-page visual grouping; it is distinct from the parent hierarchical-sheet rectangle.

## Explicit parent-level Hall-to-ADC routing

The parent page shows each child-sheet instance and wires both of its outputs directly to the matching ADS9324 logical input pins. This is not an implied sequence or a note-only mapping.

| Parent instance | Observation | ADS9324 positive input | ADS9324 negative input |
|---|---|---|---|
| H1 | String 1 | AIN1P | AIN1M |
| H2 | String 2 | AIN2P | AIN2M |
| H3 | String 3 | AIN3P | AIN3M |
| H4 | String 4 | AIN4P | AIN4M |
| H5 | String 5 | AIN5P | AIN5M |
| H6 | String 6 | AIN6P | AIN6M |
| H7 | String 7 | AIN7P | AIN7M |
| H8 | Left outer reference | AIN8P | AIN8M |
| H9 | Right outer reference | AIN9P | AIN9M |
| AIN10 | Sensor-rail monitor | AIN10P | AIN10M |

The parent routes H1 through H9 to the ADS9324 pin endpoints using eighteen explicit wire segments. AIN10 has its own two explicit routes. The parent no longer relies on global labels at the ADC pins to conceal the channel assignment. AIN11P/AIN11M remain the witness page's proposed fully differential interface.

The nine observations remain independent. There is no analog pre-ADC summing or averaging. H1–H7 represent the seven strings; H8 and H9 are independent outer reference observations.

## Current circuit authority

Read these sources in order:

1. [Synthetic circuit contract](synthetic-circuit-contract.md) — current electrical interface assumptions, net naming and provenance rules.
2. [Hall AFE candidate](hall-afe-candidate.md) — DRV5055 and ADS9324 Hall input values, source-impedance assumptions and simulation evidence.
3. [Witness-coil candidate](witness-coil-candidate.md) — candidate devices, connector pinout, VCM/calibration network, AIN11 proposal and required re-validation.
4. [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md) — ADC supply, startup, timing and data-frame contract.
5. [Stage 3 SPICE reference](../../docs/stage3-spice-reference-cell.md) and [nine-channel SPICE status](../../docs/stage3-nine-channel-spice.md) — scope and limits of existing circuit simulations.
6. [Synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) — authoritative sequence and acceptance gates.

Simulation evidence under hardware/spice/, simulations/ngspice/ and the signal-processing studies is retained where it still supports an active circuit decision. Old ADS131M08 witness simulations are explicitly historical evidence: they used a different ADC input load and do not validate the ADS9324 adaptation.

## What is decided versus still open

**Current baseline candidates shown in the sheets**
- ADS9324 16-channel ADC and Teensy 4.0 controller modules.
- Nine instances of the same DRV5055-family Hall/AFE circuit, each with an independent ADC input pair.
- A separate AIN10 sensor-rail monitor.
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
- the nine Hall channel identities and their explicit parent-level mapping to AIN1P/M through AIN9P/M;
- the separate sensor-rail monitor path to AIN10P/AIN10M;
- the witness signal path, connector contacts, calibration selector and AIN11 configuration;
- the complete Teensy / ADS9324 digital interface, physical module connectors and reserved pins;
- all supply sources, rail voltage/current limits, return paths and protection;
- every package and footprint, including project-owned footprints verified against manufacturer land patterns;
- which values are datasheet limits, typicals, calculations, candidates or assumptions; and
- the required SPICE, ERC, netlist and documentation checks and their results.

A visually attractive page is not sufficient. The hierarchy, connectivity, part values, pin map, footprints, bill of materials and validation evidence must all agree.
