"""The class proof for private security work, and the left-over proof of an Opus senior.

`script/opencode_junior` imports this module through `load_beside` for `ADVISORY_FORK` and
`class_reason`, and `script/orchestrator_opus_issues.py` imports `issue_start_refusal`; nothing of
a pass uses `issue_refusal`. It is not a command. It loads nothing and runs nothing by itself: the caller passes what a function reads,
such as the pull request node that `read` of `script/sonnet_fallback.py` gives, that module, the
`stale_lanes` module, the `senior_model` module as `classes`, the repo-owner modules and the
functions that decide trust.

PRIVATE SECURITY WORK. `private_reason` of `script/opencode_junior` reads `ADVISORY_FORK` and
`class_reason`, and refuses an ordinary or Sonnet engineer on a private repository's security work
or on the private fork of an advisory. No senior runs on Claude Opus, and no opencode senior is
refused on a public security lane; the proof below, with `opencode_refusal` and
`issue_opencode_refusal`, is left over with the Opus senior for nifeos/agent_workflow#867.
`ready_time`, `issue_start_refusal` and `work_refusal` stay when #867 removes the rest.

THE PROOF. An Opus senior starts only from what the pull request itself shows. `refusal` returns one
line that says why no senior starts, or None. The first rule that holds decides:

1. rules 1 to 4 of `script/sonnet_fallback.py`: the pull request can be read, it is an open draft,
   it is not from a fork, a trusted author wrote it, and no list of it is longer than the nodes
   read;
2. `security_reason` of `script/senior_model` gives nothing:
   `it is not shown to be a security lane; apply the test in script/senior_model, then add a
   Security: yes line or start a senior on the default model`;
3. the only reason is that the body says `Security: yes` somewhere, and no one line of it outside
   fenced code begins with those words and holds nothing more than a full stop or a reason in
   parentheses, or a line also says `Security: no`:
   `its class is not stated by one line that begins Security: yes`;
4. rules 6 and 7 of `script/sonnet_fallback.py`: it carries `needs-bench` or `needs-owner`, which
   always refuse like `needs-bench`, or it carries `needs-architect` and no labeler put that on
   after the trusted ruling of the newest trusted `Ask:` with no other account editing a comment,
   or the first line of its body names an owner other than `none`;
5. rules 9, 10 and 11 of it: another account edited a comment, an `Ask:` waits for its ruling, or a
   wait is neither answered nor ended ("WHAT ENDS A WAIT" there). A security lane carries no STOP
   line to read from, so every event counts, and the body counts too, as in `script/stale_lanes`.

THE CLASS, IN EACH DIRECTION. The two questions fail in opposite directions.

- An Opus senior is a costlier model that can write, so it needs a positive reason: the `security`
  label, a worked example of the class as the issue, a listed path, or the body's own
  `Security: yes` line. No stated class is no Opus. `security_refusal` reads an unstated class as
  security, which is right for refusing a cheaper model and wrong for granting a costlier one.
- An opencode senior is refused only on a positive reason too (`opencode_refusal` for a pull
  request, `issue_opencode_refusal` for an issue that has none), since most pull requests and issues
  state no class and refusing them all would stop the fleet. A mention of `Security: yes` in a
  sentence does not refuse one whose body states `Security: no` on a line; the label, the issue and
  a listed path still do.

THE PROOF OF AN ISSUE. An issue that is security work and has no pull request has nothing that a
pull request could show. `issue_refusal` (which nothing of a pass uses) returns one line that says
why no Opus senior starts on it, or None, with the time at which the label was set and the issue.
The first rule that holds decides:

1. the issue is not an open issue of its repository;
2. it does not carry the label `security`;
3. it is not ready: it is not triaged, is held, or is claimed;
4. `label_time` gives a reason: the history of the issue is too long to read, the newest event of
   the label is not a `labeled` one, or the account that set it is not trusted;
5. its author is not trusted and nobody has accepted it;
6. test 4 of the launchable test refuses it (`deps.refusals`);
7. another issue blocks it, or its Dependencies field was not read (test 3). This is last, since it
   reads every open item of the repository.

It catches nothing: the caller turns an exception into a refusal. No reason holds text of the issue.
Rules 5 to 7 are `work_refusal`, through which `script/standard_senior.py` shares them.

THE PROOF OF AN ORDINARY ISSUE START. A detached `--issue` start from outside a launcher session
is an ordinary lane. `issue_start_refusal` returns `(reason, time, issue)`: why no ordinary
engineer starts on the issue, or None with the time at which a trusted account set a ready label
and the issue as `triage.issues` gives it. The first rule that holds decides:

1. the issue is not an open issue of its repository;
2. `start_backlog` is false and its status is `Backlog`;
3. it has open sub-issues;
4. it is not ready: it is not triaged, it is held, or it is claimed (`triage.ready`);
5. `ready_time` gives a reason: the history of the issue is too long to read, no ready label has a
   `labeled` event whose newest event is not `unlabeled`, or the newest `labeled` event of those
   labels was not set by a trusted account;
6. `work_refusal` gives a reason: its author is not trusted and nobody has accepted it, test 4 of
   the launchable test refuses it, another issue blocks it, or its Dependencies field was not read;
7. `engineer_refusal` gives a reason: its `### The engineer` field names another engineer or model;
8. otherwise `(None, time, issue)`.

It catches nothing: the caller turns an exception into a refusal. No reason holds text of the
issue, save that the reason of rule 7 quotes the ruling of a trusted or accepted author. There is
no `security` label test and no private test here; the launcher's `private_reason`
refuses private security work before this is asked.

The label, set on the issue by a trusted account, is the only proof of an issue's class. A line
`Security: yes` in the body is not one: a body can be edited after a trusted person read it, and the
text of an issue form is not a statement of the class. Every role whose token the `agents` App mints
can set the label, `intake` included. That is accepted: the label starts a senior only on an issue
that is triaged, not held, and by a trusted author or accepted, and the work of the senior still
needs both reviews.

WHO IS TRUSTED. These repositories are public. The Opus proof refuses a pull request from a fork or
by an author that `wait_author_trusted` of `script/stale_lanes` does not accept (a member of a
trusted organization, or a bot in `[trust] wait_bots`), and only such an author's comments and only
a trusted reviewer's reviews answer a wait. The label of an issue counts only from such an account
(`trust.wait_trust`), and not from the wider list `[trust] bots`, which holds bots that label by
rule. `opencode_refusal` and `issue_opencode_refusal` read
such a stranger's body, of a pull request or of an issue, as empty, so that a stranger's words
cannot turn a lane away from its senior; the labels, issues and paths still count.

BUGS. Only the first 100 files are read of a pull request with more than `MAXIMUM_FILES` of
`script/sonnet_fallback.py`, so an opencode senior is not refused for a listed path past them,
though an Opus senior is refused for the long list. The class is read at the start and not
again while the senior runs. `continue` of an opencode senior does not read it. A repository, pull
request or issue that cannot be read refuses each engineer's start at any `claude_seniors`, so a
GitHub outage refuses such starts, and `drain` drops every queued one, a standard lane's too, until
a sweep or a pass starts it again. An issue that cannot be read drops its queued start too, and no
sweep finds a draft of it, so it waits for the next top-up. An issue is refused only for what is on
it now, so a
lane whose issue is labelled later goes on; the pull request's own rules hold it once it has a draft
that closes the issue. The label of an issue that a pull request only names as `Part of` is not read.
`--issue` names the first issue of a bundle, so the others are not read here, and only the seat's
test 6 looks at them. Tests 5 and 6 of the launchable test need reading, so no script checks that
a Dependencies field names nothing open: the seat does that before it labels an issue, and the
senior again.

Name: provisional, minted 2026-12-23 (UTC) in nifeos/agent_workflow#495, with its functions
`refusal`, `opencode_refusal` and `class_reason`. The functions `issue_opencode_refusal` and
`opencode_line` are provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495. So are
`SECURITY_LABEL`, `label_time` and `issue_refusal`. `work_refusal`: provisional, minted 2026-12-25
(UTC) in nifeos/agent_workflow#556. `ADVISORY_FORK`: provisional, minted 2026-12-28 (UTC) in
nifeos/agent_workflow#861. `ready_time` and `issue_start_refusal`: provisional, minted 2026-12-29
(UTC) in nifeos/agent_workflow#943. `engineer_refusal`: provisional, minted 2026-12-31 (UTC) in
nifeos/agent_workflow#1127.
"""

