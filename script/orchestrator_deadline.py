"""The step of a pass that lists every open pull request that has been open at least six hours, and
the lines of `status` that print the list.

`script/orchestrator_pass.py` imports this module in `Round.deadline`, after the idle step and
before the sweep, and `Round.open_board` shares the read of the open board with the idle step; it
is not a command. The list is written to `deadline.json` in the pass folder, 0600, as
`{'at': <time>, 'pull_requests': [<row>, ...]}`, where each row is `{'pull_request', 'opened',
'reason', 'task', 'taker', 'native'}`. `opened` is the opening time of the pull request, `reason`
the missing step, `taker` who takes it, `task` whether it is a task, and `native` whether a native
hold explains it. The rows are ordered by `(opened, pull_request)` oldest first. The first pass
after the change lands writes the list for every open pull request that has been open over six
hours.

THE SIX-HOUR LIST. `rows` reads every node of the open board whose name matches `NAME` and whose
`createdAt` is at least `LIST_HOURS` hours before `now`, skipping a node whose `createdAt` is missing
or unreadable or whose name does not match. A pull request whose lane line names another fleet has
no row and is counted `other-fleet <n>`, while `open_now` still holds every pull request of `nodes`. It reads `step.round.module.snapshot()` for the state,
and computes whether a run on this host holds the lane as the first of the live-run tests of
`node_reason`: a state whose owner is the node's owner line, not `none`, has a running launcher, or
`passing.lane_runs` holds for the lane. A row is a task (`task` true) when no run on this host holds
the lane, and `task` false otherwise. Its reason and taker are, in this order:

1. When `stale.edited_comment(node)` is true: `another account edited a comment`, taken by `a
   person`, and no date or other native hold is read from it.
2. Else when `native_hold` gives one: its reason and taker, `task` false and `native` true.
3. Else `unstarted.node_reason` gives the reason, and `taker_of` gives who takes it, `native`
   false and `task` not live.

NATIVE HOLDS. A native hold moves the limit only when it is recorded on GitHub: a trusted
`Not before: <YYYY-MM-DD>; <reason>` date in the body or a trusted comment, the label
`needs-architect` (save on a draft where `fallback.ruled_labeler_hold(node, wait_trusted)` is
true, as `node_reason` reads it), a trusted open `Ask:` whose newest unanswered ask carries
`Fails the two-way test:`, or the label `needs-bench`. `date_hold` takes the latest valid future
date from each trusted text separately; a malformed date line is ignored, and a date in an
untrusted body or comment does not count. `ask_holds` is true when `open_ask` is true and the
newest trusted `Ask:` comment has a line starting `Fails the two-way test:`. `native_hold` tries
the date, `needs-architect`, the ask, then `needs-bench`, giving the reason and taker. Nothing
else moves the limit: in particular `blocked`, `parked`, `stuck`, `stalled`, `held-by-lane`,
`held-for-red-trunk`, a fork, an untrusted author and another owner host do not.

BOT PULL REQUESTS. A bot pull request, Dependabot's among them, is listed on the same path: its
untrusted author is not a trusted `Not before:` source, so a date line in its body does not hold
it, while a date in a trusted comment does. A comment that another account edited makes the row a
task for a person and takes no date from its comments.

THE FILE AND A DRY RUN. `deadline` reads `round_.scripts().triage`, the session states, the agent
ledger and the open board (through `Round.open_board`, shared with the idle step), so that a pass
reads the open board once. A pass whose notes already start `github-failed` returns before reading
the board. A dry run prints `deadline <pull request> <age>m <task|waits> <reason>` for each row,
with the age in whole minutes from opening and never below zero, and writes no file. Otherwise it
writes the list with `write_file`. A read failure or a write `OSError` counts `deadline-unread`
with its first line, at most `passing.LINE_LIMIT` characters, and leaves the file as it was. A
failed read or an unread ledger leaves no list and never stops the pass.

STATUS. `status_lines(passes, module, now)` returns the status lines with no call of GitHub. A
missing file gives `deadline: no pass has read the pull requests`; an unreadable, invalid or
wrongly shaped file gives `deadline: unread`. The file shape is `{'at': <stamp>, 'pull_requests':
[<row>, ...]}`, with `at` parsed by `passes.parse_time`; each row has `pull_request` matching
`NAME`, `opened` parsed by `passes.parse_time` (a row carries no `at`), `reason` a printable
string of at most 500 characters, `taker` a printable non-empty string of at most 500 characters,
`task` a bool and `native` a bool. An empty list gives `deadline 0, read <at>`. Otherwise the
first line is `deadline <n>, oldest <pull request> <m>m, read <at>`, oldest by `(opened,
pull_request)`, with ages whole minutes from `opened` against `now` and never below zero, then one
line per row oldest first: `task <pull request> <m>m <reason>; <taker> takes it` when `task` is
true, else `waits <pull request> <m>m <reason>`. A native hold has `task` false, so it prints as a
`waits` line naming the date, the architect question or the bench step.

BUGS. The list is as old as `at`: a pass that ends early (`paused`, `slots-full`, `seat-slots`,
`daily-limit`, `credit-<word>`, `github-<word>`, a stop in `STOPS`, a checkout move or branch, or a
note starting `github-failed`) leaves it old. A pull request of an author that is not trusted,
Dependabot's among them, is listed after six hours like any other. A native hold is read from what
the board gives, so a date or an ask in an untrusted text or a malformed date line holds nothing. A
comment another account edited makes a task row for a person and its date is not read. The list
does not itself start or arm anything.

Name: provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#855: this module,
`orchestrator_deadline`, `LIST_HOURS`, `FILE_NAME`, `NAME`, `date_hold`, `ask_holds`, `native_hold`,
`taker_of`, `rows`, `write_file`, `status_lines`, `deadline`, `deadline.json` and the words
`deadline` and `deadline-unread`.
"""

