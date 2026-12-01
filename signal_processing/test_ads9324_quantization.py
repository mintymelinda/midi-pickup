import math
import unittest

import numpy as np

from ads9324_quantization import (
    ADS9324_BLOCK_OSR,
    ADS9324_RANGE_V,
    block_average_codes,
    block_average_noise_budget,
    decode_twos_complement,
    quantize_twos_complement,
)


class ADS9324QuantizationTests(unittest.TestCase):
    def test_sar_quantizer_uses_signed_saturating_codes(self):
        values = np.array([-ADS9324_RANGE_V, 0.0, ADS9324_RANGE_V])
        codes = quantize_twos_complement(values, ADS9324_RANGE_V, 16)
        self.assertEqual(codes.tolist(), [-32768, 0, 32767])

    def test_24_bit_osr32_output_preserves_five_fractional_sar_bits(self):
        codes = np.zeros(ADS9324_BLOCK_OSR, dtype=np.int32)
        codes[0] = 1
        averaged = block_average_codes(codes, output_bits=24)
        self.assertEqual(averaged.tolist(), [8])
        volts = decode_twos_complement(averaged, ADS9324_RANGE_V, 24)
        expected = ADS9324_RANGE_V / (1 << 15) / ADS9324_BLOCK_OSR
        self.assertAlmostEqual(float(volts[0]), expected, places=12)

    def test_16_bit_output_discards_fractional_average_bits(self):
        codes = np.zeros(ADS9324_BLOCK_OSR, dtype=np.int32)
        codes[0] = 1
        averaged = block_average_codes(codes, output_bits=16)
        self.assertEqual(averaged.tolist(), [0])

    def test_16_bit_average_rounding_is_nearest_even(self):
        half = np.array([1] * 16 + [0] * 16, dtype=np.int32)
        one_and_half = np.array([2] * 16 + [1] * 16, dtype=np.int32)
        self.assertEqual(int(block_average_codes(half, output_bits=16)[0]), 0)
        self.assertEqual(int(block_average_codes(one_and_half, output_bits=16)[0]), 2)

    def test_block_average_rejects_partial_blocks(self):
        with self.assertRaises(ValueError):
            block_average_codes(np.zeros(31, dtype=np.int32))

    def test_noise_budget_matches_datasheet_snr_target(self):
        budget = block_average_noise_budget()
        self.assertAlmostEqual(
            budget["modeled_total_after_average_vrms"],
            budget["target_output_noise_vrms"],
            places=12,
        )
        self.assertAlmostEqual(
            budget["modeled_no_average_noise_vrms"],
            budget["target_no_average_noise_vrms"],
            places=12,
        )
        self.assertGreater(
            budget["independent_analog_noise_per_conversion_vrms"],
            budget["quantization_noise_after_average_vrms"],
        )
        self.assertGreater(budget["correlated_noise_per_block_vrms"], 0.0)
        self.assertAlmostEqual(
            budget["modeled_16bit_output_noise_vrms"],
            math.sqrt(
                budget["target_output_noise_vrms"] ** 2
                + budget["quantization_noise_16bit_output_vrms"] ** 2
            ),
            places=12,
        )


if __name__ == "__main__":
    unittest.main()
