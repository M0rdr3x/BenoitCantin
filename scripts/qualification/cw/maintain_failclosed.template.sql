-- CW : tests négatifs locaux; toutes les perturbations sont annulées.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
set local role postgres;
select plan(14);
select ok(not exists(select 1 from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname in ('public','private') and c.relkind in ('r','p') and (has_table_privilege('anon',c.oid,'MAINTAIN') or has_table_privilege('authenticated',c.oid,'MAINTAIN'))),'CW baseline sans MAINTAIN client');
create table public.cw_maintain_probe(id integer);
alter table public.cw_maintain_probe enable row level security;
grant maintain on public.cw_maintain_probe to anon, service_role;

create role cw_fixture_owner nologin;
create table private.cw_owner_probe(id integer);
alter table private.cw_owner_probe enable row level security;
alter table private.cw_owner_probe owner to cw_fixture_owner;
grant maintain on private.cw_owner_probe to authenticated;
select throws_ok($cw_test$@@CANONICAL@@$cw_test$,'P0001','UNEXPECTED_TABLE_OWNER','CW propriétaire divergent refusé');
select ok(has_table_privilege('anon','public.cw_maintain_probe','MAINTAIN'),'CW droit témoin intact après refus propriétaire');
select ok(has_table_privilege('authenticated','private.cw_owner_probe','MAINTAIN'),'CW objet divergent intact');
drop table private.cw_owner_probe;
drop role cw_fixture_owner;

alter default privileges for role postgres grant maintain on tables to anon;
select throws_ok($cw_test$@@CANONICAL@@$cw_test$,'P0001','GLOBAL_MAINTAIN_DEFAULT_REQUIRES_REVIEW','CW ACL globale refusée');
select ok(exists(select 1 from pg_default_acl d cross join lateral aclexplode(d.defaclacl) a where d.defaclrole='postgres'::regrole and d.defaclnamespace=0 and d.defaclobjtype='r' and a.grantee='anon'::regrole::oid and a.privilege_type='MAINTAIN'),'CW ACL globale non modifiée');
select ok(has_table_privilege('anon','public.cw_maintain_probe','MAINTAIN'),'CW droit témoin intact après refus global');
alter default privileges for role postgres revoke maintain on tables from anon;

create role cw_fixture_inherited nologin;
grant cw_fixture_inherited to authenticated;
grant maintain on public.cw_maintain_probe to cw_fixture_inherited;
select ok(has_table_privilege('authenticated','public.cw_maintain_probe','MAINTAIN'),'CW droit hérité effectivement présent');
select throws_ok($cw_test$@@CANONICAL@@$cw_test$,'P0001','EFFECTIVE_MAINTAIN_REMAINS','CW droit hérité résiduel refusé');
select ok(has_table_privilege('anon','public.cw_maintain_probe','MAINTAIN'),'CW révocation directe annulée après échec final');
select ok(has_table_privilege('authenticated','public.cw_maintain_probe','MAINTAIN') and has_table_privilege('service_role','public.cw_maintain_probe','MAINTAIN'),'CW droits hérités et serveur conservés');
revoke maintain on public.cw_maintain_probe from cw_fixture_inherited;
revoke cw_fixture_inherited from authenticated;
drop role cw_fixture_inherited;
select lives_ok($cw_test$@@CANONICAL@@$cw_test$,'CW correctif réussit après retrait des divergences');
select ok(not has_table_privilege('anon','public.cw_maintain_probe','MAINTAIN') and not has_table_privilege('authenticated','public.cw_maintain_probe','MAINTAIN'),'CW droits clients supprimés');
select ok(has_table_privilege('service_role','public.cw_maintain_probe','MAINTAIN'),'CW droit serveur conservé');
select * from finish();
rollback;
