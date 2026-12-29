-- Read-only vault session-binding rollout evidence. No user rows or content.
WITH expected(name) AS (
 VALUES ('open_session'),('list_entries'),('create_entry'),('update_entry'),('delete_entry'),('revoke_session')
), functions AS (
 SELECT p.oid,p.proname,p.prosecdef,p.proconfig
 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='public' AND EXISTS (
 SELECT 1 FROM expected e WHERE p.proname IN ('service_conscience_'||e.name,'service_conscience_'||e.name||'_bound'))
), vault_tables AS (
 SELECT c.oid,c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='private' AND c.relkind IN ('r','p') AND c.relname IN ('conscience_entries','conscience_vault_sessions','conscience_vault_audit')
), counts AS (
 SELECT
 (SELECT count(*) FROM functions WHERE right(proname,6) <> '_bound') AS legacy_rpc_count,
 (SELECT count(*) FROM functions WHERE right(proname,6) <> '_bound' AND has_function_privilege('service_role',oid,'EXECUTE')) AS legacy_service_execute,
 (SELECT count(*) FROM functions WHERE right(proname,6) = '_bound') AS bound_rpc_count,
 (SELECT count(*) FROM functions WHERE right(proname,6) = '_bound' AND has_function_privilege('service_role',oid,'EXECUTE')) AS bound_service_execute,
 (SELECT count(*) FROM functions WHERE has_function_privilege('anon',oid,'EXECUTE') OR has_function_privilege('authenticated',oid,'EXECUTE')) AS client_execute_count,
 (SELECT count(*) FROM information_schema.columns WHERE table_schema='private' AND table_name='conscience_vault_sessions' AND column_name='auth_session_id' AND data_type='uuid') AS binding_column_count,
 (SELECT count(*) FROM vault_tables) AS vault_tables,
 (SELECT count(*) FROM vault_tables WHERE relrowsecurity) AS vault_rls_tables,
 (SELECT count(*) FROM vault_tables WHERE has_any_column_privilege('anon',oid,'SELECT') OR has_any_column_privilege('authenticated',oid,'SELECT')) AS client_select_tables,
 (SELECT count(*) FROM vault_tables WHERE has_any_column_privilege('anon',oid,'INSERT') OR has_any_column_privilege('authenticated',oid,'INSERT') OR has_any_column_privilege('anon',oid,'UPDATE') OR has_any_column_privilege('authenticated',oid,'UPDATE') OR has_table_privilege('anon',oid,'DELETE') OR has_table_privilege('authenticated',oid,'DELETE') OR has_table_privilege('anon',oid,'TRUNCATE') OR has_table_privilege('authenticated',oid,'TRUNCATE')) AS client_write_tables,
 (SELECT count(DISTINCT proname) FROM functions WHERE right(proname,6) <> '_bound') AS distinct_legacy,
 (SELECT count(DISTINCT proname) FROM functions WHERE right(proname,6) = '_bound') AS distinct_bound
)
SELECT *, CASE
 WHEN vault_tables<>3 OR vault_rls_tables<>3 OR client_select_tables<>0 OR client_write_tables<>0 OR client_execute_count<>0 OR legacy_rpc_count<>6 OR distinct_legacy<>6 THEN 'BLOCKED'
 WHEN legacy_service_execute=6 AND bound_rpc_count=0 AND bound_service_execute=0 AND binding_column_count=0 THEN 'LEGACY_STATE_REQUIRES_COORDINATED_ROLLOUT'
 WHEN legacy_service_execute=0 AND bound_rpc_count=6 AND distinct_bound=6 AND bound_service_execute=6 AND binding_column_count=1 THEN 'BOUND_METADATA_READY_FOR_REVIEW'
 ELSE 'BLOCKED' END AS verdict
FROM counts;
