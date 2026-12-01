> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../../docs/synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Design Note 018 — Pickup-side ADC and digital interconnect architecture

**Study date:** 2026-12-01  
**Status:** Desk comparison complete; recommended direction is a separate pickup-side acquisition board. No schematic, PCB, pin-map, firmware, or BOM change is authorized by this note.  
**Protected baseline:** Rev A nine-sensor strip geometry and existing controller/sensor-strip CAD remain unchanged.

## 1. Decision summary

The preferred physical concept is now a **single two-sided sensor/acquisition PCB**, not a passive sensor strip plus a second pickup-side board.

1. Preserve the accepted 95.55 × 20 mm sensor-board outline, nine Hall sensors, 10.2 mm centre pitch, mounting references, and sensor-side component placement.
2. Investigate placing low-profile acquisition electronics on the underside of that same PCB. Hall sensors remain on the top; ADC, analog conditioning, clock, and local power components are placed on the underside only where mechanical clearance, magnetic-field coupling, thermal behavior, and routing permit.
3. Keep the TRRS witness jack, ESD, source selection, and calibration driver on the controller board. Do not move the user-facing jack to the pickup assembly. The witness signal therefore needs a deliberate controller-to-pickup analog path, or the acquisition partition must reserve a separate controller-side witness conversion path.
4. Re-open the ADC selection around a **single 16-channel simultaneous-sampling device**. The current ADS131M08 is an eight-channel part; there is no 16-channel ADS131M08 variant. Evaluate TI ADS9308V8I (16 channels, 24-bit, up to 125 kSPS, eight voltage-sense plus eight current-sense inputs) as a serious candidate, and compare it against the already studied ADS9324 (16 channels, 16-bit) and the current ADS131M08 baseline. The ADS9308V8I is listed as PREVIEW, so availability, final datasheet status, and orderability are gating risks.
5. Keep the Teensy 4.0 as DSP/MIDI processor and USB-MIDI endpoint. A single ADC should substantially reduce acquisition-bus pressure; verify the exact SPI lane/frame mode and DMA schedule before selecting it.
6. Use a compact, keyed board-to-controller connector for the digital link. An 8P8C/RJ45-style connector is a candidate only after assigning every signal, power, and return contact; do not assume an RJ45 automatically makes SPI differential or noise-immune.

This is a revised architecture recommendation, not a released design. No PCB geometry, pinout, schematic, firmware, or BOM change is authorized by this note.

## 2. Why move conversion closer to the pickup?

The current design carries seven single-ended Hall outputs plus one resistor-averaged outer-sensor signal from the sensor strip to the controller. The controller then performs AC coupling, VCM biasing, input filtering, and ADS131M08 conversion.

The present 2×10 sensor-strip connector uses:
- pin 1: +3V3_A;
- pins 3, 5, 7, 9, 11, 13, 15: the seven independent string outputs;
- pin 17: HALL_AMBIENT, currently the passive average of the two outer sensors;
- pins 2, 4, 6, 8, 10, 12, 14, 16, 18, 19, 20: AGND returns.

The interleaved returns are a useful feature and must not be discarded casually. However, they do not make an analog cable immune to induced noise, ground-potential differences, or coupling from nearby digital/power conductors.

Moving the ADC and analog input network close to the sensors shortens the analog traces and cable runs. The long connection then carries digital data, control, and power rather than seven low-level analog waveforms. Properly terminated digital signaling has greater noise margin than the current single-ended analog lines, but digital links are not noise-proof: return-current paths, common-mode range, edge rate, cable impedance, shielding, connector pin assignment, and power integrity remain design requirements.

Do not describe the Hall outputs as inherently high impedance without a measured/source-impedance basis. The argument for local conversion is reduced analog interconnect exposure and better control of the ADC input network, not an unsupported assumption about the DRV5055 output impedance.

## 3. Physical partition: one two-sided sensor/acquisition PCB

