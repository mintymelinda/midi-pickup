> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Design note 010 — ADS131M08 output CRC validation

**Status:** Implemented in the frame decoder and startup path; host-tested with deterministic vectors. No physical ADC CRC capture has been performed.

## 1. Device CRC configuration

The startup MODE value is `0x0110`. Its CRC_TYPE bit (bit 11) remains zero, selecting the ADS131M08 default 16-bit CCITT polynomial. The datasheet specifies:

- Seed: `0xFFFF`
- Polynomial: `x^16 + x^12 + x^5 + 1` (`0x1021`)
- MSB-first, non-reflected processing
- No final XOR
- The output CRC is always present; it cannot be disabled

Input CRC remains disabled (`RX_CRC_EN=0`). This note covers output CRC validation only.

## 2. Frame coverage and packing

The configured 24-bit output frame is ten words (30 bytes):

1. STATUS/response word
2. ADC channel 0
3. ADC channel 1
4. ADC channel 2
5. ADC channel 3
6. ADC channel 4
7. ADC channel 5
8. ADC channel 6
9. ADC channel 7 (auxiliary/witness)
10. Output CRC word

CRC coverage is the first nine words in wire order: 27 bytes. The CRC word contains the 16-bit CRC MSB-aligned in its 24-bit word; the final byte is zero padding. The implementation validates both the CRC value and the padding byte.

## 3. Firmware behavior

- `crc16Ccitt()` implements the datasheet's non-reflected CCITT algorithm.
- `validateOutputCrc()` checks the complete 30-byte frame before `decodeFrame()` exposes any channel values.
- Invalid CRC values and nonzero CRC padding are distinct decode errors.
- The DMA consumer discards invalid frames and increments both the general decode-error counter and the dedicated output-CRC error counter.
- Startup command-response frames (WREG acknowledgement, MODE/CLOCK readback, STATUS, and post-SYNC frames) are CRC-checked too. A failure reasserts RESET and prevents DRDY capture from being enabled.

## 4. Deterministic tests

- Standard CRC-16/CCITT-FALSE vector `"123456789"` produces `0x29B1`.
- The synthetic 27-byte response-plus-eight-channel payload in the host test produces `0x1903`; the corresponding 24-bit CRC word is `0x190300`.
- A corrupted channel byte is rejected.
- A nonzero low padding byte in the CRC word is rejected.
- Existing null-input, frame-length, sign-extension, channel-order, auxiliary-channel, and queue tests remain in place.

These tests verify the software algorithm and framing contract. They are not a captured silicon test vector and do not prove physical SPI integrity.

## 5. Open physical validation

- Capture a real ADS131M08 30-byte frame and compare the device CRC with the host implementation.
- Inject controlled MOSI/MISO bit errors and confirm CRC rejection and counter behavior.
- Verify the startup WREG/RREG/STATUS responses pass CRC before acquisition is enabled.
- Confirm CRC failure leaves RESET asserted and does not publish samples.

## 6. References

- Texas Instruments, [ADS131M08 datasheet SBAS950B Rev. B](https://www.ti.com/lit/ds/symlink/ads131m08.pdf), Section 8.3.12 (CRC algorithm, seed, and polynomial) and Section 8.5.1.8 (MSB-aligned communication words).
