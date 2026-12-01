# Design Note 019 — ADS9308V8I backside placement and single-ADC feasibility

**Study date:** 2026-12-01  
**Status:** Placement and datasheet analysis study; not a schematic-complete or fabrication-ready design.  
**Parent architecture:** [Design Note 018](018-pickup-side-adc-architecture.md).  
**Protected baseline:** Rev A nine-sensor strip and controller placements are unchanged. The candidate board is a separate study copy.

## 1. Executive result

A single ADS9308V8I can plausibly replace the current controller-side ADS131M08 and the two-ADS131M08 pickup-side proposal while keeping the pickup as **one two-sided PCB**. This is a migration, not an additional ADC: the final controller revision removes the existing ADS131M08 and its seven-string analog input conditioning, while retaining the TRRS witness jack, ESD, source selection, VCM, and calibration driver. The controller Rev A CAD is not modified in this study.

- Preserve the current 95.55 × 20 mm outline, nine DRV5055A2 Hall sensors, nine local bypass capacitors, 10.2 mm pitch, and mounting holes.
- Put the ADS9308V8I and its local supply/reference components on the underside, below the sensor row.
- Keep the TRRS witness jack, ESD, source selection, and calibration driver on the controller. Carry the controller's conditioned differential witness pair to the pickup-side ADC.
- Replace the current 2×10 analog sensor connector with a compact 2×8, 1.27 mm-pitch digital/power/witness connector.
- Use the ADC's **one-lane SDOUT SPI mode** first. The raw 16-channel × 24-bit payload is 384 clocks; the default diagnostic status field adds overhead whose exact length needs confirmation. Budget 512 clocks conservatively: 25 MHz is the deadline floor (65.54% occupancy), while 40 MHz is the preferred target (40.96%); 80 MHz would be 20.48% if the Teensy and interconnect support it. This avoids multi-lane capture only if the 40 MHz target is validated.
- Use 16-channel simultaneous sampling with OSR=16 and CONVST=512 kHz, producing exactly 32 kSPS. The calculated block-average group delay is 14.65 µs; TI's OSR≥8 conversion-ready expression gives 30.55 µs from the first CONVST in the block to DRDY.

The 64-pin VQFN is 8 × 8 mm, 1 mm maximum package height, with a 5.31 × 5.31 mm exposed pad, 0.4 mm pitch, and 0.7 × 0.2 mm perimeter land pads. It physically fits as a placement candidate in the lower band of the existing board. This is a desk placement result only: enclosure clearance, solder/assembly access, magnetic coupling, and routed signal integrity remain open.

TI currently marks the ADS9308V8I **PREVIEW** and its June 2026 datasheet **ADVANCE INFORMATION**. Do not release a production design around it until TI confirms lifecycle/orderability and the final datasheet is stable.

## 2. Candidate backside placement

The new ads9308v8i-sensor-acquisition-study.kicad_pcb is a separate placement-only copy. The original rev-a-sensor-strip.kicad_pcb and rev-a-controller.kicad_pcb are untouched.

| Ref | Side | X (mm) | Y (mm) | Candidate part / purpose |
|---|---|---:|---:|---|
| U10 | B.Cu | 52.875 | 14.500 | ADS9308V8I, 64-pin 8×8 mm VQFN |
| U11 | B.Cu | 15.000 | 11.500 | TPS7A2018, local 1.8 V ADC analog rail |
| FB1 | B.Cu | 40.000 | 18.500 | 0603 ferrite bead, +5V_USB to filtered +5V_ADC |
| C110–C118 | B.Cu | Around U10 | | AVDD5, AVDD1V8, IOVDD and reference bypass starting positions
| C130–C138, C140–C148 | F.Cu | Channel groups | 13.5–17.5 | Nine 1 µF coupling capacitors and nine 10 nF C0G differential capacitors
| R130–R138, R140–R148, R150–R158 | F.Cu | Channel groups | 13.5–15.5 | Nine 1 MΩ bias resistors and eighteen 1 kΩ series resistors |
| C119–C120 | B.Cu | 11–19 | 11.500 | 1.8 V LDO input/output bypass |
| J2 | F.Cu | 8.000 | 15.500 | 2×8, 1.27 mm-pitch controller interconnect |

