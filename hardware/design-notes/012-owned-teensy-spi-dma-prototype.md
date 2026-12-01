> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Design note 012 — independently owned Teensy 4.0 SPI/DMA prototype

**Status:** Isolated prototype added; not selected for production acquisition. Host recovery-order tests and the Teensy 4.0 compile are required before review. Physical fault-injection and recovery remain untested.

## 1. Motivation and ownership boundary

The active transport uses `SPI.transfer(tx, rx, count, EventResponderRef)`. That API owns private TX/RX DMAChannel instances and private active-transfer state, so application code cannot safely cancel a transfer after a missing completion event.

`OwnedSpiDmaTransport` prototypes an alternative for the existing SPI0/LPSPI4 pins:
- application-owned `DMAChannel` TX and RX objects;
- direct LPSPI4 TDR/RDR DMA descriptors;
- explicit DMAMUX source ownership (LPSPI4 TX 80, RX 79);
- one RX completion ISR that only records the interrupt;
- main-context completion polling requiring TX complete, RX complete, and LPSPI master-busy clear;
- explicit buffer leases and generation tokens.

The Teensy SPI library is used only for its established SPI0 pin mux, clock root, and `SPISettings` register configuration. The prototype never calls `SPI.transfer()`. It must not run concurrently with the current SPIClass-backed driver; both claim SPI0/LPSPI4.

## 2. Transfer and buffer ownership

The prototype accepts exactly one 30-byte ADS131M08 frame per transfer. Both caller buffers must be 32-byte aligned for the Cortex-M7 cache-line maintenance contract. The transport retains both pointers from `start()` until:
- `takeCompleted(generation)` acknowledges a fully completed transfer; or
- `abortAndReinitialize()` proves the cancellation sequence completed.

A transfer is not complete merely because the RX DMA interrupt fired. The service method also requires both eDMA TCDs to report DONE and LPSPI4's MBF flag to be clear before it deasserts CS and exposes the RX buffer to the caller.

A successful recovery increments a generation counter. Old completion tokens cannot acknowledge a subsequent transfer. Failed recovery leaves the state Faulted and retains both buffer pointers; callers must not recycle those buffers.

## 3. Cancellation and recovery ordering

The hardware backend uses the same templated recovery sequence exercised by host tests:

1. Disable the RX completion IRQ and clear its NVIC pending bit.
2. Disable LPSPI4 DMA requests (DER) and both DMAMUX channel routes.
3. Disable TX and RX DMA requests.
4. Wait for both eDMA TCD ACTIVE bits to clear, with a bounded timeout.
5. Clear both DMA channels' interrupt, DONE, and error state; clear pending NVIC state.
6. Reset LPSPI4 and reapply the established Teensy SPI0 clock/pin/mode configuration.
7. Clear LPSPI FIFOs/status, restore 8-bit frame size, rebuild both DMA descriptors, and restore the RX completion IRQ.

If either DMA channel remains ACTIVE, recovery stops before peripheral reset, descriptor reuse, or buffer release. If peripheral reset fails, recovery stops before descriptor rebuild and buffer release. The prototype does not assume that disabling a DMA request instantly aborts an in-progress minor loop.

## 4. ADS131M08 command-pipeline boundary

The transport prototype only restores the MCU-side SPI/DMA engine. It does not claim that an interrupted ADS131M08 frame leaves the converter command/response pipeline aligned. Before the ADC can stream again, the system must keep ADC RESET asserted and rerun the full checked startup procedure: SPI-ready edge, MODE/CLOCK write and readback, status check, SYNC, four settling-frame discard, then DRDY enable. Wiring this transport into the application startup/recovery controller is a separate increment.

## 5. Validation plan

Host tests verify exact recovery ordering and early exit on:
- failure to mask the completion interrupt;
- DMA channels that do not become inactive;
- peripheral reset failure.

The pinned PlatformIO Teensy 4.0 build checks the target API and register names. It does not prove DMA cancellation semantics on silicon.

Before production integration, a Teensy 4.0 bench test must deliberately exercise:
- abort during TX-only, RX-only, and simultaneous active transfer states;
- DMA request disable while a minor loop is in progress;
- pending and late RX completion IRQs during/after abort;
- DMA error and timeout paths;
- peripheral reset with FIFO contents and MBF asserted;
- repeated abort/reinitialize/start cycles;
- buffer canaries and cache-coherency checks;
- ADC RESET/register-pipeline restart and four-frame settling.

Capture CS/SCK/MOSI/MISO/DRDY and inspect DMA counters and buffer canaries. Until those tests pass, the production driver remains on its existing fail-closed full-MCU-restart path.

## 6. References

- [Teensy SPI async implementation](https://github.com/PaulStoffregen/SPI/blob/master/SPI.cpp) — LPSPI4 configuration, SPISettings, and SPIClass-owned DMA behavior.
- [Teensy DMAChannel API](https://github.com/PaulStoffregen/cores/blob/master/teensy4/DMAChannel.h) — channel allocation, TCD access, request disable, completion/error state, and interrupt control.
- [Teensy DMAChannel implementation](https://github.com/PaulStoffregen/cores/blob/master/teensy4/DMAChannel.cpp) — channel allocation and release.
- [Teensy 4 register definitions](https://github.com/PaulStoffregen/cores/blob/master/teensy4/imxrt.h) — LPSPI4, DMAMUX, eDMA, and NVIC register definitions.

**Evidence boundary:** prototype source and host recovery-sequence tests are software artifacts. No Teensy hardware cancellation or recovery has yet been performed.
