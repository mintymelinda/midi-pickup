#!/usr/bin/env python3
"""Dedicated ngspice study for the Rev A nine-sensor ambient/AIN7 path.

Behavioral switches and ideal sources are used deliberately. This is a
reproducible engineering sensitivity study, not a vendor macromodel or bench
measurement.
"""
from __future__ import annotations

import csv
import itertools
import json
import math
import pathlib
import subprocess

ROOT = pathlib.Path("/workspace")
OUT = ROOT / "artifacts/ngspice/channel8/ambient"
DECKS = OUT / "netlists"

RAVG = 10_000.0
RTOL = 0.001
RSER = 1_000.0
RBIAS = 1_000_000.0
CDIFF = 10e-9
RADC = 330_000.0
VREF = 1.2
ABS_MIN = -1.3
HALL_MARGIN = 0.2
SUPPLIES = (3.0, 3.3, 3.6)
SOURCE_Z_PAIRS = ((0.0, 0.0), (0.0, 100.0), (100.0, 0.0),
                  (100.0, 100.0), (0.0, 1_000.0), (1_000.0, 0.0),
                  (1_000.0, 1_000.0), (10_000.0, 10_000.0))
R_CORNERS = (
    ("nominal", RAVG, RAVG),
    ("left_low_right_high", RAVG*(1-RTOL), RAVG*(1+RTOL)),
    ("left_high_right_low", RAVG*(1+RTOL), RAVG*(1-RTOL)),
)
RON_CORNERS = (3.7, 9.8)
EDGE = 1e-3
STOP = 3e-3
SPICE_MIN_R = 1e-6


def parallel(a: float, b: float) -> float:
    return a*b/(a+b)


def r_thevenin(zl: float, zr: float, r100: float = RAVG,
               r101: float = RAVG) -> float:
    return parallel(zl+r100, zr+r101)


def v_average(vl: float, vr: float, zl: float, zr: float,
              r100: float = RAVG, r101: float = RAVG) -> float:
    gl, gr = 1/(zl+r100), 1/(zr+r101)
    return (vl*gl+vr*gr)/(gl+gr)


