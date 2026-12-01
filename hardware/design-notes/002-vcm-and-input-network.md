> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Rev A VCM buffer and ADC input network — design decision 002

**Status:** First-pass component-level circuit selected for schematic capture. Values are engineering starting points and the complete circuit remains subject to KiCad ERC, datasheet review, and later bench validation.

## 1. Selected topology

Use a single quiet, buffered 1.65 V common-mode rail (VCM_1V65) for the seven ADS131M08 differential input channels.

- Generate VCM_DIV with a 10 kΩ / 10 kΩ divider from the dedicated 3.3 V analog rail.
- Filter VCM_DIV with 10 µF in parallel with 100 nF to AGND.
- Buffer the midpoint with one TI OPA320 in unity gain.
- Isolate the op-amp output from the shared VCM reservoir capacitor with 15 Ω.
- Place 10 µF from VCM_1V65 to AGND after the 15 Ω resistor.
- Feed each channel's AINxN through its own 1 kΩ series resistor from VCM.
- Bias each channel's AC-coupled AINxP path back to VCM with 1 MΩ.

The VCM node is a quiet bias/common-mode source, not a signal-summing node. The seven string channels remain independent.

## 2. VCM divider and buffer

### Component candidates

| Ref | Value / part | Function | Status |
|---|---|---|---|
| R_VCM_TOP | 10 kΩ, 0603 | +3V3_A to VCM_DIV | Selected starting value |
| R_VCM_BOT | 10 kΩ, 0603 | VCM_DIV to AGND | Selected starting value |
| C_VCM_DIV1 | 10 µF, X7R, 10 V, 1206 | Filter VCM_DIV | Selected starting value; check effective capacitance |
| C_VCM_DIV2 | 100 nF, X7R | HF bypass at VCM_DIV | Selected starting value |
| U_VCM | TI OPA320AIDBVR, SOT-23-5 | Unity-gain VCM buffer | Selected candidate |
| R_VCM_ISO | 15 Ω, 0603 | Isolate op-amp from VCM reservoir capacitance | Selected starting value |
| C_VCM_OUT | 10 µF, X7R, 10 V, 1206 | Quiet VCM reservoir after R_VCM_ISO | Selected starting value |
| C_OPA | 100 nF, X7R | OPA320 supply bypass | Selected starting value |

### Divider calculations

With equal 10 kΩ resistors:

- Nominal divider output: 1.65 V at a 3.3 V rail.
- Divider Thevenin resistance: 5 kΩ.
- With 10 µF at the divider node, the first-order corner is approximately 3.18 Hz.
- The 100 nF capacitor provides local high-frequency bypassing.

The divider's supply tracking is intentional: the Hall sensors are powered from the same 3.3 V rail. The buffer removes the divider's load sensitivity and provides a low-impedance bias source.

### Why OPA320

The OPA320 operates from 1.8 V to 5.5 V, has rail-to-rail input/output, typical 8.5 nV/√Hz noise at 1 kHz (7 nV/√Hz at 10 kHz), and typical 1.45 mA quiescent current. Its input common-mode range and output swing comfortably include 1.65 V on a 3.3 V supply.

TI specifies unity-gain stability with pure capacitive loads up to approximately 1 nF. For larger capacitive loads, TI's datasheet recommends a small output isolation resistor, typically 10–20 Ω. The 15 Ω series resistor is included for this reason; the 10 µF reservoir capacitor is placed after it. The op-amp feedback connection is taken before the isolation resistor.

This is a bias-buffer stage only. It does not amplify the Hall signal.

