# Three-page hierarchical schematic handoff

The active KiCad project is exactly three schematic pages:

| Page | Source file | Responsibility |
|---|---|---|
| 1 | [active-multipickup.kicad_sch](active-multipickup.kicad_sch) | System-level ADS9324, Teensy 4.0, USB-MIDI and logical power boundaries |
| 2 | [hall-adc-inputs.kicad_sch](hall-adc-inputs.kicad_sch) | One reusable Hall/AFE channel example and a distinct AIN10 sensor-rail monitor block |
| 3 | [witness-coil.kicad_sch](witness-coil.kicad_sch) | TRRS witness interface, protection and module ID, buffered VCM, calibration source, selector and proposed differential AIN11 path |

This is the current CAD structure, not a claim that every logical channel has already been instantiated. The Hall sheet contains one complete H1/AIN1 representative circuit and the explicit instruction to repeat that circuit eight more times. Its hierarchical interface exposes AINP, AINM, AIN10P and AIN10M. The separate rail-monitor block is not another Hall sensor. The nine-observation system contract remains seven string observations plus two outer references.

The previous per-channel child-sheet instances and separate AIN10 sheet were consolidated into this three-page structure. Do not restore the old page 3–10 hierarchy or duplicate every Hall instance as part of cosmetic layout work. The intended output from the layout task is a clear reusable channel drawing, a clearly separate AIN10 block and an independently readable witness sheet.

## Hall/AFE reusable cell

The candidate cell uses a DRV5055-family Hall sensor with local bypassing, a two-pole passive filter and a matched ADC return:

- Sensor: DRV5055A2 reference candidate; A3 remains a sensitivity/headroom comparison. Neither suffix is selected.
- Sensor rail: 5.0 V target, not a regulator selection.
- Local sensor bypass: 0.1 µF candidate.
- Positive path: two 680 Ω series resistors with 3.3 nF shunt capacitors at the intermediate and ADC-side nodes.
- Negative ADC return: 1.47 kΩ candidate.
- The 100 Ω Hall-source-resistance value used for nominal matching is a model assumption, not a sourced DRV5055 specification.
- ADS9324 input resistance and capacitance are included in the analytical model; this is not a vendor macromodel.

Keep the electrical meaning explicit. The ADC observations remain independent; there is no pre-conversion summing. The Hall outputs are DC-coupled and ratiometric to the 5 V sensor rail.

## Separate AIN10 monitor

AIN10 measures V5_SENSOR through a 10 kΩ / 10 kΩ divider. The ADS9324 input loads the divider, so the nominal ratio is approximately 0.4975 rather than exactly 0.5. The negative input uses a separate 4.99 kΩ return. Keep this monitor visually and electrically distinct from the reusable Hall cell.

## System-level parent

The root page contains the ADS9324 16-channel logical interface, Teensy 4.0 logical interface, USB-MIDI and logical power boundaries. ADS9324 and Teensy symbols are not package pin maps. Do not invent physical pin numbers, footprints or GPIO assignments.

The Hall child currently exposes the four reusable-cell/monitor ports listed above. It does not currently show nine separate Hall outputs routed to AIN1–AIN9. The functional Stage 1 contract describes the full nine-observation interface; the current representative CAD sheet is an authoring template and must not be misreported as a fully instantiated nine-channel circuit.

## Witness sheet

The witness sheet is independent of the seven-string pitch observations. Its candidate circuit includes:

- Same Sky SJ2-35894D-SMT-TR switched TRRS jack;
- two TI ESD341DPLR protection devices;
- TMUX1136 source selector;
- OPA2320 calibration driver and OPA320 VCM buffer;
- VCM divider/buffering and calibration PWM reconstruction;
- a proposed ADS9324 AIN11P/AIN11M differential input.

The candidate TRRS connector is a project-specific auxiliary sensor connection, not a headset/audio pinout. The witness signal remains floating; connector shield has a separate controlled bond. The AIN11 adaptation is not yet validated for ADS9324 loading, range, common mode or settling, and it is not yet part of the locked Stage 1 acquisition contract. Treat it as proposed, not released.

## Electrical authority and unresolved decisions

Read these documents before editing components or connections:

1. [Synthetic circuit contract](synthetic-circuit-contract.md) — system boundary, logical nets and provenance rules.
2. [Hall AFE candidate](hall-afe-candidate.md) — DRV5055 and ADS9324 values, assumptions and trade studies.
3. [Witness-coil candidate](witness-coil-candidate.md) — connector, protection, VCM, calibration and AIN11 candidate.
4. [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md) — logical ADC channel assignment, conversion framing, startup and fault semantics.
5. [Stage 3 SPICE reference](../../docs/stage3-spice-reference-cell.md) and [nine-channel SPICE status](../../docs/stage3-nine-channel-spice.md) — simulation scope and limits.
6. [Synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) — current scope and acceptance gates.

Important unresolved gates include the final Hall suffix and source impedance; the DRV5055 current-table/typical-graph discrepancy; the ADS9324 open-wire mode and pull-down; ADS9324-specific witness validation; USB-C/power-entry, regulator, sequencing, protection and rail-current closure; Teensy/ADC physical pin mapping; and full ERC/netlist review. Do not resolve these by guessing or silently promoting a candidate.

## KiCAD MCP layout task

Use [the dedicated MCP handoff brief](kicad-mcp-handoff.md). It asks the server to author and lay out the schematic sheets, keep internal connections as actual wires, maintain explicit hierarchy, keep text horizontal/readable and inside its frames, and verify each finished sheet using ERC, netlist, visual and legibility tools. The server, not this README, is responsible for performing schematic layout.

## Release boundary

A visually attractive drawing is not sufficient. Do not create or release a PCB. Electrical connectivity, hierarchy, values, candidate status, part/pin mapping, power design, ERC, exported netlist and all documented release gates must agree before any downstream hardware work is authorized.
