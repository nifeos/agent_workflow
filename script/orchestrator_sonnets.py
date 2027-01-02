"""The step of a pass that starts the Claude senior of a lane that is due.

`script/orchestrator_pass.py` imports this module in `Round.sonnets` and calls `sonnets`; it is not
a command. The launcher's proof (`refuse_sonnet_start` with `script/sonnet_fallback.py`; the
left-over `refuse_opus_start` with `script/security_senior.py` goes with nifeos/agent_workflow#867)
stays the only judge of a start: every test here only withholds one.

THE SONNET SENIORS. With no slot, start of the day or credit left, the step reads nothing. Else it
reads the open pull requests of both organizations once per pass with the `OPEN_BOARD` REST search
(`board_rest_search`), until a page holds fewer than 100 items. It then reads the rest of each pull
request's fields with two GraphQL queries over repository and pull-request aliases: an App query
(`board_app_query`) for every field of `script/stale_lanes`'s node except
`closingIssuesReferences`, and a login query (`board_login_query`) for
`closingIssuesReferences(first: 20)` alone. `createdAt` comes from the REST item's `created_at` and
`lastEditedAt` from its `updated_at`. This is the shared board of the idle step
(`script/orchestrator_idle.py`). A failed, malformed or too long answer, and a failed read of the
trust, is noted as `github-failed <message>`; nothing starts, the memory stays and the pass goes
on. It keeps a draft that is not from a fork, whose author is trusted and whose
comments carry a trusted `STOP sonnet-fallback`, and drops the entry in `sonnets`
of `pass.json` of every other pull request. A kept one labelled `needs-bench` is always skipped,
and one labelled `needs-architect` is skipped unless a labeler put that on after the trusted ruling
of the newest trusted `Ask:`; a skipped one's entry stays.

A lane whose newest run of a lane role or a junior printed no event, and was not the first of its
lane to end so (`silent_twice` of `script/orchestrator_pass.py`), is not taken: it is counted
`sonnet-held` (`opus-held` for an Opus lane), and only a person clears that hold.

A lane is due when `stop_refusal` of the launcher's proof gives no reason: on the STOP itself, after
an answered plan or final review, after its junior's end and after the end of a named wait. The
`sonnet` route of `script/stale_lanes` is not used, since an edit of the body after a review hides a
lane from it.

The pass works only on a lane of this host. Its worktree is, by the first that gives one, the
worktree of the pull request's branch, found by `git worktree list` in at most `CLONES` of the
directories that session states of its repository name, newest first, whose `origin` names that
repository; else a clean worktree on no branch whose commit is one of the branch's own, found by
`git rev-list` over the worktrees of those clones, which the pass puts back on the branch with one
`git switch` just before the start and notes `put-back <pull request>` (a dry run prints `would
put back <pull request>`); else the `worktree` of the newest session state of a lane role or a
junior that names the pull request, or, when its first existing directory is on no branch, the
lane is `left`: it is counted held and posts no ask, whatever it holds. A dry run runs these `git`
commands too, since they only read. With neither a state nor a worktree the lane is
`sonnet-elsewhere`; a lane that something else on this host moves is left.

An event is the STOP, the answering review or the junior's end, with ` ruled <time>` added when a
trusted author's comment or review later than the STOP rules on an ask, by the test of
`stop_refusal`; `<time>` is that of the newest. So a ruling is a new event. The event of the end of
a named wait is `wait `, the items with one space between two, one space and the time at which the
newest ended, then the ruling as above. A ruling wait's `what` kind is `ruling`, its detail
`(watched, held)`, and its brief says the ruling landed and names any body item that ended. The
entry of a lane
holds `event`, `since`, the time it was first seen, and `at`, the time of the last outcome. A new
event starts at once; the same one rests `HAND_OFF_MINUTES` after each try (`sonnet-rests`).

The owner line must be `none`, or name a junior of a known state that ended, whose end the returns
marked `done`, that nobody took and that nothing moves. The pass then releases the lane: it first
asks the launcher's proof about the body as it would read with `none`, so that a lane which would
be refused does not lose its owner, writes `written` into that record, and sets the line to `none`
(`sonnet-released`). It drops an entry that this pass made and keeps an older one of the same
event, so that the next pass can start the senior and the runs that followed the event still count.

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
lane is taken over after the STOP, with the `Plan send-back` lines of trusted authors; or, for the
end of a named wait, says that the items have merged or closed, to take the blocker lines that name
only them out of the body, and to go on with the lane. No other text of GitHub goes into a brief,
save the names of those items. A queued or timed out start ends the pass's starts; a refused one is
counted `sonnet-failed (<pull request> <message>)`, and the next lane is tried. The step tries
the lanes that it keeps highest level first (`Round.ordered_by_level` with `Round.pull_rank`), and
keeps the board order within one level; it reads no second board for the level.

THE ASKS. When only a person or another agent can clear what stops the start of a Claude Sonnet
senior, the pass asks on the pull request (`script/orchestrator_asks.py`, which says what is
published and its bounds): on a lane held as `sonnet-held` with no worktree, after `SONNET_RUNS`
runs, or by a release that the proof refuses for a list longer than one read
shows; on a start counted `sonnet-failed` whose message names a list longer than one read shows;
and on the `START_TRIES`th other refused start of one event,
which the entry counts in `failed`. A refusal that says a senior already runs or waits, or that the
host is full, counts nothing. The entry keeps the cause that was asked about as `asked`. A dry run
prints `would ask <pull request> <cause>`. The Opus lane's ask text, its causes and its `opus`
words stay with the left-over Opus senior for nifeos/agent_workflow#867.

AN ITEM OF A WAIT. `read_board` puts a reader of items on each node, which reads an item once in a
pass (`Round.item_end`). A ruling wait reads one item's comments once in a pass through the same
reader. An item that cannot be read leaves its lane not due, and the pass counts
`claude-wait-unread <pull request>` once for each such lane. It does not hold ordinary work. The
reader serves the list of `script/orchestrator_unstarted.py` too, at any `claude_seniors`, where a
lane whose items ended is listed as `it waits for a Claude Sonnet senior`.

THE OPUS SENIORS. `classes` and `security` are None at any `claude_seniors`, so `opus_lane` is
false and a lane with the STOP is a `sonnet` lane whatever its class. The Opus functions and the
`opus` path of `Step` stay with the Opus senior for nifeos/agent_workflow#867, and no pass reaches
them now.

A REFUSAL BY THE SUBSCRIPTION. Over a `claude_seniors` of 0, while a run of a Claude senior on
this host ended `launcher error` less than `HAND_OFF_MINUTES` ago, whatever its message, the step
starts and releases nothing, counts `claude-rests` with the reason, and the pass goes on. After
that, while such a failure is still the newest end of a Claude senior on this host, a pass makes
one Sonnet start and no second. Both are read from the session states, so a lost `pass.json` does
not forget them.

WHILE A CLAUDE CODE LOGIN HOLD STANDS. While the hold that `script/claude_login.py` records stands,
the step starts and releases nothing, before it reads the board, and counts `claude-rests` with
`Claude Code login is held`. The pass notes the hold and probes it ("THE CLAUDE LOGIN" of
`script/orchestrator_pass.py`).

BUGS. The board's `lastEditedAt` is the REST search item's `updated_at`, which any comment or label
moves, while the GraphQL `lastEditedAt` is the body's last edit; a comment without a body edit can
read as a newer edit of the body. The REST search returns at most 1000 results, and the App query
costs no login GraphQL point unless it is refused, when `gh_reads` runs it again with the login.
A junior's end over `RETURN_HOURS` old is left to the sweep. A lane that names a dead Sonnet
senior waits for the sweep. A lane with no state on this host is started by no pass here. A lane
whose senior was started with `--issue`, in a repository of which no session state on this host
names a directory, is counted `sonnet-elsewhere`. With a `per_owner` of 1 this step starts nothing.
A running Sonnet senior counts against `per_owner` as a run with the owner `none`, so with a
`per_owner` of 2 no pass starts a watch run until it ends. The credit word of the fleet's provider
holds a Sonnet start too, although it runs on Claude. After an ask was ruled
and its cause still holds, the lane is tried again every hour and only `pass.log` says so. A host
on which Claude Code starts
no senior at all asks nothing: `claude-rests` in `pass.log` says it. One that is logged out writes
the Claude Code login hold (`script/claude_login.py`), which the step counts as `claude-rests` with
`Claude Code login is held` while it stands, and which the pass notes and probes each pass. A wait
that only the body states is not
seen as answered once the body is edited after the review. The remaining bugs about an Opus lane
or an Opus senior go with nifeos/agent_workflow#867. A wait that ends while the board is not read, because no slot, no
start or no credit is left, is seen only by a later pass. A branch whose commits another branch
also has is not put back. The own commits are as new as the clone's last fetch. A lane whose
worktree could not be put back holds ordinary Claude work while it is due. A dry run says `would
put back` also where the switch would refuse. A worktree in the middle of a bisect is put back
too, since git only warns. The behavior in a paused rebase was not tested.

Name: provisional, minted 2026-12-23 (UTC) by lane/388-pass-sonnet-senior: this module, `sonnets`,
`SONNET_RUNS`, `PAGES`, `CLONES`, `pass-briefs/sonnet--<owner>--<repo>--<N>.md`, the key `sonnets`
of `pass.json` and the words `sonnet`, `sonnet-rests`, `sonnet-held`, `sonnet-elsewhere`,
`sonnet-owner-cap`, `sonnet-released`, `sonnet-ledger-unread`, `sonnet-queued`, `sonnet-failed` and
`sonnet-timeout`. Provisional, minted 2026-12-23 (UTC) in nifeos/agent_workflow#495:
`SECURITY_LABEL`, `opus_lane`, `opus_refusal`, `Step.refused`, `Step.probing`,
`pass-briefs/opus--<owner>--<repo>--<N>.md` and the words `opus`, `opus-rests`, `opus-held`,
`opus-elsewhere`, `opus-owner-cap`, `opus-released`, `opus-queued`, `opus-failed`, `opus-timeout`,
`opus-bound` and `claude-rests`. Provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#526:
`START_TRIES`, `Step.ask`, `Step.asks`, `start_refusal` and the keys `failed` and
`asked` of an entry. Provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544:
`board_item_end`, the word `claude-wait-unread` and the event `wait <items> <time>`. `OPEN_BOARD`:
provisional, minted 2026-12-28 (UTC) in nifeos/agent_workflow#689. Provisional, minted 2026-12-28
(UTC) in nifeos/agent_workflow#820: `SCRATCH`, `Step.clones`, `Step.loose_worktree`,
`Step.switch_words`, `Step.put_back`, `Step.on_no_branch`, `Step.lane_worktree`, `Step.settle`,
and the notes `put-back <pull request>` and `would put back <pull request>`. `Step.review_url`:
provisional, minted 2026-12-29 (UTC) by lane/950-idle-draft. `board_rest_search`,
`board_app_query` and `board_login_query` are provisional, minted 2026-12-31 (UTC) by
lane/1115-seat-check-reads in nifeos/agent_workflow#1115.
"""

