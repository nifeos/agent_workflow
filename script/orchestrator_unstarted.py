"""The step of a pass that keeps the standing lanes of the board in `standing.json`, and the lines
of `status` that print them.

`script/orchestrator_pass.py` imports this module in `Round.idle`, and `idle` of
`script/orchestrator_idle.py` calls `unstarted`; it is not a command. It runs after the reviews are
asked for and before the idle lanes start, over the board that `idle` read; there is no second read
of the board. An item that a lane names may be read here, once in a pass.

WHICH LANES. Each pull request of `nodes` whose name matches `NAME` gets a reason and one of three
words: `task`, `waits`, or `held` when something explains why it stands. A pull request whose lane
line names another fleet is skipped and counted `other-fleet <n>`, and `open_now` still holds every
pull request of `nodes`. Its age is the time since
its last progress, `last_progress`. Under `QUIET_MINUTES`, it is not listed, and nothing below is
asked. Under `STANDING_HOURS`, it is listed with its reason when its word is `task` or `waits`, and
not when it is `held`. From `STANDING_HOURS` on, it is listed whatever its word is, with its reason,
and always as a task. The limits themselves belong to the older side: 60 minutes is quiet, 180
minutes is three hours.

LAST PROGRESS. `last_progress(node, now)` gives the newest of the body's last edit, else the
creation; the `committedDate` of the head commit; and the time of each comment and review whose
author's `__typename` is not `Bot` (a null author is a deleted account, and counts). A commit date
after `now` is ignored, because the author's clock sets it; so is a missing commit. It does not
call `idle.last_touch`, which `idle_lane` needs as it is. Under `STANDING_HOURS` only, a pull
request whose `idle.last_touch` is under `QUIET_MINUTES` old is not listed either.

THE REASON AND THE WORD. The first of these that holds, in this order, so that a trust read or an
item read is made only for a pull request that the cheap tests left:

- `isCrossRepository` is not False: `it is from a fork`, held.
- a label of `needs-architect`, `needs-bench`, `needs-owner`, `parked`, in this order, save
  `needs-architect` on a draft when `fallback.ruled_labeler_hold(node,
  stale.wait_author_trusted)` is true: it has the label `<label>`, held. `needs-bench`,
  `needs-owner` and `parked` still hold.
- a review of it is in `listed`: `its review is on the list`, held.
- `stale.wait_author_trusted` refuses its author: `its author is not trusted`, held.
- `stale.OWNER_HOST` matches its owner, and the host in lower case is not `junior.local_host()`:
  `its owner line names another host`, held.
- something on this host works on it: a state with that owner whose launcher runs, or `lane_runs`:
  `a run on this host holds it`, held.
- an item that its body names is open: `it waits for ...`, held.
- none is open, and one closed without ending its wait: `<item>` closed without ending its wait,
  task.
- else the reasons below give the word.

A ruling wait, a `WAITING` line with the word `ruling` beside its items, is listed as `it waits
for a ruling on <items>`, held, until every watched item has a newer trusted ruling; after that the
lane's next reason is listed. A body item beside it still ends only when it merged or closed as
completed. A ruling wait is read through `fallback.wait_ruling_end` (the item's comments), not
through `wait_state` (whether the item is closed), so an item closed as completed with no ruling
still holds the lane.

A STEP NO ISSUE RECORDS. `STEPS` is the fixed list of phrases and the fixed step each names:
`stranger run`, `soak`, `weekly run`, `release tag`, `publication`, `a ruling` and
`architect's ruling`. `step_of(text)` removes each `https://github.com/...` link and each
`<owner>/<repo>#<N>` from `text`, then gives the step of the first phrase that appears in the rest
as whole words, without regard to case, else None. `step_reason(step)` gives `it waits for <step>;
no issue records that step`, always a task. A step is matched only in a trusted `WAITING` line, or
in a holding line of the body that `fallback.BLOCKER` or `stale.HOLD_LINE` matches (`body_step`);
a line of an untrusted author names nothing. A line that names an item beside a step names the
step as a task. A line that matches none keeps the reason it has today. Only the fixed step strings
of `STEPS` enter a reason: no text of GitHub and no text of the line enters one, and no GitHub text
enters `standing.json` through a step.

A NAMED WAIT. `wait_state(items, step, open_now)` gives `('open', <the open items, sorted>)`, else
`('dead', <the first item, sorted, that closed without ending its wait>)`, else None. An item in
`open_now`, the names in lower case of all pull requests of `nodes`, is open and is not read. Any
other is read with `step.round.item_state(item, stale.wait_author_trusted)`: not closed is open, and
so is one whose read raises `passing.ReadFailed`; closed with the end None is dead; else its wait
is over. The items are those of `fallback.body_items(body, repository, key, stale)`, for drafts and
ready ones alike, and for a draft also those of its `WAITING` line, as the reasons below say. The
items include CI runs, as `named_items` gives them and `item_state` reads them. A
body for which `body_items` gives None, or over `fallback.WAIT_ITEMS` items, names no item. A reason
names the first three open items and then `and <n> more`. A ruling wait names its items with
`ruling_reason`: `it waits for a ruling on <items>`, held, while `ruling_landed` is false
(`fallback.wait_ruling_end` gives None), and after that the lane's next reason is listed; its body
items beside it still go through `wait_state`, ending only when merged or closed as completed. A
ready pull request then has the reason `a line of its body holds it`, as a plain draft has from
`idle_lane`; a lane of a Claude senior goes on to its own reasons, since the step that starts that
senior judges the line itself.

THE REASON OF A READY PULL REQUEST. `ready_reason` gives the first that fits; `failed` is a
positive count in `checkRunCountsByState` or `statusContextCountsByState` for one of the states
`FAILURE`, `ERROR`, `TIMED_OUT`, `STARTUP_FAILURE` and `ACTION_REQUIRED`:

- `mergeQueueEntry` is not null, or `stale.checks_running(commit)`: `it is in the merge queue or
  its checks run`, held.
- a label of `stale.HOLD_LABELS`, the first in alphabetical order: it has the label `<label>`.
- `body_items` gives None: `a line of its body holds it`, or `step_reason` of the step that
  `body_step` names in it, a task.
- `mergeStateStatus` is `DIRTY`: `it is ready and conflicts with its base`.
- `failed`: `it is ready and a check failed`.
- `not stale.edited_comment(node)`, and the `WAITING` line that
  `stale.waiting_state(stale.timed_events(node), '')` gives names a step by `step_of`:
  `step_reason`, a task.
- `autoMergeRequest` is not null: `it is armed and has not merged`.
- otherwise: `it is ready and nobody armed it`.

Each of the others is a task.

THE REASON OF A DRAFT. Two kinds of lane could belong to a Claude senior: `opus`, where
`sonnets.opus_lane` is true (no lane now, since `classes` is None; the path stays with the Opus
senior for nifeos/agent_workflow#867), and else `sonnet`, where `fallback.newest_stop` is not
None. For these, `claude_reason` takes the place of `opus_reason`:

1. No owner line, or an owner other than `none`: the reasons of `opus_reason` today, with
   `Claude Opus` or `Claude Sonnet` by kind. Tasks.
2. `sonnets.opus_refusal`, or for `sonnet` `fallback.stop_refusal`, gives a reason. When it begins
   `it waits on `, the rest is the `WAITING` line: when it is a ruling wait that names items,
   `ruling_reason` (held) before `step_of` unless `ruling_landed` is true, when `step_of` and
   `wait_state` are skipped for that line and the next reason is taken; when `step_of` names a
   step, `step_reason` (task) before `named_items` and `wait_state`; with `fallback.named_items`
   not None, `wait_state` of them gives `it waits for ...` (held) or `... closed without ending
   its wait` (task); with None from either, `step_reason` when `body_step` names a step (task),
   else `its WAITING line still stands` (task). Any other reason is used as it is. Tasks.
3. No refusal, so the senior is due. When `body_step` names a step in a holding line of the body,
   the reason is `step_reason`, a task, before the tally checks. Look in `step.round.tally` for a
   detail that is the pull request or begins with it and a space: `<kind>-elsewhere` gives `this
   host has no run of it and no worktree on its branch, so no pass can start its Claude senior`;
   `<kind>-held` gives `a pass
   holds its Claude senior; pass.log says why`; `<kind>-failed` gives `the launcher refused its
   Claude senior; pass.log says why`; `<kind>-rests` gives `a pass tried its Claude senior in the
   last hour and the lane did not move`, a task, when its detail is the pull request alone, and
   `it rests until the limit of senior starts lifts`, held, when its detail starts with the pull
   request and a space; all the others are tasks. `<kind>-bound`, or none of these, gives `it
   waits for a Claude Opus senior` or `Sonnet`, a `waits` row, save that it is a task for `opus`
   when `step.round.policy['claude_seniors']` is 0, since then no pass starts one. No text of a
   tally goes into a reason.

The `waits` rows are for a lane under three hours; from then on they are tasks, as "WHICH LANES"
says.

Every other draft takes what `idle.idle_lane` returns. A text is the reason, a task, unless an open
wait in a comment explains the lane: when `stale.edited_comment(node)` is false, take the line that
`stale.waiting_state(stale.timed_events(node), '')` gives; when it is a ruling wait that names
items, the reason is `ruling_reason`, held, before `step_of` unless `ruling_landed` is true, when
`step_of` and `wait_state` are skipped for that line and the next reason is taken; when `step_of`
names a step in that line, the reason is `step_reason`, a task, before `named_items` and
`wait_state`; when there is one, `named_items` of it is not None and `wait_state` of those items
is not None, the reason is `it waits for ...` (held) or `... closed without ending its wait`
(task) in place of the text.
After that, when `body_step` names a step in a holding line of the body, the reason is
`step_reason`, a task, whatever string `idle_lane` gave; a None from `idle_lane` is `nothing says
what is next`, held, and a `Due` keeps its reasons below. A `Due` tuple is a lane that this step
may start, and the first of these that holds is its reason: for a ruling wait, `ruling_reason` of
its `watched` when `fallback.wait_ruling_end` gives None, else `wait_state` of its `held`; for
another wait, `wait_state` of its `items` is not None; the hold of `passing.silent_twice` on its
last run comes next, asked only when a last run exists, as a task with the reason `its runs
printed no event twice, and only a person clears that hold`; the two reasons for the start limits,
unchanged, as tasks; else `it waits for a senior that a pass starts`, `waits` for the no-run,
answered-review, old-senior and ended-wait lanes.
`no run of it is known on this host` and `its junior ended and no senior followed` remain when the
owner line is not `none`.

THE FILE. `unstarted(...)` keeps its signature. It builds `{'at': <now>, 'lanes': [{'pull_request',
'since', 'reason', 'task'}, ...]}`, oldest `since` first and then by name; `since` is the last
progress and `task` a boolean. It writes it to `FILE_NAME` in `passing.folder(round_.module)`, 0600,
through a temporary file and `os.replace`, as `Round.save` does. Then it notes `standing <n>`, and
with lanes `standing <n> (<t> tasks, oldest <pull request> <m>m)`, in whole minutes. With no lane
the file is written with an empty list. `passing.ReadFailed` or an `OSError` of the write is counted
as `standing-failed` with its first line, leaves the file as it was and does not stop the pass's
starts. A dry run writes nothing and prints `standing <pull request> <m>m <task|waits> <reason>`
for each lane.

FOR STATUS. `status_lines(passes, module, now)` returns the lines to print, and makes no call of
GitHub: no file gives `standing: no pass has read the lanes`; a file that cannot be read or is not
of the form above gives `standing: unread`; else `standing <n>, read <at>`, or with lanes
`standing <n>, oldest <pull request> <m>m, read <at>`, and then for each lane `task <pull request>
<m>m <reason>` or `waits <pull request> <m>m <reason>`, the ages against `now` and never below
zero. The form includes `NAME` for the pull request, a time for `at` and `since`, a boolean `task`,
and a `reason` that `str.isprintable()` accepts and that is at most 500 characters. A label, an
item and a pull request's name are the only text from GitHub that goes into the file: the labels
are those that this file or `stale.HOLD_LABELS` names, and an item has the form that `named_items`
gives. A step name in a reason comes only from `STEPS`: no other text of GitHub or of the line
enters a reason.

BUGS. The list is as old as `at`, since a pass that ends early (`slots-full`, `seat-slots`, the
credit) or has `idle-skipped` for `no-room` writes no standing list; a lane whose owner is on another host
is left out for three hours, and the sweep's `release` route takes it once stale; one whose owner
line is `none` after work on another host is listed, until #802; a lane whose owner works outside
the launcher is listed after a quiet hour; a live run with no output is
a task line of its own from `script/orchestrator_silent.py` (#819) and not on this list; any
comment restarts the hour, and one that no bot wrote
restarts the three hours too; a lane started by this pass is dropped by `Round.finish`; review
threads are not read, so `it is armed and has not merged` can mean an open one; a pull request of
an author that is not trusted, Dependabot's
among them, is listed only after three hours; a `needs-architect` that a labeler puts on again
after a trusted ruling of the newest `Ask:` holds a draft only when
`fallback.ruled_labeler_hold` is false, and only the last 100 labeled events are read, so an older
labeler event leaves the hold standing (#820); a step line stands until a later
`WAITING` line; a ready, clean, unarmed pull request whose `WAITING` line names a step still gets a
ready watch run, and is off the list while the pass moves it (`script/orchestrator_idle.py` does
not change). A line naming several steps gives only the one that comes first in `STEPS`, whatever
the order in the line. A ruling wait that no newer ruling will end, because its item closed with
none or its ruling is older than the wait line, stays held and is no task (from three hours on
every listed lane is a task, as "WHICH LANES" says).

Name: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544: this module, `unstarted`,
`NAME` and the word `unstarted`; `UNSTARTED_MINUTES`, `UNSTARTED_HOURS`, `UNSTARTED_ROWS`,
`HEADING` and the key `unstarted` of `pass.json` are removed 2026-12-28 (UTC) in
nifeos/agent_workflow#689. Provisional, minted 2026-12-28 (UTC) in nifeos/agent_workflow#689:
`QUIET_MINUTES`, `STANDING_HOURS`, `FILE_NAME`, `last_progress`, `wait_state`, `ready_reason`,
`claude_reason`, `status_lines`, `standing.json` and the words `standing`, `standing-failed`,
`task`, `waits` and `held`. `drop_moved`: provisional, minted 2026-12-29 (UTC) on
lane/842-standing-lanes (nifeos/agent_workflow#842). `STEPS`, `step_of`, `body_step`, `step_reason`
and the fixed step names `a stranger run`, `a soak`, `a weekly run`, `a release tag`,
`a publication` and `a ruling`: provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#873.
`ruling_reason`: provisional, minted 2026-12-30 (UTC) by lane/1072-end-wait-ruling-and-self-pr in
nifeos/agent_workflow#1072. `ruling_landed`: provisional, minted 2026-12-31 (UTC) by
lane/1072-end-wait-ruling-and-self-pr in nifeos/agent_workflow#1072. `node_reason` is provisional,
minted 2026-12-29 (UTC) in nifeos/agent_workflow#855.
"""

