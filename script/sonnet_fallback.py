"""The proof that a lane may move to its stronger engineer.

`script/opencode_junior` imports this module through `load_sonnet_fallback()`; it is not a command.
It loads nothing and runs nothing by itself: the caller passes `run` (its `gh_read`) and the
functions of the other scripts.

THE PROOF. A stronger engineer starts only from what the pull request itself shows. `read` reads
it ("THE FILES"), and `refusal` returns one line that says why no stronger engineer starts, or
None.
The first rule that holds decides:

1. the node is null, or a field is missing: `the pull request cannot be read`;
2. it is not `OPEN`, or not a draft: `it is not an open draft`;
3. it comes from another repository (a fork), or a `WAITING` line by its author would not count:
   `its branch or its author is not ours`;
4. a list of it is longer than the nodes read: `it has more <field> than one read shows`;
5. (the launcher refuses private security work first);
6. it carries `needs-bench` or `needs-owner`, which always refuse like `needs-bench`, or it carries
   `needs-architect` unless a labeler put that on after the trusted ruling of the newest trusted
   `Ask:` and no other account edited a comment: `it waits on <label>`;
7. the first line of the body names no owner, or one other than `none`:
   `its owner line names <owner or nobody>`;
8. no two trusted reviews of the same kind rejected the work (`stronger_lane`): `no two rejections
   of the same kind`, or `the stronger engineer was rejected twice; the pull request goes to calef
   as an Ask` when the lane is exhausted;
9. no comment or review by an author that counts was edited last by another account that is not a
   member (`edited_comment` of `script/stale_lanes`): `another account edited a comment`;
10. the newest trusted comment that starts `Ask:` is newer than every trusted line that starts
   `Ruling:` and every trusted heading whose first word is `Ruling`: `an Ask: waits for its ruling`;
11. the state after the event that made the lane due, after its takeover, after the ruling that
    followed an exhaustion, or after its last exhaustion is not one that starts: `it waits on <the
    line>`.

THE FILES. `read` makes one GraphQL request, and one more for each further page of 100 files, up to
MAXIMUM_FILES files, the most that GitHub lists for one pull request. The count is `changedFiles`,
since `totalCount` of the list stops at MAXIMUM_FILES too: `read` puts the larger of the two in
`totalCount`, so rule 4 refuses every list that is not whole. Over MAXIMUM_FILES it reads no further
page. A page with another head commit or another count than the first raises FILES_MOVED, and a page
that cannot be read raises what `run` raises; the callers refuse the start for both. The labels and
the closing issues are read once, and a longer list of them is refused by rule 4.

`script/stale_lanes` calls `stronger_refusal`, rules 8 to 11, so that the sweep and the launcher
read one rule.

THE LABELER HOLD. `ruled_labeler_hold` is true when `needs-architect` is on the pull request, the
newest trusted `Ask:` has a trusted ruling after it (`ask_ruled`), and the newest
`needs-architect` event among the last 100 `LABELED_EVENT` items of the query is by one of
`LABELER_LOGINS` and newer than that ruling. A provisional ruling counts, as any trusted `Ruling:`
line does in `open_ask`, and a first label by a labeler after the ruling counts too, since the
query reads only `LABELED_EVENT` items and cannot tell a first label from a relabel. An edited
comment still refuses it.

SHARED WITH THE OPUS SENIOR. `script/security_senior.py` proves a Claude Opus senior on a security
lane with the same functions: `open_refusal` (rules 1 to 4), `class_arguments` (what rule 5 reads),
`owner_refusal` (rules 6 and 7, and it takes `wait_trusted`), `event_refusal` (rules 9 to 11),
`open_ask` (rule 10), `lines` and `_fields`; no senior runs on Claude Opus now, and that proof and
its Opus caller go with nifeos/agent_workflow#867. `script/orchestrator_idle.py` reads `read`,
`stronger_lane`, `open_ask` and what "WHAT ENDS A WAIT" names too.

WHO MAY WRITE A REVIEW. These repositories are public, so anyone can comment. A review counts
only when `wait_author_trusted` of `script/stale_lanes` accepts the author of a comment, or
`review_author_trusted` accepts the author of a review: a member of a trusted organization, or a
bot in `[trust] wait_bots`. A plan review is a comment or a review whose first three lines open
`# Plan review of` or `# Plan re-review of` and whose one `**Verdict:**` line is `hand off after
the blocking items`; a final review opens `# Review of` and says `do not merge until the blocking
items are fixed`. A malformed review gives no verdict and does not count.

ONE SENIOR, NOT TWO. `script/orchestrator pass` starts both kinds: a Flash senior after a junior's
end that nobody took, and the stronger engineer of a lane that is due
(`script/orchestrator_sonnets.py`). Both want an owner of `none`, or make it. So rule 8 takes only
what that pass holds a Flash lane for (`why_held` in `script/orchestrator_pass.py`: two trusted
rejections of the same kind, or over 100 comments), and the launcher refuses a start while another
senior runs or waits on the pull request (`refuse_fallback_start`).

TWO REJECTIONS, THE TAKEOVER AND A RULING. `stronger_lane` counts two rejections of the same kind
apart: two plan reviews or two final reviews, in time order, including a repeat review that finds
only something new in a part the last fix did not touch. A plan review comment has no commit; a
final review counts when its submitted commit is the head. The lane is `due` from the second
rejection of a kind. The takeover is the oldest trusted model-choice comment (`Model choice for
stronger-engineer: `, or the older `senior-fallback` form) after the second rejection; while no
second rejection of a kind follows it the lane is `taken`. Two rejections of a kind after the
takeover make it `exhausted` at the second one, until a non-provisional trusted `Ruling:` after
that time starts a new allowance; the lane is `taken` from the ruling while no two rejections of a
kind follow it, and `exhausted` again at the second one after it. `posted_review_head` reads the
newest trusted posted review: a plan review comment is always on the head, and a final review is
on the head when its commit is the head; it is unanswered when no model-choice comment is at or
after its time. Rule 11 reads the events newer than the time of the state that made the lane
startable, with an empty body, through `stale_lanes.waiting_state`. With no `WAITING` line the
stronger engineer starts. It starts too on an answered plan or final review wait, since the
returning senior is due, and on `junior <session>` or `junior-start <session>` whose session has
ended: a junior that the senior handed off leaves its `junior-start` line as the newest wait when
it ends. It starts too on a named wait that has ended ("WHAT ENDS A WAIT"). A hand-off that has
not started has no session state, so it is unknown and refused, unless it was set aside because
its pull request does not exist: nothing will start that junior, so it counts as ended. One that
continues an ended junior is refused by rule 7, since the owner line names the junior. Everything
else refuses: an unanswered review wait, a running or unknown junior, and any other wait. A
`Plan send-back` line changes nothing. A takeover that a running stronger engineer has answered
is refused by rule 7 once that senior has taken the owner line, and by the launcher's lock from
the start until then.

WHAT ENDS A WAIT. A `WAITING` line that names items and nothing else refuses no Claude senior once
every item it names has ended and the body holds nothing that stands. `named_items` reads the text
of the line, and of a body line after the colon of `BLOCKER`. An item is a link to a pull request
or an issue of GitHub, `<owner>/<repo>#<N>` or `#<N>`. A run ID beside an item is left out. The
text holds the lane whatever GitHub says when it has a word outside `WAIT_WORDS`, no item, more
than `WAIT_ITEMS` or an item of another organization. The lane's own pull request beside other items
is dropped from the items of an ordinary wait and kept for a ruling wait; a wait naming only the
lane's own pull request is refused as `SELF_WAIT`. `body_items` reads the body, which holds the lane
on such a blocker line, on a body line that waits for a ruling, and on any other `HOLD_LINE` of
`script/stale_lanes`. Line and body name at most `WAIT_ITEMS` items together. `item_end` asks GitHub
for one item, one REST request. A pull request is over when it merged, and an issue when it closed
as completed by an account that `wait_trusted` accepts. A pull request closed without a merge, an
issue closed as not planned and an issue that another account closed keep the hold, since what
follows is a judgment. An item that cannot be read refuses too.

A wait for a ruling, a `WAITING` line with the word `ruling` beside its items, ends when each item
has a trusted comment newer than the wait line whose line starts `Ruling:` or is a `Ruling` heading.
A comment that starts `Ask:` never rules. A comment that another account edited last is no ruling,
as `altered` in `agents/repo-owner/scripts/trust.py` reads it. A provisional ruling and a bot that
`wait_author_trusted` accepts count. A ruling older than the wait line, or on an item that cannot be
read, holds the lane. A body `Blocked-by:` item beside a ruling wait still ends only when it merged
or closed as completed. A body line that waits for a ruling holds the lane.

The proofs load nothing and run nothing, so the reader of an item is on the node: `read` puts
`item_end` there, over the `run` that it was given, with `pull_request`. A pass puts its own reader
on each node of the board. A node with no `item_end`, as `script/stale_lanes` has, refuses every
such wait and reads nothing.

BUGS. An issue that a workflow closed, as `github-actions[bot]`, ends no wait; a trusted account
changes the line or closes the issue again. A new base branch that changes the list of files between
two pages, but neither the head commit nor the count, is not seen. A renamed file is read under its
new path alone, so a listed file that a pull request renames to a path that is not listed is not
seen. A labeler event older than the last 100 labeled events is not seen, so the hold stays. A
ruling on an item is read from its issue comments alone, not from its reviews. A wait line in the
body takes the time of the last body edit, so an edit after the ruling keeps the lane held. A
takeover comment older than the last 100 comments is not seen, as the STOP line was not.

Name: provisional, minted 2026-12-22 (UTC) in nifeos/agent_workflow#418, with its functions `read`,
`lines` and `refusal`. `newest_stop` and `stop_refusal`: provisional, minted 2026-12-23 (UTC) by
lane/451-seat-first. `open_refusal`, `class_arguments`, `owner_refusal` and `event_refusal`:
provisional, minted 2026-12-23 (UTC) in nifeos/agent_workflow#495. `open_ask`: provisional, minted
2026-12-25 (UTC) in nifeos/agent_workflow#544. `BLOCKER`, `WAIT_ITEMS`, `WAIT_WORDS`,
`named_items`, `body_items` and `wait_end`: provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#544, in `script/orchestrator_idle.py`. `item_end`, `ended_wait` and the keys
`item_end` and `pull_request` of a node: provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#544. `item_state`: provisional, minted 2026-12-28 (UTC) in
nifeos/agent_workflow#689. `MAXIMUM_FILES`, `FILES_MOVED`, `FILES_QUERY`, `pull_request_node` and
`add_files`: provisional, minted 2026-12-28 (UTC) in nifeos/agent_workflow#789. `LABELER_LOGINS`,
`labeler_login`, `ask_ruled` and `ruled_labeler_hold`: provisional, minted 2026-12-29 (UTC) in
nifeos/agent_workflow#964. `SELF_WAIT`, `EDITORS_QUERY`, `is_ruling_wait`, `waits_for_itself`,
`parse_time`, `item_ruling`, `wait_ruling_end`, `wait_time`, the `line_time` argument of
`ended_wait` and the `ruling` argument of `item_state` and `item_end`: provisional, minted
2026-12-30 (UTC) by lane/1072-end-wait-ruling-and-self-pr in nifeos/agent_workflow#1072.
`VERDICT`, `AS_IS` and `review_commit`: provisional, minted 2027-01-02 (UTC) by
lane/769-senior-start-limit in nifeos/agent_workflow#769. `PLAN_HEADERS`, `FINAL_HEADERS`,
`PLAN_REJECT`, `FINAL_REJECT`, `TAKEOVER_PREFIXES`, `ENGINEER_CHOICE_PREFIXES`, `CAPABILITY`,
`verdict_of`, `rejections`, `newest_choice`, `takeover_time`, `newest_ruling`, `stronger_lane`,
`stronger_refusal` and `posted_review_head`: provisional, minted 2027-01-02 (UTC) by
lane/1164-stronger-engineer in nifeos/agent_workflow#1164.
"""

