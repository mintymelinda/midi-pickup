# Synthetic Circuit Contract — Hall Observations to USB MIDI

**Status:** Active logical circuit contract with a first Hall/ADC candidate topology under synthetic validation.  
**Authority:** [Synthetic Circuit and Oscillator Validation Roadmap](../../docs/synthetic-validation-roadmap.md).  
**Not included:** package/footprint assignment, PCB outline, placement, routing, mechanical geometry, fabrication data, or a released KiCad implementation.

## 1. System boundary

The intended instrument observes seven vibrating strings independently and produces USB MIDI/MPE. The physical strings are the oscillators. The Hall array and analog/electronic chain provide observations; the DSP maintains an oscillator-state estimate and translates that state into MIDI events. The system does not synthesize audio internally as its product function.

## 2. Logical signal flow

```mermaid
flowchart LR
  subgraph Strings[Physical instrument]
    S1[String 1]
    S2[String 2]
    S3[String 3]
    S4[String 4]
    S5[String 5]
    S6[String 6]
    S7[String 7]
  end
  subgraph Sensors[Nine independent Hall observations]
    H0[Outer reference L]
    H1[Hall 1]
    H2[Hall 2]
    H3[Hall 3]
    H4[Hall 4]
    H5[Hall 5]
    H6[Hall 6]
    H7[Hall 7]
    H8[Outer reference R]
  end
  Strings --> Sensors
  Sensors --> AFE[Per-channel analog conditioning]
  AFE --> ADC[Simultaneous ADC acquisition]
  ADC --> DSP[Seven oscillator-state estimators + shared interference model]
  DSP --> Events[Note / bend / release event policy]
  Events --> MIDI[USB MIDI / MPE]
```

The diagram is a functional signal contract, not a physical placement diagram.

## 3. Sensor-array channel semantics

| Logical position | Role | Requirement |
|---:|---|---|
| 0 | Outer reference left | Separate measurement; never summed into a string channel before conversion |
| 1–7 | Seven string observations | One independent measurement per physical string |
| 8 | Outer reference right | Separate measurement; never summed into a string channel before conversion |

The current investigation uses nine sensing positions with nominal 10.2 mm centre spacing. This is a conceptual sensing-array constraint only; it does not define a PCB outline, sensor footprint, package, or mounting arrangement.

## 4. Hall sensor and ADC candidate

### Hall sensor candidate

The current baseline is nine identical DRV5055-family linear Hall observations operated from a regulated 5.0 V sensor rail, with DRV5055A2 retained as the reference variant and DRV5055A3 promoted to an explicit comparison. A2 gives 50 mV/mT typical sensitivity and a ±42 mT minimum linear sensing range at 25°C; A3 gives 25 mV/mT typical sensitivity and a ±85 mT minimum range. A3 may provide more robust field headroom under the current ±36 mT design assumption. Neither suffix is released; see the [DSP-aligned parts audit](../../docs/dsp-aligned-parts-audit.md).

The synthetic design target is deliberately guarded to ±36 mT until the actual magnetic bias and vibration envelope are identified. This is a design assumption, not a measurement of the physical instrument.

| Parameter | Candidate input | Provenance |
|---|---:|---|
| Sensor supply | 5.0 V ±1% | Design target; not a selected regulator |
| Quiescent output at 5 V | 2.43–2.57 V | Datasheet min/max at 25°C |
| Sensitivity | 50 mV/mT typical; 47.5–52.5 mV/mT | Datasheet typical and tolerance |
| Linear field range | ±42 mT | Datasheet minimum linear sensing range at 25°C (per footnote) |
| Design operating field | ±36 mT | Guarded design assumption |
| Linear output swing | 0.2 V to VCC − 0.2 V | Datasheet characteristic |
| Bandwidth | 20 kHz typical | Datasheet typical |
| Propagation delay | 10 µs typical | Datasheet typical |
| Input noise density | 130 nT/√Hz typical | Datasheet typical |
| Integrated input noise | 0.12 mTpp typical | Datasheet typical |

The Hall transfer is represented as:

[
V_H(t) = alpha V_{CC} + S_H B_perp(t)
]

where (alpha) is the ratiometric quiescent fraction, (S_H) is sensitivity, and (B_perp) is magnetic flux density perpendicular to the sensing axis. The model sweeps the quiescent ratio, sensitivity, rail and field limits. Hall output is not assumed to be proportional to string displacement outside the local calibrated field range.

### ADC candidate

The first uniform-channel ADC candidate is TI ADS9324:
- Sixteen simultaneous-sampling 16-bit SAR channels.
- Up to 1 MSPS per channel.
- Single-ended and differential input modes.
- 1 MΩ analog input resistance.
- Single-ended ±5 V range with ±2.5 V common-mode limit.
- 25.5 kHz typical low-bandwidth analog input filter and 6.2 µs typical phase delay.
- 87 dB typical SNR in single-ended low-bandwidth ±5 V mode.
- 5 V and 1.8 V analog supplies, plus 3.3 V-compatible digital I/O.

This is a **candidate**, not a final part selection. The ADS9308V8I remains a comparison alternative; its eight voltage-sense/eight current-sense input partition is less uniform for nine equivalent Hall voltage signals and TI currently marks it PREVIEW.

### Channel assignment

