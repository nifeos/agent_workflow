"""Stop the fleet: close the gate, end the runs that are left, and say what was cut short.

`script/orchestrator` imports this module for `stop`, `status` and `start`; it is not a command.

`stop(junior, module, going, run_line, grace, table, kill, clock, sleep, shutdown)` returns the exit
code of `script/orchestrator stop`. `going` and `run_line` are that command's functions, `grace` is
in minutes, `table` returns a process table as `junior.process_arguments` does, and `kill`, `clock`
and `sleep` are `kill_process`, `time.monotonic` and `time.sleep` when not given. With `shutdown`
true it is the host's shutdown that asks, and every printed line is flushed. In order:

1. It marks the gate stopped (`module.set_stopped`), or with `shutdown` `module.set_shutdown`, and
   prints `gate_line` of it: `stopped since <time>` (with ` (<reason>)` for a shutdown that closed a
   started fleet), or the pause or stop a person made before. From here no start is admitted.
2. With `grace` above 0 it waits that long for the runs to end by themselves. When the gate then no
   longer has the pause of step 1, a person started the fleet again: it signals nothing and exits
   1. `still_stopped` compares `state`, `since` and, when step 1 had one, `stopped`, and ignores a
   reason, so a person's `stop` during the wait does not read as a start.
3. For each run that is left it takes the first of these that the table shows as a launcher run:
   the row's pid, the `launcher_pid` of a state file that says `running`, and the one `continue`
   that names the session. A run with none of them is out of reach and gets no signal.
4. It adds an entry for each of the others to the state's `interrupted` list, `{"session", "owner",
   "lane", "started", "at", "pid"}`, and saves it before any signal, so a host that loses power
   while the runs end still says what they were.
5. It sends SIGTERM to each launcher, and never SIGKILL: a launcher ends its own tree on SIGTERM,
   and one that is killed leaves the tree alive with nobody to end it. A lane that its seat ends
   gets none, since a second signal would arrive inside the launcher's handler, and neither does a
   launcher that a `stop` less than `ENDING_SECONDS` ago told to end.
6. It waits up to `ENDING_SECONDS`, more than the time a seat waits for its lanes. With `shutdown`
   it waits only until `SHUTDOWN_SECONDS` (50) have passed since the entry of `stop`, so that the
   unit's `TimeoutStopSec=60` leaves room to finish.
7. It drops the entries of the runs that finished by themselves.
8. It prints the line of each entry that is left.
9. It says what still runs, from the runs going and the process table: exit 0 and that the host can
   be powered off, else exit 1. On the exit-0 branch of a person's stop it prints `HANDOVER_OFFER`
   before `POWER_OFF`, so `POWER_OFF` stays the last line. It reads the gate again before that
   answer, and for another mark it says that the fleet was started again, exit 1. With `shutdown`
   it reads the table once, with no `LAST_READS` retry sleeps: exit 0 and `the process table cannot
   be read...` when the table is unreadable; exit 1 and the started-again line when the gate
   changed; exit 0 and `nothing that the launcher started is running; the shutdown goes on` when
   nothing is left; else the `still running` lines and `the shutdown goes on: <n> still running`,
   exit 0. Runs that did not end stay in the state's `interrupted` list.

`gate_line(module, state)` is the gate as `status` prints it: `stopped since <time>`, with
` (<reason>)` when the closed gate has a reason, else `started` or `<word> since <time>`.

A keyboard interrupt ends the waiting: in the grace period nothing is ended and the exit code is
130, and after the signals it goes on with step 7.

`interrupted(junior, module, state, now)` returns `(session, why, owner, lane, started)` for each
run that was cut short, sorted: `stopped` for an entry of the list that nobody runs or has
continued since, and `lost` for a state file that says `running` with no launcher. An entry and a
lost run are listed for `INTERRUPTED_DAYS`. `interrupted_line(entry)` is the line for one.

`selftest` runs over scratch folders. Every case but the one that starts its own launchers passes a
made-up process table and a recording `kill`.

BUGS. A shutdown stop gives up waiting after `SHUTDOWN_SECONDS` and exits 0 even while runs are
left, since the shutdown goes on; the runs that had not ended stay in the state's `interrupted`
list. The unit's `TimeoutStopSec` ends the service within 60 seconds.

Name: provisional, minted 2026-12-23 (UTC) by lane/387-stop, with the module, its functions and
constants, and the state key `interrupted`. `SHUTDOWN_SECONDS`, `gate_line`, the `shutdown`
parameter of `stop`, `nothing that the launcher started is running; the shutdown goes on` and `the
shutdown goes on: <n> still running`: provisional, minted 2026-12-29 (UTC) by lane/849-shutdown.
`HANDOVER_OFFER`: provisional, minted 2026-12-29 (UTC) by lane/918-handover in
nifeos/agent_workflow#970 and carried by lane/994-handover.
"""

import contextlib
import datetime
import fcntl
import io
import os
import re
import signal
import subprocess
import time
import uuid

GRACE_MINUTES = 10
# More than the launcher's `SEAT_LANE_GRACE`, since a seat waits that long for its lanes.
ENDING_SECONDS = 150.0
# The time from the entry of a shutdown `stop` after which it stops waiting; the unit's 60 seconds
# leave it room to finish.
SHUTDOWN_SECONDS = 50.0
POLL_SECONDS = 1.0
INTERRUPTED_DAYS = 7
# The reads of the last answer after the first one that names something.
LAST_READS = 3
# The ends that a signal from `stop` can leave: 143 is what a Claude Code run records for SIGTERM.
SIGNALLED_EXITS = ('signal SIGTERM', 143, 'launcher error')
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
UNREADABLE = 'the process table cannot be read; do not power off the host on this answer'
STARTED_AGAIN = 'the fleet was started again; do not power off the host'
POWER_OFF = 'nothing that the launcher started is running; the host can be powered off'
HANDOVER_OFFER = ("hand this fleet's pull requests to another fleet: "
                  "script/orchestrator handover --to <fleet>")


