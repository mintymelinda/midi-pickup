#!/usr/bin/env python3
"""Causal 64/96/128 ms pitch-window and confidence tracker study."""
from __future__ import annotations
import json, time
from pathlib import Path
import numpy as np
from pitch_benchmark import GROUP_DELAY_S, SAMPLE_RATE, generate_fixture, _fixture_spec, _score_error_cents

WINDOWS = {"64ms": 2048, "96ms": 3072, "128ms": 4096}
HOP_SIZE = 256
LIMITS = {"low_b_median_abs_cents": 12.0, "low_b_p95_abs_cents": 20.0,
          "octave_error_rate": 0.001, "bend_median_abs_cents": 10.0,
          "bend_jitter_rms_cents": 5.0, "decision_latency_ms": 70.0}

def yin_confident(samples):
    x = np.asarray(samples, dtype=np.float64).copy()
    x -= np.mean(x)
    if len(x) < 8 or np.max(np.abs(x)) < 1e-7:
        return {"frequency_hz": None, "confidence": 0.0, "octave_corrected": False}
    x *= np.hanning(len(x)); n = len(x)
    lo, hi = max(2, SAMPLE_RATE // 1000), min(n // 2, SAMPLE_RATE // 45)
    size = 1 << (2*n - 1).bit_length()
    spec = np.fft.rfft(x, size)
    corr = np.fft.irfft(spec * np.conjugate(spec), size)[:n]
    prefix = np.r_[0.0, np.cumsum(x*x)]
    lags = np.arange(1, hi+1)
    diff = np.maximum(prefix[n-lags] + prefix[n] - prefix[lags] - 2*corr[lags], 0)
    cmndf = np.ones(hi+1); cmndf[1:] = diff*lags/np.maximum(np.cumsum(diff), 1e-20)
    section = cmndf[lo:hi+1]
    crossings = np.flatnonzero(section < 0.18)
    lag = lo + (int(crossings[0]) if len(crossings) else int(np.argmin(section)))
    while lag < hi and cmndf[lag+1] < cmndf[lag]: lag += 1
    raw = float(cmndf[lag]); corrected = False
    # If a doubled period has comparable YIN support, reject the octave-up candidate.
    if 2*lag <= hi and cmndf[2*lag] <= raw*1.20 + 0.015:
        # A doubled period is only a candidate. Compare harmonic salience at
        # both fundamentals so a naturally strong first harmonic is not
        # incorrectly shifted down an octave.
        fft_size = 8 * n
        magnitude = np.abs(np.fft.rfft(x, fft_size))
        bins_hz = np.fft.rfftfreq(fft_size, 1.0 / SAMPLE_RATE)
        def salience(frequency):
            harmonics = frequency * np.arange(1, 9)
            valid = harmonics < SAMPLE_RATE / 2
            values = np.interp(harmonics[valid], bins_hz, magnitude)
            weights = np.arange(1, len(values) + 1, dtype=float) ** -0.5
            return float(np.sum(values * weights))
        current_hz = SAMPLE_RATE / lag
        lower_hz = current_hz / 2.0
        if salience(lower_hz) > salience(current_hz) * 1.05:
            lag *= 2
            corrected = True
    if 0 < lag < hi:
        a,b,c = cmndf[lag-1:lag+2]; den = a-2*b+c
        offset = 0.5*(a-c)/den if abs(den)>1e-15 else 0.0
    else: offset = 0.0
    return {"frequency_hz": SAMPLE_RATE/(lag+offset),
            "confidence": float(np.clip(1.0-cmndf[lag],0,1)),
            "octave_corrected": corrected}

def _truth(track, t):
    i = np.clip(t*SAMPLE_RATE/128.0, 0, len(track)-1)
    return float(np.interp(i, np.arange(len(track)), track))

def _summary(errors):
    a = np.abs(np.asarray(errors, dtype=float))
    return {"median_abs_cents": float(np.median(a)) if len(a) else None,
            "p95_abs_cents": float(np.percentile(a,95)) if len(a) else None}

def run_study(output):
    specs = {s["id"]:s for s in _fixture_spec()}
    chosen = [specs[k] for k in ("low_b_fundamental","low_b_upper_harmonics","g_string_bend","high_e_vibrato")]
    fixtures = {s["id"]:generate_fixture(s) for s in chosen}
    windows = []
    for label, size in WINDOWS.items():
        low, bend, residual, octaves, count, confidences, timings = [], [], [], 0, 0, [], []
        for fid,(samples,meta) in fixtures.items():
            for ch in meta["active_channels"]:
                track = meta["ground_truth_frequency_tracks_hz_every_128_samples"][ch]
                dynamic = ("bend" in fid or "vibrato" in fid)
                ends = range(max(size, SAMPLE_RATE//3), min(len(samples),2*SAMPLE_RATE//3), HOP_SIZE) if dynamic else [SAMPLE_RATE//2+size//2]
                for end in ends:
                    start=end-size; frame=samples[start:end,ch]
                    tic=time.perf_counter_ns(); result=yin_confident(frame)
                    timings.append((time.perf_counter_ns()-tic)/1000)
                    confidences.append(result["confidence"])
                    expected=_truth(track,(start+(size-1)/2)/SAMPLE_RATE-GROUP_DELAY_S)
                    error=_score_error_cents(result["frequency_hz"],expected)
                    if error is None: continue
                    count+=1; octaves += abs(error)>=1150
                    if fid.startswith("low_b"): low.append(error)
                    if "bend" in fid: bend.append(error); residual.append(error)
        jitter=float(np.sqrt(np.mean((np.asarray(residual)-np.median(residual))**2))) if residual else None
        latency=size/SAMPLE_RATE*1000+GROUP_DELAY_S*1000
        low_s,bend_s=_summary(low),_summary(bend)
        passed=(low_s["median_abs_cents"] is not None and low_s["median_abs_cents"]<=LIMITS["low_b_median_abs_cents"]
          and low_s["p95_abs_cents"]<=LIMITS["low_b_p95_abs_cents"] and (octaves/count if count else 0)<=LIMITS["octave_error_rate"]
          and bend_s["median_abs_cents"] is not None and bend_s["median_abs_cents"]<=LIMITS["bend_median_abs_cents"]
          and jitter is not None and jitter<=LIMITS["bend_jitter_rms_cents"] and latency<=LIMITS["decision_latency_ms"])
        windows.append({"window":label,"window_samples":size,"window_duration_ms":size/SAMPLE_RATE*1000,
          "decision_latency_lower_bound_ms":latency,
          "window_center_age_at_decision_ms":(size-1)/(2*SAMPLE_RATE)*1000+GROUP_DELAY_S*1000,
          "low_b":low_s,"bend":bend_s,"bend_residual_jitter_rms_cents":jitter,
          "octave_error_rate":octaves/count if count else 0,
          "mean_confidence":float(np.mean(confidences)) if confidences else 0,
          "max_host_processing_us":max(timings,default=0),"acceptance_pass":bool(passed)})
    report={"status":"completed","evidence_class":"synthetic_test","sample_rate_hz":SAMPLE_RATE,
      "sample_period_us":1e6/SAMPLE_RATE,"adc_sinc3_group_delay_us":GROUP_DELAY_S*1e6,
      "hop_samples":HOP_SIZE,"hop_duration_ms":HOP_SIZE/SAMPLE_RATE*1000,
      "acceptance_thresholds":LIMITS,"selection_rule":"Select the shortest window passing every threshold; if none pass, no window is qualified.",
      "windows":windows,"limitations":["Synthetic signals only; no physical pickup validation.",
      "Host timings are not Teensy 4.1 execution measurements.",
      "Confidence is an uncalibrated CMNDF quality score, not a probability.",
      "Octave rejection is a heuristic requiring recorded-signal validation.",
      "Bend residual jitter is scored on deterministic synthetic trajectories.",
      "Latency includes full post-onset window plus ADC sinc3 delay; excludes onset confirmation, SPI/DRDY, scheduling and MIDI."]}
    output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(report,indent=2)+"\n")
    return report

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--report",type=Path,default=Path("artifacts/tracker-optimization.json"))
    a=p.parse_args(); r=run_study(a.report); print(json.dumps({"status":r["status"],"windows":r["windows"]},indent=2))
