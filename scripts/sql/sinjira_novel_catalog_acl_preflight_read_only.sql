-- Prévol ACL du catalogue des romans : lecture seule, aucun chemin ni hash retourné.
-- READY signifie seulement que les privilèges directs de cette table respectent
-- le contrat. Les vues/RPC, la Data API et les droits de lecture restent à tester.
WITH
roles(role_name) AS (VALUES ('anon'), ('authenticated')),
private_columns(column_name) AS (
  VALUES ('private_storage_bucket'), ('private_storage_path'), ('file_sha256')
),
public_columns(column_name) AS (
  VALUES ('id'), ('slug'), ('title'), ('subtitle'), ('description'), ('status'),
         ('cover_url'), ('public_path'), ('demo_path'), ('comments_enabled'),
         ('sort_order'), ('created_at'), ('updated_at'), ('product_id'),
         ('page_count'), ('file_version'), ('file_size_bytes'), ('file_ready')
),
checks AS (
  SELECT
    (SELECT count(*) FROM roles CROSS JOIN private_columns
      WHERE has_column_privilege(role_name, 'public.sinjira_novels',
                                 column_name, 'SELECT')) AS private_select_grants,
    (SELECT count(*) FROM roles CROSS JOIN public_columns
      WHERE has_column_privilege(role_name, 'public.sinjira_novels',
                                 column_name, 'SELECT')) AS public_select_grants,
    (SELECT count(*) FROM roles
      WHERE has_table_privilege(role_name, 'public.sinjira_novels', 'SELECT'))
      AS table_select_grants,
    (SELECT count(*) FROM roles
      WHERE has_table_privilege(role_name, 'public.sinjira_novels', 'INSERT')
         OR has_table_privilege(role_name, 'public.sinjira_novels', 'UPDATE')
         OR has_table_privilege(role_name, 'public.sinjira_novels', 'DELETE')
         OR has_any_column_privilege(role_name, 'public.sinjira_novels', 'INSERT')
         OR has_any_column_privilege(role_name, 'public.sinjira_novels', 'UPDATE'))
      AS client_write_roles,
    (SELECT count(*) FROM private_columns
      WHERE has_column_privilege('service_role', 'public.sinjira_novels',
                                 column_name, 'SELECT')) AS server_private_select_grants,
    (SELECT count(*) FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = 'sinjira_novels') AS total_columns,
    COALESCE((SELECT c.relrowsecurity FROM pg_class c
      JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relname='sinjira_novels'), false) AS rls_enabled
)
SELECT *, CASE WHEN private_select_grants=0 AND public_select_grants=36
  AND table_select_grants=0 AND client_write_roles=0
  AND server_private_select_grants=3 AND total_columns=21 AND rls_enabled
  THEN 'READY_FOR_REVIEW' ELSE 'BLOCKED' END AS verdict
FROM checks;