import contextlib
import datetime
import json
import os
import re
import tempfile

# how old a pull request must be before the list names it
LIST_HOURS = 6
FILE_NAME = 'deadline.json'
# a pull request's name that may go into the file
NAME = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+#[0-9]+')


def date_hold(node, wait_trusted, not_before, now):
    """The latest valid future `Not before:` day from the body when `wait_trusted` accepts its
    author, and from each comment body whose author it accepts, or None. A malformed date line is
    ignored, and a date in an untrusted body or comment does not count."""
    texts = []
    if wait_trusted(node.get('author')):
        texts.append(node.get('body') or '')
    for comment in (node.get('comments') or {}).get('nodes') or []:
        if wait_trusted(comment.get('author')):
            texts.append(comment.get('body') or '')
    days = []
    for text in texts:
        _held, day, _bad = not_before(text, now)
        if day is not None:
            days.append(day)
    if not days:
        return None
    latest = max(days)
    return latest if latest > now.date() else None


def ask_holds(node, wait_trusted, fallback):
    """True when `fallback.open_ask(node, wait_trusted)` is true and the newest trusted comment
    whose first non-empty line starts `Ask:` has a line starting `Fails the two-way test:`."""
    if not fallback.open_ask(node, wait_trusted):
        return False
    asks = []
    for comment in (node.get('comments') or {}).get('nodes') or []:
        if not wait_trusted(comment.get('author')):
            continue
        body = comment.get('body') or ''
        first = next((line for line in fallback.lines(body) if line), '')
        if first.startswith('Ask:'):
            asks.append(comment)
    if not asks:
        return False
    newest = max(asks, key=lambda comment: comment.get('createdAt') or '')
    body = newest.get('body') or ''
    return any(line.startswith('Fails the two-way test:') for line in fallback.lines(body))


def native_hold(node, fallback, wait_trusted, not_before, now):
    """`(reason, taker)` of the native hold that holds `node`, in the order of the date,
    `needs-architect` (save on a draft where `fallback.ruled_labeler_hold(node, wait_trusted)` is
    true, as `node_reason` reads it), a trusted open ask carrying `Fails the two-way test:`, and
    `needs-bench`, or None."""
    day = date_hold(node, wait_trusted, not_before, now)
    if day is not None:
        return f'Not before {day.isoformat()}', 'the date'
    labels = {label['name'] for label in node['labels']['nodes']}
    if 'needs-architect' in labels and not (
            node['isDraft'] is True and fallback.ruled_labeler_hold(node, wait_trusted)):
        return 'it has the label `needs-architect`', 'the architect'
    if ask_holds(node, wait_trusted, fallback):
        return 'an `Ask:` has no ruling', 'the architect'
    if 'needs-bench' in labels:
        return 'it has the label `needs-bench`', 'the bench'
    return None


