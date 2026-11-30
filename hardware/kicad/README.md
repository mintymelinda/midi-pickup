> **Controller migration:** The controller schematic and PCB socket footprints now target Teensy 4.0. J2/J3 are 1×14 socket rows; the ADC bus uses SPI0 pins 10–13, with MCLK1/DRDY/RESET on pins 23/2/3. The board is still a provisional, unrouted placement study and is not fabrication-ready.

# Rev A controller KiCad project

**Project:** Rev A controller / ADC board  
**CAD target:** KiCad 9.x  
**Status:** Teensy 4.0 controller schematic and 1×14 socket footprints captured. The controller PCB remains unrouted and is not fabrication-ready; the channel-8/UI component footprints are now placed, including the selected six-contact TRRS jack and two ESD devices. Mechanical fit, connector orientation, and pin mapping still require review against the exact module and socket parts.

## Files

- [rev-a-controller.kicad_pro](rev-a-controller.kicad_pro) — project settings.
- [rev-a-controller.kicad_sch](rev-a-controller.kicad_sch) — component-level controller/ADC schematic.
- [rev-a-controller.kicad_pcb](rev-a-controller.kicad_pcb) — placement study with 106 footprints and 76 connected schematic nets; no copper tracks yet.
- [rev-a-sensor-strip.kicad_sch](rev-a-sensor-strip.kicad_sch) — seven DRV5055A2 sensors, seven local bypass capacitors, and the matching 2×10 sensor-array pinout.
- [rev-a-sensor-strip.kicad_pro](rev-a-sensor-strip.kicad_pro) — sensor-strip schematic project settings.
- [fp-lib-table](fp-lib-table) — project-local footprint library registration.
- [MIDI_Pickup.pretty/PinSocket_2x10_P2.54mm.kicad_mod](MIDI_Pickup.pretty/PinSocket_2x10_P2.54mm.kicad_mod) — project-local sensor-array connector footprint.

The schematic embeds its custom symbol definitions. Standard passive, SOT-23-5, LQFP-32, and Teensy socket footprints use the standard KiCad footprint libraries. J1 uses the project-local footprint so its pin-1 orientation matches the schematic.

## Electrical design captured

### Power

- Teensy 4.0 VIN 5 V feeds a TI TPS7A2033PDBVR 3.3 V LDO.
- The LDO's 3.3 V rail supplies the seven Hall sensors (through J1), ADS131M08 AVDD/DVDD, and OPA320.
- The Teensy's own 3.3 V output is not used to power the sensors.
- LDO input/output capacitors are 2.2 µF X7R (0805) and 10 µF X7R (1206) respectively, to retain margin after DC-bias derating.

### VCM

- 10 kΩ / 10 kΩ divider from +3V3_A to VCM_DIV.
- 10 µF X7R (1206) + 100 nF divider filtering.
- TI OPA320AIDBVR unity-gain buffer.
- 15 Ω output isolation resistor.
- 10 µF X7R (1206) reservoir capacitor after the isolation resistor.
- The buffer feedback is taken before the 15 Ω resistor.

### Seven independent analog channels

Each channel has:

1. 1.0 µF non-polar X7R AC-coupling capacitor (0805 footprint; effective capacitance under DC bias still needs supplier-curve review).
2. 1.0 MΩ bias resistor to VCM_1V65.
3. 1.0 kΩ series resistor to AINxP.
4. 1.0 kΩ series resistor from VCM_1V65 to AINxN.
5. 10 nF C0G differential capacitor directly across AINxP/AINxN.

The 1 kΩ / 1 kΩ / 10 nF network follows TI ADS131M08 datasheet Figure 9-1. At 8.192 MHz CLKIN in high-resolution mode, the nominal 330 kΩ differential input impedance gives an estimated 0.64 Hz AC-coupling corner with 1 µF. The differential filter corner is approximately 7.96 kHz.

### ADC

- ADS131M08 in TQFP-32.
- Seven channels assigned High E, B, G, D, A, Low E, Low B.
- Channel 8 (AIN7P/AIN7N) is now captured as a selectable symmetric differential auxiliary path. TMUX1136 selects either the buffered calibration pair or the external TRRS witness coil; matched 1 kΩ series legs, 1 MΩ VCM bias resistors, and a 10 nF C0G differential capacitor feed the ADC.

