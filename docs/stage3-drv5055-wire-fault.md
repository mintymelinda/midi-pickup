# Stage 3 — DRV5055 sensor-side wire-fault pull-up and headroom study

**Status: Completed on `main` in merged PR #122.** Exact-head PR run #331 and post-merge main run #333 passed; the completed-main contract and handoff update also passed main run #338 (47/47 steps). The main-run artifact passed ZIP integrity; the 161,280-case report passed all 132 checks and all 118 ngspice node comparisons were within 2 nV (maximum discrepancy 9.2371×10⁻¹⁴ V). This increment evaluates TI's DRV5055 wire-break application guidance against the current nine-channel Hall AFE and ADS9324 input load. The pull-up value and sensor suffix remain unselected.

**Datasheet authority:** TI DRV5055 SBAS640C Rev C, revised June 2026, §5.3, §5.6, §7.1.2 and §7.1.4, Figure 7-1 and Table 7-1 ([official data sheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf)). The application section explicitly states that application material is not part of the component specification and is not warranted by TI.

## Documented wire-break approach

TI recommends a pull-up between DRV5055 OUT and VCC in the range **20 kΩ to 100 kΩ**. The output should remain within its normal linear output range during normal operation, and the current through OUT—including current delivered into an external ADC—must remain inside the device's output-current specification. TI describes an output within **150 mV of either VCC or GND** as a fault indication.

Table 7-1 lists four rail-fault states:

| Fault | DRV5055 OUT indication |
|---|---|
| VCC disconnects | Close to GND |
| GND disconnects | Close to VCC |
| VCC shorts to OUT | Close to VCC |
| GND shorts to OUT | Close to GND |

The pull-up is shown on the sensor PCB between VCC and OUT, before the cable. Therefore an OUT conductor opening between sensor and controller isolates that pull-up from the receiver. The controller-side AIN input is then expected to settle low through the controller's 680 Ω + 680 Ω series filter and 1 MΩ ADS9324 input. That receiver-side low result is a consequence of this project's external load, not a fifth state stated in TI Table 7-1.

TI specifies ±1 mA continuous OUT current in the recommended operating conditions. The study checks calculated sensor-output current and the pull-up short-to-ground current against that bound. It does not infer a higher transient current limit.

## Modelled topology and axes

The external DC path is represented as:

- A bounded DRV5055 output source with an explicit **assumed 100 Ω output resistance**; TI does not publish this output resistance as a guaranteed value.
- The selected candidate pull-up at the sensor-side OUT node, between OUT and the same VCC rail.
- The existing controller-side 680 Ω + 680 Ω filter path.
- A 1 MΩ ADS9324 input resistance with its typical 10 pF capacitance; the capacitance is DC-open and is not a sampled-input model.

The model crosses independent sensor and magnet temperatures over −40/25/85/125°C; the 4.5/4.95/5.0/5.05/5.5 V sensor supply points; DRV5055A2 and A3 sensitivity min/max; STC min/typ/max; 25°C VQ min/max plus separate ±1%×VCC temperature-drift corners; NdFeB and ferrite typical temperature coefficients; and ±36 mT and ±42 mT field points. Candidate pull-ups are 20/33/47/68/100 kΩ. They are comparisons only.

The model's 36 mT design-envelope candidate and 42 mT stress point are not measured magnetic fields. The 42 mT figure is the DRV5055A2 5 V, 25°C typical linear-range endpoint, not a full-temperature guarantee. Magnet coefficients are typical material behaviours. The 100 Ω Hall output resistance remains an assumption.

## Initial engineering findings (not selections)

The external load changes the apparent pull-up result materially. The study keeps two voltage locations distinct: TI's 150 mV application threshold is stated for the **sensor-side OUT pin**, while the controller can observe only **receiver-side ADS9324 AINP** after the 1.36 kΩ series path and 1 MΩ ADC input load. It therefore reports both margins and bases the project's high-impedance detectability check on AINP, not on the inaccessible sensor-side node. The **20 kΩ candidate is the only evaluated TI-range value** that keeps both sensor OUT and receiver AINP within 150 mV of VCC for every 4.5–5.5 V supply point. A 33 kΩ value is marginal at the low rail and fails the receiver-side criterion at the upper rail in this particular model. Applying TI's OUT threshold to receiver AINP is a system-level comparison, not a separate TI guarantee; the 20 kΩ result remains a topology-specific calculated candidate, not a component selection.

