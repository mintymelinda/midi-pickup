#pragma once

#include <cstdint>

namespace midi_pickup::ads131m08::teensy4 {

constexpr std::uint32_t kClockReferenceHz = 24'000'000;
constexpr std::uint32_t kPllDivSelect = 28;
constexpr std::uint32_t kPllNumerator = 6'720;
constexpr std::uint32_t kPllDenominator = 10'000;
constexpr std::uint32_t kPllPostDivSelect = 2;  // NXP encoding 2 = divide by 1.
constexpr std::uint32_t kSai1Predivider = 4;
constexpr std::uint32_t kSai1Postdivider = 21;
constexpr std::uint32_t kSai1ClockSource = 2;   // PLL4.
constexpr std::uint32_t kMclk1Source = 0;       // SAI1 clock root.
constexpr std::uint32_t kMclkPin = 23;
constexpr std::uint32_t kMclkPinMux = 3;        // GPIO_AD_B1_09 ALT3 = SAI1_MCLK1.
constexpr std::uint32_t kAdcResetPin = 3;
constexpr std::uint32_t kAdcChipSelectPin = 10;
constexpr std::uint32_t kAdcDrdyPin = 2;
constexpr std::uint32_t kPllLockTimeoutMs = 20;

constexpr std::uint64_t kPll4Hz =
    (static_cast<std::uint64_t>(kClockReferenceHz) *
     (static_cast<std::uint64_t>(kPllDivSelect) * kPllDenominator +
      kPllNumerator)) /
    kPllDenominator;
constexpr std::uint32_t kSai1Divider = kSai1Predivider * kSai1Postdivider;
constexpr std::uint64_t kMclkHz = kPll4Hz / kSai1Divider;

static_assert(kPllDivSelect >= 27 && kPllDivSelect <= 54);
static_assert(kPll4Hz == 688'128'000);
static_assert(kPll4Hz % kSai1Divider == 0);
static_assert(kMclkHz == 8'192'000);
static_assert(kMclkPin == 23 && kMclkPinMux == 3);

}  // namespace midi_pickup::ads131m08::teensy4