import contextlib
import datetime
import json
import os
import re
import tempfile

# how quiet a lane is before it is listed
QUIET_MINUTES = 60
# how old a lane is before it is listed whatever explains why it stands
STANDING_HOURS = 3
FILE_NAME = 'standing.json'
# a pull request's name that may go into the file
NAME = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+#[0-9]+')
# the check states that a ready pull request's failure is
FAILED_STATES = frozenset(('FAILURE', 'ERROR', 'TIMED_OUT', 'STARTUP_FAILURE', 'ACTION_REQUIRED'))
# the fixed phrases that name a step no issue records, and the fixed step each names
STEPS = (
    ('stranger run', 'a stranger run'),
    ('soak', 'a soak'),
    ('weekly run', 'a weekly run'),
    ('release tag', 'a release tag'),
    ('publication', 'a publication'),
    ('a ruling', 'a ruling'),
    ("architect's ruling", 'a ruling'),
)


def _parse_time(text):
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(
        tzinfo=datetime.timezone.utc)


def last_progress(node, now):
    """The aware time of the last progress of `node` at `now`: the newest of the body's last edit
    else its creation, the head commit's `committedDate` when it is not after `now`, and each
    comment and review whose author is not a bot (a null author counts)."""
    times = [node.get('lastEditedAt') or node['createdAt']]
    commits = node['commits']['nodes']
    if commits:
        commit = commits[0]['commit']
        if commit is not None and commit['committedDate'] is not None:
            at = _parse_time(commit['committedDate'])
            if at <= now:
                times.append(commit['committedDate'])
    for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt')):
        for one in node[field]['nodes']:
            author = one.get('author')
            if author is None or author.get('__typename') != 'Bot':
                at = one[time]
                if at is not None:
                    times.append(at)
    return max(_parse_time(at) for at in times)


