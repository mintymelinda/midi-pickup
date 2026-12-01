> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This design note is retired and is not an active circuit, hardware, component-selection, firmware, PCB, or mechanical specification. Preserve it for provenance; any reused values or conclusions must be re-derived under [the current synthetic validation roadmap](../../docs/synthetic-validation-roadmap.md) and [logical circuit contract](../schematics/synthetic-circuit-contract.md). Physical design is deferred.

---

# Design note 004 — Teensy 4.0 controller selection

**Decision:** Select the PJRC Teensy 4.0 as the replaceable controller module for the next controller-board revision. Retire Teensy 4.1 as the target.

**Status:** Controller architecture, PlatformIO target, schematic connector symbols, PCB socket footprints, and netlist pin-map invariants are migrated to Teensy 4.0. The 8.192 MHz MCLK1 output is implemented and compile-tested. KiCad ERC/DRC and parity checks are clean on the current placement snapshot, but the PCB remains unrouted and is not fabrication-ready; MCLK frequency, mechanical fit, and SPI signal integrity have not been bench-validated.

## 1. Why Teensy 4.0 is sufficient

The signal-acquisition architecture remains:

7 × DRV5055A2 analog Hall channels + ADS131M08 simultaneous-sampling ADC + Teensy + USB MIDI/MPE.

The Teensy is responsible for ADC framing/control, buffering, seven independent pitch trackers, auxiliary diagnostic handling, user-interface control, and USB MIDI. It is not the primary analog-to-digital converter.

Teensy 4.0 retains the NXP i.MX RT1062 Cortex-M7 at 600 MHz and 1 MB RAM (512 KB tightly coupled). PJRC specifies 2 MB flash for the 4.0, compared with 8 MB on the 4.1. It provides 40 digital I/O, 14 analog inputs, three SPI ports, three I²C ports, 32 DMA channels, USB device support, and native class-compliant USB MIDI through Teensyduino.

The project has no current requirement for the Teensy 4.1's onboard Ethernet PHY, microSD socket, larger I/O count, or additional flash. The ADS131M08 remains external, so the Teensy's built-in ADC count is not a factor in the seven-string acquisition decision.

The choice reduces module cost and physical size without changing the processor family, clock rate, RAM capacity, USB MIDI behavior, or core firmware architecture.

## 2. ADC pin assignment

The previous Rev A design used the Teensy 4.1 SPI1 mapping:

- pin 0: CS1
- pin 1: MISO1
- pin 26: MOSI1
- pin 27: SCK1
- pin 23: MCLK1
- pin 2: DRDY
- pin 3: RESET/SYNC

On Teensy 4.0, MOSI1 pin 26 and SCK1 pin 27 are underside pads. Using them would complicate a replaceable socketed module and require a dedicated bottom-pad contact/interposer.

**Decision:** Move the ADS131M08 to the accessible primary SPI port (SPI0), keeping the existing clock and control signals where possible.

| ADS131M08 signal | Teensy 4.0 pin | Teensy function | Notes |
|---|---:|---|---|
| CS | 10 | CS / SPI0 | Hardware chip-select-capable pin |
| MOSI / DIN | 11 | MOSI / SPI0 | Accessible through-hole pin |
| MISO / DOUT | 12 | MISO / SPI0 | Accessible through-hole pin |
| SCLK | 13 | SCK / SPI0 | Accessible through-hole pin; onboard LED is also connected |
| DRDY | 2 | GPIO | Interrupt-capable digital input |
| SYNC/RESET | 3 | GPIO | Active-low ADC reset/sync control |
| CLKIN | 23 | MCLK1 | Firmware configures nominal 8.192 MHz; scope verification remains open |

All Teensy 4.0 digital pins are 3.3 V logic and are not 5 V tolerant. The ADC digital I/O rail remains 3.3 V. Confirm the ADS131M08 I/O thresholds and power sequencing against its datasheet during schematic review.

Pin 13 also drives the Teensy's onboard LED. Confirm the LED loading and signal integrity are acceptable for the selected SPI clock; if not, select a different valid SCK-capable SPI0 mapping or document the necessary series isolation. Do not assume the pin mux alone proves signal integrity.

The controller schematic and PCB now implement this CAD pin map. Firmware configures nominal 8.192 MHz MCLK1 and a 16 MHz SPI0 mode-1 DMA/DRDY transport, while holding the ADC in reset. ADC register programming, RESET/SYNC release, and physical validation remain open. No live acquisition capability is claimed.

## 3. Module and PCB implications

