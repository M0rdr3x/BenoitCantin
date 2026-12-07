-- CM revision 2 : contrat de la frontiere V24.5.9 apres reconstruction.
-- Les relais publics sont SECURITY INVOKER, les implementations internes
-- SECURITY DEFINER. Aucun changement de migration ni de donnees de production.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;
select plan(106);
select ok(not has_schema_privilege('anon','sinjira_admin_internal','USAGE'), 'anon sans USAGE schema administratif interne');

select ok(to_regprocedure('public.admin_parallel_list_cycles()') is not null, 'admin_parallel_list_cycles : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_list_cycles()')),false), 'admin_parallel_list_cycles : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_list_cycles()' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_list_cycles()')),false), 'admin_parallel_list_cycles : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_list_cycles()')),false), 'admin_parallel_list_cycles : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_list_cycles()') is not null, 'admin_parallel_list_cycles : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_list_cycles()')),false), 'admin_parallel_list_cycles : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_list_cycles()')),false), 'admin_parallel_list_cycles : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_list_cycles()'),'EXECUTE'),true), 'admin_parallel_list_cycles : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_list_cycles()'),'EXECUTE'),true), 'admin_parallel_list_cycles : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_list_cycles()'),'EXECUTE'),false), 'admin_parallel_list_cycles : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_list_cycles()'),'EXECUTE'),false), 'admin_parallel_list_cycles : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_list_cycles()'),'EXECUTE'),false), 'admin_parallel_list_cycles : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_list_cycles()'),'EXECUTE'),false), 'admin_parallel_list_cycles : grant service_role interne');

select ok(to_regprocedure('public.admin_parallel_list_responses(uuid)') is not null, 'admin_parallel_list_responses : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_list_responses(uuid)')),false), 'admin_parallel_list_responses : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_list_responses($1)' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_list_responses(uuid)')),false), 'admin_parallel_list_responses : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_list_responses(uuid)')),false), 'admin_parallel_list_responses : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_list_responses(uuid)') is not null, 'admin_parallel_list_responses : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_list_responses(uuid)')),false), 'admin_parallel_list_responses : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_list_responses(uuid)')),false), 'admin_parallel_list_responses : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_list_responses(uuid)'),'EXECUTE'),true), 'admin_parallel_list_responses : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_list_responses(uuid)'),'EXECUTE'),true), 'admin_parallel_list_responses : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_list_responses(uuid)'),'EXECUTE'),false), 'admin_parallel_list_responses : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_list_responses(uuid)'),'EXECUTE'),false), 'admin_parallel_list_responses : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_list_responses(uuid)'),'EXECUTE'),false), 'admin_parallel_list_responses : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_list_responses(uuid)'),'EXECUTE'),false), 'admin_parallel_list_responses : grant service_role interne');

select ok(to_regprocedure('public.admin_parallel_list_stories(uuid)') is not null, 'admin_parallel_list_stories : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_list_stories(uuid)')),false), 'admin_parallel_list_stories : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_list_stories($1)' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_list_stories(uuid)')),false), 'admin_parallel_list_stories : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_list_stories(uuid)')),false), 'admin_parallel_list_stories : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_list_stories(uuid)') is not null, 'admin_parallel_list_stories : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_list_stories(uuid)')),false), 'admin_parallel_list_stories : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_list_stories(uuid)')),false), 'admin_parallel_list_stories : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_list_stories(uuid)'),'EXECUTE'),true), 'admin_parallel_list_stories : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_list_stories(uuid)'),'EXECUTE'),true), 'admin_parallel_list_stories : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_list_stories(uuid)'),'EXECUTE'),false), 'admin_parallel_list_stories : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_list_stories(uuid)'),'EXECUTE'),false), 'admin_parallel_list_stories : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_list_stories(uuid)'),'EXECUTE'),false), 'admin_parallel_list_stories : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_list_stories(uuid)'),'EXECUTE'),false), 'admin_parallel_list_stories : grant service_role interne');

select ok(to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)') is not null, 'admin_parallel_save_cycle : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)')),false), 'admin_parallel_save_cycle : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_save_cycle($1, $2, $3, $4, $5, $6, $7, $8)' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)')),false), 'admin_parallel_save_cycle : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)')),false), 'admin_parallel_save_cycle : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)') is not null, 'admin_parallel_save_cycle : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)')),false), 'admin_parallel_save_cycle : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)')),false), 'admin_parallel_save_cycle : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),true), 'admin_parallel_save_cycle : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),true), 'admin_parallel_save_cycle : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),false), 'admin_parallel_save_cycle : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),false), 'admin_parallel_save_cycle : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),false), 'admin_parallel_save_cycle : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_save_cycle(uuid,date,text,text,text,text,timestamp with time zone,timestamp with time zone)'),'EXECUTE'),false), 'admin_parallel_save_cycle : grant service_role interne');

select ok(to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)') is not null, 'admin_parallel_set_cycle_status : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)')),false), 'admin_parallel_set_cycle_status : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_set_cycle_status($1, $2)' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)')),false), 'admin_parallel_set_cycle_status : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)')),false), 'admin_parallel_set_cycle_status : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_set_cycle_status(uuid,text)') is not null, 'admin_parallel_set_cycle_status : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_set_cycle_status(uuid,text)')),false), 'admin_parallel_set_cycle_status : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_set_cycle_status(uuid,text)')),false), 'admin_parallel_set_cycle_status : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),true), 'admin_parallel_set_cycle_status : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),true), 'admin_parallel_set_cycle_status : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),false), 'admin_parallel_set_cycle_status : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),false), 'admin_parallel_set_cycle_status : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),false), 'admin_parallel_set_cycle_status : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_set_cycle_status(uuid,text)'),'EXECUTE'),false), 'admin_parallel_set_cycle_status : grant service_role interne');

