from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ROOT_SHEET = ROOT / "active-multipickup.kicad_sch"
HALL_SHEET = ROOT / "hall-adc-channel.kicad_sch"
AIN10_SHEET = ROOT / "ain10-rail-monitor.kicad_sch"
PROJECT = ROOT / "active-multipickup.kicad_pro"
SYMBOL_LIBRARY = ROOT / "MIDI.kicad_sym"
SYMBOL_TABLE = ROOT / "sym-lib-table"


def balanced_sexpr(source: str) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for character in source:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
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


def after_lib_symbols(source: str) -> str:
    start = source.index("(lib_symbols")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(source)):
        character = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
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
    raise AssertionError("lib_symbols block is unbalanced")


class ActiveSchematicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = ROOT_SHEET.read_text(encoding="utf-8")
        cls.hall = HALL_SHEET.read_text(encoding="utf-8")
        cls.ain10 = AIN10_SHEET.read_text(encoding="utf-8")

    def test_all_three_schematic_pages_are_balanced_and_present(self):
        for path, source in (
            (ROOT_SHEET, self.root),
            (HALL_SHEET, self.hall),
            (AIN10_SHEET, self.ain10),
        ):
            self.assertTrue(path.is_file(), str(path))
            self.assertTrue(balanced_sexpr(source), str(path))
            self.assertIn("(kicad_sch", source)
        self.assertIn('(paper "A2")', self.root)
        self.assertIn('(paper "A4")', self.hall)
        self.assertIn('(paper "A4")', self.ain10)

    def test_root_has_real_hierarchical_instances_for_hall_cell_and_ain10(self):
        self.assertIn('(property "Sheet file" "hall-adc-channel.kicad_sch"', self.root)
        self.assertIn('(property "Sheet file" "ain10-rail-monitor.kicad_sch"', self.root)
        for pin in ("V5_SENSOR", "GND", "AIN_P", "AIN_M", "AIN10P", "AIN10M"):
            self.assertIn(f'(pin "{pin}"', self.root)
        self.assertIn('(global_label "V5_SENSOR"', self.root)
        self.assertIn('(global_label "GND"', self.root)
        # Parent-level power rails use one label scope consistently; local/global
        # duplicates trigger same_local_global_label warnings in KiCad ERC.
        self.assertNotRegex(self.root, r'\(label "(?:V5_SENSOR|GND)"')
        self.assertGreaterEqual(self.root.count('(global_label "V5_SENSOR"'), 3)
        self.assertGreaterEqual(self.root.count('(global_label "GND"'), 16)
        self.assertIn("Repeat it eight more times", self.root)
        # Sheet-to-ADC connections are explicit wires, not labels placed at ADC pins.
        for wire in (
            '(wire (pts (xy 266.70 93.98) (xy 359.41 93.98))',
            '(wire (pts (xy 266.70 99.06) (xy 359.41 99.06))',
            '(wire (pts (xy 266.70 185.42) (xy 359.41 185.42))',
            '(wire (pts (xy 266.70 190.50) (xy 359.41 190.50))',
        ):
            self.assertIn(wire, self.root)
        self.assertNotRegex(self.root, r'\(label "AIN(?:[1-9]|10)[PM]"')

    def test_hall_channel_is_one_reusable_fully_wired_cell(self):
        self.assertEqual(self.hall.count('(property "Reference" "U101"'), 1)
        for reference in ("R201", "R202", "R301", "C101", "C201", "C202"):
            self.assertEqual(self.hall.count(f'(property "Reference" "{reference}"'), 1)
        for name in ("V5_SENSOR", "GND", "AIN_P", "AIN_M"):
            self.assertIn(f'(hierarchical_label "{name}"', self.hall)
        # Sensor output pin -> first series resistor -> midpoint -> second resistor -> AIN_P.
        for wire in (
            '(wire (pts (xy 68.58 76.20) (xy 97.79 76.20))',
            '(wire (pts (xy 105.41 76.20) (xy 127.00 76.20))',
            '(wire (pts (xy 127.00 76.20) (xy 148.59 76.20))',
            '(wire (pts (xy 156.21 76.20) (xy 177.80 76.20))',
            '(wire (pts (xy 177.80 76.20) (xy 196.85 76.20))',
            '(wire (pts (xy 127.00 76.20) (xy 127.00 80.01))',
            '(wire (pts (xy 177.80 76.20) (xy 177.80 80.01))',
            '(wire (pts (xy 165.10 110.49) (xy 176.53 110.49))',
        ):
            self.assertIn(wire, self.hall)
        self.assertIn('680 ohm (candidate)', self.hall)
        self.assertIn('3.3 nF (candidate)', self.hall)
        self.assertIn('1.47 kohm (candidate)', self.hall)
        self.assertNotIn('(label "HALL_OUT_1"', self.hall)
        self.assertNotIn('(label "AFE_MID_1"', self.hall)
        self.assertIn("Repeat this same hierarchical sheet eight more times", self.hall)

    def test_ain10_is_a_separate_real_divider_and_return_block(self):
        for reference in ("R310", "R311", "R312"):
            self.assertEqual(self.ain10.count(f'(property "Reference" "{reference}"'), 1)
        for name in ("V5_SENSOR", "AIN10P", "AIN10M", "GND"):
            self.assertIn(f'(hierarchical_label "{name}"', self.ain10)
        self.assertIn('(wire (pts (xy 45.72 76.20) (xy 72.39 76.20))', self.ain10)
        self.assertIn('(wire (pts (xy 80.01 76.20) (xy 107.95 76.20))', self.ain10)
        self.assertIn('(wire (pts (xy 107.95 76.20) (xy 120.65 76.20))', self.ain10)
        self.assertIn('(wire (pts (xy 128.27 76.20) (xy 168.91 76.20))', self.ain10)
        self.assertIn('(wire (pts (xy 128.27 110.49) (xy 168.91 110.49))', self.ain10)
        self.assertNotRegex(self.ain10, r'\(xy ([0-9.]+) ([0-9.]+)\) \(xy \1 \2\)')
        self.assertIn("10 k", self.ain10)
        self.assertIn("4.99 k", self.ain10)
        self.assertNotIn("HALL_OUT", self.ain10)

    def test_repeat_slots_are_explicitly_open_until_the_cell_is_instantiated_eight_more_times(self):
        # One Hall cell is active now; the eight further AIN pairs are explicitly NC
        # in this review view so they cannot be mistaken for connected channels.
        for y in (104.14,109.22,114.30,119.38,124.46,129.54,134.62,139.70,
                  144.78,149.86,154.94,160.02,165.10,170.18,175.26,180.34):
            self.assertIn(f'(no_connect (at 359.41 {y:.2f})', self.root)

    def test_custom_project_library_contains_every_symbol_used_in_the_hierarchy(self):
        self.assertTrue(PROJECT.is_file())
        self.assertTrue(SYMBOL_LIBRARY.is_file())
        self.assertTrue(SYMBOL_TABLE.is_file())
        library = SYMBOL_LIBRARY.read_text(encoding="utf-8")
        table = SYMBOL_TABLE.read_text(encoding="utf-8")
        self.assertIn("MIDI.kicad_sym", table)
        sources = (self.root, self.hall, self.ain10)
        used = set()
        for source in sources:
            used.update(re.findall(r'\(lib_id "MIDI:([^"]+)"', source))
        defined = set(re.findall(r'\(symbol "([^"]+)"', library))
        self.assertTrue(used)
        self.assertTrue(used.issubset(defined), sorted(used - defined))

    def test_all_connection_and_sheet_geometry_is_on_the_127_mm_grid(self):
        for path, source in (
            (ROOT_SHEET, self.root),
            (HALL_SHEET, self.hall),
            (AIN10_SHEET, self.ain10),
        ):
            coordinates = re.findall(
                r'\((?:at|xy|start|end)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)',
                after_lib_symbols(source),
            )
            self.assertGreater(len(coordinates), 20, str(path))
            for x_text, y_text in coordinates:
                for value in (float(x_text), float(y_text)):
                    self.assertAlmostEqual(
                        value / 1.27,
                        round(value / 1.27),
                        places=6,
                        msg=f"{path}: off-grid coordinate {value}",
                    )

    def test_component_reference_and_value_text_remain_horizontal(self):
        for path, source in ((HALL_SHEET, self.hall), (AIN10_SHEET, self.ain10)):
            sheet_objects = after_lib_symbols(source)
            # KiCad combines the symbol rotation and property angle. Their sum
            # must be horizontal modulo 180 degrees.
            symbol_blocks = re.findall(r'\(symbol \(lib_id "[^"]+"\)[\s\S]*?\n\)', sheet_objects)
            for block in symbol_blocks:
                instance = re.search(r'\(at [^ ]+ [^ ]+ (\d+)\)', block)
                if not instance:
                    continue
                symbol_angle = int(instance.group(1))
                for prop in re.finditer(r'\(property "(?:Reference|Value)" "[^"]+" \(at [^ ]+ [^ ]+ (\d+)\)', block):
                    property_angle = int(prop.group(1))
                    self.assertEqual(
                        (symbol_angle + property_angle) % 180,
                        0,
                        f"{path}: unreadable rotated property in {block[:180]}",
                    )
            for match in re.finditer(r'\(hierarchical_label "[^"]+" \(shape \w+\) \(at [^)]+ (\d+)\)', source):
                self.assertIn(match.group(1), ("0", "180"), f"{path}: vertical hierarchical label")
        self.assertIn('(xy 25.4 194.31)', self.hall)
        self.assertIn('(xy 226.06 194.31)', self.hall)

if __name__ == "__main__":
    unittest.main()
