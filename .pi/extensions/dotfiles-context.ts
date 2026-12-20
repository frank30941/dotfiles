import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { execFile } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";

const run = promisify(execFile);
const fallback = "worktree=unknown node=unknown python3=unknown uv=unknown pnpm=unknown";
// Validate the process boundary before passing any text to the agent.
const source = "(?:mise-only|mise-wrapper|mise-shim|mise-install|user-bin|homebrew|system|nix|virtualenv|missing|unknown)";
const summary = new RegExp(
  `^worktree=(?:dotfiles|other|none|unknown) node=${source} python3=${source} uv=${source} pnpm=${source}$`,
);

export default function dotfilesContext(pi: ExtensionAPI) {
  let pending: { content?: string } | undefined;
  pi.on("session_start", async (event, ctx) => {
    pending = undefined;
    if (!["startup", "new", "resume"].includes(event.reason)) return;
    // A new session can replace this slot while the process is still running.
    const slot: { content?: string } = {};
    pending = slot;
    const script = join(homedir(), ".dotfiles/bin/dotfiles");
    try {
      const result = await run("/opt/homebrew/bin/python3", ["-IB", script, "context", "--summary"], {
        cwd: ctx.cwd, timeout: 5000, maxBuffer: 4096,
        env: {
          HOME: homedir(), PATH: process.env.PATH,
          MISE_DATA_DIR: process.env.MISE_DATA_DIR, VIRTUAL_ENV: process.env.VIRTUAL_ENV,
        },
      });
      const line = result.stdout.replace(/\r?\n$/, "");
      slot.content = summary.test(line) ? line : fallback;
    } catch {
      slot.content = fallback;
    }
  });

  pi.on("before_agent_start", () => {
    const content = pending?.content;
    pending = undefined;
    if (!content) return;
    return { message: { customType: "dotfiles-context", content, display: false } };
  });
}
