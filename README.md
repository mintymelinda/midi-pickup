# MIDI Pickup — System Architecture

**Status:** Rev A nine-sensor Hall topology and three-source AIN7 schematic are captured; PCB placement studies remain unrouted, and analog/physical validation remains in progress.  
**Target:** Seven-string polyphonic guitar-to-USB-MIDI instrument with independent pitch bend per string.

**Active Rev A hardware CAD roadmap:** [Rev A integrated master assembly roadmap](docs/rev-a-integrated-master-assembly-roadmap.md) defines the one-schematic, one-PCB-file, fully routed and populated breakaway master assembly. The [system-level hardware development roadmap](docs/hardware-development-roadmap.md) continues to govern firmware, signal-processing, simulation, and validation work.

**Architecture status:** The detailed hardware sections below document the earlier ADS131M08 / three-source AIN7 and split-board Rev A baseline. They are retained as design history, not as the approved specification for the new master assembly. In particular, the old 95.55 × 20 mm sensor-strip outline and ADS131M08 controller-side acquisition are not locked requirements. Follow the integrated master-assembly roadmap for all new hardware CAD decisions.

**Stage 0 implementation:** [Master assembly interface control](docs/rev-a-master-interface-control.md) and the [pickup mechanical reference model](hardware/mechanical/README.md) now capture the initial system boundaries and source-backed pickup envelope constraints.

## 1. Product requirements

- Nine physical linear analog Hall-effect sensors: seven independent string sensors plus two outer ambient-reference sensors.
- Keep all seven string signals independent through ADS131M08 AIN0–AIN6. The two outer reference sensors are averaged through matched resistors and used only by the AIN7 diagnostic path; they are not additional string channels.
- Detect simultaneous notes on all seven strings.
- Track continuous pitch movement, vibrato, and bends independently per string.
- Emit class-compliant USB MIDI directly to a computer/DAW.
- Use one MIDI member channel per string, following the MPE lower-zone convention.
- Preserve a path to a custom integrated PCB after the prototype is validated.

## 2. Selected controller and acquisition architecture

### Main MCU: PJRC Teensy 4.0

The Teensy 4.0 replaces the earlier Arduino Nano + external bridge arrangement.

- NXP i.MX RT1062, ARM Cortex-M7 at up to 600 MHz.
- 1 MB RAM and 2 MB flash.
- The design does not depend on the Teensy 4.1's onboard Ethernet or microSD socket.
- Native USB device support, including USB MIDI through the Teensy USB MIDI device configuration.
- SPI interface for the external ADC (planned on accessible SPI0 pins 10–13).
- DMA-capable peripherals for continuous acquisition and low-jitter processing.

The Teensy performs acquisition control, signal processing, seven pitch trackers, MIDI event generation, auxiliary diagnostics, and USB MIDI transport. No separate USB bridge MCU is planned.

### External ADC: Texas Instruments ADS131M08

Use the ADS131M08 as the primary pickup acquisition device.

- Eight simultaneous-sampling input channels; seven are dedicated to strings and the eighth is a selectable diagnostic input.
- 24-bit output words. Do not treat this as 24 effective noise-free bits; effective performance depends on data rate, gain, analog front end, reference, layout, and interference.
- SPI interface and data-ready signaling.
- Programmable gain and configurable digital filtering.
- Target initial output data rate: 32 kSPS per channel, subject to confirming the exact filter mode, clock configuration, and end-to-end latency.

The simultaneous-sampling property is a key reason for selecting this part over a multiplexed ADC. All seven string channels should represent the same sampling instant.

**Important latency qualification:** the ADS131M08 is a delta-sigma ADC. Its digital decimation filter contributes group delay and settling behavior. Firmware latency budgets must use the selected filter's documented delay, not assume that the nominal sample interval is the complete conversion latency. Evaluate the fast-settling and sinc filter options against pitch quality and note-on latency before finalizing configuration.

Primary component reference: https://www.ti.com/product/ADS131M08

### Data path

