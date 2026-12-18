#!/usr/bin/env python3
"""Triage the open issues of one repository.

    triage.py list <owner>/<repo>              open issues that are not triaged
    triage.py ready <owner>/<repo>             triaged issues that are claimable
    triage.py label <owner>/<repo> <N>         add the triaged label
    triage.py hold <owner>/<repo> <N> --label L
    triage.py release <owner>/<repo> <N> --label L
    triage.py --selftest

The configured ready label (default `triaged`) means the repo owner has assessed the issue, placed
it in the roadmap with a priority, and made it claimable. The configured hold labels (default
`needs-architect`, `needs-bench` and `blocked`) keep it out of the ready list. An assignee means a
lane has claimed it. `list` and `untriaged` exclude a claimed issue, the issue labeled with the
configured ledger label (default `repo-ledger`), and any issue carrying a label in the configured
ignore list (default `repo-owners`, `outbound-pending` and `outbound-sent`, plus the configured
`[lease] label` and `[outbox]` pending and sent labels).

The configured transition ready label (default `agent-ready`) is accepted during the transition
and is removed when `label` runs. The claim itself belongs to the repository claim command from the
configuration (`claim.command`); this script reads and labels, and does not claim.

`ready` does not check whether an open pull request already closes the issue, because that costs one
call per issue. The configured claim command refuses such an issue, so a stale ready line is a
report to check.

Exit 0 on success, 1 when GitHub fails, 2 on bad usage.
"""

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

Failure = config.Failure


def gh(*args, input_text=None):
    run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def issues(repo):
    out = gh('issue', 'list', '-R', repo, '--state', 'open',
             '--json', 'number,title,labels,assignees', '--limit', '200')
    return json.loads(out or '[]')


def names(issue):
    return {label['name'] for label in issue.get('labels', [])}


def classify(issue, labels):
    found = names(issue)
    return {
        'triaged': bool(found & set(labels['ready'])),
        'holds': sorted(found & set(labels['holds'])),
        'closed': bool(found & set(labels['closed'])),
        'claimed': bool(issue.get('assignees')),
        'ledger': labels['ledger'] in found,
    }


def untriaged(items, labels):
    ignored = set(labels.get('ignore', ()))
    return [i for i in items if not (names(i) & ignored)
            and not classify(i, labels)['triaged']
            and not classify(i, labels)['closed'] and not classify(i, labels)['claimed']
            and not classify(i, labels)['ledger']]


def ready(items, labels):
    ignored = set(labels.get('ignore', ()))
    return [i for i in items if not (names(i) & ignored)
            and classify(i, labels)['triaged'] and not classify(i, labels)['holds']
            and not classify(i, labels)['closed'] and not classify(i, labels)['claimed']]


def ensure_label(repo, name, color, description):
    try:
        gh('label', 'create', name, '-R', repo, '--color', color, '--description', description)
    except Failure:
        pass


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('list', 'ready', 'label', 'hold', 'release'))
    parser.add_argument('repo')
    parser.add_argument('number', nargs='?', type=int)
    parser.add_argument('--label')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        labels = config.load()['labels']
        if args.command == 'list':
            for issue in untriaged(issues(args.repo), labels):
                state = classify(issue, labels)
                holds = f" [{', '.join(state['holds'])}]" if state['holds'] else ''
                print(f"#{issue['number']} {issue['title']}{holds}")
            return 0
        if args.command == 'ready':
            for issue in ready(issues(args.repo), labels):
                print(f"#{issue['number']} {issue['title']}")
            return 0
        if args.number is None:
            print(f'{args.command} needs an issue number', file=sys.stderr)
            return 2
        if args.command == 'label':
            primary = labels['primary_ready']
            ensure_label(args.repo, primary, labels['ready_color'],
                         labels['ready_description'])
            current = json.loads(gh('issue', 'view', str(args.number), '-R', args.repo,
                                    '--json', 'labels') or '{}')
            gh('issue', 'edit', str(args.number), '-R', args.repo, '--add-label', primary)
            for other in labels['ready']:
                if other != primary and other in names(current):
                    gh('issue', 'edit', str(args.number), '-R', args.repo,
                       '--remove-label', other)
            print(f'#{args.number}: {primary}')
            return 0
        if not args.label:
            print(f'{args.command} needs --label', file=sys.stderr)
            return 2
        if args.command == 'hold':
            ensure_label(args.repo, args.label, 'd93f0b',
                         'Held: not claimable until the hold is cleared.')
        action = '--add-label' if args.command == 'hold' else '--remove-label'
        gh('issue', 'edit', str(args.number), '-R', args.repo, action, args.label)
        print(f'#{args.number}: {args.command} {args.label}')
        return 0
    except Failure as err:
        print(f'triage.py: {err}', file=sys.stderr)
        return 1


