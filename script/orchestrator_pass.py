#!/usr/bin/env python3
"""One unattended round of the fleet: start the work that waits on this host, then the hourly
sweep when it is due, then seat repository owners.

`script/orchestrator` imports this module for `pass` and `status`; it is not a command. A pass
calls no model and waits for no run. It starts, in this order, the plan and final reviews that
wait, the junior hand-offs that wait (oldest first), the starts that the launcher queued, the sweep
that is due, and then a repository owner in each repository that passes the seating tests of
`skills/queue/SKILL.md` ("Seating owners"), within the limits below. It adds no timer: a person runs
`script/orchestrator pass`, and nothing here starts, enables or installs anything.

THE FILES, in the folder of the orchestrator's state file, created 0600. `pass.lock` is held by the
one pass that runs. `pass.json` holds `hand_offs`, per session `at`, the time of its last failure
(an entry with no record left is dropped); `starts`, the times of the last 24 hours' starts;
`sweep`, `at`, the time a pass last tried to start a sweep, or empty; `repositories`, the list of
repositories with a ledger, as `at` and `names`, or empty; `seats`, per repository `at`, the time a
pass last tried to seat it or failed to read it; and `checked`, per repository `at` and `activity`,
written when the full check found no work. The last two drop every name that is not in a list that
has names. It is written through a temporary file and `os.replace`. `pass.log` has one line for each
pass. A `pass.json` that cannot be parsed refuses the pass, because the count of starts is unknown.
A pass that holds the lock and fails writes `<time> pass: failed <error>` there and exits 1. The
folder `pass-briefs/` (0700) holds one brief for each repository a pass seated,
`<owner>--<repository>.md` (0600), and `sweep.md` (0600) for the sweeps; each stays, because a
queued start keeps its path and reads it later. `drain-<pid>-<n>.log` (0600) holds the output of the
`n`th `drain` of the pass whose process is `<pid>`. The pass removes it when the command has ended,
and leaves it otherwise.

THE STEPS, in order. A step that ends the pass writes its line and exits 0. Take the lock, or print
that a pass is running. End when the fleet is paused (`paused`). End when the checkout that holds
the launcher is on a branch (`on-branch`) or cannot be read (`checkout-unread`), since a run would
start with that branch's launcher, roles and hook; a dry run reports either and goes on. Run
`script/stable_worktree move`. End when it moved the checkout (`checkout-moved`, since this process
has the old code), did not end in time (`move-timeout`), found changes (`checkout-changed`) or a
branch (`on-branch`), or failed (`move-failed`); `already at` and any other `not moved` go on. When
a session runs in the checkout and `status` says `from=checkout` and behind, no sweep and no new
seat starts and the pass ends with `checkout-behind`. After a move that goes on, the state is read
again, and a fleet paused meanwhile ends the pass (`paused`). End when no slot is free
(`slots-full`). When no review, hand-off or queued start waits and the free slots less those spoken
for are under `SEAT_SLOTS`, end without a read of GitHub (`seat-slots`), unless a sweep is due;
where the checkout is held back, end (`checkout-behind`) whether or not one is. A ledger that cannot
be read fails the pass before anything starts. End on the daily limit (`daily-limit`, `[pass]
starts_per_day`). End on `credit-<word>` when the word allows nothing and no review waits: reviews
run on the Claude subscription, so the word of the fleet's provider does not stop them. End when
GitHub's hourly GraphQL or REST allowance is under `GITHUB_FLOOR` (`github-low`) or cannot be read
(`github-failed`).

THE REVIEWS. When a review waits and does not rest after a failure, run `script/review_wait next`
once. It takes no count of its own, so when fewer starts are left in the day than it could make,
the pass ends (`daily-limit`) without it. Each start is counted before the command runs, and those
that did not happen are taken back. The pass prints `review <pull request>` for each start and
tallies `review-dropped (<pull request> <cause>)`, `review-failed (<last line>)` for an exit other
than 0, and `review-timeout`, which keeps the count. Then the pass ends on `credit-<word>` when
the word allows nothing.

THE HAND-OFFS. Run `script/opencode_junior junior-start` for each record while a slot is free and
the limits allow one more. `junior-start` makes every check itself; `TABLE` below says what each of
its refusals does to the pass. A refusal of the host or of a person (`STOPS`) ends the pass.

THE QUEUED STARTS. Unless the hand-offs stopped for a reason in `STOPS` other than `behind-queue`,
which means that a queued start has the earlier deadline, run `script/opencode_junior drain` once
for each queued start while a slot is free, the day has a start left and the credit word allows one.
The command runs in a session of its own and is never stopped, since it may be the parent of a run
by then. A detached entry gets `START_SECONDS` and any other 30 seconds. The pass prints
`queued <session> <lane>` for each start, or `queued foreground <lane>` for one that still runs. The
step ends when the queue is empty, when the launcher's next entry waits (`queue-waits`), when a
start fails (`queue-failed`) and when a command still runs (`queue-timeout` for a detached one and
`queue-foreground` for another, each with the path of its log). Before the first `drain` the pass
looks for opencode (`host-refused`), since `drain` takes the entry off the queue before the launcher
does. A refusal of the host or of a person (`paused`, `host-refused`) ends the pass, so that no seat
meets the same refusal. A stop in `STOPS` of the hand-offs ends the pass here too.

THE SWEEP. The hourly sweep of `skills/queue/SKILL.md` ("The hourly sweep") starts after the queued
starts and before the seats, when a slot is free, the day has a start left, the credit word allows
one and a sweep is due. It needs one slot, and may take the one kept for a seat's lane. The previous
sweep is the newest opencode `shepherd` launch row of the agent ledger whose session state names no
`pull_request`. A sweep is due unless, by the first that holds: a `shepherd` start without a pull
request is queued (`sweep-queued`); the previous sweep still runs (`sweep-runs`); its start does not
parse or is over a minute in the future (`sweep-unread`); it began under `SWEEP_MINUTES` ago
(`sweep-later`); or a pass tried to start one under `REST_MINUTES` ago (`sweep-rests`), since a
start that fails leaves no ledger row. The pass writes the brief `sweep the board` to
`pass-briefs/sweep.md`, runs `start --agent shepherd --detach` and prints `sweep <session>`. The
line of the pass counts why none started, except `sweep-later`, for which a dry run prints nothing
either. A start that does not answer with a
session ends the pass. A ledger that cannot be read at this step counts `sweep-ledger-unread` and
ends the pass too, with what it had started.

THE SEATS. The slots spoken for come off the slots that seats may use: one for each queued start,
for each review that waits and does not rest, and for each running seat that has no lane, because
work that already waits and the first lane of a seat keep their slots. What waits starts first and
may take the slot kept for a seat's lane. A pass ends this step with `seat-slots` while fewer than
`SEAT_SLOTS` slots are free, with `daily-limit` or `credit-<word>` at those limits, and with
`github-failed <message>` when a read fails; what already started stays started. It reads the
repositories that have a ledger (kept `REPOSITORIES_MINUTES`), the lease issue, and one probe
query for each `PROBE_SIZE` repositories that counts the ready and held issues and the open pull
requests and gives the newest update, the repository's activity. It drops a repository that has a
seat running or queued (`seated`), has a live lease (`leased`), rests (`resting`: `REST_MINUTES`
after an attempt or a seat, and `IDLE_REST_MINUTES` after a seat that failed or started no lane),
has not changed since the full check found no work (`nothing-new`: `RECHECK_MINUTES`, or
`CHANGED_MINUTES` whatever changed), or has nothing counted (`no-work`). The others are taken one
at a time, one never tried first and the one tried longest ago next. A repository qualifies when an
issue passes tests 1 to 4 of the launchable test, or an ask waits on the owner. Just before a start
the slots are read again. A start that does not answer with a session ends the step.

THE CREDIT. No command reads the allowance of the provider the fleet runs on
(nifeos/agent_workflow#429), so a pass judges by what the provider last did, from the opencode
session states on this host; `credit_word` gives the rule. A timeout counts as a refusal because
opencode waits without an error at the provider's five-hour limit.

A DRY RUN does not fetch or move its checkout, so it can name a seat that a real pass would hold
back. It takes no lock, runs no `review_wait`, `junior-start`, `drain` or `start`, assumes that each
start succeeds and writes no file of the pass; reading the state may create the launcher's own
`orchestrator.json.lock`. It prints `would start review <pull request>`, `would start junior
<session> <pull request>`, `would start queued <owner> <lane>`, `would sweep` or `skip sweep
<word>`, `would seat <repository> (<reference>)` and, for each repository it drops, `skip
<repository> <reason>`.

BUGS. A record that is `hand-off-starting` is counted and never touched; a person looks at it. A
pass starts no waiter, so the sweep finds a run it started from the queue when that run ends. The
log of a `drain` that outlived its pass stays until someone removes it. A sweep that a pass starts,
or that was queued, is detached, so `script/opencode_junior wait <session>` reads its report, but
nobody starts the watch runs it names until the next sweep, unless someone reads it. Under
`earliest-deadline-first` the deadline decides between hand-offs and queued starts, so a hand-off
behind an earlier deadline waits for a later pass. A repository whose reads keep failing ends one
pass in each `REST_MINUTES`. `github_clear` does not read `Part of` lanes until
nifeos/agent_workflow#414 lands, so a repository whose ready issues are all held that way gets a
seat that starts nothing, and then rests `IDLE_REST_MINUTES`. A dry run names each waiting review
that fits the slots, and does not apply `per_owner` to them, so a pass can start fewer. While
following `stable` is off, a sweep, a watch run or a queued seat that always overlaps the next holds
back every new seat, and each pass says `checkout-behind`. A `move` that is stopped or fails during
its checkout can leave changed files and `.git/index.lock`; each later pass ends with
`checkout-changed` or `move-failed` until a person puts the checkout right.

Name: provisional, `orchestrator_pass`, its constants and `pass.lock`, `pass.json` and `pass.log`,
minted 2026-12-22 (UTC) by lane/388-orchestrator-pass; `SEAT_SLOTS`, `REST_MINUTES`,
`IDLE_REST_MINUTES`, `REPOSITORIES_MINUTES`, `RECHECK_MINUTES`, `CHANGED_MINUTES`,
`READ_SECONDS`, `PROBE_SIZE`, `SEAT_BRIEF`, `pass-briefs/` and the keys `repositories`, `seats`
and `checked` of `pass.json`, minted 2026-12-22 (UTC) by lane/458-orchestrator-seats;
`spawn_command`, `drain-<pid>-<n>.log`, `REVIEW_STARTED_LINE` and `REVIEW_DROPPED_LINE`, minted
2026-12-22 (UTC) by lane/451-pass-order; `Round.move`, `Round.held_back` and the words
`checkout-moved`, `checkout-behind`, `checkout-changed`, `move-timeout`, `move-warned`,
`move-failed` and `not-moved`, minted 2026-12-22 (UTC) by lane/462-pass-moves; `SWEEP_MINUTES`,
`previous_sweep`, `sweep_word`, `Round.sweep`, `Round.begin`, `pass-briefs/sweep.md`, the key
`sweep` of `pass.json` and the words `sweep-queued`, `sweep-runs`, `sweep-unread`, `sweep-later`,
`sweep-rests` and `sweep-ledger-unread`, provisional, minted 2026-12-22 (UTC) by
lane/388-pass-sweep.
"""

import contextlib
import datetime
import fcntl
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import types

# how long a hand-off that failed waits before it is tried again: a cause that lasts is not retried
# at every pass
HAND_OFF_MINUTES = 60
# how old an ended run may be and still show that the provider answers: the launcher's default time
# limit
EVIDENCE_HOURS = 2
# how long a provider refusal stops every start: long enough not to run into the same limit at once
REFUSAL_MINUTES = 30
# points or requests that must be left in each of GitHub's hourly GraphQL and REST allowances, which
# the whole fleet shares
GITHUB_FLOOR = 1000
# how long one `junior-start` may take: it reads one pull request and detaches. `review_wait next`,
# the `drain` of a detached start and each command of `stable_worktree` get as long
START_SECONDS = 300
# how long it may take to end after SIGINT: it puts its record back on the way out.
# `stable_worktree` gets as long
STOP_SECONDS = 30
# slots a seat needs: its own and one for a lane, or seats would fill every slot and their lanes
# would have none; `Round.held` keeps the second one while a running seat has no lane
SEAT_SLOTS = 2
# how long a repository rests after a seat that started a lane, and after any attempt by a pass:
# the seating tests do not see all of the launchable test, so a seat that finds nothing is not
# started again at once
REST_MINUTES = 30
# how long after the previous sweep began the next one is due (skills/queue, "The hourly sweep")
SWEEP_MINUTES = 60
# how long it rests after a seat that started no lane, or that failed: the next one would most
# likely do the same
IDLE_REST_MINUTES = 120
# how long the list of repositories is kept: a new ledger is rare and each list costs a search
REPOSITORIES_MINUTES = 60
# how long "no work" stands while nothing changes in the repository: a blocker elsewhere can close
# without a change there
RECHECK_MINUTES = 60
# how long it stands when something did change: a busy repository changes at every pass, and the
# full check costs many requests
CHANGED_MINUTES = 15
# how long one read of a seating test may take: the `gh` of the repo-owner scripts has no time
# limit, and a read that hangs would hold `pass.lock` for good
READ_SECONDS = 120
# repositories in one probe query: small enough for GitHub to answer in one query
PROBE_SIZE = 50
# the brief of "Seating owners" in `skills/queue/SKILL.md`, which the self-test compares it with
SEAT_BRIEF = (
    'Take the seat for {repository} and run one turn as agents/repo-owner.md says: the start of\n'
    'every turn, the triage step included, and step 7 ("The top-up"). There is no other item. '
    'Update\n'
    'the ledger and release the seat as the last action.\n')
# a name that goes into a query and a file name
REPOSITORY_NAME = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')
SESSION_LINE = re.compile(r'session (ses_[A-Za-z0-9]+)')
QUEUED_PREFIX = 'orchestrator: queued '
REVIEW_STARTED_LINE = re.compile(r'event (\S+#[0-9]+) review-started')
REVIEW_DROPPED_LINE = re.compile(r'event (\S+) review-dropped (.+)')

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


