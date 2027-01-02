"""Say which of the runs that a stop or a power loss cut short cannot go on.

`script/orchestrator` imports this module; it is not a command. `status_lines` gives the
`interrupted` lines of `status`, each with the reason of `local_reason` when this host's files
already say that the fleet will not resume the run by itself: it is not a detached run of a lane
on a pull request, a Claude Code session ran it, it ended by itself, a session of its lane still
runs, a pass, an agent or a later run has its lane, or its worktree is gone. `later_run` leaves
out a helper junior of the run: a state whose `helper_of` is the record's session is not a later
run of it. `local_reason` gives a state with `helper_of` the reason `a helper junior is not
resumed: its senior or a pass takes its end`, right after the `lane_run` test. It asks GitHub
nothing, so a line with no reason does not promise that the pull request is still open or that the
lane still names the run.

THE GUARDS OF A RESUME. Nothing resumes a run yet: `pass_lock`, `slot` and `remote_reason` are for
the `start` of a later pull request, and only their cases call them. It must keep this order:

1. `pass_lock`, held until the last run is resumed, so no pass and no `script/orchestrator take`
   moves a lane meanwhile;
2. one `read_look`, and only then the gate opens: an open gate lets any start be admitted, and every
   admission removes the rows of dead launchers, which name the programs that those left;
3. `local_reason` of each run with that look, and for each without a reason `slot`: a row of the
   orchestrator's state and the worktree, as a start has them;
4. `remote_reason`, which reads the pull request and then takes a new look, with the first as
   `earlier`;
5. `script/opencode_junior continue --detach` at once, with the slot held until its launcher has the
   row.

The slot refuses a start that names a pull request, in that worktree. It does not refuse a `start
--issue`, a foreground `start` that names none, or a `continue`: one that begins between the look of
step 4 and the end of step 5 is not seen.

BUGS. A reason is read once: a run that starts a moment later is not seen. A line with no reason
does not promise that opencode knows the session, as for a run whose signal came before opencode
made one. A foreground `continue` writes no state, so a reason for one that `stop` ended is that of
the run before it. A foreground `continue` is not seen when it names its worktree by a relative path
or by one with a space, nor is the program that a killed foreground launcher left once an admission
has reclaimed its row. A `continue` of a reviewer in the worktree gives a reason too, while it runs.
Only the owner line tells of a foreground `start` that names the pull request in another worktree,
of a start in another worktree on an issue that the pull request does not close, and of a session
that no launcher started. `status` does not see a lane of a seat on an issue that the pull request
closes; `remote_reason` does. A launcher that starts after slot has removed the old row and before
the run is admitted gets no row, so it is not counted.

Name: provisional, minted 2026-12-23 (UTC) by lane/387-status-reasons, with its functions; `waits`,
`programs`, `issue_run`, `remote_reason`, `slot` and `pass_lock` are of 2026-12-24 (UTC), by
lane/387-resume-guards.
"""

import contextlib
import fcntl
import json
import os
import re
import time


def lane_run(junior, record):
    """Whether `record` is the state of a run that has a lane on a pull request of its own."""
    pull_request = record.get('pull_request')
    form = (re.fullmatch(junior.PULL_REQUEST_FORM, pull_request)
            if isinstance(pull_request, str) else None)
    return (form is not None and form[1] in junior.LEDGER_OWNERS
            and record.get('agent') in (junior.AGENT, *junior.LANE_ROLES)
            and all(isinstance(record.get(key), str) for key in ('worktree', 'owner', 'started')))


def later_run(junior, record, states):
    """Whether another run with a lane's role started on the pull request of `record` after it.
    A helper junior of `record` (`helper_of` is its session) is left out. Name: provisional,
    minted 2026-12-30 (UTC) by lane/891-junior-helper for the `helper_of` rule."""
    def order(state):
        return str(state.get('started')), str(state.get('session'))

    return any(str(other.get('pull_request')).lower() == record['pull_request'].lower()
               and other.get('session') != record['session']
               and other.get('agent') in junior.WRITING_ROLES and order(other) > order(record)
               and other.get('helper_of') != record['session']
               for other in states)


def continues_in(junior, words, here):
    """Whether `words` are a launcher's `continue` in the directory `here`. A foreground one has no
    row and writes no state."""
    if not junior.is_launcher_run(words):
        return False
    at = next(i for i, word in enumerate(words) if os.path.basename(word) == 'opencode_junior')
    return words[at + 1] == 'continue' and any(
        os.path.isabs(word) and os.path.realpath(word) == here for word in words[at + 2:])


def waits(record, junior, look):
    """Whether a queued start or a hand-off names the pull request of `record`, or is of a run that
    writes and has its worktree."""
    here = os.path.realpath(record['worktree'])
    for entry in look['waiting']:
        role, folder = entry.get('agent') or junior.AGENT, entry.get('worktree')
        if (str(entry.get('pull_request')).lower() == record['pull_request'].lower()
                or role in junior.WRITING_ROLES and isinstance(folder, str)
                and os.path.realpath(folder) == here):
            return True
    return False


