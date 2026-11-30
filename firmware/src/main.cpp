#include <Arduino.h>

#include "ads131m08/teensy4_mclk.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"
#include "ads131m08/teensy4_spi_dma.hpp"

using midi_pickup::ads131m08::teensy4::MclkStartResult;
using midi_pickup::ads131m08::teensy4::mclkStartResultName;
using midi_pickup::ads131m08::teensy4::startMclk1;
using midi_pickup::ads131m08::teensy4::SpiDmaStartResult;
using midi_pickup::ads131m08::teensy4::spiDmaStartResultName;
using midi_pickup::ads131m08::teensy4::startSpiDma;
using midi_pickup::ads131m08::teensy4::serviceSpiDma;
using midi_pickup::ads131m08::teensy4::tryPopSampleFrame;

void setup() {
    Serial.begin(115200);

    // Keep the converter inactive until SPI, register setup, and DRDY service exist.
    digitalWrite(midi_pickup::ads131m08::teensy4::kAdcResetPin, LOW);
    pinMode(midi_pickup::ads131m08::teensy4::kAdcResetPin, OUTPUT);
    digitalWrite(midi_pickup::ads131m08::teensy4::kAdcChipSelectPin, HIGH);
    pinMode(midi_pickup::ads131m08::teensy4::kAdcChipSelectPin, OUTPUT);
    pinMode(midi_pickup::ads131m08::teensy4::kAdcDrdyPin, INPUT);

    const MclkStartResult result = startMclk1();
    Serial.print("ADS131M08 MCLK1: ");
    Serial.println(mclkStartResultName(result));
    if (result == MclkStartResult::Ready) {
        const SpiDmaStartResult spiResult = startSpiDma();
        Serial.print("ADS131M08 SPI0 DMA: ");
        Serial.println(spiDmaStartResultName(spiResult));
    }
}

void loop() {
    serviceSpiDma();
    midi_pickup::ads131m08::SampleFrame frame{};
    std::uint32_t drdyTimestampUs = 0;
    while (tryPopSampleFrame(frame, &drdyTimestampUs)) {
        // The pitch-tracker task will consume decoded frames in the next stage.
        (void)drdyTimestampUs;
    }
    yield();
}
