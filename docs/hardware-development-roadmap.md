# Hardware Development Roadmap

**Status:** Active engineering plan  
**Scope:** Seven-string Hall-effect MIDI pickup, Rev A electronics, Teensy acquisition firmware, signal processing, mechanical assembly, and manufacturing outputs.

This roadmap describes work that can be completed in the development environment before physical parts or a test guitar are available. Calculations, CAD checks, circuit simulations, and synthetic-signal tests are useful engineering evidence, but they are not substitutes for bench measurements or a final instrument fit check. Each result must be labelled by its evidence class.

## Engineering principles

- Keep the seven sensor channels independent from sensor to ADC; do not sum them before conversion.
- Keep guitar-specific sensor spacing, board outline, magnet geometry, and mounting details adjustable until the target instrument is measured.
- Prefer reproducible, headless tools in CI. Pin tool versions or container digests when practical, and record tool versions in reports.
- Make early CI informative rather than pretending an unrouted PCB can pass fabrication-grade DRC.
- Do not suppress genuine errors to make a workflow green. Document intentional exceptions with a reason and a review owner.
- Avoid hardware-dependent CI requirements. Use host-side models, generated stimuli, and simulation until physical hardware becomes available.
- Distinguish **calculated**, **simulated**, **synthetically tested**, **CAD-checked**, and **bench-validated** results in documentation and generated reports.

## Current baseline

- Rev A controller/ADC schematic and provisional placement study are captured in KiCad 9 project files under [hardware/kicad](../hardware/kicad/README.md).
- The sensor-strip schematic captures seven DRV5055A2 devices and bypass capacitors. Its physical layout remains deferred.
- The controller PCB is a placement/connectivity study, not routed and not fabrication-ready.
- The first GitHub Actions run of the official KiCad 9 container workflow completed successfully. This establishes that the container can execute the current ERC/DRC commands; it does **not** mean the design has zero violations or that the board is fabrication-ready.
- The first workflow run's job succeeded, but its artifact listing was not visible through the available GitHub artifact query. Verify report publication and downloadability before treating report retention as proven.
- The initial KiCad workflow is deliberately report-only for design violations. It should become a blocking gate incrementally, after the design and rule set are mature.

## Workstreams and sequence

### 1. CAD validation and review artifacts

**Purpose:** Make schematic and PCB changes reviewable and catch structural mistakes before layout progresses.

Tasks:
1. Inspect the first real KiCad ERC and DRC JSON outputs. Confirm the workflow actually retains downloadable reports; fix artifact publication if necessary.
2. Record the current baseline findings, separating genuine schematic errors, intentional unused pins, and expected unrouted-board DRC findings.
3. Add machine-readable design invariants for the seven-channel architecture:
   - exactly seven assigned Hall signal nets;
   - expected mapping from each Hall signal to its ADS131M08 input pair;
   - channel 8 remains spare/disabled according to the documented design;
   - required supply and ground nets reach the intended components;
   - matched channel component values remain consistent;
   - footprint references and schematic/PCB parity remain valid.
4. Generate schematic PDF/SVG previews and a PCB render or 3D view in CI where supported.
5. Publish a concise design summary: component/footprint counts, net counts, unconnected items, board dimensions, and tool versions.
6. Keep DRC in report-only mode while routing is incomplete. Once the board is routed, resolve genuine findings and document intentional exceptions before enabling violation-based failure.

Acceptance:
- KiCad CLI opens both schematics and the PCB in the official container.
- ERC/DRC reports are accessible from the workflow run.
- Invariant checks fail on deliberate test mutations and pass on the current design.
- Generated review artifacts correspond to the exact commit being reviewed.

### 2. Circuit simulation with ngspice

**Purpose:** Quantify analog assumptions without waiting for components or a bench setup.

Build reproducible ngspice testbenches for:
- the 10 kΩ / 10 kΩ VCM divider and filtering;
- OPA320 unity buffer, 15 Ω isolation resistor, and reservoir capacitor;
- one representative AC-coupled Hall input channel;
- the differential input RC network and its seven-channel matching;
- supply startup and load-step behavior where adequate device models exist.

Evaluate:
- VCM startup, settling, ripple, and load response;
- buffer stability and transient response with the post-isolation reservoir capacitor;
- AC-coupling and differential-filter frequency response;
- component-tolerance sensitivity and effective capacitor-value assumptions;
- headroom at the ADC pins for bounded sensor-output scenarios;
- noise contributions where model quality supports a defensible estimate.

Model policy:
- Use vendor macromodels when available and compatible; record their source and revision.
- Use explicit idealized or behavioral models only for the behavior they represent.
- Do not invent a noise model or claim realistic noise performance from an ideal source.
- Label model limitations and parameters that still require datasheet or bench confirmation.

