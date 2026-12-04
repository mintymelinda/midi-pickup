# Stage 3 — ADS9324 startup and sample alignment

**Status:** Pending approval as part of draft PR #132. Startup/sample-alignment exact-head run #611 passed all 65 workflow steps; combined-branch run #649 passed all 68 steps after the static/dynamic field increment was merged into this branch. No Hall startup delay, output data length, SCLK rate, reset pulse width or MCU capture edge is selected.  
**Stack:** Sixteenth Stage 3 increment, stacked on the Stage 3 noise-budget branch.  
**Authority:** TI [ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), TI [DRV5055 Rev C SBAS640C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), and the [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md).

## Startup and reset

The ADS9324 specifies a 30 ms maximum power-up time with a 1 µF REFCAP capacitor. Section 7.4.2 says the tPU delay is needed after device reset. RESET is active-low and asynchronous. The datasheet specifies no required order for AVDD_5V, AVDD_1V8 and IOVDD, and the timing table does not give a minimum RESET pulse width. The model therefore uses 30 ms after reset as the ADC power-up gate, does not impose a rail-order requirement, and does not invent a reset pulse width.

The current DRV5055 Rev C datasheet (SBAS640C, June 2026) no longer includes the numeric tON row present in the older Rev B document. The historical Rev B value of 175–330 µs is recorded for traceability only and is not used as a Rev C guarantee. Consequently, the ADS9324's 30 ms power-up delay does not prove that all nine Hall outputs have settled. The acquisition state remains gated until all nine Hall outputs satisfy an application-defined stable-output qualification; its numeric threshold and timeout remain open.

ADC_CAL is described in the functional section as optional and user-triggered. A Table 5.5 footnote notes ADC_CAL during the electrical-characteristics test condition; this is not treated as an unconditional automatic runtime action. If ADC_CAL is requested, wait for CALIB_BUSY_FLAG to clear and use the T_WAIT accounting from the preceding mismatch/calibration increment. No separate power-up calibration delay is invented.

## Four-lane readout budget at 96 kSPS

The ADS9324 supports 16-bit and 24-bit output data lengths and 1/2/4/8-lane serial modes. The 4-lane candidate uses D7:D4 and reads all sixteen ADC channels each conversion.

| Data length | SCLK cycles per 16-channel frame | Data-only lower bound | Minimum SCLK including 48 ns CS overhead |
|---|---:|---:|---:|
| 16-bit | 64 | 6.144 MHz | 7.018 MHz |
| 24-bit | 96 | 9.216 MHz | 10.528 MHz |

The 24-bit output mode carries the 16-bit conversion result plus eight trailing zero bits when oversampling is disabled; it does not increase ADC resolution. The 16-bit data length is the register default, while the lane count default is eight lanes. Neither 16/24-bit length nor four-lane operation is selected by this study.

At 96 kSPS the sample period is 10.4167 µs. The ADS9324 specifies conversion data available within 1.25 µs after the falling edge of CONVST, leaving a 9.1667 µs readout window before the next conversion. The modeled 48 ns frame overhead is the sum of CS-high, CS-to-first-SCLK setup and last-SCLK-to-CS hold requirements.

- At 60 MHz, 16-bit mode takes 1.115 µs including overhead and leaves 8.052 µs; 24-bit mode takes 1.648 µs and leaves 7.519 µs.
- At 12 MHz, 24-bit mode takes 8.048 µs and leaves only 1.119 µs.
- At 10 MHz, 24-bit mode takes 9.648 µs and misses the available readout window.
- The 9.216 MHz data-only lower bound from the earlier digital-filter study applies to the 24-bit frame. A 16-bit frame has a 6.144 MHz data-only lower bound.

These are transfer-time bounds, not proof of MCU capture timing. TI specifies 16 ns CS-to-data-valid, 17 ns SCLK-to-data-valid and 7.6 ns previous-data-valid timing. The selected MCU input setup/hold, SCLK capture edge/phase and board delay must be checked before claiming a safe SCLK. The ADS9324's 0–5 ns digital output delay adjustment is not a substitute for that host-specific timing analysis.

## Sample alignment and frame integrity

The ADC converts all sixteen channels simultaneously at the falling edge of CONVST. The serial readout happens afterward and must not change the sample timestamp. Every channel word in a frame carries the same conversion sequence and CONVST timestamp.

Drop the entire frame if any of these occur:

- DRDY is missing or later than the 1.25 µs conversion-time maximum.
- The serial readout overlaps the next CONVST.
- Fewer than all sixteen channel words are received.
- The conversion sequence is duplicated or has a gap.
- ADC_CAL is still busy.
- RESET_DETECT_FLAG is set.
- Any of the nine Hall outputs has not passed its startup qualification.

Never combine channels from different conversion indices or reuse stale channel words. The 9 Hall observations and any reference/rail-monitor inputs keep their channel identities within the complete sixteen-channel ADC frame.

## Reproduction

    python signal_processing/ads9324_startup_sample_alignment_study.py --report artifacts/stage3-startup-sample-alignment/startup-sample-alignment-report.json
    python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_startup_sample_alignment_study.py' --verbose

The CI artifact contains the 20-case 16/24-bit SCLK sweep, startup/reset evidence, frame-validity examples, assertions and explicit open timing limits.

## Exact-head validation

Updated startup/sample-alignment exact-head run [#611](https://github.com/mintymelinda/midi-pickup/actions/runs/47394082232) passed all 65 workflow steps. The 20-case report passed its assertions and uploaded `stage3-startup-sample-alignment`. After the seventeenth increment was merged into this branch, combined PR #132 branch run [#649](https://github.com/mintymelinda/midi-pickup/actions/runs/47433087086) passed all 68 workflow steps.

The calculated minimum SCLK including CS overhead is 7.01857 MHz for 16-bit output and 10.52785 MHz for 24-bit output. At 60 MHz, the bursts take 1.1147 µs and 1.648 µs, leaving 8.052 µs and 7.5187 µs in the 9.1667 µs readout window. The 24-bit frame fits at 12 MHz with 1.1187 µs margin but fails at 10 MHz. These are transfer-time bounds, not MCU timing closure. The report retains an unknown system-ready time because current DRV5055 Rev C has no numeric tON bound. For every accepted frame, all sixteen channel timestamps are asserted equal to the same CONVST falling-edge timestamp; any frame-integrity fault drops all sixteen values together. This closes the deterministic sample-index model only, not MCU timing or physical behavior.

## Limitations

- The current DRV5055 Rev C does not provide a numeric tON bound. The older Rev B 175–330 µs figure is historical only.
- The 30 ms ADS9324 tPU bound does not establish Hall-output readiness.
- The Hall stable-output qualification threshold and timeout are not selected.
- The ADC_CAL functional description calls the feature optional and user-triggered; no unconditional automatic calibration action or duration is assumed.
- The timing model excludes MCU input setup/hold, capture edge/phase, DMA/interrupt latency, software scheduling, PCB trace delay, output loading and signal integrity.
- The readout model assumes all sixteen channels are transmitted even if some are unused by the application.
- Optional diagnostic and randomizer status fields are not enabled in the base frame count; enabling them may increase the frame length and must be included in a later schedule.
- No physical startup waveform, reset waveform, MCU implementation or bench validation is represented.

## Next Stage 3 work

Reconcile the static-magnet bias and dynamic string-motion field envelope without removing the existing A2 clipping witnesses. Then review the combined input-range, mismatch/crosstalk, noise and startup/sample-alignment evidence against the Stage 3 exit criteria. Stage 3 remains active; this increment does not authorize PCB design or claim physical validation.
