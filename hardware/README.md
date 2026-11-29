# Rev A Hardware Design Plan

**Status:** First-pass schematic and PCB architecture. This is a design baseline, not a released schematic, routed PCB, or validated magnetic design.

## 1. Design objective

Build one seven-string Hall pickup assembly and controller around:

- 7 × TI DRV5055A2 linear analog Hall sensors (DRV5055A2QDBZR, SOT-23-3).
- 1 × TI ADS131M08 simultaneous-sampling, 8-channel, 24-bit delta-sigma ADC.
- 1 × PJRC Teensy 4.1 for acquisition control, pitch tracking, and native USB MIDI.
- Seven independent signal paths; ADC channel 8 is reserved for future use (not tied to a string).
- A single PCB carrying the sensors, analog front end, ADC, power conditioning, and Teensy connections. The exact board outline and mechanical mounting pattern depend on the selected seven-string guitar.

The DRV5055A2 is the selected first-pass sensor candidate. Its suitability in the final magnetic circuit remains an engineering assumption until the static field and vibration field at each die have been calculated.

## 2. Proposed schematic hierarchy

Use these schematic sheets (or equivalent hierarchical blocks):

1. **Power entry and rails** — USB 5 V input, analog 3.3 V regulator, local decoupling, power-good/test points.
2. **Hall sensor array** — seven DRV5055A2 devices, sensor decoupling, orientation and channel labels.
3. **Analog signal conditioning** — seven matched channels, common-mode reference, configurable gain/filter footprints, ADC input protection.
4. **ADS131M08** — ADC, reference decoupling, clock, reset/sync, SPI, DRDY, channel 8 spare.
5. **Teensy 4.1 interface** — 3.3 V SPI logic, chip select, DRDY, reset/control, ground, and power.
6. **Connectors and mechanical** — Teensy headers/socket footprint, programming/USB access clearance, mounting holes, sensor/magnet alignment references, test points.

## 3. Power architecture

### First-pass power tree

USB 5 V (from the Teensy USB/VIN power domain) → dedicated low-noise 3.3 V LDO → analog 3.3 V rail for Hall sensors, ADC AVDD/DVDD, and analog conditioning.

The Teensy is powered through its normal USB connection. Its 3.3 V rail is not the source for the seven Hall sensors or the ADC analog supply in this first pass. The Teensy and ADC share a 3.3 V logic level and a common ground.

The selected LDO must have adequate input range, output current, dropout, stability with the chosen capacitors, noise, and thermal margin. Budget at least 28 mA for seven sensors at the DRV5055 worst-case 3.3 V supply current of 4 mA each, before ADC and amplifier loads. Verify total USB current and regulator dissipation in the power budget.

Place local bypass capacitors at every sensor and IC supply pin using the device datasheet recommendations. Keep the ADC reference decoupling network physically close to REFIN/REFOUT pins. Do not route sensor supply current through the ADC reference return path.

**Power safety:** Do not feed an external 5 V source into Teensy VIN while USB VUSB and VIN remain connected. This revision assumes USB powers the board; any external-power option must explicitly isolate USB power as PJRC documents.

## 4. Hall sensor channel

Repeat this channel seven times:

- Ux: DRV5055A2QDBZR.
- VCC: quiet analog 3.3 V.
- GND: analog ground return.
- OUT: dedicated channel signal.
- Local supply bypass capacitor at each sensor.
- Sensor output test point or accessible probe pad.
- Package rotation and sensing axis shown explicitly in the PCB footprint/assembly drawing.

The DRV5055 senses magnetic flux perpendicular to the top of the package. All seven packages must have the intended sensing axis and polarity. The PCB silkscreen and assembly drawing should identify string assignment and sensor orientation; do not rely on footprint pin numbering alone to communicate magnetic orientation.

At 3.3 V, the A2 nominal sensitivity is 30 mV/mT and the linear magnetic range is ±44 mT. The output's nominal zero-field level is VCC/2. The operating point must include the permanent-magnet bias field plus the full vibration excursion and tolerance. Do not select magnet strength or sensor spacing from the nominal sensitivity alone.

## 5. Common-mode and ADC input concept

The ADS131M08 accepts differential inputs. The first-pass channel concept is to preserve the Hall sensor's DC level and measure its variation differentially:

- AINxP receives the conditioned Hall output, nominally centered near 1.65 V.
- AINxN receives a quiet 1.65 V common-mode reference.
- The differential signal is therefore approximately zero at the sensor's zero-field point, while the Hall-induced AC variation appears as the ADC differential input.
- Generate the common-mode reference from the same analog 3.3 V rail as the sensors, using a low-noise divider and buffer or equivalent low-impedance reference network. This makes the midpoint track the ratiometric sensor supply.
- Give each ADC negative input its own isolation resistor/decoupling footprint so channel return currents do not share narrow traces.

