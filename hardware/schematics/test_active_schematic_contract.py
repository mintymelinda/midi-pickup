from __future__ import annotations

import re
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SCHEMATIC = ROOT / "active-multipickup.kicad_sch"
PROJECT = ROOT / "active-multipickup.kicad_pro"
SYMBOL_LIBRARY = ROOT / "MIDI.kicad_sym"
SYMBOL_TABLE = ROOT / "sym-lib-table"


def _balanced_sexpr(source: str) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for character in source:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0 and not in_string


def _after_lib_symbols(source: str) -> str:
    start = source.index("(lib_symbols")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(source)):
        character = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return source[index + 1 :]
    raise AssertionError("lib_symbols block is not balanced")


class ActiveSchematicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SCHEMATIC.read_text(encoding="utf-8")
        cls.sheet = _after_lib_symbols(cls.source)
        cls.labels = Counter(re.findall(r'\(label "([^"]+)"', cls.source))
        cls.references = re.findall(r'\(property "Reference" "([^"]+)"', cls.sheet)

    def test_kicad_file_is_balanced_and_uses_a3_detail_sheet(self):
        self.assertTrue(_balanced_sexpr(self.source))
        self.assertIn("(kicad_sch", self.source)
        self.assertIn('(paper "A3")', self.source)
        self.assertIn('(title "Hall-to-ADC Input Design")', self.source)
        self.assertIn('(rev "0.2 - channel detail")', self.source)

    def test_active_project_and_symbol_library_are_self_contained(self):
        self.assertTrue(PROJECT.is_file())
        self.assertTrue(SYMBOL_LIBRARY.is_file())
        self.assertTrue(SYMBOL_TABLE.is_file())
        library = SYMBOL_LIBRARY.read_text(encoding="utf-8")
        table = SYMBOL_TABLE.read_text(encoding="utf-8")
        used_symbols = set(re.findall(r'\(lib_id "MIDI:([^"]+)"', self.sheet))
        library_symbols = set(re.findall(r'\(symbol "([^"]+)"', library))
        self.assertEqual(
            used_symbols,
            {"DRV5055", "R", "R_VERTICAL", "C_SHUNT", "ADS9324_AIN1_PAIR", "ADS9324_AIN10_PAIR"},
        )
        self.assertTrue(used_symbols.issubset(library_symbols))
        self.assertIn('(lib (name "MIDI")', table)
        self.assertIn("MIDI.kicad_sym", table)
        self.assertNotIn("ADS131M08", library)
        self.assertNotIn("OPA320", library)

    def test_one_complete_hall_channel_is_drawn_and_declared_reusable_nine_times(self):
        expected = {"U101", "C101", "R201", "C201", "R202", "C202", "R301", "J101"}
        actual = set(self.references)
        self.assertTrue(expected.issubset(actual))
        self.assertEqual(len(expected), 8)
        self.assertEqual(len(re.findall(r'\(symbol \(lib_id ', self.sheet)), 12)
        self.assertEqual(len(re.findall(r'\(wire \(pts ', self.sheet)), 26)
        self.assertIn("Repeat this complete channel cell eight more times", self.sheet)
        self.assertNotIn('(label "HALL_OUT', self.sheet)
        self.assertNotIn('(label "AFE_MID', self.sheet)
        self.assertIn('(name "AIN1P"', self.source)
        self.assertIn('(name "AIN1M"', self.source)

    def test_hall_cell_uses_actual_wires_for_sensor_bypass_and_two_pole_afe(self):
        required_wire_fragments = (
            "(xy 43.18 68.58) (xy 53.34 68.58)",
            "(xy 53.34 68.58) (xy 53.34 91.44)",
            "(xy 43.18 86.36) (xy 43.18 127)",
            "(xy 68.58 93.98) (xy 111.76 93.98)",
            "(xy 119.38 93.98) (xy 160.02 93.98)",
            "(xy 160.02 93.98) (xy 207.01 93.98)",
            "(xy 214.63 93.98) (xy 260.35 93.98)",
            "(xy 260.35 93.98) (xy 330.2 93.98)",
            "(xy 330.2 101.6) (xy 302.26 101.6)",
        )
        for fragment in required_wire_fragments:
            self.assertIn(fragment, self.sheet)
        self.assertEqual(self.labels["V5_SENSOR"], 2)
        self.assertEqual(self.labels["GND"], 6)
        self.assertGreaterEqual(len(re.findall(r'\(junction ', self.sheet)), 4)

    def test_ain10_monitor_is_a_separate_fully_wired_block(self):
        expected = {"R310", "R311", "R312", "J110"}
        self.assertTrue(expected.issubset(set(self.references)))
        self.assertIn("AIN10 - INDEPENDENT SENSOR-RAIL MONITOR", self.sheet)
        self.assertIn('(name "AIN10P"', self.source)
        self.assertIn('(name "AIN10M"', self.source)
        for fragment in (
            "(xy 115.57 198.12) (xy 115.57 204.47)",
            "(xy 115.57 212.09) (xy 115.57 222.25)",
            "(xy 115.57 222.25) (xy 330.2 222.25)",
            "(xy 115.57 238.76) (xy 115.57 254)",
            "(xy 330.2 229.87) (xy 302.26 229.87)",
            "(xy 302.26 246.38) (xy 302.26 254)",
        ):
            self.assertIn(fragment, self.sheet)
        self.assertIn("not part of the repeated Hall cell", self.sheet)

    def test_sheet_frames_contain_the_two_circuit_blocks_and_their_notes(self):
        self.assertEqual(self.sheet.count("(polyline (pts"), 2)
        self.assertIn("REUSABLE HALL-TO-ADC CHANNEL", self.sheet)
        self.assertIn("AIN10 - INDEPENDENT SENSOR-RAIL MONITOR", self.sheet)
        self.assertIn("All internal connections are drawn as wires", self.sheet)
        self.assertIn("Dedicated monitor block", self.sheet)

    def test_all_sheet_level_coordinates_are_on_the_127_mm_grid(self):
        coordinates = re.findall(
            r'\((?:at|xy|start|end)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)(?=[\s)])',
            self.sheet,
        )
        self.assertGreater(len(coordinates), 100)
        for x_text, y_text in coordinates:
            for value in (float(x_text), float(y_text)):
                self.assertAlmostEqual(
                    value / 1.27,
                    round(value / 1.27),
                    places=6,
                    msg=f"off-grid coordinate {value}",
                )

    def test_component_reference_and_value_text_is_horizontal(self):
        property_angles = re.findall(
            r'\(property "(?:Reference|Value)" "[^"]+" \(at -?\d+(?:\.\d+)? -?\d+(?:\.\d+)? (-?\d+)\)',
            self.sheet,
        )
        self.assertGreaterEqual(len(property_angles), 20)
        self.assertEqual(set(property_angles), {"0"})

    def test_logical_adc_boundaries_do_not_claim_physical_package_pins(self):
        self.assertIn("logical ADC input boundary only", self.source)
        self.assertIn("not a physical connector or package pin map", self.source)
        self.assertIn('(number "L01"', self.source)
        self.assertIn('(number "L02"', self.source)
        self.assertIn('(number "L19"', self.source)
        self.assertIn('(number "L20"', self.source)
        self.assertEqual(self.sheet.count("(no_connect "), 0)
        self.assertNotIn("Rev A", self.source)
        self.assertNotIn("rev-a-", self.source.lower())


if __name__ == "__main__":
    unittest.main()
