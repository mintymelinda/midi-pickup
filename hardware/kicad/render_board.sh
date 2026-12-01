#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(git rev-parse --show-toplevel)"
OUTPUT_DIR="${1:-artifacts/kicad-render}"

case "$OUTPUT_DIR" in
  /*|..|../*|*/../*)
    echo "Output directory must be a repository-relative path without '..': $OUTPUT_DIR" >&2
    exit 2
    ;;
esac

mkdir -p "$ROOT_DIR/$OUTPUT_DIR"

docker pull kicad/kicad:9.0
docker run --rm \
  --user "$(id -u):$(id -g)" \
  --env HOME=/tmp/kicad-home \
  --env XDG_CONFIG_HOME=/tmp/kicad-home/.config \
  --entrypoint /bin/sh \
  --volume "$ROOT_DIR:/workspace" \
  --workdir /workspace/hardware/kicad \
  kicad/kicad:9.0 -eu -c "
    kicad-cli version
    python3 generate_rev_a_breakaway_panel.py
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/controller-top.png \
      --width 2400 --height 1600 \
      --side top --quality high --preset follow_pcb_editor \
      --background opaque \
      rev-a-controller.kicad_pcb
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/controller-isometric.png \
      --width 2400 --height 1600 \
      --side top --quality high --preset follow_pcb_editor \
      --background opaque --floor --perspective \
      --rotate '-45,0,45' \
      rev-a-controller.kicad_pcb
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/sensor-strip-top.png \
      --width 2400 --height 1600 \
      --side top --quality high --preset follow_pcb_editor \
      --background opaque \
      rev-a-sensor-strip.kicad_pcb
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/sensor-strip-isometric.png \
      --width 2400 --height 1600 \
      --side top --quality high --preset follow_pcb_editor \
      --background opaque --floor --perspective \
      --rotate '-45,0,45' \
      rev-a-sensor-strip.kicad_pcb

    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/ads9308-study-top.png \
      --width 2400 --height 1600 \
      --side top --quality high --preset follow_pcb_editor \
      --background opaque \
      ads9308v8i-sensor-acquisition-study.kicad_pcb
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/ads9308-study-bottom.png \
      --width 2400 --height 1600 \
      --side bottom --quality high --preset follow_pcb_editor \
      --background opaque \
      ads9308v8i-sensor-acquisition-study.kicad_pcb
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/ads9308-study-bottom-isometric.png \
      --width 2400 --height 1600 \
      --side bottom --quality high --preset follow_pcb_editor \
      --background opaque --floor --perspective \
      --rotate '-45,0,45' \
      ads9308v8i-sensor-acquisition-study.kicad_pcb

    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/rev-a-breakaway-panel-top.png \
      --width 2400 --height 1600 \
      --side top --quality high --preset follow_pcb_editor \
      --background opaque rev-a.kicad_pcb
    kicad-cli pcb render \
      --output /workspace/$OUTPUT_DIR/rev-a-breakaway-panel-bottom.png \
      --width 2400 --height 1600 \
      --side bottom --quality high --preset follow_pcb_editor \
      --background opaque rev-a.kicad_pcb
  "

test -s "$ROOT_DIR/$OUTPUT_DIR/controller-top.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/controller-isometric.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/sensor-strip-top.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/sensor-strip-isometric.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/ads9308-study-top.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/ads9308-study-bottom.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/ads9308-study-bottom-isometric.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/rev-a-breakaway-panel-top.png"
test -s "$ROOT_DIR/$OUTPUT_DIR/rev-a-breakaway-panel-bottom.png"
printf 'KiCad controller, sensor-strip, and ADS9308 study renders written to %s\n' "$ROOT_DIR/$OUTPUT_DIR"
