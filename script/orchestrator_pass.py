#!/usr/bin/env python3
"""One unattended round of the fleet: start the juniors whose hand-offs wait on this host.

`script/orchestrator` imports this module for `pass` and `status`; it is not a command. A pass
calls no model, waits for no run and starts the hand-offs that wait, oldest first, within the
limits below. It adds no timer: a person runs `script/orchestrator pass`, and nothing here starts,
enables or installs anything.

THE FILES, in the folder of the orchestrator's state file, created 0600. `pass.lock` is held by
the one pass that runs. `pass.json` holds `hand_offs`, per session `at`, the time of its last
failure (an entry with no record left is dropped), and `starts`, the times of the last 24 hours'
starts; it is written through a temporary file and `os.replace`. `pass.log` has one line for each
pass. A `pass.json` that cannot be parsed refuses the pass, because the count of starts is unknown.
A pass that holds the lock and fails writes `<time> pass: failed <error>` there and exits 1.

THE STEPS, in order. A step that ends the pass writes its line and exits 0. Take the lock, or
print that a pass is running. End when the fleet is paused (`paused`). End when the checkout that
holds the launcher is on a branch (`on-branch`) or cannot be read (`checkout-unread`), since a run
would start with that branch's launcher, roles and hook; a dry run reports either and goes on. End
when no hand-off waits (`none-wait`). End on a local limit: `slots-full`, `daily-limit`
(`[pass] starts_per_day`) or `credit-<word>`. End when GitHub's hourly GraphQL allowance is under
`GITHUB_FLOOR` (`github-low`) or cannot be read (`github-failed`). Then run `script/opencode_junior
junior-start` for each record while a slot is free and the limits allow one more. `junior-start`
makes every check itself; `TABLE` below says what each of its refusals does to the pass. The
launcher's queue ends no pass, since nothing starts a queued entry by itself.

THE CREDIT. No command reads the allowance of the provider the fleet runs on
(nifeos/agent_workflow#429), so a pass judges by what the provider last did, from the opencode
session states on this host; `credit_word` gives the rule. A timeout counts as a refusal because
opencode waits without an error at the provider's five-hour limit.

A DRY RUN takes no lock, runs no `junior-start`, assumes that each start succeeds and writes no
file of the pass; reading the state may create the launcher's own `orchestrator.json.lock`.

BUGS. A record that is `hand-off-starting` is counted and never touched; a person looks at it. A
pass starts no junior waiter and runs no `drain`.

Name: provisional, `orchestrator_pass`, its constants and `pass.lock`, `pass.json` and `pass.log`,
minted 2026-12-22 (UTC) by lane/388-orchestrator-pass.
"""

import contextlib
import datetime
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile

# how long a hand-off that failed waits before it is tried again: a cause that lasts is not retried
# at every pass
HAND_OFF_MINUTES = 60
# how old an ended run may be and still show that the provider answers: the launcher's default time
# limit
EVIDENCE_HOURS = 2
# how long a provider refusal stops every start: long enough not to run into the same limit at once
REFUSAL_MINUTES = 30
# points that must be left in GitHub's hourly GraphQL allowance, which the whole fleet shares
GITHUB_FLOOR = 1000
# how long one `junior-start` may take: it reads one pull request and detaches
START_SECONDS = 300
# how long it may take to end after SIGINT: it puts its record back on the way out
STOP_SECONDS = 30

TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
PREFIX = 'opencode_junior: '
LINE_LIMIT = 200
# the runs each credit word allows a pass; None is up to the other limits, and any other word is 0
ALLOWED = {'answers': None, 'unproven': 1}
# the reasons of a start that stop every later start of the same pass
STOPS = ('not-admitted', 'behind-queue', 'paused', 'host-refused', 'start-timeout')


def utc_clock():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware time `text` names, or None."""
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def folder(module):
    return os.path.dirname(os.path.abspath(module.default_state_path()))


def last_pass(junior, module):
    """The last line of `pass.log`, or None. It never opens `pass.json`."""
    return junior.last_line(os.path.join(folder(module), 'pass.log'))


def run_command(argv, seconds, stop_seconds):
    """Run `argv` for up to `seconds`: `(code, stdout, stderr, timed_out)`.

    At the limit the child gets SIGINT, has `stop_seconds` to end, and only then is killed. Its
    output goes to files, so a process it leaves behind cannot hold the pass.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        timed_out = False
        try:
            child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            child.send_signal(signal.SIGINT)
            try:
                child.wait(timeout=stop_seconds)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        texts = []
        for f in (out, err):
            f.seek(0)
            texts.append(f.read().decode('utf-8', errors='replace'))
    return child.returncode, texts[0], texts[1], timed_out


def checkout_word(checkout):
    """None when the checkout's HEAD is detached, else why a pass ends."""
    env = {name: value for name, value in os.environ.items() if not name.startswith('GIT_')}
    try:
        code = subprocess.run(['git', '-C', checkout, 'symbolic-ref', '-q', 'HEAD'], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=60).returncode
    except (OSError, subprocess.SubprocessError):
        return 'checkout-unread'
    if code == 1:
        return None
    return 'on-branch' if code == 0 else 'checkout-unread'


# ---- the credit --------------------------------------------------------------------------------

