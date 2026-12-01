> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

> **Superseded source-count description:** [Design Note 016](016-nine-sensor-ambient-reference.md) extends this two-source AIN7 design with the outer-sensor ambient input and a second selector. The calibration driver, original U4 calibration/witness selector, TRRS witness interface, and ESD protection described below remain retained.

# Design note 005 — channel-8 diagnostic circuit and enclosure interface

**Decision status:** The channel-8/UI schematic, six-contact jack, two ESD341 devices, and provisional PCB placement are captured. The exported-netlist checker validates the new physical jack pin numbers and ESD shunts. The PCB remains unrouted; exact enclosure fit, final land-pattern review, analog simulation correlation, and bench validation remain outstanding.

## 1. Functional partition

ADS131M08 channel 8 (AIN7P/AIN7N) is reserved for one of two mutually exclusive sources:

1. **Calibration:** a controller-generated, bounded differential stimulus used to exercise the complete channel-8 analog path and ADC conversion path. This is an optional engineering diagnostic, not the user's guitar-calibration workflow.
2. **Witness:** a detachable passive coil connected through a 3.5 mm TRRS interface. Its intended product role is to help capture secondary sounds the guitar produces during normal playing, including pick sounds and tapping. It is a performance input, not merely an environmental-interference monitor. Its bandwidth, sensitivity, placement, coupling, and susceptibility to interference remain to be characterized; it must not be used for cancellation until coupling and leakage are measured.

The seven string channels remain unchanged and independent. The witness is a separate auxiliary signal and does not become an eighth string pitch channel.

## 2. Differential input and source selection

### Selected switch

Use **TI TMUX1136** in the 10-pin VSSOP package (DGS), powered from +3V3_A.

- It contains two independent SPDT analog switches.
- Tie SEL1 and SEL2 together to the single MCU net AUX_SOURCE_SEL.
- Use switch A for calibration and switch B for the witness coil.
- Logic high selects SxA (calibration); logic low selects SxB (witness).
- The device explicitly specifies break-before-make switching. Its 3.3 V electrical table gives 3.7 Ω typical / 8.8 Ω maximum on-resistance at 25 °C, 0.13 Ω typical channel matching, and 8 ns typical break-before-make time. The 8 ns figure is not the system settling interval.
- Decouple VDD to AGND with 100 nF placed adjacent to the device.

The two poles are switched by separate select inputs tied to the same GPIO. Their channel-to-channel timing is not specified as perfectly simultaneous. Firmware must therefore mark the channel as Transition, discard ADC frames across the control edge, and wait for analog settling before publishing a new source state.

### Symmetric ADC input network

Use the same network in both differential legs:

- TMUX1136 common outputs D1/D2 feed 1.0 kΩ series resistors to AIN7P/AIN7N.
- A 10 nF C0G/NP0 capacitor connects directly between AIN7P and AIN7N, after the two 1.0 kΩ resistors.
- Each post-switch leg has its own 1.0 MΩ resistor to VCM_1V65. These matched bias resistors define the unplugged witness state and establish the ADC common-mode level for a floating passive coil.
- Both ADC input pins therefore rest near VCM_1V65 when the witness module is absent. Do not leave either input floating.
- The 1 kΩ / 1 kΩ / 10 nF differential filter follows the ADS131M08 input-filter topology already used on channels 0–6. Its first-order differential corner estimate is 7.96 kHz.

Keep the two input legs geometrically symmetric: same resistor values and package, same routing environment, matched protection components, and the differential capacitor directly at the ADC-side nodes. The witness coil is floating; do not ground either coil lead.

### Calibration source

Use a **Teensy-generated PWM calibration waveform**, filtered and buffered as a pseudo-differential pair:

