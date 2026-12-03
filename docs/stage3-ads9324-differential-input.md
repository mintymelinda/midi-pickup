# Stage 3 — ADS9324 differential input and digitized low-bandwidth response

**Status: Validated on exact PR head (2026-12-02).** Pinned ngspice 42 run `46979725450` passed all four SPICE regression groups and the full Stage 1/Stage 2 workflow.  
**Stack:** This increment follows the return/load sensitivity work in PR #116.  
**Authority:** [TI ADS9324 low-bandwidth response digitization record](ads9324-low-bandwidth-response.md), [Stage 3 one-channel reference](stage3-spice-reference-cell.md), and [Stage 3 nine-channel model](stage3-nine-channel-spice.md).

## Why the model changed

The previous Stage 3 SPICE decks inserted a first-order 25.5 kHz RC pole as a stand-in for the ADS9324's internal low-bandwidth response. That preserved the published typical −3 dB frequency but imposed a response shape that TI does not specify. The decks now stop at the loaded differential AINP-AINM pins. No external RC part is used to pretend to be the converter's internal filter.

The composite analytical model now uses the already-reviewed Stage 2 digitization: 20 manually digitized points for the typical ±5 V magnitude response from TI SBASB22 Figures 6-32/6-33, with the 25.5 kHz / −3 dB datasheet anchor. The Stage 2 curve also records an estimated ±0.5 dB manual digitization uncertainty and an approximate 16-channel visual envelope. These are typical plot-reading evidence, not production min/max guarantees.

## Phase treatment

TI specifies a separate **6.2 µs typical phase-delay** value, but does not publish a frequency-resolved phase or group-delay curve for this low-bandwidth response. The model therefore applies only the scalar bulk-delay factor:

\[
H_{\mathrm{ADC}}(f)=10^{A_{\mathrm{dB}}(f)/20}\,e^{-j2\pi f(6.2\,\mu s)}
\]

No phase curve is digitized or inferred from the magnitude plot. The scalar delay is kept distinct from the external passive AFE's complex phase response. The Hall sensor's 10 µs typical propagation delay is not added by this reference cell.

## What ngspice validates

The one- and nine-channel netlists now represent:
- The bounded behavioural Hall voltage source and first-order 20 kHz Hall response.
- The explicit 100 Ω Hall source-resistance assumption.
- The two 680 Ω / 3.3 nF external passive sections.
- ADS9324 positive and negative pin loads independently: the selected R_IN value in parallel with 10 pF typical.
- The declared single-ended negative-input return.
- A voltage probe for AINP-AINM; no first-order ADC pole is included inside the circuit deck.

The nine-channel deck keeps AIN1–AIN9 independent. AIN10 remains its loaded sensor-rail divider and separate positive/negative input load. No pre-ADC summing is introduced.

The SPICE AC comparison is deliberately limited to the external Hall/passive network at the ADC pins. Its magnitude and phase are compared against the passive_transfer analytical method. This is where an actual ngspice-vs-analytical phase comparison is supported by the component network.

## How the ADC term is applied

The runner imports the shared Stage 2 response operation through [ads9324_response.py](../signal_processing/ads9324_response.py). For transient comparison it:
1. Resamples ngspice's variable-step transient output to a uniform 1 MSPS grid.
2. Applies the same Stage 2 zero-phase FFT magnitude-only response using the digitized TI typical curve.
3. Applies the separate 6.2 µs scalar bulk delay.
4. Compares the resulting offline output amplitude against the composite Hall/AFE/ADC transfer prediction.

This reuses the Stage 2 magnitude implementation rather than copying digitized points or creating an independent approximation. The offline block is a reproducible synthetic comparison, not a causal streaming filter or a model of converter startup/state/decimation.

The 30-case component/source sweep and 54-case return/load sweep use the same composite analytical transfer for frequency and transient trade calculations. Their inherited SPICE regressions now execute the updated pin-level decks and the same offline ADC magnitude/delay postprocessing.

Exact-head results: one-channel composite transient error was **0.1179%**; nine-channel errors were **0.1151–0.1202%** across 4.5/5.0/5.5 V. Passive-pin AC errors were **6.06×10⁻⁸ dB / 3.24×10⁻⁷°**. The 54-case return/load artifact passed all cases; its maximum composite transient error was **0.1185%**. The Stage 1 and Stage 2 review packages passed reproducibility and self-containment checks.

## Acceptance boundaries

The inherited acceptance tolerances remain unchanged:
- Hall/AIN10 operating-point comparison: 2 µV.
- External passive pin-network AC magnitude disagreement: 0.02 dB.
- External passive pin-network AC phase disagreement: 0.2°.
- Offline composite transient amplitude disagreement: 2%.
- Unstimulated channel/monitor ripple: 0.1 µV peak-to-peak for the ideal netlist connectivity check.

The AC phase limit applies only to the external pin network. It is not an acceptance claim for the ADS9324 internal phase curve. The 0.5 dB manual plot digitization uncertainty is also not disguised as a tight ngspice tolerance; it is separately documented as uncertainty in the typical ADC response input data.

## Limitations

This is not a TI DRV5055 or ADS9324 vendor SPICE macromodel. The converter's switched differential input, dynamic acquisition settling, internal filter state, reset/startup, sample-rate dependence and frequency-resolved phase are not represented. The typical plotted magnitude was characterized by TI at its published test conditions (including maximum throughput); it does not prove the same shape at every selected sample rate. The input model remains a resistive/capacitive pin-load approximation, not a transistor-level or switched-capacitor ADC input. The Hall AFE sensor-noise ENBW calculation is capped at the digitized 500 kHz upper limit; noise and alias contributions above that limit are explicitly left unmodelled rather than extrapolating the ADC curve. The exact-head Hall AFE report gives a band-limited ENBW of **14.36 kHz**; this is not a complete above-500 kHz noise/alias budget.

No ADC CMRR, input-referred common-mode error, gain error, production channel spread, physical crosstalk or bench performance is inferred from these simulations. No physical design or PCB release is implied.

## Reproducing the updated checks

The same CI workflow re-runs all four SPICE regressions (one channel, nine channels/AIN10, 30 component/source corners and 54 return/load cases) and the full Stage 1/Stage 2 package gates:

\`\`\`sh
python -m pip install -r signal_processing/requirements.txt
python -m unittest discover -s signal_processing -p 'test_hall_afe_design.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_spice.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_nine_channel_spice.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_tolerance_spice.py' -v
python -m unittest discover -s signal_processing -p 'test_hall_afe_return_load_spice.py' -v
\`\`\`

The CI artifacts contain the raw differential-pin SPICE output, the offline postprocessed transient comparison report, and the exact simulator version. The report identifies the passive-pin comparison and the composite ADS9324 response separately.
