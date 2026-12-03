# Stage 3 — ADS9324 calibration, reference and Hall/magnet temperature response

**Status: Validated and merged to main (2026-12-03).** PR #119 merged as `9cc321466b5eb992fd1f4f17624421e267fd1c88`; exact-head workflow run `47031716230` passed all steps and merge-commit-associated run `47032045476` also passed. The 73,728-case report has 14/14 acceptance checks true; its ZIP artifact passes integrity.  
**Stack:** This increment follows the merged ADS9324 differential-input and R_IN temperature studies in PRs #117 and #118.  
**Authority:** TI ADS9324 SBASB22 (December 2025), §5.5 pp.7–10 and §7.3.10; TI DRV5055 Rev C (June 2026), Table 5-6 and §7.1.2; existing [Hall/magnet temperature model](../signal_processing/magnetic_temperature.py).

## Keep the four temperature domains separate

The Stage 2 Hall model already treats sensor sensitivity temperature compensation and permanent-magnet residual induction as independent inputs. This increment reuses that model and adds independent ADC-core and internal-reference temperatures. No isothermal assumption is made.

The study keeps four distinct effects:
1. DRV5055A2 sensitivity compensation versus Hall sensor temperature.
2. Permanent-magnet residual-induction change versus magnet temperature.
3. ADS9324 post-25°C-calibration offset/gain drift versus ADC temperature.
4. ADS9324 internal-reference drift versus ADC temperature.

The Hall sensor and magnet use independent temperatures. The ADC and its internal reference share the ADC temperature in this reduced model, but their error contributions remain separate.

## ADS9324 data-table applicability

The Stage 1 contract selects **ordinary single-ended ±5 V input mode** with the internal 4.096 V reference. The normal **DC PERFORMANCE — SINGLE-ENDED** table in TI SBASB22 §5.5 is therefore used, not the differential-mode table or the separate single-ended/open-wire-safe table.

| ADC parameter | Published value in selected mode | Model treatment |
|---|---:|---|
| Offset error thermal drift, ±5 V FSR, full temperature | 1 ppm/°C minimum, 3 ppm/°C maximum | Both coefficient endpoints and both signs |
| Gain error thermal drift, all ranges | 0.8 ppm/°C minimum, 2.5 ppm/°C maximum | Both coefficient endpoints and both signs |
| Internal reference voltage at 25°C | 4.086 / 4.096 / 4.106 V min/typ/max | 4.096 V nominal baseline |
| Internal reference temperature drift | 15 ppm/°C typical; no min/max listed | Separate signed typical sensitivity |
| ADC resolution | 16 bits | Explicit signed 16-bit quantizer |

The ordinary single-ended ±5 V offset and gain thermal-drift rows publish **minimum and maximum**, not a typical coefficient. The model does not relabel the minimum as “typical”. The 15 ppm/°C internal-reference drift is typical-only and is not promoted to a guaranteed limit.

TI footnote (2) says the offset/gain drift specifications cover the full operating temperature range after offset error calibration at 25°C. Footnote (3) explicitly excludes the internal-reference contribution from gain drift. Therefore, the model keeps ADC-core offset, ADC-core gain and internal-reference scale as separate terms.

The larger differential-mode maximum values are not borrowed for this single-ended design. The open-wire-safe single-ended table is also not used: Stage 1 does not select that ADC mode for the nine active Hall channels.

Datasheet: [TI ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), December 2025, §5.5 pages 7–10.

## First-order ADC error equations

For ADC temperature \(T_A\), calibration temperature \(T_C\), full-scale span \(V_{FS}=10\,\mathrm{V}\), and independent signs \(s_O,s_G,s_R\in\{-1,+1\}\):

\[
V_O(T_A)=s_O\,TC_O\,10^{-6}(T_A-T_C)V_{FS}
\]

\[
G_{ADC}(T_A)=1+s_G\,TC_G\,10^{-6}(T_A-T_C)
\]

\[
V_{REF}(T_A)=4.096\left[1+s_R\,15\,10^{-6}(T_A-25^\circ\mathrm{C})\right]
\]

\[
G_{REF}(T_A)=\frac{4.096}{V_{REF}(T_A)}
\]

The model applies \(G_{ADC}\) and \(G_{REF}\) separately to the input-equivalent conversion. \(TC_O\) spans 1–3 ppm/°C and \(TC_G\) spans 0.8–2.5 ppm/°C. Internal-reference drift is not folded into \(TC_G\).

## Calibration policy comparison

Two policies are compared:

**Calibration held at 25°C.** ADC-core offset and gain drift accumulate from the 25°C calibration point. Internal-reference drift is separate.

**ADC_CAL retriggered at operating temperature.** The reduced model resets ADC-core offset and gain residual to zero at the selected ADC temperature. Internal-reference drift remains as a separate scale contribution. This reset is an idealized policy assumption; the simulator does not model calibration convergence or residual error.

TI §7.3.10 states that ADC_CAL is optional and user-triggered. While it runs, the external analog input switches are opened and the ADC waits for T_WAIT before reconnecting the AINnP/AINnM inputs. Table 7-7 specifies:
- Single-shot mode: **125 ms**.
- Free-running CONVST mode: **100,000 × tCONVST**.