def taker_of(reason):
    """Who takes the missing step `reason` names."""
    if reason == 'it is ready and nobody armed it':
        return 'its senior or the shepherd'
    if reason in ('it is ready and conflicts with its base', 'it is ready and a check failed',
                  'a line of its body holds it', 'nothing says what is next') \
            or reason.endswith(' closed without ending its wait'):
        return 'its senior'
    if reason in ('it is in the merge queue or its checks run',
                  'it is armed and has not merged'):
        return 'the merge queue'
    if reason in ('its review is on the list', 'it waits for a review'):
        return 'a reviewer'
    if reason in ('it waits for a senior that a pass starts',
                  'it waits for a Claude Opus senior'):
        return 'a pass'
    if reason == 'it waits for a Claude Sonnet senior':
        return 'a Claude Sonnet senior'
    if reason == 'it waits for too many items' or (
            reason.startswith('it waits for ') and '`' in reason[len('it waits for '):]):
        return 'its senior'
    if reason == 'a run on this host holds it':
        return 'that run'
    if reason == 'it has the label `needs-architect`':
        return 'the architect'
    if reason == 'it has the label `needs-owner`':
        return 'the repository owner'
    if reason in ('an `Ask:` has no ruling', 'an Ask: waits for its ruling'):
        return 'the repository owner'
    if reason == 'it has the label `needs-bench`':
        return 'the bench'
    if reason.startswith('Not before '):
        return 'the date'
    if reason == 'its owner line names another host':
        return 'the other host'
    if reason in ('its body has no owner line', 'it is from a fork',
                  'its author is not trusted', 'another account edited a comment') \
            or reason.startswith('it has the label `'):
        return 'a person'
    return 'its senior'


def rows(passing, unstarted, sonnets, idle, step, nodes, age_of, listed, now, not_before):
    """The row of each open pull request of `nodes` opened at least `LIST_HOURS` ago, oldest
    first."""
    junior, stale, fallback = step.junior, step.stale, step.fallback
    state = step.round.module.snapshot()
    open_now = {sonnets.pull_request_of(node).lower() for node in nodes}
    limit = datetime.timedelta(hours=LIST_HOURS)
    found = []
    for node in nodes:
        pull_request = sonnets.pull_request_of(node)
        if not NAME.fullmatch(pull_request):
            continue
        created = passing.parse_time(node.get('createdAt'))
        if created is None or now - created < limit:
            continue
        if step.round.fleet_skip(pull_request, node.get('body')):
            continue
        opened = passing.stamp(created)
        owner = stale.parse_owner(node.get('body') or '')
        live_run = (
            (owner not in (None, 'none') and any(
                one.get('owner') == owner and isinstance(one.get('session'), str)
                and junior.launcher_running(one['session']) for one in step.states))
            or passing.lane_runs(junior, step.round.module, state,
                                 {'session': '', 'pull_request': pull_request, 'worktree': None},
                                 step.states, step.ids, step.records))
        if stale.edited_comment(node):
            reason, taker, task, native = (
                'another account edited a comment', 'a person', not live_run, False)
        elif (held := native_hold(node, fallback, stale.wait_author_trusted, not_before, now)) \
                is not None:
            reason, taker = held
            task, native = False, True
        else:
            reason, _word = unstarted.node_reason(
                node, pull_request, passing, sonnets, idle, step, age_of, state, open_now, listed)
            taker, task, native = taker_of(reason), not live_run, False
        found.append({'pull_request': pull_request, 'opened': opened, 'reason': reason,
                      'task': task, 'taker': taker, 'native': native})
    found.sort(key=lambda row: (row['opened'], row['pull_request']))
    return found