import re

SECURITY_LABEL = 'security'
ADVISORY_FORK = re.compile(r'-ghsa(?:-[0-9a-z]{4}){3}$', re.IGNORECASE)
NOT_SHOWN = ('it is not shown to be a security lane; apply the test in script/senior_model, then '
             'add a Security: yes line or start a senior on the default model')
NOT_ONE_LINE = 'its class is not stated by one line that begins Security: yes'


def label_time(repository, number, trust, lists, run):
    """`(reason, time)`: the time at which a trusted account last set the label `security` on issue
    `number` of `repository`, or a line that says why there is none. `trust` is the repo-owner
    module, `lists` its trust lists and `run` runs `gh`."""
    events = trust.timeline(repository, number, run=run)
    if events is None:
        return 'its history is too long to read', None
    found = [event for event in events if event['label'] == SECURITY_LABEL
             and event['event'] in ('labeled', 'unlabeled')]
    if not found or found[-1]['event'] == 'unlabeled':
        return f'no event shows who set the label {SECURITY_LABEL}', None
    # the login of an untrusted account is never printed
    if not trust.author_trusted(found[-1]['actor']['login'], trust.wait_trust(lists)):
        return f'the label {SECURITY_LABEL} was not set by a trusted account', None
    return None, found[-1]['created_at']