This is a proposed topology, not a final pin-level schematic. Confirm ADS131M08 input common-mode, absolute input voltage, PGA, and input-current limits for the selected gain and clock configuration. Confirm the DRV5055 output can drive the chosen filter and ADC network without instability or excess distortion.

### Gain strategy

Start with the ADS131M08 PGA at gain 1 for initial bring-up. The ADC full-scale differential input is ±1.2 V with the internal 1.2 V reference at gain 1; higher PGA gains reduce this range by the gain factor. The Hall signal is expected to be much smaller, so higher gain may ultimately be useful, but it must be selected from calculated magnetic modulation and measured noise/headroom. Leave the per-channel PGA independently configurable in firmware.

Do not add a fixed high-gain amplifier before the ADC until the magnetic operating point and expected vibration amplitude are bounded. The ADC's integrated PGA provides a low-risk first gain adjustment.

## 6. Filtering and protection

Each of the seven channels needs matched analog bandwidth and anti-alias conditioning. The DRV5055 has a nominal 20 kHz sensing bandwidth; the ADC target output rate is 32 kSPS/channel.

First-pass provision:

- Matched per-channel input series-resistor and capacitor footprints.
- A configurable low-pass network referenced to the 1.65 V common-mode node.
- Optional second filter stage footprints so the cutoff/order can be changed without redesigning the board.
- Low-capacitance input protection only if the final connector/exposure requires it; avoid high-capacitance clamps directly on the sensor output.
- Probe points before and after the conditioning network.

Choose filter values after checking the useful string/harmonic bandwidth, ADS131M08 modulator/decimation response, and alias rejection. Do not equate 32 kSPS output rate with a simple Nyquist-limited SAR ADC; the ADS131M08 is oversampling delta-sigma, and its digital filter response and group delay must be included in the signal-chain model. Keep analog filtering identical across all seven channels.

## 7. ADC and digital interface

- U_ADC: ADS131M08. Prefer the TQFP package for the first PCB unless board-area constraints clearly justify WQFN.
- Use all eight differential input pairs as documented; seven are connected to sensors, channel 8 remains spare and is not silently tied to a sensor.
- Use the internal 1.2 V reference for the first revision unless the noise/reference budget demonstrates a need for an external reference.
- Provide a stable clock source selected from the ADS131M08 datasheet timing requirements. Place the clock close to the ADC and keep its route short.
- Route SCLK, MOSI/DIN, MISO/DOUT, CS, DRDY, RESET/SYNC between ADC and Teensy.
- DRDY should have a dedicated Teensy interrupt-capable input.
- Keep SPI routes away from Hall output and ADC input traces. Add series damping footprints on fast digital outputs if signal-integrity review indicates they are needed.
- Provide accessible ADC reset, DRDY, SPI, reference, and analog test points.

At 32 kSPS/channel, seven active channels produce **224,000 channel samples/second**. The SPI frame rate is 32,000 frames/second; size the SPI clock and DMA/buffer implementation for the complete ADC frame, status/CRC configuration, and processing margin.

## 8. Teensy interface

Use a socket/header arrangement for a Teensy 4.1 module rather than embedding the MCU in the first custom PCB. This keeps the complex USB-capable MCU replaceable and reduces first-revision assembly risk.

The schematic must show:

- 3.3 V logic compatibility.
- SPI signals and chip select.
- DRDY interrupt input.
- ADC reset/sync control.
- Shared ground.
- USB connector access and mechanical keep-out.
- No 5 V signal presented to Teensy GPIO; Teensy 4.1 pins are not 5 V tolerant.

Reserve optional pads for a future hardware trigger/debug signal, but do not add unnecessary user controls to Rev A.

## 9. PCB placement and routing plan

### Functional zones

1. **Sensor edge:** seven Hall sensors placed on the string centerlines and oriented to the required sensing axis. Keep each sensor close to its magnetic pole/return structure. Use a mechanically controlled sensor-to-string and sensor-to-magnet stack-up.
2. **Analog zone:** analog conditioning immediately behind the sensor row. Keep Hall outputs short, matched, and away from USB, SPI, clock, and regulator switching/noise sources.
3. **ADC zone:** place the ADS131M08 adjacent to the analog conditioning. Keep differential input pairs short and symmetric. Put reference and supply decoupling directly at the relevant pins.
4. **Digital zone:** place Teensy headers and SPI routing on the opposite side of the ADC where practical. Keep the ADC clock and SPI away from sensor inputs.
5. **Power zone:** put the LDO near the power entry, with separate quiet branches for sensors/analog and ADC/digital supply pins as recommended by the device datasheets.

