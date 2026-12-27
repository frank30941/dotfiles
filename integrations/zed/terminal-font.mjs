// Copyright (c) 2026 frank30941
// Keep Zed's private JSONC file in place. Only the terminal font is managed.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { randomUUID } from "node:crypto";

const source = new URL("../../config/zed/terminal.json", import.meta.url);
const file = path.join(os.homedir(), ".config/zed/settings.json");

function check(condition) {
  if (!condition) throw new Error();
}

// Validate JSONC without reserializing it. Token offsets refer to the original text.
function update(text, font) {
  const tokens = [];
  const pattern = /"(?:[^"\\]|\\.)*"|\/\/[^\r\n]*|\/\*[\s\S]*?\*\/|\S/g;
  const clean = text.replace(pattern, (token, index) => {
    if (token.startsWith("//") || token.startsWith("/*")) return " ".repeat(token.length);
    tokens.push({ token, index });
    return token;
  });
  const chars = clean.split("");
  for (const [i, { token, index }] of tokens.entries()) {
    if (token === "," && ["}", "]"].includes(tokens[i + 1]?.token)) {
      check(!["{", "["].includes(tokens[i - 1]?.token));
      chars[index] = " ";
    }
  }
  JSON.parse(chars.join(""));
  check(tokens[0]?.token === "{");

  // Search only immediate object members. Refuse ambiguous duplicate keys.
  function member(start, key) {
    let depth = 0;
    let found;
    for (let i = start + 1; i < tokens.length; i++) {
      const token = tokens[i].token;
      if (token === "}" && depth === 0) break;
      if (depth === 0 && tokens[i + 1]?.token === ":" && JSON.parse(token) === key) {
        check(found === undefined);
        found = i + 2;
      }
      if ("[{".includes(token)) depth++;
      if ("]}".includes(token)) depth--;
    }
    return found;
  }

  function insert(start, key, value) {
    const pos = tokens[start].index + 1;
    const comma = tokens[start + 1].token === "}" ? "" : ",";
    const entry = JSON.stringify(key) + ": " + JSON.stringify(value);
    return text.slice(0, pos) + entry + comma + text.slice(pos);
  }

  const terminal = member(0, "terminal");
  if (terminal === undefined) return insert(0, "terminal", { font_family: font });
  check(tokens[terminal].token === "{");
  const field = member(terminal, "font_family");
  if (field === undefined) return insert(terminal, "font_family", font);
  const { token: old, index } = tokens[field];
  check(old.startsWith('"'));
  if (JSON.parse(old) === font) return text;
  return text.slice(0, index) + JSON.stringify(font) + text.slice(index + old.length);
}

function main() {
  const mode = process.argv[2];
  check(process.argv.length === 3 && ["check", "apply"].includes(mode));
  const { font_family: font } = JSON.parse(fs.readFileSync(source, "utf8"));
  check(typeof font === "string" && font.trim());
  const dir = path.dirname(file);
  if (fs.existsSync(dir)) check(fs.realpathSync(dir) === dir);
  const stat = fs.lstatSync(file, { throwIfNoEntry: false });
  check(!stat || (stat.isFile() && stat.nlink === 1));
  const original = stat ? fs.readFileSync(file) : Buffer.from("{}\n");
  const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(original);
  const next = update(text, font);
  if (text === next) return console.log("Zed terminal font OK");
  if (mode === "check") {
    console.log("Zed terminal font needs apply");
    process.exitCode = 1;
    return;
  }
  check(update(next, font) === next);
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  check(fs.realpathSync(dir) === dir);
  const temp = path.join(dir, ".terminal-" + randomUUID());
  fs.writeFileSync(temp, next, { flag: "wx", mode: 0o600 });
  try {
    if (stat) {
      check(fs.lstatSync(file).ino === stat.ino && fs.readFileSync(file).equals(original));
      fs.renameSync(temp, file);
    } else {
      fs.linkSync(temp, file);
    }
  } finally {
    fs.rmSync(temp, { force: true });
  }
  console.log("Zed terminal font applied");
}

try {
  main();
} catch {
  console.error("Cannot manage Zed terminal font. Check arguments, JSONC and file permissions.");
  process.exitCode = 2;
}