import datetime
import functools
import json
import re

EDITED_COMMENT = 'another account edited a comment'
# The starts on one pull request that one host allows in START_HOURS hours.
START_LIMIT = 10
START_HOURS = 24
# The headings that open a plan or final review, and their rejecting verdicts.
PLAN_HEADERS = ('# Plan review of', '# Plan re-review of')
FINAL_HEADERS = ('# Review of',)
PLAN_REJECT = 'hand off after the blocking items'
FINAL_REJECT = 'do not merge until the blocking items are fixed'
# The comments that mark a takeover, and a senior's start on the lane.
TAKEOVER_PREFIXES = ('Model choice for stronger-engineer: ',
                     'Model choice for senior-fallback: ')
ENGINEER_CHOICE_PREFIXES = ('Model choice for stronger-engineer: ',
                            'Model choice for senior-fallback: ',
                            'Model choice for senior-engineer: ',
                            'Model choice for lane: ',
                            'The stronger engineer cannot answer: ')
CAPABILITY = 'stronger-engineer'
VERDICT = re.compile(r'^\*\*Verdict:\*\*(.*)$', re.MULTILINE)
AS_IS = 'merge as is'
QUERY = (
    'query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name)'
    '{pullRequest(number:$number){state isDraft isCrossRepository body lastEditedAt createdAt '
    'author{__typename login} labels(first:100){totalCount nodes{name}} '
    'headRefOid changedFiles '
    'files(first:100){totalCount pageInfo{hasNextPage endCursor} nodes{path}} '
    'closingIssuesReferences(first:20){totalCount nodes{number repository{nameWithOwner} '
    'labels(first:100){totalCount nodes{name}}}} '
    'comments(last:100){nodes{createdAt body author{__typename login} '
    'lastEditedAt editor{__typename login}}} '
    'reviews(last:100){nodes{submittedAt body author{__typename login} '
    'lastEditedAt editor{__typename login} state commit{oid}}} '
    'timelineItems(last:100,itemTypes:[LABELED_EVENT]){nodes{... on LabeledEvent{createdAt '
    'actor{__typename login} label{name}}}}}}}')
