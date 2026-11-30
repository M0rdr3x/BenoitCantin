#!/usr/bin/env python3
"""Read-only preflight for classic GitHub branch protection; not a ruleset verifier.

Export fresh JSON with an authorized administrator (never commit these exports):
  gh api repos/OWNER/REPO/branches/main > branch.json
  gh api repos/OWNER/REPO/branches/main/protection > protection.json
Run with the reviewed base SHA and explicitly selected, always-running CI checks.
A PASS is a configuration check, not approval to merge or deploy.
"""
import argparse
import json
import re
from pathlib import Path


def check(branch, protection, sha, required):
    errors = []
    def need(condition, message):
        if not condition:
            errors.append(message)
    def obj(value):
        return value if isinstance(value, dict) else {}
    b, p = obj(branch), obj(protection)
    need(b.get('name') == 'main', 'wrong branch')
    need(bool(re.fullmatch(r'[0-9a-f]{40}', sha)) and obj(b.get('commit')).get('sha') == sha, 'wrong or stale base SHA')
    need(b.get('protected') is True, 'native protection absent')
    for key, expected in [('enforce_admins', True), ('allow_force_pushes', False), ('allow_deletions', False), ('required_conversation_resolution', True)]:
        need(obj(p.get(key)).get('enabled') is expected, key + ': missing or unsafe')
    reviews = obj(p.get('required_pull_request_reviews'))
    n = reviews.get('required_approving_review_count')
    need(type(n) is int and n >= 1, 'independent approval not required')
    need(reviews.get('dismiss_stale_reviews') is True, 'stale reviews not dismissed')
    need(reviews.get('require_last_push_approval') is True, 'last push approval not required')
    bypass = reviews.get('bypass_pull_request_allowances', {})
    need(isinstance(bypass, dict) and all(k in ('users', 'teams', 'apps') and v == [] for k, v in bypass.items()), 'review bypass present or unknown')
    statuses = obj(p.get('required_status_checks'))
    need(statuses.get('strict') is True, 'base freshness not required')
    checks = statuses.get('checks')
    names = {c.get('context') for c in checks if isinstance(c, dict) and isinstance(c.get('context'), str) and type(c.get('app_id')) is int and c['app_id'] > 0} if isinstance(checks, list) else set()
    need(bool(required) and set(required) <= names, 'required app-bound CI checks absent')
    return errors


def self_test():
    from copy import deepcopy
    sha = 'a' * 40
    b = {'name': 'main', 'commit': {'sha': sha}, 'protected': True}
    p = {k: {'enabled': v} for k, v in [('enforce_admins', True), ('allow_force_pushes', False), ('allow_deletions', False), ('required_conversation_resolution', True)]}
    p['required_pull_request_reviews'] = {'required_approving_review_count': 1, 'dismiss_stale_reviews': True, 'require_last_push_approval': True}
    p['required_status_checks'] = {'strict': True, 'checks': [{'context': 'ci', 'app_id': 15368}]}
    assert not check(b, p, sha, ['ci'])
    cases = [(dict(b, protected=False), p, sha, ['ci']), (b, {}, sha, ['ci']), (b, p, 'b'*40, ['ci']), (b, p, sha, []), (b, p, sha, ['other'])]
    for key in ('enforce_admins', 'allow_force_pushes', 'allow_deletions', 'required_conversation_resolution'):
        q = deepcopy(p); q[key]['enabled'] = not q[key]['enabled']; cases.append((b, q, sha, ['ci']))
    for key, value in [('required_approving_review_count', 0), ('dismiss_stale_reviews', False), ('require_last_push_approval', False), ('bypass_pull_request_allowances', {'users': [{}]})]:
        q = deepcopy(p); q['required_pull_request_reviews'][key] = value; cases.append((b, q, sha, ['ci']))
    q = deepcopy(p); q['required_status_checks']['checks'][0]['app_id'] = None; cases.append((b, q, sha, ['ci']))
    for case in cases:
        assert check(*case), 'unsafe fixture accepted'
    print(f'PASS: 1 valid fixture, {len(cases)} rejected fixtures')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--branch-json', type=Path)
    parser.add_argument('--protection-json', type=Path)
    parser.add_argument('--expected-sha')
    parser.add_argument('--required-check', action='append', default=[])
    args = parser.parse_args()
    if args.self_test:
        self_test(); return 0
    if not (args.branch_json and args.protection_json and args.expected_sha and args.required_check):
        parser.error('fresh branch/protection exports, SHA and required checks are mandatory')
    try:
        errors = check(json.loads(args.branch_json.read_text()), json.loads(args.protection_json.read_text()), args.expected_sha, args.required_check)
    except (OSError, ValueError, TypeError):
        print('NO-GO: evidence unreadable or invalid'); return 1
    if errors:
        print('NO-GO: ' + '; '.join(errors)); return 1
    print('PASS: classic protection configuration only; independent review and live CI still required')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
