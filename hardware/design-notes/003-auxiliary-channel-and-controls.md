> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Auxiliary ADC channel, witness module, and enclosure controls — design decision 003

**Status:** Architecture selected for the next schematic revision; component-level circuit and mechanical placement remain to be validated.  
**Scope:** Reuse ADS131M08 channel 8 as a selectable diagnostic input without adding a pitch-tracking channel or disturbing the seven string channels.

## 1. Decision summary

Keep ADS131M08 channels 0–6 dedicated to the seven Hall string sensors. Repurpose physical ADC channel 7 (the eighth channel) as a selectable auxiliary input with two mutually exclusive sources:

1. **Calibration/self-test:** an internal, controlled differential test source exercises the auxiliary ADC input path.
2. **Noise witness:** a detachable passive coil module connects through an enclosure-mounted 3.5 mm TRRS jack and measures environmental magnetic interference.

A detected witness module takes priority and selects witness mode. With no module present, calibration mode is available. The analog source selector must be break-before-make. The firmware marks the channel unavailable during switching/settling and on any detection or analog-switch fault.

The auxiliary sample is carried alongside each eight-channel ADC frame but is never passed to the seven-string pitch trackers.

## 2. Enclosure controls

Use a small guitar-mounted enclosure with:

- Two rotary encoders, each with an integrated push button.
- A compact OLED.
- A panel-mounted TRRS witness-module jack.
- The witness coil as a detachable module initially; the mechanical design may later integrate it into a nonconductive enclosure window after placement tests.

Suggested default interaction model:

| Control | Default role |
|---|---|
| Left encoder rotation | Menu navigation, channel/mode selection |
| Left encoder press | Back/cancel |
| Right encoder rotation | Adjust selected value or diagnostic interval |
| Right encoder press | Confirm, start, stop, or execute |
| OLED | Mode, source-detect state, calibration progress, measurements, faults |

Controls are context-sensitive and may be reassigned by firmware. Do not allocate Teensy pins or commit to a specific OLED/encoder part until the controller schematic pin budget and enclosure envelope are reviewed.

The display should always show the auxiliary mode explicitly: `CALIBRATION`, `WITNESS`, `TRANSITION`, or `FAULT`. Calibration is never silently run while a witness module is detected.

## 3. TRRS witness module interface

Use a panel-mounted 3.5 mm TRRS jack with a documented project-specific pinout:

| Contact | Signal | Notes |
|---|---|---|
| Tip | WITNESS+ | One end of the floating passive coil |
| Ring 1 | WITNESS− | Other end of the coil; differential pair with Tip |
| Ring 2 | MODULE_ID | Passive identification resistor to Sleeve; optional future ID coding |
| Sleeve | Cable shield | Connect shield at the enclosure end to the designated chassis/analog shield reference |

This is **not** a consumer headset pinout. Label the connector `AUX SENSOR — NOT AUDIO` and do not assume CTIA/OMTP compatibility. Use a shielded cable with the witness pair twisted together. The coil itself should remain floating; do not use the cable shield as one side of the measurement.

Use a jack with an independent normally-closed insertion-detect contact, or an equivalent dedicated detect circuit. The analog source decision must not be inferred from the coil voltage. MODULE_ID is supplementary validation, not the sole insertion detector. Debounce the detect signal before changing modes.

The external module is passive for the first revision. Its coil turns, area, core material, orientation, and enclosure position are experimental parameters, not selected values.

## 4. Analog input and source selection

The current Rev A spare channel is grounded and disabled. It cannot simply be connected to the TRRS coil or calibration generator.

Give channel 8 its own symmetric differential input-conditioning path:

- Both ADC input legs have matched AC coupling and matched bias returns to VCM.
- Both legs have matched series/filter impedance and a differential C0G capacitor at the ADC.
- The source selector routes either the floating witness coil pair or the internal calibration source to this same differential path.
- Preserve common-mode range, ADC absolute-input limits, PGA headroom, input protection, and the selected ADS131M08 clock-dependent input-loading constraints.
- Keep the seven existing Hall channel networks unchanged.

Do not blindly copy the existing single-ended Hall-to-ADC network: channel 8 is intentionally a differential source and needs a symmetric network. Exact resistor/capacitor values and protection parts remain subject to a separate channel-8 ngspice and datasheet review.

The analog selector should be a two-pole, break-before-make device with low leakage and suitably low charge injection. Its default/reset state must not connect the calibration driver to the external jack. The input must have a defined safe bias when the jack is empty or the selector is in transition. Add connector-side ESD protection only after checking its capacitance and leakage against the coil's source impedance.

