-- Read-only catalog audit. No application rows, secrets or function bodies returned.
with rpc_specs(legacy_sig,bound_sig) as (values
 ('public.service_conscience_open_session(uuid,text,integer,text,text,text,integer)','public.service_conscience_open_session_bound(uuid,uuid,text,integer,text,text,text,integer)'),
 ('public.service_conscience_list_entries(uuid,uuid)','public.service_conscience_list_entries_bound(uuid,uuid,uuid)'),
 ('public.service_conscience_create_entry(uuid,uuid,text,text)','public.service_conscience_create_entry_bound(uuid,uuid,uuid,text,text)'),
 ('public.service_conscience_update_entry(uuid,uuid,uuid,text,text)','public.service_conscience_update_entry_bound(uuid,uuid,uuid,uuid,text,text)'),
 ('public.service_conscience_delete_entry(uuid,uuid,uuid)','public.service_conscience_delete_entry_bound(uuid,uuid,uuid,uuid)'),
 ('public.service_conscience_revoke_session(uuid,uuid)','public.service_conscience_revoke_session_bound(uuid,uuid,uuid)')
), rpc as (
 select pg_catalog.to_regprocedure(legacy_sig) as legacy_oid,pg_catalog.to_regprocedure(bound_sig) as bound_oid from rpc_specs
), helpers as (
 select pg_catalog.to_regprocedure(sig) as oid from (values
 ('private.conscience_vault_require_live_auth(uuid,uuid)'),
 ('private.conscience_vault_assert_bound(uuid,uuid,uuid)')) as v(sig)
), browser_set_roles as (
 -- Include the original role and every role reachable by SET ROLE.
 select b.rolname as browser,r.oid as role_oid
 from pg_catalog.pg_roles b cross join pg_catalog.pg_roles r
 where b.rolname in ('anon','authenticated')
   and (b.oid=r.oid or pg_catalog.pg_has_role(b.oid,r.oid,'SET'))
), app_tables as (
 select c.oid,c.relrowsecurity,n.nspname from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid=c.relnamespace
 where n.nspname in ('public','private') and c.relkind in ('r','p')
)
select pg_catalog.jsonb_build_object(
 'public_tables',(select count(*) from app_tables where nspname='public'),
 'private_tables',(select count(*) from app_tables where nspname='private'),
 'rls_disabled',(select count(*) from app_tables where not relrowsecurity),
 'anon_maintain',(select count(*) from app_tables t where exists (
   select 1 from browser_set_roles r where r.browser='anon'
     and pg_catalog.has_table_privilege(r.role_oid,t.oid,'MAINTAIN'))),
 'auth_maintain',(select count(*) from app_tables t where exists (
   select 1 from browser_set_roles r where r.browser='authenticated'
     and pg_catalog.has_table_privilege(r.role_oid,t.oid,'MAINTAIN'))),
 'browser_default_maintain',(select count(*) from pg_catalog.pg_default_acl d
   left join pg_catalog.pg_namespace n on n.oid=d.defaclnamespace
   cross join lateral pg_catalog.aclexplode(d.defaclacl) a
   where d.defaclrole='postgres'::regrole and (d.defaclnamespace=0 or n.nspname in ('public','private'))
     and d.defaclobjtype='r' and a.privilege_type='MAINTAIN'
     and case when a.grantee=0 then true
       else pg_catalog.pg_has_role('anon',a.grantee,'USAGE')
         or pg_catalog.pg_has_role('authenticated',a.grantee,'USAGE')
         or pg_catalog.pg_has_role('anon',a.grantee,'SET')
         or pg_catalog.pg_has_role('authenticated',a.grantee,'SET') end),
 'vault_binding_column',(select count(*) from pg_catalog.pg_attribute a
   where a.attrelid=pg_catalog.to_regclass('private.conscience_vault_sessions') and a.attname='auth_session_id'
     and not a.attisdropped and a.atttypid='uuid'::regtype),
 'bound_rpc_count',(select count(bound_oid) from rpc),
 'bound_rpc_invalid',(select count(*) from rpc r left join pg_catalog.pg_proc p on p.oid=r.bound_oid
   where r.bound_oid is null or not coalesce(p.prosecdef and p.proconfig @> array['search_path=pg_catalog'],false)
     or not coalesce(pg_catalog.has_function_privilege('service_role',r.bound_oid,'EXECUTE'),false)
     or coalesce(pg_catalog.has_function_privilege('anon',r.bound_oid,'EXECUTE'),true)
     or coalesce(pg_catalog.has_function_privilege('authenticated',r.bound_oid,'EXECUTE'),true)),
 'legacy_rpc_invalid',(select count(*) from rpc
   where legacy_oid is null or pg_catalog.has_function_privilege('anon',legacy_oid,'EXECUTE')
     or pg_catalog.has_function_privilege('authenticated',legacy_oid,'EXECUTE')
     or pg_catalog.has_function_privilege('service_role',legacy_oid,'EXECUTE')),
 'private_helper_invalid',(select count(*) from helpers h left join pg_catalog.pg_proc p on p.oid=h.oid
   where h.oid is null or not coalesce(p.prosecdef and p.proconfig @> array['search_path=pg_catalog'],false)
     or coalesce(pg_catalog.has_function_privilege('anon',h.oid,'EXECUTE'),true)
     or coalesce(pg_catalog.has_function_privilege('authenticated',h.oid,'EXECUTE'),true)
     or coalesce(pg_catalog.has_function_privilege('service_role',h.oid,'EXECUTE'),true)),
 'security_migration_count',(select count(*) from supabase_migrations.schema_migrations
   where (version,name) in (('20261127230813','sinjira_pg17_maintain_least_privilege'),
                           ('20261128082928','sinjira_vault_auth_session_binding')))
) as security_postconditions;
