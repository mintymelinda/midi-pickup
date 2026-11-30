"""Structural checks for the nine-sensor Hall strip and its controller interface."""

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
        escaped = False
        for index in range(start, len(source)):
            char = source[index]
            if quoted:
                if escaped:
                    escaped = False
                elif char == chr(92):
                    escaped = True
                elif char == chr(92):
                    quoted = False
                continue
            if char == '"':
                quoted = True
                elif char == chr(92):
                depth += 1
                elif char == chr(92):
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
        rf'\\(pad "{pad_number}" [\\s\\S]*?\\(net \\d+ "([^"]+)"\\)\\)',
        block,
    )
    return match.group(1) if match else None


class SensorStripPcbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = PCB.read_text(encoding="utf-8")
        cls.footprints = footprint_blocks(cls.source)
        cls.controller_footprints = footprint_blocks(CONTROLLER_PCB.read_text(encoding="utf-8"))
        cls.schematic = SCHEMATIC.read_text(encoding="utf-8")
        cls.controller_schematic = CONTROLLER_SCHEMATIC.read_text(encoding="utf-8")

    def test_exactly_nine_hall_sensors_and_nine_bypass_caps_exist(self) -> None:
        self.assertEqual({f"U_H{i}" for i in range(1, 10)},
                         {r for r in self.footprints if re.fullmatch(r"U_H[1-9]", r)})
        self.assertEqual({f"C{100+i}" for i in range(9)},
                         {r for r in self.footprints if re.fullmatch(r"C10[0-8]", r)})

    def test_schematic_contains_nine_sensor_and_bypass_instances(self) -> None:
        self.assertEqual(9, sum(f'"Reference" "U_H{i}"' in self.schematic for i in range(1, 10)))
        self.assertEqual(9, sum(f'"Reference" "C{100+i}"' in self.schematic for i in range(9)))
        self.assertIn('(label "HALL_AMBIENT" (at 212.09 140.97 180)', self.schematic)
        self.assertIn('(property "Value" "2x10_SENSOR_ARRAY"', self.schematic)

    def test_seven_middle_sensor_outputs_remain_independent(self) -> None:
        outputs = ["HALL_HE", "HALL_B", "HALL_G", "HALL_D",
                   "HALL_A", "HALL_LE", "HALL_LB"]
        for index, output in enumerate(outputs, start=2):
            block = self.footprints[f"U_H{index}"]
            self.assertEqual("/+3V3_A", pad_net(block, 1))
            self.assertEqual(f"/{output}", pad_net(block, 2))
            self.assertEqual("/AGND", pad_net(block, 3))

    def test_outer_sensor_outputs_feed_matched_resistor_average(self) -> None:
        self.assertEqual("/HALL_AMB_L", pad_net(self.footprints["U_H1"], 2))
        self.assertEqual("/HALL_AMB_R", pad_net(self.footprints["U_H9"], 2))
        self.assertEqual("/HALL_AMB_L", pad_net(self.footprints["R100"], 1))
        self.assertEqual("/HALL_AMBIENT", pad_net(self.footprints["R100"], 2))
        self.assertEqual("/HALL_AMB_R", pad_net(self.footprints["R101"], 1))
        self.assertEqual("/HALL_AMBIENT", pad_net(self.footprints["R101"], 2))
        self.assertIn('(property "Value" "10k 0.1%"', self.footprints["R100"])
        self.assertIn('(property "Value" "10k 0.1%"', self.footprints["R101"])

    def test_each_sensor_has_local_supply_bypass(self) -> None:
        for index in range(9):
            block = self.footprints[f"C{100+index}"]
            self.assertEqual("/+3V3_A", pad_net(block, 1))
            self.assertEqual("/AGND", pad_net(block, 2))

    def test_nine_sensor_centers_are_evenly_spaced(self) -> None:
        centers = []
        for index in range(1, 10):
            block = self.footprints[f"U_H{index}"]
            match = re.search(r'\(at ([0-9.]+) 5\.5 0\)', block)
            self.assertIsNotNone(match, f"missing placement for U_H{index}")
            centers.append(float(match.group(1)))
        self.assertEqual([10.2] * 8,
                         [round(b-a, 3) for a, b in zip(centers, centers[1:])])
        self.assertAlmostEqual(81.6, centers[-1] - centers[0], places=3)
        self.assertAlmostEqual(47.775, (centers[0] + centers[-1]) / 2, places=3)

    def test_sensor_connector_pinout_has_seven_outputs_ambient_and_returns(self) -> None:
        block = self.footprints["J1"]
        expected = {
            1: "/+3V3_A", 2: "/AGND", 3: "/HALL_HE", 4: "/AGND",
            5: "/HALL_B", 6: "/AGND", 7: "/HALL_G", 8: "/AGND",
            9: "/HALL_D", 10: "/AGND", 11: "/HALL_A", 12: "/AGND",
            13: "/HALL_LE", 14: "/AGND", 15: "/HALL_LB", 16: "/AGND",
            17: "/HALL_AMBIENT", 18: "/AGND", 19: "/AGND", 20: "/AGND",
        }
        for pad, net in expected.items():
            self.assertEqual(net, pad_net(block, pad), f"J1 pad {pad}")

    def test_controller_connector_pin_17_is_ambient_and_other_returns_stay_ground(self) -> None:
        block = self.controller_footprints["J1"]
        self.assertEqual("/HALL_AMBIENT", pad_net(block, 17))
        for pin in (18, 19, 20):
            self.assertEqual("/AGND", pad_net(block, pin))

    def test_standard_seven_string_humbucker_mounting_interface(self) -> None:
        positions = []
        for ref in ("MH1", "MH2"):
            block = self.footprints[ref]
            at = re.search(r'\(at ([0-9.]+) ([0-9.]+) 0\)', block)
            self.assertIsNotNone(at)
            positions.append((float(at.group(1)), float(at.group(2))))
            self.assertIn('(pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2)', block)
        self.assertAlmostEqual(89.5, positions[1][0] - positions[0][0], places=3)
        self.assertEqual(10.0, positions[0][1])
        self.assertEqual(positions[0][1], positions[1][1])

    def test_board_is_unrouted_and_keeps_mounting_outline(self) -> None:
        self.assertNotIn("(segment ", self.source)
        self.assertIn('(gr_rect (start 0 0) (end 95.55 20)', self.source)
        self.assertIn("10.2mm PITCH FIXED", self.source)
        self.assertIn("STANDARD 7-STRING HUMBUCKER MOUNT", self.source)
        self.assertNotIn("LEMO", self.source)
        self.assertNotIn("19-pin", self.source)


if __name__ == "__main__":
    unittest.main()
