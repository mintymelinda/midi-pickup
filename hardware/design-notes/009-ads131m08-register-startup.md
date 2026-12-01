> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Design note 009 — ADS131M08 register configuration and startup

**Status:** Implemented in firmware and compile-tested. No physical Teensy/ADC startup or live-stream validation has been performed.

## 1. Clock and data-rate configuration

The Teensy 4.0 supplies nominal 8.192 MHz MCLK1. In high-resolution mode the ADS131M08 modulator clock is CLKIN/2 = 4.096 MHz. OSR=128 therefore gives:

\[
f_{\mathrm{DATA}}=\frac{8.192\ \mathrm{MHz}}{2 \times 128}=32\ \mathrm{kSPS}
\]

| Register | Address | Value | Purpose |
|---|---:|---:|---|
| MODE | 0x02 | 0x0110 | 24-bit word length, timeout enabled, input CRC disabled, reset flag cleared, default DRDY selection/format |
| CLOCK | 0x03 | 0xFF82 | All eight channels enabled, internal crystal oscillator disabled for external CLKIN, internal reference selected, OSR=128, high-resolution power mode |

The two-register WREG command is 0x6101 (MSB-aligned as 0x610100 in the 24-bit command word). Register values are also MSB-aligned: MODE is 0x011000 and CLOCK is 0xFF8200. The WREG acknowledgement is 0x4101 in the following frame. Firmware verifies this acknowledgement and reads both registers back using single-register RREG commands before enabling acquisition.

MODE keeps RX_CRC_EN and REGCRC_EN disabled. The ADS131M08 output CRC word is nevertheless always present in every output frame; firmware validates that raw 24-bit word using CRC-16/CCITT before accepting the response or sample frame; see [design note 010](010-output-crc-validation.md).

## 2. Channel and analog-input configuration

All eight channels are enabled by CLOCK=0xFF82. Channel-specific settings are intentionally left at datasheet reset defaults:

- GAIN1 and GAIN2 reset to zero, selecting gain 1 on every channel.
- CHn_CFG reset MUX=00 selects the differential AINnP-AINnN input.
- Channel phase offsets remain zero.
- DCBLOCK resets to zero, so the internal digital DC-block filter is disabled.

This matches the controller schematic: each Hall signal is AC-coupled to the positive ADC input, while the negative input is biased to the buffered VCM common-mode node. Channels 0–6 feed the seven string sensors; channel 7 remains the auxiliary/witness input. The firmware does not silently remap the sensor channels or enable an additional digital high-pass filter.

## 3. Reset and SPI-ready sequence

1. Keep RESET/SYNC low while MCLK1 is configured and the SPI0 DMA channels are prewarmed with CS high.
2. Assert RESET low for 300 µs. At 8.192 MHz this exceeds the 2048-CLKIN-cycle hardware-reset minimum.
3. Attach a rising-edge interrupt to DRDY, release RESET, and wait for the required low-to-high DRDY transition that indicates the SPI interface is ready. A timeout fails closed and reasserts RESET.
4. Poll for DRDY low before each complete 30-byte transaction. DRDY remains low until the full output frame has been shifted out.
5. Send the MODE/CLOCK WREG frame, then a NULL frame to clock out and verify the WREG acknowledgement.
6. Read MODE and CLOCK back individually with RREG/NULL pairs. Read STATUS and confirm the reset flag is clear.
7. Pulse RESET/SYNC low for 1 µs. This is within the SYNC pulse range (1–2047 CLKIN periods), not the full-reset range; it resynchronizes the digital filters and clears the two-sample FIFO.
8. Read and discard four complete conversions after synchronization, then attach the falling-edge DRDY capture interrupt. The ISR only records a timestamp/pending flag; the main loop starts the asynchronous DMA transfer.

Any SPI-ready, DRDY, acknowledgement, or readback failure raises CS, disables DRDY capture, reasserts RESET low, and reports a distinct startup result. The application does not expose samples from a partially configured converter.

## 4. Command/response pipeline and frame format

Every complete transfer is ten 24-bit words (30 bytes). In normal capture the host sends a NULL command (0x000000), a zero input-CRC placeholder because RX_CRC_EN is disabled, and eight zero-fill words. The device returns a response/status word, eight channel words, and the always-present output CRC word.

For WREG with input CRC disabled, register data immediately follows the command word; no CRC placeholder is inserted between the WREG command and its data. RREG and NULL frames retain the zero input-CRC placeholder. Commands are pipelined: WREG acknowledgement and RREG register data appear in the response word of the following frame. Firmware explicitly clocks out those responses before returning to normal NULL-command acquisition.

Register words and command/response words contain 16 meaningful bits MSB-aligned in each 24-bit word, with the low eight bits zero. ADC channel words use the full signed 24-bit payload.

## 5. Settling and runtime queue

The SYNC pulse clears the converter's two-sample output FIFO and re-synchronizes the digital filters. TI datasheet SBAS950B Table 8-3 specifies 856 CLKIN cycles of sinc³ settling at OSR=128. With 8.192 MHz CLKIN and 32 kSPS, each output period is 256 CLKIN cycles; 856/256 = 3.34375 periods. Firmware therefore reads and discards four complete conversions before exposing frames to the normal DMA queue. This is a datasheet-derived minimum for the digital filter, not a measured analog channel-8 source-switch settling interval. The runtime queue has eight storage slots and seven usable frames, equivalent to 218.75 µs of backlog at 32 kSPS. This depth remains provisional until measured under physical worst-case processing load.

At 16 MHz SPI, a 30-byte frame requires 240 SCLKs and 15.0 µs ideal wire time. Including the 41 ns CS allowance, the idealized transaction is 15.041 µs, or 48.13% of a 31.25 µs sample period. Software latency, DMA setup, ISR latency, and physical signal integrity are not included in this idealized budget.

## 6. Open validation

- Verify MCLK1 frequency, duty cycle, startup, and jitter on the physical Teensy 4.0.
- Scope SCLK, MOSI, MISO, CS, RESET/SYNC, and DRDY; verify the SPI-ready edge and register readback.
- Confirm 32 kSPS data cadence, channel ordering, differential polarity, and the 30-byte frame.
- Confirm output CRC-16 behavior against physical ADC frames; input CRC remains disabled for this initial configuration.
- Measure DRDY-to-DMA-start/completion latency, queue high-water mark, drops, and worst-case processing time.
- Validate actual Hall sensor amplitude and common-mode margins against the ADS131M08 input range.

## 7. References

- [TI ADS131M08 datasheet, SBAS950B Rev. B](https://www.ti.com/lit/ds/symlink/ads131m08.pdf), register map and sections on SPI frame format, register commands, reset/SPI readiness, and SYNC behavior.
- [Controller schematic and architecture checker](../kicad/README.md).
- [Teensy SPI/DMA implementation](008-teensy4-spi-dma.md).
