#!/usr/bin/env python3
"""Minimal real gateway denial probe. No account, credentials, or real novel slug."""
import json
import urllib.error
import urllib.request

ENDPOINT = "https://gpvivleexywljowcqkru.supabase.co/functions/v1/get-novel-file-url"
BODY = b'{"slug":"fixture-unpublished-smoke"}'
MAX_BODY = 4096


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_denial(status, content_type, body):
    if status != 401:
        raise ValueError("Expected HTTP 401")
    if len(body) > MAX_BODY or "application/json" not in content_type.lower():
        raise ValueError("Unexpected denial response format")
    obj = json.loads(body)
    if not isinstance(obj, dict) or obj.get("ok") is True:
        raise ValueError("Unexpected denial payload")
    # Inspect only structure, never print response values.
    def check(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.lower() in {"url", "signedurl", "signed_url", "private_storage_path",
                                   "private_storage_bucket", "file_sha256"}:
                    raise ValueError("Unexpected sensitive response field")
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)
    check(obj)


def probe(label, headers):
    req = urllib.request.Request(ENDPOINT, data=BODY, method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    opener = urllib.request.build_opener(NoRedirect())
    try:
        response = opener.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    except (urllib.error.URLError, TimeoutError):
        raise SystemExit(f"FAIL: {label}: network unavailable") from None
    with response:
        status = response.getcode()
        # Never read success or redirect bodies, even on an unexpected status.
        if status != 401:
            raise SystemExit(f"FAIL: {label}: HTTP {status}, expected 401")
        try:
            verify_denial(status, response.headers.get("Content-Type", ""),
                          response.read(MAX_BODY + 1))
        except (ValueError, UnicodeError, RecursionError):
            raise SystemExit(f"FAIL: {label}: invalid denial contract") from None
    print(f"OK: {label}: HTTP 401, no sensitive response fields")


def self_test():
    verify_denial(401, "application/json", b'{"message":"denied"}')
    for args in [
        (200, "application/json", b'{}'),
        (302, "application/json", b'{}'),
        (503, "application/json", b'{}'),
        (401, "text/html", b'{}'),
        (401, "application/json", b'{"ok":true}'),
        (401, "application/json", b'{"nested":{"signed_url":"fixture"}}'),
        (401, "application/json", b'{"url":null}'),
        (401, "application/json", b'['),
        (401, "application/json", b' ' * (MAX_BODY + 1)),
    ]:
        try:
            verify_denial(*args)
        except ValueError:
            continue
        raise AssertionError("Unsafe response accepted")
    print("OK: nine negative denial-contract tests")


if __name__ == "__main__":
    import sys
    self_test()
    if sys.argv[1:] == ["--live"]:
        probe("missing authorization", {})
        probe("invalid authorization", {"Authorization": "Bearer fixture"})
    elif sys.argv[1:]:
        raise SystemExit("Use --live or no arguments")