1. Teensy pin 20 (CAL_PWM) generates a PWM carrier with a nominal 50% centre duty cycle and low-frequency duty modulation.
2. Two cascaded 10 kΩ / 10 nF RC sections form a two-pole PWM reconstruction filter. The second pole is buffered by the amplifier input; verify the loaded response in simulation.
3. A 100 kΩ pull to VCM_1V65 defines the filter node during reset/boot, when the MCU pin is high impedance.
4. Use one **TI OPA2320AIDR** dual op amp on +3V3_A. Channel A is a unity buffer for the filtered PWM node. Channel B is an inverting stage referenced to VCM_1V65, with matched 10 kΩ input and feedback resistors (0.1% target), producing the complementary output: CAL_N = 2 × VCM_1V65 − CAL_P.
5. Each op-amp output reaches its TMUX1136 A input through a separate 10 kΩ series resistor. These are intentional current-limiting resistors: even a worst-case 3.3 V-to-ground fault is limited to approximately 330 µA per leg before considering output resistance.
6. Start with a target of ±0.20 V peak per leg about VCM (approximately 0.40 V peak differential). This remains well inside the ADS131M08 gain-1 ±1.2 V differential full scale. Firmware must clamp the PWM command and use known stimulus frequency/amplitude metadata; do not assume the PWM code maps linearly to ADC volts without calibration.

The OPA2320 operates from 1.8 V to 5.5 V, has rail-to-rail input/output, 20 MHz typical gain-bandwidth, and is available in SOIC-8. Use the non-Q1 OPA2320AIDR candidate; verify the exact orderable package and footprint before release.

The calibration generator is a functional self-test, not a traceable voltage reference. Its absolute amplitude accuracy depends on the analog rail, PWM timing/resolution, RC tolerances, amplifier offsets, resistor matching, and ADC reference. The first use is path-integrity and repeatability checking, not metrology.

## 3. TRRS witness-coil interface and module detection

Select **Same Sky SJ2-35894D-SMT-TR** (4-conductor TRRS, surface-mount right-angle, tip and ring-1 switch contacts). The D suffix is essential: the B variant has only a tip switch and leaves physical pin 11 not populated. The D variant maps physical pin 10 to tip switch and pin 11 to ring-1 switch. Use physical pin 10 as the independent insertion-detect input; leave pin 11 unconnected unless a later revision assigns it. The jack is now assigned the project-local `MIDI_Pickup:SameSky_SJ2-35894D-SMT` footprint and placed at the board edge. The six SMT pads and two 1.4 mm NPTH locating holes follow the manufacturer-recommended layout dimensions. The insertion axis, board-edge relationship, mechanical keep-out, and enclosure clearance still require a drawing-to-board review before fabrication. Do not substitute the generic TRRS footprint.

Project-specific connector assignment:

| Contact | Signal | Circuit treatment |
|---|---|---|
| Physical pin 2 (Tip) | WITNESS_P | First floating coil lead |
| Physical pin 3 (Ring 1) | WITNESS_N | Second floating coil lead |
| Physical pin 4 (Ring 2) | MODULE_ID | Resistor-coded passive module identification |
| Physical pin 1 (Sleeve) | SHIELD | Cable shield; single-point AGND coupling |
| Physical pin 10 (Tip switch) | JACK_DETECT_N | Independent contact, active low when inserted; physical pin 11 (Ring-1 switch) is NC |

Initial input protection and identification:

- Fit one TI ESD341DPLR bidirectional TVS per witness lead, with the protected line at pin 1 and AGND at pin 2, placed immediately at the jack entry and before the matched 1 kΩ series resistors. ESD341 is the 0.66 pF typical, ±3.6 V working-voltage, 30 kV IEC 61000-4-2 contact/air-gap device in 0.6 × 0.3 mm X2SON/DPL. Its specified clamp voltage is much higher than its working voltage; the 1 kΩ series resistors and short, low-inductance ESD return are therefore important. This protects against ESD events, not sustained overvoltage. The witness module must be specified so normal lead-to-ground voltage remains within the ESD device's working range and within the TMUX1136/ADC input limits.
- Route Tip and Ring 1 through matched 1.0 kΩ series resistors to the TMUX1136 witness-side inputs.
- The witness coil remains electrically floating. Its differential signal is sensed only through the selected switch and the symmetric 1 MΩ VCM bias network.
- Connect Sleeve/SHIELD to AGND at one controlled point through 100 Ω in parallel with 1 nF. The 100 Ω path provides a defined DC return for the module-ID resistor while keeping the cable shield connection localized; revisit this bond after enclosure/chassis construction and do not create multiple shield-to-ground paths.
- Put a 10 kΩ pull-up from MODULE_ID to +3V3_A and a 100 nF filter capacitor to AGND. The detachable module contains a 10 kΩ ID resistor from Ring 2 to Sleeve. With the 100 Ω sleeve-to-AGND path and 10 kΩ host pull-up, the nominal Teensy analog-input voltage is approximately 1.66 V when present. Open circuit means absent; near 0 V indicates a short/fault. Define ADC thresholds with tolerance margins in firmware.
- JACK_DETECT_N has a 10 kΩ pull-up to +3V3_A and 100 nF to AGND. The jack's mechanical detect contact pulls it low when a plug is inserted. This signal is independent of the resistor-coded ID and must be checked separately.

