"use strict";

/**
 * DeepSeek Harness (dsh / Cordis) Plugin for Proteus-Auto.
 *
 * Unlike COM-dependent bridges that fail with UNSUPPORTED_ON_TRANSPORT on
 * standard Proteus 8.17 installations, this plugin invokes the native
 * proteus-auto Python engine (runtime .LIB scanner + Sugiyama auto-layout +
 * 50-thou A* auto-router + native ROOT.DSN/ROOT.CDB synthesizer + formal .SDF
 * netlist verifier + 300 DPI VSM simulation exporter).
 *
 * Install in DeepSeek Harness:
 *   dsh plugin add github:AwAIreE/proteus-auto
 */

const { spawnSync } = require("child_process");
const path = require("path");

const PYTHON_CMD = process.env.PROTEUS_AUTO_PYTHON || "python";
const MCP_SCRIPT = path.join(__dirname, "mcp_server.py");

function callProteusEngine(toolName, args) {
  const inlineCode = [
    "import json, sys",
    `sys.path.insert(0, ${JSON.stringify(__dirname)})`,
    "from mcp_server import handle_tool_call",
    "payload = json.loads(sys.stdin.read())",
    "res = handle_tool_call(payload['name'], payload['args'])",
    "sys.stdout.write(json.dumps({'ok': True, 'data': res}, ensure_ascii=False))",
  ].join("; ");

  const input = JSON.stringify({ name: toolName, args: args || {} });
  const proc = spawnSync(PYTHON_CMD, ["-c", inlineCode], {
    input,
    encoding: "utf-8",
    maxBuffer: 16 * 1024 * 1024,
    timeout: 120000,
  });

  if (proc.error) {
    return { ok: false, error: proc.error.message };
  }
  if (proc.status !== 0) {
    return { ok: false, error: (proc.stderr || proc.stdout || "Python engine failed").trim() };
  }
  try {
    return JSON.parse(proc.stdout);
  } catch (err) {
    return { ok: false, error: `Invalid JSON output: ${proc.stdout}` };
  }
}

const TOOLS = [
  {
    name: "proteus_search_devices",
    description:
      "Search across 50,000+ devices in the user's locally installed Proteus .LIB libraries by keyword.",
    parameters: {
      type: "object",
      properties: {
        query: { type: "string", description: "Device keyword (e.g. '74LS160', '7SEG', 'LED')" },
        limit: { type: "integer", description: "Max results (default 25)", default: 25 },
      },
      required: ["query"],
    },
    execute: async (args) => callProteusEngine("proteus_search_devices", args),
  },
  {
    name: "proteus_inspect_device",
    description:
      "Dynamically extract exact pin coordinates, directions (L/R/U/D), bounding box, multi-element gates, and hidden power pins for any Proteus device.",
    parameters: {
      type: "object",
      properties: {
        device: { type: "string", description: "Exact device name (e.g. '74LS74', '74LS160', '7SEG-BCD')" },
      },
      required: ["device"],
    },
    execute: async (args) => callProteusEngine("proteus_inspect_device", args),
  },
  {
    name: "proteus_build_circuit",
    description:
      "Build a complete Proteus 8.x .pdsprj schematic from a declarative JSON circuit specification (Sugiyama auto-layout + 50-thou A* obstacle-avoiding routing + 100% native .SDF netlist verification + VSM simulation + 300 DPI gridded canvas PNG export).",
    parameters: {
      type: "object",
      properties: {
        tag: { type: "string", description: "Output project base filename (e.g. 'fig4_mod7')" },
        title: { type: "string", description: "Schematic title" },
        out_dir: { type: "string", description: "Output directory path" },
        sim_seconds: { type: "number", description: "VSM simulation duration in seconds", default: 2.2 },
        components: {
          type: "array",
          description: "Array of {ref, device, part, properties}",
          items: { type: "object" },
        },
        nets: {
          type: "array",
          description: "Array of pin endpoint arrays, e.g. [['CLK1.OUT', 'U1.CLK']]",
          items: { type: "array", items: { type: "string" } },
        },
        power_pins: {
          type: "array",
          description: "Pins tied to local +5V (POWER) terminals",
          items: { type: "string" },
        },
        ground_pins: {
          type: "array",
          description: "Pins tied to local GND (GROUND) terminals",
          items: { type: "string" },
        },
      },
      required: ["tag", "out_dir", "components", "nets"],
    },
    execute: async (args) => callProteusEngine("proteus_build_circuit", args),
  },
  {
    name: "proteus_diagnose_project",
    description:
      "Reverse-parse any existing Proteus .pdsprj project file (ROOT.DSN/ROOT.CDB) to reconstruct its circuit topology, detect visual fake connections (unattached wires), floating control pins, reversed LED/7-seg polarity, and electrical contention, and output a red-circled annotated diagnostic PNG.",
    parameters: {
      type: "object",
      properties: {
        pdsprj_path: { type: "string", description: "Path to the .pdsprj file to inspect and diagnose" },
        reference_recipe: {
          type: "string",
          description: "Optional reference circuit ('fig1'..'fig6') for topology diff checking",
        },
        out_annotated_png: {
          type: "string",
          description: "Optional output path for the red-circled diagnostic PNG",
        },
      },
      required: ["pdsprj_path"],
    },
    execute: async (args) => callProteusEngine("proteus_diagnose_project", args),
  },
];

function apply(ctx) {
  // Support DeepSeek Harness (Cordis) tool registration conventions
  for (const tool of TOOLS) {
    if (typeof ctx.tool === "function") {
      ctx.tool(tool);
    } else if (ctx.tools && typeof ctx.tools.register === "function") {
      ctx.tools.register(tool.name, tool);
    }
  }
}

module.exports = {
  name: "dsh-proteus-auto",
  apply,
  TOOLS,
  callProteusEngine,
  MCP_SCRIPT,
};
