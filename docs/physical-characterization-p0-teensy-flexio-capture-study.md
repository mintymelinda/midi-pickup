# P0 — Teensy 4.0 Four-Lane Capture Feasibility Study

**Status:** Preliminary source-level feasibility assessment; no firmware prototype, hardware implementation, target timing result or controller architecture selection is claimed.  
**Review baseline:** PR #148 handoff branch, based on `main` commit `cb6b808`.  
**Purpose:** Determine whether the Teensy 4.0 baseline has a plausible hardware-assisted path for receiving the ADS9324's four simultaneous conversion-data lanes.

## 1. Finding

The i.MX RT1062 inside the Teensy 4.0 has a credible **FlexIO1 parallel-receive candidate** for the Stage 1 ADS9324 D7:D4 four-lane output. The relevant pin-mux table maps four consecutive FlexIO1 data signals to Teensy pins 2, 3, 4 and 33, and maps FlexIO1_D08 to pin 5. The RT1060 reference manual also assigns FlexIO1 DMA request sources in the DMAMUX.

This is enough to reject the claim that the Teensy 4.0 has no conceivable four-lane capture path. It is **not** enough to conclude that the design meets 96 kSPS, ADS9324 timing, USB-MIDI concurrency or sustained DMA requirements. No FlexIO driver or prototype is implemented in this study.

The current repository firmware remains a separate ADS131M08/SPI0 implementation. This assessment does not silently migrate or reinterpret that firmware.

## 2. ADC wire-rate requirement

The Stage 1 electrical interface contract describes sixteen simultaneous ADC channels and four data lanes D7:D4. For the current 96 kSPS cadence candidate:

| ADS9324 output length | SCLK cycles per 16-channel frame | Data-only SCLK lower bound | 32-bit packed words per frame across four lanes* | Approx. four-lane DMA payload* |
|---|---:|---:|---:|---:|
| 16-bit | 64 | 6.144 MHz | 8 | 3.072 MB/s |
| 24-bit | 96 | 9.216 MHz | 12 | 4.608 MB/s |

*Planning arithmetic only: one four-bit sample (one bit from each lane) is accumulated per SCLK into a 32-bit parallel shifter word, giving eight SCLK edges per word. The exact shifter configuration, FIFO/DMA packing and frame-finalization scheme must be implemented and verified. The MB/s figures count one 32-bit packed word per eight captured SCLK cycles; they do not represent a tested bus or RAM benchmark.

For the 24-bit serial format, the lower bound is 96 SCLK cycles per frame × 96,000 frames per second = 9,216,000 SCLK cycles per second (9.216 MHz). This is a payload-only lower bound. It leaves no margin for DRDY/CS timing, setup/hold, inter-frame gaps, timer quantization or scheduling, so an implemented SCLK must be faster while remaining within the ADC's electrical limits.

The Stage 1 contract keeps DOUT_LENGTH=16 versus 24 and the safe receiving edge/SCLK selection open. These must be resolved against the current TI datasheet revision and exact ADC configuration before firmware constants are frozen.

## 3. ADC output length and oversampling are coupled decisions

TI's ADS9324 datasheet (SBASB22, December 2025), §7.3.14, states that with oversampling disabled the 16-bit conversion result is sent MSB-first in a 24-bit packet with the final eight bits zero. Therefore a 24-bit packet must not be assumed to contain 24 meaningful conversion bits in the no-oversampling configuration.

For four data lanes and sixteen reported channels:

| Wire output format | SCLK beats per frame | Payload-only SCLK at 96 kframes/s | 32-bit packed bytes per frame |
|---|---:|---:|---:|
| 16-bit | 64 | 6.144 MHz | 32 bytes |
| 24-bit | 96 | 9.216 MHz | 48 bytes |

When oversampling is enabled, the ADC's optional block-averaging filter trades output rate for noise/dynamic-range improvement. TI Table 7-8 gives these examples for the ±5 V range:

