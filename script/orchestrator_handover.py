"""Hand a fleet's pull requests to another fleet, and take an idle fleet's.

    script/orchestrator handover --to <fleet> [<owner>/<repo>#<N>...]

`handover(to_fleet, refs=(), ...)` moves the `**Fleet:**` field of a pull request's first line to
`to_fleet` through `script/pull_request_body fleet`. With references named, each is handled in
order: a handover to another fleet calls the editor for it, and a handover to this host's fleet
takes a named pull request of another fleet only when that fleet is idle; one already here prints
that it is, and a reference not on the open board is an error. With no reference named it selects
the local fleet's open pull requests in public repositories whose first line starts with
`**Lane:**` and whose fleet is not already the target. A fleet is idle when none of its open pull
requests has activity, nor an owner `since`, later than `ACTIVITY_MINUTES` (120) minutes before
`now`, across all of its open pull requests: exactly 120 minutes old is idle, a fleet with none is
idle, and one quiet pull request does not make its fleet idle while another open pull request of
that fleet has activity or an owner `since` within the window. `read_open(gh, trusted)` reads the
board in pages, leaving out any node that is not an object and any node whose `author` `trusted`
rejects. A refusal is exit 3 when refusal was the only failure, an error is exit 1, 0 is success,
and 2 is the command's usage error.

`load_beside(name)` loads a file beside this one as a module without leaving bytecode;
`load_fleet_owner()` loads `script/fleet_owner.py` and `load_stale()` loads `script/stale_lanes`.
`run_gh(args)` runs `gh` and raises `RuntimeError` on failure. `newest(node, stale, trusted=None)`
is the newest activity time of one node, and `fleet_idle` applies the window to all open pull
requests of a fleet. `target_of(node)` is `<owner>/<repo>#<N>`, `selected(nodes, local, to_fleet,
fleet_of)` is the sorted targets to move, and `default_edit_fleet(target, old, new)` runs
`script/pull_request_body fleet` from this checkout. `selftest(expect)` runs this module's cases
inside the self-test of `script/orchestrator`.

BUGS. A handover's own body edit counts as activity of the target fleet for 120 minutes, so this
host cannot take the pull request back with `handover` until then even when that fleet never ran.
Undo it with `script/pull_request_body fleet <ref> --from <fleet> --to <local>`. The board read
covers at most `PAGES` pages of 50 open pull requests and fails when there are more; only an author
`trusted` accepts is read, so another author's pull request is never selected, taken or activity.
Activity is the head commit's `committedDate`, the body's `lastEditedAt` or `createdAt`, trusted
comments and reviews, and an owner `since`; an edit time on a comment or review is not read. A
comment or review by any trusted author, and an owner `since`, count as activity of the fleet that
the pull request names, whoever makes them, so #919's release route must run `handover` before its
own writes. Private repositories are not read (`is:public`): activity there does not keep a fleet
active, and a lane there is neither selected nor taken. Move it with
`script/pull_request_body fleet <ref> --from <fleet> --to <local>`.

Name: provisional, minted 2026-12-29 (UTC) by lane/918-handover in nifeos/agent_workflow#970 and
carried by lane/994-handover: the module and its `ACTIVITY_MINUTES`, `PAGES`, `SEARCH`, `FLEET`,
`TARGET`, `run_gh`, `read_open`, `newest`, `fleet_idle`, `target_of`, `selected`,
`default_edit_fleet`, `handover`, `load_beside`, `load_fleet_owner`, `load_stale` and `selftest`.
"""

import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import types

ACTIVITY_MINUTES = 120
PAGES = 10
SEARCH = 'is:pr is:open is:public archived:false org:nifeos org:partsfoundry'
FLEET = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]*')
TARGET = re.compile(r'(?P<repo>[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+)#(?P<number>[0-9]+)')


