// Probe one allowed and one forbidden loopback listener, never the Internet.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { createConnection } from "node:net";
import { join } from "node:path";
const [guard, allowed, denied] = process.argv.slice(2);
const blocked = err => err.code === "EPERM" || err.code === "EACCES";
assert.throws(() => readFileSync(join(guard, "guard")), blocked);
assert.throws(() => writeFileSync(join(guard, "other"), "test"), blocked);
writeFileSync("local", "test");
function connect(port) {
  return new Promise((resolve, reject) => {
    const socket = createConnection(+port, "127.0.0.1", () => { socket.destroy(); resolve(); });
    socket.on("error", reject);
  });
}
await assert.rejects(connect(denied), blocked);
await connect(allowed);
