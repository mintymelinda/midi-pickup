# Active hardware schematic work

The current CAD task is **schematic authoring and layout only**. The KiCAD MCP Server is the designated authoring/layout tool; use the [MCP handoff brief](schematics/kicad-mcp-handoff.md) as its task specification.

The active KiCad project is a three-page hierarchical schematic:

| Page | File | Responsibility |
|---|---|---|
| 1 | [active-multipickup.kicad_sch](schematics/active-multipickup.kicad_sch) | System-level ADS9324, Teensy 4.0, USB-MIDI and logical power boundaries |
| 2 | [hall-adc-inputs.kicad_sch](schematics/hall-adc-inputs.kicad_sch) | One complete, reusable Hall/AFE channel example plus a separate AIN10 sensor-rail monitor block |
| 3 | [witness-coil.kicad_sch](schematics/witness-coil.kicad_sch) | TRRS witness interface, protection and module ID, buffered VCM, calibration source, selector and proposed differential AIN11 path |

The intended pickup observation model has nine independent DRV5055-family Hall observations: seven string sensors and two outer references. The current schematic deliberately presents one representative Hall/AFE cell as a reusable pattern, with the drawing note requiring eight additional instances when that expansion is authorized. **Do not describe the present CAD as nine fully instantiated Hall channels.** AIN10 is a separate sensor-rail monitor, not a tenth Hall channel and not part of the reusable Hall cell.

The current source files and tested structure are described in [the schematic handoff README](schematics/README.md). Read the [synthetic circuit contract](schematics/synthetic-circuit-contract.md), [Hall AFE candidate](schematics/hall-afe-candidate.md), [witness-coil candidate](schematics/witness-coil-candidate.md), and [Stage 1 electrical interface contract](../docs/stage1-electrical-interface-contract.md) before changing electrical intent.

## Design boundary

- The seven-string USB-MIDI product goal and nine-observation signal model remain unchanged.
- DRV5055A2/A3 and ADS9324 are candidates, not released part selections.
- The ADS9324 and Teensy symbols are logical interfaces. Package pins, physical GPIO mapping and footprints are not approved by the current schematic.
- AIN11 is a proposed witness input only. It is not part of the locked Stage 1 channel map and requires ADS9324-specific validation.
- USB-C/power entry, regulation, rail sequencing, protection and the complete current budget remain electrical release gates. Do not invent a regulator or treat a logical rail boundary as a completed power circuit.
- No PCB design, footprints-for-layout, board outline, component placement, routing, fabrication or production release is authorized by this schematic task.
- Retired Rev A and alternative PCB/mechanical designs remain historical only.

## Validation

The unified [CI workflow](../.github/workflows/ci.yml) runs Python tests, schematic contract tests, KiCad 10 CLI ERC/export, and the isolated Teensy prototype compile checks. The MCP authoring server is a local design tool; it is not run inside GitHub Actions.

The schematic is not ready for downstream hardware release until electrical connectivity, full-hierarchy ERC, netlist mapping, legibility, unresolved candidate decisions, pin mapping and power architecture have all been reviewed.
