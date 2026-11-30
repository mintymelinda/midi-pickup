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
};

SpiDmaStartResult startSpiDma();
void serviceSpiDma();
bool enableDrdyCapture();
void disableDrdyCapture();
bool tryPopSampleFrame(SampleFrame& frame, std::uint32_t* drdyTimestampUs = nullptr);
SpiDmaCounters getSpiDmaCounters();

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
