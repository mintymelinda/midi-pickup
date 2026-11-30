#include <Arduino.h>
#include <EventResponder.h>
#include <SPI.h>
#include <imxrt.h>

#include <atomic>
#include <cstring>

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

volatile bool drdyPending = false;
volatile std::uint32_t pendingTimestampUs = 0;
std::atomic<bool> transferInProgress{false};
std::atomic<bool> activeFrameInvalid{false};
volatile std::uint32_t activeSequence = 0;
volatile std::uint32_t activeTimestampUs = 0;
std::uint32_t nextSequence = 0;

std::atomic<std::uint32_t> drdyOverruns{0};
std::atomic<std::uint32_t> dmaStartFailures{0};
std::atomic<std::uint32_t> invalidatedFrames{0};
std::atomic<std::uint32_t> completedFrames{0};
std::atomic<std::uint32_t> decodeErrors{0};

SpscRingBuffer<RawAdcFrame, kQueueStorageSlots> frameQueue;

void onPrewarmComplete(EventResponderRef) {
    prewarmComplete = true;
}

void onDmaComplete(EventResponderRef) {
    // The final receive DMA interrupt means the 30-byte transaction is complete.
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    arm_dcache_delete(rxBuffer, sizeof(rxBuffer));

    if (activeFrameInvalid.load(std::memory_order_relaxed)) {
        invalidatedFrames.fetch_add(1, std::memory_order_relaxed);
    } else {
        RawAdcFrame frame{};
        std::memcpy(frame.bytes.data(), rxBuffer, kSpiFrameBytes);
        frame.sequence = activeSequence;
        frame.drdyTimestampUs = activeTimestampUs;
        if (frameQueue.tryPush(frame)) {
            completedFrames.fetch_add(1, std::memory_order_relaxed);
        }
    }
    transferInProgress.store(false, std::memory_order_release);
}

void onDrdy() {
    if (!drdyCaptureEnabled) {
        return;
    }
    if (transferInProgress.load(std::memory_order_relaxed)) {
        // A new conversion arrived before the previous frame was fully read.
        activeFrameInvalid.store(true, std::memory_order_relaxed);
        drdyOverruns.fetch_add(1, std::memory_order_relaxed);
        return;
    }
    if (drdyPending) {
        // The output register now contains the newest frame; replace the pending
        // timestamp and count the older unread conversion as dropped.
        drdyOverruns.fetch_add(1, std::memory_order_relaxed);
    }
    pendingTimestampUs = micros();
    drdyPending = true;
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

bool enableDrdyCapture() {
    if (!started || drdyCaptureEnabled) return false;
    noInterrupts();
    drdyPending = false;
    interrupts();
    drdyCaptureEnabled = true;
    attachInterrupt(digitalPinToInterrupt(kAdcDrdyPin), onDrdy, FALLING);
    return true;
}

void disableDrdyCapture() {
    drdyCaptureEnabled = false;
    detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
    noInterrupts();
    drdyPending = false;
    interrupts();
}

void serviceSpiDma() {
    if (!started) {
        return;
    }

    bool startTransfer = false;
    noInterrupts();
    if (drdyPending && !transferInProgress.load(std::memory_order_relaxed)) {
        drdyPending = false;
        activeTimestampUs = pendingTimestampUs;
        activeSequence = nextSequence++;
        activeFrameInvalid.store(false, std::memory_order_relaxed);
        transferInProgress.store(true, std::memory_order_release);
        digitalWriteFast(kAdcChipSelectPin, LOW);
        startTransfer = true;
    }
    interrupts();

    if (!startTransfer) {
        return;
    }

    // The Teensy 4.x D-cache is not coherent with DMA. Flush TX and invalidate
    // RX before starting the LPSPI4 DMA transaction.
    arm_dcache_flush_delete(txBuffer, sizeof(txBuffer));
    arm_dcache_delete(rxBuffer, sizeof(rxBuffer));
    if (!SPI.transfer(txBuffer, rxBuffer, kSpiFrameBytes, dmaEvent)) {
        digitalWriteFast(kAdcChipSelectPin, HIGH);
        transferInProgress.store(false, std::memory_order_release);
        dmaStartFailures.fetch_add(1, std::memory_order_relaxed);
    }
}

bool tryPopSampleFrame(SampleFrame& frame, std::uint32_t* drdyTimestampUs) {
    RawAdcFrame raw{};
    while (frameQueue.tryPop(raw)) {
        const DecodeResult decoded =
            decodeFrame(raw.bytes.data(), raw.bytes.size(), raw.sequence);
        if (!decoded) {
            decodeErrors.fetch_add(1, std::memory_order_relaxed);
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
        drdyOverruns.load(std::memory_order_relaxed),
        dmaStartFailures.load(std::memory_order_relaxed),
        invalidatedFrames.load(std::memory_order_relaxed),
        completedFrames.load(std::memory_order_relaxed),
        frameQueue.droppedCount(),
        decodeErrors.load(std::memory_order_relaxed),
    };
}

}  // namespace midi_pickup::ads131m08::teensy4
