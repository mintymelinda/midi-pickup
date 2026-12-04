# Stage 3 — ADS9324 single-ended input-range and common-mode compliance

**Status:** Deterministic datasheet-derived corner study added; no sensor suffix or ADC configuration selected.  
**Authority:** [TI ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), [TI DRV5055 Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), and the [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Scope and method

The study crosses DRV5055 A2/A3/A4 with 4.5/5.0/5.5 V sensor supply, the 5 V / 25°C quiescent-ratio corners, the separate ±1% × VCC quiescent-temperature drift, sensitivity min/max and ±2.5% supply-ratiometry stress, A-variant sensitivity-temperature compensation min/max, independent sensor and magnet temperatures (−40/25/125°C), NdFeB/ferrite typical magnet coefficients, and both ±36 mT field polarities. Each variant has 3,456 cases (10,368 total).

The ADS9324 checks are deliberately separate:

- Differential full-scale: AINP − AINM must remain within ±5 V for the selected single-ended range.
- Single-ended common mode: (AINP + AINM)/2 must remain within ±2.5 V for the ±5 V range.
- Individual pin operating limits: AINP −13 V to +13 V; AINM −0.5 V to +0.5 V.
- Hall sensor linear-output limits: 0.2 V to VCC − 0.2 V.

The ideal grounded AINM return is used for DC arithmetic. The actual external matched-return resistor and input loading remain represented in the existing SPICE work; this report does not model unspecified ADC input bias current.

## Current calculated result

The full matrix reports A2 ideal Hall output from −0.4849 V to 5.5089 V. After applying the DRV5055 output clamp, the A2 ADC pin reaches 5.3 V at the 5.5 V sensor rail; this exceeds both the ADS9324 ±5 V differential limit and the ±2.5 V single-ended common-mode limit. A2 has 288 sensor-output-clipped cases and 40 ADC differential/common-mode overrange cases. The most positive witness is the cold-magnet / hot-sensor / positive-field corner, with the Hall output clamped at 5.3 V.

A3 spans 0.8310–4.1930 V at the modeled pin, with no Hall-output clipping or ADC differential/common-mode overrange in the matrix. A4 also passes those modeled DC limits, but has lower sensitivity. These are corner-arithmetic comparisons only; A3/A4 are not selected.

## Important distinction

A Hall output can remain inside the DRV5055 output operating range while exceeding the ADS9324's ±5 V differential range or ±2.5 V common-mode range. Conversely, an A2 Hall output that has clipped at its own output rail is not a passing sensor result merely because the clamped voltage is inside the ADC range. The report counts these conditions independently and preserves explicit witnesses.

The full ±36 mT is multiplied by the independent typical magnet-temperature coefficient as a conservative stress calculation. That is not a claim that the entire string-motion field scales with magnet temperature; the actual static magnet bias and dynamic string field must be separated once a field map exists.

## Reproduction

```sh
python signal_processing/ads9324_input_range_study.py --report artifacts/stage3-ads9324-input-range/ads9324-input-range-report.json
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_input_range_study.py' --verbose
```

The report's top-level `status: passed` means the deterministic study and its expected-outcome assertions completed; it does **not** mean every sensor candidate is compliant. `compliance_status_by_variant` explicitly labels A2 as failing sensor-output and/or ADC DC compliance, while A3/A4 pass only the declared modeled DC limits. The CI assertions require these outcomes and retain all individual corner rows, summaries, checks and witnesses. A3/A4 compliance is a comparison result, not a suffix selection.

## Datasheet references

- ADS9324 SBASB22, §5.3 (recommended single-ended pin operating voltages), §5.5 (±5 V full-scale), §7.3.4 and Table 7-1 (single-ended range/common-mode configuration).
- DRV5055 Rev C, §5.6 (quiescent voltage, quiescent temperature drift, sensitivity, linear magnetic range, linear output range and sensitivity temperature compensation).

The datasheet's ±0.2% quiescent-ratiometry error and ±1% sensitivity-linearity/symmetry values are typical-only entries, not min/max guarantees; they are not promoted to hard acceptance corners here. Their impact remains a follow-up sensitivity analysis if it materially changes the selected calibration or headroom budget.
