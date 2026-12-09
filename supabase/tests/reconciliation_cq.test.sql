-- CQ : transaction locale, jamais sur la base hébergée.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(10);
create temp table cq_before as select oid,pg_get_functiondef(oid) as definition,proacl::text as acl
from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()');
select lives_ok($cq_test$-- CQ : proposition locale, pas une migration de production.
-- Garde absente : création historique. Garde présente : contrôle strict, aucune DDL.
do $cq$
declare
  target oid;
  compliant boolean;
begin
  if current_user <> 'postgres' then raise exception 'CQ_REQUIRES_POSTGRES'; end if;
  target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  if target is null then
    execute $create$create function private.require_sinjira_admin_aal2()
returns uuid
language plpgsql
stable
security definer
set search_path=pg_catalog,public,auth
as $$
declare
  v_user uuid:=auth.uid();
  v_role text:=coalesce(auth.jwt()->>'role','');
begin
  if v_role='service_role' then return v_user; end if;
  if v_user is null or not public.is_sinjira_admin(v_user) then raise exception 'ADMIN_REQUIRED'; end if;
  if coalesce(auth.jwt()->>'aal','aal1')<>'aal2' then raise exception 'MFA_REQUIRED'; end if;
  return v_user;
end;
$$;$create$;
    revoke all on function private.require_sinjira_admin_aal2() from public,anon,authenticated;
    grant execute on function private.require_sinjira_admin_aal2() to service_role;
    target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  end if;
  select p.prokind='f' and l.lanname='plpgsql'
    and p.prorettype='uuid'::pg_catalog.regtype and not p.proretset
    and p.prosecdef and not p.proisstrict and not p.proleakproof
    and p.provolatile='s' and p.proparallel='u'
    and p.procost=100 and p.prorows=0 and p.prosupport::oid=0
    and pg_catalog.pg_get_userbyid(p.proowner)='postgres'
    and p.proconfig=array['search_path=pg_catalog, public, auth']
    and pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p.prosrc,'UTF8')),'hex')='189ed7ee14389ddeebfa27f528b98871bb9fe4d6a23255640f71adaddc998da0'
    and (select count(*)=2 and bool_and(
      a.grantor=p.proowner and a.grantee in (p.proowner,'service_role'::pg_catalog.regrole::oid)
      and a.privilege_type='EXECUTE' and not a.is_grantable
    ) from pg_catalog.aclexplode(p.proacl) a)
    and not pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
    and not pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
    and pg_catalog.has_function_privilege('service_role',p.oid,'EXECUTE')
  into compliant
  from pg_catalog.pg_proc p join pg_catalog.pg_language l on l.oid=p.prolang
  where p.oid=target;
  if compliant is distinct from true then raise exception 'CQ_GUARD_DIVERGENT'; end if;
