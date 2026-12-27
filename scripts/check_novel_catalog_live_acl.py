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


def probe(label, projection, key, allowed, *, token=None):
    require(projection in (",".join(PUBLIC), *PRIVATE, "*"))
    headers = {"apikey": key, "Accept": "application/json"}
    if token is not None:
        require(isinstance(token, str) and len(token) <= 16384 and
                re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token))
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        ENDPOINT + "?" + urlencode({"select": projection, "limit": 0}),
        headers=headers, method="GET")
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


def check_projections(key, *, token=None):
    probe("18 public catalogue columns, zero rows", ",".join(PUBLIC), key, True, token=token)
    for column in PRIVATE:
        probe("private column refused: " + column, column, key, False, token=token)
    probe("wildcard refused", "*", key, False, token=token)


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

    # No network in these fixtures. Assert the exact request shape and that a
    # surprising private success is rejected before reading its response.
    from unittest.mock import patch, MagicMock
    from urllib.parse import parse_qs, urlsplit
    for token in (None, "fixture.header.signature"):
        with patch.object(urllib.request, "build_opener") as build:
            response = MagicMock()
            response.getcode.return_value = 200
            response.read.return_value = b"[]"
            response.__enter__.return_value = response
            opener = build.return_value
            opener.open.return_value = response
            probe("synthetic public projection", ",".join(PUBLIC), "fixture", True, token=token)
            req = opener.open.call_args.args[0]
            parsed = urlsplit(req.full_url)
            require(parsed.scheme + "://" + parsed.netloc + parsed.path == ENDPOINT)
            require(req.get_method() == "GET")
            require(parse_qs(parsed.query) == {"select": [",".join(PUBLIC)], "limit": ["0"]})
            require(req.get_header("Apikey") == "fixture")
            require(req.get_header("Authorization") == (None if token is None else "Bearer " + token))
            response.read.reset_mock()
            try:
                probe("synthetic unexpected private success", PRIVATE[0], "fixture", False, token=token)
            except ValueError:
                pass
            else:
                raise AssertionError("Unexpected private success accepted")
            response.read.assert_not_called()
    print("OK: anonymous and authenticated request isolation fixtures")


if __name__ == "__main__":
    try:
        self_test()
        if sys.argv[1:] == ["--live"]:
            key = public_key(CONFIG.read_text(encoding="utf-8"))
            check_projections(key)
        elif sys.argv[1:]:
            raise ValueError("Invalid arguments")
    except (ValueError, OSError, TypeError, RecursionError):
        raise SystemExit("FAIL: Data API ACL qualification incomplete; no response values logged") from None
