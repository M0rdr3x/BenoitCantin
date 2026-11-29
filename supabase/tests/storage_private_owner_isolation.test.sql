-- Tests de cloisonnement effectif Storage, uniquement sur PostgreSQL local.
-- Les objets sont des métadonnées synthétiques, jamais des fichiers réels.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(15);

-- Les compartiments de données sensibles ne peuvent jamais devenir publics.
-- Les compartiments historiques ou non activés peuvent être absents en local.
select is((select count(*)::int from storage.buckets
  where id in ('sinjira-character-sources','sinjira-character-submissions',
               'sinjira-life-story-exports','sinjira-private-documents')
    and public is distinct from false),
  0,'aucun compartiment sensible ne peut être public');

-- Une politique applicable à anon (directement, via PUBLIC ou héritage)
-- contredirait le contrat actuel de métadonnées privées.
select is((select count(*)::int from pg_policy p
  cross join lateral unnest(p.polroles) as r(role_oid)
  where p.polrelid='storage.objects'::regclass
    and case when r.role_oid=0 then true
      else pg_has_role('anon',r.role_oid,'USAGE') end),
  0,'aucune politique Storage objects applicable au rôle anonyme');

select is((select count(*)::int from pg_class c
  cross join (values ('anon'),('authenticated')) as r(role_name)
  where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
    and pg_has_role(r.role_name,c.relowner,'USAGE')),
  0,'aucun rôle navigateur ne bénéficie des droits de propriétaire Storage');

select is((select count(*)::int from pg_class c
  cross join (values ('anon'),('authenticated')) as r(role_name)
  where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
    and (has_table_privilege(r.role_name,c.oid,'TRUNCATE,REFERENCES,TRIGGER')
      or case when current_setting('server_version_num')::int >= 170000
        then has_table_privilege(r.role_name,c.oid,'MAINTAIN') else false end)),
  0,'aucun droit direct non CRUD sur les métadonnées Storage');


select is((select count(*)::int from storage.buckets
  where id='sinjira-character-sources' and public is false),
  1,'le compartiment canonique des photos reste privé');
select is((select count(*)::int from storage.buckets
  where id='sinjira-character-submissions' and public is distinct from false),
  0,'le compartiment historique, si présent localement, ne peut pas être public');
select ok((select relrowsecurity from pg_class where oid='storage.objects'::regclass),
  'RLS active sur les métadonnées Storage');

insert into storage.objects(bucket_id,name) values
 ('sinjira-character-sources','10000000-0000-4000-8000-000000000001/acl-contract-a.webp'),
 ('sinjira-character-sources','10000000-0000-4000-8000-000000000002/acl-contract-b.webp');

set local role authenticated;
set local request.jwt.claim.sub='10000000-0000-4000-8000-000000000001';
set local request.jwt.claims='{"sub":"10000000-0000-4000-8000-000000000001","role":"authenticated","aal":"aal2"}';

select is((select auth.uid()::text),'10000000-0000-4000-8000-000000000001'::text,
  'identité de test A effectivement active');
select is((select count(*)::int from storage.objects where bucket_id='sinjira-character-sources' and name='10000000-0000-4000-8000-000000000001/acl-contract-a.webp'),
  1,'A peut lire son propre objet');
select is((select count(*)::int from storage.objects where bucket_id='sinjira-character-sources' and name='10000000-0000-4000-8000-000000000002/acl-contract-b.webp'),
  0,'A ne peut lire l objet B');
select throws_ok($$insert into storage.objects(bucket_id,name) values ('sinjira-character-sources','10000000-0000-4000-8000-000000000002/acl-contract-cross.webp')$$,
  '42501',null,'A ne peut écrire dans le dossier B');
select lives_ok($$insert into storage.objects(bucket_id,name) values ('sinjira-character-sources','10000000-0000-4000-8000-000000000001/acl-contract-own.webp')$$,
  'A conserve son droit d écriture légitime');

set local request.jwt.claim.sub='10000000-0000-4000-8000-000000000002';
set local request.jwt.claims='{"sub":"10000000-0000-4000-8000-000000000002","role":"authenticated","aal":"aal2"}';
select is((select auth.uid()::text),'10000000-0000-4000-8000-000000000002'::text,
  'identité de test B effectivement active');
select is((select count(*)::int from storage.objects where bucket_id='sinjira-character-sources' and name='10000000-0000-4000-8000-000000000001/acl-contract-a.webp'),
  0,'B ne peut lire l objet A');
select is((select count(*)::int from storage.objects where bucket_id='sinjira-character-sources' and name='10000000-0000-4000-8000-000000000002/acl-contract-b.webp'),
  1,'B peut encore lire son propre objet');

reset role;
select * from finish();
rollback;
