#include <Arduino.h>
#include <imxrt.h>

#include "ads131m08/teensy4_mclk.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"

#if !defined(__IMXRT1062__)
#error "The ADS131M08 MCLK1 implementation requires the Teensy 4.x i.MX RT1062."
#endif

namespace midi_pickup::ads131m08::teensy4 {

MclkStartResult startMclk1() {
    // Do not retune a SAI instance that another subsystem is already using.
    if ((I2S1_TCSR & I2S_TCSR_TE) != 0 || (I2S1_RCSR & I2S_RCSR_RE) != 0) {
        return MclkStartResult::Sai1Busy;
    }

    const std::uint32_t pll = CCM_ANALOG_PLL_AUDIO;
    if ((pll & CCM_ANALOG_PLL_AUDIO_ENABLE) != 0) {
        const bool matching_plan =
            (pll & CCM_ANALOG_PLL_AUDIO_DIV_SELECT(0x3f)) ==
                CCM_ANALOG_PLL_AUDIO_DIV_SELECT(kPllDivSelect) &&
            (pll & CCM_ANALOG_PLL_AUDIO_POST_DIV_SELECT(0x03)) ==
                CCM_ANALOG_PLL_AUDIO_POST_DIV_SELECT(kPllPostDivSelect) &&
            (CCM_ANALOG_PLL_AUDIO_NUM & CCM_ANALOG_PLL_AUDIO_NUM_MASK) ==
                kPllNumerator &&
            (CCM_ANALOG_PLL_AUDIO_DENOM & CCM_ANALOG_PLL_AUDIO_DENOM_MASK) ==
                kPllDenominator &&
            (CCM_ANALOG_MISC2 &
             (CCM_ANALOG_MISC2_AUDIO_DIV_MSB | CCM_ANALOG_MISC2_AUDIO_DIV_LSB)) == 0 &&
            (pll & (CCM_ANALOG_PLL_AUDIO_BYPASS | CCM_ANALOG_PLL_AUDIO_POWERDOWN)) == 0;
        if (!matching_plan) {
            return MclkStartResult::Pll4InUse;
        }
        if ((pll & CCM_ANALOG_PLL_AUDIO_LOCK) == 0) {
            return MclkStartResult::Pll4NotLocked;
        }
    } else {
        // Same PLL4 programming sequence used by PJRC's Teensy Audio core,
        // with a fractional multiplier chosen for exactly 688.128 MHz.
        CCM_ANALOG_PLL_AUDIO =
            CCM_ANALOG_PLL_AUDIO_BYPASS |
            CCM_ANALOG_PLL_AUDIO_ENABLE |
            CCM_ANALOG_PLL_AUDIO_POST_DIV_SELECT(kPllPostDivSelect) |
            CCM_ANALOG_PLL_AUDIO_DIV_SELECT(kPllDivSelect);
        CCM_ANALOG_PLL_AUDIO_NUM = kPllNumerator & CCM_ANALOG_PLL_AUDIO_NUM_MASK;
        CCM_ANALOG_PLL_AUDIO_DENOM = kPllDenominator & CCM_ANALOG_PLL_AUDIO_DENOM_MASK;
        CCM_ANALOG_PLL_AUDIO &= ~CCM_ANALOG_PLL_AUDIO_POWERDOWN;

        const std::uint32_t started_ms = millis();
        while ((CCM_ANALOG_PLL_AUDIO & CCM_ANALOG_PLL_AUDIO_LOCK) == 0) {
            if (static_cast<std::uint32_t>(millis() - started_ms) >= kPllLockTimeoutMs) {
                return MclkStartResult::Pll4LockTimeout;
            }
        }

        // PLL_AUDIO post-divider encoding 2 and AUDIO_DIV=00 both mean /1.
        CCM_ANALOG_MISC2 &=
            ~(CCM_ANALOG_MISC2_AUDIO_DIV_MSB | CCM_ANALOG_MISC2_AUDIO_DIV_LSB);
        CCM_ANALOG_PLL_AUDIO &= ~CCM_ANALOG_PLL_AUDIO_BYPASS;
    }

    CCM_CCGR5 |= CCM_CCGR5_SAI1(CCM_CCGR_ON);
    CCM_CSCMR1 =
        (CCM_CSCMR1 & ~CCM_CSCMR1_SAI1_CLK_SEL_MASK) |
        CCM_CSCMR1_SAI1_CLK_SEL(kSai1ClockSource);
    CCM_CS1CDR =
        (CCM_CS1CDR &
         ~(CCM_CS1CDR_SAI1_CLK_PRED_MASK | CCM_CS1CDR_SAI1_CLK_PODF_MASK)) |
        CCM_CS1CDR_SAI1_CLK_PRED(kSai1Predivider - 1) |
        CCM_CS1CDR_SAI1_CLK_PODF(kSai1Postdivider - 1);

    // MCLK1 source 0 is sai1_clk_root; direction=1 drives the clock outward.
    IOMUXC_GPR_GPR1 =
        (IOMUXC_GPR_GPR1 & ~IOMUXC_GPR_GPR1_SAI1_MCLK1_SEL_MASK) |
        IOMUXC_GPR_GPR1_SAI1_MCLK_DIR |
        IOMUXC_GPR_GPR1_SAI1_MCLK1_SEL(kMclk1Source);
    CORE_PIN23_CONFIG = kMclkPinMux;

    // No SAI transmit/receive path is started. MCLK1 is the only active SAI pin.
    return MclkStartResult::Ready;
}

}  // namespace midi_pickup::ads131m08::teensy4
