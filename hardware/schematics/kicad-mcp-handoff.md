# KiCAD MCP Server — Schematic Authoring Handoff

**Target tool:** [mixelpixx/KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server)  
**Project:** mintymelinda/midi-pickup  
**Working branch:** ci/reset-and-kicad-mcp-handoff  
**Task:** Author and lay out the existing hierarchical schematics using the MCP server. Do not hand-author schematic geometry in this task.

## 1. What the product is

Build a seven-string polyphonic guitar-to-USB-MIDI pickup. The physical strings are the oscillators. The sensing system observes seven strings independently and uses two outer Hall observations as references. DSP estimates each string's oscillator state and emits MIDI note, pitch-bend and release events. Direct audio synthesis is not the product goal.

The signal architecture is documented in:

- [Synthetic circuit contract](synthetic-circuit-contract.md)
- [Hall AFE candidate](hall-afe-candidate.md)
- [Witness-coil candidate](witness-coil-candidate.md)
- [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md)
- [Synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md)

## 2. Start from the current project

Open hardware/schematics/active-multipickup.kicad_pro and inspect all three source sheets before making edits:

1. active-multipickup.kicad_sch — system-level parent, ADS9324 logical interface, Teensy 4.0 logical interface, USB-MIDI and power boundaries.
2. hall-adc-inputs.kicad_sch — one complete reusable Hall/AFE example plus a separate AIN10 rail-monitor circuit.
3. witness-coil.kicad_sch — TRRS witness input, ESD candidates, module ID, VCM buffer, calibration source, selector and proposed AIN11 differential path.

The checked-in schematic contract test, hardware/schematics/test_active_schematic_contract.py, enforces the three-page hierarchy, the single representative DRV5055 cell, the distinct AIN10 network, the parent interfaces, unique UUIDs and several existing wire/frame invariants. Preserve those design invariants unless the owner explicitly changes them.

**Important channel distinction:** The instrument's logical target is nine independent Hall observations (seven strings plus two outer references). The present Hall sheet is deliberately a reusable single-channel example with a note to repeat it eight more times. Do not silently claim that the current CAD already contains nine fully wired Hall channels. Do not duplicate the cell into nine copies as part of this visual-layout task; keep the representative reusable cell clear and document the eight repeats. AIN10 is its own monitor block and must not be folded into the Hall cell.

## 3. Layout work the server owns

Use the MCP server's schematic-authoring, batch, hierarchy and layout tools to:

- make the reusable Hall/AFE example visually clear, balanced and easy to follow from Hall sensor output to the positive and negative ADC inputs;
- give the positive RC path, shunt capacitors, local bypass and negative-input return a readable arrangement with adequate spacing;
- keep the AIN10 divider and return as a separately framed, separately labelled block;
- keep the witness circuit self-contained in its own frame, including connector, protection, module ID, VCM, calibration, mux and differential output stages;
- make the parent sheet read naturally from system input/power boundaries through ADC/controller interfaces without cluttering the hierarchical sheet pins;
- use horizontal labels wherever possible; do not leave long vertical signal names beside pins;
- keep all visible references, values, notes, labels and component bodies inside their intended frames and clear of the title block;
- use short orthogonal stubs to move pin labels away from IC/connector pin text;
- use explicit orthogonal wires for actual on-sheet circuit connections. A net label is not a substitute for a wire where the diagram is intended to show a local connected circuit;
- retain global/hierarchical labels only for legitimate named nets or cross-sheet interfaces; keep parent sheet-pin names exactly matched to child hierarchical labels;
- maintain grid alignment, closed orthogonal section frames and clean wire/junction geometry.

The user has specifically rejected drawings where labels merely describe missing connections. Show the actual wires, junctions and endpoints. Do not represent an intended circuit solely as a list of net names.

## 4. Electrical facts and guardrails

### Hall / AFE / ADC candidates

- Nine logical DRV5055-family observations use a candidate regulated 5.0 V sensor rail. A2 is the reference variant; A3 is a required sensitivity/headroom comparison. Neither suffix is selected.
- The ADS9324 is the preferred 16-channel simultaneous-sampling ADC candidate. AIN1–AIN9 are the logical Hall observations, AIN10 is the sensor-rail monitor and AIN11–AIN16 are currently unassigned in the locked Stage 1 contract.
- The working candidate cadence is 96 kSPS per channel. This is not a final firmware timing proof.
- One representative Hall channel uses a 0.1 µF local bypass, two 680 Ω series resistors, two 3.3 nF shunt capacitors and a 1.47 kΩ negative-input return. The nominal 100 Ω Hall output resistance used for matching is an explicit model assumption, not a sourced DRV5055 limit.
- AIN10 uses a 10 kΩ / 10 kΩ divider from V5_SENSOR and a 4.99 kΩ negative-input return. Preserve ADC input loading in the stated ratio; do not call it an ideal 0.5 divider.
- The 5 V rail/regulator, power entry, current margin, protection and sequencing are not closed. The TI DRV5055 Rev C supply-current table and typical graph disagree; do not choose a regulator rating or blend those evidence classes.
- No pre-ADC summing of string channels is allowed. Each logical Hall observation remains independent.

