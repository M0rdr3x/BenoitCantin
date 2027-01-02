#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from io import BytesIO
from unittest.mock import MagicMock, patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html.parser import HTMLParser
import re
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

# Use the same strict private-header contract as the independent live monitor.
if __package__:
    from .validate_publication_live_boundary import PRIVATE_HEADER_ROUTES, validate_private_headers as validate_live_private_headers
else:
    from validate_publication_live_boundary import PRIVATE_HEADER_ROUTES, validate_private_headers as validate_live_private_headers

USER_AGENT = "SINJIRA-Web-Release-Smoke/1.0"
TIMEOUT_SECONDS = 12
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
OFFICIAL_PRODUCTION_HOSTS = {"www.benoitcantin.com", "benoitcantin.com"}
RELEASE_METADATA_PATH = "/.well-known/release.json"
SELF_TEST_RELEASE_SHA = "a" * 40

# Routes critiques vérifiées sur chaque preview et publication réelle :
# une page HTML 200 ne prouve pas à elle seule que le questionnaire fonctionne.
COMPASS_ASSET_PATHS = {
    "/projets/projet-nova/boussole-electorale.html": "compass-html",
    "/projets/projet-nova/assets/boussole-electorale.js": "javascript",
    "/projets/projet-nova/assets/boussole-electorale.css": "stylesheet",
    "/projets/projet-nova/data/boussole-electorale-v2.json": "questions",
    "/projets/projet-nova/data/boussole-partis-2026.json": "parties",
    "/projets/projet-nova/data/boussole-preuves-2026.json": "evidence",
    "/projets/projet-nova/data/boussole-sources-partis-2026.json": "sources",
}

PRIVATE_RUNTIME_PATHS = (
    "/compte/",
    "/admin/",
    "/app/",
    "/Admin/sinjira/",
    "/histoire-de-vie/remise.html",
)

# Chaque nouvelle destination doit servir son propre contenu, pas un faux 200.
PORTAL_PAGE_MARKERS = {
    "/projets/sinjira/": ('<h1>SINJIRA™</h1>',),
    "/projets/jeux/": ('data-project-portal="jeux"', '<h1>Jeux et créations ludiques</h1>'),
    "/projets/serveurs-jeux/": (
        'data-project-portal="serveurs-jeux"', '<h1>Serveurs de jeux</h1>',
        'data-server-state="pending"', 'Aucun serveur confirmé',
        'data-server-safety="v1"', 'formulaire personnel reste désactivé',
        'href="/projets/jeux/"', 'href="/contact.html"',
    ),
    "/projets/jeux/fracture-du-reseau-mere/": ('data-project-portal="jeux"', '<h1>Fracture du Réseau-Mère</h1>'),
    "/projets/jeux/fracture-du-reseau-mere/regles.html": ('data-project-portal="jeux"', '<h1>Règles complètes</h1>'),
    "/projets/jeux/fracture-du-reseau-mere/feuille-de-score.html": ('data-project-portal="jeux"', '<h1>Feuille de score interactive</h1>'),
    "/projets/jeux/fracture-du-reseau-mere/jouer.html": ('data-game-web-state="pending"', '<meta name="robots" content="noindex,follow">'),
    "/projets/jeux/reseau-mere-resistance/": ('data-project-portal="jeux"', '<h1>Réseau-Mère : Résistance</h1>'),
}

PUBLIC_PATHS = (
    "/",
    *PORTAL_PAGE_MARKERS,
    "/.well-known/security.txt",
    "/assistant.html",
    "/transparence-ia.html",
    "/projets/projet-nova/",
    *COMPASS_ASSET_PATHS,
    "/compte/",
    "/admin/",
    "/app/",
    "/Admin/sinjira/",
    "/histoire-de-vie/remise.html",
    "/robots.txt",
    "/sitemap.xml",
)

TECHNICAL_404_PATHS = (
    "/supabase/config.toml",
    "/scripts/build_netlify_public.py",
    "/docs/README.md",
    "/.github/workflows/validate-site.yml",
    "/tests/e2e/test_public_site.py",
    "/mobile-native/App.tsx",
    "/netlify.toml",
    "/.gitignore",
    "/projets/projet-nova/.gitignore",
    "/projets/projet-nova/.nojekyll",
    "/.env.production",
    "/assets/js/main.js.map",
    # Exemples vérifiés dans le dépôt. Ils ne doivent jamais être servis
    # même si une future modification affaiblit la liste positive du builder.
    "/projets/projet-nova/official/versions/V322/V322_CURRENT_STATE.json",
    "/projets/projet-nova/official/versions/V316/README.md",
    "/projets/projet-nova/data/modele_comptabilite.csv",
    "/projets/projet-nova/CNAME_APRES_NAMECHEAP.txt",
    "/assets/icons/README.md",
)
REQUIRED_ROBOTS_DISALLOWS = (
    "/app/",
    "/compte/",
    "/histoire-de-vie/",
    "/Admin/",
    "/admin/",
    "/supabase/",
    "/.github/",
    "/mobile-native/",
    "/tests/",
    "/docs/",
    "/scripts/",
)

EXPECTED_NAV_HREFS = (
    "/",
    "/projets/sinjira/",
    "/projets/jeux/",
    "/projets/serveurs-jeux/",
    "/a-propos.html",
    "/contact.html",
    "/compte/",
)

EXPECTED_HOME_PORTALS = (
    "/projets/sinjira/", "/projets/jeux/", "/projets/serveurs-jeux/",
)


