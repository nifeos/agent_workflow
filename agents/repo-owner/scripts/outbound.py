#!/usr/bin/env python3
"""Draft, approve and post correspondence with a third-party repository.

    outbound.py draft --target <URL or owner/repo> --action open-issue|comment|reply \
        --why TEXT --text-file PATH [--title TEXT] [--outbox OWNER/REPO]
    outbound.py post <entry> [--outbox OWNER/REPO] [--approver LOGIN]
    outbound.py audit [--outbox OWNER/REPO] [--approver LOGIN]
    outbound.py --selftest

The repo owner never opens, comments on or replies to a third-party issue directly. It drafts one
entry in a private outbox repository. The configured approver reviews the exact text and comments
`Approved: <hash>`. `post` refuses without that comment from the approver, and refuses when the
text no longer hashes to the approved value.

The outbox repository is named by `--outbox`, `REPO_OWNER_OUTBOX`, or the configured `[outbox]`
`repository` when that value is not empty. The configured approver must be a different GitHub login
from the owner's for approval to be independent; when they share one login, the approver runs
`post` under their own login and the approval is a pilot-only check. `draft` warns on stderr when
the acting login equals the configured approver. The shipped configuration names the smelter App of the
organization that holds the outbox, so the approval is a dispatch in that repository and no session can
write it under a person's login.

Exit 0 on success, 1 when the approval is missing or the call fails, 2 on bad usage.
"""

import argparse
import contextlib
import datetime
import hashlib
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

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'outbound.md'
FULL = re.compile(r'(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
                  r'(?:/(?:issues|pull)/|#)([0-9]+)')
REPO = re.compile(r'^(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$')
APPROVED = re.compile(r'^\s*Approved:\s*([0-9a-f]{64})\s*$', re.I)

Failure = config.Failure


def gh(*args, input_text=None):
    run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def parse_target(target):
    """(owner, repo, number or None) from a URL, `owner/repo#N` or `owner/repo`."""
    m = FULL.search(target)
    if m:
        return m.group(1), m.group(2), int(m.group(3))
    m = REPO.match(target)
    if m:
        return m.group(1), m.group(2), None
    raise Failure(f'cannot read the target {target!r}; use owner/repo or an issue URL')


def parse_entry(body):
    out = {}
    for key in ('target', 'action', 'title', 'hash', 'approval', 'posted'):
        m = re.search(rf'^\*\*{key.capitalize()}:\*\*\s*(.*?)\s*$', body, re.I | re.M)
        out[key] = m.group(1) if m else ''
    if '## Exact text' not in body:
        raise Failure('the outbox entry has no "## Exact text" section')
    out['text'] = body.split('## Exact text', 1)[1].lstrip('\n')
    if out['text'].endswith('\n'):
        out['text'] = out['text'][:-1]
    return out


def approval(comments, digest, approver):
    for comment in comments:
        author = (comment.get('author') or {}).get('login')
        if author != approver:
            continue
        m = APPROVED.match(comment.get('body') or '')
        if m and m.group(1).lower() == digest.lower():
            return comment
    return None


def outbox(args, settings, env=None):
    env = os.environ if env is None else env
    name = args.outbox or env.get('REPO_OWNER_OUTBOX') or settings['repository']
    if not name:
        raise Failure('name the outbox with --outbox or REPO_OWNER_OUTBOX')
    return name


def ensure_labels(repo, settings):
    for name, description in (
            (settings['pending_label'],
             'An outbound message waiting for the configured approver.'),
            (settings['sent_label'],
             'An outbound message the configured approver approved and the owner posted.')):
        try:
            gh('label', 'create', name, '-R', repo, '--color', 'fbca04',
               '--description', description)
        except Failure:
            pass


def draft(args, settings):
    repo = outbox(args, settings)
    login = gh('api', 'user', '--jq', '.login').strip()
    if login == settings['approver']:
        print(f'outbound.py: warning: acting login {login} is also the configured approver',
              file=sys.stderr)
    text = Path(args.text_file).read_text(encoding='utf-8').rstrip('\n')
    digest = sha(text)
    title = args.title or text.strip().split('\n')[0].lstrip('# ').strip() or 'Outbound message'
    body = TEMPLATE.read_text(encoding='utf-8')
    for old, new in (
            ('<target>', args.target),
            ('<URL or owner/repo>', args.target),
            ('<open-issue or comment or reply>', args.action),
            ('<the title for an open issue, or none>', title if args.action == 'open-issue'
             else 'none'),
            ('<the reason for this message>', args.why),
            ('<sha256 of the exact text>', digest),
            ('<the exact text the configured approver reviews and approves>', text)):
        body = body.replace(old, new)
    ensure_labels(repo, settings)
    url = gh('issue', 'create', '-R', repo, '--title', f'Outbound: {args.target}',
             '--label', settings['pending_label'], '--body-file', '-', input_text=body).strip()
    print(f'{url}\nhash {digest}')
    return 0


