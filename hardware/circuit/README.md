# Circuit authoring and electrical baseline

The active electrical design is authored through the pinned [KiCad MCP Server v2.10.0](https://github.com/mixelpixx/KiCAD-MCP-Server/tree/v2.10.0). The project generator is [`scripts/mcp/author-circuit.mjs`](../../scripts/mcp/author-circuit.mjs); it calls the MCP tools to create the KiCad project, library symbols, components, wires, net labels, and sheet layout. Do not hand-edit schematic S-expression geometry.

The CI workflow installs KiCad 10 and the MCP server, runs the upstream MCP test suite, starts the server over stdio, creates a smoke project, generates the circuit, then runs a dedicated MCP layout pass. The pass preserves the established A3 portrait component origins and electrical wire topology, keeps the Hall AFE shunt capacitors, local bypass capacitors, and power/ADC bulk and reference capacitors at 0° symbol rotation, where the Device:C pins are vertical; it must not rotate these branches to 90°. It then re-runs MCP field autoplace, label orientation, declutter and structural validation. Component positions are read back and checked for stability; ERC verifies that the visual improvements did not alter electrical connectivity. CI checks the full netlist, exported sheets and schematic legibility. CI commits the complete MCP-authored editable project checkpoint to the pull-request branch even when a later ERC, netlist, or legibility gate fails. The checkpoint marker and authoring note are preserved, so the next run opens the checked-in source and applies incremental MCP edits instead of deleting and regenerating it. A full rebuild requires the explicit `MCP_REBUILD_CIRCUIT=1` environment variable. CI also uploads SVG/PDF, netlist, ERC, legibility and smoke-test evidence as review artifacts.

## Opening the editable project

Open `hardware/circuit/kicad/midi-pickup-circuit.kicad_pro` in KiCad 10. Keep the complete `kicad/` directory together: the project file, root schematic, four hierarchical subsheets, project symbol library, and `sym-lib-table` are one project package. Do not open an individual child sheet as a standalone project.

The CI artifact is a review convenience; the source of truth is the checked-in `hardware/circuit/kicad/` directory.

## Remote MCP authoring service

A containerized, authenticated Streamable HTTP deployment of the same pinned
KiCad MCP Server used by the circuit workflow is provided in
[`hardware/circuit/mcp/`](mcp/README.md). It installs KiCad 10 and bridges the
upstream server's stdio transport to HTTP for a remote MCP client. The Compose
service mounts only the editable KiCad project and generated artifacts, and
publishes its port on host loopback for an authenticated HTTPS reverse proxy.

Follow the deployment README before exposing the endpoint. This is a headless
authoring service, not a remote KiCad desktop session.

## Project structure

The generated project is `hardware/circuit/kicad/midi-pickup-circuit` with a root sheet and four functional sheets:

| Sheet | Purpose |
|---|---|
| Power and USB-C | 5 V USB-C sink, CC pull-downs, input PTC, sensor/ADC ferrite branches, 1.8 V LDO, USB data ESD, rail bulk capacitance |
| Nine Hall Sensors and AFE | Nine DRV5055A3 sensors, one repeated two-pole AFE cell per sensor, and AIN10 sensor-rail monitor |
| ADS9324 ADC | RSK 64-pin ADS9324 symbol, ten used differential observations, supply/reference decoupling, reset and serial interface |
| Teensy 4.0 Controller | Functional interface only, with USB data, 3.3 V I/O rail, SPI0, CONVST, DRDY and RESET |

The Teensy symbol is intentionally a functional interface, not a package-complete MCU symbol. It does not claim board-header pin geometry or footprints.

## Signal chain

Nine DRV5055A3 sensors run from the 5 V sensor rail. AIN1–AIN7 are the seven string observations and AIN8–AIN9 are the two outer reference observations. Each channel has 100 nF local VCC bypassing, then the retained model-candidate two-pole filter (680 Ω / 3.3 nF followed by 680 Ω / 3.3 nF) and a 1.47 kΩ AINM return. The assumed 100 Ω sensor output resistance in the research SPICE model is not an external component in the schematic.

**Variant rationale:** the earlier A2 candidate is rejected for the declared ±36 mT design-field envelope: the existing datasheet-derived temperature/rail/sensitivity corner matrix found A2 output clipping and ADS9324 differential/common-mode overrange at some corners. A3 (25 mV/mT typical, ±85 mT minimum linear range at 5 V and 25 °C) stayed within those modeled DC limits. This makes A3 the current circuit candidate, not a production lock; the real static magnet bias and dynamic string-field envelope still need measurement. A4 remains a lower-sensitivity comparison option.


AIN10 monitors the 5 V sensor rail with the research 10 kΩ / 10 kΩ divider and 4.99 kΩ AINM return. The open-wire pull-down comparisons remain scenarios only; no external pull-down value has been selected.

The Hall filter and AINM network values are retained from the existing research but remain modeled candidates, not bench-validated production values. The current DRV5055 Rev C datasheet lists the A3 variant at 25 mV/mT typical and ±85 mT minimum linear range at 5 V and 25 °C, with 3 mA typical / 5 mA maximum supply current in the electrical-characteristics table, 20 kHz typical bandwidth, and 10 µs typical propagation delay. Nine sensors account for up to 45 mA using the table maximum; Teensy and ADC power are additional loads. The same datasheet's typical current-versus-temperature plot appears higher (about 6.1 mA near room temperature), so the sensor-rail current budget remains open pending TI clarification. Carry both current interpretations in the supply margin; do not treat 45 mA as a closed worst-case system budget.

## ADS9324 and controller interface

The ADC symbol uses the TI ADS9324 RSK 64-pin mapping. AIN1–AIN10 are connected to the nine Hall observations and AIN10 rail monitor. AIN11–AIN16 are marked no-connect. The ADC is powered from separate AVDD_5V, AVDD_1V8 and IOVDD rails; IOVDD is sourced from the Teensy 4.0 3.3 V rail. Each of the seven ADS9324 supply pins has its own 100 nF local bypass capacitor (three AVDD_5V pins, two AVDD_1V8 pins, and two IOVDD pins), plus one 1 µF bulk capacitor on each rail. REFCAPA and REFCAPB each have 1 µF to REFM, and REFIO has 4.7 µF to REFM. REFM and the exposed pad connect to ground. REFSEL is tied high for the internal reference.

The data path uses TI two-lane `D7:D6` output. After at least 30 ms of supply/reference settling, select the common register bank (`0x02 = 0x0001`) and write `GEN_CFG3` (`0x0A = 0x0020`) for 16-bit, two-lane output. TI's 16-bit conversions occupy 24-bit serial packets with eight trailing zero bits when oversampling is disabled. At 96 kSPS, 16 channels therefore require 36.864 Mbit/s aggregate payload or 18.432 MHz SCLK across two lanes. D0–D5 and SDOUT are left unconnected.

The Teensy functional pin map is CS 10, MOSI/SDI 11, LPSPI SCLK 13, D7 2, D6 3, SCLK sense 5, CONVST 6, DRDY 7, and RESET 8. Teensy 4.0 pins 2/3/5 map to FLEXIO1_D04/D05/D08; pin 5 is a loopback of the SCLK net driven on pin 13 so FlexIO can use that edge as its external shift clock. D7:D6 are a parallel two-lane read bus, not SPI MISO. At 30 MHz LPSPI, the 192-clock two-lane frame takes 6.4 µs out of the 10.417 µs 96 kSPS period; this is only a data-only timing calculation and leaves about 4.02 µs for CS/DRDY and service overhead. FlexIO pinmux, DMA capture and the target readout schedule still need verification.

**Firmware compatibility blocker:** the retained firmware is an ADS131M08 eight-channel implementation (seven strings plus one auxiliary input). It is not compatible with the ADS9324’s 16-channel device, register map, or serial frame contract. Do not treat the current firmware as capable of operating this circuit. ADS9324 firmware is a separate required integration task.

## Power and USB

The USB-C receptacle is configured as a 5 V sink with 5.1 kΩ Rd resistors on CC1 and CC2. USB 2.0 D+/D− have a TPD2EUSB30A low-capacitance ESD clamp candidate. The 5 V input path has a 500 mA hold-current PTC candidate, separate ferrite-bead branches for the Hall sensors and ADC, and 10 µF bulk capacitors after those branches. A TPS7A20 fixed 1.8 V LDO candidate supplies AVDD_1V8, with 1 µF input and output capacitors.

The power sheet deliberately leaves these decisions open: exact PTC and ferrite part numbers/current ratings, VBUS TVS/surge protection, connector/footprint selection, total worst-case USB current budget, and the Teensy VUSB/VIN power-isolation implementation. Do not connect a second USB power source while the Teensy's VUSB/VIN link is intact. The 500 mA PTC and LDO/bead values are candidates pending the full power budget and component review.

## Evidence and release boundary

- Hall AFE values are research-backed circuit candidates; no bench measurements or production tolerance analysis are claimed.
- The shared sensor-rail impedance evidence template remains explicitly unmeasured. Do not mark synthetic or SPICE results as measured/extracted rail evidence.
- The TPD2EUSB30A, TPS7A20, PTC and ferrite bead are candidates; final orderable part numbers and footprints require review.
- The schematic has no PCB layout, package-specific Teensy pin mapping, placement/routing, fabrication files, or production-ready BOM.
- A CI pass means the MCP authoring process completed and KiCad command-line checks passed. It does not establish physical hardware validation, USB compliance, signal integrity, analog performance, or firmware compatibility.

## CI dependency caching

The workflow restores KiCad 10 Debian package archives, the MCP server's Python 3.12 virtual environment, and its Node dependencies. Cache restore and cache save are separate steps: each populated cache is saved immediately after its install step, before upstream tests or schematic validation can fail and skip a post-job save hook. Exact cache hits skip `apt` package downloads, Python `pip install`, and `npm ci`; the restored Python packages are import/version checked and restored Node tools are checked before use. The Python cache key includes all three upstream requirements files plus the pinned MCP server and KiCad baseline; the Node key includes the pinned MCP tag and `package-lock.json`. A summary table records Python/Node cache-hit results on every run. The MCP server test suite, smoke test, circuit generation, ERC, netlist and legibility checks still run on every workflow execution.

CI initializes the KiCad 10 stock `sym-lib-table` and `fp-lib-table` from the installed package templates before starting the MCP worker. This avoids headless-runner warnings caused by missing user-level library tables without overwriting an existing configuration.
