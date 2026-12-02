#!/usr/bin/env python3
from pathlib import Path
import argparse, re, subprocess, tempfile, sys

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / 'supabase' / 'production-migration-ledger.txt'
MIG = ROOT / 'supabase' / 'migrations'
BUILDER = ROOT / 'scripts' / 'build_supabase_production_workspace.py'
WORKFLOW = ROOT / '.github' / 'workflows' / 'supabase-production-preflight.yml'
DEPRECATED_SAFE_WORKFLOW = ROOT / '.github' / 'workflows' / 'supabase-production-safe.yml'
HISTORY_WORKFLOW = ROOT / '.github' / 'workflows' / 'sinjira-production-migration-history-guard-v25.yml'
VALIDATION_WORKFLOW = ROOT / '.github' / 'workflows' / 'validate-production-ledger.yml'
RUNBOOK = ROOT / 'docs' / 'SUPABASE_PRODUCTION_RUNBOOK.md'
ROW_RE = re.compile(r'([0-9]{14})[ \t]+([a-zA-Z0-9_]+)')
FILE_RE = re.compile(r'([0-9]{14})_([a-zA-Z0-9_]+)\.sql')
EXPECTED_COUNT = 186
EXPECTED_FIRST = '20260809050252'
EXPECTED_LAST = '20260906035442'
EXPECTED_TAIL = [
    ('20260901002148', 'sinjira_v24_5_54_fracture_contribution_ownership'),
    ('20260901002241', 'sinjira_v24_5_54_fracture_contribution_atomic_finalize'),
    ('20260905040230', 'sinjira_v25_0_security_risk_model_convergence'),
    ('20260905040303', 'sinjira_v25_0_personal_consciousness_vault'),
    ('20260905040330', 'sinjira_v25_0_conscience_vault_challenge_continuity'),
    ('20260905040400', 'sinjira_v25_0_device_key_privacy_and_trust_hardening'),
    ('20260905131659', 'sinjira_v25_conscience_vault_audit_session_index'),
    ('20260905133130', 'sinjira_v25_employment_foundation'),
    ('20260905145448', 'sinjira_v25_personal_ai_foundation'),
    ('20260905145502', 'sinjira_v25_personal_ai_rls_hardening'),
    ('20260905150553', 'sinjira_v25_personal_ai_audit_user_index'),
    ('20260906035442', 'sinjira_v25_device_challenge_continuity_hardening'),
]


def parse_ledger_text(text, source):
    out = []
    if any((ord(c) < 32 and c not in '\n\t') or 127 <= ord(c) <= 159
           or c in '\u2028\u2029\ufeff' for c in text):
        raise ValueError(f'Caractère de contrôle interdit dans le ledger {source}.')
    for i, raw in enumerate(text.split('\n'), 1):
        line = raw.strip(' \t')
        if not line or line.startswith('#'):
            continue
        m = ROW_RE.fullmatch(line)
        if not m:
            raise ValueError(f'Ledger invalide {source} ligne {i}.')
        out.append((m.group(1), m.group(2)))
    return out


def ledger_rows():
    try:
        return parse_ledger_text(LEDGER.read_bytes().decode('utf-8', errors='strict'), 'courant')
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def migration_version(path_text):
    path = Path(path_text)
    if path.parent.as_posix() != 'supabase/migrations':
        return None
    m = FILE_RE.fullmatch(path.name)
    return m.group(1) if m else None


def historical_diff_errors(raw):
    # Git -z keeps paths unquoted and NUL-delimited. Treat renames as
    # deletion + addition, so both names independently pass the same guard.
    if not raw:
        return []
    if not raw.endswith(b'\0'):
        return ['Diff Git migration incomplet.']
    fields = raw[:-1].split(b'\0')
    if len(fields) % 2:
        return ['Diff Git migration malformé.']
    errors = []
    for status, path in zip(fields[::2], fields[1::2]):
        if status not in (b'A', b'D', b'M', b'T'):
            errors.append('Statut Git migration inattendu.')
            continue
        try:
            name = path.decode('ascii', errors='strict')
        except UnicodeError:
            errors.append('Chemin Git migration non ASCII.')
            continue
        version = migration_version(name)
        if version is None or not re.fullmatch(r'supabase/migrations/[0-9]{14}_[a-zA-Z0-9_]+\.sql', name):
            errors.append('Chemin Git migration non canonique.')
        elif version <= EXPECTED_LAST:
            errors.append(f'Migration historique immuable modifiée: {name}')
    return errors


