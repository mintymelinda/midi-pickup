> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# ADC input topology decision — Rev A

**Status:** Recommended first-pass topology for schematic capture; component values remain provisional pending the complete input/filter/noise budget.

## Decision summary

Do **not** connect a DRV5055A2 output directly to ADS131M08 AINxP with AINxN grounded.

The Rev A candidate is:

1. AC-couple each Hall output into its own ADS131M08 positive input.
2. Bias each positive input to a shared, low-noise buffered midpoint derived from the same 3.3 V analog rail as the Hall sensors.
3. Connect each negative ADC input to that same midpoint.
4. Keep seven independent coupling/bias/filter networks.
5. Start with ADC PGA gain 1. Choose higher gain only after the magnetic signal and noise budget are bounded.

This removes the Hall sensor's static output offset—including the DC shift caused by the permanent-magnet bias field—from the ADC differential range while retaining the string-vibration AC signal. It is a candidate for the first schematic, not yet a released circuit.

## Datasheet facts and headroom

### DRV5055A2

At a 3.3 V supply, the DRV5055A2 has a nominal zero-field output of VCC/2 (1.65 V) and nominal sensitivity of 30 mV/mT. Its specified linear magnetic range is ±44 mT. The permanent-magnet bias field moves the sensor's DC output away from 1.65 V; vibration adds a smaller AC component.

Reference: [TI DRV5055 datasheet](https://www.ti.com/lit/ds/symlink/drv5055.pdf).

### ADS131M08

For the internal 1.2 V reference, the differential full-scale range is:

| PGA gain | Differential full scale |
|---:|---:|
| 1 | ±1.2 V |
| 2 | ±600 mV |
| 4 | ±300 mV |
| 8 | ±150 mV |
| 16 | ±75 mV |
| 32 | ±37.5 mV |
| 64 | ±18.75 mV |
| 128 | ±9.375 mV |

At gains 1, 2, and 4, each analog input pin's recommended absolute operating range is AGND − 1.3 V to AVDD. With a 3.3 V analog rail, a 1.65 V common-mode bias is inside that pin-voltage range. That does **not** mean the differential input may sit at 1.65 V: at gain 1, ±1.2 V is the differential limit.

At gain 1, 2, or 4, the ADS131M08 differential input impedance is nominally 330 kΩ at the specified high-resolution clock condition. TI says to minimize the impedance driving the ADC inputs for best gain error, INL, and distortion.

References:
- [ADS131M08 datasheet](https://www.ti.com/lit/ds/symlink/ads131m08.pdf), §§6.3, 6.5, 8.3.3–8.3.4.
- TI product page: https://www.ti.com/product/ADS131M08

### Why the grounded-negative proposal fails

With AINxP at the Hall sensor's nominal 1.65 V zero-field output and AINxN at AGND:

\[
V_{DIFF}=1.65\text{ V}-0\text{ V}=+1.65\text{ V}
\]

That exceeds the gain-1 internal-reference differential limit of +1.2 V by 450 mV (37.5%). The pin voltage itself is not the problem; the differential full-scale range is.

Also, the permanent-magnet bias field adds a DC component to the Hall output. A simple 1.65 V subtraction reference would not necessarily cancel that field-dependent offset. AC coupling avoids spending ADC range on that static bias.

## Candidate per-channel circuit

Conceptual channel (repeat seven times):

- DRV5055A2 OUT → series coupling capacitor Cx → AINxP.
- AINxP → high-value bias resistor R_BIAS → VCM_1V65.
- AINxN → VCM_1V65.
- Optional matched series input resistor and differential capacitor footprints for the final anti-alias/input network.
- VCM_1V65 is a buffered midpoint derived from the analog 3.3 V rail.
- Keep all seven Hall outputs separate through conversion.

The shared midpoint is a bias/common-mode source, not a signal-summing node. Each channel remains an independent differential measurement.

### Initial RC estimate (not a selected BOM value)

Use 1.0 µF as a calculation starting point for Cx and 1.0 MΩ as a starting point for R_BIAS. With the ADC's nominal 330 kΩ differential input impedance, a first-order approximation is:

\[
R_{EQ}=330\text{ k}\Omega\parallel1.0\text{ M}\Omega\approx248\text{ k}\Omega
\]

\[
f_c\approx\frac{1}{2\pi R_{EQ}C_x}\approx0.64\text{ Hz}
\]

At the low-B open-string fundamental (approximately 61.7 Hz), this ideal first-order high-pass estimate gives approximately 0.0005 dB amplitude loss and 0.59° phase lead. The corresponding time constant is about 0.248 s; allow roughly 1.24 s for five time constants after power-up before treating the coupling network as fully settled. That startup delay may be shortened by choosing a smaller capacitor or a lower effective resistance, but the cutoff must remain well below the lowest string fundamental. The final capacitor type/value and real ADC input network still need review for leakage, dielectric absorption, voltage coefficient, tolerance, and settling behavior.

This calculation is not a substitute for the ADS131M08 input model or a complete analog transfer-function simulation. The ADC input impedance depends on clock/modulator conditions, and the input network must be reviewed against TI's recommended drive/filter circuit.

## Topology alternatives considered

| Option | Advantages | Risks / reason not selected as first candidate |
|---|---|---|
| Direct DC-coupled Hall output against AGND | Few parts | Fails differential full scale at the nominal 1.65 V output. |
| DC-coupled Hall output against 1.65 V midpoint | Preserves DC and AC; straightforward differential measurement | Permanent-magnet bias field consumes differential headroom; per-channel offsets may vary. Could still be viable if magnetic bias is proven small enough. |
| AC-coupled Hall output, both ADC inputs biased to VCM | Rejects sensor zero-field offset and static magnet bias; preserves audio-band vibration; simple repeated channels | Adds a high-pass corner, capacitor tolerance/leakage, and midpoint-buffer requirements. Selected as the first-pass candidate for analysis. |
| Per-channel active level shifting | Precise offset/gain control and low source impedance | More parts, power, noise, and layout complexity before signal budget justifies them. Keep as fallback. |

## Design checks before freezing this block

- Confirm DRV5055A2 output drive capability and recommended output loading.
- Confirm ADS131M08 common-mode behavior and input network recommendations at the selected gain, clock, and high-resolution mode.
- Recalculate ADC input impedance at the actual clock/modulator frequency.
- Select a midpoint buffer for noise, offset, input/output range, capacitive-load stability, and the seven-channel bias load.
- Determine whether a shared VCM buffer is adequate or whether per-channel isolation/buffering is needed.
- Calculate sensor AC signal and noise at the die from the magnetic geometry; choose PGA gain with static and dynamic headroom.
- Design matched anti-alias filtering with the ADS131M08 digital filter response and 32 kSPS target in view.
- Simulate all seven channels, including component tolerances and VCM noise/coupling.
- Preserve footprints/options for changing coupling capacitance, bias resistance, and filter components on the first PCB.

## Consequences

- The schematic must contain a quiet VCM generator/buffer and seven independent AC-coupled ADC inputs.
- No 1.65 V reference is to be assumed to cancel the permanent-magnet field offset.
- No final gain, anti-alias cutoff, op-amp, or passive BOM values are selected by this note.
- The mechanical/magnetic design still determines the actual AC signal, bias-field excursion, and crosstalk; this electrical topology does not validate those quantities.
- A physical test fixture is not a prerequisite for schematic capture or analytical design review.