def judge(state):
    """What an ended run says of the provider: `refused`, `answered`, or None for nothing."""
    code = state.get('exit')
    if code == 'launcher error' or (isinstance(code, str) and code.startswith('signal ')):
        return None
    summary = state.get('summary')
    # the launcher's part alone: the run's own last message, after the first empty line, is not read
    part = (summary if isinstance(summary, str) else '').split('\n\n', 1)[0].split('\n')
    provider_error = any(line.startswith('error ')
                         and line not in ('error declined', 'error no result object')
                         for line in part)
    if provider_error or 'exit timeout' in part or not part[0].startswith('session '):
        return 'refused'
    if type(code) is int and code == 0:
        return 'answered'
    return None


def credit_word(junior, reserve, now, credit_state):
    """What the provider's last runs allow: `answers`, `unproven`, `silent`, `refused`, `unread`
    or `low`. Only opencode runs count. The newest ended run that says anything decides."""
    directory = os.path.dirname(junior.session_path('x', '.json'))
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        names = []
    except OSError:
        return 'unread'
    evidence = datetime.timedelta(hours=EVIDENCE_HOURS)
    ended = []
    going = False
    for name in names:
        if not name.endswith('.json'):
            continue
        session = name[:-len('.json')]
        path = os.path.join(directory, name)
        state = junior.read_state(path)
        if state is None:
            try:
                changed = os.stat(path).st_mtime
            except FileNotFoundError:
                continue
            except OSError:
                return 'unread'
            if now.timestamp() - changed <= evidence.total_seconds():
                return 'unread'
            continue
        model = state.get('model')
        if isinstance(model, str) and model.startswith('claude-code/'):
            continue
        if state.get('status') == 'running':
            going = going or junior.launcher_running(session)
        elif state.get('status') == 'ended':
            said = judge(state)
            if said is not None:
                at = parse_time(state.get('ended'))
                if at is not None:
                    ended.append((at, said == 'refused', said))
    if os.environ.get('OPENROUTER_API_KEY'):
        remaining, _cost = credit_state()
        if remaining is None:
            return 'unread'
        if remaining < reserve:
            return 'low'
    if ended:
        at, refused, _said = max(ended)
        if refused:
            if now - at <= datetime.timedelta(minutes=REFUSAL_MINUTES) or going:
                return 'refused'
            return 'unproven'
        if now - at <= evidence:
            return 'answers'
    return 'silent' if going else 'unproven'


# ---- what junior-start said --------------------------------------------------------------------

def launcher_message(err):
    """The last line of `err` that begins with the launcher's prefix, without it, or None."""
    found = [line for line in err.split('\n') if line.startswith(PREFIX)]
    return found[-1][len(PREFIX):] if found else None


def classify(message, record):
    """The pass's reason for a `junior-start` that did not start, from its whole message.

    TABLE, in order: a full slot table stops the pass (`not-admitted`), an owner at its cap waits
    (`owner-cap`), a request behind a queued deadline stops it (`behind-queue`), a pause ends it
    (`paused`), a disk, credit, GitHub or missing opencode refusal stops it and rests nothing
    (`host-refused`), a senior that runs (`senior-runs`) and a record already taken (`taken`) wait,
    a pull request that is closed, merged or owned by another is `withdrawn`, and anything else is
    `failed`.
    """
    if message is None:
        return 'failed'
    session = re.escape(record['session'])
    pull_request = re.escape(record['pull_request'])
    waits = r'\); the hand-off waits'
    table = (
        ('not-admitted', r'not admitted \(slots full .*' + waits),
        ('owner-cap', r'not admitted \(per_owner cap .*' + waits),
        ('behind-queue', r'not admitted \(queued behind deadline .*' + waits),
        ('paused', r'the fleet is paused since .*; a person runs script/orchestrator start'),
        ('host-refused', r'disk below floor|disk still below floor|remaining credit .*'),
        ('senior-runs', r'the .+ still runs; start its junior once it ends'),
        ('taken', f'no hand-off waits for session {session}|another junior-start has taken the '
                  f'hand-off of {session}; when none runs, it was cut short: report it to the '
                  f'maintainer'),
        ('withdrawn', f'{pull_request} is (closed|merged); withdraw the hand-off of {session}|'
                      f'{pull_request} names the owner .+, not .+; nothing started'),
        ('host-refused', r'gh timed out after .*|gh cannot run: .*|error connecting to .*|'
                         f'{pull_request}: gh gave no state and body|.*rate limit.*|'
                         r'opencode not found'),
    )
    for reason, form in table:
        if re.fullmatch(form, message):
            return reason
    return 'failed'


# ---- the pass ----------------------------------------------------------------------------------

