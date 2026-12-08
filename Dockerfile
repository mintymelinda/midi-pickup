# Headless KiCad 10 + the exact MCP server version used by circuit CI.
FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
ARG KICAD_MCP_SERVER_REF=v2.10.0
ARG SUPERGATEWAY_VERSION=4.4.0

ENV TZ=Etc/UTC \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KICAD_MCP_LOG_LEVEL=info

# Add the same KiCad 10 release PPA used by the upstream project's integration
# workflow before installing KiCad CLI or its Python bindings.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git gnupg software-properties-common \
    && add-apt-repository --yes ppa:kicad/kicad-10.0-releases \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-pip \
      kicad kicad-cli kicad-symbols kicad-footprints kicad-templates \
      xvfb xauth \
    && KICAD_PYTHON_PACKAGES="$( (apt-cache search kicad; apt-cache search pcbnew) | \
      awk 'BEGIN { IGNORECASE = 1 } { name = $1; line = tolower($0); \
      if (name !~ /nightly/ && (line ~ /kicad/ || line ~ /pcbnew/) && line ~ /python/) print name }' | sort -u)" \
    && if [ -n "$KICAD_PYTHON_PACKAGES" ]; then \
      apt-get install -y --no-install-recommends $KICAD_PYTHON_PACKAGES; \
    fi \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/kicad-mcp

RUN git clone --depth 1 --branch "${KICAD_MCP_SERVER_REF}" \
      https://github.com/mixelpixx/KiCAD-MCP-Server.git /opt/kicad-mcp \
    && npm ci \
    && npm run build \
    && python3 -m venv --system-site-packages /opt/kicad-mcp/.venv \
    && /opt/kicad-mcp/.venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/kicad-mcp/.venv/bin/pip install --no-cache-dir -r requirements.txt \
    && npm install --global "supergateway@${SUPERGATEWAY_VERSION}" \
    && mkdir -p /workspace/kicad /workspace/artifacts /var/log/kicad-mcp

COPY hardware/circuit/mcp/docker-config.json /opt/kicad-mcp/config/docker-config.json
COPY hardware/circuit/mcp/entrypoint.sh /usr/local/bin/kicad-mcp-entrypoint
RUN chmod 0755 /usr/local/bin/kicad-mcp-entrypoint

WORKDIR /workspace
EXPOSE 3333
ENTRYPOINT ["/usr/local/bin/kicad-mcp-entrypoint"]
