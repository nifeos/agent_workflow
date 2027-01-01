"""The step of a pass that starts the ordinary engineer of the next launchable triaged open issue
or issues.

`script/orchestrator_pass.py` imports this module in `Round.opus_issues` and calls `opus_issues`; it
is not a command. The launcher's proof (`issue_start_refusal` of `script/security_senior.py`, asked
again at the start) stays the only judge of a start: every test here only withholds one.

WHAT IT DOES. It reads the waiting graph (every page, or starts nothing) and sorts its open issues
by `script/order_of_work.py`: urgent first; then started work high to low; then not-started work
high to low; an issue that blocks higher work takes its place through the chain of those it blocks;
an issue with no level counts as medium; and within one place the oldest creation, then the
lowercased ref decide. Every repository of both organizations is included, `seat_skip` does not
apply, security issues and private repositories are included, and private security work is skipped
by `private_reason`. With `start_backlog` false an issue in `Backlog` is skipped as `it is in
Backlog`, unless it carries `main-red`; such an issue runs the tests below on a copy with status
`Todo` and, when they all pass, is moved to `Todo` just before the start proof. No Claude model is
read. Before a real start it claims the issue for this
fleet (`Round.claim_issue`), and a refused claim starts nothing (`issue-claimed`). One issue rests
`HAND_OFF_MINUTES` after it was tried or refused by the proof, is left while a senior runs or waits
on it, and is left while the cap on unfinished pull requests would refuse its lane. An issue with
`ISSUE_RUNS` runs since its ready label was set, none of them `launcher error`, or with
`START_TRIES` refused starts, is held, and the pass asks on the issue and adds `needs-owner`
(`script/orchestrator_asks.py`). Setting the ready label anew frees it.

An issue that an open pull request waits for, as `Round.waited_for` gives it, goes before every
other new issue, after a `main-red` issue. Its start names `--waited`, uses a brief that applies the
security test in `script/senior_model` first and ends after labelling security work with
`triage.py security`, rests an hour after a try, and gets at most two such seniors in 24 hours in
`blockers` of `pass.json` (`blocker-held`). The pass writes the list it allows to `blockers.json`
beside `pass.json`; a repository of `seat_skip` is left out unless
`[pass] start_blockers_in_seat_skip` is true.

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

An issue that a waiting record of the host's state names is left out before any proof and counted
`issue-waiting <issue>`, since the outside-wait step takes it up ahead of new work. That hold uses
`orchestrator.waiting_for` on the pass snapshot and adds no GitHub read. `issue-waiting` is
provisional, minted 2026-12-31 (UTC) by lane/893-slot-record.

ITS WORDS. `issue` for a start; `issue-rests`, `issue-held`, `issue-failed`, `issue-claimed`,
`issue-owner-cap`, `issue-ledger-unread`, `issue-queued`, `issue-timeout`, `github-failed`,
`asked`, `ask-failed`, `ask-cap`, `issue-started`, `issue-free`, `blocker-held` and
`proof-limit`. A dry run prints `would start issue <issue>`, `skip issue <issue> <reason>`, `would
ask <issue> <cause>` or `would hold back issue <issue>`.

BUGS. A fleet claims the issue on GitHub before the start (`script/fleet_claim.py`); a claim lasts
60 minutes and is not renewed or released, `handover` does not release the old fleet's claims, the
launcher claims again before admission, and its `claim refused: ` message is not a refused start.
A lane in a repository of which no session on this host names a directory becomes `opus-elsewhere`
once it has a draft, until a junior or a senior of it ran here. An issue whose first part merged as
`Part of` is refused by test 4 as any other is, and a person continues it. A label that no trusted
account set, or an issue that the proof refuses for another reason that lasts, is shown by a dry
run only.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495: this module,
`opus_issues`, `ISSUE_RUNS`, `PROOFS`, `START_TRIES`, `COMMENTS_QUERY`, `brief_text`,
`pass-briefs/opus-issue--<owner>--<repo>--<N>.md` and the key `opus_issues` of `pass.json`. Those
names and the Opus spelling are provisional and keep it after nifeos/agent_workflow#943;
nifeos/agent_workflow#867 must keep or rename them. `blocking_nodes` is a provisional name minted
by this change (nifeos/agent_workflow#943). `issue-claimed` and `Round.claim_issue` are provisional
names, minted 2026-12-29 (UTC) in nifeos/agent_workflow#920. `Reads`: provisional, minted
2026-12-28 (UTC) by lane/774-app-reads. `blocker-held`, `waited`, `blockers.json` and
`start_blockers_in_seat_skip`: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#872.
"""

