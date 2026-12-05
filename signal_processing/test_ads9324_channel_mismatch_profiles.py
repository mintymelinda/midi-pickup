import unittest

from ads9324_channel_mismatch_profiles import channel_mismatch_profiles


class Ads9324ChannelMismatchProfilesTests(unittest.TestCase):
    def test_profiles_are_nine_ordered_and_have_unique_scenario_names(self):
        rows = channel_mismatch_profiles()
        self.assertEqual(len(rows), 9)
        self.assertEqual([row["channel"] for row in rows], list(range(1, 10)))
        self.assertEqual(len({row["scenario"] for row in rows}), 9)

    def test_nominal_and_corner_assignments_are_stable(self):
        rows = channel_mismatch_profiles()
        self.assertEqual(
            rows[0],
            {
                "channel": 1,
                "scenario": "nominal",
                "r1_scale": 1.0,
                "r2_scale": 1.0,
                "c1_scale": 1.0,
                "c2_scale": 1.0,
            },
        )
        self.assertEqual(rows[1]["scenario"], "all_low")
        self.assertEqual(rows[2]["scenario"], "all_high")
        self.assertEqual(rows[-1]["scenario"], "resistors_high_caps_low")

    def test_component_scales_remain_inside_declared_tolerance_envelopes(self):
        for row in channel_mismatch_profiles():
            self.assertGreaterEqual(row["r1_scale"], 0.99)
            self.assertLessEqual(row["r1_scale"], 1.01)
            self.assertGreaterEqual(row["r2_scale"], 0.99)
            self.assertLessEqual(row["r2_scale"], 1.01)
            self.assertGreaterEqual(row["c1_scale"], 0.95)
            self.assertLessEqual(row["c1_scale"], 1.05)
            self.assertGreaterEqual(row["c2_scale"], 0.95)
            self.assertLessEqual(row["c2_scale"], 1.05)


if __name__ == "__main__":
    unittest.main()
