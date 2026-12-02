#!/usr/bin/env python3
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CRITICAL_PAGES = [
    ROOT / "index.html",
    ROOT / "a-propos.html",
    ROOT / "contact.html",
    ROOT / "avis-legal.html",
    ROOT / "confidentialite.html",
    ROOT / "gouvernance-vie-privee.html",
    ROOT / "projets" / "sinjira" / "index.html",
    ROOT / "projets" / "sinjira" / "registre" / "index.html",
    ROOT / "projets" / "sinjira" / "romans" / "index.html",
    ROOT / "projets" / "sinjira" / "jeux" / "index.html",
    ROOT / "projets" / "sinjira" / "communaute" / "index.html",
    ROOT / "projets" / "sinjira" / "monde-parallele" / "index.html",
    ROOT / "projets" / "sinjira" / "codex" / "index.html",
    ROOT / "projets" / "projet-nova" / "index.html",
    ROOT / "compte" / "connexion.html",
    ROOT / "compte" / "inscription.html",
    ROOT / "compte" / "mot-de-passe-oublie.html",
    ROOT / "compte" / "reinitialiser-mot-de-passe.html",
]


class AuditParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.title_depth = 0
        self.title_text = ""
        self.h1_count = 0
        self.main_ids = set()
        self.main_targets = {}
        self.id_counts = {}
        self.main_count = 0
        self.links = []
        self.images_missing_alt = 0
        self.buttons_without_name = 0
        self._button_depth = 0
        self._button_text = []
        self._button_has_name = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.id_counts[a["id"]] = self.id_counts.get(a["id"], 0) + 1
        if tag == "html":
            self.lang = (a.get("lang") or "").strip()
        elif tag == "title":
            self.title_depth += 1
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "main":
            self.main_count += 1
            if a.get("id"):
                self.main_ids.add(a["id"])
                self.main_targets[a["id"]] = a.get("tabindex") == "-1" and "hidden" not in a and "inert" not in a and a.get("aria-hidden") != "true"
        elif tag == "a":
            self.links.append((a.get("href") or "", (a.get("class") or ""), a.get("aria-label") or ""))
        elif tag == "img" and "alt" not in a:
            self.images_missing_alt += 1
        elif tag == "button":
            self._button_depth = 1
            self._button_text = []
            self._button_has_name = bool((a.get("aria-label") or "").strip() or (a.get("title") or "").strip())


    def handle_endtag(self, tag):
        if tag == "title" and self.title_depth:
            self.title_depth -= 1
        if tag == "button" and self._button_depth:
            self._button_depth = 0
            if not self._button_has_name and not "".join(self._button_text).strip():
                self.buttons_without_name += 1

    def handle_data(self, data):
        if self.title_depth:
            self.title_text += data
        if self._button_depth:
            self._button_text.append(data)


def self_test():
    # Une image ou un élément vide dans un bouton ne doit pas perturber
    # l'analyse des boutons suivants. Le texte interne reste reconnu.
    parser = AuditParser()
    parser.feed('<main id="content" tabindex="-1"></main>'
                '<a class="skip-link" href="#content">Aller au contenu</a>'
                '<button><span>Action</span><img alt=""></button>'
                '<button><span></span></button>'
                '<button aria-label="Fermer"><span></span></button>')
    assert parser.main_targets == {"content": True}
    assert parser.id_counts["content"] == 1
    assert parser.buttons_without_name == 1
    parser.feed('<div id="content"></div><main id="other" hidden tabindex="-1"></main>')
    assert parser.id_counts["content"] == 2
    assert parser.main_targets["other"] is False


def main() -> int:
    self_test()
    errors = []
    for page in CRITICAL_PAGES:
        if not page.exists():
            errors.append(f"Page critique absente: {page.relative_to(ROOT)}")
            continue
        parser = AuditParser()
        parser.feed(page.read_text("utf-8", errors="ignore"))
        rel = page.relative_to(ROOT)
        if not parser.lang:
            errors.append(f"{rel}: attribut lang absent sur <html>.")
        if not parser.title_text.strip():
            errors.append(f"{rel}: <title> vide ou absent.")
        if parser.h1_count != 1:
            errors.append(f"{rel}: exactement un H1 attendu, trouvé {parser.h1_count}.")
        if parser.main_count != 1 or not parser.main_ids:
            errors.append(f"{rel}: exactement un repère <main id=...> attendu.")
        skip_links = [href for href, classes, _ in parser.links if "skip-link" in classes.split()]
        if not skip_links:
            errors.append(f"{rel}: lien d’évitement .skip-link absent.")
        for href in skip_links:
            target = href[1:] if href.startswith("#") else ""
            if (not target or not parser.main_targets.get(target)
                    or parser.id_counts.get(target) != 1):
                errors.append(f"{rel}: cible d’évitement {href!r} non unique, non focalisable ou masquée.")
        if parser.images_missing_alt:
            errors.append(f"{rel}: {parser.images_missing_alt} image(s) sans attribut alt.")
        if parser.buttons_without_name:
            errors.append(f"{rel}: {parser.buttons_without_name} bouton(s) sans nom accessible.")

    css = (ROOT / "assets" / "css" / "site.css").read_text("utf-8", errors="ignore")
    if ":focus-visible" not in css:
        errors.append("assets/css/site.css: style :focus-visible absent.")
    if "prefers-reduced-motion" not in css:
        errors.append("assets/css/site.css: prise en charge prefers-reduced-motion absente.")
    if ".skip-link" not in css:
        errors.append("assets/css/site.css: style du lien d’évitement absent.")

    status_helper = (ROOT / "assets" / "js" / "sinjira-supabase.js").read_text("utf-8", errors="ignore")
    for marker, label in [
        ("node.setAttribute('aria-live',isError?'assertive':'polite')", "aria-live adaptatif"),
        ("node.setAttribute('aria-atomic','true')", "aria-atomic"),
        ("node.setAttribute('role',isError?'alert':'status')", "role alert/status"),
    ]:
        if marker not in status_helper:
            errors.append(f"assets/js/sinjira-supabase.js: annonce dynamique accessible absente ({label}).")

    if errors:
        print(f"ECHEC accessibilite: {len(errors)} probleme(s).")
        for error in errors:
            print("- " + error)
        return 1
    print("OK accessibilite: reperes, titres, alternatives, clavier, reduction des animations et annonces dynamiques verifies sur les pages publiques et Auth critiques.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