The channel-8 circuit is captured in the controller schematic and checked by `check_architecture.py`: TMUX1136 dual-pole break-before-make selection, OPA2320 complementary calibration driver, PWM reconstruction filter, output current limiting, TRRS witness pair, module ID, jack detect, and symmetric ADC input network. The witness connector and protection are now captured in the CAD: Same Sky SJ2-35894D-SMT-TR with six physical contacts (1 sleeve/shield, 2 tip/witness P, 3 ring-1/witness N, 4 ring-2/module ID, 10 tip-switch detect, 11 ring-1 switch NC), plus two TI ESD341DPLR shunts from the witness leads to AGND. The jack and ESD use project-local footprints. Their placement is provisional pending the manufacturer drawing/enclosure review and CI DRC inspection. `auxiliary_design_contract.py` retains first-order design calculations; `test_architecture.py` now checks the actual exported KiCad netlist connectivity.
- Internal 1.2 V reference; REFIN is left unconnected in the internal-reference configuration.
- PGA gain 1 is the initial firmware setting.
- R4 = 10 kΩ pull-up on active-low SYNC/RESET; R5 = 10 kΩ pull-up on active-low CS. Both pull to +3V3_A so the ADC is not left in reset or accidentally selected while the Teensy boots.
- AVDD and DVDD each have 1 µF local bypassing.
- CAP has 220 nF to the common ground plane.
- 8.192 MHz CLKIN is the current clock candidate; 32 kSPS/channel remains the target.

### Teensy 4.0 module interface

Two 1×14 socket rows are placed at 15.24 mm spacing, matching the PJRC-recommended two 14-pin header strips. J2 is the bottom row and J3 is the top row. The selected ADC interface uses only the accessible through-hole pins; no underside-pad contacts are required.

| Connector pad | Teensy 4.0 signal | Function | ADC net |
|---|---:|---|---|
| J2.1 | GND | Ground | AGND |
| J2.2 | 0 | Unused | — |
| J2.3 | 1 | Unused | — |
| J2.4 | 2 | DRDY interrupt | ADC_DRDY |
| J2.5 | 3 | RESET/SYNC | ADC_RESET |
| J2.12 | 10 | SPI0 CS | ADC_CS |
| J2.13 | 11 | SPI0 MOSI | ADC_MOSI |
| J2.14 | 12 | SPI0 MISO | ADC_MISO |
| J3.1 | VIN | USB/VIN 5 V | +5V_USB |
| J3.2 | GND | Ground | AGND |
| J3.3 | 3.3V | Unused module output | — |
| J3.4 | 23 | MCLK1 | ADC_CLKIN |
| J3.14 | 13 | SPI0 SCK | ADC_SCK |

J3.7 (Teensy pin 20) carries CAL_PWM; J3.10 (pin 17) carries AUX_SOURCE_SEL; J3.11 (pin 16) carries JACK_DETECT_N; J3.12 (pin 15/A1) carries MODULE_ID. The remaining J2/J3 positions are unconnected in this increment. Pin 13 also drives the Teensy's onboard LED; review its loading and SPI edge integrity during electrical review. Do not infer that the SPI pin mux alone establishes signal integrity.

The 4.0 socket footprint is intentionally represented as two 1×14 headers rather than a 1×24 pair. The connector row pitch is 2.54 mm and row spacing is 15.24 mm. Confirm the actual socket part, insertion depth, module orientation, USB clearance, and mounting envelope against the selected module before fabrication.

The MCLK1 frequency generation and SPI clock relationship must be verified in firmware against ADS131M08 timing recommendations before the design is frozen.

## Encoder and OLED interfaces

- J5 and J6 are 1×4 panel encoder headers: A, B, SW, AGND.
- Each of the six encoder/button signals has a 1 kΩ series resistor, a 10 kΩ pull-up to +3V3_A, and a 10 nF shunt capacitor to AGND. Firmware still performs quadrature decoding and switch debounce.
- J7 is a 1×4 3.3 V I²C OLED header: +3V3_A, AGND, SDA, SCL.
- 4.7 kΩ pull-ups are provided on OLED_SDA and OLED_SCL. Do not populate additional strong pull-ups on an OLED module that already includes them.
- The controller pin assignment and passive network are checked from the exported KiCad netlist. Exact panel connector mechanics and the OLED module remain to be selected.

## J1 sensor-array connector pinout

J1 is a 2×10 socket with pin 1 at the upper-left in the schematic/footprint orientation. Each analog output is adjacent to an AGND return.

