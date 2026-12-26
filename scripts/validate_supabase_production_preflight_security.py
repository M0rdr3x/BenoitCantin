#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "supabase-production-preflight.yml"

SELF_TEST = "python scripts/test_supabase_production_preflight_security.py"
SELF_CHECK = "python scripts/validate_supabase_production_preflight_security.py"
EXPECTED_RUNNER = "    runs-on: ubuntu-24.04"
EXPECTED_PYTHON = "          python-version: '3.12.14'"
CONFIRMATION = "APPLY-SUPABASE-PRODUCTION"

PINNED_ACTIONS = {
    "actions/checkout": "d23441a48e516b6c34aea4fa41551a30e30af803",
    "actions/setup-python": "ece7cb06caefa5fff74198d8649806c4678c61a1",
    "supabase/setup-cli": "3c2f5e2ae34c34e428e8e206e2c4d21fa2d20fbf",
    "actions/upload-artifact": "ea165f8d65b6e75b540449e92b4886f43607fa02",
}

REMOTE_JOB_GUARD = "    if: ${{ github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' }}"
APPLY_JOB_GUARD = (
    "    if: ${{ github.event_name == 'workflow_dispatch' && inputs.apply == true && "
    "inputs.confirmation == 'APPLY-SUPABASE-PRODUCTION' && github.ref == 'refs/heads/main' }}"
)
REMOTE_STEP_GUARD = "if: ${{ github.event_name == 'workflow_dispatch' && steps.auth.outputs.ready == 'true' }}"
APPLY_STEP_GUARD = "if: ${{ github.event_name == 'workflow_dispatch' && inputs.apply == true && steps.auth.outputs.ready == 'true' }}"

REMOTE_STEPS = (
    "Auditer l’inventaire Edge Functions de production",
    "Lier le projet de production dans le workspace protégé",
    "Exporter l'historique exact des migrations de production",
    "Publier l'historique distant comme artefact de prévol",
    "Auditer les fonctions SQL déjà en production",
    "Comparer l'historique des migrations",
    "Prévisualiser les migrations sans modifier la production",
)

APPLY_STEPS = (
    "Appliquer les migrations de production depuis le workspace protégé",
    "Auditer les fonctions SQL après migrations",
    "Garantir les secrets Edge Functions indispensables",
    "Déployer toutes les Edge Functions du workspace protégé",
    "Vérifier les Edge Functions déployées",
    "Prouver l'inventaire exact des migrations appliquées",
    "Vérifier l'historique et le dry-run après déploiement",
)

REMOTE_REQUIREMENTS = {
    "Détecter les secrets de connexion Supabase": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Auditer l’inventaire Edge Functions de production": ("SUPABASE_ACCESS_TOKEN",),
    "Lier le projet de production dans le workspace protégé": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Exporter l'historique exact des migrations de production": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Auditer les fonctions SQL déjà en production": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Comparer l'historique des migrations": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Prévisualiser les migrations sans modifier la production": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
}

APPLY_REQUIREMENTS = {
    "Détecter les secrets de connexion Supabase pour l'application": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Revalider la cible production après approbation": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Appliquer les migrations de production depuis le workspace protégé": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Auditer les fonctions SQL après migrations": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Garantir les secrets Edge Functions indispensables": ("SUPABASE_ACCESS_TOKEN", "OPTIONAL_RESEND_API_KEY"),
    "Déployer toutes les Edge Functions du workspace protégé": ("SUPABASE_ACCESS_TOKEN",),
    "Vérifier les Edge Functions déployées": ("SUPABASE_ACCESS_TOKEN",),
    "Prouver l'inventaire exact des migrations appliquées": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
    "Vérifier l'historique et le dry-run après déploiement": ("SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"),
}


def job_block(text: str, name: str) -> str:
    marker = f"  {name}:\n"
    start = text.find(marker)
    if start < 0:
        return ""
    following = re.search(r"(?m)^  [A-Za-z0-9_-]+:\n", text[start + len(marker):])
    if following is None:
        return text[start:]
    end = start + len(marker) + following.start()
    return text[start:end]