def programs(junior, stopping, table):
    """`(pid, words, session)` of each process of `table`, the session of an opencode or Claude
    Code process of a run, else None."""
    for pid, (_parent, words) in sorted(table.items()):
        claude = stopping.claude_run(junior, words)
        yield pid, words, stopping.opencode_session(junior, words) or (claude and claude[0])


def program_pid(record, junior, stopping, look):
    """The pid of an opencode or Claude Code process of `record`'s session, or of a writing run on
    its pull request or in its worktree, or of a `continue` there, or None. A killed launcher can
    leave a program."""
    here = os.path.realpath(record['worktree'])
    # a foreground run has no state file, and its row outlives a killed launcher
    lane = {record['session'], *(row.get('session') for row in look['rows']
                                 if isinstance(row.get('dir'), str)
                                 and os.path.realpath(row['dir']) == here)}
    for other in look['states']:
        if (other.get('agent') in junior.WRITING_ROLES
                and (str(other.get('pull_request')).lower() == record['pull_request'].lower()
                     or other.get('worktree') == record['worktree'])):
            lane.add(other.get('session'))
    for pid, words, session in programs(junior, stopping, look['table']):
        if (session is not None and session in lane) or continues_in(junior, words, here):
            return pid
    return None


def local_reason(record, junior, module, passes, stopping, look):
    """Why the interrupted run `record` cannot be resumed, from the `look` of `read_look`, or
    None."""
    if not lane_run(junior, record):
        return 'not a detached run of a lane on a pull request'
    if record.get('helper_of') is not None:
        return 'a helper junior is not resumed: its senior or a pass takes its end'
    if record.get('model') in junior.CLAUDE_CODE_MODELS:
        return 'a Claude Code session is not continued'
    if record.get('status') != 'running' and record.get('exit') not in stopping.SIGNALLED_EXITS:
        return f"its state file says that it ended by itself, exit {record.get('exit')}"
    if not look['table']:
        return 'the process table cannot be read'
    pid = program_pid(record, junior, stopping, look)
    if pid is not None:
        return f'a session of its lane still runs, pid {pid}'
    if later_run(junior, record, look['states']):
        return 'a later run has its lane'
    entry = passes.return_entry(look['memory'], record)
    if entry is not None and (entry['step'] in passes.FOLLOWED or 'taken' in entry):
        return 'a pass or an agent took its lane'
    # a reviewer writes nothing, and only a junior's parent is a run of its lane
    writers = [other for other in look['states'] if other.get('agent') != junior.REVIEW_ROLE]
    records = look['records'] if record['agent'] == junior.AGENT else {}
    # not its own row: `interrupted` found that no launcher runs it
    if (waits(record, junior, look)
            or passes.lane_runs(junior, module, look['state'], record, writers, look['ids'],
                                records, caller=record['session'])):
        return 'a run or a waiting start has its lane'
    if not os.path.isdir(record['worktree']):
        return 'its worktree is gone'
    return None


def read_look(junior, module, passes, state, now, table, earlier=None):
    """What `local_reason` reads: the process `table`, the session `states`, the `rows` of the
    orchestrator's state that can have a lane, that `state` with such rows and requests alone, what
    is `waiting` (the arguments of those requests, and the hand-offs), the `memory` of the passes,
    and `ids` and `records` of the agent ledger. A damaged `pass.json` or
    an unreadable ledger raises `junior.Failure`. A review writes nothing, so its request is left
    out, and so is a row that says so, unless the ledger gives its session a role that writes or
    does not know it. `state` keeps of the rows only those whose pid is a launcher run in the
    table: a row outlives a power loss, and any process may have its pid after the boot. `rows`
    has those of the look `earlier` too, of which an admission may have removed some since."""
    round_ = passes.Round(junior, module, None, False, lambda: now, None, None, None, None, None)
    round_.read_memory()
    ids, records = passes.ledger_agents(junior)
    # before the session states: a `junior-start` that ends between the two reads left its state
    handed = junior.hand_offs() + junior.hand_offs(junior.HAND_OFF_STARTING)
    table = table()

    def may_write(row):
        # a foreground `start --issue` of a lane's role says `writes` false too, and does write
        agent = ids.by_handle(records, row.get('session'))
        return (row.get('writes') is not False or agent is None
                or agent['agent_type'] in junior.WRITING_ROLES)

    writing = [row for row in state['rows'] if may_write(row)]
    rows = [row for row in writing
            if row.get('pid') in table and junior.is_launcher_run(table[row['pid']][1])]
    queue = [entry for entry in state['queue']
             if (entry.get('args') or {}).get('agent') != junior.REVIEW_ROLE]
    return {'table': table, 'states': passes.session_states(junior),
            'rows': writing + (earlier['rows'] if earlier else []),
            'state': dict(state, rows=rows, queue=queue, helpers=[]),
            'waiting': [entry.get('args') or {} for entry in queue] + handed,
            'memory': round_.memory, 'ids': ids, 'records': records}


