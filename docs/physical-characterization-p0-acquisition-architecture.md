# P0 — Experimental acquisition architecture and minimum electronics build

**Status:** Owner-approved experimental acquisition architecture. Approved 2026-12-05 and merged in PR #150 as `40bd97c`. This selects the ADS9324 nine-Hall-plus-AIN10 interface as the experimental target only; it is not a production ADC selection, production firmware approval, schematic release, or PCB layout authorization.  
**Authority:** [Physical characterization and experimental hardware roadmap](physical-characterization-roadmap.md), [P0 measurement matrix](physical-characterization-p0-measurement-matrix.md), [Stage 1 electrical interface](stage1-electrical-interface-contract.md), and [P0 channel-map reconciliation](physical-characterization-p0-channel-map-reconciliation.md).  
**Approval baseline:** `main` merge commit `40bd97cf0aaa29f4a1182e7e2f2a46e20a06ef8c` (PR #150). Exact-head run #1050 and post-merge `main` run #1051 both passed all 88 workflow steps.

## 1. Decision this document is trying to close

The experiment needs nine independent Hall observations, two outer reference positions included in those nine, and a separately measured Hall sensor rail. The existing firmware cannot represent that contract:

- The Stage 1 candidate describes one ADS9324 with sixteen simultaneous channels: AIN1–AIN9 for the nine Hall observations, AIN10 for the sensor-rail monitor, and AIN11–AIN16 reserved.
- The current firmware configures one ADS131M08 at 32 kSPS and decodes eight inputs as seven string samples plus one auxiliary sample. It has no independent samples for both outer references and no separate sensor-rail monitor.

Those are different architectures, not interchangeable channel labels. Channel 7 in the current firmware must not be renamed to an outer reference or rail monitor.

## 2. Recommended experimental acquisition target

**Approved experimental target: use the existing ADS9324 / nine-Hall-plus-AIN10 Stage 1 interface as the experimental electrical target.**

Reasons:

1. It represents all nine Hall observations and the rail monitor with one simultaneous-sampling converter.
2. It uses one uniform voltage-input channel architecture for all nine Hall outputs.
3. It retains six reserved channels for diagnostic or future experiments without requiring a second synchronized ADC.
4. The Stage 3 Hall AFE, noise, input-range, calibration, crosstalk and startup models already use this converter as their candidate.
5. The current ADS131M08 firmware is not a valid implementation of the ten-observation interface. Reworking it by aliasing channels would hide a real loss of information.

This recommendation is **experimental only**. It does not select a production ADC, Hall suffix, regulator, filter value, OSR, DOUT_LENGTH, SCLK, or controller implementation.

### Firmware separation

- Preserve the current ADS131M08 firmware and its host/compile-tested behavior as a distinct seven-string-plus-auxiliary implementation. Do not silently migrate or delete it as part of the experiment.
- Put any ADS9324 work in a separate driver, frame contract, channel schema and build target. Do not share ADS131M08 frame constants, register assumptions, or startup sequencing.
- Do not claim the ADS9324 path works on Teensy merely because its pin/peripheral mapping is plausible. The FlexIO1 study is source-level feasibility only.
- The experimental board may expose a controller mezzanine/header so controller capture can be changed without respinning the analog board.

## 3. Minimum experimental electronics assembly

The objective is to measure the candidate circuit and its parasitic paths, not to reproduce a product enclosure or production controller. Keep the sensor/mechanical fixture, analog/ADC assembly and controller capture adapter separable where that avoids freezing unknown geometry or firmware.

### 3.1 Nine-channel sensor and power network

Provide nine independently identifiable Hall supply/return branches and preserve the exact impedance-contract port order:

`VCC1, GND1, VCC2, GND2, …, VCC9, GND9`

Required access:

- Kelvin-capable voltage sense at each named VCC and GND port, referenced to ADC_AGND.
- A safe, current-limited means to inject a calibrated small-signal current at each port in turn while observing the response at the other ports.
- A clearly identified ADC_AGND reference point and documented return-current convention.
- A defined connection boundary for the Hall devices and their local bypass capacitors. Remote sensors, adapters and harnesses must be either excluded from the board matrix or explicitly included and characterized.
- Configurable, documented local and shared decoupling options. The evidence manifest must say which are populated/included.
- Sensor-rail monitoring with the AIN10 divider loading represented in the same configuration used by the model.

Keep `V5_SENSOR`, ADC 5 V analog, ADC 1.8 V analog, and 3.3 V digital I/O as separately observable domains. Provide safe configurable source/termination links and current measurement access so common-source, separate-source and regulator-boundary cases can be measured without modifying copper after fabrication. No regulator or shared-source topology is selected here.

For the existing 18-port evidence contract, regulator output impedance is excluded from the PCB matrix. The regulator/source termination must be declared for each measurement, and regulator output impedance must be characterized or modelled separately. Do not combine regulator and PCB impedance into one result while retaining the current evidence schema/reference boundary.

Do not reduce the 18-port network to a single aggregate supply test. The experiment must support the complete complex 18×18 `Z(f)` matrix or an independently validated extraction with the same port convention.

### 3.1.1 Stackup and trace witness coupons

Keep the system-level 18-port measurement distinct from a simple trace coupon. The 18-port matrix captures the coupled rail/return network, including its defined source boundary, branches, local/shared decoupling and loading. A coupon can validate the fabricated stackup and selected interconnect models, but it cannot replace that matrix.

Reserve panel space, where practical, for electrically isolated witness structures built with the same approved stackup and copper process as the experimental board:

- A four-terminal DC resistance structure for representative supply and return copper paths.
- A representative paired supply/return trace or plane transition, including the selected via structure and reference-plane arrangement.
- A suitable two-port VNA/TDR coupon or calibration structures (open/short/load/thru as supported by the selected measurement method) to characterize the fixture, launch and interconnect.

The exact geometry, line type, coupon dimensions and measurement band must be derived from the frozen stackup and the measurement instrument; do not insert arbitrary 50 Ω geometry into a low-impedance power-distribution network. Tie every coupon to the same board/stackup revision and archive its CAD and raw measurement. Use coupon results to validate stackup/launch assumptions and EM extraction, not to claim that the full nine-branch board impedance has been measured.

### 3.2 Nine matched analog observation paths

Provide nine independent Hall-output-to-ADC paths. Each channel needs:

- An identified Hall-output measurement point before its AFE.
- A documented injection point at the Hall-output boundary.
- A restorable isolation/bypass arrangement so a calibrated aggressor can be applied without back-driving the Hall sensor.
- Accessible AFE components and documented options for the candidate series resistors, shunt capacitors and AINM return.
- A low-loading ADC-input observation point at both AINP and AINM.
- A second, distinct injection boundary at the ADC input for separating ADC/input-board coupling from Hall-output-to-ADC coupling.

Retain the current 680 Ω / 680 Ω, 3.3 nF / 3.3 nF and 1.47 kΩ values as candidate starting populations only. Provide explicit footprints/links for documented alternatives and DNP states; do not make the first prototype dependent on an unverified 100 Ω Hall output-resistance assumption. Probe capacitance and input resistance must be included in the circuit/model boundary.

The nine-channel crosstalk campaign must be capable of measuring all 72 directed aggressor-to-victim pairs, with simultaneous victim capture, matched no-aggressor baselines, declared source impedance and preserved detection-floor information.

### 3.3 ADC and controller boundary

The approved experimental target uses the Stage 1 logical assignment:

| ADC inputs | Function |
|---|---|
| AIN1–AIN7 | Seven independent string Hall observations |
| AIN8 | Left outer Hall reference |
| AIN9 | Right outer Hall reference |
| AIN10 | V5_SENSOR rail monitor |
| AIN11–AIN16 | Reserved / diagnostic access |

Expose the actual ADC control and timing boundaries: CONVST, DRDY, CS, SCLK, SDI, SDOUT, RESET, D7:D4 and the relevant ADC rails/references. Provide observation at the ADC pins and at the controller receiving pins, not merely at a convenient connector. Keep pin mapping, DOUT_LENGTH, OSR, clock edge and frame format open until the capture prototype and the current datasheet timing budget are reconciled.

A Teensy 4.0 module/header is preferable to embedding an unchangeable controller implementation in the first analog characterization board. The separate FlexIO1 loopback prototype should prove pin mux, timer start/stop/re-arm, shifter order, DMA buffer completion, partial-frame handling and sustained buffer turnover before a real ADC is connected. The candidate 12 MHz SCLK calculation is not timing closure: the documented 12.167 ns first-order margin excludes board skew, jitter, thresholds and uncertainty.

### 3.4 Mechanical sensor fixture remains a separate source of truth

Do not derive sensor placement from obsolete Rev A geometry or the 10.2 mm concept spacing. The mechanical fixture must establish actual string centre-lines, Hall active points/axes, magnet pose, datum repeatability and displacement measurement. If the electrical board cannot carry sensors at the final measured geometry, use an identified sensor carrier and characterize its interconnect as part of the measurement boundary. Do not hide harness impedance or magnetic perturbation inside the electrical-board result.

## 4. What this limited build can settle

| Evidence question | Physical experiment | Model / evidence destination |
|---|---|---|
| Shared sensor rail and return coupling | Complete 18-port complex impedance versus frequency; repeat with declared decoupling and regulator terminations | [18-port evidence contract](../hardware/measurements/shared-rail-impedance-evidence.schema.json) and [transfer analyzer](../signal_processing/stage3_shared_impedance_evidence.py) |
| Hall source loading and per-channel AFE mismatch | Measure source impedance, loaded transfer, gain/phase spread and temperature dependence | [Hall AFE model](../signal_processing/hall_afe_design.py) and [channel mismatch study](../signal_processing/ads9324_channel_mismatch_crosstalk_study.py) |
| AC crosstalk | Synchronized raw captures for all 72 directed pairs, with baseline and injection boundary | [Raw-capture contract](../hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json) |
| Rail current and transient behavior | Per-branch current, inrush, ripple and load-step response | [Shared rail model](../signal_processing/stage3_shared_rail_return.py) plus reviewed physical extension |
| ADC/controller capture | Pin-level CONVST/DRDY/CS/SCLK/data traces, frame integrity, DMA cadence and dropped-frame tests | Stage 1 interface and P4d capture evidence |
| Field map and minimum useful signal | Metrology-registered 3D field and displacement sweeps, plus real string captures | Existing measured/FEA field-map and minimum-string evidence contracts |

A PCB result is not automatically a vendor-silicon characterization. The measurement plan must separate board interconnect, sensor load, ADC input behavior, magnetic coupling, fixtures and instrument feedthrough wherever possible.

## 5. Ordered P0 work before layout

The P0 gate remains the entry criterion for placement/routing. The work should proceed in this order:

1. **Owner architecture disposition — complete:** the owner approved the ADS9324 experimental target and nine-Hall-plus-AIN10 contract; PR #150 merged this disposition as `40bd97c`. It remains experimental-only. Do not revise Stage 1, the field-map translation or schemas unless later evidence requires a documented architecture change.
2. **Controller proof:** implement the minimum Teensy 4.0 FlexIO loopback prototype from the existing feasibility study. Prove the exact frame trigger, SCLK burst, shifter/DMA order, frame boundary and cache-safe buffer turnover. Do not connect the ADC until loopback data is deterministic.
3. **ADC mode closure:** compare the actual supported OSR / output format / DOUT_LENGTH choices at the required cadence. Reconcile noise and latency benefits with complete CONVST-to-readout timing; do not select by payload-only SCLK arithmetic.
4. **Measurement setup:** name the actual VNA/impedance analyzer or equivalent injection/measurement method, oscilloscope/digitizer, probes, adapters, calibration services, raw formats, measurement bands and uncertainty budgets. Show that the setup can cover the required matrix and crosstalk measurement boundaries.
5. **Mechanical interface:** identify the actual string set and magnet/sensor assembly; select physical datum features, a repeatable displacement reference and sensor-carrier registration method. Record unresolved geometry as P1 work, not assumed coordinates.
6. **Safety and configuration:** approve current limits, source/termination states, fault-injection boundaries, discharge/ESD practices and explicit stop conditions for first power-on.
7. **Independent interface review:** approve the experiment matrix, channel contract, schematic/netlist boundary, measurement plan and uncertainty records. Only then may P2 schematic/placement/routing proceed.

The two initial P0 planning artifacts are complete on `main`, and the owner-approved ADS9324 experimental acquisition disposition is recorded by PR #150. This closes the architecture-choice question only. The ADS9324 driver/frame parser/channel-schema implementation, Teensy 4.0 FlexIO loopback proof, ADC mode/timing closure, measurement/instrument setup, physical datum implementation, safe operating conditions and independent interface review remain open. No P0 acceptance checkbox is marked complete by this disposition.

## 6. Explicit non-goals

- No production PCB, production BOM, product enclosure or manufacturing release.
- No reuse, extension or resurrection of obsolete Rev A or alternative PCB layouts.
- No selection of DRV5055 suffix, regulator, ADC mode, RC values, input protection or final controller architecture.
- No assumption that a synthetic impedance matrix, SPICE model, typical curve or host test is measured physical evidence.
- No Stage 3 exit claim and no change to the synthetic roadmap checklist.
