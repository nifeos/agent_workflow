#!/usr/bin/env python3
"""Render the roadmap and dependency ledger of one repository.

    ledger.py render <owner>/<repo> [--owner <owner string>] [--write]
    ledger.py --selftest

The ledger is the repo owner's standing report and the roadmap every stakeholder reads. It is one
pinned issue labeled `repo-ledger` in the repository. `render` prints it; `--write` replaces the
body of that issue, creating and pinning it when it does not exist.

Sections, in order: Now, Next, Blocked, Requests from, Dependencies, Not doing, Health. The script
fills what GitHub records. The owner edits the prose that GitHub does not record, such as a refusal
reason or the settings state, in the issue itself.

Exit 0 on success, 1 when GitHub fails, 2 on bad usage.
"""

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deps  # noqa: E402

LABEL = 'repo-ledger'
TITLE = 'Repo ledger'
DESCRIPTION = 'The roadmap, dependencies and health of this repository.'
HOLDS = ('needs-architect', 'needs-bench', 'blocked')
READY = ('triaged', 'agent-ready')


class Failure(Exception):
    pass


def gh(*args, input_text=None):
    run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def names(item):
    return {label['name'] for label in item.get('labels', [])}


def read(repo):
    issues = json.loads(gh('issue', 'list', '-R', repo, '--state', 'open',
                           '--json', 'number,title,labels,assignees,body') or '[]')
    pulls = json.loads(gh('pr', 'list', '-R', repo, '--state', 'open',
                          '--json', 'number,title,isDraft,labels,body') or '[]')
    return issues, pulls


def owner_line(body):
    for line in (body or '').split('\n')[:1]:
        if '**Owner:**' in line:
            part = line.split('**Owner:**', 1)[1]
            return part.strip().strip('`').split(' since ')[0].strip('`')
    return None


def sections(repo, issues, pulls):
    out = []
    now_items = []
    next_items = []
    blocked = []
    requests = []
    for issue in issues:
        labels = names(issue)
        if 'agent-ready' in labels and 'triaged' not in labels:
            labels = labels | {'triaged'}
        holds = sorted(labels & set(HOLDS))
        dependency = [line.strip() for line in (issue.get('body') or '').split('\n')
                      if line.strip().lower().startswith('blocked-by:')]
        if holds or dependency:
            reason = ', '.join(holds + dependency) if (holds or dependency) else 'blocked'
            blocked.append(f"- #{issue['number']} {issue['title']}: {reason}")
            continue
        if 'request' in labels or 'Request from' in (issue.get('body') or ''):
            requests.append(f"- #{issue['number']} {issue['title']}")
        if 'triaged' not in labels:
            continue
        who = ', '.join(a['login'] for a in issue.get('assignees', []))
        if who:
            now_items.append(f"- #{issue['number']} {issue['title']}: {who}")
        else:
            next_items.append(f"- #{issue['number']} {issue['title']}")
    for pull in pulls:
        if pull.get('isDraft'):
            continue
        owner = owner_line(pull.get('body'))
        if owner and owner != 'none':
            now_items.append(f"- #{pull['number']} {pull['title']}: {owner}")
    out.append('## Now (WIP {}/{})'.format(len(now_items), 4))
    out += now_items or ['- none']
    out.append('')
    out.append('## Next (ordered)')
    out += sorted(next_items, key=lambda line: int(line.split()[1].lstrip('#'))) or ['- none']
    out.append('')
    out.append('## Blocked')
    out += sorted(blocked) or ['- none']
    out.append('')
    out.append('## Requests from')
    out += sorted(requests) or ['- none']
    out.append('')
    out.append('## Dependencies')
    edges = []
    for item, body in [(i, i.get('body')) for i in issues] + [(p, p.get('body')) for p in pulls]:
        ref = f"{repo}#{item['number']}"
        for kind, target in deps.refs(body or '', repo):
            blocker, blocked_item = deps.edge(ref, kind, target)
            edges.append(f'- {blocked_item}: waits on {blocker}')
    out += sorted(set(edges)) or ['- none']
    out.append('')
    out.append('## Not doing')
    out.append('- none recorded')
    out.append('')
    out.append('## Health')
    out.append(f'- open issues: {len(issues)}')
    out.append(f'- open pull requests: {len(pulls)}')
    out.append(f'- untriaged: {sum(1 for i in issues if not (names(i) & set(READY)))}')
    out.append(f'- ready: {len(next_items)}')
    out.append(f'- settings drift: not measured here')
    out.append(f'- weekly: not measured here')
    return '\n'.join(out)


