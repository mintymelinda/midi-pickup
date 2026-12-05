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

The TI [ADS9324EVM User's Guide, Rev. A](https://www.ti.com/lit/ug/slvudb0a/slvudb0a.pdf) documents synchronized data capture, time-domain and FFT views, selectable channel visibility, and CSV load/export in the Data Capture tab. It recommends at least 32k samples for frequency-domain work. The guide does **not** publish an AC crosstalk result, a crosstalk-specific test procedure, or the native CSV column format. The current [ADS9324EVM GUI listing](https://www.ti.com/tool/ADS9324EVM) identifies GUI version 1.4.0, released May 21, 2026; that software listing is not measurement evidence.

The tool therefore defines a project-normalized raw-capture CSV contract. A future EVM export must be converted into that format by a traceable adapter; do not assume that a native EVM export is directly compatible or silently infer column order, code encoding, or sample rate.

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

Two input routes are available:

- Version 1.0, [`ads9324-ac-crosstalk-measurement.schema.json`](../hardware/measurements/ads9324-ac-crosstalk-measurement.schema.json) plus [`ads9324_ac_crosstalk_evidence.py`](../signal_processing/ads9324_ac_crosstalk_evidence.py), validates precomputed RMS/phase fields against hashed raw-file identities. It is retained for compatibility; the supplied amplitude extraction remains an engineering-review responsibility.
- Version 2.0, [`ads9324-ac-crosstalk-raw-capture.schema.json`](../hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json) plus [`ads9324_ac_crosstalk_raw_capture.py`](../signal_processing/ads9324_ac_crosstalk_raw_capture.py), calculates the amplitudes and detection bounds directly from normalized, hashed nine-channel sample files. This is the preferred path for new captures.

The version 2.0 normalized CSV header is exactly:

~~~csv
sample_index,AIN1,AIN2,AIN3,AIN4,AIN5,AIN6,AIN7,AIN8,AIN9
~~~

Each row is one simultaneous conversion frame; `sample_index` starts at zero and increments by one. All nine channel values are required on every row. The manifest declares one capture encoding for the complete set:

- `volts`: floating-point volts at the ADC input boundary.
- `twos_complement_16bit`: signed 16-bit ADC codes, converted using the declared positive full-scale value.
- `offset_binary_16bit`: unsigned offset-binary ADC codes, converted using the declared positive full-scale value.

Code conversion is explicit: signed codes use `code × VFS / 32768`; offset-binary codes use `(code − 32768) × VFS / 32768`. Samples at or beyond the declared voltage full-scale, or at a digital rail code, are rejected as clipped. The capture sample rate and its source are explicit metadata; it is not silently inferred from CONVST or oversampling settings. The parser requires the declared sample count, exact nine-channel header, finite values, consecutive indices and matching SHA-256 for every source file.

The v2 configuration also records `native_capture_format`, `normalization_tool`, `normalization_tool_version` and `normalization_description`. Every aggressor and baseline entry carries both the normalized CSV path/hash and the original native export path/hash: `native_baseline_capture_path`, `native_baseline_capture_sha256`, `native_capture_path` and `native_capture_sha256`. The analyzer verifies both files under the capture root before fitting; this preserves the link between the normalized sample matrix and the source the EVM/instrument actually produced. Do not submit only a converted CSV without the native export and a reproducible normalization description.

For the ADS9324, the datasheet states that conversion results are 16-bit and can be emitted in two's-complement format (default) or straight-binary/offset-binary when `EN_OFS_BINARY` is enabled. The normalized code path therefore requires an explicit encoding selection and converts signed codes as `code × VFS / 32768` and offset-binary codes as `(code − 32768) × VFS / 32768`. The ADC's serial output packet framing/status must already be decoded by the traceable adapter; this tool's CSV is not a raw-SPI packet parser. See [TI ADS9324 datasheet, §7.3.5](https://www.ti.com/lit/ds/symlink/ads9324.pdf).

Each raw version 2.0 frequency/aggressor record contains only the stimulus frequency, aggressor channel, sample counts, and baseline/capture paths and hashes. It does not accept operator-entered aggressor RMS or victim amplitudes. For each channel, the analyzer fits DC, sine and cosine components at the stimulus frequency using all samples. It subtracts the matched no-aggressor baseline phasor from the aggressor capture phasor, then calculates the RMS magnitude:

\[
V_\mathrm{RMS}=\frac{\sqrt{a^2+b^2}}{\sqrt{2}}
\]

The aggressor's measured amplitude is derived from its capture-minus-baseline fit. Each victim's same-frequency response is derived in the same way. A three-sigma radial bound from the baseline and aggressor-fit quadrature coefficient uncertainties forms the per-pair detection floor. Responses at or below that floor become upper bounds. This statistical detection limit is not an AC crosstalk acceptance threshold and does not establish instrument accuracy, fixture de-embedding, or device-only coupling.

The version 1.0 schema and analyzer remain available as a compatibility route. Their manually supplied amplitude fields must be independently reviewed; raw-file hash checks alone do not prove how those amplitudes were extracted.

Each frequency/aggressor record in the version 1.0 compatibility route contains:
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

For version 2.0, the raw-sample calculation uses a least-squares DC+sine+cosine fit; it does not use a fixed FFT-bin assumption. The three-sigma floor assumes the residuals are representative of local noise and that baseline and aggressor captures are independent. Nonstationary interference, deterministic spurs, clock jitter, source drift and fixture coupling can invalidate that statistical interpretation and must be reviewed separately. The report retains per-channel fit residuals and the sample-rate/analysis-window metadata so reviewers can judge fit quality.

Run the software regression:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_evidence.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_raw_capture.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_evidence_package.py' --verbose
python signal_processing/build_ads9324_ac_crosstalk_evidence_package.py --output artifacts/stage3-ads9324-ac-crosstalk-evidence-review-package.zip

Analyze the preferred version 2.0 raw-sample format:

~~~sh
python signal_processing/ads9324_ac_crosstalk_raw_capture.py --input path/to/ads9324-ac-crosstalk-raw-captures.json --capture-root path/to/normalized-raw-captures --report artifacts/stage3-ads9324-ac-crosstalk/raw-sample-report.json
~~~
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
