// Validate synthetic Responses requests without including their contents in failures.
import assert from "node:assert/strict";

export const prefix = "mcp__openviking_readonly__";
export const uri = "viking://resources/demo/preferences";
export const memory = "DEMO_PREFERENCE_CEDAR_714";
export const header = "---\nname: demo\ndescription: PROBE_INDEX\n---\n";

export function checkRequest(data, turn, exposure, events, instructions) {
  const deferred = exposure === "deferred";
  const findTurn = deferred ? 4 : 3;
  const raw = JSON.stringify(data);
  const count = marker => raw.split(JSON.stringify(marker).slice(1, -1)).length - 1;
  if (turn === 1) assert.doesNotMatch(raw, /worktree=\S+ node=\S+ python3=\S+ uv=\S+ pnpm=\S+/, "unexpected startup summary");
  for (const marker of [...instructions, "PROBE_INDEX"])
    assert.equal(count(marker), 1, "missing or duplicated startup context");
  assert.equal(count("PROBE_BODY"), Number(turn >= 2), "skill body");
  assert.equal(count("PROBE_GUIDE"), Number(turn >= 3), "guide");
  assert.equal(count(memory), Number(turn === findTurn + 2), "memory");
  assert.equal(count(uri), Math.max(0, turn - findTurn), "preference URI");

  const names = data.tools.map(t => t.name);
  const visible = !deferred || turn >= findTurn;
  for (const name of ["find", "read"]) {
    assert.equal(names.filter(n => n === prefix + name).length, Number(visible), "MCP declaration");
    if (!visible) assert.equal(count(prefix + name), 0, "early MCP name");
  }
  if (deferred) assert.ok(names.includes("tool_search"));
  const sequence = ["initialize", "tools/list", "find", "read"];
  assert.deepEqual(events, sequence.slice(0, turn < findTurn ? Math.min(events.length, 2) : 2 + turn - findTurn));
  if (turn >= 3) {
    const last = data.input.at(-1);
    assert.ok(last.type === "function_call_output" && last.call_id === "call_" + (turn - 1), "tool result");
    const marker = turn === 3 ? "PROBE_GUIDE" : turn === findTurn ? prefix + "find"
      : turn === findTurn + 1 ? uri : memory;
    assert.ok(JSON.stringify(last.output).includes(marker), "wrong tool output");
  }
}