def ready_time(repository, number, labels, trust, lists, run):
    """`(reason, time)`: the time at which a trusted account set a ready label on issue `number`
    of `repository`, or a line that says why there is none. `labels` are the ready labels, `trust`
    the repo-owner module, `lists` its trust lists and `run` runs `gh`. Each ready label is read
    by itself; one with no `labeled` or `unlabeled` event, or whose newest such event is
    `unlabeled`, is passed over, and the newest `labeled` event of the labels left decides."""
    events = trust.timeline(repository, number, run=run)
    if events is None:
        return 'its history is too long to read', None
    chosen = None
    for label in labels:
        found = [event for event in events if event.get('label') == label
                 and event.get('event') in ('labeled', 'unlabeled')]
        if not found:
            continue
        newest = found[-1]
        if newest['event'] == 'unlabeled':
            continue
        if chosen is None or newest['created_at'] > chosen['created_at']:
            chosen = newest
    if chosen is None:
        return 'no event shows who set a ready label', None
    # the login of an untrusted account is never printed
    if not trust.author_trusted(chosen['actor']['login'], trust.wait_trust(lists)):
        return 'the ready label was not set by a trusted account', None
    return None, chosen['created_at']


def issue_refusal(repository, number, triage, deps, trust, settings, lists, run, reads=None):
    """`(reason, time, issue)`: why no Opus senior starts on issue `number` of `repository`, or
    None with the time of the label `security` and the issue as `triage.issues` gives it; the
    last two are None when there is a reason. `triage`, `deps` and `trust` are the repo-owner
    modules, `settings` their configuration, `lists` the trust lists and `run` runs `gh`. `reads`,
    when it is given, answers `issues(repository)`, `edges(repository)` and `refusals(repository,
    number)` as `triage.issues`, `deps.edges_and_withheld` and `deps.refusals` do, so that a caller
    that proves several issues reads a repository once."""
    issues = triage.issues if reads is None else reads.issues
    issue = next((one for one in issues(repository) if one['number'] == number), None)
    if issue is None:
        return 'it is not an open issue', None, None
    if SECURITY_LABEL not in [label['name'] for label in issue['labels']]:
        return f'it does not carry the label {SECURITY_LABEL}', None, None
    if not triage.ready([issue], settings['labels']):
        return 'it is not ready: it is not triaged, is held, or is claimed', None, None
    reason, time = label_time(repository, number, trust, lists, run)
    if reason is not None:
        return reason, None, None
    reason = work_refusal(repository, number, deps, trust, settings, lists, run, reads)
    if reason is not None:
        return reason, None, None
    return None, time, issue


