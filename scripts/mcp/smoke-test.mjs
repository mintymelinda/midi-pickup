import assert from "node:assert/strict";
import { mkdir, readdir, stat } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const mcpRoot = resolve(process.env.KICAD_MCP_SERVER_DIR ?? "");
if (!process.env.KICAD_MCP_SERVER_DIR) {
  throw new Error("KICAD_MCP_SERVER_DIR must point to the checked-out KiCad MCP server");
}

const artifactRoot = resolve(
  process.env.KICAD_MCP_ARTIFACT_DIR ?? join(tmpdir(), "midi-pickup-mcp-smoke"),
);
await mkdir(artifactRoot, { recursive: true });

const requireFromMcp = createRequire(join(mcpRoot, "package.json"));
const { Client } = requireFromMcp("@modelcontextprotocol/sdk/client/index.js");
const remoteUrl = process.env.KICAD_MCP_URL;
const apiKey = process.env.KICAD_MCP_API_KEY;
let transport;
if (remoteUrl) {
  if (!apiKey) throw new Error("KICAD_MCP_API_KEY is required with KICAD_MCP_URL");
  const { StreamableHTTPClientTransport } = requireFromMcp("@modelcontextprotocol/sdk/client/streamableHttp.js");
  transport = new StreamableHTTPClientTransport(new URL(remoteUrl), {
    requestInit: { headers: { Authorization: `Bearer ${apiKey}` } },
  });
} else {
  const { StdioClientTransport } = requireFromMcp("@modelcontextprotocol/sdk/client/stdio.js");
  transport = new StdioClientTransport({
    command: process.execPath,
    args: [join(mcpRoot, "dist", "index.js")],
    cwd: mcpRoot,
    env: { ...process.env, KICAD_MCP_LOG_LEVEL: "error", KICAD_SKIP_SYMBOL_WARMUP: "1" },
  });
}

const client = new Client({ name: "midi-pickup-ci", version: "1.0.0" });
let connected = false;

function toolText(result) {
  return (result.content ?? [])
    .filter((part) => part.type === "text")
    .map((part) => part.text)
    .join("\n");
}

async function callTool(name, args) {
  const result = await client.callTool({ name, arguments: args });
  const text = toolText(result);
  assert.notEqual(result.isError, true, `MCP tool ${name} failed:\n${text}`);
  assert.doesNotMatch(text, /^Failed:/m, `MCP tool ${name} reported failure:\n${text}`);
  return text;
}

try {
  await client.connect(transport);
  connected = true;

  const { tools } = await client.listTools();
  const available = new Set(tools.map((tool) => tool.name));
  const required = [
    "create_schematic",
    "run_erc",
    "generate_netlist",
    "export_schematic_svg",
    "check_schematic_legibility",
  ];
  for (const name of required) {
    assert(available.has(name), `Pinned KiCad MCP server is missing required tool: ${name}`);
  }

  const schematicPath = join(artifactRoot, "mcp-smoke.kicad_sch");
  const svgPath = join(artifactRoot, "mcp-smoke.svg");
  await callTool("create_schematic", {
    name: "MIDI Pickup MCP Smoke Test",
    path: schematicPath,
    paper: "A4",
  });

  const fileInfo = await stat(schematicPath);
  assert(fileInfo.size > 0, "MCP create_schematic did not create a non-empty schematic");

  const erc = await callTool("run_erc", { schematicPath });
  assert.match(erc, /ERC result:/, "MCP run_erc did not return an ERC result");

  const netlist = await callTool("generate_netlist", { schematicPath });
  assert.match(netlist, /Netlist for/, "MCP generate_netlist did not return a netlist");

  await callTool("export_schematic_svg", { schematicPath, outputPath: svgPath });
  assert((await stat(svgPath)).size > 0, "MCP export_schematic_svg did not create an SVG");

  const legibility = await callTool("check_schematic_legibility", { schematicPath });
  assert.match(legibility, /legibility problem\(s\)/i, "MCP legibility checker returned no summary");

  const generatedFiles = await readdir(artifactRoot);
  console.log("KiCad MCP server integration passed.");
  console.log(`Server: ${process.env.KICAD_MCP_SERVER_REF ?? "pinned checkout"}`);
  console.log(`Validated tools: ${required.join(", ")}`);
  console.log(`Artifacts: ${generatedFiles.join(", ")}`);
  console.log(`Schematic: ${schematicPath}`);
} finally {
  if (connected) {
    await client.close();
  } else {
    await transport.close().catch(() => undefined);
  }
}