def spawn_command(argv, log, seconds):
    """Start `argv` in a session of its own, with no input and both outputs in the new file `log`,
    and wait at most `seconds`: `(code, text)`, where `code` is None when it still runs.

    It never stops the command: by then `drain` may be the parent of a run, which an interrupt
    would end.
    """
    with contextlib.suppress(FileNotFoundError):
        os.unlink(log)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, 'wb') as out:
        os.fchmod(out.fileno(), 0o600)
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                 start_new_session=True)
    try:
        code = child.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        code = None
    with open(log, encoding='utf-8', errors='replace') as f:
        return code, f.read()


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


# ---- the seating tests -------------------------------------------------------------------------

class ReadTimeout(BaseException):
    """A read ran out of time. Not an `Exception`, so no `except Exception` in a script takes it."""


class ReadFailed(Exception):
    """A read of a seating test failed; the message is one line."""


def seat_scripts(junior):
    """The repo-owner scripts that the seating tests call, and their settings."""
    loaded = {name: junior.load_repo_script(name)
              for name in ('lease', 'triage', 'deps', 'trust', 'ruling')}
    return types.SimpleNamespace(settings=loaded['triage'].config.load(), **loaded)


def probe_query(names, ready, held):
    """One GraphQL query with an alias `r<n>` for each repository."""
    newest = 'first:1,orderBy:{field:UPDATED_AT,direction:DESC}'
    parts = []
    for index, name in enumerate(names):
        owner, repository = name.split('/', 1)
        parts.append(
            f'r{index}:repository(owner:{json.dumps(owner)},name:{json.dumps(repository)}){{'
            f'ready:issues(states:OPEN,labels:{json.dumps(list(ready))}){{totalCount}} '
            f'held:issues(states:OPEN,labels:{json.dumps(list(held))}){{totalCount}} '
            'open:pullRequests(states:OPEN){totalCount} '
            f'latestIssue:issues({newest}){{nodes{{updatedAt}}}} '
            f'latestPull:pullRequests({newest}){{nodes{{updatedAt}}}}}}')
    return 'query{' + ' '.join(parts) + '}'


def parse_probe(out, names):
    """Per name `((ready, held, open), activity)`; ReadFailed when the answer is not whole."""
    try:
        data = json.loads(out)['data']
        found = {}
        for index, name in enumerate(names):
            entry = data[f'r{index}']
            counts = tuple(entry[key]['totalCount'] for key in ('ready', 'held', 'open'))
            times = []
            for key in ('latestIssue', 'latestPull'):
                nodes = entry[key]['nodes']
                if not isinstance(nodes, list):
                    raise TypeError(key)
                times.append(nodes[0]['updatedAt'] if nodes else '-')
            if not all(type(count) is int for count in counts):
                raise TypeError('totalCount')
            found[name] = (counts, ' '.join(times))
    except (KeyError, TypeError, ValueError):
        raise ReadFailed('the probe answer is malformed')
    return found


def session_states(junior):
    """Every session state on this host, as `credit_word` reads them."""
    directory = os.path.dirname(junior.session_path('x', '.json'))
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        return []
    states = (junior.read_state(os.path.join(directory, name))
              for name in names if name.endswith('.json'))
    return [state for state in states if state is not None]


def well_formed(memory):
    """Whether the seats' three keys of `pass.json` and the sweep's have their shapes."""
    repositories, seats, checked = (memory[key] for key in ('repositories', 'seats', 'checked'))
    sweep = memory['sweep']
    if not all(isinstance(value, dict) for value in (repositories, seats, checked, sweep)):
        return False
    if sweep and not parse_time(sweep.get('at')):
        return False
    if repositories and not (parse_time(repositories.get('at'))
                             and isinstance(repositories.get('names'), list)
                             and all(isinstance(name, str) for name in repositories['names'])):
        return False
    if not all(isinstance(entry, dict) and parse_time(entry.get('at'))
               for entry in (*seats.values(), *checked.values())):
        return False
    return all(isinstance(entry.get('activity'), str) for entry in checked.values())


# ---- the sweep ---------------------------------------------------------------------------------

def previous_sweep(junior):
    """`(row, state)` of the newest sweep, or None when none has run.

    `row` is the newest opencode `shepherd` launch row of the agent ledger whose session state
    names no `pull_request`, as the command of "The hourly sweep" finds it. An unreadable ledger
    raises `junior.Failure`, since reading it as empty would start a sweep at every pass.
    """
    ids = junior.load_agent_id()
    try:
        rows = ids.read_rows(ids.default_ledger())
    except OSError as err:
        raise junior.Failure(f'cannot read the agent ledger: {err}')
    for row in reversed(rows):
        if (row.get('row') != 'launch' or row.get('agent_type') != junior.SWEEP_ROLE
                or row.get('harness') != 'opencode'):
            continue
        handle = row.get('handle')
        if not isinstance(handle, str) or not re.fullmatch(junior.ANY_SESSION_FORM, handle):
            continue
        state = junior.read_state(junior.session_path(handle, '.json')) or {}
        if not state.get('pull_request'):
            return row, state
    return None


def sweep_word(junior, module, state, memory, now):
    """None when a sweep is due, else why not. `state` is the orchestrator's state and `memory`
    that of `pass.json`."""
    previous = previous_sweep(junior)
    for entry in state['queue']:
        args = entry.get('args') or {}
        if args.get('agent') == junior.SWEEP_ROLE and not args.get('pull_request'):
            return 'sweep-queued'
    if previous is not None:
        row = previous[0]
        session = row['handle']
        if (any(live.get('session') == session and module.is_alive(live.get('pid'))
                for live in state['rows'])
                or junior.launcher_running(session)):
            return 'sweep-runs'
        began = parse_time(row.get('start'))
        if began is None or began - now > datetime.timedelta(minutes=1):
            return 'sweep-unread'
        if now - began < datetime.timedelta(minutes=SWEEP_MINUTES):
            return 'sweep-later'
    tried = parse_time(memory['sweep'].get('at'))
    if tried is not None and now - tried < datetime.timedelta(minutes=REST_MINUTES):
        return 'sweep-rests'
    return None


# ---- the pass ----------------------------------------------------------------------------------

