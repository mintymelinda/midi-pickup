> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Rev A Master Assembly — System and Interface Control

**Revision:** 0.1  
**Status:** Stage 0 working contract; open interfaces are explicitly marked  
**Governing roadmap:** [Rev A Integrated Master Assembly Roadmap](rev-a-integrated-master-assembly-roadmap.md)

This document translates the roadmap into a system boundary and an initial signal/interface contract. It is not a released schematic, connector pinout, or BOM. No exact ADC or mating interconnect part is approved here.

## 1. System boundary

The manufacturing deliverable is one integrated master PCB assembly containing two functional regions. Both regions are designed and populated together, then separated at the approved mechanical breakaway boundary. Once separated, they remain connected by the designed electrical interconnect.

**Preferred signal flow (not yet frozen):**

- Pickup region: 9 identical Hall sensors → 9 equivalent local analog cells → pickup-side simultaneous-sampling ADC → high-speed digital + power/control interconnect.
- Main region: Teensy 4.0 → acquisition/DSP/MIDI + UI handling → USB MIDI.
- Nu input: 19-contact connector → protection, conditioning and dedicated Nu supply → coordinated 7-channel Nu/native-Hall source selection → selected string channels at the pickup-side ADC.
- Witness: controller-side TRRS jack → ESD and analog conditioning → defined, time-aligned ADC channel. A conditioned differential analog pair to the pickup-side ADC is the preferred path; a separate controller ADC is a gated fallback.

The Nu and witness analog paths travelling from the controller region to the pickup-side ADC must be proven against the interconnect pin budget and signal-integrity constraints before schematic release.

## 2. Controlled requirements

| ID | Requirement | Current contract | Status / evidence needed |
|---|---|---|---|
| MECH-001 | Sensor count | Exactly nine identical Hall sensors | Fixed |
| MECH-002 | Sensor pitch | 10.2 mm centre-to-centre, all nine positions | Fixed |
| MECH-003 | Sensor span | 81.6 mm first-to-ninth; 61.2 mm across the middle seven | Derived from fixed count/pitch |
| MECH-004 | Sensor roles | Left reference, High E, B, G, D, A, Low E, Low B, right reference | Fixed ordering; independent signals |
| ELEC-001 | Analog channel independence | Nine distinct Hall analog channels; no averaging/summing of outer references | Fixed |
| ELEC-002 | Hall support | Equivalent analog-support cell local to each Hall sensor | Values/topology gated by sensor+ADC calculations |
| ELEC-003 | Conversion location | ADC is on the pickup/sensor region | Fixed system partition |
| ELEC-004 | ADC selection | Prefer one 16-channel simultaneous-sampling ADC | Exact part, input class, noise, delay, frame and availability open |
| ELEC-005 | Sensor link | Sampled digital data and required controls pass to main board | Connector, data lanes, pins, rails and returns open |
| ELEC-006 | Witness | TRRS jack and all input support stay on main board | Sampled channel and analog return path open |
| ELEC-007 | Nu source | 19-contact controller-side input supports seven-channel Nu alternate source | Exact cable/adapter mapping and connector MPN open |
| ELEC-008 | Source selection | Select all seven Nu channels or all seven native Hall channels as one profile | Safe reset state, back-power prevention and switching behavior open |
| CTRL-001 | MCU | Teensy 4.0 module | Fixed module choice; final GPIO map open |
| UI-001 | Encoders | Two separate headers, each with A/B/common and pushbutton support | Header pin order/connector MPN open |
| UI-002 | OLED | Dedicated display header | I²C is a candidate; pinout/voltage/connector open |
| MFG-001 | CAD source of truth | One integrated schematic project and one master PCB file | Required release format |
| MFG-002 | Assembly | Both regions routed and populated on one master assembly before separation | Required release condition |
| MFG-003 | Post-separation connection | Functional connector or short harness; breakaway tabs are mechanical only | Connector and depanelization process open |

## 3. Sensor channel mapping

The following left-to-right role order retains the established physical channel assignment while adding independent outer reference channels:

