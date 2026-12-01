> **Controller migration:** The controller schematic and PCB socket footprints now target Teensy 4.0. J2/J3 are 1×14 socket rows; the ADC bus uses SPI0 pins 10–13, with MCLK1/DRDY/RESET on pins 23/2/3. The board is still a provisional, unrouted placement study and is not fabrication-ready.

# Rev A controller KiCad project

**Project:** Rev A controller / ADC board  
**CAD target:** KiCad 9.x  
**Status:** Teensy 4.0 controller schematic and 1×14 socket footprints captured. The controller PCB remains unrouted and is not fabrication-ready; the channel-8/UI component footprints are now placed, including the selected six-contact TRRS jack and two ESD devices. Mechanical fit, connector orientation, and pin mapping still require review against the exact module and socket parts.

## PCB visualization

The [KiCad PCB render workflow](../../.github/workflows/kicad-render.yml) produces two images from the committed board file using the KiCad 9 CLI:

- `controller-top.png` — top-side orthographic 3D view, showing component placement and silkscreen.
- `controller-isometric.png` — angled 3D view with perspective, floor, and shadows.
- `sensor-strip-top.png` and `sensor-strip-isometric.png` — the nine-sensor strip in orthographic and angled 3D views.

On a pull request or manual workflow run, download the `rev-a-pcb-renders` artifact from the Actions run. To render locally with Docker, run `hardware/kicad/render_board.sh` from the repository root. The script uses the same `kicad/kicad:9.0` image as the existing CAD checks and writes PNGs under `artifacts/kicad-render/`.

These are visualizations of the current KiCad placement study, not evidence of routing, DRC clearance, enclosure fit, assembly feasibility, or fabrication readiness. The board remains unrouted.

## Files

- [rev-a-controller.kicad_pro](rev-a-controller.kicad_pro) — project settings.
- [rev-a-controller.kicad_sch](rev-a-controller.kicad_sch) — component-level controller/ADC schematic.
- [rev-a-controller.kicad_pcb](rev-a-controller.kicad_pcb) — placement study with 110 footprints and 82 connected schematic nets; no copper tracks yet.
- [rev-a-sensor-strip.kicad_sch](rev-a-sensor-strip.kicad_sch) — nine DRV5055A2 sensors, nine local bypass capacitors, two matched ambient-averaging resistors, and the 2×10 sensor-array pinout.
- [rev-a-sensor-strip.kicad_pcb](rev-a-sensor-strip.kicad_pcb) — new provisional native Hall pickup placement study; nine sensor footprints, nine bypass capacitors, two matched averaging resistors, and J1. It is unrouted and not a fabrication output.
- [rev-a-sensor-strip.kicad_pro](rev-a-sensor-strip.kicad_pro) — sensor-strip schematic project settings.
- [fp-lib-table](fp-lib-table) — project-local footprint library registration.
- [sym-lib-table](sym-lib-table) — project-local symbol library registration.
- [MIDI.kicad_sym](MIDI.kicad_sym) — shared custom symbols used by the controller and sensor-strip schematics.
- [MIDI_Pickup.pretty/PinSocket_2x10_P2.54mm.kicad_mod](MIDI_Pickup.pretty/PinSocket_2x10_P2.54mm.kicad_mod) — project-local sensor-array connector footprint.

The native sensor-strip PCB is a 95.55 mm × 20 mm placement study with nine sensor centers at an exact 10.2 mm pitch (81.6 mm first-to-ninth span); the middle seven string sensors span 61.2 mm. The 2×10 connector is rotated along the board's long axis to keep the connector and sensor row on the same compact strip. Two 3.2 mm NPTH mounting holes are placed on 89.5 mm centres as a common seven-string humbucker reference; the outline and placement still require fit confirmation against the actual guitar. The 10.2 mm centre pitch is fixed; sensing face/orientation, magnet geometry, sensor height, mounting and strain relief must be checked against the target guitar. The board contains 23 footprints and no copper tracks. Its DRC report is now generated separately from the controller board.

The controller and sensor-strip schematics embed symbol snapshots that are now backed by the shared project-local MIDI.kicad_sym library. The project symbol table registers the MIDI library for KiCad 9. Standard passive, SOT-23-5, LQFP-32, and Teensy socket footprints use the standard KiCad footprint libraries. J1 uses the project-local footprint so its pin-1 orientation matches the schematic.

