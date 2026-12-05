#!/usr/bin/env python3
"""Define and cross-check the nine-channel shared Hall supply/return network.

This is a schematic-level DC model. Shared and branch resistances are explicit
inputs, not inferred PCB parasitics. The report never claims physical impedance.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

CHANNELS = tuple(range(1, 10))
QFRAC = (0.500, 0.486, 0.514, 0.486, 0.514, 0.500, 0.500, 0.500, 0.500)
SENSITIVITY_V_PER_MT = (0.0500, 0.0525, 0.0525, 0.0475, 0.0475, 0.0500, 0.0500, 0.0500, 0.0500)
FIELD_MT = (8.0, -36.0, 36.0, 6.0, -10.0, 0.0, 15.0, 0.10, -0.10)

SOURCE_V = 5.0
HALL_SOURCE_OHM_ASSUMPTION = 100.0
AFE_R1_OHM = 680.0
AFE_R2_OHM = 680.0
ADC_INPUT_RESISTANCE_OHM = 1_000_000.0
ADC_INPUT_CAPACITANCE_F = 10e-12
AINM_RETURN_OHM = 1_470.0
MONITOR_TOP_OHM = 10_000.0
MONITOR_BOTTOM_OHM = 10_000.0
MONITOR_ADC_INPUT_OHM = 1_000_000.0
MONITOR_RETURN_OHM = 4_990.0
SENSOR_OUTPUT_HEADROOM_V = 0.2
SPICE_ZERO_OHM_FLOOR = 1e-12
SPICE_COMPARE_TOLERANCE_V = 2e-7

# These are deliberately separate TI Rev C evidence classes. The 6.1 mA
# point is an approximate visual read of a typical-characteristics curve.
CURRENT_SCENARIOS_MA = (
    {
        "id": "table_typical_5v",
        "label": "TI Table 5-5 typical at 5 V, B = 0 mT",
        "current_ma_per_sensor": 3.0,
        "evidence_class": "datasheet_table_typical",
    },
    {
        "id": "table_maximum_5v",
        "label": "TI Table 5-5 maximum at 5 V, B = 0 mT",
        "current_ma_per_sensor": 5.0,
        "evidence_class": "datasheet_table_maximum",
    },
    {
        "id": "figure_5_13_approx_typical_20c",
        "label": "TI Figure 5-13 approximate 5 V typical read at 20 C",
        "current_ma_per_sensor": 6.1,
        "evidence_class": "approximate_visual_read_of_typical_characteristics_graph",
    },
)


@dataclass(frozen=True)
class SharedRailNetwork:
    source_voltage_v: float = SOURCE_V
    supply_common_ohm: float = 0.0
    supply_branch_ohm: float = 0.0
    return_common_ohm: float = 0.0
    return_branch_ohm: float = 0.0
    sensor_currents_a: tuple[float, ...] = (0.003,) * 9

    def __post_init__(self) -> None:
        scalar_values = (
            ("source_voltage_v", self.source_voltage_v, True),
            ("supply_common_ohm", self.supply_common_ohm, False),
            ("supply_branch_ohm", self.supply_branch_ohm, False),
            ("return_common_ohm", self.return_common_ohm, False),
            ("return_branch_ohm", self.return_branch_ohm, False),
        )
        for name, value, strictly_positive in scalar_values:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
            if strictly_positive and value <= 0.0:
                raise ValueError(f"{name} must be greater than zero")
            if not strictly_positive and value < 0.0:
                raise ValueError(f"{name} cannot be negative")
        if len(self.sensor_currents_a) != len(CHANNELS):
            raise ValueError("sensor_currents_a must contain exactly nine channel currents")
        for index, current in enumerate(self.sensor_currents_a, start=1):
            if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(current) or current < 0.0:
                raise ValueError(f"sensor_currents_a[{index}] must be finite and non-negative")

    @property
    def array_current_a(self) -> float:
        return math.fsum(self.sensor_currents_a)


def _monitor_path_ohm() -> float:
    parallel = 1.0 / (1.0 / MONITOR_BOTTOM_OHM + 1.0 / MONITOR_ADC_INPUT_OHM)
    return MONITOR_TOP_OHM + parallel


def _monitor_ratio() -> float:
    parallel = 1.0 / (1.0 / MONITOR_BOTTOM_OHM + 1.0 / MONITOR_ADC_INPUT_OHM)
    return parallel / (MONITOR_TOP_OHM + parallel)


def _afe_dc_gain() -> float:
    series = HALL_SOURCE_OHM_ASSUMPTION + AFE_R1_OHM + AFE_R2_OHM
    return ADC_INPUT_RESISTANCE_OHM / (series + ADC_INPUT_RESISTANCE_OHM)


def _clamp_sensor_output(local_supply_v: float, requested_v: float) -> float:
    if local_supply_v <= 2.0 * SENSOR_OUTPUT_HEADROOM_V:
        raise ValueError("local sensor supply leaves no valid Hall output range")
    return min(max(requested_v, SENSOR_OUTPUT_HEADROOM_V), local_supply_v - SENSOR_OUTPUT_HEADROOM_V)


def analyze_dc(network: SharedRailNetwork) -> dict[str, Any]:
    """Calculate the schematic DC network and the per-channel Hall observations."""
    array_current = network.array_current_a
    monitor_path = _monitor_path_ohm()
    # AIN10's divider is connected to the shared positive rail and draws
    # current through the common source impedance. Solve the loaded rail node.
    bus_voltage = (
        network.source_voltage_v - network.supply_common_ohm * array_current
    ) / (1.0 + network.supply_common_ohm / monitor_path)
    monitor_current = bus_voltage / monitor_path
    source_current = array_current + monitor_current
    ground_bus_voltage = network.return_common_ohm * array_current
    if bus_voltage <= ground_bus_voltage:
        raise ValueError("shared supply droop exceeds the available sensor rail")

    gain = _afe_dc_gain()
    rail_monitor_ratio = _monitor_ratio()
    shared_supply_bus_sensitivity = (
        -(array_current + network.source_voltage_v / monitor_path)
        / (1.0 + network.supply_common_ohm / monitor_path) ** 2
    )
    channels: list[dict[str, Any]] = []
    for offset, channel in enumerate(CHANNELS):
        current = float(network.sensor_currents_a[offset])
        local_vcc = bus_voltage - network.supply_branch_ohm * current
        local_ground = ground_bus_voltage + network.return_branch_ohm * current
        local_supply = local_vcc - local_ground
        if local_supply <= 2.0 * SENSOR_OUTPUT_HEADROOM_V:
            raise ValueError(f"channel {channel} local supply leaves no valid Hall output range")

        requested_hall_local = (
            QFRAC[offset] * local_supply
            + SENSITIVITY_V_PER_MT[offset] * FIELD_MT[offset]
        )
        hall_local = _clamp_sensor_output(local_supply, requested_hall_local)
        hall_absolute = local_ground + hall_local
        ain_positive = hall_absolute * gain

        ideal_hall = _clamp_sensor_output(
            network.source_voltage_v,
            QFRAC[offset] * network.source_voltage_v
            + SENSITIVITY_V_PER_MT[offset] * FIELD_MT[offset],
        )
        ideal_ain = ideal_hall * gain

        # AIN10 is sensed from the shared positive rail bus to ADC analog
        # ground. It sees common supply droop but not the sensor return rise.
        monitor_based_residual = (
            hall_absolute
            - QFRAC[offset] * bus_voltage
            - SENSITIVITY_V_PER_MT[offset] * FIELD_MT[offset]
        )

        channels.append({
            "channel": channel,
            "role": "string" if channel <= 7 else "outer_reference",
            "sensor_current_a": current,
            "local_vcc_v": local_vcc,
            "local_ground_v_relative_to_adc_ground": local_ground,
            "local_sensor_supply_v": local_supply,
            "hall_output_local_v": hall_local,
            "hall_output_at_adc_ground_v": hall_absolute,
            "ain_positive_v": ain_positive,
            "ain_negative_v": 0.0,
            "ain_differential_v": ain_positive,
            "ideal_ain_differential_v": ideal_ain,
            "ain_error_vs_ideal_v": ain_positive - ideal_ain,
            "rail_monitor_based_residual_v": monitor_based_residual,
            "linear_output_headroom_ok": (
                SENSOR_OUTPUT_HEADROOM_V <= hall_local <= local_supply - SENSOR_OUTPUT_HEADROOM_V
            ),
            "small_signal_error_sensitivity_v_per_ohm": {
                "shared_supply": gain * QFRAC[offset] * shared_supply_bus_sensitivity,
                "per_channel_supply": -gain * QFRAC[offset] * current,
                "shared_return": gain * (1.0 - QFRAC[offset]) * array_current,
                "per_channel_return": gain * (1.0 - QFRAC[offset]) * current,
            },
        })

    monitor_node = bus_voltage * rail_monitor_ratio
    return {
        "source_voltage_v": network.source_voltage_v,
        "array_current_a": array_current,
        "ain10_monitor_current_a": monitor_current,
        "regulator_source_current_a": source_current,
        "shared_positive_rail_bus_v": bus_voltage,
        "shared_sensor_return_bus_v_relative_to_adc_ground": ground_bus_voltage,
        "sensor_supply_span_at_bus_v": bus_voltage - ground_bus_voltage,
        "ain10_positive_v": monitor_node,
        "ain10_monitor_ratio": rail_monitor_ratio,
        "afe_dc_gain": gain,
        "channels": channels,
    }


def _spice_resistance(value_ohm: float) -> float:
    # ngspice cannot represent an exact zero-ohm resistor. The floor is a
    # numerical short used only for the ideal-reference case.
    return max(float(value_ohm), SPICE_ZERO_OHM_FLOOR)


def render_spice_netlist(network: SharedRailNetwork) -> str:
    """Render an explicit nine-branch DC netlist from the schematic network inputs."""
    lines = [
        "* Generated Stage 3 shared Hall supply/return DC reference network",
        "* Lumped resistances are input parameters; no PCB parasitics are inferred.",
        ".title MIDI pickup nine-channel shared sensor rail and common return",
        f"VREG VREG 0 DC {network.source_voltage_v:.15g}",
        f"R_SUPPLY_COMMON VREG V5_BUS {_spice_resistance(network.supply_common_ohm):.15g}",
        f"R_RETURN_COMMON GND_BUS 0 {_spice_resistance(network.return_common_ohm):.15g}",
    ]
    for index, channel in enumerate(CHANNELS):
        i = index + 1
        qfrac = QFRAC[index]
        sensitivity = SENSITIVITY_V_PER_MT[index]
        field = FIELD_MT[index]
        current = network.sensor_currents_a[index]
        r_supply = _spice_resistance(network.supply_branch_ohm)
        r_return = _spice_resistance(network.return_branch_ohm)
        expression = (
            f"({qfrac:.15g} * V(VCC{i}, GND{i}) + {sensitivity:.15g} * {field:.15g})"
        )
        clamped_local = (
            f"({expression} < 0.2 ? 0.2 : {expression} > "
            f"(V(VCC{i}, GND{i}) - 0.2) ? (V(VCC{i}, GND{i}) - 0.2) : {expression})"
        )
        lines.extend([
            f"R_SUPPLY_BRANCH{i} V5_BUS VCC{i} {r_supply:.15g}",
            f"R_RETURN_BRANCH{i} GND{i} GND_BUS {r_return:.15g}",
            f"I_SENSOR{i} VCC{i} GND{i} DC {current:.15g}",
            # The behavioral Hall output is referenced to ADC ground and
            # includes the local-return offset. Its output-load current is
            # outside the datasheet ICC current source by model definition.
            f"B_HALL{i} HALL{i} 0 V = V(GND{i}) + {clamped_local}",
            f"R_HALL_SOURCE{i} HALL{i} AFE_SOURCE{i} {HALL_SOURCE_OHM_ASSUMPTION:.15g}",
            f"R_AFE1_{i} AFE_SOURCE{i} AFE_MID{i} {AFE_R1_OHM:.15g}",
            f"C_AFE1_{i} AFE_MID{i} 0 3.3n",
            f"R_AFE2_{i} AFE_MID{i} AIN{i}P {AFE_R2_OHM:.15g}",
            f"C_AFE2_{i} AIN{i}P 0 3.3n",
            f"R_ADC_INPUT{i} AIN{i}P 0 {ADC_INPUT_RESISTANCE_OHM:.15g}",
            f"C_ADC_INPUT{i} AIN{i}P 0 {ADC_INPUT_CAPACITANCE_F:.15g}",
            f"R_AINM_RETURN{i} 0 AIN{i}M {AINM_RETURN_OHM:.15g}",
            f"R_ADC_NEG_INPUT{i} AIN{i}M 0 {ADC_INPUT_RESISTANCE_OHM:.15g}",
            f"C_ADC_NEG_INPUT{i} AIN{i}M 0 {ADC_INPUT_CAPACITANCE_F:.15g}",
        ])
    lines.extend([
        f"R_MONITOR_TOP V5_BUS AIN10_NODE {MONITOR_TOP_OHM:.15g}",
        f"R_MONITOR_BOTTOM AIN10_NODE 0 {MONITOR_BOTTOM_OHM:.15g}",
        f"R_MONITOR_ADC_LOAD AIN10_NODE 0 {MONITOR_ADC_INPUT_OHM:.15g}",
        f"R_MONITOR_RETURN 0 AIN10M {MONITOR_RETURN_OHM:.15g}",
        f"R_MONITOR_NEG_LOAD AIN10M 0 {ADC_INPUT_RESISTANCE_OHM:.15g}",
        "",
        ".options reltol=1e-8 abstol=1e-12 vntol=1e-10 numdgt=15",
        ".control",
        "set numdgt=15",
        "op",
        "echo === SHARED RAIL/RETURN OPERATING POINT ===",
        "print v(v5_bus) v(gnd_bus) v(ain10_node)",
    ])
    for i in CHANNELS:
        lines.append(f"print v(vcc{i}) v(gnd{i}) v(ain{i}p) v(ain{i}m)")
    lines.extend(["quit", ".endc", "", ".end", ""])
    return "\n".join(lines)


def _printed_voltage(log_text: str, node_name: str) -> float:
    pattern = re.compile(
        rf"v\({re.escape(node_name)}\)\s*=\s*"
        r"([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)",
        re.IGNORECASE,
    )
    match = pattern.search(log_text)
    if match is None:
        raise RuntimeError(f"ngspice operating-point log did not contain v({node_name})")
    return float(match.group(1))


def run_ngspice(
    network: SharedRailNetwork,
    *,
    output_dir: Path,
    executable: str | None = None,
    case_name: str = "shared-rail-return",
) -> dict[str, Any]:
    """Run the rendered netlist and return parsed DC node values."""
    ngspice = executable or shutil.which("ngspice")
    if not ngspice:
        raise RuntimeError("ngspice is required for the Stage 3 shared rail/return cross-check")

    # Resolve before using case_dir as cwd; otherwise a relative log path
    # is interpreted relative to case_dir a second time by ngspice.
    output_dir = output_dir.resolve()
    case_dir = output_dir / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    deck_path = case_dir / "shared-rail-return.cir"
    log_path = case_dir / "ngspice.log"
    deck_path.write_text(render_spice_netlist(network), encoding="utf-8")
    completed = subprocess.run(
        [ngspice, "-b", "-o", str(log_path), deck_path.name],
        cwd=case_dir,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if completed.returncode != 0:
        log = log_path.read_text(encoding="utf-8", errors="replace")[-8_000:] if log_path.exists() else ""
        raise RuntimeError(
            f"ngspice failed with exit code {completed.returncode}\n"
            f"stdout:\n{completed.stdout[-2_000:]}\nstderr:\n{completed.stderr[-2_000:]}\nlog:\n{log}"
        )
    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    channels = []
    for channel in CHANNELS:
        channels.append({
            "channel": channel,
            "local_vcc_v": _printed_voltage(log_text, f"vcc{channel}"),
            "local_ground_v_relative_to_adc_ground": _printed_voltage(log_text, f"gnd{channel}"),
            "ain_positive_v": _printed_voltage(log_text, f"ain{channel}p"),
            "ain_negative_v": _printed_voltage(log_text, f"ain{channel}m"),
        })
    version = subprocess.run(
        [ngspice, "--version"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    version_text = (version.stdout + version.stderr).strip().splitlines()
    version_line = next((line.strip() for line in version_text if "ngspice" in line.lower()), "ngspice version unavailable")
    return {
        "version_line": version_line,
        "shared_positive_rail_bus_v": _printed_voltage(log_text, "v5_bus"),
        "shared_sensor_return_bus_v_relative_to_adc_ground": _printed_voltage(log_text, "gnd_bus"),
        "ain10_positive_v": _printed_voltage(log_text, "ain10_node"),
        "channels": channels,
        "netlist_path": str(deck_path),
        "log_path": str(log_path),
    }


def _compare_case(analytical: dict[str, Any], spice: dict[str, Any]) -> dict[str, Any]:
    comparisons: list[dict[str, Any]] = []
    for field in (
        "shared_positive_rail_bus_v",
        "shared_sensor_return_bus_v_relative_to_adc_ground",
        "ain10_positive_v",
    ):
        expected = {
            "shared_positive_rail_bus_v": analytical["shared_positive_rail_bus_v"],
            "shared_sensor_return_bus_v_relative_to_adc_ground": analytical["shared_sensor_return_bus_v_relative_to_adc_ground"],
            "ain10_positive_v": analytical["ain10_positive_v"],
        }[field]
        actual = spice[field]
        comparisons.append({"node": field, "expected_v": expected, "ngspice_v": actual, "absolute_error_v": abs(actual - expected)})
    for expected_channel, actual_channel in zip(analytical["channels"], spice["channels"], strict=True):
        for field in ("local_vcc_v", "local_ground_v_relative_to_adc_ground", "ain_positive_v", "ain_negative_v"):
            expected = expected_channel[field]
            actual = actual_channel[field]
            comparisons.append({
                "node": f"channel_{expected_channel['channel']}_{field}",
                "expected_v": expected,
                "ngspice_v": actual,
                "absolute_error_v": abs(actual - expected),
            })
    maximum_error = max(item["absolute_error_v"] for item in comparisons)
    return {
        "maximum_absolute_node_error_v": maximum_error,
        "comparison_count": len(comparisons),
        "tolerance_v": SPICE_COMPARE_TOLERANCE_V,
        "passed": maximum_error <= SPICE_COMPARE_TOLERANCE_V,
        "comparisons": comparisons,
    }


def build_study_report(
    *,
    output_dir: Path,
    supply_common_ohm: float = 0.0,
    supply_branch_ohm: float = 0.0,
    return_common_ohm: float = 0.0,
    return_branch_ohm: float = 0.0,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    scenario_reports = []
    version_line = None
    for scenario in CURRENT_SCENARIOS_MA:
        current_a = scenario["current_ma_per_sensor"] / 1000.0
        network = SharedRailNetwork(
            supply_common_ohm=supply_common_ohm,
            supply_branch_ohm=supply_branch_ohm,
            return_common_ohm=return_common_ohm,
            return_branch_ohm=return_branch_ohm,
            sensor_currents_a=(current_a,) * len(CHANNELS),
        )
        analytical = analyze_dc(network)
        spice = run_ngspice(
            network,
            output_dir=output_dir,
            case_name=scenario["id"],
        )
        version_line = spice["version_line"]
        comparison = _compare_case(analytical, spice)
        if not comparison["passed"]:
            raise RuntimeError(
                f"{scenario['id']} failed analytical/ngspice comparison: "
                f"{comparison['maximum_absolute_node_error_v']} V"
            )
        scenario_reports.append({
            "current_scenario": scenario,
            "network_inputs": {
                "supply_common_ohm": network.supply_common_ohm,
                "supply_branch_ohm_per_channel": network.supply_branch_ohm,
                "return_common_ohm": network.return_common_ohm,
                "return_branch_ohm_per_channel": network.return_branch_ohm,
                "sensor_current_is_uniform_across_channels": True,
                "physical_impedance_evidence": "not_supplied",
            },
            "analytical": analytical,
            "ngspice": {
                "version_line": spice["version_line"],
                "shared_positive_rail_bus_v": spice["shared_positive_rail_bus_v"],
                "shared_sensor_return_bus_v_relative_to_adc_ground": spice["shared_sensor_return_bus_v_relative_to_adc_ground"],
                "ain10_positive_v": spice["ain10_positive_v"],
                "channels": spice["channels"],
            },
            "comparison": comparison,
        })

    # The reference netlist uses the table-typical 3 mA case. Its resistor
    # values are exactly the user inputs (zero is rendered as a numerical short).
    reference_network = SharedRailNetwork(
        supply_common_ohm=supply_common_ohm,
        supply_branch_ohm=supply_branch_ohm,
        return_common_ohm=return_common_ohm,
        return_branch_ohm=return_branch_ohm,
        sensor_currents_a=(CURRENT_SCENARIOS_MA[0]["current_ma_per_sensor"] / 1000.0,) * len(CHANNELS),
    )
    reference_netlist = output_dir / "shared-rail-return-reference.cir"
    reference_netlist.write_text(render_spice_netlist(reference_network), encoding="utf-8")

    return {
        "status": "passed",
        "study": "stage3_shared_sensor_supply_and_return_network",
        "classification": "schematic_level_dc_calculation_and_ngspice_cross_check",
        "acceptance_status": "dc_network_equations_match_ngspice_no_physical_impedance_acceptance",
        "network_definition": {
            "topology": [
                "One shared positive supply source impedance feeds a common 5 V sensor rail.",
                "Nine explicit branch impedances connect the shared rail to individual Hall sensor supply pins.",
                "Nine individual sensor return impedances connect to one shared return bus.",
                "One shared return impedance connects that bus to ADC analog ground.",
                "Each sensor is represented by a constant-current supply load and a ratiometric Hall output whose ADC-ground-referenced voltage includes local-return rise.",
                "The behavioral Hall output is a voltage observation source; its AFE output-load current is not folded into the datasheet ICC supply-current scenarios.",
                "The existing 100 ohm Hall source assumption, 680/680 ohm passive AFE and ADS9324 1 Mohm input load remain explicit in the DC observation path.",
                "AIN10 senses the common positive rail bus relative to ADC analog ground; its divider current loads the common source, but it does not sense local sensor-return rise.",
            ],
            "resistance_inputs_are_unassigned_until_supplied": {
                "supply_common_ohm": supply_common_ohm,
                "supply_branch_ohm_per_channel": supply_branch_ohm,
                "return_common_ohm": return_common_ohm,
                "return_branch_ohm_per_channel": return_branch_ohm,
            },
            "physical_pcb_impedance_claimed": False,
            "frequency_dependent_impedance_included": False,
            "local_decoupling_and_regulator_dynamics_included": False,
        },
        "sensor_current_evidence": {
            "source_document": "TI DRV5055 Rev C SBAS640C, Table 5-5 and Figure 5-13",
            "scenarios_are_separate": True,
            "limitation": "The approximate Figure 5-13 current curve remains inconsistent with Table 5-5 and is not promoted to a guaranteed limit.",
        },
        "scenarios": scenario_reports,
        "simulator": {"version_line": version_line},
        "tolerances": {
            "analytical_vs_ngspice_node_error_v": SPICE_COMPARE_TOLERANCE_V,
            "tolerance_is_a_software_cross_check_not_a_hardware_limit": True,
        },
        "limitations": [
            "No PCB layout, extracted rail/return impedance, measured impedance, or field-return geometry is supplied.",
            "The shared and branch resistances are explicit model inputs, not inferred or selected hardware values.",
            "This is a DC resistive topology; it excludes inductance, frequency-dependent plane impedance, local bypass dynamics and regulator control-loop response.",
            "The sensor current is represented as a constant current load; current transients and sensor-to-sensor supply-current distributions are not specified.",
            "The controlled Hall output is ADC-ground referenced with local-return offset; its output-load current is not folded into the separate datasheet ICC current scenarios.",
            "Hall sensor current table and typical-graph evidence remain separate and unresolved.",
            "The idealized ADC/AFE network is reused only for DC node comparison; it is not a vendor macromodel.",
            "AIN10 measures the positive rail relative to ADC analog ground and cannot by itself observe sensor-local return rise or per-channel branch drop.",
            "The roadmap shared-impedance checklist item remains open until its schematic-level dependency is reviewed and verified physical impedance evidence exists.",
        ],
        "reference_netlist": str(reference_netlist),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--supply-common-ohm", type=float, default=0.0)
    parser.add_argument("--supply-branch-ohm", type=float, default=0.0)
    parser.add_argument("--return-common-ohm", type=float, default=0.0)
    parser.add_argument("--return-branch-ohm", type=float, default=0.0)
    args = parser.parse_args()
    try:
        report = build_study_report(
            output_dir=args.output_dir,
            supply_common_ohm=args.supply_common_ohm,
            supply_branch_ohm=args.supply_branch_ohm,
            return_common_ohm=args.return_common_ohm,
            return_branch_ohm=args.return_branch_ohm,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise SystemExit(f"Stage 3 shared supply/return study failed: {exc}") from exc
    report_path = args.output_dir / "shared-rail-return-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "scenario_count": len(report["scenarios"]),
        "maximum_spice_node_error_v": max(
            scenario["comparison"]["maximum_absolute_node_error_v"]
            for scenario in report["scenarios"]
        ),
        "physical_pcb_impedance_claimed": report["network_definition"]["physical_pcb_impedance_claimed"],
        "report": str(report_path),
        "reference_netlist": report["reference_netlist"],
    }, indent=2))


if __name__ == "__main__":
    main()
