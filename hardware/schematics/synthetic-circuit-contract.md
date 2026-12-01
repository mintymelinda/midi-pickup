# Synthetic Circuit Contract — Hall Observations to USB MIDI

**Status:** Active logical circuit contract for synthetic validation.  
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

## 4. Hall sensor observation model

For the current DRV5055A2 candidate, the synthetic model uses the datasheet's nominal 3.3 V sensitivity and linear magnetic range as starting parameters:

[
V_H(t) = V_{0} + S_H B_perp(t)
]

Where (V_0) is the nominal zero-field output, (S_H) is the sensitivity, and (B_perp) is the magnetic flux density perpendicular to the package's sensing face.

The current host model defaults to 3.3 V supply, 50% zero-field output, 30 mV/mT sensitivity, and ±44 mT nominal linear field range. These are model inputs from the candidate sensor datasheet, not verified in-circuit operating points. The model must sweep sensor supply, static magnet bias, vibration field, sensitivity tolerance, temperature assumptions and output headroom. Hall output is not assumed to be proportional to string displacement over all geometry or operating points.

## 5. Analog conditioning requirements

Each sensor observation must retain a separately traceable analog path through:
- Sensor supply and local bypassing.
- DC operating point and common-mode handling.
- DC rejection / AC coupling where the chosen ADC input topology requires it.
- Gain or attenuation, selected from the sensor signal/noise and ADC headroom budget.
- Anti-alias filtering, with magnitude and phase response documented.
- Input protection and loading analysis.
- Test/measurement access represented logically in the schematic.

A shared reference or bias network may be used only after source impedance, noise coupling, settling, loading and channel interaction have been calculated and simulated. No string signal may be pre-summed.

## 6. Conversion and digital interface requirements

The logical acquisition block must support at least nine simultaneous observations (seven strings plus two outer references). A single simultaneous-sampling 16-channel converter is the preferred architecture to investigate, but no ADC part is selected by this contract. The following remain open until the circuit and synthetic tests close them:
- ADC input class and topology (voltage/current, single-ended/differential, common-mode range).
- Input full scale, PGA/gain, effective resolution and noise at the required data rate.
- Sample rate, filter mode, group delay, startup settling and channel synchronization.
- Data lanes, framing, CRC/status, clock, DRDY and fault handling.
- Reference, analog/digital supply domains, current and startup behavior.

Do not use a preview/unavailable part as an assumed final component. The exact converter must be selected from an electrically complete and synthetically tested trade study.

## 7. DSP and MIDI interface

The DSP receives aligned sensor observations and maintains seven independent oscillator states. Each state exposes at least phase, fundamental frequency, frequency trajectory, harmonic modal amplitudes/phases, damping, residual and uncertainty.

The MIDI layer consumes state transitions, not raw sample buffers. It independently handles note-on, note-off, note identity and continuous pitch bend. Seven-string MPE channel allocation remains the external output convention. The MIDI layer must not be coupled to any one estimator implementation.

## 8. Synthetic validation requirements

The schematic and co-simulation must cover:
1. DC and transient operating points, startup and recovery.
2. Per-channel transfer function and tolerance corners.
3. Sensor field operating range, output swing and ADC headroom.
4. ADC common-mode/differential input validity.
5. Noise and effective-resolution budget with explicit model limitations.
6. Adjacent-channel coupling, common-mode ambient response and channel mismatch.
7. Anti-alias response and phase/group delay.
8. Seven-string polyphonic input, bend/vibrato, pluck/release, and negative transient/noise fixtures.
9. End-to-end event accuracy and latency through USB-MIDI event generation (host model first).

## 9. Parameter provenance

Every parameter in the schematic and simulation files must carry one of these labels: datasheet limit, datasheet typical, selected design value, calculated value, assumed range, or unresolved. The model and report must retain provenance and sweep limits. Historical Rev A values may be used as comparison points only; they are not selected values for this contract.

**Candidate sensor datasheet:** [TI DRV5055](https://www.ti.com/lit/ds/symlink/drv5055.pdf).  
**Historical ADC reference only:** [TI ADS131M08](https://www.ti.com/product/ADS131M08). This is not the selected converter for the current reset design.