def read_numeric(path: pathlib.Path) -> list[list[float]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = [float(value) for value in line.split()]
        except ValueError:
            continue
        if row:
            rows.append(row)
    if not rows:
        raise RuntimeError(f"No numeric rows in {path}")
    return rows


def execute(deck: pathlib.Path) -> None:
    with deck.with_suffix(".log").open("w", encoding="utf-8") as log:
        subprocess.run(["ngspice", "-b", str(deck)], check=True,
                       stdout=log, stderr=subprocess.STDOUT)


def average_deck(path: pathlib.Path, zl: float, zr: float,
                 r100: float, r101: float) -> pathlib.Path:
    raw = path.with_suffix(".dat")
    path.write_text(f"""* Two independent Hall sources and matched passive average.
VVCM cm 0 DC 1.65
VHAL_L hall_l_src 0 DC 1.20
VHAL_R hall_r_src 0 DC 2.00
RHAL_L hall_l_src hall_l {max(zl, SPICE_MIN_R):.12g}
R100 hall_l hall_ambient {r100:.12g}
RHAL_R hall_r_src hall_r {max(zr, SPICE_MIN_R):.12g}
R101 hall_r hall_ambient {r101:.12g}
RLOAD hall_ambient cm 1G
.tran 1u 2u 0 1u
.control
set wr_singlescale
set wr_vecnames
run
wrdata {raw.as_posix()} v(hall_ambient)
quit
.endc
.end
""", encoding="utf-8")
    return path


def full_deck(path: pathlib.Path, *, supply: float, hall_l: float,
              hall_r: float, zl: float, zr: float, ron: float,
              mode: str, transient: bool = False) -> pathlib.Path:
    raw = path.with_suffix(".dat")
    vcm = supply/2
    if transient:
        transitions = {
            "calibration_to_ambient": (3.3, 3.3, 0.0, 3.3),
            "ambient_to_calibration": (0.0, 3.3, 3.3, 3.3),
            "witness_to_ambient": (3.3, 0.0, 0.0, 0.0),
            "ambient_to_witness": (0.0, 0.0, 3.3, 0.0),
            "calibration_to_witness": (3.3, 3.3, 3.3, 0.0),
            "witness_to_calibration": (3.3, 0.0, 3.3, 3.3),
        }
        if mode not in transitions:
            raise ValueError(f"Unknown transition {mode}")
        initial_amb, initial_source, final_amb, final_source = transitions[mode]
        control = f"""VAUX_AMBIENT_SEL aux_ambient_sel 0 PWL(0 {initial_amb:g} {EDGE-1e-9:.12g} {initial_amb:g} {EDGE:.12g} {final_amb:g} {STOP:.12g} {final_amb:g})
VAUX_SOURCE_SEL aux_source_sel 0 PWL(0 {initial_source:g} {EDGE-1e-9:.12g} {initial_source:g} {EDGE:.12g} {final_source:g} {STOP:.12g} {final_source:g})
"""
        analysis = f""".tran 1u {STOP:.12g} 0 1u
.control
set wr_singlescale
set wr_vecnames
run
let vdiff = v(adcp)-v(adcn)
let vcm_adc = (v(adcp)+v(adcn))/2
wrdata {raw.as_posix()} v(adcp) v(adcn) vdiff vcm_adc
quit
.endc
"""
    else:
        if mode not in {"calibration", "witness", "ambient"}:
            raise ValueError(f"Unknown static mode {mode}")
        amb_sel = 0.0 if mode == "ambient" else 3.3
        source_sel = 0.0 if mode == "witness" else 3.3
        control = f"""VAUX_AMBIENT_SEL aux_ambient_sel 0 DC {amb_sel:g}
VAUX_SOURCE_SEL aux_source_sel 0 DC {source_sel:g}
"""
        analysis = f""".tran 1u 10u 0 1u
.control
set wr_singlescale
set wr_vecnames
run
let vdiff = v(adcp)-v(adcn)
let vcm_adc = (v(adcp)+v(adcn))/2
wrdata {raw.as_posix()} v(adcp) v(adcn) vdiff vcm_adc
quit
.endc
"""

    path.write_text(f"""* Rev A nine-sensor ambient / three-source AIN7 path.
* Switches and VCM are behavioral/ideal; see ambient-summary.json.
.param RON={ron:.12g}
VAVDD avdd 0 DC {supply:.12g}
VVCM cm 0 DC {vcm:.12g}
VHAL_L hall_l_src 0 DC {hall_l:.12g}
VHAL_R hall_r_src 0 DC {hall_r:.12g}
RHAL_L hall_l_src hall_l {max(zl, SPICE_MIN_R):.12g}
R100 hall_l hall_ambient {RAVG:.12g}
RHAL_R hall_r_src hall_r {max(zr, SPICE_MIN_R):.12g}
R101 hall_r hall_ambient {RAVG:.12g}

* OPA2320 calibration output and captured 10 kohm limiting resistors.
VCALP calp_src 0 DC 2.00
VCALN caln_src 0 DC 1.30
RCALP calp_src calp 10k
RCALN caln_src caln 10k

* Floating witness input and captured connector-side 1 kohm resistors.
VWITP witp_src 0 DC 1.70
VWITN witn_src 0 DC 1.60
RWITP witp_src witp 1k
RWITN witn_src witn 1k

* U4: AUX_SOURCE_SEL high=calibration, low=witness.
B_U4_WITNESS_SEL u4_witness_sel 0 V=3.3-v(aux_source_sel)
.model SWMUX SW(Ron={{RON}} Roff=1G Vt=1.65 Vh=0.05)
S_U4_CALP calp aux_cw_p aux_source_sel 0 SWMUX
S_U4_WITP witp aux_cw_p u4_witness_sel 0 SWMUX
S_U4_CALN caln aux_cw_n aux_source_sel 0 SWMUX
S_U4_WITN witn aux_cw_n u4_witness_sel 0 SWMUX

* U6: active-low AUX_AMBIENT_SEL selects ambient; high selects U4.
B_U6_AMBIENT_SEL u6_ambient_sel 0 V=3.3-v(aux_ambient_sel)
S_U6_CWP aux_cw_p aux_mux_p aux_ambient_sel 0 SWMUX
S_U6_AMBP hall_ambient aux_mux_p u6_ambient_sel 0 SWMUX
S_U6_CWN aux_cw_n aux_mux_n aux_ambient_sel 0 SWMUX
S_U6_AMBN cm aux_mux_n u6_ambient_sel 0 SWMUX

* Captured AIN7 filter/bias network and ADS131M08 average input load.
R200 aux_mux_p adcp {RSER:.12g}
R201 aux_mux_n adcn {RSER:.12g}
R202 adcp cm {RBIAS:.12g}
R203 adcn cm {RBIAS:.12g}
C200 adcp adcn {CDIFF:.12g}
RADC adcp adcn {RADC:.12g}
{control}
{analysis}
.end
""", encoding="utf-8")
    return path


def ambient_ac_deck(path: pathlib.Path, source_z: float,
                    ron: float) -> pathlib.Path:
    """AC model of the ambient-selected path with U6 on-resistance explicit."""
    raw = path.with_suffix(".dat")
    path.write_text(f"""* Ambient-selected small-signal path; U6 on switches are Ron.
VVCM cm 0 DC 1.65 AC 0
VHAL_L hall_l_src 0 DC 1.65 AC 1
VHAL_R hall_r_src 0 DC 1.65 AC 1
RHAL_L hall_l_src hall_l {max(source_z, SPICE_MIN_R):.12g}
R100 hall_l hall_ambient {RAVG:.12g}
RHAL_R hall_r_src hall_r {max(source_z, SPICE_MIN_R):.12g}
R101 hall_r hall_ambient {RAVG:.12g}
R_U6P hall_ambient aux_mux_p {ron:.12g}
R_U6N cm aux_mux_n {ron:.12g}
R200 aux_mux_p adcp {RSER:.12g}
R201 aux_mux_n adcn {RSER:.12g}
R202 adcp cm {RBIAS:.12g}
R203 adcn cm {RBIAS:.12g}
C200 adcp adcn {CDIFF:.12g}
RADC adcp adcn {RADC:.12g}
.ac dec 100 1 100k
.control
set wr_singlescale
set wr_vecnames
run
let gain_db = db(v(adcp)-v(adcn))
wrdata {raw.as_posix()} gain_db
quit
.endc
.end
""", encoding="utf-8")
    return path


def op_result(path: pathlib.Path) -> dict:
    row = read_numeric(path)[-1]
    if len(row) < 5:
        raise RuntimeError(f"Expected time + AINP/AINN/diff/CM in {path}")
    return {"ain7p_v": row[-4], "ain7n_v": row[-3],
            "differential_v": row[-2], "common_mode_v": row[-1]}


def ac_crossing(points: list[tuple[float, float]], level: float) -> float | None:
    for (f1, y1), (f2, y2) in zip(points, points[1:]):
        if y1 >= level and y2 < level:
            frac = (level-y1)/(y2-y1)
            return math.exp(math.log(f1)+frac*(math.log(f2)-math.log(f1)))
    return None


def settling(rows: list[tuple[float, float]]) -> tuple[float | None, float, float]:
    tail = [v for t, v in rows if t >= STOP*0.8]
    target = sum(tail)/len(tail)
    tolerance = max(abs(target)*0.01, 1e-3)
    last_bad = max((i for i,(t,v) in enumerate(rows)
                    if t >= EDGE and abs(v-target) > tolerance), default=None)
    if last_bad is None:
        return 0.0, target, tolerance
    next_index = last_bad+1
    if next_index >= len(rows):
        return None, target, tolerance
    return rows[next_index][0]-EDGE, target, tolerance


def write_svg(path: pathlib.Path, series, *, log_x=False, x_label="",
              y_label="", xlim=None, ylim=None) -> None:
    w,h,left,right,top,bottom = 960,540,90,30,45,75
    pts = [p for _, data in series for p in data]
    if not pts:
        return
    tx = lambda x: math.log10(x) if log_x else x
    xs,ys = [tx(x) for x,y in pts],[y for x,y in pts]
    xmin,xmax = (tx(xlim[0]),tx(xlim[1])) if xlim else (min(xs),max(xs))
    ymin,ymax = ylim if ylim else (min(ys),max(ys))
    if xmax == xmin: xmax=xmin+1
    if ymax == ymin: ymax=ymin+1
    X=lambda x:left+(tx(x)-xmin)/(xmax-xmin)*(w-left-right)
    Y=lambda y:h-bottom-(y-ymin)/(ymax-ymin)*(h-top-bottom)
    colors=("#2563eb","#dc2626","#059669","#9333ea","#d97706")
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
         '<rect width="100%" height="100%" fill="white"/>',
         f'<path d="M{left},{top} V{h-bottom} H{w-right}" fill="none" stroke="#111827" stroke-width="2"/>',
         f'<text x="{w/2}" y="25" text-anchor="middle" font-family="sans-serif" font-size="17">{path.stem.replace("-", " ").title()}</text>',
         f'<text x="{w/2}" y="{h-20}" text-anchor="middle" font-family="sans-serif" font-size="14">{x_label}</text>',
         f'<text transform="translate(22 {h/2}) rotate(-90)" text-anchor="middle" font-family="sans-serif" font-size="14">{y_label}</text>']
    for i,(label,data) in enumerate(series):
        coords=" ".join(f"{X(x):.2f},{Y(y):.2f}" for x,y in data)
        out.append(f'<polyline points="{coords}" fill="none" stroke="{colors[i%len(colors)]}" stroke-width="2"/>')
        out.append(f'<text x="{left+10}" y="{top+18+i*18}" fill="{colors[i%len(colors)]}" font-family="sans-serif" font-size="12">{label}</text>')
    out.append("</svg>")
    path.write_text("\n".join(out)+"\n",encoding="utf-8")


