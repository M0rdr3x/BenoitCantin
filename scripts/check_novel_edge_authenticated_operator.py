#!/usr/bin/env python3
"""Operator-only authenticated V4 qualification; never logs credentials or response values."""
import argparse
import base64
import getpass
import json
import re
import sys
import time
import warnings
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlsplit

from check_novel_edge_live_denials import ENDPOINT, MAX_BODY, NoRedirect
from check_novel_catalog_live_acl import CONFIG, public_key, check_projections

NOVEL = "la-cendre-du-jugement"
ORIGIN = "https://gpvivleexywljowcqkru.supabase.co"
FORBIDDEN = {"url", "signedurl", "signed_url", "private_storage_path",
             "private_storage_bucket", "file_sha256", "access_token", "refresh_token"}


def require(condition):
    if not condition:
        raise ValueError("Contract not met")


def token_subject(token):
    # Local format/role sanity check only. Signature is checked by the real gateway.
    require(len(token) <= 16384 and re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token))
    part = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    require(isinstance(claims, dict) and claims.get("role") == "authenticated")
    require(claims.get("iss") == ORIGIN + "/auth/v1")
    require(isinstance(claims.get("exp"), (int, float)) and claims["exp"] > time.time() + 60)
    require(isinstance(claims.get("sub"), str) and bool(claims["sub"]))
    return claims["sub"]


def inspect_denial(value):
    if isinstance(value, dict):
        for key, item in value.items():
            require(key.lower() not in FORBIDDEN)
            inspect_denial(item)
    elif isinstance(value, list):
        for item in value:
            inspect_denial(item)


def validate(status, headers, body, expected):
    require(status == expected and len(body) <= MAX_BODY)
    require("application/json" in headers.get("Content-Type", "").lower())
    require("no-store" in headers.get("Cache-Control", "").lower())
    require(headers.get("Referrer-Policy") == "no-referrer")
    obj = json.loads(body)
    require(isinstance(obj, dict))
    if expected != 200:
        require(obj.get("ok") is False)
        inspect_denial(obj)
        return
    # An authorized test can create a short-lived link; never print or follow it.
    require(obj.get("ok") is True and obj.get("protected") is True and obj.get("expires_in") == 600)
    require(isinstance(obj.get("novel"), dict) and obj["novel"].get("slug") == NOVEL)
    url = obj.get("url")
    require(isinstance(url, str))
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.netloc == urlsplit(ORIGIN).netloc)
    require(parsed.path.startswith("/storage/v1/object/sign/") and not parsed.fragment)
    require(bool(parse_qs(parsed.query).get("token", [""])[0]))
    require(not any(k in obj["novel"] for k in ("private_storage_path", "private_storage_bucket")))


def request(label, token, body, expected):
    req = urllib.request.Request(ENDPOINT, data=body, method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
    # No proxy inherited from environment; no redirects; default TLS validation.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    except (urllib.error.URLError, TimeoutError):
        raise ValueError("Network unavailable") from None
    with response:
        # Never read unexpected success or error bodies.
        require(response.getcode() == expected)
        validate(response.getcode(), response.headers, response.read(MAX_BODY + 1), expected)
    print(f"OK: {label}: HTTP {expected}")


def self_test():
    headers = {"Content-Type":"application/json", "Cache-Control":"private, no-store",
               "Referrer-Policy":"no-referrer"}
    validate(403, headers, b'{"ok":false,"error":"fixture"}', 403)
    success = {"ok":True,"protected":True,"expires_in":600,"novel":{"slug":NOVEL},
               "url":ORIGIN+"/storage/v1/object/sign/fixture?token=fixture"}
    validate(200, headers, json.dumps(success).encode(), 200)
    cases = [
        (200, headers, b'{}', 403),
        (403, {}, b'{"ok":false}', 403),
        (403, headers, b'{"ok":false,"nested":{"url":"fixture"}}', 403),
        (403, headers, b'{"ok":true}', 403),
        (403, headers, b'[' , 403),
        (403, headers, b' ' * (MAX_BODY+1), 403),
        (200, headers, json.dumps({**success,"expires_in":601}).encode(), 200),
        (200, headers, json.dumps({**success,"url":"https://example.invalid/fixture?token=fixture"}).encode(), 200),
        (200, headers, json.dumps({**success,"url":ORIGIN+"/storage/v1/object/public/fixture"}).encode(), 200),
        (200, headers, json.dumps({**success,"url":ORIGIN+"/storage/v1/object/sign/fixture"}).encode(), 200),
    ]
    for case in cases:
        try:
            validate(*case)
        except ValueError:
            continue
        raise AssertionError("Unsafe fixture accepted")
    print("OK: ten negative authenticated-contract tests")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-denied", action="store_true",
                        help="dedicated authenticated reader with no entitlement")
    parser.add_argument("--live-authorized", action="store_true",
                        help="also create a private 600-second signed URL; never print or open it")
    args = parser.parse_args()
    self_test()
    if not (args.live_denied or args.live_authorized):
        return
    require(args.live_denied and sys.stdin.isatty() and sys.stderr.isatty())
    warnings.simplefilter('error', getpass.GetPassWarning)
    print("Use only dedicated test accounts, never an owner, admin or service-role token.")
    if input("Confirm denied test account has no reading entitlement (type CONFIRM): ") != "CONFIRM":
        raise ValueError("Not confirmed")
    denied = getpass.getpass("Denied test account access token: ")
    denied_id = token_subject(denied)
    request("authenticated malformed body", denied, b'{', 400)
    request("authenticated oversized body", denied, b'x' * 2049, 413)
    request("authenticated unknown novel", denied, b'{"slug":"fixture-unpublished-smoke"}', 404)
    request("authenticated reader without entitlement", denied,
            json.dumps({"slug":NOVEL}).encode(), 403)
    # The real Edge denials above establish that this session reached the
    # authenticated handler. Reuse it only for fixed zero-row GET projections.
    print("Authenticated catalogue: five read-only projections, no rows requested")
    check_projections(public_key(CONFIG.read_text(encoding="utf-8")), token=denied)
    if args.live_authorized:
        if input("Confirm one private signed link may be created, not opened (type CONFIRM): ") != "CONFIRM":
            raise ValueError("Not confirmed")
        allowed = getpass.getpass("Authorized dedicated reader access token: ")
        require(token_subject(allowed) != denied_id)
        request("authenticated reader with entitlement", allowed,
                json.dumps({"slug":NOVEL}).encode(), 200)
        check_projections(public_key(CONFIG.read_text(encoding="utf-8")), token=allowed)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, EOFError, KeyboardInterrupt, RecursionError, getpass.GetPassWarning):
        # Never print exceptions that could include response data or a credential.
        raise SystemExit("FAIL: qualification incomplete; no response values or credentials logged") from None
