"""The step of a pass that reads the shared `OPEN_BOARD` once for the idle lanes, the reviews, the
standing lanes and the ready watch targets, asks for the review that a lane waits for and nobody
queued, and starts the next senior of each idle lane that is due: its last senior ended with
nothing to wait for, its last run is an ended junior, no run of it is known on this host, or an
answered review has no senior after it, save that an ended junior whose ledger lacks its parent is
held, and an ended junior without a result keeps ten minutes ("THE RULE"). A pull request whose
lane line names another fleet is skipped and counted `other-fleet`: it is never due for an idle
senior, a review ask or a ready watch run.

`script/orchestrator_pass.py` imports this module in `Round.idle` and calls `idle`; it is not a
command. It runs after the Claude seniors and before the sweep. A lane whose pull request or any
known session of it a waiting record of the host's state names is not due, so that the outside-wait
step takes it up ahead of an idle start; that uses `orchestrator.waiting_for` on the pass snapshot
and adds no GitHub read. Names: `orchestrator.waiting_for` and this hold are provisional, minted
2026-12-31 (UTC) by lane/893-slot-record.

THE RULE. A pull request is due when every line below holds.

1. The board of `script/orchestrator_sonnets.py` gives it: an open draft of the two organizations,
   not from a fork, by an author that `wait_author_trusted` accepts. The board is read with
   `OPEN_BOARD`, which holds every open pull request; the step judges only its open drafts.
2. It has no label of `HELD_LABELS` (which holds `parked`) save `needs-architect` when
   `fallback.ruled_labeler_hold(node, stale.wait_author_trusted)` is true, nor `blocked` outside
   `SWEEP_SETS_BLOCKED` (whose stale workflow sets it, and lines 7 and 8 decide), and no lane is
   an Opus lane: `make_step` passes `classes` None, so `opus_lane` is false whatever
   `claude_seniors` is. `needs-bench` and the other holds still hold.
3. The last run. A session state names the pull request when its `pull_request` is that one, in
   any case of letters, or when it has none and its `owner` is the one that the owner line names,
   which finds a senior that was started with `--issue`. The newest by `started` of the states of a
   lane role or a junior that name it is the last run. It is due as its last senior when it is an
   ended lane role, with an `ended` time and an entry in the agent ledger, not on a Claude model
   save Claude Opus, which counts as an ordinary one, and not stopped by `stop`. It is due as its
   last run an ended junior, with an `ended` time and an entry in the ledger, when its ledger
   record names no parent, or names a parent whose record is not a Claude senior (model not Claude
   Opus, and harness not opencode or model starting `claude-code/`); a record that names a parent
   the ledger lacks holds it. It is due with no run known when no state names it, unless the owner
   line is not `none`, which holds it as `no run of it is known on this host`. When the owner line
   is not `none`, an ended junior is also not due. A senior
   that a `subagent` call began has no session state: it counts as ended when the session that
   began it has ended, and at that time, unless `stop` ended that session (`ended_subagents`).
   `newest_run` leaves out a state for which `passing.helper_judged(state, states)` is true: a
   helper junior whose result its senior received before it ended with exit 0.
4. There is a worktree, by `Step.lane_worktree`: the worktree of the branch; a clean worktree on no
   branch, which `Step.settle` puts back on the branch just before the start; or the last run's
   `worktree` when it is not None, its state holds the `pull_request` and it is a directory on a
   branch. A worktree on no branch is left. An `--issue` state names a shared checkout.
5. `lane_runs` is false for the last run, asked again just before the start.
6. The owner line is `none`, or names the `owner` of states that name this pull request and have
   all ended. A `subagent` senior has ended when the session that began it has ended, at that time
   (line 3). Any other owner holds the lane, and a body without an owner line is not due.
7. No comment that another account edited (`edited_comment` of `script/stale_lanes`), no trusted
   `STOP sonnet-fallback` line, and no trusted `Ask:` without a later ruling.
8. No wait and no hold that still stands. The events are those newer than the last run's start, or
   every event when no run is known. `stale.waiting_state` gives the line, with no body: an
   answered review wait sets `review` (`<kind> <url>` of `Step.review_url`) instead of holding;
   a `WAITING junior` line whose session state is `ended` holds nothing, while `running` and
   `unknown` still wait; any other line must name items and nothing else, at most `WAIT_ITEMS`
   together, and each item has ended, as "WHAT ENDS A WAIT" says, save a wait for a ruling, whose
   items have each got a newer trusted ruling; a line that names only the lane's own pull request
   is refused as `SELF_WAIT`. Each line of the body that is a hold by `BLOCKER` (unless it names
   `none` or `nothing`) names items and nothing else, at most `WAIT_ITEMS` together, and each item
   has ended; and no other line of the body is a hold by `HOLD_LINE` of `script/stale_lanes`.
9. The quiet hour. For a last senior that ended within `RETURN_HOURS`, unless an answered review
   sets `review`, the senior ended `RETURN_MINUTES` ago or longer (`end_ages`), and the body's last
   edit and the newest comment or review are `RETURN_MINUTES` old, so that somebody who is taking
   the lane is not raced. In each other case (an answered review, an ended junior that left a
   result (`done` or `stopped`), no run known, or a senior that ended over `RETURN_HOURS` ago),
   `moved_at` of the body's last edit, the comments and reviews, and the head commit is
   `STAND_MINUTES` old, and the end, when there is one, is `STAND_MINUTES` old too. An ended junior
   without a result (`failed` or `refused`) keeps the ten minutes, as any other lane that is not
   under the quiet hour does. There is no 24-hour bound.
10. Fewer than `IDLE_RETURNS` starts of this step, and fewer than `RETURN_LIMIT` senior starts of
    any kind, in 24 hours. Over either, a pass notes `idle-held <pull request> (over the limit)`.
    Before that, a last run that printed no event, and that was not the first run of the lane to
    end so in 24 hours (`silent_twice`), holds the lane as `(no event twice)`.
11. This pass queued no review of the pull request, and no entry of `module.reviews`, read after
    the asks, names it in any case of letters ("THE REVIEWS"). This is silent, and it is asked
    before line 10.

Just before a start, lines 1 to 9 are asked again on a fresh read of that one pull request, which
must be open and wait for the same items. A failed read starts nothing and the pass counts
`idle-lane-unread <pull request>`.

The parent of the start is the ledger agent of a senior, the parent of a junior's record, or the
agent after the last `/` of the worktree's `lane.owner` when the ledger has it (`owner_agent`) and
no run is known, else `none`. A start whose parent is `none` keeps one `per_owner` admission for
the sweep: when `per_owner` less the live rows whose owner is `none` and the starts this step has
made is under two, the pass counts `idle-owner-cap 1 (<pull request>)` and leaves the lane's
worktree as it was.

WHAT ENDS A WAIT. `script/sonnet_fallback.py`, "WHAT ENDS A WAIT", says what a wait names and when
it has ended. This step asks GitHub for each item, once in a pass and one REST request each, and
only for a lane that is otherwise due and has room for a start. An item that is an open pull request
of the board is not read and holds the lane, save for a wait for a ruling: its items are read once
in a pass by one paginated comments request each, and an open pull request of the board is read for
a ruling too. A wait naming only the lane itself returns `SELF_WAIT` and holds it. A read that
fails leaves that lane, and no other, to a later pass: the pass counts `idle-wait-unread <pull
request>`.

The step reads nothing with no room for a start, or after a `github-failed` of the same pass. A
`subagent` call leaves no session state, so a
senior that one began is seen at first only by its launch row in the agent ledger. While some
opencode row of a lane role began less than `SUBAGENT_MINUTES` ago and no session state has its
handle, the step reads the board for the reviews and starts no idle lane (`fresh_subagent`). Only a
`subagent` senior that does not count as ended holds the lanes in this way: one whose parent has not
ended, or was ended by `stop` (line 3). It asks again, of a fresh read of the ledger and the states,
just before each start, and when either read fails there it counts `return-ledger-unread` and ends
the pass's new starts. A running sweep alone holds nothing. It starts one Flash senior for each due
lane, highest level first, then oldest end, and asks for its reviews highest level first, then
oldest wait line first, and leaves the owner line, since an owner `none` that nobody follows would
hide the lane from the sweep. It writes the attempt to the key `idle` of `pass.json` before the
start, so a start that fails twice ends the loop for the day. A start that fails, is queued or times
out ends the new starts of the pass.

When the step starts nothing, the line of the pass has `idle-skipped 1 (<reason>)`: `no-room` (no
room for a start), `subagent` (one of the asks of `fresh_subagent` was true) or `none-due` (neither
was: no lane was due, or each due lane was left out for its review on the list, for an item of its
wait that still holds or could not be read, for a run of it found just before the start, for a
worktree that could not be put back (`idle-loose`), or for the owner cap (`idle-owner-cap`)).
`idle-loose` and `idle-owner-cap` do not count as a start or a note, so `idle-skipped 1
(none-due)` stands beside them. It has no such word beside `idle-held`,
`idle-failed`, `idle-queued` or `idle-timeout`, after a `github-failed`, when the session states
cannot be read, or when the ledger cannot be read and a senior's state there has ended.

THE READY WATCH TARGETS. `ready_watch_targets` returns pull request names in board order, for the
watch step of `script/orchestrator_pass.py` ("THE WATCH RUNS"). A pull request whose lane line names
another fleet is skipped and counted `other-fleet`. A node is one when every line below holds:

- `isDraft` is false and `isCrossRepository` is false; a head commit exists;
  `mergeStateStatus` is `CLEAN`; no check is running (`stale.checks_running`) and none failed
  (`failed_checks` of `script/orchestrator_unstarted.py`); `autoMergeRequest` and `mergeQueueEntry`
  are both null.
- `stale.is_held` is false: no label of `stale.HOLD_LABELS` and no body line of `stale.HOLD_LINE`.
- The owner line allows a run: `owner = stale.parse_owner(body)` is present; it is `none`; or
  `stale.OWNER_HOST.fullmatch(owner)` names this host (`group(1).lower()` equal to
  `junior.local_host().lower()`), at least one state in `step.states` has `owner == owner`, and
  every such state has `status == 'ended'`; or
  `stale.remote_owner_state(owner, node, commit, now, junior.local_host())[1]` is true. No owner
  line, a live local owner, a live or stale-unreadable remote owner and an unknown local owner give
  no target.
- The author is trusted (`stale.wait_author_trusted`) and `stale.edited_comment` is false;
  `fallback.open_ask` is false; with `line, _ = stale.waiting_state(stale.timed_events(node), body,
  node.get('lastEditedAt') or node['createdAt'])`, `stale.review_wait(line)` is None: any review
  wait, answered or not; and `stale.names_itself(line, pull_request)` is false.
- `now - step.unstarted.last_progress(node, now) >=
  datetime.timedelta(minutes=passing.STANDING_WATCH_MINUTES)`.

THE REVIEWS. A review is asked for when every line below holds.

1. The node is an open draft, not from a fork, by an author that `stale.wait_author_trusted`
   accepts.
2. It has none of the labels `needs-bench`, `held-by-lane` and `held-for-red-trunk`, and
   `needs-architect` holds unless `fallback.ruled_labeler_hold(node,
   stale.wait_author_trusted)` is true. `security` does not hold it: `review_wait` gives such a
   lane a reviewer on Claude Opus.
3. The owner line is `none`.
4. `stale.waiting_state(stale.timed_events(node), '')` gives a line that is not answered. The line
   is `plan-review on <target>` or `final-review on <target>`, and the first word of the target,
   without a trailing `.`, `,`, `;` or `:`, is this pull request in any case of letters. The body is
   not read for the line, as in line 8 of "THE RULE".
5. The comment or review that holds the line is at least `RETURN_MINUTES` (10) old, so a shepherd,
   or a senior that asks for its own review, goes first. A chain (`ask_now`) does not wait: the
   launcher of the senior that wrote the line asks.
6. No comment or review that another account edited last (`edited_comment` of
   `script/stale_lanes`), no trusted `STOP sonnet-fallback` line newer than that comment, and
   `fallback.open_ask` is false.
7. No entry of `module.reviews(state)` names the pull request, in any case of letters. A chain
   (`ask_now`) does not ask this: the senior may have queued the review itself, and `add` keeps one
   entry.
8. This step has not asked for this line before: the key `review_asks` of `pass.json` does not hold
   its time for the pull request.
9. `Step.branch_worktree` gives a worktree.
10. A parent is known. It is the agent of the newest session state of a lane role that names the
    pull request (`names`) and has an entry in the agent ledger, which is what
    `junior.ledger_record(step.ids, session, step.records)` gives, since a Claude senior's row has
    another handle than its session; else `owner_agent(step, worktree)`. With
    neither, the pass notes `review-ask-held <pull request> (no senior in the ledger)`, and the
    sweep, which names itself as the parent, asks.
11. `passing.lane_runs` is false for `{'session': '', 'pull_request': ..., 'worktree': ...}`.

The step shares the board read of `idle` and its early returns: no read with no room for a start or
after a `github-failed`. A fresh `subagent`
senior holds the idle lanes only, and the asks go on, since a sweep often runs and `add` keeps one
entry when both ask. The step asks before it starts the idle lanes. It takes no slot, no count of
the day and nothing from `free` or `allowed`: the next pass starts the review, under the limits that
hold for every waiting review (`script/orchestrator_pass.py`, "THE REVIEWS").

A lane can be due for both, when the wait line of an earlier senior is still its newest and a later
senior ended with no line. The review wins, since the line still stands and the landed review starts
the next senior, and a senior beside it would change the head that the reviewer reads. An ask that
is held, parked or failed leaves no entry, so the senior starts in the same pass.

BUGS. A session whose launcher died without writing its end is left to nifeos/agent_workflow#387. A
`subagent` call that a sweep or another shepherd begins after the second ask, or on a lane that the
pass has just returned, and a senior that has written no owner line `SUBAGENT_MINUTES` after its
launch row, are seen only by the owner line: the second senior stops at a live owner
(`skills/queue/senior.md`, "The owner line"). A `subagent` senior whose parent is itself a
`subagent` run, a Claude session or on another host is still seen only by its owner line. The state
of a `subagent` senior names no worktree, so its lane is found only when another session state on
the host names that repository with a worktree; otherwise the lane is left to the sweep. The two
starts are per host. A `WAITING` line that stands only in the body is not read. Of several `WAITING`
lines in one comment only the last is read, and of a wait that wraps only its first line. A review
that a senior asks for with a line only in the body is left to the sweep. So is one whose worktree
is on another host. A pass that has no credit or no room for a start asks for none. A ready pull
request with an open review thread or a review wait gets no watch run, so its arming waits until the
thread resolves or the sweep's `arm` route reads the review (`script/orchestrator_pass.py`, BUGS).
Two hosts with a worktree of the branch can each queue the review. A wait for a tag, a soak or a
date is not read. Two hosts with a worktree of the branch can each start a senior, and the second
stops at the owner line; a comment by anybody restarts the quiet hour; a lane that waits for a
review and whose worktree is on no branch is left to the sweep; SWEEP_SETS_BLOCKED is as old as its
last edit. The head commit's date is the board's, since the single read does not give it.

Name: provisional, minted 2026-12-25 (UTC) in nifeos/agent_workflow#544: this module,
`IDLE_RETURNS`, `names`, `last_senior`, `idle_lane`, `brief`, `idle`,
`pass-briefs/idle--<owner>--<repo>--<N>.md`, the key `idle` of `pass.json`, the brief's word
`idle-lane` and the words `idle`, `idle-held`, `idle-failed`, `idle-queued` and `idle-timeout`.
`REVIEW_HOLDS`, `REVIEW_WAIT`, `review_due`, `review_from`, `ask_review`, the key `review_asks` and
the words `review-asked`, `review-ask-held`, `review-ask-parked` and `review-ask-failed`:
provisional, minted 2026-12-25 (UTC) in nifeos/agent_workflow#544. `SUBAGENT_MINUTES`,
`fresh_subagent`, the word `idle-skipped` and its reasons `no-room`, `no-ended-senior`, `subagent`
and `none-due`: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544. The word
`idle-wait-unread`: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544.
`idle-lane-unread`: provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#855.
`ended_subagents`: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544. `newest_run`,
`last_touch` and the reasons that `idle_lane` returns: provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#544. `ask_now` and `make_step`: provisional, minted 2026-12-28 (UTC) by
lane/772-chain-steps. `ready_watch_targets` and `Step.unstarted`: provisional, minted 2026-12-29
(UTC) on lane/842-standing-lanes (nifeos/agent_workflow#842); the word `no-ended-senior` is removed
2026-12-29 (UTC) on lane/842-standing-lanes. `Due`, `STAND_MINUTES`, `SWEEP_SETS_BLOCKED`,
`moved_at` and the word `idle-loose`: provisional, minted 2026-12-29 (UTC) by lane/847-idle-draft.
`Due` (with `review`), `who_of`, `owner_agent` and the word `idle-owner-cap`: provisional, minted
2026-12-29 (UTC) by lane/950-idle-draft. `Due` (with `ruling`, `wait_at`, `watched` and `held`):
provisional, minted 2026-12-30 (UTC) by lane/1072-end-wait-ruling-and-self-pr in
nifeos/agent_workflow#1072. The word `other-fleet`: provisional, minted 2026-12-30 (UTC) by
lane/919-fleet-scope.
"""

