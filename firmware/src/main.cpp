#include <Arduino.h>

#include "ads131m08/teensy4_mclk.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"
#include "ads131m08/teensy4_spi_dma.hpp"

using midi_pickup::ads131m08::teensy4::MclkStartResult;
using midi_pickup::ads131m08::teensy4::mclkStartResultName;
using midi_pickup::ads131m08::teensy4::startMclk1;
using midi_pickup::ads131m08::teensy4::AdcStartupResult;
using midi_pickup::ads131m08::teensy4::adcStartupResultName;
using midi_pickup::ads131m08::teensy4::configureAndStartAdc;
using midi_pickup::ads131m08::teensy4::SpiDmaStartResult;
using midi_pickup::ads131m08::teensy4::spiDmaStartResultName;
using midi_pickup::ads131m08::teensy4::startSpiDma;
using midi_pickup::ads131m08::teensy4::serviceSpiDma;
using midi_pickup::ads131m08::teensy4::tryPopSampleFrame;

void setup() {
    // R215/R216 pull both selectors high during reset. Drive the same safe
    // calibration/existing-path state before starting ADC clocks or SPI.
    digitalWrite(midi_pickup::ads131m08::teensy4::kAuxSourceSelectPin, HIGH);
    pinMode(midi_pickup::ads131m08::teensy4::kAuxSourceSelectPin, OUTPUT);
    digitalWrite(midi_pickup::ads131m08::teensy4::kAuxAmbientSelectPin, HIGH);
    pinMode(midi_pickup::ads131m08::teensy4::kAuxAmbientSelectPin, OUTPUT);

    Serial.begin(115200);

    // Hold RESET low while clocks and the SPI DMA engine are initialized.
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
        if (spiResult == SpiDmaStartResult::Ready) {
            const AdcStartupResult adcResult = configureAndStartAdc();
            Serial.print("ADS131M08 startup: ");
            Serial.println(adcStartupResultName(adcResult));
        }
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
