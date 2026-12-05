# Stage 3 — Shared Hall supply and return network

**Status:** The schematic-level DC topology and its analytical/ngspice cross-check are defined. No physical shared-supply or ground-return impedance has been measured or extracted. The corresponding roadmap checklist item remains open.

## Purpose

The nine-channel Hall AFE reference currently uses an ideal 5 V source and ideal common ground. That baseline cannot expose the first-order coupling caused by a finite shared sensor-rail source impedance or a shared sensor-return impedance.

This study defines the electrical topology needed to analyze those paths before any future physical extraction. It accepts shared and per-channel resistance values as explicit inputs. It does not guess those values from a non-existent PCB, choose a regulator, or authorize physical layout.

## Schematic-level topology

The model contains:

- One common 5 V source impedance between the regulator reference node and the shared positive sensor rail.
- Nine individual positive-rail branch impedances, one for each Hall sensor.
- Nine explicit Hall supply-current loads, one per sensor.
- Nine individual sensor-return branch impedances connected to one common sensor-return bus.
- One common return impedance between the sensor-return bus and ADC analog ground.
- Nine Hall observation sources whose ADC-ground-referenced voltage includes the corresponding local sensor-return rise.
- The existing 100 Ω Hall-output resistance assumption, 680 Ω + 680 Ω passive AFE, and 1 MΩ ADS9324 input load.
- The AIN10 10 kΩ / 10 kΩ sensor-rail monitor, loaded by the 1 MΩ ADC input; its divider current is included in common positive-source loading.

The shared positive and return impedances and each channel's branch impedances are independent model inputs. The per-channel supply-current vector is also independently configurable; no production distribution is inferred.

## DC equations

For sensor currents \(I_i\), the total array current is:

\[
I_\mathrm{array}=\sum_{i=1}^{9} I_i
\]

With common positive supply resistance \(R_{S,c}\), common return resistance \(R_{G,c}\), per-channel supply resistance \(R_{S,i}\), and per-channel return resistance \(R_{G,i}\):

The AIN10 monitor draws current from the shared positive rail. Its effective DC path to ADC analog ground is:

\[
R_M=R_\mathrm{top}+(R_\mathrm{bottom}\parallel R_\mathrm{ADC})
\qquad
I_M=\frac{V_\mathrm{bus}}{R_M}
\]

The shared positive-source equation therefore includes both the nine sensor loads and the AIN10 divider load:

\[
V_\mathrm{bus}
=
V_\mathrm{source}-R_{S,c}(I_\mathrm{array}+I_M)
=
\frac{V_\mathrm{source}-R_{S,c}I_\mathrm{array}}
{1+R_{S,c}/R_M}
\]

The shared return bus carries the modeled Hall supply currents; the AIN10 monitor return is connected directly to ADC analog ground:

\[
V_\mathrm{ground}=R_{G,c}I_\mathrm{array}
\]

\[
V_{\mathrm{CC},i}=V_\mathrm{bus}-R_{S,i}I_i
\qquad
V_{\mathrm{GND},i}=V_\mathrm{ground}+R_{G,i}I_i
\]

\[
V_{\mathrm{sensor},i}=V_{\mathrm{CC},i}-V_{\mathrm{GND},i}
\]

The Hall output, measured relative to ADC analog ground, is:

\[
V_{\mathrm{Hall},i}
=
V_{\mathrm{GND},i}
+
\operatorname{clip}
\left(
\alpha_i V_{\mathrm{sensor},i}+S_i B_i,\,
0.2,\,
V_{\mathrm{sensor},i}-0.2
\right)
\]

The DC positive-input gain includes the existing Hall source assumption, both 680 Ω AFE resistors and the ADS9324 1 MΩ input load:

\[
G_\mathrm{AFE,DC}
=
\frac{1\,\mathrm{M}\Omega}
{100\,\Omega+680\,\Omega+680\,\Omega+1\,\mathrm{M}\Omega}
\]