def step_of(text):
    """The fixed step that `text` names, as `STEPS` gives it, else None. Each link and each item
    is removed first, and a phrase matches only as whole words, without regard to case."""
    if not isinstance(text, str):
        return None
    text = re.sub(r'https://github\.com/\S+', ' ', text)
    text = re.sub(r'[\w.-]+/[\w.-]+#[0-9]+', ' ', text)
    for phrase, step in STEPS:
        if re.search(r'\b' + re.escape(phrase) + r'\b', text, re.IGNORECASE):
            return step
    return None


def body_step(body, fallback, stale):
    """The fixed step that the first holding line of `body` naming one gives, else None."""
    if not isinstance(body, str):
        return None
    for line in body.split('\n'):
        if fallback.BLOCKER.match(line) or stale.HOLD_LINE.match(line):
            missing = step_of(line)
            if missing is not None:
                return missing
    return None


def step_reason(step):
    """`it waits for <step>; no issue records that step`, for the fixed step `step`."""
    return f'it waits for {step}; no issue records that step'


def wait_state(items, step, open_now):
    """`('open', <the open items, sorted>)`, else `('dead', <the first item, sorted, that closed
    without ending its wait>)`, else None, for the items that a lane names."""
    opened, dead = [], []
    stale = step.stale
    for item in items:
        if item in open_now:
            opened.append(item)
            continue
        try:
            closed, end = step.round.item_state(item, stale.wait_author_trusted)
        except step.passing.ReadFailed:
            opened.append(item)
            continue
        if not closed:
            opened.append(item)
        elif end is None:
            dead.append(item)
    if opened:
        return 'open', sorted(opened)
    if dead:
        return 'dead', sorted(dead)[0]
    return None


