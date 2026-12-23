'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(process.env.PWA_TEST_SOURCE || path.join(__dirname,'../assets/js/site.js'),'utf8');
const start = source.indexOf('  function appendPwaAssets() {');
const end = source.indexOf('\n  appendCompatStylesheet();',start);
assert.ok(start>=0 && end>start,'PWA loader not found');
function target(){
  const events=new Map();
  return {events,addEventListener(n,fn){if(!events.has(n))events.set(n,new Set());events.get(n).add(fn)},
    removeEventListener(n,fn){const group=events.get(n);if(group){group.delete(fn);if(!group.size)events.delete(n)}},
    emit(n,event={}){for(const fn of [...(events.get(n)||[])])fn(event)}};
}
function setup({ready='interactive',visibility='visible',pathname='/',idle=true,cancelIdle=true}={}){
  let id=0, appended=0;
  const timers=new Map(), idles=new Map(), script=Object.assign(target(),{setAttribute(){}});
  const doc=Object.assign(target(),{readyState:ready,visibilityState:visibility,querySelector:()=>null,createElement:()=>script,head:{appendChild(n){assert.equal(n,script);appended++}}});
  const window=Object.assign(target(),{location:{pathname},setTimeout(fn,ms){assert.equal(ms,1200);timers.set(++id,fn);return id},clearTimeout(n){timers.delete(n)}});
  if(idle)window.requestIdleCallback=(fn,options)=>{assert.equal(options.timeout,1500);idles.set(++id,fn);return id};
  if(cancelIdle)window.cancelIdleCallback=n=>idles.delete(n);
  vm.runInNewContext(source.slice(start,end)+'\nappendPwaAssets();',{doc,window});
  function run(queue){assert.equal(queue.size,1);const [key,fn]=queue.entries().next().value;queue.delete(key);fn();return fn;}
  return {doc,window,script,timers,idles,appended:()=>appended,timeout:()=>run(timers),idle:()=>run(idles),
    load(){doc.readyState='complete';window.emit('load')},visible(v){doc.visibilityState=v;doc.emit('visibilitychange')},
    prompt(){const event={preventDefault(){throw Error('loader must not prevent native prompt')}};window.emit('beforeinstallprompt',event);return event}};
}
let count=0;
function test(name,fn){fn();count++;console.log('PASS '+name)}
function clean(h){assert.equal(h.appended(),1);assert.equal(h.timers.size,0);assert.equal(h.idles.size,0);for(const n of ['load','pagehide','pageshow'])assert.equal(h.window.events.has(n),false);assert.equal(h.doc.events.has('visibilitychange'),false)}
test('load + idle, one append and cleanup',()=>{const h=setup();assert.equal(h.timers.size,0);h.load();h.timeout();h.idle();clean(h);h.window.emit('pageshow');assert.equal(h.appended(),1)});
test('home already complete',()=>{const h=setup({ready:'complete',pathname:'/index.html'});h.timeout();h.idle();clean(h)});
test('non-home remains immediate',()=>{const h=setup({pathname:'/compte/'});clean(h)});
test('fallback without requestIdleCallback',()=>{const h=setup({ready:'complete',idle:false});h.timeout();clean(h)});
test('hidden at load, resume on visibility',()=>{const h=setup({visibility:'hidden'});h.load();assert.equal(h.timers.size,0);h.visible('visible');h.timeout();h.idle();clean(h)});
test('pagehide before timer, stale callback ignored',()=>{const h=setup({ready:'complete'});const stale=[...h.timers.values()][0];h.window.emit('pagehide');assert.equal(h.timers.size,0);stale();assert.equal(h.idles.size,0);h.window.emit('pageshow');stale();assert.equal(h.idles.size,0);h.timeout();h.idle();clean(h)});
test('pagehide after timer, stale idle ignored',()=>{const h=setup({ready:'complete'});h.timeout();const stale=[...h.idles.values()][0];h.window.emit('pagehide');assert.equal(h.idles.size,0);h.window.emit('pageshow');h.timeout();stale();assert.equal(h.appended(),0);assert.equal(h.idles.size,1);h.idle();clean(h)});
test('uncancellable idle is harmless when suspended',()=>{const h=setup({ready:'complete',cancelIdle:false});h.timeout();h.window.emit('pagehide');h.idle();assert.equal(h.appended(),0);h.window.emit('pageshow');h.timeout();h.idle();clean(h)});
test('visibility does not resume suspended document',()=>{const h=setup({ready:'complete'});h.window.emit('pagehide');h.visible('hidden');h.visible('visible');assert.equal(h.timers.size,0);h.window.emit('pageshow');h.timeout();h.idle();clean(h)});
test('load during suspension does not start work',()=>{const h=setup();h.window.emit('pagehide');h.load();assert.equal(h.timers.size,0);h.window.emit('pageshow');h.timeout();h.idle();clean(h)});
test('native prompt retains priority before load',()=>{const h=setup();const event=h.prompt();clean(h);assert.equal(h.script.sinjiraPendingInstallPrompt,event);h.script.emit('load');assert.equal(h.window.events.has('beforeinstallprompt'),false);assert.equal(h.script.sinjiraPendingInstallPrompt,undefined)});
test('native prompt while hidden waits for visibility',()=>{const h=setup({visibility:'hidden'});const event=h.prompt();assert.equal(h.appended(),0);h.visible('visible');clean(h);assert.equal(h.script.sinjiraPendingInstallPrompt,event)});
test('native prompt while suspended waits for pageshow',()=>{const h=setup({ready:'complete'});h.window.emit('pagehide');const event=h.prompt();assert.equal(h.appended(),0);h.visible('visible');assert.equal(h.appended(),0);h.window.emit('pageshow');clean(h);assert.equal(h.script.sinjiraPendingInstallPrompt,event);h.script.emit('error');assert.equal(h.window.events.has('beforeinstallprompt'),false)});
test('repeated visibility and pageshow do not duplicate timers',()=>{const h=setup({ready:'complete'});h.visible('visible');h.window.emit('pageshow');assert.equal(h.timers.size,1);h.timeout();h.visible('visible');h.window.emit('pageshow');assert.equal(h.idles.size,1);h.idle();clean(h)});
console.log(`PASS ${count} home PWA lifecycle scenarios`);
