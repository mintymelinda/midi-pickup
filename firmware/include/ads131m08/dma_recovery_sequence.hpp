#pragma once

#include <cstdint>

namespace midi_pickup::ads131m08 {

enum class DmaRecoveryResult : std::uint8_t {
    Recovered,
    InterruptMaskFailed,
    DmaChannelsDidNotQuiesce,
    PeripheralResetFailed,
};

// Backend operations are deliberately ordered. DMA buffers may be released or
// reused only after both channels report inactive and the peripheral is reset.
template <typename Backend>
DmaRecoveryResult recoverOwnedDmaTransport(Backend& backend,
                                           std::uint32_t quiesceTimeoutUs) {
    if (!backend.maskCompletionInterrupt()) {
        return DmaRecoveryResult::InterruptMaskFailed;
    }
    backend.disablePeripheralDmaRequests();
    backend.disableDmaChannels();
    if (!backend.waitForDmaChannelsInactive(quiesceTimeoutUs)) {
        return DmaRecoveryResult::DmaChannelsDidNotQuiesce;
    }
    backend.clearDmaInterruptState();
    if (!backend.resetSpiPeripheral()) {
        return DmaRecoveryResult::PeripheralResetFailed;
    }
    backend.clearSpiFifosAndStatus();
    backend.rebuildDmaDescriptors();
    backend.restoreCompletionInterrupt();
    return DmaRecoveryResult::Recovered;
}

}  // namespace midi_pickup::ads131m08
