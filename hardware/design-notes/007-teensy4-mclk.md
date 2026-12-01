> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Design note 007 — Teensy 4.0 ADC MCLK1 generation

**Decision:** Generate the ADS131M08's nominal 8.192 MHz CLKIN from the Teensy 4.0 i.MX RT1062 SAI1 MCLK1 output on pin 23.

**Status:** Register configuration is implemented in the Teensy 4.0 firmware target and compile-tested in CI. The host tests verify the exact rational clock plan. No physical frequency, duty-cycle, jitter, or startup measurement has been made.

## 1. Exact clock plan

The i.MX RT1062 uses a 24 MHz reference. Configure PLL4 with:

- DIV_SELECT = 28
- NUM = 6720
- DENOM = 10000
- POST_DIV_SELECT = 2 (NXP encoding: divide by 1)
- AUDIO_DIV_MSB/LSB = 00 (divide by 1)

The resulting PLL4 frequency is:

\[
24\,\text{MHz}\times\left(28+\frac{6720}{10000}\right)=688.128\,\text{MHz}
\]

Route PLL4 to the SAI1 clock root and apply:

- SAI1 pre-divider register = 3, corresponding to divide by 4
- SAI1 post-divider register = 20, corresponding to divide by 21
- Total SAI1 root divider = 84

Therefore:

\[
\frac{688.128\,\text{MHz}}{4\times21}=8.192\,\text{MHz}
\]

The rational division is exact relative to the 24 MHz reference. Actual output tolerance and jitter inherit the Teensy reference source and PLL behavior and must be measured.

## 2. MCLK1 routing

- CCM_CSCMR1 selects PLL4 as the SAI1 clock-root source.
- CCM_CS1CDR applies the 4 × 21 clock divider.
- IOMUXC_GPR_GPR1 selects SAI1 clock root (MCLK1 source 0) and sets MCLK direction to output.
- Teensy pin 23 is muxed to ALT3, SAI1_MCLK1.

No SAI transmit or receive stream is enabled. MCLK1 is the only SAI signal exposed. The firmware checks that SAI1 is not already active and refuses to retune PLL4 if another subsystem has it enabled with a different plan. PLL lock has a bounded 20 ms timeout.

This follows the PLL4 and SAI1 clock-root programming approach in PJRC's Teensy Audio implementation, adapted to the exact 8.192 MHz target without starting an audio data path.

## 3. Safe startup state

At boot, firmware:
1. Configures ADC RESET/SYNC pin 3 as output-low.
2. Configures ADC CS pin 10 as output-high.
3. Leaves DRDY pin 2 as an input.
4. Configures the PLL4/SAI1 clock root and exposes MCLK1 on pin 23.
5. Leaves the ADC held in reset.

This deliberately does not start conversion. SPI mode, register configuration, CRC mode, reset release, DRDY handling, and DMA are separate follow-up work.

## 4. Validation

- Host C++ tests assert PLL4 = 688.128 MHz, SAI1 divider = 84, and nominal MCLK1 = 8.192 MHz.
- The pinned PlatformIO teensy40 environment compiles the register-level implementation.
- CI cannot verify the physical output waveform. Before ADC acquisition is enabled, scope the MCLK1 pin at the Teensy header and verify frequency, duty cycle, startup stability, jitter, and behavior with the ADC held in reset.
- Confirm no other firmware library configures PLL4 or SAI1. The driver fails closed on detected PLL4/SAI1 conflicts.

## 5. References

- NXP [i.MX RT1060 Processor Reference Manual, Rev. 3](https://www.pjrc.com/teensy/IMXRT1060RM_rev3.pdf), PLL_AUDIO register and SAI1 clock-root/MCLK1 routing.
- PJRC [Teensy Audio output_i2s.cpp](https://github.com/PaulStoffregen/Audio/blob/master/output_i2s.cpp), SAI1 clock-root and MCLK1 pin configuration.
- PJRC [Teensy Audio imxrt_hw.cpp](https://github.com/PaulStoffregen/Audio/blob/master/utility/imxrt_hw.cpp), PLL4 programming sequence.
- PJRC [Teensy 4.0 pinout](https://www.pjrc.com/teensy/pinout.html), pin 23 MCLK1.