The jack insertion signal indicates a plug, not a valid witness coil. Firmware should require both insertion detection and an in-range module ID before entering Witness. A mismatch is a Fault; unplugging must immediately prevent old witness samples from being treated as current data.

## 4. Teensy 4.0 GPIO and connector assignment

The pin map uses only accessible Teensy 4.0 through-hole pins and preserves the already committed ADC assignments. Connector-pad references are J2/J3 pads in the 1×14 socket rows.

| Function | Teensy pin | Connector pad | Electrical behavior |
|---|---:|---|---|
| Encoder 1 A | 4 | J2.6 | Quadrature input, pull-up |
| Encoder 1 B | 5 | J2.7 | Quadrature input, pull-up |
| Encoder 1 push | 6 | J2.8 | Active-low input, pull-up |
| Encoder 2 A | 7 | J2.9 | Quadrature input, pull-up |
| Encoder 2 B | 8 | J2.10 | Quadrature input, pull-up |
| Encoder 2 push | 9 | J2.11 | Active-low input, pull-up |
| Module ID | 15 / A1 | J3.12 | Analog input |
| Jack detect | 16 | J3.11 | Active-low digital input |
| AUX_SOURCE_SEL | 17 | J3.10 | GPIO; high = calibration, low = witness |
| OLED SDA | 18 / SDA0 | J3.9 | I²C data |
| OLED SCL | 19 / SCL0 | J3.8 | I²C clock |
| CAL_PWM | 20 | J3.7 | PWM output |

The committed ADS131M08 pins remain unchanged: pin 2 DRDY, pin 3 RESET/SYNC, pin 10 CS, pin 11 MOSI, pin 12 MISO, pin 13 SCK, and pin 23 MCLK1.

Add a 100 kΩ pull-up from AUX_SOURCE_SEL to +3V3_A so the hardware defaults to calibration during reset. Firmware should still initialize the GPIO explicitly before enabling ADC acquisition. Use the Teensy 4.0 default Wire pins 18 (SDA0) and 19 (SCL0); provide 4.7 kΩ I²C pull-ups to +3V3_A at the controller, with an assembly note to avoid duplicate strong pull-ups on the OLED module.

## 5. Encoder and OLED connectors

J5/J6/J7 and their passive conditioning/pull-up networks are now captured in the controller schematic. The six encoder lines each use 1 kΩ series, 10 kΩ pull-up, and 10 nF to AGND. OLED SDA/SCL have 4.7 kΩ pull-ups. The exact panel control and display modules remain mechanical/electrical selection items.

The two rotary encoders are panel-mounted controls with integrated push switches. Use one 1×4 connector per encoder:

1. A
2. B
3. SW (active low)
4. AGND/common

Provide 10 kΩ pull-ups to +3V3_A for all six signals. Add matched 1 kΩ series resistors and 10 nF capacitors at the controller-side inputs as initial EMI/debounce conditioning. Firmware must implement quadrature decoding and switch debounce; the RC network is not a substitute for software debounce. Connector orientation and exact encoder harness pin order must be marked on silkscreen.

Use a 1×4 OLED connector:

1. +3V3_A
2. AGND
3. SDA
4. SCL

The OLED is a 3.3 V I²C module. A 128×64 SSD1306-compatible display is the initial interface target, not a locked display manufacturer or module footprint. The I²C address, display initialization, and power budget must be verified against the selected module.

## 6. Firmware state and settling contract

The existing host-side auxiliary state machine remains authoritative. Hardware integration must preserve its Calibration, Witness, Transition, and Fault states.

Required sequence for every source change:

1. Stop publishing auxiliary samples and mark Transition.
2. Drive AUX_SOURCE_SEL to the requested source.
3. Wait at least the TMUX1136 break-before-make interval plus the measured analog/ADC settling interval. The switch's nanosecond-scale BBM specification is not a valid end-to-end settling value.
4. Discard ADC frames until the selected input and ADS131M08 digital filter are settled.
5. Confirm jack detect and module ID again before entering Witness.
6. Publish only samples tagged with the active source and a monotonically changing source-generation value.
7. On unplug, invalid ID, timeout, or ADC fault, enter Fault or return to Calibration according to the existing state-machine contract; never continue presenting stale witness samples.

The analog RC network, source impedance of the physical coil, ADS131M08 digital filter mode, and ADC frame timing must be simulated and then measured before choosing a fixed discard count. The 1.25 s settling estimate from the seven Hall AC-coupling networks does not automatically apply here; the auxiliary network has a different topology.

## 7. Initial calculations and validation required before schematic release

- TMUX1136 3.3 V supply is within its 1.08–5.5 V operating range. Its analog signal pins must remain between GND and VDD.
- With 10 kΩ calibration series resistors, a single-leg short from 3.3 V to ground is limited to approximately 0.33 mA by the resistor alone.
- A 0.20 V peak per leg yields 0.40 V peak differential, one third of the ADS131M08 gain-1 ±1.2 V range.
- The 1 kΩ / 1 kΩ / 10 nF ADC filter retains the existing approximately 7.96 kHz differential corner.
- A 10 kΩ module ID resistor, 10 kΩ host pull-up, and 100 Ω sleeve return produce a nominal 1.66 V detect level; tolerance, ADC input impedance, cable leakage, and contamination must be included in threshold margins.
- A 10 kΩ pull-up and 100 nF capacitor give a nominal 1 ms jack-detect time constant.
- Each 10 kΩ / 10 nF PWM reconstruction pole has a nominal 1.59 kHz corner before inter-stage loading. Simulate the cascaded response and carrier rejection; verify PWM frequency and timer resolution on Teensy 4.0.

Before fabrication, complete:
- KiCad ERC/DRC and schematic-parity review of the newly placed channel-8/UI footprints; the board is still unrouted and the custom jack land pattern needs independent drawing review.
- Confirm the two ESD341 placements and the low-inductance AGND return geometry; verify the witness module's normal voltage stays within ±3.6 V working voltage.
- KiCad netlist invariants for every channel-8 path, selector pole, VCM bias, and GPIO mapping (now implemented in `check_architecture.py`).
- ngspice transient/AC analyses for the PWM filter, differential buffer, current-limited outputs, switch resistance/leakage, witness source impedance, and ADC input filter.
- Worst-case resistor/capacitor tolerance sweeps and supply/temperature corners where models support them.
- ERC/DRC and PCB placement review, including separation of the high-impedance witness pair from PWM, SPI, and display wiring.
- Physical tests for calibration amplitude repeatability, source-switch transients, witness-coil hum, magnetic leakage from the seven string pickup, and encoder/OLED noise coupling.

## References

