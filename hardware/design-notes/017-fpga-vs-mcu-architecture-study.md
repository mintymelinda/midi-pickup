> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../../docs/synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Design Note 017 — FPGA versus MCU architecture feasibility study

**Study date:** 2026-11-30  
**Status:** Desk study complete; architecture decision deferred pending reproducible target measurements.  
**Scope:** Acquisition and processing architecture for the nine-sensor Hall pickup, including the proposed dual-ADS131M08 partition.  
**Change boundary:** Documentation only. No schematic, PCB, firmware, pin assignment, or CI changes are authorized by this study.

## 1. Executive result

The current evidence does **not** support replacing the Teensy 4.0 with an FPGA as a cost-saving measure. An FPGA does not replace the two precision ADCs required by the proposed signal partition. It also does not, by itself, provide the USB-MIDI/configuration interface needed by the product. A practical FPGA design therefore needs either a USB-capable companion MCU or a deliberately engineered USB device implementation.

The first limiting question is not whether an FPGA can perform pitch DSP. It is whether the proposed two-ADC data path can be serviced with adequate timing margin by the existing Teensy 4.0. The documented Teensy has three SPI peripherals, DMA, a 600 MHz Cortex-M7, and USB high-speed capability. Two full ADS131M08 frames require 480 serial bits per sample period. A single shared 16 MHz SPI bus is nearly saturated; independent SPI buses or a faster shared bus are plausible alternatives that must be measured on the target.

**Recommendation:** retain the Teensy 4.0 as the baseline. First prototype and measure dual-ADS131M08 acquisition on the Teensy, including concurrent DMA/SPI service and the actual pitch-processing workload. Reconsider FPGA only if that prototype fails a stated timing, throughput, determinism, or resource-headroom gate, or if an FPGA demonstrates a substantial system-level advantage that offsets its additional parts and development burden.

This is a feasibility conclusion, not a claim that the Teensy implementation has already passed the dual-ADC test. No physical measurement is claimed.

## 2. Scientific method and falsifiable hypotheses

The investigation separates facts, calculations, hypotheses, and measurements. The decision must be based on archived results from the same signal corpus and equivalent hardware conditions.

### H1 — MCU sufficiency

A Teensy 4.0 can acquire two synchronized ADS131M08 devices at 32 kSPS and execute the current seven-string pitch pipeline while maintaining the product latency target and at least 30% worst-case compute/service headroom.

**Falsification:** any repeatable missed/duplicated frame, CRC failure attributable to transport, deadline miss, or sustained processing load above the acceptance limit under the defined stress workload.

### H2 — FPGA necessity

An FPGA is necessary only if the MCU baseline cannot meet acquisition determinism or processing headroom after using viable MCU-side options (independent SPI peripherals, DMA, bounded buffers, and optimized DSP).

**Falsification:** the Teensy meets all acquisition, latency, and headroom criteria. If it does, an FPGA is not justified by performance necessity.

### H3 — FPGA economic value

An FPGA plus the minimum companion interface circuitry can reduce complete system cost or deliver a quantified product benefit large enough to justify extra BOM types, board complexity, power, and engineering effort.

**Falsification:** the FPGA solution costs more than the MCU baseline without passing a performance gate the MCU fails, or requires a second general-purpose processor while still retaining the Teensy.

### H4 — Dual-ADC timing is tractable

Two ADS131M08 devices can be synchronized from a common clock and SYNC/RESET event, and their full output frames can be captured without sample-epoch slips.

TI documents a multiple-device arrangement using common CLKIN and simultaneous SYNC/RESET, unique chip selects, and a shared SPI bus. This is an available design option, not proof that the existing PCB pinout, firmware, or timing already supports it.

## 3. Fixed system requirements and known facts

The comparison must preserve the current product requirements:

- Nine physical DRV5055A2 sensors remain: seven independent string sensors and two outer ambient/reference sensors.
- Seven string channels remain independent; no analog summing of string channels.
- Preserve 10.2 mm sensor centre pitch, 81.6 mm outer-to-outer span, and 61.2 mm seven-string span.
- The preferred proposed ADC partition is U1 ADS131M08 for seven string channels plus the witness coil on AIN7, and a second identical ADS131M08 for the two independent outer Hall references. This is recorded in Design Note 016 and is not yet implemented in CAD.
- The witness coil is a normal-playing secondary-sound input (e.g. pick sounds and tapping), not a substitute for either outer Hall sensor or the calibration stimulus.
- ADC sample rate: 32 kSPS; sample period: 31.25 µs.
- ADS131M08 frame: ten 24-bit words = 240 bits = 30 bytes, including command response, eight channel words, and output CRC.
- Existing acquisition budget: 8.192 MHz CLKIN, 4.096 MHz fMOD, OSR 128, 46.5088 µs sinc³ group delay, and 16 MHz SPI0 mode 1 baseline.
- Existing synthetic pitch study: shortest passing analysis window 2048 samples / 64 ms with an 8 ms hop. This is a regression reference, not proof of the product's less-than-15-ms note-on target.
- The product note-on latency target remains less than 15 ms. The early causal onset/pitch stage and later refinement stage must be benchmarked separately.

The ADS131M08 is a simultaneous-sampling, 24-bit, eight-channel ADC with a maximum 32 kSPS output rate. Its datasheet documents the multiple-device common-clock/common-SYNC arrangement. The Teensy 4.0 uses a 600 MHz Cortex-M7, has 1 MB RAM, three SPI peripherals, 32 general-purpose DMA channels, and USB 480 Mbit/s capability. These are component capabilities, not measured performance for this application.

## 4. Quantitative acquisition analysis

### 4.1 Raw data volume

Each ADC emits a 30-byte frame at 32,000 frames/s:

\[
30\;\text{bytes/frame} \times 32,000\;\text{frames/s}
= 960,000\;\text{bytes/s}
\]

For two ADCs:

\[
2 \times 960,000 = 1,920,000\;\text{bytes/s}
\]

That is 1.92 MB/s (15.36 Mbit/s) of received frame data, before software metadata or buffer copies. The SPI transaction also clocks 240 bits per ADC per sample period; the aggregate serial work is 480 bits per 31.25 µs if the two devices share one bus and are read sequentially.

### 4.2 Sequential shared-bus occupancy

Using the existing 16 MHz SPI rate and the 41 ns aggregate CS timing allowance documented in Design Note 006:

| Configuration | Calculated wire + CS time per sample | Sample-period occupancy | Remaining time |
|---|---:|---:|---:|
| One ADC, 16 MHz | 15.041 µs | 48.13% | 16.209 µs |
| Two ADCs sequential, 16 MHz | 30.082 µs | 96.26% | 1.168 µs |
| Two ADCs sequential, 25 MHz | 19.282 µs | 61.70% | 11.968 µs |
| Two ADCs on independent buses, concurrent at 16 MHz | 15.041 µs critical path | 48.13% | 16.209 µs |

The 25 MHz value is the ADC's specified SCLK ceiling, not a validated Teensy setting. The independent-bus row assumes genuinely concurrent hardware transfers, not two sequential transactions on separate peripherals. All values exclude DMA setup, ISR latency, driver gaps, GPIO overhead beyond the stated allowance, and signal-integrity limits.

**Interpretation:** sequential dual-device reads at the existing 16 MHz rate are not an acceptable design target. They leave only 1.168 µs in the sample period before any firmware work. This does not establish that an FPGA is required: the Teensy has three SPI peripherals, so concurrent transfers are a viable experiment. A shared bus at 25 MHz is another possible configuration, but it must be validated against the exact device timing and board signal integrity.

### 4.3 Acquisition buffer and throughput

A one-hour, 32 kSPS test produces 115.2 million frames per ADC. The test must use sequence numbers or equivalent sample counters, retain CRC results, and report dropped, duplicated, late, and invalid frames separately. A passing average throughput number is insufficient; worst-case service time and buffer high-water marks must also be recorded.

## 5. Candidate architectures

### A. MCU baseline — Teensy 4.0 + two identical ADS131M08

- Keep the Teensy as acquisition coordinator, pitch-processing engine, USB-MIDI device, and UI/configuration controller.
- Share CLKIN and SYNC/RESET between ADCs as permitted by the TI multi-device topology.
- First test independent SPI peripherals with concurrent DMA. If routing/pin availability prevents this, evaluate sequential shared-bus operation at a validated higher clock.
- Keep the two ADCs' CS signals independent. Measure DRDY handling and confirm whether one DRDY source is sufficient in the selected synchronized configuration.
- Reuse the current firmware architecture and host-testable frame decoder where practical.

**Advantages:** lowest architectural change; existing USB-MIDI and UI path retained; no FPGA configuration or separate USB bridge; fewer unique IC types; existing host and target tooling remains relevant.

**Risks:** simultaneous dual-SPI/DMA service is not yet demonstrated; worst-case pitch workload and buffer behavior are not yet measured.

### B. FPGA acquisition/DSP + USB-capable companion MCU + two ADS131M08

- FPGA owns deterministic ADC clocking, SYNC/RESET, DRDY capture, parallel SPI engines, timestamping, and bounded sample buffering.
- FPGA may implement parallel preprocessing or selected pitch-estimation kernels only where a benchmark proves benefit.
- A companion USB-capable MCU owns USB-MIDI enumeration/transport, configuration, UI, and firmware-update policy.
- The FPGA requires a configuration path and nonvolatile configuration storage unless a suitable device configuration mode is deliberately selected.

**Advantages:** parallel ADC capture and deterministic hardware scheduling; parallel DSP can scale if the algorithm maps well to fixed-point pipelines.

**Risks:** adds at least one FPGA device class and likely a companion MCU; configuration flash, power rails, clocking, programming/debug access, and board support are additional; USB-MIDI and configuration become a split-firmware protocol; fixed-point algorithm porting and verification add substantial effort. The ECP5 family is capable of DSP and block RAM, but resource capability alone does not demonstrate that this design benefits from it.

### C. FPGA with soft-core CPU + USB companion/interface

This adds a soft-core processor and embedded firmware inside the FPGA while still requiring a deliberate USB solution. It offers a unified FPGA-controlled system but increases toolchain, verification, and debug complexity. It is not the default candidate for a cost-sensitive pickup controller.

### D. Existing Teensy + one ADC with time-multiplexed ambient/witness

This is the historical single-ADC CAD topology, not the preferred signal partition under review. It reduces ADC count but time-shares AIN7 between functions with different normal-playing requirements. It risks losing transient witness information and is not considered equivalent to the dual-ADC architecture. It remains a separate system trade-off, not an FPGA-versus-MCU comparison.

## 6. Resource, interface, and product implications

### FPGA resource sizing

A small ECP5-25-class device is a reasonable *evaluation candidate*, not a selected part. Lattice's family table lists the LFE5U-25 class at approximately 24k LUTs, 56 embedded 18-kbit memory blocks, and 28 18×18 multipliers. These are device resources, not a resource estimate for this design.

The FPGA prototype must synthesize the actual acquisition and candidate DSP RTL. No resource estimate is accepted from a block diagram alone.

Resource acceptance for an FPGA candidate:
- post-place-and-route LUT utilization ≤70%;
- embedded RAM utilization ≤70%;
- DSP multiplier utilization ≤70%;
- timing closure at the selected clock with ≥20% period margin on all constrained paths;
- no unconstrained critical paths in the timing report;
- deterministic reset, SYNC, DRDY, frame capture, overflow, and fault-injection tests pass.

### USB and configuration

Do not assume an ECP5 fabric device supplies a ready-made USB device interface. The chosen implementation must identify the actual USB PHY/controller or companion MCU, USB-MIDI stack, boot/update path, configuration storage, and recovery behavior. The product still needs USB-MIDI, user configuration, and a safe firmware/FPGA-image update process.

### Power and board

Measure baseline current with the two ADCs and the complete normal-playing workload. Compare the FPGA candidate under the same supply, sensor, ADC, USB, and processing conditions.

Acceptance:
- FPGA system average and peak input power must be no more than 10% above the measured MCU baseline unless a documented product benefit justifies the increase.
- Controller board area must not increase by more than 10% relative to the equivalent dual-ADC MCU placement study without an explicit mechanical review.
- No additional PCB layer or assembly process may be assumed free; report the fabricator quote and assembly constraints.
- Include FPGA configuration flash, oscillator/clocking, regulators, decoupling, programming/debug connector, companion MCU/USB support, and any required level translation in the BOM.

## 7. Cost model and current evidence

Cost comparisons must use the complete production circuit, not just the headline processor price. Build a BOM at quantities 1, 10, and 100, with currency, distributor, date, package, stock/lead-time, and tax/shipping assumptions recorded.

The common two-ADC cost is not an FPGA saving: both A and B require the same two ADS131M08 devices if the preferred signal partition is retained.

