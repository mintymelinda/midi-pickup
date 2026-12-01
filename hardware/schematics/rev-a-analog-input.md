> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../../docs/synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Rev A analog input — circuit capture draft

**Status:** Electrical topology draft for review. Not a released KiCad schematic. Component values shown as starting estimates are explicitly marked provisional.

## Seven-channel mapping

| Guitar string | Hall reference | ADC channel | ADC positive pin | ADC negative pin |
|---|---|---:|---|---|
| High E | U_H1 | 0 | AIN0P (pin 29) | AIN0N (pin 30) |
| B | U_H2 | 1 | AIN1P (pin 32) | AIN1N (pin 31) |
| G | U_H3 | 2 | AIN2P (pin 1) | AIN2N (pin 2) |
| D | U_H4 | 3 | AIN3P (pin 4) | AIN3N (pin 3) |
| A | U_H5 | 4 | AIN4P (pin 5) | AIN4N (pin 6) |
| Low E | U_H6 | 5 | AIN5P (pin 8) | AIN5N (pin 7) |
| Low B | U_H7 | 6 | AIN6P (pin 9) | AIN6N (pin 10) |
| Spare | — | 7 | AIN7P (pin 12) | AIN7N (pin 11) |

Pin numbers above are the ADS131M08 32-pin TQFP package pins from TI's datasheet. The selected package remains TQFP for the first revision.

## Repeated analog channel

```mermaid
flowchart LR
    H["DRV5055A2<br/>U_Hx"] -->|OUTx| C["C_COUPLE_x<br/>1.0 µF provisional"]
    C --> P["AINxP<br/>ADS131M08"]
    B["R_BIAS_x<br/>1.0 MΩ provisional"] --> P
    V["VCM_1V65<br/>quiet buffered midpoint"] --> B
    V --> N["AINxN<br/>ADS131M08"]
    P <-->|optional matched input filter| F["R/C footprints<br/>values TBD"]
    N <-->|optional matched input filter| F
```

Repeat the independent signal path for channels 0–6. `VCM_1V65` is a common-mode bias only. It does not carry a summed sensor signal.

### First-pass net intent

For each string channel x:

- `HALL_x_OUT`: DRV5055A2 output.
- `ADC_x_P`: coupling capacitor output and positive ADC input.
- `ADC_x_N`: negative ADC input.
- `VCM_1V65`: buffered midpoint from the analog 3.3 V rail.
- `HALL_3V3`: quiet sensor supply.
- `AGND`: analog return.

Connections:
1. DRV5055A2 OUT → C_COUPLE_x → ADC_x_P.
2. ADC_x_P → R_BIAS_x → VCM_1V65.
3. ADC_x_N → VCM_1V65.
4. DRV5055A2 VCC → HALL_3V3; local bypass capacitor from VCC to AGND at each sensor.
5. DRV5055A2 GND → AGND.
6. Optional series resistors and differential capacitor footprints are reserved at the ADC inputs; values are not selected.

Initial calculation values only:
- C_COUPLE_x = 1.0 µF.
- R_BIAS_x = 1.0 MΩ.
- ADC PGA = 1.
- VCM nominal = 1.65 V from the same 3.3 V rail that powers the Hall sensors.

The estimated high-pass corner is about 0.64 Hz using the ADS131M08 nominal 330 kΩ differential input impedance in parallel with 1 MΩ. The associated time constant is about 0.248 s (approximately 1.24 s for five time constants after power-up). See [topology decision 001](../design-notes/001-adc-input-topology.md) for the derivation and caveats.

## ADS131M08 TQFP support connections

| Pin | Signal | First-pass net / treatment |
|---:|---|---|
| 13, 28 | AGND | AGND plane |
| 14 | REFIN | Internal-reference configuration; follow datasheet pin guidance |
| 15 | AVDD | Quiet 3.3 V analog rail; local 1 µF decoupling |
| 16 | SYNC/RESET | Teensy GPIO control; defined reset state |
| 17 | CS | Teensy SPI chip select |
| 18 | DRDY | Teensy interrupt-capable input |
| 19 | SCLK | Teensy SPI clock |
| 20 | DOUT | Teensy SPI MISO |
| 21 | DIN | Teensy SPI MOSI |
| 22 | XTAL2 | Clock option to be selected; do not leave ambiguous in final schematic |
| 23 | XTAL1/CLKIN | 8.192 MHz high-resolution clock candidate; source to be selected |
| 24 | CAP | 220 nF to DGND per TI pin-function table |
| 25 | DGND | Ground plane / controlled return |
| 26 | DVDD | 3.3 V digital rail; local 1 µF decoupling |
| 27 | NC | Leave open or connect to AGND per TI guidance |

The pin-function table specifies 1 µF from AVDD to AGND, 1 µF from DVDD to DGND, and 220 nF from CAP to DGND. Confirm all pin-level details against the current datasheet and chosen reference/clock mode during KiCad capture.

## Still open before schematic release

- Exact VCM buffer and divider implementation, including noise, output range, stability, and startup behavior.
- Whether one shared VCM buffer can drive all 14 ADC input bias nodes with adequate noise and settling margin.
- Coupling capacitor technology/value and bias resistor value after full input impedance and leakage review.
- Input protection and series resistor values.
- Matched anti-alias filter values and the digital filter response/group delay.
- ADS131M08 clock source, clock routing, SPI frame length/CRC configuration, and exact Teensy pins.
- Power regulator and complete USB-current/thermal budget.
- Sensor/magnet field and vibration amplitude, which determine ADC headroom and PGA gain.

## Schematic capture rules

- Keep seven analog channels electrically separate.
- Do not connect any Hall output directly to an ADC input without the selected coupling/bias network.
- Do not ground AINxN in this topology.
- Do not claim a final 1.65 V offset cancellation: the magnet's static field creates an additional sensor DC offset, which the coupling capacitor is intended to reject.
- Keep the sensor-row coordinates and board outline as parameters until the actual target guitar dimensions are known.