def wait_reason(waited):
    """`(reason, word)` for `waited`, as `wait_state` gives it."""
    kind, what = waited
    if kind == 'open':
        named = ', '.join(f'`{item}`' for item in what[:3])
        if len(what) > 3:
            named += f' and {len(what) - 3} more'
        return f'it waits for {named}', 'held'
    return f'`{what}` closed without ending its wait', 'task'


def ruling_reason(items):
    """`('it waits for a ruling on <items>', 'held')`, with at most three items named, as
    `wait_reason` does."""
    named = ', '.join(f'`{item}`' for item in items[:3])
    if len(items) > 3:
        named += f' and {len(items) - 3} more'
    return f'it waits for a ruling on {named}', 'held'


def ruling_landed(node, line, items, step, body='', body_time=None):
    """Whether each of `items` has a trusted ruling newer than the ruling wait `line`."""
    fallback, stale = step.fallback, step.stale
    since = fallback.wait_time(stale.timed_events(node), line, body, body_time, stale)
    try:
        return fallback.wait_ruling_end(items, step.round.item_end,
                                        stale.wait_author_trusted, since) is not None
    except step.passing.ReadFailed:
        return False


def failed_checks(commit):
    """Whether a check of `commit` failed, by the rollup's counts."""
    rollup = commit['statusCheckRollup']
    if rollup is None:
        return False
    contexts = rollup.get('contexts') or {}
    for field in ('checkRunCountsByState', 'statusContextCountsByState'):
        for item in contexts.get(field) or []:
            if (item.get('state') in FAILED_STATES
                    and (item.get('count') or 0) > 0):
                return True
    return False


