"""The proof that a lane may move to a Claude Sonnet senior.

`script/opencode_junior` imports this module through `load_sonnet_fallback()`; it is not a command.
It loads nothing and runs nothing by itself: the caller passes `run` (its `gh_read`) and the
functions of the other scripts.

THE PROOF. A Sonnet senior starts only from what the pull request itself shows. `read` makes one
GraphQL request for it, and `refusal` returns one line that says why no senior starts, or None.
The first rule that holds decides:

1. the node is null, or a field is missing: `the pull request cannot be read`;
2. it is not `OPEN`, or not a draft: `it is not an open draft`;
3. it comes from another repository (a fork), or a `WAITING` line by its author would not count:
   `its branch or its author is not ours`;
4. a list of it is longer than the nodes read: `it has more <field> than one read shows`;
5. the security refusal of `script/senior_model` gives a line: that line;
6. it carries `needs-architect` or `needs-bench`: `it waits on <label>`;
7. the first line of the body names no owner, or one other than `none`:
   `its owner line names <owner or nobody>`;
8. no comment by a trusted author has a line outside fenced code that is, with its surrounding
   spaces removed, exactly `STOP sonnet-fallback`: `no trusted STOP sonnet-fallback line`; a
   review, a quoted line and a list item never count;
9. no comment or review by an author that counts was edited last by another account that is not a
   member (`edited_comment` of `script/stale_lanes`): `another account edited a comment`;
10. the newest trusted comment that starts `Ask:` is newer than every trusted line that starts
   `Ruling:` and every trusted heading whose first word is `Ruling`: `an Ask: waits for its ruling`;
11. the state after the newest STOP is not one that starts: `it waits on <the line>`.

`script/stale_lanes` calls `stop_refusal`, rules 8 to 11, so that the sweep and the launcher read
one rule.

SHARED WITH THE OPUS SENIOR. `script/security_senior.py` proves a Claude Opus senior on a security
lane with the same functions: `open_refusal` (rules 1 to 4), `class_arguments` (what rule 5 reads),
`owner_refusal` (rules 6 and 7), `event_refusal` (rules 9 to 11), `open_ask` (rule 10), `lines`
and `_fields`. `script/orchestrator_idle.py` reads `read`, `newest_stop` and `open_ask` too.

WHO MAY WRITE THE STOP LINE. These repositories are public, so anyone can comment. A line counts
only when `wait_author_trusted` of `script/stale_lanes` accepts its author: a member of a trusted
organization, or a bot in `[trust] wait_bots`. The body is never read for the line, a line inside
fenced code never counts, and a longer line that merely begins with those words never counts.

ONE SENIOR, NOT TWO. `script/orchestrator pass` starts both kinds: a Flash senior after a junior's
end that nobody took, and the Sonnet senior of a lane that is due
(`script/orchestrator_sonnets.py`). Both want an owner of `none`, or make it. So rule 8 takes only
what that pass holds a Flash lane for (`why_held` in `script/orchestrator_pass.py`: a comment line
that, stripped, is the STOP, whoever wrote it, or over 100 comments), and the launcher refuses a
start while another senior runs or waits on the pull request (`refuse_sonnet_start`).

A STALE OR ANSWERED STOP. Rule 11 reads the events newer than the newest STOP, with an empty body,
through `stale_lanes.waiting_state`. With no `WAITING` line the senior starts. It starts too on an
answered plan or final review wait, since the returning senior is due, and on `junior <session>`
or `junior-start <session>` whose session has ended: a junior that the senior handed off leaves its
`junior-start` line as the newest wait when it ends. A hand-off that has not started has no session
state, so it is unknown and refused; one that continues an ended junior is refused by rule 7,
since the owner line names the junior. Everything else refuses: an unanswered review wait, a
running or unknown junior, and any other wait. A `Plan send-back` line changes nothing. A STOP that
a running Sonnet senior has answered is refused by rule 7 once that senior has taken the owner
line, and by the launcher's lock from the start until then.

Name: provisional, minted 2026-12-22 (UTC) in nifeos/agent_workflow#418, with its functions `read`,
`lines` and `refusal`. `newest_stop` and `stop_refusal`: provisional, minted 2026-12-23 (UTC) by
lane/451-seat-first. `open_refusal`, `class_arguments`, `owner_refusal` and `event_refusal`:
provisional, minted 2026-12-23 (UTC) in nifeos/agent_workflow#495. `open_ask`: provisional, minted
2026-12-25 (UTC) in nifeos/agent_workflow#544.
"""

import json
import re

