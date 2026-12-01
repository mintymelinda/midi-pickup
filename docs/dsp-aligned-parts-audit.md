# DSP-Aligned Sensor and Acquisition Parts Audit

**Status:** Evidence-based parts review; no part is released or locked by this document.  
**Date:** 2026-12-01  
**Authority:** The schematic-only scope in [the synthetic validation roadmap](synthetic-validation-roadmap.md).  
**DSP basis:** [PR #76 — model-based DSP roadmap](https://github.com/mintymelinda/midi-pickup/pull/76), which is still open as of this audit. Its branch is the newer proposed DSP direction; the current main-branch circuit roadmap has not yet been reconciled with it.  
**Scope:** Sensor and ADC technology, analog signal-chain assumptions, sample-rate and channel requirements. No footprint, package-for-layout, PCB, mechanical, or physical implementation work.

## 1. Executive decision

**Keep the TI DRV5055 family and ADS9324 as the lead architecture, but reopen the DRV5055 sensitivity suffix and stop treating the current A2 + 96 kSPS values as final.**

The most useful next comparison is **DRV5055A2 versus DRV5055A3**, not a wholesale change to another Hall technology.

- **A2 remains viable** if the maximum field actually seen by each sensor is comfortably below ±42 mT.
- **A3 is the stronger provisional choice** if the existing ±36 mT design envelope is retained: it expands the 5 V linear range to ±85 mT while preserving the family’s 20 kHz typical bandwidth and 130 nT/√Hz typical input-referred noise specification. Its voltage sensitivity halves from 50 to 25 mV/mT, but the present model is Hall-noise-dominated, so the estimated total magnetic noise increases only modestly.
- **A4 is a reserve option**, not the default: use it only if field mapping shows that ±85 mT is insufficient or if a lower voltage-per-field response is specifically useful.
- Do not choose A8 from the headline feature bullet: the June 2026 Rev C datasheet is internally inconsistent. Its feature summary says ±75 mT, but the detailed 5 V magnetic-characteristics table states ±32.5 mT. Resolve that with TI before considering A8.

There is no production Hall alternative identified in this review that clearly beats the DRV5055 on the combination that matters here: continuous analog output, sufficient bandwidth, low magnetic noise, useful bipolar range, straightforward channel matching, low supply current, and current product status.

## 2. What the new DSP actually asks of the acquisition chain

The new research direction treats each physical string as an oscillator and maintains its phase, fundamental frequency, harmonic amplitudes/phases, excitation, and damping. The offline harmonic-state prototype uses up to eight integer-related modes and the benchmark corpus currently processes seven independent string streams at 32 kSPS. These are research baselines, not yet a final embedded input contract.

The implications for parts selection are:

1. **Preserve independent string channels.** Do not sum sensor channels before conversion.
2. **Preserve phase and timing alignment.** Simultaneous sampling and repeatable channel transfer are more useful than nominal ADC bit depth alone.
3. **Keep the analog path flat through the useful harmonic band.** The current harmonic-state fixtures model partials through roughly 8 kHz at a 1 kHz fundamental. The final passband must also account for higher playable fundamentals and attack energy; 8 kHz is not a final upper-frequency requirement.
4. **Keep a low and characterized group delay.** Sensor propagation, analog poles, ADC analog filtering, any internal averaging, and any host decimation must be modelled separately and then combined without double-counting.
5. **Do not spend power and bandwidth without a DSP use case.** A 100–400 kHz sensor is not automatically better than a 20 kHz device when the current useful modeled partial band is in the single-digit kilohertz.
6. **Treat reference channels as evidence-gated auxiliaries.** The DSP maintains seven string states, but that alone does not prove the two outer Hall observations are redundant. They may provide ambient-field, edge, or coupling evidence. Keep the nine-position concept in the comparison until synthetic ablation tests establish whether those two observations improve attribution or interference rejection.
7. **Treat 32 kSPS as the current DSP processing cadence, not automatically the required raw ADC rate.** Acquiring faster and digitally low-pass filtering/decimating to 32 kSPS may preserve attack information and improve alias rejection. That needs an explicit 96→32 kSPS co-simulation rather than an assumption.

PR #76 is still open, while main currently contains the earlier nine-sensor / 96 kSPS / ADS9324 candidate. This audit deliberately reconciles the proposed DSP direction with that candidate without silently changing the active circuit.

## 3. Hall sensor comparison

### DRV5055 sensitivity options at 5 V

The current TI Rev C table gives these 25°C values:

| Variant | Typical sensitivity | Linear magnetic range | Assessment |
|---|---:|---:|---|
| DRV5055A1 | 100 mV/mT | ±21 mT | Reject for the current ±36 mT envelope |
| DRV5055A8 | 66.6 mV/mT | ±32.5 mT in detailed table | Do not select until TI resolves the datasheet conflict; table fails ±36 mT |
| DRV5055A2 | 50 mV/mT | ±42 mT | Current baseline; only 6 mT nominal range margin against ±36 mT |
| DRV5055A3 | 25 mV/mT | ±85 mT | Best provisional trade if ±36 mT is a credible design envelope |
| DRV5055A4 | 12.5 mV/mT | ±169 mT | Keep only as a high-field fallback |

The family has 20 kHz typical sensing bandwidth, 10 µs typical propagation-delay metric, and 130 nT/√Hz typical input-referred noise density at 5 V. The magnetic-characteristics table describes the listed linear ranges as the minimum linear range at 25°C after accounting for maximum quiescent and sensitivity tolerances. The A versions compensate sensitivity drift of the magnet; the Z versions do not. Retain the A suffix for this magnetic-string application unless the temperature behaviour of the actual magnet system proves that compensation is unnecessary.

**Supply-current discrepancy:** the June 2026 Rev C electrical-characteristics table lists 3 mA typical / 5 mA maximum at 5 V, but the same revision’s typical-current-vs-temperature graph is about 6.1 mA near room temperature and rises to roughly 6.5 mA at 120°C. These statements conflict. Do not use either number as a closed rail budget; ask TI to clarify and carry both interpretations in the model until resolved.

### Why A3 is worth promoting

The earlier candidate used ±36 mT as a guarded field envelope. Against that envelope:

- A2 provides ±42 mT: 6 mT nominal margin.
- A3 provides ±85 mT: 49 mT nominal margin.

At the same ADS9324 ±5 V input range, the 16-bit ideal code width is 152.6 µV. Its equivalent field step is about 3.05 µT/code with A2 and 6.10 µT/code with A3. Those values are quantization steps, not system resolution.

A first-order comparison using the current modeled analog noise bandwidth (about 13.4 kHz), the DRV5055 130 nT/√Hz typical input-referred noise, and the ADS9324 87 dB typical single-ended SNR at ±5 V gives:

| Estimate | A2 | A3 |
|---|---:|---:|
| Hall noise, RMS, referred to field | ~15.0 µT | ~15.0 µT |
| ADC SNR noise, RMS, referred to field | ~3.2 µT | ~6.3 µT |
| Ideal quantization noise, RMS, referred to field | ~0.9 µT | ~1.8 µT |
| RSS total, RMS, referred to field | ~15.4 µT | ~16.4 µT |

This simplified calculation predicts only about a 6–7% increase in total input-referred RMS noise for A3, because the modeled Hall noise dominates. It does **not** include a vendor noise spectrum for the ADS9324, all resistor noise, magnetic geometry, real string signal amplitude, or correlated interference. It is a comparison estimate, not a guaranteed noise figure.

The important conclusion is not “A3 is always better.” It is that **A2’s higher voltage sensitivity is not worth keeping automatically when the current field envelope leaves only 6 mT of linear-range margin**. A3 should be the lead candidate until a magnetic-field model proves that A2 has adequate headroom.

### Competing analog Hall families

| Part/family | Datasheet facts relevant here | Audit outcome |
|---|---|---|
| Allegro A1308/A1309 | 20 kHz typical bandwidth; about 0.15 µT/√Hz input-referred noise density in the higher-sensitivity settings; 3 Ω typical DC output resistance; about 9 mA typical supply current | No clear improvement over DRV5055: noise is slightly higher and bandwidth is the same. Its low output resistance is attractive, but its 9 mA current is higher than either DRV5055 current interpretation; the DRV current discrepancy must be resolved before making an exact ratio comparison. |
| Melexis MLX90251 | Programmable ratiometric linear Hall output; 2.6–210 mV/mT sensitivity range; programmable filtering and quiescent point; step response ranges from about 32 µs to 264 µs typical depending on gain setting | Useful for a highly customized, calibrated observation function, but the documented step response is slower than the DRV5055’s 10 µs propagation-delay metric. Programming and calibration complexity are not justified by the current DSP requirements. |
| ABLIC S-5611A | 100/200/400 kHz selectable bandwidth; 1.25 µs typical response at 400 kHz; 0.09 µT/√Hz typical input-referred noise at 10 kHz; 1 Ω typical / 4 Ω max output resistance; 19 mA typical supply current | Best high-speed/noise benchmark to test in a lab model, **not a production recommendation**. At 19 mA each, nine sensors would draw about 171 mA typical. For comparison, the two conflicting DRV5055 datasheet current figures imply 27 mA or roughly 55 mA for nine sensors, pending clarification. ABLIC currently lists it as ACTIVE NRND (not recommended for new design). Its much wider bandwidth is not currently justified by the modeled harmonic band. |
| NVE AA-series analog GMR bridge | AA002-02: 0.15–1.05 mT linear field-magnitude range, 36 mV/V/mT typical bridge sensitivity, about 5 kΩ bridge resistance | Not a drop-in Hall replacement. Its much narrower operating-field range and bridge output would require a different bias/gain/noise architecture. Keep as a future research branch only if magnetic-field modelling shows a suitably low and controllable field at the sensing element. |

**Hall recommendation:** retain DRV5055 as the technology; promote A3 beside A2 as the live suffix comparison. Do not promote S-5611A or the bridge GMR family into the candidate BOM.

## 4. ADC and acquisition comparison

### ADS9324 remains the lead ADC candidate

The ADS9324 is a 16-channel, 16-bit simultaneous-sampling SAR with up to 1 MSPS/channel, 1 MΩ analog input impedance, programmable input ranges and analog bandwidth, system offset/gain/phase calibration, and 1-, 2-, 4-, or 8-lane serial output. It can service nine Hall observations plus one rail-monitor observation while retaining spare channels.

Its low-bandwidth analog filter is typically 25.5 kHz (−3 dB) at ±5 V and has 6.2 µs typical phase delay. Wide-bandwidth mode is much higher, about 325 kHz at ±5 V. Keep the low-bandwidth mode in the candidate until the complete analog-plus-digital anti-alias model proves otherwise.

The device is a **16-bit SAR**. Its selectable 24-bit output word / oversampling modes must not be mistaken for a native 24-bit SAR conversion. The datasheet reports 87 dB typical single-ended SNR in low-bandwidth ±5 V mode. The higher SNR associated with block averaging is tied to lower output rates and the selected oversampling configuration; the host model must represent the exact selected mode and its filter delay.

The ADC's ±5 V input range is differential (AINP−AINM). In single-ended mode its common-mode limit is ±range/2, so the existing design must check both the differential range and the average of the input-pin voltages. TI also recommends matching the external source impedances on AINP and AINM to reduce offset contribution. Do not treat the present 1.47 kΩ return match as closed until the Hall source resistance and the frequency-dependent Thevenin impedance of the complete RC path have been modelled.

### ADS131M08 remains a useful but narrower comparison

The ADS131M08 is an active 8-channel, 24-bit simultaneous delta-sigma ADC with up to 32 kSPS and 101 dB SNR at gain 1. It aligns naturally with the proposed 32 kSPS DSP cadence and has channel phase calibration, but it cannot carry nine Hall observations plus the sensor-rail monitor. Fitting seven string sensors plus one monitor would use every channel and would require dropping both outer references or choosing another acquisition architecture. Its input-voltage range and 3.3 V supply domain also require a separate front-end range/bias design for a 5 V DRV sensor output.

**ADC recommendation:** keep ADS9324 as the lead for the nine-observation architecture. Retain ADS131M08 as a comparison only if reference-channel tests demonstrate that seven string channels plus one auxiliary channel are sufficient.

## 5. Sampling-rate correction: 32 kSPS DSP does not imply 32 kSPS raw acquisition

The proposed DSP corpus currently processes at 32 kSPS. That does not require the ADC to sample only at 32 kSPS.

Recommended next experiment:

1. Acquire each active analog channel at 96 kSPS with the ADS9324 in its no-block-averaging mode.
2. Apply a deterministic, linear-phase or otherwise characterized digital low-pass filter at the 96 kSPS rate.
3. Decimate by three to a 32 kSPS stream for the oscillator observer.
4. Compare against direct 32 kSPS and alternative raw rates using the same transients, high-partial, bend, chord, noise and crosstalk fixtures.
5. Measure passband loss through the modeled highest useful partial, alias energy folded into the 0–16 kHz band, channel skew, group delay, note-on availability, and data-transfer/compute load.

The current candidate’s nominal Hall + passive RC + ADS low-bandwidth chain gives roughly −22 dB at the 48 kHz Nyquist point for 96 kSPS, but only roughly −5 dB near the 16 kHz Nyquist point for direct 32 kSPS conversion. A direct 32 kSPS path therefore needs a stronger analog anti-alias filter or a different ADC filtering configuration. An oversampled 96→32 path is the cleaner experiment, not an already-proven selection.

The earlier 16-bit figures (10.75 Mbit/s for seven strings, 13.82 Mbit/s for nine Hall observations, and 15.36 Mbit/s including the rail monitor) are **conversion-information payloads**, not the ADS9324 serial wire budget. TI SBASB22 specifies that a 16-bit conversion result is serialized in a 24-bit packet when oversampling is disabled. The ADC channel modes are 2, 4, 8 or 16, not 10. With all 16 output channels selected, a 24-bit packet and four lanes D7:D4 require 384 serial bits / 96 SCLK cycles per conversion. At 96 kSPS this is 36.864 Mbit/s total, or a 9.216 MHz data-only SCLK lower bound. Add conversion-ready timing, CS setup/hold and controller scheduling margin before selecting an actual clock. This corrected framing is represented in the Stage 1 contract and Hall AFE model; no controller timing result is claimed.

## 6. AFE and support-component audit

The current 680 Ω + 680 Ω / 3.3 nF + 3.3 nF passive ladder is a candidate filter, not a fixed design value. Keep the topology as an initial model but reopen exact values after comparing:

- Full analog transfer and phase of the DRV5055 and ADS9324 filter modes, not only a cascade of nominal first-order poles.
- Noise from both series resistors and both shunt capacitors, plus the ADC input and reference noise.
- Sensor source resistance across plausible values. TI specifies ±1 mA output drive, but this is not an output-resistance specification. The current 100 Ω source-resistance value is an unsupported assumption; sweep it (for example 0–300 Ω) and test AINP/AINM impedance matching over frequency.
- ADC input resistance tolerance (0.8–1.2 MΩ) and 10 pF input capacitance.
- Channel-to-channel sensitivity, offset, phase, bandwidth and temperature mismatch.
- Clipping, recovery, startup settling, sensor power sequencing and sensor disconnect/open-wire faults.
- Sensor rail monitoring and normalization of the ratiometric output. Keep the monitor as a candidate signal; verify its incremental value against a shared reference measurement/calibration approach.

The ADC's PGA already includes an input clamp, low-pass filter and input driver. Do not add active amplifiers or protection parts by habit; justify each with headroom, noise, settling and fault calculations.

## 7. Proposed candidate disposition

| Item | Current status | Recommended status after audit |
|---|---|---|
| Hall technology | DRV5055A2 lead | Keep DRV5055 family; compare A2 vs A3; A3 provisional lead under ±36 mT envelope |
| Hall source impedance | 100 Ω assumption | Unresolved; parametric sweep until sourced |
| Hall output sensitivity | A2 50 mV/mT | Compare A2 50 and A3 25 mV/mT using identical noise and field fixtures |
| ADC | ADS9324 | Keep as lead for nine sensors plus monitor |
| ADC comparator | ADS131M08 | Retain only for a reduced eight-channel architecture study |
| ADC raw sample rate | 96 kSPS candidate | Keep as oversampled candidate; test 96→32 decimation against direct32/64/128 |
| Per-channel passive AFE | 680 Ω / 680 Ω / 3.3 nF / 3.3 nF | Retain only as baseline until full noise, source-impedance and alias co-model |
| Outer references | Two outer channels | Keep in ablation study; do not remove without quantified DSP evidence |
| Sensor rail monitor | One channel | Keep provisionally; compare digital correction/calibration alternatives |
| Sensor technology alternatives | Allegro, Melexis, ABLIC, NVE | No production replacement selected |

## 8. Required follow-up model work

This audit does not itself change the active BOM. The next engineering increment should add reproducible models and acceptance tests for:

1. A2/A3/A4 Hall parameter sets with identical 5 V rail, per-channel field, offset, sensitivity tolerance, noise and temperature scenarios.
2. Field-headroom sweeps that explicitly separate static magnet bias from string-motion modulation; the ±36 mT value remains an unvalidated envelope.
3. Sensor-source impedance and RC matching sweeps rather than one assumed 100 Ω point.
4. A resistor/Hall/ADC/reference noise budget with the ADS9324 SNR and internal oversampling mode represented correctly.
5. 96→32 kSPS digital-decimation transfer, alias-folding energy, phase/group delay and attack-preservation comparisons.
6. An ablation test proving whether the two outer sensors and rail-monitor channel improve string-state estimation, source attribution or ambient-field rejection.
7. A seven- and nine-channel acquisition comparison with simultaneous timing and actual serialized data-rate assumptions.
8. A DRV5055 supply-current clarification and power-budget sweep that carries both the Rev C table value (3 mA typical / 5 mA max at 5 V) and the typical-characteristics curve (~6.1 mA near room temperature) until TI resolves the discrepancy.

No part should become “selected” until these comparisons pass and the field envelope has traceable provenance.

## 9. Sources

- Texas Instruments, [DRV5055 Rev C datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf), revised June 2026. Variant sensitivity/range table, linearity, bandwidth, delay, noise and current.
- Texas Instruments, [ADS9324 datasheet SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), December 2025. Input ranges, source matching, analog filters, SNR, sampling modes and output interface.
- Allegro MicroSystems, [A1308/A1309 datasheet](https://www.allegromicro.com/-/media/files/datasheets/a1308-9-datasheet.pdf), Rev 13. Bandwidth, input-referred noise, output resistance and supply current.
- Melexis, [MLX90251 datasheet](https://media.melexis.com/-/media/files/documents/datasheets/mlx90251-datasheet-melexis.pdf?rev=636474731460000000), Rev 018, February 2026. Programmable sensitivity/filtering and step-response timing.
- ABLIC, [S-5611A product and specification page](https://www.ablic.com/en/semicon/datasheets/sensor/linear-hall-effect-sensor-ic/s-5611a/). Response, noise, output resistance, current and current ACTIVE NRND status.
- NVE, [AA/AB analog sensor family](https://www.nve.com/analogSensors). Bridge topology, sensitivity and field-range alternatives.
- Texas Instruments, [ADS131M08 product page and datasheet](https://www.ti.com/product/ADS131M08). Eight-channel, 24-bit, 32 kSPS comparator.

