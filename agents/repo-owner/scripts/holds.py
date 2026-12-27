#!/usr/bin/env python3
"""Record what a `blocked` hold waits for, list the held issues whose blockers have all landed, and
release a hold that its record explains.

    holds.py landed <owner>/<repo>
    holds.py hold <owner>/<repo> <N> --for <owner>/<repo>#<M> [--for ...]
    holds.py release <owner>/<repo>
    holds.py --selftest

`hold` puts `blocked` on one open issue and records what it waits for, each an open issue or pull
request of the trusted organizations. The record is a comment of this one form:

    Held for: <ref>[, <ref>]

    `blocked` comes off when all of these have landed and nothing else holds this issue.

The record of a hold is the newest trusted comment that is exactly that text and is not older than
the label. On an issue that `blocked` alone holds and that `landed` would list, `hold` records the
new wait and leaves the label on. It refuses every other issue that is already held. A record that
comes later than `RECORDED_WITHIN_MINUTES` after the label is one that `release` leaves to the
owner.

`landed` reads the open issues of one repository that carry `blocked`, in number order, and prints
`<ref> owner its blockers have landed: <ref> (<reason>)[, ...]` for each one whose hold looks over,
and `<ref> untrusted intake` for each one the trust gate does not accept, of which it reads nothing
more. It writes nothing on GitHub. The owner decides each row (`agents/repo-owner.md`, "Landed
holds"). A blocker that is an issue closed as completed by an account that is not trusted
(`trust.closer_trusted`) counts as landed for this list, with the reason `closed by another account
<time>`, so that the owner judges it. An edge that `deps.graph` prints still holds the issue.

The blockers of an issue are those of its record, its native dependencies, the `Blocked-by:` and
`Blocked on:` lines of its body, and the references of the trusted comments
`Dependency cleared: <ref> (<reason>)` posted since the label was put on, or of all of them when
that time is unknown. A comment by an author who is not trusted is never used, so it neither lists
an issue nor takes one off the list.

An issue stays held while an account other than its author and the members of the trusted
organizations was the last to edit a trusted author's comment (`altered` in `trust.py`): its words
are nobody's, and dropping it alone could end a hold it states. `landed` does not list the issue,
`hold` refuses it, and `release` prints `<ref> owner a comment was edited by another account`, also
when the hold has no record or a blocker is open. With another hold label, which is looked at first,
`release` prints nothing.

An issue is listed when it has a blocker and nothing below holds it:

- another hold label, which has its own mover;
- an open trusted `Ask:`, which `ruling.py asks` lists;
- a blocker that has not landed, or an edge into the issue that `deps.graph` prints, which covers a
  `Blocks:` line in another item of the repository;
- in a hold with no record, a label put on after the newest landing, since it was put on for
  another reason. `hold` read each blocker of its record as open just before it wrote the label, or
  the record alone on an issue that was held already;
- a trusted comment `Hold kept: <reason>` newer than the newest landing and the label: the owner
  has decided. A later landing puts the issue back on the list.

`release` takes `blocked`, and no other label, off each issue that `landed` would list and whose
hold has a record that explains all of it. Save for an edited comment as above, it prints nothing
for an issue that stays held, that is not accepted, or whose hold has no record. For each other one
it reads the edit time of the issue. It prints `<ref> owner <reason>`, and writes nothing, for the
first of these doubts that is true:

1. `the time of the label is unknown`;
2. `the record is not the label's`: the account that wrote the record is not the one that put the
   label on, the record came more than `RECORDED_WITHIN_MINUTES` after the label, or it was edited;
3. `<ref> is not in the trusted organizations`, of a blocker;
4. `<ref> is an issue, not a merged pull request`, of a blocker: a merge needs write access to the
   repository, but an author can close an issue of their own, so the owner reads who closed it and
   whether its work is done, both for `completed` and for `closed by another account`;
5. `a comment came after the hold`: a trusted comment other than the record was written or edited
   since the label, and is not a `Dependency cleared:` or a `Hold released:` comment with nothing
   after its list. A comment with the output of a reproduction is left out by
   `trust.outside_report`;
6. `the body changed after the hold`;
7. `a label or the title changed after the hold`, a ready label that was put on apart.

With no doubt it reads the issue again. When the issue is no longer open, or its labels, body,
update time or native dependencies are not those of the list, it writes nothing and prints `<ref>
changed while it was read, so the next run looks again`. Otherwise it posts `Hold released: <ref>
(<reason>)[, ...]`, unless the newest trusted comment is already that text, takes the label off and
prints `<ref> released <ref> (<reason>)[, ...]`.

Exit 0 on success, 1 when GitHub, the configuration or the read of one issue fails, 2 on bad usage.

Name: `holds.py`, `landed`, `hold`, `--for`, `release` and the comment forms `Hold kept:`,
`Held for:` and `Hold released:` are provisional (nifeos/agent_workflow#574).

BUGS. A hold whose reason names its blocker only in prose has no blocker here and is not listed. A
blocker closed without landing still blocks and is not listed. At most 1000 held issues are read. A
`Blocks:` line in an item of another repository is not seen, since `deps.graph` reads one
repository. A person who adds `blocked` between the read of `hold` and its write is not noticed, and
the record then explains a hold that has a second reason. When the comment fails after the label, or
GitHub takes the label from a call that then fails, the issue is held with no record, and only the
error of that run says so. When `hold` records a new wait on an issue that is held already, a
release between its last read and the comment is not seen, and the record then stands on an issue
that nothing holds. Another `hold` in that moment is not seen either, and only the newer of the two
records counts. When `hold` records a wait within `RECORDED_WITHIN_MINUTES` of a label that was put
on with no record, `release` takes that record as the whole reason of the hold. On an issue that
nothing holds, `hold` does not ask whether the issue is accepted, as `triage.py hold` does not, and
`landed` reports an issue that is not as `untrusted intake`. A hold whose only edge is a `Blocks:`
line in another item is not listed once that item closes, since `deps.graph` reads open items. In
`release`, a change between the second read and the removal of the label is not seen; that is the
time of two calls. The second read is of the issue alone, so a `Blocks:` line added to another item
after the graph was read, or a blocker opened again after it was read, is not seen. A comment or a
new title in the same second as the last change before the list is not seen. A deleted comment
leaves no trace, so a second reason that was deleted before the run holds nothing. Every agent of
one account looks the same, so the record says which account held the issue and not which agent.
"""

import collections
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import deps  # noqa: E402
import palette  # noqa: E402
import ruling  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

HOLD = ruling.HOLD
CLEARED = re.compile(r'Dependency cleared: (\S+) \([^\n]+\)')
KEPT = 'Hold kept: '
HELD = ('Held for: {refs}\n\n'
        '`blocked` comes off when all of these have landed and nothing else holds this issue.')
RECORD = re.compile(re.escape(HELD).replace(re.escape('{refs}'), '(.+)'))
RELEASED = 'Hold released: '
RECORDED_WITHIN_MINUTES = 5
# One blocker and its reason, for the comments that `doubt` passes over: nothing may follow them.
ITEM = r'\S+ \([^()\n]+\)'
CLEARED_ALONE = re.compile(f'Dependency cleared: {ITEM}')
RELEASED_ALONE = re.compile(f'{RELEASED}{ITEM}(?:, {ITEM})*')
FIELDS = 'number,author,labels,body,blockedBy,updatedAt'
UNTRUSTED = 'untrusted intake'
ALTERED = 'a comment was edited by another account'
Finding = collections.namedtuple('Finding', 'listed landed_on comments events since record')
USAGE = __doc__.split('\n\n')[1]