STOP_LINE = 'STOP sonnet-fallback'
EDITED_COMMENT = 'another account edited a comment'
# The starts on one pull request that one host allows in START_HOURS hours.
START_LIMIT = 10
START_HOURS = 24
QUERY = (
    'query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name)'
    '{pullRequest(number:$number){state isDraft isCrossRepository body lastEditedAt createdAt '
    'author{__typename login} labels(first:100){totalCount nodes{name}} '
    'files(first:100){totalCount nodes{path}} '
    'closingIssuesReferences(first:20){totalCount nodes{number repository{nameWithOwner} '
    'labels(first:100){totalCount nodes{name}}}} '
    'comments(last:100){nodes{createdAt body author{__typename login} '
    'lastEditedAt editor{__typename login}}} '
    'reviews(last:100){nodes{submittedAt body author{__typename login} '
    'lastEditedAt editor{__typename login}}}}}}')
UNREADABLE = 'the pull request cannot be read'
WAITS_ON_A_PERSON = ('needs-architect', 'needs-bench')
JUNIOR_WAIT = re.compile(r'junior(?:-start)? (ses_[0-9a-f]{26})(?: on \S+)?')
RULING_HEADING = re.compile(r'#{1,6}\s+Ruling\b')


def read(pull_request, run):
    """The pull request node of `<owner>/<repo>#<N>`, from one GraphQL request. It raises what
    `run` raises, and KeyError, TypeError or ValueError on an answer of another shape."""
    repository, _, number = pull_request.partition('#')
    owner, _, name = repository.partition('/')
    out = run('api', 'graphql', '-f', 'owner=' + owner, '-f', 'name=' + name,
              '-F', 'number=' + number, '-f', 'query=' + QUERY)
    return json.loads(out)['data']['repository']['pullRequest']


def lines(text):
    """The lines of `text` outside fenced code, each with a trailing `\\r`, leading spaces and any
    leading `>`, `-` and `*` removed, by the rule of `waiting_line` in `script/stale_lanes`."""
    fenced = False
    for line in text.split('\n'):
        if line.endswith('\r'):
            line = line[:-1]
        if line.lstrip().startswith('```'):
            fenced = not fenced
            continue
        if not fenced:
            yield re.sub(r'^[\s>*-]*', '', line)


def stops(text):
    """Whether a line of `text` outside fenced code is STOP_LINE once its surrounding spaces are
    removed. A line behind `>`, `-` or `*` is not. Name: provisional, minted 2026-12-23 (UTC) in
    nifeos/agent_workflow#418."""
    fenced = False
    for line in text.split('\n'):
        if line.lstrip().startswith('```'):
            fenced = not fenced
        elif not fenced and line.strip() == STOP_LINE:
            return True
    return False


def _connection(node, field, *keys):
    """The `totalCount` and nodes of a connection, each node holding the string `keys`."""
    total, nodes = node[field]['totalCount'], node[field]['nodes']
    if not isinstance(total, int) or not isinstance(nodes, list):
        raise TypeError(field)
    for one in nodes:
        if not all(isinstance(one[key], str) for key in keys):
            raise TypeError(field)
    return total, nodes


def _fields(node):
    """`(labels, files, issues)` of `node`, each a `(totalCount, nodes)` pair; KeyError or
    TypeError when a field is missing."""
    node['state'], node['isDraft'], node['isCrossRepository']
    node['lastEditedAt'], node['createdAt'], node['author']
    if not isinstance(node['body'], str):
        raise TypeError('body')
    labels = _connection(node, 'labels', 'name')
    files = _connection(node, 'files', 'path')
    issues = _connection(node, 'closingIssuesReferences')
    for issue in issues[1]:
        if not isinstance(issue['number'], int) \
                or not isinstance(issue['repository']['nameWithOwner'], str):
            raise TypeError('closingIssuesReferences')
        _connection(issue, 'labels', 'name')
    for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt')):
        for one in node[field]['nodes']:
            one[time], one['body'], one['author']
    return labels, files, issues


def open_refusal(node, wait_trusted):
    """The line of rule 1, 2, 3 or 4 of "THE PROOF" for `node`, or None. The arguments are as
    `refusal` takes them."""
    try:
        labels, files, issues = _fields(node)
    except (KeyError, TypeError):
        return UNREADABLE
    if node['state'] != 'OPEN' or node['isDraft'] is not True:
        return 'it is not an open draft'
    if node['isCrossRepository'] is not False or not wait_trusted(node['author']):
        return 'its branch or its author is not ours'
    lists = [('labels', labels), ('files', files), ('closingIssuesReferences', issues)]
    lists += [('labels', _connection(issue, 'labels', 'name')) for issue in issues[1]]
    for field, (total, nodes) in lists:
        if total > len(nodes):
            return f'it has more {field} than one read shows'
    return None


