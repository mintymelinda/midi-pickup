# Stage 3 — Nine-channel Hall AFE and AIN10 SPICE validation

**Status: Validated on exact PR head (2026-12-02).** ngspice 42 exact-head CI run `46963656066` passed all nine Hall observations, AIN10 and three supply cases. The downloaded 13-file evidence archive passed ZIP integrity and its report records all acceptance checks as true.  
**Stack:** This increment is based on the one-channel reference cell in [PR #113](https://github.com/mintymelinda/midi-pickup/pull/113), which passed exact-head ngspice 42 validation.  
**Authority:** [Synthetic circuit and oscillator validation roadmap](synthetic-validation-roadmap.md), [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md), and [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Purpose and scope

The one-channel reference is extended to the complete active logical acquisition set: nine independent Hall observations and the AIN10 sensor-supply monitor. The model preserves the Stage 1 channel map and verifies that all nine observations retain independent signal paths through the ADC input nodes. The six remaining ADS9324 inputs are reserved and are not populated with synthetic signal sources.

The executable deck is [hall_afe_nine_channel.cir](../hardware/spice/hall_afe_nine_channel.cir). The runner [hall_afe_nine_channel_spice.py](../signal_processing/hall_afe_nine_channel_spice.py) runs ngspice at three sensor-supply points, checks all ten active positive/negative ADC input pairs, and compares channel 1's AC/transient response and AIN10's loaded divider voltage with the analytical model. CI publishes the netlists, logs, report and raw traces as the `hall-afe-nine-channel-spice` artifact.

## Channel map

| ADC input | Logical signal | Excitation | Role |
|---|---|---|---|
| AIN1 | STRING_1 | +8 mT DC + 0.001 mT peak at 8 kHz | AC/transient reference channel |
| AIN2 | STRING_2 | −36 mT DC | Negative-field headroom corner |
| AIN3 | STRING_3 | +36 mT DC | Positive-field headroom corner |
| AIN4 | STRING_4 | +6 mT DC | Low-quiescent / minimum-sensitivity corner |
| AIN5 | STRING_5 | −10 mT DC | High-quiescent / minimum-sensitivity corner |
| AIN6 | STRING_6 | 0 mT DC | Zero-field channel |
| AIN7 | STRING_7 | +15 mT DC | Higher-reference field stress |
| AIN8 | OUTER_REFERENCE_LEFT | +0.10 mT DC | Independent outer reference |
| AIN9 | OUTER_REFERENCE_RIGHT | −0.10 mT DC | Independent outer reference |
| AIN10 | V5_SENSOR_MONITOR | Divider from the sensor rail | Loaded sensor-supply monitor |
| AIN11–AIN16 | Reserved | No source | Not assigned in this model |

Every Hall channel is an independent subcircuit instance. Each uses its own field source and channel parameter set. The model does not sum signals before conversion. Only STRING_1 is time-varying; all other Hall inputs and AIN10 are held at DC so their outputs can be checked for unintended transfer of the STRING_1 transient.

## Repeated Hall channel

Each of the nine observations uses the same candidate circuit:

- Bounded ratiometric DRV5055A2 behavioural output, clamped to the declared sensor output rails.
- First-order 20 kHz Hall response.
- Explicit 100 Ω Hall source-resistance assumption.
- Two 680 Ω / 3.3 nF passive sections.
- ADS9324 input loading of 1 MΩ in parallel with 10 pF.
- First-order 25.5 kHz ADC low-bandwidth pole.
- 1.47 kΩ negative-input return to analogue ground, with the 1 MΩ / 10 pF ADC negative-input load.

Per-channel quiescent-ratio and sensitivity values are deterministic minimum/nominal/maximum corner stimuli. They are not a production-lot distribution or a claim that the selected channels physically have those values.

## AIN10 rail monitor

AIN10 uses the Stage 1 candidate divider and return path:

- 10 kΩ from V5_SENSOR to the monitor node.
- 10 kΩ from the monitor node to ground.
- ADS9324 positive-input load of 1 MΩ in parallel with 10 pF.
- First-order 25.5 kHz ADC low-bandwidth pole.
- 4.99 kΩ negative-input return to ground, matching the divider's approximately 5 kΩ Thevenin source.

The loaded DC ratio is calculated as:

[
R_P = 10,	ext{k}Omega parallel 1,	ext{M}Omega
]

[
V_{mathrm{AIN10}} =
V_{mathrm{5V_SENSOR}}
rac{R_P}{10,	ext{k}Omega + R_P}
]

The ideal 0.5 ratio is not used for acceptance. The expected result includes the 1 MΩ input loading.

## Supply cases and assertions

The runner evaluates V5_SENSOR at 4.5 V, 5.0 V and 5.5 V. These are the sensor's recommended supply-range endpoints and nominal reference, not the regulator's proposed ±1% design tolerance.

For every supply case it checks:
- Nine independently computed Hall output values against the actual loaded ADC input values.
- Each Hall output remains within the modelled DRV5055 output rails.
- Every Hall ADC input remains inside the ±5 V single-ended range and the ±2.5 V common-mode limit.
- All nine negative inputs remain at their declared grounded return potential.
- AIN10 matches the loaded divider calculation, remains inside ADC range/common-mode, and has a grounded negative return.

Channel 1 additionally performs a 10 Hz–100 kHz AC comparison and an 8 kHz transient amplitude comparison against the analytical model. The other eight Hall observations and AIN10 must remain within 0.1 µV peak-to-peak during the channel 1 transient.

The measured exact-head results are:

- Worst absolute Hall ADC-node DC disagreement across nine channels and three supplies: **0.50 µV**.
- Worst AIN10 loaded-divider disagreement: **0.41 µV**; expected ratio 0.4975124 with a 1 MΩ input load.
- Channel 1 maximum AC magnitude disagreement: **7.21×10⁻⁸ dB**; phase disagreement: **5.36×10⁻⁷°**.
- Channel 1 transient amplitude disagreement: **0.0084%** worst case.
- Unstimulated Hall channels and AIN10 transient ripple: **0 V peak-to-peak** in the ideal netlist.

The tolerances are software cross-check bounds for this behavioural circuit, not hardware specifications:
- Operating-point agreement: 2 µV.
- AC magnitude disagreement: 0.02 dB.
- AC phase disagreement: 0.2°.
- Transient amplitude disagreement: 2%.
- Unstimulated-channel/monitor ripple: 0.1 µV peak-to-peak.

## Reproducing the run

The CI runner pins Ubuntu 24.04's ngspice 42 package `ngspice=42+ds-3build1` and the project numerical dependencies. On Ubuntu 24.04:

```sh
sudo apt-get update
sudo apt-get install --yes ngspice=42+ds-3build1
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_hall_afe_nine_channel_spice.py' -v
python signal_processing/hall_afe_nine_channel_spice.py --output-dir artifacts/hall-afe-nine-channel-spice
```

Each supply-case directory contains the rendered netlist, ngspice log, AC data and transient data. The root report `hall-afe-nine-channel-spice-report.json` records the simulator version, all per-channel operating points, the monitor calculation, numerical errors, acceptance limits and modelling limitations.

## Limitations and non-claims

This remains an ideal schematic-level behavioural reference:
- DRV5055 and ADS9324 blocks are not vendor silicon macromodels.
- There is no sensor noise, ADC noise, quantization, reference noise, ADC conversion nonlinearity, input clamp current or serial framing.
- V5_SENSOR is an ideal voltage source. Regulator impedance, supply trace impedance, decoupling ESL/ESR and supply-mediated crosstalk are not represented.
- The unstimulated-channel check proves only that the ideal netlist has no unintended direct cross-connection. It does not measure or predict physical crosstalk or PCB coupling.
- The fixed q/s corner fixture is not a channel-yield model.
- The 100 Ω Hall source impedance remains an explicit assumption.
- Component resistor/capacitor tolerance sweeps are covered separately by [the 30-case Hall AFE tolerance study](stage3-hall-afe-tolerance-sensitivity.md); this nine-channel rail-envelope cell uses nominal component values.
- No physical magnetic field solution, displacement calibration, bench validation or PCB release is claimed.

## Next increment

The nine-channel nominal-value cell is validated. The next increment adds 16 independent filter R/C corners (±1% resistors, ±5% capacitors), six Hall source-resistance points (0–300 Ω), and eight AIN10 divider/return ±1% corners. These passive/source corners are evaluated at the 5 V reference supply; the separate nine-channel rail sweep already validates 4.5/5.0/5.5 V. Each tolerance case is propagated through both the ngspice netlist and the analytical reference. Keep each channel's ADC identity and source path independent. PCB, footprint, placement, routing and fabrication remain out of scope.