The calibration source must be a controlled, buffered, current-limited differential stimulus. A raw Teensy GPIO or unfiltered PWM pin is not an acceptable calibration source. A DAC-based or dedicated waveform source may be selected after its output range, distortion, source impedance, and calibration tolerance are budgeted.

The jack-detect input controls the requested source; a separate GPIO controls the analog selector. Hardware and firmware must enforce mutual exclusion. On insertion/removal, enter `TRANSITION`, switch break-before-make, wait for a calculated/validated analog settling interval, then mark samples valid. Do not choose a fixed settling delay until the final mux, coupling network, and calibration source are selected.

## 5. Witness-coil placement experiment

Start with the module detachable so placement can be compared without redesigning the enclosure. Candidate positions include the body-mounted controller enclosure, near-but-not-under the pickup assembly, and near the electronics cavity. The witness coil must not be mounted directly against a conductive enclosure wall or hidden behind a shield that suppresses the field being measured.

Record position, coil orientation, and module identity with every capture. Compare:

- 50/60 Hz mains hum and harmonics;
- switching-supply/computer interference;
- witness response while strings are silent;
- witness response during single-string and multi-string playing;
- coupling from the pickup magnets and the seven Hall sensor assemblies.

The coil may also detect the strings and pickup's own magnetic fields. Treat it as an interference reference only after measured correlation demonstrates that it distinguishes environmental interference from wanted string motion. Do not subtract its signal from string channels in this increment.

## 6. Firmware and data contract

The ADS131M08 frame remains 27 bytes with CRC disabled: one 24-bit status word followed by eight 24-bit channel words. Decode channels 0–6 into the seven-string array and channel 7 into a separate signed auxiliary sample.

The auxiliary source selector exposes four states:

- `CALIBRATION`: no witness module detected; calibration source selected and settled.
- `WITNESS`: witness module detected; coil source selected and settled.
- `TRANSITION`: source changed or initial state not yet settled; discard/mark auxiliary samples invalid.
- `FAULT`: hardware/detection fault; auxiliary samples invalid.

The host-side selector does not assign physical GPIO pins, drive the analog switch, or claim an analog settling time. Those remain integration tasks after schematic capture. Jack-detect debounce also belongs in the hardware integration layer.

The seven pitch trackers consume only channels 0–6. Auxiliary mode changes must not change ADC frame cadence, channel ordering, pitch state, or MIDI output.

## 7. Synthetic validation plan

Add deterministic, 32 kSPS synthetic tests for:

### Calibration source scenarios
- Multiple differential sine-wave frequencies across the intended diagnostic band.
- Multiple known peak amplitudes below ADC full scale.
- ADC 24-bit quantization, clipping detection, and a small configurable noise floor.
- Frequency and amplitude recovery against exact source ground truth.

### Witness source scenarios
- Quiet/noise-floor baseline.
- 50 Hz and 60 Hz hum, with optional second/third harmonics.
- Narrowband switching interference.
- Broadband noise.
- Deliberate string/pickup-field leakage to demonstrate that the witness is not automatically a pure interference reference.

### Firmware/data-path scenarios
- Decode all eight signed 24-bit samples and preserve the eighth separately.
- Plug insertion selects witness; removal selects calibration.
- Source changes enter transition and reject samples until explicitly settled.
- Hardware fault invalidates the auxiliary stream and recovery requires another settling transition.
- Seven string channels remain unchanged and no auxiliary sample enters the pitch tracker input.

All software results are `synthetic_test`. They do not validate coil sensitivity, enclosure placement, actual calibration accuracy, analog mux behavior, ESD robustness, or physical ADC performance.

## 8. Acceptance criteria for this design increment

- The frame decoder preserves seven string samples and exposes the eighth sample separately, including signed 24-bit boundary cases.
- Source-selection state is mutually exclusive and has explicit transition/fault states.
- Host tests prove transition samples are rejected and faults invalidate the auxiliary channel.
- Synthetic calibration reports include known amplitude/frequency ground truth and measured recovery.
- Synthetic witness reports include separate hum, switching-noise, broadband-noise, and string-leakage scenarios.
- The seven-string signal-processing corpus and pitch tracker remain seven-channel.
- Documentation clearly states that the current spare-channel grounding must be replaced in the next schematic revision and that the channel-8 differential network values are not yet finalized.

No physical hardware, magnetic-placement, or analog-performance acceptance is claimed by these software checks.
