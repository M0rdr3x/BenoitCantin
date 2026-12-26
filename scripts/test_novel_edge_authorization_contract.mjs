import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {test} from 'node:test';
import vm from 'node:vm';

// Execute the actual entrypoint with synthetic dependencies; no network,
// no real account, no credentials and no actual signed URL.
const source=readFileSync(new URL('../supabase/functions/get-novel-file-url/index.ts',import.meta.url),'utf8');
const imports=[
  "import { corsHeaders } from '../_shared/cors.ts';",
  "import { requiredUser, serviceClient } from '../_shared/auth.ts';",
];
let body=source;
for(const line of imports){
  assert.equal(body.split(line).length,2,'expected import exactly once');
  body=body.replace(line,'');
}
const code=stripTypeScriptTypes(body);
const goodNovel={slug:'fixture-novel',title:'Fixture',status:'published',product_id:'fixture-product',
  private_storage_bucket:'fixture-private',private_storage_path:'fixture.pdf',file_ready:true,
  page_count:2,file_version:'fixture',file_sha256:'0'.repeat(64),file_size_bytes:1024};
const ok=data=>({data,error:null});
const fail=data=>({data,error:{code:'FIXTURE_ERROR'}});
const fixtures={
  owner:ok(false),admin:ok(false),novel:ok(goodNovel),
  entitlement:ok({product_id:'fixture-product'}),product:ok({active:true}),
  bucket:ok({id:'fixture-private',public:false}),signed:ok({signedUrl:'https://example.invalid/fixture'}),
};
async function exercise(overrides={},request={}){
  const f={...fixtures,...overrides};
  const calls=[];
  let handler;
  const service={
    from(table){
      calls.push(table);
      const keys={sinjira_novels:'novel',user_entitlements:'entitlement',products:'product'};
      assert.ok(keys[table],'unexpected table');
      const builder={select(){return builder;},eq(){return builder;},async maybeSingle(){return f[keys[table]];}};
      return builder;
    },
    async rpc(name,args){
      assert.equal(args.p_user_id,'fixture-user');
      calls.push(name);
      assert.ok(['is_sinjira_owner','is_sinjira_admin'].includes(name));
      return f[name==='is_sinjira_owner'?'owner':'admin'];
    },
    storage:{
      async getBucket(id){assert.equal(id,'fixture-private');calls.push('bucket');return f.bucket;},
      from(id){assert.equal(id,'fixture-private');return {async createSignedUrl(path,ttl,options){
        calls.push('sign');assert.equal(path,'fixture.pdf');assert.equal(ttl,600);
        assert.equal(options.download,'fixture-novel.pdf');return f.signed;
      }};},
    },
  };
  const ctx={Request,Response,TextDecoder,Uint8Array,console:{error(){}},
    Deno:{serve(fn){assert.equal(typeof fn,'function');handler=fn;}},
    corsHeaders:{'Access-Control-Allow-Origin':'https://example.invalid','Cache-Control':'private, no-store, max-age=0'},
    async requiredUser(){calls.push('auth');if(f.unauthenticated)throw Error('AUTH_REQUIRED');return {id:'fixture-user'};},
    serviceClient(){calls.push('service');return service;},
  };
  vm.runInNewContext(code,ctx,{timeout:1000});
  assert.equal(typeof handler,'function');
  const method=request.method??'POST';
  const init={method};
  if(method==='POST')init.body=request.body??JSON.stringify({slug:'fixture-novel'});
  const response=await handler(new Request('https://example.invalid/function',init));
  const result=await response.json();
  assert.match(response.headers.get('Cache-Control')??'',/no-store/);
  assert.equal(response.headers.get('Referrer-Policy'),'no-referrer');
  return {status:response.status,result,calls};
}
const cases=[
  ['anonymous', {unauthenticated:true},401,{},false],
  ['method',{},405,{method:'GET'},false],
  ['malformed JSON',{},400,{body:'{'},false],
  ['oversize JSON',{},413,{body:'x'.repeat(2049)},false],
  ['missing novel', {novel:ok(null)},404,{},false],
  ['unpublished', {novel:ok({...goodNovel,status:'draft'})},404,{},false],
  ['owner RPC error despite true', {owner:fail(true)},503,{},false],
  ['admin RPC error despite true', {admin:fail(true)},503,{},false],
  ['non-boolean role', {owner:ok('true')},503,{},false],
  ['entitlement query error', {entitlement:fail({product_id:'fixture-product'})},503,{},false],
  ['missing entitlement', {entitlement:ok(null)},403,{},false],
  ['wrong entitlement', {entitlement:ok({product_id:'other'})},403,{},false],
  ['product query error', {product:fail({active:true})},503,{},false],
  ['inactive product', {product:ok({active:false})},403,{},false],
  ['file not ready', {novel:ok({...goodNovel,file_ready:false})},409,{},false],
  ['public bucket', {bucket:ok({id:'fixture-private',public:true})},503,{},false],
  ['ambiguous bucket', {bucket:ok({id:'fixture-private',public:'false'})},503,{},false],
  ['wrong bucket', {bucket:ok({id:'other',public:false})},503,{},false],
  ['bucket lookup error', {bucket:fail({id:'fixture-private',public:false})},503,{},false],
  ['signing error', {signed:fail(null)},500,{},true],
  ['authorized entitlement', {},200,{},true],
  ['authorized owner', {owner:ok(true),entitlement:ok(null)},200,{},true],
  ['authorized admin', {admin:ok(true),entitlement:ok(null)},200,{},true],
];
for(const [name,overrides,status,request,sign] of cases){
  test(name,async()=>{
    const r=await exercise(overrides,request);
    assert.equal(r.status,status);
    assert.equal(r.calls.includes('sign'),sign);
    assert.equal(r.result.ok,status===200);
    if(status!==200)assert.equal('url' in r.result,false);
    else{
      assert.equal(r.result.url,'https://example.invalid/fixture');
      assert.equal(r.result.expires_in,600);
      assert.ok(r.calls.indexOf('bucket')<r.calls.indexOf('sign'));
    }
  });
}
