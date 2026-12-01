> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Rev A dual-input controller and native pickup PCB

**Status:** Architecture decision / CAD planning. No connector footprint, Nu power converter, source selector or new board is fabrication-released.

## Product split

Rev A consists of two physical boards:

1. **Controller/ADC board** — Teensy 4.0, ADS131M08, seven analog input networks, calibration/witness channel, UI and two mutually exclusive pickup-source options.
2. **Native Hall pickup board** — eight DRV5055A2 sensors, eight local bypass capacitors, and an inexpensive 2×10 sensor-array connector.

The native Hall board does not use the 19-pin connector or cable. Its controller connection remains the existing 2×10, 2.54 mm interface. The sensor centers are fixed at **10.2 mm centre-to-centre pitch** for this design increment: eight centers span **71.4 mm** from first to eighth. The board outline is 87.4 mm × 20 mm to provide provisional edge margin; final guitar fit, sensor-to-string alignment, and mounting still require measurement.

## 19-pin interface: what it is and is not

Cycfi's [Nexus-GK documentation](https://www.cycfi.com/wp-content/uploads/2020/06/Nexus-GK.pdf) describes a 19-pin LEMO-compatible guitar interface. It is the cable interface used by Nexus-GK to carry analog audio, control and power. It is **not yet established as the direct connector on every Nu Multi 7 assembly**.

| Pin(s) | Published Nexus-GK function | Rev A plan |
|---|---|---|
| 1–6 | Audio 1–6 | Candidate Nu string inputs 1–6 |
| 7–9 | Audio 7–9; 7–8 usable for Nu Multi 7/8 | Pin 7 candidate string 7; pins 8–9 reserved |
| 10–15 | Control voltage / switches | Reserved for later |
| 16–17 | 12–18 V DC | Candidate 12 V pickup supply |
| 18–19 | Main ground | Nu return |
| Shell | Cable shield | Chassis/shield review required |

The connector is reserved on the controller side to permit reuse of a user's existing compatible cable. A plausible PCB-mount candidate is LEMO EGG.2B.319.CLN: 19 contacts, 2B shell, fixed panel receptacle, straight PCB contacts and one-key orientation. It is not selected until the user's cable plug part number/keying and the Nexus connector drawing are matched. The LEMO part is expensive, so the 19-pin receptacle must remain an optional controller assembly variant; evaluate a third-party 2B.319-compatible panel receptacle only after mating tests. The actual mating connector, gender, keying, pin-view orientation, cable continuity and Nu Multi 7 adapter revision must be verified before selecting a PCB footprint or connecting power. No cable wiring should be inferred from connector photos or pin count alone.

## Analog architecture

The existing seven Hall channels each have an AC-coupling capacitor, 1 MΩ VCM bias, matched 1 kΩ input legs and 10 nF differential filter. Cycfi's official Nu source repository describes single-ended preamp outputs, and its internal-breakout schematic shows CH1–CH8 referenced to common GND. The first candidate is therefore to keep those ADC-side networks shared and select the single-ended source ahead of each coupling capacitor.

- One three-pad solder-select link per string: Hall source / ADC-side node / Nu source.
- Exactly one side is bridged per channel. Do not bridge both.
- The source-selection links are passive and do not require seven analog mux IC channels.
- Hall remains the default populated selection.
- The Nu path must be checked for source impedance, maximum output, output reference/return, clipping margin and cable transient behavior before the shared network is approved. Do not assume seven differential output pairs at the 19-pin connector.
- Preserve the ADS131M08 channels 0–6 for the seven strings and channel 7 for the existing calibration/witness function.

A passive selector is preferred for Rev A because the product needs one pickup source at a time, not simultaneous Hall and Nu acquisition. If firmware-controlled switching or hot-plug switching becomes a requirement, re-evaluate this decision.

## Nu power architecture

The capsule-family Nu v2 documentation lists 5–18 V supply, 10 kΩ output impedance and 450 µA quiescent current per capsule under its published specification. Those values are useful design references, not a verified worst-case load for the assembled Nu Multi 7 and cable. The older internal-breakout schematic includes its own regulated capsule supply; do not assume the user's installed revision uses that exact regulator or voltage.

- Reserve a separate Nu supply rail; never connect the Nu supply pins to +3V3_A.
- Nominal 12 V is the candidate because it falls within the capsule-family range and the Nexus-GK interface documents 12–18 V on pins 16–17.
- Evaluate a 5 V-to-12 V boost converter followed by filtering, soft-start and current limiting.
- Establish the actual assembled pickup current, startup transient and permitted supply range before choosing the converter and protection.
- Keep switching-current loops and the boost node away from the ADS131M08 inputs, VCM and reference circuitry.
- Include a hardware disable/current-limit strategy so a cable fault cannot collapse the controller's 5 V/3.3 V rails.

No power is to be applied through the 19-pin interface until cable and pickup wiring have been continuity-checked against the correct documentation and a current-limited bench supply.

## Native Hall sensor PCB placement study

The native sensor-strip CAD must contain exactly eight sensor positions. The corrected placement study contains:

