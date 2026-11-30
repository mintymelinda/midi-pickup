#pragma once

#include <cstdint>

namespace midi_pickup::ads131m08::teensy4 {

enum class MclkStartResult : std::uint8_t {
    Ready,
    Sai1Busy,
    Pll4InUse,
    Pll4NotLocked,
    Pll4LockTimeout
};

MclkStartResult startMclk1();

constexpr const char* mclkStartResultName(MclkStartResult result) {
    switch (result) {
        case MclkStartResult::Ready: return "ready";
        case MclkStartResult::Sai1Busy: return "SAI1 already active";
        case MclkStartResult::Pll4InUse: return "PLL4 active with a different clock plan";
        case MclkStartResult::Pll4NotLocked: return "PLL4 is not locked";
        case MclkStartResult::Pll4LockTimeout: return "PLL4 lock timeout";
    }
    return "unknown";
}

}  // namespace midi_pickup::ads131m08::teensy4
