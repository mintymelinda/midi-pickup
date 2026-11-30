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
    aux_connected: bool = True,
    wrong_channel_mapping: bool = False,
    wrong_controller_pin_map: bool = False,
    legacy_controller_footprint: bool = False,
    wrong_sensor_return_pin: bool = False,
    wrong_ambient_pin: bool = False,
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
    add_component("J1", "HALL ARRAY")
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
    for ref, value in (
        ("U4", "TMUX1136DGS"), ("U5", "OPA2320AIDR"), ("U6", "TMUX1136DGS"),
        ("J4", "SJ2-35894D-SMT-TR"), ("D200", "ESD341DPLR"), ("D201", "ESD341DPLR"),
        ("J5", "ENCODER 1"), ("J6", "ENCODER 2"), ("J7", "OLED I2C"),
    ):
        add_component(ref, value)
    for ref, value in {
        "R200": "1k", "R201": "1k", "R202": "1M", "R203": "1M",
        "R204": "10k", "R205": "10k", "R206": "10k 0.1%", "R207": "10k 0.1%",
        "R208": "10k", "R209": "10k", "R210": "1k", "R211": "1k",
        "R212": "10k", "R213": "100R", "R214": "10k", "R215": "10k", "R216": "10k",
        "C200": "10nF C0G", "C201": "10nF", "C202": "10nF", "C203": "100nF",
        "C204": "1nF", "C205": "100nF", "C206": "100nF", "C207": "100nF", "C208": "100nF",
        "R220": "1k", "R221": "1k", "R222": "1k", "R223": "1k", "R224": "1k", "R225": "1k",
        "R230": "10k", "R231": "10k", "R232": "10k", "R233": "10k", "R234": "10k", "R235": "10k",
        "C230": "10nF", "C231": "10nF", "C232": "10nF", "C233": "10nF", "C234": "10nF", "C235": "10nF",
        "R240": "4.7k", "R241": "4.7k",
    }.items():
        add_component(ref, value)

    for ref, footprint in (
        ("J4", "MIDI_Pickup:SameSky_SJ2-35894D-SMT"),
        ("D200", "MIDI_Pickup:ESD341_X2SON-2"),
        ("D201", "MIDI_Pickup:ESD341_X2SON-2"),
    ):
        component = next(x for x in components_node.findall("comp") if x.get("ref") == ref)
        component.find("footprint").text = footprint

    pin_to_net = {}
    for channel, (p_pin, n_pin) in ADC_PINS.items():
        p_net = f"ADC{channel}_P"
        n_net = p_net if short_string_pair and channel == 0 else f"ADC{channel}_N"
        pin_to_net[p_pin] = p_net
        pin_to_net[n_pin] = n_net

    pin_to_net[12] = "AUX_ADC_P" if aux_connected else "AGND"
    pin_to_net[11] = "AUX_ADC_N" if aux_connected else "AGND"
    grouped = {}

    def connect(ref: str, pin: str, net: str) -> None:
        grouped.setdefault(net, []).append((ref, pin))

    for pin, net in pin_to_net.items():
        connect("U1", str(pin), net)
    connect("U1", "13", "AGND")
    connect("U1", "28", "AGND")
    connect("U2", "1", "+3V3_A")
    connect("U3", "1", "VCM_1V65")

    connect("J1", "1", "+3V3_A")
    connect("J1", "2", "AGND")
    for pin in ("16", "18", "20"):
        connect("J1", pin, "AGND")
    connect("J1", "17", "AGND" if wrong_ambient_pin else "HALL_AMBIENT")
    connect("J1", "19", "HALL_8" if wrong_sensor_return_pin else "AGND")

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
        ("J3", "7"): "CAL_PWM",
        ("J3", "10"): "AUX_SOURCE_SEL",
        ("J3", "11"): "JACK_DETECT_N",
        ("J3", "12"): "MODULE_ID",
        ("J3", "13"): "AUX_AMBIENT_SEL",
        ("J2", "6"): "ENC1_A", ("J2", "7"): "ENC1_B", ("J2", "8"): "ENC1_SW",
        ("J2", "9"): "ENC2_A", ("J2", "10"): "ENC2_B", ("J2", "11"): "ENC2_SW",
        ("J3", "8"): "OLED_SDA", ("J3", "9"): "OLED_SCL",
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


    aux_connections = {
        "U4": {1:"AUX_SOURCE_SEL",2:"CAL_SW_P",3:"AGND",4:"CAL_SW_N",5:"AUX_SOURCE_SEL",6:"AUX_CW_N",7:"WITNESS_MUX_N",8:"+3V3_A",9:"WITNESS_MUX_P",10:"AUX_CW_P"},
        "U6": {1:"AUX_AMBIENT_SEL",2:"AUX_CW_P",3:"AGND",4:"AUX_CW_N",5:"AUX_AMBIENT_SEL",6:"AUX_MUX_N",7:"VCM_1V65",8:"+3V3_A",9:"HALL_AMBIENT",10:"AUX_MUX_P"},
        "U5": {1:"CAL_P",2:"CAL_P",3:"CAL_F2",4:"AGND",5:"VCM_1V65",6:"CAL_INV_SUM",7:"CAL_N",8:"+3V3_A"},
        "J4": {1:"SHIELD",2:"WITNESS_P",3:"WITNESS_N",4:"MODULE_ID",10:"JACK_DETECT_N"},
        "D200": {1:"WITNESS_P",2:"AGND"},
        "D201": {1:"WITNESS_N",2:"AGND"},
        "J5": {1:"ENC1_A_PANEL",2:"ENC1_B_PANEL",3:"ENC1_SW_PANEL",4:"AGND"},
        "J6": {1:"ENC2_A_PANEL",2:"ENC2_B_PANEL",3:"ENC2_SW_PANEL",4:"AGND"},
        "J7": {1:"+3V3_A",2:"AGND",3:"OLED_SDA",4:"OLED_SCL"},
    }
    for ref, pins in aux_connections.items():
        for pin, net in pins.items():
            connect(ref, str(pin), net)

    passive_connections = {
        "R200": ("AUX_MUX_P", "AUX_ADC_P"), "R201": ("AUX_MUX_N", "AUX_ADC_N"),
        "R215": ("AUX_SOURCE_SEL", "+3V3_A"), "R216": ("AUX_AMBIENT_SEL", "+3V3_A"),
        "R202": ("AUX_ADC_P", "VCM_1V65"), "R203": ("AUX_ADC_N", "VCM_1V65"),
        "C200": ("AUX_ADC_P", "AUX_ADC_N"), "R204": ("CAL_PWM", "CAL_F1"),
        "R205": ("CAL_F1", "CAL_F2"), "C201": ("CAL_F1", "VCM_1V65"),
        "C202": ("CAL_F2", "VCM_1V65"), "R206": ("CAL_P", "CAL_INV_SUM"),
        "R207": ("CAL_N", "CAL_INV_SUM"), "R208": ("CAL_P", "CAL_SW_P"),
        "R209": ("CAL_N", "CAL_SW_N"), "R210": ("WITNESS_P", "WITNESS_MUX_P"),
        "R211": ("WITNESS_N", "WITNESS_MUX_N"), "R212": ("+3V3_A", "MODULE_ID"),
        "R213": ("SHIELD", "AGND"), "R214": ("+3V3_A", "JACK_DETECT_N"),
        "C203": ("MODULE_ID", "AGND"), "C204": ("SHIELD", "AGND"),
        "C205": ("JACK_DETECT_N", "AGND"), "C206": ("+3V3_A", "AGND"),
        "C207": ("+3V3_A", "AGND"), "C208": ("+3V3_A", "AGND"),
        "R220": ("ENC1_A_PANEL", "ENC1_A"), "R221": ("ENC1_B_PANEL", "ENC1_B"),
        "R222": ("ENC1_SW_PANEL", "ENC1_SW"), "R223": ("ENC2_A_PANEL", "ENC2_A"),
        "R224": ("ENC2_B_PANEL", "ENC2_B"), "R225": ("ENC2_SW_PANEL", "ENC2_SW"),
        "R230": ("+3V3_A", "ENC1_A"), "R231": ("+3V3_A", "ENC1_B"),
        "R232": ("+3V3_A", "ENC1_SW"), "R233": ("+3V3_A", "ENC2_A"),
        "R234": ("+3V3_A", "ENC2_B"), "R235": ("+3V3_A", "ENC2_SW"),
        "C230": ("ENC1_A", "AGND"), "C231": ("ENC1_B", "AGND"),
        "C232": ("ENC1_SW", "AGND"), "C233": ("ENC2_A", "AGND"),
        "C234": ("ENC2_B", "AGND"), "C235": ("ENC2_SW", "AGND"),
        "R240": ("+3V3_A", "OLED_SDA"), "R241": ("+3V3_A", "OLED_SCL"),
    }
    for ref, (net1, net2) in passive_connections.items():
        connect(ref, "1", net1)
        connect(ref, "2", net2)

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
            "selectable_differential_ambient_calibration_or_witness",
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
        self.assertEqual(
            report["controller"]["controller_ui_gpio_map"],
            {
                "J3.7": "CAL_PWM",
                "J3.10": "AUX_SOURCE_SEL",
                "J3.11": "JACK_DETECT_N",
                "J3.12": "MODULE_ID",
            "J3.13": "AUX_AMBIENT_SEL",
                "J2.6": "ENC1_A", "J2.7": "ENC1_B", "J2.8": "ENC1_SW",
                "J2.9": "ENC2_A", "J2.10": "ENC2_B", "J2.11": "ENC2_SW",
                "J3.8": "OLED_SDA", "J3.9": "OLED_SCL",
            },
        )
        for channel in report["string_channels"]:
            self.assertEqual(len(channel["signal_path_components"]), 2)
            self.assertTrue(any(x["ref"].startswith("C") for x in channel["signal_path_components"]))
            self.assertTrue(any(x["ref"].startswith("R") for x in channel["signal_path_components"]))

    def test_native_sensor_connector_pin_19_is_ground_not_an_eighth_string(self):
        path = make_netlist(wrong_sensor_return_pin=True)
        try:
            with self.assertRaisesRegex(InvariantError, "J1 pin 19 must be AGND"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_native_sensor_connector_pin_17_is_ambient(self):
        path = make_netlist(wrong_ambient_pin=True)
        try:
            with self.assertRaisesRegex(InvariantError, "J1 pin 17 must be HALL_AMBIENT"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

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

    def test_grounded_auxiliary_input_fails(self):
        path = make_netlist(aux_connected=False)
        try:
            with self.assertRaisesRegex(InvariantError, "channel 8 must be a distinct"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_channel_8_requires_all_selector_and_calibration_connections(self):
        path = make_netlist()
        try:
            tree = ET.parse(path)
            nets = tree.getroot().find("./nets")
            for net in list(nets):
                if net.get("name") == "AUX_SOURCE_SEL":
                    for node in list(net):
                        if node.get("ref") == "U4" and node.get("pin") == "5":
                            net.remove(node)
            tree.write(path, encoding="utf-8", xml_declaration=True)
            with self.assertRaisesRegex(InvariantError, "TMUX1136 U4 pin 5"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)

    def test_ambient_mux_requires_both_ambient_and_vcm_legs(self):
        path = make_netlist()
        try:
            tree = ET.parse(path)
            nets = tree.getroot().find("./nets")
            for net in list(nets):
                if net.get("name") == "HALL_AMBIENT":
                    for node in list(net):
                        if node.get("ref") == "U6" and node.get("pin") == "9":
                            net.remove(node)
            tree.write(path, encoding="utf-8", xml_declaration=True)
            with self.assertRaisesRegex(InvariantError, "ambient source mux U6 pin 9"):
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
