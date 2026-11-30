from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PCB = ROOT / "rev-a-sensor-strip.kicad_pcb"
SCHEMATIC = ROOT / "rev-a-sensor-strip.kicad_sch"


def forms(text: str, kind: str) -> list[str]:
    found = []
    needle = f"({kind} "
    pos = 0
    while (start := text.find(needle, pos)) >= 0:
        depth = 0
        quoted = False
        for end in range(start, len(text)):
            char = text[end]
            if char == '"':
                quoted = not quoted
                continue
            if quoted:
                continue
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    found.append(text[start:end + 1])
                    pos = end + 1
                    break
        else:
            raise AssertionError(f"unbalanced {kind} form")
    return found


class NineSensorStripTests(unittest.TestCase):
    def test_exactly_nine_sensor_and_bypass_footprints(self):
        footprints = forms(PCB.read_text(), "footprint")
        refs = [re.search(r'\(property "Reference" "([^"]+)"', item).group(1)
                for item in footprints]
        self.assertEqual({f"U_H{i}" for i in range(1, 10)},
                         {r for r in refs if re.fullmatch(r"U_H[1-9]", r)})
        self.assertEqual({f"C{100+i}" for i in range(9)},
                         {r for r in refs if re.fullmatch(r"C10[0-8]", r)})
        self.assertEqual({"R100", "R101"}, {r for r in refs if r in {"R100", "R101"}})

    def test_nine_sensor_centres_are_evenly_spaced_and_centered(self):
        footprints = forms(PCB.read_text(), "footprint")
        centres = {}
        for item in footprints:
            ref = re.search(r'\(property "Reference" "(U_H[1-9])"', item)
            if ref:
                at = re.search(r"\(at ([0-9.]+) ([0-9.]+)", item)
                centres[ref.group(1)] = float(at.group(1))
        values = [centres[f"U_H{i}"] for i in range(1, 10)]
        expected = [6.975, 17.175, 27.375, 37.575, 47.775,
                    57.975, 68.175, 78.375, 88.575]
        self.assertEqual(values, expected)
        self.assertTrue(all(abs((b-a)-10.2) < 1e-9 for a, b in zip(values, values[1:])))
        self.assertAlmostEqual(47.775, (values[0] + values[-1]) / 2, places=3)

    def test_outer_sensors_are_averaged_to_connector_pin_17(self):
        pcb = PCB.read_text()
        schematic = SCHEMATIC.read_text()
        self.assertIn('(property "Reference" "U_H1"', pcb)
        self.assertIn('(property "Reference" "U_H9"', pcb)
        self.assertIn('(net 10 "/HALL_AMB_L")', pcb)
        self.assertIn('(net 11 "/HALL_AMB_R")', pcb)
        self.assertIn('(net 12 "/HALL_AMBIENT")', pcb)
        self.assertIn('(property "Reference" "R100"', pcb)
        self.assertIn('(property "Reference" "R101"', pcb)
        self.assertIn('(label "HALL_AMBIENT" (at 212.09 138.43 180)', schematic)
        self.assertNotIn("HALL_8", pcb + schematic)

    def test_pin_17_is_ambient_and_pin_19_remains_ground(self):
        pcb = PCB.read_text()
        j1 = next(item for item in forms(pcb, "footprint")
                  if '(property "Reference" "J1"' in item)
        self.assertRegex(j1, r'\(pad "17"[^\n]*\(net 12 "/HALL_AMBIENT"\)')
        self.assertRegex(j1, r'\(pad "19"[^\n]*\(net 2 "/AGND"\)')


    @staticmethod
    def footprint_by_ref(footprints, reference):
        return next(item for item in footprints
                    if f'(property "Reference" "{reference}"' in item)

    @staticmethod
    def pad_net_map(footprint):
        result = {}
        for pad in forms(footprint, "pad"):
            number = re.search(r'\(pad "([^"]+)"', pad).group(1)
            net = re.search(r'\(net \d+ "([^"]+)"\)', pad)
            if net:
                result[number] = net.group(1)
        return result

    def test_sensor_outputs_and_local_bypass_are_electrically_mapped(self):
        footprints = forms(PCB.read_text(), "footprint")
        string_nets = {
            2: "/HALL_HE", 3: "/HALL_B", 4: "/HALL_G", 5: "/HALL_D",
            6: "/HALL_A", 7: "/HALL_LE", 8: "/HALL_LB",
        }
        for index in range(1, 10):
            sensor = self.footprint_by_ref(footprints, f"U_H{index}")
            expected_output = (
                "/HALL_AMB_L" if index == 1 else
                "/HALL_AMB_R" if index == 9 else
                string_nets[index]
            )
            self.assertEqual(
                {"1": "/+3V3_A", "2": expected_output, "3": "/AGND"},
                self.pad_net_map(sensor),
                f"U_H{index} pin mapping",
            )
            bypass = self.footprint_by_ref(footprints, f"C{99 + index}")
            self.assertEqual(
                {"1": "/+3V3_A", "2": "/AGND"},
                self.pad_net_map(bypass),
                f"C{99 + index} local 100 nF bypass",
            )

    def test_ambient_average_resistors_are_separate_matched_legs(self):
        footprints = forms(PCB.read_text(), "footprint")
        expected = {
            "R100": {"/HALL_AMB_L", "/HALL_AMBIENT"},
            "R101": {"/HALL_AMB_R", "/HALL_AMBIENT"},
        }
        for reference, nets in expected.items():
            resistor = self.footprint_by_ref(footprints, reference)
            self.assertEqual(nets, set(self.pad_net_map(resistor).values()))
            self.assertIn("10k 0.1%", resistor)

    def test_all_sensor_strip_connector_pads_match_the_controller_pinout(self):
        footprints = forms(PCB.read_text(), "footprint")
        connector = self.footprint_by_ref(footprints, "J1")
        expected = {
            "1": "/+3V3_A", "2": "/AGND",
            "3": "/HALL_HE", "4": "/AGND",
            "5": "/HALL_B", "6": "/AGND",
            "7": "/HALL_G", "8": "/AGND",
            "9": "/HALL_D", "10": "/AGND",
            "11": "/HALL_A", "12": "/AGND",
            "13": "/HALL_LE", "14": "/AGND",
            "15": "/HALL_LB", "16": "/AGND",
            "17": "/HALL_AMBIENT", "18": "/AGND",
            "19": "/AGND", "20": "/AGND",
        }
        self.assertEqual(expected, self.pad_net_map(connector))

    def test_ambient_resistor_footprints_have_unique_sensor_strip_identity(self):
        footprints = forms(PCB.read_text(), "footprint")
        ids = [re.search(r'\(uuid "([^"]+)"\)', item).group(1)
               for item in footprints]
        self.assertEqual(len(ids), len(set(ids)), "PCB footprint UUIDs must be unique")
        for reference, symbol_uuid in (("R100", "00000000-0000-4000-8000-000000000d0f"),
                                       ("R101", "00000000-0000-4000-8000-000000000d12")):
            footprint = self.footprint_by_ref(footprints, reference)
            self.assertIn('(sheetfile "rev-a-sensor-strip.kicad_sch")', footprint)
            self.assertIn(
                f'(path "/00000000-0000-4000-8000-000000000bb8/{symbol_uuid}")',
                footprint,
            )

    def test_pickup_outline_and_mounting_reference_are_preserved(self):
        pcb = PCB.read_text()
        self.assertIn("(gr_rect (start 0 0) (end 95.55 20)", pcb)
        self.assertIn("STANDARD 7-STRING HUMBUCKER MOUNT", pcb)


if __name__ == "__main__":
    unittest.main()
