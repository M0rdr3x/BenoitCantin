#!/usr/bin/env python3
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(path:str)->str:
    target=ROOT/path
    if not target.exists():
        raise AssertionError(f'Fichier absent: {path}')
    return target.read_text('utf-8',errors='ignore')


def require(text:str,markers:list[str],label:str)->None:
    missing=[marker for marker in markers if marker not in text]
    if missing:
        raise AssertionError(f'{label}: marqueurs absents: {missing}')


def forbid(text:str,markers:list[str],label:str)->None:
    found=[marker for marker in markers if marker.lower() in text.lower()]
    if found:
        raise AssertionError(f'{label}: marqueurs interdits présents: {found}')


def main()->int:
    library_html=read('compte/bibliotheque.html')
    reads_html=read('compte/mes-lectures.html')
    demo_html=read('projets/sinjira/romans/lire-demo.html')
    library_js=read('assets/js/sinjira-library-v24-4-61.js')
    reads_js=read('assets/js/sinjira-reads-v24-4-61.js')
    progress_js=read('assets/js/sinjira-reader-progress-v24-4-61.js')

    # La bibliothèque V26 se répartit en 3 catégories Web distinctes.
    # Le contrat V24 des lectures/droits continue d'être validé sur ses
    # modules sources; il n'impose plus leur mélange sur l'accueil.
    require(library_html,[
        'data-library-page="hub-v26"',
        'sinjira-library-hub-v26.js?v=',
        'bibliotheque-romans.html',
        'bibliotheque-jeux.html',
        'bibliotheque-ressources.html',
        'liseuse.html?edition=integrale',
        'Le rôle propriétaire reste distinct des droits numériques attribués aux produits.'
    ],'bibliotheque.html')

    romans_html=read('compte/bibliotheque-romans.html')
    jeux_html=read('compte/bibliotheque-jeux.html')
    ressources_html=read('compte/bibliotheque-ressources.html')
    liseuse_html=read('compte/liseuse.html')
    hub_js=read('assets/js/sinjira-library-hub-v26.js')
    for html in (library_html,romans_html,jeux_html,ressources_html):
        require(html,['data-library-ux="v1"','sinjira-library-ux-v1.css?v=','id="contenu" tabindex="-1"'],'ergonomie bibliothèque')
    require(hub_js,['data-tester-form','data-tester-cancel','event.preventDefault()','if(sending||finished)return','accessKnown&&','user_id:user.id','requested_level:\'tester\'','message.value.slice(0,1500)'],'candidature explicite')
    forbid(hub_js,['prompt('],'candidature explicite')
    require(romans_html,[
        'data-v18-page="reads-v24-4-61"',
        'data-reader-library',
        'id="contenu" tabindex="-1"',
        'sinjira-livre-1-cover-480.webp 480w',
        'loading="lazy" decoding="async"',
        'Fonctions prévues de la liseuse',
        'sinjira-reads-v24-4-61.js?v=',
        'liseuse.html?edition=integrale',
        '/projets/sinjira/romans/lire-demo.html',
    ],'bibliotheque-romans.html')
    require(jeux_html,['data-library-account-games','sinjira-library-hub-v26.js?v='],
            'bibliotheque-jeux.html')
    require(ressources_html,['documents.html','licences.html','playtests.html'],
            'bibliotheque-ressources.html')
    require(liseuse_html,[
        'noindex,nofollow,noarchive',
        'sinjira-liseuse-v26.js?v=',
        'reader-canvas','reader-text','reader-chapters'
    ],'liseuse.html')

    require(reads_html,[
        'data-v18-page="reads-v24-4-61"',
        'sinjira-reads-v24-4-61.js?v=26.12.02.2',
        'data-reader-library'
    ],'mes-lectures.html')

    require(library_js,[
        "from('projects')",
        "from('project_access')",
        "from('sinjira_reader_library')",
        "from('user_entitlements')",
        "rpc('is_sinjira_admin'",
        "rpc('is_sinjira_owner'",
        'Accès privé',
        'Inclus avec le compte'
    ],'sinjira-library-v24-4-61.js')

    require(reads_js,[
        "from('sinjira_novels')",
        "from('sinjira_reader_library')",
        'data-v2461-add-read',
        'data-v2461-remove-read',
        "onConflict:'user_id,novel_id'"
    ],'sinjira-reads-v24-4-61.js')
    forbid(reads_js,["from('novels')","from('reader_library')"],'sinjira-reads-v24-4-61.js')
    # Catalogue paths are data, not trusted navigation destinations.
    require(reads_js,[
        "safeInternalDestination(novel.demo_path,'')",
        "safeInternalDestination(novel.public_path,'/projets/sinjira/romans/')",
        'demoPath?`<a class="btn btn-primary" href="${escapeHtml(demoPath)}">',
        'href="${escapeHtml(publicPath)}"',
    ],'navigation catalogue interne')
    forbid(reads_js,['href="${escapeHtml(novel.demo_path)}','href="${escapeHtml(novel.public_path'], 'navigation catalogue interne')
    # Digital Library #1423: legacy progress is not bound to an edition.
    require(reads_js,[
        'Lire la démo',
        'progression enregistrée ${progress}% (édition non identifiée)',
        'page enregistrée ${page} (édition non identifiée)',
        'aria-label="Progression enregistrée, édition non identifiée : ${escapeHtml(title)}"',
    ],'frontière des éditions')
    forbid(reads_js,["saved&&progress>0", "Continuer ma lecture"],'frontière des éditions')
    require(romans_html,['sinjira-reads-v24-4-61.js?v=26.12.02.2'],'cache bibliothèque romans')

    require(progress_js,[
        'getCurrentUser',
        "from('sinjira_novels')",
        "from('sinjira_reader_library')",
        "onConflict:'user_id,novel_id'"
    ],'sinjira-reader-progress-v24-4-61.js')

    # Les anciens PDF publics sont retirés : la page reste accessible,
    # mais ne prétend pas servir les fichiers de validation non transférés.
    require(demo_html,[
        'data-reader-page="demo-pending"',
        '62 pages',
        'Retour aux romans',
        'Publication en attente',
    ],'lire-demo.html')
    forbid(demo_html,[
        'data-pdf-reader',
        'sinjira-demo-bootstrap-v1.mjs?v=',
        'SINJIRA_Livre_01_La_Cendre_du_Jugement_DEMO.pdf',
        'sinjira-reader.js?v=',
    ],'lire-demo.html')
    if (ROOT/'projets/sinjira/documents/SINJIRA_Livre_01_La_Cendre_du_Jugement_DEMO.pdf').exists():
        raise AssertionError('Ancien PDF 82 pages toujours présent dans le dépôt.')

    paid_markers=['stripe','openai','anthropic','twilio','paypal','lemonsqueezy','paddle','replicate']
    for label,text in (
        ('sinjira-library-v24-4-61.js',library_js),
        ('sinjira-reads-v24-4-61.js',reads_js),
        ('sinjira-reader-progress-v24-4-61.js',progress_js),
    ):
        forbid(text,paid_markers,label)

    print('OK bibliothèque V24/V26: catégories distinctes, accès réels, romans canoniques, droits numériques et progression protégée.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
