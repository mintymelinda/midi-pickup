# Design Note 018 — Pickup-side ADC and digital interconnect architecture

**Study date:** 2026-12-01  
**Status:** Desk comparison complete; recommended direction is a separate pickup-side acquisition board. No schematic, PCB, pin-map, firmware, or BOM change is authorized by this note.  
**Protected baseline:** Rev A nine-sensor strip geometry and existing controller/sensor-strip CAD remain unchanged.

## 1. Decision summary

The next architecture increment should move the analog-to-digital boundary close to the Hall sensors, but **should not put the ADCs directly onto the existing 95.55 × 20 mm sensor strip in this step**.

Recommended concept:

1. Preserve the accepted nine-sensor strip as the mechanically constrained sensor board: nine DRV5055A2 devices, nine local bypass capacitors, 10.2 mm centre pitch, and the existing mounting reference.
2. Add a separate pickup-side acquisition board mounted immediately adjacent to the strip, outside the magnetic sensing/pole-piece keepout. It owns the Hall analog input filters, VCM/bias generation, ADCs, local clocking, and local analog power conditioning.
3. Evaluate two identical ADS131M08 devices on that acquisition board, following the latest channel-partition direction: seven independent string channels plus the witness input on the first ADC; two independent outer Hall-reference channels on the second ADC. Keep the outer Hall signals independent; do not retain the sensor-strip averaging resistors in the new topology.
4. Carry digitized samples to the Teensy/controller over a deliberately engineered digital interconnect. Do not assume raw single-ended SPI is robust over an unspecified instrument cable. Compare a short board-to-board SPI link, differential SPI extension, and a local acquisition/serializer bridge before selecting the connector and transceivers.
5. Keep the Teensy 4.0 as the acquisition host, DSP/MIDI processor, and USB-MIDI endpoint. No FPGA or new pickup-side MCU is justified by the current evidence.

This is a recommended next design direction, not a released architecture. The witness connector/preamp physical location and the actual sensor-to-controller cable length must be settled before finalizing the acquisition-board boundary.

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

## 3. Physical partition: preserve the strip, add an acquisition board

The current sensor strip is a 95.55 × 20 mm pickup-sized placement study. Its nine Hall sensor centres are at 6.975, 17.175, 27.375, 37.575, 47.775, 57.975, 68.175, 78.375, and 88.575 mm: exactly 10.2 mm pitch and 81.6 mm first-to-ninth span. The middle seven string sensors span 61.2 mm. The board also carries nine bypass capacitors, R100/R101, the 2×10 connector, and two mounting holes. It is currently unrouted and has no copper tracks.

The ADS131M08 is a 32-pin TQFP with local reference, clock, decoupling, VCM/bias, seven or more repeated analog input networks, and connector requirements. Two devices add another complete power/reference/clock and routing domain. The present 20 mm board width is already constrained by sensor placement, mounting holes, connector, and bypass placement. No placement or clearance study currently proves that the ADCs and their analog networks fit without compromising the sensor geometry or magnetic keepout.

Therefore:
- Do not shrink, shift, reorder, or change the 10.2 mm sensor positions to make room for electronics.
- Do not remove the existing sensor bypass capacitors or mounting references.
- Do not place ADC clock/SPI traces or switching regulators through the sensor row or beneath the sensing dies without an explicit coupling/layout study.
- Treat the new acquisition board as a separate adjacent board or flex-connected electronics wing. Its outline, stack-up, mounting, and separation from the magnetic circuit are open mechanical inputs.
- Keep the existing 2×10 sensor-strip connector form factor as the first interface candidate. A clean analog repin is available without changing the connector footprint: pin 1 remains +3V3_A; pins 3, 5, 7, 9, 11, 13, 15, 17, and 19 carry the seven string signals plus HALL_AMB_L and HALL_AMB_R; pins 2, 4, 6, 8, 10, 12, 14, 16, 18, and 20 remain AGND. This uses the currently grounded pin 19 for the second outer sensor and preserves ten interleaved ground returns. Remove R100/R101 from the strip so the outer sensors remain independent.
- This is a proposed pinout for the future sensor-strip-to-acquisition-board link, not a current CAD change. Update both connector ends, architecture checks, and firmware/profile metadata together when that increment is authorized.

This preserves the current PCB placement work and gives the analog front end a larger, more practical area without assuming that the pickup cover/enclosure has room for it.

## 4. Channel partition and witness-input dependency