### Witness candidate

The witness path is an auxiliary performance observation, not an eighth pitch channel and not an automatic interference-cancellation reference. Its candidate parts and circuitry are documented in witness-coil-candidate.md.

The proposed AIN11P/AIN11M connection is not part of the locked Stage 1 channel map and has not been validated against the ADS9324's input loading, common mode, differential range or settling. Keep it explicitly marked as a candidate. Do not promote AIN11 to a released interface.

### No invented implementation detail

- ADS9324 and Teensy symbols are logical functional symbols, not physical package pin maps.
- Do not invent pin numbers, GPIO assignments, footprints, packages, orderable variants, regulator topology, connector power pinout or protection values.
- Do not alter component values or wiring to make ERC quieter without identifying the electrical reason and recording it in the circuit contract.
- Do not reuse obsolete ADS131M08-era witness simulation values as ADS9324 validation.
- Do not use historical Rev A, retired PCB, old mechanical or archived split-board material as current authority.

## 5. MCP workflow and verification

Use the server's snapshot_project checkpoint before editing and after each coherent completed sheet/layout step. Build or edit one sheet at a time, then return to the parent hierarchy.

Useful server capabilities include:

- batch_add_and_connect / batch_connect for actual component connectivity and nets;
- hierarchical-sheet and sheet-pin tools for the existing parent/child interface;
- autoplace_schematic_fields, batch_set_schematic_property_positions and lint_schematic_cosmetic for readable fields and labels;
- check_schematic_legibility, find_overlapping_elements, find_wires_crossing_symbols, list_floating_labels, find_orphaned_wires and lint_offgrid for layout diagnostics;
- run_erc and generate_netlist for electrical verification;
- export_schematic_svg / export_schematic_pdf and regional schematic views for visual inspection.

The exact tool names and schemas are defined by the MCP server. Discover tools and required parameters from the server itself rather than guessing schemas.

For each sheet, verify all of the following before calling it done:

1. KiCad's own parser can load and export it; if an MCP parser disagrees with KiCad CLI, report the discrepancy rather than silently rewriting the file.
2. Full-hierarchy ERC has been run on the root project; every error is resolved or explicitly owner-approved with rationale. Warnings are individually triaged.
3. The generated netlist matches the intended component/pin/net connections, including the parent/child interfaces.
4. SVG/PDF exports have been inspected visually. Check the Hall frame, AIN10 frame and witness frame for text outside borders, overlaps, clipped labels, title-block collisions and vertical text.
5. check_schematic_legibility, overlap, floating-label, orphan-wire and off-grid checks have been inspected. No unresolved structural or visual problem is hidden by a successful tool response.
6. Opening the saved project in KiCad does not trigger automatic repair or rewrite. If it does, stop and fix the source through the MCP authoring workflow before handing it back.

The repository's headless KiCad 10 validation entry point is hardware/schematics/validate_with_kicad_docker.sh. Run it after authoring to produce ERC JSON, hierarchical SVG exports and an XML netlist.

## 6. Explicitly out of scope

This request is schematic drawing/layout only. Do not:

- create or edit a .kicad_pcb board;
- choose footprints or packages for layout;
- assign physical package pins or Teensy GPIOs;
- define board dimensions, component coordinates, copper, traces, routing or mechanical geometry;
- generate Gerbers, drill files, fabrication outputs or a production BOM;
- claim the candidate circuit has passed bench validation or that Stage 3/P0 is complete.

## 7. Return-to-repository deliverables

Commit the MCP-authored schematic changes and any required contract tests to this working branch. Include:

- updated three-page source schematics and project metadata only where needed;
- passing schematic contract tests and KiCad CLI ERC/SVG/netlist output;
- an exported visual review package or screenshots that show the completed sheets;
- a short change note listing any electrical discrepancy discovered (do not silently decide it);
- an explicit list of remaining unclosed decisions.

Do not mark Stage 3, P0, component selection, power architecture or hardware release complete merely because the drawings are visually finished.
