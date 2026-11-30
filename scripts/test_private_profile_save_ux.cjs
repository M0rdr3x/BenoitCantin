// Simulation locale de FormData : les champs disabled sont réellement exclus.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-private-profile-v24-5-23.js'),'utf8').replace(/^import[^\n]+\n/,'');
async function fixture({loadFail=false,saveFail=false,refreshFail=false,networkFail=false,offline=false}={}){
 const names=['birth_date','gender','languages','residence_city','residence_region','residence_country','origin_city','origin_region','origin_country','relationship_status','relationship_since','relationship_partner_label'];
 const fields=names.map(name=>({name,value:'',disabled:true}));
 const save={disabled:true},reset={disabled:true,addEventListener(n,fn){handlers['reset:'+n]=fn}},status={focus(){state.focusCalls++;}},handlers={};
 const elements=[...fields,save,reset];elements.namedItem=n=>fields.find(f=>f.name===n);
 const form={elements,setAttribute(){},addEventListener(n,fn){handlers[n]=fn}};
 const saved=[];let reads=0,release;
 const state={fields,save,reset,status,handlers,saved,focusCalls:0};
 const navigator={onLine:!offline},document={activeElement:save,querySelector:s=>({'[data-private-profile-form]':form,'[data-private-profile-status]':status,'[data-private-profile-save]':save,'[data-private-profile-reset]':reset}[s])};
 const ctx={document,navigator,requireUser:async()=>({id:'fixture'}),getSupabase:()=>({rpc:async(n,p)=>{
   if(n==='private_profile_get'){reads++;return (loadFail||refreshFail&&reads>1)?{error:Error('load')}:{data:{birth_date:'1990-01-01',languages:['Français'],residence_city:'Québec'}}}
   assert.equal(n,'private_profile_save');saved.push(p);
   if(networkFail)throw Error('network');
   await new Promise(r=>{release=r});
   return saveFail?{error:Error('INVALID_GENDER')}:{data:{},error:null};
 }}),setStatus(n,m,k){n.textContent=m;n.kind=k},FormData:class{constructor(f){this.f=f}get(n){return this.f.elements.find(x=>x.name===n&&!x.disabled)?.value??null}}};
 await vm.runInNewContext('(async()=>{'+source+'})()',ctx);
 state.navigator=navigator;state.document=document;
 state.submit=()=>handlers.submit({preventDefault(){}});
 state.release=()=>release();
 return state;
}
(async()=>{
 const a=await fixture();assert.equal(a.save.disabled,false);
 a.fields.find(x=>x.name==='residence_city').value='Montréal';
 const pending=a.submit();assert.equal(a.save.disabled,true);
 await a.submit();assert.equal(a.saved.length,1);
 assert.equal(a.saved[0].p_birth_date,'1990-01-01');
 assert.equal(a.saved[0].p_residence_city,'Montréal');
 assert.equal(a.saved[0].p_languages[0],'Français');a.release();await pending;assert.equal(a.save.disabled,false);
 const b=await fixture({loadFail:true});assert.equal(b.save.disabled,true);await b.submit();assert.equal(b.saved.length,0);
 const c=await fixture({saveFail:true});c.fields[2].value='Anglais';const rejected=c.submit();c.release();await rejected;assert.equal(c.fields[2].value,'Anglais');assert.equal(c.save.disabled,false);
 const d=await fixture({refreshFail:true});const confirmed=d.submit();d.release();await confirmed;assert.equal(d.save.disabled,true);assert.match(d.status.textContent,/enregistrées/);
 const e=await fixture({networkFail:true});await e.submit();assert.equal(e.save.disabled,true);assert.match(e.status.textContent,/non confirmé/);
 const f=await fixture({offline:true});
 f.fields[2].value='Brouillon hors connexion';await f.submit();
 assert.equal(f.saved.length,0);assert.equal(f.fields[2].value,'Brouillon hors connexion');assert.equal(f.save.disabled,false);
 assert.match(f.status.textContent,/non lancé/);
 f.navigator.onLine=true;assert.equal(f.saved.length,0);
 const resumed=f.submit();f.document.activeElement={};f.release();await resumed;
 assert.equal(f.saved.length,1);assert.equal(f.focusCalls,0,'réponse tardive vole le focus');
 console.log('OK profil privé: saisie avant verrou, refus, chargement, doublons et résultat incertain.');
})().catch(e=>{console.error(e);process.exitCode=1});
