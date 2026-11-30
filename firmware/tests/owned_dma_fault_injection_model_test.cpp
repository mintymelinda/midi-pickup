#include <array>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <iostream>

namespace {
struct DmaFaultHarnessModel {
    bool txActive=false, rxActive=false, txWillQuiesce=true, rxWillQuiesce=true;
    bool irqEnabled=true, irqPending=false, requests=true, descriptorsReady=true;
    bool csHigh=true, adcResetLow=true, bufferLeaseHeld=false;
    std::uint32_t generation=0, validCompletions=0, discardedSettlingFrames=0;
    std::uint16_t mode=0, clock=0;
    std::array<std::uint8_t,64> tx{}, rx{};

    bool abort() {
        irqEnabled=false; requests=false;
        if(txActive && txWillQuiesce) txActive=false;
        if(rxActive && rxWillQuiesce) rxActive=false;
        if(txActive || rxActive) return false;
        irqPending=false; descriptorsReady=true; irqEnabled=true; csHigh=true;
        bufferLeaseHeld=false; ++generation; return true;
    }
    bool restartAdc() {
        adcResetLow=true; csHigh=true; mode=0; clock=0; adcResetLow=false;
        mode=0x0110; clock=0xFF82;
        if(mode!=0x0110 || clock!=0xFF82) return false;
        discardedSettlingFrames=4; return true;
    }
};

void testIndependentActiveChannels() {
    DmaFaultHarnessModel tx; tx.txActive=true; tx.bufferLeaseHeld=true;
    assert(tx.abort() && !tx.txActive && !tx.bufferLeaseHeld);
    DmaFaultHarnessModel rx; rx.rxActive=true; rx.bufferLeaseHeld=true;
    assert(rx.abort() && !rx.rxActive && !rx.bufferLeaseHeld);
}
void testUnquiescedChannelRetainsLease() {
    DmaFaultHarnessModel m; m.txActive=true; m.rxActive=true; m.rxWillQuiesce=false;
    m.bufferLeaseHeld=true; assert(!m.abort()); assert(m.rxActive && m.bufferLeaseHeld);
    assert(!m.irqEnabled);
}
void testLateAndPendingInterrupts() {
    DmaFaultHarnessModel m; m.irqPending=true; assert(m.abort()); assert(!m.irqPending);
    m.irqPending=true;
    if(m.irqEnabled && m.bufferLeaseHeld) ++m.validCompletions;
    assert(m.validCompletions==0);
}
void testRepeatedRecoveryCycles() {
    DmaFaultHarnessModel m;
    for(std::uint32_t i=0;i<10000;++i) {
        m.txActive=(i%3U)!=1U; m.rxActive=(i%3U)!=0U;
        m.irqPending=(i%5U)==0U; m.bufferLeaseHeld=true;
        assert(m.abort()); assert(m.generation==i+1U);
        assert(m.descriptorsReady && m.irqEnabled && m.csHigh && !m.bufferLeaseHeld);
    }
}
void testCanariesAndAdcRestart() {
    DmaFaultHarnessModel m; m.tx.fill(0xA7); m.rx.fill(0xA7);
    for(std::size_t i=0;i<30;++i) m.rx[i]=static_cast<std::uint8_t>(i);
    assert(m.rx[30]==0xA7 && m.rx[31]==0xA7 && m.rx[32]==0xA7);
    assert(m.tx[0]==0xA7); assert(m.abort()); assert(m.restartAdc());
    assert(!m.adcResetLow && m.mode==0x0110 && m.clock==0xFF82);
    assert(m.discardedSettlingFrames==4);
}
}
int main() {
    testIndependentActiveChannels(); testUnquiescedChannelRetainsLease();
    testLateAndPendingInterrupts(); testRepeatedRecoveryCycles(); testCanariesAndAdcRestart();
    std::cout<<"Fault-injection scenario model passed (not hardware validation).\\n";
}
