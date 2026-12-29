"""The step of a pass that starts the first Claude Opus senior of a security issue that has no pull
request.

`script/orchestrator_pass.py` imports this module in `Round.opus_issues` and calls `opus_issues`; it
is not a command. The launcher's proof (`issue_refusal` of `script/security_senior.py`, asked again
at the start) stays the only judge of a start: every test here only withholds one.

WHAT IT DOES. At a `claude_seniors` of 0 in `[host]`, or with no slot, start of the day or credit
left, it reads nothing. It also reads nothing while the subscription refuses, while a probe of this
pass runs, or while the bound of Claude seniors is full ("THE OPUS SENIORS" and "A REFUSAL BY THE
SUBSCRIPTION" in `script/orchestrator_sonnets.py`). Else one search gives the open issues of both
organizations that carry the label `security`, the oldest first, without the repositories of
`seat_skip`. A hold of the seats does not apply, since it is about seats that failed. Each issue in
turn is proved, at most `PROOFS` in one pass, and the pass starts at most one. An issue rests
`HAND_OFF_MINUTES` after it was tried or refused by the proof, is left while a senior runs or waits
on it, and is left while the cap on unfinished pull requests would refuse its lane.
The proofs of one pass read the issues of a repository, its edges and test 4 of the issues they will
come to once (`Reads`), so an answer can be as old as the pass; the launcher reads all of it again.

The senior is started as `start <worktree> <brief> --agent senior-engineer --parent none --model
claude-code/claude-opus-5.6 --detach --issue <issue>`, with the launcher of the checkout that
`run_root` gives, in it. The brief is `pass-briefs/opus-issue--<owner>--<repo>--<N>.md` and holds no
text of GitHub. An issue with `ISSUE_RUNS` runs since its label was set, none of them `launcher
error`, or with `START_TRIES` refused starts, is held, and the pass asks on the issue and adds
`needs-owner` (`script/orchestrator_asks.py`). Setting the label anew frees it.

THE MEMORY. `opus_issues` of `pass.json` holds per issue, in lower case, `at`, the time of the last
try or refused proof, and once a proof gave no reason `since`, the time the label was set, with
`failed`, the refused starts, and `asked`, the cause asked about. A new `since` drops the last two.
An entry is dropped when the search no longer lists its issue.

ITS WORDS. `opus` for a start; `opus-rests`, `opus-held`, `opus-failed`, `opus-owner-cap`,
`opus-ledger-unread`, `opus-queued`, `opus-timeout`, `claude-rests`, `github-failed`, `asked`,
`ask-failed`, `ask-label-failed` and `ask-cap`. A dry run prints `would start opus <issue>`, `skip
opus <issue> <reason>` or `would ask <issue> <cause>`. While new work waits ("NEW WORK" in
`script/orchestrator_pass.py`), a real pass does not run this step, and a dry run prints `would
hold back opus <issue>` in place of the start.

BUGS. Nothing on GitHub shows a start before the senior's draft, so two hosts with a
`claude_seniors` over 0 can each start a senior on one issue, and the counts of runs and refused
starts are of one host. Set the key over 0 on one host only. The search shows the first 100 issues.
A lane in a repository of which no session on this host names a directory becomes `opus-elsewhere`
once it has a draft, until a junior or a senior of it ran here. The class is not read again while
the senior runs. An issue whose first part merged as `Part of` is refused by test 4 as any other is,
and a person continues it. A label that no trusted account set, or an issue that the proof refuses
for another reason that lasts, is shown by a dry run only.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495: this module,
`opus_issues`, `ISSUE_RUNS`, `PROOFS`, `START_TRIES`, `SEARCH`, `COMMENTS_QUERY`, `brief_text`,
`pass-briefs/opus-issue--<owner>--<repo>--<N>.md` and the key `opus_issues` of `pass.json`.
`Reads`: provisional, minted 2026-12-28 (UTC) by lane/774-app-reads.
"""

import contextlib
import datetime
import json
import os
import re

# the runs that started since the label was set, with no pull request, after which a pass asks
ISSUE_RUNS = 2
# the proofs that one pass runs at most
PROOFS = 5
# the refused starts since the label was set after which a pass asks
START_TRIES = 3
SEARCH = ('is:issue is:open is:public archived:false label:security org:nifeos '
          'org:partsfoundry')
COMMENTS_QUERY = ('query($owner:String!,$name:String!,$number:Int!){'
                  'repository(owner:$owner,name:$name){issue(number:$number){'
                  'comments(last:100){nodes{body author{__typename login}}}}}}')