### Grounding

Use a continuous ground reference plane rather than splitting the plane into arbitrary analog and digital islands. Control current paths by placement and routing: keep USB/MCU return currents out of the sensor/ADC input area, join power returns deliberately, and avoid routing digital traces under the Hall sensors or high-impedance analog input nodes. Follow the ADS131M08 layout guidance for AGND/DGND connections.

### Mechanical constraints

- Sensor centerlines must come from the actual target seven-string guitar's string spacing and pickup envelope.
- Keep magnet/pole structures mechanically independent of solder joints; the PCB must not be used as the only structural support for magnetic parts.
- Provide repeatable datum edges and mounting holes so the board cannot shift relative to the strings.
- Provide height adjustment at the assembly level.
- Verify fretboard radius, string excursion, polepiece clearance, pickup ring/guard dimensions, and cable exit before fixing the outline.
- Reserve clearance for the SOT-23 package, magnet hardware, string motion, and assembly tooling.

A generic seven-string board outline must not be presented as universal. If the final target instrument dimensions are unknown, design the electronics as a repeatable sensor row plus a controller/ADC board joined by a connector or flexible interconnect; finalize the mechanical outline only after the target envelope is selected.

## 10. Initial component candidates

| Function | First-pass selection | Status |
|---|---|---|
| Hall sensors | 7 × DRV5055A2QDBZR | Selected candidate; magnetic operating point unverified |
| ADC | ADS131M08, TQFP package | Selected |
| MCU | PJRC Teensy 4.1 module | Selected |
| Analog 3.3 V regulator | Low-noise 3.3 V LDO sized for sensor + ADC + AFE load | Part not selected |
| Common-mode buffer | Low-noise rail-to-rail buffer suitable for 3.3 V | Part not selected |
| Per-channel amplifier | Initially use ADC PGA; footprints for optional external gain/filter stage | Part not selected |
| Clock | ADS131M08-compliant clock source | Part not selected |
| Connectors | Teensy headers plus sensor/assembly connector as needed | Part not selected |

Do not carry MCP6004 forward as an assumed selection. The first pass should avoid unnecessary op-amp stages; add external gain only if the sensor signal/noise calculation requires it.

## 11. Design calculations required before schematic release

These are desk-design tasks, not reasons to wait for a physical test fixture:

1. Calculate static magnetic flux density at each Hall die, including magnet tolerances and all seven strings.
2. Estimate the field change at the sensor for the assigned string's expected displacement; calculate adjacent-string coupling using the same geometry.
3. Check DRV5055A2 linear range and output swing over bias field, vibration, temperature, and supply tolerance.
4. Calculate expected sensor output amplitude, sensor noise, analog noise, ADC input range, and useful PGA gain.
5. Confirm ADC input common-mode and absolute limits for the proposed 1.65 V differential topology.
6. Select analog low-pass topology/cutoff from string/harmonic bandwidth and ADS131M08 digital filter response.
7. Calculate ADC clock, output data rate, filter group delay, SPI frame size, and Teensy DMA budget.
8. Complete USB power budget, LDO dissipation, decoupling, and ground-return review.
9. Define the actual seven-string mechanical envelope and sensor centerline coordinates.
10. Produce schematic, ERC review, PCB placement/routing, DRC review, fabrication outputs, and assembly drawing.

## 12. First-revision acceptance criteria

Before fabrication files are considered release-ready:

- All seven sensor channels have identical, documented signal conditioning.
- Sensor supply, ADC supply/reference, and Teensy logic levels are compatible.
- No ADC or Teensy pin exceeds documented absolute maximum or common-mode limits.
- All seven ADC channels sample simultaneously; channel 8 is available for expansion/diagnostics.
- SPI bandwidth and Teensy buffering have calculated margin at 32 kSPS.
- ADC reference, clock, decoupling, and ground layout follow datasheet guidance.
- Hall sensor orientation and mechanical datums are unambiguous in PCB and assembly documentation.
- Magnetic field and crosstalk calculations show margin to DRV5055A2 limits; the 20 dB adjacent-string rejection remains a design target, not a guaranteed result.
- Schematic ERC and PCB DRC pass, and fabrication/assembly outputs match the reviewed revision.

## References

- [TI DRV5055 datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf)
- [TI DRV5055A2QDBZR product page](https://www.ti.com/product/DRV5055/part-details/DRV5055A2QDBZR)
- [TI ADS131M08 product page and datasheet](https://www.ti.com/product/ADS131M08)
- [PJRC Teensy 4.1](https://www.pjrc.com/store/teensy41.html)
- [PJRC Teensy schematic diagrams](https://www.pjrc.com/teensy/schematic.html)
