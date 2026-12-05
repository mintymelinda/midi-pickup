# Firmware and ADS131M08 acquisition

**Stage:** host-tested eight-channel frame decoding, register-command encoding, deterministic ADS131M08 peripheral protocol/timing model, and three-source auxiliary-input state selection; Teensy 4.0 MCLK1, SPI0 mode-1 DMA, and ADS131M08 startup/configuration are implemented and compile-tested. Startup writes and reads back MODE/CLOCK, synchronizes the converter, discards four settling frames, then enables DRDY DMA capture. The ADC is configured for 32 kSPS in firmware, but no physical ADC/Teensy validation has been performed. The 30-byte/10-word frame validates the always-present output CRC word before decoded samples are delivered.

**P0 compatibility warning:** This firmware configures ADS131M08 and decodes eight inputs: seven string samples (channels 0–6) plus a separate auxiliary sample (channel 7). It does **not** implement the Stage 1 ADS9324 candidate's nine independent Hall observations (AIN1–AIN9) plus AIN10 sensor-rail monitor. Its frame layout, sample cadence and sensor profile are not evidence of that Stage 1 interface. Do not repurpose channel 7 as an outer reference or rail monitor. See [P0 firmware and channel-map reconciliation](../docs/physical-characterization-p0-channel-map-reconciliation.md). This is a source-level interface finding only; no physical hardware has been validated. CI does not require physical hardware.

## Source layout

- `include/ads131m08/frame_decoder.hpp`: 30-byte/10-word 24-bit frame contract, seven-string sample array, separate auxiliary sample, and validated raw output CRC word.
- `include/ads131m08/ads131m08_registers.hpp`: MODE/CLOCK register addresses and values, WREG/RREG encoders, MSB-aligned command frames, and response helpers.
- `include/ads131m08/auxiliary_input.hpp` / `src/ads131m08/auxiliary_input.cpp`: host-testable ambient/calibration/witness/transition/fault state machine, including safe selector GPIO levels.
- `include/input/sensor_profile.hpp`: sensor-neutral profile metadata for the native Hall Rev A path and the Nu Multi 7 compatibility investigation. This is descriptive only; it does not switch analog hardware, configure ADC gain, or control sensor power. Nu capsule-family electrical figures are explicitly marked as reference/characterization data, not guaranteed Nu Multi connector limits.
- `include/ads131m08/peripheral_model.hpp` / `src/ads131m08/peripheral_model.cpp`: deterministic host peripheral with WREG/RREG pipeline, CLKIN/DRDY cadence, settling markers, CRC generation, and injected faults.
- `include/ads131m08/acquisition_lifecycle.hpp`: production-used host-testable DMA/DRDY lifecycle with ticketed completion, overrun invalidation, timeout, and latched recovery.
- `include/ads131m08/spsc_ring_buffer.hpp`: bounded single-producer/single-consumer queue with explicit dropped-frame count.
- `src/ads131m08/frame_decoder.cpp`: big-endian word decoding and signed 24-bit extension for all eight ADC channels.
- `src/ads131m08/teensy4_mclk.cpp`: configure PLL4 and SAI1 clock root to generate nominal 8.192 MHz on MCLK1 pin 23, with PLL/SAI conflict checks.
- `src/ads131m08/teensy4_spi_dma.cpp`: configure SPI0 mode 1 at 16 MHz, prewarm DMA in thread context, release RESET only after the DRDY SPI-ready edge, program/read back MODE and CLOCK, pulse SYNC, discard four settling frames, then enable gated DRDY ISR and 30-byte asynchronous DMA transport.
- `include/ads131m08/teensy4_mclk_plan.hpp`: pure compile-time clock plan and exact-frequency assertions.
- `include/ads131m08/teensy4_spi_dma_plan.hpp`: pure SPI/DMA frame, clock, and queue timing plan.
- `src/main.cpp`: initializes AUX_SOURCE_SEL (Teensy 17/J3.10) and active-low AUX_AMBIENT_SEL (Teensy 14/A0/J3.13) high before ADC startup, then starts MCLK1 and SPI0 DMA while RESET is low and calls the checked ADC startup sequence; failed startup reasserts RESET low.
- `tests/test_main.cpp`: host tests for channel order, sign boundaries, malformed lengths, FIFO ordering, wraparound, and overflow.
- `tests/sensor_profile_test.cpp`: verifies seven-string/auxiliary channel mapping, preserves the native Hall 3.3 V profile, and keeps Nu Multi capsule-family values explicitly qualified.
- `tests/peripheral_model_test.cpp`: protocol/timing tests using production command-frame builders and frame decoder.
- `tests/acquisition_lifecycle_test.cpp`: lifecycle tests for pending replacement, active overrun, DMA start rejection, timeout/micros wrap, stale callback suppression, and fail-closed recovery.
- `platformio.ini`: pinned PlatformIO Teensy 4.0 build target.

