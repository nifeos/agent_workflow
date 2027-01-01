"""The one order of work: the place of an issue or a pull request in Next and the waiting graph.

The home of the order is `skills/queue/order-of-work.md`. `places` gives the effective waiting
graph over accepted open issues, `place` gives an item's place from that graph and its own fields,
`reason` gives the words of that place for status, `startable` says whether an item may start,
`choose` picks the first startable item, and `issue_item` and `pull_request_item` build the plain
items `place` reads. Every name here is provisional, minted 2026-12-29 (UTC) in
nifeos/agent_workflow#965.

The order is: a red `main`; an item marked `waited`, which an open pull request waits for; urgent
work, started or not, oldest first; started work high to low, oldest first within each level; work
not started high to low, oldest first within each level; with `backlog_last` an issue in `Backlog`
after every not-started issue that is not in `Backlog`; tie by lowercased ref. An item with no level
counts as medium; an issue in `Backlog` is not startable when `backlog_gate` is true. An issue
takes the highest level, and the started state, of every issue that waits for it.
"""

import sys

LEVELS = ('low', 'medium', 'high', 'urgent')   # lowest first, as triage.LEVELS
DEFAULT_LEVEL = 'medium'
STARTED = ('In progress', 'In review')
BACKLOG = 'Backlog'
TODO = 'Todo'

_EXCLUDED_LABELS = ('needs-bench', 'needs-architect')
_CLEANUP_TITLE = 'Cleanup: small findings'
_PRIVATE_REF = 'a private repository'


def _label_names(issue):
    """The names of an issue's labels, whether each label is a dict with `name` or a string."""
    names = set()
    for label in issue.get('labels') or ():
        name = label.get('name') if isinstance(label, dict) else label
        if isinstance(name, str):
            names.add(name)
    return names


def issue_item(issue, repository=None):
    """A plain item for `place` from an issue as `triage.issues` or `deps.waiting_graph` gives it."""
    ref = issue.get('ref') or f"{repository or ''}#{issue.get('number')}"
    level = issue.get('priority')
    status = issue.get('status')
    return {
        'ref': ref.lower(),
        'status': status,
        'level': level if level in LEVELS else None,
        'created': issue.get('createdAt') or '',
        'red': 'main-red' in _label_names(issue),
        'started': status in STARTED,
        'open_pull_request': False,
    }


def pull_request_item(pull_request, level=None, created=''):
    """A plain item for `place` from an open pull request."""
    return {
        'ref': pull_request.lower(),
        'status': None,
        'level': level if level in LEVELS else None,
        'created': created,
        'red': False,
        'started': True,
        'open_pull_request': True,
    }


def places(issues, edges, started_refs=()):
    """The effective waiting graph for the order, per lowercased ref.

    Each entry is `{'own', 'level', 'behind', 'source', 'started'}`. It walks accepted open issues
    only, skips an issue carrying `needs-bench`, `needs-architect` or the cleanup title without
    counting it or walking through it, and takes the highest effective Priority, the count behind
    and the source over itself and every issue that waits for it through `(blocker, blocked)` edges.
    An unset Priority counts as `DEFAULT_LEVEL`; `own` stays None when the field is unset. `started`
    is true when the issue's status is in `STARTED`, its ref is in `started_refs`, or any issue
    that waits for it is started.
    """
    by_key = {}
    for issue in issues:
        if not issue.get('accepted'):
            continue
        if issue.get('state') not in (None, 'OPEN'):
            continue
        by_key[issue['ref'].lower()] = issue
    started_keys = {ref.lower() for ref in started_refs}
    adjacency = {key: set() for key in by_key}
    for edge in edges:
        blocker, blocked = edge[0], edge[1]
        bkey, ckey = blocker.lower(), blocked.lower()
        if bkey in by_key and ckey in by_key:
            adjacency[bkey].add(ckey)
    adjacency = {key: sorted(targets) for key, targets in adjacency.items()}

    def excluded(issue):
        return (bool(_label_names(issue) & set(_EXCLUDED_LABELS))
                or issue.get('title') == _CLEANUP_TITLE)

    def own_field(issue):
        level = issue.get('priority')
        return level if level in LEVELS else None

    def effective(issue):
        return own_field(issue) or DEFAULT_LEVEL

    def started_here(key):
        issue = by_key[key]
        return issue.get('status') in STARTED or key in started_keys

    order = {}
    for root_key in sorted(by_key):
        root = by_key[root_key]
        own = own_field(root)
        own_level = own or DEFAULT_LEVEL
        visited = {root_key}
        stack = list(adjacency[root_key])
        reachable = []
        while stack:
            key = stack.pop()
            if key in visited:
                continue
            visited.add(key)
            if excluded(by_key[key]):
                continue
            reachable.append(key)
            stack.extend(adjacency[key])
        winner = own_level
        for key in reachable:
            level = effective(by_key[key])
            if LEVELS.index(level) > LEVELS.index(winner):
                winner = level
        source = None
        if LEVELS.index(winner) > LEVELS.index(own_level):
            at_winner = [key for key in reachable if effective(by_key[key]) == winner]
            chosen = min(at_winner, key=lambda key: (
                str(by_key[key].get('repository') or '').lower(),
                by_key[key].get('number') or 0, key))
            issue = by_key[chosen]
            if issue.get('private') and not root.get('private'):
                source = _PRIVATE_REF
            else:
                source = issue.get('ref') or chosen
        started = started_here(root_key) or any(started_here(key) for key in reachable)
        order[root_key] = {'own': own, 'level': winner, 'behind': len(reachable),
                           'source': source, 'started': bool(started)}
    return order