The ADC body occupies approximately X=48.875–56.875 mm and Y=10.5–18.5 mm. The nine filter groups are centred at X=20, 26, 32, 38, 44, 62, 69, 77, and 88 mm; the two groups nearest the QFN are offset outside its courtyard to preserve opposite-side component clearance. The lower edge has 1.5 mm board-edge clearance; its courtyard has 0.9 mm nominal clearance. The Hall die row is at Y=5.5 mm, with sensor body extents ending near Y=6.7 mm, so the ADC is not directly beneath a Hall die. The nearest top-side bypass capacitors are at Y=9.5 mm; their projected physical body envelopes have approximately 0.3 mm horizontal and 0.6 mm vertical separation from the QFN body. They are on opposite PCB sides, so actual clearance also includes the board thickness; verify against the exact capacitor and package heights in the desktop 3D viewer.

The underside component zone is intentionally kept below Y=10 mm. The nine Hall input networks are placed on the top side in the lower band (Y=13.5–17.5 mm), away from the Hall die row and the underside QFN footprint. Each channel has a 1 µF AC-coupling capacitor, 1 MΩ AGND bias resistor, matched 1 kΩ series legs, and 10 nF C0G differential capacitor. The 45 footprints are net-mapped to the nine sensor outputs and the corresponding ADS9308 input pins; copper routing is not yet added. No inductor, switching converter, or fast digital component is placed directly beneath a Hall sensor. The 1.8 V regulator is an LDO, not a switching converter. Keep the ADC reference bypass capacitors immediately adjacent to their respective pins in final routing; the current positions are placement envelopes, not final routed distances.

The current 2×10 header J1 and outer-sensor averaging resistors R100/R101 are removed **only in the study copy**. This exposes both outer Hall outputs as independent signals and frees the central/outer lower-band area. The nine Hall sensor and bypass-capacitor footprints are byte-for-byte identical to the Rev A board. The two mounting holes and outline are unchanged.

## 3. ADC channel allocation

The ADS9308V8I has eight differential current-sense inputs and eight differential voltage-sense inputs. The proposed allocation is:

| ADS9308 input | ADC pins (+ / −) | Signal |
|---|---|---|
| IS1 | 58 / 57 | High E |
| IS2 | 60 / 59 | B |
| IS3 | 62 / 61 | G |
| IS4 | 64 / 63 | D |
| IS5 | 2 / 1 | A |
| IS6 | 4 / 3 | Low E |
| IS7 | 6 / 5 | Low B |
| VS1 | 9 / 10 | Left outer ambient |
| VS2 | 11 / 12 | Right outer ambient |
| VS3 | 13 / 14 | Controller witness differential pair |
| IS8, VS4–VS8 | — | Spare / diagnostics |

This uses seven of eight current-sense channels and three of eight voltage-sense channels. Six of sixteen channels remain spare. The Hall outputs are AC-coupled so the DRV5055A2's nominal VCC/2 output and static magnet bias do not consume ADC differential headroom. For current-sense channels, bias the post-coupling signal and negative leg to AGND; the input common-mode range is ±18 V, so a ground-centred differential signal is supported. For voltage-sense channels, use differential mode and the ±2.5 V range initially.

The current-sense channel input impedance is 0.5 MΩ. With the existing 1 µF coupling capacitor and 1 MΩ bias return, the first-order high-pass corner is approximately:

\[
R_{EQ}=1\,M\Omega\parallel(500\,k\Omega+2\,k\Omega)\approx334\,k\Omega
\]
\[
f_c\approx\frac{1}{2\pi R_{EQ}(1\,\mu F)}\approx0.48\,Hz
\]

The voltage-sense input impedance is 1 MΩ, giving an approximately 0.32 Hz corner with the same coupling/bias values. Retain the 1 kΩ series resistor in each leg and 10 nF differential C0G capacitor as the initial external low-pass network; its differential corner is approximately 7.96 kHz. The ADS9308 current-sense internal LPF is 400 kHz and the voltage-sense low-bandwidth LPF is 25.5 kHz, so neither replaces the external anti-alias network at 32 kSPS.

