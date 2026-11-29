# First-pass analog simulations

These testbenches run in the versioned Debian Bookworm/ngspice container built by CI. They are intended to make the Rev A passive-network calculations reproducible before physical parts are available.

## Simulations included

### AC-coupled Hall input

The single-channel small-signal model includes:

- 1.0 µF series AC-coupling capacitor;
- 1 MΩ bias resistor to the 1.65 V VCM node;
- 1 kΩ series resistor in each differential ADC leg;
- 10 nF differential capacitor;
- 330 kΩ differential ADC input impedance.

The source is ideal and has 1 V AC amplitude. The model does not include DRV5055 output impedance/noise, ADC switched-capacitor input behavior, ADC digital filtering, or parasitics. The 330 kΩ value represents the nominal ADS131M08 input-impedance assumption used in the Rev A design note; verify it against the selected clock/PGA configuration.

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
