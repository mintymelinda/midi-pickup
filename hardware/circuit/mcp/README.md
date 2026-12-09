# Remote KiCad MCP service

This Compose deployment builds the KiCad MCP service from the repository-root
`Dockerfile` and exposes its stdio-only MCP interface as **Streamable HTTP**
using Supergateway.

- Compose file: repository root (`docker-compose.yml`)
- Environment template: repository root (`.env.example`)
- Dockerfile: repository root (`Dockerfile`)
- KiCad MCP Server: `mixelpixx/KiCAD-MCP-Server` tag `v2.10.0`
- Supergateway: `4.4.0`
- KiCad: 10.0 release PPA on Ubuntu 24.04
- MCP endpoint: `/mcp` on port `3333`

The service is headless. It provides the server's schematic authoring,
connectivity, netlist, ERC and export tools; it does not provide a remote KiCad
desktop/GUI session.

## Dedicated GitHub Actions runner

The circuit workflow runs on a dedicated self-hosted runner on this same Docker host. Register it with labels `self-hosted`, `linux`, `x64`, and `midi-pickup-kicad`. Use a dedicated runner account and work directory (example: `/opt/actions-runner/_work`), then set `RUNNER_WORKDIR` in the root `.env` file to that exact absolute path. Compose mounts that directory at the identical path inside the MCP container so absolute checkout paths passed to MCP tools resolve to the same files on both sides. Do not share this runner with untrusted repositories or workflows: the MCP container can access the mounted runner work tree.

Add these repository Actions secrets:

- `KICAD_MCP_URL`: HTTPS MCP endpoint including `/mcp`
- `KICAD_MCP_API_KEY`: bearer key matching `MCP_API_KEY`

The workflow checks out the PR head on this runner, connects to the remote MCP service over authenticated Streamable HTTP, and retains local KiCad CLI/ERC/netlist/export validation against the shared checkout. The pinned MCP source checkout remains for its SDK client dependency and upstream regression suite; schematic tools execute on the remote service.

## Start

Run these commands from the **repository root**:

```sh
cp .env.example .env
```

Edit `.env` and replace `MCP_API_KEY` with a unique secret. Generate one with:

```sh
openssl rand -hex 32
```

Then build and start:

```sh
docker compose up -d --build
docker compose logs -f
```

The root Compose file uses the repository root as its build context and reads
the root `.env` file automatically. The first build is large because it
installs KiCad 10 and its Python bindings. The service is restarted
automatically after host/container restarts.

## Reverse proxy

The Compose file publishes the service on **127.0.0.1:3333 only**. Configure
your HTTPS reverse proxy to forward the MCP path without rewriting it:

- Upstream: `http://127.0.0.1:3333`
- Public path: `/mcp`
- Upstream path: `/mcp`
- Forward the client's `Authorization` header unchanged.
- Preserve streaming responses and do not buffer or transform the MCP
  request/response body.
- Allow long-running requests; schematic exports and KiCad operations can
  take longer than ordinary web requests.

Supergateway requires the bearer token configured in root `.env` on every MCP
request. Configure your MCP client/connector to send:

```
Authorization: Bearer <the same MCP_API_KEY value>
```

Use HTTPS on the public side. Do not expose port 3333 directly to the Internet,
remove the API-key requirement, or publish it on `0.0.0.0`. Keep the token
out of Git, proxy logs, screenshots and issue reports.

## Connect the MCP client

After the reverse proxy is reachable over HTTPS, the MCP server URL is:

```
https://<your-hostname>/mcp
```

Choose Streamable HTTP and bearer-token authentication in the MCP client.
The endpoint is stateless and supports the standard Streamable HTTP handshake.

## Project files and write access

The container mounts only these host directories:

| Host path (relative to the repository root) | Container path | Access |
| --- | --- | --- |
| `hardware/circuit/kicad` | `/workspace/kicad` | Read/write |
| `hardware/circuit/artifacts` | `/workspace/artifacts` | Read/write |

When calling tools, use absolute paths under `/workspace/kicad`. For example:

`/workspace/kicad/midi-pickup-circuit.kicad_sch`

Generated review output can be written under `/workspace/artifacts`.
Do not open the same schematic for editing in the KiCad GUI while the MCP
server is changing it.

## Operations

Run from the repository root:

```sh
docker compose ps
docker compose logs --tail=200
docker compose restart
docker compose down
```

To rebuild after changing the pinned image dependencies:

```sh
docker compose build --no-cache
docker compose up -d
```

## Scope and safety

This is an authenticated remote code/design-editing endpoint. Anyone with the
bearer token can invoke the KiCad MCP tools against the mounted project and
can write or delete files in the mounted project/artifact directories. Share
the token only with the intended MCP client. Keep the reverse proxy access
restricted to that client/user and retain its access logs.

The upstream MCP server uses KiCad's Python SWIG API. The container includes
KiCad CLI and the matching Python bindings, but does not run a graphical
desktop. The MCP tool set and behavior are those of the pinned upstream
server, not a custom circuit-specific API.
