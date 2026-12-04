# Stage 3 — ADS9324 digital-filter cadence, latency and sample alignment

**Status:** Pending approval on branch `stage3/ads9324-digital-filter-timing`; not merged to `main`. Exact feature-head run #381 passed all 53 workflow steps on `f77401b0ef47bcea761360970cef23e00bf333fa`; generated report artifact is ZIP-integrity clean (SHA-256 `843c71b3770b972d2ae91d6d66260bb64152053788e8180021a7e36327d393d8`) and all 12 acceptance checks passed.  
**Authority:** TI ADS9324 datasheet SBASB22, December 2025, Sections 5.6–5.7 and 7.3.11.2–7.3.11.4, plus the current [96 kSPS Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Why this study exists

The candidate circuit uses a 96 kSPS simultaneous sample cadence. The earlier ADS9324 DSP comparison uses 32-sample block averaging from a 1 MSPS input, which produces only 31.25 kSPS. That benchmark is not the same acquisition configuration as the active 96 kSPS candidate.

The ADS9324 has separate block-average, moving-average and low-pass FIR filter paths. They share one digital-filter path and are mutually exclusive; they must not be layered as though they operate simultaneously.

## Block-average throughput

TI Table 7-8 gives the following single-ended ±5 V SNR and maximum output rates:

| OSR | SNR | Maximum output rate |
|---:|---:|---:|
| 1 (no averaging) | 87.5 dB | 1 MSPS |
| 2 | 89.5 dB | 500 kSPS |
| 4 | 91.2 dB | 250 kSPS |
| 8 | 92.7 dB | 125 kSPS |
| 16 | 94.0 dB | 62.5 kSPS |
| 32 | 96.7 dB | 31.25 kSPS |
| 64 | 99.1 dB | 15.625 kSPS |
| 128 | 101.6 dB | 7.8125 kSPS |

At 96 kSPS, OSR 8 requires a 768 kHz CONVST input and remains below the 1 MSPS input ceiling; its published output ceiling is 125 kSPS and its published SNR point is 92.7 dB. OSR 10 is also present in the register encoding and has an arithmetic 100 kSPS throughput ceiling, but TI does not provide a Table 7-8 SNR value for it. The study does not interpolate the missing SNR point. OSR 12 would require 1.152 MHz input for 96 kSPS and exceeds the 1 MSPS CONVST maximum. OSR 16 and 32 cannot preserve the 96 kSPS output cadence.

The datasheet gives the conversion-ready timing expression:

[
t_{\mathrm{CONV}}=(N-1)t_{\mathrm{CYC}}+1.25\,\mu\mathrm{s}
]

The model separately reports the rectangular block-average group delay, \((N-1)/(2F_{\mathrm{CONVST}})\), and the conversion-ready timing expression. At OSR 8 / 96 kSPS the group delay is about 4.56 µs, while TI’s conversion-ready timing expression gives about 10.36 µs from the first CONVST falling edge. The next 96 kSPS frame begins after about 10.42 µs, leaving only about 52 ns between the calculated data-ready time and that next frame edge. This is not the same as group delay, and is not proof that a complete serial read can be scheduled safely.

## Moving average is not block average

TI Equation 6 defines the N-point moving-average magnitude:

[
|H(f)|=\left|\frac{\sin(\pi fN/F_s)}{N\sin(\pi f/F_s)}\right|
]

For a 96 kSPS input, a 32-sample moving average has:
- First response null at 3 kHz.
- Linear-phase group delay of 15.5 samples, or 161.46 µs.
- Approximately −19.61 dB response at 8 kHz.

That amount of attenuation removes substantial upper-harmonic evidence. A 32-sample moving average is therefore not interchangeable with the 32-sample block-average benchmark and should not be treated as a neutral noise-reduction step in the current pitch-observation path. Shorter moving-average lengths are quantified in the JSON report, but none is selected.

## Low-pass FIR choices at a 96 kSPS output cadence

Table 7-9 gives decimation, −3 dB cutoff ratio and group delay in CONVST cycles. To obtain 96 kSPS output, the input CONVST frequencies are 192 kHz for decimation 2, 384 kHz for decimation 4 and 768 kHz for decimation 8.

| FIR | Decimation | Input CONVST | Published cutoff ratio | Group delay | Calculated delay |
|---|---:|---:|---:|---:|---:|
| FIR1 | 2 | 192 kHz | 0.218 × FCONVST | 5 cycles | 26.04 µs |
| FIR2 | 2 | 192 kHz | 0.205 × FCONVST | 3 cycles | 15.63 µs |
| FIR3 | 4 | 384 kHz | 0.108 × FCONVST | 13 cycles | 33.85 µs |
| FIR4 | 2 | 192 kHz | 0.205 × FCONVST | 3 cycles | 15.63 µs |
| FIR5 | 4 | 384 kHz | 0.100 × FCONVST | 9 cycles | 23.44 µs |
| FIR7 | 8 | 768 kHz | 0.540 × FCONVST | 29 cycles | 37.76 µs |

**FIR7 source inconsistency:** Table 7-9 prints a cutoff ratio of 0.540 × FCONVST. At the required 768 kHz input, that is 414.72 kHz, above the 384 kHz input Nyquist frequency. The published response plot appears inconsistent with that printed value. This study preserves the printed figure and flags the contradiction. It does not silently replace 0.540 with a presumed 0.0540, and it does not use FIR7 for a passband conclusion.

The datasheet provides cutoff ratios, group delay and response plots, but this study does not claim unpublished FIR coefficients, exact passband ripple or stopband attenuation. The report compares only the published timing and cutoff fields.

## Serial readout budget

At the candidate 96 kSPS output rate, sixteen 24-bit channel packets over four lanes require 96 SCLK cycles per output frame. At the ADS9324's 60 MHz SCLK ceiling, the data-only transfer duration is 1.60 µs versus a 10.42 µs frame period. This is only a wire-clock lower-bound comparison, not a claim that the serial read is proven to fit the valid DRDY/data-hold interval. The detailed DRDY/data-ready timing sequence, CS setup/hold, scheduling, DMA and controller service margins remain to be checked before firmware implementation.

## Findings and decisions

The generated report verifies that:
- OSR 8 supports the 96 kSPS cadence with a published SNR point; OSR 16 and 32 do not.
- OSR 10 is throughput-compatible but has no published Table 7-8 SNR value.
- The candidate four-lane data-only transfer lower bound is 1.60 µs per frame at the 60 MHz SCLK ceiling; this is smaller than the 10.42 µs output period but does not yet prove a legal DRDY/readout schedule.
- Moving-average magnitude and group delay are calculated from TI Equation 6.
- FIR7's printed cutoff conflict is recorded instead of guessed away.

No digital-filter path, block OSR, moving-average length, FIR option or ADC configuration is selected by this increment. The increment is pending review and does not satisfy the Stage 3 exit gate. No sample-rate change is made. Firmware timing, EVM measurements, sensor performance and end-to-end MIDI latency remain unproven.

## Reproduction

~~~sh
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_digital_filter_study.py' --verbose
python signal_processing/ads9324_digital_filter_study.py --output-dir artifacts/stage3-ads9324-digital-filter
~~~

The JSON report separates register-supported choices, Table 7-8 SNR evidence, moving-average response calculations, FIR timing and the unresolved FIR7 cutoff conflict.

## Source

- Texas Instruments, [ADS9324 datasheet SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), December 2025: Table 5-6; Table 5-7; Sections 7.3.11.2–7.3.11.4; Tables 7-8 and 7-9; GEN_CFG5 and DIGITAL_FILTER register fields.