def gh(*args):
    try:
        run = subprocess.run(['gh', *args], capture_output=True, text=True,
                             timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise config.Failure(f'gh timed out after {config.GH_TIMEOUT} s')
    if run.returncode != 0:
        raise config.Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def parsed(out, what):
    """The JSON list in one answer of `gh`."""
    try:
        found = json.loads(out)
    except ValueError:
        raise config.Failure(f'{what}: the answer is not JSON')
    if not isinstance(found, list):
        raise config.Failure(f'{what}: the answer is not a list')
    return found


def held_issues(repo):
    """The open issues that carry the hold label, in number order."""
    listed = parsed(gh('issue', 'list', '-R', repo, '--state', 'open', '--label', HOLD,
                       '--json', FIELDS, '--limit', '1000'), repo)
    for issue in listed:
        number = issue.get('number') if isinstance(issue, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: an issue in the list has no number')
    return sorted(listed, key=lambda issue: issue['number'])


def check_issue(issue):
    """Refuse a listed issue whose labels, author or body cannot be read."""
    labels = issue.get('labels')
    if not isinstance(labels, list) or not all(
            isinstance(label, dict) and isinstance(label.get('name'), str) for label in labels):
        raise config.Failure('the issue has no label list')
    author = issue.get('author')
    if not isinstance(author, dict) or not isinstance(author.get('login'), str):
        raise config.Failure('the issue has no author')
    if not isinstance(issue.get('body'), str):
        raise config.Failure('the issue has no body')


def trusted_comments(repo, number, trusted):
    """The comments of one issue whose author is trusted, without the output of a reproduction,
    and whether another account, not a member's, edited a trusted one last."""
    path = f'repos/{repo}/issues/{number}/comments?per_page=100'
    pages = parsed(gh('api', '--paginate', '--slurp', path), path)
    if not all(isinstance(page, list) for page in pages):
        raise config.Failure(f'{path}: a page is not a list')
    kept = []
    for comment in (comment for page in pages for comment in page):
        if (not isinstance(comment, dict) or 'user' not in comment
                or not isinstance(comment['user'], (dict, type(None)))):
            raise config.Failure(f'{path}: a comment has no author')
        if not ruling.trusted_ask(comment['user'], trusted):
            continue
        if not all(isinstance(comment.get(key), str) for key in ('body', 'created_at')):
            raise config.Failure(f'{path}: a comment has no body or time')
        kept.append(comment)
    edited = trust.altered(kept, lambda user: trust.human_member(user, trusted), run=gh)
    kept = [comment for comment in kept
            if not trust.outside_report(comment['user']['login'], comment['body'], trusted.bots)]
    return kept, bool(edited)


def labelled_since(events):
    """The time of the newest `labeled` event for the hold, or None when it is unknown."""
    times = [event['created_at'] for event in events or []
             if event['event'] == 'labeled' and event['label'] == HOLD]
    return max(times, default=None)


def dependencies(repo, issue):
    """The references of the native dependencies of one read of an issue, and their count."""
    native = issue.get('blockedBy')
    nodes = native.get('nodes') if isinstance(native, dict) else None
    if not isinstance(nodes, list):
        raise config.Failure('the issue has no list of native dependencies')
    total = native.get('totalCount')
    if not isinstance(total, int) or isinstance(total, bool) or total > len(nodes):
        raise config.Failure('GitHub gave only some of its native dependencies')
    found = set()
    for node in nodes:
        url = node.get('url') if isinstance(node, dict) else None
        target = deps.normalize(url, repo) if isinstance(url, str) else None
        if target is None:
            raise config.Failure('a native dependency cannot be read')
        found.add(target)
    return found, total


def blockers(repo, issue, comments, since):
    """The references this issue waits on or has waited on."""
    found, _ = dependencies(repo, issue)
    found.update(target for kind, target in deps.refs(issue['body'], repo)
                 if kind == 'blocked-by')
    for comment in comments:
        cleared = CLEARED.fullmatch(comment['body'].rstrip())
        if cleared is None or (since is not None and comment['created_at'] < since):
            continue
        ref = cleared.group(1)
        if deps.FULL.fullmatch(ref) or deps.HASH.fullmatch(ref):
            found.add(deps.normalize(ref, repo))
    return sorted(found)


def record(comments, since):
    """The record of this hold as `(comment, references)`, or None when it has none."""
    found = None
    for comment in sorted(comments, key=lambda comment: comment['created_at']):
        if since is not None and comment['created_at'] < since:
            continue
        match = RECORD.fullmatch(comment['body'].rstrip())
        if match is None:
            continue
        refs = match.group(1).split(', ')
        if all(deps.ISSUE_REF.fullmatch(ref) for ref in refs):
            found = comment, refs
    return found


def landing(ref, trusted):
    """`(reason, time, merged)` when the blocker has landed, or None while it still blocks.
    `merged` is true when the blocker is a pull request. An issue closed as completed by another
    account has landed for the list, so that the owner judges it."""
    target = deps.target_state(ref, trusted)
    if target['kind'] != 'missing' and (
            target.get('state') not in ('open', 'closed')
            or not isinstance(target.get('merged_at'), (str, type(None)))):
        raise config.Failure(f'{ref}: the state of the blocker cannot be read')
    reason = deps.clear_reason(target)
    if deps.closed_by_another(target):
        reason = f"closed by another account {target.get('closed_at')}"
    if reason is None:
        return None
    at = target.get('merged_at') or target.get('closed_at')
    if not isinstance(at, str):
        raise config.Failure(f'{ref}: the blocker has no time of landing')
    return reason, at, target['kind'] == 'pull-request'


class Graph:
    """The active edges of one repository, read at most once, when an issue first needs them."""

    def __init__(self, repo, settings, trusted):
        self.arguments = (repo, settings, trusted)
        self.edges = None
        self.failure = None

    def blocks(self, ref):
        """True when an active edge leads into `ref`."""
        if self.edges is None and self.failure is None:
            try:
                self.edges = deps.graph(*self.arguments)
            except config.Failure as err:
                self.failure = err
            except (ValueError, KeyError, TypeError, AttributeError) as err:
                self.failure = config.Failure(f'the graph read is malformed: {err!r}')
        if self.failure is not None:
            raise self.failure
        return any(blocked.lower() == ref.lower() for _, blocked in self.edges)


def examine(repo, issue, labels, trusted, graph):
    """None when the issue stays held, `UNTRUSTED` when the trust gate does not accept it, `ALTERED`
    when another account edited a trusted author's comment, and otherwise what was found of a hold
    that looks over."""
    check_issue(issue)
    number = issue['number']
    ref = f'{repo}#{number}'
    if not triage.issue_accepted(repo, issue, trusted, run=gh):
        return UNTRUSTED
    if triage.names(issue) & (set(labels['holds']) - {HOLD}):
        return None
    comments, altered = trusted_comments(repo, number, trusted)
    if altered:
        return ALTERED
    ask = ruling.newest_ask(comments, lambda user: True)
    if ask is not None and not ruling.ask_ruled(comments, trusted, ask['created_at']):
        return None
    events = trust.timeline(repo, number, run=gh)
    since = labelled_since(events)
    recorded = record(comments, since)
    refs = recorded[1] if recorded else []
    waited_on = sorted({*blockers(repo, issue, comments, since), *refs})
    if not waited_on:
        return None
    landed_on = []
    for target in waited_on:
        found = landing(target, trusted)
        if found is None:
            return None
        landed_on.append((target, *found))
    if graph.blocks(ref):
        return None
    newest = max(at for _, _, at, _ in landed_on)
    if not recorded and since is not None and newest < since:
        return None
    floor = newest if since is None else max(newest, since)
    if any(comment['body'].startswith(KEPT) and comment['body'][len(KEPT):].strip()
           and comment['created_at'] > floor for comment in comments):
        return None
    listed = ', '.join(f'{target} ({reason})' for target, reason, _, _ in landed_on)
    return Finding(listed, landed_on, comments, events, since, recorded)


def look(repo, issue, settings, trusted, graph):
    """The line `landed` prints for one held issue, or None when it stays held."""
    finding = examine(repo, issue, settings['labels'], trusted, graph)
    if finding is None or finding is ALTERED:
        return None
    ref = f'{repo}#{issue["number"]}'
    if finding is UNTRUSTED:
        return f'{ref} {UNTRUSTED}'
    return f'{ref} owner its blockers have landed: {finding.listed}'


def answered(out, what):
    """The JSON object in one answer of `gh`."""
    try:
        found = json.loads(out)
    except ValueError:
        raise config.Failure(f'{what}: the answer is not JSON')
    if not isinstance(found, dict):
        raise config.Failure(f'{what}: the answer is not an object')
    return found


def update_time(comment):
    """When a comment was last written."""
    if not isinstance(comment.get('updated_at'), str):
        raise config.Failure('a comment has no update time')
    return comment['updated_at']


def doubt(finding, edited_at, settings):
    """Why the record does not explain the whole hold, or None. It makes no call to GitHub."""
    since = finding.since
    if since is None:
        return 'the time of the label is unknown'
    recorded = finding.record[0]
    label = [event for event in finding.events
             if event['event'] == 'labeled' and event['label'] == HOLD][-1]
    actor = label['actor']['login']
    updated = update_time(recorded)
    late = datetime.timedelta(minutes=RECORDED_WITHIN_MINUTES)
    if (actor is None or recorded['user']['login'].lower() != actor.lower()
            or trust._when(recorded['created_at']) - trust._when(since) > late
            or updated != recorded['created_at']):
        return "the record is not the label's"
    organizations = {org.lower() for org in settings['trust']['organizations']}
    for target, _, _, _ in finding.landed_on:
        if target.split('/')[0].lower() not in organizations:
            return f'{target} is not in the trusted organizations'
    for target, _, _, merged in finding.landed_on:
        if not merged:
            return f'{target} is an issue, not a merged pull request'
    for comment in finding.comments:
        if comment is recorded:
            continue
        body = comment['body'].rstrip()
        if (update_time(comment) >= since and not CLEARED_ALONE.fullmatch(body)
                and not RELEASED_ALONE.fullmatch(body)):
            return 'a comment came after the hold'
    if edited_at is not None and edited_at >= since:
        return 'the body changed after the hold'
    for event in finding.events:
        ready = event['event'] == 'labeled' and event['label'] in settings['labels']['ready']
        if event['created_at'] >= since and event is not label and not ready:
            return 'a label or the title changed after the hold'
    return None


def unchanged(repo, issue):
    """True when the issue, read again, is open and is what the list said."""
    number = issue['number']
    ref = f'{repo}#{number}'
    found = answered(gh('issue', 'view', str(number), '-R', repo, '--json', f'state,{FIELDS}'),
                     ref)
    check_issue(found)
    if found.get('number') != number or not isinstance(found.get('state'), str):
        raise config.Failure('the second read has no number or state')
    if not all(isinstance(read.get('updatedAt'), str) for read in (issue, found)):
        raise config.Failure('the issue has no update time')
    before, after = dependencies(repo, issue), dependencies(repo, found)
    return (found['state'] == 'OPEN' and triage.names(found) == triage.names(issue)
            and found['body'] == issue['body'] and found['updatedAt'] == issue['updatedAt']
            and after == before)


def let_go(repo, issue, settings, trusted, graph):
    """Release one held issue when its record explains the hold, and return the line to print."""
    finding = examine(repo, issue, settings['labels'], trusted, graph)
    if finding is ALTERED:
        return f'{repo}#{issue["number"]} owner {ALTERED}'
    if finding is None or finding is UNTRUSTED or finding.record is None:
        return None
    number = str(issue['number'])
    ref = f'{repo}#{number}'
    edited_at, _ = trust.issue_edits(repo, issue['number'], run=gh)
    reason = doubt(finding, edited_at, settings)
    if reason is not None:
        return f'{ref} owner {reason}'
    if not unchanged(repo, issue):
        return f'{ref} changed while it was read, so the next run looks again'
    text = f'{RELEASED}{finding.listed}'
    newest = sorted(finding.comments, key=lambda comment: comment['created_at'])[-1]
    if newest['body'] != text:
        gh('api', f'repos/{repo}/issues/{number}/comments', '-f', f'body={text}')
    gh('issue', 'edit', number, '-R', repo, '--remove-label', HOLD)
    return f'{ref} released {finding.listed}'


def each_held(repo, settings, act):
    """Print what `act` returns for each held issue, and go on after one that fails."""
    trusted = trust.load_trust(settings, run=gh)
    graph = Graph(repo, settings, trusted)
    code = 0
    for issue in held_issues(repo):
        try:
            line = act(repo, issue, settings, trusted, graph)
        except config.Failure as err:
            print(f'holds.py: {repo}#{issue["number"]}: {err}', file=sys.stderr)
            code = 1
            continue
        if line is not None:
            print(line)
    return code


def waited_for(values, ref, organizations):
    """The `--for` values of `hold`, each once, or a Failure that names the one refused."""
    found = {}
    for value in values:
        match = deps.ISSUE_REF.fullmatch(value)
        if match is None:
            raise config.Failure(f'{value}: not <owner>/<repo>#<number>')
        if match.group(1).split('/')[0].lower() not in {org.lower() for org in organizations}:
            raise config.Failure(f'{value}: not in a trusted organization')
        if match.group(2).startswith('0'):
            raise config.Failure(f'{value}: the number begins with 0')
        if value.lower() == ref.lower():
            raise config.Failure(f'{value}: an issue cannot wait for itself')
        found.setdefault(value.lower(), value)
    return list(found.values())


def check_holdable(repo, number, labels):
    """Refuse what `hold` cannot take: all but an open issue that nothing holds, or that `blocked`
    alone holds. True when the issue is held already."""
    ref = f'{repo}#{number}'
    try:
        found = json.loads(gh('api', f'repos/{repo}/issues/{number}'))
    except ValueError:
        raise config.Failure(f'{ref}: the answer is not JSON')
    if not isinstance(found, dict) or not isinstance(found.get('state'), str):
        raise config.Failure(f'{ref}: the issue has no state')
    listed = found.get('labels')
    if not isinstance(listed, list) or not all(
            isinstance(label, dict) and isinstance(label.get('name'), str) for label in listed):
        raise config.Failure(f'{ref}: the issue has no label list')
    if found.get('pull_request') is not None:
        raise config.Failure(f'{ref} is a pull request')
    if found['state'] != 'open':
        raise config.Failure(f'{ref} is not open')
    holding = sorted(triage.names(found) & {*labels['holds'], HOLD})
    if holding and holding != [HOLD]:
        raise config.Failure(f'{ref} is already held by {", ".join(holding)}; say the second '
                             'reason in a comment')
    return bool(holding)


def landed_hold(repo, number, settings, trusted):
    """The issue that `blocked` holds, as `gh issue view` answers it, when `landed` would list it.
    Every other issue, and one that changes while it is read, is a Failure."""
    ref = f'{repo}#{number}'
    changed = f'{ref} changed while it was read; run `hold` again'
    issue = answered(gh('issue', 'view', number, '-R', repo, '--json', FIELDS), ref)
    check_issue(issue)
    if issue.get('number') != int(number):
        raise config.Failure('the read has another number')
    if HOLD not in triage.names(issue):
        raise config.Failure(changed)
    finding = examine(repo, issue, settings['labels'], trusted, Graph(repo, settings, trusted))
    if finding is ALTERED:
        raise config.Failure(f'{ref} is already held by {HOLD}, and {ALTERED}')
    if finding is None or finding is UNTRUSTED:
        raise config.Failure(f'{ref} is already held by {HOLD}; say the second reason in a comment')
    if not unchanged(repo, issue):
        raise config.Failure(changed)
    return issue


def write_record(repo, number, refs, trusted):
    """Post the record, or raise a Failure that says why no script will read it."""
    out = gh('api', f'repos/{repo}/issues/{number}/comments', '-f',
             f'body={HELD.format(refs=refs)}')
    try:
        login = json.loads(out)['user']['login']
    except (ValueError, KeyError, TypeError):
        login = None
    if not isinstance(login, str):
        raise config.Failure('the answer to the comment names no author')
    if not trust.author_trusted(login, trusted):
        raise config.Failure(f'the author of the comment, {login}, is not trusted, so no script '
                             'will read it')


def hold(repo, number, values, settings):
    """Put one issue on hold for `values`, and record them."""
    ref = f'{repo}#{number}'
    wanted = waited_for(values, ref, settings['trust']['organizations'])
    held_already = check_holdable(repo, number, settings['labels'])
    trusted = trust.load_trust(settings, run=gh)
    for value in wanted:
        target = deps.target_state(value, trusted)
        if (target['kind'] == 'missing' or target.get('state') != 'open'
                or target.get('merged_at')):
            raise config.Failure(f'{value}: not open, so there is nothing to wait for')
    if held_already:
        landed_hold(repo, number, settings, trusted)
    else:
        palette.ensure(gh, repo, HOLD, palette.color('blocked'),
                       'Held: not claimable until the hold is cleared.')
        gh('issue', 'edit', number, '-R', repo, '--add-label', HOLD)
    refs = ', '.join(wanted)
    try:
        write_record(repo, number, refs, trusted)
    except config.Failure as err:
        then = 'run `hold` again'
        if not held_already:
            then = (f'take it off with `triage.py release {repo} {number} --label {HOLD}`, '
                    f'then {then}')
        raise config.Failure(
            f'{ref}: the reason is not recorded: {err}. `{HOLD}` stays on; {then}')
    print(f'{ref} held for {refs}')
    return 0


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    if (len(argv) == 2 and argv[0] in ('landed', 'release')
            and ruling.REPOSITORY.fullmatch(argv[1])):
        try:
            act = look if argv[0] == 'landed' else let_go
            return each_held(argv[1], config.load(), act)
        except config.Failure as err:
            print(f'holds.py: {err}', file=sys.stderr)
            return 1
    if (len(argv) >= 5 and argv[0] == 'hold' and len(argv) % 2 == 1
            and ruling.REPOSITORY.fullmatch(argv[1]) and re.fullmatch(r'[1-9][0-9]*', argv[2])
            and all(word == '--for' for word in argv[3::2])):
        try:
            return hold(argv[1], argv[2], argv[4::2], config.load())
        except config.Failure as err:
            print(f'holds.py: {err}', file=sys.stderr)
            return 1
    print(USAGE, file=sys.stderr)
    return 2


class FakeGitHub:
    """The issues, pull requests, comments and events of the self-test, behind one `gh`.

    It answers the reads of `landed`, `hold` and `release`, takes the three writes of `hold` and
    the removal of a label, and raises on every other call. Every write but a new native dependency
    moves the update time of its issue."""

    def __init__(self):
        self.items = {}
        self.calls = []
        self.unknown = []
        self.failing = set()
        self.writes = []
        self.now = None
        self.commenter = 'member'
        self.tick = 0
        self.omit = set()
        self.omit_view = set()
        self.before_view = None

    def touch(self, ref):
        self.tick += 1
        self.items[ref]['updated'] = f'update {self.tick}'

    def add(self, ref, pull=False, labels=(), body='', author='member', native=()):
        self.items[ref] = {
            'pull': pull, 'labels': None if labels is None else list(labels), 'body': body,
            'author': author,
            'native': list(native), 'unread': 0, 'state': 'open', 'state_reason': None,
            'closed_at': None, 'closed_by': None,
            'merged_at': None, 'comments': [], 'events': [], 'long': False,
            'edited': None}
        self.touch(ref)
        return self.items[ref]

    def comment(self, ref, at, body, user='member'):
        self.items[ref]['comments'].append(
            {'created_at': at, 'updated_at': at, 'body': body,
             'node_id': f'{ref} {len(self.items[ref]["comments"])}',
             'user': {'login': user, 'type': 'User'}})
        self.touch(ref)

    def hold(self, ref, at, label=HOLD):
        self.items[ref]['events'].append(
            {'event': 'labeled', 'created_at': at, 'label': label,
             'actor': {'login': 'member', 'type': 'User'}, 'app': False})
        self.touch(ref)

    def close(self, ref, at, merged=False, reason='completed', by='member'):
        item = self.items[ref]
        item.update(state='closed', closed_at=at, state_reason=None if item['pull'] else reason,
                    closed_by=by, merged_at=at if merged else None)
        self.touch(ref)

    def listed(self, repo, pull, label=None):
        found = []
        for ref, item in self.items.items():
            owner_repo, _, number = ref.partition('#')
            if (owner_repo != repo or item['pull'] != pull or item['state'] != 'open'
                    or (label is not None and label not in item['labels'])):
                continue
            nodes = [{'url': 'https://github.com/' + target.replace('#', '/issues/')}
                     for target in item['native']]
            found.append({'number': int(number), 'body': item['body'],
                          'labels': [{'name': name} for name in item['labels']],
                          'author': {'login': item['author'], 'is_bot': False},
                          'blockedBy': {'nodes': nodes,
                                        'totalCount': len(nodes) + item['unread']},
                          'updatedAt': item['updated']})
        return found[::-1]

    def fields(self, found, names, omit):
        """What `--json <names>` answers of one item, without the fields `omit` holds."""
        return {name: found[name] for name in names.split(',')
                if name in found and name not in omit}

    def view(self, repo, number, names):
        if self.before_view:
            change, self.before_view = self.before_view, None
            change()
        item = self.items[f'{repo}#{number}']
        every = dict(item, state='open', labels=item['labels'] or [])
        found = next(one for one in self.listed_of(every, repo, number))
        found['state'] = item['state'].upper()
        return json.dumps(self.fields(found, names, self.omit | self.omit_view))

    def listed_of(self, item, repo, number):
        """The one item as the list answers it, whatever its state."""
        saved, self.items = self.items, {f'{repo}#{number}': item}
        try:
            return self.listed(repo, item['pull'])
        finally:
            self.items = saved

    def __call__(self, *args, input_text=None):
        if not all(isinstance(arg, str) for arg in args):
            raise TypeError(f'an argument is not a string: {args}')
        self.calls.append(args)
        if args in self.failing or args[:4] in self.failing or args[:2] in self.failing:
            raise config.Failure('the read failed')
        if args[:2] == ('label', 'create'):
            self.writes.append(args)
            return ''
        if args[:2] == ('issue', 'edit') and len(args) == 7 and args[5] == '--add-label':
            ref = f'{args[4]}#{args[2]}'
            self.writes.append(args)
            if args[6] not in self.items[ref]['labels']:
                self.items[ref]['labels'].append(args[6])
                self.hold(ref, self.now, args[6])
            return ''
        if args[:2] == ('issue', 'edit') and len(args) == 7 and args[5] == '--remove-label':
            ref = f'{args[4]}#{args[2]}'
            self.writes.append(args)
            self.items[ref]['labels'].remove(args[6])
            self.hold(ref, self.now, args[6])
            self.items[ref]['events'][-1]['event'] = 'unlabeled'
            return ''
        if args[:2] == ('issue', 'view') and len(args) == 7:
            return self.view(args[4], args[2], args[6])
        if args[:2] == ('api', 'graphql') and args[3].startswith('ids[]='):
            nodes = [found for item in self.items.values() for found in item['comments']
                     if f'ids[]={found["node_id"]}' in args]
            return json.dumps([
                {'id': found['node_id'], 'body': found['body'],
                 'lastEditedAt': (found.get('editor') or found.get('edited')) and 'later',
                 'author': {'__typename': 'User', 'login': found['user']['login']},
                 'editor': found.get('editor')} for found in nodes])
        if args[:2] == ('api', 'graphql'):
            values = dict(word.split('=', 1) for word in args[3:10:2])
            item = self.items[f'{values["owner"]}/{values["name"]}#{values["number"]}']
            return json.dumps({'__typename': 'Issue', 'lastEditedAt': item['edited'],
                               'timelineItems': {'totalCount': len(item['events'])}})
        if args[0] == 'api' and len(args) in (2, 4):
            one = re.fullmatch(r'repos/(.+)/issues/([0-9]+)(/comments)?', args[1])
            if one and one[3] and args[2:3] == ('-f',):
                self.writes.append(args)
                self.comment(f'{one[1]}#{one[2]}', self.now, args[3].removeprefix('body='),
                             user=self.commenter)
                return json.dumps({'user': {'login': self.commenter}})
            if one and not one[3] and len(args) == 2:
                item = self.items[f'{one[1]}#{one[2]}']
                found = {'state': item['state']}
                if item['labels'] is not None:
                    found['labels'] = [{'name': name} for name in item['labels']]
                if item['pull']:
                    found['pull_request'] = {'merged_at': item['merged_at']}
                return json.dumps(found)
        if args[:2] == ('api', '--paginate') and args[2].startswith('orgs/'):
            return 'member\nother\n'
        if args[:2] in (('issue', 'list'), ('pr', 'list')) and input_text is None:
            label = args[args.index('--label') + 1] if '--label' in args else None
            names = args[args.index('--json') + 1]
            return json.dumps([self.fields(found, names, self.omit)
                               for found in self.listed(args[3], args[0] == 'pr', label)])
        if args[:3] == ('api', '--paginate', '--slurp') and len(args) == 4:
            found = re.fullmatch(r'repos/(.+)/issues/([0-9]+)/comments\?per_page=100', args[3])
            if found:
                return json.dumps([self.items[f'{found[1]}#{found[2]}']['comments']])
        if args[0] == 'api' and len(args) == 4 and args[2] == '--jq':
            page = re.fullmatch(r'repos/(.+)/issues/([0-9]+)/timeline\?per_page=100&page=[0-9]+',
                                args[1])
            if page:
                item = self.items[f'{page[1]}#{page[2]}']
                size = 100 if item['long'] else len(item['events'])
                return '\n'.join([str(size), *map(json.dumps, item['events'])])
            state = re.fullmatch(r'repos/(.+)/issues/([0-9]+)', args[1])
            if state:
                item = self.items.get(f'{state[1]}#{state[2]}')
                if item is None:
                    raise config.Failure('gh: Not Found (HTTP 404)')
                pull = {'merged_at': item['merged_at']} if item['pull'] else None
                return json.dumps({'state': item['state'], 'state_reason': item['state_reason'],
                                   'closed_at': item['closed_at'],
                                   'closed_by': item['closed_by'], 'pull_request': pull})
        self.unknown.append(args)
        raise config.Failure(f'unexpected call {args}')


def selftest():
    global gh
    saved = gh, deps.gh, triage.gh, os.environ.pop(config.ENV, None)
    fake = FakeGitHub()
    gh = deps.gh = triage.gh = fake
    try:
        cases = selftest_cases(fake)
    finally:
        gh, deps.gh, triage.gh = saved[:3]
        if saved[3] is not None:
            os.environ[config.ENV] = saved[3]
    bad = 0
    for name, got, want in cases:
        if got != want:
            print(f'holds.py selftest: {name}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'holds.py selftest: {len(cases)} cases pass')
    return 0


def selftest_cases(fake):
    """Each case as `(name, got, want)`."""
    cases = []
    t1, t2, t3, t4, t5, t6 = (f'2027-01-0{day}T00:00:00Z' for day in range(1, 7))
    settings = config.load(env={})

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def row(repo, number, *found):
        listed = ', '.join(f'{target} ({reason})' for target, reason in found)
        return f'{repo}#{number} owner its blockers have landed: {listed}\n'

    def held(repo, number=1, landed_pull=True, **fields):
        """Issue `number`, held at `t1` for the pull request `#100`, which merges at `t2`."""
        ref = f'{repo}#{number}'
        fields = {'labels': ['triaged', HOLD], 'body': 'Blocked-by: #100', **fields}
        fake.add(ref, **fields)
        fake.hold(ref, t1)
        if f'{repo}#100' not in fake.items:
            fake.add(f'{repo}#100', pull=True)
            if landed_pull:
                fake.close(f'{repo}#100', t2, merged=True)
        return ref

    def merged(repo, number=1):
        return (0, row(repo, number, (f'{repo}#100', f'merged {t2}')), '')

    nothing = (0, '', '')

    def ready():
        items = fake.listed('o/one', False)
        return [item['number'] for item in triage.ready(items, settings['labels'])]

    held('o/one', landed_pull=False)
    before = run('landed', 'o/one'), ready()
    fake.close('o/one#100', t2, merged=True)
    after = run('landed', 'o/one'), ready()
    cases += [
        ('1: an open pull request gives no row', before, (nothing, [])),
        ('1: a merged pull request gives a row', after, (merged('o/one'), [])),
    ]

    fake.add('nifeos/other#7')
    held('nifeos/two', landed_pull=False, native=['nifeos/other#7'])
    fake.close('nifeos/other#7', t2)
    first = run('landed', 'nifeos/two')
    fake.close('nifeos/two#100', t3, merged=True)
    cases += [
        ('2: one of two blockers gives no row', first, nothing),
        ('2: both blockers give a row', run('landed', 'nifeos/two'),
         (0, row('nifeos/two', 1, ('nifeos/other#7', f'completed {t2}'),
                 ('nifeos/two#100', f'merged {t3}')), '')),
    ]

    for name, label in (('architect', 'needs-architect'), ('bench', 'needs-bench')):
        held(f'o/{name}', labels=['triaged', HOLD, label])
        cases.append((f'3: {label} is also on', run('landed', f'o/{name}'), nothing))

    ref = held('o/ask')
    fake.comment(ref, t3, 'Ask: which option?')
    cases.append(('3: an open ask', run('landed', 'o/ask'), nothing))
    fake.comment(ref, t4, 'Ruling: A')
    cases.append(('3: a ruled ask', run('landed', 'o/ask'), merged('o/ask')))

    fake.add('o/native#2')
    held('o/native', native=['o/native#2'])
    cases.append(('3: a second native blocker is open', run('landed', 'o/native'), nothing))

    held('o/blocks')
    fake.add('o/blocks#2', body='Blocks: #1')
    cases.append(('3: a Blocks: line in another item', run('landed', 'o/blocks'), nothing))

    held('o/unmerged', landed_pull=False)
    fake.close('o/unmerged#100', t2)
    cases.append(('3: a blocker closed without merging', run('landed', 'o/unmerged'), nothing))

    ref = held('o/outsider', body='')
    fake.comment(ref, t3, f'Dependency cleared: #100 (merged {t2})', user='stranger')
    cases.append(("4: an outsider's Dependency cleared", run('landed', 'o/outsider'), nothing))

    ref = held('o/kept')
    fake.comment(ref, t3, 'Hold kept: x', user='stranger')
    fake.comment(ref, t4, 'Ask: x', user='stranger')
    cases.append(("4: an outsider's Hold kept and Ask", run('landed', 'o/kept'),
                  merged('o/kept')))

    held('o/intake', author='stranger')
    fake.calls.clear()
    found = run('landed', 'o/intake')
    cases.append(('4: an issue the trust gate does not accept',
                  (found, [call for call in fake.calls if 'comments' in ' '.join(call)]),
                  ((0, 'o/intake#1 untrusted intake\n', ''), [])))

    ref = held('o/nine', body='')
    fake.comment(ref, t1, 'Waits for the driver.')
    fake.comment(ref, t3, 'The wait is over.')
    fake.comment(ref, t3, f'Dependency cleared: o/nine#100 (merged {t2})')
    cases.append(('5: the label by hand and the comments', run('landed', 'o/nine'),
                  merged('o/nine')))
    fake.comment(ref, t4, 'Hold kept:')
    fake.comment(ref, t4, 'Hold kept: ')
    cases.append(('5: a bare Hold kept', run('landed', 'o/nine'), merged('o/nine')))
    fake.comment(ref, t4, 'Hold kept: the release is not out')
    cases.append(('5: Hold kept with a reason', run('landed', 'o/nine'), nothing))
    fake.add('o/nine#101', pull=True)
    fake.close('o/nine#101', t5, merged=True)
    fake.comment(ref, t6, f'Dependency cleared: #101 (merged {t5})')
    cases.append(('5: another blocker lands', run('landed', 'o/nine'),
                  (0, row('o/nine', 1, ('o/nine#100', f'merged {t2}'),
                          ('o/nine#101', f'merged {t5}')), '')))

    held('o/later')
    fake.items['o/later#1']['events'] = []
    fake.hold('o/later#1', t3)
    cases.append(('6: the label put on after the landing', run('landed', 'o/later'), nothing))

    ref = held('o/stale', body='')
    fake.comment(ref, '2026-12-31T00:00:00Z', f'Dependency cleared: #100 (merged {t2})')
    cases.append(('6: a Dependency cleared from before the label', run('landed', 'o/stale'),
                  nothing))

    ref = held('o/long')
    fake.items[ref]['long'] = True
    fake.comment(ref, t1, 'Hold kept: before the landing')
    cases.append(('7: a timeline too long to read', run('landed', 'o/long'), merged('o/long')))
    fake.comment(ref, t3, 'Hold kept: after the landing')
    cases.append(('7: Hold kept after the landing', run('landed', 'o/long'), nothing))

    held('o/fail')
    held('o/fail', number=2)
    fake.failing.add(('api', '--paginate', '--slurp',
                      'repos/o/fail/issues/1/comments?per_page=100'))
    cases.append(('8: a failed read of one issue', run('landed', 'o/fail'),
                  (1, merged('o/fail', 2)[1], 'holds.py: o/fail#1: the read failed\n')))

    held('o/graph')
    held('o/graph', number=2)
    fake.failing.add(('pr', 'list', '-R', 'o/graph'))
    fake.calls.clear()
    found = run('landed', 'o/graph')
    cases.append(('8: a failed graph read, read once',
                  (found, sum(call[:2] == ('pr', 'list') for call in fake.calls)),
                  ((1, '', 'holds.py: o/graph#1: the read failed\n'
                           'holds.py: o/graph#2: the read failed\n'), 1)))

    held('o/shape')
    fake.items['o/shape#1']['body'] = None
    cases.append(('8: a value of the wrong type', run('landed', 'o/shape'),
                  (1, '', 'holds.py: o/shape#1: the issue has no body\n')))

    fake.add('o/cut#2')
    fake.close('o/cut#2', t2)
    held('o/cut', native=['o/cut#2'])
    fake.items['o/cut#1']['unread'] = 1
    cases.append(('8: a cut list of native dependencies', run('landed', 'o/cut'),
                  (1, '', 'holds.py: o/cut#1: GitHub gave only some of its native '
                          'dependencies\n')))

    fake.calls.clear()
    usage = [run(*argv)[0] for argv in
             ((), ('landed',), ('landed', 'o'), ('held', 'o/one'), ('landed', 'o/one', '--all'),
              ('--all',))]
    cases.append(('9: bad usage', (usage, fake.calls), ([2] * 6, [])))
    def waits(repo, *targets, at=t1, merge=(), **fields):
        """Run `hold` at `at` on issue 1 of `repo`, for `targets` or else the open `#100`."""
        fields = {'labels': ['triaged'], **fields}
        fake.add(f'{repo}#1', **fields)
        if f'{repo}#100' not in fake.items:
            fake.add(f'{repo}#100', pull=True)
        fake.now = at
        fake.writes.clear()
        words = [word for target in targets or (f'{repo}#100',) for word in ('--for', target)]
        found = run('hold', repo, '1', *words)
        for number, when in merge:
            fake.close(f'{repo}#{number}', when, merged=True)
        return found

    def done(repo, *targets):
        return 0, f'{repo}#1 held for {", ".join(targets)}\n', ''

    repo = 'nifeos/h1'
    made = waits(repo)
    writes = list(fake.writes)
    before = run('landed', repo), [i['number'] for i in triage.ready(
        fake.listed(repo, False), settings['labels'])]
    fake.close(f'{repo}#100', t2, merged=True)
    fake.writes.clear()
    after = run('landed', repo), list(fake.writes)
    cases += [
        ('hold 1: the hold', made, done(repo, f'{repo}#100')),
        ('hold 1: the writes in order', writes,
         [('label', 'create', HOLD, '-R', repo, '--color', palette.color('blocked'),
           '--description', 'Held: not claimable until the hold is cleared.'),
          ('issue', 'edit', '1', '-R', repo, '--add-label', HOLD),
          ('api', f'repos/{repo}/issues/1/comments', '-f',
           f'body={HELD.format(refs=f"{repo}#100")}')]),
        ('hold 1: an open blocker gives no row', before, (nothing, [])),
        ('hold 1: a merged blocker gives a row and no write', after, (merged(repo), [])),
    ]

    fake.add('partsfoundry/crate#7')
    waits('nifeos/h2', 'partsfoundry/crate#7', 'nifeos/h2#100')
    fake.close('partsfoundry/crate#7', t2)
    first = run('landed', 'nifeos/h2')
    fake.close('nifeos/h2#100', t3, merged=True)
    cases += [
        ('hold 2: one of two has landed', first, nothing),
        ('hold 2: both have landed', run('landed', 'nifeos/h2'),
         (0, row('nifeos/h2', 1, ('nifeos/h2#100', f'merged {t3}'),
                 ('partsfoundry/crate#7', f'completed {t2}')), '')),
    ]

    waits('nifeos/h3', at=t3, merge=[(100, t2)])
    first = run('landed', 'nifeos/h3')
    fake.comment('nifeos/h3#1', '2027-01-02T12:00:00Z', 'Hold kept: x')
    cases += [
        ('hold 3: a merge between the read and the label', first, merged('nifeos/h3')),
        ('hold 3: Hold kept from before the label', run('landed', 'nifeos/h3'),
         merged('nifeos/h3')),
    ]

    waits('nifeos/h4', merge=[(100, t2)], body='Blocked-by: #100')
    fake.hold('nifeos/h4#1', t3)
    cases.append(('hold 4: the label put on again by hand', run('landed', 'nifeos/h4'), nothing))

    for name, user, more in (('hold 5: a record by an outsider', 'stranger', ''),
                             ('hold 6: a record with more text', 'member', '\n\nAnd more.')):
        repo = f'nifeos/{user}'
        ref = held(repo, body='')
        fake.comment(ref, t1, HELD.format(refs=f'{repo}#100') + more, user=user)
        cases.append((name, run('landed', repo), nothing))

    ref = held('nifeos/newest', body='')
    fake.add('nifeos/newest#101', pull=True)
    fake.comment(ref, t1, HELD.format(refs='nifeos/newest#101'))
    fake.comment(ref, t3, HELD.format(refs='nifeos/newest#100'))
    cases.append(('hold 6: the newest of two records', run('landed', 'nifeos/newest'),
                  merged('nifeos/newest')))

    waits('nifeos/h7', merge=[(100, t3)])
    fake.comment('nifeos/h7#1', t2, 'Hold kept: x')
    first = run('landed', 'nifeos/h7')
    fake.comment('nifeos/h7#1', t4, 'Hold kept: x')
    cases += [
        ('hold 7: Hold kept before the landing', first,
         (0, row('nifeos/h7', 1, ('nifeos/h7#100', f'merged {t3}')), '')),
        ('hold 7: Hold kept after the landing', run('landed', 'nifeos/h7'), nothing),
    ]

    fake.add('nifeos/h8#101', pull=True)
    fake.close('nifeos/h8#101', t2, merged=True)
    fake.add('nifeos/h8#102', pull=True)
    fake.close('nifeos/h8#102', t2)
    refusals = [
        ('a merged blocker', 'nifeos/h8#101', 'not open', {}),
        ('a blocker closed without merging', 'nifeos/h8#102', 'not open', {}),
        ('a missing blocker', 'nifeos/h8#999', 'not open', {}),
        ('the issue itself', 'NIFEOS/H8#1', 'wait for itself', {}),
        ('no repository', '#5', 'not <owner>', {}),
        ('a number that begins with 0', 'nifeos/h8#0100', 'begins with 0', {}),
        ('another organization', 'other/h8#100', 'trusted organization', {}),
        ('a pull request', 'nifeos/h8#100', 'is a pull request', {'pull': True}),
        ('a closed issue', 'nifeos/h8#100', 'is not open', {'state': 'closed'}),
        *[(f'held by {label}', 'nifeos/h8#100', f'already held by {label};',
           {'labels': [label]}) for label in settings['labels']['holds']],
    ]
    for name, target, why, changes in refusals:
        fake.add('nifeos/h8#1')
        fake.items.setdefault('nifeos/h8#100', dict(fake.items['nifeos/h8#1'], pull=True))
        fake.items['nifeos/h8#1'].update(changes)
        fake.writes.clear()
        code, out, err = run('hold', 'nifeos/h8', '1', '--for', target)
        cases.append((f'hold 8: {name}', (code, out, why in err, list(fake.writes)),
                      (1, '', True, [])))

    for name, repo, commenter in (('a failed comment', 'nifeos/h9', 'member'),
                                  ('an untrusted commenter', 'nifeos/h10', 'stranger')):
        if commenter == 'member':
            fake.failing.add(('api', f'repos/{repo}/issues/1/comments'))
        fake.commenter = commenter
        code, out, err = waits(repo)
        cases.append((f'hold 9: {name}',
                      (code, out, 'the reason is not recorded' in err,
                       f'triage.py release {repo} 1 --label {HOLD}' in err,
                       fake.items[f'{repo}#1']['labels']),
                      (1, '', True, True, ['triaged', HOLD])))
    fake.commenter = 'member'

    repo = 'nifeos/h11'
    made = waits(repo, f'{repo}#100', 'NIFEOS/H11#100')
    cases.append(('hold 10: one blocker in two letter cases',
                  (made, fake.items[f'{repo}#1']['comments'][-1]['body']),
                  (done(repo, f'{repo}#100'), HELD.format(refs=f'{repo}#100'))))

    code, out, err = waits('nifeos/h12', labels=None)
    cases.append(('hold 11: an issue read without labels',
                  (code, out, 'no label list' in err, list(fake.writes)), (1, '', True, [])))

    for closer, reason in (('stranger', f'closed by another account {t2}'),
                           ('member', f'completed {t2}')):
        repo = f'nifeos/c-{closer}'
        fake.add(f'{repo}#2')
        waits(repo, f'{repo}#2')
        fake.close(f'{repo}#2', t2, by=closer)
        fake.writes.clear()
        listed = run('landed', repo), run('release', repo), list(fake.writes)
        fake.items[f'{repo}#1']['native'] = [f'{repo}#2']
        native = run('landed', repo), run('release', repo)
        fake.items[f'{repo}#1']['native'] = []
        fake.comment(f'{repo}#1', t3, f'Dependency cleared: {repo}#2 (x)')
        owner = f'{repo}#1 owner {repo}#2 is an issue, not a merged pull request\n'
        given = (0, row(repo, 1, (f'{repo}#2', reason)), '')
        cases += [
            (f'closed by {closer}: listed, and released by no script', listed,
             (given, (0, owner, ''), [])),
            (f'closed by {closer}: a native edge', native,
             (nothing, nothing) if closer == 'stranger' else (given, (0, owner, ''))),
            (f'closed by {closer}: the edge gone and a Dependency cleared comment',
             run('landed', repo), given),
        ]

    fake.calls.clear()
    usage = [run('hold', 'nifeos/h1', *words)[0] for words in
             (('1',), ('--for', 'nifeos/h1#100'), ('x', '--for', 'nifeos/h1#100'))]
    cases.append(('hold 12: bad usage', (usage, fake.calls), ([2] * 3, [])))
    def due(repo, *targets, **fields):
        """Hold issue 1 of `repo` at `t1`, merge `#100` at `t2` and return the issue."""
        waits(repo, *targets, merge=[(100, t2)], **fields)
        fake.now = t3
        fake.writes.clear()
        return f'{repo}#1'

    def release(repo):
        fake.writes.clear()
        found = run('release', repo)
        return found, list(fake.writes)

    def released(repo, *found):
        listed = ', '.join(f'{target} ({reason})' for target, reason in found
                           or ((f'{repo}#100', f'merged {t2}'),))
        return ((0, f'{repo}#1 released {listed}\n', ''),
                [('api', f'repos/{repo}/issues/1/comments', '-f', f'body=Hold released: {listed}'),
                 ('issue', 'edit', '1', '-R', repo, '--remove-label', HOLD)])

    repo = 'nifeos/r1'
    ref = due(repo)
    first = release(repo)
    ready_now = [i['number'] for i in triage.ready(fake.listed(repo, False), settings['labels'])]
    edges = [edge for edge in deps.graph(repo, settings) if edge[1] == ref]
    cases += [
        ('release 1: after the hold and the merge', first, released(repo)),
        ('release 1: ready, with no edge into it', (ready_now, edges), ([1], [])),
        ('release 1: a second run', release(repo), (nothing, [])),
    ]

    repo = 'nifeos/r2'
    waits(repo, at=t3, merge=[(100, t2)])
    cases.append(('release 2: a merge between the read and the label', release(repo),
                  released(repo)))

    def native(ref, target, **closing):
        """Make `target` a native dependency of `ref`, closed when `closing` says how."""
        fake.add(target)
        if closing:
            fake.close(target, **closing)
        fake.items[ref]['native'] = [target]

    seconds = [
        ('needs-architect', lambda ref: fake.items[ref]['labels'].append('needs-architect')),
        ('needs-bench', lambda ref: fake.items[ref]['labels'].append('needs-bench')),
        ('an open ask', lambda ref: fake.comment(ref, t3, 'Ask: which option?')),
        ('an open native blocker', lambda ref: native(ref, ref.replace('#1', '#2'))),
        ('a Blocks: line', lambda ref: fake.add(ref.replace('#1', '#2'), body='Blocks: #1')),
        ('Hold kept', lambda ref: fake.comment(ref, t3, 'Hold kept: x')),
    ]
    for place, (name, change) in enumerate(seconds):
        repo = f'nifeos/s{place}'
        change(due(repo))
        cases.append((f'release 3: {name}', (release(repo), run('landed', repo)),
                      ((nothing, []), nothing)))

    def event(ref, kind, at, label):
        fake.hold(ref, at, label)
        fake.items[ref]['events'][-1]['event'] = kind

    def edit(ref, place, **values):
        fake.items[ref]['comments'][place].update(values)

    def actor_unknown(ref):
        fake.items[ref]['events'][-1]['actor']['login'] = None

    def edited_older(ref):
        fake.comment(ref, '2026-12-31T00:00:00Z', 'Waits for the driver.')
        edit(ref, -1, updated_at=t3)

    def edited_by_app(ref):
        fake.comment(ref, '2026-12-31T00:00:00Z', 'Hello.')
        edit(ref, -1, editor={'__typename': 'Bot', 'login': 'nifeos-agents'})

    six = '2027-01-01T00:06:00Z'
    unknown, not_the_labels = 'the time of the label is unknown', "the record is not the label's"
    commented = 'a comment came after the hold'
    changed = 'a label or the title changed after the hold'
    doubts = [
        ('a timeline too long to read', unknown,
         lambda ref: fake.items[ref].update(long=True)),
        ('a record by another account', not_the_labels,
         lambda ref: edit(ref, 0, user={'login': 'other', 'type': 'User'})),
        ('a label with no login', not_the_labels, actor_unknown),
        ('a record six minutes late', not_the_labels,
         lambda ref: edit(ref, 0, created_at=six, updated_at=six)),
        ('an edited record', not_the_labels, lambda ref: edit(ref, 0, updated_at=t3)),
        ('a blocker in another organization', 'other/repo#5 is not in the trusted organizations',
         lambda ref: native(ref, 'other/repo#5', at=t2)),
        ('a blocker that is an issue', '{repo}#2 is an issue, not a merged pull request',
         lambda ref: native(ref, ref.replace('#1', '#2'), at=t2)),
        ('a plain comment', commented, lambda ref: fake.comment(ref, t3, 'Please wait.')),
        ('text after Dependency cleared', commented, lambda ref: fake.comment(
            ref, t3, f'Dependency cleared: #100 (merged {t2}) but not the driver (yet)')),
        ('text after Hold released', commented, lambda ref: fake.comment(
            ref, t3, f'Hold released: #100 (merged {t2}) was wrong (see above)')),
        ('an older comment edited', commented, edited_older),
        ('a comment that another account edited', ALTERED, edited_by_app),
        ('a record that another account edited', ALTERED,
         lambda ref: edit(ref, 0, editor={'__typename': 'Bot', 'login': 'nifeos-agents'})),
        ('a record whose words another account took away', ALTERED,
         lambda ref: edit(ref, 0, body='Hello.', editor=None, edited=True)),
        ('an edited body', 'the body changed after the hold',
         lambda ref: fake.items[ref].update(body='New.', edited=t3)),
        ('a new title', changed, lambda ref: event(ref, 'renamed', t3, None)),
        ('another label', changed, lambda ref: event(ref, 'labeled', t3, 'extra')),
        ('a comment in the same second', commented,
         lambda ref: fake.comment(ref, t1, 'Please wait.')),
        ('a body edited in the same second', 'the body changed after the hold',
         lambda ref: fake.items[ref].update(edited=t1)),
        ('another label in the same second', changed,
         lambda ref: event(ref, 'labeled', t1, 'extra')),
    ]
    for place, (name, reason, change) in enumerate(doubts):
        repo = f'nifeos/d{place}'
        change(due(repo))
        cases.append((f'release 4: {name}', release(repo),
                      ((0, f'{repo}#1 owner {reason.format(repo=repo)}\n', ''), [])))

    for place, (name, reason, _change) in enumerate(doubts):
        if reason == ALTERED:
            repo = f'nifeos/d{place}'
            cases.append((f'landed: {name}', run('landed', repo), nothing))
            fake.add(f'{repo}#101', pull=True)
            fake.writes.clear()
            cases.append((f'hold: {name}',
                          (run('hold', repo, '1', '--for', f'{repo}#101'), list(fake.writes)),
                          ((1, '', f'holds.py: {repo}#1 is already held by {HOLD}, and '
                            f'{ALTERED}\n'), [])))

    repo = 'nifeos/r4'
    event(due(repo), 'labeled', t3, 'triaged')
    cases.append(('release 4: a triaged label is no doubt', release(repo), released(repo)))

    held('nifeos/r5')
    cases.append(('release 5: a hold with no record',
                  (run('landed', 'nifeos/r5'), release('nifeos/r5')),
                  (merged('nifeos/r5'), (nothing, []))))
    repo = 'nifeos/r5b'
    waits(repo, body='Blocked-by: #100')
    fake.hold(f'{repo}#1', t2)
    fake.close(f'{repo}#100', t3, merged=True)
    cases.append(('release 5: the label put on again by hand',
                  (run('landed', repo), release(repo)),
                  ((0, row(repo, 1, (f'{repo}#100', f'merged {t3}')), ''), (nothing, []))))

    ref = held('nifeos/r6', body='')
    fake.comment(ref, t1, HELD.format(refs='nifeos/r6#100'), user='stranger')
    cases.append(('release 6: a record by an outsider',
                  (release('nifeos/r6'), run('landed', 'nifeos/r6')), ((nothing, []), nothing)))
    repo = 'nifeos/r6b'
    ref = due(repo)
    for body in ('Hold kept: x', 'Ask: x', 'Please wait.'):
        fake.comment(ref, t3, body, user='stranger')
    cases.append(("release 6: an outsider's comments", release(repo), released(repo)))

    bot = 'github-actions[bot]'
    repo = 'nifeos/r6c'
    fake.comment(due(repo), t3, trust.HOSTILE_REPORT, user=bot)
    cases.append(('release: a report after the hold', release(repo), released(repo)))

    ref = 'nifeos/r6d#1'
    fake.add(ref)
    fake.comment(ref, t3, trust.HOSTILE_REPORT, user=bot)
    fake.comment(ref, t3, 'Stale.', user=bot)
    kept = trusted_comments('nifeos/r6d', 1, trust.load_trust(settings, run=fake))[0]
    cases.append(('trusted comments: without a report',
                  [comment['body'] for comment in kept], ['Stale.']))

    repo = 'nifeos/r7'
    ref = due(repo)
    removal = ('issue', 'edit', '1', '-R', repo, '--remove-label', HOLD)
    fake.failing.add(removal)
    first = release(repo)[0], list(fake.items[ref]['labels'])
    fake.failing.discard(removal)
    second = release(repo)
    cases += [
        ('release 7: a failed removal', first,
         ((1, '', f'holds.py: {ref}: the read failed\n'), ['triaged', HOLD])),
        ('release 7: the next run finishes',
         (second, sum(c['body'].startswith(RELEASED) for c in fake.items[ref]['comments'])),
         ((released(repo)[0], [removal]), 1)),
    ]

    def relabel(ref, change, label):
        change(fake.items[ref]['labels'], label)
        fake.touch(ref)

    def rewrite(ref):
        fake.items[ref]['body'] = 'New.'
        fake.touch(ref)

    meanwhile = [
        ('needs-architect put on', lambda ref: relabel(ref, list.append, 'needs-architect')),
        ('blocked taken off', lambda ref: relabel(ref, list.remove, HOLD)),
        ('a new comment', lambda ref: fake.comment(ref, t3, 'Wait.')),
        ('an edited body', rewrite),
        ('the issue closed', lambda ref: fake.close(ref, t3)),
        ('a new native dependency', lambda ref: native(ref, ref.replace('#1', '#2'))),
    ]
    for place, (name, change) in enumerate(meanwhile):
        repo = f'nifeos/m{place}'
        ref = due(repo)
        fake.before_view = lambda change=change, ref=ref: change(ref)
        cases.append((f'release 8: {name}', release(repo),
                      ((0, f'{ref} changed while it was read, so the next run looks again\n', ''),
                       [])))

    def refused(repo, why):
        (code, out, err), writes = release(repo)
        return code, out, why in err, writes

    failed = (1, '', True, [])
    for field, why in (('labels', 'no label list'), ('blockedBy', 'no list of native')):
        repo = f'nifeos/no-{field}'
        due(repo)
        fake.omit_view = {field}
        cases.append((f'release 8: an answer without {field}', refused(repo, why), failed))
        fake.omit_view = set()

    repo = 'nifeos/r4b'
    fake.add(f'{repo}#2')
    waits(repo, f'{repo}#2')
    fake.close(f'{repo}#2', t2)
    cases.append(('release 4: a hold that waits for an issue alone',
                  (run('landed', repo), release(repo)),
                  ((0, row(repo, 1, (f'{repo}#2', f'completed {t2}')), ''),
                   ((0, f'{repo}#1 owner {repo}#2 is an issue, not a merged pull request\n', ''),
                    []))))

    repo = 'nifeos/r8b'
    del fake.items[due(repo)]['comments'][0]['updated_at']
    cases.append(('release 8: a comment without updated_at',
                  (refused(repo, 'no update time'), run('landed', repo)[0]), (failed, 0)))

    repo = 'nifeos/r8c'
    due(repo)
    fake.omit = {'updatedAt'}
    cases.append(('release 8: both reads without updatedAt', refused(repo, 'no update time'),
                  failed))
    fake.omit = set()

    def again(repo, *found):
        """Hold the issue of `repo` again for the open `#101`, then merge it at `t4`."""
        ref = f'{repo}#1'
        fake.add(f'{repo}#101', pull=True)
        fake.now = t3
        fake.writes.clear()
        made = run('hold', repo, '1', '--for', f'{repo}#101')
        writes = list(fake.writes)
        before = (run('landed', repo), release(repo),
                  [i['number'] for i in triage.ready(fake.listed(repo, False),
                                                     settings['labels'])])
        on = HOLD in fake.items[ref]['labels']
        fake.close(f'{repo}#101', t4, merged=True)
        return ((made, writes, on, before, run('landed', repo), release(repo)),
                (done(repo, f'{repo}#101'),
                 [('api', f'repos/{repo}/issues/1/comments', '-f',
                   f'body={HELD.format(refs=f"{repo}#101")}')],
                 True, (nothing, (nothing, []), []),
                 (0, row(repo, 1, *found, (f'{repo}#101', f'merged {t4}')), ''),
                 ((0, f'{ref} owner {not_the_labels}\n', ''), [])))

    repo = 'nifeos/h13'
    due(repo)
    cases.append(('hold 13: a new wait after the landing', *again(repo)))
    repo = 'nifeos/h14'
    held(repo)
    cases.append(('hold 14: a hold with no record',
                  *again(repo, (f'{repo}#100', f'merged {t2}'))))

    def second_wait(repo):
        """Run `hold` for the open `#101` on an issue that is held already."""
        fake.add(f'{repo}#101', pull=True)
        fake.now = t3
        fake.writes.clear()
        return run('hold', repo, '1', '--for', f'{repo}#101')

    def refusal(repo, why):
        code, out, err = second_wait(repo)
        return code, out, why in err, list(fake.writes)

    one_hold = f'already held by {HOLD};'
    stands = [
        ('the first blocker is still open', one_hold, waits),
        ('Hold kept after the landing', one_hold,
         lambda repo: fake.comment(due(repo), t3, 'Hold kept: x')),
        ('an open ask', one_hold,
         lambda repo: fake.comment(due(repo), t3, 'Ask: which option?')),
        ('an issue nobody accepted', one_hold, lambda repo: due(repo, author='stranger')),
        ('needs-bench beside blocked', f'already held by {HOLD}, needs-bench;',
         lambda repo: fake.items[due(repo)]['labels'].append('needs-bench')),
    ]
    for place, (name, why, setup) in enumerate(stands):
        repo = f'nifeos/k{place}'
        setup(repo)
        cases.append((f'hold 15: {name}', refusal(repo, why), (1, '', True, [])))

    def between(change):
        """Act on the second `issue view`, not on the first."""
        def first():
            fake.before_view = change
        return first

    moves = [
        ('blocked taken off before the first view',
         lambda ref: lambda: relabel(ref, list.remove, HOLD)),
        ('blocked taken off between the views',
         lambda ref: between(lambda: relabel(ref, list.remove, HOLD))),
        ('a new comment between the views',
         lambda ref: between(lambda: fake.comment(ref, t3, 'Wait.'))),
    ]
    for place, (name, change) in enumerate(moves):
        repo = f'nifeos/c{place}'
        fake.before_view = change(due(repo))
        cases.append((f'hold 16: {name}', refusal(repo, 'changed while it was read'),
                      (1, '', True, [])))
        fake.before_view = None

    repo = 'nifeos/h17'
    ref = due(repo)
    comment = ('api', f'repos/{repo}/issues/1/comments')
    fake.failing.add(comment)
    code, out, err = second_wait(repo)
    cases.append(('hold 17: a failed comment',
                  (code, out, 'run `hold` again' in err, 'triage.py release' in err,
                   fake.items[ref]['labels']),
                  (1, '', True, False, ['triaged', HOLD])))
    fake.failing.discard(comment)
    cases.append(('hold 17: the next run records the wait',
                  run('hold', repo, '1', '--for', f'{repo}#101'), done(repo, f'{repo}#101')))

    fake.calls.clear()
    usage = [run('release', *words)[0] for words in ((), ('o/one', '--all'), ('--all',))]
    cases.append(('release 9: bad usage', (usage, fake.calls), ([2] * 3, [])))
    cases.append(('no unknown call and no write', fake.unknown, []))
    return cases


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
