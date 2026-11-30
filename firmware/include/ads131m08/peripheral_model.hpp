#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include "ads131m08/ads131m08_registers.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"
namespace midi_pickup::ads131m08::model {
constexpr std::uint32_t kClkinCyclesPerConversion = teensy4::kClkinCyclesPerDataFrame;
constexpr std::uint64_t kSpiFrameClkinCyclesNumerator =
    kFrameBytes * 8ULL * teensy4::kAdcClkinHz;
constexpr std::uint32_t kSpiTransferClkinCyclesCeil =
    static_cast<std::uint32_t>(
        (kSpiFrameClkinCyclesNumerator + teensy4::kSpiClockHz - 1U) /
        teensy4::kSpiClockHz);
enum class TransferError:std::uint8_t{None,ResetAsserted,NoDrdy,Busy,InvalidatedByDrdyOverrun};
enum class InjectedFault:std::uint8_t{None,CorruptOutputCrc,NonzeroCrcPadding,SuppressNextDrdy};
struct TransferResult {
 TransferError error=TransferError::None;
 std::array<std::uint8_t,kFrameBytes> rx{};
 std::uint32_t conversion=0;
 bool settling=false;
 explicit operator bool()const{return error==TransferError::None;}
};
struct Counters {
 std::uint32_t conversions=0,drdyPulses=0,suppressedDrdy=0,drdyOverruns=0,invalidatedTransfers=0,completedTransfers=0;
};
class Ads131m08Peripheral {
public:
 Ads131m08Peripheral();
 void assertReset();
 void releaseReset();
 bool spiReady()const{return !resetAsserted_;}
 std::uint32_t advanceClkinCycles(std::uint32_t cycles);
 void synchronizeFilters();
 void inject(InjectedFault fault){nextFault_=fault;}
 TransferError beginTransfer(const std::array<std::uint8_t,kFrameBytes>& tx);
 TransferResult completeTransfer();
 std::uint16_t registerValue(std::uint8_t address)const;
 std::uint32_t pendingDrdyCount()const{return pendingDrdy_?1U:0U;}
 std::uint32_t settlingFramesRemaining()const{return settlingRemaining_;}
 const Counters& counters()const{return counters_;}
private:
 void resetRegisters();
 void processCommand(const std::array<std::uint8_t,kFrameBytes>& tx);
 std::array<std::uint8_t,kFrameBytes> makeOutputFrame()const;
 void raiseDrdy();
 std::array<std::uint16_t,64> registers_{};
 bool resetAsserted_=true,transferActive_=false,transferInvalid_=false;
 bool pendingDrdy_=false,pendingSettling_=false,activeSettling_=false;
 std::uint32_t clkinPhase_=0,activeConversion_=0,settlingRemaining_=0;
 std::uint16_t responseWord_=0;
 std::array<std::uint8_t,kFrameBytes> activeTx_{};
 InjectedFault nextFault_=InjectedFault::None;
 Counters counters_{};
};
}
