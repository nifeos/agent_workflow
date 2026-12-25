"""The step of a pass that starts the next senior of a lane whose senior ended with nothing to wait
for.

`script/orchestrator_pass.py` imports this module in `Round.idle` and calls `idle`; it is not a
command. It runs after the Claude seniors and before the sweep.

THE RULE. A pull request is due when every line below holds.

1. The board of `script/orchestrator_sonnets.py` gives it: an open draft of the two organizations,
   not from a fork, by an author that `wait_author_trusted` accepts.
2. It has no label of `HELD_LABELS`, nor `blocked` in `OWN_REPOSITORY` (elsewhere the stale workflow
   sets it, and lines 7 and 8 decide), and `opus_lane` is false for it, whatever `claude_seniors` is.
3. The last senior. A session state names the pull request when its `pull_request` is that one, in
   any case of letters, or when it has none and its `owner` is the one that the owner line names,
   which finds a senior that was started with `--issue`. The newest by `started` of the states of a
   lane role or a junior that name it is an ended lane role, with an `ended` time and an entry in
   the agent ledger, not on a Claude model and not stopped by `stop`.
4. There is a worktree: `Step.branch_worktree` of the branch, else the last senior's `worktree` when
   its state holds the `pull_request`; an `--issue` state names a shared checkout.
5. `lane_runs` is false for the last senior, asked again just before the start.
6. The owner line is `none`, or names the `owner` of states that name this pull request and have
   all ended. Any other owner holds the lane, and a body without an owner line is not due.
7. No comment that another account edited (`edited_comment` of `script/stale_lanes`), no trusted
   `STOP sonnet-fallback` line, and no trusted `Ask:` without a later ruling.
8. No wait and no hold: `stale.waiting_state` gives no line for the events newer than the last
   senior's start, with no body; no line of the body is a hold by `BLOCKER` (unless it names `none`
   or `nothing`) or by `HOLD_LINE` of `script/stale_lanes`.
9. The last senior ended between `RETURN_MINUTES` and `RETURN_HOURS` ago (`end_ages`), and the
   body's last edit and the newest comment or review are `RETURN_MINUTES` old, so that somebody who
   is taking the lane is not raced.
10. Fewer than `IDLE_RETURNS` starts of this step, and fewer than `RETURN_LIMIT` senior starts of
    any kind, in 24 hours. Over either, a pass notes `idle-held <pull request> (over the limit)`.

The step reads nothing from GitHub with no room for a start, after a `github-failed` of the same
pass, with no senior that ended here within `RETURN_HOURS`, or while the sweep runs: a sweep starts
seniors with `subagent`, which leaves no session state. It starts one Flash senior for each due
lane, oldest end first, and leaves the owner line, since an owner `none` that nobody follows would
hide the lane from the sweep. It writes the attempt to the key `idle` of `pass.json` before the
start, so a start that fails twice ends the loop for the day. A start that fails, is queued or times
out ends the new starts of the pass.

BUGS. A senior started with `--issue` that set the owner line to `none` is not found. A session
whose launcher died without writing its end is left to nifeos/agent_workflow#387. A senior that a
shepherd starts with `subagent` just before a pass is seen only by the owner line it writes. The two
starts are per host. A `WAITING` line that stands only in the body is not read.

Name: provisional, minted 2026-12-25 (UTC) in nifeos/agent_workflow#544: this module,
`IDLE_RETURNS`, `BLOCKER`, `names`, `last_senior`, `idle_lane`, `brief`, `idle`,
`pass-briefs/idle--<owner>--<repo>--<N>.md`, the key `idle` of `pass.json`, the brief's word
`idle-lane` and the words `idle`, `idle-held`, `idle-failed`, `idle-queued` and `idle-timeout`.
"""

import datetime
import os
import re

# the senior starts that this step makes on one pull request in 24 hours
IDLE_RETURNS = 2
# a body line that names a blocker, and what it names
BLOCKER = re.compile(r'[\s>*_-]*blocked[- ](?:on|by)[\s*_]*:(.*)', re.IGNORECASE)
HELD_LABELS = ('needs-architect', 'needs-bench', 'held-by-lane', 'held-for-red-trunk', 'security')
# the repository whose label `blocked` a person or an agent sets
OWN_REPOSITORY = 'nifeos/agent_workflow'


