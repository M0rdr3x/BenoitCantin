begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, private, auth, extensions;
select plan(36);
-- Only synthetic accounts in an isolated local stack.
-- Supply the same mandatory profile metadata as the real local signup smoke.
-- Do not disable or bypass the account creation trigger.
insert into auth.users(id,email,raw_user_meta_data) values
 ('a1000000-0000-4000-8000-000000000001','vault-binding-local-one@example.invalid','{"pseudo":"Vault Binding Local One","birth_date":"1990-01-15","date_of_birth":"1990-01-15","gender":"Homme","sex":"male"}'::jsonb),
 ('a1000000-0000-4000-8000-000000000002','vault-binding-local-two@example.invalid','{"pseudo":"Vault Binding Local Two","birth_date":"1990-01-15","date_of_birth":"1990-01-15","gender":"Homme","sex":"male"}'::jsonb);
insert into auth.sessions(id,user_id,aal,not_after) values
 ('b1000000-0000-4000-8000-000000000001','a1000000-0000-4000-8000-000000000001','aal2',null),('b1000000-0000-4000-8000-000000000002','a1000000-0000-4000-8000-000000000001','aal2',null),('b1000000-0000-4000-8000-000000000003','a1000000-0000-4000-8000-000000000002','aal2',null),('b1000000-0000-4000-8000-000000000004','a1000000-0000-4000-8000-000000000001','aal1',null),('b1000000-0000-4000-8000-000000000005','a1000000-0000-4000-8000-000000000001','aal2',now()-interval '1 hour');
