"""Find which other fleet has been active recently, for `script/orchestrator start`.

`script/orchestrator` imports this module for the start notice; it is not a command. The module
reads the open pull requests of both organizations through `run_gh`, and `fleet_read` gives the
`(fleet, at)` pairs of their trusted authors' activity. Activity is a head commit on an open pull
request whose first line starts with `**Lane:**`, or an owner `since` on the owner's host, read from
that pull request. A fleet is active when its newest activity is under `RECENT_MINUTES` (60)
minutes old; exactly 60 minutes old is not active, and this host's own fleet is not another.

`load_fleet_owner()` loads `script/fleet_owner.py` beside this file and `load_repo_script(name)`
loads `agents/repo-owner/scripts/<name>.py`; neither writes `__pycache__`. `run_gh(*args)` runs
`gh` with a limit of `GH_SECONDS` and raises `ReadError` when it cannot run or exits non-zero.
`parse_time(text)` reads `%Y-%m-%dT%H:%M:%SZ` as a UTC datetime. `owner_since(line)` reads the first
`since` at or after `**Owner:**`, and `activities(node, local)` gives the pairs one pull request
node contributes. `read_open(run=None)` reads at most `PAGES` pages of 50 open pull requests
searched with `SEARCH_QUERY`, `default_trusted(run)` trusts the members of the configured
organizations and `[trust] wait_bots` read from `agents/repo-owner/scripts/triage.py`, and
`fleet_read(run=None, trusted=None, local=None)` returns the pairs of trusted authors' open pull
requests. `local_fleet()` is this host's fleet, and `active_others(pairs, local, now=None)` returns
the other fleets active within `RECENT_MINUTES`, sorted by name. `selftest(expect)` runs this
module's cases inside the self-test of `script/orchestrator`.

BUGS. The search sees at most `PAGES` pages of 50 open pull requests, so a fleet active only beyond
the last page is not seen; only authors trusted by `[trust] wait_bots` and the organizations count,
so activity in an untrusted author's pull request is not seen; a head commit's `committedDate` is
when the commit was made, not when it was pushed; activity that is only a comment, review or body
edit does not count; a start reads before it writes the gate, so a second fleet that starts after
that read is not seen; the trust lists are read with the `gh` login of the process; a head commit
counts for the fleet the pull request names now, so after a handover a commit made before it, under
60 minutes old, names the receiving fleet.

Name: provisional, minted 2026-12-29 (UTC) by lane/921-start-confirm-second, with the module, its
constants `RECENT_MINUTES`, `PAGES`, `ORGS`, `GH_SECONDS`, `OWNER_PART` and `SEARCH_QUERY`, its
functions `load_fleet_owner`, `load_repo_script`, `run_gh`, `parse_time`, `owner_since`,
`activities`, `read_open`, `default_trusted`, `fleet_read`, `local_fleet`, `active_others` and
`selftest`, the class `ReadError`, and the messages named above.
"""

import datetime
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys

RECENT_MINUTES = 60
PAGES = 10
ORGS = ('nifeos', 'partsfoundry')
GH_SECONDS = 60
OWNER_PART = re.compile(r'\*\*Owner:\*\*\s*`?([^`\s]+)`?')
SEARCH_QUERY = (
    'query($q:String!,$after:String){search(query:$q,type:ISSUE,first:50,after:$after){'
    'pageInfo{hasNextPage endCursor} nodes{... on PullRequest{body '
    'author{__typename login} commits(last:1){nodes{commit{committedDate}}}}}}}'
)


class ReadError(Exception):
    """A message for the read failure."""


