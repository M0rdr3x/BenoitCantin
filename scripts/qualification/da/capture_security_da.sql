-- DA : lecture seule du catalogue, sans données applicatives ni secrets.
-- Exécuter avec search_path stable; conserver les captures en privé.
WITH policies AS (
  SELECT jsonb_build_object(
    'schema',n.nspname,'table',c.relname,'name',p.polname,
    'command',p.polcmd::text,'permissive',p.polpermissive,
    'roles',(SELECT jsonb_agg(CASE WHEN x=0 THEN 'PUBLIC' ELSE pg_catalog.pg_get_userbyid(x) END ORDER BY x) FROM unnest(p.polroles) x),
    'using',pg_catalog.pg_get_expr(p.polqual,p.polrelid),
    'with_check',pg_catalog.pg_get_expr(p.polwithcheck,p.polrelid)) AS obj,
    n.nspname,c.relname,p.polname
  FROM pg_catalog.pg_policy p JOIN pg_catalog.pg_class c ON c.oid=p.polrelid
  JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname IN ('public','private')
), roles AS (
  SELECT jsonb_build_object('name',rolname,'superuser',rolsuper,'inherit',rolinherit,
    'create_role',rolcreaterole,'create_db',rolcreatedb,'login',rolcanlogin,
    'replication',rolreplication,'bypass_rls',rolbypassrls,'connection_limit',rolconnlimit) AS obj,rolname
  FROM pg_catalog.pg_roles
), memberships AS (
  SELECT jsonb_build_object('role',pg_catalog.pg_get_userbyid(roleid),
    'member',pg_catalog.pg_get_userbyid(member),'grantor',pg_catalog.pg_get_userbyid(grantor),
    'admin',admin_option,'inherit',inherit_option,'set',set_option) AS obj,roleid,member,grantor
  FROM pg_catalog.pg_auth_members
)
SELECT jsonb_build_object(
  'policies',coalesce((SELECT jsonb_agg(obj ORDER BY nspname,relname,polname) FROM policies),'[]'::jsonb),
  'roles',coalesce((SELECT jsonb_agg(obj ORDER BY rolname) FROM roles),'[]'::jsonb),
  'memberships',coalesce((SELECT jsonb_agg(obj ORDER BY roleid,member,grantor) FROM memberships),'[]'::jsonb)) AS capture;
