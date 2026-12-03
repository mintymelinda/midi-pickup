# Stage 3 — Hall supply, AIN10 monitor and passive-RC temperature sensitivity

**Status: Complete on main.** PR #120 merged as `1443c3d5dea50b5da43d38865dcc1a83aa413832`. Exact feature-head run [#259](https://github.com/mintymelinda/midi-pickup/actions/runs/47036464141) and post-merge main run [#262](https://github.com/mintymelinda/midi-pickup/actions/runs/47036791301) both passed. The main-run report artifact is ZIP-integrity clean (SHA-256 `002433a4c2bca7e966fa9aa84e35630ee9023f80deed4bf6a08c3826ca717c02`); the report status is `passed` and every top-level and nested acceptance check is true. No rail or dielectric selection is promoted to the candidate by this study.  
**Authority:** Stage 1 electrical contract and Stage 2 Hall model; TI DRV5055 SBAS640C Rev C (June 2026); TI ADS9324 SBASB22 (December 2025); representative Yageo and Murata component data sheets linked below.

## Scope and non-decisions

The Stage 1 candidate uses nine DRV5055-family 5 V observations, a separate 10 kΩ/10 kΩ V5_SENSOR monitor on AIN10, one ADS9324 with an internal 4.096 V reference, and two 680 Ω / 3.3 nF passive RC sections per Hall observation. The sensor regulator is not selected, nor are the resistor/capacitor manufacturer, package or capacitor dielectric.