At the current 96 kSPS candidate cadence, the free-running wait is **1.0417 s**. ADC_CAL is therefore not transparent during active MIDI capture. A host/system-level calibration path can be used instead; this study compares the documented on-chip ADC_CAL policy only.

## Existing Hall and magnet response

The reused Stage 2 model retains:
- DRV5055A sensitivity compensation at 0.04 / 0.12 / 0.20 %/°C min/typ/max.
- NdFeB residual-induction coefficient −0.12 %/°C typical.
- Ferrite residual-induction coefficient −0.20 %/°C typical.
- Independent Hall sensor and magnet temperatures.
- ±1% × VCC quiescent-voltage drift as independent signed corners, not as an invented linear temperature slope.

TI describes the magnet coefficients as typical behaviours, not guaranteed material bounds. Real magnet grade, geometry, operating point and thermal gradients are not established.

Source: [TI DRV5055 Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), June 2026, Table 5-6 and §7.1.2.

## 73,728-case matrix

The deterministic sweep crosses:
- Four Hall sensor temperatures: −40, 25, 85 and +125°C.
- Four magnet temperatures at the same points, independently.
- Four ADC temperatures at the same points.
- Two magnet materials: NdFeB and ferrite.
- Three DRV5055A sensitivity-compensation coefficients.
- Three independent Hall quiescent-drift corners: −1%, 0%, +1% × VCC.
- Both offset-drift magnitudes (1 and 3 ppm/°C) and both signs.
- Both gain-drift magnitudes (0.8 and 2.5 ppm/°C) and both signs.
- Both signs of the 15 ppm/°C typical reference drift.
- Two ADC calibration policies.

Total: **73,728 static operating-point cases**. Each case reports Hall/magnet output change, ADC offset contribution, ADC-core gain, internal reference voltage/scale, quantization, clipping, reconstructed voltage and field-equivalent error terms. The report keeps Hall/magnet error separate from ADC measurement error.

## Exact-head and merge validation results

The exact-head report produced by CI is **130,311,602 bytes uncompressed** (3,315,340-byte uploaded ZIP); ZIP integrity passes. Report status is `passed`, all 14 declared acceptance checks are true, and all 73,728 cases are present.

| Metric | Calibration held at 25°C | ADC_CAL at operating temperature |
|---|---:|---:|
| Cases | 36,864 | 36,864 |
| Maximum absolute ADC-core offset term | 3.000 mV | 0 mV (idealized reset) |
| Maximum absolute combined ADC gain error | 1,752.63 ppm | 1,502.25 ppm |
| Maximum absolute ADC measurement error (including quantization) | 8.442 mV | 4.681 mV |
| Clipped cases in declared fixture | 0 | 0 |

Across both policies, the maximum Hall/magnet output shift is 193.4 mV in the declared static bias fixture. This is kept independent of ADC measurement error. It is driven by the assumed typical magnet material coefficient and sensor STC corners; it is not a guaranteed magnet/sensor error bound.

At the 96 kSPS candidate cadence, the free-running calibration wait is 1.0417 s. The single-shot mode wait is 125 ms. Both modes disconnect the external analog inputs while ADC_CAL runs.

Exact-head CI: [run 47031716230](https://github.com/mintymelinda/midi-pickup/actions/runs/47031716230). Merge-commit-associated validation: [run 47032045476](https://github.com/mintymelinda/midi-pickup/actions/runs/47032045476). Both completed successfully, including the fast tests, all five existing SPICE regressions, report assertions, and Stage 1/Stage 2 package gates.

## Acceptance and evidence boundaries

The report must demonstrate:
- All 73,728 cases are present and all three device temperature axes include all four points.
- Both magnet materials, all Hall sensitivity coefficients, all quiescent corners, ADC drift coefficient endpoints, drift signs and calibration policies are present.
- The 25°C reference case has no thermal ADC offset/gain/reference error.
- The retriggered ADC_CAL policy resets the modelled core offset/gain terms but leaves reference drift separate.
- No clipping occurs in the declared static reference fixture.
- All voltage and field-equivalent error results are finite.

This is a first-order **static synthetic calculation**, not a temperature chamber result. The offset ppm-of-FSR interpretation, drift signs, ideal ADC_CAL reset and continued internal-reference drift are declared model choices. ADC reference drift has no maximum listed. No residual calibration accuracy, conversion noise change, dynamic temperature lag, Hall source impedance drift, passive R/C thermal coefficient, switched-input settling, field map or bench validation is claimed.

## Reproducing the report

```sh
python -m unittest discover -s signal_processing -p 'test_ads9324_temperature_calibration.py' -v
python signal_processing/temperature_calibration_study.py --report artifacts/stage3-temperature-calibration/temperature-calibration-report.json
```

The JSON report archives the exact 73,728 case inputs/outputs, coefficient classifications, calibration policy summaries, ADC_CAL wait calculations, limitations and acceptance checks.

## Next increment

Use the calibration policy results to decide what system-level calibration schedule and reference monitoring are needed. Then extend the temperature model to include the Hall sensor supply/reference rail and passive resistor/capacitor temperature coefficients as separate effects. Keep the sensor, magnet, ADC core and ADC reference temperatures independent unless a measured thermal model justifies coupling them.
