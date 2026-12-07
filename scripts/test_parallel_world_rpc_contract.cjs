'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {audit, signatures, fingerprint, verifyHistorical} = require('./validate_parallel_world_rpc_contract.cjs');
const guard = 'v_admin:=private.require_sinjira_admin_aal2();';
const header = "language plpgsql\nsecurity definer\nset search_path to 'pg_catalog','public','private','auth'";
const sql = Object.entries(signatures).map(([n,t]) => {
 const args = t ? t.split(',').map((type,i)=>`p_${i} ${type}`).join(',') : '';
 return `create or replace function public.${n}(${args})\nreturns jsonb\n${header}\nas $$\ndeclare\n v_admin uuid;\nbegin\n ${guard}\n return '{}'::jsonb;\nend;\n$$;\nrevoke all on function public.${n}(${t}) from public,anon;\ngrant execute on function public.${n}(${t}) to authenticated,service_role;`;
}).join('\n');
const good = s => audit(s).every(x=>x.pass);
const bad = (s,label) => assert.ok(audit(s).some(x=>!x.pass && x.label.includes(label)),label);
test('canonique: 38 assertions',()=>{assert.equal(audit(sql).length,38);assert.ok(good(sql));});
test('garde déplacée vers seconde RPC, total global inchangé',()=>{const changed=sql.replace(guard,'').replace(guard,guard+'\n '+guard);bad(changed,'AAL2');});
test('garde après une instruction',()=>bad(sql.replace(guard,'perform 1; '+guard),'AAL2'));
test('garde commentée',()=>bad(sql.replace(guard,'-- '+guard),'AAL2'));
test('garde dans un bloc commentaire',()=>bad(sql.replace(guard,'/* '+guard+' */'),'AAL2'));
test('SECURITY DEFINER absent',()=>bad(sql.replace('security definer','security invoker'),'SECURITY DEFINER'));
test('search_path dérivé',()=>bad(sql.replace("'pg_catalog','public','private','auth'","'public'"),'search_path'));
test('révocation manquante',()=>bad(sql.replace('revoke all on function public.admin_parallel_list_cycles() from public,anon;',''),'REVOKE'));
test('grant élargi',()=>bad(sql.replace('to authenticated,service_role;','to authenticated,service_role,anon;'),'GRANT'));
test('grant additionnel',()=>bad(sql+'\ngrant execute on function public.admin_parallel_list_cycles() to anon;','ACL canoniques seules'));
test('signature altérée',()=>bad(sql.replace('p_0 uuid','p_0 text'),'signature'));
test('fonction supplémentaire',()=>bad(sql+'\n'+sql.split('revoke all')[0].replace('admin_parallel_list_cycles','admin_parallel_extra'),'inventaire exact'));
test('doublon ACL',()=>bad(sql+'\nrevoke all on function public.admin_parallel_list_cycles() from public,anon;','REVOKE'));

test('empreintes de référence connues pour abc',()=>{
 assert.deepEqual(fingerprint(Buffer.from('abc')), {sha256:'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',blob:'f2ba8f84ab5c1bce84a7b441cb1959cfc7093b7f'});
});
test('un SQL synthétique qui satisfait le contrat ne passe pas le verrou historique',()=>{assert.ok(good(sql));assert.equal(verifyHistorical(Buffer.from(sql)),false);});
test('empreinte calculée sur les octets, pas le texte normalisé',()=>{assert.notDeepEqual(fingerprint(Buffer.from('a\n')),fingerprint(Buffer.from('a\r\n')));});
test('entrée non binaire refusée',()=>assert.throws(()=>fingerprint('abc'),TypeError));
test('CLI refuse une fixture même structurellement valide',()=>{
 const fs=require('node:fs'), os=require('node:os'), path=require('node:path'), {spawnSync}=require('node:child_process');
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'rpc-bi-'));
 try {const f=path.join(tmp,'fixture.sql');fs.writeFileSync(f,sql);const r=spawnSync(process.execPath,[path.join(__dirname,'validate_parallel_world_rpc_contract.cjs'),f],{encoding:'utf8'});assert.equal(r.status,1);assert.match(r.stderr,/migration historique non identique/);}
 finally {fs.rmSync(tmp,{recursive:true,force:true});}
});
