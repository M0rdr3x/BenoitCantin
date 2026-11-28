#!/usr/bin/env python3
"""Fixed read-only Management API query; no raw responses or credentials logged."""
import argparse
import json
import os
import ssl
import sys
import urllib.request
from pathlib import Path

from audit_remote_edge_inventory import NoRedirect, PROJECT
from audit_production_migration_history import unique_object, reject_constant
from validate_production_security_postconditions import verify, MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "supabase/security-audits/production_security_postconditions.sql"
URL = f"https://api.supabase.com/v1/projects/{PROJECT}/database/query/read-only"


def parse_response(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized response")
    rows = json.loads(raw.decode("utf-8", errors="strict"),
                      object_pairs_hook=unique_object, parse_constant=reject_constant)
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict) or set(rows[0]) != {"security_postconditions"}:
        raise ValueError("unexpected response")
    return verify(json.dumps(rows[0]["security_postconditions"], allow_nan=False).encode("utf-8"))


def request_for(token, project, sql):
    if project != PROJECT or not token or any(ord(c) <= 32 or ord(c) >= 127 for c in token):
        raise ValueError("invalid credentials or target")
    return urllib.request.Request(URL, method="POST",
        data=json.dumps({"query": sql}).encode("utf-8"),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"})


def fetch():
    request = request_for(os.environ.get("SUPABASE_ACCESS_TOKEN", ""),
                          os.environ.get("PROJECT_ID"), SQL.read_text(encoding="utf-8"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                         urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(request, timeout=30) as response:
        if response.status != 201 or response.headers.get_content_type() != "application/json":
            raise ValueError("unexpected response status")
        return parse_response(response.read(MAX_BYTES + 1))


def self_test():
    from validate_production_security_postconditions import EXACT
    good = {**EXACT, "public_tables": 136, "private_tables": 15}
    encode = lambda row: json.dumps(row).encode("utf-8")
    wrap = lambda row: [{"security_postconditions": row}]
    assert parse_response(encode(wrap(good)))
    assert not parse_response(encode(wrap({**good, "anon_maintain": 52})))
    for raw in (encode([]), encode(wrap(good)*2), encode(good),
                encode([{"security_postconditions": good, "extra": 0}]),
                encode(wrap({**good, "bound_rpc_count": True})),
                b'[{"security_postconditions":{},"security_postconditions":{}}]',
                b'\xff', b' '*(MAX_BYTES+1)):
        try:
            parse_response(raw)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid API response accepted")
    req = request_for("synthetic-test-token", PROJECT, "select 1")
    assert req.full_url == URL and req.get_method() == "POST"
    assert json.loads(req.data) == {"query": "select 1"}
    assert req.get_header("Authorization") == "Bearer synthetic-test-token"
    for token, project in (("", PROJECT), ("bad\nvalue", PROJECT), ("synthetic", "other-project")):
        try:
            request_for(token, project, "select 1")
        except ValueError:
            pass
        else:
            raise AssertionError("invalid request accepted")
    print("OK: read-only API request boundary and strict response contract; no network")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    try:
        ok = fetch()
    except (OSError, ValueError, RecursionError, UnicodeError):
        print("REFUS: preuve distante indisponible ou invalide", file=sys.stderr)
        return 2
    if not ok:
        print("REFUS: postconditions SQL distantes non conformes", file=sys.stderr)
        return 1
    print("OK: postconditions SQL prioritaires vérifiées en lecture seule")
    return 0


if __name__ == "__main__":
    sys.exit(main())
