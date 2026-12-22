#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import hashlib
import os
import re
import shutil
import stat
import tempfile
import tomllib
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
from private_route_csp import harden_private_html, is_private_html, private_csp_output_errors

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "_site"
DEPLOY_PREVIEW_CONTEXT = "deploy-preview"
PREVIEW_ROBOTS_TAG = "noindex, nofollow, noarchive"
PREVIEW_HEADERS = f"""/*
  X-Robots-Tag: {PREVIEW_ROBOTS_TAG}
"""
GENERATED_NETLIFY_FILES = {"_headers", "_redirects"}
RELEASE_METADATA_PATH = Path(".well-known/release.json")
RELEASE_SHA_ENV = "SINJIRA_RELEASE_SHA"
NETLIFY_CONFIG = ROOT / "netlify.toml"
NOVA_NESTED_NETLIFY_CONFIG = ROOT / "projets/projet-nova/netlify.toml"
VERCEL_CONFIG = ROOT / "vercel.json"
NETLIFY_STAGING_WORKFLOW = ROOT / ".github/workflows/deploy-netlify-staging.yml"
VERCEL_BUILD_COMMAND = "CONTEXT=deploy-preview SINJIRA_RELEASE_SHA=$VERCEL_GIT_COMMIT_SHA python3 scripts/build_netlify_public.py"
REQUIRED_TECHNICAL_404S = {
    "/supabase/*",
    "/scripts/*",
    "/docs/*",
    "/.github/*",
    "/tests/*",
    "/mobile-native/*",
}
SUPPLEMENTAL_404S = {
    "/.git/*",
    "/.env*",
    "/.gitignore",
    "/netlify.toml",
    "/projets/projet-nova/.gitignore",
    "/projets/projet-nova/.nojekyll",
}
PRIVATE_RUNTIME_HEADER_PATHS = {
    "/compte/*",
    "/administration.html",
    "/admin/*",
    "/Admin/*",
    "/app/*",
    "/histoire-de-vie/*",
}
REQUIRED_ROBOTS_DISALLOWS = {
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
}

# Alias historiques de Projet Nova conserves depuis la branche main.
# Le builder doit refuser toute release qui omet un ancien lien stable.
REQUIRED_NOVA_LEGACY_ALIASES = (
    "accessibilite.html",
    "actualites.html",
    "code-conduite.html",
    "comprendre-nova.html",
    "comptabilite.html",
    "constitution.html",
    "documents.html",
    "equipe.html",
    "faq.html",
    "formulaire-soutien.html",
    "livre-nova.html",
    "lois-administratives.html",
    "lois-ordinaires.html",
    "lois-organiques.html",
    "manifeste.html",
    "merci-formulaire.html",
    "mises-a-jour.html",
    "mission.html",
    "participer.html",
    "presse.html",
    "programme.html",
    "propositions.html",
    "recrutement.html",
    "registre-conformite.html",
    "registre-rencontres.html",
    "reglements.html",
    "transition.html",
    "transparence.html",
    "vision.html",
    "visionneuse.html",
)


PUBLIC_DIRS = (
    ".well-known",
    "Admin",
    "admin",
    "app",
    "assets",
    "compte",
    "histoire-de-vie",
    "projets",
)

# Frontière fail-closed des PDF SINJIRA publics. Le dossier documents ne doit
# jamais devenir une allowlist implicite par extension : l'édition intégrale
# du Livre I reste privée/non publiée tant qu'une décision humaine explicite
# et un mécanisme de diffusion autorisé ne sont pas en place.
SINJIRA_PUBLIC_DOCUMENTS = {
    Path("projets/sinjira/documents/Questionnaire_Registre_des_Consciences_Fans.pdf"),
    Path("projets/sinjira/documents/Questionnaire_SINJIRA_Registre_des_Consciences.pdf"),
}
# PDF publies : liste positive sur TOUT le site, pas uniquement les
# documents de roman. Un nouveau manuscrit, reçu ou document interne ne doit
# jamais devenir public par son extension ou son emplacement.
# Quarantaine P0: quatre URL de catalogue a niveau restreint, recoupees
# avec les fichiers publics du depot (audit Supabase en lecture seule 2026-11-21).
# AVERTISSEMENT: exclure _site ne retire pas les copies du GitHub PUBLIC,
# de son historique ou des caches CDN. Migration/reclassification indispensable.
PUBLIC_QUARANTINED_RESTRICTED_PDFS = frozenset({
    Path("projets/sinjira/jeux/fracture-du-reseau-mere/documents/SINJIRA_Feuille_de_fin_de_partie_Interactive.pdf"),
    Path("projets/sinjira/jeux/fracture-du-reseau-mere/documents/SINJIRA_Fiche_Joueur_Interactive.pdf"),
    Path("projets/sinjira/jeux/fracture-du-reseau-mere/documents/SINJIRA_Fracture_du_Reseau_Mere_Fiche_Joueur_Web.pdf"),
    Path("projets/sinjira/jeux/fracture-du-reseau-mere/documents/SINJIRA_Mode_Solo_3_Joueurs_Interactive.pdf"),
})

PUBLIC_APPROVED_PDFS = SINJIRA_PUBLIC_DOCUMENTS | {
    Path("projets/projet-nova/documents/01_Resume_Officiel_1_Page_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/02_Depliant_Public_4_Pages_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/03_Livre_Nova_Version_Courte.pdf"),
    Path("projets/projet-nova/documents/04_Livre_Nova_Complet.pdf"),
    Path("projets/projet-nova/documents/04_Livre_Nova_Complet_V1_8.pdf"),
    Path("projets/projet-nova/documents/05_Manifeste_Officiel_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/06_FAQ_Citoyenne_Officielle_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/07_Programme_Electoral_Complet_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/08_Code_de_Conduite_Gouvernance_Nova.pdf"),
    Path("projets/projet-nova/documents/09_Dossier_de_Presse_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/11_Charte_Visuelle_Projet_Nova.pdf"),
    Path("projets/projet-nova/documents/12_Resume_Executif_Officiel_Systeme_Nova.pdf"),
    Path("projets/sinjira/jeux/fracture-du-reseau-mere/documents/SINJIRA_Fiche_Joueur_1_Copie_Interactive.pdf"),
}

SINJIRA_DOCUMENTS_DIR = Path("projets/sinjira/documents")
SINJIRA_PRIVATE_RELEASE_METADATA = {
    Path("projets/sinjira/romans/livre-1-release.json"),
}
LIVRE1_DEMO_PUBLIC_PATH = Path(
    "projets/sinjira/documents/SINJIRA_Livre_01_La_Cendre_du_Jugement_DEMO.pdf"
)
LIVRE1_DEMO_VALIDATION_SHA256 = (
    "d76be06aca5b1568752f88223f07f7804fc7a54384ccc5bd856b0ce6fdf42dcf"
)

FORBIDDEN_DIRS = (
    ".github",
    "docs",
    "mobile-native",
    "scripts",
    "security",
    "supabase",
    "tests",
    "tools",
)

RESTRICTED_RUNTIME_DIRS = {
    "Admin",
    "admin",
    "app",
    "compte",
    "histoire-de-vie",
}

RUNTIME_WEB_SUFFIXES = {
    ".html",
    ".htm",
    ".css",
    ".js",
    ".mjs",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".avif",
    ".gif",
    ".svg",
    ".ico",
    ".webmanifest",
    ".xml",
    ".mp4",
    ".webm",
    ".mp3",
    ".ogg",
    ".wav",
    ".woff",
    ".woff2",
    ".ttf",
}

PUBLIC_ROOT_EXACT = {
    ".nojekyll",
    "CNAME",
    "documents.json",
    "documents-word-only.json",
    "robots.txt",
    "sitemap.xml",
}

PUBLIC_ROOT_DENY = {
    "script.js",  # legacy racine inutilisé; contenait encore un routage Formspree Nova.
}

# Réduction de surface : un nouveau fichier caché ou fichier de configuration
# ajouté dans un dossier destiné au Web ne doit jamais devenir public par défaut.
# Les documents de logiciels téléchargeables (dont ZIP) restent autorisés par
# leurs règles métier existantes; on ne bloque que les formats de secrets et
# de maintenance dont le navigateur n'a pas besoin.
FORBIDDEN_NESTED_WEB_SUFFIXES = frozenset({
    ".pem", ".key", ".p12", ".pfx", ".jks", ".env",
    ".sql", ".sqlite", ".sqlite3", ".db",
    ".bak", ".backup", ".log", ".toml", ".yaml", ".yml",
    ".py", ".pyc", ".map",
})

PROJECT_NOVA_STRUCTURED_SUFFIXES = {
    ".md",
    ".csv",
    ".markdown",
    ".txt",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".sql",
    ".py",
    ".sh",
    ".ts",
    ".tsx",
    ".env",
    ".ini",
    ".cfg",
    ".lock",
    ".zip",
    ".7z",
    ".rar",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".log",
    ".bak",
    ".backup",
    ".tmp",
    ".psd",
    ".ai",
    ".sketch",
    ".fig",
    ".pem",
    ".key",
    ".crt",
    ".p12",
    ".pfx",
}

PROJECT_NOVA_PUBLIC_STRUCTURED_EXACT = {
    Path("projets/projet-nova/PROPOSITIONS_PUBLIQUES.md"),
    Path("projets/projet-nova/documents.json"),
    Path("projets/projet-nova/documents-word-only.json"),
}

