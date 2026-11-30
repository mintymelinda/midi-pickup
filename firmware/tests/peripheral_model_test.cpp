#include "ads131m08/peripheral_model.hpp"
#include "ads131m08/frame_decoder.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"
#include <array>
#include <cstdlib>
#include <iostream>
using namespace midi_pickup::ads131m08;
using namespace midi_pickup::ads131m08::model;
namespace {
void check(bool ok,const char* message){if(!ok){std::cerr<<"FAIL: "<<message<<'\\n';std::exit(1);}}
TransferResult transfer(Ads131m08Peripheral& adc,const std::array<std::uint8_t,kFrameBytes>& tx){
 check(adc.beginTransfer(tx)==TransferError::None,"begin SPI frame");
 auto result=adc.completeTransfer();check(static_cast<bool>(result),"complete SPI frame");return result;
}
}
int main(){
 Ads131m08Peripheral adc;
 check(adc.beginTransfer(makeNullFrame())==TransferError::ResetAsserted,"reset holds SPI inactive");
 adc.releaseReset();check(adc.spiReady(),"SPI-ready after reset release");
 check(adc.registerValue(kModeRegisterAddress)==static_cast<std::uint16_t>(kModeRegisterValue|kModeResetMask),"MODE reset flag initially asserted");
 check(adc.advanceClkinCycles(255U)==0U,"no DRDY before 256 CLKIN cycles");
 check(adc.advanceClkinCycles(1U)==1U,"first DRDY at exactly 256 CLKIN cycles");
 check(kSpiTransferClkinCyclesCeil<kClkinCyclesPerConversion,"30-byte SPI wire time fits conversion period");
 check(adc.beginTransfer(makeNullFrame())==TransferError::None,"start nominal wire-time transfer");
 adc.advanceClkinCycles(kSpiTransferClkinCyclesCeil);auto frame=adc.completeTransfer();
 check(static_cast<bool>(frame)&&adc.counters().drdyOverruns==0U,"nominal 15 us transfer completes before next DRDY");
 check(adc.advanceClkinCycles(kClkinCyclesPerConversion-kSpiTransferClkinCyclesCeil)==1U,"next DRDY after remaining period");
 frame=transfer(adc,makeNullFrame());auto decoded=decodeFrame(frame.rx.data(),frame.rx.size(),frame.conversion);
 check(static_cast<bool>(decoded),"model emits valid CRC frame");
 check(decoded.frame.channels[0]==514&&decoded.frame.channels[1]==4613&&decoded.frame.auxiliary==29207,"deterministic eight-channel sample mapping");
 constexpr std::array<std::uint16_t,2> config{{kModeRegisterValue,kClockRegisterValue}};
 const auto wreg=makeWregFrame(kModeRegisterAddress,config);
 adc.advanceClkinCycles(256U);(void)transfer(adc,wreg);
 adc.advanceClkinCycles(256U);frame=transfer(adc,makeNullFrame());
 check(readResponseWord16(frame.rx)==kExpectedModeClockWriteAck,"WREG acknowledgement is pipelined");
 check(adc.registerValue(kModeRegisterAddress)==kModeRegisterValue&&adc.registerValue(kClockRegisterAddress)==kClockRegisterValue,"WREG updates MODE and CLOCK");
 adc.advanceClkinCycles(256U);(void)transfer(adc,makeRregFrame(kModeRegisterAddress));
 adc.advanceClkinCycles(256U);frame=transfer(adc,makeNullFrame());
 check(readResponseWord16(frame.rx)==kModeRegisterValue,"RREG readback is pipelined");
 adc.synchronizeFilters();
 for(std::uint32_t i=0;i<teensy4::kStartupDiscardFrames;++i){adc.advanceClkinCycles(256U);frame=transfer(adc,makeNullFrame());check(frame.settling,"four post-SYNC frames marked settling");}
 check(adc.settlingFramesRemaining()==0U,"four settling frames clear gate");
 adc.advanceClkinCycles(256U);frame=transfer(adc,makeNullFrame());check(!frame.settling,"fifth post-SYNC frame eligible");
 adc.inject(InjectedFault::CorruptOutputCrc);adc.advanceClkinCycles(256U);frame=transfer(adc,makeNullFrame());
 check(decodeFrame(frame.rx.data(),frame.rx.size(),frame.conversion).error==DecodeError::OutputCrcMismatch,"production decoder rejects bad CRC");
 adc.inject(InjectedFault::NonzeroCrcPadding);adc.advanceClkinCycles(256U);frame=transfer(adc,makeNullFrame());
 check(decodeFrame(frame.rx.data(),frame.rx.size(),frame.conversion).error==DecodeError::OutputCrcPadding,"production decoder rejects bad padding");
 adc.inject(InjectedFault::SuppressNextDrdy);
 check(adc.advanceClkinCycles(256U)==1U&&adc.pendingDrdyCount()==0U&&adc.counters().suppressedDrdy==1U,"missing DRDY pulse fault");
 check(adc.beginTransfer(makeNullFrame())==TransferError::NoDrdy,"no SPI transfer without DRDY");
 adc.advanceClkinCycles(256U);check(adc.beginTransfer(makeNullFrame())==TransferError::None,"next DRDY restores transfer");(void)adc.completeTransfer();
 adc.advanceClkinCycles(256U);check(adc.beginTransfer(makeNullFrame())==TransferError::None,"start delayed transfer");
 adc.advanceClkinCycles(256U);frame=adc.completeTransfer();
 check(frame.error==TransferError::InvalidatedByDrdyOverrun,"DRDY during active DMA invalidates frame");
 check(adc.counters().drdyOverruns==1U&&adc.counters().invalidatedTransfers==1U,"overrun and invalidation counters");
 adc.advanceClkinCycles(512U);
 check(adc.pendingDrdyCount()==1U&&adc.counters().drdyOverruns==3U,"unread DRDY is replaced and counted");
 const auto before=adc.counters().conversions;adc.assertReset();
 check(!adc.spiReady()&&adc.pendingDrdyCount()==0U,"reset clears pending acquisition state");
 check(adc.advanceClkinCycles(256U)==0U,"no conversions during reset");
 adc.releaseReset();check(adc.registerValue(kModeRegisterAddress)==static_cast<std::uint16_t>(kModeRegisterValue|kModeResetMask),"reset restores MODE reset status");
 check(adc.counters().conversions>=before,"conversion counter monotonic across reset");
 std::cout<<"All deterministic ADS131M08 peripheral-model tests passed.\\n";
}