def place(item, places=None, backlog_last=False):
    """The place of an item, smallest first: a tuple whose order is the one order of work."""
    ref = (item.get('ref') or '').lower()
    entry = (places or {}).get(ref) or {}
    own = item.get('level') if item.get('level') in LEVELS else None
    from_entry = entry.get('level') if entry.get('level') in LEVELS else None
    levels = [level for level in (own, from_entry) if level is not None]
    level = max(levels, key=LEVELS.index) if levels else DEFAULT_LEVEL
    started = bool(item.get('started') or item.get('status') in STARTED
                   or item.get('open_pull_request') or entry.get('started'))
    if item.get('red'):
        group = 0
    elif item.get('waited'):
        group = 1
    elif level == 'urgent':
        group = 2
    elif started:
        group = 3
    else:
        group = 4
    backlog = 1 if backlog_last and group == 4 and item.get('status') == BACKLOG else 0
    rank = 0 if group in (0, 1, 2) else -LEVELS.index(level)
    return (group, backlog, rank, item.get('created') or '9999', ref)


def reason(item, places=None, backlog_last=False):
    """The words of the place for status."""
    ref = (item.get('ref') or '').lower()
    entry = (places or {}).get(ref) or {}
    own = item.get('level') if item.get('level') in LEVELS else None
    from_entry = entry.get('level') if entry.get('level') in LEVELS else None
    levels = [level for level in (own, from_entry) if level is not None]
    level = max(levels, key=LEVELS.index) if levels else DEFAULT_LEVEL
    started = bool(item.get('started') or item.get('status') in STARTED
                   or item.get('open_pull_request') or entry.get('started'))
    if item.get('red'):
        words = 'red main'
    elif item.get('waited'):
        words = 'waited for by an open pull request'
    elif level == 'urgent':
        words = 'urgent'
    elif started:
        words = f'started {level}'
    else:
        words = f'not started {level}'
    if backlog_last and item.get('status') == BACKLOG:
        words += ', in Backlog'
    if entry.get('source'):
        words += f", raised by {entry.get('source')}"
    return words


def startable(item, backlog_gate=False):
    """False for an issue in `Backlog` when `backlog_gate` is true, else true."""
    return not (backlog_gate and item.get('status') == BACKLOG)


def choose(items, can_start=lambda _item: True, places=None, backlog_last=False):
    """The first item in the one order of work that `can_start` accepts, else None."""
    for item in sorted(items, key=lambda one: place(one, places, backlog_last)):
        if can_start(item):
            return item
    return None