import datetime
import functools
import json
import os
import re

# the runs that Claude Code started on one event after which a pass holds the lane
SONNET_RUNS = 2
# the refused starts on one event after which a pass asks
START_TRIES = 3
# the pages of the board that one pass reads at most
PAGES = 10
# the clones of a repository that one lane asks for the worktree of its branch
CLONES = 5
# the label that makes a draft an Opus lane
SECURITY_LABEL = 'security'
# the folder of the scratch root that holds a reviewer's worktrees
SCRATCH = 'pr-review'

BOARD = 'is:pr is:open is:public draft:true archived:false org:nifeos org:partsfoundry'
OPEN_BOARD = 'is:pr is:open is:public archived:false org:nifeos org:partsfoundry'


def pull_request_of(node):
    return f"{node['repository']['nameWithOwner']}#{node['number']}"


def board_item_end(round_, passing, pull_request, item, wait_trusted, ruling=False):
    """`Round.item_end` for the node of `pull_request` on the board, or with `ruling` the newest
    trusted ruling on `item`. An item that cannot be read gives None, so that the lane is not due,
    and the lane is counted once in a pass."""
    try:
        return round_.item_end(item, wait_trusted, ruling)
    except passing.ReadFailed:
        if ('claude-wait-unread', pull_request) not in round_.tally:
            round_.count('claude-wait-unread', pull_request)
        return None


