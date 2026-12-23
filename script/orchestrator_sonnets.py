"""The step of a pass that starts the Claude Sonnet senior of a lane that is due.

`script/orchestrator_pass.py` imports this module in `Round.sonnets` and calls `sonnets`; it is not
a command. The launcher's proof (`refuse_sonnet_start` with `script/sonnet_fallback.py`) stays the
only judge of a start: every test here only withholds one.

THE SONNET SENIORS. With no slot, start of the day or credit left, the step reads nothing. Else it
reads the draft pull requests of both organizations with the query of `script/stale_lanes`, in
pages, until there is no next one. A failed, malformed or too long answer, and a failed read of the
trust, is noted as `github-failed <message>`; nothing starts, the memory stays and the pass goes
on. It keeps a draft that is not from a fork, whose author is trusted and whose comments carry a
trusted `STOP sonnet-fallback`, and drops the entry in `sonnets` of `pass.json` of every other pull
request. A kept one labelled `needs-architect` or `needs-bench` is skipped, and its entry stays.

A lane is due when `stop_refusal` of the launcher's proof gives no reason: on the STOP itself, after
an answered plan or final review, and after its junior's end. The `sonnet` route of
`script/stale_lanes` is not used, since an edit of the body after a review hides a lane from it.

The pass works only on a lane of this host. Its worktree is, by the first that gives one, the
worktree of the pull request's branch, found by `git worktree list` in at most `CLONES` of the
directories that session states of its repository name, newest first, whose `origin` names that
repository; else the `worktree` of the newest session state of a lane role or a junior that names
the pull request. A dry run runs these `git` commands too, since they only read. With neither a
state nor a worktree the lane is `sonnet-elsewhere`; a lane that something else on this host moves
is left.

An event is the STOP, the answering review or the junior's end, with ` ruled <time>` added when a
trusted author's comment or review later than the STOP rules on an ask, by the test of
`stop_refusal`; `<time>` is that of the newest. So a ruling is a new event. The entry of a lane
holds `event`, `since`, the time it was first seen, and `at`, the time of the last outcome. A new
event starts at once; the same one rests `HAND_OFF_MINUTES` after each try (`sonnet-rests`).

The owner line must be `none`, or name a junior of a known state that ended, whose end the returns
marked `done`, that nobody took and that nothing moves. The pass then releases the lane: it first
asks the launcher's proof about the body as it would read with `none`, so that a lane which would
be refused does not lose its owner, writes `written` into that record, and sets the line to `none`
(`sonnet-released`). It drops the entry, so that the next pass starts the senior.

A start needs two admissions of the passes' own owner under `per_owner`, so that one stays for the
sweep (`sonnet-owner-cap`), and the checkout that `run_root` gives. After those, `at` is set. It is
held, as `sonnet-held`, with no worktree, or when `SONNET_RUNS` runs of the model that Claude Code
started since `since` did not move the lane; a run that ended `launcher error` (the usage limit)
does not count. A dry run prints `would start sonnet <pull request>`, `would release <pull
request>` and `skip sonnet <pull request> <reason>`. Else the pass writes
`pass-briefs/sonnet--<owner>--<repo>--<N>.md` and runs `start --agent senior-engineer --parent none
--model claude-code/claude-sonnet-5.6 --detach --pull-request` with the launcher of the checkout
that `run_root` gives, in the lane's worktree, and prints `sonnet <session> <pull request>`. The
brief's first line names the review and its URL; or is the junior waiter's output; or says that the
lane is taken over after the STOP, with the `Plan send-back` lines of trusted authors. No other text
of GitHub goes into a brief. A queued or timed out start ends the pass's starts; a refused one is
counted `sonnet-failed (<pull request> <message>)`, and the next lane is tried.

BUGS. A junior's end over `RETURN_HOURS` old is left to the sweep. A lane that names a dead Sonnet
senior waits for the sweep. A lane with no state on this host is started by no pass here. A lane
whose senior was started with `--issue`, in a repository of which no session state on this host
names a directory, is counted `sonnet-elsewhere`. With a `per_owner` of 1 this step starts nothing.
A running Sonnet senior counts against `per_owner` as a run with the owner `none`, so with a
`per_owner` of 2 no pass starts a watch run until it ends. The credit word of the fleet's provider
holds a Sonnet start too, although it runs on Claude. A lasting refusal is tried again every hour
and reaches only `pass.log` until nifeos/agent_workflow#526.

Name: provisional, minted 2026-12-23 (UTC) by lane/388-pass-sonnet-senior: this module, `sonnets`,
`SONNET_RUNS`, `PAGES`, `CLONES`, `pass-briefs/sonnet--<owner>--<repo>--<N>.md`, the key `sonnets`
of `pass.json` and the words `sonnet`, `sonnet-rests`, `sonnet-held`, `sonnet-elsewhere`,
`sonnet-owner-cap`, `sonnet-released`, `sonnet-ledger-unread`, `sonnet-queued`, `sonnet-failed` and
`sonnet-timeout`.
"""