| Block-averaging OSR | SNR (datasheet) | Maximum output data rate | Compatible with a 96 kSPS output target? |
|---:|---:|---:|---|
| 1 / no averaging | 87.5 dB | 1 MSPS | Yes |
| 2 | 89.5 dB | 500 kSPS | Yes |
| 4 | 91.2 dB | 250 kSPS | Yes |
| 8 | 92.7 dB | 125 kSPS | Yes, subject to full conversion/readout timing |
| 16 | 94.0 dB | 62.5 kSPS | No |
| 32 | 96.7 dB | 31.25 kSPS | No |
| 64 | 99.1 dB | 15.625 kSPS | No |
| 128 | 101.6 dB | 7.8125 kSPS | No |

At the proposed 96 kSPS output cadence, OSR 8 is the largest listed block-average ratio that clears the nominal output-rate target; OSR 16 and above do not. This is only a datasheet rate comparison. The selected OSR, external/internal oversampling clock mode, effective CONVST cadence, digital-filter response/group delay, data-valid timing and actual output behavior must all be reconciled with the MIDI note-on/pitch-window budget.

This means the FlexIO receive implementation must not freeze a 16- or 24-bit frame size in advance of the ADC filter decision. In the no-OSR case, 16-bit output is the lower-payload candidate; a 24-bit packet carries eight zero pad bits. With block averaging enabled, confirm the meaning and placement of the 24-bit output bits for the exact chosen mode and whether their added value justifies the 50% longer four-lane readout. Do not infer additional effective resolution from the DOUT_LENGTH setting alone.

**Open configuration gate:** no DOUT_LENGTH, OSR, digital filter, CONVST rate or corresponding FlexIO frame/buffer format is selected by this study. Freeze them only after synthetic/system-level noise and latency needs are compared with TI's exact register configuration and a measured target timing budget.

Source: Texas Instruments, [ADS9324 datasheet SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), §7.3.11.2, Table 7-8, §7.3.14 and Table 8-8.

## 4. Candidate FlexIO1 pin and peripheral map

NXP's i.MX RT1060 reference manual, Table 10-1, assigns the following Teensy 4.0 pins:

| FlexIO signal | Teensy 4.0 pin | Candidate function | Physical / mux consideration |
|---|---:|---|---|
| FLEXIO1_D04 | 2 | Four-lane data input bit 0 | ALT4 FlexIO1 |
| FLEXIO1_D05 | 3 | Four-lane data input bit 1 | ALT4 FlexIO1 |
| FLEXIO1_D06 | 4 | Four-lane data input bit 2 | ALT4 FlexIO1 |
| FLEXIO1_D07 | 33 | Four-lane data input bit 3 | ALT4 FlexIO1; pin 33 is an underside pad |
| FLEXIO1_D08 | 5 | Candidate timer-output SCLK | ALT4 FlexIO1; timer output routing/configuration remains untested |

The four data signals are consecutive FlexIO1 pin indices D04–D07, which matches the consecutive-pin requirement described in NXP's FlexIO parallel-receive application note. D08 is the next FlexIO1 pin and is a candidate output for the timer-generated shift clock. The board-level lane order can be routed to match the ADS9324 D7:D4 outputs, but the bit permutation and sampled edge must be captured in the eventual firmware contract.

**Primary trade-off:** pin 33 is not part of the standard outside-edge header row; it is an underside pad. A carrier/adapter must provide a reliable connection and strain relief. The selected pins must also be reviewed against every controller signal, USB/MIDI support requirement, debug/test access and any final carrier restrictions. No existing obsolete controller-board pin assignment is presumed to carry over.

## 5. Why FlexIO is a plausible capture engine

The NXP FlexIO architecture provides programmable shifters and timers. NXP AN12686 demonstrates parallel receive, selectable input pin groups, programmable shifting edges, timer-driven interface clocks and DMA movement from FlexIO shifter buffers into RAM. Its example is not a Teensy 4.0 design; use it for the peripheral programming model, and use the RT1060 reference manual for actual RT1062 pin mux, clocks and DMA request routing.