select ok(to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)') is not null, 'admin_parallel_publish_story : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)')),false), 'admin_parallel_publish_story : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_publish_story($1, $2, $3, $4, $5, $6)' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)')),false), 'admin_parallel_publish_story : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)')),false), 'admin_parallel_publish_story : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_publish_story(uuid,text,uuid,text,text,text)') is not null, 'admin_parallel_publish_story : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_publish_story(uuid,text,uuid,text,text,text)')),false), 'admin_parallel_publish_story : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_publish_story(uuid,text,uuid,text,text,text)')),false), 'admin_parallel_publish_story : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),true), 'admin_parallel_publish_story : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),true), 'admin_parallel_publish_story : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),false), 'admin_parallel_publish_story : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),false), 'admin_parallel_publish_story : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),false), 'admin_parallel_publish_story : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_publish_story(uuid,text,uuid,text,text,text)'),'EXECUTE'),false), 'admin_parallel_publish_story : grant service_role interne');

select ok(to_regprocedure('public.admin_parallel_retract_story(uuid)') is not null, 'admin_parallel_retract_story : signature publique');
select ok(coalesce((select not prosecdef from pg_proc where oid=to_regprocedure('public.admin_parallel_retract_story(uuid)')),false), 'admin_parallel_retract_story : relais SECURITY INVOKER');
select ok(coalesce((select prosrc='select sinjira_admin_internal.admin_parallel_retract_story($1)' and prolang=(select oid from pg_language where lanname='sql') from pg_proc where oid=to_regprocedure('public.admin_parallel_retract_story(uuid)')),false), 'admin_parallel_retract_story : delegation SQL exacte');
select ok(coalesce((select array_to_string(proconfig, ',') in ('search_path=','search_path=""') from pg_proc where oid=to_regprocedure('public.admin_parallel_retract_story(uuid)')),false), 'admin_parallel_retract_story : search_path public vide');
select ok(to_regprocedure('sinjira_admin_internal.admin_parallel_retract_story(uuid)') is not null, 'admin_parallel_retract_story : signature interne');
select ok(coalesce((select prosecdef from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_retract_story(uuid)')),false), 'admin_parallel_retract_story : implementation SECURITY DEFINER');
select ok(coalesce((select position('private.require_sinjira_admin_aal2()' in prosrc)>0 from pg_proc where oid=to_regprocedure('sinjira_admin_internal.admin_parallel_retract_story(uuid)')),false), 'admin_parallel_retract_story : garde AAL2 interne presente');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('public.admin_parallel_retract_story(uuid)'),'EXECUTE'),true), 'admin_parallel_retract_story : anon sans EXECUTE public');
select ok(not coalesce(has_function_privilege('anon',to_regprocedure('sinjira_admin_internal.admin_parallel_retract_story(uuid)'),'EXECUTE'),true), 'admin_parallel_retract_story : anon sans EXECUTE interne');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('public.admin_parallel_retract_story(uuid)'),'EXECUTE'),false), 'admin_parallel_retract_story : grant authenticated public');
select ok(coalesce(has_function_privilege('authenticated',to_regprocedure('sinjira_admin_internal.admin_parallel_retract_story(uuid)'),'EXECUTE'),false), 'admin_parallel_retract_story : grant authenticated interne');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('public.admin_parallel_retract_story(uuid)'),'EXECUTE'),false), 'admin_parallel_retract_story : grant service_role public');
select ok(coalesce(has_function_privilege('service_role',to_regprocedure('sinjira_admin_internal.admin_parallel_retract_story(uuid)'),'EXECUTE'),false), 'admin_parallel_retract_story : grant service_role interne');

set local role anon;
set local request.jwt.claims='{"role":"anon"}';
set local request.jwt.claim.sub='';
select throws_ok($$select public.admin_parallel_list_cycles()$$, '42501', null, 'admin_parallel_list_cycles : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_list_cycles()$$, '42501', null, 'admin_parallel_list_cycles : appel interne anonyme refuse');
select throws_ok($$select public.admin_parallel_list_responses(null::uuid)$$, '42501', null, 'admin_parallel_list_responses : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_list_responses(null::uuid)$$, '42501', null, 'admin_parallel_list_responses : appel interne anonyme refuse');
select throws_ok($$select public.admin_parallel_list_stories(null::uuid)$$, '42501', null, 'admin_parallel_list_stories : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_list_stories(null::uuid)$$, '42501', null, 'admin_parallel_list_stories : appel interne anonyme refuse');
select throws_ok($$select public.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$$, '42501', null, 'admin_parallel_save_cycle : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_save_cycle(null::uuid,null::date,null::text,null::text,null::text,null::text,null::timestamptz,null::timestamptz)$$, '42501', null, 'admin_parallel_save_cycle : appel interne anonyme refuse');
select throws_ok($$select public.admin_parallel_set_cycle_status(null::uuid,null::text)$$, '42501', null, 'admin_parallel_set_cycle_status : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_set_cycle_status(null::uuid,null::text)$$, '42501', null, 'admin_parallel_set_cycle_status : appel interne anonyme refuse');
select throws_ok($$select public.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$$, '42501', null, 'admin_parallel_publish_story : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_publish_story(null::uuid,null::text,null::uuid,null::text,null::text,null::text)$$, '42501', null, 'admin_parallel_publish_story : appel interne anonyme refuse');
select throws_ok($$select public.admin_parallel_retract_story(null::uuid)$$, '42501', null, 'admin_parallel_retract_story : appel public anonyme refuse');
select throws_ok($$select sinjira_admin_internal.admin_parallel_retract_story(null::uuid)$$, '42501', null, 'admin_parallel_retract_story : appel interne anonyme refuse');

reset role;
select * from finish();
rollback;
