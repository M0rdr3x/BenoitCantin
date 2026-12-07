-- CM : qualification PostgreSQL locale des RPC administratives historiques.
-- Aucune migration, aucun compte réel. Les appels anonymes doivent être refusés
-- par PostgreSQL avant l'exécution des fonctions SECURITY DEFINER.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;
select plan(42);

select ok(to_regprocedure('public.admin_parallel_list_cycles()') is not null, 'admin_parallel_list_cycles : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_list_cycles()')),false), 'admin_parallel_list_cycles : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_list_cycles()'),'EXECUTE'),true), 'admin_parallel_list_cycles : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_list_cycles()'),'EXECUTE'),false), 'admin_parallel_list_cycles : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_list_cycles()'),'EXECUTE'),false), 'admin_parallel_list_cycles : grant service_role attendu');

select ok(to_regprocedure('public.admin_parallel_list_responses(uuid)') is not null, 'admin_parallel_list_responses : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_list_responses(uuid)')),false), 'admin_parallel_list_responses : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_list_responses(uuid)'),'EXECUTE'),true), 'admin_parallel_list_responses : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_list_responses(uuid)'),'EXECUTE'),false), 'admin_parallel_list_responses : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_list_responses(uuid)'),'EXECUTE'),false), 'admin_parallel_list_responses : grant service_role attendu');

select ok(to_regprocedure('public.admin_parallel_list_stories(uuid)') is not null, 'admin_parallel_list_stories : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_list_stories(uuid)')),false), 'admin_parallel_list_stories : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_list_stories(uuid)'),'EXECUTE'),true), 'admin_parallel_list_stories : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_list_stories(uuid)'),'EXECUTE'),false), 'admin_parallel_list_stories : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_list_stories(uuid)'),'EXECUTE'),false), 'admin_parallel_list_stories : grant service_role attendu');

select ok(to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)') is not null, 'admin_parallel_save_cycle : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)')),false), 'admin_parallel_save_cycle : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),true), 'admin_parallel_save_cycle : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),false), 'admin_parallel_save_cycle : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),false), 'admin_parallel_save_cycle : grant service_role attendu');

select ok(to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)') is not null, 'admin_parallel_set_cycle_status : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)')),false), 'admin_parallel_set_cycle_status : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),true), 'admin_parallel_set_cycle_status : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),false), 'admin_parallel_set_cycle_status : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),false), 'admin_parallel_set_cycle_status : grant service_role attendu');

select ok(to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)') is not null, 'admin_parallel_publish_story : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)')),false), 'admin_parallel_publish_story : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),true), 'admin_parallel_publish_story : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),false), 'admin_parallel_publish_story : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),false), 'admin_parallel_publish_story : grant service_role attendu');

select ok(to_regprocedure('public.admin_parallel_retract_story(uuid)') is not null, 'admin_parallel_retract_story : signature canonique');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_retract_story(uuid)')),false), 'admin_parallel_retract_story : SECURITY DEFINER attendu');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_retract_story(uuid)'),'EXECUTE'),true), 'admin_parallel_retract_story : aucun EXECUTE anonyme');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_retract_story(uuid)'),'EXECUTE'),false), 'admin_parallel_retract_story : grant authenticated attendu');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_retract_story(uuid)'),'EXECUTE'),false), 'admin_parallel_retract_story : grant service_role attendu');

set local role anon;
set local request.jwt.claims='{"role":"anon"}';
set local request.jwt.claim.sub='';
select throws_ok($$select public.admin_parallel_list_cycles()$$, '42501', null, 'admin_parallel_list_cycles : appel anonyme refuse');
select throws_ok($$select public.admin_parallel_list_responses(null::uuid)$$, '42501', null, 'admin_parallel_list_responses : appel anonyme refuse');
select throws_ok($$select public.admin_parallel_list_stories(null::uuid)$$, '42501', null, 'admin_parallel_list_stories : appel anonyme refuse');
select throws_ok($$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$$, '42501', null, 'admin_parallel_save_cycle : appel anonyme refuse');
select throws_ok($$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$$, '42501', null, 'admin_parallel_set_cycle_status : appel anonyme refuse');
select throws_ok($$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$$, '42501', null, 'admin_parallel_publish_story : appel anonyme refuse');
select throws_ok($$select public.admin_parallel_retract_story(null::uuid)$$, '42501', null, 'admin_parallel_retract_story : appel anonyme refuse');

reset role;
select * from finish();
rollback;
