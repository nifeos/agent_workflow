"""The step of a pass that starts the ordinary engineer of the next launchable triaged open issue
or issues.

`script/orchestrator_pass.py` imports this module in `Round.opus_issues` and calls `opus_issues`; it
is not a command. The launcher's proof (`issue_start_refusal` of `script/security_senior.py`, asked
again at the start) stays the only judge of a start: every test here only withholds one.

WHAT IT DOES. It reads the waiting graph (every page, or starts nothing) and sorts its open issues
by `issue_place`/`places`, the order that nifeos/agent_workflow#853 replaces: urgent first; then
started high, medium and low; then not-started high, medium and low; an issue that blocks higher
work is raised through the chain of those it blocks; an issue with no level counts as medium; and
within one place the oldest creation, then the repository in lower case and the number decide.
Every repository of both organizations is included, `seat_skip` does not apply, security issues and
private repositories are included, and private security work is skipped by `private_reason`. No
Claude model is read. One issue rests `HAND_OFF_MINUTES` after it was tried or refused by the proof,
is left while a senior runs or waits on it, and is left while the cap on unfinished pull requests
would refuse its lane. An issue with `ISSUE_RUNS` runs since its ready label was set, none of them
`launcher error`, or with `START_TRIES` refused starts, is held, and the pass asks on the issue and
adds `needs-owner` (`script/orchestrator_asks.py`). Setting the ready label anew frees it.

It starts the ordinary engineer (`start <worktree> <brief> --agent senior-engineer --parent none
--detach --issue <issue>`, with no `--model`) from the checkout that `run_root` gives, in it, and
writes the brief `pass-briefs/opus-issue--<owner>--<repo>--<N>.md` holding no text of GitHub. It
starts as many as free slots, the cap on unfinished pull requests, the seats' share of the day's
starts and credit allow after the lanes under way, reviews and kept slots. Five proofs in one pass
that end in a refusal or a failed read bound it (`proof-limit`). The proofs of one pass read the
issues of a repository, its edges and test 4 of the issues they will come to once (`Reads`), so an
answer can be as old as the pass; the launcher reads all of it again.

THE MEMORY. `opus_issues` of `pass.json` holds per issue, in lower case, `at`, the time of the last
try or refused proof, and once a proof gave no reason `since`, the time the ready label was set,
with `failed`, the refused starts, and `asked`, the cause asked about. A new `since` drops the last
two. An entry is dropped when the waiting graph no longer lists its issue.

ITS WORDS. `issue` for a start; `issue-rests`, `issue-held`, `issue-failed`, `issue-owner-cap`,
`issue-ledger-unread`, `issue-queued`, `issue-timeout`, `github-failed`, `asked`, `ask-failed`,
`ask-label-failed`, `ask-cap`, `issue-started`, `issue-free` and `proof-limit`. A dry run prints
`would start issue <issue>`, `skip issue <issue> <reason>`, `would ask <issue> <cause>` or `would
hold back issue <issue>`.

BUGS. The launcher's guard sees one host, so two hosts that run passes can each start an engineer on
one issue until its branch or draft is on GitHub; the brief has the engineer look for both before
it claims. A lane in a repository of which no session on this host names a directory becomes
`opus-elsewhere` once it has a draft, until a junior or a senior of it ran here. An issue whose
first part merged as `Part of` is refused by test 4 as any other is, and a person continues it. A
label that no trusted account set, or an issue that the proof refuses for another reason that
lasts, is shown by a dry run only.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495: this module,
`opus_issues`, `ISSUE_RUNS`, `PROOFS`, `START_TRIES`, `COMMENTS_QUERY`, `brief_text`,
`pass-briefs/opus-issue--<owner>--<repo>--<N>.md` and the key `opus_issues` of `pass.json`. Those
names and the Opus spelling are provisional and keep it after nifeos/agent_workflow#943;
nifeos/agent_workflow#867 must keep or rename them. `issue_place`, `places` and `blocking_nodes` are
provisional names minted by this change (nifeos/agent_workflow#943). `Reads`: provisional, minted
2026-12-28 (UTC) by lane/774-app-reads.
"""

