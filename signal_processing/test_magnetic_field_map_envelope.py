import unittest

from magnetic_field_map_contract import projected_response_matrix_t_per_m
from magnetic_field_map_envelope import build_field_envelope
from test_magnetic_field_map_contract import valid_test_fixture


class MagneticFieldMapEnvelopeTests(unittest.TestCase):
    def verified_fixture(self):
        fixture = valid_test_fixture()
        fixture["response_model"]["validation_status"] = "verified_with_error_bound"
        fixture["response_model"]["validation_error_fraction"] = 0.05
        fixture["response_model"]["validation_reference"] = "test-only reviewed validation record"
        return fixture

    def test_envelope_projects_axes_and_bounds_all_seven_displacements(self):
        report = build_field_envelope(self.verified_fixture())
        self.assertEqual(report["status"], "passed")
        self.assertEqual((report["sensor_count"], report["string_count"]), (9, 7))
        self.assertEqual(report["validation"]["error_fraction"], 0.05)
        for row in report["sensor_envelopes"]:
            self.assertAlmostEqual(row["static_hall_axis_field_t"], 0.008)
            self.assertAlmostEqual(row["hall_axis_field_range_t"][0], 0.0073)
            self.assertAlmostEqual(row["hall_axis_field_range_t"][1], 0.0087)
            self.assertEqual(len(row["string_contributions"]), 7)

    def test_projection_matches_contract_projector(self):
        fixture = self.verified_fixture()
        report = build_field_envelope(fixture)
        projected = projected_response_matrix_t_per_m(fixture)
        self.assertEqual(report["sensor_envelopes"][0]["string_contributions"][0]["response_t_per_m"], projected[0][0])

    def test_prediction_is_blocked_without_explicit_validation_error_bound(self):
        with self.assertRaisesRegex(ValueError, "blocked until an error bound"):
            build_field_envelope(valid_test_fixture())

    def test_structurally_invalid_dataset_is_rejected(self):
        fixture = self.verified_fixture()
        fixture["strings"][0]["validated_displacement_range_m"] = [0.0, 0.001]
        with self.assertRaisesRegex(ValueError, "Invalid field-map input"):
            build_field_envelope(fixture)

    def test_negative_derivative_orders_interval_endpoints(self):
        fixture = self.verified_fixture()
        fixture["dB_vector_d_displacement_t_per_m"][0][0][2] = -0.2
        row = build_field_envelope(fixture)["sensor_envelopes"][0]
        self.assertAlmostEqual(row["hall_axis_field_range_t"][0], 0.0072)
        self.assertAlmostEqual(row["hall_axis_field_range_t"][1], 0.0088)


if __name__ == "__main__":
    unittest.main()