def kill_process(pid, signum):
    """The real `kill`."""
    os.kill(pid, signum)


def parse_time(text):
    """The UTC time `text` names, or None."""
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def younger(text, now, span):
    """Whether the time `text` is at most `span` before `now`; False when it cannot be read."""
    at = parse_time(text)
    return at is not None and now - at <= span


def listed_entries(state):
    """The state's `interrupted`, and nothing when it is not a list of objects."""
    entries = state.get('interrupted')
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        return []
    return entries


def session_record(junior, session):
    """The state file of `session`, or an empty one."""
    return junior.read_state(junior.session_path(session, '.json')) or {}


def launcher_pid(junior, session, row, table):
    """The pid of the launcher that runs `session`, as the table shows it, or None."""
    def shown(pid):
        return type(pid) is int and pid in table and junior.is_launcher_run(table[pid][1])

    if row is not None and shown(row.get('pid')):
        return row['pid']
    record = session_record(junior, session)
    if record.get('status') == 'running' and shown(record.get('launcher_pid')):
        return record['launcher_pid']
    found = [pid for pid, (_parent, words) in table.items()
             if shown(pid) and 'continue' in words
             and session in words[words.index('continue') + 1:]]
    return found[0] if len(found) == 1 else None


def run_values(junior, run_line, session, row):
    """`(owner, lane, started)` of a run, None for each that `run_line` prints as `-`."""
    minutes, owner, lane = re.fullmatch(r'run \S+ (\S+) owner=(.*?) lane=(.*)',
                                        run_line(session, row)).groups()
    if minutes == '-':
        started = None
    else:
        started = (row if row is not None else session_record(junior, session)).get('started')
    return None if owner == '-' else owner, None if lane == '-' else lane, started


def record_entries(junior, module, run_line, runs, pids):
    """Save an entry for each run of `runs` that `pids` gives a pid, and return
    `(entries, told)`: the entry of each, by session, and the sessions that an earlier `stop` told
    to end."""
    entries, told = {}, set()
    if not pids:
        return entries, told
    path = module.default_state_path()
    with module.locked(path):
        state = module.load_state(path)
        now = datetime.datetime.now(datetime.timezone.utc)
        kept = [e for e in listed_entries(state)
                if younger(e.get('at'), now, datetime.timedelta(days=INTERRUPTED_DAYS))]
        for session, row in runs:
            if session not in pids:
                continue
            before = next((e for e in kept if e.get('session') == session), None)
            at = None if before is None else parse_time(before.get('at'))
            if (at is not None and (now - at).total_seconds() < ENDING_SECONDS
                    and before.get('pid') == pids[session]):
                entries[session] = before
                told.add(session)
                continue
            owner, lane, started = run_values(junior, run_line, session, row)
            entries[session] = {'session': session, 'owner': owner, 'lane': lane,
                                'started': started, 'at': module.utc_now(), 'pid': pids[session]}
            kept = [e for e in kept if e.get('session') != session] + [entries[session]]
        state['interrupted'] = kept
        module.save_state(path, state)
    return entries, told


def ended_by_seat(junior, session, pids):
    """Whether the seat of the lane `session` is being ended and ends this lane itself."""
    record = session_record(junior, session)
    return (record.get('seat_session') in pids and record.get('status') == 'running'
            and record.get('launcher_pid') == pids[session])


def drop_finished(junior, module, entries, was_running):
    """Drop from the state, and from `entries`, each run that finished by itself."""
    path = module.default_state_path()
    with module.locked(path):
        finished = set()
        for session in entries:
            record = session_record(junior, session)
            if (was_running[session] and record.get('status') == 'ended' and 'exit' in record
                    and record['exit'] not in SIGNALLED_EXITS):
                finished.add(session)
        if not finished:
            return
        state = module.load_state(path)
        state['interrupted'] = [e for e in listed_entries(state)
                                if e.get('session') not in finished]
        module.save_state(path, state)
    for session in finished:
        del entries[session]


def opencode_session(junior, words):
    """The session of an opencode run that the launcher started and that has a lock file here."""
    for b in (0, 1):
        if (words[b + 1:b + 4] == ['run', '--standalone', '--agent'] and len(words) > b + 8
                and words[b + 5:b + 8] == ['--format', 'json', '--session']
                and re.fullmatch(junior.ANY_SESSION_FORM, words[b + 8])
                and os.path.exists(junior.session_path(words[b + 8], '.lock'))):
            return words[b + 8]
    return None


def claude_run(junior, words):
    """`(session or None,)` for a Claude Code run as the launcher starts one, else None. A
    `--resume <uuid>` names the earlier launcher session, so it gives `(None,)`."""
    for b in (0, 1):
        if (words[b + 1:b + 3] == ['-p', '--agent'] and len(words) > b + 6
                and words[b + 3] in junior.ROLES and words[b + 6] == '--agents'):
            if words[b + 4] == '--session-id':
                return (junior.session_of_claude(words[b + 5]),)
            if words[b + 4] == '--resume':
                return (None,)
    return None


def still_running(junior, module, going, table):
    """`(session or None, pid or None)` for each run and each launched process, a pid once."""
    found, named = [], set()
    for session, row in going(module):
        pid = launcher_pid(junior, session, row, table)
        if pid is None and row is not None and row.get('pid') in table:
            pid = row['pid']
        if pid is None or pid not in named:
            found.append((session, pid))
            named.add(pid)
    for pid, (_parent, words) in sorted(table.items()):
        if pid in named:
            continue
        session, claude = opencode_session(junior, words), claude_run(junior, words)
        if junior.is_launcher_run(words):
            found.append((None, pid))
        elif session is not None:
            found.append((session, pid))
        elif claude is not None:
            found.append((claude[0], pid))
    return found


