#include <Arduino.h>

// Compile-only Teensy 4.1 shell. Hardware pin assignments, ADC clock,
// DRDY polarity, SPI mode, register sequence, and CRC mode remain open in
// the Rev A schematic. Do not clock an unconfigured converter.
void setup() { Serial.begin(115200); }
void loop() { delay(1000); }
