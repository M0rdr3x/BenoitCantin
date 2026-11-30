// Contrat UX isolé : aucun navigateur réel ni réseau.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
function fixture(helper){
 const input={value:'Brouillon fictif'},button={},local={dataset:{}},status={dataset:{}};
 const form={querySelector(s){return s==='[name="body"]'?input:s==='[type="submit"]'?button:local;},closest(){return null;},reset(){input.value='';},setAttribute(){}};
 const state={loads:0,rejectRefresh:false};
 const navigator={onLine:true};
 const ctx={navigator,form,feed:{querySelectorAll(){return []}},status,load:async()=>{state.loads++;if(state.rejectRefresh)throw Error('refresh')},socialStatus(n,m,t){n.textContent=m;n.dataset.statusType=t},fail(){status.textContent='Refus serveur'}};
 const api=vm.runInNewContext('let posting=false,refreshRequired=false,composerReady=true;'+helper+';({submitText})',ctx);
 return {api,form,input,button,status,state,navigator};
}
async function verify(helper){
 const a=fixture(helper);let count=0,resolve;
 const pending=a.api.submitText(a.form,()=>{count++;return new Promise(r=>resolve=r)});
 assert.equal(a.button.disabled,true);assert.equal(a.input.readOnly,true);
 await a.api.submitText(a.form,()=>{count++;return {}});
 assert.equal(count,1);resolve({error:null});await pending;
 assert.equal(a.input.value,'');assert.equal(a.button.disabled,false);assert.equal(a.state.loads,1);
 const b=fixture(helper);await b.api.submitText(b.form,async()=>({error:{code:'42501',message:'refus'}}));
 assert.equal(b.input.value,'Brouillon fictif');assert.equal(b.button.disabled,false);assert.equal(b.state.loads,0);
 const c=fixture(helper);await c.api.submitText(c.form,async()=>{throw Error('network')});
 assert.equal(c.input.value,'Brouillon fictif');assert.equal(c.button.disabled,true);assert.match(c.status.textContent,/non confirmé/);
 const d=fixture(helper);d.state.rejectRefresh=true;await d.api.submitText(d.form,async()=>({error:null}));
 assert.equal(d.input.value,'');assert.equal(d.button.disabled,true);assert.match(d.status.textContent,/enregistrée, mais/);
 const e=fixture(helper);e.navigator.onLine=false;
 let writes=0;await e.api.submitText(e.form,async()=>{writes++;return {error:null}});
 assert.equal(writes,0);assert.equal(e.input.value,'Brouillon fictif');assert.match(e.status.textContent,/non lancé/);
 e.navigator.onLine=true;assert.equal(writes,0);
 await e.api.submitText(e.form,async()=>{writes++;return {}});
 assert.equal(writes,1);assert.equal(e.input.value,'Brouillon fictif');assert.equal(e.button.disabled,true);
 assert.match(e.status.textContent,/non confirmé/);
 await e.api.submitText(e.form,async()=>{writes++;return {error:null}});assert.equal(writes,1);
 const g=fixture(helper);await g.api.submitText(g.form,async()=>({error:{message:'network'}}));
 assert.equal(g.input.value,'Brouillon fictif');assert.equal(g.button.disabled,true);
 const h=fixture(helper);h.form.isConnected=false;await h.api.submitText(h.form,async()=>{throw Error('detached')});
 assert.equal(h.input.value,'Brouillon fictif');assert.equal(h.state.loads,0);
}
(async()=>{
 const helpers=['real','character'].map(network=>{
   const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-community-'+network+'.js'),'utf8');
   return source.slice(source.indexOf('function syncPostingControls(){'),source.indexOf('async function load(){'));
 });
 assert.equal(helpers[0],helpers[1],'contrats de soumission divergents');
 for(const helper of helpers)await verify(helper);
 console.log('OK communauté réelle et personnage: doublons, brouillons, hors connexion, refus, résultat incertain et actualisation.');
})().catch(e=>{console.error(e);process.exitCode=1});
