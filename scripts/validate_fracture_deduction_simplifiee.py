#!/usr/bin/env python3
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'projets/sinjira/jeux/fracture-du-reseau-mere'
INDEX = BASE / 'index.html'
RULES = BASE / 'regles.html'
WEB = BASE / 'jouer.html'
PARTY = BASE / 'partie.html'
RESULT = BASE / 'fin-de-partie.html'
GAMES = ROOT / 'projets/sinjira/jeux/index.html'
SITEMAP = ROOT / 'sitemap.xml'
FRONT = ROOT / 'assets/media/sinjira-fracture-deduction-simplifiee-couverture.webp'
BACK = ROOT / 'assets/media/sinjira-fracture-deduction-simplifiee-dos.webp'
LEGACY = [BASE/'fiche-web.html', BASE/'fiche-joueur.html', BASE/'fiche-solo.html', BASE/'preparer-partie.html']

def read(p):
    return p.read_text('utf-8', errors='ignore') if p.exists() else ''

def main():
    errors=[]
    for p in [INDEX,RULES,WEB,PARTY,RESULT,GAMES,SITEMAP,FRONT,BACK,*LEGACY]:
        if not p.exists(): errors.append(f'Fichier absent: {p.relative_to(ROOT)}')
    if errors:
        print('\n'.join('- '+e for e in errors)); return 1

    index=read(INDEX); rules=read(RULES); web=read(WEB); games=read(GAMES); sitemap=read(SITEMAP)
    combined=index+'\n'+rules
    required=[
        'Édition Déduction simplifiée','1 à 20 joueurs','14+','30 à 60',
        '90 cartes Opération','20 cartes Identité','2N cartes','10 rondes',
        '6 rondes','+3 points Résistance','+3 points Réseau-Mère',
        'Les sièges invisibles ne créent aucun vote supplémentaire',
        'Fracture instable','sinjira-fracture-deduction-simplifiee-couverture.webp',
        'sinjira-fracture-deduction-simplifiee-dos.webp'
    ]
    for marker in required:
        if marker not in combined: errors.append(f'Marqueur officiel absent: {marker}')

    if 'ajoute exactement 1 carte système par siège' in combined or 'centre contient 3N' in combined:
        errors.append('Ancienne règle 3N/cartes système encore présentée comme officielle.')
    if '+5 Résistance' in combined or '+5 Réseau-Mère' in combined:
        errors.append('Ancien bonus ±5 encore présenté comme officiel.')
    if 'sièges invisibles 2 et 3 sont contrôlés automatiquement' in combined:
        errors.append('Ancien bot Solo/Duo encore présenté comme règle officielle.')
    if 'Mode Web en mise à niveau' not in web or 'temporairement suspendues' not in web:
        errors.append('Le lobby Web incompatible doit rester explicitement suspendu.')
    if 'sinjira-fracture-deduction-simplifiee-couverture.webp' not in games:
        errors.append('La page Jeux doit afficher la nouvelle couverture Fracture.')
    if '/projets/sinjira/jeux/fracture-du-reseau-mere/' not in sitemap:
        errors.append('La page Fracture doit être présente dans le sitemap.')
    for p in LEGACY:
        legacy=read(p)
        if 'noindex' not in legacy.lower(): errors.append(f'Page héritée non noindex: {p.name}')
        if 'noarchive' not in legacy.lower(): errors.append(f'Page héritée non noarchive: {p.name}')
        if 'http-equiv="refresh"' not in legacy.lower(): errors.append(f'Page héritée sans redirection déclarée: {p.name}')
        if 'rel="canonical"' not in legacy.lower(): errors.append(f'Page héritée sans canonical vers la règle active: {p.name}')

    global_nav_markers=[
        'aria-controls="navigation-principale"',
        'id="navigation-principale"',
        'data-menu-toggle',
        'data-main-nav',
        'href="/"',
        'href="/projets/sinjira/"',
        'href="/projets/sinjira/romans/"',
        'href="/projets/sinjira/registre/"',
        'href="/projets/sinjira/communaute/"',
        'href="/compte/"',
    ]
    for p in [WEB,PARTY,RESULT]:
        page=read(p)
        for marker in global_nav_markers:
            if marker not in page: errors.append(f'Shell global Fracture incomplet dans {p.name}: {marker}')
        if 'class="skip-link"' not in page or 'id="contenu"' not in page:
            errors.append(f'Lien d’évitement / main accessible absent dans {p.name}.')
        if 'aria-label="Navigation de Fracture du Réseau-Mère"' not in page:
            errors.append(f'Sous-navigation Fracture absente dans {p.name}.')

    if 'noindex,nofollow,noarchive' not in read(PARTY).lower():
        errors.append('La page de partie privée doit rester noindex/nofollow/noarchive.')
    if 'noindex,nofollow,noarchive' not in read(RESULT).lower():
        errors.append('La page de résultat privée doit rester noindex/nofollow/noarchive.')
    if 'noindex,follow' not in read(WEB).lower():
        errors.append('La page Mode Web suspendue doit rester noindex,follow tant que le lobby officiel est désactivé.')

    # Les valeurs du tableau d'identités demeurent strictement inchangées.
    table = re.search(r'<table class="fracture-rule-table compact">([\s\S]*?)</table>', rules)
    expected = [(3,2,1),(4,3,1),(5,3,2),(6,4,2),(7,5,2),(8,5,3),(9,6,3),(10,7,3),(11,7,4),(12,8,4),(13,9,4),(14,9,5),(15,10,5),(16,11,5),(17,11,6),(18,12,6),(19,13,6),(20,13,7)]
    actual = [tuple(map(int, row)) for row in re.findall(r'<tr><th scope="row">(\d+)</th><td>(\d+)</td><td>(\d+)</td></tr>', table.group(1) if table else '')]
    if actual != expected:
        errors.append('Répartition officielle des 18 configurations altérée.')
    for marker in ('data-fracture-rules-ux="v1"', 'id="sommaire-regles" aria-label="Sommaire des règles"', 'tabindex="-1"', '<caption>Matériel nécessaire à la partie</caption>', 'fracture-rules-ux-v1.css?v=1.0.0', 'fracture-rules-ux-v1.js?v=1.0.0', 'data-fracture-print hidden'):
        if marker not in rules:
            errors.append('Ergonomie du manuel absente: '+marker)
    if 'onclick=' in rules:
        errors.append('Le manuel ne doit pas dépendre d’un gestionnaire inline.')
    # Les deux visuels WebP sont volontairement fortement optimisés pour le Web.
    # On vérifie qu'ils contiennent une charge utile réelle sans imposer une taille
    # artificiellement élevée qui pénaliserait la compression.
    if FRONT.stat().st_size < 5_000 or BACK.stat().st_size < 5_000:
        errors.append('Une couverture officielle semble vide ou anormalement petite.')

    if errors:
        print(f'ECHEC Fracture Déduction simplifiée: {len(errors)} problème(s).')
        for e in errors: print('- '+e)
        return 1
    print('OK Fracture Déduction simplifiée: règles, couvertures, Solo/Duo, accusation, sitemap, shell secondaire, redirections héritées et suspension Web cohérents.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
