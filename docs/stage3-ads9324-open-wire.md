# Stage 3 — ADS9324 single-ended open-wire and pull-down sensitivity

**Status: Completed on main in merged PR #121 (`86c4ace`).** Exact-head PR run [#292](https://github.com/mintymelinda/midi-pickup/actions/runs/47039249870) passed on commit `3dfec0b`. The downloaded report artifact is ZIP-clean (SHA-256 `73397f867f696e1fb1adcfa8021d25043c47cf7d2ae98560142a086ccb9e7e9d`); report status is `passed`, all 20 checks are true, and the maximum external-network DC discrepancy is `8.88×10⁻¹⁶ V` against the strict 2 nV threshold. The analytical model and external resistor-network SPICE deck compare TI open-wire-safe guidance with existing Hall/AIN10 networks. No input mode or pull-down value is selected.  
**Authority:** [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md), [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md), TI ADS9324 SBASB22 Rev December 2025, §7.3.7, Figure 7-7 and Table 7-4.

## Datasheet behaviour

TI documents three per-channel input modes:
- Differential: `CM_RANGE_AINn = 000b`.
- Single-ended: `CM_RANGE_AINn = 101b`.
- Single-ended open-wire safe: `CM_RANGE_AINn = 110b`.

When both AINnP and AINnM are open, TI states the output code remains within ±16 LSB of the 0 V reference code. For a single-ended connection with AINnM grounded, TI says an external pull-down resistor RPD is needed to keep the ADC output close to zero when the signal source opens. The single-ended open-wire-safe mode reduces the reported output-code change relative to ordinary single-ended mode.

Table 7-4 gives these open-transition code increments for ±5 V and ±10 V input ranges:

| RPD | Open-wire-safe Δcode | Single-ended Δcode |
|---:|---:|---:|
| 2.5 kΩ | 2 LSB16 | 15 LSB16 |
| 5.0 kΩ | 4 LSB16 | 30 LSB16 |
| 7.5 kΩ | 6 LSB16 | 45 LSB16 |
| 10.0 kΩ | 8 LSB16 | 60 LSB16 |

These are datasheet output-code increments, not values simulated by this external circuit deck. The ambiguous `Open (Hi-Z)` row in Table 7-4 is deliberately excluded. The full both-inputs-open ±16 LSB statement is retained separately and is not conflated with the single-ended RPD table.

## Why the existing channel path makes RPD a real trade-off

The current candidate has an assumed 100 Ω Hall source resistance plus two 680 Ω series resistors. At DC, the capacitors are open, so the positive input sees a 1,460 Ω Thevenin source. AINnM uses a 1.47 kΩ return. Each ADS9324 input is represented as 1 MΩ at DC.

A pull-down from AINnP to analog ground is therefore not “only active during a fault”: it loads the connected Hall signal continuously. The model reports:
- connected Hall DC gain and attenuation relative to the existing no-pull-down baseline;
- the resulting AINP/AINM Thevenin resistance imbalance, as passive source-balance sensitivity only;
- the same pull-down's effect if applied to AIN10, so that the rail monitor is not accidentally loaded by a copy/paste choice.

The AIN10 comparison is deliberately a warning-only case. It is not a recommendation to add a pull-down to the rail divider.

At the nominal zero-field 2.5 V Hall output, the present no-pull-down path has approximately 0.99854 DC gain after the 1 MΩ ADC input load. The candidates reduce that gain. The report gives exact calculated results for each candidate; no pass/fail attenuation limit is invented because the Stage 1 contract does not define one.

## What SPICE verifies

[`ads9324_open_wire_pull_down.cir`](../hardware/spice/ads9324_open_wire_pull_down.cir) contains the external DC resistor networks for:
- the connected Hall path with no RPD and each of the four datasheet candidate values;
- the positive input disconnected, with the same RPD and the 1 MΩ input path;
- the AIN10 divider with no RPD and each candidate value.

[`ads9324_open_wire_study.py`](../signal_processing/ads9324_open_wire_study.py) compares the ngspice operating points against the exact DC divider/Thevenin equations. The test suite also checks the table transcription, monotonic relationships, and report coverage.

This deck does **not** model the ADS9324 internal clamp, PGA, ADC transfer or the internal open-wire-safe code mechanism. In particular, a zero-volt external node with the source disconnected is not presented as proof of the device's output code. That code behaviour comes from TI's datasheet statement/table, not from the passive network simulation.

The datasheet table's single-ended condition grounds AINnM, while this candidate returns AINnM through 1.47 kΩ. The exact table increments are therefore not claimed as measured/calculated silicon results for this particular return network. The model also preserves the 100 Ω Hall source term as an assumption, not a vendor specification.

The ADS9324 input is represented by TI's documented 1 MΩ resistive input path and 10 pF typical capacitance. No switched-capacitor input or sample-clock-dependent kickback/settling model is invented. The 10 pF term is open at DC and is retained in the ngspice deck only for topology completeness.

## Current decisions and acceptance

This increment is a comparison, not a selection. The ADC mode and RPD value remain open until the connected-signal loading, AIN10 consequence, passive return balance and documented open-wire behaviour are reviewed together.

The ngspice-to-analytical operating-point comparison uses an explicit **2 nV absolute tolerance**. The deck sets the ngspice control variable `numdgt=15` inside `.control` so the archived `print` vectors retain 15 significant digits. This is a strict external-network equation cross-check; it is not a tolerance on an ADC macromodel or device behaviour.

The generated report must:
- include a no-pull-down reference plus all four Table 7-4 values;
- reproduce all four open-wire-safe and single-ended Δcode entries and the correct `CM_RANGE` values;
- show finite, monotonic Hall loading and AIN10 divider loading;
- report the induced Thevenin source-balance change without labelling it CMRR;
- pass ngspice-versus-analytical DC comparisons for connected Hall, disconnected Hall and AIN10 nodes;
- preserve explicit non-claims for internal ADC code behaviour, input clamps and physical open-wire faults.

A completed report does not choose a resistor or change the candidate topology. The system-level fault response remains: preserve channel identity, flag the affected observation invalid, and do not let an invalid sample update that channel's oscillator state.

## Reproducing the study

On Ubuntu 24.04 with the workflow's pinned ngspice 42:

```sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_open_wire_study.py' --verbose
python signal_processing/ads9324_open_wire_study.py --output-dir artifacts/stage3-ads9324-open-wire
```

The JSON report records the datasheet table, all calculated candidate values, ngspice version, node measurements, cross-check errors, acceptance checks and model limitations.

## Source

- Texas Instruments, [ADS9324 data sheet SBASB22, December 2025](https://www.ti.com/lit/ds/symlink/ads9324.pdf), §7.3.7, Figure 7-7 and Table 7-4. The data sheet also describes the input architecture as an input clamp and 1 MΩ path to the PGA; the published input-impedance value is not a switched-capacitor sampling-network model.
