#!/usr/bin/env python3
"""Read-only production Data API ACL contract; no user sessions or row contents."""
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

from check_novel_edge_live_denials import NoRedirect, MAX_BODY

ORIGIN = "https://gpvivleexywljowcqkru.supabase.co"
ENDPOINT = ORIGIN + "/rest/v1/sinjira_novels"
PUBLIC = ("id", "slug", "title", "subtitle", "description", "status", "cover_url",
          "public_path", "demo_path", "comments_enabled", "sort_order", "created_at",
          "updated_at", "product_id", "page_count", "file_version", "file_size_bytes", "file_ready")
PRIVATE = ("private_storage_bucket", "private_storage_path", "file_sha256")
CONFIG = Path(__file__).resolve().parents[1] / "assets/js/sinjira-supabase-config.js"


def require(condition):
    if not condition:
        raise ValueError("Catalogue ACL contract not met")


def public_key(source):
    urls = re.findall(r"supabaseUrl:\s*'([^']+)'", source)
    keys = re.findall(r"supabasePublishableKey:\s*'([^']+)'", source)
    require(urls == [ORIGIN] and len(keys) == 1)
    # Reject legacy JWTs, server keys and placeholders; no key is printed.
    require(re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]{20,}", keys[0]))
    return keys[0]


def verify_denied(status, headers, body):
    require(status in (401, 403))
    require(len(body) <= MAX_BODY and "application/json" in headers.get("Content-Type", "").lower())
    result = json.loads(body)
    # A broken gateway/schema is not evidence of SQL permission denial.
    require(isinstance(result, dict) and result.get("code") == "42501")


def probe(label, projection, key, allowed):
    require(projection in (",".join(PUBLIC), *PRIVATE, "*"))
    req = urllib.request.Request(
        ENDPOINT + "?" + urlencode({"select": projection, "limit": 0}),
        headers={"apikey": key, "Accept": "application/json"}, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    except (urllib.error.URLError, TimeoutError):
        raise ValueError("Network unavailable") from None
    with response:
        status = response.getcode()
        if allowed:
            require(status == 200)
            require(response.read(MAX_BODY + 1) == b"[]")
        else:
            # Never read an unexpected successful response or follow redirects.
            require(status in (401, 403))
            verify_denied(status, response.headers, response.read(MAX_BODY + 1))
    print(f"OK: {label}: HTTP {status}")


def self_test():
    headers = {"Content-Type": "application/json"}
    for status in (401, 403):
        verify_denied(status, headers, b'{"code":"42501"}')
    cases = [
        (200, headers, b'{"code":"42501"}'),
        (302, headers, b'{"code":"42501"}'),
        (503, headers, b'{"code":"42501"}'),
        (403, headers, b'{"code":"PGRST204"}'),
        (401, headers, b'{"message":"invalid key"}'),
        (403, {}, b'{"code":"42501"}'),
        (403, headers, b' ' * (MAX_BODY + 1)),
        (403, headers, b'['),
    ]
    for case in cases:
        try:
            verify_denied(*case)
        except ValueError:
            continue
        raise AssertionError("Unsafe denial accepted")
    print("OK: eight negative Data API denial tests")


if __name__ == "__main__":
    try:
        self_test()
        if sys.argv[1:] == ["--live"]:
            key = public_key(CONFIG.read_text(encoding="utf-8"))
            probe("18 public catalogue columns, zero rows", ",".join(PUBLIC), key, True)
            for column in PRIVATE:
                probe("private column refused: " + column, column, key, False)
            probe("wildcard refused", "*", key, False)
        elif sys.argv[1:]:
            raise ValueError("Invalid arguments")
    except (ValueError, OSError, TypeError, RecursionError):
        raise SystemExit("FAIL: Data API ACL qualification incomplete; no response values logged") from None
