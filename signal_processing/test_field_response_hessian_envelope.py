import copy
import json
import math
from pathlib import Path
import unittest

from field_response_hessian_envelope import (
    DOMAIN_COVERAGE,
    build_hessian_bound_template,
    build_hessian_remainder_envelope,
    canonical_json_sha256,
    displacement_domain_sha256,
    validate_hessian_bound_document,
)
from magnetic_field_map_contract import SENSOR_CHANNEL_IDS
from test_magnetic_field_map_contract import valid_test_fixture


def valid_hessian_bound_fixture(field_map):
    template = build_hessian_bound_template(field_map)
    return {
        **template,
        "evidence_class": "fea",
        "bound_method": "interval_arithmetic",
        "provenance": {
            "producer_name": "test-only synthetic fixture",
            "producer_version": "1",
            "created_utc": "2026-12-04T00:00:00Z",
            "source_reference": "TEST ONLY; not an FEA result or physical field measurement",
            "source_sha256": "a" * 64,
            "configuration_sha256": "b" * 64,
            "solver_name": "test-only",
            "solver_version": "0",
            "model_sha256": "c" * 64,
            "mesh_sha256": "d" * 64,
            "convergence_reference": "TEST ONLY; no solver convergence evidence",
        },
        "sensor_hessian_bounds": [
            {
                "sensor_channel_id": channel_id,
                "hessian_abs_upper_bound_t_per_m2": [
                    [[0.0 for _ in range(7)] for _ in range(7)]
                    for _ in range(3)
                ],
            }
            for channel_id in SENSOR_CHANNEL_IDS
        ],
    }


