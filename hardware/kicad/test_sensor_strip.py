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
                elif char == "\\":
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


class SevenStringSensorStripTests(unittest.TestCase):
    def test_exactly_seven_sensor_and_bypass_footprints(self):
        text = PCB.read_text()
        footprints = forms(text, "footprint")
        refs = [
            re.search(r'\(property "Reference" "([^"]+)"', item).group(1)
            for item in footprints
        ]
        self.assertEqual([r for r in refs if re.fullmatch(r"U_H[1-8]", r)],
                         [f"U_H{i}" for i in range(1, 8)])
        self.assertEqual([r for r in refs if re.fullmatch(r"C10[0-7]", r)],
                         [f"C{i}" for i in range(100, 107)])

    def test_string_sensor_centres_are_seven_at_10_point_2_mm_pitch(self):
        footprints = forms(PCB.read_text(), "footprint")
        centres = {}
        for item in footprints:
            ref = re.search(r'\(property "Reference" "(U_H[1-8])"', item)
            if ref:
                at = re.search(r"\(at ([0-9.]+) ([0-9.]+)", item)
                centres[ref.group(1)] = float(at.group(1))
        self.assertEqual(list(centres), [f"U_H{i}" for i in range(1, 8)])
        values = list(centres.values())
        self.assertEqual(values, [17.175, 27.375, 37.575, 47.775, 57.975, 68.175, 78.375])
        self.assertTrue(all(abs((b - a) - 10.2) < 1e-9 for a, b in zip(values, values[1:])))

    def test_pin_19_is_agnd_and_no_hall_8_net_exists(self):
        pcb = PCB.read_text()
        schematic = SCHEMATIC.read_text()
        self.assertNotIn("HALL_8", pcb)
        self.assertNotIn("HALL_8", schematic)
        j1 = next(item for item in forms(pcb, "footprint")
                  if '(property "Reference" "J1"' in item)
        self.assertRegex(j1, r'\(pad "19"[^\n]*\(net 2 "/AGND"\)')
        self.assertIn('(label "AGND" (at 212.09 140.97 180)', schematic)

    def test_pickup_board_outline_is_95_point_55_by_20_mm(self):
        self.assertIn("(gr_rect (start 0 0) (end 95.55 20)", PCB.read_text())


if __name__ == "__main__":
    unittest.main()
