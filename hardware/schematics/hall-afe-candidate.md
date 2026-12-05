# Hall Front-End and ADC Candidate — Schematic-Level Design

**Status:** Candidate topology and parameter set for synthetic co-validation. Not a released circuit or final part selection.  
**Authority:** [Synthetic Circuit and Oscillator Validation Roadmap](../../docs/synthetic-validation-roadmap.md) and [Synthetic Circuit Contract](synthetic-circuit-contract.md).  
**Scope:** Electrical topology, logical nets, operating ranges, analytical transfer functions and deterministic model tests only. No package/footprint decisions, pin-number wiring, board geometry, placement, routing or mechanical work.

**Connected schematic capture:** [active-multipickup.kicad_sch](active-multipickup.kicad_sch) is the current logical KiCad drawing for this candidate. Its ADS9324 and Teensy symbols use logical pin identifiers only; package pin numbers, footprints and regulator implementation remain unassigned.

## 1. Candidate architecture

- **Sensor candidate:** nine identical TI DRV5055-family linear Hall sensors operated from a regulated 5.0 V sensor rail; A2 remains the baseline and A3 is now a required sensitivity comparison.
- **ADC candidate:** one TI ADS9324, configured for sixteen simultaneous 16-bit channels, with single-ended inputs for the Hall observations.
- **Acquisition:** 96 kSPS simultaneous sample cadence as the current candidate. The converter supports up to 1 MSPS/channel; 64 and 128 kSPS remain comparison points.
- **Signal channels:** seven independent string sensors plus two independent outer reference sensors. No pre-ADC averaging or summing.
- **Monitoring:** one spare ADC channel measures the 5 V sensor rail through a 1:2 divider. This allows digital normalization of the ratiometric Hall outputs.
- **Remaining ADC channels:** six reserved; no current assignment.

This candidate is intentionally different from the retired Rev A circuit. It does not carry forward the ADS131M08, 3.3 V Hall supply, AC-coupled VCM network, or old single-pole input RC values.

## 2. Why these candidates fit the electrical problem

### DRV5055A2 baseline at 5 V; compare A3

TI's DRV5055 Rev C datasheet gives the A2 option, at 5 V and 25°C:

| Parameter | Datasheet value |
|---|---:|
| Quiescent output | 2.43–2.57 V |
| Sensitivity | 47.5–52.5 mV/mT; 50 mV/mT typical |
| Linear magnetic range | ±42 mT minimum linear sensing range at 25°C (per datasheet footnote) |
| Linear output range | 0.2 V to VCC − 0.2 V |
| Sensing bandwidth | 20 kHz typical |
| Propagation delay | 10 µs typical |
| Input-referred noise density | 130 nT/√Hz typical |
| Integrated input-referred noise | 0.12 mTpp typical |
| Output drive | ±1 mA |

At the candidate 5.0 V rail, A2 remains the sensitivity baseline, but the operating target is deliberately guarded to **±36 mT** until a real magnetic field map exists. A2's ±42 mT minimum linear range leaves only 6 mT of margin against that assumed envelope. DRV5055A3 provides 25 mV/mT typical sensitivity and an ±85 mT minimum linear range at 5 V; it is now the lead comparison because the present synthetic noise budget predicts only a modest total-noise penalty while providing substantially more field headroom. Neither suffix is selected until the static magnet bias and peak string-motion field are modelled.

The candidate supply target is 5.0 V ±1%. The 5 V rail must be clean, regulated and measured. Because the Hall output and sensitivity are ratiometric to its supply, the tenth ADC channel monitors that rail so the estimator can normalize channel gain/offset against the actual supply.

### A3 comparison and datasheet items requiring clarification

At 5 V, DRV5055A3 is 25 mV/mT typical with an ±85 mT minimum linear range at 25°C. Its 20 kHz bandwidth and 130 nT/√Hz typical input-referred noise density are the same family-level specifications used in the A2 comparison. The detailed variant comparison and estimated A2/A3 noise trade are in the [DSP-aligned parts audit](../../docs/dsp-aligned-parts-audit.md).

The June 2026 Rev C datasheet also contains two unresolved inconsistencies that affect selection and power budgeting:
- The A8 feature bullet states ±75 mT, but the detailed 5 V magnetic-characteristics table states ±32.5 mT. Do not use A8 until TI confirms the intended linear range.
- The 5 V operating-current table gives 3 mA typical / 5 mA maximum, while the typical current-vs-temperature graph is approximately 6.1 mA near room temperature. Do not close the sensor-rail power budget until TI clarifies this conflict; model both interpretations in the meantime.

### ADS9324

