# P0 — Teensy 4.0 FlexIO1 GPIO loopback prototype

**Status:** Test-only firmware target and host-side plan tests implemented in PR #152. Compile validation is not a physical loopback result. No ADS9324 is connected, no SCLK has been measured, and no P0 checkbox is closed by this prototype.

## Objective and boundary

This prototype exercises the proposed Teensy 4.0 / i.MX RT1062 FlexIO1 receive path with deterministic GPIO data. It is deliberately isolated from the ADS131M08 firmware and the main firmware image. It does not configure an ADC, decode an ADS9324 frame, make a claim about 16-/24-bit converter timing, or qualify sustained 96 kSPS operation.

The test creates a bounded 64-SCLK timer burst, samples four parallel GPIO lanes through FlexIO1, and uses one shifter-status DMA request to copy the contiguous eight-word SHIFTBUF bank into aligned OCRAM. Five constant input masks (four one-hot patterns and all-high) make lane identity and repeated-nibble bank contents observable.

## Wiring

Use a Teensy 4.0 on a non-powered bench setup. Connect only Teensy logic pins and common ground; do not connect the ADC, analog front end, sensor rail, or any external voltage source.

| Teensy pin | Direction | Connection | Function |
|---:|---|---|---|
| 8 | Output | Pin 2 | GPIO lane 0 → FlexIO1 D04 |
| 9 | Output | Pin 3 | GPIO lane 1 → FlexIO1 D05 |
| 10 | Output | Pin 4 | GPIO lane 2 → FlexIO1 D06 |
| 11 | Output | Pin 33 | GPIO lane 3 → FlexIO1 D07 |
| 7 | Output | Pin 6 | Frame-start pulse → FlexIO1 D09 trigger |
| 5 | FlexIO output | Scope/logic analyzer | FlexIO1 D08 SCLK candidate |

Connect all grounds together. Pin 33 is an underside pad on Teensy 4.0 and requires a suitable temporary contact. Do not substitute a different pin without re-deriving the FlexIO mux and register mapping.

Before running, inspect the board under magnification for solder bridges and verify there is no connection to any powered external circuit. Use a logic analyzer or oscilloscope with high-impedance inputs on pin 5 and, optionally, pin 6. The sketch prints the raw eight-word bank for each test pattern.

## Current register/transfer candidate

The target source configures FlexIO1 from a nominal 120 MHz root (PLL3 USB divided by four), then a timer divisor of ten for a nominal 12 MHz SCLK. SHIFTER7 uses the direct four-bit pin input (PINSEL=4, PWIDTH=3); SHIFTER6 through SHIFTER0 are configured to chain from the adjacent shifter. SHIFTER0 status is the proposed DMAMUX request source. One DMA minor loop reads eight contiguous 32-bit SHIFTBUF registers into a 32-byte, cache-line-aligned buffer.

The timer uses the 64-cycle compare candidate TIMCMP=0x7F04 and the reference-manual SPI-master timer structure. The GPIO trigger is held high for 20 microseconds so it remains asserted through the full nominal 64-cycle burst; the reference-manual minimum of two FlexIO clocks is only the input synchronizer requirement, not the selected trigger pulse width. The timer enable mode is **trigger rising edge** (`FLEXIO_TIMCFG_ENABLE_ON_TRIGGER_RISING`), not level-sensitive trigger-high. This makes the intended burst one-shot: after the 64-cycle compare disables the timer, the still-high trigger level does not satisfy another rising-edge enable event. The trigger is selected as the internal trigger derived from FlexIO1 pin D09 (`TRGSEL(18)` with `TRGSRC=1`), not external trigger number nine. The edge-triggered timer configuration is statically regression-checked and compile-tested, but its exact output polarity, start edge, shifter ordering, DMA request cadence and cache behavior must still be confirmed on the target. These register values are an experiment configuration, not a completed timing design.

The 24-bit/96-SCLK path is intentionally not enabled. It needs a 48-byte transfer across a 32-byte shifter bank and a tested partial-bank drain/re-arm sequence before it can be claimed.

## Bench acceptance record

Record the exact Teensy board revision, core/platform package version, source commit, wiring, instrument make/model/serial/calibration state, sample rate and probe loading with every run.

- [ ] Confirm FlexIO1 clock output/root and measure SCLK frequency, duty cycle, edge quality and 64-cycle burst length.
- [ ] Confirm the external GPIO trigger is accepted and the timer starts/stops once per pulse.
- [ ] For each mask 0x1, 0x2, 0x4, 0x8, and 0xF, verify all eight words match the printed repeated-nibble expectation and the lane bit order is stable.
- [ ] Repeat at least 10,000 captures; show zero missed DMA completions, stale frames, transfer errors or incorrect bank contents.
- [ ] Verify DMA re-arm and cache-safe buffer turnover under repeated capture.
- [ ] Attach raw logic-analyzer capture, serial log, instrument metadata and SHA-256 hashes for independent review.

The host test validates only arithmetic/constants in the plan. The PlatformIO target validates compilation against the pinned Teensy toolchain. Neither qualifies the hardware. The physical checklist stays open until the raw traceable evidence above is reviewed.

## Build and run

Build only the test target:

\`\`\`sh
pio run --environment teensy40-flexio-loopback-test
\`\`\`

Flash that image to a Teensy 4.0 only after confirming the wiring above. It is a bench-only GPIO loopback image, not the main firmware and not safe to use while the ADS131M08 or ADS9324 acquisition hardware is connected.

## References

- NXP, [i.MX RT1060 Processor Reference Manual, Rev. 3](https://www.pjrc.com/teensy/IMXRT1060RM_rev3.pdf), §50.3.3.1, §50.3.3.2, §50.6.1.12, §50.6.1.20.3 and Table 50-9.
- NXP, [AN5275 — Using FlexIO for parallel camera interface](https://www.nxp.com/docs/en/application-note/AN5275.pdf). Its eight-shifter contiguous-buffer pattern is a structural reference only; its target MCU is not the i.MX RT1062.
- PJRC, [Teensy 4.0 pinout](https://www.pjrc.com/teensy/pinout.html).
- Existing source-level FlexIO feasibility study: docs/physical-characterization-p0-teensy-flexio-capture-study.md.
