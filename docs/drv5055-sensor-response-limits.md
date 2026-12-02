# DRV5055 Sensor Timing and Transfer-Response Limits

**Status:** Stage 2 evidence note; timing implementation correction.  
**Device/source:** Texas Instruments DRV5055 Rev C, SBAS640C, revised June 2026.  
**Primary reference:** [TI DRV5055 datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf), Section 5.5, Section 5.7 and Section 7.1.3.

## 1. What TI specifies

The DRV5055 Rev C Section 5.5 Electrical Characteristics table gives these typical values:

| Parameter | TI value | Test condition / qualification |
|---|---:|---|
| Sensing bandwidth, \(f_{BW}\) | 20 kHz typical | No minimum or maximum listed |
| Propagation delay, \(t_d\) | 10 µs typical | From a change in magnetic field \(B\) to a change in OUT |
| Input-referred noise density at 5 V | 130 nT/√Hz typical | Used by the existing sensor-noise model |
| Input-referred integrated noise at 5 V | 0.12 mTpp typical | TI expression \(B_{ND}\times6.6\times\sqrt{20\,\text{kHz}}\) |

TI does not publish minimum/maximum limits for sensing bandwidth or propagation delay in this table. The Section 5.7 typical-characteristics plots show quiescent voltage, sensitivity and supply-current trends; they do not provide an internal magnitude/phase frequency-response curve for the sensor signal path. Section 7.1.3 recommends an external RC filter when the full 20 kHz bandwidth is not required and cautions against connecting a capacitor directly to OUT without a series resistor. That application guidance is not a substitute for an internal sensor transfer function.

## 2. Corrected Stage 2 timing model

The Stage 2 capture now applies the datasheet's 10 µs typical propagation delay as a common base delay to every Hall channel:

\[
t_{\text{channel}} = 10\,\mu s + t_{\text{extra,channel}}
\]

The existing deterministic additional channel-delay stress remains \(0\) to \(2\,\mu s\). It is an engineering stress range, not a TI min/max specification or a claimed production distribution. The capture result exposes the effective delay for all nine sensor channels so tests and reports can verify the applied timing rather than infer it indirectly from waveform samples.

The base propagation delay is applied to the magnetic signal path after the first-order sensor-bandwidth proxy and before the passive AFE. It is not applied as an extra delay to the sensor's internally generated output-noise samples.

## 3. What remains an assumption

The current model uses a first-order low-pass proxy with its frequency parameter set to TI's 20 kHz typical sensing-bandwidth value. TI's datasheet does not provide the sensor's frequency-dependent magnitude or phase response, nor does it define a min/max bandwidth tolerance. The first-order pole shape, its implied frequency-dependent phase, and the existing ±10% per-channel bandwidth stress are therefore engineering assumptions—not a validated DRV5055 transfer curve.

No higher-order response, phase curve, production distribution or per-device delay tolerance is inferred from the single 10 µs typical propagation-delay number. The model keeps that scalar delay separate from the response-shape approximation. Replacing the first-order proxy requires a vendor transfer function or a measured sensor response; it must not be manufactured by interpreting the typical bandwidth and delay as a complete transfer function.

## 4. Validation contract

The deterministic Stage 2 tests verify:

1. The selected DRV5055 variant exposes the 10 µs typical propagation-delay value.
2. Every simulated channel receives the 10 µs common base delay.
3. The additional 0–2 µs channel stress is added to, not substituted for, the common base delay.
4. The report preserves the typical-only source status and states that no vendor frequency-response curve or min/max bandwidth/delay limits are available.
5. The one-pole magnitude/phase shape remains clearly identified as an approximation until vendor transfer data or a measurement is available.

This correction improves modeled end-to-end timing but does not close Stage 2 physical-observation requirements. The Hall output resistance, actual magnetic field map, sensor/string calibration, source/temperature distributions and internal sensor frequency-response shape remain open evidence items.
