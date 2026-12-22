#!/usr/bin/env python3
"""Hold one repository's single-threaded lease.

    lease.py status <owner>/<repo>
    lease.py acquire <owner>/<repo> --owner <owner string> [--minutes N]
    lease.py heartbeat <owner>/<repo> --owner <owner string>
    lease.py release <owner>/<repo> --owner <owner string>
    lease.py --selftest

The repo owner is the single-threaded leader of one repository. This script is the mechanism that
keeps one owner at a time: one open issue in the configured `[lease]` repository labeled with the
configured `[lease] label` holds one row per repository, and a row whose heartbeat is inside the
lease minutes is live.

    | repository | owner | since (UTC) | heartbeat (UTC) |

`acquire` refuses a live row held by another owner, takes a stale row over, and gives the same
owner a heartbeat. `heartbeat` refreshes the row and refuses when the row is not yours. `release`
removes it. `status` prints it or `free`.

`acquire`, `heartbeat` and `release` return only after the same read path serves the body
they wrote; a write whose body does not appear is refused.

The lease is a row, not a process. A lead that dies leaves a row that goes stale after the lease
minutes, and the next owner takes it over with a recorded reason. The table survives a worktree,
a machine and a session.

Exit 0 on success, 1 when a live lease is held by another owner or the call fails, 2 on bad usage.
`--selftest` runs the parser and the decisions over fixed tables with no network call.
"""

import argparse
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

HEADER = '| repository | owner | since (UTC) | heartbeat (UTC) |'
RULE = '|---|---|---|---|'
PREAMBLE = """# Repo owners

One repository, one single-threaded owner. This is the lease table the repo-owner role takes before
it works: one row per repository, and the row is live while its heartbeat is inside the lease window
(four hours unless the caller sets another window).

{table}

## What a row means

- `repository` is the GitHub `owner/name`.
- `owner` is the seat's string: the harness, the host and the session or agent id. It names the
  session holding the repository, not a person.
- `since` is when the current lease was taken. `heartbeat` is the last refresh.
- A row whose heartbeat is older than the lease window is stale. The next owner may take it over,
  and `lease.py` records the takeover in its output and the row. A repository with no row is free.
- The lease is a row, not a process: a session that dies leaves a row that ages out, and the next
  owner takes it over with a reason.

## What the owner is

[`agents/repo-owner.md`](https://github.com/nifeos/agent_workflow/blob/main/agents/repo-owner.md)
is the job description. The owner is the repository's single-threaded maintainer of record: it owns
the roadmap and the issue queue, the issue and pull request dependencies, the repository's settings
and its own record, and it delegates execution to lanes. It does not write code and does not merge
by hand.

Each repository's standing report is its pinned issue carrying the configured ledger label
(`labels.ledger`). This table is only the seat; the work is in that ledger and the repository's
issues.

## The scripts

The action scripts are in
[`agents/repo-owner/scripts/`](https://github.com/nifeos/agent_workflow/tree/main/agents/repo-owner/scripts):

- `lease.py` takes, refreshes and releases a row in this table;
- `triage.py` lists the untriaged and claimable issues and sets the configured ready label
  (`labels.primary_ready`) and the configured holds (`labels.holds`);
- `ledger.py` renders and writes the pinned issue carrying the configured ledger label
  (`labels.ledger`);
- `deps.py` reads, checks and migrates the issue and pull request dependency graph;
- `request.py` opens a cross-repository request inside your organization or administration;
- `outbound.py` drafts third-party correspondence for the configured approver's approval;
- `ruling.py` finds trusted `Ruling:` lines on items carrying the architect hold (one of
  `labels.holds`), removes that label and prints the ruling to record;
- `read.py` prints an issue or pull request after `trust.py` accepts it, reads the ledger issue,
  and reads a target repository's `CONTRIBUTING` and issue templates.

The queue rules are
[`skills/queue/SKILL.md`](https://github.com/nifeos/agent_workflow/blob/main/skills/queue/SKILL.md);
the prose rules are
[`skills/writing/SKILL.md`](https://github.com/nifeos/agent_workflow/blob/main/skills/writing/SKILL.md).

## Taking and releasing

```sh
agents/repo-owner/scripts/lease.py status    <owner>/<repo>
agents/repo-owner/scripts/lease.py acquire   <owner>/<repo> --owner '<owner string>'
agents/repo-owner/scripts/lease.py heartbeat <owner>/<repo> --owner '<owner string>'
agents/repo-owner/scripts/lease.py release   <owner>/<repo> --owner '<owner string>'
```

`acquire` refuses a live row held by another owner and takes over a stale one. `heartbeat` refuses
a row that is not yours. `release` removes the row. The table is the only content that changes;
this prose stays.
"""
ROW = re.compile(r'^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$')