# one further page of the files
FILES_QUERY = (
    'query($owner:String!,$name:String!,$number:Int!,$after:String!)'
    '{repository(owner:$owner,name:$name){pullRequest(number:$number){headRefOid changedFiles '
    'files(first:100,after:$after){pageInfo{hasNextPage endCursor} nodes{path}}}}}')
# the most files that GitHub lists for one pull request
MAXIMUM_FILES = 3000
FILES_MOVED = 'its head commit or its count of files changed while its files were read'
UNREADABLE = 'the pull request cannot be read'
LABELER_LOGINS = frozenset(('github-actions[bot]', 'nife-smelter[bot]'))
JUNIOR_WAIT = re.compile(r'junior(?:-start)? (ses_[0-9a-f]{26})(?: on \S+)?')
RULING_HEADING = re.compile(r'#{1,6}\s+Ruling\b')
# a body line that names a blocker, and what it names
BLOCKER = re.compile(r'[\s>*_-]*blocked[- ](?:on|by)[\s*_]*:(.*)', re.IGNORECASE)
# the most items that one lane may wait for
WAIT_ITEMS = 10
# the words that a wait may hold beside its items and still name nothing else
WAIT_WORDS = frozenset(
    'on the a its merge merges merged merging to into main of and until land lands landing landed '
    'close closes closed closing pull request pr issue ruling'.split())
