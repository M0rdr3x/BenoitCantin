-- Lecture seule, catalogue uniquement. Exécuter sur une préproduction autorisée.
-- Garder les résultats privés. Exporter la valeur JSON de la colonne capture.
WITH rels AS (
  SELECT c.oid,c.relname,c.relowner,c.relkind,c.relrowsecurity,c.relforcerowsecurity,c.relacl,n.nspname
  FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname IN ('public','private') AND c.relkind IN ('r','p')
), tbl AS (
  SELECT jsonb_build_object('schema',r.nspname,'name',r.relname,'owner',pg_get_userbyid(r.relowner),'kind',r.relkind::text,
    'rls',r.relrowsecurity,'force_rls',r.relforcerowsecurity,
    'acl',coalesce((SELECT jsonb_agg(jsonb_build_object('grantor',pg_get_userbyid(x.grantor),'grantee',CASE WHEN x.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,'privilege',x.privilege_type,'grantable',x.is_grantable)) FROM pg_catalog.aclexplode(coalesce(r.relacl,pg_catalog.acldefault('r',r.relowner))) x),'[]'::jsonb),
    'columns',coalesce((SELECT jsonb_agg(jsonb_build_object('name',a.attname,'num',a.attnum,'acl',coalesce((SELECT jsonb_agg(jsonb_build_object('grantor',pg_get_userbyid(x.grantor),'grantee',CASE WHEN x.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,'privilege',x.privilege_type,'grantable',x.is_grantable)) FROM pg_catalog.aclexplode(a.attacl) x),'[]'::jsonb))) FROM pg_catalog.pg_attribute a WHERE a.attrelid=r.oid AND a.attnum>0 AND NOT a.attisdropped),'[]'::jsonb),
    'effective_maintain',jsonb_build_object('anon',has_table_privilege('anon',r.oid,'MAINTAIN'),'authenticated',has_table_privilege('authenticated',r.oid,'MAINTAIN'),'service_role',has_table_privilege('service_role',r.oid,'MAINTAIN'))) AS obj
  FROM rels r
), defs AS (
  SELECT jsonb_build_object('schema',coalesce(n.nspname,''),'owner',pg_get_userbyid(d.defaclrole),
    'acl',coalesce((SELECT jsonb_agg(jsonb_build_object('grantor',pg_get_userbyid(x.grantor),'grantee',CASE WHEN x.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,'privilege',x.privilege_type,'grantable',x.is_grantable)) FROM pg_catalog.aclexplode(d.defaclacl) x),'[]'::jsonb)) AS obj
  FROM pg_catalog.pg_default_acl d LEFT JOIN pg_catalog.pg_namespace n ON n.oid=d.defaclnamespace
  WHERE d.defaclobjtype='r' AND (d.defaclnamespace=0 OR n.nspname IN ('public','private'))
)
SELECT jsonb_build_object('server_version_num',current_setting('server_version_num')::int,
 'tables',coalesce((SELECT jsonb_agg(obj) FROM tbl),'[]'::jsonb),
 'defaults',coalesce((SELECT jsonb_agg(obj) FROM defs),'[]'::jsonb)) AS capture;