### Headroom and input noise

At 3.3 V, the DRV5055A2 sensitivity is nominally 30 mV/mT. The current-sense ranges correspond to these magnetic excursions:

| Differential range | Equivalent Hall field peak |
|---:|---:|
| ±25 mV | ±0.83 mT |
| ±50 mV | ±1.67 mT |
| ±100 mV | ±3.33 mT |
| ±150 mV | ±5.00 mT |
| ±200 mV | ±6.67 mT |

Start with ±200 mV to protect against clipping until the actual string-induced field swing is measured or bounded by the magnetic model. Select a narrower range only after the maximum dynamic field and static-offset rejection are verified.

TI's current-sense SNR figures at OSR=16 and 62.5 kSPS imply approximately 2.4–4.3 µV RMS input-referred noise across the ±25 to ±200 mV ranges. At ±200 mV / 90.4 dB, the estimate is about 4.25 µV RMS. The DRV5055A2's specified output noise is 6 mV peak-to-peak over its full 20 kHz bandwidth at 3.3 V. These are different statistical metrics and bandwidths, but the comparison indicates the Hall sensor is likely to dominate the noise floor; verify with the actual 8 kHz input filter and magnetic setup.

The two ambient channels use the voltage-sense inputs. In ±2.5 V low-bandwidth mode, TI specifies 92 dB SNR at OSR=16 / 62.5 kSPS, corresponding to about 44.5 µV RMS input-referred noise. That is higher than the current-sense PGA noise but still small relative to the Hall sensor's millivolt-scale output noise. Confirm ambient-reference performance in the synthetic and physical crosstalk/noise studies.

### Comparison against the existing ADC candidates

| Candidate | Relevant capability | Input-noise reference | Sample-rate / system consequence |
|---|---|---|---|
| ADS131M08 (Rev A) | 8-channel, 24-bit delta-sigma; existing controller ADC | 21.31 µV RMS at gain 1 / 32 kSPS | One device cannot simultaneously acquire seven strings, two ambient references, and witness. The current Rev A AIN7 mux time-shares ambient, witness, and calibration. A two-device proposal uses about 480 SCLKs per sample period: ~96% occupancy at 16 MHz, or ~61.4% at the ADS131M08's 25 MHz ceiling before inter-frame overhead. |
| ADS9324 | 16-channel, 16-bit SAR with selectable 16-/24-bit averaged output words | Current project noise model gives about 51.7 µV RMS at the ±5 V range when the SNR-table/output-width assumptions match; cross-width sensitivity cases span about 28.2–67.5 µV RMS. These are model estimates, not guaranteed OSR32 device specifications. | At 1 MSPS / OSR32 the output is 31.25 kSPS, 2.34% below the existing 32 kSPS cadence. A 24-bit output word retains averaged fractional information but does not turn the 16-bit SAR core into a 24-bit converter. |
| ADS9308V8I | 16-channel, 24-bit simultaneous SAR; eight current-sense and eight voltage-sense inputs | About 4.27 µV RMS on a ±200 mV current input; about 44.5 µV RMS on a ±2.5 V voltage input, from TI SNR figures at OSR16 | 512 kHz CONVST / OSR16 gives exactly 32 kSPS. One device handles seven strings, two ambient references, and witness, with six channels spare. The conservative 512-clock frame uses 65.54% at 25 MHz, 40.96% at 40 MHz, and 20.48% at 80 MHz. A meaningful bus-occupancy win over two ADS131M08s at their 25 MHz ceiling requires a validated clock above ~26.7 MHz. |