Failure = config.Failure

WRITE_ATTEMPTS = 20
WRITE_POLL_SECONDS = 0.5


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def parse_ts(text):
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%MZ').replace(
        tzinfo=datetime.timezone.utc)


def minutes_between(start, end):
    return (parse_ts(end) - parse_ts(start)).total_seconds() / 60


def parse_table(body):
    """The rows of the first table whose header is the lease header."""
    lines = body.split('\n')
    rows = {}
    start = None
    for i, line in enumerate(lines):
        if line.strip() == HEADER:
            start = i
            break
    if start is None:
        return rows
    for line in lines[start + 1:]:
        if not line.lstrip().startswith('|'):
            break
        m = ROW.match(line)
        if not m:
            continue
        cells = [c.strip() for c in m.groups()]
        if cells[0] == '' or set(cells[0]) <= set('-: '):
            continue
        rows[cells[0]] = {'owner': cells[1], 'since': cells[2], 'heartbeat': cells[3]}
    return rows


def render(rows):
    out = [HEADER, RULE]
    for repo in sorted(rows):
        row = rows[repo]
        out.append(f"| {repo} | {row['owner']} | {row['since']} | {row['heartbeat']} |")
    return '\n'.join(out)


def initial_body():
    """The issue body at creation: the description, with the empty table in place."""
    return PREAMBLE.format(table=render({}))


def replace_table(body, rows):
    """The body with its lease table replaced, or the table appended when it has none."""
    lines = body.split('\n')
    start = None
    for i, line in enumerate(lines):
        if line.strip() == HEADER:
            start = i
            break
    if start is None:
        text = body.rstrip('\n')
        return (text + '\n\n' if text else '') + render(rows) + '\n'
    end = start + 1
    while end < len(lines) and lines[end].lstrip().startswith('|'):
        end += 1
    return '\n'.join(lines[:start] + render(rows).split('\n') + lines[end:])


def live(row, at, ttl):
    try:
        age = minutes_between(row['heartbeat'], at)
    except (TypeError, ValueError):
        return False
    return 0 <= age < ttl


def decide(rows, repo, owner, at, ttl):
    """(new rows, message); rows is None when the lease stays with another live owner."""
    row = rows.get(repo)
    if row is None:
        rows[repo] = {'owner': owner, 'since': at, 'heartbeat': at}
        return rows, f'acquire {repo}: free, held by {owner}'
    if row['owner'] == owner:
        rows[repo] = dict(row, heartbeat=at)
        return rows, f'acquire {repo}: heartbeat by {owner}'
    if live(row, at, ttl):
        return None, (f'acquire {repo}: refused, held by {row["owner"]} with heartbeat '
                      f'{row["heartbeat"]} (live for {ttl} minutes)')
    rows[repo] = {'owner': owner, 'since': at, 'heartbeat': at}
    return rows, (f'acquire {repo}: took over from {row["owner"]}, whose heartbeat was '
                  f'{row["heartbeat"]}')


def gh(*args, input_text=None):
    run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def find_issue(lease, create=False):
    repo, label, title = lease['repository'], lease['label'], lease['title']
    out = gh('api', f'repos/{repo}/issues?state=open'
                     f'&labels={urllib.parse.quote(label)}&per_page=10')
    issues = [issue for issue in json.loads(out or '[]')
              if 'pull_request' not in issue]
    if len(issues) > 1:
        raise Failure(f'{len(issues)} open issues are labeled {label}; keep one')
    if issues:
        return issues[0]['number'], issues[0]['body'] or ''
    if not create:
        return None, ''
    try:
        gh('label', 'create', label, '-R', repo, '--color', 'fbca04',
           '--description', 'One row per repository and its single-threaded owner.')
    except Failure:
        pass
    url = gh('issue', 'create', '-R', repo, '--title', title, '--label', label,
             '--body', initial_body()).strip()
    number = url.rstrip('/').rsplit('/', 1)[-1]
    if not number.isdigit():
        raise Failure(f'could not read the new issue number from {url!r}')
    try:
        gh('issue', 'pin', number, '-R', repo)
    except Failure as err:
        print(f'lease: created, not pinned: {err}', file=sys.stderr)
    return int(number), initial_body()


