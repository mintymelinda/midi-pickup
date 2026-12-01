import unittest

import numpy as np

from synthetic_model import (
    ADCModel,
    AnalogFrontEndModel,
    HallSensorModel,
    HarmonicMode,
    StringOscillator,
    adjacent_sensor_mixing_matrix,
    simulate_capture,
)


class StringOscillatorTests(unittest.TestCase):
    def test_static_fundamental_and_harmonics_are_rendered(self):
        oscillator = StringOscillator(
            frequency_hz=110.0,
            modes=(HarmonicMode(1, 1.0), HarmonicMode(2, 0.4), HarmonicMode(3, 0.2)),
        )
        samples = oscillator.render(32_000, 32_000)
        spectrum = np.abs(np.fft.rfft(samples))
        frequencies = np.fft.rfftfreq(len(samples), 1 / 32_000)
        peaks = [frequencies[np.argmin(np.abs(frequencies - target))]
                 for target in (110.0, 220.0, 330.0)]
        self.assertEqual(peaks, [110.0, 220.0, 330.0])
        self.assertGreater(spectrum[110], spectrum[220])
        self.assertGreater(spectrum[220], spectrum[330])

    def test_chunked_render_matches_continuous_state(self):
        oscillator = StringOscillator(
            frequency_hz=61.735,
            frequency_rate_hz_s=1.5,
            modes=(HarmonicMode(1, 1.0, decay_rate_s=0.8),
                   HarmonicMode(2, 0.35, 0.2, 1.1)),
            vibrato_depth_hz=0.7,
            vibrato_rate_hz=5.2,
        )
        full = oscillator.render(32_000, 2_000)
        first = oscillator.render(32_000, 800)
        advanced = oscillator.advance(800 / 32_000)
        second = advanced.render(32_000, 1_200)
        np.testing.assert_allclose(np.concatenate((first, second)), full, rtol=1e-11, atol=1e-11)

    def test_frequency_ramp_and_vibrato_are_integrated_into_phase(self):
        oscillator = StringOscillator(
            frequency_hz=100.0,
            frequency_rate_hz_s=10.0,
            vibrato_depth_hz=2.0,
            vibrato_rate_hz=5.0,
        )
        self.assertAlmostEqual(float(oscillator.instantaneous_frequency(0.0)), 100.0)
        self.assertAlmostEqual(float(oscillator.instantaneous_frequency(0.1)), 101.0, places=10)
        self.assertGreater(float(oscillator.phase_at(0.1)), float(oscillator.phase_at(0.0)))

    def test_invalid_state_is_rejected(self):
        with self.assertRaises(ValueError):
            StringOscillator(frequency_hz=0.0)
        with self.assertRaises(ValueError):
            StringOscillator(frequency_hz=100.0,
                             modes=(HarmonicMode(1, 1.0), HarmonicMode(1, 0.2)))


class SensorAndCircuitModelTests(unittest.TestCase):
    def test_hall_sensor_zero_field_and_linear_sensitivity(self):
        sensor = HallSensorModel()
        voltage, in_range = sensor.convert(np.array([0.0, 1.0, -1.0, 45.0]))
        self.assertAlmostEqual(voltage[0], 1.65, places=12)
        self.assertAlmostEqual(voltage[1] - voltage[0], 0.030, places=12)
        self.assertAlmostEqual(voltage[2] - voltage[0], -0.030, places=12)
        np.testing.assert_array_equal(in_range, [True, True, True, False])

    def test_front_end_highpass_rejects_dc_and_lowpass_attenuates_high_frequency(self):
        sample_rate = 32_000
        time = np.arange(sample_rate) / sample_rate
        front_end = AnalogFrontEndModel(highpass_hz=10.0, lowpass_hz=2_000.0)
        dc = np.ones(sample_rate)
        low_frequency = np.sin(2 * np.pi * 1.0 * time)
        high_frequency = np.sin(2 * np.pi * 7_000.0 * time)
        dc_out = front_end.process(dc, sample_rate)
        low_out = front_end.process(low_frequency, sample_rate)
        high_out = front_end.process(high_frequency, sample_rate)
        self.assertLess(np.sqrt(np.mean(dc_out[-1000:] ** 2)), 1e-4)
        self.assertLess(np.sqrt(np.mean(low_out[-8000:] ** 2)), 0.25)
        self.assertLess(np.sqrt(np.mean(high_out[-8000:] ** 2)), 0.35)

    def test_adc_quantization_error_is_bounded_and_clipping_is_reported(self):
        adc = ADCModel(full_scale_v=1.0, resolution_bits=16)
        source = np.array([-1.2, -0.5, 0.0, 0.25, 0.999, 1.2])
        codes, reconstructed, clipped = adc.quantize(source)
        lsb = 1.0 / (1 << 15)
        self.assertTrue(np.all(np.abs(reconstructed[~clipped] - source[~clipped]) <= lsb / 2 + 1e-12))
        np.testing.assert_array_equal(clipped, [True, False, False, False, False, True])
        self.assertEqual(codes[0], -(1 << 15))
        self.assertEqual(codes[-1], (1 << 15) - 1)

    def test_adjacent_sensor_mixing_keeps_seven_primary_channels_independent(self):
        matrix = adjacent_sensor_mixing_matrix(0.075)
        self.assertEqual(matrix.shape, (9, 7))
        np.testing.assert_allclose(matrix[1:8, :].diagonal(), np.ones(7))
        for string_index in range(7):
            primary_row = string_index + 1
            self.assertEqual(matrix[primary_row, string_index], 1.0)
            self.assertEqual(np.count_nonzero(matrix[:, string_index]), 3)
            self.assertAlmostEqual(matrix[primary_row - 1, string_index], 0.075)
            self.assertAlmostEqual(matrix[primary_row + 1, string_index], 0.075)

    def test_full_seven_string_capture_is_deterministic_and_nine_channel(self):
        fundamentals = (61.735, 82.407, 110.0, 146.832, 195.998, 246.942, 329.628)
        oscillators = [
            StringOscillator(
                frequency_hz=frequency,
                phase_rad=index * 0.13,
                modes=(HarmonicMode(1, 0.6), HarmonicMode(2, 0.3), HarmonicMode(3, 0.12)),
            )
            for index, frequency in enumerate(fundamentals)
        ]
        kwargs = dict(
            sample_rate_hz=32_000,
            sample_count=1_024,
            adjacent_coupling=0.075,
            ambient_field_mt=0.02,
            input_noise_rms_v=1e-5,
            random_seed=42,
        )
        first = simulate_capture(oscillators, **kwargs)
        second = simulate_capture(oscillators, **kwargs)
        self.assertEqual(first.adc_codes.shape, (9, 1_024))
        self.assertEqual(first.string_signals.shape, (7, 1_024))
        np.testing.assert_array_equal(first.adc_codes, second.adc_codes)
        self.assertTrue(np.all(first.hall_in_linear_range))
        self.assertFalse(np.any(first.adc_clipped))
        self.assertTrue(np.all(np.isfinite(first.adc_voltage_v)))

    def test_outer_reference_channels_are_separate_sensor_observations(self):
        matrix = adjacent_sensor_mixing_matrix(0.0)
        self.assertTrue(np.all(matrix[0] == 0.0))
        self.assertTrue(np.all(matrix[8] == 0.0))
        self.assertTrue(np.all(matrix[1:8, :].sum(axis=0) == 1.0))


if __name__ == "__main__":
    unittest.main()