The current sensor board is a 95.55 × 20 mm placement study. Its nine Hall sensor centres are at 6.975, 17.175, 27.375, 37.575, 47.775, 57.975, 68.175, 78.375, and 88.575 mm: exactly 10.2 mm pitch and 81.6 mm first-to-ninth span. The middle seven string sensors span 61.2 mm. The board also carries nine bypass capacitors, the current ambient averaging resistors, a 2×10 connector, and two mounting holes.

The new concept keeps this as **one PCB**:
- Hall sensors and their local bypass capacitors remain on the top/sensor side in their existing positions.
- ADC and analog-conditioning components may be placed on the underside, preferably in the available longitudinal/edge regions rather than directly beneath Hall dies or magnetic pole structures.
- Keep the sensor row, 10.2 mm centres, outline, mounting holes, and existing top-side placements unchanged unless a separately reviewed mechanical study proves a change is necessary.
- Do not place switching regulators, inductors, high-current loops, or fast clock/SPI routes directly beneath or adjacent to Hall sensing elements.
- Review component height against the pickup cavity, polepiece/magnet clearance, mounting hardware, and solder-side clearance before committing to backside placement.
- Model whether underside ICs, copper current loops, and local power/clock activity perturb the magnetic field or couple into the Hall outputs. A continuous reference plane may help return-current control but is not a substitute for this coupling study.
- Preserve independent outputs from both outer Hall sensors; remove R100/R101 only when the revised schematic and connector mapping are approved.

The current sensor-strip 2×10 connector can carry the nine sensor outputs independently by using pin 19 for the second outer sensor: pin 1 remains +3V3_A; odd pins 3–19 carry seven string signals plus HALL_AMB_L and HALL_AMB_R; even pins 2–20 remain AGND. This is a **proposed future pinout**, not a current CAD change. It may become an internal sensor-to-ADC connection on the same PCB rather than an external cable interface.

The controller-facing digital connector is a separate interface. Its pin budget must include data, clock, chip select or equivalent framing, DRDY/interrupt, reset/sync if required, power, and adequate returns. An RJ45/8P8C can be evaluated for a short or external cable, but its four twisted pairs must be assigned deliberately; differential signaling requires appropriate transceivers and termination. A small keyed board-to-board header may be preferable if the controller is physically close.

## 4. ADC channel partition and witness path

The preferred investigation is one 16-channel ADC, with a provisional allocation:

| Channels | Intended use |
|---|---|
| 0–6 | Seven independent string Hall sensors |
| 7–8 | Left and right outer Hall ambient/reference sensors |
| 9 | Witness input, only if the conditioned witness analog path can be carried from the controller |
| 10–15 | Spare / diagnostics; do not allocate without a documented requirement |

The ADS9308V8I is particularly interesting because TI describes it as a 16-channel, 24-bit simultaneous-sampling SAR device rated to 125 kSPS/channel, with eight voltage-sense and eight current-sense inputs. A promising *study allocation* is to feed the seven string Hall channels into seven current-sense PGAs after suitable AC coupling/differential biasing, while using voltage-sense channels for the two outer Hall references and the conditioned witness signal. This is not yet validated: the Hall signal amplitude, DC bias, source impedance, PGA common-mode limits, input noise, and current-sense channel transfer function must all be checked. The current-sense PGA offers selectable ±25/50/100/150/200 mV differential ranges and 0.5 MΩ input impedance; the voltage-sense PGA supports single-ended and differential inputs with 1 MΩ input impedance. The eighth current-sense and five voltage-sense channels would remain spare. TI's current datasheet is explicitly marked ADVANCE INFORMATION and the product page PREVIEW; do not treat it as a released/orderable selection until TI confirms lifecycle and availability.