def selftest():
    cases = []

    def check(label, got, want):
        cases.append((label, got, want))

    def raw(number, priority=None, status=None, created='2026-12-01T00:00:00Z',
            labels=(), repository='o/r', title=None, accepted=True, private=False):
        return {'ref': f'{repository}#{number}', 'repository': repository, 'number': number,
                'priority': priority, 'status': status, 'createdAt': created,
                'labels': [{'name': name} for name in labels],
                'title': title if title is not None else f'issue {number}',
                'accepted': accepted, 'private': private}

    def item(issue):
        return issue_item(issue, issue.get('repository'))

    red = item(raw(1, 'low', labels=('main-red',), created='2026-12-02T00:00:00Z'))
    urgent = item(raw(2, 'urgent', created='2026-12-01T00:00:00Z'))
    check('red main before urgent',
          (choose([urgent, red]) or {}).get('ref'), red['ref'])

    urgent_todo = item(raw(3, 'urgent', status=TODO, created='2026-12-02T00:00:00Z'))
    high_pr = pull_request_item('o/r#9', level='high', created='2026-12-01T00:00:00Z')
    check('urgent not started before high pull request',
          (choose([high_pr, urgent_todo]) or {}).get('ref'), urgent_todo['ref'])

    older_urgent = item(raw(4, 'urgent', status=TODO, created='2026-12-01T00:00:00Z'))
    newer_urgent = item(raw(5, 'urgent', status='In progress', created='2026-12-02T00:00:00Z'))
    check('older urgent not started before newer urgent started',
          (choose([newer_urgent, older_urgent]) or {}).get('ref'), older_urgent['ref'])

    low_pr = pull_request_item('o/r#10', level='low', created='2026-12-03T00:00:00Z')
    high_todo = item(raw(6, 'high', status=TODO, created='2026-12-01T00:00:00Z'))
    check('low pull request before high issue not started',
          (choose([high_todo, low_pr]) or {}).get('ref'), low_pr['ref'])

    in_progress = {'ref': 'o/r#7', 'status': 'In progress', 'level': 'medium',
                   'created': '2026-12-02T00:00:00Z'}
    older_todo = {'ref': 'o/r#8', 'status': TODO, 'level': 'medium',
                  'created': '2026-12-01T00:00:00Z'}
    check('In progress without a pull request before older Todo',
          (choose([older_todo, in_progress]) or {}).get('ref'), 'o/r#7')

    low_blocker = raw(11, 'low', status=TODO)
    started_high = raw(12, 'high', status='In progress')
    other_high = raw(13, 'high', status=TODO)
    blocker_order = places([low_blocker, started_high, other_high],
                           [('o/r#11', 'o/r#12')])
    entry = blocker_order['o/r#11']
    check('a blocker takes the place of what waits for it',
          (entry.get('started'), entry.get('level'), entry.get('behind'), entry.get('source'),
           place(item(low_blocker), blocker_order) < place(item(other_high), blocker_order)),
          (True, 'high', 1, 'o/r#12', True))

    backlog_blocker = raw(14, 'low', status=BACKLOG, created='2026-12-03T00:00:00Z')
    started_high2 = raw(15, 'high', status='In progress', created='2026-12-02T00:00:00Z')
    started_low = raw(16, 'low', status='In progress', created='2026-12-01T00:00:00Z')
    high_todo2 = raw(17, 'high', status=TODO, created='2026-12-01T00:00:00Z')
    backlog_order = places([backlog_blocker, started_high2, started_low, high_todo2],
                           [('o/r#14', 'o/r#15')])
    check('a Backlog blocker goes with started work whatever its status',
          (backlog_order['o/r#14'].get('started'),
           (choose([item(high_todo2), item(started_low), item(backlog_blocker)],
                   places=backlog_order) or {}).get('ref')),
          (True, 'o/r#14'))

    high_item = item(raw(18, 'high', status=TODO))
    no_level = item(raw(19, None, status=TODO))
    low_item = item(raw(20, 'low', status=TODO))
    no_level_order = places([raw(21, None, status=TODO), raw(22, 'low', status=TODO),
                             raw(23, 'low', status=TODO), raw(24, None, status=TODO)],
                            [('o/r#21', 'o/r#22'), ('o/r#23', 'o/r#24')])
    check('no level counts as medium',
          (place(high_item) < place(no_level) < place(low_item),
           no_level_order['o/r#21'].get('level'),
           no_level_order['o/r#23'].get('level'),
           no_level_order['o/r#23'].get('source')),
          (True, 'medium', 'medium', 'o/r#24'))

    backlog_high = item(raw(25, 'high', status=BACKLOG, created='2026-12-01T00:00:00Z'))
    todo_low = item(raw(26, 'low', status=TODO, created='2026-12-02T00:00:00Z'))
    check('Todo before Backlog only with the gate on',
          ((choose([backlog_high, todo_low], backlog_last=True) or {}).get('ref'),
           (choose([backlog_high, todo_low], backlog_last=False) or {}).get('ref')),
          ('o/r#26', 'o/r#25'))

    first_item = item(raw(27, 'urgent', status=TODO, created='2026-12-01T00:00:00Z'))
    second_item = item(raw(28, 'medium', status=TODO, created='2026-12-02T00:00:00Z'))
    check('a waiting item gives its place to the next',
          ((choose([second_item, first_item],
                   can_start=lambda one: one['ref'] != first_item['ref']) or {}).get('ref'),
           choose([first_item], can_start=lambda _one: False)),
          (second_item['ref'], None))

    red_item = item(raw(30, 'low', labels=('main-red',)))
    urgent_item = item(raw(31, 'urgent', status=TODO))
    started_high_item = item(raw(32, 'high', status='In progress'))
    not_started_medium = item(raw(33, 'medium', status=TODO))
    backlog_medium = item(raw(34, 'medium', status=BACKLOG))
    raised_item = item(raw(35, 'low', status=TODO))
    check('reasons',
          (reason(red_item), reason(urgent_item), reason(started_high_item),
           reason(not_started_medium), reason(backlog_medium, backlog_last=True),
           reason(backlog_medium, backlog_last=False),
           reason(raised_item, {'o/r#35': {'level': 'high', 'source': 'o/r#99'}})),
          ('red main', 'urgent', 'started high', 'not started medium',
           'not started medium, in Backlog', 'not started medium',
           'not started high, raised by o/r#99'))

    backlog_urgent = item(raw(36, 'urgent', status=BACKLOG))
    backlog_high2 = item(raw(37, 'high', status=BACKLOG))
    todo_item = item(raw(38, 'low', status=TODO))
    check('startable',
          (startable(backlog_urgent, backlog_gate=True),
           startable(backlog_high2, backlog_gate=True),
           startable(backlog_high2, backlog_gate=False),
           startable(todo_item, backlog_gate=True)),
          (False, False, True, True))

    full_issue = raw(40, 'high', status='In progress', created='2026-12-05T00:00:00Z',
                     labels=('main-red',))
    missing = raw(41, None, status=None, created=None)
    string_label = {'number': 42, 'ref': 'O/R#42', 'priority': 'urgent', 'status': 'In review',
                    'createdAt': '2026-12-06T00:00:00Z', 'labels': ['main-red']}
    check('items',
          (issue_item(full_issue, 'o/r'),
           issue_item(missing, 'o/r'),
           issue_item(string_label, 'o/r'),
           pull_request_item('O/R#90', level='high', created='2026-12-04T00:00:00Z')),
          ({'ref': 'o/r#40', 'status': 'In progress', 'level': 'high',
            'created': '2026-12-05T00:00:00Z', 'red': True, 'started': True,
            'open_pull_request': False},
           {'ref': 'o/r#41', 'status': None, 'level': None, 'created': '',
            'red': False, 'started': False, 'open_pull_request': False},
           {'ref': 'o/r#42', 'status': 'In review', 'level': 'urgent',
            'created': '2026-12-06T00:00:00Z', 'red': True, 'started': True,
            'open_pull_request': False},
           {'ref': 'o/r#90', 'status': None, 'level': 'high',
            'created': '2026-12-04T00:00:00Z', 'red': False, 'started': True,
            'open_pull_request': True}))

    older_urgent_higher = item(raw(44, 'urgent', status=TODO, created='2026-12-01T00:00:00Z'))
    newer_urgent_lower = item(raw(43, 'urgent', status=TODO, created='2026-12-02T00:00:00Z'))
    check('older urgent with higher ref before newer urgent',
          (choose([newer_urgent_lower, older_urgent_higher]) or {}).get('ref'),
          older_urgent_higher['ref'])

    older_started = item(raw(46, 'high', status='In progress', created='2026-12-01T00:00:00Z'))
    newer_started = item(raw(45, 'high', status='In progress', created='2026-12-02T00:00:00Z'))
    check('older started with higher ref before newer started',
          (choose([newer_started, older_started]) or {}).get('ref'),
          older_started['ref'])

    older_not_started = item(raw(48, 'medium', status=TODO, created='2026-12-01T00:00:00Z'))
    newer_not_started = item(raw(47, 'medium', status=TODO, created='2026-12-02T00:00:00Z'))
    check('older not started with higher ref before newer not started',
          (choose([newer_not_started, older_not_started]) or {}).get('ref'),
          older_not_started['ref'])

    started_order = places([raw(49, 'low', status=TODO)], [], started_refs=('O/R#49',))
    check('started_refs marks an issue started',
          (started_order['o/r#49'].get('started'),
           (choose([item(raw(50, 'high', status=TODO)), item(raw(49, 'low', status=TODO))],
                   places=started_order) or {}).get('ref')),
          (True, 'o/r#49'))

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'order_of_work selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'order_of_work selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(selftest() if '--selftest' in sys.argv[1:] else 2)