def issue_start_refusal(repository, number, triage, deps, trust, settings, lists, run,
                        reads=None, current=None, start_backlog=True):
    """`(reason, time, issue)`: why no ordinary engineer starts on issue `number` of
    `repository`, or None with the time of a ready label and the issue as `triage.issues` gives
    it; time and issue are None with a reason. The arguments are as `issue_refusal` takes them,
    with `reads` answering `issues`, `edges` and `refusals` as there. `current` is the aware time
    `triage.ready` reads, and with `start_backlog` false an issue whose status is `Backlog` is
    refused."""
    issues = triage.issues if reads is None else reads.issues
    issue = next((one for one in issues(repository) if one['number'] == number), None)
    if issue is None:
        return 'it is not an open issue', None, None
    if not start_backlog and issue.get('status') == 'Backlog':
        return 'it is in Backlog', None, None
    if issue.get('open_sub_issues', 0) > 0:
        return 'it has open sub-issues', None, None
    if not triage.ready([issue], settings['labels'], current=current):
        return 'it is not ready: it is not triaged, is held, or is claimed', None, None
    reason, time = ready_time(repository, number, settings['labels']['ready'], trust, lists, run)
    if reason is not None:
        return reason, None, None
    reason = work_refusal(repository, number, deps, trust, settings, lists, run, reads)
    if reason is not None:
        return reason, None, None
    reason = engineer_refusal(issue, triage)
    if reason is not None:
        return reason, None, None
    return None, time, issue


def engineer_refusal(issue, triage):
    """Why the ordinary engineer must not start on `issue`, or None: its `### The engineer` field
    names another engineer or model. The field is read with `triage.field_text(issue.get('body')
    or '', ('the engineer', 'engineer'))`, so `### The engineer` and `Engineer:` forms both work.
    Lines that begin `Agent ID:` are dropped before the field is judged, since `skills/writing/
    SKILL.md` puts that line in an agent-filed body and it falls in this section when no heading
    follows. A missing field, or a remainder that is empty or `_No response_`, gives None, as does
    text that is `any` or `none` after stripping surrounding whitespace, bold, underscore and
    backtick marks and a trailing full stop, in any letter case. Any other text gives `its engineer
    ruling does not allow the ordinary engineer: <text>`, with the text shortened to 200
    characters. Name: provisional, minted 2026-12-31 (UTC) in nifeos/agent_workflow#1127."""
    text = triage.field_text(issue.get('body') or '', ('the engineer', 'engineer'))
    if text is None:
        return None
    text = '\n'.join(line for line in text.splitlines()
                     if not line.startswith('Agent ID:')).strip()
    if text in ('', '_No response_'):
        return None
    word = text.strip().strip('*_`').strip().rstrip('.').strip().strip('*_`').strip()
    if word.lower() in ('any', 'none'):
        return None
    return ('its engineer ruling does not allow the ordinary engineer: '
            + ' '.join(text.split())[:200])


