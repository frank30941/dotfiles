import assert from "node:assert/strict";
import { test } from "node:test";
import { checkRequest, memory, prefix, uri } from "./pi_gui_checks.mjs";

const rules = ["shared", "project"];
const catalogue = ["initialize", "tools/list"];
const tools = ["find", "read"].map(name => ({ name: prefix + name }));
const first = {
  instructions: [...rules, "PROBE_INDEX"].join("\n"),
  tools: [{ name: "tool_search" }],
  input: [{ content: "hello" }],
};
function verify(data, turn = 1, events = catalogue) {
  checkRequest(data, turn, "deferred", events, rules);
}

test("deferred discovery allows connection but no initial tool declarations or data", () => {
  verify(first, 1, []);
  verify(first);
  checkRequest({ ...first, tools }, 1, "direct", catalogue, rules);
  assert.throws(() => verify({ ...first, tools: first.tools.concat(tools) }), /MCP declaration/);
  assert.throws(() => verify(first, 1, [...catalogue, "find"]), assert.AssertionError);
  for (const extra of ["PROBE_INDEX", "PROBE_BODY", "PROBE_GUIDE", memory, uri, prefix + "read"])
    assert.throws(() => verify({ ...first, extra }), assert.AssertionError);
});

test("rejects a startup summary in either exposure mode", () => {
  const extra = "worktree=none node=system python3=system uv=missing pnpm=missing";
  assert.throws(() => verify({ ...first, extra }), /unexpected startup summary/);
  assert.throws(() => checkRequest({ ...first, tools, extra }, 1, "direct", catalogue, rules),
    /unexpected startup summary/);
});

test("one body, then one guide in the matching read result", () => {
  const skill = { ...first, input: [{ content: "PROBE_BODY" }] };
  verify(skill, 2);
  assert.throws(() => verify(first, 2), /skill body/);
  const result = { type: "function_call_output", call_id: "call_2", output: "PROBE_GUIDE" };
  const guide = { ...skill, input: skill.input.concat(result) };
  verify(guide, 3);
  assert.throws(() => verify({ ...guide, extra: "PROBE_GUIDE" }, 3), /guide/);
  assert.throws(() => verify({ ...guide, input: skill.input.concat({ ...result, call_id: "other" }) }, 3), /tool result/);
});

test("only a matching find and read can expose memory", () => {
  const data = { ...first, tools: first.tools.concat(tools), input: [{ content: "PROBE_BODY PROBE_GUIDE" }] };
  const append = (id, output) => data.input.push({ type: "function_call_output", call_id: "call_" + id, output });
  append(3, prefix + "find");
  verify(data, 4);
  append(4, uri);
  const found = catalogue.concat("find");
  verify(data, 5, found);
  assert.throws(() => verify({ ...data, extra: memory }, 5, found), /memory/);
  data.input.push({ arguments: uri });
  append(5, memory);
  verify(data, 6, found.concat("read"));
  assert.throws(() => verify(data, 6, found), assert.AssertionError);
  data.input.at(-1).output = "";
  assert.throws(() => verify({ ...data, extra: memory }, 6, found.concat("read")), /wrong tool output/);
});