AIN10 measures the shared positive rail bus relative to ADC analog ground through its loaded divider. The monitor current contributes to the common positive-source drop. It sees common positive-rail droop, but does not measure sensor-local ground rise or the individual sensor branch drop. The monitor therefore cannot by itself remove all shared-return or branch-induced Hall offsets.

The behavioral Hall output source is expressed relative to ADC analog ground as local-return rise plus the sensor's clipped ratiometric output. It is an observation source for the DC node comparison; its output-load current is not folded into the separate datasheet ICC constant-current scenarios. The 100 Ω output source and passive AFE still establish the modeled ADC input loading.

## Sensor supply-current evidence

The study preserves the three existing 5 V source interpretations separately:

| Scenario | Per-sensor current | Evidence class |
|---|---:|---|
| TI DRV5055 Rev C Table 5-5 typical, B = 0 mT | 3.0 mA | Datasheet table typical |
| TI DRV5055 Rev C Table 5-5 maximum, B = 0 mT | 5.0 mA | Datasheet table maximum |
| TI DRV5055 Rev C Figure 5-13 at 20 °C | 6.1 mA | Approximate visual read of typical curve |

The Figure 5-13 visual read remains inconsistent with the Table 5-5 maximum and is not promoted into a guaranteed limit. The model does not average or combine these evidence classes. It does not assume a production-lot spread or a transient current waveform.

Source: Texas Instruments, [DRV5055 Rev C, SBAS640C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), Table 5-5 and Figure 5-13.

## Validation

The runner calculates all nine channels and runs an equivalent ngspice DC network for each of the three distinct current scenarios. The regression suite also compares the analytical and SPICE node voltages using deliberately nonzero, unequal test impedances and nonuniform per-channel current inputs.

The software check compares 39 DC nodes per scenario: shared rail, common return, AIN10, and four nodes for each of nine channels. The 0.2 µV tolerance is solely an analytical-versus-ngspice implementation check. It is not a hardware acceptance threshold.

Run locally on Ubuntu 24.04 with the workflow's pinned ngspice and Python environment:

\`\`\`sh
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_rail_return.py' --verbose
python signal_processing/stage3_shared_rail_return.py --output-dir artifacts/stage3-shared-rail-return
\`\`\`

To evaluate explicit resistance inputs, supply all four values. These are user-provided model inputs, not defaults or project selections:

\`\`\`sh
python signal_processing/stage3_shared_rail_return.py \\
  --supply-common-ohm 0.02 \\
  --supply-branch-ohm 0.005 \\
  --return-common-ohm 0.015 \\
  --return-branch-ohm 0.004 \\
  --output-dir artifacts/stage3-shared-rail-return-example
\`\`\`

The script emits the full machine-readable report and the rendered reference netlist. Its default zero-impedance case is an ideal-reference baseline; a zero value is rendered as a 1 pΩ numerical short for ngspice and is not a physical estimate.

## Explicit limitations and next evidence

This is a **DC resistive schematic topology**, not a complete frequency-dependent power-distribution model. It does not include regulator control-loop output impedance, local bypass capacitance, capacitor ESR/ESL, inductive return paths, sensor current transients, cable impedance, connector impedance, a PCB ground-plane geometry, or extracted parasitics.

No board layout is active in the project. Consequently, no PCB supply/ground impedance can be verified at this stage. The Stage 3 shared-impedance checklist remains unchecked. Completing it in the future requires the actual schematic-level power network to be reviewed and traceable physical or extracted impedance data to be supplied; the values must not be inferred from this study's software test fixtures.

This document defines a useful DC network boundary for that later work. It does not close the shared-impedance acceptance requirement, the measured/FEA field-map requirement, or the AC-crosstalk evidence requirement.

The next-step intake contract is documented in [Stage 3 shared-rail impedance evidence and mismatch propagation](stage3-shared-rail-impedance-evidence.md). It fixes the 18-port VCC/GND reference convention, provenance and source-file hashes, matrix reciprocity/passivity checks, and the 9×9 sensor-current transfer analysis. Its fill-in template is intentionally marked `not_supplied`; no impedance values are fabricated. The measured/extracted PCB impedance roadmap row remains unchecked until a real board revision and reviewed evidence exist.