def selftest():
    settings = config.load(env={})
    labels = settings['labels']
    items = [
        {'number': 1, 'title': 'fresh', 'labels': [], 'assignees': []},
        {'number': 2, 'title': 'triaged', 'labels': [{'name': 'triaged'}], 'assignees': []},
        {'number': 3, 'title': 'held', 'labels': [{'name': 'triaged'},
                                                  {'name': 'needs-bench'}], 'assignees': []},
        {'number': 4, 'title': 'claimed', 'labels': [{'name': 'agent-ready'}],
         'assignees': [{'login': 'calef'}]},
        {'number': 5, 'title': 'closed', 'labels': [{'name': 'wontfix'}], 'assignees': []},
        {'number': 6, 'title': 'claimed-untriaged', 'labels': [],
         'assignees': [{'login': 'calef'}]},
        {'number': 7, 'title': 'ledger-issue', 'labels': [{'name': 'repo-ledger'}],
         'assignees': []},
        {'number': 8, 'title': 'lease-issue', 'labels': [{'name': 'repo-owners'}],
         'assignees': []},
        {'number': 9, 'title': 'outbox-pending-issue',
         'labels': [{'name': 'outbound-pending'}], 'assignees': []},
        {'number': 10, 'title': 'outbox-sent-issue',
         'labels': [{'name': 'outbound-sent'}], 'assignees': []},
        {'number': 11, 'title': 'ignored-ready',
         'labels': [{'name': 'triaged'}, {'name': 'outbound-sent'}], 'assignees': []},
    ]
    cases = [
        ('fresh is untriaged', [i['number'] for i in untriaged(items, labels)], [1]),
        ('triaged is ready', [i['number'] for i in ready(items, labels)], [2]),
        ('held is not ready', 3 in [i['number'] for i in ready(items, labels)], False),
        ('claimed is not ready', 4 in [i['number'] for i in ready(items, labels)], False),
        ('wontfix is not untriaged', 5 in [i['number'] for i in untriaged(items, labels)],
         False),
        ('claimed untriaged is not untriaged',
         6 in [i['number'] for i in untriaged(items, labels)], False),
        ('ledger issue is not untriaged',
         7 in [i['number'] for i in untriaged(items, labels)], False),
        ('lease issue is not untriaged',
         8 in [i['number'] for i in untriaged(items, labels)], False),
        ('outbox pending issue is not untriaged',
         9 in [i['number'] for i in untriaged(items, labels)], False),
        ('outbox sent issue is not untriaged',
         10 in [i['number'] for i in untriaged(items, labels)], False),
        ('ignored issue is not ready',
         11 in [i['number'] for i in ready(items, labels)], False),
        ('classify holds', classify(items[2], labels)['holds'], ['needs-bench']),
        ('classify transition label', classify(items[3], labels)['triaged'], True),
        ('default ready labels', labels['ready'], ('triaged', 'agent-ready')),
        ('default primary ready', labels['primary_ready'], 'triaged'),
        ('default holds', labels['holds'],
         ('needs-architect', 'needs-bench', 'blocked')),
        ('default closed', labels['closed'], ('wontfix', 'duplicate', 'invalid')),
        ('default ignore labels', labels['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('default ledger label', labels['ledger'], 'repo-ledger'),
        ('default ready color', labels['ready_color'], 'fbca04'),
        ('default ready description', labels['ready_description'],
         'Assessed, ordered and claimable unless a hold label says otherwise.'),
        ('default claim command', settings['claim']['command'], 'script/claim'),
    ]
    calls = []

    def fake_hold_gh(*args, input_text=None):
        calls.append(args)
        return ''

    saved_gh = gh
    saved_env = os.environ.pop('REPO_OWNER_CONFIG', None)
    globals()['gh'] = fake_hold_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            hold_rc = main(['hold', 'o/r', '4', '--label', labels['holds'][0]])
    finally:
        globals()['gh'] = saved_gh
        if saved_env is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_env
    cases += [
        ('hold label created on demand', (hold_rc, calls[:2], len(calls)),
         (0, [('label', 'create', labels['holds'][0], '-R', 'o/r', '--color', 'd93f0b',
               '--description', 'Held: not claimable until the hold is cleared.'),
              ('issue', 'edit', '4', '-R', 'o/r', '--add-label', labels['holds'][0])], 2)),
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
            f.write('[labels]\nready = ["go"]\nprimary_ready = "go"\n'
                    'ready_color = "00ff00"\nready_description = "Go now."\n')
        override = config.load(env={'REPO_OWNER_CONFIG': override_path})['labels']
        cases += [
            ('override ready labels', override['ready'], ('go',)),
            ('override primary ready', override['primary_ready'], 'go'),
            ('override ready color', override['ready_color'], '00ff00'),
        ]
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[labels\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))

        custom_ignore_path = os.path.join(tmp, 'custom-ignore.toml')
        with open(custom_ignore_path, 'w', encoding='utf-8') as f:
            f.write('[lease]\nlabel = "lease-rows"\n'
                    '[outbox]\npending_label = "pending-mail"\n'
                    'sent_label = "sent-mail"\n')
        custom_labels = config.load(
            env={'REPO_OWNER_CONFIG': custom_ignore_path})['labels']
        custom_items = [
            {'number': 20, 'title': 'lease', 'labels': [{'name': 'lease-rows'}],
             'assignees': []},
            {'number': 21, 'title': 'pending', 'labels': [{'name': 'pending-mail'}],
             'assignees': []},
            {'number': 22, 'title': 'sent', 'labels': [{'name': 'sent-mail'}],
             'assignees': []},
            {'number': 23, 'title': 'triaged-sent',
             'labels': [{'name': 'triaged'}, {'name': 'sent-mail'}], 'assignees': []},
            {'number': 24, 'title': 'fresh', 'labels': [], 'assignees': []},
        ]
        cases += [
            ('custom lease label added to ignore',
             'lease-rows' in custom_labels['ignore'], True),
            ('custom outbox pending label added to ignore',
             'pending-mail' in custom_labels['ignore'], True),
            ('custom outbox sent label added to ignore',
             'sent-mail' in custom_labels['ignore'], True),
            ('custom ignored issues are not untriaged',
             [i['number'] for i in untriaged(custom_items, custom_labels)], [24]),
            ('custom ignored issues are not ready',
             [i['number'] for i in ready(custom_items, custom_labels)], []),
        ]
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'triage.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'triage.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