def status_lines(junior, module, passes, stopping, state, now, table=None):
    """The `interrupted` lines of `status`, each with why its run cannot be resumed, when this
    host's files say so."""
    cut = stopping.interrupted(junior, module, state, now)
    if not cut:
        return []
    look, unread = None, None
    try:
        look = read_look(junior, module, passes, state, now, table or junior.process_arguments)
    except junior.Failure as err:
        unread = str(err)
    lines = []
    for entry in cut:
        record = {**stopping.session_record(junior, entry[0]), 'session': entry[0]}
        reason = unread or local_reason(record, junior, module, passes, stopping, look)
        lines.append(stopping.interrupted_line(entry)
                     + (f' (cannot be resumed: {reason})' if reason else ''))
    return lines


def issue_run(issues, junior, stopping, look):
    """Whether a lane that a seat started on one of `issues`, each `<owner>/<repo>#<N>` in lower
    case, runs, waits in the queue or left its program. The row and the request of a start on an
    issue have the issue as their lane."""
    def on_issue(entry, key):
        return str(entry.get(key)).lower() in issues

    if any(on_issue(entry, 'lane') for entry in look['state']['rows'] + look['state']['queue']):
        return True
    going = {session for _pid, _words, session in programs(junior, stopping, look['table'])}
    named = ([row.get('session') for row in look['rows'] if on_issue(row, 'lane')]
             + [state.get('session') for state in look['states'] if on_issue(state, 'issue')])
    return any(session in going or junior.launcher_running(session) for session in named)


def remote_reason(record, junior, module, passes, stopping, look, gh_read=None):
    """Why the interrupted run `record` cannot be resumed, from one read of its pull request and
    then from `look()`, a new look at this host, or None. The look comes after the read, which can
    take a minute, so that it sees what started meanwhile. A lane role's start is refused when
    `private_reason` gives a reason. A read that fails is a reason."""
    try:
        fallback = junior.load_sonnet_fallback()
        node = fallback.read(record['pull_request'], gh_read or junior.gh_read)
        issues = fallback.class_arguments(node, record['pull_request'])[3]
        total = node['closingIssuesReferences']['totalCount']
        if node['state'] != 'OPEN':
            return f"its pull request is {node['state'].lower()}"
        named = junior.OWNER_LINE.search(node['body'])
        if named is None or named[1] != record['owner']:
            return f"its lane line names {named[1] if named else 'no owner'}"
        if total > len(issues):
            return 'its pull request closes more issues than one read shows'
        if record['agent'] in junior.LANE_ROLES:
            refused = junior.private_reason(record['pull_request'],
                                            read=gh_read or junior.gh_read)
            if refused is not None:
                return refused
        seen = look()
        if issue_run({f'{where}#{number}'.lower() for where, number in issues}, junior, stopping,
                     seen):
            return 'a run on an issue that its pull request closes has its lane'
        # its state now: it may have been continued, and have ended by itself, since `record`
        record = next((state for state in seen['states']
                       if state.get('session') == record['session']), {})
        return local_reason(record, junior, module, passes, stopping, seen)
    except Exception as err:
        return 'its pull request or this host cannot be read: ' + ' '.join(
            f'{type(err).__name__}: {err}'.split())[:200]


@contextlib.contextmanager
def slot(record, junior, module, passes, policy):
    """Hold a slot and the worktree of the interrupted run `record`, as a start of it would; gives
    why they cannot be had, or None. The slot counts under the cap of the agent that started the
    run. On leaving, the row goes, unless a launcher has made it its own."""
    session, path = record['session'], module.default_state_path()

    def leave():
        # in one hold of the lock: a launcher may take the row over at this moment
        with module.locked(path):
            state = module.load_state(path)
            state['rows'] = [row for row in state['rows']
                             if (row.get('session'), row.get('pid')) != (session, os.getpid())]
            module.save_state(path, state)

    try:
        ids, records = passes.ledger_agents(junior)
        own = ids.by_handle(records, session)
        owner = (record['owner'] if own is None or own['parent'] not in records
                 else junior.owner_of(ids, own['parent']))
        # a launcher takes its session's lock before it writes its pid on the row, so in this hold
        # of the state's lock a row with no launcher is an old one
        with module.locked(path):
            if junior.launcher_running(session):
                raise junior.Failure('a launcher runs it')
            state = module.load_state(path)
            state['rows'] = [row for row in state['rows'] if row.get('session') != session]
            module.save_state(path, state)
        # the policy's order is one of new starts, and an interrupted run comes before those
        answer = module.admit(policy, path, {}, session, owner,
                              os.path.basename(record['worktree']), os.getpid(), queue=False,
                              behind_queue=False)
        why = None if answer['admitted'] else answer['reason']
        if why is None:
            junior.claim_directory(path, session, record['worktree'], True, True)
    except (junior.Failure, module.Error) as err:
        why = str(err)
    except BaseException:
        leave()
        raise
    try:
        yield why
    finally:
        leave()


