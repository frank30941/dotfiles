// Copyright (c) 2026 frank30941
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const cli = fileURLToPath(new URL("../../integrations/zed/terminal-font.mjs", import.meta.url));
const font = "Hack Nerd Font Mono";

function fixture(t) {
  const home = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "zed-test-")));
  t.after(() => fs.rmSync(home, { recursive: true }));
  const file = path.join(home, ".config/zed/settings.json");
  function run(mode, status = 0) {
    const result = spawnSync(process.execPath, [cli, mode], {
      env: { HOME: home }, encoding: "utf8",
    });
    assert.equal(result.status, status, result.stderr);
    assert.doesNotMatch(result.stdout + result.stderr, /synthetic/);
  }
  return { file, run };
}

test("check is read-only and apply creates a private file", t => {
  const { file, run } = fixture(t);
  run("check", 1);
  assert(!fs.existsSync(file));
  run("apply");
  assert.deepEqual(JSON.parse(fs.readFileSync(file)), { terminal: { font_family: font } });
  assert.equal(fs.statSync(file).mode & 0o777, 0o600);
  run("check");
});

test("change just the target string and leave matching files untouched", t => {
  const { file, run } = fixture(t);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const input = [
    '{ // "terminal": {}',
    '  "profiles": [{"terminal": {"font_family": "synthetic"}}],',
    '  "buffer_font_family": "synthetic",',
    '  "terminal": { /* keep */ "font_size": 14, "font_family": "old", },',
    '  "sample": "https://example.org/*x*/,}",',
    '}',
  ].join("\r\n");
  fs.writeFileSync(file, input);
  run("check", 1);
  assert.equal(fs.readFileSync(file, "utf8"), input);
  run("apply");
  assert.equal(fs.readFileSync(file, "utf8"), input.replace("old", font));
  const before = fs.statSync(file);
  run("apply");
  assert.equal(fs.statSync(file).ino, before.ino);
  assert.equal(fs.statSync(file).mtimeMs, before.mtimeMs);
});

test("add missing members without losing sibling settings", t => {
  const { file, run } = fixture(t);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  for (const initial of [{}, { terminal: { font_size: 15 } }]) {
    initial.theme = "synthetic";
    fs.writeFileSync(file, JSON.stringify(initial));
    run("apply");
    initial.terminal ??= {};
    initial.terminal.font_family = font;
    assert.deepEqual(JSON.parse(fs.readFileSync(file)), initial);
  }
});

test("reject unsafe targets and invalid or ambiguous settings without overwriting", t => {
  const { file, run } = fixture(t);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  for (const input of ['{"synthetic":', '{,}', '{"terminal":false}',
    '{"terminal":{},"terminal":{}}', '{"terminal":{"font_family":"a","font_family":"b"}}']) {
    fs.writeFileSync(file, input);
    run("apply", 2);
    assert.equal(fs.readFileSync(file, "utf8"), input);
  }
  fs.renameSync(file, file + ".local");
  fs.symlinkSync(file + ".local", file);
  run("apply", 2);
  assert(fs.lstatSync(file).isSymbolicLink());
});
