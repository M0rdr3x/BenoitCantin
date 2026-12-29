#!/usr/bin/env bash
# Exercise the actual rollout gate against synthetic ACL/RLS drift.
# Only the disposable CI database; all perturbations are rolled back.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${GITHUB_RUN_ID:-}" =~ ^[0-9]+$ && "${GITHUB_RUN_ATTEMPT:-}" =~ ^[0-9]+$ ]] || exit 64
identity="vault-ci-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
container="supabase_db_$identity"
python3 - "$identity" <<'PY'
import sys, tomllib
from pathlib import Path
config = tomllib.loads(Path("supabase/config.toml").read_text(encoding="utf-8"))
if config["project_id"] != sys.argv[1] or Path("supabase/.temp/project-ref").exists():
    raise SystemExit("Refusing non-isolated configuration")
PY
[[ "$(docker inspect --format '{{.Name}}' "$container")" == "/$container" ]] || exit 65
{
  printf '%s\n' 'BEGIN;' 'CREATE TEMP VIEW vault_gate AS'
  cat scripts/sql/sinjira_vault_binding_prepostflight_read_only.sql
  cat <<'SQL'

DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BOUND_METADATA_READY_FOR_REVIEW' AND vault_rls_tables=3 AND client_select_tables=0 AND client_write_tables=0) THEN
    RAISE EXCEPTION 'Baseline gate rejected isolated candidate';
  END IF;
END$$;
SAVEPOINT client_read;
GRANT SELECT ON private.conscience_entries TO anon;
DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BLOCKED' AND client_select_tables=1) THEN
    RAISE EXCEPTION 'Gate accepted client read access';
  END IF;
END$$;
ROLLBACK TO client_read;
SAVEPOINT client_write;
GRANT UPDATE ON private.conscience_vault_sessions TO authenticated;
DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BLOCKED' AND client_write_tables=1) THEN
    RAISE EXCEPTION 'Gate accepted client write access';
  END IF;
END$$;
ROLLBACK TO client_write;
SAVEPOINT client_truncate;
GRANT TRUNCATE ON private.conscience_vault_audit TO authenticated;
DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BLOCKED' AND client_write_tables=1) THEN
    RAISE EXCEPTION 'Gate accepted client truncate access';
  END IF;
END$$;
ROLLBACK TO client_truncate;
SAVEPOINT rls_disabled;
ALTER TABLE private.conscience_entries DISABLE ROW LEVEL SECURITY;
DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BLOCKED' AND vault_rls_tables=2) THEN
    RAISE EXCEPTION 'Gate accepted missing content RLS';
  END IF;
END$$;
ROLLBACK TO rls_disabled;
SAVEPOINT legacy_rpc;
GRANT EXECUTE ON FUNCTION public.service_conscience_list_entries(uuid,uuid) TO service_role;
DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BLOCKED' AND legacy_service_execute=1) THEN
    RAISE EXCEPTION 'Gate accepted legacy RPC reopening';
  END IF;
END$$;
ROLLBACK TO legacy_rpc;
DO $$BEGIN
  IF NOT EXISTS (SELECT 1 FROM vault_gate WHERE verdict='BOUND_METADATA_READY_FOR_REVIEW' AND vault_rls_tables=3 AND client_select_tables=0 AND client_write_tables=0 AND legacy_service_execute=0) THEN
    RAISE EXCEPTION 'Gate did not recover baseline after rollback';
  END IF;
END$$;
ROLLBACK;
SQL
} | docker exec -i "$container" psql -X -q -U postgres -d postgres -v ON_ERROR_STOP=1
echo "OK: vault gate baseline, five fail-closed mutations and rollback verified"
