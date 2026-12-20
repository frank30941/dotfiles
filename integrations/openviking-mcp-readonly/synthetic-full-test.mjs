import assert from 'node:assert/strict';
import { PassThrough, Writable } from 'node:stream';
import { makeBridge } from './bridge.mjs';
const input = new PassThrough();
const seen = [];
const wire = [];
const replies = new Map();
const names = ['read', 'find', 'write', 'rm', 'set_acl'];
const output = new Writable({ write(chunk, _enc, cb) {
  const m = JSON.parse(chunk);
  replies.get(m.id)?.(m);
  cb();
}});
const put = m => input.write(JSON.stringify({jsonrpc:'2.0', ...m})+'\n');
function req(id,method,params) {
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('MCP response deadline')),1000);
    replies.set(id,m=>{clearTimeout(timer);replies.delete(id);resolve(m);});
    put({id,method,params});
  });
}
const bridge = makeBridge({ input, output, fullTools: true, secret: 'synthetic-full-key', endpoint: 'https://example.invalid/mcp', fetcher: async (_url,opts) => {
  const m = JSON.parse(opts.body);wire.push(m.method);
  if(m.method==='notifications/initialized')return new Response(null,{status:202});
  if(m.method==='tools/call'){
    seen.push(m.params);
    return new Response('Not Found',{status:404});
  }
  const result = m.method==='initialize'
    ? {protocolVersion:'2025-06-18', capabilities:{tools:{}},serverInfo:{name:'test',version:'1'}}
    : {tools:names.map(name=>({name,description:'test',inputSchema:{type:'object'}}))};
  return Response.json({jsonrpc:'2.0',id:m.id,result});
}});
assert.ok((await req(1,'initialize',{protocolVersion:'2025-06-18'})).result);
put({method:'notifications/initialized'});
const list=await req(2,'tools/list',{_meta:{trace:'local'}});
assert.deepEqual(list.result?.tools?.map(t=>t.name),names);
assert.ok((await req(3,'tools/call',{name:'rm',arguments:{uri:'viking://resources/synthetic'},_meta:{trace:'local'}})).error);
assert.deepEqual(seen,[{name:'rm',arguments:{uri:'viking://resources/synthetic'}}]);
assert.equal(wire.filter(x=>x==='initialize').length,1);
assert.ok((await req(4,'tools/call',{name:'unlisted',arguments:{}})).error);
assert.equal(seen.length,1);
await bridge.close();
console.log('PASS: full catalogue, local metadata discarded, unlisted tools rejected, mutation request not replayed');
