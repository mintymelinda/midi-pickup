# Stage 3 — ADS9324 input-resistance temperature sensitivity

**Status: Implementation in progress on a feature branch.** The 162-case runner and regression are not yet validated or merged.  
**Stack:** This increment follows the validated ADS9324 differential-input model in [PR #117](https://github.com/mintymelinda/midi-pickup/pull/117).  
**Authority:** TI ADS9324 SBASB22 (December 2025), §5.5 *Electrical Characteristics*, page 7; the existing [return/load study](stage3-hall-afe-return-load-sensitivity.md); and [Stage 3 differential-input guide](stage3-ads9324-differential-input.md).

## Datasheet interpretation — keep the two specifications separate

The ADS9324 electrical-characteristics table specifies:

| Parameter | Minimum | Typical | Maximum | Test scope |
|---|---:|---:|---:|---|
| Input resistance, R_IN | 0.8 MΩ | 1.0 MΩ | 1.2 MΩ | All input ranges; min/max values cover −40°C to +125°C, typical at 25°C |
| Input-resistance thermal drift | — | 10 ppm/°C | 30 ppm/°C | All input ranges |
| Input capacitance | — | 10 pF | — | Typical |

The full 0.8/1.0/1.2 MΩ min/typ/max envelope already applies across the specified operating-temperature range. It must **not** be multiplied by the separate thermal-drift coefficient. The prior 54-case study already compares that full R_IN envelope with the three return policies.

This new study instead starts from **1.0 MΩ typical at 25°C**, applies the separate thermal-drift coefficient around that reference, and tests both signs because the table specifies drift magnitude but not the direction of resistance change.

Datasheet source: [TI ADS9324, SBASB22, December 2025](https://www.ti.com/lit/ds/symlink/ads9324.pdf), §5.5, page 7.

## First-order thermal calculation

The model uses:

\[
R_{\mathrm{IN}}(T)=1\,\mathrm{M}\Omega
\left[
1+s\cdot \mathrm{TC}\cdot 10^{-6}(T-25^\circ\mathrm C)
\right]
\]

where TC is 10 ppm/°C typical or 30 ppm/°C maximum, and s is +1 or −1. Both signs are simulated because TI does not specify a direction in the drift table.

| Ambient temperature | Drift case | Input resistance |
|---:|---|---:|
| −40°C | 10 ppm/°C, positive sign | 999.350 kΩ |
| −40°C | 10 ppm/°C, negative sign | 1000.650 kΩ |
| −40°C | 30 ppm/°C, positive sign | 998.050 kΩ |
| −40°C | 30 ppm/°C, negative sign | 1001.950 kΩ |
| 25°C | Reference typical | 1000.000 kΩ |
| +125°C | 10 ppm/°C, positive sign | 1001.000 kΩ |
| +125°C | 10 ppm/°C, negative sign | 999.000 kΩ |
| +125°C | 30 ppm/°C, positive sign | 1003.000 kΩ |
| +125°C | 30 ppm/°C, negative sign | 997.000 kΩ |

This is a first-order bound around the typical reference. It is not an asserted detailed resistance-versus-temperature curve, and it is not stacked on either the 0.8 MΩ or 1.2 MΩ full-temperature limit.

## 162 circuit cases

The sweep combines:
- Six Hall source-resistance sensitivity points: 0, 50, 100, 150, 200 and 300 Ω.
- Nine ADC input-resistance temperature scenarios in the table above.
- Three return policies: existing fixed 1.47 kΩ / 4.99 kΩ, nominal fixed 1.46 kΩ / 4.98 kΩ, and selectable nearest-10 Ω match.

This produces **162 complete nine-channel + AIN10 ngspice cases** at the 5.0 V reference sensor rail. Each drifted resistance is applied consistently to all nine Hall AINP and AINM input loads and to AIN10P and AIN10M. The 10 pF input capacitance remains at its typical value.

The selectable return calculation is recomputed from the actual drifted resistance on every case. The fixed return policies remain fixed.

## Acceptance checks

Each case checks:
- All nine Hall input DC values against the analytical model within 2 µV.
- AIN10 loaded-divider voltage against its analytical value within 2 µV.
- Hall output headroom, ADC input range/common-mode, grounded negative returns and independent channel paths.
- The existing passive-pin AC magnitude/phase and offline composite transient limits.
- The return-path mismatch limits for the selectable nearest-10 Ω comparison.

The resistance-temperature study is an ADC-only sensitivity. It does not change Hall sensor sensitivity, Hall output resistance, magnet remanence, or external resistor/capacitor values with temperature. Those require their own evidence and must not be silently bundled into this study.

## What this does not claim

This is a resistor-equivalent pin-load sensitivity, not a transistor-level or switched-capacitor ADS9324 model. It does not model ADC input clamp leakage, acquisition settling, input-current transients, converter offset/gain thermal drift, SNR/THD temperature change, reference drift, or serial-interface timing. It does not prove that the Hall sensor, magnet and ADC share one temperature. No physical field map, bench validation, CMRR prediction, PCB release or part release is implied.

## Reproducing the run

The CI runner uses Ubuntu 24.04 and the pinned ngspice 42 package ngspice=42+ds-3build1.

\`\`\`sh
sudo apt-get update
sudo apt-get install --yes ngspice=42+ds-3build1
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_hall_afe_input_resistance_temperature_spice.py' -v
python signal_processing/hall_afe_input_resistance_temperature_spice.py --output-dir artifacts/hall-afe-input-resistance-temperature-spice
\`\`\`

The evidence artifact contains the 162 rendered netlists, ngspice logs, AC/transient traces and hall-afe-input-resistance-temperature-report.json, including each temperature, coefficient, drift direction, resulting resistance, return policy and DC/transfer checks.

## Next increment

After this ADC input-load sensitivity passes, examine the documented ADS9324 gain/offset thermal drift and the Hall sensor/magnet temperature model as separate effects. Preserve the distinct device temperatures and evidence classes; do not assume the pickup, magnet and ADC are isothermal.