def load_beside(name):
    """The file `name` beside this one as a module, without writing `__pycache__`."""
    path = os.path.join(os.path.dirname(os.path.realpath(__file__)), name)
    module_name = name[:-3] if name.endswith('.py') else name
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader(module_name, path)
        spec = importlib.util.spec_from_loader(module_name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def load_fleet_owner():
    """`script/fleet_owner.py` beside this file as a module."""
    return load_beside('fleet_owner.py')


def load_stale():
    """`script/stale_lanes` beside this file as a module."""
    return load_beside('stale_lanes')


def run_gh(args):
    """The stdout of `gh` with the argument list `args`, or `RuntimeError`."""
    try:
        done = subprocess.run(['gh', *args], capture_output=True, text=True)
    except OSError as error:
        raise RuntimeError(str(error))
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or f'gh exited {done.returncode}')
    return done.stdout


def read_open(gh, trusted, pages=PAGES):
    """The trusted-author open pull request nodes of both organizations, at most `pages` pages.

    Leaves out a node that is not an object and one whose author `trusted` does not accept. Raises
    `ValueError` when an answer is malformed or when `pages` pages are not enough.
    """
    query = load_stale().SEARCH_QUERY
    kept = []
    cursor = None
    for _page in range(pages):
        args = ['api', 'graphql', '-f', 'query=' + query, '-f', 'q=' + SEARCH]
        if cursor is not None:
            args += ['-f', 'after=' + cursor]
        text = gh(args)
        try:
            answer = json.loads(text)
        except (TypeError, ValueError):
            raise ValueError('the handover search answer is malformed')
        if not isinstance(answer, dict):
            raise ValueError('the handover search answer is malformed')
        if answer.get('errors'):
            raise ValueError('the handover search answer holds errors')
        data = answer.get('data')
        if not isinstance(data, dict):
            raise ValueError('the handover search answer is malformed')
        search = data.get('search')
        if not isinstance(search, dict):
            raise ValueError('the handover search answer is malformed')
        nodes = search.get('nodes')
        if not isinstance(nodes, list):
            raise ValueError('the handover search answer is malformed')
        info = search.get('pageInfo')
        if (not isinstance(info, dict) or not isinstance(info.get('hasNextPage'), bool)
                or (info['hasNextPage']
                    and not (isinstance(info.get('endCursor'), str) and info['endCursor']))):
            raise ValueError('the handover search answer is malformed')
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if trusted(node.get('author')):
                kept.append(node)
        if not info['hasNextPage']:
            return kept
        cursor = info['endCursor']
    raise ValueError(f'the handover search has more than {pages} pages')


def newest(node, stale, trusted=None):
    """The newest UTC activity time of `node`, or None when it has none."""
    trusted = stale.wait_author_trusted if trusted is None else trusted
    times = []
    body = node.get('body') or ''
    edited = node.get('lastEditedAt') or node.get('createdAt')
    if edited:
        times.append(stale.parse_time(edited))
    commits = (node.get('commits') or {}).get('nodes') or []
    if commits:
        commit = (commits[0] or {}).get('commit') or {}
        when = commit.get('committedDate')
        if when:
            times.append(stale.parse_time(when))
    for kind, field in (('comments', 'createdAt'), ('reviews', 'submittedAt')):
        for item in (node.get(kind) or {}).get('nodes') or []:
            if item.get(field) and trusted(item.get('author')):
                times.append(stale.parse_time(item[field]))
    since = stale.parse_owner_since(body)
    if since is not None:
        times.append(since)
    return max(times) if times else None


def fleet_idle(nodes, fleet, now, fleet_of, stale, trusted=None):
    """True when no open pull request of `fleet` has activity later than `ACTIVITY_MINUTES` ago."""
    cutoff = now - datetime.timedelta(minutes=ACTIVITY_MINUTES)
    for node in nodes:
        if fleet_of(node.get('body') or '') != fleet:
            continue
        when = newest(node, stale, trusted)
        if when is not None and when > cutoff:
            return False
    return True


