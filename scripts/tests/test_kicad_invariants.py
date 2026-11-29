import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_kicad_invariants import run_checks  # noqa: E402


def write_netlist(path, components, nets):
    root = ET.Element("export")
    component_root = ET.SubElement(root, "components")
    for ref, value in components.items():
        comp = ET.SubElement(component_root, "comp", ref=ref)
        ET.SubElement(comp, "value").text = value

    net_root = ET.SubElement(root, "nets")
    for name, nodes in nets.items():
        net = ET.SubElement(net_root, "net", name=name)
        for ref, pin in nodes:
            ET.SubElement(net, "node", ref=ref, pin=str(pin))

    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def fixture_paths(directory):
    controller_components = {
        "U1": "ADS131M08",
        "U2": "OPA320AIDBVR",
        "U3": "TPS7A2033PDBVR",
        "J1": "HALL ARRAY",
        "R1": "10k", "R2": "10k", "R4": "10k", "R5": "10k",
        "R3": "15R",
    }
    for index in range(7):
        controller_components.update({
            f"C{100 + index * 5}": "1.0uF",
            f"R{100 + index * 5}": "1M",
            f"R{101 + index * 5}": "1k",
            f"R{102 + index * 5}": "1k",
            f"C{101 + index * 5}": "10nF C0G",
        })

    controller_nets = {}

    def add(net, *nodes):
        controller_nets.setdefault(net, []).extend(nodes)

    add("+3V3_A", ("J1", 1), ("U1", 15), ("U1", 26), ("U2", 5), ("R1", 1), ("R4", 1), ("R5", 1))
    add("AGND", *(("J1", pin) for pin in (2, 4, 6, 8, 10, 12, 14, 16, 17, 18, 19, 20)))
    add("AGND", ("U1", 11), ("U1", 12), ("U1", 13), ("U1", 25), ("U1", 28), ("U2", 2), ("R2", 2))
    add("ADC_RESET", ("U1", 16), ("R4", 2))
    add("ADC_CS", ("U1", 17), ("R5", 2))
    add("VCM_DIV", ("U2", 3), ("R1", 2), ("R2", 1))
    for pin, net in {
        16: "ADC_RESET", 17: "ADC_CS", 18: "ADC_DRDY", 19: "ADC_SCK",
        20: "ADC_MISO", 21: "ADC_MOSI", 23: "ADC_CLKIN", 24: "ADC_CAP",
    }.items():
        add(net, ("U1", pin))
    add("+5V_USB", ("U3", 1), ("U3", 3))
    add("+3V3_A", ("U3", 5))
    add("AGND", ("U3", 2))
    add("VCM_BUF_RAW", ("U2", 1), ("U2", 4), ("R3", 1))
    add("VCM_1V65", ("R3", 2))
    add("unconnected-(U1-REFIN-Pad14)", ("U1", 14))
    add("unconnected-(U1-XTAL2-Pad22)", ("U1", 22))
    add("unconnected-(U1-NC-Pad27)", ("U1", 27))
    add("unconnected-(U3-NC-Pad4)", ("U3", 4))

    hall_order = ["HALL_HE", "HALL_B", "HALL_G", "HALL_D", "HALL_A", "HALL_LE", "HALL_LB"]
    adc_pins = {0: (29, 30), 1: (32, 31), 2: (1, 2), 3: (4, 3), 4: (5, 6), 5: (8, 7), 6: (9, 10)}
    for pin, signal in zip((3, 5, 7, 9, 11, 13, 15), hall_order):
        add(signal, ("J1", pin), (f"C{100 + hall_order.index(signal) * 5}", 1))
    for channel, (p_pin, n_pin) in adc_pins.items():
        offset = channel * 5
        source = f"CH{channel}_SRC"
        add(source, (f"C{100 + offset}", 2), (f"R{100 + offset}", 1), (f"R{101 + offset}", 1))
        add("VCM_1V65", (f"R{100 + offset}", 2), (f"R{102 + offset}", 1))
        add(f"ADC{channel}_P", ("U1", p_pin), (f"R{101 + offset}", 2), (f"C{101 + offset}", 1))
        add(f"ADC{channel}_N", ("U1", n_pin), (f"R{102 + offset}", 2), (f"C{101 + offset}", 2))

    controller_path = Path(directory) / "controller.xml"
    write_netlist(controller_path, controller_components, controller_nets)

    sensor_components = {"J1": "SENSOR STRIP OUTPUT"}
    sensor_nets = {}
    for index, signal in enumerate(hall_order, start=1):
        sensor_components[f"U_H{index}"] = "DRV5055A2QDBZR"
        sensor_components[f"C{99 + index}"] = "100nF X7R"
        sensor_nets.setdefault("+3V3_A", []).append((f"U_H{index}", 1))
        sensor_nets.setdefault(signal, []).append((f"U_H{index}", 2))
        sensor_nets.setdefault("AGND", []).append((f"U_H{index}", 3))

    sensor_path = Path(directory) / "sensor-strip.xml"
    write_netlist(sensor_path, sensor_components, sensor_nets)
    return controller_path, sensor_path


class KiCadInvariantTests(unittest.TestCase):
    def test_reference_netlists_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            controller, sensor = fixture_paths(directory)
            result = run_checks(controller, sensor)
        self.assertEqual(result["status"], "passed", result["errors"])

    def test_adc_channel_swap_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            controller, sensor = fixture_paths(directory)
            tree = ET.parse(controller)
            root = tree.getroot()
            net = root.find("./nets/net[@name='ADC0_P']")
            node = net.find("./node[@ref='U1'][@pin='29']")
            node.set("pin", "99")
            tree.write(controller, encoding="utf-8", xml_declaration=True)
            result = run_checks(controller, sensor)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("U1.29" in error for error in result["errors"]))

    def test_sensor_connector_pinout_is_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            controller, sensor = fixture_paths(directory)
            tree = ET.parse(controller)
            root = tree.getroot()
            net = root.find("./nets/net[@name='HALL_HE']")
            net.set("name", "HALL_HE_WRONG")
            tree.write(controller, encoding="utf-8", xml_declaration=True)
            result = run_checks(controller, sensor)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("J1.3" in error for error in result["errors"]))

    def test_channel_component_count_is_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            controller, sensor = fixture_paths(directory)
            tree = ET.parse(controller)
            root = tree.getroot()
            comp = root.find("./components/comp[@ref='C100']/value")
            comp.text = "2.2uF"
            tree.write(controller, encoding="utf-8", xml_declaration=True)
            result = run_checks(controller, sensor)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("Hall AC-coupling capacitors" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