The comparison is not a blanket claim that ADS9308 is quieter on every input: its voltage-sense ambient/witness path has a higher noise estimate than the Rev A ADS131M08 gain-1 input. The benefit is the low-noise, low-range current-sense front end on the seven string channels, 16-channel simultaneous acquisition in one device, one DRDY/conversion epoch, and a serial interface rated up to 80 MHz. **One ADC does not reduce raw sample bits**, and at 25 MHz its conservative frame is slightly larger than the theoretical two-ADS131M08 frame at 25 MHz. The single-ADC design only relieves bus occupancy if the Teensy/board can sustain >26.7 MHz or if a multi-lane output mode is implemented. PJRC documents three SPI ports and 32 DMA channels on Teensy 4.0, but the actual SPI0 clock ceiling and DMA/SI margin on this board are not yet verified. The 40 MHz target is therefore a design target, not a measured capability. The witness/ambient channels should be validated against their actual signal amplitudes and sensor noise. ADS9324's 16-bit SAR core and 31.25 kSPS output are disadvantages for this specific 32 kSPS, low-level Hall path, even though it offers 16 input channels.

The witness channel uses voltage-sense VS3. Keep the TRRS jack and its ESD/source-selection/calibration circuit on the controller. In the final controller migration, remove the current ADS131M08 and its seven-string analog input conditioning; keep the witness front end, VCM, and calibration driver. Transport the existing conditioned differential witness pair to J2 pins 13/14; the ADS9308 differential voltage input supports ±12.5 V common mode and ±2.5 V differential range. Preserve a nearby AGND return and verify cable-induced common-mode/noise effects. The Rev A controller board remains unchanged in this study.

## 4. Sample timing and SPI budget

Use the ADC's 16-channel simultaneous mode, 24-bit output, OSR=16, and CONVST=512 kHz:

\[
f_{OUT}=512\,kHz/16=32\,kSPS
\]

The 16-sample block-average group delay is:

\[
t_g=\frac{16-1}{2\times512\,kHz}=14.648\,\mu s
\]

TI's switching-characteristics expression for OSR≥8 gives:

\[
t_{CONV}=(16-1)\times(1/512\,kHz)+1.25\,\mu s=30.547\,\mu s
\]

The raw sample payload is 16 × 24 = 384 bits, or 12.288 Mbit/s at 32 kSPS. This is the same raw sample payload as two 8-channel 24-bit ADCs; the benefit is one conversion epoch, one chip-select transaction, one DRDY source, and the option of multi-lane output if required.

**Important frame-overhead qualification:** GEN_CFG3.EN_DIAG_FLAG resets to 1 and enables diagnostic status bits after the ADC conversion data. The available advance-datasheet text confirms the appended status field but does not make its complete serial length sufficiently explicit for a frozen timing budget. Until TI confirms the exact count/order, budget a conservative additional eight status bits per channel (128 bits total), for 512 SCLKs per frame. The 384-bit figure is raw conversion data only, not a guaranteed complete transaction length. The 128-bit status allowance is an engineering worst-case budget (8 bits per channel), not a claim that TI specifies exactly 128 status bits. At 25 MHz the conservative 512-clock frame takes 20.48 µs, 65.54% of the 31.25 µs period; at 40 MHz it takes 12.8 µs, 40.96%; at 80 MHz it takes 6.4 µs, 20.48%. At 16 MHz it takes 32 µs and cannot complete inside one output period. Thus 25 MHz is only the conservative deadline floor; **40 MHz is the preferred initial target** if Teensy SPI0 and the short board-to-board link pass timing and signal-integrity tests. At 40 MHz, the conversion-ready delay is 30.546875 µs from the first CONVST edge; after the 12.8 µs SPI transfer, the complete frame is ideally in memory at 43.346875 µs. The averaged block centre is 14.6484375 µs after the first CONVST edge, so complete-frame availability is 28.6984375 µs after the block-centre timestamp, before CS setup, DMA service, and software overhead. The ADS9308's 80 MHz rating does not guarantee the Teensy/PCB can sustain it.

Use the **one-lane SDOUT** interface first (SDOUT pin 38, not the D[7:0] multi-lane pins). It maps directly to the existing Teensy SPI0 MISO pin. TI permits up to 80 MHz SCLK. Do not select the final clock until SPI setup/gap, DMA service, pin-13 LED loading, and signal integrity are measured.