The RT1060 reference manual's Table 4-3 lists FlexIO1 DMA request sources on DMAMUX channel 0. In principle, a receive implementation can configure a parallel-width-four shifter path, use a FlexIO timer as the shift-clock source, and transfer completed shifter data to a bounded RAM buffer using DMA. The implementation must prove that all four lanes remain aligned and that a complete sixteen-channel ADC frame is delimited, labelled and published atomically.

**FlexIO1 clock and bounded SCLK-burst candidate:** NXP AN12240 says FlexIO1/FlexIO2 are clocked from `ipg_clk_root`, limited to **120 MHz**, while FlexIO3 uses a separate faster AHB clock. The RT1060 reference manual's SPI-master example (Table 50-9) uses the FlexIO dual 8-bit baud/bit timer to generate a clock on a selected output pin, start from an internal trigger, and stop at a programmed compare. It states a maximum baud rate of FlexIO clock ÷ 4 because of input synchronization. Table 50-9 demonstrates a finite 32-clock burst using `TIMCMP=0x0000_3F01`, with `TIMCMP[15:8] = (cycle count × 2) − 1` and `TIMCMP[7:0] = (baud divider ÷ 2) − 1`. This timer is usable as a *candidate pattern* for a bounded four-lane readout, although the reference example itself uses serial TX/RX shifters.

A source-level Teensy FlexIO library (`KurtE/FlexIO_t4`, `FlexIOHandler::setClock()`) selects PLL3 USB at 480 MHz with pre-/post-dividers. A 120 MHz FlexIO1 root is therefore an exactly divisible 480/4 candidate, subject to clock-tree ownership and target verification. At 120 MHz, the timer's even baud-divider value **10** (TIMCMP[7:0] = 10/2 − 1 = `0x04`) yields **12 MHz SCLK**. Table 50-9 gives TIMCMP[15:8] = (number of SCLK cycles × 2) − 1, so the corresponding arithmetic candidates are `TIMCMP=0x7F04` for a 64-cycle 16-bit frame and `TIMCMP=0xBF04` for a 96-cycle 24-bit frame. These values extrapolate the manual's timer formula; they are not tested FlexIO1 register settings for the proposed receive chain.

The existing [ADS9324 startup/sample-alignment timing study](stage3-ads9324-startup-sample-alignment.md) calculates the **no-block-averaging** 24-bit frame minimum at 10.528 MHz including 48 ns CS overhead. The 12 MHz burst calculation therefore does not prove that OSR 8 or another averaged mode has adequate conversion latency or effective sample rate. At 12 MHz, transfer time is 8.048 µs in the 9.1667 µs readout window, leaving **1.119 µs** for the remaining system timing. For a first-order opposite-edge input check, 17 ns maximum TI SCLK-to-data-valid plus 1.5 × 8.333 ns maximum FlexIO synchronization is 29.5 ns, against a 41.667 ns half-period at 12 MHz; the remaining 12.167 ns is before board skew, pin thresholds, jitter and uncertainty. This is a candidate for a detailed timing worksheet, not timing closure or proof that the selected sample edge is correct.

**Unresolved timer trigger:** Table 50-9 starts its timer from a shifter-status flag. In this proposed path SHIFTER0 is also a member of the receive chain, so the actual frame-start trigger must be designed deliberately (for example, a separately conditioned DRDY/CONVST trigger or a tested software/internal trigger). Do not copy the Table 50-9 trigger field unchanged. The selected FlexIO clock root, pin output mux, timer polarity/phase, compare semantics, start trigger and stop/re-arm sequence all require target loopback proof.

**RT1062 shifter-topology constraint (target-specific):** The i.MX RT1060 Processor Reference Manual Rev. 3, §50.3.3.1, explicitly restricts direct parallel sampling from pins (`SHIFTCFG[INSRC]=0`) to **SHIFTER3 or SHIFTER7**. Other shifters support parallel shifting only when fed from the adjacent higher-order shifter (`INSRC=1`). For the proposed FlexIO1 data pins FXIO_D[7:4], the most useful full-chain candidate is **SHIFTER7** as the direct pin receiver (`INSRC=0`, `PWIDTH=3` for four-bit shifts, `PINSEL=4`). Configure SHIFTER6 down through SHIFTER0 as adjacent higher-order input stages (`INSRC=1`), subject to proving the exact shift/concatenation order and shared-timer behavior. Starting from SHIFTER7 is the candidate that can use all eight shifters in one descending chain; SHIFTER3 alone can only feed the lower-numbered portion of that chain.

