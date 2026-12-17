#!/usr/bin/env python3
"""Triage the open issues of one repository.

    triage.py list <owner>/<repo>              open issues that are not triaged
    triage.py ready <owner>/<repo>             triaged issues that are claimable
    triage.py label <owner>/<repo> <N>         add the triaged label
    triage.py hold <owner>/<repo> <N> --label L
    triage.py release <owner>/<repo> <N> --label L
    triage.py --selftest

`triaged` means the repo owner has assessed the issue, placed it in the roadmap with a priority,
and made it claimable. A hold label (`needs-architect`, `needs-bench`, `blocked`) keeps it out of
the ready list. An assignee means a lane has claimed it. `list` and `untriaged` exclude a claimed
issue and the issue labeled `repo-ledger`.

`agent-ready` is accepted during the transition and is removed when `label` runs. The claim itself
belongs to nife's `helpers/issue_claim.py`; this script reads and labels, and does not claim.

`ready` does not check whether an open pull request already closes the issue, because that costs one
call per issue. The claim helper refuses such an issue, so a stale ready line is a report to check.

Exit 0 on success, 1 when GitHub fails, 2 on bad usage.
"""

import argparse
import json
import subprocess
import sys

READY_LABELS = ('triaged', 'agent-ready')
HOLDS = ('needs-architect', 'needs-bench', 'blocked')
CLOSED = ('wontfix', 'duplicate', 'invalid')
READY_LABEL = 'triaged'
READY_DESCRIPTION = 'Assessed, ordered and claimable unless a hold label says otherwise.'
LEDGER_LABEL = 'repo-ledger'


class Failure(Exception):
    pass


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


def classify(issue):
    labels = names(issue)
    return {
        'triaged': bool(labels & set(READY_LABELS)),
        'holds': sorted(labels & set(HOLDS)),
        'closed': bool(labels & set(CLOSED)),
        'claimed': bool(issue.get('assignees')),
        'ledger': LEDGER_LABEL in labels,
    }


def untriaged(items):
    return [i for i in items if not classify(i)['triaged'] and not classify(i)['closed']
            and not classify(i)['claimed'] and not classify(i)['ledger']]


def ready(items):
    return [i for i in items
            if classify(i)['triaged'] and not classify(i)['holds']
            and not classify(i)['closed'] and not classify(i)['claimed']]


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
        if args.command == 'list':
            for issue in untriaged(issues(args.repo)):
                state = classify(issue)
                holds = f" [{', '.join(state['holds'])}]" if state['holds'] else ''
                print(f"#{issue['number']} {issue['title']}{holds}")
            return 0
        if args.command == 'ready':
            for issue in ready(issues(args.repo)):
                print(f"#{issue['number']} {issue['title']}")
            return 0
        if args.number is None:
            print(f'{args.command} needs an issue number', file=sys.stderr)
            return 2
        if args.command == 'label':
            ensure_label(args.repo, READY_LABEL, 'fbca04', READY_DESCRIPTION)
            current = json.loads(gh('issue', 'view', str(args.number), '-R', args.repo,
                                    '--json', 'labels') or '{}')
            gh('issue', 'edit', str(args.number), '-R', args.repo, '--add-label', READY_LABEL)
            if 'agent-ready' in names(current):
                gh('issue', 'edit', str(args.number), '-R', args.repo,
                   '--remove-label', 'agent-ready')
            print(f'#{args.number}: triaged')
            return 0
        if not args.label:
            print(f'{args.command} needs --label', file=sys.stderr)
            return 2
        action = '--add-label' if args.command == 'hold' else '--remove-label'
        gh('issue', 'edit', str(args.number), '-R', args.repo, action, args.label)
        print(f'#{args.number}: {args.command} {args.label}')
        return 0
    except Failure as err:
        print(f'triage.py: {err}', file=sys.stderr)
        return 1


def selftest():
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
    ]
    cases = [
        ('fresh is untriaged', [i['number'] for i in untriaged(items)], [1]),
        ('triaged is ready', [i['number'] for i in ready(items)], [2]),
        ('held is not ready', 3 in [i['number'] for i in ready(items)], False),
        ('claimed is not ready', 4 in [i['number'] for i in ready(items)], False),
        ('wontfix is not untriaged', 5 in [i['number'] for i in untriaged(items)], False),
        ('claimed untriaged is not untriaged',
         6 in [i['number'] for i in untriaged(items)], False),
        ('ledger issue is not untriaged',
         7 in [i['number'] for i in untriaged(items)], False),
        ('classify holds', classify(items[2])['holds'], ['needs-bench']),
        ('classify transition label', classify(items[3])['triaged'], True),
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