# a WAITING line that waits only on its own pull request
SELF_WAIT = 'a WAITING line waits on its own pull request'
# the author, last editor and text of each comment of an item
EDITORS_QUERY = (
    'query($ids: [ID!]!) { nodes(ids: $ids) { id ... on Comment { body lastEditedAt '
    'author { __typename login } editor { __typename login } } } }')


def read(pull_request, run):
    """The pull request node of `<owner>/<repo>#<N>`, with every page of its files ("THE FILES"),
    and with `item_end` and `pull_request` ("WHAT ENDS A WAIT"). It raises what `run` raises, and
    KeyError, TypeError or ValueError on an answer of another shape, or with FILES_MOVED."""
    node = pull_request_node(pull_request, run, QUERY)
    if isinstance(node, dict):
        if isinstance(node.get('files'), dict):
            add_files(node, lambda after: pull_request_node(pull_request, run, FILES_QUERY, after))
        node['item_end'] = functools.partial(item_end, run)
        node['pull_request'] = pull_request
    return node


def review_commit(review):
    """The commit OID of the review `review`, or None. Name: provisional, minted 2027-01-02 (UTC)
    by lane/769-senior-start-limit."""
    commit = review.get('commit') if isinstance(review, dict) else None
    if isinstance(commit, dict):
        commit = commit.get('oid')
    return commit if isinstance(commit, str) else None


def verdict_of(body, headers):
    """The verdict of the review `body` whose first three lines open with a heading in `headers`
    and that has exactly one `**Verdict:**` line, stripped of surrounding spaces and of one
    trailing full stop, else None. Name: provisional, minted 2027-01-02 (UTC) by
    lane/1164-stronger-engineer in nifeos/agent_workflow#1164."""
    text = body if isinstance(body, str) else ''
    if not any(line.lstrip().startswith(headers) for line in text.splitlines()[:3]):
        return None
    verdicts = VERDICT.findall(text)
    if len(verdicts) != 1:
        return None
    return verdicts[0].strip().removesuffix('.')


def rejections(node, wait_trusted, review_trusted):
    """`(plan, final)`: the trusted rejecting reviews of `node`, each a list of `(time, url)`
    sorted by time. A comment counts when `wait_trusted` accepts its author and its `createdAt`
    is a non-empty string; a review counts when `review_trusted` accepts its author and its
    `submittedAt` is a non-empty string. Its state is not read, so a dismissed rejection still
    counts. Name: provisional, minted 2027-01-02 (UTC) by lane/1164-stronger-engineer in
    nifeos/agent_workflow#1164."""
    plan, final = [], []

    def add(entry, when, author, trusted):
        if not isinstance(when, str) or not when or not trusted(author):
            return
        body = entry.get('body')
        url = entry.get('url') if isinstance(entry.get('url'), str) else ''
        if verdict_of(body, PLAN_HEADERS) == PLAN_REJECT:
            plan.append((when, url))
        if verdict_of(body, FINAL_HEADERS) == FINAL_REJECT:
            final.append((when, url))

    for comment in (node.get('comments') or {}).get('nodes') or []:
        add(comment, comment['createdAt'], comment['author'], wait_trusted)
    for review in (node.get('reviews') or {}).get('nodes') or []:
        add(review, review['submittedAt'], review['author'], review_trusted)
    plan.sort(key=lambda one: one[0])
    final.sort(key=lambda one: one[0])
    return plan, final


def _first_line(text):
    return next((line for line in lines(text or '') if line), '')


def newest_choice(node, wait_trusted):
    """The newest `createdAt` among the comments of `node` that `wait_trusted` accepts and whose
    first non-empty line starts with a prefix in `ENGINEER_CHOICE_PREFIXES`, or `''`. Name:
    provisional, minted 2027-01-02 (UTC) by lane/1164-stronger-engineer in
    nifeos/agent_workflow#1164."""
    found = [comment['createdAt'] or ''
             for comment in (node.get('comments') or {}).get('nodes') or []
             if wait_trusted(comment['author'])
             and _first_line(comment.get('body')).startswith(ENGINEER_CHOICE_PREFIXES)]
    return max(found) if found else ''


def takeover_time(node, wait_trusted, due_time):
    """The oldest `createdAt` among the comments of `node` that `wait_trusted` accepts, whose
    first non-empty line starts with a prefix in `TAKEOVER_PREFIXES` and whose time is later than
    `due_time`, else None. It reads `comments(last:100)` (BUGS). Name: provisional, minted
    2027-01-02 (UTC) by lane/1164-stronger-engineer in nifeos/agent_workflow#1164."""
    found = [comment['createdAt']
             for comment in (node.get('comments') or {}).get('nodes') or []
             if isinstance(comment.get('createdAt'), str) and comment['createdAt']
             and comment['createdAt'] > due_time
             and wait_trusted(comment['author'])
             and _first_line(comment.get('body')).startswith(TAKEOVER_PREFIXES)]
    return min(found) if found else None


