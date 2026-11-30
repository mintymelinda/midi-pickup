#include "ads131m08/ads131m08_registers.hpp"
#include "ads131m08/auxiliary_input.hpp"
#include "ads131m08/frame_decoder.hpp"
#include "ads131m08/spsc_ring_buffer.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"
#include "ads131m08/teensy4_spi_dma.hpp"
#include "ads131m08/teensy4_spi_dma_plan.hpp"

#include <array>
#include <cstdint>
#include <cstdlib>
#include <iostream>

using namespace midi_pickup::ads131m08;

static void check(bool ok, const char* message) {
    if (!ok) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}

static void word(std::array<std::uint8_t, kFrameBytes>& b, std::size_t i, std::uint32_t v) {
    const auto o = i * 3U;
    b[o] = static_cast<std::uint8_t>(v >> 16U);
    b[o + 1U] = static_cast<std::uint8_t>(v >> 8U);
    b[o + 2U] = static_cast<std::uint8_t>(v);
}

int main() {
    using namespace midi_pickup::ads131m08::teensy4;
    check(kPll4Hz == 688128000ULL, "PLL4 exact output frequency");
    check(kSai1Divider == 84U, "SAI1 divider");
    check(kMclkHz == 8192000ULL, "ADC MCLK1 exact nominal frequency");
    check(kMclkPin == 23U && kMclkPinMux == 3U, "MCLK1 pin mux");
    check(kAdcResetPin == 3U && kAdcChipSelectPin == 10U && kAdcDrdyPin == 2U,
          "Teensy 4.0 ADC control pin plan");
    check(kSpiClockHz == 16000000U && kSpiModeNumber == 1U,
          "ADS131M08 SPI0 mode-1 starting clock");
    check(kSpiFrameBytes == 30U && kDmaBufferBytes == 32U,
          "ADS131M08 DMA frame/cache-line sizing");
    check(kQueueStorageSlots == 8U && kQueueUsableFrames == 7U,
          "raw DMA frame queue capacity");
    check(kQueueStallToleranceUs == 218.75,
          "raw DMA queue stall tolerance at 32 kSPS");
    check(kSinc3SettlingClkinCycles == 856U && kClkinCyclesPerDataFrame == 256U &&
              kStartupDiscardFrames == 4U,
          "discard enough complete frames for TI OSR-128 sinc3 settling");
    check(kNullCommandWord == 0U && kTxFillByte == 0U,
          "NULL command and zero-filled SPI transmit frame");
    check(kModeRegisterAddress == 0x02U && kClockRegisterAddress == 0x03U,
          "MODE and CLOCK register addresses");
    check(kModeRegisterValue == 0x0110U && kClockRegisterValue == 0xFF82U,
          "32 kSPS high-resolution external-clock register values");
    check(makeWregCommand(kModeRegisterAddress, 2U) == 0x6101U,
          "two-register WREG command encoding");
    check(makeWregAck(kModeRegisterAddress, 2U) == 0x4101U,
          "two-register WREG acknowledgement encoding");
    check(makeRregCommand(kClockRegisterAddress) == 0xA180U,
          "CLOCK RREG command encoding");
    constexpr std::array<std::uint16_t, 2> registerValues{{0x0110U, 0xFF82U}};
    const auto writeFrame = makeWregFrame(kModeRegisterAddress, registerValues);
    check(readWord24(writeFrame, 0) == 0x610100U &&
              readWord24(writeFrame, 1) == 0x011000U &&
              readWord24(writeFrame, 2) == 0xFF8200U,
          "WREG command and register data are MSB-aligned in 24-bit words");
    const auto readClockFrame = makeRregFrame(kClockRegisterAddress);
    check(readWord24(readClockFrame, 0) == 0xA18000U &&
              readWord24(readClockFrame, 1) == 0U,
          "RREG command includes zero input-CRC placeholder");
    const auto nullFrame = makeNullFrame();
    check(readWord24(nullFrame, 0) == 0U && readWord24(nullFrame, 9) == 0U,
          "NULL capture frame is zero-filled");

    RawAdcFrame rawFrame{};
    rawFrame.bytes[0] = 0x12U;
    rawFrame.sequence = 42U;
    rawFrame.drdyTimestampUs = 123456U;
    SpscRingBuffer<RawAdcFrame, kQueueStorageSlots> rawQueue;
    check(rawQueue.tryPush(rawFrame), "raw frame queue accepts payload");
    RawAdcFrame copiedFrame{};
    check(rawQueue.tryPop(copiedFrame), "raw frame queue returns payload");
    check(copiedFrame.bytes[0] == 0x12U && copiedFrame.sequence == 42U &&
              copiedFrame.drdyTimestampUs == 123456U,
          "raw frame queue preserves bytes and timing metadata");

    constexpr std::array<std::uint8_t, 9> crcCheckVector{{
        '1', '2', '3', '4', '5', '6', '7', '8', '9',
    }};
    check(crc16Ccitt(crcCheckVector.data(), crcCheckVector.size()) == 0x29B1U,
          "CRC-16/CCITT-FALSE known vector");

    std::array<std::uint8_t, kFrameBytes> bytes{};
    word(bytes, 0, 0xA1B2C3U);
    word(bytes, 1, 1U);
    word(bytes, 2, 0x7FFFFFU);
    word(bytes, 3, 0x800000U);
    word(bytes, 4, 0xFFFFFFU);
    word(bytes, 5, 0x123456U);
    word(bytes, 6, 0xFEDCBAU);
    word(bytes, 7, 0x400000U);
    word(bytes, 8, 0xC00000U);
    word(bytes, 9, 0x190300U);

    auto decoded = decodeFrame(bytes.data(), bytes.size(), 42U);
    check(static_cast<bool>(decoded), "valid frame");
    check(decoded.frame.sequence == 42U, "sequence");
    check(decoded.frame.status == 0xA1B2C3U, "raw status");
    check(decoded.frame.channels[0] == 1, "positive sample");
    check(decoded.frame.channels[1] == 8388607, "positive limit");
    check(decoded.frame.channels[2] == -8388608, "negative limit");
    check(decoded.frame.channels[3] == -1, "negative one");
    check(decoded.frame.channels[4] == 0x123456, "channel order");
    check(decoded.frame.channels[5] == -0x12346, "negative middle value");
    check(decoded.frame.channels[6] == 0x400000, "seventh string channel");
    check(decoded.frame.auxiliary == -0x400000, "eighth channel kept separate");
    check(decoded.frame.outputCrcWord == 0x190300U, "validated output CRC word preserved");
    check(validateOutputCrc(bytes.data(), bytes.size()) == OutputCrcError::None,
          "ADS131M08 output CRC validates over response and eight channel words");
    auto corruptData = bytes;
    corruptData[7] ^= 0x01U;
    check(decodeFrame(corruptData.data(), corruptData.size(), 43U).error ==
              DecodeError::OutputCrcMismatch,
          "corrupted channel data rejected by output CRC");
    auto corruptPadding = bytes;
    corruptPadding[kFrameBytes - 1U] = 0x01U;
    check(decodeFrame(corruptPadding.data(), corruptPadding.size(), 44U).error ==
              DecodeError::OutputCrcPadding,
          "nonzero output CRC word padding rejected");
    check(decodeFrame(nullptr, bytes.size(), 0).error == DecodeError::NullInput, "null rejected");
    check(decodeFrame(bytes.data(), kFrameBytes - 1U, 0).error == DecodeError::WrongLength, "short rejected");
    check(decodeFrame(bytes.data(), kFrameBytes + 1U, 0).error == DecodeError::WrongLength, "long rejected");

    AuxiliaryInputSelector selector;
    selector.update(false, false);
    check(selector.mode() == AuxiliaryInputMode::Transition, "startup enters transition");
    check(!selector.acceptsSamples(), "transition samples rejected");
    selector.markSettled();
    check(selector.mode() == AuxiliaryInputMode::Calibration, "unplugged selects calibration");
    check(selector.acceptsSamples(), "calibration samples accepted");

    selector.update(false, false, true);
    check(selector.mode() == AuxiliaryInputMode::Transition, "ambient request enters transition");
    check(!selector.acceptsSamples() && !selector.ambientSelected(), "ambient transition samples rejected");
    selector.markSettled();
    check(selector.mode() == AuxiliaryInputMode::Ambient, "outer sensor average selected");
    check(selector.acceptsSamples() && selector.ambientSelected(), "ambient samples accepted only when settled");
    check(!selector.calibrationSelected() && !selector.witnessSelected(), "ambient mode is exclusive");
    check(!selector.ambientMuxSelectHigh() && selector.calibrationWitnessSelectHigh(), "ambient mux selects ambient against VCM");

    selector.update(true, false, true);
    check(selector.mode() == AuxiliaryInputMode::Transition, "plug insertion enters transition");
    check(!selector.acceptsSamples(), "insertion transient rejected");
    selector.markSettled();
    check(selector.mode() == AuxiliaryInputMode::Witness, "plugged selects witness coil even when ambient requested");
    check(selector.acceptsSamples() && selector.witnessSelected(), "witness samples accepted");
    check(!selector.ambientSelected(), "witness presence overrides ambient request");
    check(selector.ambientMuxSelectHigh() && !selector.calibrationWitnessSelectHigh(), "witness selects existing U4 path");

    selector.update(true, true);
    check(selector.mode() == AuxiliaryInputMode::Fault, "hardware fault overrides source");
    check(!selector.acceptsSamples(), "fault samples rejected");
    selector.update(true, false);
    check(selector.mode() == AuxiliaryInputMode::Transition, "fault recovery re-settles");
    selector.markSettled();
    check(selector.mode() == AuxiliaryInputMode::Witness, "fault recovery restores requested source");

    SpscRingBuffer<SampleFrame, 4> queue;
    check(queue.usableCapacity() == 3, "one slot reserved");
    SampleFrame a{}, b{}, c{}, d{};
    a.sequence = 10; b.sequence = 11; c.sequence = 12; d.sequence = 13;
    check(queue.tryPush(a) && queue.tryPush(b) && queue.tryPush(c), "fill queue");
    check(!queue.tryPush(d) && queue.droppedCount() == 1, "overflow counted");
    SampleFrame out{};
    check(queue.tryPop(out) && out.sequence == 10, "FIFO first");
    check(queue.tryPop(out) && out.sequence == 11, "FIFO second");
    check(queue.tryPush(d), "wrap push");
    check(queue.tryPop(out) && out.sequence == 12, "FIFO third");
    check(queue.tryPop(out) && out.sequence == 13, "FIFO fourth");
    check(!queue.tryPop(out), "empty queue");

    std::cout << "All ADS131M08 host tests passed.\n";
}