import datetime
import json
import os
import re

# the runs that Claude Code started on one event after which a pass holds the lane
SONNET_RUNS = 2
# the pages of the board that one pass reads at most
PAGES = 10
# the clones of a repository that one lane asks for the worktree of its branch
CLONES = 5

BOARD = 'is:pr is:open is:public draft:true archived:false org:nifeos org:partsfoundry'
WAITS_ON_A_PERSON = ('needs-architect', 'needs-bench')
ORIGIN = (r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)'
          r'{}(?:\.git)?/?')


def pull_request_of(node):
    return f"{node['repository']['nameWithOwner']}#{node['number']}"


def read_board(round_, passing, stale):
    """The nodes of every page of the board; `passing.ReadFailed` otherwise."""
    nodes, after = [], None
    for _ in range(PAGES):
        def page():
            args = ['api', 'graphql', '-f', 'query=' + stale.SEARCH_QUERY, '-f', 'q=' + BOARD]
            if after is not None:
                args += ['-f', 'after=' + after]
            answer = json.loads(round_.gh_read(*args))
            if answer.get('errors'):
                raise ValueError('the search answered with errors')
            search = answer['data']['search']
            found, info = search['nodes'], search['pageInfo']
            more, cursor = info['hasNextPage'], info['endCursor']
            if not isinstance(found, list) or not isinstance(more, bool) \
                    or (more and not isinstance(cursor, str)):
                raise ValueError('the search answer is malformed')
            return found, more, cursor

        found, more, after = round_.read(page)
        nodes += found
        if not more:
            return nodes
    raise passing.ReadFailed(f'the board is over {PAGES} pages')


def keep(nodes, fallback, stale):
    """The lanes of `nodes` that carry a trusted STOP, by pull request in lower case."""
    stopped = [node for node in nodes
               if node['isDraft'] is True and node['isCrossRepository'] is False
               and any(fallback.stops(comment['body'] or '')
                       for comment in node['comments']['nodes'])]
    kept = {}
    for node in stopped:
        # a shape that the later steps read is refused here, inside the read
        if not all(isinstance(text, str) for text in (
                node['body'], node['headRefName'], node['repository']['nameWithOwner'],
                *(label['name'] for label in node['labels']['nodes']))):
            raise ValueError('the search answer is malformed')
        if (stale.wait_author_trusted(node['author'])
                and fallback.newest_stop(node, stale.wait_author_trusted) is not None):
            kept[pull_request_of(node).lower()] = node
    return kept