class TechnicalStatusRedirectHandler(HTTPRedirectHandler):
    """Technical probes require a direct 404, never a redirected response."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class SameHostRedirectHandler(HTTPRedirectHandler):
    def __init__(self, allowed_host: str, allow_http: bool = False) -> None:
        super().__init__()
        self.allowed_host = allowed_host.lower()
        self.allow_http = allow_http

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        host = (parsed.hostname or "").lower()
        if host != self.allowed_host:
            raise HTTPError(newurl, code, "Redirection vers un autre hôte refusée", headers, fp)
        if parsed.scheme != "https" and not self.allow_http:
            raise HTTPError(newurl, code, "Redirection non HTTPS refusée", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_target_url(base_url: str, context: str) -> list[str]:
    errors: list[str] = []
    if len(base_url) > 2048:
        errors.append("URL de release invalide: longueur supérieure à 2048 caractères.")
    if any(ord(char) < 32 or ord(char) == 127 for char in base_url):
        errors.append("URL de release invalide: caractères de contrôle interdits.")
    if errors:
        return errors

    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    local = host in {"127.0.0.1", "localhost"}

    if parsed.username or parsed.password:
        errors.append("URL de release invalide: credentials interdits.")
    if not host:
        errors.append("URL de release invalide: hôte absent.")
    if parsed.scheme != "https" and not local:
        errors.append("URL de release invalide: HTTPS requis.")
    if parsed.port not in {None, 443} and not local:
        errors.append("URL de release invalide: port non standard interdit.")

    if parsed.path not in {"", "/"}:
        errors.append("URL de release invalide: fournir uniquement l’origine, sans sous-chemin.")
    if parsed.query:
        errors.append("URL de release invalide: query string interdite.")
    if parsed.fragment:
        errors.append("URL de release invalide: fragment interdit.")

    if context in {"preview", "production-candidate"} and not local:
        if not host.endswith(".netlify.app"):
            errors.append("Deploy Netlify invalide: hôte *.netlify.app requis.")
        else:
            netlify_label = host.removesuffix(".netlify.app")
            if "--" not in netlify_label:
                errors.append("Deploy Netlify invalide: permalink atomique requis (deploy-id--site.netlify.app).")
            else:
                deploy_id, site_name = netlify_label.split("--", 1)
                if not re.fullmatch(r"[0-9a-f]{12,64}", deploy_id):
                    errors.append("Deploy Netlify invalide: préfixe deploy-id hexadécimal requis; alias preview/branche refusé.")
                if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", site_name or ""):
                    errors.append("Deploy Netlify invalide: nom de site inattendu.")
    if context == "preview-vercel" and not local:
        if not host.endswith(".vercel.app") or host == "vercel.app":
            errors.append("Deploy Vercel invalide: hôte *.vercel.app requis.")
    if context == "production" and not local and host not in OFFICIAL_PRODUCTION_HOSTS:
        errors.append("Production invalide: domaine officiel benoîtcantin.com requis.")

    return errors


def netlify_deploy_identity(base_url: str) -> tuple[str, str]:
    host = (urlparse(base_url).hostname or "").lower()
    label = host.removesuffix(".netlify.app")
    deploy_id, site_name = label.split("--", 1)
    return deploy_id, site_name


def validate_netlify_pair(preview_url: str, production_url: str) -> list[str]:
    errors: list[str] = []
    preview_errors = validate_target_url(preview_url, "preview")
    production_errors = validate_target_url(production_url, "production-candidate")
    errors.extend(f"preview: {error}" for error in preview_errors)
    errors.extend(f"production-candidate: {error}" for error in production_errors)
    if errors:
        return errors

    preview_deploy, preview_site = netlify_deploy_identity(preview_url)
    production_deploy, production_site = netlify_deploy_identity(production_url)

    if preview_site != production_site:
        errors.append(
            "Gate pré-DNS: preview et production-candidate doivent appartenir au même site Netlify."
        )
    if preview_deploy == production_deploy:
        errors.append(
            "Gate pré-DNS: preview et production-candidate doivent utiliser deux deploy-id distincts."
        )
    return errors


def read_response_body(response: object) -> str:
    """Bound memory consumption even when Content-Length is missing or false."""
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise OSError("Réponse publique supérieure à la limite de 4 Mio.")
    return raw.decode("utf-8", errors="replace")


def request(base_url: str, path: str) -> tuple[int, object, str]:
    parsed_base = urlparse(base_url)
    host = (parsed_base.hostname or "").lower()
    local = host in {"127.0.0.1", "localhost"}
    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    req = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,*/*",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    technical = path in TECHNICAL_404_PATHS
    status_only = technical or path in PRIVATE_HEADER_ROUTES
    handler = (TechnicalStatusRedirectHandler() if status_only
               else SameHostRedirectHandler(host, allow_http=local))
    opener = build_opener(handler)
    try:
        with opener.open(req, timeout=TIMEOUT_SECONDS) as response:
            # A forbidden technical route is a status probe, not a download.
            # Do not consume error bodies or unexpectedly exposed source files.
            body = (read_response_body(response)
                    if not status_only and response.status == 200 else "")
            return response.status, response.headers, body
    except HTTPError as exc:
        try:
            return exc.code, exc.headers, ""
        finally:
            exc.close()


def parse_csp(value: str) -> dict[str, list[str]]:
    directives: dict[str, list[str]] = {}
    for raw in value.split(";"):
        tokens = raw.strip().split()
        if tokens:
            directives[tokens[0].lower()] = tokens[1:]
    return directives


GIFT_URL = "https://gpvivleexywljowcqkru.supabase.co/functions/v1/download-livre-i-cadeau"


class GiftHomeParser(HTMLParser):
    """Inspect native markup, not arbitrary matches in comments or scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.sections = 0
        self.release = False
        self.links = []
        self.invalid = False
        self.link_open = False
        self.link_text = []

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        if tag == "script" and "sinjira-nouvel-an-2027.js" in (attrs.get("src") or ""):
            self.invalid = True
        if attrs.get("id") == "sinjira-nouvel-an":
            self.sections += 1
            if tag != "section" or self.depth:
                self.invalid = True
            else:
                self.depth = 1
                self.release = attrs.get("data-ny-release") == "gift-v1"
                if len(attrs) != len(pairs):
                    self.invalid = True
        elif self.depth and tag == "section":
            self.depth += 1
        if not self.depth:
            return
        if ("ny-clock" in (attrs.get("class") or "").split() or
                "data-ny-status" in attrs or "data-ny" in attrs or
                tag in {"script", "form", "button", "iframe", "object", "embed", "template"} or
                "hidden" in attrs or "inert" in attrs or attrs.get("aria-hidden") == "true" and tag != "svg"):
            self.invalid = True
        if tag == "a":
            if self.link_open or len(attrs) != len(pairs):
                self.invalid = True
            self.links.append(("data-ny-download" in attrs, attrs.get("href"),
                               attrs.get("rel"), attrs.get("aria-disabled")))
            self.link_open = True

    def handle_data(self, data):
        if self.depth and self.link_open:
            self.link_text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.depth:
            self.link_open = False
        if tag == "section" and self.depth:
            self.depth -= 1


def validate_home_gift(body: str) -> list[str]:
    parser = GiftHomeParser()
    try:
        parser.feed(body)
        parser.close()
    except (ValueError, RecursionError):
        return ["Cadeau Livre I : HTML invalide."]
    if (parser.sections != 1 or not parser.release or parser.invalid or parser.depth or
            parser.link_open or parser.links != [(True, GIFT_URL, "noreferrer", None)] or
            "520 pages" not in " ".join(parser.link_text)):
        return ["Cadeau Livre I : bouton natif ou état de diffusion non conforme."]
    return []


