#!/usr/bin/env python3
"""Validate architecture-level invariants from a KiCad XML netlist.

This checks electrical connectivity exported by KiCad, not schematic text.
The current Rev A baseline intentionally keeps ADS131M08 channel 8 grounded;
the report makes that deferred implementation explicit so it cannot be
mistaken for a completed calibration/witness input.
"""
from __future__ import annotations

import argparse
import json
from collections import deque
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ADC_REF = "U1"
ADC_VALUE = "ADS131M08"
STRING_CHANNELS = (
    ("High E", "HALL_HE", 29, 30),
    ("B", "HALL_B", 32, 31),
    ("G", "HALL_G", 1, 2),
    ("D", "HALL_D", 4, 3),
    ("A", "HALL_A", 5, 6),
    ("Low E", "HALL_LE", 8, 7),
    ("Low B", "HALL_LB", 9, 10),
)
AUXILIARY_PINS = (12, 11)
REQUIRED_NETS = ("AGND", "+3V3_A", "VCM_1V65")
TEENSY_40_CONNECTOR_FOOTPRINT = (
    "Connector_PinSocket_2.54mm:PinSocket_1x14_P2.54mm_Vertical"
)
TEENSY_40_PIN_MAP = {
    ("J2", "1"): "AGND",
    ("J2", "4"): "ADC_DRDY",
    ("J2", "5"): "ADC_RESET",
    ("J2", "12"): "ADC_CS",
    ("J2", "13"): "ADC_MOSI",
    ("J2", "14"): "ADC_MISO",
    ("J3", "1"): "+5V_USB",
    ("J3", "2"): "AGND",
    ("J3", "4"): "ADC_CLKIN",
    ("J3", "14"): "ADC_SCK",
}


class InvariantError(ValueError):
    """Raised when exported CAD connectivity violates the design contract."""


def validate_controller_pin_map(
    components: dict[str, dict[str, str]],
    net_by_pin: dict[tuple[str, str], str],
) -> dict:
    """Verify the Teensy 4.0 socket footprints and ADC signal pin assignments."""
    for ref, row in (("J2", "BOTTOM ROW"), ("J3", "TOP ROW")):
        component = components.get(ref)
        if component is None:
            raise InvariantError(f"Teensy 4.0 connector {ref} is missing")
        expected_value = f"TEENSY 4.0 {row}"
        if component["value"] != expected_value:
            raise InvariantError(
                f"{ref} must be {expected_value!r}, found {component['value']!r}"
            )
        if component["footprint"] != TEENSY_40_CONNECTOR_FOOTPRINT:
            raise InvariantError(
                f"{ref} must use the Teensy 4.0 1x14 socket footprint "
                f"{TEENSY_40_CONNECTOR_FOOTPRINT!r}, found {component['footprint']!r}"
            )

    for (ref, pin), expected_net in TEENSY_40_PIN_MAP.items():
        actual_net = net_by_pin.get((ref, pin))
        if actual_net != expected_net:
            raise InvariantError(
                f"Teensy 4.0 pin map mismatch: {ref} pad {pin} must be "
                f"{expected_net}, found {actual_net!r}"
            )

    if ("J2", "18") in net_by_pin or ("J2", "19") in net_by_pin:
        raise InvariantError(
            "legacy Teensy 4.1 SPI1 assignments remain on J2 pads 18/19"
        )
    if any(("J3", str(pin)) in net_by_pin for pin in range(15, 25)):
        raise InvariantError("legacy Teensy 4.1 J3 pads 15–24 remain connected")

    return {
        "module": "PJRC Teensy 4.0",
        "connector_footprint": TEENSY_40_CONNECTOR_FOOTPRINT,
        "adc_pin_map": {
            f"{ref}.{pin}": net for (ref, pin), net in TEENSY_40_PIN_MAP.items()
            if net.startswith("ADC_")
        },
        "evidence_class": "cad_netlist_check",
    }