class Step:
    """What one call of `sonnets` holds."""

    def __init__(self, round_, passing, fallback, stale):
        self.round, self.passing = round_, passing
        self.junior, self.fallback, self.stale = round_.junior, fallback, stale
        self.states = self.ids = self.records = None

    def moved(self, found):
        round_ = self.round
        return self.passing.lane_runs(self.junior, round_.module, round_.module.snapshot(), found,
                                      self.states, self.ids, self.records)

    def git(self, directory, *words):
        """The output of `git -C <directory> <words>`, or None."""
        self.round.allow_interrupt()
        code, out, _err, timed_out = self.round.command(
            ['git', '-C', directory, *words], self.passing.START_SECONDS,
            self.passing.STOP_SECONDS)
        return None if timed_out or code != 0 else out

    def of_repository(self, directory, repository):
        url = self.git(directory, 'remote', 'get-url', 'origin')
        return url is not None and re.fullmatch(
            ORIGIN.format(re.escape(repository)), url.strip().lower()) is not None

    def branch_worktree(self, repository, branch):
        """The worktree of `branch` in a clone of `repository`, which is in lower case, or None."""
        def named(state):
            return (str(state.get('repository')).lower() == repository
                    or any(str(state.get(key)).lower().startswith(repository + '#')
                           for key in ('pull_request', 'issue')))

        newest = sorted((state for state in self.states if named(state)),
                        key=lambda state: str(state.get('started') or ''), reverse=True)
        directories = dict.fromkeys(state.get('worktree') for state in newest
                                    if isinstance(state.get('worktree'), str))
        clones = 0
        for directory in directories:
            if clones >= CLONES:
                break
            if not os.path.isdir(directory) or not self.of_repository(directory, repository):
                continue
            clones += 1
            listed = self.git(directory, 'worktree', 'list', '--porcelain') or ''
            for block in listed.split('\n\n'):
                lines = block.split('\n')
                if f'branch refs/heads/{branch}' not in lines:
                    continue
                path = lines[0].removeprefix('worktree ')
                if os.path.isdir(path) and self.of_repository(path, repository):
                    return path
        return None

    def event(self, node):
        """`(event, what)` of a lane that is due: `what` is what its brief is made of."""
        stale = self.stale
        stop = self.fallback.newest_stop(node, stale.wait_author_trusted)
        later = [event for event in stale.timed_events(node) if (event[0] or '') > stop]
        ruled = [time for time, text, author in later
                 if stale.wait_author_trusted(author)
                 and any(line.startswith('Ruling:') or self.fallback.RULING_HEADING.match(line)
                         for line in self.fallback.lines(text))]
        ruled = f' ruled {max(ruled)}' if ruled else ''
        line, _answered = stale.waiting_state(later, '')
        if line is None:
            return f'stop {stop}{ruled}', ('stop', None)
        word = stale.review_wait(line)
        if word is None:
            session = self.fallback.JUNIOR_WAIT.fullmatch(line)[1]
            state = self.junior.read_state(self.junior.session_path(session, '.json')) or {}
            return f"junior {session} {state.get('ended')}{ruled}", ('junior', session)
        reviews = [(one.get(time) or '', one.get('url'))
                   for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt'))
                   for one in node[field]['nodes']
                   if stale.opens_review(one.get('body') or '')
                   and stale.review_author_trusted(one.get('author'))]
        url = max(reviews, key=lambda review: review[0])[1]
        return f'{word} {url}{ruled}', ('review', f'{word} {url}')

    def brief(self, node, what):
        """The brief of the senior, or None when the junior's waiter gives none."""
        kind, detail = what
        pull_request = pull_request_of(node)
        if kind == 'junior':
            spelled = next((state.get('pull_request') for state in self.states
                            if state.get('session') == detail), None) or pull_request
            return self.round.waited(detail, spelled,
                                     [label['name'] for label in node['labels']['nodes']])
        if kind == 'review':
            lines = [f'{detail} {pull_request}']
        else:
            repository, number = node['repository']['nameWithOwner'], node['number']
            form = (r'Plan send-back [0-9]+: https://github\.com/'
                    rf'{re.escape(repository)}/pull/{number}#\S+')
            lines = [f'The event is STOP sonnet-fallback on {pull_request}: its plan was sent back '
                     'twice, and you take the lane over.']
            lines += [line for comment in node['comments']['nodes']
                      if self.stale.wait_author_trusted(comment['author'])
                      for line in self.fallback.lines(comment['body'] or '')
                      if re.fullmatch(form, line)]
        return '\n'.join(lines) + '\n\n' + self.passing.RETURN_MAY_ARM + '\n'

    def release(self, pull_request, found, entry):
        """Set the owner line of a lane that names its ended junior `found` to `none`, when the
        launcher's proof would then start its senior."""
        round_, junior, stale = self.round, self.junior, self.stale
        security = junior.load_beside('senior_model', junior.SENIOR_MODEL_PATH).security_refusal

        def proof():
            node = self.fallback.read(pull_request, round_.gh_read)
            named = junior.OWNER_LINE.search(node['body'])
            if named is None:
                return 'its body has no lane line'
            node['body'] = self.passing.reowned(node['body'], named, 'none', round_.minute())
            return self.fallback.refusal(node, pull_request, stale, stale.wait_author_trusted,
                                         security, junior.junior_state)

        try:
            reason = round_.read(proof)
            if reason is None:
                if round_.dry:
                    print(f'would release {pull_request}')
                    return
                self.passing.return_entry(round_.memory, found)['written'] = round_.minute()
                round_.save()
                if round_.set_owner(found, 'none') == 'set':
                    round_.notes.append(f'sonnet-released {pull_request}')
                    del round_.memory['sonnets'][pull_request.lower()]
                return
            word = 'sonnet-held'
        except self.passing.ReadFailed as err:
            word, reason = 'sonnet-failed', str(err)
        entry['at'] = self.passing.stamp(round_.clock())
        round_.save()
        round_.count(word, f'{pull_request} {reason}')


