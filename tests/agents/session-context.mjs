import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import registerPi from "../../.pi/extensions/dotfiles-context.ts";

const root = fileURLToPath(new URL("../../", import.meta.url));
const { hooks } = JSON.parse(readFileSync(join(root, ".codex/hooks.json"), "utf8"));
const fallback = "worktree=unknown node=unknown python3=unknown uv=unknown pnpm=unknown";
// Never hand an unchecked command from the working tree to a shell.
const reviewedCommand = '/opt/homebrew/bin/python3 -IB "$HOME/.dotfiles/bin/dotfiles" context --summary 2>/dev/null'
  + ` || printf '%s\\n' '${fallback}'`;
assert.equal(hooks.SessionStart.length, 1);
assert.equal(hooks.SessionStart[0].hooks.length, 1);
assert.ok(hooks.SessionStart[0].hooks[0].command === reviewedCommand, "Review the SessionStart command");
const home = mkdtempSync(join(tmpdir(), "private-path-canary-"));
const originalHome = process.env.HOME;
const originalPath = process.env.PATH;
try {
  process.env.HOME = home;
  process.env.PATH = join(home, ".local/bin");
  const git = (args) => execFileSync("/usr/bin/git", args, {
    env: { HOME: home, PATH: "/usr/bin:/bin", TMPDIR: home,
      GIT_CONFIG_GLOBAL: "/dev/null", GIT_CONFIG_NOSYSTEM: "1" },
  });
  mkdirSync(process.env.PATH, { recursive: true });
  writeFileSync(join(process.env.PATH, "node"), "#!/bin/sh\nexit 99\n", { mode: 0o700 });
  symlinkSync(root, join(home, ".dotfiles"));
  const project = join(home, "private-project-canary");
  git(["init", "-q", "--template=", project]);
  git(["-C", project, "remote", "add", "origin", "https://private-remote.invalid/example"]);
  const custom = join(home, "private-tool-canary");
  mkdirSync(custom);
  writeFileSync(join(custom, "python3"), "#!/bin/sh\nexit 99\n", { mode: 0o700 });
  process.env.PATH += ":" + custom + ":" + join(root, "bin/mise-only");
  const hookEnv = () => ({
    HOME: process.env.HOME, PATH: process.env.PATH,
    DOTFILES_SYNTHETIC_SECRET: "private-environment-value-canary",
  });
  const events = new Map();
  registerPi({ on: (event, fn) => events.set(event, fn) });
  for (const [source, cwd, worktree] of [
    ["startup", join(root, "shell"), "dotfiles"],
    ["resume", project, "other"],
    ["startup", home, "none"],
  ]) {
    const expected = `worktree=${worktree} node=user-bin python3=unknown uv=mise-only pnpm=mise-only`;
    const handlers = hooks.SessionStart.filter(group => new RegExp(group.matcher).test(source))
      .flatMap(group => group.hooks);
    assert.equal(handlers.length, 1);
    const output = execFileSync("/bin/sh", ["-c", reviewedCommand], {
      cwd, env: hookEnv(), input: JSON.stringify({ hook_event_name: "SessionStart", source, cwd }), encoding: "utf8",
    });
    assert.equal(output, expected + "\n");
    assert.ok(Buffer.byteLength(output) <= 96);
    await events.get("session_start")({ reason: source }, { cwd });
    assert.deepEqual(events.get("before_agent_start")(), {
      message: { customType: "dotfiles-context", content: expected, display: false },
    });
    assert.equal(events.get("before_agent_start")(), undefined);
    console.log(`PASS Codex and Pi: ${source}`);
  }
  for (const source of ["new", "fork", "compact", "clear", "reload"]) {
    assert.ok(hooks.SessionStart.every(group => !new RegExp(group.matcher).test(source)));
  }
  await events.get("session_start")({ reason: "new" }, { cwd: root });
  assert.equal(events.get("before_agent_start")().message.content,
    "worktree=dotfiles node=user-bin python3=unknown uv=mise-only pnpm=mise-only");
  assert.equal(events.get("before_agent_start")(), undefined);
  // A later session must not inherit an unconsumed or still-running summary.
  await events.get("session_start")({ reason: "startup" }, { cwd: root });
  await events.get("session_start")({ reason: "reload" }, { cwd: root });
  assert.equal(events.get("before_agent_start")(), undefined);
  const previous = events.get("session_start")({ reason: "resume" }, { cwd: project });
  await events.get("session_start")({ reason: "fork" }, { cwd: root });
  await previous;
  assert.equal(events.get("before_agent_start")(), undefined);
  process.env.HOME = join(home, "missing-canary");
  const failed = execFileSync("/bin/sh", ["-c", reviewedCommand], {
    cwd: project, env: hookEnv(), encoding: "utf8",
  });
  assert.equal(failed, fallback + "\n");
  await events.get("session_start")({ reason: "resume" }, { cwd: project });
  assert.equal(events.get("before_agent_start")().message.content, fallback);
  assert.equal(events.get("before_agent_start")(), undefined);
  // Successful subprocesses can still return data outside the summary contract.
  const fake = join(home, "fake");
  mkdirSync(join(fake, ".dotfiles/bin"), { recursive: true });
  process.env.HOME = fake;
  for (const invalid of ["", "{}", fallback + "\nextra", fallback.replace("node=unknown", "node=unlisted")]) {
    writeFileSync(join(fake, ".dotfiles/bin/dotfiles"), `print(${JSON.stringify(invalid)})\n`);
    await events.get("session_start")({ reason: "new" }, { cwd: project });
    assert.equal(events.get("before_agent_start")()?.message.content, fallback);
    assert.equal(events.get("before_agent_start")(), undefined);
  }
} finally {
  process.env.HOME = originalHome;
  process.env.PATH = originalPath;
  rmSync(home, { recursive: true, force: true });
}
