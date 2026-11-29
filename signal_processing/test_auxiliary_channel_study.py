import unittest

import numpy as np

from auxiliary_channel_study import (
    ADC_DIFFERENTIAL_FULL_SCALE_V,
    ADC_LSB_V,
    SAMPLE_RATE_HZ,
    adc_quantize,
    build_report,
    calibration_cases,
    peak_amplitude,
    tone,
    witness_cases,
)


class AuxiliaryChannelStudyTests(unittest.TestCase):
    def test_calibration_sweeps_recover_known_amplitude_and_frequency(self):
        cases = calibration_cases()
        self.assertEqual(len(cases), 12)
        for case in cases:
            self.assertEqual(case["clip_samples"], 0)
            self.assertLess(abs(case["amplitude_error_percent"]), 0.01)
            self.assertLess(abs(case["measured_frequency_hz"] - case["source_frequency_hz"]), 0.2)

    def test_adc_quantizer_reports_clipping(self):
        source = np.array([-1.5, -1.2, 0.0, 1.2, 1.5], dtype=np.float64)
        measured, clips = adc_quantize(source)
        self.assertEqual(clips, 3)
        self.assertAlmostEqual(measured[0], -ADC_DIFFERENTIAL_FULL_SCALE_V)
        self.assertLess(measured[-1], ADC_DIFFERENTIAL_FULL_SCALE_V)
        self.assertAlmostEqual(ADC_LSB_V, 2.4 / (2**24))

    def test_witness_scenarios_keep_hum_and_string_leakage_distinct(self):
        cases = {case["name"]: case for case in witness_cases()}
        self.assertEqual(set(cases), {
            "quiet_floor", "mains_50hz", "mains_60hz",
            "switching_interference", "string_field_leakage",
        })
        self.assertGreater(cases["mains_50hz"]["mains_50hz_peak_v"], 0.007)
        self.assertGreater(cases["mains_60hz"]["mains_60hz_peak_v"], 0.007)
        self.assertGreater(cases["string_field_leakage"]["expected_component_peak_v"], 0.009)
        self.assertEqual(cases["mains_50hz"]["clip_samples"], 0)

    def test_report_is_deterministic_and_labels_evidence(self):
        first = build_report()
        second = build_report()
        self.assertEqual(first, second)
        self.assertEqual(first["evidence_class"], "synthetic_test")
        self.assertEqual(first["sample_rate_hz"], SAMPLE_RATE_HZ)
        self.assertEqual(len(first["calibration_cases"]), 12)
        self.assertEqual(len(first["witness_cases"]), 5)


if __name__ == "__main__":
    unittest.main()
