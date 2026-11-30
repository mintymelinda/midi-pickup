# Design Note 016 — Nine-sensor ambient reference and three-source AIN7

**Status:** Rev A CAD implementation increment  
**Supersedes:** the seven-sensor-only strip interpretation and the two-source-only AIN7 source description in Design Note 005. The calibration and witness circuits themselves are retained.

## 1. Sensor geometry and channel assignment

The pickup uses **nine physical DRV5055A2 Hall sensors** at a fixed 10.2 mm centre pitch. The sensor row is centred in the 95.55 × 20 mm pickup-sized reference outline.

| Position | Reference | X centre (mm) | Function | Electrical net |
|---:|---|---:|---|---|
| 1 | U_H1 | 6.975 | Left outer ambient/reference | HALL_AMB_L |
| 2 | U_H2 | 17.175 | High E | HALL_HE |
| 3 | U_H3 | 27.375 | B | HALL_B |
| 4 | U_H4 | 37.575 | G | HALL_G |
| 5 | U_H5 | 47.775 | D | HALL_D |
| 6 | U_H6 | 57.975 | A | HALL_A |
| 7 | U_H7 | 68.175 | Low E | HALL_LE |
| 8 | U_H8 | 78.375 | Low B | HALL_LB |
| 9 | U_H9 | 88.575 | Right outer ambient/reference | HALL_AMB_R |

The middle seven sensors span 61.2 mm and remain seven independent string channels on ADS131M08 AIN0–AIN6. The outer pair lies outside the string path and is not a string channel. All nine packages use the same sensing-face orientation and each has its own 100 nF local supply bypass capacitor.

## 2. Ambient averaging network and strip connector

U_H1 and U_H9 are not directly shorted together. Each output passes through one matched **10 kΩ, 0.1%** resistor (R100 and R101) to the common HALL_AMBIENT node. For equal resistor values:

\[
V_{HALL\_AMBIENT} = (V_{HALL\_AMB\_L} + V_{HALL\_AMB\_R})/2
\]

The two equal resistors present a nominal 5 kΩ Thevenin source resistance. This is a passive arithmetic average; it does not imply that the two sensor outputs are electrically tied together at their low-impedance output pins. The resistor tolerance is specified to limit averaging-ratio error. The average is routed to the controller over J1 pin 17.

The existing 2×10 connector retains seven odd-numbered string outputs on pins 3–15 and interleaved AGND returns. Pin 17 is reassigned from AGND to HALL_AMBIENT. Pins 18, 19, and 20 remain AGND; the other ground returns remain unchanged. Both ends of the connector pinout are updated in CAD and checked.

## 3. Three-source differential AIN7 selector

AIN7 remains a differential measurement pair. Its three mutually exclusive sources are:

1. **Calibration** — existing OPA2320 complementary calibration driver.
2. **Witness** — existing external TRRS witness coil, jack detection, module-ID and ESD protection.
3. **Ambient** — HALL_AMBIENT on AIN7P and the controller's buffered VCM_1V65 on AIN7N.

The existing U4 TMUX1136 remains the first-stage calibration/witness selector and retains its original CAL_SW_P/CAL_SW_N and WITNESS_MUX_P/WITNESS_MUX_N connections. Its differential output is now named AUX_CW_P/AUX_CW_N.

A second dual-pole TMUX1136 (U6) is added after U4:

| U6 pin | Function | Net |
|---:|---|---|
| 1, 5 | Tied selector inputs | AUX_AMBIENT_SEL |
| 2 | S1A, existing calibration/witness positive | AUX_CW_P |
| 4 | S2A, existing calibration/witness negative | AUX_CW_N |
| 9 | S1B, ambient positive | HALL_AMBIENT |
| 7 | S2B, ambient negative reference | VCM_1V65 |
| 10 | D1, selected positive output | AUX_MUX_P |
| 6 | D2, selected negative output | AUX_MUX_N |
| 8 | Supply | +3V3_A |
| 3 | Ground | AGND |

U6's S1A/S2A side preserves the existing U4 differential pair; its S1B/S2B side selects the ambient average against VCM_1V65. U6's D1/D2 outputs feed the existing matched 1 kΩ series legs (R200/R201), 1 MΩ VCM bias resistors (R202/R203), and 10 nF C0G differential capacitor (C200) to ADS131M08 AIN7P/AIN7N. C208 adds local 100 nF U6 supply decoupling. The existing U4 and U6 TMUX1136 devices are powered from +3V3_A and use break-before-make switching. R215 (10 kΩ) pulls AUX_SOURCE_SEL up to +3V3_A; R216 (10 kΩ) pulls AUX_AMBIENT_SEL up to +3V3_A. Both controls therefore default high during MCU reset: U4 selects calibration and U6 keeps the existing U4 path selected. Firmware actively drives both high before starting ADC clocks/SPI, then may drive U6 low only for a requested, settled Ambient mode.

The selection levels are:

| Mode | AUX_AMBIENT_SEL (U6) | AUX_SOURCE_SEL (U4) | AIN7 source |
|---|---:|---:|---|
| Ambient | Low | High / calibration-safe | HALL_AMBIENT − VCM_1V65 |
| Calibration | High | High | OPA2320 differential calibration |
| Witness | High | Low | External witness coil |

Thus AUX_AMBIENT_SEL is active-low for ambient selection. U4 remains responsible only for calibration versus witness. During Transition or Fault, firmware must reject samples and drive the muxes to the safe non-ambient/calibration selection state before allowing a settled source to be published.

## 4. MCU control and firmware state

The new selector control uses the otherwise spare Teensy 4.0 pin 14/A0 on controller connector J3 pin 13. Existing AUX_SOURCE_SEL remains Teensy pin 17 on J3 pin 10. No ADC SPI, DRDY, RESET, or MCLK assignments change.

The host-side auxiliary input state model adds Ambient. A detected witness module takes priority over an ambient request; absent a witness, the requested mode is Ambient or Calibration. Every mode change enters Transition and rejects samples until the caller marks the analog path settled. The selector exposes the required GPIO levels: AUX_AMBIENT_SEL is low only in settled Ambient mode; AUX_SOURCE_SEL is low only in settled Witness mode. Fault and Transition default both selects high.

## 5. Preserved functionality and verification boundary

The following existing features remain present and must not be removed to accommodate the ambient sensors:

- Seven independent string channels AIN0–AIN6.
- OPA2320 calibration driver and PWM reconstruction/filter network.
- U4 calibration/witness selector and the complete TRRS witness interface.
- Module-ID and jack-detect circuits.
- Both ESD341 witness-line protection devices.
- AIN7 differential series/bias/filter network and VCM_1V65 reference.

CAD netlist invariants enforce the seven string channels, J1 pin 17 ambient signal and remaining ground returns, U4 calibration/witness path, U6 ambient-versus-existing-path selection, VCM negative ambient reference, J3 pin 13 selector GPIO, and AIN7 input network. Hardware tests enforce nine sensor footprints, nine bypass capacitors, the 10.2 mm geometry, outer sensor nets, and the matched resistor average. Firmware tests enforce Ambient/Calibration/Witness exclusivity, transition sample rejection, active-low ambient selection, and witness priority.

This CAD increment is not a fabrication release. The boards remain unrouted placement studies. The 10.2 mm mechanical pitch and humbucker mounting reference still require confirmation against the actual instrument. The ambient sensors' magnetic-field exposure, sensor-to-sensor matching, temperature and supply drift, ADC loading, settling time, and useful witness/reference bandwidth must be checked by simulation and bench measurement before freezing component values or using the ambient channel for compensation.