def newest_ruling(node, wait_trusted, after):
    """The newest time among the trusted comments and reviews of `node` (a review only when its
    `submittedAt` is a non-empty string) that carry a `Ruling:` line or a `RULING_HEADING` and
    are later than `after`, else None. An entry whose ruling lines hold `(provisional)` is
    ignored. Name: provisional, minted 2027-01-02 (UTC) by lane/1164-stronger-engineer in
    nifeos/agent_workflow#1164."""
    found = []
    for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt')):
        for entry in (node.get(field) or {}).get('nodes') or []:
            when = entry.get(time)
            if not isinstance(when, str) or not when or when <= after:
                continue
            if field == 'reviews' and not when:
                continue
            if not wait_trusted(entry.get('author')):
                continue
            ruling = [line for line in lines(entry.get('body') or '')
                      if line.startswith('Ruling:') or RULING_HEADING.match(line)]
            if not ruling or any('(provisional)' in line for line in ruling):
                continue
            found.append(when)
    return max(found) if found else None


def stronger_lane(node, wait_trusted, review_trusted):
    """`(state, since)` of the stronger engineer on `node`: `(None, '')` when no two reviews of
    one kind rejected the work; `('due', time)` from the second rejection of a kind;
    `('taken', time)` after a takeover (the oldest model-choice comment after that rejection)
    while no two rejections of a kind follow it; `('exhausted', time)` at a second rejection of
    a kind after the takeover, or after a non-provisional ruling that followed an exhaustion,
    until another such ruling starts a new allowance. Name: provisional, minted 2027-01-02 (UTC)
    by lane/1164-stronger-engineer in nifeos/agent_workflow#1164."""
    plan, final = rejections(node, wait_trusted, review_trusted)
    moments = [pairs[1][0] for pairs in (plan, final) if len(pairs) >= 2]
    if not moments:
        return None, ''
    due_time = min(moments)
    takeover = takeover_time(node, wait_trusted, due_time)
    if takeover is None:
        return 'due', due_time
    after_plan = [t for t, _url in plan if t > takeover]
    after_final = [t for t, _url in final if t > takeover]
    later = [times[1] for times in (after_plan, after_final) if len(times) >= 2]
    if not later:
        return 'taken', takeover
    exhausted_time = min(later)
    ruling = newest_ruling(node, wait_trusted, exhausted_time)
    if ruling is None:
        return 'exhausted', exhausted_time
    r_plan = [t for t, _url in plan if t > ruling]
    r_final = [t for t, _url in final if t > ruling]
    again = [times[1] for times in (r_plan, r_final) if len(times) >= 2]
    if not again:
        return 'taken', ruling
    return 'exhausted', min(again)


def stronger_refusal(node, stale, wait_trusted, running, review_trusted):
    """The line of rule 8 of "THE PROOF" for `node`, or None: `no two rejections of the same
    kind`, or the exhausted line, or `event_refusal` after the event that made the lane due.
    Name: provisional, minted 2027-01-02 (UTC) by lane/1164-stronger-engineer in
    nifeos/agent_workflow#1164."""
    state, since = stronger_lane(node, wait_trusted, review_trusted)
    if state is None:
        return 'no two rejections of the same kind'
    if state == 'exhausted':
        return 'the stronger engineer was rejected twice; the pull request goes to calef as an Ask'
    return event_refusal(node, stale, wait_trusted, running, after=since)


def posted_review_head(node, wait_trusted, review_trusted):
    """The head commit OID of `node` when its newest trusted posted review is unanswered and on
    the current head, else None. A plan review comment is always on the head; a final review is
    on the head when its submitted commit is the head. A pending or dismissed review does not
    count, and any verdict counts. A model-choice comment at or after the review answers it.
    Name: provisional, minted 2027-01-02 (UTC) by lane/1164-stronger-engineer in
    nifeos/agent_workflow#1164."""
    if not isinstance(node, dict):
        return None
    head = node.get('headRefOid')
    if not isinstance(head, str) or not re.fullmatch(r'[0-9a-fA-F]{40}', head):
        return None
    found = []
    for comment in (node.get('comments') or {}).get('nodes') or []:
        if not isinstance(comment, dict):
            continue
        when = comment.get('createdAt')
        if not isinstance(when, str) or not when:
            continue
        if verdict_of(comment.get('body'), PLAN_HEADERS) is None:
            continue
        if wait_trusted(comment.get('author')):
            found.append((when, True))
    for review in (node.get('reviews') or {}).get('nodes') or []:
        if not isinstance(review, dict):
            continue
        when = review.get('submittedAt')
        if not isinstance(when, str) or not when:
            continue
        if str(review.get('state') or '').upper() in ('PENDING', 'DISMISSED'):
            continue
        if verdict_of(review.get('body'), FINAL_HEADERS) is None:
            continue
        if review_trusted(review.get('author')):
            found.append((when, review_commit(review) == head))
    if not found:
        return None
    newest_time, on_head = max(found, key=lambda one: one[0])
    if not on_head:
        return None
    if newest_time <= newest_choice(node, wait_trusted):
        return None
    return head