BOARD_APP_FIELDS = (
    'number isDraft isCrossRepository createdAt lastEditedAt body author{__typename login} '
    'repository{nameWithOwner} headRefName mergeStateStatus autoMergeRequest{enabledAt} '
    'mergeQueueEntry{state} labels(first:20){nodes{name}} '
    'comments(last:100){nodes{body createdAt url author{__typename login} lastEditedAt '
    'editor{__typename login}}} '
    'reviews(last:100){nodes{body submittedAt url author{__typename login} lastEditedAt '
    'editor{__typename login}}} '
    'timelineItems(last:100,itemTypes:[LABELED_EVENT]){nodes{... on LabeledEvent{createdAt '
    'actor{__typename login} label{name}}}} '
    'commits(last:1){nodes{commit{oid committedDate statusCheckRollup{contexts(first:1){'
    'checkRunCountsByState{state count} statusContextCountsByState{state count}}}}}}')


def _board_repo_name(item):
    repo = item.get('repository')
    if isinstance(repo, dict):
        for key in ('full_name', 'nameWithOwner'):
            if isinstance(repo.get(key), str):
                return repo[key]
    url = item.get('repository_url')
    if isinstance(url, str):
        marker = '/repos/'
        at = url.rfind(marker)
        if at >= 0:
            rest = url[at + len(marker):].strip('/')
            if rest.count('/') == 1:
                return rest
    return None


def board_rest_search(board, run):
    """The REST search items of the board `board`, following pages of 100; `ValueError` when an
    answer is malformed or reports more than GitHub search returns."""
    items, total, page = [], None, 1
    while True:
        out = run('api', '-X', 'GET', 'search/issues', '-f', f'q={board}',
                  '-f', 'per_page=100', '-f', f'page={page}')
        try:
            answer = json.loads(out)
        except ValueError:
            raise ValueError('the search answer is malformed')
        if not isinstance(answer, dict):
            raise ValueError('the search answer is malformed')
        count, found = answer.get('total_count'), answer.get('items')
        if type(count) is not int or count < 0 or not isinstance(found, list):
            raise ValueError('the search answer is malformed')
        if total is None:
            total = count
        elif count != total:
            raise ValueError('the search answer is malformed')
        if total > 1000:
            raise ValueError(f'the search reports {total} results, over 1000')
        for item in found:
            if not isinstance(item, dict):
                raise ValueError('the search answer is malformed')
            items.append(item)
        if len(found) < 100:
            return items
        page += 1


def _board_aliases(by_repo):
    aliases = []
    for index, repo in enumerate(sorted(by_repo)):
        owner, _, name = repo.partition('/')
        pulls = ' '.join(
            f'p{int(number)}:pullRequest(number: {int(number)}) {{ %s }}'
            for number in by_repo[repo])
        aliases.append(
            f'r{index}:repository(owner: "{owner}", name: "{name}") {{ {pulls} }}')
    return aliases


def board_app_query(by_repo):
    """One App GraphQL query of the board fields of a mapping of repository to numbers, each
    repository an alias `r<k>` and each pull request `p<N>`."""
    aliases = []
    for index, repo in enumerate(sorted(by_repo)):
        owner, _, name = repo.partition('/')
        pulls = ' '.join(
            f'p{int(number)}:pullRequest(number:{int(number)}) {{ {BOARD_APP_FIELDS} }}'
            for number in by_repo[repo])
        aliases.append(
            f'r{index}:repository(owner: "{owner}", name: "{name}") {{ {pulls} }}')
    return 'query { ' + ' '.join(aliases) + ' }'


def board_login_query(by_repo):
    """One login GraphQL query of the closing issues of a mapping of repository to numbers, each
    repository an alias `r<k>` and each pull request `p<N>`."""
    aliases = []
    for index, repo in enumerate(sorted(by_repo)):
        owner, _, name = repo.partition('/')
        pulls = ' '.join(
            f'p{int(number)}:pullRequest(number:{int(number)}) {{ '
            'closingIssuesReferences(first: 20) { nodes { number repository { nameWithOwner } } } }'
            for number in by_repo[repo])
        aliases.append(
            f'r{index}:repository(owner: "{owner}", name: "{name}") {{ {pulls} }}')
    return 'query { ' + ' '.join(aliases) + ' }'


