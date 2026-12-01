# Current Schematic-Level Work

**Active schematic authority:** [Synthetic circuit contract](synthetic-circuit-contract.md).  
**Active work sequence:** [Synthetic circuit and oscillator validation roadmap](../../docs/synthetic-validation-roadmap.md).

Only logical circuit definition, net/signal contracts, analytical calculations, deterministic synthetic models, and SPICE/schematic validation are in scope. The contract intentionally has no selected footprints, package courtyards, PCB outline, placement, routing, or mechanical constraints.

The former [Rev A analog-input draft](rev-a-analog-input.md) is obsolete historical material. It is retained for provenance only and must not be used as the current circuit specification.

## Current logical flow

Seven physical strings → nine independent Hall observations (seven string channels plus two outer references) → per-channel analog conditioning → simultaneous ADC acquisition → seven independent oscillator-state estimators → note/bend/release policy → USB MIDI/MPE.

The current ADC selection, analog values, signal ranges and transfer functions remain open parameters until the roadmap's synthetic co-validation stages close them. Datasheet values, assumptions, calculated values and selected values must be distinguished in every model and report.
