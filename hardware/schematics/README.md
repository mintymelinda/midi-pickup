# Current Schematic-Level Work

**Active schematic authority:** [Synthetic circuit contract](synthetic-circuit-contract.md).  
**Active work sequence:** [Synthetic circuit and oscillator validation roadmap](../../docs/synthetic-validation-roadmap.md).

Only logical circuit definition, net/signal contracts, analytical calculations, deterministic synthetic models, and SPICE/schematic validation are in scope. No selected footprints, package courtyards, PCB outline, placement, routing, or mechanical constraints are included.

The former [Rev A analog-input draft](rev-a-analog-input.md) is obsolete historical material. It is retained for provenance only and must not be used as the current circuit specification.

## Current logical flow

Seven physical strings → nine independent Hall observations (seven string channels plus two outer references) → per-channel analog conditioning → simultaneous ADC acquisition → seven independent oscillator-state estimators → note/bend/release policy → USB MIDI/MPE.

The first active circuit candidate is [the nine-channel Hall AFE and ADS9324 schematic](hall-afe-candidate.md). Its supporting model is signal_processing/hall_afe_design.py. The DRV5055A2, ADS9324, 680 Ω / 3.3 nF passive filter and 96 kSPS sample cadence are candidates and assumptions under test, not yet released selections. Datasheet values, assumptions, calculated values and candidate values remain distinguished in every model and report.