## Electrical design captured

### Power

- Teensy 4.0 VIN 5 V feeds a TI TPS7A2033PDBVR 3.3 V LDO.
- The LDO's 3.3 V rail supplies all nine Hall sensors (through J1), ADS131M08 AVDD/DVDD, and OPA320.
- The Teensy's own 3.3 V output is not used to power the sensors.
- LDO input/output capacitors are 2.2 µF X7R (0805) and 10 µF X7R (1206) respectively, to retain margin after DC-bias derating.

### VCM

- 10 kΩ / 10 kΩ divider from +3V3_A to VCM_DIV.
- 10 µF X7R (1206) + 100 nF divider filtering.
- TI OPA320AIDBVR unity-gain buffer.
- 15 Ω output isolation resistor.
- 10 µF X7R (1206) reservoir capacitor after the isolation resistor.
- The buffer feedback is taken before the 15 Ω resistor.

### Seven independent analog channels

Each channel has:

1. 1.0 µF non-polar X7R AC-coupling capacitor (0805 footprint; effective capacitance under DC bias still needs supplier-curve review).
2. 1.0 MΩ bias resistor to VCM_1V65.
3. 1.0 kΩ series resistor to AINxP.
4. 1.0 kΩ series resistor from VCM_1V65 to AINxN.
5. 10 nF C0G differential capacitor directly across AINxP/AINxN.

The 1 kΩ / 1 kΩ / 10 nF network follows TI ADS131M08 datasheet Figure 9-1. At 8.192 MHz CLKIN in high-resolution mode, the nominal 330 kΩ differential input impedance gives an estimated 0.64 Hz AC-coupling corner with 1 µF. The differential filter corner is approximately 7.96 kHz.

### ADC

- ADS131M08 in TQFP-32.
- Seven channels assigned High E, B, G, D, A, Low E, Low B.
- Channel 8 (AIN7P/AIN7N) is captured as a three-source differential path. U4 selects the existing calibration pair or external TRRS witness coil; U6 then selects that pair or the outer-sensor ambient average against VCM_1V65. The existing matched 1 kΩ series legs, 1 MΩ VCM bias resistors, and 10 nF C0G differential capacitor remain in place. C208 decouples U6; R215/R216 pull both selector controls high during reset.

The channel-8 circuit is captured in the controller schematic and checked by `check_architecture.py`: TMUX1136 dual-pole break-before-make selection, OPA2320 complementary calibration driver, PWM reconstruction filter, output current limiting, TRRS witness pair, module ID, jack detect, and symmetric ADC input network. The witness connector and protection are now captured in the CAD: Same Sky SJ2-35894D-SMT-TR with six physical contacts (1 sleeve/shield, 2 tip/witness P, 3 ring-1/witness N, 4 ring-2/module ID, 10 tip-switch detect, 11 ring-1 switch NC), plus two TI ESD341DPLR shunts from the witness leads to AGND. The jack and ESD use project-local footprints. Their placement is provisional pending the manufacturer drawing/enclosure review and CI DRC inspection. `auxiliary_design_contract.py` retains first-order design calculations; `test_architecture.py` now checks the actual exported KiCad netlist connectivity.
- Internal 1.2 V reference; REFIN is left unconnected in the internal-reference configuration.
- PGA gain 1 is the initial firmware setting.
- R4 = 10 kΩ pull-up on active-low SYNC/RESET; R5 = 10 kΩ pull-up on active-low CS. Both pull to +3V3_A so the ADC is not left in reset or accidentally selected while the Teensy boots.
- AVDD and DVDD each have 1 µF local bypassing.
- CAP has 220 nF to the common ground plane.
- 8.192 MHz CLKIN is the current clock candidate; 32 kSPS/channel remains the target.


### Latest architecture review (2026-11-30) — not yet implemented in CAD

The current schematic/PCB still contains one ADS131M08, with AIN0–AIN6 assigned to the seven strings and AIN7 selected between calibration, the TRRS witness, and the averaged outer-Hall ambient signal. The sensor-strip PCB still has R100/R101 averaging U_H1/U_H9 onto HALL_AMBIENT/J1.17.

The preferred next-revision direction is to avoid a second ADC model: if dedicated continuous outer-Hall acquisition is added, use a second ADS131M08 matching U1's exact part number and package, even if several channels are unused. Keep U1 AIN7 available for the witness during normal playing, with calibration retained as an optional engineering diagnostic. Route HALL_AMB_L and HALL_AMB_R independently to the second ADC rather than averaging them on the pickup strip.