def pull_request_node(pull_request, run, query, after=None):
    """The pull request node that `query` gives for `<owner>/<repo>#<N>`, of the page after the
    cursor `after` when it is given."""
    repository, _, number = pull_request.partition('#')
    owner, _, name = repository.partition('/')
    page = [] if after is None else ['-f', 'after=' + after]
    out = run('api', 'graphql', '-f', 'owner=' + owner, '-f', 'name=' + name,
              '-F', 'number=' + number, *page, '-f', 'query=' + query)
    return json.loads(out)['data']['repository']['pullRequest']


def add_files(node, page_after):
    """Put the files of every further page on `node`, and their count in `totalCount` ("THE
    FILES"). `page_after(cursor)` gives the node of one page."""
    files = node['files']
    files['totalCount'] = count = max(files['totalCount'], node.get('changedFiles') or 0)
    info = files.get('pageInfo') or {}
    while info.get('hasNextPage') and count <= MAXIMUM_FILES:
        page = page_after(info['endCursor'])
        found = page['files']['nodes']
        if any(page[key] != node[key] for key in ('headRefOid', 'changedFiles')) \
                or len(files['nodes']) + len(found) > count:
            raise ValueError(FILES_MOVED)
        if not found:
            # rule 4 refuses the short list
            return
        files['nodes'] += found
        info = page['files']['pageInfo']


def _items_and_words(text, repository):
    """`(found, words)` of the wait `text`: the items as lower-case `<owner>/<repo>#<N>`, and the
    lower-case words beside them after links, items and run IDs are removed."""
    found = set()

    def take(match):
        found.add(f'{match[1] or repository}#{match[2]}'.lower())
        return ' '

    for form in (r'https://github\.com/([\w.-]+/[\w.-]+)/(?:pull|issues)/([0-9]+)',
                 r'([\w.-]+/[\w.-]+)#([0-9]+)', r'()#([0-9]+)'):
        text = re.sub(form, take, text)
    text = re.sub(r'(?:[\w.-]+/[\w.-]+:)?\b[0-9]{6,}\b', ' ', text)
    return found, [word.lower() for word in re.split(r'\W+', text) if word]


def named_items(text, repository, key, stale):
    """The items that `text` waits for, as a sorted tuple of `<owner>/<repo>#<N>` in lower case, or
    None when `text` holds the lane whatever GitHub says. A bare `#<N>` is of `repository`, and
    `key` is the lane itself ("WHAT ENDS A WAIT")."""
    found, words = _items_and_words(text, repository)
    if any(word not in WAIT_WORDS for word in words):
        return None
    if 'ruling' not in words:
        found.discard(key)
    if (not found or len(found) > WAIT_ITEMS
            or any(item.split('/')[0] not in stale.ORGS for item in found)):
        return None
    return tuple(sorted(found))


def is_ruling_wait(text, repository):
    """True when the words of the wait `text` include `ruling`."""
    return 'ruling' in _items_and_words(text, repository)[1]


def waits_for_itself(text, repository, key, stale):
    """True when the wait `text` names the lane itself as its only item and is no ruling wait."""
    names_itself = getattr(stale, 'names_itself', None)
    if names_itself is not None and names_itself(text, key):
        return True
    found, words = _items_and_words(text, repository)
    return (key in found and not (found - {key}) and 'ruling' not in words
            and all(word in WAIT_WORDS for word in words))


def parse_time(value):
    """The aware time of the ISO 8601 string `value`, or None when it is not one."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None


def _login(node):
    """The login of a GraphQL or REST account, with a bot's `[bot]` suffix, or None."""
    if not isinstance(node, dict):
        return None
    login = node.get('login')
    if not isinstance(login, str):
        return None
    if node.get('__typename') == 'Bot' and not login.endswith('[bot]'):
        login += '[bot]'
    return login


def body_items(body, repository, key, stale):
    """The items of every `BLOCKER` line of `body` together, `()` when there is none, or None when
    a line of `body` holds the lane whatever GitHub says."""
    items = set()
    for line in body.split('\n'):
        found = BLOCKER.match(line)
        if found is not None:
            if found[1].strip(' \t\r*_`.').lower() not in ('none', 'nothing'):
                named = named_items(found[1], repository, key, stale)
                if named is None or is_ruling_wait(found[1], repository):
                    return None
                items.update(named)
        elif stale.HOLD_LINE.match(line):
            return None
    return tuple(sorted(items))


