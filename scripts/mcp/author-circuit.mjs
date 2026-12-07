import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { basename, join, resolve } from "node:path";

const mcpRoot = resolve(process.env.KICAD_MCP_SERVER_DIR ?? "");
if (!process.env.KICAD_MCP_SERVER_DIR) {
  throw new Error("KICAD_MCP_SERVER_DIR must point to the pinned KiCad MCP checkout");
}

const root = process.cwd();
const projectDir = join(root, "hardware", "circuit", "kicad");
const projectName = "midi-pickup-circuit";
const projectFile = join(projectDir, projectName + ".kicad_pro");
const rootSchematic = join(projectDir, projectName + ".kicad_sch");
const symbolLibrary = join(projectDir, "midi_pickup_symbols.kicad_sym");
const authoringMarker = join(projectDir, ".mcp-authoring-complete");
const artifactDir = resolve(
  process.env.KICAD_MCP_ARTIFACT_DIR ?? join(root, "artifacts", "mcp-circuit"),
);
await mkdir(projectDir, { recursive: true });
await mkdir(artifactDir, { recursive: true });

const requireFromMcp = createRequire(join(mcpRoot, "package.json"));
const { Client } = requireFromMcp("@modelcontextprotocol/sdk/client/index.js");
const { StdioClientTransport } = requireFromMcp("@modelcontextprotocol/sdk/client/stdio.js");
const transport = new StdioClientTransport({
  command: process.execPath,
  args: [join(mcpRoot, "dist", "index.js")],
  cwd: mcpRoot,
  env: {
    ...process.env,
    KICAD_MCP_LOG_LEVEL: "error",
    KICAD_SKIP_SYMBOL_WARMUP: "1",
  },
});
const client = new Client({ name: "midi-pickup-circuit-author", version: "1.0.0" });
let connected = false;

function textOf(result) {
  return (result.content ?? [])
    .filter((part) => part.type === "text")
    .map((part) => part.text)
    .join("\n");
}

async function call(name, args) {
  const result = await client.callTool({ name, arguments: args });
  const text = textOf(result);
  if (result.isError) throw new Error("MCP " + name + " failed:\n" + text);
  if (/^Failed:/m.test(text)) throw new Error("MCP " + name + " failed:\n" + text);
  return text;
}

async function callJson(name, args) {
  const text = await call(name, args);
  try {
    return JSON.parse(text);
  } catch {
    throw new Error("MCP " + name + " did not return JSON:\n" + text);
  }
}

function pin(name, number, type, x, y, angle) {
  return {
    name,
    number: String(number),
    type,
    at: { x, y, angle },
    length: 2.54,
  };
}

function rect(x1, y1, x2, y2) {
  return { x1, y1, x2, y2, width: 0.254, fill: "background" };
}

async function createCustomSymbol(definition) {
  const result = await callJson("create_symbol", {
    libraryPath: symbolLibrary,
    referencePrefix: definition.referencePrefix,
    name: definition.name,
    description: definition.description,
    keywords: definition.keywords,
    datasheet: definition.datasheet ?? "~",
    pins: definition.pins,
    rectangles: [rect(
      definition.body.x1,
      definition.body.y1,
      definition.body.x2,
      definition.body.y2,
    )],
  });
  if (result.success !== true) {
    throw new Error("Could not create " + definition.name + ": " + JSON.stringify(result));
  }

  // KiCad 10 adds this default to every embedded schematic symbol. The MCP
  // create_symbol tool omits it from the .kicad_sym definition, which makes
  // ERC report lib_symbol_mismatch for every custom symbol. Keep the project
  // library consistent with the symbol copies KiCad embeds during placement.
  const libraryText = await readFile(symbolLibrary, "utf8");
  const symbolHeader = '(symbol "' + definition.name + '"';
  const symbolStart = libraryText.indexOf(symbolHeader);
  if (symbolStart < 0 || libraryText.indexOf(symbolHeader, symbolStart + 1) >= 0) {
    throw new Error("Could not uniquely locate symbol in project library: " + definition.name);
  }
  const headerEnd = libraryText.indexOf("\n", symbolStart);
  if (headerEnd < 0) {
    throw new Error("Malformed symbol header in project library: " + definition.name);
  }
  const insertAt = headerEnd + 1;
  const afterHeader = libraryText.slice(insertAt).trimStart();
  if (!afterHeader.startsWith("(pin_names")) {
    const withPinNameDefaults =
      libraryText.slice(0, insertAt) +
      "    (pin_names (offset 1.016) (hide yes))\n" +
      libraryText.slice(insertAt);
    await writeFile(symbolLibrary, withPinNameDefaults, "utf8");
  }
}

function parsePinLocations(text) {
  const pins = {};
  const expression = /Pin\s+([^\s]+)\s+\(([^)]*)\):\s*x=([-0-9.]+),\s*y=([-0-9.]+)/g;
  let match;
  while ((match = expression.exec(text)) !== null) {
    pins[match[1]] = {
      name: match[2],
      x: Number(match[3]),
      y: Number(match[4]),
    };
  }
  if (Object.keys(pins).length === 0) {
    throw new Error("Could not parse MCP pin-location response:\n" + text);
  }
  return pins;
}

async function getPins(schematicPath, reference) {
  const response = await call("get_schematic_pin_locations", {
    schematicPath,
    reference,
  });
  return parsePinLocations(response);
}

function point(pinLocation) {
  return [pinLocation.x, pinLocation.y];
}

async function wire(schematicPath, points, snapToPins = true) {
  const waypoints = points.map((p) => [Number(p[0]), Number(p[1])]);
  assert(waypoints.length >= 2, "A schematic wire requires two or more waypoints");
  await call("add_schematic_wire", {
    schematicPath,
    waypoints,
    snapToPins,
    snapTolerance: 1.0,
  });
}

async function wireOrthogonal(schematicPath, start, end, offsetX = 0) {
  const a = point(start);
  const b = point(end);
  const x = a[0] + offsetX;
  const waypoints = [a, [x, a[1]], [x, b[1]], b].filter((p, i, all) =>
    i === 0 || p[0] !== all[i - 1][0] || p[1] !== all[i - 1][1],
  );
  await wire(schematicPath, waypoints, true);
}

async function wireVerticalFirst(schematicPath, start, end) {
  const a = point(start);
  const b = point(end);
  const waypoints = [a, [a[0], b[1]], b].filter((p, i, all) =>
    i === 0 || p[0] !== all[i - 1][0] || p[1] !== all[i - 1][1],
  );
  await wire(schematicPath, waypoints, true);
}

function pinNumberByName(pins, name) {
  const match = Object.entries(pins).find(([, value]) => value.name === name);
  if (!match) throw new Error("Could not find symbol pin named " + name);
  return match[0];
}

function pinAtLeft(pins) {
  return Object.entries(pins).sort((a, b) => a[1].x - b[1].x)[0][0];
}
function pinAtRight(pins) {
  return Object.entries(pins).sort((a, b) => b[1].x - a[1].x)[0][0];
}
function pinAtTop(pins) {
  return Object.entries(pins).sort((a, b) => a[1].y - b[1].y)[0][0];
}
function pinAtBottom(pins) {
  return Object.entries(pins).sort((a, b) => b[1].y - a[1].y)[0][0];
}

async function addComponents(schematicPath, components) {
  const response = await call("batch_add_components", {
    schematicPath,
    components,
  });
  console.log("Placed " + components.length + " components on " + basename(schematicPath));
  return response;
}

async function globalLabels(schematicPath, connections, stubLength = 2.54) {
  await call("batch_connect", {
    schematicPath,
    connections,
    labelType: "global_label",
    stubLength,
  });
}

async function note(schematicPath, text, x, y, options = {}) {
  await call("add_schematic_text", {
    schematicPath,
    text,
    position: { x, y },
    fontSize: options.fontSize ?? 1.0,
    bold: options.bold ?? false,
    justify: "left",
  });
}

