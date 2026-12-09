-- CO : pile locale jetable uniquement, aucune session JWT réelle.
-- Identité propriétaire de fixture dérivée du verrou existant, jamais affichée.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path=public,extensions;
select plan(73);
select ok(to_regprocedure('private.require_sinjira_admin_aal2()') is not null,'CO garde restaurée');
select ok((select prosecdef and provolatile='s' and pg_get_userbyid(proowner)='postgres' from pg_proc where oid='private.require_sinjira_admin_aal2()'::regprocedure),'CO garde stable, definer, propriétaire postgres');
select ok(not has_function_privilege('anon','private.require_sinjira_admin_aal2()','EXECUTE'),'CO anon sans EXECUTE direct');
select ok(not has_function_privilege('authenticated','private.require_sinjira_admin_aal2()','EXECUTE'),'CO authenticated sans EXECUTE direct');
select ok(has_function_privilege('service_role','private.require_sinjira_admin_aal2()','EXECUTE'),'CO rôle serveur conserve EXECUTE');
-- Refuser une base contenant déjà un propriétaire : ne jamais remplacer un compte.
do $fixture$
declare owner_email text;
begin
  owner_email := substring(pg_get_functiondef('public.enforce_sinjira_single_admin()'::regprocedure) from $re$lower\(u\.email\) = lower\('([^']+)'\)$re$);
  if owner_email is null or exists(select 1 from auth.users where lower(email)=lower(owner_email)) or exists(select 1 from public.internal_admin_users) then
    raise exception 'CO_FIXTURE_REQUIRES_CLEAN_LOCAL_DATABASE';
  end if;
  insert into auth.users(id,email,raw_user_meta_data) values
    ('c1000000-0000-4000-8000-000000000001',owner_email,'{"birth_date":"1990-01-15","date_of_birth":"1990-01-15","sex":"male","gender":"Homme","pseudo":"COOwner","residence_country":"Canada"}'::jsonb),
    ('c1000000-0000-4000-8000-000000000002','co-member@example.test','{"birth_date":"1990-01-15","date_of_birth":"1990-01-15","sex":"female","gender":"Femme","pseudo":"COMember","residence_country":"Canada"}'::jsonb);
  insert into public.internal_admin_users(user_id,role) values ('c1000000-0000-4000-8000-000000000001','owner') on conflict(user_id) do update set role='owner';
