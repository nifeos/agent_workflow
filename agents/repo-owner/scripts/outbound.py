#!/usr/bin/env python3
"""Draft, approve and post correspondence with a third-party repository.

    outbound.py draft --target <URL or owner/repo> --action open-issue|comment|reply \
        --why TEXT --text-file PATH [--title TEXT] [--outbox OWNER/REPO]
    outbound.py show <entry> [--outbox OWNER/REPO]
    outbound.py post <entry> [--outbox OWNER/REPO] [--approver LOGIN]
    outbound.py audit [--outbox OWNER/REPO] [--approver LOGIN]
    outbound.py --selftest

The repo owner never opens, comments on or replies to a third-party issue directly. It drafts one
entry in a private outbox repository. The configured approver runs `show`, which checks the entry and
prints its hash with the body the hash was computed from, reads that body and comments
`Approved: <hash>` with the hash that `show` printed, never one copied from the entry. The hash and
the approval cover the target, the action, the title and the exact text: a change to any of them, or
to the approval comment, invalidates the approval.
`post` refuses without that comment from the approver, when the four no longer hash to the value in
the entry, when the entry does not have the layout that `draft` writes, and when the entry was
posted before. An entry drafted before the hash covered all four is refused too: draft it again.

The outbox repository is named by `--outbox`, `REPO_OWNER_OUTBOX`, or the configured `[outbox]`
`repository` when that value is not empty. The configured approver must be a different GitHub login
from the owner's for approval to be independent; when they share one login, the approver runs
`post` under their own login and the approval is a pilot-only check. `draft` warns on stderr when
the acting login equals the configured approver. The shipped configuration names the smelter App of the
organization that holds the outbox, so the approval is a dispatch in that repository; whoever starts it
runs `show` first and gives it the hash that `show` printed.

The approval guards against a mistake. It is a boundary only against a session that holds no token
that can start or change a workflow in the outbox's repository, administer it, or write to the
target by itself. `post` refuses an approval comment whose edit time differs from its creation
time. GitHub gives both to the second, so this does not exclude an edit within the same second. An
approval serves for one post, once the entry records it. A session that can edit the entry and edit
or delete comments in the outbox can undo that.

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
import palette  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'outbound.md'
FULL = re.compile(r'(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
                  r'(?:/(?:issues|pull)/|#)([0-9]+)')
REPO = re.compile(r'^(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$')
APPROVED = re.compile(r'^\s*Approved:\s*([0-9a-f]{64})\s*$', re.I)
HASH_PLACEHOLDER = '<sha256 of the target, action, title and exact text>'
LAYOUT = re.compile(
    r'# Outbound: (?P<heading>[^\r\n]+)\n\n\*\*Target:\*\* (?P<target>[^\r\n]+)\n\n'
    r'\*\*Action:\*\* (?P<action>open-issue|comment|reply)\n\n'
    r'\*\*Title:\*\* (?P<title>\S(?:[^\r\n]*\S)?)\n\n\*\*Why:\*\* (?P<why>[^\r\n]+)\n\n'
    r'\*\*Hash:\*\* (?P<hash>[^\r\n]+)\n\n\*\*Approval:\*\* (?P<approval>[^\r\n]+)\n\n'
    r'\*\*Posted:\*\* (?P<posted>[^\r\n]+)\n\n## Exact text\n\n(?P<text>.*)', re.S)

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


def digest_of(fields):
    """The hash an approval names: the target, the action, the title and the exact text."""
    # JSON keeps each value apart, so no part of one can pass for a part of the next.
    return sha(json.dumps(['outbound', fields['target'], fields['action'], fields['title'],
                           fields['text']], ensure_ascii=False))


def parse_target(target):
    """(owner, repo, number or None) from a URL, `owner/repo#N` or `owner/repo`."""
    m = FULL.search(target)
    if m:
        return m.group(1), m.group(2), int(m.group(3))
    m = REPO.match(target)
    if m:
        return m.group(1), m.group(2), None
    raise Failure(f'cannot read the target {target!r}; use owner/repo or an issue URL')


def canonical(target):
    """`owner/repo#N` or `owner/repo`."""
    owner, name, number = parse_target(target)
    return f'{owner}/{name}' if number is None else f'{owner}/{name}#{number}'


def parse_entry(body):
    """The fields of an entry that has exactly the layout `draft` writes."""
    m = LAYOUT.fullmatch(body)
    if m is None or m['heading'] != m['target']:
        raise Failure('the outbox entry does not have the layout that draft writes; draft again')
    out = m.groupdict()
    if out['text'].endswith('\n'):
        out['text'] = out['text'][:-1]
    return out


def set_field(body, name, old, new):
    """Replace the one whole line `**<name>:** <old>`."""
    return re.sub(rf'^\*\*{name}:\*\* {re.escape(old)}$', lambda m: f'**{name}:** {new}', body,
                  count=1, flags=re.M)


def check(entry, fields):
    """Refuse an entry whose hash or target is not the one `draft` writes."""
    if digest_of(fields) != fields['hash']:
        raise Failure(f'entry {entry}: the target, action, title and text do not hash to '
                      f'{fields["hash"]}; draft again (an entry from before the hash covered all '
                      'four is refused too)')
    if fields['target'] != canonical(fields['target']):
        raise Failure(f'entry {entry}: the target is not in the form owner/repo or '
                      'owner/repo#N; draft again')


def comments_of(repo, entry):
    """Every comment on the entry, in the REST shape."""
    out = gh('api', '--paginate', '--slurp', f'repos/{repo}/issues/{entry}/comments?per_page=100')
    return [comment for page in json.loads(out) for comment in page]


def approval(comments, digest, approver):
    for comment in comments:
        author = (comment.get('user') or {}).get('login')
        if author != approver:
            continue
        created = comment.get('created_at')
        if not created or created != comment.get('updated_at'):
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
    for name, shipped, description in (
            (settings['pending_label'], 'outbound-pending',
             'An outbound message waiting for the configured approver.'),
            (settings['sent_label'], 'outbound-sent',
             'An outbound message the configured approver approved and the owner posted.')):
        palette.ensure(gh, repo, name, palette.color(shipped), description)


def draft(args, settings):
    repo = outbox(args, settings)
    if any(end in (value or '') for value in (args.title, args.why) for end in '\r\n'):
        raise Failure('the title and the reason are one line each')
    target = canonical(args.target)
    text = Path(args.text_file).read_text(encoding='utf-8').rstrip('\n')
    title = args.title or text.strip().split('\n')[0].lstrip('# ').strip() or 'Outbound message'
    values = {
        '<target>': target,
        '<URL or owner/repo>': target,
        '<open-issue or comment or reply>': args.action,
        '<the title for an open issue, or none>': title if args.action == 'open-issue' else 'none',
        '<the reason for this message>': args.why,
        '<the exact text the configured approver reviews and approves>': text,
    }
    # One pass, so that a placeholder inside a value stays as it was written.
    body = re.sub('|'.join(map(re.escape, values)), lambda m: values[m.group()],
                  TEMPLATE.read_text(encoding='utf-8'))
    # The hash comes from the same reading of the body that `post` makes.
    digest = digest_of(parse_entry(body))
    body = set_field(body, 'Hash', HASH_PLACEHOLDER, digest)
    login = gh('api', 'user', '--jq', '.login').strip()
    if login == settings['approver']:
        print(f'outbound.py: warning: acting login {login} is also the configured approver',
              file=sys.stderr)
    ensure_labels(repo, settings)
    url = gh('issue', 'create', '-R', repo, '--title', f'Outbound: {target}',
             '--label', settings['pending_label'], '--body-file', '-', input_text=body).strip()
    print(f'{url}\nhash {digest}')
    return 0


def fetch(repo, entry):
    out = gh('issue', 'view', str(entry), '-R', repo, '--json', 'number,body,labels')
    return json.loads(out)


def visible(text):
    """`text` with every character but printable ASCII, a line feed and a tab as its escape, so
    that none is invisible and none hides another."""
    return ''.join(
        c if ' ' <= c <= '~' or c in '\n\t' else c.encode('unicode_escape').decode('ascii')
        for c in text)


def show(args, settings):
    repo = outbox(args, settings)
    issue = fetch(repo, args.entry)
    fields = parse_entry(issue['body'])
    check(args.entry, fields)
    print(f'hash {digest_of(fields)}\n\n{visible(issue["body"])}')
    return 0


def post(args, settings):
    repo = outbox(args, settings)
    issue = fetch(repo, args.entry)
    fields = parse_entry(issue['body'])
    check(args.entry, fields)
    digest = fields['hash']
    comments = comments_of(repo, args.entry)
    found = approval(comments, digest, args.approver)
    if found is None:
        raise Failure(f'entry {args.entry}: no "Approved: {digest}" comment by '
                      f'{args.approver}; nothing was posted')
    if fields['posted'] != '-':
        raise Failure(f'entry {args.entry}: already posted at {fields["posted"]}')
    if any((comment.get('body') or '').startswith('Posted: ') for comment in comments):
        raise Failure(f'entry {args.entry}: a comment says that it was already posted; draft '
                      'again to send it once more')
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
    body = set_field(issue['body'], 'Approval', fields['approval'],
                     f'approved by {args.approver} at {now()}')
    body = set_field(body, 'Posted', '-', url)
    # The comment comes first: it alone makes a second `post` refuse.
    try:
        gh('issue', 'comment', str(args.entry), '-R', repo, '--body', f'Posted: {url}')
        gh('issue', 'edit', str(args.entry), '-R', repo, '--body-file', '-', input_text=body)
        gh('issue', 'edit', str(args.entry), '-R', repo, '--add-label', settings['sent_label'],
           '--remove-label', settings['pending_label'])
    except Failure as err:
        raise Failure(f'entry {args.entry}: posted at {url}, but recording it on the entry failed: '
                      f'{err}; do not post it again') from err
    print(url)
    return 0


def audit(args, settings):
    repo = outbox(args, settings)
    out = gh('issue', 'list', '-R', repo, '--state', 'open', '--json',
             'number,title,body,labels,createdAt', '--limit', '200')
    entries = json.loads(out or '[]')
    bad = 0
    for issue in entries:
        labels = {label['name'] for label in issue.get('labels', [])}
        title = visible(issue['title'])
        if settings['pending_label'] in labels and settings['sent_label'] not in labels:
            try:
                check(issue['number'], parse_entry(issue['body']))
            except Failure as err:
                print(f'pending but changed #{issue["number"]} {title}: {visible(str(err))}')
                bad += 1
                continue
            print(f'pending #{issue["number"]} {title} opened {issue["createdAt"]}')
        if settings['sent_label'] in labels:
            try:
                fields = parse_entry(issue['body'])
                check(issue['number'], fields)
            except Failure as err:
                print(f'sent but changed #{issue["number"]} {title}: {visible(str(err))}')
                bad += 1
                continue
            comments = comments_of(repo, issue['number'])
            if approval(comments, fields['hash'], args.approver) is None:
                print(f'sent without approval #{issue["number"]} {title}')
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
    s = sub.add_parser('show', add_help=False)
    s.add_argument('entry', type=int)
    s.add_argument('--outbox')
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
        commands = {'draft': draft, 'show': show, 'post': post, 'audit': audit}
        return commands[args.command](args, settings)
    except Failure as err:
        print(f'outbound.py: {visible(str(err))}', file=sys.stderr)
        return 1


def selftest():
    settings = config.load(env={})['outbox']
    text = '# A title\n\nBody line.\n'
    digest = sha(text)
    body = (f'# Outbound: o/r\n\n**Target:** o/r\n\n**Action:** comment\n\n'
            f'**Title:** none\n\n**Why:** because\n\n**Hash:** {digest}\n\n'
            f'**Approval:** pending\n\n**Posted:** -\n\n## Exact text\n\n{text}')
    fields = parse_entry(body)
    created = '2026-01-01T00:00:00Z'

    def said(body, login='calef', **times):
        return {'user': {'login': login}, 'body': body, 'created_at': created,
                'updated_at': created, **times}

    comments = [said(f'Approved: {digest}', 'someone'), said(f'Approved: {digest}')]
    wrong = [said('Approved: ' + '0' * 64)]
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
        label_calls = [call for call in calls_same if call[:2] == ('label', 'create')]
        cases += [
            ('draft warns when approver equals acting login',
             (rc_same,
              'warning: acting login calef is also the configured approver' in err_same),
             (0, True)),
            ('draft stays silent on a different acting login',
             (rc_other, 'warning' in err_other), (0, False)),
            ('draft checks the acting login',
             ('api', 'user', '--jq', '.login') in calls_same, True),
            ('draft creates its labels with the palette colors',
             [(call[2], call[call.index('--color') + 1]) for call in label_calls],
             [(settings['pending_label'], palette.color('outbound-pending')),
              (settings['sent_label'], palette.color('outbound-sent'))]),
        ]
        post_text = '# A title\n\nBody line.'
        new_text = '# A title\n\nAnother line.'

        def run_draft_of(target, action, why='because', title=None, text=post_text):
            text_path = os.path.join(tmp, 'post.txt')
            with open(text_path, 'w', encoding='utf-8') as f:
                f.write(text + '\n')
            calls = []

            def fake_gh(*args, input_text=None):
                calls.append((args, input_text))
                return 'someone\n' if args[:2] == ('api', 'user') else ''

            values = {'target': target, 'action': action, 'why': why, 'title': title,
                      'outbox': 'o/out', 'text_file': text_path}
            saved = gh
            globals()['gh'] = fake_gh
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = draft(type('DraftArgs', (), values)(), settings)
            except Failure as err:
                rc = str(err)
            finally:
                globals()['gh'] = saved
            return rc, calls

        def created_of(calls):
            for args, body in calls:
                if args[:2] == ('issue', 'create'):
                    return args, body
            return (), ''

        def entry_of(target, action, **more):
            return created_of(run_draft_of(target, action, **more)[1])[1]

        def is_read(args):
            return args[:2] == ('issue', 'view') or args[:3] == ('api', '--paginate', '--slurp')

        def run_post(entry, comments, fail=None, approver='calef'):
            calls = []

            def fake_gh(*args, input_text=None):
                calls.append((args, input_text))
                if fail is not None and fail(args):
                    raise Failure('the write failed')
                if args[:2] == ('issue', 'view'):
                    return json.dumps({'body': entry})
                if args[:3] == ('api', '--paginate', '--slurp'):
                    return json.dumps([comments])
                if args[:2] == ('issue', 'create'):
                    return 'https://github.com/o/r/issues/6\n'
                if args[:3] == ('api', '-X', 'POST'):
                    return json.dumps(
                        {'html_url': 'https://github.com/o/r/issues/5#issuecomment-1'})
                return ''

            values = {'entry': 9, 'outbox': 'o/out', 'approver': approver}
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
            return rc, out.getvalue(), [c for c in calls if not is_read(c[0])]

        def edited_of(calls):
            for args, body in calls:
                if args[:2] == ('issue', 'edit') and '--body-file' in args:
                    return body
            return ''

        def run_show(entry):
            calls = []

            def fake_gh(*args, input_text=None):
                calls.append((args, input_text))
                return json.dumps({'body': entry})

            saved = gh
            globals()['gh'] = fake_gh
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    rc = show(type('ShowArgs', (), {'entry': 9, 'outbox': 'o/out'})(), settings)
            except Failure as err:
                rc = str(err)
            finally:
                globals()['gh'] = saved
            return rc, out.getvalue(), [c for c in calls if not is_read(c[0])]

        def run_main(entry):
            saved = gh
            globals()['gh'] = lambda *args, input_text=None: json.dumps({'body': entry})
            out = io.StringIO()
            err = io.StringIO()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = main(['show', '9', '--outbox', 'o/out'])
            except Exception as raised:  # a case reports it, not a traceback
                rc = repr(raised)
            finally:
                globals()['gh'] = saved
            return rc, out.getvalue(), err.getvalue()

        def run_audit(entry, comments, labels=('outbound-sent',), title='Outbound: o/r#5', more=()):
            calls = []
            issue = {'number': 9, 'title': title, 'body': entry,
                     'labels': [{'name': name} for name in labels], 'createdAt': created}
            issues = [issue] + [dict(issue, number=number, body=body, labels=[{'name': name}])
                                for number, body, name in more]

            def fake_gh(*args, input_text=None):
                calls.append(args)
                if args[:2] == ('issue', 'list'):
                    return json.dumps(issues)
                return json.dumps([comments])

            values = {'outbox': 'o/out', 'approver': 'calef'}
            saved = gh
            globals()['gh'] = fake_gh
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    rc = audit(type('AuditArgs', (), values)(), settings)
            finally:
                globals()['gh'] = saved
            return rc, out.getvalue(), sum(1 for c in calls if c[0] == 'api')

        def held(entry):
            try:
                return parse_entry(entry)['hash']
            except Failure as err:
                return str(err)

        def rehashed(entry):
            return entry.replace(held(entry), digest_of(parse_entry(entry)))

        def approved(value, login='calef', **times):
            return [said(f'Approved: {value}', login, **times)]

        def retarget(entry, target):
            return (entry.replace('# Outbound: o/r#5\n', f'# Outbound: {target}\n')
                    .replace('**Target:** o/r#5\n', f'**Target:** {target}\n'))

        def unapproved(value, approver='calef'):
            return f'entry 9: no "Approved: {value}" comment by {approver}; nothing was posted'

        def stale(value):
            return (f'entry 9: the target, action, title and text do not hash to {value}; draft '
                    'again (an entry from before the hash covered all four is refused too)')

        def refused(message):
            return message, '', []

        layout = 'the outbox entry does not have the layout that draft writes; draft again'
        comment = entry_of('o/r#5', 'comment')
        issue_entry = entry_of('o/r', 'open-issue')
        old = held(comment)
        url = 'https://github.com/o/r/issues/5#issuecomment-1'
        write = (('api', '-X', 'POST', 'repos/o/r/issues/5/comments', '-f',
                  f'body={post_text}'), None)
        rc, out, calls = run_post(comment, approved(old))
        sent = edited_of(calls)
        edited = str(calls[2][1]) if len(calls) > 2 else ''
        cases += [
            ('post comment: exit and output', (rc, out), (0, url + '\n')),
            ('post comment: the first call writes the exact text', calls[:1], [write]),
            ('post comment: the comment on the entry comes first', calls[1:2],
             [(('issue', 'comment', '9', '-R', 'o/out', '--body', f'Posted: {url}'), None)]),
            ('post comment: the entry records the approval and the URL',
             (calls[2][0] if len(calls) > 2 else None,
              '**Approval:** approved by calef at ' in edited,
              f'**Posted:** {url}' in edited),
             (('issue', 'edit', '9', '-R', 'o/out', '--body-file', '-'), True, True)),
            ('post comment: then the labels', calls[3:],
             [(('issue', 'edit', '9', '-R', 'o/out', '--add-label', 'outbound-sent',
                '--remove-label', 'outbound-pending'), None)]),
        ]
        rc, _, calls = run_post(issue_entry, approved(held(issue_entry)))
        cases.append(('post open-issue: the title and the exact text', (rc, calls[:1]),
                      (0, [(('issue', 'create', '-R', 'o/r', '--title', 'A title',
                             '--body-file', '-'), post_text)])))

        posted = comment.replace('**Posted:** -', f'**Posted:** {url}')
        changed_text = comment.replace(post_text, new_text)
        new_hash = rehashed(changed_text)
        url_entry = entry_of('https://github.com/o/r/issues/5', 'open-issue')
        repo_entry = entry_of('o/r', 'comment')
        for label, entry, comments, message in (
                ('post refuses with no approval', comment, [], unapproved(old)),
                ('post refuses an approval by another login', comment,
                 approved(old, 'someone'), unapproved(old)),
                ('post refuses an approval of another hash', comment, approved('0' * 64),
                 unapproved(old)),
                ('post refuses text edited after the approval', changed_text, approved(old),
                 stale(old)),
                ('post refuses a new hash under the old approval', new_hash, approved(old),
                 unapproved(held(new_hash))),
                ('post refuses an entry already posted', posted, approved(old),
                 f'entry 9: already posted at {url}'),
                ('post refuses open-issue on an issue URL', url_entry, approved(held(url_entry)),
                 'open-issue needs a repository target, not an issue URL'),
                ('post refuses a comment on a repository', repo_entry, approved(held(repo_entry)),
                 'comment needs an issue or pull request number')):
            cases.append((label, run_post(entry, comments), refused(message)))
        cases.append(('post leaves the entry alone when the write fails',
                      run_post(comment, approved(old),
                               fail=lambda args: args[:3] == ('api', '-X', 'POST')),
                      ('the write failed', '', [write])))

        text_only = comment.replace(old, sha(post_text))
        long_target = retarget(comment, 'https://github.com/o/r/issues/5')
        long_target = rehashed(long_target)
        hidden = comment.replace('**Target:** o/r#5',
                                 '<!--\n**Target:** x/y#1\n-->\n\n**Target:** o/r#5')
        no_created = approved(old)
        del no_created[0]['created_at']
        for label, entry, comments, message in (
                ('post refuses another repository after the approval',
                 retarget(comment, 'x/y#5'), approved(old), stale(old)),
                ('post refuses another number after the approval',
                 retarget(comment, 'o/r#6'), approved(old), stale(old)),
                ('post refuses an action changed after the approval',
                 comment.replace('**Action:** comment', '**Action:** reply'), approved(old),
                 stale(old)),
                ('post refuses a title changed after the approval',
                 issue_entry.replace('**Title:** A title', '**Title:** Another title'),
                 approved(held(issue_entry)), stale(held(issue_entry))),
                ('post refuses the hash of the text alone', text_only,
                 approved(sha(post_text)), stale(sha(post_text))),
                ('post refuses a target that is not canonical', long_target,
                 approved(held(long_target)),
                 'entry 9: the target is not in the form owner/repo or owner/repo#N; draft again'),
                ('post refuses a target hidden in an HTML comment', hidden, approved(old),
                 layout),
                ('post refuses an edited approval', comment,
                 approved(old, updated_at='2026-01-01T00:00:01Z'), unapproved(old)),
                ('post refuses an approval with no creation time', comment, no_created,
                 unapproved(old)),
                ('post refuses an entry that a comment says was posted', comment,
                 approved(old) + [said(f'Posted: {url}')],
                 'entry 9: a comment says that it was already posted; draft again to send it '
                 'once more'),
                ('post refuses a heading that differs from the target',
                 comment.replace('# Outbound: o/r#5\n', '# Outbound: x/y#1\n'), approved(old),
                 layout)):
            cases.append((label, run_post(entry, comments), refused(message)))

        bot = 'partsfoundry-smelter[bot]'
        cases.append(('post refuses the approver login without [bot]',
                      run_post(comment, approved(old, 'partsfoundry-smelter'), approver=bot),
                      refused(unapproved(old, bot))))
        rc, _, calls = run_post(comment, approved(old, bot), approver=bot)
        cases.append(('post finds an approval by an App', (rc, calls[:1]), (0, [write])))

        args, long_body = created_of(run_draft_of('https://github.com/o/r/issues/5',
                                                  'comment')[1])
        cases.append(('draft writes the canonical target',
                      (long_body.split('\n')[0], '\n**Target:** o/r#5\n' in long_body,
                       args[4:6]),
                      ('# Outbound: o/r#5', True, ('--title', 'Outbound: o/r#5'))))
        cases += [
            ('draft refuses a title with a line break',
             run_draft_of('o/r', 'open-issue', title='One\nTwo'),
             ('the title and the reason are one line each', [])),
            ('draft refuses a title of one space',
             run_draft_of('o/r', 'open-issue', title=' '), (layout, [])),
            ('draft takes the first line for an empty title',
             '\n**Title:** A title\n' in entry_of('o/r', 'open-issue', title=''), True),
        ]

        why = f'**Posted:** - **Approval:** pending {HASH_PLACEHOLDER}'
        entry = entry_of('o/r#5', 'comment', why=why)
        rc, _, calls = run_post(entry, approved(held(entry)))
        cases.append(('post serves an approval once when the reason looks like fields',
                      (rc, run_post(edited_of(calls), approved(held(entry)))),
                      (0, refused(f'entry 9: already posted at {url}'))))

        odd_text = f'# A title\n\n**Posted:** -\n{HASH_PLACEHOLDER}'
        odd_title = 'About ## Exact text'
        entry = entry_of('o/r', 'open-issue', title=odd_title, text=odd_text)
        rc, _, calls = run_post(entry, approved(held(entry)))
        cases.append(('post leaves a text that holds "**Posted:** -" as it is',
                      (rc, calls[:1], error_of(lambda: check(9, parse_entry(edited_of(calls))))),
                      (0, [(('issue', 'create', '-R', 'o/r', '--title', odd_title,
                             '--body-file', '-'), odd_text)], None)))

        saved = gh
        globals()['gh'] = lambda *args, input_text=None: json.dumps([[{'id': 1}], [{'id': 2}]])
        try:
            joined = comments_of('o/out', 9)
        finally:
            globals()['gh'] = saved
        cases.append(('comments_of joins two pages', joined, [{'id': 1}, {'id': 2}]))

        cases.append(('audit accepts a sent entry as posted', run_audit(sent, approved(old)),
                      (0, 'audit: every sent entry has an approval\n', 1)))
        cases.append(('audit names a sent entry with another target',
                      run_audit(retarget(sent, 'x/y#5'), approved(old)),
                      (1, 'sent but changed #9 Outbound: o/r#5: ' + stale(old) + '\n', 0)))
        cases.append(('audit refuses an edited approval',
                      run_audit(sent, approved(old, updated_at='2026-01-01T00:00:01Z')),
                      (1, 'sent without approval #9 Outbound: o/r#5\n', 1)))
        cases.append(('show prints the hash and the body of a drafted entry', run_show(comment),
                      (0, f'hash {old}\n\n{comment}\n', [])))
        other_hash = comment.replace(old, held(new_hash))
        cases.append(('show refuses an entry that holds the hash of another message',
                      run_show(other_hash), refused(stale(held(new_hash)))))
        hiding = 'A\t\x1b[2K\rB\u202eC\nD\u200b\ufe0f\U000e0041\u0435E'
        hiding_entry = rehashed(comment.replace(post_text, hiding))
        shown = hiding_entry.replace(
            hiding, 'A\t\\x1b[2K\\rB\\u202eC\nD\\u200b\\ufe0f\\U000e0041\\u0435E')
        cases.append(('show prints what could hide text as escapes', run_show(hiding_entry),
                      (0, f'hash {held(hiding_entry)}\n\n{shown}\n', [])))

        cases.append(('audit names a pending entry that holds the hash of another message',
                      run_audit(other_hash, [], labels=('outbound-pending',)),
                      (1, 'pending but changed #9 Outbound: o/r#5: ' + stale(held(new_hash)) + '\n',
                       0)))
        cases.append(('audit accepts a pending entry as drafted',
                      run_audit(comment, [], labels=('outbound-pending',)),
                      (0, f'pending #9 Outbound: o/r#5 opened {created}\n'
                          'audit: every sent entry has an approval\n', 0)))

        note = ('issue', 'comment', '9', '-R', 'o/out', '--body', f'Posted: {url}')
        unrecorded = (f'entry 9: posted at {url}, but recording it on the entry failed: the write '
                      'failed; do not post it again')
        for record, fails, count in (
                ('comment', lambda args: args[:2] == ('issue', 'comment'), 2),
                ('body edit', lambda args: args[:2] == ('issue', 'edit') and '--body-file' in args,
                 3),
                ('labels', lambda args: '--add-label' in args, 4)):
            rc, out, calls = run_post(comment, approved(old), fail=fails)
            cases.append((f'post says that it posted when the {record} fails',
                          (rc, out, calls[:2], len(calls)),
                          (unrecorded, '', [write, (note, None)], count)))

        cases.append(('main prints a refusal with no character raw',
                      run_main(comment.replace(old, '\x1b[2J\u202e')),
                      (1, '', 'outbound.py: ' + stale('\\x1b[2J\\u202e') + '\n')))
        cases.append(('main shows an entry as drafted', run_main(comment),
                      (0, f'hash {old}\n\n{comment}\n', '')))
        cases.append(('audit prints a title with no character raw',
                      run_audit(other_hash, [], labels=('outbound-pending',),
                                title='Outbound: \u202eo/r#5'),
                      (1, 'pending but changed #9 Outbound: \\u202eo/r#5: '
                          + stale(held(new_hash)) + '\n', 0)))
        cases.append(('audit judges an entry with both labels once',
                      run_audit(other_hash, [], labels=('outbound-pending', 'outbound-sent')),
                      (1, 'sent but changed #9 Outbound: o/r#5: ' + stale(held(new_hash)) + '\n',
                       0)))

        raw = comment.replace(old, '\x1b[2J\u202e')
        for label, entry, name in (
                ('a pending entry', comment, 'outbound-pending'),
                ('a changed pending entry', raw, 'outbound-pending'),
                ('a changed sent entry', raw, 'outbound-sent'),
                ('a sent entry without approval', sent, 'outbound-sent')):
            _, out, _ = run_audit(entry, [], labels=(name,), title='Outbound: \u202eo/r#5')
            cases.append((f'audit prints {label} with no character raw',
                          ('#9 Outbound: \\u202eo/r#5' in out, out == visible(out)), (True, True)))

        cases.append(('audit goes on after a changed entry',
                      run_audit(other_hash, [],
                                more=((10, other_hash, 'outbound-pending'),
                                      (11, comment, 'outbound-pending'))),
                      (1, f'sent but changed #9 Outbound: o/r#5: {stale(held(new_hash))}\n'
                          'pending but changed #10 Outbound: o/r#5: '
                          + stale(held(new_hash)).replace('entry 9:', 'entry 10:') + '\n'
                          f'pending #11 Outbound: o/r#5 opened {created}\n', 0)))

        entry = entry_of('o/r#5', 'comment', text='A\n\n**Approval:** pending').replace(
            '**Approval:** pending\n\n**Posted:**', '**Approval:** none\n\n**Posted:**')
        rc, _, calls = run_post(entry, approved(held(entry)))
        recorded = edited_of(calls)
        cases.append(('post records on the field, not in the text',
                      (rc, error_of(lambda: check(9, parse_entry(recorded))),
                       '**Approval:** approved by' in recorded.split('## Exact text')[0]),
                      (0, None, True)))

        title = '<the reason for this message>'
        entry = entry_of('o/r', 'open-issue', title=title)
        rc, _, calls = run_post(entry, approved(held(entry)))
        cases.append(('post keeps a title that is a placeholder', (rc, calls[:1]),
                      (0, [(('issue', 'create', '-R', 'o/r', '--title', title, '--body-file', '-'),
                            post_text)])))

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