The ADS9324 is another 16-channel simultaneous-sampling option, but it is 16-bit. The existing ADS131M08 is 24-bit delta-sigma but only eight channels. The decision must compare input-referred noise, effective resolution at the required bandwidth/sample rate, input common-mode/range, current-sense PGA suitability for the seven Hall channels, channel simultaneity, digital-filter/group delay, multi-lane capture feasibility, power, package/placement, and lifecycle/orderability. A nominal 24-bit label is not sufficient evidence of useful resolution.

**Witness path remains on the controller:** the TRRS jack, ESD, source selection, and calibration driver stay on the controller PCB. The new pickup-side ADC therefore cannot directly consume the witness signal without a path back from the controller. Compare:
- transport a conditioned differential analog witness pair from controller to the pickup PCB, with headroom, protection, common-mode, and noise verified; or
- retain a separate controller-side ADC conversion path for witness and timestamp/align it with pickup-side samples.

Do not move the TRRS jack to the pickup. Do not silently drop witness functionality or repurpose a channel without revising the product architecture and firmware contract.

## 5. Digital interconnect alternatives

### A. Single-ADC direct SPI / multi-lane SPI

A single 16-channel ADC removes the two-device chip-select/transaction scheduling problem, but it does not reduce the raw sample bits for the same channel count and resolution. For sixteen 24-bit channels at 32 kSPS, the raw payload is 12.288 Mbit/s before status, CRC, and framing. The raw payload is **not lower** than two 8-channel, 24-bit ADCs at the same sample rate: the same sixteen channels still produce 12.288 Mbit/s of sample data. The advantage of one device is eliminating duplicated per-device status/CRC/frame overhead and, more importantly, enabling the ADS9308V8I's multi-lane output modes. A single-lane configuration may still be a demanding serial link; do not claim a bandwidth win until the actual frame format and lane timing are calculated.

Do not size the link from raw payload alone. Read the selected ADC datasheet for its actual frame format, output word length, CRC/status overhead, maximum SCLK, and lane timing. The ADS9308V8I advance datasheet describes 1-, 2-, 4-, and 8-lane serial data output, selectable 16- or 24-bit data length, and selectable 2/4/8/16-channel simultaneous modes. A multi-lane output could materially reduce the per-lane clock rate, but the Teensy must capture multiple data lanes deterministically; this may require GPIO/CSI-style capture or a different peripheral/DMA arrangement rather than the current single-MISO SPI driver. Check the actual interface timing and Teensy pin/DMA feasibility before assuming that lane count translates directly into a usable SPI mode.

### B. Compact board-to-controller connector

A compact keyed connector is preferred for a short internal connection. Candidate connector families include low-profile board-to-board headers or a small locking cable connector. The pinout must assign each fast signal a suitable return and include power/ground contacts.

An 8P8C/RJ45 connector is a possible cable interface, not an automatic electrical solution. It provides four twisted pairs; a viable assignment depends on whether the ADC interface uses single-ended SPI, differential transceivers, or a local serializer. Do not put raw high-speed single-ended SPI on arbitrary twisted-pair assignments and call it differential. If using differential signaling, specify driver/receiver parts, pair polarity, termination, common-mode range, ESD, and return/power conductors. Check connector height and cable bend radius against the pickup/controller enclosure.

### C. Local serializer / bridge

A local bridge is no longer the default simply to solve dual-ADC frame occupancy. It remains a fallback if the selected ADC's SPI interface or cable pin budget is unsuitable. A bridge adds firmware, timestamping, buffering, fault recovery, and another protocol, so it needs a clear benefit.

### D. Witness analog return path

The witness input is independent of the digital ADC link. If the witness front end remains on the controller, a conditioned analog pair must return to the pickup-side ADC, or the witness must retain a controller-side conversion path. Include that path in the connector/pin budget and noise analysis.

## 6. Power, grounding, clocking, and layout constraints

### Power

