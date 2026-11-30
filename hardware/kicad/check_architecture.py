#!/usr/bin/env python3
"""Validate architecture-level invariants from a KiCad XML netlist.

This checks electrical connectivity exported by KiCad, not schematic text.
The controller netlist must contain a complete, selectable differential channel-8 diagnostic path. The checker validates component-level connectivity and rejects a grounded or partially wired auxiliary input.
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
REQUIRED_NETS = ("AGND", "+3V3_A", "VCM_1V65", "HALL_AMBIENT", "AUX_AMBIENT_SEL", "AUX_CW_P", "AUX_CW_N", "AUX_MUX_P", "AUX_MUX_N")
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
    ("J2", "6"): "ENC1_A",
    ("J2", "7"): "ENC1_B",
    ("J2", "8"): "ENC1_SW",
    ("J2", "9"): "ENC2_A",
    ("J2", "10"): "ENC2_B",
    ("J2", "11"): "ENC2_SW",
    ("J3", "7"): "CAL_PWM",
    ("J3", "8"): "OLED_SDA",
    ("J3", "9"): "OLED_SCL",
    ("J3", "10"): "AUX_SOURCE_SEL",
    ("J3", "11"): "JACK_DETECT_N",
    ("J3", "12"): "MODULE_ID",
    ("J3", "13"): "AUX_AMBIENT_SEL",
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
        "controller_ui_gpio_map": {
            "J2.6": "ENC1_A", "J2.7": "ENC1_B", "J2.8": "ENC1_SW",
            "J2.9": "ENC2_A", "J2.10": "ENC2_B", "J2.11": "ENC2_SW",
            "J3.7": "CAL_PWM", "J3.8": "OLED_SDA", "J3.9": "OLED_SCL",
            "J3.10": "AUX_SOURCE_SEL", "J3.11": "JACK_DETECT_N",
            "J3.12": "MODULE_ID", "J3.13": "AUX_AMBIENT_SEL",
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
    if "HALL_8" in nodes_by_net:
        raise InvariantError("HALL_8 is not a string input; controller J1 pin 19 must be AGND")
    if net_by_pin.get(("J1", "17")) != "HALL_AMBIENT":
        raise InvariantError(
            f"native nine-sensor connector J1 pin 17 must be HALL_AMBIENT, found {net_by_pin.get(('J1', '17'))!r}"
        )
    for pin in ("18", "19", "20"):
        if net_by_pin.get(("J1", pin)) != "AGND":
            raise InvariantError(f"native sensor connector J1 pin {pin} must remain AGND")
    if net_by_pin.get(("J1", "19")) != "AGND":
        raise InvariantError(
            f"native nine-sensor connector J1 pin 19 must be AGND, found {net_by_pin.get(('J1', '19'))!r}"
        )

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
    if aux_p_net == aux_n_net or "AGND" in (aux_p_net, aux_n_net):
        raise InvariantError("channel 8 must be a distinct, differential input pair, not grounded")

    def require_component(ref: str, value: str | None = None) -> None:
        component = components.get(ref)
        if component is None:
            raise InvariantError(f"channel-8 component {ref} is missing")
        if value is not None and component["value"] != value:
            raise InvariantError(
                f"channel-8 component {ref} must be {value!r}, found {component['value']!r}"
            )

    def require_pair(ref: str, net_a: str, net_b: str, value: str | None = None) -> None:
        require_component(ref, value)
        actual = {net_by_pin.get((ref, "1")), net_by_pin.get((ref, "2"))}
        if actual != {net_a, net_b}:
            raise InvariantError(
                f"{ref} must connect {net_a} and {net_b}, found {sorted(str(x) for x in actual)}"
            )

    require_component("U4", "TMUX1136DGS")
    require_component("U6", "TMUX1136DGS")
    require_component("U5", "OPA2320AIDR")
    require_component("J4", "SJ2-35894D-SMT-TR")
    require_component("D200", "ESD341DPLR")
    require_component("D201", "ESD341DPLR")
    if components["J4"]["footprint"] != "MIDI_Pickup:SameSky_SJ2-35894D-SMT":
        raise InvariantError("J4 must use the six-contact Same Sky SJ2-35894D-SMT footprint")
    for ref in ("D200", "D201"):
        if components[ref]["footprint"] != "MIDI_Pickup:ESD341_X2SON-2":
            raise InvariantError(f"{ref} must use the ESD341 X2SON-2 footprint")
    require_component("J5", "ENCODER 1")
    require_component("J6", "ENCODER 2")
    require_component("J7", "OLED I2C")
    expected_mux_pins = {
        "1": "AUX_SOURCE_SEL", "2": "CAL_SW_P", "3": "AGND",
        "4": "CAL_SW_N", "5": "AUX_SOURCE_SEL", "6": "AUX_CW_N",
        "7": "WITNESS_MUX_N", "8": "+3V3_A", "9": "WITNESS_MUX_P",
        "10": "AUX_CW_P",
    }
    for pin, expected in expected_mux_pins.items():
        if net_by_pin.get(("U4", pin)) != expected:
            raise InvariantError(
                f"TMUX1136 U4 pin {pin} must connect to {expected}, "
                f"found {net_by_pin.get(('U4', pin))!r}"
            )
    expected_ambient_mux_pins = {
        "1": "AUX_AMBIENT_SEL", "2": "AUX_CW_P", "3": "AGND",
        "4": "AUX_CW_N", "5": "AUX_AMBIENT_SEL", "6": "AUX_MUX_N",
        "7": "VCM_1V65", "8": "+3V3_A", "9": "HALL_AMBIENT",
        "10": "AUX_MUX_P",
    }
    for pin, expected in expected_ambient_mux_pins.items():
        if net_by_pin.get(("U6", pin)) != expected:
            raise InvariantError(
                f"ambient source mux U6 pin {pin} must connect to {expected}, "
                f"found {net_by_pin.get(('U6', pin))!r}"
            )

    expected_opa_pins = {
        "1": "CAL_P", "2": "CAL_P", "3": "CAL_F2", "4": "AGND",
        "5": "VCM_1V65", "6": "CAL_INV_SUM", "7": "CAL_N", "8": "+3V3_A",
    }
    for pin, expected in expected_opa_pins.items():
        if net_by_pin.get(("U5", pin)) != expected:
            raise InvariantError(
                f"OPA2320 U5 pin {pin} must connect to {expected}, "
                f"found {net_by_pin.get(('U5', pin))!r}"
            )
    expected_jack_pins = {
        "1": "SHIELD", "2": "WITNESS_P", "3": "WITNESS_N",
        "4": "MODULE_ID", "10": "JACK_DETECT_N",
    }
    for pin, expected in expected_jack_pins.items():
        if net_by_pin.get(("J4", pin)) != expected:
            raise InvariantError(
                f"TRRS J4 pin {pin} must connect to {expected}, "
                f"found {net_by_pin.get(('J4', pin))!r}"
            )
    pin11_net = net_by_pin.get(("J4", "11"))
    if pin11_net and (
        not pin11_net.startswith("unconnected-")
        or len(nodes_by_net.get(pin11_net, [])) != 1
    ):
        raise InvariantError(
            "SJ2-35894D-SMT ring-1 switch pin 11 must be electrically unconnected"
        )
    for ref, signal_net in (("D200", "WITNESS_P"), ("D201", "WITNESS_N")):
        if net_by_pin.get((ref, "1")) != signal_net or net_by_pin.get((ref, "2")) != "AGND":
            raise InvariantError(
                f"{ref} must shunt {signal_net} to AGND, found "
                f"{net_by_pin.get((ref, '1'))!r}/{net_by_pin.get((ref, '2'))!r}"
            )

    expected_control_pins = {
        ("J5", "1"): "ENC1_A_PANEL", ("J5", "2"): "ENC1_B_PANEL",
        ("J5", "3"): "ENC1_SW_PANEL", ("J5", "4"): "AGND",
        ("J6", "1"): "ENC2_A_PANEL", ("J6", "2"): "ENC2_B_PANEL",
        ("J6", "3"): "ENC2_SW_PANEL", ("J6", "4"): "AGND",
        ("J7", "1"): "+3V3_A", ("J7", "2"): "AGND",
        ("J7", "3"): "OLED_SDA", ("J7", "4"): "OLED_SCL",
    }
    for (ref, pin), expected in expected_control_pins.items():
        if net_by_pin.get((ref, pin)) != expected:
            raise InvariantError(
                f"{ref} pin {pin} must connect to {expected}, "
                f"found {net_by_pin.get((ref, pin))!r}"
            )

    required_pairs = (
        ("R200", "AUX_MUX_P", aux_p_net, "1k"),
        ("R201", "AUX_MUX_N", aux_n_net, "1k"),
        ("R215", "AUX_SOURCE_SEL", "+3V3_A", "10k"),
        ("R216", "AUX_AMBIENT_SEL", "+3V3_A", "10k"),
        ("R202", aux_p_net, "VCM_1V65", "1M"),
        ("R203", aux_n_net, "VCM_1V65", "1M"),
        ("C200", aux_p_net, aux_n_net, "10nF C0G"),
        ("R204", "CAL_PWM", "CAL_F1", "10k"),
        ("R205", "CAL_F1", "CAL_F2", "10k"),
        ("C201", "CAL_F1", "VCM_1V65", "10nF"),
        ("C202", "CAL_F2", "VCM_1V65", "10nF"),
        ("R206", "CAL_P", "CAL_INV_SUM", "10k 0.1%"),
        ("R207", "CAL_N", "CAL_INV_SUM", "10k 0.1%"),
        ("R208", "CAL_P", "CAL_SW_P", "10k"),
        ("R209", "CAL_N", "CAL_SW_N", "10k"),
        ("R210", "WITNESS_P", "WITNESS_MUX_P", "1k"),
        ("R211", "WITNESS_N", "WITNESS_MUX_N", "1k"),
        ("R212", "+3V3_A", "MODULE_ID", "10k"),
        ("R213", "SHIELD", "AGND", "100R"),
        ("R214", "+3V3_A", "JACK_DETECT_N", "10k"),
        ("C203", "MODULE_ID", "AGND", "100nF"),
        ("C204", "SHIELD", "AGND", "1nF"),
        ("C205", "JACK_DETECT_N", "AGND", "100nF"),
        ("C206", "+3V3_A", "AGND", "100nF"),
        ("C207", "+3V3_A", "AGND", "100nF"),
        ("C208", "+3V3_A", "AGND", "100nF"),
        ("R220", "ENC1_A_PANEL", "ENC1_A", "1k"),
        ("R221", "ENC1_B_PANEL", "ENC1_B", "1k"),
        ("R222", "ENC1_SW_PANEL", "ENC1_SW", "1k"),
        ("R223", "ENC2_A_PANEL", "ENC2_A", "1k"),
        ("R224", "ENC2_B_PANEL", "ENC2_B", "1k"),
        ("R225", "ENC2_SW_PANEL", "ENC2_SW", "1k"),
        ("R230", "+3V3_A", "ENC1_A", "10k"),
        ("R231", "+3V3_A", "ENC1_B", "10k"),
        ("R232", "+3V3_A", "ENC1_SW", "10k"),
        ("R233", "+3V3_A", "ENC2_A", "10k"),
        ("R234", "+3V3_A", "ENC2_B", "10k"),
        ("R235", "+3V3_A", "ENC2_SW", "10k"),
        ("C230", "ENC1_A", "AGND", "10nF"),
        ("C231", "ENC1_B", "AGND", "10nF"),
        ("C232", "ENC1_SW", "AGND", "10nF"),
        ("C233", "ENC2_A", "AGND", "10nF"),
        ("C234", "ENC2_B", "AGND", "10nF"),
        ("C235", "ENC2_SW", "AGND", "10nF"),
        ("R240", "+3V3_A", "OLED_SDA", "4.7k"),
        ("R241", "+3V3_A", "OLED_SCL", "4.7k"),
    )
    for ref, net_a, net_b, value in required_pairs:
        require_pair(ref, net_a, net_b, value)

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
            "cad_state": "selectable_differential_ambient_calibration_or_witness",
            "intended_sources": ["outer_sensor_ambient_average", "internal_calibration", "external_witness_coil"],
        },
        "component_count": len(components),
        "net_count": len(nodes_by_net),
        "limitations": [
            "Checks exported connectivity, not component-value matching or analog performance.",
            "The selected Same Sky jack footprint is based on the manufacturer-recommended pad pattern; enclosure/mechanical fit still requires review.",
            "ESD341 is modeled as a board-level shunt device; IEC clamp behavior and sustained overvoltage are not established by CAD connectivity.",
            "PCB placement is captured but remains unrouted; fabrication readiness is not established.",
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
        "CAD invariants passed: 7 independent string channels; 9-sensor ambient input; Teensy 4.0 pin map; "
        "three-source AIN7 selector; calibration source, witness interface, and ADC filter verified.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