def work_refusal(repository, number, deps, trust, settings, lists, run, reads=None):
    """Why issue `number` of `repository` cannot be worked on, or None: its author is trusted or
    it was accepted, test 4 of the launchable test does not refuse it, and no issue blocks it.
    The arguments are as `issue_refusal` takes them."""
    verdict = trust.acceptance(repository, trust.item(repository, number, run=run), lists, run=run)
    if verdict.reason not in (trust.TRUSTED, trust.ACCEPTED):
        return 'its author is not trusted and nobody has accepted it'
    found = (deps.refusals(repository, number, run, lists) if reads is None
             else reads.refusals(repository, number))
    if found:
        return f"test 4 refuses it: {', '.join(found)[:200]}"
    edges, withheld = (
        deps.edges_and_withheld(repository, settings, lists, trust.ReadBudget(lists))
        if reads is None else reads.edges(repository))
    name = f'{repository}#{number}'.lower()
    if any(blocked.lower() == name for _blocker, blocked in edges):
        return 'another issue blocks it'
    if any(reference.lower() == name for reference in withheld):
        return 'its Dependencies field was not read'
    return None


def class_reason(node, pull_request, fallback, classes, body=None):
    """What `classes.security_reason` says of `node`, with `body` in place of the node's when it is
    given. It raises KeyError or TypeError when a field is missing."""
    repository, read_body, *rest = fallback.class_arguments(node, pull_request)
    return classes.security_reason(repository, read_body if body is None else body, *rest)


def refusal(node, pull_request, fallback, stale, wait_trusted, classes, running):
    """One line that says why no Opus senior starts on `pull_request`, or None. `node` is what
    `fallback.read` gives, `stale` is the `stale_lanes` module, `wait_trusted(author)` says whether
    a line by a GraphQL author counts, `classes` is the `senior_model` module and
    `running(session)` returns `running`, `ended` or `unknown`."""
    found = fallback.open_refusal(node, wait_trusted)
    if found is not None:
        return found
    reason = class_reason(node, pull_request, fallback, classes)
    if reason is None:
        return NOT_SHOWN
    if reason == classes.SAYS_YES \
            and classes.class_line(list(fallback.lines(node['body']))) != 'yes':
        return NOT_ONE_LINE
    return (fallback.owner_refusal(node, stale, wait_trusted)
            or fallback.event_refusal(node, stale, wait_trusted, running, body=node['body'],
                                      body_time=node['lastEditedAt'] or node['createdAt']))


def opencode_refusal(node, pull_request, fallback, wait_trusted, classes):
    """One line that says why no opencode senior starts on `pull_request`, or None. The arguments
    are as `refusal` takes them."""
    try:
        fallback._fields(node)
    except (KeyError, TypeError):
        return fallback.UNREADABLE
    trusted = node['isCrossRepository'] is False and wait_trusted(node['author'])
    body = node['body'] if trusted else ''
    reason = class_reason(node, pull_request, fallback, classes, body=body)
    return opencode_line(reason, body, classes, fallback)


def issue_opencode_refusal(repository, number, item, trusted, classes, fallback):
    """One line that says why no opencode senior starts on issue `number` of `repository`, or None.
    `number` is an integer, `item` is `{'body': <text or None>, 'labels': [<names>]}` and `trusted`
    says whether the issue's author may state its class. Bold marks are left out, since issues
    state the class as `**Security:** yes`."""
    body = (item['body'] or '').replace('**', '') if trusted else ''
    reason = classes.security_reason(repository, body, item['labels'], [(repository, number)], (),
                                     ())
    return opencode_line(reason, body, classes, fallback)


def opencode_line(reason, body, classes, fallback):
    """The refusal line for `reason`, which `classes.security_reason` gave of the text `body`, or
    None when it refuses no opencode senior."""
    if reason is None:
        return None
    if reason == classes.SAYS_YES and classes.class_line(list(fallback.lines(body))) == 'no':
        return None
    return f'{reason}; a security lane takes a Claude Opus senior'