def validate_historical_migration_diff(errors, base_ref):
    if not base_ref:
        return
    proc = subprocess.run(
        ['git', 'diff', '--name-status', '-z', '--no-renames', base_ref, 'HEAD', '--', 'supabase/migrations'],
        cwd=ROOT,
        capture_output=True,
    )
    if proc.returncode:
        errors.append('Impossible de comparer les migrations au commit de base.')
        return
    errors.extend(historical_diff_errors(proc.stdout))


def validate_ledger_append_only(errors, base_ref, current_rows):
    if not base_ref:
        return
    proc = subprocess.run(
        ['git', 'show', f'{base_ref}:supabase/production-migration-ledger.txt'],
        cwd=ROOT,
        capture_output=True,
    )
    if proc.returncode:
        errors.append('Impossible de lire le ledger du commit de base.')
        return
    try:
        base_rows = parse_ledger_text(proc.stdout.decode('utf-8', errors='strict'), f'base {base_ref}')
    except ValueError as exc:
        errors.append(str(exc))
        return
    if len(current_rows) < len(base_rows) or current_rows[:len(base_rows)] != base_rows:
        errors.append(
            'Ledger production non append-only: une version déjà enregistrée a été supprimée, renommée ou réécrite.'
        )


def validate_step_gate(errors, text, step_names, expected_gate, workflow_label):
    for step_name in step_names:
        marker = f'- name: {step_name}'
        start = text.find(marker)
        if start < 0:
            errors.append(f'Étape de synchronisation {workflow_label} absente: {step_name}')
            continue
        next_step = text.find('\n      - name:', start + len(marker))
        section = text[start:next_step if next_step >= 0 else len(text)]
        if expected_gate not in section:
            errors.append(f'Étape de synchronisation {workflow_label} sans garde attendue: {step_name}')


