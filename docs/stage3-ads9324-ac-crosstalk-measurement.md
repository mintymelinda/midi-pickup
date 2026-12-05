# Stage 3 — ADS9324 AC crosstalk evidence and measurement contract

**Status:** Evidence intake and analysis tooling only. No measured ADS9324 AC crosstalk data are currently present, and no AC crosstalk acceptance threshold is defined. The Stage 3 AC-crosstalk requirement remains open.

## Ordered Stage 3 context

The preceding Stage 3 item is replacement of the Gaussian 9×7 field-overlap proxy with traceable measured/FEA field data and displacement calibration. The repository contains the data contract, finite-point validation plan and conditional Hessian-bound tooling, but no physical geometry, measurement files or FEA result. That first item remains blocked on those external inputs.

The next independent open item asks for measured or vendor-supported ADS9324 AC crosstalk evidence. This document prepares the evidence path; it does not claim that the requested evidence has been obtained.

## Vendor-source audit

The current candidate device's TI datasheet is [ADS9324 SBASB22, December 2025](https://www.ti.com/lit/ds/symlink/ads9324.pdf).

The AC performance tables on datasheet pages 8–9 report SNR, SINAD, THD and SFDR. The isolation-crosstalk row is explicitly conditioned **at DC** in both the single-ended and differential tables. The published value is −100 dB at DC; it is not a frequency-response curve, an AC guarantee, or a bound for the 8 kHz–20 kHz string-signal band. The 1 kHz SNR/SINAD/THD/SFDR conditions characterize other performance metrics and cannot be repurposed as channel-to-channel crosstalk.

The typical filter-response plots show the channel's analog bandwidth response. They do not measure an aggressor signal appearing at another channel. The existing −80/−60/−40 dB values in `ads9324_channel_mismatch_crosstalk_study.py` therefore remain hypothetical sensitivity examples only.