The nine DRV5055A2 devices alone have a documented worst-case supply-current budget of 36 mA at 3.3 V (9 × 4 mA). Add both ADCs, VCM buffers, any witness preamplifier, differential drivers, and a possible bridge before sizing the regulator. Do not reuse the controller's current 3.3 V LDO by assumption; its load and cable-drop/transient behavior must be recalculated.

Preferred investigation:
- deliver a suitably rated upstream supply to the pickup-side acquisition assembly;
- create a quiet local analog/sensor rail with the required filtering and local decoupling;
- keep ADC analog/reference return currents local to the ADC and input networks;
- keep digital driver/bridge return currents out of the Hall sensor and VCM return paths;
- use a continuous, deliberate ground/reference strategy across the cable rather than splitting grounds arbitrarily;
- check cable voltage drop, startup sequencing, inrush, thermal dissipation, and USB power budget.

A local LDO does not automatically clean up conducted noise; its PSRR versus frequency, input filtering, load transients, and ground return must be included in the supply model.

### Analog input network

The current seven-channel front end is a candidate baseline, not a frozen transfer function. Reproduce the AC coupling, VCM bias, 1 kΩ series legs, and 10 nF C0G differential capacitors near the ADC pins. Re-evaluate the network with the exact ADC input impedance, clock, PGA, source impedance, component tolerance, and digital filter. Keep the analog input loop compact and matched. The ADC's reference, CAP, AVDD/DVDD decoupling, and clock layout follow TI's placement guidance.

### Clock and synchronization

Prefer one local low-jitter oscillator/clock source for both ADCs and a common synchronization event. Keep MCLK and fast SPI routes away from Hall OUT traces and the sensor dies. Validate phase alignment with simultaneous calibrated stimuli on the two ADCs; record sample indices and DRDY edge timing. Do not rely on firmware timestamp correction to conceal a hardware sample slip.

### EMC and return paths

- Assign ground returns adjacent to high-speed digital conductors in the connector/cable pinout.
- Avoid long unreferenced single-ended clock/data wires.
- Control differential impedance and termination at the actual cable/driver/receiver combination.
- Keep analog sensor routing short, quiet, and separated from MCLK/SCLK and switching power nodes.
- Provide ESD protection at externally accessible connectors and ensure the protection return does not inject surge current into the ADC reference/VCM return.
- Measure conducted/radiated coupling with digital clocks active and inactive; compare ADC noise spectra and string-channel coherence.

## 7. Architecture comparison

| Criterion | ADC on controller (current) | Pickup-side ADC + direct SPI | Pickup-side ADC + differential SPI | Pickup-side ADC + local bridge |
|---|---|---|---|---|
| Long analog Hall run | Yes | No | No | No |
| Digital cable complexity | Low | Moderate | High pair count | Low pair count |
| Extra active components | None beyond current design | Oscillator/power as needed | Differential drivers/receivers | Bridge + serial PHY |
| Teensy acquisition changes | Minimal | SPI/control relocation | SPI/control relocation + PHY | Packet receiver/buffer |
| Cable EMI margin | Analog vulnerable | Depends on short-link geometry | Better common-mode rejection | Depends on selected serial PHY |
| ADC clock/sample alignment | Local to controller | Local to pickup board | Local to pickup board | Local to pickup board/bridge |
| Firmware complexity | Current baseline | Low/moderate | Moderate | Highest |
| Main unresolved risk | Analog cable coupling | Single-ended SI/return path | Pin count + dual-ADC bus occupancy | Added processor/protocol/fault handling |

## 8. Recommended next implementation sequence

