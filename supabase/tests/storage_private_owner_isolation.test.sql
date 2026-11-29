-- Tests de cloisonnement effectif Storage, uniquement sur PostgreSQL local.
-- Les objets sont des métadonnées synthétiques, jamais des fichiers réels.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(16);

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

-- Répétition transactionnelle sur la pile locale jetable uniquement.
-- Les ACL du schéma géré diffèrent des ACL hébergées : afficher l'état
-- initial, puis vérifier un retrait ciblé, sans migration de production.
select diag('ACL Storage locales avant répétition : ' || coalesce((
  select string_agg(format('%s:%s:%s',c.relname,r.role_name,p.privilege),
                    ', ' order by c.relname,r.role_name,p.privilege)
  from pg_class c
  cross join (values ('anon'),('authenticated')) as r(role_name)
  cross join (values ('TRUNCATE'),('REFERENCES'),('TRIGGER'),('MAINTAIN')) as p(privilege)
  where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
    and case when p.privilege='MAINTAIN'
             and current_setting('server_version_num')::int < 170000 then false
             else has_table_privilege(r.role_name,c.oid,p.privilege) end
),'aucune attribution excessive'));

create temp table storage_acl_before on commit drop as
select c.oid,a.grantor,a.grantee,a.privilege_type,a.is_grantable
from pg_class c
cross join lateral aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
  and not (a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)
    and a.privilege_type in ('TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'));

-- REVOKE dépend du rôle qui a accordé le privilège. Inventorier les
-- attributions directes et héritées sans afficher de données utilisateur.
select diag('ACL Storage : propriétaire, grantor et bénéficiaire : ' || coalesce((
  select string_agg(format('%s:%s:%s:%s:%s', c.relname,
    c.relowner::regrole, a.grantor::regrole,
    case when a.grantee=0 then 'PUBLIC' else a.grantee::regrole::text end,
    a.privilege_type), ', ' order by c.relname,a.grantor,a.grantee,a.privilege_type)
  from pg_class c
  cross join lateral aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
  where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
    and a.privilege_type in ('TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')
    and case when a.grantee=0 then true
      else pg_has_role('anon',a.grantee,'USAGE')
        or pg_has_role('authenticated',a.grantee,'USAGE') end
),'aucune attribution correspondante'));

do $storage_acl$
declare
  item record;
  original_role name := current_user;
begin
  -- Les seuls bénéficiaires modifiables sont PUBLIC, anon et authenticated.
  -- Aucune appartenance, aucun attribut de rôle, aucun CASCADE ni nouveau grant.
  for item in
    select c.relname, a.grantor, g.rolname as grantor_name,
      case when a.grantee=0 then 'PUBLIC'
           else format('%I',a.grantee::regrole::text) end as grantee_sql,
      a.privilege_type
    from pg_class c
    cross join lateral aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
    join pg_roles g on g.oid=a.grantor
    where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
      and a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)
      and a.privilege_type in ('TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')
    order by c.relname,a.grantor,a.grantee,a.privilege_type
  loop
    if item.grantor_name not in ('postgres','supabase_admin','supabase_storage_admin')
       or not pg_has_role(session_user,item.grantor,'SET') then
      raise exception 'STORAGE_ACL_GRANTOR_NOT_AUTHORIZED: %',item.grantor_name;
    end if;
    execute format('set local role %I',item.grantor_name);
    execute format('revoke %s on table storage.%I from %s restrict',
      item.privilege_type,item.relname,item.grantee_sql);
    execute format('set local role %I',original_role);
  end loop;
end
$storage_acl$;

with after_acl as (
  select c.oid,a.grantor,a.grantee,a.privilege_type,a.is_grantable
  from pg_class c
  cross join lateral aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
  where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
    and not (a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)
      and a.privilege_type in ('TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'))
), differences as (
  (select * from storage_acl_before except select * from after_acl)
  union all
  (select * from after_acl except select * from storage_acl_before)
)
select is((select count(*)::int from differences),0,
  'le retrait local ne modifie aucun autre droit ni délégation Storage');

-- Vérifier le résultat strict du retrait avant les tests de cloisonnement.
-- ROLLBACK en fin de fichier : aucune modification persistante.
select is((
  select string_agg(format('%s:%s:%s',c.relname,r.role_name,p.privilege),
                    ', ' order by c.relname,r.role_name,p.privilege)
  from pg_class c
  cross join (values ('anon'),('authenticated')) as r(role_name)
  cross join (values ('TRUNCATE'),('REFERENCES'),('TRIGGER'),('MAINTAIN')) as p(privilege)
  where c.oid in ('storage.objects'::regclass,'storage.buckets'::regclass)
    and case when p.privilege='MAINTAIN'
             and current_setting('server_version_num')::int < 170000 then false
             else has_table_privilege(r.role_name,c.oid,p.privilege) end
),null::text,'aucun droit direct non CRUD sur les métadonnées Storage');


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