def write_file(passing, module, data):
    """Write `data` to `FILE_NAME` in the pass folder, 0600, through a temporary file."""
    directory = passing.folder(module)
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.deadline-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, sort_keys=True) + '\n')
        os.replace(temporary, os.path.join(directory, FILE_NAME))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def status_lines(passes, module, now):
    """The lines that `script/orchestrator status` prints for the six-hour list; no call of
    GitHub."""
    path = os.path.join(passes.folder(module), FILE_NAME)
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        return ['deadline: no pass has read the pull requests']
    except (OSError, UnicodeDecodeError):
        return ['deadline: unread']
    try:
        data = json.loads(text)
    except ValueError:
        return ['deadline: unread']
    if not isinstance(data, dict) or not isinstance(data.get('pull_requests'), list):
        return ['deadline: unread']
    if passes.parse_time(data.get('at')) is None:
        return ['deadline: unread']
    stored = []
    for row in data['pull_requests']:
        if not isinstance(row, dict):
            return ['deadline: unread']
        pull_request = row.get('pull_request')
        reason, taker = row.get('reason'), row.get('taker')
        if not (isinstance(pull_request, str) and NAME.fullmatch(pull_request)
                and type(row.get('task')) is bool and type(row.get('native')) is bool
                and isinstance(reason, str) and reason.isprintable() and len(reason) <= 500
                and isinstance(taker, str) and bool(taker) and taker.isprintable()
                and len(taker) <= 500):
            return ['deadline: unread']
        opened = passes.parse_time(row.get('opened'))
        if opened is None:
            return ['deadline: unread']
        stored.append((pull_request, opened, reason, taker, row['task']))
    at = data['at']
    stored.sort(key=lambda row: (row[1], row[0]))

    def age(opened):
        return max(0, int((now - opened).total_seconds() // 60))

    if not stored:
        return [f'deadline 0, read {at}']
    oldest = stored[0]
    lines = [f'deadline {len(stored)}, oldest {oldest[0]} {age(oldest[1])}m, read {at}']
    for pull_request, opened, reason, taker, task in stored:
        if task:
            lines.append(f'task {pull_request} {age(opened)}m {reason}; {taker} takes it')
        else:
            lines.append(f'waits {pull_request} {age(opened)}m {reason}')
    return lines


def deadline(round_, passing, sonnets, idle, unstarted):
    """Write the six-hour list of `nodes` to `FILE_NAME`, with no starts. `idle` is
    `script/orchestrator_idle.py`, `unstarted` is `script/orchestrator_unstarted.py` and `sonnets`
    is `script/orchestrator_sonnets.py`."""

    def unread(err):
        first = (str(err).splitlines() or [''])[0][:passing.LINE_LIMIT]
        round_.count('deadline-unread', first or type(err).__name__)

    if any(note.startswith('github-failed') for note in round_.notes):
        return
    junior = round_.junior
    try:
        triage = round_.scripts().triage
    except (passing.ReadFailed, junior.Failure) as err:
        unread(err)
        return
    try:
        states = passing.session_states(junior)
        ids, records = passing.ledger_agents(junior)
    except junior.Failure as err:
        unread(err)
        return
    states = states + idle.ended_subagents(junior, passing, records, states)
    step = idle.make_step(round_, passing, sonnets, states, ids, records)
    age_of = passing.end_ages(junior, round_.module, round_.clock())
    try:
        nodes = round_.open_board(sonnets, step.stale)
    except passing.ReadFailed as err:
        unread(err)
        return
    now = round_.clock()
    listed = {str(entry.get('pull_request')).lower()
              for entry in round_.module.reviews(round_.module.snapshot())}
    try:
        found = round_.read(rows, passing, unstarted, sonnets, idle, step, nodes, age_of, listed,
                            now, triage.not_before)
    except passing.ReadFailed as err:
        unread(err)
        return
    if round_.dry:
        for row in found:
            opened = passing.parse_time(row['opened'])
            minutes = max(0, int((now - opened).total_seconds() // 60))
            print(f"deadline {row['pull_request']} {minutes}m "
                  f"{'task' if row['task'] else 'waits'} {row['reason']}")
        return
    try:
        write_file(passing, round_.module,
                   {'at': passing.stamp(now), 'pull_requests': found})
    except OSError as err:
        unread(err)
