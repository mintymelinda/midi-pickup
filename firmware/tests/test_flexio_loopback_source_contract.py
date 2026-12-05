from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class FlexIOLoopbackSourceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/src/flexio_loopback_main.cpp").read_text(encoding="utf-8")
        cls.guide = (
            ROOT / "docs/physical-characterization-p0-flexio-loopback-prototype.md"
        ).read_text(encoding="utf-8")

    def test_timer_uses_rising_edge_one_shot_enable(self):
        self.assertIn("FLEXIO_TIMCFG_ENABLE_ON_TRIGGER_RISING", self.source)
        self.assertNotIn("FLEXIO_TIMCFG_ENABLE_WHEN_TRIGGER_HIGH", self.source)
        self.assertIn("FLEXIO_TIMCFG_DISABLE_ON_TIMER_COMPARE", self.source)

    def test_documented_trigger_is_one_shot_and_remains_physical_evidence_open(self):
        self.assertIn("trigger rising edge", self.guide)
        self.assertIn("still-high trigger level does not satisfy another rising-edge enable event", self.guide)
        self.assertIn("Confirm the external GPIO trigger is accepted", self.guide)
        self.assertIn("64-cycle burst", self.guide)


if __name__ == "__main__":
    unittest.main()
