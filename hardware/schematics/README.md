# Active Schematic-Level Work

**Current schematic:** [active-multipickup.kicad_sch](active-multipickup.kicad_sch).  
**Electrical authority:** [Synthetic circuit contract](synthetic-circuit-contract.md), [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md), and [machine-readable interface](stage1-electrical-interface.json).  
**Work sequence:** [Synthetic circuit and oscillator validation roadmap](../../docs/synthetic-validation-roadmap.md).

## What is drawn

The active KiCad sheet is a connected logical circuit capture, not a block-only flowchart. It contains:

- Nine independent DRV5055-family sensor symbols (seven string observations and two outer references), each with V5_SENSOR, GND, OUT and a 100 nF candidate local bypass capacitor.
- Nine independent DC-coupled analog input paths. Each path contains the candidate 680 ohm / 3.3 nF / 680 ohm / 3.3 nF two-pole ladder and a 1.47 kohm AINnM return.
- The AIN10 sensor-rail monitor with its loaded 10 kohm / 10 kohm divider and 4.99 kohm negative return.
- An ADS9324 functional symbol with all sixteen AINnP/AINnM pairs, power domains, reference network, REFSEL tie, reset, conversion, register and four-lane data interfaces. AIN11-AIN16 are explicitly left unassigned.
- Candidate 0.1 uF + 1 uF bypass pairs on AVDD_5V_ADC, AVDD_1V8_ADC and IOVDD_3V3, plus the 4.7 uF REFIO and 1 uF REFCAPA/REFCAPB network. REFM is explicitly tied to common GND.
- A Teensy 4.0 controller/DSP functional symbol and the USB-MIDI device interface.
- Separate logical sensor and ADC supply rails plus the 3.3 V I/O rail.

Local net labels join the repeated channel ends to the corresponding ADC inputs; the AFE midpoint labels join each pair of series resistors to the first shunt capacitor. The analog strings are not summed before conversion.

## What the drawing does not claim

- DRV5055A2 and A3 remain candidates; no suffix is selected.
- The 100 ohm Hall output resistance is a modelling assumption. The 1.47 kohm return remains a candidate derived from that assumption and the two 680 ohm resistors.
- The ADS9324 and Teensy symbols are **functional logical interface symbols**. Their pin identifiers are logical IDs, not package pin numbers. No device footprint or physical pin assignment is implied.
- V5_SENSOR, AVDD_5V_ADC, AVDD_1V8_ADC, and IOVDD_3V3 are distinct nets. Regulator parts, upstream power entry, sequencing and protection remain undecided.
- ADC open-wire mode / pull-down strategy, external ESD and cable protection, unused-channel bias treatment, and final controller GPIO mapping remain open.
- No PCB, placement, routing, production BOM, or hardware validation is included.

The drawing is the current logical baseline for continuing the circuit. When a parameter is unresolved, the drawing carries the candidate or an explicit note instead of silently promoting it to a selected value.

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

The schematic has a dedicated KiCad project file (`Active_MIDI_Pickup.kicad_pro`), a project-local symbol table (`sym-lib-table`), and a small custom symbol library (`MIDI.kicad_sym`) containing only the symbols used by this circuit. The project is self-contained and does not depend on any separate legacy CAD directory.

The Docker validation runs from `hardware/schematics/` so KiCad resolves the project-local symbol library. It records the full ERC report rather than treating all warnings as harmless. The current goal is to reduce the report to zero unexplained electrical/connectivity warnings before calling the schematic clean.