import contextlib
import datetime
import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import order_of_work  # noqa: E402

# the runs that started since the label was set, with no pull request, after which a pass asks
ISSUE_RUNS = 2
# the proofs that end in a refusal or a failed read, at most, in one pass
PROOFS = 5
# the refused starts since the label was set after which a pass asks
START_TRIES = 3
COMMENTS_QUERY = ('query($owner:String!,$name:String!,$number:Int!){'
                  'repository(owner:$owner,name:$name){issue(number:$number){'
                  'comments(last:100){nodes{body author{__typename login}}}}}}')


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


def brief_text(issue, may_arm, waited=False):
    """The brief of the engineer of `issue`; `may_arm` is `RETURN_MAY_ARM` of the pass, and with
    `waited` the issue is one that an open pull request waits for. No text of GitHub goes into
    it."""
    repository, _, number = issue.partition('#')
    reference = f'{repository} {number}'
    security_line = (
        f'- Apply the security test in script/senior_model first. If {issue} is security work, run '
        f'`agents/repo-owner/scripts/triage.py security {repository} {number}`, say so in a '
        'comment on the issue, and end without claiming or starting a lane.'
        if waited else
        '- If it is security work by the test in script/senior_model, the body of your pull '
        'request says Security: yes, with the reason, on a line of its own.')
    return '\n'.join((
        f'Take {issue}, an open issue with no pull request, from the claim to an armed pull '
        'request.',
        f'- Read it with `agents/repo-owner/scripts/inbox.py item {issue}` from a checkout of '
        'nifeos/agent_workflow.',
        security_line,
        '- When your session has a helper server (`script/opencode_junior` gives one under '
        '`helpers_per_slot`), keep your session and the lane from the claim to the merge: call '
        '`script/helper review plan`, `script/helper junior`, `script/helper fix` and '
        '`script/helper watch <owner>/<repo>#<N> <worktree>` in it, answer each result there, and '
        'do not hand off or end on a `WAITING` line while you can call '
        '(`skills/queue/senior.md`, "The owner\'s session"). The hand-off, the wait lines and the '
        'chain are the safety net for a session without a helper server.',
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
        '- Take this lane until its pull request is armed, and with a helper server until it is '
        'merged. If something stops you after the draft '
        'exists, end as your definition says for it, with a WAITING or STOP line or an Ask: '
        'comment on the pull request. Never end with an open draft that has none of these.',
    )) + '\n'


class Reads:
    """What the proofs of one pass read of a repository, each read once: the `reads` of
    `issue_start_refusal` in `script/security_senior.py`. A read that fails is not kept. The edges
    are shared through `Round.edges`; `issues` and `refusals` keep their own caches. `together`
    has per repository the numbers whose test 4 is read in one call, once; when that call fails,
    and for another number, each is read alone, so that one issue cannot fail the others."""

    def __init__(self, round_, scripts, lists, together):
        self.round_, self.scripts, self.lists, self.together = round_, scripts, lists, together
        self.found_refusals = {}

    def issues(self, repository):
        kept = self.round_.issues
        if repository not in kept:
            kept[repository] = self.scripts.triage.issues(repository)
        return kept[repository]

    def edges(self, repository):
        return self.round_.edges(self.scripts, repository)

    def refusals(self, repository, number):
        deps, run = self.scripts.deps, self.round_.gh_read
        numbers = self.together.pop(repository, ())
        if len(numbers) > 1:
            with contextlib.suppress(deps.Failure, self.round_.junior.Failure):
                for each, pairs in deps.read_refusals_of(repository, numbers, run,
                                                         self.lists).items():
                    self.found_refusals[repository, each] = [line for line, _merged in pairs]
        if (repository, number) not in self.found_refusals:
            self.found_refusals[repository, number] = deps.refusals(repository, number, run,
                                                                    self.lists)
        return self.found_refusals[repository, number]


