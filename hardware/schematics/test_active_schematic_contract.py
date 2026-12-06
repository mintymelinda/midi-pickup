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
RETIRED = (ROOT / "hall-adc-channel.kicad_sch", ROOT / "ain10-rail-monitor.kicad_sch")


def balanced_sexpr(source: str) -> bool:
    depth = 0
    in_string = escaped = False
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
    in_string = escaped = False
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
    blocks = []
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
        in_string = escaped = False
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
    return [b for b in top_level_blocks(after_lib_symbols(source)) if b.startswith("(symbol (lib_id ")]


def component_references(source: str) -> list[str]:
    return [
        m.group(1) for b in component_instances(source)
        if (m := re.search(r'\(property "Reference" "([^"]+)"', b))
    ]


def child_sheet_blocks(source: str) -> list[str]:
    return [b for b in top_level_blocks(after_lib_symbols(source)) if b.startswith("(sheet ")]


def wire_segments(source: str) -> list[tuple[float, float, float, float]]:
    return [
        tuple(float(v) for v in m.groups())
        for m in re.finditer(
            r'\(wire \(pts \(xy (-?[\d.]+) (-?[\d.]+)\) \(xy (-?[\d.]+) (-?[\d.]+)\)\)',
            after_lib_symbols(source),
        )
    ]


def sheet_property(block: str, name: str) -> str:
    match = re.search(rf'\(property "{re.escape(name)}" "([^"]+)"', block)
    if not match:
        raise AssertionError(f"sheet missing {name}")
    return match.group(1)


class ActiveSchematicContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {name: path.read_text(encoding="utf-8") for name, path in SCHEMATICS.items()}
        cls.library = SYMBOL_LIBRARY.read_text(encoding="utf-8")
        cls.library_table = SYMBOL_TABLE.read_text(encoding="utf-8")

    def test_project_is_exactly_three_schematic_pages(self):
        for name, path in SCHEMATICS.items():
            with self.subTest(page=name):
                self.assertTrue(path.is_file(), str(path))
                self.assertTrue(balanced_sexpr(self.sources[name]), str(path))
                self.assertIn("(kicad_sch", self.sources[name])
        self.assertTrue(PROJECT.is_file())
        self.assertEqual(
            {p.name for p in ROOT.glob("*.kicad_sch")},
            {"active-multipickup.kicad_sch", "hall-adc-inputs.kicad_sch", "witness-coil.kicad_sch"},
        )
        for path in RETIRED:
            self.assertFalse(path.exists(), f"superseded sheet still present: {path}")
        sheets = child_sheet_blocks(self.sources["root"])
        self.assertEqual(len(sheets), 2)
        self.assertEqual([sheet_property(b, "Sheet file") for b in sheets],
                         ["hall-adc-inputs.kicad_sch", "witness-coil.kicad_sch"])
        self.assertEqual([re.search(r'\(page "(\d+)"\)', b).group(1) for b in sheets], ["2", "3"])
        self.assertIn('(sheet_instances (path "/00000000-0000-4000-8000-000000000001/81600000-0000-4000-8000-000000000002" (page "2")))', self.sources["hall"])
        self.assertIn('(page "3")', self.sources["witness"])

    def test_every_schematic_has_unique_object_uuids(self):
        uuid_owners = {}
        for page, source in self.sources.items():
            uuids = re.findall(r'\(uuid "([^"]+)"\)', source)
            self.assertTrue(uuids, page)
            self.assertEqual(len(uuids), len(set(uuids)), f"{page} page contains colliding UUIDs")
            for item_uuid in uuids:
                uuid_owners.setdefault(item_uuid, []).append(page)

        witness_sheet = next(
            block for block in child_sheet_blocks(self.sources["root"])
            if sheet_property(block, "Sheet file") == "witness-coil.kicad_sch"
        )
        parent_sheet_uuid = re.search(r'\(uuid "([^"]+)"\)', witness_sheet).group(1)
        child_root_uuid = re.search(
            r'^\(kicad_sch[\s\S]*?\(uuid "([^"]+)"\)', self.sources["witness"]
        ).group(1)
        self.assertEqual(parent_sheet_uuid, child_root_uuid)

        cross_page_duplicates = {
            item_uuid: pages for item_uuid, pages in uuid_owners.items() if len(pages) > 1
        }
        self.assertEqual(cross_page_duplicates, {parent_sheet_uuid: ["root", "witness"]})

    def test_hall_page_contains_one_reusable_channel_and_separate_ain10(self):
        hall = self.sources["hall"]
        refs = set(component_references(hall))
        expected = {
            "U101", "C101", "R201", "C201", "R211", "C211", "R301",
            "R310", "R311", "R312",
        }
        self.assertEqual(refs, expected)
        self.assertEqual(len(re.findall(r'\(lib_id "MIDI:DRV5055"', after_lib_symbols(hall))), 1)

        outputs = set(re.findall(r'\(hierarchical_label "([^"]+)" \(shape output\)', after_lib_symbols(hall)))
        self.assertEqual(outputs, {"AINP", "AINM", "AIN10P", "AIN10M"})
        self.assertEqual(hall.count('(global_label "V5_SENSOR"'), 2)
        self.assertGreaterEqual(hall.count('(global_label "GND"'), 5)
        self.assertIn("ONE REUSABLE HALL CHANNEL + AIN10", hall)
        self.assertIn("This sheet shows the complete H1/AIN1 channel.", hall)
        self.assertIn("Repeat this circuit eight more times for H2–H9", hall)
        self.assertIn("AIN10 is a distinct sensor-rail monitor", hall)
        for reference, coordinate in {
            "R310": "(at 118.11 243.84 0)",
            "R311": "(at 118.11 259.08 0)",
            "R312": "(at 118.11 269.24 0)",
        }.items():
            block = next(b for b in component_instances(hall) if f'(property "Reference" "{reference}"' in b)
            self.assertIn(coordinate, block)
        self.assertIn('(hierarchical_label "AIN10P" (shape output) (at 130.81 252.73 0)', hall)
        self.assertIn('(hierarchical_label "AIN10M" (shape output) (at 130.81 264.16 0)', hall)

        paths = re.findall(r'\(path "([^"]+)" \(page "(\d+)"\)', hall)
        self.assertEqual(paths, [("/00000000-0000-4000-8000-000000000001/81600000-0000-4000-8000-000000000002", "2")])
        uuids = re.findall(r'\(uuid "([^"]+)"\)', hall)
        self.assertEqual(len(uuids), len(set(uuids)), "Hall page contains colliding UUIDs")

    def test_hall_page_has_one_channel_frame_and_separate_ain10_frame(self):
        hall = self.sources["hall"]
        self.assertIn('(paper "A0")', hall)
        frames = []
        for block in top_level_blocks(after_lib_symbols(hall)):
            if block.startswith("(polyline "):
                points = [(float(x), float(y)) for x, y in re.findall(r'\(xy (-?[\d.]+) (-?[\d.]+)\)', block)]
                if points:
                    frames.append((round(min(x for x, _ in points), 2),
                                   round(min(y for _, y in points), 2),
                                   round(max(x for x, _ in points), 2),
                                   round(max(y for _, y in points), 2)))
        self.assertEqual(frames, [
            (25.40, 63.50, 391.16, 176.53),
            (27.94, 195.58, 393.70, 289.56),
        ])

    def test_parent_routes_reusable_hall_channel_and_ain10_to_ads9324(self):
        root = self.sources["root"]
        expected_y = {93.98, 99.06, 185.42, 190.50}
        actual_y, route_count = set(), 0
        for x1, y1, x2, y2 in wire_segments(root):
            if {round(x1, 2), round(x2, 2)} == {165.10, 295.91} and abs(y1-y2) < 1e-6:
                actual_y.add(round(y1, 2))
                route_count += 1
        self.assertEqual(route_count, 4)
        self.assertEqual(actual_y, expected_y)

        hall_sheet = next(
            block for block in child_sheet_blocks(root)
            if sheet_property(block, "Sheet file") == "hall-adc-inputs.kicad_sch"
        )
        for pin in ("AINP", "AINM", "AIN10P", "AIN10M"):
            self.assertIn(f'(pin "{pin}" output', hall_sheet)
        self.assertEqual(root.count('(property "Sheet file" "hall-adc-inputs.kicad_sch"'), 1)
        self.assertNotRegex(root, r'\(global_label "AIN(?:[1-9]|10|11)[PM]"')

        unused_adc_y = {
            round(float(y), 2)
            for y in re.findall(r'\(no_connect\s+\(at 295\.91 ([\d.]+)\)', after_lib_symbols(root))
        }
        self.assertEqual(unused_adc_y, {round(104.14 + 5.08 * i, 2) for i in range(16)})

    def test_system_page_groups_power_and_moves_controller_clear_of_title_block(self):
        root = self.sources["root"]
        self.assertIn('(at 505.46 275.59 0)', next(
            b for b in component_instances(root) if '(property "Reference" "U300"' in b
        ))
        self.assertIn('(at 579.12 275.59 0)', next(
            b for b in component_instances(root) if '(property "Reference" "J300"' in b
        ))
        self.assertIn('(at 210.82 311.15 0)', next(
            b for b in component_instances(root) if '(property "Reference" "J400"' in b
        ))
        adc = next(
            b for b in component_instances(root) if '(property "Reference" "U200"' in b
        )
        self.assertIn('(at 351.79 175.26 0)', adc)
        self.assertIn('(property "Reference" "U200" (at 351.79 69.85 0)', adc)
        self.assertIn('(property "Value" "ADS9324 — 16-channel functional interface" (at 351.79 279.40 0)', adc)
        self.assertIn("EXTERNAL RAIL / POWER BOUNDARY", root)
        self.assertIn("ADC SUPPLY DECOUPLING", root)
        self.assertIn("ADS9324 / 16-CHANNEL ADC", root)

    def test_parent_page_has_compact_grouped_layout_frames(self):
        root = self.sources["root"]
        frames = []
        for block in top_level_blocks(after_lib_symbols(root)):
            if block.startswith("(polyline "):
                points = [(float(x), float(y)) for x, y in re.findall(
                    r'\(xy (-?[\d.]+) (-?[\d.]+)\)', block
                )]
                if points:
                    frames.append((
                        round(min(x for x, _ in points), 2),
                        round(min(y for _, y in points), 2),
                        round(max(x for x, _ in points), 2),
                        round(max(y for _, y in points), 2),
                    ))
        self.assertEqual(frames, [
            (25.40, 58.42, 431.80, 280.67),
            (190.50, 281.94, 279.40, 330.20),
            (289.56, 281.94, 415.29, 359.41),
            (457.20, 238.76, 589.28, 330.20),
        ])

    def test_tmux1136_pin_names_are_hidden_where_net_labels_name_the_connections(self):
        self.assertIn('(symbol "TMUX1136"\n (pin_numbers (hide no))\n (pin_names (hide yes))', self.library)
        self.assertIn('(symbol "MIDI:TMUX1136"\n (pin_numbers (hide no))\n (pin_names (hide yes))', self.sources["witness"])

    def test_witness_hierarchy_has_five_ports_and_parent_wires(self):
        root = self.sources["root"]
        sheet = next(b for b in child_sheet_blocks(root) if sheet_property(b, "Sheet file") == "witness-coil.kicad_sch")
        ports = {
            "AIN11P": ("output", "165.10 238.76"), "AIN11M": ("output", "165.10 243.84"),
            "CAL_PWM": ("input", "165.10 254.00"), "AUX_SOURCE_SEL": ("input", "165.10 259.08"),
            "MODULE_ID_ADC": ("output", "165.10 264.16"),
        }
        for name, (direction, coordinate) in ports.items():
            self.assertIn(f'(pin "{name}" {direction} (at {coordinate} 0)', sheet)
            self.assertIn(f'(hierarchical_label "{name}" (shape {direction})', self.sources["witness"])
            self.assertNotIn(f'(global_label "{name}"', self.sources["witness"])
        expected = {
            (165.10,238.76,279.40,238.76),(279.40,238.76,279.40,195.58),(279.40,195.58,295.91,195.58),
            (165.10,243.84,292.10,243.84),(292.10,243.84,292.10,200.66),(292.10,200.66,295.91,200.66),
            (165.10,254.00,279.40,254.00),(165.10,259.08,292.10,259.08),(165.10,264.16,304.80,264.16),
        }
        actual = set()
        for seg in wire_segments(root):
            x1,y1,x2,y2 = (round(v,2) for v in seg)
            actual.update({(x1,y1,x2,y2),(x2,y2,x1,y1)})
        self.assertTrue(expected.issubset(actual))
        for signal in ("CAL_PWM", "AUX_SOURCE_SEL", "MODULE_ID_ADC"):
            self.assertEqual(root.count(f'(global_label "{signal}"'), 2)

    def test_parent_adc_teensy_and_power_interfaces_remain_present(self):
        root = self.sources["root"]
        self.assertNotRegex(root, r'\(label "(?:V5_SENSOR|GND)"')
        self.assertIn('(global_label "V5_SENSOR"', root)
        self.assertGreaterEqual(root.count('(global_label "GND"'), 14)
        for signal in ("CAL_PWM", "AUX_SOURCE_SEL", "MODULE_ID_ADC"):
            self.assertIn(f'(global_label "{signal}"', root)
            self.assertIn(f'(hierarchical_label "{signal}"', self.sources["witness"])
        for signal in ("AIN11P", "AIN11M"):
            self.assertIn(f'(hierarchical_label "{signal}" (shape output)', self.sources["witness"])
        j300 = next(b for b in component_instances(root) if '(property "Reference" "J300"' in b)
        self.assertIn('(at 579.12 275.59 0)', j300)
        self.assertIn('(property "Reference" "J300" (at 579.12 259.08 0)', j300)
        for y in ("270.51", "275.59", "280.67"):
            self.assertIn(f'(at 566.42 {y} 180)', root)
        self.assertIn('(xy 589.28 238.76)', root)
        u300 = next(b for b in component_instances(root) if '(property "Reference" "U300"' in b)
        for pin in ("M16", "M17", "M18"):
            self.assertIn(f'(pin "{pin}"', u300)
        self.assertIn('(symbol "TEENSY40_LOGICAL"', self.library)
        self.assertIn('(symbol "TEENSY40_LOGICAL_0_1"', root)
        self.assertIn('(symbol "TEENSY40_LOGICAL_1_1"', root)

    def test_component_references_are_unique_across_pages(self):
        all_refs = []
        for name, source in self.sources.items():
            refs = component_references(source)
            self.assertTrue(refs, name)
            self.assertEqual(len(refs), len(set(refs)), f"duplicate refs on {name}")
            all_refs.extend(refs)
        self.assertEqual(len(all_refs), len(set(all_refs)))

    def test_witness_candidate_and_trrs_frame_are_preserved(self):
        witness = self.sources["witness"]
        required = {
            "J501","D501","D502","U501","U502","U503","R501","R502","R503","R510","R511","R512",
            "R520","R521","R530","R531","R522","R523","R524","R525","R540","C501","C502","C503",
            "C504","C510","C511","C512","C520","C521","C530","C531",
        }
        refs = set(component_references(witness))
        self.assertTrue(required.issubset(refs), sorted(required-refs))
        for net in ("WITNESS_P","WITNESS_N","WITNESS_MUX_P","WITNESS_MUX_N","VCM_DIV","VCM_1V65","CAL_P","CAL_N","SHIELD","IOVDD_3V3"):
            self.assertIn(f'(global_label "{net}"', witness)
        self.assertIn("AIN11 is proposed as fully differential", witness)
        self.assertEqual(after_lib_symbols(witness).count("(no_connect (at "), 2)
        frame = (25.40,406.40,295.91,388.62)
        for ref in ("J501","D501","D502","R520","R521","R530","C530","R531","C531"):
            block = next(b for b in component_instances(witness) if f'(property "Reference" "{ref}"' in b)
            m = re.search(r'\(at (-?[\d.]+) (-?[\d.]+) \d+\)', block)
            self.assertIsNotNone(m, ref)
            x,y = float(m.group(1)),float(m.group(2))
            self.assertGreaterEqual(x,frame[0],ref);self.assertLessEqual(x,frame[1],ref)
            self.assertGreaterEqual(y,frame[2],ref);self.assertLessEqual(y,frame[3],ref)
        for ref in ("J501","D501","D502"):
            block = next(b for b in component_instances(witness) if f'(property "Reference" "{ref}"' in b)
            self.assertIn('(property "Footprint" ""', block)

    def test_all_page_section_frames_are_closed_and_orthogonal(self):
        for page, source in self.sources.items():
            for block in top_level_blocks(after_lib_symbols(source)):
                if not block.startswith("(polyline "):
                    continue
                points = [(float(x), float(y)) for x, y in re.findall(
                    r'\(xy (-?[\d.]+) (-?[\d.]+)\)', block
                )]
                self.assertGreaterEqual(len(points), 4, page)
                self.assertEqual(points[0], points[-1], f"{page}: open section frame")
                for first, second in zip(points, points[1:]):
                    self.assertTrue(
                        abs(first[0] - second[0]) < 1e-6 or abs(first[1] - second[1]) < 1e-6,
                        f"{page}: diagonal section-frame edge {first} -> {second}"
                    )

    def test_witness_section_frames_contain_their_circuit_notes(self):
        witness = self.sources["witness"]
        required_frames = (
            '(polyline (pts (xy 25.40 58.42) (xy 254.00 58.42) (xy 254.00 210.82) (xy 25.40 210.82) (xy 25.40 58.42))',
            '(polyline (pts (xy 254.00 58.42) (xy 406.40 58.42) (xy 406.40 248.92) (xy 254.00 248.92) (xy 254.00 58.42))',
            '(polyline (pts (xy 25.40 295.91) (xy 330.20 295.91) (xy 330.20 431.80) (xy 25.40 431.80) (xy 25.40 295.91))',
            '(polyline (pts (xy 406.40 139.70) (xy 609.60 139.70) (xy 609.60 431.80) (xy 406.40 431.80) (xy 406.40 139.70))',
        )
        for frame in required_frames:
            self.assertIn(frame, witness)
        self.assertIn('(at 25.40 402.59 0)', witness)
        self.assertIn('(at 25.40 414.02 0)', witness)
        self.assertIn('1 MΩ per-pin input loading must be used in new SPICE runs.', witness)
        self.assertIn('(at 419.10 414.02 0)', witness)

    def test_witness_mux_and_unverified_switch_contacts_are_preserved(self):
        witness = self.sources["witness"]
        for coordinate in ("408.94 154.94","408.94 175.26"):
            self.assertIn(f'(hierarchical_label "AUX_SOURCE_SEL" (shape input) (at {coordinate}', witness)
        self.assertNotIn('(wire (pts (xy 434.34 154.94) (xy 434.34 175.26))', witness)
        for signal, coordinate in (("CAL_P","408.94 160.02"),("GND","408.94 165.10"),("CAL_N","408.94 170.18")):
            self.assertIn(f'(global_label "{signal}" (shape ', witness)
            self.assertIn(f'(at {coordinate}', witness)
        self.assertEqual(after_lib_symbols(witness).count("(no_connect (at "), 2)
        self.assertNotIn("JACK_DETECT_N", witness)

    def test_witness_ic_and_connector_labels_are_clear_of_pin_text(self):
        witness = self.sources["witness"]
        expected_labels = [
            ("hierarchical_label", "AUX_SOURCE_SEL", "408.94", "154.94"),
            ("global_label", "CAL_P", "408.94", "160.02"),
            ("global_label", "GND", "408.94", "165.10"),
            ("global_label", "CAL_N", "408.94", "170.18"),
            ("hierarchical_label", "AUX_SOURCE_SEL", "408.94", "175.26"),
            ("global_label", "MUX_OUT_P", "520.70", "144.78"),
            ("global_label", "WITNESS_MUX_P", "495.30", "160.02"),
            ("global_label", "IOVDD_3V3", "495.30", "165.10"),
            ("global_label", "WITNESS_MUX_N", "495.30", "170.18"),
            ("global_label", "MUX_OUT_N", "520.70", "185.42"),
            ("global_label", "CAL_F2", "260.35", "121.92"),
            ("global_label", "VCM_1V65", "260.35", "132.08"),
            ("global_label", "CAL_INV_SUM", "260.35", "137.16"),
            ("global_label", "CAL_P_DRV", "342.90", "121.92"),
            ("global_label", "CAL_N_DRV", "342.90", "132.08"),
            ("global_label", "IOVDD_3V3", "320.04", "111.76"),
            ("global_label", "GND", "320.04", "142.24"),
            ("global_label", "VCM_DIV", "127.00", "134.62"),
            ("global_label", "IOVDD_3V3", "177.80", "127.00"),
            ("global_label", "GND", "177.80", "152.40"),
            ("global_label", "WITNESS_P", "38.10", "322.58"),
            ("global_label", "WITNESS_N", "38.10", "327.66"),
            ("hierarchical_label", "MODULE_ID_ADC", "38.10", "332.74"),
            ("global_label", "SHIELD", "38.10", "337.82"),
        ]
        for kind, name, x, y in expected_labels:
            self.assertIn(f'({kind} "{name}"', witness)
            self.assertIn(f'(at {x} {y} ', witness)

        expected_stubs = {
            (408.94,154.94,434.34,154.94),(408.94,160.02,434.34,160.02),
            (408.94,165.10,434.34,165.10),(408.94,170.18,434.34,170.18),
            (408.94,175.26,434.34,175.26),
            (495.30,154.94,495.30,144.78),(495.30,144.78,520.70,144.78),
            (495.30,175.26,495.30,185.42),(495.30,185.42,520.70,185.42),
            (480.06,160.02,495.30,160.02),(480.06,165.10,495.30,165.10),
            (480.06,170.18,495.30,170.18),
            (260.35,121.92,281.94,121.92),(260.35,132.08,281.94,132.08),
            (260.35,137.16,281.94,137.16),(327.66,132.08,342.90,132.08),
            (304.80,111.76,320.04,111.76),(304.80,142.24,320.04,142.24),
            (127.00,134.62,142.24,134.62),(160.02,127.00,177.80,127.00),
            (160.02,152.40,177.80,152.40),
            (38.10,322.58,58.42,322.58),(38.10,327.66,58.42,327.66),
            (38.10,332.74,58.42,332.74),(38.10,337.82,58.42,337.82),
        }
        actual = set()
        for x1, y1, x2, y2 in wire_segments(witness):
            actual.update({
                tuple(round(v, 2) for v in (x1, y1, x2, y2)),
                tuple(round(v, 2) for v in (x2, y2, x1, y1)),
            })
        self.assertTrue(expected_stubs.issubset(actual))
        for coordinate in ("495.30 154.94", "495.30 175.26"):
            self.assertIn(f'(junction (at {coordinate})', witness)

        # Keep the visible labels inside their named witness/calibration frames.
        self.assertIn('(xy 254.00 58.42)', witness)
        self.assertIn('(xy 406.40 139.70)', witness)

    def test_project_symbol_library_is_complete(self):
        self.assertIn("MIDI.kicad_sym", self.library_table)
        for name in ("DRV5055","R","C","TMUX1136","OPA2320","OPA320","ESD341","TRRS_WITNESS"):
            self.assertIn(f'(symbol "MIDI:{name}"', self.sources["witness"])
        used = set()
        for source in self.sources.values():
            used.update(re.findall(r'\(lib_id "MIDI:([^"]+)"', source))
        defined = set(re.findall(r'\(symbol "([^"]+)"', self.library))
        defined = {name for name in defined if not name.endswith(("_0_1","_1_1"))}
        self.assertTrue(used)
        self.assertTrue(used.issubset(defined), sorted(used-defined))

    def test_wires_are_orthogonal_and_all_geometry_is_on_127mm_grid(self):
        for page, source in self.sources.items():
            for x1,y1,x2,y2 in wire_segments(source):
                self.assertTrue(abs(x1-x2)<1e-6 or abs(y1-y2)<1e-6, f"{page}: diagonal wire")
                for value in (x1,y1,x2,y2):
                    self.assertAlmostEqual(value/1.27,round(value/1.27),places=6)
            body = after_lib_symbols(source)
            for m in re.finditer(r'\((?:global_label|hierarchical_label) "[^"]+" \(shape \w+\) \(at (-?[\d.]+) (-?[\d.]+)', body):
                for value in (float(m.group(1)),float(m.group(2))):
                    self.assertAlmostEqual(value/1.27,round(value/1.27),places=6)
            for block in component_instances(source):
                m = re.search(r'\(at (-?[\d.]+) (-?[\d.]+) (\d+)\)', block)
                self.assertIsNotNone(m)
                for value in (float(m.group(1)),float(m.group(2))):
                    self.assertAlmostEqual(value/1.27,round(value/1.27),places=6)

    def test_component_reference_and_value_text_remain_horizontal(self):
        for page in ("hall","witness"):
            for block in component_instances(self.sources[page]):
                symbol_at = re.search(r'\(at [^ ]+ [^ ]+ (\d+)\)', block)
                angle = int(symbol_at.group(1)) if symbol_at else 0
                for prop in re.finditer(r'\(property "(?:Reference|Value)" "[^"]+" \(at [^ ]+ [^ ]+ (\d+)\)', block):
                    self.assertEqual((angle+int(prop.group(1)))%180,0,f"{page}: rotated component text")


if __name__ == "__main__":
    unittest.main()