A current web price snapshot found:
- ADS131M08IPBS at [DigiKey Canada](https://www.digikey.ca/en/products/detail/texas-instruments/ADS131M08IPBS/11502282): approximately C$22.83 each in the retrieved listing. Two devices are approximately C$45.66 before tax/shipping.
- Teensy 4.0 at [Canada Robotix](https://www.canadarobotix.com/products/2531): approximately C$32.69 in the retrieved listing.
- An ECP5-25F OrangeCrab development board at [Newark Canada](https://www.newark.com/c/embedded-computers-education-maker-boards/fpga-cpld/embedded-development-kits-fpga-cpld?CMP=AFC-SF-FC&silicon-family-name=ecp5): approximately $127.59 as displayed; an ECP5-5G-85 evaluation board is listed at approximately $161.49 as displayed. The Newark Canada listing extract does not explicitly label the currency, so these figures are directional only. These are evaluation-board prices, not production FPGA IC prices.
- Low-cost third-party ECP5 boards are available in marketplace listings, but they are not equivalent to a qualified production BOM and must not be used as a proxy for the cost of a custom FPGA design.

These listings are volatile and are evidence of order-of-magnitude cost only. A reliable production price for the selected FPGA package, configuration flash, and companion USB MCU has not been established. Therefore no defensible claim that an FPGA is cheaper can be made from current pricing.

**Economic acceptance rule:** an FPGA option qualifies as a cost-saving architecture only if its complete 100-unit electronics BOM is at least 15% below the measured/quoted Teensy baseline, including all support parts and assembly. If it does not save 15%, it must pass a performance gate that the Teensy demonstrably fails and must state the value of that improvement. This 15% threshold is a study decision criterion, not a market fact.

## 8. Measurable acceptance criteria

All tests use the same source corpus, ADC sample rate, OSR/filter configuration, channel mapping, and firmware algorithm version wherever applicable.

| ID | Measurement | Pass criterion | Evidence required |
|---|---|---|---|
| ACQ-01 | Sustained acquisition | Both ADCs sustain 32,000 frames/s for 1 hour; zero dropped, duplicated, reordered, or CRC-invalid frames | Raw counters, timestamp/sequence log, CRC counts |
| ACQ-02 | Transfer deadline | Every dual-device acquisition cycle completes within 25.0 µs of its sample-ready event (≤80% of 31.25 µs period) | Logic-analyzer capture and firmware/RTL timing histogram |
| ACQ-03 | Alignment | After common CLKIN and SYNC/RESET, sample epochs remain aligned with no frame slips; measured inter-device output epoch skew ≤1.0 µs after documented phase configuration | DRDY and calibration-edge capture over 1 hour; report measured skew and drift |
| ACQ-04 | Fault recovery | Injected missing DRDY, bad CRC, late transfer, and reset/SYNC interruption are detected; invalid frames never reach pitch processing; recovery returns to a known sample epoch | Automated fault-injection results and recovery trace |
| DSP-01 | Note-on latency | Causal onset-to-note-on latency <15 ms at the 95th percentile and no accepted test case exceeds 20 ms | Ground-truth event timestamps and benchmark report |
| DSP-02 | Pitch correctness | No regression against the current approved synthetic benchmark; report median/p95/max cents error, octave errors, missed notes, and false notes per fixture | Versioned corpus manifest and machine-readable report |
| DSP-03 | Processing headroom | Worst-case sustained compute/service utilization ≤70% of available processing budget, with no missed acquisition deadline under seven-string stress | Cycle/resource profiler or equivalent timing trace |
| DSP-04 | Bend behavior | Bend update cadence and error are no worse than the MCU baseline; report update interval, cents error, and jitter | Identical bend/slide/vibrato fixtures and output trace |
| FPGA-01 | Logic resources | ≤70% LUT, BRAM, and DSP utilization after place-and-route | Tool reports tied to RTL commit and exact part |
| FPGA-02 | Timing closure | All constrained paths close with ≥20% period margin; zero unconstrained critical paths | Static timing report and constraints |
| SYS-01 | USB-MIDI | Correct enumeration and MIDI event ordering; no dropped/duplicate events during 1-hour maximum event-rate test; update/recovery path verified | Host capture, USB logs, update/recovery test |
| SYS-02 | Power | FPGA candidate ≤110% of measured dual-ADC Teensy baseline unless an approved product benefit justifies more | Same-fixture current/voltage logs |
| SYS-03 | PCB | Board area ≤110% of comparable MCU implementation; no unreviewed layer/assembly increase | KiCad area report, fabricator/assembler quotes |
| COST-01 | Cost | FPGA candidate ≥15% lower at 100-unit complete electronics BOM to claim cost advantage; otherwise must pass a performance gate the MCU fails | Dated supplier BOM and quote assumptions |
| REPRO-01 | Reproducibility | Clean-checkout build, simulation, benchmark, and reports reproduce in CI with pinned tools | CI logs, tool versions, artifact hashes |

The existing 64 ms analysis-window result remains a regression reference. It is not a substitute for DSP-01: the new causal onset/early-pitch path must meet the less-than-15-ms target without waiting for a 64 ms window to complete.

## 9. Experiment plan and order

### Experiment 0 — freeze the comparison inputs

- Pin the synthetic seven-string corpus revision and benchmark command.
- Pin the ADS131M08 register image, sample rate, OSR, frame format, and CRC behavior.
- Record the current firmware commit and toolchain.
- Define identical event timestamps and output capture for all candidates.

**Exit:** an archived baseline report exists and can be regenerated from a clean checkout.

### Experiment 1 — Teensy dual-ADC acquisition prototype (first experiment)

- Keep the current production path unchanged; use a dedicated test image or isolated prototype branch.
- Verify whether two independent SPI peripherals can be clocked and DMA-serviced concurrently with the available Teensy pins.
- If independent buses are not viable, test a shared bus at progressively higher supported SCLK rates, not exceeding the ADC datasheet maximum.
- Drive both ADCs from a common clock and SYNC/RESET event.
- Capture DRDY, CS, SCLK, MISO, SYNC/RESET, and a firmware timing marker.
- Run ACQ-01 through ACQ-04 before adding pitch DSP.

**Exit:** ACQ-01 through ACQ-04 pass. If they fail, classify the failure as pin-routing, SPI bandwidth, DMA scheduling, synchronization, signal integrity, or firmware rather than jumping directly to FPGA.

### Experiment 2 — combined MCU acquisition and DSP

- Add the current causal pitch pipeline and seven-string stress corpus.
- Measure note-on latency, pitch correctness, bend behavior, CPU cycles, queue high-water marks, and worst-case acquisition service.
- Run all seven strings concurrently with worst-case harmonics, noise, transients, bends, and simultaneous notes.
- Run DSP-01 through DSP-04 and REPRO-01.

**Exit:** MCU baseline passes all applicable gates with ≤70% worst-case service/compute utilization. If it passes, FPGA performance necessity is not established.

### Experiment 3 — FPGA RTL proof only if justified

- Implement only the smallest useful FPGA block first: dual-ADC clock/SYNC/DRDY/SPI capture, timestamping, frame CRC, bounded buffering, and a host-visible test interface.
- Do not port the entire pitch tracker until the acquisition block proves a measurable benefit.
- Synthesize/place/route for an exact device and record LUT/BRAM/DSP/timing.
- Fault-inject DRDY loss, CRC error, reset, buffer overflow, and interrupted configuration.
- Compare cycle-accurate output against the MCU acquisition reference.

**Exit:** ACQ-01 through ACQ-04 and FPGA-01/02 pass, and the FPGA solves a documented MCU failure or produces a quantified advantage.

### Experiment 4 — complete system and economic comparison

- Integrate the actual USB-capable companion/controller, USB-MIDI, UI/configuration, and update/recovery path.
- Measure power, board area, complete BOM, assembly constraints, and toolchain reproducibility.
- Run SYS-01 through SYS-03 and COST-01.

**Exit:** FPGA passes the performance/economic decision rule and has no unresolved product-function gap.

## 10. Decision rules

1. **Choose Teensy baseline** if ACQ-01–04 and DSP-01–04 pass with the required headroom. FPGA is not justified merely because it is more parallel.
2. **Consider FPGA acquisition offload** if the Teensy cannot meet acquisition deadlines or alignment after independent SPI/DMA options are exhausted, and an FPGA prototype passes the acquisition gates.
3. **Consider FPGA DSP** only if the measured pitch workload exceeds MCU headroom and a representative FPGA implementation improves the actual benchmark, not just synthetic operation counts.
4. **Choose FPGA for cost** only if COST-01 passes on a complete quoted BOM. A lower bare-chip price is not sufficient.
5. **Reject or defer FPGA** if it requires retaining the Teensy as a second processor without a compelling benefit, fails the USB/update/recovery criteria, exceeds power/area limits without an approved trade-off, or cannot be built reproducibly.

## 11. Current findings and unresolved work

### Findings supported by current evidence

- Two ADCs produce 1.92 MB/s of full-frame traffic at 32 kSPS.
- Sequential reads over one 16 MHz SPI bus consume approximately 96.3% of the sample period and leave insufficient engineering margin.
- Sequential reads at 25 MHz consume approximately 61.7% of the sample period, before software overhead.
- Concurrent independent SPI transfers on the Teensy are plausible because it has three SPI peripherals, but pin allocation, simultaneous DMA operation, and physical timing have not been demonstrated.
- The ADCs can be synchronized using the TI-documented common-clock and simultaneous-SYNC/RESET arrangement. Actual board-level phase/skew still requires measurement.
- The FPGA candidate has sufficient class-level DSP/BRAM resources for investigation, but no RTL resource estimate exists.
- Current pricing does not establish an FPGA cost advantage. The common ADC cost remains in both architectures, while an FPGA design adds configuration, power, clock, programming, and USB/controller requirements.

### Explicitly not established

- No dual-ADC Teensy acquisition prototype has passed the criteria.
- No FPGA RTL has been implemented, synthesized, or measured.
- No FPGA production BOM, exact device/package, power estimate, or board-area estimate is approved.
- No FPGA USB-MIDI, firmware-update, or recovery implementation has been selected.
- No physical Hall pickup recordings or bench measurements are part of this study.
- No architecture migration or PCB change is authorized.

## 11A. Single-chip 16-channel ADC investigation

### Requirement and scope

The current preferred signal partition contains ten analog sources: seven independent string Hall outputs, two independent outer Hall ambient references, and one witness-coil input. A 16-channel device therefore provides six spare inputs. This is sufficient for the currently defined nine-sensor + witness architecture; a 24-channel converter is not a requirement.

A single 16-channel device could remove the second-ADC clock/SYNC/DRDY coordination and reduce the number of converter ICs. It is only an improvement if it preserves simultaneous sampling where required, signal quality, useful bandwidth, deterministic filter timing, and a Teensy-readable data rate. Fewer chips alone is not an acceptance criterion.

### Candidate comparison

| Candidate | Channels and architecture | Relevant capability | Principal concern | Disposition |
|---|---|---|---|---|
| TI ADS9324 | 16-channel, 16-bit SAR; simultaneous sampling; configurable single-ended or differential inputs | Up to 1 MSPS/channel; per-channel PGA/input conditioning; selectable analog bandwidth; digital block/moving-average/FIR filters and channel phase calibration | 16-bit nominal resolution and range-dependent 82–88 dB SNR are materially different from the current 24-bit ADS131M08 delta-sigma path; filter latency, noise, input range, gain and effective resolution must be tested against real sensor-level requirements | **Primary single-chip candidate for study** |
| TI ADS9308V8I | 16-channel, 24-bit SAR; eight current-sense and eight voltage-sense front ends; simultaneous sampling | Up to 125 kSPS/channel; 24-bit output; integrated precision reference | Only eight channels have the voltage-sense front end. The other eight are specialized low-level current-sense inputs, so it does not provide ten interchangeable voltage-sensor inputs. TI currently marks it preview and the product listing showed evaluation/sample availability constraints | **Not a direct fit; retain as a research lead only** |
| TI ADS125P08 | 8 fully differential or up to 16 single-ended inputs; 24-bit delta-sigma with input multiplexer and channel sequencer | Up to 1.067 MSPS aggregate conversion rate; FIFO and automatic sequencing | Inputs are multiplexed, not simultaneously sampled. Channel-to-channel time skew and per-channel effective sample cadence make it unlike the current simultaneous-sampling architecture; maximum aggregate rate must not be mistaken for per-channel rate | **Does not meet the simultaneous-sampling requirement without a deliberate architecture change** |
| Two TI ADS131M08 | Two identical 8-channel, 24-bit simultaneous delta-sigma ADCs | Existing preferred partition; 32 kSPS operating target; identical part/package commonality | Requires deterministic multi-device clock/SYNC/DRDY coordination and a viable Teensy SPI/DMA service strategy | **Known fallback and comparison baseline** |

The ADS9324 is the most promising *general-purpose single-chip topology* found so far: all sixteen inputs can be configured for simultaneous acquisition and are not split into voltage/current-specific banks. It is not yet a selected replacement. Its 16-bit SAR converter and integrated front end must be compared with the ADS131M08's 24-bit delta-sigma path at the actual DRV5055A2 signal amplitudes, noise, bandwidth and conditioning. Nominal bit count alone does not establish usable resolution for this instrument.

The ADS9308V8I is a useful example of why channel count is not enough: its 16 inputs are not electrically equivalent. Eight voltage-sense channels are insufficient for the ten current analog sources, and the current-sense bank is not assumed to be repurposable as ordinary voltage inputs.

The ADS125P08 is included to prevent a misleading comparison between “16 inputs” and “16 simultaneous channels.” Its input multiplexer scans channels; it does not capture all ten sensor waveforms at the same sample instant.

### Teensy transfer-budget screening for ADS9324

A first-order lower bound for reading sixteen 16-bit results at 32 kframes/s is:

- Payload per full 16-channel frame: 16 × 16 = 256 bits.
- Payload rate: 256 × 32,000 = 8.192 Mbit/s, or 1.024 MB/s.
- At a 16 MHz single-lane serial clock, payload-only transfer time is 16.0 µs per 31.25 µs frame period (51.2% occupancy).

This is a calculation, not a verified ADS9324 interface transaction or Teensy measurement. It excludes command/status/CRC bits, chip-select timing, data-lane configuration, DMA setup, ISR latency, firmware overhead and signal-integrity limits. The exact ADS9324 serial protocol and achievable Teensy peripheral clock must be taken from the datasheet and validated before this budget is accepted. The device's 1 MSPS/channel maximum is not a proposed Teensy operating point; the current comparison target remains 32 kframes/s unless the signal-processing requirements justify otherwise.

### Required ADS9324 evaluation gates

1. **Input compatibility:** map the actual DRV5055A2 output range, bias, source impedance and witness-coil conditioning to the ADS9324 single-ended/differential input ranges. Determine whether existing AC coupling, VCM bias and external RC components remain necessary or should change. No schematic edits until this is reviewed.
2. **Signal quality:** compare input-referred noise, SNR/ENOB, quantization, offset, gain, linearity and channel matching against the current ADS131M08 path. Use a sensor-level amplitude/noise model and the existing deterministic seven-string corpus; do not equate 16 nominal bits with 16 noise-free bits.
3. **Bandwidth and filter delay:** establish the configured analog bandwidth and digital-filter response/group delay. Measure or derive the delay for all selected filter modes and ensure onset detection, pitch tracking, bend cadence and witness transients retain their acceptance targets.
4. **Simultaneity and alignment:** confirm the selected configuration samples all ten used channels on a common conversion epoch. Verify channel-to-channel phase/skew and whether filter phase calibration or per-channel correction is required.
5. **Teensy interface:** account for every output bit and timing allowance in the real serial frame; verify SPI lane support, clock limits, DRDY/CONVST behavior, DMA feasibility, buffering and fault recovery on the Teensy 4.0.
6. **Power, reference and layout:** compare total analog/digital supply requirements, reference noise/drive, decoupling, thermal behavior, package/footprint, routing and analog return paths against one and two ADS131M08 devices.
7. **Economics and availability:** compare complete BOM, package, distributor stock/lead time and assembly cost at quantities 1/10/100. Retain the project's preference for fewer unique part types; do not claim cost savings from a headline IC price alone.

### Decision rule

Keep the Teensy 4.0 as the controller candidate. Advance the ADS9324 only to a documented electrical/performance comparison; do not change the current Rev A CAD or declare the one-chip architecture preferred until gates 1–7 have defensible results. If it passes signal-quality, simultaneity, latency, interface and power gates, one ADS9324 may be simpler than two ADS131M08 devices. If 16-bit effective performance or its front end is inadequate, retain the two-identical-ADS131M08 direction and test concurrent Teensy acquisition before considering an FPGA.

### References

- Texas Instruments, [ADS9324 product and datasheet](https://www.ti.com/product/ADS9324): 16-channel, 16-bit simultaneous-sampling SAR with configurable single-ended/differential inputs, per-channel PGA, selectable analog bandwidth and digital filtering.
- Texas Instruments, [ADS9324 datasheet](https://www.ti.com/lit/ds/symlink/ads9324.pdf): channel configuration, serial interface, filter and phase-calibration details.
- Texas Instruments, [ADS9308V8I product page](https://www.ti.com/product/ADS9308V8I): 16-channel 24-bit simultaneous SAR with eight current-sense and eight voltage-sense inputs.
- Texas Instruments, [ADS125P08 product page](https://www.ti.com/product/ADS125P08): multiplexed 8/16-input 24-bit delta-sigma converter; not simultaneous sampling across all channels.
- Texas Instruments, [ADS131M08 product page](https://www.ti.com/product/ADS131M08): current 8-channel, 24-bit simultaneous-sampling baseline.

## 11B. ADS9324 first-order noise and input-network simulation

The ADS9324 has been added to the existing ngspice simulation workflow in
`simulations/ngspice/ads9324/`. This is a research model alongside, not a
replacement for, the ADS131M08 model.

### Why 16-bit remains viable

At the current ADS131M08 operating point (32 kSPS, gain 1, OSR 128), TI's
SBAS950B Table 7-1 specifies 21.31 µV RMS typical input-referred noise. TI's
Table 7-2 reports 16.8 effective-resolution bits for that setting. The
24-bit output word therefore does not imply 24 noise-free bits at our chosen
data rate.

For the ADS9324, TI specifies 82 dB typical SNR in differential ±2.5 V,
low-bandwidth mode at a near-full-scale 1 kHz input and maximum throughput.
This corresponds to approximately 140.4 µV RMS equivalent input noise
at that range. The candidate operating point investigated here is 1 MSPS
followed by 32-sample block averaging, giving 31.25 kSPS and 15.5 µs
boxcar group delay. If the noise were independent and white, averaging 32
samples would reduce the estimated converter noise to approximately
24.8 µV RMS. For a common 1.2 V-peak comparison signal, this idealized
estimate is about 1.3 dB noisier than the ADS131M08 32 kSPS gain-1
reference. The ±5 V and ±6.25 V ranges estimate 27.9 µV and 34.9 µV RMS
after averaging respectively, so ±2.5 V is the best of these three ranges.
Even its ideal estimate is close enough to merit signal-corpus evaluation,
but it is not cleaner than the ADS131M08 under these assumptions.

**This is an optimistic calculation, not a guaranteed ADS9324 OSR=32 noise
specification.** TI does not publish a guaranteed OSR=32 SNR/noise figure in
the datasheet. The calculation assumes uncorrelated white noise and does not
prove that quantization, reference, PGA, or other correlated error terms
average down by √32. The comparison retains the ADS9324's ±2.5 V minimum differential range versus the ADS131M08's ±1.2 V gain-1 range; the common 1.2 V-peak signal assumption makes the input-range utilization difference explicit. The runner also reports the ±5 V and ±6.25 V alternatives.

### Simulated input loading and filter model

The ADS9324 input network runner uses ngspice with the datasheet's 1 MΩ input
resistance on each differential input pin, 10 pF input capacitance per pin,
and the existing Rev A external 1 µF / 1 MΩ / 1 kΩ-per-leg / 10 nF network.
It models the 25.5 kHz low-bandwidth internal analog LPF as a first-order
corner and the 32-sample block average as a boxcar frequency response. The
report includes response at 61.7, 329.6, 1k, 2k, 3k, 4k, 5k and 8kHz.

TI's ADS9324 product page lists an IBIS model, not an analog SPICE macromodel.
Therefore the ngspice simulation covers the external passive network and
documented input loading only; the converter noise and digital-filter
calculations are explicit Python models. Do not describe this as a transistor-
level ADS9324 simulation or as bench validation.

### Acceptance and next experiment

- The standard ngspice run must generate the ADS9324 input-network raw sweep,
  log, JSON report, and pass its numerical checks.
- Unit tests must check the 1 MSPS / 32 = 31.25 kSPS rate, boxcar response,
  15.5 µs group delay, and the distinction between ideal and guaranteed noise.
- Compare ADS9324 and ADS131M08 using identical calibrated input-voltage
  scenarios once the Hall sensor signal amplitude is bounded.
- Extend the deterministic pitch and temporal corpora with ADS9324-specific
  filter and noise paths; compare onset latency, pitch error, weak-signal
  detection, crosstalk, and upper-harmonic retention.
- Validate OSR-dependent noise on an ADS9324 evaluation board or obtain
  additional TI characterization before selecting the part.

**Preliminary result:** the ideal OSR=32 noise bound is promising enough to
continue. It is not sufficient to select ADS9324 or alter the Rev A CAD.
The dual-identical-ADS131M08 direction remains the fallback until the
signal-quality, timing, interface, power, and availability gates are closed.

## 11C. ADS9324 seven-string signal-corpus comparison

**Status:** historical first-pass floating-point comparison; superseded for ADC quantization, block-average implementation, and noise assumptions by section 11D below. The pitch/temporal figures in this section describe the earlier model only.

The candidate-specific paired model is implemented in signal_processing/ads9324_comparison.py. It reuses the deterministic raw seven-string pitch fixtures and causal temporal sequences, then sends the same source scenarios through the ADS131M08 and ADS9324 response models. CI generates 20 pitch fixture/candidate reports and 10 temporal fixture/candidate reports. The JSON artifact is ads9324-comparison.json in the ads9324-seven-string-comparison workflow artifact.

### Model configuration

- ADS131M08: existing Rev A analog corners and sinc³ OSR128 model, 32,000 samples/s, 46.5088 µs modeled group delay, 21.31 µV RMS output-referred noise estimate.
- ADS9324: 1 MSPS / 32 block-average equivalent response, 31,250 samples/s, 15.5 µs boxcar group delay, first-order 25.5 kHz internal LPF approximation, and 24.82 µV RMS ideal OSR32 white-noise estimate.
- Both candidates use the same source fixtures and normalized amplitude mapping. Stable pitch windows are held at 128 ms (4096 / 4000 samples); causal windows are held at 64 ms (2048 / 2000 samples), with an 8 ms hop.
- The ADS9324 boxcar response is applied as its equivalent frequency response to the existing 32 kS/s band-limited synthetic source, then sampled at 31.25 kS/s. This avoids falsely implying that interpolation creates source information above the corpus' 16 kHz Nyquist limit.

### Results from the passing CI artifact

| Stable pitch metric | ADS131M08 | ADS9324 |
|---|---:|---:|
| YIN median of fixture median absolute errors | 1.480 cents | 1.468 cents |
| YIN worst fixture 95th-percentile absolute error | 6.621 cents | 6.623 cents |
| YIN octave-error frames | 0 / 48 | 0 / 48 |
| Harmonic-summation median of fixture medians | 17.748 cents | 11.507 cents |
| Harmonic-summation worst fixture 95th-percentile error | 20.085 cents | 26.749 cents |
| Harmonic-summation octave-error frames | 0 / 48 | 0 / 48 |

The YIN results are effectively tied. Harmonic summation has a lower median fixture error on ADS9324 but a worse worst-fixture tail; this is not a consistent enough improvement to select the candidate. The pitch metrics are small deterministic fixture counts, not a population estimate.

| Causal temporal scenario | Metric | ADS131M08 | ADS9324 |
|---|---|---:|---:|
| Open low B | Median onset delay | 12.047 ms | 12.016 ms |
| Open low B | Median release delay | 60.047 ms | 60.015 ms |
| Open low B | Missed / false active frames | 1.33% / 6.25% | 1.33% / 6.25% |
| Low B → E2 transition | False-active frame rate | 19.70% | 19.70% |
| Seven-string chord | Missed / false active frames | 1.87% / 7.86% | 1.87% / 7.86% |
| Adjacent-channel crosstalk | Missed / false active frames | 1.87% / 7.50% | 1.87% / 7.50% |
| Noise-only negative control | False-active frame rate | 0% | 0% |

The modeled ADS9324 onset/release times are about 0.032 ms earlier, essentially the 31.0 µs difference between the two modeled ADC group delays. The detector still waits on the same 8 ms hop and two/three-frame confirmation policy; this is not a meaningful system-latency improvement. The transition fixture's 19.70% false-active frame rate is unchanged and remains a detector limitation.

### Interpretation and limitations

**Result:** under this model, ADS9324 preserves the current YIN pitch accuracy and temporal activity metrics. It does not demonstrate a material pitch or transient advantage over ADS131M08. It remains a viable candidate for further electrical/interface evaluation, not a selected replacement.

This comparison is intentionally not a complete ADC validation:
- The ADS9324 internal analog filter is approximated as a first-order 25.5 kHz pole; no analog converter macromodel is available in this workflow.
- The 24.82 µV RMS ADS9324 noise is the optimistic ideal independent-white-noise OSR32 estimate, not a guaranteed or measured result. Correlated noise, quantization behavior, reference noise, and device variation may be worse.
- Noise is injected using a 1.2 V-peak normalized source mapping. Actual DRV5055A2 output amplitudes, source impedances, Hall/magnet transfer, pickup mechanics, and witness-coil levels remain unmeasured.
- The ADS9324 1 MΩ input loading was studied separately in the ngspice input network simulation; its effect is not folded into this waveform comparison.
- The source fixtures are synthetic and band-limited at the existing 32 kS/s source cadence. They do not validate content above 16 kHz, real string transients, or physical sensor noise.
- Host calculations do not validate ADS9324 serial transport, Teensy DMA, conversion timing, channel simultaneity, or MCU CPU headroom.

### Decision

Do not change Rev A CAD, firmware, or the accepted ADS131M08 baseline based on this result. The next ADS9324 gates remain input compatibility using bounded real sensor levels, converter-noise characterization on an evaluation board or TI data, exact interface/clock/DRDY review, and Teensy transport validation. The dual-identical-ADS131M08 direction remains the fallback if ADS9324 fails those gates.


## 11D. ADS9324 bit-accurate SAR and block-average refinement

The first ADS9324 corpus pass applied the 32-sample boxcar as an equivalent floating-point transfer function and injected an idealized output-noise estimate. This follow-up replaces that approximation with a conversion-code model and runs both supported output-word widths through the same seven-string fixtures.

### Datasheet facts used

TI's ADS9324 datasheet (SBASB22, December 2025) specifies:

- A 16-bit simultaneous SAR conversion at up to 1 MSPS per channel.
- A block-average filter with OSR=32 and a maximum output rate of 31.25 kSPS.
- Typical SNR of 87.5 dB without averaging and 96.7 dB at OSR=32 in the ±5 V range (Table 7-8). The table does not state the selected DOUT_LENGTH; both 16-bit and 24-bit interpretations are modeled as separate noise-calibration scenarios.
- A selectable 16-bit or 24-bit ADC data output length (GEN_CFG3.DOUT_LENGTH). With oversampling disabled, the 16-bit conversion result occupies the most-significant 16 bits of the 24-bit data packet and the low eight bits are zero.
- A typical 6.2 µs phase delay for the low-bandwidth analog input filter.

References: [ADS9324 datasheet, digital filter](https://www.ti.com/lit/ds/symlink/ads9324.pdf#page=35), [SNR vs OSR table](https://www.ti.com/lit/ds/symlink/ads9324.pdf#page=36), [low-bandwidth phase delay](https://www.ti.com/lit/ds/symlink/ads9324.pdf#page=7), and [data interface and output length](https://www.ti.com/lit/ds/symlink/ads9324.pdf#page=42).

### Refined model

The model now performs the following operations for ADS9324:

1. Apply the existing Rev A high-pass / external low-pass network and the first-order 25.5 kHz internal analog LPF approximation to the shared 32 kS/s band-limited source.
2. Interpolate that source onto a 1 MSPS conversion-time grid. This supplies sample values for the SAR model but does not create physical source bandwidth above the original 16 kHz Nyquist limit.
3. Convert each sample to a saturating signed 16-bit two's-complement SAR code using nearest-even rounding as an explicit quantizer tie convention.
4. Add two stochastic noise components: independent per-conversion Gaussian noise and a per-block correlated Gaussian residual held constant across each 32-conversion group. Their levels are fitted to both published typical SNR points at ±5 V: 87.5 dB without averaging and 96.7 dB at OSR32. A pure-white model would predict a 15.05 dB improvement, while TI's table shows 9.2 dB; the correlated residual prevents the model from claiming the full ideal square-root-of-32 improvement. Because Table 7-8 does not identify DOUT_LENGTH, both interpretations are modeled:
   - If the SNR table used 16-bit output, the model predicts approximately 51.7 µV RMS for 16-bit output and 28.2 µV RMS for 24-bit output.
   - If the SNR table used 24-bit output, the model predicts approximately 67.5 µV RMS for 16-bit output and 51.7 µV RMS for 24-bit output.
   These are fitted model scenarios, not measured noise values or claims about TI's internal noise mechanisms.
5. Sum each non-overlapping group of 32 integer conversion codes and encode both supported data-length choices:
   - **16-bit output:** select the most-significant 16 bits of the averaged fixed-point result, discarding fractional-average bits. In the signed two's-complement model this is an arithmetic right shift, not nearest-integer rounding.
   - **24-bit output:** preserve the five fractional SAR-code bits available from a 32-sample average. The model scales the 32-code sum by eight (sum(codes) × 8) into the signed 24-bit word. This yields a 21-bit effective averaged code representation, not a 24-bit SAR converter.

The 24-bit fractional alignment is an explicit interpretation of the datasheet's 16-/24-bit output modes and its statement that the low eight output bits are zero when oversampling is disabled. The datasheet does not spell out the exact fractional accumulator alignment in the prose. Confirm this interpretation against ADS9324EVM captures or directly with TI before using it as a hardware-interface contract.

ADS131M08 now also receives explicit signed 24-bit two's-complement quantization after its existing Rev A + sinc³ path and 21.31 µV RMS noise injection. This quantization step is much finer than the modeled noise but removes the previous asymmetry where both ADC paths were represented only as floating-point samples.

The ADS9324 timing model now reports the 15.5 µs OSR32 boxcar group delay plus the 6.2 µs typical low-bandwidth analog-filter phase delay, for 21.7 µs total modeled delay. The first-order analog LPF approximation remains a model limitation; the 6.2 µs figure is a datasheet typical phase-delay value, not a complete frequency-dependent analog phase characterization.

### Comparison outputs and acceptance

CI now runs three paired paths over the same fixtures:

- ADS131M08 with explicit 24-bit output quantization.
- ADS9324 with 16-bit output data length.
- ADS9324 with 24-bit output data length and fractional average bits retained.

The report contains 50 pitch fixture/candidate rows and 25 causal temporal fixture/candidate rows: ADS131M08 plus four ADS9324 combinations (16-/24-bit output crossed with the two possible SNR-table output-width assumptions). Unit tests cover signed-code saturation, output scaling, fractional-code retention, 16-bit fractional loss, signed high-word extraction, invalid partial blocks, and consistency of the calibrated noise budget. A deterministic 128,000-sample 1 kHz full-scale simulation through the integer quantizer and OSR32 accumulator reproduces 87.53 dB at OSR1 and 96.48 dB (16-bit output assumption) / 96.78 dB (24-bit output assumption) at OSR32, within 0.3 dB of the two TI typical SNR points. This verifies the model implementation against its fitted targets; it is not an ADC measurement.

### Results from the passing ADS9324 comparison artifact

The CI artifact completed with 50 pitch fixture/candidate rows and 25 temporal fixture/candidate rows. It compared ADS131M08 against all four ADS9324 combinations: 16-/24-bit output crossed with the two possible interpretations of the SNR table's unspecified DOUT_LENGTH.

| Stable pitch metric | ADS131M08 | ADS9324 (all four combinations) |
|---|---:|---:|
| YIN median of fixture median absolute errors | 1.482 cents | 1.480 cents |
| YIN worst fixture p95 | 6.621 cents | 6.624 cents |
| YIN octave errors | 0 / 48 | 0 / 48 |
| Harmonic-summation median of fixture medians | 17.748 cents | 11.505 cents |
| Harmonic-summation worst fixture p95 | 20.085 cents | 26.749 cents |
| Harmonic-summation octave errors | 0 / 48 | 0 / 48 |

The four ADS9324 noise/output-width combinations are effectively tied on this corpus: their YIN median errors span only 1.48015–1.48032 cents, and their harmonic-summation medians span 11.50532–11.50544 cents. YIN remains effectively tied with ADS131M08. Harmonic summation has a lower median error on ADS9324 but a worse worst-fixture tail, so it does not provide a consistent candidate advantage.

| Causal temporal scenario | Metric | ADS131M08 | ADS9324 (all four combinations) |
|---|---|---:|---:|
| Open low B | Median onset / release delay | 12.047 / 60.047 ms | 12.022 / 60.022 ms |
| Open low B | Missed / false active frames | 1.33% / 6.25% | 1.33% / 6.25% |
| Low B → E2 transition | False-active frame rate | 19.70% | 19.70% |
| Seven-string chord | Missed / false active frames | 1.87% / 7.86% | 1.87% / 7.86% |
| Adjacent-channel crosstalk | Missed / false active frames | 1.87% / 7.50% | 1.87% / 7.50% |
| Noise-only negative control | False-active frame rate | 0% | 0% |

All four ADS9324 scenarios have identical missed/false temporal activity metrics. ADS9324 decisions are about 0.025 ms earlier than ADS131M08 after accounting for the 21.7 µs modeled boxcar-plus-analog delay. This is not a material system-latency improvement; the shared 8 ms hop and confirmation logic dominate. The detector's transition false-active limitation remains unchanged.

The fitted noise scenarios predict:
- If Table 7-8 used 16-bit output: 51.7 µV RMS (16-bit output) and 28.2 µV RMS (24-bit output).
- If Table 7-8 used 24-bit output: 67.5 µV RMS (16-bit output) and 51.7 µV RMS (24-bit output).

A deterministic 128,000-sample 1 kHz full-scale simulation through the integer quantizer and OSR32 accumulator reproduces 87.53 dB at OSR1 and 96.48 dB (16-bit output assumption) / 96.78 dB (24-bit output assumption) at OSR32, within 0.3 dB of the two TI typical SNR points. This verifies the fitted model implementation; it is not an ADC measurement.

### Evidence boundary

This remains a synthetic comparative model. The ADS9324 noise model is fitted to TI's typical OSR1 and OSR32 SNR table points at ±5 V under both possible DOUT_LENGTH interpretations because TI does not specify the output width in Table 7-8. It does not prove the same noise on an arbitrary device, temperature, channel, input amplitude, source impedance, or PCB. The current synthetic input is 1.2 V peak, only 24% of the ±5 V range; the ±2.5 V range may use the available range better, but the same OSR32 SNR table is not published for that range. The comparison uses the ±5 V range because that is the published OSR32 SNR table condition, while the synthetic sensor waveform is scaled to a 1.2 V peak. Actual DRV5055A levels and the resulting range utilization remain unmeasured.

The source fixtures remain band-limited at 32 kS/s, and the internal analog filter remains first-order approximated. The ADS9324's 1 MΩ input loading is studied separately in the ngspice network model and is not folded into this waveform comparison. No ADS9324 EVM capture, physical conversion, Teensy serial transport, DMA timing, or target CPU measurement is claimed.

**Decision:** this refinement improves the fidelity of the numerical comparison but does not select ADS9324 or authorize CAD/firmware changes. Keep the accepted Rev A ADS131M08 hardware baseline and placements unchanged until input compatibility, EVM noise/word-format behavior, serial-interface timing, and Teensy transport are independently validated.

## 12. References

- Texas Instruments, [ADS131M08 product page and datasheet](https://www.ti.com/product/ADS131M08): 8-channel simultaneous-sampling 24-bit ADC, 32 kSPS maximum.
- Texas Instruments, [ADS131M08 datasheet, multiple-device configuration](https://www.ti.com/lit/ds/symlink/ads131m08.pdf): common CLKIN and simultaneous SYNC/RESET alignment, independent chip selects, shared SPI option, and DRDY behavior.
- Lattice Semiconductor, [ECP5 family overview and datasheet](https://www.latticesemi.com/en/Products/FPGAandCPLD/ECP5): LUT, embedded memory, DSP multiplier, I/O, and configuration resources.
- PJRC, [Teensy technical specifications](https://www.pjrc.com/teensy/techspecs.html): Teensy 4.0 processor, RAM, SPI, DMA, and USB capabilities.
- Project [Design Note 006](006-power-and-acquisition-budget.md): existing ADS131M08 frame, SPI, filter-delay, and Teensy acquisition budget.
- Project [Design Note 016](016-nine-sensor-ambient-reference.md): nine-sensor geometry, AIN7/witness role, and proposed second-identical-ADC partition.

---

**Study conclusion:** retain the Teensy 4.0 pending measurement. Evaluate the ADS9324 as a single-chip, 16-channel alternative before committing to two ADS131M08 devices; its simultaneous 16-channel topology is promising, but its 16-bit SAR signal quality and integrated front end must pass the documented gates. If it does not, the two-identical-ADS131M08 partition remains the fallback, with concurrent Teensy acquisition as the first hardware experiment. An FPGA is a conditional fallback for a demonstrated bottleneck, not the default cost-reduction path.