With eight 32-bit shifters and four bits captured per SCLK, one complete shifter bank represents 8 × 32 / 4 = **64 SCLK beats**, or **32 bytes**. That exactly covers the ADS9324 16-bit-format frame's 64 SCLK cycles. The 24-bit-format frame is 96 cycles (48 bytes): it needs one complete 32-byte bank plus a remaining 16-byte partial bank, or another explicitly proven double-buffer arrangement. The partial-frame flush, DMA completion count, timer re-arm, and no-gap behavior must be demonstrated; these byte/beat counts are arithmetic, not a validated driver configuration.

A pin group and DMA request alone do not prove that the chosen shifter chain is valid.

**RT1062 input-synchronizer timing constraint:** §50.3.3.2 states that an external FlexIO pin input is synchronized to the FlexIO functional clock before use and incurs **0.5–1.5 FlexIO clock cycles** of latency; the manual identifies 1.5 cycles as the maximum setup-time requirement. The actual FlexIO functional-clock frequency must be selected and this synchronizer behavior included in the ADS9324 receiver-pin timing budget alongside data-valid, previous-data-valid, sample edge and board delay. Do not treat the output SCLK frequency alone as proof of input timing margin.

NXP AN12686 remains useful for general shifter/timer/DMA programming patterns, but its implemented camera example targets i.MX RT1010 rather than RT1062. The RT1060 reference manual, not the RT1010 example configuration, is authoritative for this candidate.

**DMA event topology constraint:** RT1060 RM §50.3.8 Table 50-4 permits each Shifter Status Flag (SSF) to generate a DMA request, and §50.6.1.12 provides one `SHIFTSDEN` enable bit per shifter. Table 4-3 places the FlexIO1 DMA request sources in the DMAMUX channel-0 OR group. The prototype must map the enabled SSFs to the available request path and prove that all required SHIFTBUF words are drained exactly once, including simultaneous/overlapping status flags and the 24-bit frame's final partial bank. Do not assume that eight per-shifter enable bits imply eight independent eDMA channels or that a single status interrupt is equivalent to a completed frame.

This proposal deliberately does not prescribe a finished shifter count or DMA descriptor arrangement. That depends on the selected ADS9324 output length, the FlexIO receive/shift semantics, DMA request aggregation, buffer packing and the required frame boundary. The DMA request table is not evidence that a particular four-lane descriptor chain has already been written or tested.

## 6. Secondary pin group and alternatives

The RT1060 pin-mux table also maps FLEXIO2_D00–D03 to Teensy pins 10, 12, 11 and 13, and Table 4-3 lists FlexIO2 DMA request sources on DMAMUX channel 1. This is a possible data-pin group, but its pins overlap the old firmware's SPI0 pins 10–13. The old SPI implementation is not the Stage 1 interface and its obsolete design notes are not binding; nevertheless this option needs an explicit pin and SCLK-generation plan.

On the standard Teensy 4.0 pinout, FLEXIO2_D04–D07 are mapped to MicroMod-only pins 40–43, not exposed as ordinary Teensy 4.0 pins. Therefore the FlexIO2 group does not offer the same simple adjacent data-plus-D08 clock arrangement on the Teensy 4.0 module.

FlexIO3 pin-mux functions appear in the RT1060 pin-mux/interrupt documentation, but the reference manual's Table 4-3 DMA request list does not list a FlexIO3 DMA request. This study does not claim a DMA-backed FlexIO3 alternative. Do not infer DMA support for a peripheral instance solely from the presence of pin-mux functions or an interrupt vector.

## 7. Existing Teensy FlexIO DMA implementation precedent