Nine physical DRV5055A2 Hall sensors comprise seven string sensors and two outer ambient-reference sensors. The seven string outputs remain independent through ADS131M08 AIN0–AIN6. The two outer outputs feed matched 10 kΩ resistors (R100/R101), forming HALL_AMBIENT with a nominal 5 kΩ Thevenin source resistance. AIN7 is a differential, three-source diagnostic input: calibration (OPA2320), external TRRS witness, or ambient (HALL_AMBIENT relative to buffered VCM_1V65). AIN7 never enters pitch tracking. The Teensy 4.0 acquires all eight ADC channels and sends the seven independent pitch tracks to USB MIDI/MPE.

The Teensy's internal ADCs are not the primary acquisition path in this architecture. The selected controller is Teensy 4.0; the controller schematic and PCB now use two 1×14 socket rows with ADC SPI0 pins 10–13, MCLK1 pin 23, DRDY pin 2, and RESET pin 3. The PCB remains unrouted and requires mechanical and electrical review before fabrication. See [design note 004](hardware/design-notes/004-teensy-40-controller.md) for the controller decision and migration details.

**Rev A hardware status:** see [hardware/README.md](hardware/README.md) and [the KiCad project status](hardware/kicad/README.md). The controller schematic/placement study includes the Teensy 4.0, ADS131M08, three-source AIN7 selector, TRRS witness interface, encoder and OLED interfaces. The sensor-strip schematic/placement study contains nine Hall footprints, nine local bypass capacitors, the two matched ambient-averaging resistors, and the 2×10 connector. Both PCBs are unrouted placement studies, not fabrication outputs. The dedicated ambient/AIN7 ngspice study now passes its numerical checks, but it identifies differential-headroom risk at the full Hall output envelope; physical outer-sensor field/output measurements and AIN7 bench validation remain required. Neither board is fabrication-ready.

## 3. Hall pickup and analog front end

### Selected sensing direction

Use nine **linear analog Hall-effect sensors** in the Rev A native pickup: seven are assigned one-to-one to the seven steel guitar strings, and two outer sensors provide an ambient/reference measurement. The pickup is not a conventional inductive coil design. Each sensor measures the changing magnetic field caused by the strings or ambient field in the permanent-magnet bias environment. The outer pair is not part of the seven-string pitch path.

The current sensor candidate is the **Texas Instruments DRV5055A2**, orderable SOT-23 part **DRV5055A2QDBZR**. It is a candidate selected for the first complete design, not a claim that the magnetic assembly has already been proven.

Relevant TI datasheet characteristics:

- Ratiometric linear analog output, nominally VCC/2 at zero applied field.
- Operates from 3.3 V or 5 V.
- At 5 V: nominal sensitivity 50 mV/mT and linear magnetic range ±42 mT.
- At 3.3 V: nominal sensitivity 30 mV/mT and linear magnetic range ±44 mT.
- 20 kHz sensing bandwidth.
- The sensor responds to magnetic flux perpendicular to the top of the SOT-23 package; package orientation must therefore be part of the mechanical design.
- The A-series variant includes compensation for permanent-magnet temperature drift.

Datasheet: https://www.ti.com/lit/ds/symlink/drv5055.pdf  
TI orderable part: https://www.ti.com/product/DRV5055/part-details/DRV5055A2QDBZR

The A2 sensitivity/range trade-off is intentional: it provides more magnetic headroom than the more sensitive A1 variant while retaining useful analog sensitivity. The actual static bias field and vibration-induced field excursion at the die must be calculated to keep the complete operating point inside the linear range and output-voltage limits.

### Magnetic and mechanical geometry

The magnetic geometry is a primary design constraint, not something that can be repaired later with gain or DSP. The pickup uses seven string-sensing positions plus two outer ambient-reference positions. The seven string positions are on the 10.2 mm sensor-centre pitch captured in the current strip study; the outer reference sensors sit beyond the string array. The final pole-piece, magnet, return-path, and sensor arrangement must be derived together; do not assume that a particular magnet topology or pole-piece material is finalized yet.

