#!/usr/bin/env python3
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'scripts' / 'build_supabase_production_workspace.py'


def git_blob_sha1(data: bytes) -> str:
    header = f'blob {len(data)}\0'.encode('ascii')
    return hashlib.sha1(header + data).hexdigest()


class HistoricalMigrationGuardTests(unittest.TestCase):
    def test_nul_diff_rejects_historical_changes_and_ambiguous_paths(self):
        from validate_production_migration_ledger import historical_diff_errors
        future = b'supabase/migrations/20990101000000_future.sql'
        old = b'supabase/migrations/20260101000000_baseline.sql'
        self.assertEqual(historical_diff_errors(b''), [])
        self.assertEqual(historical_diff_errors(b'A\0' + future + b'\0'), [])
        for raw in (
            b'M\0' + old + b'\0',
            b'D\0' + old + b'\0A\0' + future + b'\0',
            b'T\0' + old + b'\0',
            b'M\0' + future,
            b'M\0',
            b'R100\0' + old + b'\0' + future + b'\0',
            b'M\0supabase/migrations/20990101000000_bad\tname.sql\0',
            b'M\0supabase/migrations/20990101000000_bad\nname.sql\0',
            b'M\0supabase/migrations/20990101000000_\xff.sql\0',
            b'M\0supabase/migrations/20990101000000_nested/name.sql\0',
        ):
            with self.subTest(raw=raw):
                self.assertTrue(historical_diff_errors(raw))

    def test_ledger_parser_rejects_ambiguous_physical_lines(self):
        from validate_production_migration_ledger import parse_ledger_text
        self.assertEqual(parse_ledger_text('# note\n20260101000000 baseline\n', 'test'),
                         [('20260101000000', 'baseline')])
        for raw in ('20260101000000 baseline\r\n', '20260101000000 bad/name',
                    '20260101000000 bad name', '٢٠٢٦٠١٠١٠٠٠٠٠٠ baseline',
                    '20260101000000\u00a0baseline', '# note\u2028\n20260101000000 baseline'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parse_ledger_text(raw, 'test')


class ReviewedProductionMigrationBatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sinjira-reviewed-batch-test-')
        self.root = Path(self.tmp.name)
        self.scripts = self.root / 'scripts'
        self.supabase = self.root / 'supabase'
        self.migrations = self.supabase / 'migrations'
        self.scripts.mkdir(parents=True)
        self.migrations.mkdir(parents=True)
        shutil.copy2(BUILDER, self.scripts / BUILDER.name)
        (self.supabase / 'production-migration-ledger.txt').write_text(
            '20260101000000 baseline\n',
            encoding='utf-8',
        )
        # Le constructeur production applique désormais la quarantaine Edge
        # avant de produire ses migrations. Reproduire les cinq routes sensibles
        # avec des sources SYNTHÉTIQUES, sans identifiant ni secret réel.
        (self.supabase / 'config.toml').write_text(
            'project_id = "test"\n'
            '[functions.security-context]\nverify_jwt = true\n'
            '[functions.nova-civic-poll]\nverify_jwt = false\n'
            '[functions.get-document-url]\nverify_jwt = false\n'
            '[functions.send-game-report]\nverify_jwt = false\n'
            '[functions.life-story-delivery]\nverify_jwt = false\n',
            encoding='utf-8',
        )
        functions = self.supabase / 'functions'
        (functions / 'security-context').mkdir(parents=True)
        (functions / 'security-context/index.ts').write_text(
            '// Fixture SQL: service_security_evaluate_context_session\n',
            encoding='utf-8',
        )
        (functions / 'nova-civic-poll').mkdir()
        (functions / 'nova-civic-poll/index.ts').write_text(
            '// Fixture activation: Deno.env.get("NOVA_POLL_ENABLED") === "true"\n'
            '// Fixture CAPTCHA: if(!await confirmCaptcha(payload.captchaToken))\n'
            '// Fixture privileged role: SUPABASE_SERVICE_ROLE_KEY\n',
            encoding='utf-8',
        )
        # Les fragments suivants ne contiennent aucune donnée utilisateur.
        # Ils simulent les contrats des trois routes publiquement invoquables.
        other_guards = {
            'get-document-url': (
                'optionalUser(req)', 'project_access_rank', 'createSignedUrl',
                'MAX_REQUEST_BYTES', 'await readLimitedUtf8Body(',
            ),
            'send-game-report': (
                'optionalUser(req)', 'PAID_EXTERNAL_SERVICES_ENABLED=false',
                'to: [user.email]', 'MAX_REQUEST_BYTES',
                'await readLimitedUtf8Body(', 'await readLimitedBinaryResponse(',
            ),
            'life-story-delivery': (
                'allowedOrigin(req)', 'sha256Hex', 'token_hash',
                'service_life_story_register_download', 'MAX_PDF_BYTES',
                "import { readLimitedUtf8BodyWithDeadline } from '../_shared/read-chunk-deadline.mjs';",
                'await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 8000)',
                "limited.reason === 'REQUEST_TIMEOUT' ? 408 : 413",
                'if (actualDigest !== record.sha256) return errorResponse(req, 410);',
                'countError !== null || !receipt',
                "receipt.export_id !== link.export_id || typeof receipt.all_recipients_downloaded !== 'boolean'",
            ),
        }
        for slug, guards in other_guards.items():
            (functions / slug).mkdir()
            (functions / slug / 'index.ts').write_text(
                '\n'.join('// synthetic: ' + item for item in guards) + '\n',
                encoding='utf-8',
            )
        (self.supabase / 'NOVA_POLL_SCHEMA_PREDEPLOY.sql').write_text(
            '-- SQL candidat fictif isolé pour test\n', encoding='utf-8',
        )

    def tearDown(self):
        self.tmp.cleanup()

    def write_migration(self, version, name, text='select 1;\n'):
        path = self.migrations / f'{version}_{name}.sql'
        path.write_text(text, encoding='utf-8')
        return path

    def write_batch(self, rows):
        lines = ['# lot de test']
        for version, name, blob_sha in rows:
            lines.append(f'{version} {name} {blob_sha}')
        (self.supabase / 'production-reviewed-migration-batch.txt').write_text(
            '\n'.join(lines) + '\n',
            encoding='utf-8',
        )

    def run_builder(self):
        out = self.root / '.prod-workspace' / 'supabase'
        proc = subprocess.run(
            [sys.executable, str(self.scripts / BUILDER.name), '--output', str(out)],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        return proc, out

    @staticmethod
    def output(proc):
        return (proc.stdout or '') + (proc.stderr or '')

    def test_valid_reviewed_batch_is_accepted(self):
        version = '20260102000000'
        name = 'future_reviewed'
        content = b'select 1;\n'
        self.write_migration(version, name, content.decode())
        self.write_batch([(version, name, git_blob_sha1(content))])

        proc, out = self.run_builder()

        self.assertEqual(proc.returncode, 0, self.output(proc))
        self.assertTrue((out / 'migrations' / f'{version}_{name}.sql').is_file())
        self.assertFalse((out / 'functions/security-context').exists())
        self.assertFalse((out / 'functions/nova-civic-poll').exists())
        for slug in ('get-document-url', 'send-game-report', 'life-story-delivery'):
            self.assertFalse((out / 'functions' / slug).exists())
        self.assertFalse((out / 'NOVA_POLL_SCHEMA_PREDEPLOY.sql').exists())
        marker = (out / 'migrations' / '20260101000000_baseline.sql').read_text('utf-8')
        self.assertIn('Marqueur de déploiement lié uniquement', marker)

    def test_temporary_ledger_validation_workspace_is_allowed(self):
        version, name = '20260102000000', 'future_reviewed'
        content = b'select 1;\n'
        self.write_migration(version, name, content.decode())
        self.write_batch([(version, name, git_blob_sha1(content))])
        with tempfile.TemporaryDirectory(prefix='sinjira-ledger-') as td:
            out = Path(td) / 'supabase'
            proc = subprocess.run(
                [sys.executable, str(self.scripts / BUILDER.name),
                 '--output', str(out)],
                cwd=self.root, capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, self.output(proc))
            self.assertTrue((out / 'migrations' / f'{version}_{name}.sql').is_file())

    def test_reviewed_batch_cannot_bypass_life_story_quarantine_contract(self):
        version, name = '20260102000000', 'future_reviewed'
        content = b'select 1;\n'
        self.write_migration(version, name, content.decode())
        self.write_batch([(version, name, git_blob_sha1(content))])
        source = self.supabase / 'functions/life-story-delivery/index.ts'
        baseline = source.read_text('utf-8')
        mutations = (
            ('await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 8000)',
             'await readLimitedUtf8Body(req, MAX_REQUEST_BYTES)'),
            ('await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 8000)',
             'await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 30000)'),
            ('if (actualDigest !== record.sha256) return errorResponse(req, 410);',
             'REMOVED_BY_TEST'),
            ('countError !== null || !receipt', 'REMOVED_BY_TEST'),
        )
        for old, new in mutations:
            with self.subTest(marker=old, replacement=new):
                self.assertIn(old, baseline)
                mutated = baseline.replace(old, new, 1)
                source.write_text(mutated, encoding='utf-8')
                proc, out = self.run_builder()
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn('Contrat public life-story-delivery modifié', self.output(proc))
                self.assertFalse((out / 'migrations' / f'{version}_{name}.sql').exists())
                self.assertEqual(source.read_text('utf-8'), mutated)
        source.write_text(baseline, encoding='utf-8')
        proc, out = self.run_builder()
        self.assertEqual(proc.returncode, 0, self.output(proc))
        self.assertFalse((out / 'functions/life-story-delivery').exists())
        self.assertTrue((out / 'migrations' / f'{version}_{name}.sql').is_file())

    def test_malformed_ledger_is_rejected_before_workspace_creation(self):
        self.write_batch([])
        ledger = self.supabase / 'production-migration-ledger.txt'
        for raw in (
            b'20260101000000 nested/name\n',
            b'20260101000000 name with spaces\n',
            b'20260101000000 name.sql\n',
            '٢٠٢٦٠١٠١٠٠٠٠٠٠ baseline\n'.encode('utf-8'),
            b'20260101000000 baseline\r\n',
            b'20260101000000 baseline\x00\n',
            '# comment\u2028\n20260101000000 baseline\n'.encode('utf-8'),
            b'\xff',
        ):
            with self.subTest(raw=raw):
                ledger.write_bytes(raw)
                proc, out = self.run_builder()
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(out.exists())
                self.assertEqual(ledger.read_bytes(), raw)

    def test_malformed_batch_is_rejected_before_workspace_creation(self):
        batch = self.supabase / 'production-reviewed-migration-batch.txt'
        for raw in (
            b'20260102000000 nested/name ' + b'0' * 40 + b'\n',
            '٢٠٢٦٠١٠٢٠٠٠٠٠٠ future '.encode('utf-8') + b'0' * 40 + b'\n',
            b'20260102000000 future\v' + b'0' * 40 + b'\n',
            b'20260102000000 future ' + b'0' * 40 + b'\r\n',
        ):
            with self.subTest(raw=raw):
                batch.write_bytes(raw)
                proc, out = self.run_builder()
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(out.exists())

    def test_invalid_historical_migration_filename_is_rejected(self):
        self.write_batch([])
        for name in ('bad.name', 'bad name', 'bad-name'):
            with self.subTest(name=name):
                src = self.write_migration('20260101000000', name)
                proc, out = self.run_builder()
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn('Nom ou type de migration invalide', self.output(proc))
                self.assertFalse(out.exists())
                src.unlink()

    def test_source_ledger_link_is_rejected_before_reading(self):
        self.write_batch([])
        ledger = self.supabase / 'production-migration-ledger.txt'
        ledger.unlink()
        ledger.symlink_to(self.root / 'absent-synthetic-source.txt')
        proc, out = self.run_builder()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('Lien symbolique interdit', self.output(proc))
        self.assertFalse(out.exists())

    def test_source_migration_link_is_rejected_before_hashing(self):
        self.write_batch([('20260102000000', 'future', '0' * 40)])
        (self.migrations / '20260102000000_future.sql').symlink_to(
            self.root / 'absent-synthetic-source.sql')
        proc, out = self.run_builder()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('Lien symbolique interdit', self.output(proc))
        self.assertFalse(out.exists())

    def test_workspace_cannot_delete_an_unrelated_output(self):
        outside = self.root / 'private-unrelated'
        outside.mkdir()
        sentinel = outside / 'keep.txt'
        sentinel.write_text('synthetic private fixture', encoding='utf-8')
        proc = subprocess.run(
            [sys.executable, str(self.scripts / BUILDER.name),
             '--output', str(outside)],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('chemin isolé approuvé', self.output(proc))
        self.assertEqual(sentinel.read_text('utf-8'), 'synthetic private fixture')

    def test_workspace_symlink_to_outside_is_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        sentinel = outside / 'keep.txt'
        sentinel.write_text('synthetic fixture', encoding='utf-8')
        (self.root / '.prod-workspace').symlink_to(outside, target_is_directory=True)
        proc, _ = self.run_builder()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('chemin isolé approuvé', self.output(proc))
        self.assertEqual(sentinel.read_text('utf-8'), 'synthetic fixture')

    def test_unreviewed_future_migration_is_rejected(self):
        first_version = '20260102000000'
        first_name = 'future_reviewed'
        first_content = b'select 1;\n'
        self.write_migration(first_version, first_name, first_content.decode())
        self.write_batch([(first_version, first_name, git_blob_sha1(first_content))])
        self.write_migration('20260103000000', 'future_not_reviewed', 'select 2;\n')

        proc, _ = self.run_builder()

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('non revue(s): 20260103000000_future_not_reviewed.sql', self.output(proc))

    def test_modified_reviewed_migration_is_rejected(self):
        version = '20260102000000'
        name = 'future_reviewed'
        original = b'select 1;\n'
        path = self.write_migration(version, name, original.decode())
        self.write_batch([(version, name, git_blob_sha1(original))])
        path.write_text('select 999;\n', encoding='utf-8')

        proc, _ = self.run_builder()

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('Contenu de migration modifié depuis la revue', self.output(proc))

    def test_missing_reviewed_migration_is_rejected(self):
        version = '20260102000000'
        name = 'future_missing'
        self.write_batch([(version, name, '0' * 40)])

        proc, _ = self.run_builder()

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('attendue(s) absente(s): 20260102000000_future_missing.sql', self.output(proc))

    def test_reviewed_version_at_or_before_ledger_cutoff_is_rejected(self):
        self.write_batch([('20260101000000', 'already_applied', '0' * 40)])

        proc, _ = self.run_builder()

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('déjà couverte par le ledger production', self.output(proc))


if __name__ == '__main__':
    unittest.main(verbosity=2)
