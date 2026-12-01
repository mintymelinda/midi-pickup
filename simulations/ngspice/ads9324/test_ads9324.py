import math
import unittest

from run_ads9324 import (
    ADS131M08_NOISE_VRMS,
    BLOCK_AVERAGE_OSR,
    INPUT_RATE_HZ,
    boxcar_magnitude,
    calculate,
)


class ADS9324ModelTests(unittest.TestCase):
    def test_osr32_maps_1msps_to_31250_sps(self):
        self.assertEqual(INPUT_RATE_HZ / BLOCK_AVERAGE_OSR, 31_250)

    def test_boxcar_has_unity_dc_gain_and_first_null_at_output_rate(self):
        self.assertEqual(boxcar_magnitude(0.0, INPUT_RATE_HZ, BLOCK_AVERAGE_OSR), 1.0)
        self.assertLess(boxcar_magnitude(31_250.0, INPUT_RATE_HZ, BLOCK_AVERAGE_OSR), 1e-12)

    def test_group_delay_is_15_5_microseconds(self):
        self.assertAlmostEqual((BLOCK_AVERAGE_OSR - 1) / (2 * INPUT_RATE_HZ) * 1e6, 15.5)

    def test_ideal_noise_bound_is_close_but_not_a_datasheet_guarantee(self):
        report = calculate()
        noise = report["noise"]
        self.assertGreater(noise["ads9324_osr32_ideal_white_noise_average_vrms"], ADS131M08_NOISE_VRMS)
        self.assertLess(noise["ideal_osr32_noise_ratio_ads9324_to_ads131"], 1.25)
        self.assertAlmostEqual(noise["ads9324_osr32_ideal_white_noise_average_vrms"], 24.82e-6, delta=0.1e-6)
        ranges = noise["range_sensitivity"]
        self.assertGreater(ranges[0]["osr32_ideal_white_noise_average_vrms"], ADS131M08_NOISE_VRMS)
        self.assertTrue(any("independent white noise" in item for item in report["limitations"]))


if __name__ == "__main__":
    unittest.main()
