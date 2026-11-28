// Contrat UX isolé : aucun navigateur réel ni réseau.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-community-real.js'),'utf8');
const helper=source.slice(source.indexOf('function syncPostingControls(){'),source.indexOf('async function load(){'));
assert.ok(helper.includes('async function submitText'));
function fixture(){
 const input={value:'Brouillon fictif'},button={},local={dataset:{}},status={dataset:{}};
 const form={querySelector(s){return s==='[name="body"]'?input:s==='[type="submit"]'?button:local;},closest(){return null;},reset(){input.value='';},setAttribute(){}};
 const state={loads:0,rejectRefresh:false};
 const ctx={form,feed:{querySelectorAll(){return []}},status,load:async()=>{state.loads++;if(state.rejectRefresh)throw Error('refresh')},socialStatus(n,m,t){n.textContent=m;n.dataset.statusType=t},fail(){status.textContent='Refus serveur'}};
 const api=vm.runInNewContext('let posting=false,refreshRequired=false,composerReady=true;'+helper+';({submitText})',ctx);
 return {api,form,input,button,status,state};
}
(async()=>{
 const a=fixture();let count=0,resolve;
 const pending=a.api.submitText(a.form,()=>{count++;return new Promise(r=>resolve=r)});
 assert.equal(a.button.disabled,true);assert.equal(a.input.readOnly,true);
 await a.api.submitText(a.form,()=>{count++;return {}});
 assert.equal(count,1);resolve({error:null});await pending;
 assert.equal(a.input.value,'');assert.equal(a.button.disabled,false);assert.equal(a.state.loads,1);
 const b=fixture();await b.api.submitText(b.form,async()=>({error:Error('refus')}));
 assert.equal(b.input.value,'Brouillon fictif');assert.equal(b.button.disabled,false);assert.equal(b.state.loads,0);
 const c=fixture();await c.api.submitText(c.form,async()=>{throw Error('network')});
 assert.equal(c.input.value,'Brouillon fictif');assert.equal(c.button.disabled,true);assert.match(c.status.textContent,/non confirmé/);
 const d=fixture();d.state.rejectRefresh=true;await d.api.submitText(d.form,async()=>({error:null}));
 assert.equal(d.input.value,'');assert.equal(d.button.disabled,true);assert.match(d.status.textContent,/enregistrée, mais/);
 console.log('OK communauté: doublons, brouillon, refus, résultat incertain et actualisation.');
})().catch(e=>{console.error(e);process.exitCode=1});
