from __future__ import annotations

import re
import unittest
from pathlib import Path

from ads9308v8i_design_contract import (
    ADC_CHANNELS, ADC_PLACEMENT_MM, CONNECTOR_PINOUT, CONVST_HZ,
    HEADER_PLACEMENT_MM, OUTPUT_RATE_HZ, SENSOR_CENTRES_MM, SENSOR_PITCH_MM,
    SENSOR_BOARD_MM, averaging_group_delay_s, block_ready_delay_s,
    current_channel_count, current_sense_noise_vrms, frame_bits,
    hall_field_peak_mt, ldo_1v8_dissipation_mw, output_rate_hz,
    payload_bps, sensor_rail_current_ma, spi_occupancy, spi_wire_time_s,
    conservative_frame_bits, conservative_frame_bps, dual_ads131m08_occupancy,
    ADS131M08_NOISE_VRMS, ADS9324_MATCHED_MODEL_NOISE_VRMS,
    ADS9308_CURRENT_NOISE_VRMS_AT_200MV, ADS9308_VOLTAGE_NOISE_VRMS_AT_2V5,
    ADS9324_OUTPUT_RATE_HZ, sample_data_available_delay_s,
    sample_data_available_latency_from_group_center_s,
    voltage_channel_count, voltage_sense_noise_vrms,
)

ROOT = Path(__file__).parent
STUDY = ROOT / "ads9308v8i-sensor-acquisition-study.kicad_pcb"
BASE = ROOT / "rev-a-sensor-strip.kicad_pcb"


def footprint_blocks(source: str) -> dict[str, str]:
    blocks: dict[str, str] = {}
    for match in re.finditer(r'\(footprint "[^"]+"', source):
        start = match.start()
        depth = 0
        quoted = False
        for index in range(start, len(source)):
            char = source[index]
            if char == '"' and (index == 0 or source[index - 1] != "\\"):
                quoted = not quoted
                continue
            if quoted:
                continue
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    block = source[start:index + 1]
                    ref = re.search(r'\(property "Reference" "([^"]+)"', block)
                    if ref:
                        blocks[ref.group(1)] = block
                    break
    return blocks


def placement(block: str) -> tuple[float, float, str]:
    match = re.search(r'\(layer "([^"]+)"\)[\s\S]*?\(at ([0-9.]+) ([0-9.]+) ([0-9.]+)\)', block)
    if not match:
        raise AssertionError("footprint has no layer/placement")
    return float(match.group(2)), float(match.group(3)), match.group(1)


