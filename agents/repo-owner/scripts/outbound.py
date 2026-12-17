#!/usr/bin/env python3
"""Draft, approve and post correspondence with a third-party repository.

    outbound.py draft --target <URL or owner/repo> --action open-issue|comment|reply \
        --why TEXT --text-file PATH [--title TEXT] [--outbox OWNER/REPO]
    outbound.py post <entry> [--outbox OWNER/REPO] [--approver LOGIN]
    outbound.py audit [--outbox OWNER/REPO] [--approver LOGIN]
    outbound.py --selftest

The repo owner never opens, comments on or replies to a third-party issue directly. It drafts one
entry in a private outbox repository. The architect reviews the exact text and comments
`Approved: <hash>`. `post` refuses without that comment from the approver, and refuses when the
text no longer hashes to the approved value.

The outbox repository is named by `--outbox` or `REPO_OWNER_OUTBOX`. The pilot has the architect run
`post`, because the agent and the architect share one GitHub login; a bot identity is the durable
fix.

Exit 0 on success, 1 when the approval is missing or the call fails, 2 on bad usage.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'outbound.md'
PENDING = 'outbound-pending'
SENT = 'outbound-sent'
DEFAULT_APPROVER = 'calef'
FULL = re.compile(r'(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
                  r'(?:/(?:issues|pull)/|#)([0-9]+)')
REPO = re.compile(r'^(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$')
APPROVED = re.compile(r'^\s*Approved:\s*([0-9a-f]{64})\s*$', re.I)


class Failure(Exception):
    pass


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


def outbox(args):
    name = args.outbox or os.environ.get('REPO_OWNER_OUTBOX')
    if not name:
        raise Failure('name the outbox with --outbox or REPO_OWNER_OUTBOX')
    return name


def ensure_labels(repo):
    for name, description in (
            (PENDING, 'An outbound message waiting for the architect.'),
            (SENT, 'An outbound message the architect approved and the owner posted.')):
        try:
            gh('label', 'create', name, '-R', repo, '--color', 'fbca04',
               '--description', description)
        except Failure:
            pass


def draft(args):
    repo = outbox(args)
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
            ('<the exact text the architect reviews and approves>', text)):
        body = body.replace(old, new)
    ensure_labels(repo)
    url = gh('issue', 'create', '-R', repo, '--title', f'Outbound: {args.target}',
             '--label', PENDING, '--body-file', '-', input_text=body).strip()
    print(f'{url}\nhash {digest}')
    return 0


def fetch(repo, entry):
    out = gh('issue', 'view', str(entry), '-R', repo, '--json', 'number,body,comments,labels')
    return json.loads(out)


def post(args):
    repo = outbox(args)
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
    gh('issue', 'edit', str(args.entry), '-R', repo, '--add-label', SENT,
       '--remove-label', PENDING)
    gh('issue', 'comment', str(args.entry), '-R', repo, '--body', f'Posted: {url}')
    print(url)
    return 0


def audit(args):
    repo = outbox(args)
    out = gh('issue', 'list', '-R', repo, '--state', 'open', '--json',
             'number,title,body,labels,comments,createdAt', '--limit', '200')
    entries = json.loads(out or '[]')
    bad = 0
    for issue in entries:
        labels = {label['name'] for label in issue.get('labels', [])}
        if PENDING in labels:
            print(f'pending #{issue["number"]} {issue["title"]} opened {issue["createdAt"]}')
        if SENT in labels:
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
    p.add_argument('--approver', default=DEFAULT_APPROVER)
    a = sub.add_parser('audit', add_help=False)
    a.add_argument('--outbox')
    a.add_argument('--approver', default=DEFAULT_APPROVER)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    if not args.command:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        return {'draft': draft, 'post': post, 'audit': audit}[args.command](args)
    except Failure as err:
        print(f'outbound.py: {err}', file=sys.stderr)
        return 1


def selftest():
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
    ]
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