import collections
import datetime
import os
import re
import sys

# the senior starts that this step makes on one pull request in 24 hours
IDLE_RETURNS = 2
# how quiet a lane is before it is due when an answered review, an ended junior, no known run or a
# senior that ended over RETURN_HOURS ago sets the quiet hour
STAND_MINUTES = 60
# how young a `subagent` senior with no session state holds the idle lanes; of 95 seniors that
# shepherds started and that wrote an owner line, the slowest took 7.7 minutes
SUBAGENT_MINUTES = 10
HELD_LABELS = ('needs-architect', 'needs-bench', 'parked', 'held-by-lane', 'held-for-red-trunk')
# the labels that hold the review a lane waits for
REVIEW_HOLDS = ('needs-bench', 'held-by-lane', 'held-for-red-trunk')
# a wait for a review and its target, read in the case that `stale.review_wait` reads
REVIEW_WAIT = re.compile(r'(plan|final)-review on (\S+)')
# the repositories whose stale workflow sets `blocked`; read again on 2026-12-29, when each still
# pinned crate-workflows v35 or v36
SWEEP_SETS_BLOCKED = (
    'nifeos/nifefs', 'nifeos/inter_process_communication', 'nifeos/caretaker_start_conventions',
    'nifeos/write_log_damage', 'partsfoundry/globally_unique_id_partition_table',
    'partsfoundry/page_frames', 'partsfoundry/master_boot_record',
    'partsfoundry/network_time_protocol', 'partsfoundry/sha256_digest',
    'partsfoundry/test_and_set_lock', 'partsfoundry/ethernet_link_state',
    'partsfoundry/glyph_atlas')
