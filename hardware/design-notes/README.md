# Historical Hardware Design Notes — Obsolete as Active Designs

**Status:** Archive only. None of the prior revisions, PCB layouts, mechanical assemblies, converter selections, or implementation roadmaps is an active hardware design authority.

The project has reset to [synthetic circuit and oscillator validation](../../docs/synthetic-validation-roadmap.md). Existing notes are kept to preserve engineering provenance, calculations, source references and earlier alternatives. They must not be interpreted as an approved Rev A, Rev B, manufacturing design, or authorization to edit/continue old PCB files.

## Archived design families

| Historical artifact | Archive status | Treatment |
|---|---|---|
| Design Notes 001–016 | Obsolete design decisions / historical calculations | Preserve as evidence; values and topologies are not current selections |
| Design Note 017 — FPGA vs MCU | Obsolete architecture study | Preserve analysis; no FPGA/MCU architecture decision is active |
| Design Note 018 — pickup-side ADC | Obsolete architecture study | Preserve comparison; no ADC placement, package or board decision is active |
| `hardware/kicad/rev-a-controller.*` | Obsolete Rev A controller project | Historical schematic and placement only; do not render, route, DRC-release or extend |
| `hardware/kicad/rev-a-sensor-strip.*` | Obsolete Rev A sensor-strip project | Historical schematic and placement only; do not render, route, DRC-release or extend |
| `docs/rev-a-integrated-master-assembly-roadmap.md` | Obsolete manufacturing roadmap | Superseded by the synthetic-validation roadmap |
| `docs/rev-a-master-interface-control.md` | Obsolete interface contract | Superseded; no current connector/pin contract |
| `docs/hardware-development-roadmap.md` | Obsolete system-level hardware roadmap | Superseded by the synthetic-validation roadmap |
| `docs/baselines/2026-11-30-hall-rev-a-pre-nu-multi.md` | Obsolete protected Rev A baseline | Historical rollback reference only; not an active baseline |
| `hardware/mechanical/*rev-a*` | Obsolete mechanical study | Preserve source and generated files; no physical-envelope work is active |
| `hardware/schematics/rev-a-analog-input.md` | Obsolete schematic draft | Historical concept only; do not copy values without re-derivation |

## Rules for using archived material

1. Historical notes may supply a starting assumption or a source citation, but any reused parameter must be re-derived, re-sourced and marked as an assumption or selected value in the current circuit contract.
2. Old values such as the ADS131M08 input range, 0.64 Hz coupling corner, 7.96 kHz differential filter corner, or 32 kSPS sample rate are not automatically current requirements. They are comparison points until the new circuit trade study closes them.
3. No old `.kicad_pcb`, generated render, mechanical envelope, connector pinout or integrated-master concept is a placement baseline.
4. Preserve files; do not delete, rename, modify or regenerate old PCB layouts as part of synthetic-analysis work.
5. New work belongs in the current schematic-level contract, synthetic models, simulation decks and tests. Footprints, mechanical design, PCB placement and routing are deferred until the roadmap's synthetic release gate is accepted.