end;
$cq$;
$cq_test$,'CQ garde existante conforme acceptée');
select is((select oid from cq_before),to_regprocedure('private.require_sinjira_admin_aal2()')::oid,'CQ OID conservé');
select is((select definition from cq_before),pg_get_functiondef(to_regprocedure('private.require_sinjira_admin_aal2()')),'CQ définition conservée');
select is((select acl from cq_before),(select proacl::text from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()')),'CQ ACL conservées');
alter function private.require_sinjira_admin_aal2() volatile;
select throws_ok($cq_test$-- CQ : proposition locale, pas une migration de production.
-- Garde absente : création historique. Garde présente : contrôle strict, aucune DDL.
do $cq$
declare
  target oid;
  compliant boolean;
begin
  if current_user <> 'postgres' then raise exception 'CQ_REQUIRES_POSTGRES'; end if;
  target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  if target is null then
    execute $create$create function private.require_sinjira_admin_aal2()
returns uuid
language plpgsql
stable
security definer
set search_path=pg_catalog,public,auth
as $$
declare
  v_user uuid:=auth.uid();
  v_role text:=coalesce(auth.jwt()->>'role','');
begin
  if v_role='service_role' then return v_user; end if;
  if v_user is null or not public.is_sinjira_admin(v_user) then raise exception 'ADMIN_REQUIRED'; end if;
  if coalesce(auth.jwt()->>'aal','aal1')<>'aal2' then raise exception 'MFA_REQUIRED'; end if;
  return v_user;
end;
$$;$create$;
    revoke all on function private.require_sinjira_admin_aal2() from public,anon,authenticated;
    grant execute on function private.require_sinjira_admin_aal2() to service_role;
    target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  end if;
  select p.prokind='f' and l.lanname='plpgsql'
    and p.prorettype='uuid'::pg_catalog.regtype and not p.proretset
    and p.prosecdef and not p.proisstrict and not p.proleakproof
    and p.provolatile='s' and p.proparallel='u'
    and p.procost=100 and p.prorows=0 and p.prosupport::oid=0
    and pg_catalog.pg_get_userbyid(p.proowner)='postgres'
    and p.proconfig=array['search_path=pg_catalog, public, auth']
    and pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p.prosrc,'UTF8')),'hex')='189ed7ee14389ddeebfa27f528b98871bb9fe4d6a23255640f71adaddc998da0'
    and (select count(*)=2 and bool_and(
      a.grantor=p.proowner and a.grantee in (p.proowner,'service_role'::pg_catalog.regrole::oid)
      and a.privilege_type='EXECUTE' and not a.is_grantable
    ) from pg_catalog.aclexplode(p.proacl) a)
    and not pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
    and not pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
    and pg_catalog.has_function_privilege('service_role',p.oid,'EXECUTE')
  into compliant
  from pg_catalog.pg_proc p join pg_catalog.pg_language l on l.oid=p.prolang
  where p.oid=target;
  if compliant is distinct from true then raise exception 'CQ_GUARD_DIVERGENT'; end if;
end;
$cq$;
$cq_test$,'P0001','CQ_GUARD_DIVERGENT','CQ divergence volatilité refusée');
select is((select provolatile::text from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()')),'v','CQ aucune réparation silencieuse de volatilité');
alter function private.require_sinjira_admin_aal2() stable;
grant execute on function private.require_sinjira_admin_aal2() to anon;
select throws_ok($cq_test$-- CQ : proposition locale, pas une migration de production.
-- Garde absente : création historique. Garde présente : contrôle strict, aucune DDL.
do $cq$
declare
  target oid;
  compliant boolean;
begin
  if current_user <> 'postgres' then raise exception 'CQ_REQUIRES_POSTGRES'; end if;
  target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  if target is null then
    execute $create$create function private.require_sinjira_admin_aal2()
returns uuid
language plpgsql
stable
security definer
set search_path=pg_catalog,public,auth
as $$
declare
  v_user uuid:=auth.uid();
  v_role text:=coalesce(auth.jwt()->>'role','');
begin
  if v_role='service_role' then return v_user; end if;
  if v_user is null or not public.is_sinjira_admin(v_user) then raise exception 'ADMIN_REQUIRED'; end if;
  if coalesce(auth.jwt()->>'aal','aal1')<>'aal2' then raise exception 'MFA_REQUIRED'; end if;
  return v_user;
end;
$$;$create$;
    revoke all on function private.require_sinjira_admin_aal2() from public,anon,authenticated;
    grant execute on function private.require_sinjira_admin_aal2() to service_role;
    target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  end if;
  select p.prokind='f' and l.lanname='plpgsql'
    and p.prorettype='uuid'::pg_catalog.regtype and not p.proretset
    and p.prosecdef and not p.proisstrict and not p.proleakproof
    and p.provolatile='s' and p.proparallel='u'
    and p.procost=100 and p.prorows=0 and p.prosupport::oid=0
    and pg_catalog.pg_get_userbyid(p.proowner)='postgres'
    and p.proconfig=array['search_path=pg_catalog, public, auth']
    and pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p.prosrc,'UTF8')),'hex')='189ed7ee14389ddeebfa27f528b98871bb9fe4d6a23255640f71adaddc998da0'
    and (select count(*)=2 and bool_and(
      a.grantor=p.proowner and a.grantee in (p.proowner,'service_role'::pg_catalog.regrole::oid)
      and a.privilege_type='EXECUTE' and not a.is_grantable
    ) from pg_catalog.aclexplode(p.proacl) a)
    and not pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
    and not pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
    and pg_catalog.has_function_privilege('service_role',p.oid,'EXECUTE')
  into compliant
  from pg_catalog.pg_proc p join pg_catalog.pg_language l on l.oid=p.prolang
  where p.oid=target;
  if compliant is distinct from true then raise exception 'CQ_GUARD_DIVERGENT'; end if;
