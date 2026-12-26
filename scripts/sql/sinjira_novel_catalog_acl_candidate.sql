-- CANDIDAT UNIQUEMENT : hors supabase/migrations, aucune application automatique.
-- Une seule instruction atomique : toute postcondition non satisfaite annule les GRANT/REVOKE.
DO $catalog_acl$
DECLARE
  catalogue constant text[] := ARRAY[
    'id','slug','title','subtitle','description','status','cover_url',
    'public_path','demo_path','comments_enabled','sort_order','created_at',
    'updated_at','product_id','page_count','file_version','file_size_bytes','file_ready'];
  confidential constant text[] := ARRAY['private_storage_bucket','private_storage_path','file_sha256'];
  actual_columns text[];
  role_name text;
  col text;
BEGIN
  LOCK TABLE public.sinjira_novels IN ACCESS EXCLUSIVE MODE;
  SELECT array_agg(attname::text ORDER BY attname::text) INTO actual_columns
  FROM pg_attribute WHERE attrelid='public.sinjira_novels'::regclass
    AND attnum>0 AND NOT attisdropped;
  IF actual_columns IS DISTINCT FROM
    (SELECT array_agg(c ORDER BY c) FROM unnest(catalogue || confidential) AS cols(c))
    OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='public.sinjira_novels'::regclass AND relrowsecurity)
  THEN RAISE EXCEPTION 'Unexpected catalog schema or RLS state'; END IF;

  FOREACH role_name IN ARRAY ARRAY['anon','authenticated'] LOOP
    FOREACH col IN ARRAY catalogue LOOP
      IF NOT has_column_privilege(role_name,'public.sinjira_novels',col,'SELECT')
      THEN RAISE EXCEPTION 'Unexpected missing catalogue privilege'; END IF;
    END LOOP;
    IF has_any_column_privilege(role_name,'public.sinjira_novels','INSERT')
       OR has_any_column_privilege(role_name,'public.sinjira_novels','UPDATE')
       OR has_table_privilege(role_name,'public.sinjira_novels','DELETE')
       OR has_table_privilege(role_name,'public.sinjira_novels','TRUNCATE')
    THEN RAISE EXCEPTION 'Unexpected client write privilege'; END IF;
  END LOOP;
  FOREACH col IN ARRAY catalogue || confidential LOOP
    IF NOT has_column_privilege('service_role','public.sinjira_novels',col,'SELECT')
    THEN RAISE EXCEPTION 'Unexpected server privilege'; END IF;
  END LOOP;

  REVOKE SELECT ON TABLE public.sinjira_novels FROM anon, authenticated;
  REVOKE SELECT (private_storage_bucket,private_storage_path,file_sha256)
    ON TABLE public.sinjira_novels FROM anon, authenticated;
  GRANT SELECT (id,slug,title,subtitle,description,status,cover_url,public_path,
    demo_path,comments_enabled,sort_order,created_at,updated_at,product_id,
    page_count,file_version,file_size_bytes,file_ready)
    ON TABLE public.sinjira_novels TO anon, authenticated;

  FOREACH role_name IN ARRAY ARRAY['anon','authenticated'] LOOP
    IF has_table_privilege(role_name,'public.sinjira_novels','SELECT')
    THEN RAISE EXCEPTION 'Residual table-level SELECT; investigate inherited grants'; END IF;
    FOREACH col IN ARRAY confidential LOOP
      IF has_column_privilege(role_name,'public.sinjira_novels',col,'SELECT')
      THEN RAISE EXCEPTION 'Residual private SELECT; investigate inherited grants'; END IF;
    END LOOP;
    FOREACH col IN ARRAY catalogue LOOP
      IF NOT has_column_privilege(role_name,'public.sinjira_novels',col,'SELECT')
      THEN RAISE EXCEPTION 'Catalogue privilege lost'; END IF;
    END LOOP;
  END LOOP;
  FOREACH col IN ARRAY catalogue || confidential LOOP
    IF NOT has_column_privilege('service_role','public.sinjira_novels',col,'SELECT')
    THEN RAISE EXCEPTION 'Server privilege lost'; END IF;
  END LOOP;
END
$catalog_acl$;
