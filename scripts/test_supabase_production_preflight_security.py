#!/usr/bin/env python3
from pathlib import Path
import sys
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_supabase_production_preflight_security import (  # noqa: E402
    APPLY_JOB_GUARD,
    APPLY_STEP_GUARD,
    CONFIRMATION,
    PINNED_ACTIONS,
    REMOTE_JOB_GUARD,
    SELF_CHECK,
    SELF_TEST,
    validate_text,
)

WORKFLOW = ROOT / ".github" / "workflows" / "supabase-production-preflight.yml"


class SupabaseProductionPreflightSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.valid = WORKFLOW.read_text(encoding="utf-8")

    def assertRejected(self, text: str, fragment: str):
        self.assertNotEqual(text, self.valid, "La mutation doit réellement modifier le workflow.")
        errors = validate_text(text)
        self.assertTrue(errors, "La mutation dangereuse aurait dû être refusée.")
        self.assertTrue(
            any(fragment in error for error in errors),
            f"Erreur attendue contenant {fragment!r}; reçu: {errors}",
        )

    def test_current_workflow_is_accepted(self):
        self.assertEqual(validate_text(self.valid), [])

    def test_exact_checkout_is_required_in_all_jobs(self):
        marker = "          ref: ${{ github.sha }}"
        self.assertEqual(self.valid.count(marker), 3)
        for i in range(3):
            parts = self.valid.split(marker)
            bad = marker.join(parts[:i+1]) + "          ref: main" + marker.join(parts[i+1:])
            self.assertRejected(bad, "Checkout non lié au commit exact")

    def test_commit_identity_check_is_required(self):
        marker = '          test "$(git rev-parse HEAD)" = "$GITHUB_SHA"'
        self.assertEqual(self.valid.count(marker), 3)
        self.assertRejected(self.valid.replace(marker, "          echo unchecked", 1), "Vérification du commit exact absente")

    def test_remote_summary_requires_actual_dry_run_success(self):
        marker = '[ "$DRY_RUN_OUTCOME" != "success" ]'
        self.assertIn(marker, self.valid)
        self.assertRejected(self.valid.replace(marker, "false", 1), "Résumé distant sans preuve de succès complet")

    def test_private_umask_required_in_every_privileged_step(self):
        marker = "          umask 077\n"
        parts = self.valid.split(marker)
        self.assertEqual(len(parts), 17)
        for i in range(16):
            with self.subTest(step=i):
                bad = marker.join(parts[:i+1]) + "          umask 022\n" + marker.join(parts[i+1:])
                self.assertRejected(bad, "Permissions temporaires privées obligatoires")

    def test_unconditional_cleanup_is_required_in_both_jobs(self):
        marker = '          rm -f -- "$RUNNER_TEMP"/sinjira-*.txt "$RUNNER_TEMP"/sinjira-migration-history*.json'
        parts = self.valid.split(marker)
        self.assertEqual(len(parts), 3)
        for i in range(2):
            with self.subTest(job=i):
                self.assertRejected(marker.join(parts[:i+1]) + "          echo skipped" + marker.join(parts[i+1:]), "Nettoyage privé obligatoire")
        step = "      - name: Nettoyer les diagnostics privilégiés temporaires\n"
        parts = self.valid.split(step)
        self.assertEqual(len(parts), 3)
        for i in range(1,3):
            changed = parts.copy()
            changed[i] = changed[i].replace("        if: ${{ always() }}", "        if: ${{ success() }}", 1)
            self.assertRejected(step.join(changed), "Nettoyage privé obligatoire")

    def test_exact_edge_inventory_required_at_three_boundaries(self):
        marker = '          python scripts/audit_remote_edge_inventory.py >> "$GITHUB_STEP_SUMMARY"'
        parts = self.valid.split(marker)
        self.assertEqual(len(parts), 4)
        for i in range(3):
            for bad in ("          echo skipped", marker + " || true",
                        '          grep -Fq "$name" "$RUNNER_TEMP/inventory.txt"'):
                with self.subTest(boundary=i, mutation=bad):
                    self.assertRejected(marker.join(parts[:i+1]) + bad + marker.join(parts[i+1:]),
                                        "Inventaire Edge exact obligatoire")
        check = "          python scripts/audit_remote_edge_inventory.py --self-test"
        parts = self.valid.split(check)
        self.assertEqual(len(parts), 3)
        for i in range(2):
            self.assertRejected(check.join(parts[:i+1]) + "          echo skipped" + check.join(parts[i+1:]),
                                "Auto-test local de l'inventaire Edge obligatoire.")
        # Two checks in the same job cannot substitute for a fresh post-approval check.
        self.assertRejected(parts[0] + check + "\n" + check + parts[1] + parts[2],
                            "Auto-test local de l'inventaire Edge obligatoire.")

    def test_post_approval_inventory_must_precede_writes(self):
        name = "      - name: Revalider la cible production après approbation\n"
        next_name = "      - name: Appliquer les migrations de production depuis le workspace protégé\n"
        marker = '          python scripts/audit_remote_edge_inventory.py >> "$GITHUB_STEP_SUMMARY"'
        start = self.valid.index(name)
        end = self.valid.index(next_name, start)
        approval = self.valid[start:end]
        self.assertIn(marker, approval)
        early = approval.replace(marker + "\n", "").replace("          umask 077\n", "          umask 077\n" + marker + "\n", 1)
        self.assertRejected(self.valid[:start] + early + self.valid[end:],
                            "Inventaire Edge exact obligatoire en dernière commande")
        skipped = approval.replace("        if: ${{ steps.auth.outputs.ready == 'true' }}", "        if: ${{ false }}", 1)
        self.assertRejected(self.valid[:start] + skipped + self.valid[end:],
                            "Garde Auth de revalidation après approbation obligatoire")
        after_write = self.valid.index("      - name: Auditer les fonctions SQL après migrations\n", end)
        self.assertRejected(self.valid[:start] + self.valid[end:after_write] + approval + self.valid[after_write:],
                            "Inventaire Edge après approbation doit précéder toute écriture")

    def test_diagnostics_must_remain_private(self):
        marker = '> "$RUNNER_TEMP/sinjira-db-lint-before.txt" 2>&1'
        self.assertIn(marker, self.valid)
        self.assertRejected(self.valid.replace(marker, "| tee /tmp/sinjira-db-lint-before.txt", 1), "Sortie de diagnostic privilégiée non confinée")
        self.assertRejected(self.valid.replace(marker, "", 1), "Sortie de diagnostic privilégiée non confinée")

    def test_write_diagnostics_must_remain_private(self):
        for filename in ("sinjira-db-apply.txt", "sinjira-edge-deploy.txt"):
            marker = f' > "$RUNNER_TEMP/{filename}" 2>&1'
            self.assertEqual(self.valid.count(marker), 1)
            self.assertRejected(self.valid.replace(marker, "", 1), "Sortie de diagnostic privilégiée non confinée")
            self.assertRejected(self.valid.replace(marker, marker + " || true", 1), "Sortie de diagnostic privilégiée non confinée")

    def test_all_three_fetch_diagnostics_must_remain_private(self):
        marker = '          (cd "$tmp" && supabase migration fetch --linked) > "$tmp/fetch.log" 2>&1'
        self.assertEqual(self.valid.count(marker), 3)
        parts = self.valid.split(marker)
        for i in range(3):
            with self.subTest(boundary=i):
                bad = marker.join(parts[:i+1]) + marker.split(" > ")[0] + marker.join(parts[i+1:])
                self.assertRejected(bad, "Sortie de récupération privilégiée non confinée")

    def test_raw_fetch_log_must_not_be_published(self):
        marker = '          (cd "$tmp" && supabase migration fetch --linked) > "$tmp/fetch.log" 2>&1'
        self.assertRejected(self.valid.replace(marker, marker + '\n          cat "$tmp/fetch.log"', 1), "Publication brute de diagnostics de production interdite")

    def test_raw_diagnostic_summary_is_rejected(self):
        marker = '          echo "Historique distant aligné sur le ledger (métadonnées uniquement)."'
        self.assertIn(marker, self.valid)
        bad = self.valid.replace(marker, '          cat "$RUNNER_TEMP/sinjira-db-lint-before.txt" >> "$GITHUB_STEP_SUMMARY"\n' + marker, 1)
        self.assertRejected(bad, "Publication brute de diagnostics de production interdite")

    def test_post_apply_history_proof_is_required(self):
        marker = ' --after-apply > "$tmp/history.json"'
        self.assertIn(marker, self.valid)
        self.assertRejected(self.valid.replace(marker, ' > "$tmp/history.json"', 1), "Preuve finale de l'inventaire distant")

    def test_live_sql_proof_cannot_be_skipped_or_masked(self):
        line = '          python scripts/audit_remote_security_postconditions.py >> "$GITHUB_STEP_SUMMARY"'
        self.assertEqual(self.valid.count(line), 1)
        for mutation in ("          echo skipped", line + " || true", "          # " + line.strip()):
            self.assertRejected(self.valid.replace(line, mutation, 1),
                                "Preuve finale des postconditions SQL distantes obligatoire")
        lines = self.valid.splitlines()
        i = lines.index(line)
        lines[i], lines[i+1] = lines[i+1], lines[i]
        self.assertRejected("\n".join(lines) + "\n",
                            "Preuve finale des postconditions SQL distantes obligatoire")

    def test_final_shell_rejects_inserted_bypass_commands(self):
        marker = '          python scripts/audit_remote_security_postconditions.py >> "$GITHUB_STEP_SUMMARY"'
        self.assertEqual(self.valid.count(marker), 1)
        for command in ("exit 0", "set +e", "set +o pipefail", "return 0",
                        "python() { return 0; }", "true"):
            with self.subTest(command=command):
                self.assertRejected(self.valid.replace(marker, "          " + command + "\n" + marker, 1),
                                    "Bloc Bash final non conforme")

    def test_live_sql_self_tests_required_in_both_jobs(self):
        for script in ("audit_remote_security_postconditions", "validate_production_security_postconditions"):
            marker = f"          python scripts/{script}.py --self-test"
            parts = self.valid.split(marker)
            self.assertEqual(len(parts), 3)
            for i in range(2):
                self.assertRejected(marker.join(parts[:i+1]) + "          echo skipped" + marker.join(parts[i+1:]),
                                    "Auto-tests des postconditions SQL obligatoires")

    def test_final_summary_requires_history_proof(self):
        marker = '[ "$HISTORY_OUTCOME" = "success" ] && '
        self.assertIn(marker, self.valid)
        self.assertRejected(self.valid.replace(marker, "", 1), "Résumé final sans preuve complète")

    def test_incomplete_summaries_must_exit_nonzero(self):
        for marker, fragment in (
            ("            exit 67", "Résumé distant sans refus bloquant"),
            ("            exit 68", "Résumé final sans preuve complète"),
            ('[ "$AUTH_READY" = "true" ] && ', "Résumé final sans preuve complète"),
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.valid)
                self.assertRejected(self.valid.replace(marker, "", 1), fragment)

    def run_summary_shell(self, name, values):
        # Execute only the actual summary step in a synthetic, secret-free environment.
        step = self.valid.split("      - name: " + name + "\n", 1)[1]
        step = step.split("\n      - name: ", 1)[0]
        step = step.split("\n  apply-production:", 1)[0]
        shell = textwrap.dedent(step.split("        run: |\n", 1)[1])
        self.assertNotIn("${{", shell)
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "summary.txt"
            result = subprocess.run(
                ["bash", "-e", "-c", shell],
                cwd=directory,
                env={"PATH": "/usr/bin:/bin", "GITHUB_STEP_SUMMARY": str(report), **values},
                capture_output=True, text=True, timeout=5,
            )
            self.assertEqual(result.stdout, "")
            self.assertEqual(result.stderr, "")
            return result.returncode, report.read_text(encoding="utf-8")

    def test_remote_summary_actual_shell_fails_closed(self):
        good = dict(PREFLIGHT_STATUS="success", AUTH_READY="true",
                    DRY_RUN_OUTCOME="success", REQUESTED_APPLY="false")
        cases = [
            ({}, 0, "PRÉVOL MANUEL SEULEMENT"),
            ({"REQUESTED_APPLY": "true"}, 0, "PRÉVOL MANUEL VALIDÉ"),
            ({"AUTH_READY": ""}, 67, "NON SYNCHRONISÉ"),
            ({"AUTH_READY": "false"}, 67, "NON SYNCHRONISÉ"),
            ({"DRY_RUN_OUTCOME": "skipped"}, 67, "NON SYNCHRONISÉ"),
            ({"DRY_RUN_OUTCOME": "failure"}, 67, "NON SYNCHRONISÉ"),
            ({"PREFLIGHT_STATUS": "cancelled"}, 67, "NON SYNCHRONISÉ"),
            ({"REQUESTED_APPLY": "invalid"}, 66, "NON SYNCHRONISÉ"),
        ]
        for changes, code, expected in cases:
            with self.subTest(changes=changes):
                status, report = self.run_summary_shell("ÉTAT PRÉVOL DISTANT", {**good, **changes})
                self.assertEqual(status, code)
                self.assertIn(expected, report)

    def test_production_summary_actual_shell_fails_closed(self):
        good = dict(APPLY_STATUS="success", AUTH_READY="true",
                    HISTORY_OUTCOME="success", VERIFY_OUTCOME="success")
        cases = [
            ({}, 0),
            ({"AUTH_READY": ""}, 68),
            ({"AUTH_READY": "false"}, 68),
            ({"HISTORY_OUTCOME": "skipped"}, 68),
            ({"HISTORY_OUTCOME": "failure"}, 68),
            ({"VERIFY_OUTCOME": "skipped"}, 68),
            ({"VERIFY_OUTCOME": "failure"}, 68),
            ({"APPLY_STATUS": "cancelled"}, 68),
        ]
        for changes, code in cases:
            with self.subTest(changes=changes):
                status, report = self.run_summary_shell("ÉTAT PRODUCTION", {**good, **changes})
                self.assertEqual(status, code)
                self.assertIn("APPLIQUÉ ET VÉRIFIÉ" if code == 0 else "ÉCHEC OU SYNCHRONISATION PARTIELLE", report)
                if code:
                    self.assertNotIn("APPLIQUÉ ET VÉRIFIÉ", report)

    def test_runner_latest_is_rejected(self):
        bad = self.valid.replace("    runs-on: ubuntu-24.04", "    runs-on: ubuntu-latest", 1)
        self.assertRejected(bad, "ubuntu-latest")

    def test_broad_python_is_rejected(self):
        bad = self.valid.replace("          python-version: '3.12.14'", "          python-version: '3.12'", 1)
        self.assertRejected(bad, "3.12.14")

    def test_history_reports_must_be_aggregate_and_fail_closed(self):
        prefix = '          python scripts/audit_production_migration_history.py --remote-dir "$tmp/supabase/migrations" --summary-only'
        self.assertEqual(self.valid.count(prefix), 3)
        expected = (
            "Réconciliation distante obligatoire",
            "Réconciliation après approbation obligatoire",
            "Preuve finale de l'inventaire distant",
        )
        lines = [line for line in self.valid.splitlines() if line.startswith(prefix)]
        self.assertEqual(len(lines), 3)
        for line, message in zip(lines, expected):
            with self.subTest(boundary=message):
                for changed in (line.replace(" --summary-only", ""), line + " || true", "          # " + line.strip()):
                    self.assertRejected(self.valid.replace(line, changed, 1), message)

    def test_remote_history_gate_cannot_be_removed(self):
        marker = 'python scripts/audit_production_migration_history.py --remote-dir "$tmp/supabase/migrations"'
        self.assertEqual(self.valid.count(marker), 3)
        parts = self.valid.split(marker)
        for i, expected in enumerate(("Réconciliation distante obligatoire", "Réconciliation après approbation obligatoire", "Preuve finale de l'inventaire distant")):
            with self.subTest(boundary=i):
                bad = marker.join(parts[:i+1]) + "echo skipped-history" + marker.join(parts[i+1:])
                self.assertRejected(bad, expected)

    def test_history_cleanup_cannot_be_removed(self):
        marker = """          trap 'rm -rf -- "$tmp"' EXIT"""
        self.assertEqual(self.valid.count(marker), 3)
        parts = self.valid.split(marker)
        for i, expected in enumerate(("Réconciliation distante sans fermeture sûre ou nettoyage", "Réconciliation après approbation sans fermeture sûre ou nettoyage", "Preuve finale de l'inventaire distant")):
            with self.subTest(boundary=i):
                bad = marker.join(parts[:i+1]) + "          echo cleanup-disabled" + marker.join(parts[i+1:])
                self.assertRejected(bad, expected)

    def test_sql_history_artifact_is_rejected(self):
        marker = "          path: ${{ runner.temp }}/sinjira-migration-history.json"
        self.assertIn(marker, self.valid)
        self.assertRejected(self.valid.replace(marker, "          path: /tmp/supabase-production-migrations", 1), "Artefact distant limité aux métadonnées JSON")

    def test_persisted_checkout_credentials_are_rejected(self):
        bad = self.valid.replace("          persist-credentials: false", "          persist-credentials: true", 1)
        self.assertRejected(bad, "trois checkouts")

    def test_contents_write_is_rejected(self):
        bad = self.valid.replace("  contents: read", "  contents: write", 1)
        self.assertRejected(bad, "lecture seule")

    def test_continue_on_error_is_rejected(self):
        bad = self.valid.replace("    timeout-minutes: 10", "    timeout-minutes: 10\n    continue-on-error: true", 1)
        self.assertRejected(bad, "continue-on-error")

    def test_shell_trace_is_rejected(self):
        bad = self.valid.replace("          set -euo pipefail", "          set -x", 1)
        self.assertRejected(bad, "set -x")

    def test_self_test_removal_is_rejected(self):
        bad = self.valid.replace(SELF_TEST, "echo auto-test-retire", 1)
        self.assertRejected(bad, "chaîne locale")

    def test_self_check_removal_is_rejected(self):
        bad = self.valid.replace(SELF_CHECK, "echo contrat-retire", 1)
        self.assertRejected(bad, "chaîne locale")

    def test_self_checks_order_is_rejected_when_swapped(self):
        temporary = "python scripts/__temp_preflight_security__.py"
        bad = self.valid.replace(SELF_TEST, temporary, 1)
        bad = bad.replace(SELF_CHECK, SELF_TEST, 1)
        bad = bad.replace(temporary, SELF_CHECK, 1)
        self.assertRejected(bad, "ordre doit rester")

    def test_all_reusable_actions_are_pinned(self):
        aliases = {
            "actions/checkout": "v6",
            "actions/setup-python": "v6",
            "supabase/setup-cli": "v2",
            "actions/upload-artifact": "v4",
        }
        for action, sha in PINNED_ACTIONS.items():
            pinned = f"{action}@{sha}"
            self.assertIn(pinned, self.valid)
            bad = self.valid.replace(pinned, f"{action}@{aliases[action]}", 1)
            self.assertRejected(bad, "Action réutilisable non approuvée")

    def test_critical_trigger_path_removal_is_rejected(self):
        marker = "      - 'scripts/test_supabase_production_preflight_security.py'\n"
        bad = self.valid.replace(marker, "", 1)
        self.assertRejected(bad, "Chemin critique absent")

    def test_quarantine_tests_cannot_be_removed_from_preflight(self):
        marker = "          python scripts/test_production_edge_quarantine.py\n"
        self.assertIn(marker, self.valid)
        bad = self.valid.replace(marker, "", 1)
        self.assertRejected(bad, "quarantaine Edge")

    def test_quarantine_test_edits_must_trigger_preflight(self):
        marker = "      - 'scripts/test_production_edge_quarantine.py'\n"
        self.assertEqual(self.valid.count(marker), 2)
        bad = self.valid.replace(marker, "", 1)
        self.assertRejected(bad, "Chemin critique absent")

    def test_destructive_prune_or_jwt_bypass_cannot_be_added(self):
        marker = 'supabase functions deploy --project-ref "$PROJECT_ID" --use-api'
        self.assertIn(marker, self.valid)
        for flag in ('--prune', '--no-verify-jwt'):
            with self.subTest(forbidden=flag):
                bad = self.valid.replace(marker, marker + ' ' + flag, 1)
                self.assertRejected(bad, 'Primitive interdite')

    def test_runbook_changes_must_trigger_security_workflow(self):
        marker = "      - 'docs/SUPABASE_PRODUCTION_RUNBOOK.md'\n"
        bad = self.valid.replace(marker, "", 1)
        self.assertRejected(bad, "Chemin critique absent")

    def test_local_preflight_cannot_receive_secret(self):
        bad = self.valid.replace(
            "    timeout-minutes: 10\n    steps:",
            "    timeout-minutes: 10\n    env:\n      TOKEN: ${{ secrets.SUPABASE_ACCESS_TOKEN }}\n    steps:",
            1,
        )
        self.assertRejected(bad, "prévol local ne doit référencer aucun secret")

    def test_local_preflight_cannot_run_supabase_cli(self):
        bad = self.valid.replace(
            "          python scripts/validate_supabase.py",
            "          supabase --version\n          python scripts/validate_supabase.py",
            1,
        )
        self.assertRejected(bad, "prévol local ne doit exécuter aucune commande Supabase CLI")

    def test_remote_job_must_be_manual_only(self):
        bad = self.valid.replace(REMOTE_JOB_GUARD, "    if: ${{ always() }}", 1)
        self.assertRejected(bad, "prévol distant doit être réservé")

    def test_remote_preflight_cannot_write_database(self):
        dry = '(cd .prod-workspace && supabase db push --linked --dry-run --password "$SUPABASE_DB_PASSWORD")'
        write = '(cd .prod-workspace && supabase db push --linked --password "$SUPABASE_DB_PASSWORD")'
        bad = self.valid.replace(dry, write, 1)
        self.assertRejected(bad, "prévol distant ne doit jamais exécuter db push")

    def test_remote_preflight_cannot_deploy_functions(self):
        marker = "          (cd .prod-workspace && supabase db push --linked --dry-run --password \"$SUPABASE_DB_PASSWORD\") > \"$RUNNER_TEMP/sinjira-dry-run.txt\" 2>&1"
        bad = self.valid.replace(
            marker,
            marker + "\n          (cd .prod-workspace && supabase functions deploy --project-ref \"$PROJECT_ID\" --use-api)",
            1,
        )
        self.assertRejected(bad, "prévol distant ne doit jamais déployer")

    def test_remote_intent_requires_main_ref(self):
        bad = self.valid.replace('[ "$GITHUB_REF" != "refs/heads/main" ]', '[ -z "$GITHUB_REF" ]', 1)
        self.assertRejected(bad, "verrou d'intention")

    def test_remote_intent_requires_typed_confirmation(self):
        marker = f'[ "$REQUESTED_CONFIRMATION" != "{CONFIRMATION}" ]'
        bad = self.valid.replace(marker, '[ -z "$REQUESTED_CONFIRMATION" ]', 1)
        self.assertRejected(bad, "verrou d'intention")

    def test_remote_intent_rejects_direct_shell_interpolation(self):
        marker = '          case "$REQUESTED_APPLY" in'
        bad = self.valid.replace(marker, '          echo "${{ inputs.confirmation }}"\n' + marker, 1)
        self.assertRejected(bad, "Interpolation directe interdite")

    def test_remote_intent_requires_preflight_confirmation(self):
        bad = self.valid.replace('[ "$REQUESTED_CONFIRMATION" != "PREFLIGHT_ONLY" ]', '[ -z "$REQUESTED_CONFIRMATION" ]', 1)
        self.assertRejected(bad, "verrou d'intention")

    def test_remote_job_must_be_main_only(self):
        bad = self.valid.replace(REMOTE_JOB_GUARD, "    if: ${{ github.event_name == 'workflow_dispatch' }}", 1)
        self.assertRejected(bad, "prévol distant doit être réservé")

    def test_apply_job_requires_full_gate(self):
        bad = self.valid.replace(
            APPLY_JOB_GUARD,
            "    if: ${{ github.event_name == 'workflow_dispatch' && inputs.apply == true }}",
            1,
        )
        self.assertRejected(bad, "job d'application doit exiger")

    def test_apply_job_requires_production_environment(self):
        bad = self.valid.replace("    environment: production\n", "    environment: staging\n", 1)
        self.assertRejected(bad, "environment GitHub production")

    def test_apply_job_requires_both_preflights(self):
        bad = self.valid.replace(
            "    needs: [local-preflight, remote-preflight]\n",
            "    needs: local-preflight\n",
            1,
        )
        self.assertRejected(bad, "prévols local et distant")

    def test_post_environment_revalidation_requires_dry_run(self):
        marker = '(cd .prod-workspace && supabase db push --linked --dry-run --password "$SUPABASE_DB_PASSWORD") > "$RUNNER_TEMP/sinjira-dry-run-approval.txt" 2>&1'
        bad = self.valid.replace(marker, "echo dry-run-retire", 1)
        self.assertRejected(bad, "Revalidation post-environment incomplète")

    def test_apply_step_keeps_redundant_fail_closed_gate(self):
        marker = "      - name: Appliquer les migrations de production depuis le workspace protégé\n"
        start = self.valid.index(marker)
        tail = self.valid[start:]
        bad_tail = tail.replace(APPLY_STEP_GUARD, "if: ${{ steps.auth.outputs.ready == 'true' }}", 1)
        bad = self.valid[:start] + bad_tail
        self.assertRejected(bad, "Étape apply sans garde")

    def test_remote_step_requires_scoped_database_password(self):
        marker = "      - name: Lier le projet de production dans le workspace protégé\n"
        start = self.valid.index(marker)
        tail = self.valid[start:]
        secret = "          SUPABASE_DB_PASSWORD: ${{ secrets.SUPABASE_DB_PASSWORD }}\n"
        self.assertIn(secret, tail)
        bad = self.valid[:start] + tail.replace(secret, "", 1)
        self.assertRejected(bad, "SUPABASE_DB_PASSWORD non borné")

    def test_db_write_must_not_escape_apply_job(self):
        marker = "          python scripts/validate_production_migration_ledger.py"
        write = '          (cd .prod-workspace && supabase db push --linked --password "$SUPABASE_DB_PASSWORD")'
        bad = self.valid.replace(marker, marker + "\n" + write, 1)
        self.assertRejected(bad, "Primitive mutante hors job apply-production")

    def test_confirmation_default_must_remain_non_mutating(self):
        bad = self.valid.replace('default: "PREFLIGHT_ONLY"', f'default: "{CONFIRMATION}"', 1)
        self.assertRejected(bad, "confirmation textuelle")

    def test_pr_summary_must_prove_no_secret_exposure(self):
        bad = self.valid.replace("aucun secret production exposé au run PR", "préflight PR", 1)
        self.assertRejected(bad, "aucun secret production exposé au run PR")


if __name__ == "__main__":
    unittest.main(verbosity=2)
