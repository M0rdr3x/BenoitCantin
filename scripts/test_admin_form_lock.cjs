const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-admin-console-core.js'),'utf8');
const start=source.indexOf('const busyForms='),end=source.indexOf('async function requireSinjiraAdmin()',start);
assert.ok(start>=0&&end>start);
const messages=[],windowListeners=new Map(),notice={hidden:true},broadcasts=[];
let receive;
class FixtureChannel{
 constructor(name){assert.equal(name,'sinjira-admin-console-change-v1');}
 addEventListener(name,fn){assert.equal(name,'message');receive=fn;}
 postMessage(value){broadcasts.push(value);}
}
const fixtureWindow={addEventListener(k,v){windowListeners.set(k,v);},removeEventListener(k,v){assert.equal(windowListeners.get(k),v);windowListeners.delete(k);}};
const fixtureNavigator={onLine:true};
const api=vm.runInNewContext(source.slice(start,end)+'\n({beginForm,saveForm,rememberProjectDraft,canReplaceProjectDraft,resetProjectDraft,confirmListAction,watchProjectDraft,watchAdminDraft,syncProjectUnloadGuard,startAdminChangeChannel})',{status:{},setStatus:(n,m,k)=>messages.push({m,k}),window:fixtureWindow,navigator:fixtureNavigator,document:{querySelector(){return notice;}},BroadcastChannel:FixtureChannel});
// Le wrapper doit générer le slug avant le gestionnaire de sauvegarde,
// sans empêcher la validation du formulaire ni modifier un slug existant.
const wrapper=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-admin-console.js'),'utf8');
const wrapperBody=wrapper.replace(/^import [^\n]+\n/gm,'').split('\nconfigureProjectIdentifier();')[0];
let submit;
const name={value:'Épreuve du réseau',closest(){return null;}};
const slugField={hidden:false};
const slug={value:'',type:'text',required:true,closest(){return slugField;}};
const identity={value:''};
const projectForm={elements:{name,slug,id:identity},addEventListener(event,fn,capture){assert.equal(event,'submit');assert.equal(capture,true);submit=fn;}};
vm.runInNewContext(wrapperBody+'\nconfigureProjectIdentifier();',{document:{querySelector(key){return key==='[data-project-form]'?projectForm:null;}}});
assert.equal(slug.type,'hidden');assert.equal(slug.required,false);assert.equal(slugField.hidden,true);
submit();assert.equal(slug.value,'epreuve-du-reseau');
name.value='Autre nom';submit();assert.equal(slug.value,'autre-nom');
identity.value='fixture-existing';name.value='Nom modifié';submit();assert.equal(slug.value,'autre-nom');
identity.value='';slug.value='';name.value='Nouveau projet';submit();assert.equal(slug.value,'nouveau-projet');
// Simuler les champs hidden dont reset() conserve la valeur modifiée.
const fields=[{name:'id',type:'hidden',value:'fixture-existing'},{name:'slug',type:'hidden',value:'ancien'},{name:'name',type:'text',value:'Projet A'},{name:'allow_tester_requests',type:'checkbox',checked:true}];
for(const field of fields)fields[field.name]=field;
const mode={};let prompts=0;
const editForm={elements:fields,querySelector(key){return key==='[data-project-mode]'?mode:null;},reset(){fields.name.value='';fields.allow_tester_requests.checked=true;}};
api.rememberProjectDraft(editForm);assert.match(mode.textContent,/Modification/);
assert.equal(api.canReplaceProjectDraft(editForm,()=>{throw Error('confirmation inutile');}),true);
fields.name.value='Brouillon';assert.equal(api.canReplaceProjectDraft(editForm,()=>{prompts++;return false;}),false);
assert.equal(fields.name.value,'Brouillon');assert.equal(fields.id.value,'fixture-existing');assert.equal(prompts,1);
assert.equal(api.canReplaceProjectDraft(editForm,()=>true),true);
api.resetProjectDraft(editForm);assert.equal(fields.id.value,'');assert.equal(fields.slug.value,'');assert.match(mode.textContent,/Création/);
assert.equal(api.canReplaceProjectDraft(editForm,()=>false),true);
const draftEvents={};editForm.addEventListener=(k,fn)=>{draftEvents[k]=fn;};
api.watchProjectDraft(editForm);assert.equal(windowListeners.has('beforeunload'),false);
fields.name.value='Saisie';draftEvents.input();assert.equal(windowListeners.has('beforeunload'),true);
let prevented=false;const leave={preventDefault(){prevented=true;}};windowListeners.get('beforeunload')(leave);assert.equal(prevented,true);
api.resetProjectDraft(editForm);assert.equal(windowListeners.has('beforeunload'),false);
const draftNotice={hidden:true,textContent:''},uploadEvents={};
const uploadFields=[{name:'title',type:'text',value:'',disabled:false},{name:'file',type:'file',files:[],disabled:false}];
const upload={elements:uploadFields,querySelector(){return draftNotice;},addEventListener(k,fn){uploadEvents[k]=fn;},setAttribute(k,v){this[k]=v;},reset(){uploadFields[0].value='';uploadFields[1].files=[];}};
api.watchAdminDraft(upload);assert.equal(draftNotice.hidden,true);
uploadFields[1].files=[{name:'fixture.pdf',size:10,lastModified:1}];uploadEvents.change();assert.equal(windowListeners.has('beforeunload'),true);assert.match(draftNotice.textContent,/non enregistrées/);
fields.name.value='Projet modifié';draftEvents.input();uploadFields[1].files=[];uploadEvents.change();assert.equal(windowListeners.has('beforeunload'),true);
api.resetProjectDraft(editForm);assert.equal(windowListeners.has('beforeunload'),false);
api.startAdminChangeChannel();
let resets=0,writes=0,finish;
const f={elements:[{disabled:false},{disabled:true}],setAttribute(k,v){this[k]=v;},reset(){resets++;}};
(async()=>{
 const pending=api.saveForm(f,()=>{writes++;return new Promise(r=>finish=r);},async()=>{},'OK');
 assert.equal(f['aria-busy'],'true');assert.equal(f.elements[0].disabled,true);
 await api.saveForm(f,()=>{writes++;},async()=>{},'OK');assert.equal(writes,1);
 finish();await pending;assert.equal(resets,1);assert.equal(f.elements[0].disabled,false);assert.equal(f.elements[1].disabled,true);
 await api.saveForm(f,async()=>{throw Error('fixture');},async()=>{},'OK');assert.equal(resets,1);
 await api.saveForm(f,async()=>{},async()=>{throw Error('fixture');},'OK');assert.equal(resets,2);assert.match(messages.at(-1).m,/Enregistrement confirmé/);
 assert.equal(f['aria-busy'],'false');
 uploadFields[0].value='Titre conservé';uploadEvents.input();fixtureNavigator.onLine=false;
 await api.saveForm(upload,()=>{throw Error('écriture hors ligne');},async()=>{},'OK');assert.match(messages.at(-1).m,/hors connexion/);assert.equal(uploadFields[0].value,'Titre conservé');
 fixtureNavigator.onLine=true;await api.saveForm(upload,async()=>{throw Error('fixture');},async()=>{},'OK');assert.equal(uploadFields[0].value,'Titre conservé');assert.match(messages.at(-1).m,/saisie est conservée/);assert.equal(windowListeners.has('beforeunload'),true);
 await api.saveForm(upload,async()=>{},async()=>{},'OK');assert.equal(uploadFields[0].value,'');assert.equal(draftNotice.hidden,true);assert.equal(windowListeners.has('beforeunload'),false);
 // Cycle de vie : un brouillon ou une archive ne peut pas être approuvé depuis la liste.
 const docStart=source.indexOf('function documentActions('),docEnd=source.indexOf('async function loadDocs()',docStart);
 assert.ok(docStart>=0&&docEnd>docStart);
 const docs=vm.runInNewContext(source.slice(docStart,docEnd)+'\n({documentActions,documentPresentation,documentAccessLabel,documentDeclaredSize,renderAdminDocument})',{escapeHtml:value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#039;')});
 for(const [state,expected] of [['draft',['archived']],['review',['approved','archived']],['approved',['archived']],['archived',[]],['unknown',[]]]){
   assert.deepEqual(Array.from(docs.documentActions(state)),expected);
   const html=docs.renderAdminDocument({id:'fixture',title:'<b>Fictif</b>',status:state,access_level:'tester'});
   assert.ok(html.includes('&lt;b&gt;Fictif&lt;/b&gt;')&&!html.includes('<b>Fictif</b>'));
   assert.equal(html.includes('data-state="approved"'),expected.includes('approved'));
   assert.equal(html.includes('data-state="archived"'),expected.includes('archived'));
   assert.ok(html.includes('Testeur approuvé'));
 }
 assert.equal(docs.documentDeclaredSize(null),'Non renseignée');
 assert.equal(docs.documentDeclaredSize(-1),'Non renseignée');
 assert.equal(docs.documentDeclaredSize(2048),'2 Kio');
 assert.equal(docs.documentDeclaredSize(1048576),'1 Mio');
 assert.equal(docs.documentPresentation('review')[0],'En révision');
 assert.equal(docs.documentAccessLabel('unknown'),'Niveau non reconnu');
 // Étapes de téléversement : contrat simulé, aucun fichier ni appel réel.
 const uploadStart=source.indexOf('async function performDocumentUpload('),uploadEnd=source.indexOf('function bindUpload()',uploadStart);
 assert.ok(uploadStart>=0&&uploadEnd>uploadStart);
 const perform=vm.runInNewContext(source.slice(uploadStart,uploadEnd)+'\nperformDocumentUpload');
 const steps=[],calls=[];
 const prepared={document:{id:'fixture'},upload:{bucket:'sinjira-private-documents',path:'fixture',token:'fixture'}};
 const prepare=async()=>{calls.push('prepare');return prepared;};
 const transfer=async()=>{calls.push('transfer');return {error:null};};
 const finalize=async id=>{assert.equal(id,'fixture');calls.push('finalize');};
 await perform(prepare,transfer,finalize,s=>steps.push(s));
 assert.deepEqual(steps,['prepare','transfer','finalize','confirmed']);assert.deepEqual(calls,['prepare','transfer','finalize']);
 for(const result of [null,{}, {error:Error('fixture')}]){
   steps.length=0;calls.length=0;
   await assert.rejects(perform(prepare,async()=>result,finalize,s=>steps.push(s)),/UPLOAD_TRANSFER_UNCONFIRMED/);
   assert.deepEqual(steps,['prepare','transfer']);assert.deepEqual(calls,['prepare']);
 }
 steps.length=0;calls.length=0;
 await assert.rejects(perform(async()=>({document:{id:'fixture'}}),transfer,finalize,s=>steps.push(s)),/UPLOAD_PREPARATION_UNCONFIRMED/);
 assert.deepEqual(steps,['prepare']);assert.deepEqual(calls,[]);
 steps.length=0;
 await assert.rejects(perform(prepare,transfer,async()=>{throw Error('fixture');},s=>steps.push(s)),/fixture/);
 assert.deepEqual(steps,['prepare','transfer','finalize']);
 // Aucun accès réel : annulation, concurrence, échec et actualisation.
 const list=()=>{const controls=[{disabled:false},{disabled:true}];return {controls,querySelectorAll(){return controls;},setAttribute(k,v){this[k]=v;}};};
 const box=list();let mutations=0,refreshes=0,resolveAction;
 let signalStarted;
 const started=new Promise(r=>signalStarted=r);
 const write=()=>{mutations++;signalStarted();return new Promise(r=>resolveAction=r);};
 const refresh=async()=>{refreshes++;};
 await api.confirmListAction(box,'fixture',write,refresh,()=>false);assert.equal(mutations,0);
 let answer;
 const action=api.confirmListAction(box,'fixture',write,refresh,()=>new Promise(r=>answer=r));
 await api.confirmListAction(box,'fixture',write,refresh,()=>{throw Error('double dialogue');});
 assert.equal(mutations,0);answer(true);await Promise.race([started,action.then(()=>{throw Error('écriture jamais démarrée');})]);
 assert.equal(box['aria-busy'],'true');assert.equal(box.controls[0].disabled,true);
 await api.confirmListAction(box,'fixture',write,refresh,()=>{throw Error('double confirmation');});
 assert.equal(mutations,1);resolveAction();await action;assert.equal(refreshes,1);
 assert.equal(box['aria-busy'],'false');assert.equal(box.controls[0].disabled,false);assert.equal(box.controls[1].disabled,true);
 const denied=list();await api.confirmListAction(denied,'fixture',write,refresh,async()=>false);assert.equal(mutations,1);
 await api.confirmListAction(denied,'fixture',write,refresh,async()=>{throw Error('fixture dialogue');});assert.equal(mutations,1);
 const uncertain=list();await api.confirmListAction(uncertain,'fixture',async()=>{throw Error('fixture');},refresh,()=>true);
 assert.match(messages.at(-1).m,/Opération non confirmée/);assert.equal(uncertain.controls[0].disabled,true);
 await api.confirmListAction(uncertain,'fixture',write,refresh,()=>{throw Error('relance incertaine');});assert.equal(mutations,1);
 const stale=list();await api.confirmListAction(stale,'fixture',async()=>{mutations++;},async()=>{throw Error('fixture');},()=>true);
 assert.match(messages.at(-1).m,/Opération confirmée, mais actualisation impossible/);assert.equal(stale.controls[0].disabled,true);
 assert.equal(stale['aria-busy'],'false');
 assert.ok(broadcasts.length>0&&broadcasts.every(value=>value==='change-possible'));
 receive({data:'unknown'});assert.equal(notice.hidden,true);
 const interrupted=list();let otherAnswer;
 const confirmation=api.confirmListAction(interrupted,'fixture',()=>{throw Error('mutation interdite');},refresh,()=>new Promise(r=>otherAnswer=r));
 receive({data:'change-possible'});assert.equal(notice.hidden,false);
 otherAnswer(true);await confirmation;
 assert.match(messages.at(-1).m,/autre onglet/);
 const before=writes;await api.saveForm(f,()=>{writes++;},async()=>{},'OK');assert.equal(writes,before);
 await api.confirmListAction(list(),'fixture',write,refresh,()=>{throw Error('confirmation interdite');});assert.equal(mutations,2);
 console.log('OK formulaires admin : verrou, restauration, double soumission et distinction écriture/actualisation.');
})().catch(error=>{console.error(error);process.exitCode=1;});
