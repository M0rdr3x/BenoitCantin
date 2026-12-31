#!/usr/bin/env python3
"""Fail-closed, read-only Netlify staging identity check before any deploy.

No API response, identifier or credential is emitted to logs.
Official API: GET https://api.netlify.com/api/v1/sites/{site_id}.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from unittest.mock import MagicMock, patch

MAX_BYTES = 1024 * 1024


class IdentityError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward the bearer token to another endpoint.
        return None


def verify_identity(site_id: str, expected_name: str, token: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9-]{1,128}", site_id):
        raise IdentityError("Identifiant Netlify absent ou invalide.")
    if not re.fullmatch(r"[a-z0-9-]{1,63}", expected_name):
        raise IdentityError("Nom canonique Netlify absent ou invalide.")
    if not token or any(c.isspace() for c in token):
        raise IdentityError("Jeton Netlify absent ou invalide.")
    request = Request(
        "https://api.netlify.com/api/v1/sites/" + site_id,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        method="GET",
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=12) as response:
            if response.status != 200:
                raise IdentityError("Réponse API Netlify non valide.")
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise IdentityError("Réponse API Netlify trop volumineuse.")
        data = json.loads(raw)
    except (URLError, OSError, ValueError) as exc:
        # No exception details: they could disclose a secret or API payload.
        raise IdentityError("Impossible de confirmer l’identité Netlify.") from None
    if not isinstance(data, dict) or data.get("id") != site_id or data.get("name") != expected_name:
        raise IdentityError("Projet Netlify différent de la cible attendue.")


def self_test() -> None:
    site = "00000000-0000-4000-8000-000000000001"
    token = "fixture-token"
    name = "fixture-site"
    valid = {"id": site, "name": name}
    with patch(__name__ + ".build_opener") as opener:
        response = MagicMock(status=200)
        opener.return_value.open.return_value.__enter__.return_value = response
        response.read.return_value = json.dumps(valid).encode()
        verify_identity(site, name, token)
        request = opener.return_value.open.call_args.args[0]
        assert request.get_method() == "GET"
        assert request.full_url == "https://api.netlify.com/api/v1/sites/" + site
        assert request.get_header("Authorization") == "Bearer " + token
        assert isinstance(opener.call_args.args[0], NoRedirect)
        assert NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid") is None

        def reject(payload, expected_status=200):
            response.status = expected_status
            response.read.return_value = payload
            try:
                verify_identity(site, name, token)
            except IdentityError:
                return
            raise AssertionError("Réponse invalide acceptée.")

        reject(json.dumps({"id": "other", "name": name}).encode())
        reject(json.dumps({"id": site, "name": "other"}).encode())
        reject(b"{}")
        reject(b"[]")
        reject(b"not JSON")
        reject(b"x" * (MAX_BYTES + 1))
        reject(json.dumps(valid).encode(), 403)
        opener.return_value.open.side_effect = URLError("fixture")
        try:
            verify_identity(site, name, token)
        except IdentityError:
            pass
        else:
            raise AssertionError("Erreur réseau acceptée.")

        opener.reset_mock()
        for args in (("", name, token), ("../sites", name, token),
                     (site, "", token), (site, name, ""), (site, name, "bad token")):
            try:
                verify_identity(*args)
            except IdentityError:
                pass
            else:
                raise AssertionError("Entrée invalide acceptée.")
        opener.assert_not_called()

    workflow = (Path(__file__).resolve().parents[1] /
                ".github/workflows/deploy-netlify-staging.yml").read_text("utf-8")
    guard = "run: python3 scripts/validate_netlify_staging_identity.py"
    assert workflow.count(guard) == 1
    assert workflow.index(guard) < workflow.index("netlify-cli@")
    assert workflow.index(guard) > workflow.index("Verrouiller ref, SHA et site")
    print("OK: identité exacte, refus des redirections et erreurs, garde avant envoi.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    try:
        verify_identity(os.environ.get("NETLIFY_SITE_ID", ""),
                        os.environ.get("EXPECTED_SITE_NAME", ""),
                        os.environ.get("NETLIFY_AUTH_TOKEN", ""))
    except IdentityError as exc:
        print("ECHEC : " + str(exc))
        return 1
    print("OK : identité du projet Netlify confirmée avant envoi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