import contextlib
import datetime
import functools
import json

# the runs that started since the label was set, with no pull request, after which a pass asks
ISSUE_RUNS = 2
# the proofs that end in a refusal or a failed read, at most, in one pass
PROOFS = 5
# the refused starts since the label was set after which a pass asks
START_TRIES = 3
COMMENTS_QUERY = ('query($owner:String!,$name:String!,$number:Int!){'
                  'repository(owner:$owner,name:$name){issue(number:$number){'
                  'comments(last:100){nodes{body author{__typename login}}}}}}')
EXCLUDED_LABELS = frozenset(('needs-bench', 'needs-architect'))
CLEANUP_TITLE = 'Cleanup: small findings'


def issue_place(issue):
    """The own place `(group, rank)` of a waiting issue: group 0 for urgent, else 1 when started
    (`In progress` or `In review`) and 2 when not; rank 0 for high, 1 for medium and for no level
    or an unknown one, and 2 for low."""
    priority = issue.get('priority')
    if priority not in ('high', 'medium', 'low', 'urgent'):
        priority = 'medium'
    if priority == 'urgent':
        group = 0
    elif issue.get('status') in ('In progress', 'In review'):
        group = 1
    else:
        group = 2
    rank = {'urgent': 0, 'high': 0, 'medium': 1, 'low': 2}[priority]
    return (group, rank)


def _labels_of(issue):
    return {label.get('name') if isinstance(label, dict) else label
            for label in (issue.get('labels') or ())}


def _excluded(issue):
    return bool(_labels_of(issue) & EXCLUDED_LABELS) or issue.get('title') == CLEANUP_TITLE


def places(issues, edges):
    """Per lowercased ref, the lowest place of an accepted issue and of every accepted open issue
    behind it through `edges`, `(blocker, blocked)` pairs. An issue carrying `needs-bench`,
    `needs-architect` or the cleanup title does not count and is not walked through. For an
    unaccepted issue, the caller uses its own `issue_place`."""
    by_key = {issue['ref'].lower(): issue for issue in issues if issue.get('accepted', True)}
    adjacency = {key: set() for key in by_key}
    for blocker, blocked in edges:
        bkey, ckey = blocker.lower(), blocked.lower()
        if bkey in by_key and ckey in by_key:
            adjacency[bkey].add(ckey)
    found = {}
    for root_key, root in by_key.items():
        if _excluded(root):
            continue
        winner = issue_place(root)
        visited = {root_key}
        stack = list(adjacency[root_key])
        while stack:
            key = stack.pop()
            if key in visited:
                continue
            visited.add(key)
            other = by_key[key]
            if _excluded(other):
                continue
            place = issue_place(other)
            if place < winner:
                winner = place
            stack.extend(adjacency[key])
        found[root_key] = winner
    return found


def blocking_nodes(reference, edges):
    """The `'nodes'` list of the `blocking` key of `reference` that `cap.waiting_behind` reads
    (`script/unfinished_cap.py`): the issues that `reference` blocks through native edges, up to
    three links deep, each with its own `blocking`. It does not repeat an issue in a call."""
    claimed = {}
    for blocker, blocked, native in edges:
        if native:
            claimed.setdefault(blocker.lower(), []).append(blocked)
    seen = {reference.lower()}

    def parts(ref):
        repository, _sep, digits = ref.rpartition('#')
        return repository, int(digits)

    def build(ref, depth):
        if depth <= 0:
            return []
        found = []
        for blocked in claimed.get(ref.lower(), ()):
            key = blocked.lower()
            if key in seen:
                continue
            seen.add(key)
            repository, number = parts(blocked)
            found.append({
                'number': number, 'state': 'OPEN',
                'repository': {'nameWithOwner': repository},
                'blocking': {'nodes': build(blocked, depth - 1)},
            })
        return found

    return build(reference, 3)


