-- Production verification, read only: no private column values returned,
-- no persistent role change, no file access or signed URL.
DO $verify_catalog_acl$
DECLARE
  role_name text;
  col text;
  visible_count bigint;
BEGIN
  FOREACH role_name IN ARRAY ARRAY['anon','authenticated'] LOOP
    EXECUTE format('SET LOCAL ROLE %I',role_name);
    IF current_user <> role_name THEN RAISE EXCEPTION 'Role switch failed'; END IF;
    EXECUTE 'SELECT id,slug,title,subtitle,description,status,cover_url,public_path,demo_path,comments_enabled,sort_order,created_at,updated_at,product_id,page_count,file_version,file_size_bytes,file_ready FROM public.sinjira_novels LIMIT 0';
    SELECT count(slug) INTO visible_count FROM public.sinjira_novels WHERE slug='la-cendre-du-jugement';
    IF visible_count<>1 THEN RAISE EXCEPTION 'Catalogue visibility regression'; END IF;
    FOREACH col IN ARRAY ARRAY['private_storage_bucket','private_storage_path','file_sha256','*'] LOOP
      BEGIN
        EXECUTE 'SELECT '||col||' FROM public.sinjira_novels LIMIT 0';
        RAISE EXCEPTION 'Private projection unexpectedly allowed';
      EXCEPTION WHEN insufficient_privilege THEN NULL;
      END;
    END LOOP;
    EXECUTE 'RESET ROLE';
  END LOOP;
  EXECUTE 'SET LOCAL ROLE service_role';
  IF current_user <> 'service_role' THEN RAISE EXCEPTION 'Server role switch failed'; END IF;
  EXECUTE 'SELECT private_storage_bucket,private_storage_path,file_sha256 FROM public.sinjira_novels LIMIT 0';
  EXECUTE 'RESET ROLE';
END
$verify_catalog_acl$;
