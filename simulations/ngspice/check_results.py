#!/usr/bin/env python3
"""Validate first-pass ngspice outputs and emit a JSON/SVG evidence bundle."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def read_table(path: Path) -> tuple[list[str], list[list[float]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    header: list[str] = []
    rows: list[list[float]] = []
    for line in lines:
        fields = line.split()
        if not fields:
            continue
        try:
            values = [float(field) for field in fields]
        except ValueError:
            if not header:
                header = fields
            continue
        rows.append(values)
    if not rows:
        raise ValueError(f"No numeric data rows found in {path}")
    return header, rows


def interpolate_log_frequency(
    f1: float, y1: float, f2: float, y2: float, target: float
) -> float:
    if f1 <= 0 or f2 <= 0 or y1 == y2:
        raise ValueError("Invalid points for logarithmic frequency interpolation")
    fraction = (target - y1) / (y2 - y1)
    return 10 ** (math.log10(f1) + fraction * (math.log10(f2) - math.log10(f1)))


def find_cutoffs(rows: list[list[float]], reference_hz: float = 100.0):
    points = [(row[0], row[-1]) for row in rows]
    mid_index = min(range(len(points)), key=lambda i: abs(points[i][0] - reference_hz))
    midband_db = points[mid_index][1]
    threshold_db = midband_db - 3.0

    low_crossing = None
    for index in range(1, mid_index + 1):
        f1, y1 = points[index - 1]
        f2, y2 = points[index]
        if y1 < threshold_db <= y2:
            low_crossing = interpolate_log_frequency(f1, y1, f2, y2, threshold_db)
            break

    high_crossing = None
    for index in range(mid_index + 1, len(points)):
        f1, y1 = points[index - 1]
        f2, y2 = points[index]
        if y1 >= threshold_db > y2:
            high_crossing = interpolate_log_frequency(f1, y1, f2, y2, threshold_db)
            break

    if low_crossing is None or high_crossing is None:
        raise ValueError("Could not locate both -3 dB cutoff crossings")
    return midband_db, low_crossing, high_crossing


def find_settling_time(rows: list[list[float]], target: float, tolerance: float):
    within = [abs(row[-1] - target) <= tolerance for row in rows]
    suffix_ok = True
    first = None
    for index in range(len(rows) - 1, -1, -1):
        suffix_ok = suffix_ok and within[index]
        if suffix_ok:
            first = index
    if first is None:
        raise ValueError("VCM output did not settle within the requested tolerance")
    return rows[first][0]


def write_svg(path: Path, points, x_mode: str, y_min: float, y_max: float, title: str, x_label: str, y_label: str):
    width, height = 960, 420
    left, right, top, bottom = 88, 28, 42, 66
    x_values = [point[0] for point in points]
    x_min, x_max = min(x_values), max(x_values)

    def map_x(value):
        if x_mode == "log":
            value = math.log10(value)
            low, high = math.log10(x_min), math.log10(x_max)
        else:
            low, high = x_min, x_max
        return left + (value - low) / (high - low) * (width - left - right)

    def map_y(value):
        return top + (y_max - value) / (y_max - y_min) * (height - top - bottom)

    polyline = " ".join(f"{map_x(x):.2f},{map_y(y):.2f}" for x, y in points)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="white"/>
<text x="{width/2}" y="25" text-anchor="middle" font-family="sans-serif" font-size="17">{title}</text>
<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="black"/>
<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="black"/>
<polyline points="{polyline}" fill="none" stroke="#245b9e" stroke-width="2"/>
<text x="{width/2}" y="{height-18}" text-anchor="middle" font-family="sans-serif" font-size="13">{x_label}</text>
<text x="20" y="{height/2}" transform="rotate(-90 20 {height/2})" text-anchor="middle" font-family="sans-serif" font-size="13">{y_label}</text>
<text x="{left-8}" y="{top+4}" text-anchor="end" font-family="sans-serif" font-size="11">{y_max:.2f}</text>
<text x="{left-8}" y="{height-bottom+4}" text-anchor="end" font-family="sans-serif" font-size="11">{y_min:.2f}</text>
</svg>
"""
    path.write_text(svg, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-ac", type=Path, required=True)
    parser.add_argument("--vcm-transient", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--plot-dir", type=Path, required=True)
    args = parser.parse_args()

    _, ac_rows = read_table(args.input_ac)
    _, vcm_rows = read_table(args.vcm_transient)
    midband_db, highpass_hz, lowpass_hz = find_cutoffs(ac_rows)
    final_divider = vcm_rows[-1][1]
    final_output = vcm_rows[-1][2]
    settle_s = find_settling_time(vcm_rows, 1.65, 0.0165)

    checks = {
        "input_highpass_corner_hz": 0.50 <= highpass_hz <= 0.85,
        "input_lowpass_corner_hz": 6_000 <= lowpass_hz <= 10_000,
        "vcm_divider_final_v": abs(final_divider - 1.65) <= 0.0165,
        "vcm_buffer_output_final_v": abs(final_output - 1.65) <= 0.0165,
        "vcm_output_settles_before_0_30s": settle_s <= 0.30,
    }
    ads_report_path = args.report.parent / "ads131m08" / "summary.json"
    if not ads_report_path.is_file():
        raise FileNotFoundError(f"ADS131M08 simulation summary is missing: {ads_report_path}")
    ads_report = json.loads(ads_report_path.read_text(encoding="utf-8"))
    filter_report_path = Path("artifacts/ads131m08-digital-filter/summary.json")
    if not filter_report_path.is_file():
        raise FileNotFoundError(f"ADS131M08 digital-filter summary is missing: {filter_report_path}")
    filter_report = json.loads(filter_report_path.read_text(encoding="utf-8"))
    report = {
        "status": "passed" if all(checks.values()) and ads_report.get("status") == "passed" and filter_report.get("status") == "passed" else "failed",
        "evidence_class": "simulation",
        "model_scope": [
            "Ideal Hall voltage source with 1 V AC small-signal stimulus",
            "Legacy first-pass AC deck uses 330 kOhm, the high-resolution-mode ADS131M08 differential input impedance at 8.192 MHz CLKIN",
            "ADS131M08 clock-dependent average input loading is separately modeled for high-resolution, low-power, and very-low-power modes in ads131m08/summary.json",
            "ADS131M08 input-loading model is a time-averaged switched-capacitor equivalent; edge-resolved charge kickback and internal PGA/modulator are not modeled",
            "ADS131M08 digital-filter summary separately calculates the datasheet sinc3 FIR response, group delay, and startup settling; it does not model modulator noise or SPI/firmware latency",
            "Ideal unity-gain VCM buffer in the passive startup deck; OPA320 dynamics/noise/stability are reported separately by the vendor-model testbench",
            "No DRV5055 output impedance/noise or PCB parasitics",
        ],
        "input_channel": {
            "midband_gain_db_at_near_100_hz": midband_db,
            "highpass_corner_hz": highpass_hz,
            "lowpass_corner_hz": lowpass_hz,
        },
        "vcm_startup": {
            "divider_final_v": final_divider,
            "buffer_output_final_v": final_output,
            "output_settling_time_to_1_percent_s": settle_s,
        },
        "checks": checks,
        "ads131m08_input_loading": ads_report,
        "ads131m08_digital_filter": filter_report,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.plot_dir.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    write_svg(
        args.plot_dir / "input-channel-response.svg",
        [(row[0], row[-1]) for row in ac_rows],
        "log",
        min(row[-1] for row in ac_rows),
        max(row[-1] for row in ac_rows),
        "AC-coupled Hall input: differential gain",
        "Frequency (Hz, logarithmic)",
        "Gain (dB)",
    )
    write_svg(
        args.plot_dir / "vcm-startup.svg",
        [(row[0], row[2]) for row in vcm_rows],
        "linear",
        0.0,
        1.8,
        "VCM output startup (ideal buffer model)",
        "Time (s)",
        "Voltage (V)",
    )

    print(json.dumps(report, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
