# MIDI Pickup

**Product:** Seven-string polyphonic guitar-to-USB-MIDI with independent per-string pitch expression.  
**Current development phase:** Schematic-level circuit definition and synthetic signal/circuit validation.  
**Active hardware revision:** None. All previous Rev A and alternative PCB/assembly designs are obsolete and retained only as historical reference.

## Current direction

The physical strings are the oscillators. The nine-sensor Hall array observes seven strings independently plus two outer reference channels. DSP research will maintain an adaptive harmonic oscillator state for each string and convert the state into MIDI note, pitch-bend and release events. The product remains MIDI; direct audio synthesis is not a goal.

The project will finish and synthetically validate the circuit and end-to-end signal model before starting component-footprint, mechanical-fit, or PCB-layout work. No PCB geometry, placement, routing, panelization, fabrication, or physical hardware design is currently in scope.

## Source of truth

- [Synthetic circuit and oscillator validation roadmap](docs/synthetic-validation-roadmap.md) — authoritative work sequence, scope boundary, acceptance gates and CI policy.
- [Oscillator-state estimation research](docs/oscillator-state-estimation-research.md) — literature findings, proposed state model and estimator comparison.
- [Synthetic circuit contract](hardware/schematics/synthetic-circuit-contract.md) — logical circuit/signal contract with parameter provenance; no footprints or layout.
- [Hall AFE candidate schematic](hardware/schematics/hall-afe-candidate.md) — nine DRV5055 channels (A2 baseline, A3 comparison), ADS9324 ADC candidate, passive filter and 96 kSPS trade study.
- [Synthetic string model](signal_processing/synthetic_model.py) — deterministic string, sensor-array and ideal ADC ground-truth model.
- [Hall AFE circuit model](signal_processing/hall_afe_design.py) — loaded RC ladder, Hall/ADC range, noise, alias and data-rate checks.
- [Offline harmonic-state prototype](signal_processing/harmonic_state_model.py) and [short-window study](signal_processing/harmonic_state_study.py) — finite-window weighted-least-squares research; the current study corpus is explicitly marked as a legacy acquisition model, not the active #78 AFE.
- [DSP-aligned parts audit](docs/dsp-aligned-parts-audit.md) — current Hall suffix, ADC, sample-rate, and analog-front-end trade study; no part is released by the audit.

## Fast pull-request validation

The `Synthetic model validation` GitHub Actions workflow runs on each relevant pull-request update. It checks the deterministic plant, Hall AFE and offline harmonic-state model tests, then uploads machine-readable characterization reports. The harmonic-state study remains a research diagnostic on its documented legacy 32 kSPS corpus; it is not an ADS9324 end-to-end validation. Archived CAD, PCB-render, mechanical, ADC and firmware jobs are not part of this gate.

Run locally:

```sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_synthetic_model.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_design.py' -v
python -m unittest discover -s signal_processing -p 'test_harmonic_state_model.py' -v
python signal_processing/harmonic_state_study.py --report artifacts/harmonic-state-study.json
python signal_processing/hall_afe_study.py --report artifacts/hall-afe-design-study.json
```

## Historical designs

All previous Rev A controller/sensor-strip layouts, integrated-master plans, pickup-side ADC alternatives, FPGA/MCU architecture studies, mechanical reference models and legacy schematic drafts are obsolete as active designs. Their files remain in the repository for provenance and research only. See [the historical design register](hardware/design-notes/README.md).

**Important:** synthetic-model success is not bench validation. Physical sensor response, magnet geometry, actual component noise, device stability, ADC performance, mechanical fit and real-instrument behaviour remain unproven until later physical validation is authorized.
