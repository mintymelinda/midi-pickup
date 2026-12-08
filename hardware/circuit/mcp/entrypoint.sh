#!/usr/bin/env bash
set -euo pipefail

# Debian's KiCad SWIG module is installed outside the virtual environment.
# Locate it at container start so the Python bridge imports the same pcbnew
# bindings as the installed KiCad CLI.
PCBNEW_FILE="$(find /usr -type f \( -name 'pcbnew.py' -o -name '_pcbnew*.so' \) -print -quit 2>/dev/null || true)"
if [[ -z "${PCBNEW_FILE}" ]]; then
  echo "KiCad pcbnew Python bindings were not found in the image." >&2
  exit 1
fi
PCBNEW_DIR="$(dirname "${PCBNEW_FILE}")"
if [[ "$(basename "${PCBNEW_DIR}")" == "pcbnew" ]]; then
  PCBNEW_DIR="$(dirname "${PCBNEW_DIR}")"
fi
export PYTHONPATH="${PCBNEW_DIR}${PYTHONPATH:+:${PYTHONPATH}}"

# Fail early with a useful diagnostic instead of waiting for the first tool call.
 /opt/kicad-mcp/.venv/bin/python -c 'import pcbnew; print("KiCad Python:", pcbnew.GetBuildVersion())'

exec supergateway \
  --stdio "node /opt/kicad-mcp/dist/index.js --config /opt/kicad-mcp/config/docker-config.json" \
  --outputTransport streamableHttp \
  --streamableHttpPath /mcp \
  --host 0.0.0.0 \
  --port 3333 \
  --apiKey "${SUPERGATEWAY_API_KEY}" \
  --logLevel info