- Texas Instruments, [TMUX1136 datasheet (SCDS402B)](https://www.ti.com/lit/ds/symlink/tmux1136.pdf)
- Texas Instruments, [OPA2320 datasheet (SBOS513F)](https://www.ti.com/lit/ds/symlink/opa2320.pdf)
- PJRC, [Teensy 4.0 pinout reference](https://www.pjrc.com/teensy/card10a_rev2_web.pdf)
- PJRC, [Teensy 4.0 product page](https://www.pjrc.com/store/teensy40.html)
- Texas Instruments, [ADS131M08 datasheet](https://www.ti.com/lit/ds/symlink/ads131m08.pdf)


### Selected connector and protection references

- Same Sky, [SJ2-3589X-SMT datasheet](https://www.sameskydevices.com/product/resource/sj2-3589x-smt.pdf), Rev. 1.05 (2024-09-12), especially the D-variant pin table and recommended PCB layout. Selected orderable configuration: SJ2-35894D-SMT-TR.
- Texas Instruments, [ESD341 datasheet](https://www.ti.com/lit/ds/symlink/esd341.pdf), Rev. A; orderable part ESD341DPLR. One device per witness conductor, connector-side of the series resistor.
- The ESD clamp model is not included in the present ngspice small-signal deck; only the typical 0.66 pF capacitance is represented. Do not interpret the simulation as IEC 61000-4-2 validation. The ESD341 pin 1 is the protected witness line and pin 2 is AGND; the device is bidirectional.


### CAD placement and parity result (2026-11-30)

The controller PCB now carries the channel-8/UI footprints and the selected six-contact Same Sky jack plus two ESD341 devices. KiCad 9 schematic load/netlist export and the architecture checks pass; the exported schematic/PCB parity report is zero. The board net table carries the 76 connected hierarchical nets and 11 isolated unconnected-pad nets. DRC still reports the inherited U1/C8 placement conflict (two shorting errors, one courtyard overlap, two solder-mask bridges), 105 footprint-library mismatch warnings, 55 text-height warnings on the original board, and 227 unrouted/unconnected items. No routing or fabrication-readiness claim is made. The jack's mechanical orientation and enclosure fit still require review against the manufacturer's drawing.


## 8. Channel-8 parasitic and settling simulation update

The follow-up runner at simulations/ngspice/channel8/run_parasitic_study.py adds a 54-case transient envelope over three witness source resistances (100 Ω / 1 kΩ / 10 kΩ per lead), three cable-capacitance scenarios (100 pF / 1 nF / 2.2 nF per lead), two TMUX1136 on-resistance points (3.7 Ω typical at 25°C and 9.8 Ω maximum over −40°C to +125°C), and three charge-injection sensitivities (none, common −6 pC, and opposite-polarity ±6 pC).

The model now includes:
- The two connector-side 1 kΩ witness resistors and the two ADC-side 1 kΩ input resistors.
- ESD341's 0.66 pF typical capacitance and 100 nA maximum leakage, represented as opposite-polarity current-source stress.
- TMUX1136 0.5 nA maximum off leakage represented by a 2 GΩ equivalent at 1 V, and 2 nA maximum on leakage represented by a conservative constant current sink per mux node.
- TMUX1136 typical 6 pF off-capacitance and 20 pF on-capacitance as a lumped parasitic approximation.
- The calibration path's 10 kΩ output current-limiting resistors and a small output-resistance proxy.
- The 10 nF differential ADC capacitor, 1 MΩ common-mode bias resistors, and 330 kΩ average differential ADC input load.

The runner emits every generated deck, raw transient, log, a machine-readable parasitic-summary.json, and parasitic-corners.csv. It reports settling relative to the final steady-state value using a 1% band with a 1 mV floor, plus steady-state differential error relative to the nominal 100 mV witness stimulus. It does not impose a new firmware or hardware acceptance limit.

**Evidence boundary:** TMUX1136 charge injection is specified as −6 pC typical under the datasheet's stated 25°C test condition, not as a guaranteed maximum. The opposite-polarity differential case is a sensitivity scenario, not a claim about channel mismatch. ESD341 leakage is a constant-current stress rather than a nonlinear TVS model. Switch capacitances are lumped. The OPA2320 remains behavioral, not vendor-model correlated. Source/cable values are scenarios, not measured coil properties. The external 20 µs control non-overlap is retained from the previous study and is not the switch's internal BBM interval.

These results estimate analog-network settling only. They do not establish an ADC discard count because the ADS131M08 sinc³ state, DRDY phase, SPI scheduling, and firmware source-generation boundary are not included. Bench measurement remains required before setting a fixed discard interval.



## 7. Latest architecture direction (2026-11-30)

The current Rev A CAD still multiplexes calibration, witness, and averaged outer-Hall ambient onto the existing ADS131M08 AIN7 through U4/U6. The preferred next-revision direction is to keep the existing ADS131M08 for seven strings plus the witness, and—if continuous independent outer-Hall acquisition is adopted—add a second ADS131M08 of the same exact part number and package as U1. The two outer Hall sensors would then be routed independently rather than averaged on the pickup strip. This avoids introducing an ADS131M02 as a unique BOM item.

The witness should remain available during normal playing; calibration is retained as an optional diagnostic mode. The proposed second ADC, independent outer-sensor routing, clock/SPI/DRDY/SYNC design, connector/header changes, and firmware scheduling are not yet implemented or validated. See [Design Note 016](016-nine-sensor-ambient-reference.md) for the full decision record and required checks.