The witness coil is intended to capture secondary guitar sounds such as pick sounds and tapping during normal playing. It is distinct from the outer Hall ambient sensors and the electrical calibration stimulus. Its performance remains uncharacterized.

This is an architecture preference, not a CAD change. Before implementation, verify dual-ADC clock/SPI/CS/DRDY/RESET/SYNC behavior and deterministic sample alignment; audit the 2×10 pickup connector pin budget, controller mating connector and Teensy header/GPIO resources; and recalculate power, reference, decoupling, board area, routing, firmware, and BOM. Shared MCLK alone does not establish phase alignment. The committed CAD described above remains the current electrical implementation until a reviewed schematic/PCB increment is made.

### Teensy 4.0 module interface

Two 1×14 socket rows are placed at 15.24 mm spacing, matching the PJRC-recommended two 14-pin header strips. J2 is the bottom row and J3 is the top row. The selected ADC interface uses only the accessible through-hole pins; no underside-pad contacts are required.

| Connector pad | Teensy 4.0 signal | Function | ADC net |
|---|---:|---|---|
| J2.1 | GND | Ground | AGND |
| J2.2 | 0 | Unused | — |
| J2.3 | 1 | Unused | — |
| J2.4 | 2 | DRDY interrupt | ADC_DRDY |
| J2.5 | 3 | RESET/SYNC | ADC_RESET |
| J2.12 | 10 | SPI0 CS | ADC_CS |
| J2.13 | 11 | SPI0 MOSI | ADC_MOSI |
| J2.14 | 12 | SPI0 MISO | ADC_MISO |
| J3.1 | VIN | USB/VIN 5 V | +5V_USB |
| J3.2 | GND | Ground | AGND |
| J3.3 | 3.3V | Unused module output | — |
| J3.4 | 23 | MCLK1 | ADC_CLKIN |
| J3.14 | 13 | SPI0 SCK | ADC_SCK |

J3.7 (Teensy pin 20) carries CAL_PWM; J3.10 (pin 17) carries AUX_SOURCE_SEL; J3.11 (pin 16) carries JACK_DETECT_N; J3.12 (pin 15/A1) carries MODULE_ID; J3.13 (pin 14/A0) carries active-low AUX_AMBIENT_SEL. Existing ADC SPI and MCLK assignments are unchanged. Pin 13 also drives the Teensy's onboard LED; review its loading and SPI edge integrity during electrical review. Do not infer that the SPI pin mux alone establishes signal integrity.

The 4.0 socket footprint is intentionally represented as two 1×14 headers rather than a 1×24 pair. The connector row pitch is 2.54 mm and row spacing is 15.24 mm. Confirm the actual socket part, insertion depth, module orientation, USB clearance, and mounting envelope against the selected module before fabrication.

The MCLK1 frequency generation and SPI clock relationship must be verified in firmware against ADS131M08 timing recommendations before the design is frozen.

## Encoder and OLED interfaces

- J5 and J6 are 1×4 panel encoder headers: A, B, SW, AGND.
- Each of the six encoder/button signals has a 1 kΩ series resistor, a 10 kΩ pull-up to +3V3_A, and a 10 nF shunt capacitor to AGND. Firmware still performs quadrature decoding and switch debounce.
- J7 is a 1×4 3.3 V I²C OLED header: +3V3_A, AGND, SDA, SCL.
- 4.7 kΩ pull-ups are provided on OLED_SDA and OLED_SCL. Do not populate additional strong pull-ups on an OLED module that already includes them.
- The controller pin assignment and passive network are checked from the exported KiCad netlist. Exact panel connector mechanics and the OLED module remain to be selected.

## J1 sensor-array connector pinout

J1 is a 2×10 socket with pin 1 at the upper-left in the schematic/footprint orientation. Each analog output is adjacent to an AGND return. Seven string Hall outputs use pins 3, 5, 7, 9, 11, 13, and 15. Pin 17 carries the resistor-averaged HALL_AMBIENT signal; pins 18–20 remain AGND.