Acceptance:
- Simulation decks run reproducibly in a versioned container.
- CI stores raw simulation outputs and plots.
- Key operating points and frequency-response limits are checked automatically.
- Reports clearly distinguish model output from measured circuit behavior.

### 3. Electrical design invariants and power/timing budgets

**Purpose:** Catch cross-file errors that ERC/DRC cannot understand.

Automate checks for:
- sensor-to-ADC channel mapping and connector pinout;
- VCM network topology and matched per-channel component values;
- regulator input/output and rail consumers;
- ADC reference, clock, reset, chip-select, and DRDY connectivity;
- Teensy 4.1 pin assignments and voltage-domain assumptions;
- connector pin numbering and ground-return adjacency;
- expected component values, package identifiers, and footprint assignments.

Add calculation scripts or documented notebooks for:
- 3.3 V rail current and regulator thermal margin;
- ADC SPI frame bandwidth including status/CRC configuration;
- Teensy buffering and DMA service budget at the target frame rate;
- ADC digital-filter group delay and end-to-end latency budget.

Acceptance:
- Each check is traceable to a design requirement or datasheet constraint.
- A deliberately broken mapping, missing rail, or changed channel value causes CI to fail with an actionable message.
- Derived numbers include their assumptions and source references.

### 4. Teensy firmware CI and ADC host model

**Purpose:** Develop and test acquisition firmware without a physical Teensy or ADS131M08.

Tasks:
1. Establish a reproducible Teensy 4.1 build using the selected toolchain and board support package.
2. Separate hardware register/SPI access from acquisition framing and higher-level logic so the latter can be compiled and tested on the host.
3. Add host-side unit tests for ADS131M08 frame parsing, sign extension, channel ordering, status/CRC handling, reset/configuration sequences, and fault reporting.
4. Create a deterministic ADS131M08 SPI peripheral model that can provide register responses, DRDY events, valid sample frames, malformed frames, timeouts, and reset behavior.
5. Test bounded ring/double buffers, frame sequencing, overrun detection, and recovery.
6. Add static analysis and sanitizers to host tests where supported.

Acceptance:
- CI builds the Teensy firmware from a clean checkout.
- Host tests run without physical hardware.
- Simulated SPI tests cover normal acquisition and injected faults.
- The firmware reports dropped frames and buffer overruns rather than silently losing alignment.
- Hardware-specific timing claims remain provisional until measured on a real Teensy.

### 5. Signal-processing research and synthetic test corpus

**Purpose:** Develop pitch tracking against known ground truth before pickup recordings exist.

Generate deterministic seven-channel signals with configurable:
- fundamental frequency across the instrument's range, including low B;
- harmonic balance and strong second/third harmonics;
- pluck attack, decay, sustain, and release;
- vibrato, bends, slides, and pitch transitions;
- noise, hum, clipping, and amplitude variation;
- simultaneous notes, sympathetic components, and controlled channel crosstalk.

Benchmark candidate algorithms rather than committing prematurely to one:
- autocorrelation and YIN-family estimators;
- harmonic product/spectral approaches;
- hybrid time/frequency estimators and confidence logic.

Measure:
- pitch error in cents and octave-error rate;
- onset and release detection latency;
- bend tracking error, jitter, and update cadence;
- missed and false notes;
- CPU time and worst-case processing budget per block;
- behavior under low fundamentals and dominant upper harmonics.

Acceptance:
- Every generated fixture carries machine-readable ground truth.
- Tests include single-string and seven-string simultaneous cases.
- Performance thresholds are explicit and versioned.
- Synthetic results are not described as real-pickup performance; recorded-instrument validation remains a later milestone.

### 6. Parametric mechanical CAD

**Purpose:** Explore assembly and clearances without locking the design to an unmeasured guitar.

Use a scriptable CAD workflow (for example, FreeCAD or OpenSCAD) to model:
- adjustable seven-sensor carrier;
- replaceable sensor pockets and package-orientation references;
- provisional magnet/pole-piece placeholders;
- height-adjustment and mounting concepts;
- controller-board and connector envelopes;
- cable exits, keep-outs, and assembly access.

Keep string spacing, sensor row position, pickup envelope, magnet dimensions, and mounting datums as named parameters. Use example dimensions only as clearly labelled scenarios, never as the assumed target guitar.

Acceptance:
- Parametric source files are version-controlled.
- CI can regenerate neutral exchange meshes or STEP/STL outputs where tool support permits.
- Clearance checks run against parameterized scenarios.
- Final coordinates and manufacturing dimensions remain blocked on actual target-instrument measurements and magnetic design calculations.

### 7. Manufacturing and release automation

**Purpose:** Produce a consistent, reviewable output bundle only after design checks are satisfied.

