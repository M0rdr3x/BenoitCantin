#!/usr/bin/env python3
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/recovery-drill.yml'

CHECKOUT_SHA = 'd23441a48e516b6c34aea4fa41551a30e30af803'
SETUP_PYTHON_SHA = 'ece7cb06caefa5fff74198d8649806c4678c61a1'
SETUP_CLI_SHA = '3c2f5e2ae34c34e428e8e206e2c4d21fa2d20fbf'
PYTHON_VERSION = '3.12.14'
CLI_VERSION = '2.111.0'


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def active_text(text: str) -> str:
    return '\n'.join(
        line for line in text.splitlines()
        if not line.strip().startswith('#')
    )


def validate_text(text: str) -> None:
    active = active_text(text)

    require('permissions:\n  contents: read' in text, 'Le recovery drill doit conserver permissions.contents=read uniquement.')
    require('runs-on: ubuntu-24.04' in text, 'Le recovery drill doit rester figé sur Ubuntu 24.04.')
    require('ubuntu-latest' not in active, 'Le runner mobile ubuntu-latest est interdit.')
    require("      - 'scripts/validate_recovery_drill_security.py'" in text, 'Le validateur doit déclencher le recovery drill quand il change.')
    require("      - 'scripts/test_recovery_drill_security.py'" in text, 'Les tests du garde doivent déclencher le recovery drill quand ils changent.')

    require(
        f'uses: actions/checkout@{CHECKOUT_SHA}' in text,
        'actions/checkout doit être épinglé au SHA vérifié.',
    )
    require('persist-credentials: false' in text, 'Le checkout doit désactiver la persistance des credentials Git.')
    require(
        f'uses: actions/setup-python@{SETUP_PYTHON_SHA}' in text,
        'actions/setup-python doit être épinglé au SHA vérifié.',
    )
    require(f"python-version: '{PYTHON_VERSION}'" in text, f'Python doit rester figé à {PYTHON_VERSION}.')
    require(
        f'uses: supabase/setup-cli@{SETUP_CLI_SHA}' in text,
        'supabase/setup-cli doit être épinglé au SHA vérifié.',
    )
    require(f'version: {CLI_VERSION}' in text, f'La Supabase CLI doit rester figée à {CLI_VERSION}.')

    uses = [line.strip() for line in active.splitlines() if line.strip().startswith('uses: ')]
    require(len(uses) == 3, f'Exactement trois actions réutilisables sont attendues; reçu={uses}')
    for line in uses:
        target = line.split('uses:', 1)[1].strip().split()[0]
        require(
            re.search(r'@[0-9a-f]{40}$', target) is not None,
            f'Référence d’action non immuable: {target}',
        )

    forbidden = [
        'version: latest',
        'secrets.',
        'SUPABASE_ACCESS_TOKEN',
        'SUPABASE_DB_PASSWORD',
        '--linked',
        '--project-ref',
        'supabase db push',
        'supabase migration repair',
        'supabase functions deploy',
        'supabase secrets set',
        'persist-credentials: true',
        '--no-verify-jwt',
        'environment: production',
        'continue-on-error: true',
        'set -x',
    ]
    found = [marker for marker in forbidden if marker in active]
    require(not found, f'Surface non déterministe ou distante interdite: {found}')

    require('python3 scripts/validate_recovery_drill_security.py' in text, 'Le recovery drill doit exécuter son validateur avant la CLI.')
    require('python3 scripts/test_recovery_drill_security.py' in text, 'Le recovery drill doit exécuter les tests du garde avant la CLI.')

    require('test ! -e supabase/.temp/project-ref' in active, 'Refuser un projet lié avant démarrage.')
    require('http://127.0.0.1:54321|http://localhost:54321) ;;' in active, 'API Auth locale exacte requise.')
    require('*) echo "API Auth non locale ou inattendue." >&2; exit 1 ;;' in active, 'Refus explicite des autres API.')
    require('API_URL="http://127.0.0.1:54321"' in active, 'Utiliser uniquement une adresse loopback numérique.')
    require(active.count("curl --noproxy '*' --proto '=http' --max-time 20") == 2, 'Deux requêtes Auth locales sans proxy, bornées.')
    require('umask 077' in active and 'auth_dir="$(mktemp -d)"' in active, 'Réponses Auth dans un répertoire temporaire privé.')
    require("trap 'rm -rf -- \"$auth_dir\"' EXIT" in active, 'Nettoyage des réponses Auth obligatoire.')
    require(not re.search(r'(?m)^\s*(?:cat|tee)\b.*auth-(?:weak|strong)\.json', active), 'Ne jamais journaliser les réponses Auth.')
    require('preuve locale uniquement' in active and 'GITHUB_STEP_SUMMARY' in active, 'Preuve de reconstruction explicitement locale.')

    expected_steps = [
        f'uses: actions/setup-python@{SETUP_PYTHON_SHA}',
        'python3 scripts/validate_recovery_drill_security.py',
        f'uses: supabase/setup-cli@{SETUP_CLI_SHA}',
        'test ! -e supabase/.temp/project-ref',
        'supabase start',
        'supabase db reset',
        'supabase test db',
        'supabase status -o env',
        'case "$API_URL" in',
        'API_URL="http://127.0.0.1:54321"',
        "curl --noproxy '*' --proto '=http' --max-time 20",
        'GITHUB_STEP_SUMMARY',
        'supabase stop --no-backup',
    ]
    positions = [text.find(marker) for marker in expected_steps]
    require(min(positions) >= 0, f'Étape recovery attendue absente: {dict(zip(expected_steps, positions))}')
    require(positions == sorted(positions), 'Ordre recovery attendu: Python, garde, CLI, start, reset, pgTAP, Auth local, stop.')


def main() -> int:
    require(WORKFLOW.is_file(), f'Workflow absent: {WORKFLOW.relative_to(ROOT)}')
    validate_text(WORKFLOW.read_text(encoding='utf-8', errors='strict'))
    print(
        'OK recovery drill: Ubuntu/Python/actions/CLI immuables, credentials Git non persistés, '
        'aucun secret production et aucune opération Supabase distante.'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
