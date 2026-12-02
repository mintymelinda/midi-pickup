# Stage 3 — Hall return policy and ADC input-load sensitivity

**Status: Validated on exact PR head (2026-12-02).** Pinned ngspice 42 run `46975904216` passed all 54 cases and the complete repository workflow. The downloaded evidence archive contains 217 entries, passes ZIP integrity, and includes 54 netlists/logs/AC traces/transient traces plus the report.  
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

## Exact-head results

| Return policy | Max Hall return mismatch | Max AIN10 return mismatch | Max Hall DC model error | Max AIN10 DC model error |
|---|---:|---:|---:|---:|
| Existing fixed (1.47 kΩ / 4.99 kΩ) | 11.4458% | 0.42375% | 0.499 µV | 0.444 µV |
| Nominal fixed (1.46 kΩ / 4.98 kΩ) | 12.0482% | 0.2225% | 0.499 µV | 0.444 µV |
| Selectable nearest 10 Ω | 0% | 0.0980% | 0.499 µV | 0.444 µV |

The selectable Hall return is an exact Thevenin match by construction for these six discrete source-resistance inputs; it is not evidence that actual sensor output impedance is known or that a real trim network would improve CMRR. For the fixed options, the existing 1.47 kΩ has a slightly lower worst-case Hall mismatch than the 1.46 kΩ nominal match over the 0–300 Ω sweep.

The ADS9324 input-resistance range changes the loaded AIN10 monitor voltage from **2.48447 V** at 0.8 MΩ to **2.48963 V** at 1.2 MΩ with a 5.0 V sensor rail. For a 100 Ω Hall source and nominal filter, channel 1's 8 kHz analytical magnitude changes by only **0.00480 dB** across the same ADC input-resistance range.

Across all 54 cases, maximum analytical/SPICE disagreement was **9.403×10⁻⁶ dB** for AC magnitude, **3.417×10⁻⁵°** for phase, and **0.00870%** for transient amplitude. All eight top-level report checks passed.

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

The verified `hall-afe-return-load-spice` artifact contains the 54 rendered netlists, ngspice logs, AC/transient traces and `hall-afe-return-load-report.json` with every input-load/return-policy combination.

## Limitations

No vendor DRV5055 or ADS9324 silicon model, noise/quantization, converter switched-input behavior, clamp current, serial conversion, PCB parasitics, physical crosstalk, regulator impedance, magnetic field map or bench validation is represented. No part selection or PCB release is implied.

## Next increment

The 54-case comparison does not justify changing the current schematic candidate. Keep the existing 1.47 kΩ Hall / 4.99 kΩ AIN10 returns as the provisional baseline; the 1.46 kΩ fixed alternative is not better across the full source-resistance sweep, while the selectable nearest-10 Ω option assumes the source resistance is known per channel and is not a released trim topology. No CMRR or gain-error conclusion follows from the passive mismatch metric. The next model increment should compare the complete ADS9324 low-bandwidth differential input response with the digitized TI magnitude/phase characterization while preserving both AINP and AINM source/load paths. Keep physical PCB and fabrication out of scope.
