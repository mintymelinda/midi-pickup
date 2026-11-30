#include "ads131m08/peripheral_model.hpp"
#include "ads131m08/crc16.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"
namespace midi_pickup::ads131m08::model {
static_assert(kSpiTransferClkinCyclesCeil < teensy4::kClkinCyclesPerDataFrame,
              "SPI frame fits in one conversion period");
namespace {
std::uint32_t readWord24(const std::array<std::uint8_t,kFrameBytes>& f,std::size_t i) {
 const auto o=i*kWordBytes;
 return (static_cast<std::uint32_t>(f[o])<<16U) |
        (static_cast<std::uint32_t>(f[o+1U])<<8U) | f[o+2U];
}
void writeWord24(std::array<std::uint8_t,kFrameBytes>& f,std::size_t i,std::uint32_t v) {
 const auto o=i*kWordBytes;
 f[o]=static_cast<std::uint8_t>(v>>16U);
 f[o+1U]=static_cast<std::uint8_t>(v>>8U);
 f[o+2U]=static_cast<std::uint8_t>(v);
}
}
Ads131m08Peripheral::Ads131m08Peripheral(){resetRegisters();}
void Ads131m08Peripheral::resetRegisters() {
 registers_.fill(0U);
 // Only MODE reset status is modeled; undocumented reset values are not guessed.
 registers_[kModeRegisterAddress]=static_cast<std::uint16_t>(kModeRegisterValue|kModeResetMask);
 responseWord_=0U;
}
void Ads131m08Peripheral::assertReset() {
 resetAsserted_=true; transferActive_=false; transferInvalid_=false;
 pendingDrdy_=false; pendingSettling_=false; activeSettling_=false;
 clkinPhase_=0U; settlingRemaining_=0U; nextFault_=InjectedFault::None; resetRegisters();
}
void Ads131m08Peripheral::releaseReset() {
 resetAsserted_=false; transferActive_=false; transferInvalid_=false;
 pendingDrdy_=false; pendingSettling_=false; activeSettling_=false; clkinPhase_=0U;
}
std::uint32_t Ads131m08Peripheral::advanceClkinCycles(std::uint32_t cycles) {
 if(resetAsserted_||cycles==0U)return 0U;
 const std::uint64_t total=static_cast<std::uint64_t>(clkinPhase_)+cycles;
 const auto n=static_cast<std::uint32_t>(total/kClkinCyclesPerConversion);
 clkinPhase_=static_cast<std::uint32_t>(total%kClkinCyclesPerConversion);
 for(std::uint32_t i=0;i<n;++i)raiseDrdy();
 return n;
}
void Ads131m08Peripheral::synchronizeFilters() {
 if(resetAsserted_)return;
 clkinPhase_=0U; pendingDrdy_=false; pendingSettling_=false;
 settlingRemaining_=teensy4::kStartupDiscardFrames;
}
void Ads131m08Peripheral::raiseDrdy() {
 ++counters_.conversions;
 const bool settling=settlingRemaining_>0U;
 if(settling)--settlingRemaining_;
 if(transferActive_){transferInvalid_=true;++counters_.drdyOverruns;}
 else if(pendingDrdy_){++counters_.drdyOverruns;}
 if(nextFault_==InjectedFault::SuppressNextDrdy) {
  nextFault_=InjectedFault::None; ++counters_.suppressedDrdy;
  pendingDrdy_=false; pendingSettling_=false; return;
 }
 pendingDrdy_=true; pendingSettling_=settling; ++counters_.drdyPulses;
}
TransferError Ads131m08Peripheral::beginTransfer(const std::array<std::uint8_t,kFrameBytes>& tx) {
 if(resetAsserted_)return TransferError::ResetAsserted;
 if(transferActive_)return TransferError::Busy;
 if(!pendingDrdy_)return TransferError::NoDrdy;
 pendingDrdy_=false; transferActive_=true; transferInvalid_=false;
 activeTx_=tx; activeConversion_=counters_.conversions;
 activeSettling_=pendingSettling_; pendingSettling_=false;
 return TransferError::None;
}
std::array<std::uint8_t,kFrameBytes> Ads131m08Peripheral::makeOutputFrame()const {
 std::array<std::uint8_t,kFrameBytes> f{};
 writeWord24(f,0U,static_cast<std::uint32_t>(responseWord_)<<8U);
 for(std::size_t c=0;c<kChannelCount;++c) {
  const auto sample=(activeConversion_*257U+static_cast<std::uint32_t>(c)*4099U)&0x00FFFFFFU;
  writeWord24(f,c+1U,sample);
 }
 constexpr std::size_t offset=kFrameBytes-kWordBytes;
 const auto crc=crc16Ccitt(f.data(),offset);
 f[offset]=static_cast<std::uint8_t>(crc>>8U);
 f[offset+1U]=static_cast<std::uint8_t>(crc);
 f[offset+2U]=0U;
 return f;
}
void Ads131m08Peripheral::processCommand(const std::array<std::uint8_t,kFrameBytes>& tx) {
 const auto command=static_cast<std::uint16_t>(readWord24(tx,0U)>>8U);
 const auto opcode=static_cast<std::uint8_t>(command>>12U);
 const auto address=static_cast<std::uint8_t>((command>>7U)&0x3FU);
 const auto count=static_cast<std::uint8_t>((command&0x7FU)+1U);
 if(opcode==0x6U && static_cast<std::size_t>(count)<kFrameWords &&
    static_cast<std::size_t>(address)+count<=registers_.size()) {
  for(std::uint8_t i=0;i<count;++i) {
   registers_[static_cast<std::size_t>(address)+i]=
       static_cast<std::uint16_t>(readWord24(tx,static_cast<std::size_t>(i)+1U)>>8U);
  }
  responseWord_=makeWregAck(address,count); return;
 }
 if(opcode==0xAU){responseWord_=registers_[address];return;}
 responseWord_=0U;
}
TransferResult Ads131m08Peripheral::completeTransfer() {
 TransferResult result{};
 if(!transferActive_){result.error=resetAsserted_?TransferError::ResetAsserted:TransferError::Busy;return result;}
 result.conversion=activeConversion_; result.settling=activeSettling_;
 result.rx=makeOutputFrame(); processCommand(activeTx_);
 if(transferInvalid_){result.error=TransferError::InvalidatedByDrdyOverrun;++counters_.invalidatedTransfers;}
 else {
  if(nextFault_==InjectedFault::CorruptOutputCrc){result.rx[kFrameBytes-3U]^=0x01U;nextFault_=InjectedFault::None;}
  else if(nextFault_==InjectedFault::NonzeroCrcPadding){result.rx[kFrameBytes-1U]=0x01U;nextFault_=InjectedFault::None;}
  ++counters_.completedTransfers;
 }
 transferActive_=false; transferInvalid_=false; activeSettling_=false;
 return result;
}
std::uint16_t Ads131m08Peripheral::registerValue(std::uint8_t address)const {
 return registers_[address&0x3FU];
}
}