The controller CAD now represents the socketed Teensy 4.0 with two 1×14 socket rows (J2/J3) at 15.24 mm row spacing. The schematic symbol definitions and instance pin lists were reduced from 24 pins to 14; the PCB footprints were changed to the matching 1×14 socket footprints and the module envelope shortened for the 4.0.

The controller connector mapping is:

| Connector pad | Teensy 4.0 signal | Function | Net |
|---|---:|---|---|
| J2.1 | GND | Ground | AGND |
| J2.4 | 2 | DRDY | ADC_DRDY |
| J2.5 | 3 | RESET/SYNC | ADC_RESET |
| J2.12 | 10 | SPI0 CS | ADC_CS |
| J2.13 | 11 | SPI0 MOSI | ADC_MOSI |
| J2.14 | 12 | SPI0 MISO | ADC_MISO |
| J3.1 | VIN | USB/VIN 5 V | +5V_USB |
| J3.2 | GND | Ground | AGND |
| J3.4 | 23 | MCLK1 | ADC_CLKIN |
| J3.14 | 13 | SPI0 SCK | ADC_SCK |

Other connector positions are intentionally left unconnected. The Teensy 4.0 3.3 V output on J3.3 is not used to power the analog circuitry; the board's TPS7A2033 regulator remains the source for the analog 3.3 V rail.

The KiCad XML netlist checker now verifies the J2/J3 values and 1×14 footprint identifiers, asserts each of the seven ADC control/SPI nets on the expected connector pad, and rejects the previous J2.18/J2.19 SPI1 assignments. Unit tests include a swapped-MOSI/MISO mutation and a legacy 1×24 footprint mutation.

The migration is a CAD connectivity and footprint update, not a mechanical qualification. Confirm actual module orientation, header/socket part dimensions, insertion/removal clearance, USB connector clearance, mounting geometry, and the pin 13 LED loading against the selected module and PJRC documentation. The module envelope is shortened in the placement study but remains provisional. The PCB is still unrouted and must not be fabricated.

## 4. Firmware and CI implications

- PlatformIO target: `teensy40`.
- CI must compile `pio run --environment teensy40`.
- Keep the existing pinned PlatformIO Core and Teensy platform versions unless a reproducible build failure requires a separate toolchain change.
- Host tests for ADS131M08 frame parsing, auxiliary source selection, and ring buffering remain hardware-independent and unchanged.
- MCLK1 generation on pin 23 is implemented in the Teensy target; see [design note 007](007-teensy4-mclk.md). SPI0, DMA, DRDY service, and ADC register programming remain unimplemented.
- Benchmark DMA, interrupt latency, buffer service time, and worst-case pitch-processing load on the actual Teensy 4.0. Prior Teensy 4.1 host-build success is not a timing qualification.

## 5. Acceptance criteria for the controller migration

- [x] PlatformIO builds the `teensy40` environment from a clean checkout (validated by the controller-selection PR).
- [x] The schematic identifies Teensy 4.0 and uses two 1×14 row connector symbols.
- [x] ADC SPI nets map to pins 10/11/12/13 (SPI0) in the CAD connector mapping.
- [x] ADC CLKIN, DRDY, and RESET/SYNC map to pins 23/2/3 in the CAD connector mapping.
- [x] No required ADC signal depends on Teensy 4.0 underside pads.
- [x] The KiCad XML netlist checker and mutation tests reject swapped SPI pins and legacy Teensy 4.1 connector footprints; CI passes.
- [x] KiCad 9 schematic/PCB load, ERC/DRC report generation, netlist export, and architecture unit tests pass with zero ERC violations, zero non-unconnected DRC violations, and zero parity findings. The board remains unrouted with 227 unconnected items.
- [ ] The module outline and connector placement are checked against the official Teensy 4.0 mechanical drawing.
- [x] The Teensy target calculates and configures nominal 8.192 MHz SAI1 MCLK1 and a 16 MHz SPI0 mode-1 asynchronous DMA frame transport; ADC RESET remains low and CS is inactive at startup.
- [ ] Scope-verify MCLK frequency/duty/jitter, SPI signal integrity, DRDY-to-DMA latency, and overrun behavior on the physical Teensy 4.0.
- [ ] Configure ADS131M08 registers/CRC and validate release-from-reset and live frame acquisition before operation is described as available.

## References

- PJRC [Teensy 4.0 product page and specifications](https://www.pjrc.com/store/teensy40.html)
- PJRC [official Teensy pinout reference](https://www.pjrc.com/teensy/pinout.html)
- PJRC [Teensy 4.0 front-side pinout card](https://www.pjrc.com/teensy/card10a_rev2_web.pdf)
- PJRC [Teensy 4.0 back-side pinout card](https://www.pjrc.com/teensy/card10b_rev2_web.pdf)