class Round:
    """One pass: its memory in `pass.json`, and the tally that its log line states."""

    def __init__(self, junior, module, checkout, dry, clock, gh_read, command, spawn_command,
                 credit_state, load_scripts):
        self.junior, self.module, self.checkout, self.dry = junior, module, checkout, dry
        self.clock, self.gh_read, self.command = clock, gh_read, command
        self.credit_state, self.load_scripts = credit_state, load_scripts
        self.spawn_command = spawn_command
        self.policy = None
        # what a dry run said it would start from the reviews and the queue, and the seats among it
        self.foretold = 0
        self.foretold_seats = 0
        self.memory = None
        self.stored = None
        self.slots = 0
        self.word = '-'
        self.started = []
        self.notes = []
        self.tally = {}
        self.interruptible = False
        # whether a session keeps the checkout behind, so that no new seat starts
        self.held_back = False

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
        if isinstance(memory, dict):
            for key in ('repositories', 'seats', 'checked', 'sweep'):
                memory.setdefault(key, {})
        if not (isinstance(memory, dict) and isinstance(memory.get('hand_offs'), dict)
                and isinstance(memory.get('starts'), list)
                and all(parse_time(at) for at in memory['starts'])
                and all(isinstance(entry, dict) and parse_time(entry.get('at'))
                        for entry in memory['hand_offs'].values())
                and well_formed(memory)):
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

    def count(self, reason, detail=''):
        self.tally[reason, detail] = self.tally.get((reason, detail), 0) + 1

    def skip(self, record, reason, detail=''):
        print(f"skip {record.get('session')} {reason}")
        self.count(reason, detail)

    def end(self, records, word):
        for record in records:
            print(f"skip {record.get('session')} {word}")
        return self.finish(word)

    def run(self):
        policy = self.policy = self.module.load_policy()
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
        if not self.dry:
            word = self.move()
            if word is not None:
                return self.finish(word)
            # a move can take minutes, in which runs end and a person can pause the fleet
            state = self.module.snapshot()
            if self.module.gate(state)[0] == self.module.PAUSED:
                return self.finish('paused')
        records = self.junior.hand_offs()
        left = {record.get('session') for record in
                records + self.junior.hand_offs(self.junior.HAND_OFF_STARTING)
                if isinstance(record.get('session'), str)}
        self.memory['hand_offs'] = {session: entry for session, entry in
                                    self.memory['hand_offs'].items() if session in left}
        reviews = self.module.startable_reviews(state)
        free = self.slots - self.live(state)
        if free <= 0:
            return self.end(records, 'slots-full')
        # read before anything starts, so that an unreadable ledger fails the pass here
        due = sweep_word(self.junior, self.module, state, self.memory, self.clock()) is None
        if (not reviews and not records and not state['queue']
                and (self.held_back or (free - self.held(state) < SEAT_SLOTS and not due))):
            return self.end(records, 'checkout-behind' if self.held_back else 'seat-slots')
        limit = policy['starts_per_day']
        if len(self.memory['starts']) >= limit:
            return self.end(records, 'daily-limit')
        self.word = credit_word(self.junior, policy['reserve_usd'], self.clock(),
                                self.credit_state)
        allowed = ALLOWED.get(self.word, 0)
        if allowed == 0 and not reviews:
            return self.end(records, f'credit-{self.word}')
        try:
            answer = json.loads(self.gh_read('api', 'rate_limit'))
            low = any([answer['resources'][name]['remaining'] < GITHUB_FLOOR
                       for name in ('graphql', 'core')])
        except (self.junior.Failure, KeyError, TypeError, ValueError):
            return self.end(records, 'github-failed')
        if low:
            return self.end(records, 'github-low')
        free, word = self.reviews(reviews, free, limit)
        if word is not None:
            return self.end(records, word)
        if allowed == 0:
            return self.end(records, f'credit-{self.word}')
        free, allowed, stop = self.starts(records, free, limit, allowed)
        if stop is None or stop[0] == 'behind-queue' or stop[0] not in STOPS:
            free, allowed, queue_stop = self.queued(free, limit, allowed)
            stop = queue_stop or stop
        if stop is not None and stop[0] in STOPS:
            return self.finish()
        if self.held_back:
            return self.finish('checkout-behind')
        free, allowed, stopped = self.sweep(free, limit, allowed)
        if stopped:
            return self.finish()
        # a dry run leaves in the state what it said it would start, which is off `free` already
        held = self.held(self.module.snapshot()) - self.foretold
        return self.finish(self.seats(free - held, limit, allowed))

    def move(self):
        """Move the checkout with `script/stable_worktree move`: the word that ends the pass, or
        None. It sets `held_back` when a session keeps the checkout behind."""
        script = os.path.join(self.checkout, 'script', 'stable_worktree')

        def ask(command):
            return self.command([sys.executable, script, command], START_SECONDS, STOP_SECONDS)

        self.allow_interrupt()
        code, out, err, timed_out = ask('move')
        if timed_out:
            return 'move-timeout'
        first = out.split('\n', 1)[0]
        prefix = 'stable_worktree: '
        session = None
        moved = re.fullmatch(r'moved ([0-9a-f]{40}) to ([0-9a-f]{40})', first)
        if code == 0 and moved:
            return f'checkout-moved {moved[1][:12]} {moved[2][:12]}'
        if code == 1 and first.startswith('not moved: '):
            why = first.removeprefix('not moved: ')
            if why.startswith('it is on branch '):
                return 'on-branch'
            if why == 'it has changes':
                return 'checkout-changed'
            session = re.fullmatch(r'.+ runs in it', why)
            self.notes.append(f'not-moved ({why[:LINE_LIMIT]})')
        elif not (code == 0 and re.fullmatch(r'already at [0-9a-f]{40}', first)):
            lines = err.strip().splitlines()
            said = lines[-1].removeprefix(prefix) if lines else f'exit {code}'
            return f'move-failed ({said[:LINE_LIMIT]})'
        warned = [line for line in err.split('\n') if line.startswith(prefix)]
        if warned:
            self.notes.append(f'move-warned ({warned[-1].removeprefix(prefix)[:LINE_LIMIT]})')
        if session:
            # `status` reads nothing from the network; an answer that is not this holds nothing
            code, out, _err, timed_out = ask('status')
            found = re.match(
                r'commit [0-9a-f]{40} from=(checkout|stable) behind=([0-9]+|unknown)\b', out)
            self.held_back = (not timed_out and code == 0 and found is not None
                              and found[1] == 'checkout' and found[2] != '0')
        return None

    def live(self, state):
        return sum(1 for row in state['rows'] if self.module.is_alive(row.get('pid')))

    def held(self, state):
        """The free slots that are spoken for: the queue, the waiting reviews that do not rest,
        and one for the first lane of each live seat that has none, which in a dry run includes
        each queued seat that it said it would start."""
        prefix = self.junior.SEAT_OWNER.format(repository='')
        alive = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        seats_with_lane = {self.seat_of(row) for row in alive} - {None}
        without_lane = sum(
            1 for row in alive if str(row.get('owner')).startswith(prefix)
            and not (isinstance(row.get('session'), str) and row['session'] in seats_with_lane))
        return (len(state['queue']) + len(self.module.startable_reviews(state)) + without_lane
                + self.foretold_seats)

    def seat_of(self, row):
        """The session of the seat that the run of `row` is a lane of, or None."""
        session = row.get('session')
        if not isinstance(session, str):
            return None
        found = self.junior.read_state(self.junior.session_path(session, '.json'))
        seat = None if found is None else found.get('seat_session')
        return seat if isinstance(seat, str) else None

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
        return free, allowed, stop

    def launch(self, verb, session):
        script = os.path.join(self.checkout, 'script', 'opencode_junior')
        return self.command([sys.executable, script, verb, session], START_SECONDS, STOP_SECONDS)

    def rest(self, session):
        self.memory['hand_offs'][session] = {'at': stamp(self.clock())}
        self.save()

    def count_start(self):
        """Count one start and save before it runs, so that a crash counts one too many and never
        one too few; returns the time counted."""
        at = stamp(self.clock())
        self.memory['starts'].append(at)
        self.save()
        return at

    def allow_interrupt(self):
        if not self.interruptible:
            # so that a child does not inherit an ignored SIGINT
            signal.signal(signal.SIGINT, signal.default_int_handler)
            self.interruptible = True

    def start(self, record):
        """One `junior-start`: `(reason, detail)`. The start is counted before it runs, so that a
        crash counts a start that may not have happened and never misses one."""
        session = record['session']
        at = self.count_start()
        if self.dry:
            return 'started', ''
        self.allow_interrupt()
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

    # -- the reviews and the queue --

    def say(self, said):
        """Print one start and add it to the pass's line."""
        print(f'would start {said}' if self.dry else said)
        self.started.append(said)

    def uncount(self, at):
        self.memory['starts'].remove(at)
        self.save()

    def reviews(self, waiting, free, limit):
        """Start the waiting reviews with `review_wait next`: `(free, word)`, the slots left, and
        `daily-limit` when too few starts are left, else None."""
        if not waiting or free <= 0:
            return free, None
        most = min(free, len(waiting))
        if limit - len(self.memory['starts']) < most:
            return free, 'daily-limit'
        times = [self.count_start() for _ in range(most)]
        if self.dry:
            for entry in waiting[:most]:
                self.say(f"review {entry.get('pull_request')}")
            self.foretold += most
            return free - most, None
        self.allow_interrupt()
        script = os.path.join(self.checkout, 'script', 'review_wait')
        code, out, err, timed_out = self.command([sys.executable, script, 'next'], START_SECONDS,
                                                 STOP_SECONDS)
        started = 0
        for line in out.split('\n'):
            found = REVIEW_STARTED_LINE.fullmatch(line)
            if found:
                self.say(f'review {found[1]}')
                started += 1
                continue
            found = REVIEW_DROPPED_LINE.fullmatch(line)
            if found:
                self.count('review-dropped', f'{found[1]} {found[2]}')
        if timed_out:
            self.count('review-timeout')
            return free - most, None
        for at in times[started:]:
            self.uncount(at)
        if code != 0:
            lines = err.strip().splitlines() or out.strip().splitlines() or ['']
            self.count('review-failed', lines[-1][:LINE_LIMIT])
        return free - started, None

    def queue_state(self):
        """A fresh state without the rows whose process is gone, as `drain` sees it."""
        state = self.module.snapshot()
        state['rows'] = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        return state

    def queued(self, free, limit, allowed):
        """Start the queued entries that the limits allow: `(free, allowed, stop)`, where `stop`
        is None or the `(reason, detail)` of a refusal that ends the pass."""
        if self.dry:
            return (*self.foretell(free, limit, allowed), None)
        number = 0
        while free > 0 and len(self.memory['starts']) < limit and allowed != 0:
            state = self.queue_state()
            if not state['queue']:
                break
            entry = state['queue'][self.module.next_index(self.policy, state)]
            if number == 0:
                try:
                    self.junior.find_binary()
                except self.junior.Failure as err:
                    self.count('host-refused', str(err))
                    return free, allowed, ('host-refused', str(err))
            number += 1
            owner, lane = entry.get('owner'), entry.get('lane')
            detached = (entry.get('args') or {}).get('detach') is True
            at = self.count_start()
            self.allow_interrupt()
            log = os.path.join(folder(self.module), f'drain-{os.getpid()}-{number}.log')
            script = os.path.join(self.checkout, 'script', 'opencode_junior')
            # a refusal comes back within 30 seconds, and a foreground run holds the pass no longer
            code, out = self.spawn_command([sys.executable, script, 'drain'], log,
                                           START_SECONDS if detached else 30)
            less = allowed if allowed is None else allowed - 1
            if code is None:
                if detached:
                    self.count('queue-timeout', log)
                else:
                    self.say(f'queued foreground {lane}')
                    # the log holds the only copy of that run's report
                    self.count('queue-foreground', log)
                return free - 1, less, None
            with contextlib.suppress(OSError):
                os.unlink(log)
            lines = out.split('\n')
            if code == 0:
                found = next(filter(None, map(SESSION_LINE.fullmatch, lines)), None)
                if found:
                    self.say(f'queued {found[1]} {lane}')
                    free, allowed = free - 1, less
                    continue
                if 'orchestrator: queue empty' in lines:
                    self.uncount(at)
                    break
                waits = re.escape(QUEUED_PREFIX) + r'[0-9]+ \((.*)\)'
                found = next(filter(None, (re.fullmatch(waits, line) for line in lines)), None)
                if found:
                    self.uncount(at)
                    self.count('queue-waits', found[1])
                    break
            message = launcher_message(out)
            said = (message or '')[:LINE_LIMIT]
            if code != 0:
                self.uncount(at)
                reason = classify(message, {'session': '', 'pull_request': ''})
                if reason in ('paused', 'host-refused'):
                    self.count(reason, said)
                    return free, allowed, (reason, said)
            self.count('queue-failed', f'{owner} {lane} {said}'.rstrip())
            break
        return free, allowed, None

    def foretell(self, free, limit, allowed):
        """The queued starts of a dry run, taken off a copy of the queue: `(free, allowed)`."""
        state = self.queue_state()
        queue = state['queue']
        while queue and free > 0 and len(self.memory['starts']) < limit and allowed != 0:
            index = self.module.next_index(self.policy, state)
            entry = queue[index]
            owner = entry.get('owner')
            if (sum(1 for row in state['rows'] if row.get('owner') == owner)
                    >= self.policy['per_owner']):
                break
            del queue[index]
            state['rows'].append({'owner': owner, 'pid': os.getpid()})
            self.count_start()
            self.say(f"queued {owner} {entry.get('lane')}")
            free -= 1
            if allowed is not None:
                allowed -= 1
            self.foretold += 1
            if str(owner).startswith(self.junior.SEAT_OWNER.format(repository='')):
                self.foretold_seats += 1
            if (entry.get('args') or {}).get('detach') is not True:
                break
        return free, allowed

    # -- the sweep --

    def sweep(self, free, limit, allowed):
        """Start the sweep that is due: `(free, allowed, stop)`, where `stop` ends the pass's new
        starts."""
        if free <= 0 or len(self.memory['starts']) >= limit or allowed == 0:
            return free, allowed, False
        try:
            word = sweep_word(self.junior, self.module, self.module.snapshot(), self.memory,
                              self.clock())
        except self.junior.Failure:
            self.count('sweep-ledger-unread')
            return free, allowed, True
        if word is not None:
            # `sweep-later` would be on nearly every line, and `status` says when one is due
            if word != 'sweep-later':
                if self.dry:
                    print(f'skip sweep {word}')
                self.count(word)
            return free, allowed, False
        brief = None if self.dry else self.write_brief('sweep.md', 'sweep the board\n')
        self.memory['sweep'] = {'at': stamp(self.clock())}
        at = self.count_start()
        if self.dry:
            print('would sweep')
            self.started.append('would sweep')
        elif not self.begin(['start', self.checkout, brief, '--agent', self.junior.SWEEP_ROLE,
                             '--parent', 'none', '--detach'], at, 'sweep', ''):
            return free, allowed, True
        return free - 1, allowed if allowed is None else allowed - 1, False

    # -- the seats --

    def read(self, function, *args):
        """`function(*args)`, a read of GitHub, within `READ_SECONDS`; ReadFailed otherwise."""
        def alarm(_signum, _frame):
            raise ReadTimeout()

        former = signal.signal(signal.SIGALRM, alarm)
        try:
            try:
                try:
                    signal.setitimer(signal.ITIMER_REAL, READ_SECONDS)
                    return function(*args)
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
            except ReadTimeout:
                raise ReadFailed(f'no answer in {READ_SECONDS} s')
            except Exception as err:
                first = (str(err).splitlines() or [''])[0][:LINE_LIMIT]
                raise ReadFailed(first or type(err).__name__)
        finally:
            signal.signal(signal.SIGALRM, signal.SIG_DFL if former is None else former)

    def limited(self, free, limit, allowed):
        """The word that lets no seat start, or None."""
        if free < SEAT_SLOTS:
            return 'seat-slots'
        if len(self.memory['starts']) >= limit:
            return 'daily-limit'
        if allowed == 0:
            return f'credit-{self.word}'
        return None

    def drop(self, repository, reason):
        """Leave a repository out. A real pass only counts it: the list is long and the same at
        each pass."""
        if self.dry:
            print(f'skip {repository} {reason}')
        self.count(reason)

    def seated(self, state, repository):
        """Test 2: a live row or a queue entry has the repository's seat owner."""
        owner = self.junior.SEAT_OWNER.format(repository=repository)
        return (any(row.get('owner') == owner and self.module.is_alive(row.get('pid'))
                    for row in state['rows'])
                or any(entry.get('owner') == owner for entry in state['queue']))

    def seats(self, free, limit, allowed):
        """Seat an owner in each repository that qualifies; the word that ended the pass, or
        None."""
        try:
            return self.fill(free, limit, allowed)
        except ReadFailed as err:
            return f'github-failed {err}'

    def fill(self, free, limit, allowed):
        word = self.limited(free, limit, allowed)
        if word is not None:
            return word
        scripts = self.read(self.load_scripts)
        names = self.repositories(scripts.settings)
        if not names:
            return None
        for key in ('seats', 'checked'):
            self.memory[key] = {name: entry for name, entry in self.memory[key].items()
                                if name in names}
        leased = self.leased(scripts, names)
        probed = self.probe(scripts, names)
        trusted = []
        for repository in self.candidates(names, probed, leased):
            word = self.limited(free, limit, allowed)
            if word is not None:
                return word
            counts, activity = probed[repository]
            try:
                reference = self.work(scripts, repository, counts, trusted)
            except ReadFailed as err:
                # it rests and then sorts behind those never tried, so it cannot hold the rest
                self.memory['seats'][repository] = {'at': stamp(self.clock())}
                self.save()
                return f'github-failed {repository} {err}'
            if reference is None:
                self.memory['checked'][repository] = {'at': stamp(self.clock()),
                                                      'activity': activity}
                self.drop(repository, 'no-work')
                continue
            # the reads can take half a minute, and a start that finds no slot would stay queued
            state = self.module.snapshot()
            free = min(free, self.slots - self.live(state) - self.held(state))
            word = self.limited(free, limit, allowed)
            if word is not None:
                return word
            if self.seated(state, repository):
                self.drop(repository, 'seated')
                continue
            if not self.seat(repository, reference):
                return None
            free -= SEAT_SLOTS
            if allowed is not None:
                allowed -= 1
        return None

    def repositories(self, settings):
        """The repositories with a ledger, from `pass.json` while it is fresh. An empty answer is
        not kept, so it costs one pass and not an hour."""
        kept = self.memory['repositories']
        if (kept and self.clock() - parse_time(kept['at'])
                < datetime.timedelta(minutes=REPOSITORIES_MINUTES)):
            return kept['names']
        names = self.read(self.junior.ledger_repositories, settings['labels']['ledger'],
                          self.gh_read)
        for name in names:
            if not REPOSITORY_NAME.fullmatch(name):
                raise ReadFailed(f'not a repository name: {name!r}'[:LINE_LIMIT])
        if not names:
            return names
        self.memory['repositories'] = {'at': stamp(self.clock()), 'names': names}
        return names

    def leased(self, scripts, names):
        """Test 1: the names with a live row in the lease issue, which one read gives."""
        lease = scripts.settings['lease']
        _number, body = self.read(scripts.lease.find_issue, lease)
        rows = scripts.lease.parse_table(body)
        at = self.clock().strftime('%Y-%m-%dT%H:%MZ')
        return {name for name in names
                if name in rows and scripts.lease.live(rows[name], at, lease['ttl_minutes'])}

    def probe(self, scripts, names):
        ready = scripts.settings['labels']['ready']
        held = (scripts.ruling.LABEL, scripts.ruling.HOLD)
        found = {}
        try:
            for first in range(0, len(names), PROBE_SIZE):
                part = names[first:first + PROBE_SIZE]
                out = self.read(self.gh_read, 'api', 'graphql', '-f',
                                'query=' + probe_query(part, ready, held))
                found.update(parse_probe(out, part))
        except ReadFailed:
            # so that a renamed repository is not asked for again until the list says so
            self.memory['repositories'] = {}
            raise
        return found

    def candidates(self, names, probed, leased):
        """The names that may have work, one never tried first and the longest ago next."""
        state = self.module.snapshot()
        states = session_states(self.junior)
        with_lane = {found.get('seat_session') for found in states
                     if isinstance(found.get('seat_session'), str)}
        newest = {}
        for found in states:
            repository, ended = found.get('repository'), parse_time(found.get('ended'))
            if (found.get('agent') != self.junior.SEAT_ROLE or found.get('status') != 'ended'
                    or ended is None or not isinstance(repository, str)):
                continue
            if repository not in newest or ended > newest[repository][0]:
                newest[repository] = (ended, found)
        order = []
        for repository in names:
            counts, activity = probed[repository]
            tried = parse_time(self.memory['seats'].get(repository, {}).get('at'))
            seat = newest.get(repository)
            if self.seated(state, repository):
                self.drop(repository, 'seated')
            elif repository in leased:
                self.drop(repository, 'leased')
            elif self.resting(tried, seat, with_lane):
                self.drop(repository, 'resting')
            elif self.nothing_new(repository, activity):
                self.drop(repository, 'nothing-new')
            elif not any(counts):
                self.drop(repository, 'no-work')
            else:
                times = [at for at in (tried, seat and seat[0]) if at is not None]
                order.append((bool(times), max(times) if times else None, repository))
        return [repository for _tried, _at, repository in sorted(order)]

    def resting(self, tried, seat, with_lane):
        now = self.clock()
        if tried is not None and now - tried < datetime.timedelta(minutes=REST_MINUTES):
            return True
        if seat is None:
            return False
        ended, state = seat
        code = state.get('exit')
        idle = type(code) is not int or code != 0 or state.get('session') not in with_lane
        return now - ended < datetime.timedelta(
            minutes=IDLE_REST_MINUTES if idle else REST_MINUTES)

    def nothing_new(self, repository, activity):
        entry = self.memory['checked'].get(repository)
        if entry is None:
            return False
        age = self.clock() - parse_time(entry['at'])
        if age < datetime.timedelta(minutes=CHANGED_MINUTES):
            return True
        return (entry['activity'] == activity
                and age < datetime.timedelta(minutes=RECHECK_MINUTES))

    def work(self, scripts, repository, counts, trusted):
        """The reference that gives the repository work, or None. `trusted` keeps the trust that
        one pass reads once."""
        ready, held, pulls = counts
        settings = scripts.settings
        if ready > 0:
            issues = self.read(scripts.triage.issues, repository)
            numbers = sorted(issue['number'] for issue in
                             scripts.triage.ready(issues, settings['labels']))
            blocked = set()
            if numbers:
                blocked = {b for _a, b in self.read(scripts.deps.graph, repository)}
            for number in numbers:
                reference = f'{repository}#{number}'
                if reference in blocked or not self.read(
                        self.junior.github_clear, repository, number, self.gh_read):
                    continue
                if not trusted:
                    trusted.append(self.read(scripts.trust.load_trust, settings))
                item = self.read(scripts.trust.item, repository, number)
                reason = self.read(scripts.trust.acceptance, repository, item, trusted[0]).reason
                if reason in (scripts.trust.TRUSTED, scripts.trust.ACCEPTED):
                    return reference
        if held > 0 or pulls > 0:
            def asked():
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    scripts.ruling.asks(repository, settings)
                return out.getvalue()

            for line in self.read(asked).splitlines():
                words = line.split()
                if len(words) > 1 and words[1] in ('owner', 'review'):
                    return words[0]
        return None

    def write_brief(self, name, text):
        directory = os.path.join(folder(self.module), 'pass-briefs')
        os.makedirs(directory, mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)
        path = os.path.join(directory, name)
        fd, temporary = tempfile.mkstemp(dir=directory, prefix='.brief-', suffix='.tmp')
        try:
            os.chmod(fd, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        return path

    def seat(self, repository, reference):
        """Start one repository owner; True when it started."""
        self.memory['seats'][repository] = {'at': stamp(self.clock())}
        at = self.count_start()
        if self.dry:
            said = f'would seat {repository} ({reference})'
            print(said)
            self.started.append(said)
            return True
        brief = self.write_brief(repository.replace('/', '--') + '.md',
                                 SEAT_BRIEF.format(repository=repository))
        return self.begin(['start', self.checkout, brief, '--agent', self.junior.SEAT_ROLE,
                           '--repository', repository, '--parent', 'none', '--detach'], at,
                          'seat', repository)

    def begin(self, arguments, at, what, target):
        """Run one detached `start` that was counted at `at`; True when it answered with a
        session. `what` names it in the lines of the pass, and `target`, which may be empty, what
        it was for."""
        self.allow_interrupt()
        script = os.path.join(self.checkout, 'script', 'opencode_junior')
        code, out, err, timed_out = self.command([sys.executable, script, *arguments],
                                                 START_SECONDS, STOP_SECONDS)
        if timed_out:
            self.count(f'{what}-timeout', target)
            return False
        lines = out.split('\n')
        if code == 0:
            for line in lines:
                found = SESSION_LINE.fullmatch(line)
                if found:
                    said = f'{what} {found[1]} {target}'.rstrip()
                    print(said)
                    self.started.append(said)
                    return True
            for line in lines:
                if line.startswith(QUEUED_PREFIX):
                    self.count(f'{what}-queued',
                               f'{target} {line[len(QUEUED_PREFIX):]}'.strip())
                    return False
        else:
            self.uncount(at)
        message = (launcher_message(err) or '')[:LINE_LIMIT]
        self.count(f'{what}-failed', f'{target} {message}'.strip())
        return False


def run_pass(junior, module, checkout, dry=False, clock=utc_clock, gh_read=None, command=None,
             credit_state=None, scripts=None, spawn_command=spawn_command):
    """Carry out one pass over the checkout `checkout`; its exit code."""
    round_ = Round(junior, module, checkout, dry, clock, gh_read or junior.gh_read,
                   command or run_command, spawn_command,
                   credit_state or module.credit_state,
                   scripts or (lambda: seat_scripts(junior)))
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
    """Every case over a scratch state, cache and policy, with stand-ins for the reads of GitHub
    and for the commands that run `review_wait next`, `junior-start`, `withdraw`, `drain` and
    `start`, and a fixed clock; no network and no opencode. The stand-ins for `next` and `drain`
    change the scratch state as those commands do. Returns `(cases, failures)`."""
    import importlib.machinery
    import importlib.util
    import itertools
    import shlex
    import shutil
    import textwrap
    import time

    names = ('XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'OPENCODE_BIN',
             'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'AGENT_WORKFLOW_LEDGER')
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

    def policy_text(slots=4, limit=None, order='oldest-waiting-first'):
        text = (f'[host]\nslots = {slots}\nper_owner = 1\ndisk_floor_gb = 0\nreserve_usd = 1.0\n\n'
                f'[remediate]\nprune_command = ""\n\n[queue]\norder = "{order}"\n')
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

    ids = junior.load_agent_id()
    previous = 'ses_' + 'w' * 26

    def launch_row(session, minutes=0, agent_type='shepherd', harness='opencode', start=None):
        """A launch row of the agent ledger."""
        ids.append_row(ids.default_ledger(), {
            'row': 'launch', 'agent': ids.uuid7(), 'parent': None, 'harness': harness,
            'handle': session, 'model': None, 'agent_type': agent_type, 'host': 'h',
            'start': ago(minutes=minutes) if start is None else start, 'tool_use_id': None})

    @contextlib.contextmanager
    def scratch(answered=True, swept=10):
        """A fresh state, cache and policy; with `answered`, the provider answered just now. The
        previous sweep began `swept` minutes ago, so that none is due; None: none has run."""
        with tempfile.TemporaryDirectory() as home:
            os.environ['XDG_STATE_HOME'] = os.path.join(home, 'state')
            os.environ['XDG_CACHE_HOME'] = os.path.join(home, 'cache')
            os.environ['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = os.path.join(home, 'policy.toml')
            for name in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'OPENCODE_BIN',
                         'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'AGENT_WORKFLOW_LEDGER'):
                os.environ.pop(name, None)
            os.environ['OPENCODE_BIN'] = junior.STAND_IN
            set_policy()
            if swept is not None:
                launch_row(previous, swept)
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

    seat_session = 'ses_' + 's' * 26

    def seat_started(_argv):
        return 0, f'session {seat_session}\nstate /s\n', '', False

    def next_review(_argv):
        """What `review_wait next` does and prints, with a process that is this one."""
        began, dropped, waiting, reason = module.start_reviews(
            module.load_policy(announce=False), lambda _pull_request: os.getpid())
        lines = [f'event {name} review-dropped {cause}' for name, cause in dropped]
        lines += [f'event {name} review-started' for name in began]
        lines.append(f'reviews waiting {waiting}' + (f' ({reason})' if reason else ''))
        return 0, ''.join(line + '\n' for line in lines), '', False

    numbers = itertools.count()

    def drained(_argv):
        """What `drain` does and prints."""
        result = module.drain(module.load_policy(announce=False), module.default_state_path(),
                              lambda: f'ses_{next(numbers):026}', out=io.StringIO())
        if result.get('empty'):
            return 0, 'orchestrator: queue empty\n'
        if not result['started']:
            return 0, f"orchestrator: queued {result['position']} ({result['reason']})\n"
        return 0, f"session {result['session']}\nstate /s\n"

    class Commands:
        """The stand-ins for `command` and `spawn_command`: they record each argument list."""

        def __init__(self, answers=None):
            self.answers = answers or {}
            self.calls = []
            self.spawned = []
            # the calls of `stable_worktree`, apart, so that `calls` holds those of the launcher
            self.moves = []

        def __call__(self, argv, seconds, stop_seconds):
            if os.path.basename(argv[1]) == 'stable_worktree':
                self.moves.append(argv)
                said = {'move': f'already at {"0" * 40}\n',
                        'status': f'commit {"0" * 40} from=checkout behind=0\n'}[argv[2]]
                return self.answers.get((argv[2],), lambda _a: (0, said, '', False))(argv)
            self.calls.append(argv)
            default = {'junior-start': started, 'start': seat_started, 'next': next_review}.get(
                argv[2], lambda _a: (0, '', '', False))
            return self.answers.get((argv[2], *argv[3:4]), default)(argv)

        def spawn(self, argv, log, seconds):
            self.calls.append(argv)
            self.spawned.append((log, seconds))
            code, said = self.answers.get(('drain',), drained)(argv)
            with open(log, 'w', encoding='utf-8') as f:
                f.write(said)
            return code, said

        def made(self):
            return [(argv[2], *argv[3:4]) for argv in self.calls]

    class Allowance:
        """The stand-in for `gh_read`: it answers by its arguments, from the repositories of
        `world`."""

        def __init__(self, remaining=5000, fails=None, core=5000, world=None):
            self.remaining, self.core, self.fails, self.calls = remaining, core, fails, []
            self.world = world or World()

        def __call__(self, *args):
            self.calls.append(args)
            if self.fails is not None:
                raise junior.Failure(self.fails)
            if args[:2] == ('api', 'rate_limit'):
                return json.dumps({'resources': {'graphql': {'remaining': self.remaining},
                                                 'core': {'remaining': self.core}}})
            if args[:2] == ('search', 'issues'):
                return ''.join(name + '\n' for name in self.world.names())
            query = args[-1][len('query='):]
            if query == junior.TEST_FOUR_QUERY:
                words = dict(word.split('=', 1) for word in args if '=' in word[:8])
                name = f"{words['owner']}/{words['name']}"
                closers = self.world.repos[name]['closers'].get(int(words['number']), ())
                return json.dumps({'data': {'repository': {'issue': {
                    'blockedBy': {'nodes': []},
                    'closedByPullRequestsReferences': {
                        'nodes': [{'state': state} for state in closers]}}}}})
            return self.probe(query)

        def probe(self, query):
            if self.world.probe_fails:
                raise junior.Failure('probe refused')
            data = {}
            form = r'(r[0-9]+):repository\(owner:"([^"]*)",name:"([^"]*)"\)'
            for alias, owner, name in re.findall(form, query):
                repo = self.world.repos[f'{owner}/{name}']
                at = [] if repo['updated'] is None else [{'updatedAt': repo['updated']}]
                data[alias] = {'ready': {'totalCount': len(repo['ready'])},
                               'held': {'totalCount': repo['held']},
                               'open': {'totalCount': repo['open']},
                               'latestIssue': {'nodes': at}, 'latestPull': {'nodes': []}}
            return json.dumps({'data': data})

        def probes(self):
            return [call for call in self.calls
                    if call[:2] == ('api', 'graphql') and 'r0:' in call[-1]]

        def searches(self):
            return [call for call in self.calls if call[:2] == ('search', 'issues')]

    class World:
        """What GitHub holds: per repository, its ready issues, its blocked edges, the closing
        pull requests, the authors that are not accepted, the counts and the asks. The stand-ins
        for the repo-owner scripts answer from it; `lease.parse_table`, `lease.live`,
        `triage.ready` and the configuration are the real ones."""

        def __init__(self, *names):
            self.repos = {}
            self.leases = {}
            self.probe_fails = False
            self.hooks = {}
            self.graphs = []
            self.items = []
            for name in names:
                self.add(name)

        def add(self, name, **fields):
            repo = {'ready': [1], 'edges': [], 'closers': {}, 'untrusted': (), 'held': 0,
                    'open': 0, 'asks': [], 'updated': '2026-11-30T00:00:00Z'}
            repo.update(fields)
            self.repos[name] = repo
            return self

        def names(self):
            return sorted(self.repos)

        def find_issue(self, _lease):
            return 1, shipped.lease.render(self.leases)

        def issues(self, name):
            return [{'number': number, 'labels': [{'name': 'triaged'}], 'assignees': []}
                    for number in self.repos[name]['ready']]

        def graph(self, name):
            self.graphs.append(name)
            if name in self.hooks:
                self.hooks[name]()
            return self.repos[name]['edges']

        def item(self, name, number):
            self.items.append(f'{name}#{number}')
            return (name, number)

        def acceptance(self, name, item, _trust):
            refused = item[1] in self.repos[name]['untrusted']
            return types.SimpleNamespace(
                reason=shipped.trust.NO_ACCEPTANCE if refused else shipped.trust.ACCEPTED)

        def asks(self, name, _settings):
            for line in self.repos[name]['asks']:
                print(line)
            return 0

        def scripts(self):
            return types.SimpleNamespace(
                settings=shipped.settings,
                lease=types.SimpleNamespace(find_issue=self.find_issue,
                                            parse_table=shipped.lease.parse_table,
                                            live=shipped.lease.live),
                triage=types.SimpleNamespace(issues=self.issues, ready=shipped.triage.ready),
                deps=types.SimpleNamespace(graph=self.graph),
                trust=types.SimpleNamespace(
                    load_trust=lambda _settings: None, item=self.item,
                    acceptance=self.acceptance, TRUSTED=shipped.trust.TRUSTED,
                    ACCEPTED=shipped.trust.ACCEPTED),
                ruling=types.SimpleNamespace(asks=self.asks, LABEL=shipped.ruling.LABEL,
                                             HOLD=shipped.ruling.HOLD))

    class Result:
        def __init__(self, code, out, err, commands, gh):
            self.code, self.out, self.err = code, out, err
            self.commands, self.gh = commands, gh
            self.lines = out.strip().split('\n') if out.strip() else []
            self.line = self.lines[-1] if self.lines else ''
            self.parts = self.line.split(' \u00b7 ')

        def skips(self):
            return [line for line in self.lines if line.startswith('skip ')]

    os.environ.pop('REPO_OWNER_CONFIG', None)
    shipped = seat_scripts(junior)

    with tempfile.TemporaryDirectory() as checkouts:
        def git(*words):
            env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
            return subprocess.run(['git', *words], env=env, check=True, capture_output=True,
                                  text=True).stdout.strip()

        detached = os.path.join(checkouts, 'detached')
        branch = os.path.join(checkouts, 'branch')
        for tree in (detached, branch):
            git('init', '-q', '-b', 'main', tree)
            git('-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x')
        git('-C', detached, 'checkout', '-q', '--detach')
        script = os.path.join(detached, 'script', 'opencode_junior')

        def once(commands=None, gh=None, dry=False, at=now, checkout=detached, credit=None,
                 scripts=None):
            commands = Commands() if commands is None else commands
            gh = Allowance() if gh is None else gh
            scripts = scripts or gh.world.scripts

            def no_credit():
                raise AssertionError('the credit was read with no key set')

            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = run_pass(junior, module, checkout, dry=dry, clock=lambda: at, gh_read=gh,
                                command=commands, spawn_command=commands.spawn,
                                credit_state=credit or no_credit, scripts=scripts)
            return Result(code, out.getvalue(), err.getvalue(), commands, gh)

        def argv(verb, session):
            return [sys.executable, script, verb, session]

        def queued_entry(owner='p', lane='l', detach=True, minutes=1):
            return {'requested': ago(minutes=minutes), 'owner': owner, 'lane': lane,
                    'args': {'detach': detach}}

        def waiting_review(number, owner=None, **fields):
            entry = {'pull_request': f'o/r#{number}', 'owner': owner or f'p{number}',
                     'accepted': True, 'requested': ago(minutes=1), 'queued': ago(minutes=1),
                     'pid': None, 'held': None, 'timeout': 60, 'failures': 0}
            entry.update(fields)
            return entry

        try:
            with scratch():
                hand_off(a)
                r = once()
                expect('pass starts a hand-off',
                       (r.code, r.commands.calls, r.gh.calls, r.lines[0], r.line,
                        read('pass.log'), memory()['starts'],
                        [os.stat(os.path.join(folder(module), name)).st_mode & 0o777
                         for name in ('pass.lock', 'pass.json', 'pass.log')]),
                       (0, [argv('junior-start', a)],
                        [('api', 'rate_limit'),
                         ('search', 'issues', '--owner', 'nifeos', '--owner', 'partsfoundry',
                          '--label', 'repo-ledger', '--state', 'open', '--limit', '200',
                          '--json', 'repository', '--jq', '.[].repository.nameWithOwner')],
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
                state_with(queue=[queued_entry('o')])
                hand_off(a)
                r = once()
                expect('pass queue does not hold it', (r.commands.made(), 'queued 0' in r.parts),
                       ([('junior-start', a), ('drain',)], True))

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

            ends('pass nothing waits reads nothing', 'seat-slots', waits=False,
                 arrange=lambda: state_with(rows=3))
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
                        2, 3))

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
                       (second.commands.made(), second.parts[0].endswith('pass: started 0'),
                        'slots 2/4' in second.parts),
                       ([('junior-start', a), ('junior-start', b)], True, True))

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

            # -- the seats --

            def seats_of(result):
                """The repositories that `start` was run for, in order."""
                return [call[call.index('--repository') + 1]
                        for call in result.commands.calls if call[2] == 'start']

            def remember(**keys):
                os.makedirs(folder(module), exist_ok=True)
                kept = {'hand_offs': {}, 'starts': [], **keys}
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    json.dump(kept, f)

            def seat_ran(name, repository, minutes, code=0, lane=True):
                """An ended seat of `repository`, with a lane of its own when `lane`."""
                ran(name, minutes=minutes, code=code, agent='repo-owner', repository=repository)
                if lane:
                    ran(name + 'l', minutes=200, seat_session=sid(name))

            def row(owner, pid=None):
                return {'session': sid('7'), 'owner': owner, 'lane': 'l',
                        'pid': os.getpid() if pid is None else pid}

            def only_row(entry):
                module.save_state(module.default_state_path(),
                                  {'rows': [entry], 'queue': [], 'last_prune': None})

            def seat_owner(repository):
                return junior.SEAT_OWNER.format(repository=repository)

            def later(minutes):
                return now + datetime.timedelta(minutes=minutes)

            def brief_of(repository):
                return SEAT_BRIEF.format(repository=repository)

            def brief_file(repository):
                return os.path.join(folder(module), 'pass-briefs',
                                    repository.replace('/', '--') + '.md')

            def mode(path):
                try:
                    return os.stat(path).st_mode & 0o777
                except FileNotFoundError:
                    return None

            def contents(path):
                try:
                    with open(path, encoding='utf-8') as f:
                        return f.read()
                except FileNotFoundError:
                    return None

            one = ['o/r']
            three = ['o/a', 'o/b', 'o/c']

            with scratch():
                r = once(gh=Allowance(world=World(*one)))
                path = brief_file('o/r')
                expect('pass seats a launchable repository',
                       (r.commands.calls, contents(path), mode(path),
                        mode(os.path.dirname(path)), r.lines, read('pass.log'),
                        memory()['starts'], memory()['seats']),
                       ([[sys.executable, script, 'start', detached, path, '--agent',
                          'repo-owner', '--repository', 'o/r', '--parent', 'none', '--detach']],
                        brief_of('o/r'), 0o600, 0o700,
                        [f'seat {seat_session} o/r', r.line], r.line + '\n', [stamp(now)],
                        {'o/r': {'at': stamp(now)}}))
                expect('pass seats a launchable repository',
                       r.line,
                       f'{stamp(now)} pass: started 1 \u00b7 slots 0/4 \u00b7 queued 0 \u00b7 '
                       f'starting 0 \u00b7 credit answers \u00b7 seat {seat_session} o/r')

            skill = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills',
                                 'queue', 'SKILL.md')
            fenced = re.findall(r'^```\n(Take the seat for.*?\n)```$', contents(skill),
                                re.MULTILINE | re.DOTALL)
            expect('pass brief is the skill\'s',
                   [block.replace('<owner>/<repo>', '{repository}') for block in fenced],
                   [SEAT_BRIEF])

            with scratch():
                set_policy(slots=16)
                remember(seats={'o/b': {'at': ago(hours=3)}})
                seat_ran('1', 'o/a', minutes=300)
                r = once(gh=Allowance(world=World(*three)))
                expect('pass seats every qualifying repository', seats_of(r),
                       ['o/c', 'o/a', 'o/b'])

            with scratch():
                set_policy(slots=5)
                r = once(gh=Allowance(world=World('o/a', 'o/b', 'o/c', 'o/d')))
                expect('pass keeps a slot for each seat', (seats_of(r), r.parts[-1]),
                       (['o/a', 'o/b'], 'seat-slots'))

            queued = [queued_entry('o')] * 2
            with scratch():
                set_policy(slots=5)
                state_with(queue=queued)
                r = once(gh=Allowance(world=World(*three)))
                expect('pass queue takes slots',
                       (seats_of(r), r.parts[-1], [call[2] for call in r.commands.calls]),
                       (['o/a'], 'seat-slots', ['drain', 'drain', 'start']))
            with scratch():
                set_policy(slots=5)
                state_with(queue=queued)
                world = World(*three)
                world.hooks['o/a'] = state_with
                r = once(gh=Allowance(world=world))
                expect('pass queue takes slots',
                       (seats_of(r), [call[2] for call in r.commands.calls]),
                       (['o/a'], ['drain', 'drain', 'start']))

            waiting = [waiting_review(number) for number in (1, 2)]
            with scratch():
                set_policy(slots=5)
                state_with(reviews=waiting)
                r = once(gh=Allowance(world=World(*three)))
                expect('pass waiting reviews take slots', (seats_of(r), r.parts[-1]),
                       (['o/a'], 'seat-slots'))
            with scratch():
                set_policy(slots=5)
                world = World(*three)
                world.hooks['o/a'] = lambda: state_with(reviews=waiting)
                r = once(gh=Allowance(world=world))
                expect('pass waiting reviews take slots', seats_of(r), ['o/a'])
            with scratch():
                state_with(rows=2, reviews=waiting[:1])
                gh = Allowance(world=World(*one))
                r = once(gh=gh)
                expect('pass waiting reviews take slots', (gh.calls, r.parts[-1]),
                       ([('api', 'rate_limit')], 'seat-slots'))

            with scratch():
                hand_off(a)
                r = once(gh=Allowance(world=World(*one)))
                expect('pass hand-offs before seats',
                       [call[2] for call in r.commands.calls], ['junior-start', 'start'])

            with scratch():
                state_with(rows=3)
                hand_off(a)
                gh = Allowance(world=World(*one))
                r = once(gh=gh)
                expect('pass hand-off takes the last slot',
                       (r.commands.made(), len(gh.searches()), r.parts[-1]),
                       ([('junior-start', a)], 0, 'seat-slots'))

            with scratch():
                hand_off(a)
                gh = Allowance(world=World(*one))
                r = once(Commands({('junior-start', a): refuse('disk below floor')}), gh)
                expect('pass stopped hand-off seats nobody',
                       (r.commands.made(), len(gh.searches())), ([('junior-start', a)], 0))

            with scratch(answered=False):
                hand_off(a)
                r = once(gh=Allowance(world=World(*one)))
                first = (r.commands.made(), r.parts[-1])
            with scratch(answered=False):
                r = once(gh=Allowance(world=World(*three)))
                expect('pass credit unproven starts one in all',
                       (first, seats_of(r), r.parts[-1]),
                       (([('junior-start', a)], 'credit-unproven'), ['o/a'], 'credit-unproven'))

            with scratch():
                set_policy(limit=1)
                gh = Allowance(world=World(*three))
                r = once(gh=gh)
                again = once(gh=gh, at=later(1))
                expect('pass daily limit counts seats',
                       (seats_of(r), r.parts[-1], seats_of(again), again.parts[-1]),
                       (['o/a'], 'daily-limit', [], 'daily-limit'))

            def one_repository(label, want, arrange=lambda world: None, **fields):
                """One repository after `arrange`: the seats of a dry run and of a real one."""
                with scratch():
                    world = World().add('o/r', **fields)
                    arrange(world)
                    r = once(gh=Allowance(world=world), dry=True)
                    real_pass = once(gh=Allowance(world=world))
                    expect(label, (r.skips(), seats_of(real_pass)),
                           ([], one) if want is None else ([f'skip o/r {want}'], []))
                    return real_pass

            def lease(at):
                return lambda world: world.leases.update(
                    {'o/r': {'owner': 'x', 'since': at, 'heartbeat': at}})

            one_repository('pass test 1 leased', 'leased', lease('2026-12-01T11:00Z'))
            one_repository('pass test 1 stale lease seats', None, lease('2026-12-01T07:00Z'))
            gone = subprocess.Popen([sys.executable, '-c', ''])
            gone.wait()
            one_repository('pass test 2 row', 'seated',
                           lambda _world: only_row(row(seat_owner('o/r'))))
            one_repository('pass test 2 dead row seats', None,
                           lambda _world: only_row(row(seat_owner('o/r'), gone.pid)))
            r = one_repository('pass test 2 queued', 'seated', lambda _world: state_with(
                queue=[queued_entry(seat_owner('o/r'))]))
            expect('pass test 2 queued', r.commands.made(), [('drain',)])

            def refuses(label, **fields):
                with scratch():
                    world = World().add('o/r', **fields)
                    r = once(gh=Allowance(world=world))
                    expect(label, (seats_of(r), memory()['checked']),
                           ([], {'o/r': {'at': stamp(now),
                                         'activity': '2026-11-30T00:00:00Z -'}}))

            refuses('pass test 4 blocked edge', edges=[('o/x#9', 'o/r#1')])
            refuses('pass test 4 open closer', closers={1: ['OPEN']})
            refuses('pass test 4 untrusted author', untrusted=(1,))
            with scratch():
                world = World().add('o/r', ready=[2, 1], edges=[('o/x#9', 'o/r#1')])
                dry = once(gh=Allowance(world=world), dry=True)
                r = once(gh=Allowance(world=world))
                expect('pass test 4 second issue passes',
                       (dry.lines[0], seats_of(r), world.items),
                       ('would seat o/r (o/r#2)', one, ['o/r#2', 'o/r#2']))

            for label, asks, seated in (
                    ('pass ask owner seats', ['o/r#4 owner https://x'], one),
                    ('pass ask owner seats', ['o/r#4 owner no-ask'], one),
                    ('pass ask review seats', ['o/r#4 review https://x'], one),
                    ('pass ask architect does not seat', ['o/r#4 architect https://x'], [])):
                for counts in ({'held': 1}, {'open': 1}):
                    with scratch():
                        world = World().add('o/r', ready=[], asks=asks, **counts)
                        dry = once(gh=Allowance(world=world), dry=True)
                        r = once(gh=Allowance(world=world))
                        expect(label, (dry.lines[0], seats_of(r)),
                               ('would seat o/r (o/r#4)' if seated else 'skip o/r no-work',
                                seated))

            def rests(label, limit, arrange):
                """A repository after `arrange`, one minute before its rest ends and at it."""
                got = []
                for minutes in (limit - 1, limit):
                    with scratch():
                        arrange(minutes)
                        r = once(gh=Allowance(world=World(*one)))
                        got.append((seats_of(r), 'resting 1' in r.parts))
                expect(label, got, [([], True), (one, False)])

            rests('pass rests after a seat', REST_MINUTES,
                  lambda minutes: remember(seats={'o/r': {'at': ago(minutes=minutes)}}))
            rests('pass rests after a seat', REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes))
            rests('pass rests longer after an idle seat', IDLE_REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes, lane=False))
            rests('pass rests longer after a failed seat', IDLE_REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes, code=1))
            rests('pass rests longer after a failed seat', IDLE_REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes, code='timeout'))
            with scratch():
                gh = Allowance(world=World(*one))
                failing = Commands({('start', detached): refuse('nope')})
                once(failing, gh)
                once(failing, gh, at=later(REST_MINUTES - 1))
                early = len(failing.calls)
                once(failing, gh, at=later(REST_MINUTES))
                expect('pass rests after a failed start', (early, len(failing.calls)), (1, 2))

            def quiet(**fields):
                """A repository whose one ready issue is blocked: the full check finds none."""
                return World().add('o/r', edges=[('o/x#9', 'o/r#1')], **fields)

            def checks(label, limit, changed):
                with scratch():
                    world = quiet()
                    once(gh=Allowance(world=world))
                    if changed:
                        world.repos['o/r']['updated'] = '2026-12-01T12:01:00Z'
                    early = once(gh=Allowance(world=world), at=later(limit - 1))
                    before = len(world.graphs)
                    once(gh=Allowance(world=world), at=later(limit))
                    expect(label, ('nothing-new 1' in early.parts, before, len(world.graphs)),
                           (True, 1, 2))

            checks('pass nothing new', RECHECK_MINUTES, changed=False)
            checks('pass changed is checked again', CHANGED_MINUTES, changed=True)

            with scratch():
                gh = Allowance(world=quiet())
                counts = []
                for minutes in (0, REPOSITORIES_MINUTES - 1, REPOSITORIES_MINUTES):
                    once(gh=gh, at=later(minutes))
                    counts.append(len(gh.searches()))
                expect('pass repositories kept an hour', counts, [1, 1, 2])

            with scratch():
                old = {'repositories': {'at': ago(minutes=REPOSITORIES_MINUTES + 1),
                                        'names': ['o/r']},
                       'seats': {'o/r': {'at': ago(hours=3)}},
                       'checked': {'o/r': {'at': ago(hours=2), 'activity': '-'}}}
                remember(**old)
                empty = once(gh=Allowance(world=World()))
                kept = {key: memory()[key] for key in old}
                gh = Allowance(world=World(*one))
                r = once(gh=gh, at=later(1))
                expect('pass empty list is not kept',
                       (seats_of(empty), kept, len(gh.searches()), seats_of(r)),
                       ([], old, 1, one))

            def add_row(session, owner, pid=None):
                state = module.snapshot()
                state['rows'].append(dict(row(owner, pid), session=session))
                module.save_state(module.default_state_path(), state)

            def seated_and_running(argv):
                """`start` for a seat that runs on: it adds the seat's row, and no lane."""
                repository = argv[argv.index('--repository') + 1]
                session = 'ses_' + repository[-1] * 26
                add_row(session, seat_owner(repository))
                return 0, f'session {session}\n', '', False

            with scratch():
                set_policy(slots=6)
                gh = Allowance(world=World(*(f'o/{letter}' for letter in 'abcdefghij')))
                commands = Commands({('start', detached): seated_and_running})
                for number in range(5):
                    r = once(commands, gh, at=later(number))
                expect('pass seat without a lane keeps a slot',
                       (seats_of(r), r.parts[-1]), (['o/a', 'o/b', 'o/c'], 'seat-slots'))

            def beside_a_seat(lane_of=None, pid=None, unread=False):
                """A seat and one lane run: the seats of the next pass. Two slots are left beside
                the live rows, so it seats one unless one slot is kept for the seat's lane."""
                with scratch():
                    # a dead lane row takes no slot itself
                    set_policy(slots=4 if pid is None else 3)
                    add_row(sid('1'), seat_owner('o/x'))
                    add_row(sid('2'), 'opencode@h/x', pid)
                    ran('2', status='running', ended=None, summary=None, exit=None,
                        seat_session=lane_of)
                    if unread:
                        with open(junior.session_path(sid('2'), '.json'), 'w',
                                  encoding='utf-8') as f:
                            f.write('{')
                        os.utime(junior.session_path(sid('2'), '.json'), (0, 0))
                    return seats_of(once(gh=Allowance(world=World(*one))))

            expect('pass seat without a lane keeps a slot', beside_a_seat(lane_of=sid('1')), one)
            expect('pass seat without a lane keeps a slot',
                   [beside_a_seat(lane_of=sid('1'), pid=gone.pid),
                    beside_a_seat(lane_of=sid('3')),
                    beside_a_seat(lane_of=sid('1'), unread=True)], [[], [], []])
            with scratch():
                set_policy(slots=2)
                add_row(sid('1'), seat_owner('o/x'), gone.pid)
                expect('pass seat without a lane keeps a slot',
                       seats_of(once(gh=Allowance(world=World(*one)))), one)

            with scratch():
                world = quiet()
                world.probe_fails = True
                gh = Allowance(world=world)
                remember(repositories={'at': ago(minutes=1), 'names': ['o/r']})
                r = once(gh=gh)
                kept, before = memory()['repositories'], len(gh.searches())
                once(gh=gh, at=later(1))
                expect('pass probe failed reads the list again',
                       (r.parts[-1], kept, before, len(gh.searches())),
                       ('github-failed probe refused', {}, 0, 1))

            with scratch():
                gh = Allowance(world=World('o/r"x'))
                r = once(gh=gh)
                expect('pass odd repository name refused',
                       (r.commands.calls, gh.probes(), r.parts[-1].startswith(
                           'github-failed not a repository name')), ([], [], True))

            with scratch():
                world = World()
                for number in range(PROBE_SIZE + 1):
                    world.add(f'o/r{number:02}', ready=[])
                gh = Allowance(world=world)
                r = once(gh=gh)
                expect('pass probe in two parts',
                       ([call[-1].count(':repository(') for call in gh.probes()],
                        f'no-work {PROBE_SIZE + 1}' in r.parts),
                       ([PROBE_SIZE, 1], True))

            def failing_graph():
                raise ValueError('graph broke\nand more')

            with scratch():
                set_policy(slots=16)
                world = World(*three)
                world.hooks['o/b'] = failing_graph
                r = once(gh=Allowance(world=world))
                expect('pass github failed keeps earlier seats',
                       (seats_of(r), r.parts[-1], len(memory()['starts']),
                        f'seat {seat_session} o/a' in r.parts),
                       (['o/a'], 'github-failed o/b graph broke', 1, True))

            with scratch():
                world = World('o/a', 'o/b')
                world.hooks['o/a'] = failing_graph
                gh = Allowance(world=world)
                first = once(gh=gh)
                kept = memory()['seats']
                second = once(gh=gh, at=later(5))
                expect('pass unreadable repository does not hold the rest',
                       (seats_of(first), kept, seats_of(second)),
                       ([], {'o/a': {'at': stamp(now)}}, ['o/b']))

            def hang():
                try:
                    time.sleep(5)
                except Exception:
                    pass

            def former(_signum, _frame):
                pass

            with scratch():
                world = World(*one)
                world.hooks['o/r'] = hang
                before = signal.signal(signal.SIGALRM, former)
                seconds = READ_SECONDS
                globals()['READ_SECONDS'] = 0.2
                try:
                    r = once(gh=Allowance(world=world))
                    after = (signal.getsignal(signal.SIGALRM),
                             signal.getitimer(signal.ITIMER_REAL))
                finally:
                    globals()['READ_SECONDS'] = seconds
                    signal.signal(signal.SIGALRM, before)
                expect('pass github hangs', (seats_of(r), r.parts[-1], after),
                       ([], 'github-failed o/r no answer in 0.2 s', (former, (0.0, 0.0))))

            with scratch():
                world = World(*one)
                world.hooks['o/r'] = lambda: state_with(rows=3)
                r = once(gh=Allowance(world=world))
                expect('pass slots filled during the reads',
                       (r.commands.calls, r.parts[-1]), ([], 'seat-slots'))

            with scratch():
                world = World('o/a', 'o/b')
                world.hooks['o/a'] = lambda: only_row(row(seat_owner('o/a')))
                r = once(gh=Allowance(world=world))
                expect('pass seated during the reads', (seats_of(r), 'seated 1' in r.parts),
                       (['o/b'], True))

            with scratch():
                gh = Allowance(core=GITHUB_FLOOR - 1, world=World(*one))
                r = once(gh=gh)
                expect('pass rest allowance low',
                       (r.commands.calls, r.parts[-1], len(gh.searches())), ([], 'github-low', 0))

            def answering(answer):
                """Two repositories qualify and each `start` gets `answer`."""
                set_policy(slots=16)
                return (Commands({('start', detached): answer}),
                        Allowance(world=World('o/a', 'o/b')))

            with scratch():
                said = 'orchestrator: queued 1 (slots full 16/16)\n'
                commands, gh = answering(lambda _argv: (0, said, '', False))
                r = once(commands, gh)
                expect('pass seat queued stops',
                       (seats_of(r), 'seat-queued 1 (o/a 1 (slots full 16/16))' in r.parts,
                        len(memory()['starts']), sorted(memory()['seats'])),
                       (['o/a'], True, 1, ['o/a']))
                expect('pass queued brief survives', contents(r.commands.calls[0][4]),
                       brief_of('o/a'))

            with scratch():
                commands, gh = answering(refuse('nope'))
                r = once(commands, gh)
                failed = (seats_of(r), 'seat-failed 1 (o/a nope)' in r.parts,
                          len(memory()['starts']), sorted(memory()['seats']))
            with scratch():
                commands, gh = answering(lambda _argv: (0, 'something else\n', '', False))
                r = once(commands, gh)
                expect('pass seat failed stops',
                       (failed, seats_of(r), 'seat-failed 1 (o/a)' in r.parts,
                        len(memory()['starts'])),
                       ((['o/a'], True, 0, ['o/a']), ['o/a'], True, 1))

            with scratch():
                commands, gh = answering(lambda _argv: (-2, '', '', True))
                r = once(commands, gh)
                expect('pass seat time limit',
                       (seats_of(r), 'seat-timeout 1 (o/a)' in r.parts, len(memory()['starts']),
                        sorted(memory()['seats'])),
                       (['o/a'], True, 1, ['o/a']))

            with scratch():
                remember(starts=[ago(hours=1)])
                r = once(gh=Allowance(world=World(*one)))
                expect('pass part 1 memory still reads',
                       (r.code, seats_of(r), sorted(memory()), len(memory()['starts'])),
                       (0, one, ['checked', 'hand_offs', 'repositories', 'seats', 'starts',
                                 'sweep'], 2))

            got = []
            damaged = ({'repositories': []}, {'repositories': {'at': 'x', 'names': []}},
                       {'repositories': {'at': ago(minutes=1), 'names': [1]}},
                       {'seats': []}, {'seats': {'o/r': {}}},
                       {'checked': {'o/r': {'at': ago(minutes=1)}}},
                       {'checked': {'o/r': {'at': 'x', 'activity': ''}}})
            for keys in damaged:
                with scratch():
                    remember(**keys)
                    r = once(gh=Allowance(world=World(*one)))
                    got.append((r.code, r.commands.calls,
                                'cannot parse: not the record of a pass' in r.err))
            expect('pass damaged seats memory refuses', got, [(1, [], True)] * len(damaged))

            with scratch():
                remember(seats={'o/gone': {'at': ago(hours=5)}})
                state_with()
                module.snapshot()
                world = World(*one)
                world.add('o/s', ready=[])
                gh = Allowance(world=world)

                def tree():
                    found = {}
                    for directory, _directories, files_in in os.walk(folder(module)):
                        for name in files_in:
                            with open(os.path.join(directory, name), 'rb') as f:
                                found[os.path.relpath(os.path.join(directory, name),
                                                      folder(module))] = f.read()
                    return found

                before = tree()
                r = once(gh=gh, dry=True)
                expect('pass dry run seats write nothing',
                       (tree() == before, os.path.exists(os.path.dirname(brief_file('o/r'))),
                        r.commands.calls, r.lines[:-1], 'would seat o/r (o/r#1)' in r.parts),
                       (True, False, [], ['skip o/s no-work', 'would seat o/r (o/r#1)'], True))

            # -- the order of the starts --

            def kinds(result):
                return [call[2] for call in result.commands.calls]

            def would_seat(result):
                return [line.split()[2] for line in result.lines
                        if line.startswith('would seat ')]

            def refused_answer():
                ran('8', minutes=5, code=1,
                    summary=f'session {sid("8")}\nexit 1\nerror APIError: x\n')

            with scratch():
                set_policy(slots=6)
                state_with(reviews=[waiting_review(1)],
                           queue=[queued_entry(seat_owner('o/x'))])
                hand_off(a)
                r = once(gh=Allowance(world=World(*one)))
                log = os.path.join(folder(module), f'drain-{os.getpid()}-1.log')
                said = [re.sub(r'^queued ses_[0-9]{26} ', 'queued ', line)
                        for line in r.lines[:-1]]
                expect('pass order',
                       (kinds(r), said, r.commands.calls[0], r.commands.calls[2],
                        r.commands.spawned, os.path.exists(log)),
                       (['next', 'junior-start', 'drain', 'start'],
                        ['review o/r#1', f'junior {a} o/r#3', 'queued l',
                         f'seat {seat_session} o/r'],
                        [sys.executable, os.path.join(detached, 'script', 'review_wait'), 'next'],
                        [sys.executable, script, 'drain'], [(log, START_SECONDS)], False))

            with scratch():
                state_with(rows=4, queue=[queued_entry(seat_owner('o/r'))])
                first = once()
                state = module.snapshot()
                state['rows'].pop()
                module.save_state(module.default_state_path(), state)
                second = once()
                state = module.snapshot()
                expect('pass queued seat starts when a run ends',
                       (first.commands.calls, first.parts[-1], second.commands.made(),
                        state['rows'][-1]['owner'], state['queue']),
                       ([], 'slots-full', [('drain',)], seat_owner('o/r'), []))

            with scratch():
                state_with(rows=3, reviews=[waiting_review(1)], queue=[queued_entry()])
                hand_off(a)
                expect('pass one slot goes to the review', once().commands.made(), [('next',)])
            with scratch():
                state_with(rows=3, queue=[queued_entry()])
                hand_off(a)
                expect('pass hand-off before a queued start', once().commands.made(),
                       [('junior-start', a)])

            def both_runs(slots, repositories, **state):
                """A dry run and a real pass over one state."""
                with scratch():
                    set_policy(slots=slots)
                    state_with(**state)
                    dry = once(gh=Allowance(world=World(*repositories)), dry=True)
                    return dry, once(gh=Allowance(world=World(*repositories)))

            dry, r = both_runs(5, three, queue=[queued_entry('p1'), queued_entry('p2')])
            expect('pass started work is subtracted once',
                   (would_seat(dry), kinds(r)), (['o/a'], ['drain', 'drain', 'start']))
            dry, r = both_runs(4, one, reviews=[waiting_review(1), waiting_review(2)])
            expect('pass started work is subtracted once',
                   (would_seat(dry), kinds(r), r.lines[:2]),
                   (one, ['next', 'start'], ['review o/r#1', 'review o/r#2']))

            for slots, seated in ((4, one), (3, [])):
                dry, r = both_runs(slots, one, queue=[queued_entry(seat_owner('o/x'))])
                expect('pass queued seat keeps a slot for its lane',
                       (would_seat(dry), 'seat-slots' in dry.parts, seats_of(r),
                        'seat-slots' in r.parts, kinds(r)[0]),
                       (seated, not seated, seated, not seated, 'drain'))

            with scratch():
                set_policy(slots=2)
                state_with(reviews=[waiting_review(1, failures=1, failed_at=module.utc_now())])
                r = once(gh=Allowance(world=World(*one)))
                expect('pass resting review holds no slot', (kinds(r), seats_of(r)),
                       (['start'], one))

            with scratch():
                refused_answer()
                state_with(reviews=[waiting_review(1)])
                hand_off(a)
                r = once()
                expect('pass reviews ignore the credit word',
                       (r.commands.made(), r.skips(), r.parts[-1]),
                       ([('next',)], [f'skip {a} credit-refused'], 'credit-refused'))

            with scratch():
                state_with(reviews=[waiting_review(1)])
                r = once(gh=Allowance(remaining=GITHUB_FLOOR - 1))
                expect('pass github low starts no review', (r.commands.calls, r.parts[-1]),
                       ([], 'github-low'))

            with scratch():
                set_policy(limit=1)
                state_with(reviews=waiting)
                r = once()
                expect('pass daily limit starts no review',
                       (r.commands.calls, r.parts[-1], memory()['starts']),
                       ([], 'daily-limit', []))

            got = []
            for owners in (('p1', 'p2'), ('p1', 'p1')):
                with scratch():
                    state_with(reviews=[waiting_review(number, owner)
                                        for number, owner in enumerate(owners, 1)])
                    once()
                    got.append(memory()['starts'])
            expect('pass reviews count as starts', got, [[stamp(now)] * 2, [stamp(now)]])

            with scratch():
                set_policy(slots=3)
                state_with(reviews=waiting)
                hand_off(a)
                r = once(Commands({('next',): lambda _argv: (-2, '', '', True)}))
                expect('pass review time limit',
                       (r.commands.made(), 'review-timeout 1' in r.parts, len(memory()['starts'])),
                       ([('next',), ('junior-start', a)], True, 3))

            for out, err, said in (
                    ('', 'x\nreview_wait: the fleet is paused since x\n',
                     'review_wait: the fleet is paused since x'),
                    ('reviews waiting 1 (spawn failed: x)\n', '',
                     'reviews waiting 1 (spawn failed: x)')):
                with scratch():
                    state_with(reviews=[waiting_review(1)])
                    hand_off(a)
                    r = once(Commands({('next',): lambda _argv: (2, out, err, False)}))
                    expect('pass review next failed goes on',
                           (r.commands.made(), f'review-failed 1 ({said})' in r.parts,
                            len(memory()['starts'])),
                           ([('next',), ('junior-start', a)], True, 1))

            with scratch():
                state_with(reviews=[waiting_review(1)])
                said = 'event o/r#1 review-dropped merged\nreviews waiting 0\n'
                r = once(Commands({('next',): lambda _argv: (0, said, '', False)}))
                expect('pass review dropped is logged',
                       ('review-dropped 1 (o/r#1 merged)' in r.parts, memory()['starts']),
                       (True, []))

            two_entries = [queued_entry('p1', 'm'), queued_entry('p2', 'n')]

            with scratch():
                state_with(queue=two_entries)
                r = once()
                expect('pass two queued starts',
                       (kinds(r), [line.split()[-1] for line in r.lines[:-1]],
                        len(memory()['starts']), module.snapshot()['queue']),
                       (['drain', 'drain'], ['m', 'n'], 2, []))

            with scratch():
                state_with(rows=1, queue=[queued_entry('o'), queued_entry('p2')])
                r = once()
                expect('pass queue blocked by a capped owner',
                       (kinds(r), 'queue-waits 1 (per_owner cap 1/1 for o)' in r.parts,
                        memory()['starts'], len(module.snapshot()['queue'])),
                       (['drain'], True, [], 2))

            for code, said, part, counted in (
                    (1, 'opencode_junior: bad brief\n', 'queue-failed 1 (p1 m bad brief)', 1),
                    (0, 'something else\n', 'queue-failed 1 (p1 m)', 2)):
                with scratch():
                    state_with(queue=two_entries)
                    r = once(Commands({('drain',): lambda _argv: (code, said)}),
                             Allowance(world=World(*one)))
                    expect('pass queue failed ends the queue and not the seats',
                           (kinds(r), part in r.parts, len(memory()['starts'])),
                           (['drain', 'start'], True, counted))

            for code, reason, message in (
                    (1, 'host-refused', 'disk below floor'),
                    (1, 'host-refused', 'remaining credit 0.50 USD is under reserve 1.00 USD'),
                    (2, 'paused', 'the fleet is paused since x; a person runs '
                                  'script/orchestrator start')):
                with scratch():
                    state_with(queue=two_entries)
                    said = f'opencode_junior: {message}\n'
                    r = once(Commands({('drain',): lambda _argv: (code, said)}),
                             Allowance(world=World(*one)))
                    expect('pass queue refused by the host seats nobody',
                           (kinds(r), f'{reason} 1 ({message})' in r.parts, memory()['starts'],
                            memory()['seats']),
                           (['drain'], True, [], {}))

            def still_running(*entries):
                """A pass whose first `drain` outlives its limit."""
                state_with(queue=list(entries))
                commands = Commands({('drain',): lambda _argv: (None, '')})
                return once(commands), os.path.join(folder(module), f'drain-{os.getpid()}-1.log')

            with scratch():
                r, log = still_running(*two_entries)
                expect('pass queue time limit',
                       (kinds(r), f'queue-timeout 1 ({log})' in r.parts, r.commands.spawned,
                        len(memory()['starts']), os.path.exists(log)),
                       (['drain'], True, [(log, START_SECONDS)], 1, True))

            with scratch():
                r, log = still_running(queued_entry('p1', 'm', detach=False),
                                       queued_entry('p2', 'n', detach=False))
                expect('pass queued foreground is not waited for',
                       (kinds(r), 'queued foreground m' in r.parts,
                        f'queue-foreground 1 ({log})' in r.parts, r.commands.spawned,
                        len(memory()['starts'])),
                       (['drain'], True, True, [(log, 30)], 1))

            with scratch():
                state_with(rows=1, queue=[queued_entry('o', detach=False)])
                r = once()
                expect('pass queued foreground refused is not counted',
                       ('queue-waits 1 (per_owner cap 1/1 for o)' in r.parts, memory()['starts']),
                       (True, []))

            with scratch() as home:
                state_with(queue=[queued_entry()])
                tools = os.path.join(home, 'tools')
                os.makedirs(tools)
                os.symlink(shutil.which('git'), os.path.join(tools, 'git'))
                former_environment = {name: os.environ.get(name) for name in ('PATH', 'HOME')}
                del os.environ['OPENCODE_BIN']
                os.environ['PATH'], os.environ['HOME'] = tools, home
                try:
                    r = once()
                finally:
                    os.environ.update(former_environment)
                expect('pass queue keeps its entries without opencode',
                       (r.commands.calls, r.parts[-1], memory()['starts'],
                        len(module.snapshot()['queue'])),
                       ([], 'host-refused 1 (opencode not found)', [], 1))

            with scratch():
                state_with(queue=[queued_entry()])
                hand_off(a)
                behind = refuse(f'not admitted (queued behind deadline {ago(hours=1)}); the '
                                'hand-off waits')
                r = once(Commands({('junior-start', a): behind}),
                         Allowance(world=World(*one)))
                expect('pass behind queue drains', r.commands.made(),
                       [('junior-start', a), ('drain',)])

            with scratch():
                set_policy(order='earliest-deadline-first')
                state_with(queue=[queued_entry('p', minutes=5),
                                  queued_entry('q', detach=False)])
                state = module.snapshot()
                state['rows'].append(row('p', gone.pid))
                module.save_state(module.default_state_path(), state)
                r = once()
                expect('pass queue index ignores a dead row',
                       [seconds for _log, seconds in r.commands.spawned], [START_SECONDS, 30])

            with scratch() as home:
                marker = os.path.join(home, 'pid')
                log = os.path.join(home, 'drain.log')
                child = ('import os, sys, time\nprint("up", flush=True)\n'
                         'with open(sys.argv[1], "w") as f:\n    f.write(str(os.getpid()))\n'
                         'time.sleep(60)\n')
                code, said = spawn_command([sys.executable, '-c', child, marker], log, 1)
                pid = int(contents(marker) or 0)
                alive = False
                with contextlib.suppress(ChildProcessError):
                    alive = pid > 0 and os.waitpid(pid, os.WNOHANG) == (0, 0)
                    if alive:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                quick = ('import sys\nprint("out", flush=True)\nprint("err", file=sys.stderr)\n'
                         'sys.exit(3)\n')
                ended = spawn_command([sys.executable, '-c', quick],
                                      os.path.join(home, 'ended.log'), 30)
                expect('pass drain is never stopped',
                       (code, said, alive, mode(log), ended),
                       (None, 'up\n', True, 0o600, (3, 'out\nerr\n')))

            def state_bytes():
                with open(module.default_state_path(), 'rb') as f:
                    return f.read()

            def dry_of(queue, **state):
                """A dry run: its lines, the commands it ran and whether the state is unchanged."""
                with scratch():
                    set_policy(slots=16)
                    state_with(queue=queue, **state)
                    module.snapshot()
                    before = state_bytes()
                    hand_off(a)
                    r = once(gh=Allowance(world=World(*one)), dry=True)
                    return r.lines[:-1], r.commands.calls, state_bytes() == before

            seat_x = seat_owner('o/x')
            expect('pass dry run starts nothing',
                   dry_of([queued_entry(seat_x, 'x'), queued_entry('p', 'm'),
                           queued_entry('p', 'n')], reviews=[waiting_review(1)]),
                   (['would start review o/r#1', f'would start junior {a} o/r#3',
                     f'would start queued {seat_x} x', 'would start queued p m',
                     'would seat o/r (o/r#1)'], [], True))
            expect('pass dry run starts nothing',
                   dry_of([queued_entry('p1', 'm', detach=False), queued_entry('p2', 'n')]),
                   ([f'would start junior {a} o/r#3', 'would start queued p1 m',
                     'would seat o/r (o/r#1)'], [], True))

            loaded = seat_scripts(junior)
            expect('pass real scripts load',
                   [f'{name}.{function}' for name, functions in (
                       ('lease', ('find_issue', 'parse_table', 'live')),
                       ('triage', ('issues', 'ready')), ('deps', ('graph',)),
                       ('trust', ('load_trust', 'item', 'acceptance', 'TRUSTED', 'ACCEPTED')),
                       ('ruling', ('asks', 'LABEL', 'HOLD')))
                    for function in functions
                    if not hasattr(getattr(loaded, name), function)]
                   + sorted({'labels', 'lease', 'trust'} - set(loaded.settings)), [])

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

            stable_script = os.path.join(detached, 'script', 'stable_worktree')

            def answer(out='', err='', code=0, timed_out=False):
                return lambda _argv: (code, out, err, timed_out)

            runs_in_it = answer('not moved: ses_x runs in it\n', code=1)

            def status_says(rest):
                return answer(f'commit {"0" * 40} {rest}\n')

            def moving(moved, status=None, queue=(), waits=True):
                """A pass in a world with one repository that qualifies."""
                with scratch():
                    state_with(queue=list(queue))
                    if waits:
                        hand_off(a)
                    answers = {('move',): moved}
                    if status is not None:
                        answers[('status',)] = status
                    return once(Commands(answers), Allowance(world=World(*one)))

            def warned(result):
                return [part for part in result.parts if part.startswith(('move-', 'not-moved'))]

            r = moving(answer(f'already at {"0" * 40}\n'))
            expect('pass move already at',
                   (r.commands.made()[:1], r.commands.moves, warned(r), seats_of(r)),
                   ([('junior-start', a)], [[sys.executable, stable_script, 'move']], [], one))

            r = moving(answer(f'moved {"1" * 40} to {"2" * 40}\n'))
            expect('pass move ends it when the checkout moved',
                   (r.code, r.commands.calls, r.gh.calls, r.parts[-1]),
                   (0, [], [], f'checkout-moved {"1" * 12} {"2" * 12}'))

            r = moving(answer('not moved: it is on branch x\n', code=1))
            expect('pass move on a branch', (r.commands.calls, r.parts[-1]), ([], 'on-branch'))

            behind = status_says('from=checkout behind=3')
            r = moving(runs_in_it, behind, queue=[queued_entry('p')])
            expect('pass move holds the seats',
                   (r.commands.made(), seats_of(r), r.parts[-1],
                    'not-moved (ses_x runs in it)' in r.parts, len(r.commands.moves)),
                   ([('junior-start', a), ('drain',)], [], 'checkout-behind', True, 2))

            r = moving(runs_in_it, behind, waits=False)
            expect('pass move holds the seats with nothing waiting',
                   (r.commands.calls, r.gh.calls, r.parts[-1]), ([], [], 'checkout-behind'))

            got = []
            for status in (status_says('from=checkout behind=0'),
                           status_says('from=stable behind=3 read=2026-12-01T00:00:00Z '
                                       'problem=none'),
                           answer(err='stable_worktree: x\n', code=1),
                           answer(f'commit {"0" * 40} from=checkout behind=3\n', timed_out=True),
                           status_says('from=checkout behind=unknown')):
                r = moving(runs_in_it, status)
                got.append((seats_of(r), 'checkout-behind' in r.parts))
            expect('pass move holds only a checkout that is behind', got,
                   [(one, False)] * 4 + [([], True)])

            got = []
            for moved in (answer('not moved: it has changes\n', code=1),
                          answer(err='x\nstable_worktree: boom\n', code=1),
                          answer(code=2)):
                r = moving(moved)
                got.append((r.commands.calls, r.gh.calls, r.parts[-1]))
            expect('pass move ends it on changes and failures', got,
                   [([], [], 'checkout-changed'), ([], [], 'move-failed (boom)'),
                    ([], [], 'move-failed (exit 2)')])

            r = moving(answer('not moved: it is one of the worktrees\n', code=1))
            expect('pass move goes on when not moved for another reason',
                   (r.commands.made()[:1], warned(r)),
                   ([('junior-start', a)], ['not-moved (it is one of the worktrees)']))

            failed_fetch = 'stable_worktree: git fetch: boom\n'
            got = []
            for out, code in ((f'already at {"0" * 40}\n', 0),
                              ('not moved: ses_x runs in it\n', 1)):
                r = moving(answer(out, failed_fetch, code))
                got.append((r.commands.made()[:1], warned(r)))
            expect('pass move warns', got,
                   [([('junior-start', a)], ['move-warned (git fetch: boom)']),
                    ([('junior-start', a)], ['not-moved (ses_x runs in it)',
                                           'move-warned (git fetch: boom)'])])

            r = moving(answer(code=-2, timed_out=True))
            expect('pass move time limit', (r.commands.calls, r.gh.calls, r.parts[-1]),
                   ([], [], 'move-timeout'))

            got = []
            for options in ({'paused': True}, {'checkout': branch}, {'dry': True}):
                with scratch():
                    if options.pop('paused', False):
                        state_with(gate={'state': 'paused', 'since': ago(hours=1)})
                    hand_off(a)
                    got.append(once(**options).commands.moves)
            expect('pass move not run when paused, on a branch or dry', got, [[], [], []])

            got = []
            for before, meanwhile in (
                    ({'rows': 4}, {}),
                    ({}, {'gate': {'state': 'paused', 'since': ago(minutes=1)}})):
                with scratch():
                    state_with(**before)
                    hand_off(a)

                    def slow_move(argv, meanwhile=meanwhile):
                        state_with(**meanwhile)
                        return answer(f'already at {"0" * 40}\n')(argv)

                    r = once(Commands({('move',): slow_move}))
                    got.append((r.commands.made()[:1], r.parts[-1] == 'paused'))
            expect('pass move reads the state again', got,
                   [([('junior-start', a)], False), ([], True)])

            def real_worktree():
                """This checkout's `script/stable_worktree`, with no `__pycache__` left."""
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stable_worktree')
                saved_bytecode, sys.dont_write_bytecode = sys.dont_write_bytecode, True
                try:
                    loader = importlib.machinery.SourceFileLoader('pass_stable_worktree', path)
                    loaded = importlib.util.module_from_spec(
                        importlib.util.spec_from_loader(loader.name, loader))
                    loader.exec_module(loaded)
                finally:
                    sys.dont_write_bytecode = saved_bytecode
                return loaded

            with scratch() as home:
                origin = os.path.join(home, 'origin.git')
                work = os.path.join(home, 'work')
                clone = os.path.join(home, 'clone')

                def commit():
                    git('-C', work, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                        'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x')
                    git('-C', work, 'push', '-q', 'origin', 'main')
                    return git('-C', work, 'rev-parse', 'HEAD')

                git('init', '-q', '--bare', '-b', 'main', origin)
                git('init', '-q', '-b', 'main', work)
                git('-C', work, 'remote', 'add', 'origin', origin)
                commit()
                git('clone', '-q', origin, clone)
                git('-C', clone, 'checkout', '-q', '--detach')
                worktree = real_worktree()
                worktree.ROOT = clone

                def real_command(given):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = worktree.run(
                            given[2], env={'XDG_STATE_HOME': os.environ['XDG_STATE_HOME']},
                            table=worktree.ALONE, pid=50)
                    return code, out.getvalue(), err.getvalue(), False

                def real_pass():
                    hand_off(a)
                    return once(Commands({('move',): real_command, ('status',): real_command}),
                                Allowance(world=World(*one)), checkout=clone)

                r = real_pass()
                expect('pass real move goes on', (r.commands.made()[:1], warned(r)),
                       ([('junior-start', a)], []))
                head = commit()
                before = git('-C', clone, 'rev-parse', 'HEAD')
                r = real_pass()
                expect('pass real move moves',
                       (r.parts[-1], git('-C', clone, 'rev-parse', 'HEAD')),
                       (f'checkout-moved {before[:12]} {head[:12]}', head))
                commit()
                state_with()
                state = module.snapshot()
                state['rows'].append({'session': 'ses_live', 'owner': 'o', 'lane': 'l',
                                      'pid': os.getpid(), 'dir': clone})
                module.save_state(module.default_state_path(), state)
                r = real_pass()
                expect('pass real move held by a session',
                       (warned(r), r.parts[-1], seats_of(r)),
                       (['not-moved (ses_live runs in it)'], 'checkout-behind', []))

            # -- the sweep --

            swept_session = 'ses_' + 'v' * 26
            sweep_brief = 'sweep the board\n'

            def sweep_started(_argv):
                """`start` for a sweep, which writes its ledger row."""
                launch_row(swept_session)
                return 0, f'session {swept_session}\nstate /s\n', '', False

            def sweep_commands(answer=sweep_started):
                return Commands({('start', detached): answer})

            def brief_path():
                return os.path.join(folder(module), 'pass-briefs', 'sweep.md')

            def sweep_argv():
                return [sys.executable, script, 'start', detached, brief_path(), '--agent',
                        'shepherd', '--parent', 'none', '--detach']

            def lose_ledger():
                """Put a directory where the ledger is, which cannot be read."""
                path = ids.default_ledger()
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(path)
                os.makedirs(path)

            for minutes in (None, 61):
                with scratch(swept=minutes):
                    r = once(sweep_commands())
                    expect(f'sweep due (previous {minutes})',
                           (r.code, r.commands.calls, contents(brief_path()), mode(brief_path()),
                            f'sweep {swept_session}' in r.lines,
                            f'sweep {swept_session}' in r.parts, memory()['sweep'],
                            memory()['starts']),
                           (0, [sweep_argv()], sweep_brief, 0o600, True, True,
                            {'at': stamp(now)}, [stamp(now)]))

            def live_row():
                module.save_state(module.default_state_path(),
                                  {'rows': [dict(row('o'), session=previous)], 'queue': [],
                                   'last_prune': None})

            def queued_sweep():
                entry = queued_entry('o')
                entry['args'].update(agent='shepherd', pull_request=None)
                state_with(queue=[entry])

            def not_due(label, word, minutes=120, arrange=lambda: None, lock=False):
                """A dry run names `word`, and a real pass over the same state starts no sweep."""
                with scratch(swept=minutes):
                    arrange()
                    lock_path = junior.session_path(previous, '.lock')
                    with held(lock_path) if lock else contextlib.nullcontext():
                        waits = {('drain',): lambda _argv: (0, 'orchestrator: queued 1 (x)\n')}
                        dry = once(dry=True)
                        r = once(Commands(waits))
                    expect(f'sweep not due: {label}',
                           ([line for line in dry.lines if line.startswith('skip sweep ')],
                            [call for call in r.commands.calls if call[2] == 'start'],
                            f'{word} 1' in r.parts),
                           ([] if word == 'sweep-later' else [f'skip sweep {word}'], [],
                            word != 'sweep-later'))

            not_due('59 minutes', 'sweep-later', minutes=59)
            not_due('a live row', 'sweep-runs', arrange=live_row)
            not_due('a held session lock', 'sweep-runs', lock=True)
            not_due('a queued entry', 'sweep-queued', arrange=queued_sweep)
            not_due('an attempt 5 minutes ago', 'sweep-rests',
                    arrange=lambda: remember(sweep={'at': ago(minutes=5)}))
            not_due('a start that does not parse', 'sweep-unread', minutes=None,
                    arrange=lambda: launch_row(previous, start='x'))
            not_due('a start in the future', 'sweep-unread', minutes=-2)

            documented = re.search(r'^  ```\n(  python3 -c .*?)^  ```$', contents(skill),
                                   re.MULTILINE | re.DOTALL)
            with scratch(swept=None):
                old, newer, watch = ('ses_' + letter * 26 for letter in 'xyz')
                launch_row(old, 180)
                launch_row(newer, 90)
                junior.write_state(junior.session_path(newer, '.json'), {'pull_request': None})
                launch_row(watch, 30)
                junior.write_state(junior.session_path(watch, '.json'),
                                   {'pull_request': 'o/r#7'})
                launch_row('ses_' + 'q' * 26, 5, agent_type=None)
                launch_row('ses_' + 'r' * 26, 4, harness='claude-code')
                words = shlex.split(textwrap.dedent(documented[1])) if documented else []
                command_line = [sys.executable, *words[1:3], ids.default_ledger(),
                                os.path.dirname(junior.session_path(old, '.json'))]
                said = subprocess.run(command_line, capture_output=True, text=True).stdout
                found = previous_sweep(junior)
                expect('sweep row as the skill finds it',
                       (found and found[0]['handle'], said and json.loads(said)['handle']),
                       (newer, newer))
                launch_row('not-a-session', 1)
                found = previous_sweep(junior)
                expect('sweep row as the skill finds it: a handle that is no session',
                       found and found[0]['handle'], newer)

            with scratch(swept=None):
                lose_ledger()
                hand_off(a)
                r = once()
                expect('sweep ledger unreadable',
                       (r.code, r.commands.calls,
                        (read('pass.log') or '').startswith(f'{stamp(now)} pass: failed ')),
                       (1, [], True))

            with scratch(swept=None):
                state_with(rows=3)
                r = once(sweep_commands(), Allowance(world=World(*one)))
                expect('sweep before seats', (r.commands.calls, r.parts[-1]),
                       ([sweep_argv()], 'seat-slots'))

            with scratch(swept=None):
                commands = sweep_commands()
                once(commands)
                once(commands, at=later(5))
                expect('sweep second pass', commands.calls, [sweep_argv()])

            with scratch(swept=None):
                commands = sweep_commands(refuse('nope'))
                r = once(commands)
                first = ('sweep-failed 1 (nope)' in r.parts, memory()['starts'])
                r = once(commands, at=later(5))
                expect('sweep refused',
                       (first, len(commands.calls), 'sweep-rests 1' in r.parts),
                       ((True, []), 1, True))

            with scratch(swept=None):
                hand_off(a)

                def lose_then_start(argv):
                    lose_ledger()
                    return started(argv)

                r = once(Commands({('junior-start', a): lose_then_start}))
                expect('sweep ledger lost midway',
                       (r.code, r.commands.made(), f'junior {a} o/r#3' in r.parts,
                        'sweep-ledger-unread 1' in r.parts),
                       (0, [('junior-start', a)], True, True))

            got = []
            for waits in (True, False):
                with scratch(swept=None):
                    if waits:
                        hand_off(a)
                    r = once(Commands({('move',): runs_in_it, ('status',): behind}),
                             Allowance(world=World(*one)))
                    got.append((r.commands.made(), bool(r.gh.calls), r.parts[-1]))
            expect('sweep checkout behind', got,
                   [([('junior-start', a)], True, 'checkout-behind'),
                    ([], False, 'checkout-behind')])

            got = []
            for label, answered, limit, starts, waits in (
                    ('at the daily limit', True, 1, [ago(hours=1)], False),
                    ('a hand-off takes the last start', True, 1, [], True),
                    ('credit refused', False, None, [], False),
                    ('a hand-off takes the credit', False, None, [], True)):
                with scratch(answered=answered, swept=None):
                    set_policy(limit=limit)
                    remember(starts=starts)
                    if label == 'credit refused':
                        refused_answer()
                    if waits:
                        hand_off(a)
                    r = once(sweep_commands())
                    got.append([call[2] for call in r.commands.calls])
            expect('sweep limits', got, [[], ['junior-start'], [], ['junior-start']])

            def folder_bytes():
                found = {}
                for directory, _directories, files_in in os.walk(folder(module)):
                    for name in files_in:
                        with open(os.path.join(directory, name), 'rb') as f:
                            found[os.path.join(directory, name)] = f.read()
                return found

            got = []
            for minutes, kept in ((None, {}), (120, {'sweep': {'at': ago(minutes=5)}})):
                with scratch(swept=minutes):
                    remember(**kept)
                    state_with()
                    module.snapshot()
                    before = folder_bytes()
                    r = once(dry=True)
                    got.append((r.lines[:-1], r.commands.calls, folder_bytes() == before,
                                os.path.exists(brief_path())))
            expect('sweep dry run', got,
                   [(['would sweep'], [], True, False),
                    (['skip sweep sweep-rests'], [], True, False)])

            with scratch(swept=None):
                state_with(rows=3)
                hand_off(a)
                r = once(sweep_commands())
                expect('sweep needs a slot', r.commands.made(), [('junior-start', a)])

            with scratch(swept=None):
                r = once(sweep_commands(refuse('nope')), Allowance(world=World(*one)))
                expect('sweep refused ends the pass', r.commands.calls, [sweep_argv()])

            with scratch(answered=False, swept=None):
                r = once(sweep_commands(), Allowance(world=World(*one)))
                expect('sweep takes the credit', r.commands.calls, [sweep_argv()])

            with scratch(swept=None):
                entry = queued_entry()
                entry['args'].update(agent='shepherd', pull_request='o/r#7')
                state_with(queue=[entry])
                expect('sweep due beside a queued watch run',
                       'would sweep' in once(dry=True).lines, True)
        finally:
            signal.signal(signal.SIGINT, interrupt)
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
    return cases, failures