Mechanical requirements:

1. Seven string Hall sensors, each aligned to its assigned string, plus two outer ambient-reference sensors; all nine sensing axes follow the TI package drawing/datasheet.
2. A localized magnetic circuit for each string, designed to maximize the field change caused by that string while limiting the field gradient and vibration response at neighboring sensors.
3. A rigid, repeatable sensor-to-pole-piece relationship. PCB placement, package orientation, magnet placement, pole-piece dimensions, and vertical stack-up are controlled mechanical dimensions.
4. Adjustable overall pickup height, with a starting string-to-polepiece clearance reference of approximately 1.6 mm on the treble side and 2.0 mm on the bass side, measured with the string fretted at the last fret. These are conventional single-coil setup starting points, not a guaranteed optimum for this Hall assembly. The Hall die-to-string distance is not the same dimension as polepiece-to-string clearance.
5. Mechanical clearance for string excursion and adjustment, without allowing the strings to strike the pickup.

Use actual seven-string target-guitar string spacing and the intended bridge/pickup mounting envelope to define the seven sensor centerlines and assembly dimensions. Do not invent equal string spacing or assume all guitars share one mounting geometry.

### String isolation / crosstalk requirement

Each sensor must predominantly respond to its assigned string. Adjacent-string rejection is a first-order magnetic-design requirement, not merely a DSP feature.

Initial engineering targets (not yet demonstrated):

- Assigned string is the dominant AC signal in its channel.
- Each adjacent string's coupled AC signal is at least 20 dB below the assigned-string response under comparable excitation; 30 dB below is the preferred stretch target.
- No sensor saturates under the strongest expected static bias field plus string vibration.
- Residual coupling from sympathetic vibration is tracked separately from direct magnetic/electrical crosstalk.

The dB target is an amplitude ratio measured from the channel's AC response, not a claim of zero coupling. The design should achieve isolation magnetically and mechanically first. Per-channel gain, filtering, calibration, and pitch-tracker confidence logic may handle residual variation, but must not be relied upon to recover a signal lost to saturation or inadequate magnetic-field modulation.

### Analog front end

Each Hall output has its own analog channel. The front end must preserve seven-channel separation and accommodate the sensor's DC output level plus the smaller AC vibration signal.

Each channel is expected to provide:

1. Sensor supply decoupling and a quiet, low-impedance supply return.
2. Appropriate buffering and/or gain, with per-channel gain provision or calibration allowance.
3. DC offset handling that preserves the AC string-vibration waveform without violating ADC input limits.
4. Differential/common-mode conditioning compatible with the ADS131M08 input topology.
5. Anti-alias filtering appropriate to the selected sample rate and ADC digital filter.
6. Input protection that does not introduce excessive capacitance or noise.
7. Test points for sensor output and conditioned ADC input.

The front-end design is not yet a finalized schematic. Do not assume that the Hall sensor's VCC/2 output can be connected directly to an ADS131M08 input, or that a simple 1.65 V single-ended bias is automatically correct. Design the differential input range, common-mode limits, PGA settings, analog supply, reference, and input network directly from both devices' datasheets.

The first-pass design will use the ADS131M08's per-channel PGA and avoid adding fixed external gain before the sensor signal and noise budget are bounded. Reserve footprints/options for external buffering or active filtering if calculations show they are needed; no op-amp has been selected.

The analog layout should keep sensor outputs short, separate sensitive analog routing from USB/SPI/digital switching, provide a deliberate analog/digital grounding strategy, and decouple the sensors, ADC reference, and supplies per datasheet guidance.

## 4. Acquisition and firmware architecture

### Acquisition

- Configure ADS131M08 for eight simultaneous channels: seven strings plus the selected auxiliary diagnostic source, at the target 32 kSPS output data rate.
- Use DRDY to identify completed conversion frames.
- Read complete channel frames over SPI using DMA where practical.
- Timestamp or sequence frames so the seven simultaneous samples remain aligned.
- Use bounded double/ring buffers. Acquisition must not wait for pitch processing.
- Detect and report missed DRDY events, SPI overruns, buffer overruns, clipping, and ADC faults.

