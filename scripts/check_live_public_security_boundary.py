#!/usr/bin/env python3
"""Contrôle en lecture seule des fichiers techniques et documentaires sur le domaine public.

N'inspecte aucun compte, n'envoie pas de formulaire, ne télécharge pas le corps
des réponses : uniquement les codes HTTP et le type MIME des PDF publics
sur des chemins fixes approuvés.
"""
from __future__ import annotations

import argparse
from email.message import Message
from unittest.mock import patch
import urllib.error
import urllib.request

BASE = "https://www.benoitcantin.com"
TIMEOUT_SECONDS = 8

# Des chemins techniques ou retirés, JAMAIS approuvés à la publication actuelle.
FORBIDDEN = (
    "/supabase/config.toml",
    "/scripts/build_netlify_public.py",
    "/tests/e2e/test_public_site.py",
    "/mobile-native/App.tsx",
    "/docs/README.md",
    "/.github/workflows/deploy-github-pages-isolated.yml",
    "/netlify.toml",
    "/package.json",
    "/.git/config",
    "/.env",
    "/projets/projet-nova/official/versions/V316/README.md",
    "/projets/sinjira/codex/livre-i-delivery-contract.json",
    # Ancienne édition retirée : ne jamais la réintroduire dans la publication.
    "/projets/sinjira/documents/SINJIRA_Livre_01_La_Cendre_du_Jugement_DEMO.pdf",
)
EXPECTED_PUBLIC = (
    "/",
    "/.well-known/security.txt",
    "/projets/projet-nova/",
    "/projets/sinjira/",
    # Seuls les deux questionnaires explicitement autorisés sont attendus ici.
    "/projets/sinjira/documents/Questionnaire_Registre_des_Consciences_Fans.pdf",
    "/projets/sinjira/documents/Questionnaire_SINJIRA_Registre_des_Consciences.pdf",
)
ALLOWED_DENIALS = frozenset((403, 404, 410))
EXPECTED_PDF = tuple(path for path in EXPECTED_PUBLIC if path.endswith('.pdf'))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Ne jamais suivre une redirection vers un hôte tiers ni masquer un 302."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def http_observation(path: str) -> tuple[int, bool]:
    # Aucune URL dynamique : le moniteur ne sert pas de scanner générique.
    assert path in FORBIDDEN or path in EXPECTED_PUBLIC
    request = urllib.request.Request(
        BASE + path,
        method="GET",
        headers={
            "User-Agent": "BenoitCantin-PublicSecurityBoundary/1.0",
            "Accept": "*/*",
            "Cache-Control": "no-cache",
        },
    )
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            # A 200 HTML (soft error) does not establish PDF availability.
            # Never read or log response bodies or raw header values.
            is_pdf = path in EXPECTED_PDF and valid_pdf_header(response.headers)
            return response.status, is_pdf
    except urllib.error.HTTPError as error:
        # Les 403/404/410 sont le résultat attendu. Ne jamais lire leur corps.
        try:
            return error.code, False
        finally:
            error.close()


def valid_pdf_header(headers) -> bool:
    values = headers.get_all("Content-Type", [])
    return len(values) == 1 and values[0].split(";", 1)[0].strip().lower() == "application/pdf"


def validate_pdf_observations(statuses: dict[str, int], pdf_types: dict[str, bool]) -> list[str]:
    return [
        f"TYPE PDF NON CONFIRME : {path}"
        for path in EXPECTED_PDF
        if statuses.get(path) == 200 and pdf_types.get(path) is not True
    ]


def validate_statuses(statuses: dict[str, int]) -> list[str]:
    errors: list[str] = []
    for path in FORBIDDEN:
        status = statuses.get(path)
        if status not in ALLOWED_DENIALS:
            # 200 : publication confirmée. 3xx, 5xx ou None : résultat à revoir.
            errors.append(f"CHEMIN INTERDIT NON CONFINE : {path}, HTTP {status}")
    for path in EXPECTED_PUBLIC:
        status = statuses.get(path)
        if status != 200:
            errors.append(f"ROUTE PUBLIQUE INDISPONIBLE : {path}, HTTP {status}")
    return errors