end;
$fixture$;
select ok(exists(select 1 from public.internal_admin_users where user_id='c1000000-0000-4000-8000-000000000001' and role='owner'),'CO fixture propriétaire autorisée');
select ok(not exists(select 1 from public.internal_admin_users where user_id='c1000000-0000-4000-8000-000000000002'),'CO membre sans rôle admin');
select throws_ok($q$insert into public.internal_admin_users(user_id,role) values ('c1000000-0000-4000-8000-000000000002','admin')$q$,'P0001','Le rôle administrateur SINJIRA est réservé au compte propriétaire.','CO verrou propriétaire intact');
select is((select count(*) from public.internal_admin_users),1::bigint,'CO propriétaire unique');

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000002';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000002","role":"authenticated","aal":"aal1"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000002'::text,'CO membre AAL1 identité');
select is(auth.jwt()->>'aal','aal1'::text,'CO membre AAL1 niveau');
select throws_ok($q$select public.admin_parallel_list_cycles()$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.list_cycles');
select throws_ok($q$select public.admin_parallel_list_responses(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.list_responses');
select throws_ok($q$select public.admin_parallel_list_stories(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.list_stories');
select throws_ok($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.save_cycle');
select throws_ok($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.set_cycle_status');
select throws_ok($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.publish_story');
select throws_ok($q$select public.admin_parallel_retract_story(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 public.retract_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.list_cycles');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.list_responses');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.list_stories');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.save_cycle');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.set_cycle_status');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.publish_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL1 sinjira_admin_internal.retract_story');
reset role;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000002';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000002","role":"authenticated","aal":"aal2"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000002'::text,'CO membre AAL2 identité');
select is(auth.jwt()->>'aal','aal2'::text,'CO membre AAL2 niveau');
select throws_ok($q$select public.admin_parallel_list_cycles()$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.list_cycles');
select throws_ok($q$select public.admin_parallel_list_responses(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.list_responses');
select throws_ok($q$select public.admin_parallel_list_stories(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.list_stories');
select throws_ok($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.save_cycle');
select throws_ok($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.set_cycle_status');
select throws_ok($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.publish_story');
select throws_ok($q$select public.admin_parallel_retract_story(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 public.retract_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.list_cycles');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.list_responses');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.list_stories');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.save_cycle');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.set_cycle_status');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.publish_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$,'P0001','ADMIN_REQUIRED','CO membre AAL2 sinjira_admin_internal.retract_story');
reset role;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000001';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000001","role":"authenticated","aal":"aal1"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000001'::text,'CO propriétaire AAL1 identité');
select is(auth.jwt()->>'aal','aal1'::text,'CO propriétaire AAL1 niveau');
select throws_ok($q$select public.admin_parallel_list_cycles()$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.list_cycles');
select throws_ok($q$select public.admin_parallel_list_responses(null::uuid)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.list_responses');
select throws_ok($q$select public.admin_parallel_list_stories(null::uuid)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.list_stories');
select throws_ok($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.save_cycle');
select throws_ok($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.set_cycle_status');
select throws_ok($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.publish_story');
select throws_ok($q$select public.admin_parallel_retract_story(null::uuid)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 public.retract_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_cycles()$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.list_cycles');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.list_responses');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.list_stories');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.save_cycle');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.set_cycle_status');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.publish_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$,'P0001','MFA_REQUIRED','CO propriétaire AAL1 sinjira_admin_internal.retract_story');
reset role;

set local role authenticated;
set local request.jwt.claim.sub='c1000000-0000-4000-8000-000000000001';
set local request.jwt.claims='{"sub":"c1000000-0000-4000-8000-000000000001","role":"authenticated","aal":"aal2"}';
select is(auth.uid()::text,'c1000000-0000-4000-8000-000000000001'::text,'CO propriétaire AAL2 identité');
select is(auth.jwt()->>'aal','aal2'::text,'CO propriétaire AAL2 niveau');
select is((select public.admin_parallel_list_cycles())->>'ok','true'::text,'CO propriétaire AAL2 public.list_cycles');
select throws_ok($q$select public.admin_parallel_list_responses(null::uuid)$q$,'P0001','CYCLE_NOT_FOUND','CO propriétaire AAL2 public.list_responses');
select is((select public.admin_parallel_list_stories(null::uuid))->>'ok','true'::text,'CO propriétaire AAL2 public.list_stories');
select throws_ok($q$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','CYCLE_MONTH_REQUIRED','CO propriétaire AAL2 public.save_cycle');
select throws_ok($q$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','CYCLE_NOT_FOUND','CO propriétaire AAL2 public.set_cycle_status');
select throws_ok($q$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','CYCLE_MUST_BE_CLOSED','CO propriétaire AAL2 public.publish_story');
select throws_ok($q$select public.admin_parallel_retract_story(null::uuid)$q$,'P0001','STORY_NOT_PUBLISHED','CO propriétaire AAL2 public.retract_story');
select is((select sinjira_admin_internal.admin_parallel_list_cycles())->>'ok','true'::text,'CO propriétaire AAL2 sinjira_admin_internal.list_cycles');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$q$,'P0001','CYCLE_NOT_FOUND','CO propriétaire AAL2 sinjira_admin_internal.list_responses');
select is((select sinjira_admin_internal.admin_parallel_list_stories(null::uuid))->>'ok','true'::text,'CO propriétaire AAL2 sinjira_admin_internal.list_stories');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$q$,'P0001','CYCLE_MONTH_REQUIRED','CO propriétaire AAL2 sinjira_admin_internal.save_cycle');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$q$,'P0001','CYCLE_NOT_FOUND','CO propriétaire AAL2 sinjira_admin_internal.set_cycle_status');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$q$,'P0001','CYCLE_MUST_BE_CLOSED','CO propriétaire AAL2 sinjira_admin_internal.publish_story');
select throws_ok($q$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$q$,'P0001','STORY_NOT_PUBLISHED','CO propriétaire AAL2 sinjira_admin_internal.retract_story');
reset role;

select * from finish();
rollback;