The latest project direction prefers two identical ADS131M08 parts rather than introducing a different ADC solely for the two ambient sensors:

| Acquisition device | Channels | Intended use |
|---|---|---|
| ADS131M08 A | AIN0–AIN6 | Seven independent string sensors |
| ADS131M08 A | AIN7 | Witness input during normal operation; calibration remains an engineering diagnostic mode |
| ADS131M08 B | AIN0–AIN1 | Left and right outer Hall ambient/reference sensors, independently sampled |
| ADS131M08 B | AIN2–AIN7 | Spare capacity; do not allocate without a documented requirement |

Both ADCs should use the same exact orderable part/package and a common local clock and synchronization scheme. Shared MCLK alone is not proof of aligned sample epochs; the common SYNC/RESET event, DRDY behavior, startup, filter settling, and frame timestamps must be verified against TI's multi-device guidance and on hardware.

**Open physical boundary:** the current witness TRRS jack, ESD protection, source selection, and calibration driver are on the controller board. Moving the string ADC to the pickup side means the witness signal cannot silently remain connected to the now-remote AIN7. Before schematic capture, choose and document one of:
- move the witness connector/protection/analog conditioning to the pickup-side acquisition assembly;
- keep the witness front end at the controller and transport a properly conditioned differential analog pair to AIN7 on the pickup-side board; or
- retain a separate controller-side conversion path for witness and revise the two-ADC allocation accordingly.

The first option minimizes analog interconnect but has a mechanical/user-interface consequence. The second keeps the jack location but needs an analog cable/headroom/noise study. The third adds converter/clock/firmware complexity and should not be selected without a concrete benefit. This is a blocking architecture decision, not a detail to bury in PCB routing.

The existing three-source AIN7 behavior (calibration, witness, ambient) must be reconciled with the new channel partition. In the preferred two-ADC partition, the ambient sensors are no longer an AIN7 source; AIN7 is reserved for witness in normal operation, with calibration retained as a diagnostic mode.

## 5. Digital interconnect alternatives

### A. Direct single-ended SPI over a short board-to-board connection

Use the Teensy as SPI master and keep the ADCs on the pickup-side board. A local oscillator on the acquisition board supplies the ADC MCLK; a common SYNC/RESET signal establishes the sample epoch. A shared SPI bus would nominally need SCLK, MOSI, MISO, two chip selects, two DRDY returns, and SYNC/RESET, plus power and adequate ground returns. The shared-MISO arrangement is conditional on confirming the ADS131M08 DOUT high-impedance/CS behavior and the selected multi-device mode.

A 2×10 connector has enough raw contacts for eight single-ended signals plus one power rail and eleven ground/return contacts, so it is a possible direct-SPI connector form factor if the cable is short and the return assignment is verified. This is a separate acquisition-board-to-controller interface; the existing 2×10 sensor-strip connector is the analog sensor interface described in Section 3. An eight-pair differential SPI extension needs at least 16 signal contacts before power and returns, so it does not fit the same 2×10 connector with a defensible return plan.

**Advantages:** few added components; no local processor; straightforward reuse of the current Teensy frame parser and host/firmware architecture.

**Risks:** multiple fast single-ended signals cross the connector; connector pin budget and return paths become important; cable length and edge rate may cause ringing/crosstalk; shared-bus timing remains a constraint. This is only a candidate for a genuinely short, controlled board-to-board interconnect with a ground-reference plan and measured signal integrity. Do not assume it is suitable for an arbitrary pickup cable.

### B. Differential extension of the SPI/control signals

Use differential line drivers/receivers for the clock, data, chip-select, synchronization, and DRDY signals across the pickup-to-controller cable. A local MCLK source avoids sending the ADC master clock across the cable. With a shared SPI bus, a first-order signal inventory is five controller-to-pickup pairs (SCLK, MOSI, CS-A, CS-B, SYNC/RESET) and three pickup-to-controller pairs (MISO, DRDY-A, DRDY-B), if MISO sharing is supported. A separate MISO per ADC increases the return-pair count. Power and ground conductors are additional.

**Advantages:** improved common-mode noise rejection and controlled signaling over a longer cable; no local acquisition processor; keeps ADC frame decoding and timing policy in the Teensy.

