#pragma once

#include <cstddef>
#include <cstdint>

namespace midi_pickup::ads131m08::teensy4 {

constexpr std::size_t kSpiFrameBytes = 27;
constexpr std::size_t kDmaBufferBytes = 32;
constexpr std::size_t kDCacheLineBytes = 32;
constexpr std::uint32_t kSpiClockHz = 16'000'000;
constexpr std::uint8_t kSpiMode1Value = 1;  // Arduino SPI_MODE1: CPOL=0, CPHA=1.
constexpr std::uint8_t kTxFillByte = 0x00;
constexpr std::uint32_t kNullCommandWord = 0x000000;
constexpr std::uint32_t kAcquisitionRateSps = 32'000;
constexpr std::size_t kQueueStorageSlots = 8;
constexpr std::size_t kQueueUsableFrames = kQueueStorageSlots - 1;

constexpr double kSamplePeriodUs = 1'000'000.0 / kAcquisitionRateSps;
constexpr double kSpiWireTimeUs =
    static_cast<double>(kSpiFrameBytes * 8) * 1'000'000.0 / kSpiClockHz;
constexpr double kSpiCsAllowanceUs = 0.041;
constexpr double kSpiTransactionUs = kSpiWireTimeUs + kSpiCsAllowanceUs;
constexpr double kQueueStallToleranceUs = kQueueUsableFrames * kSamplePeriodUs;

static_assert(kSpiFrameBytes == 27);
static_assert(kSpiFrameBytes <= kDmaBufferBytes);
static_assert(kDmaBufferBytes % kDCacheLineBytes == 0);
static_assert((kQueueStorageSlots & (kQueueStorageSlots - 1U)) == 0U);
static_assert(kQueueUsableFrames == 7);
static_assert(kSpiMode1Value == 1);
static_assert(kSpiWireTimeUs == 13.5);
static_assert(kSpiTransactionUs == 13.541);
static_assert(kQueueStallToleranceUs == 218.75);

}  // namespace midi_pickup::ads131m08::teensy4