def render(repo, issues, pulls, owner):
    head = [f'# Repo ledger: {repo}', '', f'Updated: {now()} by `{owner}`', '']
    return '\n'.join(head) + '\n' + sections(repo, issues, pulls) + '\n'


def find(repo):
    out = gh('issue', 'list', '-R', repo, '--label', LABEL, '--state', 'open',
             '--json', 'number,body', '--limit', '10')
    found = json.loads(out or '[]')
    if len(found) > 1:
        raise Failure(f'{len(found)} open issues in {repo} are labeled {LABEL}; keep one')
    return found[0] if found else None


def write(repo, text):
    found = find(repo)
    if found:
        gh('issue', 'edit', str(found['number']), '-R', repo, '--body-file', '-',
           input_text=text)
        print(f'ledger: updated {repo}#{found["number"]}')
        return
    try:
        gh('label', 'create', LABEL, '-R', repo, '--color', '0e8a16', '--description',
           DESCRIPTION)
    except Failure:
        pass
    url = gh('issue', 'create', '-R', repo, '--title', TITLE, '--label', LABEL,
             '--body-file', '-', input_text=text).strip()
    print(f'ledger: created {url}')
    number = url.rstrip('/').rsplit('/', 1)[-1]
    try:
        gh('issue', 'pin', number, '-R', repo)
        print(f'ledger: pinned {repo}#{number}')
    except Failure as err:
        print(f'ledger: created, not pinned: {err}', file=sys.stderr)


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('render',))
    parser.add_argument('repo')
    parser.add_argument('--owner', default='unknown')
    parser.add_argument('--write', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        issues, pulls = read(args.repo)
        text = render(args.repo, issues, pulls, args.owner)
        if args.write:
            write(args.repo, text)
        else:
            print(text, end='')
        return 0
    except Failure as err:
        print(f'ledger.py: {err}', file=sys.stderr)
        return 1


def selftest():
    issues = [
        {'number': 1, 'title': 'fresh', 'labels': [], 'assignees': [], 'body': ''},
        {'number': 2, 'title': 'ready', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': ''},
        {'number': 3, 'title': 'active', 'labels': [{'name': 'triaged'}],
         'assignees': [{'login': 'calef'}], 'body': ''},
        {'number': 4, 'title': 'held', 'labels': [{'name': 'triaged'},
                                                  {'name': 'needs-bench'}],
         'assignees': [], 'body': ''},
        {'number': 5, 'title': 'waits', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Blocked-by: #2'},
        {'number': 6, 'title': 'request', 'labels': [{'name': 'request'}],
         'assignees': [], 'body': 'Request from: nifeos/nife#9'},
    ]
    pulls = [
        {'number': 7, 'title': 'lane', 'isDraft': False, 'labels': [],
         'body': '**Lane:** `x` · **Owner:** `opencode@h/ses_a` since 2026-12-17T00:00Z'},
        {'number': 8, 'title': 'draft', 'isDraft': True, 'labels': [],
         'body': '**Lane:** `y` · **Owner:** `opencode@h/ses_b` since 2026-12-17T00:00Z'},
    ]
    text = sections('o/r', issues, pulls)
    cases = [
        ('now has claimed issue', '- #3 active: calef' in text, True),
        ('now has lane', '- #7 lane: opencode@h/ses_a' in text, True),
        ('draft is absent', '#8' in text, False),
        ('next has ready issue', '- #2 ready' in text, True),
        ('blocked has hold', '- #4 held: needs-bench' in text, True),
        ('blocked has dependency', '- #5 waits: Blocked-by: #2' in text, True),
        ('request listed', '- #6 request' in text, True),
        ('dependency edge', '- o/r#5: waits on o/r#2' in text, True),
        ('untriaged count', '- untriaged: 2' in text, True),
    ]
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'ledger.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'ledger.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