def item_ruling(run, item, wait_trusted):
    """The aware time of the newest trusted ruling on `item`, `<owner>/<repo>#<N>`, from its issue
    comments, or None ("WHAT ENDS A WAIT"). A comment counts when `wait_trusted` accepts its
    author, its first non-empty line is no `Ask:`, it has a `Ruling:` line or a `Ruling` heading,
    and its last editor, when edited, is its author or an account `wait_trusted` accepts. It
    raises what `run` and `wait_trusted` raise, and ValueError on an answer of another shape."""
    repository, _, number = item.partition('#')
    answer = json.loads(run('api', '--paginate', '--slurp',
                            f'repos/{repository}/issues/{number}/comments?per_page=100'))
    if not isinstance(answer, list):
        raise ValueError('the comments are malformed')
    candidates = []
    for page in answer:
        if not isinstance(page, list):
            raise ValueError('the comments are malformed')
        for comment in page:
            if not isinstance(comment, dict):
                continue
            body, created = comment.get('body'), comment.get('created_at')
            if not isinstance(body, str) or not isinstance(created, str):
                continue
            if not wait_trusted(comment.get('user')):
                continue
            text = list(lines(body))
            first = next((line for line in text if line), '')
            if first.startswith('Ask:'):
                continue
            if not any(line.startswith('Ruling:') or RULING_HEADING.match(line)
                       for line in text):
                continue
            moment = parse_time(created)
            if moment is not None:
                candidates.append((comment, moment))
    if not candidates:
        return None
    ids = []
    for comment, _moment in candidates:
        node_id = comment.get('node_id')
        if not isinstance(node_id, str):
            raise ValueError('a comment has no node ID')
        ids.append(node_id)
    records = {}
    for start in range(0, len(ids), 100):
        asked = ids[start:start + 100]
        out = run('api', 'graphql',
                  *(word for one in asked for word in ('-f', f'ids[]={one}')),
                  '-f', 'query=' + EDITORS_QUERY, '--jq', '.data.nodes')
        found = json.loads(out)
        if not isinstance(found, list):
            raise ValueError('the edit record is malformed')
        for one in found:
            if not isinstance(one, dict):
                raise ValueError('the edit record is malformed')
            if isinstance(one.get('id'), str):
                records[one['id']] = one
        if any(one not in records for one in asked):
            raise ValueError('a comment has no edit record')
    times = []
    for (comment, moment), node_id in zip(candidates, ids):
        record = records[node_id]
        if record.get('lastEditedAt') is not None:
            editor = record.get('editor')
            if _login(editor) != _login(comment.get('user')) and not wait_trusted(editor):
                continue
        times.append(moment)
    return max(times) if times else None


def item_state(run, item, wait_trusted, ruling=False):
    """`(closed, end)` for `item`, `<owner>/<repo>#<N>`, from one REST request, or with `ruling`
    the time of its newest trusted ruling from its issue comments ("WHAT ENDS A WAIT"): `closed`
    is whether its state is `closed`, and `end` is the aware time at which it ended, or None
    while it holds or when it closed without ending its wait. It raises what `run` and
    `wait_trusted` raise, and KeyError, TypeError or ValueError on an answer of another shape."""
    if ruling:
        return False, item_ruling(run, item, wait_trusted)
    repository, _, number = item.partition('#')
    answer = json.loads(run('api', f'repos/{repository}/issues/{number}'))
    closed = answer['state'] == 'closed'
    if not closed:
        return False, None
    if 'pull_request' in answer:
        at = answer['pull_request']['merged_at']
    elif answer['state_reason'] == 'completed' and wait_trusted(answer['closed_by']):
        at = answer['closed_at']
    else:
        return True, None
    return True, None if at is None else datetime.datetime.fromisoformat(at.replace('Z', '+00:00'))


def item_end(run, item, wait_trusted, ruling=False):
    """The aware time at which `item`, `<owner>/<repo>#<N>`, ended, or None while it holds, from
    one REST request, or with `ruling` the time of its newest trusted ruling ("WHAT ENDS A
    WAIT"). It raises what `run` and `wait_trusted` raise, and KeyError, TypeError or ValueError
    on an answer of another shape."""
    return item_state(run, item, wait_trusted, ruling)[1]


def wait_end(items, item_end, wait_trusted):
    """The newest time at which one of `items` ended, or None when one still holds, or when there
    are none. `item_end(item, wait_trusted)` gives the end of one."""
    newest = None
    for item in items:
        ended = item_end(item, wait_trusted)
        if ended is None:
            return None
        newest = ended if newest is None else max(newest, ended)
    return newest


def wait_ruling_end(items, item_end, wait_trusted, since):
    """The newest aware time at which one of `items` got a trusted ruling newer than `since`
    (an ISO time string), or None when one has no newer ruling or `since` is no time."""
    moment = parse_time(since)
    if moment is None or not items:
        return None
    newest = None
    for item in items:
        ruled = item_end(item, wait_trusted, True)
        if ruled is None or ruled <= moment:
            return None
        newest = ruled if newest is None else max(newest, ruled)
    return newest


def wait_time(events, line, body, body_time, stale):
    """The ISO time of the event that `stale.waiting_state` takes `line` from, or `body_time`
    when it takes the line from the body, or `''` when there is no time."""
    for time, text, author in reversed(events):
        found, _answered = stale.waiting_state([(time, text, author)], '')
        if found == line:
            return time or ''
    return body_time or ''


def ended_wait(line, node, repository, key, stale, wait_trusted, line_time=None):
    """`(items, end)` when the `WAITING` line `line` of `node` is a wait that has ended and its
    body holds nothing that stands, else None ("WHAT ENDS A WAIT"): `items` is a sorted tuple and
    `end` the newest of their ends, or of their rulings for a ruling wait, whose wait line is at
    `line_time`. `repository` and `key` are of the lane, in lower case. It raises what the reader
    of the node raises."""
    reader = node.get('item_end')
    if reader is None:
        return None
    waited = named_items(line, repository, key, stale)
    if waited is None:
        return None
    held = body_items(node['body'], repository, key, stale)
    if held is None:
        return None
    items = tuple(sorted({*waited, *held}))
    if len(items) > WAIT_ITEMS:
        return None
    if is_ruling_wait(line, repository):
        end = wait_ruling_end(waited, reader, wait_trusted, line_time)
    else:
        end = wait_end(waited, reader, wait_trusted)
    if end is None:
        return None
    if held:
        closed = wait_end(held, reader, wait_trusted)
        if closed is None:
            return None
        end = max(end, closed)
    return (items, end)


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