def average_sweep() -> list[dict]:
    rows=[]
    for (zl,zr),(corner,r100,r101) in itertools.product(SOURCE_Z_PAIRS,R_CORNERS):
        deck=average_deck(DECKS/f"average-l{zl:g}-r{zr:g}-{corner}.cir",zl,zr,r100,r101)
        execute(deck)
        measured=read_numeric(deck.with_suffix(".dat"))[-1][-1]
        expected=v_average(1.2,2.0,zl,zr,r100,r101)
        rows.append({"source_left_ohm":zl,"source_right_ohm":zr,
                     "r100_ohm":r100,"r101_ohm":r101,
                     "thevenin_ohm":r_thevenin(zl,zr,r100,r101),
                     "expected_average_v":expected,"simulated_average_v":measured,
                     "absolute_error_v":abs(measured-expected),
                     "deck":deck.name,"raw":deck.with_suffix(".dat").name})
    return rows


def ac_sweep() -> tuple[list[dict],list]:
    results,plots=[],[]
    for z,ron in itertools.product((0.0,100.0,1_000.0,10_000.0),RON_CORNERS):
        deck=ambient_ac_deck(DECKS/f"ambient-ac-z{z:g}-ron{ron:g}.cir",z,ron)
        execute(deck)
        raw=read_numeric(deck.with_suffix(".dat"))
        points=[(r[0],r[-1]) for r in raw if r[0]>0]
        mid=min(points,key=lambda p:abs(p[0]-100))[1]
        fc=ac_crossing(points,mid-3.0103)
        results.append({"hall_source_impedance_each_ohm":z,
                        "switch_ron_ohm":ron,
                        "ambient_thevenin_ohm":r_thevenin(z,z),
                        "gain_at_100hz_db":mid,"high_frequency_3db_hz":fc,
                        "deck":deck.name,"raw":deck.with_suffix(".dat").name})
        if z in (0.0,1_000.0,10_000.0) and ron==9.8:
            plots.append((f"Hall Z={z:g} ohm, Ron={ron:g} ohm",points))
    return results,plots