def class_arguments(node, pull_request):
    """`(repository, body, labels, issues, issue_labels, paths)` of `node`, what the security test
    of `script/senior_model` reads; KeyError or TypeError when a field is missing."""
    labels, files, issues = _fields(node)
    return (pull_request.partition('#')[0], node['body'], [label['name'] for label in labels[1]],
            [(issue['repository']['nameWithOwner'], issue['number']) for issue in issues[1]],
            [label['name'] for issue in issues[1] for label in issue['labels']['nodes']],
            [one['path'] for one in files[1]])


def owner_refusal(node, stale):
    """The line of rule 6 or 7 of "THE PROOF" for `node`, or None."""
    names = [label['name'] for label in node['labels']['nodes']]
    for label in WAITS_ON_A_PERSON:
        if label in names:
            return f'it waits on {label}'
    owner = stale.parse_owner(node['body'])
    if owner != 'none':
        return f'its owner line names {owner or "nobody"}'
    return None


def refusal(node, pull_request, stale, wait_trusted, security, running):
    """One line that says why no Sonnet senior starts on `pull_request`, or None. `node` is what
    `read` gives, `stale` is the `stale_lanes` module, `wait_trusted(author)` says whether a line
    by a GraphQL author counts, `security` is `senior_model.security_refusal` and
    `running(session)` returns `running`, `ended` or `unknown`."""
    found = open_refusal(node, wait_trusted)
    if found is not None:
        return found
    repository, body, *rest = class_arguments(node, pull_request)
    found = security(repository, body, list(lines(body)), *rest)
    if found is not None:
        return found
    return owner_refusal(node, stale) or stop_refusal(node, stale, wait_trusted, running)


def newest_stop(node, wait_trusted):
    """The `createdAt` of the newest comment of `node` that `stops` and whose author
    `wait_trusted` accepts, or None. A null `createdAt` reads as `''`."""
    stopped = [comment['createdAt'] or ''
               for comment in (node.get('comments') or {}).get('nodes') or []
               if stops(comment['body'] or '') and wait_trusted(comment['author'])]
    return max(stopped) if stopped else None


def stop_refusal(node, stale, wait_trusted, running):
    """The line of rule 8, 9, 10 or 11 of "THE PROOF" for `node`, or None. The arguments are as
    `refusal` takes them."""
    newest = newest_stop(node, wait_trusted)
    if newest is None:
        return 'no trusted STOP sonnet-fallback line'
    return event_refusal(node, stale, wait_trusted, running, after=newest)


def open_ask(node, wait_trusted):
    """Whether rule 10 holds for `node`: the newest comment that starts `Ask:`, by an author that
    `wait_trusted` accepts, is newer than every such author's ruling. A review with no
    `submittedAt` is not read."""
    asks = []
    for comment in (node.get('comments') or {}).get('nodes') or []:
        first = next((line for line in lines(comment['body'] or '') if line), '')
        if first.startswith('Ask:') and wait_trusted(comment['author']):
            asks.append(comment['createdAt'] or '')
    if not asks:
        return False
    rulings = [one.get(time) or ''
               for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt'))
               for one in (node.get(field) or {}).get('nodes') or []
               if (field == 'comments' or one.get(time) is not None)
               and wait_trusted(one.get('author'))
               and any(line.startswith('Ruling:') or RULING_HEADING.match(line)
                       for line in lines(one.get('body') or ''))]
    return all(max(asks) > time for time in rulings)


def event_refusal(node, stale, wait_trusted, running, after='', body='', body_time=None):
    """The line of rule 9, 10 or 11 of "THE PROOF" for `node`, or None. Rule 11 reads the events
    newer than `after`, and `body` with `body_time`, its last edit, through `stale.waiting_state`.
    The other arguments are as `refusal` takes them."""
    if stale.edited_comment(node):
        return EDITED_COMMENT
    events = stale.timed_events(node)
    if open_ask(node, wait_trusted):
        return 'an Ask: waits for its ruling'
    line, answered = stale.waiting_state(
        [event for event in events if (event[0] or '') > after], body, body_time)
    if line is None or answered:
        return None
    junior = JUNIOR_WAIT.fullmatch(line)
    if junior and running(junior.group(1)) == 'ended':
        return None
    return f'it waits on {line}'
