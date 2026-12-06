# KiCad MCP circuit authoring

## Toolchain

The project CI checks out [KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server)
at the immutable release tag `v2.10.0`, builds it, runs its TypeScript and Python
test suites, then starts the MCP server over stdio and calls its real project,
schematic, ERC, SVG-export, and legibility tools against KiCad 10.

The server is the schematic authoring engine. Do not hand-edit KiCad schematic
geometry or replace its output with generated S-expression text. Authoring
scripts must call the server's MCP tools and then verify the resulting files
with KiCad's own CLI/ERC, a netlist, and a visual export.

## Current electrical direction

The current hardware request selects one TI ADS9324 16-channel, 16-bit
simultaneous ADC for nine DRV5055A2 Hall observations, one sensor-rail
monitor, and a Teensy 4.0 controller. The old ADS131M08 firmware remains a
separate, incompatible prototype; it is not the circuit's ADC implementation.

The electrical design is expected to include:

- USB-C 5 V sink input with both CC pins terminated by 5.1 kΩ Rd resistors.
- A protected/filtered system 5 V path with separate Hall-sensor and ADC
  analog branches.
- Nine 5 V DRV5055A2 sensors. TI's SOT-23 pinout is VCC=1, OUT=2, GND=3.
- One bypass capacitor per Hall sensor.
- A per-channel two-pole 680 Ω / 3.3 nF passive AFE candidate and 1.47 kΩ
  AINM return, replicated for all nine observations.
- AIN10 as a 10 kΩ / 10 kΩ sensor-rail monitor with a 4.99 kΩ negative return.
- ADS9324 AVDD_5V, AVDD_1V8 and IOVDD rails with TI-recommended local
  decoupling, internal-reference bypass, reset, conversion, SPI configuration,
  and serial data-lane connections.
- A 1.8 V LDO sized above the ADS9324's 38 mA maximum AVDD_1V8 current.
- A Teensy 4.0 interface. The proposed GPIO map uses eight ADC data lanes,
  SPI configuration pins, CONVST, DRDY and RESET; it is a hardware candidate,
  not proof of firmware integration.

## Evidence and decision boundaries

The existing SPICE decks in `hardware/spice/` are behavioral evidence for the
Hall/AFE network, not DRV5055 or ADS9324 silicon macromodels. In particular,
100 Ω Hall output resistance and the 680 Ω / 3.3 nF ladder are explicit
model candidates. They must remain labeled as such until bench measurements
or vendor-reference validation closes them.

The ADS9324 is a different converter from the ADS131M08 currently implemented
in `firmware/`. No firmware compatibility or physical acquisition test is
implied by this schematic or its CI.

The Teensy 4.0 normally ties VIN to VUSB. When USB-C is used to power VIN while
the Teensy's own Micro-USB connector is connected to the host for USB-MIDI,
the PJRC VIN/VUSB isolation pads must be cut before both cables are used;
otherwise external 5 V can backfeed the host. USB-C power input and the
Teensy's onboard USB data connector are therefore shown as distinct roles.

No PCB, package pin mapping, fabrication footprint, production BOM, or
physical validation is claimed by schematic-only CI. These remain separate
review gates.