def fetch(repo, entry):
    out = gh('issue', 'view', str(entry), '-R', repo, '--json', 'number,body,comments,labels')
    return json.loads(out)


def post(args, settings):
    repo = outbox(args, settings)
    issue = fetch(repo, args.entry)
    fields = parse_entry(issue['body'])
    digest = fields['hash']
    if sha(fields['text']) != digest:
        raise Failure(f'entry {args.entry}: the text no longer hashes to {digest}; draft again')
    found = approval(issue.get('comments', []), digest, args.approver)
    if found is None:
        raise Failure(f'entry {args.entry}: no "Approved: {digest}" comment by '
                      f'{args.approver}; nothing was posted')
    if fields['posted'] not in ('', '-'):
        raise Failure(f'entry {args.entry}: already posted at {fields["posted"]}')
    owner, name, number = parse_target(fields['target'])
    if fields['action'] == 'open-issue':
        if number is not None:
            raise Failure('open-issue needs a repository target, not an issue URL')
        url = gh('issue', 'create', '-R', f'{owner}/{name}', '--title', fields['title'],
                 '--body-file', '-', input_text=fields['text']).strip()
    else:
        if number is None:
            raise Failure(f'{fields["action"]} needs an issue or pull request number')
        url = gh('api', '-X', 'POST', f'repos/{owner}/{name}/issues/{number}/comments',
                 '-f', f'body={fields["text"]}').strip()
        try:
            url = json.loads(url).get('html_url', url)
        except ValueError:
            pass
    body = (issue['body']
            .replace('**Approval:** pending', f'**Approval:** approved by {args.approver} at {now()}')
            .replace('**Posted:** -', f'**Posted:** {url}'))
    gh('issue', 'edit', str(args.entry), '-R', repo, '--body-file', '-', input_text=body)
    gh('issue', 'edit', str(args.entry), '-R', repo, '--add-label', settings['sent_label'],
       '--remove-label', settings['pending_label'])
    gh('issue', 'comment', str(args.entry), '-R', repo, '--body', f'Posted: {url}')
    print(url)
    return 0


def audit(args, settings):
    repo = outbox(args, settings)
    out = gh('issue', 'list', '-R', repo, '--state', 'open', '--json',
             'number,title,body,labels,comments,createdAt', '--limit', '200')
    entries = json.loads(out or '[]')
    bad = 0
    for issue in entries:
        labels = {label['name'] for label in issue.get('labels', [])}
        if settings['pending_label'] in labels:
            print(f'pending #{issue["number"]} {issue["title"]} opened {issue["createdAt"]}')
        if settings['sent_label'] in labels:
            fields = parse_entry(issue['body'])
            if approval(issue.get('comments', []), fields['hash'], args.approver) is None:
                print(f'sent without approval #{issue["number"]} {issue["title"]}')
                bad += 1
    if bad:
        return 1
    print('audit: every sent entry has an approval')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    sub = parser.add_subparsers(dest='command')
    d = sub.add_parser('draft', add_help=False)
    d.add_argument('--target', required=True)
    d.add_argument('--action', required=True, choices=('open-issue', 'comment', 'reply'))
    d.add_argument('--why', required=True)
    d.add_argument('--text-file', required=True)
    d.add_argument('--title')
    d.add_argument('--outbox')
    p = sub.add_parser('post', add_help=False)
    p.add_argument('entry', type=int)
    p.add_argument('--outbox')
    p.add_argument('--approver')
    a = sub.add_parser('audit', add_help=False)
    a.add_argument('--outbox')
    a.add_argument('--approver')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    if not args.command:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        settings = config.load()['outbox']
        if args.command in ('post', 'audit') and args.approver is None:
            args.approver = settings['approver']
        return {'draft': draft, 'post': post, 'audit': audit}[args.command](args, settings)
    except Failure as err:
        print(f'outbound.py: {err}', file=sys.stderr)
        return 1


