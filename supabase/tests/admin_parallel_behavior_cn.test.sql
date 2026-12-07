-- CN: test de comportement SQL en transaction, claims synthetiques uniquement.
-- Ne teste pas la signature JWT ni un parcours MFA reel.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(67);

select ok(to_regprocedure('private.require_sinjira_admin_aal2()') is not null,
  'CN garde AAL2 existe dans le catalogue effectif');

insert into auth.users(id,email,raw_user_meta_data) values
('c1000000-0000-4000-8000-000000000001','cn-admin@example.test','{"birth_date":"1990-01-15","date_of_birth":"1990-01-15","sex":"male","gender":"Homme","pseudo":"CNAdmin","residence_country":"Canada"}'::jsonb),
('c1000000-0000-4000-8000-000000000002','cn-member@example.test','{"birth_date":"1990-01-15","date_of_birth":"1990-01-15","sex":"female","gender":"Femme","pseudo":"CNMember","residence_country":"Canada"}'::jsonb);
insert into public.internal_admin_users(user_id,role) values ('c1000000-0000-4000-8000-000000000001','admin');
select ok(exists(select 1 from public.internal_admin_users where user_id='c1000000-0000-4000-8000-000000000001'),
  'CN administrateur de test inscrit');
select ok(not exists(select 1 from public.internal_admin_users where user_id='c1000000-0000-4000-8000-000000000002'),
  'CN membre de test non administrateur');

-- Helper INVOKER: les appels sont executes avec les droits du role courant.
-- Ne jamais compter une erreur technique (42883, 42P01...) comme refus.
create function pg_temp.cn_probe(q text) returns jsonb
language plpgsql security invoker set search_path=pg_catalog as $$
declare result jsonb; detail text; code text;
begin
  execute q into result;
  return jsonb_build_object('ok',true,'result',result);
exception when others then
  get stacked diagnostics detail=message_text, code=returned_sqlstate;
  return jsonb_build_object('ok',false,'state',code,'message',detail);
end;
$$;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000002';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000002","role":"authenticated","aal":"aal1"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000002'::text,'CN membre AAL1: identite effective');
select is(auth.jwt()->>'aal','aal1'::text,'CN membre AAL1: claim AAL effectif');

select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 public.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL1 sinjira_admin_internal.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
reset role;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000002';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000002","role":"authenticated","aal":"aal2"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000002'::text,'CN membre AAL2: identite effective');
select is(auth.jwt()->>'aal','aal2'::text,'CN membre AAL2: claim AAL effectif');

select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 public.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN membre AAL2 sinjira_admin_internal.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
reset role;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000001';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000001","role":"authenticated","aal":"aal1"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000001'::text,'CN admin AAL1: identite effective');
select is(auth.jwt()->>'aal','aal1'::text,'CN admin AAL1: claim AAL effectif');

select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 public.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='42501' or (r->>'state'='P0001' and r->>'message' in ('ADMIN_REQUIRED','MFA_REQUIRED','AAL2_REQUIRED','ADMIN_AAL2_REQUIRED','ADMIN_MFA_REQUIRED','AUTH_REQUIRED'))),false), 'CN admin AAL1 sinjira_admin_internal.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
reset role;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000001';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000001","role":"authenticated","aal":"aal2"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000001'::text,'CN admin AAL2: identite effective');
select is(auth.jwt()->>'aal','aal2'::text,'CN admin AAL2: claim AAL effectif');

select ok(coalesce((r->>'ok'='true' and r->'result'->>'ok'='true'),false), 'CN admin AAL2 public.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_NOT_FOUND'),false), 'CN admin AAL2 public.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'ok'='true' and r->'result'->>'ok'='true'),false), 'CN admin AAL2 public.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_MONTH_REQUIRED'),false), 'CN admin AAL2 public.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_NOT_FOUND'),false), 'CN admin AAL2 public.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_MUST_BE_CLOSED'),false), 'CN admin AAL2 public.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='STORY_NOT_PUBLISHED'),false), 'CN admin AAL2 public.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select public.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'ok'='true' and r->'result'->>'ok'='true'),false), 'CN admin AAL2 sinjira_admin_internal.list_cycles' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_NOT_FOUND'),false), 'CN admin AAL2 sinjira_admin_internal.list_responses' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'ok'='true' and r->'result'->>'ok'='true'),false), 'CN admin AAL2 sinjira_admin_internal.list_stories' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_MONTH_REQUIRED'),false), 'CN admin AAL2 sinjira_admin_internal.save_cycle' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_NOT_FOUND'),false), 'CN admin AAL2 sinjira_admin_internal.set_cycle_status' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='CYCLE_MUST_BE_CLOSED'),false), 'CN admin AAL2 sinjira_admin_internal.publish_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$) r offset 0) p;
select ok(coalesce((r->>'state'='P0001' and r->>'message'='STORY_NOT_PUBLISHED'),false), 'CN admin AAL2 sinjira_admin_internal.retract_story' || ' [state=' || coalesce(r->>'state','OK') || ', message=' || coalesce(r->>'message','') || ']')
from (select pg_temp.cn_probe($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$) r offset 0) p;
reset role;

select * from finish();
rollback;
