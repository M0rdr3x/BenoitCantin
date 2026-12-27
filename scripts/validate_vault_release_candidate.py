#!/usr/bin/env python3
"""Validate the reviewed vault candidate locally. Never connects or deploys."""
import hashlib
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "supabase/functions/conscience-vault/index.ts",
    "supabase/functions/_shared/auth.ts",
    "supabase/functions/_shared/cors.ts",
    "supabase/functions/_shared/active-aal2-session.ts",
    "supabase/migrations/20261128082928_sinjira_vault_auth_session_binding.sql",
    "supabase/config.toml",
    "scripts/sql/sinjira_vault_binding_prepostflight_read_only.sql",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(candidate):
    require(candidate["schema_version"] == 1 and
            candidate["mode"] == "reviewed_candidate_not_deployment_authorization",
            "Candidate is evidence only")
    require(candidate["target"] == {"slug": "conscience-vault", "verify_jwt": True,
                                    "entrypoint": "conscience-vault/index.ts"},
            "Unexpected target")
    rows = candidate["files"]
    require(len(rows) == len(EXPECTED) and {row["path"] for row in rows} == EXPECTED,
            "Unexpected candidate file set")
    for row in rows:
        data = (ROOT / row["path"]).read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\x00" + data).hexdigest()
        require(actual == row["git_blob_sha1"], "Candidate source drift: " + row["path"])
    config = tomllib.loads((ROOT / "supabase/config.toml").read_text(encoding="utf-8"))
    require(config["functions"]["conscience-vault"]["verify_jwt"] is True, "JWT must stay active")
    # Discover every relative static import in the exact four-source bundle.
    edge_root = ROOT / "supabase/functions"
    bundle = {(ROOT / p).resolve() for p in EXPECTED if p.endswith(".ts")}
    for path in bundle:
        source = path.read_text(encoding="utf-8")
        for imported in re.findall(r'^import\s+[^\n]+?\sfrom\s+[\'"]([^\'"]+)[\'"]', source, re.M):
            if imported.startswith("."):
                require((path.parent / imported).resolve() in bundle, "Missing local dependency")
    require(candidate["dependencies"]["missing_bound_count"] == 6,
            "Historical deployment evidence changed")
    require(len(candidate["dependencies"]["present_service_only"]) == 7 and
            len(candidate["dependencies"]["present_authenticated_and_service"]) == 2,
            "Dependency inventory changed")


if __name__ == "__main__":
    import copy
    candidate = json.loads((ROOT / "supabase/vault-release-candidate.json").read_text())
    validate(candidate)
    for mutate in (
        lambda c: c.update(mode="deployment_authorized"),
        lambda c: c["target"].update(verify_jwt=False),
        lambda c: c["files"].pop(),
        lambda c: c["files"][0].update(git_blob_sha1="0" * 40),
        lambda c: c["dependencies"].update(missing_bound_count=0),
    ):
        modified = copy.deepcopy(candidate)
        mutate(modified)
        try:
            validate(modified)
        except ValueError:
            continue
        raise AssertionError("Invalid candidate accepted")
    print("OK: seven candidate identities, four Edge sources, five negative tests; no deployment")
