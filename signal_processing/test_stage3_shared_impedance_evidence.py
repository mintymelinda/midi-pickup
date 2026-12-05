from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from stage3_shared_impedance_evidence import (
    PORTS,
    _afe_transfer,
    _complex_matrix,
    _verify_source_file,
    analyze_transfer_impedance,
    validate_and_analyze_evidence,
    validate_impedance_matrix,
)


def passive_symmetric_matrix(frequency_hz: float = 1000.0) -> np.ndarray:
    """Deterministic numerical fixture for math tests only, not PCB evidence."""
    resistance = np.eye(18, dtype=np.float64) * 0.045
    supply_ports = np.arange(0, 18, 2)
    return_ports = np.arange(1, 18, 2)
    resistance[np.ix_(supply_ports, supply_ports)] += 0.0010
    resistance[np.ix_(return_ports, return_ports)] += 0.0020
    resistance[np.ix_(supply_ports, return_ports)] += 0.0002
    resistance[np.ix_(return_ports, supply_ports)] += 0.0002
    inductance = np.eye(18, dtype=np.float64) * 18e-9
    inductance += np.ones((18, 18), dtype=np.float64) * 0.8e-9
    return resistance + 1j * (2.0 * np.pi * frequency_hz * inductance)


class SharedImpedanceMatrixTests(unittest.TestCase):
    def test_port_order_is_the_nine_vcc_return_pairs(self):
        self.assertEqual(
            PORTS,
            tuple(port for channel in range(1, 10) for port in (f"VCC{channel}", f"GND{channel}")),
        )

    def test_reciprocal_positive_real_matrix_passes_numeric_checks(self):
        result = validate_impedance_matrix(passive_symmetric_matrix())
        self.assertTrue(result["reciprocal"])
        self.assertTrue(result["passive_positive_real_check"])
        self.assertGreater(result["minimum_hermitian_eigenvalue_ohm"], 0.0)

    def test_non_reciprocal_matrix_is_detected(self):
        matrix = passive_symmetric_matrix()
        matrix[0, 1] += 0.01
        result = validate_impedance_matrix(matrix)
        self.assertFalse(result["reciprocal"])

    def test_non_passive_matrix_is_detected(self):
        matrix = passive_symmetric_matrix()
        matrix[0, 0] = -1.0 + 0.0j
        result = validate_impedance_matrix(matrix)
        self.assertFalse(result["passive_positive_real_check"])

    def test_wrong_shape_and_nonfinite_matrices_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "18x18"):
            validate_impedance_matrix(np.eye(9, dtype=np.complex128))
        matrix = passive_symmetric_matrix()
        matrix[0, 0] = complex(float("nan"), 0.0)
        with self.assertRaisesRegex(ValueError, "finite 18x18"):
            validate_impedance_matrix(matrix)

    def test_complex_json_matrix_requires_eighteen_by_eighteen_pairs(self):
        matrix = [[[0.0, 0.0] for _ in range(18)] for _ in range(18)]
        parsed = _complex_matrix(matrix, "test_matrix")
        self.assertEqual(parsed.shape, (18, 18))
        matrix[2].pop()
        with self.assertRaisesRegex(ValueError, "exactly 18 columns"):
            _complex_matrix(matrix, "test_matrix")

    def test_sensor_load_excitation_signs_produce_positive_supply_droop(self):
        matrix = passive_symmetric_matrix(0.0)
        result = analyze_transfer_impedance(matrix, 0.0)
        droop = np.asarray(result["sensor_supply_droop_ohm_per_a"], dtype=float)
        self.assertEqual(droop.shape, (9, 9, 2))
        diagonal_real = droop[np.arange(9), np.arange(9), 0]
        self.assertTrue(np.all(diagonal_real > 0.0))
        self.assertGreater(result["maximum_off_diagonal_sensor_supply_droop_ohm_per_a"], 0.0)

    def test_ratiometric_output_cancels_equal_rails_for_half_scale_stress_channel(self):
        matrix = np.zeros((18, 18), dtype=np.complex128)
        matrix[0, 0] = 0.04  # VCC1 impedance
        matrix[1, 1] = 0.04  # GND1 impedance
        result = analyze_transfer_impedance(matrix, 0.0)
        hall = np.asarray(result["hall_output_stress_fixture_ohm_per_a"], dtype=float)
        # QFRAC[0] is 0.5, so equal positive-rail droop and return rise cancel.
        self.assertAlmostEqual(hall[0, 0, 0], 0.0, places=12)

    def test_shared_impedance_analysis_includes_per_channel_afe_mismatch(self):
        result = analyze_transfer_impedance(passive_symmetric_matrix(8000.0), 8000.0)
        combined = result["frequency_dependent_channel_mismatch"]
        self.assertEqual(len(combined["per_victim_channel"]), 9)
        self.assertEqual(combined["frequency_hz"], 8000.0)
        self.assertIn("ain_positive_shared_rail_transfer_ohm_per_a", combined)
        self.assertIs(combined["direct_signal_crosstalk_included"], False)
        self.assertGreater(combined["afe_channel_magnitude_spread_db"], 0.0)
        self.assertGreater(combined["maximum_off_diagonal_ain_transfer_ohm_per_a"], 0.0)

    def test_afe_transfer_is_finite_and_rolls_off_with_frequency(self):
        low = _afe_transfer(100.0)
        high = _afe_transfer(100_000.0)
        self.assertTrue(np.isfinite([low.real, low.imag, high.real, high.imag]).all())
        self.assertGreater(abs(low), abs(high))
        self.assertLess(abs(low.imag), 0.01)

    def test_source_files_are_hash_checked_and_confined_to_evidence_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.dat"
            source.write_bytes(b"traceable source file")
            item = {
                "role": "pcb_geometry",
                "path": "source.dat",
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "format": "test-only bytes",
                "description": "Temporary fixture used only to test the path/hash helper.",
            }
            self.assertEqual(_verify_source_file(root, item, "source_files[0]")["role"], "pcb_geometry")
            with self.assertRaisesRegex(ValueError, "does not match"):
                damaged = dict(item, sha256="0" * 64)
                _verify_source_file(root, damaged, "source_files[0]")
            with self.assertRaisesRegex(ValueError, "remain inside"):
                traversal = dict(item, path="../outside.dat")
                _verify_source_file(root, traversal, "source_files[0]")

    def test_synthetic_fixture_cannot_enter_as_measured_or_extracted_evidence(self):
        document = {
            "schema_version": "1.0",
            "evidence_class": "synthetic_test_fixture",
            "board": {},
            "provenance": {},
            "configuration": {},
            "reference": {},
            "source_files": [],
            "frequency_points": [],
        }
        with self.assertRaisesRegex(ValueError, "synthetic test fixtures are not PCB impedance evidence"):
            validate_and_analyze_evidence(document, Path("."))

    def test_schema_is_strict_and_fixes_the_reference_port_order(self):
        schema_path = (
            Path(__file__).resolve().parents[1]
            / "hardware/measurements/shared-rail-impedance-evidence.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["evidence_class"]["enum"], ["measured", "extracted"])
        self.assertEqual(schema["properties"]["reference"]["properties"]["reference_node"]["const"], "ADC_AGND")
        self.assertEqual(schema["properties"]["reference"]["properties"]["port_order"]["const"], list(PORTS))
        matrix_schema = schema["properties"]["frequency_points"]["items"]["properties"]["z_matrix_ohm"]
        self.assertEqual(matrix_schema["minItems"], 18)
        self.assertEqual(matrix_schema["maxItems"], 18)
        self.assertIs(schema["additionalProperties"], False)


if __name__ == "__main__":
    unittest.main()
