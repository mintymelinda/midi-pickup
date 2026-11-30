#pragma once

#include <cstddef>
#include <cstdint>

#include <DMAChannel.h>

namespace midi_pickup::ads131m08::teensy4 {

enum class OwnedSpiDmaState : std::uint8_t {
    Uninitialized,
    Idle,
    InFlight,
    Completed,
    Recovering,
    Faulted,
};

#if defined(MIDI_PICKUP_ENABLE_DMA_FAULT_TEST_HOOKS)
struct OwnedSpiDmaTestSnapshot {
    std::uint32_t generation = 0;
    std::uint32_t dmaRequests = 0;
    std::uint32_t dmaHardwareRequests = 0;
    std::uint32_t lpspiStatus = 0;
    std::uint32_t txDmaMux = 0;
    std::uint32_t rxDmaMux = 0;
    std::uint32_t txDmaStatus = 0;
    std::uint32_t rxDmaStatus = 0;
    std::uint16_t txIterations = 0;
    std::uint16_t rxIterations = 0;
    std::uint8_t txChannel = 0;
    std::uint8_t rxChannel = 0;
    bool rxInterruptPending = false;
};
#endif

class OwnedSpiDmaTransport {
public:
    OwnedSpiDmaTransport() {
        // DMAChannel(false) intentionally skips allocation but does not
        // initialize its base-class fields. Seed the documented unallocated
        // sentinel before begin() asks the core allocator for real channels.
        txDma_.TCD = nullptr;
        txDma_.channel = 16U;
        rxDma_.TCD = nullptr;
        rxDma_.channel = 16U;
    }
    OwnedSpiDmaTransport(const OwnedSpiDmaTransport&) = delete;
    OwnedSpiDmaTransport& operator=(const OwnedSpiDmaTransport&) = delete;

    // SPI0/LPSPI4 is exclusively owned while this transport is active.
    bool begin();
    bool start(const std::uint8_t* tx, std::uint8_t* rx,
               std::size_t length, std::uint32_t& generation);
    bool service();
    bool takeCompleted(std::uint32_t generation);
    bool abortAndReinitialize(std::uint32_t quiesceTimeoutUs);

    OwnedSpiDmaState state() const { return state_; }
    bool retainsBufferOwnership() const {
        return txBuffer_ != nullptr || rxBuffer_ != nullptr;
    }
    std::uint32_t generation() const { return generation_; }

#if defined(MIDI_PICKUP_ENABLE_DMA_FAULT_TEST_HOOKS)
    // These methods exist only in the separate fault-test firmware image.
    // They run real eDMA channels in continuous software-trigger mode using
    // SRAM buffers, isolating TX/RX channel cancellation from LPSPI wire timing.
    bool testStartMemoryTransfer(bool useTxChannel, const std::uint8_t* source,
                                 std::uint8_t* destination, std::size_t length,
                                 std::uint32_t& generation);
    bool testChannelActive(bool useTxChannel) const;
    bool testWaitMemoryTransfer(bool useTxChannel, std::uint8_t* destination,
                                std::size_t length, std::uint32_t timeoutUs);
    OwnedSpiDmaTestSnapshot testSnapshot() const;
    void testMaskRxInterrupt();
    void testSetRxInterruptPending();
    bool testRxInterruptPending() const;
    std::uint32_t testIgnoredRxInterrupts() const { return ignoredRxInterrupts_; }
#endif

private:
    class RecoveryBackend {
    public:
        explicit RecoveryBackend(OwnedSpiDmaTransport& owner) : owner_(owner) {}
        bool maskCompletionInterrupt();
        void disablePeripheralDmaRequests();
        void disableDmaChannels();
        bool waitForDmaChannelsInactive(std::uint32_t timeoutUs);
        void clearDmaInterruptState();
        bool resetSpiPeripheral();
        void clearSpiFifosAndStatus();
        void rebuildDmaDescriptors();
        void restoreCompletionInterrupt();
    private:
        OwnedSpiDmaTransport& owner_;
    };

    bool configureDmaDescriptors();
    void markFaulted();
    static void onRxDmaInterrupt();

    DMAChannel txDma_{false};
    DMAChannel rxDma_{false};
    const std::uint8_t* txBuffer_ = nullptr;
    std::uint8_t* rxBuffer_ = nullptr;
    std::size_t transferLength_ = 0;
    volatile OwnedSpiDmaState state_ = OwnedSpiDmaState::Uninitialized;
    volatile bool rxInterruptSeen_ = false;
    std::uint32_t generation_ = 0;
    bool channelsAllocated_ = false;
#if defined(MIDI_PICKUP_ENABLE_DMA_FAULT_TEST_HOOKS)
    volatile std::uint32_t ignoredRxInterrupts_ = 0;
#endif
    static OwnedSpiDmaTransport* activeInstance_;
};

}  // namespace midi_pickup::ads131m08::teensy4
