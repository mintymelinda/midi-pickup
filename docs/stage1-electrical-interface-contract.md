# Stage 1 — Electrical Interface Contract

**Status:** Complete logical interface baseline; candidate circuit, not a released design.  
**Authority:** [Synthetic circuit and oscillator validation roadmap](synthetic-validation-roadmap.md), [machine-readable Stage 1 interface](../hardware/schematics/stage1-electrical-interface.json), and [detailed Hall AFE candidate](../hardware/schematics/hall-afe-candidate.md).  
**Purpose:** Define what connects to what, the signal and power domains, conversion framing, startup, fault semantics and unresolved electrical decisions.  
**Excluded:** footprints, packages for layout, pin-number selection for any non-ADC component, board outlines, placement, routing, mechanical geometry, fabrication and firmware implementation.

**Current three-page schematic handoff:** [active-multipickup.kicad_sch](../hardware/schematics/active-multipickup.kicad_sch) is the system-level parent; [hall-adc-inputs.kicad_sch](../hardware/schematics/hall-adc-inputs.kicad_sch) contains one complete reusable Hall/AFE example and a separate AIN10 monitor; and [witness-coil.kicad_sch](../hardware/schematics/witness-coil.kicad_sch) contains the auxiliary witness candidate, calibration source, selector and proposed differential input network. The logical system contract assigns nine independent Hall observations to AIN1–AIN9 and the sensor-rail monitor to AIN10, but the current CAD is a representative reusable-cell drawing: it does not yet instantiate and route all nine Hall channels. The Hall sheet exposes AINP/AINM plus AIN10P/AIN10M. AIN11 remains a witness candidate, not a locked Stage 1 signal. The ADS9324 and Teensy remain logical interfaces, not package pin maps; GPIO assignments, packages and footprints are not released.


**Witness-channel status:** The witness sheet proposes ADS9324 AIN11P/AIN11M as a fully differential input. This is a schematic candidate only; AIN11 is not yet in the locked machine-readable Stage 1 channel map or acquisition firmware contract. Its ADS9324-specific load/range/common-mode/settling model and firmware allocation remain validation gates. The two TRRS jack switch contacts are intentionally left no-connect until their manufacturer-defined contact state is verified; the module-ID divider is the current presence/identity indication.

## 1. System-level signal contract

The seven physical strings remain seven independent oscillators. Nine Hall observations are digitized simultaneously: one observation per string plus left and right outer reference observations. A tenth ADC input observes the Hall sensor supply so the ratiometric sensor outputs can be normalized against the actual rail.

```mermaid
flowchart LR
  STRINGS["7 physical strings"] --> HALL["9 independent DRV5055-family Hall observations"]
  HALL --> AFE["9 identical DC-coupled passive AFE paths"]
  AFE --> ADC["ADS9324 simultaneous 16-channel ADC candidate"]
  MON["V5_SENSOR rail divider"] --> ADC
  ADC --> FRAME["16-channel timestamped conversion frame"]
  FRAME --> DSP["7 independent oscillator-state estimators"]
  DSP --> POLICY["note / pitch confirmation / bend / release policy"]
  POLICY --> MIDI["USB MIDI / MPE"]
  CTRL["Controller timing and register interface"] <--> ADC
```

**Non-negotiable invariants:** no pre-ADC summing of string channels; the two outer references stay independent; channel identities and common sample timing survive the ADC driver; note-on, pitch confirmation, pitch bend and note-off remain independently measurable.

The 10.2 mm centre spacing is only a sensor-array concept constraint. It does not specify a footprint, board outline, mechanical placement or mounting arrangement.

## 2. Sensor observation and analog input contract

### 2.1 Nine identical Hall channels

| Logical channel | Observation | ADC input |
|---:|---|---|
| H1–H7 | Seven independent string positions | AIN1–AIN7 |
| H8 | Left outer reference | AIN8 |
| H9 | Right outer reference | AIN9 |

The lead sensor technology is TI's ratiometric DRV5055 family at a candidate 5.0 V supply. DRV5055A2 and A3 remain comparison candidates; neither suffix is selected. The output is DC-coupled and biased near (V_{CC}/2). The modeled field transfer is:

[
V_H(t) = 0.5 V_{CC} + S_H B_perp(t)
]

The present (pm 36 mathrm{mT}) field envelope is an unmeasured design assumption. A2 gives more sensitivity but less linear-field margin; A3 gives more field margin at lower sensitivity. The magnetic field at each sensor must be modelled before selecting a suffix.