| Pin | Net | Pin | Net |
|---:|---|---:|---|
| 1 | +3V3_A | 2 | AGND |
| 3 | HALL_HE | 4 | AGND |
| 5 | HALL_B | 6 | AGND |
| 7 | HALL_G | 8 | AGND |
| 9 | HALL_D | 10 | AGND |
| 11 | HALL_A | 12 | AGND |
| 13 | HALL_LE | 14 | AGND |
| 15 | HALL_LB | 16 | AGND |
| 17 | AGND | 18 | AGND |
| 19 | AGND | 20 | AGND |

This is a provisional sensor-array interface. It does not lock the final product to a separate sensor PCB: the sensor channels can be integrated onto the same PCB later if the selected guitar geometry supports it. No sensor-row coordinates or guitar-specific board outline have been committed.

## Initial placement study

- Provisional controller-board outline: 184 mm × 104 mm.
- J1 is on the left edge.
- The seven input RC networks are grouped between J1 and the ADC.
- ADS131M08 is adjacent to the input network.
- LDO and VCM circuitry are grouped in the upper-left analog/power area.
- Teensy 4.0 1×14 socket rows remain in the original controller area; the added channel-8 and UI circuits occupy the expanded right/bottom placement region.
- Sensor strip, magnets, pole pieces, mounting holes, and final guitar-specific geometry are intentionally not placed.

The 184 mm × 104 mm outline is a working placement boundary, not a final mechanical dimension. The Teensy module envelope in this placement study has been shortened for the 4.0; it still requires a dimensional fit check against the exact module and socket hardware.

## Validation status

Programmatic checks performed on the committed CAD text:

- Balanced KiCad S-expressions.
- 59 controller schematic symbol instances (57 on-board parts plus two non-BOM power flags) and 106 PCB footprints.
- 17 sensor-strip schematic symbol instances (15 on-board parts plus two non-BOM power flags).
- Unique PCB footprint references and UUIDs.
- Every PCB footprint has a schematic path.
- All PCB pad-to-net references resolve to the canonical 76 connected schematic nets.
- The PCB net table contains 76 connected hierarchical schematic nets plus 11 isolated unconnected-pad nets; the KiCad-exported schematic/PCB parity report is zero.
- Controller and sensor-strip schematic UUIDs are unique.
- Standard footprint identifiers and the project-local J1 footprint are assigned.

Text-level structural checks are separate from KiCad's electrical and design-rule checks. The GitHub Actions workflow runs KiCad 9 ERC/DRC and exports a KiCad XML netlist for architecture checks; see the CI evidence section below. The board remains unrouted and is not fabrication-ready.

## Automated KiCad checks

The `.github/workflows/kicad.yml` workflow runs the official `kicad/kicad:9.0` container on pull requests, pushes to `main`, and manual dispatches. It invokes the KiCad CLI directly to generate:

- Controller schematic ERC report.
- Sensor-strip schematic ERC report.
- Controller PCB DRC report, including schematic parity checks.

The JSON reports, exported controller netlist, and machine-readable architecture summary are uploaded as the `kicad-reports` workflow artifact for 14 days, including when a check command fails.

**Current gate behavior:** this is an execution/reporting baseline, not yet a zero-violation gate. The controller PCB is intentionally still unrouted, so DRC will report expected unconnected items. The workflow fails if KiCad cannot load a design or execute a check, but currently records ERC/DRC violations without failing the job. Once the PCB is routed and intentional ERC findings are resolved or documented, tighten the CLI commands with `--exit-code-violations` so new rule violations fail CI.

## Netlist architecture invariants

`check_architecture.py` validates the KiCad-exported XML netlist rather than parsing schematic text. It currently checks:

- U1 is the ADS131M08.
- Seven named Hall nets exist: HALL_HE, HALL_B, HALL_G, HALL_D, HALL_A, HALL_LE, and HALL_LB.
- Each named Hall signal reaches its documented ADS131M08 positive input through a passive AC-coupling-capacitor/series-resistor path; the corresponding negative input has its VCM bias resistor and differential capacitor.
- The fourteen string input pins resolve to fourteen distinct nets; no active string input is directly grounded or shorted to its opposite input.
- AGND, +3V3_A, and VCM_1V65 nets are present.
- J2 and J3 identify the Teensy 4.0 bottom/top rows and both use the standard 1×14 socket footprint.
- ADC control/data nets are locked to J2.4 (DRDY), J2.5 (RESET/SYNC), J2.12 (CS), J2.13 (MOSI), J2.14 (MISO), J3.4 (MCLK1/CLKIN), and J3.14 (SCK).
- The checker rejects the legacy 1×24 connector footprint and old SPI1 assignments.
- J4 must use the project-local six-contact Same Sky footprint; D200/D201 must be ESD341DPLR with protected witness lead on pin 1 and AGND on pin 2.
- Channel 8 is a distinct differential pair selected between calibration and witness sources; the Same Sky SJ2-35894D-SMT physical pad map is enforced (1 sleeve/shield, 2 tip/witness P, 3 ring-1/witness N, 4 ring-2/module ID, 10 tip-switch detect, 11 ring-1 switch NC).

