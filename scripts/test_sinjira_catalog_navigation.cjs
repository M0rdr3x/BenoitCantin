'use strict';
// Runs the real collection module and shared URL helper with synthetic data only.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(root, name), 'utf8');
const shared = read('assets/js/sinjira-supabase.js');
const source = read('assets/js/sinjira-reads-v24-4-61.js');
function extract(start, end) {
  const a = shared.indexOf(start), b = shared.indexOf(end, a + start.length);
  assert.ok(a >= 0 && b > a, 'Shared source not found: ' + start);
  return shared.slice(a,b).replace('export function','function');
}
const helper = extract('export function safeInternalDestination(', '\nexport async function requireUser(');
// Use the real HTML escaping function, not a copy.
const escapeLine = shared.split('\n').find(line => line.startsWith('export function escapeHtml('));
assert.ok(escapeLine, 'HTML escape function not found');
const escapeSource = escapeLine.replace('export function','function');
const importLine = source.split('\n')[0];
assert.match(importLine, /^import \{.*safeInternalDestination.*\} from '\.\/sinjira-supabase\.js';$/);
assert.equal(source.split('load().catch(error=>{').length, 2);
const code = source.slice(importLine.length).replace('load().catch(error=>{','globalThis.completed=load().catch(error=>{');
const fallback = '/projets/sinjira/romans/';
const cases = [
  ['local','/projets/sinjira/romans/demo.html?lang=fr&mode=1#p2','/projets/sinjira/romans/livre.html',
    ['/projets/sinjira/romans/demo.html?lang=fr&amp;mode=1#p2','/projets/sinjira/romans/livre.html']],
  ['external','https://evil.invalid/','//evil.invalid/',[fallback]],
  ['scheme','javascript:alert(1)','data:text/html,test',[fallback]],
  ['encoded','/%2fevil.invalid/','/%5cevil.invalid/',[fallback]],
  ['normalization','/romans/../admin/','/romans/%2e%2e/admin/',[fallback]],
  ['whitespace',' /romans/','/romans/\tfoo',[fallback]],
  ['missing',null,undefined,[fallback]],
  ['invalid-type',{},42,[fallback]],
  ['escape','/demo/?q="test"','/romans/?a=1&b=2',['/demo/?q=%22test%22','/romans/?a=1&amp;b=2']],
  ['first','javascript:alert(1)','//evil.invalid/',['/projets/sinjira/romans/lire-demo.html','/compte/liseuse.html?edition=integrale',fallback]]
];
let checks=0;
function eq(actual,expected,label){assert.deepEqual(actual,expected,label);checks++;}
async function run(){
  for(const [id,demo_path,public_path,expected] of cases){
    const attributes = new Map();
    const box = {innerHTML:'',setAttribute:(k,v)=>attributes.set(k,v),querySelectorAll:()=>[],addEventListener(){}};
    const status = {};
    const novel = {id,slug:id==='first'?'la-cendre-du-jugement':id,title:'<script>test</script> "citation" & suite',status:'published',demo_path,public_path};
    const library = [{novel_id:id,progress_percent:42,last_page:7}];
    const queries = [];
    const ctx = {URL, location:{origin:'https://www.benoitcantin.com'},document:{
      body:{dataset:{v18Page:'reads-v24-4-61'}},
      querySelector:selector=>selector==='[data-reader-library]'?box:status
    }, requireUser:async()=>({id:'fixture-user'}),setStatus(){},
    getSupabase:()=>({from(table){
      queries.push(table);
      const query={select(){return this},in(){return this},order(){return Promise.resolve({error:null,data:[novel]})},
        eq(k,v){eq([k,v],['user_id','fixture-user'],id+' owner filter');return Promise.resolve({error:null,data:library})}};
      return query;
    }})};
    vm.createContext(ctx);
    vm.runInContext(helper+'\n'+escapeSource+'\n'+code,ctx,{timeout:1000,filename:'catalogue-source.js'});
    await ctx.completed;
    eq(attributes.get('aria-busy'),'false',id+' loading state');
    eq(queries,['sinjira_novels','sinjira_reader_library'],id+' read only');
    eq(Array.from(box.innerHTML.matchAll(/href="([^"]*)"/g),m=>m[1]),expected,id+' exact rendered links');
    eq(box.innerHTML.includes('Continuer ma lecture'),false,id+' no false resume');
    eq(Array.from(box.innerHTML.matchAll(/<progress[^>]*aria-label="([^"]*)"/g),m=>m[1]),['Progression enregistrée, édition non identifiée : &lt;script&gt;test&lt;/script&gt; &quot;citation&quot; &amp; suite'],id+' escaped progress name');
    eq(box.innerHTML.includes('progression enregistrée 42% (édition non identifiée)'),true,id+' legacy progress');
    eq(box.innerHTML.includes('<script>test</script>'),false,id+' escaped title');
    eq(box.innerHTML.includes('&lt;script&gt;test&lt;/script&gt;'),true,id+' visible escaped title');
    eq(Array.from(box.innerHTML.matchAll(/<button[^>]*aria-label="([^"]*)"/g),m=>m[1]),['Retirer de ma bibliothèque : &lt;script&gt;test&lt;/script&gt; &quot;citation&quot; &amp; suite'],id+' unique escaped action name');
  }
  console.log('PASS: '+checks+' assertions, '+cases.length+' synthetic catalogue scenarios');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
