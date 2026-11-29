#!/usr/bin/env python3
"""Validate project-specific electrical invariants in KiCad XML netlists.

The checks intentionally validate the schematic netlist. KiCad's PCB DRC
schematic-parity check separately verifies that the board matches that
schematic. This script is not a substitute for ERC, DRC, datasheet review,
simulation, or bench validation.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Iterable


STRING_CHANNELS = {
    "HALL_HE": 0,
    "HALL_B": 1,
    "HALL_G": 2,
    "HALL_D": 3,
    "HALL_A": 4,
    "HALL_LE": 5,
    "HALL_LB": 6,
}

# ADS131M08 LQFP-32 pin numbers, checked against the embedded symbol and
# TI package pinout. Channel 7 is deliberately unused in this seven-string
# design; its differential pins are tied to AGND.
ADC_INPUT_PINS = {
    0: (29, 30),
    1: (32, 31),
    2: (1, 2),
    3: (4, 3),
    4: (5, 6),
    5: (8, 7),
    6: (9, 10),
}
ADC_SPARE_PINS = (12, 11)

TEENSY_ADC_CONTROL_PINS = {
    16: "ADC_RESET",
    17: "ADC_CS",
    18: "ADC_DRDY",
    19: "ADC_SCK",
    20: "ADC_MISO",
    21: "ADC_MOSI",
    23: "ADC_CLKIN",
    24: "ADC_CAP",
    25: "AGND",
    26: "+3V3_A",
    28: "AGND",
    13: "AGND",
    15: "+3V3_A",
}


class Netlist:
    def __init__(self, path: Path):
        self.path = path
        root = ET.parse(path).getroot()
        self.nets: dict[str, set[tuple[str, str]]] = {}
        self.node_nets: dict[tuple[str, str], str] = {}
        for net in root.findall("./nets/net"):
            name = net.get("name", "").lstrip("/")
            nodes = {
                (node.get("ref", ""), node.get("pin", ""))
                for node in net.findall("./node")
            }
            self.nets[name] = nodes
            for node in nodes:
                if node in self.node_nets:
                    raise ValueError(
                        f"{path}: node {node[0]}.{node[1]} appears in multiple nets"
                    )
                self.node_nets[node] = name

        self.components = {
            comp.get("ref", ""): (comp.findtext("value") or "").strip()
            for comp in root.findall("./components/comp")
        }
        self.values = Counter(self.components.values())

    def net_for(self, ref: str, pin: int | str) -> str | None:
        return self.node_nets.get((ref, str(pin)))

    def require_net(self, ref: str, pin: int | str, expected: str, errors: list[str]):
        actual = self.net_for(ref, pin)
        if actual != expected:
            errors.append(
                f"{self.path.name}: {ref}.{pin} expected net {expected!r}, got {actual!r}"
            )

    def require_unconnected(self, ref: str, pin: int | str, errors: list[str]):
        actual = self.net_for(ref, pin)
        if actual is None or not actual.startswith("unconnected-"):
            errors.append(
                f"{self.path.name}: {ref}.{pin} must have an explicit no-connect marker, got {actual!r}"
            )

    def require_value_count(
        self, value: str, count: int, errors: list[str], description: str
    ):
        actual = self.values[value]
        if actual != count:
            errors.append(
                f"{self.path.name}: expected {count} {description} with value "
                f"{value!r}, found {actual}"
            )


def check_controller(netlist: Netlist, errors: list[str], checks: list[str]):
    # Sensor-array connector: seven signal pins, adjacent AGND returns,
    # dedicated analog supply, and four additional ground pins.
    connector_pins = {
        1: "+3V3_A",
        3: "HALL_HE",
        5: "HALL_B",
        7: "HALL_G",
        9: "HALL_D",
        11: "HALL_A",
        13: "HALL_LE",
        15: "HALL_LB",
    }
    for pin, net in connector_pins.items():
        netlist.require_net("J1", pin, net, errors)
    for pin in (2, 4, 6, 8, 10, 12, 14, 16, 17, 18, 19, 20):
        netlist.require_net("J1", pin, "AGND", errors)
    checks.append("J1 sensor connector pinout and adjacent AGND returns")

    # Seven independent sensor channels must terminate at their own
    # differential ADC input pair; no channel swapping or pre-ADC summing.
    for signal, channel in STRING_CHANNELS.items():
        p_pin, n_pin = ADC_INPUT_PINS[channel]
        netlist.require_net("U1", p_pin, f"ADC{channel}_P", errors)
        netlist.require_net("U1", n_pin, f"ADC{channel}_N", errors)
        if signal not in netlist.nets:
            errors.append(f"{netlist.path.name}: missing independent net {signal}")
    checks.append("seven Hall channels map to their assigned ADS131M08 differential pairs")

    # The eighth ADC channel is intentionally disabled and grounded.
    netlist.require_net("U1", ADC_SPARE_PINS[0], "AGND", errors)
    netlist.require_net("U1", ADC_SPARE_PINS[1], "AGND", errors)
    checks.append("ADS131M08 channel 7 spare pair is grounded")

    # ADC supplies, reference, clock, SPI, control and decoupling.
    for pin, expected in TEENSY_ADC_CONTROL_PINS.items():
        netlist.require_net("U1", pin, expected, errors)
    netlist.require_unconnected("U1", 14, errors)  # REFIN, internal reference mode
    netlist.require_unconnected("U1", 22, errors)  # XTAL2, external CLKIN used
    netlist.require_unconnected("U1", 27, errors)  # package NC
    checks.append("ADS131M08 power, reference mode, clock, SPI and control pins")

    # OPA320 is a unity follower: +IN receives divider VCM; OUT and -IN
    # share the raw feedback net before the 15-ohm isolation resistor.
    netlist.require_net("U2", 3, "VCM_DIV", errors)
    netlist.require_net("U2", 1, "VCM_BUF_RAW", errors)
    netlist.require_net("U2", 4, "VCM_BUF_RAW", errors)
    netlist.require_net("U2", 5, "+3V3_A", errors)
    netlist.require_net("U2", 2, "AGND", errors)
    checks.append("OPA320 VCM unity-follower topology and supply")

    # LDO input, enable, ground, output and unused pin.
    netlist.require_net("U3", 1, "+5V_USB", errors)
    netlist.require_net("U3", 2, "AGND", errors)
    netlist.require_net("U3", 3, "+5V_USB", errors)
    netlist.require_unconnected("U3", 4, errors)
    netlist.require_net("U3", 5, "+3V3_A", errors)
    netlist.require_net("R3", 1, "VCM_BUF_RAW", errors)
    netlist.require_net("R3", 2, "VCM_1V65", errors)
    # VCM divider and active-low ADC startup pull-ups.
    netlist.require_net("R1", 1, "+3V3_A", errors)
    netlist.require_net("R1", 2, "VCM_DIV", errors)
    netlist.require_net("R2", 1, "VCM_DIV", errors)
    netlist.require_net("R2", 2, "AGND", errors)
    netlist.require_net("R4", 1, "+3V3_A", errors)
    netlist.require_net("R4", 2, "ADC_RESET", errors)
    netlist.require_net("R5", 1, "+3V3_A", errors)
    netlist.require_net("R5", 2, "ADC_CS", errors)
    checks.append("TPS7A2033 rails, VCM divider/buffer, and ADC startup pull-ups")

    # Verify every channel's complete passive topology, not merely that
    # the expected number of components exists.
    for signal, channel in STRING_CHANNELS.items():
        offset = channel * 5
        coupling = f"C{100 + offset}"
        bias = f"R{100 + offset}"
        series_p = f"R{101 + offset}"
        series_n = f"R{102 + offset}"
        differential = f"C{101 + offset}"
        source = f"CH{channel}_SRC"
        netlist.require_net(coupling, 1, signal, errors)
        netlist.require_net(coupling, 2, source, errors)
        netlist.require_net(bias, 1, source, errors)
        netlist.require_net(bias, 2, "VCM_1V65", errors)
        netlist.require_net(series_p, 1, source, errors)
        netlist.require_net(series_p, 2, f"ADC{channel}_P", errors)
        netlist.require_net(series_n, 1, "VCM_1V65", errors)
        netlist.require_net(series_n, 2, f"ADC{channel}_N", errors)
        netlist.require_net(differential, 1, f"ADC{channel}_P", errors)
        netlist.require_net(differential, 2, f"ADC{channel}_N", errors)
    checks.append("each Hall signal follows its own AC-coupled, VCM-biased differential input path")

    # The first-pass matched input networks are seven repetitions of the
    # specified coupling, bias, series-leg and differential-capacitor values.
    for value, count, label in (
        ("1.0uF", 7, "Hall AC-coupling capacitors"),
        ("1M", 7, "Hall VCM bias resistors"),
        ("1k", 14, "ADC input-leg series resistors"),
        ("10nF C0G", 7, "differential filter capacitors"),
        ("10k", 4, "VCM divider and ADC startup pull-up resistors"),
        ("15R", 1, "VCM buffer isolation resistor"),
    ):
        netlist.require_value_count(value, count, errors, label)
    checks.append("seven matched AC-coupling, bias, and differential input networks")


def check_sensor_strip(netlist: Netlist, errors: list[str], checks: list[str]):
    sensor_refs = [f"U_H{index}" for index in range(1, 8)]
    for ref in sensor_refs:
        if ref not in netlist.components:
            errors.append(f"{netlist.path.name}: missing Hall sensor {ref}")
            continue
        netlist.require_net(ref, 1, "+3V3_A", errors)
        signal = list(STRING_CHANNELS)[int(ref.removeprefix("U_H")) - 1]
        # TI DRV5055 DBZ SOT-23 pinout: 1=VCC, 2=OUT, 3=GND.
        netlist.require_net(ref, 2, signal, errors)
        netlist.require_net(ref, 3, "AGND", errors)

    netlist.require_value_count(
        "DRV5055A2QDBZR", 7, errors, "DRV5055A2 Hall sensors"
    )
    netlist.require_value_count(
        "100nF X7R", 7, errors, "local Hall sensor bypass capacitors"
    )
    checks.append("seven Hall sensors, channel assignments, supply pins and local bypass count")


def run_checks(controller_path: Path, sensor_path: Path):
    errors: list[str] = []
    checks: list[str] = []
    check_controller(Netlist(controller_path), errors, checks)
    check_sensor_strip(Netlist(sensor_path), errors, checks)
    return {
        "status": "passed" if not errors else "failed",
        "checks": checks,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controller", required=True, type=Path)
    parser.add_argument("--sensor-strip", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    try:
        result = run_checks(args.controller, args.sensor_strip)
    except (ET.ParseError, OSError, ValueError) as exc:
        result = {"status": "failed", "checks": [], "errors": [str(exc)]}

    rendered = json.dumps(result, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
