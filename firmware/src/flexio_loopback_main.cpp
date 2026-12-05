#include <Arduino.h>
#include <DMAChannel.h>
#include <imxrt.h>
#include <cstdint>
#include "flexio_loopback/plan.hpp"
namespace {
using namespace midi_pickup::flexio_loopback;
constexpr std::uint8_t kDataOutputPins[kLaneCount] = {8, 9, 10, 11};
constexpr std::uint8_t kDataInputPins[kLaneCount] = {2, 3, 4, 33};
constexpr std::uint8_t kFrameTriggerOutputPin = 7;
constexpr std::uint8_t kFrameTriggerInputPin = 6;
constexpr std::uint8_t kSclkOutputPin = 5;
constexpr std::uint8_t kFlexIoClockSelectPll3Usb = 3;
constexpr std::uint8_t kFlexIoClockPreDivider = 3;
constexpr std::uint8_t kFlexIoClockPostDivider = 0;
DMAMEM std::uint32_t receiveWords[kShifterCount] __attribute__((aligned(32))) = {};
DMAChannel captureDma;
volatile bool captureComplete = false;
volatile bool captureError = false;
void onDmaComplete() {
    captureDma.clearInterrupt();
    captureDma.clearComplete();
    captureComplete = true;
}
void configureFlexIoClock() {
    CCM_CCGR5 &= ~CCM_CCGR5_FLEXIO1(CCM_CCGR_ON);
    CCM_CDCDR = (CCM_CDCDR &
        ~(CCM_CDCDR_FLEXIO1_CLK_SEL(3) |
          CCM_CDCDR_FLEXIO1_CLK_PRED(7) |
          CCM_CDCDR_FLEXIO1_CLK_PODF(7))) |
        CCM_CDCDR_FLEXIO1_CLK_SEL(kFlexIoClockSelectPll3Usb) |
        CCM_CDCDR_FLEXIO1_CLK_PRED(kFlexIoClockPreDivider) |
        CCM_CDCDR_FLEXIO1_CLK_PODF(kFlexIoClockPostDivider);
    CCM_CCGR5 |= CCM_CCGR5_FLEXIO1(CCM_CCGR_ON);
}
void configureFlexIoPins() {
    for (std::uint8_t i = 0; i < kLaneCount; ++i) {
        pinMode(kDataOutputPins[i], OUTPUT);
        digitalWriteFast(kDataOutputPins[i], LOW);
    }
    pinMode(kFrameTriggerOutputPin, OUTPUT);
    digitalWriteFast(kFrameTriggerOutputPin, LOW);
    for (std::uint8_t i = 0; i < kLaneCount; ++i) {
        pinMode(kDataInputPins[i], INPUT_PULLDOWN);
        *portConfigRegister(kDataInputPins[i]) = 0x14U;
    }
    pinMode(kFrameTriggerInputPin, INPUT_PULLDOWN);
    *portConfigRegister(kFrameTriggerInputPin) = 0x14U;
    pinMode(kSclkOutputPin, OUTPUT);
    *portConfigRegister(kSclkOutputPin) = 0x14U;
}
void configureDma() {
    captureDma.disable();
    captureDma.attachInterrupt(onDmaComplete);
    captureDma.TCD->SADDR = reinterpret_cast<std::uint32_t>(&IMXRT_FLEXIO1_S.SHIFTBUF[0]);
    captureDma.TCD->SOFF = sizeof(std::uint32_t);
    captureDma.TCD->DADDR = reinterpret_cast<std::uint32_t>(receiveWords);
    captureDma.TCD->DOFF = sizeof(std::uint32_t);
    captureDma.TCD->ATTR = 0x0202U;
    captureDma.TCD->NBYTES = kDmaBankBytes;
    captureDma.TCD->SLAST = -static_cast<std::int32_t>(kDmaBankBytes);
    captureDma.TCD->DLASTSGA = -static_cast<std::int32_t>(kDmaBankBytes);
    captureDma.TCD->BITER = 1U;
    captureDma.TCD->CITER = 1U;
    captureDma.TCD->CSR = DMA_TCD_CSR_DREQ | DMA_TCD_CSR_INTMAJOR;
    captureDma.triggerAtHardwareEvent(DMAMUX_SOURCE_FLEXIO1_REQUEST0);
}
void configureFlexIo() {
    configureFlexIoClock();
    IMXRT_FLEXIO1_S.CTRL = FLEXIO_CTRL_SWRST;
    IMXRT_FLEXIO1_S.CTRL = 0U;
    IMXRT_FLEXIO1_S.SHIFTSIEN = 0U;
    IMXRT_FLEXIO1_S.SHIFTSDEN = 0U;
    IMXRT_FLEXIO1_S.SHIFTEIEN = 0U;
    IMXRT_FLEXIO1_S.TIMIEN = 0U;
    IMXRT_FLEXIO1_S.SHIFTERR = 0xFFU;
    IMXRT_FLEXIO1_S.TIMSTAT = 0xFFU;
    for (std::uint8_t shifter = 0; shifter < kShifterCount; ++shifter) {
        IMXRT_FLEXIO1_S.SHIFTCTL[shifter] =
            FLEXIO_SHIFTCTL_TIMSEL(0) |
            FLEXIO_SHIFTCTL_PINMODE_INPUT |
            FLEXIO_SHIFTCTL_PINSEL(4) |
            FLEXIO_SHIFTCTL_MODE_RECEIVE;
        IMXRT_FLEXIO1_S.SHIFTCFG[shifter] =
            FLEXIO_SHIFTCFG_PWIDTH(3) |
            ((shifter == kDirectParallelShifter) ? 0U : FLEXIO_SHIFTCFG_INSRC);
    }
    IMXRT_FLEXIO1_S.TIMCTL[0] =
        FLEXIO_TIMCTL_TRIGGER_PIN(9) |
        FLEXIO_TIMCTL_PINMODE_OUTPUT |
        FLEXIO_TIMCTL_PINSEL(8) |
        FLEXIO_TIMCTL_PIN_ACTIVE_LOW |
        FLEXIO_TIMCTL_MODE_8BIT_BAUD;
    IMXRT_FLEXIO1_S.TIMCFG[0] =
        FLEXIO_TIMCFG_OUTPUT_LOW_WHEN_ENABLED |
        FLEXIO_TIMCFG_RESET_NEVER |
        FLEXIO_TIMCFG_DISABLE_ON_TIMER_COMPARE |
        FLEXIO_TIMCFG_ENABLE_ON_TRIGGER_RISING |
        FLEXIO_TIMCFG_STOPBIT_ENABLE_ON_TIMER_DISABLE |
        FLEXIO_TIMCFG_STARTBIT_ENABLED;
    IMXRT_FLEXIO1_S.TIMCMP[0] = kSixteenBitTimerCompare;
    IMXRT_FLEXIO1_S.SHIFTSDEN = 1U << kDmaRequestShifter;
    IMXRT_FLEXIO1_S.CTRL = FLEXIO_CTRL_FASTACC | FLEXIO_CTRL_FLEXEN;
}
void setLanePattern(std::uint8_t mask) {
    for (std::uint8_t lane = 0; lane < kLaneCount; ++lane) {
        digitalWriteFast(kDataOutputPins[lane],
                         (mask & (1U << lane)) != 0U ? HIGH : LOW);
    }
}
void clearPriorCaptureState() {
    // A DMA read drains SHIFTBUF0..7 and clears their status flags. Drain any
    // residual words/status left by an interrupted or partial previous run.
    for (std::uint8_t i = 0; i < kShifterCount; ++i) {
        (void)IMXRT_FLEXIO1_S.SHIFTBUF[i];
    }
    IMXRT_FLEXIO1_S.SHIFTERR = 0xFFU;
    IMXRT_FLEXIO1_S.TIMSTAT = 1U;
}

bool captureOneBank(std::uint8_t laneMask) {
    clearPriorCaptureState();
    captureComplete = false;
    captureError = false;
    captureDma.disable();
    captureDma.clearInterrupt();
    captureDma.clearComplete();
    captureDma.clearError();
    captureDma.TCD->CITER = 1U;
    captureDma.TCD->BITER = 1U;
    captureDma.triggerAtHardwareEvent(DMAMUX_SOURCE_FLEXIO1_REQUEST0);
    arm_dcache_delete(receiveWords, sizeof(receiveWords));
    captureDma.enable();
    setLanePattern(laneMask);
    delayMicroseconds(2);
    digitalWriteFast(kFrameTriggerOutputPin, HIGH);
    delayMicroseconds(20);
    digitalWriteFast(kFrameTriggerOutputPin, LOW);
    const std::uint32_t startedUs = micros();
    while (!captureComplete && !captureError) {
        if (static_cast<std::uint32_t>(micros() - startedUs) > 2'000U) {
            captureError = true;
            break;
        }
    }
    captureDma.disable();
    if (!captureComplete || captureDma.error()) {
        captureDma.clearError();
        return false;
    }
    arm_dcache_delete(receiveWords, sizeof(receiveWords));
    return true;
}
void printCapture(std::uint8_t laneMask) {
    const std::uint32_t expected = repeatedNibblePattern(laneMask);
    bool passed = true;
    Serial.printf("lane mask 0x%X, expected 0x%08lX\n",
                  laneMask, static_cast<unsigned long>(expected));
    for (std::uint8_t i = 0; i < kShifterCount; ++i) {
        const std::uint32_t actual = receiveWords[i];
        Serial.printf("  SHIFTBUF%u = 0x%08lX\n", i, static_cast<unsigned long>(actual));
        passed = passed && (actual == expected);
    }
    Serial.println(passed ? "  pattern: PASS" : "  pattern: FAIL");
}
}  // namespace
void setup() {
    static const std::uint8_t patterns[] = {0x01U, 0x02U, 0x04U, 0x08U, 0x0FU};
    constexpr std::uint32_t kStressCaptureCount = 10'000U;
    std::uint32_t completed = 0U;
    std::uint32_t timeouts = 0U;
    std::uint32_t bankMismatches = 0U;
    std::uint32_t lastWords[sizeof(patterns) / sizeof(patterns[0])][kShifterCount] = {};

    Serial.begin(115200);
    const std::uint32_t serialStart = millis();
    while (!Serial && (millis() - serialStart) < 1500U) yield();
    configureFlexIoPins();
    configureDma();
    configureFlexIo();
    Serial.println("Teensy 4.0 FlexIO1 loopback prototype");
    Serial.println("No ADC connected; GPIO shifter/DMA bench test only.");
    Serial.printf("candidate FlexIO root=%lu Hz, SCLK=%lu Hz, bank=%lu bytes\n",
                  static_cast<unsigned long>(kFlexIoRootHz),
                  static_cast<unsigned long>(kCandidateSclkHz),
                  static_cast<unsigned long>(kDmaBankBytes));
    Serial.println("Wire pins 8..11 to 2,3,4,33; pin 7 to pin 6; scope pin 5.");
    Serial.printf("Running %lu GPIO/DMA captures across five lane patterns...\n",
                  static_cast<unsigned long>(kStressCaptureCount));

    for (std::uint32_t capture = 0; capture < kStressCaptureCount; ++capture) {
        const std::size_t patternIndex =
            capture % (sizeof(patterns) / sizeof(patterns[0]));
        const std::uint8_t mask = patterns[patternIndex];
        if (!captureOneBank(mask)) {
            ++timeouts;
            continue;
        }
        ++completed;
        const std::uint32_t expected = repeatedNibblePattern(mask);
        for (std::uint8_t word = 0; word < kShifterCount; ++word) {
            lastWords[patternIndex][word] = receiveWords[word];
            if (receiveWords[word] != expected) ++bankMismatches;
        }
    }

    Serial.printf("stress result: completed=%lu timeout/error=%lu bank-word mismatches=%lu\n",
                  static_cast<unsigned long>(completed),
                  static_cast<unsigned long>(timeouts),
                  static_cast<unsigned long>(bankMismatches));
    for (std::size_t patternIndex = 0;
         patternIndex < sizeof(patterns) / sizeof(patterns[0]); ++patternIndex) {
        Serial.printf("mask 0x%X expected 0x%08lX last bank:",
                      patterns[patternIndex],
                      static_cast<unsigned long>(repeatedNibblePattern(patterns[patternIndex])));
        for (std::uint8_t word = 0; word < kShifterCount; ++word) {
            Serial.printf(" %08lX", static_cast<unsigned long>(lastWords[patternIndex][word]));
        }
        Serial.println();
    }
    const bool passed = (completed == kStressCaptureCount) &&
                        (timeouts == 0U) && (bankMismatches == 0U);
    Serial.println(passed ? "GPIO/DMA bank stress: PASS" : "GPIO/DMA bank stress: FAIL");
    Serial.println("SCLK frequency/edge/burst timing still requires a traceable scope capture.");
}
void loop() {
    delay(1000);
}
