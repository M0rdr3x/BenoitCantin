const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-reads-v24-4-61.js'),'utf8');
const start=source.indexOf('function progressValue('),end=source.indexOf('async function load()',start);
assert.ok(start>=0&&end>start);
const escapeLine=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-supabase.js'),'utf8').split('\n').find(l=>l.startsWith('export function escapeHtml('));
assert.ok(escapeLine);
const api=vm.runInNewContext(escapeLine.replace('export function','function')+'\n'+source.slice(start,end)+'\n({progressValue,progressBar,requireRows,actionLock})');
assert.equal(api.progressValue(null),null);
assert.equal(api.progressValue('invalid'),null);
assert.equal(api.progressValue(0),0);
assert.equal(api.progressValue(120),100);
assert.equal(api.progressValue(-5),0);
assert.match(api.progressBar(45,'Roman'),/<progress max="100" value="45"/);
assert.equal(api.progressBar(null),'');
assert.throws(()=>api.requireRows({data:null}),/invalide/);
assert.equal(api.requireRows({data:[]}).length,0);
const lock=api.actionLock();assert.equal(lock.start(),true);assert.equal(lock.start(),false);
lock.finish();assert.equal(lock.start(),true);lock.finish(true);assert.equal(lock.start(),false);
assert.match(source,/ignoreDuplicates:true/);
assert.match(source,/library=requireRows\(await readLibrary\(\)\)/);
assert.match(source,/Modification confirmée, mais collection non actualisée/);
assert.match(source,/Voir le statut de la démo/);
console.log('OK collection: progression, réponses invalides, verrou, protection des données existantes.');

// Exercise actual collection mutations, not only the isolated lock helper.
async function mutationScenarios(){
  const shared=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-supabase.js'),'utf8');
  const a=shared.indexOf('export function safeInternalDestination('),b=shared.indexOf('\nexport async function requireUser(',a);
  assert.ok(a>=0&&b>a);
  const helper=shared.slice(a,b).replace('export function','function');
  const escape=shared.split('\n').find(l=>l.startsWith('export function escapeHtml(')).replace('export function','function');
  assert.equal(source.split('void mutate(button,').length,2);
  assert.equal(source.split('load().catch(error=>{').length,2);
  const code=source.slice(source.indexOf('\n')).replace('void mutate(button,','globalThis.mutation=mutate(button,').replace('load().catch(error=>{','globalThis.loaded=load().catch(error=>{');
  let checks=0;
  function eq(actual,expected,label){assert.deepEqual(actual,expected,label);checks++;}
  async function fixture({saved=false,allow=true,writeError=false,refreshError=false}={}){
    const writes=[],messages=[],dialogs=[],attributes=new Map();let reads=0,listener,release;
    const pending=new Promise(resolve=>{release=resolve;});
    let library=saved?[{novel_id:'n',last_page:7,progress_percent:42}]:[];
    const original={dataset:saved?{v2461RemoveRead:'n'}:{v2461AddRead:'n'},disabled:false,hasAttribute:k=>saved&&k==='data-v2461-remove-read',closest(){return this;},focus(){doc.activeElement=this;}};
    const replacement={dataset:saved?{v2461AddRead:'n'}:{v2461RemoveRead:'n'},disabled:false,focus(){doc.activeElement=this;}};
    const status={setAttribute(){},focus(){doc.activeElement=this;}};
    let rendered=0,html='';
    const box={get innerHTML(){return html;},set innerHTML(value){html=value;rendered++;if(rendered>1)doc.activeElement=doc.body;},setAttribute:(k,v)=>attributes.set(k,v),querySelectorAll:()=>[rendered>1?replacement:original],addEventListener:(k,fn)=>{listener=fn;},contains:()=>true};
    const doc={body:{dataset:{v18Page:'reads-v24-4-61'}},activeElement:original,querySelector:s=>s==='[data-reader-library]'?box:status};
    const client={from(table){let op='read',filters=[];return {
      select(){return this;},in(){return this;},order(){return Promise.resolve({data:[{id:'n',slug:'n',title:'Roman',status:'published'}],error:null});},
      eq(k,v){filters.push([k,v]);return this;},delete(){op='delete';return this;},
      upsert(payload,options){op='upsert';writes.push({op,payload:JSON.parse(JSON.stringify(payload)),options:JSON.parse(JSON.stringify(options))});return this;},
      then(resolve,reject){return (async()=>{
        eq(table,'sinjira_reader_library','table');
        if(op==='read'){eq(filters,[['user_id','fixture-user']],'owner read');reads++;return refreshError&&reads>1?{error:Error('refresh')}:{data:library,error:null};}
        if(op==='delete'){writes.push({op,filters:JSON.parse(JSON.stringify(filters))});}
        await pending;
        if(writeError)return {error:Error('network')};
        library=op==='delete'?[]:[{novel_id:'n',last_page:1,progress_percent:0}];return {error:null};
      })().then(resolve,reject);}
    };}};
    const ctx={URL,location:{origin:'https://www.benoitcantin.com'},document:doc,requireUser:async()=>({id:'fixture-user'}),getSupabase:()=>client,confirm:message=>{dialogs.push(message);return allow;},setStatus:(n,m,t)=>messages.push([m,t])};
    vm.createContext(ctx);vm.runInContext(helper+'\n'+escape+'\n'+code,ctx,{timeout:1000});await ctx.loaded;
    function click(){listener({target:original});return ctx.mutation;}
    return {ctx,click,release,writes,messages,dialogs,attributes,original,replacement,status,doc,box};
  }
  const add=await fixture();const first=add.click();eq(add.original.disabled,true,'locked before network');eq(add.attributes.get('aria-busy'),'true','busy');await add.click();eq(add.writes.length,1,'duplicate click blocked');add.release();await first;
  eq(add.writes[0].options,{onConflict:'user_id,novel_id',ignoreDuplicates:true},'non-overwriting add');eq(add.writes[0].payload.user_id,'fixture-user','owner add');eq(add.writes[0].payload.novel_id,'n','novel add');eq(add.replacement.disabled,false,'unlocked after refresh');eq(add.doc.activeElement===add.replacement,true,'focus restored');eq(add.attributes.get('aria-busy'),'false','idle');eq(add.messages.at(-1)[1],'success','confirmed success');
  const cancel=await fixture({saved:true,allow:false});await cancel.click();eq(cancel.writes.length,0,'cancelled removal');eq(cancel.dialogs,['Retirer « Roman » de votre bibliothèque? Votre progression enregistrée dans cette bibliothèque sera supprimée.'],'named destructive confirmation');eq(cancel.original.disabled,false,'cancel keeps action available');
  const remove=await fixture({saved:true});const removal=remove.click();remove.release();await removal;eq(remove.writes,[{op:'delete',filters:[['user_id','fixture-user'],['novel_id','n']]}],'delete scoped to owner and novel');eq(remove.messages.at(-1)[1],'success','remove success');
  for(const options of [{writeError:true},{refreshError:true}]){
    const f=await fixture(options);const mutation=f.click();f.release();await mutation;eq(f.original.disabled,true,'uncertain state locked');eq(f.attributes.get('aria-busy'),'false','error clears busy');eq(f.doc.activeElement===f.status,true,'error focus');eq(f.messages.at(-1)[1],'error','error status');eq(f.messages.at(-1)[0].startsWith(options.writeError?'Modification non confirmée':'Modification confirmée, mais collection non actualisée'),true,'distinct outcomes');await f.click();eq(f.writes.length,1,'no retry before reload');
  }
  console.log('PASS: '+checks+' assertions, 5 synthetic mutation scenarios');
}
let deadline;
Promise.race([mutationScenarios(),new Promise((_,reject)=>{deadline=setTimeout(()=>reject(Error('Mutation scenarios timed out')),3000);})]).catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(deadline));