Due = collections.namedtuple('Due', 'last worktree loose items review ruling wait_at watched held')


def who_of(last, junior):
    """`'junior'` for a state of the junior role, else `'senior'`."""
    return 'junior' if last.get('agent') == junior.AGENT else 'senior'


def owner_agent(step, worktree):
    """The agent ID after the last `/` of the worktree's `lane.owner`, when the ledger has it,
    else None."""
    if worktree is None:
        return None
    said = step.git(worktree, 'config', '--worktree', '--get', 'lane.owner')
    agent = (said or '').strip().rpartition('/')[2]
    return agent if agent in step.records else None


def names(state, key, owner):
    """Whether the session state `state` names the pull request `key`, in lower case, whose owner
    line names `owner` (line 3)."""
    pull_request = state.get('pull_request')
    if pull_request:
        return str(pull_request).lower() == key
    return owner not in (None, 'none') and state.get('owner') == owner


def newest_run(states, junior, key, owner, helper_judged=None):
    """The newest by `started` of the states of a lane role or a junior that name `key`, or
    None. A state that `helper_judged(state, states)` is true for is left out. Name: provisional,
    minted 2026-12-30 (UTC) by lane/891-junior-helper for `helper_judged`."""
    named = [state for state in states
             if state.get('agent') in (*junior.LANE_ROLES, junior.AGENT)
             and names(state, key, owner)
             and not (helper_judged is not None and helper_judged(state, states))]
    return max(named, key=lambda state: str(state.get('started') or ''), default=None)


