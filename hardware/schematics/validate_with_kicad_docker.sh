#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
SCHEMATIC="$ROOT_DIR/hardware/schematics/active-multipickup.kicad_sch"
OUTPUT_DIR="${1:-artifacts/active-schematic-kicad}"

case "$OUTPUT_DIR" in
  /*|..|../*|*/../*)
    echo "Output directory must be repository-relative and must not contain '..': $OUTPUT_DIR" >&2
    exit 2
    ;;
esac

if [[ ! -s "$SCHEMATIC" ]]; then
  echo "Active schematic not found or empty: $SCHEMATIC" >&2
  exit 2
fi

mkdir -p "$ROOT_DIR/$OUTPUT_DIR"
OUTPUT_CONTAINER_PATH="/workspace/$OUTPUT_DIR"

# The official kicad/kicad image is intended for kicad-cli automation.
# This runs ERC and exports SVG + KiCad XML netlist; it does not launch the GUI.
docker pull kicad/kicad:9.0

docker run --rm \
  --user "$(id -u):$(id -g)" \
  --env HOME=/tmp/kicad-home \
  --env XDG_CONFIG_HOME=/tmp/kicad-home/.config \
  --env OUTPUT_DIR="$OUTPUT_CONTAINER_PATH" \
  --entrypoint /bin/sh \
  --volume "$ROOT_DIR:/workspace" \
  --workdir /workspace/hardware/schematics \
  kicad/kicad:9.0 -eu -c '
    mkdir -p "$HOME" "$XDG_CONFIG_HOME" "$OUTPUT_DIR/svg"
    kicad-cli version
    kicad-cli sch erc \
      --format json --severity-all \
      --output "$OUTPUT_DIR/erc.json" \
      active-multipickup.kicad_sch
    kicad-cli sch export svg \
      --output "$OUTPUT_DIR/svg" --black-and-white \
      hardware/schematics/active-multipickup.kicad_sch
    kicad-cli sch export netlist \
      --format kicadxml --output "$OUTPUT_DIR/netlist.xml" \
      hardware/schematics/active-multipickup.kicad_sch
  '

test -s "$ROOT_DIR/$OUTPUT_DIR/erc.json"
test -s "$ROOT_DIR/$OUTPUT_DIR/netlist.xml"
if ! find "$ROOT_DIR/$OUTPUT_DIR/svg" -maxdepth 1 -type f -name '*.svg' -print -quit | grep -q .; then
  echo "KiCad did not emit a schematic SVG." >&2
  exit 1
fi

printf 'KiCad ERC report: %s/erc.json\n' "$OUTPUT_DIR"
printf 'KiCad schematic SVG: %s/svg/\n' "$OUTPUT_DIR"
printf 'KiCad XML netlist: %s/netlist.xml\n' "$OUTPUT_DIR"
