> **Controller target changed:** Teensy 4.0 is now selected. This committed Rev A CAD is still the legacy Teensy 4.1 implementation: it has two 1×24 socket rows and SPI1 assignments. It is not mechanically or electrically compatible with the selected Teensy 4.0 and must not be fabricated. The next CAD revision must use the 4.0 two-row socket footprint, move ADC SPI to accessible SPI0 pins 10–13, and preserve MCLK1/DRDY/RESET on 23/2/3. See [hardware design plan](../README.md#15-controller-selection-update-teensy-40).

# Rev A controller KiCad project

**Project:** Rev A controller / ADC board  
**CAD target:** KiCad 9.x  
**Status:** Legacy Teensy 4.1 schematic captured and first-pass component placement started. Superseded by the Teensy 4.0 controller decision; not routed, not ERC/DRC-verified, not mechanically compatible with the selected controller, and not fabrication-ready.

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
- Channel 8 (AIN7P/AIN7N) is currently tied to AGND in Rev A. This is a temporary CAD placeholder only; it is not yet a functional calibration or witness input. The approved target is a selectable, symmetric differential auxiliary path.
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
- The two channel-8 ADC pins remain grounded in the current Rev A CAD baseline. If that changes, CI deliberately fails until the auxiliary schematic and this contract are reviewed together.

The summary is labelled `cad_netlist_check`. It validates connectivity and the existence/topology of the Hall-to-ADC passive paths; it does not yet enforce exact matched component values, analog performance, PCB routing, or fabrication readiness. Unit tests include intentional netlist mutations to prove the checks reject a shorted differential pair, missing Hall net, and an unreviewed channel-8 change.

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
3. Confirm footprints against the exact selected orderable packages.
4. Check OPA320 output isolation and reservoir-capacitor stability.
5. Verify the ADC input network and all pin-to-net mappings against the datasheet.
6. Add continuous ground copper and deliberate return routing.
7. Route the analog input network before the digital SPI/clock connections.
8. Verify Teensy socket pin numbering and module/USB mechanical clearance.
9. Keep the sensor-row geometry open until the target guitar is measured.


## Current main-branch CI evidence

The hardware validation workflow now runs the KiCad container as the GitHub runner UID/GID, checks that each report is non-empty, and treats a missing report artifact as a job failure. Workflow run 26 produced and verified a downloadable `kicad-reports` artifact containing controller ERC, sensor-strip ERC, and controller DRC JSON.

The current main-branch report is not clean:

- Controller ERC: 114 warnings, zero errors.
- Sensor-strip ERC: 34 warnings, zero errors.
- Controller DRC: 5 errors (two shorts, two solder-mask bridges, one courtyard overlap), all involving C8 too close to U1.
- DRC warnings: 55 footprint text-height and 54 library-footprint mismatch warnings.
- 126 unconnected items are expected while the PCB remains unrouted.
- 199 schematic-parity findings include root-sheet net-name path mismatches and explicit no-connect pins.

The DRC workflow remains report-only for design violations. A green CI job means the design loaded and the reports were generated; it does not mean the PCB has zero DRC findings or is ready to fabricate.