**Risks:** eight or more differential pairs are a significant cable/connector and transceiver burden. The shared 16 MHz SPI bus is not a comfortable two-ADC target: the project timing study calculates 96.26% sample-period occupancy for two sequential 240-bit frames at 16 MHz. Two concurrent SPI peripherals at 16 MHz calculate 48.13% occupancy per critical path; a shared 25 MHz bus calculates 61.70% but 25 MHz is the ADC ceiling and has not been validated on the Teensy/board. Differential transceivers do not remove this acquisition scheduling problem.

The Teensy 4.0 has three SPI peripherals, but the current ADS131M08 uses SPI0 pins 10–13. The documented SPI1 MOSI/SCK pins 26/27 are underside pads and were deliberately avoided in the socketed-module design. A second independent bus is therefore not automatically available on the current controller connector: audit the actual SPI2 alternate pins, their accessibility, and conflicts with UI/auxiliary GPIO before relying on concurrent dual-SPI DMA.

This option is viable only after pin-budget, bus-timing, common-mode, termination, and cable tests. Do not select a transceiver or claim a maximum cable length from nominal data rate alone.

### C. Local acquisition bridge with one high-speed differential data link

A small local controller/bridge reads both ADS131M08 devices near the sensors and sends framed, timestamped sample data to the Teensy over one or a small number of differential serial lanes. The link must sustain at least the raw two-ADC payload of 1.92 MB/s (15.36 Mbit/s), with additional margin for framing, status, timestamps, and fault reporting. A practical target should be set only after encoding/overhead and worst-case buffering are specified; 25 Mbit/s is a mathematical floor, not a comfortable validated link budget.

**Advantages:** fewer cable pairs; clock/SPI activity remains local to the acquisition board; a serial link can be selected for the actual cable and connector.

**Risks:** adds a processor/bridge, firmware, power, boot/fault recovery, buffer management, sample timestamping, and another protocol to validate. It must not become an accidental DSP/FPGA project. The bridge needs deterministic dual-ADC acquisition and must expose dropped/duplicate/late-frame diagnostics. It also adds latency and a new firmware maintenance boundary.

This option becomes attractive if the cable pin budget makes direct differential SPI impractical. It is not the default until a connector/cable envelope is known.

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

1. **Mechanical/electrical boundary:** establish actual sensor-strip-to-controller distance, available pickup cavity/cover volume, cable type/length, and witness connector/coil location. Do not alter the sensor strip outline or sensor centres.
2. **Acquisition-board schematic concept:** create a separate board with two identical ADS131M08 devices, local clock/sync, seven string input networks, two independent ambient input networks, witness AIN7 path, local power conditioning, and test points. Keep all values provisional until the exact input model and layout are checked.
3. **Connector and link trade study:** derive pin count for direct SPI and differential SPI; check whether Teensy independent SPI buses are available alongside the existing UI/control pins. If the pin/cable budget fails, compare a local bridge/serializer. Do not commit to an arbitrary connector before this count.
4. **Simulation and SI plan:** extend the analog input/noise model for the pickup-side rail and ADC placement; create a digital-link timing/SI test fixture using the chosen cable and transceivers. Include ADC sample-epoch alignment and dropped/duplicate frame detection.
5. **CAD increment:** only after steps 1–4, add the acquisition board and revise the sensor-strip/controller connectors. Keep the existing controller and strip PCB placement studies intact until the new netlist, geometry, and validation evidence pass.
6. **Bench gate:** compare controller-side and pickup-side ADC noise with identical calibrated analog stimuli, both with Teensy/USB idle and with MCLK/SCLK/USB activity. Record input-referred noise, 50/60 Hz and harmonics, spectral spurs, inter-channel coherence, CRC/frame errors, DRDY jitter, sample slips, and worst-case transport/buffer utilization.

## 9. Acceptance gates before choosing the pickup-side design

- Measured cable length and mechanical fit are documented.
- The witness input has a physically coherent location and signal path.
- Both ADCs share a verified clock/sync/sample epoch and expose per-device DRDY/frame health.
- The chosen interconnect meets two-ADC throughput with margin and no dropped, duplicated, late, or CRC-invalid frames under worst-case DSP/UI/USB load.
- The power budget includes all nine sensors, both ADCs, analog buffers, digital PHY/bridge, cable drop, and regulator thermal limits.
- Analog and digital return paths are explicitly laid out; no arbitrary ground splits or long unreferenced high-speed lines.
- The new input path preserves the existing signal-processing sample cadence and known ADS131M08 filter delay, or documents and revalidates any change.
- CAD parity, ERC/DRC, analog simulations, link tests, and a physical A/B noise measurement pass before the old controller-side path is retired.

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
