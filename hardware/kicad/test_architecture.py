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


def make_netlist(*, short_string_pair: bool = False, aux_connected: bool = False) -> Path:
    root = ET.Element("export")
    components = ET.SubElement(root, "components")
    component = ET.SubElement(components, "comp", {"ref": "U1"})
    ET.SubElement(component, "value").text = "ADS131M08"
    ET.SubElement(component, "footprint").text = "Package_QFP:TQFP-32_7x7mm_P0.8mm"

    nets = ET.SubElement(root, "nets")
    pin_to_net = {}
    for channel, (p_pin, n_pin) in ADC_PINS.items():
        p_net = f"ADC{channel}_P"
        n_net = p_net if short_string_pair and channel == 0 else f"ADC{channel}_N"
        pin_to_net[p_pin] = p_net
        pin_to_net[n_pin] = n_net

    pin_to_net[12] = "AUX_P" if aux_connected else "AGND"
    pin_to_net[11] = "AUX_N" if aux_connected else "AGND"

    grouped = {}
    for pin, name in pin_to_net.items():
        grouped.setdefault(name, []).append(("U1", str(pin)))
    for hall in HALL_NETS:
        grouped.setdefault(hall, []).append(("J1", str(3 + HALL_NETS.index(hall) * 2)))
    grouped["AGND"].extend([("U1", "13"), ("U1", "28")])
    grouped["+3V3_A"] = [("U2", "1")]
    grouped["VCM_1V65"] = [("U3", "1")]

    for index, (name, nodes) in enumerate(grouped.items(), start=1):
        net = ET.SubElement(nets, "net", {"code": str(index), "name": name})
        for ref, pin in nodes:
            ET.SubElement(net, "node", {"ref": ref, "pin": pin})

    handle = tempfile.NamedTemporaryFile("wb", suffix=".xml", delete=False)
    handle.write(ET.tostring(root, encoding="utf-8", xml_declaration=True))
    handle.close()
    return Path(handle.name)


class ArchitectureInvariantTests(unittest.TestCase):
    def test_current_rev_a_contract_passes(self):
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

    def test_short_positive_and_negative_input_fails(self):
        path = make_netlist(short_string_pair=True)
        try:
            with self.assertRaisesRegex(InvariantError, "shorted"):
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
            for net in tree.findall("./nets/net"):
                if net.get("name") == "HALL_LB":
                    tree.getroot().find("./nets").remove(net)
            tree.write(path, encoding="utf-8", xml_declaration=True)
            with self.assertRaisesRegex(InvariantError, "HALL_LB is missing"):
                inspect_netlist(path)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
