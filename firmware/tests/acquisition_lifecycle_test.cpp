#include "ads131m08/acquisition_lifecycle.hpp"
#include "ads131m08/spsc_ring_buffer.hpp"
#include <cstdlib>
#include <iostream>
using namespace midi_pickup::ads131m08;
namespace {void check(bool ok,const char*m){if(!ok){std::cerr<<"FAIL: "<<m<<'\n';std::exit(1);}}}
int main(){
 AcquisitionLifecycle a;
 check(a.phase()==AcquisitionPhase::Disabled,"starts disabled");
 check(a.onDrdy(10U)==DrdyDisposition::Ignored,"ignores DRDY while disabled");
 check(a.arm(),"arms once");check(!a.arm(),"rejects duplicate arm");
 check(a.onDrdy(100U)==DrdyDisposition::Queued,"queues first DRDY");
 check(a.onDrdy(131U)==DrdyDisposition::ReplacedPending,"newest unread conversion replaces pending");
 AcquisitionTicket t{};check(a.claim(132U,t),"claims pending transfer");
 check(t.sequence==0U&&t.drdyTimestampUs==131U,"ticket preserves timestamp and sequence");
 check(a.onDrdy(162U)==DrdyDisposition::InvalidatedInFlight,"DRDY during DMA invalidates frame");
 check(a.complete(t)==TransferCompletion::Invalidated,"overlapped transfer cannot publish");
 check(a.recoveryRequired(),"overrun latches recovery");
 check(a.onDrdy(193U)==DrdyDisposition::IgnoredDuringRecovery,"recovery ignores DRDY");
 check(!a.arm(),"recovery cannot be cleared by rearming");
 check(a.counters().drdyOverruns==2U&&a.counters().invalidatedFrames==1U,"overrun counters");

 AcquisitionLifecycle startFailure;check(startFailure.arm(),"arm start-failure test");
 startFailure.onDrdy(1U);check(startFailure.claim(2U,t),"claim start-failure transfer");
 check(startFailure.dmaStartFailed(t),"failed DMA start recorded");
 check(startFailure.recoveryRequired()&&startFailure.counters().dmaStartFailures==1U,"start failure is fail-closed");
 check(startFailure.complete(t)==TransferCompletion::Stale,"late callback after rejected start ignored");

 AcquisitionLifecycle timeout;check(timeout.arm(),"arm timeout test");
 timeout.onDrdy(0xFFFFFFF0U);check(timeout.claim(0xFFFFFFF8U,t),"claim wraparound timeout ticket");
 check(!timeout.expire(0x00000020U,63U),"timeout not early across micros rollover");
 check(timeout.expire(0x00000038U,63U),"timeout trips at threshold across micros rollover");
 check(timeout.counters().dmaTimeouts==1U&&timeout.recoveryRequired(),"timeout latches recovery");
 check(timeout.complete(t)==TransferCompletion::Stale,"late completion after timeout discarded");

 AcquisitionLifecycle normal;check(normal.arm(),"arm nominal path");
 normal.onDrdy(500U);check(normal.claim(501U,t),"nominal claim");
 check(normal.complete(t)==TransferCompletion::Accepted,"nominal completion accepted");
 check(normal.phase()==AcquisitionPhase::Idle,"returns idle after success");
 normal.disable();check(normal.phase()==AcquisitionPhase::Disabled,"clean disable");
 check(normal.onDrdy(600U)==DrdyDisposition::Ignored,"disabled capture remains gated");
 AcquisitionLifecycle sequence;check(sequence.arm(),"arm sequence test");
 for(std::uint32_t expected=0;expected<3U;++expected){
  sequence.onDrdy(700U+expected);check(sequence.claim(701U+expected,t),"claim sequential frame");
  check(t.sequence==expected,"sequence increments only for claimed transfers");
  check(sequence.complete(t)==TransferCompletion::Accepted,"sequential completion accepted");
 }
 SpscRingBuffer<std::uint32_t,4> queue;
 check(queue.tryPush(0U)&&queue.tryPush(1U)&&queue.tryPush(2U),"queue accepts entries");
 check(!queue.tryPush(3U)&&queue.droppedCount()==1U,"full queue rejects newest and counts pressure");
 std::uint32_t item=99U;
 check(queue.tryPop(item)&&item==0U,"queue pressure preserves oldest entry");
 check(queue.tryPop(item)&&item==1U,"queue pressure preserves FIFO order");
 check(queue.tryPop(item)&&item==2U,"queue pressure preserves final accepted entry");
 std::cout<<"All ADS131M08 acquisition lifecycle tests passed.\n";
}
