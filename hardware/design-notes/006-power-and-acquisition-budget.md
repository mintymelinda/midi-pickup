> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Design note 006 — Rev A power and acquisition timing budget

**Status:** First-pass datasheet-derived budget. This closes the arithmetic and documents the major unknowns; it is not a measured power result, an approved USB-current rating, or a validated real-time firmware budget.

## 1. Power domains

- USB/VIN 5 V powers the Teensy 4.0 module and the input of the board's TPS7A2033PDBVR regulator.
- TPS7A2033PDBVR generates +3V3_A for the seven DRV5055A2 sensors, ADS131M08 AVDD/DVDD, OPA320, OPA2320, TMUX1136, and controller pull-up networks.
- The Teensy's onboard 3.3 V output is not used to power the analog rail. The Teensy is a separate USB/VIN load.
- The OLED module is external. Its own supply current is not included; only the two on-board I²C pull-ups are counted.

## 2. +3V3_A current reference case

The following subtotal combines datasheet maxima where available with explicit worst-case resistor loading. The ADS131M08 current figures are only specified under the datasheet's 4 kSPS high-resolution test condition, not the project's 32 kSPS target.

| Load | Calculation / source | Current |
|---|---|---:|
| Seven DRV5055A2 sensors | 7 × 4.0 mA maximum at 3.3 V | 28.000 mA |
| ADS131M08 | AVDD 7.7 mA + DVDD 0.9 mA maximum, high-resolution mode at 4 kSPS | 8.600 mA |
| OPA320 | 1.85 mA maximum at 5.5 V, used conservatively at 3.3 V | 1.850 mA |
| OPA2320 | 2 × 1.70 mA maximum at 5.5 V, used conservatively at 3.3 V | 3.400 mA |
| Logic pull-ups | R4/R5, R212/R214, R230–R235: 10 × 3.3 V / 10 kΩ, all low | 3.300 mA |
| OLED I²C pull-ups | R240/R241: 2 × 3.3 V / 4.7 kΩ, both low | 1.404 mA |
| VCM divider | 3.3 V / (10 kΩ + 10 kΩ) | 0.165 mA |
| Calibration output branches | R206/R207/R208/R209: 4 × 3.3 V / 10 kΩ rail-to-ground stress bound | 1.320 mA |
| **Documented 3.3 V load subtotal** | | **48.039 mA** |

TMUX1136 supply current is 3 nA typical in TI's product data and is not a maximum specification, so it is recorded separately and omitted from the subtotal. TPS7A20 ground current is an input-side load, not an output-rail load: use 15 µA maximum when estimating the 5 V input current. ESD leakage and external OLED-module current are not included.

The resulting LDO input-current reference is approximately 48.054 mA including the regulator's 15 µA maximum ground current. PJRC lists approximately 100 mA typical Teensy 4.0 consumption at 600 MHz, giving an indicative USB input reference near 148.1 mA before external module current. This is not a worst-case USB budget: the Teensy figure is typical, and the ADC current table does not characterize the target 32 kSPS operating point or active SPI traffic.

### Important ADC current limitation

TI's ADS131M08 Rev. B electrical-characteristics table gives 7.7 mA AVDD and 0.9 mA DVDD maximum in high-resolution mode under its stated 4 kSPS test conditions. The table footnote says the digital-current measurement uses SPI idle and the internal oscillator disabled. The signal-processing benchmark uses 32 kSPS high-resolution mode. Do not treat the 8.6 mA table value as a guaranteed upper bound at 32 kSPS with active SPI. The analog-rail budget remains provisional until current is measured at the actual clock, data rate, enabled-channel configuration, and SPI activity.

## 3. LDO dissipation reference

The fitted schematic candidate is TPS7A2033PDBVR (SOT-23-5). TI specifies 300 mA output capability, 145 mV maximum dropout for the DBV package at 300 mA, and 187.1 °C/W junction-to-ambient thermal resistance under the datasheet test condition.

Using the 48.039 mA output-load reference and 15 µA regulator ground current:

| USB input case | Estimated LDO dissipation | Datasheet θJA temperature rise |
|---|---:|---:|
| 5.00 V | 81.7 mW | 15.3 °C |
| 5.25 V | 93.8 mW | 17.5 °C |

This is a first-order package estimate, not a board thermal simulation or measurement. Actual copper area, enclosure temperature, airflow, and the uncharacterized 32 kSPS ADC load affect junction temperature. The 300 mA electrical rating does not by itself prove thermal suitability at every load and ambient.

## 4. ADS131M08 frame and SPI timing

The full ADS131M08 frame is ten 24-bit words (30 bytes): the host sends a command, an input-CRC placeholder (zero while RX_CRC_EN is disabled), and eight zero-fill words; the device returns a command response, eight channel words, and an always-present output CRC word. The decoder extracts status and eight channels and validates the trailing output CRC before decoded samples are delivered. The selected high-resolution benchmark operating point is:

- CLKIN: 8.192 MHz
- fMOD: 4.096 MHz
- OSR: 128
- Output rate: 32 kSPS (31.25 µs per frame)
- Sinc³ group delay: 46.5088 µs
- Frame: 240 bits (30 bytes), or 960 kB/s at 32 kSPS

At DVDD from 2.7 V to 3.6 V, TI specifies a 40 ns minimum SCLK period (25 MHz maximum), 16 ns CS-to-first-clock delay, 10 ns final-clock-to-CS delay, and 15 ns minimum CS-high interval. The table below includes those three CS allowances in addition to the ideal 240-clock transfer:

| SCLK | Ideal wire time | Transaction with 41 ns CS allowance | Sample-period occupancy | Time before next DRDY period |
|---:|---:|---:|---:|---:|
| 8 MHz | 30.000 µs | 30.041 µs | 96.13% | 1.209 µs |
| 16 MHz | 15.000 µs | 15.041 µs | 48.13% | 16.209 µs |
| 25 MHz | 9.600 µs | 9.641 µs | 30.85% | 21.609 µs |

The 25 MHz case is the ADS131M08 timing ceiling, not a selected or bench-verified Teensy SPI setting. These figures are idealized bus occupancy only. They exclude driver gaps, DMA setup, interrupt latency, chip-select GPIO overhead beyond the datasheet minima, and signal-integrity constraints. The time remaining before the next sample is not a CPU-processing budget.

The datasheet SPI mode is CPOL=0, CPHA=1. Firmware configures nominal MCLK1 through PLL4/SAI1 and a 16 MHz SPI0 mode-1 asynchronous DMA transport. Startup waits for the DRDY SPI-ready edge, configures MODE=0x0110 and CLOCK=0xFF82, verifies readback, synchronizes, discards four settling frames, and then enables the DRDY ISR. Physical frequency/duty/jitter, signal integrity, DRDY-to-DMA latency, and overrun behavior still require scope validation.

## 5. Filter delay, reset, and buffering

The ADS131M08 sinc³ group delay is:

\[
t_g=\frac{3(128-1)}{2(4.096\,\text{MHz})}=46.5088\ \mu s
\]

The ADS131M08 reset pulse requirement is 2048 CLKIN cycles, or 250 µs at 8.192 MHz. The datasheet's typical power-on-reset interval is also 250 µs. Firmware holds RESET low while starting MCLK1 and prewarming SPI DMA, then asserts RESET for 300 µs, waits for the DRDY low-to-high SPI-ready transition, writes MODE=0x0110 and CLOCK=0xFF82, verifies WREG acknowledgement and register readback, pulses SYNC for 1 µs, discards four settling frames, and only then enables falling-edge DRDY DMA capture. See [design note 009](009-ads131m08-register-startup.md).

The host unit test still uses a four-slot example queue (three usable frames, 93.75 µs at 32 kSPS). The first Teensy DMA transport uses an eight-slot raw-frame queue (seven usable frames, 218.75 µs at 32 kSPS) as a provisional service buffer. This depth is not validated until worst-case consumer stalls and queue overruns are measured on hardware.

## 6. Open validation items

1. Measure +3V3_A current with all seven sensors, the ADS131M08 in 32 kSPS high-resolution mode, active SPI, both amplifiers, and the external OLED/module attached.
2. Measure TPS7A2033PDBVR temperature on the actual PCB at worst-case ambient and USB input.
3. Scope-verify the implemented Teensy 4.0 MCLK1 output at 8.192 MHz for frequency, duty cycle, jitter, and startup ordering.
4. Scope-validate the implemented SPI mode 1 (CPOL=0, CPHA=1), asynchronous DMA, 30-byte/10-word frame, register readback, and DRDY startup on hardware. Input CRC is disabled but the output CRC word is always present and validated in software; physical confirmation remains open.
5. Measure DRDY-to-complete-frame latency, missed-frame/overrun behavior, and worst-case seven-channel processing time on the actual Teensy 4.0.
6. Revisit the queue depth after measured processing and interrupt stalls are available.

## 7. References

- [TI DRV5055 datasheet, SBAS640C Rev. C](https://www.ti.com/lit/ds/symlink/drv5055.pdf)
- [TI ADS131M08 datasheet, SBAS950B Rev. B](https://www.ti.com/lit/ds/symlink/ads131m08.pdf)
- [TI OPA320 / OPA2320 datasheet, SBOS513F](https://www.ti.com/lit/ds/symlink/opa320.pdf)
- [TI TMUX1136 datasheet, SCDS402B Rev. B](https://www.ti.com/lit/ds/symlink/tmux1136.pdf)
- [TI TPS7A20 datasheet, SBVS338H Rev. H](https://www.ti.com/lit/ds/symlink/tps7a20.pdf)
- [PJRC Teensy 4.0 technical information](https://www.pjrc.com/store/teensy40.html)
