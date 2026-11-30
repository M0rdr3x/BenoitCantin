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
 const reaction={isConnected:true,pressed:'false',getAttribute(){return this.pressed},setAttribute(){},removeAttribute(){},closest(s){return s==='[data-post]'?card:null},focus(){document.activeElement=this}};
 const card={dataset:{post:'fixture'},querySelector(){return reaction}};
 const document={activeElement:reaction,body:{},documentElement:{}};
 const ctx={navigator,document,form,feed:{querySelectorAll(s){return s.startsWith('[data-like]')?[reaction]:s==='[data-post]'?[card]:[]}},status,load:async()=>{state.loads++;if(state.rejectRefresh)throw Error('refresh')},socialStatus(n,m,t){n.textContent=m;n.dataset.statusType=t},fail(){status.textContent='Refus serveur'}};
 const api=vm.runInNewContext('let posting=false,reacting=false,editingContent=false,refreshRequired=false,composerReady=true;'+helper+';({submitText,toggleReaction,runContentAction})',ctx);
 return {api,form,input,button,status,state,navigator,reaction,document};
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
 const j=fixture(helper);let reads=0,changes=0,release;
 const read=()=>{reads++;return new Promise(r=>release=r)};
 const write=async liked=>{assert.equal(liked,false);changes++;return {error:null}};
 const first=j.api.toggleReaction(j.reaction,'fixture',read,write);
 assert.equal(j.reaction.disabled,true);assert.equal(j.button.disabled,true);
 await j.api.toggleReaction(j.reaction,'fixture',read,write);
 await j.api.submitText(j.form,()=>{throw Error('concurrent')});
 assert.equal(reads,1);release({data:null,error:null});await first;
 assert.equal(changes,1);assert.equal(j.reaction.disabled,false);assert.equal(j.input.value,'Brouillon fictif');
 const k=fixture(helper);await k.api.toggleReaction(k.reaction,'fixture',async()=>({data:{post_id:'fixture'},error:null}),()=>{throw Error('wrong intent')});
 assert.equal(k.state.loads,1);assert.match(k.status.textContent,/actualisée/);assert.equal(k.reaction.disabled,false);
 const l=fixture(helper);await l.api.toggleReaction(l.reaction,'fixture',async()=>({}),()=>{throw Error('unverified read')});
 assert.equal(l.state.loads,0);assert.match(l.status.textContent,/Aucune modification lancée/);assert.equal(l.reaction.disabled,false);
 const m=fixture(helper);await m.api.toggleReaction(m.reaction,'fixture',async()=>({data:null,error:null}),async()=>({}));
 assert.equal(m.reaction.disabled,true);assert.equal(m.button.disabled,true);assert.match(m.status.textContent,/non confirmée/);
 const n=fixture(helper);n.navigator.onLine=false;
 await n.api.toggleReaction(n.reaction,'fixture',()=>{throw Error('offline')},write);
 assert.match(n.status.textContent,/connexion Internet indisponible/);assert.equal(n.state.loads,0);
 const o=fixture(helper);o.state.rejectRefresh=true;
 await o.api.toggleReaction(o.reaction,'fixture',async()=>({data:null,error:null}),async()=>({error:null}));
 assert.equal(o.reaction.disabled,true);assert.match(o.status.textContent,/enregistrée, mais/);
 const p=fixture(helper);let releaseEdit,actions=0;
 const pendingEdit=p.api.runContentAction(p.reaction,'edit',guard=>{assert.equal(guard(),true);actions++;return new Promise(r=>releaseEdit=r)});
 assert.equal(p.button.disabled,true);assert.equal(p.reaction.disabled,true);
 await p.api.runContentAction(p.reaction,'delete',()=>{actions++});
 await p.api.submitText(p.form,()=>{throw Error('concurrent')});
 assert.equal(actions,1);releaseEdit(false);await pendingEdit;
 assert.equal(p.button.disabled,false);assert.equal(p.state.loads,0);
 const q=fixture(helper);await q.api.runContentAction(q.reaction,'delete',async()=>true);
 assert.equal(q.state.loads,1);assert.match(q.status.textContent,/Suppression confirmée/);
 const r=fixture(helper);await r.api.runContentAction(r.reaction,'edit',async()=>{throw Error('CONTENT_CHANGE_UNCONFIRMED')});
 assert.equal(r.button.disabled,true);assert.match(r.status.textContent,/non confirmée/);
 const s=fixture(helper);await s.api.runContentAction(s.reaction,'edit',async()=>{throw Error('CONTENT_DIALOG_UNAVAILABLE')});
 assert.equal(s.button.disabled,false);assert.match(s.status.textContent,/Aucune modification lancée/);
}
(async()=>{
 const helpers=['real','character'].map(network=>{
   const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-community-'+network+'.js'),'utf8');
   return source.slice(source.indexOf('function syncPostingControls(){'),source.indexOf('async function load(){'));
 });
 assert.equal(helpers[0],helpers[1],'contrats de soumission divergents');
 for(const helper of helpers)await verify(helper);
 const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-social-self-content.js'),'utf8');
 const check=vm.runInNewContext(source.slice(source.indexOf('function requireChangedRow'),source.indexOf('function requestContentAction'))+';requireChangedRow');
 check({data:[{id:'fixture'}],error:null},'fixture');
 for(const result of [{},{data:[],error:null},{data:[{id:'other'}],error:null},{data:[{id:'fixture'},{id:'other'}],error:null},{data:[{id:'fixture'}],error:{code:'42501'}}]){
   assert.throws(()=>check(result,'fixture'),/CONTENT_CHANGE_UNCONFIRMED/);
 }
 console.log('OK communauté réelle et personnage: soumissions et réactions, doublons, brouillons, hors connexion, état obsolète et réponses incertaines.');
})().catch(e=>{console.error(e);process.exitCode=1});