def last_senior(states, junior, key, owner, helper_judged=None):
    """The state of the last senior of `key`, or None (line 3)."""
    newest = newest_run(states, junior, key, owner, helper_judged)
    if (newest is None or newest.get('agent') not in junior.LANE_ROLES
            or newest.get('status') != 'ended'
            or junior.load_provider_hold().parse_time(newest.get('ended')) is None):
        return None
    return newest


def fresh_subagent(junior, passing, records, states, now):
    """Whether some opencode record of a lane role in the ledger's `records` started less than
    `SUBAGENT_MINUTES` before `now`, or after it, and no state of `states` has its handle as its
    session. A record whose start is no time counts for nothing."""
    young = datetime.timedelta(minutes=SUBAGENT_MINUTES)
    for record in records.values():
        if record['harness'] != 'opencode' or record['agent_type'] not in junior.LANE_ROLES:
            continue
        began = passing.parse_time(record['start'])
        if began is None or now - began >= young:
            continue
        handle = record['handle']
        if handle is None or all(state.get('session') != handle for state in states):
            return True
    return False


def ended_subagents(junior, passing, records, states):
    """A session state for each opencode record of a lane role in the ledger's `records` whose run
    ended with the session that began it: a `subagent` run of this host, which has no state among
    `states`. A parent that runs, or that `stop` ended, gives none (line 3)."""
    host = junior.local_host()
    by_session = {state.get('session'): state for state in states}
    found = []
    for record in records.values():
        handle = record['handle']
        if (record['harness'] != 'opencode' or record['agent_type'] not in junior.LANE_ROLES
                or record['host'] != host or not isinstance(handle, str) or handle in by_session
                or passing.parse_time(record['start']) is None):
            continue
        parent = records.get(record['parent'])
        if parent is None or not isinstance(parent['handle'], str):
            continue
        state = by_session.get(parent['handle'])
        if (state is None or state.get('status') != 'ended'
                or passing.parse_time(state.get('ended')) is None
                or junior.launcher_running(parent['handle'])
                or junior.with_stop_mark(state).get('stopped_by')):
            continue
        found.append({'agent': record['agent_type'], 'session': handle,
                      'owner': f"opencode@{record['host']}/{record['agent']}",
                      'started': record['start'], 'status': 'ended', 'ended': state['ended'],
                      'model': record['model'], 'pull_request': None})
    return found


def last_touch(node):
    """The newest of the body's last edit, else the creation, and the comments and reviews of
    `node`, as the string that GitHub gives."""
    touched = [node.get('lastEditedAt') or node['createdAt']]
    for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt')):
        touched += [one.get(time) for one in node[field]['nodes']]
    return max(at for at in touched if at is not None)


def moved_at(node, passing, now):
    """The newest of `last_touch` and the head commit's `committedDate` that is not after
    `now`, as the string GitHub gives."""
    times = [last_touch(node)]
    commits = node.get('commits', {}).get('nodes') or []
    commit = commits[0].get('commit') if commits and isinstance(commits[0], dict) else None
    date = commit.get('committedDate') if isinstance(commit, dict) else None
    if date is not None:
        at = passing.parse_time(date)
        if at is not None and at <= now:
            times.append(date)
    return max(times)


