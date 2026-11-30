#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOVERNANCE = ROOT / '.github' / 'workflows' / 'main-governance.yml'
CONTRACT_WORKFLOW = ROOT / '.github' / 'workflows' / 'main-governance-contract.yml'
README = ROOT / 'README.md'
GITHUB_SCRIPT_SHA = 'ed597411d8f924073f98dfc5c65a23a2325f34cd'
CHECKOUT_SHA = 'd23441a48e516b6c34aea4fa41551a30e30af803'
SETUP_PYTHON_SHA = 'ece7cb06caefa5fff74198d8649806c4678c61a1'
RUNNER = 'ubuntu-24.04'
PYTHON_VERSION = '3.12.14'
TIMEOUT_MINUTES = 5

# The two small security workflows are an exact reviewed contract. Any
# structural change (including YAML flow syntax, conditions or extra steps)
# requires explicit review of the corresponding baseline, not just markers.
EXPECTED_GOVERNANCE = "name: Gouvernance main SINJIRA\n\non:\n  push:\n    branches: [main]\n\npermissions:\n  contents: read\n  pull-requests: read\n\njobs:\n  require-associated-pr:\n    runs-on: ubuntu-24.04\n    timeout-minutes: 5\n    steps:\n      - name: Vérifier que le commit main provient d’une PR\n        uses: actions/github-script@ed597411d8f924073f98dfc5c65a23a2325f34cd\n        with:\n          script: |\n            const { owner, repo } = context.repo;\n            const sha = context.sha;\n            const { data: pulls } = await github.rest.repos.listPullRequestsAssociatedWithCommit({ owner, repo, commit_sha: sha });\n            const mergedToMain = pulls.some(pr => pr.merged_at && pr.base?.ref === 'main');\n            if (!mergedToMain) {\n              core.setFailed(`Le commit ${sha} est arrivé sur main sans Pull Request fusionnée associée. Examiner immédiatement ce changement.`);\n              return;\n            }\n            core.info(`Commit ${sha} associé à une PR fusionnée vers main.`);\n\n            const protectedRef = process.env.GITHUB_REF_PROTECTED === 'true';\n            if (!protectedRef) {\n              core.setFailed('La branche main n’est pas protégée par une branch protection ou un ruleset. Cette alerte ne remplace pas la configuration GitHub Settings > Branches/Rulesets.');\n            } else {\n              core.info('La branche main est protégée par une branch protection ou un ruleset.');\n            }\n"
EXPECTED_CONTRACT = "name: Contrat gouvernance main SINJIRA\n\non:\n  pull_request:\n    branches: [main]\n  push:\n    branches: [main]\n  workflow_dispatch:\n\npermissions:\n  contents: read\n\njobs:\n  governance-contract:\n    runs-on: ubuntu-24.04\n    timeout-minutes: 5\n    steps:\n      - name: Checkout\n        uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803\n        with:\n          persist-credentials: false\n\n      - name: Configurer Python\n        uses: actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1\n        with:\n          python-version: '3.12.14'\n\n      - name: Auto-tester les invariants de gouvernance\n        run: python3 scripts/validate_main_governance_contract.py --self-test\n\n      - name: Vérifier le contrat de gouvernance main\n        run: python3 scripts/validate_main_governance_contract.py\n\n      - name: Auto-tester le prévol de protection native\n        run: |\n          python3 scripts/validate_native_main_preflight.py --self-test\n          python3 -O scripts/validate_native_main_preflight.py --self-test\n"


def require(errors, condition, message):
    if not condition:
        errors.append(message)


def action_targets(text):
    targets = []
    for line in text.splitlines():
        match = re.match(r'^\s*(?:-\s*)?uses:\s+(\S+)', line)
        if match:
            targets.append(match.group(1))
    return targets


def validate_immutable_actions(errors, text, label):
    targets = action_targets(text)
    require(errors, bool(targets), f'{label}: aucune action réutilisable détectée')
    for target in targets:
        require(
            errors,
            re.search(r'@[0-9a-f]{40}$', target) is not None,
            f'{label}: référence d’action non immuable: {target}',
        )