Generate:
- BOM with manufacturer part numbers and lifecycle/availability notes where known;
- Gerbers and drill files;
- pick-and-place/centroid data;
- schematic PDFs and assembly drawings;
- 3D board and assembly renders;
- firmware binaries and build metadata;
- a revision manifest linking every output to a Git commit and tool versions.

Release gates:
- no unresolved electrical invariants;
- KiCad ERC findings reviewed;
- routed-board DRC findings resolved or explicitly waived;
- footprints and orderable packages reviewed;
- schematic/PCB parity confirmed;
- mechanical dimensions and magnetic calculations reviewed;
- manufacturing outputs regenerated from the release commit.

Do not produce or label a fabrication release while the PCB is unrouted or the guitar-specific sensor/magnetic assembly remains undefined.

## CI evidence and reporting

Every hardware PR should aim to produce a compact evidence bundle:
- ERC/DRC summaries and raw reports;
- schematic previews and PCB/3D renders;
- netlist and architecture-invariant results;
- simulation plots and numerical summaries;
- firmware build/test results when firmware exists;
- synthetic pitch-tracking benchmark results when the signal-processing code exists.

A green workflow means only that the checks configured for that workflow passed. It does not imply that the hardware has been physically validated.

## Immediate execution order

1. Confirm the KiCad report artifact is actually downloadable; inspect the ERC/DRC findings.
2. Add CAD/netlist architecture invariants and a design-summary report.
3. Add ngspice simulation infrastructure and the first VCM/input-channel testbenches.
4. Add the Teensy build and host-side ADS131M08 model/tests.
5. Establish the synthetic signal corpus and pitch benchmark harness.
6. Add parametric mechanical CAD after defining a parameter schema, without choosing final guitar dimensions.
7. Add manufacturing exports only after the electrical and mechanical release gates can be enforced.

## Related design references

- [System architecture](../README.md)
- [Rev A hardware design](../hardware/README.md)
- [KiCad project and validation status](../hardware/kicad/README.md)
- [VCM and input-network design note](../hardware/design-notes/002-vcm-and-input-network.md)


## Execution notes

- **KiCad container baseline:** the first official KiCad 9 container run completed successfully. Its artifact list was empty through the available query, so report publication is being made an explicit CI assertion rather than assumed from a successful upload step.
- **CAD invariants increment:** [PR #6](https://github.com/mintymelinda/midi-pickup/pull/6) exports controller and sensor-strip XML netlists, validates J1 and ADS131M08 channel maps, the complete seven-channel passive paths, VCM/LDO topology, no-connect markers, repeated component counts, and the DRV5055 SOT-23 pinout. Four mutation tests pass. KiCad 9.0.9, the project checker, and artifact upload all pass on workflow run 13; the six-file artifact was downloaded and inspected.


- **Initial CAD findings:** both schematics have zero ERC errors; the warnings are missing project symbol-library configuration and off-grid endpoints. The controller DRC baseline includes five real placement errors around C8/U1, 109 non-blocking library/text warnings, 126 expected unrouted connections, and 199 root-sheet net-name parity warnings. The next board fix is tracked separately so the CI/checker increment remains focused.


- **Controller PCB parity/placement correction:** [PR #7](https://github.com/mintymelinda/midi-pickup/pull/7) aligns the PCB's 42 named nets with KiCad's root-sheet paths and moves C8 clear of U1 and the Teensy header courtyard. Workflow run 16 passes KiCad CLI, all project invariants, and artifact upload. The latest DRC report has zero violations at error severity; 109 warnings remain (55 silk-text-height and 54 library-footprint mismatch), 126 expected unrouted connections, and 40 intentional no-connect parity notices. This is still not a routed/fabrication-ready board.


- **First-pass simulation implementation:** the follow-on ngspice work adds a Dockerized AC sweep of the AC-coupled Hall input and a transient VCM-divider/reservoir startup model. The first VCM model uses an ideal unity buffer and is deliberately limited to passive startup/settling; it does not establish OPA320 stability, noise, or output-drive performance. See [the ngspice simulation README](../simulations/ngspice/README.md). CI will check the simulated -3 dB corners and VCM settling, and retain raw data, logs, JSON, and SVG plots.


- **ngspice first-pass CI:** [PR #8](https://github.com/mintymelinda/midi-pickup/pull/8) adds a Dockerized ngspice 39.0 job alongside KiCad in the hardware validation workflow. Workflow run 22 passes both jobs and uploads both artifacts. The input-channel simulation measured 0.6337 Hz high-pass and 8.067 kHz low-pass corners; the ideal-buffer VCM model settled to 1% in 233.5 ms. These results validate the passive first-order calculations only; OPA320 dynamics/noise/stability and sensor/ADC non-ideal models remain future work.
