begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(13);
select ok(current_setting('server_version_num')::int >= 170000,
          'remediation actually tested on PG17+');
select is(
  (select count(*)::int from pg_class c join pg_namespace n on n.oid=c.relnamespace
   where n.nspname in ('public','private') and c.relkind in ('r','p')
     and (has_table_privilege('anon',c.oid,'MAINTAIN')
       or has_table_privilege('authenticated',c.oid,'MAINTAIN'))),
  0, 'no effective browser MAINTAIN after migration'
);
select is(
  (select count(*)::int from pg_default_acl d
   left join pg_namespace n on n.oid=d.defaclnamespace
   cross join lateral aclexplode(d.defaclacl) a
   where d.defaclrole='postgres'::regrole and (d.defaclnamespace=0 or n.nspname in ('public','private'))
     and d.defaclobjtype='r' and a.privilege_type='MAINTAIN'
     and a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)),
  0, 'postgres default MAINTAIN absent'
);
set local role postgres;
create table public.security_maintain_future_acl_probe (id integer);
alter table public.security_maintain_future_acl_probe enable row level security;
select ok(
  not has_table_privilege('anon','public.security_maintain_future_acl_probe','MAINTAIN')
  and not has_table_privilege('authenticated','public.security_maintain_future_acl_probe','MAINTAIN'),
  'new postgres-owned table does not inherit browser MAINTAIN'
);
-- Deliberately introduce synthetic excessive permissions in both schemas.
-- The actual canonical migration is replayed below, not a reimplementation.
create table private.security_maintain_future_acl_probe (id integer);
alter table private.security_maintain_future_acl_probe enable row level security;
grant maintain on public.security_maintain_future_acl_probe, private.security_maintain_future_acl_probe to anon, authenticated, service_role;
grant select(id) on private.security_maintain_future_acl_probe to authenticated;
grant truncate on private.security_maintain_future_acl_probe to anon;
alter default privileges for role postgres in schema public, private grant maintain on tables to anon, authenticated, service_role;
select ok(
  has_table_privilege('anon','public.security_maintain_future_acl_probe','MAINTAIN')
  and has_table_privilege('authenticated','private.security_maintain_future_acl_probe','MAINTAIN'),
  'synthetic excessive privileges are present before replay'
);

-- Capture explicit ACLs, including grantors and grant options, except precisely
-- the three target grantees' MAINTAIN. Preserve owner/service MAINTAIN too.
create temp view maintain_preserved_table_acl as
select c.oid,a.grantor,a.grantee,a.privilege_type,a.is_grantable
from pg_class c join pg_namespace n on n.oid=c.relnamespace
cross join lateral aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
where n.nspname in ('public','private') and c.relkind in ('r','p')
and not (a.privilege_type='MAINTAIN' and (a.grantee=0 or a.grantee in (select oid from pg_roles where rolname in ('anon','authenticated'))));
create temp table maintain_preserved_table_before on commit drop as select * from maintain_preserved_table_acl;

create temp view maintain_preserved_default_acl as
select d.defaclrole,d.defaclnamespace,d.defaclobjtype,a.grantor,a.grantee,a.privilege_type,a.is_grantable
from pg_default_acl d cross join lateral aclexplode(d.defaclacl) a
where not (d.defaclrole in (select oid from pg_roles where rolname='postgres')
  and d.defaclnamespace in (select oid from pg_namespace where nspname in ('public','private'))
and d.defaclobjtype='r' and a.privilege_type='MAINTAIN'
and (a.grantee=0 or a.grantee in (select oid from pg_roles where rolname in ('anon','authenticated'))));
create temp table maintain_preserved_default_before on commit drop as select * from maintain_preserved_default_acl;

-- Column grants are independent of table ACLs; compare them separately.
create temp view maintain_preserved_column_acl as
select c.oid,att.attnum,a.grantor,a.grantee,a.privilege_type,a.is_grantable
from pg_class c join pg_namespace n on n.oid=c.relnamespace
join pg_attribute att on att.attrelid=c.oid and att.attnum>0 and not att.attisdropped
cross join lateral aclexplode(att.attacl) a
where n.nspname in ('public','private') and c.relkind in ('r','p');
create temp table maintain_preserved_column_before on commit drop as select * from maintain_preserved_column_acl;

-- BEGIN EXACT CANONICAL MAINTAIN REPLAY
-- Candidat à une migration générée par le CLI; jamais exécuté directement en production.
-- PostgreSQL 17+, propriétaires applicatifs postgres uniquement.
do $remediation$
declare
  item record;
