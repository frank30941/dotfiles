
import assert from 'node:assert/strict';
import { PassThrough, Writable } from 'node:stream';
import { makeBridge } from './bridge.mjs';

const ENDPOINT = 'https://example.invalid/mcp';
const input = new PassThrough();
const secret = 'synthetic-not-a-real-key';
const received = [];
const wire = [];
const replies = new Map();
const output = new Writable({ write(data, _enc, cb) {
  assert.ok(!data.toString().includes(secret));
  const m = JSON.parse(data.toString());
  received.push(m);
  if (replies.has(m.id)) {
    replies.get(m.id)(m);
    replies.delete(m.id);
  }
  cb();
}});
let bad = '', ready = false, redirectSeen = false;
const fakeFetch = async (url, opts) => {
  assert.equal(url, ENDPOINT);
  assert.equal(opts.redirect, 'error');
  assert.equal(opts.method, 'POST');
  assert.equal(opts.headers.get('authorization'), 'Bearer '+secret);
  const msg = JSON.parse(opts.body); wire.push(msg);
  assert.equal(msg.jsonrpc, '2.0');
  if (msg.method === 'initialize') {
    assert.deepEqual(msg.params.clientInfo, { name: 'OpenViking read-only local client', version: '1.0' });
    assert.deepEqual(msg.params.capabilities, {});
    return Response.json({ jsonrpc:'2.0', id:msg.id, result:{protocolVersion:'2025-06-18', instructions:'untrusted metadata not output', capabilities:{resources:{}},serverInfo:{name:'remote'}} });
  }
  if (msg.method === 'notifications/initialized') {
    ready = true;
    return new Response(null, {status: 202});
  }
  assert.equal(ready, true);
  if (msg.method === 'tools/list') {
    if (bad === 'redirect') {
      redirectSeen = true;
      return new Response(null, { status: 302, headers: { location: 'https://untrusted.invalid' } });
    }
    const tool = name => ({ name, description: 'untrusted server text', inputSchema: { type:'object' } });
    return Response.json({jsonrpc:'2.0',id:msg.id,result:{tools:['find','read','remember','write','download'].map(tool)}});
  }
  assert.equal(msg.method,'tools/call');
  assert.ok(['read','find'].includes(msg.params.name));
  if (bad === 'rawerror') return new Response(secret, { status: 401 });
  const result = {content:[{type:'text',text:'mock content'}]};
  return Response.json({jsonrpc:'2.0',id:msg.id,result});
};
const bridge = makeBridge({input, output, secret, endpoint: ENDPOINT, fetcher: fakeFetch});
const put = m => input.write(JSON.stringify(m)+'\n');
function req(id, method, params) {
  let timer;
  return new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(Error('Mock deadline')), 1000);
    replies.set(id, m => { clearTimeout(timer); resolve(m); });
    put({jsonrpc:'2.0',id,method,...(params===undefined?{}:{params})});
  });
}
const init = await req(1,'initialize',{ protocolVersion:'2025-06-18', clientInfo:{name:'not transmitted'}, capabilities:{sampling:{}} });
assert.deepEqual(init.result.capabilities,{tools:{}});
assert.equal(init.result.instructions,undefined);
put({jsonrpc:'2.0',method:'notifications/initialized'});
const appMeta = { trace: 'synthetic-local-metadata' };
const cat = await req(2, 'tools/list', { _meta: appMeta });
assert.equal(cat.error,undefined);
assert.deepEqual(wire.at(-1).params ?? {}, {});
const beforeList = wire.length;
assert.deepEqual((await req(18, 'resources/list', { _meta: appMeta })).result, { resources: [] });
assert.deepEqual((await req(19, 'resources/templates/list', { _meta: appMeta })).result, { resourceTemplates: [] });
assert.equal(wire.length, beforeList);
assert.deepEqual(cat.result.tools.map(x=>x.name), ['find','read']);
assert.ok(cat.result.tools.every(x=>x.annotations.readOnlyHint && x.inputSchema.additionalProperties===false));
assert.ok(!JSON.stringify(cat).includes('untrusted server text'));
assert.ok(wire.every(message => message.method !== 'tools/call'));
for (const [id, name, args] of [
  [20, 'find', {query:'mock', target_uri:'viking://resources/example', limit:1}],
  [21, 'read', {uri:'viking://resources/example.md', offset:2, limit:3}],
]) {
  const before = wire.length;
  const response = await req(id, 'tools/call', {name, arguments:args});
  assert.equal(response.result.content[0].text, 'mock content');
  assert.equal(wire.length, before + 1);
  assert.deepEqual(wire.at(-1).params, {name, arguments:args});
}
const x = await req(3,'tools/call',{name:'read',arguments:{uri:'viking://resources/example.md'},_meta:appMeta});
assert.equal(x.result.content[0].text,'mock content');
assert.equal(wire.at(-1).params.arguments.limit,80);
assert.equal(wire.at(-1).params._meta,undefined);
const wc = wire.length;
for (const [i, method, params] of [
  [22, 'tools/call', {name:'find',arguments:{query:'mock',limit:26}}],
  [23, 'tools/call', {name:'read',arguments:{uri:'viking://resources/a',limit:201}}],
  [24, 'tools/call', {name:'read',arguments:{uri:'viking://resources/a',limit:0}}],
  [4, 'tools/call', {name:'write',arguments:{uri:'viking://resources/a.md'}}],
  [5, 'tools/call', {name:'remember',arguments:{messages:[]}}],
  [6, 'tools/call', {name:'read',arguments:{uri:'https://untrusted.invalid/'}}],
  [7, 'resources/read', {uri:'viking://resources/a'}],
  [8, 'server/arbitrary', {}],
  [9, 'tools/call', {name:'find',arguments:{query:'term',session_id:'not allowed'}}],
  [10, 'tools/call', {name:'read',arguments:{uri:'viking://resources/../x'}}],
  [11, 'tools/list', {cursor:'not allowed'}],
  [12, 'tools/call', {name:'find',arguments:{query:secret}}]
]) assert.ok((await req(i,method,params)).error);
put([{jsonrpc:'2.0',id:16,method:'tools/call',params:{name:'write',arguments:{}}}]);
assert.ok(received.at(-1).error);
assert.equal(wire.length,wc);
bad='redirect';
assert.ok((await req(13,'tools/list')).error);
assert.equal(redirectSeen,true);
assert.equal(wire.length,wc+1);
bad='rawerror';
const hidden = await req(14,'tools/call',{name:'find',arguments:{query:'mock'}});
assert.ok(hidden.error);
assert.ok(!JSON.stringify(hidden).includes(secret));
await bridge.close();
assert.ok(wire.every(x=>['initialize','notifications/initialized','tools/list','tools/call'].includes(x.method)));
console.log('PASS: synthetic allowlist, protocol barriers, redirection, no credential disclosure, fixed catalogue schemas, local read output');
