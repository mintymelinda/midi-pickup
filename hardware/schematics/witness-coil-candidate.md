# Witness-coil input — current schematic candidate

**Circuit role:** An independent auxiliary performance observation intended to capture secondary instrument activity such as pick attack and tapping. It is not an eighth string-pitch channel. Do not use it as an interference-cancellation reference without measured evidence that its response distinguishes wanted string activity from environmental interference.

**Status:** Candidate topology and orderable devices are carried forward from the earlier witness-channel study and are drawn on `witness-coil.kicad_sch`. The earlier ngspice work targeted ADS131M08 channel 8 / AIN7. The current schematic proposes ADS9324 AIN11P/AIN11M, so the old SPICE reports are supporting historical evidence only; they do not validate the current ADS9324 input network.

## 1. Proposed ADC interface

Use ADS9324 channel **AIN11P/AIN11M** as one fully differential auxiliary input:

- `CM_RANGE_AIN11 = 000b`: fully differential input mode.
- `INPUT_RANGE_AIN11 = 000b`: ±5 V differential input range.
- AIN1–AIN9 remain the nine single-ended Hall observations.
- AIN10 remains the separate sensor-rail monitor.
- AIN12–AIN16 remain unassigned.

TI's ADS9324 data sheet identifies these fields in `PGA_CONFIG_AIN11_12`, address `0x0A`. It lists 1 MΩ input impedance at each analog input pin and supports differential input mode. The proposed assignment and register settings must be reflected in acquisition firmware and the machine-readable interface contract before they are treated as released.

