# MIDI Pickup — System Architecture

**Status:** Architecture selected; hardware details remain subject to prototype validation.  
**Target:** Six-string polyphonic guitar-to-USB-MIDI instrument with independent pitch bend per string.

## 1. Product requirements

- Six electrically independent pickup coils, one dedicated to each guitar string.
- Six separate analog signal paths. Do not sum the pickup outputs before conversion.
- Detect simultaneous notes on all six strings.
- Track continuous pitch movement, vibrato, and bends independently per string.
- Emit class-compliant USB MIDI directly to a computer/DAW.
- Use one MIDI member channel per string, following the MPE lower-zone convention.
- Preserve a path to a custom integrated PCB after the prototype is validated.

## 2. Selected controller and acquisition architecture

### Main MCU: PJRC Teensy 4.1

The Teensy 4.1 replaces the earlier Arduino Nano + external bridge arrangement.

- NXP i.MX RT1062, ARM Cortex-M7 at up to 600 MHz.
- 1 MB RAM.
- Native USB device support, including USB MIDI through the Teensy USB MIDI device configuration.
- SPI interface for the external ADC.
- DMA-capable peripherals for continuous acquisition and low-jitter processing.

The Teensy performs acquisition control, signal processing, six pitch trackers, MIDI event generation, and USB MIDI transport. No separate USB bridge MCU is planned.

### External ADC: Texas Instruments ADS131M08

Use the ADS131M08 as the primary pickup acquisition device.

- Eight simultaneous-sampling input channels; six are used for the strings and two remain spare.
- 24-bit output words. Do not treat this as 24 effective noise-free bits; effective performance depends on data rate, gain, analog front end, reference, layout, and interference.
- SPI interface and data-ready signaling.
- Programmable gain and configurable digital filtering.
- Target initial output data rate: 32 kSPS per channel, subject to confirming the exact filter mode, clock configuration, and end-to-end latency.

The simultaneous-sampling property is a key reason for selecting this part over a multiplexed ADC. All six string channels should represent the same sampling instant.

**Important latency qualification:** the ADS131M08 is a delta-sigma ADC. Its digital decimation filter contributes group delay and settling behavior. Firmware latency budgets must use the selected filter's documented delay, not assume that the nominal sample interval is the complete conversion latency. Evaluate the fast-settling and sinc filter options against pitch quality and note-on latency before finalizing configuration.

Primary component reference: https://www.ti.com/product/ADS131M08

### Data path

Six pickup coils → six independent analog front-end channels → ADS131M08 → SPI + DRDY → Teensy 4.1 → six independent pitch trackers → USB MIDI/MPE.

The Teensy's internal ADCs are not the primary acquisition path in this architecture.

## 3. Pickup and analog front end

Each string has its own coil and analog channel. The front end must preserve channel separation and avoid loading the pickup.

Each channel is expected to provide:

1. High-impedance pickup input.
2. Low-noise buffer.
3. Adjustable or selectable gain.
4. Input bias/common-mode conditioning compatible with the ADS131M08 analog input topology.
5. Anti-alias filtering appropriate to the chosen sample rate and ADC digital filter.
6. Input protection that does not introduce excessive capacitance or noise.
7. Test points for pickup input and conditioned output.

The front-end design is not yet a finalized schematic. Do not assume that a simple 1.65 V single-ended bias is automatically correct for the ADS131M08. Its differential input range, common-mode limits, PGA settings, analog supply, reference, and input network must be designed directly from the TI datasheet.

Two quad op-amp packages may provide six channels, but the final amplifier must be selected after calculating input impedance, noise density, gain-bandwidth, input/output headroom, supply range, and stability with the ADC input network. MCP6004 is only an early candidate, not a locked component.

The analog layout should keep pickup inputs short and shielded where appropriate, separate sensitive analog routing from USB/SPI/digital switching, provide a deliberate analog/digital grounding strategy, and decouple the ADC reference and supplies per TI layout guidance.

## 4. Acquisition and firmware architecture

### Acquisition

- Configure ADS131M08 for six active channels and the selected 32 kSPS output data rate.
- Use DRDY to identify completed conversion frames.
- Read complete channel frames over SPI using DMA where practical.
- Timestamp or sequence frames so the six simultaneous samples remain aligned.
- Use bounded double/ring buffers. Acquisition must not wait for pitch processing.
- Detect and report missed DRDY events, SPI overruns, buffer overruns, clipping, and ADC faults.

At 32 kSPS, six channels produce 192,000 channel samples/second. The transport and processing budget must be measured on the actual Teensy implementation.

### Per-string signal processing

Each string has an independent state machine and tracker:

- DC/common-mode removal and digital conditioning as appropriate.
- Noise-floor and amplitude-envelope estimation.
- Pluck/onset detection.
- Fundamental-period estimation.
- Harmonic validation and octave-error rejection.
- Fractional-semitone pitch estimation.
- Pitch continuity and smoothing.
- Note release detection.
- Confidence/quality tracking.

Use a hybrid periodicity detector. YIN/autocorrelation-style methods are candidates; benchmark alternatives on real pickup recordings, especially low E, strong second harmonics, muted strings, vibrato, and simultaneous notes. Avoid committing to one algorithm until the fixture tests demonstrate accuracy and latency.

The note number should normally remain fixed while a note is bent. Continuous pitch movement is represented by pitch-wheel messages, not repeated semitone note retriggers.

