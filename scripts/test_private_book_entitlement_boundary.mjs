import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { test } from 'node:test';

const source=readFileSync(new URL('../supabase/functions/get-private-book-url/index.ts',import.meta.url),'utf8');
const code=source.replace(/^import .*;\r?\n/gm,'').replace('data:unknown','data');
const slug='sinjira-livre-01-la-cendre-du-jugement';
const goodProduct={data:{id:'product-fixture',slug,active:true},error:null};
const goodEntitlement={data:{user_id:'user-fixture',product_id:'product-fixture'},error:null};
const goodBucket={data:{id:'fixture-bucket',public:false},error:null};
const goodSigned={data:{signedUrl:'https://example.invalid/synthetic'},error:null};

async function invoke(overrides={}){
  const calls=[];
  const response={product:goodProduct,entitlement:goodEntitlement,bucket:goodBucket,signed:goodSigned,...overrides};
  const client={
    from(table){
      const key=table==='products'?'product':'entitlement';
      assert.ok(['products','user_entitlements'].includes(table));
      return {select(fields){
        assert.equal(fields,key==='product'?'id,slug,active':'user_id,product_id');
        return {eq(field,value){calls.push([field,value]);return this;},async maybeSingle(){return response[key];}};
      }};
    },
    storage:{
      async getBucket(id){calls.push(['bucket',id]);return response.bucket;},
      from(id){assert.equal(id,'fixture-bucket');return {async createSignedUrl(path,ttl){
        calls.push(['sign',path,ttl]);return response.signed;
      }};}
    }
  };
  let handler;
  const env={SINJIRA_LIVRE_I_PRIVATE_DELIVERY_ENABLED:'true',SINJIRA_LIVRE_I_PRIVATE_BUCKET:'fixture-bucket',SINJIRA_LIVRE_I_PRIVATE_PATH:'fixture.pdf'};
  vm.runInNewContext(code,{
    Deno:{env:{get:key=>env[key]},serve(fn){handler=fn;}},
    requiredUser:async()=>({id:'user-fixture'}),serviceClient:()=>client,
    corsHeaders:{},Response,console:{error(){}}
  },{timeout:1000});
  const result=await handler({method:'POST'});
  assert.match(result.headers.get('Cache-Control'),/private, no-store/);
  return {status:result.status,body:await result.json(),calls};
}
test('un droit exact et un stockage privé produisent un lien limité',async()=>{
  const r=await invoke();
  assert.equal(r.status,200);assert.equal(r.body.expires_in,300);
  assert.deepEqual(r.calls.filter(x=>x[0]==='sign'),[['sign','fixture.pdf',300]]);
});
test('les réponses ambiguës ou les droits incohérents ne déclenchent pas de signature',async()=>{
  for(const overrides of [
    {product:{data:goodProduct.data}},
    {product:{data:{...goodProduct.data,active:false},error:null}},
    {product:{data:{...goodProduct.data,slug:'other'},error:null}},
    {product:{data:{...goodProduct.data,id:' '},error:null}},
    {entitlement:{data:goodEntitlement.data,error:false}},
    {entitlement:{data:{...goodEntitlement.data,user_id:'other'},error:null}},
    {entitlement:{data:{...goodEntitlement.data,product_id:'other'},error:null}},
    {entitlement:{data:null,error:null}},
    {bucket:{data:goodBucket.data}},
    {bucket:{data:{...goodBucket.data,public:true},error:null}}
  ]){
    const r=await invoke(overrides);
    assert.ok(r.status>=400);assert.equal(r.body.ok,false);
    assert.ok(!r.calls.some(x=>x[0]==='sign'));
    assert.equal(Object.hasOwn(r.body,'url'),false);
  }
});
test('une signature ambiguë ne produit aucun lien de téléchargement',async()=>{
  for(const signed of [{data:goodSigned.data},{data:{signedUrl:42},error:null},{data:{signedUrl:' '},error:null}]){
    const r=await invoke({signed});
    assert.equal(r.status,500);assert.equal(Object.hasOwn(r.body,'url'),false);
  }
});
