> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Nu Multi 7 compatibility investigation

**Status:** Compatibility target selected for investigation; electrical interface not yet released.  
**Primary product direction:** compact, self-contained controller. No Nexus-style external breakout box is part of this project.

## Goal

Allow a guitar already fitted with a Cycfi Nu Multi 7 to use this project's controller and pitch-to-MIDI firmware, without requiring replacement of the pickup. Treat Nu Multi as a supported alternate seven-channel sensor source, not as a reason to redesign or abandon the native Hall pickup.

The existing Hall Rev A design is frozen as the comparison baseline at [commit a6e7b510835b8fa5cc2430f014f11f00c6e1a060](https://github.com/mintymelinda/midi-pickup/commit/a6e7b510835b8fa5cc2430f014f11f00c6e1a060). See [baseline record](../../docs/baselines/2026-11-30-hall-rev-a-pre-nu-multi.md).

## What the vendor documents establish

Cycfi's [Nu Multi 7 product page](https://www.cycfi.com/product/nu-multi-7/) identifies a seven-string, 10.2 mm spacing configuration and describes active low-impedance pickups with integrated preamplification. Its product copy describes the capsule preamp as differential, but the official [Nu repository README](https://github.com/cycfi/nu/blob/master/README.md) describes the exposed preamp as single-ended, and the [internal breakout Eagle schematic](https://github.com/cycfi/nu/blob/master/internal_breakout/internal_breakout.sch) shows CH1–CH8 as single-ended signal nets referenced to a common GND. For controller integration, treat the guitar-side audio outputs as single-ended relative to the shared return unless the exact installed adapter revision proves otherwise.

Cycfi's [Nu Series technical project page](https://www.cycfi.com/projects/nu-series/) documents the capsule connector signals as GND, V+ (5 V clean regulated supply), and preamp output. It describes the Nu Multi as grouped Nu Modules and links the Nu7_Multi technical drawing and adapter-board design.

The [Nu v2 Capsule specification](https://www.cycfi.com/projects/nu-v2-capsule/) lists 5–18 V supply, 580–740 mV peak-to-peak output under its stated moderate-picking test, and 10 kΩ output impedance. These are capsule-family published figures, not a guarantee of the signal at every Nu Multi 7 assembly output or at an arbitrary cable/adapter.

Cycfi's published material is sufficient to justify an investigation, but it does **not** yet establish a safe, production-ready pin-for-pin connection to this controller. We must obtain and review the exact Nu Multi 7 drawing, adapter-board revision, connector orientation, power path, output reference/return, and any cable or breakout arrangement the user intends to use before assigning pins or applying power.

## Product and architecture constraints

- Keep the controller compact and self-contained. Do not add an external Nexus-like breakout enclosure.
- Keep the native seven-channel DRV5055A2 Hall pickup and its existing analog front end as the primary design.
- Treat Nu Multi as a separately selected input source. Reuse the existing ADC-side AC-coupling/VCM network if measured connector-level output and source impedance validate it.
- Keep seven string channels simultaneous and independent through the ADS131M08; channel 8 remains the calibration/witness/diagnostic path and is not repurposed as an eighth string.
- Reuse the existing ADS131M08, Teensy 4.0, DMA, frame validation, and downstream pitch-tracking infrastructure only where electrical and timing evidence supports it.
- Treat the accessible Nu Multi audio channels as single-ended relative to the cable's main ground, based on the official internal-breakout schematic; verify the user's installed adapter revision and cable continuity before wiring. Do not add a differential Nu input stage unless measurements or the exact adapter documentation demonstrate a differential connector output.
- Do not power a Nu Multi from the existing 3.3 V Hall sensor rail. The Nexus-GK 19-pin cable interface specifies 12–18 V on pins 16–17; the Nu v2 capsule itself specifies a clean regulated 5 V supply and 5–18 V operating range. The guitar-side internal breakout performs power conditioning/regulation, but its exact revision and current requirement must be confirmed before designing the controller's 12 V cable supply.
- Do not connect an unverified Nu output directly to the ADC. Confirm peak and common-mode limits, output impedance, grounding, cable behavior, protection, AC coupling/biasing, anti-aliasing, and ADC gain/headroom first.
- No firmware or CAD change in this compatibility track may silently alter native Hall defaults. Hall regression fixtures must continue to pass.

## Development sequence and acceptance gates

### Gate A — Interface discovery (no PCB pinout assumptions)

1. Retrieve the official Nu7_Multi drawing, adapter schematic, BOM, and relevant installation instructions from Cycfi's repository.
2. Identify the exact connector and pin numbers for all seven outputs, supply, signal ground, and power ground. Record connector viewing orientation and cable mapping.
3. Confirm the single-ended output and shared ground at the intended 19-pin cable interface against the user's installed adapter revision and cable continuity; trace the actual signal return and any output protection/series impedance.
4. Confirm required supply voltage/current and whether the user's existing installation includes the Nu adapter board or only the pickup assembly.
5. Produce a reviewed interface-control document with source revision and unresolved questions.

**Exit:** every conductor has a documented function and reference; no inferred or guessed pin assignments remain.

### Gate B — Analog compatibility design

1. Model the published 580–740 mVpp capsule output as a bounded source scenario, while explicitly separating this published capsule test condition from guaranteed Nu Multi output limits.
2. Check the ADS131M08 differential full-scale and common-mode constraints, gain options, AC-coupling/bias network, anti-alias response, input impedance, protection leakage/capacitance, and worst-case overdrive.
3. Determine whether the existing Hall input network can be shared safely or whether a small selectable input-conditioning stage is required.
4. Evaluate Nu supply generation, filtering, sequencing, fault protection, and current budget without injecting supply noise into the Hall/ADC analog rails.
5. Keep any required adaptation on the controller PCB or a compact in-guitar adapter; do not create a separate floor/breakout box.

**Exit:** reviewed schematic and calculations demonstrate safe ADC pin limits and adequate signal headroom across bounded cases; simulation evidence is labelled as simulation, not measurement.

### Gate C — Firmware and signal-processing compatibility

1. Introduce an explicit sensor/input profile boundary. The acquisition frame remains sensor-neutral: seven simultaneous signed channels plus the independent auxiliary channel.
2. Add Nu-specific scaling, polarity, offset, and calibration metadata only when supported by measurements or documented interface facts.
3. Keep pitch tracking shared; do not fork the tracker into Hall and Nu implementations.
4. Extend the deterministic corpus with Nu-like audio waveforms, including the published output-level scenario, low fundamentals, strong harmonics, decay, noise, hum, clipping, and seven-string simultaneous cases.
5. Compare tracker accuracy, onset latency, bend tracking, false notes, and CPU budget against the unchanged Hall baseline corpus.

**Exit:** all existing Hall regression tests remain unchanged and passing; Nu profile tests are independently identifiable; synthetic performance is not presented as real Nu hardware validation.

### Gate D — Prototype and bench validation

1. Build a protected seven-channel interface prototype with verified connector wiring and current-limited power.
2. Measure all seven outputs at the intended controller connector with a scope/audio analyzer, including idle noise, peak output, common-mode/reference behavior, crosstalk, and power-up/down transients.
3. Capture real Nu Multi recordings and add them as a separately licensed/permissioned test corpus.
4. Verify ADC clipping margin, noise, channel alignment, pitch error, latency, and bend tracking.
5. Only after bench evidence, update the production PCB and claim Nu Multi 7 compatibility.

## Explicit non-goals

- Recreating the Nexus-GK external breakout enclosure or requiring an external audio interface.
- Requiring the native Hall pickup board to use the 19-pin connector or cable.
- Requiring a new 19-pin cable when a user's existing compatible cable can be reused.
- Assuming the Nu Multi 7 pickup assembly itself terminates in the Nexus-GK 19-pin connector; the documented 19-pin interface belongs to the Nexus-GK guitar connection and must be traced through the user's actual harness/adapter.
- Replacing the Hall pickup as the primary product.
- Claiming compatibility based only on the Nu Multi product description or synthetic signals.
- Reusing Cycfi hardware CAD without preserving its CC BY-SA 4.0 attribution/share-alike obligations. Any reused hardware design must be tracked separately from original project design work.

## References

- [Nu Multi 7 product page](https://www.cycfi.com/product/nu-multi-7/)
- [Nu Series technical documentation and Nu7_Multi drawing links](https://www.cycfi.com/projects/nu-series/)
- [Nu Multi project and license information](https://www.cycfi.com/projects/nu-multi/)
- [Nu v2 Capsule electrical specifications](https://www.cycfi.com/projects/nu-v2-capsule/)
- [Cycfi Nu hardware/software source repository](https://github.com/cycfi/nu)


## 19-pin Nexus-compatible interface clarification

Cycfi's [Nexus-GK documentation](https://www.cycfi.com/wp-content/uploads/2020/06/Nexus-GK.pdf) documents a 19-pin LEMO-compatible guitar interface. The published assignment is:

| Pins | Nexus-GK guitar-interface function | Rev A treatment |
|---|---|---|
| 1–6 | Audio channels 1–6 | Nu string inputs 1–6 |
| 7–9 | Audio channels 7–9; 7–8 are available for Nu Multi 7/8 | Nu string input 7 on pin 7; pins 8–9 reserved pending exact assembly wiring |
| 10–15 | Control voltage / switch channels | Reserved; not needed for initial seven-string pitch capture |
| 16–17 | 12–18 V DC supply | Candidate 12 V Nu supply feed from controller |
| 18–19 | Main ground | Dedicated Nu return |
| Shell | Cable shield | Chassis/shield strategy to be reviewed against enclosure and grounding plan |

This pin table is **Nexus-GK cable-interface evidence**, not a verified Nu Multi 7 internal connector pinout. The controller should reserve an integrated 19-pin input interface so an existing compatible cable can be reused, but connector part number, mating gender, orientation, cable continuity, and Nu Multi 7 adapter-board revision must be confirmed before assigning the final PCB footprint or applying power.

The 19-pin connector is controller-side only and should be an optional population variant. The native Hall sensor board will retain a low-cost 2×10, 2.54 mm interface; no 19-pin connector or cable is used by the native pickup module.

## Revised Rev A dual-input direction

- Keep the existing seven Hall channels and their analog conditioning as the native input path.
- Reserve seven source-select links ahead of the existing seven AC-coupled ADC input networks. Each channel can be configured for Hall or Nu input without adding seven active analog mux channels. The selection method must be made safe against simultaneously bridging both sources; a three-pad solder-select footprint is the current low-cost candidate.
- Route Nexus-compatible audio channels 1–7 from the 19-pin connector to the Nu side of those source selectors. Preserve channels 8–9 and control pins 10–15 as reserved, not silently repurposed.
- Add a separately filtered and current-limited Nu supply domain. The Nexus reference specifies 12–18 V on pins 16–17; a nominal 12 V rail is the candidate. The existing +3V3_A Hall rail must never power the Nu pickup.
- Evaluate a 5 V-to-12 V boost stage with post-filtering from the controller's available 5 V supply. Do not freeze the converter, compensation, current limit, or output filter until the measured load and conducted-noise budget are reviewed.
- Keep the ADS131M08, Teensy and downstream acquisition path shared. Nu input conditioning may reuse the existing AC coupling, VCM bias and ADC filter only after connector-level output reference, amplitude, and source impedance are verified.
- Create a separate native Hall sensor PCB with seven DRV5055A2 devices, seven local bypass capacitors, and the existing inexpensive 2×10 sensor-array interface. Use 10.2 mm only as a provisional nominal string pitch; final placement follows the target guitar measurement.


## Confirmed signal-reference evidence from Cycfi source

The official [Cycfi Nu repository README](https://github.com/cycfi/nu/blob/master/README.md) describes the exposed capsule preamp as single-ended. The source [internal_breakout/internal_breakout.sch](https://github.com/cycfi/nu/blob/master/internal_breakout/internal_breakout.sch) shows separate Nu capsule connectors with V+, GND and channel output, and the CH1–CH8 nets return to the breakout's common GND. This supports a single-ended audio interface at the guitar-side breakout, not seven differential signal pairs.

The official Nexus-GK documentation then carries those audio channels over the 19-pin cable with shared main ground. The existing controller's AC-coupled, VCM-biased single-ended input topology is therefore a plausible shared ADC-side network for both Hall and Nu sources. It remains conditional on verifying the actual installed Nu Multi 7 adapter revision, connector-level peak output and power draw.

The source repository's internal-breakout schematic is an older Eagle design and must not be assumed to match every current Nu Multi 7 revision. It is evidence for the signal topology, not a substitute for inspection of the user's actual installation.
