# Stage 3 — DRV5055 Rev C supply-current discrepancy and nine-sensor rail budget

**Status: Completed on `main` in merged PR #123 (`ad13cafa9126815c59cf17dc7200a4254933e0a4`).** Exact-head run #359 passed all 50 workflow steps; the current-budget artifact from run #352 passed ZIP integrity (SHA-256 `f448d6570409407ee52fa8ddabde7dd6e2ccb262c0b9ff6197ca22f841a514aa`) and its JSON report passed 10/10 checks. Post-merge main run #361 is in progress. This increment preserves two incompatible pieces of Rev C supply-current evidence as separate scenarios. It does not average them, decide which is authoritative, select a current limit, or size a regulator.

## Datasheet evidence

The current reference is Texas Instruments DRV5055 Rev C, document SBAS640C, revised June 2026.

### Table 5-5: electrical-characteristics table

For `ICC Operating supply current`, Table 5-5 states:

| Supply | Test condition | Typical per sensor | Maximum per sensor |
|---:|---|---:|---:|
| 5.0 V | B = 0 mT | 3 mA | 5 mA |
| 3.3 V | B = 0 mT | 2 mA | 4 mA |

These are the datasheet's tabulated typical and maximum values. The table condition is explicitly B = 0 mT. The active project rail candidate is 5.0 V; 3.3 V is retained as a datasheet comparison, not a proposed rail change.

### Figure 5-13: typical-characteristics graph

Figure 5-13 is titled “Operating Supply Current vs Temperature” and plots separate 3.3 V and 5 V curves. Visual readings rounded to 0.1 mA give the following approximate points:

| Supply curve | Temperature | Approximate per-sensor current |
|---:|---:|---:|
| 5 V | −40°C | 5.8 mA |
| 5 V | 20°C | 6.1 mA |
| 5 V | 120°C | 6.5 mA |
| 3.3 V | −40°C | 5.3 mA |
| 3.3 V | 20°C | 5.6 mA |
| 3.3 V | 120°C | 6.0 mA |

These are visual plot readings, not a tabulated min/typ/max specification, not guaranteed limits, and not precise digitized source data. The report retains the rounded values and marks every graph row approximate. It does not extrapolate the curve beyond the displayed 120°C sample point to the 125°C recommended ambient limit.

The 5 V curve is above the Table 5-5 maximum (5 mA) at all three sampled temperatures. The 3.3 V curve is also above its Table 5-5 maximum (4 mA) at all three sampled temperatures. That is a genuine documentation conflict, not a reason to promote the graph into a maximum specification.

### Revision history

The Rev C revision history explicitly says that the operating supply-current and power-on-time parameters changed from Rev B. It does not explain the mismatch between Table 5-5 and Figure 5-13 or state that the graph is superseded. The revision-history entry therefore preserves the question; it does not resolve it.

A targeted public search for a TI clarification of this Rev C table/figure mismatch on 2026-12-03 did not surface a directly relevant answer. This does not establish that TI has not clarified the issue through another channel.

## Nine-sensor arithmetic

The project has nine Hall observations. The report multiplies each source scenario by nine without applying diversity, duty-cycle, or coincidence discounts.

### Table 5-5 scenario

| Supply | Per-sensor typical / maximum | Nine-sensor typical / maximum | Array power typical / maximum |
|---:|---:|---:|---:|
| 5.0 V | 3 / 5 mA | 27 / 45 mA | 135 / 225 mW |
| 3.3 V | 2 / 4 mA | 18 / 36 mA | 59.4 / 118.8 mW |

### Figure 5-13 visual scenario

| Supply | Temperature | Approx. per-sensor current | Approx. nine-sensor current | Approx. array power |
|---:|---:|---:|---:|---:|
| 5 V | −40°C | 5.8 mA | 52.2 mA | 261.0 mW |
| 5 V | 20°C | 6.1 mA | 54.9 mA | 274.5 mW |
| 5 V | 120°C | 6.5 mA | 58.5 mA | 292.5 mW |
| 3.3 V | −40°C | 5.3 mA | 47.7 mA | 157.4 mW |
| 3.3 V | 20°C | 5.6 mA | 50.4 mA | 166.3 mW |
| 3.3 V | 120°C | 6.0 mA | 54.0 mA | 178.2 mW |

The 5 V graph readings exceed the Table 5-5 maximum by approximately 7.2 / 9.9 / 13.5 mA across nine sensors at −40 / 20 / 120°C. The 3.3 V graph readings exceed the table maximum by approximately 11.7 / 14.4 / 18.0 mA. Those comparisons are shown to make the disagreement visible; they are not substituted into the table or called a new limit.

## Separate external pull-up sensitivity

For context only, the report calculates one zero-field external-resistor case: a hypothetical 20 kΩ OUT-to-VCC pull-up, 5 V supply and typical VQ = 2.5 V. That is 0.125 mA per sensor or 1.125 mA across nine sensors (5.625 mW). It is kept outside the DRV5055 `ICC` table/graph scenarios because it is an external resistor load, not internal sensor supply current. The pull-up remains unselected following the separate wire-fault study.

## Engineering disposition

- Preserve Table 5-5 and Figure 5-13 as separate evidence classes and scenario budgets.
- Do not average, blend, or use one scenario to silently overwrite the other.
- Do not choose a regulator current rating, reserve factor, thermal budget, or current limit from this study.
- Keep the 5 V rail and the nine-sensor load as the active project candidate; the 3.3 V rows are comparison only.
- Keep regulator efficiency, startup transients, local bypass currents, connector/cable losses, transient rail dynamics, and sensor-lot distribution outside this static per-device arithmetic.

This increment can validate that the stated source values and nine-device arithmetic are faithfully represented. It cannot resolve which Rev C current statement is authoritative. Regulator selection and final rail closure remain blocked on reliable current evidence or a direct TI clarification.

## Reproduction

On Ubuntu 24.04 with the repository's pinned Python environment:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_drv5055_supply_current_study.py' --verbose
python signal_processing/drv5055_supply_current_study.py --output-dir artifacts/stage3-drv5055-supply-current
```

The JSON report keeps the table scenarios, approximate graph scenarios, graph-minus-table comparisons, optional pull-up sensitivity, assumptions, limitations and decisions not made in separate fields.

## Source

- Texas Instruments, [DRV5055 Rev C datasheet SBAS640C, revised June 2026](https://www.ti.com/lit/ds/symlink/drv5055.pdf): Table 5-5 (page 5), Figure 5-13 (page 9), Revision History (page 20).
