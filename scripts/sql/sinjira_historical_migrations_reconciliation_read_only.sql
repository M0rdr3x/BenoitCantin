-- Read-only historical migration evidence; never return SQL bodies or data rows.
SELECT version,name,cardinality(statements) AS statement_count,
  encode(sha256(convert_to(array_to_string(statements,E'\n'),'UTF8')),'hex') AS recorded_sha256
FROM supabase_migrations.schema_migrations
WHERE version IN ('20261005150917','20261007224917','20261007225257',
                  '20261103231235','20261107174807','20261107175617')
ORDER BY version;

SELECT
  (SELECT count(*) FROM pg_policies WHERE schemaname='storage' AND tablename='objects'
    AND policyname='temp_sinjira_livre_i_upload_20261007') AS old_upload_policy_count,
  (SELECT count(*) FROM pg_policies WHERE schemaname='storage' AND tablename='objects'
    AND cmd IN ('INSERT','ALL') AND ('anon'=ANY(roles) OR 'public'=ANY(roles))) AS anonymous_insert_policy_count,
  (SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND tablename='sinjira_reader_marks'
    AND indexname IN ('sinjira_reader_marks_user_novel_page_idx','sinjira_reader_marks_novel_fk_idx')) AS reader_indexes_present,
  (SELECT count(*) FROM public.sinjira_novels n JOIN storage.buckets b ON b.id=n.private_storage_bucket
    WHERE n.file_ready AND NOT b.public) AS ready_private_novels,
  (SELECT count(*) FROM public.sinjira_novels n JOIN storage.buckets b ON b.id=n.private_storage_bucket
    WHERE b.public) AS novels_in_public_buckets;

WITH nova_tables AS (
  SELECT c.oid,c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='public' AND c.relkind IN ('r','p') AND c.relname IN
    ('nova_poll_counts','nova_poll_public_counts','nova_poll_publication_state','nova_poll_questions','nova_poll_receipts')
)
SELECT count(*) AS nova_tables_present,
  count(*) FILTER(WHERE relrowsecurity) AS nova_tables_with_rls,
  count(*) FILTER(WHERE has_any_column_privilege('anon',oid,'SELECT')
    OR has_any_column_privilege('authenticated',oid,'SELECT')) AS nova_client_read_tables,
  (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public' AND p.proname='nova_poll_submit') AS nova_submit_functions,
  (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public' AND p.proname='nova_poll_submit'
      AND (has_function_privilege('anon',p.oid,'EXECUTE') OR has_function_privilege('authenticated',p.oid,'EXECUTE'))) AS nova_client_submit_functions
FROM nova_tables;
