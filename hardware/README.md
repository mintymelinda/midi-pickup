# Rev A Hardware Design Plan

**Status:** First-pass schematic and PCB architecture. This is a design baseline, not a released schematic, routed PCB, or validated magnetic design.

## Current architecture status — 2026-12-01

**This document's original sections describe the protected Rev A baseline.** Rev A still has one ADS131M08 on the controller, seven string inputs on AIN0–AIN6, and the two outer Hall sensors averaged onto AIN7 alongside the selectable witness/calibration path. Those existing PCB files and placements are unchanged.

The current target architecture study is [Design Note 019](design-notes/019-ads9308v8i-backside-placement.md) / [PR #72](https://github.com/mintymelinda/midi-pickup/pull/72): keep all nine Hall sensors and their exact 10.2 mm spacing on the existing sensor board, put one ADS9308V8I and its acquisition support components on the underside, and move the nine Hall AC-coupling/bias/anti-alias networks to the sensor board. The two outer sensors are digitized independently; the controller-side TRRS witness jack and its ESD/source-selection/VCM/calibration circuitry remain on the controller. The future controller revision would remove the existing ADS131M08 and its seven-string analog input conditioning—this is a replacement architecture, not an additional ADC.

The ADS9308V8I is still PREVIEW / ADVANCE INFORMATION. Its status-word frame length, orderability, 3D cavity clearance, magnetic coupling, routed signal integrity, and Teensy timing remain open. The candidate KiCad board is a placement/net-mapping study only, not a schematic-complete or fabrication-ready design. See the new [single-ADC placement study](kicad/ads9308v8i-sensor-acquisition-study.kicad_pcb).

## 1. Rev A design objective

Build one seven-string Hall pickup assembly with nine physical Hall sensors and a controller around:

- 9 × TI DRV5055A2 linear analog Hall sensors (DRV5055A2QDBZR, SOT-23-3): seven string sensors plus two outer ambient references.
- 1 × TI ADS131M08 simultaneous-sampling, 8-channel, 24-bit delta-sigma ADC.
- 1 × PJRC Teensy 4.0 for acquisition control, pitch tracking, and native USB MIDI.
- Seven independent string paths occupy ADS131M08 AIN0–AIN6. Two outer Hall sensors are averaged as one ambient reference on AIN7; AIN7 also retains the selectable calibration and TRRS witness sources. The native strip has nine physical sensors, and controller/strip connector pin 17 carries HALL_AMBIENT while pins 18–20 remain AGND. There is no eighth string channel.
- A provisional controller/ADC PCB with a 2×10 sensor-array interface. The Hall sensor strip can be a separate mechanically optimized board for the first layout, or be integrated later if the selected guitar geometry permits. All nine sensor centres use 10.2 mm pitch (81.6 mm outer span; 61.2 mm string span). The 95.55 × 20 mm pickup-sized outline and 89.5 mm mounting reference still require fit confirmation against the target guitar.

The DRV5055A2 is the selected first-pass sensor candidate. Its suitability in the final magnetic circuit remains an engineering assumption until the static field and vibration field at each die have been calculated.

## 2. Proposed schematic hierarchy

Use these schematic sheets (or equivalent hierarchical blocks):

1. **Power entry and rails** — USB 5 V input, analog 3.3 V regulator, local decoupling, power-good/test points.
2. **Sensor-array interface** — 2×10 connector carrying seven independent string Hall outputs, one resistor-averaged ambient output, interleaved AGND returns, and the 3.3 V sensor rail. The separate sensor strip carries nine DRV5055A2 devices, nine local bypass capacitors, and two matched 10 kΩ, 0.1% ambient averaging resistors. Nine centres use 10.2 mm pitch (81.6 mm outer span; 61.2 mm string span) within a 95.55 mm × 20 mm pickup-sized outline with 89.5 mm mounting-hole centres; guitar alignment and magnetic geometry remain to be validated.
3. **Analog signal conditioning** — seven matched channels, common-mode reference, configurable gain/filter footprints, ADC input protection.
4. **ADS131M08** — ADC, reference decoupling, clock, reset/sync, SPI, DRDY, channels 0–6 for strings and channel 8 for selectable diagnostics.
5. **Teensy 4.0 interface** — 3.3 V SPI logic, chip select, DRDY, reset/control, auxiliary source-select and jack-detect GPIO, enclosure-control GPIO/I²C, ground, and power.
6. **Connectors and mechanical** — Teensy headers/socket footprint, programming/USB access clearance, mounting holes, sensor/magnet alignment references, test points.

## 3. Power architecture

### First-pass power tree

USB 5 V (from the Teensy USB/VIN power domain) → dedicated low-noise 3.3 V LDO → analog 3.3 V rail for Hall sensors, ADC AVDD/DVDD, and analog conditioning.

The Teensy is powered through its normal USB connection. Its 3.3 V rail is not the source for the nine Hall sensors or the ADC analog supply in this first pass. The Teensy and ADC share a 3.3 V logic level and a common ground.

The selected LDO must have adequate input range, output current, dropout, stability with the chosen capacitors, noise, and thermal margin. Budget at least 36 mA for nine sensors at the DRV5055 worst-case 3.3 V supply current of 4 mA each, before ADC and amplifier loads. Verify total USB current and regulator dissipation in the power budget.

Place local bypass capacitors at every sensor and IC supply pin using the device datasheet recommendations. Keep the ADC reference decoupling network physically close to REFIN/REFOUT pins. Do not route sensor supply current through the ADC reference return path.

**Power safety:** Do not feed an external 5 V source into Teensy VIN while USB VUSB and VIN remain connected. This revision assumes USB powers the board; any external-power option must explicitly isolate USB power as PJRC documents.

## 4. Hall sensor channel

The sensor strip contains nine copies of this sensor circuit. The seven middle sensors feed the seven independent string channels; the two outer sensors feed a matched-resistor average on HALL_AMBIENT for the AIN7 reference path:

- Ux: DRV5055A2QDBZR.
- VCC: quiet analog 3.3 V.
- GND: analog ground return.
- OUT: dedicated channel signal.
- Local supply bypass capacitor at each sensor.
- Sensor output test point or accessible probe pad.
- Package rotation and sensing axis shown explicitly in the PCB footprint/assembly drawing.

The DRV5055 senses magnetic flux perpendicular to the top of the package. All nine packages must have the intended sensing axis and polarity; the outer pair must remain outside the string path and be oriented consistently. The PCB silkscreen and assembly drawing should identify string assignment and sensor orientation; do not rely on footprint pin numbering alone to communicate magnetic orientation.

At 3.3 V, the A2 nominal sensitivity is 30 mV/mT and the linear magnetic range is ±44 mT. The output's nominal zero-field level is VCC/2. The operating point must include the permanent-magnet bias field plus the full vibration excursion and tolerance. Do not select magnet strength or sensor spacing from the nominal sensitivity alone.

## 5. Common-mode and ADC input concept

The first direct-DC input idea (Hall output on AINxP, AINxN at ground) is invalid: at PGA gain 1 the ADS131M08 internal-reference differential range is ±1.2 V, while the Hall sensor's nominal zero-field output is 1.65 V. The pin voltage is legal, but the differential voltage is not.

The Rev A circuit candidate now uses AC coupling and a buffered common-mode rail:

- Generate VCM_1V65 with a 10 kΩ / 10 kΩ divider from the dedicated analog 3.3 V rail.
- Filter the divider node with 10 µF + 100 nF to AGND.
- Buffer it with TI OPA320AIDBVR in unity gain.
- Isolate the buffer from the VCM reservoir capacitor with 15 Ω; place 10 µF from VCM_1V65 to AGND after this resistor.
- AC-couple each Hall output through a non-polar 1.0 µF capacitor.
- Return each post-coupling node to VCM_1V65 through 1.0 MΩ.
- Use 1.0 kΩ in each ADC input leg and a 10 nF C0G capacitor directly across the differential input pair.

The ADS131M08 datasheet's Figure 9-1 explicitly recommends 1 kΩ in each input leg and 10 nF across the pair for CLKIN frequencies from 2 MHz to 8.2 MHz. TI also recommends C0G capacitors on analog inputs. The differential RC corner is approximately 7.96 kHz.

At 8.192 MHz CLKIN in high-resolution mode, f_MOD is 4.096 MHz and the gain-1/2/4 differential input impedance is 330 kΩ. Including the two 1 kΩ input resistors, the AC-coupling resistance is approximately 1 MΩ || 332 kΩ = 249 kΩ. With a nominal 1.0 µF coupling capacitor, the estimated high-pass corner is approximately 0.64 Hz and the five-time-constant startup settling interval is approximately 1.25 s.

Start with PGA gain 1. The Hall signal amplitude, sensor noise, magnetic bias excursion, and ADC headroom must be calculated before increasing gain. Both ADC input pins sit nominally near 1.65 V common mode, within the recommended absolute input range at gains 1–4 with AVDD = 3.3 V.

Use the ADS131M08 internal 1.2 V reference initially. REFIN is left unconnected; datasheet revision B removed the previous recommendation for a REFIN decoupling capacitor. If current-detect mode is enabled later, TI prohibits capacitance on REFIN.

The complete VCM and input-network decision, calculations, and selected component candidates are recorded in [design note 002](design-notes/002-vcm-and-input-network.md). This remains a first-pass design pending KiCad ERC, full noise/headroom calculations, and later bench validation. The initial +3V3_A current and ADS131M08 acquisition timing calculations are recorded in [design note 006](design-notes/006-power-and-acquisition-budget.md); the Teensy MCLK1 and SPI0 DMA implementation is documented in [design notes 007](design-notes/007-teensy4-mclk.md) and [008](design-notes/008-teensy4-spi-dma.md). The 32 kSPS ADC power and physical timing still require measurement.

The three-source AIN7 path is captured in [design note 016](design-notes/016-nine-sensor-ambient-reference.md), which extends [design note 005](design-notes/005-channel-8-diagnostics.md) without removing its calibration or witness functionality. U4 retains calibration-versus-witness selection; new U6 selects that differential pair or the averaged outer-sensor signal referenced to VCM_1V65. J3.13 (Teensy pin 14/A0) controls the active-low ambient selection; J3.10 remains AUX_SOURCE_SEL. R215/R216 pull both controls high during reset, and firmware initializes both high before ADC startup.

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
- Use all eight differential input pairs as documented; channels 0–6 connect to the seven strings and channel 7 (AIN7) selects the averaged outer-sensor ambient reference, calibration stimulus, or external witness coil.
- Use the internal 1.2 V reference for the first revision unless the noise/reference budget demonstrates a need for an external reference.
- Provide a stable clock source selected from the ADS131M08 datasheet timing requirements. Place the clock close to the ADC and keep its route short.
- Route SCLK, MOSI/DIN, MISO/DOUT, CS, DRDY, RESET/SYNC between ADC and Teensy.
- DRDY should have a dedicated Teensy interrupt-capable input.
- Provide 10 kΩ pull-ups from active-low SYNC/RESET and CS to the 3.3 V ADC logic rail so the ADC is released from reset and deselected during Teensy startup.
- Keep SPI routes away from Hall output and ADC input traces. Add series damping footprints on fast digital outputs if signal-integrity review indicates they are needed.
- Provide accessible ADC reset, DRDY, SPI, reference, and analog test points.

At 32 kSPS/channel, all eight simultaneous channels produce **256,000 channel samples/second** (224,000 string samples plus 32,000 diagnostic samples). The SPI frame rate is 32,000 frames/second; size the SPI clock and DMA/buffer implementation for the complete eight-channel ADC frame, status/CRC configuration, and processing margin.

## 8. Teensy interface

Use a socket/header arrangement for a Teensy 4.0 module rather than embedding the MCU in the first custom PCB. This keeps the complex USB-capable MCU replaceable and reduces first-revision assembly risk. The 4.0 retains the i.MX RT1062 Cortex-M7 at 600 MHz and 1 MB RAM, with 2 MB flash; the project does not need the 4.1's onboard Ethernet or microSD socket.

The schematic must show:

- 3.3 V logic compatibility.
- SPI signals and chip select.
- DRDY interrupt input.
- ADC reset/sync control.
- Shared ground.
- USB connector access and mechanical keep-out.
- No 5 V signal presented to Teensy GPIO; Teensy 4.0 pins are not 5 V tolerant.

Reserve optional pads for a future hardware trigger/debug signal, but do not add unnecessary user controls to Rev A.

## 9. PCB placement and routing plan

### Functional zones

1. **Sensor interface edge:** place the 2×10 sensor-array connector at the analog-board edge. The separate nine-sensor strip uses fixed 10.2 mm pitch: seven middle string sensors span 61.2 mm, and two outer ambient sensors extend the total span to 81.6 mm. The pickup-sized outline, string alignment, and magnetic structures remain to be validated against the target guitar.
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
| MCU | PJRC Teensy 4.0 module | Selected |
| Analog 3.3 V regulator | TI TPS7A2033PDBVR, SOT-23-5, 300 mA | Selected candidate; power/thermal review pending |
| Common-mode buffer | TI OPA320AIDBVR, SOT-23-5 | Selected candidate; VCM stability/noise review pending |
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

- All seven string channels have identical, documented signal conditioning; ADC AIN7 selects the averaged ambient reference, calibration stimulus, or external witness coil.
- Sensor supply, ADC supply/reference, and Teensy logic levels are compatible.
- No ADC or Teensy pin exceeds documented absolute maximum or common-mode limits.
- All eight ADC channels sample simultaneously: seven dedicated string channels plus the selectable ambient/calibration/witness channel. The Rev A controller schematic captures the cascaded calibration/witness and ambient selectors on AIN7.
- SPI bandwidth and Teensy buffering have calculated margin at 32 kSPS.
- ADC reference, clock, decoupling, and ground layout follow datasheet guidance.
- Hall sensor orientation and mechanical datums are unambiguous in PCB and assembly documentation.
- Magnetic field and crosstalk calculations show margin to DRV5055A2 limits; the 20 dB adjacent-string rejection remains a design target, not a guaranteed result.
- Schematic ERC and PCB DRC pass, and fabrication/assembly outputs match the reviewed revision.

## References

- [TI DRV5055 datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf)
- [TI DRV5055A2QDBZR product page](https://www.ti.com/product/DRV5055/part-details/DRV5055A2QDBZR)
- [TI ADS131M08 product page and datasheet](https://www.ti.com/product/ADS131M08)
- [PJRC Teensy 4.0](https://www.pjrc.com/store/teensy40.html)
- [PJRC Teensy schematic diagrams](https://www.pjrc.com/teensy/schematic.html)

## 13. KiCad Rev A controller project

The first component-level schematic and controller-board placement are now in [hardware/kicad](kicad/README.md):

- [KiCad project](kicad/rev-a-controller.kicad_pro)
- [Controller schematic](kicad/rev-a-controller.kicad_sch)
- [Controller PCB placement](kicad/rev-a-controller.kicad_pcb)
- [Nine-sensor strip schematic](kicad/rev-a-sensor-strip.kicad_sch)

The controller PCB is a provisional 184 mm × 104 mm placement/connectivity study with 110 footprints and 82 connected schematic nets; it has no copper tracks and is not fabrication-ready. The separate native Hall sensor-strip PCB is a 95.55 mm × 20 mm placement with nine DRV5055A2 footprints, nine 100 nF bypass capacitors, two matched ambient averaging resistors, and its 2×10 connector (23 footprints total). The nine sensor centres are fixed at 10.2 mm pitch (81.6 mm outer span; 61.2 mm string span) and the board has two 3.2 mm NPTH mounting holes on 89.5 mm centres. Both boards remain unrouted. Connector pin 17 carries HALL_AMBIENT and pins 18–20 remain AGND. ADS131M08 AIN7 selects ambient, calibration, or witness. See the KiCad README for connector pinout, controller mapping and validation status.


## 14. Automated engineering workflow

The KiCad 9 GitHub Actions workflow runs ERC on both schematics and DRC with schematic parity on both the controller and native sensor-strip PCBs inside the official KiCad container. Its first recorded run completed successfully, demonstrating that the container can load the current CAD inputs and execute the configured checks. A successful workflow run is not a claim of zero ERC/DRC findings, a routed board, or fabrication readiness.

The current workflow is an execution/reporting baseline. The PCB is intentionally unrouted, so expected DRC connectivity findings must be reviewed separately from actual rule violations. The workflow is intended to evolve through the stages in the [hardware development roadmap](../docs/hardware-development-roadmap.md): report inspection and artifact verification, CAD/netlist invariants, circuit simulation, firmware and synthetic-signal tests, mechanical CAD, and finally controlled manufacturing exports.

Reports are configured for upload by the workflow. Confirm that the artifact is actually downloadable from the run before relying on retention as an established capability; the first run's artifact listing was empty through the available artifact query.


## Auxiliary channel and enclosure controls

The next schematic revision will replace the currently grounded spare ADC channel with a symmetric differential input and break-before-make source selector. The selector chooses either a buffered/current-limited internal calibration stimulus or a detachable passive witness coil on a project-specific TRRS jack. Tip/Ring 1 carry the floating differential coil pair, Ring 2 is module identification, and Sleeve is the cable shield. An independent jack-detect contact requests witness mode; no module selects calibration mode. Two push encoders and an OLED provide the enclosure interface. See [design note 003](design-notes/003-auxiliary-channel-and-controls.md) for the pinout, state machine, circuit constraints, placement experiment, and synthetic validation plan.

**CAD status:** the Rev A KiCad controller and sensor-strip schematics capture the nine-sensor array, matched ambient averaging network, three-source AIN7 selector, TRRS witness path, OLED, and encoders. The boards remain unrouted placement studies; no fabrication readiness or bench validation is implied.


## 15. Controller selection update: Teensy 4.0

The protected Rev A controller CAD uses a Teensy 4.0 with an ADS131M08 and seven independent string channels. The current target architecture study (PR #72 / Design Note 019) evaluates replacing that controller-side ADC with one ADS9308V8I mounted on the underside of the existing sensor PCB. The future controller revision would retain the TRRS witness front end, ESD, source selection, VCM, and calibration driver, but remove the ADS131M08 and its seven-string analog conditioning. No Rev A controller or sensor-strip CAD has been modified by the study. The 4.0 retains the same i.MX RT1062 Cortex-M7 at 600 MHz and 1 MB RAM; its 2 MB flash is sufficient for the current firmware direction, and the design has no requirement for onboard Ethernet or a microSD socket.

### Rev B CAD-assigned ADC interface

The controller CAD assigns the accessible primary SPI port rather than SPI1: pin 10 CS, pin 11 MOSI, pin 12 MISO, and pin 13 SCK. This avoids relying on SPI1 MOSI1 pin 26 and SCK1 pin 27, which are underside pads on Teensy 4.0. Keep pin 23 (MCLK1) for the ADC clock output, pin 2 for DRDY, and pin 3 for RESET/SYNC. Confirm pin mux, clock generation, SPI timing, and DMA behavior in firmware before activating hardware acquisition.

| Function | Teensy 4.0 pin |
|---|---:|
| ADC CS | 10 |
| ADC MOSI | 11 |
| ADC MISO | 12 |
| ADC SCK | 13 |
| ADC DRDY | 2 |
| ADC RESET/SYNC | 3 |
| ADC CLKIN / MCLK1 | 23 |

### Teensy 4.0 CAD migration status

The controller schematic and PCB now use two 1×14 socket rows for Teensy 4.0. The ADC nets are assigned to SPI0 pins 10–13; MCLK1, DRDY, and RESET/SYNC remain on pins 23, 2, and 3. The KiCad netlist checker now verifies the connector footprints and exact signal-to-pad mapping and includes mutations for swapped SPI pins and legacy 1×24 footprints. The PCB remains an unrouted placement study; the CAD migration does not establish mechanical fit, signal integrity, or fabrication readiness.

Implementation detail and acceptance criteria are recorded in [design note 004 — Teensy 4.0 controller selection](design-notes/004-teensy-40-controller.md). PJRC references: [Teensy 4.0 product/specifications and pinout](https://www.pjrc.com/store/teensy40.html), [official Teensy pinout reference](https://www.pjrc.com/teensy/pinout.html).


The ADS131M08 32 kSPS MODE/CLOCK register setup, reset-ready handshake, readback, SYNC, and settling sequence are documented in [design note 009](design-notes/009-ads131m08-register-startup.md).
\nThe output CRC contract and validation implementation are documented in [design note 010](design-notes/010-output-crc-validation.md).\n

## 16. Native Hall sensor-strip PCB and Nu input compatibility

A separate native Hall sensor-strip PCB placement study is now present at [hardware/kicad/rev-a-sensor-strip.kicad_pcb](kicad/rev-a-sensor-strip.kicad_pcb). It places nine DRV5055A2 footprints, nine local 100 nF bypass capacitors, two matched 10 kΩ, 0.1% ambient averaging resistors, and the inexpensive 2×10 sensor-array connector. Nine sensor centres are fixed at 10.2 mm pitch (81.6 mm outer span; 61.2 mm middle-seven string span). The pickup-sized reference outline is 95.55 mm × 20 mm, with two 3.2 mm non-plated mounting holes on 89.5 mm centres for common #3-48 or M3 pickup hardware. This is a conventional seven-string humbucker mounting reference, not guaranteed universal drop-in compatibility; verify the intended guitar cavity and hardware. The board has no copper routing and is not fabrication-ready; sensing orientation, magnet arrangement, connector mechanics and strain relief remain open.

The Rev A product architecture now separates the native pickup interface from Nu compatibility. The native Hall board keeps its low-cost 2×10 connector. The controller is planned to receive an optional 19-pin Nexus-GK-compatible cable interface for users who already have a compatible Nu Multi installation/cable. Cycfi's Nu source repository and internal-breakout schematic show single-ended audio outputs referenced to common ground, so no additional differential receiver bank is currently indicated. The published 19-pin assignment is documented in [design note 015](design-notes/015-rev-a-dual-input-and-native-pickup-pcb.md); it must not be confused with an unverified Nu Multi 7 internal connector pinout. No 19-pin power is enabled until the exact harness, adapter revision and electrical limits are confirmed.


## Native Hall pickup mounting reference

The nine-sensor strip is mechanically referenced to a standard 7-string humbucker envelope: 95.55 mm overall width, 89.5 mm nominal mounting-screw centres, and a 20 mm board depth. Two 3.2 mm non-plated clearance holes accept #3-48 or M3 pickup hardware. All nine Hall sensors remain at 10.2 mm pitch; the middle seven serve the strings and the two outer sensors provide the ambient reference. Manufacturer screw spans vary slightly, so the interface is a cross-vendor reference rather than guaranteed universal fit; check the intended instrument cavity and mounting hardware before fabrication.


## 17. Pickup-side ADC architecture review

[Design Note 018](design-notes/018-pickup-side-adc-architecture.md) now studies a **single two-sided sensor/acquisition PCB**: preserve the existing 95.55 × 20 mm sensor-board outline, nine Hall sensors, exact 10.2 mm pitch, mounting holes, and top-side sensor placement; evaluate low-profile ADC and analog-conditioning components on the underside. There is no second pickup-side board in the revised concept. Backside placement remains subject to mechanical clearance, magnetic coupling, current-loop, thermal, and solder-access review.

The ADC investigation is reopened around one 16-channel simultaneous-sampling device to reduce SPI load. ADS131M08 is eight-channel; TI ADS9308V8I is a 16-channel, 24-bit, 125 kSPS candidate with eight voltage-sense and eight current-sense inputs, currently marked PREVIEW / ADVANCE INFORMATION. A possible mapping uses seven current-sense PGAs for the string Hall signals (subject to differential-range, common-mode, source-impedance and noise validation) and voltage-sense inputs for two ambient channels plus witness. The part supports 1/2/4/8-lane serial data output; multi-lane capture feasibility on Teensy 4.0 must be proven before design-in. Compare its suitability and orderability against TI ADS9324 (16-channel, 16-bit) and the existing ADS131M08 baseline. The raw payload for sixteen 24-bit channels at 32 kSPS is 12.288 Mbit/s before status/CRC/framing, identical to two eight-channel 24-bit ADCs. A single device reduces duplicated frame overhead and can use multi-lane output; it does not reduce the raw sample payload.

The witness TRRS jack, ESD, source selection, and calibration driver remain on the controller. The architecture must explicitly return a conditioned differential analog witness pair to the pickup-side ADC or retain a separate controller-side witness conversion path. The digital link should use a compact keyed connector where practical; 8P8C/RJ45 remains an option only with a complete pair, power, return, transceiver, termination, and ESD assignment.

The separate [Design Note 019](design-notes/019-ads9308v8i-backside-placement.md) and [placement-only KiCad candidate](kicad/ads9308v8i-sensor-acquisition-study.kicad_pcb) now implement the first underside placement study. The candidate uses one ADS9308V8I on the back of the existing sensor PCB, retains the controller-side TRRS witness jack, and proposes a 2×8 1.27 mm connector. The study maps seven string channels to current-sense inputs, two outer Hall references and the witness pair to voltage-sense inputs, and uses one-lane SDOUT at 32 kSPS. The raw 16×24-bit payload remains 12.288 Mbit/s; the conservative 512-clock frame occupies 65.54% at 25 MHz, 40.96% at 40 MHz, and 20.48% at 80 MHz. At 25 MHz this is slightly more bus occupancy than the theoretical dual-ADS131M08 frame at its 25 MHz ceiling (~61.4%); a genuine occupancy win requires a validated clock above ~26.7 MHz or a multi-lane output implementation. The preferred 40 MHz SPI0 target is not yet measured on the Teensy/board. The original Rev A controller and sensor-strip placement files remain unchanged. The candidate board is unrouted and not for fabrication; the remaining gates are input-filter schematic/routing, 3D cavity fit, magnetic coupling/noise tests, TI lifecycle confirmation, and Teensy timing validation.
