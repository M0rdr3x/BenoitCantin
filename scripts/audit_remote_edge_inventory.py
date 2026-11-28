#!/usr/bin/env python3
"""Read-only Edge inventory audit; never log remote records or credentials."""
import argparse
import json
import os
import re
import ssl
import sys
import tomllib
import urllib.request
from pathlib import Path

from validate_edge_function_inventory import CANONICAL, RETIRED
from audit_production_migration_history import unique_object, reject_constant

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "gpvivleexywljowcqkru"
MAX_BYTES = 2 * 1024 * 1024
SLUG = re.compile(r"[a-z][a-z0-9-]{0,127}")
# Provider bundle fingerprints observed during read-only review on 2026-11-28.
# A change requires renewed source review; this is not independent bundle hashing.
RETIRED_PINS = {
    "admin-reader": (4, "7f74fc0121c9a8dea793dcd2ac27fefcff5061bce031bc4130bfc7a4274c5471"),
    "generate-sinjira-character": (3, "9f2acd69e6fbe7d63437803942367be7252007b2e21e7fa9fce6a38de49ee014"),
    "admin-literary": (4, "fdd79959be50a3fea2af86550d7f9424a1e02c15ddc5043b2583aeac38527505"),
    "validate-phone-v22": (3, "7a471a39e84468ea8ea8ddce66995e3b2d4c15759ec7fc034431103220a626b5"),
    "guardian-create-youth-v22": (3, "ea17bae658380c7361fb7957719cad23da1a29c14b9c3692cd2366ca0793e155"),
    "create-youth-account": (3, "f3e829ad502478eaeec629d88f2135258b9a03ed9c7eeb87e319552cd11a2b70"),
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def expected_flags():
    config = tomllib.loads((ROOT / "supabase/config.toml").read_text(encoding="utf-8"))
    settings = config.get("functions")
    if not isinstance(settings, dict) or set(settings) != CANONICAL:
        raise ValueError("invalid local inventory")
    result = {}
    for slug, row in settings.items():
        if not isinstance(row, dict) or type(row.get("verify_jwt")) is not bool:
            raise ValueError("invalid local JWT flag")
        result[slug] = row["verify_jwt"]
    return result


def parse_inventory(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized inventory")
    rows = json.loads(raw.decode("utf-8", errors="strict"),
                      object_pairs_hook=unique_object, parse_constant=reject_constant)
    if not isinstance(rows, list) or not rows or len(rows) > 1000:
        raise ValueError("invalid inventory")
    result = {}
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid row")
        slug, name, ident = row.get("slug"), row.get("name"), row.get("id")
        status, version, jwt = row.get("status"), row.get("version"), row.get("verify_jwt")
        if (not isinstance(slug, str) or not SLUG.fullmatch(slug)
                or not isinstance(name, str) or name != slug
                or not isinstance(ident, str) or not ident or len(ident) > 128
                or ident in ids or slug in result
                or status not in ("ACTIVE", "REMOVED", "THROTTLED")
                or type(version) is not int or not 1 <= version <= 9007199254740991
                or type(jwt) is not bool):
            raise ValueError("invalid or ambiguous row")
        digest = row.get("ezbr_sha256")
        if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("invalid bundle fingerprint")
        ids.add(ident)
        result[slug] = (status, jwt, version, digest)
    return result


def compare(expected, retired, remote, retired_pins=RETIRED_PINS):
    if set(retired_pins) != retired:
        raise ValueError("retired review inventory mismatch")
    retired_drift = sum(remote[s] != ("ACTIVE", True, *retired_pins[s])
                        for s in retired & remote.keys())
    missing = set(expected) - set(remote)
    unexpected = set(remote) - set(expected) - retired
    inactive = sum(remote[s][0] != "ACTIVE" for s in expected.keys() & remote.keys())
    jwt_mismatch = sum(remote[s][1] is not expected[s] for s in expected.keys() & remote.keys())
    return dict(expected=len(expected), remote=len(remote),
                missing=len(missing), unexpected=len(unexpected), inactive=inactive,
                jwt_mismatch=jwt_mismatch, retired_present=len(retired & remote.keys()),
                retired_drift=retired_drift,
                inventory_verified=not (missing or unexpected or inactive or jwt_mismatch or retired_drift),
                deployed_code_verified=False)


def fetch_inventory():
    token = os.environ.get("SUPABASE_ACCESS_TOKEN", "")
    if not token or os.environ.get("PROJECT_ID") != PROJECT:
        raise ValueError("missing credentials or unexpected project")
    request = urllib.request.Request(
        f"https://api.supabase.com/v1/projects/{PROJECT}/functions",
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        method="GET",
    )
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(request, timeout=15) as response:
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError("unexpected response")
        return parse_inventory(response.read(MAX_BYTES + 1))


def self_test():
    row = lambda slug, **kw: dict(id="id-"+slug, slug=slug, name=slug,
                                  status="ACTIVE", version=1, verify_jwt=True, **kw)
    a, b, old = row("alpha"), row("beta"), row("retired")
    expected = {"alpha": True, "beta": False}
    b["verify_jwt"] = False
    old["ezbr_sha256"] = "a" * 64
    check = lambda rows: compare(expected, {"retired"}, parse_inventory(json.dumps(rows).encode()),
                                 {"retired": (1, "a" * 64)})
    assert check([a,b])["inventory_verified"]
    assert check([a,b,old])["retired_present"] == 1 and check([a,b,old])["inventory_verified"]
    assert not check([a,b])["deployed_code_verified"]
    for change in ({"verify_jwt": False}, {"status": "THROTTLED"}, {"version": 2},
                   {"ezbr_sha256": "b" * 64}, {"ezbr_sha256": None}):
        report = check([a,b,{**old, **change}])
        assert report["retired_drift"] == 1 and not report["inventory_verified"]
    for rows, key in (
        ([row("alpha-extra"),b], "missing"),
        ([a,b,row("extra")], "unexpected"),
        ([a,{**b,"status":"THROTTLED"}], "inactive"),
        ([a,{**b,"status":"REMOVED"}], "inactive"),
        ([a,{**b,"verify_jwt":True}], "jwt_mismatch"),
    ):
        report = check(rows)
        assert report[key] == 1 and report["inventory_verified"] is False
    invalid = [
        [], {}, [a,a], [a,{**b,"id":a["id"]}], [{**a,"name":"alpha-extra"}],
        [{**a,"verify_jwt":"true"}], [{**a,"verify_jwt":None}],
        [{k:v for k,v in a.items() if k!="verify_jwt"}],
        [{**a,"ezbr_sha256":"bad"}], [{**a,"version":True}], [{**a,"version":0}], [{**a,"status":"unknown"}],
        [{**a,"slug":"alpha\n"}], [None], [a]*1001,
    ]
    for raw in [json.dumps(x).encode() for x in invalid] + [
        b'[{ "slug":"alpha","slug":"beta"}]', b'[\xff]', b'NaN', b' '*(MAX_BYTES+1),
    ]:
        try:
            parse_inventory(raw)
        except (ValueError, UnicodeError):
            pass
        else:
            raise AssertionError("invalid inventory accepted")
    assert len(expected_flags()) == len(CANONICAL)
    print("OK: strict Edge inventory, exact slugs, JWT flags and aggregate-only results")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    try:
        report = compare(expected_flags(), RETIRED, fetch_inventory())
    except (OSError, ValueError, UnicodeError, RecursionError):
        print("REFUS: inventaire Edge inaccessible ou invalide", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["inventory_verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
