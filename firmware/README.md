# Firmware and ADS131M08 acquisition

**Stage:** host-tested eight-channel frame decoding, auxiliary-source state selection, and bounded buffering, plus a compile-only Teensy 4.1 firmware shell. CI does not require physical hardware.

## Source layout

- `include/ads131m08/frame_decoder.hpp`: 24-bit frame contract, seven-string sample array, and separate auxiliary sample.
- `include/ads131m08/auxiliary_input.hpp` / `src/ads131m08/auxiliary_input.cpp`: host-testable calibration/witness/transition/fault state machine.
- `src/ads131m08/frame_decoder.cpp`: big-endian word decoding and signed 24-bit extension for all eight ADC channels.
- `include/ads131m08/spsc_ring_buffer.hpp`: bounded single-producer/single-consumer queue with explicit dropped-frame count.
- `tests/test_main.cpp`: host tests for channel order, sign boundaries, malformed lengths, FIFO ordering, wraparound, and overflow.
- `src/main.cpp`: compile-only Teensy entry point; intentionally does not configure or clock an ADC.
- `platformio.ini`: pinned PlatformIO Teensy 4.1 build target.

## Frame contract

The decoder accepts exactly 27 bytes: nine big-endian 24-bit words consisting of one status word followed by ADC channels 0 through 7. It retains the raw status word, sign-extends channels 0 through 6 into the seven-string payload, and sign-extends channel 7 into a separate `auxiliary` field. The diagnostic sample is not included in the string-channel array.

This is the 24-bit data-word framing contract with CRC disabled. It is not a complete SPI transaction driver. The caller must supply one aligned, complete frame. CRC-enabled frames, alternate word lengths, command/response pipeline behavior, register programming, and status-bit interpretation are not implemented. The parser rejects any other byte count rather than silently accepting a truncated or misaligned frame.

## Buffer contract

The queue has one producer and one consumer. It reserves one storage slot to distinguish full from empty; a storage size of eight therefore holds seven frames. When full, it rejects the newest frame and increments a monotonic dropped-frame counter. It never overwrites unread data or blocks the producer.

The implementation uses C++ atomics with acquire/release ordering. This is a single-producer/single-consumer contract, not a multi-producer queue. Its interrupt/DMA suitability and worst-case timing have not yet been benchmarked on the i.MX RT1062.

## Deliberately not implemented yet

- ADS131M08 register configuration, reset/startup sequencing, or synchronization.
- SPI mode, clock generation, Teensy pin assignment, DMA, or DRDY ISR.
- CRC verification, timeout recovery, or command/response pipeline handling.
- Measured throughput, interrupt jitter, and worst-case processing time.
- Physical Teensy/ADC validation.

These items remain blocked on reconciling the clock/XTAL, SPI pin map, reset/DRDY wiring, frame/CRC configuration, and final KiCad schematic. The portable parser and queue establish a tested foundation without inventing hardware pin assignments or claiming live acquisition.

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

Teensy 4.1 build:

```sh
python -m pip install platformio==6.1.18
pio run --environment teensy41
```

The GitHub Actions workflow runs both jobs for pull requests. PlatformIO documents the `teensy41` board identifier and Arduino framework for the Teensy 4.1: https://docs.platformio.org/en/latest/boards/teensy/teensy41.html


## Auxiliary source-selection contract

No witness module detected requests calibration mode; a detected module requests witness mode. Any source change enters `Transition` and auxiliary samples are rejected until the analog integration layer calls `markSettled()` after a calculated/validated settling interval. Hardware/detection faults enter `Fault` and invalidate the auxiliary stream. The selector does not debounce a GPIO, drive the analog switch, or invent a settling time. The analog switch must be break-before-make and must never connect the calibration driver to the external coil simultaneously. See [design decision 003](../hardware/design-notes/003-auxiliary-channel-and-controls.md).

The seven string channels remain unchanged and the auxiliary sample is never sent to the pitch tracker.
