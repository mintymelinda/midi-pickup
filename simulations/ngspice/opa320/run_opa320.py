#!/usr/bin/env python3
"""Fetch TI's OPAx320 Rev G model, run VCM loop/transient simulations, and report evidence.

The vendor model is fetched at build time and is not redistributed in this repository.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path("/workspace")
OUT = ROOT / "artifacts/ngspice/opa320"
MODEL_URL = "https://www.ti.com/lit/zip/SBOM437"
MODEL_REVISION = "TI OPAx320 PSpice model Rev. G (SBOM437G; archive declares OPAx320-Q1)"
MODEL_NON_Q1_PRODUCT_URL = "https://www.ti.com/product/OPA320"
MODEL_Q1_PRODUCT_URL = "https://www.ti.com/product/OPA320-Q1"
Q1_SPECIFIC_MODEL_ARCHIVE = "SBOMBW3.ZIP"
SUPPLY_CORNERS_V = (3.267, 3.300, 3.333)
TEMPERATURE_CORNERS_C = (-40.0, 25.0, 85.0, 125.0)
EXPECTED_SHA256 = "04060dbd12c8a07601290ad22b6de2865132619860741c5577956c2f79232bd6"


def run(command: list[str], *, log: Path | None = None, env: dict[str, str] | None = None) -> None:
    if log:
        with log.open("w", encoding="utf-8") as stream:
            subprocess.run(command, check=True, stdout=stream, stderr=subprocess.STDOUT, env=env)
    else:
        subprocess.run(command, check=True, env=env)


def find_vendor_subcircuit(extract_dir: Path) -> tuple[Path, str, list[str]]:
    candidates = []
    for path in extract_dir.rglob("*"):
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="latin-1")
        except OSError:
            continue
        for line in content.splitlines():
            match = re.match(r"^\s*\.subckt\s+(\S+)\s+(.+)$", line, re.IGNORECASE)
            if not match:
                continue
            name = match.group(1)
            pins = match.group(2).split()
            if len(pins) == 5 and "opa" in name.lower():
                candidates.append((path, name, pins))
    if not candidates:
        raise RuntimeError("TI archive contains no five-terminal OPAx320 .SUBCKT declaration")
    exact = [item for item in candidates if "opa320" in item[1].lower()]
    selected = (exact or candidates)[0]
    expected = ["IN+", "IN-", "VCC", "VEE", "OUT"]
    if [pin.upper() for pin in selected[2]] != expected:
        raise RuntimeError(
            f"Unexpected TI model pin order {selected[2]}; expected {expected}. "
            "Do not run with an assumed pin mapping."
        )
    return selected


def write_decks(model_path: Path, subckt: str, temp_dir: Path) -> tuple[Path, Path]:
    include = model_path.as_posix()
    loop = temp_dir / "opa320-loopgain.cir"
    loop.write_text(f"""OPA320 VCM buffer return-ratio analysis
.include {include}
VRAIL VRAIL 0 3.3
VBIAS VCM_DIV 0 DC 1.65 AC 0
RVDIV_TOP VRAIL VCM_DIV 10k
RVDIV_BOTTOM VCM_DIV 0 10k
CDIV_LARGE VCM_DIV 0 10u
CDIV_SMALL VCM_DIV 0 100n
XU1 VCM_DIV VCM_FB VRAIL 0 VCM_RAW {subckt}
VLOOP VCM_RAW VCM_FB DC 0 AC 1
RISO VCM_RAW VCM_OUT 15
CRESERVOIR VCM_OUT 0 10u
RLOAD VCM_OUT 0 100k
.control
set wr_singlescale
set wr_vecnames
ac dec 100 1 100Meg
let loopgain = -v(VCM_RAW)/v(VCM_FB)
let loop_db = db(loopgain)
let loop_phase_deg = 180/PI*cph(loopgain)
wrdata /workspace/artifacts/ngspice/opa320/loopgain.dat loop_db loop_phase_deg
quit
.endc
.end
""", encoding="utf-8")

    transient = temp_dir / "opa320-transient.cir"
    transient.write_text(f"""OPA320 VCM startup and load-step response
