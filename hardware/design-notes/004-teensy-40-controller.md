# Design note 004 — Teensy 4.0 controller selection

**Decision:** Select the PJRC Teensy 4.0 as the replaceable controller module for the next controller-board revision. Retire Teensy 4.1 as the target.

**Status:** Architecture decision recorded; PlatformIO and CI target updated. The existing Rev A KiCad schematic/PCB still has the legacy Teensy 4.1 connector arrangement and is explicitly not compatible with the selected 4.0. A separate CAD migration is required before fabrication.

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
| CLKIN | 23 | MCLK1 | Verify clock output configuration and exact frequency in firmware |

All Teensy 4.0 digital pins are 3.3 V logic and are not 5 V tolerant. The ADC digital I/O rail remains 3.3 V. Confirm the ADS131M08 I/O thresholds and power sequencing against its datasheet during schematic review.

Pin 13 also drives the Teensy's onboard LED. Confirm the LED loading and signal integrity are acceptable for the selected SPI clock; if not, select a different valid SCK-capable SPI0 mapping or document the necessary series isolation. Do not assume the pin mux alone proves signal integrity.

This is a planned pin map. The current firmware is still compile-only: it does not configure SPI, MCLK, DRDY, RESET/SYNC, DMA, or the ADC. No physical acquisition capability is claimed.

## 3. Module and PCB implications

The Teensy 4.0 uses two shorter 1×14 through-hole header rows rather than the legacy Teensy 4.1 1×24 rows. The next controller CAD revision must:

1. Replace both 1×24 socket footprints with the correct Teensy 4.0 1×14 socket geometry and row spacing.
2. Verify the physical pin order/orientation against the official front-side pinout card and the exact selected header/socket parts.
3. Reassign ADC CS/MOSI/MISO/SCK nets to pins 10/11/12/13.
4. Keep MCLK1/DRDY/RESET on pins 23/2/3.
5. Remove the obsolete SPI1 pin 0/1/26/27 mapping from the controller schematic and all CAD annotations.
6. Update the netlist architecture checker to assert every required signal-to-pin mapping, including that no required signal is assigned to an underside pad.
7. Regenerate the PCB from the revised schematic or otherwise prove schematic/PCB parity; do not merely resize the old footprints.
8. Check the USB connector, module outline, socket insertion/removal clearance, board edge, mounting holes, and the new shorter row envelope.
9. Re-run KiCad ERC, DRC, netlist export, architecture mutation tests, and schematic/PCB parity checks.

The Rev A controller CAD remains a legacy Teensy 4.1 placement study. It is unrouted and must not be fabricated or used as a mechanical fit reference for the Teensy 4.0.

## 4. Firmware and CI implications

- PlatformIO target: `teensy40`.
- CI must compile `pio run --environment teensy40`.
- Keep the existing pinned PlatformIO Core and Teensy platform versions unless a reproducible build failure requires a separate toolchain change.
- Host tests for ADS131M08 frame parsing, auxiliary source selection, and ring buffering remain hardware-independent and unchanged.
- Implement the new SPI0/clock/control mapping only in a later firmware acquisition increment, after the revised CAD pin map is reviewed.
- Benchmark DMA, interrupt latency, buffer service time, and worst-case pitch-processing load on the actual Teensy 4.0. Prior Teensy 4.1 host-build success is not a timing qualification.

## 5. Acceptance criteria for the controller migration

- [ ] PlatformIO builds the `teensy40` environment from a clean checkout.
- [ ] The schematic identifies Teensy 4.0 and uses the reviewed 1×14 row connector pinout.
- [ ] ADC SPI nets map to pins 10/11/12/13 (SPI0).
- [ ] ADC CLKIN, DRDY, and RESET/SYNC map to pins 23/2/3.
- [ ] No required ADC signal depends on Teensy 4.0 underside pads.
- [ ] The KiCad XML netlist checker rejects any intentional pin swap or stale Teensy 4.1 pin assignment.
- [ ] ERC/DRC reports are regenerated and reviewed; unrouted-board DRC remains report-only.
- [ ] The module outline and connector placement are checked against the official Teensy 4.0 mechanical drawing.
- [ ] Firmware SPI/MCLK/DRDY/DMA implementation is validated on physical hardware before acquisition is described as operational.

## References

- PJRC [Teensy 4.0 product page and specifications](https://www.pjrc.com/store/teensy40.html)
- PJRC [official Teensy pinout reference](https://www.pjrc.com/teensy/pinout.html)
- PJRC [Teensy 4.0 front-side pinout card](https://www.pjrc.com/teensy/card10a_rev2_web.pdf)
- PJRC [Teensy 4.0 back-side pinout card](https://www.pjrc.com/teensy/card10b_rev2_web.pdf)