@contextlib.contextmanager
def pass_lock(module, passes, sleep=time.sleep):
    """Hold `pass.lock`, which a pass and `take` hold; gives whether it was free within
    `TAKE_SECONDS`."""
    os.makedirs(passes.folder(module), mode=0o700, exist_ok=True)
    lock = os.open(os.path.join(passes.folder(module), 'pass.lock'),
                   os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        held = False
        for waited in range(passes.TAKE_SECONDS + 1):
            if waited:
                sleep(1)
            with contextlib.suppress(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
        yield held
    finally:
        os.close(lock)


# ---- the self-test -----------------------------------------------------------------------------

def name(letter):
    return 'ses_' + letter * 26


def selftest(expect, junior, module, passes, stopping, say, scratch, person):
    """The cases over `scratch()` folders."""
    old, late = '2026-01-01T00:00:00Z', '2026-01-02T00:00:00Z'

    class Host:
        """Interrupted runs and a process table."""

        def __init__(self, home):
            self.home, self.table, self.locks = home, {1: (0, ['/sbin/init'])}, []
            self.patched = []
            self.at = passes.utc_clock().strftime(passes.TIME_FORMAT)
            module.set_stopped()

        def run(self, letter, number, stopped=True, **fields):
            """An interrupted run on pull request `number`."""
            session, owner = name(letter), f'opencode@h/{letter}'
            tree = os.path.join(self.home, letter)
            os.makedirs(tree, exist_ok=True)
            record = {'session': session, 'owner': owner, 'agent': junior.AGENT, 'model': None,
                      'pull_request': f'nifeos/example#{number}', 'worktree': tree,
                      'status': 'ended' if stopped else 'running', 'started': self.at,
                      'ended': self.at if stopped else None,
                      'exit': 'signal SIGTERM' if stopped else None, 'runs': 1}
            record.update(fields)
            junior.write_state(junior.session_path(session, '.json'), record)
            if stopped:
                state = module.load_state(module.default_state_path())
                state.setdefault('interrupted', []).append(
                    {'session': session, 'owner': owner, 'lane': 'l', 'started': self.at,
                     'at': self.at, 'pid': 1})
                module.save_state(module.default_state_path(), state)

        def hold(self, session):
            """Hold the lock of the session, as its launcher does."""
            lock = open(junior.session_path(session, '.lock'), 'w')
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.locks.append(lock)

        def patch(self, where, key, value):
            """Put `value` in place of the function `key` of the module `where`."""
            self.patched.append((where, key, getattr(where, key)))
            setattr(where, key, value)

        def seniors(self, bound):
            """A policy whose bound of Claude Code seniors is `bound`."""
            with open(os.environ[module.POLICY_ENV], 'w', encoding='utf-8') as f:
                f.write(f'[host]\nclaude_seniors = {bound}\n')

        def record(self):
            return {**stopping.session_record(junior, name('a')), 'session': name('a')}

        def look(self, earlier=None):
            return read_look(junior, module, passes, module.snapshot(), passes.utc_clock(),
                             lambda: self.table, earlier)

    @contextlib.contextmanager
    def host():
        with scratch() as home:
            made = Host(home)
            try:
                yield made
            finally:
                for lock in made.locks:
                    lock.close()
                for where, key, value in made.patched:
                    setattr(where, key, value)

    def of_pass(step, **more):
        def change(made):
            with open(os.path.join(passes.folder(module), 'pass.json'), 'w',
                      encoding='utf-8') as f:
                json.dump({'hand_offs': {}, 'starts': [], 'returns': {name('a'): {
                    'ended': made.at, 'at': made.at, 'step': step, 'failures': 0, **more}}}, f)
        return change

    def queued(agent, lane='l', folder=None, pull_request='nifeos/example#1'):
        def change(made):
            state = module.snapshot()
            state['queue'].append({'requested': old, 'owner': 'o', 'lane': lane, 'args': {
                'agent': agent, 'pull_request': pull_request,
                'worktree': folder and os.path.join(made.home, folder)}})
            module.save_state(module.default_state_path(), state)
        return change

    def handed(made):
        """A hand-off of another pull request in the run's worktree."""
        junior.write_state(junior.session_path(name('b'), junior.HAND_OFF), {
            'session': name('b'), 'pull_request': 'nifeos/example#2',
            'worktree': os.path.join(made.home, 'a')})

    def handed_and_gone(made):
        """A hand-off of the pull request that `junior-start` takes and finishes as the session
        states are read."""
        path, real = junior.session_path(name('b'), junior.HAND_OFF), passes.session_states
        junior.write_state(path, {'session': name('b'), 'pull_request': 'nifeos/example#1'})

        def read(*words):
            os.unlink(path)
            return real(*words)
        made.patch(passes, 'session_states', read)

    def another(started, agent='lane', **fields):
        return lambda made: junior.write_state(
            junior.session_path(name('b'), '.json'),
            {'session': name('b'), 'agent': agent, 'started': started, 'status': 'ended',
             'ended': late, 'exit': 0, 'pull_request': 'NifeOS/example#1', **fields})

    def row_of(letter, words, **fields):
        """A row of the session in the run's worktree, whose pid the process `words` has, or no
        process."""
        def change(made):
            state = module.snapshot()
            state['rows'].append(dict(module._row(name(letter), 'o', 'l', os.getpid()),
                                      dir=os.path.join(made.home, 'a'), **fields))
            module.save_state(module.default_state_path(), state)
            if words is not None:
                made.table[os.getpid()] = (1, words)
        return change

    launcher = ['python3', 'script/opencode_junior', 'start', '/w']

    def standing(letter, claude=False):
        """A program of the session that no launcher runs."""
        def change(made):
            # `opencode_session` takes a session that this host has a lock of
            with open(junior.session_path(name(letter), '.lock'), 'w'):
                pass
            words = ['opencode', 'run', '--standalone', '--agent', 'x', '--format', 'json',
                     '--session', name(letter)]
            if claude:
                words = ['claude', '-p', '--agent', 'senior-engineer', '--session-id',
                         junior.claude_session_id(name(letter)), '--agents', '{}']
            made.table[77] = (1, words)
        return change

    def killed(key, claude=False):
        """An earlier run of the lane, known by its `key`, whose program goes on."""
        def change(made):
            value = {'pull_request': 'NifeOS/example#1',
                     'worktree': os.path.join(made.home, 'a')}[key]
            junior.write_state(junior.session_path(name('b'), '.json'), {
                'session': name('b'), 'agent': 'senior-engineer', 'started': old,
                'status': 'running', key: value})
            standing('b', claude)(made)
        return change

    def continued(folder):
        """A foreground `continue` of a session with no state file and no row."""
        def change(made):
            made.hold(name('b'))
            made.table[77] = (1, ['python3', 'script/opencode_junior', 'continue',
                                  os.path.join(made.home, folder), name('b'), '/m'])
        return change

    def both(*changes):
        def change(made):
            for each in changes:
                each(made)
        return change

    def known(role):
        """The ledger gives the session that role."""
        ids = junior.load_agent_id()
        ids.mint(ids.default_ledger(), None, 'opencode', handle=name('b'), agent_type=role)

    def reviewed(made):
        """A review of the pull request that runs in the run's worktree."""
        known(junior.REVIEW_ROLE)
        another('2099-01-01T00:00:00Z', junior.REVIEW_ROLE)(made)
        row_of('b', launcher, writes=False)(made)
        made.hold(name('b'))

    def on_issue(words):
        """A foreground `start --issue` of a senior in the run's worktree: its row says that it
        does not write."""
        def change(made):
            known('senior-engineer')
            row_of('b', words, writes=False)(made)
        return change

    def child(made):
        """The run is a child of a session that runs."""
        ids, at = junior.load_agent_id(), junior.load_agent_id().default_ledger()
        parent = ids.mint(at, None, 'opencode', handle=name('p'))
        ids.mint(at, parent, 'opencode', handle=name('a'))
        made.hold(name('p'))

    senior = {'agent': 'senior-engineer'}
    lane_only = 'not a detached run of a lane on a pull request'
    taken = 'a pass or an agent took its lane'
    still = 'a session of its lane still runs, pid 77'
    for label, fields, change, reason in (
            ('no state file', None, None, lane_only),
            ('no pull request', {'pull_request': None}, None, lane_only),
            ('a pull request of a stranger', {'pull_request': 'o/r#1'}, None, lane_only),
            ('a reviewer', {'agent': junior.REVIEW_ROLE}, None, lane_only),
            ('a Sonnet senior', {'model': junior.CLAUDE_SONNET, **senior}, None,
             'a Claude Code session is not continued'),
            ('it ended by itself', {'exit': 0}, None,
             'its state file says that it ended by itself, exit 0'),
            ('a launcher error', {'exit': 'launcher error'}, None, None),
            ('a power loss', {'stopped': False}, None, None),
            ('no process table', {}, lambda made: made.table.clear(),
             'the process table cannot be read'),
            ('opencode still runs', {}, standing('a'), still),
            ('an earlier run whose launcher was killed', {}, killed('worktree'), still),
            ('a killed launcher of a Claude senior', {}, killed('pull_request', claude=True),
             still),
            ('a foreground continue', {}, continued('a'), still),
            ('a foreground continue in another worktree', {}, continued('b'), None),
            ('a foreground continue with the row of a killed start', {},
             both(continued('a'), row_of('b', None, writes=True)), still),
            ('a killed foreground launcher', {},
             both(standing('b'), row_of('b', None, writes=True)), still),
            ('a killed foreground launcher on an issue', senior,
             both(standing('b'), on_issue(None)), still),
            ('a foreground start on an issue', senior, on_issue(launcher),
             'a run or a waiting start has its lane'),
            ('a start that the ledger does not know yet', {},
             row_of('b', launcher, writes=False), 'a run or a waiting start has its lane'),
            ('a later run', {}, another('2099-01-01T00:00:00Z'), 'a later run has its lane'),
            ('a later helper junior', {}, another('2099-01-01T00:00:00Z', helper_of=name('a')),
             None),
            ('an interrupted helper junior', {'helper_of': name('p')}, None,
             'a helper junior is not resumed: its senior or a pass takes its end'),
            ('an earlier run', {}, another(old), None),
            ('a later reviewer', {}, another('2099-01-01T00:00:00Z', junior.REVIEW_ROLE), None),
            ('released by a pass', {}, of_pass('releasing', written='2026-12-01T00:00Z'), taken),
            ('returned by a pass', {}, of_pass('started', written='2026-12-01T00:00Z'), taken),
            ('taken by an agent', {}, of_pass('done', taken=old), taken),
            ('left by a pass', {}, of_pass('done'), None),
            ('a queued start', {}, queued('lane'), 'a run or a waiting start has its lane'),
            ('a queued review', {}, queued(junior.REVIEW_ROLE), None),
            ('a queued start on an issue in its worktree', {},
             queued('lane', 'nifeos/example#9', 'a', None),
             'a run or a waiting start has its lane'),
            ('a queued start on an issue in another worktree', {},
             queued('lane', 'nifeos/example#9', 'b', None), None),
            ('a queued run that writes nothing in its worktree', {},
             queued('research-gatherer', folder='a', pull_request=None), None),
            ('a hand-off in its worktree', {}, handed, 'a run or a waiting start has its lane'),
            ('a hand-off that ends as the states are read', {}, handed_and_gone,
             'a run or a waiting start has its lane'),
            ('a review that runs', {}, reviewed, None),
            ('a junior whose parent runs', {}, child, 'a run or a waiting start has its lane'),
            ('a senior whose parent runs', senior, child, None),
            ('its own row, whose pid another process has', {}, row_of('a', launcher), None),
            ('a row from before the boot, whose pid another process has', {},
             row_of('z', ['/usr/bin/other']), None),
            ('a launcher in its worktree', {}, row_of('z', launcher),
             'a run or a waiting start has its lane'),
            ('no worktree', {'worktree': '/nonexistent/w'}, None, 'its worktree is gone'),
            ('a senior', senior, None, None)):
        with host() as made:
            made.run('a', 1, **(fields or {}))
            if fields is None:
                os.unlink(junior.session_path(name('a'), '.json'))
            if change is not None:
                change(made)
            lines = status_lines(junior, module, passes, stopping, module.snapshot(),
                                 passes.utc_clock(), lambda: made.table)
            expect(f'resume reason: {label}', [line.partition(' (')[2] for line in lines],
                   ['' if reason is None else f'cannot be resumed: {reason})'])

    with host() as made:
        made.run('a', 1)
        os.makedirs(passes.folder(module), exist_ok=True)
        with open(os.path.join(passes.folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
            f.write('{')
        code, out, _err = say('status', count=lambda: 0, **person)
        expect('status with a damaged pass.json', (code, 'pass.json: cannot parse' in out),
               (0, True))

    with host() as made:
        made.run('a', 1)
        ledger = junior.load_agent_id().default_ledger()
        if os.path.exists(ledger):
            os.unlink(ledger)
        os.makedirs(ledger)
        code, out, _err = say('status', count=lambda: 0, **person)
        expect('status with an unreadable ledger',
               (code, '(cannot be resumed: cannot read the agent ledger' in out), (0, True))

    def pull(owner='opencode@h/a', text='', **fields):
        """What GitHub says of a pull request that closes issue 9 and whose lane line names
        `owner`."""
        body = f'**Lane:** `l` \u00b7 **Owner:** `{owner}` since 2026-12-01T00:00Z\n{text}'
        none = {'totalCount': 0, 'nodes': []}
        return dict({'state': 'OPEN', 'isDraft': True, 'isCrossRepository': False, 'body': body,
                     'lastEditedAt': None, 'createdAt': old, 'author': None, 'labels': none,
                     'files': none, 'comments': none, 'reviews': none,
                     'closingIssuesReferences': {'totalCount': 1, 'nodes': [
                         {'number': 9, 'repository': {'nameWithOwner': 'NifeOS/example'},
                          'labels': none}]}}, **fields)

    def seat_lane(issue, status='running', lock=True):
        """A lane that a seat started on `issue`, in a worktree of its own."""
        def change(made):
            junior.write_state(junior.session_path(name('b'), '.json'), {
                'session': name('b'), 'agent': 'lane', 'started': old, 'status': status,
                'issue': issue, 'pull_request': None, 'worktree': os.path.join(made.home, 'b')})
            if lock:
                made.hold(name('b'))
        return change

    def foreground(words):
        """A foreground `start --issue` on issue 9 in another worktree."""
        def change(made):
            known('senior-engineer')
            row_of('b', words, writes=False)(made)
            state = module.snapshot()
            state['rows'][-1].update(lane='nifeos/example#9', dir=os.path.join(made.home, 'b'))
            module.save_state(module.default_state_path(), state)
        return change

    labelled = {'totalCount': 1, 'nodes': [{'name': 'security'}]}
    on_the_issue = 'a run on an issue that its pull request closes has its lane'
    for label, fields, change, node, reason in (
            ('ours', {}, None, pull(), None),
            ('merged', {}, None, pull(state='MERGED'), 'its pull request is merged'),
            ('another owner', {}, None, pull('opencode@h/z'),
             'its lane line names opencode@h/z'),
            ('a released lane', {}, None, pull('none'), 'its lane line names none'),
            ('no lane line', {}, None, pull(body='x'), 'its lane line names no owner'),
            ('many issues', {}, None, pull(closingIssuesReferences=dict(
                pull()['closingIssuesReferences'], totalCount=2)),
             'its pull request closes more issues than one read shows'),
            ('a pull request that GitHub does not know', {}, None, None,
             "its pull request or this host cannot be read: "
             "TypeError: 'NoneType' object is not subscriptable"),
            ('no answer', {}, None, junior.Failure('gh is\ndown'),
             'its pull request or this host cannot be read: Failure: gh is down'),
            ('a lane of a seat', {}, seat_lane('nifeos/Example#9'), pull(), on_the_issue),
            ('a lane of a seat whose launcher was killed', {},
             both(seat_lane('nifeos/example#9', lock=False), standing('b')), pull(),
             on_the_issue),
            ('a lane of a seat that ended', {}, seat_lane('nifeos/example#9', 'ended', False),
             pull(), None),
            ('a lane of a seat on another issue', {}, seat_lane('nifeos/example#8'), pull(), None),
            ('a queued start on the issue', {}, queued('lane', 'nifeos/example#9', 'b', None),
             pull(), on_the_issue),
            ('a foreground start on the issue', {}, foreground(launcher), pull(), on_the_issue),
            ('a killed foreground start on the issue', {}, both(foreground(None), standing('b')),
             pull(), on_the_issue),
            ('a senior', senior, None, pull(), None),
            ('a senior of a security lane', senior, None, pull(labels=labelled), None),
            ('a senior of a lane that says it is one', senior, None, pull(text='Security: yes'),
             None),
            ('a senior of a security lane on a host with no Claude senior', senior,
             lambda made: made.seniors(0), pull(labels=labelled), None),
            ('a junior of a security lane', {}, None, pull(labels=labelled), None)):
        with host() as made:
            made.run('a', 1, **fields)
            made.seniors(1)
            if change is not None:
                change(made)

            def gh_read(*words):
                if words == ('api', 'repos/nifeos/example'):
                    return json.dumps({'private': False})
                if isinstance(node, Exception):
                    raise node
                return json.dumps({'data': {'repository': {'pullRequest': node}}})

            record, look = made.record(), made.look()
            expect(f'resume pull request: {label}',
                   (local_reason(record, junior, module, passes, stopping, look),
                    remote_reason(record, junior, module, passes, stopping, lambda: look,
                                  gh_read)), (None, reason))

    with host() as made:
        made.run('a', 1, **senior)
        made.seniors(1)
        private_node = pull(labels=labelled)

        def gh_read(*words):
            if words == ('api', 'repos/nifeos/example'):
                return json.dumps({'private': True})
            return json.dumps({'data': {'repository': {'pullRequest': private_node}}})

        record, look = made.record(), made.look()
        expect('resume pull request: a senior of a private security lane',
               (local_reason(record, junior, module, passes, stopping, look),
                remote_reason(record, junior, module, passes, stopping, lambda: look, gh_read)),
               (None, 'it carries the security label, and its repository is private; the '
                      'principal starts the senior of a private report'))

    for label, change, reason in (
            ('a lane of a seat', seat_lane('nifeos/example#9'), on_the_issue),
            ('a hand-off', handed, 'a run or a waiting start has its lane')):
        with host() as made:
            made.run('a', 1)

            def gh_read(*_words):
                change(made)
                return json.dumps({'data': {'repository': {'pullRequest': pull()}}})

            expect(f'resume pull request: {label} that starts while GitHub is read',
                   remote_reason(made.record(), junior, module, passes, stopping, made.look,
                                 gh_read), reason)

    with host() as made:
        made.run('a', 1)

        def gh_read(*_words):
            path = junior.session_path(name('a'), '.json')
            junior.write_state(path, dict(junior.read_state(path), exit=0, runs=2))
            return json.dumps({'data': {'repository': {'pullRequest': pull()}}})

        expect('resume pull request: the run ends by itself while GitHub is read',
               remote_reason(made.record(), junior, module, passes, stopping, made.look, gh_read),
               'its state file says that it ended by itself, exit 0')

    with host() as made:
        made.run('a', 1)
        module.set_gate(module.STARTED)

        def broken(*_words):
            raise OSError('no disk')
        made.patch(junior, 'claim_directory', broken)
        with contextlib.suppress(OSError), slot(made.record(), junior, module, passes,
                                                module.load_policy(announce=False)):
            pass
        expect('resume slot: an unforeseen error leaves no row', module.snapshot()['rows'], [])

    with host() as made:
        made.run('a', 1)
        module.set_gate(module.STARTED)

        def taken_then_broken(*_words):
            module.register_pid(name('a'), os.getppid())
            raise OSError('no disk')
        made.patch(junior, 'claim_directory', taken_then_broken)
        with contextlib.suppress(OSError), slot(made.record(), junior, module, passes,
                                                module.load_policy(announce=False)):
            pass
        expect('resume slot: an unforeseen error leaves the row of a launcher that took it over',
               [row['pid'] for row in module.snapshot()['rows']], [os.getppid()])

    with host() as made:
        made.run('a', 1)
        module.set_gate(module.STARTED)
        real_agents = passes.ledger_agents
        real_locked = module.locked

        def before_the_hold(path):
            """A launcher starts just before the next hold of the state's lock."""
            module.locked = real_locked
            made.hold(name('a'))
            module.register_pid(name('a'), os.getppid())
            return real_locked(path)

        def launcher_starts(*words):
            made.patch(module, 'locked', before_the_hold)
            return real_agents(*words)
        row_of('a', None, pid=2 ** 22 + 1)(made)
        made.patch(passes, 'ledger_agents', launcher_starts)
        with slot(made.record(), junior, module, passes,
                  module.load_policy(announce=False)) as why:
            pass
        expect('resume slot: a launcher that starts while the ledger is read keeps its row',
               (why, [row['pid'] for row in module.snapshot()['rows']]),
               ('a launcher runs it', [os.getppid()]))

    def with_row(letter, owner='o', **fields):
        def change(made):
            state = module.snapshot()
            state['rows'].append(dict(module._row(name(letter), owner, 'l', os.getppid()),
                                      **fields))
            module.save_state(module.default_state_path(), state)
        return change

    def busy(made):
        with_row('b', dir=os.path.join(made.home, 'a'), writes=True)(made)
        known('lane')

    def helper_in_tree(made):
        state = module.snapshot()
        state.setdefault('helpers', []).append(dict(
            module._row(name('h'), 'o', 'l', os.getpid()), slot=name('a'),
            dir=made.record()['worktree']))
        module.save_state(module.default_state_path(), state)

    def parented(made):
        ids, at = junior.load_agent_id(), junior.load_agent_id().default_ledger()
        parent = ids.mint(at, None, 'opencode', handle=name('p'))
        ids.mint(at, parent, 'opencode', handle=name('a'))
        made.parent = junior.owner_of(ids, parent)

    for label, slots, per_owner, change, word in (
            ('free', 1, 1, None, None),
            ('the row of the run that was cut short', 1, 1, with_row('a'), None),
            ('the owner of the agent that started it', 1, 1, parented, None),
            ('all taken', 1, 9, with_row('b'), 'slots full 1/1'),
            ('the cap of its owner', 9, 1, with_row('b', 'opencode@h/a'), 'per_owner cap 1/1'),
            ('a busy worktree', 9, 9, busy, 'still runs in'),
            ('a helper in its worktree', 9, 9, helper_in_tree, None),
            ('a stopped fleet', 9, 9, lambda made: module.set_stopped(),
             'the fleet is paused since'),
            ('its launcher', 9, 9, lambda made: made.hold(name('a')), 'a launcher runs it')):
        with host() as made:
            made.run('a', 1)
            module.set_gate(module.STARTED)
            made.parent = 'opencode@h/a'
            if change is not None:
                change(made)
            policy = dict(module.load_policy(announce=False), slots=slots, per_owner=per_owner)

            def mine():
                return [(row['owner'], row['pid'], row.get('dir'), row.get('writes'))
                        for row in module.snapshot()['rows'] if row['session'] == name('a')]

            with slot(made.record(), junior, module, passes, policy) as why:
                during = mine()
            want = ([] if word else
                    [(made.parent, os.getpid(), os.path.realpath(made.record()['worktree']),
                      True)])
            expect(f'resume slot: {label}',
                   (why if word is None else word in str(why), word or during, mine()),
                   (None if word is None else True, word or want, []))

    with host() as made:
        made.run('a', 1)
        module.set_gate(module.STARTED)
        with slot(made.record(), junior, module, passes, module.load_policy(announce=False)):
            module.register_pid(name('a'), os.getppid())
        expect('resume slot: a launcher that took it over keeps it',
               [row['pid'] for row in module.snapshot()['rows']], [os.getppid()])

    with host() as made:
        made.run('a', 1)
        module.set_gate(module.STARTED)
        real, took = module.locked, []

        @contextlib.contextmanager
        def then_taken(path):
            """A launcher asks for the row right after the first hold of the state's lock."""
            with real(path):
                yield
            module.locked = real
            took.append(module.register_pid(name('a'), os.getppid()))
        with slot(made.record(), junior, module, passes, module.load_policy(announce=False)):
            made.patch(module, 'locked', then_taken)
        expect('resume slot: no launcher loses a row that it was given',
               (took, module.snapshot()['rows']), ([False], []))

    for label, change, reason in (
            ('nothing else', None, None),
            ('the program of a killed foreground launcher',
             both(standing('b'), row_of('b', None, writes=True, pid=2 ** 22 + 1)), still)):
        with host() as made:
            made.run('a', 1)
            module.set_gate(module.STARTED)
            if change is not None:
                change(made)
            first, policy = made.look(), module.load_policy(announce=False)
            with slot(made.record(), junior, module, passes, policy) as why:
                rows = [row['session'] for row in module.snapshot()['rows']]
                found = local_reason(made.record(), junior, module, passes, stopping,
                                     made.look(first))
            expect(f'resume: the look after the slot finds {label}', (why, rows, found),
                   (None, [name('a')], reason))

    with host() as made:
        waits_of = []
        with pass_lock(module, passes, waits_of.append) as first:
            with pass_lock(module, passes, waits_of.append) as second:
                pass
        with pass_lock(module, passes, waits_of.append) as third:
            pass
        expect('resume: the lock of a pass', (first, second, third, waits_of),
               (True, False, True, [1] * passes.TAKE_SECONDS))
