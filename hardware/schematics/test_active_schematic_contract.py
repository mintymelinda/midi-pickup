from __future__ import annotations

import re
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SCHEMATIC = ROOT / "active-multipickup.kicad_sch"
PROJECT = ROOT / "Active_MIDI_Pickup.kicad_pro"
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


class ActiveSchematicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SCHEMATIC.read_text(encoding="utf-8")
        cls.labels = Counter(re.findall(r'\(label "([^"]+)"', cls.source))

    def test_kicad_sexpression_is_balanced_and_declares_a2_sheet(self):
        self.assertTrue(_balanced_sexpr(self.source))
        self.assertIn("(kicad_sch", self.source)
        self.assertIn('(paper "A2")', self.source)
        self.assertIn('(title "Active Seven-String MIDI Pickup', self.source)


    def test_active_project_is_self_contained_and_has_no_legacy_revision_identity(self):
        self.assertTrue(PROJECT.is_file())
        self.assertTrue(SYMBOL_LIBRARY.is_file())
        self.assertTrue(SYMBOL_TABLE.is_file())
        library = SYMBOL_LIBRARY.read_text(encoding="utf-8")
        table = SYMBOL_TABLE.read_text(encoding="utf-8")
        used_symbols = set(re.findall(r'\\(lib_id "MIDI:([^"]+)"', self.source))
        library_symbols = set(re.findall(r'\\(symbol "([^"]+)"', library))
        self.assertTrue(used_symbols)
        self.assertTrue(used_symbols.issubset(library_symbols))
        self.assertIn('(lib (name "MIDI")', table)
        self.assertIn('(uri "${KIPRJMOD}/MIDI.kicad_sym")', table)
        self.assertIn('(rev "Logical draft")', self.source)
        self.assertNotIn("Rev A", self.source)
        self.assertNotIn("rev-a-", self.source.lower())

    def test_sheet_level_connection_geometry_uses_127_mm_grid(self):
        start = self.source.index("(lib_symbols")
        depth = 0
        in_string = False
        escaped = False
        end = None
        for index in range(start, len(self.source)):
            character = self.source[index]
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
                    end = index + 1
                    break
        self.assertIsNotNone(end, "lib_symbols block must be balanced")
        sheet_objects = self.source[end:]
        coordinates = re.findall(
            r'\\((?:at|xy|start|end)\\s+(-?\\d+(?:\\.\\d+)?)\\s+(-?\\d+(?:\\.\\d+)?)',
            sheet_objects,
        )
        self.assertGreater(len(coordinates), 100)
        for x_text, y_text in coordinates:
            for value in (float(x_text), float(y_text)):
                self.assertAlmostEqual(value / 1.27, round(value / 1.27), places=6, msg=f"off-grid coordinate {value}")

    def test_nine_independent_hall_sensors_are_present(self):
        references = re.findall(r'\(property "Reference" "(U10[1-9])"', self.source)
        self.assertEqual(set(references), {f"U10{index}" for index in range(1, 10)})
        self.assertEqual(len(references), 9)
        for channel in range(1, 10):
            self.assertGreaterEqual(self.labels[f"HALL_OUT_{channel}"], 2)
            self.assertGreaterEqual(self.labels["V5_SENSOR"], 1)
            self.assertGreaterEqual(self.labels["GND"], 1)

    def test_each_hall_channel_has_an_independent_two_pole_afe_and_return(self):
        resistor_refs = set(re.findall(r'\(property "Reference" "(R\d+)"', self.source))
        capacitor_refs = set(re.findall(r'\(property "Reference" "(C\d+)"', self.source))
        self.assertEqual(len(resistor_refs), 30)
        self.assertEqual(len(capacitor_refs), 36)

        for channel in range(1, 10):
            self.assertGreaterEqual(self.labels[f"AFE_MID_{channel}"], 3)
            self.assertGreaterEqual(self.labels[f"AIN{channel}P"], 3)
            self.assertGreaterEqual(self.labels[f"AIN{channel}M"], 2)

        for reference in range(201, 219):
            self.assertRegex(self.source, rf'\(property "Reference" "R{reference}"')
        for reference in range(201, 219):
            self.assertRegex(self.source, rf'\(property "Reference" "C{reference}"')

    def test_adc_has_all_sixteen_channel_pairs_and_reserved_inputs_are_unconnected(self):
        adc_start = self.source.index('(symbol "MIDI:ADS9324_LOGICAL"')
        adc_end = self.source.index('(symbol "MIDI:TEENSY40_LOGICAL"', adc_start)
        adc_definition = self.source[adc_start:adc_end]
        for channel in range(1, 17):
            self.assertIn(f'(name "AIN{channel}P"', adc_definition)
            self.assertIn(f'(name "AIN{channel}M"', adc_definition)
        self.assertEqual(len(re.findall(r'\(no_connect ', self.source)), 12)
        for channel in range(1, 11):
            self.assertGreaterEqual(self.labels[f"AIN{channel}P"], 2)
            self.assertGreaterEqual(self.labels[f"AIN{channel}M"], 2)
        for channel in range(11, 17):
            self.assertEqual(self.labels[f"AIN{channel}P"], 0)
            self.assertEqual(self.labels[f"AIN{channel}M"], 0)

    def test_power_reference_controller_and_usb_interfaces_are_present(self):
        required_labels = (
            "V5_SENSOR",
            "AVDD_5V_ADC",
            "AVDD_1V8_ADC",
            "IOVDD_3V3",
            "GND",
            "REFIO",
            "REFCAPA",
            "REFCAPB",
            "ADC_CONVST",
            "ADC_DRDY",
            "ADC_CS_N",
            "ADC_SCLK",
            "ADC_SDI",
            "ADC_SDOUT",
            "ADC_D7",
            "ADC_D6",
            "ADC_D5",
            "ADC_D4",
            "ADC_RESET_N",
            "USB_DP",
            "USB_DM",
        )
        for label in required_labels:
            self.assertGreaterEqual(self.labels[label], 1, label)
        self.assertIn('(name "REFM"', self.source)
        self.assertIn("REFM is tied to GND", self.source)

    def test_functional_blocks_do_not_claim_package_pin_numbers_or_footprints(self):
        for logical_id in ("L01", "L52", "M01", "M15", "P01", "USB01"):
            self.assertIn(f'(number "{logical_id}"', self.source)
        self.assertIn("Functional interface symbol only", self.source)
        self.assertIn("GPIO assignment and sustained acquisition implementation not selected", self.source)
        self.assertNotIn("rev-a-controller", self.source.lower())
        self.assertNotIn("rev-a-sensor-strip", self.source.lower())

    def test_sensor_bypass_and_adc_reference_capacitors_are_present(self):
        for reference in range(101, 110):
            self.assertIn(f'(property "Reference" "C{reference}"', self.source)
        for reference in (310, 311, 312):
            self.assertIn(f'(property "Reference" "C{reference}"', self.source)
        for reference in range(320, 326):
            self.assertIn(f'(property "Reference" "C{reference}"', self.source)
        self.assertIn("0.1uF + 1uF candidate bypass", self.source)
        self.assertIn('(pin power_out line (at 20.32 -10.16 180)', self.source)
        self.assertIn("REFM is tied to GND", self.source)


if __name__ == "__main__":
    unittest.main()