A 20 kΩ pull-up's short-to-ground current at 5.5 V is 275 µA. The full normal-corner sweep also calculates the maximum sensor output current, connected output voltage, ADC input shift relative to the no-pull-up baseline and rail-threshold margin. The firmware threshold/debounce policy is not selected.

The headroom sweep exposes a separate, important design issue: the DRV5055A2 first-order model clips in some combined temperature/supply/sensitivity corners at the 36 mT envelope. The A3 model has no clipping in the declared 36 mT matrix. A2's clip count is intentionally reported with a complete parameter witness rather than hidden or treated as a successful electrical design. The sensor suffix and usable field envelope remain open. This study does not promote A3 or any pull-up to a selected part.

## What ngspice proves

[`drv5055_wire_fault_pullup.cir`](../hardware/spice/drv5055_wire_fault_pullup.cir) instantiates 24 connected normal-signal cases (four representative A2/A3 stress sources across no pull-up and five candidate values), 30 high-impedance cases (five supply points across six pull-up states), and five receiver-side fault pin cases.

[`drv5055_wire_fault_study.py`](../signal_processing/drv5055_wire_fault_study.py) compares both the sensor OUT node and ADC AINP for each case with the analytical resistor network, for **118 scalar operating-point checks**. The deck sets ngspice `numdgt=15` and the analytical comparison uses a strict 2 nV absolute tolerance.

The SPICE deck is external passive circuitry only. Sensor output voltage, high-impedance states and hard rail faults are prescribed sources/scenarios. It does not contain a DRV5055 macromodel, model internal transistor current limiting, diagnose a physical cable or simulate hot-plug, cable inductance, ESD, reverse-supply or transient fault current. The ADS9324 is represented as a 1 MΩ / 10 pF external load; its internal clamp, PGA, conversion codes and open-wire logic are not modelled. Those behaviours must remain anchored to the data sheets, not inferred from a resistor-only SPICE deck.

The report separates the four TI Table 7-1 sensor-output classifications from the derived receiver-side ADC classifications. A receiver-side OUT-wire-open is an inferred low state because the sensor-side pull-up is isolated by the broken conductor and the ADC input is biased to ground through the external 1 MΩ load. The high-impedance sensor-output case is classified at both OUT and AINP; the pull-up coverage summary is based on AINP because that is what firmware receives.

The report status means the declared equations, current/headroom assertions and external SPICE comparison are internally consistent. It does **not** mean the A2 sensor passes the 36 mT thermal envelope, a pull-up is selected, or Stage 3 exit criteria are met.

## Stage 3/firmware fault semantics

Every observation keeps its original sensor/string identity. A rail-proximity or wire-fault diagnostic invalidates only the affected observation; it must not update that channel's oscillator state. Remaining channels continue to be processed independently. No threshold debounce duration, recovery hysteresis, fault latching or sensor-startup delay is selected here.

TI defines tON as the interval from VCC crossing 3 V until OUT is within 5% of VQ, but does not publish a min/typ/max tON value in the electrical-characteristics table. Therefore this increment does not invent a fixed sensor startup wait. A valid-sample gate still needs an independently supported rail-valid and output-stable policy.

## Reproducing the study

On Ubuntu 24.04 with the workflow's pinned ngspice 42:

```sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover --start-directory signal_processing --pattern 'test_drv5055_wire_fault_study.py' --verbose
python signal_processing/drv5055_wire_fault_study.py --output-dir artifacts/stage3-drv5055-wire-fault
```

The JSON report records the independent matrix dimensions, per-variant headroom witnesses, fault classifications, current maxima, every pull-up candidate, all 118 ngspice comparison results, model limitations and decisions not made.

## Sources

- Texas Instruments, [DRV5055 data sheet SBAS640C Rev C, January 2018–revised June 2026](https://www.ti.com/lit/ds/symlink/drv5055.pdf): §5.3 (±1 mA output continuous current), §5.6 (A2/A3 sensitivity/linear ranges and VQ), §7.1.2 (typical magnet coefficients), §7.1.4 (wire-break application guidance), Figure 7-1 and Table 7-1.
- The datasheet states its Section 7 application material is not part of the component specification and is not warranted by TI. Values such as the 20–100 kΩ pull-up, 150 mV rail proximity, and example fault classifications are treated accordingly.