def _board_answer(out, by_repo):
    try:
        answer = json.loads(out)
    except ValueError:
        raise ValueError('the board answer is malformed')
    if not isinstance(answer, dict) or answer.get('errors'):
        raise ValueError('the board answer is malformed')
    data = answer.get('data')
    if not isinstance(data, dict):
        raise ValueError('the board answer is malformed')
    found = {}
    for index, repo in enumerate(sorted(by_repo)):
        repository = data.get(f'r{index}')
        if not isinstance(repository, dict):
            raise ValueError('the board answer is malformed')
        for number in by_repo[repo]:
            node = repository.get(f'p{int(number)}')
            if not isinstance(node, dict):
                raise ValueError('the board answer is malformed')
            found[f'{repo}#{int(number)}'] = node
    return found


def read_board(round_, passing, stale, board=OPEN_BOARD):
    """The nodes of every page of the board `board`; `passing.ReadFailed` otherwise. A successful
    read of `OPEN_BOARD` is kept on `round_` for the rest of the pass."""
    if board == OPEN_BOARD and getattr(round_, 'open_board_nodes', None) is not None:
        return round_.open_board_nodes
    items = round_.read(board_rest_search, board, round_.gh_read)
    by_repo, order = {}, []
    for item in items:
        number = item.get('number')
        repo = _board_repo_name(item)
        if type(number) is not int or not isinstance(repo, str):
            raise passing.ReadFailed('the board answer is malformed')
        by_repo.setdefault(repo, [])
        if number not in by_repo[repo]:
            by_repo[repo].append(number)
        order.append((repo, number, item))
    app = {}
    login = {}
    if by_repo:
        app = round_.read(lambda: _board_answer(
            round_.gh_read('api', 'graphql', '-f', 'query=' + board_app_query(by_repo)),
            by_repo))
        login = round_.read(lambda: _board_answer(
            round_.gh_read('api', 'graphql', '-f', 'query=' + board_login_query(by_repo)),
            by_repo))
    nodes = []
    for repo, number, item in order:
        key = f'{repo}#{number}'
        node = dict(app[key])
        closing = login[key].get('closingIssuesReferences')
        if not isinstance(closing, dict):
            raise passing.ReadFailed('the board answer is malformed')
        node['closingIssuesReferences'] = closing
        node['createdAt'] = item.get('created_at')
        node['lastEditedAt'] = item.get('updated_at')
        node['pull_request'] = pull_request_of(node)
        node['item_end'] = functools.partial(board_item_end, round_, passing,
                                             node['pull_request'])
        nodes.append(node)
    if board == OPEN_BOARD:
        round_.open_board_nodes = nodes
    return nodes


def opus_lane(node, fallback, classes):
    """Whether `node` is an Opus lane, its author aside: never when `classes` is None, as at a
    bound of 0."""
    if classes is None:
        return False
    return (any(label['name'] == SECURITY_LABEL for label in node['labels']['nodes'])
            or classes.class_line(list(fallback.lines(node['body']))) == 'yes')


def keep(nodes, fallback, stale, classes):
    """The lanes of `nodes` that a Claude senior may be due on, as `(kind, node)` by pull request
    in lower case: the Opus lanes, and those that carry a trusted STOP."""
    kept = {}
    for node in nodes:
        if node['isDraft'] is not True or node['isCrossRepository'] is not False:
            continue
        stopped = any(fallback.stops(comment['body'] or '')
                      for comment in node['comments']['nodes'])
        if not stopped and classes is None:
            continue
        # a shape that the later steps read is refused here, inside the read
        if not all(isinstance(text, str) for text in (
                node['body'], node['headRefName'], node['repository']['nameWithOwner'],
                *(label['name'] for label in node['labels']['nodes']))):
            raise ValueError('the search answer is malformed')
        opus = opus_lane(node, fallback, classes)
        if not (opus or stopped) or not stale.wait_author_trusted(node['author']):
            continue
        if opus:
            kept[pull_request_of(node).lower()] = ('opus', node)
        elif fallback.newest_stop(node, stale.wait_author_trusted) is not None:
            kept[pull_request_of(node).lower()] = ('sonnet', node)
    return kept


def opus_refusal(node, fallback, stale, running):
    """One line that says why the Opus lane `node` is not due, or None."""
    body_time = node.get('lastEditedAt') or node['createdAt']
    reason = fallback.event_refusal(node, stale, stale.wait_author_trusted, running,
                                    body=node['body'], body_time=body_time)
    if reason is not None:
        return reason
    line, _answered = stale.waiting_state(stale.timed_events(node), node['body'], body_time)
    return 'no answered review, ended junior or ended wait' if line is None else None


def start_refusal(round_, kind, pull_request):
    """The message of the launcher in the `<kind>-failed` word of this pass for `pull_request`,
    or ''."""
    prefix = pull_request + ' '
    return next((detail.removeprefix(prefix) for word, detail in round_.tally
                 if word == f'{kind}-failed' and detail.startswith(prefix)), '')


