from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

from pickup_envelope import (
    build_report,
    generate_scad,
    generate_svg,
    load_spec,
    reference_metrics,
    sensor_centres_mm,
    target_measurement_gaps,
    validate_spec,
)

SPEC_PATH = Path(__file__).with_name("rev-a-pickup-reference.json")


class PickupEnvelopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = load_spec(SPEC_PATH)

    def test_nine_sensors_have_exact_10_2_mm_pitch_and_81_6_mm_span(self) -> None:
        centres = sensor_centres_mm(self.spec)
        self.assertEqual(len(centres), 9)
        self.assertTrue(all(math.isclose(b - a, 10.2, abs_tol=1e-9) for a, b in zip(centres, centres[1:])))
        self.assertTrue(math.isclose(centres[-1] - centres[0], 81.6, abs_tol=1e-9))
        self.assertEqual((centres[0], centres[-1]), (-40.8, 40.8))

    def test_seven_string_positions_are_the_middle_seven_and_span_61_2_mm(self) -> None:
        sensor = self.spec["sensor_array"]
        centres = sensor_centres_mm(self.spec)
        indices = sensor["string_sensor_indices_zero_based"]
        self.assertEqual(indices, [1, 2, 3, 4, 5, 6, 7])
        self.assertTrue(math.isclose(centres[indices[-1]] - centres[indices[0]], 61.2, abs_tol=1e-9))

    def test_sensor_role_order_matches_existing_high_e_to_low_b_mapping(self) -> None:
        self.assertEqual(
            self.spec["sensor_array"]["left_to_right_roles"],
            ["left_outer_reference", "high_e", "b", "g", "d", "a", "low_e", "low_b", "right_outer_reference"],
        )

    def test_active_string_geometry_tracks_dimarzio_reference(self) -> None:
        metrics = reference_metrics(self.spec)
        self.assertTrue(math.isclose(metrics["active_string_pitch_delta_vs_dimarzio_pole_pitch_mm"], -0.01, abs_tol=1e-9))
        self.assertTrue(math.isclose(metrics["active_string_span_delta_vs_dimarzio_pole_span_mm"], -0.06, abs_tol=1e-9))

    def test_outer_reference_package_envelope_extends_beyond_reference_body(self) -> None:
        metrics = reference_metrics(self.spec)
        self.assertTrue(math.isclose(metrics["outer_reference_centre_beyond_dimarzio_body_edge_mm"], 1.405, abs_tol=1e-9))
        self.assertGreater(metrics["outer_sensor_footprint_edge_beyond_dimarzio_body_edge_mm"], 0)

    def test_legacy_mounting_pitch_is_close_but_not_identical_to_references(self) -> None:
        metrics = reference_metrics(self.spec)
        self.assertTrue(math.isclose(metrics["legacy_hole_pitch_delta_vs_dimarzio_mm"], -0.26, abs_tol=1e-9))
        self.assertTrue(math.isclose(metrics["legacy_hole_pitch_delta_vs_fishman_mm"], 0.5, abs_tol=1e-9))

    def test_target_cavity_inputs_are_explicitly_incomplete(self) -> None:
        gaps = target_measurement_gaps(self.spec)
        self.assertIn("target_instrument_measurements.pickup_cavity_depth_z_mm", gaps)
        self.assertIn("design_targets.maximum_sensor_board_depth_y_mm", gaps)
        report = build_report(self.spec)
        self.assertEqual(report["status"], "reference_only_incomplete_target_envelope")
        self.assertFalse(report["fabrication_ready"])

    def test_scad_model_is_reference_only_and_has_no_implied_board_outline(self) -> None:
        scad = generate_scad(self.spec)
        self.assertIn("REFERENCE ONLY", scad)
        self.assertIn("body_x = 78.79", scad)
        self.assertIn("body_y = 36.58", scad)
        self.assertIn("sensor_row_y = -4.5", scad)
        self.assertEqual(scad.count("sensor_cell("), 10)  # module declaration plus nine instances
        self.assertNotIn("Edge.Cuts", scad)

    def test_svg_reference_overlay_has_nine_sensor_markers_and_no_final_board_outline(self) -> None:
        svg = generate_svg(self.spec)
        self.assertEqual(svg.count('<rect x='), 10)  # pickup body plus nine sensor packages
        self.assertIn("REFERENCE ONLY", svg)
        self.assertIn("nine sensors 81.60 mm", svg)
        self.assertIn("Outer reference package envelopes extend beyond", svg)

    def test_validation_rejects_five_sensor_regression(self) -> None:
        broken = json.loads(json.dumps(self.spec))
        broken["sensor_array"]["count"] = 5
        with self.assertRaisesRegex(ValueError, "exactly nine"):
            validate_spec(broken)

    def test_validation_rejects_missing_or_duplicate_sensor_role(self) -> None:
        broken = json.loads(json.dumps(self.spec))
        broken["sensor_array"]["left_to_right_roles"][8] = "low_b"
        with self.assertRaisesRegex(ValueError, "unique"):
            validate_spec(broken)


if __name__ == "__main__":
    unittest.main()
