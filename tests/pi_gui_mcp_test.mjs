import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

const uri = 'viking://resources/demo/preferences';
const marker = 'DEMO_PREFERENCE_CEDAR_714';
const init = { id: 0, method: 'initialize', params: { protocolVersion: '2025-11-25' } };
const ready = { method: 'notifications/initialized' };
const call = (id, name, args) => ({ id, method: 'tools/call', params: { name, arguments: args } });

function run(requests) {
  const directory = mkdtempSync(join(tmpdir(), 'demo-memory-'));
  try {
    const log = join(directory, 'events');
    const input = requests.map(request => JSON.stringify({ jsonrpc: '2.0', ...request })).join('\n');
    const child = spawnSync(process.execPath, [join(import.meta.dirname, 'pi_gui_mcp.mjs')], {
      cwd: directory, env: { FIXTURE_LOG: log }, input, encoding: 'utf8', timeout: 5000,
    });
    assert.equal(child.status, 0, child.stderr);
    assert.equal(child.stderr, '');
    return {
      responses: child.stdout.trim().split('\n').map(line => JSON.parse(line)),
      events: readFileSync(log, 'utf8').trim().split('\n'),
    };
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

test('discovery and search reveal only the URI, read returns the preference', () => {
  const { responses, events } = run([
    init, ready, { id: 1, method: 'tools/list' },
    call(2, 'find', { query: 'demo project preferences' }), call(3, 'read', { uri }),
  ]);
  assert.deepEqual(events, ['initialize', 'tools/list', 'find', 'read']);
  assert.deepEqual(responses.map(r => r.id), [0, 1, 2, 3]);
  assert.equal(responses[0].result.protocolVersion, init.params.protocolVersion);
  assert.deepEqual(responses[1].result.tools.map(t => [t.name, t.inputSchema.required]),
    [['find', ['query']], ['read', ['uri']]]);
  assert.equal(responses[2].result.content[0].text, uri);
  assert.ok(!JSON.stringify(responses.slice(0, 3)).includes(marker));
  assert.equal(responses[3].result.content[0].text, marker);
});

test('rejects premature reads, foreign URIs, extra arguments and writes without logging input', () => {
  const { responses, events } = run([
    init, call(1, 'read', { uri }), ready,
    call(2, 'read', { uri: 'viking://resources/other' }), call(3, 'read', { uri, extra: true }),
    call(4, 'write', { uri }), call(5, 'find', { query: ' ' }),
    { method: 'tools/call', params: { name: 'read', arguments: { uri } } },
  ]);
  assert.deepEqual(events, ['initialize', 'rejected', 'rejected', 'rejected', 'rejected']);
  assert.equal(responses.length, 6);
  assert.equal(responses[1].error.code, -32600);
  for (const response of responses.slice(2)) assert.equal(response.result.isError, true);
  assert.ok(!JSON.stringify(responses).includes(marker));
});
