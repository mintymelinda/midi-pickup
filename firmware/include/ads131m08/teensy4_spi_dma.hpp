#pragma once

#include <array>
#include <cstdint>
#include <type_traits>

#include "ads131m08/frame_decoder.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"

namespace midi_pickup::ads131m08::teensy4 {

struct RawAdcFrame {
    std::array<std::uint8_t, kSpiFrameBytes> bytes{};
    std::uint32_t sequence = 0;
    std::uint32_t drdyTimestampUs = 0;
};

static_assert(std::is_trivially_copyable<RawAdcFrame>::value);

enum class AdcStartupResult : std::uint8_t {
    Ready, SpiNotStarted, SpiReadyTimeout, DrdyTimeout, WriteAckMismatch,
    ModeReadbackMismatch, ClockReadbackMismatch, ResetFlagStillSet,
    DrdyCaptureEnableFailed, OutputCrcMismatch
};

enum class SpiDmaStartResult : std::uint8_t {
    Ready,
    AlreadyStarted,
    DmaUnavailable,
    PrewarmTimeout
};

struct SpiDmaCounters {
    std::uint32_t drdyOverruns = 0;
    std::uint32_t dmaStartFailures = 0;
    std::uint32_t invalidatedFrames = 0;
    std::uint32_t completedFrames = 0;
    std::uint32_t queueDrops = 0;
    std::uint32_t decodeErrors = 0;
    std::uint32_t outputCrcErrors = 0;
    std::uint32_t dmaTimeouts = 0;
    std::uint32_t recoveryTrips = 0;
};

SpiDmaStartResult startSpiDma();
AdcStartupResult configureAndStartAdc();
void serviceSpiDma();
bool enableDrdyCapture();
void disableDrdyCapture();
bool tryPopSampleFrame(SampleFrame& frame, std::uint32_t* drdyTimestampUs = nullptr);
SpiDmaCounters getSpiDmaCounters();

constexpr const char* adcStartupResultName(AdcStartupResult result) {
    switch (result) {
        case AdcStartupResult::Ready: return "ready";
        case AdcStartupResult::SpiNotStarted: return "SPI not started";
        case AdcStartupResult::SpiReadyTimeout: return "SPI-ready edge timeout";
        case AdcStartupResult::DrdyTimeout: return "DRDY timeout";
        case AdcStartupResult::WriteAckMismatch: return "WREG acknowledgement mismatch";
        case AdcStartupResult::ModeReadbackMismatch: return "MODE readback mismatch";
        case AdcStartupResult::ClockReadbackMismatch: return "CLOCK readback mismatch";
        case AdcStartupResult::ResetFlagStillSet: return "reset status flag still set";
        case AdcStartupResult::DrdyCaptureEnableFailed: return "DRDY capture enable failed";
        case AdcStartupResult::OutputCrcMismatch: return "output CRC mismatch";
    }
    return "unknown";
}

constexpr const char* spiDmaStartResultName(SpiDmaStartResult result) {
    switch (result) {
        case SpiDmaStartResult::Ready: return "ready";
        case SpiDmaStartResult::AlreadyStarted: return "already started";
        case SpiDmaStartResult::DmaUnavailable: return "DMA unavailable";
        case SpiDmaStartResult::PrewarmTimeout: return "DMA prewarm timeout";
    }
    return "unknown";
}

}  // namespace midi_pickup::ads131m08::teensy4
