"""Give every accepted issue a state, and alarm for the issues that have none.

THE RULE. A pass computes a state for every accepted open issue whose native status is `Todo`, `In
progress` or `In review`, every open pull request of the board, and every open issue that a chain
from one of those reaches through a wait edge or a pull request's link. The reads are the pass's
cached waiting graph (`Round.waiting_graph`) and open board (`script/orchestrator_sonnets.py`,
`OPEN_BOARD`, through `read_board`), issue comments for classified issues with a person-hold label,
and test 4 of the launchable test for the classified issues that states 1 to 4 do not settle and
that have a ready label. Test 4 for all candidate issues of all repositories is read in one
`deps.read_refusals_many` call per 100 issue aliases, not one call per repository or 20 issues; a
failed query is cut in halves down to single issues. No other GitHub read is made, and
`script/orchestrator status` makes none.

The start of the target set is every trust-accepted open issue whose native status is in
`ACCEPTED_STATUSES` and every open pull request of the board. A chain is followed from every start
through the wait edges (`blocked -> blocker` from the waiting graph, each `blocked-by` target of an
accepted issue's body that is open, and each open pull request's wait items) and from each counted
pull request to the open issues it closes, is `Part of`, or names on `lane/<N>-`. Every
trust-accepted open issue reached joins the classified set; an untrusted issue reached is a ref only
and its body is never read. `pr_links` counts only a board node whose `isCrossRepository` is false
and whose author `wait_trusted` accepts; a pull request of any other author makes no issue
`working`. Live lanes come from the host's files alone: live orchestrator rows whose `lane` is an
issue ref, queued lane starts, and running launcher session states of `LANE_ROLES`.

Each classified issue gets the first state that holds, in this order:

1. `working`: it has a live lane or an open pull request in `pr_links`.
2. `waits-issue`: it has a wait edge to an open issue or an open pull request, or open sub-issues,
   or the `batching` label (or a `blockedBy` test 4 line, in `finish`).
3. `waits-person`: its body has a `Waits for:` line that `findings.WAIT_LINE` matches with a
   non-empty who; or it carries a label in `PERSON_LABELS` and the question is written on it. A
   comment counts only when its author `wait_trusted` accepts and `trust.edited_by_another` is
   false. For `needs-architect`, the newest trusted own comment whose first non-fenced line begins
   `Ask:` is newer than every trusted own comment whose lines include one beginning `Ruling:`, or
   the body has lines beginning `Fails the two-way test:` and `Standing rulings:`. For
   `needs-owner`, `needs-settings` and `needs-bench`, a trusted own comment has a first non-fenced
   line beginning `Ask:` or `Needs:`, or a line outside fenced code that `findings.WAIT_LINE`
   matches.
4. `waits-date`: a valid `Not before: YYYY-MM-DD; <reason>` line outside fenced code whose latest
   day is later than the pass's UTC date.
5. `free`: no earlier state holds, `triage.ready` keeps it, it has no open sub-issues, no open wait
   target, and test 4 is clear. A `Backlog` issue can be `free`.
6. Anything else gives one alarm, of the first kind that applies: `merged-part` (the only test 4
   refusals are merged lane pull requests of trusted organizations), `refused` (any other test 4
   refusal), `bad-date` (a malformed `Not before:` line), `hold-unwritten` (a hold label other than
   `batching` with no written question), `claimed` (an assignee with no open lane or pull request),
   `closed-label` (a closed or ignored label), `not-triaged` (no ready label), else `no-state`.
   Test 4 is read for classified issues that states 1 to 4 do not settle and that have a ready
   label. An `OPEN` or `OPEN (branch)` line counts when its ref is in `counted_refs`, or when it is
   not in `pr_refs` and its owner is in `settings['trust']['organizations']`; a `blockedBy` line
   makes the issue `waits-issue`; `closedBy` never makes an issue `working`.

ALARMS AND THE STATE FILE. Every state-6 issue gives `<kind>:<lower-case ref>` with `issue` its
display ref, `refs` empty and the reason above. A circle from `deps.waiting_order` over the graph
issues and synthetic accepted board pull-request nodes gives one alarm with key `circle:` and the
distinct refs lower-cased, sorted and joined by `->`, cut to 500 characters; `issue` null, `refs`
the cycle's display refs, and reason `circle ` plus `deps.circle_text`. A free issue gives a
`free-waiting` alarm when `free_since` is `FREE_DAYS` (1 day) old and a slot was free; its reason
is `it is in Backlog`, `the daily limit is reached`, `the credit word <word> allows no start`, or
`a slot was free and no pass took it`. An existing `free-waiting` alarm whose issue stays free
stays with its `first_seen` and reason whatever the slots.

`issue-states.json` in the pass folder (mode 0600 in a 0700 folder, written through a temporary
file and `os.replace`) holds: `at` (UTC stamp), `counts` (`working`, `free`, `waits-issue`,
`waits-person`, `waits-date`), `alarms` (sorted by key, each `key`, `kind`, `issue` or null,
`refs`, `reason`, `first_seen`), `kinds` (per kind `{'count', 'last', 'key'}`), and `free_since`
(per free issue lower-case ref, the first pass of its current unbroken free run). Every reason is
cut to 200 characters; `valid_state` refuses any non-printable or over-500-character string, a
malformed time or a bad shape. `merge_state` keeps `first_seen` for an existing key, drops resolved
keys from `alarms` while keeping `kinds`, increments a kind's count and sets its `last` and `key`
for each new alarm key, and keeps an unbroken `free_since` run.

THE PASS AND STATUS WORDS. The pass step notes `issue-states <n> alarms` when `n > 0`, and on any
failed read notes `issue-states-unread (<message>)` once, writes no file, and returns `(free,
allowed, False)`. A dry run makes the same reads and writes no file. `status_lines` makes no GitHub
call: missing gives `issue states: no pass has read them`; unread or invalid gives `issue states:
unread`; otherwise `issue states working <n> free <n> waits-issue <n> waits-person <n> waits-date
<n>, read <at>` and then `alarm <key> <kind> <reason>` per alarm in sorted key order.

BUGS. A pass with no credit and no waiting review ends before this step, so it computes no state
and `status` shows an older `read <at>`. A start by another fleet (`script/fleet_claim.py`) is not
seen as `working` until its pull request is open. The board holds every open public, unarchived
pull request of the trusted organizations, so an absent open pull request is private or archived
and no read says which. The waiting graph search reads at most 1000 open issues. A circle's key
and `refs` name private issues even though its reason writes `a private repository`, so a caller
that writes public text must not copy them. A failed test 4 query for one repository fails the whole
read of `read_refusals_many`, so the step notes `issue-states-unread` and writes no state for the
pass rather than keeping the states of the repositories that answered.

Name: provisional, minted 2026-12-30 (UTC) in nifeos/agent_workflow#998.
"""

import contextlib
import datetime
import json
import os
import re
import sys
import tempfile

STATE_NAME = 'issue-states.json'
ACCEPTED_STATUSES = ('Todo', 'In progress', 'In review')
PERSON_LABELS = ('needs-owner', 'needs-architect', 'needs-settings', 'needs-bench')
BATCHING_LABEL = 'batching'
FREE_DAYS = 1

WORKING = 'working'
FREE = 'free'
WAITS_ISSUE = 'waits-issue'
WAITS_PERSON = 'waits-person'
WAITS_DATE = 'waits-date'
STATES = (WORKING, FREE, WAITS_ISSUE, WAITS_PERSON, WAITS_DATE)

MERGED_PART = 'merged-part'
CIRCLE = 'circle'
FREE_WAITING = 'free-waiting'
HOLD_UNWRITTEN = 'hold-unwritten'
BAD_DATE = 'bad-date'
CLAIMED = 'claimed'
NOT_TRIAGED = 'not-triaged'
CLOSED_LABEL = 'closed-label'
REFUSED = 'refused'
NO_STATE = 'no-state'
ALARM_KINDS = (MERGED_PART, CIRCLE, FREE_WAITING, HOLD_UNWRITTEN, BAD_DATE, CLAIMED,
               NOT_TRIAGED, CLOSED_LABEL, REFUSED, NO_STATE)

TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
REASON_LIMIT = 200
STRING_LIMIT = 500
COMMENTS_TOGETHER = 20
COMMENTS_FIELDS = (
    'comments(last:100){nodes{body createdAt author{__typename login} '
    'lastEditedAt editor{__typename login}}}')