def validate_production_workflow(errors):
    if DEPRECATED_SAFE_WORKFLOW.exists():
        errors.append(
            'Ancienne voie générique Supabase production réapparue: '
            '.github/workflows/supabase-production-safe.yml doit rester supprimé.'
        )

    if not WORKFLOW.is_file():
        errors.append('Workflow Supabase production canonique absent.')
    else:
        text = WORKFLOW.read_text('utf-8')
        required = (
            "'scripts/build_supabase_production_workspace.py'",
            'python scripts/build_supabase_production_workspace.py --output .prod-workspace/supabase',
            '(cd .prod-workspace && supabase link --project-ref',
            '(cd .prod-workspace && supabase db lint --linked',
            '(cd .prod-workspace && supabase migration list --linked',
            '(cd .prod-workspace && supabase db push --linked --dry-run',
            '(cd .prod-workspace && supabase db push --linked --password',
            '(cd .prod-workspace && supabase functions deploy --project-ref',
        )
        for marker in required:
            if marker not in text:
                errors.append(f'Workflow production sans garde workspace attendu: {marker}')

        visibility_required = (
            'name: Supabase production — prévol / synchronisation contrôlée',
            'run-name: "Supabase production — ${{ github.event_name == \'workflow_dispatch\' && inputs.apply == true && \'APPLICATION DEMANDÉE\' || \'PRÉVOL\' }}"',
            'name: Prévol / synchronisation contrôlée',
            'echo "ready=false" >> "$GITHUB_OUTPUT"',
            'if [ "${{ github.event_name }}" = "workflow_dispatch" ]; then',
            'exit 2',
            '⛔ NON SYNCHRONISÉ',
            '🟡 PRÉVOL PR',
            '🟡 PRÉVOL SEULEMENT',
            '🟡 PRÉVOL MANUEL SEULEMENT',
            '✅ APPLIQUÉ ET VÉRIFIÉ',
            '❌ ÉCHEC OU SYNCHRONISATION PARTIELLE',
        )
        for marker in visibility_required:
            if marker not in text:
                errors.append(f'Workflow production sans signal de prévol/synchronisation attendu: {marker}')

        apply_gate = "if: ${{ github.event_name == 'workflow_dispatch' && inputs.apply == true && steps.auth.outputs.ready == 'true' }}"
        validate_step_gate(
            errors,
            text,
            (
                'Appliquer les migrations de production depuis le workspace protégé',
                'Auditer les fonctions SQL après migrations',
                'Garantir les secrets Edge Functions indispensables',
                'Déployer toutes les Edge Functions du workspace protégé',
                'Vérifier les Edge Functions déployées',
                "Vérifier l'historique et le dry-run après déploiement",
            ),
            apply_gate,
            'canonique',
        )

        direct_forbidden = (
            '\n          supabase link --project-ref',
            '\n          supabase db lint --linked',
            '\n          supabase migration list --linked',
            '\n          supabase db push --linked',
            '\n          supabase functions deploy --project-ref',
        )
        for marker in direct_forbidden:
            if marker in text:
                errors.append(f'Commande liée exécutée directement hors workspace protégé: {marker.strip()}')

        for marker in ('--include-all', 'supabase migration repair', 'supabase db reset --linked', 'continue-on-error: true'):
            if marker in text:
                errors.append(f'Primitive ou tolérance interdite dans le workflow production: {marker}')

    if not HISTORY_WORKFLOW.is_file():
        errors.append('Workflow de garde historique des migrations absent.')
    else:
        history_text = HISTORY_WORKFLOW.read_text('utf-8')
        history_required = (
            'fetch-depth: 0',
            'id: migration_base',
            "'supabase/production-migration-ledger.txt'",
            '${{ github.event.pull_request.base.sha }}',
            '${{ github.event.before }}',
            'validate_production_migration_ledger.py --base-ref "$BASE_REF"',
        )
        for marker in history_required:
            if marker not in history_text:
                errors.append(f'Workflow de garde historique incomplet: {marker}')

        for marker in ('supabase db push', 'supabase migration repair', 'supabase db reset', 'supabase functions deploy'):
            if marker in history_text:
                errors.append(f'Workflow de garde historique doit rester statique et non destructif: {marker}')


