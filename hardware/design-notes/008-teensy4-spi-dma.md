# Design note 008 — Teensy 4.0 SPI0 DMA frame transport

**Status:** Register-level SPI0/DMA and DRDY transport is implemented and compile-tested in the pinned Teensy 4.0 PlatformIO target. The ADS131M08 remains held in reset. No physical ADC frame, signal-integrity, or overrun test has been performed.

## 1. SPI configuration

- SPI0 pins: MOSI 11, MISO 12, SCK 13, manual CS 10.
- DRDY: pin 2, falling-edge interrupt.
- RESET/SYNC: pin 3, held low by the startup shell.
- MCLK1: pin 23, nominal 8.192 MHz from the prior clock stage.
- Mode: SPI mode 1 (CPOL=0, CPHA=1), MSB first.
- Starting SCLK: 16 MHz. This is below the ADS131M08 25 MHz timing ceiling and gives 13.5 µs ideal wire time for 216 bits. Including the datasheet's 41 ns CS timing allowance, the idealized transaction occupies 43.33% of the 31.25 µs 32 kSPS period. The SCK pin's onboard LED loading and actual board routing still require scope validation.

SPI0 is exclusively reserved for the ADS131M08. The SPI transaction is opened once and remains active for the lifetime of the acquisition transport; no other SPI device may share this bus.

## 2. Frame protocol

The transfer is 27 bytes: one 24-bit status word and eight 24-bit channel words, matching the host decoder. CRC is disabled in this frame contract. MOSI sends zero bytes; the first 24-bit word is the ADS131M08 NULL command (0x000000), which TI defines as no operation and specifically intends for ADC data capture. The remaining MOSI bits are zero fill.

The driver uses the Teensy SPI library's asynchronous transfer overload with an EventResponder. The library calls yield() while starting a DMA transaction, so it is never called from the DRDY interrupt. The DRDY ISR only records the pending event and timestamp. The main loop claims that pending event, asserts CS, and starts the DMA transfer. A new DRDY during a transfer invalidates the in-flight frame; the completion callback discards it and increments the overrun counters rather than queueing potentially mixed samples.

## 3. DMA memory and cache coherency

The i.MX RT1062 M7 data cache is not coherent with DMA. Both TX and RX buffers are 32-byte aligned, 32-byte sized, and placed in the Teensy DMAMEM section so the DMA controller can access them.

- Before transfer, TX is flushed and deleted from D-cache.
- Before transfer, RX cache lines are deleted so stale/dirty CPU lines cannot overwrite DMA data.
- After DMA completion, RX cache lines are deleted again before the CPU copies the received frame.

The first two-byte transfer runs during setup with CS high and the ADC held in reset. This prewarms/allocates the SPI library's DMA channels in thread context before DRDY can request a transfer. If DMA setup or prewarm fails, the ADC remains in reset.

The DMA-completion callback runs from the SPI library's immediate EventResponder path. It raises CS, invalidates RX cache, copies the raw frame and metadata into the SPSC queue, and clears the in-flight state. The callback does not decode pitch or perform other long-running work.

## 4. Buffering and overrun behavior

The raw-frame SPSC queue uses eight storage slots, seven usable. At 32 kSPS this holds 218.75 µs of consumer backlog. This is a provisional bounded buffer, not a claim that the main loop can always service that delay. Queue-full drops, DRDY overruns, invalidated transfers, DMA-start failures, and decoder errors are separately counted.

The queue producer is the DMA-completion callback; the consumer is the main loop. The main loop performs the 27-byte frame decode after popping raw data. Sequence numbers advance per transfer attempt, so gaps expose discarded frames.

## 5. Safe startup boundary

MCLK1 is enabled first. Firmware then initializes SPI0/DMA while ADC RESET/SYNC is still held low and CS is high. DRDY interrupt capture is attached, but the reset-held ADC does not start conversion. No ADC registers are configured and RESET is not released in this increment.

## 6. Validation and open items

- Host tests validate the SPI plan, 27-byte frame sizing, 32-byte cache-line buffer, seven-frame queue capacity, and raw-frame queue metadata preservation.
- PlatformIO compiles the Teensy 4.0 SPI/DMA implementation; firmware, hardware, and synthetic pitch workflows remain unchanged and green.
- Physical validation must verify SCK/MOSI/MISO/CS timing, MCLK frequency and duty cycle, DRDY-to-SPI-start latency, DMA completion timing, and queue/overrun counters under a real 32 kSPS ADC stream.
- ADC register setup, CRC selection, RESET/SYNC release, status-word validation, and live acquisition are separate next-stage work.

## 7. References

- [TI ADS131M08 datasheet, SBAS950B Rev. B](https://www.ti.com/lit/ds/symlink/ads131m08.pdf), Table 8-11 and section 8.5.1.10.1 (NULL command for data capture).
- [PJRC Teensy SPI library](https://github.com/PaulStoffregen/SPI/blob/master/SPI.cpp), asynchronous transfer and DMA RX completion.
- [PJRC Teensy EventResponder](https://github.com/PaulStoffregen/cores/blob/master/teensy4/EventResponder.h), immediate completion callback.
- [PJRC Teensy 4 core](https://github.com/PaulStoffregen/cores/blob/master/teensy4/imxrt.h), DMAMEM and D-cache maintenance helpers.
- [PJRC Teensy 4.0 pinout](https://www.pjrc.com/teensy/pinout.html).