def brief_text(issue, may_arm):
    """The brief of the engineer of `issue`; `may_arm` is `RETURN_MAY_ARM` of the pass. No text of
    GitHub goes into it."""
    repository, _, number = issue.partition('#')
    reference = f'{repository} {number}'
    return '\n'.join((
        f'Take {issue}, an open issue with no pull request, from the claim to an armed pull '
        'request.',
        f'- Read it with `agents/repo-owner/scripts/inbox.py item {issue}` from a checkout of '
        'nifeos/agent_workflow.',
        '- If it is security work by the test in script/senior_model, the body of your pull '
        'request says Security: yes, with the reason, on a line of its own.',
        '- First read the state of each thing its Dependencies or Needs field names. When one is '
        f'still open, record it with `gh issue edit {number} -R {repository} --add-blocked-by '
        '<its URL>`, for a pull request with the URL of the issue that it closes, say so in a '
        f'comment on the issue, and end. Where it closes none, run '
        f'`agents/repo-owner/scripts/triage.py hold {reference} --label needs-owner`, link the '
        'pull request in a comment on the issue, and end: the repository\'s owner files the issue '
        'that is missing.',
        f"- Claim as the repository's `AGENTS.md` says, on `lane/{number}-<slug>`, in a new "
        'worktree of a clone of that repository on this host. The directory you start in is the '
        "launcher's: write nothing there.",
        f'- Just before you claim, look for an open pull request of {issue} and for a pushed '
        f'branch `lane/{number}-*` in its repository. When either is there, another lane has the '
        'issue: say so in a comment on the issue and end, with no claim.',
        '- When this host has no clone of the repository, clone it into a new directory outside '
        'every checkout. Where the repository has no `AGENTS.md`, claim with an empty `claim:` '
        'commit on the branch and a draft pull request that opens with the lane line.',
        '- When the fix belongs in another repository of nifeos or partsfoundry, claim in that '
        'repository instead: file an issue there with its issue form, name the branch '
        '`lane/<its number>-<slug>`, and open the draft there yourself, with your owner string in '
        'backticks on its lane line from the start, a line that closes the issue you filed, and '
        f'the line `Part of {issue}`. `hand-off` takes a junior for a pull request there only when '
        'that first owner line shows that you opened it.',
        '- If something stops you before the draft exists, say why in a comment on the issue, run '
        f'`agents/repo-owner/scripts/triage.py hold {reference} --label needs-owner`, and end.',
        '- ' + may_arm.replace('this pull request', "the lane's pull request"),
        '- Take this lane until its pull request is armed. If something stops you after the draft '
        'exists, end as your definition says for it, with a WAITING or STOP line or an Ask: '
        'comment on the pull request. Never end with an open draft that has none of these.',
    )) + '\n'


class Reads:
    """What the proofs of one pass read of a repository, each read once: the `reads` of
    `issue_start_refusal` in `script/security_senior.py`. A read that fails is not kept. `together`
    has per repository the numbers whose test 4 is read in one call, once; when that call fails,
    and for another number, each is read alone, so that one issue cannot fail the others."""

    def __init__(self, round_, scripts, lists, together):
        self.round_, self.scripts, self.lists, self.together = round_, scripts, lists, together
        self.found_edges, self.found_refusals = {}, {}

    def issues(self, repository):
        kept = self.round_.issues
        if repository not in kept:
            kept[repository] = self.scripts.triage.issues(repository)
        return kept[repository]

    def edges(self, repository):
        if repository not in self.found_edges:
            self.found_edges[repository] = self.scripts.deps.edges_and_withheld(
                repository, self.scripts.settings, self.lists,
                self.scripts.trust.ReadBudget(self.lists))
        return self.found_edges[repository]

    def refusals(self, repository, number):
        deps, run = self.scripts.deps, self.round_.gh_read
        numbers = self.together.pop(repository, ())
        if len(numbers) > 1:
            with contextlib.suppress(deps.Failure, self.round_.junior.Failure):
                for each, pairs in deps.read_refusals_of(repository, numbers, run).items():
                    self.found_refusals[repository, each] = [line for line, _merged in pairs]
        if (repository, number) not in self.found_refusals:
            self.found_refusals[repository, number] = deps.refusals(repository, number, run)
        return self.found_refusals[repository, number]


