import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, stat } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const serverDir = process.env.KICAD_MCP_SERVER_DIR;
assert.ok(serverDir, "KICAD_MCP_SERVER_DIR must point to the checked-out KiCad MCP Server");

const { Client } = await import(
  pathToFileURL(path.join(serverDir, "node_modules/@modelcontextprotocol/sdk/client/index.js"))
);
const { StdioClientTransport } = await import(
  pathToFileURL(path.join(serverDir, "node_modules/@modelcontextprotocol/sdk/client/stdio.js"))
);

const transport = new StdioClientTransport({
  command: process.execPath,
  args: [path.join(serverDir, "dist/index.js")],
  env: process.env,
  stderr: "pipe",
});
const client = new Client(
  { name: "midi-pickup-ci", version: "1.0.0" },
  { capabilities: {} },
);

let scratch;
try {
  await client.connect(transport);
  const { tools } = await client.listTools();
  const names = new Set(tools.map((tool) => tool.name));
  const required = [
    "create_project",
    "create_symbol",
    "register_symbol_library",
    "batch_add_components",
    "batch_connect",
    "add_schematic_wire",
    "get_schematic_pin_locations",
    "run_erc",
    "generate_netlist",
    "check_schematic_legibility",
    "export_schematic_svg",
  ];
  for (const name of required) {
    assert.ok(names.has(name), `KiCad MCP Server is missing required tool: ${name}`);
  }

  scratch = await mkdtemp(path.join(os.tmpdir(), "midi-pickup-mcp-"));
  const created = await client.callTool({
    name: "create_project",
    arguments: { path: scratch, name: "mcp-smoke", paper: "A4" },
  });
  assert.equal(created.isError, false, JSON.stringify(created.content));
  const payload = JSON.parse(created.content.find((part) => part.type === "text").text);
  assert.equal(payload.success, true, payload.message || JSON.stringify(payload));

  const schematicPath = payload.project.schematicPath;
  await stat(schematicPath);

  const erc = await client.callTool({
    name: "run_erc",
    arguments: { schematicPath },
  });
  assert.equal(erc.isError, false, JSON.stringify(erc.content));
  const ercText = erc.content.map((part) => part.text || "").join("\n");
  assert.match(ercText, /ERC result:/, ercText);
  assert.match(ercText, /Errors:\s+0\b/, ercText);

  const viewPath = path.join(scratch, "mcp-smoke.svg");
  const svg = await client.callTool({
    name: "export_schematic_svg",
    arguments: { schematicPath, outputPath: viewPath },
  });
  assert.equal(svg.isError, false, JSON.stringify(svg.content));
  await stat(viewPath);
  const svgText = await readFile(viewPath, "utf8");
  assert.match(svgText, /<svg/i);

  const legibility = await client.callTool({
    name: "check_schematic_legibility",
    arguments: { schematicPath },
  });
  assert.equal(legibility.isError, false, JSON.stringify(legibility.content));
  const legibilityText = legibility.content.map((part) => part.text || "").join("\n");
  assert.match(legibilityText, /0 legibility problem\(s\)/, legibilityText);

  console.log("KiCad MCP smoke test passed.");
  console.log(`Available tools: ${tools.length}`);
  console.log(`Project creation, full-hierarchy ERC, SVG export and legibility check passed: ${schematicPath}`);
} finally {
  await client.close().catch(() => {});
  if (scratch) await rm(scratch, { recursive: true, force: true });
}
