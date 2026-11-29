# First-pass analog simulations

These testbenches run in the versioned Debian Bookworm/ngspice container built by CI. They are intended to make the Rev A passive-network calculations reproducible before physical parts are available.

## Simulations included

### AC-coupled Hall input

The single-channel small-signal model includes:

- 1.0 µF series AC-coupling capacitor;
- 1 MΩ bias resistor to the 1.65 V VCM node;
- 1 kΩ series resistor in each differential ADC leg;
- 10 nF differential capacitor;
- 330 kΩ differential ADC input impedance, corresponding to the ADS131M08 high-resolution clock mode at PGA gain 1, 2, or 4.

The source is ideal and has 1 V AC amplitude. This original first-pass deck does not include DRV5055 output impedance/noise, ADC clock-dependent input loading, ADC digital filtering, or parasitics. The dedicated ADS131M08 model below now covers the clock-dependent average input impedance.

The expected first-order response is approximately 0.64 Hz high-pass and 8 kHz low-pass. CI measures both -3 dB crossings from the simulated sweep rather than merely repeating the hand calculation.

### VCM startup

The VCM testbench includes the 10 kΩ / 10 kΩ divider, 10 µF + 100 nF divider filtering, the 15 Ω output isolation resistor, and the 10 µF reservoir capacitor.

The buffer is an **ideal unity-gain voltage-controlled source**, not an OPA320 macromodel. This testbench can check passive startup and reservoir settling only. It cannot establish OPA320 stability, phase margin, noise, offset, output current, or transient recovery. Those checks require a compatible vendor model or a measured circuit.

## Running

From the repository root:

~~~sh
docker build -t midi-pickup-ngspice -f simulations/ngspice/Dockerfile .
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD:/workspace" -w /workspace \
  midi-pickup-ngspice sh ./simulations/ngspice/run.sh
~~~

CI runs the same commands and uploads raw data, ngspice logs and version, a JSON summary, and SVG plots as the `ngspice-results` artifact.

## Evidence policy

All outputs are labelled **simulation**. They are not bench measurements and do not validate magnetic geometry, sensor noise, OPA320 stability, ADS131M08 dynamic input behavior, or final system performance.


## First CI result

The first automated run (workflow run 22) used ngspice 39.0 and passed all five numerical checks:

| Result | Simulated value |
|---|---:|
| Hall input high-pass corner | 0.6337 Hz |
| Hall input low-pass corner | 8.067 kHz |
| VCM divider final voltage | 1.64992 V |
| VCM output final voltage | 1.64967 V |
| VCM output settling to 1% | 233.5 ms |

The `ngspice-results` artifact was uploaded and downloaded successfully. It contains the raw AC/transient data, both ngspice logs, ngspice version, numerical JSON summary, and two SVG plots. These values are simulation outputs for the stated idealized models, not measured circuit performance.


## ADS131M08 input-loading model

The dedicated [ADS131M08 runner](ads131m08/run_ads131m08.py) extends the original fixed-330-kΩ input deck with the clock-dependent input impedance specified in TI datasheet SBAS950B, Equation 4:

\`ZIN = 330 kΩ × 4.096 MHz / fMOD\`, where \`fMOD = fCLKIN / 2\`.

For PGA gains 1, 2, and 4, the runner evaluates all three clock/power modes:

| Mode | CLKIN | Modulator clock | Data rate | Differential input impedance |
|---|---:|---:|---:|---:|
| High resolution | 8.192 MHz | 4.096 MHz | up to 32 kSPS | 330 kΩ |
| Low power | 4.096 MHz | 2.048 MHz | up to 16 kSPS | 660 kΩ |
| Very low power | 2.048 MHz | 1.024 MHz | up to 8 kSPS | 1.32 MΩ |

The reported equivalent capacitance is calculated from \`Ceq = 1 / (ZIN × fMOD)\`. It is only the algebraic switched-capacitor equivalent of the average input impedance; it is **not** a claim about the physical internal sampling capacitor.

The network retains the Rev A 1 µF AC-coupling capacitor, 1 MΩ VCM bias, 1 kΩ series resistors in both differential legs, and 10 nF differential capacitor. The 1 kΩ / 10 nF antialias network is consistent with TI's recommended Figure 9-1 circuit. The runner measures the -3 dB high-pass and low-pass corners for each clock mode and writes raw AC data, ngspice logs, and a JSON summary under \`artifacts/ngspice/ads131m08/\`.

**Important model boundary:** TI's datasheet explains that the PGA input impedance dominates the input loading and gives Equation 4 for gains up to 4. It also describes the need for sufficient instantaneous charge at the ADC input sampling circuit, but does not publish a pin-level sampling capacitance or switch timing suitable for an edge-resolved switched-capacitor macromodel. This simulation therefore models the documented *average* switched-capacitor loading. It does not invent a sampling capacitor, simulate individual charge-kickback pulses, or model the internal modulator/PGA/digital filter. Gains 8 and above use the ADC's input precharge buffer and are outside this first model.

The Hall source remains ideal. DRV5055 output impedance/noise, ADC conversion noise, digital-filter response, and PCB parasitics are not included. These are simulation results, not measured input behavior.


### First ADS131M08 simulation result

The first successful ADS131M08 input-loading run (hardware workflow run 43, ngspice job) passed all 12 numerical checks across the three clock modes:

| Mode | Differential input impedance | Simulated high-pass corner | Simulated low-pass corner |
|---|---:|---:|---:|
| High resolution | 330 kΩ | 0.6337 Hz | 8.067 kHz |
| Low power | 660 kΩ | 0.3965 Hz | 8.043 kHz |
| Very low power | 1.32 MΩ | 0.2774 Hz | 8.031 kHz |

The mode-dependent high-pass shift is expected: as the ADC's effective input impedance increases at slower modulator clocks, the coupling-capacitor return resistance increases. The low-pass corner remains close to 8 kHz because the 2 kΩ differential series resistance and 10 nF capacitor dominate it.

The run's ADS131M08 summary records a 0.7398 pF algebraic switched-capacitor equivalent in all three modes. This is not a measured or asserted internal sampling capacitor. The ngspice-results artifact contains the generated decks, raw AC sweeps, logs, and JSON results. This confirms only the documented average input-loading model and passive network response; it does not validate instantaneous charge kickback or actual ADC conversion performance.
