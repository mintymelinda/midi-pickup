# Stage 2 Noise Model — Passive AFE and ADC Accounting

**Status:** Stage 2 synthetic noise-model increment; physical noise validation remains open.  
**Authority:** [Synthetic validation roadmap](synthetic-validation-roadmap.md) and [Stage 2 plant/observation model](stage2-plant-observation-model.md).  
**Implementation:** \`signal_processing/stage2_model.py\`.

## 1. Scope

This increment adds two independent Johnson–Nyquist noise sources for the two nominal 680 Ω resistors in the Stage 1 passive two-pole network. It propagates each source through the loaded circuit to the ADC input using a source-specific transfer function, including the ADC input resistance/capacitance and the digitized typical ADS9324 low-bandwidth magnitude response. The sampled capture also folds independent out-of-band noise contributions into baseband, but only through the 500 kHz limit of that digitized response.

The default passive resistor temperature is 25 °C and is independently configurable through \`Stage2AnalogPath.passive_resistor_temperature_c\`. This is not inferred from Hall-die, magnet or ADC input-impedance temperature. R1 and R2 use the current 680 Ω nominal candidate values; resistor tolerance, temperature coefficient, excess noise and layout coupling are not assigned unsupported values.

## 2. Johnson-noise model

The one-sided open-circuit thermal-noise voltage PSD for a resistor is:

\[
S_{v,R}(f)=4k_BTR\quad [V^2/Hz]
\]

where \(k_B=1.380649\times10^{-23}\,J/K\), \(T\) is absolute resistor temperature, and \(R\) is the individual resistor value. Each resistor is represented by its own independent series noise source. The assumed 100 Ω Hall source resistance remains an unsupported, noiseless source-impedance assumption; it is not silently assigned a separate thermal-noise term.

For the two-node loaded passive ladder, define:

- \(g_1=1/(R_{source}+R_1)\), where \(R_{source}\) is still the assumed 100 Ω Hall output resistance;
- \(g_2=1/R_2\);
- \(g_L=1/R_{ADC}\);
- \(C_{2T}=C_2+C_{ADC}\);
- \(s=j2\pi f\).

The common network denominator is:

\[
D(s)=D_0+D_1s+D_2s^2
\]

\[
D_0=g_1g_2+g_1g_L+g_2g_L
\]

\[
D_1=(g_1+g_2)C_{2T}+C_1(g_2+g_L),\qquad
D_2=C_1C_{2T}
\]

The transfer functions from each resistor's own series noise source to the ADC input, before the ADS9324 internal response, are:

\[
H_{R1}(s)=\frac{g_1g_2}{D(s)}
\]

\[
H_{R2}(s)=\frac{g_2(g_1+sC_1)}{D(s)}
\]

Both are then multiplied by the digitized typical ADS9324 magnitude response and the separately specified 6.2 µs scalar bulk delay. The two source transfers are not interchangeable above DC: R2 noise is injected between the RC nodes and is shaped differently from R1 noise at the input branch.

The in-band output variance is integrated independently for each source:

\[
\sigma_{R_i}^2=\int_0^{f_s/2}4k_BTR_i\,|H_{Ri}(f)|^2\,df
\]

The independent contributions are then combined by root-sum-square, not by adding RMS values.

For sampled data, each independent positive-frequency analog band contributes power to its alias frequency. For source i, the sampled one-sided output PSD is the baseband transfer power plus the power from each independent analog band folding into that same sampled frequency. Only terms with analog frequency at or below 500 kHz are included. The in-band and alias-folded variances are integrated separately and then summed.

At the default 96 kSPS, 25 °C, 680 Ω / 680 Ω and 1 MΩ ADC-input assumptions, the baseband-only contributions are R1 = 0.46969 µV RMS and R2 = 0.48517 µV RMS, or 0.67528 µV RMS combined over 0–48 kHz. Folding the modeled 48 kHz–500 kHz analog bands into the sampled baseband adds 0.06563 µV RMS from R1 and 0.09745 µV RMS from R2, or 0.11748 µV RMS combined. The resulting sampled totals are R1 = 0.47425 µV RMS, R2 = 0.49486 µV RMS and 0.68542 µV RMS combined. These are calculated model outputs, not measured noise.

## 3. Sampled noise injection

For each resistor and each of the nine Hall channels, the model generates an independent white Gaussian sequence with one-sided PSD 4k_BTR. For each sampled baseband bin, its discrete-time noise power is the sum of the source transfer power at baseband and at the independent folded analog bands (k·fs−f and k·fs+f). A square-root magnitude spectral factor generates a stationary sampled Gaussian sequence with that alias-summed PSD; this is a statistical sampled-noise equivalent, not a reconstruction of the continuous-time analog waveform. Padded blocks reduce circular-boundary contamination.

The two resulting arrays are returned separately in \`Stage2CaptureResult\` as \`passive_resistor_r1_noise_v\` and \`passive_resistor_r2_noise_v\`. The combined resistor noise is added to the ADC-input capture before the ADC SNR residual and 16-bit quantizer. Disabling \`include_resistor_noise\` provides a deterministic no-resistor-noise control.

The report preserves the baseband-only contribution separately from the aliased contribution. Alias folding uses the digitized ADS9324 typical magnitude response from its maximum-throughput plot through 500 kHz. Reusing that curve for 96 kSPS is a sensitivity reference, not a guaranteed or characterized 96 kSPS response. Analog noise above 500 kHz is excluded rather than extrapolated, so full wideband alias closure remains open. A requested sample rate whose Nyquist exceeds 500 kHz is rejected.

## 4. ADS9324 response-envelope sensitivity

The nominal resistor-noise report and sampled capture use the digitized typical ADS9324 magnitude curve. The report now also computes a lower and upper *sensitivity estimate* for the resistor-noise budget:

- **Lower estimate:** pointwise approximate Figure 6-33 channel-envelope minimum, reduced by the estimated 0.5 dB graph-digitization uncertainty.
- **Typical estimate:** the digitized Figure 6-32 ±5 V typical response.
- **Upper estimate:** pointwise approximate Figure 6-33 channel-envelope maximum, increased by the estimated 0.5 dB graph-digitization uncertainty.

The low/high estimates are not guaranteed ADC limits, production min/max data, confidence intervals, or individual physical channel models. The pointwise channel envelope can be formed by different channels at different frequencies, and the ±0.5 dB widening is an engineering estimate for plot reading and trace thickness. No statistical distribution is inferred. The actual synthetic capture remains on the typical response; these are report-only sensitivity calculations.

At the default 96 kSPS, 25 °C, 680 Ω / 680 Ω and 1 MΩ input assumptions, the combined resistor-noise estimates are:

| ADC response case | In-band RMS | Aliased RMS | Sampled total RMS |
|---|---:|---:|---:|
| Lower sensitivity estimate | 0.62652 µV | 0.10592 µV | 0.63541 µV |
| Typical response | 0.67528 µV | 0.11748 µV | 0.68542 µV |
| Upper sensitivity estimate | 0.72682 µV | 0.13031 µV | 0.73841 µV |

Per-source sampled-total estimates are R1 = 0.43998 / 0.47425 / 0.51048 µV RMS and R2 = 0.45843 / 0.49486 / 0.53353 µV RMS for lower / typical / upper response cases. The typical curve remains the source of the nominal capture arrays and the primary reported baseband/alias values.

This response sensitivity still reuses the ADS9324 maximum-throughput typical-characteristics curve for the 96 kSPS model; it does not characterize the ADC response at 96 kSPS. It remains limited to the digitized response through 500 kHz. Frequencies above 500 kHz are excluded, not extrapolated.

## 5. ADS9324 input-resistance sensitivity

The nominal R1/R2 noise budget uses the ADS9324's 1.0 MΩ typical input resistance. The report now repeats the same in-band and alias-folded noise calculation at the datasheet's 0.8 MΩ minimum, 1.0 MΩ typical and 1.2 MΩ maximum input-resistance values, with all other parameters held fixed:

- R1/R2 remain 680 Ω and the Hall-source resistance remains the unsupported 100 Ω assumption.
- The ADS9324 AINP capacitance remains 10 pF typical.
- Resistor temperature remains 25 °C.
- The ADC magnitude response remains the typical curve; the separate response-envelope sensitivity above is not cross-combined with these input-load corners.
- The ADC input-resistance temperature drift remains a separate 10 ppm/°C typical / 30 ppm/°C maximum projection. It is not multiplied into the full resistance min/max range.

At 96 kSPS, the combined resistor-noise results are:

| ADS9324 input resistance | In-band RMS | Aliased RMS | Sampled-total RMS |
|---|---:|---:|---:|
| 0.8 MΩ minimum | 0.67509 µV | 0.11748 µV | 0.68523 µV |
| 1.0 MΩ typical | 0.67528 µV | 0.11748 µV | 0.68542 µV |
| 1.2 MΩ maximum | 0.67541 µV | 0.11749 µV | 0.68555 µV |

The modeled sampled-total span is about 0.00032 µV RMS, or 0.047% of the 1.0 MΩ typical result. This is a calculated sensitivity result for the stated fixed assumptions, not a measurement or a total-system noise guarantee. The report also retains the per-resistor values for each input-resistance case.

The min/typ/max input-resistance values are datasheet bounds; the 10 pF input capacitance remains typical-only. This sweep does not infer an input-capacitance tolerance, a joint temperature/component corner, or a statistical distribution.

## 6. ADS9324 input-resistance sensitivity

The nominal R1/R2 budget uses the ADS9324's 1.0 MΩ typical input resistance. The generated report also recomputes the in-band and alias-folded resistor-noise contributions at the datasheet's 0.8 MΩ minimum and 1.2 MΩ maximum, with the other parameters held fixed: 680 Ω / 680 Ω resistors, the 100 Ω assumed Hall source resistance, 3.3 nF / 3.3 nF capacitors, 10 pF typical AINP capacitance, 25 °C resistor and ADC input reference temperatures, and the typical ADS9324 response.

At 96 kSPS, the combined R1/R2 budget is:

| ADS9324 input resistance | In-band RMS | Aliased RMS | Sampled-total RMS |
|---|---:|---:|---:|
| 0.8 MΩ minimum | 0.67509 µV | 0.11748 µV | 0.68523 µV |
| 1.0 MΩ typical | 0.67528 µV | 0.11748 µV | 0.68542 µV |
| 1.2 MΩ maximum | 0.67541 µV | 0.11749 µV | 0.68555 µV |

The 0.8–1.2 MΩ range changes the combined sampled-total result by about 0.00032 µV RMS, or 0.047% of the typical result, for this particular nominal passive network. The report retains R1 and R2 separately for every case. This small calculated effect does not remove the need to source or measure the still-assumed 100 Ω Hall output resistance.

The ADS9324 input-resistance temperature drift (10 ppm/°C typical / 30 ppm/°C maximum) remains a separate projection from 25 °C. It is deliberately not multiplied into the full 0.8–1.2 MΩ min/max range. This is not a joint component/temperature worst-case or a statistical distribution. The input capacitance remains 10 pF typical; no capacitance min/max tolerance is inferred.

This sweep is kept separate from the lower/upper magnitude-response sensitivity envelope above. It does not form a Cartesian combination of pointwise channel-envelope bounds and ADC input-resistance corners.

## 7. ADC SNR and quantization — avoid double counting

TI's ADS9324 single-ended SNR table provides a total measured SNR value, not a component split between converter analog noise, reference noise and quantization. The existing 85.5 dB minimum / 87 dB typical values at −0.1 dBFS and 1 kHz therefore remain total SNR-equivalent noise references.

The ideal 16-bit ±5 V quantizer is already explicitly applied by the simulation. Its uniform-error approximation is:

\[
\Delta=\frac{10V}{2^{16}}=152.6\,\mu V,\qquad
\sigma_q=\frac{\Delta}{\sqrt{12}}\approx44.05\,\mu V
\]

To avoid counting that term twice, the injected Gaussian ADC residual is calculated as:

\[
\sigma_{ADC,residual}=
\sqrt{\sigma_{SNR,total}^2-\sigma_q^2}
\]

For the 87 dB typical case, the total SNR-equivalent input noise is about 156.12 µV RMS; the residual Gaussian injection is about 149.78 µV RMS, with the ideal quantizer contributing its separate approximate 44.05 µV RMS. This quadrature decomposition is an engineering approximation because TI does not publish a component-level noise split and the deterministic quantization error is not guaranteed to be independent of every finite signal block.

Do not add the total SNR-equivalent noise and a second independent full quantization-noise source. The model injects the residual only, then lets the explicit quantizer contribute its own conversion error.

## 8. Reference noise and interference

TI's ADS9324 datasheet recommends reference bypassing to filter internal reference noise, but does not specify a reference-noise density or integrated-noise value that supports an independent stochastic model. No separate reference-noise term is invented. The measured ADC SNR is retained as the aggregate converter-noise reference at its published condition; it is not reinterpreted as a reference-noise spectrum.

No calibrated pickup-interference spectrum is available. Deterministic ambient-field scenarios remain explicit disturbance/signal fixtures, not a fabricated stochastic interference model. Interference is therefore reported as not injected in this increment.

Hall sensor noise remains a separate input-referred sensor source. Resistor thermal noise is separate from it. ADC measured-noise equivalent and quantization are split as above. The report keeps each component identifiable and retains unresolved reference/interference terms explicitly.

## 9. Validation and limitations

Deterministic tests verify:

1. The distinct R1/R2 transfer functions, including equal DC transfer and frequency-dependent divergence.
2. Correct 4k_BTR PSD, separate in-band and alias-folded contributions, root-sum-square combination and square-root temperature scaling.
3. Reconciliation of alias-summed sampled power with direct continuous-frequency integration over the supported 0–500 kHz response band.
4. Reproducible independent sampled R1 and R2 noise arrays and correct addition to the ADC-input capture.
5. Ordered lower/typical/upper ADS9324 response-sensitivity calculations, with plot-reading and channel-envelope limits preserved.
6. Quadrature reconciliation of total ADS9324 SNR-equivalent noise with the quantization and residual Gaussian terms.
7. Report fields for resistor assumptions, reference-noise status and unmodelled interference.
8. ADS9324 0.8/1.0/1.2 MΩ input-resistance sensitivity for R1/R2 in-band, aliased and sampled-total noise, without crossing the separate temperature-drift projection.

This is a mathematical noise model using nominal candidate values and a typical ADC response curve digitized only through 500 kHz; it is not a SPICE noise analysis, resistor selection, tolerance/yield analysis, reference-noise characterization, complete out-of-range alias closure, bench measurement or total system noise guarantee.
