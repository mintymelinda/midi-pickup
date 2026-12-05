# Stage 3 — Shared supply/return impedance evidence and mismatch propagation

**Status:** The schematic-level DC topology is defined and cross-checked against ngspice. This increment adds a strict intake contract for a future measured or electromagnetic-extraction 18-port board impedance matrix and a transfer-impedance analyzer. No active PCB layout, measured matrix or extracted PCB parasitics are present. The roadmap shared-impedance item remains unchecked.

## Why this increment exists

The preceding [shared Hall supply/return network study](stage3-shared-supply-return-network.md) defines one common sensor supply, nine feed branches, nine sensor-return branches and one common return. Its resistor values are explicit model inputs; the zero-ohm reference case is not an estimate of copper resistance.

The next roadmap requirement asks for **verified PCB shared-supply/ground impedance**. There is no active PCB layout in this project, so it would be incorrect to invent trace lengths, plane widths, copper weights, capacitor ESL/ESR or connector parasitics. This document defines the data boundary needed to consume real measurement or EM-extraction evidence later.

This is not a PCB design task and does not authorize layout work.

## Evidence contract

The strict schema is [shared-rail-impedance-evidence.schema.json](../hardware/measurements/shared-rail-impedance-evidence.schema.json). A deliberately invalid, fill-in-only [template](../hardware/measurements/shared-rail-impedance-evidence-template.json) is provided for future capture planning. Its evidence class is not_supplied so it cannot be mistaken for accepted evidence.

Only measured and extracted are accepted by the analyzer. Each document identifies:

- Board identifier, PCB revision, schematic revision and the exact 40-character source commit.
- Measurement or extraction timestamp, method, instrument/solver and version, setup/mesh, calibration or validation reference, and boundary notes.
- Operating temperature and sensor rail voltage, required frequency band, regulator termination and reference-plane descriptions.
- Whether local sensor decoupling, shared-rail decoupling and the AIN10 monitor load are included. Regulator output impedance is excluded from this passive PCB network and must be represented separately.
- Exactly four hash-checked source roles: schematic/netlist, PCB geometry, stackup, and raw measurement or extraction data.
- One complex 18×18 impedance matrix at each frequency.

A file hash proves identity of the supplied file, not that it is the installed board, correct stackup, correct configuration or a valid measurement. Those remain review responsibilities.

## Port convention

The reference node is ADC_AGND. The exact port order is:

\[
[VCC_1,GND_1,VCC_2,GND_2,\ldots,VCC_9,GND_9]
\]

Every port voltage is referenced to ADC_AGND. Port current is positive when injected **into the board** at that named node relative to ADC_AGND.

Each frequency point supplies:

\[
Z_{pq}(f)=\frac{V_p(f)}{I_q(f)}
\]

Every element is stored as [real_ohm, imaginary_ohm]. The matrix must be 18×18, frequency points strictly increase, and the points must cover the complete frequency band declared by the evidence record.

For one sensor's load-current perturbation, current leaves the board at its VCC pin and returns to the board at its GND pin. Under the declared port convention this is −I at VCC and +I at GND. The analyzer constructs all nine such excitation vectors and calculates their coupled node-voltage response from the measured/extracted matrix.

## Numeric integrity checks

The analyzer checks:

- **Reciprocity:** the passive board network's matrix is symmetric within a fixed numerical representation tolerance.
- **Passivity:** the Hermitian part \((Z+Z^H)/2\) is positive semidefinite within a fixed numerical tolerance.
- Correct matrix dimensions, finite real/imaginary values, unique and complete source roles, strict frequency order and declared-band coverage.
- All source-file paths remain inside the evidence root and their SHA-256 digests match.

These are data integrity and passive-network consistency checks. Their tolerances are not a PCB voltage-drop, noise, crosstalk or product acceptance threshold. They do not authenticate the measurement fixture, calibration, solver convergence or CAD revision.

## Transfer-impedance propagation

For each sensor-current injection j, the analyzer calculates the 18 node voltages per ampere. It then derives:

\[
Z_{\Delta V_{S},ij}(f)
=
-\frac{\Delta(VCC_i-GND_i)}{\Delta I_j}
\]

The negative sign expresses a positive sensor supply droop for a positive current draw. It also calculates the existing Stage 3 stress-fixture Hall-output transfer:

\[
Z_{Hall,ij}(f)
=
q_i\frac{\Delta VCC_i}{\Delta I_j}
+
(1-q_i)\frac{\Delta VGND_i}{\Delta I_j}
\]

and passes this through the existing AFE small-signal transfer to produce an AIN-positive transfer-impedance matrix. All three outputs are in ohms (V/A), are 9×9 complex matrices, and retain magnitude and phase.

The q_i values are inherited from the current Stage 3 deterministic stress fixture. They are **not** measured DRV5055 quiescent-output calibration values. The AFE transfer retains the existing assumed 100 Ω Hall source, 680 Ω + 680 Ω resistors, 3.3 nF shunts and 1 MΩ / 10 pF ADS9324 input approximation. This is a propagation example, not a measured AFE characterization.

No channel current-noise or load-transient spectrum is supplied by this contract. Therefore the analyzer reports transfer impedance per ampere; it does not invent a time-domain voltage error or a numeric mismatch acceptance result. Once traceable sensor-current spectra exist, they can be multiplied by the transfer matrix to produce a frequency-domain disturbance budget.

## Run locally

~~~sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_impedance_evidence.py' --verbose
~~~

Analyze a populated, reviewed evidence document:

~~~sh
python signal_processing/stage3_shared_impedance_evidence.py \
  --input path/to/shared-rail-impedance-evidence.json \
  --evidence-root path/to/board-evidence \
  --report artifacts/stage3-shared-rail-impedance/transfer-impedance-report.json
~~~

The evidence root must contain the four hash-listed source files. Do not run the fill-in-only template as evidence.

## Completion condition

The roadmap row remains unchecked. It can be considered for completion only after a real board revision exists and the following are supplied and reviewed:

1. The exact schematic/netlist, PCB geometry and stackup tied to the same source revision.
2. Calibrated multiport measurements or a validated electromagnetic extraction with explicit reference planes, termination, decoupling and AIN10 loading state.
3. Complete frequency coverage for the declared operating band, with the 18-port matrix and original raw/source files.
4. A review of source provenance, measurement/solver uncertainty, reciprocity/passivity diagnostics and the resulting 9×9 channel transfer matrices.
5. A separate mismatch/noise budget that combines the reviewed impedance matrix with traceable sensor-current spectra and the minimum-string field/signal requirement.

Until then, no PCB impedance is verified, no numerical mismatch threshold is selected, and the overall Stage 3 exit gate remains unmet.