The Teensy pin map can remain compact:

| ADS9308 signal | Teensy 4.0 pin | Existing role / change |
|---|---:|---|
| CS | 10 | Retain SPI0 CS |
| SDI | 11 | Retain SPI0 MOSI |
| SDOUT | 12 | Retain SPI0 MISO |
| SCLK | 13 | Retain SPI0 SCK; verify onboard LED loading |
| DRDY/ALARM | 2 | Retain GPIO, change ISR to rising edge (ADS9308 DRDY is active high) |
| RESET | 3 | Retain GPIO, active low |
| CONVST | 23 | Reuse freed MCLK1 pin as 512 kHz FlexPWM4.1 output |

Teensy 4.0 pin 23 is a documented FlexPWM4.1 output, so it is a plausible hardware-timed CONVST source without consuming an additional socket pin. Verify the actual 512 kHz period, pulse width, phase, and startup sequencing on hardware. The ADS9308 requires at least 50 ns high and low pulse widths on CONVST.

## 5. Power budget

The ADS9308V8I electrical table gives, at maximum throughput, 30 mA from AVDD_5V, 32 mA from AVDD_1V8, and 6 mA from IOVDD; total power dissipation is listed as 230 mW. The nine DRV5055A2 sensors add up to 36 mA maximum at 3.3 V. Therefore:

- +3V3_A load reference: 36 mA sensors + 6 mA ADC IOVDD = 42 mA, within the existing 300 mA TPS7A2033 capability.
- +5V_USB load reference: 30 mA ADC AVDD_5V plus 32 mA input current for the local 1.8 V LDO.
- 1.8 V LDO dissipation from 5 V at 32 mA: approximately 102 mW.

The board uses the existing controller-generated +3V3_A for Hall sensors and ADC IOVDD, +5V_USB for ADC AVDD_5V and the 1.8 V LDO input, and a local TPS7A2018 for AVDD_1V8. Filter the 5 V ADC rail with a ferrite bead and local bypass capacitors. Place 100 nF and 1 µF close to each supply pin group, plus 4.7 µF on REFIO and 1 µF each on REFCAPA/REFCAPB as TI specifies. Measure the actual 32 kSPS current and thermal rise; the datasheet table is a maximum-throughput reference, not a board measurement.

## 6. Controller interconnect and RJ45 decision

The study connector J2 is a 2×8, 1.27 mm-pitch, 16-contact header at X=8.0 mm, Y=15.5 mm, using the free lower-left band after the averaging network is removed. It is substantially shorter than the existing 2×10, 2.54 mm-pitch analog sensor connector. Proposed pinout:

| Pin | Signal | Pin | Signal |
|---:|---|---:|---|
| 1 | AGND | 2 | +5V_USB |
| 3 | AGND | 4 | ADC_SDOUT |
| 5 | AGND | 6 | ADC_SCLK |
| 7 | AGND | 8 | ADC_SDI |
| 9 | ADC_CS | 10 | ADC_CONVST |
| 11 | ADC_DRDY | 12 | ADC_RESET_N |
| 13 | WITNESS_P | 14 | WITNESS_N |
| 15 | +3V3_A | 16 | AGND |

This is a short internal board-to-board interface, not a long external cable. The witness differential pair is kept together. Ground contacts are interleaved with the data/clock signals where possible. The footprint is a generic through-hole placeholder; select the exact low-profile mating connector and verify retention, height, and cable/board-to-board geometry before mechanical release.

An 8P8C/RJ45 connector is **not suitable for this direct interface**: eight contacts cannot carry the seven ADC digital/control signals, both analog witness legs, two supply rails, and multiple returns. RJ45 would require a local serializer/bridge and a different link architecture; that adds firmware and hardware complexity without a benefit for a short internal interconnect.

## 7. Physical and electrical acceptance gates

