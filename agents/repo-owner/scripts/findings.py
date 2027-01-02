#!/usr/bin/env python3
"""Report circles and waits that need an owner across both organizations, and keep their findings.

    findings.py check
    findings.py --selftest

The check reads the open issues of both trusted organizations with the waiting graph of `deps.py`
and reports five kinds of finding and one more for an unreadable release target: a dependency
circle; a wait for a release that has been cut; a hold whose wait is not readable; a wait of more
than seven days with no activity on its blocker; and a `batching` list whose repository has no
other ready issue; and a release wait whose target's tags cannot be read. The kinds are the part
of each key before the first `:`. The check makes read calls only and writes nothing anywhere. A
release wait whose target's tags cannot be read is a finding, not a failure of the check.

A wait is readable when the issue has a dependency, a future `Not before:` date, a `needs-bench` or
`needs-architect` label, or a `Waits for:` line in its body. A wait line has the form

    Waits for: <what it waits for>; <who> looks again <when>

and `<what>` is `release <owner>/<repo> <tag>` for a release. A line in a code block counts, as
`deps.refs` reads one. The release target is read with its tags once for each target that a wait
names; when that read fails, each wait on the target is a finding of its own.

The state is `findings.json` in the pass folder, written by `save_state` (0600) and read by
`read_state`. `state_path`, `valid_state`, `read_state`, `save_state`, `due`, `record`, `pending`,
`mark_handed` and `status_lines` keep its shape and answer what the pass and the status reader
ask. A pass runs the check at most once a UTC day (`due`), records its findings in `findings.json`
in the pass folder (`record`), hands each finding of a repository to the next owner seat of that
repository in its brief (`pending`, `mark_handed`), and `script/orchestrator status` prints a
finding still there two days after it was first seen (`status_lines`).

Exit 0 on a printed check, 1 on a GitHub or configuration failure with `findings.py: <message>` on
stderr, and 2 on bad usage.

BUGS: a release wait or a named wait is read from the issue body only; an accepted issue by an
outside author, whose body is not edited, uses a native dependency, a date line, `needs-bench` or
`needs-architect`; a finding for a repository that has no ledger seat waits in `findings.json` and
appears in status when old; a finding is handed once to the repository's next seat, and if that
seat fails the finding stays in the state and is printed in `script/orchestrator status` two days
after it was first seen, and the next owner or the architect acts on it; a check that fails for a
reason other than an unreadable release target records nothing, so `due` stays true and each later
pass tries it once (at most once per pass); the waiting graph search reads at most 1000 open
issues; a stalled blocker finding reads only the blocker's updatedAt, so an issue filed on a
long-idle blocker is reported at once.

Name: `findings.py`, `STATE_NAME`, `REPORT_DAYS`, `WAIT_DAYS`,
`NAMED_WAIT_LABELS`, `WAIT_LINE`, `RELEASE_WAIT`, `TIME_FORMAT`, `USAGE`, `stamp`, `parse_time`,
`wait_lines`, `check`, `state_path`, `valid_state`, `read_state`, `save_state`, `due`, `record`,
`pending`, `mark_handed`, `status_lines`, `main` and the finding kinds `circle`, `release`,
`unread`, `hold`, `waiting` and `batching` are provisional, minted 2026-12-28 (UTC) by
lane/852-daily-waits-check.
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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'script'))
import config  # noqa: E402
import deps  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

STATE_NAME = 'findings.json'
REPORT_DAYS = 2
WAIT_DAYS = 7
NAMED_WAIT_LABELS = ('needs-architect', 'needs-bench')
WAIT_LINE = re.compile(r'^\s*Waits for:\s*(\S.*?)\s*;\s*(\S(?:.*\S)?)\s+looks again\b.*$')
RELEASE_WAIT = re.compile(r'^release\s+([A-Za-z0-9-]+/[A-Za-z0-9._-]+)\s+(\S+)$')
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
USAGE = 'findings.py: usage: findings.py check | findings.py --selftest'

gh = triage.gh
Failure = config.Failure


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    return triage.comment_time(text)


def wait_lines(body):
    """A list of `(what, who)` for each `Waits for:` line of `body`."""
    found = []
    for line in (body or '').split('\n'):
        match = WAIT_LINE.match(line)
        if match:
            found.append((match.group(1).strip(), match.group(2).strip()))
    return found


def check(settings, trusted=None, run=None, now=None):
    """The findings of the daily wait check, as dicts sorted by key."""
    if run is None:
        run = gh
    if now is None:
        now = triage.now()
    if trusted is None:
        trusted = trust.load_trust(settings, run=run)
    waiting = deps.waiting_graph(settings, trusted=trusted, run=run)
    issues = waiting['issues']
    found = {}

    def add(key, text, repositories):
        entry = found.get(key)
        if entry is None:
            found[key] = {'key': key, 'kind': key.partition(':')[0], 'text': text,
                          'repositories': sorted({repository for repository in repositories})}
            return
        entry['repositories'] = sorted(
            set(entry['repositories']) | {repository for repository in repositories})

    for cycle in waiting['cycles']:
        key = 'circle:' + '->'.join(sorted({ref.lower() for ref in cycle}))
        text = 'circle ' + deps.circle_text(cycle, issues)
        repositories = [ref.partition('#')[0] for ref in cycle]
        add(key, text, repositories)

    remembered = []
    for issue in sorted(issues.values(), key=lambda item: item['ref'].lower()):
        if not issue.get('accepted'):
            continue
        for what, _who in wait_lines(issue.get('body') or ''):
            match = RELEASE_WAIT.fullmatch(what.replace('`', ''))
            if match:
                remembered.append((issue['ref'], issue['repository'], match.group(1),
                                   match.group(2)))
    by_target = {}
    for ref, issue_repository, target, tag in remembered:
        by_target.setdefault(target, []).append((ref, issue_repository, tag))
    for target in sorted(by_target):
        waits = by_target[target]
        try:
            out = run('api', '--paginate', f'repos/{target}/tags?per_page=100', '--jq',
                      '.[].name')
        except Failure:
            for ref, issue_repository, _tag in waits:
                add(f'unread:{ref.lower()}:{target.lower()}',
                    f'release {ref} waits for {target}, whose tags cannot be read',
                    [issue_repository])
            continue
        tags = {line.strip() for line in out.splitlines() if line.strip()}
        for ref, issue_repository, tag in waits:
            if tag in tags:
                add(f'release:{ref.lower()}:{target.lower()}:{tag}',
                    f'release {ref} waits for {target} {tag}, which is cut',
                    [issue_repository])

    blocked_by_edge = {blocked.lower() for _blocker, blocked, _native in waiting['edges']}
    for issue in sorted(issues.values(), key=lambda item: item['ref'].lower()):
        if not issue.get('accepted'):
            continue
        names = triage.names(issue)
        if names & set(NAMED_WAIT_LABELS):
            continue
        body = issue.get('body') or ''
        _held, day, bad = triage.not_before(body, now)
        if day is not None and day > now.date():
            continue
        parts = sorted(name for name in names
                       if name in settings['labels']['holds']
                       and name not in NAMED_WAIT_LABELS and name != 'batching')
        if bad is not None:
            parts.append('Not before line has no valid date')
        if not parts:
            continue
        if wait_lines(body):
            continue
        if issue['ref'].lower() in blocked_by_edge:
            continue
        add('hold:' + issue['ref'].lower(),
            f"hold {issue['ref']} ({', '.join(parts)}) names no readable wait",
            [issue['repository']])

    for blocker_ref, blocked_ref, _native in waiting['edges']:
        blocker = issues.get(blocker_ref.lower())
        if blocker is None or not blocker.get('accepted'):
            continue
        updated = parse_time(blocker.get('updatedAt'))
        if updated is None:
            continue
        if now - updated > datetime.timedelta(days=WAIT_DAYS):
            shown = blocker_ref
            if (blocker.get('private') is not False
                    and issues.get(blocked_ref.lower(), {}).get('private') is False):
                shown = deps.PRIVATE_REF
            days = int((now - updated).total_seconds() // 86400)
            add(f'waiting:{blocked_ref.lower()}:{blocker_ref.lower()}',
                f'waiting {blocked_ref} on {shown}: no activity for {days} days',
                [issues[blocked_ref.lower()]['repository']])

    groups = {}
    for issue in sorted(issues.values(), key=lambda item: item['ref'].lower()):
        if issue.get('accepted'):
            groups.setdefault(issue['repository'].lower(), []).append(issue)
    ignored = (set(settings['labels']['closed'])
               | set(settings['labels'].get('ignore', ()))
               | {settings['labels']['ledger']})
    for items in groups.values():
        ready = triage.ready(items, settings['labels'], current=now)
        for issue in items:
            names = triage.names(issue)
            if 'batching' in names and not (names & ignored) and not ready:
                add('batching:' + issue['ref'].lower(),
                    f"batching {issue['ref']} has no other ready issue in {issue['repository']}",
                    [issue['repository']])
    return [found[key] for key in sorted(found)]


def state_path(folder):
    return os.path.join(folder, STATE_NAME)


def valid_state(data):
    """Whether `data` is a well-formed findings state."""
    if not isinstance(data, dict):
        return False
    if parse_time(data.get('checked_at')) is None:
        return False
    findings = data.get('findings')
    if not isinstance(findings, dict):
        return False
    for key, entry in findings.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            return False
        text = entry.get('text')
        if not isinstance(text, str) or len(text) > 500 or not text.isprintable():
            return False
        repositories = entry.get('repositories')
        if (not isinstance(repositories, list)
                or not all(isinstance(repository, str) and repository
                           for repository in repositories)):
            return False
        if parse_time(entry.get('first_seen')) is None:
            return False
        handed = entry.get('handed')
        if not isinstance(handed, dict):
            return False
        if not all(isinstance(name, str) and name and parse_time(at) is not None
                   for name, at in handed.items()):
            return False
    return True


def read_state(folder):
    """`('ok', data)`, `('missing', None)` or `('unread', None)` of the findings state."""
    path = state_path(folder)
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        return 'missing', None
    except (OSError, UnicodeDecodeError):
        return 'unread', None
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return 'unread', None
    if not valid_state(data):
        return 'unread', None
    return 'ok', data


def save_state(folder, data):
    """Write the findings state through a temporary file in `folder`."""
    if not os.path.isdir(folder):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
    fd, temporary = tempfile.mkstemp(dir=folder, prefix='.findings-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, sort_keys=True) + '\n')
        os.replace(temporary, state_path(folder))
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def due(folder, now):
    """Whether the check is due at `now`."""
    status, data = read_state(folder)
    if status != 'ok':
        return True
    return data['checked_at'][:10] != now.strftime('%Y-%m-%d')


def record(folder, found, now):
    """Record `found` at `now`, keeping the first seen time and handed marks of known findings."""
    status, previous = read_state(folder)
    old = previous['findings'] if status == 'ok' else {}
    entries = {}
    for item in found:
        key = item['key']
        previous_entry = old.get(key)
        if previous_entry is not None:
            first_seen = previous_entry['first_seen']
            handed = dict(previous_entry['handed'])
        else:
            first_seen = stamp(now)
            handed = {}
        entries[key] = {'text': item['text'][:500],
                        'repositories': list(item.get('repositories', ())),
                        'first_seen': first_seen, 'handed': handed}
    data = {'checked_at': stamp(now), 'findings': entries}
    save_state(folder, data)
    return data


def pending(folder, repository):
    """Sorted `(key, text)` findings of `repository` that no owner seat has read yet."""
    status, data = read_state(folder)
    if status != 'ok':
        return []
    found = []
    target = repository.lower()
    for key, entry in data['findings'].items():
        if not any(name.lower() == target for name in entry['repositories']):
            continue
        if any(name.lower() == target for name in entry['handed']):
            continue
        found.append((key, entry['text']))
    return sorted(found)


def mark_handed(folder, repository, keys, now):
    """Mark `keys` handed to `repository`; return the number of entries changed."""
    status, data = read_state(folder)
    if status != 'ok':
        return 0
    target = repository.lower()
    changed = 0
    for key in keys:
        entry = data['findings'].get(key)
        if entry is None:
            continue
        if any(name.lower() == target for name in entry['handed']):
            continue
        entry['handed'][target] = stamp(now)
        changed += 1
    if changed:
        save_state(folder, data)
    return changed


def status_lines(folder, now):
    """The status lines of the findings state for `now`."""
    status, data = read_state(folder)
    if status == 'missing':
        return []
    if status == 'unread':
        return ['findings: unread']
    lines = []
    entries = []
    for key, entry in data['findings'].items():
        first = parse_time(entry['first_seen'])
        if first is None:
            continue
        if now - first >= datetime.timedelta(days=REPORT_DAYS):
            days = int((now - first).total_seconds() // 86400)
            entries.append((first, key, f'finding {days}d {entry["text"]}'))
    entries.sort(key=lambda item: (item[0], item[1]))
    lines.extend(text for _first, _key, text in entries)
    checked = parse_time(data['checked_at'])
    if checked is not None and now - checked >= datetime.timedelta(days=REPORT_DAYS):
        lines.append(f'findings: last checked {data["checked_at"][:10]}')
    return lines


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    if argv == ['check']:
        try:
            settings = config.load()
            found = check(settings)
        except Failure as err:
            print(f'findings.py: {err}', file=sys.stderr)
            return 1
        for item in found:
            print(item['text'])
        return 0
    print(USAGE, file=sys.stderr)
    return 2


def selftest():
    settings = config.load(env={})
    trusted = trust.Trust(members=frozenset({'calef'}), bots=frozenset(),
                          settings=settings['trust'])
    now = datetime.datetime(2026, 12, 28, 12, 0, 0, tzinfo=datetime.timezone.utc)
    cases = []

    def node(number, priority=None, labels=(), title=None, body='', repo='o/r',
             private=False, state='OPEN', blocked_by=(), updated_at='2026-12-28T00:00:00Z',
             author='calef', total=None):
        values = [] if priority is None else [
            {'name': priority.capitalize(), 'field': {'name': 'Priority'}}]
        blockers = []
        for target in blocked_by:
            target_repo, _, target_number = target.partition('#')
            blockers.append({'number': int(target_number), 'state': 'OPEN',
                             'repository': {'nameWithOwner': target_repo}})
        return {
            'number': number,
            'title': title if title is not None else f'issue {number}',
            'state': state,
            'body': body,
            'updatedAt': updated_at,
            'repository': {'nameWithOwner': repo, 'isPrivate': private},
            'author': {'__typename': 'User', 'login': author},
            'labels': {'nodes': [{'name': name} for name in labels]},
            'assignees': {'nodes': []},
            'issueFieldValues': {'nodes': values},
            'blockedBy': {'totalCount': len(blockers) if total is None else total,
                          'nodes': blockers},
        }

    def reply(nodes):
        return json.dumps([{'data': {'search': {
            'issueCount': len(nodes), 'nodes': nodes,
            'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}])

    def fake_for(nodes, tags=None, tags_fail=None):
        tags = tags or {}
        tags_fail = tags_fail or {}
        calls = []

        def rest_item(one):
            author = one.get('author') or {}
            user = {'login': author.get('login'),
                    'type': 'Bot' if author.get('__typename') == 'Bot' else 'User'}
            values = []
            for value in ((one.get('issueFieldValues') or {}).get('nodes') or []):
                values.append({'issue_field_name': (value.get('field') or {}).get('name'),
                               'single_select_option': {'name': value.get('name')}})
            repo = one['repository']['nameWithOwner']
            blockers = ((one.get('blockedBy') or {}).get('nodes') or [])
            return {
                'number': one['number'], 'title': one.get('title'),
                'body': one.get('body'), 'user': user,
                'labels': list(((one.get('labels') or {}).get('nodes') or [])),
                'assignees': [], 'created_at': None, 'updated_at': one.get('updatedAt'),
                'state': str(one.get('state', 'OPEN')).lower(), 'status': None,
                'issue_field_values': values,
                'sub_issues_summary': {'total': 0, 'completed': 0},
                'issue_dependencies_summary': {'blocked_by': len(blockers)},
                'repository_url': f'https://api.github.com/repos/{repo}',
                'repository': {'full_name': repo}}

        def blocked_answer(query):
            by_ref = {f"{one['repository']['nameWithOwner']}#{one['number']}": one
                      for one in nodes}
            data = {}
            position = 0
            while True:
                match = re.search(
                    r'(r[0-9]+):repository\(owner: "([^"]*)", name: "([^"]*)"\)\s*\{',
                    query[position:])
                if not match:
                    break
                alias, owner, name = match.groups()
                brace = position + match.end() - 1
                depth, end = 0, brace
                for index in range(brace, len(query)):
                    if query[index] == '{':
                        depth += 1
                    elif query[index] == '}':
                        depth -= 1
                        if depth == 0:
                            end = index
                            break
                text = query[brace + 1:end]
                answer = data.setdefault(alias, {})
                for ialias, number in re.findall(
                        r'(i[0-9]+):issue\(number:\s*([0-9]+)\)', text):
                    one = by_ref.get(f'{owner}/{name}#{int(number)}')
                    if one is not None:
                        answer[ialias] = {'blockedBy': one.get('blockedBy')}
                position = end + 1
            return json.dumps({'data': data})

        def run(*args):
            calls.append(args)
            if args[:4] == ('api', '-X', 'GET', 'search/issues'):
                return json.dumps({'total_count': len(nodes),
                                   'items': [rest_item(one) for one in nodes]})
            if args[:3] == ('api', '--paginate', '--slurp'):
                repos = {}
                for one in nodes:
                    repo = one['repository']
                    repos[repo['nameWithOwner']] = bool(repo.get('isPrivate', False))
                return json.dumps([[{'full_name': name, 'private': value}
                                    for name, value in repos.items()]])
            if args[:2] == ('api', 'graphql'):
                query = next((a[len('query='):] for a in args
                              if a.startswith('query=')), '')
                if 'blockedBy(first: 100)' in query and 'r0:repository' in query:
                    return blocked_answer(query)
                if 'query=' + deps.WAITING_QUERY not in args:
                    raise AssertionError(f'unexpected graphql call: {args}')
                return reply(nodes)
            if (args[:2] == ('api', '--paginate') and len(args) > 2
                    and args[2].startswith('repos/')):
                target = args[2][len('repos/'):].removesuffix('/tags?per_page=100')
                if target in tags_fail:
                    raise Failure(tags_fail[target])
                if target in tags:
                    return tags[target]
                raise AssertionError(f'unexpected tags call: {args}')
            raise AssertionError(f'unexpected call: {args}')

        return run, calls

    def check_of(nodes, tags=None, tags_fail=None):
        run, calls = fake_for(nodes, tags, tags_fail)
        return check(settings, trusted=trusted, run=run, now=now), calls

    def texts_of(found):
        return [item['text'] for item in found]

    def reads_only(calls):
        if len(calls) > 30:
            return False
        for args in calls:
            if any('mutation' in arg for arg in args):
                return False
            if '-X' in args and args[:3] != ('api', '-X', 'GET'):
                return False
            if not (args[:2] == ('api', 'graphql')
                    or args[:4] == ('api', '-X', 'GET', 'search/issues')
                    or (args[:3] == ('api', '--paginate', '--slurp'))
                    or (args[:2] == ('api', '--paginate') and len(args) > 2
                        and args[2].startswith('repos/'))):
                return False
        return True

    found, _calls = check_of([
        node(24, labels=('triaged',), repo='partsfoundry/jh7110_audio_output',
             body='Blocked-by: nifeos/record#752'),
        node(752, labels=('triaged',), repo='nifeos/record',
             blocked_by=('partsfoundry/jh7110_audio_output#24',)),
    ])
    cases.append((
        'circle across two repositories',
        texts_of(found),
        ['circle nifeos/record#752 -> partsfoundry/jh7110_audio_output#24 -> '
         'nifeos/record#752']))

    found, _calls = check_of([node(3, labels=('needs-owner',))])
    cases.append((
        'hold with no readable wait',
        texts_of(found),
        ['hold o/r#3 (needs-owner) names no readable wait']))

    found, _calls = check_of([
        node(4, labels=('needs-bench',)),
        node(5, labels=('needs-owner',),
             body='Waits for: calef at the bench; calef looks again Monday'),
        node(6, labels=('needs-architect',)),
    ])
    cases.append(('named waits are not reported', texts_of(found), []))

    found, _calls = check_of([
        node(6, labels=('needs-owner',),
             body='Not before: 2026-12-31; next weekly run'),
        node(7, labels=('needs-owner',),
             body='Not before: 2026-02-30; next weekly run'),
    ])
    cases.append((
        'a future date holds and a malformed date is reported',
        texts_of(found),
        ['hold o/r#7 (needs-owner, Not before line has no valid date) names no readable wait']))

    found, _calls = check_of([
        node(8, labels=('needs-owner',), body='Blocked-by: #9'),
        node(9, labels=('triaged',)),
    ])
    cases.append(('an open blocker holds the issue', texts_of(found), []))

    found, calls = check_of(
        [node(10, labels=('triaged',),
              body='Waits for: release partsfoundry/crate-workflows v37; '
                   'calef looks again Monday')],
        tags={'partsfoundry/crate-workflows': 'v37\n'})
    found_none, calls_none = check_of(
        [node(10, labels=('triaged',),
              body='Waits for: release partsfoundry/crate-workflows v37; '
                   'calef looks again Monday')],
        tags={'partsfoundry/crate-workflows': 'v36\n'})
    found_backticks, calls_backticks = check_of(
        [node(10, labels=('triaged',),
              body='Waits for: `release partsfoundry/crate-workflows v37`; '
                   'calef looks again Monday')],
        tags={'partsfoundry/crate-workflows': 'v37\n'})
    cases.append((
        'release wait is cut or not, with reads only',
        (texts_of(found), texts_of(found_none), reads_only(calls), reads_only(calls_none),
         texts_of(found_backticks), reads_only(calls_backticks)),
        (['release o/r#10 waits for partsfoundry/crate-workflows v37, which is cut'],
         [], True, True,
         ['release o/r#10 waits for partsfoundry/crate-workflows v37, which is cut'], True)))

    found, _calls = check_of([
        node(11, body='Blocked-by: #12'),
        node(12, updated_at=(now - datetime.timedelta(days=8)).strftime(TIME_FORMAT)),
    ])
    found_none, _calls = check_of([
        node(11, body='Blocked-by: #12'),
        node(12, updated_at=(now - datetime.timedelta(days=6)).strftime(TIME_FORMAT)),
    ])
    cases.append((
        'stalled blocker',
        (texts_of(found), texts_of(found_none)),
        (['waiting o/r#11 on o/r#12: no activity for 8 days'], [])))

    found, _calls = check_of([
        node(14, labels=('batching',), title='Cleanup: small findings')])
    found_none, _calls = check_of([
        node(14, labels=('batching',), title='Cleanup: small findings'),
        node(15, labels=('triaged',)),
    ])
    cases.append((
        'batching with nothing else ready',
        (texts_of(found), texts_of(found_none)),
        (['batching o/r#14 has no other ready issue in o/r'], [])))

    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, 'pass')
        missing_status = status_lines(folder, now)
        due_missing = due(folder, now)
        item = {'key': 'hold:o/r#1', 'kind': 'hold',
                'text': 'hold o/r#1 (needs-owner) names no readable wait',
                'repositories': ['o/r']}
        key = item['key']
        record(folder, [item], now)
        due_same = due(folder, now)
        due_next = due(folder, now + datetime.timedelta(days=1))
        pending_before = pending(folder, 'o/r')
        changed = mark_handed(folder, 'o/r', [key], now)
        pending_after = pending(folder, 'o/r')
        early = status_lines(folder, now + datetime.timedelta(days=1))
        later = now + datetime.timedelta(days=2)
        kept = record(folder, [item], later)
        late_lines = status_lines(folder, later)
        record(folder, [], now - datetime.timedelta(days=2))
        checked_line = status_lines(folder, now)
        with open(state_path(folder), 'w', encoding='utf-8') as f:
            f.write('{')
        damaged = status_lines(folder, now)
    cases.append((
        'state functions',
        (due_missing, due_same, due_next, pending_before, changed, pending_after, early,
         kept['findings'][key]['first_seen'], kept['findings'][key]['handed'], late_lines,
         checked_line, damaged, missing_status),
        (True, False, True, [(key, item['text'])], 1, [], [],
         stamp(now), {'o/r': stamp(now)}, [f'finding 2d {item["text"]}'],
         ['findings: last checked 2026-12-26'], ['findings: unread'], [])))

    found, calls = check_of(
        [node(16, labels=('triaged',),
              body='Waits for: release nifeos/no-such-repo v1; calef looks again Monday')],
        tags_fail={'nifeos/no-such-repo': 'HTTP 404'})
    cases.append((
        'an unreadable release target is a finding, with reads only',
        (texts_of(found), reads_only(calls)),
        (['release o/r#16 waits for nifeos/no-such-repo, whose tags cannot be read'], True)))

    found, _calls = check_of([
        node(17, repo='o/r', private=False, body='Blocked-by: o/p#18'),
        node(18, repo='o/p', private=True,
             updated_at=(now - datetime.timedelta(days=8)).strftime(TIME_FORMAT)),
    ])
    found_private, _calls = check_of([
        node(17, repo='o/r', private=True, body='Blocked-by: o/p#18'),
        node(18, repo='o/p', private=True,
             updated_at=(now - datetime.timedelta(days=8)).strftime(TIME_FORMAT)),
    ])
    cases.append((
        'private blocker is masked for a public issue only',
        (texts_of(found), texts_of(found_private)),
        (['waiting o/r#17 on a private repository: no activity for 8 days'],
         ['waiting o/r#17 on o/p#18: no activity for 8 days'])))

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'findings.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'findings selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