end;
$cq$;
$cq_test$,'P0001','CQ_GUARD_DIVERGENT','CQ divergence ACL refusée');
select ok(has_function_privilege('anon','private.require_sinjira_admin_aal2()','EXECUTE'),'CQ aucune réparation silencieuse des ACL');
revoke execute on function private.require_sinjira_admin_aal2() from anon;
select lives_ok($cq_test$-- CQ : proposition locale, pas une migration de production.
-- Garde absente : création historique. Garde présente : contrôle strict, aucune DDL.
do $cq$
declare
  target oid;
  compliant boolean;
begin
  if current_user <> 'postgres' then raise exception 'CQ_REQUIRES_POSTGRES'; end if;
  target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  if target is null then
    execute $create$create function private.require_sinjira_admin_aal2()
returns uuid
language plpgsql
stable
security definer
set search_path=pg_catalog,public,auth
as $$
declare
  v_user uuid:=auth.uid();
  v_role text:=coalesce(auth.jwt()->>'role','');
begin
  if v_role='service_role' then return v_user; end if;
  if v_user is null or not public.is_sinjira_admin(v_user) then raise exception 'ADMIN_REQUIRED'; end if;
  if coalesce(auth.jwt()->>'aal','aal1')<>'aal2' then raise exception 'MFA_REQUIRED'; end if;
  return v_user;
end;
$$;$create$;
    revoke all on function private.require_sinjira_admin_aal2() from public,anon,authenticated;
    grant execute on function private.require_sinjira_admin_aal2() to service_role;
    target := pg_catalog.to_regprocedure('private.require_sinjira_admin_aal2()');
  end if;
  select p.prokind='f' and l.lanname='plpgsql'
    and p.prorettype='uuid'::pg_catalog.regtype and not p.proretset
    and p.prosecdef and not p.proisstrict and not p.proleakproof
    and p.provolatile='s' and p.proparallel='u'
    and p.procost=100 and p.prorows=0 and p.prosupport::oid=0
    and pg_catalog.pg_get_userbyid(p.proowner)='postgres'
    and p.proconfig=array['search_path=pg_catalog, public, auth']
    and pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p.prosrc,'UTF8')),'hex')='189ed7ee14389ddeebfa27f528b98871bb9fe4d6a23255640f71adaddc998da0'
    and (select count(*)=2 and bool_and(
      a.grantor=p.proowner and a.grantee in (p.proowner,'service_role'::pg_catalog.regrole::oid)
      and a.privilege_type='EXECUTE' and not a.is_grantable
    ) from pg_catalog.aclexplode(p.proacl) a)
    and not pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE')
    and not pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE')
    and pg_catalog.has_function_privilege('service_role',p.oid,'EXECUTE')
  into compliant
  from pg_catalog.pg_proc p join pg_catalog.pg_language l on l.oid=p.prolang
  where p.oid=target;
  if compliant is distinct from true then raise exception 'CQ_GUARD_DIVERGENT'; end if;
end;
$cq$;
$cq_test$,'CQ conforme après retrait de la perturbation locale');
select is((select acl from cq_before),(select proacl::text from pg_proc where oid=to_regprocedure('private.require_sinjira_admin_aal2()')),'CQ ACL historiques restaurées par le test');
select * from finish();
rollback;