# Frontière anti-divulgation NOVA: seuls les jeux de données explicitement
# déclarés publics sont copiés. Ne jamais publier automatiquement un futur
# export de sondage, de bulletins, d'utilisateurs ou de résultats bruts.
PROJECT_NOVA_PUBLIC_DATA_JSON = {
    Path("projets/projet-nova/data/actualites.json"),
    Path("projets/projet-nova/data/boussole-electorale-v1.json"),
    Path("projets/projet-nova/data/boussole-electorale-v2.json"),
    Path("projets/projet-nova/data/boussole-partis-2026.json"),
    Path("projets/projet-nova/data/boussole-preuves-2026.json"),
    Path("projets/projet-nova/data/boussole-sources-partis-2026.json"),
    Path("projets/projet-nova/data/comptabilite.json"),
    Path("projets/projet-nova/data/documents-word-only.json"),
    Path("projets/projet-nova/data/documents.json"),
    Path("projets/projet-nova/data/rencontres.json"),
    Path("projets/projet-nova/data/sondage-citoyen-v1.json"),
    Path("projets/projet-nova/data/sources.json"),
}

# Les documents de référence publiés sont eux aussi approuvés un par un.
# Un brouillon interne ajouté dans official/reference ne doit pas sortir.
PROJECT_NOVA_PUBLIC_REFERENCE_MARKDOWN = {
    Path("projets/projet-nova/official/reference/architecture-numerique-interoperabilite-reversibilite.md"),
    Path("projets/projet-nova/official/reference/corpus.md"),
    Path("projets/projet-nova/official/reference/cybersecurite-resilience-continuite.md"),
    Path("projets/projet-nova/official/reference/finances.md"),
    Path("projets/projet-nova/official/reference/identite-numerique-vie-privee.md"),
    Path("projets/projet-nova/official/reference/programme.md"),
    Path("projets/projet-nova/official/reference/statuts.md"),
}

PROJECT_NOVA_PUBLIC_STRUCTURED_PREFIXES = (
    Path("projets/projet-nova/data"),
    Path("projets/projet-nova/official/reference"),
)

PUBLIC_ROOT_SUFFIXES = {
    ".html",
    ".css",
    ".js",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".avif",
    ".gif",
    ".svg",
    ".ico",
    ".webmanifest",
    ".xml",
    ".mp4",
    ".webm",
    ".mp3",
    ".ogg",
    ".wav",
}

REQUIRED_PUBLIC_PATHS = (
    ".well-known/security.txt",
    "index.html",
    "404.html",
    "robots.txt",
    "sitemap.xml",
    "sw.js",
    "manifest.webmanifest",
    "assets/js/site.js",
    "assets/css/ai-transparency.css",
    "transparence-ia.html",
    "projets/projet-nova/index.html",
    "projets/projet-nova/script.js",
    "projets/sinjira/romans/index.html",
    "projets/sinjira/romans/lire-demo.html",
    "compte/index.html",
    "admin/index.html",
    "app/index.html",
)


def root_file_allowed(path: Path) -> bool:
    if path.parent != ROOT:
        return False
    if path.name in PUBLIC_ROOT_DENY:
        return False
    if path.name in PUBLIC_ROOT_EXACT:
        return True
    # A root dotfile with a browser-compatible extension (e.g. .secret.js,
    # .credentials.html) is still a private/config file by default. Keep
    # the explicitly reviewed .nojekyll marker above as the sole exception.
    if path.name.startswith("."):
        return False
    return path.suffix.lower() in PUBLIC_ROOT_SUFFIXES


def re_full_sha256(value: str) -> bool:
    value = value.strip().lower()
    return len(value) == 64 and all(ch in "0123456789abcdef" for ch in value)


def re_full_git_sha(value: str) -> bool:
    value = value.strip().lower()
    return len(value) == 40 and all(ch in "0123456789abcdef" for ch in value)


def configured_release_sha() -> str:
    return os.environ.get(RELEASE_SHA_ENV, "").strip().lower()


def release_metadata(deploy_context: str | None) -> dict[str, object] | None:
    source_sha = configured_release_sha()
    if not source_sha:
        return None
    context = (deploy_context or "").strip()
    return {
        "schema_version": 1,
        "source_sha": source_sha,
        "context": "preview" if context == DEPLOY_PREVIEW_CONTEXT else "production",
    }


# Analyse des fichiers de données explicitement publics : les réponses
# individuelles ne doivent jamais se retrouver dans un JSON public par erreur.
# Rapport non sensible : seul le chemin et le type d'écart sont imprimés.
NOVA_PRIVATE_DATA_KEYS = frozenset({
    "email", "e_mail", "mail", "phone", "telephone", "mobile",
    "user_id", "voter_id", "person_id", "respondent_id", "respondent",
    "votant_id", "participant_id", "ip", "ip_address", "date_of_birth",
    "adresse", "address", "password", "mot_de_passe", "secret",
    "access_token", "refresh_token", "auth_token", "jwt", "session_id",
    "ballot", "vote", "votes", "choice", "choix", "reponses",
    "responses", "raw_responses",
})
NOVA_PUBLIC_JSON_MAX_BYTES = 1_500_000
NOVA_PUBLIC_JSON_MAX_NODES = 50_000
NOVA_PUBLIC_JSON_MAX_DEPTH = 32
NOVA_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def public_data_payload_violations(data: object) -> list[str]:
    errors: list[str] = []
    stack = [(data, 0)]
    visited = 0
    while stack:
        node, depth = stack.pop()
        visited += 1
        if visited > NOVA_PUBLIC_JSON_MAX_NODES or depth > NOVA_PUBLIC_JSON_MAX_DEPTH:
            errors.append("données publiques hors limite de structure")
            break
        if isinstance(node, dict):
            for key, value in node.items():
                if not isinstance(key, str):
                    errors.append("clé de données publiques non textuelle")
                    continue
                if key.casefold() in NOVA_PRIVATE_DATA_KEYS:
                    errors.append("clé de donnée individuelle interdite")
                stack.append((value, depth + 1))
        elif isinstance(node, list):
            stack.extend((value, depth + 1) for value in node)
        elif isinstance(node, str) and NOVA_EMAIL_PATTERN.search(node):
            errors.append("adresse courriel dans une donnée publique")
    return sorted(set(errors))


