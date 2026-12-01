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


## ADS131M08 digital-filter response and latency

The [digital-filter runner](ads131m08/run_ads131m08_filter.py) evaluates the ADS131M08 sinc³ decimation filter using TI datasheet SBAS950B Rev. B, Equations 5–7 and Tables 8-2/8-3. The magnitude model is:

`|H(f)| = |sin(Nπf/fMOD) / (N sin(πf/fMOD))|³`

where `N` is OSR and `fMOD = fCLKIN / 2`. For OSR 128–1024, the filter is a three-stage moving-average FIR. Its exact linear-phase group delay is:

`tGD = 3(N − 1) / (2 fMOD)`

The runner covers the maximum-rate OSR-128 setting in all three power modes, plus slower OSR 256/512/1024 settings in high-resolution mode. It reports the digital response, an approximate cascade with the analog input network, the first -3 dB frequency, group delay, and TI's startup-settling clock counts. Results are written to `artifacts/ads131m08-digital-filter/summary.json` and `frequency-response.csv`, then included in the combined ngspice report.

### Calculated timing comparison

| Configuration | Data rate | OSR | Sinc³ group delay | TI startup settling |
|---|---:|---:|---:|---:|
| High resolution | 32 kSPS | 128 | 46.51 µs | 104.49 µs |
| High resolution | 16 kSPS | 256 | 93.38 µs | 135.74 µs |
| High resolution | 8 kSPS | 512 | 187.13 µs | 198.24 µs |
| High resolution | 4 kSPS | 1024 | 374.63 µs | 323.24 µs |
| Low power | 16 kSPS | 128 | 93.02 µs | 208.98 µs |
| Very low power | 8 kSPS | 128 | 186.04 µs | 417.97 µs |

These are calculations from the datasheet FIR and startup-cycle table, not measured device timings. At the current 32 kSPS target, one output period is 31.25 µs and the sinc³ group delay is about 1.49 output periods. The TI startup settling interval is separate: after reset or resynchronization, the first two outputs use the fast-settling sinc¹ path, and the ADC does not suppress unsettled data. Firmware must discard data until the first DRDY event after the applicable Table 8-3 settling interval.

### Analog + digital passband interaction

For the high-resolution 32 kSPS configuration, the calculated sinc³ response and the PR #12 analog -3 dB corners are combined as a first-order high-pass/low-pass approximation. Representative combined attenuation is:

| Frequency | Digital sinc³ | Approx. analog + digital |
|---:|---:|---:|
| 61.7 Hz (low B fundamental) | -0.0002 dB | -0.0009 dB |
| 329.6 Hz (high E fundamental) | -0.0045 dB | -0.0118 dB |
| 1 kHz | -0.0419 dB | -0.1081 dB |
| 3 kHz | -0.3778 dB | -0.9404 dB |
| 5 kHz | -1.0549 dB | -2.4668 dB |
| 8 kHz | -2.7361 dB | -5.7104 dB |

This suggests negligible attenuation at the open-string fundamentals in the simplified model, with progressively greater attenuation of upper harmonics. It is not yet a pitch-tracking pass/fail result: the desired harmonic bandwidth and estimator performance must be established with the synthetic seven-string signal corpus.

**Important boundaries:** the analog cascade is approximated from the PR #12 simulated -3 dB corners, not an exact extracted network transfer function. The digital model assumes the steady-state sinc³ path and zero programmed phase delay. It does not include modulator quantization/noise, PGA behavior, global-chop operation, SPI frame timing, DRDY service jitter, buffering, pitch-window latency, or firmware execution. OSR above 1024 adds a sinc¹ stage and is not included in this first filter model.


## Channel-8 calibration / witness path

The [channel-8 runner](channel8/run_channel8.py) is included in the standard ngspice CI run. It generates and executes:

- Calibration-path AC response through the two 10 kΩ / 10 nF PWM reconstruction poles, a behavioral complementary driver, the selected source path, and the symmetric 1 kΩ / 1 kΩ / 10 nF ADC input network.
- Witness-path AC response with a passive source-resistance model, cable capacitance, connector-side ESD capacitance, and the ADS131M08's documented 330 kΩ average differential input impedance.
- A deterministic 27-case corner sweep over ±5% ADC series resistance, ±5% differential capacitance, and 100 Ω / 1 kΩ / 10 kΩ witness source resistance. The sweep uses the 2.2 nF cable-capacitance stress case.
- A source-switch transient with a 10 kΩ witness source, 2.2 nF cable capacitance, 10 Ω behavioral switch on-resistance, and an explicitly modeled 20 µs non-overlap interval. The 20 µs interval is a simulation stimulus, not the TMUX1136 guaranteed break-before-make time.