select set_config('request.jwt.claims','{"role":"service_role"}',true);
select ok(has_function_privilege('service_role','public.service_conscience_open_session_bound(uuid,uuid,text,integer,text,text,text,integer)','EXECUTE') and not has_function_privilege('anon','public.service_conscience_open_session_bound(uuid,uuid,text,integer,text,text,text,integer)','EXECUTE') and not has_function_privilege('authenticated','public.service_conscience_open_session_bound(uuid,uuid,text,integer,text,text,text,integer)','EXECUTE') and not has_function_privilege('service_role','public.service_conscience_open_session(uuid,text,integer,text,text,text,integer)','EXECUTE'),'ACL open_session: new server only, legacy closed');
select ok(has_function_privilege('service_role','public.service_conscience_list_entries_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('anon','public.service_conscience_list_entries_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('authenticated','public.service_conscience_list_entries_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('service_role','public.service_conscience_list_entries(uuid,uuid)','EXECUTE'),'ACL list_entries: new server only, legacy closed');
select ok(has_function_privilege('service_role','public.service_conscience_create_entry_bound(uuid,uuid,uuid,text,text)','EXECUTE') and not has_function_privilege('anon','public.service_conscience_create_entry_bound(uuid,uuid,uuid,text,text)','EXECUTE') and not has_function_privilege('authenticated','public.service_conscience_create_entry_bound(uuid,uuid,uuid,text,text)','EXECUTE') and not has_function_privilege('service_role','public.service_conscience_create_entry(uuid,uuid,text,text)','EXECUTE'),'ACL create_entry: new server only, legacy closed');
select ok(has_function_privilege('service_role','public.service_conscience_update_entry_bound(uuid,uuid,uuid,uuid,text,text)','EXECUTE') and not has_function_privilege('anon','public.service_conscience_update_entry_bound(uuid,uuid,uuid,uuid,text,text)','EXECUTE') and not has_function_privilege('authenticated','public.service_conscience_update_entry_bound(uuid,uuid,uuid,uuid,text,text)','EXECUTE') and not has_function_privilege('service_role','public.service_conscience_update_entry(uuid,uuid,uuid,text,text)','EXECUTE'),'ACL update_entry: new server only, legacy closed');
select ok(has_function_privilege('service_role','public.service_conscience_delete_entry_bound(uuid,uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('anon','public.service_conscience_delete_entry_bound(uuid,uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('authenticated','public.service_conscience_delete_entry_bound(uuid,uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('service_role','public.service_conscience_delete_entry(uuid,uuid,uuid)','EXECUTE'),'ACL delete_entry: new server only, legacy closed');
select ok(has_function_privilege('service_role','public.service_conscience_revoke_session_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('anon','public.service_conscience_revoke_session_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('authenticated','public.service_conscience_revoke_session_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('service_role','public.service_conscience_revoke_session(uuid,uuid)','EXECUTE'),'ACL revoke_session: new server only, legacy closed');
select ok(not has_function_privilege('service_role','private.conscience_vault_assert_bound(uuid,uuid,uuid)','EXECUTE') and not has_function_privilege('service_role','private.conscience_vault_require_live_auth(uuid,uuid)','EXECUTE'),'private helpers closed');
select throws_ok($q$select public.service_conscience_open_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000003','aal2',20,'allow','conscience_vault','v25.0',300)$q$,'42501','AUTH_REQUIRED','other user session denied');
select throws_ok($q$select public.service_conscience_open_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000004','aal2',20,'allow','conscience_vault','v25.0',300)$q$,'42501','AUTH_REQUIRED','AAL1 denied');
select throws_ok($q$select public.service_conscience_open_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000005','aal2',20,'allow','conscience_vault','v25.0',300)$q$,'42501','AUTH_REQUIRED','expired auth denied');
-- Test the actual service role, not just its simulated JWT claim.
create temp table vault_probe(id uuid,entry_id uuid);
grant select,insert,update on vault_probe to service_role;
set local role service_role;
select throws_ok($q$select public.service_conscience_open_session('a1000000-0000-4000-8000-000000000001','aal2',20,'allow','conscience_vault','v25.0',300)$q$,'42501',null,'legacy opening actually denied to service role');
select throws_ok($q$select public.service_conscience_list_entries('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000001')$q$,'42501',null,'legacy listing actually denied to service role');
insert into vault_probe(id) select public.service_conscience_open_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000001','aal2',20,'allow','conscience_vault','v25.0',300);
reset role;
select is((select auth_session_id from private.conscience_vault_sessions where id=(select id from vault_probe)),'b1000000-0000-4000-8000-000000000001'::uuid,'origin stored');
set local role service_role;
update vault_probe set entry_id=public.service_conscience_create_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001', 'local_test', 'synthetic');
select is((select count(*) from public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001')),1::bigint,'origin can list');
select throws_ok($q$select public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002')$q$,'42501','VAULT_SESSION_INVALID','same account other session cannot list_entries');
select throws_ok($q$select public.service_conscience_create_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002', 'local_test', 'unwanted')$q$,'42501','VAULT_SESSION_INVALID','same account other session cannot create_entry');
select throws_ok($q$select public.service_conscience_update_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002', (select entry_id from vault_probe), 'local_test', 'unwanted')$q$,'42501','VAULT_SESSION_INVALID','same account other session cannot update_entry');
select throws_ok($q$select public.service_conscience_delete_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002', (select entry_id from vault_probe))$q$,'42501','VAULT_SESSION_INVALID','same account other session cannot delete_entry');
select is(public.service_conscience_revoke_session_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002'),false,'same account other session cannot revoke');
select is((select content_payload from public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001')),'synthetic'::text,'content unchanged');
reset role;
delete from auth.sessions where id='b1000000-0000-4000-8000-000000000001';
set local role service_role;
select throws_ok($q$select public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001')$q$,'42501','AUTH_REQUIRED','revoked auth cannot list');
select throws_ok($q$select public.service_conscience_create_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001', 'local_test', 'unwanted')$q$,'42501','AUTH_REQUIRED','revoked auth cannot write');
select throws_ok($q$select public.service_conscience_update_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001',(select entry_id from vault_probe),'local_test','unwanted')$q$,'42501','AUTH_REQUIRED','revoked auth cannot update');
select throws_ok($q$select public.service_conscience_delete_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001',(select entry_id from vault_probe))$q$,'42501','AUTH_REQUIRED','revoked auth cannot delete');
select throws_ok($q$select public.service_conscience_revoke_session_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000001')$q$,'42501','AUTH_REQUIRED','revoked auth cannot revoke capability');
update vault_probe set id=public.service_conscience_open_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000002','aal2',20,'allow','conscience_vault','v25.0',300);
reset role;
select is((select count(*) from private.conscience_vault_sessions where user_id='a1000000-0000-4000-8000-000000000001' and revoked_at is null),1::bigint,'rotation leaves only one active capability');
set local role service_role;
select is((select content_payload from public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002')),'synthetic'::text,'reconnection preserves existing content');
select is(public.service_conscience_update_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002',(select entry_id from vault_probe),'local_test','synthetic updated'),true,'new bound session may update existing entry');
select is((select content_payload from public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002')),'synthetic updated'::text,'new session reads updated content');
select is(public.service_conscience_delete_entry_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002',(select entry_id from vault_probe)),true,'new bound session may delete existing entry');
select is((select count(*) from public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002')),0::bigint,'deleted synthetic entry no longer visible');
select is(public.service_conscience_revoke_session_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002'),true,'origin can revoke');
select throws_ok($q$select public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001',(select id from vault_probe),'b1000000-0000-4000-8000-000000000002')$q$,'42501','VAULT_SESSION_INVALID','revoked capability cannot list');
reset role;
-- A forged JWT role is not enough without database EXECUTE privileges.
set local role authenticated;
select throws_ok($q$select public.service_conscience_open_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000002','aal2',20,'allow','conscience_vault','v25.0',300)$q$,'42501',null,'authenticated cannot call bound opening');
select throws_ok($q$select public.service_conscience_list_entries_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000002','b1000000-0000-4000-8000-000000000002')$q$,'42501',null,'authenticated cannot call bound listing');
reset role;
set local role anon;
select throws_ok($q$select public.service_conscience_revoke_session_bound('a1000000-0000-4000-8000-000000000001','b1000000-0000-4000-8000-000000000002','b1000000-0000-4000-8000-000000000002')$q$,'42501',null,'anonymous cannot call bound revocation');
reset role;
select * from finish();
rollback;
