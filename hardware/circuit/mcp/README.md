# NAS deployment: KiCad MCP + local GitHub Actions runner

The repository root contains a Docker Compose deployment for the complete
circuit automation stack:

- a headless KiCad 10 MCP service, exposed as authenticated Streamable HTTP;
- a repository-scoped GitHub Actions runner based on Ubuntu 24.04, with KiCad 10,
  Python bindings, Node 22, Java 21, and the pinned MCP workflow dependencies
  installed/cached by the existing workflow;
- a private Compose network between the runner and MCP service.

The runner registers with this repository using a GitHub fine-grained personal
access token. It uses the existing workflow label
`midi-pickup-kicad`; no host-installed runner or host work-directory mount is
needed. The runner uses persistent named volumes for its registration data and job
workspace. The workspace volume is mounted into both containers at the same
path, so the MCP process can open the exact checkout files that the workflow
is validating without exposing a host runner directory.

## One-command install/start

On the NAS, clone this repository and run from its root (the single setup/start command is):

```sh
bash ./deploy.sh
```

On first run, the script creates `.env`, generates `MCP_API_KEY`, and asks
for a GitHub fine-grained personal access token. The token needs **Administration:
read and write** access to this repository so the runner container can obtain
short-lived registration tokens and register/deregister itself. The token is
stored in the local, git-ignored `.env`; it is never committed.

Then the script builds and starts both services. The first image build takes
some time because it installs KiCad and the toolchain. Subsequent starts reuse
the built images and persistent volumes.

To inspect or stop the stack:

```sh
docker compose ps
docker compose logs -f runner
docker compose logs -f kicad-mcp
docker compose down
```

The runner is configured with the labels already used by
`.github/workflows/ci.yml`. The workflow reaches the MCP service at
`http://kicad-mcp:3333/mcp` over the private Compose network. It does not
need GitHub Actions secrets for the MCP URL or key.

## Reverse proxy

The MCP service is bound to host loopback at port `3333` by default. Configure
your NAS reverse proxy to forward HTTPS requests to
`http://127.0.0.1:3333/mcp`, preserving the `/mcp` path, the
`Authorization` header, and streaming responses. Do not expose port 3333
directly to the Internet.

The API key is generated into `.env` automatically. It is also passed only
to the runner container for its workflow's MCP client.

## Security notes

The runner does not mount the NAS Docker socket. The current workflow uses
JavaScript/composite actions and communicates with the MCP service over the
private Compose network. Keep this runner dedicated to this repository and do
not run untrusted fork code on it; the existing workflow excludes fork pull
requests from this runner.

The GitHub access token is a long-lived credential; use a fine-grained token
restricted to this repository and rotate it if exposed. Keep `.env` private.