Raw decks, logs, transient/AC data, summary.json, and corner-summary.csv are written beneath artifacts/ngspice/channel8/ and are retained with the existing ngspice artifact.

### Model boundaries and interpretation

The runner uses behavioral switches and an ideal complementary source; it does not use TI OPA2320 or TMUX1136 vendor macromodels. The 0.66 pF ESD capacitance is represented as a small-signal shunt capacitance only. The model does not simulate IEC ESD clamp behavior, switch charge injection/leakage, detailed switch parasitics, amplifier slew/offset/noise, ADS131M08 internal sampling kickback, or its sinc³ state.

The sweep is a deterministic engineering corner matrix, not a statistical Monte Carlo yield estimate. The witness source resistance and cable capacitance are explicit stress assumptions, not measured module/cable properties. The transient result is an analog-network settling estimate only. It must not be translated directly into a firmware frame-discard count: firmware timing must also account for the actual ADS131M08 filter configuration, DRDY phase, and the source-switch generation boundary. Keep the discard interval unset until the analog and ADC timing contract has been independently checked and then measured on hardware.


## Channel-8 parasitic and source-switch settling envelope

The parasitic runner at channel8/run_parasitic_study.py extends the first-pass channel-8 model with 54 deterministic transient scenarios:

- Witness source resistance: 100 Ω, 1 kΩ, and 10 kΩ per lead.
- Cable capacitance: 100 pF, 1 nF, and 2.2 nF per lead.
- TMUX1136 on-resistance: 3.7 Ω typical at 25°C and 9.8 Ω maximum over −40°C to +125°C at a 3.3 V supply.
- Charge injection: no-injection baseline, the datasheet −6 pC typical common-polarity case, and an opposite-polarity ±6 pC differential sensitivity case.
- ESD341: 0.66 pF typical input capacitance and 100 nA maximum leakage, represented as opposite-polarity current-source stress on the two witness leads.
- TMUX1136 off leakage (0.5 nA max) represented by a 2 GΩ equivalent resistance at 1 V, and on leakage (2 nA max) represented by a conservative constant 2 nA sink per mux node, plus typical 6 pF off-capacitance and 20 pF on-capacitance lumped parasitics.

The runner retains the 20 µs external control non-overlap used by the original transient. This is a controller stimulus, **not** the TMUX1136 internal break-before-make interval. It writes every deck, raw transient, log, parasitic-summary.json, and parasitic-corners.csv under artifacts/ngspice/channel8/.

### Model limits

- TMUX1136 values are taken from TI datasheet SCDS402B Rev. B. The −6 pC charge-injection value is typical at the datasheet's stated 25°C test condition, not a guaranteed maximum; the differential polarity case is a sensitivity test only.
- ESD341 leakage is applied as a conservative constant-current stress, not a voltage-dependent TVS model or an IEC 61000-4-2 clamp simulation.
- The switch capacitances are a lumped approximation, not an extracted internal equivalent circuit. The OPA2320 remains an ideal complementary behavioral source with a small series-output proxy and the schematic's 10 kΩ current-limiting resistors; no vendor macromodel, noise, offset, or output-current qualification is claimed.
- Source resistance and cable capacitance are scenario values, not measured witness-coil/cable properties. The hot-corner leakage and on-resistance maxima are combined as a deterministic stress envelope, not a statistical yield corner.
- The measured quantity is analog-network settling after the modeled source transition. It is **not** an ADS131M08 frame-discard count: digital-filter state, DRDY phase, SPI scheduling, and firmware behavior remain outside this deck. Do not set a firmware discard interval from this simulation alone.

The simulation intentionally reports the full envelope without inventing a pass/fail settling limit. Physical witness-coil impedance, cable capacitance, switch transient behavior, and ADC recovery still require measurement.


## Nine-sensor ambient reference and three-source AIN7

The dedicated [ambient/AIN7 runner](channel8/run_ambient_study.py) extends the earlier calibration/witness studies without replacing them. It models the Rev A topology from Design Note 016:

