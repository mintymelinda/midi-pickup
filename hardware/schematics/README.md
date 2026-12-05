# Schematic engineering handoff

The active hardware deliverable is a **three-schematic KiCad project**. The required output is an electrically coherent, fully connected schematic package that a PCB-layout engineer can use without reconstructing intent from historical notes or chat.

## Required schematic partition

| Schematic | Owns | Must connect to |
|---|---|---|
| `active-multipickup.kicad_sch` | Top-level system: ADS9324, Teensy 4.0, power boundaries, USB and supporting I/O | Hall/ADC and witness sheets |
| `hall-adc-inputs.kicad_sch` | All nine DRV5055-family Hall observations, nine identical AFE paths, and the independent AIN10 sensor-rail monitor | ADS9324 AIN1–AIN10 and V5_SENSOR/GND |
| `witness-coil.kicad_sch` | TRRS witness interface, ESD protection, module ID and jack detect, VCM bias, calibration source, mux, differential input filter | ADS9324 AIN11 differential input and Teensy control/status signals |

There are exactly three schematic files in the active hierarchy. AIN10 is a separate circuit block inside the Hall/ADC schematic; it is not a fourth schematic.

## Current engineering baseline

- The Hall signal path is nine independent DC-coupled DRV5055-family observations, each with the same 680 Ω / 3.3 nF / 680 Ω / 3.3 nF passive AFE candidate and 1.47 kΩ AINnM return. AIN10 is the independent 10 kΩ / 10 kΩ sensor-rail monitor with 4.99 kΩ AIN10M return.
- ADS9324 is the current 16-channel simultaneous ADC candidate. AIN1–AIN9 are the Hall observations and AIN10 is the rail monitor. The witness sheet proposes AIN11P/AIN11M as a fully differential ±5 V auxiliary input; this allocation must be reflected in the machine-readable interface contract and firmware before release.
- The DRV5055 suffix remains an A2/A3 comparison; the sensor source impedance (currently 100 Ω in the RC match calculation) is an explicit assumption, not a sourced device specification.
- The witness-coil candidate parts and circuit values are consolidated in [witness-coil-candidate.md](witness-coil-candidate.md). The old ngspice studies used ADS131M08 loading and are not evidence that the ADS9324 adaptation is validated.
- Existing one-channel Hall SPICE evidence is behavioural and pin-level; it is not a vendor macromodel or physical measurement.
- Teensy 4.0 remains the controller baseline. ADC timing/control pins are represented as logical interfaces; the witness GPIO allocation, OLED/encoder interfaces and final power-entry implementation still require explicit pin-budget and circuit review.

## File authority and reading order

1. [Synthetic circuit contract](synthetic-circuit-contract.md) — authoritative electrical baseline and signal names.
2. [Witness-coil candidate](witness-coil-candidate.md) — complete auxiliary circuit candidate and adaptation limits.
3. [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md) — ADC supply/reference/startup/data framing.
4. [Hall AFE candidate](hall-afe-candidate.md) — DRV5055 and ADS9324 corner assumptions.
5. [Stage 3 SPICE reference](../../docs/stage3-spice-reference-cell.md) — exact scope of the existing one-channel validation.
6. [Synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) — current task order and acceptance gates.

Do not use retired Rev A files, historical controller pin maps, old ADS131M08 input calculations, PCB outlines or footprints as a design baseline. If a value is needed, it must appear in the current contract with an evidence class and provenance.

## PCB-layout handoff acceptance

A junior engineer must be able to open the project and, using only these active files and linked references, determine:

- every component reference, exact orderable part or passive value/tolerance, package and footprint;
- every pin number and every net connection, including power, ground, reset, reference, programming and external I/O;
- every intentionally unused pin and why it is unused;
- how the nine Hall channels, AIN10 monitor and witness input map to ADS9324 channels;
- how the Teensy connects to ADC timing, SPI data lanes, witness selection/detection, USB and user controls;
- which rails are externally supplied, their voltage/current requirements and unresolved regulator/protection work;
- which values are datasheet limits, typicals, calculations or assumptions; and
- which ERC, netlist, SPICE and documentation checks must pass before PCB layout begins.

**A pretty sheet is not a handoff.** The hierarchy, electrical netlist, pin map, BOM properties, footprints, ERC report and evidence links must agree.
