# P0 — Firmware and Channel-Map Reconciliation

**Status:** The ADS9324 experimental acquisition architecture is owner-approved (PR #150, merge `40bd97c`); the ADS9324 firmware, frame parser and native channel-map implementation are not yet present or verified.  
**Review baseline:** `main` merge commit `d88af7b` (PR #146).  
**Merged validation:** PR #147 merged to `main` as `cb6b808`; exact-head [run #1020](https://github.com/mintymelinda/midi-pickup/actions/runs/47475416732) and post-merge `main` [run #1021](https://github.com/mintymelinda/midi-pickup/actions/runs/47475424921) both passed all 88 workflow steps.  
**Scope:** Source/document inspection only. No firmware implementation, hardware change, physical acquisition or architecture selection is made here.

## 1. Finding

The repository currently contains two different ADC/acquisition contracts:

- The Stage 1 electrical candidate is an **ADS9324** 16-channel interface with nine independent Hall observations on AIN1–AIN9 and the Hall sensor-rail monitor on AIN10.
- The firmware currently configures an **ADS131M08** and decodes an eight-input frame as seven string observations plus one auxiliary observation.

These are not two naming schemes for the same interface. They have different converters, channel counts, frame formats, sample cadences and signal assignments. The Stage 1 field-map-to-AIN permutation is internally consistent with the Stage 1 logical contract, but it cannot be validated against the current firmware implementation.

Do not begin experimental acquisition using the proposed permutation, and do not treat the firmware's auxiliary input as either outer reference or the sensor-rail monitor.

## 2. Stage 1 logical interface

The [Stage 1 electrical interface contract](stage1-electrical-interface-contract.md) and its [machine-readable JSON](../hardware/schematics/stage1-electrical-interface.json) describe:

| Stage 1 ADC input | Logical signal |
|---:|---|
| AIN1–AIN7 | Seven independent string Hall observations H1–H7 |
| AIN8 | Left outer reference H8 |
| AIN9 | Right outer reference H9 |
| AIN10 | V5_SENSOR rail monitor |
| AIN11–AIN16 | Reserved |

The measured/FEA field-map record sequence is left outer reference, string observations 1–7, right outer reference. Within the Stage 1 contract, the proposed one-based translation to AIN1–AIN9 is **[8, 1, 2, 3, 4, 5, 6, 7, 9]**.

This describes the logical Stage 1 candidate only. It is not a validated firmware map or proof that an ADS9324 implementation exists.

## 3. Current firmware implementation

The source on the review baseline establishes the following:

- [`firmware/README.md`](../firmware/README.md) identifies the configured converter as ADS131M08, states 32 kSPS operation, and describes a 30-byte frame containing a status word, eight ADC channels and an output CRC word.
- [`firmware/include/ads131m08/frame_decoder.hpp`](../firmware/include/ads131m08/frame_decoder.hpp) defines `kChannelCount = 8` and `kUsedStringChannels = 7`. Its `SampleFrame` has a seven-element string array and a separate `auxiliary` sample.
- [`firmware/src/ads131m08/frame_decoder.cpp`](../firmware/src/ads131m08/frame_decoder.cpp) decodes ADC channels 0–6 into the seven-element string array and decodes ADC channel 7 into `auxiliary`.
- [`firmware/include/input/sensor_profile.hpp`](../firmware/include/input/sensor_profile.hpp) sets the string count to seven and auxiliary channel index to seven. Its Hall profile is explicitly named `HallDrv5055A2`, described as a Rev A path, and records a 3.3 V sensor supply.
- [`firmware/src/main.cpp`](../firmware/src/main.cpp) calls the ADS131M08 clock, SPI/DMA and ADC startup path.

The current firmware therefore has no separate decoded inputs for both outer Hall references and no AIN10 sensor-rail monitor. Its eight analog inputs cannot represent all ten Stage 1 assigned observations without an architecture change. The 3.3 V Hall profile also differs from the Stage 1 candidate's 5.0 V V5_SENSOR branch. These differences must not be papered over by renaming the auxiliary channel.

The firmware README explicitly says the driver is compile/host-tested but not physically validated. Source inspection is not evidence of physical ADC, MCU timing or analog performance.

## 4. What remains unresolved

P0 now has an owner-approved experimental target, but the acquisition interface is not implemented or verified end-to-end. The remaining engineering work is to implement and test one coherent ADS9324 acquisition contract:

1. **Retain the Stage 1 ADS9324 candidate.** Implement and test the actual controller-side ADS9324 configuration, all sixteen channel slots, the nine Hall identities, AIN10 rail monitor, frame parser, channel-validity metadata and required timing contract. The field-map permutation can only be marked verified after the native driver/parser/export paths express and test it.
2. **Revise the Stage 1 ADC architecture.** If a different converter arrangement is selected, update the Stage 1 electrical contract, machine-readable channel map, observation/evidence schemas, frame format, timing budget and tests. The revised architecture must still account for seven independent string observations, two independent outer references and the rail monitor. An eight-input ADS131M08 frame alone does not provide ten simultaneous assigned observations.
3. **Make the firmware profile agree with the chosen interface.** Distinguish retained seven-plus-auxiliary firmware from the approved experimental path in code and documentation. Do not label an unimplemented mapping as current, and do not call compile-only or host-model checks physical validation.

The owner approved the Stage 1 ADS9324 nine-Hall-plus-AIN10 contract as the experimental acquisition target in PR #150 (merge `40bd97c`). The current ADS131M08 firmware remains isolated as a separate seven-plus-auxiliary path; it is not the implementation of the approved experimental target. No production ADC selection or ADS9324 firmware migration is implied. The minimum measurement-board boundary and ordered P0 work are recorded in [P0 experimental acquisition architecture](physical-characterization-p0-acquisition-architecture.md).

## 5. Controller capture feasibility is a separate question

The current ADS131M08 firmware's SPI0 implementation does not prove that the Teensy 4.0 can or cannot receive the Stage 1 ADS9324 interface. A separate source-level study identifies a plausible four-bit FlexIO1 receive group (Teensy pins 2, 3, 4 and 33), a candidate timer-output SCLK pin (pin 5), and FlexIO1 DMA request routing. The pin-33 underside-pad access and the actual shifter/DMA/frame implementation are still open. No 96 kSPS target timing or electrical validation has been performed. See the [P0 Teensy 4.0 FlexIO capture feasibility study](physical-characterization-p0-teensy-flexio-capture-study.md).

This controller feasibility does not make the two ADC/frame contracts compatible. The existing ADS131M08 firmware still lacks separate channels for both outer references and AIN10, and P0 still requires a coherent architecture decision.

## 6. P0 disposition

- The Stage 1 field-map permutation remains a **proposed Stage 1 logical mapping**.
- The current ADS131M08 firmware mapping is verified only as seven string samples plus one auxiliary sample in its own eight-channel frame.
- There is no verified translation between those two architectures.
- A source-level Teensy 4.0 FlexIO1 route is a candidate only; the exact shifter/DMA implementation, pin access, timing and electrical evidence remain open.
- The owner architecture disposition is complete, but the ADS9324 driver/frame parser/channel-schema reconciliation, controller proof and remaining P0 acceptance items are open. P0 remains **not accepted**.
- Physical data collection and PCB placement/routing remain blocked until the complete P0 acceptance gate is independently reviewed and approved.

## 7. Source files reviewed

- `docs/stage1-electrical-interface-contract.md`
- `hardware/schematics/stage1-electrical-interface.json`
- `firmware/README.md`
- `firmware/include/ads131m08/frame_decoder.hpp`
- `firmware/src/ads131m08/frame_decoder.cpp`
- `firmware/include/input/sensor_profile.hpp`
- `firmware/src/main.cpp`
- [P0 Teensy 4.0 FlexIO capture feasibility study](physical-characterization-p0-teensy-flexio-capture-study.md)

