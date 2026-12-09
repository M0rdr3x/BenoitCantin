'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(process.env.VAULT_TEST_SOURCE||path.join(__dirname,'../assets/js/sinjira-consciousness-vault-v25.js'),'utf8');
function harness(){
  const nodes=new Map(), events={}, pending=[], status=[];
  let now=100000, mono=100000, nextTimer=0;
  let active=null;
  function node(selector){
    if(!nodes.has(selector))nodes.set(selector,{hidden:false,innerHTML:'',textContent:'',value:'',disabled:false,
      reset(){},focus(){active=this},contains(other){return this===other||other?.parent===this},matches(s){return s===selector},addEventListener(n,f){events[selector+':'+n]=f}});
    return nodes.get(selector);
  }
  const document={hidden:false,get activeElement(){return active},querySelector:node,querySelectorAll:()=>[node('[data-vault-lock]'),node('[data-vault-open]')],addEventListener(n,f){events[n]=f}};
  const ctx={document,atob,performance:{now:()=>mono},Date:class extends Date{static now(){return now}},TextEncoder,
    navigator:{userAgent:'',platform:''},crypto:{randomUUID:()=> 'synthetic-device-key'},localStorage:{getItem:()=>null,setItem(){}},
    setTimeout:()=>++nextTimer,clearTimeout(){},setInterval:()=>++nextTimer,clearInterval(){},
    getSupabase:()=>({functions:{invoke:(_name,{body})=>new Promise((resolve,reject)=>pending.push({body,resolve,reject}))}}),
    escapeHtml:s=>String(s),formatDate:s=>String(s),setStatus:(_n,s)=>status.push(s),confirm:()=>true,
    FormData:class{get(k){return {entry_id:'',entry_type:'note',content_payload:'synthetic'}[k]}},
    addEventListener(n,f){events[n]=f}};
  const code=source.replace(/^import .*;\n/,'').replace(/\nboot\(\);\s*$/,'')+'\nObject.assign(globalThis,{openVault,loadEntries,localLock,armVaultSession,saveEntry,deleteEntry,revokeAndLock,wireEvents,handleVaultFailure,setBusy,observeAuthChange});';
  vm.runInNewContext(code,ctx);ctx.wireEvents();ctx.localLock('',false);
  return {ctx,node,events,status,document,tick:n=>{now+=n;mono+=n},wall:n=>{now+=n},take(action){const p=pending.shift();assert.equal(p?.body.action,action);return p},pending};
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
  // Focus stays usable without exposing private data, including during busy operations.
  {const h=harness();h.ctx.armVaultSession('a',300);const panel=h.node('[data-vault-workspace]');panel.hidden=false;
    const input=h.node('[data-vault-entry-content]');input.parent=panel;input.focus();h.ctx.setBusy(true);
    h.node('[data-vault-risk]').textContent='Protection V25 · risque 42/100';h.ctx.localLock();locked(h);
    assert.equal(h.document.activeElement,h.node('[data-vault-locked-heading]'));assert.equal(h.node('[data-vault-risk]').textContent,'Protection V25 active');}
  {const h=harness();const panel=h.node('[data-vault-workspace]');panel.hidden=false;const input=h.node('[data-vault-entry-content]');input.parent=panel;input.focus();h.document.hidden=true;h.ctx.localLock();assert.equal(h.document.activeElement,input);}
  {const h=harness();const panel=h.node('[data-vault-workspace]');panel.hidden=false;const input=h.node('[data-vault-entry-content]');input.parent=panel;input.focus();h.events.pagehide();assert.equal(h.document.activeElement,input);locked(h);}
  {const h=harness();const outside=h.node('outside');outside.focus();h.ctx.localLock();assert.equal(h.document.activeElement,outside);}
  {const h=harness();const lockedPanel=h.node('[data-vault-locked]');const heading=h.node('[data-vault-locked-heading]');heading.parent=lockedPanel;const open=h.node('[data-vault-open]');open.parent=lockedPanel;open.focus();
    const op=h.ctx.openVault();assert.equal(h.document.activeElement,heading);ok(h.take('open_session'),{vault_session_id:'a',expires_in_seconds:300});await new Promise(setImmediate);assert.equal(h.document.activeElement,h.node('[data-vault-open-heading]'));ok(h.take('list_entries'),{entries:[]});await op;}
  // A malformed or oversized TTL must never open the private workspace.
  for(const ttl of [undefined,null,0,-1,301,'300',Infinity,1.5]){
    const h=harness();const op=h.ctx.openVault();ok(h.take('open_session'),{vault_session_id:'a',expires_in_seconds:ttl});await op;
    locked(h);assert.equal(h.pending.length,0);
  }
  // Network delay consumes the local TTL, including complete expiry before reply.
  {const h=harness();const op=h.ctx.openVault();const p=h.take('open_session');h.tick(300001);
    ok(p,{vault_session_id:'a',expires_in_seconds:300});await op;locked(h);assert.equal(h.pending.length,0);}
  {const h=harness();const op=h.ctx.openVault();const p=h.take('open_session');h.tick(240000);
    ok(p,{vault_session_id:'a',expires_in_seconds:300});await new Promise(setImmediate);const read=h.take('list_entries');h.tick(60001);ok(read,{entries:[sample]});await op;locked(h);}
  // A backward wall-clock change cannot extend the lease or hidden interval.
  {const h=harness();h.ctx.armVaultSession('a',300);const op=h.ctx.loadEntries(),p=h.take('list_entries');h.tick(300001);h.wall(-600000);ok(p,{entries:[sample]});await op;locked(h);}
  {const h=harness();h.ctx.armVaultSession('a',300);h.document.hidden=true;h.events.visibilitychange();h.tick(60001);h.wall(-600000);h.document.hidden=false;h.events.visibilitychange();locked(h);}
  {const h=harness();h.ctx.armVaultSession('a',300);h.document.hidden=true;h.events.visibilitychange();h.tick(60001);await assert.rejects(h.ctx.saveEntry({}),/Session de coffre invalide/);locked(h);assert.equal(h.pending.length,0);}
  // Wall time still protects on platforms whose monotonic clock stops in sleep.
  {const h=harness();h.ctx.armVaultSession('a',300);const op=h.ctx.loadEntries(),p=h.take('list_entries');h.wall(300001);ok(p,{entries:[sample]});await op;locked(h);}
  console.log('PASS: 37 vault lock race, fail-closed, focus and lifetime scenarios');
}
const watchdog=setTimeout(()=>{console.error('FAIL: unresolved vault test promise');process.exit(1)},5000);
main().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>clearTimeout(watchdog));
