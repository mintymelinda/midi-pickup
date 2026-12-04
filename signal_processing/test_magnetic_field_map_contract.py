import copy
import unittest

from magnetic_field_map_contract import (
    SENSOR_CHANNEL_IDS,
    STRING_IDS,
    predict_linearized_sensor_field_t,
    projected_response_matrix_t_per_m,
    validate_field_map,
)


def valid_test_fixture(evidence_class="fea"):
    """Synthetic unit-test fixture only; never a physical geometry dataset."""
    provenance = {
        "source_type": evidence_class,
        "producer_name": "unit-test fixture",
        "producer_version": "1",
        "created_utc": "2026-12-04T00:00:00Z",
        "source_reference": "test-only fixture, not a physical result",
        "source_sha256": "0" * 64,
        "configuration_sha256": "1" * 64,
    }
    if evidence_class == "fea":
        provenance.update({
            "solver_name": "test-only",
            "solver_version": "0",
            "model_sha256": "2" * 64,
            "mesh_sha256": "3" * 64,
            "convergence_reference": "unit-test only",
        })
    else:
        provenance.update({
            "instrument_name": "test-only",
            "instrument_model": "fixture",
            "calibration_reference": "unit-test only",
            "measurement_method": "synthetic test data; not a measurement",
        })
    return {
        "schema_version": "1.0",
        "dataset_id": "unit-test-only-not-a-field-map",
        "evidence_class": evidence_class,
        "provenance": provenance,
        "coordinate_frame": {
            "convention": "right_handed_cartesian",
            "length_unit": "m",
            "field_unit": "T",
            "origin_description": "test-only origin",
            "axes_description": {"x": "test x", "y": "test y", "z": "test z"},
        },
        "sensor_channels": [
            {
                "channel_id": channel_id,
                "position_m": [index * 0.001, 0.0, 0.02],
                "sensitive_axis_unit": [0.0, 0.0, 1.0],
            }
            for index, channel_id in enumerate(SENSOR_CHANNEL_IDS)
        ],
        "strings": [
            {
                "string_id": string_id,
                "centerline_position_m": [index * 0.01, 0.01, 0.0],
                "displacement_axis_unit": [0.0, 1.0, 0.0],
                "validated_displacement_range_m": [-0.001, 0.001],
            }
            for index, string_id in enumerate(STRING_IDS)
        ],
        "static_field_vector_t": [[0.0, 0.0, 0.008] for _ in range(9)],
        "dB_vector_d_displacement_t_per_m": [
            [[0.0, 0.0, 0.1] for _ in range(7)] for _ in range(9)
        ],
        "response_model": {
            "kind": "first_order_single_string_derivative",
            "combination_rule": "sum_individual_string_perturbations",
            "validation_status": "not_assessed",
            "validation_error_fraction": None,
            "validation_reference": None,
            "limitations": [
                "TEST ONLY: local derivative and additive superposition are not physically validated"
            ],
        },
        "uncertainty": {
            "status": "not_quantified",
            "notes": "TEST ONLY fixture; uncertainty is not physical or statistically meaningful",
        },
    }