async function addPowerFlag(schematicPath, x, y, netName) {
  const response = await call("add_schematic_component", {
    schematicPath,
    symbol: "power:PWR_FLAG",
    value: "PWR_FLAG",
    position: { x, y },
  });
  const found = response.match(/added\s+(#FLG[0-9?]+)/i);
  if (!found) {
    throw new Error("Could not resolve generated PWR_FLAG reference: " + response);
  }
  await globalLabels(schematicPath, {
    [found[1]]: { "1": netName },
  });
}

async function buildProject() {
  const created = await callJson("create_project", {
    path: projectDir,
    name: projectName,
    paper: "A3",
  });
  if (created.success !== true) {
    throw new Error("MCP could not create the KiCad project: " + JSON.stringify(created));
  }

  const sheets = [
    {
      name: "Power and USB-C",
      file: "power-usb.kicad_sch",
      position: { x: 25.4, y: 25.4 },
      size: { width: 170.18, height: 111.76 },
    },
    {
      name: "Nine Hall Sensors and AFE",
      file: "hall-sensors.kicad_sch",
      position: { x: 223.52, y: 25.4 },
      size: { width: 170.18, height: 111.76 },
    },
    {
      name: "ADS9324 ADC",
      file: "ads9324.kicad_sch",
      position: { x: 25.4, y: 158.75 },
      size: { width: 170.18, height: 111.76 },
    },
    {
      name: "Teensy 4.0 Controller",
      file: "teensy40.kicad_sch",
      position: { x: 223.52, y: 158.75 },
      size: { width: 170.18, height: 111.76 },
    },
  ];

  for (const sheet of sheets) {
    await call("create_hierarchical_subsheet", {
      parentSchematicPath: rootSchematic,
      subsheetPath: join(projectDir, sheet.file),
      sheetName: sheet.name,
      position: sheet.position,
      size: sheet.size,
      metadata: {
        "Design stage": "Electrical schematic baseline",
        "PCB status": "Not in scope",
      },
    });
    await call("set_schematic_paper", {
      schematicPath: join(projectDir, sheet.file),
      paper: "A3",
      portrait: true,
    });
  }

  await call("set_schematic_paper", {
    schematicPath: rootSchematic,
    paper: "A3",
    portrait: false,
  });
  await note(
    rootSchematic,
    "MIDI PICKUP  |  SYSTEM OVERVIEW",
    35.56,
    15.24,
    { fontSize: 2.0, bold: true },
  );
  await note(
    rootSchematic,
    "Seven-string Hall observation array  ->  passive two-pole AFE  ->  ADS9324 simultaneous ADC  ->  Teensy 4.0 USB-MIDI controller",
    35.56,
    283.21,
    { fontSize: 1.35, bold: true },
  );
  await note(
    rootSchematic,
    "Electrical baseline only. Firmware protocol compatibility, module pin mapping, power budget, and timing remain review/measurement items. No PCB or manufacturing files are in scope.",
    35.56,
    278.13,
    { fontSize: 1.0 },
  );

  // Put useful signal-flow summaries INSIDE the root sheet frames. The
  // hierarchical sheet names alone leave four huge empty boxes and do not
  // communicate how the subsystems fit together.
  await note(rootSchematic, "INPUT POWER TREE", 40.64, 53.34, { fontSize: 1.6, bold: true });
  await note(rootSchematic, "USB-C sink only | 5 V nominal | CC1 and CC2 each use 5.1 kOhm Rd", 40.64, 72.39, { fontSize: 1.2 });
  await note(rootSchematic, "VBUS -> PTC -> +5V_SYS; ferrite branches feed +5V_SENSOR and +5V_ADC", 40.64, 87.63, { fontSize: 1.2 });
  await note(rootSchematic, "+5V_ADC -> TPS7A20 -> +1V8_ADC; Teensy 3.3 V supplies ADC I/O", 40.64, 102.87, { fontSize: 1.2 });
  await note(rootSchematic, "USB D+/D- pass through the low-capacitance ESD clamp to the Teensy", 40.64, 118.11, { fontSize: 1.2 });

  await note(rootSchematic, "NINE-SENSOR HALL ARRAY", 238.76, 53.34, { fontSize: 1.6, bold: true });
  await note(rootSchematic, "9x DRV5055A3 | AIN1-AIN7 strings, AIN8-AIN9 outer references", 238.76, 72.39, { fontSize: 1.2 });
  await note(rootSchematic, "Each output: 680R series -> 3.3nF shunt -> 680R series -> AINxP", 238.76, 87.63, { fontSize: 1.2 });
  await note(rootSchematic, "Both filter capacitors shunt to GND; AINxM returns through 1.47k", 238.76, 102.87, { fontSize: 1.2 });
  await note(rootSchematic, "100nF local VCC bypass per sensor; AIN10 monitors +5V_SENSOR", 238.76, 118.11, { fontSize: 1.2 });

  await note(rootSchematic, "ADS9324 SIMULTANEOUS ADC", 40.64, 186.69, { fontSize: 1.6, bold: true });
  await note(rootSchematic, "16-channel SAR | AIN1-AIN10 connected to the sensor/monitor signals", 40.64, 205.74, { fontSize: 1.2 });
  await note(rootSchematic, "AVDD_5V, AVDD_1V8 and IOVDD have local bypass and bulk capacitors", 40.64, 220.98, { fontSize: 1.2 });
  await note(rootSchematic, "Internal 4.096 V reference | REFIO 4.7uF | REFCAPA/B 1uF", 40.64, 236.22, { fontSize: 1.2 });
  await note(rootSchematic, "Two-lane D7:D6 output plus SPI configuration, CONVST, DRDY and RESET", 40.64, 251.46, { fontSize: 1.2 });

  await note(rootSchematic, "TEENSY 4.0 USB-MIDI CONTROLLER", 238.76, 186.69, { fontSize: 1.6, bold: true });
  await note(rootSchematic, "Functional interface only; not a complete module pinout or PCB footprint", 238.76, 205.74, { fontSize: 1.2 });
  await note(rootSchematic, "SPI control: CS=10 / MOSI=11 / SCLK=13", 238.76, 220.98, { fontSize: 1.2 });
  await note(rootSchematic, "FlexIO capture: D7=GPIO2 / D6=GPIO3 / SCLK sense=GPIO5", 238.76, 236.22, { fontSize: 1.2 });
  await note(rootSchematic, "GPIO6=CONVST / GPIO7=DRDY / GPIO8=RESET | USB D+/D-", 238.76, 251.46, { fontSize: 1.2 });

  const sensorPins = [
    pin("VCC", 1, "power_in", -7.62, 2.54, 0),
    pin("OUT", 2, "output", 7.62, 0, 180),
    pin("GND", 3, "power_in", -7.62, -2.54, 0),
  ];

  const usbPins = [
    pin("VBUS", "A4/A9/B4/B9", "power_out", -8.89, 5.08, 0),
    pin("GND", "A1/A12/B1/B12", "power_in", -8.89, -5.08, 0),
    pin("CC1", "A5", "input", 8.89, 5.08, 180),
    pin("CC2", "B5", "input", 8.89, 2.54, 180),
    pin("D+", "A6/B6", "bidirectional", 8.89, 0, 180),
    pin("D-", "A7/B7", "bidirectional", 8.89, -2.54, 180),
    pin("SHIELD", "S1", "passive", 8.89, -5.08, 180),
  ];

  const ldoPins = [
    pin("IN", 1, "input", -7.62, 5.08, 0),
    pin("GND", 2, "power_in", -7.62, 0, 0),
    pin("EN", 3, "input", -7.62, -5.08, 0),
    pin("N/C", 4, "no_connect", 7.62, -5.08, 180),
    pin("OUT", 5, "power_out", 7.62, 5.08, 180),
  ];

  const fusePins = [
    pin("1", 1, "passive", -7.62, 0, 0),
    pin("2", 2, "passive", 7.62, 0, 180),
  ];
  const usbEsdPins = [
    pin("D+", 1, "bidirectional", -7.62, 2.54, 0),
    pin("D-", 2, "bidirectional", -7.62, -2.54, 0),
    pin("GND", 3, "power_in", 7.62, 0, 180),
  ];

  const beadPins = [
    pin("1", 1, "passive", -7.62, 0, 0),
    pin("2", 2, "passive", 7.62, 0, 180),
  ];

  const adcPins = [];
  const adcPinPositionTop = 39.37;
  for (let channel = 1; channel <= 16; channel += 1) {
    const firstPin = channel <= 4
      ? 57 + (channel - 1) * 2
      : 1 + (channel - 5) * 2;
    const yP = adcPinPositionTop - (channel - 1) * 5.08;
    adcPins.push(
      pin("AIN" + channel + "P", firstPin, "input", -17.78, yP, 0),
      pin("AIN" + channel + "M", firstPin + 1, "input", -17.78, yP - 2.54, 0),
    );
  }
  const digitalPins = [
    [25, "GND", "power_in"],
    [26, "AVDD_5V", "power_in"],
    [27, "AVDD_5V", "power_in"],
    [28, "REFM", "power_in"],
    [29, "REFCAPB", "output"],
    [30, "AVDD_1V8", "power_in"],
    [31, "REFSEL", "input"],
    [32, "RESET", "input"],
    [33, "GND", "power_in"],
    [34, "IOVDD", "power_in"],
    [35, "CS", "input"],
    [36, "SDI", "input"],
    [37, "SCLK", "input"],
    [38, "SDOUT", "output"],
    [39, "D7", "output"],
    [40, "D6", "output"],
    [41, "D5", "output"],
    [42, "D4", "output"],
    [43, "D3", "bidirectional"],
    [44, "D2", "bidirectional"],
    [45, "D1", "bidirectional"],
    [46, "D0", "bidirectional"],
    [47, "IOVDD", "power_in"],
    [48, "GND", "power_in"],
    [49, "DRDY/ALARM", "bidirectional"],
    [50, "CONVST", "input"],
    [51, "AVDD_1V8", "power_in"],
    [52, "REFCAPA", "output"],
    [53, "REFM", "power_in"],
    [54, "REFIO", "bidirectional"],
    [55, "GND", "power_in"],
    [56, "AVDD_5V", "power_in"],
  ];
  digitalPins.forEach((entry, index) => {
    adcPins.push(
      pin(entry[1], entry[0], entry[2], 17.78, adcPinPositionTop - index * 2.54, 180),
    );
  });
  adcPins.push(pin("EPAD", 65, "power_in", 0, -44.45, 90));

  const teensyPins = [
    pin("VIN", "VIN", "power_in", -12.7, 12.7, 0),
    pin("VUSB", "VUSB", "power_in", -12.7, 7.62, 0),
    pin("3V3", "3V3", "power_out", -12.7, 2.54, 0),
    pin("GND", "GND", "power_in", -12.7, -2.54, 0),
    pin("USB_D+", "D+", "bidirectional", -12.7, -7.62, 0),
    pin("USB_D-", "D-", "bidirectional", -12.7, -12.7, 0),
    pin("CONVST", 6, "output", 12.7, 15.24, 180),
    pin("DRDY", 7, "input", 12.7, 10.16, 180),
    pin("RESET", 8, "output", 12.7, 5.08, 180),
    pin("CS", 10, "output", 12.7, 0, 180),
    pin("MOSI/SDI", 11, "output", 12.7, -5.08, 180),
    pin("SCK", 13, "output", 12.7, -15.24, 180),
    pin("ADC_D7", 2, "input", 12.7, -20.32, 180),
    pin("ADC_D6", 3, "input", 12.7, -25.4, 180),
    pin("ADC_SCLK_SENSE", 5, "input", 12.7, -30.48, 180),
  ];

  await createCustomSymbol({
    libraryPath: symbolLibrary,
    name: "DRV5055A3_DBZ",
    referencePrefix: "U",
    description: "TI DRV5055A3 ratiometric linear Hall sensor, 3-pin SOT-23 logical symbol",
    keywords: "Hall magnetic sensor DRV5055 A2",
    datasheet: "https://www.ti.com/lit/ds/symlink/drv5055.pdf",
    pins: sensorPins,
    body: { x1: -5.08, y1: -5.08, x2: 5.08, y2: 5.08 },
  });
  await createCustomSymbol({
    name: "USB_C_Sink_USB2",
    referencePrefix: "J",
    description: "USB Type-C receptacle, USB 2.0 data and 5-V sink pins grouped by signal",
    keywords: "USB Type-C USB2 receptacle 5V sink",
    datasheet: "https://www.usb.org/usb-type-cr-cable-and-connector-specification",
    pins: usbPins,
    body: { x1: -6.35, y1: -7.62, x2: 6.35, y2: 7.62 },
  });
  await createCustomSymbol({
    name: "TPS7A20_DBV_1V8",
    referencePrefix: "U",
    description: "TI TPS7A20 fixed 1.8-V LDO in 5-pin SOT-23; pin numbering matches DBV package",
    keywords: "LDO 1.8V TPS7A20",
    datasheet: "https://www.ti.com/lit/ds/symlink/tps7a20.pdf",
    pins: ldoPins,
    body: { x1: -5.08, y1: -7.62, x2: 5.08, y2: 7.62 },
  });
  await createCustomSymbol({
    name: "USB_PTC_FUSE",
    referencePrefix: "F",
    description: "Logical two-terminal resettable USB input fuse; exact hold current and part remain review items",
    keywords: "PTC resettable fuse",
    pins: fusePins,
    body: { x1: -5.08, y1: -2.54, x2: 5.08, y2: 2.54 },
  });
  await createCustomSymbol({
    name: "FERRITE_BEAD_2PIN",
    referencePrefix: "FB",
    description: "Logical two-terminal ferrite bead; impedance and current rating remain selection items",
    keywords: "ferrite bead power rail filter",
    pins: beadPins,
    body: { x1: -5.08, y1: -3.81, x2: 5.08, y2: 3.81 },
  });
  await createCustomSymbol({
    name: "TPD2EUSB30A_DRT",
    referencePrefix: "U",
    description: "TI 3-pin DRT dual-line ESD clamp for USB D+/D-; pins 1=D+, 2=D-, 3=GND",
    keywords: "USB2 USB3 ESD protection TPD2EUSB30A 0.7pF",
    datasheet: "https://www.ti.com/lit/ds/symlink/tpd2eusb30a.pdf",
    pins: usbEsdPins,
    body: { x1: -5.08, y1: -5.08, x2: 5.08, y2: 5.08 },
  });
  await createCustomSymbol({
    name: "ADS9324_RSK",
    referencePrefix: "U",
    description: "TI ADS9324 16-channel 16-bit simultaneous SAR ADC; pin numbers follow RSK 64-pin VQFN datasheet",
    keywords: "ADS9324 16-channel 16-bit simultaneous ADC SAR",
    datasheet: "https://www.ti.com/lit/ds/symlink/ads9324.pdf",
    pins: adcPins,
    body: { x1: -15.24, y1: -41.91, x2: 15.24, y2: 41.91 },
  });
  await createCustomSymbol({
    name: "TEENSY40_ADC_INTERFACE",
    referencePrefix: "U",
    description: "Teensy 4.0 functional interface only; not a complete package pinout or PCB footprint",
    keywords: "Teensy 4.0 i.MX RT1062 USB MIDI MCU",
    datasheet: "https://www.pjrc.com/store/teensy40.html",
    pins: teensyPins,
    body: { x1: -10.16, y1: -33.02, x2: 10.16, y2: 17.78 },
  });

  await callJson("register_symbol_library", {
    libraryPath: symbolLibrary,
    libraryName: "MIDI_Pickup",
    description: "MIDI pickup circuit logical symbols",
    scope: "project",
    projectPath: projectFile,
  });

  const powerPath = join(projectDir, "power-usb.kicad_sch");
  const hallPath = join(projectDir, "hall-sensors.kicad_sch");
  const adcPath = join(projectDir, "ads9324.kicad_sch");
  const teensyPath = join(projectDir, "teensy40.kicad_sch");

  // POWER / USB-C SHEET
  const powerComponents = [
    { symbol: "MIDI_Pickup:USB_C_Sink_USB2", reference: "J1", value: "USB-C receptacle, USB2, 5-V sink", position: { x: 55.88, y: 83.82 } },
    { symbol: "MIDI_Pickup:USB_PTC_FUSE", reference: "F1", value: "PTC 500-mA hold candidate", position: { x: 116.84, y: 83.82 }, rotation: 0 },
    { symbol: "Device:R", reference: "R31", value: "5.1k Rd CC1", position: { x: 63.5, y: 127.0 }, rotation: 0 },
    { symbol: "Device:R", reference: "R32", value: "5.1k Rd CC2", position: { x: 111.76, y: 147.32 }, rotation: 0 },
    { symbol: "MIDI_Pickup:FERRITE_BEAD_2PIN", reference: "FB1", value: "Sensor rail bead (candidate)", position: { x: 175.26, y: 83.82 }, rotation: 0 },
    { symbol: "MIDI_Pickup:FERRITE_BEAD_2PIN", reference: "FB2", value: "ADC rail bead (candidate)", position: { x: 175.26, y: 116.84 }, rotation: 0 },
    { symbol: "Device:C", reference: "C1", value: "10uF bulk (candidate)", position: { x: 147.32, y: 165.1 }, rotation: 0 },
    { symbol: "MIDI_Pickup:TPS7A20_DBV_1V8", reference: "U11", value: "TPS7A2018PDBVR (candidate)", position: { x: 248.92, y: 124.46 } },
    { symbol: "Device:C", reference: "C2", value: "1uF LDO input", position: { x: 218.44, y: 165.1 }, rotation: 0 },
    { symbol: "Device:C", reference: "C3", value: "1uF LDO output", position: { x: 271.78, y: 165.1 }, rotation: 0 },
    { symbol: "Device:C", reference: "C40", value: "10uF +5V_SENSOR bulk", position: { x: 218.44, y: 83.82 }, rotation: 0 },
    { symbol: "Device:C", reference: "C41", value: "10uF +5V_ADC bulk", position: { x: 218.44, y: 116.84 }, rotation: 0 },
    { symbol: "MIDI_Pickup:TPD2EUSB30A_DRT", reference: "U13", value: "TPD2EUSB30A USB data ESD (candidate)", position: { x: 248.92, y: 83.82 } },
  ];
  await addComponents(powerPath, powerComponents);

  const j1 = await getPins(powerPath, "J1");
  const f1 = await getPins(powerPath, "F1");
  const r1 = await getPins(powerPath, "R31");
  const r2 = await getPins(powerPath, "R32");
  const f1In = pinAtLeft(f1);
  const jVbus = pinNumberByName(j1, "VBUS");
  const jGnd = pinNumberByName(j1, "GND");
  const jCc1 = pinNumberByName(j1, "CC1");
  const jCc2 = pinNumberByName(j1, "CC2");
  const jDplus = pinNumberByName(j1, "D+");
  const jDminus = pinNumberByName(j1, "D-");
  const jShield = pinNumberByName(j1, "SHIELD");
  const r1Top = pinAtTop(r1);
  const r2Top = pinAtTop(r2);
  await wire(powerPath, [
    point(j1[jVbus]),
    [j1[jVbus].x, 66.04],
    [f1[f1In].x, 66.04],
    point(f1[f1In]),
  ]);
  // CC labels connect the connector pins to their individual Rd resistors.
  // Use labels rather than long routed wires so the connector pin labels remain legible.
  const powerConnections = {
    J1: {
      [jVbus]: "USB_5V_RAW",
      [jGnd]: "GND",
      [jCc1]: "USB_CC1",
      [jCc2]: "USB_CC2",
      [jDplus]: "USB_DP",
      [jDminus]: "USB_DM",
      [jShield]: "GND",
    },
    F1: { "2": "+5V_SYS" },
    R31: { [r1Top]: "USB_CC1", [pinAtBottom(r1)]: "GND" },
    R32: { [r2Top]: "USB_CC2", [pinAtBottom(r2)]: "GND" },
    FB1: { "1": "+5V_SYS", "2": "+5V_SENSOR" },
    FB2: { "1": "+5V_SYS", "2": "+5V_ADC" },
    C1: { "1": "+5V_SYS", "2": "GND" },
    U11: {
      "1": "+5V_ADC",
      "2": "GND",
      "3": "+5V_ADC",
      "5": "+1V8_ADC",
    },
    C2: { "1": "+5V_ADC", "2": "GND" },
    C3: { "1": "+1V8_ADC", "2": "GND" },
    C40: { "1": "+5V_SENSOR", "2": "GND" },
    C41: { "1": "+5V_ADC", "2": "GND" },
    U13: { "1": "USB_DP", "2": "USB_DM", "3": "GND" },
  };
  // A zero-length label stub prevents the label text from sitting on its own wire.
  await globalLabels(powerPath, powerConnections, 2.54);
  await call("batch_add_no_connects", {
    schematicPath: powerPath,
    pins: [{ componentRef: "U11", pinName: "N/C" }],
  });
  await addPowerFlag(powerPath, 137.16, 93.98, "+5V_SYS");
  await addPowerFlag(powerPath, 187.96, 93.98, "+5V_SENSOR");
  await addPowerFlag(powerPath, 187.96, 127.0, "+5V_ADC");
  await addPowerFlag(powerPath, 139.7, 187.96, "GND");
  await note(
    powerPath,
    "USB-C INPUT  |  PROTECTION  |  DISTRIBUTION  |  ANALOG SUPPLIES",
    35.56,
    20.32,
    { fontSize: 1.7, bold: true },
  );
  await note(
    powerPath,
    "USB-C is a 5-V sink only: CC1 and CC2 each use Rd = 5.1k to GND. No USB-PD negotiation is implemented.",
    35.56,
    198.12,
    { fontSize: 1.1 },
  );
  await note(
    powerPath,
    "Nine DRV5055A3 sensors: datasheet electrical-table maximum implies up to 45mA total; Teensy and ADC are additional loads.",
    35.56,
    210.82,
    { fontSize: 1.1 },
  );
  await note(
    powerPath,
    "The typical-current plot appears higher than the table maximum; confirm with TI before closing the 5V rail budget.",
    35.56,
    223.52,
    { fontSize: 1.1 },
  );
  await note(
    powerPath,
    "The 500mA PTC remains a candidate until the full USB current budget is confirmed.",
    35.56,
    236.22,
    { fontSize: 1.1 },
  );
  await note(
    powerPath,
    "TPD2EUSB30A is a 0.7pF D+/D- ESD clamp candidate. VBUS TVS/surge protection, orderable footprint, and the connector-to-Teensy power isolation strategy remain review items.",
    35.56,
    248.92,
    { fontSize: 1.0 },
  );

  // NINE HALL SENSORS + TWO-POLE AFE
  const hallComponents = [];
  const hallRefs = [];
  for (let index = 0; index < 9; index += 1) {
    const channel = index + 1;
    const y = 30.48 + index * 17.78;
    const sensor = "U" + channel;
    const bypass = "C" + (3 + channel);
    const series1 = "R" + channel;
    const shunt1 = "C" + (12 + (2 * index) + 1);
    const series2 = "R" + (9 + channel);
    const shunt2 = "C" + (12 + (2 * index) + 2);
    const ret = "R" + (18 + channel);
    hallRefs.push({ channel, sensor, bypass, series1, shunt1, series2, shunt2, ret, y });
    hallComponents.push(
      { symbol: "MIDI_Pickup:DRV5055A3_DBZ", reference: sensor, value: "DRV5055A3 5V", position: { x: 40.64, y } },
      { symbol: "Device:C", reference: bypass, value: "100nF local VCC bypass", position: { x: 58.42, y: y - 5.08 }, rotation: 0 },
      { symbol: "Device:R", reference: series1, value: "680R", position: { x: 91.44, y }, rotation: 90 },
      { symbol: "Device:C", reference: shunt1, value: "3.3nF", position: { x: 119.38, y: y + 5.08 }, rotation: 0 },
      { symbol: "Device:R", reference: series2, value: "680R", position: { x: 149.86, y }, rotation: 90 },
      { symbol: "Device:C", reference: shunt2, value: "3.3nF", position: { x: 177.8, y: y + 5.08 }, rotation: 0 },
      { symbol: "Device:R", reference: ret, value: "1.47k AINM return", position: { x: 228.6, y }, rotation: 90 },
    );
  }
  hallComponents.push(
    { symbol: "Device:R", reference: "R28", value: "10k rail divider top", position: { x: 83.82, y: 210.82 }, rotation: 90 },
    { symbol: "Device:R", reference: "R29", value: "10k rail divider bottom", position: { x: 109.22, y: 220.98 }, rotation: 90 },
    { symbol: "Device:R", reference: "R30", value: "4.99k AIN10M return", position: { x: 167.64, y: 210.82 }, rotation: 90 },
  );
  await addComponents(hallPath, hallComponents);

  const hallLabels = {};
  const hallPinCache = {};
  for (const item of hallRefs) {
    const u = await getPins(hallPath, item.sensor);
    const cBypass = await getPins(hallPath, item.bypass);
    const r1Pins = await getPins(hallPath, item.series1);
    const c1Pins = await getPins(hallPath, item.shunt1);
    const r2Pins = await getPins(hallPath, item.series2);
    const c2Pins = await getPins(hallPath, item.shunt2);
    const retPins = await getPins(hallPath, item.ret);

    const r1Left = pinAtLeft(r1Pins);
    const r1Right = pinAtRight(r1Pins);
    const r2Left = pinAtLeft(r2Pins);
    const r2Right = pinAtRight(r2Pins);
    const c1Top = pinAtTop(c1Pins);
    const c1Bottom = pinAtBottom(c1Pins);
    const c2Top = pinAtTop(c2Pins);
    const c2Bottom = pinAtBottom(c2Pins);
    const retLeft = pinAtLeft(retPins);
    const retRight = pinAtRight(retPins);
    const bypassTop = pinAtTop(cBypass);
    const bypassBottom = pinAtBottom(cBypass);

    await wire(hallPath, [point(u["2"]), point(r1Pins[r1Left])]);
    // Draw the signal path as one horizontal series chain, with both 3.3nF
    // parts as unmistakable vertical shunt branches. The MCP wire manager
    // inserts T-junctions at branch intersections.
    await wire(hallPath, [point(r1Pins[r1Right]), point(r2Pins[r2Left])]);
    await wire(hallPath, [
      point(r1Pins[r1Right]),
      [c1Pins[c1Top].x, r1Pins[r1Right].y],
      point(c1Pins[c1Top]),
    ]);
    await wire(hallPath, [
      point(r2Pins[r2Right]),
      [c2Pins[c2Top].x, r2Pins[r2Right].y],
      point(c2Pins[c2Top]),
    ]);

    hallLabels[item.sensor] = { "1": "+5V_SENSOR", "3": "GND" };
    hallLabels[item.bypass] = {
      [bypassTop]: "+5V_SENSOR",
      [bypassBottom]: "GND",
    };
    hallLabels[item.shunt1] = { [c1Bottom]: "GND" };
    hallLabels[item.shunt2] = { [c2Bottom]: "GND" };
    hallLabels[item.series2] = { [r2Right]: "AIN" + item.channel + "P" };
    hallLabels[item.ret] = {
      [retLeft]: "AIN" + item.channel + "M",
      [retRight]: "GND",
    };
    hallPinCache[item.channel] = {
      r1: r1Pins,
      r2: r2Pins,
      c1: c1Pins,
      c2: c2Pins,
    };
  }
  const r28Pins = await getPins(hallPath, "R28");
  const r29Pins = await getPins(hallPath, "R29");
  const r30Pins = await getPins(hallPath, "R30");
  const r28Right = pinAtRight(r28Pins);
  const r29Left = pinAtLeft(r29Pins);
  await wireVerticalFirst(hallPath, r28Pins[r28Right], r29Pins[r29Left]);
  hallLabels.R28 = {
    [pinAtLeft(r28Pins)]: "+5V_SENSOR",
    [r28Right]: "AIN10P",
  };
  hallLabels.R29 = { [pinAtRight(r29Pins)]: "GND" };
  hallLabels.R30 = {
    [pinAtLeft(r30Pins)]: "AIN10M",
    [pinAtRight(r30Pins)]: "GND",
  };
  // Keep adjacent bypass-capacitor supply and ground stubs separate.
  await globalLabels(hallPath, hallLabels, 2.54);
  await note(
    hallPath,
    "HALL ARRAY  |  NINE MATCHED SENSOR / AFE CHANNELS",
    35.56,
    20.32,
    { fontSize: 1.7, bold: true },
  );
  await note(
    hallPath,
    "Nine DRV5055A3 channels: AIN1-AIN7 observe the seven strings; AIN8-AIN9 are outer reference sensors.",
    35.56,
    235.0,
    { fontSize: 1.2 },
  );
  await note(
    hallPath,
    "Each DRV5055A3 has a 100nF local VCC bypass. Each signal path uses the retained model candidate 680R / 3.3nF then 680R / 3.3nF; each AINM return is 1.47k. These values are not bench-validated.",
    35.56,
    248.0,
    { fontSize: 1.0 },
  );
  await note(
    hallPath,
    "The assumed 100R sensor source resistance exists only in the SPICE stress model; it is not an added external component. AIN10 monitors +5V_SENSOR through 10k/10k with 4.99k AIN10M return.",
    35.56,
    261.0,
    { fontSize: 1.0 },
  );

  // ADS9324 ADC SHEET
  const adcComponents = [
    { symbol: "MIDI_Pickup:ADS9324_RSK", reference: "U10", value: "ADS9324 16x16-bit 1MSPS", position: { x: 112.0, y: 145.0 } },
    { symbol: "Device:C", reference: "C31", value: "1uF AVDD_5V bulk", position: { x: 170.18, y: 55.88 }, rotation: 0 },
    { symbol: "Device:C", reference: "C32", value: "100nF AVDD_5V pin 26", position: { x: 200.66, y: 55.88 }, rotation: 0 },
    { symbol: "Device:C", reference: "C42", value: "100nF AVDD_5V pin 27", position: { x: 231.14, y: 55.88 }, rotation: 0 },
    { symbol: "Device:C", reference: "C43", value: "100nF AVDD_5V pin 56", position: { x: 261.62, y: 55.88 }, rotation: 0 },
    { symbol: "Device:C", reference: "C33", value: "1uF AVDD_1V8 bulk", position: { x: 170.18, y: 86.36 }, rotation: 0 },
    { symbol: "Device:C", reference: "C34", value: "100nF AVDD_1V8 pin 30", position: { x: 200.66, y: 86.36 }, rotation: 0 },
    { symbol: "Device:C", reference: "C44", value: "100nF AVDD_1V8 pin 51", position: { x: 231.14, y: 86.36 }, rotation: 0 },
    { symbol: "Device:C", reference: "C35", value: "1uF IOVDD bulk", position: { x: 170.18, y: 116.84 }, rotation: 0 },
    { symbol: "Device:C", reference: "C36", value: "100nF IOVDD pin 34", position: { x: 200.66, y: 116.84 }, rotation: 0 },
    { symbol: "Device:C", reference: "C45", value: "100nF IOVDD pin 47", position: { x: 231.14, y: 116.84 }, rotation: 0 },
    { symbol: "Device:C", reference: "C37", value: "1uF REFCAPA to REFM", position: { x: 170.18, y: 147.32 }, rotation: 0 },
    { symbol: "Device:C", reference: "C38", value: "1uF REFCAPB to REFM", position: { x: 200.66, y: 147.32 }, rotation: 0 },
    { symbol: "Device:C", reference: "C39", value: "4.7uF REFIO to REFM", position: { x: 170.18, y: 177.8 }, rotation: 0 },
    { symbol: "Device:R", reference: "R33", value: "10k RESET pull-up", position: { x: 259.08, y: 193.04 }, rotation: 0 },
    { symbol: "Device:R", reference: "R34", value: "10k CS pull-up", position: { x: 279.4, y: 193.04 }, rotation: 0 },
  ];
  await addComponents(adcPath, adcComponents);
  const adcLabels = {
    U10: {},
  };
  for (let channel = 1; channel <= 10; channel += 1) {
    adcLabels.U10[String(channel <= 4 ? 57 + (channel - 1) * 2 : 1 + (channel - 5) * 2)] = "AIN" + channel + "P";
    adcLabels.U10[String(channel <= 4 ? 58 + (channel - 1) * 2 : 2 + (channel - 5) * 2)] = "AIN" + channel + "M";
  }
  Object.assign(adcLabels.U10, {
    "25": "GND",
    "26": "+5V_ADC",
    "27": "+5V_ADC",
    "28": "GND",
    "29": "REFCAPB",
    "30": "+1V8_ADC",
    "31": "+3V3_IO",
    "32": "ADC_RESET",
    "33": "GND",
    "34": "+3V3_IO",
    "35": "ADC_CS",
    "36": "ADC_SDI",
    "37": "ADC_SCLK",
    "39": "ADC_D7",
    "40": "ADC_D6",
    "47": "+3V3_IO",
    "48": "GND",
    "49": "ADC_DRDY",
    "50": "ADC_CONVST",
    "51": "+1V8_ADC",
    "52": "REFCAPA",
    "53": "GND",
    "54": "REFIO",
    "55": "GND",
    "56": "+5V_ADC",
    "65": "GND",
  });
  await globalLabels(adcPath, adcLabels);
  const capLabels = {};
  for (const [ref, rail] of [
    ["C31", "+5V_ADC"],
    ["C32", "+5V_ADC"],
    ["C42", "+5V_ADC"],
    ["C43", "+5V_ADC"],
    ["C33", "+1V8_ADC"],
    ["C34", "+1V8_ADC"],
    ["C44", "+1V8_ADC"],
    ["C35", "+3V3_IO"],
    ["C36", "+3V3_IO"],
    ["C45", "+3V3_IO"],
    ["C37", "REFCAPA"],
    ["C38", "REFCAPB"],
    ["C39", "REFIO"],
  ]) {
    const pins = await getPins(adcPath, ref);
    capLabels[ref] = {
      [pinAtTop(pins)]: rail,
      [pinAtBottom(pins)]: "GND",
    };
  }
  const resetPins = await getPins(adcPath, "R33");
  const csPins = await getPins(adcPath, "R34");
  capLabels.R33 = {
    [pinAtTop(resetPins)]: "+3V3_IO",
    [pinAtBottom(resetPins)]: "ADC_RESET",
  };
  capLabels.R34 = {
    [pinAtTop(csPins)]: "+3V3_IO",
    [pinAtBottom(csPins)]: "ADC_CS",
  };
  // Horizontal capacitor orientation sends rail and ground labels away
  // from the body; standard stubs keep the label text clear of each symbol.
  await globalLabels(adcPath, capLabels, 2.54);
  const unconnected = [];
  for (let channel = 11; channel <= 16; channel += 1) {
    unconnected.push(
      { componentRef: "U10", pinName: "AIN" + channel + "P" },
      { componentRef: "U10", pinName: "AIN" + channel + "M" },
    );
  }
  // Two-lane D7:D6 output is used; only D0-D5 are deliberately NC.
  for (let lane = 0; lane <= 5; lane += 1) {
    unconnected.push({ componentRef: "U10", pinName: "D" + lane });
  }
  unconnected.push({ componentRef: "U10", pinName: "SDOUT" });
  await call("batch_add_no_connects", { schematicPath: adcPath, pins: unconnected });
  await note(
    adcPath,
    "ADS9324  |  INPUTS, SUPPLIES, REFERENCE AND DIGITAL INTERFACE",
    35.56,
    20.32,
    { fontSize: 1.7, bold: true },
  );
  await note(
    adcPath,
    "Internal 4.096V reference: REFSEL (pin 31) is tied high to IOVDD. TI requires 4.7uF on REFIO and 1uF on each REFCAPA/REFCAPB to REFM.",
    35.56,
    237.49,
    { fontSize: 1.0 },
  );
  await note(
    adcPath,
    "Each AVDD_5V, AVDD_1V8 and IOVDD supply pin has its own 100nF local bypass; each rail also has a 1uF bulk capacitor. REFM pins 28/53 and exposed thermal pad are tied to GND.",
    35.56,
    250.19,
    { fontSize: 1.0 },
  );
  await note(
    adcPath,
    "Use two-lane D7:D6 output: after >=30ms supply/reference settling, select common register bank (0x02=0x0001) and write GEN_CFG3 (0x0A)=0x0020 (16-bit, two lanes). D0-D5 and DOUT SDOUT are unused. Unused AIN11-AIN16 remain unconnected.",
    35.56,
    262.89,
    { fontSize: 1.0 },
  );
  await note(
    adcPath,
    "Decoupling BOM: C31/C33/C35 = 1uF; C32/C34/C36/C42/C43/C44/C45 = 100nF; C37/C38 = 1uF; C39 = 4.7uF. R33/R34 are 10k pull-ups.",
    35.56,
    275.59,
    { fontSize: 1.0 },
  );

  // TEENSY 4.0 CONTROLLER SHEET
  await addComponents(teensyPath, [
    { symbol: "MIDI_Pickup:TEENSY40_ADC_INTERFACE", reference: "U12", value: "Teensy 4.0 functional interface", position: { x: 145.0, y: 140.0 } },
  ]);
  await globalLabels(teensyPath, {
    U12: {
      VIN: "+5V_SYS",
      VUSB: "+5V_SYS",
      "3V3": "+3V3_IO",
      GND: "GND",
      "D+": "USB_DP",
      "D-": "USB_DM",
      "2": "ADC_D7",
      "3": "ADC_D6",
      "5": "ADC_SCLK",
      "6": "ADC_CONVST",
      "7": "ADC_DRDY",
      "8": "ADC_RESET",
      "10": "ADC_CS",
      "11": "ADC_SDI",
      "13": "ADC_SCLK",
    },
  });
  await note(
    teensyPath,
    "TEENSY 4.0  |  USB-MIDI CONTROL / ADC CAPTURE INTERFACE",
    35.56,
    20.32,
    { fontSize: 1.7, bold: true },
  );
  await note(
    teensyPath,
    "Teensy 4.0 interface: CS=10, MOSI/SDI=11, LPSPI SCK=13. FlexIO1 D4/D5 (GPIO2/3) capture ADC D7/D6; pin 5 (FlexIO1 D8) senses the shared SCLK net. GPIO6=CONVST, GPIO7=DRDY, GPIO8=RESET.",
    35.56,
    219.71,
    { fontSize: 1.1 },
  );
  await note(
    teensyPath,
    "D7:D6 are a parallel two-lane read bus, not SPI MISO. Shared SCLK loopback enables FlexIO external-clock capture; pinmux/timing/DMA remains unvalidated. At 96kSPS, two-lane output needs 18.432MHz data-only SCLK (16 x 24-bit packets / 2 lanes).",
    35.56,
    224.79,
    { fontSize: 1.1 },
  );
  await note(
    teensyPath,
    "USB-C D+/D- go to the Teensy USB data pads. Do not connect a second USB source while the Teensy's VUSB/VIN link is intact; dual-source power isolation requires a reviewed power-path change.",
    35.56,
    232.41,
    { fontSize: 1.0 },
  );
  await note(
    teensyPath,
    "ADS9324 SCLK ceiling is 60MHz; Teensy 4.0 LPSPI is specified to 30MHz, so two lanes are used rather than one. At 30MHz, 192 clocks need 6.4us of the 10.417us 96kSPS frame period before CS/DRDY/software overhead. Timing must be measured on the target.",
    35.56,
    245.11,
    { fontSize: 1.0 },
  );

  // Refresh the embedded symbol cache from the just-created project library.
  // Without this, KiCad ERC reports every custom instance as out of sync with
  // MIDI_Pickup even though the library definitions were authored in this run.
  const authoredSheets = [rootSchematic, powerPath, hallPath, adcPath, teensyPath];
  await call("update_symbol_from_library", {
    schematicPaths: authoredSheets,
    libraryName: "MIDI_Pickup",
  });

  // Finalize field placements and label orientation using MCP-only layout tools.
  for (const sheetPath of authoredSheets) {
    await call("autoplace_schematic_fields", { schematicPath: sheetPath, clearance: 2.54 });
    await call("lint_schematic_cosmetic", {
      schematicPath: sheetPath,
      passes: ["hide_pin_names", "orient_labels"],
    });
    await callJson("suggest_schematic_declutter", {
      schematicPath: sheetPath,
      margin: 0.4,
      apply: true,
    });
    await callJson("validate_schematic", { schematicPath: sheetPath });
  }

  // The field autoplace pass is intentionally followed by deterministic
  // corrections for the crowded USB/power sheet. Coordinates are absolute
  // KiCad sheet coordinates and keep text clear of bodies, labels and wires.
  const fieldEdits = {
    J1: { Value: { x: 55.88, y: 99.06, angle: 0 } },
    F1: { Value: { x: 116.84, y: 97.79, angle: 0 } },
    R31: { Value: { x: 63.5, y: 140.97, angle: 0 } },
    FB2: { Value: { x: 175.26, y: 130.81, angle: 0 } },
    C41: { Value: { x: 218.44, y: 140.97, angle: 0 } },
  };
  for (const [reference, fieldPositions] of Object.entries(fieldEdits)) {
    await call("edit_schematic_component", {
      schematicPath: powerPath,
      reference,
      fieldPositions,
    });
  }
  // ADC decoupling values remain in the component properties/BOM and are
  // listed together in the sheet note. Hide the long repeated value strings,
  // then keep each reference visible just to the right of its capacitor.
  const adcCapFields = [
    ["C31", 170.18, 55.88, "1uF AVDD_5V bulk"],
    ["C32", 200.66, 55.88, "100nF AVDD_5V pin 26"],
    ["C42", 231.14, 55.88, "100nF AVDD_5V pin 27"],
    ["C43", 261.62, 55.88, "100nF AVDD_5V pin 56"],
    ["C33", 170.18, 86.36, "1uF AVDD_1V8 bulk"],
    ["C34", 200.66, 86.36, "100nF AVDD_1V8 pin 30"],
    ["C44", 231.14, 86.36, "100nF AVDD_1V8 pin 51"],
    ["C35", 170.18, 116.84, "1uF IOVDD bulk"],
    ["C36", 200.66, 116.84, "100nF IOVDD pin 34"],
    ["C45", 231.14, 116.84, "100nF IOVDD pin 47"],
    ["C37", 170.18, 147.32, "1uF REFCAPA to REFM"],
    ["C38", 200.66, 147.32, "1uF REFCAPB to REFM"],
    ["C39", 170.18, 177.8, "4.7uF REFIO to REFM"],
  ];
  for (const [reference, x, y, value] of adcCapFields) {
    await call("edit_schematic_component", {
      schematicPath: adcPath,
      reference,
      properties: { Value: { value, hide: true } },
      fieldPositions: {
        Reference: { x, y: y + 5.08, angle: 0 },
      },
    });
  }
  for (const [reference, value] of [
    ["R33", "10k RESET pull-up"],
    ["R34", "10k CS pull-up"],
  ]) {
    await call("edit_schematic_component", {
      schematicPath: adcPath,
      reference,
      properties: { Value: { value, hide: true } },
    });
  }

  // FB2's long descriptive value is placed at the same anchor as its
  // +5V_ADC global label by KiCad's field autoplace. Keep the reference visible;
  // the rail and bead function are already identified by the connected net and
  // the power-sheet annotation, so hide only this redundant value field.
  await call("edit_schematic_component", {
    schematicPath: powerPath,
    reference: "FB2",
    properties: { Value: { value: "ADC rail bead (candidate)", hide: true } },
  });

  // Long descriptions remain in the symbol properties and BOM, not on the
  // page edge. Keep reference designators visible while removing these
  // redundant value strings from the portrait power sheet.
  for (const [reference, value] of [
    ["C3", "1uF LDO output"],
    ["U13", "TPD2EUSB30A USB data ESD (candidate)"],
  ]) {
    await call("edit_schematic_component", {
      schematicPath: powerPath,
      reference,
      properties: { Value: { value, hide: true } },
    });
  }

  // PWR_FLAG's displayed value is redundant; hiding it avoids collisions with
  // the global power-net labels while retaining the electrical flag symbol.
  // Long descriptive return/divider resistor values are covered by the
  // Hall-sheet design note; hide these fields to keep the channel layout clear.
  // The repeated 100nF sensor bypass value is documented once in the sheet
  // note. Hide the nine redundant value strings and place each reference below
  // its capacitor, clear of the sensor output wire and supply labels.
  for (let channel = 1; channel <= 9; channel += 1) {
    const reference = "C" + (3 + channel);
    await call("edit_schematic_component", {
      schematicPath: hallPath,
      reference,
      properties: { Value: { value: "100nF local VCC bypass", hide: true } },
      fieldPositions: {
        Reference: {
          x: 58.42,
          y: 32.0 + (channel - 1) * 17.78,
          angle: 0,
        },
      },
    });
  }

  for (const reference of [
    ...Array.from({ length: 9 }, (_, index) => "R" + (19 + index)),
    "R28", "R29", "R30",
  ]) {
    const value =
      reference === "R28" ? "10k rail divider top" :
      reference === "R29" ? "10k rail divider bottom" :
      reference === "R30" ? "4.99k AIN10M return" :
      "1.47k AINM return";
    await call("edit_schematic_component", {
      schematicPath: hallPath,
      reference,
      properties: { Value: { value, hide: true } },
    });
  }

  for (const reference of ["#FLG01", "#FLG02", "#FLG03", "#FLG04"]) {
    await call("edit_schematic_component", {
      schematicPath: powerPath,
      reference,
      properties: { Value: { value: "PWR_FLAG", hide: true } },
    });
  }
}


function parseSchematicInventory(text) {
  const components = new Map();
  const linePattern = /^\s+([^:]+): .* at \(([-0-9.]+),\s*([-0-9.]+)\) rot=([-0-9.]+)°/;
  for (const line of text.split("\n")) {
    const match = line.match(linePattern);
    if (!match) continue;
    const reference = match[1].trim();
    components.set(reference, {
      reference,
      x: Number(match[2]),
      y: Number(match[3]),
      rotation: Number(match[4]),
    });
  }
  if (components.size === 0) {
    throw new Error("MCP list_schematic_components returned no parseable component positions:\n" + text);
  }
  return components;
}

async function getSchematicInventory(schematicPath) {
  const text = await call("list_schematic_components", { schematicPath });
  return parseSchematicInventory(text);
}

async function applyMcpComponentLayout(schematicPath, layout) {
  const inventory = await getSchematicInventory(schematicPath);
  const report = { moved: [], rotated: [], unchanged: [] };

  for (const [reference, position] of Object.entries(layout.positions ?? {})) {
    const component = inventory.get(reference);
    assert(component, "MCP could not find " + reference + " in " + basename(schematicPath));
    const dx = position.x - component.x;
    const dy = position.y - component.y;
    if (Math.abs(dx) > 0.01 || Math.abs(dy) > 0.01) {
      const from = { x: component.x, y: component.y };
      const result = await call("move_schematic_component", {
        schematicPath,
        reference,
        position: { x: position.x, y: position.y },
        preserveWires: true,
        straightenWires: true,
      });
      component.x = position.x;
      component.y = position.y;
      report.moved.push({ reference, from, to: position, result });
    } else {
      report.unchanged.push(reference);
    }
  }

  for (const reference of layout.verticalCapacitors ?? []) {
    const component = inventory.get(reference);
    assert(component, "MCP could not find capacitor " + reference + " in " + basename(schematicPath));
    if (Math.abs(component.rotation - 90) > 0.01) {
      const fromRotation = component.rotation;
      const result = await call("rotate_schematic_component", {
        schematicPath,
        reference,
        angle: 90,
        straightenWires: true,
      });
      component.rotation = 90;
      report.rotated.push({ reference, from: fromRotation, to: 90, result });
    }
  }

  // Read the files back through MCP; do not assume that an edit succeeded.
  const verified = await getSchematicInventory(schematicPath);
  for (const [reference, position] of Object.entries(layout.positions ?? {})) {
    const actual = verified.get(reference);
    assert(actual, "MCP verification lost component " + reference);
    assert(
      Math.abs(actual.x - position.x) <= 0.02 && Math.abs(actual.y - position.y) <= 0.02,
      reference + " did not land at its requested MCP layout position: " +
        JSON.stringify({ expected: position, actual }),
    );
  }
  for (const reference of layout.verticalCapacitors ?? []) {
    const actual = verified.get(reference);
    assert(Math.abs(actual.rotation - 90) <= 0.01, reference + " did not rotate vertical through MCP");
  }
  // All four functional pages are explicitly A3 landscape (420 x 297 mm).
  // Keep a generous 10 mm edge margin for symbol bodies/fields as well.
  for (const component of verified.values()) {
    assert(
      component.x >= 10 && component.x <= 410 && component.y >= 10 && component.y <= 287,
      component.reference + " is outside the A3 landscape layout margin: " +
        JSON.stringify(component),
    );
  }

  return {
    sheet: basename(schematicPath),
    componentCount: verified.size,
    moved: report.moved,
    rotated: report.rotated,
    unchangedCount: report.unchanged.length,
    verified: true,
    bounds: {
      minX: Math.min(...[...verified.values()].map((c) => c.x)),
      maxX: Math.max(...[...verified.values()].map((c) => c.x)),
      minY: Math.min(...[...verified.values()].map((c) => c.y)),
      maxY: Math.max(...[...verified.values()].map((c) => c.y)),
    },
  };
}

async function layoutCircuitWithMcp() {
  const powerPath = join(projectDir, "power-usb.kicad_sch");
  const hallPath = join(projectDir, "hall-sensors.kicad_sch");
  const adcPath = join(projectDir, "ads9324.kicad_sch");
  const teensyPath = join(projectDir, "teensy40.kicad_sch");

  // The current source sheets were authored as A3 portrait pages. The
  // component-level signal flows need a wide landscape canvas; update the
  // page setup through MCP before placing the symbols.
  for (const schematicPath of [powerPath, hallPath, adcPath, teensyPath]) {
    await call("set_schematic_paper", {
      schematicPath,
      paper: "A3",
      portrait: false,
    });
  }

  // Center the full nine-channel + AIN10 sensor array from the known source
  // geometry. Every symbol is translated through the server's wire-preserving
  // move operation; attached wires, labels, and no-connect flags follow.
  const hallInventory = await getSchematicInventory(hallPath);
  const hallOffset = 76.2; // fixed transform from the generator's documented baseline coordinates
  const hallPositions = {};
  for (let index = 0; index < 9; index += 1) {
    const channel = index + 1;
    const y = 30.48 + index * 17.78;
    hallPositions["U" + channel] = { x: 116.84, y };
    hallPositions["C" + (3 + channel)] = { x: 134.62, y: y - 5.08 };
    hallPositions["R" + channel] = { x: 167.64, y };
    hallPositions["C" + (13 + 2 * index)] = { x: 195.58, y: y + 5.08 };
    hallPositions["R" + (9 + channel)] = { x: 226.06, y };
    hallPositions["C" + (14 + 2 * index)] = { x: 254.0, y: y + 5.08 };
    hallPositions["R" + (18 + channel)] = { x: 304.8, y };
  }
  hallPositions.R28 = { x: 160.02, y: 210.82 };
  hallPositions.R29 = { x: 185.42, y: 220.98 };
  hallPositions.R30 = { x: 243.84, y: 210.82 };
  // Fail early if the committed checkpoint does not match the known 9-channel
  // reference geometry. Positions are absolute, so reruns after partial moves
  // converge on one layout instead of accumulating translation.
  for (const reference of Object.keys(hallPositions)) {
    assert(hallInventory.has(reference), "Hall MCP inventory is missing " + reference);
  }

  const powerLayout = {
    // USB-C -> PTC -> 5 V distribution across the top; sensor and ADC branches
    // descend below it; USB data protection and CC resistors sit below J1.
    positions: {
      J1: { x: 60.96, y: 76.2 },
      F1: { x: 124.46, y: 76.2 },
      FB1: { x: 190.5, y: 76.2 },
      C40: { x: 248.92, y: 76.2 },
      FB2: { x: 190.5, y: 124.46 },
      C41: { x: 248.92, y: 124.46 },
      R31: { x: 60.96, y: 132.08 },
      R32: { x: 104.14, y: 157.48 },
      U13: { x: 162.56, y: 149.86 },
      C1: { x: 124.46, y: 170.18 },
      U11: { x: 309.88, y: 149.86 },
      C2: { x: 266.7, y: 180.34 },
      C3: { x: 350.52, y: 180.34 },
      "#FLG01": { x: 137.16, y: 93.98 },
      "#FLG02": { x: 218.44, y: 93.98 },
      "#FLG03": { x: 218.44, y: 142.24 },
      "#FLG04": { x: 137.16, y: 187.96 },
    },
    verticalCapacitors: ["C1", "C2", "C3", "C40", "C41"],
  };

  const adcLayout = {
    // Separate supply/reference banks into rows beside the ADC. Capacitors
    // are turned vertical so each reads as a rail-to-ground shunt branch.
    positions: {
      C31: { x: 200.66, y: 55.88 },
      C32: { x: 231.14, y: 55.88 },
      C42: { x: 261.62, y: 55.88 },
      C43: { x: 292.1, y: 55.88 },
      C33: { x: 200.66, y: 101.6 },
      C34: { x: 231.14, y: 101.6 },
      C44: { x: 261.62, y: 101.6 },
      C35: { x: 200.66, y: 147.32 },
      C36: { x: 231.14, y: 147.32 },
      C45: { x: 261.62, y: 147.32 },
      C37: { x: 200.66, y: 193.04 },
      C38: { x: 231.14, y: 193.04 },
      C39: { x: 261.62, y: 193.04 },
      R33: { x: 320.04, y: 160.02 },
      R34: { x: 350.52, y: 160.02 },
    },
    verticalCapacitors: [
      "C31", "C32", "C42", "C43",
      "C33", "C34", "C44",
      "C35", "C36", "C45",
      "C37", "C38", "C39",
    ],
  };

  const hallCapacitors = [
    ...Array.from({ length: 9 }, (_, index) => "C" + (4 + index)),
    ...Array.from({ length: 18 }, (_, index) => "C" + (13 + index)),
  ];

  const reports = [];
  reports.push(await applyMcpComponentLayout(powerPath, powerLayout));
  reports.push(await applyMcpComponentLayout(hallPath, {
    positions: hallPositions,
    verticalCapacitors: hallCapacitors,
  }));
  reports.push(await applyMcpComponentLayout(adcPath, adcLayout));
  reports.push(await applyMcpComponentLayout(teensyPath, {
    positions: { U12: { x: 210.82, y: 137.16 } },
  }));

  // Re-run field placement and label-aware cleanup AFTER component movement,
  // so the label positions are based on the final symbol geometry.
  for (const schematicPath of [powerPath, hallPath, adcPath, teensyPath]) {
    await call("autoplace_schematic_fields", { schematicPath, clearance: 2.54 });
    await call("lint_schematic_cosmetic", {
      schematicPath,
      passes: ["hide_pin_names", "orient_labels"],
    });
    await callJson("suggest_schematic_declutter", {
      schematicPath,
      margin: 0.4,
      apply: true,
    });
    await callJson("validate_schematic", { schematicPath });
  }

  await writeFile(
    join(artifactDir, "mcp-layout-report.json"),
    JSON.stringify({
      server: process.env.KICAD_MCP_SERVER_REF ?? "pinned",
      strategy: "MCP inventory -> wire-preserving symbol move/rotation -> MCP field placement -> MCP validation",
      hallHorizontalOffsetMm: hallOffset,
      sheets: reports,
    }, null, 2) + "\n",
    "utf8",
  );

  console.log(
    "MCP component layout complete: " +
    reports.map((report) => report.sheet + " " + report.moved.length + " moved / " +
      report.rotated.length + " rotated / " + report.componentCount + " verified").join("; "),
  );
}

async function validateProject() {
  const sheets = [
    rootSchematic,
    join(projectDir, "power-usb.kicad_sch"),
    join(projectDir, "hall-sensors.kicad_sch"),
    join(projectDir, "ads9324.kicad_sch"),
    join(projectDir, "teensy40.kicad_sch"),
  ];
  for (const file of [projectFile, ...sheets, symbolLibrary]) {
    assert(existsSync(file), "Expected MCP-authored circuit file is missing: " + file);
    assert((await stat(file)).size > 0, "MCP-authored circuit file is empty: " + file);
  }

  const erc = await call("run_erc", { schematicPath: rootSchematic });
  const errorMatch = erc.match(/Errors:\s*(\d+)/i);
  if (!errorMatch) throw new Error("Full-hierarchy ERC did not report its error count:\n" + erc);

  // The MCP renderer intentionally prints only the first 30 ERC violations.
  // Keep KiCad's complete JSON report in the CI artifact so failures remain
  // diagnosable without weakening the zero-error gate.
  const ercJsonPath = join(artifactDir, "full-hierarchy-erc.json");
  const ercCli = spawnSync(
    "kicad-cli",
    ["sch", "erc", "--format", "json", "--output", ercJsonPath, rootSchematic],
    { encoding: "utf8", timeout: 120_000 },
  );
  assert(
    existsSync(ercJsonPath),
    "KiCad CLI did not produce the detailed ERC report: " +
      (ercCli.stderr || ercCli.stdout || "no CLI diagnostics"),
  );
  const ercData = JSON.parse(await readFile(ercJsonPath, "utf8"));
  const detailedViolations = [
    ...(ercData.violations ?? []),
    ...(ercData.sheets ?? []).flatMap((sheet) =>
      (sheet.violations ?? []).map((violation) => ({
        ...violation,
        sheetPath: sheet.path ?? "(unknown sheet)",
      })),
    ),
  ];
  const groupedViolations = new Map();
  for (const violation of detailedViolations) {
    const key = [
      violation.severity ?? "error",
      violation.type ?? "unknown",
      violation.description ?? "No description",
    ].join(" | ");
    const group = groupedViolations.get(key) ?? [];
    for (const item of violation.items ?? []) {
      const pos = item.pos;
      group.push(
        (violation.sheetPath ?? "(root)") +
          (pos ? " @ (" + pos.x + ", " + pos.y + ")" : ""),
      );
    }
    if (!group.length) group.push(violation.sheetPath ?? "(root)");
    groupedViolations.set(key, group);
  }
  const detailedErrors = detailedViolations.filter(
    (violation) => (violation.severity ?? "error") === "error",
  ).length;
  const detailedWarnings = detailedViolations.filter(
    (violation) => violation.severity === "warning",
  ).length;
  const ercDetails = [...groupedViolations.entries()]
    .map(([kind, locations]) => kind + " [" + locations.length + "]: " + locations.join(", "))
    .join("\n");
  console.log(
    "Complete KiCad ERC: " +
      detailedErrors +
      " errors, " +
      detailedWarnings +
      " warnings; JSON: " +
      ercJsonPath +
      "\n" +
      ercDetails,
  );
  if (Number(errorMatch[1]) !== 0 || detailedErrors !== 0) {
    throw new Error(
      "Full-hierarchy ERC has " +
        detailedErrors +
        " errors and " +
        detailedWarnings +
        " warnings. Complete report is in " +
        ercJsonPath +
        "\n" +
        ercDetails,
    );
  }
  console.log(erc);

  const netlist = await call("generate_netlist", { schematicPath: rootSchematic });
  for (const net of [
    "AIN1P", "AIN1M", "AIN7P", "AIN8P", "AIN9P", "AIN10P", "AIN10M",
    "ADC_CONVST", "ADC_DRDY", "ADC_CS", "ADC_SDI", "ADC_SCLK", "ADC_D7", "ADC_D6",
    "+5V_SENSOR", "+5V_ADC", "+1V8_ADC", "+3V3_IO",
  ]) {
    assert(netlist.includes(net), "Full-hierarchy netlist is missing " + net);
  }
  const requiredAdcDecouplingRefs = ["C31", "C32", "C33", "C34", "C35", "C36", "C42", "C43", "C44", "C45"];
  for (const reference of requiredAdcDecouplingRefs) {
    assert(netlist.includes(reference), "ADS9324 supply/reference decoupling capacitor missing from netlist: " + reference);
  }
  const adc5vNet = netlist.split("\n").find((line) => line.includes("+5V_ADC:"));
  assert(adc5vNet?.includes("U11/3"), "TPS7A20 EN pin U11/3 is not connected to +5V_ADC");

  const summaries = [];
  for (const file of sheets) {
    // Preserve a rendered page even when a later gate reports layout issues.
    const svg = join(artifactDir, basename(file) + ".svg");
    await call("export_schematic_svg", {
      schematicPath: file,
      outputPath: svg,
    });
    assert((await stat(svg)).size > 0, "KiCad MCP did not export " + svg);
    const result = await call("check_schematic_legibility", { schematicPath: file });
    const match = result.match(/^(\d+)\s+legibility problem\(s\)/i);
    if (!match) throw new Error("Legibility checker returned no problem count for " + file + ":\n" + result);
    summaries.push(basename(file) + ": " + result);
    if (Number(match[1]) !== 0) {
      throw new Error("Schematic has legibility problems: " + file + "\n" + result);
    }
  }

  await call("export_netlist", {
    schematicPath: rootSchematic,
    outputPath: join(artifactDir, "midi-pickup-circuit.net"),
    format: "KiCad",
  });
  await call("export_schematic_pdf", {
    schematicPath: rootSchematic,
    outputPath: join(artifactDir, "midi-pickup-circuit.pdf"),
  });

  const report = [
    "KiCad MCP schematic validation",
    "MCP server: " + (process.env.KICAD_MCP_SERVER_REF ?? "pinned checkout"),
    "Project: " + projectFile,
    "",
    "Full-hierarchy ERC:",
    erc,
    "",
    "Legibility:",
    ...summaries,
  ].join("\n");
  await import("node:fs/promises").then(({ writeFile }) =>
    writeFile(join(artifactDir, "validation-report.txt"), report, "utf8"),
  );
  console.log(report);
}

try {
  await client.connect(transport);
  connected = true;
  const { tools } = await client.listTools();
  const available = new Set(tools.map((tool) => tool.name));
  for (const required of [
    "create_project",
    "create_hierarchical_subsheet",
    "create_symbol",
    "register_symbol_library",
    "batch_add_components",
    "batch_connect",
    "add_schematic_wire",
    "get_schematic_pin_locations",
    "run_erc",
    "generate_netlist",
    "export_schematic_svg",
    "export_schematic_pdf",
    "edit_schematic_component",
    "list_schematic_components",
    "move_schematic_component",
    "rotate_schematic_component",
    "check_schematic_legibility",
  ]) {
    assert(available.has(required), "Pinned KiCad MCP server is missing " + required);
  }

  const sourceCheckpointFiles = [
    projectFile,
    rootSchematic,
    symbolLibrary,
    join(projectDir, "power-usb.kicad_sch"),
    join(projectDir, "hall-sensors.kicad_sch"),
    join(projectDir, "ads9324.kicad_sch"),
    join(projectDir, "teensy40.kicad_sch"),
    join(projectDir, "sym-lib-table"),
  ];
  const presentCheckpointFiles = sourceCheckpointFiles.filter(existsSync);
  const rebuildRequested = process.env.MCP_REBUILD_CIRCUIT === "1";

  if (rebuildRequested) {
    console.log("MCP_REBUILD_CIRCUIT=1; explicitly rebuilding the KiCad project from scratch.");
    await rm(projectDir, { recursive: true, force: true });
    await mkdir(projectDir, { recursive: true });
    await buildProject();
  } else if (presentCheckpointFiles.length === 0) {
    console.log("No KiCad source checkpoint exists; initializing the project once through the MCP server.");
    await buildProject();
  } else if (presentCheckpointFiles.length !== sourceCheckpointFiles.length) {
    const missing = sourceCheckpointFiles.filter((file) => !existsSync(file));
    throw new Error(
      "Incomplete KiCad authoring checkpoint; preserving existing files instead of deleting them. Missing: " +
      missing.map((file) => file.slice(projectDir.length + 1)).join(", ") +
      ". Set MCP_REBUILD_CIRCUIT=1 only when a full rebuild is explicitly intended.",
    );
  } else {
    console.log("Found KiCad source checkpoint; preserving it and applying incremental MCP edits.");
  }

  await writeFile(
    authoringMarker,
    "MCP-authored KiCad source checkpoint. Preserve this project for incremental edits. Set MCP_REBUILD_CIRCUIT=1 only for an explicit full rebuild.\n",
    "utf8",
  );
  await writeFile(
    join(projectDir, "AUTHORING_CHECKPOINT.md"),
    [
      "# KiCad authoring checkpoint",
      "",
      "This directory is the editable source of truth for the five-sheet MIDI pickup schematic project.",
      "It was authored through the pinned KiCad MCP Server v2.10.0.",
      "",
      "## Preservation policy",
      "",
      "- Existing schematic and project files are preserved across CI runs.",
      "- MCP edits are applied incrementally to the checked-in checkpoint.",
      "- A full clean rebuild is permitted only when MCP_REBUILD_CIRCUIT=1 is explicitly set.",
      "- The MCP checkpoint marker is committed with the project so a failed validation never causes the next run to discard its work.",
      "",
      "## Known layout correction",
      "",
      "- C40 retains its value property (10uF +5V_SENSOR bulk) for project/BOM use, but the long displayed Value field is hidden to avoid the USB_DM label and capacitor-body collision.",
      "",
      "## Review status",
      "",
      "A clean ERC and legibility check are necessary, not sufficient. Render and visually review all five sheets before treating the schematic layout as approved.",
      "",
    ].join("\n") + "\n",
    "utf8",
  );

  // Apply this deterministic repair through KiCad MCP, not by editing the
  // schematic S-expression. The electrical value remains in the symbol
  // properties/BOM; only its colliding on-sheet Value field is hidden.
  await call("edit_schematic_component", {
    schematicPath: join(projectDir, "power-usb.kicad_sch"),
    reference: "C40",
    properties: { Value: { value: "10uF +5V_SENSOR bulk", hide: true } },
  });

  await layoutCircuitWithMcp();
  await validateProject();
} finally {
  if (connected) await client.close();
  else await transport.close().catch(() => undefined);
}
