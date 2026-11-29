# TI OPA320 VCM buffer model

This testbench fetches the official Texas Instruments OPAx320 PSpice model, Rev. G (SBOM437G), at run time. The archive actually declares the subcircuit `OPAx320-Q1` (pins `IN+ IN- VCC VEE OUT`), so this is explicitly treated as a TI Q1-family model proxy for the project's non-Q1 OPA320AIDBVR—not silently represented as an exact non-Q1 model. The archive SHA-256 is pinned in the runner. The vendor archive is not committed or redistributed. The downloaded archive SHA-256 and exact subcircuit declaration are recorded in the generated JSON evidence.

## Test topology

The test uses the Rev A VCM topology: 10 kΩ / 10 kΩ divider, 10 µF + 100 nF divider filtering, OPA320 unity follower, 15 Ω output isolation resistor, 10 µF reservoir, and 100 kΩ output load. It runs:

- A series voltage-injection return-ratio AC sweep from 1 Hz to 100 MHz, extracting unity-loop-gain frequency and estimated phase margin.
- A power-up transient and a 1 mA / 10 ms load pulse, measuring output droop and recovery.

The model is included using ngspice's PSpice compatibility mode. The model's declared five-terminal order is captured and asserted to be `IN+ IN- VCC VEE OUT`; the testbench maps these to non-inverting input, inverting input, positive supply, negative supply, and output. CI must confirm successful model parsing and both analyses before treating the result as valid.

## Scope and limitations

These are vendor-macromodel simulations, not measurements. They do not include PCB parasitics, ADS131M08 switched-capacitor behavior, DRV5055 loading/noise, or a validated noise analysis. The 1 mA pulse is a stress test rather than an estimate of steady-state VCM load. A passing 45-degree phase-margin threshold is a project screening criterion, not a TI specification.

The upstream model is available from [TI's OPA320 product page](https://www.ti.com/product/OPA320), under Tools & Software → OPAx320 PSpice Model (Rev. G), archive SBOM437G.ZIP.