def opus_issues(round_, passing, sonnets_step, asks, scripts_of, free, limit, allowed):
    """Start the ordinary engineer of the next launchable issue(s): `(free, allowed, stop)`, where
    `stop` ends the pass's new starts. `sonnets_step` is `script/orchestrator_sonnets.py`, `asks`
    is `script/orchestrator_asks.py` and `scripts_of` gives the repo-owner scripts. `allowed` is
    only tested, as in `sonnets`."""
    junior = round_.junior

    def finish(round_, free, allowed, stop, started, reason):
        if started:
            round_.notes.append(f'issue-started {started}')
        if free > 0 and reason is not None:
            round_.notes.append(f'issue-free {free} ({reason})')
        return free, allowed, stop

    def why_free():
        if len(round_.memory['starts']) >= limit:
            return 'daily-limit'
        if len(round_.memory['starts']) >= passing.seat_limit(limit):
            return 'seat-daily-limit'
        if allowed == 0:
            return f'credit-{round_.word}'
        return None

    if not round_.room(free, limit, allowed):
        return free, allowed, False
    if len(round_.memory['starts']) >= passing.seat_limit(limit):
        return finish(round_, free, allowed, False, 0, 'seat-daily-limit')
    security = junior.load_beside('security_senior', junior.SECURITY_SENIOR_PATH)
    fallback = junior.load_sonnet_fallback()
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    stale.load_review_trust = round_.review_trust
    try:
        states = passing.session_states(junior)
    except junior.Failure:
        round_.count('issue-ledger-unread')
        return finish(round_, free, allowed, True, 0, 'ledger-unread')
    unowned = sum(1 for row in round_.module.snapshot()['rows']
                  if row.get('owner') == 'none' and round_.module.is_alive(row.get('pid')))
    try:
        scripts = scripts_of()
        lists = round_.trust(scripts)
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return finish(round_, free, allowed, False, 0, 'github-failed')
    waiting = round_.waiting_graph(scripts)
    if round_.waiting_whole is not True:
        round_.count('issue-search-incomplete')
        return finish(round_, free, allowed, False, 0, 'search-incomplete')
    triples = waiting.get('edges') or ()
    edges = [(blocker, blocked) for blocker, blocked, _native in triples]
    issues = list(waiting['issues'].values())
    found_places = places([issue for issue in issues if issue.get('accepted', True)], edges)
    issues.sort(key=lambda issue: (
        *found_places.get(issue['ref'].lower(), issue_place(issue)), issue['createdAt'],
        issue['repository'].lower(), issue['number']))
    names = {issue['ref'].lower() for issue in issues}
    memory = round_.memory['opus_issues'] = {
        key: entry for key, entry in round_.memory.get('opus_issues', {}).items() if key in names}
    if not issues:
        return finish(round_, free, allowed, False, 0, 'no-launchable-issue')
    rest = datetime.timedelta(minutes=passing.HAND_OFF_MINUTES)

    def resting(pair):
        """Whether the issue `pair`, `(repository, number)`, was tried or refused a moment ago."""
        entry = memory.get('{}#{}'.format(*pair).lower())
        return (entry is not None
                and round_.clock() - passing.parse_time(entry['at']) < rest)

    together = {}
    for issue in [one for one in issues
                  if not resting((one['repository'], one['number']))][:PROOFS]:
        together.setdefault(issue['repository'], []).append(issue['number'])
    reads = Reads(round_, scripts, lists, together)

    def settle(key, entry):
        """Keep `entry`, with the time now as its last outcome."""
        entry['at'] = passing.stamp(round_.clock())
        memory[key] = entry
        round_.save()

    def skip(issue_ref, why):
        if round_.dry:
            print(f'skip issue {issue_ref} {why}')

    def ask(issue, entry, cause):
        """Ask on `issue` about `cause`, unless something withholds it."""
        if entry.get('asked') == cause:
            return
        event = asks.event_of(f"label {entry['since']}")
        if event is None:
            round_.count('ask-failed', f'{issue} no event')
            return
        if round_.asks_posted >= asks.ASKS:
            round_.count('ask-cap', issue)
            return
        if round_.dry:
            print(f'would ask {issue} {cause}')
            round_.asks_posted += 1
            return

        def unasked():
            # just before the post, since the comment is public
            repository, _, number = issue.partition('#')
            owner, _, name = repository.partition('/')
            answer = json.loads(round_.gh_read(
                'api', 'graphql', '-f', 'query=' + COMMENTS_QUERY, '-f', f'owner={owner}', '-f',
                f'name={name}', '-F', f'number={number}'))
            node = answer['data']['repository']['issue']
            if answer.get('errors') or not isinstance(node['comments']['nodes'], list):
                raise ValueError('the answer about the comments is malformed')
            return not asks.asked(node, 'issue', cause, event, fallback,
                                  stale.wait_author_trusted)

        try:
            if not round_.read(unasked):
                return
        except passing.ReadFailed as err:
            round_.count('ask-failed', f'{issue} {err}')
            return
        round_.asks_posted += 1
        if asks.post(round_, passing, issue, asks.text_of('issue', cause, event, True), 'issue'):
            entry['asked'] = cause
            round_.save()
            print(f'asked {issue} {cause}')
            round_.count('asked', f'{issue} {cause}')

    start_backlog = bool(round_.policy.get('start_backlog', True))
    started = 0
    own_starts = 0
    free_reason = None
    start_failed = False
    proofs = 0
    for issue in issues:
        issue_ref = issue['ref']
        repository = issue['repository']
        number = issue['number']
        key = issue_ref.lower()
        entry = memory.get(key)
        if not round_.room(free, limit, allowed):
            return finish(round_, free, allowed, False, started, why_free())
        if resting((repository, number)):
            round_.count('issue-rests')
            skip(issue_ref, 'it rests')
            continue
        if not start_backlog and issue.get('status') == 'Backlog':
            skip(issue_ref, 'it is in Backlog')
            continue
        if issue.get('open_sub_issues', 0) > 0:
            skip(issue_ref, 'it has open sub-issues')
            continue
        if not scripts.triage.ready([issue], scripts.settings['labels'], current=round_.clock()):
            skip(issue_ref, 'it is not ready: it is not triaged, is held, or is claimed')
            continue
        if issue.get('accepted', True) is False:
            skip(issue_ref, 'its author is not trusted and nobody has accepted it')
            continue
        if any(blocked.lower() == key for _blocker, blocked in edges):
            skip(issue_ref, 'another issue blocks it')
            continue
        if junior.senior_present(issue_ref, ''):
            skip(issue_ref, 'a senior runs or waits there')
            continue
        for_cap = {**issue, 'blocking': {'nodes': blocking_nodes(issue_ref, triples)}}
        if not round_.lane_starts(scripts, issue_ref, for_cap, extra=own_starts):
            round_.count('issue-unfinished', issue_ref)
            skip(issue_ref, 'the cap on unfinished pull requests')
            free_reason = 'unfinished-cap'
            continue
        if issue.get('private'):
            reason = junior.private_reason(issue_ref, issue=True, read=round_.gh_read)
            if reason is not None:
                skip(issue_ref, reason)
                settle(key, entry or {})
                continue
        try:
            reason, since, _ready = round_.read(
                functools.partial(security.issue_start_refusal, reads=reads,
                                  current=round_.clock(), start_backlog=start_backlog),
                repository, number, scripts.triage, scripts.deps, scripts.trust,
                scripts.settings, lists, round_.gh_read)
        except passing.ReadFailed as err:
            round_.count('issue-failed', f'{issue_ref} {err}')
            settle(key, entry or {})
            proofs += 1
            if proofs >= PROOFS:
                return finish(round_, free, allowed, False, started, 'proof-limit')
            continue
        if reason is not None:
            skip(issue_ref, reason)
            settle(key, entry or {})
            proofs += 1
            if proofs >= PROOFS:
                return finish(round_, free, allowed, False, started, 'proof-limit')
            continue
        if entry is None or entry.get('since') != since:
            entry = {**({'at': entry['at']} if entry else {}), 'since': since}
        labelled = passing.parse_time(since)
        runs = sum(1 for state in states
                   if state.get('agent') in junior.LANE_ROLES
                   and str(state.get('issue')).lower() == key
                   and state.get('exit') != 'launcher error'
                   and (started_at := passing.parse_time(state.get('started'))) is not None
                   and labelled is not None and started_at >= labelled)
        if runs >= ISSUE_RUNS:
            round_.count('issue-held', f'{issue_ref} {ISSUE_RUNS} runs left no pull request')
            settle(key, entry)
            skip(issue_ref, '2 runs left no pull request')
            ask(issue_ref, entry, 'runs')
            continue
        failed = entry.get('failed')
        if not isinstance(failed, int) or isinstance(failed, bool) or failed < 0:
            failed = 0
        if failed >= START_TRIES:
            round_.count('issue-held', f'{issue_ref} {START_TRIES} starts were refused')
            settle(key, entry)
            skip(issue_ref, '3 starts were refused')
            ask(issue_ref, entry, 'starts')
            continue
        if round_.policy['per_owner'] - unowned - started < 2:
            round_.count('issue-owner-cap')
            return finish(round_, free, allowed, False, started, 'owner-cap')
        if not round_.dry:
            state = round_.module.snapshot()
            free = min(free, round_.slots - round_.live(state) - round_.held(state))
            if not round_.room(free, limit, allowed):
                return finish(round_, free, allowed, False, started, why_free())
            root = round_.run_root()
            if root is None:
                return finish(round_, free, allowed, True, started, 'worktree-failed')
        settle(key, entry)
        if round_.dry:
            if round_.new_work_waits:
                print(f'would hold back issue {issue_ref}')
                return finish(round_, free, allowed, False, started, 'new-work-held')
            round_.count_start()
            round_.say(f'issue {issue_ref}')
            started += 1
            free -= 1
            if allowed is not None:
                allowed -= 1
            if not round_.cap().exempt(issue_ref, round_.policy['unfinished_exempt']):
                own_starts += 1
            continue
        name = 'opus-issue--' + issue_ref.replace('/', '--').replace('#', '--') + '.md'
        brief = round_.write_brief(name, brief_text(issue_ref, passing.RETURN_MAY_ARM))
        said = round_.begin(['start', root, brief, '--agent', 'senior-engineer', '--parent',
                             'none', '--detach', '--issue', issue_ref],
                            round_.count_start(), 'issue', issue_ref, root)
        if said == 'started':
            started += 1
            free -= 1
            if allowed is not None:
                allowed -= 1
            if not round_.cap().exempt(issue_ref, round_.policy['unfinished_exempt']):
                own_starts += 1
            continue
        if said == 'queued':
            return finish(round_, free, allowed, True, started, 'queued')
        if said == 'timeout':
            return finish(round_, free, allowed, True, started, 'timeout')
        message = sonnets_step.start_refusal(round_, 'issue', issue_ref)
        if not asks.passes_by(message):
            entry['failed'] = failed + 1
            round_.save()
            if entry['failed'] >= START_TRIES:
                ask(issue_ref, entry, 'starts')
        start_failed = True
        continue
    if free > 0:
        if free_reason is not None:
            reason = free_reason
        elif start_failed:
            reason = 'start-failed'
        else:
            reason = 'no-launchable-issue'
    else:
        reason = None
    return finish(round_, free, allowed, False, started, reason)
