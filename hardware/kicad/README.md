# Rev A controller KiCad project

**Project:** Rev A controller / ADC board  
**CAD target:** KiCad 9.x  
**Status:** Schematic captured and first-pass component placement started. Not routed, not ERC/DRC-verified, and not fabrication-ready.

## Files

- [rev-a-controller.kicad_pro](rev-a-controller.kicad_pro) — project settings.
- [rev-a-controller.kicad_sch](rev-a-controller.kicad_sch) — component-level controller/ADC schematic.
- [rev-a-controller.kicad_pcb](rev-a-controller.kicad_pcb) — placement study with 55 footprints and the schematic netlist (42 named nets); no copper tracks yet.
- [rev-a-sensor-strip.kicad_sch](rev-a-sensor-strip.kicad_sch) — seven DRV5055A2 sensors, seven local bypass capacitors, and the matching 2×10 sensor-array pinout.
- [rev-a-sensor-strip.kicad_pro](rev-a-sensor-strip.kicad_pro) — sensor-strip schematic project settings.
- [fp-lib-table](fp-lib-table) — project-local footprint library registration.
- [MIDI_Pickup.pretty/PinSocket_2x10_P2.54mm.kicad_mod](MIDI_Pickup.pretty/PinSocket_2x10_P2.54mm.kicad_mod) — project-local sensor-array connector footprint.

The schematic embeds its custom symbol definitions. Standard passive, SOT-23-5, LQFP-32, and Teensy socket footprints use the standard KiCad footprint libraries. J1 uses the project-local footprint so its pin-1 orientation matches the schematic.

## Electrical design captured

### Power

- Teensy 4.1 USB/VIN 5 V feeds a TI TPS7A2033PDBVR 3.3 V LDO.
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
- Channel 8 (AIN7P/AIN7N) is tied to AGND and reserved/disabled.
- Internal 1.2 V reference; REFIN is left unconnected in the internal-reference configuration.
- PGA gain 1 is the initial firmware setting.
- R4 = 10 kΩ pull-up on active-low SYNC/RESET; R5 = 10 kΩ pull-up on active-low CS. Both pull to +3V3_A so the ADC is not left in reset or accidentally selected while the Teensy boots.
- AVDD and DVDD each have 1 µF local bypassing.
- CAP has 220 nF to the common ground plane.
- 8.192 MHz CLKIN is the current clock candidate; 32 kSPS/channel remains the target.

### Teensy 4.1 module interface

Two 1×24 socket rows are placed at 15.24 mm spacing. The current pin assignment uses the Teensy's accessible SPI1 pins:

| Teensy pin | Function | ADC net |
|---:|---|---|
| 0 | CS1 | ADC_CS |
| 1 | MISO1 | ADC_MISO |
| 2 | GPIO / DRDY | ADC_DRDY |
| 3 | GPIO / RESET | ADC_RESET |
| 23 | MCLK1 | ADC_CLKIN |
| 26 | MOSI1 | ADC_MOSI |
| 27 | SCK1 | ADC_SCK |
| VIN | USB/VIN 5 V | +5V_USB |
| GND | Ground | AGND |

The MCLK1 frequency generation and SPI clock relationship must be verified in firmware against the ADS131M08 timing recommendations before the design is frozen.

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

- Provisional controller-board outline: 85 mm × 80 mm.
- J1 is on the left edge.
- The seven input RC networks are grouped between J1 and the ADC.
- ADS131M08 is adjacent to the input network.
- LDO and VCM circuitry are grouped in the upper-left analog/power area.
- Teensy 4.1 module socket rows are placed on the right, with a module-envelope reference rectangle.
- Sensor strip, magnets, pole pieces, mounting holes, and final guitar-specific geometry are intentionally not placed.

The 85 mm × 80 mm outline is a working placement boundary, not a final mechanical dimension.

## Validation status

Programmatic checks performed on the committed CAD text:

- Balanced KiCad S-expressions.
- 57 controller schematic symbol instances (55 on-board parts plus two non-BOM power flags) and 55 PCB footprints.
- 17 sensor-strip schematic symbol instances (15 on-board parts plus two non-BOM power flags).
- Unique PCB footprint references and UUIDs.
- Every PCB footprint has a schematic path.
- All 168 pad-to-net references resolve to declared board nets.
- The 42 unique controller schematic labels match the 42 declared PCB nets.
- Controller and sensor-strip schematic UUIDs are unique.
- Standard footprint identifiers and the project-local J1 footprint are assigned.

