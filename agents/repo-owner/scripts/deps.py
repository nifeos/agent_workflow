#!/usr/bin/env python3
"""Read the issue and pull request dependency graph of one repository.

    deps.py graph <owner>/<repo> [--json]
    deps.py check <owner>/<repo>
    deps.py --selftest

The graph is made of lines in an issue or pull request body:

    Blocked-by: <owner>/<repo>#N
    Blocks: <owner>/<repo>#N

`#N` alone means this repository. A full issue or pull request URL is read too. `Blocked-by` says
this item waits on the target; `Blocks` says the target waits on this item. The blocked side is
authoritative, so a pair needs only one side written.

`graph` prints one line per edge, `blocker -> blocked`. `check` reports a target in this repository
that is not open, a self edge, and every cross-repository target it does not check. Exit 1 when it
finds a dangling edge, 0 otherwise.

Both read at most 1000 open issues and 1000 open pull requests of the repository.

Exit 2 on bad usage, 1 when GitHub fails or `check` finds a problem.

The repo-owner configuration is loaded before any GitHub call, so a malformed explicit
configuration path is refused here as it is in the other repo-owner action scripts.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

LINE = re.compile(r'^\s*(?:[-*]\s*)?(blocked[- ]by|blocks|blocking)\s*:\s*(.+?)\s*$', re.I)
FULL = re.compile(r'(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
                  r'(?:/(?:issues|pull)/|#)([0-9]+)')
HASH = re.compile(r'#([0-9]+)')

Failure = config.Failure


def gh(*args):
    run = subprocess.run(['gh', *args], capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def normalize(ref, repo):
    """`owner/repo#N` from a full URL, `owner/repo#N`, or `#N` and the current repository."""
    m = FULL.search(ref)
    if m:
        return f'{m.group(1)}/{m.group(2)}#{m.group(3)}'
    m = HASH.search(ref)
    if m:
        return f'{repo}#{m.group(1)}'
    return None


def refs(body, repo):
    """(kind, target) pairs, kind is `blocked-by` or `blocks`."""
    out = []
    for line in (body or '').split('\n'):
        m = LINE.match(line)
        if not m:
            continue
        kind = 'blocked-by' if m.group(1).lower().startswith('blocked') else 'blocks'
        for part in re.split(r'[,\s]+', m.group(2)):
            target = normalize(part, repo)
            if target:
                out.append((kind, target))
    return out


def edge(item, kind, target):
    """The (blocker, blocked) edge the line states."""
    return (target, item) if kind == 'blocked-by' else (item, target)


def items(repo):
    issues = json.loads(gh('issue', 'list', '-R', repo, '--state', 'open',
                           '--json', 'number,title,body', '--limit', '1000') or '[]')
    pulls = json.loads(gh('pr', 'list', '-R', repo, '--state', 'open',
                          '--json', 'number,title,body', '--limit', '1000') or '[]')
    out = []
    for item in issues:
        out.append((f"{repo}#{item['number']}", item.get('body') or ''))
    for item in pulls:
        out.append((f"{repo}#{item['number']}", item.get('body') or ''))
    return out


def graph_from(all_items, repo):
    edges = []
    for item, body in all_items:
        for kind, target in refs(body, repo):
            edges.append(edge(item, kind, target))
    return sorted(set(edges))


def graph(repo):
    return graph_from(items(repo), repo)


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('graph', 'check'))
    parser.add_argument('repo')
    parser.add_argument('--json', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        config.load()
        all_items = items(args.repo)
        edges = graph_from(all_items, args.repo)
        if args.command == 'graph':
            if args.json:
                print(json.dumps([{'blocker': a, 'blocked': b} for a, b in edges], indent=2))
            else:
                for blocker, blocked in edges:
                    print(f'{blocker} -> {blocked}')
            return 0
        open_items = {item for item, _ in all_items}
        problems = []
        external = set()
        for blocker, blocked in edges:
            if blocker == blocked:
                problems.append(f'self edge: {blocker}')
            for ref in (blocker, blocked):
                owner_repo, _, number = ref.partition('#')
                if owner_repo != args.repo:
                    external.add(ref)
                    continue
                if ref not in open_items:
                    problems.append(f'dangling: {ref} is not open')
        for ref in sorted(external):
            print(f'external: {ref} (not checked)')
        for problem in sorted(set(problems)):
            print(problem)
        if problems:
            return 1
        print(f'deps: {len(edges)} edges, no dangling target in {args.repo}')
        return 0
    except Failure as err:
        print(f'deps.py: {err}', file=sys.stderr)
        return 1


def selftest():
    settings = config.load(env={})
    prior_values = {
        'lease': {
            'repository': 'nifeos/agent_workflow',
            'label': 'repo-owners',
            'title': 'Repo owners: the single-threaded lease for each repository',
            'ttl_minutes': 240,
        },
        'outbox': {
            'repository': '',
            'approver': 'partsfoundry-smelter[bot]',
            'pending_label': 'outbound-pending',
            'sent_label': 'outbound-sent',
        },
        'labels': {
            'ready': ('triaged', 'agent-ready'),
            'primary_ready': 'triaged',
            'holds': ('needs-architect', 'needs-bench', 'blocked'),
            'closed': ('wontfix', 'duplicate', 'invalid'),
            'ledger': 'repo-ledger',
            'ledger_title': 'Repo ledger',
            'ledger_description': 'The roadmap, dependencies and health of this repository.',
            'request': 'request',
            'request_description': 'A request from another repository of the project.',
            'ready_color': 'fbca04',
            'ready_description':
                'Assessed, ordered and claimable unless a hold label says otherwise.',
        },
        'claim': {
            'command': 'script/claim',
        },
        'ledger': {
            'wip_limit': 4,
            'wip_limit_by_repository': {'nifeos/agent_workflow': 8},
        },
        'triage': {'budget': 10, 'age_hours': 24},
        'governance': {
            'decision_maker': 'calef',
        },
        'trust': {
            'organizations': ('nifeos', 'partsfoundry'),
            'bots': ('dependabot[bot]', 'github-actions[bot]', 'nife-smelter[bot]',
                     'partsfoundry-smelter[bot]'),
            'accepted_label': 'intake-accepted',
            'acceptance_not_before': '',
            'untrusted_role': 'intake',
            'untrusted_label': 'intake-untrusted',
            'label_writes_per_run': 30,
            'pull_request_reads_per_run': 20,
        },
        'models': {
            'routes': {
                'repo-owner': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'senior-engineer': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'lane': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'pull-request-reviewer': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'junior-engineer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'research-gatherer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'shepherd': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'technical-writer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'organization-steward': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
            },
            'trailers': {
                'openrouter/deepseek/deepseek-v4.1-flash-1214': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
                'openrouter/deepseek/deepseek-v4.1-flash-1017': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
            },
        },
    }
    without_ignore = dict(settings)
    without_ignore['labels'] = {k: v for k, v in settings['labels'].items() if k != 'ignore'}
    item_calls = []

    def fake_items_gh(*args):
        item_calls.append(args)
        return '[]'

    real_gh = globals()['gh']
    globals()['gh'] = fake_items_gh
    try:
        items('o/r')
    finally:
        globals()['gh'] = real_gh
    cases = [
        ('normalize hash', normalize('#4', 'o/r'), 'o/r#4'),
        ('normalize full', normalize('o/r#5', 'x/y'), 'o/r#5'),
        ('normalize url', normalize('https://github.com/o/r/issues/6', 'x/y'), 'o/r#6'),
        ('blocked-by line', refs('Blocked-by: #4', 'o/r'), [('blocked-by', 'o/r#4')]),
        ('blocks line', refs('Blocks: x/y#5, #6', 'o/r'),
         [('blocks', 'x/y#5'), ('blocks', 'o/r#6')]),
        ('bullet line', refs('- Blocked by: #7', 'o/r'), [('blocked-by', 'o/r#7')]),
        ('blocked-by edge', edge('o/r#1', 'blocked-by', 'o/r#2'), ('o/r#2', 'o/r#1')),
        ('blocks edge', edge('o/r#1', 'blocks', 'o/r#2'), ('o/r#1', 'o/r#2')),
        ('prose is ignored', refs('This is blocked by nothing.', 'o/r'), []),
        ('shipped config equals defaults', settings, config.DEFAULTS),
        ('shipped decision-maker', settings['governance']['decision_maker'], 'calef'),
        ('resolved config keeps prior values', without_ignore, prior_values),
        ('resolved config adds ignore default', settings['labels']['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('items reads past 30', [call[call.index('--limit') + 1] if '--limit' in call else None
                                 for call in item_calls], ['1000', '1000']),
    ]

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = 9\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': override_path})
        cases.append(('override wip limit', alt['ledger']['wip_limit'], 9))
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = [\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))
        governance = os.path.join(tmp, 'governance.toml')
        with open(governance, 'w', encoding='utf-8') as f:
            f.write('[governance]\ndecision_maker = "nifeos/crate-maintainers"\n')
        cases.append(('alternate decision-maker loads',
                      config.load(env={'REPO_OWNER_CONFIG': governance})
                      ['governance']['decision_maker'],
                      'nifeos/crate-maintainers'))
        empty_governance = os.path.join(tmp, 'empty-governance.toml')
        with open(empty_governance, 'w', encoding='utf-8') as f:
            f.write('[governance]\ndecision_maker = ""\n')
        empty_error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': empty_governance})) or ''
        cases.append(('empty decision-maker refused',
                      empty_governance in empty_error
                      and 'decision_maker in [governance]' in empty_error
                      and 'non-empty string' in empty_error, True))
        wrong_governance = os.path.join(tmp, 'wrong-governance.toml')
        with open(wrong_governance, 'w', encoding='utf-8') as f:
            f.write('[governance]\ndecision_maker = 7\n')
        wrong_error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': wrong_governance})) or ''
        cases.append(('non-string decision-maker refused',
                      wrong_governance in wrong_error
                      and 'decision_maker in [governance]' in wrong_error
                      and 'must be a string' in wrong_error, True))
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'deps.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'deps.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
