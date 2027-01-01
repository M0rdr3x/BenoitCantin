#!/usr/bin/env python3
"""Observe the public portals directly, without credentials or publication."""
from __future__ import annotations

import argparse
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from unittest.mock import MagicMock

from validate_web_release_http import (
    TechnicalStatusRedirectHandler, read_response_body, validate_home,
    validate_portal_page, validate_release_headers, validate_release_metadata,
    validate_netlify_hosting_headers, RELEASE_METADATA_PATH,
)

ORIGIN = "https://www.benoitcantin.com"
PORTALS = ("/", "/projets/sinjira/", "/projets/jeux/", "/projets/serveurs-jeux/")
PATHS = (*PORTALS, RELEASE_METADATA_PATH)


def observe(opener, path):
    if path not in PATHS:
        raise ValueError("Chemin hors liste publique.")
    request = Request(ORIGIN + path, headers={
        "User-Agent": "BenoitCantin-A1-public-observation/1.0",
        "Accept": "application/json" if path == RELEASE_METADATA_PATH else "text/html",
        "Cache-Control": "no-cache",
    })
    try:
        with opener.open(request, timeout=12) as response:
            status = response.status
            if status != 200:
                return status, {}, ""
            return status, response.headers, read_response_body(response)
    except HTTPError as error:
        try:
            return error.code, {}, ""
        finally:
            error.close()


def assess(path, status, headers, body):
    # Output only fixed diagnostic labels; no body, URL fragments or raw headers.
    if status != 200:
        return False, f"HTTP {status}; 200 direct requis"
    mime = headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if path == RELEASE_METADATA_PATH:
        if mime != "application/json":
            return False, "MIME JSON absent"
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            return False, "JSON invalide"
        sha = data.get("source_sha") if isinstance(data, dict) else None
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
            return False, "SHA public absent ou invalide"
        if validate_release_headers(headers) or validate_release_metadata(body, "production", sha):
            return False, "Contrat du marqueur de production non conforme"
        return True, "SHA observé=" + sha
    if mime != "text/html":
        return False, "MIME HTML absent"
    if path == "/":
        if validate_home(body):
            return False, "Accueil des trois portails non conforme"
        signature = "Netlify observé" if not validate_netlify_hosting_headers(headers) else "Netlify non confirmé"
        return True, "Accueil conforme; " + signature
    if validate_portal_page(path, headers, body):
        return False, "Contenu ou canonique du portail non conforme"
    return True, "Contenu et canonique conformes"


def live():
    opener = build_opener(TechnicalStatusRedirectHandler())
    failed = False
    for path in PATHS:
        try:
            ok, message = assess(path, *observe(opener, path))
        except (URLError, OSError, TimeoutError, ValueError, RecursionError):
            ok, message = False, "Observation réseau ou format impossible"
        print(f"{path}: {'PASS' if ok else 'ECHEC'} — {message}")
        failed |= not ok
    print("Observation seule : aucun déploiement, aucune validation du SHA attendu, aucune preuve des en-têtes privés.")
    return int(failed)


def self_test():
    sha = "a" * 40
    headers = {"Content-Type": "application/json", "Cache-Control": "no-store",
               "X-Robots-Tag": "noindex, nofollow, noarchive"}
    valid = json.dumps({"schema_version": 1, "source_sha": sha, "context": "production"})
    assert assess(RELEASE_METADATA_PATH, 200, headers, valid) == (True, "SHA observé=" + sha)
    for body in ("{}", "[]", "secret fixture", valid.replace("production", "preview"),
                 valid.replace(sha, "invalid")):
        assert not assess(RELEASE_METADATA_PATH, 200, headers, body)[0]
    assert not assess(RELEASE_METADATA_PATH, 200, {}, valid)[0]
    for path in PATHS:
        for status in (301, 302, 403, 404, 500):
            assert not assess(path, status, {}, "")[0]
    for path in PORTALS:
        assert not assess(path, 200, {"Content-Type": "text/html"}, "<html>OK</html>")[0]
    opener = MagicMock()
    fp = MagicMock()
    fp.read.side_effect = AssertionError("Error body must not be read")
    opener.open.side_effect = HTTPError(ORIGIN + "/", 302, "fixture", {}, fp)
    assert observe(opener, "/") == (302, {}, "")
    fp.read.assert_not_called()
    fp.close.assert_called_once()
    try:
        observe(opener, "/compte/")
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown path accepted")
    print("OK observation publique : fixtures, refus de redirection, SHA, MIME et erreurs sans corps.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        raise SystemExit(live())
