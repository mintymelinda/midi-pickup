#include "ads131m08/owned_spi_dma_transport.hpp"

#include <Arduino.h>
#include <SPI.h>
#include <imxrt.h>

#include "ads131m08/dma_recovery_sequence.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"

namespace midi_pickup::ads131m08::teensy4 {
namespace {
constexpr std::uint32_t kLpspiDmaRequests = LPSPI_DER_TDDE | LPSPI_DER_RDDE;
constexpr std::uint32_t kDmaQuiescePollLimitUs = 1000U;
alignas(32) std::uint8_t dummyTxBuffer[kDmaBufferBytes] = {};
alignas(32) std::uint8_t dummyRxBuffer[kDmaBufferBytes] = {};

bool cacheAligned(const void* pointer) {
    return (reinterpret_cast<std::uintptr_t>(pointer) & (kDCacheLineBytes - 1U)) == 0U;
}
}  // namespace

OwnedSpiDmaTransport* OwnedSpiDmaTransport::activeInstance_ = nullptr;

bool OwnedSpiDmaTransport::begin() {
    if (state_ != OwnedSpiDmaState::Uninitialized || activeInstance_ != nullptr) return false;

    txDma_.begin();
    rxDma_.begin();
    if (txDma_.TCD == nullptr || rxDma_.TCD == nullptr) {
        state_ = OwnedSpiDmaState::Faulted;
        return false;
    }
    channelsAllocated_ = true;

    // Reuse the core's documented pin mux, clock root, and SPISettings setup,
    // but never call SPI.transfer(): both DMA channels are owned below.
    pinMode(kAdcChipSelectPin, OUTPUT);
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    SPI.begin();
    SPI.beginTransaction(SPISettings(kSpiClockHz, MSBFIRST, SPI_MODE1));
    LPSPI4_TCR = (LPSPI4_TCR & ~LPSPI_TCR_FRAMESZ(0x1FU)) |
                 LPSPI_TCR_FRAMESZ(7U);
    LPSPI4_FCR = 0U;
    LPSPI4_DER = 0U;
    LPSPI4_SR = 0x3F00U;

    if (!configureDmaDescriptors()) {
        state_ = OwnedSpiDmaState::Faulted;
        return false;
    }
    activeInstance_ = this;
    rxDma_.attachInterrupt(onRxDmaInterrupt);
    state_ = OwnedSpiDmaState::Idle;
    return true;
}

bool OwnedSpiDmaTransport::configureDmaDescriptors() {
    if (!channelsAllocated_) return false;

    txDma_.disable();
    rxDma_.disable();
    txDma_.clearInterrupt();
    rxDma_.clearInterrupt();
    txDma_.clearComplete();
    rxDma_.clearComplete();
    txDma_.clearError();
    rxDma_.clearError();
    NVIC_CLEAR_PENDING(IRQ_DMA_CH0 + txDma_.channel);
    NVIC_CLEAR_PENDING(IRQ_DMA_CH0 + rxDma_.channel);

    std::uint8_t* tx = txBuffer_ == nullptr
        ? dummyTxBuffer : const_cast<std::uint8_t*>(txBuffer_);
    std::uint8_t* rx = rxBuffer_ == nullptr ? dummyRxBuffer : rxBuffer_;
    const unsigned int count = transferLength_ == 0U
        ? 1U : static_cast<unsigned int>(transferLength_);
    txDma_.sourceBuffer(tx, count);
    txDma_.TCD->SLAST = 0;
    txDma_.destination(*reinterpret_cast<volatile std::uint8_t*>(&LPSPI4_TDR));
    txDma_.disableOnCompletion();
    txDma_.triggerAtHardwareEvent(DMAMUX_SOURCE_LPSPI4_TX);

    rxDma_.source(*reinterpret_cast<volatile std::uint8_t*>(&LPSPI4_RDR));
    rxDma_.destinationBuffer(rx, count);
    rxDma_.TCD->DLASTSGA = 0;
    rxDma_.disableOnCompletion();
    rxDma_.interruptAtCompletion();
    rxDma_.triggerAtHardwareEvent(DMAMUX_SOURCE_LPSPI4_RX);
    return true;
}

bool OwnedSpiDmaTransport::start(const std::uint8_t* tx, std::uint8_t* rx,
                                 std::size_t length, std::uint32_t& generation) {
    if (state_ != OwnedSpiDmaState::Idle || tx == nullptr || rx == nullptr ||
        length != kSpiFrameBytes || !cacheAligned(tx) || !cacheAligned(rx)) {
        return false;
    }

    txBuffer_ = tx;
    rxBuffer_ = rx;
    transferLength_ = length;
    rxInterruptSeen_ = false;
    generation = generation_;

    if (!configureDmaDescriptors()) {
        markFaulted();
        return false;
    }
    arm_dcache_flush_delete(const_cast<std::uint8_t*>(txBuffer_), transferLength_);
    arm_dcache_delete(rxBuffer_, transferLength_);
    LPSPI4_CR = LPSPI_CR_RRF | LPSPI_CR_RTF | LPSPI_CR_MEN;
    LPSPI4_SR = 0x3F00U;
    LPSPI4_DER = kLpspiDmaRequests;

    digitalWriteFast(kAdcChipSelectPin, LOW);
    state_ = OwnedSpiDmaState::InFlight;
    rxDma_.enable();
    txDma_.enable();
    return true;
}

void OwnedSpiDmaTransport::onRxDmaInterrupt() {
    OwnedSpiDmaTransport* instance = activeInstance_;
    if (instance == nullptr) return;
    instance->rxDma_.clearInterrupt();
    if (instance->state_ == OwnedSpiDmaState::InFlight) {
        instance->rxInterruptSeen_ = true;
    }
#if defined(MIDI_PICKUP_ENABLE_DMA_FAULT_TEST_HOOKS)
    else {
        ++instance->ignoredRxInterrupts_;
    }
#endif
}

bool OwnedSpiDmaTransport::service() {
    if (state_ != OwnedSpiDmaState::InFlight) return false;
    if (txDma_.error() || rxDma_.error()) {
        markFaulted();
        return false;
    }
    if (!rxInterruptSeen_ || !txDma_.complete() || !rxDma_.complete()) return false;
    if ((LPSPI4_SR & LPSPI_SR_MBF) != 0U) return false;

    LPSPI4_DER = 0U;
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    arm_dcache_delete(rxBuffer_, transferLength_);
    state_ = OwnedSpiDmaState::Completed;
    return true;
}

bool OwnedSpiDmaTransport::takeCompleted(std::uint32_t generation) {
    if (state_ != OwnedSpiDmaState::Completed || generation != generation_) return false;
    txBuffer_ = nullptr;
    rxBuffer_ = nullptr;
    transferLength_ = 0U;
    state_ = OwnedSpiDmaState::Idle;
    return true;
}

void OwnedSpiDmaTransport::markFaulted() {
    LPSPI4_DER = 0U;
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    state_ = OwnedSpiDmaState::Faulted;
}

bool OwnedSpiDmaTransport::abortAndReinitialize(std::uint32_t quiesceTimeoutUs) {
    if (state_ != OwnedSpiDmaState::InFlight &&
        state_ != OwnedSpiDmaState::Faulted &&
        state_ != OwnedSpiDmaState::Completed) return false;

    state_ = OwnedSpiDmaState::Recovering;
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    RecoveryBackend backend(*this);
    const DmaRecoveryResult result = recoverOwnedDmaTransport(backend, quiesceTimeoutUs);
    if (result != DmaRecoveryResult::Recovered) {
        // Keep the buffer lease and both channels owned. Caller must not reuse
        // either DMA buffer after an unproven cancellation.
        state_ = OwnedSpiDmaState::Faulted;
        return false;
    }

    txBuffer_ = nullptr;
    rxBuffer_ = nullptr;
    transferLength_ = 0U;
    ++generation_;
    rxInterruptSeen_ = false;
    state_ = OwnedSpiDmaState::Idle;
    return true;
}

bool OwnedSpiDmaTransport::RecoveryBackend::maskCompletionInterrupt() {
    owner_.rxDma_.detachInterrupt();
    NVIC_CLEAR_PENDING(IRQ_DMA_CH0 + owner_.rxDma_.channel);
    return true;
}

void OwnedSpiDmaTransport::RecoveryBackend::disablePeripheralDmaRequests() {
    LPSPI4_DER = 0U;
    (&DMAMUX_CHCFG0)[owner_.txDma_.channel] = 0U;
    (&DMAMUX_CHCFG0)[owner_.rxDma_.channel] = 0U;
}

void OwnedSpiDmaTransport::RecoveryBackend::disableDmaChannels() {
    owner_.txDma_.disable();
    owner_.rxDma_.disable();
}

bool OwnedSpiDmaTransport::RecoveryBackend::waitForDmaChannelsInactive(
    std::uint32_t timeoutUs) {
    const std::uint32_t startedAt = micros();
    const std::uint32_t requestMask =
        (1UL << owner_.txDma_.channel) | (1UL << owner_.rxDma_.channel);
    while ((((owner_.txDma_.TCD->CSR | owner_.rxDma_.TCD->CSR) &
             DMA_TCD_CSR_ACTIVE) != 0U) ||
           ((DMA_HRS & requestMask) != 0U)) {
        if (static_cast<std::uint32_t>(micros() - startedAt) >= timeoutUs) return false;
    }
    return true;
}

void OwnedSpiDmaTransport::RecoveryBackend::clearDmaInterruptState() {
    owner_.txDma_.detachInterrupt();
    owner_.rxDma_.detachInterrupt();
    owner_.txDma_.clearInterrupt();
    owner_.rxDma_.clearInterrupt();
    owner_.txDma_.clearComplete();
    owner_.rxDma_.clearComplete();
    owner_.txDma_.clearError();
    owner_.rxDma_.clearError();
    NVIC_CLEAR_PENDING(IRQ_DMA_CH0 + owner_.txDma_.channel);
    NVIC_CLEAR_PENDING(IRQ_DMA_CH0 + owner_.rxDma_.channel);
}

bool OwnedSpiDmaTransport::RecoveryBackend::resetSpiPeripheral() {
    LPSPI4_DER = 0U;
    LPSPI4_CR = LPSPI_CR_RST;
    const std::uint32_t startedAt = micros();
    while ((LPSPI4_CR & LPSPI_CR_RST) != 0U) {
        if (static_cast<std::uint32_t>(micros() - startedAt) >=
            kDmaQuiescePollLimitUs) return false;
    }

    // SPI.begin() re-establishes the Teensy 4.0 LPSPI4 clock/pin setup after
    // module reset. The asynchronous SPIClass DMA API is deliberately unused.
    SPI.begin();
    SPI.beginTransaction(SPISettings(kSpiClockHz, MSBFIRST, SPI_MODE1));
    return (LPSPI4_CR & LPSPI_CR_MEN) != 0U;
}

void OwnedSpiDmaTransport::RecoveryBackend::clearSpiFifosAndStatus() {
    LPSPI4_DER = 0U;
    LPSPI4_CR = LPSPI_CR_RRF | LPSPI_CR_RTF | LPSPI_CR_MEN;
    LPSPI4_FCR = 0U;
    LPSPI4_SR = 0x3F00U;
    LPSPI4_TCR = (LPSPI4_TCR & ~LPSPI_TCR_FRAMESZ(0x1FU)) |
                 LPSPI_TCR_FRAMESZ(7U);
}

void OwnedSpiDmaTransport::RecoveryBackend::rebuildDmaDescriptors() {
    owner_.configureDmaDescriptors();
}

void OwnedSpiDmaTransport::RecoveryBackend::restoreCompletionInterrupt() {
    NVIC_CLEAR_PENDING(IRQ_DMA_CH0 + owner_.rxDma_.channel);
    owner_.rxDma_.attachInterrupt(OwnedSpiDmaTransport::onRxDmaInterrupt);
}


#if defined(MIDI_PICKUP_ENABLE_DMA_FAULT_TEST_HOOKS)
namespace {
std::size_t cacheMaintenanceLength(std::size_t length) {
    return (length + kDCacheLineBytes - 1U) & ~(kDCacheLineBytes - 1U);
}
}  // namespace

bool OwnedSpiDmaTransport::testStartMemoryTransfer(
    bool useTxChannel, const std::uint8_t* source, std::uint8_t* destination,
    std::size_t length, std::uint32_t& generation) {
    if (state_ != OwnedSpiDmaState::Idle || source == nullptr || destination == nullptr ||
        length == 0U || length > 32767U || !cacheAligned(source) ||
        !cacheAligned(destination)) return false;

    LPSPI4_DER = 0U;
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    (&DMAMUX_CHCFG0)[txDma_.channel] = 0U;
    (&DMAMUX_CHCFG0)[rxDma_.channel] = 0U;
    txDma_.disable();
    rxDma_.disable();
    txDma_.clearInterrupt();
    rxDma_.clearInterrupt();
    txDma_.clearComplete();
    rxDma_.clearComplete();
    txDma_.clearError();
    rxDma_.clearError();

    DMAChannel& selected = useTxChannel ? txDma_ : rxDma_;
    selected.sourceBuffer(source, static_cast<unsigned int>(length));
    selected.destinationBuffer(destination, static_cast<unsigned int>(length));
    selected.disableOnCompletion();
    if (!useTxChannel) selected.interruptAtCompletion();
    selected.triggerContinuously();

    txBuffer_ = source;
    rxBuffer_ = destination;
    transferLength_ = length;
    rxInterruptSeen_ = false;
    generation = generation_;
    arm_dcache_flush_delete(const_cast<std::uint8_t*>(source),
                            cacheMaintenanceLength(length));
    arm_dcache_delete(destination, cacheMaintenanceLength(length));
    state_ = OwnedSpiDmaState::InFlight;
    selected.enable();
    return true;
}


bool OwnedSpiDmaTransport::testStartLpspiTxOnly(
    const std::uint8_t* source, std::size_t length, std::uint32_t& generation) {
    if (state_ != OwnedSpiDmaState::Idle || source == nullptr || length < 8U ||
        length > 32767U || !cacheAligned(source)) return false;

    LPSPI4_DER = 0U;
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    (&DMAMUX_CHCFG0)[txDma_.channel] = 0U;
    (&DMAMUX_CHCFG0)[rxDma_.channel] = 0U;
    txDma_.disable();
    rxDma_.disable();
    txDma_.clearInterrupt();
    rxDma_.clearInterrupt();
    txDma_.clearComplete();
    rxDma_.clearComplete();
    txDma_.clearError();
    rxDma_.clearError();

    LPSPI4_CR = LPSPI_CR_RRF | LPSPI_CR_RTF | LPSPI_CR_MEN;
    LPSPI4_TCR = (LPSPI4_TCR & ~LPSPI_TCR_FRAMESZ(0x1FU)) |
                 LPSPI_TCR_FRAMESZ(7U);
    LPSPI4_SR = 0x3F00U;
    txDma_.sourceBuffer(const_cast<std::uint8_t*>(source),
                        static_cast<unsigned int>(length));
    txDma_.TCD->SLAST = 0;
    txDma_.destination(*reinterpret_cast<volatile std::uint8_t*>(&LPSPI4_TDR));
    txDma_.disableOnCompletion();
    txDma_.triggerAtHardwareEvent(DMAMUX_SOURCE_LPSPI4_TX);

    txBuffer_ = source;
    rxBuffer_ = nullptr;
    transferLength_ = length;
    rxInterruptSeen_ = false;
    generation = generation_;
    arm_dcache_flush_delete(const_cast<std::uint8_t*>(source),
                            cacheMaintenanceLength(length));
    digitalWriteFast(kAdcChipSelectPin, LOW);
    state_ = OwnedSpiDmaState::InFlight;
    LPSPI4_DER = LPSPI_DER_TDDE;
    txDma_.enable();
    return true;
}

bool OwnedSpiDmaTransport::testWaitLpspiTxRequest(
    std::size_t initialIterations, std::uint32_t timeoutUs) {
    const std::uint32_t startedAt = micros();
    while (txDma_.TCD->CITER >= initialIterations && !txDma_.complete()) {
        if (static_cast<std::uint32_t>(micros() - startedAt) >= timeoutUs) return false;
    }
    return txDma_.TCD->CITER < initialIterations && !txDma_.complete() &&
           !txDma_.error();
}

bool OwnedSpiDmaTransport::testStartLpspiRxOnly(
    std::uint8_t* destination, std::size_t length, std::uint32_t& generation) {
    if (state_ != OwnedSpiDmaState::Idle || destination == nullptr || length < 8U ||
        length > 32767U || !cacheAligned(destination)) return false;

    LPSPI4_DER = 0U;
    digitalWriteFast(kAdcChipSelectPin, HIGH);
    (&DMAMUX_CHCFG0)[txDma_.channel] = 0U;
    (&DMAMUX_CHCFG0)[rxDma_.channel] = 0U;
    txDma_.disable();
    rxDma_.disable();
    txDma_.clearInterrupt();
    rxDma_.clearInterrupt();
    txDma_.clearComplete();
    rxDma_.clearComplete();
    txDma_.clearError();
    rxDma_.clearError();

    LPSPI4_CR = LPSPI_CR_RRF | LPSPI_CR_RTF | LPSPI_CR_MEN;
    LPSPI4_TCR = (LPSPI4_TCR & ~LPSPI_TCR_FRAMESZ(0x1FU)) |
                 LPSPI_TCR_FRAMESZ(7U);
    LPSPI4_SR = 0x3F00U;
    rxDma_.source(*reinterpret_cast<volatile std::uint8_t*>(&LPSPI4_RDR));
    rxDma_.destinationBuffer(destination, static_cast<unsigned int>(length));
    rxDma_.TCD->DLASTSGA = 0;
    rxDma_.disableOnCompletion();
    rxDma_.interruptAtCompletion();
    rxDma_.triggerAtHardwareEvent(DMAMUX_SOURCE_LPSPI4_RX);

    txBuffer_ = nullptr;
    rxBuffer_ = destination;
    transferLength_ = length;
    rxInterruptSeen_ = false;
    generation = generation_;
    arm_dcache_delete(destination, cacheMaintenanceLength(length));
    digitalWriteFast(kAdcChipSelectPin, LOW);
    state_ = OwnedSpiDmaState::InFlight;
    LPSPI4_DER = LPSPI_DER_RDDE;
    rxDma_.enable();
    return true;
}

bool OwnedSpiDmaTransport::testFeedLpspiRxByte(
    std::uint8_t value, std::uint32_t timeoutUs) {
    const std::uint16_t before = rxDma_.TCD->CITER;
    const std::uint32_t startedAt = micros();
    while ((LPSPI4_SR & LPSPI_SR_TDF) == 0U) {
        if (static_cast<std::uint32_t>(micros() - startedAt) >= timeoutUs) return false;
    }
    LPSPI4_TDR = value;
    while (rxDma_.TCD->CITER == before) {
        if (rxDma_.error() ||
            static_cast<std::uint32_t>(micros() - startedAt) >= timeoutUs) return false;
    }
    return true;
}

bool OwnedSpiDmaTransport::testChannelActive(bool useTxChannel) const {
    const DMAChannel& selected = useTxChannel ? txDma_ : rxDma_;
    return (selected.TCD->CSR & DMA_TCD_CSR_ACTIVE) != 0U;
}

bool OwnedSpiDmaTransport::testWaitMemoryTransfer(
    bool useTxChannel, std::uint8_t* destination, std::size_t length,
    std::uint32_t timeoutUs) {
    DMAChannel& selected = useTxChannel ? txDma_ : rxDma_;
    const std::uint32_t startedAt = micros();
    while (!selected.complete()) {
        if (static_cast<std::uint32_t>(micros() - startedAt) >= timeoutUs) return false;
    }
    arm_dcache_delete(destination, cacheMaintenanceLength(length));
    return true;
}

OwnedSpiDmaTestSnapshot OwnedSpiDmaTransport::testSnapshot() const {
    OwnedSpiDmaTestSnapshot snapshot{};
    snapshot.generation = generation_;
    snapshot.dmaRequests = LPSPI4_DER;
    snapshot.dmaHardwareRequests = DMA_HRS;
    snapshot.lpspiStatus = LPSPI4_SR;
    snapshot.txDmaMux = (&DMAMUX_CHCFG0)[txDma_.channel];
    snapshot.rxDmaMux = (&DMAMUX_CHCFG0)[rxDma_.channel];
    snapshot.txDmaStatus = txDma_.TCD->CSR;
    snapshot.rxDmaStatus = rxDma_.TCD->CSR;
    snapshot.txIterations = txDma_.TCD->CITER;
    snapshot.rxIterations = rxDma_.TCD->CITER;
    snapshot.txChannel = txDma_.channel;
    snapshot.rxChannel = rxDma_.channel;
    snapshot.rxInterruptPending = testRxInterruptPending();
    return snapshot;
}

void OwnedSpiDmaTransport::testMaskRxInterrupt() {
    rxDma_.detachInterrupt();
}

void OwnedSpiDmaTransport::testSetRxInterruptPending() {
    NVIC_SET_PENDING(IRQ_DMA_CH0 + rxDma_.channel);
}

bool OwnedSpiDmaTransport::testRxInterruptPending() const {
    return NVIC_IS_PENDING(IRQ_DMA_CH0 + rxDma_.channel) != 0U;
}
#endif

}  // namespace midi_pickup::ads131m08::teensy4
