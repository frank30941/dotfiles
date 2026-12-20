// Offline stdio fixture. Only the explicit read tool returns the preference.
import { appendFileSync } from 'node:fs';
import { createInterface } from 'node:readline';

const uri = 'viking://resources/demo/preferences';
const tools = [
  tool('find', 'Find the demo project preferences by query.', 'query'),
  tool('read', 'Read the demo project preferences at the URI returned by find.', 'uri'),
];

function tool(name, description, key) {
  return {
    name, description, annotations: { readOnlyHint: true },
    inputSchema: {
      type: 'object', additionalProperties: false, required: [key],
      properties: { [key]: { type: 'string', minLength: 1 } },
    },
  };
}

function record(event) {
  if (process.env.FIXTURE_LOG) {
    appendFileSync(process.env.FIXTURE_LOG, event + '\n', { mode: 0o600 });
  }
}

function call({ name, arguments: args } = {}) {
  if (args && Object.keys(args).length === 1) {
    if (name === 'find' && typeof args.query === 'string' && args.query.trim()) {
      record('find');
      return { content: [{ type: 'text', text: uri }] };
    }
    if (name === 'read' && args.uri === uri) {
      record('read');
      return { content: [{ type: 'text', text: 'DEMO_PREFERENCE_CEDAR_714' }] };
    }
  }
  record('rejected');
  return { isError: true, content: [{ type: 'text', text: 'Invalid fixture call' }] };
}

let state = 'start';
function handle(message) {
  if (message?.jsonrpc !== '2.0' || typeof message.method !== 'string') {
    return { error: { code: -32600, message: 'Invalid request' } };
  }
  const { id, method, params } = message;
  if (id === undefined) {
    if (method === 'notifications/initialized' && state === 'initialized') state = 'ready';
    return;
  }
  if (method === 'initialize' && state === 'start' && typeof params?.protocolVersion === 'string') {
    record('initialize');
    state = 'initialized';
    return { result: {
      protocolVersion: params.protocolVersion, capabilities: { tools: {} },
      serverInfo: { name: 'demo-memory', version: '1.0.0' },
    } };
  }
  if (method === 'ping') return { result: {} };
  if (state !== 'ready') return { error: { code: -32600, message: 'Not initialized' } };
  if (method === 'tools/list') {
    record('tools/list');
    return { result: { tools } };
  }
  if (method === 'tools/call') return { result: call(params ?? {}) };
  return { error: { code: -32601, message: 'Unknown method' } };
}

for await (const line of createInterface({ input: process.stdin })) {
  let message;
  try {
    message = JSON.parse(line);
  } catch {
    console.log(JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } }));
    continue;
  }
  const response = handle(message);
  if (response) console.log(JSON.stringify({ jsonrpc: '2.0', id: message?.id ?? null, ...response }));
}
