#!/usr/bin/env python3
"""Contrat de l'accueil personnel : trois portails indépendants, SINJIRA conserve son emblème.

Les pages Nova historiques demeurent disponibles dans le dépôt pour archivage;
leur présence dans le projet ne doit plus être requise sur la page d'accueil.
"""
from html.parser import HTMLParser
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "index.html"
STYLE = ROOT / "assets/css/home-sinjira-only-v1.css"

FEATURE_LINKS = (
    "/projets/sinjira/",
    "/projets/jeux/",
    "/projets/serveurs-jeux/",
)


class HomeStructure(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.project_circles = []
        self.feature_cards = []
        self.navigation = []
        self.images = []
        self.css = []
        self._cosmos = 0
        self._stack = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        classes = set(data.get("class", "").split())
        if tag == "div" and "home-cosmos" in classes:
            self._cosmos += 1
        if tag == "a" and self._cosmos and "sinjira-orbit" in classes:
            self.project_circles.append(data.get("href"))
        if tag == "a" and "home-project" in classes:
            self.feature_cards.append(data.get("href"))
        if tag == "a":
            self.navigation.append(data.get("href"))
        if tag == "img":
            self.images.append(data.get("src"))
        if tag == "link" and data.get("rel") == "stylesheet":
            self.css.append(data.get("href"))
        # HTMLParser n'est pas un parseur de DOM complet; les sections de
        # l'orbite sont contrôlées directement par une sous-chaîne plus bas.


def main() -> int:
    errors = []
    if not HOME.is_file() or not STYLE.is_file():
        print("ECHEC: accueil ou feuille de style SINJIRA manquants.")
        return 1

    home = HOME.read_text("utf-8")
    css = STYLE.read_text("utf-8")
    parser = HomeStructure()
    parser.feed(home)

    if 'class="home-page home-sinjira-only"' not in home:
        errors.append("Classe d'isolation de la nouvelle page manquante.")
    if parser.project_circles != ["/projets/sinjira/"]:
        errors.append("Le cercle doit contenir un seul lien, vers SINJIRA.")
    if tuple(parser.feature_cards) != FEATURE_LINKS:
        errors.append("Les trois portails doivent figurer une seule fois, dans l’ordre prévu.")
    if 'data-personal-portals="v1"' not in home or 'data-portal-grid="v1"' not in home:
        errors.append("Marqueurs de séparation des portails absents.")
    for href in parser.navigation:
        if href and href.startswith("/projets/sinjira/jeux/"):
            errors.append("Ancienne destination de jeux sur l’accueil : " + href)
    if "nova" in home.casefold() or "boussole" in home.casefold():
        errors.append("Aucune présentation Nova/boussole ne doit rester sur l'accueil.")
    if any((url or "").startswith("/projets/projet-nova") for url in parser.navigation):
        errors.append("Un lien Nova est encore affiché sur l'accueil.")
    if not any("home-sinjira-only-v1.css" in href for href in parser.css):
        errors.append("Styles SINJIRA de l'accueil absents.")
    if any("v20-community-portals.css" in href for href in parser.css):
        errors.append("Ancienne feuille des six portails encore chargée sur l’accueil.")
    if 'class="home-direct-access" href="#univers-titre"' not in home or 'id="univers-titre" tabindex="-1"' not in home:
        errors.append("Accès direct aux trois portails absent ou non focalisable.")
    if 'style="--card-glow:' in home:
        errors.append("Les couleurs des cartes doivent rester dans le CSS externe.")
    for href in FEATURE_LINKS:
        if not (ROOT / href.strip("/") / "index.html").is_file():
            errors.append(f"Portail indépendant introuvable : {href}")
    for token in ('[data-personal-portals="v1"]', '[data-portal-grid="v1"]',
                  'repeat(3,minmax(0,1fr))', '@media(max-width:900px)'):
        if token not in css:
            errors.append("Grille des portails incomplète : " + token)
    if "/assets/icons/sinjira-officiel-20261120.png" not in parser.images:
        errors.append("Le cercle doit utiliser le logo SINJIRA et non une cible.")
    if "/assets/icons/sinjira.svg" in parser.images:
        errors.append("L’ancien pictogramme cible doit être absent de l’accueil.")
    for key in (".home-sinjira-cosmos", ".sinjira-orbit", "@media(max-width:700px)",
                ":focus-visible", "prefers-reduced-motion"):
        if key not in css:
            errors.append(f"Ergonomie/accessibilité CSS manquante: {key}")
    for marker in ("@media(min-width:701px) and (max-width:1020px) and (pointer:coarse)", "@media(hover:none)", "transform:none;transition:none"):
        if marker not in css:
            errors.append("Rendu tactile ou mouvement réduit absent : " + marker)
    if "home-sinjira-only-v1.css?v=1.1.12" not in home:
        errors.append("Version CSS accueil non actualisée.")
    if '<main id="contenu" tabindex="-1">' not in home or '#contenu:focus-visible' not in css:
        errors.append("Lien d'évitement de l'accueil : cible non focalisable.")
    if '<link rel="apple-touch-icon" href="/android-chrome-192x192.png">' not in home:
        errors.append("Icône Apple déclarée statiquement absente.")
    if ".home-page.home-sinjira-only::after{content:none}" not in css:
        errors.append("Allègement du halo tactile absent.")
    if ".home-sinjira-only" not in css:
        errors.append("CSS global non isolé sous home-sinjira-only.")

    if errors:
        print("ECHEC accueil SINJIRA: " + str(len(errors)) + " problème(s)")
        for error in errors:
            print("- " + error)
        return 1
    print("OK: SINJIRA seul dans le cercle, 3 portails indépendants, aucune porte Nova, styles mobile et clavier.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