begin
  if current_setting('server_version_num')::int < 170000 then
    raise exception 'PG17_REQUIRED_FOR_MAINTAIN';
  end if;
  if not pg_has_role(current_user,'postgres','USAGE') then
    raise exception 'POSTGRES_OWNER_REQUIRED';
  end if;
  perform set_config('lock_timeout','5s',true);
  perform set_config('statement_timeout','60s',true);

  -- Refus explicite si le périmètre de propriété diverge de l'audit.
  if exists (
    select 1 from pg_class c join pg_namespace n on n.oid=c.relnamespace
    where n.nspname in ('public','private') and c.relkind in ('r','p')
      and c.relowner <> 'postgres'::regrole
      and (has_table_privilege('anon',c.oid,'MAINTAIN')
        or has_table_privilege('authenticated',c.oid,'MAINTAIN'))
  ) then raise exception 'UNEXPECTED_TABLE_OWNER'; end if;

  -- Une ACL globale ne peut pas être annulée par un retrait par schéma.
  if exists (
    select 1 from pg_default_acl d cross join lateral aclexplode(d.defaclacl) a
    where d.defaclrole='postgres'::regrole and d.defaclnamespace=0
      and d.defaclobjtype='r' and a.privilege_type='MAINTAIN'
      and a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)
  ) then raise exception 'GLOBAL_MAINTAIN_DEFAULT_REQUIRES_REVIEW'; end if;

  for item in
    select n.nspname,c.relname from pg_class c
    join pg_namespace n on n.oid=c.relnamespace
    where n.nspname in ('public','private') and c.relkind in ('r','p')
      and c.relowner='postgres'::regrole
      and (has_table_privilege('anon',c.oid,'MAINTAIN')
        or has_table_privilege('authenticated',c.oid,'MAINTAIN'))
    order by n.nspname,c.relname
  loop
    execute format('revoke maintain on table %I.%I from public, anon, authenticated',
                   item.nspname,item.relname);
  end loop;
  execute 'alter default privileges for role postgres in schema public, private revoke maintain on tables from public, anon, authenticated';

  if exists (
    select 1 from pg_class c join pg_namespace n on n.oid=c.relnamespace
    where n.nspname in ('public','private') and c.relkind in ('r','p')
      and (has_table_privilege('anon',c.oid,'MAINTAIN')
        or has_table_privilege('authenticated',c.oid,'MAINTAIN'))
  ) then raise exception 'EFFECTIVE_MAINTAIN_REMAINS'; end if;
  if exists (
    select 1 from pg_default_acl d
    join pg_namespace n on n.oid=d.defaclnamespace
    cross join lateral aclexplode(d.defaclacl) a
    where d.defaclrole='postgres'::regrole and n.nspname in ('public','private')
      and d.defaclobjtype='r' and a.privilege_type='MAINTAIN'
      and a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)
  ) then raise exception 'POSTGRES_DEFAULT_MAINTAIN_REMAINS'; end if;
  -- Les ACL du rôle hébergeur supabase_admin ne sont pas modifiées.
end
$remediation$;
-- END EXACT CANONICAL MAINTAIN REPLAY

select is(
  (select count(*)::int from pg_class c join pg_namespace n on n.oid=c.relnamespace
   where n.nspname in ('public','private') and c.relkind in ('r','p')
   and (has_table_privilege('anon',c.oid,'MAINTAIN') or has_table_privilege('authenticated',c.oid,'MAINTAIN'))),
  0, 'canonical migration removes all effective browser MAINTAIN'
);
with differences as (
  (select * from maintain_preserved_table_before except select * from maintain_preserved_table_acl)
  union all
  (select * from maintain_preserved_table_acl except select * from maintain_preserved_table_before)
)
select is((select count(*)::int from differences),0,'canonical migration preserves every other table ACL including service and owner MAINTAIN');
with differences as (
  (select * from maintain_preserved_default_before except select * from maintain_preserved_default_acl)
  union all
  (select * from maintain_preserved_default_acl except select * from maintain_preserved_default_before)
)
select is((select count(*)::int from differences),0,'canonical migration preserves unrelated default ACLs and managed owners');
select ok(has_column_privilege('authenticated','private.security_maintain_future_acl_probe','id','SELECT')
  and has_table_privilege('anon','private.security_maintain_future_acl_probe','TRUNCATE')
  and has_table_privilege('service_role','private.security_maintain_future_acl_probe','MAINTAIN'),
  'canonical migration preserves unrelated synthetic permissions and service MAINTAIN');
create table private.security_maintain_after_replay_probe (id integer);
alter table private.security_maintain_after_replay_probe enable row level security;
select ok(not has_table_privilege('anon','private.security_maintain_after_replay_probe','MAINTAIN')
  and not has_table_privilege('authenticated','private.security_maintain_after_replay_probe','MAINTAIN')
  and has_table_privilege('service_role','private.security_maintain_after_replay_probe','MAINTAIN'),
  'new private table retains intended service default but no browser MAINTAIN');

with differences as (
  (select * from maintain_preserved_column_before except select * from maintain_preserved_column_acl)
  union all
  (select * from maintain_preserved_column_acl except select * from maintain_preserved_column_before)
)
select is((select count(*)::int from differences),0,'canonical migration preserves every column ACL and delegation on pre-existing tables');
select is(
  (select count(*)::int from pg_default_acl d
   left join pg_namespace n on n.oid=d.defaclnamespace
   cross join lateral aclexplode(d.defaclacl) a
   where d.defaclrole='postgres'::regrole and (d.defaclnamespace=0 or n.nspname in ('public','private'))
     and d.defaclobjtype='r' and a.privilege_type='MAINTAIN'
     and a.grantee in (0,'anon'::regrole::oid,'authenticated'::regrole::oid)),
  0, 'canonical replay removes targeted global and schema default MAINTAIN'
);
create table public.security_maintain_after_replay_probe (id integer);
alter table public.security_maintain_after_replay_probe enable row level security;
select ok(not has_table_privilege('anon','public.security_maintain_after_replay_probe','MAINTAIN')
  and not has_table_privilege('authenticated','public.security_maintain_after_replay_probe','MAINTAIN')
  and has_table_privilege('service_role','public.security_maintain_after_replay_probe','MAINTAIN'),
  'new public table retains intended service default but no browser MAINTAIN');

select * from finish();
rollback;