ISSUE_REF = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+$')


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware UTC time `text` names, or None when it is not a UTC stamp."""
    if not isinstance(text, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', text):
        return None
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def _cut(text, limit=REASON_LIMIT):
    return str(text)[:limit]


def _one_line(message):
    return ' '.join(str(message).splitlines()).strip() or 'read failed'


def _issue_ref(issue):
    return issue.get('ref') or f"{issue.get('repository', '')}#{issue.get('number', '')}"


def _labels(issue, scripts):
    return scripts.triage.names(issue)


def _ready_label(issue, scripts):
    return bool(_labels(issue, scripts) & set(scripts.settings['labels']['ready']))


def _trusted_orgs(scripts):
    return {str(name).lower() for name in scripts.settings['trust']['organizations']}


def _owner_of(ref):
    return str(ref).partition('/')[0].lower()


def _is_issue_ref(value):
    return isinstance(value, str) and ISSUE_REF.fullmatch(value) is not None


def comments_query(numbers):
    aliases = ' '.join(
        f'i{int(number)}:issue(number:{int(number)}){{{COMMENTS_FIELDS}}}'
        for number in numbers)
    return ('query($owner:String!,$name:String!){repository(owner:$owner,name:$name){'
            + aliases + '}}')


def classify(issues, edges, pr_links, pr_waits, pr_refs, live, scripts):
    """Follow the combined wait graph and pull-request links from every start item.

    Returns `(classified, pairs)`: `classified` maps each classified trust-accepted issue's
    lower-case ref to its graph dict, and `pairs` is the sorted list of combined `(blocker,
    blocked)` wait edges in lower case."""
    issue_by_key = {str(key).lower(): issue for key, issue in (issues or {}).items()}
    open_issues = set(issue_by_key)
    prs = {str(ref).lower() for ref in (pr_refs or ())}
    links = {str(key).lower(): {str(value).lower() for value in values}
             for key, values in (pr_links or {}).items()}
    waits = {str(key).lower(): {str(value).lower() for value in values}
             for key, values in (pr_waits or {}).items()}
    wait_targets = {}
    pair_set = set()

    def add_wait(waiter, waited):
        if waited in open_issues or waited in prs:
            wait_targets.setdefault(waiter, set()).add(waited)
            pair_set.add((waited, waiter))

    for edge in edges or ():
        if not isinstance(edge, (list, tuple)) or len(edge) < 2:
            continue
        blocker, blocked = str(edge[0]).lower(), str(edge[1]).lower()
        if (blocker in open_issues or blocker in prs) \
                and (blocked in open_issues or blocked in prs):
            wait_targets.setdefault(blocked, set()).add(blocker)
            pair_set.add((blocker, blocked))
    for key, issue in issue_by_key.items():
        if not issue.get('accepted'):
            continue
        repository = issue.get('repository') or ''
        for kind, target in scripts.deps.refs(issue.get('body') or '', repository):
            if kind == 'blocked-by':
                add_wait(key, str(target).lower())
    for pr in prs:
        for target in waits.get(pr, ()):
            add_wait(pr, target)
    reverse_links = {}
    for issue_key, linked in links.items():
        for pr in linked:
            if pr in prs:
                reverse_links.setdefault(pr, set()).add(issue_key)

    starts = set(prs)
    for key, issue in issue_by_key.items():
        if issue.get('accepted') and issue.get('status') in ACCEPTED_STATUSES:
            starts.add(key)
    classified = {}
    seen = set()
    stack = list(starts)
    while stack:
        key = stack.pop()
        if key in seen:
            continue
        seen.add(key)
        if key in issue_by_key:
            issue = issue_by_key[key]
            if issue.get('accepted'):
                classified[key] = issue
                stack.extend(wait_targets.get(key, ()))
        elif key in prs:
            stack.extend(wait_targets.get(key, ()))
            stack.extend(reverse_links.get(key, ()))
    return classified, sorted(pair_set)


def _person_question(issue, key, comments, scripts, fallback, wait_trusted, trusted, labels):
    body = issue.get('body') or ''
    for line in fallback.lines(body):
        match = scripts.findings.WAIT_LINE.match(line)
        if match and (match.group(2) or '').strip():
            return True
    names = set(labels)
    person = [label for label in PERSON_LABELS if label in names]
    if not person:
        return False
    own = []
    for comment in comments.get(key, []) or []:
        if not isinstance(comment, dict):
            continue
        if not wait_trusted(comment.get('author')):
            continue
        if scripts.trust.edited_by_another(comment, trusted):
            continue
        own.append(comment)
    if 'needs-architect' in names:
        asks, rulings = [], []
        for comment in own:
            lines = [line for line in fallback.lines(comment.get('body') or '')]
            first = next((line for line in lines if line), '')
            if first.startswith('Ask:'):
                asks.append(comment.get('createdAt') or '')
            if any(line.startswith('Ruling:')
                   or (hasattr(fallback, 'RULING_HEADING')
                       and fallback.RULING_HEADING.match(line))
                   for line in lines):
                rulings.append(comment.get('createdAt') or '')
        if asks and all(max(asks) > when for when in rulings):
            return True
        body_lines = list(fallback.lines(body))
        if (any(line.startswith('Fails the two-way test:') for line in body_lines)
                and any(line.startswith('Standing rulings:') for line in body_lines)):
            return True
    if any(label in names for label in ('needs-owner', 'needs-settings', 'needs-bench')):
        for comment in own:
            lines = list(fallback.lines(comment.get('body') or ''))
            first = next((line for line in lines if line), '')
            if first.startswith('Ask:') or first.startswith('Needs:'):
                return True
            if any(scripts.findings.WAIT_LINE.match(line) for line in lines):
                return True
    return False


def preliminary(issues, classified, pairs, live, pr_links, comments, scripts, now,
                fallback, wait_trusted, trusted):
    """Settle states 1 to 4 and list the classified issues that test 4 must decide.

    Returns `(states, candidates)`: `states` maps each classified issue's lower-case ref to its
    state word in 1 to 4 or None, and `candidates` is the sorted list of lower-case refs of
    classified issues with no state in 1 to 4 and a ready label."""
    waiting_keys = {str(blocked).lower() for _blocker, blocked in (pairs or ())}
    live_lower = {str(ref).lower() for ref in (live or ())}
    links = {str(key).lower(): {str(value).lower() for value in values}
             for key, values in (pr_links or {}).items()}
    states = {}
    for key, issue in (classified or {}).items():
        key = str(key).lower()
        labels = _labels(issue, scripts)
        body = issue.get('body') or ''
        state = None
        if key in live_lower or links.get(key):
            state = WORKING
        elif (key in waiting_keys or (issue.get('open_sub_issues') or 0) > 0
              or BATCHING_LABEL in labels):
            state = WAITS_ISSUE
        elif _person_question(issue, key, comments or {}, scripts, fallback, wait_trusted,
                              trusted, labels):
            state = WAITS_PERSON
        else:
            _held, day, bad = scripts.triage.not_before(body, now)
            if bad is None and day is not None and day > now.date():
                state = WAITS_DATE
        states[key] = state
    candidates = sorted(
        key for key, issue in (classified or {}).items()
        if states.get(str(key).lower()) is None and _ready_label(issue, scripts))
    return states, candidates


def _state6_kind(issue, scripts, now):
    names = _labels(issue, scripts)
    _held, _day, bad = scripts.triage.not_before(issue.get('body') or '', now)
    if bad is not None:
        return BAD_DATE, 'Not before line has no valid date'
    holds = set(scripts.settings['labels']['holds']) - {BATCHING_LABEL}
    remaining = sorted(names & holds)
    if remaining:
        return HOLD_UNWRITTEN, f'the label {remaining[0]} has no written wait'
    if issue.get('assignees'):
        return CLAIMED, 'it is assigned and no lane or pull request is open'
    closed = set(scripts.settings['labels']['closed']) | set(
        scripts.settings['labels'].get('ignore', ()))
    closed_names = sorted(names & closed)
    if closed_names:
        return CLOSED_LABEL, f'it has the label {closed_names[0]}'
    if not _ready_label(issue, scripts):
        return NOT_TRIAGED, 'it is not triaged'
    return NO_STATE, 'no state applies'


def _issue_alarm(kind, issue, reason, now):
    ref = _issue_ref(issue)
    return {'key': f'{kind}:{ref.lower()}', 'kind': kind, 'issue': ref, 'refs': [],
            'reason': _cut(reason), 'first_seen': stamp(now)}


def finish(issues, states, candidates, refusals, pr_refs, counted_refs, scripts, now):
    """Apply test 4 and settle `free` and the alarms for the issues still without a state.

    Returns `(counts, issue_alarms, free_refs)` with the five state counts, the issue alarms sorted
    by key, and the list of free issue dicts."""
    issue_by_key = {str(key).lower(): issue for key, issue in (issues or {}).items()}
    work = {str(key).lower(): value for key, value in (states or {}).items()}
    candidate_set = {str(key).lower() for key in (candidates or ())}
    prs = {str(ref).lower() for ref in (pr_refs or ())}
    counted = {str(ref).lower() for ref in (counted_refs or ())}
    trusted_orgs = _trusted_orgs(scripts)
    organizations = scripts.settings['trust']['organizations']
    found_map = {str(key).lower(): list(value or [])
                 for key, value in (refusals or {}).items()}
    alarms = []
    free_refs = []
    for key in sorted(work):
        if work[key] is not None:
            continue
        issue = issue_by_key.get(key)
        if issue is None:
            continue
        found = found_map.get(key, [])
        counted_open = False
        blocked_by = False
        lines = []
        for pair in found:
            if isinstance(pair, (list, tuple)) and pair:
                line = pair[0]
            else:
                line = pair
            line = str(line)
            lines.append(line)
            if line == 'blockedBy':
                blocked_by = True
            elif line.endswith(' OPEN') or line.endswith(' OPEN (branch)'):
                parts = line.split()
                ref = parts[0].lower() if parts else ''
                if ref in counted:
                    counted_open = True
                elif ref not in prs and _owner_of(ref) in trusted_orgs:
                    counted_open = True
        state = None
        if counted_open:
            state = WORKING
        elif blocked_by:
            state = WAITS_ISSUE
        elif found:
            merged = scripts.deps.merged_parts(found, organizations)
            if merged:
                kind = MERGED_PART
                reason = 'refused only by merged part: ' + ', '.join(merged)
            else:
                kind = REFUSED
                reason = 'test 4 refuses it: ' + ', '.join(lines)
            alarms.append(_issue_alarm(kind, issue, reason, now))
        else:
            kept = bool(scripts.triage.ready([issue], scripts.settings['labels'], current=now))
            if kept and (issue.get('open_sub_issues') or 0) == 0:
                state = FREE
            else:
                kind, reason = _state6_kind(issue, scripts, now)
                alarms.append(_issue_alarm(kind, issue, reason, now))
        if state is not None:
            work[key] = state
            if state == FREE:
                free_refs.append(issue)
    counts = {word: sum(1 for value in work.values() if value == word) for word in STATES}
    return counts, sorted(alarms, key=lambda alarm: alarm['key']), free_refs


def circle_alarms(cycles, issues, scripts):
    """Turn the cycles of `deps.waiting_order` into sorted `circle` alarm dicts."""
    by_key = {str(key).lower(): value for key, value in (issues or {}).items()}
    alarms = []
    for cycle in cycles or ():
        refs = [str(ref) for ref in cycle]
        distinct = sorted({ref.lower() for ref in refs})
        key = ('circle:' + '->'.join(distinct))[:STRING_LIMIT]
        reason = 'circle ' + scripts.deps.circle_text(refs, by_key)
        alarms.append({'key': key, 'kind': CIRCLE, 'issue': None, 'refs': refs,
                       'reason': _cut(reason)})
    return sorted(alarms, key=lambda alarm: alarm['key'])


def _free_wait_reason(issue, free_reason):
    if issue.get('status') == 'Backlog':
        return 'it is in Backlog'
    if free_reason == 'daily-limit':
        return 'the daily limit is reached'
    if isinstance(free_reason, str) and free_reason.startswith('credit-'):
        return f'the credit word {free_reason[len("credit-"):]} allows no start'
    return 'a slot was free and no pass took it'


def merge_state(previous, issue_alarms, circle_alarms, free_refs, free, free_reason, now):
    """Merge this pass's alarms and free issues with the previous state.

    Returns `(alarms, kinds, free_since)`."""
    if isinstance(previous, dict):
        previous_alarms = {alarm['key']: alarm for alarm in previous.get('alarms', [])
                           if isinstance(alarm, dict) and isinstance(alarm.get('key'), str)}
        kinds = {kind: dict(value) for kind, value in (previous.get('kinds') or {}).items()
                 if isinstance(value, dict)}
        previous_free = dict(previous.get('free_since') or {})
    else:
        previous_alarms, kinds, previous_free = {}, {}, {}
    current = {}
    for alarm in [*(issue_alarms or ()), *(circle_alarms or ())]:
        if not isinstance(alarm, dict) or not isinstance(alarm.get('key'), str):
            continue
        key = alarm['key']
        base = dict(alarm)
        if key in previous_alarms:
            base['first_seen'] = previous_alarms[key].get('first_seen')
        elif not parse_time(base.get('first_seen')):
            base['first_seen'] = stamp(now)
        base['reason'] = _cut(base.get('reason', ''))
        base['refs'] = list(base.get('refs') or [])
        current[key] = base
    free_since = {}
    for issue in free_refs or ():
        ref = _issue_ref(issue)
        key = ref.lower()
        old = previous_free.get(key)
        free_since[key] = old if parse_time(old) is not None else stamp(now)
    for issue in free_refs or ():
        ref = _issue_ref(issue)
        key = ref.lower()
        alarm_key = f'{FREE_WAITING}:{key}'
        if alarm_key in previous_alarms:
            current[alarm_key] = dict(previous_alarms[alarm_key])
        elif free > 0:
            since = parse_time(free_since.get(key))
            if since is not None and now - since >= datetime.timedelta(days=FREE_DAYS):
                current[alarm_key] = {
                    'key': alarm_key, 'kind': FREE_WAITING, 'issue': ref, 'refs': [],
                    'reason': _cut(_free_wait_reason(issue, free_reason)),
                    'first_seen': stamp(now)}
    alarms = sorted(current.values(), key=lambda alarm: alarm['key'])
    for alarm in alarms:
        key = alarm['key']
        if key in previous_alarms:
            continue
        kind = alarm['kind']
        entry = dict(kinds.get(kind) or {'count': 0, 'last': stamp(now), 'key': key})
        entry['count'] = int(entry.get('count', 0)) + 1
        entry['last'] = stamp(now)
        entry['key'] = key
        kinds[kind] = entry
    return alarms, kinds, free_since


def _strings_ok(value):
    if isinstance(value, str):
        return value.isprintable() and len(value) <= STRING_LIMIT
    if isinstance(value, dict):
        return all(isinstance(key, str) and _strings_ok(key) and _strings_ok(item)
                   for key, item in value.items())
    if isinstance(value, list):
        return all(_strings_ok(item) for item in value)
    return True


def valid_state(state):
    """Whether `state` has the shape of `issue-states.json` and valid strings and times."""
    if not isinstance(state, dict):
        return False
    if set(state) != {'at', 'counts', 'alarms', 'kinds', 'free_since'}:
        return False
    if not _strings_ok(state):
        return False
    if parse_time(state.get('at')) is None:
        return False
    counts = state.get('counts')
    if not (isinstance(counts, dict) and set(counts) == set(STATES)
            and all(type(value) is int and value >= 0 for value in counts.values())):
        return False
    alarms = state.get('alarms')
    if not isinstance(alarms, list):
        return False
    for alarm in alarms:
        if not (isinstance(alarm, dict)
                and set(alarm) == {'key', 'kind', 'issue', 'refs', 'reason', 'first_seen'}
                and isinstance(alarm.get('key'), str) and alarm['key']
                and alarm.get('kind') in ALARM_KINDS
                and (alarm.get('issue') is None or isinstance(alarm.get('issue'), str))
                and isinstance(alarm.get('refs'), list)
                and all(isinstance(ref, str) for ref in alarm['refs'])
                and isinstance(alarm.get('reason'), str)
                and parse_time(alarm.get('first_seen')) is not None):
            return False
    kinds = state.get('kinds')
    if not isinstance(kinds, dict):
        return False
    for kind, entry in kinds.items():
        if not (isinstance(kind, str) and kind in ALARM_KINDS and isinstance(entry, dict)
                and set(entry) == {'count', 'last', 'key'}
                and type(entry.get('count')) is int and entry['count'] >= 0
                and parse_time(entry.get('last')) is not None
                and isinstance(entry.get('key'), str) and entry['key']):
            return False
    free_since = state.get('free_since')
    if not (isinstance(free_since, dict)
            and all(isinstance(key, str) and parse_time(value) is not None
                    for key, value in free_since.items())):
        return False
    return True


def read_state(folder):
    """`(status, state)` of `issue-states.json`: ok, missing or unread."""
    path = os.path.join(folder, STATE_NAME)
    try:
        with open(path, encoding='utf-8') as handle:
            state = json.load(handle)
    except FileNotFoundError:
        return 'missing', None
    except (OSError, ValueError):
        return 'unread', None
    if not valid_state(state):
        return 'unread', None
    return 'ok', state


def save_state(folder, state):
    """Write `state` as `issue-states.json`, 0600 in a 0700 folder, through a temporary file."""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    text = json.dumps(state, sort_keys=True) + '\n'
    fd, temporary = tempfile.mkstemp(dir=folder, prefix='.issue-states-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(text)
        os.replace(temporary, os.path.join(folder, STATE_NAME))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def status_lines(folder, now):
    """The lines `script/orchestrator status` prints for the issue states, from the file alone."""
    status, state = read_state(folder)
    if status == 'missing':
        return ['issue states: no pass has read them']
    if status != 'ok':
        return ['issue states: unread']
    counts = state['counts']
    lines = [
        f"issue states working {counts['working']} free {counts['free']} "
        f"waits-issue {counts['waits-issue']} waits-person {counts['waits-person']} "
        f"waits-date {counts['waits-date']}, read {state['at']}"]
    for alarm in sorted(state['alarms'], key=lambda one: one['key']):
        lines.append(f"alarm {alarm['key']} {alarm['kind']} {alarm['reason']}")
    return lines


def _safe_pull(node):
    """A copy of a board node with comment fields `unfinished_cap.waited_items` reads defaulted."""
    pull = dict(node)
    raw = node.get('comments')
    nodes = raw.get('nodes') if isinstance(raw, dict) else []
    safe = []
    for one in nodes if isinstance(nodes, list) else ():
        if not isinstance(one, dict):
            continue
        comment = dict(one)
        comment.setdefault('body', '')
        comment.setdefault('createdAt', '')
        comment.setdefault('author', None)
        comment.setdefault('lastEditedAt', None)
        comment.setdefault('editor', None)
        safe.append(comment)
    pull['comments'] = {'nodes': safe}
    pull.setdefault('body', '')
    return pull


def _note_unread(round_, message):
    if any(str(note).startswith('issue-states-unread') for note in getattr(round_, 'notes', [])):
        return
    round_.notes.append(f'issue-states-unread ({_one_line(message)})')


def _graph_unread_message(round_):
    for note in getattr(round_, 'notes', []):
        if str(note).startswith('waiting-unread'):
            rest = str(note)[len('waiting-unread'):].strip()
            if rest:
                return rest
    for key in getattr(round_, 'tally', {}):
        if isinstance(key, tuple) and key and key[0] == 'unblock-unread':
            detail = key[1] if len(key) > 1 else ''
            return detail or 'the waiting graph is unread'
    return 'the waiting graph is unread'


def _read_comments_group(round_, passing, repo, numbers):
    def call():
        owner, _, name = repo.partition('/')
        out = round_.gh_read('api', 'graphql', '-f', f'owner={owner}', '-f', f'name={name}',
                             '-f', f'query={comments_query(numbers)}')
        try:
            data = json.loads(out)['data']['repository']
        except (ValueError, KeyError, TypeError):
            raise ValueError(f'{repo}: the read of comments is malformed')
        if not isinstance(data, dict):
            raise ValueError(f'{repo}: the read of comments is malformed')
        found = {}
        for number in numbers:
            node = data.get(f'i{int(number)}')
            if not isinstance(node, dict) or not isinstance(node.get('comments'), dict):
                raise ValueError(f'{repo}#{number}: the read of comments is malformed')
            nodes = node['comments'].get('nodes')
            if not isinstance(nodes, list):
                raise ValueError(f'{repo}#{number}: the read of comments is malformed')
            found[number] = nodes
        return found

    try:
        return round_.read(call)
    except passing.ReadFailed:
        if len(numbers) <= 1:
            raise
        middle = len(numbers) // 2
        found = _read_comments_group(round_, passing, repo, numbers[:middle])
        found.update(_read_comments_group(round_, passing, repo, numbers[middle:]))
        return found


def issue_states(round_, passing, scripts, free, limit, allowed):
    """The pass step: read, compute and save the issue states, and return `(free, allowed, False)`.

    On any failed read it notes `issue-states-unread (<message>)` once, writes no file and returns
    `(free, allowed, False)`."""
    try:
        stale = round_.junior.load_beside('stale_lanes', round_.junior.STALE_LANES_PATH)
        if hasattr(round_, 'review_trust'):
            stale.load_review_trust = round_.review_trust
        sonnets = round_.load_step('orchestrator_sonnets')
        try:
            nodes = sonnets.read_board(round_, passing, stale, sonnets.OPEN_BOARD)
        except passing.ReadFailed as err:
            round_.board = None
            round_.open_board_nodes = None
            _note_unread(round_, err)
            return free, allowed, False
        round_.board = nodes
        graph = round_.waiting_graph(scripts)
        issues = graph.get('issues') if isinstance(graph, dict) else None
        if not isinstance(issues, dict) or (
                not issues and (any(str(note).startswith('waiting-unread')
                                    for note in getattr(round_, 'notes', []))
                                or any(isinstance(key, tuple) and key
                                       and key[0] == 'unblock-unread'
                                       for key in getattr(round_, 'tally', {})))):
            _note_unread(round_, _graph_unread_message(round_))
            return free, allowed, False
        edges = graph.get('edges') or []
        try:
            trusted = round_.trust(scripts)
        except passing.ReadFailed as err:
            _note_unread(round_, err)
            return free, allowed, False
        wait_trusted = stale.wait_author_trusted
        issue_status = round_.junior.load_beside(
            'issue_status', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         'issue_status'))
        unfinished = round_.junior.load_unfinished_cap()
        fallback = round_.junior.load_sonnet_fallback()
        pr_refs = set()
        counted_refs = set()
        pr_links = {}
        pr_waits = {}
        try:
            for node in nodes or ():
                if not isinstance(node, dict):
                    continue
                repository = node['repository']['nameWithOwner']
                number = node['number']
                ref = f'{repository}#{number}'.lower()
                pr_refs.add(ref)
                counted = (node.get('isCrossRepository') is False
                           and wait_trusted(node.get('author')))
                if counted:
                    counted_refs.add(ref)
                    waited = unfinished.waited_items(_safe_pull(node), wait_trusted,
                                                    scripts.deps.refs)
                    pr_waits[ref] = {str(target).lower() for target in waited}
                    for each in ((node.get('closingIssuesReferences') or {}).get('nodes')
                                 or ()):
                        try:
                            issue_ref = f"{each['repository']['nameWithOwner']}#{each['number']}"
                        except (KeyError, TypeError):
                            continue
                        pr_links.setdefault(issue_ref.lower(), set()).add(ref)
                    body = node.get('body') or ''
                    for match in issue_status.PART_OF.finditer(issue_status.strip_code(body)):
                        issue_repo = match.group(1) or repository
                        issue_ref = f'{issue_repo}#{int(match.group(2))}'
                        pr_links.setdefault(issue_ref.lower(), set()).add(ref)
                    branch = node.get('headRefName') or ''
                    found = re.match(r'^lane/([0-9]+)-', branch)
                    if found:
                        issue_number = int(found.group(1))
                        if scripts.deps.refused_by(dict(node, state='OPEN'), repository,
                                                   issue_number, trusted) is not None:
                            issue_ref = f'{repository}#{issue_number}'
                            pr_links.setdefault(issue_ref.lower(), set()).add(ref)
        except stale.ReviewTrustUnread as err:
            _note_unread(round_, err)
            return free, allowed, False
        live = set()
        state = round_.module.snapshot()
        for row in (state.get('rows') or ()):
            if not isinstance(row, dict):
                continue
            lane = row.get('lane')
            if _is_issue_ref(lane) and round_.module.is_alive(row.get('pid')):
                live.add(lane.lower())
        for entry in (state.get('queue') or ()):
            if not isinstance(entry, dict):
                continue
            args = entry.get('args') or {}
            if not isinstance(args, dict) or args.get('agent') not in round_.junior.LANE_ROLES:
                continue
            issue = args.get('issue')
            if _is_issue_ref(issue):
                live.add(issue.lower())
            pull = args.get('pull_request')
            if isinstance(pull, str) and pull.lower() in pr_refs:
                live.add(pull.lower())
        for session_state in passing.session_states(round_.junior):
            if not isinstance(session_state, dict):
                continue
            if session_state.get('agent') not in round_.junior.LANE_ROLES:
                continue
            session = session_state.get('session')
            if not round_.junior.launcher_running(session):
                continue
            issue = session_state.get('issue')
            if _is_issue_ref(issue):
                live.add(issue.lower())
            pull = session_state.get('pull_request')
            if isinstance(pull, str) and pull.lower() in pr_refs:
                live.add(pull.lower())
        classified, pairs = classify(issues, edges, pr_links, pr_waits, pr_refs, live, scripts)
        person = {}
        for key, issue in classified.items():
            if scripts.triage.names(issue) & set(PERSON_LABELS):
                repository = issue.get('repository')
                number = issue.get('number')
                if isinstance(repository, str) and repository and type(number) is int:
                    person.setdefault(repository, set()).add(number)
        comments = {}
        for repository in sorted(person):
            numbers = sorted(person[repository])
            for start in range(0, len(numbers), COMMENTS_TOGETHER):
                chunk = numbers[start:start + COMMENTS_TOGETHER]
                found = _read_comments_group(round_, passing, repository, chunk)
                for number, nodes_list in found.items():
                    comments[f'{repository}#{number}'.lower()] = nodes_list
        now = round_.clock()
        states, candidates = preliminary(
            issues, classified, pairs, live, pr_links, comments, scripts, now, fallback,
            wait_trusted, trusted)
        by_repository = {}
        for key in candidates:
            issue = classified.get(key) or issues.get(key)
            if issue is None:
                continue
            repository = issue.get('repository')
            number = issue.get('number')
            if isinstance(repository, str) and repository and type(number) is int:
                by_repository.setdefault(repository, set()).add(number)
        refusals = {}
        if by_repository:
            try:
                found = round_.read(scripts.deps.read_refusals_many, by_repository,
                                    round_.gh_read, trusted)
            except passing.ReadFailed as err:
                _note_unread(round_, err)
                return free, allowed, False
            for repository, numbers_found in found.items():
                for number, pairs_for in numbers_found.items():
                    refusals[f'{repository}#{number}'.lower()] = pairs_for
        counts, issue_alarms, free_refs = finish(
            issues, states, candidates, refusals, pr_refs, counted_refs, scripts, now)
        circle_nodes = {str(key).lower(): issue for key, issue in issues.items()}
        for node in nodes or ():
            if not isinstance(node, dict):
                continue
            repository = node['repository']['nameWithOwner']
            number = node['number']
            key = f'{repository}#{number}'.lower()
            display = (node.get('pull_request') if isinstance(node.get('pull_request'), str)
                       else f'{repository}#{number}')
            circle_nodes[key] = {'ref': display, 'accepted': True, 'private': False,
                                 'labels': []}
        _order, cycles = scripts.deps.waiting_order(list(circle_nodes.values()), pairs)
        circle_list = circle_alarms(cycles, circle_nodes, scripts)
        folder = passing.folder(round_.module)
        status, previous = read_state(folder)
        if status != 'ok':
            previous = None
        starts = (round_.memory or {}).get('starts') or []
        if len(starts) >= limit:
            free_reason = 'daily-limit'
        elif allowed == 0:
            free_reason = 'credit-' + str(getattr(round_, 'word', ''))
        else:
            free_reason = None
        alarms, kinds, free_since = merge_state(
            previous, issue_alarms, circle_list, free_refs, free, free_reason, now)
        state = {'at': stamp(now), 'counts': counts, 'alarms': alarms, 'kinds': kinds,
                 'free_since': free_since}
        if not getattr(round_, 'dry', False):
            save_state(folder, state)
        if alarms:
            round_.notes.append(f'issue-states {len(alarms)} alarms')
        return free, allowed, False
    except Exception as err:
        if isinstance(err, (KeyboardInterrupt, SystemExit)):
            raise
        # `ReadFailed` and any other read error note once and write nothing.
        if type(err).__name__ in ('ReadFailed', 'ReviewTrustUnread', 'Failure'):
            _note_unread(round_, err)
            return free, allowed, False
        raise


# ---- self-test ---------------------------------------------------------------------------------

def _load_beside(name, path):
    import importlib.machinery
    import importlib.util

    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader(name, path)
        spec = importlib.util.spec_from_loader(name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def selftest():
    import types

    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    repo_scripts = os.path.join(root, 'agents', 'repo-owner', 'scripts')
    triage = _load_beside('repo_owner_triage', os.path.join(repo_scripts, 'triage.py'))
    deps = _load_beside('repo_owner_deps', os.path.join(repo_scripts, 'deps.py'))
    trust_mod = _load_beside('repo_owner_trust', os.path.join(repo_scripts, 'trust.py'))
    findings = _load_beside('repo_owner_findings', os.path.join(repo_scripts, 'findings.py'))
    issue_status = _load_beside('issue_status', os.path.join(here, 'issue_status'))
    unfinished = _load_beside('unfinished_cap', os.path.join(here, 'unfinished_cap.py'))
    fallback = _load_beside('sonnet_fallback', os.path.join(here, 'sonnet_fallback.py'))

    settings = {
        'labels': {
            'ready': ('triaged', 'agent-ready'),
            'holds': ('needs-architect', 'needs-bench', 'needs-owner', 'needs-settings',
                      'batching'),
            'closed': ('wontfix', 'duplicate', 'invalid'),
            'ignore': ('repo-owners', 'outbound-pending', 'outbound-sent'),
            'ledger': 'repo-ledger',
        },
        'trust': {
            'organizations': ['o'],
            'bots': ['filer[bot]'],
            'review_bots': ['nifeos-reviewer[bot]'],
            'wait_bots': ['nifeos-agents[bot]'],
            'accepted_label': 'intake-accepted',
            'untrusted_label': 'intake-untrusted',
        },
    }
    trusted = trust_mod.Trust(
        members=frozenset({'m', 'calef'}),
        bots=frozenset({'nifeos-agents[bot]'}),
        settings=settings['trust'])
    scripts = types.SimpleNamespace(
        settings=settings, triage=triage, deps=deps, trust=trust_mod, findings=findings)

    def wait_trusted(author):
        if isinstance(author, dict):
            login = author.get('login')
            kind = author.get('__typename')
            if kind == 'Bot' and isinstance(login, str):
                login = login if login.endswith('[bot]') else login + '[bot]'
        else:
            login = author
        if not isinstance(login, str):
            return False
        return login.lower() in {'m', 'calef', 'nifeos-agents[bot]'}

    now = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)

    def issue(number, repo='o/r', status='Todo', accepted=True, private=False, labels=(),
              body='', open_sub_issues=0, assignees=(), ref=None, title=None, **extra):
        return {
            'ref': ref or f'{repo}#{number}', 'repository': repo, 'number': number,
            'accepted': accepted, 'private': private, 'title': title or f'issue {number}',
            'body': body, 'labels': [{'name': label} for label in labels],
            'assignees': [{'login': login} for login in assignees], 'status': status,
            'open_sub_issues': open_sub_issues, 'createdAt': '2026-12-01T00:00:00Z',
            'priority': None, **extra,
        }

    def comments_map(issues_list, comments):
        return {f'{repo}#{number}'.lower(): list(nodes)
                for (repo, number), nodes in comments.items()}

    def comment(body, author='m', at='2026-12-29T00:00:00Z', edited=None, editor=None):
        return {'body': body, 'createdAt': at,
                'author': {'__typename': 'User', 'login': author},
                'lastEditedAt': edited,
                'editor': ({'__typename': 'User', 'login': editor} if editor else None)}

    def as_map(issues_list):
        return {item['ref'].lower(): item for item in issues_list}

    def pipeline(issues_list, edges=(), pr_links=None, pr_waits=None, pr_refs=(), live=(),
                 comments=None, refusals=None, counted_refs=(), free=0, free_reason=None,
                 previous=None, at=now):
        by_key = as_map(issues_list)
        classified, pairs = classify(by_key, edges, pr_links or {}, pr_waits or {}, pr_refs,
                                     live, scripts)
        states, candidates = preliminary(
            by_key, classified, pairs, live, pr_links or {}, comments or {}, scripts, at,
            fallback, wait_trusted, trusted)
        counts, issue_alarms, free_refs = finish(
            by_key, states, candidates, refusals or {}, pr_refs, counted_refs, scripts, at)
        circle_nodes = dict(by_key)
        for pr in pr_refs:
            circle_nodes[str(pr).lower()] = {
                'ref': pr, 'accepted': True, 'private': False, 'labels': []}
        _order, cycles = deps.waiting_order(list(circle_nodes.values()), pairs)
        circles = circle_alarms(cycles, circle_nodes, scripts)
        alarms, kinds, free_since = merge_state(
            previous, issue_alarms, circles, free_refs, free, free_reason, at)
        return counts, alarms, kinds, free_since, states, candidates, free_refs

    failures = []
    cases = 0

    def expect(label, got, want):
        nonlocal cases
        cases += 1
        if got != want:
            failures.append(f'{label}: got {got!r}, want {want!r}')

    # 1. the five states, person waits and the negative person cases.
    fixture = [
        issue(1, labels=('triaged',)),
        issue(2, labels=('triaged',)),
        issue(3, labels=('triaged',)),
        issue(4, labels=('triaged',), body='Blocked-by: o/r#5'),
        issue(5, status='Backlog', labels=('needs-owner',)),
        issue(6, labels=('triaged',), body='Blocked-by: o/r#20'),
        issue(7, labels=('needs-owner',)),
        issue(8, labels=('needs-architect',)),
        issue(9, labels=('needs-architect',),
              body='Fails the two-way test:\nStanding rulings: none'),
        issue(10, labels=('triaged',), body='Waits for: #3; calef looks again next week'),
        issue(12, labels=('triaged',), body='Not before: 2026-12-31; later'),
        issue(13, labels=('batching',)),
        issue(14, labels=('triaged',), open_sub_issues=2),
    ]
    fixture_comments = {
        ('o/r', 5): [comment('Ask: who owns this?')],
        ('o/r', 7): [comment('Needs: a settings change')],
        ('o/r', 8): [comment('Ruling: use A', at='2026-12-28T00:00:00Z'),
                     comment('Ask: should we use B?', at='2026-12-29T00:00:00Z')],
    }
    counts, alarms, _kinds, _free_since, states, candidates, free_refs = pipeline(
        fixture, pr_refs=('o/r#20',), pr_links={'o/r#2': {'o/r#20'}},
        live={'o/r#1'}, comments=comments_map(fixture, fixture_comments), free=0)
    expect('case 1: states', (counts, alarms),
           ({WORKING: 2, FREE: 1, WAITS_ISSUE: 4, WAITS_PERSON: 5, WAITS_DATE: 1}, []))
    expect('case 1: working by live and pull request, free, waits-issue and waits-date',
           (states['o/r#1'], states['o/r#2'], states['o/r#3'], states['o/r#4'],
            states['o/r#6'], states['o/r#13'], states['o/r#14'], states['o/r#12']),
           (WORKING, WORKING, None, WAITS_ISSUE, WAITS_ISSUE, WAITS_ISSUE, WAITS_ISSUE,
            WAITS_DATE))
    expect('case 1: person waits',
           (states['o/r#5'], states['o/r#7'], states['o/r#8'], states['o/r#9'],
            states['o/r#10']),
           (WAITS_PERSON, WAITS_PERSON, WAITS_PERSON, WAITS_PERSON, WAITS_PERSON))
    expect('case 1: the free candidate and its free list', (candidates, free_refs),
           (['o/r#3'], [as_map(fixture)['o/r#3']]))

    claim_issue = issue(30, labels=('needs-owner',))
    edited_issue = issue(31, labels=('needs-owner',))
    neg_states, _neg_candidates = preliminary(
        as_map([claim_issue, edited_issue]),
        as_map([claim_issue, edited_issue]),
        [], set(), {}, {
            'o/r#30': [comment('I claim this.')],
            'o/r#31': [comment('Ask: who?', edited='2026-12-29T01:00:00Z',
                               editor='outsider')],
        }, scripts, now, fallback, wait_trusted, trusted)
    expect('case 1: a claim or an untrusted edit is not waits-person',
           (neg_states['o/r#30'], neg_states['o/r#31']), (None, None))

    # 2. test 4 refusals and the merged-part reason cut.
    t4 = [
        issue(1, labels=('triaged',)),
        issue(2, labels=('triaged',)),
        issue(3, labels=('triaged',)),
        issue(4, labels=('triaged',)),
        issue(5, labels=('triaged',)),
        issue(6, labels=('triaged',)),
        issue(8, labels=('triaged',)),
        issue(9, labels=('triaged',)),
        issue(10, labels=('triaged',)),
        issue(11, labels=('triaged',)),
    ]
    t4_map = as_map(t4)
    twenty = [(f'o/r#{100 + i} MERGED', '2026-12-01T00:00:00Z') for i in range(20)]
    refusals = {
        'o/r#1': [('o/r#90 MERGED', '2026-12-01T00:00:00Z')],
        'o/r#2': [],
        'o/r#3': [('blockedBy', None)],
        'o/r#4': [('o/r#90 OPEN', None), ('blockedBy', None),
                  ('o/r#91 MERGED', '2026-12-01T00:00:00Z')],
        'o/r#5': [('o/r#90 OPEN (branch)', None)],
        'o/r#6': [('o/r#93 OPEN', None)],
        'o/r#8': [('closedBy', None)],
        'o/r#9': [('o/r#92 OPEN', None)],
        'o/r#10': [('o/r#92 OPEN (branch)', None)],
        'o/r#11': [('other/repo#5 OPEN', None)],
    }
    states_t4 = {key: None for key in t4_map}
    counts_t4, alarms_t4, free_t4 = finish(
        t4_map, states_t4, sorted(t4_map), refusals, pr_refs={'o/r#90', 'o/r#92'},
        counted_refs={'o/r#90'}, scripts=scripts, now=now)
    by_key_alarm = {alarm['key']: alarm for alarm in alarms_t4}
    expect('case 2: merged-part alarm and free clear',
           (counts_t4[FREE], counts_t4[WORKING], counts_t4[WAITS_ISSUE],
            by_key_alarm.get('merged-part:o/r#1', {}).get('reason'),
            [item['ref'] for item in free_t4]),
           (1, 3, 1, 'refused only by merged part: o/r#90', ['o/r#2']))
    expect('case 2: closedBy is a refused alarm, and fork or untrusted or foreign OPEN is refused',
           (by_key_alarm.get('refused:o/r#8', {}).get('reason'),
            by_key_alarm.get('refused:o/r#9', {}).get('reason'),
            by_key_alarm.get('refused:o/r#10', {}).get('reason'),
            by_key_alarm.get('refused:o/r#11', {}).get('reason')),
           ('test 4 refuses it: closedBy', 'test 4 refuses it: o/r#92 OPEN',
            'test 4 refuses it: o/r#92 OPEN (branch)',
            'test 4 refuses it: other/repo#5 OPEN'))
    long_counts, long_alarms, _long_free = finish(
        as_map([issue(20, labels=('triaged',))]), {'o/r#20': None}, ['o/r#20'],
        {'o/r#20': twenty}, pr_refs=set(), counted_refs=set(), scripts=scripts, now=now)
    expect('case 2: merged-part reason cut to 200',
           (len(long_alarms[0]['reason']), long_alarms[0]['reason'][:33],
            long_counts[FREE]),
           (200, 'refused only by merged part: o/r#', 0))

    # 3. chains through Backlog issues and open sub-issues.
    chain_issues = [
        issue(2, status='Backlog', labels=('triaged',), body='Blocked-by: o/r#3'),
        issue(3, status='Backlog', labels=('triaged',)),
    ]
    chain_counts, chain_alarms, _kinds, _since, chain_states, _cands, chain_free = pipeline(
        chain_issues, pr_refs=('o/r#90',), pr_waits={'o/r#90': {'o/r#2'}}, free=0)
    expect('case 3: a pull request reaches two Backlog issues and the end is free',
           (chain_states['o/r#2'], chain_states['o/r#3'], chain_counts[FREE],
            chain_counts[WAITS_ISSUE], chain_alarms, [item['ref'] for item in chain_free]),
           (WAITS_ISSUE, None, 1, 1, [], ['o/r#3']))
    behind = [
        issue(1, labels=('triaged',), body='Blocked-by: o/r#2'),
        issue(2, status='Backlog', labels=('triaged',), body='Blocked-by: o/r#3'),
        issue(3, status='Backlog', labels=('triaged',)),
    ]
    behind_counts, behind_alarms, _kinds, _since, behind_states, _cands, _free = pipeline(
        behind, free=0)
    expect('case 3: a chain behind an accepted issue reaches the same end',
           (behind_states['o/r#1'], behind_states['o/r#2'], behind_states['o/r#3'],
            behind_counts[FREE], behind_alarms),
           (WAITS_ISSUE, WAITS_ISSUE, None, 1, []))
    parent = [issue(4, labels=('triaged',), open_sub_issues=2)]
    parent_counts, parent_alarms, _kinds, _since, parent_states, _cands, _free = pipeline(
        parent, free=0)
    expect('case 3: a parent with open sub-issues is waits-issue and no alarm',
           (parent_states['o/r#4'], parent_counts[WAITS_ISSUE], parent_alarms),
           (WAITS_ISSUE, 1, []))

    # 4. circles.
    circle_issues = [issue(1, labels=('triaged',)), issue(2, labels=('triaged',)),
                     issue(3, labels=('triaged',))]
    circle_map = as_map(circle_issues)
    circle_pairs = [('o/r#1', 'o/r#2'), ('o/r#2', 'o/r#3'), ('o/r#3', 'o/r#1')]
    _order, cycles = deps.waiting_order(list(circle_map.values()), circle_pairs)
    circle_list = circle_alarms(cycles, circle_map, scripts)
    expect('case 4: a circle of three gives one alarm',
           (len(circle_list), circle_list[0]['key'], circle_list[0]['kind'],
            circle_list[0]['issue'], circle_list[0]['refs'], circle_list[0]['reason']),
           (1, 'circle:o/r#1->o/r#2->o/r#3', CIRCLE, None,
            ['o/r#1', 'o/r#2', 'o/r#3', 'o/r#1'],
            'circle o/r#1 -> o/r#2 -> o/r#3 -> o/r#1'))
    self_issue = [issue(4, labels=('triaged',))]
    self_map = as_map(self_issue)
    _order, self_cycles = deps.waiting_order(list(self_map.values()),
                                             [('o/r#4', 'o/r#4')])
    self_list = circle_alarms(self_cycles, self_map, scripts)
    expect('case 4: a self edge gives one circle alarm',
           (len(self_list), self_list[0]['key'], self_list[0]['reason']),
           (1, 'circle:o/r#4', 'circle o/r#4 -> o/r#4'))
    private_map = {**circle_map, 'o/r#2': dict(circle_map['o/r#2'], private=True)}
    private_list = circle_alarms(cycles, private_map, scripts)
    expect('case 4: a private issue in a circle is masked in its reason',
           private_list[0]['reason'],
           'circle o/r#1 -> a private repository -> o/r#3 -> o/r#1')
    many_refs = tuple(f'o/r#{100 + i}' for i in range(60))
    many_map = {ref.lower(): {'ref': ref, 'accepted': True, 'private': False,
                              'labels': []} for ref in many_refs}
    many_list = circle_alarms([many_refs], many_map, scripts)
    expect('case 4: a circle key longer than 500 is cut to 500',
           (len(many_list[0]['key']), many_list[0]['key'][:7],
            len(many_list[0]['reason'])),
           (500, 'circle:', 200))

    # 5. free-waiting alarms and free_since.
    free_issue = issue(1, labels=('triaged',))
    old = stamp(now - datetime.timedelta(hours=25))
    recent = stamp(now - datetime.timedelta(hours=1))
    prev = {'at': stamp(now), 'counts': {word: 0 for word in STATES}, 'alarms': [],
            'kinds': {}, 'free_since': {'o/r#1': old}}
    alarms5, _kinds5, since5 = merge_state(
        prev, [], [], [free_issue], 1, None, now)
    expect('case 5: a free issue 25 hours old with a slot gives free-waiting',
           ([alarm['key'] for alarm in alarms5], alarms5[0]['reason'],
            alarms5[0]['first_seen'], since5),
           (['free-waiting:o/r#1'], 'a slot was free and no pass took it', stamp(now),
            {'o/r#1': old}))
    for free_reason, want in (('daily-limit', 'the daily limit is reached'),
                              ('credit-refused', 'the credit word refused allows no start')):
        alarms_r, _kinds_r, _since_r = merge_state(
            prev, [], [], [free_issue], 1, free_reason, now)
        expect(f'case 5: free-waiting reason {free_reason}', alarms_r[0]['reason'], want)
    backlog = issue(2, status='Backlog', labels=('triaged',))
    prev2 = {'at': stamp(now), 'counts': {word: 0 for word in STATES}, 'alarms': [],
             'kinds': {}, 'free_since': {'o/r#2': old}}
    alarms_b, _kinds_b, _since_b = merge_state(
        prev2, [], [], [backlog], 1, 'daily-limit', now)
    expect('case 5: Backlog reason comes first', alarms_b[0]['reason'], 'it is in Backlog')
    expect('case 5: no new alarm with no free slot or an hour old',
           (merge_state(prev, [], [], [free_issue], 0, None, now)[0],
            merge_state({**prev, 'free_since': {'o/r#1': recent}}, [], [], [free_issue], 1,
                        None, now)[0]),
           ([], []))
    old_alarm = {'key': 'free-waiting:o/r#1', 'kind': FREE_WAITING, 'issue': 'o/r#1',
                 'refs': [], 'reason': 'an old reason', 'first_seen': stamp(
                     now - datetime.timedelta(hours=25))}
    prev_existing = {'at': stamp(now), 'counts': {word: 0 for word in STATES},
                     'alarms': [old_alarm],
                     'kinds': {FREE_WAITING: {'count': 1, 'last': old_alarm['first_seen'],
                                              'key': 'free-waiting:o/r#1'}},
                     'free_since': {'o/r#1': old}}
    alarms_existing, _kinds_e, _since_e = merge_state(
        prev_existing, [], [], [free_issue], 0, None, now)
    expect('case 5: an existing free-waiting alarm stays with free 0',
           (len(alarms_existing), alarms_existing[0]['first_seen'],
            alarms_existing[0]['reason']),
           (1, old_alarm['first_seen'], 'an old reason'))
    other = issue(2, labels=('triaged',))
    _a, _k, since_drop = merge_state(
        {**prev, 'free_since': {'o/r#1': old, 'o/r#2': old}}, [], [], [free_issue], 0,
        None, now)
    _a2, _k2, since_keep = merge_state(
        {**prev, 'free_since': since_drop}, [], [], [free_issue], 0, None, now)
    expect('case 5: free_since keeps an old stamp and drops a ref no longer free',
           (since_drop, since_keep), ({'o/r#1': old}, {'o/r#1': old}))

    # 6. merge_state keeps first_seen and kinds across resolved alarms.
    first = {'key': 'merged-part:o/r#1', 'kind': MERGED_PART, 'issue': 'o/r#1', 'refs': [],
             'reason': 'refused only by merged part: o/r#90', 'first_seen': stamp(now)}
    second = {'key': 'refused:o/r#2', 'kind': REFUSED, 'issue': 'o/r#2', 'refs': [],
              'reason': 'test 4 refuses it: closedBy', 'first_seen': stamp(now)}
    previous6 = {'at': stamp(now), 'counts': {word: 0 for word in STATES},
                 'alarms': [first],
                 'kinds': {MERGED_PART: {'count': 1, 'last': stamp(
                     now - datetime.timedelta(hours=1)), 'key': first['key']}},
                 'free_since': {}}
    alarms6, kinds6, _since6 = merge_state(
        previous6, [dict(first, first_seen=stamp(now)), second], [], [], 0, None, now)
    expect('case 6: first_seen preserved and a new key counted',
           ([alarm['key'] for alarm in alarms6], alarms6[0]['first_seen'],
            kinds6[MERGED_PART]['count'], kinds6[REFUSED]['count'],
            kinds6[REFUSED]['last'], kinds6[REFUSED]['key']),
           (sorted([first['key'], second['key']]), first['first_seen'], 1, 1, stamp(now),
            second['key']))
    previous6b = {'at': stamp(now), 'counts': {word: 0 for word in STATES},
                  'alarms': alarms6, 'kinds': kinds6, 'free_since': {}}
    alarms6b, kinds6b, _since6b = merge_state(previous6b, [first], [], [], 0, None, now)
    expect('case 6: a resolved key leaves alarms and keeps kinds',
           ([alarm['key'] for alarm in alarms6b], kinds6b[REFUSED]['count'],
            kinds6b[REFUSED]['key']),
           ([first['key']], 1, second['key']))
    with tempfile.TemporaryDirectory() as temp:
        status_missing, state_missing = read_state(temp)
        with open(os.path.join(temp, STATE_NAME), 'w', encoding='utf-8') as handle:
            handle.write('{')
        status_unread, state_unread = read_state(temp)
    expect('case 6: unread or missing state gives no previous',
           (status_missing, state_missing, status_unread, state_unread),
           ('missing', None, 'unread', None))

    # 7. status_lines, read_state, valid_state, reason cut and save_state modes.
    state7 = {'at': '2026-12-30T11:00:00Z',
              'counts': {WORKING: 1, FREE: 2, WAITS_ISSUE: 3, WAITS_PERSON: 4, WAITS_DATE: 5},
              'alarms': [
                  {'key': 'refused:o/r#2', 'kind': REFUSED, 'issue': 'o/r#2', 'refs': [],
                   'reason': 'test 4 refuses it: closedBy', 'first_seen': '2026-12-30T11:00:00Z'},
                  {'key': 'merged-part:o/r#1', 'kind': MERGED_PART, 'issue': 'o/r#1',
                   'refs': [], 'reason': 'refused only by merged part: o/r#90',
                   'first_seen': '2026-12-30T11:00:00Z'}],
              'kinds': {REFUSED: {'count': 1, 'last': '2026-12-30T11:00:00Z',
                                  'key': 'refused:o/r#2'},
                        MERGED_PART: {'count': 1, 'last': '2026-12-30T11:00:00Z',
                                      'key': 'merged-part:o/r#1'}},
              'free_since': {'o/r#3': '2026-12-30T11:00:00Z'}}
    with tempfile.TemporaryDirectory() as temp:
        folder = os.path.join(temp, 'states')
        expect('case 7: missing status line', status_lines(folder, now),
               ['issue states: no pass has read them'])
        save_state(folder, state7)
        expect('case 7: save_state writes 0600 in a 0700 folder',
               (os.stat(folder).st_mode & 0o777,
                os.stat(os.path.join(folder, STATE_NAME)).st_mode & 0o777,
                read_state(folder)[0]),
               (0o700, 0o600, 'ok'))
        expect('case 7: status lines', status_lines(folder, now),
               ['issue states working 1 free 2 waits-issue 3 waits-person 4 waits-date 5, '
                'read 2026-12-30T11:00:00Z',
                'alarm merged-part:o/r#1 merged-part refused only by merged part: o/r#90',
                'alarm refused:o/r#2 refused test 4 refuses it: closedBy'])
        with open(os.path.join(folder, STATE_NAME), 'w', encoding='utf-8') as handle:
            handle.write('{')
        expect('case 7: unread status line', status_lines(folder, now),
               ['issue states: unread'])
        expect('case 7: read_state returns unread', read_state(folder), ('unread', None))
    bad_reason = dict(state7, alarms=[dict(state7['alarms'][0], reason='x' * 501)])
    bad_print = dict(state7, alarms=[dict(state7['alarms'][0], reason='bad\x00')])
    bad_time = dict(state7, at='not-a-time')
    bad_shape = dict(state7, counts={'working': 1})
    expect('case 7: valid_state refuses bad strings, time and shape',
           (valid_state(state7), valid_state(bad_reason), valid_state(bad_print),
            valid_state(bad_time), valid_state(bad_shape)),
           (True, False, False, False, False))
    _c, reason_alarms, _f = finish(
        as_map([issue(1, labels=('triaged',))]), {'o/r#1': None}, ['o/r#1'],
        {'o/r#1': [('closedBy', None)] * 1 + [(f'o/r#{i} MERGED', None) for i in range(20)]},
        pr_refs=set(), counted_refs=set(), scripts=scripts, now=now)
    expect('case 7: a reason over 200 is cut to 200',
           (len(reason_alarms[0]['reason']),
            reason_alarms[0]['reason'].startswith('test 4 refuses it: ')),
           (200, True))

    # 8 and 9: the pass step, the fake reader's reads, read failures and dry run.
    class FakePassing:
        class ReadFailed(Exception):
            pass

        def __init__(self, folder, sessions=()):
            self._folder = folder
            self._sessions = list(sessions)

        def folder(self, _module):
            return self._folder

        def session_states(self, _junior):
            return list(self._sessions)

    class FakeModule:
        def __init__(self, folder, snapshot=None, alive=()):
            self._folder = folder
            self._snapshot = snapshot or {'rows': [], 'queue': []}
            self._alive = set(alive)

        def snapshot(self):
            return self._snapshot

        def is_alive(self, pid):
            return pid in self._alive

        def default_state_path(self):
            return os.path.join(self._folder, 'state.json')

    class FakeSonnets:
        OPEN_BOARD = 'is:pr is:open'

        def __init__(self, passing, nodes, fail=None):
            self.passing, self.nodes, self.fail = passing, nodes, fail

        def read_board(self, round_, passing, _stale, _board):
            if self.fail is not None:
                raise passing.ReadFailed(self.fail)
            round_.open_board_nodes = list(self.nodes)
            return list(self.nodes)

    class FakeJunior:
        LANE_ROLES = ('senior-engineer', 'lane')
        STALE_LANES_PATH = '/nonexistent/stale_lanes'

        def __init__(self, passing, running=()):
            self.passing = passing
            self.running = set(running)

        def load_beside(self, name, _path):
            if name == 'stale_lanes':
                return types.SimpleNamespace(
                    wait_author_trusted=wait_trusted,
                    ReviewTrustUnread=type('ReviewTrustUnread', (RuntimeError,), {}))
            if name == 'issue_status':
                return issue_status
            raise AssertionError(name)

        def load_unfinished_cap(self):
            return unfinished

        def load_sonnet_fallback(self):
            return fallback

        def launcher_running(self, session):
            return session in self.running

    class FakeRound:
        def __init__(self, folder, passing, graph, nodes, comments_fail=None,
                     refusals_fail=None, comments_fail_multi=False, refusals_fail_multi=False,
                     board_fail=None, trust_fail=None, dry=False, notes=None, tally=None,
                     at=None, starts=(), word='-', snapshot=None, alive=(), running=(),
                     comments_by_number=None, refusal_events=None):
            self.notes = list(notes or [])
            self.tally = dict(tally or {})
            self.memory = {'starts': list(starts)}
            self.word = word
            self.dry = dry
            self.board = None
            self.open_board_nodes = None
            self.passing = passing
            self.junior = FakeJunior(passing, running)
            self.module = FakeModule(folder, snapshot, alive)
            self.sonnets = FakeSonnets(passing, nodes, board_fail)
            self.graph = graph
            self.trust_fail = trust_fail
            self.trusted = trusted
            self._at = now if at is None else at
            self.comments_by_number = dict(comments_by_number or {})
            self.refusal_events = dict(refusal_events or {})
            self.gh_read = self.make_reader(
                comments_fail=comments_fail, refusals_fail=refusals_fail,
                comments_fail_multi=comments_fail_multi,
                refusals_fail_multi=refusals_fail_multi)
            self.calls = []

        def clock(self):
            return self._at

        def load_step(self, name):
            if name == 'orchestrator_sonnets':
                return self.sonnets
            raise AssertionError(name)

        def waiting_graph(self, _scripts):
            return self.graph

        def trust(self, _scripts):
            if self.trust_fail is not None:
                raise self.passing.ReadFailed(self.trust_fail)
            return self.trusted

        def read(self, function, *args):
            try:
                return function(*args)
            except Exception as err:
                first = (str(err).splitlines() or [''])[0]
                raise self.passing.ReadFailed(first or type(err).__name__)

        def make_reader(self, comments_fail=None, refusals_fail=None,
                        comments_fail_multi=False, refusals_fail_multi=False):
            round_ = self

            def reader(*args):
                round_.calls.append(args)
                if args[:2] == ('api', '--paginate'):
                    return 'calef\n'
                query = next((arg[len('query='):] for arg in args
                              if arg.startswith('query=')), '')
                if 'comments(last:100)' in query:
                    if comments_fail is not None:
                        raise deps.Failure(comments_fail)
                    aliases = re.findall(r'(i[0-9]+):issue\(number:([0-9]+)\)', query)
                    if comments_fail_multi and len(aliases) > 1:
                        raise deps.Failure('comments multi failed')
                    data = {}
                    for alias, number in aliases:
                        data[alias] = {'comments': {
                            'nodes': list(round_.comments_by_number.get(int(number), []))}}
                    return json.dumps({'data': {'repository': data}})
                if query == deps.REFUSALS_QUERY or 'fragment refusals' in query:
                    if refusals_fail is not None:
                        raise deps.Failure(refusals_fail)
                    aliases = re.findall(r'(i[0-9]+):issue\(number:([0-9]+)\)', query)
                    if refusals_fail_multi and len(aliases) > 1:
                        raise deps.Failure('refusals multi failed')
                    empty = {'blockedBy': {'nodes': []},
                             'closedByPullRequestsReferences': {'nodes': []},
                             'timelineItems': {'nodes': []}}

                    def refusal_issue(number):
                        data = dict(empty)
                        events = round_.refusal_events.get(int(number)) \
                            if number is not None else None
                        if events:
                            data['timelineItems'] = {'nodes': list(events)}
                        return data

                    if query == deps.REFUSALS_QUERY:
                        number = next((arg[len('number='):] for arg in args
                                       if arg.startswith('number=')), None)
                        return json.dumps({'data': {'repository': {
                            'issue': refusal_issue(number)}}})
                    data = {}
                    position = 0
                    while True:
                        found = re.search(
                            r'(r\d+):repository\(owner: "([^"]*)", name: "([^"]*)"\)\s*\{',
                            query[position:])
                        if not found:
                            break
                        alias = found.group(1)
                        brace = position + found.end() - 1
                        depth, end = 0, brace
                        for index in range(brace, len(query)):
                            if query[index] == '{':
                                depth += 1
                            elif query[index] == '}':
                                depth -= 1
                                if depth == 0:
                                    end = index
                                    break
                        text = query[brace + 1:end]
                        data[alias] = {
                            one: refusal_issue(number) for one, number in re.findall(
                                r'(i[0-9]+):issue\(number:\s*([0-9]+)\)', text)}
                        position = end + 1
                    if data:
                        return json.dumps({'data': data})
                    return json.dumps({'data': {'repository': {
                        alias: refusal_issue(number) for alias, number in aliases}}})
                raise AssertionError(f'unexpected read: {args}')

            return reader

        def board_node(self, number=90, body='**Lane:** x', branch='lane/7-fix',
                       author='m', fork=False, closes=()):
            return {
                'number': number, 'repository': {'nameWithOwner': 'o/r'},
                'headRefName': branch, 'isDraft': False, 'isCrossRepository': fork,
                'body': body, 'author': {'__typename': 'User', 'login': author},
                'pull_request': f'o/r#{number}',
                'closingIssuesReferences': {'nodes': [
                    {'number': close, 'repository': {'nameWithOwner': 'o/r'}}
                    for close in closes]},
                'labels': {'nodes': []},
                'comments': {'nodes': []}, 'reviews': {'nodes': []},
                'createdAt': '2026-12-01T00:00:00Z', 'lastEditedAt': None,
            }

    with tempfile.TemporaryDirectory() as temp:
        passing = FakePassing(temp)
        # case 2: branch lane/<N>- links through deps.refused_by.
        branch_issue = issue(7, labels=('triaged',))
        graph = {'issues': {'o/r#7': branch_issue}, 'edges': []}
        nodes = [{
            'number': 90, 'repository': {'nameWithOwner': 'o/r'},
            'headRefName': 'lane/7-fix', 'isDraft': False, 'isCrossRepository': False,
            'body': '**Lane:** x', 'author': {'__typename': 'User', 'login': 'm'},
            'pull_request': 'o/r#90',
            'closingIssuesReferences': {'nodes': []},
            'labels': {'nodes': []}, 'comments': {'nodes': []},
            'reviews': {'nodes': []}, 'createdAt': '2026-12-01T00:00:00Z',
            'lastEditedAt': None}]
        round_ = FakeRound(temp, passing, graph, nodes)
        result = issue_states(round_, passing, scripts, 2, 10, 5)
        status, saved = read_state(temp)
        expect('case 2: a branch lane/<N>- links through deps.refused_by',
               (result, status, saved['counts'][WORKING], saved['alarms']),
               ((2, 5, False), 'ok', 1, []))

    with tempfile.TemporaryDirectory() as temp:
        passing = FakePassing(temp)
        # case 8: the fake reader counts comments and test 4 reads only where the rule reads them.
        issues_list = []
        for number in range(1, 22):
            issues_list.append(issue(number, labels=('needs-owner',)))
        issues_list.append(issue(22, repo='o/other', labels=('needs-owner',)))
        for number in range(30, 51):
            issues_list.append(issue(number, labels=('triaged',)))
        issues_list.append(issue(51, repo='o/other', labels=('triaged',)))
        issues_list.append(issue(52, labels=()))
        graph = {'issues': as_map(issues_list), 'edges': []}
        round_ = FakeRound(temp, passing, graph, [])
        result = issue_states(round_, passing, scripts, 3, 10, 5)
        def is_test4(call):
            return any('fragment refusals' in arg or arg == 'query=' + deps.REFUSALS_QUERY
                       for arg in call)

        comment_calls = [call for call in round_.calls if 'comments(last:100)' in ' '.join(call)]
        test4_calls = [call for call in round_.calls if is_test4(call)]
        expect('case 8: comments and test 4 read counts',
               (result, len(comment_calls), len(test4_calls)),
               ((3, 5, False), 3, 1))
        # comments halving on failure.
        half_issues = [issue(1, labels=('needs-owner',)),
                       issue(2, labels=('needs-owner',))]
        half_round = FakeRound(temp, passing, {'issues': as_map(half_issues), 'edges': []}, [],
                               comments_fail_multi=True)
        half_result = issue_states(half_round, passing, scripts, 1, 10, 5)
        half_calls = [call for call in half_round.calls
                      if 'comments(last:100)' in ' '.join(call)]
        expect('case 8: comments halve on failure',
               (half_result, len(half_calls)), ((1, 5, False), 3))
        # test 4 halving on failure.
        t4_issues = [issue(number, labels=('triaged',)) for number in range(1, 5)]
        t4_round = FakeRound(temp, passing, {'issues': as_map(t4_issues), 'edges': []}, [],
                             refusals_fail_multi=True)
        t4_result = issue_states(t4_round, passing, scripts, 1, 10, 5)
        t4_calls = [call for call in t4_round.calls if is_test4(call)]
        expect('case 8: test 4 halves on failure',
               (t4_result, len(t4_calls)), ((1, 5, False), 7))

    # case 9: failed reads, existing file untouched, no new file, board fields and dry run.
    with tempfile.TemporaryDirectory() as temp:
        passing = FakePassing(temp)
        good_issue = issue(1, labels=('triaged',))
        good_graph = {'issues': {'o/r#1': good_issue}, 'edges': []}
        good_nodes = [{
            'number': 90, 'repository': {'nameWithOwner': 'o/r'},
            'headRefName': 'lane/x', 'isDraft': False, 'isCrossRepository': False,
            'body': '**Lane:** x', 'author': {'__typename': 'User', 'login': 'm'},
            'pull_request': 'o/r#90',
            'closingIssuesReferences': {'nodes': []},
            'labels': {'nodes': []}, 'comments': {'nodes': []},
            'reviews': {'nodes': []}, 'createdAt': '2026-12-01T00:00:00Z',
            'lastEditedAt': None}]
        existing = os.path.join(temp, STATE_NAME)
        with open(existing, 'w', encoding='utf-8') as handle:
            handle.write('sentinel')
        before = open(existing, 'rb').read()
        comment_graph = {'issues': {'o/r#1': issue(1, labels=('needs-owner',))}, 'edges': []}
        failures9 = [
            ('graph without issues', FakeRound(temp, passing, {'order': {}, 'cycles': []}, [])),
            ('graph empty with waiting-unread',
             FakeRound(temp, passing, {'issues': {}, 'edges': []}, [],
                       notes=['waiting-unread boom'])),
            ('graph empty with unblock-unread',
             FakeRound(temp, passing, {'issues': {}, 'edges': []}, [],
                       tally={('unblock-unread', 'x'): 1})),
            ('board read', FakeRound(temp, passing, good_graph, [], board_fail='board down')),
            ('comments read', FakeRound(temp, passing, comment_graph, [],
                                        comments_fail='comments down')),
            ('test 4 read', FakeRound(temp, passing, good_graph, [],
                                      refusals_fail='test 4 down')),
        ]
        got9 = []
        for label, round_ in failures9:
            result = issue_states(round_, passing, scripts, 4, 10, 5)
            unread_notes = [note for note in round_.notes
                            if note.startswith('issue-states-unread')]
            got9.append((label, result, len(unread_notes),
                         open(existing, 'rb').read() == before,
                         round_.board if label == 'board read' else 'x',
                         round_.open_board_nodes if label == 'board read' else 'x'))
        expect('case 9: failed reads note once, return unchanged and leave the file',
               got9,
               [(label, (4, 5, False), 1, True,
                 None if label == 'board read' else 'x',
                 None if label == 'board read' else 'x')
                for label, _round in failures9])
        os.unlink(existing)
        round_ = FakeRound(temp, passing, {'order': {}, 'cycles': []}, [])
        result = issue_states(round_, passing, scripts, 4, 10, 5)
        expect('case 9: a failed read writes no file when none exists',
               (result, os.path.exists(existing)), ((4, 5, False), False))
        dry_round = FakeRound(temp, passing, good_graph, [], dry=True)
        dry_result = issue_states(dry_round, passing, scripts, 2, 10, 5)
        expect('case 9: a dry run makes the reads and writes no file',
               (dry_result, os.path.exists(existing), bool(dry_round.calls)),
               ((2, 5, False), False, True))

    # 10. the pass step feeds every rule into the saved state.
    def step_node(number, body='**Lane:** x', author='m', fork=False, closes=(),
                  comment_nodes=()):
        return {
            'number': number, 'repository': {'nameWithOwner': 'o/r'},
            'headRefName': 'lane/x', 'isDraft': False, 'isCrossRepository': fork,
            'body': body, 'author': {'__typename': 'User', 'login': author},
            'pull_request': f'o/r#{number}',
            'closingIssuesReferences': {'nodes': [
                {'number': close, 'repository': {'nameWithOwner': 'o/r'}}
                for close in closes]},
            'labels': {'nodes': []}, 'comments': {'nodes': list(comment_nodes)},
            'reviews': {'nodes': []}, 'createdAt': '2026-12-01T00:00:00Z',
            'lastEditedAt': None,
        }

    step_issues = [
        issue(1, labels=('triaged',)), issue(2, labels=('triaged',)),
        issue(3, labels=('triaged',)), issue(4, labels=('triaged',)),
        issue(5, labels=('triaged',)),
        issue(6, status='Backlog', labels=('triaged',)),
        issue(7, status='Backlog', labels=('triaged',)),
        issue(8, status='Backlog', labels=('triaged',), open_sub_issues=1),
        issue(9, status='Backlog', labels=('triaged',), open_sub_issues=1),
        issue(10, labels=('needs-owner',)),
        issue(11, labels=('triaged',)), issue(12, labels=('triaged',)),
        issue(13, labels=('triaged',)), issue(14, labels=('triaged',)),
    ]
    step_graph = {
        'issues': as_map(step_issues),
        'edges': [('o/r#11', 'o/r#12', False), ('o/r#12', 'o/r#11', False)],
    }
    step_nodes = [
        step_node(90, body='**Lane:** x\nPart of #4'),
        step_node(91, closes=(5,)),
        step_node(92, body='**Lane:** x\nPart of #6', closes=(6,), fork=True),
        step_node(93, body='**Lane:** x\nPart of #7', closes=(7,), author='outsider'),
        step_node(94, body='**Lane:** x\nBlocked-by: o/r#8'),
        step_node(95, comment_nodes=({
            'body': 'WAITING o/r#9', 'createdAt': '2026-12-01T10:00:00Z',
            'author': {'__typename': 'User', 'login': 'm'},
            'lastEditedAt': None, 'editor': None},)),
    ]
    step_snapshot = {
        'rows': [{'pid': 101, 'lane': 'o/r#1'}],
        'queue': [{'args': {'agent': 'lane', 'issue': 'o/r#2'}}],
    }
    step_sessions = [{'agent': 'lane', 'session': 'ses_live', 'issue': 'o/r#3'}]
    step_kwargs = {
        'snapshot': step_snapshot, 'alive': {101}, 'running': {'ses_live'},
        'comments_by_number': {10: [comment('Ask: who?')]},
        'refusal_events': {14: [{
            '__typename': 'CrossReferencedEvent',
            'source': {'number': 90, 'state': 'MERGED',
                       'body': '**Lane:** x\nPart of #14',
                       'isCrossRepository': False,
                       'repository': {'nameWithOwner': 'o/r'},
                       'author': {'__typename': 'User', 'login': 'm'},
                       'mergedAt': '2026-12-01T00:00:00Z'}}]},
    }
    with tempfile.TemporaryDirectory() as temp:
        passing = FakePassing(temp, step_sessions)
        round_ = FakeRound(temp, passing, step_graph, step_nodes, **step_kwargs)
        result = issue_states(round_, passing, scripts, 0, 10, 5)
        status, saved = read_state(temp)
        expect('case 10: first pass feeds live lanes, board links and waits',
               (result, status, saved['counts']),
               ((0, 5, False), 'ok',
                {WORKING: 5, FREE: 1, WAITS_ISSUE: 4, WAITS_PERSON: 1, WAITS_DATE: 0}))
        expect('case 10: first pass circle and merged-part alarms, kinds and free_since',
               (saved['alarms'], saved['kinds'], saved['free_since']),
               ([{'key': 'circle:o/r#11->o/r#12', 'kind': CIRCLE, 'issue': None,
                  'refs': ['o/r#11', 'o/r#12', 'o/r#11'],
                  'reason': 'circle o/r#11 -> o/r#12 -> o/r#11',
                  'first_seen': stamp(now)},
                 {'key': 'merged-part:o/r#14', 'kind': MERGED_PART, 'issue': 'o/r#14',
                  'refs': [], 'reason': 'refused only by merged part: o/r#90',
                  'first_seen': stamp(now)}],
                {CIRCLE: {'count': 1, 'last': stamp(now),
                          'key': 'circle:o/r#11->o/r#12'},
                 MERGED_PART: {'count': 1, 'last': stamp(now),
                               'key': 'merged-part:o/r#14'}},
                {'o/r#13': stamp(now)}))
        expect('case 10: first pass status lines', status_lines(temp, now),
               [f'issue states working 5 free 1 waits-issue 4 waits-person 1 waits-date 0, '
                f'read {stamp(now)}',
                'alarm circle:o/r#11->o/r#12 circle circle o/r#11 -> o/r#12 -> o/r#11',
                'alarm merged-part:o/r#14 merged-part refused only by merged part: o/r#90'])

        later = now + datetime.timedelta(hours=25)
        round_ = FakeRound(temp, passing, step_graph, step_nodes, at=later,
                           starts=[stamp(now - datetime.timedelta(hours=1))],
                           **step_kwargs)
        result = issue_states(round_, passing, scripts, 1, 1, 5)
        status, saved = read_state(temp)
        free_alarm = next((alarm for alarm in saved['alarms']
                           if alarm['key'] == 'free-waiting:o/r#13'), None)
        circle_alarm = next((alarm for alarm in saved['alarms']
                             if alarm['key'] == 'circle:o/r#11->o/r#12'), None)
        expect('case 10: a second pass 25 hours later keeps first_seen and free_since',
               (result, status, saved['counts'], saved['free_since'],
                circle_alarm['first_seen'] if circle_alarm else None,
                free_alarm['first_seen'] if free_alarm else None,
                free_alarm['reason'] if free_alarm else None,
                saved['kinds']),
               ((1, 5, False), 'ok',
                {WORKING: 5, FREE: 1, WAITS_ISSUE: 4, WAITS_PERSON: 1, WAITS_DATE: 0},
                {'o/r#13': stamp(now)}, stamp(now), stamp(later),
                'the daily limit is reached',
                {CIRCLE: {'count': 1, 'last': stamp(now),
                          'key': 'circle:o/r#11->o/r#12'},
                 FREE_WAITING: {'count': 1, 'last': stamp(later),
                                'key': 'free-waiting:o/r#13'},
                 MERGED_PART: {'count': 1, 'last': stamp(now),
                               'key': 'merged-part:o/r#14'}}))
        expect('case 10: second pass status lines', status_lines(temp, later),
               [f'issue states working 5 free 1 waits-issue 4 waits-person 1 waits-date 0, '
                f'read {stamp(later)}',
                'alarm circle:o/r#11->o/r#12 circle circle o/r#11 -> o/r#12 -> o/r#11',
                'alarm free-waiting:o/r#13 free-waiting the daily limit is reached',
                'alarm merged-part:o/r#14 merged-part refused only by merged part: o/r#90'])

    with tempfile.TemporaryDirectory() as temp:
        passing = FakePassing(temp, step_sessions)
        old_free = stamp(now - datetime.timedelta(hours=25))
        save_state(temp, {
            'at': old_free, 'counts': {word: 0 for word in STATES}, 'alarms': [],
            'kinds': {}, 'free_since': {'o/r#13': old_free}})
        round_ = FakeRound(temp, passing, step_graph, step_nodes, word='refused',
                           **step_kwargs)
        result = issue_states(round_, passing, scripts, 1, 10, 0)
        status, saved = read_state(temp)
        free_alarm = next((alarm for alarm in saved['alarms']
                           if alarm['key'] == 'free-waiting:o/r#13'), None)
        expect('case 10: a credit pass gives the credit free-waiting reason',
               (result, status, saved['free_since'],
                free_alarm['reason'] if free_alarm else None,
                free_alarm['first_seen'] if free_alarm else None),
               ((1, 0, False), 'ok', {'o/r#13': old_free},
                'the credit word refused allows no start', stamp(now)))

    for failure in failures:
        print(f'orchestrator_issue_states selftest: {failure}', file=sys.stderr)
    if failures:
        return 1
    print(f'orchestrator_issue_states selftest: {cases} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(selftest() if '--selftest' in sys.argv[1:] else 2)
