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

# Use the official rolling stable KiCad 10 image. The 10.0 tag tracks the
# newest stable 10.0.x patch release; avoid nightly and release-candidate builds.
# This image is intended for kicad-cli automation, not GUI use.
KICAD_IMAGE="kicad/kicad:10.0"
docker pull "$KICAD_IMAGE"

docker run --rm \
  --user "$(id -u):$(id -g)" \
  --env HOME=/tmp/kicad-home \
  --env XDG_CONFIG_HOME=/tmp/kicad-home/.config \
  --env OUTPUT_DIR="$OUTPUT_CONTAINER_PATH" \
  --entrypoint /bin/sh \
  --volume "$ROOT_DIR:/workspace" \
  --workdir /workspace/hardware/schematics \
  "$KICAD_IMAGE" -eu -c '
    mkdir -p "$HOME" "$XDG_CONFIG_HOME" "$OUTPUT_DIR/svg"
    kicad-cli version
    kicad-cli sch erc \
      --format json --severity-all \
      --output "$OUTPUT_DIR/erc.json" \
      active-multipickup.kicad_sch
    kicad-cli sch export svg \
      --output "$OUTPUT_DIR/svg" --black-and-white \
      active-multipickup.kicad_sch
    kicad-cli sch export netlist \
      --format kicadxml --output "$OUTPUT_DIR/netlist.xml" \
      active-multipickup.kicad_sch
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