def load_fleet_owner():
    """`script/fleet_owner.py` beside this file, as module `fleet_owner`."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fleet_owner.py')
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location('fleet_owner', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def load_repo_script(name):
    """`agents/repo-owner/scripts/<name>.py` as module `repo_owner_<name>`, with no `__pycache__`."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, 'agents', 'repo-owner', 'scripts', name + '.py')
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader('repo_owner_' + name, path)
        spec = importlib.util.spec_from_loader('repo_owner_' + name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def run_gh(*args):
    """The stdout of `gh` with `args`, or a `ReadError` when it cannot run or exits non-zero."""
    try:
        done = subprocess.run(['gh', *args], capture_output=True, text=True, timeout=GH_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ReadError(f'gh cannot run: {err}')
    if done.returncode != 0:
        raise ReadError(done.stderr.strip() or f'gh exited {done.returncode}')
    return done.stdout


def parse_time(text):
    """The UTC datetime that `%Y-%m-%dT%H:%M:%SZ` `text` names."""
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(
        tzinfo=datetime.timezone.utc)


def owner_since(line):
    """The time after `**Owner:**` that `since <time>` names, or None."""
    marker = line.find('**Owner:**')
    if marker < 0:
        return None
    matched = re.search(r'\bsince\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?)Z',
                        line[marker:])
    if not matched:
        return None
    text = matched.group(1)
    if len(text) == 16:
        text += ':00'
    text += 'Z'
    try:
        return parse_time(text)
    except ValueError:
        return None


def activities(node, local):
    """The `(fleet, at)` pairs that pull request `node` contributes, or [] without a lane line."""
    body = node.get('body') or ''
    first = body.split('\n', 1)[0].rstrip('\r')
    if not first.startswith('**Lane:**'):
        return []
    owner_module = load_fleet_owner()
    fleet = owner_module.fleet_of(body, local)
    found = []
    commits = (node.get('commits') or {}).get('nodes') or []
    if commits:
        try:
            at = parse_time(((commits[0] or {}).get('commit') or {}).get('committedDate'))
        except (TypeError, ValueError):
            at = None
        if at is not None:
            found.append((fleet, at))
    matched = OWNER_PART.search(first)
    if matched:
        owner = matched.group(1)
        host = owner_module.owner_host(owner)
        since = owner_since(first)
        if host is not None and since is not None:
            found.append((host, since))
    return found


def read_open(run=None):
    """The open pull request nodes of both organizations, at most `PAGES` pages of 50."""
    run = run_gh if run is None else run
    search = 'is:pr is:open archived:false ' + ' '.join('org:' + o for o in ORGS)
    nodes = []
    cursor = None
    for _ in range(PAGES):
        args = ['api', 'graphql', '-f', 'query=' + SEARCH_QUERY, '-f', 'q=' + search]
        if cursor is not None:
            args += ['-f', 'after=' + cursor]
        out = run(*args)
        try:
            answer = json.loads(out)
        except (TypeError, ValueError):
            raise ReadError('the fleet search answer is malformed')
        if (not isinstance(answer, dict) or answer.get('errors')
                or not isinstance(answer.get('data'), dict)
                or not isinstance(answer['data'].get('search'), dict)):
            raise ReadError('the fleet search answer is malformed')
        page = answer['data']['search']
        if not isinstance(page.get('nodes'), list):
            raise ReadError('the fleet search answer is malformed')
        info = page.get('pageInfo')
        if (not isinstance(info, dict) or not isinstance(info.get('hasNextPage'), bool)
                or (info['hasNextPage']
                    and not (isinstance(info.get('endCursor'), str)
                             and info['endCursor']))):
            raise ReadError('the fleet search answer is malformed')
        nodes.extend(page['nodes'])
        if not info['hasNextPage']:
            return nodes
        cursor = info['endCursor']
    return nodes


def default_trusted(run):
    """The trust test for pull request authors, read with `run`."""
    triage = load_repo_script('triage')
    settings = triage.config.load()
    lists = triage.trust.wait_trust(triage.trust.load_trust(settings, run=run))
    return lambda author: triage.trust.author_trusted(triage.author_login(author), lists)


def fleet_read(run=None, trusted=None, local=None):
    """The `(fleet, at)` pairs of trusted authors' open pull requests."""
    run = run_gh if run is None else run
    try:
        nodes = read_open(run)
        if not nodes:
            return []
        if trusted is None:
            trusted = default_trusted(run)
        if local is None:
            local = load_fleet_owner().local_fleet()
        found = []
        for node in nodes:
            author = node.get('author')
            if not trusted(author):
                continue
            found.extend(activities(node, local))
        return found
    except ReadError:
        raise
    except Exception as err:
        raise ReadError(str(err) or type(err).__name__)


def local_fleet():
    """This host's short name, lowercased."""
    return load_fleet_owner().local_fleet()


def active_others(pairs, local, now=None):
    """The other fleets active within `RECENT_MINUTES`, newest time each, sorted by fleet name."""
    now = datetime.datetime.now(datetime.timezone.utc) if now is None else now
    newest = {}
    for fleet, at in pairs:
        if fleet == local:
            continue
        if fleet not in newest or at > newest[fleet]:
            newest[fleet] = at
    cutoff = now - datetime.timedelta(minutes=RECENT_MINUTES)
    return sorted((fleet, at) for fleet, at in newest.items() if at > cutoff)


def selftest(expect):
    """Exercise the fleet read and activity rules; each case passes a `(label, got, want)`."""
    old = '2020-01-01T00:00:00Z'
    recent = '2026-12-29T22:00:00Z'
    old_at, recent_at = parse_time(old), parse_time(recent)
    lane = '**Lane:** `lane/x` · **Fleet:** `elsewhere` · **Owner:** `none` since ' + old
    node = {'body': lane + '\nRest',
            'commits': {'nodes': [{'commit': {'committedDate': recent}}]}}
    expect('activities of a recent head commit', activities(node, 'anvil'),
           [('elsewhere', recent_at)])
    noisy = dict(node, comments={'nodes': [{'body': 'a comment', 'createdAt': recent}]},
                 reviews={'nodes': [{'createdAt': recent}]}, updatedAt=recent,
                 lastEditedAt=recent)
    expect('activities ignores comments, reviews and edits',
           activities(noisy, 'anvil'), [('elsewhere', recent_at)])
    handover = {'body': ('**Lane:** `lane/x` · **Fleet:** `anvil` · '
                         '**Owner:** `opencode@elsewhere/abc` since ' + recent + '\n'),
                'commits': {'nodes': [{'commit': {'committedDate': old}}]}}
    expect('activities of a handover', activities(handover, 'anvil'),
           [('anvil', old_at), ('elsewhere', recent_at)])
    expect('owner_since reads from the Owner field',
           owner_since('**Lane:** `lane/x` since 2020-01-01T00:00Z · '
                       '**Owner:** `opencode@elsewhere/abc` since 2026-12-29T22:00Z'),
           recent_at)
    expect('owner_since refuses a bad time, invalid date and no Owner',
           (owner_since('**Owner:** `opencode@x/y` since 2026-12-29 22:00Z'),
            owner_since('**Owner:** `opencode@x/y` since 2026-13-99T99:99Z'),
            owner_since('**Lane:** `lane/x` since 2026-12-29T22:00Z')),
           (None, None, None))
    expect('activities of a body without a Lane first line',
           activities({'body': 'Text.\n' + lane,
                       'commits': {'nodes': [{'commit': {'committedDate': recent}}]}},
                      'anvil'),
           [])

    def answer(nodes, has_next=False, cursor=None):
        return json.dumps({'data': {'search': {
            'pageInfo': {'hasNextPage': has_next, 'endCursor': cursor},
            'nodes': nodes}}})

    calls = []

    def one_page(*args):
        calls.append(args)
        return answer([{'number': 1}, {'number': 2}])

    got = read_open(run=one_page)
    expect('read_open reads one page',
           (got, calls),
           ([{'number': 1}, {'number': 2}],
            [('api', 'graphql', '-f', 'query=' + SEARCH_QUERY, '-f',
              'q=is:pr is:open archived:false org:nifeos org:partsfoundry')]))
    calls = []
    pages = iter([answer([{'number': 1}], True, 'end1'),
                  answer([{'number': 2}], False, None)])

    def two_pages(*args):
        calls.append(args)
        return next(pages)

    got = read_open(run=two_pages)
    expect('read_open follows the cursor',
           (got, calls),
           ([{'number': 1}, {'number': 2}],
            [('api', 'graphql', '-f', 'query=' + SEARCH_QUERY, '-f',
              'q=is:pr is:open archived:false org:nifeos org:partsfoundry'),
             ('api', 'graphql', '-f', 'query=' + SEARCH_QUERY, '-f',
              'q=is:pr is:open archived:false org:nifeos org:partsfoundry',
              '-f', 'after=end1')]))

    def malformed(reply):
        try:
            read_open(run=lambda *args: reply)
        except ReadError as err:
            return str(err)
        return None

    bad = 'the fleet search answer is malformed'
    expect('read_open refuses a malformed answer',
           (malformed('not json'),
            malformed(json.dumps({'errors': [{'message': 'x'}]})),
            malformed(json.dumps({'data': {}})),
            malformed(json.dumps({'data': {'search': {
                'pageInfo': {'hasNextPage': False}, 'nodes': {}}}})),
            malformed(json.dumps({'data': {'search': {
                'pageInfo': {'hasNextPage': True}, 'nodes': []}}}))),
           (bad, bad, bad, bad, bad))
    calls = []

    def always_more(*args):
        calls.append(args)
        return answer([{'page': len(calls)}], True, f'c{len(calls)}')

    got = read_open(run=always_more)
    expect('read_open stops after PAGES pages', (len(calls), len(got)), (PAGES, PAGES))

    trusted_node = {'body': ('**Lane:** `lane/a` · **Fleet:** `elsewhere` · '
                             '**Owner:** `none` since ' + old + '\n'),
                    'author': {'__typename': 'User', 'login': 'calef'},
                    'commits': {'nodes': [{'commit': {'committedDate': recent}}]}}
    stranger_node = {'body': ('**Lane:** `lane/b` · **Fleet:** `other` · '
                              '**Owner:** `none` since ' + old + '\n'),
                     'author': {'__typename': 'User', 'login': 'stranger'},
                     'commits': {'nodes': [{'commit': {'committedDate': recent}}]}}

    def fake_gh(*args):
        if 'graphql' in args:
            return answer([trusted_node, stranger_node])
        return 'calef\n'

    expect('fleet_read trusts only trusted authors',
           fleet_read(run=fake_gh, local='anvil'),
           [('elsewhere', recent_at)])

    def empty_members(*args):
        if 'graphql' in args:
            return answer([trusted_node])
        return ''

    try:
        fleet_read(run=empty_members, local='anvil')
        unread = None
    except ReadError as err:
        unread = 'no members read' in str(err)
    expect('fleet_read refuses an empty member list', unread, True)

    now = parse_time('2026-12-29T23:00:00Z')
    minute = datetime.timedelta(minutes=1)
    pairs = [('anvil', now), ('third', now - 60 * minute),
             ('elsewhere', now - 59 * minute), ('fourth', now - 61 * minute),
             ('alpha', now - 1 * minute)]
    expect('active_others keeps other fleets under 60 minutes old',
           active_others(pairs, 'anvil', now),
           [('alpha', now - minute), ('elsewhere', now - 59 * minute)])
