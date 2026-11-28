const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-admin-preorder-fulfillment-v24-5-6.js'),'utf8').replace(/^import[^\n]+\n/gm,'').replace(/\ninit\(\);\s*$/,'');
(async()=>{
 const calls=[];let release;let readFail=false;
 const node={hidden:true,dataset:{},textContent:'',focus(){}};
 const s={rpc:async(name,args)=>{calls.push({name,args});if(name==='admin_preorder_fulfillment_get'){if(readFail)return{error:Error('read')};return{data:{settings:{},zones:[],pickup_points:[],summary:{}}};}return new Promise(r=>release=r);}};
 const api=vm.runInNewContext(code+'\n({mutate,canMutate,authorize:()=>{authorized=true;ready=true}})',{document:{querySelector:sel=>sel==='[data-pf-admin-status]'?node:null},getSupabase:()=>s,escapeHtml:String,friendlyBackendMessage:String});
 await api.mutate('write',{},'ok');assert.equal(calls.length,0);
 api.authorize();const first=api.mutate('write',{value:'fictif'},'ok');assert.equal(api.canMutate(),false);
 await api.mutate('write',{},'duplicate');assert.equal(calls.length,1);
 release({data:true});await first;assert.equal(api.canMutate(),true);assert.equal(node.dataset.kind,'success');
 const second=api.mutate('write',{},'ok');readFail=true;release({data:true});await second;assert.equal(api.canMutate(),false);assert.match(node.textContent,/enregistrée/);
 await api.mutate('write',{},'duplicate');assert.equal(calls.filter(x=>x.name==='write').length,2);
 api.authorize();const third=api.mutate('write',{},'ok');release({error:Error('network')});await third;assert.equal(api.canMutate(),false);assert.match(node.textContent,/non confirmé/);
 console.log('OK livraison admin : verrou initial, sérialisation, résultat confirmé et actualisation indisponible.');
})().catch(e=>{console.error(e);process.exitCode=1});