TI's ADS9324 datasheet (SBASB22, December 2025) specifies:
- Sixteen simultaneous-sampling, 16-bit SAR channels; up to 1 MSPS/channel.
- Single-ended or differential input modes.
- 1 MΩ input resistance per analog input path.
- Single-ended ranges including ±5 V, with single-ended common-mode range of ±range/2.
- A programmable low-bandwidth analog input filter with 25.5 kHz typical −3 dB bandwidth and 6.2 µs typical phase delay.
- 87 dB typical SNR in single-ended low-bandwidth ±5 V mode.
- 5 V and 1.8 V analog rails plus a 1.8–3.6 V digital I/O rail.

The ADS9324 is the preferred candidate for the first uniform nine-channel circuit because every Hall signal can use the same voltage-input path. The 24-bit ADS9308V8I is retained as a comparison only: its eight voltage-sense plus eight current-sense input partition is less uniform for nine equivalent Hall voltage signals, and TI still labels it PREVIEW.

Neither ADC is a final selection until the full circuit model, noise budget, timing, data framing and availability gates close.

## 3. One logical Hall channel (repeat nine times)

    +5V_SENSOR
       |
      DRV5055A2
       | OUT
       +---- R_AFE_1 680R ----o---- R_AFE_2 680R ----o---- ADC_AINnP
                              |                      |
                           C_AFE_1                C_AFE_2
                             3.3nF                  3.3nF
                              |                      |
                             AGND                   AGND

    ADC_AINnM ---- R_MATCH 1.47k ---- AGND

The two series resistors and shunt capacitors form a passive two-pole low-pass ladder. The ADC's 1 MΩ input is included as the final-stage load in the transfer calculation. The negative input is grounded through a resistor selected to approximately match the positive path's source impedance, as TI recommends for single-ended measurement offset control.

**Nominal resistor matching calculation:**

Rsource + R_AFE_1 + R_AFE_2 = 100 Ω + 680 Ω + 680 Ω = 1.46 kΩ

The 1.47 kΩ return resistor is within 0.7% of that nominal source impedance. The 100 Ω Hall output resistance is an explicit modelling assumption, not a sourced DRV5055 output-resistance specification; the simulation sweeps it and must be updated if the actual source impedance is established.

All nine channels have the same logical topology and nominal values. Their analog signals remain independent to the ADC.

## 4. ADC mode and channel contract

Configure AIN1–AIN9 as **single-ended ±5 V** inputs:
- AIN1–AIN7: seven string Hall outputs.
- AIN8: left outer Hall reference.
- AIN9: right outer Hall reference.
- AIN10: sensor rail monitor.
- AIN11–AIN16: reserved.

For single-ended mode, the negative input is held at ground through the matched source resistor. The maximum common-mode voltage is half the selected input range. At the ±36 mT design field limit, the modeled Hall output is approximately 0.516–4.486 V over rail, quiescent and sensitivity corners. Thus the maximum ADC common-mode voltage is approximately 2.243 V against the ±2.5 V limit, and the positive input retains more than 0.5 V to the +5 V conversion limit.

The nominal ADC LSB at ±5 V is:

10 V / 65536 = 152.6 µV

At 50 mV/mT sensor sensitivity this corresponds to approximately **3.05 µT per code**. This is a quantization step, not the system's effective magnetic resolution; Hall noise is materially larger.

### Sensor supply monitor (AIN10)

Use a 10 kΩ / 10 kΩ divider from +5V_SENSOR to AGND. The ideal node is 2.5 V. The ADS9324's 1 MΩ input loads the divider, giving a modeled ratio of about 0.4975 rather than exactly 0.5. AIN10's negative input uses a 4.99 kΩ return resistor to approximately match the divider's 5 kΩ Thevenin impedance. Calibrate the loaded ratio in the model and retain resistor tolerance in the corner sweep.

## 5. Sampling rate and anti-alias trade

The current target is **96 kSPS** per channel:
- Nyquist frequency: 48 kHz.
- The DRV5055 sensor bandwidth is 20 kHz typical.
- The ADS9324 low-bandwidth analog filter is 25.5 kHz typical.
- The external passive filter has a nominal two-pole corner of approximately 24 kHz when loaded by the ADS9324 input.

The synthetic transfer model gives:

| Frequency | Combined Hall + passive AFE + ADC attenuation (nominal) |
|---:|---:|
| 8 kHz | approximately −1.5 dB |
| 10 kHz | approximately −2.3 dB |
| 32 kHz | approximately −13.8 dB |
| 48 kHz (96 kSPS Nyquist) | approximately −22 dB |

A 64 kSPS cadence has only about 14 dB combined attenuation at its 32 kHz Nyquist point and does not meet the present 20 dB synthetic alias-attenuation target. A 128 kSPS cadence improves the Nyquist guard further but increases raw data throughput. The 96 kSPS choice is a working compromise, not a hardware lock.

### ADC serial frame and controller data budget

The ADS9324 output interface does not have a ten-channel mode. The supported channel modes are 2, 4, 8 and 16; this candidate uses all sixteen output channels so AIN1–AIN10 are available while AIN11–AIN16 remain reserved. TI specifies that a 16-bit conversion result is output MSB-first in a 24-bit serial packet when oversampling is disabled.