At 32 kSPS, all eight channels produce 256,000 channel samples/second (224,000 string samples plus 32,000 auxiliary samples). The transport and processing budget must be measured on the actual Teensy implementation.

### Per-string signal processing

Each string has an independent state machine and tracker:

- Per-channel offset calibration and DC/common-mode removal, followed by digital conditioning as appropriate.
- Noise-floor and amplitude-envelope estimation.
- Pluck/onset detection.
- Fundamental-period estimation.
- Harmonic validation and octave-error rejection.
- Fractional-semitone pitch estimation.
- Pitch continuity and smoothing.
- Note release detection.
- Confidence/quality tracking.

Use a hybrid periodicity detector. YIN/autocorrelation-style methods are candidates; benchmark alternatives on real pickup recordings, especially low B and low E fundamentals, strong second harmonics, muted strings, vibrato, and simultaneous notes. Avoid committing to one algorithm until recorded-signal tests and analytical benchmarks demonstrate accuracy and latency.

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

Use the Teensy 4.0 native USB device interface configured as USB MIDI. The intended host interface is class-compliant USB MIDI; no custom desktop driver or serial-to-MIDI bridge should be required.

Use an MPE lower zone with one master channel and seven member channels:

| MIDI channel | Assignment |
|---|---|
| 1 | MPE master |
| 2 | High E |
| 3 | B |
| 4 | G |
| 5 | D |
| 6 | A |
| 7 | Low E |
| 8 | Low B (7-string extension) |

Each string independently emits Note On, Note Off, and 14-bit Pitch Bend on its member channel.

Initial pitch-bend sensitivity target: ±2 semitones, configurable. Configure the receiver's bend sensitivity using the appropriate RPN messages on member channels. Confirm actual MPE zone configuration and bend-range interoperability with target DAWs/plugins during integration testing.

Prioritize Note Off and Note On lifecycle events over redundant bend updates. Coalesce or rate-limit bend updates when needed, without losing note lifecycle messages. Initial bend update target is up to 100 Hz per active string, to be tuned based on measured tracking noise and USB event load.

## 6. Initial engineering targets (not yet validated)

| Metric | Initial target |
|---|---:|
| Simultaneous strings | 7 |
| ADC channels | 7 string + 1 diagnostic |
| ADC output data rate | 32 kSPS/channel |
| Aggregate channel sample rate | 224 kSPS |
| USB output | Class-compliant USB MIDI |
| MIDI expression | Independent pitch bend per string |
| Member channels | 2–8 |
| Initial bend range | ±2 semitones |
| Bend update target | Up to 100 Hz/member |
| Note-on latency | Target <15 ms where signal and filter latency permit |
| Sustained-note pitch error | Target within ±10 cents on clean signals |

These are design goals, not performance claims. In particular, the note-on latency target must include ADC filter delay, onset confirmation, pitch-estimation window length, processing, and MIDI transport.

## 7. Prototype and validation plan

1. **Controller bring-up:** verify Teensy USB MIDI enumeration and basic Note On/Off/Pitch Bend messages.
2. **ADC bring-up:** configure ADS131M08 clock, reference, gain, data rate, filter, SPI, DRDY, and fault reporting. Verify all channels with calibrated test signals.
3. **Analog channel design review:** calculate sensor bias point, output headroom, front-end noise/gain, frequency response, and ADC compatibility. Preserve per-channel adjustment/calibration provisions in the seven-channel design.
4. **Seven-channel acquisition:** demonstrate aligned seven-channel 32 kSPS acquisition without missed frames or buffer overruns.
5. **Single-string tracker:** measure note accuracy, octave errors, onset latency, bend noise, and release behavior from real pickup recordings.
6. **Polyphonic tracking:** test all seven strings simultaneously, including different note lengths and independent bend directions.
7. **MPE integration:** verify channel allocation, bend range, note lifecycle, and DAW/plugin interoperability.
8. **PCB design review:** finalize the seven-sensor mechanical stack-up, magnetic circuit, sensor orientation, analog front end, gain/filter values, grounding, power, reference, connectors, and mounting details. Check the calculated magnetic operating points and crosstalk budget before releasing PCB files.

