"""The step of a pass that names each idle lane that no pass moves, with the reason and the time at
which it last moved, on one comment.

`script/orchestrator_pass.py` imports this module in `Round.idle`, and `idle` of
`script/orchestrator_idle.py` calls `unstarted`; it is not a command. It runs after the reviews are
asked for and before the idle lanes start, over the board that `idle` read; there is no second read
of the board. An item of a wait of an Opus lane may be read here, once in a pass.

WHEN. The key `unstarted` of `pass.json` is `{'at': <time>}`, the last attempt. Under
`UNSTARTED_MINUTES` since it the step returns at once. The time is saved before the first call of
`gh`, so a failure rests too. A dry run ignores the rest and saves nothing.

WHICH. A lane is listed when every line below holds.

1. It is a draft, not from a fork, by an author that `stale.wait_author_trusted` accepts, with no
   label `needs-architect` or `needs-bench`, and no review of it is on the list.
2. Its last touch (`last_touch` of `script/orchestrator_idle.py`) is `UNSTARTED_HOURS` old.
3. No state that names the `owner` of its owner line has a running launcher, and `lane_runs` is
   false for it.
4. It has a reason, and its name matches `NAME`.

THE REASON. For an Opus lane (`opus_lane`): an owner other than `none` is an ended run, a run that
is gone and left no end, or a run that this host does not know, and a body may have no owner line;
with the owner `none` it is what `opus_refusal` gives, in words that quote no `WAITING` line. For
every other lane it is what `idle_lane` returns: a reason as it is; None is not listed; a lane with
items waits for them; a lane without items is listed only once `IDLE_RETURNS` starts of the idle
lanes, or `RETURN_LIMIT` senior starts, in 24 hours did not move it, since else a pass starts it. No
text of a comment, a body or a title goes into the comment.

THE COMMENT. The one open issue of `OWN_REPOSITORY` with the label `repo-ledger` holds it; any other
number of such issues is a failure. It is the first comment of the viewer that starts with
`HEADING`. With none, one is posted, unless there is no lane to list; with one of the same text,
nothing is written; else it is edited. The ledger issue is used because triage leaves it out
already, and an issue of its own would be triaged as work. A link goes through
`redirect.github.com`, so that the list adds no "mentioned" event to each pull request. At most
`UNSTARTED_ROWS` rows are shown.

THE WORDS. The pass notes `unstarted <n> on <repository>#<N>` after a write or an unchanged list,
and nothing with nothing to list and no comment. It counts `unstarted-failed (<message>)` for a
failed call of `gh`, after which it goes on with its starts. A dry run writes nothing, reads no
ledger and prints `unstarted <pull request> <hours>h <reason>` for each lane.

BUGS. The list is as old as the last pass that read the board, and a pass with no room, or with no
senior that ended here within `RETURN_HOURS`, reads none. Two hosts rewrite one comment in turn. A
lane whose owner works outside the launcher (a Claude Code session) is listed after 2 quiet hours.
An item of a wait may have ended since. A comment after the first 100 of the ledger issue is not
found, and a second one is posted. A lane is not listed while an older state with its owner has no
end, although its launcher is gone.

Name: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544: this module, `unstarted`,
`UNSTARTED_MINUTES`, `UNSTARTED_HOURS`, `UNSTARTED_ROWS`, `HEADING`, `NAME`, the key `unstarted` of
`pass.json` and the words `unstarted` and `unstarted-failed`.
"""

import datetime
import json
import re

# the rest between two attempts
UNSTARTED_MINUTES = 60
# how long a lane is quiet before it is listed
UNSTARTED_HOURS = 2
# the rows that the comment shows at most
UNSTARTED_ROWS = 200
HEADING = '## Lanes that no pass moves'
# a pull request's name that may go into the comment
NAME = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+#[0-9]+')
INTRODUCTION = """\
Open draft pull requests that nothing on the fleet's host works on and that no pass starts, oldest
first. A pass rewrites this list at most once an hour, when it changes. It is a report, not work
to claim: move a lane, or answer what holds it, and it leaves the list."""


def opus_reason(node, sonnets, step):
    """Why no pass has started the Opus lane `node`."""
    junior, stale = step.junior, step.stale
    owner = stale.parse_owner(node['body'])
    if owner is None:
        return 'its body has no owner line'
    if owner != 'none':
        holders = [state for state in step.states if state.get('owner') == owner]
        if any(state.get('status') == 'ended' for state in holders):
            return 'it needs a Claude Opus senior, and its owner line names an ended run'
        if holders:
            return 'its last run is gone and left no end'
        return 'its owner line names a run that this host does not know'
    reason = sonnets.opus_refusal(node, step.fallback, stale, junior.junior_state)
    if reason is None:
        return 'it waits for a Claude Opus senior'
    if reason.startswith('it waits on '):
        return 'its `WAITING` line still stands'
    return reason


def reason_of(node, passing, sonnets, idle, step, age_of, state):
    """Why no pass starts the lane `node`, or None for a lane that is not listed."""
    if sonnets.opus_lane(node, step.fallback, step.classes):
        return opus_reason(node, sonnets, step)
    lane = idle.idle_lane(node, passing, sonnets, step, age_of, state)
    if not isinstance(lane, tuple):
        return lane
    items = lane[2]
    if items:
        return 'it waits for ' + ', '.join(f'`{item}`' for item in items)
    key = sonnets.pull_request_of(node).lower()
    if len(step.round.memory.get('idle', {}).get(key, [])) >= idle.IDLE_RETURNS:
        return 'two starts in 24 hours did not move it'
    day_ago = step.round.clock() - datetime.timedelta(hours=24)
    starts = [at for at in passing.senior_starts(step.junior, key, step.states) if at > day_ago]
    if len(starts) >= passing.RETURN_LIMIT:
        return f'{passing.RETURN_LIMIT} senior starts in 24 hours did not move it'
    return None