The summary is labelled `cad_netlist_check`. It validates connectivity and the existence/topology of the Hall-to-ADC passive paths, channel-8 selector/buffer/filter networks, the six-contact jack pinout, and the two ESD shunts; it does not establish analog performance, PCB routing, enclosure fit, or fabrication readiness. Unit tests include intentional netlist mutations to prove the checks reject a shorted differential pair, missing Hall net, and an unreviewed channel-8 change.

Run locally against a KiCad XML export:

```sh
python3 hardware/kicad/check_architecture.py \\
  --netlist controller-netlist.xml \\
  --output architecture-summary.json
python3 -m unittest discover \\
  --start-directory hardware/kicad \\
  --pattern 'test_*.py' \\
  --verbose
```

## Next CAD tasks

1. Open in KiCad 9 and resolve any import/schema issues.
2. Run ERC and correct all genuine errors; document intentional unused pins.
3. Review the Same Sky recommended jack land pattern and mechanical keep-outs against the enclosure drawing; review ESD341 land pattern and return routing against TI's package guidance.
4. Check OPA320 output isolation and reservoir-capacitor stability.
5. Verify the ADC input network and all pin-to-net mappings against the datasheet.
6. Add continuous ground copper and deliberate return routing.
7. Route the analog input network before the digital SPI/clock connections.
8. Review the Teensy 4.0 socket pin numbering, pin 13 LED loading, and module/USB mechanical clearance.
9. Keep the sensor-row geometry open until the target guitar is measured.


## Latest PR #22 CI evidence

Hardware design workflow run 92 generated the KiCad reports and passed the netlist architecture checker plus all seven unit tests, including the new Teensy 4.0 pin-map mutations. The exported architecture summary reports the expected J2/J3 1×14 connector footprint and ADC signal-to-pad assignments.

The report-only design findings are:

- Controller ERC: 114 warnings, zero errors.
- Sensor-strip ERC: 34 warnings, zero errors.
- Controller DRC: 5 errors (two shorts, two solder-mask bridges, one courtyard overlap), all involving C8 near U1. These are the same pre-existing placement defects, not introduced by the Teensy 4.0 socket migration.
- DRC warnings: 55 footprint text-height and 54 library-footprint mismatch warnings.
- 124 unconnected items remain while the PCB is unrouted.
- 188 schematic-parity findings are net-name path conflicts.

