from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from check_architecture import InvariantError, inspect_netlist


ADC_PINS = {
    0: (29, 30),
    1: (32, 31),
    2: (1, 2),
    3: (4, 3),
    4: (5, 6),
    5: (8, 7),
    6: (9, 10),
}
HALL_NETS = (
    "HALL_HE", "HALL_B", "HALL_G", "HALL_D",
    "HALL_A", "HALL_LE", "HALL_LB",
)


def make_netlist(
    *,
    short_string_pair: bool = False,
    aux_connected: bool = False,
    wrong_channel_mapping: bool = False,
    wrong_controller_pin_map: bool = False,
    legacy_controller_footprint: bool = False,
) -> Path:
    root = ET.Element("export")
    components_node = ET.SubElement(root, "components")
    component_nodes = {}

    def add_component(ref: str, value: str) -> None:
        component = ET.SubElement(components_node, "comp", {"ref": ref})
        ET.SubElement(component, "value").text = value
        ET.SubElement(component, "footprint").text = "Test:Footprint"
        component_nodes[ref] = []

    add_component("U1", "ADS131M08")
    add_component("J2", "TEENSY 4.0 BOTTOM ROW")
    add_component("J3", "TEENSY 4.0 TOP ROW")
    for ref in ("J2", "J3"):
        component = component_nodes[ref]
        component_node = next(x for x in components_node.findall("comp") if x.get("ref") == ref)
        component_node.find("footprint").text = (
            "Connector_PinSocket_2.54mm:PinSocket_1x24_P2.54mm_Vertical"
            if legacy_controller_footprint
            else "Connector_PinSocket_2.54mm:PinSocket_1x14_P2.54mm_Vertical"
        )
    for index in range(7):
        add_component(f"C{index * 2 + 1}", "1uF")
        add_component(f"C{index * 2 + 2}", "10nF")
        add_component(f"R{index * 2 + 1}", "1k")
        add_component(f"R{index * 2 + 2}", "1k")

    pin_to_net = {}
    for channel, (p_pin, n_pin) in ADC_PINS.items():
        p_net = f"ADC{channel}_P"
        n_net = p_net if short_string_pair and channel == 0 else f"ADC{channel}_N"
        pin_to_net[p_pin] = p_net
        pin_to_net[n_pin] = n_net

    pin_to_net[12] = "AUX_P" if aux_connected else "AGND"
    pin_to_net[11] = "AUX_N" if aux_connected else "AGND"
    grouped = {}

    def connect(ref: str, pin: str, net: str) -> None:
        grouped.setdefault(net, []).append((ref, pin))

    for pin, net in pin_to_net.items():
        connect("U1", str(pin), net)
    connect("U1", "13", "AGND")
    connect("U1", "28", "AGND")
    connect("U2", "1", "+3V3_A")
    connect("U3", "1", "VCM_1V65")

    controller_pins = {
        ("J2", "1"): "AGND",
        ("J2", "4"): "ADC_DRDY",
        ("J2", "5"): "ADC_RESET",
        ("J2", "12"): "ADC_CS",
        ("J2", "13"): "ADC_MISO" if wrong_controller_pin_map else "ADC_MOSI",
        ("J2", "14"): "ADC_MOSI" if wrong_controller_pin_map else "ADC_MISO",
        ("J3", "1"): "+5V_USB",
        ("J3", "2"): "AGND",
        ("J3", "4"): "ADC_CLKIN",
        ("J3", "14"): "ADC_SCK",
    }
    for (ref, pin), net in controller_pins.items():
        connect(ref, pin, net)

    for index, hall in enumerate(HALL_NETS):
        channel = index
        p_pin, n_pin = ADC_PINS[channel]
        p_net, n_net = pin_to_net[p_pin], pin_to_net[n_pin]
        intermediate = f"{hall}_AC"
        c_couple = f"C{index * 2 + 1}"
        c_diff = f"C{index * 2 + 2}"
        r_series = f"R{index * 2 + 1}"
        r_bias = f"R{index * 2 + 2}"

        connect("J1", str(3 + index * 2), hall)
        connect(c_couple, "1", hall)
        connect(c_couple, "2", intermediate)
        connect(r_series, "1", intermediate)
        if wrong_channel_mapping and index == 0:
            p_net = f"ADC1_P"
        connect(r_series, "2", p_net)
        connect(r_bias, "1", n_net)
        connect(r_bias, "2", "VCM_1V65")
        connect(c_diff, "1", p_net)
        connect(c_diff, "2", n_net)

    nets_node = ET.SubElement(root, "nets")
    for index, (name, nodes) in enumerate(grouped.items(), start=1):
        net = ET.SubElement(nets_node, "net", {"code": str(index), "name": name})
        for ref, pin in nodes:
            ET.SubElement(net, "node", {"ref": ref, "pin": pin})

    handle = tempfile.NamedTemporaryFile("wb", suffix=".xml", delete=False)
    handle.write(ET.tostring(root, encoding="utf-8", xml_declaration=True))
    handle.close()
    return Path(handle.name)