API = 'https://api.github.com/repos/'
REPOSITORY = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')


def brief_text(issue, may_arm):
    """The brief of the senior of `issue`; `may_arm` is `RETURN_MAY_ARM` of the pass. No text of
    GitHub goes into it."""
    repository, _, number = issue.partition('#')
    reference = f'{repository} {number}'
    return '\n'.join((
        f'Take {issue}, a security issue with no pull request, from the claim to an armed pull '
        'request.',
        f'- Read it with `agents/repo-owner/scripts/inbox.py item {issue}` from a checkout of '
        'nifeos/agent_workflow. It is `Security: yes`, and the body of your pull request says so '
        'on a line of its own with the reason.',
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


def read_issues(round_):
    """`(found, whole)`: `found` is `(repository, number)` of each issue that the search lists,
    the oldest first, and `whole` is whether they are all that it counts."""
    answer = json.loads(round_.gh_read(
        'api', '-X', 'GET', 'search/issues', '-f', 'q=' + SEARCH, '-f', 'sort=created', '-f',
        'order=asc', '-f', 'per_page=100'))
    if answer['incomplete_results'] is not False:
        raise ValueError('the search answer is incomplete')
    found = []
    for item in answer['items']:
        url, number = item['repository_url'], item['number']
        repository = url.removeprefix(API)
        if not (url.startswith(API) and REPOSITORY.fullmatch(repository)
                and type(number) is int and number > 0):
            raise ValueError('the search answer is malformed')
        found.append((repository, number))
    total = answer.get('total_count')
    return found, type(total) is int and total == len(answer['items'])


class Reads:
    """What the proofs of one pass read of a repository, each read once: the `reads` of
    `issue_refusal` in `script/security_senior.py`. A read that fails is not kept. `together` has
    per repository the numbers whose test 4 is read in one call, once; when that call fails, and
    for another number, each is read alone, so that one issue cannot fail the others."""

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
    """Start the Claude Opus senior of one security issue with no pull request:
    `(free, allowed, stop)`, where `stop` ends the pass's new starts. `sonnets_step` is
    `script/orchestrator_sonnets.py`, `asks` is `script/orchestrator_asks.py` and `scripts_of`
    gives the repo-owner scripts. `allowed` is only tested, as in `sonnets`.

    Sets `round_.claude_live`, the Claude seniors that run, once the bound was tested. Sets
    `round_.security_issues` at its last `return`, when no start was tried and the search showed
    every issue: the `(repository, number)` of each listed issue outside `seat_skip` for which
    neither the proof of this pass gave a reason nor a senior was found present."""
    seniors = round_.policy['claude_seniors']
    if seniors == 0 or not round_.room(free, limit, allowed):
        return free, allowed, False
    junior = round_.junior
    security = junior.load_beside('security_senior', junior.SECURITY_SENIOR_PATH)
    fallback = junior.load_sonnet_fallback()
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    stale.load_review_trust = round_.review_trust
    step = sonnets_step.Step(round_, passing, None, None, None, None, asks)
    try:
        step.states = passing.session_states(junior)
    except junior.Failure:
        round_.count('opus-ledger-unread')
        return free, allowed, True
    reason = step.refused()
    if reason is not None:
        if not any(word == 'claude-rests' for word, _detail in round_.tally):
            round_.count('claude-rests', reason)
        return free, allowed, False
    # the one try of this pass has begun, or the bound is full
    live = step.live()
    if (step.probing() and live > 0) or live >= seniors:
        return free, allowed, False
    round_.claude_live = live
    try:
        found, whole = round_.read(read_issues, round_)
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return free, allowed, False

    def skip(issue, why):
        if round_.dry:
            print(f'skip opus {issue} {why}')

    skipped = {name.lower() for name in round_.policy['seat_skip']}
    listed = []
    for repository, number in found:
        if repository.lower() in skipped:
            skip(f'{repository}#{number}', 'seat-skip')
        else:
            listed.append((repository, number))
    # the issues that nothing has shown to wait for no start of this host
    left = list(listed)
    names = {f'{repository}#{number}'.lower() for repository, number in found}
    memory = round_.memory['opus_issues'] = {
        key: entry for key, entry in round_.memory.get('opus_issues', {}).items() if key in names}
    rest = datetime.timedelta(minutes=passing.HAND_OFF_MINUTES)
    unowned = sum(1 for row in round_.module.snapshot()['rows']
                  if row.get('owner') == 'none' and round_.module.is_alive(row.get('pid')))
    scripts = lists = reads = None
    proofs = 0

    def resting(pair):
        """Whether the issue `pair`, `(repository, number)`, was tried or refused a moment ago."""
        entry = memory.get('{}#{}'.format(*pair).lower())
        return (entry is not None
                and round_.clock() - passing.parse_time(entry['at']) < rest)

    def settle(key, entry):
        """Keep `entry`, with the time now as its last outcome."""
        entry['at'] = passing.stamp(round_.clock())
        memory[key] = entry
        round_.save()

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

    for repository, number in listed:
        issue = f'{repository}#{number}'
        key = issue.lower()
        entry = memory.get(key)
        if resting((repository, number)):
            round_.count('opus-rests', issue)
            continue
        if junior.senior_present(issue, ''):
            skip(issue, 'a senior runs or waits there')
            left.remove((repository, number))
            continue
        if scripts is None:
            # one admission of the passes' own owner stays for the next sweep
            if round_.policy['per_owner'] - unowned < 2:
                round_.count('opus-owner-cap')
                break
            try:
                scripts = scripts_of()
                lists = round_.trust(scripts)
            except passing.ReadFailed as err:
                round_.notes.append(f'github-failed {err}')
                break
            together = {}
            for each, one in [pair for pair in listed if not resting(pair)][:PROOFS]:
                together.setdefault(each, []).append(one)
            reads = Reads(round_, scripts, lists, together)
        if proofs >= PROOFS:
            break
        proofs += 1
        try:
            reason, since, ready = round_.read(
                security.issue_refusal, repository, number, scripts.triage, scripts.deps,
                scripts.trust, scripts.settings, lists, round_.gh_read, reads)
        except passing.ReadFailed as err:
            settle(key, entry or {})
            round_.count('opus-failed', f'{issue} {err}')
            continue
        if reason is not None:
            # not counted: a lane with a draft is refused by test 4 at every proof
            skip(issue, reason)
            left.remove((repository, number))
            settle(key, entry or {})
            continue
        if entry is None or entry.get('since') != since:
            entry = {**({'at': entry['at']} if entry else {}), 'since': since}
        labelled = passing.parse_time(since)
        runs = sum(1 for state in step.states
                   if state.get('agent') in junior.LANE_ROLES
                   and state.get('model') == junior.CLAUDE_OPUS
                   and str(state.get('issue')).lower() == key
                   and state.get('exit') != 'launcher error'
                   and (started := passing.parse_time(state.get('started'))) is not None
                   and started >= labelled)
        if runs >= ISSUE_RUNS:
            round_.count('opus-held', f'{issue} {ISSUE_RUNS} runs left no pull request')
            settle(key, entry)
            ask(issue, entry, 'runs')
            continue
        failed = entry.get('failed')
        if not isinstance(failed, int) or isinstance(failed, bool) or failed < 0:
            failed = 0
        if failed >= START_TRIES:
            round_.count('opus-held', f'{issue} {START_TRIES} starts were refused')
            settle(key, entry)
            ask(issue, entry, 'starts')
            continue
        if not round_.lane_starts(scripts, issue, ready):
            skip(issue, 'the cap on unfinished pull requests')
            settle(key, entry)
            continue
        root = None
        if not round_.dry:
            root = round_.run_root()
            if root is None:
                return free, allowed, True
        settle(key, entry)
        said = 'started'
        if round_.dry and round_.new_work_waits:
            # only a dry run gets here then; the start takes no slot and no count
            print(f'would hold back opus {issue}')
            return free, allowed, False
        if round_.dry:
            round_.count_start()
            round_.say(f'opus {issue}')
        else:
            name = 'opus-issue--' + issue.replace('/', '--').replace('#', '--') + '.md'
            brief = round_.write_brief(name, brief_text(issue, passing.RETURN_MAY_ARM))
            said = round_.begin(['start', root, brief, '--agent', 'senior-engineer', '--parent',
                                 'none', '--model', junior.CLAUDE_OPUS, '--detach', '--issue',
                                 issue], round_.count_start(), 'opus', issue, root)
        if said == 'started':
            return free - 1, allowed, False
        if said == 'failed':
            if not asks.passes_by(sonnets_step.start_refusal(round_, 'opus', issue)):
                entry['failed'] = failed + 1
                round_.save()
                if entry['failed'] >= START_TRIES:
                    ask(issue, entry, 'starts')
            return free, allowed, False
        return free, allowed, True
    if whole:
        round_.security_issues = left
    return free, allowed, False
