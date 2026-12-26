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
// Exercise the exact shared sources, with only the SDK boundary substituted.
// Separate lexical scopes preserve each module's private bindings.
function sharedModule(file, imported, names){
  let content=readFileSync(new URL('../supabase/functions/_shared/'+file,import.meta.url),'utf8');
  if(imported){
    assert.equal(content.split(imported).length,2,'expected SDK import exactly once');
    content=content.replace(imported,'');
  }
  content=content.replace(/^export (?=(?:async )?function |const )/gm,'');
  return stripTypeScriptTypes('(()=>{'+content+'\nreturn {'+names.join(',')+'};})()');
}
const authCode=sharedModule('auth.ts',"import { createClient } from 'npm:@supabase/supabase-js@2.119.2';",['requiredUser','serviceClient']);
const corsCode=sharedModule('cors.ts',null,['corsHeaders']);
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
async function exercise(overrides={},request={},integrated=false){
  const f={...fixtures,...overrides};
  const calls=[];
  let handler;
  const service={
    auth:{
      async getUser(token){
        calls.push('getUser');
        assert.equal(token,'fixture.header.signature');
        if(f.authThrows)throw Error('synthetic provider failure');
        return f.authResult??ok({user:{id:'fixture-user'}});
      },
    },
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
  if(integrated){
    ctx.URL=URL;
    ctx.console.warn=()=>{};
    ctx.Deno.env={get(name){
      return ({
        SUPABASE_URL:'https://example.invalid',
        SUPABASE_SERVICE_ROLE_KEY:'synthetic-key-not-for-production',
      })[name];
    }};
    ctx.createClient=(url,key,options)=>{
      assert.equal(url,'https://example.invalid');
      assert.equal(key,'synthetic-key-not-for-production');
      assert.equal(options.auth.persistSession,false);
      assert.equal(options.auth.autoRefreshToken,false);
      calls.push('sdk');
      return service;
    };
    vm.createContext(ctx);
    Object.assign(ctx,vm.runInContext(authCode,ctx,{timeout:1000}),
      vm.runInContext(corsCode,ctx,{timeout:1000}));
    vm.runInContext(code,ctx,{timeout:1000});
  }else vm.runInNewContext(code,ctx,{timeout:1000});
  assert.equal(typeof handler,'function');
  const method=request.method??'POST';
  const init={method,headers:request.headers};
  if(method==='POST')init.body=request.body??JSON.stringify({slug:'fixture-novel'});
  const response=await handler(new Request('https://example.invalid/functions/v1/get-novel-file-url',init));
  const result=method==='OPTIONS'?await response.text():await response.json();
  assert.match(response.headers.get('Cache-Control')??'',/no-store/);
  assert.equal(response.headers.get('Referrer-Policy'),'no-referrer');
  return {status:response.status,result,calls,headers:response.headers};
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

const validHeader={Authorization:'Bearer fixture.header.signature'};
for(const [name,headers,overrides,expected,authCalls] of [
  ['no header',{}, {},401,0],
  ['opaque credential',{Authorization:'Bearer opaque'}, {},401,0],
  ['combined credentials',{Authorization:'Bearer fixture.header.signature, Bearer fixture.header.signature'}, {},401,0],
  ['oversized token',{Authorization:'Bearer '+ 'a'.repeat(16384)+'.b.c'}, {},401,0],
  ['provider rejection',validHeader,{authResult:fail({user:{id:'fixture-user'}})},401,1],
  ['provider missing error field',validHeader,{authResult:{data:{user:{id:'fixture-user'}}}},401,1],
  ['invalid identity',validHeader,{authResult:ok({user:{id:' fixture-user '}})},401,1],
  ['provider exception',validHeader,{authThrows:true},401,1],
  ['valid identity without entitlement',validHeader,{entitlement:ok(null)},403,1],
  ['valid identity and entitlement',validHeader,{},200,1],
]){
  test('integrated auth: '+name,async()=>{
    const r=await exercise(overrides,{headers},true);
    assert.equal(r.status,expected);
    assert.equal(r.calls.filter(x=>x==='getUser').length,authCalls);
    assert.equal(r.calls.includes('sign'),expected===200);
    assert.equal('url' in r.result,expected===200);
    if(expected===401)assert.equal(r.calls.includes('sinjira_novels'),false);
    if(expected===200)assert.ok(r.calls.indexOf('getUser')<r.calls.indexOf('sinjira_novels'));
    assert.equal(r.headers.get('Access-Control-Allow-Origin'),'https://www.benoitcantin.com');
  });
}
test('integrated CORS preflight never accesses auth or storage',async()=>{
  const r=await exercise({}, {method:'OPTIONS',headers:{Origin:'https://example.invalid'}},true);
  assert.equal(r.status,200);
  assert.equal(r.result,'ok');
  assert.deepEqual(r.calls,[]);
  assert.equal(r.headers.get('Access-Control-Allow-Origin'),'https://www.benoitcantin.com');
  assert.equal(r.headers.get('Vary'),'Origin');
  assert.equal(r.headers.get('X-Content-Type-Options'),'nosniff');
  assert.equal(r.headers.get('Pragma'),'no-cache');
});
