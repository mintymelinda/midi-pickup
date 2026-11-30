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
        escaped = False
        for end in range(start, len(text)):
            char = text[end]
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\\\":
                    escaped = True
                elif char == '"':
                    quoted = False
                continue
            if char == '"':
                quoted = True
            elif char == "(":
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
        self.assertEqual(list(centres), [f"U_H{i}" for i in range(1, 10)])
        values = list(centres.values())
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
        self.assertIn('(label "HALL_AMBIENT" (at 212.09 140.97 180)', schematic)
        self.assertNotIn("HALL_8", pcb + schematic)

    def test_pin_17_is_ambient_and_pin_19_remains_ground(self):
        pcb = PCB.read_text()
        j1 = next(item for item in forms(pcb, "footprint")
                  if '(property "Reference" "J1"' in item)
        self.assertRegex(j1, r'\(pad "17"[^\n]*\(net 12 "/HALL_AMBIENT"\)')
        self.assertRegex(j1, r'\(pad "19"[^\n]*\(net 2 "/AGND"\)')

    def test_pickup_outline_and_mounting_reference_are_preserved(self):
        pcb = PCB.read_text()
        self.assertIn("(gr_rect (start 0 0) (end 95.55 20)", pcb)
        self.assertIn("STANDARD 7-STRING HUMBUCKER MOUNT", pcb)


if __name__ == "__main__":
    unittest.main()
