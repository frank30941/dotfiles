import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { execFile } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";

const run = promisify(execFile);

export default function dotfilesContext(pi: ExtensionAPI) {
  let pending: string | undefined;
  pi.on("session_start", async (event, ctx) => {
    pending = undefined;
    if (!["startup", "new", "resume"].includes(event.reason)) return;
    const script = join(homedir(), ".dotfiles/bin/dotfiles");
    try {
      const result = await run("/opt/homebrew/bin/python3", ["-IB", script, "context", "--summary"], {
        cwd: ctx.cwd, timeout: 5000, maxBuffer: 4096,
      });
      pending = result.stdout.trim();
    } catch {
      pending = "worktree=unknown node=unknown python3=unknown uv=unknown pnpm=unknown";
    }
  });

  pi.on("before_agent_start", () => {
    if (!pending) return;
    const content = pending;
    pending = undefined;
    return { message: { customType: "dotfiles-context", content, display: false } };
  });
}
