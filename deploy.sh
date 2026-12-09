#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required. Install/enable Docker on the NAS, then rerun ./deploy.sh." >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose v2 is required. Enable the Compose plugin, then rerun ./deploy.sh." >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
fi

read_env() {
  local key="$1"
  sed -n "s/^\${key}=//p" .env | tail -n 1
}
write_env() {
  local key="$1" value="$2"
  if grep -q "^\${key}=" .env; then
    sed -i "s|^\${key}=.*|\${key}=\${value}|" .env
  else
    printf '%s=%s\n' "$key" "$value" >> .env
  fi
}

api_key="$(read_env MCP_API_KEY)"
if [[ -z "$api_key" || "$api_key" == "replace-with-a-long-random-secret" ]]; then
  if ! command -v openssl >/dev/null 2>&1; then
    echo "openssl is required to generate the MCP API key." >&2
    exit 1
  fi
  api_key="$(openssl rand -hex 32)"
  write_env MCP_API_KEY "$api_key"
fi

access_token="$(read_env GITHUB_ACCESS_TOKEN)"
if [[ -z "$access_token" || "$access_token" == "replace-with-github-token" ]]; then
  echo "A GitHub fine-grained token is required to register this repository runner."
  echo "Grant it access to mintymelinda/midi-pickup with Repository permissions:"
  echo "  Administration: Read and write"
  read -r -s -p "GitHub token: " access_token
  echo
  if [[ -z "$access_token" ]]; then
    echo "No GitHub token supplied; nothing was started." >&2
    exit 1
  fi
  write_env GITHUB_ACCESS_TOKEN "$access_token"
fi

chmod 600 .env
unset access_token
echo "Building and starting the KiCad MCP service and repository Actions runner..."
docker compose up -d --build
echo
docker compose ps
echo
echo "Runner logs: docker compose logs -f runner"
echo "MCP logs:    docker compose logs -f kicad-mcp"