class Round:
    """One pass: its memory in `pass.json`, and the tally that its log line states."""

    def __init__(self, junior, module, checkout, dry, clock, gh_read, command, credit_state):
        self.junior, self.module, self.checkout, self.dry = junior, module, checkout, dry
        self.clock, self.gh_read, self.command = clock, gh_read, command
        self.credit_state = credit_state
        self.memory = None
        self.stored = None
        self.slots = 0
        self.word = '-'
        self.started = []
        self.notes = []
        self.tally = {}
        self.interruptible = False

    # -- pass.json and pass.log --

    def read_memory(self):
        path = os.path.join(folder(self.module), 'pass.json')
        try:
            with open(path, encoding='utf-8') as f:
                memory = json.load(f)
        except FileNotFoundError:
            memory = {'hand_offs': {}, 'starts': []}
        except (OSError, ValueError) as err:
            raise self.junior.Failure(f'{path}: cannot parse: {err}')
        if not (isinstance(memory, dict) and isinstance(memory.get('hand_offs'), dict)
                and isinstance(memory.get('starts'), list)
                and all(parse_time(at) for at in memory['starts'])
                and all(isinstance(entry, dict) and parse_time(entry.get('at'))
                        for entry in memory['hand_offs'].values())):
            raise self.junior.Failure(f'{path}: cannot parse: not the record of a pass')
        self.stored = json.dumps(memory, sort_keys=True)
        day_ago = self.clock() - datetime.timedelta(hours=24)
        memory['starts'] = [at for at in memory['starts'] if parse_time(at) > day_ago]
        self.memory = memory

    def save(self):
        if self.dry:
            return
        directory = folder(self.module)
        text = json.dumps(self.memory, sort_keys=True)
        fd, temporary = tempfile.mkstemp(dir=directory, prefix='.pass-', suffix='.tmp')
        try:
            os.chmod(fd, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text + '\n')
            os.replace(temporary, os.path.join(directory, 'pass.json'))
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        self.stored = text

    def log(self, line):
        line = line.replace('\r', ' ').replace('\n', ' ')
        if self.dry:
            print(f'dry-run {line}')
            return
        path = os.path.join(folder(self.module), 'pass.log')
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
        print(line)

    def finish(self, ended=None):
        """Save what changed and write the pass's line; `ended` says why the pass ended."""
        if json.dumps(self.memory, sort_keys=True) != self.stored:
            self.save()
        state = self.module.snapshot()
        live = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        starting = self.junior.hand_offs(self.junior.HAND_OFF_STARTING)
        parts = [f'{stamp(self.clock())} pass: started {len(self.started)}',
                 f'slots {len(live)}/{self.slots}', f"queued {len(state['queue'])}",
                 f'starting {len(starting)}', f'credit {self.word}', *self.started, *self.notes]
        for (reason, detail), count in self.tally.items():
            parts.append(f'{reason} {count}' + (f' ({detail})' if detail else ''))
        if ended:
            parts.append(ended)
        self.log(' \u00b7 '.join(parts))
        return 0

    # -- the steps --

    def skip(self, record, reason, detail=''):
        print(f"skip {record.get('session')} {reason}")
        self.tally[reason, detail] = self.tally.get((reason, detail), 0) + 1

    def end(self, records, word):
        for record in records:
            print(f"skip {record.get('session')} {word}")
        return self.finish(word)

    def run(self):
        policy = self.module.load_policy()
        self.slots = policy['slots']
        self.read_memory()
        state = self.module.snapshot()
        if self.module.gate(state)[0] == self.module.PAUSED:
            return self.finish('paused')
        word = checkout_word(self.checkout)
        if word is not None:
            if not self.dry:
                return self.finish(word)
            self.notes.append(word)
        records = self.junior.hand_offs()
        left = {record.get('session') for record in
                records + self.junior.hand_offs(self.junior.HAND_OFF_STARTING)
                if isinstance(record.get('session'), str)}
        self.memory['hand_offs'] = {session: entry for session, entry in
                                    self.memory['hand_offs'].items() if session in left}
        if not records:
            return self.finish('none-wait')
        free = self.slots - sum(1 for row in state['rows']
                                if self.module.is_alive(row.get('pid')))
        if free <= 0:
            return self.end(records, 'slots-full')
        limit = policy['starts_per_day']
        if len(self.memory['starts']) >= limit:
            return self.end(records, 'daily-limit')
        self.word = credit_word(self.junior, policy['reserve_usd'], self.clock(),
                                self.credit_state)
        allowed = ALLOWED.get(self.word, 0)
        if allowed == 0:
            return self.end(records, f'credit-{self.word}')
        try:
            answer = json.loads(self.gh_read('api', 'rate_limit'))
            remaining = answer['resources']['graphql']['remaining']
            low = remaining < GITHUB_FLOOR
        except (self.junior.Failure, KeyError, TypeError, ValueError):
            return self.end(records, 'github-failed')
        if low:
            return self.end(records, 'github-low')
        self.starts(records, free, limit, allowed)
        return self.finish()

    def starts(self, records, free, limit, allowed):
        stop = None
        for record in records:
            if stop is None:
                if free <= 0:
                    stop = ('slots-full', '')
                elif len(self.memory['starts']) >= limit:
                    stop = ('daily-limit', '')
                elif allowed == 0:
                    stop = (f'credit-{self.word}', '')
            if stop is not None:
                self.skip(record, *stop)
                continue
            if (not self.junior.HAND_OFF_KEYS <= set(record)
                    or not all(isinstance(record[key], str)
                               for key in ('session', 'by', 'pull_request'))):
                self.skip(record, 'bad-record')
                continue
            failed = self.memory['hand_offs'].get(record['session'])
            if (failed is not None and self.clock() - parse_time(failed['at'])
                    < datetime.timedelta(minutes=HAND_OFF_MINUTES)):
                self.skip(record, 'resting')
                continue
            if self.junior.launcher_running(record['by']):
                self.skip(record, 'senior-runs')
                continue
            reason, detail = self.start(record)
            if reason == 'started':
                free -= 1
                if allowed is not None:
                    allowed -= 1
                said = f"junior {record['session']} {record['pull_request']}"
                print(f'would start {said}' if self.dry else said)
                self.started.append(said)
                continue
            self.skip(record, reason, detail)
            if reason in STOPS:
                stop = (reason, detail)

    def launch(self, verb, session):
        script = os.path.join(self.checkout, 'script', 'opencode_junior')
        return self.command([sys.executable, script, verb, session], START_SECONDS, STOP_SECONDS)

    def rest(self, session):
        self.memory['hand_offs'][session] = {'at': stamp(self.clock())}
        self.save()

    def start(self, record):
        """One `junior-start`: `(reason, detail)`. The start is counted before it runs, so that a
        crash counts a start that may not have happened and never misses one."""
        session = record['session']
        at = stamp(self.clock())
        self.memory['starts'].append(at)
        self.save()
        if self.dry:
            return 'started', ''
        if not self.interruptible:
            # so that a child does not inherit an ignored SIGINT
            signal.signal(signal.SIGINT, signal.default_int_handler)
            self.interruptible = True
        code, out, err, timed_out = self.launch('junior-start', session)
        if timed_out:
            self.rest(session)
            return 'start-timeout', ''
        if code == 0 and f'session {session}' in out.split('\n'):
            return 'started', ''
        if code != 0:
            self.memory['starts'].remove(at)
            self.save()
        message = launcher_message(err)
        reason = classify(message, record)
        if reason == 'host-refused':
            return reason, message
        if reason == 'withdrawn':
            return self.withdraw(session)
        if reason == 'failed':
            self.rest(session)
            return reason, (message or '')[:LINE_LIMIT]
        return reason, ''

    def withdraw(self, session):
        code, _out, err, timed_out = self.launch('withdraw', session)
        if code == 0 and not timed_out:
            return 'withdrawn', ''
        return 'withdraw-failed', (launcher_message(err) or '')[:LINE_LIMIT]