def names(state, key, owner):
    """Whether the session state `state` names the pull request `key`, in lower case, whose owner
    line names `owner` (line 3)."""
    pull_request = state.get('pull_request')
    if pull_request:
        return str(pull_request).lower() == key
    return owner not in (None, 'none') and state.get('owner') == owner


def last_senior(states, junior, key, owner):
    """The state of the last senior of `key`, or None (line 3)."""
    named = [state for state in states
             if state.get('agent') in (*junior.LANE_ROLES, junior.AGENT)
             and names(state, key, owner)]
    if not named:
        return None
    newest = max(named, key=lambda state: str(state.get('started') or ''))
    if (newest.get('agent') not in junior.LANE_ROLES or newest.get('status') != 'ended'
            or junior.load_provider_hold().parse_time(newest.get('ended')) is None):
        return None
    return newest


def held_by_body(body, stale):
    """Whether a line of `body` is a hold (line 8)."""
    for line in body.split('\n'):
        found = BLOCKER.match(line)
        if found is not None:
            if found[1].strip(' \t\r*_`.').lower() not in ('none', 'nothing'):
                return True
        elif stale.HOLD_LINE.match(line):
            return True
    return False


def idle_lane(node, passing, sonnets, step, age_of, state):
    """`(last senior, worktree)` when lines 1 to 9 hold for `node`, else None. `step` is a `Step`
    of `script/orchestrator_sonnets.py` that holds the session states and the ledger, `age_of` is
    what `end_ages` gives and `state` is the orchestrator's state."""
    junior, fallback, stale = step.junior, step.fallback, step.stale
    now = step.round.clock()
    wait = datetime.timedelta(minutes=passing.RETURN_MINUTES)
    if node['isDraft'] is not True or node['isCrossRepository'] is not False:
        return None
    body = node['body']
    repository = node['repository']['nameWithOwner'].lower()
    pull_request = sonnets.pull_request_of(node)
    key = pull_request.lower()
    labels = [label['name'] for label in node['labels']['nodes']]
    if (any(label in HELD_LABELS for label in labels)
            or ('blocked' in labels and repository == OWN_REPOSITORY)
            or sonnets.opus_lane(node, fallback, step.classes)):
        return None
    owner = stale.parse_owner(body)
    if owner is None:
        return None
    last = last_senior(step.states, junior, key, owner)
    if last is None:
        return None
    session, model = last.get('session'), last.get('model')
    if (not isinstance(session, str) or not re.fullmatch(junior.ANY_SESSION_FORM, session)
            or (isinstance(model, str) and model.startswith('claude-code/'))
            or junior.with_stop_mark(last).get('stopped_by')
            or step.ids.by_handle(step.records, session) is None):
        return None
    if owner != 'none':
        holders = [one for one in step.states
                   if one.get('owner') == owner and names(one, key, owner)]
        if not holders or any(one.get('status') != 'ended' for one in holders):
            return None
    ended = passing.parse_time(last['ended'])
    if not wait <= age_of(ended) <= datetime.timedelta(hours=passing.RETURN_HOURS):
        return None
    if held_by_body(body, stale) or not stale.wait_author_trusted(node['author']):
        return None
    touched = [node.get('lastEditedAt') or node['createdAt']]
    for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt')):
        touched += [one.get(time) for one in node[field]['nodes']]
    if any(now - passing.parse_time(at) < wait for at in touched if at is not None):
        return None
    if (stale.edited_comment(node)
            or fallback.newest_stop(node, stale.wait_author_trusted) is not None
            or fallback.open_ask(node, stale.wait_author_trusted)):
        return None
    started = str(last.get('started') or '')
    newer = [event for event in stale.timed_events(node) if (event[0] or '') > started]
    if stale.waiting_state(newer, '')[0] is not None:
        return None
    worktree = step.branch_worktree(repository, node['headRefName'])
    if worktree is None and last.get('pull_request'):
        found = last.get('worktree')
        worktree = found if isinstance(found, str) and os.path.isdir(found) else None
    if worktree is None:
        return None
    moving = {'session': session, 'pull_request': pull_request, 'worktree': worktree}
    if passing.lane_runs(junior, step.round.module, state, moving, step.states, step.ids,
                         step.records):
        return None
    return last, worktree


