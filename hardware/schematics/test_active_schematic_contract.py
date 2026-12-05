from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "active-multipickup.kicad_pro"
SYMBOL_LIBRARY = ROOT / "MIDI.kicad_sym"
SYMBOL_TABLE = ROOT / "sym-lib-table"
SCHEMATICS = {
    "root": ROOT / "active-multipickup.kicad_sch",
    "hall_channel": ROOT / "hall-adc-channel.kicad_sch",
    "ain10": ROOT / "ain10-rail-monitor.kicad_sch",
    "witness": ROOT / "witness-coil.kicad_sch",
}
RETIRED_SCHEMATICS = (ROOT / "hall-adc-inputs.kicad_sch",)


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
                return source[index + 1 :].strip().removesuffix(")").rstrip()
    raise AssertionError("lib_symbols block is unbalanced")


def top_level_blocks(source: str) -> list[str]:
    blocks: list[str] = []
    index = 0
    while index < len(source):
        while index < len(source) and source[index].isspace():
            index += 1
        if index >= len(source):
            break
        if source[index] != "(":
            index += 1
            continue
        start = index
        depth = 0
        in_string = False
        escaped = False
        while index < len(source):
            character = source[index]
            if in_string:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == '"':
                    in_string = False
            elif character == '"':
                in_string = True
            elif character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0:
                    index += 1
                    break
            index += 1
        blocks.append(source[start:index])
    return blocks


def component_instances(source: str) -> list[str]:
    return [
        block for block in top_level_blocks(after_lib_symbols(source))
        if block.startswith("(symbol (lib_id ")
    ]


def component_references(source: str) -> list[str]:
    references: list[str] = []
    for block in component_instances(source):
        match = re.search(r'\(property "Reference" "([^"]+)"', block)
        if match:
            references.append(match.group(1))
    return references


def child_sheet_blocks(source: str) -> list[str]:
    return [
        block for block in top_level_blocks(after_lib_symbols(source))
        if block.startswith("(sheet ")
    ]


def wire_segments(source: str) -> list[tuple[float, float, float, float]]:
    body = after_lib_symbols(source)
    return [
        tuple(float(value) for value in match.groups())
        for match in re.finditer(
            r'\(wire \(pts \(xy (-?[\d.]+) (-?[\d.]+)\) '
            r'\(xy (-?[\d.]+) (-?[\d.]+)\)\)',
            body,
        )
    ]


def sheet_property(block: str, name: str) -> str:
    match = re.search(rf'\(property "{re.escape(name)}" "([^"]+)"', block)
    if not match:
        raise AssertionError(f"sheet missing {name}")
    return match.group(1)


class ActiveSchematicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sources = {
            name: path.read_text(encoding="utf-8")
            for name, path in SCHEMATICS.items()
        }
        cls.library = SYMBOL_LIBRARY.read_text(encoding="utf-8")
        cls.library_table = SYMBOL_TABLE.read_text(encoding="utf-8")

    def test_project_contains_four_active_schematic_sources_and_no_duplicated_sheet(self):
        for name, path in SCHEMATICS.items():
            with self.subTest(page=name):
                self.assertTrue(path.is_file(), str(path))
                self.assertTrue(balanced_sexpr(self.sources[name]), str(path))
                self.assertIn("(kicad_sch", self.sources[name])
        self.assertTrue(PROJECT.is_file())
        self.assertEqual(
            {path.name for path in ROOT.glob("*.kicad_sch")},
            {
                "active-multipickup.kicad_sch",
                "hall-adc-channel.kicad_sch",
                "ain10-rail-monitor.kicad_sch",
                "witness-coil.kicad_sch",
            },
        )
        for path in RETIRED_SCHEMATICS:
            self.assertFalse(path.exists(), f"superseded sheet still present: {path}")

    def test_parent_reuses_one_hall_cell_nine_times_and_keeps_ain10_separate(self):
        root = self.sources["root"]
        sheets = child_sheet_blocks(root)
        files = [sheet_property(block, "Sheet file") for block in sheets]
        self.assertEqual(files.count("hall-adc-channel.kicad_sch"), 9)
        self.assertEqual(files.count("ain10-rail-monitor.kicad_sch"), 1)
        self.assertEqual(files.count("witness-coil.kicad_sch"), 1)
        self.assertEqual(len(sheets), 11)

        channel_sheets = [
            block for block in sheets
            if sheet_property(block, "Sheet file") == "hall-adc-channel.kicad_sch"
        ]
        expected_names = [
            "H1 / STRING 1 → AIN1",
            "H2 / STRING 2 → AIN2",
            "H3 / STRING 3 → AIN3",
            "H4 / STRING 4 → AIN4",
            "H5 / STRING 5 → AIN5",
            "H6 / STRING 6 → AIN6",
            "H7 / STRING 7 → AIN7",
            "H8 / LEFT REFERENCE → AIN8",
            "H9 / RIGHT REFERENCE → AIN9",
        ]
        self.assertEqual([sheet_property(block, "Sheet name") for block in channel_sheets], expected_names)
        self.assertEqual(
            [int(re.search(r'\(page "(\d+)"\)', block).group(1)) for block in sheets],
            list(range(2, 13)),
        )
        self.assertEqual(
            [sheet_property(block, "Sheet file") for block in sheets],
            ["hall-adc-channel.kicad_sch"] * 9
            + ["ain10-rail-monitor.kicad_sch", "witness-coil.kicad_sch"],
        )
        sheet_uuids = [
            re.search(r'\(uuid "([^"]+)"', block).group(1)
            for block in sheets
        ]
        self.assertEqual(sheet_uuids, sorted(sheet_uuids))

        root_uuid = re.search(r'\(uuid "([^"]+)"', root).group(1)
        hall = self.sources["hall_channel"]
        child_sheet_instances = next(
            block for block in top_level_blocks(after_lib_symbols(hall))
            if block.startswith("(sheet_instances ")
        )
        child_paths = re.findall(r'\(path "([^"]+)" \(page "(\d+)"\)', child_sheet_instances)
        expected_paths = [
            (
                f"/{root_uuid}/81600000-0000-4000-8000-{number:012d}",
                str(number),
            )
            for number in range(2, 11)
        ]
        self.assertEqual(child_paths, expected_paths)

        expected_refs = {
            "U101": [f"U{n}" for n in range(101, 110)],
            "C101": [f"C{n}" for n in range(101, 110)],
            "R201": [f"R{n}" for n in range(201, 210)],
            "C201": [f"C{n}" for n in range(201, 210)],
            "R211": [f"R{n}" for n in range(211, 220)],
            "C211": [f"C{n}" for n in range(211, 220)],
            "R301": [f"R{n}" for n in range(301, 310)],
        }
        for component in component_instances(hall):
            base = re.search(r'\(property "Reference" "([^"]+)"', component).group(1)
            references = re.findall(
                r'\(path "[^"]+" \(reference "([^"]+)"\) \(unit 1\)\)',
                component,
            )
            self.assertEqual(references, expected_refs[base], base)

        ain10_sheet = next(
            block for block in sheets
            if sheet_property(block, "Sheet file") == "ain10-rail-monitor.kicad_sch"
        )
        monitor_uuid = re.search(r'\(uuid "([^"]+)"', ain10_sheet).group(1)
        self.assertIn(
            f'(sheet_instances (path "/{root_uuid}/{monitor_uuid}" (page "11")))',
            self.sources["ain10"],
        )
        self.assertIn('(page "12")', self.sources["witness"])

    def test_reusable_hall_cell_contains_one_complete_sensor_afe_and_two_hierarchical_outputs(self):
        hall = self.sources["hall_channel"]
        refs = set(component_references(hall))
        self.assertEqual(refs, {"U101", "C101", "R201", "C201", "R211", "C211", "R301"})
        self.assertEqual(len(re.findall(r'\(lib_id "MIDI:DRV5055"', after_lib_symbols(hall))), 1)
        self.assertIn('(hierarchical_label "AIN_P" (shape output)', hall)
        self.assertIn('(hierarchical_label "AIN_M" (shape output)', hall)
        self.assertIn('(global_label "V5_SENSOR"', hall)
        self.assertIn('(global_label "GND"', hall)
        self.assertNotRegex(hall, r'\((?:global_label|hierarchical_label) "AIN[1-9][PM]"')
        self.assertIn("REUSABLE HALL SENSOR + TWO-POLE AFE", hall)
        self.assertEqual(len(re.findall(r'\(text "[^"]+" \(at 215\.90 ', hall)), 4)
        self.assertRegex(
            hall,
            r'\(property "Reference" "C101" \(at 38\.10 78\.74 0\)',
        )
        self.assertRegex(
            hall,
            r'\(property "Value" "100 nF candidate" \(at 38\.10 88\.90 0\)',
        )
        self.assertEqual(len(re.findall(r'\(path "/[^"]+" \(page "\d+"\)', hall)), 9)

    def test_ain10_is_a_separate_single_monitor_circuit(self):
        ain10 = self.sources["ain10"]
        self.assertEqual(set(component_references(ain10)), {"R310", "R311", "R312"})
        self.assertNotIn('(lib_id "MIDI:DRV5055"', after_lib_symbols(ain10))
        self.assertIn('(hierarchical_label "AIN10_P" (shape output)', ain10)
        self.assertIn('(hierarchical_label "AIN10_M" (shape output)', ain10)
        self.assertIn('(global_label "V5_SENSOR"', ain10)
        self.assertIn('(global_label "GND"', ain10)
        ain10_body = after_lib_symbols(ain10)
        self.assertNotRegex(ain10_body, r'\((?:at|xy) [\d.]+ -[\d.]+')
        self.assertNotRegex(ain10, r'\((?:global_label|hierarchical_label) "AIN[1-9][PM]"')
        self.assertIn("AIN10 — SENSOR-RAIL MONITOR", ain10)
        self.assertEqual(len(re.findall(r'\(text "[^"]+" \(at 215\.90 ', ain10)), 3)

    def test_parent_draws_each_channel_route_to_the_matching_ads9324_input_pair(self):
        root = self.sources["root"]
        expected_y = set()
        for channel in range(9):
            top = 91.44 + channel * 10.16
            expected_y.add(round(top + 2.54, 2))
            expected_y.add(round(top + 7.62, 2))
        expected_y.update({185.42, 190.50})

        actual_y = set()
        route_count = 0
        for x1, y1, x2, y2 in wire_segments(root):
            if {round(x1, 2), round(x2, 2)} == {165.10, 359.41} and abs(y1 - y2) < 1e-6:
                actual_y.add(round(y1, 2))
                route_count += 1
        self.assertEqual(route_count, 20)
        self.assertEqual(actual_y, expected_y)

        self.assertEqual(
            root.count('(property "Sheet file" "hall-adc-channel.kicad_sch"'),
            9,
        )
        self.assertNotRegex(root, r'\(global_label "AIN(?:[1-9]|10|11)[PM]"')

    def test_witness_hierarchy_exposes_five_explicit_ports_and_parent_wires(self):
        root = self.sources["root"]
        witness_sheet = next(
            block for block in child_sheet_blocks(root)
            if sheet_property(block, "Sheet file") == "witness-coil.kicad_sch"
        )
        expected_ports = {
            "AIN11P": ("output", "266.70 238.76"),
            "AIN11M": ("output", "266.70 243.84"),
            "CAL_PWM": ("input", "266.70 254.00"),
            "AUX_SOURCE_SEL": ("input", "266.70 259.08"),
            "MODULE_ID_ADC": ("output", "266.70 264.16"),
        }
        for name, (direction, coordinate) in expected_ports.items():
            self.assertIn(f'(pin "{name}" {direction} (at {coordinate} 0)', witness_sheet)
            self.assertIn(
                f'(hierarchical_label "{name}" (shape {direction})',
                self.sources["witness"],
            )
            self.assertNotIn(f'(global_label "{name}"', self.sources["witness"])

        expected_segments = {
            (266.70, 238.76, 279.40, 238.76), (279.40, 195.58, 279.40, 238.76),
            (279.40, 195.58, 359.41, 195.58),
            (266.70, 243.84, 292.10, 243.84), (292.10, 200.66, 292.10, 243.84),
            (292.10, 200.66, 359.41, 200.66),
            (266.70, 254.00, 304.80, 254.00), (304.80, 254.00, 304.80, 365.76),
            (304.80, 365.76, 546.10, 365.76),
            (266.70, 259.08, 292.10, 259.08), (292.10, 259.08, 292.10, 370.84),
            (292.10, 370.84, 546.10, 370.84),
            (266.70, 264.16, 279.40, 264.16), (279.40, 264.16, 279.40, 375.92),
            (279.40, 375.92, 546.10, 375.92),
        }
        actual_segments = set()
        for segment in wire_segments(root):
            x1, y1, x2, y2 = (round(value, 2) for value in segment)
            actual_segments.add((x1, y1, x2, y2))
            actual_segments.add((x2, y2, x1, y1))
        self.assertTrue(expected_segments.issubset(actual_segments))
        # All fifteen routes must be root-level wire objects, not malformed
        # children of the hierarchical sheet expression.
        root_level_blocks = top_level_blocks(after_lib_symbols(root))
        root_level_wires = [
            block for block in root_level_blocks if block.startswith("(wire ")
        ]
        for index in range(1, 16):
            wire_uuid = f'82400000-0000-4000-8000-{index:012d}'
            self.assertTrue(
                any(f'(uuid "{wire_uuid}")' in block for block in root_level_wires),
                wire_uuid,
            )
        self.assertIn('(global_label "CAL_PWM"', root)
        self.assertIn('(global_label "AUX_SOURCE_SEL"', root)
        self.assertIn('(global_label "MODULE_ID_ADC"', root)

    def test_parent_ads9324_and_teensy_interfaces_match_child_sheet_nets(self):
        root = self.sources["root"]
        self.assertNotRegex(root, r'\(label "(?:V5_SENSOR|GND)"')
        self.assertIn('(global_label "V5_SENSOR"', root)
        self.assertGreaterEqual(root.count('(global_label "GND"'), 14)
        for signal in ("CAL_PWM", "AUX_SOURCE_SEL", "MODULE_ID_ADC"):
            self.assertIn(f'(global_label "{signal}"', root)
            self.assertIn(f'(hierarchical_label "{signal}"', self.sources["witness"])
        for signal in ("AIN11P", "AIN11M"):
            self.assertIn(f'(hierarchical_label "{signal}" (shape output)', self.sources["witness"])
        u300 = next(
            block for block in component_instances(root)
            if '(property "Reference" "U300"' in block
        )
        for pin in ("M16", "M17", "M18"):
            self.assertIn(f'(pin "{pin}"', u300)
        self.assertIn('(symbol "TEENSY40_LOGICAL"', self.library)
        self.assertIn('(symbol "TEENSY40_LOGICAL_0_1"', root)
        self.assertIn('(symbol "TEENSY40_LOGICAL_1_1"', root)
        self.assertNotIn('(symbol "MIDI:TEENSY40_LOGICAL_0_1"', root)
        self.assertNotIn('(symbol "MIDI:TEENSY40_LOGICAL_1_1"', root)
        for pin_name in ("CAL_PWM", "AUX_SOURCE_SEL", "MODULE_ID_ADC"):
            self.assertIn(f'(name "{pin_name}"', self.library)

    def test_component_references_are_unique_across_the_source_pages(self):
        references: list[str] = []
        for name, source in self.sources.items():
            refs = component_references(source)
            self.assertTrue(refs, name)
            self.assertEqual(len(refs), len(set(refs)), f"duplicate component references on {name}")
            references.extend(refs)
        self.assertEqual(len(references), len(set(references)))

    def test_mux_select_pins_share_a_net_without_bridging_signal_or_ground_pins(self):
        witness = self.sources["witness"]
        for coordinate in ("434.34 154.94", "434.34 175.26"):
            self.assertIn(
                f'(hierarchical_label "AUX_SOURCE_SEL" (shape input) (at {coordinate}',
                witness,
            )
        self.assertNotIn(
            '(wire (pts (xy 434.34 154.94) (xy 434.34 175.26))',
            witness,
        )
        for signal, coordinate in (
            ("CAL_P", "434.34 160.02"),
            ("GND", "434.34 165.10"),
            ("CAL_N", "434.34 170.18"),
        ):
            self.assertIn(f'(global_label "{signal}" (shape ', witness)
            self.assertIn(f'(at {coordinate}', witness)

    def test_unverified_jack_switch_contacts_remain_intentionally_unconnected(self):
        witness = self.sources["witness"]
        self.assertEqual(after_lib_symbols(witness).count("(no_connect (at "), 2)
        self.assertNotIn("JACK_DETECT_N", witness)
        self.assertIn("MODULE_ID_ADC", witness)

    def test_witness_sheet_contains_the_documented_candidate_circuit(self):
        witness = self.sources["witness"]
        refs = set(component_references(witness))
        required = {
            "J501", "D501", "D502", "U501", "U502", "U503",
            "R501", "R502", "R503", "R510", "R511", "R512",
            "R520", "R521", "R530", "R531",
            "R522", "R523", "R524", "R525", "R540",
            "C501", "C502", "C503", "C504", "C510", "C511",
            "C512", "C520", "C521", "C530", "C531",
        }
        self.assertTrue(required.issubset(refs), sorted(required - refs))
        for net in (
            "WITNESS_P", "WITNESS_N", "WITNESS_MUX_P", "WITNESS_MUX_N",
            "VCM_DIV", "VCM_1V65", "CAL_P", "CAL_N", "SHIELD", "IOVDD_3V3",
        ):
            self.assertIn(f'(global_label "{net}"', witness)
        for net, shape in (
            ("AIN11P", "output"), ("AIN11M", "output"),
            ("CAL_PWM", "input"), ("AUX_SOURCE_SEL", "input"),
            ("MODULE_ID_ADC", "output"),
        ):
            self.assertIn(f'(hierarchical_label "{net}" (shape {shape})', witness)
        self.assertIn("AIN11 is proposed as fully differential", witness)
        self.assertEqual(after_lib_symbols(witness).count("(no_connect (at "), 2)
        # The child-page TRRS/protection frame must enclose the connector and its
        # ESD, series-resistor, shield-bond and module-ID components.
        frame = (25.40, 406.40, 295.91, 388.62)
        for reference in ("J501", "D501", "D502", "R520", "R521", "R530", "C530", "R531", "C531"):
            instance = next(
                block for block in component_instances(witness)
                if f'(property "Reference" "{reference}"' in block
            )
            match = re.search(r'\(at (-?[\d.]+) (-?[\d.]+) \d+\)', instance)
            self.assertIsNotNone(match, reference)
            x, y = float(match.group(1)), float(match.group(2))
            self.assertGreaterEqual(x, frame[0], reference)
            self.assertLessEqual(x, frame[1], reference)
            self.assertGreaterEqual(y, frame[2], reference)
            self.assertLessEqual(y, frame[3], reference)
        for reference in ("J501", "D501", "D502"):
            instance = next(
                block for block in component_instances(witness)
                if f'(property "Reference" "{reference}"' in block
            )
            self.assertIn('(property "Footprint" ""', instance)

    def test_witness_embedded_symbol_cache_uses_project_qualified_ids(self):
        witness = self.sources["witness"]
        for symbol_name in (
            "DRV5055", "R", "C", "TMUX1136", "OPA2320",
            "OPA320", "ESD341", "TRRS_WITNESS",
        ):
            self.assertIn(f'(symbol "MIDI:{symbol_name}"', witness)

    def test_all_used_project_symbols_exist_in_the_project_library(self):
        self.assertIn("MIDI.kicad_sym", self.library_table)
        used = set()
        for source in self.sources.values():
            used.update(re.findall(r'\(lib_id "MIDI:([^"]+)"', source))
        defined = set(re.findall(r'\(symbol "([^"]+)"', self.library))
        defined = {name for name in defined if not name.endswith(("_0_1", "_1_1"))}
        self.assertTrue(used)
        self.assertTrue(used.issubset(defined), sorted(used - defined))

    def test_wires_are_orthogonal_and_electrical_geometry_is_on_the_127_mm_grid(self):
        for page, source in self.sources.items():
            for x1, y1, x2, y2 in wire_segments(source):
                self.assertTrue(
                    abs(x1 - x2) < 1e-6 or abs(y1 - y2) < 1e-6,
                    f"{page}: diagonal wire {(x1, y1, x2, y2)}",
                )
                for value in (x1, y1, x2, y2):
                    self.assertAlmostEqual(value / 1.27, round(value / 1.27), places=6)
            body = after_lib_symbols(source)
            for match in re.finditer(
                r'\((?:global_label|hierarchical_label) "[^"]+" \(shape \w+\) \(at (-?[\d.]+) (-?[\d.]+)',
                body,
            ):
                for value in (float(match.group(1)), float(match.group(2))):
                    self.assertAlmostEqual(value / 1.27, round(value / 1.27), places=6)
            for instance in component_instances(source):
                match = re.search(r'\(at (-?[\d.]+) (-?[\d.]+) (\d+)\)', instance)
                self.assertIsNotNone(match)
                for value in (float(match.group(1)), float(match.group(2))):
                    self.assertAlmostEqual(value / 1.27, round(value / 1.27), places=6)

    def test_component_reference_and_value_text_remain_horizontal(self):
        for page in ("hall_channel", "ain10", "witness"):
            source = self.sources[page]
            for block in component_instances(source):
                symbol_at = re.search(r'\(at [^ ]+ [^ ]+ (\d+)\)', block)
                symbol_angle = int(symbol_at.group(1)) if symbol_at else 0
                for prop in re.finditer(
                    r'\(property "(?:Reference|Value)" "[^"]+" \(at [^ ]+ [^ ]+ (\d+)\)',
                    block,
                ):
                    self.assertEqual(
                        (symbol_angle + int(prop.group(1))) % 180,
                        0,
                        f"{page}: unreadable rotated property in {block[:200]}",
                    )


if __name__ == "__main__":
    unittest.main()
