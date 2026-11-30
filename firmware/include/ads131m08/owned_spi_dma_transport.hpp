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
    static OwnedSpiDmaTransport* activeInstance_;
};

}  // namespace midi_pickup::ads131m08::teensy4