Reference: [TI ADS9324 data sheet, SBASB22 (December 2025)](https://www.ti.com/lit/ds/symlink/ads9324.pdf), §7.3 and §8.3.3.

## 2. Candidate parts and package requirements

| Ref. | Qty. | Candidate part | Package / orderable | Function |
|---|---:|---|---|---|
| J501 | 1 | Same Sky SJ2-35894D-SMT-TR | Switched SMT right-angle TRRS jack | Detachable witness module |
| D501–D502 | 2 | TI ESD341DPLR | X2SON, DPL, 2-pin | Low-capacitance ESD device from each witness conductor to AGND |
| U501 | 1 | TI TMUX1136DGSR | DGS, VSSOP-10 | Dual SPDT break-before-make source selector |
| U502 | 1 | TI OPA2320AIDR | SOIC-8 | Buffered and complementary calibration outputs |
| U503 | 1 | TI OPA320AIDBVR | SOT-23-5 | VCM_1V65 unity-gain buffer |
| R/C | as drawn | Standard passives | Values/packages shown on the sheet; tolerance and voltage rating must be completed in the BOM | RC, bias, protection and filtering |

The witness-coil element itself is passive and floating; its turns, area, resistance, inductance, core material, orientation and cable properties remain experimental inputs.

**Footprint status:** standard footprints are assigned to the passives and the two op-amp packages and mux. The custom Same Sky jack footprint and verified ESD341 DPL land pattern have deliberately been left blank rather than pointing to unverified footprint names. Both require manufacturer-land-pattern review and a project-owned KiCad footprint before PCB layout.

## 3. TRRS connector and module wiring

This is a project-specific sensor connector, **not a consumer headset pinout**. Mark the user-facing connector `AUX SENSOR — NOT AUDIO`.

| Contact | Jack pad | Net | Treatment |
|---|---:|---|---|
| Tip | 2 | WITNESS_P | First floating coil lead |
| Ring 1 | 3 | WITNESS_N | Second floating coil lead |
| Ring 2 | 4 | MODULE_ID_ADC | 10 kΩ module-identification resistor to Sleeve in the detachable module |
| Sleeve | 1 | SHIELD | Cable shield; single-point bond to AGND through 100 Ω in parallel with 1 nF |
| Tip switch | 10 | NC | Intentionally unconnected until a verified contact-state use is defined |
| Ring-1 switch | 11 | NC | Leave intentionally unconnected |

The D-variant is retained as the selected connector candidate because it has both tip and ring-1 switch contacts. Pad 10 (tip switch) and pad 11 (ring-1 switch) are both left unconnected in this baseline; neither is used as an insertion detector until the exact contact-state behavior is verified against the manufacturer drawing. The module ID resistor is the presence/identity indication. Do not infer a consumer-headset wiring standard.

Protection:
- D501 and D502 are ESD341DPLR, one per witness conductor, on the connector side of the 1 kΩ series resistors. Pin 1 connects to the protected signal; pin 2 connects to AGND when used as an I/O-to-ground protector.
- The coil remains electrically floating; neither coil lead is grounded.
- Sleeve/SHIELD is bonded to AGND at one controlled point through 100 Ω in parallel with 1 nF.
- MODULE_ID_ADC has a 10 kΩ pull-up to IOVDD_3V3 and a 100 nF filter to AGND. The detachable module contains a 10 kΩ ID resistor from Ring 2 to Sleeve. With the module connected, this divider places the input near half the logic rail; without the module, it remains near the pull-up rail. Firmware must define and test the tolerance window before using it as an insertion/presence indicator.

The ESD341 data sheet lists a DPL/X2SON 2-pin package and 0.66 pF typical I/O capacitance. This is a device-level candidate, not proof of system-level ESD immunity. The clamp-current return, connector shield path and IEC system test still need review.

References: [TI ESD341 product information](https://www.ti.com/product/ESD341), [TI ESD341 data sheet](https://www.ti.com/lit/ds/symlink/esd341.pdf), [Same Sky SJ2-35894D-SMT-TR drawing](https://www.sameskydevices.com/product/resource/sj2-35894d-smt-tr.pdf).

## 4. VCM_1V65 bias reference

The Hall paths do not use this reference. The floating witness signal and calibration source use VCM_1V65 to keep the analog path within the selector and amplifier rails.

| Ref. | Value / part | Connection |
|---|---|---|
| R501 / R502 | 10 kΩ / 10 kΩ | IOVDD_3V3 divider to VCM_DIV and AGND |
| C501 / C502 | 10 µF X7R / 100 nF X7R | VCM_DIV to AGND |
| U503 | OPA320AIDBVR | Unity buffer; non-inverting input at VCM_DIV and output feedback to inverting input |
| R503 | 15 Ω | U503 output to VCM_1V65 reservoir |
| C504 | 10 µF X7R | VCM_1V65 to AGND after the isolation resistor |
| C503 | 100 nF X7R | U503 supply bypass |

The feedback is taken before the 15 Ω isolator. VCM_1V65 is a bias reference, not a signal-summing node. Verify buffer startup, stability and reservoir-load behavior against the actual op-amp datasheet and rail corners.

## 5. Calibration source and selector

The calibration source is a bounded, controlled differential stimulus intended to exercise the witness AFE and ADC path. A raw Teensy GPIO or PWM signal must never connect directly to the ADC input.

**PWM reconstruction and driver:**
1. Teensy logical output `CAL_PWM` drives two cascaded 10 kΩ / 10 nF C0G RC sections.
2. A 100 kΩ return biases the final filter node to VCM_1V65 during reset/boot.
3. U502 channel A is a unity buffer: `CAL_P_DRV` follows the filtered PWM node.
4. U502 channel B is an inverting stage referenced to VCM_1V65, with matched 10 kΩ input and feedback resistors: `CAL_N_DRV = 2 × VCM_1V65 − CAL_P_DRV`.
5. Each amplifier output connects to the selector through its own 10 kΩ limiting resistor.
6. Initial differential stimulus target: 0.40 V peak differential (±0.20 V per leg about VCM). Firmware must clamp the command and report the commanded stimulus metadata; the PWM code is not a traceable voltage reference.

**U501 TMUX1136 DGS / VSSOP-10 pin map:**

| Pin | Signal | Net |
|---:|---|---|
| 1 | SEL1 | AUX_SOURCE_SEL |
| 2 | S1A | CAL_P |
| 3 | GND | AGND |
| 4 | S2A | CAL_N |
| 5 | SEL2 | AUX_SOURCE_SEL |
| 6 | D2 | Selected negative output |
| 7 | S2B | WITNESS_N after its 1 kΩ input resistor |
| 8 | VDD | IOVDD_3V3 |
| 9 | S1B | WITNESS_P after its 1 kΩ input resistor |
| 10 | D1 | Selected positive output |

High selects calibration (S1A/S2A); low selects witness (S1B/S2B). SEL1 and SEL2 are tied together. C520 provides local supply bypassing. R540 provides a reset default for AUX_SOURCE_SEL. Confirm the logic polarity and unpowered/default state against the selected TMUX1136 datasheet and the firmware boot-state contract.

## 6. ADS9324 differential input network

After U501, the two output legs use a symmetric differential network:
- R522 and R523 are 1.0 kΩ series resistors.
- C521 is 10 nF C0G/NP0 across AIN11P and AIN11M after the two series resistors.
- R524 and R525 are separate 1.0 MΩ returns from each ADC input node to VCM_1V65.
- Keep the P and M paths matched and symmetric.

**Mandatory re-validation:** ADS9324 has 1 MΩ input impedance at each analog input pin. The previous ADS131M08 witness simulation used a 330 kΩ differential input-load approximation. Do not reuse its calculated corner frequency, settling, transient or headroom results as ADS9324 validation. The updated model must include both ADS9324 1 MΩ input loads, both external 1 MΩ bias returns, TMUX1136 on/off parasitics, ESD capacitance/leakage, cable/source-impedance corners and the AIN11 differential configuration.

## 7. Teensy logical interface

The witness block exports three controller signals. GPIO numbers are intentionally not assigned here.

| Net | Teensy direction | Function |
|---|---|---|
| CAL_PWM | Output | Calibration waveform |
| AUX_SOURCE_SEL | Output | High = calibration; low = witness |
| MODULE_ID_ADC | Input | Resistor-coded module presence / identity indication |

Do not reuse ADS131M08-era GPIO assignments without a fresh budget against ADS9324 CONVST, DRDY, SPI data lanes, reset, USB and the required user-interface I/O. On source changes, stop publishing auxiliary samples, switch the mux, reject samples during analog/ADC settling, then publish only data tagged with the settled source. Invalid ID, unplug, timeout or an analog fault invalidates the auxiliary stream. The witness input never enters the seven-string pitch tracker.

## 8. Previous evidence and required validation

The earlier channel-8 ngspice experiments under `simulations/ngspice/channel8/` studied the selected mux and op-amp candidates, connector-side ESD capacitance/leakage, witness source resistance and cable capacitance. They are useful for component and qualitative-topology review. They targeted the earlier ADS131M08 input network and are not validation of the ADS9324 design.

Before this witness block can be closed:
1. Build an ADS9324-specific ngspice deck with 1 MΩ on each ADC input pin and the proposed AIN11 differential mode/range.
2. Re-run AC, transient, source-impedance, cable-capacitance, mux Ron/leakage/charge-injection and ESD loading corners.
3. Verify VCM startup and output stability with the 15 Ω / 10 µF reservoir and both 1 MΩ external returns.
4. Verify calibration amplitude, PWM carrier rejection, op-amp swing and mux settling across 3.3 V rail corners.
5. Complete ERC, export the netlist and check every signal and power pin as connected or intentionally no-connect.
6. Assign reviewed footprints for all parts; create and dimension-check the Same Sky jack and ESD341 DPL footprints.
7. Complete the Teensy physical GPIO budget and update the machine-readable channel map, acquisition-frame contract and firmware state tests.

Until these gates close, this is a circuit candidate for schematic review, not a fabrication release.


## Electrical review note — selector control routing

The TMUX1136 DGS pin column places SEL1 (pin 1), S1A (pin 2), GND (pin 3), S2A (pin 4) and SEL2 (pin 5) on one vertical edge. SEL1 and SEL2 must be tied by two matching net labels or by a routed path that detours outside the pin column. A straight wire from pin 1 to pin 5 shorts both analog source pins and GND. The active sheet uses matching `AUX_SOURCE_SEL` labels at pins 1 and 5 and leaves pins 2–4 electrically independent.