### Suggested source layout

```text
firmware/
  acquisition/
    ads131m08/
    spi-dma/
    frame-buffer/
  signal/
    filtering/
    envelope/
    onset/
    periodicity/
  pitch/
    fundamental-estimator/
    harmonic-validation/
    tracker/
    smoothing/
  strings/
    state-machine/
    calibration/
  midi/
    mpe-zone/
    note-events/
    pitch-bend/
    usb-midi/
hardware/
  analog-front-end/
  adc/
  controller/
  schematics/
  pcb/
test/
  signal-fixtures/
  acquisition/
  pitch-tracking/
  bend-tracking/
  midi/
docs/
  architecture.md
  hardware.md
  calibration.md
```

## 5. USB MIDI and expressive channel allocation

Use the Teensy 4.1 native USB device interface configured as USB MIDI. The intended host interface is class-compliant USB MIDI; no custom desktop driver or serial-to-MIDI bridge should be required.

Use an MPE lower zone with one master channel and six member channels:

| MIDI channel | Assignment |
|---|---|
| 1 | MPE master |
| 2 | High E |
| 3 | B |
| 4 | G |
| 5 | D |
| 6 | A |
| 7 | Low E |

Each string independently emits Note On, Note Off, and 14-bit Pitch Bend on its member channel.

Initial pitch-bend sensitivity target: ±2 semitones, configurable. Configure the receiver's bend sensitivity using the appropriate RPN messages on member channels. Confirm actual MPE zone configuration and bend-range interoperability with target DAWs/plugins during integration testing.

Prioritize Note Off and Note On lifecycle events over redundant bend updates. Coalesce or rate-limit bend updates when needed, without losing note lifecycle messages. Initial bend update target is up to 100 Hz per active string, to be tuned based on measured tracking noise and USB event load.

## 6. Initial engineering targets (not yet validated)

| Metric | Initial target |
|---|---:|
| Simultaneous strings | 6 |
| ADC channels | 6 active, 2 spare |
| ADC output data rate | 32 kSPS/channel |
| Aggregate channel sample rate | 192 kSPS |
| USB output | Class-compliant USB MIDI |
| MIDI expression | Independent pitch bend per string |
| Member channels | 2–7 |
| Initial bend range | ±2 semitones |
| Bend update target | Up to 100 Hz/member |
| Note-on latency | Target <15 ms where signal and filter latency permit |
| Sustained-note pitch error | Target within ±10 cents on clean signals |

These are design goals, not performance claims. In particular, the note-on latency target must include ADC filter delay, onset confirmation, pitch-estimation window length, processing, and MIDI transport.

## 7. Prototype and validation plan

1. **Controller bring-up:** verify Teensy USB MIDI enumeration and basic Note On/Off/Pitch Bend messages.
2. **ADC bring-up:** configure ADS131M08 clock, reference, gain, data rate, filter, SPI, DRDY, and fault reporting. Verify all channels with calibrated test signals.
3. **Analog channel prototype:** build one channel first; characterize noise, input impedance, headroom, gain, frequency response, and clipping. Then replicate six channels.
4. **Six-channel acquisition:** demonstrate aligned six-channel 32 kSPS acquisition without missed frames or buffer overruns.
5. **Single-string tracker:** measure note accuracy, octave errors, onset latency, bend noise, and release behavior from real pickup recordings.
6. **Polyphonic tracking:** test all six strings simultaneously, including different note lengths and independent bend directions.
7. **MPE integration:** verify channel allocation, bend range, note lifecycle, and DAW/plugin interoperability.
8. **PCB readiness review:** only after measurements, finalize op-amp selection, gain values, filter values, grounding, power, reference, connector and mechanical details.

### Required test cases

- Open strings and fretted notes across the guitar range.
- Low E fundamental versus stronger second harmonic.
- Soft and hard plucks.
- Sustained notes, vibrato, half-step and whole-step bends.
- Bend release and string damping.
- Palm-muted and lightly muted strings.
- Simultaneous six-note chords.
- Adjacent-string crosstalk and sympathetic vibration.
- Weak pickup output, clipping, cable noise, and electrical interference.
- USB disconnect/reconnect and recovery from acquisition faults.

Record latency distributions, pitch error in cents, false/missed notes, octave errors, bend noise, channel crosstalk, and acquisition overruns.

## 8. Explicitly deferred decisions

The following are intentionally not locked until measured or calculated:

- Exact pickup coil geometry, winding, magnet arrangement, and mounting.
- Op-amp part number and per-channel gain.
- Analog input topology and component values.
- ADS131M08 clock source, reference implementation, PGA gain, filter mode, and exact register configuration.
- Whether 32 kSPS is the best final rate versus a lower rate with lower filter delay/noise.
- Exact Teensy pin assignments and SPI clock after validating board pin muxing and DMA implementation.
- Final pitch algorithm and its window/latency settings.
- PCB dimensions, connectors, shielding, and enclosure.

## 9. Architecture decision summary

**Selected direction:** Teensy 4.1 + ADS131M08 + six independent analog front ends + native USB MIDI/MPE.

The external simultaneous-sampling ADC is part of the intended final acquisition architecture. The Teensy's internal ADC is not the primary pickup converter. The design remains a prototype specification until actual pickup measurements and latency/pitch tests validate the analog front end, ADC configuration, and tracking algorithm.
