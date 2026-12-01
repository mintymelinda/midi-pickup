import math
import unittest

import numpy as np

from ads9324_quantization import (
    ADS9324_BLOCK_OSR,
    ADS9324_RANGE_V,
    ADS9324_SAR_BITS,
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

    def test_16_bit_output_selects_high_word_and_discards_fractional_bits(self):
        positive_fraction = np.zeros(ADS9324_BLOCK_OSR, dtype=np.int32)
        positive_fraction[0] = 1
        negative_fraction = np.zeros(ADS9324_BLOCK_OSR, dtype=np.int32)
        negative_fraction[0] = -1
        exact_one = np.ones(ADS9324_BLOCK_OSR, dtype=np.int32)
        self.assertEqual(int(block_average_codes(positive_fraction, output_bits=16)[0]), 0)
        self.assertEqual(int(block_average_codes(negative_fraction, output_bits=16)[0]), -1)
        self.assertEqual(int(block_average_codes(exact_one, output_bits=16)[0]), 1)

    def test_block_average_rejects_partial_blocks(self):
        with self.assertRaises(ValueError):
            block_average_codes(np.zeros(31, dtype=np.int32))

    def test_integer_path_reproduces_both_typical_snr_points_under_both_width_assumptions(self):
        count = 128_000
        sample_rate = 1_000_000
        t = np.arange(count, dtype=np.float64) / sample_rate

        def measured_snr(values, times):
            basis = np.column_stack((np.sin(2.0 * np.pi * 1_000.0 * times),
                                     np.cos(2.0 * np.pi * 1_000.0 * times),
                                     np.ones(len(times))))
            coefficients = np.linalg.lstsq(basis, values, rcond=None)[0]
            residual = values - basis @ coefficients
            return 20.0 * np.log10((ADS9324_RANGE_V / np.sqrt(2.0)) / np.std(residual))

        for table_output_bits in (16, 24):
            with self.subTest(table_output_bits=table_output_bits):
                budget = block_average_noise_budget(table_output_bits=table_output_bits)
                rng = np.random.default_rng(20261130)
                white = rng.normal(
                    0.0, budget["independent_analog_noise_per_conversion_vrms"], count
                )
                correlated = rng.normal(
                    0.0, budget["correlated_noise_per_block_vrms"],
                    count // ADS9324_BLOCK_OSR,
                )
                input_v = ADS9324_RANGE_V * np.sin(2.0 * np.pi * 1_000.0 * t)
                input_v += white + np.repeat(correlated, ADS9324_BLOCK_OSR)
                sar_codes = quantize_twos_complement(
                    input_v, ADS9324_RANGE_V, ADS9324_SAR_BITS
                )
                unaveraged_v = decode_twos_complement(
                    sar_codes, ADS9324_RANGE_V, ADS9324_SAR_BITS
                )
                averaged_codes = block_average_codes(
                    sar_codes, osr=ADS9324_BLOCK_OSR, output_bits=table_output_bits
                )
                averaged_v = decode_twos_complement(
                    averaged_codes, ADS9324_RANGE_V, table_output_bits
                )
                raw_snr = measured_snr(unaveraged_v, t)
                averaged_times = (
                    np.arange(len(averaged_v)) * ADS9324_BLOCK_OSR + 15.5
                ) / sample_rate
                averaged_snr = measured_snr(averaged_v, averaged_times)
                self.assertAlmostEqual(raw_snr, 87.5, delta=0.3)
                self.assertAlmostEqual(averaged_snr, 96.7, delta=0.3)

    def test_noise_budget_matches_datasheet_snr_target(self):
        for table_output_bits in (16, 24):
            with self.subTest(table_output_bits=table_output_bits):
                budget = block_average_noise_budget(table_output_bits=table_output_bits)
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
                self.assertAlmostEqual(
                    budget["modeled_output_noise_by_bits_vrms"][str(table_output_bits)],
                    budget["target_output_noise_vrms"],
                    places=12,
                )
                self.assertGreater(
                    budget["independent_analog_noise_per_conversion_vrms"],
                    budget["quantization_noise_after_average_vrms"],
                )
                self.assertGreater(budget["correlated_noise_per_block_vrms"], 0.0)
                self.assertEqual(set(budget["modeled_output_noise_by_bits_vrms"]), {"16", "24"})



if __name__ == "__main__":
    unittest.main()