def candidates(round_, passing, sonnets_step, asks, scripts_of, free, limit, allowed):
    """The candidates for the ordinary engineers of the launchable issues: `(candidates, stop,
    finish)`."""
    junior = round_.junior
    noop = lambda free, allowed: None
    counters = {'started': 0, 'own_starts': 0, 'proofs': 0, 'closed': False,
                'start_failed': False, 'free_reason': None, 'reason': None}

    def make_finish(fixed_reason=None):
        def finish(free, allowed):
            if counters['started']:
                round_.notes.append(f"issue-started {counters['started']}")
            if free > 0:
                if fixed_reason is not None:
                    why = fixed_reason
                elif counters['reason'] is not None:
                    why = counters['reason']
                elif counters['free_reason'] is not None:
                    why = counters['free_reason']
                elif counters['start_failed']:
                    why = 'start-failed'
                elif counters['closed']:
                    why = None
                elif why_free() is not None:
                    why = why_free()
                else:
                    why = 'no-launchable-issue'
                if why is not None:
                    round_.notes.append(f"issue-free {free} ({why})")
        return finish

    finish = make_finish()

    def why_free():
        if len(round_.memory['starts']) >= limit:
            return 'daily-limit'
        if len(round_.memory['starts']) >= passing.seat_limit(limit):
            return 'seat-daily-limit'
        if allowed == 0:
            return f'credit-{round_.word}'
        return None

    if not round_.room(free, limit, allowed):
        return [], False, noop
    if len(round_.memory['starts']) >= passing.seat_limit(limit):
        return [], False, make_finish('seat-daily-limit')
    security = junior.load_beside('security_senior', junior.SECURITY_SENIOR_PATH)
    fallback = junior.load_sonnet_fallback()
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    stale.load_review_trust = round_.review_trust
    try:
        states = passing.session_states(junior)
    except junior.Failure:
        round_.count('issue-ledger-unread')
        return [], True, make_finish('ledger-unread')
    unowned = sum(1 for row in round_.module.snapshot()['rows']
                  if row.get('owner') == 'none' and round_.module.is_alive(row.get('pid')))
    try:
        scripts = scripts_of()
        lists = round_.trust(scripts)
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return [], False, make_finish('github-failed')
    waiting = round_.waiting_graph(scripts)
    if round_.waiting_whole is not True:
        round_.count('issue-search-incomplete')
        return [], False, make_finish('search-incomplete')
    triples = waiting.get('edges') or ()
    edges = [(blocker, blocked) for blocker, blocked, _native in triples]
    issues = list(waiting['issues'].values())
    if not issues:
        round_.write_blockers({})
        return [], False, make_finish('no-launchable-issue')
    waited = round_.waited_for(scripts, round_.module.snapshot()) or {}
    blocker_entries = {}
    for entries in waited.values():
        for found, pull_request, between in entries:
            blocker_entries.setdefault(found['ref'].lower(), (found, pull_request, between))
    skipped_repos = {name.lower() for name in round_.policy.get('seat_skip', ())}
    seat_skip_allowed = bool(round_.policy.get('start_blockers_in_seat_skip', False))
    blocker_allowed = {
        key: entry for key, entry in blocker_entries.items()
        if entry[0]['repository'].lower() not in skipped_repos or seat_skip_allowed}
    round_.write_blockers(blocker_allowed)

    def waited_item(issue):
        item = order_of_work.issue_item(issue, issue.get('repository'))
        if issue['ref'].lower() in blocker_allowed:
            item['waited'] = True
        return item

    issues.sort(key=lambda issue: order_of_work.place(
        waited_item(issue), waiting.get('order') or {}))
    names = {issue['ref'].lower() for issue in issues}
    memory = round_.memory['opus_issues'] = {
        key: entry for key, entry in round_.memory.get('opus_issues', {}).items() if key in names}
    rest = datetime.timedelta(minutes=passing.HAND_OFF_MINUTES)
    blocker_rest = datetime.timedelta(hours=passing.BLOCKER_HOURS)

    def blocker_seats(key):
        """The blocker seniors started on `key` in `BLOCKER_HOURS`, and the time of the last."""
        entry = round_.memory.get('blockers', {}).get(key)
        if entry is None:
            return 0, None
        at = passing.parse_time(entry['at'])
        if at is None or round_.clock() - at >= blocker_rest:
            return 0, None
        return entry['seats'], at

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

        def posted():
            entry['asked'] = cause
            round_.save()
            print(f'asked {issue} {cause}')
            round_.count('asked', f'{issue} {cause}')

        asks.post(round_, passing, issue, asks.text_of('issue', cause, event, True), 'issue',
                  posted)

    start_backlog = bool(round_.policy.get('start_backlog', True))
    candidates = []
    for issue in issues:
        blocker_info = blocker_allowed.get(issue['ref'].lower())

        def make_start(issue=issue, blocker_info=blocker_info):
            def start(free):
                issue_ref = issue['ref']
                repository = issue['repository']
                number = issue['number']
                key = issue_ref.lower()
                entry = memory.get(key)
                if not round_.room(free, passing.seat_limit(limit), allowed):
                    counters['reason'] = why_free()
                    counters['closed'] = True
                    return 'settled'
                if round_.module.waiting_for(round_.module.snapshot(), issue=issue_ref):
                    round_.count('issue-waiting', issue_ref)
                    skip(issue_ref, 'it waits outside')
                    return 'settled'
                backlog_move = (not start_backlog and issue.get('status') == 'Backlog')
                labels = {label.get('name') if isinstance(label, dict) else label
                          for label in issue.get('labels') or ()}
                special = (blocker_info is not None and 'security' not in labels)
                if backlog_move and 'main-red' not in labels:
                    skip(issue_ref, 'it is in Backlog')
                    return 'settled'
                if resting((repository, number)):
                    round_.count('issue-rests')
                    skip(issue_ref, 'it rests')
                    return 'settled'
                if special:
                    started_seats, last_start = blocker_seats(key)
                    if last_start is not None and round_.clock() - last_start < rest:
                        round_.count('issue-rests')
                        skip(issue_ref, 'it rests')
                        return 'settled'
                    if started_seats >= passing.BLOCKER_SEATS:
                        round_.count('blocker-held',
                                     f'{issue_ref} {passing.BLOCKER_SEATS} starts in '
                                     f'{passing.BLOCKER_HOURS} hours')
                        skip(issue_ref, '2 blocker seniors in 24 hours')
                        return 'settled'
                work_issue = {**issue, 'status': 'Todo'} if backlog_move else issue
                if work_issue.get('open_sub_issues', 0) > 0:
                    skip(issue_ref, 'it has open sub-issues')
                    return 'settled'
                if not scripts.triage.ready([work_issue], scripts.settings['labels'],
                                            current=round_.clock()):
                    skip(issue_ref, 'it is not ready: it is not triaged, is held, or is claimed')
                    return 'settled'
                if work_issue.get('accepted', True) is False:
                    skip(issue_ref, 'its author is not trusted and nobody has accepted it')
                    return 'settled'
                if any(blocked.lower() == key for _blocker, blocked in edges):
                    skip(issue_ref, 'another issue blocks it')
                    return 'settled'
                if junior.senior_present(issue_ref, ''):
                    skip(issue_ref, 'a senior runs or waits there')
                    return 'settled'
                for_cap = {**work_issue, 'blocking': {'nodes': blocking_nodes(issue_ref, triples)}}
                if not round_.lane_starts(scripts, issue_ref, for_cap,
                                          extra=counters['own_starts']):
                    round_.count('issue-unfinished')
                    skip(issue_ref, 'the cap on unfinished pull requests')
                    counters['free_reason'] = 'unfinished-cap'
                    return 'settled'
                if issue.get('private'):
                    reason = junior.private_reason(issue_ref, issue=True, read=round_.gh_read)
                    if reason is not None:
                        skip(issue_ref, reason)
                        settle(key, entry or {})
                        return 'settled'
                if backlog_move:
                    if round_.dry:
                        print(f'would move {issue_ref} to Todo')
                    else:
                        try:
                            moved = round_.read(round_.issue_status().backlog_to_todo,
                                                issue_ref, round_.gh_read)
                        except passing.ReadFailed:
                            moved = False
                        if moved:
                            issue['status'] = 'Todo'
                            round_.notes.append(f'backlog-to-todo {issue_ref}')
                        else:
                            round_.count('status-failed', issue_ref)
                            skip(issue_ref, 'it is in Backlog')
                            return 'settled'
                proof_backlog = True if backlog_move else start_backlog
                try:
                    reason, since, _ready = round_.read(
                        functools.partial(security.issue_start_refusal, reads=reads,
                                          current=round_.clock(),
                                          start_backlog=proof_backlog),
                        repository, number, scripts.triage, scripts.deps, scripts.trust,
                        scripts.settings, lists, round_.gh_read)
                except passing.ReadFailed as err:
                    round_.count('issue-failed', f'{issue_ref} {err}')
                    settle(key, entry or {})
                    counters['proofs'] += 1
                    if counters['proofs'] >= PROOFS:
                        counters['reason'] = 'proof-limit'
                        counters['closed'] = True
                    return 'settled'
                if reason is not None:
                    skip(issue_ref, reason)
                    settle(key, entry or {})
                    counters['proofs'] += 1
                    if counters['proofs'] >= PROOFS:
                        counters['reason'] = 'proof-limit'
                        counters['closed'] = True
                    return 'settled'
                if entry is None or entry.get('since') != since:
                    entry = {**({'at': entry['at']} if entry else {}), 'since': since}
                failed = entry.get('failed')
                if not isinstance(failed, int) or isinstance(failed, bool) or failed < 0:
                    failed = 0
                if not special:
                    labelled = passing.parse_time(since)
                    runs = sum(1 for state in states
                               if state.get('agent') in junior.LANE_ROLES
                               and str(state.get('issue')).lower() == key
                               and state.get('exit') != 'launcher error'
                               and (started_at := passing.parse_time(state.get('started')))
                               is not None
                               and labelled is not None and started_at >= labelled)
                    if runs >= ISSUE_RUNS:
                        round_.count('issue-held',
                                     f'{issue_ref} {ISSUE_RUNS} runs left no pull request')
                        settle(key, entry)
                        skip(issue_ref, '2 runs left no pull request')
                        ask(issue_ref, entry, 'runs')
                        return 'settled'
                    if failed >= START_TRIES:
                        round_.count('issue-held',
                                     f'{issue_ref} {START_TRIES} starts were refused')
                        settle(key, entry)
                        skip(issue_ref, '3 starts were refused')
                        ask(issue_ref, entry, 'starts')
                        return 'settled'
                if round_.policy['per_owner'] - unowned - counters['started'] < 2:
                    round_.count('issue-owner-cap')
                    counters['reason'] = 'owner-cap'
                    counters['closed'] = True
                    return 'settled'
                if not round_.dry:
                    state = round_.module.snapshot()
                    free = min(free, round_.slots - round_.live(state)
                               - round_.held_without_lane(state))
                    if not round_.room(free, passing.seat_limit(limit), allowed):
                        counters['reason'] = why_free()
                        counters['closed'] = True
                        return 'settled'
                    root = round_.run_root()
                    if root is None:
                        counters['reason'] = 'worktree-failed'
                        counters['closed'] = True
                        return 'stop'
                    try:
                        claimed, holder = round_.claim_issue(scripts, issue_ref)
                    except passing.ReadFailed as err:
                        round_.count('issue-failed', f'{issue_ref} {err}')
                        settle(key, entry or {})
                        counters['proofs'] += 1
                        if counters['proofs'] >= PROOFS:
                            counters['reason'] = 'proof-limit'
                            counters['closed'] = True
                        return 'settled'
                    if not claimed:
                        round_.count('issue-claimed', f'{issue_ref} {holder}')
                        return 'settled'
                settle(key, entry)
                if round_.dry:
                    if round_.new_work_waits:
                        print(f'would hold back issue {issue_ref}')
                        counters['reason'] = 'new-work-held'
                        counters['closed'] = True
                        return 'settled'
                    round_.count_start()
                    round_.say(f'issue {issue_ref}')
                    if special:
                        round_.notes.append(
                            f'unblocks {issue_ref} for {blocker_info[1]}')
                    counters['started'] += 1
                    if not round_.cap().exempt(issue_ref,
                                               round_.policy['unfinished_exempt']):
                        counters['own_starts'] += 1
                    return 'started'
                name = 'opus-issue--' + issue_ref.replace('/', '--').replace('#', '--') + '.md'
                brief = round_.write_brief(
                    name, brief_text(issue_ref, passing.RETURN_MAY_ARM, waited=special))
                arguments = ['start', root, brief, '--agent', 'senior-engineer',
                             '--parent', 'none', '--detach', '--issue', issue_ref]
                if special:
                    arguments.append('--waited')
                said = round_.begin(arguments, round_.count_start(), 'issue', issue_ref, root)
                if said in ('started', 'queued') and special:
                    seats_before, _last = blocker_seats(key)
                    round_.memory.setdefault('blockers', {})[key] = {
                        'at': passing.stamp(round_.clock()), 'seats': seats_before + 1}
                    round_.notes.append(f'unblocks {issue_ref} for {blocker_info[1]}')
                    round_.save()
                if said == 'started':
                    counters['started'] += 1
                    if not round_.cap().exempt(issue_ref,
                                               round_.policy['unfinished_exempt']):
                        counters['own_starts'] += 1
                    return 'started'
                if said == 'queued':
                    counters['reason'] = 'queued'
                    counters['closed'] = True
                    return 'stop'
                if said == 'timeout':
                    counters['reason'] = 'timeout'
                    counters['closed'] = True
                    return 'stop'
                message = sonnets_step.start_refusal(round_, 'issue', issue_ref)
                if not asks.passes_by(message):
                    entry['failed'] = failed + 1
                    round_.save()
                    if not special and entry['failed'] >= START_TRIES:
                        ask(issue_ref, entry, 'starts')
                counters['start_failed'] = True
                return 'settled'
            return start

        def can_start(free):
            if counters['closed']:
                return False
            return free > round_.held_without_lane(round_.module.snapshot())

        candidates.append(passing.candidate(
            waited_item(issue), make_start(), can_start, kind='issue'))
    return candidates, False, finish


def opus_issues(round_, passing, sonnets_step, asks, scripts_of, free, limit, allowed):
    """Start the ordinary engineer of the next launchable issue(s): `(free, allowed, stop)`, where
    `stop` ends the pass's new starts. `sonnets_step` is `script/orchestrator_sonnets.py`, `asks`
    is `script/orchestrator_asks.py` and `scripts_of` gives the repo-owner scripts. `allowed` is
    only tested, as in `sonnets`."""
    candidates_, stop, finish = candidates(
        round_, passing, sonnets_step, asks, scripts_of, free, limit, allowed)
    places = round_.order_places(candidates_)
    free, allowed, stopped = round_.run_candidates(candidates_, free, limit, allowed, places)
    finish(free, allowed)
    return free, allowed, stop or stopped
