"""Evidence-labelled first-order Hall/magnet temperature compensation model.

DRV5055A variants increase sensitivity with temperature to compensate magnetic
field loss in common permanent-magnet materials. This module keeps sensor and
magnet temperatures independent so the assumed thermal coupling is visible.

The calculations are first-order linearized ratios around 25 °C. They are not
a magnet constitutive model, a guarantee of residual drift, or a calibration.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


REFERENCE_TEMPERATURE_C = 25.0
REFERENCE_SUPPLY_V = 5.0
OPERATING_TEMPERATURE_MIN_C = -40.0
OPERATING_TEMPERATURE_MAX_C = 125.0
SENSOR_COMPENSATION_MIN_PERCENT_PER_C = 0.04
SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C = 0.12
SENSOR_COMPENSATION_MAX_PERCENT_PER_C = 0.20
QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION = 0.01

# TI DRV5055 Rev C, Section 7.1.2 typical residual-induction coefficients.
# The coefficients are approximate material behaviours, not guaranteed bounds.
MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C = {
    "NdFeB": -0.12,
    "ferrite": -0.20,
}

# Declared synthetic study grid; not a measured thermal profile.
TEMPERATURE_SWEEP_POINTS_C = (
    OPERATING_TEMPERATURE_MIN_C,
    REFERENCE_TEMPERATURE_C,
    85.0,
    OPERATING_TEMPERATURE_MAX_C,
)



@dataclass(frozen=True)
class MagnetThermalScenario:
    """One explicit sensor/magnet temperature and material scenario."""

    sensor_temperature_c: float = REFERENCE_TEMPERATURE_C
    magnet_temperature_c: float = REFERENCE_TEMPERATURE_C
    magnet_field_temperature_coefficient_percent_per_c: float = (
        MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C["NdFeB"]
    )
    sensor_sensitivity_compensation_percent_per_c: float = (
        SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C
    )
    quiescent_drift_fraction: float = 0.0

    def __post_init__(self) -> None:
        temperatures = (self.sensor_temperature_c, self.magnet_temperature_c)
        if any(
            not math.isfinite(value)
            or value < OPERATING_TEMPERATURE_MIN_C
            or value > OPERATING_TEMPERATURE_MAX_C
            for value in temperatures
        ):
            raise ValueError("sensor and magnet temperatures must be within -40 to 125 °C")
        if not math.isfinite(self.magnet_field_temperature_coefficient_percent_per_c):
            raise ValueError("magnet temperature coefficient must be finite")
        if not math.isfinite(self.sensor_sensitivity_compensation_percent_per_c):
            raise ValueError("sensor compensation coefficient must be finite")
        stc = self.sensor_sensitivity_compensation_percent_per_c
        if not (
            SENSOR_COMPENSATION_MIN_PERCENT_PER_C
            <= stc
            <= SENSOR_COMPENSATION_MAX_PERCENT_PER_C
        ):
            raise ValueError(
                "DRV5055A compensation coefficient must be within 0.04 to 0.20 %/°C"
            )
        q_drift = self.quiescent_drift_fraction
        if (
            not math.isfinite(q_drift)
            or abs(q_drift) > QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION
        ):
            raise ValueError("quiescent drift corner must be within ±1% of VCC")


@dataclass(frozen=True)
class TemperatureResponse:
    """Multiplicative first-order factors and the independent offset drift."""

    sensor_sensitivity_factor: float
    magnet_field_factor: float
    combined_field_to_output_factor: float
    quiescent_drift_fraction: float


def evaluate_temperature_response(
    scenario: MagnetThermalScenario,
) -> TemperatureResponse:
    """Calculate sensor sensitivity, magnet field and combined gain factors.

    The DRV5055A sensitivity compensation and magnet residual-induction
    coefficients are applied to their own temperatures. The first-order
    factors are multiplied only after being calculated independently.
    """
    sensor_delta_c = scenario.sensor_temperature_c - REFERENCE_TEMPERATURE_C
    magnet_delta_c = scenario.magnet_temperature_c - REFERENCE_TEMPERATURE_C
    sensor_factor = (
        1.0
        + scenario.sensor_sensitivity_compensation_percent_per_c
        * sensor_delta_c
        / 100.0
    )
    magnet_factor = (
        1.0
        + scenario.magnet_field_temperature_coefficient_percent_per_c
        * magnet_delta_c
        / 100.0
    )
    if sensor_factor <= 0.0 or magnet_factor <= 0.0:
        raise ValueError("temperature response produced a non-positive gain factor")
    return TemperatureResponse(
        sensor_sensitivity_factor=sensor_factor,
        magnet_field_factor=magnet_factor,
        combined_field_to_output_factor=sensor_factor * magnet_factor,
        quiescent_drift_fraction=scenario.quiescent_drift_fraction,
    )


def build_temperature_compensation_sweep() -> dict:
    """Create repeatable A-variant and magnet-material endpoint calculations."""
    results = []
    temperatures = TEMPERATURE_SWEEP_POINTS_C
    sensor_coefficients = (
        SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
        SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
        SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
    )
    for material, magnet_coefficient in MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C.items():
        for sensor_coefficient in sensor_coefficients:
            for sensor_temperature in temperatures:
                for magnet_temperature in temperatures:
                    scenario = MagnetThermalScenario(
                        sensor_temperature_c=sensor_temperature,
                        magnet_temperature_c=magnet_temperature,
                        magnet_field_temperature_coefficient_percent_per_c=magnet_coefficient,
                        sensor_sensitivity_compensation_percent_per_c=sensor_coefficient,
                    )
                    result = evaluate_temperature_response(scenario)
                    results.append({
                        "magnet_material": material,
                        "magnet_field_temperature_coefficient_percent_per_c_typical": magnet_coefficient,
                        "sensor_sensitivity_compensation_percent_per_c": sensor_coefficient,
                        "sensor_temperature_c": sensor_temperature,
                        "magnet_temperature_c": magnet_temperature,
                        "sensor_sensitivity_factor": result.sensor_sensitivity_factor,
                        "magnet_field_factor": result.magnet_field_factor,
                        "combined_field_to_output_factor": result.combined_field_to_output_factor,
                    })
    return {
        "reference_temperature_c": REFERENCE_TEMPERATURE_C,
        "operating_temperature_range_c": [
            OPERATING_TEMPERATURE_MIN_C,
            OPERATING_TEMPERATURE_MAX_C,
        ],
        "drv5055a_sensor_compensation_percent_per_c": {
            "minimum": SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
            "typical": SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
            "maximum": SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
            "provenance": "TI DRV5055 Rev C, Table 5-6 and Section 6.3.6",
        },
        "magnet_material_coefficients_percent_per_c": {
            "NdFeB": MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C["NdFeB"],
            "ferrite": MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C["ferrite"],
            "provenance": "TI DRV5055 Rev C, Section 7.1.2 typical residual induction values",
        },
        "quiescent_temperature_drift_fraction_limit": QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION,
        "quiescent_temperature_drift_voltage_limit_at_5v": REFERENCE_SUPPLY_V * QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION,
        "case_count": len(results),
        "cases": results,
        "evidence_class": "datasheet_typical_coefficients_and_first_order_calculation",
        "limitations": [
            "TI's 0.04–0.20 %/°C DRV5055A sensitivity temperature compensation is a min/typ/max parameter; the first-order model applies a selected coefficient linearly about 25 °C.",
            "TI describes NdFeB 0.12 %/°C and ferrite 0.20 %/°C as typical residual-induction behaviours, not guaranteed magnet-material limits.",
            "The model multiplies independently temperature-adjusted sensor sensitivity and permanent-magnet field. It does not predict real magnet geometry, magnet grade, operating point, hysteresis or local field gradients.",
            "Sensor and magnet temperatures are independent inputs. Thermal coupling and actual temperature gradients across a pickup are not known.",
            "The ±1% × VCC quiescent drift is a datasheet temperature-range bound. The selected quiescent_drift_fraction is a stress corner, not an inferred temperature slope.",
            "No string-to-field amplitude calibration, magnetic bias map, output resistance measurement or temperature chamber validation is included.",
        ],
    }
