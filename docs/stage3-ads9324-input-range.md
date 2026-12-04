# Stage 3 — ADS9324 single-ended input-range and common-mode compliance

**Status:** Deterministic datasheet-derived corner study added; no sensor suffix or ADC configuration selected.  
**Authority:** [TI ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), [TI DRV5055 Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), and the [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Scope and method

The study crosses DRV5055 A2/A3/A4 with 4.5/5.0/5.5 V sensor supply, the 5 V / 25°C quiescent-ratio corners, the separate ±1% × VCC quiescent-temperature drift, sensitivity min/max and ±2.5% supply-ratiometry stress, A-variant sensitivity-temperature compensation min/max, independent sensor and magnet temperatures (−40/25/125°C), NdFeB/ferrite typical magnet coefficients, and both ±36 mT field polarities. Each variant has 1,536 cases (4,608 total).

The ADS9324 checks are deliberately separate:

- Differential full-scale: AINP − AINM must remain within ±5 V for the selected single-ended range.
- Single-ended common mode: (AINP + AINM)/2 must remain within ±2.5 V for the ±5 V range.
- Individual pin operating limits: AINP −13 V to +13 V; AINM −0.5 V to +0.5 V.
- Hall sensor linear-output limits: 0.2 V to VCC − 0.2 V.

The ideal grounded AINM return is used for DC arithmetic. The actual external matched-return resistor and input loading remain represented in the existing SPICE work; this report does not model unspecified ADC input bias current.

## Important distinction

A Hall output can remain inside the DRV5055 output operating range while exceeding the ADS9324's ±5 V differential range or ±2.5 V common-mode range. Conversely, an A2 Hall output that has clipped at its own output rail is not a passing sensor result merely because the clamped voltage is inside the ADC range. The report counts these conditions independently and preserves explicit witnesses.

The full ±36 mT is multiplied by the independent typical magnet-temperature coefficient as a conservative stress calculation. That is not a claim that the entire string-motion field scales with magnet temperature; the actual static magnet bias and dynamic string field must be separated once a field map exists.

## Reproduction

```sh
python signal_processing/ads9324_input_range_study.py --report artifacts/stage3-ads9324-input-range/ads9324-input-range-report.json
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_input_range_study.py' --verbose
```

The CI report includes all individual corner rows, variant summaries, acceptance checks and witnesses. A2 overrange/clipping remains visible; A3/A4 compliance is a comparison result, not a suffix selection.

## Datasheet references

- ADS9324 SBASB22, §5.3 (recommended single-ended pin operating voltages), §5.5 (±5 V full-scale), §7.3.4 and Table 7-1 (single-ended range/common-mode configuration).
- DRV5055 Rev C, §5.6 (quiescent voltage, quiescent temperature drift, sensitivity, linear magnetic range, linear output range and sensitivity temperature compensation).