**Local supply bypass:** every DRV5055 requires a ceramic decoupling capacitor of at least 0.01 µF close to the device. This contract records 0.1 µF per sensor as the candidate value. It is a logical/electrical requirement, not a placement instruction. TI source: [DRV5055 Rev C datasheet, power supply recommendations](https://www.ti.com/lit/ds/symlink/drv5055.pdf).

### 2.2 Sensor-side wire-break guidance (candidate, not selected)

TI's DRV5055 Rev C §7.1.4 describes an output wire-break detection application circuit using a pull-up from OUT to VCC on the sensor side. The application section is explicitly guidance, not a warranted device specification. TI describes faults near the rails: output within 150 mV of GND or VCC is treated as a fault; VCC disconnect / OUT-to-GND faults resolve low, while GND disconnect / OUT-to-VCC faults resolve high. The suggested pull-up range is 20 kΩ–100 kΩ. The sensor output-current limit is carried as 1 mA in this candidate review.

The resistor belongs at the sensor-side OUT node, before the controller-side cable/AFE. A break in the OUT wire between that pull-up and the receiver isolates the pull-up from the controller. The receiver-side ADS9324 input then falls low through the 680 Ω + 680 Ω filter path and the documented 1 MΩ input. This case is not the same as a high-impedance sensor OUT pin with the pull-up still attached.

No pull-up is selected. The completed Stage 3 study (merged PR #122) compared 20/33/47/68/100 kΩ across sensor supply, independent sensor/magnet temperature, A2/A3 sensitivity, field and quiescent corners. Its inspected main report passed 132/132 checks over 161,280 cases; all 118 ngspice external-network node comparisons were within 2 nV (maximum discrepancy 9.2371×10⁻¹⁴ V). The 20 kΩ candidate alone meets the project's receiver-side AINP high-fault comparison at all five 4.5–5.5 V supply points; this is a topology-specific calculation, not a TI guarantee or part selection. A2 clips in 278/6,720 36 mT synthetic cases; A3 clips in 0/6,720. The ADC and DRV5055 silicon diagnostic behaviour is not recreated as a SPICE macromodel. See [Stage 3 DRV5055 wire-fault study](stage3-drv5055-wire-fault.md).

**Unclosed rail budget:** the June 2026 DRV5055 Rev C datasheet contains conflicting supply-current evidence. Table 5-5 lists 3 mA typical / 5 mA maximum at 5.0 V and 2 mA typical / 4 mA maximum at 3.3 V (both at B = 0 mT). Figure 5-13 visually reads approximately 5.8/6.1/6.5 mA at 5 V and 5.3/5.6/6.0 mA at 3.3 V at the −40/20/120°C points. These graph values are approximate typical-curve reads, not limits. For nine sensors, the 5 V table scenario is 27/45 mA typical/maximum, while the graph scenario is approximately 52.2–58.5 mA over its plotted temperatures. Preserve the evidence classes separately; do not average or blend them, extrapolate the graph to 125°C, or close the regulator current rating. Rev C's revision history says the operating-supply-current parameter changed but does not explain the mismatch. See [Stage 3 DRV5055 supply-current study](stage3-drv5055-supply-current.md). The source-table/graph arithmetic is complete on main in merged PR #123 (`ad13cafa`). No regulator rating is approved or selected; the table/graph discrepancy remains unresolved.

### 2.3 One repeated analog path per Hall observation

Each `HALL_OUT_n` is DC-coupled into the same candidate two-pole passive network:

```text
HALL_OUT_n
   |
  R_AFE1_n  680 ohm
   +---------- C_AFE1_n  3.3 nF ---------- GND
   |
  R_AFE2_n  680 ohm
   +---------- C_AFE2_n  3.3 nF ---------- GND
   |
   +-------------------------------------- ADC_AINn_P

ADC_AINn_M -------- R_MATCH_n 1.47 kohm -------- GND
```

The ADS9324 1 MΩ input load and 10 pF model capacitance are included in the current transfer model. The 1.47 kΩ negative-input return is presently matched to (100 + 680 + 680 = 1460 Omega), but the 100 Ω sensor output resistance is explicitly **an unsupported model assumption**, not a DRV5055 datasheet output-resistance specification. The match and RC values remain candidates pending a 0–300 Ω source-impedance sweep, noise analysis and phase/tolerance co-validation.

The ADS9324 integrates an input clamp and analog front-end. This contract does not add external clamps by habit. External ESD, cable-transient, reverse-supply and fault protection remain open until the interface threat model and clamp-current/leakage/headroom analysis are complete.

## 3. ADC channel assignment and conversion mode

### 3.1 Channel map

| ADC channel | Positive input | Signal | Negative return |
|---:|---|---|---|
| 1–7 | AIN1P–AIN7P | Seven Hall string observations | Matching resistor to GND |
| 8 | AIN8P | Left outer reference | Matching resistor to GND |
| 9 | AIN9P | Right outer reference | Matching resistor to GND |
| 10 | AIN10P | V5_SENSOR monitor | 4.99 kΩ to GND |
| 11–16 | AIN11–AIN16 | Reserved, unassigned | No active signal assignment |

AIN10 uses a 10 kΩ / 10 kΩ divider from V5_SENSOR to GND. With the ADS9324's 1 MΩ input load the divider ratio is approximately 0.4975, not exactly 0.5. Calibration and resistor tolerance must retain that loading correction. If the rail monitor is invalid, downstream ratiometric correction is suppressed.

The six unused channels are included in the 16-channel frame. TI specifies that both inputs left open remain within ±16 LSB of the 0 V reference code; this is distinct from a single-ended input with AINnM grounded, for which TI documents a pull-down resistor and a per-channel single-ended open-wire-safe mode (`CM_RANGE_AINn = 110b`). The ordinary single-ended mode is `101b`. The current Hall candidate has a 1.47 kΩ AINM return and no selected RPD, so neither mode nor pull-down value is released. See the [Stage 3 ADS9324 open-wire study](stage3-ads9324-open-wire.md).

### 3.2 The ten assigned observations require 16-channel mode

The ADS9324 supports 2-, 4-, 8- or 16-channel data-interface modes; it does not provide a ten-channel mode. Therefore configure the 16-channel output mode (`ADC_NUM_SEL = 00b`) so AIN1–AIN10 are always present and six reserved channels follow them. The frame parser must preserve and validate all sixteen channel slots. Do not claim that only ten channels are transmitted.

### 3.3 Conversion format and actual serial throughput

The converter is a 16-bit SAR. With oversampling disabled, TI specifies the 16-bit conversion result MSB-first inside a **24-bit serial packet per channel**, with the trailing eight bits zero. The contract therefore uses the following initial data interface:

- 16-bit conversion result; 24-bit channel packet.
- Four output lanes: D7, D6, D5 and D4 (`DOUT_LANE_SEL = 01b`, `ADC_DATA_SDOUT_EN = 0b`).
- Sixteen channels per frame.
- 16 × 24 = 384 serial payload bits per conversion frame.
- 384 / 4 = 96 SCLK cycles per frame.
- At 96 kSPS, the data-only serial lower bound is 9.216 MHz SCLK. This excludes conversion-ready latency, CS setup/hold and scheduling margin.
- The ADS9324 SCLK absolute operating maximum for this interface is 60 MHz.

At 96 kSPS, 36.864 Mbit/s is the full sixteen-channel serial payload rate, or 9.216 Mbit/s on each of four lanes. The earlier 16-bit rate figures describe conversion information, **not** the full 24-bit-per-channel wire framing. The detailed machine-readable contract and updated study report carry both figures.

The 96 kSPS sample cadence is a candidate (10.4167 µs period), not a proven controller throughput result. The host must complete every 96-clock read with margin after DRDY and before the next frame. Controller SCLK, DMA/interrupt load, channel alignment and actual sustained throughput remain Stage 4/5 measurements.

TI source: [ADS9324 datasheet SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), especially Sections 4, 5.6–5.8, 7.3.6 and 7.3.14.

## 4. Power, ground and reference contract

| Logical net | Candidate operating range | Consumers / role | Status |
|---|---:|---|---|
| `V5_SENSOR` | 5.0 V ±1% | Nine Hall sensors; monitored on AIN10 | Candidate, source and current budget open |
| `AVDD_5V_ADC` | 4.75–5.25 V | ADS9324 5 V analog supply | Candidate, regulator open |
| `AVDD_1V8_ADC` | 1.7–1.9 V | ADS9324 1.8 V analog supply | Candidate, regulator open |
| `IOVDD_3V3` | 1.7–3.6 V; 3.3 V target | ADC digital I/O | Candidate, controller compatibility open |
| `GND` | 0 V logical reference | Hall, analog, ADC reference and digital returns | Common logical reference; physical return topology not defined |

The sensor 5 V and ADC 5 V are separate logical power branches even though both are nominally 5 V. Whether they share an upstream source, filter or regulator remains a power-integrity decision. No regulator, connector, fuse, power-entry topology or PCB return geometry is selected here.

ADS9324 local support connections in the candidate contract:

- Each AVDD_5V, AVDD_1V8 and IOVDD supply pin receives local ceramic 0.1 µF and 1 µF bypassing to GND as specified by TI's pin guidance.
- Select the internal 4.096 V reference with REFSEL high.
- REFIO to REFM: 4.7 µF ceramic.
- REFCAPA to REFM: 1 µF low-ESR X7R.
- REFCAPB to REFM: 1 µF low-ESR X7R.
- REFM is tied to the common GND reference.
- The ADS9324 has no required ordering between its three supplies. With the specified 1 µF REFCAP network, allow at least 30 ms for reference power-up before conversion use.

These are functional connection requirements. Capacitor package, voltage rating, regulator parts, placement and return geometry remain outside Stage 1.

## 5. ADC-to-controller interface

The controller/DSP feasibility baseline remains Teensy 4.0; Stage 1 assigns no MCU pin numbers and does not approve a firmware implementation.

| Signal | Direction | Electrical / functional contract |
|---|---|---|
| `ADC_CONVST` | Controller → ADC | Timer-derived 96 kHz conversion trigger; CONVST pulse high and low times each at least 50 ns |
| `ADC_DRDY` | ADC → Controller | DRDY/ALARM in default DRDY mode, active high; data-ready interrupt source |
| `ADC_CS_N` | Controller → ADC | Active-low serial interface chip select |
| `ADC_SCLK` | Controller → ADC | Serial interface clock; ≤60 MHz. In four-lane mode, a 16-bit data length uses 64 SCLK cycles per 16-channel frame and a 24-bit data length uses 96; transfer-time bounds do not prove MCU capture timing |
| `ADC_SDI` | Controller → ADC | Register/configuration serial data input |
| `ADC_SDOUT` | ADC → Controller | Register readback output |
| `ADC_D7_D4` | ADC → Controller | Four simultaneous conversion-data lanes |
| `ADC_RESET_N` | Controller → ADC | Active-low reset; must have a defined inactive-high state |
| `ADC_REFSEL` | Logic high → ADC | Select internal 4.096 V reference |

The four-lane conversion outputs use D7:D4; SDOUT remains the register-readback interface. D0:D3 are not selected as conversion lanes and are not configured as daisy-chain connections. Their final unused-pin handling is to be checked during schematic verification.

The controller turns each completed read into one aligned sixteen-channel frame timestamped at the falling edge of CONVST, not DRDY or serial-read completion. In four-lane mode, DOUT_LENGTH=16 uses 64 SCLK cycles per frame; DOUT_LENGTH=24 uses 96 cycles and carries the 16-bit conversion result plus eight trailing zero bits when oversampling is disabled. The earlier 9.216 MHz data-only lower bound applies to the 24-bit mode; the 16-bit mode data-only lower bound is 6.144 MHz. Neither output length nor a safe MCU capture edge/SCLK rate is selected. Downstream DSP consumes seven distinct string channels and two outer references; it also receives the sensor-rail monitor and frame-valid/diagnostic metadata. The event policy emits USB MIDI/MPE events only from validated string-state updates.

## 6. Startup, synchronization and fault semantics

### Startup sequence

1. Establish V5_SENSOR, AVDD_5V_ADC, AVDD_1V8_ADC, IOVDD_3V3 and GND within their operating ranges.
2. Assert ADC_RESET_N low; deassert only after the supplies are valid.
3. Wait at least 30 ms after device reset for the ADS9324 power-up interval (tPU, maximum with 1 µF REFCAP). The ADC datasheet requires no specific order for its three supply rails; all must reach valid ranges.
4. Initialize the ADS9324 through CS_N/SCLK/SDI and verify configuration by reading registers over SDOUT.
5. Configure internal reference, low-bandwidth analog mode, all 16 channels, 16-bit conversion resolution, DOUT_LENGTH (16 or 24 bits; not selected), four data lanes D7:D4, and the 96 kSPS CONVST cadence.
6. Clear the power-up RESET_DETECT_FLAG after confirming initialization.
7. Require a complete DRDY/data frame with valid framing, channel order and rail monitor before enabling DSP/event updates.

The ADS9324 tPU delay is an ADC/reference readiness bound only. The current DRV5055 Rev C datasheet no longer lists a numeric tON limit; the older Rev B 175–330 µs value is historical and is not a Rev C guarantee. Do not infer that the 30 ms ADC wait proves the nine Hall outputs have settled. Acquisition remains gated until all nine Hall outputs pass an application-defined stable-output qualification; its threshold and timeout are open. ADC_CAL is optional and user-triggered in the functional description; no unconditional automatic calibration or power-up calibration delay is assumed. If ADC_CAL is requested, use the preceding calibration study and wait for CALIB_BUSY_FLAG to clear.

### Fault behaviour

An asserted DRV5055 rail-proximity/wire-break diagnostic invalidates that individual Hall observation. The affected string oscillator state must not be updated from the invalid sample; the other channels retain their independent identities. Detection thresholds and the meaning of a reported fault remain dependent on the as-yet-unselected sensor-side pull-up and the sensor's output state.

| Fault | Required response |
|---|---|
| Reset detected or register readback mismatch | Invalidate frames; reinitialize; require a verified clean frame before resuming |
| Missing DRDY or incomplete serial frame | Drop the whole frame; do not reuse stale samples |
| ADC clipping or channel diagnostic, including an asserted Hall open-wire diagnostic | Preserve channel identity; mark the observation invalid for estimator updates; the affected string state must not be updated from an invalid sample |
| Sensor rail monitor outside calibrated range | Suppress ratiometric correction and flag capture invalid |
| Hall field outside selected sensor's linear range | Mark that observation out of range; do not treat clipped output as a valid pitch waveform |
| Controller reset or lost acquisition cadence | Mute event generation until configuration, alignment and valid frames are restored |

## 7. Parameter provenance and remaining decisions

The active documents and the JSON contract distinguish datasheet limits, datasheet typical values, calculated quantities, candidate values, assumptions and unresolved items. The following remain intentionally open; Stage 1 does not quietly select them:

1. DRV5055A2 versus A3; magnetic field envelope and magnet bias must be modelled first.
2. DRV5055 supply-current discrepancy with TI; keep both datasheet interpretations in the budget.
3. DRV5055 sensor-side wire-break pull-up value/tolerance and fault debounce; TI §7.1.4 is application guidance, not a warranted device specification.
4. Actual Hall output impedance and its effect on RC response and the matching return.
5. Hall-output startup qualification threshold and timeout; current DRV5055 Rev C omits a numeric tON limit.
6. ADS9324 DOUT_LENGTH 16 versus 24, SCLK selection and MCU-specific output capture timing. The 17 ns SCLK-to-data-valid and 7.6 ns previous-data-valid limits must be checked against the chosen MCU edge/setup/hold and board delay.
7. Minimum RESET pulse width is not specified in the ADS9324 timing table; do not invent one.
5. Final RC values, full noise budget, analog phase and external protection requirements.
6. Regulator/source topology and power integrity between the sensor and ADC supply branches.
7. Controller SCLK, DRDY servicing, DMA/frame transfer and seven-channel DSP throughput at 96 kSPS.
8. Reset pull-up/driver value and unused D0:D3 handling.
9. ADS9324 input-mode selection and open-wire handling for the nine Hall channels; external RPD values, if any, must be evaluated against connected-signal loading and AINP/AINM source balance. Reserved-channel diagnostics remain a separate question.
10. Detailed schematic ERC and SPICE/vendor-model co-validation (Stage 3).

## 8. Stage 1 review package

The review deliverable is generated as **one ZIP package** containing this contract, the canonical circuit contract, detailed Hall AFE candidate, DSP-aligned parts audit, machine-readable interface JSON, validation report and source manifest. The archive root contains `README-FIRST.md` with a reading order and review checklist. The CI artifact is named `stage1-electrical-interface-review-package`.

To regenerate locally:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_stage1_electrical_contract.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_hall_afe_design.py' --verbose
python signal_processing/build_stage1_review_package.py --output artifacts/stage1-electrical-interface-review-package.zip
```

The package is a single review handoff, not a physical design release or evidence of bench validation.