class FieldResponseHessianEnvelopeTests(unittest.TestCase):
    def test_schema_fixes_whole_domain_coverage_and_tensor_dimensions(self):
        root = Path(__file__).resolve().parents[1]
        schema = json.loads(
            (root / "hardware" / "magnetic-model" / "field-response-hessian-bound.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["domain_coverage"]["const"], DOMAIN_COVERAGE)
        self.assertEqual(schema["properties"]["sensor_hessian_bounds"]["minItems"], 9)
        self.assertEqual(schema["properties"]["sensor_hessian_bounds"]["maxItems"], 9)
        tensor = schema["$defs"]["tensor3x7x7"]
        self.assertEqual((tensor["minItems"], tensor["maxItems"]), (3, 3))
        matrix = schema["$defs"]["matrix7"]
        self.assertEqual((matrix["minItems"], matrix["maxItems"]), (7, 7))
        row = schema["$defs"]["row7"]
        self.assertEqual((row["minItems"], row["maxItems"]), (7, 7))
        self.assertEqual(row["items"]["minimum"], 0)
        self.assertEqual(
            schema["$defs"]["sensorBound"]["properties"]["sensor_channel_id"]["enum"],
            list(SENSOR_CHANNEL_IDS),
        )
        fea_provenance = schema["allOf"][0]["then"]["properties"]["provenance"]
        analytical_provenance = schema["allOf"][1]["then"]["properties"]["provenance"]
        self.assertIn("not", fea_provenance)
        self.assertIn("not", analytical_provenance)
        self.assertIn(
            {"required": ["method_reference"]},
            fea_provenance["not"]["anyOf"],
        )
        self.assertIn(
            {"required": ["solver_name"]},
            analytical_provenance["not"]["anyOf"],
        )


    def setUp(self):
        self.field_map = valid_test_fixture()
        self.bounds = valid_hessian_bound_fixture(self.field_map)

    def test_template_is_bound_to_exact_map_and_domain_with_fillable_shape(self):
        template = build_hessian_bound_template(self.field_map)
        self.assertEqual(template["field_map_document_sha256"], canonical_json_sha256(self.field_map))
        self.assertEqual(template["displacement_domain_sha256"], displacement_domain_sha256(self.field_map))
        self.assertEqual(template["domain_coverage"], DOMAIN_COVERAGE)
        self.assertIsNone(template["evidence_class"])
        self.assertIsNone(template["bound_method"])
        self.assertIsNone(template["provenance"])
        self.assertEqual(len(template["sensor_hessian_bounds"]), 9)
        self.assertEqual(
            template["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"],
            [[[None] * 7 for _ in range(7)] for _ in range(3)],
        )

    def test_single_hessian_diagonal_entry_produces_exact_taylor_remainder(self):
        # For x_1 in [-1 mm, +1 mm], M_0000 = 2 T/m^2 gives
        # 0.5 * 2 * (0.001 m)^2 = 1 microtesla.
        self.bounds["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = 2.0
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        component_bound = report["per_sensor"][0]["field_component_absolute_remainder_bounds_t"][0]
        vector_bound = report["per_sensor"][0]["field_vector_remainder_norm_bound_t"]
        self.assertGreaterEqual(component_bound, 1e-6)
        self.assertLess(component_bound, 1e-6 * (1.0 + 1e-12))
        self.assertGreaterEqual(vector_bound, component_bound)
        self.assertEqual(report["maximum_sensor_field_vector_remainder_bound_t"], vector_bound)
        self.assertEqual(
            report["per_sensor"][0]["field_component_absolute_remainder_bounds_t"][1:],
            [0.0, 0.0],
        )

    def test_full_uniform_hessian_envelope_uses_all_49_terms(self):
        for sensor in self.bounds["sensor_hessian_bounds"]:
            for component in sensor["hessian_abs_upper_bound_t_per_m2"]:
                for row in component:
                    for column in range(7):
                        row[column] = 1.0
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        expected_component = 0.5 * 49 * (0.001 ** 2)
        expected_vector = (3 ** 0.5) * expected_component
        self.assertAlmostEqual(
            report["per_sensor"][0]["field_component_absolute_remainder_bounds_t"][0],
            expected_component,
            places=15,
        )
        self.assertAlmostEqual(
            report["maximum_sensor_field_vector_remainder_bound_t"],
            expected_vector,
            places=15,
        )

    def test_zero_hessian_envelope_reports_zero_conditional_bound(self):
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        self.assertEqual(report["maximum_sensor_field_vector_remainder_bound_t"], 0.0)
        self.assertEqual(report["status"], "calculated_from_declared_hessian_suprema_not_independently_verified")

    def test_report_never_promotes_contract_or_computes_relative_error(self):
        before = copy.deepcopy(self.field_map)
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        self.assertEqual(self.field_map, before)
        self.assertFalse(report["contract_promotion"]["allowed"])
        self.assertFalse(report["contract_promotion"]["response_model_validation_status_mutated"])
        self.assertEqual(report["relative_error_fraction"]["status"], "not_computed")
        self.assertEqual(report["relative_error_fraction"]["reason"], "No traceable minimum-string dynamic field bound has been supplied.")
        self.assertIn("not independently prove", report["contract_promotion"]["reason"])

    def test_report_binds_all_source_documents_and_keeps_provenance(self):
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        self.assertEqual(report["field_map_document_sha256"], canonical_json_sha256(self.field_map))
        self.assertEqual(report["displacement_domain_sha256"], displacement_domain_sha256(self.field_map))
        self.assertEqual(report["hessian_bound_document_sha256"], canonical_json_sha256(self.bounds))
        self.assertEqual(report["evidence_class"], "fea")
        self.assertEqual(report["bound_method"], "interval_arithmetic")
        self.assertEqual(report["domain_coverage"], DOMAIN_COVERAGE)
        self.assertEqual(report["floating_point_arithmetic"]["format"], "IEEE-754 binary64")
        self.assertIn("expanded upward by one ULP", report["floating_point_arithmetic"]["rounding"])
        self.assertGreater(report["displacement_absolute_radii_m"][0], 0.001)

    def test_positive_bounds_are_outward_rounded_but_exact_zero_stays_zero(self):
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        self.assertGreater(report["displacement_absolute_radii_m"][0], 0.001)
        self.assertEqual(
            report["per_sensor"][0]["field_component_absolute_remainder_bounds_t"],
            [0.0, 0.0, 0.0],
        )
        self.bounds["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = 2.0
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        self.assertGreater(
            report["per_sensor"][0]["field_component_absolute_remainder_bounds_t"][0],
            0.0,
        )

    def test_positive_hessian_terms_that_underflow_remain_nonzero_upper_bounds(self):
        least_positive = math.nextafter(0.0, math.inf)
        self.bounds["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = least_positive
        report = build_hessian_remainder_envelope(self.field_map, self.bounds)
        self.assertGreater(
            report["per_sensor"][0]["field_component_absolute_remainder_bounds_t"][0],
            0.0,
        )

    def test_rejects_integer_values_that_overflow_binary64(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = 10 ** 10000
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_rejects_upward_rounding_overflow_for_maximum_float(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = float.fromhex("0x1.fffffffffffffp+1023")
        with self.assertRaisesRegex(ValueError, "upward-rounded"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_rejects_field_map_digest_and_domain_digest_mismatch(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["field_map_document_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "field_map_document_sha256"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["displacement_domain_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "displacement_domain_sha256"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_rejects_sampled_only_domain_coverage_and_unknown_bound_method(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["domain_coverage"] = "sampled_points_only"
        with self.assertRaisesRegex(ValueError, "domain_coverage"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["bound_method"] = "eyeballed_interpolation"
        with self.assertRaisesRegex(ValueError, "bound_method"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_rejects_malformed_sensor_order_or_tensor_dimensions(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["sensor_channel_id"] = SENSOR_CHANNEL_IDS[1]
        with self.assertRaisesRegex(ValueError, "sensor_channel_id"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0].pop()
        with self.assertRaisesRegex(ValueError, "seven rows"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0].pop()
        with self.assertRaisesRegex(ValueError, "seven columns"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_rejects_negative_nonfinite_boolean_and_missing_hessian_bounds(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = -1.0
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = True
        with self.assertRaisesRegex(ValueError, "finite non-negative"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["sensor_hessian_bounds"].pop()
        with self.assertRaisesRegex(ValueError, "exactly nine"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_requires_traceable_fea_provenance(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["provenance"]["mesh_sha256"] = "not-a-hash"
        with self.assertRaisesRegex(ValueError, "mesh_sha256"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["provenance"].pop("convergence_reference")
        with self.assertRaisesRegex(ValueError, "convergence_reference"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["provenance"]["unexpected_note"] = "not part of the schema"
        with self.assertRaisesRegex(ValueError, "unexpected fields"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_analytical_bound_requires_proof_and_independent_review_references(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["evidence_class"] = "analytical"
        invalid["bound_method"] = "analytic_derivative_enclosure"
        invalid["provenance"] = {
            "producer_name": "analytical",
            "producer_version": "1",
            "created_utc": "2026-12-04T00:00:00Z",
            "source_reference": "test-only",
            "source_sha256": "a" * 64,
            "configuration_sha256": "b" * 64,
        }
        with self.assertRaisesRegex(ValueError, "method_reference"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid["provenance"].update({
            "method_reference": "test method",
            "proof_reference": "test proof",
            "independent_review_reference": "test independent review",
        })
        report = build_hessian_remainder_envelope(self.field_map, invalid)
        self.assertEqual(report["evidence_class"], "analytical")

    def test_rejects_unhashable_evidence_and_bound_method_values(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["evidence_class"] = ["fea"]
        with self.assertRaisesRegex(ValueError, "evidence_class"):
            validate_hessian_bound_document(self.field_map, invalid)
        invalid = copy.deepcopy(self.bounds)
        invalid["bound_method"] = ["interval_arithmetic"]
        with self.assertRaisesRegex(ValueError, "bound_method"):
            validate_hessian_bound_document(self.field_map, invalid)

    def test_rejects_numeric_overflow_in_calculated_remainder(self):
        invalid = copy.deepcopy(self.bounds)
        for string in self.field_map["strings"]:
            string["validated_displacement_range_m"] = [-1e200, 1e200]
        # Rebind the input to the changed displacement box, then use a huge
        # finite Hessian entry whose product with the box radius overflows.
        invalid["field_map_document_sha256"] = canonical_json_sha256(self.field_map)
        from field_response_hessian_envelope import displacement_domain_sha256
        invalid["displacement_domain_sha256"] = displacement_domain_sha256(self.field_map)
        invalid["sensor_hessian_bounds"][0]["hessian_abs_upper_bound_t_per_m2"][0][0][0] = 1e200
        with self.assertRaisesRegex(ValueError, "overflowed"):
            build_hessian_remainder_envelope(self.field_map, invalid)

    def test_rejects_unknown_top_level_keys(self):
        invalid = copy.deepcopy(self.bounds)
        invalid["claim"] = "verified"
        with self.assertRaisesRegex(ValueError, "unexpected claim"):
            validate_hessian_bound_document(self.field_map, invalid)


if __name__ == "__main__":
    unittest.main()