def inspect_netlist(path: Path) -> dict:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise InvariantError(f"cannot parse KiCad XML netlist: {exc}") from exc

    components = {}
    for component in root.findall("./components/comp"):
        ref = component.get("ref")
        if ref:
            components[ref] = {
                "value": (component.findtext("value") or "").strip(),
                "footprint": (component.findtext("footprint") or "").strip(),
            }

    adc = components.get(ADC_REF)
    if adc is None:
        raise InvariantError(f"{ADC_REF} is missing from the exported netlist")
    if adc["value"] != ADC_VALUE:
        raise InvariantError(
            f"{ADC_REF} must be {ADC_VALUE}, found {adc['value']!r}"
        )

    net_by_pin: dict[tuple[str, str], str] = {}
    nodes_by_net: dict[str, list[tuple[str, str]]] = {}
    for net in root.findall("./nets/net"):
        name = (net.get("name") or "").lstrip("/")
        if not name:
            raise InvariantError("net without a name in exported netlist")
        nodes = []
        for node in net.findall("node"):
            ref, pin = node.get("ref"), node.get("pin")
            if not ref or not pin:
                raise InvariantError(f"malformed node in net {name!r}")
            key = (ref, pin)
            if key in net_by_pin:
                raise InvariantError(f"pin {ref}.{pin} appears in multiple nets")
            net_by_pin[key] = name
            nodes.append(key)
        nodes_by_net[name] = nodes

    def pin_net(pin: int) -> str:
        try:
            return net_by_pin[(ADC_REF, str(pin))]
        except KeyError as exc:
            raise InvariantError(
                f"ADS131M08 pin {pin} is missing from the exported netlist"
            ) from exc

    missing = [name for name in REQUIRED_NETS if name not in nodes_by_net]
    if missing:
        raise InvariantError(f"required analog nets are missing: {', '.join(missing)}")

    controller = validate_controller_pin_map(components, net_by_pin)

    passive_edges: dict[str, list[tuple[str, str, str]]] = {}
    components_between: dict[frozenset[str], list[tuple[str, str]]] = {}
    for ref, component in components.items():
        if not ref.startswith(("C", "R")):
            continue
        pin1 = net_by_pin.get((ref, "1"))
        pin2 = net_by_pin.get((ref, "2"))
        if not pin1 or not pin2 or pin1 == pin2:
            continue
        passive_edges.setdefault(pin1, []).append((pin2, ref, component["value"]))
        passive_edges.setdefault(pin2, []).append((pin1, ref, component["value"]))
        components_between.setdefault(frozenset((pin1, pin2)), []).append(
            (ref, component["value"])
        )

    def find_signal_path(start: str, end: str) -> list[dict]:
        queue = deque([(start, [], False, False)])
        visited = {(start, False, False)}
        while queue:
            current, path, has_capacitor, has_resistor = queue.popleft()
            if current == end and has_capacitor and has_resistor:
                return path
            if len(path) >= 4:
                continue
            for next_net, ref, value in passive_edges.get(current, []):
                next_has_capacitor = has_capacitor or ref.startswith("C")
                next_has_resistor = has_resistor or ref.startswith("R")
                state = (next_net, next_has_capacitor, next_has_resistor)
                if state in visited:
                    continue
                visited.add(state)
                queue.append((
                    next_net,
                    path + [{"ref": ref, "value": value}],
                    next_has_capacitor,
                    next_has_resistor,
                ))
        return []

    channels = []
    all_string_input_nets = []
    for string_name, hall_net, p_pin, n_pin in STRING_CHANNELS:
        if hall_net not in nodes_by_net:
            raise InvariantError(f"Hall signal net {hall_net} is missing")
        p_net, n_net = pin_net(p_pin), pin_net(n_pin)
        if p_net == n_net:
            raise InvariantError(
                f"{string_name}: ADC positive and negative inputs are shorted on {p_net}"
            )
        if p_net == "AGND" or n_net == "AGND":
            raise InvariantError(
                f"{string_name}: an active string input is tied directly to AGND"
            )

        signal_path = find_signal_path(hall_net, p_net)
        if not signal_path:
            raise InvariantError(
                f"{string_name}: {hall_net} does not reach ADS131M08 AIN{STRING_CHANNELS.index((string_name, hall_net, p_pin, n_pin))}P "
                "through an AC-coupling capacitor and series resistor"
            )
        differential_caps = components_between.get(frozenset((p_net, n_net)), [])
        if not any(ref.startswith("C") for ref, _ in differential_caps):
            raise InvariantError(
                f"{string_name}: no differential capacitor connects ADC input nets {p_net} and {n_net}"
            )
        bias_resistors = components_between.get(frozenset((n_net, "VCM_1V65")), [])
        if not any(ref.startswith("R") for ref, _ in bias_resistors):
            raise InvariantError(
                f"{string_name}: ADC negative input is not returned to VCM_1V65 through a resistor"
            )

        channels.append({
            "string": string_name,
            "hall_net": hall_net,
            "adc_positive_pin": p_pin,
            "adc_positive_net": p_net,
            "adc_negative_pin": n_pin,
            "adc_negative_net": n_net,
            "signal_path_components": signal_path,
            "differential_capacitors": differential_caps,
            "negative_bias_resistors": bias_resistors,
        })
        all_string_input_nets.extend((p_net, n_net))

    if len(set(all_string_input_nets)) != 14:
        raise InvariantError(
            "the seven string channels must have fourteen distinct ADC input nets"
        )

    aux_p_net, aux_n_net = (pin_net(pin) for pin in AUXILIARY_PINS)
    if (aux_p_net, aux_n_net) != ("AGND", "AGND"):
        raise InvariantError(
            "Rev A channel 8 baseline changed unexpectedly; update this contract "
            "only with the reviewed differential auxiliary-input schematic"
        )

    return {
        "schema_version": 1,
        "evidence_class": "cad_netlist_check",
        "adc": {"reference": ADC_REF, "value": ADC_VALUE},
        "controller": controller,
        "string_channels": channels,
        "string_adc_input_net_count": len(set(all_string_input_nets)),
        "required_analog_nets": list(REQUIRED_NETS),
        "auxiliary_channel": {
            "adc_positive_pin": AUXILIARY_PINS[0],
            "adc_positive_net": aux_p_net,
            "adc_negative_pin": AUXILIARY_PINS[1],
            "adc_negative_net": aux_n_net,
            "cad_state": "grounded_pending_differential_auxiliary_schematic",
            "intended_sources": ["internal_calibration", "external_witness_coil"],
        },
        "component_count": len(components),
        "net_count": len(nodes_by_net),
        "limitations": [
            "Checks exported connectivity, not component-value matching or analog performance.",
            "Channel 8 remains grounded in Rev A and is not yet a usable auxiliary input.",
            "PCB is unrouted; this report does not establish fabrication readiness.",
            "Teensy 4.0 connector pin mapping is CAD-checked, not bench-validated.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--netlist", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = inspect_netlist(args.netlist)
    except InvariantError as exc:
        print(f"CAD INVARIANT FAILED: {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    print(
        "CAD invariants passed: 7 independent string channels; Teensy 4.0 pin map verified; "
        "channel 8 is explicitly grounded pending its auxiliary schematic.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