def gate_line(module, state):
    """The gate as `script/orchestrator status` prints it, with a shutdown reason when it has one."""
    word, since = module.gate(state)
    stopped = module.stopped_since(state)
    if stopped is not None:
        reason = module.stopped_reason(state)
        suffix = f' ({reason})' if reason is not None else ''
        return f'stopped since {stopped}{suffix}'
    return 'started' if since is None else f'{word} since {since}'


def still_stopped(module, gate):
    """Whether the gate still has the pause that `gate` captured: a `start` since then drops it.

    It compares `state`, `since` and, when `gate` has `stopped`, that `stopped` too; a reason is
    ignored.
    """
    value = module.snapshot().get('gate')
    if not isinstance(value, dict) or not isinstance(gate, dict):
        return False
    word, since = module.gate({'gate': value})
    if word != module.PAUSED or since != gate.get('since'):
        return False
    if 'stopped' in gate:
        return module.stopped_since({'gate': value}) == gate.get('stopped')
    return True


def wait_for_end(module, going, seconds, clock, sleep):
    """Poll until no run is going or `seconds` are over."""
    deadline = clock() + seconds
    while going(module) and clock() < deadline:
        sleep(POLL_SECONDS)


def stop(junior, module, going, run_line, grace, table=None, kill=None, clock=time.monotonic,
         sleep=time.sleep, shutdown=False):
    """Stop the fleet and print what happened; the exit code. The steps are above."""
    started = clock()
    table = junior.process_arguments if table is None else table
    kill = kill_process if kill is None else kill
    if shutdown:
        module.set_shutdown()
    else:
        module.set_stopped()
    gate = module.snapshot().get('gate')
    print(gate_line(module, module.snapshot()), flush=True)

    if grace > 0 and going(module):
        print(f'{len(going(module))} runs still going; waiting up to {grace} minutes',
              flush=True)
        try:
            wait_for_end(module, going, grace * 60, clock, sleep)
        except KeyboardInterrupt:
            rest = (' and no new one starts' if still_stopped(module, gate)
                    else f'; {STARTED_AGAIN}')
            print(f'stopped waiting; {len(going(module))} runs still going{rest}',
                  flush=shutdown)
            return 130
        if not still_stopped(module, gate):
            print(STARTED_AGAIN, flush=shutdown)
            return 1

    runs = going(module)
    processes = table() if runs else {}
    pids, was_running = {}, {}
    for session, row in runs:
        pid = launcher_pid(junior, session, row, processes)
        if pid is not None:
            pids[session] = pid
            was_running[session] = session_record(junior, session).get('status') == 'running'
    entries, told = record_entries(junior, module, run_line, runs, pids)
    # decided before the first signal: a seat that has one may end its lane at once
    by_seat = {session for session in pids if ended_by_seat(junior, session, pids)}
    for session, pid in pids.items():
        if session in told or session in by_seat:
            continue
        with contextlib.suppress(ProcessLookupError, PermissionError):
            kill(pid, signal.SIGTERM)

    wait_seconds = (max(0.0, SHUTDOWN_SECONDS - (clock() - started))
                    if shutdown else ENDING_SECONDS)
    with contextlib.suppress(KeyboardInterrupt):
        wait_for_end(module, going, wait_seconds, clock, sleep)
    drop_finished(junior, module, entries, was_running)
    for session, entry in sorted(entries.items()):
        print(interrupted_line((session, 'stopped', entry.get('owner'), entry.get('lane'),
                                entry.get('started'))), flush=shutdown)

    if shutdown:
        processes = table()
        if not processes:
            print(UNREADABLE, flush=True)
            return 0
        if not still_stopped(module, gate):
            print(STARTED_AGAIN, flush=True)
            return 1
        left = still_running(junior, module, going, processes)
        if not left:
            print('nothing that the launcher started is running; the shutdown goes on', flush=True)
            return 0
        for session, pid in left:
            print(f"still running {session or '-'} pid={pid or '-'}", flush=True)
        print(f'the shutdown goes on: {len(left)} still running', flush=True)
        return 0

    for read in range(LAST_READS + 1):
        if read:
            sleep(POLL_SECONDS)
        processes = table()
        left = still_running(junior, module, going, processes) if processes else []
        if processes and not left:
            break
    if not processes:
        print(UNREADABLE)
        return 1
    if not still_stopped(module, gate):
        print(STARTED_AGAIN)
        return 1
    if not left:
        print(HANDOVER_OFFER)
        print(POWER_OFF)
        return 0
    for session, pid in left:
        print(f"still running {session or '-'} pid={pid or '-'}")
    print(f'do not power off the host: {len(left)} still running')
    return 1


def interrupted(junior, module, state, now):
    """`(session, why, owner, lane, started)` for each run that was cut short, sorted."""
    span = datetime.timedelta(days=INTERRUPTED_DAYS)
    found, listed = [], set()
    for entry in listed_entries(state):
        session = entry.get('session')
        if not isinstance(session, str) or not younger(entry.get('at'), now, span):
            continue
        if junior.launcher_running(session):
            continue
        started = parse_time(session_record(junior, session).get('started'))
        if started is not None and started > parse_time(entry['at']):
            continue
        listed.add(session)
        found.append((session, 'stopped', entry.get('owner'), entry.get('lane'),
                      entry.get('started')))
    try:
        names = os.listdir(os.path.dirname(junior.session_path('x', '.json')))
    except OSError:
        names = []
    for name in names:
        session, suffix = os.path.splitext(name)
        if (suffix != '.json' or session in listed
                or not re.fullmatch(junior.ANY_SESSION_FORM, session)):
            continue
        record = session_record(junior, session)
        if (record.get('status') != 'running' or not younger(record.get('started'), now, span)
                or junior.launcher_running(session)):
            continue
        # A run that ends writes its state before it gives the lock back.
        record = session_record(junior, session)
        if record.get('status') != 'running':
            continue
        found.append((session, 'lost', record.get('owner'),
                      record.get('pull_request') or record.get('issue'), record.get('started')))
    return sorted(found, key=lambda entry: entry[:2])