def validate_common_local_ci(errors, text, label):
    lower = text.lower()
    require(errors, 'secrets.' not in text, f'{label}: secret GitHub interdit')
    require(errors, 'environment: production' not in lower, f'{label}: environnement production interdit')
    require(errors, 'continue-on-error: true' not in lower, f'{label}: continue-on-error=true interdit')
    require(errors, 'continue-on-error:true' not in lower, f'{label}: continue-on-error=true interdit')


def validate_governance_text(text):
    errors = []
    require(errors, text == EXPECTED_GOVERNANCE, 'workflow gouvernance différent du contrat canonique revu')
    lower = text.lower()

    require(errors, 'name: gouvernance main sinjira' in lower, 'nom canonique du workflow absent')
    require(
        errors,
        re.search(r'(?m)^on:\s*$\n\s{2}push:\s*$\n\s{4}branches:\s*\[main\]\s*$', text) is not None,
        'le workflow doit se déclencher sur tout push vers main',
    )
    for forbidden in ('paths:', 'paths-ignore:', 'branches-ignore:'):
        require(errors, forbidden not in lower, f'filtre de déclenchement interdit: {forbidden}')

    require(errors, f'runs-on: {RUNNER}' in text, f'workflow gouvernance main: runner doit rester {RUNNER}')
    require(
        errors,
        f'timeout-minutes: {TIMEOUT_MINUTES}' in text,
        f'workflow gouvernance main: timeout doit rester {TIMEOUT_MINUTES} minutes',
    )
    require(errors, re.search(r'(?m)^permissions:\s*$', text) is not None, 'permissions explicites absentes')
    require(errors, re.search(r'(?m)^\s{2}contents:\s*read\s*$', text) is not None, 'contents doit rester en lecture seule')
    require(errors, re.search(r'(?m)^\s{2}pull-requests:\s*read\s*$', text) is not None, 'pull-requests doit rester en lecture seule')
    require(errors, re.search(r'(?im)^\s*[a-z0-9_-]+:\s*write\s*$', text) is None, 'permission write interdite dans le workflow de détection')

    expected_action = f'actions/github-script@{GITHUB_SCRIPT_SHA}'
    require(
        errors,
        f'uses: {expected_action}' in text,
        'actions/github-script doit rester épinglé au SHA vérifié',
    )
    validate_immutable_actions(errors, text, 'workflow gouvernance main')
    require(
        errors,
        action_targets(text) == [expected_action],
        'workflow gouvernance main: exactement github-script est autorisé comme action réutilisable',
    )

    for marker, message in (
        ('repos.listPullRequestsAssociatedWithCommit', 'association commit → PR non vérifiée'),
        ('commit_sha: sha', 'le SHA courant doit être utilisé pour la recherche de PR'),
        ("pr.merged_at && pr.base?.ref === 'main'", 'la PR doit être fusionnée explicitement vers main'),
        ('if (!mergedToMain)', 'branche de refus des pushes directs absente'),
        ('core.setFailed(`Le commit ${sha} est arrivé sur main sans Pull Request fusionnée associée.', 'un push direct doit faire échouer le job'),
        ("process.env.GITHUB_REF_PROTECTED === 'true'", 'état serveur GITHUB_REF_PROTECTED non contrôlé'),
        ("core.setFailed('La branche main n’est pas protégée", 'une protection serveur absente doit faire échouer le job'),
        ('Cette alerte ne remplace pas la configuration GitHub Settings > Branches/Rulesets.', 'la limite de preuve serveur doit rester explicite'),
    ):
        require(errors, marker in text, message)

    validate_common_local_ci(errors, text, 'workflow gouvernance main')
    return errors