def run_pass(junior, module, checkout, dry=False, clock=utc_clock, gh_read=None, command=None,
             credit_state=None):
    """Carry out one pass over the checkout `checkout`; its exit code."""
    round_ = Round(junior, module, checkout, dry, clock, gh_read or junior.gh_read,
                   command or run_command, credit_state or module.credit_state)
    errors = (junior.Failure, module.Error, OSError)
    lock = None
    try:
        if not dry:
            os.makedirs(folder(module), mode=0o700, exist_ok=True)
            lock = os.open(os.path.join(folder(module), 'pass.lock'),
                           os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print('orchestrator: a pass is running')
                return 0
        try:
            return round_.run()
        except errors as err:
            print(f'orchestrator: {err}', file=sys.stderr)
            if not dry:
                first = (str(err).splitlines() or [''])[0][:LINE_LIMIT]
                round_.log(f'{stamp(clock())} pass: failed {first}')
            return 1
    except OSError as err:
        print(f'orchestrator: {err}', file=sys.stderr)
        return 1
    finally:
        if lock is not None:
            os.close(lock)


# ---- the self-test -----------------------------------------------------------------------------

def selftest(junior, module):
    """Every case over a scratch state, cache and policy, with stand-ins for the allowance read
    and for the command that runs `junior-start` and `withdraw`, and a fixed clock; no network and
    no opencode. Returns `(cases, failures)`."""
    import io

    names = ('XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'OPENCODE_BIN',
             'OPENROUTER_API_KEY')
    saved = {name: os.environ.get(name) for name in names}
    interrupt = signal.getsignal(signal.SIGINT)
    now = datetime.datetime(2026, 12, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)
    failures = []
    cases = 0

    def expect(label, got, want):
        nonlocal cases
        cases += 1
        if got != want:
            failures.append(f'{label}: got {got!r}, want {want!r}')

    def ago(**span):
        return stamp(now - datetime.timedelta(**span))

    def sid(letter):
        return 'ses_' + letter * 26

    a, b, c = sid('a'), sid('b'), sid('c')
    senior = sid('5')

    def policy_text(slots=4, limit=None):
        text = (f'[host]\nslots = {slots}\nper_owner = 1\ndisk_floor_gb = 0\nreserve_usd = 1.0\n\n'
                '[remediate]\nprune_command = ""\n\n[queue]\norder = "oldest-waiting-first"\n')
        return text if limit is None else text + f'\n[pass]\nstarts_per_day = {limit}\n'

    def set_policy(**options):
        with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'w', encoding='utf-8') as f:
            f.write(policy_text(**options))

    def hand_off(session, minutes=10, **fields):
        record = {'session': session, 'owner': 'opencode@h/j', 'kind': 'start', 'worktree': '/w',
                  'pull_request': 'o/r#3', 'timeout': 60, 'text': '/t',
                  'requested': ago(minutes=minutes), 'by': senior, 'role': 'lane'}
        record.update(fields)
        junior.write_state(junior.session_path(session, junior.HAND_OFF),
                           {key: value for key, value in record.items() if value is not None})

    def ran(name, minutes=10, code=0, summary=None, **fields):
        """An ended opencode run's state file."""
        session = sid(name)
        if summary is None:
            summary = f'session {session}\nexit {code}\nlog /l\n\ndone\n'
        state = {'session': session, 'status': 'ended', 'exit': code, 'summary': summary,
                 'model': 'vercel/x', 'ended': ago(minutes=minutes)}
        state.update(fields)
        junior.write_state(junior.session_path(session, '.json'), state)

    @contextlib.contextmanager
    def held(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def running(name, **fields):
        """A state that says `running`, and the lock a live launcher holds on it."""
        ran(name, status='running', ended=None, summary=None, exit=None, **fields)
        return held(junior.session_path(sid(name), '.lock'))

    @contextlib.contextmanager
    def scratch(answered=True):
        """A fresh state, cache and policy; with `answered`, the provider answered just now."""
        with tempfile.TemporaryDirectory() as home:
            os.environ['XDG_STATE_HOME'] = os.path.join(home, 'state')
            os.environ['XDG_CACHE_HOME'] = os.path.join(home, 'cache')
            os.environ['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = os.path.join(home, 'policy.toml')
            for name in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'OPENCODE_BIN',
                         'OPENROUTER_API_KEY'):
                os.environ.pop(name, None)
            set_policy()
            if answered:
                ran('9')
            yield home

    def state_with(rows=0, queue=(), **fields):
        state = {'rows': [{'session': sid(str(i)), 'owner': 'o', 'lane': 'l',
                           'pid': os.getpid()} for i in range(rows)],
                 'queue': list(queue), 'last_prune': None}
        state.update(fields)
        module.save_state(module.default_state_path(), state)

    def read(name):
        try:
            with open(os.path.join(folder(module), name), encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            return None

    def memory():
        return json.loads(read('pass.json') or '{"hand_offs": {}, "starts": []}')

    def refuse(message, code=1, usage=True):
        said = PREFIX + message + '\n' + (junior.USAGE + '\n' if usage else '')
        return lambda argv: (code, '', said, False)

    def started(argv):
        os.unlink(junior.session_path(argv[3], junior.HAND_OFF))
        return 0, f'session {argv[3]}\nstate /s\n', '', False

    class Commands:
        """The stand-in for `junior-start` and `withdraw`: it records each argument list."""

        def __init__(self, answers=None):
            self.answers = answers or {}
            self.calls = []

        def __call__(self, argv, seconds, stop_seconds):
            self.calls.append(argv)
            default = started if argv[2] == 'junior-start' else (lambda _a: (0, '', '', False))
            return self.answers.get((argv[2], argv[3]), default)(argv)

        def made(self):
            return [(argv[2], argv[3]) for argv in self.calls]

    class Allowance:
        def __init__(self, remaining=5000, fails=None):
            self.remaining, self.fails, self.calls = remaining, fails, []

        def __call__(self, *args):
            self.calls.append(args)
            if self.fails is not None:
                raise junior.Failure(self.fails)
            return json.dumps({'resources': {'graphql': {'remaining': self.remaining}}})

    class Result:
        def __init__(self, code, out, err, commands, gh):
            self.code, self.out, self.err = code, out, err
            self.commands, self.gh = commands, gh
            self.lines = out.strip().split('\n') if out.strip() else []
            self.line = self.lines[-1] if self.lines else ''
            self.parts = self.line.split(' \u00b7 ')

        def skips(self):
            return [line for line in self.lines if line.startswith('skip ')]

    with tempfile.TemporaryDirectory() as checkouts:
        def git(*words):
            env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
            subprocess.run(['git', *words], env=env, check=True, capture_output=True)

        detached = os.path.join(checkouts, 'detached')
        branch = os.path.join(checkouts, 'branch')
        for tree in (detached, branch):
            git('init', '-q', '-b', 'main', tree)
            git('-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x')
        git('-C', detached, 'checkout', '-q', '--detach')
        script = os.path.join(detached, 'script', 'opencode_junior')

        def once(commands=None, gh=None, dry=False, at=now, checkout=detached, credit=None):
            commands = Commands() if commands is None else commands
            gh = Allowance() if gh is None else gh

            def no_credit():
                raise AssertionError('the credit was read with no key set')

            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = run_pass(junior, module, checkout, dry=dry, clock=lambda: at, gh_read=gh,
                                command=commands, credit_state=credit or no_credit)
            return Result(code, out.getvalue(), err.getvalue(), commands, gh)

        def argv(verb, session):
            return [sys.executable, script, verb, session]

        try:
            with scratch():
                hand_off(a)
                r = once()
                expect('pass starts a hand-off',
                       (r.code, r.commands.calls, r.gh.calls, r.lines[0], r.line,
                        read('pass.log'), memory()['starts'],
                        [os.stat(os.path.join(folder(module), name)).st_mode & 0o777
                         for name in ('pass.lock', 'pass.json', 'pass.log')]),
                       (0, [argv('junior-start', a)], [('api', 'rate_limit')],
                        f'junior {a} o/r#3',
                        f'{stamp(now)} pass: started 1 \u00b7 slots 0/4 \u00b7 queued 0 \u00b7 '
                        f'starting 0 \u00b7 credit answers \u00b7 junior {a} o/r#3',
                        r.line + '\n', [stamp(now)], [0o600, 0o600, 0o600]))

            with scratch():
                for session, minutes in ((a, 5), (b, 30), (c, 20)):
                    hand_off(session, minutes)
                expect('pass oldest first', once().commands.made(),
                       [('junior-start', b), ('junior-start', c), ('junior-start', a)])

            with scratch():
                state_with(rows=3)
                hand_off(a, 20)
                hand_off(b, 10)
                r = once()
                expect('pass one free slot starts one', (r.commands.made(), r.skips()),
                       ([('junior-start', a)], [f'skip {b} slots-full']))

            with scratch():
                state_with(queue=[{'requested': ago(minutes=1), 'owner': 'o', 'lane': 'l',
                                   'args': {}}])
                hand_off(a)
                r = once()
                expect('pass queue does not hold it', (r.commands.made(), 'queued 1' in r.parts),
                       ([('junior-start', a)], True))

            def ends(label, word, credit='-', arrange=lambda: None, waits=True, **options):
                with scratch(**options):
                    arrange()
                    if waits:
                        hand_off(a)
                    r = once()
                    expect(label,
                           (r.code, r.commands.calls, r.gh.calls, r.parts[-1],
                            f'credit {credit}' in r.parts),
                           (0, [], [], word, True))

            ends('pass nothing waits reads nothing', 'none-wait', waits=False)
            ends('pass paused reads nothing', 'paused',
                 arrange=lambda: state_with(gate={'state': 'paused', 'since': ago(hours=1)}))
            ends('pass slots full reads nothing', 'slots-full', arrange=lambda: state_with(rows=4))

            def used_up():
                set_policy(limit=2)
                os.makedirs(folder(module), exist_ok=True)
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    json.dump({'hand_offs': {}, 'starts': [ago(hours=1), ago(hours=23)]}, f)

            ends('pass daily limit reads nothing', 'daily-limit', arrange=used_up)
            ends('pass credit reads nothing', 'credit-refused', credit='refused',
                 arrange=lambda: ran('8', minutes=5, code=1,
                                     summary=f'session {sid("8")}\nexit 1\nerror APIError: x\n'))

            with scratch():
                hand_off(a)
                r = once(checkout=branch)
                expect('pass on a branch ends', (r.code, r.commands.calls, r.gh.calls,
                                                 r.parts[-1]), (0, [], [], 'on-branch'))
                r = once(checkout=branch, dry=True)
                expect('pass dry run on a branch goes on',
                       (r.lines[0], 'on-branch' in r.parts),
                       (f'would start junior {a} o/r#3', True))
                r = once(checkout=os.path.join(checkouts, 'absent'))
                expect('pass checkout unread ends', (r.code, r.commands.calls, r.parts[-1]),
                       (0, [], 'checkout-unread'))

            def two(answer, label, made, skips, resting=(), starts=None, part=None):
                """Two hand-offs wait; `answer` is what the start of the older one does."""
                with scratch():
                    hand_off(a, 20)
                    hand_off(b, 10)
                    r = once(Commands({('junior-start', a): answer}))
                    got = [r.code, r.commands.made(), r.skips(), sorted(memory()['hand_offs']),
                           len(memory()['starts'])]
                    want = [0, made, skips, list(resting),
                            sum(1 for verb, _s in made[1:] if verb == 'junior-start')
                            if starts is None else starts]
                    if part is not None:
                        got.append(part in r.parts)
                        want.append(True)
                    expect(label, got, want)

            only_a = [('junior-start', a)]
            both = [('junior-start', a), ('junior-start', b)]

            def stopped(word):
                return [f'skip {a} {word}', f'skip {b} {word}']

            two(refuse('not admitted (per_owner cap 1/1 for opencode@h/j); the hand-off waits'),
                'pass owner cap goes on', both, [f'skip {a} owner-cap'])
            two(refuse(f'not admitted (queued behind deadline {ago(hours=1)}); the hand-off '
                       'waits'), 'pass behind queue stops', only_a, stopped('behind-queue'),
                part='behind-queue 2')
            two(refuse(f'the fleet is paused since {ago(hours=1)}; a person runs '
                       'script/orchestrator start', code=2, usage=False),
                'pass paused midway rests nothing', only_a, stopped('paused'))

            def host_refused(label, messages):
                for message in messages:
                    two(refuse(message), label, only_a, stopped('host-refused'),
                        part=f'host-refused 2 ({message})')

            host_refused('pass disk floor rests nothing',
                         ('disk below floor', 'disk still below floor',
                          'remaining credit 0.50 USD is under reserve 1.00 USD',
                          'opencode not found'))
            host_refused('pass github failed midway rests nothing',
                         ('gh timed out after 60 s', 'gh cannot run: no such file',
                          'error connecting to api.github.com', 'o/r#3: gh gave no state and body',
                          'GraphQL: API rate limit already exceeded'))

            two(refuse('not admitted (slots full 4/4); the hand-off waits'),
                'pass not admitted stops', only_a, stopped('not-admitted'))
            two(refuse(f'the senior-engineer {senior} still runs; start its junior once it ends'),
                'pass senior runs goes on', both, [f'skip {a} senior-runs'])
            with scratch():
                hand_off(a)
                with held(junior.session_path(senior, '.lock')):
                    r = once()
                expect('pass senior runs goes on', (r.commands.calls, r.skips()),
                       ([], [f'skip {a} senior-runs']))
            for message in (f'no hand-off waits for session {a}',
                            f'another junior-start has taken the hand-off of {a}; when none runs, '
                            'it was cut short: report it to the maintainer'):
                two(refuse(message), 'pass taken goes on', both, [f'skip {a} taken'])

            for label, message in (
                    ('pass merged is withdrawn',
                     f'o/r#3 is merged; withdraw the hand-off of {a}'),
                    ('pass closed is withdrawn',
                     f'o/r#3 is closed; withdraw the hand-off of {a}'),
                    ('pass other owner is withdrawn',
                     'o/r#3 names the owner claude-code@h/x, not opencode@h/j; nothing started')):
                two(refuse(message), label, [only_a[0], ('withdraw', a), both[1]],
                    [f'skip {a} withdrawn'], starts=1, part='withdrawn 1')
            quoted = f'o/r#4 is merged; withdraw the hand-off of {a}'
            two(refuse(quoted), 'pass quoted refusal is not withdrawn', both,
                [f'skip {a} failed'], resting=[a], part=f'failed 1 ({quoted})')

            for answer in (refuse('cannot remove it'), lambda _argv: (-2, '', '', True)):
                with scratch():
                    hand_off(a, 20)
                    hand_off(b, 10)
                    r = once(Commands({
                        ('junior-start', a): refuse(f'o/r#3 is merged; withdraw the hand-off of '
                                                    f'{a}'),
                        ('withdraw', a): answer}))
                    expect('pass withdraw failed goes on',
                           (r.commands.made(), r.skips(), memory()['hand_offs']),
                           ([only_a[0], ('withdraw', a), both[1]], [f'skip {a} withdraw-failed'],
                            {}))

            with scratch():
                hand_off(a, 30, role=None)
                hand_off(b, 20, pull_request=3)
                hand_off(c, 10)
                r = once()
                expect('pass bad record goes on', (r.commands.made(), r.skips()),
                       ([('junior-start', c)],
                        [f'skip {a} bad-record', f'skip {b} bad-record']))

            with scratch():
                hand_off(a)
                os.environ['OPENCODE_BIN'] = junior.STAND_IN
                path = junior.session_path(a, junior.HAND_OFF)

                def real(given):
                    os.unlink(path)
                    return run_command([sys.executable, junior.__file__, *given[2:]],
                                       START_SECONDS, STOP_SECONDS)

                r = once(Commands({('junior-start', a): real}))
                expect('pass reads the launcher\'s own refusal', (r.code, r.skips()),
                       (0, [f'skip {a} taken']))

            for label, gh, word in (
                    ('pass github low', Allowance(remaining=GITHUB_FLOOR - 1), 'github-low'),
                    ('pass github failed', Allowance(fails='gh exited 1'), 'github-failed')):
                with scratch():
                    hand_off(a)
                    r = once(gh=gh)
                    expect(label, (r.code, r.commands.calls, r.parts[-1]), (0, [], word))

            with scratch():
                hand_off(a)
                failing = Commands({('junior-start', a): refuse('something broke')})
                first = once(failing)
                kept = memory()['hand_offs']
                early = once(failing, at=now + datetime.timedelta(minutes=HAND_OFF_MINUTES - 1))
                before = len(failing.calls)
                once(failing, at=now + datetime.timedelta(minutes=HAND_OFF_MINUTES))
                expect('pass failed rests an hour',
                       (first.skips(), kept, early.skips(), before, len(failing.calls)),
                       ([f'skip {a} failed'], {a: {'at': stamp(now)}}, [f'skip {a} resting'],
                        1, 2))

            with scratch():
                hand_off(a)
                once(Commands({('junior-start', a): refuse('something broke')}))
                expect('pass refused start is not counted', memory()['starts'], [])

            with scratch():
                hand_off(a)

                def crash(_argv):
                    raise RuntimeError('crash')

                try:
                    once(Commands({('junior-start', a): crash}))
                    raised = False
                except RuntimeError:
                    raised = True
                expect('pass counts before it starts', (raised, len(memory()['starts'])),
                       (True, 1))

            with scratch():
                set_policy(limit=1)
                hand_off(a)
                once()
                hand_off(b)
                r = once()
                expect('pass daily limit counts across passes',
                       (r.commands.calls, r.parts[-1]), ([], 'daily-limit'))
                r = once(at=now + datetime.timedelta(hours=24))
                expect('pass daily limit forgets after a day',
                       (r.commands.made(), memory()['starts']),
                       ([('junior-start', b)], [stamp(now + datetime.timedelta(hours=24))]))

            with scratch() as home:
                hand_off(a, 20)
                hand_off(b, 10)
                marker = os.path.join(home, 'interrupted')
                child = ('import sys, time\ntry:\n    time.sleep(60)\n'
                         'except KeyboardInterrupt:\n    open(sys.argv[1], "w").close()\n'
                         '    sys.exit(3)\n')
                results = []

                def slow(_argv):
                    results.append(run_command([sys.executable, '-c', child, marker], 2,
                                               STOP_SECONDS))
                    return results[-1]

                commands = Commands({('junior-start', a): slow})
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                try:
                    first = once(commands)
                    remembered = (sorted(memory()['hand_offs']), len(memory()['starts']))
                    second = once(commands)
                finally:
                    signal.signal(signal.SIGINT, interrupt)
                expect('pass start time limit',
                       ((results[0][0], results[0][3]), os.path.exists(marker), first.skips(),
                        remembered, second.commands.made()),
                       ((3, True), True, stopped('start-timeout'), ([a], 1),
                        [('junior-start', a), ('junior-start', b)]))

            def credit(label, word, arrange, key=None, remaining=None):
                """Two hand-offs wait after `arrange`; the word and the starts it allows."""
                with scratch(answered=False):
                    hand_off(a, 20)
                    hand_off(b, 10)
                    if key:
                        os.environ['OPENROUTER_API_KEY'] = key
                    with arrange() or contextlib.nullcontext():
                        r = once(credit=(lambda: (remaining, 0.0)) if key else None)
                    want = {'answers': 2, 'unproven': 1}.get(word, 0)
                    expect(label, (f'credit {word}' in r.parts, len(r.commands.calls)),
                           (True, want))

            def nothing():
                return None

            def refused(minutes):
                ran('1', minutes=minutes, code=1,
                    summary=f'session {sid("1")}\nexit 1\nerror provider.quota: spent\n')

            def old_answer_and_run():
                ran('1', minutes=180)
                return running('2')

            def old_refusal_and_run():
                refused(40)
                return running('2')

            def broken(seconds):
                def arrange():
                    path = junior.session_path(sid('1'), '.json')
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write('{')
                    at = now.timestamp() - seconds
                    os.utime(path, (at, at))
                return arrange

            credit('pass credit answers', 'answers', lambda: ran('1', minutes=119))
            credit('pass credit unproven', 'unproven', nothing)
            credit('pass credit unproven', 'unproven', lambda: ran('1', minutes=121))
            credit('pass credit unproven', 'unproven', lambda: refused(31))
            credit('pass credit unproven', 'unproven', broken(3 * 3600))
            credit('pass credit silent', 'silent', lambda: running('2'))
            credit('pass credit silent', 'silent', old_answer_and_run)
            credit('pass credit refused', 'refused', lambda: refused(29))
            credit('pass credit refused', 'refused', old_refusal_and_run)
            credit('pass credit unread', 'unread', broken(60))
            credit('pass credit unread', 'unread', lambda: ran('1'), key='k')
            credit('pass credit low', 'low', lambda: ran('1'), key='k', remaining=0.5)
            credit('pass credit low', 'answers', lambda: ran('1'), key='k', remaining=5.0)
            credit('pass credit unproven starts one', 'unproven', nothing)
            credit('pass credit timeout is refused', 'refused',
                   lambda: ran('1', code='timeout',
                               summary=f'session {sid("1")}\nexit timeout\nlog /l\n\n'))
            credit('pass credit no session is refused', 'refused',
                   lambda: ran('1', code=1, summary='exit 1\nlog /l\nboom\n'))

            def passed_over():
                ran('1', minutes=20)
                ran('2', minutes=3, code='signal SIGTERM')
                ran('3', minutes=2, code='launcher error', summary='launcher error: x')
                ran('4', minutes=1, code=1,
                    summary=f'session {sid("4")}\nexit 1\nerror declined\n\n')

            credit('pass credit passes over a signal', 'answers', passed_over)

            def dead():
                ran('2', status='running', ended=None, summary=None, exit=None)

            credit('pass credit ignores a dead running state', 'unproven', dead)

            def claude():
                ran('1', minutes=130)
                ran('2', minutes=1, code=1, model='claude-code/x', summary='exit 1\n')
                return running('3', model='claude-code/x')

            credit('pass credit ignores claude runs', 'unproven', claude)
            credit('pass credit ignores the last message', 'answers',
                   lambda: ran('1', summary=f'session {sid("1")}\nexit 0\nlog /l\n\n'
                                            'error provider.quota: quoted\n'))

            with scratch():
                hand_off(a)
                hand_off(b)

                def admitted(given):
                    state = module.snapshot()
                    state['rows'].append({'session': given[3], 'owner': 'o', 'lane': 'l',
                                          'pid': os.getpid()})
                    module.save_state(module.default_state_path(), state)
                    return started(given)

                commands = Commands({('junior-start', a): admitted, ('junior-start', b): admitted})
                first = once(commands)
                second = once(commands)
                expect('pass twice starts nothing twice',
                       (first.commands.made(), second.parts[-1], 'slots 2/4' in second.parts),
                       ([('junior-start', a), ('junior-start', b)], 'none-wait', True))

            with scratch():
                hand_off(a)
                with held(os.path.join(folder(module), 'pass.lock')):
                    r = once()
                expect('pass overlap',
                       (r.code, r.out, r.commands.calls, r.gh.calls, read('pass.log'),
                        read('pass.json')),
                       (0, 'orchestrator: a pass is running\n', [], [], None, None))

            got = []
            for name in ('pass.json', 'orchestrator.json'):
                with scratch():
                    hand_off(a)
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), name), 'w', encoding='utf-8') as f:
                        f.write('{')
                    r = once()
                    log = (read('pass.log') or '').split('\n')
                    got.append((r.code, r.commands.calls, r.err.startswith('orchestrator: '),
                                log[0].startswith(f'{stamp(now)} pass: failed '), len(log)))
            expect('pass damaged state refuses', got, [(1, [], True, True, 2)] * 2)

            with scratch():
                state_with()
                module.snapshot()
                hand_off(a, 20)
                hand_off(b, 10)

                def files():
                    found = {}
                    for name in sorted(os.listdir(folder(module))):
                        with open(os.path.join(folder(module), name), 'rb') as f:
                            found[name] = f.read()
                    return found

                before = files()
                dry = once(dry=True)
                after = files()
                real_pass = once()
                expect('pass dry run writes nothing',
                       ('orchestrator.json.lock' in before, after == before, dry.commands.calls,
                        dry.line.startswith('dry-run '),
                        [line for line in dry.lines[:-1]],
                        [line for line in real_pass.lines[:-1]]),
                       (True, True, [], True,
                        [f'would start junior {a} o/r#3', f'would start junior {b} o/r#3'],
                        [f'junior {a} o/r#3', f'junior {b} o/r#3']))

            def limit_of(text):
                set_policy()
                with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'a', encoding='utf-8') as f:
                    f.write(text)
                try:
                    return module.load_policy()['starts_per_day']
                except module.Error as err:
                    return str(err).split(': ', 1)[1]

            with scratch():
                unnamed = limit_of('')
                del os.environ['AGENT_WORKFLOW_ORCHESTRATOR']
                builtin = module.load_policy(announce=False)['starts_per_day']
                expect('policy starts_per_day default', (unnamed, builtin), (200, 200))
            with scratch():
                expect('policy starts_per_day read',
                       (limit_of('[pass]\nstarts_per_day = 7\n'),
                        limit_of('[pass]\nstarts_per_day = 0\n')), (7, 0))
                expect('policy starts_per_day refused',
                       [limit_of(f'[pass]\nstarts_per_day = {value}\n')
                        for value in ('-1', 'true', '"5"')],
                       ['starts_per_day must be an integer at least 0'] * 3)
        finally:
            signal.signal(signal.SIGINT, interrupt)
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
    return cases, failures