| ADC channel | Signal | ADC mode |
|---:|---|---|
| AIN1–AIN7 | Seven independent string Hall sensors | Single-ended ±5 V |
| AIN8 | Left outer Hall reference | Single-ended ±5 V |
| AIN9 | Right outer Hall reference | Single-ended ±5 V |
| AIN10 | 5 V sensor-rail monitor (1:2 divider) | Single-ended ±5 V |
| AIN11–AIN16 | Reserved | Unassigned |

No string signals are averaged or summed before conversion. The outer reference channels remain independent; shared ambient estimation happens in DSP after simultaneous acquisition.

## 5. Per-channel analog conditioning candidate

Each of the nine sensor channels uses the same logical two-pole passive filter:

- DRV5055A2 baseline (or A3 comparison) OUT to ADC AINnP through two series resistors, 680 Ω each.
- 3.3 nF from the midpoint between the resistors to analog ground.
- 3.3 nF from the ADC-side node to analog ground.
- ADC AINnM held at analog ground through a 1.47 kΩ source-matching resistor.
- ADS9324 1 MΩ input resistance included as the final-stage load in the transfer model.

The nominal matching calculation uses a **100 Ω sensor output-resistance assumption**:

[
100 Omega + 680 Omega + 680 Omega = 1.46 	ext{k}Omega
]

A 1.47 kΩ negative-input return is within 0.7% of that source impedance. The actual DRV5055 output resistance is not established by the model; it is swept as an assumption and must be replaced by a sourced or measured value before circuit closure.

The external network is represented by an exact two-node passive small-signal transfer function with the ADC input load. The Hall sensor's 20 kHz bandwidth and ADC's 25.5 kHz low-bandwidth filter are represented by first-order approximations. The model must not be described as a vendor macromodel or a full parasitic simulation.

### ADC headroom and common mode

At the ±36 mT design field limit, the current tolerance model gives Hall output bounds of approximately 0.516–4.486 V across sensor rail, quiescent and sensitivity corners. In single-ended mode with AINnM at ground, the largest common-mode voltage is approximately 2.243 V, below the ±2.5 V limit. The positive input remains more than 0.5 V below the +5 V range limit.

The ADS9324 datasheet recommends matching external source impedance between AINnP and AINnM to reduce input offset error; the current passive network includes that return path.

### Sensor rail monitor

AIN10 samples the 5 V sensor rail through a 10 kΩ / 10 kΩ divider. The ADS9324's 1 MΩ input loads the divider, so the modeled ratio is approximately 0.4975 rather than ideal 0.5. A 4.99 kΩ return resistor is used on AIN10M to match the divider's approximately 5 kΩ Thevenin impedance. The loaded divider ratio, resistor tolerances and ADC input-resistance tolerance remain explicit in calibration and corner analysis.

## 6. Sample rate and transport budget

The current candidate sample rate is 96 kSPS per channel:
- 48 kHz Nyquist.
- Approximately 1.5 dB nominal combined attenuation at 8 kHz.
- Approximately 22 dB nominal combined attenuation at the 48 kHz Nyquist point.
- The 64 kSPS comparison only provides about 14 dB combined attenuation at its 32 kHz Nyquist point and fails the current 20 dB alias-guard target.
- 128 kSPS provides greater alias margin at higher data throughput.

At 96 kSPS and 16 bits, ten active channels (nine sensors plus rail monitor) represent 15.36 Mbit/s raw. All sixteen channels represent 24.576 Mbit/s raw, or 6.144 Mbit/s per lane with four data lanes, before protocol overhead.

The sample rate and data-lane configuration remain candidates until converter timing, serialized frame details and oscillator-estimator requirements are reconciled.

## 7. DSP and MIDI interface

The DSP receives aligned sensor observations and maintains seven independent oscillator states. Each state exposes at least phase, fundamental frequency, frequency trajectory, harmonic modal amplitudes/phases, damping, residual and uncertainty.

The MIDI layer consumes state transitions, not raw sample buffers. It independently handles note-on, note-off, note identity and continuous pitch bend. Seven-string MPE channel allocation remains the external output convention. The MIDI layer must not be coupled to any one estimator implementation.

## 8. Synthetic validation requirements

The schematic and co-simulation must cover:
1. DC and transient operating points, startup and recovery.
2. Per-channel transfer function and tolerance corners.
3. Sensor field operating range, output swing and ADC headroom.
4. ADC common-mode and single-ended input-range validity.
5. Noise and effective-resolution budget with explicit model limitations.
6. Adjacent-channel coupling, common-mode ambient response and channel mismatch.
7. Anti-alias response and phase/group delay.
8. Seven-string polyphonic input, bend/vibrato, pluck/release, and negative transient/noise fixtures.
9. End-to-end event accuracy and latency through USB-MIDI event generation (host model first).

## 9. Parameter provenance

Every parameter in the schematic and simulation files must carry one of these labels: datasheet limit, datasheet typical, candidate value, calculated value, assumed range, or unresolved. The model and report must retain provenance and sweep limits. Historical Rev A values may be used as comparison points only; they are not selected values for this contract.

**Current detailed candidate:** [Hall front-end and ADC candidate](hall-afe-candidate.md).  
**Sensor source:** [TI DRV5055 datasheet, Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf).  
**ADC source:** [TI ADS9324 datasheet, SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf).

No part, topology or analog value is a released hardware selection until the roadmap's synthetic co-validation gates close.