class MagneticFieldMapContractTests(unittest.TestCase):
    def test_valid_fea_contract_fixture_is_accepted(self):
        self.assertEqual(validate_field_map(valid_test_fixture("fea")), [])

    def test_valid_measurement_contract_requires_instrument_calibration_provenance(self):
        self.assertEqual(validate_field_map(valid_test_fixture("measured")), [])
        fixture = valid_test_fixture("measured")
        del fixture["provenance"]["calibration_reference"]
        self.assertTrue(any("calibration_reference" in error for error in validate_field_map(fixture)))

    def test_synthetic_and_gaussian_proxy_data_are_rejected_as_field_map_evidence(self):
        fixture = valid_test_fixture()
        fixture["evidence_class"] = "synthetic"
        self.assertTrue(any("evidence_class" in error for error in validate_field_map(fixture)))

    def test_channel_order_and_count_are_fixed(self):
        fixture = valid_test_fixture()
        fixture["sensor_channels"][1]["channel_id"] = "string_observation_2"
        self.assertTrue(any("channel order" in error for error in validate_field_map(fixture)))
        fixture["sensor_channels"].pop()
        self.assertTrue(any("nine ordered" in error for error in validate_field_map(fixture)))

    def test_string_order_and_count_are_fixed(self):
        fixture = valid_test_fixture()
        fixture["strings"][0]["string_id"] = "string_7"
        self.assertTrue(any("string order" in error for error in validate_field_map(fixture)))
        fixture["strings"].pop()
        self.assertTrue(any("seven ordered" in error for error in validate_field_map(fixture)))

    def test_tensor_dimensions_are_strictly_nine_by_seven_by_three(self):
        fixture = valid_test_fixture()
        fixture["dB_vector_d_displacement_t_per_m"][0].pop()
        self.assertTrue(any("expected exactly 7 vectors" in error for error in validate_field_map(fixture)))

    def test_axes_must_be_normalized_and_units_must_be_si(self):
        fixture = valid_test_fixture()
        fixture["sensor_channels"][0]["sensitive_axis_unit"] = [0.0, 0.0, 2.0]
        fixture["coordinate_frame"]["field_unit"] = "mT"
        errors = validate_field_map(fixture)
        self.assertTrue(any("normalized" in error for error in errors))
        self.assertTrue(any("metres and fields must use tesla" in error for error in errors))

    def test_displacement_domain_must_span_the_reference_position(self):
        fixture = valid_test_fixture()
        fixture["strings"][0]["validated_displacement_range_m"] = [0.0, 0.001]
        self.assertTrue(any("minimum < 0 < maximum" in error for error in validate_field_map(fixture)))

    def test_provenance_hashes_and_timestamp_are_required(self):
        fixture = valid_test_fixture()
        fixture["provenance"]["source_sha256"] = "not-a-hash"
        fixture["provenance"]["created_utc"] = "not-a-date"
        errors = validate_field_map(fixture)
        self.assertTrue(any("source_sha256" in error for error in errors))
        self.assertTrue(any("created_utc" in error for error in errors))

    def test_linear_prediction_is_blocked_until_error_bound_is_validated(self):
        fixture = valid_test_fixture()
        with self.assertRaisesRegex(ValueError, "blocked until an error bound"):
            predict_linearized_sensor_field_t(fixture, [0.0] * 7)

    def test_projection_is_available_but_does_not_claim_validation(self):
        fixture = valid_test_fixture()
        projected = projected_response_matrix_t_per_m(fixture)
        self.assertEqual(len(projected), 9)
        self.assertTrue(all(row == [0.1] * 7 for row in projected))
        self.assertEqual(fixture["response_model"]["validation_status"], "not_assessed")

    def test_verified_linear_prediction_obeys_displacement_domain(self):
        fixture = valid_test_fixture()
        fixture["response_model"]["validation_status"] = "verified_with_error_bound"
        fixture["response_model"]["validation_error_fraction"] = 0.05
        fixture["response_model"]["validation_reference"] = "test-only validation record"
        fields = predict_linearized_sensor_field_t(fixture, [0.0001] * 7)
        self.assertEqual(len(fields), 9)
        self.assertAlmostEqual(fields[0][2], 0.00807)
        with self.assertRaisesRegex(ValueError, "outside the validated domain"):
            predict_linearized_sensor_field_t(fixture, [0.002] + [0.0] * 6)

    def test_boolean_and_nonfinite_numbers_are_not_valid_measurements(self):
        fixture = valid_test_fixture()
        fixture["static_field_vector_t"][0][0] = True
        self.assertTrue(any("finite numbers" in error for error in validate_field_map(fixture)))
        fixture = valid_test_fixture()
        fixture["static_field_vector_t"][0][0] = float("nan")
        self.assertTrue(any("finite numbers" in error for error in validate_field_map(fixture)))


if __name__ == "__main__":
    unittest.main()
