#!/usr/bin/env python3
"""Open a cross-repository request issue in another repository of the project.

    request.py open <owner>/<repo> --from <owner>/<repo>#<N> --customer TEXT --driver TEXT \
        --what TEXT --acceptance TEXT [--priority TEXT] [--blocked-by TEXT] [--links TEXT] \
        [--title TEXT] [--dry-run]

    request.py --selftest

This is for a request inside nifeos or partsfoundry. The target repository's owner triages it,
accepts it into its roadmap, defers it or declines it with a reason. The requester does not create
work in another repository without that owner's queue.

A third-party repository is not a target for this script. That correspondence goes through the
outbox and the architect's approval, which `outbound.py` holds.

The body comes from `templates/request.md`. `--dry-run` prints it and creates nothing. Exit 0 on
success, 1 when GitHub fails, 2 on bad usage.
"""

import argparse
import subprocess
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'request.md'
LABEL = 'request'
DESCRIPTION = 'A request from another repository of the project.'


class Failure(Exception):
    pass


def gh(*args, input_text=None):
    run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def body(fields):
    text = TEMPLATE.read_text(encoding='utf-8')
    replacements = {
        '<owner>/<repo>#<N>': fields['from'],
        '<owner>/<repo>': fields['from'].split('#')[0],
        '<who needs this>': fields['customer'],
        '<what calls it, or what it saves>': fields['driver'],
        '<the work>': fields['what'],
        '<how the target owner judges it done>': fields['acceptance'],
        '<the priority the requester suggests>': fields.get('priority') or 'none',
        '<Blocked-by lines, or none>': fields.get('blocked_by') or 'none',
        '<the requesting issue, the nife roadmap item, prior art>': fields.get('links') or 'none',
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    if '<' in text.replace('<owner>/<repo>', ''):
        left = [line for line in text.split('\n') if '<' in line]
        raise Failure(f'template placeholders left: {left}')
    return text


def title(fields):
    if fields.get('title'):
        return fields['title']
    what = ' '.join(fields['what'].split())
    if len(what) > 80:
        what = what[:77] + '...'
    return f"Request from {fields['from']}: {what}"


def ensure_label(repo):
    try:
        gh('label', 'create', LABEL, '-R', repo, '--color', 'fbca04',
           '--description', DESCRIPTION)
    except Failure:
        pass


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if not argv or argv[0] != 'open':
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('target')
    parser.add_argument('--from', dest='source', required=True)
    parser.add_argument('--customer', required=True)
    parser.add_argument('--driver', required=True)
    parser.add_argument('--what', required=True)
    parser.add_argument('--acceptance', required=True)
    parser.add_argument('--priority')
    parser.add_argument('--blocked-by')
    parser.add_argument('--links')
    parser.add_argument('--title')
    parser.add_argument('--dry-run', action='store_true')
    try:
        args = parser.parse_args(argv[1:])
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    fields = {
        'from': args.source, 'customer': args.customer, 'driver': args.driver,
        'what': args.what, 'acceptance': args.acceptance, 'priority': args.priority,
        'blocked_by': args.blocked_by, 'links': args.links, 'title': args.title,
    }
    try:
        text = body(fields)
        if args.dry_run:
            print(f'# {title(fields)}\n\n{text}')
            return 0
        ensure_label(args.target)
        url = gh('issue', 'create', '-R', args.target, '--title', title(fields),
                 '--label', LABEL, '--body-file', '-', input_text=text).strip()
        print(url)
        return 0
    except Failure as err:
        print(f'request.py: {err}', file=sys.stderr)
        return 1


def selftest():
    fields = {'from': 'nifeos/nife#42', 'customer': 'nife', 'driver': 'the updater',
              'what': 'a slot writer', 'acceptance': 'the updater reads it', 'priority': 'next',
              'blocked_by': '#7', 'links': 'record:0996', 'title': ''}
    text = body(fields)
    cases = [
        ('heading', '# Request from nifeos/nife#42' in text, True),
        ('customer', '**Customer:** nife' in text, True),
        ('blocked by', '**Dependency:** #7' in text, True),
        ('no placeholder', '<who needs this>' in text, False),
        ('title from what', title(fields), 'Request from nifeos/nife#42: a slot writer'),
        ('long title cut', title(dict(fields, what='x' * 100)).endswith('...'), True),
        ('explicit title', title(dict(fields, title='Mine')), 'Mine'),
    ]
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'request.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'request.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
