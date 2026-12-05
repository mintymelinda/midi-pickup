#include "flexio_loopback/plan.hpp"
#include <cassert>
#include <cstdint>
int main() {
    using namespace midi_pickup::flexio_loopback;
    assert(kFlexIoRootHz == 120'000'000U);
    assert(kCandidateSclkHz == 12'000'000U);
    assert(kLaneCount == 4U);
    assert(kShifterCount == 8U);
    assert(kDirectParallelShifter == 7U);
    assert(kDmaRequestShifter == 0U);
    assert(kCyclesPerCompleteBank == 64U);
    assert(kDmaBankBytes == 32U);
    assert(kSixteenBitFrameCycles == 64U);
    assert(kTwentyFourBitFrameCycles == 96U);
    assert(kSixteenBitTimerCompare == 0x7F04U);
    assert(kTwentyFourBitTimerCompare == 0xBF04U);
    assert(isValidLaneMask(0x00U));
    assert(isValidLaneMask(0x0FU));
    assert(!isValidLaneMask(0x10U));
    assert(repeatedNibblePattern(0x01U) == 0x11111111UL);
    assert(repeatedNibblePattern(0x02U) == 0x22222222UL);
    assert(repeatedNibblePattern(0x04U) == 0x44444444UL);
    assert(repeatedNibblePattern(0x08U) == 0x88888888UL);
    assert(repeatedNibblePattern(0x0FU) == 0xFFFFFFFFUL);
    return 0;
}
