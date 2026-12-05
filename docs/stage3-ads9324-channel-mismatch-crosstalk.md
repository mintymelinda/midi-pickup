# Stage 3 — Nine-channel mismatch, calibration and crosstalk

**Status:** Deterministic channel-mismatch and crosstalk characterization added; no calibration schedule or sensor suffix selected.  
**Authority:** TI [ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), TI [DRV5055 Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), and the [Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).

## Findings

### Hall sensor offset is not the ADC's internal offset

At 5 V, the DRV5055A2 quiescent output range is 2.43–2.57 V: ±70 mV from midpoint, or about ±459 ADS9324 codes at ±5 V. The ADS9324 system offset register examples span only about −128 to +127.75 LSB (about ±19.5 mV) in 0.25-LSB steps. The ADC's per-channel system offset trim therefore cannot remove the full Hall sensor quiescent spread by itself. The host still needs per-channel baseline calibration (or a separately justified analog offset strategy).

This is distinct from the ADS9324's internal ADC_CAL function. TI's datasheet figures show channel-to-channel offset mismatch of 40 LSB before calibration and 15 LSB after, with offset error ±30 LSB before and ±8 LSB after. These are figure observations under the stated test setup, not guaranteed min/max limits. ADC_CAL corrects internal ADC errors; it does not make an external Hall sensor's quiescent offset disappear.

### Calibration interrupts acquisition

The ADS9324 single-shot ADC_CAL wait is 125 ms. At the candidate 96 kSPS cadence, that is 12,000 lost frames per channel, or 108,000 channel samples across the nine active inputs. The free-running CONVST wait is 100,000 × tCONVST, or about 1.042 s at 96 kSPS. TI states the calibration block disconnects the external input path while it calibrates. This makes calibration scheduling an acquisition-policy decision, not a transparent background operation.

### Passive RC channel mismatch

Nine deterministic component-tolerance patterns exercise the 680 Ω / 680 Ω and 3.3 nF / 3.3 nF two-pole ladder at 8 kHz, using the existing 100 Ω Hall source-resistance assumption. The report gives per-channel magnitude and phase and the total spread. These are selected independent corners, not Monte Carlo yield or a production distribution.

### Crosstalk evidence boundary

The ADS9324 datasheet specifies isolation crosstalk of −100 dB at DC. For a 4.1 V aggressor that is about 41 µV (0.27 LSB) into one victim. A coherent eight-aggressor sum is also shown as a mathematical sensitivity bound, not a guaranteed simultaneous-channel result.

The datasheet does not give an AC crosstalk guarantee. The −80/−60/−40 dB AC rows are hypothetical sensitivity examples only; they are not measured, simulated silicon performance, or pass/fail limits. The intended magnetic spatial overlap between strings and sensors remains separate from electrical ADC/AFE crosstalk.

The reviewed TI source and the next evidence-acquisition step are documented in the [Stage 3 AC crosstalk measurement contract](stage3-ads9324-ac-crosstalk-measurement.md). That tooling does not close the evidence requirement; there are still no measured AC captures or vendor AC limit in the repository.

## Reproduction

```sh
python signal_processing/ads9324_channel_mismatch_crosstalk_study.py --report artifacts/stage3-ads9324-channel-mismatch/ads9324-channel-mismatch-report.json
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_channel_mismatch_crosstalk_study.py' --verbose
```

The report's top-level `status: passed` means its expected-outcome assertions passed; it does not claim the hardware has zero mismatch or crosstalk. See the machine-readable limitations and design decisions not made before treating any result as a selection.