def labeler_login(author):
    """True when `author` is a bot whose login, with one `[bot]` suffix added when it has none, is
    one of `LABELER_LOGINS`. A fixture event uses the GraphQL form without the suffix."""
    if not isinstance(author, dict) or author.get('__typename') != 'Bot':
        return False
    login = author.get('login')
    if not isinstance(login, str):
        return False
    if not login.endswith('[bot]'):
        login += '[bot]'
    return login in LABELER_LOGINS


def ask_ruled(node, wait_trusted):
    """The time string of the newest trusted ruling newer than the newest trusted `Ask:` of `node`,
    or None when there is no trusted `Ask:` or no trusted ruling newer than it. Comments and
    reviews are read as `open_ask` reads them."""
    asks = []
    for comment in (node.get('comments') or {}).get('nodes') or []:
        first = next((line for line in lines(comment['body'] or '') if line), '')
        if first.startswith('Ask:') and wait_trusted(comment['author']):
            asks.append(comment['createdAt'] or '')
    if not asks:
        return None
    rulings = [one.get(time) or ''
               for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt'))
               for one in (node.get(field) or {}).get('nodes') or []
               if (field == 'comments' or one.get(time) is not None)
               and wait_trusted(one.get('author'))
               and any(line.startswith('Ruling:') or RULING_HEADING.match(line)
                       for line in lines(one.get('body') or ''))]
    if not rulings:
        return None
    newest = max(rulings)
    return newest if newest > max(asks) else None


def ruled_labeler_hold(node, wait_trusted):
    """True when a labeler put `needs-architect` on `node` after the trusted ruling of its newest
    trusted `Ask:`. A provisional ruling counts, as any trusted `Ruling:` line does in `open_ask`,
    and a first label by a labeler after the ruling counts too, because the timeline reads only
    `LABELED_EVENT` items and cannot tell a first label from a relabel. A missing or malformed
    `timelineItems` gives False, so the hold stays."""
    if not any(label.get('name') == 'needs-architect'
               for label in node['labels']['nodes']):
        return False
    ruled = ask_ruled(node, wait_trusted)
    if ruled is None:
        return False
    timeline = node.get('timelineItems')
    if not isinstance(timeline, dict) or not isinstance(timeline.get('nodes'), list):
        return False
    events = [event for event in timeline['nodes']
              if isinstance(event, dict) and isinstance(event.get('label'), dict)
              and event['label'].get('name') == 'needs-architect']
    if not events:
        return False
    newest = max(events, key=lambda event: event.get('createdAt') or '')
    return (labeler_login(newest.get('actor'))
            and (newest.get('createdAt') or '') > ruled)


def owner_refusal(node, stale, wait_trusted):
    """The line of rule 6 or 7 of "THE PROOF" for `node`, or None."""
    names = [label['name'] for label in node['labels']['nodes']]
    if 'needs-bench' in names:
        return 'it waits on needs-bench'
    if 'needs-owner' in names:
        return 'it waits on needs-owner'
    if 'needs-architect' in names and not (
            ruled_labeler_hold(node, wait_trusted) and not stale.edited_comment(node)):
        return 'it waits on needs-architect'
    owner = stale.parse_owner(node['body'])
    if owner != 'none':
        return f'its owner line names {owner or "nobody"}'
    return None


def refusal(node, pull_request, stale, wait_trusted, running, review_trusted):
    """One line that says why no stronger engineer starts on `pull_request`, or None. `node` is
    what `read` gives, `stale` is the `stale_lanes` module, `wait_trusted(author)` says whether a
    comment by a GraphQL author counts, `review_trusted(author)` whether a review does, and
    `running(session)` returns `running`, `ended` or `unknown`."""
    found = open_refusal(node, wait_trusted)
    if found is not None:
        return found
    return owner_refusal(node, stale, wait_trusted) \
        or stronger_refusal(node, stale, wait_trusted, running, review_trusted)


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
    newer = [event for event in events if (event[0] or '') > after]
    line, answered = stale.waiting_state(newer, body, body_time)
    if line is None or answered:
        return None
    junior = JUNIOR_WAIT.fullmatch(line)
    if junior and running(junior.group(1)) == 'ended':
        return None
    key = (node.get('pull_request')
           or f"{(node.get('repository') or {}).get('nameWithOwner', '')}"
              f"#{node.get('number', '')}").lower()
    repository = key.partition('#')[0]
    if node.get('item_end') is not None:
        line_time = (wait_time(newer, line, body, body_time, stale)
                     if is_ruling_wait(line, repository) else None)
        if ended_wait(line, node, repository, key, stale, wait_trusted,
                      line_time) is not None:
            return None
    if waits_for_itself(line, repository, key, stale):
        return SELF_WAIT
    return f'it waits on {line}'
