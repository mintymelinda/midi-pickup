from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parent


class ProjectSymbolLibraryTests(unittest.TestCase):
    def test_all_controller_and_sensor_midi_symbol_ids_exist_in_project_library(self):
        controller = (ROOT / "rev-a-controller.kicad_sch").read_text(encoding="utf-8")
        sensor = (ROOT / "rev-a-sensor-strip.kicad_sch").read_text(encoding="utf-8")
        library = (ROOT / "MIDI.kicad_sym").read_text(encoding="utf-8")
        used = set(re.findall(r'\(lib_id "MIDI:([^"]+)"\)', controller + sensor))
        defined = set(re.findall(r'^\(symbol "([^"]+)"', library, re.MULTILINE))
        self.assertEqual(used, defined)
        self.assertIn("DRV5055A2", defined)

    def test_project_symbol_table_registers_midi_library(self):
        table = (ROOT / "sym-lib-table").read_text(encoding="utf-8")
        self.assertIn('(name "MIDI")', table)
        self.assertIn("$" + "{KIPRJMOD}/MIDI.kicad_sym", table)


if __name__ == "__main__":
    unittest.main()
