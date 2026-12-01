import unittest

import numpy as np

from multi_channel_interference_study import (
    CHANNELS,
    calibrate_transfer_matrix,
    run_study,
    transfer_matrix,
)


class MultiChannelInterferenceStudyTests(unittest.TestCase):
    def test_transfer_matrix_is_identity_without_coupling(self):
        np.testing.assert_allclose(transfer_matrix(0.0, 0.0), np.eye(CHANNELS))

    def test_isolated_calibration_recovers_known_channel_transfer(self):
        truth = transfer_matrix()
        estimate, rows = calibrate_transfer_matrix(truth)
        self.assertEqual(len(rows), CHANNELS)
        self.assertLess(np.linalg.norm(estimate - truth) / np.linalg.norm(truth), 0.02)

    def test_study_keeps_all_seven_chord_channels_independent(self):
        report = run_study()
        self.assertEqual(len(report["chord_channels"]), CHANNELS)
        self.assertEqual([row["channel"] for row in report["chord_channels"]], list(range(CHANNELS)))
        self.assertEqual(report["aggregate"]["channels_total"], CHANNELS)

    def test_correction_reduces_mixture_error_without_hard_channel_suppression(self):
        report = run_study()
        self.assertEqual(report["aggregate"]["channels_with_lower_reconstruction_error"], CHANNELS)
        self.assertEqual(report["aggregate"]["inactive_channels_with_valid_corrected_candidate"], 0)
        self.assertTrue(all(
            row["corrected_error_rms"] < row["raw_mixture_error_rms"]
            for row in report["chord_channels"]
        ))

    def test_report_labels_evidence_synthetic_and_documents_physical_limits(self):
        report = run_study()
        self.assertEqual(report["evidence_class"], "synthetic_test")
        self.assertTrue(any("frequency-dependent" in item for item in report["limitations"]))
        self.assertIn("relative_calibration_matrix_error", report["model"])


if __name__ == "__main__":
    unittest.main()