| Pin | Net | Pin | Net |
|---:|---|---:|---|
| 1 | +3V3_A | 2 | AGND |
| 3 | HALL_HE | 4 | AGND |
| 5 | HALL_B | 6 | AGND |
| 7 | HALL_G | 8 | AGND |
| 9 | HALL_D | 10 | AGND |
| 11 | HALL_A | 12 | AGND |
| 13 | HALL_LE | 14 | AGND |
| 15 | HALL_LB | 16 | AGND |
| 17 | HALL_AMBIENT | 18 | AGND |
| 19 | AGND | 20 | AGND |

This is the provisional native sensor-array interface. The nine sensor centres are fixed at 10.2 mm pitch and the board has a common humbucker-style mounting reference; guitar-specific alignment, magnetic geometry, height, strain relief, and final fit still require validation.

## Initial placement study

- Provisional controller-board outline: 184 mm × 104 mm.
- J1 is on the left edge.
- The seven input RC networks are grouped between J1 and the ADC.
- ADS131M08 is adjacent to the input network.
- LDO and VCM circuitry are grouped in the upper-left analog/power area.
- Teensy 4.0 1×14 socket rows remain in the original controller area; the added channel-8 and UI circuits occupy the expanded right/bottom placement region.
- The sensor strip has its own provisional nine-sensor placement and mounting holes; magnet/pole-piece geometry and final guitar-specific fit remain under mechanical review.

The 184 mm × 104 mm outline is a working placement boundary, not a final mechanical dimension. The Teensy module envelope in this placement study has been shortened for the 4.0; it still requires a dimensional fit check against the exact module and socket hardware.

## Validation status

Programmatic checks performed on the committed CAD text:

- Balanced KiCad S-expressions.
- 59 controller schematic symbol instances (57 on-board parts plus two non-BOM power flags) and 106 PCB footprints.
- 23 sensor-strip schematic symbol instances (21 on-board parts plus two non-BOM power flags).
- Unique PCB footprint references and UUIDs.
- Every PCB footprint has a schematic path.
- All PCB pad-to-net references resolve to the canonical 76 connected schematic nets.
- The PCB net table contains 76 connected hierarchical schematic nets plus 11 isolated unconnected-pad nets; the KiCad-exported schematic/PCB parity report is zero.
- Controller and sensor-strip schematic UUIDs are unique.
- Standard footprint identifiers and the project-local J1 footprint are assigned.

Text-level structural checks are separate from KiCad's electrical and design-rule checks. The GitHub Actions workflow runs KiCad 9 ERC/DRC and exports a KiCad XML netlist for architecture checks; see the CI evidence section below. The board remains unrouted and is not fabrication-ready.

## Automated KiCad checks

The `.github/workflows/kicad.yml` workflow runs the official `kicad/kicad:9.0` container on pull requests, pushes to `main`, and manual dispatches. It invokes the KiCad CLI directly to generate:

- Controller schematic ERC report.
- Sensor-strip schematic ERC report.
- Controller PCB DRC report, including schematic parity checks.

The JSON reports, exported controller netlist, and machine-readable architecture summary are uploaded as the `kicad-reports` workflow artifact for 14 days, including when a check command fails.

**Current gate behavior:** this is an execution/reporting baseline, not yet a zero-violation gate. The controller PCB is intentionally still unrouted, so DRC will report expected unconnected items. The workflow fails if KiCad cannot load a design or execute a check, but currently records ERC/DRC violations without failing the job. Once the PCB is routed and intentional ERC findings are resolved or documented, tighten the CLI commands with `--exit-code-violations` so new rule violations fail CI.

## Netlist architecture invariants

`check_architecture.py` validates the KiCad-exported XML netlist rather than parsing schematic text. It currently checks:

- U1 is the ADS131M08.
- Exactly seven independent string Hall nets exist: HALL_HE, HALL_B, HALL_G, HALL_D, HALL_A, HALL_LE, and HALL_LB. U_H1/U_H9 feed a matched resistor average on HALL_AMBIENT via strip J1 pin 17; pins 18–20 remain AGND. There is no HALL_8 string net. ADS131M08 AIN7 selects ambient, calibration, or witness.
- Each named Hall signal reaches its documented ADS131M08 positive input through a passive AC-coupling-capacitor/series-resistor path; the corresponding negative input has its VCM bias resistor and differential capacitor.
- The fourteen string input pins resolve to fourteen distinct nets; no active string input is directly grounded or shorted to its opposite input.
- AGND, +3V3_A, and VCM_1V65 nets are present.
- J2 and J3 identify the Teensy 4.0 bottom/top rows and both use the standard 1×14 socket footprint.
- ADC control/data nets are locked to J2.4 (DRDY), J2.5 (RESET/SYNC), J2.12 (CS), J2.13 (MOSI), J2.14 (MISO), J3.4 (MCLK1/CLKIN), and J3.14 (SCK).
- The checker rejects the legacy 1×24 connector footprint and old SPI1 assignments.
- J4 must use the project-local six-contact Same Sky footprint; D200/D201 must be ESD341DPLR with protected witness lead on pin 1 and AGND on pin 2.
- Channel 8 is a distinct differential pair with a cascaded U4 calibration/witness selector and U6 ambient selector; the Same Sky SJ2-35894D-SMT physical pad map is enforced (1 sleeve/shield, 2 tip/witness P, 3 ring-1/witness N, 4 ring-2/module ID, 10 tip-switch detect, 11 ring-1 switch NC).

The summary is labelled `cad_netlist_check`. It validates connectivity and the existence/topology of the Hall-to-ADC passive paths, channel-8 selector/buffer/filter networks, the six-contact jack pinout, and the two ESD shunts; it does not establish analog performance, PCB routing, enclosure fit, or fabrication readiness. Unit tests include intentional netlist mutations to prove the checks reject a shorted differential pair, missing Hall net, and an unreviewed channel-8 change.

Run locally against a KiCad XML export:

```sh
python3 hardware/kicad/check_architecture.py \\
  --netlist controller-netlist.xml \\
  --output architecture-summary.json
python3 -m unittest discover \\
  --start-directory hardware/kicad \\
  --pattern 'test_*.py' \\
  --verbose
```

## Next CAD tasks

1. Confirm the final manufacturer land patterns for U4, U5, ESD341, and the other fitted parts; the current library reconciliation is a KiCad baseline, not final manufacturer sign-off.
2. Obtain the enclosure panel/cutout and module/socket dimensions before finalizing J4 orientation, edge setback, insertion clearance, and Teensy USB access.
3. Select the fabrication house and lock the layer stackup, copper weight, minimum track/space, via dimensions, and edge-clearance rules before routing.
4. Finish the analog return-path and grounding plan; keep the channel-8 calibration/witness and seven Hall inputs away from noisy digital return currents.
5. Route the analog input network first, then the ADC clock/SPI and controller/UI signals. Keep DRC report-only until the board is routed and the remaining unconnected count is resolved.
6. Correlate the OPA320/OPA2320 and channel-8 simulation assumptions against the exact fitted parts, then perform bench noise, calibration, source-switching, and ADC-recovery measurements.
7. Keep the fixed 10.2 mm sensor pitch, 81.6 mm first-to-ninth span, 61.2 mm seven-string span, sensor orientation, and mounting geometry under mechanical review against the target guitar. Do not generate fabrication outputs until mechanical, electrical, routing, and manufacturing reviews are complete.


## Latest PR #22 CI evidence

Hardware design workflow run 92 generated the KiCad reports and passed the netlist architecture checker plus all seven unit tests, including the new Teensy 4.0 pin-map mutations. The exported architecture summary reports the expected J2/J3 1×14 connector footprint and ADC signal-to-pad assignments.

The report-only design findings are:

- Controller ERC: 114 warnings, zero errors.
- Sensor-strip ERC: 34 warnings, zero errors.
- Controller DRC: 5 errors (two shorts, two solder-mask bridges, one courtyard overlap), all involving C8 near U1. These are the same pre-existing placement defects, not introduced by the Teensy 4.0 socket migration.
- DRC warnings: 55 footprint text-height and 54 library-footprint mismatch warnings.
- 124 unconnected items remain while the PCB is unrouted.
- 188 schematic-parity findings are net-name path conflicts.

