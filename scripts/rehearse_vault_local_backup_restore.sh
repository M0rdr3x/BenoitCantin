#!/usr/bin/env bash
# Synthetic, CI-only, selective logical backup/restore. Never connect to hosted Supabase.
set -euo pipefail
umask 077
[[ "${GITHUB_ACTIONS:-}" == true && "${GITHUB_RUN_ID:-}" =~ ^[0-9]+$ && "${GITHUB_RUN_ATTEMPT:-}" =~ ^[0-9]+$ ]] || exit 64
identity="vault-ci-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
container="supabase_db_$identity"
python3 - "$identity" <<'PY'
import sys, tomllib
from pathlib import Path
config = Path("supabase/config.toml")
assert tomllib.loads(config.read_text())["project_id"] == sys.argv[1]
assert not Path("supabase/.temp/project-ref").exists()
PY
[[ "$(docker inspect --format '{{.Name}}' "$container")" == "/$container" ]] || exit 65
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
db() { docker exec -i "$container" psql -X -U postgres -d postgres -v ON_ERROR_STOP=1 "$@"; }
# Refuse any pre-existing vault data, even in CI. No private content printed.
db -q <<'SQL'
begin;
do $$begin
  if exists(select 1 from private.conscience_entries)
     or exists(select 1 from private.conscience_vault_sessions)
     or exists(select 1 from private.conscience_vault_audit) then
    raise exception 'Expected an empty synthetic vault';
  end if;
end$$;
insert into auth.users(id,email,raw_user_meta_data) values
 ('a2000000-0000-4000-8000-000000000001','vault-restore-local@example.invalid','{"pseudo":"Vault Restore Local","birth_date":"1990-01-15","date_of_birth":"1990-01-15","gender":"Homme","sex":"male"}'::jsonb);
insert into auth.sessions(id,user_id,aal,not_after) values
 ('b2000000-0000-4000-8000-000000000001','a2000000-0000-4000-8000-000000000001','aal2',null),
 ('b2000000-0000-4000-8000-000000000002','a2000000-0000-4000-8000-000000000001','aal2',null);
select set_config('request.jwt.claims','{"role":"service_role"}',true) \gset
set local role service_role;
select public.service_conscience_open_session_bound('a2000000-0000-4000-8000-000000000001','b2000000-0000-4000-8000-000000000001','aal2',20,'allow','conscience_vault','v25.0',600) as capability \gset
select public.service_conscience_create_entry_bound('a2000000-0000-4000-8000-000000000001',:'capability','b2000000-0000-4000-8000-000000000001','local_test','synthetic restore fixture') as entry \gset
reset role;
commit;
SQL
fingerprint() {
  db -Atq <<'SQL'
select 'entries:'||count(*)||':'||md5(coalesce(string_agg(to_jsonb(t)::text,',' order by id),'')) from private.conscience_entries t
union all
select 'sessions:'||count(*)||':'||md5(coalesce(string_agg(to_jsonb(t)::text,',' order by id),'')) from private.conscience_vault_sessions t
union all
select 'audit:'||count(*)||':'||md5(coalesce(string_agg(to_jsonb(t)::text,',' order by id),'')) from private.conscience_vault_audit t;
SQL
}
before=$(fingerprint)
[[ "$before" == *"entries:1:"* && "$before" == *"sessions:1:"* && "$before" == *"audit:2:"* ]] || exit 66
tables=(conscience_entries conscience_vault_sessions conscience_vault_audit)
for table in "${tables[@]}"; do
  docker exec "$container" pg_dump -U postgres -d postgres --format=custom --data-only --table="private.$table" > "$dir/$table.dump"
  [[ -s "$dir/$table.dump" ]] || exit 67
done
# Simulate loss only on the disposable CI database; revoke Auth separately.
db -q <<'SQL'
begin;
delete from auth.sessions where id='b2000000-0000-4000-8000-000000000001';
delete from private.conscience_vault_audit where user_id='a2000000-0000-4000-8000-000000000001';
delete from private.conscience_entries where user_id='a2000000-0000-4000-8000-000000000001';
delete from private.conscience_vault_sessions where user_id='a2000000-0000-4000-8000-000000000001';
do $$begin
  if exists(select 1 from private.conscience_entries)
     or exists(select 1 from private.conscience_vault_sessions)
     or exists(select 1 from private.conscience_vault_audit) then
    raise exception 'Synthetic loss simulation incomplete';
  end if;
end$$;
commit;
SQL
for table in "${tables[@]}"; do
  docker exec -i "$container" pg_restore -U postgres -d postgres --data-only --exit-on-error --single-transaction < "$dir/$table.dump"
done
[[ "$(fingerprint)" == "$before" ]] || exit 68
echo "OK: three synthetic vault tables restored with exact row fingerprints"
db -q <<'SQL'
begin;
select set_config('request.jwt.claims','{"role":"service_role"}',true) \gset
select id as old_capability from private.conscience_vault_sessions where user_id='a2000000-0000-4000-8000-000000000001' \gset
-- Use a transaction-local variable for the DO block; no value logged.
select set_config('vault_restore.old_capability',:'old_capability',true) \gset
set local role service_role;
do $$begin
  begin
    perform public.service_conscience_list_entries_bound(
      'a2000000-0000-4000-8000-000000000001',
      current_setting('vault_restore.old_capability')::uuid,
      'b2000000-0000-4000-8000-000000000001');
    raise exception 'Restored capability unexpectedly authorized';
  exception when insufficient_privilege then
    if sqlerrm <> 'AUTH_REQUIRED' then raise; end if;
  end;
end$$;
do $$declare capability uuid; n bigint; begin
  capability := public.service_conscience_open_session_bound(
    'a2000000-0000-4000-8000-000000000001','b2000000-0000-4000-8000-000000000002',
    'aal2',20,'allow','conscience_vault','v25.0',300);
  select count(*) into n from public.service_conscience_list_entries_bound(
    'a2000000-0000-4000-8000-000000000001',capability,'b2000000-0000-4000-8000-000000000002')
    where content_payload='synthetic restore fixture';
  if n<>1 then raise exception 'Restored content unavailable to fresh authorized session'; end if;
end$$;
reset role;
rollback;
SQL
echo "OK: restored revoked Auth remains denied; fresh AAL2 session reads synthetic content"
