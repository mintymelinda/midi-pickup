# Experimental Pickup — Coordinate and Mechanical Interface Definition

**Status:** Coordinate convention drafted for P0 review. No physical datum features, sensor coordinates, string positions, magnet dimensions, displacement ranges or mechanical tolerances are released.  
**Authority:** [Physical Characterization and Experimental Hardware Roadmap](physical-characterization-roadmap.md) and [P0 requirements-to-measurement matrix](physical-characterization-p0-measurement-matrix.md).  
**Machine-readable destination:** [Measured/FEA field-response input schema](../hardware/magnetic-model/field-response-input.schema.json).

## 1. Purpose

This document defines a common language for locating the nine Hall sensing points, seven string centre-lines, magnet assembly and displacement axes. It prevents field measurements, FEA results, CAD geometry and displacement records from using unrecorded or mirrored coordinate systems.

It is an interface definition, not a mechanical design. It specifies no sensor spacing, string spacing, magnet dimensions, board outline, fixture dimensions, mounting holes, clearances, tolerances or displacement magnitudes. Those require measurement and P1 fixture design.

## 2. Canonical fixture frame

Use one right-handed Cartesian frame named `pickup_fixture`, with all positions expressed in **metres** and magnetic flux density vectors in **tesla**.

The positive directions are:

- **+X:** across the string array, from the low-B string side toward the high-E string side.
- **+Y:** along the strings, from the bridge toward the nut.
- **+Z:** defined by the right-hand rule, (+Z = +X \times +Y).

The right-handed sign is authoritative. The physical direction of +Z (toward or away from the string plane) must be stated in the fixture assembly record and verified by inspection. Never reverse an axis to make a plot look intuitive. Magnetic field vectors and sensor-sensitive-axis vectors retain their signed components in this frame.

### 2.1 Functional datum hierarchy

The coordinate origin (O_F=(0,0,0)) is the intersection of three functional datum references:

| Datum | Functional definition | Coordinate role | Physical feature status |
|---|---|---|---|
| A — primary | Stable sensor-carrier reference plane used to establish the fixture's sensor-array plane | Establishes (Z=0) and the X–Y orientation | Actual surface/feature and its flatness are to be selected in P1 |
| B — secondary | Plane containing the low-B string centreline and parallel to the Y–Z plane | Establishes (X=0) and the low-B side of the array | Actual locator/feature is to be selected in P1 |
| C — tertiary | Plane normal to the string direction through an identified bridge-side fixture locating feature | Establishes (Y=0) and the bridge-side origin | Actual locator/feature is to be selected in P1 |

These functional datums must become physically accessible, inspectable features on the fixture. P1 must specify how each datum is materialized, how the frame is re-established after assembly/disassembly, and how flatness, perpendicularity, repeatability and measurement uncertainty are quantified. Do not use a PCB edge, silkscreen, component centroid or obsolete Rev A dimension as the mechanical datum unless it is explicitly selected and qualified in the new fixture design.

### 2.2 Coordinate transforms

Every instrument, CAD model and FEA model uses its own local frame. Store a rigid transform into `pickup_fixture` for each source frame:

[
\mathbf p_F = R_{F\leftarrow S}\mathbf p_S + \mathbf t_{F\leftarrow S}
]

where (R) is a proper rotation (orthonormal, determinant +1) and (mathbf t) is the translation, both with source frame identity and units recorded. A mirror/reflection transform is invalid. Store field-vector transforms without the translation term. Verify the transformed datum targets, not only the nominal CAD origin.

## 3. Sensor channel identity and mapping

There are two distinct orderings in the current repository. They must not be conflated:

1. The field-map input contract stores the nine geometry records in physical sequence: left outer reference, seven string observations, right outer reference.
2. The Stage 1 electrical interface labels H1–H7 as the seven string observations, H8 as the left outer reference and H9 as the right outer reference; these map to ADC AIN1–AIN9 respectively.

The translation below makes the relationship explicit within the Stage 1 ADS9324 logical contract. It is a proposed Stage 1 mapping only, not a validated mapping to the current firmware; see the [P0 firmware and channel-map reconciliation](physical-characterization-p0-channel-map-reconciliation.md). Do not use it for acquisition until the ADC/frame architecture and firmware are reconciled.

| Field-map record order (1-based) | Field-map `channel_id` | Stage 1 Hall channel | ADS9324 input | Physical role |
|---:|---|---|---|---|
| 1 | `outer_reference_left` | H8 | AIN8 | Left outer reference |
| 2 | `string_observation_1` | H1 | AIN1 | String 1 observation |
| 3 | `string_observation_2` | H2 | AIN2 | String 2 observation |
| 4 | `string_observation_3` | H3 | AIN3 | String 3 observation |
| 5 | `string_observation_4` | H4 | AIN4 | String 4 observation |
| 6 | `string_observation_5` | H5 | AIN5 | String 5 observation |
| 7 | `string_observation_6` | H6 | AIN6 | String 6 observation |
| 8 | `string_observation_7` | H7 | AIN7 | String 7 observation |
| 9 | `outer_reference_right` | H9 | AIN9 | Right outer reference |

Therefore the field-map record order translates to the Stage 1 electrical H/AIN order by the explicit permutation **[8, 1, 2, 3, 4, 5, 6, 7, 9]** (one-based channel numbers). Never zip the field-map sensor array directly to AIN1–AIN9 by index. This is an internally consistent translation of the Stage 1 ADS9324 contract only. The current repository firmware uses a different ADS131M08 eight-input frame and does not implement this nine-Hall mapping; the permutation is not verified for that firmware.