def ready_reason(node, pull_request, fallback, stale):
    """`(reason, word)` of a ready pull request `node`."""
    commits = node['commits']['nodes']
    commit = commits[0]['commit'] if commits else None
    if node['mergeQueueEntry'] is not None or (
            commit is not None and stale.checks_running(commit)):
        return 'it is in the merge queue or its checks run', 'held'
    labels = {label['name'] for label in node['labels']['nodes']}
    held = sorted(labels & stale.HOLD_LABELS)
    if held:
        return f'it has the label `{held[0]}`', 'task'
    repository = node['repository']['nameWithOwner'].lower()
    key = pull_request.lower()
    if fallback.body_items(node['body'], repository, key, stale) is None:
        missing = body_step(node['body'], fallback, stale)
        if missing is not None:
            return step_reason(missing), 'task'
        return 'a line of its body holds it', 'task'
    if node['mergeStateStatus'] == 'DIRTY':
        return 'it is ready and conflicts with its base', 'task'
    if commit is not None and failed_checks(commit):
        return 'it is ready and a check failed', 'task'
    if not stale.edited_comment(node):
        line, _answered = stale.waiting_state(stale.timed_events(node), '')
        if line is not None:
            missing = step_of(line)
            if missing is not None:
                return step_reason(missing), 'task'
    if node['autoMergeRequest'] is not None:
        return 'it is armed and has not merged', 'task'
    return 'it is ready and nobody armed it', 'task'


