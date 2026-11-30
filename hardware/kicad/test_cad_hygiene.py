from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parent


class CadHygieneTests(unittest.TestCase):
    def test_live_controller_signal_labels_are_not_marked_no_connect(self):
        schematic = (ROOT / "rev-a-controller.kicad_sch").read_text(encoding="utf-8")
        live_labels = re.findall(
            r'\(label "(?:MODULE_ID|CAL_PWM|AUX_SOURCE_SEL)" \(at ([\d.]+) ([\d.]+)',
            schematic,
        )
        no_connects = set(
            re.findall(r'\(no_connect \(at ([\d.]+) ([\d.]+)\)', schematic)
        )
        self.assertTrue(live_labels)
        for position in live_labels:
            self.assertNotIn(position, no_connects, f"live signal label at {position} has a no-connect marker")

    def test_c100_reference_is_clear_of_adjacent_c6_pad(self):
        board = (ROOT / "rev-a-controller.kicad_pcb").read_text(encoding="utf-8")
        start = board.index('(property "Reference" "C100"')
        end = board.index('(property "Value" "1.0uF"', start)
        reference = board[start:end]
        self.assertIn("(at 0 2 0)", reference)


if __name__ == "__main__":
    unittest.main()