def validate_home(body: str) -> list[str]:
    errors: list[str] = []
    nav = re.search(
        r'<nav[^>]+id=["\']navigation-principale["\'][^>]*>(.*?)</nav>',
        body,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not nav:
        return ["Navigation principale introuvable sur l’accueil."]

    nav_html = nav.group(1)
    hrefs = tuple(re.findall(r"""\bhref=["']([^"']+)["']""", nav_html, re.I))
    if hrefs != EXPECTED_NAV_HREFS:
        errors.append(f"Navigation principale non conforme: {hrefs!r}")
    if 'data-personal-portals="v1"' not in body:
        errors.append("Marqueur des trois portails absent de l’accueil.")
    cards = tuple(re.findall(r'class="home-project" href="([^"]+)"', body))
    if cards != EXPECTED_HOME_PORTALS:
        errors.append(f"Cartes des trois portails non conformes: {cards!r}")

    if "data-ai-transparency" not in body:
        errors.append("Bandeau Transparence IA absent de l’accueil.")
    if "/transparence-ia.html" not in body:
        errors.append("Lien Transparence IA absent de l’accueil.")
    errors.extend(validate_home_gift(body))
    return errors


def validate_portal_page(path: str, headers: object, body: str) -> list[str]:
    errors: list[str] = []
    content_type = headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if content_type != "text/html":
        errors.append(f"{path}: Content-Type HTML attendu.")
    canonical = f'<link rel="canonical" href="https://www.benoitcantin.com{path}">'
    if canonical not in body:
        errors.append(f"{path}: URL canonique attendue absente.")
    for marker in PORTAL_PAGE_MARKERS[path]:
        if marker not in body:
            errors.append(f"{path}: contenu attendu absent: {marker}")
    return errors


def validate_compass_asset(path: str, headers: object, body: str) -> list[str]:
    """Refuser une page d'erreur HTML renvoyée comme JS, CSS ou JSON.

    Le navigateur ne peut pas charger une boussole électorale dont une des
    données factuelles est absente ou servie avec un type inattendu.
    """
    kind = COMPASS_ASSET_PATHS.get(path)
    if kind is None:
        return [f"Boussole: route inconnue vérifiée: {path}"]
    get = getattr(headers, "get")
    content_type = str(get("Content-Type") or "").lower().split(";", 1)[0].strip()
    mime = {
        "compass-html": ("text/html",),
        "javascript": ("text/javascript", "application/javascript"),
        "stylesheet": ("text/css",),
        "questions": ("application/json",),
        "parties": ("application/json",),
        "evidence": ("application/json",),
        "sources": ("application/json",),
    }
    errors: list[str] = []
    if content_type not in mime[kind]:
        errors.append(f"{path}: Content-Type {content_type!r}, attendu {mime[kind]}.")
    if not body.strip():
        errors.append(f"{path}: corps public vide.")
        return errors
    if kind == "compass-html":
        for expected in (
            "Boussole électorale",
            "64 questions",
            "assets/boussole-electorale.js",
            "assets/boussole-electorale.css",
        ):
            if expected not in body:
                errors.append(f"{path}: questionnaire incomplet: {expected}")
    elif kind in {"questions", "parties", "evidence", "sources"}:
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return errors + [f"{path}: JSON invalide ou page HTML de substitution."]
        if not isinstance(data, dict):
            return errors + [f"{path}: objet JSON attendu."]
        if data.get("jurisdiction") != "Québec":
            errors.append(f"{path}: juridiction Québec manquante.")
        if kind == "questions":
            if data.get("locale") != "fr-CA":
                errors.append(f"{path}: locale fr-CA absente.")
            for field, amount in (("axes", 16), ("questions", 64)):
                val = data.get(field)
                if not isinstance(val, list) or len(val) != amount:
                    errors.append(f"{path}: {amount} éléments requis dans {field}.")
        elif kind in {"parties", "sources"}:
            val = data.get("parties")
            if not isinstance(val, list) or len(val) != 22:
                errors.append(f"{path}: 22 formations documentaires attendues.")
        elif kind == "evidence":
            for field, amount in (("questions", 64), ("partyIds", 22)):
                val = data.get(field)
                if not isinstance(val, list) or len(val) != amount:
                    errors.append(f"{path}: {amount} entrées attendues dans {field}.")
            records = data.get("evidenceRecords")
            if not isinstance(records, (list, dict)) or not records:
                errors.append(f"{path}: preuves documentaires absentes.")
    return errors


def validate_headers(headers: object, context: str) -> list[str]:
    errors: list[str] = []
    get = getattr(headers, "get")
    csp = str(get("Content-Security-Policy") or "")
    directives = parse_csp(csp)

    if "https://www.bubblav.com" in directives.get("script-src", []):
        errors.append("CSP réseau: BubblaV doit rester bloqué dans script-src.")
    if "https://www.bubblav.com" in directives.get("connect-src", []):
        errors.append("CSP réseau: BubblaV doit rester bloqué dans connect-src.")
    if "'self'" not in directives.get("frame-ancestors", []):
        errors.append("CSP réseau: frame-ancestors 'self' absent.")
    object_directives = [raw.strip().split() for raw in csp.split(";")
                         if raw.strip() and raw.strip().split()[0].lower() == "object-src"]
    if len(object_directives) != 1 or directives.get("object-src") != ["'none'"]:
        errors.append("CSP réseau: object-src 'none' unique obligatoire.")
    if "'self'" not in directives.get("base-uri", []):
        errors.append("CSP réseau: base-uri 'self' absent.")

    if "'self'" not in directives.get("default-src", []):
        errors.append("CSP réseau: default-src 'self' absent.")
    if "'self'" not in directives.get("script-src", []):
        errors.append("CSP réseau: script-src 'self' absent.")
    if "https://cdn.jsdelivr.net" not in directives.get("script-src", []):
        errors.append("CSP réseau: CDN JavaScript attendu absent de script-src.")
    if "'self'" not in directives.get("connect-src", []):
        errors.append("CSP réseau: connect-src 'self' absent.")
    for endpoint in (
        "https://gpvivleexywljowcqkru.supabase.co",
        "wss://gpvivleexywljowcqkru.supabase.co",
    ):
        if endpoint not in directives.get("connect-src", []):
            errors.append(f"CSP réseau: endpoint Supabase attendu absent: {endpoint}.")
    expected_frame_sources = ["'self'", "https://gpvivleexywljowcqkru.supabase.co",
                              "https://challenges.cloudflare.com"]
    if directives.get("frame-src", []) != expected_frame_sources:
        errors.append(
            "CSP réseau: frame-src doit autoriser uniquement self, Supabase officiel et Cloudflare Turnstile."
        )
    if "https://formspree.io" not in directives.get("form-action", []):
        errors.append("CSP réseau: Formspree attendu absent de form-action.")
    if "'self'" not in directives.get("form-action", []):
        errors.append("CSP réseau: form-action 'self' absent.")
    if "'self'" not in directives.get("img-src", []):
        errors.append("CSP réseau: img-src 'self' absent.")
    if "data:" not in directives.get("img-src", []):
        errors.append("CSP réseau: data: absent de img-src.")
    if "'self'" not in directives.get("style-src", []):
        errors.append("CSP réseau: style-src 'self' absent.")
    if "'self'" not in directives.get("worker-src", []):
        errors.append("CSP réseau: worker-src 'self' absent.")
    if "blob:" not in directives.get("worker-src", []):
        errors.append("CSP réseau: blob: absent de worker-src.")
    if "'self'" not in directives.get("font-src", []):
        errors.append("CSP réseau: font-src 'self' absent.")

    if str(get("X-Content-Type-Options") or "").lower() != "nosniff":
        errors.append("En-tête réseau X-Content-Type-Options=nosniff absent.")
    if str(get("X-Permitted-Cross-Domain-Policies") or "").lower() != "none":
        errors.append("En-tête réseau X-Permitted-Cross-Domain-Policies=none absent.")
    if str(get("Cross-Origin-Opener-Policy") or "").lower() != "same-origin-allow-popups":
        errors.append("En-tête réseau COOP same-origin-allow-popups absent.")
    if str(get("X-Frame-Options") or "").upper() != "SAMEORIGIN":
        errors.append("En-tête réseau X-Frame-Options=SAMEORIGIN absent.")
    if str(get("Referrer-Policy") or "").lower() != "strict-origin-when-cross-origin":
        errors.append("En-tête réseau Referrer-Policy strict-origin-when-cross-origin absent.")

    permissions = str(get("Permissions-Policy") or "").lower().replace(" ", "")
    for directive in ("camera=()", "microphone=()", "geolocation=()", "payment=()"):
        if directive not in permissions:
            errors.append(f"En-tête réseau Permissions-Policy sans {directive}.")

    hsts = str(get("Strict-Transport-Security") or "").lower()
    match = re.search(r"(?:^|;)\s*max-age=(\d+)", hsts)
    if not match or int(match.group(1)) < 31536000:
        errors.append("En-tête réseau HSTS max-age >= 31536000 absent.")

    robots = str(get("X-Robots-Tag") or "").lower()
    if context in {"preview", "preview-vercel"}:
        for token in ("noindex", "nofollow", "noarchive"):
            if token not in robots:
                errors.append(f"Deploy preview: X-Robots-Tag sans {token}.")
    elif "noindex" in robots:
        errors.append("Production: X-Robots-Tag noindex inattendu sur l’accueil.")

    return errors


def validate_netlify_hosting_headers(headers: object) -> list[str]:
    get = getattr(headers, "get")
    server = str(get("Server") or "").strip()
    nf_request = str(get("X-Nf-Request-Id") or "").strip()
    if nf_request or "netlify" in server.lower():
        return []
    if "github" in server.lower():
        return ["Hébergement production invalide: réponse GitHub Pages encore observée."]
    return ["Hébergement production invalide: signature Netlify absente (x-nf-request-id ou Server: Netlify requis)."]


def validate_official_apex_redirect_response(status: int, headers: object) -> list[str]:
    errors: list[str] = []
    if status not in {301, 308}:
        errors.append(f"Apex officiel: HTTP {status}, redirection permanente 301 ou 308 attendue.")
    get = getattr(headers, "get")
    location = str(get("Location") or "").strip()
    parsed = urlparse(location)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != "www.benoitcantin.com":
        errors.append("Apex officiel: redirection HTTPS vers www.benoitcantin.com requise.")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        errors.append("Apex officiel: redirection racine canonique sans query/fragment requise.")
    errors.extend(validate_netlify_hosting_headers(headers))
    return errors


def validate_private_headers(headers: object, path: str) -> list[str]:
    errors: list[str] = []
    get = getattr(headers, "get")

    cache_control = str(get("Cache-Control") or "").lower()
    if "no-store" not in cache_control:
        errors.append(f"{path}: Cache-Control no-store absent.")
    if str(get("Referrer-Policy") or "").lower() != "no-referrer":
        errors.append(f"{path}: Referrer-Policy no-referrer absent.")
    if str(get("Pragma") or "").lower() != "no-cache":
        errors.append(f"{path}: Pragma no-cache absent.")

    robots = str(get("X-Robots-Tag") or "").lower()
    for token in ("noindex", "nofollow", "noarchive"):
        if token not in robots:
            errors.append(f"{path}: X-Robots-Tag sans {token}.")

    return errors


def validate_release_headers(headers: object) -> list[str]:
    errors: list[str] = []
    get = getattr(headers, "get")
    cache_control = str(get("Cache-Control") or "").lower()
    if "no-store" not in cache_control:
        errors.append(f"{RELEASE_METADATA_PATH}: Cache-Control no-store absent.")
    robots = str(get("X-Robots-Tag") or "").lower()
    for token in ("noindex", "nofollow", "noarchive"):
        if token not in robots:
            errors.append(f"{RELEASE_METADATA_PATH}: X-Robots-Tag sans {token}.")
    return errors


def validate_release_metadata(body: str, context: str, expected_sha: str) -> list[str]:
    errors: list[str] = []
    normalized_sha = expected_sha.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{40}", normalized_sha):
        return ["SHA de release attendu invalide: 40 caractères hexadécimaux requis."]
    try:
        metadata = json.loads(body)
    except json.JSONDecodeError as exc:
        return [f"{RELEASE_METADATA_PATH}: JSON invalide: {exc}"]
    if not isinstance(metadata, dict):
        return [f"{RELEASE_METADATA_PATH}: objet JSON attendu."]
    if metadata.get("schema_version") != 1:
        errors.append(f"{RELEASE_METADATA_PATH}: schema_version=1 requis.")
    if str(metadata.get("source_sha") or "").lower() != normalized_sha:
        errors.append(f"{RELEASE_METADATA_PATH}: source_sha ne correspond pas au SHA attendu.")
    metadata_context = "preview" if context in {"preview", "preview-vercel"} else "production"
    if metadata.get("context") != metadata_context:
        errors.append(f"{RELEASE_METADATA_PATH}: contexte {metadata_context!r} attendu.")
    return errors


def validate_release(
    base_url: str,
    context: str,
    expected_sha: str | None = None,
    same_netlify_site_as: str | None = None,
    require_netlify: bool = False,
) -> list[str]:
    errors = validate_target_url(base_url, context)
    if expected_sha and not re.fullmatch(r"[0-9a-fA-F]{40}", expected_sha.strip()):
        errors.append("SHA de release attendu invalide: 40 caractères hexadécimaux requis.")
    if same_netlify_site_as:
        if context != "production-candidate":
            errors.append("--same-netlify-site-as est réservé au contexte production-candidate.")
        else:
            errors.extend(validate_netlify_pair(same_netlify_site_as, base_url))
    if require_netlify and context != "production":
        errors.append("--require-netlify est réservé au contexte production officielle.")
    if errors:
        return errors

    responses: dict[str, tuple[int, object, str]] = {}
    for path in dict.fromkeys((*PUBLIC_PATHS, *PRIVATE_HEADER_ROUTES)):
        try:
            responses[path] = request(base_url, path)
        except (URLError, OSError, TimeoutError) as exc:
            errors.append(f"{path}: requête impossible: {exc}")
            continue
        status, _, _ = responses[path]
        if status != 200:
            errors.append(f"{path}: HTTP {status}, 200 attendu.")

    for path in TECHNICAL_404_PATHS:
        try:
            status, _, _ = request(base_url, path)
        except (URLError, OSError, TimeoutError) as exc:
            errors.append(f"{path}: requête impossible: {exc}")
            continue
        if status != 404:
            errors.append(f"{path}: HTTP {status}, 404 attendu.")

    if expected_sha:
        try:
            release_status, release_headers, release_body = request(base_url, RELEASE_METADATA_PATH)
        except (URLError, OSError, TimeoutError) as exc:
            errors.append(f"{RELEASE_METADATA_PATH}: requête impossible: {exc}")
        else:
            if release_status != 200:
                errors.append(f"{RELEASE_METADATA_PATH}: HTTP {release_status}, 200 attendu.")
            else:
                errors.extend(validate_release_headers(release_headers))
                errors.extend(validate_release_metadata(release_body, context, expected_sha))

    home = responses.get("/")
    if home:
        _, headers, body = home
        errors.extend(validate_headers(headers, context))
        if require_netlify:
            errors.extend(validate_netlify_hosting_headers(headers))
        errors.extend(validate_home(body))

    for portal_path in PORTAL_PAGE_MARKERS:
        response = responses.get(portal_path)
        if response and response[0] == 200:
            errors.extend(validate_portal_page(portal_path, response[1], response[2]))

    for compass_path in COMPASS_ASSET_PATHS:
        compass_response = responses.get(compass_path)
        if compass_response and compass_response[0] == 200:
            errors.extend(validate_compass_asset(compass_path, compass_response[1], compass_response[2]))

    for private_path in PRIVATE_RUNTIME_PATHS:
        response = responses.get(private_path)
        if response:
            errors.extend(validate_private_headers(response[1], private_path))

    for private_path in PRIVATE_HEADER_ROUTES:
        response = responses.get(private_path)
        if response:
            errors.extend(f"{private_path}: {error}"
                          for error in validate_live_private_headers(response[0], response[1]))

    assistant = responses.get("/assistant.html")
    if assistant and "Assistant Nova" not in assistant[2]:
        errors.append("/assistant.html: contenu attendu absent.")

    transparency = responses.get("/transparence-ia.html")
    if transparency and "Transparence IA" not in transparency[2]:
        errors.append("/transparence-ia.html: contenu attendu absent.")

    robots = responses.get("/robots.txt")
    if robots:
        robots_body = robots[2]
        for route in REQUIRED_ROBOTS_DISALLOWS:
            if f"Disallow: {route}" not in robots_body:
                errors.append(f"/robots.txt: exclusion requise absente: {route}")

    security = responses.get("/.well-known/security.txt")
    if security:
        security_body = security[2]
        required_security_lines = (
            "Contact: https://www.benoitcantin.com/contact.html",
            "Canonical: https://www.benoitcantin.com/.well-known/security.txt",
            "Preferred-Languages: fr, en",
            "Expires:",
        )
        for expected_line in required_security_lines:
            if expected_line not in security_body:
                errors.append(
                    f"/.well-known/security.txt: champ canonique absent: {expected_line}"
                )

    return errors


class FixtureHandler(BaseHTTPRequestHandler):
    server_version = "SINJIRASmokeFixture/1.0"

    def do_GET(self) -> None:
        technical = self.path in TECHNICAL_404_PATHS
        private_runtime = self.path in PRIVATE_RUNTIME_PATHS or self.path in PRIVATE_HEADER_ROUTES
        release_metadata = self.path == RELEASE_METADATA_PATH
        self.send_response(404 if technical else 200)
        asset_kind = COMPASS_ASSET_PATHS.get(self.path)
        content_type = (
            "application/json" if asset_kind in {"questions", "parties", "evidence", "sources"}
            else "text/css" if asset_kind == "stylesheet"
            else "application/javascript" if asset_kind == "javascript"
            else "text/html; charset=utf-8"
        )
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.send_header("X-Permitted-Cross-Domain-Policies", "none")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
        self.send_header("X-Frame-Options", "DENY" if private_runtime else "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer" if private_runtime else "strict-origin-when-cross-origin")
        if private_runtime:
            self.send_header("Pragma", "no-cache")
        self.send_header(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "img-src 'self' data: https:; "
            "style-src 'self' 'unsafe-inline'; "
            + ("script-src 'self' https://cdn.jsdelivr.net; script-src-attr 'none'; "
               if private_runtime else "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; ")
            + 
            "worker-src 'self' blob:; "
            "font-src 'self'; "
            "connect-src 'self' https://gpvivleexywljowcqkru.supabase.co "
            "wss://gpvivleexywljowcqkru.supabase.co; "
            "frame-src 'self' https://gpvivleexywljowcqkru.supabase.co https://challenges.cloudflare.com; "
            "form-action 'self' https://formspree.io; "
            + ("frame-ancestors 'none'; object-src 'none'; base-uri 'self'; upgrade-insecure-requests"
               if private_runtime else "frame-ancestors 'self'; object-src 'none'; base-uri 'self'"),
        )
        if private_runtime or release_metadata:
            self.send_header("Cache-Control", "private, no-store, max-age=0" if private_runtime else "no-store")
        if getattr(self.server, "preview", False) or private_runtime or release_metadata:
            self.send_header("X-Robots-Tag", "noindex, nofollow, noarchive")
        self.end_headers()

        if technical:
            self.wfile.write(b"not found")
            return

        if self.path == "/":
            body = """<!doctype html><html><body>
<nav class="main-nav" id="navigation-principale">
<a href="/">Accueil</a><a href="/projets/sinjira/">SINJIRA</a>
<a href="/projets/jeux/">Jeux</a><a href="/projets/serveurs-jeux/">Serveurs de jeux</a>
<a href="/a-propos.html">A propos</a><a href="/contact.html">Contact</a>
<a href="/compte/">Compte</a></nav>
<section data-personal-portals="v1">
<a class="home-project" href="/projets/sinjira/">Romans</a>
<a class="home-project" href="/projets/jeux/">Jeux</a>
<a class="home-project" href="/projets/serveurs-jeux/">Serveurs</a>
</section>
<aside data-ai-transparency>Transparence IA <a href="/transparence-ia.html">Lire</a></aside>
<section id="sinjira-nouvel-an" data-ny-release="gift-v1"><a data-ny-download href="https://gpvivleexywljowcqkru.supabase.co/functions/v1/download-livre-i-cadeau" rel="noreferrer">Télécharger le PDF intégral — 520 pages</a></section>
</body></html>"""
        elif self.path in PORTAL_PAGE_MARKERS:
            body = (
                f'<html><head><link rel="canonical" href="https://www.benoitcantin.com{self.path}">'
                '</head><body>' + " ".join(PORTAL_PAGE_MARKERS[self.path]) + '</body></html>'
            )
        elif self.path in COMPASS_ASSET_PATHS:
            kind = COMPASS_ASSET_PATHS[self.path]
            if kind == "compass-html":
                body = (
                    "<html><title>Boussole électorale</title><body>64 questions"
                    "<link href='assets/boussole-electorale.css'>"
                    "<script src='assets/boussole-electorale.js'></script></body></html>"
                )
            elif kind == "javascript":
                body = "const compassReady = true;"
            elif kind == "stylesheet":
                body = ".compass{display:block}"
            else:
                data = {"jurisdiction": "Québec"}
                if kind == "questions":
                    data.update({"locale": "fr-CA", "axes": [{}] * 16, "questions": [{}] * 64})
                elif kind in {"parties", "sources"}:
                    data["parties"] = [{}] * 22
                else:
                    data.update({
                        "questions": [{}] * 64,
                        "partyIds": [f"p{i}" for i in range(22)],
                        "evidenceRecords": [{"source": "official"}],
                    })
                body = json.dumps(data, ensure_ascii=False)
        elif self.path == "/assistant.html":
            body = "<html><body>Assistant Nova</body></html>"
        elif self.path == "/transparence-ia.html":
            body = "<html><body>Transparence IA</body></html>"
        elif self.path == RELEASE_METADATA_PATH:
            body = json.dumps(
                {
                    "schema_version": 1,
                    "source_sha": SELF_TEST_RELEASE_SHA,
                    "context": "preview" if getattr(self.server, "preview", False) else "production",
                }
            )
        elif self.path == "/.well-known/security.txt":
            body = (
                "Contact: https://www.benoitcantin.com/contact.html\n"
                "Expires: 2027-09-27T23:59:59Z\n"
                "Preferred-Languages: fr, en\n"
                "Canonical: https://www.benoitcantin.com/.well-known/security.txt\n"
            )
        elif self.path == "/robots.txt":
            body = "User-agent: *\n" + "".join(
                f"Disallow: {route}\n" for route in REQUIRED_ROBOTS_DISALLOWS
            )
        else:
            body = "<html><body>OK</body></html>"
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, format: str, *args: object) -> None:
        return


