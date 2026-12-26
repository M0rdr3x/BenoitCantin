-- Read-only PG17 pre/postflight for the separately approved MAINTAIN candidate.
-- No application rows, names of tables or individual ACL values are returned.
-- Compare fingerprints before/after in the same controlled maintenance window.
WITH tables AS (
  SELECT c.oid,c.relowner,c.relacl,c.relrowsecurity,c.relforcerowsecurity,n.nspname,c.relname
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname IN ('public','private') AND c.relkind IN ('r','p')
), target_roles AS (
  SELECT oid FROM pg_roles WHERE rolname IN ('anon','authenticated')
  UNION ALL SELECT 0::oid
), table_grants AS (
  SELECT t.oid,t.relowner,a.grantor,a.grantee,a.privilege_type,a.is_grantable
  FROM tables t CROSS JOIN LATERAL aclexplode(coalesce(t.relacl,acldefault('r',t.relowner))) a
), default_grants AS (
  SELECT d.defaclrole,d.defaclnamespace,a.grantor,a.grantee,a.privilege_type,a.is_grantable
  FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace
  CROSS JOIN LATERAL aclexplode(d.defaclacl) a
  WHERE d.defaclobjtype='r' AND (d.defaclnamespace=0 OR n.nspname IN ('public','private'))
), column_grants AS (
  SELECT t.oid,p.attnum,a.grantor,a.grantee,a.privilege_type,a.is_grantable
  FROM tables t JOIN pg_attribute p ON p.attrelid=t.oid
  CROSS JOIN LATERAL aclexplode(p.attacl) a
  WHERE p.attnum>0 AND NOT p.attisdropped
), protected_rows AS (
  SELECT 'scope' AS kind,to_jsonb(t)-'relacl' AS entry FROM tables t
  UNION ALL
  SELECT 'table_acl',to_jsonb(g) FROM table_grants g
  WHERE NOT (g.relowner='postgres'::regrole AND g.privilege_type='MAINTAIN'
    AND g.grantee IN (SELECT oid FROM target_roles))
  UNION ALL
  SELECT 'default_acl',to_jsonb(g) FROM default_grants g
  WHERE NOT (g.defaclrole='postgres'::regrole AND g.defaclnamespace<>0
    AND g.privilege_type='MAINTAIN' AND g.grantee IN (SELECT oid FROM target_roles))
  UNION ALL
  SELECT 'column_acl',to_jsonb(g) FROM column_grants g
  UNION ALL
  SELECT 'rls_policy',to_jsonb(p) FROM pg_policies p JOIN tables t
    ON t.nspname=p.schemaname AND t.relname=p.tablename
  UNION ALL
  SELECT 'effective_nonmaintain',jsonb_build_array(t.oid,r.role_name,v.priv,
    has_table_privilege(r.role_name,t.oid,v.priv))
  FROM tables t CROSS JOIN (VALUES ('anon'),('authenticated'),('service_role')) r(role_name)
  CROSS JOIN (VALUES ('SELECT'),('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE'),('REFERENCES'),('TRIGGER')) v(priv)
  UNION ALL
  SELECT 'server_maintain',jsonb_build_array(t.oid,has_table_privilege('service_role',t.oid,'MAINTAIN'))
  FROM tables t
), fingerprints AS (
  SELECT kind,count(*) AS row_count,
    encode(sha256(convert_to(jsonb_agg(entry ORDER BY entry::text)::text,'UTF8')),'hex') AS sha256
  FROM protected_rows GROUP BY kind
)
SELECT current_setting('server_version_num')::int AS server_version_num,
  (SELECT count(*) FROM tables) AS app_tables,
  (SELECT count(*) FROM tables WHERE has_table_privilege('anon',oid,'MAINTAIN')) AS anon_maintain,
  (SELECT count(*) FROM tables WHERE has_table_privilege('authenticated',oid,'MAINTAIN')) AS authenticated_maintain,
  (SELECT count(*) FROM tables WHERE has_table_privilege('anon',oid,'MAINTAIN')
     OR has_table_privilege('authenticated',oid,'MAINTAIN')) AS affected_tables,
  (SELECT count(*) FROM tables WHERE NOT relrowsecurity) AS rls_disabled_tables,
  (SELECT count(*) FROM tables WHERE relowner<>'postgres'::regrole
     AND (has_table_privilege('anon',oid,'MAINTAIN') OR has_table_privilege('authenticated',oid,'MAINTAIN'))) AS unexpected_owners,
  (SELECT count(*) FROM default_grants WHERE defaclrole='postgres'::regrole
     AND defaclnamespace=0 AND privilege_type='MAINTAIN'
     AND grantee IN (SELECT oid FROM target_roles)) AS global_target_defaults,
  (SELECT count(*) FROM default_grants WHERE defaclrole='postgres'::regrole
     AND defaclnamespace<>0 AND privilege_type='MAINTAIN'
     AND grantee IN (SELECT oid FROM target_roles)) AS schema_target_defaults,
  (SELECT jsonb_object_agg(kind,jsonb_build_object('count',row_count,'sha256',sha256))
     FROM fingerprints) AS protected_fingerprints;
