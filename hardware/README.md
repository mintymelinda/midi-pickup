# Active hardware schematic work

The active hardware deliverable is a four-source, twelve-page hierarchical KiCad schematic project. The work is limited to completing and validating the electrical design before any production PCB layout is authorized.

Start with [the reusable hierarchical schematic engineering handoff](schematics/README.md). It defines one reusable Hall/AFE cell instantiated nine times, the explicit H1–H9 to ADS9324 AIN1–AIN9 routes, the separate AIN10 rail monitor, the witness-coil circuit, current component candidates and release gates.

Supporting evidence that remains relevant to the active schematic is kept in:

- hardware/schematics/ — KiCad project, reusable channel cell, AIN10 monitor, witness circuit, circuit contract, AFE candidate data and handoff tests.
- hardware/spice/ — current ADS9324 and Hall front-end SPICE decks.
- simulations/ngspice/ — executable SPICE studies, including clearly identified historical ADS131M08 witness experiments.
- hardware/measurements/ and hardware/magnetic-model/ — schemas and evidence interfaces used by active validation.
- docs/ — current electrical interface, synthetic validation roadmap and Stage 3 SPICE acceptance material.

Retired Rev A PCB/mechanical files, superseded schematic pages and the old hardware design-note archive are not active design references. Do not use them as sources for component, footprint, pinout or board-layout decisions.

No PCB layout is released by this schematic-review work. Package/footprint completion, physical pin mapping, power architecture, ADS9324-specific witness validation, ERC and exported-netlist review remain release gates.
