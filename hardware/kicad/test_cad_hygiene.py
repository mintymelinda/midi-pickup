from pathlib import Path
import unittest

ROOT = Path(__file__).parent


class CadHygieneTests(unittest.TestCase):
    def test_module_id_controller_pin_is_not_marked_no_connect(self):
        schematic = (ROOT / "rev-a-controller.kicad_sch").read_text(encoding="utf-8")
        self.assertIn('(label "MODULE_ID" (at 367.380 188.730', schematic)
        self.assertNotIn('(no_connect (at 367.380 188.730)', schematic)

    def test_c100_reference_is_clear_of_adjacent_c6_pad(self):
        board = (ROOT / "rev-a-controller.kicad_pcb").read_text(encoding="utf-8")
        start = board.index('(property "Reference" "C100"')
        end = board.index('(property "Value" "1.0uF"', start)
        reference = board[start:end]
        self.assertIn("(at 1.5 -1.68 0)", reference)


if __name__ == "__main__":
    unittest.main()