## Sensor input profile boundary

The ADC frame contract remains sensor-neutral: seven simultaneous string samples (channels 0–6) plus the independent auxiliary sample (channel 7). `input/sensor_profile.hpp` currently adds descriptive metadata for the native Hall Rev A configuration and a Nu Multi 7 investigation profile. It is deliberately not connected to production acquisition or analog switching. The Nu profile records Cycfi Nu v2 Capsule published values (5–18 V, 580–740 mVpp under the vendor's stated moderate-picking characterization, and 10 kΩ output impedance) with an explicit capsule-family-only evidence scope. Do not use these figures as guaranteed limits at a Nu Multi 7 connector. Exact adapter pinout, output reference, power path/current, and connector-level signal range remain to be confirmed before hardware integration.

## Frame contract

The decoder accepts exactly 30 bytes: ten big-endian 24-bit words consisting of one status word, ADC channels 0 through 7, and the always-present output CRC word. It retains the raw status and CRC words, sign-extends channels 0 through 6 into the seven-string payload, and sign-extends channel 7 into a separate `auxiliary` field. The diagnostic sample is not included in the string-channel array. The output CRC is validated before decoded samples are delivered; see [design note 010](../hardware/design-notes/010-output-crc-validation.md).

This is the full 30-byte, ten-word frame contract with input CRC disabled. The output CRC word is always present and is validated using the configured CCITT polynomial before decoding. The decoder is a parser; the Teensy SPI driver supplies NULL/WREG/RREG command frames and handles the command/response pipeline. The parser rejects any other byte count rather than silently accepting a truncated or misaligned frame.

## Buffer contract

The queue has one producer and one consumer. It reserves one storage slot to distinguish full from empty; a storage size of eight therefore holds seven frames. When full, it rejects the newest frame and increments a monotonic dropped-frame counter. It never overwrites unread data or blocks the producer.

The implementation uses C++ atomics with acquire/release ordering. This is a single-producer/single-consumer contract, not a multi-producer queue. Its interrupt/DMA suitability and worst-case timing have not yet been benchmarked on the i.MX RT1062.

## Deterministic peripheral model

The model advances only when tests call `advanceClkinCycles()`. At 8.192 MHz CLKIN and OSR=128, one conversion/DRDY opportunity occurs every 256 cycles (31.25 us). A 30-byte frame is 240 SCLKs; at 16 MHz this is 15 us or 122.88 CLKIN cycles. Tests use a 123-cycle integer ceiling for nominal wire-time checks.

It consumes production `makeWregFrame()`, `makeRregFrame()`, and `makeNullFrame()` frames. WREG acknowledgements and RREG values appear in the following response frame. Deterministic eight-channel samples and generated output CRCs are checked by production `decodeFrame()`.

Fault injection covers missing DRDY, output CRC corruption, nonzero CRC padding, DRDY during an active transfer, and unread conversions replacing the prior output-register frame. The first four conversions after `synchronizeFilters()` are marked as settling.

**Evidence boundary:** this is a deterministic protocol/timing model, not cycle-accurate silicon. It does not guess undocumented register reset defaults (except MODE reset status), emulate switched-capacitor analog behavior, model CS setup/hold or DMA/cache arbitration, or prove Teensy interrupt/runtime scheduling. Production command builders and frame decoding are exercised; the Arduino DMA driver remains compile-tested only. No physical validation is claimed.

## Acquisition lifecycle and recovery

The DRDY/DMA path and its host tests share `AcquisitionLifecycle`; the production Teensy ISR, service loop, and DMA completion callback use the same ticketed state transitions. A pending DRDY may be replaced by a newer conversion (and is counted). A DRDY during an in-flight transfer invalidates that ticket. A DMA start rejection, invalidated completion, or 63 us completion timeout latches `RecoveryRequired`.

Recovery is fail-closed: the driver detaches DRDY, raises chip select, and asserts ADC RESET low. It does not clear the fault or launch another DMA based on an uncertain callback. A late completion is stale and cannot publish a frame. Recovery currently requires a full MCU restart/reinitialization; automatic in-place DMA-channel recovery is intentionally not claimed.

The timeout is two 32 kSPS conversion periods (62.5 us, rounded up to 63 us) and uses unsigned elapsed-time arithmetic so `micros()` rollover is safe. A DRDY overlap invalidates earlier than this timeout. Queue-full behavior remains reject-newest with a monotonic drop count.

## Deliberately not implemented yet

- Physical validation of MCLK1, SPI signal integrity, DRDY-to-DMA latency, queue overruns, and worst-case frame service. The firmware startup sequence is implemented but not yet validated against physical hardware.
- Automatic in-place DMA-channel reinitialization and command-pipeline resynchronization after uncertain DMA outcomes. Runtime faults now latch a fail-closed reset state; recovery requires a full MCU restart. Input CRC remains disabled; physical output-CRC confirmation remains open.
- Measured throughput, interrupt jitter, and worst-case processing time.
- Physical Teensy/ADC validation.

The Teensy 4.0 SPI0/MCLK1/DRDY/RESET pin map is documented in [design note 004](../hardware/design-notes/004-teensy-40-controller.md). MCLK1, SPI0 DMA, and the checked ADS131M08 register/startup sequence are implemented in firmware; see [design notes 007](../hardware/design-notes/007-teensy4-mclk.md), [008](../hardware/design-notes/008-teensy4-spi-dma.md), and [009](../hardware/design-notes/009-ads131m08-register-startup.md). Physical acquisition performance, signal integrity, Output CRC validation is implemented; physical confirmation remains open.

## Build and test

Host tests:

```sh
g++ -std=c++17 -Wall -Wextra -Werror -pedantic \
  -Ifirmware/include \
  firmware/src/ads131m08/frame_decoder.cpp \
  firmware/tests/test_main.cpp \
  -o /tmp/ads131m08-host-tests
/tmp/ads131m08-host-tests

g++ -std=c++17 -Wall -Wextra -Werror -pedantic \
  -Ifirmware/include \
  firmware/src/ads131m08/frame_decoder.cpp \
  firmware/src/ads131m08/peripheral_model.cpp \
  firmware/tests/peripheral_model_test.cpp \
  -o /tmp/ads131m08-peripheral-model-tests
/tmp/ads131m08-peripheral-model-tests

g++ -std=c++17 -Wall -Wextra -Werror -pedantic \
  -Ifirmware/include \
  firmware/tests/acquisition_lifecycle_test.cpp \
  -o /tmp/ads131m08-acquisition-lifecycle-tests
/tmp/ads131m08-acquisition-lifecycle-tests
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

The board-level pin map is implemented in CAD. Firmware configures nominal 8.192 MHz MCLK1 and SPI0 DMA transport, performs the ADS131M08 MODE/CLOCK register write/readback and synchronization sequence, and enables DRDY capture only after four complete conversions meet the OSR-128 sinc³ settling interval. This sequence is compile-tested but not bench-validated; physical signal integrity, timing, and exact header orientation still require review.


## Independently owned LPSPI4 DMA prototype

`OwnedSpiDmaTransport` is an isolated Teensy 4.0 prototype; it is **not wired into the active acquisition driver**. It reserves its own TX and RX `DMAChannel` instances and programs the LPSPI4 TDR/RDR DMA descriptors directly. It uses the Teensy SPI library only for the established pin mux, clock-root, and SPISettings configuration; it does not call `SPI.transfer()` or use SPIClass's private DMA channels.

The prototype requires 32-byte-aligned TX/RX buffers and retains both pointers from `start()` until `takeCompleted()` or a successful `abortAndReinitialize()`. Completion requires both DMA channels to report complete and LPSPI4's master-busy flag to clear. The RX DMA ISR only records completion; main-context `service()` finalizes the transfer.

Abort/recovery uses the same host-tested ordered sequence:
1. Mask and clear the completion interrupt.
2. Disable LPSPI DMA requests and both DMAMUX routes.
3. Disable both DMA channels and wait (bounded, wrap-safe) for both TCD ACTIVE bits to clear.
4. Clear DMA interrupt, completion, and error state.
5. Reset/reinitialize LPSPI4 and its mode/clock configuration.
6. Clear peripheral FIFOs/status, rebuild both TCD descriptors, and restore the RX completion interrupt.

If either DMA channel cannot be proven inactive, or peripheral reset fails, the transport stays Faulted and retains buffer ownership. It will not accept another transfer or permit the caller to recycle those buffers. Successful recovery increments a generation token so stale completion tokens cannot acknowledge a later transfer.

**Integration boundary:** this prototype and the existing SPIClass-backed driver must never own SPI0 concurrently. The active driver remains unchanged until the prototype passes the Teensy compile, host recovery-sequence tests, code review, and later target fault-injection tests. The prototype does not yet recover/resynchronize the ADS131M08 command pipeline; callers must keep ADC RESET asserted and rerun the full checked register/SYNC/four-frame startup sequence before enabling DRDY.

**Evidence boundary:** host tests verify operation ordering and fail-closed branches. The PlatformIO Teensy build verifies API/register compatibility only. DMA cancellation latency, LPSPI reset behavior under active bus faults, callback races, and buffer safety still require target-side tests on a Teensy 4.0. No physical recovery claim is made.


## Owned DMA fault-injection harness

The deterministic scenario model in `tests/owned_dma_fault_injection_model_test.cpp` checks independent TX/RX-active cases, fail-closed behavior when a channel will not quiesce, pending/late IRQ rejection, 10,000 modeled recovery cycles, guard canaries, and the MODE/CLOCK plus four-frame ADC restart contract. It runs in host CI, but it is explicitly **not** a DMA hardware or D-cache test.

The physical test matrix and acceptance procedure are in [design note 013](../hardware/design-notes/013-owned-dma-fault-injection-harness.md). The separate target harness still needs safe test-only controls for independently gating TX/RX DMA requests, stale interrupt injection, and running the ADS131M08 command pipeline through the owned transport. Until those exist and the physical run logs are reviewed, the hardware scenarios remain NOT RUN and the production SPIClass-backed path remains unchanged.


## Teensy DMA fault-test image

A separate `teensy40-dma-fault-test` PlatformIO environment builds `src/dma_fault_injection_main.cpp` with test-only controls enabled and excludes the production `src/main.cpp`. It exercises the owned TX/RX DMAChannel objects independently using real software-triggered SRAM transfers, injects and rejects a pending/late RX NVIC interrupt, runs 10,000 start/complete/abort/reinitialize cycles, and validates DMA payload/cache/canary behavior. It also performs MODE/CLOCK write/readback, SYNC, and four-frame CRC-checked settling through the owned LPSPI4 transport.

Build with `pio run -e teensy40-dma-fault-test` and flash only this image for bench work. CI compiles it but does not run it on physical hardware. The independent channel-abort tests use DMAMUX always-on SRAM transfers rather than independent LPSPI4 request sources; the ADC command sequence exercises LPSPI4 in full duplex. See [design note 013](../hardware/design-notes/013-owned-dma-fault-injection-harness.md) for exact scope and acceptance criteria. The production image and acquisition path remain unchanged.


### LPSPI4 request-level fault injection

The dedicated `teensy40-dma-fault-test` image now tests TX-only and RX-only
LPSPI4 DMA request routing. TX-only uses the hardware TX request with the RX
route disabled and requires observable TCD progress before abort. RX-only uses
CPU-generated TDR clocks while the RX request alone drains RDR, requiring eight
observed RX DMA beats before abort. Both paths use the owned transport recovery
sequence and assert cleared DER/DMAMUX/HRS/ACTIVE state, CS high, released
buffers, Idle state, and one generation increment. These are target test cases,
not claimed bench results; CI compiles the image only. See
[design note 013](../hardware/design-notes/013-owned-dma-fault-injection-harness.md).


## AIN7 source selection

AIN7 has three mutually exclusive differential sources: the averaged outer Hall sensors referenced to VCM_1V65, the internal OPA2320 calibration driver, and the external TRRS witness coil. U4 selects calibration versus witness; U6 selects that existing pair versus ambient. AUX_SOURCE_SEL is high for calibration and low for witness. AUX_AMBIENT_SEL is active-low: low selects ambient, high preserves the U4 path.

R215 and R216 are 10 kΩ pull-ups to +3V3_A, so both selectors default high through MCU reset and select the safe calibration path. The production Teensy startup explicitly drives both GPIOs high before enabling ADC clocks/SPI. The host-tested AuxiliaryInputSelector models Ambient, Calibration, Witness, Transition and Fault, with witness priority and sample rejection until settling. Runtime witness detection, user-facing ambient-mode requests, and measured analog settling/discard timing remain to be integrated/validated before relying on source changes in a physical instrument.


## Experimental FlexIO1 GPIO loopback target

`flexio_loopback_main.cpp` and the `teensy40-flexio-loopback-test` PlatformIO environment form a separate bench-only image. The environment compiles only that source file and does not link `main.cpp` or the ADS131M08 transport. The host-side plan assertions are in `tests/flexio_loopback_plan_test.cpp`; the target image executes a 10,000-capture constant-pattern DMA stress run and reports the last eight-word bank for each pattern. The dedicated workflow runs the host test and compiles this isolated target.

This is not ADS9324 acquisition firmware and no physical test result is implied by a successful build or host test. Follow the [P0 loopback prototype bench procedure](../docs/physical-characterization-p0-flexio-loopback-prototype.md) and attach scope/logic-analyzer traces, serial output and instrument metadata before making a hardware timing or capture claim. The 24-bit/96-SCLK partial-bank path remains deliberately unsupported.