References:
- [TI OPA320 product page](https://www.ti.com/product/OPA320)
- [TI OPA320 datasheet, capacitive-load stability section](https://www.ti.com/lit/ds/symlink/opa320.pdf)

## 3. Repeated Hall-to-ADC channel

Repeat the following independent network for channels 0–6.

1. Sensor output HALLx_OUT passes through a non-polar 1.0 µF coupling capacitor to reject the sensor's VCC/2 zero-field offset and the static magnetic-bias offset.
2. The post-capacitor node is biased to VCM_1V65 through 1.0 MΩ.
3. A 1.0 kΩ series resistor feeds AINxP.
4. AINxN is fed from VCM_1V65 through its own 1.0 kΩ series resistor.
5. A 10 nF C0G capacitor connects directly between AINxP and AINxN, after the two series resistors.

This is the recommended ADS131M08 differential input filter topology: TI's datasheet Figure 9-1 specifies 1 kΩ in each input leg and 10 nF across the ADC input pair for CLKIN frequencies from 2 MHz to 8.2 MHz. TI also recommends C0G capacitors on analog inputs.

### Provisional channel values

| Ref family | Value | Function |
|---|---:|---|
| C_COUPLE_x | 1.0 µF, non-polar X7R, 16 V, 0805 | AC coupling; verify effective capacitance at applied DC bias |
| R_BIAS_x | 1.0 MΩ | Return post-coupling node to VCM |
| R_P_x | 1.0 kΩ | Positive input series/filter resistor |
| R_N_x | 1.0 kΩ | Negative input series/filter resistor |
| C_DIFF_x | 10 nF, C0G/NP0 | Differential anti-alias filter capacitor |

### High-pass estimate

At 8.192 MHz CLKIN in high-resolution mode, f_MOD = 4.096 MHz. The ADS131M08 input impedance equation gives 330 kΩ for PGA gains 1, 2, or 4.

For the AC-coupling corner, include the two 1 kΩ input resistors and ADC differential input impedance:

\[
R_{EQ}=1.0\text{ M}\Omega\parallel(330\text{ k}\Omega+2\text{ k}\Omega)
\approx249\text{ k}\Omega
\]

\[
f_c=\frac{1}{2\pi R_{EQ}C}
\approx0.64\text{ Hz}
\]

At the low-B open-string fundamental (approximately 61.7 Hz), the ideal first-order high-pass attenuation is negligible (about 0.0005 dB). The time constant is approximately 0.249 s; five time constants are approximately 1.25 s. The real effective capacitance must be checked against the chosen capacitor's DC-bias curve and the maximum expected static Hall output offset.

### Differential low-pass estimate

The TI-recommended 1 kΩ + 1 kΩ + 10 nF differential network has a first-order differential corner near:

\[
f_c=\frac{1}{2\pi(2\text{ k}\Omega)(10\text{ nF})}
\approx7.96\text{ kHz}
\]

This is the starting anti-alias network. TI explains that the ADS131M08 digital filter provides substantial attenuation outside the band of interest and that a single-order analog RC filter is sufficient in most applications. The final audio/pitch bandwidth and the ADC digital-filter response still need to be considered together.

## 4. ADC input operating point and gain

- Use the ADS131M08 internal 1.2 V reference initially.
- Start at PGA gain 1, giving ±1.2 V differential full scale.
- Both ADC input pins sit nominally near 1.65 V common mode.
- With a 3.3 V AVDD, the gain-1/2/4 recommended absolute input range is AGND − 1.3 V to AVDD. A 1.65 V common-mode level is inside this range.
- The input signal is the Hall AC variation, not the Hall sensor's 1.65 V DC output.
- REFIN is not driven in the internal-reference configuration. The current datasheet revision removed the earlier recommendation for a REFIN decoupling capacitor, so this schematic leaves REFIN unconnected. If current-detect mode is enabled later, TI specifically prohibits capacitance on REFIN.

Unused ADC channel 7 may be left floating or tied to AGND per TI's unused-input guidance. The Rev A schematic ties both channel-7 inputs to AGND and leaves the channel disabled in firmware.

Add 10 kΩ pull-ups from SYNC/RESET and CS to +3V3_A. SYNC/RESET is active low; TI says to tie it to DVDD if unused. The pull-up ensures the ADC is not held in reset while the Teensy boots, while still allowing GPIO control. The CS pull-up keeps the active-low SPI interface deselected during MCU startup.

## 5. Analog 3.3 V rail

Use a dedicated low-noise 3.3 V LDO from the Teensy's USB/VIN 5 V rail rather than powering the seven sensors from the Teensy 3.3 V regulator.

**Candidate:** TI TPS7A2033PDBVR, SOT-23-5, 300 mA.

- Input range: 1.6 V to 6.0 V.
- 3.3 V output option.
- Typical output noise: 7 µV RMS.
- Typical PSRR: 95 dB at 1 kHz.
- Maximum dropout: 145 mV at 300 mA.
- Stable with at least 1 µF ceramic output capacitance.
- TI recommends at least 1 µF input capacitance. Use 2.2 µF X7R in 0805 as the first-pass input capacitor to preserve margin after DC-bias derating; use 10 µF X7R in 1206 at the output.

The seven Hall sensors consume up to 28 mA at the datasheet maximum of 4 mA each. ADC and buffer loads are small by comparison. Estimated 3.3 V load is therefore comfortably below the 300 mA LDO rating. The exact USB current budget must still include the Teensy and all attached peripherals.

References:
- [TI TPS7A20 product page](https://www.ti.com/product/TPS7A20)
- [TI TPS7A20 datasheet](https://www.ti.com/lit/ds/symlink/tps7a20.pdf)

## 6. Connector and mechanical boundary

The first controller-board placement uses a pin-1-marked 2×10 sensor-array socket; mechanical keying is still open. Its pin assignment alternates each Hall output with an AGND return and provides 3.3 V plus additional grounds. This is a provisional modular boundary that lets the controller/ADC board be placed now while the seven-sensor strip's exact centerlines, board outline, and mounting remain adjustable.

The connector does not force the final product to use a separate sensor PCB. If the selected guitar geometry allows a single integrated PCB, the sensor circuits can be brought onto the same board later without changing the analog topology.

## 7. Still open

- Verify the DRV5055A2 output loading and actual sensor-output offset range against the selected coupling capacitor.
- Confirm OPA320 stability with the chosen output resistor and VCM capacitor footprint/value.
- Run full noise and headroom calculations with the calculated magnetic modulation.
- Confirm the 32 kSPS digital filter response, group delay, and input RC response together.
- The ADS131M08 input-loading simulation currently represents the datasheet average impedance only; an edge-resolved kickback model would require a TI-published sampling-capacitance/switching model or measured input-current data.
- Confirm the Teensy 4.1 MCLK1/SPI clock-tree implementation and exact header pin numbering before finalizing the controller schematic.
- Complete ERC/DRC with the actual KiCad symbol/footprint libraries.
- Keep the sensor-row mechanical dimensions and controller/sensor board interconnect provisional until the target instrument is measured.

## 8. ADS131M08 clock-dependent input impedance model

The ADS131M08 differential input impedance is clock dependent; 330 kΩ is not a universal constant. TI datasheet SBAS950B Equation 4 specifies:

\[
Z_{IN}=330\text{ k}\Omega\times\frac{4.096\text{ MHz}}{f_{MOD}},
\qquad f_{MOD}=\frac{f_{CLKIN}}{2}
\]

For PGA gains 1, 2, and 4, the nominal values are:

| Clock mode | CLKIN | fMOD | Nominal ZIN |
|---|---:|---:|---:|
| High resolution | 8.192 MHz | 4.096 MHz | 330 kΩ |
| Low power | 4.096 MHz | 2.048 MHz | 660 kΩ |
| Very low power | 2.048 MHz | 1.024 MHz | 1.32 MΩ |

The ngspice ADS131M08 input-loading testbench uses this equation for each mode. It represents the switched-capacitor PGA input as its **time-averaged differential input resistance**. TI does not publish a pin-level sampling-capacitance value or switch timing in this datasheet, so this model does not claim to simulate individual charge-kickback edges. PGA gains 8 and above enable an input precharge buffer and are outside the first model.

The remaining analog-input qualification item is to combine the selected clock/data-rate mode with the ADS131M08 digital-filter response and the seven-channel signal-processing bandwidth. An edge-resolved kickback model requires a TI-published sampling-capacitance/switching model or measured input-current data; do not invent those parameters.

## 9. ADS131M08 digital-filter response and latency

TI datasheet SBAS950B Rev. B describes the steady-state decimation filter as a linear-phase sinc³ FIR for OSR values through 1024. Its magnitude response is given by Equation 7:

\[
|H(f)|=\left|\frac{\sin(N\pi f/f_{MOD})}{N\sin(\pi f/f_{MOD})}\right|^3
\]

where \(N\) is the oversampling ratio and \(f_{MOD}=f_{CLKIN}/2\). The equivalent three-stage length-\(N\) moving-average FIR has group delay:

\[
t_{GD}=\frac{3(N-1)}{2f_{MOD}}
\]

For the selected high-resolution 8.192 MHz clock and OSR 128 (32 kSPS), the output period is 31.25 µs and the calculated sinc³ group delay is 46.51 µs. This is the filter's steady-state signal delay, not a complete instrument-to-host latency figure.

TI Table 8-3 separately specifies startup settling after power-up or resynchronization. At OSR 128, 856 CLKIN cycles correspond to 104.49 µs. The first two conversions after reset use the faster sinc¹ path before the device switches to sinc³; the ADC does not gate unsettled output data. Firmware must discard data until the first DRDY falling edge after the Table 8-3 settling interval. The same settling requirement must be considered after channel enable, input-mux changes, gain changes, or resynchronization.

The reproducible calculation and the approximate analog/digital cascade are implemented in [run_ads131m08_filter.py](../../simulations/ngspice/ads131m08/run_ads131m08_filter.py). The model evaluates HR/LP/VLP OSR-128 configurations and HR OSR 256/512/1024 alternatives. It uses the PR #12 simulated analog -3 dB corners as first-order HP/LP approximations. The resulting amplitude response indicates very small attenuation at the low-B and high-E fundamentals for HR 32 kSPS, while higher harmonics are attenuated progressively; see the simulation README for the response table.

**Limits:** these are datasheet-equation calculations, not bench measurements. The filter model assumes steady-state sinc³ operation and zero programmed channel phase delay. It excludes modulator noise, PGA behavior, global-chop mode, SPI/DRDY service latency, buffering, pitch-estimator windows, and firmware execution. OSR values above 1024 use an additional sinc¹ stage and are not covered. The simplified analog cascade is not an exact circuit transfer model. Do not treat 46.51 µs as total pickup-to-MIDI latency.

## References

- [ADS131M08 datasheet](https://www.ti.com/lit/ds/symlink/ads131m08.pdf), especially §§6.3, 6.5, 8.3.3–8.3.5, 9.1.1–9.1.3, and 11.
- [DRV5055 datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf).
- [OPA320 datasheet](https://www.ti.com/lit/ds/symlink/opa320.pdf).
- [TPS7A20 datasheet](https://www.ti.com/lit/ds/symlink/tps7a20.pdf).
- [PJRC Teensy 4.1 pinout](https://www.pjrc.com/teensy/pinout.html).