def brief(pull_request, last, owner):
    """The brief of the returning senior, up to the line on arming, which the caller adds."""
    text = (f"The event is idle-lane on {pull_request}: its last senior, {last['session']}, ended "
            f"at {last['ended']} and left no WAITING line, no STOP line and no open Ask:. No other "
            'session works on it on this host.\n\n')
    if owner != 'none':
        text += (f'The owner line still names `{owner}`, whose session has ended. Take the line '
                 f'from it (`script/pull_request_body owner {pull_request} --from {owner} --to '
                 '<your owner>`).\n\n')
    return text + (
        'Take the lane as `skills/queue/SKILL.md` says, read the specification, the comments and '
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


def idle(round_, passing, sonnets, free, limit, allowed):
    """Start a senior for each idle lane that is due: `(free, allowed, stop)`, where `stop` ends
    the pass's new starts. `sonnets` is `script/orchestrator_sonnets.py`."""
    prune(round_, passing)
    if (not round_.room(free, limit, allowed)
            or any(note.startswith('github-failed') for note in round_.notes)):
        return free, allowed, False
    junior = round_.junior
    age_of = passing.end_ages(junior, round_.module, round_.clock())
    try:
        states = passing.session_states(junior)
    except junior.Failure:
        # no ledger: a later step that needs the states says so
        return free, allowed, False
    hours = datetime.timedelta(hours=passing.RETURN_HOURS)
    if not any(state.get('agent') in junior.LANE_ROLES and state.get('status') == 'ended'
               and (ended := passing.parse_time(state.get('ended'))) is not None
               and age_of(ended) <= hours for state in states):
        return free, allowed, False
    try:
        ids, records = passing.ledger_agents(junior)
        if passing.sweep_runs(junior, round_.module, round_.module.snapshot(),
                              passing.previous_sweep(junior)):
            return free, allowed, False
    except junior.Failure:
        round_.count('return-ledger-unread')
        return free, allowed, True
    fallback = junior.load_sonnet_fallback()
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    triage = junior.load_repo_script('triage')
    stale.load_review_trust = lambda: (triage, triage.trust.load_review_trust(
        triage.config.load(), run=round_.gh_read))
    classes = junior.load_beside('senior_model', junior.SENIOR_MODEL_PATH)
    step = sonnets.Step(round_, passing, fallback, stale, classes, None, None)
    step.states, step.ids, step.records = states, ids, records

    def judge(nodes):
        state = round_.module.snapshot()
        found = []
        for node in nodes:
            lane = idle_lane(node, passing, sonnets, step, age_of, state)
            if lane is not None:
                found.append((node, *lane))
        return sorted(found, key=lambda one: (one[1]['ended'], one[1]['session']))

    try:
        due = round_.read(judge, sonnets.read_board(round_, passing, stale))
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return free, allowed, False
    day_ago = round_.clock() - datetime.timedelta(hours=24)
    for node, last, worktree in due:
        pull_request = sonnets.pull_request_of(node)
        key = pull_request.lower()
        seniors = [at for at in passing.senior_starts(junior, pull_request, states)
                   if at > day_ago]
        if (len(round_.memory.get('idle', {}).get(key, [])) >= IDLE_RETURNS
                or len(seniors) >= passing.RETURN_LIMIT):
            round_.notes.append(f'idle-held {pull_request} (over the limit)')
            continue
        if not round_.room(free, limit, allowed):
            continue
        moving = {'session': last['session'], 'pull_request': pull_request, 'worktree': worktree}
        if passing.lane_runs(junior, round_.module, round_.module.snapshot(), moving,
                             passing.session_states(junior), ids, records):
            continue
        if round_.dry:
            round_.count_start()
            print(f'would return idle {pull_request}')
            round_.started.append(f'would return idle {pull_request}')
        else:
            text = brief(pull_request, last, stale.parse_owner(node['body']))
            name = 'idle--' + pull_request.replace('/', '--').replace('#', '--') + '.md'
            path = round_.write_brief(name, text + passing.RETURN_MAY_ARM + '\n')
            round_.memory.setdefault('idle', {}).setdefault(key, []).append(
                passing.stamp(round_.clock()))
            parent = ids.by_handle(records, last['session'])['agent']
            # `count_start` saves the attempt too, before anything starts
            if round_.begin(['start', worktree, path, '--agent', 'senior-engineer', '--parent',
                             parent, '--detach', '--pull-request', pull_request],
                            round_.count_start(), 'idle', pull_request) != 'started':
                return free, allowed, True
        free -= 1
        if allowed is not None:
            allowed -= 1
    return free, allowed, False