def idle_lane(node, passing, sonnets, step, age_of, state):
    """A `Due` when lines 1 to 9 hold for `node`, save that with items nothing here asks whether
    they are over. Else the reason that a person reads why no senior is started
    (`script/orchestrator_unstarted.py`), or None for a lane that is not to be listed. `step` is a
    `Step` of `script/orchestrator_sonnets.py` that holds the session states and the ledger,
    `age_of` is what `end_ages` gives and `state` is the orchestrator's state."""
    junior, fallback, stale = step.junior, step.fallback, step.stale
    now = step.round.clock()
    wait = datetime.timedelta(minutes=passing.RETURN_MINUTES)
    stand = datetime.timedelta(minutes=STAND_MINUTES)
    pull_request = sonnets.pull_request_of(node)
    key = pull_request.lower()
    if step.round.fleet_skip(key, node.get('body')):
        return None
    if node['isDraft'] is not True or node['isCrossRepository'] is not False:
        return None
    body = node['body']
    repository = node['repository']['nameWithOwner'].lower()
    labels = [label['name'] for label in node['labels']['nodes']]
    held_labels = [label for label in HELD_LABELS
                   if label in labels
                   and not (label == 'needs-architect'
                            and fallback.ruled_labeler_hold(node, stale.wait_author_trusted))]
    if repository not in SWEEP_SETS_BLOCKED and 'blocked' in labels:
        held_labels.append('blocked')
    if held_labels or sonnets.opus_lane(node, fallback, step.classes):
        # a person's list already has the first two
        if not held_labels or held_labels[0] in ('needs-architect', 'needs-bench'):
            return None
        return f'it has the label `{held_labels[0]}`'
    owner = stale.parse_owner(body)
    if owner is None:
        return 'its body has no owner line'
    sessions = [one.get('session') for one in step.states if names(one, key, owner)]
    if step.round.module.waiting_for(state, pull_request=pull_request, sessions=sessions):
        return None
    last = last_senior(step.states, junior, key, owner, passing.helper_judged)
    if last is None:
        newest = newest_run(step.states, junior, key, owner, passing.helper_judged)
        if newest is None:
            if owner != 'none':
                return 'no run of it is known on this host'
            last = None
        elif (newest.get('status') == 'ended' and newest.get('agent') == junior.AGENT
              and passing.parse_time(newest.get('ended')) is not None):
            if owner != 'none':
                return 'its junior ended and no senior followed'
            last = newest
        else:
            session = newest.get('session')
            if isinstance(session, str) and junior.launcher_running(session):
                return None
            return 'its last run is gone and left no end'
    who = None if last is None else who_of(last, junior)
    session = None if last is None else last.get('session')
    if last is not None:
        model = last.get('model')
        unknown = f'the ledger has no entry for its last {who}'
        if not isinstance(session, str) or not re.fullmatch(junior.ANY_SESSION_FORM, session):
            return unknown
        if isinstance(model, str) and model.startswith('claude-code/') \
                and model != junior.CLAUDE_OPUS:
            return f'its last {who} ran on Claude'
        if junior.with_stop_mark(last).get('stopped_by'):
            return f'its last {who} was stopped'
        mine = junior.ledger_record(step.ids, session, step.records)
        if mine is None:
            return unknown
        if who == 'junior':
            parent = mine.get('parent')
            parent_record = step.records.get(parent)
            if parent is not None and parent_record is None:
                return 'the ledger has no entry for the parent of its last junior'
            if (parent_record is not None
                    and parent_record.get('model') != junior.CLAUDE_OPUS
                    and (parent_record.get('harness') != 'opencode'
                         or str(parent_record.get('model') or '').startswith('claude-code/'))):
                return 'its last junior worked for a Claude senior'
        if owner != 'none':
            holders = [one for one in step.states
                       if one.get('owner') == owner and names(one, key, owner)]
            if not holders:
                return 'its owner line names a run that this host does not know'
            if any(one.get('status') != 'ended' for one in holders):
                return None
    ended = None if last is None else passing.parse_time(last['ended'])
    old = ended is not None and age_of(ended) > datetime.timedelta(hours=passing.RETURN_HOURS)
    quiet = last is None or old or (
        who == 'junior' and junior.outcome(last) in ('done', 'stopped'))
    if quiet:
        if (ended is not None and age_of(ended) < stand) or \
                now - passing.parse_time(moved_at(node, passing, now)) < stand:
            return None
    elif age_of(ended) < wait:
        return None
    held = fallback.body_items(body, repository, key, stale)
    if held is None:
        return 'a line of its body holds it'
    if not stale.wait_author_trusted(node['author']):
        return None
    if not quiet and now - passing.parse_time(last_touch(node)) < wait:
        return None
    if stale.edited_comment(node):
        return 'another account edited a comment'
    if fallback.newest_stop(node, stale.wait_author_trusted) is not None:
        return 'it waits for a Claude Sonnet senior'
    if fallback.open_ask(node, stale.wait_author_trusted):
        return 'an `Ask:` has no ruling'
    started = '' if last is None else str(last.get('started') or '')
    events = stale.timed_events(node)
    newer = events if last is None else [event for event in events if (event[0] or '') > started]
    line, answered = stale.waiting_state(newer, '')
    review = None
    ruling = False
    wait_at = ''
    watched = ()
    if line is not None and answered and stale.review_wait(line) is not None:
        review = f'{stale.review_wait(line)} {step.review_url(node)}'
    elif (line is not None
          and (match := fallback.JUNIOR_WAIT.fullmatch(line)) is not None
          and junior.junior_state(match[1]) == 'ended'):
        line = None
    elif line is not None:
        watched = fallback.named_items(line, repository, key, stale)
        if watched is None:
            if REVIEW_WAIT.match(line):
                return 'it waits for a review'
            if fallback.waits_for_itself(line, repository, key, stale):
                return fallback.SELF_WAIT
            return 'its `WAITING` line names more than items that can end'
        ruling = fallback.is_ruling_wait(line, repository)
        wait_at = fallback.wait_time(newer, line, '', None, stale) if ruling else ''
    items = tuple(sorted({*held, *watched}))
    if len(items) > fallback.WAIT_ITEMS:
        return 'it waits for too many items'
    if review is not None and not quiet:
        if (ended is not None and age_of(ended) < stand) or \
                now - passing.parse_time(moved_at(node, passing, now)) < stand:
            return None
    directories = [last.get('worktree')] if last is not None and last.get('pull_request') else []
    worktree, loose, left = step.lane_worktree(repository, node['headRefName'], directories)
    if left:
        return 'its worktree is on no branch and was not put back'
    if worktree is None:
        return 'this host has no clean worktree of its branch'
    moving = {'session': '' if last is None else session, 'pull_request': pull_request,
              'worktree': worktree}
    if passing.lane_runs(junior, step.round.module, state, moving, step.states, step.ids,
                         step.records):
        return None
    return Due(last, worktree, loose, items, review, ruling, wait_at, watched, held)


def review_due(node, passing, sonnets, step, state, now=False):
    """`(kind, at)` when lines 1 to 8 of "THE REVIEWS" hold for `node`, else None: `kind` is `plan`
    or `final`, and `at` the time of the event that holds the line. `state` is the orchestrator's
    state. With `now`, lines 5 and 7 are not asked."""
    fallback, stale = step.fallback, step.stale
    key = sonnets.pull_request_of(node).lower()
    if step.round.fleet_skip(key, node.get('body')):
        return None
    if (node['isDraft'] is not True or node['isCrossRepository'] is not False
            or any(label['name'] in REVIEW_HOLDS for label in node['labels']['nodes'])
            or stale.parse_owner(node['body']) != 'none'):
        return None

    def of_this(line):
        found = REVIEW_WAIT.match(line or '')
        return found is not None and found[2].rstrip('.,;:').lower() == key

    events = stale.timed_events(node)
    # before any trust is asked for, so that a lane with no such line reads no member list
    if not any(of_this(stale.waiting_line(text)) for _, text, _ in events):
        return None
    if not stale.wait_author_trusted(node['author']) or stale.edited_comment(node):
        return None
    if ('needs-architect' in [label['name'] for label in node['labels']['nodes']]
            and not fallback.ruled_labeler_hold(node, stale.wait_author_trusted)):
        return None
    line, answered = stale.waiting_state(events, '')
    if answered or not of_this(line):
        return None
    at = next((time for time, text, author in reversed(events)
               if stale.wait_author_trusted(author) and not stale.opens_review(text)
               and stale.waiting_line(text) is not None), None)
    moment = passing.parse_time(at)
    wait = datetime.timedelta(minutes=passing.RETURN_MINUTES)
    if moment is None or not now and step.round.clock() - moment < wait:
        return None
    stopped = fallback.newest_stop(node, stale.wait_author_trusted)
    if ((stopped is not None and stopped > at)
            or fallback.open_ask(node, stale.wait_author_trusted)):
        return None
    if not now and any(str(entry.get('pull_request')).lower() == key
                       for entry in step.round.module.reviews(state)):
        return None
    if step.round.memory.get('review_asks', {}).get(key) == at:
        return None
    return REVIEW_WAIT.match(line)[1], at


