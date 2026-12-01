# Synthetic signal corpus and pitch benchmark

This package creates repeatable seven-channel test signals and compares portable
pitch-estimation baselines without requiring a pickup, ADC, Teensy, or test guitar.

## Run

Python 3.12+ and NumPy 2.2.6:

```sh
python -m pip install -r signal_processing/requirements.txt
python signal_processing/pitch_benchmark.py
python -m unittest discover -s signal_processing -p 'test_*.py' -v
```

The default run writes eight compressed seven-channel fixtures and per-fixture
JSON ground truth under `artifacts/pitch-corpus/`, plus a machine-readable
benchmark at `artifacts/pitch-benchmark.json`. Output files are generated, not
committed. Re-running with the same code and NumPy version produces identical
sample arrays and ground truth; host processing-time fields naturally vary.

## Corpus

The corpus covers low B fundamental tracking, a low-B note with dominant upper
harmonics, all seven open strings sounding simultaneously, high-E vibrato,
a G-string bend, adjacent-channel crosstalk, A-string noise plus 60 Hz hum, and
a clipped B-string signal. Each fixture is 1.0 s at 32,000 samples/s with seven
independent channels. Channel order is low B through high E. Ground truth
includes active channels, fret assumptions, midpoint instantaneous frequency,
and sampled frequency trajectories for dynamic fixtures.

The nominal open-string frequencies are standard seven-string B1-E2-A2-D3-G3-B3-E4.
They are scenario inputs, not a claim about a measured instrument's scale length,
tuning, sensor spacing, or final playable range. Frets are represented by equal
temperament frequency ratios only; no physical string model is implied.

## ADC and front-end timing

The benchmark uses the ADS131M08 high-resolution mode:

| Parameter | Value |
|---|---:|
| CLKIN | 8.192 MHz |
| fMOD | 4.096 MHz |
| OSR | 128 |
| Output rate | 32 kSPS |
| Output period | 31.25 µs |
| Sinc³ group delay | 46.5088 µs |
| Startup settling | 104.4922 µs (856 CLKIN cycles) |

The startup settling interval is metadata/context, not added to steady-state
pitch timestamps. Firmware must discard or otherwise mark unsettled startup
conversions; the benchmark assumes settled operation.

The ADC response is the datasheet sinc³ decimator baseband transfer function
evaluated at the output sample cadence, including its linear-phase delay. The
analog input is approximated by the already simulated Rev A 0.6337 Hz high-pass
and 8.067 kHz low-pass corners. This is a deterministic signal-processing model,
not a pin-level switched-capacitor or modulator simulation.

The default estimator window is 4096 samples (128 ms), with three evaluation
centers per fixture. At block end, the center of a full window is about 64 ms
old; adding the ADC group delay gives the timestamp age used for alignment.
A full post-onset window plus filter delay is about 128.05 ms. Neither number
includes DRDY/SPI service, firmware scheduling, estimator update cadence,
MIDI transmission, or a real onset detector. The group delay must be subtracted
when mapping output samples back to input-signal time, not added as an arbitrary
processing penalty.

## Trackers and scoring

Two intentionally simple baselines are included:

- `yin_fft`: YIN cumulative-mean-normalized difference function, with FFT
  autocorrelation and parabolic lag interpolation.
- `harmonic_summation`: an FFT harmonic-salience baseline over a fixed
  40-1000 Hz candidate range.

The JSON report records per-frame estimates, error in cents against the
fixture's 0.5 s ground truth, octave-error counts, and host processing time.
Dynamic vibrato/bend fixtures are currently scored against the midpoint
reference for comparability; their per-sample truth tracks are retained for a
later trajectory/jitter benchmark. This first harness does not implement note
onset/release detection, confidence calibration, false-note scoring, or real-time
scheduling.

## Evidence limits

All results are `synthetic_test`, not measured pickup or hardware performance.
The input amplitudes, harmonic envelopes, noise, crosstalk, clipping, and analog
corners are controlled scenarios. They do not claim to represent the actual
DRV5055A2 magnetic transfer function, string motion, pole-piece geometry,
sensor noise, ADC noise, or instrument-specific behavior. Processing-time
figures are host diagnostics, not Teensy 4.1 benchmarks.


## Temporal note-tracking stage

The companion `temporal_benchmark.py` adds causal note-activity sequences and measures onset/release delay, missed/false active frames, and pitch accuracy with a 2048-sample window and 256-sample hop. See [temporal benchmark notes](temporal_benchmark.md).


## Transient gate parameter study

The companion `transient_gate_study.py` sweeps RMS threshold and onset/release
confirmation settings against the corrected temporal fixtures, including quiet
sustain and isolated pick-transient stress cases. See
[transient gate parameter study](transient_gate_study.md). The sweep is
diagnostic only; it does not change production detector defaults.


## Early note validator study

The companion `note_validator.py` compares short-window harmonic and
periodicity evidence, per-string pitch plausibility, and early pitch estimates
against the 64 ms YIN reference. It reports separate note-on/note-off
precision, recall and latency. See [early note validator study](note_validator_study.md).
This is diagnostic synthetic work, not production firmware.


## Multi-channel spectral interference study

The companion `multi_channel_interference_study.py` calibrates a causal
seven-channel linear mixing matrix from isolated synthetic strings, then
measures de-mixing on a held-out seven-string chord while retaining independent
per-string pitch evidence. See [multi-channel spectral interference study](multi_channel_interference_study.md).
This is diagnostic synthetic work, not a production detector or physical
pickup calibration.


## MIDI file round-trip benchmark

The companion `midi_round_trip.py` accepts a Standard MIDI File, maps MIDI
channels 1-7 to the seven strings, renders synthetic 32 kSPS ADC-equivalent
samples through the existing front-end model and note validator, then writes
and re-reads the detected MIDI output for event-level scoring. See
[MIDI file round-trip benchmark](midi_round_trip.md). This is host-side
synthetic evidence only; firmware pitch tracking and MIDI output are not yet
implemented.
