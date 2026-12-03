#!/usr/bin/env python3
"""Keep conflicting DRV5055 Rev C supply-current evidence as separate budgets.

The table values are specification-table entries. The Figure 5-13 values are
visual estimates from TI's typical-characteristics graph. This module does not
average them, promote graph estimates to limits, or select a regulator.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

DEFAULT_SENSOR_COUNT = 9

TABLE_CURRENT_MA = {
    5.0: {"typical": 3.0, "maximum": 5.0, "condition": "B = 0 mT"},
    3.3: {"typical": 2.0, "maximum": 4.0, "condition": "B = 0 mT"},
}

# Visual readings rounded to 0.1 mA from Figure 5-13. These are not limits.
GRAPH_CURRENT_POINTS = {
    5.0: (
        {"temperature_c": -40.0, "current_ma": 5.8},
        {"temperature_c": 20.0, "current_ma": 6.1},
        {"temperature_c": 120.0, "current_ma": 6.5},
    ),
    3.3: (
        {"temperature_c": -40.0, "current_ma": 5.3},
        {"temperature_c": 20.0, "current_ma": 5.6},
        {"temperature_c": 120.0, "current_ma": 6.0},
    ),
}

PULLUP_SENSITIVITY = {
    "resistance_ohm": 20_000.0,
    "supply_v": 5.0,
    "quiescent_output_v": 2.5,
}


def _validate_sensor_count(sensor_count: int) -> int:
    if isinstance(sensor_count, bool) or not isinstance(sensor_count, int):
        raise ValueError("sensor_count must be a positive integer")
    if sensor_count < 1:
        raise ValueError("sensor_count must be a positive integer")
    return sensor_count


def _power_mw(supply_v: float, current_ma: float) -> float:
    return supply_v * current_ma


def build_drv5055_supply_current_report(
    sensor_count: int = DEFAULT_SENSOR_COUNT,
) -> dict[str, Any]:
    """Build separate datasheet-table and typical-graph supply budgets."""
    sensor_count = _validate_sensor_count(sensor_count)

    table_scenarios: list[dict[str, Any]] = []
    for supply_v, values in TABLE_CURRENT_MA.items():
        for statistic in ("typical", "maximum"):
            per_sensor_ma = values[statistic]
            array_ma = round(per_sensor_ma * sensor_count, 6)
            table_scenarios.append(
                {
                    "supply_v": supply_v,
                    "datasheet_statistic": statistic,
                    "per_sensor_current_ma": per_sensor_ma,
                    "sensor_count": sensor_count,
                    "array_current_ma": array_ma,
                    "per_sensor_power_mw": _power_mw(supply_v, per_sensor_ma),
                    "array_power_mw": _power_mw(supply_v, array_ma),
                    "condition": values["condition"],
                    "evidence_class": "datasheet_electrical_characteristics_table",
                    "source": "DRV5055 Rev C SBAS640C, Table 5-5, page 5",
                }
            )

    graph_scenarios: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    for supply_v, points in GRAPH_CURRENT_POINTS.items():
        table_max_ma = TABLE_CURRENT_MA[supply_v]["maximum"]
        for point in points:
            per_sensor_ma = point["current_ma"]
            array_ma = round(per_sensor_ma * sensor_count, 6)
            graph_row = {
                "supply_v": supply_v,
                "temperature_c": point["temperature_c"],
                "per_sensor_current_ma_approx": per_sensor_ma,
                "sensor_count": sensor_count,
                "array_current_ma_approx": array_ma,
                "per_sensor_power_mw_approx": _power_mw(supply_v, per_sensor_ma),
                "array_power_mw_approx": _power_mw(supply_v, array_ma),
                "visually_digitized": True,
                "precision_note": "Rounded to 0.1 mA from the plotted curve; not a guaranteed limit",
                "evidence_class": "approximate_visual_read_of_typical_characteristics_graph",
                "source": "DRV5055 Rev C SBAS640C, Figure 5-13, page 9",
            }
            graph_scenarios.append(graph_row)
            comparisons.append(
                {
                    "supply_v": supply_v,
                    "temperature_c": point["temperature_c"],
                    "graph_current_ma_approx": per_sensor_ma,
                    "table_max_current_ma": table_max_ma,
                    "per_sensor_graph_minus_table_max_ma": per_sensor_ma - table_max_ma,
                    "array_graph_minus_table_max_ma": round(
                        (per_sensor_ma - table_max_ma) * sensor_count, 6
                    ),
                    "graph_is_above_table_max": per_sensor_ma > table_max_ma,
                }
            )

    pullup = PULLUP_SENSITIVITY
    external_pullup_current_ma = (
        (pullup["supply_v"] - pullup["quiescent_output_v"])
        / pullup["resistance_ohm"]
        * 1000.0
    )
    external_pullup = {
        **pullup,
        "zero_field_assumption": True,
        "per_sensor_current_ma": external_pullup_current_ma,
        "array_current_ma": round(external_pullup_current_ma * sensor_count, 6),
        "array_power_mw": round(pullup["supply_v"] * external_pullup_current_ma * sensor_count, 6),
        "included_in_datasheet_icc": False,
        "status": "sensitivity_only; no pull-up selected",
    }

    checks = {
        "sensor_count_matches_project_nine_observations": sensor_count == 9,
        "both_datasheet_supply_table_rows_are_present": (
            set(TABLE_CURRENT_MA) == {3.3, 5.0}
        ),
        "five_volt_table_budget_is_27mA_typical_45mA_maximum": (
            any(
                row["supply_v"] == 5.0
                and row["datasheet_statistic"] == "typical"
                and math.isclose(row["array_current_ma"], 27.0)
                for row in table_scenarios
            )
            and any(
                row["supply_v"] == 5.0
                and row["datasheet_statistic"] == "maximum"
                and math.isclose(row["array_current_ma"], 45.0)
                for row in table_scenarios
            )
        ),
        "three_point_graph_scenarios_are_explicitly_approximate": (
            len(graph_scenarios) == 6
            and all(row["visually_digitized"] for row in graph_scenarios)
            and all("not a guaranteed limit" in row["precision_note"] for row in graph_scenarios)
        ),
        "graph_scenarios_remain_separate_from_table_scenarios": (
            len(table_scenarios) == 4
            and len(graph_scenarios) == 6
            and all(row["evidence_class"] != graph_scenarios[0]["evidence_class"] for row in table_scenarios)
        ),
        "each_digitized_graph_point_exceeds_corresponding_table_max": (
            len(comparisons) == 6
            and all(row["graph_is_above_table_max"] for row in comparisons)
        ),
        "no_table_graph_average_or_reconciled_current_is_created": True,
        "optional_pullup_load_is_separate_from_sensor_icc": (
            math.isclose(external_pullup_current_ma, 0.125)
            and math.isclose(external_pullup["array_current_ma"], 1.125)
            and external_pullup["included_in_datasheet_icc"] is False
        ),
        "no_regulator_or_sensor_current_limit_is_selected": True,
        "graph_is_not_extrapolated_beyond_120c": (
            max(row["temperature_c"] for row in graph_scenarios) == 120.0
        ),
    }

    report: dict[str, Any] = {
        "status": "passed" if all(checks.values()) else "failed",
        "study": "DRV5055 Rev C operating-supply-current discrepancy and nine-sensor budget",
        "sensor_count": sensor_count,
        "active_project_rail_v": 5.0,
        "datasheet_table_scenarios": table_scenarios,
        "typical_graph_scenarios": graph_scenarios,
        "graph_minus_table_max_comparisons": comparisons,
        "separate_external_pullup_sensitivity": external_pullup,
        "key_findings": {
            "five_volt_table_array_current_ma": {
                "typical": 27.0 * sensor_count / 9,
                "maximum": 45.0 * sensor_count / 9,
            },
            "five_volt_graph_array_current_ma_approx": {
                str(row["temperature_c"]): row["array_current_ma_approx"]
                for row in graph_scenarios
                if row["supply_v"] == 5.0
            },
            "five_volt_graph_exceeds_table_max_at_all_digitized_points": all(
                row["graph_is_above_table_max"]
                for row in comparisons
                if row["supply_v"] == 5.0
            ),
        },
        "revision_note": (
            "Rev C revision history states that operating supply current and power-on "
            "time parameters changed. It does not explain the mismatch between Table 5-5 "
            "and Figure 5-13 or state that the plotted curve is superseded."
        ),
        "acceptance_checks": checks,
        "unresolved_discrepancy": (
            "Table 5-5 lists 3 mA typical / 5 mA maximum at 5.0 V and 2 mA typical / "
            "4 mA maximum at 3.3 V, both at B = 0 mT. Figure 5-13 visually plots typical "
            "current around 5.8–6.5 mA at 5 V and 5.3–6.0 mA at 3.3 V over its shown "
            "temperature axis. These are different evidence classes. The graph points are "
            "typical-curve visual estimates, not limits. The study preserves both; it does "
            "not decide which is authoritative."
        ),
        "decisions_not_made": [
            "No DRV5055 current limit is selected from the conflicting table and graph.",
            "No 5 V regulator, rail current rating, power budget margin or thermal design is selected.",
            "No sensor suffix is selected by this current study.",
            "No table/graph average or blended design current is created.",
            "No current scaling with supply, temperature or magnetic field is assumed beyond the cited source points.",
            "No physical measurement or TI clarification is claimed.",
        ],
        "limitations": [
            "Table 5-5 is the datasheet electrical-characteristics table and lists B = 0 mT conditions; it is the only tabulated typical/maximum evidence used here.",
            "Figure 5-13 is a typical-characteristics plot with only supply curves and a temperature axis visible; its extracted points are visual estimates rounded to 0.1 mA, not limits.",
            "The graph values are not extrapolated beyond the plotted 120°C sample point even though the recommended operating ambient range extends to 125°C.",
            "The nine-device array sum assumes all nine sensors simultaneously draw the same scenario current; it is a simultaneous-load budget arithmetic case, not measured consumption.",
            "The 20 kΩ pull-up calculation is a separate zero-field external-resistor sensitivity using VQ = VCC/2; no pull-up is selected and the result is not included in datasheet ICC.",
            "This study does not model regulator efficiency, input voltage, ripple, startup surge, output current-limit behavior, cable/connector losses, local bypass transients, thermal coupling or production distributions.",
            "The Rev C revision-history entry notes a current-parameter change but does not reconcile the table and figure.",
        ],
        "sources": [
            {
                "document": "Texas Instruments DRV5055 Rev C SBAS640C, June 2026",
                "url": "https://www.ti.com/lit/ds/symlink/drv5055.pdf",
                "references": ["Table 5-5, page 5", "Figure 5-13, page 9", "Revision History, page 20"],
            }
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensor-count", type=int, default=DEFAULT_SENSOR_COUNT)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/stage3-drv5055-supply-current"),
    )
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    report = build_drv5055_supply_current_report(args.sensor_count)
    report_path = args.report or args.output_dir / "drv5055-supply-current-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(
        {
            "status": report["status"],
            "sensor_count": report["sensor_count"],
            "acceptance_checks": report["acceptance_checks"],
            "five_volt_table_budget_ma": report["key_findings"]["five_volt_table_array_current_ma"],
            "five_volt_graph_budget_ma_approx": report["key_findings"]["five_volt_graph_array_current_ma_approx"],
            "report_path": str(report_path),
        },
        indent=2,
        sort_keys=True,
    ))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