class Ads9308PlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.study_source = STUDY.read_text(encoding="utf-8")
        cls.base_source = BASE.read_text(encoding="utf-8")
        cls.study = footprint_blocks(cls.study_source)
        cls.base = footprint_blocks(cls.base_source)

    def test_sensor_geometry_and_top_side_placements_are_unchanged(self):
        self.assertIn('(gr_rect (start 0 0) (end 95.55 20)', self.study_source)
        self.assertIn("10.2mm PITCH FIXED", self.study_source)
        for index, x in enumerate(SENSOR_CENTRES_MM, start=1):
            block = self.study[f"U_H{index}"]
            self.assertIn('(layer "F.Cu")', block)
            self.assertRegex(block, rf'\(at {x:.3f} 5\.5 0\)')
        def without_3d_model(block):
            without_model = re.sub(
                r'\s*\(model "[^"]+" \(offset \(xyz [^)]+\)\) \(scale \(xyz [^)]+\)\) \(rotate \(xyz [^)]+\)\)\)\s*',
                "",
                block,
            )
            return re.sub(r'\s+', '', without_model)

        for ref in [f"C{100+i}" for i in range(9)]:
            self.assertEqual(without_3d_model(self.base[ref]), without_3d_model(self.study[ref]))
        for ref in [f"U_H{i}" for i in range(1, 10)]:
            self.assertEqual(without_3d_model(self.base[ref]), without_3d_model(self.study[ref]))
        self.assertIn('(at 3.025 10 0)', self.study["MH1"])
        self.assertIn('(at 92.525 10 0)', self.study["MH2"])

    def test_old_analog_average_and_sensor_header_are_removed_only_in_study_copy(self):
        self.assertNotIn("J1", self.study)
        self.assertNotIn("R100", self.study)
        self.assertNotIn("R101", self.study)
        self.assertIn("J1", self.base)
        self.assertIn("R100", self.base)
        self.assertIn("R101", self.base)
        self.assertIn("HALL_AMB_L", self.study["U_H1"])
        self.assertIn("HALL_AMB_R", self.study["U_H9"])

    def test_adc_and_support_parts_are_on_backside_clear_of_hall_die_row(self):
        self.assertIn("ADS9308V8I", self.study["U10"])
        self.assertIn('(layer "B.Cu")', self.study["U10"])
        self.assertIn('(at 52.875 14.5 0)', self.study["U10"])
        pads = re.findall(r'\(pad "([^"]+)"', self.study["U10"])
        self.assertEqual(65, len([p for p in pads if p.isdigit()]))
        for ref in ["U11", "FB1", *[f"C{i}" for i in range(110, 121)]]:
            x, y, layer = placement(self.study[ref])
            self.assertEqual("B.Cu", layer, ref)
            self.assertGreaterEqual(y, 10.0, ref)
        for ref in ["U10", "U11", "FB1", *[f"C{i}" for i in range(110, 121)]]:
            _, y, _ = placement(self.study[ref])
            self.assertGreater(y, 8.0, ref)

    def test_compact_connector_replaces_2x10_sensor_header(self):
        x, y, layer = placement(self.study["J2"])
        self.assertEqual((8.0, 15.5, "F.Cu"), (x, y, layer))
        self.assertIn("2x8 1.27mm", self.study["J2"])
        self.assertEqual(16, len(re.findall(r'\(pad "[0-9]+" thru_hole', self.study["J2"])))
        self.assertEqual(16, len(CONNECTOR_PINOUT))
        self.assertEqual("ADC_SDOUT", CONNECTOR_PINOUT[4])
        self.assertEqual("WITNESS_P", CONNECTOR_PINOUT[13])
        self.assertEqual("WITNESS_N", CONNECTOR_PINOUT[14])
        self.assertRegex(self.study["J2"], r'\(pad "4" thru_hole[\s\S]*?\(net 16 "/ADC_SDOUT"\)')
        self.assertRegex(self.study["J2"], r'\(pad "13" thru_hole[\s\S]*?\(net 23 "/WITNESS_P"\)')
        self.assertRegex(self.study["U10"], r'\(pad "38" smd[\s\S]*?\(net 16 "/ADC_SDOUT"\)')
        self.assertRegex(self.study["U10"], r'\(pad "13" smd[\s\S]*?\(net 23 "/WITNESS_P"\)')


    def test_study_is_placement_only_and_not_a_fabrication_release(self):
        self.assertNotIn("(segment ", self.study_source)
        self.assertNotIn("(via ", self.study_source)
        self.assertIn("PLACEMENT ONLY", self.study_source)
        self.assertIn("NOT FOR FAB", self.study_source)
        footprint = (ROOT / "MIDI_Pickup.pretty" / "ADS9308V8I_RSK64.kicad_mod").read_text(encoding="utf-8")
        self.assertEqual(65, len(re.findall(r'\(pad "[0-9]+" smd', footprint)))
        self.assertIn('(size 5.31 5.31)', footprint)
        self.assertIn('(size 0.7 0.2)', footprint)


    def test_single_adc_channel_partition_and_headroom(self):
        self.assertEqual(7, current_channel_count())
        self.assertEqual(3, voltage_channel_count())
        self.assertEqual(6, 16 - len(ADC_CHANNELS))
        self.assertAlmostEqual(6.6666667, hall_field_peak_mt(200), places=5)
        self.assertAlmostEqual(4.25e-6, current_sense_noise_vrms(200), delta=0.1e-6)
        self.assertAlmostEqual(44.5e-6, voltage_sense_noise_vrms(2.5), delta=1e-6)
        self.assertAlmostEqual(4.27e-6, ADS9308_CURRENT_NOISE_VRMS_AT_200MV, delta=0.05e-6)
        self.assertAlmostEqual(44.5e-6, ADS9308_VOLTAGE_NOISE_VRMS_AT_2V5, delta=0.1e-6)
        self.assertAlmostEqual(21.31e-6, ADS131M08_NOISE_VRMS, delta=0.01e-6)
        self.assertAlmostEqual(51.7e-6, ADS9324_MATCHED_MODEL_NOISE_VRMS, delta=0.1e-6)
        self.assertEqual(31_250, ADS9324_OUTPUT_RATE_HZ)

    def test_conversion_rate_latency_and_spi_margin(self):
        self.assertEqual(512_000, CONVST_HZ)
        self.assertEqual(32_000, output_rate_hz())
        self.assertEqual(32_000, OUTPUT_RATE_HZ)
        self.assertEqual(384, frame_bits())
        self.assertEqual(12_288_000, payload_bps())
        self.assertEqual(512, conservative_frame_bits())
        self.assertEqual(16_384_000, conservative_frame_bps())
        self.assertAlmostEqual(14.6484375e-6, averaging_group_delay_s(), places=12)
        self.assertAlmostEqual(30.546875e-6, block_ready_delay_s(), places=12)
        self.assertAlmostEqual(0.768, spi_occupancy(16_000_000, include_status_budget=False), places=6)
        self.assertAlmostEqual(0.49152, spi_occupancy(25_000_000, include_status_budget=False), places=6)
        self.assertAlmostEqual(1.024, spi_occupancy(16_000_000), places=6)
        self.assertAlmostEqual(0.65536, spi_occupancy(25_000_000), places=6)
        self.assertAlmostEqual(0.4096, spi_occupancy(40_000_000), places=6)
        self.assertAlmostEqual(20.48e-6, spi_wire_time_s(25_000_000), places=12)
        self.assertAlmostEqual(12.8e-6, spi_wire_time_s(40_000_000), places=12)
        self.assertAlmostEqual(0.96, dual_ads131m08_occupancy(16_000_000), places=6)
        self.assertAlmostEqual(0.6144, dual_ads131m08_occupancy(25_000_000), places=6)
        self.assertAlmostEqual(43.346875e-6, sample_data_available_delay_s(), places=12)
        self.assertAlmostEqual(28.6984375e-6, sample_data_available_latency_from_group_center_s(), places=12)
        self.assertAlmostEqual(51.026875e-6, sample_data_available_delay_s(25_000_000), places=12)
        self.assertAlmostEqual(36.3784375e-6, sample_data_available_latency_from_group_center_s(25_000_000), places=12)
        self.assertAlmostEqual(0.2048, spi_occupancy(80_000_000), places=6)


    def test_nine_sensor_filter_networks_are_placed_and_net_mapped(self):
        for i in range(9):
            coupling = self.study[f"C{130+i}"]
            bias = self.study[f"R{130+i}"]
            series_p = self.study[f"R{140+i}"]
            series_n = self.study[f"R{150+i}"]
            differential = self.study[f"C{140+i}"]
            for block in [coupling, bias, series_p, series_n, differential]:
                self.assertIn('(layer "F.Cu")', block)
            self.assertIn("1uF 0603", coupling)
            self.assertIn("1M 1%", bias)
            self.assertIn("1k 1%", series_p)
            self.assertIn("1k 1%", series_n)
            self.assertIn("10nF C0G", differential)
        refs = [
            *[f"C{130+i}" for i in range(9)], *[f"R{130+i}" for i in range(9)],
            *[f"R{140+i}" for i in range(9)], *[f"R{150+i}" for i in range(9)],
            *[f"C{140+i}" for i in range(9)]
        ]
        self.assertEqual(45, sum(ref in self.study for ref in refs))
        sensor_nets = [
            (10, "HALL_AMB_L"), (3, "HALL_HE"), (4, "HALL_B"),
            (5, "HALL_G"), (6, "HALL_D"), (7, "HALL_A"),
            (8, "HALL_LE"), (9, "HALL_LB"), (11, "HALL_AMB_R")
        ]
        for i, (sensor_id, sensor_name) in enumerate(sensor_nets):
            self.assertRegex(self.study[f"C{130+i}"], rf'\(pad "1" smd[\s\S]*?\(net {sensor_id} "/{sensor_name}"\)')
            self.assertRegex(self.study[f"C{130+i}"], rf'\(pad "2" smd[\s\S]*?\(net {28+i*3} "/{sensor_name}_AC"\)')
            self.assertRegex(self.study[f"R{130+i}"], rf'\(pad "2" smd[\s\S]*?\(net 2 "/AGND"\)')

        for pin, net in [(58, "HALL_HE_ADC_P"), (57, "HALL_HE_ADC_N"),
                         (9, "HALL_AMB_L_ADC_P"), (10, "HALL_AMB_L_ADC_N"),
                         (11, "HALL_AMB_R_ADC_P"), (12, "HALL_AMB_R_ADC_N")]:
            self.assertRegex(self.study["U10"], rf'\(pad "{pin}" smd[\s\S]*?\(net [0-9]+ "/{net}"\)')

    def test_supply_budget_and_fixed_sensor_geometry(self):
        self.assertEqual(42.0, sensor_rail_current_ma())
        self.assertAlmostEqual(102.4, ldo_1v8_dissipation_mw(), places=3)
        self.assertEqual((95.55, 20.0), SENSOR_BOARD_MM)
        self.assertEqual(10.2, SENSOR_PITCH_MM)
        self.assertEqual(9, len(SENSOR_CENTRES_MM))
        self.assertEqual((52.875, 14.5), ADC_PLACEMENT_MM)
        self.assertEqual((8.0, 15.5), HEADER_PLACEMENT_MM)


if __name__ == "__main__":
    unittest.main()
