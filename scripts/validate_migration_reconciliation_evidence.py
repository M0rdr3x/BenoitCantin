#!/usr/bin/env python3
"""Validate the reviewed reconciliation evidence. Never builds or executes SQL."""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUPABASE = ROOT / "supabase"
EXACT = {
    "20260907145100": "20261108225640",
    "20260910150000": "20261108225700",
    "20260910193000": "20261108225740",
    "20260910221500": "20261108225750",
    "20260911225500": "20261108224440",
    "20261108054703": "20261108054703",
}
GROUPS = {
    "live_social_coordinated": (
        "20260908120000", "20260908121000", "20260908122000",
        "20260908130000", "20260908131000", "20260908132000",
        "20260908140000", "20260908150000",
    ),
    "reader_marks_equivalence_review": ("20261107120000",),
    "reader_position": ("20261107185500",),
    "travel_normalization": ("20260911001000",),
    "maintain_scoped": ("20261127230813",),
    "vault_coordinated": ("20261128082928",),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(evidence, batch):
    require(evidence.get("mode") == "read_only_evidence_not_deployment_manifest",
            "Evidence must remain non-executable")
    require(evidence.get("schema_version") == 1, "Unexpected evidence version")
    rows = evidence["reviewed_batch"]
    require(len(rows) == evidence["reviewed_batch_count"] == len(batch) == 19,
            "Reviewed batch coverage changed")
    require([(r["local_version"], r["name"], r["git_blob_sha1"]) for r in rows] == batch,
            "Evidence identities do not match the reviewed batch")
    groups = [v for group in GROUPS.values() for v in group]
    require(len(set(groups + list(EXACT))) == len(groups) + len(EXACT) == len(batch),
            "Duplicate or missing disposition")
    require(set(groups) | set(EXACT) == {r[0] for r in batch}, "Disposition coverage changed")
    remote_rows = evidence["additional_remote_versions"]
    remote = {r["version"]: r for r in remote_rows}
    require(len(remote_rows) == len(remote) == 13, "Historical inventory changed")
    require(evidence["remote_count"] - evidence["canonical_ledger_count"] == len(remote),
            "Historical inventory count mismatch")
    for row in rows:
        version = row["local_version"]
        if version in EXACT:
            rv = EXACT[version]
            require(row["remote_versions"] == [rv], "Exact match identity changed")
            require(row["disposition"] == "do_not_replay", "Proven match cannot be replayed")
            require(row["recorded_sql_evidence"] == "exact_after_outer_whitespace_trim",
                    "Exact SQL evidence missing")
            require(remote[rv]["name"] == row["name"] and
                    remote[rv]["disposition"] == "matched_reviewed_source",
                    "Remote mapping mismatch")
        else:
            require(row["remote_versions"] == [] and
                    row["recorded_sql_evidence"] == "not_established" and
                    row["disposition"] == "review_schema_and_dependencies_before_classification",
                    "Unproven migration must remain pending review")
    require({v for v,r in remote.items() if r["disposition"] == "matched_reviewed_source"} ==
            set(EXACT.values()), "Unexpected exact remote match")
    require(remote.get("20261226032452", {}).get("disposition") ==
            "verified_targeted_catalogue_acl", "Targeted ACL evidence lost")
    require(sum(r["disposition"] == "historical_source_review_required" for r in remote_rows) == 6,
            "Historical review scope changed")


def self_test(evidence, batch):
    mutations = [
        lambda e: e.update(mode="deployment_manifest"),
        lambda e: e["reviewed_batch"].pop(),
        lambda e: e["reviewed_batch"][0].update(disposition="apply"),
        lambda e: e["reviewed_batch"][0].update(remote_versions=["20261108225700"]),
        lambda e: e["reviewed_batch"][1].update(disposition="do_not_replay"),
        lambda e: e["reviewed_batch"][1].update(git_blob_sha1="0" * 40),
        lambda e: e["additional_remote_versions"].pop(),
        lambda e: e.update(remote_count=198),
    ]
    for mutate in mutations:
        modified = copy.deepcopy(evidence)
        mutate(modified)
        try:
            validate(modified, batch)
        except (ValueError, KeyError):
            continue
        raise AssertionError("Invalid reconciliation evidence accepted")
    print(f"OK: {len(mutations)} negative evidence tests")


if __name__ == "__main__":
    batch = [tuple(line.split()) for line in
             (SUPABASE / "production-reviewed-migration-batch.txt").read_text().splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    evidence = json.loads((SUPABASE / "production-migration-reconciliation-evidence.json").read_text())
    validate(evidence, batch)
    for version, name, expected in batch:
        content = (SUPABASE / "migrations" / f"{version}_{name}.sql").read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        require(blob == expected, "Reviewed migration source changed")
    self_test(evidence, batch)
    print("OK: 19 reviewed identities; 6 exact no-replay, 1 equivalence review, 12 pending changes")
    print("Evidence only: no deployment authorized, canonical ledger unchanged.")