- U_H1–U_H8: eight DRV5055A2QDBZR, SOT-23-3 sensor footprints.
- C100–C107: eight 100 nF X7R local bypass capacitors, one at each sensor.
- J1: 2×10, 2.54 mm connector; the eighth output is `/HALL_8` on pin 19, with AGND on pin 20.
- Sensor centers at X = 8.0, 18.2, 28.4, 38.6, 48.8, 59.0, 69.2 and 79.4 mm: exactly 10.2 mm pitch and 71.4 mm total center span.
- Provisional 87.4 mm × 20 mm board outline; no magnets, pole pieces, guitar-specific mounting holes or final enclosure assumptions until the target guitar is measured.

The exact sensor orientation relative to the strings, magnet geometry, sensor-to-string gap, mounting height, connector insertion direction, and strain relief remain mechanical design inputs. The board is a placement study until those are resolved and routing/DRC are complete.

### Eight-channel controller gap

The eighth sensor output is now carried as `/HALL_8` on sensor-strip J1 pin 19 and passed through controller J1 pin 19. This prevents the eighth output from being tied to AGND at the controller connector. **It is not yet an eighth conditioned ADC channel.** The controller currently has seven Hall input networks and uses ADS131M08 channel 8 for the calibration/witness selector. A complete eight-string instrument therefore still requires an explicit channel-8 architecture decision: make AIN7 the eighth string and relocate/remove the calibration/witness function, or select a different ADC/architecture. Do not treat the current controller as eight-string-capable until that work is completed and checked in the exported netlist.

## Required verification sequence

1. Obtain the exact Nu Multi 7 drawing, adapter PCB revision, connector drawing and cable continuity map for the intended installation.
2. Verify whether the user's cable is actually the Nexus-GK 19-pin LEMO-compatible cable and confirm mating gender/keying and pin-1 view.
3. Measure or obtain connector-level Nu output range, reference, output impedance, current draw and supply limits.
4. Model the shared input network at worst-case Nu output and verify ADS131M08 absolute maximum, common-mode, full-scale and anti-alias constraints.
5. Calculate the boost converter and post-filter for seven capsules, startup, hot-plug, current limit and conducted/radiated noise.
6. Place and route both boards only after the exact connector mechanics and physical envelope are known.
7. Bench test with current-limited power and actual Nu hardware before enabling Nu as a production profile.

## Evidence boundaries

- **Vendor-documented:** Nexus-GK 19-pin cable pin functions; Nu capsule-family specifications.
- **Architecture decision:** separate low-cost Hall connector; eight sensor footprints at 10.2 mm pitch; eighth output pass-through on J1 pin 19; controller-side 19-pin compatibility provision; passive per-channel source selection candidate.
- **Not yet verified:** direct Nu Multi 7 connector mapping, cable compatibility, assembly-level output limits/current, exact connector part, boost converter selection, mechanical fit.
- **Not yet performed:** routed dual-board CAD, eighth Hall-to-ADC channel integration, power integrity simulation, connector hot-plug tests, Nu bench capture or fabrication release.

## References

- [Cycfi Nu Multi 7](https://www.cycfi.com/product/nu-multi-7/)
- [Cycfi Nu technical project](https://www.cycfi.com/projects/nu-series/)
- [Cycfi Nu capsule specifications](https://www.cycfi.com/projects/nu-capsule/)
- [Cycfi Nexus-GK documentation (19-pin interface)](https://www.cycfi.com/wp-content/uploads/2020/06/Nexus-GK.pdf)
- [Cycfi Nu hardware repository](https://github.com/cycfi/nu)


## Single-ended signal topology evidence

Cycfi's official [Nu repository README](https://github.com/cycfi/nu/blob/master/README.md) calls the integrated capsule preamp single-ended. The official [internal breakout schematic](https://github.com/cycfi/nu/blob/master/internal_breakout/internal_breakout.sch) shows individual capsule connectors with V+, GND and signal, and CH1–CH8 routed as single-ended nets referenced to a shared GND. The Nexus-GK 19-pin interface then carries the audio channels and main ground.

This means Rev A does not need seven extra differential receiver stages merely to accept the published Nexus-style audio interface. A passive per-channel source selector ahead of the existing Hall AC-coupling/VCM network remains the leading low-component-count option. Confirm the exact installed Nu Multi 7 adapter revision and measured output levels before finalizing the network.

## Optional connector population

The 19-pin interface is a Nu-compatibility option, not a cost imposed on every native Hall build. Keep the connector and its power domain as an optional controller assembly variant if mechanical design permits. The native Hall controller build must remain usable with the 19-pin connector unpopulated; the native pickup PCB never uses it.


## 19-pin connector mechanical candidate

The Nexus main-board reference design includes a 19-pin circular PCB footprint named 19PIN_LEMO. The LEMO catalog offers EGG.2B.319.CLN as a 19-contact fixed panel receptacle with straight PCB contacts, a 2B shell, one-key orientation and an M15 panel hole. This is a **candidate only**: the exact plug on the user's existing cable must be identified, and the pin numbering/orientation must be compared against the manufacturer's drawing before importing or authoring a footprint.

The branded receptacle is a meaningful BOM cost. Keep it optional so a Hall-only controller can omit it. The native Hall pickup PCB must never include this connector. A low-cost third-party 2B.319-compatible receptacle is worth evaluating, but compatibility must be physically tested against the user's cable before it is approved.

Reference: [LEMO EGG.2B.319.CLN](https://www.lemo.com/int_en/solutions/originals/b-indoor-keyed/egg-2b-319-cln.html).
