#!/usr/bin/env python3
"""Fail-closed validation of aggregate SQL catalog postconditions; no network."""
import argparse
import json
import sys

from audit_production_migration_history import unique_object, reject_constant

MAX_BYTES = 16384
EXACT = {
    "rls_disabled": 0, "anon_maintain": 0, "auth_maintain": 0,
    "browser_default_maintain": 0, "vault_binding_column": 1,
    "bound_rpc_count": 6, "bound_rpc_invalid": 0, "legacy_rpc_invalid": 0,
    "private_helper_invalid": 0, "security_migration_count": 2,
}
KEYS = set(EXACT) | {"public_tables", "private_tables"}


def verify(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized report")
    report = json.loads(raw.decode("utf-8", errors="strict"),
                        object_pairs_hook=unique_object, parse_constant=reject_constant)
    if (not isinstance(report, dict) or set(report) != KEYS
            or any(type(v) is not int or not 0 <= v <= 1000000 for v in report.values())):
        raise ValueError("malformed report")
    return (all(report[k] == v for k, v in EXACT.items())
            and report["public_tables"] > 0 and report["private_tables"] > 0)


def self_test():
    good = {**EXACT, "public_tables": 136, "private_tables": 15}
    encode = lambda x: json.dumps(x).encode("utf-8")
    assert verify(encode(good))
    for key in KEYS:
        bad = {**good, key: 0 if good[key] else 1}
        assert not verify(encode(bad)), key
    for bad in ({**good, "bound_rpc_count": True},
                {**good, "bound_rpc_count": "6"},
                {**good, "rls_disabled": -1},
                {**good, "unreviewed": 0},
                {k:v for k,v in good.items() if k != "legacy_rpc_invalid"},
                [], None):
        try:
            verify(encode(bad))
        except ValueError:
            pass
        else:
            raise AssertionError("malformed report accepted")
    for raw in (b'{"rls_disabled":0,"rls_disabled":0}', b'NaN', b'\xff', b' '*(MAX_BYTES+1)):
        try:
            verify(raw)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid input accepted")
    print("OK: 12 nonconforming states, 11 malformed reports and positive fixture")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    try:
        passed = verify(sys.stdin.buffer.read(MAX_BYTES + 1))
    except (ValueError, UnicodeError, RecursionError, OSError):
        print("REFUS: rapport de postconditions invalide", file=sys.stderr)
        return 2
    if not passed:
        print("REFUS: postconditions de sécurité non conformes", file=sys.stderr)
        return 1
    print("OK: postconditions SQL prioritaires conformes; aucune autorisation de déploiement")
    return 0


if __name__ == "__main__":
    sys.exit(main())