AIN10 is the V5_SENSOR rail monitor, not a tenth magnetic sensor. AIN11–AIN16 remain reserved in the current Stage 1 candidate.

## 4. Sensor position and sensitive-axis convention

For each field-map sensor record, retain:

- Stable `channel_id` from the table above.
- `position_m`: measured position of the Hall device's magnetic active point in `pickup_fixture`, not the package centre or PCB pad centroid unless the manufacturer's package drawing proves they coincide.
- `sensitive_axis_unit`: normalized, signed 3D vector for positive sensor sensitivity, expressed in `pickup_fixture`.

The package orientation and Hall-sensitive axis must be derived from the exact candidate part's manufacturer drawing/datasheet and checked against the assembled component orientation. A controlled known-direction field should verify the sign in the measurement setup. Do not assume all nine axes are identical or perfectly parallel; record actual installed orientation and uncertainty.

The outer reference channels are independently measured positions and axes. Do not infer that they are equally spaced, mirrored, or equivalent to string channels.

## 5. String centre-lines and displacement convention

The seven string IDs are `string_1` through `string_7`, preserving the synthetic model and field-map contract order. Their physical string identity, tuning, gauge, core/winding construction, material, manufacturer and lot must be recorded for every experiment. Identify explicitly which string ID is the low-B string for the installed seven-string set; do not infer it from a channel index.

For each string record:

- `centerline_position_m`: the measured rest-position centre-line point where that string crosses the common (Y=0) reference plane.
- `displacement_axis_unit`: normalized signed vector for the positive controlled displacement of that string in `pickup_fixture`.
- `validated_displacement_range_m`: measured negative and positive displacement limits for which the field derivative and response model are actually validated. The interval must strictly straddle zero.

Displacement is a signed scalar along the recorded per-string unit axis. Its sign is defined by the actuator's calibrated positive direction, and the actual string displacement—not merely the actuator command—is the measurand. The seven displacement axes may differ if the real excitation/fixture geometry requires it; do not force a common normal axis without measurement.

The first-order field contract describes independent local string derivatives and additive combination. It does not prove large-motion linearity or multi-string superposition. Use the 99-state full-field validation plan and retain pairwise interaction residuals. The finite-point audit is not a continuous-domain certificate; any full-domain error claim requires an independently reviewed bound.

## 6. Magnet and material configuration

The magnet is part of the coordinate-controlled experiment, not an undocumented fixture accessory. Each configuration must identify:
- Manufacturer, exact grade/material, part or custom-build identifier, lot/batch and magnetization direction.
- Native geometry file and SHA-256; dimensions and tolerances from the controlled drawing or metrology.
- Magnet pose in `pickup_fixture`, datum/retention method, polarity orientation and any adjustment mechanism.
- Temperature measurement location, thermal history/soak and any material coefficient source used by the analysis.
- All nearby ferromagnetic materials, fasteners, string supports and probe fixtures that could perturb the field.

A magnet change, rotation, replacement lot or changed fixture ferromagnetic content creates a new configuration identity and requires a new field-map evaluation. Do not reuse field values across changed configurations without a reviewed equivalence argument.

## 7. String, sensor and fixture geometry manifest

The coordinate and geometry handoff must include, with source references and hashes:

| Entity | Minimum physical record |
|---|---|
| Fixture | Datum feature IDs, native CAD, measured datum coordinates, material, fixture revision, locator/adjustment design and a drawing with inspection dimensions |
| Each Hall sensor | Logical/field-map ID, exact part and package, lot/marking, active-point offset from package datum, installed 3D position, signed sensitive axis, local decoupling configuration |
| Each string | Stable string ID, manufacturer/product, tuning, gauge, material and winding construction, lot/condition, measured rest centre-line, displacement axis and validated displacement range |
| Magnet assembly | Exact material/grade, part/lot, native geometry and hash, magnetization direction, mounted pose and retention method |
| Electronics assembly | Experimental board ID/revision, schematic/netlist revision, sensor/ADC part/lot identities, configuration links and measurement access references |
| Metrology setup | Instrument frame, transform to `pickup_fixture`, calibration, probe active point/orientation, measured uncertainty and date |

The existing field-map input schema carries the core sensor positions/axes, string centre-lines/displacement axes/ranges, static field vectors and the 9×7×3 derivative tensor. The geometry source files and configuration records must additionally preserve magnet, string construction, fixture and package-datum details, tied to the field-map dataset by its provenance/configuration hashes.

## 8. Geometry values deliberately not selected

- The 10.2 mm centre-spacing value in Stage 1 remains a conceptual sensor-array constraint only. It is not a released string pitch, sensor pitch, mounting pitch or coordinate value. Actual string spacing and sensor-to-string alignment must be measured from the chosen instrument/string assembly.
- No equal spacing, symmetry, common sensitive-axis direction, uniform string displacement axis, fixed sensor-to-string gap or magnet symmetry is assumed.
- No sensor or magnet coordinates, magnet dimensions, field values, displacement amplitudes or displacement ranges are populated by this document.
- No measurement acceptance tolerance is selected until the geometry/measurement uncertainty budget and intended physical use are reviewed.

## 9. P0/P1 interface acceptance

P0 can be considered interface-ready only when the proposed axis signs and channel permutation have been independently checked against the firmware, native channel definitions and acquisition software, and the owner/reviewer approves the frame conventions.

P1 then materializes the functional datums into real fixture features, defines the repeatable string-displacement actuator and metrology, and demonstrates coordinate registration/reassembly repeatability with an uncertainty budget. Sensor, string and magnet coordinates are populated only from measured or traceable FEA geometry. Passing P0/P1 does not itself pass the field-linearity or minimum-string evidence gates.