def interrupted_line(entry):
    """`interrupted <session> <why> owner=<owner> lane=<lane> started=<started>`."""
    session, why, owner, lane, started = entry
    return (f"interrupted {session} {why} owner={owner or '-'} lane={lane or '-'} "
            f"started={started or '-'}")


# ---- the self-test -----------------------------------------------------------------------------

# Above the largest pid that Linux gives, so no made-up pid names a process.
SEAT_PID, LANE_PID, CONTINUE_PID = 900000001, 900000002, 900000003


def name(letter):
    return 'ses_' + letter * 26


def launcher_words(command='start', *rest):
    return ['python3', 'script/opencode_junior', command, '/w', *rest]


def ago(**span):
    """A UTC time `span` before now."""
    return (datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(**span)).strftime(TIME_FORMAT)


class CountingOutput(io.StringIO):
    """A stream that counts its `flush` calls."""

    def __init__(self):
        super().__init__()
        self.flushes = 0

    def flush(self):
        self.flushes += 1
        return super().flush()


class Fleet:
    """Made-up runs: held session locks, state files, a process table, a clock and a recording
    `kill`."""

    def __init__(self, junior, module, going, run_line):
        self.junior, self.module = junior, module
        self.going, self.run_line = going, run_line
        self.table = {os.getpid(): (1, ['sh', 'orchestrator-selftest'])}
        self.locks, self.on_kill = {}, {}
        self.sent, self.slept, self.now, self.on_sleep = [], 0, 0.0, None
        self.flushes = 0

    def write(self, session, **state):
        self.junior.write_state(self.junior.session_path(session, '.json'),
                                dict(session=session, **state))

    def hold(self, session):
        path = self.junior.session_path(session, '.lock')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.locks[session] = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(self.locks[session], fcntl.LOCK_EX)

    def process(self, pid, words):
        self.table[pid] = (1, words)

    def run(self, session, pid, **state):
        """A detached run that goes on until `end` or a signal."""
        self.hold(session)
        self.process(pid, launcher_words())
        self.write(session, **dict({'status': 'running', 'launcher_pid': pid,
                                    'owner': 'opencode@h/a', 'pull_request': 'o/r#1',
                                    'started': ago(hours=1)}, **state))
        self.on_kill[pid] = lambda: self.end(session)

    def release(self, session, pid):
        """Let the lock of `session` go, when it is held: a second signal must fail its case and
        not the self-test."""
        self.table.pop(pid, None)
        if session in self.locks:
            os.close(self.locks.pop(session))

    def end(self, session, how='signal SIGTERM'):
        record = session_record(self.junior, session)
        pid = record['launcher_pid']
        self.write(session, **{key: value for key, value in
                               dict(record, status='ended', exit=how).items() if key != 'session'})
        self.release(session, pid)

    def kill(self, pid, signum):
        self.sent.append((pid, signum, self.now))
        action = self.on_kill.pop(pid, None)
        if action:
            action()

    def sleep(self, seconds):
        self.now += seconds
        self.slept += 1
        if self.on_sleep:
            self.on_sleep(self)

    def stop(self, grace=0, **options):
        """`(exit code, the lines printed)` of `stop` over this fleet."""
        given = dict(table=lambda: dict(self.table), kill=self.kill, clock=lambda: self.now,
                     sleep=self.sleep)
        given.update(options)
        out = CountingOutput()
        with contextlib.redirect_stdout(out):
            try:
                code = stop(self.junior, self.module, self.going, self.run_line, grace, **given)
            except self.module.Error as err:
                # as `run` does, so that a damaged gate fails its case and not the self-test
                print(f'orchestrator: {err}')
                code = 1
        self.flushes = out.flushes
        return code, out.getvalue().splitlines()

    def entries(self):
        return self.module.snapshot().get('interrupted', [])

    def pids(self):
        return sorted(pid for pid, _signum, _at in self.sent)

    def close(self):
        for handle in self.locks.values():
            os.close(handle)
        self.locks = {}