def claude_reason(node, kind, passing, sonnets, fallback, stale, step, open_now):
    """`(reason, word)` of a draft `node` whose Claude senior is `kind` (`opus` or `sonnet`)."""
    name = 'Opus' if kind == 'opus' else 'Sonnet'
    owner = stale.parse_owner(node['body'])
    if owner is None:
        return 'its body has no owner line', 'task'
    if owner != 'none':
        holders = [state for state in step.states if state.get('owner') == owner]
        if any(state.get('status') == 'ended' for state in holders):
            return (f'it needs a Claude {name} senior, and its owner line names an ended run',
                    'task')
        if holders:
            return 'its last run is gone and left no end', 'task'
        return 'its owner line names a run that this host does not know', 'task'
    if kind == 'opus':
        reason = sonnets.opus_refusal(node, fallback, stale, step.junior.junior_state)
    else:
        reason = fallback.stop_refusal(node, stale, stale.wait_author_trusted,
                                       step.junior.junior_state)
    if reason is not None:
        if not reason.startswith('it waits on '):
            return reason, 'task'
        line = reason[len('it waits on '):]
        repository = node['repository']['nameWithOwner'].lower()
        key = sonnets.pull_request_of(node).lower()
        items = fallback.named_items(line, repository, key, stale)
        if items is not None and fallback.is_ruling_wait(line, repository):
            if not ruling_landed(node, line, items, step, node['body'],
                                 node.get('lastEditedAt') or node['createdAt']):
                return ruling_reason(items)
        else:
            missing = step_of(line)
            if missing is not None:
                return step_reason(missing), 'task'
            if items is not None:
                waited = wait_state(items, step, open_now)
                if waited is not None:
                    return wait_reason(waited)
        missing = body_step(node['body'], fallback, stale)
        if missing is not None:
            return step_reason(missing), 'task'
        return 'its `WAITING` line still stands', 'task'
    missing = body_step(node['body'], fallback, stale)
    if missing is not None:
        return step_reason(missing), 'task'
    pull_request = sonnets.pull_request_of(node)
    prefix = pull_request + ' '
    if any(word == f'{kind}-rests' and detail.startswith(prefix)
           for word, detail in step.round.tally):
        return 'it rests until the limit of senior starts lifts', 'held'
    requested = {word for word, detail in step.round.tally
                 if detail == pull_request or detail.startswith(prefix)}
    for word, text in (
            (f'{kind}-elsewhere',
             'this host has no run of it and no worktree on its branch, so no pass can start '
             'its Claude senior'),
            (f'{kind}-held', 'a pass holds its Claude senior; `pass.log` says why'),
            (f'{kind}-failed', 'the launcher refused its Claude senior; `pass.log` says why'),
            (f'{kind}-rests', 'a pass tried its Claude senior in the last hour and the lane did '
             'not move')):
        if word in requested:
            return text, 'task'
    if kind == 'opus':
        text = 'it waits for a Claude Opus senior'
        return text, ('task' if step.round.policy['claude_seniors'] == 0 else 'waits')
    return 'it waits for a Claude Sonnet senior', 'waits'


def plain_reason(node, passing, sonnets, idle, step, age_of, state, open_now, repository, key):
    """`(reason, word)` of a draft `node` that belongs to neither kind of Claude senior."""
    fallback, stale = step.fallback, step.stale
    result = idle.idle_lane(node, passing, sonnets, step, age_of, state)
    if isinstance(result, tuple):
        if result.ruling:
            try:
                over = fallback.wait_ruling_end(result.watched, step.round.item_end,
                                                stale.wait_author_trusted, result.wait_at)
            except passing.ReadFailed:
                over = None
            if over is None:
                return ruling_reason(result.watched)
            items = result.held
        else:
            items = result.items
        waited = wait_state(items, step, open_now)
        if waited is not None:
            return wait_reason(waited)
        pull_request_key = sonnets.pull_request_of(node).lower()
        if result.last is not None and passing.silent_twice(
                step.junior, result.last, pull_request_key, step.round.clock()):
            return 'its runs printed no event twice, and only a person clears that hold', 'task'
        if len(step.round.memory.get('idle', {}).get(pull_request_key, [])) >= idle.IDLE_RETURNS:
            return 'two starts in 24 hours did not move it', 'task'
        day_ago = step.round.clock() - datetime.timedelta(hours=24)
        starts = [at for at in passing.senior_starts(step.junior, pull_request_key,
                                                     step.states) if at > day_ago]
        if len(starts) >= passing.RETURN_LIMIT:
            return f'{passing.RETURN_LIMIT} senior starts in 24 hours did not move it', 'task'
        return 'it waits for a senior that a pass starts', 'waits'
    if result is None:
        return 'nothing says what is next', 'held'
    if not stale.edited_comment(node):
        line, _answered = stale.waiting_state(stale.timed_events(node), '')
        if line is not None:
            items = fallback.named_items(line, repository, key, stale)
            if items is not None and fallback.is_ruling_wait(line, repository):
                if not ruling_landed(node, line, items, step):
                    return ruling_reason(items)
            else:
                missing = step_of(line)
                if missing is not None:
                    return step_reason(missing), 'task'
                if items is not None:
                    waited = wait_state(items, step, open_now)
                    if waited is not None:
                        return wait_reason(waited)
    missing = body_step(node['body'], fallback, stale)
    if missing is not None:
        return step_reason(missing), 'task'
    return result, 'task'


