"""Say which of the runs that a stop or a power loss cut short cannot go on.

`script/orchestrator` imports this module; it is not a command. `status_lines` gives the
`interrupted` lines of `status`, each with the reason of `local_reason` when this host's files
already say that the fleet will not resume the run by itself: it is not a detached run of a lane
on a pull request, a Claude Code session ran it, it ended by itself, a session of its lane still
runs, a pass, an agent or a later run has its lane, or its worktree is gone. It asks GitHub
nothing, so a line with no reason does not promise that the pull request is still open or that the
lane still names the run.

BUGS. A reason is read once: a run that starts a moment later is not seen. A line with no reason
does not promise that opencode knows the session, as for a run whose signal came before opencode
made one. A foreground `continue` writes no state, so a reason for one that `stop` ended is that of
the run before it. A foreground `continue` is not seen when it names its worktree by a relative path
or by one with a space, nor is the program that a killed foreground launcher left once an admission
has reclaimed its row. A `continue` of a reviewer in the worktree gives a reason too, while it runs.
Neither a queued `start --issue` in the worktree nor a lane of a seat on an issue that the pull
request closes is seen; the next pull request looks for both.

Name: provisional, minted 2026-12-23 (UTC) by lane/387-status-reasons, with its functions.
"""

import contextlib
import fcntl
import json
import os
import re


def lane_run(junior, record):
    """Whether `record` is the state of a run that has a lane on a pull request of its own."""
    pull_request = record.get('pull_request')
    form = (re.fullmatch(junior.PULL_REQUEST_FORM, pull_request)
            if isinstance(pull_request, str) else None)
    return (form is not None and form[1] in junior.LEDGER_OWNERS
            and record.get('agent') in (junior.AGENT, *junior.LANE_ROLES)
            and all(isinstance(record.get(key), str) for key in ('worktree', 'owner', 'started')))


def later_run(junior, record, states):
    """Whether another run with a lane's role started on the pull request of `record` after it."""
    def order(state):
        return str(state.get('started')), str(state.get('session'))

    return any(str(other.get('pull_request')).lower() == record['pull_request'].lower()
               and other.get('session') != record['session']
               and other.get('agent') in junior.WRITING_ROLES and order(other) > order(record)
               for other in states)


def continues_in(junior, words, here):
    """Whether `words` are a launcher's `continue` in the directory `here`. A foreground one has no
    row and writes no state."""
    if not junior.is_launcher_run(words):
        return False
    at = next(i for i, word in enumerate(words) if os.path.basename(word) == 'opencode_junior')
    return words[at + 1] == 'continue' and any(
        os.path.isabs(word) and os.path.realpath(word) == here for word in words[at + 2:])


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
    for pid, (_parent, words) in sorted(look['table'].items()):
        claude = stopping.claude_run(junior, words)
        session = stopping.opencode_session(junior, words) or (claude and claude[0])
        if (session is not None and session in lane) or continues_in(junior, words, here):
            return pid
    return None


def local_reason(record, junior, module, passes, stopping, look):
    """Why the interrupted run `record` cannot be resumed, from the `look` of `read_look`, or
    None."""
    if not lane_run(junior, record):
        return 'not a detached run of a lane on a pull request'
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
    if passes.lane_runs(junior, module, look['state'], record, writers, look['ids'], records,
                        caller=record['session']):
        return 'a run or a waiting start has its lane'
    if not os.path.isdir(record['worktree']):
        return 'its worktree is gone'
    return None


def read_look(junior, module, passes, state, now, table):
    """What `local_reason` reads: the process `table`, the session `states`, the `rows` of the
    orchestrator's state that can have a lane, that `state` with such rows and requests alone, the
    `memory` of the passes, and `ids` and `records` of the agent ledger. A damaged `pass.json` or
    an unreadable ledger raises `junior.Failure`. A review writes nothing, so its request is left
    out, and so is a row that says so, unless the ledger gives its session a role that writes or
    does not know it. `state` keeps of the rows only those whose pid is a launcher run in the
    table: a row outlives a power loss, and any process may have its pid after the boot."""
    round_ = passes.Round(junior, module, None, False, lambda: now, None, None, None, None, None)
    round_.read_memory()
    ids, records = passes.ledger_agents(junior)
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
    return {'table': table, 'states': passes.session_states(junior), 'rows': writing,
            'state': dict(state, rows=rows, queue=queue), 'memory': round_.memory, 'ids': ids,
            'records': records}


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

    @contextlib.contextmanager
    def host():
        with scratch() as home:
            made = Host(home)
            try:
                yield made
            finally:
                for lock in made.locks:
                    lock.close()

    def of_pass(step, **more):
        def change(made):
            with open(os.path.join(passes.folder(module), 'pass.json'), 'w',
                      encoding='utf-8') as f:
                json.dump({'hand_offs': {}, 'starts': [], 'returns': {name('a'): {
                    'ended': made.at, 'at': made.at, 'step': step, 'failures': 0, **more}}}, f)
        return change

    def queued(agent):
        def change(made):
            state = module.snapshot()
            state['queue'].append({'requested': old, 'owner': 'o', 'lane': 'l', 'args': {
                'agent': agent, 'pull_request': 'nifeos/example#1'}})
            module.save_state(module.default_state_path(), state)
        return change

    def another(started, agent='lane'):
        return lambda made: junior.write_state(
            junior.session_path(name('b'), '.json'),
            {'session': name('b'), 'agent': agent, 'started': started, 'status': 'ended',
             'ended': late, 'exit': 0, 'pull_request': 'NifeOS/example#1'})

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
            ('a later run', {}, another('2099-01-01T00:00:00Z'), 'a later run has its lane'),
            ('an earlier run', {}, another(old), None),
            ('a later reviewer', {}, another('2099-01-01T00:00:00Z', junior.REVIEW_ROLE), None),
            ('released by a pass', {}, of_pass('releasing', written='2026-12-01T00:00Z'), taken),
            ('returned by a pass', {}, of_pass('started', written='2026-12-01T00:00Z'), taken),
            ('taken by an agent', {}, of_pass('done', taken=old), taken),
            ('left by a pass', {}, of_pass('done'), None),
            ('a queued start', {}, queued('lane'), 'a run or a waiting start has its lane'),
            ('a queued review', {}, queued(junior.REVIEW_ROLE), None),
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