| Position | Existing reference | Signal role | Acquisition treatment |
|---:|---|---|---|
| 1 | U_H1 | Left outer reference | Independent ADC input |
| 2 | U_H2 | High E | String channel 1 |
| 3 | U_H3 | B | String channel 2 |
| 4 | U_H4 | G | String channel 3 |
| 5 | U_H5 | D | String channel 4 |
| 6 | U_H6 | A | String channel 5 |
| 7 | U_H7 | Low E | String channel 6 |
| 8 | U_H8 | Low B | String channel 7 |
| 9 | U_H9 | Right outer reference | Independent ADC input |

The channel numbers above describe the pickup's physical order. They are not yet ADC pin numbers. The final ADC pin map must be generated from the chosen device's actual input topology and exported netlist.

## 4. Main-board external interfaces

### 4.1 Teensy 4.0

The Teensy 4.0 remains the controller/DSP/MIDI module. It owns the acquisition host interface, seven-string processing, witness/ambient metadata, user-interface handling, and USB MIDI output.

The earlier ADS131M08 controller map assigned SPI0/DRDY/RESET and used GPIO for two encoders, OLED, and source controls. That map is **legacy controller-CAD provenance**, not an approved pin map for the new pickup-side ADC. Do not carry those pins into the new design by assumption. Stage 2 must allocate every ADC data lane, clock, DRDY, reset/sync, source-enable/fault, encoder/button, OLED, debug and service signal against the Teensy 4.0 mux and DMA capabilities.

### 4.2 Encoder headers

Two independent encoder headers are required. Each header must expose quadrature A/B, common/reference, and pushbutton contact(s). The exact header pin order, voltage, pull-up owner, input filtering/debounce approach and connector MPN are open. The design must reserve all pins before assigning ADC capture signals.

### 4.3 OLED header

Provide a dedicated connector for the OLED. I²C is the candidate bus, not a final decision. Confirm the target display's supply range, logic level, pin order, cable length and pull-up arrangement before selecting the connector or assigning Teensy pins.

### 4.4 TRRS witness coil

The TRRS jack, ESD protection, analog bias/conditioning/filtering and test points remain on the main board. The conditioned witness signal must reach a specific acquisition input and be timestamp-aligned with the string samples. The preferred path is a protected differential analog pair from controller to pickup ADC; a separate controller-side conversion path is a fallback only after its synchronization and firmware contract are defined.

### 4.5 Nu Multi 7 / Nexus-compatible 19-contact input

The 19-contact connector is a controller-side interface. The published Nexus-GK 19-pin assignment is reference evidence, not proof of the exact connector or wiring on every installed Nu Multi 7 adapter.

| Contacts | Published Nexus-GK function | Stage 0 treatment |
|---|---|---|
| 1–6 | Audio channels 1–6 | Candidate Nu string inputs 1–6; verify actual harness |
| 7 | Audio channel 7 | Candidate Nu string input 7; verify actual harness |
| 8–9 | Audio channels 8–9 | Reserved until installed adapter/harness mapping is verified |
| 10–15 | Control voltage / switches | Reserved; not silently repurposed |
| 16–17 | 12–18 V DC supply | Candidate Nu supply contacts only after continuity and load verification |
| 18–19 | Main ground | Candidate Nu return; verify cable continuity |
| Shell | Cable shield | Requires an intentional chassis/ground strategy |

Before selecting a footprint or applying power, verify the actual plug/receptacle gender, keying, pin-view orientation, cable continuity, installed adapter revision, output range/reference/source impedance, and current draw. The Nu supply must be a separate filtered/current-limited domain. Do not power the connector based on this provisional table.

The source selector must switch all seven string paths as a coordinated profile: all native Hall or all Nu. It must not tie the two sources together, permit back-powering, or start in an unsafe indeterminate state.

## 5. Pickup-to-controller interconnect contract

One interconnect must carry every signal required after the boards are physically separated. A pin-level assignment is intentionally withheld until the selected ADC data format and Nu/witness analog transport are settled.