TI describes the DRV5055 as ratiometric: quiescent output and sensitivity scale with VCC. It notes that supply tolerance can be eliminated when the external ADC uses the same VCC as its reference. This architecture instead uses the ADS9324 internal 4.096 V reference, so it does not get that direct same-rail cancellation. The AIN10 monitor and downstream digital normalization are therefore modeled explicitly. See [TI DRV5055 Rev C, §3 and §6.3.4](https://www.ti.com/lit/ds/symlink/drv5055.pdf).

This increment deliberately does **not** select X7R or C0G, pick a regulator, or turn representative component data into a project BOM. It does not change the Stage 1 schematic candidate values.

## Hall sensor supply and AIN10 monitor

### Rail budget allocation

Stage 1 calls for V5_SENSOR = 5.0 V ±1%, with the upstream regulator unselected. To make a bounded synthetic study without inventing a regulator specification, this increment allocates:
- ±0.5% initial set-point error at 25°C.
- A signed ±49 ppm/°C rail temperature-coefficient allowance about 25°C.

At the maximum +125°C excursion (100°C from reference), the product of these two independent worst-direction terms remains within the ±1% rail target. The split is an **engineering budget allocation**, not a regulator guarantee or inferred component TCR. The report also checks TI DRV5055 recommended 4.5–5.5 V operating limits.

### Loaded divider, not an ideal half-scale value

AIN10 uses the Stage 1 10 kΩ / 10 kΩ divider and the ADS9324's 1 MΩ typical input resistance. The 1 MΩ input loads the lower resistor, so the 25°C nominal divider ratio is approximately **0.4975124**, not exactly 0.5. The rail report uses this loaded ratio as the nominal 25°C calibration reference.

The two divider-resistor temperatures are independent. Each is stressed with a signed ±100 ppm/°C benchmark coefficient; the ADC input-resistance temperature is independent again and crosses the prior TI 10 ppm/°C typical and 30 ppm/°C maximum drift magnitudes, both signs. AIN10 is quantized using the nominal 16-bit ±5 V converter range. ADC core offset/gain and internal-reference drift remain separate in the merged [Stage 3 ADC calibration study](stage3-ads9324-calibration-temperature.md).

The monitor's worst-case relative rail-estimation error is reported with its full parameter/temperature witness. The merged main report records **1.004178%** as a sensitivity result, not a pre-approved accuracy specification: the Stage 1 contract defines the rail tolerance and monitor channel, but does not define a maximum permissible reconstructed-rail error. The first exact-head CI attempt exposed an accidental test-only `<1%` assertion; that threshold was not part of the documented design contract and was removed rather than silently changing the model or inventing a new acceptance target. The passing report retains the result and its complete worst-case witness.

The rail/monitor cross-sweep contains **524,288 cases**: four independent temperatures each for Hall sensor, magnet, sensor rail, divider top, divider bottom and ADC input; both rail set-point corners; both rail-TCR signs; both divider-resistor TCR signs independently; both ADS9324 R_IN drift magnitudes/signs; and both typical magnet material coefficients.

### Ratiometric Hall normalization and sensor-specific residuals

The independent rail sweep applies a 25°C calibration of 2.5 V zero-field output and 50 mV/mT sensitivity, then uses the live AIN10-derived rail estimate in the existing Stage 2 ratiometric-compensation equation. The model keeps the Hall sensor temperature, magnet temperature, sensor rail, divider temperatures and ADC input temperature as independent axes.

A separate sensor-only sweep reuses the Stage 2 first-order terms:
- DRV5055A sensitivity temperature compensation: 0.04 / 0.12 / 0.20 %/°C min/typ/max.
- NdFeB and ferrite magnet residual-induction coefficients: −0.12 / −0.20 %/°C typical, respectively.
- Quiescent temperature drift: ±1% × VCC across −40°C to +125°C, carried as independent corners rather than a linear temperature slope.
- SRE ±2.5% is kept as a 25°C datasheet condition. QRE ±0.2% is retained as a separate ratiometry corner; neither is silently promoted to a full-range temperature coefficient.

The sensor/magnet/qV sweep has **288 cases**, with an additional four 25°C SRE/QRE signed corner combinations. A perfect rail estimate is used in this sensor-only study so those sensor terms are not confused with AIN10 measurement error.

## Passive resistor and capacitor thermal behaviour

### Representative component benchmarks only

| Element | Representative published benchmark | Model |
|---|---|---|
| 680 Ω resistor | Yageo RC0805FR-07680RL: 1%, ±100 ppm/°C, −55…+155°C | Signed ±100 ppm/°C TCR per R1, R2 and return resistor |
| 3.3 nF X7R capacitor | Murata GRM188R71H332KA01_: ±10%, 50 V, ±15% capacitance change over −55…+125°C | Signed ±15% full-range envelope, **not** a linear TCR |
| 3.3 nF C0G capacitor | Murata GRM1885C1H332JA01_: ±5%, 50 V, 0±30 ppm/°C over −55…+125°C | Signed ±30 ppm/°C coefficient about 25°C |

The parts are references for realistic thermal bounds, not selected BOM items. The earlier RC study used ±1% resistors and ±5% capacitors. The X7R example's initial tolerance is ±10%, whereas the C0G example is ±5%; the generic ±5% capacitor corner must not be silently treated as representative of X7R.

X7R has a full-range capacitance-change specification, not a linear temperature coefficient. Its temperature model uses the ±15% envelope at non-reference temperatures and exactly the calibrated nominal at 25°C. C0G uses its signed ±30 ppm/°C coefficient. The model does not infer X7R capacitance at a particular temperature between the stated endpoints.

### Independent RC and ADC temperatures

The passive thermal matrix independently sweeps the temperatures of R1, R2, the 1.47 kΩ negative-input return, C1, C2 and the ADS9324 input. It crosses:
- Four temperatures per component/ADC axis: −40, 25, 85 and +125°C.
- Independent signed resistor TCR corners for R1, R2 and the return resistor.
- Independent signed capacitor thermal corners for C1 and C2, for both X7R and C0G candidate behaviours.
- Both ADS9324 input-resistance drift magnitudes (10 / 30 ppm/°C) and both signs.

This produces **524,288 cases per dielectric model** and **1,048,576 total**. It reports maximum gain and phase sensitivity at 100 Hz, 1 kHz, 5 kHz, 10 kHz, 20 kHz and 40 kHz, the temperature-dependent Thevenin return mismatch, and component-value ranges.

The transfer uses the existing passive ladder equations and retains the shared TI digitized typical ADC magnitude and separate scalar 6.2 µs delay. That scalar is common to each comparison; no frequency-resolved ADC phase or group-delay curve is invented. The Thevenin mismatch is passive balance sensitivity only, **not** a CMRR result.

### Independent resistor Johnson noise

R1 and R2 temperatures are additionally crossed independently in a 64-case output-noise study. Each resistor uses its own temperature and temperature-adjusted resistance in the Johnson PSD, then its corresponding Stage 2 resistor-noise transfer and the existing ADC typical magnitude response. This remains a first-order thermal-noise calculation; excess noise, self-heating and ageing are not modeled.

## Acceptance and evidence boundaries

The report passes only when:
- All 524,288 rail/monitor cases are present; all six thermal axes include the full four-point grid.
- The rail stays inside the allocated 5 V ±1% target and the DRV5055 4.5–5.5 V recommended range in every modeled rail case.
- AIN10 never clips in the declared rail envelope.
- All monitor-error extrema and their parameter/temperature witnesses are finite and included in the report; no unsupported maximum monitor-accuracy requirement is imposed.
- All 288 sensor/magnet/qV cases and four 25°C SRE/QRE corners are present and finite.
- All 1,048,576 passive-RC cases are present; the two dielectric comparisons and all six temperature axes are independently represented.
- All response, return-balance, and independent R1/R2 Johnson-noise outputs are finite.

These checks prove internal consistency of the declared synthetic corners, not physical temperature performance. The regulator remains unselected; the 49 ppm/°C rail value is an allocation. The component TCRs and capacitor characteristics are representative part data, not a component selection. No component tolerance distribution, capacitor DC-bias coefficient, ADC input switched-capacitor transient, PCB thermal coupling, magnetic field map, sensor thermal lag, or bench result is claimed.

## Reproducing the report

~~~sh
python -m unittest discover -s signal_processing -p 'test_hall_rail_passive_temperature.py' -v
python signal_processing/hall_rail_passive_temperature_study.py --report artifacts/stage3-hall-rail-passive-temperature/hall-rail-passive-temperature-report.json
~~~

The JSON report stores the compact extrema, maximum-error witnesses, case counts, all acceptance checks and model limitations. It does not store every individual case row.

## Sources

- TI, [DRV5055 Ratiometric Linear Hall-Effect Sensor, SBAS640C Rev C](https://www.ti.com/lit/ds/symlink/drv5055.pdf), June 2026. §§3, 5.3, 5.5, 5.6, 6.3.4, 6.3.6 and 7.1.2.
- TI, [ADS9324 SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), December 2025. §5.5 for ADS9324 input resistance and thermal drift.
- Yageo, [RC0805FR-07680RL specification](https://www.yageogroup.com/component-documentation/download/specsheet/RC0805FR-07680RL), 680 Ω, 1%, ±100 ppm/°C, −55…+155°C.
- Murata, [GRM188R71H332KA01_ reference sheet](https://www.mouser.com/catalog/specsheets/grm188r71h332ka01.pdf), 3.3 nF X7R, ±10%, ±15% capacitance change over −55…+125°C.
- Murata, [GRM1885C1H332JA01_ reference sheet](https://search.murata.co.jp/Ceramy/image/img/A01X/G101/ENG/GRM1885C1H332JA01-01A.pdf), 3.3 nF C0G, ±5%, 0±30 ppm/°C, −55…+125°C.
