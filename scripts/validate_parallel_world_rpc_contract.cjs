'use strict';
// Contrat statique ciblé sur le DDL canonique V24.4.92, pas un parseur SQL.
const signatures = {
  admin_parallel_list_cycles: '',
  admin_parallel_list_responses: 'uuid',
  admin_parallel_list_stories: 'uuid',
  admin_parallel_save_cycle: 'uuid,date,text,text,text,text,timestamptz,timestamptz',
  admin_parallel_set_cycle_status: 'uuid,text',
  admin_parallel_publish_story: 'uuid,text,uuid,text,text,text',
  admin_parallel_retract_story: 'uuid'
};
function audit(sql) {
  // Les commentaires/blocs non canoniques nécessitent une revue manuelle.
  const s = sql.replace(/^\s*--[^\n]*$/gm, '').toLowerCase();
  const canonical = !/\/\*|--/.test(s);
  const blocks = [...s.matchAll(/^create\s+or\s+replace\s+function\s+public\.(admin_parallel_\w+)\s*\(([^)]*)\)\s*returns\s+jsonb\s+([\s\S]*?)\bas\s+\$\$([\s\S]*?)\$\$\s*;/gm)];
  const lines = s.split(/\r?\n/).map(l => l.trim());
  const expectedAcl = new Set();
  const checks = [];
  const add = (label, pass) => checks.push({label, pass: Boolean(pass)});
  add('format canonique sans commentaires inline/blocs', canonical);
  add('inventaire exact des sept RPC', blocks.length === 7 && new Set(blocks.map(b => b[1])).size === 7 && blocks.every(b => Object.hasOwn(signatures,b[1])));
  for (const [name, types] of Object.entries(signatures)) {
    const found = blocks.filter(b => b[1] === name);
    const b = found[0] || [];
    const args = (b[2] || '').trim();
    const declared = args ? args.split(',').map(a => a.trim().split(/\s+/).slice(1).join(' ')).join(',') : '';
    const header = (b[3] || '').trim().replace(/\s+/g, ' ');
    const body = b[4] || '';
    const revoke = `revoke all on function public.${name}(${types}) from public,anon;`;
    const grant = `grant execute on function public.${name}(${types}) to authenticated,service_role;`;
    expectedAcl.add(revoke); expectedAcl.add(grant);
    add(`${name}: signature`, found.length === 1 && declared === types);
    add(`${name}: SECURITY DEFINER et search_path`, /^language plpgsql (?:stable )?security definer set search_path to 'pg_catalog','public','private','auth'$/.test(header));
    add(`${name}: AAL2 première instruction`, /^\s*declare\b[^;]*(?:;[^;]*)*?\bbegin\s+v_admin\s*:=\s*private\.require_sinjira_admin_aal2\(\)\s*;/s.test(body) && (body.match(/private\.require_sinjira_admin_aal2\(\)/g)||[]).length === 1);
    add(`${name}: REVOKE exact`, lines.filter(l => l === revoke).length === 1);
    add(`${name}: GRANT exact`, lines.filter(l => l === grant).length === 1);
  }
  const acl = lines.filter(l => /^(grant|revoke)\b/.test(l));
  add('ACL canoniques seules', acl.length === expectedAcl.size && acl.every(l => expectedAcl.has(l)));
  return checks;
}
// La migration historique est immuable, pas une référence à actualiser automatiquement.
const {createHash} = require('node:crypto');
const EXPECTED_SHA256 = 'aa261ff6e57d8074b15c18e207c681ce24c7da5e7634768c2d6386138fa72d92';
const EXPECTED_BLOB = 'df0d9c5070eb2576848a82f03add4fd0d5800855';
function fingerprint(bytes) {
  if (!Buffer.isBuffer(bytes)) throw new TypeError('Octets requis');
  return {
    sha256: createHash('sha256').update(bytes).digest('hex'),
    blob: createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex')
  };
}
function verifyHistorical(bytes) {
  const actual = fingerprint(bytes);
  return actual.sha256 === EXPECTED_SHA256 && actual.blob === EXPECTED_BLOB;
}
module.exports = {audit, signatures, fingerprint, verifyHistorical};
if (require.main === module) {
  const fs = require('node:fs');
  if (process.argv.length !== 3) { console.error('Usage: node scripts/validate_parallel_world_rpc_contract.cjs <migration.sql>'); process.exit(2); }
  try {
    const bytes = fs.readFileSync(process.argv[2]);
    if (!verifyHistorical(bytes)) { console.error('ECHEC: migration historique non identique à la référence V25'); process.exit(1); }
    const checks = audit(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
    for (const c of checks) console.log(`${c.pass ? 'OK' : 'ECHEC'} ${c.label}`);
    const n = checks.filter(c => c.pass).length;
    console.log(`${n}/${checks.length} assertions statiques satisfaites`);
    process.exitCode = n === checks.length ? 0 : 1;
  } catch(e) { console.error(e.message); process.exitCode = 2; }
}