| Signal group | Direction | Requirement | Open design work |
|---|---|---|---|
| ADC data lane(s) | Pickup → controller | Exact lane count, data rate, framing and polarity | ADC datasheet + Teensy capture feasibility |
| ADC clock / capture clock | Defined by ADC interface | Controlled edge rate and return path | Clock ownership, source and termination |
| DRDY / frame marker | Pickup → controller | Deterministic frame boundary | Pin and timing budget |
| Reset / sync / mode control | Controller ↔ pickup | Defined reset defaults and recovery | Pin ownership and startup sequence |
| Nu analog channels | Controller → pickup, if selected topology requires | Seven conditioned source channels with explicit returns | Input headroom, cable noise and pin budget |
| Witness analog pair | Controller → pickup, if selected topology requires | Conditioned, protected, time-aligned input | Common-mode, differential range and return |
| Power rails | Controller → pickup unless power architecture says otherwise | Sensor/ADC load, startup, drop and thermal budget | Rail voltage, current limit, sequencing and connector rating |
| Grounds / returns / shield | Both | Continuous controlled return paths; no accidental shell return | Ground and shield topology |

Connector selection must follow this budget. Do not choose RJ45 merely because it has eight contacts, and do not describe single-ended SPI on twisted pairs as differential. The connector must also support retention, post-breakaway access, strain relief and a realistic cable bend radius.

## 6. Mechanical envelope reference and current findings

Two manufacturer drawings provide useful reference envelopes but do not define a universal pickup cavity:

- DiMarzio's 7-string humbucker drawing (2015-08-24) specifies 10.21 mm pole pitch, 61.26 mm first-to-seventh pole span, 78.79 × 36.58 mm pickup body, 89.76 mm mounting-hole centres and 95.55 mm overall mounting span. Model-dependent pickup height is 15.88 or 18.42 mm.
- Fishman's Modern Humbucker 7 String Tabbed drawing (2025-01) specifies 95.50 mm overall span, 89.00 mm mounting-hole centres, and a 79.31 mm body span across the strings; its dimension views also show approximately 37.6–37.88 mm through the other body axis.

The 10.2 mm project pitch yields 61.2 mm across the seven string sensors, 0.06 mm shorter than the DiMarzio pole span. The complete nine-sensor row is 81.6 mm. Centred against the DiMarzio body span, each outer reference sensor centre is 1.405 mm beyond the body edge; the current 3.2 mm F.Fab package envelope extends farther into the mounting-tab region. This requires a real tab/screw/cavity clearance review.

The existing strip's 95.55 × 20 mm outline and 89.5 mm mounting-hole pitch are historical geometry only. The new board depth is an optimization target to be derived from local analog components, sensor orientation, mounting, cavity and assembly stack—not inherited from that strip.

See [hardware/mechanical/README.md](../hardware/mechanical/README.md) and the generated OpenSCAD reference model for the executable geometry calculations. Target instrument/cavity dimensions remain unmeasured; no board outline is released.

## 7. Source-of-truth CAD and assembly files

The eventual integrated project will have one authoritative KiCad project root, one integrated schematic hierarchy, one master PCB file, a single reference-designator namespace, one exported netlist, one BOM and one assembly definition. The two functional regions are not separate source-of-truth projects.

Existing rev-a-controller and rev-a-sensor-strip files on main are historical electrical/placement references. They document prior circuit work, but they do not satisfy pickup-side ADC conversion, the integrated schematic, the new 9-channel analog cell contract, or the routed/populated master-assembly requirement. The ADS9308V8I backside placement experiment from closed PR #72 was not merged and is not a released layout. The auto-packed breakaway panel from closed PR #73 was rejected and must not be reused as a placement baseline.

## 8. Stage 0 exit criteria

- [x] Nine-sensor, seven-string-plus-two-reference channel mapping documented.
- [x] One-master / two-functional-region manufacturing boundary documented.
- [x] Initial interface classes and open signal paths documented.
- [x] Nu 19-contact reference assignment and verification caveats recorded.
- [x] Manufacturer pickup reference envelope sourced and compared.
- [ ] Actual target instrument and pickup/cavity dimensions entered from measurement or a verified model-specific drawing.
- [ ] ADC exact part/mode and Teensy acquisition/pin budget closed.
- [ ] Witness and Nu analog paths plus full interconnect connector pinout closed.

The completed items make Stage 1 mechanical measurement and Stage 2 electrical trade studies actionable. They do not authorize a PCB placement or schematic freeze.
