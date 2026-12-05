# Active Schematic-Level Work

**Current schematic:** [active-multipickup.kicad_sch](active-multipickup.kicad_sch).  
**Electrical authority:** [Synthetic circuit contract](synthetic-circuit-contract.md), [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md), and [machine-readable interface](stage1-electrical-interface.json).  
**Work sequence:** [Synthetic circuit and oscillator validation roadmap](../../docs/synthetic-validation-roadmap.md).

## Current KiCad hierarchy

The current review drawing is split into three connected sheets:

- **Root overview:** [active-multipickup.kicad_sch](active-multipickup.kicad_sch). It retains the ADS9324 functional interface, its support/reference network, the Teensy controller and USB-MIDI logical interface.
- **Reusable Hall-to-ADC channel:** [hall-adc-channel.kicad_sch](hall-adc-channel.kicad_sch). This is one complete DC-coupled DRV5055 channel: local 100 nF bypass, 680 Ω / 3.3 nF / 680 Ω / 3.3 nF AFE, 1.47 kΩ AIN_M return, and explicit wires from sensor pins through both filter poles to the differential ADC pair. It is instantiated once in this review drawing. Repeat the same hierarchical sheet eight additional times for Hall observations 2–9 and ADC inputs AIN2–AIN9.
- **Independent AIN10 monitor:** [ain10-rail-monitor.kicad_sch](ain10-rail-monitor.kicad_sch). It contains the loaded 10 kΩ / 10 kΩ V5_SENSOR divider and the separate 4.99 kΩ AIN10M return. It is not part of the repeated Hall channel.

The Hall child sheet uses actual KiCad wires and explicit junctions for the output path, shunt capacitors and common return. Hierarchical labels are used only at the sub-sheet boundary; corresponding sheet pins in the parent are wired directly to the ADS9324 AIN1P/AIN1M and AIN10P/AIN10M pin endpoints. AIN2–AIN9 are deliberately marked no-connect in this one-cell review view until the eight further cell instances are added.

## Circuit decision boundaries

- DRV5055A2 and A3 remain comparison candidates; neither suffix is selected.
- The 100 Ω Hall output resistance is a modelling assumption, not a DRV5055 datasheet output-resistance specification. The 1.47 kΩ return remains a candidate.
- The ADS9324 and Teensy symbols are functional logical interfaces. Their identifiers are not package pin numbers. No footprint or physical pin assignment is implied.
- Regulator parts, upstream power entry, sequencing and protection remain undecided.
- ADC open-wire mode / pull-down strategy, external ESD and cable protection, and final controller GPIO mapping remain open.
- No PCB, production BOM, placement/routing release or hardware validation is claimed.

The reusable cell is the circuit template; channel instantiation and per-channel reference/input mapping remain separate parent-sheet integration work.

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

The Docker validation runs from `hardware/schematics/` so KiCad resolves the project-local symbol library. All sheet-level symbol, wire, label and junction coordinates are constrained to the 1.27 mm connection grid by contract tests. The full ERC report is retained; warnings are not silently treated as harmless.