def lanes(passing, sonnets, idle, step, nodes, age_of, listed):
    """`(touched, pull request, reason)` of each lane to list, the oldest first. `listed` holds the
    pull requests with a review on the list, in lower case."""
    junior, stale = step.junior, step.stale
    state = step.round.module.snapshot()
    quiet = datetime.timedelta(hours=UNSTARTED_HOURS)
    found = []
    for node in nodes:
        if (node['isDraft'] is not True or node['isCrossRepository'] is not False
                or any(label['name'] in ('needs-architect', 'needs-bench')
                       for label in node['labels']['nodes'])):
            continue
        pull_request = sonnets.pull_request_of(node)
        if not NAME.fullmatch(pull_request) or pull_request.lower() in listed:
            continue
        touched = passing.parse_time(idle.last_touch(node))
        if step.round.clock() - touched < quiet or not stale.wait_author_trusted(node['author']):
            continue
        owner = stale.parse_owner(node['body'])
        if owner not in (None, 'none') and any(
                one.get('owner') == owner and isinstance(one.get('session'), str)
                and junior.launcher_running(one['session']) for one in step.states):
            continue
        if passing.lane_runs(junior, step.round.module, state,
                             {'session': '', 'pull_request': pull_request, 'worktree': None},
                             step.states, step.ids, step.records):
            continue
        reason = reason_of(node, passing, sonnets, idle, step, age_of, state)
        if reason is not None:
            found.append((touched, pull_request, reason))
    return sorted(found)


def text_of(passing, found):
    """The comment over the lanes `found`, as `lanes` gives them."""
    if not found:
        return f'{HEADING}\n\n{INTRODUCTION}\n\nNone now.'
    rows = []
    for touched, pull_request, reason in found[:UNSTARTED_ROWS]:
        repository, number = pull_request.split('#')
        link = f'https://redirect.github.com/{repository}/pull/{number}'
        rows.append(f'| [{pull_request}]({link}) | {passing.stamp(touched)} | {reason} |')
    more = len(found) - len(rows)
    return '\n'.join([HEADING, '', INTRODUCTION, '',
                      '| pull request | last moved (UTC) | why no pass starts it |',
                      '|---|---|---|', *rows,
                      *(['', f'{more} more are not shown.'] if more else [])])


def ledger_query(repository):
    """The GraphQL query for the open ledger issues of `repository` and their comments."""
    owner, name = repository.split('/', 1)
    return (f'query{{repository(owner:{json.dumps(owner)},name:{json.dumps(name)}){{'
            'issues(states:OPEN,first:2,labels:["repo-ledger"]){'
            'nodes{number comments(first:100){nodes{databaseId body viewerDidAuthor}}}}}}')


def ledger_comment(out):
    """`(number, comment)` of the answer to `ledger_query`: the number of the one ledger issue, and
    `(databaseId, body)` of the comment of the list, or None."""
    nodes = json.loads(out)['data']['repository']['issues']['nodes']
    if len(nodes) != 1:
        raise ValueError(f'{len(nodes)} open issues with the label repo-ledger')
    number = nodes[0]['number']
    comment = next(((one['databaseId'], one['body']) for one in nodes[0]['comments']['nodes']
                    if one['viewerDidAuthor'] is True and one['body'].startswith(HEADING)), None)
    if type(number) is not int or (comment is not None and type(comment[0]) is not int):
        raise ValueError('the answer about the ledger is malformed')
    return number, comment


def write(round_, repository, found, text):
    """Bring the comment on the ledger issue of `repository` to `text`, and note it."""
    number, comment = round_.read(lambda: ledger_comment(round_.gh_read(
        'api', 'graphql', '-f', 'query=' + ledger_query(repository))))
    if comment is None:
        if not found:
            return
        round_.read(lambda: round_.gh_read(
            'api', '-X', 'POST', f'repos/{repository}/issues/{number}/comments', '-f',
            'body=' + text))
    elif comment[1].replace('\r\n', '\n').strip() != text.strip():
        round_.read(lambda: round_.gh_read(
            'api', '-X', 'PATCH', f'repos/{repository}/issues/comments/{comment[0]}', '-f',
            'body=' + text))
    round_.notes.append(f'unstarted {len(found)} on {repository}#{number}')


def unstarted(round_, passing, sonnets, idle, step, nodes, age_of, listed):
    """Name each lane of `nodes` that no pass moves. `idle` is `script/orchestrator_idle.py`, `step`
    the `Step` that it holds, and `listed` the pull requests with a review on the list, in lower
    case."""
    now = round_.clock()
    if not round_.dry:
        last = round_.memory.get('unstarted')
        if (last is not None and now - passing.parse_time(last['at'])
                < datetime.timedelta(minutes=UNSTARTED_MINUTES)):
            return
        round_.memory['unstarted'] = {'at': passing.stamp(now)}
        round_.save()
    try:
        found = round_.read(lanes, passing, sonnets, idle, step, nodes, age_of, listed)
        if round_.dry:
            for touched, pull_request, reason in found:
                hours = int((now - touched).total_seconds() // 3600)
                print(f'unstarted {pull_request} {hours}h {reason}')
            return
        write(round_, idle.OWN_REPOSITORY, found, text_of(passing, found))
    except passing.ReadFailed as err:
        round_.count('unstarted-failed', str(err))
