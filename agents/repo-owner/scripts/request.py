#!/usr/bin/env python3
"""Open a cross-repository request issue in another repository of the project.

    request.py open <owner>/<repo> --from <owner>/<repo>#<N> --customer TEXT --driver TEXT \
        --what TEXT --acceptance TEXT --priority high|medium|low [--blocked-by TEXT] \
        [--links TEXT] [--title TEXT] [--dry-run]

    request.py --selftest

This is for a request to another repository in the requester's own organization or administration.
The target repository's owner triages it, accepts it into its roadmap, defers it or declines it
with a reason. The requester does not create work in another repository without that owner's
queue.

A repository outside the requester's organization or administration is not a target for this
script. That correspondence goes through the outbox and the configured approver, which `outbound.py`
holds.

The body comes from `templates/request.md`. `--dry-run` prints it and creates nothing. Exit 0 on
success, 1 when GitHub fails, 2 on bad usage.
"""

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import palette  # noqa: E402
import triage  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'request.md'

Failure = config.Failure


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
        '<what it waits on, or none>': fields.get('blocked_by') or 'none',
        '<the requesting issue, the roadmap item, prior art>': fields.get('links') or 'none',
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


def ensure_label(repo, label, description):
    palette.ensure(gh, repo, label, palette.color('request'), description)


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
    parser.add_argument('--priority', choices=('high', 'medium', 'low'), required=True)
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
        labels = config.load()['labels']
        text = body(fields)
        if args.dry_run:
            print(f'# {title(fields)}\n\n{text}')
            return 0
        ensure_label(args.target, labels['request'], labels['request_description'])
        url = gh('issue', 'create', '-R', args.target, '--title', title(fields),
                 '--label', labels['request'], '--body-file', '-', input_text=text).strip()
        found = re.search(r'/issues/([0-9]+)\s*$', url)
        if not found:
            raise Failure(f'{url}: no issue number in the created issue URL')
        try:
            triage.set_filed_priority(args.target, int(found.group(1)), args.priority,
                                      f'requested by {args.source}', run=gh)
        except Failure as err:
            raise Failure(f'{url}: Priority not set: {err}')
        print(url)
        return 0
    except Failure as err:
        print(f'request.py: {err}', file=sys.stderr)
        return 1


def selftest():
    labels = config.load(env={})['labels']
    fields = {'from': 'nifeos/nife#42', 'customer': 'nife', 'driver': 'the updater',
              'what': 'a slot writer', 'acceptance': 'the updater reads it', 'priority': 'high',
              'blocked_by': '#7', 'links': 'record:0996', 'title': ''}
    text = body(fields)
    cases = [
        ('heading', '# Request from nifeos/nife#42' in text, True),
        ('customer', '**Customer:** nife' in text, True),
        ('blocked by', '**Dependencies:** #7' in text, True),
        ('filled template triages', triage.missing_fields(text), []),
        ('the request body states no Priority level',
         ('**Priority:**' in text or '### Priority' in text, 'Priority:' in text), (False, False)),
        ('no placeholder', '<who needs this>' in text, False),
        ('title from what', title(fields), 'Request from nifeos/nife#42: a slot writer'),
        ('long title cut', title(dict(fields, what='x' * 100)).endswith('...'), True),
        ('explicit title', title(dict(fields, title='Mine')), 'Mine'),
        ('default request label', labels['request'], 'request'),
        ('default request description', labels['request_description'],
         'A request from another repository of the project.'),
    ]

    recorded = []

    def fake_label_gh(*args, input_text=None):
        recorded.append(args)
        return ''

    saved = gh
    globals()['gh'] = fake_label_gh
    try:
        ensure_label('o/r', labels['request'], labels['request_description'])
    finally:
        globals()['gh'] = saved
    cases.append(
        ('request label carries the palette color',
         (bool(recorded) and recorded[0][recorded[0].index('--color') + 1]
          == palette.color('request')), True))

    open_calls = []

    def fake_open_gh(*args, input_text=None):
        open_calls.append((args, input_text))
        if args[:2] == ('label', 'create'):
            return ''
        if args[:2] == ('issue', 'create'):
            return 'https://github.com/o/r/issues/9\n'
        if args[:2] == ('api', 'graphql'):
            if 'query=' + triage.NATIVE_QUERY in args:
                field = {'id': 'F_priority', 'name': 'Priority',
                         'options': [{'id': f'F_priority_{name}', 'name': name}
                                     for name in ('Urgent', 'High', 'Medium', 'Low')]}
                return json.dumps({'data': {'repository': {
                    'owner': {'issueTypes': {'nodes': []},
                              'issueFields': {'nodes': [field]}},
                    'issue': {'id': 'I_o/r#9', 'viewerCanSetFields': True,
                              'issueType': None,
                              'issueFieldValues': {'nodes': []}}}}})
            if 'query=' + triage.SET_PRIORITY_MUTATION in args:
                return '{}'
        if args[:2] == ('issue', 'comment'):
            return ''
        raise AssertionError(args)

    out = io.StringIO()
    globals()['gh'] = fake_open_gh
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            open_rc = main(['open', 'o/r', '--from', 'nifeos/nife#42', '--customer', 'nife',
                            '--driver', 'the updater', '--what', 'a slot writer',
                            '--acceptance', 'the updater reads it', '--priority', 'high'])
    finally:
        globals()['gh'] = saved
    created = [(args, text) for args, text in open_calls if args[:2] == ('issue', 'create')]
    mutations = [args for args, _text in open_calls
                 if 'query=' + triage.SET_PRIORITY_MUTATION in args]
    comments = [args for args, _text in open_calls if args[:2] == ('issue', 'comment')]
    cases.append((
        'open creates the issue, sets the field and posts the record comment',
        (open_rc, out.getvalue().strip(),
         bool(created) and '**Priority:**' not in created[0][1]
         and '### Priority' not in created[0][1],
         len(mutations) == 1 and 'option=F_priority_High' in mutations[0],
         comments),
        (0, 'https://github.com/o/r/issues/9', True, True,
         [('issue', 'comment', '9', '-R', 'o/r', '--body',
           'Priority set to high: requested by nifeos/nife#42')])))
    cases.append((
        'request body has no Priority section',
        'Priority:' in body(fields) or '### Priority' in body(fields), False))

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[labels]\nrequest = "ask"\n'
                    'request_description = "Ask this repository."\n')
        override = config.load(env={'REPO_OWNER_CONFIG': override_path})['labels']
        cases += [
            ('override request label', override['request'], 'ask'),
            ('override request description', override['request_description'],
             'Ask this repository.'),
        ]
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[labels]\nrequest = [\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))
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