def validate_runbook(errors):
    if not RUNBOOK.is_file():
        errors.append('Runbook Supabase production absent.')
        return

    text = RUNBOOK.read_text('utf-8')
    required = (
        'Voie générique unique',
        'Supabase production — prévol / synchronisation contrôlée',
        'Supabase production — PRÉVOL',
        'Supabase production — APPLICATION DEMANDÉE',
        '.github/workflows/supabase-production-safe.yml',
        'est retiré et ne doit pas être recréé',
        '`workflow_dispatch`',
        '`apply=true`',
        '`SUPABASE_ACCESS_TOKEN`',
        '`SUPABASE_DB_PASSWORD`',
        '`✅ APPLIQUÉ ET VÉRIFIÉ`',
        f'`{EXPECTED_COUNT}` versions distantes',
        f'`{EXPECTED_FIRST}_sinjira_universal_platform`',
        f'`{EXPECTED_LAST}_sinjira_v25_device_challenge_continuity_hardening`',
        '`db push --include-all`',
        '`supabase migration repair`',
        '`supabase db reset --linked`',
        'ne jamais activer un plan payant sans autorisation explicite',
    )
    for marker in required:
        if marker not in text:
            errors.append(f'Runbook Supabase production obsolète ou incomplet: {marker}')

    if re.search(r'^\s*(SUPABASE_ACCESS_TOKEN|SUPABASE_DB_PASSWORD)\s*=\s*\S+', text, flags=re.MULTILINE):
        errors.append('Runbook Supabase production contient une affectation de secret interdite.')

    if not VALIDATION_WORKFLOW.is_file():
        errors.append('Workflow de validation du ledger absent.')
        return
    validation_text = VALIDATION_WORKFLOW.read_text('utf-8')
    watched_paths = (
        "- 'docs/SUPABASE_PRODUCTION_RUNBOOK.md'",
        "- '.github/workflows/supabase-production-preflight.yml'",
        "- '.github/workflows/supabase-production-safe.yml'",
        "- '.github/workflows/sinjira-production-migration-history-guard-v25.yml'",
    )
    for marker in watched_paths:
        if validation_text.count(marker) < 2:
            errors.append(f'Le contrat Supabase doit déclencher la validation du ledger sur PR et push main: {marker}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--base-ref',
        help='Commit Git de référence à comparer pour rendre les migrations historiques immuables.',
    )
    args = parser.parse_args()

    errors = []
    rows = ledger_rows()
    versions = [v for v, _ in rows]
    if len(rows) != EXPECTED_COUNT: errors.append(f'Ledger: {len(rows)} versions au lieu de {EXPECTED_COUNT}.')
    if versions != sorted(versions): errors.append('Ledger non trié.')
    if len(versions) != len(set(versions)): errors.append('Versions dupliquées dans le ledger.')
    if not versions or versions[0] != EXPECTED_FIRST: errors.append('Première version production inattendue.')
    if not versions or versions[-1] != EXPECTED_LAST: errors.append('Dernière version production inattendue.')
    if len(rows) < len(EXPECTED_TAIL) or rows[-len(EXPECTED_TAIL):] != EXPECTED_TAIL:
        errors.append('Suffixe production V24.5.54/V25 inattendu dans le ledger.')

    local = []
    for path in sorted(MIG.glob('*.sql')):
        m = FILE_RE.fullmatch(path.name)
        if not m:
            errors.append(f'Nom de migration invalide: {path.name}')
            continue
        local.append((m.group(1), path.name))
    local_versions = [v for v, _ in local]
    if len(local_versions) != len(set(local_versions)): errors.append('Deux fichiers locaux partagent le même timestamp.')

    validate_historical_migration_diff(errors, args.base_ref)
    validate_ledger_append_only(errors, args.base_ref, rows)

    future = [(v, name) for v, name in local if v > EXPECTED_LAST]
    with tempfile.TemporaryDirectory(prefix='sinjira-ledger-') as td:
        out = Path(td) / 'supabase'
        proc = subprocess.run([sys.executable, str(BUILDER), '--output', str(out)], cwd=ROOT, capture_output=True, text=True)
        if proc.returncode:
            errors.append('Builder workspace en échec: ' + (proc.stderr or proc.stdout).strip())
        else:
            generated = []
            for path in sorted((out / 'migrations').glob('*.sql')):
                m = FILE_RE.fullmatch(path.name)
                if not m:
                    errors.append(f'Fichier workspace invalide: {path.name}')
                    continue
                generated.append((m.group(1), path.name))
            expected_files = [(v, f'{v}_{name}.sql') for v, name in rows] + future
            if generated != expected_files:
                errors.append('Le workspace lié ne reproduit pas exactement les noms et versions du ledger + migrations futures.')
            for version, name in rows:
                marker = out / 'migrations' / f'{version}_{name}.sql'
                expected = (
                    f'-- Ledger production SINJIRA™ : migration {version}_{name} déjà appliquée.\n'
                    '-- Marqueur de déploiement lié uniquement; ne contient volontairement aucun DDL.\n'
                ).encode('utf-8')
                if marker.is_symlink() or not marker.is_file() or marker.read_bytes() != expected:
                    errors.append('Marqueur historique non canonique dans le workspace.')
            for _, name in future:
                copied = out / 'migrations' / name
                if copied.is_symlink() or not copied.is_file() or copied.read_bytes() != (MIG / name).read_bytes():
                    errors.append(f'Migration future absente ou modifiée dans le workspace: {name}')

    validate_production_workflow(errors)
    validate_runbook(errors)

    if errors:
        print(f'ECHEC ledger production: {len(errors)} problème(s).')
        for err in errors: print('- ' + err)
        return 1
    diff_guard = f'; historique Git protégé depuis {args.base_ref}' if args.base_ref else ''
    print(f'OK ledger production: {EXPECTED_COUNT} versions distantes protégées; {len(future)} migration(s) future(s) transmissible(s); voie générique Supabase unique et bornée; ancien chemin redondant absent; runbook aligné sur la baseline{diff_guard}.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