def self_test() -> None:
    assert BASE == "https://www.benoitcantin.com"
    assert len(FORBIDDEN) >= 13
    assert len(EXPECTED_PUBLIC) >= 6
    assert "/projets/sinjira/documents/SINJIRA_Livre_01_La_Cendre_du_Jugement_DEMO.pdf" in FORBIDDEN
    assert all(path in EXPECTED_PUBLIC for path in (
        "/projets/sinjira/documents/Questionnaire_Registre_des_Consciences_Fans.pdf",
        "/projets/sinjira/documents/Questionnaire_SINJIRA_Registre_des_Consciences.pdf",
    ))
    assert len(set(FORBIDDEN + EXPECTED_PUBLIC)) == len(FORBIDDEN + EXPECTED_PUBLIC)
    for path in FORBIDDEN + EXPECTED_PUBLIC:
        assert path.startswith("/") and not path.startswith("//")
        assert "?" not in path and "#" not in path and "\\" not in path
        assert ".." not in path and "%" not in path

    safe = {path: 404 for path in FORBIDDEN}
    safe.update({path: 200 for path in EXPECTED_PUBLIC})
    assert not validate_statuses(safe)
    # Mutation de CHAQUE sentinelle, y compris les documents.
    for path in FORBIDDEN:
        for status in (403, 404, 410):
            attempt = {**safe, path: status}
            assert not validate_statuses(attempt)
        for status in (200, 206, 301, 302, 307, 308, 429, 500, None):
            attempt = {**safe, path: status}
            assert any(path in error for error in validate_statuses(attempt)), (
                f"Exposition {status} non détectée: {path}"
            )
        assert validate_statuses({key: value for key, value in safe.items() if key != path})
    for path in EXPECTED_PUBLIC:
        for status in (206, 301, 302, 403, 404, 410, 429, 500, None):
            attempt = {**safe, path: status}
            assert any(path in error for error in validate_statuses(attempt)), (
                f"Panne publique {status} non détectée: {path}"
            )
        assert validate_statuses({key: value for key, value in safe.items() if key != path})
    assert len(EXPECTED_PDF) == 2
    pdf_types = {path: True for path in EXPECTED_PDF}
    assert not validate_pdf_observations(safe, pdf_types)
    for path in EXPECTED_PDF:
        for value in (False, None):
            assert any(path in error for error in validate_pdf_observations(
                safe, {**pdf_types, path: value}))
        assert validate_pdf_observations(
            safe, {key: value for key, value in pdf_types.items() if key != path})
    for values, expected in (
        (["application/pdf"], True),
        (["Application/PDF; charset=binary"], True),
        (["text/html"], False),
        (["application/octet-stream"], False),
        (["application/pdf", "application/pdf"], False),
        (["application/pdf, text/html"], False),
        ([], False),
    ):
        headers = Message()
        for value in values:
            headers["Content-Type"] = value
        assert valid_pdf_header(headers) is expected
        # Synthetic response: the real path must not invoke read().
        with patch("urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.headers = headers
            response.read.side_effect = AssertionError("lecture du corps interdite")
            assert http_observation(EXPECTED_PDF[0]) == (200, expected)
            response.read.assert_not_called()
    assert not NoRedirect().redirect_request(None, None, 301, "", {}, "https://evil.example/")
    print(f"OK frontière publique : {len(FORBIDDEN)} chemins interdits, "
          f"{len(EXPECTED_PUBLIC)} routes publiques, refus des redirects et mutations HTTP.")


def check_live() -> int:
    statuses: dict[str, int] = {}
    pdf_types: dict[str, bool] = {}
    for path in FORBIDDEN + EXPECTED_PUBLIC:
        try:
            statuses[path], pdf_types[path] = http_observation(path)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            # Indisponibilité ≠ absence de fuite : échouer sans exposer
            # l'exception réseau (proxy / en-têtes / autres détails).
            print(f"INDETERMINE: {path} ({type(exc).__name__})")
            return 1
        print(f"HTTP {statuses[path]} {path}")
    errors = validate_statuses(statuses) + validate_pdf_observations(statuses, pdf_types)
    for error in errors:
        print(error)
    if errors:
        return 1
    print(f"OK : {len(FORBIDDEN)} routes interdites inaccessibles; "
          f"{len(EXPECTED_PUBLIC)} routes publiques disponibles, "
          f"{len(EXPECTED_PDF)} types MIME PDF confirmés.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--self-test", action="store_true")
    modes.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    return check_live()


if __name__ == "__main__":
    raise SystemExit(main())