def node_reason(node, pull_request, passing, sonnets, idle, step, age_of, state, open_now,
                listed):
    """`(reason, word)` of the lane `node` of `pull_request`: the fork test through the
    draft/ready/plain choice."""
    junior, stale = step.junior, step.stale
    fallback = step.fallback
    owner = stale.parse_owner(node['body'])
    labels = [label['name'] for label in node['labels']['nodes']]
    label = next((name for name in ('needs-architect', 'needs-bench', 'needs-owner',
                                    'parked')
                  if name in labels
                  and not (name == 'needs-architect'
                           and node['isDraft'] is True
                           and fallback.ruled_labeler_hold(node, stale.wait_author_trusted))),
                 None)
    matched = stale.OWNER_HOST.fullmatch(owner) if owner is not None else None
    result = None
    if node['isCrossRepository'] is not False:
        result = 'it is from a fork', 'held'
    elif label is not None:
        result = f'it has the label `{label}`', 'held'
    elif pull_request.lower() in listed:
        result = 'its review is on the list', 'held'
    elif not stale.wait_author_trusted(node['author']):
        result = 'its author is not trusted', 'held'
    elif matched is not None and matched.group(1).lower() != junior.local_host():
        result = 'its owner line names another host', 'held'
    elif (owner not in (None, 'none') and any(
            one.get('owner') == owner and isinstance(one.get('session'), str)
            and junior.launcher_running(one['session']) for one in step.states)):
        result = 'a run on this host holds it', 'held'
    elif passing.lane_runs(junior, step.round.module, state,
                           {'session': '', 'pull_request': pull_request, 'worktree': None},
                           step.states, step.ids, step.records):
        result = 'a run on this host holds it', 'held'
    repository = node['repository']['nameWithOwner'].lower()
    key = pull_request.lower()
    if result is None:
        items = fallback.body_items(node['body'], repository, key, stale)
        if items is not None and len(items) <= fallback.WAIT_ITEMS:
            waited = wait_state(items, step, open_now)
            if waited is not None:
                result = wait_reason(waited)
    if result is None:
        if node['isDraft'] is not True:
            result = ready_reason(node, pull_request, fallback, stale)
        elif sonnets.opus_lane(node, fallback, step.classes):
            result = claude_reason(node, 'opus', passing, sonnets, fallback, stale, step,
                                   open_now)
        elif fallback.newest_stop(node, stale.wait_author_trusted) is not None:
            result = claude_reason(node, 'sonnet', passing, sonnets, fallback, stale, step,
                                   open_now)
        else:
            result = plain_reason(node, passing, sonnets, idle, step, age_of, state, open_now,
                                  repository, key)
    return result


def lanes(passing, sonnets, idle, step, nodes, age_of, listed):
    """`(since, pull request, reason, task)` of each standing lane of `nodes`, the oldest first.
    `listed` holds the pull requests with a review on the list, in lower case. A pull request of
    another fleet is skipped and counted `other-fleet`."""
    state = step.round.module.snapshot()
    now = step.round.clock()
    quiet = datetime.timedelta(minutes=QUIET_MINUTES)
    standing = datetime.timedelta(hours=STANDING_HOURS)
    open_now = {sonnets.pull_request_of(node).lower() for node in nodes}
    found = []
    for node in nodes:
        pull_request = sonnets.pull_request_of(node)
        if not NAME.fullmatch(pull_request):
            continue
        if step.round.fleet_skip(pull_request, node.get('body')):
            continue
        progress = last_progress(node, now)
        age = now - progress
        if age < quiet:
            continue
        if age < standing and now - passing.parse_time(idle.last_touch(node)) < quiet:
            continue
        reason, word = node_reason(node, pull_request, passing, sonnets, idle, step, age_of,
                                   state, open_now, listed)
        if age >= standing:
            found.append((progress, pull_request, reason, True))
        elif word != 'held':
            found.append((progress, pull_request, reason, word == 'task'))
    found.sort(key=lambda row: (row[0], row[1]))
    return found


