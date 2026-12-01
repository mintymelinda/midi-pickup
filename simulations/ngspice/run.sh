#!/bin/sh
set -eu

mkdir -p artifacts/ngspice/plots
ngspice --version > artifacts/ngspice/ngspice-version.txt 2>&1

ngspice -b -o artifacts/ngspice/input-channel.log simulations/ngspice/input-channel.cir
ngspice -b -o artifacts/ngspice/vcm-startup.log simulations/ngspice/vcm-startup.cir

python3 simulations/ngspice/ads131m08/run_ads131m08.py
python3 simulations/ngspice/ads131m08/run_ads131m08_filter.py
python3 -m unittest discover -s simulations/ngspice/ads9324 -p 'test_*.py' -v
python3 simulations/ngspice/ads9324/run_ads9324.py
python3 -m unittest discover -s simulations/ngspice/opa320 -p 'test_*.py' -v
python3 -m unittest discover -s simulations/ngspice/channel8 -p 'test_*.py' -v
python3 simulations/ngspice/channel8/run_channel8.py
python3 simulations/ngspice/channel8/run_ambient_study.py
python3 simulations/ngspice/channel8/run_parasitic_study.py

python3 simulations/ngspice/check_results.py \
  --input-ac artifacts/ngspice/input-channel-ac.dat \
  --vcm-transient artifacts/ngspice/vcm-startup.dat \
  --report artifacts/ngspice/simulation-summary.json \
  --plot-dir artifacts/ngspice/plots

test -s artifacts/ngspice/input-channel.log
test -s artifacts/ngspice/vcm-startup.log
test -s artifacts/ngspice/ngspice-version.txt
test -s artifacts/ngspice/input-channel-ac.dat
test -s artifacts/ngspice/vcm-startup.dat
test -s artifacts/ngspice/simulation-summary.json
test -s artifacts/ngspice/plots/input-channel-response.svg
test -s artifacts/ngspice/plots/vcm-startup.svg

test -s artifacts/ngspice/ads131m08/summary.json
test -s artifacts/ngspice/ads9324/summary.json
test -s artifacts/ngspice/ads9324/input-network-ac.dat
test -s artifacts/ngspice/ads131m08/high_resolution-ac.dat
test -s artifacts/ngspice/ads131m08/low_power-ac.dat
test -s artifacts/ngspice/ads131m08/very_low_power-ac.dat
test -s artifacts/ads131m08-digital-filter/summary.json
test -s artifacts/ads131m08-digital-filter/frequency-response.csv

test -s artifacts/ngspice/channel8/summary.json
test -s artifacts/ngspice/channel8/corner-summary.csv
test -s artifacts/ngspice/channel8/calibration-ac.dat
test -s artifacts/ngspice/channel8/witness-ac.dat
test -s artifacts/ngspice/channel8/source-switch-transient.dat
test -s artifacts/ngspice/channel8/parasitic-summary.json
test -s artifacts/ngspice/channel8/parasitic-corners.csv
test -s artifacts/ngspice/channel8/ambient/ambient-summary.json
test -s artifacts/ngspice/channel8/ambient/ambient-average-corners.csv
test -s artifacts/ngspice/channel8/ambient/ambient-ac-corners.csv
test -s artifacts/ngspice/channel8/ambient/ambient-headroom.csv
test -s artifacts/ngspice/channel8/ambient/ambient-transients.csv
test -s artifacts/ngspice/channel8/ambient/ambient-frequency-response.svg
test -s artifacts/ngspice/channel8/ambient/ambient-switch-settling.svg
