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
    "hall": ROOT / "hall-adc-inputs.kicad_sch",
    "witness": ROOT / "witness-coil.kicad_sch",
}
RETIRED_SCHEMATICS = (
    ROOT / "hall-adc-channel.kicad_sch",
    ROOT / "ain10-rail-monitor.kicad_sch",
)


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


class ActiveSchematicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sources = {
            name: path.read_text(encoding="utf-8")
            for name, path in SCHEMATICS.items()
        }
        cls.library = SYMBOL_LIBRARY.read_text(encoding="utf-8")
        cls.library_table = SYMBOL_TABLE.read_text(encoding="utf-8")

    def test_project_contains_exactly_the_three_active_schematic_pages(self):
        for name, path in SCHEMATICS.items():
            with self.subTest(page=name):
                self.assertTrue(path.is_file(), str(path))
                self.assertTrue(balanced_sexpr(self.sources[name]), str(path))
                self.assertIn("(kicad_sch", self.sources[name])
        self.assertTrue(PROJECT.is_file())
        self.assertEqual(
            {path.name for path in ROOT.glob("*.kicad_sch")},
            {"active-multipickup.kicad_sch", "hall-adc-inputs.kicad_sch", "witness-coil.kicad_sch"},
        )
        for path in RETIRED_SCHEMATICS:
            self.assertFalse(path.exists(), f"superseded sheet still present: {path}")

    def test_parent_hierarchy_contains_the_two_required_child_sheets(self):
        root = self.sources["root"]
        sheet_blocks = [
            block for block in top_level_blocks(after_lib_symbols(root))
            if block.startswith("(sheet ")
        ]
        sheet_files = {
            re.search(r'\(property "Sheet file" "([^"]+)"', block).group(1)
            for block in sheet_blocks
        }
        self.assertEqual(sheet_files, {"hall-adc-inputs.kicad_sch", "witness-coil.kicad_sch"})
        root_uuid = re.search(r'\(uuid "([^"]+)"', root).group(1)
        for block, page_name in zip(sheet_blocks, ("hall", "witness"), strict=True):
            child_uuid = re.search(r'\(uuid "([^"]+)"', block).group(1)
            child = self.sources[page_name]
            self.assertIn(f'(sheet_instances (path "/{root_uuid}/{child_uuid}"', child)
            for instance in component_instances(child):
                self.assertIn(f'(path "/{root_uuid}/{child_uuid}"', instance)

    def test_every_component_reference_is_unique_across_the_three_pages(self):
        references: list[str] = []
        for name, source in self.sources.items():
            refs = component_references(source)
            self.assertTrue(refs, name)
            self.assertEqual(len(refs), len(set(refs)), f"duplicate component references on {name}")
            references.extend(refs)
        self.assertEqual(len(references), len(set(references)))

    def test_hall_sheet_contains_nine_independent_channels_and_the_ain10_monitor(self):
        hall = self.sources["hall"]
        refs = set(component_references(hall))
        self.assertEqual({f"U{100 + channel}" for channel in range(1, 10)},
                         {reference for reference in refs if reference.startswith("U10")})
        self.assertEqual({f"J{100 + channel}" for channel in range(1, 10)},
                         {reference for reference in refs if reference.startswith("J10") and reference != "J110"})
        for reference in ("R310", "R311", "R312", "J110"):
            self.assertIn(reference, refs)
        self.assertEqual(len(re.findall(r'\(lib_id "MIDI:DRV5055"', after_lib_symbols(hall))), 9)
        for channel in range(1, 11):
            for suffix in ("P", "M"):
                self.assertIn(f'(global_label "AIN{channel}{suffix}"', hall)
        self.assertIn('(global_label "V5_SENSOR"', hall)
        self.assertIn('(global_label "GND"', hall)
        self.assertNotIn('(label "V5_SENSOR"', hall)
        self.assertNotIn('(label "GND"', hall)
        self.assertIn("NINE INDEPENDENT HALL OBSERVATIONS", hall)
        self.assertNotIn("Repeat this same hierarchical sheet eight more times", hall)

    def test_parent_ads9324_and_teensy_interfaces_match_child_sheet_nets(self):
        root = self.sources["root"]
        # The current parent uses cross-sheet global labels, not the legacy
        # child-sheet boundary labels from the retired two-child hierarchy.
        self.assertNotRegex(root, r'\(label "(?:V5_SENSOR|GND)"')
        self.assertIn('(global_label "V5_SENSOR"', root)
        self.assertGreaterEqual(root.count('(global_label "GND"'), 14)
        for channel in range(1, 12):
            for suffix in ("P", "M"):
                self.assertIn(f'(global_label "AIN{channel}{suffix}"', root)
        for signal in ("CAL_PWM", "AUX_SOURCE_SEL", "MODULE_ID_ADC"):
            self.assertIn(f'(global_label "{signal}"', root)
            self.assertIn(f'(global_label "{signal}"', self.sources["witness"])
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


    def test_mux_select_pins_share_a_net_without_bridging_signal_or_ground_pins(self):
        witness = self.sources["witness"]
        # U501 pins 1 and 5 are collinear with pins 2–4. A straight
        # vertical wire between them would short CAL_P, GND and CAL_N.
        for coordinate in ("434.34 154.94", "434.34 175.26"):
            self.assertIn(
                f'(global_label "AUX_SOURCE_SEL" (shape input) (at {coordinate}',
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
            self.assertIn(
                f'(global_label "{signal}" (shape ',
                witness,
            )
            self.assertIn(f'(at {coordinate}', witness)


    def test_unverified_jack_switch_contacts_remain_intentionally_unconnected(self):
        witness = self.sources["witness"]
        self.assertEqual(
            after_lib_symbols(witness).count("(no_connect (at "),
            2,
        )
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
            "AIN11P", "AIN11M", "VCM_DIV", "VCM_1V65", "CAL_PWM",
            "CAL_P", "CAL_N", "AUX_SOURCE_SEL",
            "MODULE_ID_ADC", "SHIELD", "IOVDD_3V3",
        ):
            self.assertIn(f'(global_label "{net}"', witness)
        self.assertIn("AIN11 is proposed as fully differential", witness)
        self.assertEqual(after_lib_symbols(witness).count("(no_connect (at "), 2)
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
            for match in re.finditer(r'\(global_label "[^"]+" \(shape \w+\) \(at (-?[\d.]+) (-?[\d.]+)', body):
                for value in (float(match.group(1)), float(match.group(2))):
                    self.assertAlmostEqual(value / 1.27, round(value / 1.27), places=6)
            for instance in component_instances(source):
                match = re.search(r'\(at (-?[\d.]+) (-?[\d.]+) (\d+)\)', instance)
                self.assertIsNotNone(match)
                for value in (float(match.group(1)), float(match.group(2))):
                    self.assertAlmostEqual(value / 1.27, round(value / 1.27), places=6)

    def test_component_reference_and_value_text_remain_horizontal(self):
        for page in ("hall", "witness"):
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
