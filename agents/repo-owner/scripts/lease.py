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

`acquire`, `heartbeat` and `release` return only after the same read path serves the row
they wrote, or for `release` no row; a write whose row does not appear is refused.

Those three hold a lock on the table from before their read until the write has been seen, so that
no writer puts back the row another one changed. The lock is the label `<lease label>-lock` in the
lease repository: a label name is unique there, so creating it is an atomic test-and-set that every
host sees, and it is released by its node ID, so a late release never removes another lock. A
waiter that has seen one ID for `LOCK_STALE_SECONDS` takes its writer for dead and deletes it. A
holder that is past `LOCK_WRITE_SECONDS` when it is about to write refuses, and each `gh` call ends
after `CALL_SECONDS`, so a live holder's last write is before any waiter may take the lock away:
`LOCK_WRITE_SECONDS + CALL_SECONDS < LOCK_STALE_SECONDS`. `status` takes no lock.

The lease is a row, not a process. A lead that dies leaves a row that goes stale after the lease
minutes, and the next owner takes it over with a recorded reason. The table survives a worktree,
a machine and a session.

Exit 0 on success, 1 when a live lease is held by another owner or the call fails, 2 on bad usage.
`--selftest` runs the parser, the decisions and the lock over stand-ins with no network call.

BUGS. A person, or a copy of `lease.py` without the lock, that edits the table takes no lock. A
`gh` call that was cut off may still be applied by GitHub later. A host that is suspended between
the check of `LOCK_WRITE_SECONDS` and the edit, or during the edit, can still put back an older
table.

