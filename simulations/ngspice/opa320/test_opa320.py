import unittest

import run_opa320


class OPA320ModelEvidenceTests(unittest.TestCase):
    def test_uses_the_ti_catalog_listed_generic_rev_g_archive(self):
        self.assertEqual(run_opa320.MODEL_URL, "https://www.ti.com/lit/zip/SBOM437")
        self.assertIn("SBOM437G", run_opa320.MODEL_REVISION)
        self.assertIn("OPAx320-Q1", run_opa320.MODEL_REVISION)
        self.assertNotIn("SBOMBW3", run_opa320.MODEL_URL)

    def test_records_both_ti_product_pages_and_separate_q1_archive(self):
        self.assertEqual(run_opa320.MODEL_NON_Q1_PRODUCT_URL, "https://www.ti.com/product/OPA320")
        self.assertEqual(run_opa320.MODEL_Q1_PRODUCT_URL, "https://www.ti.com/product/OPA320-Q1")
        self.assertEqual(run_opa320.Q1_SPECIFIC_MODEL_ARCHIVE, "SBOMBW3.ZIP")

    def test_supply_and_temperature_matrix_has_twelve_corners(self):
        self.assertEqual(run_opa320.SUPPLY_CORNERS_V, (3.267, 3.300, 3.333))
        self.assertEqual(run_opa320.TEMPERATURE_CORNERS_C, (-40.0, 25.0, 85.0, 125.0))
        self.assertEqual(len(run_opa320.SUPPLY_CORNERS_V) * len(run_opa320.TEMPERATURE_CORNERS_C), 12)


if __name__ == "__main__":
    unittest.main()