def headroom_sweep() -> list[dict]:
    results=[]
    for supply in SUPPLIES:
        vcm=supply/2
        for label,vhall in (("low_linear_output",HALL_MARGIN),
                            ("quiescent",vcm),
                            ("high_linear_output",supply-HALL_MARGIN)):
            deck=full_deck(DECKS/f"headroom-{supply:g}v-{label}.cir",
                           supply=supply,hall_l=vhall,hall_r=vhall,
                           zl=0,zr=0,ron=9.8,mode="ambient")
            execute(deck)
            values=op_result(deck.with_suffix(".dat"))
            diff=values["differential_v"]
            abs_ok=all(ABS_MIN<=values[k]<=supply for k in ("ain7p_v","ain7n_v"))
            fs_ok=abs(diff)<=VREF
            results.append({"supply_v":supply,"case":label,"hall_output_v":vhall,
                            "vcm_v":vcm,**values,
                            "absolute_input_range_ok":abs_ok,
                            "differential_full_scale_ok":fs_ok,
                            "differential_full_scale_margin_v":VREF-abs(diff),
                            "deck":deck.name,"raw":deck.with_suffix(".dat").name})
    return results


def transient_sweep() -> tuple[list[dict],list]:
    results,plots=[],[]
    names=("calibration_to_ambient","ambient_to_calibration",
           "witness_to_ambient","ambient_to_witness",
           "calibration_to_witness","witness_to_calibration")
    for name,ron in itertools.product(names,RON_CORNERS):
        deck=full_deck(DECKS/f"transient-{name}-ron{ron:g}.cir",
                       supply=3.3,hall_l=1.85,hall_r=1.85,
                       zl=1_000,zr=1_000,ron=ron,mode=name,transient=True)
        execute(deck)
        raw=read_numeric(deck.with_suffix(".dat"))
        values=[(r[0],r[-2]) for r in raw if len(r)>=5]
        elapsed,target,tol=settling(values)
        results.append({"transition":name,"switch_ron_ohm":ron,
                        "hall_source_impedance_each_ohm":1_000,
                        "final_differential_v":target,"settling_tolerance_v":tol,
                        "settling_after_control_edge_s":elapsed,
                        "settling_after_control_edge_ms":None if elapsed is None else elapsed*1e3,
                        "deck":deck.name,"raw":deck.with_suffix(".dat").name})
        if ron==9.8:
            plots.append((name,values))
    return results,plots


