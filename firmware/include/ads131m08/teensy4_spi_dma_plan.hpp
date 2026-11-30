#pragma once

#include <cstddef>
#include <cstdint>

namespace midi_pickup::ads131m08::teensy4 {

constexpr std::size_t kSpiFrameBytes = 30;
constexpr std::size_t kDmaBufferBytes = 32;
constexpr std::size_t kDCacheLineBytes = 32;
constexpr std::uint32_t kSpiClockHz = 16'000'000;
constexpr std::uint8_t kSpiModeNumber = 1;  // CPOL=0, CPHA=1.
constexpr std::uint8_t kTxFillByte = 0x00;
constexpr std::uint32_t kNullCommandWord = 0x000000;
constexpr std::uint32_t kAcquisitionRateSps = 32'000;
// Rev A AIN7 source controls: U4 CAL/WITNESS, U6 ambient bypass (active-low).
constexpr std::uint8_t kAuxSourceSelectPin = 17;
constexpr std::uint8_t kAuxAmbientSelectPin = 14;
constexpr std::uint32_t kAdcClkinHz = 8'192'000;
// TI ADS131M08 datasheet SBAS950B Table 8-3, OSR=128 sinc3 path.
constexpr std::uint32_t kSinc3SettlingClkinCycles = 856;
constexpr std::uint32_t kClkinCyclesPerDataFrame = kAdcClkinHz / kAcquisitionRateSps;
constexpr std::uint32_t kStartupDiscardFrames =
    (kSinc3SettlingClkinCycles + kClkinCyclesPerDataFrame - 1U) /
    kClkinCyclesPerDataFrame;
constexpr std::size_t kQueueStorageSlots = 8;
constexpr std::size_t kQueueUsableFrames = kQueueStorageSlots - 1;

constexpr double kSamplePeriodUs = 1'000'000.0 / kAcquisitionRateSps;
constexpr double kSpiWireTimeUs =
    static_cast<double>(kSpiFrameBytes * 8) * 1'000'000.0 / kSpiClockHz;
constexpr double kSpiCsAllowanceUs = 0.041;
constexpr double kSpiTransactionUs = kSpiWireTimeUs + kSpiCsAllowanceUs;
constexpr double kQueueStallToleranceUs = kQueueUsableFrames * kSamplePeriodUs;
// Two conversion periods bound a missing DMA callback; DRDY overlap invalidates sooner.
constexpr std::uint32_t kDmaCompletionTimeoutUs =
    static_cast<std::uint32_t>((2'000'000ULL + kAcquisitionRateSps - 1U) / kAcquisitionRateSps);

static_assert(kSpiFrameBytes == 30);
static_assert(kSpiFrameBytes <= kDmaBufferBytes);
static_assert(kDmaBufferBytes % kDCacheLineBytes == 0);
static_assert((kQueueStorageSlots & (kQueueStorageSlots - 1U)) == 0U);
static_assert(kQueueUsableFrames == 7);
static_assert(kAdcClkinHz % kAcquisitionRateSps == 0U);
static_assert(kClkinCyclesPerDataFrame == 256U);
static_assert(kStartupDiscardFrames == 4U);
static_assert(kSpiModeNumber == 1);
static_assert(kAuxSourceSelectPin == 17);
static_assert(kAuxAmbientSelectPin == 14);
static_assert(kSpiWireTimeUs == 15.0);
static_assert(kSpiTransactionUs == 15.041);
static_assert(kQueueStallToleranceUs == 218.75);
static_assert(kDmaCompletionTimeoutUs == 63U);

}  // namespace midi_pickup::ads131m08::teensy4