- Preserve all nine Hall sensor and bypass-capacitor top-side placements, exact 10.2 mm pitch, board outline, and mounting holes.
- Verify the backside QFN, LDO, passives, and connector in a 3D assembly against the pickup cavity, magnet/polepiece envelope, mounting screws, and wiring. The Hall sensor zone has a local envelope of about 2.7 mm (1.6 mm PCB + 1.1 mm SOT-23); the ADC zone is about 2.6 mm (1.6 mm PCB + 1.0 mm VQFN); the LDO zone is about 2.8 mm (1.6 mm PCB + 1.2 mm SOT-23-5). These components are not directly opposite one another, so do not sum their heights as one stack. The connector is likely the tallest local feature and remains unselected.
- Confirm no underside copper/clock-current loop perturbs the Hall field; compare powered/unpowered magnetic measurements and noise spectra.
- Route analog Hall input paths on a quiet reference plane, keep ADC reference/supply bypass loops short, and keep digital output/clock traces away from Hall output paths. Prefer a four-layer stack with a continuous AGND reference plane; do not split ground arbitrarily.
- Add the nine AC-coupling/bias/filter networks to the schematic and place them near the ADC inputs after channel mapping and input range are confirmed.
- Confirm the witness differential pair survives the controller-to-pickup link with adequate common-mode/noise margin.
- Verify ADC register initialization, OSR16 filter configuration, 16-channel simultaneity, 24-bit SDOUT framing, exact EN_DIAG_FLAG status-word length/order, CRC/error reporting, and reset behavior against the final TI datasheet.
- Scope CONVST, DRDY, SCLK, and SDOUT; measure sample epoch, frame completion margin, dropped/duplicated frames, and DMA jitter under full DSP/USB/UI load.
- Validate input noise and full-scale headroom at all supply/temperature corners. The ±200 mV current range is an initial safety setting, not a frozen gain choice.
- Confirm TI's ADS9308V8I lifecycle/orderability and final datasheet status before a production schematic is approved.

## 8. Evidence boundary

The candidate KiCad board is a placement-only copy: no analog input nets are routed, no schematic parity is claimed, and no ERC/DRC/fabrication release is implied. The ADC input filters, local reference decoupling positions, and connector are engineering candidates. No physical fit, magnetic-coupling, noise, timing, or Teensy acquisition performance is claimed.


## Sources and model provenance

- [TI ADS9308V8I product page](https://www.ti.com/product/ADS9308V8I) and [advance-information datasheet](https://www.ti.com/lit/ds/symlink/ads9308v8i.pdf) — channel modes, current/voltage PGA ranges, SNR, power, timing, serial interface, RSK64 package drawing. Product is currently marked PREVIEW; confirm lifecycle/orderability and final datasheet with TI.
- [TI ADS9324 product page](https://www.ti.com/product/ADS9324) and [datasheet](https://www.ti.com/lit/ds/symlink/ads9324.pdf) — 16-bit SAR and OSR32 alternative used in the project noise/cadence comparison.
- [TI ADS131M08 product page](https://www.ti.com/product/ADS131M08) and [datasheet](https://www.ti.com/lit/ds/symlink/ads131m08.pdf) — protected Rev A baseline and existing input-noise reference.
- [TI DRV5055 product page](https://www.ti.com/product/DRV5055) — Hall sensitivity, supply current, and output-noise reference.
- [TI TPS7A20 product page](https://www.ti.com/product/TPS7A20) and [datasheet](https://www.ti.com/lit/ds/symlink/tps7a20.pdf) — local 1.8 V LDO pinout and operating limits.
- [PJRC Teensy 4.0 pinout](https://www.pjrc.com/store/teensy40.html) — SPI0 pin mapping and candidate pin 23 FlexPWM4.1 CONVST output.

The custom ADS9308V8I WRL is a simplified 8 × 8 × 1.0 mm package-envelope model based on TI's RSK64 mechanical outline, not a vendor STEP model. The current headless CI render exports board/pad geometry but does not resolve component 3D bodies; inspect the model references in desktop KiCad before any mechanical-fit claim. Standard KiCad 3D models are used for the SOT-23 Hall sensors/LDO, generic passives, and a generic 2×8 1.27 mm vertical header. The header model is not a selected mating part and must be replaced when the exact connector is chosen.
