const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-admin-life-story-v24-5-2.js'),'utf8').replace(/^import[^\n]+\n/,'').replace(/\nboot\(\);\s*$/,'');
(async()=>{
 const nodes=new Map();const get=sel=>{if(!nodes.has(sel))nodes.set(sel,{dataset:{},hidden:true,textContent:'',focus(){},setAttribute(){},replaceChildren(){this.textContent=''}});return nodes.get(sel)};
 const doc={querySelector:get,querySelectorAll:()=>[],addEventListener(){}};
 let accept=false;
 const api=vm.runInNewContext(code+'\n({runAction,markConfirmed,dismissLinks,authorize:()=>{authorized=true;ready=true},pending:()=>{linksPending=true},isReady:()=>ready,isPending:()=>linksPending})',{document:doc,getSupabase:()=>({}),escapeHtml:String,friendlyBackendMessage:String,confirm:()=>accept});
 let count=0;await api.runAction(()=>count++);assert.equal(count,0);
 api.authorize();let release;const first=api.runAction(()=>{count++;return new Promise(r=>release=r)});await api.runAction(()=>count++);assert.equal(count,1);release();await first;
 api.pending();await api.runAction(()=>count++);assert.equal(count,1);api.dismissLinks();assert.equal(api.isPending(),true);
 accept=true;api.dismissLinks();assert.equal(api.isPending(),false);
 await api.runAction(async()=>{api.markConfirmed();throw Error('read');});assert.equal(api.isReady(),false);assert.match(get('[data-legacy-admin-status]').textContent,/enregistrée/);
 await api.runAction(()=>count++);assert.equal(count,1);await api.runAction(()=>count++,{refresh:true});assert.equal(count,2);
 console.log('OK héritage: verrou initial, doublons, liens uniques et confirmation de résultat.');
})().catch(e=>{console.error(e);process.exitCode=1});