A public Teensy 4 FlexIO implementation note by @miciwan describes four-bit parallel receive on i.MX RT1060, with parallel input shifters chained to adjacent shifters as additional FIFO stages. The example configures the DMA source at the first SHIFTBUF register and transfers a contiguous block of eight 32-bit SHIFTBUF words (32 bytes) using one eDMA TCD. It enables a single shifter-status DMA source with `SHIFTSDEN |= 1 << 0`, explaining that the synchronized shifters move together. The author reports testing the parallel capture at 25 MHz; they also note signal-integrity/grounding problems in their 50 MHz experiment.

This is a useful implementation precedent for the **one-DMA-request / contiguous eight-word buffer-drain** pattern. It supports the idea that a status flag from the end of a synchronized shifter group can signal readiness for an entire SHIFTBUF0–7 block, instead of enabling eight separate DMA request sources. It does not validate the proposed FlexIO1 pin group, the ADS9324 master-generated SCLK, our SHIFTER7→6…0 chain configuration, or the exact 64-beat frame boundary. The example uses FlexIO2, different pin assignments, multiple parallel/serial input groups and an external clock/data-valid arrangement.

For this candidate, **SHIFTSDEN bit 0 as the sole DMA request source** is a plausible starting experiment only if the configured SHIFTER0 status flag is proven to assert after all eight buffer words contain the corresponding same-frame data. The loopback prototype must verify FIFO ordering, stale-word exclusion, exact request cadence and one-shot/continuous TCD behavior. Do not enable all eight SSFs reflexively: the DMAMUX combines FlexIO1 requests into an OR group, so simultaneous/per-shifter request behavior must be demonstrated rather than treated as eight independently routed DMA channels.