class Step:
    """What one call of `sonnets` holds."""

    def __init__(self, round_, passing, fallback, stale, classes, security, asks):
        # `orchestrator_asks`; `round_.asks_posted` counts the asks of the pass
        self.asks = asks
        self.round, self.passing = round_, passing
        self.junior, self.fallback, self.stale = round_.junior, fallback, stale
        # `senior_model` and `security_senior`, or None at a bound of 0
        self.classes, self.security = classes, security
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
        return url is not None and self.junior.is_origin_of(url, repository)

    def clones(self, repository):
        """A generator of `(directory, blocks)` for at most `CLONES` of the directories that
        session states of `repository` name, newest first, whose `origin` names it. Each of
        `blocks` is the lines of one worktree in `git worktree list --porcelain`."""
        def named(state):
            return (str(state.get('repository')).lower() == repository
                    or any(str(state.get(key)).lower().startswith(repository + '#')
                           for key in ('pull_request', 'issue')))

        newest = sorted((state for state in self.states if named(state)),
                        key=lambda state: str(state.get('started') or ''), reverse=True)
        directories = dict.fromkeys(state.get('worktree') for state in newest
                                    if isinstance(state.get('worktree'), str))
        count = 0
        for directory in directories:
            if count >= CLONES:
                break
            if not os.path.isdir(directory) or not self.of_repository(directory, repository):
                continue
            count += 1
            listed = self.git(directory, 'worktree', 'list', '--porcelain') or ''
            yield directory, [block.split('\n') for block in listed.split('\n\n')]

    def branch_worktree(self, repository, branch):
        """The worktree of `branch` in a clone of `repository`, which is in lower case, or None."""
        for _directory, blocks in self.clones(repository):
            for lines in blocks:
                if f'branch refs/heads/{branch}' not in lines:
                    continue
                path = lines[0].removeprefix('worktree ')
                if os.path.isdir(path) and self.of_repository(path, repository):
                    return path
        return None

    def loose_worktree(self, repository, branch):
        """The clean worktree on no branch whose commit is one of the branch's own, when there is
        exactly one, in a clone of `repository`, or None."""
        if branch.startswith('-'):
            return None
        candidates = set()
        for directory, blocks in self.clones(repository):
            own = (self.git(
                directory, 'rev-list', '--ignore-missing', f'refs/heads/{branch}',
                f'refs/remotes/origin/{branch}', '--not', f'--exclude={branch}', '--branches',
                f'--exclude=origin/{branch}', '--remotes=origin') or '').split()
            for lines in blocks:
                if 'detached' not in lines:
                    continue
                if any(line.split()[:1] and line.split()[0] in ('locked', 'prunable')
                       for line in lines):
                    continue
                path = lines[0].removeprefix('worktree ')
                if SCRATCH in path.split(os.sep):
                    continue
                if not os.path.isdir(path) or not self.of_repository(path, repository):
                    continue
                if not any(line.startswith('HEAD ') and line[5:] in own for line in lines):
                    continue
                candidates.add(path)
        if len(candidates) != 1:
            return None
        path = next(iter(candidates))
        if self.git(path, '--no-optional-locks', 'status', '--porcelain') != '':
            return None
        return path if self.switch_words(path, branch) is not None else None

    def switch_words(self, path, branch):
        """The words of the `git switch` that puts the worktree `path` on `branch` and loses no
        commit, or None."""
        words = ['switch', '--no-guess', '--no-overwrite-ignore']
        local = self.git(path, 'rev-parse', '--verify', '--quiet', f'refs/heads/{branch}')
        if local is None:
            if self.git(path, 'merge-base', '--is-ancestor', 'HEAD',
                        f'refs/remotes/origin/{branch}') is not None:
                return [*words, '--track', '-c', branch, f'origin/{branch}']
        elif self.git(path, 'merge-base', '--is-ancestor', 'HEAD',
                      f'refs/heads/{branch}') is not None:
            return [*words, branch]
        elif self.git(path, 'merge-base', '--is-ancestor', f'refs/heads/{branch}',
                      'HEAD') is not None:
            return [*words, '-C', branch]
        return None

    def put_back(self, path, repository, branch):
        """Whether the worktree `path` is put back on `branch` with one `git switch`."""
        words = None
        if self.loose_worktree(repository, branch) == path:
            words = self.switch_words(path, branch)
        if words is None:
            return False
        self.git(path, *words)
        ref = self.git(path, 'symbolic-ref', '-q', 'HEAD')
        return ref is not None and ref.strip() == f'refs/heads/{branch}'

    def on_no_branch(self, path):
        """Whether the worktree `path` has a commit and no branch."""
        return (self.git(path, 'rev-parse', '--verify', '--quiet', 'HEAD') is not None
                and self.git(path, 'symbolic-ref', '-q', 'HEAD') is None)

    def lane_worktree(self, repository, branch, directories):
        """`(path, loose, left)` of the worktree of a lane, by the first that gives one: the
        worktree of `branch`; a loose worktree; the first of `directories` that is a directory,
        which is left when it is on no branch."""
        path = self.branch_worktree(repository, branch)
        if path is not None:
            return path, False, False
        path = self.loose_worktree(repository, branch)
        if path is not None:
            return path, True, False
        for directory in directories:
            if isinstance(directory, str) and os.path.isdir(directory):
                if self.on_no_branch(directory):
                    return None, False, True
                return directory, False, False
        return None, False, False

    def settle(self, path, repository, node):
        """Put the loose worktree `path` back on the branch of `node`; a dry run prints that it
        would, and a put back adds the note."""
        pull_request = pull_request_of(node)
        if self.round.dry:
            print(f'would put back {pull_request}')
            return True
        if not self.put_back(path, repository, node['headRefName']):
            return False
        self.round.notes.append(f'put-back {pull_request}')
        return True

    def claude_ends(self):
        """`(ended, state)` of each ended session state of a Claude senior."""
        return [(ended, state) for state in self.states
                if state.get('agent') in self.junior.LANE_ROLES
                and state.get('model') in self.junior.CLAUDE_SENIORS
                and (ended := self.passing.parse_time(state.get('ended'))) is not None]

    def refused(self):
        """Why the last Claude senior that did not start under `HAND_OFF_MINUTES` ago did not, or
        None."""
        rest = datetime.timedelta(minutes=self.passing.HAND_OFF_MINUTES)
        failed = [(ended, state) for ended, state in self.claude_ends()
                  if state.get('exit') == 'launcher error' and self.round.clock() - ended < rest]
        if not failed:
            return None
        summary = str(max(failed, key=lambda one: one[0])[1].get('summary') or '')
        first = next((line.strip() for line in summary.split('\n') if line.strip()), '')
        return first.removeprefix('launcher error: ')[:self.passing.LINE_LIMIT] or 'no reason given'

    def probing(self):
        """Whether the Claude senior of this host that ended last did not start."""
        ends = self.claude_ends()
        return bool(ends) and max(ends, key=lambda one: one[0])[1].get('exit') == 'launcher error'

    def live(self):
        """The Claude seniors that run on this host."""
        return sum(1 for state in self.states
                   if state.get('agent') in self.junior.LANE_ROLES
                   and state.get('model') in self.junior.CLAUDE_SENIORS
                   and self.junior.launcher_running(state['session']))

    def review_url(self, node):
        """The URL of the newest trusted review of `node` that `stale.opens_review` accepts."""
        reviews = [(one.get(time) or '', one.get('url'))
                   for field, time in (('comments', 'createdAt'), ('reviews', 'submittedAt'))
                   for one in node[field]['nodes']
                   if self.stale.opens_review(one.get('body') or '')
                   and self.stale.review_author_trusted(one.get('author'))]
        return max(reviews, key=lambda review: review[0])[1]

    def event(self, kind, node):
        """`(event, what)` of a lane that is due: `what` is what its brief is made of."""
        stale = self.stale
        # an Opus lane has no STOP to read from, so every event counts, and the body does
        stop, body, body_time = '', '', None
        if kind == 'sonnet':
            stop = self.fallback.newest_stop(node, stale.wait_author_trusted)
        else:
            body, body_time = node['body'], node.get('lastEditedAt') or node['createdAt']
        later = [event for event in stale.timed_events(node) if (event[0] or '') > stop]
        ruled = [time for time, text, author in later
                 if stale.wait_author_trusted(author)
                 and any(line.startswith('Ruling:') or self.fallback.RULING_HEADING.match(line)
                         for line in self.fallback.lines(text))]
        ruled = f' ruled {max(ruled)}' if ruled else ''
        line, _answered = stale.waiting_state(later, body, body_time)
        if line is None:
            return f'stop {stop}{ruled}', ('stop', None)
        word = stale.review_wait(line)
        if word is None:
            junior = self.fallback.JUNIOR_WAIT.fullmatch(line)
            if junior is None:
                key = pull_request_of(node).lower()
                repository = key.partition('#')[0]
                ruling = self.fallback.is_ruling_wait(line, repository)
                line_time = (self.fallback.wait_time(later, line, body, body_time, stale)
                             if ruling else None)
                items, end = self.fallback.ended_wait(line, node, repository, key, stale,
                                                      stale.wait_author_trusted, line_time)
                what = ('wait', items)
                if ruling:
                    watched = self.fallback.named_items(line, repository, key, stale)
                    held = self.fallback.body_items(node['body'], repository, key, stale)
                    what = ('ruling', (watched, held))
                return f"wait {' '.join(items)} {self.passing.stamp(end)}{ruled}", what
            session = junior[1]
            state = self.junior.read_state(self.junior.session_path(session, '.json')) or {}
            return f"junior {session} {state.get('ended')}{ruled}", ('junior', session)
        url = self.review_url(node)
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
        elif kind == 'ruling':
            watched, held = detail
            first = (f'The event is the end of a wait on {pull_request}: each of '
                     f"{', '.join(watched)} has a newer trusted ruling.")
            if held:
                first += f" Its body waited for {', '.join(held)}, and each has ended."
            lines = [first, '']
            if held:
                lines += [f'Take each `Blocked on:` or `Blocked-by:` line that names only '
                          f"{', '.join(held)} out of the body.", '']
            lines += [
                'Take the lane as `skills/queue/senior.md` says, read the specification, the '
                'comments and the branch, and go on from where it stands. End with the lane '
                'finished, handed off, or on a `WAITING` or `Ask:` line that names what it '
                'waits on.']
        elif kind == 'wait':
            lines = [f'The event is the end of a wait on {pull_request}: each of '
                     f"{', '.join(detail)} has merged or closed.",
                     '',
                     'Take each `Blocked on:` or `Blocked-by:` line that names only these out of '
                     'the body.',
                     '',
                     'Take the lane as `skills/queue/senior.md` says, read the specification, the '
                     'comments and the branch, and go on from where it stands. End with the lane '
                     'finished, handed off, or on a `WAITING` or `Ask:` line that names what it '
                     'waits on.']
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
        labels = [label['name'] for label in node['labels']['nodes']]
        last = (self.passing.RETURN_MAY_NOT_ARM.format('needs-architect')
                if 'needs-architect' in labels else self.passing.RETURN_MAY_ARM)
        return '\n'.join(lines) + '\n\n' + last + '\n'

    def ask(self, kind, node, entry, key, event):
        """Ask on the pull request of the lane `node` about the cause `key` on `event`,
        unless something withholds it. `entry['at']` is set and saved before."""
        round_, asks, stale = self.round, self.asks, self.stale
        pull_request = pull_request_of(node)
        if entry.get('asked') == key:
            return
        event = asks.event_of(event)
        if event is None:
            round_.count('ask-failed', f'{pull_request} no event')
            return
        if round_.asks_posted >= asks.ASKS:
            round_.count('ask-cap', pull_request)
            return
        owner = stale.parse_owner(node['body'])

        def still_due():
            # the board can be minutes old, and the comment is public
            now = self.fallback.read(pull_request, round_.gh_read)
            labels = [label['name'] for label in now['labels']['nodes']]
            held = ('needs-bench' in labels or
                    ('needs-architect' in labels
                     and not self.fallback.ruled_labeler_hold(now, stale.wait_author_trusted)))
            if not (now['state'] == 'OPEN' and now['isDraft'] is True and not held):
                return False
            if kind == 'opus':
                due = (opus_lane(now, self.fallback, self.classes)
                       and opus_refusal(now, self.fallback, stale,
                                        self.junior.junior_state) is None)
            else:
                due = (not opus_lane(now, self.fallback, self.classes)
                       and self.fallback.stop_refusal(now, stale, stale.wait_author_trusted,
                                                      self.junior.junior_state) is None)
            return (due and stale.parse_owner(now['body']) == owner
                    and not asks.asked(now, kind, key, event, self.fallback,
                                       stale.wait_author_trusted))

        try:
            if not round_.read(still_due):
                return
        except self.passing.ReadFailed as err:
            round_.count('ask-failed', f'{pull_request} {err}')
            return
        if round_.dry:
            print(f'would ask {pull_request} {key}')
            round_.asks_posted += 1
            return
        round_.asks_posted += 1
        text = asks.text_of(kind, key, event, self.classes is not None)

        def posted():
            entry['asked'] = key
            round_.save()
            print(f'asked {pull_request} {key}')
            round_.count('asked', f'{pull_request} {key}')

        asks.post(round_, self.passing, pull_request, text, kind, posted)

    def release(self, kind, pull_request, found, entry, new, node, event):
        """Set the owner line of a lane that names its ended junior `found` to `none`, when the
        launcher's proof would then start its `kind` of senior. `new` says that this pass made
        `entry`."""
        round_, junior, stale = self.round, self.junior, self.stale

        def proof():
            node = self.fallback.read(pull_request, round_.gh_read)
            named = junior.OWNER_LINE.search(node['body'])
            if named is None:
                return 'its body has no lane line'
            node['body'] = self.passing.reowned(node['body'], named, 'none', round_.minute())
            if kind == 'opus':
                return self.security.refusal(node, pull_request, self.fallback, stale,
                                             stale.wait_author_trusted, self.classes,
                                             junior.junior_state)
            return self.fallback.refusal(node, pull_request, stale, stale.wait_author_trusted,
                                         junior.junior_state)

        try:
            reason = round_.read(proof)
            if reason is None:
                if round_.dry:
                    print(f'would release {pull_request}')
                    return
                self.passing.return_entry(round_.memory, found)['written'] = round_.minute()
                round_.save()
                if round_.set_owner(found, 'none') == 'set':
                    round_.notes.append(f'{kind}-released {pull_request}')
                    if new:
                        del round_.memory['sonnets'][pull_request.lower()]
                return
            word = f'{kind}-held'
        except self.passing.ReadFailed as err:
            word, reason = f'{kind}-failed', str(err)
        entry['at'] = self.passing.stamp(round_.clock())
        round_.save()
        round_.count(word, f'{pull_request} {reason}')
        if word == f'{kind}-held':
            cause = self.asks.cause_of(reason)
            if cause is not None:
                self.ask(kind, node, entry, cause, event)


