#pragma once
#include <cstddef>
#include <cstdint>
namespace midi_pickup::flexio_loopback {
constexpr std::uint32_t kFlexIoRootHz = 120'000'000U;
constexpr std::uint32_t kSclkDivider = 10U;
constexpr std::uint32_t kCandidateSclkHz = kFlexIoRootHz / kSclkDivider;
constexpr std::uint8_t kLaneCount = 4U;
constexpr std::uint8_t kShifterCount = 8U;
constexpr std::uint8_t kDirectParallelShifter = 7U;
constexpr std::uint8_t kDmaRequestShifter = 0U;
constexpr std::uint8_t kLaneWidthBits = 4U;
constexpr std::uint8_t kBitsPerShifter = 32U;
constexpr std::uint8_t kSamplesPerShifter = kBitsPerShifter / kLaneWidthBits;
constexpr std::uint16_t kCyclesPerCompleteBank = kShifterCount * kSamplesPerShifter;
constexpr std::size_t kDmaBankBytes = kShifterCount * sizeof(std::uint32_t);
constexpr std::uint16_t kSixteenBitFrameCycles = 64U;
constexpr std::uint16_t kTwentyFourBitFrameCycles = 96U;
constexpr std::uint16_t kSixteenBitTimerCompare = 0x7F04U;
constexpr std::uint16_t kTwentyFourBitTimerCompare = 0xBF04U;
constexpr std::uint32_t repeatedNibblePattern(std::uint8_t laneMask) {
    return static_cast<std::uint32_t>(laneMask & 0x0FU) * 0x11111111UL;
}
constexpr bool isValidLaneMask(std::uint8_t laneMask) {
    return (laneMask & 0xF0U) == 0U;
}
static_assert(kCandidateSclkHz == 12'000'000U);
static_assert(kSamplesPerShifter == 8U);
static_assert(kCyclesPerCompleteBank == 64U);
static_assert(kDmaBankBytes == 32U);
static_assert(repeatedNibblePattern(0x01U) == 0x11111111UL);
static_assert(repeatedNibblePattern(0x02U) == 0x22222222UL);
static_assert(repeatedNibblePattern(0x04U) == 0x44444444UL);
static_assert(repeatedNibblePattern(0x08U) == 0x88888888UL);
static_assert(repeatedNibblePattern(0x0FU) == 0xFFFFFFFFUL);
}  // namespace midi_pickup::flexio_loopback