.include {include}
VRAIL VRAIL 0 PWL(0 0 1u 0 1.001u 3.3)
RVDIV_TOP VRAIL VCM_DIV 10k
RVDIV_BOTTOM VCM_DIV 0 10k
CDIV_LARGE VCM_DIV 0 10u
CDIV_SMALL VCM_DIV 0 100n
XU1 VCM_DIV VCM_RAW VRAIL 0 VCM_RAW {subckt}
RISO VCM_RAW VCM_OUT 15
CRESERVOIR VCM_OUT 0 10u
RLOAD VCM_OUT 0 100k
* A 1 mA, 10 ms load pulse stresses the buffer/isolation network.
ILOAD VCM_OUT 0 PWL(0 0 0.5 0 0.5001 2m 0.51 2m 0.5101 0)
.control
set wr_singlescale
set wr_vecnames
tran 10u 0.8
wrdata /workspace/artifacts/ngspice/opa320/transient.dat v(VCM_DIV) v(VCM_RAW) v(VCM_OUT)
quit
.endc
.end
""", encoding="utf-8")
    return loop, transient


def read_table(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append([float(value) for value in line.split()])
        except ValueError:
            continue
    if not rows:
        raise RuntimeError(f"No numeric rows in {path}")
    return rows


def interpolate_log_x(x1: float, y1: float, x2: float, y2: float, target: float) -> float:
    fraction = (target - y1) / (y2 - y1)
    return 10 ** (math.log10(x1) + fraction * (math.log10(x2) - math.log10(x1)))


def unity_gain_crossing(rows: list[list[float]]) -> tuple[float, float]:
    for left, right in zip(rows, rows[1:]):
        f1, db1, phase1 = left[:3]
        f2, db2, phase2 = right[:3]
        if db1 >= 0 > db2:
            fraction = (0 - db1) / (db2 - db1)
            frequency = interpolate_log_x(f1, db1, f2, db2, 0)
            phase = phase1 + fraction * (phase2 - phase1)
            return frequency, phase
    raise RuntimeError("OPA320 loop gain did not cross 0 dB in the 1 Hz to 100 MHz sweep")


def run_corner_sweep(model_copy: Path, subckt: str, temp_dir: Path, env: dict[str, str]) -> dict:
    """Sweep the LDO rail tolerance and the OPA320 rated temperature range."""
    supplies = SUPPLY_CORNERS_V
    temperatures = TEMPERATURE_CORNERS_C
    results = []
    for supply_v in supplies:
        for temp_c in temperatures:
            tag = f"v{int(round(supply_v * 1000))}_t{int(temp_c):+d}".replace("+", "p").replace("-", "m")
            corner_dir = OUT / "corners" / tag
            corner_dir.mkdir(parents=True, exist_ok=True)
            loop = temp_dir / f"{tag}-loop.cir"
            tran = temp_dir / f"{tag}-tran.cir"
            model = model_copy.as_posix()
            target = supply_v / 2.0
            loop.write_text(f""".include {model}
.temp {temp_c}
VRAIL VRAIL 0 {supply_v}
VBIAS VCM_DIV 0 DC {target} AC 0
RVDIV_TOP VRAIL VCM_DIV 10k
RVDIV_BOTTOM VCM_DIV 0 10k
CDIV_LARGE VCM_DIV 0 10u
CDIV_SMALL VCM_DIV 0 100n
XU1 VCM_DIV VCM_FB VRAIL 0 VCM_RAW {subckt}
VLOOP VCM_RAW VCM_FB DC 0 AC 1
RISO VCM_RAW VCM_OUT 15
CRESERVOIR VCM_OUT 0 10u
RLOAD VCM_OUT 0 100k
.control
set wr_singlescale
set wr_vecnames
ac dec 100 1 100Meg
let loopgain = -v(VCM_RAW)/v(VCM_FB)
let loop_db = db(loopgain)
let loop_phase_deg = 180/PI*cph(loopgain)
wrdata {corner_dir.as_posix()}/loopgain.dat loop_db loop_phase_deg
quit
.endc
.end
""", encoding="utf-8")
            tran.write_text(f""".include {model}