- Two independent outer Hall output sources, each with its own source-impedance sensitivity value and 10 kΩ, 0.1% averaging resistor (R100/R101). The nominal ideal-source Thevenin resistance is 5 kΩ.
- Resistor mismatch corners and independent source-impedance combinations. The DRV5055 datasheet does not specify one fixed Thevenin output resistance; the 0 Ω, 100 Ω, 1 kΩ, and 10 kΩ values are sensitivity scenarios, not device specifications.
- U4 calibration/witness selection and U6 active-low ambient selection, including calibration, witness and ambient modes and transitions in both directions.
- The captured AIN7 network: 1 kΩ R200/R201 series legs, 1 MΩ R202/R203 VCM bias, 10 nF C200 differential capacitor, and the ADS131M08's documented 330 kΩ average differential input impedance at gain 1 / 8.192 MHz CLKIN.
- Hall/ADC supply corners of 3.0 V, 3.3 V and 3.6 V, the DRV5055 linear output-voltage endpoints, and TMUX1136 typical / maximum on-resistance cases.

The runner writes generated ngspice decks, logs and raw data plus four CSV tables, a JSON summary, and SVG plots under `artifacts/ngspice/channel8/ambient/`. The standard `run.sh` executes its unit tests and runner; the existing hardware workflow uploads the complete `artifacts/ngspice/` tree.

### Datasheet facts and interpretation

- TI DRV5055 datasheet SBAS640C Rev. C specifies a 3.0 V to 3.63 V supply range and a linear output range of 0.2 V to VCC − 0.2 V. It specifies output drive capability, but does not give a single output Thevenin resistance suitable for this circuit model. Source impedances in the runner are therefore labeled assumptions.
- TI ADS131M08 datasheet SBAS950B Rev. B gives a gain-1 internal-reference differential full-scale range of ±1.2 V and, for gain 1/2/4, an absolute input range from AGND − 1.3 V to AVDD. At the nominal 3.3 V rail and VCM = 1.65 V, the full DRV5055 linear output span is wider than the AIN7 differential full-scale range. This is an electrical envelope, not proof that the installed outer sensors experience those endpoint fields.
- TI TMUX1136 typical 3.7 Ω and maximum 9.8 Ω on-resistance values are used as the switch-resistance corners. The model does not claim to reproduce internal break-before-make timing.

### Model boundaries

All switch behavior is represented by ideal complementary voltage-controlled switches. The VCM buffer and OPA2320 calibration outputs are ideal sources with the captured series resistors. The ADS131M08 is represented by its documented average differential input resistance; individual sampling kickback and sinc³ filter state are not modeled. Hall output impedance, noise, magnetic exposure, sensor matching, temperature drift, and PCB parasitics remain unmeasured. No resistor TCR is assumed. Analog settling is reported separately from ADC digital-filter recovery and must not be translated directly into a firmware frame-discard count.

All outputs are simulation evidence only. Physical measurements are still required before freezing the ambient path or using it for compensation.


### First ambient/AIN7 simulation result (ngspice CI)

The dedicated runner completed with all numerical checks passing in the repository hardware workflow. Evidence is labeled **simulation**, not bench validation.

| Result | Simulated outcome |
|---|---:|
| Ambient Thevenin resistance | 5.000 kΩ nominal for ideal Hall outputs |
| Thevenin sensitivity envelope | 5.000–10.000 kΩ across the stated independent source-impedance cases |
| Average network agreement | Maximum 0.5 µV difference from analytic calculation across 24 corners |
| Ambient-path high-frequency −3 dB corner | 1.393–2.336 kHz across source-impedance and U6 Ron corners |
| Gain at 100 Hz | −0.24 to −0.43 dB, including source loading |
| U4/U6 analog transition settling | 0.181–0.902 ms across 12 modeled transitions |

The ambient-path AC result is materially different from the older calibration/witness path: the nominal 5 kΩ averaging source plus the captured AIN7 filter yields a roughly 2.33 kHz corner with ideal Hall sources. A 10 kΩ source-impedance assumption per Hall sensor lowers it to about 1.39 kHz. These are sensitivity results, not a measured DRV5055 output impedance. The 100 Hz gain includes static loading, not only frequency-dependent attenuation.

The headroom sweep produced a design warning:

| Shared Hall/ADC rail | DRV5055 linear output envelope | Approximate source-output window within AIN7 ±1.2 V |
|---:|---:|---:|
| 3.0 V | 0.2–2.8 V | 0.267–2.733 V |
| 3.3 V | 0.2–3.1 V | 0.417–2.883 V |
| 3.6 V | 0.2–3.4 V | 0.567–3.033 V |