Name: provisional, the label `<lease label>-lock`, `take_lock`, `drop_lock`, `change`,
`CALL_SECONDS` and the `LOCK_` constants.
"""

import argparse
import contextlib
import datetime
import io
import itertools
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import palette  # noqa: E402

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
# The lock holds only while LOCK_WRITE_SECONDS + CALL_SECONDS < LOCK_STALE_SECONDS.
CALL_SECONDS = 20
LOCK_WAIT_SECONDS = 100
LOCK_STALE_SECONDS = 60
LOCK_WRITE_SECONDS = 30
LOCK_POLL_SECONDS = 1.0
DELETE_LABEL = 'mutation($id:ID!){deleteLabel(input:{id:$id}){clientMutationId}}'

# the self-test replaces `sleep` and `monotonic` through these names
sleep = time.sleep


def monotonic():
    """The clock of the lock, for holder and waiters: it counts the time a host is suspended.

    `time.monotonic` stops then, on Linux and on macOS, so a holder that slept would write back a
    table it read long ago. CLOCK_BOOTTIME counts that time on Linux, CLOCK_MONOTONIC on macOS.
    """
    return time.clock_gettime(getattr(time, 'CLOCK_BOOTTIME', time.CLOCK_MONOTONIC))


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
    try:
        run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True,
                             timeout=CALL_SECONDS)
    except subprocess.TimeoutExpired:
        raise Failure(f'gh {args[0]} did not answer in {CALL_SECONDS} seconds') from None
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
    palette.ensure(gh, repo, label, palette.color('repo-owners'),
                   'One row per repository and its single-threaded owner.')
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


def take_lock(lease):
    """Wait for the lock on the table; `(node_id, taken_at)` of the label that is it."""
    repo, name = lease['repository'], lease['label'] + '-lock'
    lock_color = palette.color('repo-owners-lock')
    began = monotonic()
    seen_id, seen_at = None, began
    refused, shown, was_free = None, False, False

    def give_up_when_late():
        if monotonic() - began >= LOCK_WAIT_SECONDS:
            if not shown:
                raise refused
            raise Failure(f'another writer holds the lease table (label {name} in {repo}); '
                          'run it again')

    def pause():
        sleep(LOCK_POLL_SECONDS + random.uniform(0, LOCK_POLL_SECONDS))

    while True:
        taken_at = monotonic()
        try:
            out = gh('api', f'repos/{repo}/labels', '-f', f'name={name}', '-f',
                     f'color={lock_color}',
                     '-f', 'description=Held while lease.py writes the lease table.')
            return json.loads(out)['node_id'], taken_at
        except Failure as err:
            if 'HTTP 422' not in str(err):
                raise
            refused = err
        give_up_when_late()
        while True:
            try:
                out = gh('api', f'repos/{repo}/labels/{urllib.parse.quote(name, safe="")}')
            except Failure as err:
                if 'HTTP 404' not in str(err):
                    raise
                if was_free:
                    pause()
                was_free = True
                break
            shown, was_free = True, False
            node_id = json.loads(out)['node_id']
            if node_id != seen_id:
                seen_id, seen_at = node_id, monotonic()
            if monotonic() - seen_at >= LOCK_STALE_SECONDS:
                print('lease.py: removed a lock that no writer released', file=sys.stderr)
                drop_lock(node_id)
                seen_id = None
                break
            give_up_when_late()
            pause()


def drop_lock(node_id):
    """Delete the lock label with this node ID, and no other."""
    try:
        gh('api', 'graphql', '-f', f'query={DELETE_LABEL}', '-f', f'id={node_id}')
    except Failure as err:
        if 'Could not resolve to a node' not in str(err):
            print(f'lease.py: the lock stays until a waiter removes it: {err}', file=sys.stderr)


def write_issue(lease, number, body, repo, row, taken_at):
    """Write `body`, then wait until it is served with `row` for `repo`; None is no row."""
    if monotonic() - taken_at > LOCK_WRITE_SECONDS:
        raise Failure('held the lock too long before the write; nothing was written, run it again')
    gh('issue', 'edit', str(number), '-R', lease['repository'], '--body-file', '-',
       input_text=body)
    for attempt in range(WRITE_ATTEMPTS):
        if attempt:
            sleep(WRITE_POLL_SECONDS)
        seen_number, seen = find_issue(lease)
        if seen_number == number and parse_table(seen).get(repo) == row:
            return
    raise Failure(
        f'lease issue {lease["repository"]}#{number} did not show the row of {repo}')


def change(lease, command, repo, owner, minutes):
    """Run `acquire`, `heartbeat` or `release` under the lock; `(exit code, message)`."""
    node_id, taken_at = take_lock(lease)
    try:
        number, body = find_issue(lease, create=command == 'acquire')
        rows = parse_table(body)
        at = now()
        if command == 'acquire':
            new_rows, message = decide(rows, repo, owner, at, minutes)
            if new_rows is None:
                return 1, message
        else:
            row = rows.get(repo)
            if row is None or row['owner'] != owner:
                held = 'free' if row is None else row['owner']
                return 1, f'{command} {repo}: refused, the lease names {held}'
            if command == 'heartbeat':
                rows[repo] = dict(row, heartbeat=at)
                message = f'heartbeat {repo}: {owner} at {at}'
            else:
                del rows[repo]
                message = f'release {repo}: {owner} released at {at}'
        write_issue(lease, number, replace_table(body, rows), repo, rows.get(repo), taken_at)
        return 0, message
    finally:
        drop_lock(node_id)


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('status', 'acquire', 'heartbeat', 'release'))
    parser.add_argument('repo')
    parser.add_argument('--owner')
    parser.add_argument('--minutes', type=int)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    if args.command != 'status' and not args.owner:
        print(f'{args.command} needs --owner', file=sys.stderr)
        return 2
    try:
        lease = config.load()['lease']
        if args.minutes is None:
            args.minutes = lease['ttl_minutes']
        if args.command == 'status':
            row = parse_table(find_issue(lease)[1]).get(args.repo)
            if row is None:
                print(f'{args.repo}: free')
            else:
                state = 'live' if live(row, now(), args.minutes) else 'stale'
                print(f'{args.repo}: {row["owner"]} since {row["since"]}, heartbeat '
                      f'{row["heartbeat"]}, {state}')
            return 0
        code, message = change(lease, args.command, args.repo, args.owner, args.minutes)
        print(message, file=sys.stderr if code else sys.stdout)
        return code
    except Failure as err:
        print(f'lease.py: {err}', file=sys.stderr)
        return 1


class Hub:
    """The self-test's stand-in for `gh`: issues and labels. Each call is atomic, and the sleeps
    around it let the calls of several threads interleave."""

    def __init__(self):
        self.issues, self.labels, self.created = {}, {}, []
        self.calls, self.errors = [], []
        self.ids = itertools.count(1)
        self.lock = threading.Lock()
        self.hook = lambda args: None

    def __call__(self, *args, input_text=None):
        time.sleep(0.002)
        try:
            with self.lock:
                self.calls.append(args)
                try:
                    self.hook(args)
                    return self.answer(args, input_text)
                except Failure as err:
                    self.errors.append(str(err))
                    raise
        finally:
            time.sleep(0.002)

    def answer(self, args, input_text):
        if args[:2] == ('api', 'graphql'):
            node_id = args[-1].partition('=')[2]
            for name, held in list(self.labels.items()):
                if held == node_id:
                    del self.labels[name]
                    return '{}'
            raise Failure(f"gh: Could not resolve to a node with the global id of '{node_id}'.")
        if args[:3] == ('api', '-X', 'DELETE'):
            if self.labels.pop(args[3].rsplit('/', 1)[1], None) is None:
                raise Failure('gh: Not Found (HTTP 404)')
            return ''
        if args[0] == 'api' and args[1].endswith('/labels'):
            name = args[3].partition('=')[2]
            if name in self.labels:
                raise Failure('gh: Validation Failed (HTTP 422)')
            self.labels[name] = f'LA_{next(self.ids)}'
            return json.dumps({'name': name, 'node_id': self.labels[name]})
        if args[0] == 'api' and '/labels/' in args[1]:
            name = urllib.parse.unquote(args[1].rsplit('/', 1)[1])
            if name not in self.labels:
                raise Failure('gh: Not Found (HTTP 404)')
            return json.dumps({'name': name, 'node_id': self.labels[name]})
        if args[0] == 'api':
            params = urllib.parse.parse_qs(args[1].partition('?')[2])
            return json.dumps([
                {'number': number, 'body': issue['body']}
                for number, issue in self.issues.items() if issue['label'] in params['labels']])
        if args[:2] in (('label', 'create'), ('issue', 'pin')):
            return ''
        if args[:2] == ('issue', 'create'):
            number = len(self.issues) + 1
            repo = args[args.index('-R') + 1]
            self.issues[number] = {'body': args[args.index('--body') + 1],
                                   'label': args[args.index('--label') + 1]}
            self.created.append((repo, number))
            return f'https://github.com/{repo}/issues/{number}\n'
        if args[:2] == ('issue', 'edit'):
            self.issues[int(args[2])]['body'] = input_text or ''
            return ''
        raise AssertionError(args)


class Clock:
    """A clock that moves only when it is slept on or set forward."""

    def __init__(self):
        self.seconds = 0.0

    def monotonic(self):
        return self.seconds

    def sleep(self, seconds):
        self.seconds += seconds


@contextlib.contextmanager
def replaced(**names):
    """Module names replaced for the time of one case."""
    saved = {name: globals()[name] for name in names}
    globals().update(names)
    try:
        yield
    finally:
        globals().update(saved)


def lock_cases():
    """The self-test's cases of the lock: `(label, got, want)`."""
    lease = dict(config.load(env={})['lease'], repository='o/r')
    lock = 'repo-owners-lock'
    old = {'owner': 'old', 'since': '2026-12-17T00:00Z', 'heartbeat': '2026-12-17T01:00Z'}

    def hub_with(*repos):
        hub = Hub()
        rows = {repo: dict(old) for repo in repos}
        hub.issues[1] = {'body': replace_table(initial_body(), rows), 'label': lease['label']}
        return hub

    def rows_of(hub):
        return parse_table(hub.issues[1]['body'])

    def calls_of(hub, *prefix):
        return [call for call in hub.calls if call[:len(prefix)] == prefix]

    def together(hub, jobs):
        """Run each `(command, repository, owner)` of `jobs` in a thread of its own."""
        barrier = threading.Barrier(len(jobs))
        results = [None] * len(jobs)

        def one(index, job):
            barrier.wait()
            try:
                results[index] = change(lease, *job, 240)
            except Failure as err:
                results[index] = (1, str(err))

        threads = [threading.Thread(target=one, args=pair) for pair in enumerate(jobs)]
        with replaced(gh=hub, LOCK_POLL_SECONDS=0.002):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        return results

    cases = []
    hub = hub_with('old/a', 'old/b')
    results = together(hub, [('acquire', f'o/{n}', f'writer {n}') for n in range(8)])
    rows = rows_of(hub)
    cases.append((
        '8 writers at once keep every row',
        ([code for code, _ in results], len(rows),
         [rows.get(f'o/{n}', {}).get('owner') for n in range(8)],
         rows.get('old/a'), rows.get('old/b'), hub.labels),
        ([0] * 8, 10, [f'writer {n}' for n in range(8)], old, old, {})))

    kinds = ('acquire', 'heartbeat', 'release')
    jobs = [(kind, f'{kind}/{n}', 'old') for kind in kinds for n in range(3)]
    hub = hub_with(*[repo for kind, repo, _ in jobs if kind != 'acquire'], 'old/a', 'old/b')
    results = together(hub, jobs)
    rows = rows_of(hub)
    cases.append((
        'acquire, heartbeat and release at once',
        ([code for code, _ in results], sorted(rows),
         all(rows.get(f'heartbeat/{n}', old)['heartbeat'] != old['heartbeat'] for n in range(3))),
        ([0] * 9, sorted([repo for kind, repo, _ in jobs if kind != 'release']
                         + ['old/a', 'old/b']), True)))

    hub = hub_with()
    results = together(hub, [('acquire', 'o/r', f'writer {n}') for n in range(5)])
    winner = rows_of(hub).get('o/r', {}).get('owner')
    cases.append((
        '5 writers for one repository leave one holder',
        (sorted(code for code, _ in results),
         [n for n, (code, _) in enumerate(results) if code == 0],
         all(f'held by {winner} ' in message for code, message in results if code)),
        ([0, 1, 1, 1, 1], [int(winner.split()[1])] if winner else [], True)))

    def alone(hub, clock, repo='o/r', owner='me'):
        """`acquire` by one writer on a fake clock: `(code, message, stderr)`."""
        err = io.StringIO()
        with replaced(gh=hub, monotonic=clock.monotonic, sleep=clock.sleep), \
                contextlib.redirect_stderr(err):
            try:
                code, message = change(lease, 'acquire', repo, owner, 240)
            except Failure as failure:
                code, message = 1, str(failure)
        return code, message, err.getvalue()

    hub, clock = hub_with(), Clock()
    hub.labels[lock] = 'LA_dead'
    code = alone(hub, clock)[0]
    cases.append((
        'a lock that nobody releases is taken after 60 seconds',
        (code, 60 <= clock.seconds < 63,
         sum(call[-1] == 'id=LA_dead' for call in calls_of(hub, 'api', 'graphql'))),
        (0, True, 1)))

    hub, clock = hub_with(), Clock()
    hub.labels[lock] = 'LA_dead'
    with replaced(gh=hub, monotonic=clock.monotonic, sleep=clock.sleep), \
            contextlib.redirect_stderr(io.StringIO()):
        first, _taken_at = take_lock(lease)
        drop_lock('LA_dead')  # the second waiter, which saw the same ID
    cases.append((
        'a second waiter does not remove the lock of the first',
        (hub.labels, 'Could not resolve to a node' in ''.join(hub.errors[-1:])),
        ({lock: first}, True)))

    def refused_delete(args):
        if args[:2] == ('api', 'graphql'):
            raise Failure('gh: Resource not accessible by integration (HTTP 403)')

    hub, clock = hub_with(), Clock()
    hub.labels[lock] = 'LA_dead'
    hub.hook = refused_delete
    code, message, _ = alone(hub, clock)
    cases.append((
        'a dead lock that cannot be deleted ends the wait',
        (code, 'another writer holds the lease table' in message, 100 <= clock.seconds < 103,
         calls_of(hub, 'issue', 'edit'), rows_of(hub)),
        (1, True, True, [], {})))

    hub, clock = hub_with(), Clock()
    hub.labels[lock] = 'LA_first'

    def new_holder(args):
        if args[0] == 'api' and '/labels/' in args[1]:
            hub.labels[lock] = f'LA_{next(hub.ids)}'

    hub.hook = new_holder
    code, message, _ = alone(hub, clock)
    cases.append((
        'a lock that changes hands is not deleted',
        (code, 'another writer holds the lease table' in message, 100 <= clock.seconds < 103,
         calls_of(hub, 'api', 'graphql'), rows_of(hub)),
        (1, True, True, [], {})))

    hub, clock = hub_with(), Clock()

    def slow_read(args):
        if args[0] == 'api' and '/issues?' in args[1]:
            clock.seconds += 31

    hub.hook = slow_read
    code, message, _ = alone(hub, clock)
    cases.append((
        'a holder that is too slow writes nothing',
        (code, 'held the lock too long' in message, calls_of(hub, 'issue', 'edit'), hub.labels),
        (1, True, [], {})))

    hub, first, second, other = hub_with(), Clock(), Clock(), []

    def suspended_after_read(*args, input_text=None):
        out = hub(*args, input_text=input_text)
        if '/issues?' in args[-1] and not other:
            first.seconds += 3600
            other.append(alone(hub, second, 'o/second', 'second')[0])
        return out

    code, message, _ = alone(suspended_after_read, first)
    cases.append((
        'a holder that was suspended does not undo the next write',
        (code, 'held the lock too long' in message, other, sorted(rows_of(hub))),
        (1, True, [0], ['o/second'])))
    # which clock is asked for: two clocks read the same on a host that was never suspended
    counted, real = [], time.clock_gettime
    time.clock_gettime = lambda clock: counted.append(clock) or real(clock)
    try:
        monotonic()
    finally:
        time.clock_gettime = real
    cases.append(('the clock counts a suspended host', counted,
                  [getattr(time, 'CLOCK_BOOTTIME', time.CLOCK_MONOTONIC)]))

    def creates_of(hub):
        return [call for call in calls_of(hub, 'api') if call[1].endswith('/labels')]

    def refused_create(args):
        if args[0] == 'api' and args[1].endswith('/labels'):
            # the second text ends a wait that would not end by itself
            raise Failure('gh: Validation Failed (HTTP 422)' if len(creates_of(hub)) < 200
                          else 'too many creates')

    hub = hub_with()
    hub.hook = refused_create
    code, message, _ = alone(hub, Clock())
    cases.append(('a 422 with no holder is the message of a wait that ends',
                  (code, message, len(creates_of(hub)) <= 100, rows_of(hub)),
                  (1, 'gh: Validation Failed (HTTP 422)', True, {})))

    def failed_edit(args):
        if args[:2] == ('issue', 'edit'):
            raise Failure('gh: Server Error (HTTP 502)')

    hub = hub_with()
    hub.hook = failed_edit
    code, message, _ = alone(hub, Clock())
    cases.append(('a failed edit releases the lock',
                  (code, 'HTTP 502' in message, hub.labels), (1, True, {})))

    hub = hub_with()
    hub.hook = refused_delete
    code, _, err = alone(hub, Clock())
    cases.append((
        'a release that fails leaves the write standing',
        (code, rows_of(hub).get('o/r', {}).get('owner'),
         'lease.py: the lock stays until a waiter removes it: gh: Resource' in err),
        (0, 'me', True)))

    hub = hub_with()
    with replaced(gh=hub), contextlib.redirect_stdout(io.StringIO()):
        code = main(['status', 'o/r'])
    cases.append(('status takes no lock',
                  (code, [call for call in hub.calls
                          if call[1].endswith('/labels') or '/labels/' in call[1]
                          or call[1] == 'graphql']),
                  (0, [])))
    cases.append(('a live holder writes before its lock can be taken',
                  LOCK_WRITE_SECONDS + CALL_SECONDS < LOCK_STALE_SECONDS, True))
    return cases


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

    hub = Hub()
    issues, created = hub.issues, hub.created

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
            globals()['gh'] = hub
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
            acquired_calls = list(hub.calls)
            label_creates = [call for call in acquired_calls
                             if call[:2] == ('label', 'create')]
            lock_creates = [call for call in acquired_calls
                            if call[0] == 'api' and call[1].endswith('/labels')]
            lease_cases.append((
                'labels are created with the palette colors',
                (sorted({call[call.index('--color') + 1] for call in label_creates}),
                 sorted({word.partition('=')[2] for call in lock_creates for word in call
                         if word.startswith('color=')})),
                ([palette.color('repo-owners')], [palette.color('repo-owners-lock')])))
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

        labels = Hub()

        def fake(*args, input_text=None):
            if args[0] == 'api' and (args[1] == 'graphql' or args[1].endswith('/labels')):
                return labels(*args)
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
    saved_sleep = globals()['sleep']
    saved_config = os.environ.pop('REPO_OWNER_CONFIG', None)
    slept = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'write-config.toml')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('[lease]\nrepository = "o/r"\n')
            os.environ['REPO_OWNER_CONFIG'] = path
            globals()['sleep'] = slept.append
            globals()['gh'] = fake
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = main(['acquire', 'o/r', '--owner', 'opencode@h/ses_a'])
        cases.append((
            'write that never appears refuses',
            (rc, 'o/r#1' in err.getvalue(),
             'did not show the row of' in err.getvalue(),
             'acquire o/r' in out.getvalue(), len(state['reads']), len(slept),
             all(seconds == WRITE_POLL_SECONDS for seconds in slept),
             len(state['created'])),
            (1, True, True, False, WRITE_ATTEMPTS, WRITE_ATTEMPTS - 1, True, 1)))
    finally:
        globals()['gh'] = saved_gh
        globals()['sleep'] = saved_sleep
        if saved_config is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_config
        else:
            os.environ.pop('REPO_OWNER_CONFIG', None)

    cases += lock_cases()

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