def step_block(job: str, name: str) -> str:
    marker = f"      - name: {name}\n"
    start = job.find(marker)
    if start < 0:
        return ""
    following = job.find("\n      - name: ", start + len(marker))
    return job[start:] if following < 0 else job[start:following]


def has_exact_line(block: str, line: str) -> bool:
    return line in block.splitlines()


def require_step_env(errors: list[str], job: str, name: str, required: tuple[str, ...]) -> None:
    block = step_block(job, name)
    if not block:
        errors.append(f"Étape distante obligatoire absente: {name}")
        return
    if "\n        env:\n" not in block:
        errors.append(f"L'étape distante n'a pas d'env local: {name}")
        return
    shell = block.partition("        run: |\n")[2]
    if not shell.startswith("          set -euo pipefail\n          umask 077\n"):
        errors.append(f"Permissions temporaires privées obligatoires: {name}")
    for key in required:
        if f"          {key}:" not in block:
            errors.append(f"Secret/env {key} non borné à l'étape: {name}")


def validate_text(text: str) -> list[str]:
    errors: list[str] = []

    if "permissions:\n  contents: read\n" not in text:
        errors.append("Le workflow doit conserver permissions.contents en lecture seule.")
    if "contents: write" in text:
        errors.append("Une permission contents: write est interdite dans le workflow production.")
    if "continue-on-error:" in text:
        errors.append("continue-on-error est interdit dans ce workflow production fail-closed.")
    if re.search(r"(^|\n)\s*set\s+-x(?:\s|$)", text):
        errors.append("set -x est interdit afin de réduire le risque d'exposition de secrets.")
    if "ubuntu-latest" in text:
        errors.append("ubuntu-latest est interdit pour ce workflow production sensible.")

    jobs = {
        name: job_block(text, name)
        for name in ("local-preflight", "remote-preflight", "apply-production")
    }
    for name, block in jobs.items():
        if not block:
            errors.append(f"Job de frontière obligatoire absent: {name}")

    if text.count(EXPECTED_RUNNER) != 3:
        errors.append("Les trois jobs doivent utiliser exactement ubuntu-24.04.")
    if text.count(EXPECTED_PYTHON) != 3:
        errors.append("Les trois jobs doivent figer Python exactement à 3.12.14.")
    if text.count("          persist-credentials: false") != 3:
        errors.append("Les trois checkouts doivent conserver persist-credentials: false.")

    for job_name, block in jobs.items():
        checkout = step_block(block, "Checkout")
        exact = step_block(block, "Vérifier le commit exact du workflow")
        if not has_exact_line(checkout, "          ref: ${{ github.sha }}"):
            errors.append(f"Checkout non lié au commit exact: {job_name}")
        if not has_exact_line(exact, '          test "$(git rev-parse HEAD)" = "$GITHUB_SHA"') or not has_exact_line(exact, "          set -euo pipefail"):
            errors.append(f"Vérification du commit exact absente: {job_name}")
        if not (0 <= block.find("- name: Checkout") <
                block.find("- name: Vérifier le commit exact du workflow") <
                block.find("- name: Configurer Python")):
            errors.append(f"Ordre de vérification du commit exact invalide: {job_name}")

    # Cleanup must remain unconditional and after every privileged operation.
    for job_name in ("remote-preflight", "apply-production"):
        job = jobs[job_name]
        cleanup = step_block(job, "Nettoyer les diagnostics privilégiés temporaires")
        summary_name = "ÉTAT PRÉVOL DISTANT" if job_name == "remote-preflight" else "ÉTAT PRODUCTION"
        cleanup_line = '          rm -f -- "$RUNNER_TEMP"/sinjira-*.txt "$RUNNER_TEMP"/sinjira-migration-history*.json'
        if not all(has_exact_line(cleanup, line) for line in (
            "        if: ${{ always() }}", "          set -euo pipefail", cleanup_line,
        )):
            errors.append(f"Nettoyage privé obligatoire: {job_name}")
        last = "Prévisualiser les migrations sans modifier la production" if job_name == "remote-preflight" else "Vérifier l'historique et le dry-run après déploiement"
        if not (0 <= job.find("- name: " + last) <
                job.find("- name: Nettoyer les diagnostics privilégiés temporaires") <
                job.find("- name: " + summary_name)):
            errors.append(f"Ordre du nettoyage privé invalide: {job_name}")

    audit_line = '          python scripts/audit_remote_edge_inventory.py >> "$GITHUB_STEP_SUMMARY"'
    for job_name, name in (
        ("remote-preflight", "Auditer l’inventaire Edge Functions de production"),
        ("apply-production", "Revalider la cible production après approbation"),
        ("apply-production", "Vérifier les Edge Functions déployées"),
    ):
        block = step_block(jobs[job_name], name)
        if not has_exact_line(block, audit_line) or "grep " in block or "supabase functions list" in block:
            errors.append(f"Inventaire Edge exact obligatoire: {job_name}")
    if text.splitlines().count(audit_line) != 3:
        errors.append("Inventaire Edge exact obligatoire aux trois frontières.")
    self_test_line = "          python scripts/audit_remote_edge_inventory.py --self-test"
    if (text.splitlines().count(self_test_line) != 2
            or not has_exact_line(jobs["local-preflight"], self_test_line)
            or not has_exact_line(jobs["apply-production"], self_test_line)
            or jobs["apply-production"].find(self_test_line) > jobs["apply-production"].find("- name: Détecter les secrets de connexion Supabase pour l'application")):
        errors.append("Auto-test local de l'inventaire Edge obligatoire.")
    if text.count("      - 'scripts/audit_remote_edge_inventory.py'") != 2:
        errors.append("Déclencheurs de l'inventaire Edge obligatoires.")
    # The public repository must never publish raw privileged CLI diagnostics.
    diagnostics = (
        "          (cd .prod-workspace && supabase db lint --linked --schema public --level error --fail-on error) > \"$RUNNER_TEMP/sinjira-db-lint-before.txt\" 2>&1",
        "          (cd .prod-workspace && supabase migration list --linked --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-migrations-before.txt\" 2>&1",
        "          (cd .prod-workspace && supabase db push --linked --dry-run --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-dry-run.txt\" 2>&1",
        "          (cd .prod-workspace && supabase db lint --linked --schema public --level error --fail-on error) > \"$RUNNER_TEMP/sinjira-db-lint-approval.txt\" 2>&1",
        "          (cd .prod-workspace && supabase migration list --linked --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-migrations-approval.txt\" 2>&1",
        "          (cd .prod-workspace && supabase db push --linked --dry-run --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-dry-run-approval.txt\" 2>&1",
        "          (cd .prod-workspace && supabase db lint --linked --schema public --level error --fail-on error) > \"$RUNNER_TEMP/sinjira-db-lint-after.txt\" 2>&1",
        "          (cd .prod-workspace && supabase migration list --linked --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-migrations-after.txt\" 2>&1",
        "          (cd .prod-workspace && supabase db push --linked --dry-run --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-dry-run-after.txt\" 2>&1",
    )
    diagnostics += (
        '          (cd .prod-workspace && supabase db push --linked --password "$SUPABASE_DB_PASSWORD") > "$RUNNER_TEMP/sinjira-db-apply.txt" 2>&1',
        '          (cd .prod-workspace && supabase functions deploy --project-ref "$PROJECT_ID" --use-api) > "$RUNNER_TEMP/sinjira-edge-deploy.txt" 2>&1',
    )
    fetch_line = '          (cd "$tmp" && supabase migration fetch --linked) > "$tmp/fetch.log" 2>&1'
    if sum(line == fetch_line for line in text.splitlines()) != 3:
        errors.append("Sortie de récupération privilégiée non confinée.")
    for command in diagnostics:
        if text.splitlines().count(command) != 1:
            errors.append("Sortie de diagnostic privilégiée non confinée.")
    if re.search(r"(?m)^\s*(?:cat|tail|head|less|more)\b[^\n]*(?:sinjira-[^\n]*\.txt|fetch\.log)", text):
        errors.append("Publication brute de diagnostics de production interdite.")
    if re.search(r"(?m)^\s*[^#\n]*supabase (?:db lint|migration list|db push --linked|functions list|functions deploy|migration fetch)[^\n]*\|\s*tee\b", text):
        errors.append("Publication brute de diagnostics de production interdite.")

    uses = re.findall(r"(?m)^\s*-?\s*uses:\s+(\S+)", text)
    if not uses:
        errors.append("Aucune action réutilisable détectée.")
    allowed = {f"{action}@{sha}" for action, sha in PINNED_ACTIONS.items()}
    for target in uses:
        if target not in allowed:
            errors.append(f"Action réutilisable non approuvée ou non immuable: {target}")
    for action, sha in PINNED_ACTIONS.items():
        if f"uses: {action}@{sha}" not in text:
            errors.append(f"Action épinglée attendue absente: {action}@{sha}")

    for trigger_path in (
        "      - 'scripts/validate_supabase_production_preflight_security.py'",
        "      - 'scripts/test_supabase_production_preflight_security.py'",
        "      - 'scripts/test_production_edge_quarantine.py'",
        "      - 'scripts/audit_production_migration_history.py'",
        "      - '.github/workflows/supabase-production-preflight.yml'",
        "      - 'docs/SUPABASE_PRODUCTION_RUNBOOK.md'",
    ):
        if text.count(trigger_path) < 2:
            errors.append(f"Chemin critique absent des déclencheurs PR/push: {trigger_path.strip()}")

    if "      confirmation:" not in text or CONFIRMATION not in text or 'default: "PREFLIGHT_ONLY"' not in text:
        errors.append("L'entrée de confirmation textuelle production est absente ou incomplète.")
    if "group: supabase-production-${{ github.event_name == 'workflow_dispatch' && 'manual' || github.ref }}" not in text:
        errors.append("Les lancements manuels production doivent partager une concurrence sérialisée.")

    local = jobs["local-preflight"]
    if local:
        if "${{ secrets." in local:
            errors.append("Le prévol local ne doit référencer aucun secret production.")
        if re.search(r"(?m)^\s+supabase\s", local) or "&& supabase " in local:
            errors.append("Le prévol local ne doit exécuter aucune commande Supabase CLI.")
        if "environment:" in local:
            errors.append("Le prévol local ne doit pas dépendre de l'environment production.")
        setup_at = local.find(f"uses: actions/setup-python@{PINNED_ACTIONS['actions/setup-python']}")
        self_test_at = local.find(SELF_TEST)
        self_check_at = local.find(SELF_CHECK)
        validate_at = local.find("- name: Vérifier le dépôt Supabase")
        if min(setup_at, self_test_at, self_check_at, validate_at) < 0:
            errors.append("La chaîne locale Python → auto-test → contrat → validations est incomplète.")
        elif not setup_at < self_test_at < self_check_at < validate_at:
            errors.append("L'ordre doit rester Python → auto-test sécurité → contrat sécurité → validations Supabase.")
        if "python scripts/test_production_edge_quarantine.py" not in local:
            errors.append("Tests de quarantaine Edge absents du prévol local.")
        for command in (
            "python scripts/validate_supabase.py",
            "python scripts/validate_edge_function_inventory.py",
            "python scripts/validate_social_rls_contract.py",
            "python scripts/validate_production_migration_ledger.py",
            "python scripts/build_supabase_production_workspace.py --output .prod-workspace/supabase",
        ):
            if command not in local:
                errors.append(f"Prévol local incomplet: {command}")

    remote = jobs["remote-preflight"]
    if remote:
        if not has_exact_line(remote, REMOTE_JOB_GUARD):
            errors.append("Le prévol distant doit être réservé au workflow_dispatch manuel au niveau exact du job.")
        if "environment: production" in remote:
            errors.append("Le prévol distant non mutant ne doit pas franchir la frontière d'application production.")
        intent = step_block(remote, "Vérifier l'intention manuelle")
        for marker in (
            '          REQUESTED_APPLY: ${{ inputs.apply }}',
            '          REQUESTED_CONFIRMATION: ${{ inputs.confirmation }}',
            '[ "$GITHUB_REF" != "refs/heads/main" ]',
            'case "$REQUESTED_APPLY" in',
            f'[ "$REQUESTED_CONFIRMATION" != "{CONFIRMATION}" ]',
            '[ "$REQUESTED_CONFIRMATION" != "PREFLIGHT_ONLY" ]',
            "exit 64",
            "exit 65",
            "*) exit 66 ;;",
        ):
            if marker not in intent:
                errors.append(f"Prévol distant sans verrou d'intention attendu: {marker}")
        shell = intent.partition("        run: |\n")[2]
        if not shell or "${{" in shell:
            errors.append("Interpolation directe interdite dans le shell d'intention.")
        for name in REMOTE_STEPS:
            block = step_block(remote, name)
            if not block:
                errors.append(f"Étape de prévol distant obligatoire absente: {name}")
            elif REMOTE_STEP_GUARD not in block:
                errors.append(f"Étape distante accessible hors lancement manuel authentifié: {name}")
        for name, required in REMOTE_REQUIREMENTS.items():
            require_step_env(errors, remote, name, required)
        export = step_block(remote, "Exporter l'historique exact des migrations de production")
        upload = step_block(remote, "Publier l'historique distant comme artefact de prévol")
        audit_command = 'python scripts/audit_production_migration_history.py --remote-dir "$tmp/supabase/migrations"'
        if not has_exact_line(export, '          ' + audit_command + ' --summary-only > "$RUNNER_TEMP/sinjira-migration-history.json"') or not has_exact_line(export, fetch_line):
            errors.append("Réconciliation distante obligatoire avant déploiement.")
        elif export.index(audit_command) < export.index('supabase migration fetch --linked'):
            errors.append("Réconciliation distante doit suivre la lecture des migrations.")
        if not has_exact_line(upload, "          path: ${{ runner.temp }}/sinjira-migration-history.json"):
            errors.append("Artefact distant limité aux métadonnées JSON.")
        if "/tmp/supabase-production-migrations" in remote:
            errors.append("Export du SQL distant interdit dans les artefacts.")
        if not (0 <= remote.find("- name: Exporter l'historique exact des migrations de production") <
                remote.find("- name: Prévisualiser les migrations sans modifier la production")):
            errors.append("Réconciliation distante doit précéder le dry-run.")
        for block in (export,):
            if not has_exact_line(block, "          set -euo pipefail") or not has_exact_line(block, """          trap 'rm -rf -- "$tmp"' EXIT"""):
                errors.append("Réconciliation distante sans fermeture sûre ou nettoyage.")

        dry = step_block(remote, "Prévisualiser les migrations sans modifier la production")
        summary = step_block(remote, "ÉTAT PRÉVOL DISTANT")
        for marker in (
            "          PREFLIGHT_STATUS: ${{ job.status }}",
            "          AUTH_READY: ${{ steps.auth.outputs.ready }}",
            "          DRY_RUN_OUTCOME: ${{ steps.remote_dry_run.outcome }}",
            'if [ "$PREFLIGHT_STATUS" != "success" ] || [ "$AUTH_READY" != "true" ] || [ "$DRY_RUN_OUTCOME" != "success" ]; then',
        ):
            if marker not in summary:
                errors.append("Résumé distant sans preuve de succès complet.")
        if not has_exact_line(summary, "            exit 67") or not has_exact_line(summary, "        if: ${{ always() }}"):
            errors.append("Résumé distant sans refus bloquant.")
        if not has_exact_line(dry, "        id: remote_dry_run"):
            errors.append("Identifiant dry-run distant absent.")

        if "supabase secrets set" in remote:
            errors.append("Le prévol distant ne doit jamais modifier les secrets Supabase.")
        if "supabase functions deploy" in remote:
            errors.append("Le prévol distant ne doit jamais déployer d'Edge Function.")
        write_push = '(cd .prod-workspace && supabase db push --linked --password "$SUPABASE_DB_PASSWORD")'
        if write_push in remote:
            errors.append("Le prévol distant ne doit jamais exécuter db push en écriture.")
        if '(cd .prod-workspace && supabase db push --linked --dry-run --password "$SUPABASE_DB_PASSWORD")' not in remote:
            errors.append("Le prévol distant doit conserver le dry-run borné au workspace protégé.")

    apply = jobs["apply-production"]
    if apply:
        if not has_exact_line(apply, APPLY_JOB_GUARD):
            errors.append("Le job d'application doit exiger workflow_dispatch + apply=true + confirmation + main au niveau exact du job.")
        if not has_exact_line(apply, "    environment: production"):
            errors.append("Le job d'application doit être attaché à l'environment GitHub production.")
        if not has_exact_line(apply, "    needs: [local-preflight, remote-preflight]"):
            errors.append("L'application doit dépendre des prévols local et distant.")
        if "python scripts/validate_production_migration_ledger.py" not in apply:
            errors.append("L'application doit revalider le ledger après la frontière d'environment.")
        if "python scripts/build_supabase_production_workspace.py --output .prod-workspace/supabase" not in apply:
            errors.append("L'application doit reconstruire le workspace protégé après la frontière d'environment.")

        approval = step_block(apply, "Revalider la cible production après approbation")
        if not approval.rstrip().endswith(audit_line.strip()):
            errors.append("Inventaire Edge exact obligatoire en dernière commande de revalidation après approbation.")
        if not has_exact_line(approval, "        if: ${{ steps.auth.outputs.ready == 'true' }}"):
            errors.append("Garde Auth de revalidation après approbation obligatoire.")
        approval_at = apply.find("- name: Revalider la cible production après approbation")
        for write_step in (
            "Appliquer les migrations de production depuis le workspace protégé",
            "Garantir les secrets Edge Functions indispensables",
            "Déployer toutes les Edge Functions du workspace protégé",
        ):
            if not 0 <= approval_at < apply.find("- name: " + write_step):
                errors.append("Inventaire Edge après approbation doit précéder toute écriture.")
        for marker in (
            '(cd .prod-workspace && supabase link --project-ref "$PROJECT_ID" --password "$SUPABASE_DB_PASSWORD")',
            '(cd .prod-workspace && supabase db lint --linked --schema public --level error --fail-on error)',
            '(cd .prod-workspace && supabase migration list --linked --password "$SUPABASE_DB_PASSWORD")',
            '(cd .prod-workspace && supabase db push --linked --dry-run --password "$SUPABASE_DB_PASSWORD")',
        ):
            if marker not in approval:
                errors.append(f"Revalidation post-environment incomplète: {marker}")

        audit_command = 'python scripts/audit_production_migration_history.py --remote-dir "$tmp/supabase/migrations"'
        if not has_exact_line(approval, '          ' + audit_command + ' --summary-only > "$RUNNER_TEMP/sinjira-migration-history-approval.json"') or not has_exact_line(approval, fetch_line):
            errors.append("Réconciliation après approbation obligatoire.")
        elif 'supabase db push --linked --dry-run' in approval and not approval.index('supabase migration fetch --linked') < approval.index(audit_command) < approval.index('supabase db push --linked --dry-run'):
            errors.append("Réconciliation après approbation doit précéder le dry-run.")
        if not (0 <= apply.find("- name: Revalider la cible production après approbation") <
                apply.find("- name: Appliquer les migrations de production depuis le workspace protégé")):
            errors.append("Réconciliation après approbation doit précéder toute application.")
        if not has_exact_line(approval, "          set -euo pipefail") or not has_exact_line(approval, """          trap 'rm -rf -- "$tmp"' EXIT"""):
            errors.append("Réconciliation après approbation sans fermeture sûre ou nettoyage.")

        for name in APPLY_STEPS:
            block = step_block(apply, name)
            if not block:
                errors.append(f"Étape apply obligatoire absente: {name}")
            elif APPLY_STEP_GUARD not in block:
                errors.append(f"Étape apply sans garde workflow_dispatch + apply=true + auth: {name}")
        for name, required in APPLY_REQUIREMENTS.items():
            require_step_env(errors, apply, name, required)

        proof = step_block(apply, "Prouver l'inventaire exact des migrations appliquées")
        for marker in (
            '        id: final_history',
            '          set -euo pipefail',
            """          trap 'rm -rf -- "$tmp"' EXIT""",
            '          (cd "$tmp" && supabase migration fetch --linked) > "$tmp/fetch.log" 2>&1',
            '          python scripts/audit_production_migration_history.py --remote-dir "$tmp/supabase/migrations" --summary-only --after-apply > "$tmp/history.json"',
        ):
            if not has_exact_line(proof, marker):
                errors.append("Preuve finale de l'inventaire distant absente ou incomplète.")
        if not (0 <= apply.find("- name: Vérifier les Edge Functions déployées") <
                apply.find("- name: Prouver l'inventaire exact des migrations appliquées") <
                apply.find("- name: Vérifier l'historique et le dry-run après déploiement")):
            errors.append("Ordre de preuve finale invalide.")
        final = step_block(apply, "Vérifier l'historique et le dry-run après déploiement")
        live_line = '          python scripts/audit_remote_security_postconditions.py >> "$GITHUB_STEP_SUMMARY"'
        final_success = '          echo \'### Vérification finale Supabase depuis le workspace protégé et postconditions SQL — réussi (détails non publiés)\' >> "$GITHUB_STEP_SUMMARY"'
        dry_line = '          (cd .prod-workspace && supabase db push --linked --dry-run --password "$SUPABASE_DB_PASSWORD") > "$RUNNER_TEMP/sinjira-dry-run-after.txt" 2>&1'
        expected_final_shell = (
            '          set -euo pipefail',
            '          umask 077',
            '          (cd .prod-workspace && supabase migration list --linked --password "$SUPABASE_DB_PASSWORD") > "$RUNNER_TEMP/sinjira-migrations-after.txt" 2>&1',
            dry_line, live_line, final_success,
        )
        final_shell = tuple(final.partition("        run: |\n")[2].rstrip().splitlines())
        if final_shell != expected_final_shell:
            errors.append("Bloc Bash final non conforme: preuve SQL obligatoire et non contournable.")
        if (text.splitlines().count(live_line) != 1
                or not all(has_exact_line(final, line) for line in (
                    '        id: final_verify', '        ' + APPLY_STEP_GUARD, '          set -euo pipefail',
                    dry_line, live_line, final_success))
                or not 0 <= final.find(dry_line) < final.find(live_line) < final.find(final_success)
                or not final.rstrip().endswith(final_success.strip())):
            errors.append("Preuve finale des postconditions SQL distantes obligatoire.")
        for script in ("audit_remote_security_postconditions", "validate_production_security_postconditions"):
            check = f"          python scripts/{script}.py --self-test"
            trigger = f"      - 'scripts/{script}.py'"
            if (text.splitlines().count(check) != 2
                    or not has_exact_line(jobs["local-preflight"], check)
                    or not has_exact_line(apply, check)
                    or not 0 <= apply.find(check) < apply.find("- name: Détecter les secrets de connexion Supabase pour l'application")
                    or text.splitlines().count(trigger) != 2):
                errors.append("Auto-tests des postconditions SQL obligatoires aux deux frontières.")
        summary = step_block(apply, "ÉTAT PRODUCTION")
        for marker in (
            '        if: ${{ always() }}',
            '          APPLY_STATUS: ${{ job.status }}',
            '          AUTH_READY: ${{ steps.auth.outputs.ready }}',
            '          HISTORY_OUTCOME: ${{ steps.final_history.outcome }}',
            '          VERIFY_OUTCOME: ${{ steps.final_verify.outcome }}',
            '          if [ "$APPLY_STATUS" = "success" ] && [ "$AUTH_READY" = "true" ] && [ "$HISTORY_OUTCOME" = "success" ] && [ "$VERIFY_OUTCOME" = "success" ]; then',
            '            exit 68',
        ):
            if not has_exact_line(summary, marker):
                errors.append("Résumé final sans preuve complète de réussite ou refus bloquant.")
        for block in (step_block(remote, "ÉTAT PRÉVOL DISTANT"), summary):
            shell = block.partition("        run: |\n")[2]
            if not shell or "${{" in shell:
                errors.append("Interpolation directe interdite dans le shell de résumé.")

        secret_step = step_block(apply, "Garantir les secrets Edge Functions indispensables")
        if "SUPABASE_DB_PASSWORD:" in secret_step:
            errors.append("Le mot de passe DB ne doit pas être exposé à l'étape des secrets Edge Functions.")
        apply_db = step_block(apply, "Appliquer les migrations de production depuis le workspace protégé")
        if '(cd .prod-workspace && supabase db push --linked --password "$SUPABASE_DB_PASSWORD")' not in apply_db:
            errors.append("Le db push production doit rester borné au workspace protégé dans le job d'application.")
        deploy = step_block(apply, "Déployer toutes les Edge Functions du workspace protégé")
        if '(cd .prod-workspace && supabase functions deploy --project-ref "$PROJECT_ID" --use-api)' not in deploy:
            errors.append("Le déploiement Edge Functions doit rester borné au workspace protégé dans le job d'application.")

    outside_apply = text.replace(apply, "", 1) if apply else text
    for marker, label in (
        ('supabase secrets set', "écriture de secrets"),
        ('(cd .prod-workspace && supabase db push --linked --password "$SUPABASE_DB_PASSWORD")', "db push en écriture"),
        ('supabase functions deploy', "déploiement Edge Functions"),
    ):
        if marker in outside_apply:
            errors.append(f"Primitive mutante hors job apply-production: {label}")

    for line in text.splitlines():
        if "${{ secrets." in line and not re.match(
            r"^ {10}(SUPABASE_ACCESS_TOKEN|SUPABASE_DB_PASSWORD|OPTIONAL_RESEND_API_KEY):", line
        ):
            errors.append(f"Référence de secret hors env d'étape autorisé: {line.strip()}")

    for marker in (
        "🟡 PRÉVOL PR",
        "🟡 PRÉVOL SEULEMENT",
        "aucun secret production exposé au run PR",
        "aucun secret production exposé au run push",
        "⛔ NON SYNCHRONISÉ",
        "🟡 PRÉVOL MANUEL SEULEMENT",
        "✅ APPLIQUÉ ET VÉRIFIÉ",
        "❌ ÉCHEC OU SYNCHRONISATION PARTIELLE",
    ):
        if marker not in text:
            errors.append(f"Résumé production sans frontière de confiance attendue: {marker}")

    # Les cinq fonctions absentes du workspace doivent rester actives en
    # production : --prune les supprimerait, --no-verify-jwt contournerait
    # la configuration d'authentification revue.
    for forbidden in ("--include-all", "--prune", "--no-verify-jwt",
                      "supabase migration repair", "supabase db reset --linked"):
        if forbidden in text:
            errors.append(f"Primitive interdite dans le workflow production: {forbidden}")

    return errors


def main() -> int:
    if not WORKFLOW.is_file():
        print(f"Workflow introuvable: {WORKFLOW}")
        return 2
    errors = validate_text(WORKFLOW.read_text(encoding="utf-8"))
    if errors:
        print("Contrat sécurité préflight Supabase production: ÉCHEC")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Contrat sécurité préflight Supabase production: OK")
    print("- prévol local strictement sans secret ni Supabase CLI")
    print("- prévol distant manuel limité aux lectures, audits et dry-run")
    print("- application limitée à main + apply=true + confirmation textuelle")
    print("- job mutant isolé derrière environment: production")
    print("- cible, ledger et workspace revalidés après la frontière d'environnement")
    print("- actions immuables, runners/Python figés et secrets bornés aux étapes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
