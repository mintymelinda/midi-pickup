# Stage 3 — Hall/AFE/ADS9324 noise budget

**Status:** Typical-value noise budget characterized; no sensor suffix, ADC filter path, or analog gain stage selected.  
**Sources:** TI [DRV5055 Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), TI [ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), and the nominal two-node AFE model in [hall_afe_design.py](../signal_processing/hall_afe_design.py).

## Method

- DRV5055 typical input-referred noise density: 130 nT/√Hz.
- Typical Hall sensitivities used for A2/A3/A4: 50 / 25 / 12.5 V/T.
- ADS9324 OSR8 typical SNR point: 92.7 dB. At ±5 V differential full scale, this corresponds to about 82 µV RMS input noise for a full-scale sine.
- The exact two-node passive AFE transfer is integrated as an equivalent white-noise bandwidth factor over 1, 8 and 20 kHz.
- The two 680 Ω resistors' Johnson noise is included as an unfiltered upper bound. It is negligible relative to Hall and ADC noise.
- A 6.6× RMS span is used only to compare with TI's typical peak-to-peak Hall noise figures; it is not a guaranteed peak-to-peak limit.

## Findings

At 20 kHz, the DRV5055 noise-density calculation reproduces the datasheet's typical output-noise figures to rounding: approximately 6 mVpp for A2, 3 mVpp for A3 and 1.5 mVpp for A4 before the external AFE. The nominal AFE's integrated white-noise factor is 0.955 at 8 kHz and 0.804 at 20 kHz. Its signal magnitude is about −1.18 dB at 8 kHz and −6.60 dB at 20 kHz. This is useful noise attenuation, but the 20 kHz edge loss is also a signal-band trade-off and must be considered against the desired upper harmonics.

The derived ADS9324 input noise is approximately 82 µV RMS (about 0.54 mV on the same 6.6× comparison span). With the AFE included, Hall noise remains dominant at 20 kHz for all three variants, but the ADC's share rises as sensor sensitivity falls. A4 is therefore more exposed to ADC input noise in field-equivalent terms than A2. At 1 kHz, the ADC contributes about 72% of A4's modeled total noise power; at 8 kHz it contributes about 26%, and at 20 kHz about 16%. A2's ADC share is much smaller. This is a trade-off, not a suffix recommendation.

The 1 kHz and 8 kHz rows are bandwidth sensitivity calculations using a white-noise extrapolation of the typical density; they are not separate datasheet guarantees. The report keeps sensor noise, ADC noise and external resistor noise separate before RSS combination.

## Reproduction

```sh
python signal_processing/ads9324_noise_budget_study.py --report artifacts/stage3-ads9324-noise-budget/ads9324-noise-budget-report.json
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_noise_budget_study.py' --verbose
```

Top-level `status: passed` means the deterministic arithmetic and expected relationships passed. It does not mean a noise acceptance limit was met or that a physical board was validated. The machine-readable report records assumptions, typical-only evidence and omitted noise sources.
