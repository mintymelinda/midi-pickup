import tempfile, unittest
from pathlib import Path
import numpy as np
from pitch_benchmark import SAMPLE_RATE, generate_fixture, _fixture_spec
from tracker_study import WINDOWS, HOP_SIZE, yin_confident, run_study

class TrackerStudyTests(unittest.TestCase):
    def test_windows_and_cadence(self):
        self.assertEqual(WINDOWS,{"64ms":2048,"96ms":3072,"128ms":4096})
        self.assertEqual((SAMPLE_RATE,HOP_SIZE),(32000,256))
    def test_clean_low_b_and_confidence(self):
        spec=next(s for s in _fixture_spec() if s["id"]=="low_b_fundamental")
        samples,_=generate_fixture(spec); result=yin_confident(samples[14976:17024,0])
        self.assertIsNotNone(result["frequency_hz"]); self.assertGreater(result["confidence"],0.5)
        self.assertLess(abs(1200*np.log2(result["frequency_hz"]/61.7354)),20)
    def test_silence_rejected(self):
        result=yin_confident(np.zeros(2048)); self.assertIsNone(result["frequency_hz"])
        self.assertEqual(result["confidence"],0.0)
    def test_report_has_all_windows_and_thresholds(self):
        with tempfile.TemporaryDirectory() as d:
            report=run_study(Path(d)/"study.json")
            self.assertEqual([x["window"] for x in report["windows"]],["64ms","96ms","128ms"])
            self.assertEqual(report["acceptance_thresholds"]["decision_latency_ms"],70.0)
            self.assertTrue(all("octave_error_rate" in x for x in report["windows"]))
if __name__=="__main__": unittest.main()
