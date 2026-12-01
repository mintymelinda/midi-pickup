> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Teensy SPI DMA recovery API audit

**Status:** API audit complete; automatic in-place recovery is not supported by the current public SPI async interface.

## Scope and pinned build context

The firmware build uses `platformio/teensy@6.0.0`. That platform manifest selects `framework-arduinoteensy ~1.162.0` for the Arduino framework. The application uses the Teensy `SPI.transfer(tx, rx, count, EventResponderRef)` asynchronous API for the 30-byte ADS131M08 frame.

This note records the API boundary relevant to fault recovery. It is not a claim that a physical DMA fault has been reproduced.

## Findings

The public asynchronous SPI interface exposes:
- asynchronous `transfer(..., EventResponderRef)`, returning false if a transfer cannot be started;
- the normal synchronous transfer overload;
- `begin()`, `end()`, and transaction setup/teardown.

The Teensy SPI implementation owns its TX/RX `DMAChannel` objects, the DMA state enum, the active-transfer bookkeeping, and the EventResponder pointer as private implementation details. The public interface does not expose a cancel/abort operation, a way to query both DMA channels' quiescence, or a supported way to reset the SPI object's internal DMA state after a missing completion.

The asynchronous implementation marks the SPI object active when it launches DMA. A subsequent async transfer while that state remains active is rejected. On its normal RX completion path, the library clears DMA completion/interrupt state, disables SPI DMA requests, clears the LPSPI FIFOs/status, marks the object completed, and triggers the supplied EventResponder. That normal completion sequence is not an abort contract.

Calling `SPI.end()`, raising CS, or asserting the ADC RESET pin does not establish that both DMA channels have stopped, that no pending DMA interrupt can run, or that the SPI object's private state and callback pointer have been returned to an idle state. Therefore none of those operations alone makes it safe to reuse the buffers or start another transfer after an uncertain completion.

## Decision

Keep the current fail-closed behavior:
1. Disable DRDY capture.
2. Raise ADC CS.
3. Assert ADC RESET low.
4. Reject all further acquisition attempts until the MCU is restarted and the SPI/DMA subsystem is initialized from a clean boot.

Do not attempt to clear private SPI fields, directly manipulate library-owned DMA channels, call `SPI.end()` as a substitute for cancellation, or reuse the DMA buffers after a timeout. A late EventResponder callback must remain harmless and must never publish a frame.

## Requirements before automatic recovery can be reconsidered

An owned transport implementation or an upstream-supported cancellation API must demonstrate all of the following:
- independently owned TX and RX DMA channels with documented disable/abort semantics;
- a bounded sequence that disables peripheral DMA requests, prevents new hardware requests, stops both channels, clears pending channel interrupts and completion state, and verifies channel inactivity;
- a documented LPSPI reset/FIFO/status recovery sequence with CS held inactive;
- callback-generation invalidation so an already-pending interrupt cannot act on a new transfer;
- safe buffer reuse only after both channels and the peripheral are proven quiescent;
- a complete ADS131M08 reset, MODE/CLOCK write/readback, SYNC, and four-frame settling sequence before DRDY is re-enabled;
- host fault-injection tests plus target-specific tests for timeout, partial TX/RX completion, late interrupt, and repeated recovery.

Until those conditions are met, a full MCU restart remains the only supported recovery path.

## References

- [PlatformIO Teensy platform 6.0.0 manifest](https://github.com/platformio/platform-teensy/blob/v6.0.0/platform.json) — selects Arduino Teensy framework package `~1.162.0`.
- [Teensy SPI library public header](https://github.com/PaulStoffregen/SPI/blob/master/SPI.h) — async transfer API and private DMA state/channel ownership.
- [Teensy SPI library implementation](https://github.com/PaulStoffregen/SPI/blob/master/SPI.cpp) — async start guard and normal RX-completion cleanup/event path.

**Evidence boundary:** source inspection and compile-tested integration only. No physical DMA abort, reset, callback timing, or post-fault recovery behavior has been measured on a Teensy 4.0.
