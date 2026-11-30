# Owned DMA fault-injection harness and bench procedure

**Status:** deterministic scenario model and bench acceptance procedure. Physical execution is pending on a Teensy 4.0 + ADS131M08. This note is not evidence that DMA abort, cache coherency, or ADC recovery passed on silicon.

## Safety and separation

Exercise only the isolated `OwnedSpiDmaTransport` from PR #46. Never run it concurrently with the SPIClass-backed production driver; both claim SPI0/LPSPI4. Keep production `main.cpp` and acquisition behavior unchanged. Hold ADS131M08 RESET low during transport-only scenarios. Use a separate test firmware image and current-limited bench supply.

The target harness must print run ID, Git SHA, PlatformIO/core versions, DMA channel numbers, buffer addresses, and one result per scenario. Every wait is bounded. Any ambiguous channel state is FAIL; inability to establish a requested precondition is NOT RUN, never PASS.

## Fixture

- Teensy 4.0 + ADS131M08 connected to SPI0 (CS 10, MOSI 11, MISO 12, SCK 13), DRDY 2, RESET/SYNC 3, MCLK1 23.
- Logic analyzer/scope on CS, SCK, MOSI, MISO, DRDY, RESET/SYNC and a test-phase GPIO.
- USB serial capture and SWD/debugger access for controlled pending-IRQ and DMA-request injection.
- Two 32-byte-aligned, DMA-accessible buffers padded to at least 64 bytes, with distinct payloads and guard canaries around the 30-byte frame.

## Required scenarios

### 1. TX and RX independently active

Run separate TX-only and RX-only subcases, not just a normal full-duplex transfer.

- TX-only: prove TX TCD ACTIVE / DMA_HRS request is asserted while RX DMA is held off; capture TCD CSR, DMA_HRS, DMAMUX, and LPSPI status, then abort.
- RX-only: prove RX TCD ACTIVE / request is asserted while TX DMA is held off. Use a controlled receive-clock stimulus; do not fake an ACTIVE bit or count an idle channel as active.
- Pass only when the selected channel was demonstrably active before abort, both channels are inactive afterward, request routes are disabled, pending requests clear, CS is high, and recovery completes.

### 2. Late and pending DMA interrupts

- Set the RX DMA NVIC pending bit immediately before recovery; verify it is cleared before handler reattachment.
- After recovery returns Idle, inject a stale completion for the previous generation. It must not publish a frame, increment valid completion, mutate state, or release a new transfer's buffer lease.
- Record NVIC pending state, DMA interrupt/DONE/error flags, generation, and completion counters before and after.

### 3. Repeated recovery

Run at least 10,000 cycles alternating TX-only, RX-only, and full-duplex states. Abort at several phases: immediately after enable, after one channel completes, with both active, and with an IRQ pending. Check generation monotonicity, TCD addresses/counts, DMAMUX routes, CS high at every recovery boundary, and zero stale completions. Stop at first mismatch.

### 4. Canaries and D-cache

Use 32-byte-aligned buffers padded to 64 bytes or more. Place guard bytes around the 30-byte payload; verify after every transfer and abort. Alternate payload patterns to expose stale cache lines.

Verify TX CPU writes are visible to DMA after clean/flush; RX is not read before invalidate; dirty CPU lines cannot overwrite DMA output; and failed/uncertain abort retains the buffer lease. Record addresses and cache-maintenance operations. Host canaries check bounds only and cannot validate Cortex-M7 D-cache behavior.

### 5. ADS131M08 recovery

After each successful DMA recovery, keep DRDY capture disabled and run the full converter sequence over the owned LPSPI4 transport:

1. Assert RESET low and CS high.
2. Reinitialize LPSPI4; verify mode 1, 16 MHz SCLK, 8-bit frames.
3. Release RESET and wait for the SPI-ready DRDY rising edge.
4. WREG MODE=0x0110 and CLOCK=0xFF82; validate the pipelined acknowledgement.
5. RREG both registers and compare exact readback; verify STATUS reset bit is clear.
6. Pulse SYNC for the configured interval.
7. Discard four complete 32 kSPS conversions; ensure none is published.
8. Validate output CRC on every response and discarded frame. Only then report ADC ready.

Capture RESET/SYNC/DRDY/CS/SCLK. Verify 8.192 MHz MCLK1 and 32 kSPS DRDY independently. Four frames cover the digital sinc3 settling requirement at OSR=128, not analog channel-8 source-switch settling.

## Evidence and acceptance

Each physical run must emit JSON/CSV containing scenario/subcase, precondition and postcondition register snapshots, recovery duration, generation, buffer addresses, canary result, CRC result, MODE/CLOCK readback, discarded-frame count, and `hardware_validated=true`. Until captured from physical hardware this field remains false.

Host model tests validate scenario expectations only. Teensy CI compile validates source/API/register compatibility only. Logic-analyzer captures and serial logs from the physical fixture are mandatory for bench acceptance.

## Implementation gap to close

PR #46's public transport API supports normal start/service/abort but does not yet expose safe test controls to gate TX/RX requests independently, inject a stale completion, or execute the ADS131M08 command pipeline through the owned transport. The target test image and those test-only controls are therefore still required. Do not poke private object fields or report host-model coverage as physical fault injection.
