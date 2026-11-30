#pragma once
#include <cstdint>
namespace midi_pickup::ads131m08 {
enum class AcquisitionPhase : std::uint8_t { Disabled, Idle, Pending, InFlight, RecoveryRequired };
enum class DrdyDisposition : std::uint8_t { Ignored, Queued, ReplacedPending, InvalidatedInFlight, IgnoredDuringRecovery };
enum class TransferCompletion : std::uint8_t { Accepted, Invalidated, Stale };
struct AcquisitionTicket { std::uint32_t sequence=0,drdyTimestampUs=0,startedAtUs=0; };
struct AcquisitionCounters { std::uint32_t drdyOverruns=0,dmaStartFailures=0,invalidatedFrames=0,completedTransfers=0,dmaTimeouts=0; };
class AcquisitionLifecycle {
public:
 bool arm(){if(phase_!=AcquisitionPhase::Disabled)return false;phase_=AcquisitionPhase::Idle;return true;}
 void disable(){if(phase_==AcquisitionPhase::InFlight){latchRecovery();return;}if(phase_!=AcquisitionPhase::RecoveryRequired)phase_=AcquisitionPhase::Disabled;}
 DrdyDisposition onDrdy(std::uint32_t ts){
  switch(phase_){
   case AcquisitionPhase::Disabled:return DrdyDisposition::Ignored;
   case AcquisitionPhase::RecoveryRequired:return DrdyDisposition::IgnoredDuringRecovery;
   case AcquisitionPhase::Idle:pendingTimestampUs_=ts;phase_=AcquisitionPhase::Pending;return DrdyDisposition::Queued;
   case AcquisitionPhase::Pending:pendingTimestampUs_=ts;++counters_.drdyOverruns;return DrdyDisposition::ReplacedPending;
   case AcquisitionPhase::InFlight:activeInvalid_=true;++counters_.drdyOverruns;return DrdyDisposition::InvalidatedInFlight;
  }return DrdyDisposition::Ignored;
 }
 bool claim(std::uint32_t now,AcquisitionTicket& ticket){
  if(phase_!=AcquisitionPhase::Pending)return false;
  ticket={nextSequence_++,pendingTimestampUs_,now};activeTicket_=ticket;activeInvalid_=false;phase_=AcquisitionPhase::InFlight;return true;
 }
 bool dmaStartFailed(const AcquisitionTicket&t){if(phase_!=AcquisitionPhase::InFlight||!same(t,activeTicket_))return false;++counters_.dmaStartFailures;latchRecovery();return true;}
 TransferCompletion complete(const AcquisitionTicket&t){
  if(phase_!=AcquisitionPhase::InFlight||!same(t,activeTicket_))return TransferCompletion::Stale;
  if(activeInvalid_){++counters_.invalidatedFrames;latchRecovery();return TransferCompletion::Invalidated;}
  ++counters_.completedTransfers;phase_=AcquisitionPhase::Idle;return TransferCompletion::Accepted;
 }
 bool expire(std::uint32_t now,std::uint32_t timeout){
  if(phase_!=AcquisitionPhase::InFlight||static_cast<std::uint32_t>(now-activeTicket_.startedAtUs)<timeout)return false;
  ++counters_.dmaTimeouts;latchRecovery();return true;
 }
 void latchRecovery(){phase_=AcquisitionPhase::RecoveryRequired;activeInvalid_=true;}
 AcquisitionPhase phase()const{return phase_;}
 bool recoveryRequired()const{return phase_==AcquisitionPhase::RecoveryRequired;}
 const AcquisitionCounters& counters()const{return counters_;}
private:
 static bool same(const AcquisitionTicket&a,const AcquisitionTicket&b){return a.sequence==b.sequence&&a.drdyTimestampUs==b.drdyTimestampUs&&a.startedAtUs==b.startedAtUs;}
 AcquisitionPhase phase_=AcquisitionPhase::Disabled;
 AcquisitionTicket activeTicket_{};
 std::uint32_t pendingTimestampUs_=0,nextSequence_=0;
 bool activeInvalid_=false;
 AcquisitionCounters counters_{};
};
}