def target_of(node):
    """`<owner>/<repo>#<N>` for one search node."""
    return f"{node['repository']['nameWithOwner']}#{node['number']}"


def selected(nodes, local, to_fleet, fleet_of):
    """The sorted targets of the local fleet's lanes that are not already of `to_fleet`."""
    found = []
    for node in nodes:
        body = node.get('body') or ''
        if not body.split('\n', 1)[0].startswith('**Lane:**'):
            continue
        fleet = fleet_of(body)
        if fleet == local and fleet != to_fleet:
            found.append(target_of(node))
    return sorted(found)


def default_edit_fleet(target, old, new):
    """Run `script/pull_request_body fleet` from this checkout and return its exit code."""
    script = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'pull_request_body')
    done = subprocess.run([sys.executable, script, 'fleet', target, '--from', old, '--to', new])
    return done.returncode


def handover(to_fleet, refs=(), gh=run_gh, edit_fleet=None, now=None, local=None, stale=None,
             trusted=None, fleet_owner=None):
    """Move the named pull requests, or the selected local ones, to `to_fleet`; the exit code."""
    to_fleet = to_fleet.lower()
    edit_fleet = default_edit_fleet if edit_fleet is None else edit_fleet
    now = datetime.datetime.now(datetime.timezone.utc) if now is None else now
    fleet_owner = load_fleet_owner() if fleet_owner is None else fleet_owner
    local = fleet_owner.local_fleet() if local is None else local
    stale = load_stale() if stale is None else stale
    trusted = stale.wait_author_trusted if trusted is None else trusted
    refs = tuple(refs)

    def fleet_of(body):
        return fleet_owner.fleet_of(body, local)

    nodes = read_open(gh, trusted) if not refs or to_fleet == local else None
    error = False
    refusal = False

    def note(code):
        nonlocal error, refusal
        if code == 0:
            return
        if code == 3:
            refusal = True
        else:
            error = True

    if refs:
        for reference in refs:
            if to_fleet != local:
                note(edit_fleet(reference, local, to_fleet))
                continue
            found = next((node for node in nodes
                          if target_of(node).lower() == reference.lower()), None)
            if found is None:
                print(f'handover: {reference} is not an open pull request', file=sys.stderr)
                error = True
                continue
            target = target_of(found)
            body = found.get('body') or ''
            current = fleet_of(body)
            if current == local:
                print(f'{target} already of {local}')
                continue
            if not fleet_idle(nodes, current, now, fleet_of, stale, trusted):
                print(f'handover: fleet {current} is active; {target} is not taken',
                      file=sys.stderr)
                refusal = True
                continue
            note(edit_fleet(target, current, local))
    else:
        targets = selected(nodes, local, to_fleet, fleet_of)
        if not targets:
            print('handover: no pull requests selected')
            return 0
        for target in targets:
            note(edit_fleet(target, local, to_fleet))
    if error:
        return 1
    if refusal:
        return 3
    return 0


