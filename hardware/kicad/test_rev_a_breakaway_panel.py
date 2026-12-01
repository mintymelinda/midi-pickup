import json
import re
import unittest
from pathlib import Path


CAD_DIR = Path(__file__).resolve().parent
BOARD_PATH = CAD_DIR / "rev-a.kicad_pcb"
MANIFEST_PATH = CAD_DIR / "rev-a-breakaway-panel.json"


class RevABreakawayPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = BOARD_PATH.read_text(encoding="utf-8")
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    def test_panel_and_daughterboard_envelopes_keep_bridge_as_long_axis(self):
        self.assertEqual(self.manifest["panel_mm"], [95.55, 91.55])
        self.assertEqual(self.manifest["bridge_mm"], [95.55, 20.0])
        self.assertEqual(self.manifest["controller_mm"], [89.55, 64.55])
        self.assertGreater(self.manifest["panel_mm"][0], self.manifest["panel_mm"][1])

    def test_mousebite_tabs_and_sacrificial_rails_are_present(self):
        self.assertEqual(self.manifest["breakaway_tabs"], 10)
        self.assertEqual(self.manifest["mousebite_holes"], 30)
        self.assertEqual(self.manifest["mousebite_diameter_mm"], 0.5)
        self.assertEqual(self.manifest["mousebite_pitch_mm"], 0.8)
        self.assertEqual(self.manifest["sacrificial_material"], ["left rail", "right rail", "bottom rail"])
        self.assertEqual(self.manifest["profile_layer"], "Edge.Cuts")
        self.assertEqual(self.manifest["internal_route_layer"], "Dwgs.User")
        self.assertEqual(self.board.count('(property "Value" "MOUSEBITE_0.5MM"'), 30)

    def test_sensor_bridge_keeps_nine_hall_sensors_at_10_2_mm_pitch(self):
        blocks = re.findall(r'\(footprint "MIDI_Pickup:HallSensor_SOT23"(.*?)(?=\n\s*\(footprint |\Z)', self.board, re.S)
        self.assertEqual(len(blocks), 9)
        centers = []
        for block in blocks:
            match = re.search(r'^\s*\(at ([0-9.]+) ([0-9.]+)', block, re.M)
            self.assertIsNotNone(match)
            centers.append((float(match.group(1)), float(match.group(2))))
        centers.sort()
        self.assertTrue(all(abs((right[0] - left[0]) - 10.2) < 1e-6 for left, right in zip(centers, centers[1:])))

    def test_bridge_connector_and_unique_controller_header_refs_exist(self):
        refs = re.findall(r'\(property "Reference" "([^"]+)"', self.board)
        self.assertEqual(len(refs), len(set(refs)))
        self.assertEqual(refs.count("J2"), 1)
        self.assertIn("J8", refs)
        self.assertIn("J9", refs)
        self.assertIn("U10", refs)
        self.assertIn("U11", refs)

    def test_legacy_adc_and_hall_array_connector_are_removed(self):
        self.assertNotIn('"ADS131M08"', self.board)
        self.assertNotIn('(property "Reference" "U1"', self.board)
        self.assertNotIn('(property "Reference" "J1"', self.board)

    def test_panel_has_one_closed_profile_and_separate_internal_route_guides(self):
        edge_layers = re.findall(r'\(layer "Edge.Cuts"\)', self.board)
        route_layers = re.findall(r'\(layer "Dwgs.User"\)', self.board)
        self.assertEqual(len(edge_layers), 4)
        self.assertGreaterEqual(len(route_layers), 18)


if __name__ == "__main__":
    unittest.main()