The KiCad CLI successfully loaded the migrated schematic and PCB, exported the netlist, and completed the checker. The DRC workflow remains report-only for design violations. A green job means the design loaded and the reports were generated; it does not mean the PCB has zero DRC findings or is ready to fabricate. The report artifact is attached to [workflow run 92](https://github.com/mintymelinda/midi-pickup/actions/runs/46320464128).


## Channel-8/UI placement increment (KiCad 9 CI validated)

The current CAD branch adds the channel-8 passive network, TMUX1136 VSSOP-10, OPA2320 SOIC-8, two encoder headers and their six RC/pull-up networks, OLED header and pull-ups, Same Sky SJ2-35894D-SMT-TR six-contact jack, and two TI ESD341DPLR shunt footprints. The board outline is expanded to 184 mm × 104 mm to hold the placement study. The jack footprint uses the six physical contact numbers and two 1.4 mm non-plated locating holes shown in the manufacturer drawing. The board is still unrouted. KiCad 9 schematic load/netlist export, architecture invariants, and all 15 architecture tests pass. The schematic/PCB parity report has zero findings. DRC is report-only and currently records 5 inherited U1/C8 errors, 160 warnings (105 footprint-library mismatches and 55 original-board text-height warnings), and 227 unrouted/unconnected items. The board remains a placement study, not fabrication-ready.


## U1/C8 placement correction (current CAD increment)

The inherited U1/C8 conflict was corrected by moving C8 from (49.0, 42.0) mm to (50.5, 37.5) mm. The KiCad 9 DRC report on PR #27 confirms that both shorts, the courtyard overlap, and both solder-mask bridge findings are gone: zero DRC errors and zero schematic-parity findings. The capacitor remains on the existing nets; no schematic, component value, or pad-net assignment changed.

The report still contains 105 lib_footprint_mismatch warnings and 55 text-height warnings; neither category is suppressed or reclassified. The 227 unrouted/unconnected items remain. The library mismatches require a separate reconciliation pass against the exact KiCad 9 standard-library definitions, preserving each footprint's pad numbering, net assignment, and placement. The board remains unrouted and is not fabrication-ready.


## KiCad 9 footprint-library reconciliation

The controller board's 106 cached footprint instances were refreshed against the KiCad 9.0.9 footprint library snapshot (KiCad/kicad-footprints commit `2b941bf1`) and the checked-in `MIDI_Pickup.pretty` project library. Each numbered pad retained its existing net assignment and pad number; all 106 references, values, placements, rotations, and schematic instance paths were preserved. Per-instance footprint UUIDs were regenerated to remain unique.

The update intentionally adopts the KiCad library land patterns where the cached board copies differed:

- C0805 footprints now use the KiCad 9.0.9 nominal 0805 pads (1.00 x 1.45 mm at x = +/-0.95 mm), replacing the smaller custom 1.00 x 1.20 mm pads at x = +/-1.00 mm.
- C1206 footprints use the KiCad 9.0.9 corner-radius ratio (0.217391) rather than the previous 0.25.
- U4's VSSOP-10 pads and U5's SOIC-8 pads now use the KiCad 9.0.9 package land patterns rather than the undersized cached pad geometry. These package land patterns still require final comparison with the exact fitted-part manufacturer recommendations before fabrication.
- J4 now includes both 1.4 mm NPTH locating holes from the checked-in Same Sky footprint library; the previous board cache had only the six numbered electrical pads.

The two ESD341 footprints, 2x10 socket, and all standard library references are synchronized with their registered definitions. This change does not route the board or establish enclosure clearance. KiCad 9 ERC/DRC and schematic parity must pass on this revision; any new copper, mask, courtyard, or mechanical findings are to be resolved rather than suppressed.


## J4 manufacturer-layout and edge-orientation review

The controlling mechanical reference is the current Same Sky SJ2-3589X-SMT datasheet (revision 1.05, 2024-09-12), not the older 2019 CUI drawing: [Same Sky datasheet](https://www.sameskydevices.com/product/resource/sj2-3589x-smt.pdf). The 2024 recommended PCB layout specifies two pad columns 8.8 mm apart, three terminal rows on 5.50 mm pitch, six numbered solder pads, and two Ø1.4 mm locating holes on the centerline. It calls out 2.0 × 1.5 mm pads for terminals 1/4 and 1.6 × 1.5 mm pads for terminals 2/3/10/11. The project-local J4 footprint uses columns at X=±4.4 mm, rows at Y=-5.475/0.025/5.525 mm, and locating holes at X=0, Y=±2.75 mm. Terminal numbering is consistent with the D variant: 1=sleeve, 2=tip, 3=ring 1, 4=ring 2, 10=tip switch, 11=ring-1 switch.

The electrical pin mapping remains J4.1=SHIELD, J4.2=WITNESS_P, J4.3=WITNESS_N, J4.4=MODULE_ID, J4.10=JACK_DETECT_N, and J4.11=NC. The D-variant ring-1 switch on pin 11 is intentionally unconnected.

**Edge orientation is not yet approved.** The footprint's `JACK EDGE` marker is on its local Y=-7.8 mm side. J4 is currently at (174, 60) mm, rotation 0°, while the board outline's nearest perimeter is X=184 mm. At the present rotation the marked edge does not face that perimeter; the body also sits about 3.2 mm inside the right board edge. Do not treat the current placement as mechanically final or route around it as a fixed connector position. Rotate/reposition J4 only after checking the rendered footprint orientation and the actual enclosure panel/cutout, wall thickness, plug clearance, and required insertion access. The board has no enclosure reference geometry in this KiCad placement file, so the required panel setback cannot be inferred from the PCB alone.


## Current KiCad 9.0.9 CI report (PR #35)

Workflow run [46341405693](https://github.com/mintymelinda/midi-pickup/actions/runs/46341405693) on the schematic connection-grid cleanup reports:

- Controller ERC: zero violations.
- Sensor-strip ERC: zero violations.
- Controller PCB DRC: zero rule violations and zero schematic/PCB parity findings.
- Controller PCB: 227 unconnected items remain because the board is still unrouted; these are not evidence of a routed or fabrication-ready design.
- All 21 KiCad architecture/CAD unit tests pass, including the new connection-grid and live-signal no-connect checks.
- The 108 controller and 17 sensor-strip symbol-pin endpoint-off-grid warnings from the PR #33 baseline are cleared.

The 50 mil (1.27 mm) cleanup aligns 100 controller and 17 sensor-strip symbol origins, plus the associated global schematic geometry and symbol fields. Maximum coordinate movement is 0.63 mm. No library symbol pin definitions, component values, references, or intended net labels were changed. KiCad's refreshed ERC also exposed two stale no-connect markers sitting on the live J3.7 CAL_PWM and J3.10 AUX_SOURCE_SEL pins; those markers were removed, while the netlist architecture checks continue to pass.

The controller board remains unrouted and is not fabrication-ready. Keep DRC report-only until routing is complete and the remaining unconnected items are resolved. J4 edge orientation, enclosure access, exact fitted-part land-pattern review, fabrication stackup, and final guitar-specific sensor geometry remain open.


## Power and acquisition timing budget

The first-pass load and timing calculations are captured in [design note 006](../design-notes/006-power-and-acquisition-budget.md) and reproduced by [power_timing_budget.py](power_timing_budget.py). The 48.039 mA +3V3_A subtotal uses ADS131M08 4 kSPS current-test data; it is explicitly not a 32 kSPS active-SPI maximum. The same report calculates the 27-byte frame's idealized SPI occupancy and documents the still-unmeasured Teensy clock/DMA/DRDY path.


## Dual-input Rev A direction

The native Hall sensor strip retains the low-cost 2×10, 2.54 mm interface. The strip now has a 95.55 mm × 20 mm pickup-sized reference outline and two 3.2 mm NPTH mounting holes on 89.5 mm centres, compatible with common seven-string humbucker screw hardware subject to checking the exact pickup cavity and screw arrangement. The controller is planned to accept either the native Hall strip or a Nu Multi installation through an optional 19-pin Nexus-GK-compatible cable interface. The official Nu internal-breakout schematic shows single-ended channel outputs referenced to common ground; verify the installed adapter revision before wiring. Cycfi's Nexus-GK document describes the 19-pin cable mapping; it is not treated as a verified Nu Multi 7 internal connector pinout. See [design note 014](../design-notes/014-nu-multi-7-compatibility.md) and [design note 015](../design-notes/015-rev-a-dual-input-and-native-pickup-pcb.md).

No 19-pin connector footprint, Nu supply converter, or source-selection links have been released in the controller CAD yet. The next controller increment must verify the exact cable, mating connector, Nu adapter revision, signal reference and power requirements before assigning a footprint or enabling power. The native Hall strip does not use the 19-pin connector or cable.


## Nine-sensor seven-string strip and three-source auxiliary ADC

The native strip CAD contains U_H1–U_H9 and C100–C108: nine DRV5055A2 sensors and nine local bypass capacitors at 10.2 mm centre pitch. U_H2–U_H8 are the seven string channels (61.2 mm span); U_H1/U_H9 are outer ambient sensors (81.6 mm total span). R100/R101 are matched 10 kΩ, 0.1% averaging resistors feeding HALL_AMBIENT to strip J1 pin 17. Pins 18–20 remain AGND. The pickup-sized reference outline is 95.55 mm × 20 mm with two 3.2 mm NPTH mounting holes on 89.5 mm centres. There is no HALL_8 string net. Controller AIN7 has three selectable sources: the outer-sensor average, the existing OPA2320 calibration pair, and the existing TRRS witness coil. U4 retains calibration/witness selection; new U6 selects the ambient pair against VCM_1V65 or the existing U4 output. The TRRS witness interface and ESD protection remain intact.


## Native seven-string pickup mechanical interface

The sensor strip now has a conventional seven-string humbucker-style mounting interface. The reference envelope is 95.55 mm wide by 20.0 mm deep, with two non-plated 3.2 mm clearance holes on a 89.5 mm centre span and the hole line centred across the board depth. The holes accept common #3-48 pickup mounting screws and M3 hardware; use the normal pickup springs or compressible foam below the assembly for height adjustment. The mounting holes are mechanical-only and do not connect to AGND or any signal net.

All nine Hall sensor centres remain 10.2 mm apart (81.6 mm first-to-ninth span); the seven string sensors occupy the middle 61.2 mm. The 89.5 mm nominal screw span is a practical cross-vendor reference: published 7-string examples range from 89.0 mm (Fishman) through 89.5 mm (Bare Knuckle) to 89.76 mm (DiMarzio). The 3.2 mm clearance holes provide limited fit tolerance across those examples, but this is not a guarantee for every pickup baseplate, cavity, pickguard, or direct-mount screw arrangement. Verify the actual guitar cavity and hardware before cutting wood or ordering a production PCB. This is a pickup-sized mechanical reference, not a claim of universal drop-in compatibility.

Sources: [Fishman Fluence pickup dimensions](https://fishman.com/wp-content/uploads/2025/01/Fluence_Electric_Guitar_Pickup_Dimensions.pdf), [Bare Knuckle 7-string humbucker dimensions](https://www.bareknucklepickups.co.uk/upload/support/ALL_7_String_50866d9.pdf), and [DiMarzio 7-string humbucker dimensions](https://d2emr0qhzqfj88.cloudfront.net/s3fs-public/diagrams/7_String_Pickup_Dimensions_5.pdf).

## Nine-sensor ambient reference

The agreed nine-sensor physical layout and three-source AIN7 implementation are specified in [Design Note 016](../design-notes/016-nine-sensor-ambient-reference.md). U_H2–U_H8 remain the seven independent string channels; U_H1/U_H9 are averaged through matched R100/R101 onto HALL_AMBIENT and strip connector pin 17. Controller U4 retains calibration/witness selection, while U6 adds ambient-versus-existing-path selection referenced to VCM_1V65. The new active-low selector uses Teensy 4.0 pin 14/A0 at J3.13. Calibration, TRRS witness, module detection, and ESD protection remain in place.


## ADS9308V8I single-ADC backside placement study

The separate [Design Note 019](../design-notes/019-ads9308v8i-backside-placement.md) and [ads9308v8i-sensor-acquisition-study.kicad_pcb](ads9308v8i-sensor-acquisition-study.kicad_pcb) are a placement-only alternative based on the existing Rev A sensor-strip geometry. Hall sensors and their bypass capacitors remain on the top side; an ADS9308V8I 64-pin VQFN, local 1.8 V LDO, ferrite bead, and ADC/reference bypass parts are placed on the underside. The 2×10 sensor header and R100/R101 ambient averaging resistors are removed only in this study copy; nine top-side 1 µF / 1 MΩ / 1 kΩ / 10 nF input-filter networks are placed and net-mapped, and J2 is a compact 2×8, 1.27 mm-pitch controller interface carrying one-lane SPI, power, and the controller-side witness differential pair.

The board file has no analog input routing and is explicitly not for fabrication. Package-envelope 3D models are attached for the ADS9308V8I, Hall sensors, passives, LDO, and a generic 1.27 mm header; the ADS9308 model is an outline-based approximation and the connector model is only a placeholder. The Rev A sensor-strip and controller board files are not modified. The accompanying ads9308v8i_design_contract.py and test_ads9308v8i_placement.py preserve channel allocation, sample-rate/latency calculations, SPI frame occupancy, power estimates, connector pinout, and the exact 10.2 mm sensor geometry as executable invariants.