Source references:
- TI ADS9324 datasheet, SBASB22, December 2025: [official PDF](https://www.ti.com/lit/ds/symlink/ads9324.pdf), electrical performance tables, pp. 8–9.
- The product page links the [ADS9324EVM](https://www.ti.com/product/ADS9324) and its documentation as a possible measurement platform. EVM availability or product-page presence is not crosstalk evidence.

This public-source review found no vendor AC crosstalk specification for the ADS9324. A written TI response may be added later only if it explicitly reports AC channel-to-channel isolation and its test conditions.

## Measurement boundary

A capture set must say where the aggressor is injected:

- `adc_input_pins`: measures ADC plus evaluation-board/interconnect coupling at the ADC input boundary. It does not isolate silicon-only crosstalk unless the test fixture demonstrably removes other coupling paths.
- `hall_sensor_outputs`: measures the complete Hall/AFE/ADC path from the Hall-output injection point. It includes the external AFE and whatever interconnect is in the fixture.

Do not combine results from different boundaries into one matrix. Preserve the source/termination network description and its SHA-256 so a later engineer can reproduce what each input saw. The 100 Ω Hall source value remains an assumption; it must not silently become a measured source impedance in a capture manifest.

## Proposed acquisition procedure

1. Identify the physical ADS9324 device or EVM, the board/fixture revision, and every measurement instrument. Record instrument calibration references and the raw-capture file hashes.
2. Use the candidate nine-channel AIN1–AIN9 mapping. Record input mode, full-scale range, low/wide analog bandwidth mode, CONVST rate, oversampling ratio, power rails, reference, temperature, and the exact ADC_CAL/system-calibration settings.
3. Apply one low-distortion sinusoidal aggressor at a time. Measure its actual fundamental RMS level from the digitized aggressor channel. Simultaneously capture all nine active channels so the eight victim channels share the same conversion epochs.
4. Preserve the intended source/termination impedance on every unexcited victim channel. Record the complete source network and the injection boundary. Do not leave victims floating unless the intended operating circuit is genuinely floating.
5. At each stimulus frequency, capture a matched no-aggressor baseline to determine each victim's same-frequency noise/detection floor. Keep its raw data and hash with the run. A signal below that floor must be reported as an upper bound, never as zero.
6. Repeat for each of the nine aggressors and every frequency point. This yields 72 directed aggressor→victim pairs per frequency; reverse directions are separate measurements.
7. Use a coherent FFT bin or a documented least-squares sine fit with a phase reference to the source. The capture report must state the number of samples and cycles analysed. Preserve raw synchronized samples; do not report only a plotted trace.
8. Repeat the matrix at any additional operating corners that matter. Different bandwidth, input range, sample rate, source network, calibration state or measurement boundary is a separate configuration and must not be merged.

The acquisition frequencies and amplitudes are test-plan choices, not device specifications. Cover the intended signal band and the transition/alias region that matters to the actual configuration. Avoid clipping and document the aggressor amplitude at the device input, not merely the generator's front-panel setting.

## Data format and analysis

The strict contract is [`ads9324-ac-crosstalk-measurement.schema.json`](../hardware/measurements/ads9324-ac-crosstalk-measurement.schema.json). The analyzer is [`ads9324_ac_crosstalk_evidence.py`](../signal_processing/ads9324_ac_crosstalk_evidence.py).

Each frequency/aggressor record contains:
- Measured aggressor fundamental RMS voltage.
- Eight victim fundamental RMS values, or explicit same-frequency upper bounds when below the noise floor.
- The victim noise floor extracted from one matched no-aggressor baseline capture, with its path/hash and matching sample-count/analysis-window metadata repeated consistently for all nine aggressors at that frequency.
- Sample count, analysed cycle count, aggressor capture path and SHA-256.
- A single simultaneous capture of all nine ADC channels for the aggressor run.

For a resolved victim, the report calculates:

\[
L_{v,a}(f)=20\log_{10}\left(\frac{V_{v,\mathrm{fund}}(f)}{V_{a,\mathrm{fund}}(f)}\right)\ \mathrm{dB}
\]

For a below-floor victim it calculates the same expression using the reported upper-bound voltage and labels the result as an upper bound. It never replaces an unresolved response with zero. The tool verifies that every frequency includes all nine aggressors, each with all eight distinct victims, and verifies every raw capture SHA-256 against files below the supplied capture root.

The report deliberately sets `numeric_acceptance_threshold_db` to null and `acceptance_status` to `not_evaluated_no_reviewed_ac_crosstalk_threshold`. It validates traceability and coverage, not analog performance. Instrument accuracy, fixture coupling, calibration quality and the truth of the supplied amplitude extraction still require engineering review.

Run the software regression:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_evidence.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_evidence_package.py' --verbose
python signal_processing/build_ads9324_ac_crosstalk_evidence_package.py --output artifacts/stage3-ads9324-ac-crosstalk-evidence-review-package.zip
```

Analyze a populated, reviewed measurement document:

```sh
python signal_processing/ads9324_ac_crosstalk_evidence.py \
  --input path/to/ads9324-ac-crosstalk-measurements.json \
  --capture-root path/to/raw-captures \
  --report artifacts/stage3-ads9324-ac-crosstalk/measurement-report.json
```

Unit-test capture files are intentionally synthetic and are used only to test validation logic. They are never accepted as physical evidence or included as a measurement artifact.

## Review package

CI builds and uploads `stage3-ads9324-ac-crosstalk-evidence-review-package`, a deterministic ZIP containing the current README, roadmap, measurement protocol, schema, analyzer, regression tests and the relevant AFE/crosstalk baseline. Its `source-manifest.json` records each included path, byte count and SHA-256. The package report explicitly records `intake_contract_only_no_measured_ac_evidence` and a null numeric acceptance threshold. The package does not include physical captures or claim crosstalk performance.

## Completion condition

This roadmap item remains unchecked until at least one of the following is merged with source provenance and reviewed test conditions:

- A vendor-published or written TI AC isolation-crosstalk specification/curve for the ADS9324 that covers relevant frequencies and operating conditions; or
- A complete measured 9-channel directed-pair dataset with raw captures, instrument/calibration traceability, configuration, source-network definition, baseline/noise-floor handling and reviewed analysis.

Even then, no acceptance threshold should be inferred automatically. A system crosstalk limit must be tied to the field geometry and minimum-string signal/noise budget, which remain unresolved by the earlier Stage 3 field-map item.

No PCB layout, shared-impedance model, physical sensor geometry or product hardware performance is claimed by this measurement contract.
