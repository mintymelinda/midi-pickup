# Witness-coil input — current schematic candidate

**Role:** Independent auxiliary performance observation. The witness coil is intended to capture secondary sounds from the instrument, including pick attack and tapping. It is not an eighth string-pitch channel and must not be used as an interference-cancellation reference without measured evidence that its response distinguishes wanted string activity from environmental interference.

**Status:** Candidate topology and orderable devices are carried forward from the previous channel-8 SPICE work. The previous implementation targeted ADS131M08 AIN7; this sheet moves the interface to the ADS9324 and therefore requires a new input-load and differential-range co-validation. The old SPICE report is evidence for the old ADS131M08 network only.

## 1. Proposed ADC interface

Use ADS9324 channel **AIN11P/AIN11M** as one fully differential auxiliary input. This is the first unused channel after the nine Hall observations and AIN10 sensor-rail monitor. Configure AIN11 independently as differential, ±5 V:

- `CM_RANGE_AIN11 = 000b`: differential input.
- `INPUT_RANGE_AIN11 = 000b`: ±5 V input range.
- AIN1–AIN10 remain the existing single-ended Hall/monitor allocation.
- AIN12–AIN16 remain unassigned.

TI documents per-channel selection of single-ended/differential input type and range, with ±12.5 V maximum common-mode capability in differential mode. The ADS9324 presents a 1 MΩ input resistance at each positive and negative input pin. The proposed AIN11 allocation must be reflected in the machine-readable interface contract and acquisition firmware before it is treated as released.

