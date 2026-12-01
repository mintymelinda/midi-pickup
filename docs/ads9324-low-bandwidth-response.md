# ADS9324 Low-Bandwidth Response — Digitization Record

**Status:** Stage 2 model evidence increment; typical response only.  
**Device/source:** Texas Instruments ADS9324, datasheet SBASB22, December 2025.  
**Relevant source:** [TI ADS9324 datasheet](https://www.ti.com/lit/ds/symlink/ads9324.pdf), Section 5.5 and Figures 6-32/6-33 (datasheet page 22).

## Scope and evidence

The Stage 2 capture previously represented the ADS9324 low-bandwidth filter as a single first-order pole set to the published typical 25.5 kHz −3 dB bandwidth. That preserved one anchor point but imposed a response shape that TI does not specify.

This increment replaces that capture approximation with a manually digitized typical magnitude response for the ±5 V input range:

- Figure 6-32 supplies the typical response across input ranges; the ±5 V trace is the relevant range.
- Figure 6-33 supplies the typical response overlay across all 16 channels at ±5 V.
- Section 5.5 specifies 25.5 kHz typical low-bandwidth −3 dB bandwidth and 6.2 µs typical phase delay.

The typical-characteristics plots specify \(T_A=25\,°C\), AVDD_5V = 5 V, AVDD_1V8 = 1.8 V, IOVDD = 1.8 V, internal reference 4.096 V, single-ended operation, and maximum throughput unless otherwise noted. The plotted response is therefore not a guarantee at 64, 96 or 128 kSPS.

## Digitized magnitude reference

The points below are manual graph-coordinate readings of the ±5 V trace in Figure 6-32. They are rounded to 0.1 dB. The 25.5 kHz / −3 dB point is set to the published Section 5.5 anchor rather than taken from a pixel read. Interpolation is linear in dB versus \(\log_{10}(f)\).

| Frequency (Hz) | Typical magnitude (dB) | Approx. channel envelope min (dB) | Approx. channel envelope max (dB) |
|---:|---:|---:|---:|
| 50 | 0.0 | 0.0 | 0.0 |
| 100 | 0.0 | 0.0 | 0.0 |
| 200 | 0.0 | 0.0 | 0.0 |
| 500 | 0.0 | 0.0 | 0.0 |
| 1,000 | 0.0 | 0.0 | 0.0 |
| 2,000 | 0.0 | 0.0 | 0.0 |
| 5,000 | −0.02 | −0.10 | 0.00 |
| 10,000 | −0.10 | −0.20 | −0.02 |
| 15,000 | −0.45 | −0.65 | −0.25 |
| 20,000 | −1.30 | −1.55 | −1.05 |
| 25,500 | **−3.0** | −3.3 | −2.7 |
| 30,000 | −4.0 | −4.3 | −3.7 |
| 40,000 | −6.3 | −6.7 | −5.9 |
| 50,000 | −8.6 | −9.0 | −8.2 |
| 75,000 | −13.4 | −13.8 | −13.0 |
| 100,000 | −17.0 | −17.4 | −16.6 |
| 150,000 | −21.8 | −22.2 | −21.4 |
| 200,000 | −24.8 | −25.2 | −24.4 |
| 300,000 | −27.4 | −27.8 | −27.0 |
| 500,000 | −29.2 | −29.7 | −28.7 |

The channel envelope is an approximate visual envelope of the closely overlapping 16 traces in Figure 6-33. It is **not** a production min/max specification. The plotted envelope is rounded to tenths only so the interpolation data remain reproducible.

**Digitization uncertainty:** ±0.5 dB is carried as an engineering estimate for manual plot reading, line thickness, and overlap. It is not a TI-stated tolerance. Near the −3 dB anchor the datasheet's numerical bandwidth specification takes precedence.

## Model implementation

The file \`signal_processing/stage2_model.py\` stores the frequency and dB arrays as named constants. \`Stage2AnalogPath.adc_low_bandwidth_magnitude_db()\` interpolates the typical curve in log-frequency. It returns the 0 dB low-frequency plateau below 50 Hz and rejects requests above 500 kHz rather than extrapolating.

For complex frequency-response reporting, the modeled ADC term is:

\[
H_{ADC}(f)=10^{A_{dB}(f)/20}\,e^{-j2\pi f\cdot 6.2\,\mu s}
\]

The exponent is only a scalar bulk delay using TI's separately specified 6.2 µs typical phase-delay value. No frequency-dependent phase or group-delay curve is inferred from that one number.

For sampled offline captures, the magnitude curve is applied with a zero-phase FFT block operation and edge padding; the 6.2 µs delay is then applied separately as a fractional sample shift. This is a reproducible **offline synthetic block model**, not a causal, streaming ADC filter implementation. It does not model internal filter startup, state carry between blocks, or conversion/decimation timing.

## Sample-rate context

The report compares the digitized ADC magnitude and the legacy first-order 25.5 kHz pole at frequencies at or below the Nyquist limit for 64, 96 and 128 kSPS. This comparison identifies how the assumed response shapes affect each sampled bandwidth. It does not claim the ADC filter itself has been characterized at those sample rates: TI's typical plot condition remains maximum throughput.

The previous first-order model remains in the report as a labelled comparison only. It is no longer used by \`simulate_stage2_capture()\`.

## Acceptance checks

The deterministic Stage 2 tests require:

1. Exact agreement with the 25.5 kHz / −3 dB datasheet anchor.
2. A monotonic non-increasing interpolated typical magnitude curve over the digitized range.
3. An approximate channel envelope that contains the typical response.
4. Separate complex response accounting for magnitude and 6.2 µs bulk delay.
5. Reported comparisons for 64, 96 and 128 kSPS with the applicable Nyquist limits.
6. Explicit typical-only, digitization-uncertainty, maximum-throughput and offline-block limitations.

The response remains a typical reference model pending independent review. It does not close Stage 2 physical evidence dependencies or authorize Stage 3.