def review_from(node, step):
    """`(parent, worktree)` by lines 9 and 10 of "THE REVIEWS", with None for either that is
    unknown."""
    repository = node['repository']['nameWithOwner'].lower()
    key = f"{repository}#{node['number']}"
    worktree = step.branch_worktree(repository, node['headRefName'])
    seniors = []
    for state in step.states:
        session = state.get('session')
        if (state.get('agent') in step.junior.LANE_ROLES and names(state, key, 'none')
                and isinstance(session, str)):
            record = step.junior.ledger_record(step.ids, session, step.records)
            if record is not None:
                seniors.append((str(state.get('started') or ''), record['agent']))
    parent = max(seniors, key=lambda one: one[0])[1] if seniors else None
    if parent is None:
        parent = owner_agent(step, worktree)
    return parent, worktree


def ask_review(round_, passing, sonnets, step, node, kind, at, senior=None):
    """Put the `kind` review of `node` on the review queue, unless lines 9 to 11 or a fresh read
    say otherwise. `at` is the time of the line that asks for it, and `senior`, for a chain, the
    agent that wrote it: it is the parent, and lines 5 and 7 are not asked. True when the review is on the
    list, or in a dry run when its line is printed, else False."""
    pull_request = sonnets.pull_request_of(node)
    parent, worktree = review_from(node, step)
    parent = senior or parent
    if worktree is None:
        return False
    if parent is None:
        round_.notes.append(f'review-ask-held {pull_request} (no senior in the ledger)')
        return False
    if step.moved({'session': '', 'pull_request': pull_request, 'worktree': worktree}):
        return False
    try:
        now = round_.read(
            lambda: dict(node, **step.fallback.read(pull_request, round_.gh_read)))
    except passing.ReadFailed as err:
        round_.count('review-ask-failed', f'{pull_request} {err}')
        return False
    if (now['state'] != 'OPEN'
            or review_due(now, passing, sonnets, step, round_.module.snapshot(),
                          now=senior is not None) != (kind, at)):
        return False
    if round_.dry:
        print(f'would ask review {pull_request} {kind}')
        return True
    root = round_.run_root()
    if root is None:
        return False
    # saved before the command, so that a line is asked for once whatever comes of it
    round_.memory.setdefault('review_asks', {})[pull_request.lower()] = at
    round_.save()
    round_.allow_interrupt()
    code, out, err, timed_out = round_.command(
        [sys.executable, os.path.join(root, 'script', 'review_wait'), 'add', pull_request, kind,
         worktree, '--parent', parent], passing.START_SECONDS, passing.STOP_SECONDS)
    if timed_out:
        round_.count('review-ask-failed', f'{pull_request} timeout')
    elif code == 4:
        print(f'review-asked {pull_request} {kind}')
        round_.count('review-asked', f'{pull_request} {kind}')
        return True
    elif code == 3:
        round_.count('review-ask-parked', pull_request)
    else:
        lines = err.strip().splitlines() or out.strip().splitlines() or ['']
        round_.count('review-ask-failed', f'{pull_request} {lines[-1][:passing.LINE_LIMIT]}')
    return False


def brief(pull_request, last, owner, items, review, who, at, ruling=False, watched=(), held=()):
    """The brief of the returning senior, up to the line on arming, which the caller adds. `items`
    are those that the lane waited for, and `review` the answered review that the lane waits
    for; with `ruling`, the lane waited for a ruling on `watched` and its body for `held`."""
    taken = ('Take each `Blocked on:` or `Blocked-by:` line that names only these out of the '
             'body.\n\n')
    if ruling:
        taken = ('Take each `Blocked on:` or `Blocked-by:` line that names only the body\'s '
                 'items out of the body.\n\n') if held else ''
    said_owner = (f'The owner line still names `{owner}`, whose session has ended. Take the line '
                  f'from it (`script/pull_request_body owner {pull_request} --from {owner} --to '
                  '<your owner>`).\n\n')
    if ruling:
        waited = (f". It waited for a ruling on {', '.join(watched)}, and each has a newer "
                  'trusted ruling.')
        if held:
            waited += f" Its body waited for {', '.join(held)}, and each has ended."
    if review is not None:
        text = f'{review} {pull_request}\n\n'
        if owner != 'none':
            text += said_owner
        if items:
            text += f"It waited for {', '.join(items)}, and each has merged or closed.\n\n"
            text += taken
        return text
    if last is None:
        left = (waited if ruling else
                f'. It waited for {", ".join(items)}, and each has merged or closed.' if items
                else ', and it has no open WAITING, STOP or Ask: line.')
        text = (f'The event is idle-lane on {pull_request}: no run of it is known on this host, '
                f'no edit, comment or review on it since {at}{left} No other session works on it '
                'on this host.\n\n')
    else:
        left = (waited if ruling else
                f". It waited for {', '.join(items)}, and each has merged or closed." if items
                else ' and left no open WAITING line, no STOP line and no open Ask:.')
        text = (f"The event is idle-lane on {pull_request}: its last {who}, {last['session']}, "
                f"ended at {last['ended']}{left} No other session works on it on this host.\n\n")
    if items:
        text += taken
    if owner != 'none':
        text += said_owner
    return text + (
        'Take the lane as `skills/queue/senior.md` says, read the specification, the comments and '
        'the branch, and go on from where it stands. End with the lane finished, handed off, or on '
        'a `WAITING` or `Ask:` line that names what it waits on. A lane that ends with none of '
        'these is returned at most twice in 24 hours.\n\n')


def prune(round_, passing):
    """Drop the times over 24 hours old from the key `idle`, and the empty lists and key."""
    day_ago = round_.clock() - datetime.timedelta(hours=24)
    kept = {}
    for key, times in round_.memory.pop('idle', {}).items():
        recent = [at for at in times if passing.parse_time(at) > day_ago]
        if recent:
            kept[key] = recent
    if kept:
        round_.memory['idle'] = kept