def validate_project_principles(text):
    errors = []
    lower = text.lower()

    for marker, message in (
        ('## principes obligatoires', 'section Principes obligatoires absente du README canonique'),
        ("### l'humain avant tout", "principe L'humain avant tout absent"),
        ('### protéger sans surveiller', 'principe Protéger sans surveiller absent'),
        ("### solaire : surfaces déjà artificialisées d'abord", 'principe solaire surfaces artificialisées d’abord absent'),
        ('la priorité est obligatoire', 'caractère obligatoire de la priorité solaire absent'),
        ('toitures de bâtiments', 'priorité solaire sur les toitures absente'),
        ('stationnements avec ombrières solaires', 'priorité solaire sur les stationnements absente'),
        ('friches déjà artificialisées', 'priorité solaire sur les friches artificialisées absente'),
        ('une forêt', 'protection des forêts absente du principe solaire'),
        ('une terre agricole productive', 'protection des terres agricoles absente du principe solaire'),
        ('un milieu humide', 'protection des milieux humides absente du principe solaire'),
        ('un habitat naturel', 'protection des habitats naturels absente du principe solaire'),
        ('non une simple préférence', 'le principe solaire doit rester un critère obligatoire, pas une préférence'),
    ):
        require(errors, marker in lower, message)

    return errors


def validate_contract_workflow(text):
    errors = []
    require(errors, text == EXPECTED_CONTRACT, 'workflow contrat différent du contrat canonique revu')
    lower = text.lower()
    require(errors, 'name: contrat gouvernance main sinjira' in lower, 'nom du workflow contrat absent')
    require(errors, re.search(r'(?m)^\s{2}pull_request:\s*$', text) is not None, 'le contrat doit tourner sur les PR vers main')
    require(errors, re.search(r'(?m)^\s{2}push:\s*$', text) is not None, 'le contrat doit aussi tourner après push sur main')
    require(errors, lower.count('branches: [main]') >= 2, 'PR et push doivent tous deux cibler main')
    for forbidden in ('paths:', 'paths-ignore:', 'branches-ignore:'):
        require(errors, forbidden not in lower, f'workflow contrat: filtre interdit: {forbidden}')

    require(errors, f'runs-on: {RUNNER}' in text, f'workflow contrat: runner doit rester {RUNNER}')
    require(
        errors,
        f'timeout-minutes: {TIMEOUT_MINUTES}' in text,
        f'workflow contrat: timeout doit rester {TIMEOUT_MINUTES} minutes',
    )
    require(errors, 'python3 scripts/validate_main_governance_contract.py --self-test' in text, 'auto-tests du validateur absents')
    require(errors, 'python3 scripts/validate_main_governance_contract.py' in text, 'validation du workflow réel absente')
    require(errors, re.search(r'(?m)^\s{2}contents:\s*read\s*$', text) is not None, 'workflow contrat: contents doit être read')
    require(errors, re.search(r'(?im)^\s*[a-z0-9_-]+:\s*write\s*$', text) is None, 'workflow contrat: permission write interdite')

    checkout = f'actions/checkout@{CHECKOUT_SHA}'
    setup_python = f'actions/setup-python@{SETUP_PYTHON_SHA}'
    require(errors, f'uses: {checkout}' in text, 'workflow contrat: actions/checkout doit rester épinglé au SHA vérifié')
    require(errors, 'persist-credentials: false' in text, 'workflow contrat: credentials Git ne doivent pas être persistés')
    require(errors, 'persist-credentials: true' not in text, 'workflow contrat: persist-credentials=true interdit')
    require(errors, f'uses: {setup_python}' in text, 'workflow contrat: actions/setup-python doit rester épinglé au SHA vérifié')
    require(errors, f"python-version: '{PYTHON_VERSION}'" in text, f'workflow contrat: Python doit rester {PYTHON_VERSION}')
    validate_immutable_actions(errors, text, 'workflow contrat gouvernance main')
    require(
        errors,
        action_targets(text) == [checkout, setup_python],
        'workflow contrat: seules checkout et setup-python sont autorisées comme actions réutilisables',
    )
    validate_common_local_ci(errors, text, 'workflow contrat gouvernance main')
    return errors


def assert_mutation_changed(label, original, mutated):
    if original == mutated:
        raise SystemExit(f'ERREUR auto-test gouvernance main: mutation inopérante: {label}')