**Not yet performed:** opening the project in KiCad, ERC, PCB DRC, 3D/mechanical inspection, signal-integrity review, analog simulation, or fabrication output generation. This environment does not currently have KiCad CLI available, so those checks must not be inferred from the text-level checks above.

## Automated KiCad checks

The `.github/workflows/kicad.yml` workflow runs the official `kicad/kicad:9.0` container on pull requests, pushes to `main`, and manual dispatches. It invokes the KiCad CLI directly to generate:

- Controller schematic ERC report.
- Sensor-strip schematic ERC report.
- Controller PCB DRC report, including schematic parity checks.

The JSON reports are uploaded as the `kicad-reports` workflow artifact for 14 days, including when a check command fails.

**Current gate behavior:** this is an execution/reporting baseline, not yet a zero-violation gate. The controller PCB is intentionally still unrouted, so DRC will report expected unconnected items. The workflow fails if KiCad cannot load a design or execute a check, but currently records ERC/DRC violations without failing the job. Once the PCB is routed and intentional ERC findings are resolved or documented, tighten the CLI commands with `--exit-code-violations` so new rule violations fail CI.

## Next CAD tasks

1. Open in KiCad 9 and resolve any import/schema issues.
2. Run ERC and correct all genuine errors; document intentional unused pins.
3. Confirm footprints against the exact selected orderable packages.
4. Check OPA320 output isolation and reservoir-capacitor stability.
5. Verify the ADC input network and all pin-to-net mappings against the datasheet.
6. Add continuous ground copper and deliberate return routing.
7. Route the analog input network before the digital SPI/clock connections.
8. Verify Teensy socket pin numbering and module/USB mechanical clearance.
9. Keep the sensor-row geometry open until the target guitar is measured.


## Project-specific electrical invariants

The KiCad workflow exports XML netlists from both schematics and runs [check_kicad_invariants.py](../../scripts/check_kicad_invariants.py). The checker currently verifies:

- J1's seven named Hall outputs, analog supply, and adjacent AGND returns.
- ADS131M08 LQFP-32 input pin assignments for channels 0–6 and the intentionally grounded spare channel 7.
- ADC supply, reference mode, clock, SPI, reset, DRDY, and CAP connections.
- OPA320 unity-follower feedback and the 15 Ω isolation connection to VCM_1V65.
- TPS7A2033 input, enable, ground, output, and unused-pin treatment.
- The count of matched per-channel coupling capacitors, bias resistors, input resistors, and differential capacitors.
- Seven sensor-strip DRV5055A2 devices, their signal assignments, supply/ground pins, and local bypass capacitors.

Host-side unit tests include deliberate netlist mutations to demonstrate that incorrect channel assignments, connector pinout changes, and component-count changes are rejected. The KiCad PCB DRC command separately enables schematic parity; the Python checks validate the schematic netlist, not copper routing or analog performance.

The workflow now checks that every expected report/netlist exists and is non-empty before upload, and the upload action treats missing files as an error. This closes the gap where an apparently successful KiCad job could otherwise produce no downloadable evidence.


## 15. First real ERC/DRC report review

The KiCad 9.0.9 report artifact from the first successful netlist/invariant workflow run was inspected. Both schematics have zero ERC errors. Their warnings are currently limited to off-grid symbol endpoints and the missing project symbol-library configuration (114 controller warnings; 34 sensor-strip warnings).

The first DRC run's five errors were two shorting-item findings, two solder-mask bridge findings, and one courtyard overlap, all caused by C8 being too close to U1. The first board correction moved C8 and aligned the PCB net names with the slash-prefixed root-sheet names. A subsequent DRC run found a new courtyard overlap at the temporary C8 position; the final placement is now C8 at (52 mm, 40 mm).

The latest KiCad 9.0.9 run (workflow run 16) reports **zero DRC errors**. It has 109 warnings: 55 footprint silk-text-height warnings and 54 library-footprint mismatch warnings. The 126 unconnected items are expected while the board remains unrouted. The 40 schematic-parity warnings are all explicit no-connect pins on unused Teensy/ADC/LDO pins; the named-net parity warnings are gone. The board remains a placement/connectivity study, not a routed or fabrication-ready PCB.