At 96 kSPS, the selected four-lane D7:D4 candidate therefore requires:
- 16 channels × 24 packet bits = 384 serialized bits per conversion.
- 384 / 4 = 96 SCLK cycles per conversion frame.
- 36.864 Mbit/s full-frame serial payload, or 9.216 Mbit/s of data on each of four lanes.
- 9.216 MHz is the data-only SCLK lower bound. Conversion-ready timing, CS setup/hold, transfer scheduling and inter-frame margin require a faster actual SCLK. The ADS9324 SCLK maximum is 60 MHz.
- At the device's 60 MHz SCLK maximum, the 96-clock data transfer itself takes 1.6 µs; this is a theoretical transfer-time floor, not a controller timing result.

The earlier 15.36 Mbit/s (ten assigned 16-bit values) and 24.576 Mbit/s (sixteen 16-bit values) figures are conversion-information payload estimates only. They do not include the 24-bit channel packet framing and must not be used as the serial wire rate. Actual controller throughput remains unproven.

The complete net-level interface, power domains, ADC reference network, reset, startup and fault semantics are in the [Stage 1 electrical interface contract](../../docs/stage1-electrical-interface-contract.md), with its machine-readable source in [stage1-electrical-interface.json](stage1-electrical-interface.json).

## 6. Noise and timing estimates

The synthetic model integrates the DRV5055A2's 130 nT/√Hz typical input-referred noise density through the sensor pole, external RC ladder and ADC low-bandwidth pole. It estimates approximately 0.10 mTpp sensor noise at the output of the modeled chain, compared with the datasheet's 0.12 mTpp full-bandwidth figure. The ADC's 87 dB typical SNR in single-ended low-bandwidth ±5 V mode corresponds to roughly 0.158 mVrms at the ±5 V range, or about 0.00316 mTrms when referred through the nominal 50 mV/mT Hall sensitivity. These are first-order typical estimates, not a guaranteed total-noise specification.

The model reports these timing terms separately:
- DRV5055A2 10 µs datasheet propagation-delay metric.
- Sensor 20 kHz first-order phase model.
- External passive filter low-frequency group delay, approximately 7.4 µs nominal.
- ADS9324 6.2 µs typical low-bandwidth phase delay.

The propagation-delay metric may overlap some of the sensor's small-signal response. Do not simply add all numbers and call the result a measured end-to-end latency; keep each component visible until the sensor/ADC timing definitions and eventually bench traces establish the correct alignment.

## 7. Synthetic acceptance checks added

The Python model checks:
- Hall supply, quiescent ratio, sensitivity and magnetic-field corner combinations.
- Sensor linear-output rail headroom and ADC ±5 V / single-ended common-mode headroom.
- ADC quantization and magnetic units-per-code.
- Loaded sensor-rail divider ratio.
- Exact two-node passive RC transfer with 1 MΩ input load.
- Resistor ±1% and capacitor ±5% corners.
- Combined sensor/AFE/ADC passband loss and Nyquist attenuation.
- Sensor noise integrated through the modeled transfer, with ADC SNR and quantization estimates.
- Sample-rate and raw transport data-rate accounting.

The fast PR workflow runs these checks and uploads the hall-afe-design-study.json report.

## 8. Unresolved before schematic closure

1. Confirm the actual Hall source impedance and its frequency dependence, then update the matched AINnM return and RC transfer corners.
2. Sweep A2/A3/A4 variants against a magnetic-field envelope; the final sensitivity option depends on static magnet bias plus peak string excursion.
3. Replace the first-order Hall and ADC analog-filter approximations with validated vendor transfer curves or models.
4. Include ADC input-noise spectral density under the exact sample-rate, input-range and low-bandwidth configuration rather than relying only on typical SNR.
5. Add channel-to-channel sensor sensitivity/offset spread and temperature corners.
6. Add independent common-mode ambient field, spatial magnetic coupling and measured sensor response maps.
7. Confirm the ADC conversion/serialization timing at 96 kSPS and compare 64/96/128 kSPS with the oscillator-state estimator.
8. Complete schematic connectivity checks and a circuit-level SPICE co-simulation using sourced device models where available.

**No physical design work is authorized by this document.** Footprints, package geometry, PCB placement, routing, enclosure fit and mechanical details remain deferred until the synthetic circuit gates close.

## Datasheet sources

- TI, [DRV5055 Ratiometric Linear Hall Effect Sensor, Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), revised June 2026. See the electrical/magnetic characteristics and noise/bandwidth specifications.
- TI, [ADS9324 16-Channel, 16-Bit, 1MSPS Simultaneous-Sampling SAR ADC With Integrated AFE, SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), December 2025. See input range/mode, input impedance, analog LPF, phase-delay, SNR and interface specifications.
