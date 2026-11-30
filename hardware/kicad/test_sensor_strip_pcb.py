"""Structural checks for the seven-string native Hall sensor-strip PCB."""

from pathlib import Path
import re
import unittest

PCB = Path(__file__).with_name("rev-a-sensor-strip.kicad_pcb")
CONTROLLER_PCB = Path(__file__).with_name("rev-a-controller.kicad_pcb")
SCHEMATIC = Path(__file__).with_name("rev-a-sensor-strip.kicad_sch")
CONTROLLER_SCHEMATIC = Path(__file__).with_name("rev-a-controller.kicad_sch")

def footprint_blocks(source: str) -> dict[str, str]:
    blocks: dict[str, str] = {}
    for match in re.finditer(r'\(footprint "[^"]+"', source):
        start = match.start()
        depth = 0
        quoted = False
        for index in range(start, len(source)):
            char = source[index]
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
                    block = source[start:index + 1]
                    ref = re.search(r'\(property "Reference" "([^"]+)"', block)
                    if ref:
                        blocks[ref.group(1)] = block
                    break
    return blocks

def pad_net(block: str, pad_number: int) -> str | None:
    match = re.search(
        rf'\(pad "{pad_number}" [^\n]*\(net \d+ "([^"]+)"\)\)',
        block,
    )
    return match.group(1) if match else None

class SensorStripPcbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = PCB.read_text(encoding="utf-8")
        cls.footprints = footprint_blocks(cls.source)
        cls.controller_footprints = footprint_blocks(
            CONTROLLER_PCB.read_text(encoding="utf-8")
        )
        cls.schematic = SCHEMATIC.read_text(encoding="utf-8")
        cls.controller_schematic = CONTROLLER_SCHEMATIC.read_text(encoding="utf-8")

    def test_exactly_seven_hall_sensors_and_seven_bypass_caps_exist(self) -> None:
        self.assertEqual({f"U_H{i}" for i in range(1, 8)},
                         {ref for ref in self.footprints if re.fullmatch(r"U_H[1-7]", ref)})
        self.assertEqual({f"C{100+i}" for i in range(7)},
                         {ref for ref in self.footprints if re.fullmatch(r"C10[0-6]", ref)})

    def test_schematic_contains_seven_sensor_and_bypass_instances(self) -> None:
        self.assertEqual(7, sum(f'"Reference" "U_H{i}"' in self.schematic for i in range(1, 8)))
        self.assertEqual(7, sum(f'"Reference" "C{100+i}"' in self.schematic for i in range(7)))
        self.assertIn('(label "AGND" (at 212.09 140.97', self.schematic)
        self.assertIn('(property "Value" "2x10_SENSOR_ARRAY"', self.schematic)
        self.assertIn('(property "Footprint" "MIDI_Pickup:PinSocket_2x10_P2.54mm"', self.schematic)
        self.assertIn('(label "AGND" (at 46.99 176.53', self.controller_schematic)

    def test_sensor_power_output_and_ground_pads_match_schematic(self) -> None:
        outputs = ["HALL_HE", "HALL_B", "HALL_G", "HALL_D",
                   "HALL_A", "HALL_LE", "HALL_LB"]
        for index, output in enumerate(outputs, start=1):
            block = self.footprints[f"U_H{index}"]
            self.assertEqual("/+3V3_A", pad_net(block, 1))
            self.assertEqual(f"/{output}", pad_net(block, 2))
            self.assertEqual("/AGND", pad_net(block, 3))

    def test_each_sensor_has_local_supply_bypass(self) -> None:
        for index in range(7):
            block = self.footprints[f"C{100+index}"]
            self.assertEqual("/+3V3_A", pad_net(block, 1))
            self.assertEqual("/AGND", pad_net(block, 2))

    def test_seven_sensor_centers_are_exactly_10_2_mm_apart(self) -> None:
        centers = []
        for index in range(1, 8):
            block = self.footprints[f"U_H{index}"]
            match = re.search(r'\(at ([0-9.]+) 5\.5 0\)', block)
            self.assertIsNotNone(match, f"missing placement for U_H{index}")
            centers.append(float(match.group(1)))
        self.assertEqual([10.2] * 6,
                         [round(b-a, 3) for a, b in zip(centers, centers[1:])])
        self.assertAlmostEqual(61.2, centers[-1] - centers[0], places=3)
        self.assertAlmostEqual(47.775, (centers[0] + centers[-1]) / 2, places=3)

    def test_sensor_connector_pinout_has_seven_outputs_and_returns(self) -> None:
        block = self.footprints["J1"]
        expected = {
            1: "/+3V3_A", 2: "/AGND", 3: "/HALL_HE", 4: "/AGND",
            5: "/HALL_B", 6: "/AGND", 7: "/HALL_G", 8: "/AGND",
            9: "/HALL_D", 10: "/AGND", 11: "/HALL_A", 12: "/AGND",
            13: "/HALL_LE", 14: "/AGND", 15: "/HALL_LB", 16: "/AGND",
            17: "/AGND", 18: "/AGND", 19: "/AGND", 20: "/AGND",
        }
        for pad, net in expected.items():
            self.assertEqual(net, pad_net(block, pad), f"J1 pad {pad}")

    def test_controller_connector_has_four_ground_returns(self) -> None:
        block = self.controller_footprints["J1"]
        self.assertEqual("/AGND", pad_net(block, 17))
        self.assertEqual("/AGND", pad_net(block, 18))
        self.assertEqual("/AGND", pad_net(block, 19))
        self.assertEqual("/AGND", pad_net(block, 20))

    def test_standard_seven_string_humbucker_mounting_interface(self) -> None:
        mounting = {ref: block for ref, block in self.footprints.items()
                    if ref in {"MH1", "MH2"}}
        self.assertEqual({"MH1", "MH2"}, set(mounting))
        positions = []
        for ref in ("MH1", "MH2"):
            block = mounting[ref]
            at = re.search(r'\(at ([0-9.]+) ([0-9.]+) 0\)', block)
            self.assertIsNotNone(at)
            positions.append((float(at.group(1)), float(at.group(2))))
            self.assertIn('(pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2)', block)
        self.assertAlmostEqual(89.5, positions[1][0] - positions[0][0], places=3)
        self.assertEqual(10.0, positions[0][1])
        self.assertEqual(positions[0][1], positions[1][1])

    def test_board_is_unrouted_and_has_seven_channel_outline(self) -> None:
        self.assertNotIn("(segment ", self.source)
        self.assertIn('(gr_rect (start 0 0) (end 95.55 20)', self.source)
        self.assertIn("10.2mm PITCH FIXED", self.source)
        self.assertIn("STANDARD 7-STRING HUMBUCKER MOUNT", self.source)
        self.assertNotIn("LEMO", self.source)
        self.assertNotIn("19-pin", self.source)

if __name__ == "__main__":
    unittest.main()
