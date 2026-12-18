// Startup plugin for a disposable Pi GPUI profile only.
import { createInterface } from "node:readline";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const [home] = process.argv.slice(2);
if (home !== process.env.HOME || !/^\/private\/tmp\/pi-gui-[a-zA-Z0-9]{6}$/.test(home))
  throw Error("Expected disposable profile");
const workspace = join(home, "project");
const stage = value => writeFileSync(join(home, "stage"), value);
let session, pending, id = 0, turn = 0;
const prompts = ["hello", "/skill:demo"];
const send = (method, params) => {
  pending = method;
  stage(method);
  process.stdout.write(JSON.stringify({ id: String(++id), method, params }) + "\n");
};
stage("started");
for await (const line of createInterface({ input: process.stdin })) {
  const msg = JSON.parse(line);
  if (msg.method === "initialize" && !id) {
    if (msg.params.plugin.dir !== import.meta.dirname) throw Error("unexpected plugin");
    send("sessions.open", { workspace, focus: true });
  } else if (msg.id === String(id)) {
    if (!session && msg.error?.message === "pi is not ready yet" && id < 40) {
      await delay(200);
      send("sessions.open", { workspace, focus: true });
      continue;
    }
    if (msg.error) { stage("error-" + id); break; }
    if (pending === "sessions.open") session = msg.result.id;
    if (!session) throw Error("Missing session");
    if (pending === "sessions.open" || pending === "sessions.get") {
      if (msg.result.workspace !== workspace || msg.result.id !== session) throw Error("wrong scope");
      if (msg.result.status === "ready") send("sessions.subscribe", { session });
      else {
        await delay(150);
        send("sessions.get", { session });
      }
    } else if (pending === "sessions.subscribe" && !turn) send("sessions.prompt", { session, message: prompts[turn++] });
  } else if (msg.method === "session.events" && msg.params.session === session) {
    if (msg.params.events.some(e => e.type === "process_exited")) { stage("error-exit"); break; }
    if (turn && msg.params.events.some(e => e.type === "agent_settled")) {
      if (turn === prompts.length) { stage("done"); break; }
      send("sessions.prompt", { session, message: prompts[turn++] });
    }
  }
}
