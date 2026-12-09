'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(process.env.VAULT_TEST_SOURCE||path.join(__dirname,'../assets/js/sinjira-consciousness-vault-v25.js'),'utf8');
function harness(){
  const nodes=new Map(), events={}, pending=[], status=[];
  let now=100000, nextTimer=0;
  function node(selector){
    if(!nodes.has(selector))nodes.set(selector,{hidden:false,innerHTML:'',textContent:'',value:'',disabled:false,
      reset(){},focus(){},matches(s){return s===selector},addEventListener(n,f){events[selector+':'+n]=f}});
    return nodes.get(selector);
  }
  const document={hidden:false,querySelector:node,querySelectorAll:()=>[node('[data-vault-lock]'),node('[data-vault-open]')],addEventListener(n,f){events[n]=f}};
  const ctx={document,atob,Date:class extends Date{static now(){return now}},TextEncoder,
    navigator:{userAgent:'',platform:''},crypto:{randomUUID:()=> 'synthetic-device-key'},localStorage:{getItem:()=>null,setItem(){}},
    setTimeout:()=>++nextTimer,clearTimeout(){},setInterval:()=>++nextTimer,clearInterval(){},
    getSupabase:()=>({functions:{invoke:(_name,{body})=>new Promise((resolve,reject)=>pending.push({body,resolve,reject}))}}),
    escapeHtml:s=>String(s),formatDate:s=>String(s),setStatus:(_n,s)=>status.push(s),confirm:()=>true,
    FormData:class{get(k){return {entry_id:'',entry_type:'note',content_payload:'synthetic'}[k]}},
    addEventListener(n,f){events[n]=f}};
  const code=source.replace(/^import .*;\n/,'').replace(/\nboot\(\);\s*$/,'')+'\nObject.assign(globalThis,{openVault,loadEntries,localLock,armVaultSession,saveEntry,deleteEntry,revokeAndLock,wireEvents,handleVaultFailure,setBusy,observeAuthChange});';
  vm.runInNewContext(code,ctx);ctx.wireEvents();ctx.localLock('',false);
  return {ctx,node,events,status,document,tick:n=>{now+=n},take(action){const p=pending.shift();assert.equal(p?.body.action,action);return p},pending};
}
const ok=(p,data={})=>p.resolve({data:{ok:true,...data},error:null});
const sample={id:'entry',entry_type:'note',content_payload:'SYNTHETIC_PRIVATE'};
function locked(h){assert.equal(h.node('[data-vault-workspace]').hidden,true);assert.equal(h.node('[data-vault-entry-count]').textContent,'0');assert.ok(!h.node('[data-vault-entries]').innerHTML.includes(sample.content_payload));}
async function main(){
  // Positive control: a current response must still render.
  {const h=harness();h.ctx.armVaultSession('a',300);const op=h.ctx.loadEntries();ok(h.take('list_entries'),{entries:[sample]});await op;assert.ok(h.node('[data-vault-entries]').innerHTML.includes(sample.content_payload));}
  // Late read after local lock or replacement session must never render.
  for(const replacement of [false,true]){const h=harness();h.ctx.armVaultSession('a',300);const op=h.ctx.loadEntries();const p=h.take('list_entries');h.ctx.localLock();if(replacement)h.ctx.armVaultSession('b',300);ok(p,{entries:[sample]});await op;locked(h);}
  // Pagehide during open, including failure/challenge, must not reopen or announce.
  for(const failure of [false,true]){const h=harness();const op=h.ctx.openVault();const p=h.take('open_session');h.events.pagehide();const before=h.status.length;if(failure)p.resolve({data:{ok:false,code:'SECURITY_CHALLENGE_REQUIRED'},error:null});else ok(p,{vault_session_id:'a',expires_in_seconds:300});await op;locked(h);assert.equal(h.pending.length,0);assert.equal(h.status.length,before);}
  // Timers can be throttled: check expiry and time spent hidden on return.
  {const h=harness();h.ctx.armVaultSession('a',1);const op=h.ctx.loadEntries();h.tick(1001);ok(h.take('list_entries'),{entries:[sample]});await op;locked(h);}
  {const h=harness();h.ctx.armVaultSession('a',300);h.document.hidden=true;h.events.visibilitychange();h.tick(61000);h.document.hidden=false;h.events.visibilitychange();locked(h);}
  // Pending mutation may finish server-side, but cannot change locked DOM or status.
  for(const action of ['create_entry','delete_entry']){const h=harness();h.ctx.armVaultSession('a',300);const op=action==='create_entry'?h.ctx.saveEntry({}):h.ctx.deleteEntry('entry');const p=h.take(action);h.ctx.localLock();const before=h.status.length;ok(p);await op;locked(h);assert.equal(h.status.length,before);assert.equal(h.pending.length,0);}
  {const h=harness();h.ctx.setBusy(true);assert.equal(h.node('[data-vault-lock]').disabled,false);assert.equal(h.node('[data-vault-open]').disabled,true);}
  {const h=harness();h.ctx.armVaultSession('a',300);h.ctx.handleVaultFailure({code:'AUTH_REQUIRED'});locked(h);}
  // Account/session changes and AAL downgrades invalidate private DOM and pending reads.
  function auth(user='u',sid='s',aal='aal2'){
    const payload=Buffer.from(JSON.stringify({sub:user,session_id:sid,aal})).toString('base64url');
    return {user:{id:user},access_token:`header.${payload}.signature`};
  }
  for(const [event,session] of [['SIGNED_OUT',null],['SIGNED_IN',auth('v')],['SIGNED_IN',auth('u','t')],['TOKEN_REFRESHED',auth('u','s','aal1')],['TOKEN_REFRESHED',{user:{id:'u'},access_token:'invalid'}]]){
    const h=harness();h.ctx.observeAuthChange('INITIAL_SESSION',auth());h.ctx.armVaultSession('a',300);
    const first=h.ctx.loadEntries();ok(h.take('list_entries'),{entries:[sample]});await first;
    const late=h.ctx.loadEntries(),p=h.take('list_entries');h.ctx.observeAuthChange(event,session);locked(h);
    ok(p,{entries:[sample]});await late;locked(h);
  }
  {const h=harness();h.ctx.observeAuthChange('INITIAL_SESSION',auth());h.ctx.armVaultSession('a',300);
    const op=h.ctx.loadEntries();h.ctx.observeAuthChange('TOKEN_REFRESHED',auth());ok(h.take('list_entries'),{entries:[sample]});await op;
    assert.ok(h.node('[data-vault-entries]').innerHTML.includes(sample.content_payload));}
  {const h=harness();h.ctx.observeAuthChange('INITIAL_SESSION',auth());const op=h.ctx.openVault();const p=h.take('open_session');
    h.ctx.observeAuthChange('SIGNED_OUT',null);ok(p,{vault_session_id:'a',expires_in_seconds:300});await op;locked(h);assert.equal(h.pending.length,0);}
  console.log('PASS: 18 vault lock race and fail-closed scenarios');
}
main().catch(e=>{console.error(e);process.exitCode=1});