def write_file(passing, module, data):
    """Write `data` to `FILE_NAME` in the pass folder, 0600, through a temporary file."""
    directory = passing.folder(module)
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.standing-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, sort_keys=True) + '\n')
        os.replace(temporary, os.path.join(directory, FILE_NAME))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def drop_moved(passing, module, moved):
    """Drop the rows of FILE_NAME whose pull_request (lower case) is in `moved`, write the file
    back, and return the rows left as `(pull_request, since, reason, task)` as in FILE_NAME, or
    None when the file cannot be read or written. Reads no GitHub."""
    path = os.path.join(passing.folder(module), FILE_NAME)
    try:
        with open(path, encoding='utf-8') as f:
            data = json.loads(f.read())
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if (not isinstance(data, dict) or not isinstance(data.get('lanes'), list)
            or passing.parse_time(data.get('at')) is None):
        return None
    kept = []
    for lane in data['lanes']:
        if not isinstance(lane, dict):
            return None
        pull_request, reason = lane.get('pull_request'), lane.get('reason')
        if not (isinstance(pull_request, str) and NAME.fullmatch(pull_request)
                and type(lane.get('task')) is bool
                and isinstance(reason, str) and reason.isprintable()
                and len(reason) <= 500
                and passing.parse_time(lane.get('since')) is not None):
            return None
        if pull_request.lower() not in moved:
            kept.append(lane)
    data['lanes'] = kept
    try:
        write_file(passing, module, data)
    except OSError:
        return None
    return [(lane['pull_request'], lane['since'], lane['reason'], lane['task'])
            for lane in kept]


def unstarted(round_, passing, sonnets, idle, step, nodes, age_of, listed):
    """Write the standing lanes of `nodes` to `FILE_NAME`. `idle` is
    `script/orchestrator_idle.py`, `step` the `Step` that it holds, and `listed` the pull requests
    with a review on the list, in lower case."""
    now = round_.clock()
    try:
        found = round_.read(lanes, passing, sonnets, idle, step, nodes, age_of, listed)
        if round_.dry:
            for since, pull_request, reason, task in found:
                minutes = int((now - since).total_seconds() // 60)
                print(f'standing {pull_request} {minutes}m '
                      f'{"task" if task else "waits"} {reason}')
            return
        data = {'at': passing.stamp(now),
                'lanes': [{'pull_request': pull_request, 'since': passing.stamp(since),
                           'reason': reason, 'task': task}
                          for since, pull_request, reason, task in found]}
        write_file(passing, round_.module, data)
    except (passing.ReadFailed, OSError) as err:
        first = (str(err).splitlines() or [''])[0][:passing.LINE_LIMIT]
        round_.count('standing-failed', first or type(err).__name__)
        return
    if not found:
        round_.notes.append('standing 0')
    else:
        tasks = sum(1 for _since, _pull_request, _reason, task in found if task)
        since, oldest, _reason, _task = found[0]
        minutes = int((now - since).total_seconds() // 60)
        round_.notes.append(f'standing {len(found)} ({tasks} tasks, oldest {oldest} {minutes}m)')


def status_lines(passes, module, now):
    """The lines that `script/orchestrator status` prints for the standing lanes; no call of
    GitHub."""
    path = os.path.join(passes.folder(module), FILE_NAME)
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        return ['standing: no pass has read the lanes']
    except (OSError, UnicodeDecodeError):
        return ['standing: unread']
    try:
        data = json.loads(text)
    except ValueError:
        return ['standing: unread']
    if not isinstance(data, dict) or not isinstance(data.get('lanes'), list):
        return ['standing: unread']
    if passes.parse_time(data.get('at')) is None:
        return ['standing: unread']
    stored = []
    for lane in data['lanes']:
        if not isinstance(lane, dict):
            return ['standing: unread']
        pull_request, reason = lane.get('pull_request'), lane.get('reason')
        if not (isinstance(pull_request, str) and NAME.fullmatch(pull_request)
                and type(lane.get('task')) is bool
                and isinstance(reason, str) and reason.isprintable()
                and len(reason) <= 500):
            return ['standing: unread']
        since = passes.parse_time(lane.get('since'))
        if since is None:
            return ['standing: unread']
        stored.append((pull_request, since, reason, lane['task']))
    at = data['at']

    def age(since):
        return max(0, int((now - since).total_seconds() // 60))

    if not stored:
        return [f'standing 0, read {at}']
    oldest = min(stored, key=lambda lane: (lane[1], lane[0]))
    lines = [f'standing {len(stored)}, oldest {oldest[0]} {age(oldest[1])}m, read {at}']
    for pull_request, since, reason, task in stored:
        lines.append(f'{"task" if task else "waits"} {pull_request} {age(since)}m {reason}')
    return lines
