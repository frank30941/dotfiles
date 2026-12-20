
import { constants, closeSync, fstatSync, lstatSync, openSync, readFileSync, realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { Writable } from 'node:stream';
import { fileURLToPath } from 'node:url';
import { createOpenVikingMcpProxy } from './vendor/mcp-proxy-core.mjs';

const MAX_LINE = 32 * 1024;
const MAX_RESPONSE = 1024 * 1024;
const VER = new Set(['2024-11-05', '2025-03-26', '2025-06-18', '2025-11-25']);
const EMPTY_LISTINGS = new Map([['resources/list', 'resources'], ['resources/templates/list', 'resourceTemplates']]);
const METHODS = new Set(['initialize', 'notifications/initialized', 'tools/list', 'tools/call', ...EMPTY_LISTINGS.keys()]);
const string = (maxLength, extra = {}) => ({ type: 'string', maxLength, ...extra });
const integer = (min, max) => ({ type: 'integer', minimum: min, maximum: max });
const uriType = string(2048, { pattern: '^viking://' });
const object = (properties, required = []) => ({ type: 'object', additionalProperties: false, properties, required });
const catalog = new Map([
  ['find', { name: 'find', description: 'Search OpenViking by query without session context.', inputSchema: object({
    query: string(3000), target_uri: uriType, limit: integer(1, 25),
  }, ['query']), annotations: { readOnlyHint: true } }],
  ['read', { name: 'read', description: 'Read a specific Viking URI; no writes or uploads.', inputSchema: object({
    uri: uriType, offset: integer(0, 1000000), limit: integer(1, 200),
  }, ['uri']), annotations: { readOnlyHint: true } }],
]);
function isObj(x) { return x !== null && typeof x === 'object' && !Array.isArray(x); }
function bounded(s, limit) { return typeof s === 'string' && s.length > 0 && s.length <= limit && !/[\x00-\x1f\x7f]/.test(s); }
function safeURI(s) {
  if (!bounded(s, 2048) || !s.startsWith('viking://')) return false;
  const tail = s.slice(9);
  return !/[?#%\\]/.test(tail) && !tail.includes('://') && !tail.split('/').some(x => x === '..' || x === '.');
}
function optionalInt(v, lo, hi) { return v === undefined || (Number.isSafeInteger(v) && v >= lo && v <= hi); }
function onlyFields(obj, keys) { return isObj(obj) && Object.keys(obj).every(k => keys.includes(k)); }
function requestFields(params, keys) {
  return onlyFields(params, [...keys, '_meta']) && (params._meta === undefined || isObj(params._meta));
}
function cleanArgs(name, a) {
  if (name === 'find' && onlyFields(a, ['query', 'target_uri', 'limit']) && bounded(a.query, 3000) &&
      (a.target_uri === undefined || safeURI(a.target_uri)) && optionalInt(a.limit, 1, 25)) {
    return { ...a, limit: a.limit ?? 10 };
  }
  if (name === 'read' && onlyFields(a, ['uri', 'offset', 'limit']) && safeURI(a.uri) &&
      optionalInt(a.offset, 0, 1000000) && optionalInt(a.limit, 1, 200)) {
    return { ...a, limit: a.limit ?? 80 };
  }
  return null;
}
function idOkay(id) { return Number.isSafeInteger(id) || bounded(id, 64); }
function bearerOkay(key) { return typeof key === 'string' && /^[A-Za-z0-9._~+\/-]{1,4096}={0,2}$/.test(key); }

function readPrivateJson(dir, filename) {
  const ds = lstatSync(dir);
  if (!ds.isDirectory() || ds.uid !== process.getuid() || (ds.mode & 0o777) !== 0o700 || realpathSync(dir) !== dir) throw Error('Unsafe local configuration');
  const path = join(dir, filename);
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const s = fstatSync(fd);
    if (!s.isFile() || s.uid !== process.getuid() || (s.mode & 0o777) !== 0o600 || s.size < 1 || s.size > 65536) throw Error('Unsafe local configuration');
    return JSON.parse(readFileSync(fd, 'utf8'));
  } finally { closeSync(fd); }
}

export function readLocalConfig() {
  const home = homedir();
  const pin = readPrivateJson(join(home, '.config/dotfiles-local-tools'), 'openviking.json');
  const origin = new URL(pin.origin);
  if (origin.protocol !== 'https:' || pin.origin !== origin.origin) throw Error('Invalid pinned HTTPS origin');
  const c = readPrivateJson(join(home, '.openviking'), 'ovcli.conf');
  if (!isObj(c) || ![origin.origin, origin.origin + '/'].includes(c.url) || !bearerOkay(c.api_key) ||
      c.root_api_key || c.account || c.user || c.auth_mode || c.extra_headers ||
      !onlyFields(c, ['url', 'api_key', 'root_api_key', 'account', 'user', 'output', 'output_format', 'language', 'timeout', 'echo_command'])) {
    throw Error('Unexpected local connection configuration');
  }
  return { secret: c.api_key, endpoint: origin.origin + '/mcp' };
}
function keyIn(value, key) {
  if (typeof value === 'string') return value.includes(key);
  if (Array.isArray(value)) return value.some(v => keyIn(v, key));
  if (isObj(value)) return Object.entries(value).some(([k, v]) => k.includes(key) || keyIn(v, key));
  return false;
}
async function boundedBody(res) {
  const type = res.headers.get('content-type')?.split(';', 1)[0]?.trim().toLowerCase();
  if (res.status === 202 || res.status === 204) {
    if (res.body) await res.body.cancel();
    return new Response(null, { status: res.status });
  }
  if (!res.ok || !['application/json', 'text/event-stream'].includes(type) || !res.body) {
    if (res.body) await res.body.cancel();
    return new Response(null, { status: res.ok ? 502 : res.status });
  }
  const reader = res.body.getReader();
  const parts = [];
  let bytes = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    bytes += value.byteLength;
    if (bytes > MAX_RESPONSE) {
      await reader.cancel();
      return new Response(null, { status: 502 });
    }
    parts.push(Buffer.from(value));
  }
  const headers = new Headers({ 'content-type': type });
  const session = res.headers.get('mcp-session-id');
  if (bounded(session, 256)) headers.set('mcp-session-id', session);
  return new Response(Buffer.concat(parts), { status: res.status, headers });
}
export function makeBridge({ input, output, secret, endpoint, fullTools = false, fetcher = globalThis.fetch }) {
  if (!bearerOkay(secret)) throw Error('Invalid credential shape');
  const pending = new Map();
  const advertised = new Set();
  const cursors = new Set();
  const toolAllowed = name => fullTools ? advertised.has(name) : catalog.has(name);
  const toolArgs = (name, args) => fullTools ? (args === undefined ? {} : isObj(args) ? args : null) : cleanArgs(name, args);
  let active = false;
  let initialized = false;
  let ready = false;
  let chain = Promise.resolve();
  const loggerFactory = () => ({ log() {}, error() {} });
  const put = m => output.write(JSON.stringify(m) + '\n');
  const fail = (id, code = -32601, message = 'Operation not allowed') => put({ jsonrpc: '2.0', id, error: { code, message } });
  function onLine(line) {
    if (!line.trim()) return;
    let m;
    try { m = JSON.parse(line); } catch { fail(null, -32700, 'Invalid JSON'); return; }
    const id = isObj(m) && idOkay(m.id) && !keyIn(m.id, secret) ? m.id : null;
    if (!isObj(m) || m.jsonrpc !== '2.0' || !METHODS.has(m.method) || keyIn(m, secret)) { fail(id); return; }
    let params;
    if (m.method === 'initialize') {
      if (id === null || active || !VER.has(m.params?.protocolVersion)) { fail(id); return; }
      active = true;
      params = { protocolVersion: m.params.protocolVersion, capabilities: {}, clientInfo: { name: 'OpenViking read-only local client', version: '1.0' } };
    } else if (m.method === 'notifications/initialized') {
      if (id !== null || !initialized || ready) { fail(id); return; }
      ready = true;
      params = {};
    } else if (!ready || id === null || pending.has(id) || pending.size >= 16) { fail(id); return; }
    else if (EMPTY_LISTINGS.has(m.method)) {
      if (m.params !== undefined && !requestFields(m.params, [])) { fail(id); return; }
      put({ jsonrpc: '2.0', id, result: { [EMPTY_LISTINGS.get(m.method)]: [] } });
      return;
    } else if (m.method === 'tools/list') {
      if (m.params !== undefined && !requestFields(m.params, fullTools ? ['cursor'] : [])) { fail(id); return; }
      const cursor = m.params?.cursor;
      if (cursor !== undefined && (!fullTools || !cursors.has(cursor))) { fail(id); return; }
      params = cursor === undefined ? {} : { cursor };
      if (fullTools && cursor === undefined) { advertised.clear(); cursors.clear(); }
    } else {
      if (!requestFields(m.params, ['name', 'arguments']) || !toolAllowed(m.params.name)) { fail(id); return; }
      const args = toolArgs(m.params.name, m.params.arguments);
      if (!args) { fail(id, -32602, 'Invalid tool parameters'); return; }
      params = { name: m.params.name, arguments: args };
    }
    if (id !== null) pending.set(id, m.method);
    const forwarded = { jsonrpc: '2.0', ...(id !== null ? { id } : {}), method: m.method, params };
    chain = chain.then(() => core.handleMessage(forwarded)).catch(() => {
      if (id !== null && pending.delete(id)) fail(id, -32000, 'OpenViking request could not be completed');
    });
  }
  const stdout = new Writable({ write(chunk, enc, cb) {
    try {
      const m = JSON.parse(chunk.toString('utf8'));
      if (!isObj(m) || !pending.has(m.id)) return cb();
      const method = pending.get(m.id);
      pending.delete(m.id);
      if (m.error || !isObj(m.result) || m.result.isError || keyIn(m, secret)) {
        fail(m.id, -32000, 'OpenViking request could not be completed');
        return cb();
      }
      let result;
      if (method === 'initialize') {
        if (!VER.has(m.result.protocolVersion)) { fail(m.id, -32000, 'Unsupported MCP protocol'); return cb(); }
        initialized = true;
        result = { protocolVersion: m.result.protocolVersion, capabilities: { tools: {} }, serverInfo: { name: fullTools ? 'openviking-full' : 'openviking-readonly', version: '1.0' } };
      } else if (method === 'tools/list') {
        const tools = m.result.tools;
        if (!Array.isArray(tools) || tools.length > 256) { fail(m.id, -32000, 'Invalid tool catalogue'); return cb(); }
        if (fullTools) {
          const names = new Set(tools.map(t => t?.name));
          const nextCursor = m.result.nextCursor;
          if (names.size !== tools.length || tools.some(t => !bounded(t?.name, 128) || t?.inputSchema?.type !== 'object') ||
              (nextCursor !== undefined && (!bounded(nextCursor, 2048) || cursors.has(nextCursor) || cursors.size >= 32))) {
            fail(m.id, -32000, 'Invalid tool catalogue');
            return cb();
          }
          for (const name of names) advertised.add(name);
          if (nextCursor !== undefined) cursors.add(nextCursor);
          result = nextCursor === undefined ? { tools } : { tools, nextCursor };
        } else {
          const available = [...catalog].filter(([name]) => tools.filter(t => t?.name === name && t?.inputSchema?.type === 'object').length === 1);
          if (available.length !== catalog.size) { fail(m.id, -32000, 'Read-only tool catalogue incomplete'); return cb(); }
          result = { tools: available.map(([, def]) => def) };
        }
      } else {
        result = m.result;
      }
      put({ jsonrpc: '2.0', id: m.id, result });
      return cb();
    } catch { return cb(); }
  } });
  const fetchImpl = async (url, init) => {
    if (String(url) !== endpoint) throw Error('Unexpected endpoint');
    if (init.method === 'DELETE') return new Response(null, { status: 204 });
    if (init.method !== 'POST' || typeof init.body !== 'string' || init.body.length > MAX_LINE) throw Error('Unexpected method');
    const msg = JSON.parse(init.body);
    if (!isObj(msg) || !METHODS.has(msg.method) || EMPTY_LISTINGS.has(msg.method) || keyIn(msg, secret)) throw Error('Unexpected protocol message');
    if (msg.method === 'tools/call' && (!toolAllowed(msg.params?.name) || !toolArgs(msg.params.name, msg.params.arguments))) throw Error('Advertised tool required');
    const source = new Headers(init.headers);
    const headers = new Headers({ authorization: 'Bearer ' + secret, 'content-type': 'application/json', accept: 'application/json, text/event-stream' });
    for (const name of ['mcp-session-id', 'mcp-protocol-version']) {
      const v = source.get(name);
      if (bounded(v, 256) && !v.includes(secret)) headers.set(name, v);
    }
    const options = { method: 'POST', headers, body: init.body, signal: init.signal, redirect: 'error' };
    const response = await fetcher(endpoint, options);
    if (fullTools && msg.method === 'tools/call' && !response.ok) {
      if (response.body) await response.body.cancel();
      return new Response(null, { status: 502 });
    }
    return boundedBody(response);
  };
  const core = createOpenVikingMcpProxy({
    stdout, readConfig: () => ({ mcpUrl: endpoint, apiKey: secret, timeoutMs: 15000, watchedPaths: [] }),
    loggerFactory, fetchImpl,
  });
  let line = '', discarded = false;
  input.setEncoding('utf8');
  input.on('data', chunk => {
    let start = 0;
    for (let i = 0; i < chunk.length; i++) {
      if (chunk.charCodeAt(i) !== 10) continue;
      if (!discarded && line.length + i - start <= MAX_LINE) onLine(line + chunk.slice(start, i));
      else fail(null, -32600, 'MCP frame too large');
      start = i + 1;
      line = ''; discarded = false;
    }
    if (start < chunk.length && !discarded) {
      if (line.length + chunk.length - start > MAX_LINE) { line = ''; discarded = true; }
      else line += chunk.slice(start);
    }
  });
  return { close: async () => { await chain; await core.closeSession(); } };
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const proxyPresent = Object.entries(process.env).some(([k, v]) => /^(http_proxy|https_proxy|all_proxy)$/i.test(k) && v);
    if (proxyPresent && !process.execArgv.includes('--use-env-proxy')) throw Error('Existing proxy not propagated');
    const allProxy = process.env.ALL_PROXY || process.env.all_proxy;
    const httpsProxy = process.env.HTTPS_PROXY || process.env.https_proxy;
    if (allProxy && !httpsProxy) throw Error('Unsupported HTTPS proxy policy');
    if (process.env.NODE_TLS_REJECT_UNAUTHORIZED === '0') throw Error('TLS verification required');
    const args = process.argv.slice(2);
    if (args.length > 1 || (args.length === 1 && args[0] !== '--full-tools')) throw Error('Unsupported bridge mode');
    makeBridge({ input: process.stdin, output: process.stdout, ...readLocalConfig(), fullTools: args[0] === '--full-tools' });
  } catch {
    process.stderr.write('OpenViking read-only MCP could not start.\n');
    process.exitCode = 1;
  }
}
