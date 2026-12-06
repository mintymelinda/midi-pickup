# Circuit source and authoring

The active circuit is being authored through the pinned [KiCad MCP Server](https://github.com/mixelpixx/KiCAD-MCP-Server/tree/v2.10.0), not by hand-editing KiCad schematic geometry. The GitHub Actions workflow checks out the server at `v2.10.0`, builds it, runs its TypeScript tests, starts its stdio MCP transport against KiCad 10, and exercises schematic creation, ERC, netlist export, SVG export, and legibility analysis.

## Current hardware baseline

The intended capture chain is nine DRV5055A2 sensors feeding ADS9324 channels AIN1–AIN9, with AIN10 monitoring the 5 V sensor rail. The ADS9324 uses AVDD_5V, AVDD_1V8, and IOVDD; IOVDD is planned for the Teensy 4.0 3.3 V logic rail. Each Hall channel retains the research candidate filter (680 Ω / 3.3 nF followed by 680 Ω / 3.3 nF) and its 1.47 kΩ AINM return. These are modeled candidate values, not bench-validated production values.

The current firmware tree is explicitly ADS131M08/eight-channel and is not compatible with this ADS9324/ten-observation capture map. The schematic must not imply otherwise; ADS9324 firmware work remains a separate integration task.

## Power and USB boundary

The USB-C receptacle is a 5 V sink input. The Teensy 4.0's native USB connector and VIN/VUSB relationship must be respected: external power and a second USB power source must not be allowed to back-feed one another. The circuit will keep the power-input function and the Teensy's USB-MIDI data connection explicit.

No PCB footprints, package pin mappings, or fabrication outputs are accepted by this circuit-only work. Those require a separate review after the electrical schematic, component selection, and firmware channel contract agree.