def run_self_tests(governance, readme, contract):
    if validate_governance_text(governance) or validate_contract_workflow(contract):
        raise SystemExit('ERREUR auto-test: les workflows canoniques doivent passer')
    governance_cases = {
        'permission job en flow mapping': governance.replace('    steps:\n', '    permissions: {contents: write}\n    steps:\n', 1),
        'job désactivé': governance.replace('    steps:\n', '    if: false\n    steps:\n', 1),
        'échec masqué par expression': governance.replace('    steps:\n', '    continue-on-error: ${{ true }}\n    steps:\n', 1),
        'étape shell ajoutée': governance + '      - run: echo injected-step\n',
        'condition script désactivée': governance.replace('        with:\n', '        if: false\n        with:\n', 1),
        'sans push main': governance.replace('  push:\n    branches: [main]\n', ''),
        'avec filtre paths': governance.replace('    branches: [main]\n', '    branches: [main]\n    paths: ["scripts/**"]\n', 1),
        'runner mobile': governance.replace(f'runs-on: {RUNNER}', 'runs-on: ubuntu-latest', 1),
        'timeout retiré': governance.replace(f'    timeout-minutes: {TIMEOUT_MINUTES}\n', '', 1),
        'sans échec push direct': governance.replace('core.setFailed(', 'core.info(', 1),
        'protection absente non bloquante': governance.replace("core.setFailed('La branche main n’est pas protégée", "core.warning('La branche main n’est pas protégée", 1),
        'PR non fusionnée': governance.replace("pr.merged_at && pr.base?.ref === 'main'", "pr.base?.ref === 'main'", 1),
        'permission écriture': governance.replace('contents: read', 'contents: write', 1),
        'contrôle protection retiré': governance.replace("process.env.GITHUB_REF_PROTECTED === 'true'", "'true' === 'true'", 1),
        'limite preuve serveur retirée': governance.replace('Cette alerte ne remplace pas la configuration GitHub Settings > Branches/Rulesets.', 'Protection serveur confirmée.', 1),
        'github-script mobile': governance.replace(f'actions/github-script@{GITHUB_SCRIPT_SHA}', 'actions/github-script@v8', 1),
        'secret injecté': governance.replace('    steps:\n', '    env:\n      TOKEN: ${{ secrets.SUPABASE_ACCESS_TOKEN }}\n    steps:\n', 1),
    }
    for name, mutated in governance_cases.items():
        assert_mutation_changed(name, governance, mutated)
        if not validate_governance_text(mutated):
            raise SystemExit(f'ERREUR auto-test gouvernance main: mutation non détectée: {name}')

    principle_cases = {
        'humain retiré': readme.replace("### L'humain avant tout", '### Principe retiré', 1),
        'protéger sans surveiller retiré': readme.replace('### Protéger sans surveiller', '### Principe retiré', 1),
        'solaire non obligatoire': readme.replace('la priorité est obligatoire', 'la priorité est souhaitable', 1),
        'toitures retirées': readme.replace('toitures de bâtiments', 'surfaces disponibles', 1),
        'stationnements retirés': readme.replace('stationnements avec ombrières solaires', 'espaces disponibles', 1),
        'forêts non protégées': readme.replace('une forêt', 'un espace', 1),
        'terres agricoles non protégées': readme.replace('une terre agricole productive', 'une parcelle', 1),
        'préférence seulement': readme.replace('non une simple préférence', 'une simple préférence', 1),
    }
    for name, mutated in principle_cases.items():
        assert_mutation_changed(name, readme, mutated)
        if not validate_project_principles(mutated):
            raise SystemExit(f'ERREUR auto-test principes obligatoires: mutation non détectée: {name}')

    contract_cases = {
        'filtre push ajouté': contract.replace('  push:\n    branches: [main]\n', '  push:\n    branches: [main]\n    paths: ["README.md"]\n', 1),
        'prévol optimisé retiré': contract.replace('          python3 -O scripts/validate_native_main_preflight.py --self-test\n', '', 1),
        'prévol normal retiré': contract.replace('          python3 scripts/validate_native_main_preflight.py --self-test\n', '', 1),
        'prévol désactivé': contract.replace('      - name: Auto-tester le prévol de protection native\n', '      - name: Auto-tester le prévol de protection native\n        if: false\n', 1),
        'prévol échec masqué': contract.replace('          python3 -O scripts/validate_native_main_preflight.py --self-test', '          python3 -O scripts/validate_native_main_preflight.py --self-test || true', 1),
        'prévol commenté': contract.replace('      - name: Auto-tester le prévol de protection native\n', '      # - name: Auto-tester le prévol de protection native\n', 1),
        'filtre PR ajouté': contract.replace('    branches: [main]\n', '    branches: [main]\n    paths: ["README.md"]\n', 1),
        'permission job en flow mapping': contract.replace('    steps:\n', '    permissions: {contents: write}\n    steps:\n', 1),
        'job désactivé': contract.replace('    steps:\n', '    if: false\n    steps:\n', 1),
        'échec masqué par expression': contract.replace('    steps:\n', '    continue-on-error: ${{ true }}\n    steps:\n', 1),
        'étape shell ajoutée': contract + '      - run: echo injected-step\n',
        'validation conditionnelle': contract.replace('      - name: Vérifier le contrat de gouvernance main\n', '      - name: Vérifier le contrat de gouvernance main\n        if: false\n', 1),
        'runner mobile contrat': contract.replace(f'runs-on: {RUNNER}', 'runs-on: ubuntu-latest', 1),
        'timeout contrat retiré': contract.replace(f'    timeout-minutes: {TIMEOUT_MINUTES}\n', '', 1),
        'checkout mobile': contract.replace(f'actions/checkout@{CHECKOUT_SHA}', 'actions/checkout@v6', 1),
        'setup-python mobile': contract.replace(f'actions/setup-python@{SETUP_PYTHON_SHA}', 'actions/setup-python@v6', 1),
        'python non figé': contract.replace(f"python-version: '{PYTHON_VERSION}'", "python-version: '3.12'", 1),
        'credentials persistés': contract.replace('persist-credentials: false', 'persist-credentials: true', 1),
        'permission écriture contrat': contract.replace('contents: read', 'contents: write', 1),
        'secret contrat injecté': contract.replace('    steps:\n', '    env:\n      TOKEN: ${{ secrets.SUPABASE_ACCESS_TOKEN }}\n    steps:\n', 1),
    }
    for name, mutated in contract_cases.items():
        assert_mutation_changed(name, contract, mutated)
        if not validate_contract_workflow(mutated):
            raise SystemExit(f'ERREUR auto-test contrat gouvernance main: mutation non détectée: {name}')

    total = len(governance_cases) + len(principle_cases) + len(contract_cases)
    print(f'OK auto-tests gouvernance main: {total} affaiblissements critiques détectés.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()

    governance = GOVERNANCE.read_text('utf-8')
    readme = README.read_text('utf-8')
    contract = CONTRACT_WORKFLOW.read_text('utf-8') if CONTRACT_WORKFLOW.is_file() else ''
    if args.self_test:
        if not contract:
            raise SystemExit('ERREUR auto-test gouvernance main: workflow contrat absent')
        run_self_tests(governance, readme, contract)
        return 0

    errors = validate_governance_text(governance)
    errors.extend(validate_project_principles(readme))
    if not CONTRACT_WORKFLOW.is_file():
        errors.append('workflow de contrat main-governance-contract.yml absent')
    else:
        errors.extend(validate_contract_workflow(contract))

    if errors:
        for error in errors:
            print(f'ERREUR contrat gouvernance main: {error}')
        return 1

    print(
        'OK contrat gouvernance main: détection locale des pushes main, principes obligatoires, '
        'runtimes/actions immuables et échec obligatoire si GITHUB_REF_PROTECTED est absent; '
        'ce contrat ne prouve pas la protection serveur de main.'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
