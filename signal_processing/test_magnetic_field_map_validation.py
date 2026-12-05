import copy
import json
from pathlib import Path
import unittest

from magnetic_field_map_contract import SENSOR_CHANNEL_IDS
from magnetic_field_map_validation import (
    SAMPLING_PLAN_VERSION,
    build_linearity_audit,
    build_sampling_plan_document,
    canonical_json_sha256,
    generate_sampling_plan,
    validate_validation_samples,
)
from test_magnetic_field_map_contract import valid_test_fixture


def valid_validation_fixture(field_map, *, interaction_t_per_m2=0.0):
    """Synthetic validation samples for unit tests only; never physical evidence."""
    plan = generate_sampling_plan(field_map)
    records = []
    for sample in plan:
        displacement = sample["displacements_m"]
        field_vectors = []
        for sensor_index in range(9):
            vector = [
                float(field_map["static_field_vector_t"][sensor_index][axis])
                + sum(
                    float(field_map["dB_vector_d_displacement_t_per_m"][sensor_index][string_index][axis])
                    * displacement[string_index]
                    for string_index in range(7)
                )
                for axis in range(3)
            ]
            # Optional synthetic pairwise interaction used only to verify residual reporting.
            if interaction_t_per_m2:
                for first in range(7):
                    for second in range(first + 1, 7):
                        vector[2] += (
                            interaction_t_per_m2
                            * displacement[first]
                            * displacement[second]
                        )
            field_vectors.append(vector)
        records.append({
            "sample_id": sample["sample_id"],
            "displacements_m": list(displacement),
            "sensor_field_vector_t": field_vectors,
        })
    return {
        "schema_version": "1.0",
        "dataset_id": field_map["dataset_id"],
        "field_map_document_sha256": canonical_json_sha256(field_map),
        "sampling_plan_version": SAMPLING_PLAN_VERSION,
        "sampling_plan_sha256": canonical_json_sha256(plan),
        "evidence_class": "fea",
        "provenance": {
            "source_type": "fea",
            "producer_name": "test-only synthetic validation fixture",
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
        "samples": records,
    }


class MagneticFieldMapValidationTests(unittest.TestCase):
    def test_validation_sample_schema_is_strict_and_fixes_sample_dimensions(self):
        root = Path(__file__).resolve().parents[1]
        schema = json.loads(
            (root / "hardware" / "magnetic-model" / "field-response-validation.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["samples"]["minItems"], 99)
        self.assertEqual(schema["properties"]["samples"]["maxItems"], 99)
        sample_properties = schema["properties"]["samples"]["items"]["properties"]
        self.assertEqual(sample_properties["displacements_m"]["$ref"], "#/$defs/seven_displacements")
        self.assertEqual(sample_properties["sensor_field_vector_t"]["$ref"], "#/$defs/nine_vectors")
        self.assertEqual(schema["$defs"]["seven_displacements"]["minItems"], 7)
        self.assertEqual(schema["$defs"]["seven_displacements"]["maxItems"], 7)
        self.assertEqual(schema["$defs"]["nine_vectors"]["minItems"], 9)
        self.assertEqual(schema["$defs"]["nine_vectors"]["maxItems"], 9)
        self.assertEqual(schema["$defs"]["vec3"]["minItems"], 3)
        self.assertEqual(schema["$defs"]["vec3"]["maxItems"], 3)
        self.assertIn("field_map_document_sha256", schema["required"])
        self.assertIn("provenance", schema["required"])


    def setUp(self):
        self.field_map = valid_test_fixture()
        self.validation = valid_validation_fixture(self.field_map)

    def test_sampling_plan_has_baseline_single_and_pairwise_endpoint_coverage(self):
        plan = generate_sampling_plan(self.field_map)
        self.assertEqual(len(plan), 99)
        self.assertEqual(plan[0]["sample_id"], "baseline")
        self.assertEqual(sum(row["kind"] == "single_string_endpoint" for row in plan), 14)
        self.assertEqual(sum(row["kind"] == "pairwise_endpoint" for row in plan), 84)
        self.assertEqual(len({row["sample_id"] for row in plan}), 99)
        self.assertEqual(plan[1]["sample_id"], "single_s1_min")
        self.assertEqual(plan[-1]["sample_id"], "pair_s6_max_s7_max")

    def test_exported_plan_scaffold_is_bound_to_the_field_map(self):
        plan_document = build_sampling_plan_document(self.field_map)
        expected_plan = generate_sampling_plan(self.field_map)
        self.assertEqual(len(plan_document["samples"]), 99)
        self.assertEqual(
            plan_document["field_map_document_sha256"],
            canonical_json_sha256(self.field_map),
        )
        self.assertEqual(
            plan_document["sampling_plan_sha256"],
            canonical_json_sha256(expected_plan),
        )
        self.assertEqual(plan_document["schema_version"], "1.0")
        self.assertEqual(plan_document["samples"][0]["sample_id"], "baseline")
        self.assertEqual(plan_document["samples"][0]["displacements_m"], [0.0] * 7)
        self.assertIsNone(plan_document["evidence_class"])
        self.assertIsNone(plan_document["provenance"])
        self.assertIsNone(plan_document["samples"][0]["sensor_field_vector_t"])
        self.assertEqual(
            set(plan_document),
            {
                "schema_version", "dataset_id", "field_map_document_sha256",
                "sampling_plan_version", "sampling_plan_sha256", "evidence_class",
                "provenance", "samples",
            },
        )

    def test_exact_first_order_fixture_reports_zero_sampled_residuals(self):
        report = build_linearity_audit(self.field_map, self.validation)
        self.assertEqual(report["status"], "completed_no_acceptance_thresholds")
        self.assertEqual(report["sampling_plan"]["sample_point_count"], 99)
        self.assertEqual(report["linearization_residuals"]["sensor_sample_comparison_count"], 891)
        self.assertEqual(report["pairwise_additivity_residuals"]["sample_point_count"], 84)
        self.assertEqual(report["pairwise_additivity_residuals"]["sensor_sample_comparison_count"], 756)
        self.assertLess(report["linearization_residuals"]["max_residual_vector_norm_t"], 1e-15)
        self.assertLess(report["pairwise_additivity_residuals"]["max_residual_vector_norm_t"], 1e-15)
        self.assertFalse(report["acceptance"]["thresholds_configured"])
        self.assertEqual(
            report["validation_document_sha256"],
            canonical_json_sha256(self.validation),
        )
        self.assertEqual(
            report["validation_provenance"],
            self.validation["provenance"],
        )
        self.assertEqual(report["source_response_model_validation_status"], "not_assessed")
        self.assertEqual(report["continuous_domain_certificate"]["status"], "not_established")
        self.assertFalse(report["continuous_domain_certificate"]["contract_promotion_allowed"])

    def test_pairwise_nonlinearity_is_reported_instead_of_hidden(self):
        interaction = 10.0
        validation = valid_validation_fixture(self.field_map, interaction_t_per_m2=interaction)
        report = build_linearity_audit(self.field_map, validation)
        expected_residual = interaction * 0.001 * 0.001
        self.assertAlmostEqual(
            report["linearization_residuals"]["max_residual_vector_norm_t"],
            expected_residual,
            places=15,
        )
        self.assertAlmostEqual(
            report["pairwise_additivity_residuals"]["max_residual_vector_norm_t"],
            expected_residual,
            places=15,
        )
        worst_sensor = next(
            row for row in report["linearization_residuals"]["per_sensor"]
            if row["channel_id"] == SENSOR_CHANNEL_IDS[0]
        )
        self.assertAlmostEqual(worst_sensor["max_residual_t"], expected_residual, places=15)

    def test_audit_never_promotes_source_contract_validation_status(self):
        before = copy.deepcopy(self.field_map)
        build_linearity_audit(self.field_map, self.validation)
        self.assertEqual(self.field_map, before)
        self.assertEqual(self.field_map["response_model"]["validation_status"], "not_assessed")
        self.assertIsNone(self.field_map["response_model"]["validation_error_fraction"])

    def test_rejects_wrong_dataset_or_field_map_digest(self):
        validation = copy.deepcopy(self.validation)
        validation["dataset_id"] = "some-other-dataset"
        with self.assertRaisesRegex(ValueError, "dataset_id"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["field_map_document_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "field_map_document_sha256"):
            validate_validation_samples(self.field_map, validation)

    def test_rejects_wrong_plan_digest_or_plan_version(self):
        validation = copy.deepcopy(self.validation)
        validation["sampling_plan_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "sampling_plan_sha256"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["sampling_plan_version"] = "ad-hoc-random-points"
        with self.assertRaisesRegex(ValueError, "sampling_plan_version"):
            validate_validation_samples(self.field_map, validation)

    def test_rejects_missing_duplicate_or_reordered_sample_records(self):
        validation = copy.deepcopy(self.validation)
        validation["samples"].pop()
        with self.assertRaisesRegex(ValueError, "exactly 99"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["samples"][1] = copy.deepcopy(validation["samples"][0])
        with self.assertRaisesRegex(ValueError, "duplicate sample_id"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["samples"][1], validation["samples"][2] = (
            validation["samples"][2], validation["samples"][1]
        )
        with self.assertRaisesRegex(ValueError, "sample_id must be"):
            validate_validation_samples(self.field_map, validation)

    def test_rejects_displacement_not_matching_declared_endpoint(self):
        validation = copy.deepcopy(self.validation)
        validation["samples"][1]["displacements_m"][0] = 0.00025
        with self.assertRaisesRegex(ValueError, "does not match its planned endpoint"):
            validate_validation_samples(self.field_map, validation)

    def test_rejects_malformed_or_nonfinite_sensor_field_vectors(self):
        validation = copy.deepcopy(self.validation)
        validation["samples"][0]["sensor_field_vector_t"][0] = [0.0, 0.0]
        with self.assertRaisesRegex(ValueError, "three-vector"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["samples"][0]["sensor_field_vector_t"][0][2] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite numbers"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["samples"][0]["sensor_field_vector_t"][0][2] = True
        with self.assertRaisesRegex(ValueError, "finite numbers"):
            validate_validation_samples(self.field_map, validation)

    def test_requires_traceable_independent_sample_provenance(self):
        validation = copy.deepcopy(self.validation)
        validation["provenance"]["source_sha256"] = "not-a-digest"
        with self.assertRaisesRegex(ValueError, "source_sha256"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["evidence_class"] = "synthetic"
        with self.assertRaisesRegex(ValueError, "evidence_class"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["provenance"]["source_type"] = "measured"
        with self.assertRaisesRegex(ValueError, "must match"):
            validate_validation_samples(self.field_map, validation)
        validation = copy.deepcopy(self.validation)
        validation["provenance"]["untracked_note"] = "must not be silently accepted"
        with self.assertRaisesRegex(ValueError, "unexpected fields"):
            validate_validation_samples(self.field_map, validation)

    def test_zero_dynamic_signal_with_nonzero_residual_is_marked_undefined(self):
        field_map = valid_test_fixture()
        # Keep the first-order derivatives nonzero while the supplied full-field
        # observations show no dynamic signal, producing an undefined normalization.
        validation = valid_validation_fixture(field_map)
        # The measured/FEA samples remain at the baseline for every planned state,
        # while the model predicts nonzero displacement response: no dynamic signal
        # scale exists against which the residual can be normalized.
        for sample in validation["samples"]:
            sample["sensor_field_vector_t"] = copy.deepcopy(field_map["static_field_vector_t"])
        report = build_linearity_audit(field_map, validation)
        row = report["linearization_residuals"]["per_sensor"][0]
        self.assertEqual(row["normalized_residual_status"], "undefined_zero_signal_with_nonzero_residual")
        self.assertIsNone(row["max_residual_fraction_of_peak_dynamic"])


if __name__ == "__main__":
    unittest.main()
