# Three-page hierarchical schematic handoff

The parent controller frame gives the USB-device interface additional clearance from the Teensy pin labels; the existing USB_DP, USB_DM and GND connections are retained.

The witness sheet now keeps signal names off IC/connector pin text: short orthogonal stubs carry labels away from U501, U502, U503 and J501. The Hall/ADC channel page remains unchanged.


The active KiCad project has exactly **three schematic pages**:

| Page | Source file | Responsibility |
|---|---|---|
| 1 | [active-multipickup.kicad_sch](active-multipickup.kicad_sch) | System-level ADS9324, Teensy 4.0, USB-MIDI and power boundaries; explicit routes from Hall/ADC and witness pages |
| 2 | [hall-adc-inputs.kicad_sch](hall-adc-inputs.kicad_sch) | All nine independent DRV5055 Hall/AFE channels plus the separate AIN10 sensor-rail monitor |
| 3 | [witness-coil.kicad_sch](witness-coil.kicad_sch) | TRRS witness interface, ESD candidates, module ID, buffered VCM, calibration source, source selector and differential AIN11 candidate path |

The previous per-channel child-sheet instances and separate AIN10 page have been consolidated. Pages 3–10 are no longer generated. All nine Hall circuits remain present as complete, electrically independent circuits; this is not deletion of eight channels or analog summing.

## Hall and ADC input page

Page 2 is an A0 landscape drawing laid out as a three-column by three-row Hall-channel grid, with the separate AIN10 monitor below the left column. The nine DRV5055 + local bypass + two-pole passive AFE + matched ADC-return circuits retain independent component references and hierarchical outputs:

| Observation | Role | ADS9324 logical input pair |
|---|---|---|
| H1 | String 1 | AIN1P / AIN1M |
| H2 | String 2 | AIN2P / AIN2M |
| H3 | String 3 | AIN3P / AIN3M |
| H4 | String 4 | AIN4P / AIN4M |
| H5 | String 5 | AIN5P / AIN5M |
| H6 | String 6 | AIN6P / AIN6M |
| H7 | String 7 | AIN7P / AIN7M |
| H8 | Left outer reference | AIN8P / AIN8M |
| H9 | Right outer reference | AIN9P / AIN9M |
| AIN10 | Sensor-rail monitor | AIN10P / AIN10M |

The nine Hall channels retain unique references: U101–U109, C101–C109, R201–R209, C201–C209, R211–R219, C211–C219 and R301–R309. AIN10 remains its own 10 kΩ / 10 kΩ divider with a separate 4.99 kΩ negative-input return (R310–R312). V5_SENSOR and GND are shared rails; analog observations are not summed.

The A2 parent page groups the analog input bank, witness/calibration sheet and ADS9324 inside one framed signal area; the external rail boundary, ADC reference/decoupling network, and Teensy/USB-MIDI controller each have their own separate frame. The ADS9324 is placed closer to the two child-sheet interfaces so the twenty Hall input routes remain direct and compact. The parent witness sheet exposes all five hierarchical ports and explicit routes. The parent has one Hall/ADC hierarchical block with twenty named output ports. All twenty are explicitly wired to the matching ADS9324 logical AIN1P/M through AIN10P/M pins. Each page-2 hierarchical output name matches its parent sheet pin.

The AIN return candidate is 1.47 kΩ and its nominal match assumes a 100 Ω Hall source resistance. That source resistance is a model assumption, not a sourced DRV5055 limit. See [Hall AFE candidate](hall-afe-candidate.md) for values, evidence and limitations.

## Witness sheet and parent connections

The witness circuit remains on its own child page. The parent hierarchical sheet exposes five ports:

| Child interface | Direction at parent sheet | Parent connection |
|---|---|---|
| AIN11P | Output | ADS9324 logical input U200 / L21 |
| AIN11M | Output | ADS9324 logical input U200 / L22 |
| CAL_PWM | Input | Teensy logical output U300 / M16 |
| AUX_SOURCE_SEL | Input | Teensy logical output U300 / M17 |
| MODULE_ID_ADC | Output | Teensy logical input U300 / M18 |