The selected ADS9324 data sheet is [SBASB22, December 2025](https://www.ti.com/lit/ds/symlink/ads9324.pdf), especially §7.3.3–7.3.4 and the PGA_CONFIG_AIN11_12 register description.

## 2. Candidate BOM and packages

| Ref. | Quantity | Candidate part | Package / orderable | Function |
|---|---:|---|---|---|
| J501 | 1 | Same Sky SJ2-35894D-SMT-TR | SMT right-angle TRRS jack, switched tip and ring-1 contacts | Detachable witness module |
| D501–D502 | 2 | TI ESD341DPLR | X2SON/DPL, 2-pin | One low-capacitance ESD device per witness conductor |
| U501 | 1 | TI TMUX1136 | DGS, 10-pin VSSOP; candidate orderable TMUX1136DGSR | Dual SPDT break-before-make source selection |
| U502 | 1 | TI OPA2320AIDR | SOIC-8 | Buffered and complementary calibration outputs |
| U503 | 1 | TI OPA320AIDBVR | SOT-23-5 | VCM_1V65 unity-gain buffer |
| R/C | as shown | Standard passives | Package/tolerance/voltage rating to be entered in the circuit BOM | RC reconstruction, bias, protection and filtering |

No physical witness-coil part is selected. The coil remains passive and floating; its turns, area, resistance, inductance, core material, orientation and cable properties are experimental inputs.

## 3. TRRS connector and module

This is a project-specific sensor connector, **not** a consumer headset pinout. Label it `AUX SENSOR — NOT AUDIO`.

| Connector contact | Physical jack pad | Net | Treatment |
|---|---:|---|---|
| Tip | 2 | WITNESS_P | First floating coil lead |
| Ring 1 | 3 | WITNESS_N | Second floating coil lead |
| Ring 2 | 4 | MODULE_ID | 10 kΩ passive identification resistor to Sleeve in the detachable module |
| Sleeve | 1 | SHIELD | Cable shield; controlled single-point bond to AGND |
| Tip switch | 10 | JACK_DETECT_N | Independent normally-closed insertion contact; active low with plug inserted |
| Ring-1 switch | 11 | NC | Leave unconnected |

The Same Sky D-variant is required because it provides the independent tip and ring-1 switch contacts. Do not substitute the B variant.

Protection and detection candidates:

- D501 and D502 are ESD341DPLR, one per witness conductor, connector-side of the 1 kΩ series resistors. Pin 1 is the protected signal and pin 2 is AGND.
- The witness pair remains electrically floating; neither coil lead is grounded.
- Bond Sleeve/SHIELD to AGND at one controlled point through 100 Ω in parallel with 1 nF. This is a provisional shield/ID return, not a general chassis-ground policy.
- MODULE_ID has a 10 kΩ pull-up to +3V3_A and a 100 nF filter capacitor to AGND. The detachable module contains a 10 kΩ ID resistor from Ring 2 to Sleeve.
- JACK_DETECT_N has a 10 kΩ pull-up to +3V3_A and 100 nF to AGND. Use the mechanical contact as the insertion detector; MODULE_ID is a second validity check, not the sole detector.

The candidate ESD341 has 0.66 pF typical capacitance and ±3.6 V working voltage. This is not a claim of IEC 61000-4-2 system-level protection; the clamp-current path, connector return and sustained-overvoltage limits still require review.

## 4. VCM_1V65 bias reference

The single-ended Hall paths do not use VCM. The witness path needs a common-mode bias so its floating coil and calibration signals stay inside the TMUX1136 supply rails.

Carry forward the prior bias-buffer candidate as a dedicated witness-sheet subcircuit:

| Ref. family | Value / part | Connection |
|---|---|---|
| R_VCM_TOP / R_VCM_BOT | 10 kΩ / 10 kΩ | +3V3_A divider to VCM_DIV and AGND |
| C_VCM_DIV1 / C_VCM_DIV2 | 10 µF X7R / 100 nF X7R | VCM_DIV to AGND |
| U503 | OPA320AIDBVR | Unity buffer; non-inverting input at VCM_DIV, output feedback to inverting input |
| R_VCM_ISO | 15 Ω | U503 output to VCM_1V65 reservoir |
| C_VCM_OUT | 10 µF X7R | VCM_1V65 to AGND, after the isolation resistor |
| C_VCM_OPA | 100 nF X7R | U503 supply bypass |

The 15 Ω resistor isolates the OPA320 output from the 10 µF reservoir. The feedback connection is taken before the isolation resistor. The VCM network is a bias reference, not a signal-summing node.

## 5. Calibration source and selector

The calibration input is a controlled, bounded differential signal used to exercise the same witness AFE and ADC path. A raw GPIO or PWM signal must never connect directly to the ADC.

**PWM reconstruction and driver:**

1. Teensy logical output `CAL_PWM` drives two cascaded 10 kΩ / 10 nF RC sections.
2. A 100 kΩ resistor returns the final filter node to VCM_1V65 during reset/boot.
3. U502 channel A is a unity buffer: `CAL_P` is driven from the filtered PWM node.
4. U502 channel B is an inverting stage referenced to VCM_1V65, with matched 10 kΩ input and feedback resistors: `CAL_N = 2 × VCM_1V65 − CAL_P`.
5. Each op-amp output connects to the selector through its own 10 kΩ current-limiting resistor.
6. Initial differential stimulus target is 0.40 V peak differential (±0.20 V per leg about VCM). Firmware must clamp its command and report known stimulus metadata. The PWM code is not a traceable voltage reference.

**U501 TMUX1136 pin mapping (DGS VSSOP-10):**

| Pin | Function | Net |
|---:|---|---|
| 1 | SEL1 | AUX_SOURCE_SEL |
| 2 | S1A | CAL_P through 10 kΩ limiter |
| 3 | GND | AGND |
| 4 | S2A | CAL_N through 10 kΩ limiter |
| 5 | SEL2 | AUX_SOURCE_SEL |
| 6 | D2 | Selected negative output |
| 7 | S2B | WITNESS_N through 1 kΩ input resistor |
| 8 | VDD | +3V3_A |
| 9 | S1B | WITNESS_P through 1 kΩ input resistor |
| 10 | D1 | Selected positive output |

High selects calibration (S1A/S2A); low selects witness (S1B/S2B). SEL1 and SEL2 are tied together. Add 100 nF local bypassing from VDD to AGND. The device is break-before-make, but its nanosecond-scale switch timing is not the full analog settling interval.

**OPA2320AIDR SOIC-8 pin map:** 1 OUTA, 2 INA−, 3 INA+, 4 V−/AGND, 5 INB+, 6 INB−, 7 OUTB, 8 V+/+3V3_A. Keep the two amplifier circuits electrically separate except for the intended VCM reference and CAL_P-to-inverter connection.

## 6. ADS9324 differential input network

After U501, use a symmetric differential network:

- D1 and D2 each feed a 1.0 kΩ series resistor to AIN11P and AIN11M respectively.
- A 10 nF C0G/NP0 capacitor connects between AIN11P and AIN11M after the two series resistors.
- Each post-resistor ADC input node has its own 1.0 MΩ return to VCM_1V65.
- Preserve matched component values and a symmetric signal path on both legs.

**Important re-validation:** the ADS9324 has 1 MΩ input resistance on each AIN11 input pin. The prior ADS131M08 study used a 330 kΩ differential input-load approximation. Do not reuse its calculated corner frequencies, transient settling or headroom results as ADS9324 validation. The updated SPICE model must include both ADS9324 1 MΩ pin loads, the two 1 MΩ external bias returns, TMUX1136 on/off parasitics, ESD capacitance/leakage, cable/source-impedance corners, and the exact AIN11 differential configuration. It must report assumptions separately from datasheet limits.

## 7. Teensy logical interface

The witness block exports four logical controller signals:

| Net | Direction at Teensy | Function |
|---|---|---|
| CAL_PWM | Output | Calibration waveform |
| AUX_SOURCE_SEL | Output | High = calibration, low = witness |
| JACK_DETECT_N | Input | Independent insertion detect, active low |
| MODULE_ID_ADC | Input | Resistor-coded module validity |

Do not reuse the old ADS131M08-era Teensy GPIO assignments without a fresh pin-budget check against the ADS9324 CONVST, DRDY, SPI, four data lanes, reset, USB and any OLED/encoder I/O. Physical GPIO numbers are intentionally not specified in this candidate.

The state contract is Calibration, Witness, Transition and Fault. On a source change, stop publishing auxiliary samples, switch the mux, reject samples during analog/ADC settling, then publish only samples tagged with the settled source. Plug detection and module ID must agree before entering Witness. An invalid ID, unplug, timeout or analog fault invalidates the auxiliary stream. The witness sample never enters the seven-string pitch tracker.

## 8. Existing evidence and the next required validation

The earlier channel-8 ngspice work is retained under `simulations/ngspice/channel8/`. It studied the old ADS131M08 network, including the TMUX1136, OPA2320, connector-side ESD capacitance/leakage, witness source resistance and cable capacitance. That evidence is useful for the selected candidate parts and the qualitative topology, but it is not validation of the ADS9324 network.

Before the witness schematic is considered closed:

1. Create an ADS9324-specific ngspice deck with 1 MΩ per input pin and the differential AIN11 range/common-mode configuration.
2. Re-run AC, transient, source-impedance, cable-capacitance, mux Ron/leakage/charge-injection and ESD loading corners.
3. Verify the VCM buffer startup, output stability with the 15 Ω / 10 µF reservoir and loading from both 1 MΩ input bias paths.
4. Confirm calibration amplitude, PWM carrier rejection and op-amp swing under 3.3 V rail corners.
5. Complete ERC and inspect the exported netlist; confirm every signal and power pin is connected or intentionally no-connect.
6. Assign reviewed package footprints, including a project-owned Same Sky jack footprint checked against the manufacturer land-pattern drawing.
7. Confirm the Teensy GPIO allocation and update the acquisition-frame and auxiliary-source state tests.

Until these gates close, the circuit is a schematic candidate for review, not a released fabrication package.
