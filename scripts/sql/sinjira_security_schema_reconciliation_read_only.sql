-- Read-only schema reconciliation: no application rows or session identifiers.
-- PostgreSQL 17+ required for the MAINTAIN privilege checks below.
SELECT current_setting('server_version_num')::int AS version_num,
  to_regprocedure('private.security_is_iso_country_code_v25(text)') IS NOT NULL AS travel_iso_helper_present,
  EXISTS(SELECT 1 FROM pg_attribute
    WHERE attrelid=to_regclass('private.conscience_vault_sessions')
      AND attname='auth_session_id' AND attnum>0 AND NOT attisdropped) AS vault_binding_column_present,
  (SELECT count(*) FROM pg_proc f JOIN pg_namespace n ON n.oid=f.pronamespace
    WHERE n.nspname='public' AND f.proname IN (
      'service_conscience_open_session_bound','service_conscience_list_entries_bound',
      'service_conscience_create_entry_bound','service_conscience_update_entry_bound',
      'service_conscience_delete_entry_bound','service_conscience_revoke_session_bound')) AS bound_rpc_count;

SELECT count(*) AS app_tables,
  count(*) FILTER(WHERE has_table_privilege('anon',c.oid,'MAINTAIN')) AS anon_maintain,
  count(*) FILTER(WHERE has_table_privilege('authenticated',c.oid,'MAINTAIN')) AS authenticated_maintain,
  count(*) FILTER(WHERE c.relowner<>'postgres'::regrole AND
    (has_table_privilege('anon',c.oid,'MAINTAIN') OR
     has_table_privilege('authenticated',c.oid,'MAINTAIN'))) AS unexpected_owner_with_maintain
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname IN ('public','private') AND c.relkind IN ('r','p');

SELECT count(*) FILTER(WHERE d.defaclnamespace=0) AS global_maintain_grants,
  count(*) FILTER(WHERE n.nspname IN ('public','private')) AS schema_maintain_grants
FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace
CROSS JOIN LATERAL aclexplode(d.defaclacl) a
WHERE d.defaclrole='postgres'::regrole AND d.defaclobjtype='r'
  AND a.privilege_type='MAINTAIN'
  AND a.grantee IN (0,'anon'::regrole::oid,'authenticated'::regrole::oid);
