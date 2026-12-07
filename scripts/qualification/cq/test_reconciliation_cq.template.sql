-- CQ : transaction locale, jamais sur la base hébergée.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(10);
create temp table cq_before as select oid,pg_get_functiondef(oid) as definition,proacl::text as acl
from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()');
select lives_ok($cq_test$@@GUARD@@$cq_test$,'CQ garde existante conforme acceptée');
select is((select oid from cq_before),to_regprocedure('private.require_sinjira_admin_aal2()')::oid,'CQ OID conservé');
select is((select definition from cq_before),pg_get_functiondef(to_regprocedure('private.require_sinjira_admin_aal2()')),'CQ définition conservée');
select is((select acl from cq_before),(select proacl::text from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()')),'CQ ACL conservées');
alter function private.require_sinjira_admin_aal2() volatile;
select throws_ok($cq_test$@@GUARD@@$cq_test$,'P0001','CQ_GUARD_DIVERGENT','CQ divergence volatilité refusée');
select is((select provolatile::text from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()')),'v','CQ aucune réparation silencieuse de volatilité');
alter function private.require_sinjira_admin_aal2() stable;
grant execute on function private.require_sinjira_admin_aal2() to anon;
select throws_ok($cq_test$@@GUARD@@$cq_test$,'P0001','CQ_GUARD_DIVERGENT','CQ divergence ACL refusée');
select ok(has_function_privilege('anon','private.require_sinjira_admin_aal2()','EXECUTE'),'CQ aucune réparation silencieuse des ACL');
revoke execute on function private.require_sinjira_admin_aal2() from anon;
select lives_ok($cq_test$@@GUARD@@$cq_test$,'CQ conforme après retrait de la perturbation locale');
select is((select acl from cq_before),(select proacl::text from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()')),'CQ ACL historiques restaurées par le test');
select * from finish();
rollback;
