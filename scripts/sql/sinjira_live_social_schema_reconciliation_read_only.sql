-- Read-only reconciliation of the eight reviewed V25 En direct migrations.
-- No application rows or user data. Presence is not proof of source equivalence.
WITH expected_tables(schema_name,relation_name) AS (
  VALUES ('public','social_live_rooms'),('public','social_live_room_members'),
    ('public','social_live_messages'),('private','social_live_room_invites'),
    ('private','social_live_room_share_codes')
), expected_policies(policyname) AS (
  VALUES ('sinjira_live_realtime_read'),('sinjira_live_realtime_read_guard'),
    ('sinjira_live_realtime_presence_write'),('sinjira_live_realtime_write_guard')
)
SELECT
  (SELECT count(*) FROM expected_tables) AS expected_tables,
  (SELECT count(*) FROM expected_tables e JOIN pg_namespace n ON n.nspname=e.schema_name
    JOIN pg_class c ON c.relnamespace=n.oid AND c.relname=e.relation_name
    WHERE c.relkind IN ('r','p')) AS observed_tables,
  (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname IN ('public','private','sinjira_social_user_internal')
      AND (p.proname LIKE 'social_live_%' OR p.proname='sinjira_live_message_content_policy_guard')) AS observed_live_functions,
  (SELECT count(*) FROM expected_policies e JOIN pg_policies p USING(policyname)
    WHERE p.schemaname='realtime' AND p.tablename='messages') AS observed_realtime_policies,
  (SELECT count(*) FROM pg_constraint
    WHERE ((conrelid=to_regclass('public.social_reports') AND conname='social_reports_network_check')
      OR (conrelid=to_regclass('private.moderation_decisions') AND conname='moderation_decisions_network_check'))
      AND pg_get_constraintdef(oid) LIKE '%''live''%') AS observed_live_network_constraints;
