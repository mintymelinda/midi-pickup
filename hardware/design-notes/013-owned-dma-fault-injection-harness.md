> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Owned DMA fault-injection harness and bench procedure

**Status:** a separate Teensy 4.0 fault-test image and test-only transport controls are implemented. CI compiles the image. No physical execution is claimed until the image is flashed and the complete serial/logic-analyzer evidence is captured on a Teensy 4.0 + ADS131M08.

## Safety and separation

The bench image is `teensy40-dma-fault-test`; it uses a PlatformIO source filter that excludes production `firmware/src/main.cpp`. It is intentionally not the default environment. It must not run alongside the SPIClass-backed production acquisition driver; both claim SPI0/LPSPI4. Hold ADS131M08 RESET low during DMA-only tests. Use a current-limited supply.

The target harness prints the embedded Git SHA (or `not-embedded` for a manual build), clock/toolchain identifiers, DMA channel IDs, pre/post register snapshots, and a result per scenario. Waits are bounded. Any ambiguous state is FAIL; an unobserved precondition is NOT_RUN, never PASS.

## Fixture

- Teensy 4.0 + ADS131M08 connected to SPI0 (CS 10, MOSI 11, MISO 12, SCK 13), DRDY 2, RESET/SYNC 3, MCLK1 23.
- Logic analyzer/scope on CS, SCK, MOSI, MISO, DRDY, RESET/SYNC and a test-phase GPIO if available.
- USB serial capture; SWD/debugger access is useful for deeper register inspection.
- Two 32-byte-aligned DMA-accessible buffers. The image allocates OCRAM source/destination regions and guarded 32-byte payload regions.

## Implemented target scenarios

### 1. Independent TX/RX owned-channel abort

The image uses the actual TX and RX `DMAChannel` objects owned by `OwnedSpiDmaTransport`. Test-only controls configure a long SRAM-to-SRAM eDMA transfer on one selected channel using DMAMUX always-on software triggering, leaving the other channel disabled. It waits for the selected TCD ACTIVE bit, snapshots both channels and DMA_HRS, then calls the production `abortAndReinitialize()` recovery path.

This isolates the eDMA channel cancellation and buffer-lease behavior from LPSPI wire timing. **It does not yet prove independent LPSPI4 TX-request-only and RX-request-only abort behavior.** If ACTIVE is not observed before the transfer completes, the subcase is NOT_RUN. A successful recovery must leave both channels inactive, no pending hardware requests, CS high, Idle state, and released buffers.

### 2. Pending and late DMA interrupts

The test image masks the RX NVIC delivery, sets the actual RX DMA NVIC pending bit, and verifies `abortAndReinitialize()` clears it before reattaching the handler. It then sets a late pending interrupt while the transport is Idle and verifies the ISR runs but ignores it: generation, state, and buffer ownership remain unchanged. The test-only ignored-interrupt counter proves the handler actually executed.

### 3. Repeated recovery

Runs 10,000 real eDMA memory-transfer start/complete/abort/reinitialize cycles, alternating the owned TX and RX channel objects. Each cycle checks the copied bytes, bounded completion, successful recovery, and exactly one generation increment. This is real target eDMA activity, not the host scenario model. It is not 10,000 LPSPI peripheral transactions.

### 4. Buffer canaries and D-cache

The image transfers 30 bytes through a DMA-aligned payload with surrounding canaries. The test-only path performs the same Teensy Cortex-M7 clean/flush on TX and invalidate on RX as the transport path, rounds cache maintenance to full 32-byte lines, then checks payload equality and all guards after DMA completion and recovery.

This validates the actual M7 cache path on target. The host canary test remains only a bounds regression.

### 5. ADS131M08 reset, register readback, SYNC, and settling

The image performs the ADC startup sequence through `OwnedSpiDmaTransport`, not the production SPIClass transport:

1. Keep CS high and assert RESET.
2. Release RESET and wait for the DRDY SPI-ready rising edge.
3. WREG MODE=0x0110 and CLOCK=0xFF82; check the pipelined acknowledgement.
4. RREG MODE and CLOCK and compare exact readback; verify STATUS reset bit is clear.
5. Pulse the shared RESET/SYNC pin for the configured 1 us interval.
6. Transfer and CRC-check four complete conversions after SYNC, discarding all four without enabling DRDY capture.

Every command/response frame is checked using the production output-CRC validator. A missing SPI-ready edge is NOT_RUN (typically absent/unpowered ADC); any failure after the edge is FAIL. The harness prints the expected 8.192 MHz MCLK1 and 16 MHz SPI clocks; verify actual MCLK1, SCLK, DRDY cadence, CS framing, and RESET/SYNC pulse on the scope/logic analyzer.

## Build and execution

Compile the production image with `pio run -e teensy40`. Compile the isolated bench image with `pio run -e teensy40-dma-fault-test`. Flash only the latter for this test. Capture the complete USB serial output and corresponding analyzer trace. The image does not start the production DRDY acquisition loop.

The summary prints `HARDWARE_VALIDATED,true` only if every scenario ran and passed. Any NOT_RUN or FAIL keeps it false. A manual build without a supplied Git SHA prints `not-embedded`; record the flashed binary's commit separately.

## LPSPI4 request-level fault injection

The separate test image now adds two peripheral-request cases, still behind
`MIDI_PICKUP_ENABLE_DMA_FAULT_TEST_HOOKS`:

- **TX request only:** the TX DMA descriptor is connected to the real
  `DMAMUX_SOURCE_LPSPI4_TX` source, `LPSPI4_DER.TDDE` is enabled, and the RX
  DMAMUX route plus `LPSPI4_DER.RDDE` remain disabled. A long transfer is
  intentionally not drained from RDR, allowing the FIFO/backpressure path to
  hold the transfer in flight. The harness requires TCD CITER progress without
  DONE before recovery.
- **RX request only:** the RX DMA descriptor is connected to the real
  `DMAMUX_SOURCE_LPSPI4_RX` source, `LPSPI4_DER.RDDE` is enabled, and the TX
  DMA route plus `LPSPI4_DER.TDDE` remain disabled. The harness supplies
  individually paced bytes through CPU writes to TDR, waits for each RX DMA
  request to decrement CITER, then aborts with the descriptor still incomplete.

Both cases print pre-abort register/TCD snapshots and require recovery to clear
LPSPI DER, both DMAMUX routes, DMA ACTIVE/HRS state and pending channel activity,
raise CS, release the buffer lease, return Idle, and increment generation once.
The ADC RESET pin remains asserted during these two cases. This is actual
LPSPI4 request-path coverage in the target image, not a host simulation; CI
still only compiles it and cannot establish that the silicon test passes.

The earlier software-triggered SRAM cases remain useful independent eDMA
channel-cancellation coverage. The new peripheral cases do not replace physical
bench acceptance: flash the exact test image, capture serial output and
CS/SCK/MOSI/MISO/DRDY/RESET/SYNC traces, and confirm the observed clock and
request behavior on the actual fixture. No physical test has run yet.