### Required test cases

- Open strings and fretted notes across the seven-string guitar range, including the low B.
- Low B and low E fundamentals versus stronger second harmonics.
- Soft and hard plucks.
- Sustained notes, vibrato, half-step and whole-step bends.
- Bend release and string damping.
- Palm-muted and lightly muted strings.
- Simultaneous seven-note chords.
- Direct magnetic crosstalk from each neighboring string, plus sympathetic vibration (recorded and evaluated separately).
- Weak pickup output, clipping, cable noise, and electrical interference.
- USB disconnect/reconnect and recovery from acquisition faults.

Record latency distributions, pitch error in cents, false/missed notes, octave errors, bend noise, channel crosstalk, and acquisition overruns.

## 8. Explicitly deferred decisions

The following are intentionally not locked until measured or calculated:

- Exact magnet grade, dimensions, pole-piece/return-path geometry, sensor-to-magnet spacing, and magnetic isolation geometry. The Hall-sensor architecture is selected, but these mechanical/magnetic dimensions still require calculation.
- Op-amp part number and per-channel gain.
- Analog input topology and component values.
- ADS131M08 clock source, reference implementation, PGA gain, filter mode, and exact register configuration.
- Whether 32 kSPS is the best final rate versus a lower rate with lower filter delay/noise.
- Planned Teensy 4.0 ADC pin assignment is documented in [design note 004](hardware/design-notes/004-teensy-40-controller.md); SPI clock generation, pin-mux configuration, DMA implementation, and timing remain to be validated.
- Final pitch algorithm and its window/latency settings.
- PCB dimensions, connectors, shielding, and enclosure.

## 9. Architecture decision summary

**Selected direction:** nine physical DRV5055A2 Hall sensors (seven string + two outer ambient-reference) + seven independent string analog paths + matched passive ambient averaging + three-source differential AIN7 + ADS131M08 + Teensy 4.0 + native USB MIDI/MPE.

The external simultaneous-sampling ADC is part of the intended final acquisition architecture. The Teensy's internal ADC is not the primary pickup converter. The design remains a prototype specification until actual pickup measurements and latency/pitch tests validate the analog front end, ADC configuration, and tracking algorithm.


## Auxiliary diagnostic input

**AIN7 three-source diagnostic path:** AIN7 remains differential and is selected among (1) the OPA2320 calibration driver, (2) the external differential TRRS witness input, and (3) the averaged outer Hall reference against buffered VCM_1V65. U4 selects calibration versus witness; U6 selects that U4 pair versus ambient. AUX_SOURCE_SEL and active-low AUX_AMBIENT_SEL have pull-up defaults that select calibration safely during MCU reset. The ambient average is formed by R100/R101, each 10 kΩ matched 0.1%, for a nominal 5 kΩ Thevenin source resistance; it is routed from the sensor strip on J1 pin 17. See [design note 016](hardware/design-notes/016-nine-sensor-ambient-reference.md) and [design note 005](hardware/design-notes/005-channel-8-diagnostics.md).


## Current validation boundary

The 64 ms causal analysis window is the shortest candidate that passed the current synthetic pitch study's stated accuracy/latency criteria; it does not meet the product's initial <15 ms note-on target. The pitch-to-MIDI implementation must therefore develop an early causal onset path and refine pitch after note-on, while retaining the 64 ms result as a regression reference. See [the temporal benchmark](signal_processing/temporal_benchmark.md). Physical ADS131M08 acquisition and physical pickup performance have not been validated. The controller and sensor-strip PCBs remain unrouted placement studies; see [the hardware roadmap](docs/hardware-development-roadmap.md) for the ordered next stages.
