# TI OPA320 VCM buffer model

This testbench fetches the official Texas Instruments OPAx320 PSpice model, Rev. G (SBOM437G), at run time. The archive declares the subcircuit `OPAx320-Q1` (pins `IN+ IN- VCC VEE OUT`). However, TI lists this exact Rev. G `OPAx320 PSpice Model` on the non-Q1 [OPA320 product page](https://www.ti.com/product/OPA320), and separately lists a distinct `OPAx320-Q1 PSpice Model` on the Q1 product page. The subcircuit's internal name is therefore ambiguous, but the non-Q1 OPA320 product page is direct TI catalog evidence that SBOM437G is intended for the catalog OPA320 family, including OPA320. The Q1 page also lists SBOM437G and separately lists the Q1-specific SBOMBW3 archive. No separate TI engineer reply explaining the internal subcircuit name was located; retain that naming caveat rather than treating the generic Rev. G archive as Q1-only. The archive SHA-256 is pinned in the runner. The vendor archive is not committed or redistributed. The downloaded archive SHA-256 and exact subcircuit declaration are recorded in the generated JSON evidence.

## Test topology

The test uses the Rev A VCM topology: 10 kΩ / 10 kΩ divider, 10 µF + 100 nF divider filtering, OPA320 unity follower, 15 Ω output isolation resistor, 10 µF reservoir, and 100 kΩ output load. It runs:

- A series voltage-injection return-ratio AC sweep from 1 Hz to 100 MHz, extracting unity-loop-gain frequency and estimated phase margin.
- A power-up transient and a 1 mA / 10 ms load pulse, measuring output droop and recovery.

The model is included using ngspice's PSpice compatibility mode. The model's declared five-terminal order is captured and asserted to be `IN+ IN- VCC VEE OUT`; the testbench maps these to non-inverting input, inverting input, positive supply, negative supply, and output. CI must confirm successful model parsing and both analyses before treating the result as valid.

## Scope and limitations

These are vendor-macromodel simulations, not measurements. They do not include PCB parasitics, ADS131M08 switched-capacitor behavior, DRV5055 loading/noise, or a validated noise analysis. The 1 mA pulse is a stress test rather than an estimate of steady-state VCM load. A passing 45-degree phase-margin threshold is a project screening criterion, not a TI specification.

The upstream model is available from [TI's OPA320 product page](https://www.ti.com/product/OPA320), under Tools & Software → OPAx320 PSpice Model (Rev. G), archive SBOM437G.ZIP.


## First successful CI qualification run

The final testbench run (ngspice 39, workflow run 35) passed all nine checks:

| Measurement | Simulated result |
|---|---:|
| Unity-loop-gain frequency | 2.924 MHz |
| Estimated phase margin | 87.18° |
| VCM startup settling to 1% | 233.38 ms |
| Final VCM reservoir voltage | 1.64978 V |
| 2 mA load-pulse droop | 29.97 mV |
| Recovery to within 1% after pulse | 45 µs |

The downloaded `opa320-vcm-results` artifact contains the model hash/identity, loop-gain and transient data, ngspice logs, JSON summary, and SVG plots. The model is the TI-linked `OPAx320-Q1` family proxy described above, not a confirmed exact non-Q1 model. All figures are model simulations, not bench measurements.


## Model applicability investigation

TI's current [OPA320 product page](https://www.ti.com/product/OPA320) lists **OPAx320 PSpice Model (Rev. G), SBOM437G.ZIP** under the non-Q1 catalog device. TI's [OPA320-Q1 product page](https://www.ti.com/product/OPA320-Q1) also lists that same Rev. G family model, while additionally listing a separate **OPAx320-Q1 PSpice Model** (SBOMBW3). This is stronger evidence for the Rev. G model's intended catalog applicability than the internal subcircuit name alone.

The downloaded SBOM437 archive is hash-pinned and its declared subcircuit is OPAx320-Q1. TI's [non-Q1 OPA320 page](https://www.ti.com/product/OPA320) lists SBOM437G as the OPAx320 PSpice Model Rev. G. TI's [OPA320-Q1 page](https://www.ti.com/product/OPA320-Q1) lists the same generic Rev. G archive and, separately, the Q1-specific SBOMBW3 archive. This establishes catalog applicability of SBOM437G to non-Q1 OPA320; the internal .SUBCKT name remains a documented naming ambiguity. No separate TI engineer response explaining that internal name was located. The runner records both product-page URLs and keeps the Q1-specific archive out of the testbench.

## Supply and temperature corners

The extended runner sweeps the analog rail at 3.267 V, 3.300 V, and 3.333 V (±1% around nominal 3.3 V) and model temperature at -40°C, 25°C, 85°C, and 125°C. Each of the 12 combinations runs both return-ratio AC and startup/load-step transient analyses. Per-corner raw data and ngspice logs are retained under artifacts/ngspice/opa320/corners/; the JSON summary records each corner's phase margin, unity-loop-gain frequency, startup settling, load droop, and recovery.

**Temperature caveat:** TI model guidance says temperature effects are generally not explicitly modeled in PSpice/TINA-TI macromodels. The 12 `.temp` runs are therefore diagnostic simulator-temperature runs only; they are not valid OPA320 silicon temperature qualification and must not be interpreted as showing temperature robustness. The rail sweep remains meaningful for supply sensitivity at the model's nominal device parameters. The ±1% rail sweep is a project assumption for the 3.3 V analog rail, not a claim about the TPS7A2033's full guaranteed output tolerance over all conditions. All corner results remain simulations, not physical measurements.
