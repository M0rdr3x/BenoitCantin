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


# Historical evidence stays immutable. Allow only the exact additive gift
# configuration, whose removal must reproduce the original reviewed blob.
GIFT_CONFIG_BLOCK = (
    b"\n\n# Cadeau public explicite : une \xc3\xa9dition, SHA exact.\n"
    b"[functions.download-livre-i-cadeau]\nverify_jwt = false"
)
HISTORICAL_CONFIG_BLOB = "25ae374498856627279714cd35c462f567f21f88"
GIFT_CONFIG_BLOB = "2de3587415784ec4fde793f2524f0fd50555261f"


def blob_identity(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\x00" + data).hexdigest()


def reviewed_identity(path, data, expected):
    actual = blob_identity(data)
    if actual == expected:
        return True
    if path != "supabase/config.toml" or expected != HISTORICAL_CONFIG_BLOB:
        return False
    return (actual == GIFT_CONFIG_BLOB and data.count(GIFT_CONFIG_BLOCK) == 1 and
            blob_identity(data.replace(GIFT_CONFIG_BLOCK, b"", 1)) == expected)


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
        require(reviewed_identity(row["path"], data, row["git_blob_sha1"]),
                "Candidate source drift: " + row["path"])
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
    config_data = (ROOT / "supabase/config.toml").read_bytes()
    if blob_identity(config_data) == GIFT_CONFIG_BLOB:
        original = config_data.replace(GIFT_CONFIG_BLOCK, b"", 1)
        require(blob_identity(original) == HISTORICAL_CONFIG_BLOB, "Historical config changed")
        for mutant in (
            config_data + b"\n# unexpected drift\n",
            config_data.replace(b"[functions.conscience-vault]\nverify_jwt = true",
                                b"[functions.conscience-vault]\nverify_jwt = false"),
            config_data.replace(GIFT_CONFIG_BLOCK, GIFT_CONFIG_BLOCK + GIFT_CONFIG_BLOCK),
            config_data.replace(GIFT_CONFIG_BLOCK, GIFT_CONFIG_BLOCK.replace(b"false", b"true")),
        ):
            require(mutant != config_data and not reviewed_identity(
                "supabase/config.toml", mutant, HISTORICAL_CONFIG_BLOB),
                "Unreviewed config drift accepted")
        require(not reviewed_identity("other/file", config_data, HISTORICAL_CONFIG_BLOB),
                "Gift exception escaped its exact path")
    print("OK: seven candidate identities, four Edge sources, exact gift-only config exception; no deployment")