def sonnets(round_, passing, free, limit, allowed):
    """Start the Claude Sonnet seniors that are due: `(free, allowed, stop)`, where `stop` ends
    the pass's new starts. `allowed` is only tested: a Claude run says nothing about the fleet's
    provider.

    `classes` and `security` are None at any `claude_seniors`, so `opus_lane` is false and a lane
    with the STOP is a `sonnet` lane whatever its class; the `security_lanes` flag stays for the
    left-over Opus lane for nifeos/agent_workflow#867."""
    if not round_.room(free, limit, allowed):
        return free, allowed, False
    junior = round_.junior
    login = junior.load_claude_login()
    if login.standing(login.path(round_.module.default_state_path())) is not None:
        round_.count('claude-rests', 'Claude Code login is held')
        return free, allowed, False
    fallback = junior.load_sonnet_fallback()
    stale = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
    stale.load_review_trust = round_.review_trust
    seniors = round_.policy['claude_seniors']
    classes = security = None
    asks = junior.load_beside('orchestrator_asks', os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'orchestrator_asks.py'))
    try:
        nodes = read_board(round_, passing, stale)
        kept = round_.read(keep, nodes, fallback, stale, classes)
    except passing.ReadFailed as err:
        round_.notes.append(f'github-failed {err}')
        return free, allowed, False
    memory = round_.memory['sonnets'] = {
        name: entry for name, entry in round_.memory['sonnets'].items() if name in kept}
    step = Step(round_, passing, fallback, stale, classes, security, asks)
    rest = datetime.timedelta(minutes=passing.HAND_OFF_MINUTES)
    # from before the first start of this step, since each start adds such a row
    unowned = sum(1 for row in round_.module.snapshot()['rows']
                  if row.get('owner') == 'none' and round_.module.is_alive(row.get('pid')))
    number = 0
    # the Claude seniors that run, this step's starts among them
    live, probing = 0, False
    # whether a due Opus lane was left that ordinary work has to wait for
    behind = False

    def skip(kind, pull_request, reason):
        if round_.dry:
            print(f'skip {kind} {pull_request} {reason}')

    for key, (kind, node) in round_.ordered_by_level(
            list(kept.items()), lambda pair: round_.pull_rank(pair[1][1])):
        if not round_.room(free, limit, allowed):
            break
        pull_request = pull_request_of(node)
        labels = [label['name'] for label in node['labels']['nodes']]
        if ('needs-bench' in labels or
                ('needs-architect' in labels
                 and not fallback.ruled_labeler_hold(node, stale.wait_author_trusted))):
            continue
        if kind == 'opus':
            reason = opus_refusal(node, fallback, stale, junior.junior_state)
        else:
            reason = fallback.stop_refusal(node, stale, stale.wait_author_trusted,
                                           junior.junior_state)
        if reason is not None:
            skip(kind, pull_request, reason)
            continue
        if step.states is None:
            try:
                step.states = passing.session_states(junior)
                step.ids, step.records = passing.ledger_agents(junior)
            except junior.Failure:
                round_.count('sonnet-ledger-unread')
                return free, allowed, True
            if seniors > 0:
                reason = step.refused()
                if reason is not None:
                    round_.count('claude-rests', reason)
                    return free, allowed, False
                live, probing = step.live(), step.probing()
        known = [state for state in step.states
                 if state.get('agent') in (*junior.LANE_ROLES, junior.AGENT)
                 and str(state.get('pull_request')).lower() == key]
        last = max(known, key=lambda state: str(state.get('started') or ''), default=None)
        if last is not None and passing.silent_twice(junior, last, pull_request, round_.clock()):
            round_.count(f'{kind}-held', f'{pull_request} no event twice')
            continue
        repository = key.partition('#')[0]
        directories = [state['worktree'] for state in sorted(
            known, key=lambda state: str(state.get('started') or ''), reverse=True)
            if isinstance(state.get('worktree'), str)]
        worktree, loose, left = step.lane_worktree(repository, node['headRefName'], directories)
        if not known and worktree is None:
            round_.count(f'{kind}-elsewhere', pull_request)
            continue
        if step.moved({'session': '', 'pull_request': pull_request, 'worktree': worktree or ''}):
            continue

        owner = stale.parse_owner(node['body'])
        # a lane that another owner holds does not wait here; one whose junior ended does, and a
        # killed launcher leaves `running` in the state file
        theirs = owner not in (None, 'none') and not any(
            state.get('agent') == junior.AGENT and state.get('owner') == owner
            and junior.junior_state(state.get('session')) != 'running' for state in known)
        behind = behind or (kind == 'opus' and not theirs and not left)

        event, what = step.event(kind, node)
        entry = memory.get(key)
        new = entry is None or entry['event'] != event
        if new:
            now = passing.stamp(round_.clock())
            entry = memory[key] = {'event': event, 'since': now, 'at': now}
        elif round_.clock() - passing.parse_time(entry['at']) < rest:
            round_.count(f'{kind}-rests', pull_request)
            continue

        if owner != 'none':
            found = next((state for state in known
                          if state.get('agent') == junior.AGENT and state.get('owner') == owner
                          and state.get('status') == 'ended'
                          and (record := passing.return_entry(round_.memory, state)) is not None
                          and record['step'] == 'done' and 'taken' not in record
                          and not step.moved(state)), None)
            if found is not None:
                step.release(kind, pull_request, found, entry, new, node, event)
                continue
            if new:
                del memory[key]
            skip(kind, pull_request, f'its owner line names {owner or "nobody"}')
            continue

        # this only saves a start that the launcher would refuse, which would then rest
        if kind == 'opus' and live >= seniors:
            round_.count('opus-bound', f'{pull_request} {live} of {seniors} Claude seniors run')
            if new:
                del memory[key]
            continue

        # one admission of the passes' own owner stays for the next sweep
        if round_.policy['per_owner'] - unowned - number < 2:
            round_.count(f'{kind}-owner-cap')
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
        if left:
            round_.count(f'{kind}-held',
                         f'{pull_request} its worktree is on no branch and was not put back')
            continue
        if worktree is None:
            round_.count(f'{kind}-held', f'{pull_request} no worktree')
            step.ask(kind, node, entry, 'worktree', event)
            continue
        since = passing.parse_time(entry['since'])
        model = junior.CLAUDE_OPUS if kind == 'opus' else junior.CLAUDE_SONNET
        runs = sum(1 for state in known
                   if state.get('model') == model
                   and state.get('exit') != 'launcher error'
                   and (started := passing.parse_time(state.get('started'))) is not None
                   and started >= since)
        if runs >= SONNET_RUNS:
            round_.count(f'{kind}-held', f'{pull_request} {SONNET_RUNS} runs did not move it')
            step.ask(kind, node, entry, 'runs', event)
            continue
        if loose and not step.settle(worktree, repository, node):
            round_.count(f'{kind}-held', f'{pull_request} its worktree could not be put back')
            continue
        said = 'started'
        if round_.dry:
            round_.count_start()
            round_.say(f'{kind} {pull_request}')
        else:
            text = step.brief(node, what)
            if text is None:
                round_.count(f'{kind}-failed', f'{pull_request} no waiter output')
                continue
            name = f'{kind}--' + pull_request.replace('/', '--').replace('#', '--') + '.md'
            brief = round_.write_brief(name, text)
            said = round_.begin(['start', worktree, brief, '--agent', 'senior-engineer',
                                 '--parent', 'none', '--model', model, '--detach',
                                 '--pull-request', pull_request], round_.count_start(), kind,
                                pull_request, root)
        if said == 'started':
            number += 1
            free -= 1
            live += 1
        if said == 'failed':
            message = start_refusal(round_, kind, pull_request)
            cause = asks.cause_of(message)
            if cause is not None:
                step.ask(kind, node, entry, cause, event)
            elif not asks.passes_by(message):
                failed = entry.get('failed')
                if not isinstance(failed, int) or isinstance(failed, bool) or failed < 0:
                    failed = 0
                entry['failed'] = failed + 1
                round_.save()
                if entry['failed'] >= START_TRIES:
                    step.ask(kind, node, entry, 'starts', event)
        # after a failure, one start is the try
        if probing or said not in ('started', 'failed'):
            return free, allowed, said not in ('started', 'failed')
    else:
        if seniors > 0 and not behind and number == 0:
            round_.security_lanes = True
    return free, allowed, False
