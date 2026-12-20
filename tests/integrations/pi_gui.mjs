// Opt-in macOS integration. Only the synthetic model may receive requests.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { once } from "node:events";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

import { checkRequest, header, prefix, summary, uri } from "./pi_gui_checks.mjs";

const exposure = process.argv[3] ?? "deferred";
assert.ok(["deferred", "direct"].includes(exposure));
const here = import.meta.dirname;
const root = dirname(dirname(here));
const app = process.argv[2];
assert.ok(app && process.platform === "darwin" && process.arch === "arm64",
  "Usage on Apple silicon: node tests/integrations/pi_gui.mjs --guard | /private/tmp/.../Pi\ GPUI.app [direct|deferred]");
const node = realpathSync(process.execPath);
const pi = realpathSync(execFileSync("/opt/homebrew/bin/mise", ["which", "pi"], {
  cwd: root, encoding: "utf8", env: { HOME: homedir(), PATH: "/usr/bin:/bin",
    MISE_NO_ENV: "1", MISE_NO_HOOKS: "1", MISE_AUTO_INSTALL: "0", MISE_OFFLINE: "1" },
}).trim());
const installations = join(homedir(), ".local/share/mise/installs");
assert.ok(node.startsWith(installations + "/node/") && node.endsWith("/bin/node"));
assert.ok(pi.startsWith(installations + "/npm-earendil-works-pi-coding-agent/") && pi.endsWith("/node_modules/.bin/pi"));
const text = file => readFileSync(file, "utf8");
const home = mkdtempSync("/private/tmp/pi-gui-");
const guard = mkdtempSync("/private/tmp/pi-guard-");
const agent = join(home, ".pi/agent");
const plugin = join(home, "Library/Application Support/pi-gpui/plugins/probe");
const log = join(home, "mcp.log");
const guide = join(agent, "skills/demo/guide.md");
const key = randomUUID();
const steps = [null, ["read", { path: guide }]];
if (exposure === "deferred") steps.push(["tool_search", { query: "project preferences" }]);
steps.push([prefix + "find", { query: "project preferences" }], [prefix + "read", { uri }], null);
const instructions = ["agent-config/AGENTS.md", "AGENTS.md"].map(file => text(join(root, file)));

function profile(port) {
  for (const dir of [plugin, join(home, "project"), join(home, ".dotfiles/bin"), dirname(guide), join(agent, "extensions")])
    mkdirSync(dir, { recursive: true });
  const json = (file, data) => writeFileSync(file, JSON.stringify(data));
  copyFileSync(join(here, "pi_gui_plugin.mjs"), join(plugin, "probe.mjs"));
  copyFileSync(join(here, "pi_gui_mcp.mjs"), join(home, "mcp.mjs"));
  json(join(plugin, "plugin.json"), { id: "probe", name: "Probe", version: "0.1.0", protocol: 1,
    activation: "startup", permissions: ["sessions"], run: [node, join(plugin, "probe.mjs"), home] });
  json(join(agent, "models.json"), { providers: { fixture: { baseUrl: "http://127.0.0.1:" + port + "/v1",
    api: "openai-responses", apiKey: key, models: [{ id: "gpt-5" }] } } });
  json(join(agent, "settings.json"), { defaultProvider: "fixture", defaultModel: "gpt-5", retry: { enabled: false } });
  json(join(agent, "mcp.json"), { mcpServers: { openviking_readonly: { command: node,
    args: [join(home, "mcp.mjs")], env: { FIXTURE_LOG: log }, exposure } } });
  copyFileSync(join(root, "agent-config/AGENTS.md"), join(agent, "AGENTS.md"));
  copyFileSync(join(root, "AGENTS.md"), join(home, "project/AGENTS.md"));
  copyFileSync(join(root, ".pi/extensions/dotfiles-context.ts"), join(agent, "extensions/context.ts"));
  writeFileSync(join(home, ".dotfiles/bin/dotfiles"), 'print("' + summary + '")\n');
  writeFileSync(join(agent, "skills/demo/SKILL.md"), header + "PROBE_BODY [guide](guide.md)\n");
  writeFileSync(guide, "PROBE_GUIDE");
}

