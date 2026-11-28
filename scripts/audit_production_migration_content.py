#!/usr/bin/env python3
"""Offline, read-only proof of exact recorded migration text; no deployment authority."""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from audit_production_migration_history import ROOT, validate, unique_object, reject_constant, manifest

MAX_EXPORT = 64 * 1024 * 1024
MAX_FILE = 2 * 1024 * 1024


def parse_export(raw):
    rows = json.loads(raw.decode("utf-8", errors="strict"),
                      object_pairs_hook=unique_object, parse_constant=reject_constant)
    if not isinstance(rows, list) or not rows or len(rows) > 10000:
        raise ValueError("invalid export")
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"version", "name", "statements"}:
            raise ValueError("invalid row")
        statements = row["statements"]
        if statements is not None and (not isinstance(statements, list)
                or any(not isinstance(s, str) for s in statements)):
            raise ValueError("invalid statements")
    validate([{"version": row["version"], "name": row["name"]} for row in rows])
    return rows


def read_limited(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("file too large")
    return raw


def reviewed_files(batch_path, directory):
    expected = manifest(batch_path, True)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid directory")
    result = {}
    for line in batch_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        version, name, blob = line.split()
        raw = read_limited(directory / f"{version}_{name}.sql", MAX_FILE)
        actual = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
        if actual != blob:
            raise ValueError("reviewed blob mismatch")
        result[version] = (name, raw.decode("utf-8", errors="strict"))
    if set(result) != set(expected):
        raise ValueError("incomplete batch")
    return result


def classify(reviewed, remote, baseline):
    remote_meta = validate([{"version": r["version"], "name": r["name"]} for r in remote])
    if not baseline or not reviewed or set(baseline) & set(reviewed) or min(reviewed) <= max(baseline):
        raise ValueError("manifest overlap")
    if len({name for name, _ in reviewed.values()}) != len(reviewed) or any(not sql.strip() for _, sql in reviewed.values()):
        raise ValueError("ambiguous or empty reviewed migration")
    by_name = {}
    by_version = {r["version"]: r for r in remote}
    for row in remote:
        by_name.setdefault(row["name"], []).append(row)
    counts = dict(exact_same_version=0, exact_other_version=0, absent_by_name_and_version=0,
                  version_conflict=0, ambiguous_name=0, text_mismatch=0,
                  unavailable_statement_text=0)
    matched_remote = set()
    for version, (name, sql) in reviewed.items():
        matches = by_name.get(name, [])
        if version in by_version and by_version[version]["name"] != name:
            status = "version_conflict"
        elif len(matches) > 1:
            status = "ambiguous_name"
        elif not matches:
            status = "absent_by_name_and_version"
        else:
            row = matches[0]
            if row["version"] in baseline:
                status = "version_conflict"
            elif not row["statements"] or len(row["statements"]) != 1:
                status = "unavailable_statement_text"
            elif row["statements"][0] != sql:
                status = "text_mismatch"
            else:
                status = "exact_same_version" if row["version"] == version else "exact_other_version"
                matched_remote.add(row["version"])
        counts[status] += 1
    return dict(**counts, reviewed_count=len(reviewed), remote_count=len(remote),
                baseline_missing=sum(v not in remote_meta for v in baseline),
                baseline_name_mismatch=sum(v in remote_meta and remote_meta[v] != n for v,n in baseline.items()),
                additional_remote_unmatched=len(set(remote_meta) - set(baseline) - matched_remote),
                deployment_authorized=False, live_schema_verified=False)


def self_test():
    base = {"20260101000000": "base"}
    v, other, conflict = "20260201000000", "20260301000000", "20260401000000"
    name, sql = "reviewed", "select 1;\n"
    reviewed = {v: (name, sql)}
    row = lambda version, n=name, statements=[sql]: dict(version=version, name=n, statements=statements)
    baseline_row = row(next(iter(base)), "base", None)
    cases = [
        ("exact_same_version", [row(v)]),
        ("exact_other_version", [row(other)]),
        ("absent_by_name_and_version", []),
        ("version_conflict", [row(v,"wrong"),row(other)]),
        ("ambiguous_name", [row(v),row(other)]),
        ("text_mismatch", [row(other,statements=["select 2;"])]),
        ("text_mismatch", [row(other,statements=["select 1;"])]),
        ("unavailable_statement_text", [row(other,statements=None)]),
        ("unavailable_statement_text", [row(other,statements=[])]),
        ("unavailable_statement_text", [row(other,statements=["select 1;","select 2;"])]),
    ]
    for key, rows in cases:
        report = classify(reviewed, [baseline_row] + rows, base)
        assert report[key] == 1 and report["deployment_authorized"] is False
        assert all(type(x) in (int, bool) for x in report.values())
    assert classify(reviewed,[baseline_row,row(other),row(conflict,"unrelated")],base)["additional_remote_unmatched"] == 1
    assert classify(reviewed,[row(other)],base)["baseline_missing"] == 1
    assert classify(reviewed,[row(next(iter(base)),"wrong"),row(other)],base)["baseline_name_mismatch"] == 1
    for invalid_review in ({v:(name,sql),other:(name,sql)}, {v:(name," ")}, {}):
        try:
            classify(invalid_review,[baseline_row,row(v)],base)
        except ValueError:
            pass
        else:
            raise AssertionError("ambiguous reviewed batch accepted")
    assert parse_export(json.dumps([row(v)]).encode()) == [row(v)]
    for raw in (b'[]', b'null', b'[{"version":"20260201000000","name":"x","statements":false}]',
                b'[{"version":"20260201000000","name":"x","name":"y","statements":[]}]',
                b'[{"version":"20260201000000","name":"x","statements":[NaN]}]',
                json.dumps([row(v),row(v)]).encode()):
        try:
            parse_export(raw)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid export accepted")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        raw = sql.encode()
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        batch = root / "batch.txt"
        batch.write_text(f"{v} {name} {blob}\n",encoding="utf-8")
        file = root / f"{v}_{name}.sql"
        file.write_bytes(raw)
        assert reviewed_files(batch,root) == reviewed
        file.write_bytes(b"select 2;\n")
        try:
            reviewed_files(batch,root)
        except ValueError:
            pass
        else:
            raise AssertionError("unreviewed blob accepted")
    print("OK: exact recorded SQL proof; aggregate-only output; no deployment authorization")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote-export",type=Path)
    parser.add_argument("--self-test",action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.remote_export:
        parser.error("--remote-export required")
    try:
        # Refuse repository-local exports, including paths through symlinked parents.
        if args.remote_export.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("private export must remain outside repository")
        remote = parse_export(read_limited(args.remote_export,MAX_EXPORT))
        reviewed = reviewed_files(ROOT/"supabase/production-reviewed-migration-batch.txt",ROOT/"supabase/migrations")
        baseline = manifest(ROOT/"supabase/production-migration-ledger.txt")
        report = classify(reviewed,remote,baseline)
    except (OSError, ValueError, UnicodeError, RecursionError):
        print("REFUS: export or reviewed manifest invalid",file=sys.stderr)
        return 2
    print(json.dumps(report,indent=2))
    # This is evidence for review, never a green light for a migration push.
    return 1


if __name__ == "__main__":
    sys.exit(main())
