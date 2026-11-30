#include <Arduino.h>
#include <EventResponder.h>
#include <SPI.h>
#include <imxrt.h>

#include <atomic>
#include <cstring>

#include "ads131m08/acquisition_lifecycle.hpp"
#include "ads131m08/ads131m08_registers.hpp"
#include "ads131m08/spsc_ring_buffer.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"
#include "ads131m08/teensy4_spi_dma.hpp"

#if !defined(__IMXRT1062__)
#error "The ADS131M08 SPI DMA implementation requires the Teensy 4.x i.MX RT1062."
#endif

namespace midi_pickup::ads131m08::teensy4 {
namespace {

static_assert(std::atomic<bool>::is_always_lock_free);
static_assert(std::atomic<std::uint32_t>::is_always_lock_free);

// DMA buffers live in DMA-accessible OCRAM and occupy whole cache lines.
DMAMEM std::uint8_t txBuffer[kDmaBufferBytes] __attribute__((aligned(32))) = {};
DMAMEM std::uint8_t rxBuffer[kDmaBufferBytes] __attribute__((aligned(32))) = {};

EventResponder dmaEvent;
EventResponder prewarmEvent;
volatile bool prewarmComplete = false;
bool started = false;
volatile bool drdyCaptureEnabled = false;
volatile bool spiReadyRisingEdge = false;

AcquisitionLifecycle acquisition;
AcquisitionTicket activeTicket{};
std::atomic<bool> recoveryPending{false};
bool recoveryApplied = false;
std::atomic<std::uint32_t> dmaStartFailures{0};
std::atomic<std::uint32_t> dmaTimeouts{0};
std::atomic<std::uint32_t> recoveryTrips{0};
std::atomic<std::uint32_t> invalidatedFrames{0};
std::atomic<std::uint32_t> completedFrames{0};
std::atomic<std::uint32_t> decodeErrors{0};
std::atomic<std::uint32_t> outputCrcErrors{0};

SpscRingBuffer<RawAdcFrame, kQueueStorageSlots> frameQueue;

std::uint32_t saveAndDisableInterrupts() {
    std::uint32_t state = 0;
    asm volatile("mrs %0, primask\\n\\tcpsid i" : "=r"(state) : : "memory");
    return state;
}

void restoreInterrupts(std::uint32_t state) {
    if ((state & 1U) == 0U) asm volatile("cpsie i" : : : "memory");
}

void onSpiReadyRise() {
    spiReadyRisingEdge = true;
}

void onPrewarmComplete(EventResponderRef) {
    prewarmComplete = true;
}

void onDmaComplete(EventResponderRef) {
    // A completion after timeout/start failure is stale and must never publish.
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    arm_dcache_delete(rxBuffer, sizeof(rxBuffer));
    const std::uint32_t interruptState = saveAndDisableInterrupts();
    const TransferCompletion completion = acquisition.complete(activeTicket);
    restoreInterrupts(interruptState);

    if (completion == TransferCompletion::Invalidated) {
        invalidatedFrames.fetch_add(1, std::memory_order_relaxed);
        recoveryPending.store(true, std::memory_order_release);
        return;
    }
    if (completion != TransferCompletion::Accepted) return;

    RawAdcFrame frame{};
    std::memcpy(frame.bytes.data(), rxBuffer, kSpiFrameBytes);
    frame.sequence = activeTicket.sequence;
    frame.drdyTimestampUs = activeTicket.drdyTimestampUs;
    if (frameQueue.tryPush(frame)) completedFrames.fetch_add(1, std::memory_order_relaxed);
}

void onDrdy() {
    if (!drdyCaptureEnabled) return;
    acquisition.onDrdy(micros());
}

}  // namespace

SpiDmaStartResult startSpiDma() {
    if (started) {
        return SpiDmaStartResult::AlreadyStarted;
    }

    // SPI0 is dedicated to this ADC. The transaction stays open for the
    // acquisition lifetime; no other SPI client may share this bus.
    pinMode(kAdcChipSelectPin, OUTPUT);
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    pinMode(kAdcDrdyPin, INPUT);
    SPI.begin();
    SPI.beginTransaction(SPISettings(kSpiClockHz, MSBFIRST, SPI_MODE1));

    // The Teensy SPI async API allocates its DMA channels on first use and
    // calls yield(), so initialize it here in thread context, never in DRDY ISR.
    prewarmComplete = false;
    prewarmEvent.attachImmediate(onPrewarmComplete);
    arm_dcache_flush_delete(txBuffer, sizeof(txBuffer));
    arm_dcache_delete(rxBuffer, sizeof(rxBuffer));
    if (!SPI.transfer(txBuffer, rxBuffer, 2, prewarmEvent)) {
        SPI.endTransaction();
        SPI.end();
        return SpiDmaStartResult::DmaUnavailable;
    }

    const std::uint32_t startedMs = millis();
    while (!prewarmComplete) {
        if (static_cast<std::uint32_t>(millis() - startedMs) >= 20U) {
            // Leave the ADC reset and do not attempt another transaction.
            return SpiDmaStartResult::PrewarmTimeout;
        }
        yield();
    }
    arm_dcache_delete(rxBuffer, sizeof(rxBuffer));

    dmaEvent.attachImmediate(onDmaComplete);
    started = true;
    // DRDY is attached only after the ADC register/startup sequence is complete.
    return SpiDmaStartResult::Ready;
}


namespace {

using WireFrame = std::array<std::uint8_t, kSpiFrameBytes>;

bool waitForDrdyLevel(bool high, std::uint32_t timeoutUs) {
    const std::uint32_t startedUs = micros();
    while ((digitalReadFast(kAdcDrdyPin) == HIGH) != high) {
        if (static_cast<std::uint32_t>(micros() - startedUs) >= timeoutUs) return false;
        yield();
    }
    return true;
}

bool releaseResetAndWaitForSpiReady() {
    digitalWriteFast(kAdcResetPin, LOW);
    delayMicroseconds(300);
    spiReadyRisingEdge = false;
    attachInterrupt(digitalPinToInterrupt(kAdcDrdyPin), onSpiReadyRise, RISING);
    digitalWriteFast(kAdcResetPin, HIGH);

    const std::uint32_t startedUs = micros();
    while (!spiReadyRisingEdge) {
        if (static_cast<std::uint32_t>(micros() - startedUs) >= 10'000U) {
            detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
            return false;
        }
        yield();
    }
    detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
    return true;
}

AdcStartupResult transferCommandFrame(const WireFrame& tx, WireFrame& rx, std::uint32_t timeoutUs) {
    if (!waitForDrdyLevel(false, timeoutUs)) return AdcStartupResult::DrdyTimeout;
    digitalWriteFast(kAdcChipSelectPin, LOW);
    SPI.transfer(tx.data(), rx.data(), kSpiFrameBytes);
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    if (!waitForDrdyLevel(true, 100U)) return AdcStartupResult::DrdyTimeout;
    if (validateOutputCrc(rx.data(), rx.size()) != OutputCrcError::None) {
        return AdcStartupResult::OutputCrcMismatch;
    }
    return AdcStartupResult::Ready;
}

}  // namespace

AdcStartupResult configureAndStartAdc() {
    if (!started) return AdcStartupResult::SpiNotStarted;

    const auto fail = [](AdcStartupResult result) {
        disableDrdyCapture();
        digitalWriteFast(kAdcChipSelectPin, HIGH);
        digitalWriteFast(kAdcResetPin, LOW);
        return result;
    };

    disableDrdyCapture();
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    if (!releaseResetAndWaitForSpiReady()) {
        return fail(AdcStartupResult::SpiReadyTimeout);
    }

    WireFrame rx{};
    const auto nullFrame = makeNullFrame();
    const auto transfer = [&](const WireFrame& tx, std::uint32_t timeoutUs) {
        const AdcStartupResult result = transferCommandFrame(tx, rx, timeoutUs);
        return result == AdcStartupResult::Ready ? result : fail(result);
    };
    constexpr std::array<std::uint16_t, 2> modeAndClock{{
        kModeRegisterValue, kClockRegisterValue,
    }};
    const auto writeModeAndClock = makeWregFrame(kModeRegisterAddress, modeAndClock);

    // WREG response is pipelined: the following NULL frame returns its ACK.
    AdcStartupResult transferResult = transfer(writeModeAndClock, 2'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    transferResult = transfer(nullFrame, 1'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    if (readResponseWord16(rx) != kExpectedModeClockWriteAck) {
        return fail(AdcStartupResult::WriteAckMismatch);
    }

    // A single-register RREG response replaces the response/status word next frame.
    transferResult = transfer(makeRregFrame(kModeRegisterAddress), 1'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    transferResult = transfer(nullFrame, 1'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    if (readResponseWord16(rx) != kModeRegisterValue) {
        return fail(AdcStartupResult::ModeReadbackMismatch);
    }

    transferResult = transfer(makeRregFrame(kClockRegisterAddress), 1'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    transferResult = transfer(nullFrame, 1'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    if (readResponseWord16(rx) != kClockRegisterValue) {
        return fail(AdcStartupResult::ClockReadbackMismatch);
    }

    transferResult = transfer(nullFrame, 1'000U);
    if (transferResult != AdcStartupResult::Ready) return transferResult;
    if ((readResponseWord16(rx) & kModeResetMask) != 0U) {
        return fail(AdcStartupResult::ResetFlagStillSet);
    }

    // 1 us is 1..2047 CLKIN periods: sync filters and clear the two-sample FIFO.
    digitalWriteFast(kAdcResetPin, LOW);
    delayMicroseconds(1);
    digitalWriteFast(kAdcResetPin, HIGH);

    // Discard four conversions after filter synchronization.
    for (std::uint32_t i = 0; i < kStartupDiscardFrames; ++i) {
        transferResult = transfer(nullFrame, 1'000U);
        if (transferResult != AdcStartupResult::Ready) return transferResult;
    }

    if (!enableDrdyCapture()) return fail(AdcStartupResult::DrdyCaptureEnableFailed);
    return AdcStartupResult::Ready;
}

bool enableDrdyCapture() {
    if (!started || drdyCaptureEnabled || !acquisition.arm()) return false;
    drdyCaptureEnabled = true;
    attachInterrupt(digitalPinToInterrupt(kAdcDrdyPin), onDrdy, FALLING);
    return true;
}

void disableDrdyCapture() {
    drdyCaptureEnabled = false;
    detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
    const std::uint32_t interruptState = saveAndDisableInterrupts();
    acquisition.disable();
    restoreInterrupts(interruptState);
}

namespace {
void latchHardwareRecovery() {
    if (!acquisition.recoveryRequired() || recoveryApplied) return;
    recoveryApplied = true;
    drdyCaptureEnabled = false;
    detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    digitalWriteFast(kAdcResetPin, LOW);
    acquisition.latchRecovery();
    recoveryPending.store(false, std::memory_order_release);
    recoveryTrips.fetch_add(1, std::memory_order_relaxed);
}
}

void serviceSpiDma() {
    if (!started) return;

    const std::uint32_t timeoutInterruptState = saveAndDisableInterrupts();
    const bool timedOut = acquisition.expire(micros(), kDmaCompletionTimeoutUs);
    restoreInterrupts(timeoutInterruptState);
    if (timedOut) {
        dmaTimeouts.fetch_add(1, std::memory_order_relaxed);
        recoveryPending.store(true, std::memory_order_release);
    }
    if (recoveryPending.load(std::memory_order_acquire) || acquisition.recoveryRequired()) {
        latchHardwareRecovery();
        return;
    }

    bool startTransfer = false;
    const std::uint32_t interruptState = saveAndDisableInterrupts();
    startTransfer = acquisition.claim(micros(), activeTicket);
    if (startTransfer) digitalWriteFast(kAdcChipSelectPin, LOW);
    restoreInterrupts(interruptState);
    if (!startTransfer) return;

    // The Teensy 4.x D-cache is not coherent with DMA. Flush TX and invalidate
    // RX before starting the LPSPI4 DMA transaction.
    arm_dcache_flush_delete(txBuffer, sizeof(txBuffer));
    arm_dcache_delete(rxBuffer, sizeof(rxBuffer));
    if (!SPI.transfer(txBuffer, rxBuffer, kSpiFrameBytes, dmaEvent)) {
        // Exclude a late completion callback until the uncertain start is latched.
        const std::uint32_t startFailureInterruptState = saveAndDisableInterrupts();
        acquisition.dmaStartFailed(activeTicket);
        restoreInterrupts(startFailureInterruptState);
        digitalWriteFast(kAdcChipSelectPin, HIGH);
        dmaStartFailures.fetch_add(1, std::memory_order_relaxed);
        recoveryPending.store(true, std::memory_order_release);
        latchHardwareRecovery();
    }
}

bool tryPopSampleFrame(SampleFrame& frame, std::uint32_t* drdyTimestampUs) {
    RawAdcFrame raw{};
    while (frameQueue.tryPop(raw)) {
        const DecodeResult decoded =
            decodeFrame(raw.bytes.data(), raw.bytes.size(), raw.sequence);
        if (!decoded) {
            decodeErrors.fetch_add(1, std::memory_order_relaxed);
            if (decoded.error == DecodeError::OutputCrcMismatch ||
                decoded.error == DecodeError::OutputCrcPadding) {
                outputCrcErrors.fetch_add(1, std::memory_order_relaxed);
            }
            continue;
        }
        frame = decoded.frame;
        if (drdyTimestampUs != nullptr) {
            *drdyTimestampUs = raw.drdyTimestampUs;
        }
        return true;
    }
    return false;
}

SpiDmaCounters getSpiDmaCounters() {
    return {
        acquisition.counters().drdyOverruns,
        dmaStartFailures.load(std::memory_order_relaxed),
        invalidatedFrames.load(std::memory_order_relaxed),
        completedFrames.load(std::memory_order_relaxed),
        frameQueue.droppedCount(),
        decodeErrors.load(std::memory_order_relaxed),
        outputCrcErrors.load(std::memory_order_relaxed),
        dmaTimeouts.load(std::memory_order_relaxed),
        recoveryTrips.load(std::memory_order_relaxed),
    };
}

}  // namespace midi_pickup::ads131m08::teensy4
