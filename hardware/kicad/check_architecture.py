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


class InvariantError(ValueError):
    """Raised when exported CAD connectivity violates the design contract."""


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
        name = net.get("name")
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
        channels.append({
            "string": string_name,
            "hall_net": hall_net,
            "adc_positive_pin": p_pin,
            "adc_positive_net": p_net,
            "adc_negative_pin": n_pin,
            "adc_negative_net": n_net,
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
        "CAD invariants passed: 7 independent string channels; "
        "channel 8 is explicitly grounded pending its auxiliary schematic.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