def selftest(expect, junior, module, going, run_line, say, scratch, person):
    """The cases over `scratch()` folders; `say` runs a command of `script/orchestrator`."""
    term = signal.SIGTERM

    @contextlib.contextmanager
    def fleet():
        with scratch():
            made = Fleet(junior, module, going, run_line)
            try:
                yield made
            finally:
                made.close()

    def sessions_of(made):
        return sorted(entry['session'] for entry in made.entries())

    def status_lines():
        out = say('status', count=lambda: 0, **person)[1]
        return [line for line in out.split('\n') if line.startswith('interrupted ')]

    # signal 0 to a pid that names no process does nothing, were the real one in reach
    try:
        kill_process(SEAT_PID, 0)
        got = 'ran'
    except RuntimeError:
        got = 'raised'
    except ProcessLookupError:
        got = 'reached the kernel'
    expect('the real kill is out of reach', got, 'raised')

    selftest_launchers(expect, junior, say, scratch, person)

    with fleet() as made:
        made.run(name('a'), SEAT_PID)
        made.run(name('b'), LANE_PID)

        in_grace = []

        def second_poll(current):
            if current.now < 60:
                in_grace.extend(current.entries())
            if current.slept == 2:
                current.end(name('a'), 0)

        made.on_sleep = second_poll
        code, lines = made.stop(grace=1)
        expect('the grace period', (code, lines[1], made.pids(),
                                    [at >= 60 for _pid, _signum, at in made.sent],
                                    in_grace, sessions_of(made)),
               (0, '2 runs still going; waiting up to 1 minutes', [LANE_PID], [True], [],
                [name('b')]))

    with fleet() as made:
        made.run(name('a'), SEAT_PID)
        saved, end = [], made.on_kill[SEAT_PID]
        made.on_kill[SEAT_PID] = lambda: (saved.extend(sessions_of(made)), end())
        made.stop()
        expect('the entry is saved before the signal', saved, [name('a')])

    with fleet() as made:
        session = name('a')
        module.save_state(module.default_state_path(), dict(
            module.empty_state(), rows=[{'session': session, 'owner': 'o', 'lane': 'l',
                                         'started': ago(hours=1), 'pid': os.getpid()}]))
        made.process(os.getpid(), ['sleep', '5'])
        code, lines = made.stop()
        expect('a pid that is no launcher run gets no signal', (code, made.sent, made.entries(),
                                                                lines[1:]),
               (1, [], [], [f'still running {session} pid={os.getpid()}',
                            'do not power off the host: 1 still running']))

    seat, lane = name('5'), name('6')

    def seat_and_lane(made):
        made.run(seat, SEAT_PID)
        made.run(lane, LANE_PID, seat_session=seat)

    with fleet() as made:
        seat_and_lane(made)
        made.on_kill[SEAT_PID] = lambda: (made.end(seat), made.end(lane))
        code, _lines = made.stop()
        expect('a seat ends its lane', (code, made.pids(), sessions_of(made)),
               (0, [SEAT_PID], [seat, lane]))

    helper = name('h')
    with fleet() as made:
        pid = os.getppid()
        made.process(pid, launcher_words())
        made.write(helper, status='running', launcher_pid=pid, owner='opencode@h/h',
                   pull_request='o/r#2', started=ago(hours=1))
        state = module.snapshot()
        state['helpers'] = [dict(module._row(helper, 'opencode@h/h', 'o/r#2', pid),
                                 slot=name('a'), dir='/w')]
        module.save_state(module.default_state_path(), state)

        def end_helper():
            made.table.pop(pid, None)
            current = module.snapshot()
            current['helpers'] = [entry for entry in current['helpers']
                                  if entry.get('session') != helper]
            module.save_state(module.default_state_path(), current)
            record = session_record(junior, helper)
            made.write(helper, **{key: value for key, value in
                                  dict(record, status='ended',
                                       exit='signal SIGTERM').items() if key != 'session'})

        made.on_kill[pid] = end_helper
        code, lines = made.stop()
        expect('a helper that stop --now ends',
               (code, made.pids(), sessions_of(made), module.snapshot().get('helpers'),
                lines[-1]),
               (0, [pid], [helper], [], POWER_OFF))

    for label, status in (('ended', 'ended'), ('running with its launcher gone', 'running')):
        with fleet() as made:
            seat_and_lane(made)
            made.table.pop(LANE_PID)
            made.write(lane, status=status, launcher_pid=LANE_PID, seat_session=seat)
            made.process(CONTINUE_PID, launcher_words('continue', lane, '/m'))
            made.on_kill[CONTINUE_PID] = lambda: made.release(lane, CONTINUE_PID)
            code, _lines = made.stop()
            expect(f'a lane continued in the foreground, its state {label}',
                   (code, made.pids(), sessions_of(made)),
                   (0, [SEAT_PID, CONTINUE_PID], [seat, lane]))

    for label, state in (('an earlier end', {'status': 'ended', 'exit': 0}),
                         ('a launcher that is gone', {'status': 'running',
                                                      'launcher_pid': LANE_PID})):
        with fleet() as made:
            session = name('c')
            made.hold(session)
            made.write(session, owner='opencode@h/c', pull_request='o/r#3',
                       started=ago(hours=1), **state)
            made.process(CONTINUE_PID, launcher_words('continue', session, '/m'))
            made.on_kill[CONTINUE_PID] = lambda: made.release(session, CONTINUE_PID)
            code, lines = made.stop()
            listed = status_lines()
            expect(f'a foreground continue with {label}',
                   (code, made.pids(), sessions_of(made),
                    [line.split(' ')[1:3] for line in lines if line.startswith('interrupted ')],
                    [line.split(' ')[1:3] for line in listed]),
                   (0, [CONTINUE_PID], [session], [[session, 'stopped']],
                    [[session, 'stopped']]))

    with fleet() as made:
        made.run(name('a'), SEAT_PID)
        made.run(name('b'), LANE_PID)
        made.on_kill[SEAT_PID] = lambda: made.end(name('a'), 0)
        made.on_kill[LANE_PID] = lambda: made.end(name('b'), 143)
        code, lines = made.stop()
        expect('a run that finishes by itself loses its entry, and 143 keeps it',
               (code, made.pids(), sessions_of(made),
                [line.split(' ')[1] for line in lines if line.startswith('interrupted ')]),
               (0, [SEAT_PID, LANE_PID], [name('b')], [name('b')]))

    with fleet() as made:
        plain, lost, held, old, again = (name(letter) for letter in 'abcde')
        now = datetime.datetime.now(datetime.timezone.utc)
        started = ago(hours=2)

        def entry(session, at):
            return {'session': session, 'owner': None, 'lane': 'l', 'started': None, 'at': at,
                    'pid': SEAT_PID}

        made.write(lost, status='running', owner='o', issue='o/r#2', started=started)
        made.hold(held)
        made.write(held, status='running', started=started)
        made.write(old, status='running', started=ago(days=8))
        made.write(again, status='ended', started=ago(minutes=1))
        state = {'interrupted': [entry(plain, ago(hours=1)), entry(again, ago(hours=1)),
                                 entry(name('f'), ago(days=8))]}
        got = interrupted(junior, module, state, now)
        expect('what was interrupted', got,
               [(plain, 'stopped', None, 'l', None), (lost, 'lost', 'o', 'o/r#2', started)])
        expect('the line of an interrupted run', interrupted_line(got[0]),
               f'interrupted {plain} stopped owner=- lane=l started=-')

    with fleet() as made:
        now = datetime.datetime.now(datetime.timezone.utc)
        expect('a damaged interrupted lists nothing',
               [interrupted(junior, module, {'interrupted': value}, now)
                for value in ('x', [1], {'session': name('a')})], [[], [], []])

    nothing = [HANDOVER_OFFER, POWER_OFF]
    with fleet() as made:
        code, lines = made.stop()
        expect("a person's stop offers handover on the line before POWER_OFF",
               (code, lines[-2:]), (0, [HANDOVER_OFFER, POWER_OFF]))
    with fleet() as made:
        code, lines = made.stop(shutdown=True)
        expect('a shutdown stop does not print HANDOVER_OFFER',
               (code, HANDOVER_OFFER in lines, lines[-1]),
               (0, False, 'nothing that the launcher started is running; the shutdown goes on'))
    claude = junior.claude_session_id(name('d'))
    random_uuid = str(uuid.uuid4())

    def opencode(session):
        return ['python3', '/x/opencode', 'run', '--standalone', '--agent', 'junior-engineer',
                '--format', 'json', '--session', session, '--', 'x']

    def claude_words(role, session_uuid):
        return ['claude', '-p', '--agent', role, '--session-id', session_uuid, '--agents', '{}']

    resumed = ['claude', '-p', '--agent', junior.REVIEW_ROLE, '--resume', random_uuid,
               '--agents', '{}']
    expect('claude_run reads --session-id and --resume in place and neither elsewhere',
           (claude_run(junior, claude_words('senior-engineer', claude)),
            claude_run(junior, resumed),
            claude_run(junior, ['claude', '-p', '--agent', junior.REVIEW_ROLE, '--agents', '{}',
                                '--resume', random_uuid]),
            claude_run(junior, ['claude', '-p', '--resume', random_uuid, '--agent',
                                junior.REVIEW_ROLE, '--agents', '{}'])),
           ((name('d'),), (None,), None, None))

    for label, words, session in (
            ('a launcher run', launcher_words(), '-'),
            ('an opencode run of a session known here', opencode(name('e')), name('e')),
            ('a Claude Code reviewer with no launcher',
             claude_words(junior.REVIEW_ROLE, random_uuid), '-'),
            ('a Claude Code senior with no launcher',
             claude_words('senior-engineer', claude), name('d'))):
        with fleet() as made:
            made.hold(name('e'))
            made.release(name('e'), None)
            made.process(SEAT_PID, words)
            code, lines = made.stop()
            expect(f'still running: {label}', (code, made.slept, lines[1:]),
                   (1, LAST_READS, [f'still running {session} pid={SEAT_PID}',
                                    'do not power off the host: 1 still running']))

    for label, words in (('an opencode run of a session unknown here', opencode(name('f'))),
                         ('a claude with other arguments', ['claude', '-p', 'hello']),
                         ('a claude of another role', claude_words('someone', random_uuid))):
        with fleet() as made:
            made.process(SEAT_PID, words)
            code, lines = made.stop()
            expect(f'not running: {label}', (code, lines[1:]), (0, nothing))

    for label, running in (('with a run going', True), ('with nothing going', False)):
        with fleet() as made:
            if running:
                made.run(name('a'), SEAT_PID)
            code, lines = made.stop(table=dict)
            expect(f'an empty table {label}', (code, made.sent, lines[-1]), (1, [], UNREADABLE))

    def interrupt(current):
        current.on_sleep = None
        raise KeyboardInterrupt

    with fleet() as made:
        made.run(name('a'), SEAT_PID)
        made.on_sleep = interrupt
        code, lines = made.stop(grace=10)
        expect('interrupted in the grace period',
               (code, made.sent, lines[-1], sorted(module.snapshot()['gate'])),
               (130, [], 'stopped waiting; 1 runs still going and no new one starts',
                ['since', 'state', 'stopped']))

    with fleet() as made:
        made.run(name('a'), SEAT_PID)

        def opened(current):
            if current.slept == 2:
                module.set_gate(module.STARTED)
                current.run(name('b'), LANE_PID)

        made.on_sleep = opened
        code, lines = made.stop(grace=1)
        expect('started again in the grace period', (code, made.sent, made.entries(), lines[-1]),
               (1, [], [], STARTED_AGAIN))

    with fleet() as made:
        made.run(name('a'), SEAT_PID)

        def opened_then_interrupted(current):
            module.set_gate(module.STARTED)
            interrupt(current)

        made.on_sleep = opened_then_interrupted
        code, lines = made.stop(grace=1)
        expect('started again, then interrupted in the grace period', (code, made.sent, lines[-1]),
               (130, [], f'stopped waiting; 1 runs still going; {STARTED_AGAIN}'))

    with fleet() as made:
        made.run(name('a'), SEAT_PID)
        end = made.on_kill[SEAT_PID]
        made.on_kill[SEAT_PID] = lambda: (end(), module.set_gate(module.STARTED))
        code, lines = made.stop()
        expect('started again while the runs end', (code, made.pids(), lines[-1]),
               (1, [SEAT_PID], STARTED_AGAIN))

    with fleet() as made:
        session = name('a')
        made.run(session, SEAT_PID)
        made.on_kill.clear()
        made.on_sleep = interrupt
        code, lines = made.stop()
        expect('interrupted while the runs end',
               (code, made.pids(), sessions_of(made), lines[1].split(' ')[1], lines[2:]),
               (1, [SEAT_PID], [session], session,
                [f'still running {session} pid={SEAT_PID}',
                 'do not power off the host: 1 still running']))

    for label, at, pid, signals in (
            ('a recent entry', ago(seconds=1), SEAT_PID, []),
            ('an older entry', ago(hours=1), SEAT_PID, [SEAT_PID]),
            ('a recent entry with another pid', ago(seconds=1), LANE_PID, [SEAT_PID])):
        with fleet() as made:
            session = name('a')
            made.run(session, SEAT_PID)
            before = {'session': session, 'owner': 'o', 'lane': 'l', 'started': None, 'at': at,
                      'pid': pid}
            module.save_state(module.default_state_path(),
                              dict(module.empty_state(), interrupted=[before]))

            def ends_later(current):
                if current.slept == 3:
                    current.end(session)

            if not signals:
                made.on_sleep = ends_later
            code, _lines = made.stop()
            kept = made.entries()
            expect(f'a second stop, {label}',
                   (code, made.pids(), kept == [before], [e['pid'] for e in kept],
                    made.slept >= 3 if not signals else True),
                   (0, signals, not signals, [SEAT_PID], True))

    with fleet() as made:
        session = name('a')
        made.run(session, SEAT_PID)
        saved = []
        made.on_kill[SEAT_PID] = lambda: saved.extend(sessions_of(made))
        before = module.utc_now()
        code, lines = made.stop(shutdown=True)
        after = module.utc_now()
        gate = module.snapshot()['gate']
        expect('a run that ignores its signal: the shutdown stop gives up after 50 seconds',
               (code, made.slept, made.now, saved, sessions_of(made), gate.get('state'),
                gate.get('reason'), gate.get('since') == gate.get('stopped'),
                before <= gate.get('since') <= after, lines[0],
                f'still running {session} pid={SEAT_PID}' in lines, lines[-1],
                made.flushes == len(lines), len(lines)),
               (0, 50, 50.0, [session], [session], 'paused', 'shutdown', True, True,
                f"stopped since {gate.get('stopped')} (shutdown)", True,
                'the shutdown goes on: 1 still running', True, 4))

    with fleet() as made:
        session = name('a')
        made.run(session, SEAT_PID)
        made.on_kill[SEAT_PID] = lambda: None
        once, kept = [], []

        def person_stops(current):
            if not once:
                once.append(module.set_stopped())
                kept.append(dict(module.snapshot()['gate']))

        made.on_sleep = person_stops
        code, lines = made.stop(shutdown=True)
        gate = module.snapshot()['gate']
        expect("a person's stop during the shutdown wait",
               (code, STARTED_AGAIN not in lines, bool(kept) and gate == kept[0],
                bool(kept) and once == [kept[0]['stopped']], sorted(gate),
                gate.get('since') == gate.get('stopped'), 'reason' in gate),
               (0, True, True, True, ['since', 'state', 'stopped'], True, False))

    with fleet() as made:
        session = name('a')
        module.set_gate(module.PAUSED)
        paused_since = module.snapshot()['gate']['since']
        made.run(session, SEAT_PID)
        made.on_kill[SEAT_PID] = lambda: None
        once, kept = [], []

        def person_stops(current):
            if not once:
                once.append(module.set_stopped())
                kept.append(dict(module.snapshot()['gate']))

        made.on_sleep = person_stops
        code, lines = made.stop(shutdown=True)
        gate = module.snapshot()['gate']
        expect('a person stops over a pause during the shutdown wait',
               (code, STARTED_AGAIN not in lines, lines[0], bool(kept) and gate == kept[0],
                gate.get('since') == paused_since, bool(kept) and once == [gate.get('stopped')],
                'reason' in gate, lines[-1]),
               (0, True, f'paused since {paused_since}', True, True, True, False,
                'the shutdown goes on: 1 still running'))

    with fleet() as made:
        session = name('a')
        made.run(session, SEAT_PID)
        code, lines = made.stop(shutdown=True)
        gate = module.snapshot()['gate']
        status = say('status', count=lambda: 0, **person)[1].split('\n')[0]
        expect('a shutdown stop whose run ends says the shutdown goes on',
               (code, sessions_of(made), gate.get('reason'), lines[-1], status,
                made.flushes == len(lines), len(lines)),
               (0, [session], 'shutdown',
                'nothing that the launcher started is running; the shutdown goes on',
                f"stopped since {gate.get('stopped')} (shutdown)", True, 3))

    with fleet() as stopped_made:
        stopped_made.stop()
        stop_gate = module.snapshot()['gate']
    with fleet() as paused_made:
        say('pause', **person)
        pause_gate = module.snapshot()['gate']
    with fleet() as shut_made:
        shut_made.run(name('a'), SEAT_PID)
        shut_made.stop(shutdown=True)
        shutdown_gate = module.snapshot()['gate']
    expect("the shutdown gate differs from a person's close",
           (shutdown_gate.get('reason'), 'stopped' in stop_gate, 'reason' in stop_gate,
            'stopped' in pause_gate, 'reason' in pause_gate),
           ('shutdown', True, False, False, False))

    for label, before_gate, first_line in (
            ('a person pauses', {'state': 'paused', 'since': '2026-01-01T00:00:00Z'},
             'paused since 2026-01-01T00:00:00Z'),
            ('a person stops', {'state': 'paused', 'since': '2026-01-01T00:00:00Z',
                                'stopped': '2026-02-01T00:00:00Z'},
             'stopped since 2026-02-01T00:00:00Z')):
        with fleet() as made:
            session = name('a')
            module.save_state(module.default_state_path(),
                              dict(module.empty_state(), gate=dict(before_gate)))
            made.run(session, SEAT_PID)
            code, lines = made.stop(shutdown=True)
            expect(f'a shutdown leaves a gate that {label} before it alone',
                   (code, module.snapshot()['gate'], lines[0], sessions_of(made)),
                   (0, before_gate, first_line, [session]))

    with fleet() as made:
        module.set_gate(module.PAUSED)
        expect('still_stopped is false for a gate that is not a dictionary',
               still_stopped(module, 'paused'), False)

    with fleet() as made:
        code, lines = made.stop(shutdown=True, table=dict)
        expect('a shutdown stop with an empty process table cannot read it',
               (code, made.sent, lines[-1]), (0, [], UNREADABLE))

    with fleet() as made:
        made.run(name('a'), SEAT_PID)
        end = made.on_kill[SEAT_PID]
        made.on_kill[SEAT_PID] = lambda: (end(), module.set_gate(module.STARTED))
        code, lines = made.stop(shutdown=True)
        expect('a shutdown stop started again while the runs end',
               (code, made.pids(), lines[-1]), (1, [SEAT_PID], STARTED_AGAIN))

    with fleet() as made:
        session = name('a')
        made.run(session, SEAT_PID)
        calls, reply = [], [None]

        def fake(argv):
            calls.append(list(argv))
            return reply[0]

        options = {'command': fake, 'table': lambda: dict(made.table), 'kill': made.kill,
                   'clock': lambda: made.now, 'sleep': made.sleep}
        for label, answer in (('running', (0, 'running\n', '')),
                              ('degraded', (1, 'degraded\n', '')),
                              ('a missing command', (127, '', 'no systemctl'))):
            reply[0] = answer
            calls.clear()
            before = module.snapshot()
            code, out, err = say('shutdown', shutdown=options, **person)
            expect(f'a shutdown that is not stopping: {label}',
                   (code, out, err, calls, made.sent, made.entries(),
                    'gate' in module.snapshot(), made.now, module.snapshot() == before),
                   (0, 'the host is not stopping; the fleet is left alone\n', '',
                    [['systemctl', 'is-system-running']], [], [], False, 0.0, True))

        reply[0] = (1, 'stopping\n', '')
        calls.clear()
        code, out, err = say('shutdown', shutdown=options, **person)
        gate = module.snapshot()['gate']
        lines = out.splitlines()
        expect('a shutdown that is stopping stops the fleet',
               (code, err, calls, made.sent, sessions_of(made), gate.get('reason'),
                lines[0], lines[-1], made.now),
               (0, '', [['systemctl', 'is-system-running']],
                [(SEAT_PID, signal.SIGTERM, 0.0)], [session], 'shutdown',
                f"stopped since {gate.get('stopped')} (shutdown)",
                'nothing that the launcher started is running; the shutdown goes on',
                0.0))


