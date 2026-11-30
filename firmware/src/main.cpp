#include <Arduino.h>

#include "ads131m08/teensy4_mclk.hpp"
#include "ads131m08/teensy4_mclk_plan.hpp"

using midi_pickup::ads131m08::teensy4::MclkStartResult;
using midi_pickup::ads131m08::teensy4::mclkStartResultName;
using midi_pickup::ads131m08::teensy4::startMclk1;

void setup() {
    Serial.begin(115200);

    // Keep the converter inactive until SPI, register setup, and DRDY service exist.
    pinMode(midi_pickup::ads131m08::teensy4::kAdcResetPin, OUTPUT);
    digitalWrite(midi_pickup::ads131m08::teensy4::kAdcResetPin, LOW);
    pinMode(midi_pickup::ads131m08::teensy4::kAdcChipSelectPin, OUTPUT);
    digitalWrite(midi_pickup::ads131m08::teensy4::kAdcChipSelectPin, HIGH);
    pinMode(midi_pickup::ads131m08::teensy4::kAdcDrdyPin, INPUT);

    const MclkStartResult result = startMclk1();
    Serial.print("ADS131M08 MCLK1: ");
    Serial.println(mclkStartResultName(result));
}

void loop() {
    delay(1000);
}
