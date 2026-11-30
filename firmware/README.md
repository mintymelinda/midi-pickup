# Firmware and ADS131M08 acquisition

**Stage:** host-tested eight-channel frame decoding and auxiliary-source state selection; Teensy 4.0 MCLK1 plus SPI0 mode-1 DMA transport and a gated DRDY ISR hook are implemented and compile-tested. The 30-byte/10-word ADS131M08 frame is used; the output CRC word is preserved but not validated. DRDY capture remains disabled and the ADC held in reset until register configuration and readiness sequencing are added. CI does not require physical hardware.

## Source layout

- `include/ads131m08/frame_decoder.hpp`: 24-bit frame contract, seven-string sample array, and separate auxiliary sample.
- `include/ads131m08/auxiliary_input.hpp` / `src/ads131m08/auxiliary_input.cpp`: host-testable calibration/witness/transition/fault state machine.
- `src/ads131m08/frame_decoder.cpp`: big-endian word decoding and signed 24-bit extension for all eight ADC channels.
- `include/ads131m08/spsc_ring_buffer.hpp`: bounded single-producer/single-consumer queue with explicit dropped-frame count.
- `tests/test_main.cpp`: host tests for channel order, sign boundaries, malformed lengths, FIFO ordering, wraparound, and overflow.
- `src/ads131m08/teensy4_mclk.cpp`: configure PLL4 and SAI1 clock root to generate nominal 8.192 MHz on MCLK1 pin 23, with PLL/SAI conflict checks.
- `src/ads131m08/teensy4_spi_dma.cpp`: configure SPI0 mode 1 at 16 MHz, prewarm DMA in thread context, provide a gated DRDY ISR, transfer 30-byte/10-word frames asynchronously, maintain the M7 data cache, preserve the output CRC word, and queue frames for main-loop decoding.
- `include/ads131m08/teensy4_mclk_plan.hpp`: pure compile-time clock plan and exact-frequency assertions.
- `src/main.cpp`: starts MCLK1 and SPI0 DMA while holding ADC RESET low and CS high; the ADC cannot convert until the later register/startup stage releases reset.
- `platformio.ini`: pinned PlatformIO Teensy 4.0 build target.

## Frame contract

The decoder accepts exactly 30 bytes: ten big-endian 24-bit words consisting of one status word, ADC channels 0 through 7, and the always-present output CRC word. It retains the raw status and CRC words, sign-extends channels 0 through 6 into the seven-string payload, and sign-extends channel 7 into a separate `auxiliary` field. The diagnostic sample is not included in the string-channel array. The output CRC is preserved but not yet validated.

This is the 24-bit data-word framing contract with CRC disabled. It is not a complete SPI transaction driver. The caller must supply one aligned, complete frame. CRC-enabled frames, alternate word lengths, command/response pipeline behavior, register programming, and status-bit interpretation are not implemented. The parser rejects any other byte count rather than silently accepting a truncated or misaligned frame.

## Buffer contract

The queue has one producer and one consumer. It reserves one storage slot to distinguish full from empty; a storage size of eight therefore holds seven frames. When full, it rejects the newest frame and increments a monotonic dropped-frame counter. It never overwrites unread data or blocks the producer.

The implementation uses C++ atomics with acquire/release ordering. This is a single-producer/single-consumer contract, not a multi-producer queue. Its interrupt/DMA suitability and worst-case timing have not yet been benchmarked on the i.MX RT1062.

## Deliberately not implemented yet

- ADS131M08 register configuration and release-from-reset/startup sequencing.
- Physical validation of MCLK1, SPI signal integrity, DRDY-to-DMA latency, queue overruns, and worst-case frame service. The transport is implemented but is not yet validated against a running ADC.
- Output CRC verification, timeout recovery, or command/response pipeline handling. Input CRC is disabled; the output CRC word is still part of every frame.
- Measured throughput, interrupt jitter, and worst-case processing time.
- Physical Teensy/ADC validation.

The Teensy 4.0 SPI0/MCLK1/DRDY/RESET pin map is documented in [design note 004](../hardware/design-notes/004-teensy-40-controller.md). MCLK1 and the first SPI0 DMA/DRDY transport stage are implemented in firmware; see [design note 007](../hardware/design-notes/007-teensy4-mclk.md) and [design note 008](../hardware/design-notes/008-teensy4-spi-dma.md). Hardware acquisition remains blocked on ADC register/CRC configuration, reset release, and physical validation. The portable parser and queue establish a tested foundation without inventing hardware pin assignments or claiming live acquisition.

## Build and test

Host tests:

```sh
g++ -std=c++17 -Wall -Wextra -Werror -pedantic \
  -Ifirmware/include \
  firmware/src/ads131m08/frame_decoder.cpp \
  firmware/tests/test_main.cpp \
  -o /tmp/ads131m08-host-tests
/tmp/ads131m08-host-tests
```

Teensy 4.0 build:

```sh
python -m pip install platformio==6.1.18
pio run --environment teensy40
```

The GitHub Actions workflow runs both jobs for pull requests. PlatformIO documents the `teensy40` board identifier and Arduino framework for the Teensy 4.0: https://docs.platformio.org/en/latest/boards/teensy/teensy40.html


## Auxiliary source-selection contract

No witness module detected requests calibration mode; a detected module requests witness mode. Any source change enters `Transition` and auxiliary samples are rejected until the analog integration layer calls `markSettled()` after a calculated/validated settling interval. Hardware/detection faults enter `Fault` and invalidate the auxiliary stream. The selector does not debounce a GPIO, drive the analog switch, or invent a settling time. The analog switch must be break-before-make and must never connect the calibration driver to the external coil simultaneously. See [design decision 003](../hardware/design-notes/003-auxiliary-channel-and-controls.md).

The seven string channels remain unchanged and the auxiliary sample is never sent to the pitch tracker.


## Selected controller and planned ADC pin map

The selected MCU is now the PJRC Teensy 4.0. The ADS131M08 remains the external simultaneous-sampling ADC; the Teensy's internal ADC is not used for the seven string channels. The 4.0 retains the i.MX RT1062 Cortex-M7 at 600 MHz and 1 MB RAM, with 2 MB flash rather than the 4.1's 8 MB. The project does not require the 4.1's onboard Ethernet or microSD socket.

The original SPI1 mapping used MOSI1 pin 26 and SCK1 pin 27, which are underside pads on Teensy 4.0. To keep the module socketable using its normal through-hole headers, the planned Rev B controller mapping moves the ADC to the accessible primary SPI port:

| Signal | Teensy 4.0 pin | Function |
|---|---:|---|
| ADC chip select | 10 | CS / SPI0 |
| ADC MOSI | 11 | MOSI / SPI0 |
| ADC MISO | 12 | MISO / SPI0 |
| ADC SCK | 13 | SCK / SPI0 |
| ADC DRDY | 2 | GPIO interrupt |
| ADC RESET/SYNC | 3 | GPIO |
| ADC CLKIN | 23 | MCLK1 |

The board-level pin map is implemented in CAD. Firmware configures nominal 8.192 MHz MCLK1 and SPI0 DMA transport; the DRDY hook is not enabled until ADC register setup is complete. RESET remains low and CS inactive; ADC register programming and reset release remain unimplemented. The exact physical header orientation and all pin-to-net mappings still require mechanical and bench validation.