The windows are calculated from the simulated linear network's transfer ratio around VCM = rail/2. At the 3.3 V endpoints, the modeled differential input is approximately ±1.411 V, exceeding the ADC's ±1.2 V full scale by about 0.211 V. The modeled AIN pins remain inside the ADS131M08 datasheet input-voltage range; it is the differential full-scale range that is exceeded. This does **not** prove the outer sensors reach those endpoint voltages in the actual magnetic geometry. Their DC operating point and field excursion must be measured.

The 0.181–0.902 ms settling result is for the modeled analog network with 1 kΩ source impedance per Hall sensor and the TMUX1136 typical/maximum Ron cases. It excludes ADS131M08 sinc³ filter recovery, DRDY frame timing, software sequencing, and real switch charge injection. It must not be used directly as a firmware discard-frame count.

**Disposition:** the simulation harness and arithmetic checks pass, but this is not an electrical design sign-off. Before ambient compensation is accepted, physical validation must measure the outer Hall sensors' DC output and field excursion, confirm AIN7 differential headroom, and measure the actual ambient-path transfer/settling. No PCB change is authorized by this simulation result.


## ADS9324 single-chip 16-channel comparison (research model)

The [ADS9324 runner](ads9324/run_ads9324.py) adds an input-network ngspice
sweep and a datasheet-bounded noise/filter calculation alongside the existing
ADS131M08 model. It evaluates the ADS9324 at 1 MSPS with a 32-sample block
average, yielding a calculated 31.25 kSPS output cadence. The block-average
boxcar group delay is 15.5 µs.

### What the first-order comparison says

TI specifies 82 dB typical SNR for the ADS9324 differential ±2.5 V range in
low-bandwidth mode at a near-full-scale 1 kHz input and maximum throughput.
Converted to an equivalent input noise, this is approximately 140.4 µV RMS.
An *ideal uncorrelated-white-noise* 32-sample average would reduce that to
approximately 24.8 µV RMS. The ADS131M08 datasheet specifies 21.31 µV RMS at
gain 1, OSR 128 and 32 kSPS. Under that ideal averaging assumption, the
ADS9324's estimated converter noise is about 1.3 dB higher than the ADS131M08
reference for the same 1.2 V-peak comparison signal.

This is promising, not a pass result. TI does not publish a guaranteed
ADS9324 OSR=32 noise figure in the datasheet. Real ADC noise is not guaranteed
to average as independent white noise, and the ADS9324 input range is ±2.5 V
rather than the ADS131M08's ±1.2 V gain-1 range. The ±5 V and ±6.25 V settings estimate 27.9 µV and 34.9 µV RMS respectively after averaging, so ±2.5 V is the best of these three ranges. Even its ideal estimate is about 1.3 dB noisier than the ADS131M08 reference, although still close enough to merit signal-corpus evaluation. The comparison uses a common 1.2 V-peak signal assumption and keeps range utilization explicit.

### Filter and input network

The ADS9324's specified 1 MΩ input resistance is modeled as one 1 MΩ load on
each differential input pin, rather than reusing the ADS131M08's 330 kΩ
differential load. The external Rev A 1 µF coupling / 1 MΩ bias / 1 kΩ-per-leg
/ 10 nF differential network is retained only as a comparison assumption.
The ADS9324 low-bandwidth analog LPF is represented by its 25.5 kHz corner,
and the OSR=32 block average is modeled as a 32-point boxcar. The resulting
filter response is compared at the seven-string fundamental/harmonic
frequencies in the JSON report.

### Evidence boundary

TI's product page lists an ADS9324 IBIS model, but that is a digital I/O model,
not an analog PGA/SAR/noise macromodel. The ngspice deck therefore simulates
only the external passive network and documented input loading. Datasheet
SNR, analog LPF, and block-average behavior are handled by explicit
calculations. The OSR=32 noise reduction is an ideal white-noise bound, not a
datasheet guarantee or measured result. The model does not establish
quantization-noise decorrelation, INL/SFDR at the actual sensor amplitude,
channel crosstalk, temperature performance, or physical conversion behavior.

**Preliminary disposition:** the ADS9324 is worth continuing to evaluate. The
calculated OSR=32 noise bound is competitive with, and potentially cleaner
than, the ADS131M08 32 kSPS gain-1 noise figure. The next decisive evidence is
a validated device-noise model or evaluation-board measurement using the
actual signal amplitude and required bandwidth, followed by the existing
synthetic pitch/temporal corpus with converter-specific transfer functions.
No schematic or PCB change is authorized by this simulation.