def write_issue(lease, number, body):
    gh('issue', 'edit', str(number), '-R', lease['repository'], '--body-file', '-',
       input_text=body)
    for attempt in range(WRITE_ATTEMPTS):
        if attempt:
            time.sleep(WRITE_POLL_SECONDS)
        seen_number, seen = find_issue(lease)
        if seen_number == number and seen == body:
            return
    raise Failure(
        f'lease issue {lease["repository"]}#{number} did not show the written body')


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('status', 'acquire', 'heartbeat', 'release'))
    parser.add_argument('repo')
    parser.add_argument('--owner')
    parser.add_argument('--minutes', type=int)
    parser.add_argument('--init', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        lease = config.load()['lease']
        if args.minutes is None:
            args.minutes = lease['ttl_minutes']
        number, body = find_issue(lease, create=args.command == 'acquire' or args.init)
        rows = parse_table(body)
        at = now()
        if args.command == 'status':
            row = rows.get(args.repo)
            if row is None:
                print(f'{args.repo}: free')
            else:
                state = 'live' if live(row, at, args.minutes) else 'stale'
                print(f'{args.repo}: {row["owner"]} since {row["since"]}, heartbeat '
                      f'{row["heartbeat"]}, {state}')
            return 0
        if not args.owner:
            print(f'{args.command} needs --owner', file=sys.stderr)
            return 2
        if args.command == 'acquire':
            new_rows, message = decide(rows, args.repo, args.owner, at, args.minutes)
            if new_rows is None:
                print(message, file=sys.stderr)
                return 1
            write_issue(lease, number, replace_table(body, new_rows))
            print(message)
            return 0
        row = rows.get(args.repo)
        if row is None or row['owner'] != args.owner:
            held = 'free' if row is None else row['owner']
            print(f'{args.command} {args.repo}: refused, the lease names {held}', file=sys.stderr)
            return 1
        if args.command == 'heartbeat':
            rows[args.repo] = dict(row, heartbeat=at)
            write_issue(lease, number, replace_table(body, rows))
            print(f'heartbeat {args.repo}: {args.owner} at {at}')
            return 0
        del rows[args.repo]
        write_issue(lease, number, replace_table(body, rows))
        print(f'release {args.repo}: {args.owner} released at {at}')
        return 0
    except Failure as err:
        print(f'lease.py: {err}', file=sys.stderr)
        return 1


def selftest():
    cases = []
    body = ('# Repo owners\n\nSome prose.\n\n' + render({
        'nifeos/nife': {'owner': 'opencode@h/ses_a', 'since': '2026-12-17T00:00Z',
                        'heartbeat': '2026-12-17T01:00Z'},
    }) + '\n\nMore prose.\n')
    rows = parse_table(body)
    cases.append(('parse row', rows['nifeos/nife']['owner'], 'opencode@h/ses_a'))
    cases.append(('replace keeps prose',
                  replace_table(body, rows).startswith('# Repo owners\n\nSome prose.'),
                  True))
    cases.append(('replace round trip', replace_table(body, rows), body))
    fresh, message = decide({}, 'o/r', 'me', '2026-12-17T02:00Z', 60)
    cases.append(('free acquire', (message.startswith('acquire o/r: free'),
                                   fresh['o/r']['owner']), (True, 'me')))
    same, message = decide(rows, 'nifeos/nife', 'opencode@h/ses_a', '2026-12-17T02:00Z', 60)
    cases.append(('same owner heartbeat', message.endswith('heartbeat by opencode@h/ses_a'), True))
    refused, message = decide(rows, 'nifeos/nife', 'other', '2026-12-17T02:00Z', 60)
    cases.append(('live other refuses', (refused is None, 'refused' in message), (True, True)))
    stale, message = decide(rows, 'nifeos/nife', 'other', '2026-12-17T03:00Z', 60)
    cases.append(('stale take over', 'took over' in message, True))
    cases.append(('live at one minute',
                  live({'heartbeat': '2026-12-17T01:00Z'}, '2026-12-17T01:59Z', 60), True))
    cases.append(('stale at sixty',
                  live({'heartbeat': '2026-12-17T01:00Z'}, '2026-12-17T02:00Z', 60), False))
    body = initial_body()
    cases.append(('initial body carries the description', 'single-threaded' in body, True))
    cases.append(('initial body carries the table', HEADER in body, True))
    cases.append(('initial body carries the commands', 'lease.py acquire' in body, True))

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    lease = config.load(env={})['lease']
    cases += [
        ('default lease repository', lease['repository'], 'nifeos/agent_workflow'),
        ('default lease label', lease['label'], 'repo-owners'),
        ('default lease title', lease['title'],
         'Repo owners: the single-threaded lease for each repository'),
        ('default lease ttl', lease['ttl_minutes'], 240),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[lease]\nrepository = "other/repo"\nlabel = "owners"\n'
                    'title = "Other owners"\nttl_minutes = 90\n')
        override = config.load(env={'REPO_OWNER_CONFIG': override_path})['lease']
        cases += [
            ('override repository', override['repository'], 'other/repo'),
            ('override ttl', override['ttl_minutes'], 90),
        ]
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[lease\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))
        unknown_section = os.path.join(tmp, 'unknown-section.toml')
        with open(unknown_section, 'w', encoding='utf-8') as f:
            f.write('[nope]\nx = 1\n')
        error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': unknown_section})) or ''
        cases.append(('unknown section refused',
                      unknown_section in error and 'unknown section [nope]' in error, True))
        unknown_key = os.path.join(tmp, 'unknown-key.toml')
        with open(unknown_key, 'w', encoding='utf-8') as f:
            f.write('[lease]\nbogus = 1\n')
        error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': unknown_key})) or ''
        cases.append(('unknown key refused',
                      unknown_key in error and "unknown key 'bogus' in [lease]" in error, True))
        wrong_type = os.path.join(tmp, 'wrong-type.toml')
        with open(wrong_type, 'w', encoding='utf-8') as f:
            f.write('[lease]\nttl_minutes = "1440"\n')
        error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': wrong_type})) or ''
        cases.append(('wrong type refused',
                      wrong_type in error and 'ttl_minutes' in error, True))
        empty_repository = os.path.join(tmp, 'empty-repository.toml')
        with open(empty_repository, 'w', encoding='utf-8') as f:
            f.write('[lease]\nrepository = ""\n')
        error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': empty_repository})) or ''
        cases.append(('empty lease repository refused',
                      empty_repository in error
                      and 'repository in [lease]' in error
                      and 'non-empty string' in error, True))
        blank_label = os.path.join(tmp, 'blank-label.toml')
        with open(blank_label, 'w', encoding='utf-8') as f:
            f.write('[labels]\nready = ["triaged", "  "]\n')
        error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': blank_label})) or ''
        cases.append(('blank label in a tuple refused',
                      blank_label in error
                      and 'ready in [labels]' in error
                      and 'empty or whitespace-only label' in error, True))
        unknown_route = os.path.join(tmp, 'unknown-route.toml')
        with open(unknown_route, 'w', encoding='utf-8') as f:
            f.write('[models.routes]\nresearcher = "openrouter/x/model"\n')
        error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': unknown_route})) or ''
        cases.append(('unknown route refused',
                      unknown_route in error
                      and "route 'researcher' in [models.routes]" in error
                      and 'junior-engineer' in error
                      and 'repo-owner' in error, True))
        cases.append(('the shipped config resolves to the defaults',
                      config.load(env={}), config.DEFAULTS))
    cases += [
        ('preamble names configured keys',
         all(key in initial_body() for key in (
             '`labels.ledger`', '`labels.primary_ready`', '`labels.holds`')), True),
        ('preamble avoids shipped label names',
         any(token in initial_body() for token in (
             '`repo-ledger`', '`repo-owners`', '`triaged`', '`needs-architect`',
             '`needs-bench`')),
         False),
    ]

    issues = {}
    created = []
    next_number = [1]

    def fake_lease_gh(*args, input_text=None):
        if args[0] == 'api':
            path = args[1]
            query = path.split('?', 1)[1] if '?' in path else ''
            params = dict(part.split('=', 1) for part in query.split('&') if '=' in part)
            label = urllib.parse.unquote(params.get('labels', ''))
            return json.dumps([
                {'number': issue['number'], 'body': issue['body'],
                 'labels': [{'name': name} for name in issue['labels']]}
                for issue in issues.values() if label in issue['labels']])
        if args[:2] == ('label', 'create'):
            return ''
        if args[:2] == ('issue', 'create'):
            repo = args[args.index('-R') + 1]
            title = args[args.index('--title') + 1]
            label = args[args.index('--label') + 1]
            body = args[args.index('--body') + 1] if '--body' in args else input_text or ''
            number = next_number[0]
            next_number[0] += 1
            issues[number] = {'number': number, 'body': body, 'labels': [label]}
            created.append((repo, number, title))
            return f'https://github.com/{repo}/issues/{number}\n'
        if args[:2] == ('issue', 'edit'):
            issues[int(args[2])]['body'] = input_text or ''
            return ''
        if args[:2] == ('issue', 'pin'):
            return ''
        raise AssertionError(args)

    def fake_run(argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(argv)
        return rc, out.getvalue(), err.getvalue()

    saved_gh = gh
    saved_env = os.environ.pop('REPO_OWNER_CONFIG', None)
    lease_cases = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'lease-config.toml')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('[lease]\nrepository = "o/r"\n')
            os.environ['REPO_OWNER_CONFIG'] = path
            globals()['gh'] = fake_lease_gh
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                empty_rc = main(['status', 'o/r'])
            lease_cases.append(('status on a missing lease is free',
                                (empty_rc, out.getvalue(), len(created)),
                                (0, 'o/r: free\n', 0)))
            hb_rc, _, hb_err = fake_run(['heartbeat', 'o/r', '--owner', 'me'])
            rel_rc, _, rel_err = fake_run(['release', 'o/r', '--owner', 'me'])
            lease_cases.append((
                'heartbeat and release on a missing lease refuse',
                (hb_rc, rel_rc,
                 'refused, the lease names free' in hb_err,
                 'refused, the lease names free' in rel_err,
                 len(created)),
                (1, 1, True, True, 0)))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                acquire_rc = main(['acquire', 'o/r', '--owner', 'opencode@h/ses_a'])
            lease_cases.append(('acquire creates the lease issue',
                                (acquire_rc, 'acquire o/r: free' in out.getvalue(),
                                 len(created)), (0, True, 1)))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status_rc = main(['status', 'o/r'])
            lease_cases.append(('status right after acquire sees the row',
                                (status_rc, 'opencode@h/ses_a' in out.getvalue(),
                                 'live' in out.getvalue()), (0, True, True)))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                second_rc = main(['acquire', 'o/r', '--owner', 'other'])
            lease_cases.append(('second acquire does not duplicate the issue',
                                (second_rc, len(created), len(issues)), (1, 1, 1)))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                release_rc = main(['release', 'o/r', '--owner', 'opencode@h/ses_a'])
            lease_cases.append(('release removes the row', release_rc, 0))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                free_rc = main(['status', 'o/r'])
            lease_cases.append(('status after release is free',
                                (free_rc, out.getvalue()), (0, 'o/r: free\n')))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                missing_rc = main(['heartbeat', 'empty/r', '--owner', 'me'])
            lease_cases.append(('heartbeat on a missing row refuses',
                                (missing_rc, 'refused, the lease names free' in err.getvalue()),
                                (1, True)))
    finally:
        globals()['gh'] = saved_gh
        if saved_env is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_env
        else:
            os.environ.pop('REPO_OWNER_CONFIG', None)
    def fake_pr_gh(*args, input_text=None):
        return json.dumps([
            {'number': 99, 'body': 'impostor', 'labels': [{'name': 'repo-owners'}],
             'pull_request': {'url': 'https://example/pull/99'}},
            {'number': 100, 'body': 'the lease', 'labels': [{'name': 'repo-owners'}]},
        ])

    globals()['gh'] = fake_pr_gh
    try:
        chosen = find_issue({'repository': 'o/r', 'label': 'repo-owners', 'title': 't'})
    finally:
        globals()['gh'] = saved_gh
    lease_cases.append(('find_issue skips pull requests', chosen, (100, 'the lease')))

    def fake_pr_only_gh(*args, input_text=None):
        return json.dumps([
            {'number': 99, 'body': 'impostor', 'labels': [{'name': 'repo-owners'}],
             'pull_request': {'url': 'https://example/pull/99'}},
        ])

    globals()['gh'] = fake_pr_only_gh
    try:
        none_chosen = find_issue(
            {'repository': 'o/r', 'label': 'repo-owners', 'title': 't'})
    finally:
        globals()['gh'] = saved_gh
    lease_cases.append(('find_issue on a pull-request-only label is absent',
                        none_chosen, (None, '')))

    cases += lease_cases

    def write_case_gh(stale_once, apply_edit):
        state = {'issues': {}, 'created': [], 'reads': [], 'stale_served': False,
                 'stale_pending': False, 'pre_edit': '', 'next_number': 1}

        def fake(*args, input_text=None):
            if args[0] == 'api':
                path = args[1]
                query = path.split('?', 1)[1] if '?' in path else ''
                params = dict(part.split('=', 1) for part in query.split('&') if '=' in part)
                label = urllib.parse.unquote(params.get('labels', ''))
                served = []
                for issue in state['issues'].values():
                    if label not in issue['labels']:
                        continue
                    body = state['pre_edit'] if state['stale_pending'] else issue['body']
                    served.append((issue['number'], body, issue['labels']))
                if served and state['stale_pending']:
                    state['stale_pending'] = False
                    state['stale_served'] = True
                state['reads'] += [body for _, body, _ in served]
                return json.dumps([
                    {'number': number, 'body': body,
                     'labels': [{'name': name} for name in labels]}
                    for number, body, labels in served])
            if args[:2] == ('label', 'create'):
                return ''
            if args[:2] == ('issue', 'create'):
                repo = args[args.index('-R') + 1]
                title = args[args.index('--title') + 1]
                label = args[args.index('--label') + 1]
                body = args[args.index('--body') + 1] if '--body' in args else input_text or ''
                number = state['next_number']
                state['next_number'] += 1
                state['issues'][number] = {'number': number, 'body': body,
                                           'labels': [label]}
                state['created'].append((repo, number, title))
                return f'https://github.com/{repo}/issues/{number}\n'
            if args[:2] == ('issue', 'edit'):
                number = int(args[2])
                state['pre_edit'] = state['issues'][number]['body']
                if apply_edit:
                    state['issues'][number]['body'] = input_text or ''
                state['reads'] = []
                if stale_once:
                    state['stale_pending'] = True
                return ''
            if args[:2] == ('issue', 'pin'):
                return ''
            raise AssertionError(args)

        return fake, state

    fake, state = write_case_gh(stale_once=True, apply_edit=True)
    saved_gh = globals()['gh']
    saved_config = os.environ.pop('REPO_OWNER_CONFIG', None)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'write-config.toml')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('[lease]\nrepository = "o/r"\n')
            os.environ['REPO_OWNER_CONFIG'] = path
            globals()['gh'] = fake
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                acquire_rc = main(['acquire', 'o/r', '--owner', 'opencode@h/ses_a'])
            seen_row_at_return = (bool(state['reads'])
                                  and 'opencode@h/ses_a' in state['reads'][-1])
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status_rc = main(['status', 'o/r'])
            status_text = out.getvalue()
        cases.append((
            'acquire waits until the written row is visible',
            (acquire_rc, seen_row_at_return, state['stale_served'], status_rc,
             'opencode@h/ses_a' in status_text, 'live' in status_text,
             len(state['created'])),
            (0, True, True, 0, True, True, 1)))
    finally:
        globals()['gh'] = saved_gh
        if saved_config is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_config
        else:
            os.environ.pop('REPO_OWNER_CONFIG', None)

    fake, state = write_case_gh(stale_once=False, apply_edit=False)
    saved_gh = globals()['gh']
    saved_sleep = time.sleep
    saved_config = os.environ.pop('REPO_OWNER_CONFIG', None)
    slept = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'write-config.toml')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('[lease]\nrepository = "o/r"\n')
            os.environ['REPO_OWNER_CONFIG'] = path
            time.sleep = slept.append
            globals()['gh'] = fake
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = main(['acquire', 'o/r', '--owner', 'opencode@h/ses_a'])
        cases.append((
            'write that never appears refuses',
            (rc, 'o/r#1' in err.getvalue(),
             'did not show the written body' in err.getvalue(),
             'acquire o/r' in out.getvalue(), len(state['reads']), len(slept),
             all(seconds == WRITE_POLL_SECONDS for seconds in slept),
             len(state['created'])),
            (1, True, True, False, WRITE_ATTEMPTS, WRITE_ATTEMPTS - 1, True, 1)))
    finally:
        globals()['gh'] = saved_gh
        time.sleep = saved_sleep
        if saved_config is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_config
        else:
            os.environ.pop('REPO_OWNER_CONFIG', None)

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'lease.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'lease.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