AIN11P/M are routed with explicit orthogonal wires to the ADS9324 logical inputs. CAL_PWM, AUX_SOURCE_SEL and MODULE_ID_ADC use short named-net parent stubs that terminate at the corresponding Teensy logical pins. The child-to-parent interface is hierarchical for all five signals.

On page 3, the lower-left **TRRS / PROTECTION / DETECTION** frame contains the TRRS connector, ESD devices, witness-series resistors, shield-bond components and module-ID network. This child-page visual frame is distinct from the parent-page hierarchical sheet container.

## Current circuit authority

Read these sources in order:

1. [Synthetic circuit contract](synthetic-circuit-contract.md) — electrical interface assumptions, net naming and provenance rules.
2. [Hall AFE candidate](hall-afe-candidate.md) — DRV5055 and ADS9324 Hall input values, source-impedance assumptions and simulation evidence.
3. [Witness-coil candidate](witness-coil-candidate.md) — candidate devices, connector pinout, VCM/calibration network, AIN11 proposal and required re-validation.
4. [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md) — ADC supply, startup, timing and data-frame contract.
5. [Stage 3 SPICE reference](../../docs/stage3-spice-reference-cell.md) and [nine-channel SPICE status](../../docs/stage3-nine-channel-spice.md) — scope and limits of the circuit simulations.
6. [Synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) — authoritative sequence and acceptance gates.

Older witness simulations that model ADS131M08 input loading are historical evidence only; they do not validate the ADS9324 adaptation.

## What is decided versus still open

**Current baseline candidates shown in the sheets**
- ADS9324 16-channel ADC and Teensy 4.0 controller modules.
- Nine independent DRV5055-family Hall/AFE observations plus the separate AIN10 monitor.
- Hall AFE candidate values and net names as recorded in the current contract.
- Witness candidate devices: Same Sky SJ2-35894D-SMT-TR, two TI ESD341DPLR devices, TMUX1136DGSR, OPA2320AIDR and OPA320AIDBVR.
- Witness VCM divider/buffer, PWM calibration driver, selector and differential AIN11 filter values.

**Not ready for PCB layout or fabrication**
- DRV5055 suffix (A2/A3) and final sensor-source impedance are not yet frozen; 100 Ω remains an explicit model assumption, not a sourced device limit.
- The witness AIN11 allocation and ADS9324 input model require ADS9324-specific SPICE validation. Existing witness simulations target ADS131M08 loading and must not be treated as validation of this circuit.
- The Same Sky jack has no checked-in, dimension-verified KiCad footprint. The ESD341 DPL/X2SON footprint also remains unassigned; the earlier DPY footprint guess has been removed.
- ADS9324 and Teensy symbols are logical interfaces, not package pinouts. Final ADC package pins, Teensy module pads/headers and physical GPIO assignments must be mapped and checked.
- Power entry, analog/logic rail generation, sequencing, protection, current budget and external power connector still require a complete reviewed circuit.
- USB, user-control and auxiliary I/O implementation must be reconciled with the final Teensy pin budget.
- All footprints, pin numbers, no-connects, ERC output, exported netlist and schematic print/export still require review.

These are release gates, not optional polish. Do not treat the current project as a fabrication package until they close.

## PCB-layout handoff checklist

A junior engineer should be able to determine without guessing:
- the exact device/orderable part for every IC, connector and protection component;
- every pin number, net, rail and intentionally unused pin;
- all nine independent Hall channel identities and their mapping to AIN1P/M through AIN9P/M;
- the separate sensor-rail monitor path to AIN10P/AIN10M;
- the witness signal path, connector contacts, calibration selector and AIN11 configuration;
- the complete Teensy / ADS9324 digital interface, physical module connectors and reserved pins;
- all supply sources, rail voltage/current limits, return paths and protection;
- every package and footprint, including project-owned footprints verified against manufacturer land patterns; and
- which values are datasheet limits, typicals, calculations, candidates or assumptions, with supporting SPICE, ERC and netlist evidence.

A visually attractive page is not sufficient. Hierarchy, connectivity, part values, pin map, footprints, bill of materials and validation evidence must agree.
