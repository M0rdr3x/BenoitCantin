const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-admin-console-core.js'),'utf8');
const start=source.indexOf('const busyForms='),end=source.indexOf('async function requireSinjiraAdmin()',start);
assert.ok(start>=0&&end>start);
const messages=[];
const api=vm.runInNewContext(source.slice(start,end)+'\n({beginForm,saveForm,rememberProjectDraft,canReplaceProjectDraft,resetProjectDraft})',{status:{},setStatus:(n,m,k)=>messages.push({m,k})});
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
const editForm={elements:fields,querySelector(){return mode;},reset(){fields.name.value='';fields.allow_tester_requests.checked=true;}};
api.rememberProjectDraft(editForm);assert.match(mode.textContent,/Modification/);
assert.equal(api.canReplaceProjectDraft(editForm,()=>{throw Error('confirmation inutile');}),true);
fields.name.value='Brouillon';assert.equal(api.canReplaceProjectDraft(editForm,()=>{prompts++;return false;}),false);
assert.equal(fields.name.value,'Brouillon');assert.equal(fields.id.value,'fixture-existing');assert.equal(prompts,1);
assert.equal(api.canReplaceProjectDraft(editForm,()=>true),true);
api.resetProjectDraft(editForm);assert.equal(fields.id.value,'');assert.equal(fields.slug.value,'');assert.match(mode.textContent,/Création/);
assert.equal(api.canReplaceProjectDraft(editForm,()=>false),true);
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
 console.log('OK formulaires admin : verrou, restauration, double soumission et distinction écriture/actualisation.');
})().catch(error=>{console.error(error);process.exitCode=1;});
