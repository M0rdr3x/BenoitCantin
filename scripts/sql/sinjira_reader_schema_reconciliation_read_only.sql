-- Read-only catalogue metadata. No reader rows or private note values.
-- The output is evidence for review, NOT authorization to replay migrations.
-- Observed 2026-12-26: the V28 marks objects exist under two remote versions;
-- V32 scroll_ratio and its range constraint are absent.
WITH marks AS (
  SELECT to_regclass('public.sinjira_reader_marks') AS oid
), library AS (
  SELECT to_regclass('public.sinjira_reader_library') AS oid
)
SELECT
  (SELECT relrowsecurity FROM pg_class WHERE oid=marks.oid) AS marks_rls,
  (SELECT count(*) FROM pg_attribute WHERE attrelid=marks.oid
    AND attnum>0 AND NOT attisdropped) AS marks_columns,
  (SELECT count(*) FROM pg_constraint WHERE conrelid=marks.oid) AS marks_constraints,
  (SELECT count(*) FROM pg_constraint WHERE conrelid=marks.oid AND NOT convalidated) AS unvalidated_constraints,
  (SELECT count(*) FROM pg_index WHERE indrelid=marks.oid AND indisvalid) AS valid_marks_indexes,
  (SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename='sinjira_reader_marks') AS marks_policies,
  has_any_column_privilege('anon',marks.oid,'SELECT') AS anon_marks_select,
  has_any_column_privilege('anon',marks.oid,'INSERT') AS anon_marks_insert,
  has_any_column_privilege('anon',marks.oid,'UPDATE') AS anon_marks_update,
  has_table_privilege('anon',marks.oid,'DELETE') AS anon_marks_delete,
  has_table_privilege('authenticated',marks.oid,'SELECT') AND has_table_privilege('authenticated',marks.oid,'INSERT') AND has_table_privilege('authenticated',marks.oid,'UPDATE') AND has_table_privilege('authenticated',marks.oid,'DELETE') AS auth_marks_all_crud,
  EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid=library.oid
    AND attname='scroll_ratio' AND attnum>0 AND NOT attisdropped) AS scroll_ratio_present,
  EXISTS(SELECT 1 FROM pg_constraint WHERE conrelid=library.oid
    AND conname='sinjira_reader_library_scroll_ratio_range' AND convalidated) AS scroll_range_present
FROM marks CROSS JOIN library;
-- Inspect definitions separately before deciding equivalence; counts alone are not sufficient.
SELECT policyname,roles,cmd,qual,with_check FROM pg_policies
WHERE schemaname='public' AND tablename='sinjira_reader_marks' ORDER BY policyname;
SELECT conname,pg_get_constraintdef(oid) AS definition FROM pg_constraint
WHERE conrelid=to_regclass('public.sinjira_reader_marks') ORDER BY conname;
SELECT indexname,indexdef FROM pg_indexes
WHERE schemaname='public' AND tablename='sinjira_reader_marks' ORDER BY indexname;
