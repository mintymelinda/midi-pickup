# Stage 3 — Hall return policy and ADC input-load sensitivity

**Status: Planned increment.** The comparison design is documented here; implementation is being developed on a separate, unmerged branch. No 54-case simulator result or return-policy decision has been accepted on `main` yet.  
**Stack:** This increment follows the 30-case Hall AFE component/source sweep in [PR #115](https://github.com/mintymelinda/midi-pickup/pull/115).  
**Authority:** [Stage 3 tolerance sensitivity guide](stage3-hall-afe-tolerance-sensitivity.md), [Stage 3 nine-channel SPICE guide](stage3-nine-channel-spice.md), [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Purpose

The preceding sweep found that the existing 1.47 kΩ negative return is close to the positive-path Thevenin resistance only near the assumed 100 Ω Hall output resistance. This increment compares three return policies while varying the ADC input resistance used on all ten active observation/monitor inputs.

The TI ADS9324 datasheet, SBASB22 (December 2025), §5.5 *Electrical Characteristics*, page 7, specifies input resistance as **0.8 MΩ minimum, 1.0 MΩ typical and 1.2 MΩ maximum** across all input ranges. The same table specifies **10 pF typical input capacitance**. This sweep uses the published input-resistance limits/typical value and holds capacitance at its typical value. See the [TI ADS9324 datasheet](https://www.ti.com/lit/ds/symlink/ads9324.pdf).

## 54 circuit cases

The sweep combines six Hall source-resistance estimates, three ADC input-resistance sensitivity points, and three return policies:

| Dimension | Values |
|---|---|
| Hall source resistance | 0, 50, 100, 150, 200, 300 Ω |
| ADC input resistance | 0.8, 1.0, 1.2 MΩ |
| Hall and AIN10 return policy | Existing fixed, nominal fixed, selectable nearest 10 Ω |

This produces 54 complete nine-channel + AIN10 netlists at the 5.0 V reference sensor supply. The previously validated 4.5/5.0/5.5 V envelope remains a separate test.

### Return policies

**Existing fixed:** preserve the current 1.47 kΩ Hall negative return and 4.99 kΩ AIN10 negative return.

**Nominal fixed:** use a fixed 1.46 kΩ Hall return (100 Ω + 680 Ω + 680 Ω) and 4.98 kΩ AIN10 return (nearest 10 Ω to the loaded divider's positive Thevenin resistance at 1 MΩ ADC input resistance).

**Selectable nearest 10 Ω:** calculate the positive-path Thevenin resistance for the declared Hall source estimate and select its nearest 10 Ω value. For AIN10, select the nearest 10 Ω value to the loaded divider's Thevenin resistance at the current ADC input-resistance point. This is a comparison policy only; it does not imply a production trim circuit, resistor array or digitally controlled component has been selected.

The Hall comparison keeps all nine channel identities and paths independent. The selected return value is applied consistently to each repeated channel for each scenario; it is not a claim of measured per-channel source-resistance variation.

## Electrical model

Each ADC positive input includes the nine Hall AFE loads or the AIN10 loaded divider, with the selected ADC input resistance in parallel with the fixed 10 pF capacitance. The same ADC input resistance is applied to the negative-input load in the behavioural netlist.

The analytical model is constructed with the same ADC input resistance for each case. Hall DC, channel 1 AC magnitude/phase, channel 1 transient amplitude and AIN10 loaded-divider voltage are compared against ngspice. The report also records positive/negative Thevenin mismatch for both Hall channels and AIN10.

The acceptance limits are model-to-model checks, not device guarantees:
- Hall and AIN10 DC comparison: 2 µV.
- Selectable Hall return mismatch: at most 0.5%.
- Selectable AIN10 return mismatch: at most 0.15%.
- All range, common-mode, independent-channel and transfer checks from the preceding nine-channel model must still pass.

The fixed-return options are not required to satisfy the selectable-return mismatch limit; their mismatch is recorded to support the design decision.

## Evidence interpretation

A lower Thevenin mismatch is directionally useful for passive source balance, but this model does **not** predict ADS9324 CMRR, common-mode rejection, gain error or differential settling. The ADC is represented by resistive/capacitive behavioural loads and a first-order low-bandwidth pole, not its complete switched sampling network or vendor silicon model.

The 0–300 Ω Hall values remain sensitivity inputs, not sourced TI output-impedance limits. A selectable nearest-10 Ω return is an analytical option to compare, not a released implementation.

## Reproducing the run

The CI uses Ubuntu 24.04 and the pinned ngspice 42 package `ngspice=42+ds-3build1`.

```sh
sudo apt-get update
sudo apt-get install --yes ngspice=42+ds-3build1
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_hall_afe_return_load_spice.py' -v
python signal_processing/hall_afe_return_load_spice.py --output-dir artifacts/hall-afe-return-load-spice
```

When the implementation passes exact-head CI, its evidence artifact is expected to contain 54 rendered netlists, ngspice logs, AC/transient traces and `hall-afe-return-load-report.json` with every input-load/return-policy combination.

## Limitations

No vendor DRV5055 or ADS9324 silicon model, noise/quantization, converter switched-input behavior, clamp current, serial conversion, PCB parasitics, physical crosstalk, regulator impedance, magnetic field map or bench validation is represented. No part selection or PCB release is implied.

## Next increment

After reviewing the 54-case report, decide whether the fixed return remains the schematic candidate or whether a selectable/matched return should be carried as an alternative. Only then add the next relevant converter-level model detail or vendor-supported macromodel. Keep physical PCB and fabrication work out of scope.