def strict_public_json(raw: str) -> object:
    """Refuser les ambiguïtés JSON avant le contrôle de confidentialité."""
    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                # Ne pas inclure la clé ni sa valeur dans les journaux.
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def reject_constant(_value: str) -> object:
        raise ValueError("non-standard JSON constant")

    return json.loads(raw, object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def public_data_json_errors(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    for rel in sorted(PROJECT_NOVA_PUBLIC_DATA_JSON):
        file = root / rel
        if not file.is_file():
            errors.append(f"JSON public approuvé absent: {rel.as_posix()}")
            continue
        try:
            if file.stat().st_size > NOVA_PUBLIC_JSON_MAX_BYTES:
                errors.append(f"JSON public trop volumineux: {rel.as_posix()}")
                continue
            data = strict_public_json(file.read_text(encoding="utf-8", errors="strict"))
        except (OSError, UnicodeError, ValueError, RecursionError) as error:
            errors.append(f"JSON public illisible: {rel.as_posix()} ({type(error).__name__})")
            continue
        for violation in public_data_payload_violations(data):
            errors.append(f"JSON public non conforme: {rel.as_posix()} ({violation})")
    return errors


def project_nova_structured_allowed(rel: Path) -> bool:
    if rel in PROJECT_NOVA_PUBLIC_STRUCTURED_EXACT:
        return True
    for prefix in PROJECT_NOVA_PUBLIC_STRUCTURED_PREFIXES:
        try:
            nested = rel.relative_to(prefix)
        except ValueError:
            continue
        if not nested.parts:
            return False
        if prefix.name == "data":
            return rel in PROJECT_NOVA_PUBLIC_DATA_JSON
        if prefix.name == "reference":
            return rel in PROJECT_NOVA_PUBLIC_REFERENCE_MARKDOWN
    return False


def relative_path_allowed(rel: Path) -> bool:
    parts = rel.parts
    if not parts:
        return False

    # Refuser les répertoires techniques à toute profondeur, même si
    # leurs fichiers ont une extension runtime autorisée (.mjs, .html).
    # Cette frontière précède toutes les exceptions PDF/JSON.
    if any(part.casefold() in {".git", ".github", "supabase", "scripts", "docs",
                               "tests", "mobile-native", "tools", "security"}
           for part in parts[:-1]):
        return False

    # Un nouveau document dans data/ n'est jamais public par extension,
    # y compris PDF/HTML/JS/SVG : seuls les 12 JSON explicites le sont.
    if len(parts) >= 3 and parts[:3] == ("projets", "projet-nova", "data"):
        return rel in PROJECT_NOVA_PUBLIC_DATA_JSON

    # Defense globale, aussi pour le repertoire racine, assets, jeux, comptes
    # et tout futur dossier de manuscrits. Une extension .pdf n'accorde rien.
    if rel in PUBLIC_QUARANTINED_RESTRICTED_PDFS:
        return False
    if rel.suffix.lower() == ".pdf":
        return rel in PUBLIC_APPROVED_PDFS

    # Ne pas permettre aux dotfiles de sous-arbres publics de contourner les
    # règles de publication simplement parce que leur extension est vide.
    # Seul security.txt est lu depuis .well-known ; release.json est généré
    # par le builder après la sélection des fichiers.
    if parts[0] == ".well-known":
        return rel == Path(".well-known/security.txt")
    if len(parts) == 1:
        return root_file_allowed(ROOT / rel)
    if any(part.startswith(".") for part in parts):
        return False
    if parts[0] not in PUBLIC_DIRS:
        return False
    if rel.suffix.lower() in FORBIDDEN_NESTED_WEB_SUFFIXES:
        return False

    # Les surfaces privées/runtime doivent rester publiables sans jamais
    # accepter par défaut un futur artefact de maintenance, de configuration
    # ou de données techniques.
    if parts[0] in RESTRICTED_RUNTIME_DIRS:
        return rel.suffix.lower() in RUNTIME_WEB_SUFFIXES

    # Les assets runtime ne doivent pas embarquer leurs README de maintenance.
    if parts[0] == "assets" and rel.suffix.lower() in {".md", ".txt", ".toml"}:
        return False

    # Les métadonnées techniques de release peuvent rester versionnées dans Git,
    # mais ne sont jamais nécessaires au runtime public.
    if rel in SINJIRA_PRIVATE_RELEASE_METADATA:
        return False

    # Codex : un seul document HTML public, pas de futur aperçu de travail
    # ni export pouvant être publié par extension HTML autorisée ailleurs.
    if len(parts) >= 3 and parts[:3] == ("projets", "sinjira", "codex"):
        return rel == Path("projets/sinjira/codex/index.html")

    # SINJIRA: aucune nouvelle donnée JSON brute, métadonnée de manuscrit,
    # export de compte ou inventaire d'accès n'est publiable implicitement.
    # Toute future donnée JSON de runtime devra être explicitement revue.
    if len(parts) >= 2 and parts[:2] == ("projets", "sinjira") and rel.suffix.lower() == ".json":
        return False

    # Les documents SINJIRA sont publiés par allowlist exacte. Une future
    # intégrale, un nouveau master ou une pièce de travail ajoutée dans ce
    # dossier reste donc hors _site jusqu'à décision explicite.
    if (
        len(parts) >= 3
        and parts[0] == "projets"
        and parts[1] == "sinjira"
        and parts[2] == "documents"
    ):
        return rel in SINJIRA_PUBLIC_DOCUMENTS

    # Projet Nova publie uniquement les données runtime explicitement publiques
    # et les références documentaires déclarées. Les README, rapports,
    # receipts, états de build et historiques official/versions restent dans Git.
    if (
        len(parts) >= 3
        and parts[0] == "projets"
        and parts[1] == "projet-nova"
        and rel.suffix.lower() in PROJECT_NOVA_STRUCTURED_SUFFIXES
    ):
        return project_nova_structured_allowed(rel)

    # Tous les autres dossiers publics fonctionnent en liste positive
    # d'extensions réellement nécessaires au navigateur. Une archive ZIP,
    # un export CSV, un fichier TypeScript, un README ou un futur bundle de
    # sources ne doit JAMAIS devenir public uniquement parce qu'il a été
    # rangé sous projets/, assets/ ou un dossier de jeux/logiciels.
    #
    # Les JSON et documents de référence NOVA ont déjà été approuvés
    # individuellement ci-dessus. Pour ajouter un téléchargement de logiciel,
    # créer d'abord une liste positive dédiée après revue de son contenu.
    if rel.suffix.lower() not in RUNTIME_WEB_SUFFIXES:
        return False

    return True


def sitemap_source_path(url: str) -> Path:
    parsed = urlparse(url)
    if parsed.netloc not in {"www.benoitcantin.com", "benoitcantin.com"}:
        raise ValueError(f"Domaine sitemap inattendu: {url}")
    path = parsed.path
    if path == "/":
        return Path("index.html")
    rel = Path(path.lstrip("/"))
    if path.endswith("/"):
        rel = rel / "index.html"
    return rel



def load_netlify_config() -> dict:
    return tomllib.loads(NETLIFY_CONFIG.read_text(encoding="utf-8", errors="strict"))


def normalize_header_value(value: object) -> str:
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


def render_standalone_headers(deploy_context: str | None = None) -> str:
    data = load_netlify_config()
    context = (
        deploy_context if deploy_context is not None else os.environ.get("CONTEXT", "")
    ).strip()
    lines: list[str] = []
    for rule in data.get("headers") or []:
        path = str(rule.get("for") or "").strip()
        values = dict(rule.get("values") or {})
        if not path:
            continue
        if context == DEPLOY_PREVIEW_CONTEXT and path == "/*":
            values["X-Robots-Tag"] = PREVIEW_ROBOTS_TAG
        lines.append(path)
        for key, value in values.items():
            header_value = normalize_header_value(value)
            if header_value:
                lines.append(f"  {key}: {header_value}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_standalone_redirects() -> str:
    data = load_netlify_config()
    lines: list[str] = []
    for rule in data.get("redirects") or []:
        source = str(rule.get("from") or "").strip()
        target = str(rule.get("to") or "").strip()
        status = int(rule.get("status") or 301)
        force = bool(rule.get("force"))
        if not source or not target:
            continue
        status_token = f"{status}{'!' if force else ''}"
        lines.append(f"{source} {target} {status_token}")
    return "\n".join(lines).rstrip() + "\n"

def public_csp_blocks_objects(policy: str) -> bool:
    """Require exactly one object-src directive with only the none value.

    A substring check misses duplicates or appended origins, and can leave
    the intended security boundary ambiguous to the browser.
    """
    directives = [fragment.strip().split()
                  for fragment in policy.split(";") if fragment.strip()]
    objects = [tokens for tokens in directives
               if tokens[0].lower() == "object-src"]
    return objects == [["object-src", "'none'"]]


def validate_vercel_config() -> list[str]:
    errors: list[str] = []
    if not VERCEL_CONFIG.is_file():
        return ["vercel.json absent"]

    try:
        data = json.loads(VERCEL_CONFIG.read_text(encoding="utf-8", errors="strict"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [f"vercel.json illisible: {exc}"]

    if data.get("buildCommand") != VERCEL_BUILD_COMMAND:
        errors.append("Commande Vercel inattendue: builder public fail-closed requis.")
    if data.get("outputDirectory") != "_site":
        errors.append("Output Vercel inattendu: _site requis.")
    if data.get("cleanUrls") is not False:
        errors.append("Vercel cleanUrls doit rester false pour conserver les routes canoniques explicites.")

    header_rules = {
        rule.get("source"): {
            str(item.get("key") or ""): str(item.get("value") or "")
            for item in (rule.get("headers") or [])
            if isinstance(item, dict)
        }
        for rule in (data.get("headers") or [])
        if isinstance(rule, dict) and isinstance(rule.get("source"), str)
    }

    global_values = header_rules.get("/(.*)")
    if global_values is None:
        errors.append("En-têtes globaux Vercel absents.")
    else:
        robots = global_values.get("X-Robots-Tag", "").lower()
        for token in ("noindex", "nofollow", "noarchive"):
            if token not in robots:
                errors.append(f"Preview Vercel: X-Robots-Tag sans {token}.")
        if global_values.get("X-Content-Type-Options", "").lower() != "nosniff":
            errors.append("Preview Vercel: X-Content-Type-Options=nosniff requis.")
        if global_values.get("Cross-Origin-Opener-Policy") != "same-origin-allow-popups":
            errors.append("Preview Vercel: COOP same-origin-allow-popups requis.")
        csp = global_values.get("Content-Security-Policy", "")
        for directive in (
            "default-src 'self'",
            "script-src 'self'",
            "connect-src 'self'",
            "frame-src 'self' https://gpvivleexywljowcqkru.supabase.co",
            "frame-ancestors 'self'",
            "base-uri 'self'",
        ):
            if directive not in csp:
                errors.append(f"Preview Vercel: directive CSP requise absente: {directive}.")
        if not public_csp_blocks_objects(csp):
            errors.append("Preview Vercel: object-src 'none' unique obligatoire.")
        if "https://www.bubblav.com" in csp:
            errors.append("Preview Vercel: BubblaV doit rester bloqué dans la CSP.")

    for source in (
        "/.well-known/release.json",
        "/administration.html",
        "/compte/(.*)",
        "/admin/(.*)",
        "/Admin/(.*)",
        "/app/(.*)",
        "/histoire-de-vie/(.*)",
    ):
        values = header_rules.get(source)
        if values is None:
            errors.append(f"Preview Vercel: en-têtes privés absents: {source}")
            continue
        expected_cache = "no-store" if source == "/.well-known/release.json" else "private, no-store, max-age=0"
        if values.get("Cache-Control", "").lower() != expected_cache:
            errors.append(f"Preview Vercel: Cache-Control {expected_cache} requis: {source}")
        if source != "/.well-known/release.json":
            if values.get("X-Frame-Options") != "DENY":
                errors.append(f"Preview Vercel: X-Frame-Options DENY requis: {source}")
            if values.get("Referrer-Policy") != "no-referrer":
                errors.append(f"Preview Vercel: Referrer-Policy no-referrer requis: {source}")
            if values.get("Pragma") != "no-cache":
                errors.append(f"Preview Vercel: Pragma no-cache requis: {source}")

    redirects = {
        (str(rule.get("source") or ""), str(rule.get("destination") or ""), bool(rule.get("permanent")))
        for rule in (data.get("redirects") or [])
        if isinstance(rule, dict)
    }
    expected_redirects = {
        ("/nova", "/projets/projet-nova/index.html", True),
        ("/roman", "/projets/sinjira/index.html", True),
        ("/registre", "/projets/sinjira/registre/index.html", True),
        ("/sinjira", "/projets/sinjira/index.html", True),
        ("/projets/ere-des-consciences/:path*", "/projets/sinjira/:path*", True),
    }
    missing_redirects = sorted(expected_redirects - redirects)
    if missing_redirects:
        errors.append(
            "Preview Vercel: redirections publiques requises absentes: "
            + ", ".join(source for source, _, _ in missing_redirects)
        )

    return errors


def validate_netlify_staging_workflow() -> list[str]:
    errors: list[str] = []
    if not NETLIFY_STAGING_WORKFLOW.is_file():
        return ["Workflow staging Netlify authentifié absent."]

    try:
        text = NETLIFY_STAGING_WORKFLOW.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeError) as exc:
        return [f"Workflow staging Netlify illisible: {exc}"]

    required_markers = (
        "workflow_dispatch:",
        "expected_sha:",
        "expected_site_name:",
        "confirmation:",
        "STAGING_ONLY",
        "permissions:\n  contents: read",
        "github.ref == 'refs/heads/a1/web-release-transparency'",
        "github.ref_protected == true",
        "ref: ${{ github.sha }}",
        "Rejeter checkout différent du SHA déclencheur",
        "github.rest.repos.getBranch({ owner, repo, branch: 'a1/web-release-transparency' })",
        "branch.protected !== true",
        "branch.commit?.sha !== context.sha",
        "uses: actions/github-script@ed597411d8f924073f98dfc5c65a23a2325f34cd",
        "    environment: netlify-staging",
        'if [ "${GITHUB_REF_PROTECTED:-false}" != "true" ]; then',
        "Refuser tout staging depuis une branche non protégée",
        "Installer Netlify CLI sans identifiants",
        "python3 scripts/validate_netlify_cli_lock.py",
        'cp "$GITHUB_WORKSPACE/tools/netlify-cli/package.json" "$cli_root/package.json"',
        'cp "$GITHUB_WORKSPACE/tools/netlify-cli/package-lock.json" "$cli_root/package-lock.json"',
        "npm ci --ignore-scripts --no-audit --no-fund",
        '--userconfig="$cli_root/npm-user.conf" --globalconfig="$cli_root/npm-global.conf"',
        "--registry=https://registry.npmjs.org/",
        "NPM_CONFIG_OFFLINE: 'true'",
        "secrets.NETLIFY_AUTH_TOKEN",
        "secrets.NETLIFY_SITE_ID",
        '"$RUNNER_TEMP/netlify-cli-27.19.0/node_modules/.bin/netlify" deploy',
        "--dir _preview_site",
        "--dir _site",
        "--no-build",
        "CONTEXT: deploy-preview",
        "CONTEXT: production",
        "--context preview --expected-sha \"$GITHUB_SHA\"",
        "--context production-candidate --same-netlify-site-as \"$PREVIEW_PERMALINK\" --expected-sha \"$GITHUB_SHA\"",
        "production_promoted",
        '"dns_changed": False',
    )
    for marker in required_markers:
        if marker not in text:
            errors.append(f"Workflow staging Netlify: marqueur requis absent: {marker}")

    forbidden_markers = (
        "\npush:",
        "\npull_request:",
        "--prod ",
        "--prod\n",
        "--prod-if-unlocked",
        "netlify deploy --prod",
        "github.ref == 'refs/heads/main'",
        "startsWith(github.ref, 'refs/heads/a1/web-release-')",
        "npx --yes netlify-cli@",
        "npm install --no-save",
        '--auth "$NETLIFY_AUTH_TOKEN"',
        '--site "$NETLIFY_SITE_ID"',
    )
    for marker in forbidden_markers:
        if marker in text:
            errors.append(f"Workflow staging Netlify: comportement interdit détecté: {marker.strip()}")

    deploy_count = text.count('"$RUNNER_TEMP/netlify-cli-27.19.0/node_modules/.bin/netlify" deploy')
    if deploy_count != 2:
        errors.append(
            f"Workflow staging Netlify: exactement 2 deploys brouillon requis, observé={deploy_count}."
        )

    if text.count("--no-build") != 2:
        errors.append("Workflow staging Netlify: --no-build requis sur les deux deploys.")

    return errors


def validate_nova_nested_netlify_config(raw: str | None = None) -> list[str]:
    """Refuser la publication du code source depuis une config monorepo.

    Netlify peut sélectionner le netlify.toml d'un *package directory* avant
    celui de la racine. La valeur historique publish="." pouvait donc envoyer
    directement des sources, exports et fichiers techniques en production.
    Le seul chemin approuvé est l'artefact public isolé construit à la racine.
    """
    errors: list[str] = []
    if raw is None:
        if NOVA_NESTED_NETLIFY_CONFIG.is_symlink():
            return ["Configuration NOVA Netlify symbolique interdite."]
        if not NOVA_NESTED_NETLIFY_CONFIG.is_file():
            return ["Configuration NOVA Netlify absente."]
        try:
            raw = NOVA_NESTED_NETLIFY_CONFIG.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeError) as exc:
            return [f"Configuration NOVA Netlify illisible : {exc}"]
    try:
        config = tomllib.loads(raw)
    except tomllib.TOMLDecodeError:
        return ["Configuration NOVA Netlify TOML invalide."]
    if set(config) != {"build"}:
        errors.append("Configuration NOVA Netlify : seules les directives de build sont permises.")
    build = config.get("build")
    if not isinstance(build, dict) or set(build) != {"command", "publish"}:
        errors.append("Configuration NOVA Netlify : contrat de build strict requis.")
    else:
        if build["command"] != "python3 scripts/build_netlify_public.py --standalone-netlify":
            errors.append("Configuration NOVA Netlify : constructeur public isolé obligatoire.")
        if build["publish"] != "_site":
            errors.append("Configuration NOVA Netlify : publish _site obligatoire.")
    return errors


def validate_netlify_config() -> list[str]:
    errors: list[str] = validate_nova_nested_netlify_config()
    if not NETLIFY_CONFIG.is_file():
        return ["netlify.toml absent"]

    try:
        data = tomllib.loads(NETLIFY_CONFIG.read_text(encoding="utf-8", errors="strict"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return [f"netlify.toml illisible: {exc}"]

    build = data.get("build") or {}
    if build.get("command") != "python3 scripts/build_netlify_public.py":
        errors.append("Commande Netlify inattendue: python3 scripts/build_netlify_public.py requis.")
    if build.get("publish") != "_site":
        errors.append("Publish Netlify inattendu: _site requis.")

    headers = data.get("headers") or []
    global_values = None
    for rule in headers:
        if rule.get("for") == "/*":
            global_values = rule.get("values") or {}
            break
    if global_values is None:
        errors.append("En-têtes globaux Netlify absents.")
    else:
        csp = str(global_values.get("Content-Security-Policy") or "")
        if "script-src" not in csp or "connect-src" not in csp:
            errors.append("CSP Netlify: script-src et connect-src sont obligatoires.")
        if "https://www.bubblav.com" in csp:
            errors.append(
                "CSP Netlify: BubblaV doit rester bloqué tant que le fournisseur public n’est pas réactivé."
            )
        for directive in (
            "frame-src 'self' https://gpvivleexywljowcqkru.supabase.co",
            "frame-ancestors 'self'",
            "base-uri 'self'",
        ):
            if directive not in csp:
                errors.append(f"CSP Netlify: directive requise absente: {directive}.")
        if not public_csp_blocks_objects(csp):
            errors.append("CSP Netlify: object-src 'none' unique obligatoire.")
        if global_values.get("X-Content-Type-Options") != "nosniff":
            errors.append("En-tête X-Content-Type-Options=nosniff requis.")
        if global_values.get("Cross-Origin-Opener-Policy") != "same-origin-allow-popups":
            errors.append("Netlify: COOP same-origin-allow-popups obligatoire.")

    header_rules = {
        rule.get("for"): (rule.get("values") or {})
        for rule in headers
        if isinstance(rule, dict) and isinstance(rule.get("for"), str)
    }
    release_values = header_rules.get("/.well-known/release.json")
    if release_values is None:
        errors.append("En-têtes Netlify du marqueur release.json absents.")
    else:
        if str(release_values.get("Cache-Control") or "").lower() != "no-store":
            errors.append("Cache-Control no-store requis: /.well-known/release.json")
        release_robots = str(release_values.get("X-Robots-Tag") or "").lower()
        for token in ("noindex", "nofollow", "noarchive"):
            if token not in release_robots:
                errors.append(f"X-Robots-Tag {token} requis: /.well-known/release.json")

    for private_path in sorted(PRIVATE_RUNTIME_HEADER_PATHS):
        values = header_rules.get(private_path)
        if values is None:
            errors.append(f"En-têtes privés Netlify absents: {private_path}")
            continue
        cache_tokens = {
            item.strip().lower()
            for item in str(values.get("Cache-Control") or "").split(",")
        }
        if not {"private", "no-store"} <= cache_tokens:
            errors.append(f"Cache-Control private, no-store requis: {private_path}")
        if values.get("Referrer-Policy") != "no-referrer":
            errors.append(f"Netlify: Referrer-Policy no-referrer obligatoire: {private_path}")
        if values.get("Pragma") != "no-cache":
            errors.append(f"Netlify: Pragma no-cache obligatoire: {private_path}")
        robots = str(values.get("X-Robots-Tag") or "").lower()
        for token in ("noindex", "nofollow", "noarchive"):
            if token not in robots:
                errors.append(f"X-Robots-Tag {token} requis: {private_path}")

    redirects = data.get("redirects") or []
    alias_expectations = {
        f"/{name}": f"/projets/projet-nova/{name}"
        for name in REQUIRED_NOVA_LEGACY_ALIASES
    }
    alias_expectations.update({
        "/administration": "/admin/sinjira/",
        "/administration.html": "/admin/sinjira/",
    })
    route_map: dict[str, dict] = {}
    for rule in redirects:
        source = str(rule.get("from") or "")
        if source in route_map:
            errors.append(f"Redirection Netlify dupliquee: {source}")
        route_map[source] = rule

    for source, destination in sorted(alias_expectations.items()):
        rule = route_map.get(source)
        if rule is None or rule.get("to") != destination or rule.get("status") != 301:
            errors.append(f"Alias historique Netlify absent ou incorrect: {source}")
        if destination.startswith("/projets/projet-nova/"):
            destination_rel = Path(destination.lstrip("/"))
            if not (ROOT / destination_rel).is_file() or not relative_path_allowed(destination_rel):
                errors.append(f"Destination d'alias Nova absente du perimetre public: {source}")

    # Les 404 techniques doivent etre evalues avant toute redirection publique.
    if {str(rule.get("from")) for rule in redirects[:6]} != REQUIRED_TECHNICAL_404S:
        errors.append("Les six 404 techniques doivent preceder les alias publics.")
    for rule in redirects:
        unsupported = sorted(set(rule) & {"query", "conditions", "headers", "signed"})
        if unsupported:
            errors.append(
                "Redirection Netlify non sérialisable dans l’artefact autonome: "
                + str(rule.get("from") or "<sans from>")
                + " (" + ", ".join(unsupported) + ")"
            )
    observed = {
        rule.get("from")
        for rule in redirects
        if rule.get("to") == "/404.html"
        and rule.get("status") == 404
        and rule.get("force") is True
    }
    missing = sorted((REQUIRED_TECHNICAL_404S | SUPPLEMENTAL_404S) - observed)
    if missing:
        errors.append("Redirections 404 techniques absentes: " + ", ".join(missing))

    return errors



def public_symlink_errors(root: Path = ROOT) -> list[str]:
    """Fail-closed: aucun lien symbolique ne doit traverser le périmètre public.

    copy2() suit les liens de fichiers par défaut, même si le chemin
    semble autorisé par l'allowlist. Les liens de répertoires sont également
    refusés, y compris lorsqu'un rglob ne les parcourt pas.
    """
    errors: list[str] = []
    for dirname in PUBLIC_DIRS:
        directory = root / dirname
        if directory.is_symlink():
            errors.append(f"Lien symbolique interdit à la racine publique: {dirname}")
            continue
        if not directory.is_dir():
            continue
        for current, subdirs, filenames in os.walk(directory, followlinks=False):
            for name in (*subdirs, *filenames):
                source = Path(current) / name
                if source.is_symlink():
                    errors.append(
                        f"Lien symbolique interdit dans le périmètre public: "
                        f"{source.relative_to(root).as_posix()}"
                    )

    for source in root.iterdir():
        if not source.is_symlink() or source.name in PUBLIC_DIRS:
            continue
        if source.name in PUBLIC_ROOT_DENY:
            continue
        if source.name in PUBLIC_ROOT_EXACT or source.suffix.lower() in PUBLIC_ROOT_SUFFIXES:
            errors.append(
                f"Lien symbolique interdit à la racine publique: {source.name}"
            )
    return sorted(set(errors))


def public_output_entry_errors(root: Path) -> list[str]:
    """Inspecter les types d'entrées avant toute lecture de contenu.
    
    Contrairement au contrôle des sources, aucun lien n'est admissible
    dans l'artefact final, même hors des sous-arbres publics approuvés.
    """
    errors: list[str] = []
    try:
        if not stat.S_ISDIR(root.lstat().st_mode):
            return ["Racine du publish non régulière ou symbolique."]
        pending = [root]
        while pending:
            directory = pending.pop()
            for entry in directory.iterdir():
                info = entry.lstat()
                rel = entry.relative_to(root).as_posix()
                if stat.S_ISDIR(info.st_mode):
                    pending.append(entry)
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    errors.append(f"Entrée non régulière ou liée dans le publish: {rel}")
    except OSError as exc:
        errors.append(f"Inspection du publish impossible: {type(exc).__name__}")
    return sorted(set(errors))


# Ces quatre dossiers sont explicitement réservés aux builds éphémères dans
# les workflows CI, Netlify et Pages. Ne jamais assouplir ce garde-fou en
# autorisant indistinctement les dossiers commençant par un underscore.
SAFE_CHECKOUT_OUTPUT_DIRS = frozenset({
    "_site",
    "_preview_site",
    "_pages_site",
    "_containment_site",
})


def output_location_error(output: Path) -> str | None:
    """Refuser tout effacement de source ; autoriser les seuls builds CI connus."""
    original = Path(os.path.abspath(output))
    if original.is_symlink():
        return f"Sortie symbolique refusée: {original}"
    resolved = original.resolve()
    if resolved == ROOT or (
        ROOT in resolved.parents
        and (resolved.parent != ROOT or resolved.name not in SAFE_CHECKOUT_OUTPUT_DIRS)
    ):
        return (
            f"Sortie située dans les sources Git interdite: {resolved}; "
            "seuls les quatre dossiers de build publics dédiés sont admis "
            "directement à la racine du dépôt."
        )
    return None


def self_test_public_filesystem_boundary() -> list[str]:
    """Fixtures autonomes : fuite symlink, dotfiles, secrets et sortie sûre."""
    errors: list[str] = []

    # Tester aussi la confidentialité des données publiques sans données réelles.
    safe_payload = {"version": "2", "questions": [{"responseScale": ["oui", "non"]}]}
    if public_data_payload_violations(safe_payload):
        errors.append("Auto-test JSON: questionnaire public légitime refusé")
    forbidden_payloads = (
        {"entries": [{"email": "essai@example.org"}]},
        {"entries": [{"user_id": "exemple", "choix": "oui"}]},
        {"entries": [{"vote": "choix-A"}]},
        {"source": "contact@exemple.org"},
        {"nested": {"responses": [{"anonymous": False}]}},
    )
    for index, fixture in enumerate(forbidden_payloads, 1):
        if not public_data_payload_violations(fixture):
            errors.append(f"Auto-test JSON: divulgation synthétique non refusée #{index}")

    # Le parseur standard conserve seulement la dernière valeur d'une clé.
    # Refuser tout doublon, y compris les clés imbriquées et échappées, avant
    # de copier le JSON brut vers le site public.
    ambiguous_json = (
        '{"label":"synthetic@example.org","label":"public"}',
        '{"nested":{"label":"first","label":"second"}}',
        r'{"label":"first","\u006cabel":"second"}',
        '{"value":NaN}',
        '{"value":Infinity}',
        '{"value":-Infinity}',
        '{"invalid":}',
    )
    for index, raw in enumerate(ambiguous_json, 1):
        try:
            strict_public_json(raw)
        except ValueError:
            pass
        else:
            errors.append(f"Auto-test JSON: document ambigu non refusé #{index}")
    if strict_public_json('{"label":"public","nested":{"label":"other"}}') != {
        "label": "public", "nested": {"label": "other"}
    }:
        errors.append("Auto-test JSON: objets distincts légitimes refusés")

    # Recontrôler les fichiers produits, pas uniquement les objets en mémoire.
    with tempfile.TemporaryDirectory(prefix="sinjira-public-json-") as tmp:
        artifact = Path(tmp)
        for rel in PROJECT_NOVA_PUBLIC_DATA_JSON:
            file = artifact / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('{"label":"public"}', encoding="utf-8")
        if public_data_json_errors(artifact):
            errors.append("Auto-test JSON: artefact public valide refusé")
        target = artifact / sorted(PROJECT_NOVA_PUBLIC_DATA_JSON)[0]
        target.write_text('{"label":"synthetic@example.org","label":"public"}', encoding="utf-8")
        issues = public_data_json_errors(artifact)
        if len(issues) != 1 or "JSON public illisible" not in issues[0]:
            errors.append("Auto-test JSON: artefact ambigu non refusé")
        if any("synthetic@example.org" in issue for issue in issues):
            errors.append("Auto-test JSON: contenu confidentiel dans le diagnostic")

    rejected = (
        # Les extensions Web légitimes ne rendent jamais un dotfile public.
        # Cette règle s'applique aussi à la racine du dépôt, où l'ancienne
        # allowlist acceptait un fichier comme .internal.js.
        ".internal.js",
        ".private.html",
        ".credentials.css",
        ".debug.mjs",
        ".archive.webp",
        ".SECRET.JS",
        ".hidden.webmanifest",
        "projets/projet-nova/.gitignore",
        "projets/projet-nova/data/sondage-reponses.json",
        "projets/projet-nova/official/reference/notes-privees.md",
        "projets/sinjira/romans/export-membres.json",
        "projets/sinjira/jeux/reponses-joueurs.json",
        "projets/projet-nova/data/votes-individuels.json",
        "projets/projet-nova/data/export-utilisateurs.json",
        "projets/projet-nova/data/nouveau-fichier-non-revu.json",
        "projets/projet-nova/data/sauvegarde.html",
        "projets/projet-nova/data/debug.js",
        "projets/projet-nova/data/visuel.svg",
        "projets/projet-nova/data/export-interne.pdf",
        "projets/projet-nova/data/archive/registre.xml",
        "projets/projet-nova/.nojekyll",
        "projets/projet-nova/assets/.env",
        "projets/sinjira/.private/settings.json",
        "projets/sinjira/jeux/backup.sql",
        "projets/sinjira/logiciels/debug.log",
        "projets/sinjira/logiciels/logiciel-unrevu.zip",
        "projets/sinjira/logiciels/archive-sources.tar.gz",
        "projets/sinjira/jeux/code-source.ts",
        "projets/sinjira/jeux/composant.tsx",
        "projets/sinjira/jeux/secret-en-csv.csv",
        "projets/sinjira/romans/notes-privees.md",
        "projets/sinjira/jeux/rapport.txt",
        "projets/sinjira/jeux/Makefile",
        "assets/sources/app.ts",
        "assets/private.json",
        "security/candidates/private.mjs",
        "assets/security/private.js",
        "projets/sinjira/SECURITY/private.html",
        "projets/sinjira/jeux/tools/private.js",
        "assets/fichier-archives.zip",
        "projets/autre-projet/notes-interne.md",
        "projets/autre-projet/sauvegarde.csv",
        "projets/autre-projet/sources.zip",
        "assets/js/main.js.map",
        "assets/private.key",
        "compte/config.toml",
        "admin/.env.production",
        "app/keys.pem",
        ".well-known/.secrets",
        ".well-known/admin.json",
    )
    accepted = (
        ".well-known/security.txt",
        ".nojekyll",
        "CNAME",
        "assets/js/site.js",
        "compte/index.html",
        "projets/projet-nova/index.html",
        "projets/projet-nova/data/boussole-partis-2026.json",
        "projets/projet-nova/data/sondage-citoyen-v1.json",
        "projets/projet-nova/official/reference/programme.md",
        "projets/projet-nova/data/actualites.json",
        "projets/projet-nova/data/sources.json",
        "projets/sinjira/romans/index.html",
    )
    for rel in rejected:
        if relative_path_allowed(Path(rel)):
            errors.append(f"Auto-test publication : chemin technique accepté: {rel}")
    for rel in accepted:
        if not relative_path_allowed(Path(rel)):
            errors.append(f"Auto-test publication : chemin public refusé: {rel}")

    with tempfile.TemporaryDirectory(prefix="sinjira-public-boundary-") as tmp:
        base = Path(tmp)
        root = base / "source"
        (root / "assets").mkdir(parents=True)
        (root / "compte").mkdir(parents=True)
        (root / "index.html").write_text("public", encoding="utf-8")
        private = base / "private.env"
        private.write_text("never publish", encoding="utf-8")
        (root / "assets" / "leak.js").symlink_to(private)
        (root / "compte" / "escape").symlink_to(base, target_is_directory=True)
        (root / "cover.png").symlink_to(private)
        (root / "docs").symlink_to(base, target_is_directory=True)
        observed = public_symlink_errors(root)
        for path in ("assets/leak.js", "compte/escape", "cover.png"):
            if not any(path in error for error in observed):
                errors.append(f"Auto-test sécurité publication: lien non détecté: {path}")
        if any("docs" in error for error in observed):
            errors.append("Auto-test sécurité publication: exclusion privée incorrecte")
        if output_location_error(base / "public") is not None:
            errors.append("Auto-test sécurité publication: sortie externe légitime refusée")

    for dirname in sorted(SAFE_CHECKOUT_OUTPUT_DIRS):
        path = ROOT / dirname
        if output_location_error(path) is not None:
            errors.append(f"Auto-test sécurité publication: build CI légitime refusé: {path}")

    forbidden_outputs = (
        ROOT,
        ROOT / "assets",
        ROOT / "assets" / "danger",
        ROOT / "scripts",
        ROOT / "_site" / "nested",
        ROOT / "_site_old",
        ROOT / "_preview_site-bak",
        ROOT / "_containment_site_private",
        ROOT / "_pages_site" / "nested",
    )
    for path in forbidden_outputs:
        if output_location_error(path) is None:
            errors.append(f"Auto-test sécurité publication: destruction non refusée: {path}")

    with tempfile.TemporaryDirectory(prefix="sinjira-output-symlink-") as tmp:
        # Tester un alias externe sans manipuler l'artefact _site du dépôt.
        outside_alias = Path(tmp) / "output"
        outside_alias.symlink_to(ROOT / "scripts", target_is_directory=True)
        if output_location_error(outside_alias) is None:
            errors.append("Auto-test sécurité publication: alias symbolique non refusé")
    return errors


def validate_plan() -> list[str]:
    errors: list[str] = []
    # Interdire la restauration accidentelle d'un PDF restreint dans la publication.
    if PUBLIC_APPROVED_PDFS & PUBLIC_QUARANTINED_RESTRICTED_PDFS:
        errors.append("Conflit entre PDF publics et ressources restreintes en quarantaine")
    if not PUBLIC_QUARANTINED_RESTRICTED_PDFS:
        errors.append("Inventaire de quarantaine P0 vide")

    release_sha = configured_release_sha()
    if release_sha and not re_full_git_sha(release_sha):
        errors.append(f"{RELEASE_SHA_ENV} doit être un SHA Git complet de 40 caractères hexadécimaux.")
    # Ne jamais poursuivre vers les lecteurs de contenu après un rejet de lien.
    source_errors = public_symlink_errors()
    if source_errors:
        return errors + source_errors
    errors.extend(validate_netlify_config())
    errors.extend(validate_vercel_config())
    errors.extend(validate_netlify_staging_workflow())
    errors.extend(public_data_json_errors())

    robots_path = ROOT / "robots.txt"
    if not robots_path.is_file():
        errors.append("robots.txt absent")
    else:
        robots_text = robots_path.read_text(encoding="utf-8", errors="strict")
        for route in sorted(REQUIRED_ROBOTS_DISALLOWS):
            if f"Disallow: {route}" not in robots_text:
                errors.append(f"robots.txt: exclusion requise absente: {route}")

    overlap = sorted(set(PUBLIC_DIRS) & set(FORBIDDEN_DIRS))
    if overlap:
        errors.append("Répertoires à la fois publics et interdits: " + ", ".join(overlap))

    for rel in REQUIRED_PUBLIC_PATHS:
        source = ROOT / rel
        if not source.is_file():
            errors.append(f"Fichier public requis absent: {rel}")
        elif not relative_path_allowed(Path(rel)):
            errors.append(f"Fichier public requis hors allowlist: {rel}")

    for forbidden in FORBIDDEN_DIRS:
        if relative_path_allowed(Path(forbidden) / "probe.txt"):
            errors.append(f"Répertoire technique autorisé par erreur: {forbidden}/")

    for runtime_dir in sorted(RESTRICTED_RUNTIME_DIRS):
        for probe in ("README.md", "config.json", "secret.env", "schema.sql"):
            if relative_path_allowed(Path(runtime_dir) / probe):
                errors.append(
                    f"Artefact non web autorisé par erreur dans {runtime_dir}/: {probe}"
                )

    for rel in sorted(SINJIRA_PUBLIC_DOCUMENTS):
        source = ROOT / rel
        if not source.is_file():
            errors.append(f"Document SINJIRA public allowlisté absent: {rel.as_posix()}")
        elif not relative_path_allowed(rel):
            errors.append(f"Document SINJIRA public allowlisté refusé: {rel.as_posix()}")

    sinjira_documents_root = ROOT / SINJIRA_DOCUMENTS_DIR
    if sinjira_documents_root.is_dir():
        for source in sorted(sinjira_documents_root.rglob("*")):
            if not source.is_file():
                continue
            rel = source.relative_to(ROOT)
            if rel not in SINJIRA_PUBLIC_DOCUMENTS and relative_path_allowed(rel):
                errors.append(
                    f"Document SINJIRA non allowlisté publiable par erreur: {rel.as_posix()}"
                )

    # L'ancienne démo 82 pages ne fait plus partie de l'allowlist publique.
    # La nouvelle validation 62 pages n'est pas publiée : ne pas faire passer
    # une absence d'octets ou une URL absente pour une erreur de publication.
    manifest_path = ROOT / "projets/sinjira/romans/livre-1-release.json"
    try:
        release = json.loads(manifest_path.read_text(encoding="utf-8", errors="strict"))
        demo = release.get("demo", {})
        if (demo.get("sha256") != LIVRE1_DEMO_VALIDATION_SHA256
                or demo.get("pages") != 62
                or demo.get("public_path") is not None
                or demo.get("publication_state") != "not_published_pending_binary_upload"):
            errors.append("Démo Livre I : contrat de non-publication ou empreinte SHA-256 incorrects.")
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError, TypeError):
        errors.append("Démo Livre I: manifeste de publication illisible.")

    demo_master = ROOT / LIVRE1_DEMO_PUBLIC_PATH
    if demo_master.exists():
        errors.append("L'ancien PDF de démonstration 82 pages ne doit plus être publié.")
    if relative_path_allowed(LIVRE1_DEMO_PUBLIC_PATH):
        errors.append("L'ancienne démo ne doit plus figurer dans l'allowlist publique.")

    for private_probe in (
        Path("projets/sinjira/documents/SINJIRA_LIVRE_I_LA_CENDRE_DU_JUGEMENT.pdf"),
        Path("projets/sinjira/documents/SINJIRA_Livre_01_La_Cendre_du_Jugement.pdf"),
        Path("projets/sinjira/documents/SINJIRA_Livre_01_La_Cendre_du_Jugement_MAITRE_OFFICIEL.pdf"),
        Path("projets/sinjira/documents/Livre_01_La_Cendre_du_Jugement.pdf"),
    ):
        if relative_path_allowed(private_probe):
            errors.append(
                f"Master/intégrale Livre I autorisé par erreur: {private_probe.as_posix()}"
            )

    if root_file_allowed(ROOT / "script.js"):
        errors.append("Script racine legacy script.js autorisé par erreur.")

    for name in (
        "README.md",
        "AI_TRANSPARENCY.md",
        "ASSISTANT_GOVERNANCE.md",
        "SUPABASE_V24_1_A_APPLIQUER.md",
        "VERIFICATION_AVANT_PUBLICATION.md",
    ):
        if root_file_allowed(ROOT / name):
            errors.append(f"Document technique racine autorisé par erreur: {name}")

    for rel in (
        Path("assets/icons/README.md"),
        Path("projets/projet-nova/official/versions/V320/V320_GITHUB_PUBLICATION_RECEIPT.json"),
        Path("projets/projet-nova/data/modele_comptabilite.csv"),
        Path("projets/projet-nova/data/modele_rencontres.csv"),
        Path("projets/projet-nova/official/versions/V320/V320_REGISTRE_ANTI_CONTOURNEMENT_MODELE.csv"),
        Path("projets/projet-nova/official/versions/V320/V320_VALIDATION_REPORT.md"),
        Path("projets/projet-nova/README.md"),
        Path("projets/projet-nova/SHA256SUMS.txt"),
        Path("projets/projet-nova/README.md"),
        Path("projets/projet-nova/VERIFICATION_AVANT_PUBLICATION.md"),
        Path("projets/projet-nova/netlify.toml"),
        Path("projets/sinjira/codex/livre-i-delivery-contract.json"),
        Path("projets/sinjira/codex/livre-i-source-artifacts-2026-09-15.json"),
        Path("projets/sinjira/romans/livre-1-release.json"),
    ):
        if relative_path_allowed(rel):
            errors.append(f"Artefact technique sous-arbre autorisé par erreur: {rel.as_posix()}")

    for rel in (
        Path("projets/projet-nova/PROPOSITIONS_PUBLIQUES.md"),
        Path("projets/projet-nova/documents.json"),
        Path("projets/projet-nova/data/actualites.json"),
        Path("projets/projet-nova/data/sources.json"),
        Path("projets/projet-nova/official/reference/corpus.md"),
        Path("projets/projet-nova/official/reference/statuts.md"),
        Path("projets/projet-nova/official/reference/programme.md"),
        Path("projets/projet-nova/official/reference/finances.md"),
    ):
        if (ROOT / rel).is_file() and not relative_path_allowed(rel):
            errors.append(f"Référence publique Projet Nova exclue par erreur: {rel.as_posix()}")

    sources_manifest = ROOT / "projets/projet-nova/data/sources.json"
    if sources_manifest.is_file():
        try:
            manifest = json.loads(sources_manifest.read_text(encoding="utf-8", errors="strict"))
            documents = manifest.get("documents") or {}
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"Manifeste sources Projet Nova illisible: {exc}")
            documents = {}

        for key, document in documents.items():
            parts_manifest = document.get("parts") if isinstance(document, dict) else None
            if not isinstance(parts_manifest, list) or not parts_manifest:
                errors.append(f"Source Projet Nova sans parts: {key}")
                continue
            for part in parts_manifest:
                source_path = part.get("path") if isinstance(part, dict) else None
                if not isinstance(source_path, str) or not source_path.strip():
                    errors.append(f"Source Projet Nova invalide: {key}")
                    continue
                rel = Path("projets/projet-nova") / source_path
                source_file = ROOT / rel
                if not source_file.is_file():
                    errors.append(f"Source Projet Nova absente: {rel.as_posix()}")
                    continue
                if not relative_path_allowed(rel):
                    errors.append(f"Source Projet Nova hors allowlist: {rel.as_posix()}")
                    continue

                expected_sha = part.get("sha256") if isinstance(part, dict) else None
                if not isinstance(expected_sha, str) or not re_full_sha256(expected_sha):
                    errors.append(f"SHA-256 Projet Nova absent ou invalide: {rel.as_posix()}")
                    continue
                actual_sha = hashlib.sha256(source_file.read_bytes()).hexdigest()
                if actual_sha != expected_sha.lower():
                    errors.append(
                        f"SHA-256 Projet Nova incohérent: {rel.as_posix()} "
                        f"(manifest={expected_sha.lower()}, actuel={actual_sha})"
                    )

    sitemap_path = ROOT / "sitemap.xml"
    if sitemap_path.is_file():
        try:
            root = ET.parse(sitemap_path).getroot()
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locs = [
                (node.text or "").strip()
                for node in root.findall(".//sm:loc", ns)
                if (node.text or "").strip()
            ]
        except (ET.ParseError, OSError) as exc:
            errors.append(f"Sitemap illisible: {exc}")
            locs = []

        if not locs:
            errors.append("Sitemap public vide ou illisible.")

        for url in locs:
            try:
                rel = sitemap_source_path(url)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not relative_path_allowed(rel):
                errors.append(f"URL sitemap hors allowlist Netlify: {url} -> {rel.as_posix()}")
                continue
            if not (ROOT / rel).is_file():
                errors.append(f"URL sitemap sans fichier source: {url} -> {rel.as_posix()}")

    return errors



def build(
    output: Path,
    deploy_context: str | None = None,
    standalone_netlify: bool = False,
) -> None:
    errors = validate_plan()
    if errors:
        raise SystemExit("\n".join(errors))

    location_error = output_location_error(output)
    if location_error is not None:
        raise SystemExit(location_error)
    output = output.resolve()

    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    for name in PUBLIC_DIRS:
        source_root = ROOT / name
        if not source_root.is_dir():
            continue
        for source in source_root.rglob("*"):
            if not source.is_file():
                continue
            rel = source.relative_to(ROOT)
            if not relative_path_allowed(rel):
                continue
            destination = output / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            if is_private_html(rel):
                content = source.read_text(encoding="utf-8", errors="strict")
                secured = harden_private_html(rel, content, load_netlify_config())
                destination.write_text(secured, encoding="utf-8")

    for source in ROOT.iterdir():
        if not source.is_file():
            continue
        if root_file_allowed(source):
            destination = output / source.name
            shutil.copy2(source, destination)
            rel = Path(source.name)
            if is_private_html(rel):
                content = source.read_text(encoding="utf-8", errors="strict")
                secured = harden_private_html(rel, content, load_netlify_config())
                destination.write_text(secured, encoding="utf-8")

    # Sur la branche de sources Pages, .nojekyll doit être absent pour que
    # la configuration d'exclusion Jekyll soit appliquée en urgence.
    # Sur l'artefact isolé _site, il doit au contraire être présent pour
    # que GitHub Pages ne retransforme pas les fichiers Web déjà contrôlés.
    (output / ".nojekyll").write_text("", encoding="utf-8")

    context = (
        deploy_context if deploy_context is not None else os.environ.get("CONTEXT", "")
    ).strip()
    metadata = release_metadata(context)
    if metadata is not None:
        release_path = output / RELEASE_METADATA_PATH
        release_path.parent.mkdir(parents=True, exist_ok=True)
        release_path.write_text(
            json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    if standalone_netlify:
        (output / "_headers").write_text(
            render_standalone_headers(context),
            encoding="utf-8",
        )
        (output / "_redirects").write_text(
            render_standalone_redirects(),
            encoding="utf-8",
        )
    elif context == DEPLOY_PREVIEW_CONTEXT:
        (output / "_headers").write_text(PREVIEW_HEADERS, encoding="utf-8")


def validate_output(
    output: Path,
    deploy_context: str | None = None,
    standalone_netlify: bool = False,
) -> list[str]:
    # Refuser la racine et chaque entrée AVANT resolve(), read_text() et parse().
    errors = public_output_entry_errors(output)
    if errors:
        return errors
    output = output.resolve()
    context = (
        deploy_context if deploy_context is not None else os.environ.get("CONTEXT", "")
    ).strip()
    headers_path = output / "_headers"
    redirects_path = output / "_redirects"
    release_path = output / RELEASE_METADATA_PATH
    expected_release_metadata = release_metadata(context)

    if expected_release_metadata is None:
        if release_path.exists():
            errors.append("Marqueur release.json inattendu sans SHA source configuré.")
    elif not release_path.is_file():
        errors.append("Marqueur .well-known/release.json requis absent du publish.")
    else:
        try:
            observed_release_metadata = strict_public_json(
                release_path.read_text(encoding="utf-8", errors="strict")
            )
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            errors.append(f"Marqueur release.json illisible: {type(exc).__name__}")
        else:
            if observed_release_metadata != expected_release_metadata:
                errors.append("Marqueur release.json incohérent avec le SHA/contexte de build.")

    expected_headers: str | None = None
    if standalone_netlify:
        expected_headers = render_standalone_headers(context)
    elif context == DEPLOY_PREVIEW_CONTEXT:
        expected_headers = PREVIEW_HEADERS

    if expected_headers is None:
        if headers_path.exists():
            errors.append("Fichier _headers inattendu dans ce contexte.")
    elif not headers_path.is_file():
        errors.append("Fichier _headers requis absent du publish.")
    elif headers_path.read_text(encoding="utf-8", errors="strict") != expected_headers:
        errors.append("Fichier _headers du publish inattendu.")

    if standalone_netlify:
        expected_redirects = render_standalone_redirects()
        if not redirects_path.is_file():
            errors.append("Fichier _redirects requis absent de l’artefact Netlify autonome.")
        elif redirects_path.read_text(encoding="utf-8", errors="strict") != expected_redirects:
            errors.append("Fichier _redirects de l’artefact Netlify autonome inattendu.")
    elif redirects_path.exists():
        errors.append("Fichier _redirects inattendu hors artefact Netlify autonome.")

    errors.extend(public_data_json_errors(output))

    for forbidden in FORBIDDEN_DIRS:
        if (output / forbidden).exists():
            errors.append(f"Répertoire technique présent dans le publish: {forbidden}/")

    for rel in REQUIRED_PUBLIC_PATHS:
        if not (output / rel).is_file():
            errors.append(f"Fichier public requis absent du publish: {rel}")

    for published in output.rglob("*"):
        if not published.is_file():
            continue
        rel = published.relative_to(output)
        if rel.as_posix() in GENERATED_NETLIFY_FILES:
            if rel == Path("_headers") and expected_headers is not None:
                continue
            if rel == Path("_redirects") and standalone_netlify:
                continue
        # Uniquement le reçu généré et comparé aux métadonnées exactes ci-dessus.
        if rel == RELEASE_METADATA_PATH and expected_release_metadata is not None:
            continue
        if not relative_path_allowed(rel):
            errors.append(f"Fichier hors allowlist présent dans le publish: {rel.as_posix()}")
        if is_private_html(rel):
            try:
                errors.extend(private_csp_output_errors(
                    rel, published.read_text(encoding="utf-8", errors="strict"),
                    load_netlify_config(),
                ))
            except (OSError, UnicodeError, ValueError) as exc:
                errors.append(f"{rel}: impossible de vérifier la CSP meta: {exc}")

    sitemap_path = output / "sitemap.xml"
    if sitemap_path.is_file():
        try:
            root = ET.parse(sitemap_path).getroot()
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locs = [
                (node.text or "").strip()
                for node in root.findall(".//sm:loc", ns)
                if (node.text or "").strip()
            ]
        except (ET.ParseError, OSError) as exc:
            errors.append(f"Sitemap du publish illisible: {exc}")
            locs = []

        for url in locs:
            try:
                rel = sitemap_source_path(url)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not (output / rel).is_file():
                errors.append(f"URL sitemap absente du publish: {url} -> {rel.as_posix()}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Construire le publish directory public Netlify.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="Valider l'allowlist sans conserver de fichiers.")
    parser.add_argument("--self-test-security", action="store_true", help="Auto-tester les frontières symlink/sortie sans publier.")
    parser.add_argument(
        "--standalone-netlify",
        action="store_true",
        help="Embarquer _headers et _redirects dans _site pour un déploiement Netlify autonome.",
    )
    parser.add_argument(
        "--security-containment",
        action="store_true",
        help=(
            "Confinement GitHub Pages uniquement: construit l’artefact public isolé "
            "sans configuration Netlify; les masters restent strictement validés."
        ),
    )
    args = parser.parse_args()

    if args.self_test_security:
        errors = self_test_public_filesystem_boundary()
        for error in errors:
            print("ECHEC: " + error)
        if errors:
            return 1
        print("OK: auto-tests chemins publics, fichiers cachés, symlinks et sorties destructives.")
        return 0

    if args.security_containment and args.standalone_netlify:
        print("ECHEC: --security-containment est interdit avec --standalone-netlify.")
        return 1

    errors = validate_plan()
    if errors:
        print(f"ECHEC: {len(errors)} problème(s) dans le plan de publication Netlify.")
        for error in errors:
            print("- " + error)
        return 1

    if args.check and args.security_containment:
        with tempfile.TemporaryDirectory(prefix="sinjira-pages-containment-") as tmp:
            containment_output = Path(tmp) / "_site"
            build(
                containment_output,
                deploy_context="production",
            )
            containment_errors = validate_output(
                containment_output,
                deploy_context="production",
            )
            if containment_errors:
                print(
                    f"ECHEC: {len(containment_errors)} problème(s) "
                    "dans l’artefact de confinement GitHub Pages."
                )
                for error in containment_errors:
                    print("- " + error)
                return 1
            if (containment_output / "_headers").exists() or (containment_output / "_redirects").exists():
                print("ECHEC: le confinement GitHub Pages ne doit pas embarquer _headers/_redirects.")
                return 1
            file_count = sum(
                1 for path in containment_output.rglob("*") if path.is_file()
            )
        print(
            "OK confinement GitHub Pages: artefact public isolé vérifié; "
            f"{file_count} fichiers; frontière Livre I et démo non publiée vérifiées."
        )
        return 0

    if args.check:
        with tempfile.TemporaryDirectory(prefix="sinjira-netlify-public-") as tmp:
            root = Path(tmp)

            production_output = root / "production" / "_site"
            build(production_output, deploy_context="production")
            production_errors = validate_output(
                production_output,
                deploy_context="production",
            )
            if production_errors:
                print(f"ECHEC: {len(production_errors)} problème(s) dans le publish Netlify production temporaire.")
                for error in production_errors:
                    print("- " + error)
                return 1

            preview_output = root / "deploy-preview" / "_site"
            build(preview_output, deploy_context=DEPLOY_PREVIEW_CONTEXT)
            preview_errors = validate_output(
                preview_output,
                deploy_context=DEPLOY_PREVIEW_CONTEXT,
            )
            if preview_errors:
                print(f"ECHEC: {len(preview_errors)} problème(s) dans le deploy preview Netlify temporaire.")
                for error in preview_errors:
                    print("- " + error)
                return 1

            standalone_output = root / "standalone-production" / "_site"
            build(
                standalone_output,
                deploy_context="production",
                standalone_netlify=True,
            )
            standalone_errors = validate_output(
                standalone_output,
                deploy_context="production",
                standalone_netlify=True,
            )
            if standalone_errors:
                print(f"ECHEC: {len(standalone_errors)} problème(s) dans l’artefact Netlify autonome.")
                for error in standalone_errors:
                    print("- " + error)
                return 1

            standalone_preview_output = root / "standalone-preview" / "_site"
            build(
                standalone_preview_output,
                deploy_context=DEPLOY_PREVIEW_CONTEXT,
                standalone_netlify=True,
            )
            standalone_preview_errors = validate_output(
                standalone_preview_output,
                deploy_context=DEPLOY_PREVIEW_CONTEXT,
                standalone_netlify=True,
            )
            if standalone_preview_errors:
                print(
                    f"ECHEC: {len(standalone_preview_errors)} problème(s) "
                    "dans l’artefact Netlify autonome preview."
                )
                for error in standalone_preview_errors:
                    print("- " + error)
                return 1

            file_count = sum(1 for path in production_output.rglob("*") if path.is_file())
            standalone_file_count = sum(
                1 for path in standalone_output.rglob("*") if path.is_file()
            )
        print(
            "OK publication Netlify: builds dépôt + artefacts autonomes production/preview vérifiés; "
            f"{file_count} fichiers publics via build dépôt; "
            f"{standalone_file_count} fichiers dans l’artefact autonome; "
            "_headers/_redirects embarqués; preview noindex; "
            "répertoires techniques exclus; sitemap couvert."
        )
        return 0

    build(
        args.output,
        standalone_netlify=args.standalone_netlify,
    )
    output_errors = validate_output(
        args.output,
        standalone_netlify=args.standalone_netlify,
    )
    if output_errors:
        print(f"ECHEC: {len(output_errors)} problème(s) dans le publish Netlify.")
        for error in output_errors:
            print("- " + error)
        return 1
    mode = "autonome" if args.standalone_netlify else "lié au dépôt"
    if args.security_containment:
        mode = "confinement sécurité GitHub Pages (masters strictement validés)"
    print(
        f"OK publication Netlify {mode} construite et vérifiée dans {args.output.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