class ArchitectureInvariantTests(unittest.TestCase):
    def test_current_controller_contract_passes(self):
        path = make_netlist()
        try:
            report = inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

        self.assertEqual(len(report["string_channels"]), 7)
        self.assertEqual(report["string_adc_input_net_count"], 14)
        self.assertEqual(
            report["auxiliary_channel"]["cad_state"],
            "grounded_pending_differential_auxiliary_schematic",
        )
        self.assertEqual(report["evidence_class"], "cad_netlist_check")
        self.assertEqual(report["controller"]["module"], "PJRC Teensy 4.0")
        self.assertEqual(
            report["controller"]["adc_pin_map"],
            {
                "J2.4": "ADC_DRDY",
                "J2.5": "ADC_RESET",
                "J2.12": "ADC_CS",
                "J2.13": "ADC_MOSI",
                "J2.14": "ADC_MISO",
                "J3.4": "ADC_CLKIN",
                "J3.14": "ADC_SCK",
            },
        )
        for channel in report["string_channels"]:
            self.assertEqual(len(channel["signal_path_components"]), 2)
            self.assertTrue(any(x["ref"].startswith("C") for x in channel["signal_path_components"]))
            self.assertTrue(any(x["ref"].startswith("R") for x in channel["signal_path_components"]))

    def test_swapped_teensy_spi_pins_fail(self):
        path = make_netlist(wrong_controller_pin_map=True)
        try:
            with self.assertRaisesRegex(InvariantError, "J2 pad 13 must be ADC_MOSI"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_legacy_teensy_41_socket_footprint_fails(self):
        path = make_netlist(legacy_controller_footprint=True)
        try:
            with self.assertRaisesRegex(InvariantError, "1x14 socket footprint"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_short_positive_and_negative_input_fails(self):
        path = make_netlist(short_string_pair=True)
        try:
            with self.assertRaisesRegex(InvariantError, "shorted"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_wrong_hall_to_adc_channel_mapping_fails(self):
        path = make_netlist(wrong_channel_mapping=True)
        try:
            with self.assertRaisesRegex(InvariantError, "HALL_HE does not reach ADS131M08"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_auxiliary_circuit_change_requires_contract_review(self):
        path = make_netlist(aux_connected=True)
        try:
            with self.assertRaisesRegex(InvariantError, "channel 8 baseline changed"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_missing_hall_signal_fails(self):
        path = make_netlist()
        try:
            tree = ET.parse(path)
            nets = tree.getroot().find("./nets")
            for net in list(nets):
                if net.get("name") == "HALL_LB":
                    nets.remove(net)
            tree.write(path, encoding="utf-8", xml_declaration=True)
            with self.assertRaisesRegex(InvariantError, "HALL_LB is missing"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