def ready_watch_targets(nodes, passing, sonnets, step, now):
    """The pull requests of `nodes`, in board order, that a pass may start a watch run for ("THE
    READY WATCH TARGETS")."""
    junior, fallback, stale = step.junior, step.fallback, step.stale
    host = junior.local_host().lower()
    quiet = datetime.timedelta(minutes=passing.STANDING_WATCH_MINUTES)
    found = []
    for node in nodes:
        pull_request = sonnets.pull_request_of(node)
        if step.round.fleet_skip(pull_request, node.get('body')):
            continue
        if node['isDraft'] is not False or node['isCrossRepository'] is not False:
            continue
        commits = node['commits']['nodes']
        commit = commits[0]['commit'] if commits else None
        if commit is None or node['mergeStateStatus'] != 'CLEAN':
            continue
        if stale.checks_running(commit) or step.unstarted.failed_checks(commit):
            continue
        if node['autoMergeRequest'] is not None or node['mergeQueueEntry'] is not None:
            continue
        if stale.is_held(node):
            continue
        body = node['body']
        owner = stale.parse_owner(body)
        if owner is None:
            continue
        if owner != 'none':
            matched = stale.OWNER_HOST.fullmatch(owner)
            if matched is not None and matched.group(1).lower() == host:
                states = [state for state in step.states if state.get('owner') == owner]
                if not states or any(state.get('status') != 'ended' for state in states):
                    continue
            elif not stale.remote_owner_state(owner, node, commit, now, junior.local_host())[1]:
                continue
        if not stale.wait_author_trusted(node['author']) or stale.edited_comment(node):
            continue
        if fallback.open_ask(node, stale.wait_author_trusted):
            continue
        line, _ = stale.waiting_state(stale.timed_events(node), body,
                                      node.get('lastEditedAt') or node['createdAt'])
        if stale.review_wait(line) is not None:
            continue
        if stale.names_itself(line, pull_request):
            continue
        if now - step.unstarted.last_progress(node, now) < quiet:
            continue
        found.append(pull_request)
    return found


def make_step(round_, passing, sonnets, states, ids, records):
    """The `Step` of `script/orchestrator_sonnets.py` that the functions here take, over the session
    states and the ledger."""
    junior = round_.junior
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    stale.load_review_trust = round_.review_trust
    step = sonnets.Step(round_, passing, junior.load_sonnet_fallback(), stale, None, None, None)
    step.states, step.ids, step.records = states, ids, records
    step.unstarted = junior.load_beside('orchestrator_unstarted', os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'orchestrator_unstarted.py'))
    return step


def ask_now(round_, passing, sonnets, state, kind, pull_request):
    """Queue the `kind` review of `pull_request` that the ended senior of the session state `state`
    waits for, by "THE REVIEWS" without lines 5 and 7: None once it is on the list, else why it is not. The
    line must stand on the pull request, posted since the senior started."""
    lane = state.get('pull_request')
    repository, _, number = pull_request.partition('#')
    if (pull_request.lower() != lane.lower() if lane
            else repository.lower() != str(state.get('issue')).partition('#')[0].lower()):
        return 'another-lane'
    junior = round_.junior
    ids, records = passing.ledger_agents(junior)
    senior = junior.ledger_record(ids, state['session'], records)
    if senior is None:
        return 'no-ledger-row'
    step = make_step(round_, passing, sonnets, passing.session_states(junior), ids, records)

    def read():
        head = round_.gh_read('api', f'repos/{repository}/pulls/{number}', '--jq', '.head.ref')
        node = dict(step.fallback.read(pull_request, round_.gh_read), number=int(number),
                    headRefName=head.strip(), repository={'nameWithOwner': repository})
        return node, review_due(node, passing, sonnets, step, round_.module.snapshot(), now=True)

    try:
        node, due = round_.read(read)
    except passing.ReadFailed as err:
        return f'github-failed {err}'
    if node['state'] != 'OPEN' or due is None or due[0] != kind or due[1] < state['started']:
        return 'review-not-due'
    if not ask_review(round_, passing, sonnets, step, node, *due, senior=senior['agent']):
        return 'review-not-asked'
    return None


