#include <Arduino.h>
#include <imxrt.h>

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>

#include "ads131m08/ads131m08_registers.hpp"
#include "ads131m08/frame_decoder.hpp"
#include "ads131m08/owned_spi_dma_transport.hpp"
#include "ads131m08/teensy4_mclk.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"

using namespace midi_pickup::ads131m08;
using namespace midi_pickup::ads131m08::teensy4;

#ifndef MIDI_PICKUP_GIT_SHA
#define MIDI_PICKUP_GIT_SHA "not-embedded"
#endif

namespace {

constexpr std::uint32_t kDmaTestTimeoutUs = 10'000U;
constexpr std::uint32_t kRecoveryTimeoutUs = 5'000U;
constexpr std::size_t kStressTransferBytes = 32'767U;

OwnedSpiDmaTransport transport;

DMAMEM std::uint8_t longSource[kStressTransferBytes + 1U] __attribute__((aligned(32))) = {};
DMAMEM std::uint8_t longDestination[kStressTransferBytes + 1U] __attribute__((aligned(32))) = {};
DMAMEM std::uint8_t shortSource[64] __attribute__((aligned(32))) = {};
DMAMEM std::uint8_t shortDestination[64] __attribute__((aligned(32))) = {};

struct alignas(32) GuardedBuffer {
    std::array<std::uint8_t, 32> before{};
    std::array<std::uint8_t, 32> payload{};
    std::array<std::uint8_t, 32> after{};
};

DMAMEM GuardedBuffer guardedSource{};
DMAMEM GuardedBuffer guardedDestination{};

volatile bool spiReadyRisingEdge = false;
std::uint32_t failures = 0;
std::uint32_t notRun = 0;

void result(const char* scenario, const char* status, const char* detail) {
    Serial.print("RESULT,");
    Serial.print(scenario);
    Serial.print(',');
    Serial.print(status);
    Serial.print(',');
    Serial.println(detail);
    if (std::strcmp(status, "FAIL") == 0) ++failures;
    if (std::strcmp(status, "NOT_RUN") == 0) ++notRun;
}

void printSnapshot(const char* label, const OwnedSpiDmaTestSnapshot& s) {
    Serial.print("SNAPSHOT,");
    Serial.print(label);
    Serial.print(",generation=");
    Serial.print(s.generation);
    Serial.print(",tx_channel=");
    Serial.print(s.txChannel);
    Serial.print(",rx_channel=");
    Serial.print(s.rxChannel);
    Serial.print(",tx_csr=0x");
    Serial.print(s.txDmaStatus, HEX);
    Serial.print(",rx_csr=0x");
    Serial.print(s.rxDmaStatus, HEX);
    Serial.print(",tx_citer=");
    Serial.print(s.txIterations);
    Serial.print(",rx_citer=");
    Serial.print(s.rxIterations);
    Serial.print(",dma_hrs=0x");
    Serial.print(s.dmaHardwareRequests, HEX);
    Serial.print(",tx_dmamux=0x");
    Serial.print(s.txDmaMux, HEX);
    Serial.print(",rx_dmamux=0x");
    Serial.print(s.rxDmaMux, HEX);
    Serial.print(",lpspi_sr=0x");
    Serial.print(s.lpspiStatus, HEX);
    Serial.print(",lpspi_der=0x");
    Serial.print(s.dmaRequests, HEX);
    Serial.print(",rx_nvic_pending=");
    Serial.println(s.rxInterruptPending ? 1 : 0);
}

bool waitForActive(bool useTxChannel, std::uint32_t timeoutUs) {
    const std::uint32_t started = micros();
    while (static_cast<std::uint32_t>(micros() - started) < timeoutUs) {
        if (transport.testChannelActive(useTxChannel)) return true;
        const OwnedSpiDmaTestSnapshot snapshot = transport.testSnapshot();
        const std::uint32_t status =
            useTxChannel ? snapshot.txDmaStatus : snapshot.rxDmaStatus;
        if ((status & DMA_TCD_CSR_DONE) != 0U) return false;
    }
    return transport.testChannelActive(useTxChannel);
}

void testIndependentChannelAbort(bool useTxChannel) {
    const char* name = useTxChannel ? "tx_channel_active_abort" : "rx_channel_active_abort";
    std::fill_n(longSource, kStressTransferBytes, 0x5A);
    std::fill_n(longDestination, kStressTransferBytes, 0x00);
    std::uint32_t generation = 0;
    if (!transport.testStartMemoryTransfer(useTxChannel, longSource, longDestination,
                                           kStressTransferBytes, generation)) {
        result(name, "FAIL", "could_not_start_owned_channel");
        return;
    }

    const bool activeObserved = waitForActive(useTxChannel, kDmaTestTimeoutUs);
    printSnapshot("independent_channel_pre_abort", transport.testSnapshot());
    const std::uint32_t recoveryStarted = micros();
    const bool recovered = transport.abortAndReinitialize(kRecoveryTimeoutUs);
    const std::uint32_t recoveryElapsed = static_cast<std::uint32_t>(micros() - recoveryStarted);
    Serial.print("RECOVERY_US,");
    Serial.print(name);
    Serial.print(',');
    Serial.println(recoveryElapsed);
    const OwnedSpiDmaTestSnapshot after = transport.testSnapshot();
    printSnapshot("independent_channel_post_abort", after);
    const bool noActive =
        (after.txDmaStatus & DMA_TCD_CSR_ACTIVE) == 0U &&
        (after.rxDmaStatus & DMA_TCD_CSR_ACTIVE) == 0U;
    const std::uint32_t requestMask =
        (1UL << after.txChannel) | (1UL << after.rxChannel);
    const bool noPendingRequests = (after.dmaHardwareRequests & requestMask) == 0U;

    if (!recovered || !noActive || !noPendingRequests ||
        transport.state() != OwnedSpiDmaState::Idle ||
        transport.retainsBufferOwnership() || digitalReadFast(kAdcChipSelectPin) != HIGH) {
        result(name, "FAIL", "recovery_not_quiescent_or_lease_not_released");
    } else if (!activeObserved) {
        result(name, "NOT_RUN", "DMA_active_precondition_not_observed_before_completion");
    } else if (after.generation != generation + 1U) {
        result(name, "FAIL", "generation_did_not_advance_exactly_once");
    } else {
        result(name, "PASS", "real_owned_eDMA_channel_active_then_quiesced");
    }
}


bool recoveredPeripheralRequest(const char* name, std::uint32_t generation) {
    const std::uint32_t started = micros();
    const bool recovered = transport.abortAndReinitialize(kRecoveryTimeoutUs);
    Serial.print("RECOVERY_US,");
    Serial.print(name);
    Serial.print(',');
    Serial.println(static_cast<std::uint32_t>(micros() - started));
    const OwnedSpiDmaTestSnapshot after = transport.testSnapshot();
    printSnapshot("lpspi_request_post_abort", after);
    const std::uint32_t channelMask =
        (1UL << after.txChannel) | (1UL << after.rxChannel);
    const bool quiescent =
        (after.txDmaStatus & DMA_TCD_CSR_ACTIVE) == 0U &&
        (after.rxDmaStatus & DMA_TCD_CSR_ACTIVE) == 0U &&
        (after.dmaHardwareRequests & channelMask) == 0U &&
        after.dmaRequests == 0U && after.txDmaMux == 0U && after.rxDmaMux == 0U &&
        transport.state() == OwnedSpiDmaState::Idle &&
        !transport.retainsBufferOwnership() &&
        digitalReadFast(kAdcChipSelectPin) == HIGH &&
        after.generation == generation + 1U;
    return recovered && quiescent;
}

void testLpspiTxRequestAbort() {
    constexpr std::size_t kLength = kStressTransferBytes;
    std::fill_n(longSource, kLength, 0x69U);
    std::uint32_t generation = 0;
    if (!transport.testStartLpspiTxOnly(longSource, kLength, generation)) {
        result("lpspi_tx_request_only_abort", "FAIL", "could_not_arm_lpspi_tx_dma_route");
        return;
    }
    const bool progressed = transport.testWaitLpspiTxRequest(kLength, kDmaTestTimeoutUs);
    const OwnedSpiDmaTestSnapshot active = transport.testSnapshot();
    printSnapshot("lpspi_tx_request_pre_abort", active);
    const bool routeIsolated = active.dmaRequests == LPSPI_DER_TDDE &&
        active.txDmaMux != 0U && active.rxDmaMux == 0U &&
        active.txIterations < kLength &&
        (active.txDmaStatus & DMA_TCD_CSR_DONE) == 0U;
    const bool recovered = recoveredPeripheralRequest("lpspi_tx_request_only_abort", generation);
    if (!progressed || !routeIsolated || !recovered) {
        result("lpspi_tx_request_only_abort", "FAIL",
               "TX_request_progress_or_isolation_or_recovery_check_failed");
    } else {
        result("lpspi_tx_request_only_abort", "PASS",
               "LPSPI4_TX_DMAMUX_request_progressed_with_RX_route_disabled_then_aborted");
    }
}

void testLpspiRxRequestAbort() {
    constexpr std::size_t kLength = 64U;
    std::fill_n(shortDestination, 64U, 0U);
    std::uint32_t generation = 0;
    if (!transport.testStartLpspiRxOnly(shortDestination, kLength, generation)) {
        result("lpspi_rx_request_only_abort", "FAIL", "could_not_arm_lpspi_rx_dma_route");
        return;
    }
    bool clocksAndRequestsObserved = true;
    for (std::size_t i = 0; i < 8U; ++i) {
        if (!transport.testFeedLpspiRxByte(static_cast<std::uint8_t>(0xA0U + i),
                                           kDmaTestTimeoutUs)) {
            clocksAndRequestsObserved = false;
            break;
        }
    }
    const OwnedSpiDmaTestSnapshot active = transport.testSnapshot();
    printSnapshot("lpspi_rx_request_pre_abort", active);
    const bool routeIsolated = active.dmaRequests == LPSPI_DER_RDDE &&
        active.rxDmaMux != 0U && active.txDmaMux == 0U &&
        active.rxIterations <= (kLength - 8U) &&
        (active.rxDmaStatus & DMA_TCD_CSR_DONE) == 0U;
    const bool recovered = recoveredPeripheralRequest("lpspi_rx_request_only_abort", generation);
    if (!clocksAndRequestsObserved || !routeIsolated || !recovered) {
        result("lpspi_rx_request_only_abort", "FAIL",
               "RX_request_progress_or_isolation_or_recovery_check_failed");
    } else {
        result("lpspi_rx_request_only_abort", "PASS",
               "CPU_TDR_clocks_serviced_by_LPSPI4_RX_DMAMUX_with_TX_route_disabled_then_aborted");
    }
}

void testPendingAndLateInterrupts() {
    std::fill_n(shortSource, 64U, 0xC3);
    std::fill_n(shortDestination, 64U, 0x00);
    std::uint32_t generation = 0;
    if (!transport.testStartMemoryTransfer(true, shortSource, shortDestination, 30U, generation) ||
        !transport.testWaitMemoryTransfer(true, shortDestination, 30U, kDmaTestTimeoutUs)) {
        result("pending_dma_interrupt", "FAIL", "memory_transfer_did_not_complete");
        return;
    }

    transport.testMaskRxInterrupt();
    transport.testSetRxInterruptPending();
    if (!transport.testRxInterruptPending()) {
        result("pending_dma_interrupt", "FAIL", "could_not_set_nvic_pending_bit");
        return;
    }
    const bool recovered = transport.abortAndReinitialize(kRecoveryTimeoutUs);
    const bool clearedByRecovery = !transport.testRxInterruptPending();
    if (!recovered || !clearedByRecovery) {
        result("pending_dma_interrupt", "FAIL", "recovery_did_not_clear_pending_irq");
        return;
    }

    const std::uint32_t ignoredBefore = transport.testIgnoredRxInterrupts();
    transport.testSetRxInterruptPending();
    const std::uint32_t started = micros();
    while (transport.testIgnoredRxInterrupts() == ignoredBefore &&
           static_cast<std::uint32_t>(micros() - started) < kDmaTestTimeoutUs) {
        yield();
    }
    const bool lateRejected =
        transport.testIgnoredRxInterrupts() == ignoredBefore + 1U &&
        transport.state() == OwnedSpiDmaState::Idle &&
        !transport.retainsBufferOwnership() &&
        transport.generation() == generation + 1U;
    result("pending_and_late_dma_interrupts",
           lateRejected ? "PASS" : "FAIL",
           lateRejected ? "pending_cleared_and_late_isr_ignored_in_idle" :
                          "late_irq_mutated_state_or_was_not_serviced");
}

bool guardsIntact(const GuardedBuffer& buffer, std::uint8_t canary) {
    return std::all_of(buffer.before.begin(), buffer.before.end(),
                       [canary](std::uint8_t v) { return v == canary; }) &&
           std::all_of(buffer.after.begin(), buffer.after.end(),
                       [canary](std::uint8_t v) { return v == canary; }) &&
           buffer.payload[30] == canary && buffer.payload[31] == canary;
}

void testCacheAndCanaries() {
    constexpr std::uint8_t kCanary = 0xD6;
    guardedSource.before.fill(kCanary);
    guardedSource.after.fill(kCanary);
    guardedDestination.before.fill(kCanary);
    guardedDestination.after.fill(kCanary);
    guardedSource.payload.fill(kCanary);
    guardedDestination.payload.fill(kCanary);
    for (std::size_t i = 0; i < 30U; ++i) {
        guardedSource.payload[i] = static_cast<std::uint8_t>((i * 37U) ^ 0xA5U);
    }

    std::uint32_t generation = 0;
    const bool started = transport.testStartMemoryTransfer(
        true, guardedSource.payload.data(), guardedDestination.payload.data(), 30U, generation);
    const bool completed = started && transport.testWaitMemoryTransfer(
        true, guardedDestination.payload.data(), 30U, kDmaTestTimeoutUs);
    const bool recovered = completed && transport.abortAndReinitialize(kRecoveryTimeoutUs);
    const bool payloadMatches = std::equal(
        guardedSource.payload.begin(), guardedSource.payload.begin() + 30,
        guardedDestination.payload.begin());
    const bool intact = guardsIntact(guardedSource, kCanary) &&
                        guardsIntact(guardedDestination, kCanary);
    result("buffer_canaries_and_dcache",
           recovered && payloadMatches && intact ? "PASS" : "FAIL",
           recovered && payloadMatches && intact ?
               "dma_payload_visible_and_32_byte_guards_intact" :
               "copy_cache_or_guard_validation_failed");
}

void testRepeatedRecoveryCycles() {
    constexpr std::uint32_t kCycles = 10'000U;
    std::uint64_t totalRecoveryUs = 0;
    std::uint32_t maxRecoveryUs = 0;
    for (std::uint32_t i = 0; i < kCycles; ++i) {
        for (std::size_t b = 0; b < 30U; ++b) {
            shortSource[b] = static_cast<std::uint8_t>((i + b * 13U) & 0xFFU);
            shortDestination[b] = 0U;
        }
        std::uint32_t generation = 0;
        const bool useTx = (i & 1U) == 0U;
        if (!transport.testStartMemoryTransfer(useTx, shortSource, shortDestination,
                                               30U, generation) ||
            !transport.testWaitMemoryTransfer(useTx, shortDestination, 30U,
                                              kDmaTestTimeoutUs)) {
            Serial.print("STRESS_FAILURE,cycle=");
            Serial.println(i);
            result("repeated_abort_reinitialize_start", "FAIL", "transfer_failed");
            return;
        }
        const std::uint32_t recoveryStarted = micros();
        const bool recovered = transport.abortAndReinitialize(kRecoveryTimeoutUs);
        const std::uint32_t recoveryElapsed =
            static_cast<std::uint32_t>(micros() - recoveryStarted);
        totalRecoveryUs += recoveryElapsed;
        maxRecoveryUs = std::max(maxRecoveryUs, recoveryElapsed);
        if (!recovered || transport.generation() != generation + 1U ||
            !std::equal(shortSource, shortSource + 30U, shortDestination)) {
            Serial.print("STRESS_FAILURE,cycle=");
            Serial.println(i);
            result("repeated_abort_reinitialize_start", "FAIL", "cycle_failed");
            return;
        }
    }
    Serial.print("STRESS_RECOVERY_TOTAL_US,");
    Serial.println(static_cast<unsigned long>(totalRecoveryUs));
    Serial.print("STRESS_RECOVERY_MAX_US,");
    Serial.println(maxRecoveryUs);
    result("repeated_abort_reinitialize_start", "PASS", "10000_real_eDMA_start_complete_abort_cycles");
}

void onSpiReadyRise() {
    spiReadyRisingEdge = true;
}

bool waitForDrdyLevel(bool high, std::uint32_t timeoutUs) {
    const std::uint32_t started = micros();
    while ((digitalReadFast(kAdcDrdyPin) == HIGH) != high) {
        if (static_cast<std::uint32_t>(micros() - started) >= timeoutUs) return false;
        yield();
    }
    return true;
}

bool releaseResetAndWaitForSpiReady() {
    digitalWriteFast(kAdcResetPin, LOW);
    delayMicroseconds(300U);
    spiReadyRisingEdge = false;
    attachInterrupt(digitalPinToInterrupt(kAdcDrdyPin), onSpiReadyRise, RISING);
    digitalWriteFast(kAdcResetPin, HIGH);
    const std::uint32_t started = micros();
    while (!spiReadyRisingEdge) {
        if (static_cast<std::uint32_t>(micros() - started) >= 10'000U) {
            detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
            return false;
        }
        yield();
    }
    detachInterrupt(digitalPinToInterrupt(kAdcDrdyPin));
    return true;
}

using WireFrame = std::array<std::uint8_t, kSpiFrameBytes>;
alignas(32) DMAMEM WireFrame adcTxFrame{};
alignas(32) DMAMEM WireFrame adcRxFrame{};

bool transferAdcFrame(const WireFrame& tx, WireFrame& rx, std::uint32_t timeoutUs) {
    if (!waitForDrdyLevel(false, timeoutUs)) return false;
    adcTxFrame = tx;
    adcRxFrame.fill(0U);
    std::uint32_t generation = 0;
    if (!transport.start(adcTxFrame.data(), adcRxFrame.data(), kSpiFrameBytes, generation)) {
        return false;
    }
    const std::uint32_t started = micros();
    bool completed = false;
    while (static_cast<std::uint32_t>(micros() - started) < timeoutUs) {
        if (transport.service()) {
            completed = transport.takeCompleted(generation);
            break;
        }
        if (transport.state() == OwnedSpiDmaState::Faulted) break;
        yield();
    }
    if (!completed) {
        (void)transport.abortAndReinitialize(kRecoveryTimeoutUs);
        return false;
    }
    rx = adcRxFrame;
    if (!waitForDrdyLevel(true, 100U)) return false;
    return validateOutputCrc(rx.data(), rx.size()) == OutputCrcError::None;
}

bool runAdcRestartSequence() {
    pinMode(kAdcResetPin, OUTPUT);
    pinMode(kAdcChipSelectPin, OUTPUT);
    pinMode(kAdcDrdyPin, INPUT);
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    digitalWriteFast(kAdcResetPin, LOW);
    if (!releaseResetAndWaitForSpiReady()) {
        result("ads131m08_reset_and_spi_ready", "NOT_RUN", "no_spi_ready_drdy_edge_observed");
        return false;
    }
    result("ads131m08_reset_and_spi_ready", "PASS", "spi_ready_edge_observed");

    WireFrame response{};
    const WireFrame nullFrame = makeNullFrame();
    constexpr std::array<std::uint16_t, 2> modeAndClock{{
        kModeRegisterValue, kClockRegisterValue,
    }};
    const auto transfer = [&](const WireFrame& command, std::uint32_t timeoutUs) {
        return transferAdcFrame(command, response, timeoutUs);
    };

    if (!transfer(makeWregFrame(kModeRegisterAddress, modeAndClock), 2'000U) ||
        !transfer(nullFrame, 1'000U) ||
        readResponseWord16(response) != kExpectedModeClockWriteAck) {
        result("ads131m08_wreg_ack", "FAIL", "write_ack_or_output_crc_mismatch");
        return false;
    }
    result("ads131m08_wreg_ack", "PASS", "mode_clock_write_ack_and_crc_valid");

    if (!transfer(makeRregFrame(kModeRegisterAddress), 1'000U) ||
        !transfer(nullFrame, 1'000U) ||
        readResponseWord16(response) != kModeRegisterValue) {
        result("ads131m08_mode_readback", "FAIL", "mode_readback_or_crc_mismatch");
        return false;
    }
    if (!transfer(makeRregFrame(kClockRegisterAddress), 1'000U) ||
        !transfer(nullFrame, 1'000U) ||
        readResponseWord16(response) != kClockRegisterValue) {
        result("ads131m08_clock_readback", "FAIL", "clock_readback_or_crc_mismatch");
        return false;
    }
    if (!transfer(nullFrame, 1'000U) ||
        (readResponseWord16(response) & kModeResetMask) != 0U) {
        result("ads131m08_status_reset_flag", "FAIL", "reset_status_or_crc_mismatch");
        return false;
    }
    result("ads131m08_register_readback", "PASS", "mode_0x0110_clock_0xff82_status_reset_clear");

    // The shared RESET/SYNC pin is pulsed only after checked register setup.
    digitalWriteFast(kAdcResetPin, LOW);
    delayMicroseconds(1U);
    digitalWriteFast(kAdcResetPin, HIGH);

    for (std::uint32_t i = 0; i < kStartupDiscardFrames; ++i) {
        if (!transfer(nullFrame, 1'000U)) {
            result("ads131m08_sync_settling", "FAIL", "settling_frame_crc_or_drdy_timeout");
            return false;
        }
    }
    result("ads131m08_sync_settling", "PASS", "sync_pulsed_four_crc_valid_frames_discarded");
    return true;
}

void printBanner() {
    Serial.println("MIDI_PICKUP_OWNED_DMA_FAULT_TEST");
    Serial.print("GIT_SHA,");
    Serial.println(MIDI_PICKUP_GIT_SHA);
    Serial.print("F_CPU,");
    Serial.println(F_CPU);
    Serial.println("TEENSY_CORE,Teensyduino");
    Serial.print("MCLK1_EXPECTED_HZ,");
    Serial.println(kMclkHz);
    Serial.print("BUFFER,long_source=0x");
    Serial.print(reinterpret_cast<std::uintptr_t>(longSource), HEX);
    Serial.print(",long_destination=0x");
    Serial.println(reinterpret_cast<std::uintptr_t>(longDestination), HEX);
    Serial.print("BUFFER,short_source=0x");
    Serial.print(reinterpret_cast<std::uintptr_t>(shortSource), HEX);
    Serial.print(",short_destination=0x");
    Serial.println(reinterpret_cast<std::uintptr_t>(shortDestination), HEX);
    Serial.print("BUFFER,guarded_source=0x");
    Serial.print(reinterpret_cast<std::uintptr_t>(&guardedSource), HEX);
    Serial.print(",guarded_destination=0x");
    Serial.println(reinterpret_cast<std::uintptr_t>(&guardedDestination), HEX);
    Serial.print("SPI_EXPECTED_HZ,");
    Serial.println(kSpiClockHz);
    Serial.print("BOOT_RUN_ID_US,");
    Serial.println(micros());
}

}  // namespace

void setup() {
    Serial.begin(115200);
    const std::uint32_t serialStarted = millis();
    while (!Serial && static_cast<std::uint32_t>(millis() - serialStarted) < 2'000U) {}

    printBanner();
    pinMode(kAdcResetPin, OUTPUT);
    pinMode(kAdcChipSelectPin, OUTPUT);
    pinMode(kAdcDrdyPin, INPUT);
    digitalWriteFast(kAdcResetPin, LOW);
    digitalWriteFast(kAdcChipSelectPin, HIGH);

    const MclkStartResult mclk = startMclk1();
    Serial.print("MCLK_START,");
    Serial.println(mclkStartResultName(mclk));
    if (mclk != MclkStartResult::Ready || !transport.begin()) {
        result("transport_initialization", "FAIL", "mclk_or_owned_transport_begin_failed");
        Serial.println("SUMMARY,FAIL");
        Serial.println("HARDWARE_VALIDATED,false");
        return;
    }
    result("transport_initialization", "PASS", "owned_lpspi4_transport_ready");

    testIndependentChannelAbort(true);
    testIndependentChannelAbort(false);
    // The ADC RESET pin remains asserted during these peripheral request tests.
    testLpspiTxRequestAbort();
    testLpspiRxRequestAbort();
    testPendingAndLateInterrupts();
    testCacheAndCanaries();
    testRepeatedRecoveryCycles();

    if (!runAdcRestartSequence()) {
        // An absent ADC is reported as NOT_RUN; protocol/readback failures
        // already emitted their own FAIL result above.
    }

    Serial.print("SUMMARY,failures=");
    Serial.print(failures);
    Serial.print(",not_run=");
    Serial.println(notRun);
    Serial.print("HARDWARE_VALIDATED,");
    Serial.println(failures == 0U && notRun == 0U ? "true" : "false");
}

void loop() {
    yield();
}