def selftest_launchers(expect, junior, say, scratch, person):
    """Two real detached launchers of the stand-in, stopped with the real `os.kill`. The table is
    the real one, cut to those launchers, their descendants and this process."""
    with scratch() as home:
        with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'w', encoding='utf-8') as f:
            f.write('[host]\nslots = 4\nper_owner = 2\ndisk_floor_gb = 0\n')
        brief = os.path.join(home, 'brief.md')
        with open(brief, 'w', encoding='utf-8') as f:
            f.write('do the thing')
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(('FAKE_OPENCODE_', 'GIT_'))
               and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
        env['OPENCODE_BIN'] = junior.STAND_IN
        env['GIT_CEILING_DIRECTORIES'] = os.path.dirname(os.path.realpath(home))
        script = os.path.join(junior.ROOT, 'script', 'opencode_junior')
        sessions, launchers, standins, grandchildren = [], [], [], []

        def pid_in(path):
            for _ in range(600):
                with contextlib.suppress(OSError, ValueError), open(path, encoding='utf-8') as f:
                    return int(f.read())
                time.sleep(0.05)
            raise RuntimeError(f'no pid in {path}')

        def table():
            full = junior.process_arguments()
            parents = {pid: row[0] for pid, row in full.items()}
            kept = {os.getpid(), *launchers}
            for launcher in launchers:
                kept |= junior.descendants(launcher, parents)
            return {pid: full[pid] for pid in kept if pid in full}

        try:
            pid_files = []
            for number in (1, 2):
                folder = os.path.join(home, f'w{number}')
                os.makedirs(folder)
                pid_files.append(os.path.join(home, f'{number}.pid'))
                extra = {'FAKE_OPENCODE_PID_FILE': pid_files[-1]}
                # an orphan is found only where the launcher is a subreaper
                if number == 2:
                    extra['FAKE_OPENCODE_ORPHAN'] = '1'
                done = subprocess.run(
                    [script, 'start', folder, brief, '--parent', 'none', '--detach',
                     '--pull-request', f'nifeos/example#{number}'], env=dict(env, **extra),
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
                session = junior_session(done.stdout)
                if session is None:
                    raise RuntimeError(f'the launcher did not start: {done.stderr}')
                sessions.append(session)
                launchers.append(session_record(junior, session)['launcher_pid'])
            grandchildren = [pid_in(path) for path in pid_files]
            full = junior.process_arguments()
            standins = [pid for pid, (parent, words) in full.items()
                        if parent in launchers and 'run' in words]
            code, out, _err = say('stop', grace=0, stop={'table': table, 'kill': os.kill},
                                  **person)
            lines = out.splitlines()
            stopped = [line for line in lines if line.startswith('interrupted ')]
            status = say('status', count=lambda: 0, **person)[1].splitlines()
            records = [session_record(junior, session) for session in sessions]
            expect('stop ends two real launchers',
                   (code, len(standins),
                    [junior.gone(pid) for pid in launchers + standins + grandchildren],
                    [(r['status'], r['exit']) for r in records],
                    sorted(line.split(' ')[1] for line in stopped),
                    [line.split(' ')[2] for line in stopped],
                    [line for line in status if line.startswith('interrupted ')] == stopped,
                    lines[-1]),
                   (0, 2, [True] * 6, [('ended', 'signal SIGTERM')] * 2, sorted(sessions),
                    ['stopped'] * 2, True, POWER_OFF))
        finally:
            # these processes are this case's own
            for session, launcher in zip(sessions, launchers):
                if junior.launcher_running(session):
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.kill(launcher, signal.SIGTERM)
                    for _ in range(200):
                        if not junior.launcher_running(session):
                            break
                        time.sleep(0.05)
            for pid in standins + grandchildren:
                if pid > 1 and junior.alive(pid):
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.kill(pid, signal.SIGKILL)


def junior_session(text):
    """The id on the `session <id>` line of a detached `start`'s output, else None."""
    for line in text.split('\n'):
        if line.startswith('session '):
            return line.split()[1]
    return None