Source: [TeensyUser FlexIO implementation note](https://github-wiki-see.page/m/TeensyUser/doc/wiki/FLEXIO), especially the receive setup and DMA transfer sections. This is a community implementation record, not an NXP/TI specification.

## 8. Work required to turn the candidate into evidence

1. Configure FlexIO1 clock root and measure its actual rate; prototype the dual 8-bit timer in bounded-burst mode using the candidate 120 MHz root / divider-10 / 12 MHz SCLK and 64- or 96-cycle compare arithmetic. Select and test a real frame-start trigger and output pin mux before connecting an ADC. Implement a minimal four-input loopback receive path with deterministic frame termination.
2. Prove the RT1062 shifter/timer configuration using SHIFTER7 as the candidate direct parallel pin input (`INSRC=0`, `PWIDTH=3`, `PINSEL=4`), with SHIFTER6–0 as adjacent higher-order input stages (`INSRC=1`); verify shift direction, lane ordering, per-shifter SSF/SHIFTSDEN configuration, DMAMUX request coalescing, DMA bank/partial flush behavior and timer re-arm using loopback patterns before connecting an ADC.
3. Select the ADC block-average OSR, external/internal oversampling clock and DOUT_LENGTH only after confirming 96 kSPS output compatibility and the required noise/latency target. The no-OSR 24-bit packet carries a 16-bit result plus eight zeros. Calculate the complete timing budget from the current TI datasheet, including CONVST, DRDY, CS, SCLK, lane data-valid, previous-data-valid and the RT1062's 0.5–1.5 FlexIO-clock input synchronizer constraints at the MCU pins. Then add an ADS9324-specific frame parser that validates all sixteen channel identities, selected output length, lane order, frame boundaries, diagnostics and timestamps; reject an incomplete or misaligned frame as a whole.
4. Allocate the remaining ADC control/readback pins (CONVST, DRDY, CS_N, SDI, SDOUT, RESET and any required diagnostics), and audit mux conflicts, board loading, pin-33 access, signal integrity and 3.3 V digital compatibility.
5. Use aligned, DMA-accessible buffers and explicit cache-coherency handling. First test the single-SSF/contiguous-eight-SHIFTBUF DMA pattern (candidate `SHIFTSDEN = 1 << 0`) against loopback data and prove that SHIFTER0 status occurs only after the whole frame bank is ready; measure buffer turnover, DMA contention, interrupt latency, dropped frames and sustained memory bandwidth.
6. Run at 96 kSPS with the real ADC or a traceable four-lane hardware stimulus while USB MIDI, per-string DSP and diagnostic telemetry are active. Capture scope/logic-analyzer traces at the ADC pins and MCU pins, and identify the firmware build and hardware revision in every record.
7. Independently review the captures and update the Stage 1 interface, P0 measurement matrix and P4d acceptance record only from reproducible target evidence.

## 9. Disposition

- **ADC data format:** The no-oversampling 24-bit packet carries a 16-bit result plus eight trailing zero bits; the 16-bit output format reduces the readout from 96 to 64 SCLK beats per 16-channel frame. OSR 8 is the largest listed block-average ratio compatible with the nominal 96 kSPS target by datasheet output-rate limit (125 kSPS); OSR 16 is below target (62.5 kSPS). No mode is selected.
- **Feasibility:** A plausible four-lane parallel receive path exists in the Teensy 4.0 pin/peripheral resources via FlexIO1.
- **Clock/timer candidate:** FlexIO1 at 120 MHz with dual 8-bit timer divider 10 yields a candidate 12 MHz SCLK; Table 50-9 timer compare arithmetic gives `0x7F04` (64 cycles) / `0xBF04` (96 cycles). Start trigger, pin mux, phase and exact receive-chain behavior are unimplemented and unverified.
- **Implementation:** Not implemented.
- **Timing:** Not demonstrated at 96 kSPS.
- **Electrical validation:** Not performed.
- **Architecture selection:** Not made. The Stage 1 ADS9324 candidate and existing ADS131M08 firmware remain distinct until the owner/reviewer approves one coherent acquisition architecture.
- **P0:** Remains **not accepted**. This study resolves none of the physical geometry, calibration, instrument, safety or independent-review gates and does not authorize experimental PCB placement/routing.

## 10. Source references

- Texas Instruments, [ADS9324 datasheet SBASB22](https://www.ti.com/lit/ds/symlink/ads9324.pdf), especially the serial interface, four-lane timing and output-format sections (including Figures 5-3 and 7-34, and Table 8-8).
- NXP, [i.MX RT1060 Processor Reference Manual, Rev. 3](https://www.pjrc.com/teensy/IMXRT1060RM_rev3.pdf), Table 4-3 (FlexIO DMA request routing), Table 10-1 (FlexIO pin mux), Table 50-4 and §50.6.1.12 (shifter-status DMA generation), §50.3.3.1 (parallel receive shifter restrictions), §50.3.3.2 (input synchronization), and Table 50-9 (bounded SPI-master timer/clock generation pattern).
- NXP, [AN12240 — Enhanced Features in i.MX RT1060](https://www.nxp.com/docs/en/application-note/AN12240.pdf), §3.4.3 and Table 5 (FlexIO1/FlexIO2 use the IPG clock root and are limited to 120 MHz).
- [KurtE/FlexIO_t4](https://github.com/KurtE/FlexIO_t4), `FlexIOHandler::setClock()` and `computeClockRate()`, for a Teensy 4 source-level PLL/divider configuration precedent; not a firmware implementation or a target timing result.
- NXP, [AN12686 — Using FlexIO to emulate Parallel Camera Interface on i.MX RT](https://www.nxp.com/docs/en/application-note/AN12686.pdf), for general FlexIO shifter, timer, parallel receive and DMA configuration patterns. Its example target is not the Teensy 4.0; RT1062 assignments must come from the reference manual.
- @miciwan, [Teensy 4 FlexIO implementation note](https://github-wiki-see.page/m/TeensyUser/doc/wiki/FLEXIO), community implementation of four-bit parallel receive, shifter-chain buffering and contiguous DMA transfer of eight SHIFTBUF words. Different pins/clock/data-valid configuration; precedent only.
- PJRC, [Teensy 4.0 pinout](https://www.pjrc.com/teensy/pinout.html), for board-level access to the selected pins.