def selftest(expect):
    """Exercise the handover rules; each case passes a `(label, got, want)` to `expect`."""
    now = datetime.datetime(2026, 12, 30, 0, 0, 0, tzinfo=datetime.timezone.utc)
    old = '2026-01-01T00:00:00Z'
    owner_since = re.compile(r'\bsince\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?::\d{2})?Z')

    def parse_time(text):
        return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=datetime.timezone.utc)

    def parse_owner_since(body):
        matched = owner_since.search(body.split('\n')[0])
        if not matched:
            return None
        text = matched.group(1)
        if len(text) == 16:
            text += ':00'
        return parse_time(text + 'Z')

    def ago(minutes):
        return (now - datetime.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')

    def trusted(author):
        return isinstance(author, dict) and author.get('login') == 'calef'

    stale = types.SimpleNamespace(
        SEARCH_QUERY='query', parse_time=parse_time, parse_owner_since=parse_owner_since,
        wait_author_trusted=lambda author: False)
    fleet_owner = load_fleet_owner()
    query = load_stale().SEARCH_QUERY

    def author(login):
        return {'__typename': 'User', 'login': login}

    def lane_body(fleet, owner='none', since=old):
        return (f'**Lane:** `lane/x` · **Fleet:** `{fleet}` · **Owner:** `{owner}` '
                f'since {since}\nRest')

    def node(target, fleet='anvil', body=None, login='calef', created=old, edited=None,
             commit=old, comments=(), reviews=(), since=old):
        repository, number = target.split('#')
        return {
            'number': int(number),
            'repository': {'nameWithOwner': repository},
            'body': lane_body(fleet, since=since) if body is None else body,
            'author': author(login),
            'createdAt': created,
            'lastEditedAt': edited,
            'commits': {'nodes': [{'commit': {'committedDate': commit}}] if commit else []},
            'comments': {'nodes': list(comments)},
            'reviews': {'nodes': list(reviews)},
        }

    def page(nodes, has_next=False, cursor=None):
        return json.dumps({'data': {'search': {
            'nodes': nodes,
            'pageInfo': {'hasNextPage': has_next, 'endCursor': cursor}}}})

    def fixed_gh(nodes):
        return lambda args: page(nodes)

    def call(to_fleet, refs, gh, log, reply=0):
        out, err = io.StringIO(), io.StringIO()

        def edit(target, old_fleet, new_fleet):
            log.append((target, old_fleet, new_fleet))
            return reply(target, old_fleet, new_fleet) if callable(reply) else reply

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = handover(to_fleet, refs, gh=gh, edit_fleet=edit, now=now, local='anvil',
                            stale=stale, trusted=trusted, fleet_owner=fleet_owner)
        return code, log, out.getvalue(), err.getvalue()

    def no_gh(args):
        raise RuntimeError('the board must not be read')

    # 1. selection: first-line Lane only, local fleet, not already the target.
    board = [
        node('o/r#1', fleet='anvil'),
        node('o/r#2', fleet='anvil'),
        node('o/r#3', body='Text.\n**Lane:** `lane/x` · **Fleet:** `anvil` · '
                           f'**Owner:** `none` since {old}\n'),
        node('o/r#4', fleet='third'),
        node('o/r#5', fleet='elsewhere'),
        node('o/r#6', body='Text with no lane line.\n'),
    ]
    code, log, out, err = call('elsewhere', (), fixed_gh(board), [])
    expect('handover selects only first-line Lane local pull requests not already of the target',
           (code, log, out, err),
           (0, [('o/r#1', 'anvil', 'elsewhere'), ('o/r#2', 'anvil', 'elsewhere')], '', ''))

    # 2. a named handover to another fleet.
    log, gh_calls = [], []
    code, log, out, err = call('elsewhere', ('o/r#1',),
                               lambda args: gh_calls.append(args) or page([]), log)
    expect('handover hands a named lane to another fleet without reading the board',
           (code, log, gh_calls, err),
           (0, [('o/r#1', 'anvil', 'elsewhere')], [], ''))

    # 3. a quiet pull request of an active fleet is refused.
    board = [node('o/r#1', fleet='other', commit=old),
             node('o/r#2', fleet='other', commit=ago(10))]
    code, log, out, err = call('anvil', ('o/r#1',), fixed_gh(board), [])
    expect('handover refuses a quiet pull request of an active fleet',
           (code, log, err),
           (3, [], 'handover: fleet other is active; o/r#1 is not taken\n'))

    # 4. a quiet pull request of a fleet with no other open pull request is taken.
    board = [node('o/r#1', fleet='other', commit=old, created=old)]
    code, log, out, err = call('anvil', ('o/r#1',), fixed_gh(board), [])
    expect('handover takes a quiet pull request of an idle fleet',
           (code, log, out, err),
           (0, [('o/r#1', 'other', 'anvil')], '', ''))

    # 5. a named take that is already local.
    board = [node('o/r#1', fleet='anvil')]
    code, log, out, err = call('anvil', ('o/r#1',), fixed_gh(board), [])
    expect('handover says a named take that is already local and edits nothing',
           (code, log, out, err),
           (0, [], 'o/r#1 already of anvil\n', ''))

    # 6. a named take of a reference not on the board.
    board = [node('o/r#2', fleet='other')]
    code, log, out, err = call('anvil', ('o/r#9',), fixed_gh(board), [])
    expect('handover refuses a named take not on the open board',
           (code, log, err),
           (1, [], 'handover: o/r#9 is not an open pull request\n'))

    # 7. read_open: two pages, None and untrusted nodes left out, malformed answers refused.
    first, second = node('o/r#1', fleet='anvil'), node('o/r#3', fleet='anvil')
    untrusted = node('o/r#2', fleet='anvil', login='stranger')
    calls = []
    answers = iter([page([None, first, untrusted], True, 'c1'), page([second], False, None)])

    def two_pages(args):
        calls.append(args)
        return next(answers)

    got = read_open(two_pages, trusted)
    expect('read_open follows a second page and leaves out None and untrusted authors',
           (got, calls),
           ([first, second],
            [['api', 'graphql', '-f', 'query=' + query, '-f', 'q=' + SEARCH],
             ['api', 'graphql', '-f', 'query=' + query, '-f', 'q=' + SEARCH, '-f', 'after=c1']]))

    def malformed(reply, pages=PAGES):
        try:
            read_open(lambda args: reply, trusted, pages=pages)
            return None
        except ValueError:
            return 'ValueError'

    more_pages = page([], True, 'c')
    expect('read_open refuses a malformed answer and too many pages',
           (malformed('[]'),
            malformed(json.dumps({'errors': [{'message': 'x'}]})),
            malformed(json.dumps({'data': {}})),
            malformed(json.dumps({'data': {'search': {'nodes': {}}},
                                  'pageInfo': {'hasNextPage': False}})),
            malformed(json.dumps({'data': {'search': {
                'nodes': [], 'pageInfo': {'hasNextPage': True}}}})),
            malformed(more_pages, pages=2)),
           ('ValueError',) * 6)

    # 8. edit codes 1 and 3.
    code1 = call('elsewhere', ('o/r#1',), no_gh, [], reply=1)[0]
    code3 = call('elsewhere', ('o/r#1',), no_gh, [], reply=3)[0]
    expect('handover returns 1 on an edit error and 3 on an edit refusal',
           (code1, code3), (1, 3))

    # 9. --to the local fleet with no references.
    board = [node('o/r#1', fleet='anvil')]
    code, log, out, err = call('anvil', (), fixed_gh(board), [])
    expect('handover to the local fleet selects nothing and says so',
           (code, log, out, err),
           (0, [], 'handover: no pull requests selected\n', ''))

    # 10. an owner since within the window keeps a fleet active.
    board = [node('o/r#1', fleet='other', commit=old, since=ago(10))]
    code, log, out, err = call('anvil', ('o/r#1',), fixed_gh(board), [])
    expect('handover counts an owner since within 120 minutes as activity',
           (code, log, err),
           (3, [], 'handover: fleet other is active; o/r#1 is not taken\n'))

    # 11. an untrusted author's pull request is never selected, activity or taken.
    board = [node('o/r#7', fleet='anvil', login='stranger'),
             node('o/r#8', fleet='other', login='stranger', commit=ago(10)),
             node('o/r#9', fleet='other', commit=old)]
    gh = fixed_gh(board)
    sel_code, sel_log, sel_out, _ = call('elsewhere', (), gh, [])
    take_code, take_log, _, take_err = call('anvil', ('o/r#9',), gh, [])
    miss_code, miss_log, _, miss_err = call('anvil', ('o/r#8',), gh, [])
    expect('handover ignores an untrusted author pull request for selection, activity and takes',
           ((sel_code, sel_log, sel_out), (take_code, take_log, take_err),
            (miss_code, miss_log, miss_err)),
           ((0, [], 'handover: no pull requests selected\n'),
            (0, [('o/r#9', 'other', 'anvil')], ''),
            (1, [], 'handover: o/r#8 is not an open pull request\n')))

    # 12. exact 120-minute boundary: 120 is idle, 119 is active.
    board = [node('o/r#1', fleet='other', commit=ago(120))]
    idle_code, idle_log, _, _ = call('anvil', ('o/r#1',), fixed_gh(board), [])
    board = [node('o/r#2', fleet='third', commit=ago(119))]
    active_code, active_log, _, active_err = call('anvil', ('o/r#2',), fixed_gh(board), [])
    expect('handover treats exactly 120 minutes as idle and 119 minutes as active',
           ((idle_code, idle_log), (active_code, active_log, active_err)),
           ((0, [('o/r#1', 'other', 'anvil')]),
            (3, [], 'handover: fleet third is active; o/r#2 is not taken\n')))

    # 13. untrusted comments and reviews do not count; a trusted comment does.
    board = [node('o/r#1', fleet='other', commit=old,
                  comments=({'createdAt': ago(10), 'author': author('stranger')},),
                  reviews=({'submittedAt': ago(10), 'author': author('stranger')},))]
    untrusted_code, untrusted_log, _, _ = call('anvil', ('o/r#1',), fixed_gh(board), [])
    board = [node('o/r#2', fleet='third', commit=old,
                  comments=({'createdAt': ago(10), 'author': author('calef')},))]
    trusted_code, trusted_log, _, trusted_err = call('anvil', ('o/r#2',), fixed_gh(board), [])
    expect('handover counts only trusted comments and reviews as activity',
           ((untrusted_code, untrusted_log), (trusted_code, trusted_log, trusted_err)),
           ((0, [('o/r#1', 'other', 'anvil')]),
            (3, [], 'handover: fleet third is active; o/r#2 is not taken\n')))

    # 14. a trusted review or lastEditedAt 10 minutes old refuses the take, each alone.
    board = [node('o/r#1', fleet='other', commit=old,
                  reviews=({'submittedAt': ago(10), 'author': author('calef')},))]
    review_code, review_log, _, review_err = call('anvil', ('o/r#1',), fixed_gh(board), [])
    board = [node('o/r#2', fleet='third', commit=old, edited=ago(10))]
    edit_code, edit_log, _, edit_err = call('anvil', ('o/r#2',), fixed_gh(board), [])
    expect('handover refuses a take on a trusted review or a recent body edit',
           ((review_code, review_log, review_err),
            (edit_code, edit_log, edit_err)),
           ((3, [], 'handover: fleet other is active; o/r#1 is not taken\n'),
            (3, [], 'handover: fleet third is active; o/r#2 is not taken\n')))

    board = [node('o/r#1', fleet='other', commit=old),
             node('o/r#2', fleet='anvil', commit=ago(10)),
             node('o/r#3', fleet='third', commit=ago(10))]
    code, log, out, err = call('anvil', ('o/r#1',), fixed_gh(board), [])
    expect('handover takes an idle fleet while other fleets are active',
           (code, log, err), (0, [('o/r#1', 'other', 'anvil')], ''))

    codes = iter([3, 1])
    code = call('elsewhere', ('o/r#1', 'o/r#2'), no_gh, [], reply=lambda *a: next(codes))[0]
    expect('handover returns 1 when an edit is refused and another fails', code, 1)

    board = [node('o/r#1', fleet='other', commit=old)]
    code, log, out, err = call('Anvil', ('O/R#1',), fixed_gh(board), [])
    expect('handover reads the fleet and the reference without case',
           (code, log, err), (0, [('o/r#1', 'other', 'anvil')], ''))