1. **Preserve the current sensor PCB:** do not change the nine sensor centres, 10.2 mm pitch, 95.55 × 20 mm outline, mounting holes, or accepted top-side sensor placements.
2. **Backside placement study:** use the existing board outline and stack-up to test low-profile underside placement of ADC, analog conditioning, reference/clock, and power components. Check Hall die keepouts, magnet/polepiece clearance, component height, solder access, thermal behavior, and field/current-loop coupling.
3. **ADC comparison:** compare ADS9308V8I, ADS9324, and the current ADS131M08 path using the project's actual Hall signal range, input model, noise target, 32 kSPS cadence, filter-delay budget, and Teensy SPI/DMA capability. Confirm ADS9308V8I orderability/final documentation with TI.
4. **Witness disposition:** retain the TRRS jack on the controller. Prototype a conditioned differential analog return path or quantify a separate controller-side witness ADC path.
5. **Connector/link trade study:** compare a compact keyed board-to-board connector against 8P8C/RJ45. Produce a complete pin assignment with signal/return pairing, power budget, ESD, cable length, and SI model.
6. **Schematic update:** only after the ADC and witness paths are selected, revise the sensor/acquisition and controller schematics together. Keep sensor strip and controller CAD placements protected until schematic parity is demonstrated.
7. **Bench gate:** compare input-referred noise, spectral spurs, channel coherence, sample timing, CRC/frame errors, and witness alignment with digital clocks active/inactive. Measure actual pickup assembly fit before release.

## 9. Acceptance gates before choosing the pickup-side design

- Nine Hall sensors remain at exact 10.2 mm pitch and existing board geometry is preserved.
- Backside component placement passes mechanical clearance and magnetic-coupling review; no IC, inductor, or fast-current loop is placed under a Hall die without evidence.
- One 16-channel ADC is shown to meet effective resolution/noise, input range, simultaneity, 32 kSPS, filter delay, power, package, and lifecycle requirements; otherwise retain the best validated multi-ADC baseline.
- ADS9308V8I preview/orderability and channel partition are confirmed with TI before selection.
- The witness TRRS jack remains on the controller and its analog return or independent conversion path is fully specified.
- Digital connector pinout includes all data/control signals, power, and returns; RJ45 is used only with a deliberate pair/termination/transceiver design.
- Teensy acquisition sustains the selected frame format with margin and no dropped, duplicated, late, or CRC-invalid samples under worst-case DSP/UI/USB load.
- Analog and digital return paths are explicitly laid out; no arbitrary ground splits or long unreferenced high-speed lines.
- Existing sample cadence and known filter delay are preserved or revalidated.
- CAD parity, ERC/DRC, analog simulation, link tests, and physical A/B noise measurement pass before retiring the current controller-side path.

## 10. Evidence boundary and references

This is a design comparison based on the committed Rev A CAD, the project's dual-ADC timing calculations, and component documentation. It contains no measured cable noise, no measured pickup-side ADC performance, no physical SI results, and no mechanical fit confirmation. The sensor-strip and controller PCBs remain unrouted placement studies.

References:
- [Design Note 001 — ADC input topology](001-adc-input-topology.md)
- [Design Note 006 — power and acquisition budget](006-power-and-acquisition-budget.md)
- [Design Note 016 — nine-sensor ambient reference and AIN7](016-nine-sensor-ambient-reference.md)
- [Design Note 017 — FPGA versus MCU feasibility](017-fpga-vs-mcu-architecture-study.md)
- [Rev A analog input draft](../schematics/rev-a-analog-input.md)
- [TI ADS131M08 product page and datasheet](https://www.ti.com/product/ADS131M08)
- [TI DRV5055 datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf)

**Conclusion:** move the conversion boundary toward the pickup, but preserve the nine-sensor strip as a separate mechanical board. A separate pickup-side acquisition board is the preferred concept. The two-ADC channel partition is the current candidate; the witness path and digital interconnect remain blocking design choices. Do not modify Rev A PCBs until those are resolved.


Additional ADC candidates:
- [TI ADS9308V8I product page and preliminary datasheet](https://www.ti.com/product/ADS9308V8I) — 16-channel, 24-bit simultaneous-sampling device, currently listed as PREVIEW.
- [TI ADS9324 product page](https://www.ti.com/product/ADS9324) — 16-channel, 16-bit simultaneous-sampling SAR ADC.
