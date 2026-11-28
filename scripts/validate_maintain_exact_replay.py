#!/usr/bin/env python3
"""Verify the pgTAP replay byte-for-byte without reading production data."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase/migrations/20261127230813_sinjira_pg17_maintain_least_privilege.sql"
TEST = ROOT / "supabase/tests/postgres17_maintain_postcheck.test.sql"
START = b"-- BEGIN EXACT CANONICAL MAINTAIN REPLAY\n"
END = b"-- END EXACT CANONICAL MAINTAIN REPLAY\n"
EXPECTED_SHA256 = "9f77166a8e87388b2ec37595dbe25916f81ed7b58368608104f1bf26961f5821"


def valid(migration, test):
    if hashlib.sha256(migration).hexdigest() != EXPECTED_SHA256:
        return False
    if test.count(START) != 1 or test.count(END) != 1:
        return False
    before, replay = test.split(START)
    if END in before:
        return False
    replay, after = replay.split(END)
    return (replay == migration
            and before.startswith(b"begin;\n")
            and after.endswith(b"rollback;\n")
            and before.count(b"select plan(13);") == 1
            and b"select * from finish();" in after)


def main():
    migration = MIGRATION.read_bytes()
    test = TEST.read_bytes()
    if not valid(migration, test):
        raise SystemExit("REFUS: canonical migration or transactional replay differs")
    mutations = [
        (migration + b"\n", test),
        (migration, test.replace(START, b"", 1)),
        (migration, test.replace(END, b"", 1)),
        (migration, test.replace(START, START + START, 1)),
        (migration, test.replace(START + migration, START + b"-- altered\n" + migration, 1)),
        (migration, test.replace(START + migration + END, START + END, 1)),
        (migration, test.replace(b"rollback;\n", b"commit;\n", 1)),
        (migration, test.replace(b"select plan(13);", b"select plan(5);", 1)),
    ]
    for m, t in mutations:
        if valid(m, t):
            raise SystemExit("REFUS: replay mutation accepted")
    print("OK: canonical SHA-256, exact transactional replay, eight negative mutations")


if __name__ == "__main__":
    main()
