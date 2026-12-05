# Active Schematic-Level Work

**Current schematic:** [active-multipickup.kicad_sch](active-multipickup.kicad_sch).  
**Electrical authority:** [Synthetic circuit contract](synthetic-circuit-contract.md), [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md), and [machine-readable interface](stage1-electrical-interface.json).  
**Work sequence:** [Synthetic circuit and oscillator validation roadmap](../../docs/synthetic-validation-roadmap.md).

## What is drawn

The active A3 KiCad sheet is now a **detailed circuit example**, not the complete nine-channel system drawing.

**Block 1 — reusable Hall-to-ADC channel (one of nine):**

- One DRV5055-family sensor, with its V5_SENSOR and GND pins connected by explicit wires.
- C101 is the 100 nF local sensor-supply bypass, wired directly across the sensor rails.
- The Hall OUT pin is wired through R201 (680 ohm), the first 3.3 nF shunt C201, R202 (680 ohm), and the second 3.3 nF shunt C202 to the ADS9324 AIN1P logical input.
- The ADS9324 AIN1M logical input returns to GND through R301 (1.47 kohm).
- The two series resistors, both shunt capacitors, the sensor, the bypass and both ADC input pins are connected with actual schematic wires. Net labels are used only to identify the external V5_SENSOR/GND rails, not to fake the internal connections.

The sheet explicitly states that this complete channel cell is to be repeated **eight more times** for the other eight Hall positions, changing the channel references and ADS9324 differential input pair as appropriate.

**Block 2 — independent AIN10 sensor-rail monitor:**

- R310/R311 form the V5_SENSOR 10 kohm / 10 kohm divider.
- The divider midpoint is wired directly to the ADS9324 AIN10P logical input.
- AIN10M is wired through its own R312 4.99 kohm return to GND.
- This is a separate monitor block, not part of the repeated Hall cell.

The ADC input-pair symbols are logical boundaries only. They do not assign physical package pins or connector footprints.

## What remains outside this detail sheet

- The eight remaining Hall channel instances have not yet been expanded into the complete system schematic; the repeated-cell rule is explicitly documented on the drawing.
- The full ADS9324 symbol with shared power, reference, reset, conversion, register and data-lane connections is a subsequent schematic block.
- Teensy 4.0 controller/DSP and USB-MIDI interfaces are not drawn on this channel-detail sheet.
- DRV5055A2 and A3 remain candidates; no suffix is selected.
- The 100 ohm Hall output resistance is a modelling assumption. The 1.47 kohm AIN1M return remains a candidate derived from that assumption and the two 680 ohm series resistors.
- The AIN10 10 kohm divider and 4.99 kohm negative return are candidate values; the loaded divider ratio remains subject to calibration and tolerance analysis.
- No footprints, package pin assignments, PCB, placement, routing, production BOM or physical hardware validation are included.

## Run KiCad in Docker

The official `kicad/kicad:9.0` image is used for command-line schematic validation. It is intended for `kicad-cli` automation, not for launching the graphical Eeschema UI.

From the repository root:

```sh
bash hardware/schematics/validate_with_kicad_docker.sh
```

The command pulls/runs the KiCad container and writes:

- `artifacts/active-schematic-kicad/erc.json` — KiCad ERC report including all severities.
- `artifacts/active-schematic-kicad/svg/` — rendered schematic sheet(s).
- `artifacts/active-schematic-kicad/netlist.xml` — KiCad-generated logical netlist.

The existing Synthetic model validation workflow now invokes this script when the active schematic or its supporting files change, then uploads these outputs as the `active-schematic-kicad-validation` artifact. ERC findings are captured for review; they are not yet configured as a zero-violations gate because the first pass must distinguish real circuit issues from intentionally logical-only block symbols and still-open electrical decisions.

## Native KiCad project context

The schematic has a dedicated KiCad project file (`active-multipickup.kicad_pro`), a project-local symbol table (`sym-lib-table`), and a small custom symbol library (`MIDI.kicad_sym`) containing only the symbols used by this circuit. The project is self-contained and does not depend on any separate legacy CAD directory.

The Docker validation runs from `hardware/schematics/` so KiCad resolves the project-local symbol library. All sheet-level symbol, wire, label and junction coordinates are constrained to the 1.27 mm connection grid by contract tests. The full ERC report is retained for review; the rendered SVG and exported netlist are inspected as part of schematic acceptance.