The KiCad CLI successfully loaded the migrated schematic and PCB, exported the netlist, and completed the checker. The DRC workflow remains report-only for design violations. A green job means the design loaded and the reports were generated; it does not mean the PCB has zero DRC findings or is ready to fabricate. The report artifact is attached to [workflow run 92](https://github.com/mintymelinda/midi-pickup/actions/runs/46320464128).


## Channel-8/UI placement increment (KiCad 9 CI validated)

The current CAD branch adds the channel-8 passive network, TMUX1136 VSSOP-10, OPA2320 SOIC-8, two encoder headers and their six RC/pull-up networks, OLED header and pull-ups, Same Sky SJ2-35894D-SMT-TR six-contact jack, and two TI ESD341DPLR shunt footprints. The board outline is expanded to 184 mm × 104 mm to hold the placement study. The jack footprint uses the six physical contact numbers and two 1.4 mm non-plated locating holes shown in the manufacturer drawing. The board is still unrouted. KiCad 9 schematic load/netlist export, architecture invariants, and all 15 architecture tests pass. The schematic/PCB parity report has zero findings. DRC is report-only and currently records 5 inherited U1/C8 errors, 160 warnings (105 footprint-library mismatches and 55 original-board text-height warnings), and 227 unrouted/unconnected items. The board remains a placement study, not fabrication-ready.


## U1/C8 placement correction (current CAD increment)

The inherited U1/C8 conflict was corrected by moving C8 from (49.0, 42.0) mm to (50.5, 37.5) mm. The KiCad 9 DRC report on PR #27 confirms that both shorts, the courtyard overlap, and both solder-mask bridge findings are gone: zero DRC errors and zero schematic-parity findings. The capacitor remains on the existing nets; no schematic, component value, or pad-net assignment changed.

The report still contains 105 lib_footprint_mismatch warnings and 55 text-height warnings; neither category is suppressed or reclassified. The 227 unrouted/unconnected items remain. The library mismatches require a separate reconciliation pass against the exact KiCad 9 standard-library definitions, preserving each footprint's pad numbering, net assignment, and placement. The board remains unrouted and is not fabrication-ready.


## Footprint library reconciliation

The controller board now uses a project-local `MIDI_Pickup_Frozen.pretty` library for ten standard footprint families that were embedded on the board but no longer matched the KiCad 9.0.9 standard-library copies. The frozen definitions are generated from the exact board-embedded footprints used by the existing placements. This intentionally preserves their as-used pad locations, dimensions, shapes, drill sizes, and numbering rather than silently importing changed upstream geometries. All affected board instances reference the frozen project library, making the board reproducible without depending on a workstation's global footprint-library revision.

The Same Sky SJ2-35894D-SMT board instance was brought back into parity with the project-local `MIDI_Pickup` footprint: the two 1.4 mm NPTH locating holes are now present in the board instance, and the six numbered SMT pads retain their established pin mapping. The ESD341 board instances were reconciled with the project-local definition without changing their pad geometry or net assignments.

The frozen library is not a claim that these historical footprints are manufacturer-validated. In particular, package pad dimensions for the VSSOP-10 and SOIC-8, and the 0805/1206 passives, remain subject to datasheet/package-land-pattern review before fabrication. KiCad 9.0.9 CI confirms all 105 footprint-library mismatch warnings are cleared, with zero DRC violations classified as errors and zero schematic-parity findings. The remaining 55 DRC warnings are text-height warnings; 227 unrouted/unconnected items remain. No warnings are suppressed. The board remains unrouted and is not fabrication-ready.


## J4 manufacturer-layout and edge-orientation review

The controlling mechanical reference is the current Same Sky SJ2-3589X-SMT datasheet (revision 1.05, 2024-09-12), not the older 2019 CUI drawing: [Same Sky datasheet](https://www.sameskydevices.com/product/resource/sj2-3589x-smt.pdf). The 2024 recommended PCB layout specifies two pad columns 8.8 mm apart, three terminal rows on 5.50 mm pitch, six numbered solder pads, and two Ø1.4 mm locating holes on the centerline. It calls out 2.0 × 1.5 mm pads for terminals 1/4 and 1.6 × 1.5 mm pads for terminals 2/3/10/11. The project-local J4 footprint now matches this arrangement: columns at X=±4.4 mm, rows at Y=-5.475/0.025/5.525 mm, and locating holes at X=0, Y=±2.75 mm. The 0.025 mm row-center offset is retained from the drawing-derived footprint. Terminal numbering is consistent with the D variant: 1=sleeve, 2=tip, 3=ring 1, 4=ring 2, 10=tip switch, 11=ring-1 switch.

The electrical pin mapping remains J4.1=SHIELD, J4.2=WITNESS_P, J4.3=WITNESS_N, J4.4=MODULE_ID, J4.10=JACK_DETECT_N, and J4.11=NC. The D-variant ring-1 switch on pin 11 is intentionally unconnected.

**Edge orientation is not yet approved.** The footprint's `JACK EDGE` marker is on its local Y=-7.8 mm side. J4 is currently at (174, 60) mm, rotation 0°, while the board outline's nearest perimeter is X=184 mm. At the present rotation the marked edge does not face that perimeter; the body also sits about 3.2 mm inside the right board edge. Do not treat the current placement as mechanically final or route around it as a fixed connector position. Rotate/reposition J4 only after checking the rendered footprint orientation and the actual enclosure panel/cutout, wall thickness, plug clearance, and required insertion access. The board has no enclosure reference geometry in this KiCad placement file, so the required panel setback cannot be inferred from the PCB alone.


## Silkscreen text-height cleanup

The 55 reference fields that were below the 0.8 mm minimum were increased from 0.7 mm to 0.8 mm without moving the text, changing thickness, or changing component placement. KiCad 9.0.9 CI DRC now reports **zero violations** and **zero schematic-parity findings**. The 227 unconnected items remain because the board is still unrouted; the zero-violation result does not imply electrical completion or fabrication readiness.