def write_csv(path: pathlib.Path, rows: list[dict]) -> None:
    with path.open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    OUT.mkdir(parents=True,exist_ok=True)
    DECKS.mkdir(parents=True,exist_ok=True)
    average=average_sweep()
    ac,ac_plot=ac_sweep()
    headroom=headroom_sweep()
    transients,transient_plot=transient_sweep()

    average_error=max(r["absolute_error_v"] for r in average)
    fc=[r["high_frequency_3db_hz"] for r in ac]
    valid_fc=[value for value in fc if value is not None]
    settle=[r["settling_after_control_edge_s"] for r in transients]
    valid_settle=[value for value in settle if value is not None]
    checks={
        "nominal_thevenin_is_5kohm":abs(r_thevenin(0,0)-5_000)<1e-9,
        "ngspice_average_matches_analytic_within_1uv":average_error<1e-6,
        "all_ac_cases_have_3db_corner":all(v is not None for v in fc),
        "ambient_ac_midband_path_is_connected":all(-1.0 < r["gain_at_100hz_db"] < 0.1 for r in ac),
        "ambient_ac_corner_is_in_expected_khz_band":all(500 < v < 10_000 for v in fc),
        "all_mux_transitions_settle":all(v is not None for v in settle),
        "all_absolute_ain_voltages_within_datasheet_range":all(r["absolute_input_range_ok"] for r in headroom),
        "hall_full_linear_output_range_exceeds_adc_fsr":all(not r["differential_full_scale_ok"] for r in headroom if r["case"]!="quiescent"),
        "quiescent_is_within_adc_fsr":all(r["differential_full_scale_ok"] for r in headroom if r["case"]=="quiescent"),
    }
    report={
      "status":"passed" if all(checks.values()) else "failed",
      "evidence_class":"simulation",
      "architecture":"nine DRV5055A2 sensors; seven independent string channels AIN0-AIN6; two outer sensors averaged for AIN7 ambient",
      "schematic_contract":{
        "R100_R101_ohm":RAVG,"tolerance_percent":0.1,
        "nominal_Thevenin_ohm":r_thevenin(0,0),
        "ambient_connector":"sensor-strip J1 pin 17",
        "U4":"AUX_SOURCE_SEL high=calibration, low=witness",
        "U6":"AUX_AMBIENT_SEL low=ambient, high=U4 output",
        "reset_default":"both selectors high, selecting calibration",
        "AIN7_network":{"R200_ohm":RSER,"R201_ohm":RSER,"R202_ohm":RBIAS,
                        "R203_ohm":RBIAS,"C200_f":CDIFF,
                        "ADS131M08_average_Zin_ohm":RADC}
      },
      "datasheet_basis":{
        "DRV5055":"TI SBAS640C Rev. C: 3.0-3.63 V supply; linear output 0.2 V to VCC-0.2 V; +/-1 mA output drive. A single Thevenin output resistance is not specified.",
        "ADS131M08":"TI SBAS950B Rev. B: gain-1 internal-reference FSR +/-1.2 V; absolute input range AGND-1.3 V to AVDD for gains 1/2/4; average differential input impedance 330 kohm at fMOD 4.096 MHz.",
        "TMUX1136":"TI SCDS402B Rev. B: Ron 3.7 ohm typical and 9.8 ohm maximum at 3.3 V over -40 C to +125 C."
      },
      "assumptions":[
        "Hall supply and ADS131M08 AVDD share the modeled 3.0/3.3/3.6 V rail; VCM is ideal rail/2.",
        "Hall source impedances 0, 100, 1k and 10k ohm are sensitivity scenarios, not measured or datasheet output-resistance values.",
        "The two Hall sources are independent DC sources; no magnetic correlation, ambient hum, noise or physical coupling is inferred.",
        "R100/R101 are swept at nominal and opposite +/-0.1% tolerance extremes. No TCR is assumed.",
        "Switch Ron uses TI typical and max values; switching parasitics and internal BBM are not modeled."
      ],
      "model_limits":[
        "No DRV5055 transistor/output-stage model; series resistance is sensitivity-only.",
        "TMUX1136 uses ideal complementary switches. Charge injection, leakage, off capacitance, feedthrough and internal BBM timing are omitted.",
        "OPA2320 calibration outputs and VCM_1V65 are ideal sources with only captured series resistors represented.",
        "ADS131M08 is its datasheet average 330 kohm differential load at gain 1. Sampling kickback, PGA nonlinearities, modulator and sinc3 state are not modeled.",
        "Transient settling is analog-network settling only, not an ADC frame-discard count or firmware guarantee.",
        "No Hall field exposure, sensor matching, noise, temperature drift or PCB parasitics have been measured."
      ],
      "checks":checks,
      "ambient_average":{"scenario_count":len(average),"max_simulation_analytic_error_v":average_error,
                         "thevenin_range_ohm":[min(r["thevenin_ohm"] for r in average),max(r["thevenin_ohm"] for r in average)],
                         "csv":"ambient-average-corners.csv","results":average},
      "ac_response":{"scenario_count":len(ac),"high_frequency_3db_range_hz":[min(valid_fc),max(valid_fc)] if valid_fc else None,
                     "results":ac,"plot":"ambient-frequency-response.svg"},
      "headroom":{"adc_differential_fsr_v":VREF,"adc_absolute_min_v":ABS_MIN,
                  "adc_absolute_max_is_avdd":True,"results":headroom,
                  "interpretation":"The Hall sensor full linear output range exceeds AIN7 gain-1 differential full scale around VCM. This is an electrical envelope, not evidence that the installed outer sensors reach those endpoints."},
      "switch_transients":{"scenario_count":len(transients),
                           "settling_range_s":[min(valid_settle),max(valid_settle)] if valid_settle else None,
                           "results":transients,"plot":"ambient-switch-settling.svg"}
    }
    (OUT/"ambient-summary.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    write_csv(OUT/"ambient-average-corners.csv",average)
    write_csv(OUT/"ambient-ac-corners.csv",ac)
    write_csv(OUT/"ambient-headroom.csv",headroom)
    write_csv(OUT/"ambient-transients.csv",transients)
    write_svg(OUT/"ambient-frequency-response.svg",ac_plot,log_x=True,
              x_label="Frequency (Hz)",y_label="Gain (dB)",
              xlim=(1,100_000),ylim=(-30,2))
    write_svg(OUT/"ambient-switch-settling.svg",transient_plot,
              x_label="Time (s)",y_label="AIN7 differential (V)",
              xlim=(0,STOP),ylim=(-0.1,0.8))
    print(json.dumps({"status":report["status"],"checks":checks,
                      "thevenin_range_ohm":report["ambient_average"]["thevenin_range_ohm"],
                      "ac_3db_hz":report["ac_response"]["high_frequency_3db_range_hz"],
                      "headroom_cases":len(headroom),"transient_cases":len(transients),
                      "settling_range_s":report["switch_transients"]["settling_range_s"]},indent=2))
    if report["status"]!="passed":
        raise SystemExit(1)


if __name__=="__main__":
    main()