def run_fixture(context: str) -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    server.preview = context in {"preview", "preview-vercel"}
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        errors = validate_release(
            base,
            context,
            expected_sha=SELF_TEST_RELEASE_SHA,
        )
        if errors:
            raise SystemExit("ERREUR auto-test smoke HTTP: " + " | ".join(errors))
        return base
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def self_test() -> None:
    run_fixture("preview")
    run_fixture("preview-vercel")
    run_fixture("production-candidate")
    run_fixture("production")

    gift = ('<section id="sinjira-nouvel-an" data-ny-release="gift-v1">'
            f'<a data-ny-download href="{GIFT_URL}" rel="noreferrer">'
            'Télécharger le PDF intégral — 520 pages</a></section>')
    if validate_home_gift(gift):
        raise SystemExit("ERREUR auto-test HTTP : cadeau valide refusé.")
    for mutant in (
        "", "<!--" + gift + "-->",
        gift.replace("gift-v1", "pending"),
        gift.replace(GIFT_URL, GIFT_URL + "?path=other.pdf"),
        gift.replace(GIFT_URL, "https://example.invalid/"),
        gift.replace(' rel="noreferrer"', ""),
        gift.replace("520 pages", "62 pages"),
        gift.replace("data-ny-download", "hidden data-ny-download"),
        gift.replace("data-ny-download", 'aria-disabled="true" data-ny-download'),
        gift.replace("data-ny-download", 'href="https://example.invalid/" data-ny-download'),
        gift.replace("</section>", '<div class="ny-clock"></div></section>'),
        gift.replace("</section>", '<a href="/other">Autre</a></section>'),
        gift + gift,
        gift + '<script src="/assets/js/sinjira-nouvel-an-2027.js?v=2"></script>',
    ):
        if not validate_home_gift(mutant):
            raise SystemExit("ERREUR auto-test HTTP : cadeau absent ou altéré accepté.")

    portal = "/projets/jeux/"
    if not validate_portal_page(portal, {"Content-Type": "text/html"}, "<html>OK</html>"):
        raise SystemExit("ERREUR auto-test HTTP : faux 200 du portail Jeux accepté.")
    if not validate_portal_page(portal, {"Content-Type": "application/json"},
                                " ".join(PORTAL_PAGE_MARKERS[portal])):
        raise SystemExit("ERREUR auto-test HTTP : portail non HTML accepté.")
    if not validate_home('<nav id="navigation-principale"><a href="/">Accueil</a></nav>'):
        raise SystemExit("ERREUR auto-test HTTP : ancienne navigation acceptée.")
    suspended = "/projets/jeux/fracture-du-reseau-mere/jouer.html"
    if not validate_portal_page(suspended, {"Content-Type": "text/html"},
                                f'<link rel="canonical" href="https://www.benoitcantin.com{suspended}">'):
        raise SystemExit("ERREUR auto-test HTTP : mode Web sans suspension accepté.")

    server_portal = "/projets/serveurs-jeux/"
    valid_server = (
        f'<link rel="canonical" href="https://www.benoitcantin.com{server_portal}">'
        + " ".join(PORTAL_PAGE_MARKERS[server_portal])
    )
    if validate_portal_page(server_portal, {"Content-Type": "text/html"}, valid_server):
        raise SystemExit("ERREUR auto-test HTTP : nouveau portail serveurs valide refusé.")
    for marker in ('data-server-state="pending"', 'data-server-safety="v1"',
                   'Aucun serveur confirmé', 'formulaire personnel reste désactivé'):
        if not validate_portal_page(server_portal, {"Content-Type": "text/html"},
                                    valid_server.replace(marker, "", 1)):
            raise SystemExit("ERREUR auto-test HTTP : portail serveurs incomplet accepté.")

    if read_response_body(BytesIO(b"fixture")) != "fixture":
        raise SystemExit("ERREUR auto-test HTTP : corps public valide refusé.")
    with patch(__name__ + ".MAX_RESPONSE_BYTES", 8):
        if read_response_body(BytesIO(b"12345678")) != "12345678":
            raise SystemExit("ERREUR auto-test HTTP : limite exacte refusée.")
        try:
            read_response_body(BytesIO(b"123456789"))
        except OSError:
            pass
        else:
            raise SystemExit("ERREUR auto-test HTTP : réponse trop volumineuse acceptée.")

    with patch(__name__ + ".build_opener") as opener:
        response = MagicMock(status=200, headers={})
        response.read.side_effect = AssertionError("Le corps technique ne doit jamais être lu.")
        opener.return_value.open.return_value.__enter__.return_value = response
        status, _, body = request("http://127.0.0.1:8000", TECHNICAL_404_PATHS[0])
        if status != 200 or body or response.read.called:
            raise SystemExit("ERREUR auto-test HTTP : route technique exposée téléchargée.")
        if not isinstance(opener.call_args.args[0], TechnicalStatusRedirectHandler):
            raise SystemExit("ERREUR auto-test HTTP : redirections techniques autorisées.")
        if TechnicalStatusRedirectHandler().redirect_request(
                None, None, 302, "fixture", {}, "http://127.0.0.1:8000/") is not None:
            raise SystemExit("ERREUR auto-test HTTP : redirection technique suivie.")
        for code in (301, 302, 404, 403, 500):
            fp = MagicMock()
            fp.read.side_effect = AssertionError("Le corps d'erreur ne doit jamais être lu.")
            opener.return_value.open.side_effect = HTTPError(
                "http://127.0.0.1:8000/", code, "fixture", {}, fp
            )
            status, _, body = request("http://127.0.0.1:8000", TECHNICAL_404_PATHS[0])
            if status != code or body or fp.read.called:
                raise SystemExit("ERREUR auto-test HTTP : corps d'erreur technique téléchargé.")
            fp.close.assert_called_once()

    with patch(__name__ + ".build_opener") as opener:
        response = MagicMock(status=200, headers={})
        response.read.side_effect = AssertionError("Le corps privé ne doit jamais être lu.")
        opener.return_value.open.return_value.__enter__.return_value = response
        for private_path in PRIVATE_HEADER_ROUTES:
            status, _, body = request("http://127.0.0.1:8000", private_path)
            if status != 200 or body or response.read.called:
                raise SystemExit("ERREUR auto-test HTTP : corps privé téléchargé.")
            if not isinstance(opener.call_args.args[0], TechnicalStatusRedirectHandler):
                raise SystemExit("ERREUR auto-test HTTP : redirection privée suivie.")
    from email.message import Message
    private = Message()
    for key, value in {
        "Cache-Control": "private, no-store, max-age=0",
        "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
        "Pragma": "no-cache", "X-Content-Type-Options": "nosniff",
        "Strict-Transport-Security": "max-age=31536000",
        "Content-Security-Policy": "script-src 'self'; script-src-attr 'none'; "
                                   "frame-ancestors 'none'; object-src 'none'; upgrade-insecure-requests",
    }.items():
        private[key] = value
    if validate_live_private_headers(200, private):
        raise SystemExit("ERREUR auto-test HTTP : contrat privé strict valide refusé.")
    for key in list(private.keys()):
        broken_private = Message()
        for name, value in private.items():
            if name != key:
                broken_private[name] = value
        if not validate_live_private_headers(200, broken_private):
            raise SystemExit("ERREUR auto-test HTTP : en-tête privé absent accepté.")
    private["X-Frame-Options"] = "SAMEORIGIN"
    if not validate_live_private_headers(200, private):
        raise SystemExit("ERREUR auto-test HTTP : en-tête privé dupliqué accepté.")
    if not validate_live_private_headers(302, private):
        raise SystemExit("ERREUR auto-test HTTP : redirection privée acceptée.")
    for policy in ("object-src 'self'", "object-src 'none'; object-src 'none'"):
        if not any("object-src" in error for error in validate_headers(
                {"Content-Security-Policy": policy}, "production")):
            raise SystemExit("ERREUR auto-test HTTP : object-src dangereux ou dupliqué accepté.")

    compass = "/projets/projet-nova/boussole-electorale.html"
    broken_compass = validate_compass_asset(
        compass, {"Content-Type": "text/html"}, "<html>OK</html>"
    )
    if not any("questionnaire incomplet" in issue for issue in broken_compass):
        raise SystemExit("ERREUR auto-test HTTP : disparition questionnaire non détectée.")
    js_path = "/projets/projet-nova/assets/boussole-electorale.js"
    broken_js = validate_compass_asset(
        js_path, {"Content-Type": "text/html"}, "<html>404</html>"
    )
    if not any("Content-Type" in issue for issue in broken_js):
        raise SystemExit("ERREUR auto-test HTTP : JS substitué par HTML non détecté.")
    json_path = "/projets/projet-nova/data/boussole-electorale-v2.json"
    broken_json = validate_compass_asset(
        json_path, {"Content-Type": "application/json"}, "<html>Erreur</html>"
    )
    if not any("JSON invalide" in issue for issue in broken_json):
        raise SystemExit("ERREUR auto-test HTTP : données JSON absentes non détectées.")
    wrong_count = validate_compass_asset(
        json_path, {"Content-Type": "application/json"},
        json.dumps({"jurisdiction": "Québec", "locale": "fr-CA", "axes": [{}] * 16,
                    "questions": [{}] * 63}, ensure_ascii=False),
    )
    if not any("64 éléments" in issue for issue in wrong_count):
        raise SystemExit("ERREUR auto-test HTTP : questionnaire tronqué non détecté.")

    broken = validate_headers(
        {
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; connect-src 'self'",
            "X-Content-Type-Options": "nosniff",
        },
        "preview",
    )
    if not broken:
        raise SystemExit("ERREUR auto-test smoke HTTP: en-têtes affaiblis non détectés.")

    frame_src_broken = validate_headers(
        {
            "Content-Security-Policy": (
                "default-src 'self'; img-src 'self' data: https:; "
                "style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "worker-src 'self' blob:; font-src 'self'; "
                "connect-src 'self' https://gpvivleexywljowcqkru.supabase.co wss://gpvivleexywljowcqkru.supabase.co; "
                "form-action 'self' https://formspree.io; "
                "frame-ancestors 'self'; object-src 'self'; base-uri 'self'"
            ),
            "X-Content-Type-Options": "nosniff",
        },
        "production",
    )
    if not any("frame-src" in error for error in frame_src_broken):
        raise SystemExit("ERREUR auto-test smoke HTTP: frame-src Supabase manquant non détecté.")

    frame_src_widened = validate_headers(
        {
            "Content-Security-Policy": (
                "default-src 'self'; img-src 'self' data: https:; "
                "style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "worker-src 'self' blob:; font-src 'self'; "
                "connect-src 'self' https://gpvivleexywljowcqkru.supabase.co wss://gpvivleexywljowcqkru.supabase.co; "
                "frame-src 'self' https://gpvivleexywljowcqkru.supabase.co https:; "
                "form-action 'self' https://formspree.io; "
                "frame-ancestors 'self'; object-src 'self'; base-uri 'self'"
            ),
            "X-Content-Type-Options": "nosniff",
        },
        "production",
    )
    if not any("frame-src" in error for error in frame_src_widened):
        raise SystemExit("ERREUR auto-test smoke HTTP: frame-src élargi à https: non détecté.")

    valid_apex_headers = {
        "Location": "https://www.benoitcantin.com/",
        "X-Nf-Request-Id": "01HAPEXTEST",
    }
    if validate_official_apex_redirect_response(301, valid_apex_headers):
        raise SystemExit("ERREUR auto-test smoke HTTP: redirection apex Netlify valide refusée.")
    temporary_apex = validate_official_apex_redirect_response(302, valid_apex_headers)
    if not any("301 ou 308" in error for error in temporary_apex):
        raise SystemExit("ERREUR auto-test smoke HTTP: redirection apex temporaire acceptée.")
    wrong_apex = validate_official_apex_redirect_response(
        301,
        {"Location": "https://example.com/", "X-Nf-Request-Id": "01HAPEXTEST"},
    )
    if not any("www.benoitcantin.com" in error for error in wrong_apex):
        raise SystemExit("ERREUR auto-test smoke HTTP: mauvaise cible apex acceptée.")
    github_apex = validate_official_apex_redirect_response(
        301,
        {"Location": "https://www.benoitcantin.com/", "Server": "GitHub.com"},
    )
    if not any("GitHub Pages" in error for error in github_apex):
        raise SystemExit("ERREUR auto-test smoke HTTP: apex GitHub Pages accepté.")

    if validate_netlify_hosting_headers({"X-Nf-Request-Id": "01HNETLIFYTEST"}):
        raise SystemExit("ERREUR auto-test smoke HTTP: x-nf-request-id Netlify valide refusé.")
    if validate_netlify_hosting_headers({"Server": "Netlify"}):
        raise SystemExit("ERREUR auto-test smoke HTTP: Server Netlify valide refusé.")
    github_hosting_errors = validate_netlify_hosting_headers({"Server": "GitHub.com"})
    if not any("GitHub Pages" in error for error in github_hosting_errors):
        raise SystemExit("ERREUR auto-test smoke HTTP: GitHub Pages non détecté comme hébergement invalide.")
    unknown_hosting_errors = validate_netlify_hosting_headers({})
    if not any("signature Netlify absente" in error for error in unknown_hosting_errors):
        raise SystemExit("ERREUR auto-test smoke HTTP: absence de signature Netlify non détectée.")

    private_broken = validate_private_headers(
        {"X-Robots-Tag": "noindex"},
        "/compte/",
    )
    if not private_broken:
        raise SystemExit("ERREUR auto-test smoke HTTP: en-têtes privés affaiblis non détectés.")
    private_referrer_broken = validate_private_headers(
        {"Cache-Control": "no-store",
         "X-Robots-Tag": "noindex, nofollow, noarchive",
         "Referrer-Policy": "strict-origin-when-cross-origin",
         "Pragma": "no-cache"},
        "/compte/",
    )
    if not any("Referrer-Policy" in issue for issue in private_referrer_broken):
        raise SystemExit("ERREUR auto-test smoke HTTP: fuite referrer privé non détectée.")
    coop_broken = validate_headers(
        {"Cross-Origin-Opener-Policy": "unsafe-none"},
        "production",
    )
    if not any("COOP" in issue for issue in coop_broken):
        raise SystemExit("ERREUR auto-test smoke HTTP: COOP affaibli non détecté.")

    release_headers_broken = validate_release_headers(
        {"X-Robots-Tag": "noindex, nofollow, noarchive"}
    )
    if not release_headers_broken:
        raise SystemExit("ERREUR auto-test smoke HTTP: release.json cacheable non détecté.")

    provider_enabled = validate_headers(
        {
            "Content-Security-Policy": (
                "default-src 'self'; "
                "script-src 'self' https://www.bubblav.com; "
                "connect-src 'self' https://www.bubblav.com; "
                "frame-ancestors 'self'; object-src 'self'; base-uri 'self'"
            ),
            "X-Content-Type-Options": "nosniff",
            "X-Robots-Tag": "noindex, nofollow, noarchive",
        },
        "preview",
    )
    if not any("BubblaV doit rester bloqué" in error for error in provider_enabled):
        raise SystemExit("ERREUR auto-test smoke HTTP: CSP BubblaV réactivée non détectée.")

    marker_broken = validate_release_metadata(
        json.dumps(
            {
                "schema_version": 1,
                "source_sha": "b" * 40,
                "context": "preview",
            }
        ),
        "preview",
        SELF_TEST_RELEASE_SHA,
    )
    if not marker_broken:
        raise SystemExit("ERREUR auto-test smoke HTTP: mauvais SHA release non détecté.")

    valid_vercel_preview = "https://sinjira-web-preview-abc123.vercel.app"
    if validate_target_url(valid_vercel_preview, "preview-vercel"):
        raise SystemExit("ERREUR auto-test smoke HTTP: preview Vercel valide refusée.")

    invalid_vercel_targets = (
        "http://sinjira-web-preview-abc123.vercel.app",
        "https://example.com",
        "https://vercel.app",
        "https://sinjira-web-preview-abc123.vercel.app/sub/path",
        "https://sinjira-web-preview-abc123.vercel.app/?draft=1",
    )
    missed_vercel = [
        url for url in invalid_vercel_targets
        if not validate_target_url(url, "preview-vercel")
    ]
    if missed_vercel:
        raise SystemExit(
            "ERREUR auto-test smoke HTTP: cibles Vercel dangereuses acceptées: "
            + ", ".join(missed_vercel)
        )

    valid_atomic_preview = "https://1234abcd12acde000111cdef--example-site.netlify.app"
    if validate_target_url(valid_atomic_preview, "preview"):
        raise SystemExit("ERREUR auto-test smoke HTTP: permalink atomique Netlify preview valide refusé.")
    if validate_target_url(valid_atomic_preview, "production-candidate"):
        raise SystemExit("ERREUR auto-test smoke HTTP: permalink atomique production-candidate valide refusé.")

    candidate_marker_errors = validate_release_metadata(
        json.dumps(
            {
                "schema_version": 1,
                "source_sha": SELF_TEST_RELEASE_SHA,
                "context": "production",
            }
        ),
        "production-candidate",
        SELF_TEST_RELEASE_SHA,
    )
    if candidate_marker_errors:
        raise SystemExit("ERREUR auto-test smoke HTTP: marqueur production-candidate valide refusé.")

    candidate_preview_marker = validate_release_metadata(
        json.dumps(
            {
                "schema_version": 1,
                "source_sha": SELF_TEST_RELEASE_SHA,
                "context": "preview",
            }
        ),
        "production-candidate",
        SELF_TEST_RELEASE_SHA,
    )
    if not candidate_preview_marker:
        raise SystemExit("ERREUR auto-test smoke HTTP: marqueur preview accepté comme production-candidate.")

    same_site_preview = "https://1111aaaabbbb--example-site.netlify.app"
    same_site_production = "https://2222ccccdddd--example-site.netlify.app"
    if validate_netlify_pair(same_site_preview, same_site_production):
        raise SystemExit("ERREUR auto-test smoke HTTP: paire Netlify même site valide refusée.")
    preview_identity = netlify_deploy_identity(same_site_preview)
    production_identity = netlify_deploy_identity(same_site_production)
    if preview_identity != ("1111aaaabbbb", "example-site"):
        raise SystemExit("ERREUR auto-test smoke HTTP: identité preview Netlify mal extraite.")
    if production_identity != ("2222ccccdddd", "example-site"):
        raise SystemExit("ERREUR auto-test smoke HTTP: identité production Netlify mal extraite.")

    cross_site_errors = validate_netlify_pair(
        same_site_preview,
        "https://2222ccccdddd--other-site.netlify.app",
    )
    if not any("même site Netlify" in error for error in cross_site_errors):
        raise SystemExit("ERREUR auto-test smoke HTTP: paire Netlify inter-sites acceptée.")

    same_deploy_errors = validate_netlify_pair(
        same_site_preview,
        same_site_preview,
    )
    if not any("deploy-id distincts" in error for error in same_deploy_errors):
        raise SystemExit("ERREUR auto-test smoke HTTP: même deploy Netlify accepté deux fois.")

    invalid_targets = (
        ("http://example.netlify.app", "preview"),
        ("https://example.com", "preview"),
        ("https://example.netlify.app", "preview"),
        ("https://deploy-preview-449--example.netlify.app", "preview"),
        ("https://staging--example.netlify.app", "preview"),
        ("https://user:pass@example.netlify.app", "preview"),
        ("https://www.netlify.app:8443", "preview"),
        ("https://example.netlify.app/sub/path", "preview"),
        ("https://example.netlify.app/?draft=1", "preview"),
        ("https://example.netlify.app/#section", "preview"),
        ("https://example.netlify.app\n#summary-injection", "preview"),
        ("https://example.netlify.app\t", "preview"),
        ("https://" + ("a" * 2040) + ".netlify.app", "preview"),
        ("https://example.netlify.app", "production"),
        ("https://example.netlify.app", "production-candidate"),
        ("https://www.benoitcantin.com", "production-candidate"),
    )
    missed = [
        url
        for url, context in invalid_targets
        if not validate_target_url(url, context)
    ]
    if missed:
        raise SystemExit("ERREUR auto-test smoke HTTP: cibles dangereuses acceptées: " + ", ".join(missed))

    print(
        "OK auto-tests smoke HTTP: redirection apex canonique Netlify, signature hébergeur Netlify, paire Netlify même site, permalink atomique preview/production-candidate, preview Vercel, production, cibles autorisées, "
        "CSP complète, HSTS, en-têtes défensifs, noindex, no-store privé/release, "
        "Boussole et ses sept routes, données JSON et MIME, robots privés et 404 techniques vérifiés."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke HTTP d'une preview ou production web SINJIRA.")
    parser.add_argument("url", nargs="?")
    parser.add_argument(
        "--context",
        choices=("preview", "preview-vercel", "production-candidate", "production"),
        default="preview",
    )
    parser.add_argument("--expected-sha", help="SHA source exact attendu dans /.well-known/release.json")
    parser.add_argument(
        "--same-netlify-site-as",
        help="Permalink preview atomique qui doit appartenir au même site Netlify que le production-candidate",
    )
    parser.add_argument(
        "--print-netlify-site",
        action="store_true",
        help="Valider un permalink Netlify atomique puis imprimer uniquement son nom de site canonique",
    )
    parser.add_argument(
        "--require-netlify",
        action="store_true",
        help="Exiger une signature HTTP Netlify sur la production officielle",
    )
    parser.add_argument(
        "--check-apex-redirect",
        action="store_true",
        help="Vérifier que l’apex officiel redirige définitivement vers www avec signature Netlify",
    )
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0

    if not args.url:
        parser.error("URL requise hors --self-test")

    if args.print_netlify_site:
        identity_errors = validate_target_url(args.url, "preview")
        if identity_errors:
            for error in identity_errors:
                print("- " + error)
            return 1
        _, site_name = netlify_deploy_identity(args.url)
        print(site_name)
        return 0

    if args.check_apex_redirect:
        target_errors = validate_target_url(args.url, "production")
        if target_errors:
            for error in target_errors:
                print("- " + error)
            return 1
        status, headers, _ = request(args.url, "/")
        apex_errors = validate_official_apex_redirect_response(status, headers)
        if apex_errors:
            print(f"ECHEC redirection apex: {len(apex_errors)} problème(s).")
            for error in apex_errors:
                print("- " + error)
            return 1
        print("OK redirection apex: HTTPS permanent vers www, signature Netlify confirmée.")
        return 0

    errors = validate_release(
        args.url,
        args.context,
        expected_sha=args.expected_sha,
        same_netlify_site_as=args.same_netlify_site_as,
        require_netlify=args.require_netlify,
    )
    if errors:
        print(f"ECHEC smoke HTTP: {len(errors)} problème(s).")
        for error in errors:
            print("- " + error)
        return 1

    print(
        f"OK smoke HTTP {args.context}: navigation, pages IA, en-têtes, "
        "routes publiques, identité de release et 404 techniques conformes."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