function launch(port) {
  const env = { HOME: home, CFFIXED_USER_HOME: home, TMPDIR: home, ZDOTDIR: home, SHELL: "/usr/bin/false",
    PI_EXECUTABLE: pi, PI_CODING_AGENT_DIR: agent, PI_OFFLINE: "1", PATH: dirname(node) + ":/usr/bin:/bin" };
  const rules = text(join(here, "pi_gui.sb")).replace("PORT", String(port));
  const args = ["-D", "TMP=" + home, "-D", "PRIVATE=" + homedir(), "-D", "GUARD=" + guard,
    "-D", "PI=" + resolve(dirname(pi), "../.."), "-D", "NODE=" + resolve(dirname(node), ".."),
    "-p", rules];
  const probe = join(home, "guard.mjs");
  copyFileSync(join(here, "pi_gui_guard.mjs"), probe);
  writeFileSync(join(guard, "guard"), "test");
  execFileSync("/usr/bin/sandbox-exec", [...args, node, probe, guard, String(port), String(other.address().port)],
    { cwd: home, env, timeout: 5000 });
  console.log("PASS: sandbox file and network boundaries");
  if (process.argv[2] === "--guard") return;
  const binary = realpathSync(join(app, "Contents/MacOS/pi-gpui"));
  assert.ok(binary.startsWith("/private/tmp/"));
  execFileSync("/usr/bin/codesign", ["--verify", "--strict", "-R=identifier \"dev.pi-gpui.app\" and anchor apple generic and certificate leaf[subject.OU] = \"G5K3YQC328\"", app]);
  assert.equal(createHash("sha256").update(readFileSync(binary)).digest("hex"),
    "267a80440047eaf5cc2cf65c53b8819cd42537996adfa8820f0559fc5cf71027");
  const compat = JSON.parse(execFileSync("/usr/bin/sandbox-exec", [...args, binary, "--pi-compat"], { cwd: home, env, timeout: 5000 }));
  assert.equal(compat.app, "0.2.36");
  return spawn("/usr/bin/sandbox-exec", [...args, binary], { detached: true, cwd: home, env, stdio: "ignore" });
}

const other = createServer();
let turn = 0, failure;
const server = createServer(async (req, res) => {
  if (req.headers.authorization !== "Bearer " + key) return res.writeHead(403).end();
  if (req.method !== "POST" || req.url !== "/v1/responses" || turn >= steps.length) {
    failure = Error("Unexpected model request");
    return res.writeHead(400).end();
  }
  let raw = "";
  req.setEncoding("utf8");
  for await (const chunk of req) {
    raw += chunk;
    if (raw.length > 1024 * 1024) {
      failure = Error("Oversized fixture request");
      return res.writeHead(413).end();
    }
  }
  const step = steps[turn++];
  try {
    const events = existsSync(log) ? text(log).trim().split("\n") : [];
    checkRequest(JSON.parse(raw), turn, exposure, events, instructions.map(s => s.trimEnd()));
    console.log(exposure, "request", turn, Buffer.byteLength(raw), "B", events.join(","));
  } catch (error) {
    failure = error;
    return res.writeHead(400).end();
  }
  const item = step ? { type: "function_call", id: "fc_" + turn, call_id: "call_" + turn,
    name: step[0], arguments: JSON.stringify(step[1]), status: "completed" }
    : { type: "message", role: "assistant", id: "msg_" + turn, status: "completed",
      content: [{ type: "output_text", text: "OK", annotations: [] }] };
  const response = { id: "resp_" + turn, object: "response", model: "gpt-5", status: "completed",
    output: [item], usage: { input_tokens: 1, output_tokens: 1, total_tokens: 2 } };
  res.writeHead(200, { "content-type": "text/event-stream" });
  for (const event of [{ type: "response.output_item.done", item, output_index: 0 }, { type: "response.completed", response }])
    res.write("event: " + event.type + "\ndata: " + JSON.stringify(event) + "\n\n");
  res.end();
});

let child;
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.once(signal, () => { failure = Error("Interrupted"); });
}
async function run() {
  other.listen(0, "127.0.0.1");
  await once(other, "listening");
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  const budget = JSON.parse(execFileSync("/opt/homebrew/bin/python3", ["-IB", join(root, "tests/agents/context_budget.py")],
    { encoding: "utf8" }).split("\n")[0]);
  assert.ok(Buffer.byteLength(summary + "\n") <= budget.summary_reserve);
  const startup = Buffer.byteLength(instructions.join("") + header) + budget.summary_reserve;
  console.log("fixture sources", startup, "B /", budget.budget_bytes, "B");
  if (startup > budget.budget_bytes || budget.review) console.warn("Review startup budget");
  profile(port);
  child = launch(port);
  if (!child) return;
  let stage;
  for (let i = 0; i < 120 && child.exitCode === null && !child.signalCode; i++) {
    await delay(100);
    if (failure) throw failure;
    if (existsSync(join(home, "stage"))) stage = text(join(home, "stage"));
    if (stage === "done" || stage?.startsWith("error")) break;
  }
  console.log({ stage, exit: child.exitCode, signal: child.signalCode, turn });
  assert.equal(stage, "done");
  assert.equal(turn, steps.length);
  assert.equal(text(log), "initialize\ntools/list\nfind\nread\n");
}
try {
  await run();
} catch (error) {
  // Process errors can include the launch environment or local paths.
  console.error("FAIL", error.code ?? error.name, "at request", turn);
  process.exitCode = 1;
} finally {
  other.close();
  other.closeAllConnections();
  server.close();
  server.closeAllConnections();
  if (child?.pid && child.exitCode === null && !child.signalCode) {
    process.kill(-child.pid, "SIGKILL");
    await once(child, "exit");
  }
  rmSync(guard, { recursive: true, force: true });
  rmSync(home, { recursive: true, force: true });
}