def candidates(round_, passing, sonnets, report, free, limit, allowed):
    """The candidates for the idle lanes: `(candidates, stop, finish)`."""
    noop = lambda free, allowed: None
    prune(round_, passing)
    if any(note.startswith('github-failed') for note in round_.notes):
        return [], False, noop
    if not round_.room(free, limit, allowed):
        round_.count('idle-skipped', 'no-room')
        return [], False, noop
    junior = round_.junior
    age_of = passing.end_ages(junior, round_.module, round_.clock())
    try:
        states = passing.session_states(junior)
    except junior.Failure:
        # no ledger: a later step that needs the states says so
        return [], False, noop
    hours = datetime.timedelta(hours=passing.RETURN_HOURS)

    def senior_ended():
        return any(state.get('agent') in junior.LANE_ROLES and state.get('status') == 'ended'
                   and (ended := passing.parse_time(state.get('ended'))) is not None
                   and age_of(ended) <= hours for state in states)

    try:
        ids, records = passing.ledger_agents(junior)
    except junior.Failure:
        round_.count('return-ledger-unread')
        return [], senior_ended(), noop
    states = states + ended_subagents(junior, passing, records, states)
    step = make_step(round_, passing, sonnets, states, ids, records)
    fallback, stale = step.fallback, step.stale
    fresh = [fresh_subagent(junior, passing, records, states, round_.clock())]

    def judge(nodes):
        state = round_.module.snapshot()
        found, reviews = [], []
        for node in nodes:
            if node['isDraft'] is not True:
                continue
            review = review_due(node, passing, sonnets, step, state)
            if review is not None:
                reviews.append((node, *review))
            lane = None if fresh[0] else idle_lane(node, passing, sonnets, step, age_of, state)
            if isinstance(lane, tuple):
                found.append((node, *lane))
        ready = ready_watch_targets(nodes, passing, sonnets, step, round_.clock())

        def due_key(one):
            node, last = one[0], one[1]
            if last is not None:
                return (last['ended'], last['session'])
            return (last_touch(node), '')

        return (sorted(found, key=due_key),
                sorted(reviews, key=lambda one: one[2]), ready)

    try:
        nodes = round_.open_board(sonnets, stale)
        open_here = {sonnets.pull_request_of(node).lower() for node in nodes}
        drafts = [node for node in nodes if node['isDraft'] is True]
        due, reviews, ready = round_.read(judge, nodes)
        round_.ready_watches = ready
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return [], False, noop
    due = round_.ordered_by_work(due, lambda one: round_.pull_item(node=one[0]))
    reviews = round_.ordered_by_work(reviews, lambda one: round_.pull_item(node=one[0]))
    asked = round_.memory.get('review_asks', {})
    gone = set(asked) - {sonnets.pull_request_of(node).lower() for node in drafts}
    if gone:
        for key in gone:
            del asked[key]
        if not asked:
            del round_.memory['review_asks']
        round_.save()
    queued = set()
    for node, kind, at in reviews:
        if ask_review(round_, passing, sonnets, step, node, kind, at):
            queued.add(sonnets.pull_request_of(node).lower())
    # the list too: another caller may have queued one, and a dry run puts none on it
    queued.update(str(entry.get('pull_request')).lower()
                  for entry in round_.module.reviews(round_.module.snapshot()))
    day_ago = round_.clock() - datetime.timedelta(hours=24)
    counters = {'said': False, 'number': 0, 'closed': False}
    unowned = sum(1 for row in round_.module.snapshot()['rows']
                  if row.get('owner') == 'none' and round_.module.is_alive(row.get('pid')))
    candidates = []

    for item in due:
        def make_start(item=item):
            node, last, worktree, loose, items, review, ruling, wait_at, watched, held = item

            def start(free):
                pull_request = sonnets.pull_request_of(node)
                key = pull_request.lower()
                repository = node['repository']['nameWithOwner'].lower()
                if key in queued:
                    return 'settled'
                # before the limit, so that a lane that still waits is never noted `idle-held`
                if items:
                    if not ruling and any(item in open_here for item in items):
                        return 'settled'
                    try:
                        if ruling:
                            over = fallback.wait_ruling_end(watched, round_.item_end,
                                                            stale.wait_author_trusted, wait_at)
                            if over is not None and held:
                                closed = fallback.wait_end(held, round_.item_end,
                                                           stale.wait_author_trusted)
                                over = None if closed is None else max(over, closed)
                        else:
                            over = fallback.wait_end(items, round_.item_end,
                                                     stale.wait_author_trusted)
                    except passing.ReadFailed:
                        round_.count('idle-wait-unread', pull_request)
                        return 'settled'
                    if over is None:
                        return 'settled'
                if last is not None and passing.silent_twice(
                        junior, last, pull_request, round_.clock()):
                    round_.notes.append(f'idle-held {pull_request} (no event twice)')
                    counters['said'] = True
                    return 'settled'
                seniors = [at for at in passing.senior_starts(junior, pull_request, states)
                           if at > day_ago]
                if (len(round_.memory.get('idle', {}).get(key, [])) >= IDLE_RETURNS
                        or len(seniors) >= passing.RETURN_LIMIT):
                    round_.notes.append(f'idle-held {pull_request} (over the limit)')
                    counters['said'] = True
                    return 'settled'
                moving = {'session': '' if last is None else last['session'],
                          'pull_request': pull_request, 'worktree': worktree}
                try:
                    states_now = passing.session_states(junior)
                    records_now = passing.ledger_agents(junior)[1]
                except junior.Failure:
                    round_.count('return-ledger-unread')
                    counters['said'] = True
                    counters['closed'] = True
                    return 'stop'
                states_now += ended_subagents(junior, passing, records_now, states_now)
                if fresh_subagent(junior, passing, records_now, states_now, round_.clock()):
                    fresh[0] = True
                    counters['closed'] = True
                    return 'settled'
                if passing.lane_runs(junior, round_.module, round_.module.snapshot(), moving,
                                     states_now, ids, records):
                    return 'settled'
                if last is None:
                    parent = owner_agent(step, worktree) or 'none'
                elif who_of(last, junior) == 'junior':
                    parent = (junior.ledger_record(ids, last['session'], records).get('parent')
                              or 'none')
                else:
                    parent = junior.ledger_record(ids, last['session'], records)['agent']
                if parent == 'none' and (
                        round_.policy['per_owner'] - unowned - counters['number'] < 2):
                    round_.count('idle-owner-cap', pull_request)
                    return 'settled'
                try:
                    current = round_.read(
                        lambda: dict(node, **step.fallback.read(pull_request, round_.gh_read)))
                except passing.ReadFailed as err:
                    round_.count('idle-lane-unread', f'{pull_request} {err}')
                    counters['said'] = True
                    return 'settled'
                again = (idle_lane(current, passing, sonnets, step, age_of,
                                   round_.module.snapshot())
                         if current['state'] == 'OPEN' else None)
                if current['state'] != 'OPEN' or not isinstance(again, tuple) \
                        or again.items != items or (again.review is None) != (review is None):
                    return 'settled'
                if loose and not step.settle(worktree, repository, current):
                    round_.count('idle-loose', pull_request)
                    return 'settled'
                if round_.dry:
                    round_.count_start()
                    print(f'would return idle {pull_request}')
                    round_.started.append(f'would return idle {pull_request}')
                else:
                    text = brief(pull_request, again.last, stale.parse_owner(current['body']),
                                 items, review, who_of(again.last, junior)
                                 if again.last is not None else None, last_touch(current),
                                 ruling=again.ruling, watched=again.watched, held=again.held)
                    name = 'idle--' + pull_request.replace('/', '--').replace('#', '--') + '.md'
                    labels = [label['name'] for label in node['labels']['nodes']]
                    last_line = (passing.RETURN_MAY_NOT_ARM.format('needs-architect')
                                 if 'needs-architect' in labels else passing.RETURN_MAY_ARM)
                    path = round_.write_brief(name, text + last_line + '\n')
                    round_.memory.setdefault('idle', {}).setdefault(key, []).append(
                        passing.stamp(round_.clock()))
                    # `count_start` saves the attempt too, before anything starts
                    if round_.begin(['start', worktree, path, '--agent', 'senior-engineer',
                                     '--parent', parent, '--detach', '--pull-request',
                                     pull_request],
                                    round_.count_start(), 'idle', pull_request) != 'started':
                        counters['said'] = True
                        counters['closed'] = True
                        return 'stop'
                if parent == 'none':
                    counters['number'] += 1
                counters['said'] = True
                return 'started'
            return start

        def can_start(free):
            return not counters['closed']

        candidates.append(passing.candidate(round_.pull_item(node=item[0]), make_start(),
                                            can_start, kind='idle'))

    def finish(free, allowed):
        report(round_, passing, sonnets, step=step, nodes=nodes, age_of=age_of, listed=queued)
        if not counters['said']:
            round_.count('idle-skipped', 'subagent' if fresh[0] else 'none-due')

    return candidates, False, finish


def idle(round_, passing, sonnets, report, free, limit, allowed):
    """Ask for each review that is due, and start a senior for each idle lane that is due:
    `(free, allowed, stop)`, where `stop` ends the pass's new starts. `sonnets` is
    `script/orchestrator_sonnets.py` and `report` is `unstarted` of
    `script/orchestrator_unstarted.py` with this module bound to its `idle`; it writes the standing
    lanes to `standing.json`."""
    candidates_, stop, finish = candidates(round_, passing, sonnets, report, free, limit, allowed)
    places = round_.order_places(candidates_)
    free, allowed, stopped = round_.run_candidates(candidates_, free, limit, allowed, places)
    finish(free, allowed)
    return free, allowed, stop or stopped
