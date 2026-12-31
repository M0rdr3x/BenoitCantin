#!/usr/bin/env python3
from pathlib import Path
from urllib.parse import urlparse
import re
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
TEXT_LIMITS = {".js": 550_000, ".css": 550_000, ".html": 650_000}
IMAGE_LIMIT = 1_500_000
HOME_CARD_IMAGE_TOTAL_LIMIT = 200_000
HOME_THUMBNAIL_LIMIT = 100_000
EXCLUDED_DIRS = {".git", "node_modules", ".venv", "dist", "build"}
CRITICAL_PAGES = [
    ROOT / "index.html",
    ROOT / "projets" / "sinjira" / "index.html",
    ROOT / "projets" / "sinjira" / "registre" / "index.html",
    ROOT / "projets" / "projet-nova" / "index.html",
]


def iter_files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        yield path


def resolve_asset(page: Path, value: str) -> Path | None:
    parsed = urlparse(value)
    if parsed.scheme or parsed.netloc or value.startswith("data:"):
        return None
    clean = parsed.path
    if clean.startswith("/"):
        return ROOT / clean.lstrip("/")
    return (page.parent / clean).resolve()


def main() -> int:
    errors = []

    # Les budgets texte s’appliquent à tout le runtime versionné.
    for path in iter_files():
        limit = TEXT_LIMITS.get(path.suffix.lower())
        if limit and path.stat().st_size > limit:
            errors.append(
                f"{path.relative_to(ROOT)}: {path.stat().st_size:,} octets dépasse le budget de {limit:,}."
            )

    # Pour les images, on contrôle les actifs réellement chargés par les pages
    # critiques plutôt que des archives/documentations qui ne pénalisent pas le web.
    image_refs = set()
    for page in CRITICAL_PAGES:
        if not page.exists():
            continue
        html = page.read_text("utf-8", errors="ignore")
        for value in re.findall(r"<img\b[^>]*\bsrc=[\"']([^\"']+)", html, flags=re.I):
            asset = resolve_asset(page, value)
            if asset and asset.suffix.lower() in {".webp", ".avif", ".png", ".jpg", ".jpeg"}:
                image_refs.add(asset)
    for asset in sorted(image_refs):
        if not asset.exists():
            errors.append(f"Actif image critique absent: {asset.relative_to(ROOT)}")
        elif asset.stat().st_size > IMAGE_LIMIT:
            errors.append(
                f"{asset.relative_to(ROOT)}: {asset.stat().st_size:,} octets dépasse le budget image critique de {IMAGE_LIMIT:,}."
            )

    home = (ROOT / "index.html").read_text("utf-8", errors="ignore")
    if 'data-disable-sinjira-assistant="true"' not in home:
        errors.append("index.html: l’assistant doit être explicitement désactivé sur l’accueil.")
    if '/assets/js/home-assistant-lazy-v24-5-2.js' in home or '/assets/js/sinjira-assistant.js' in home:
        errors.append("index.html: aucun runtime assistant ne doit être chargé sur l’accueil désactivé.")
    session_loader = ROOT / "assets" / "js" / "home-session-lazy-v24-5-1.js"
    if '/assets/js/home-session-lazy-v24-5-1.js?v=24.5.4' not in home:
        errors.append("index.html: loader session différé V24.5.4 absent.")
    if not session_loader.exists():
        errors.append("Loader session accueil absent.")
    else:
        session_text = session_loader.read_text("utf-8", errors="ignore")
        # Le contrat d'intention remplace les anciens écouteurs globaux.
        # La recette navigateur vérifie le comportement, pas seulement ces marqueurs.
        for marker in (
            "pointerdown", "focusin", "[data-sinjira-session-nav]",
            "if(isAccountTarget(event.target))loadSession()",
            "target.closest(selector)", "if(loaded)return",
            "removeEventListener(type,onIntent,true)",
            "setTimeout(loadSession,60000)", "syncOffline()",
            "document.visibilityState!=='hidden'", "navigator.onLine!==false",
            "function cancelTimer()", "if(!canLoad()){cancelTimer();return;}",
            "document.addEventListener('visibilitychange',reconcile)",
            "window.addEventListener('pagehide',suspend)",
            "window.addEventListener('pageshow',resume)",
        ):
            if marker not in session_text:
                errors.append(f"Loader session accueil: contrat d'intention absent: {marker}")
        for marker in ("'touchstart'", "'keydown'"):
            if marker in session_text:
                errors.append(f"Loader session accueil: écouteur global obsolète: {marker}")
    if re.search(r'<script\b[^>]*\bsrc=["\'][^"\']*/v19-session\.js(?:\?[^"\']*)?["\']', home, flags=re.I):
        errors.append("index.html: import direct du module session interdit.")

    script_count = len(re.findall(r"<script\b", home, flags=re.I))
    stylesheet_count = len(re.findall(r"<link\b[^>]*rel=[\"']stylesheet[\"']", home, flags=re.I))
    if script_count > 6:
        errors.append(f"index.html: {script_count} scripts; budget maximal 6.")
    if stylesheet_count > 7:
        errors.append(f"index.html: {stylesheet_count} feuilles de style; budget maximal 7.")

    manifest = json.loads((ROOT / "scripts/home_thumbnails_manifest.json").read_text("utf-8"))
    expected = {f"sinjira-{name}-home-{width}.webp"
                for name in ("registre", "jeux", "communaute") for width in (160, 336)}
    if set(manifest) != expected:
        errors.append("Manifeste des six miniatures incomplet.")
    for name in sorted(expected):
        asset = ROOT / "assets/media" / name
        if not asset.is_file():
            errors.append(f"Miniature manquante : {name}")
            continue
        data = asset.read_bytes()
        info = manifest.get(name, {})
        if (len(data) != info.get("bytes") or len(data) >= HOME_THUMBNAIL_LIMIT
                or hashlib.sha256(data).hexdigest() != info.get("sha256")
                or data[:4] != b"RIFF" or data[8:12] != b"WEBP"):
            errors.append(f"Miniature invalide ou modifiée : {name}")

    cards = re.findall(r'<a class="home-project".*?</a>', home, flags=re.I | re.S)
    expected_cards = ("/projets/sinjira/", "/projets/jeux/", "/projets/serveurs-jeux/")
    if len(cards) != len(expected_cards):
        errors.append(f"index.html: 3 cartes principales attendues, trouvé {len(cards)}.")
    else:
        card_image_bytes = 0
        for idx, card in enumerate(cards, start=1):
            if f'href="{expected_cards[idx - 1]}"' not in card:
                errors.append(f"index.html: destination de la carte {idx} incorrecte.")
            if idx > 1:
                symbol = re.search(r'<svg\b[^>]*class="portal-card-symbol"[^>]*>.*?</svg>', card, re.S)
                if (not symbol or len(symbol.group().encode("utf-8")) > 2048
                        or not all(token in symbol.group() for token in
                                   ('width="76"', 'height="76"', 'aria-hidden="true"'))
                        or re.search(r'<(?:script|image|foreignObject|use)\b|\b(?:href|src|on\w+)\s*=', symbol.group(), re.I)
                        or re.search(r'<img\b', card, re.I)):
                    errors.append(f"index.html: pictogramme local de la carte {idx} invalide.")
                continue
            image = re.search(r"<img\b[^>]*>", card, flags=re.I)
            if not image:
                errors.append(f"index.html: carte {idx} sans image.")
                continue
            tag = image.group(0)
            if 'loading="lazy"' not in tag:
                errors.append(f"index.html: image de la carte {idx} sans loading=lazy.")
            if 'decoding="async"' not in tag:
                errors.append(f"index.html: image de la carte {idx} sans decoding=async.")
            if 'fetchpriority="low"' not in tag:
                errors.append(f"index.html: image secondaire {idx} sans priorité basse.")
            if not re.search(r'\bwidth="[1-9]\d*"', tag) or not re.search(r'\bheight="[1-9]\d*"', tag):
                errors.append(f"index.html: dimensions de la carte {idx} manquantes.")
            src = re.search(r'\bsrc="([^"]+)"', tag)
            asset = resolve_asset(ROOT / "index.html", src.group(1)) if src else None
            if asset is None or not asset.is_file():
                errors.append(f"index.html: image locale de la carte {idx} absente.")
            else:
                candidates = [asset]
                srcset = re.search(r'\bsrcset="([^"]+)"', tag)
                if srcset:
                    for item in srcset.group(1).split(","):
                        candidate = resolve_asset(ROOT / "index.html", item.strip().split()[0])
                        if candidate is None or not candidate.is_file():
                            errors.append(f"index.html: variante de la carte {idx} manquante.")
                        else:
                            candidates.append(candidate)
                card_image_bytes += max(candidate.stat().st_size for candidate in candidates)
        print(f"Images des trois portails accueil : {card_image_bytes:,} octets.")
        if card_image_bytes > HOME_CARD_IMAGE_TOTAL_LIMIT:
            errors.append(f"index.html: poids cumulé des cartes {card_image_bytes:,} > {HOME_CARD_IMAGE_TOTAL_LIMIT:,} octets.")

    if errors:
        print(f"ECHEC budgets performance: {len(errors)} problème(s).")
        for error in errors:
            print("- " + error)
        return 1
    print(f"OK performance: {len(image_refs)} image(s) critiques, budgets texte et chargement différé de l’accueil sont sous contrôle.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