def selftest():
    settings = config.load(env={})['outbox']
    text = '# A title\n\nBody line.\n'
    digest = sha(text)
    body = (f'# Outbound: o/r\n\n**Target:** o/r\n\n**Action:** comment\n\n'
            f'**Title:** none\n\n**Why:** because\n\n**Hash:** {digest}\n\n'
            f'**Approval:** pending\n\n**Posted:** -\n\n## Exact text\n\n{text}')
    fields = parse_entry(body)
    comments = [
        {'author': {'login': 'someone'}, 'body': f'Approved: {digest}'},
        {'author': {'login': 'calef'}, 'body': f'Approved: {digest}'},
    ]
    wrong = [{'author': {'login': 'calef'}, 'body': 'Approved: ' + '0' * 64}]
    cases = [
        ('target url', parse_target('https://github.com/o/r/issues/5'), ('o', 'r', 5)),
        ('target hash', parse_target('o/r#7'), ('o', 'r', 7)),
        ('target repo', parse_target('o/r'), ('o', 'r', None)),
        ('parse hash', fields['hash'], digest),
        ('parse text', fields['text'], text.rstrip('\n')),
        ('parse action', fields['action'], 'comment'),
        ('approval found', approval(comments, digest, 'calef') is not None, True),
        ('approval ignores another author', approval(comments[:1], digest, 'calef') is None, True),
        ('approval rejects another hash', approval(wrong, digest, 'calef') is None, True),
        ('hash stable', sha('x'), sha('x')),
        ('default outbox repository', settings['repository'], ''),
        ('default approver', settings['approver'], 'partsfoundry-smelter[bot]'),
        ('default pending label', settings['pending_label'], 'outbound-pending'),
        ('default sent label', settings['sent_label'], 'outbound-sent'),
    ]

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    class Args:
        outbox = None

    cases.append(('empty default outbox requires a name',
                  error_of(lambda: outbox(Args(), settings, env={})),
                  'name the outbox with --outbox or REPO_OWNER_OUTBOX'))
    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[outbox]\nrepository = "o/out"\napprover = "alice"\n'
                    'pending_label = "outbound-waiting"\nsent_label = "outbound-done"\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': override_path})['outbox']
        cases += [
            ('override outbox repository', alt['repository'], 'o/out'),
            ('override approver', alt['approver'], 'alice'),
            ('override pending label', alt['pending_label'], 'outbound-waiting'),
            ('override sent label', alt['sent_label'], 'outbound-done'),
            ('config supplies the outbox', outbox(Args(), alt, env={}), 'o/out'),
            ('environment outbox wins over config',
             outbox(Args(), alt, env={'REPO_OWNER_OUTBOX': 'env/out'}), 'env/out'),
            ('flag outbox wins over environment',
             outbox(type('Flag', (), {'outbox': 'flag/out'})(), alt,
                    env={'REPO_OWNER_OUTBOX': 'env/out'}), 'flag/out'),
        ]

        def run_draft(approver, login):
            text_path = os.path.join(tmp, f'text-{login}.txt')
            with open(text_path, 'w', encoding='utf-8') as f:
                f.write('# Title\n\nBody.\n')
            calls = []

            def fake_gh(*args, input_text=None):
                calls.append(args)
                if args[:2] == ('api', 'user'):
                    return login + '\n'
                if args[:2] == ('issue', 'create'):
                    return 'https://github.com/o/r/issues/1\n'
                return ''

            class DraftArgs:
                target = 'o/r#1'
                action = 'comment'
                why = 'because'
                title = None
                outbox = 'o/r'
                text_file = text_path

            saved = gh
            globals()['gh'] = fake_gh
            out = io.StringIO()
            err = io.StringIO()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = draft(DraftArgs(), dict(settings, approver=approver))
            finally:
                globals()['gh'] = saved
            return rc, out.getvalue(), err.getvalue(), calls

        rc_same, _, err_same, calls_same = run_draft('calef', 'calef')
        rc_other, _, err_other, _ = run_draft('calef', 'other')
        cases += [
            ('draft warns when approver equals acting login',
             (rc_same,
              'warning: acting login calef is also the configured approver' in err_same),
             (0, True)),
            ('draft stays silent on a different acting login',
             (rc_other, 'warning' in err_other), (0, False)),
            ('draft checks the acting login',
             ('api', 'user', '--jq', '.login') in calls_same, True),
        ]
        post_text = '# A title\n\nBody line.'
        new_text = '# A title\n\nAnother line.'

        def entry_of(target, action):
            text_path = os.path.join(tmp, 'post.txt')
            with open(text_path, 'w', encoding='utf-8') as f:
                f.write(post_text + '\n')
            bodies = []

            def fake_gh(*args, input_text=None):
                if args[:2] == ('issue', 'create'):
                    bodies.append(input_text)
                return 'someone\n' if args[:2] == ('api', 'user') else ''

            values = {'target': target, 'action': action, 'why': 'because', 'title': None,
                      'outbox': 'o/out', 'text_file': text_path}
            saved = gh
            globals()['gh'] = fake_gh
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    draft(type('DraftArgs', (), values)(), settings)
            finally:
                globals()['gh'] = saved
            return bodies[0]

        def run_post(entry, comments, fail=None):
            calls = []

            def fake_gh(*args, input_text=None):
                calls.append((args, input_text))
                if fail is not None and fail(args):
                    raise Failure('the write failed')
                if args[:2] == ('issue', 'view'):
                    return json.dumps({'body': entry, 'comments': comments})
                if args[:2] == ('issue', 'create'):
                    return 'https://github.com/o/r/issues/6\n'
                if args[:3] == ('api', '-X', 'POST'):
                    return json.dumps(
                        {'html_url': 'https://github.com/o/r/issues/5#issuecomment-1'})
                return ''

            values = {'entry': 9, 'outbox': 'o/out', 'approver': 'calef'}
            saved = gh
            globals()['gh'] = fake_gh
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    rc = post(type('PostArgs', (), values)(), settings)
            except Failure as err:
                rc = str(err)
            finally:
                globals()['gh'] = saved
            return rc, out.getvalue(), [c for c in calls if c[0][:2] != ('issue', 'view')]

        def approved(value, login='calef'):
            return [{'author': {'login': login}, 'body': f'Approved: {value}'}]

        old, new = sha(post_text), sha(new_text)
        comment = entry_of('o/r#5', 'comment')
        url = 'https://github.com/o/r/issues/5#issuecomment-1'
        write = (('api', '-X', 'POST', 'repos/o/r/issues/5/comments', '-f',
                  f'body={post_text}'), None)
        rc, out, calls = run_post(comment, approved(old))
        edited = str(calls[1][1]) if len(calls) > 1 else ''
        cases += [
            ('post comment: exit and output', (rc, out), (0, url + '\n')),
            ('post comment: the first call writes the exact text', calls[:1], [write]),
            ('post comment: the entry records the approval and the URL',
             (calls[1][0] if len(calls) > 1 else None,
              '**Approval:** approved by calef at ' in edited,
              f'**Posted:** {url}' in edited),
             (('issue', 'edit', '9', '-R', 'o/out', '--body-file', '-'), True, True)),
            ('post comment: labels, then the comment on the entry', calls[2:],
             [(('issue', 'edit', '9', '-R', 'o/out', '--add-label', 'outbound-sent',
                '--remove-label', 'outbound-pending'), None),
              (('issue', 'comment', '9', '-R', 'o/out', '--body', f'Posted: {url}'), None)]),
        ]
        rc, _, calls = run_post(entry_of('o/r', 'open-issue'), approved(old))
        cases.append(('post open-issue: the title and the exact text', (rc, calls[:1]),
                      (0, [(('issue', 'create', '-R', 'o/r', '--title', 'A title',
                             '--body-file', '-'), post_text)])))

        def unapproved(value):
            return f'entry 9: no "Approved: {value}" comment by calef; nothing was posted'

        stale = f'entry 9: the text no longer hashes to {old}; draft again'
        posted = comment.replace('**Posted:** -', f'**Posted:** {url}')
        for label, entry, comments, message in (
                ('post refuses with no approval', comment, [], unapproved(old)),
                ('post refuses an approval by another login', comment,
                 approved(old, 'someone'), unapproved(old)),
                ('post refuses an approval of another hash', comment, approved('0' * 64),
                 unapproved(old)),
                ('post refuses text edited after the approval',
                 comment.replace(post_text, new_text), approved(old), stale),
                ('post refuses a new hash under the old approval',
                 comment.replace(post_text, new_text).replace(old, new), approved(old),
                 unapproved(new)),
                ('post refuses an entry already posted', posted, approved(old),
                 f'entry 9: already posted at {url}'),
                ('post refuses open-issue on an issue URL',
                 entry_of('https://github.com/o/r/issues/5', 'open-issue'), approved(old),
                 'open-issue needs a repository target, not an issue URL'),
                ('post refuses a comment on a repository', entry_of('o/r', 'comment'),
                 approved(old), 'comment needs an issue or pull request number')):
            cases.append((label, run_post(entry, comments), (message, '', [])))
        cases.append(('post leaves the entry alone when the write fails',
                      run_post(comment, approved(old), fail=lambda args: args[0] == 'api'),
                      ('the write failed', '', [write])))
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[outbox]\napprover = [\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'outbound.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'outbound.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