def sonnets(round_, passing, free, limit, allowed):
    """Start the Sonnet seniors that are due: `(free, allowed, stop)`, where `stop` ends the pass's
    new starts. `allowed` is only tested: a Claude run says nothing about the fleet's provider."""
    if not round_.room(free, limit, allowed):
        return free, allowed, False
    junior = round_.junior
    fallback = junior.load_sonnet_fallback()
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    triage = junior.load_repo_script('triage')
    stale.load_review_trust = lambda: (triage, triage.trust.load_review_trust(
        triage.config.load(), run=round_.gh_read))
    try:
        nodes = read_board(round_, passing, stale)
        kept = round_.read(keep, nodes, fallback, stale)
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return free, allowed, False
    memory = round_.memory['sonnets'] = {
        name: entry for name, entry in round_.memory['sonnets'].items() if name in kept}
    step = Step(round_, passing, fallback, stale)
    rest = datetime.timedelta(minutes=passing.HAND_OFF_MINUTES)
    # from before the first start of this step, since each start adds such a row
    unowned = sum(1 for row in round_.module.snapshot()['rows']
                  if row.get('owner') == 'none' and round_.module.is_alive(row.get('pid')))
    number = 0

    def skip(pull_request, reason):
        if round_.dry:
            print(f'skip sonnet {pull_request} {reason}')

    for key, node in kept.items():
        if not round_.room(free, limit, allowed):
            break
        pull_request = pull_request_of(node)
        labels = [label['name'] for label in node['labels']['nodes']]
        if any(label in labels for label in WAITS_ON_A_PERSON):
            continue
        reason = fallback.stop_refusal(node, stale, stale.wait_author_trusted, junior.junior_state)
        if reason is not None:
            skip(pull_request, reason)
            continue
        if step.states is None:
            try:
                step.states = passing.session_states(junior)
                step.ids, step.records = passing.ledger_agents(junior)
            except junior.Failure:
                round_.count('sonnet-ledger-unread')
                return free, allowed, True
        known = [state for state in step.states
                 if state.get('agent') in (*junior.LANE_ROLES, junior.AGENT)
                 and str(state.get('pull_request')).lower() == key]
        worktree = step.branch_worktree(key.partition('#')[0], node['headRefName'])
        if worktree is None:
            worktree = next((state['worktree'] for state in sorted(
                known, key=lambda state: str(state.get('started') or ''), reverse=True)
                if isinstance(state.get('worktree'), str)
                and os.path.isdir(state['worktree'])), None)
        if not known and worktree is None:
            round_.count('sonnet-elsewhere', pull_request)
            continue
        if step.moved({'session': '', 'pull_request': pull_request, 'worktree': worktree or ''}):
            continue

        event, what = step.event(node)
        entry = memory.get(key)
        new = entry is None or entry['event'] != event
        if new:
            now = passing.stamp(round_.clock())
            entry = memory[key] = {'event': event, 'since': now, 'at': now}
        elif round_.clock() - passing.parse_time(entry['at']) < rest:
            round_.count('sonnet-rests', pull_request)
            continue

        owner = stale.parse_owner(node['body'])
        if owner != 'none':
            found = next((state for state in known
                          if state.get('agent') == junior.AGENT and state.get('owner') == owner
                          and state.get('status') == 'ended'
                          and (record := passing.return_entry(round_.memory, state)) is not None
                          and record['step'] == 'done' and 'taken' not in record
                          and not step.moved(state)), None)
            if found is not None:
                step.release(pull_request, found, entry)
                continue
            if new:
                del memory[key]
            skip(pull_request, f'its owner line names {owner or "nobody"}')
            continue

        # one admission of the passes' own owner stays for the next sweep
        if round_.policy['per_owner'] - unowned - number < 2:
            round_.count('sonnet-owner-cap')
            if new:
                del memory[key]
            break
        root = None
        if not round_.dry:
            root = round_.run_root()
            if root is None:
                if new:
                    del memory[key]
                return free, allowed, True
        entry['at'] = passing.stamp(round_.clock())
        round_.save()
        if worktree is None:
            round_.count('sonnet-held', f'{pull_request} no worktree')
            continue
        since = passing.parse_time(entry['since'])
        runs = sum(1 for state in known
                   if state.get('model') == junior.CLAUDE_SONNET
                   and state.get('exit') != 'launcher error'
                   and (started := passing.parse_time(state.get('started'))) is not None
                   and started >= since)
        if runs >= SONNET_RUNS:
            round_.count('sonnet-held', f'{pull_request} {SONNET_RUNS} runs did not move it')
            continue
        if round_.dry:
            round_.count_start()
            round_.say(f'sonnet {pull_request}')
        else:
            text = step.brief(node, what)
            if text is None:
                round_.count('sonnet-failed', f'{pull_request} no waiter output')
                continue
            name = 'sonnet--' + pull_request.replace('/', '--').replace('#', '--') + '.md'
            brief = round_.write_brief(name, text)
            said = round_.begin(['start', worktree, brief, '--agent', 'senior-engineer',
                                 '--parent', 'none', '--model', junior.CLAUDE_SONNET, '--detach',
                                 '--pull-request', pull_request], round_.count_start(), 'sonnet',
                                pull_request, root)
            if said == 'failed':
                continue
            if said != 'started':
                return free, allowed, True
        number += 1
        free -= 1
    return free, allowed, False
