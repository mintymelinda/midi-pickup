#include "ads131m08/dma_recovery_sequence.hpp"

#include <cstdlib>
#include <iostream>
#include <vector>

using namespace midi_pickup::ads131m08;

namespace {
void check(bool condition, const char* message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}
struct FakeBackend {
    std::vector<int> calls;
    bool maskOk = true;
    bool channelsQuiesce = true;
    bool peripheralResetOk = true;
    bool buffersMayBeReused = false;

    bool maskCompletionInterrupt() { calls.push_back(1); return maskOk; }
    void disablePeripheralDmaRequests() { calls.push_back(2); }
    void disableDmaChannels() { calls.push_back(3); }
    bool waitForDmaChannelsInactive(std::uint32_t timeout) {
        calls.push_back(timeout == 50U ? 4 : 40);
        return channelsQuiesce;
    }
    void clearDmaInterruptState() { calls.push_back(5); }
    bool resetSpiPeripheral() { calls.push_back(6); return peripheralResetOk; }
    void clearSpiFifosAndStatus() { calls.push_back(7); }
    void rebuildDmaDescriptors() { calls.push_back(8); }
    void restoreCompletionInterrupt() { calls.push_back(9); }
};
}

int main() {
    FakeBackend ok;
    check(recoverOwnedDmaTransport(ok, 50U) == DmaRecoveryResult::Recovered,
          "complete recovery succeeds");
    const std::vector<int> expected{1,2,3,4,5,6,7,8,9};
    check(ok.calls == expected, "recovery operations execute in strict safe order");

    FakeBackend noMask;
    noMask.maskOk = false;
    check(recoverOwnedDmaTransport(noMask, 50U) == DmaRecoveryResult::InterruptMaskFailed,
          "interrupt mask failure is reported");
    check(noMask.calls == std::vector<int>{1},
          "no DMA or peripheral mutation occurs if interrupt masking fails");

    FakeBackend stuck;
    stuck.channelsQuiesce = false;
    check(recoverOwnedDmaTransport(stuck, 50U) ==
              DmaRecoveryResult::DmaChannelsDidNotQuiesce,
          "active DMA channel prevents recovery");
    check(stuck.calls == std::vector<int>({1,2,3,4}),
          "stuck DMA leaves peripheral and descriptors untouched");

    FakeBackend resetFailure;
    resetFailure.peripheralResetOk = false;
    check(recoverOwnedDmaTransport(resetFailure, 50U) ==
              DmaRecoveryResult::PeripheralResetFailed,
          "peripheral reset failure is reported");
    check(resetFailure.calls == std::vector<int>({1,2,3,4,5,6}),
          "failed peripheral reset never rebuilds descriptors or releases buffers");

    std::cout << "All owned DMA recovery sequence tests passed.\n";
}