.temp {temp_c}
VRAIL VRAIL 0 PWL(0 0 1u 0 1.001u {supply_v})
RVDIV_TOP VRAIL VCM_DIV 10k
RVDIV_BOTTOM VCM_DIV 0 10k
CDIV_LARGE VCM_DIV 0 10u
CDIV_SMALL VCM_DIV 0 100n
XU1 VCM_DIV VCM_RAW VRAIL 0 VCM_RAW {subckt}
RISO VCM_RAW VCM_OUT 15
CRESERVOIR VCM_OUT 0 10u
RLOAD VCM_OUT 0 100k
ILOAD VCM_OUT 0 PWL(0 0 0.5 0 0.5001 2m 0.51 2m 0.5101 0)
.control
set wr_singlescale
set wr_vecnames
tran 10u 0.8
wrdata {corner_dir.as_posix()}/transient.dat v(VCM_DIV) v(VCM_RAW) v(VCM_OUT)
quit
.endc
.end
""", encoding="utf-8")
            run(["ngspice", "-b", "-o", str(corner_dir / "loopgain.log"), str(loop)], env=env)
            run(["ngspice", "-b", "-o", str(corner_dir / "transient.log"), str(tran)], env=env)
            ac_rows = read_table(corner_dir / "loopgain.dat")
            tr_rows = read_table(corner_dir / "transient.dat")
            ugf, phase = unity_gain_crossing(ac_rows)
            pm = 180.0 + phase
            pre = [row for row in tr_rows if row[0] < 0.49]
            settle_idx = next((i for i in range(len(pre)) if all(abs(row[3] - target) <= target * .01 for row in pre[i:])), None)
            startup = None if settle_idx is None else pre[settle_idx][0]
            baseline_values = [row[3] for row in tr_rows if .48 <= row[0] < .499]
            baseline = sum(baseline_values) / len(baseline_values)
            pulse = [row[3] for row in tr_rows if .5001 <= row[0] <= .51]
            droop = baseline - min(pulse)
            post = [row for row in tr_rows if row[0] >= .5101]
            recovery_idx = next((i for i in range(len(post)) if all(abs(row[3] - baseline) <= target * .01 for row in post[i:])), None)
            recovery = None if recovery_idx is None else post[recovery_idx][0] - .5101
            final = tr_rows[-1][3]
            checks = {
                "phase_margin_at_least_45_deg": pm >= 45.0,
                "startup_settles_before_300ms": startup is not None and startup <= .30,
                "reservoir_final_within_1_percent": abs(final - target) <= target * .01,
                "load_step_droop_below_100mV": droop < .1,
                "load_step_recovers_within_2ms": recovery is not None and recovery <= .002,
            }
            results.append({
                "supply_v": supply_v, "temperature_c": temp_c,
                "target_vcm_v": target, "unity_loop_gain_frequency_hz": ugf,
                "phase_margin_deg": pm, "startup_settling_time_to_1_percent_s": startup,
                "reservoir_final_v": final, "load_step_droop_v": droop,
                "recovery_to_1_percent_s": recovery, "checks": checks,
                "artifact_directory": tag,
            })
    all_passed = all(value for item in results for value in item["checks"].values())
    return {
        "supply_points_v": supplies, "temperature_points_c": temperatures,
        "temperature_sweep_interpretation": "Diagnostic only: TI states that temperature effects are generally not explicitly modeled in PSpice/TINA-TI macromodels. .temp is recorded and run, but these cases do not qualify silicon temperature performance.",
        "temperature_corner_is_device_qualified": False,
        "corner_count": len(results), "status": "passed" if all_passed else "failed",
        "all_corner_checks_passed": all_passed, "results": results,
    }


def write_svg(path: Path, points: list[tuple[float, float]], title: str, x_label: str, y_label: str, *, log_x: bool = False) -> None:
    width, height = 960, 420
    left, right, top, bottom = 84, 28, 42, 62
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if y0 == y1:
        y0 -= 1
        y1 += 1
    def px(value: float) -> float:
        if log_x:
            value, lo, hi = math.log10(value), math.log10(x0), math.log10(x1)
        else:
            lo, hi = x0, x1
        return left + (value - lo) / (hi - lo) * (width - left - right)
    def py(value: float) -> float:
        return top + (y1 - value) / (y1 - y0) * (height - top - bottom)
    poly = " ".join(f"{px(x):.2f},{py(y):.2f}" for x, y in points)
    path.write_text(f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="white"/>
<text x="{width/2}" y="24" text-anchor="middle" font-family="sans-serif" font-size="17">{title}</text>
<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="black"/>
<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="black"/>
<polyline points="{poly}" fill="none" stroke="#245b9e" stroke-width="2"/>
<text x="{width/2}" y="{height-16}" text-anchor="middle" font-family="sans-serif" font-size="13">{x_label}</text>
<text x="18" y="{height/2}" transform="rotate(-90 18 {height/2})" text-anchor="middle" font-family="sans-serif" font-size="13">{y_label}</text>
<text x="{left-8}" y="{top+4}" text-anchor="end" font-family="sans-serif" font-size="11">{y1:.2f}</text>
<text x="{left-8}" y="{height-bottom+4}" text-anchor="end" font-family="sans-serif" font-size="11">{y0:.2f}</text>
</svg>
""", encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="opa320-") as temp:
        temp_dir = Path(temp)
        archive = temp_dir / "ti-opax320.zip"
        request = urllib.request.Request(MODEL_URL, headers={"User-Agent": "midi-pickup-hardware-ci/1.0"})
        with urllib.request.urlopen(request, timeout=45) as response, archive.open("wb") as target:
            shutil.copyfileobj(response, target)
        archive_sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        if EXPECTED_SHA256 and archive_sha != EXPECTED_SHA256:
            raise RuntimeError(f"TI model archive SHA256 mismatch: {archive_sha}")
        extract_dir = temp_dir / "vendor"
        extract_dir.mkdir()
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(extract_dir)
        model_file, subckt, pins = find_vendor_subcircuit(extract_dir)
        print(f"TI model: {MODEL_REVISION}")
        print(f"Archive SHA256: {archive_sha}")
        print(f"Model file: {model_file.name}")
        print(f"Subcircuit: {subckt} ({', '.join(pins)})")
        model_copy = temp_dir / "opax320-vendor.lib"
        shutil.copyfile(model_file, model_copy)
        loop_deck, transient_deck = write_decks(model_copy, subckt, temp_dir)
        home = temp_dir / "ngspice-home"
        home.mkdir()
        (home / ".spiceinit").write_text("set ngbehavior=ps\\nset noaskquit\\n", encoding="utf-8")
        import os
        env = os.environ.copy()
        env["HOME"] = str(home)
        run(["ngspice", "-b", "-o", str(OUT / "loopgain.log"), str(loop_deck)], log=None, env=env)
        run(["ngspice", "-b", "-o", str(OUT / "transient.log"), str(transient_deck)], log=None, env=env)
        corner_sweep = run_corner_sweep(model_copy, subckt, temp_dir, env)

    loop_rows = read_table(OUT / "loopgain.dat")
    transient_rows = read_table(OUT / "transient.dat")
    crossover_hz, phase_deg = unity_gain_crossing(loop_rows)
    phase_margin_deg = 180.0 + phase_deg

    pre_load_rows = [row for row in transient_rows if row[0] < 0.49]
    startup_settle_index = None
    for index, row in enumerate(pre_load_rows):
        if all(abs(item[3] - 1.65) <= 0.0165 for item in pre_load_rows[index:]):
            startup_settle_index = index
            break
    if startup_settle_index is None:
        raise RuntimeError("VCM output did not settle to 1% before the load-step test")
    startup_settle_s = pre_load_rows[startup_settle_index][0]
    before_load = [row[3] for row in transient_rows if 0.48 <= row[0] < 0.499]
    baseline = sum(before_load) / len(before_load)
    pulse_rows = [row for row in transient_rows if 0.5001 <= row[0] <= 0.51]
    minimum_during_load = min(row[3] for row in pulse_rows)
    droop_v = baseline - minimum_during_load
    after_release = [row for row in transient_rows if row[0] >= 0.5101]
    settled_index = None
    for index in range(len(after_release)):
        if all(abs(row[3] - baseline) <= 0.01 * 1.65 for row in after_release[index:]):
            settled_index = index
            break
    if settled_index is None:
        raise RuntimeError("VCM output did not recover to 1% after the load pulse")
    recovery_s = after_release[settled_index][0] - 0.5101

    final_divider = transient_rows[-1][1]
    final_raw = transient_rows[-1][2]
    final_output = transient_rows[-1][3]
    checks = {
        "ti_model_pin_order_is_expected": [pin.upper() for pin in pins] == ["IN+", "IN-", "VCC", "VEE", "OUT"],
        "loop_gain_has_unity_crossing": crossover_hz > 0,
        "phase_margin_at_least_45_deg": phase_margin_deg >= 45,
        "vcm_divider_final_within_1_percent": abs(final_divider - 1.65) <= 0.0165,
        "vcm_raw_output_final_within_1_percent": abs(final_raw - 1.65) <= 0.0165,
        "vcm_reservoir_final_within_1_percent": abs(final_output - 1.65) <= 0.0165,
        "vcm_startup_settles_before_300ms": startup_settle_s <= 0.30,
        "load_step_droop_below_100mV": droop_v < 0.1,
        "load_step_recovers_within_2ms": recovery_s <= 0.002,
    }
    report = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "simulation",
        "model": {
            "vendor": "Texas Instruments",
            "name": MODEL_REVISION,
            "source_url": MODEL_URL,
            "archive_sha256": archive_sha,
            "subcircuit": subckt,
            "declared_pin_order": pins,
            "assumed_pin_mapping": ["non-inverting input", "inverting input", "positive supply", "negative supply", "output"],
            "compatibility_mode": "ngspice PSpice include compatibility (ngbehavior=ps)",
            "ti_catalog_listing": "SBOM437G is listed on the non-Q1 OPA320 product page as OPAx320 PSpice Model Rev. G; the OPA320-Q1 page also lists it and separately lists the Q1-specific SBOMBW3 archive.",
            "non_q1_product_page": MODEL_NON_Q1_PRODUCT_URL,
            "q1_product_page": MODEL_Q1_PRODUCT_URL,
            "q1_specific_model_archive": Q1_SPECIFIC_MODEL_ARCHIVE,
            "archive_subcircuit_name": "OPAx320-Q1",
            "applicability_status": "TI catalog-listed for non-Q1 OPA320; the archive subcircuit label remains OPAx320-Q1. No separate TI engineer reply explaining that internal name was located."
        },
        "loop_analysis": {
            "unity_loop_gain_frequency_hz": crossover_hz,
            "phase_at_unity_gain_deg": phase_deg,
            "phase_margin_deg": phase_margin_deg,
        },
        "vcm_transient": {
            "divider_final_v": final_divider,
            "buffer_raw_final_v": final_raw,
            "reservoir_final_v": final_output,
            "load_pulse_a": 0.002,
            "load_pulse_duration_s": 0.01,
            "startup_settling_time_to_1_percent_s": startup_settle_s,
            "load_step_droop_v": droop_v,
            "recovery_to_1_percent_s": recovery_s,
        },
        "checks": checks,
        "supply_temperature_corner_sweep": corner_sweep,
        "corner_matrix": {
            "supply_v": list(SUPPLY_CORNERS_V),
            "temperature_c": list(TEMPERATURE_CORNERS_C),
            "corner_count": len(SUPPLY_CORNERS_V) * len(TEMPERATURE_CORNERS_C),
            "temperature_interpretation": "diagnostic only; the vendor macromodel does not establish silicon temperature behavior",
        },
        "limitations": [
            "TI vendor macromodel behavior is not a physical measurement.",
            "TI E2E model guidance says temperature effects are generally not explicitly modeled in PSpice/TINA-TI macromodels; .temp sweep results are diagnostic only and do not qualify device temperature behavior.",
            "TI catalog listing on the non-Q1 OPA320 page supports use of SBOM437G for OPA320; the internal .SUBCKT label still says OPAx320-Q1 and no separate engineer reply explaining the name was located.",
            "The Q1-specific SBOMBW3 archive is listed separately and is not used by this testbench.",
            "Corner sweep covers 3.267 V, 3.300 V, and 3.333 V rails at -40 C, 25 C, 85 C, and 125 C.",
            "The 2 mA load pulse is a stress test, not the expected steady VCM load.",
            "The model's noise behavior is not used as a validated noise prediction.",
            "The ADS131M08 switched-capacitor input and PCB parasitics are not included.",
            "Phase margin is estimated using a series voltage-injection return-ratio testbench and depends on the vendor model's validity and pin mapping.",
        ],
    }
    (OUT / "opa320-summary.json").write_text(json.dumps(report, indent=2) + "\\n", encoding="utf-8")
    write_svg(OUT / "opa320-loop-gain.svg", [(r[0], r[1]) for r in loop_rows], "OPA320 VCM buffer loop gain", "Frequency (Hz, logarithmic)", "Loop gain (dB)", log_x=True)
    write_svg(OUT / "opa320-loop-phase.svg", [(r[0], r[2]) for r in loop_rows], "OPA320 VCM buffer loop phase", "Frequency (Hz, logarithmic)", "Phase (degrees)", log_x=True)
    write_svg(OUT / "opa320-load-step.svg", [(r[0], r[3]) for r in transient_rows], "OPA320 VCM reservoir load-step response", "Time (s)", "VCM output (V)")
    print(json.dumps(report, indent=2))
    if not all(checks.values()) or not corner_sweep["all_corner_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
