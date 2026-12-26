-- Synthetic fixture only; run in a fresh local PostgreSQL database.
\set ON_ERROR_STOP on
BEGIN;
DO $$ BEGIN
  IF current_database() <> 'sinjira_catalog_acl_test' OR EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
  ) THEN RAISE EXCEPTION 'Fresh isolated test database required'; END IF;
END $$;
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE TABLE public.sinjira_novels (
  id uuid, slug text, title text, subtitle text, description text, status text,
  cover_url text, public_path text, demo_path text, comments_enabled boolean,
  sort_order integer, created_at timestamptz, updated_at timestamptz,
  product_id uuid, page_count integer, file_version text, file_size_bytes bigint,
  file_ready boolean, private_storage_bucket text, private_storage_path text, file_sha256 text
);
ALTER TABLE public.sinjira_novels ENABLE ROW LEVEL SECURITY;
CREATE POLICY catalogue_read ON public.sinjira_novels FOR SELECT TO anon, authenticated
  USING (status IN ('announced','published'));
GRANT SELECT ON public.sinjira_novels TO anon, authenticated, service_role;
GRANT SELECT (private_storage_path) ON public.sinjira_novels TO anon;
INSERT INTO public.sinjira_novels (slug,status,title,private_storage_path) VALUES
  ('fixture-public','published','Synthetic public title','synthetic-only'),
  ('fixture-draft','draft','Synthetic draft','synthetic-only');
\i scripts/sql/sinjira_novel_catalog_acl_candidate.sql
\i scripts/sql/sinjira_novel_catalog_acl_candidate.sql
\i scripts/sql/sinjira_novel_catalog_acl_preflight_read_only.sql
DO $$ BEGIN
  IF has_table_privilege('anon','public.sinjira_novels','SELECT')
     OR has_column_privilege('anon','public.sinjira_novels','private_storage_path','SELECT')
  THEN RAISE EXCEPTION 'Direct column grant or table grant survived'; END IF;
END $$;
SET LOCAL ROLE anon;
DO $$
DECLARE c text;
BEGIN
  IF (SELECT count(slug) FROM public.sinjira_novels) <> 1
  THEN RAISE EXCEPTION 'RLS or catalogue regression'; END IF;
  FOREACH c IN ARRAY ARRAY['private_storage_bucket','private_storage_path','file_sha256','*'] LOOP
    BEGIN
      EXECUTE 'SELECT ' || c || ' FROM public.sinjira_novels';
      RAISE EXCEPTION 'Unauthorized projection succeeded';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
  END LOOP;
END $$;
RESET ROLE;
SET LOCAL ROLE authenticated;
DO $$
DECLARE c text;
BEGIN
  IF (SELECT count(slug) FROM public.sinjira_novels) <> 1
  THEN RAISE EXCEPTION 'RLS or catalogue regression'; END IF;
  FOREACH c IN ARRAY ARRAY['private_storage_bucket','private_storage_path','file_sha256','*'] LOOP
    BEGIN
      EXECUTE 'SELECT ' || c || ' FROM public.sinjira_novels';
      RAISE EXCEPTION 'Unauthorized projection succeeded';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
  END LOOP;
END $$;
RESET ROLE;
SET LOCAL ROLE service_role;
DO $$ BEGIN
  IF (SELECT count(private_storage_path) FROM public.sinjira_novels) <> 2
  THEN RAISE EXCEPTION 'Server access regression'; END IF;
END $$;
RESET ROLE;
ROLLBACK;
\echo OK: synthetic catalogue permissions, RLS and private projections
