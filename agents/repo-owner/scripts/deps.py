#!/usr/bin/env python3
"""Read, check and migrate the issue and pull request dependency graph of one repository.

    deps.py graph <owner>/<repo> [--json]
    deps.py check <owner>/<repo>
    deps.py migrate <owner>/<repo> [--dry-run]
    deps.py refusals <owner>/<repo>#<N>
    deps.py --selftest

The graph is the union of native GitHub issue dependencies (`blockedBy` on an issue) and text
lines in issue and pull request bodies:

    Blocked-by: <owner>/<repo>#N
    Blocked on: <owner>/<repo>#N
    Blocks: <owner>/<repo>#N
    Blocking: <owner>/<repo>#N

`#N` alone means this repository. A full issue or pull request URL is read too. `Blocked-by` and
`Blocked on` say this item waits on the target; `Blocks` and `Blocking` say the target waits on
this item. The blocked side is authoritative, so a pair needs only one side written.
`Blocked-by:` is parsed tolerantly: tokens that do not name a target are ignored. `Blocked on:` is
parsed strictly: every token must name a target, so prose after it invents no edge.

An edge whose blocker is a merged pull request, or an issue that a trusted account closed as
completed (`trust.closer_trusted`), no longer blocks. A merge closes an issue as the account that
merged. An issue closed by another account or as not planned, or a pull request closed without
merging, still blocks. A native `blockedBy` edge stays in GitHub and is filtered by the graph.

An item is accepted when its author is trusted, or when `trust.acceptance` accepts it: an outside
issue by a human member's accepting label, an outside pull request by a human member's review of
its head. An item the trust gate does not accept is withheld: it has no edges from its body or
from its native dependencies, and prints as `<ref> untrusted intake`. The `intake-untrusted` label
never decides withholding, and an acceptance check that raises `config.Failure` withholds the
item.

`graph` prints one line per active edge, `blocker -> blocked`, then one `<ref> untrusted intake`
line for each withheld item. `graph --json` prints the edges alone and does not name withheld
items. `check` reports a target in this repository that is not open, a self
edge, and every cross-repository target it does not check, prints one `<ref> untrusted intake`
line for each withheld item before its `external:` lines, and prints
`cleared: <blocker> -> <blocked> (<reason>)` for each edge the graph dropped; a cleared edge and an
untrusted intake line do not change the exit code. After the `cleared:` lines it prints
`closed by another account: <blocker> -> <blocked>` for each active edge whose blocker is an issue
closed as completed by an account that is not trusted. That line names no account and does not
change the exit code by itself. Exit 1 when it finds a dangling edge, 0 otherwise.

`migrate` converts each existing issue-to-issue `Blocked-by:` line, and each issue-to-pull-request
line whose pull request closes an issue, into a native dependency and removes the line; it never
makes an item wait on itself: a target that is the item itself, in any letter case, is handled by
the clear-or-keep rule, and the item's own ref is skipped among a pull request's closing issues, so
a pull request that closes only the item follows that rule too; it clears each remaining text line
in an issue body whose blocker is a merged pull request or an issue that a trusted account closed
as completed, and keeps the line of an issue that another account closed; it posts `Dependency
cleared: <blocker> (<reason>)` on the issue, and keeps a triage `Dependencies` field when a line is
deleted; a line with any word beside its targets is left as it is; it writes nothing to a pull
request; it skips an item whose body changed since the read; a refused native add is reported to
stderr and then cleared or kept under the same rule; it acts only on an issue whose author
`trust.py` trusts, and prints `<item_ref> untrusted intake` for an accepted issue by another author
that has a dependency line; an unaccepted issue's body is withheld by the trust gate, so `migrate`
writes nothing to it and prints nothing for it; a line inside a code block is read too, as `graph`
reads it; comments are posted before the body edit; `--dry-run` prints the actions and changes
nothing; it ends with `migrate: <native> native, <cleared> cleared, <kept> kept` and returns 0.

`refusals` prints what refuses issue N a new lane: `blockedBy` for each open blocker, `closedBy`
for each open or merged pull request that closes it, except a merged pull request when the issue
is open now and was reopened at or after that merge, then each lane pull request that holds it,
once. A lane pull request, one whose body opens with the owner line, holds the issue when it is
open or merged and its body says `Part of #N` or `Part of <owner>/<repo>#N`, the bare form counting
only from the issue's own repository; it prints as `<owner>/<repo>#<M> OPEN` or `... MERGED`. It
also holds the issue when it is open, is in the issue's own repository, has a head branch that
begins `lane/N-` and refers to the issue in any form; it prints as
`<owner>/<repo>#<M> OPEN (branch)`. A lane pull request and an open closing pull request count only
when the pull request is the issue repository's own (source repository matches without letter case
and `isCrossRepository` is `False`) or its author is trusted as `trust.closer_trusted` states for
the pull request's repository (a member or a `wait_bots` login anywhere, a `bots` login only in the
trusted organizations; `triage.author_login` reads the GraphQL author, bots included). A fork pull
request by an untrusted author refuses nothing. An `author` of `None` is a deleted account and
refuses nothing. When the author cannot be read, the read fails with
`<owner>/<repo>#<M>: the author cannot be read` and exit 1, which refuses the issue too. A merged
closing pull request of the issue's repository keeps its existing rule, and one of another
repository counts only if trusted as above. With nothing to print it prints
`<owner>/<repo>#<N> clear`. Exit 0 either way, 1 when the read fails, which refuses the issue too.
The refusal functions take the trusted authors as `trusted`, and `read_refusals`,
`read_refusals_of`, `read_refusals_slice` and `refusals` take an optional `trusted` and load trust
from configuration when it is `None`.

`Part of` is matched without letter case and as a whole reference, with any white space, a line
break included, between `Part`, `of` and the reference. A reference in a code span counts, because
lanes declare their part that way. A list names only its first issue (`Part of #6 and #7` names #6,
not #7). A numbered part (`part 2 of #7`) and a URL (`Part of https://github.com/o/r/issues/7`) name
none.

`read_refusals` gives the same lines as `(line, merged_at)` pairs, `merged_at` being the `mergedAt`
of a merged lane pull request and None otherwise; `merged_parts` lists those pull requests when they
are all that refuses the issue and each is in a repository of a trusted organization, else nothing.
An open blocker, not prose, drops an old issue that stays open. `read_refusals_of` gives the same
pairs for a list of numbers of one repository as a dict from each number to its pairs, 20 in one
call; a call that raises `Failure` is cut in halves down to single reads, and a failed read raises,
so no number is missing from the dict. `read_refusals_many` reads a mapping of repository to
numbers in one query per 100 issue aliases (`refusals_multi_query`) and returns
`{repo: {number: pairs}}`, cutting a failed query in halves (`refusals_many_from`). A group of 20
whose every call fails costs five calls, one after the other, before it raises.
`rest_search_issues`, `blocked_by_query`, `refusals_multi_query`, `refusals_many_from` and
`read_refusals_many` are provisional, minted 2026-12-31 (UTC) by lane/1115-seat-check-reads in
nifeos/agent_workflow#1115.
Name: `read_refusals_of`, `read_refusals_slice`, `refusals_from`, `refusals_query`,
`REFUSALS_FIELDS` and `REFUSALS_TOGETHER` are provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#448; `read_refusals` and `merged_parts` are provisional, minted 2026-12-26
(UTC) in nifeos/agent_workflow#724. `lane_refusals` is provisional, minted 2026-12-27 (UTC) in
nifeos/agent_workflow#757. `pull_request_trusted` is provisional, minted 2026-12-30 (UTC) by
lane/1026-trusted-author in nifeos/agent_workflow#1026. `trusted_close` and `closed_by_another`
are provisional, minted 2026-12-26 (UTC) by lane/blocker-closed-by. The arguments `listed` and
`open_refs` of `items` are provisional, minted 2026-12-29 (UTC) by lane/812-pass-reads in
nifeos/agent_workflow#812.

The waiting graph is every open issue of the trusted organizations, read by REST search
(`rest_search_issues`), with the private flag of each repository read from each organization's
repository list and the native blockers read in one login GraphQL query (`blocked_by_query`), in
chunks of at most 100 issue aliases. `waiting_graph` returns `issues`, `order` and `cycles`, and
`edges`, the sorted list of accepted active `(blocker, blocked, native)` triples it computed:
`native` is true when a native `blockedBy` link states the edge, also when a `Blocked-by:` or
`Blocks:` line states it too, and false when only a text line states it. Each issue carries
`updatedAt`; `waiting_order` is the pure computation over
accepted issue dicts and `(blocker, blocked)` edges; its `order` comes from `order_of_work.places`
and the order of work is in the docstring of `script/order_of_work.py` until #979 creates
`skills/queue/order-of-work.md`. An accepted open issue waits on each
accepted open issue it is blocked by through its native `blockedBy` nodes whose state is `OPEN` and
the `Blocked-by:` and `Blocks:` text lines, as `refs` and `edge` map them. In `order`, an issue's
`level` is the highest effective Priority of itself and every accepted open issue behind it, with
an unset Priority counting as medium while `own` stays None; `behind` counts those issues, `source`
names the highest-Priority one behind it when that raises the issue's own effective level, and
`started` is true when the issue's status is in `order_of_work.STARTED` or any issue that waits
for it is started.
`a private repository` stands in place of the ref when the issue behind is private and this one is
public. An issue carrying `needs-bench` or `needs-architect`, or whose title is the cleanup title,
does not count and is not walked through. `cycles` holds one tuple of display refs for each strongly
connected group of two or more accepted open issues and one for each self edge. It holds the refs of
private issues too, so a caller prints a cycle with `circle_text`, which puts `a private repository`
in place of each. A graph whose distinct issues over all pages are not the `total_count` of the REST search is
incomplete and raises `Failure`. `WAITING_QUERY`, `waiting_graph` and `waiting_order` are provisional, minted
2026-12-26 (UTC) by lane/706-waiting-issues. `circle_text` and `PRIVATE_REF` are provisional, minted
2026-12-28 (UTC) by lane/475-cleanup-third-batch. The key `edges` of `waiting_graph` is provisional,
minted 2026-12-28 (UTC) by lane/852-daily-waits-check. The third field `native` of an edge of
`waiting_graph` is provisional, minted 2026-12-28 (UTC) in
[#843](https://github.com/nifeos/agent_workflow/issues/843).

Every command but `refusals` reads the open items of the repository by REST
(`repos/<owner>/<repo>/issues?state=open&per_page=100`), splitting issues from pull requests by the
`pull_request` key, and reads the native blockers of accepted issues whose
`issue_dependencies_summary.blocked_by` is above 0 from the REST
`repos/<owner>/<repo>/issues/<N>/dependencies/blocked_by` endpoint. `items` takes an optional
`listed` pair `(issues, pulls)` already in the shapes `gh issue list` and `gh pr list` give, and
makes no list call when it is given. It also takes an optional `open_refs` set; for each accepted
issue and each `OPEN` node of its native `blockedBy` links, the normalized target is added to that
set, while the item keeps every non-empty target in `blocked_by`, whatever the node's state.
`edges_and_withheld`, `graph` and `deps.py graph` seed the state of every open item of the
repository and every open native blocker from the list, so they make no REST read for an open
blocker; closed and unknown targets still read `target_state`.

Exit 2 on bad usage, 1 when GitHub fails or `check` finds a problem. `--dry-run` on a command
other than `migrate` is bad usage, exit 2.

The repo-owner configuration is loaded before any GitHub call, so a malformed explicit
configuration path is refused here as it is in the other repo-owner action scripts.

BUGS. An item's body is read before its verdict. A review submitted, or an accepting label
reapplied, between the two reads, after an edit, accepts a body this run did not read; the window
is one run's list-to-verdict time.
An issue outside the trusted organizations is closed by accounts that are not trusted, so its edge
stays until an owner drops it.
`migrate` keeps only issues, but its `items` call reads outside pull requests through the same
acceptance gate and discards the result, spending up to `pull_request_reads_per_run` reads.
`migrate` compares a target with the item's native dependencies and with its other targets letter
for letter, so it asks GitHub twice for one target written in two letter cases. If GitHub refuses
the second request, the line of an open blocker stays.
`refusals` reads the first 20 blockers, the first 20 closers and the last 100 cross-reference and
reopen events. It misses a lane whose branch does not carry the number and that says only `Refs`,
and a lane on `lane/N-` whose reference makes no cross-reference event, as one in a code span does
not.
The waiting graph REST search reads at most 1000 open issues, since GitHub search returns no more,
and an edge to or from a pull request is ignored, so a chain through a pull request is not followed.
The private flag comes from each organization's repository list, so a repository renamed or moved
between calls can be missing from the search answer's map. `read_refusals_many` reads test 4 of
several repositories in one query, and a refused query is cut in halves down to single issues.
"""

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', '..', 'script'))
import config  # noqa: E402
import order_of_work  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

LINE = re.compile(r'^\s*(?:[-*]\s*)?(blocked[- ]by|blocked[- ]on|blocks|blocking)\s*:\s*(.+?)\s*$',
                  re.I)
MIGRATE_LINE = re.compile(
    r'^(\s*(?:[-*]\s*)?)(blocked[- ]by|blocked[- ]on)\s*:\s*(.+?)\s*$', re.I)
FULL = re.compile(r'(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
                  r'(?:/(?:issues|pull)/|#)([0-9]+)')
HASH = re.compile(r'#([0-9]+)')
ISSUE_REF = re.compile(r'([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([0-9]+)')
REFUSALS_FIELDS = '''
    state
    blockedBy(first:20){nodes{state}}
    closedByPullRequestsReferences(first:20,includeClosedPrs:true){nodes{state mergedAt number isCrossRepository author{__typename login} repository{nameWithOwner}}}
    timelineItems(last:100,itemTypes:[CROSS_REFERENCED_EVENT,REOPENED_EVENT]){nodes{
      __typename
      ... on CrossReferencedEvent{source{
        ... on PullRequest{number state body headRefName mergedAt isCrossRepository author{__typename login}
          repository{nameWithOwner}}}}
      ... on ReopenedEvent{createdAt}}}'''
REFUSALS_QUERY = '''
query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){
  issue(number:$number){''' + REFUSALS_FIELDS + '''}}}
'''
WAITING_QUERY = '''
query($search: String!, $endCursor: String) {
  search(query: $search, type: ISSUE, first: 100, after: $endCursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes { ... on Issue {
      number title state body createdAt updatedAt
      status { name }
      subIssues(first: 100) { totalCount nodes { state } }
      repository { nameWithOwner isPrivate }
      author { __typename login }
      labels(first: 100) { nodes { name } }
      assignees(first: 100) { nodes { login } }
      issueFieldValues(first: 100) { nodes { ... on IssueFieldSingleSelectValue {
        name field { ... on IssueFieldSingleSelect { name } } } } }
      blockedBy(first: 100) { totalCount nodes {
        number state repository { nameWithOwner } } }
    } }
  }
}
'''
REFUSALS_TOGETHER = 20
PRIVATE_REF = 'a private repository'  # what stands in place of the ref of a private issue

Failure = config.Failure


def gh(*args, input_text=None):
    try:
        run = subprocess.run(['gh', *args], capture_output=True, text=True, input=input_text,
                             timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Failure(f'gh timed out after {config.GH_TIMEOUT} s')
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def rest_search_issues(text, run=gh):
    """`(total, items)` of a REST issue search for `text`, following pages of 100 until a page
    holds fewer; `Failure` when the answer is malformed."""
    total, items, page = None, [], 1
    while True:
        out = run('api', '-X', 'GET', 'search/issues', '-f', f'q={text}',
                  '-f', 'per_page=100', '-f', f'page={page}')
        try:
            answer = json.loads(out)
        except ValueError:
            raise Failure('the issue search is malformed')
        if not isinstance(answer, dict):
            raise Failure('the issue search is malformed')
        count = answer.get('total_count')
        found = answer.get('items')
        if type(count) is not int or count < 0 or not isinstance(found, list):
            raise Failure('the issue search is malformed')
        if total is None:
            total = count
        elif count != total:
            raise Failure('the issue search is malformed')
        for item in found:
            if not isinstance(item, dict):
                raise Failure('the issue search is malformed')
            items.append(item)
        if len(found) < 100:
            return total, items
        page += 1


def blocked_by_query(by_ref):
    """One login GraphQL query per chunk of at most 100 issue aliases: `by_ref` is an iterable of
    `<owner>/<repo>#<N>` refs. Each repository is `r<k>` and each issue inside it `i<N>`."""
    refs = list(by_ref)
    queries = []
    for start in range(0, len(refs), 100):
        chunk = refs[start:start + 100]
        repos = []
        for ref in chunk:
            repo, _, _number = ref.partition('#')
            if repo not in repos:
                repos.append(repo)
        aliases = []
        for index, repo in enumerate(repos):
            owner, _, name = repo.partition('/')
            issues = ' '.join(
                f'i{int(ref.partition("#")[2])}:issue(number:{int(ref.partition("#")[2])}) '
                '{ blockedBy(first: 100) { totalCount nodes { number state '
                'repository { nameWithOwner } } } }'
                for ref in chunk if ref.partition('#')[0] == repo)
            aliases.append(
                f'r{index}:repository(owner: "{owner}", name: "{name}") {{ {issues} }}')
        queries.append('query { ' + ' '.join(aliases) + ' }')
    return queries


def _rest_blockers(repo, number, run=gh):
    """The native blockers of issue `number` of `repo`, from the REST dependencies endpoint."""
    out = run('api', f'repos/{repo}/issues/{number}/dependencies/blocked_by')
    try:
        nodes = json.loads(out or '[]')
    except ValueError:
        raise Failure(f'{repo}: the issue list is malformed')
    if not isinstance(nodes, list):
        raise Failure(f'{repo}: the issue list is malformed')
    found = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        state = node.get('state')
        found.append({'state': str(state).upper() if state is not None else None,
                      'url': node.get('html_url')})
    return found


def _rest_repo_name(item):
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


def normalize(ref, repo):
    """`owner/repo#N` from a full URL, `owner/repo#N`, or `#N` and the current repository."""
    m = FULL.search(ref)
    if m:
        return f'{m.group(1)}/{m.group(2)}#{m.group(3)}'
    m = HASH.search(ref)
    if m:
        return f'{repo}#{m.group(1)}'
    return None


def refs(body, repo):
    """(kind, target) pairs, kind is `blocked-by` or `blocks`."""
    out = []
    for line in (body or '').split('\n'):
        m = LINE.match(line)
        if not m:
            continue
        if m.group(1).lower().startswith('blocked'):
            kind = 'blocked-by'
        else:
            kind = 'blocks'
        value = m.group(2)
        if re.fullmatch(r'blocked[- ]on', m.group(1), re.I):
            parts = []
            for part in re.split(r'[,\s]+', value):
                part = part.strip('.,;:')
                if not part:
                    continue
                target = normalize(part, repo)
                if not target:
                    parts = None
                    break
                parts.append((kind, target))
            if parts:
                out.extend(parts)
            continue
        for part in re.split(r'[,\s]+', value):
            target = normalize(part, repo)
            if target:
                out.append((kind, target))
    return out


def edge(item, kind, target):
    """The (blocker, blocked) edge the line states."""
    return (target, item) if kind == 'blocked-by' else (item, target)


def items(repo, settings, trusted=None, reads=None, listed=None, open_refs=None):
    """The open issues and pull requests through the trust gate, with a body and native
    dependencies only where the item is accepted."""
    if trusted is None:
        trusted = trust.load_trust(settings, run=gh)
    if reads is None:
        reads = trust.ReadBudget(trusted)
    if listed is not None:
        issues, pulls = listed
        needed = {}
    else:
        out_list = gh('api', '--paginate', '--slurp',
                      f'repos/{repo}/issues?state=open&per_page=100')
        raw = triage.rest_items(out_list, repo)
        issues, pulls, needed = [], [], set()
        for item in raw:
            mapped = triage._issue_from_rest(item)
            base = {'number': item['number'], 'body': item.get('body'),
                    'author': mapped['author'], 'labels': mapped['labels']}
            if 'pull_request' in item:
                pulls.append(base)
            else:
                summary = item.get('issue_dependencies_summary') or {}
                count = summary.get('blocked_by') if isinstance(summary, dict) else None
                if type(count) is int and count > 0:
                    needed.add(item['number'])
                base['blockedBy'] = {'nodes': []}
                issues.append(base)
    out = []
    for issue in issues:
        accepted = triage.issue_accepted(repo, issue, trusted, run=gh)
        blocked_by = []
        if accepted:
            blocked = issue.get('blockedBy')
            if listed is None and issue['number'] in needed:
                blocked = {'nodes': _rest_blockers(repo, issue['number'], run=gh)}
            nodes = blocked.get('nodes') if isinstance(blocked, dict) else None
            for node in nodes if isinstance(nodes, list) else []:
                if not isinstance(node, dict):
                    continue
                target = normalize(node.get('url') or '', repo)
                if target and target not in blocked_by:
                    blocked_by.append(target)
                if open_refs is not None and node.get('state') == 'OPEN' and target:
                    open_refs.add(target)
        out.append({'ref': f"{repo}#{issue['number']}", 'number': issue['number'],
                    'kind': 'issue', 'accepted': accepted,
                    'body': (issue.get('body') or '') if accepted else '',
                    'blocked_by': blocked_by})
    for pull in pulls:
        login = triage.author_login(pull.get('author'))
        if trust.author_trusted(login, trusted):
            accepted = True
        elif not reads.take():
            accepted = False
        else:
            found = {'number': pull['number'], 'author': login,
                     'author_type': 'Bot' if (pull.get('author') or {}).get('is_bot') else 'User',
                     'labels': sorted(triage.names(pull)), 'pull_request': True}
            try:
                verdict = trust.acceptance(repo, found, trusted, run=gh)
            except Failure:
                accepted = False
            else:
                accepted = isinstance(verdict, trust.Verdict) and verdict.accepted
        out.append({'ref': f"{repo}#{pull['number']}", 'number': pull['number'],
                    'kind': 'pull-request', 'accepted': accepted,
                    'body': (pull.get('body') or '') if accepted else '',
                    'blocked_by': []})
    return out


def target_state(ref, trusted):
    owner_repo, _, number = ref.partition('#')
    try:
        out = gh('api', f'repos/{owner_repo}/issues/{number}',
                 '--jq',
                 '{state, state_reason, closed_at, closed_by: .closed_by.login, pull_request}')
    except Failure as err:
        if 'HTTP 404' in str(err) or 'Not Found' in str(err):
            return {'kind': 'missing'}
        raise
    try:
        data = json.loads(out or '{}')
    except ValueError:
        raise Failure(f'{ref}: issue read is malformed')
    if not isinstance(data, dict):
        raise Failure(f'{ref}: issue read is malformed')
    pull_request = data.get('pull_request')
    if isinstance(pull_request, dict):
        return {'kind': 'pull-request', 'state': data.get('state'),
                'merged_at': pull_request.get('merged_at'),
                'closed_at': data.get('closed_at')}
    closed_by = data.get('closed_by')
    if not isinstance(closed_by, (str, type(None))):
        raise Failure(f'{ref}: issue read is malformed')
    return {'kind': 'issue', 'state': data.get('state'),
            'state_reason': data.get('state_reason'), 'closed_at': data.get('closed_at'),
            'merged_at': None,
            'trusted_close': trust.closer_trusted(closed_by, owner_repo, trusted)}


def clear_reason(target):
    """The reason a blocker clears, or None when it still blocks."""
    if not isinstance(target, dict):
        return None
    if target.get('kind') == 'pull-request':
        merged_at = target.get('merged_at')
        if merged_at:
            return f'merged {merged_at}'
        return None
    if target.get('kind') == 'issue':
        if (target.get('state') == 'closed' and target.get('state_reason') == 'completed'
                and target.get('trusted_close') is True):
            return f"completed {target.get('closed_at')}"
        return None
    return None


def clears(target):
    return clear_reason(target) is not None


def closed_by_another(target):
    """True for an issue that is closed as completed and does not clear, since no trusted account
    closed it."""
    return (isinstance(target, dict) and target.get('kind') == 'issue'
            and target.get('state') == 'closed' and target.get('state_reason') == 'completed'
            and not clears(target))


def split_graph(all_items, repo, state):
    """Return (active edges, cleared edge lines)."""
    raw = []
    for item in all_items:
        if not item.get('accepted'):
            continue
        for target in item.get('blocked_by') or []:
            raw.append((target, item['ref']))
        for kind, target in refs(item.get('body') or '', repo):
            raw.append(edge(item['ref'], kind, target))
    active = []
    cleared = []
    for blocker, blocked in sorted(set(raw)):
        reason = clear_reason(state(blocker))
        if reason is None:
            active.append((blocker, blocked))
        else:
            cleared.append(f'cleared: {blocker} -> {blocked} ({reason})')
    return active, cleared


def graph_from(all_items, repo, state):
    return split_graph(all_items, repo, state)[0]


def edges_and_withheld(repo, settings=None, trusted=None, reads=None):
    """The active edges, and the references of the items the trust gate withheld, whose edges were
    not read."""
    if settings is None:
        settings = config.load()
    if trusted is None:
        trusted = trust.load_trust(settings, run=gh)
    if reads is None:
        reads = trust.ReadBudget(trusted)
    open_refs = set()
    all_items = items(repo, settings, trusted, reads, open_refs=open_refs)
    open_refs.update(item['ref'] for item in all_items)
    open_keys = {ref.lower() for ref in open_refs}
    cache = {}

    def state(ref):
        if ref.lower() in open_keys:
            return {'kind': 'issue', 'state': 'open'}
        if ref not in cache:
            cache[ref] = target_state(ref, trusted)
        return cache[ref]

    return (graph_from(all_items, repo, state),
            [item['ref'] for item in all_items if not item['accepted']])


def graph(repo, settings=None, trusted=None, reads=None):
    return edges_and_withheld(repo, settings, trusted, reads)[0]


def circle_text(cycle, issues, private=False):
    """A cycle of `waiting_graph` as `<ref> -> <ref> -> <ref>`. `issues` is the graph's `issues`.
    `PRIVATE_REF` stands in place of the ref of a private issue, and of one that `issues` does not
    hold, unless `private` says that the text is for a private repository."""
    return ' -> '.join(
        ref if private or issues.get(ref.lower(), {}).get('private') is False else PRIVATE_REF
        for ref in cycle)


def waiting_order(issues, edges):
    """The waiting order and the circles of accepted issue dicts and `(blocker, blocked)` edges.

    Returns `(order, cycles)`: per lowercased ref, `{'own', 'level', 'behind', 'source',
    'started'}` from `order_of_work.places` as `waiting_graph` describes; and one tuple of display
    refs per strongly connected group of two or more issues and per self edge."""
    by_key = {}
    for issue in issues:
        if not issue.get('accepted'):
            continue
        by_key[issue['ref'].lower()] = issue
    adjacency = {key: set() for key in by_key}
    for blocker, blocked in edges:
        bkey, ckey = blocker.lower(), blocked.lower()
        if bkey in by_key and ckey in by_key:
            adjacency[bkey].add(ckey)
    adjacency = {key: sorted(targets) for key, targets in adjacency.items()}

    order = order_of_work.places(issues, edges)

    keys = sorted(by_key)
    reverse = {key: [] for key in keys}
    for key in keys:
        for target in adjacency[key]:
            reverse[target].append(key)
    finished, seen = [], set()
    for start in keys:
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, 0)]
        while stack:
            node, index = stack[-1]
            if index < len(adjacency[node]):
                nxt = adjacency[node][index]
                stack[-1] = (node, index + 1)
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append((nxt, 0))
            else:
                finished.append(node)
                stack.pop()
    groups, assigned = [], set()
    for start in reversed(finished):
        if start in assigned:
            continue
        assigned.add(start)
        group = {start}
        stack = [start]
        while stack:
            node = stack.pop()
            for nxt in reverse[node]:
                if nxt not in assigned:
                    assigned.add(nxt)
                    group.add(nxt)
                    stack.append(nxt)
        groups.append(group)

    def shortest_cycle(start, group):
        queue = [[start]]
        seen_nodes = {start}
        while queue:
            path = queue.pop(0)
            node = path[-1]
            for nxt in adjacency[node]:
                # a self edge is a cycle of its own, reported below
                if nxt not in group or nxt == node:
                    continue
                if nxt == start:
                    return path + [start]
                if nxt in seen_nodes:
                    continue
                seen_nodes.add(nxt)
                queue.append(path + [nxt])
        return [start]

    cycles = []
    for group in groups:
        if len(group) > 1:
            start = min(group)
            cycles.append(tuple(by_key[key]['ref'] for key in shortest_cycle(start, group)))
    for key in keys:
        if key in adjacency[key]:
            cycles.append((by_key[key]['ref'], by_key[key]['ref']))
    cycles.sort(key=lambda cycle: tuple(ref.lower() for ref in cycle))
    return order, cycles


def waiting_graph(settings, trusted=None, run=gh):
    """The open issues of the trusted organizations and their waiting order and circles.

    Returns `{'issues': ..., 'order': ..., 'cycles': ..., 'edges': ...}` as the module docstring
    describes; `edges` is the sorted list of `(blocker, blocked, native)` triples, `native` true
    when a native `blockedBy` link states the edge, also when a `Blocked-by:` or `Blocks:` line
    states it too, and false when only a text line states it.
    Raises `Failure` when the answer is malformed, has more open issues than GitHub search
    returns, or the distinct issues read over all pages are not the `total` of the search;
    an incomplete graph says `the waiting graph is incomplete: <seen> of <count> open issues`."""
    def malformed():
        return Failure('the waiting graph is malformed')

    if trusted is None:
        trusted = trust.load_trust(settings, run=run)
    organizations = sorted(settings['trust']['organizations'])
    text = 'is:issue is:open ' + ' '.join(f'org:{name}' for name in organizations)
    try:
        total, raw = rest_search_issues(text, run)
    except Failure as err:
        if str(err) == 'the issue search is malformed':
            raise malformed()
        raise
    if total > 1000:
        raise Failure('the waiting graph has more open issues than GitHub search returns')
    private = {}
    for organization in organizations:
        out = run('api', '--paginate', '--slurp',
                  f'orgs/{organization}/repos?type=all&per_page=100')
        try:
            pages = json.loads(out or '[]')
        except ValueError:
            raise malformed()
        if not isinstance(pages, list):
            raise malformed()
        for page in pages:
            if not isinstance(page, list):
                raise malformed()
            for repo in page:
                if (not isinstance(repo, dict) or not isinstance(repo.get('full_name'), str)
                        or not isinstance(repo.get('private'), bool)):
                    raise malformed()
                private[repo['full_name']] = repo['private']
    issues, native, seen, need = {}, {}, set(), []
    for node in raw:
        if not isinstance(node, dict):
            raise malformed()
        number = node.get('number')
        state = node.get('state')
        title = node.get('title')
        name = _rest_repo_name(node)
        if (type(number) is not int or not isinstance(state, str)
                or not isinstance(title, str) or not isinstance(name, str)
                or name not in private or not isinstance(private[name], bool)):
            raise malformed()
        seen.add((name, number))
        if state.upper() != 'OPEN':
            continue
        try:
            issue = triage._issue_from_rest(node)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise malformed()
        ref = f'{name}#{number}'
        issue.update({'ref': ref, 'repository': name,
                      'private': private[name], 'number': number,
                      'accepted': triage.issue_accepted(name, issue, trusted, run=run)})
        key = ref.lower()
        issues[key] = issue
        native[key] = []
        summary = node.get('issue_dependencies_summary') or {}
        count = summary.get('blocked_by') if isinstance(summary, dict) else None
        if type(count) is int and count > 0:
            need.append(ref)
    if len(seen) != total:
        raise Failure(f'the waiting graph is incomplete: {len(seen)} of {total} open issues')
    pending_refs = need
    for query in blocked_by_query(pending_refs):
        chunk = pending_refs[:100]
        pending_refs = pending_refs[100:]
        out = run('api', 'graphql', '-f', 'query=' + query)
        try:
            data = json.loads(out)['data']
        except (ValueError, KeyError, TypeError):
            raise malformed()
        if not isinstance(data, dict):
            raise malformed()
        repos = []
        for ref in chunk:
            repo = ref.partition('#')[0]
            if repo not in repos:
                repos.append(repo)
        for index, repo in enumerate(repos):
            repository = data.get(f'r{index}')
            if not isinstance(repository, dict):
                raise malformed()
            for ref in chunk:
                if ref.partition('#')[0] != repo:
                    continue
                number = int(ref.partition('#')[2])
                node = repository.get(f'i{number}')
                if not isinstance(node, dict):
                    raise malformed()
                blocked = node.get('blockedBy')
                if (not isinstance(blocked, dict) or type(blocked.get('totalCount')) is not int
                        or not isinstance(blocked.get('nodes'), list)
                        or blocked['totalCount'] > len(blocked['nodes'])):
                    raise malformed()
                targets = []
                for target in blocked['nodes']:
                    if not isinstance(target, dict):
                        raise malformed()
                    target_repository = target.get('repository')
                    if (type(target.get('number')) is not int
                            or not isinstance(target.get('state'), str)
                            or not isinstance(target_repository, dict)
                            or not isinstance(target_repository.get('nameWithOwner'), str)):
                        raise malformed()
                    if target['state'] == 'OPEN':
                        targets.append(
                            f"{target_repository['nameWithOwner']}#{target['number']}")
                key = ref.lower()
                native[key] = targets
                issues[key]['blockedBy'] = {'nodes': [
                    {'state': target.get('state'), 'url': None}
                    for target in blocked['nodes']]}
    accepted = {key: issue for key, issue in issues.items() if issue['accepted']}
    raw_edges = {}
    for key, issue in accepted.items():
        for target in native.get(key, ()):
            tkey = target.lower()
            if tkey in accepted:
                raw_edges[(accepted[tkey]['ref'], issue['ref'])] = True
        for kind, target in refs(issue.get('body') or '', issue['repository']):
            blocker, blocked = edge(issue['ref'], kind, target)
            bkey, ckey = blocker.lower(), blocked.lower()
            if bkey in accepted and ckey in accepted:
                raw_edges.setdefault((accepted[bkey]['ref'], accepted[ckey]['ref']), False)
    order, cycles = waiting_order(list(issues.values()), list(raw_edges))
    return {'issues': issues, 'order': order, 'cycles': cycles,
            'edges': sorted((blocker, blocked, is_native)
                            for (blocker, blocked), is_native in raw_edges.items())}

def closing_issues(ref):
    """The issue refs a pull request closes."""
    owner_repo, _, number = ref.partition('#')
    out = gh('pr', 'view', number, '-R', owner_repo, '--json', 'closingIssuesReferences')
    data = json.loads(out or '{}')
    found = set()
    for node in data.get('closingIssuesReferences') or []:
        target = normalize((node or {}).get('url') or '', owner_repo)
        if target:
            found.add(target)
    return sorted(found)


def migrate_targets(value, repo):
    """The target refs a migration line names, or [] when any part is not a target.

    `migrate` rewrites text, so it is stricter than `refs`: every part must be a full target, and
    a line with a word or anything else beside its targets is left byte for byte."""
    targets = []
    for part in re.split(r'[,\s]+', value):
        part = part.strip('.,;:')
        if not part:
            continue
        if not (FULL.fullmatch(part) or HASH.fullmatch(part)):
            return []
        targets.append(normalize(part, repo))
    return targets


def add_native(repo, number, target):
    """Add a native dependency from item `number` on `target`."""
    owner_repo, _, target_number = target.partition('#')
    gh('issue', 'edit', str(number), '-R', repo, '--add-blocked-by',
       f'https://github.com/{owner_repo}/issues/{target_number}')


def migrate(repo, settings, dry_run=False):
    """Convert dependency lines to native edges, and clear merged or completed blockers."""
    trusted = trust.load_trust(settings, run=gh)
    listed = json.loads(gh('issue', 'list', '-R', repo, '--state', 'open', '--json',
                           'number,author', '--limit', '1000') or '[]')
    authors = {issue.get('number'): issue for issue in listed}
    all_items = [item for item in items(repo, settings, trusted)
                 if item['kind'] == 'issue']
    cache = {}

    def state(ref):
        if ref not in cache:
            cache[ref] = target_state(ref, trusted)
        return cache[ref]

    def cleared_record(target):
        reason = clear_reason(state(target))
        if reason is None:
            return {'op': 'kept', 'target': target}
        return {'op': 'cleared', 'target': target,
                'comment': f'Dependency cleared: {target} ({reason})'}

    counts = {'native': 0, 'cleared': 0, 'kept': 0}
    for item in sorted(all_items, key=lambda each: each['number']):
        number = item['number']
        ref = item['ref']
        lines = item['body'].split('\n')
        matched = []
        for index, line in enumerate(lines):
            m = MIGRATE_LINE.match(line)
            if not m:
                continue
            targets = migrate_targets(m.group(3), repo)
            if targets:
                matched.append((index, m.group(1), m.group(2), targets))
        author = authors.get(number)
        if author is None or not triage.issue_author_trusted(author, trusted):
            if matched:
                print(f'{ref} untrusted intake')
            continue
        native = list(item['blocked_by'])
        first = {}
        seq = []
        planned = []

        for index, prefix, keyword, targets in matched:
            for target in targets:
                if target in first:
                    continue
                is_by = bool(re.fullmatch(r'blocked[- ]by', keyword, re.I))
                to_itself = target.casefold() == ref.casefold()
                kind = state(target).get('kind') if is_by and not to_itself else None
                if is_by and kind == 'issue':
                    record = {'op': 'native', 'target': target,
                              'add': target not in native}
                    if record['add']:
                        native.append(target)
                        planned.append(target)
                    first[target] = record
                    seq.append(record)
                elif is_by and kind == 'pull-request':
                    closes = [closing for closing in closing_issues(target)
                              if closing.casefold() != ref.casefold()]
                    if closes:
                        record = {'op': 'moved', 'target': target, 'closers': []}
                        first[target] = record
                        seq.append(record)
                        for closing in closes:
                            if closing in first:
                                record['closers'].append(closing)
                                continue
                            add = closing not in native
                            if add:
                                native.append(closing)
                                planned.append(closing)
                            child = {'op': 'native', 'target': closing, 'add': add}
                            first[closing] = child
                            seq.append(child)
                            record['closers'].append(closing)
                    else:
                        record = cleared_record(target)
                        first[target] = record
                        seq.append(record)
                else:
                    record = cleared_record(target)
                    first[target] = record
                    seq.append(record)

        def planned_removed(record):
            if record['op'] in ('native', 'cleared'):
                return True
            if record['op'] == 'kept':
                return False
            return all(first[closing]['op'] != 'kept' for closing in record['closers'])

        planned_write = any(planned_removed(record) for record in seq)
        if planned_write:
            out = gh('issue', 'view', str(number), '-R', repo, '--json', 'body')
            current = json.loads(out or '{}').get('body') or ''
            if current != item['body']:
                print(f'{ref} skipped body changed')
                continue
        added = set()
        for target in planned:
            if dry_run:
                added.add(target)
                continue
            try:
                add_native(repo, number, target)
            except Failure as err:
                print(f'deps.py: {ref}: add {target} refused: {err}', file=sys.stderr)
                first[target].update(cleared_record(target))
                continue
            added.add(target)
        for record in seq:
            if record['op'] == 'native':
                record['removed'] = (not record['add']) or record['target'] in added
            elif record['op'] == 'cleared':
                record['removed'] = True
            else:
                record['removed'] = False
        for record in seq:
            if record['op'] == 'moved':
                record['removed'] = all(first[closing]['removed']
                                        for closing in record['closers'])
        new_lines = []
        insert_at = None
        deleted = False
        by_line = {index: (prefix, keyword, targets)
                   for index, prefix, keyword, targets in matched}
        for index, line in enumerate(lines):
            if index not in by_line:
                new_lines.append(line)
                continue
            prefix, keyword, targets = by_line[index]
            removed = [first[target]['removed'] for target in targets]
            if all(removed):
                if insert_at is None:
                    insert_at = len(new_lines)
                deleted = True
            elif any(removed):
                remaining = [target for target in targets if not first[target]['removed']]
                new_lines.append(f'{prefix}{keyword}: {", ".join(remaining)}')
            else:
                new_lines.append(line)
        new_body = '\n'.join(new_lines)
        if deleted and 'Dependencies' in triage.missing_fields(new_body):
            native_targets = list(item['blocked_by'])
            for target in planned:
                if target in added and target not in native_targets:
                    native_targets.append(target)
            kept_targets = [record['target'] for record in seq
                            if record['op'] == 'kept'
                            or (record['op'] == 'native' and not record['removed'])]
            if native_targets:
                field = f'Dependencies: {", ".join(native_targets)} (native)'
            elif kept_targets:
                field = f'Dependencies: {", ".join(kept_targets)}'
            else:
                field = 'Dependencies: none'
            new_lines.insert(insert_at, field)
            new_body = '\n'.join(new_lines)
        for record in seq:
            if record['op'] == 'moved':
                continue
            if record['op'] == 'native':
                if record['removed']:
                    print(f'{ref} native {record["target"]}')
                    counts['native'] += 1
                else:
                    print(f'{ref} kept {record["target"]}')
                    counts['kept'] += 1
            elif record['op'] == 'cleared':
                print(f'{ref} cleared {record["target"]}')
                counts['cleared'] += 1
            else:
                print(f'{ref} kept {record["target"]}')
                counts['kept'] += 1
        gone = {target for _, _, _, targets in matched for target in targets
                if first[target].get('removed')}
        for record in seq:
            if record['op'] == 'moved' and record['removed']:
                gone.update(record['closers'])
        comments = [record['comment'] for record in seq
                    if record['op'] == 'cleared' and record['target'] in gone]
        if dry_run:
            continue
        for text in comments:
            gh('issue', 'comment', str(number), '-R', repo, '--body', text)
        if new_body != item['body']:
            gh('issue', 'edit', str(number), '-R', repo, '--body-file', '-',
               input_text=new_body)
    print(f'migrate: {counts["native"]} native, {counts["cleared"]} cleared, '
          f'{counts["kept"]} kept')
    return 0


def pull_request_trusted(pull, repo, trusted):
    """True when the pull request is `repo`'s own, or its author is trusted as
    `trust.closer_trusted` states for its repository; `Failure` when the author cannot be read.
    Name: provisional, minted 2026-12-30 (UTC) by lane/1026-trusted-author in
    nifeos/agent_workflow#1026."""
    source = pull['repository']['nameWithOwner']
    same = source.lower() == repo.lower()
    if same and pull.get('isCrossRepository') is False:
        return True
    if 'author' in pull and pull['author'] is None:
        return False
    author = pull.get('author')
    login = triage.author_login(author) if isinstance(author, dict) else None
    if not isinstance(login, str) or not login:
        raise Failure(f'{source}#{pull["number"]}: the author cannot be read')
    return trust.closer_trusted(login, source, trusted)


def refused_by(pull, repo, number, trusted):
    """The line by which a cross-referencing pull request refuses issue `number` of `repo`, or
    None."""
    state = pull.get('state')
    body = pull.get('body') or ''
    if state not in ('OPEN', 'MERGED') or not body.startswith('**Lane:**'):
        return None
    source = pull['repository']['nameWithOwner']
    same = source.lower() == repo.lower()
    named = f'(?:{re.escape(repo)}){"?" if same else ""}'
    line = f'{source}#{pull["number"]} {state}'
    part = bool(re.search(rf'(?:^|[^\w])Part\s+of\s+{named}#{number}\b', body, re.I))
    branch = (state == 'OPEN' and same
              and (pull.get('headRefName') or '').startswith(f'lane/{number}-'))
    if not part and not branch:
        return None
    if not pull_request_trusted(pull, repo, trusted):
        return None
    if part:
        return line
    return f'{line} (branch)'


def refusals_query(numbers):
    """One GraphQL query of test 4 for `numbers`, each an alias `i<N>`."""
    aliases = ' '.join(f'i{int(number)}:issue(number:{int(number)}){{...refusals}}'
                       for number in numbers)
    return ('query($owner:String!,$name:String!){repository(owner:$owner,name:$name){'
            + aliases + '}} fragment refusals on Issue{' + REFUSALS_FIELDS + '}')


def refusals_multi_query(by_repo):
    """One GraphQL query of test 4 for a mapping of repository to numbers, each repository an
    alias `r<k>` and each issue inside it `i<N>`, with the fragment of `refusals_query`."""
    aliases = []
    for index, repo in enumerate(sorted(by_repo)):
        owner, _, name = repo.partition('/')
        numbers = ' '.join(
            f'i{int(number)}:issue(number:{int(number)}){{...refusals}}'
            for number in by_repo[repo])
        aliases.append(
            f'r{index}:repository(owner: "{owner}", name: "{name}") {{ {numbers} }}')
    return ('query { ' + ' '.join(aliases) + ' } fragment refusals on Issue{'
            + REFUSALS_FIELDS + '}')


def refusals_many_from(answer, by_repo, trusted):
    """`{repo: {number: pairs}}` of test 4 from the answer of `refusals_multi_query`; `Failure`
    with the message of `refusals_from` when an issue is malformed."""
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get('data'), dict):
        first_repo = sorted(by_repo)[0] if by_repo else ''
        first_number = (by_repo[first_repo][0] if by_repo and by_repo[first_repo] else 0)
        raise Failure(f'{first_repo}#{first_number}: the read of test 4 is malformed')
    data = answer['data']
    found = {}
    for index, repo in enumerate(sorted(by_repo)):
        repository = data.get(f'r{index}')
        if not isinstance(repository, dict):
            numbers = by_repo[repo]
            number = numbers[0] if numbers else 0
            raise Failure(f'{repo}#{number}: the read of test 4 is malformed')
        found[repo] = {}
        for number in by_repo[repo]:
            found[repo][number] = refusals_from(
                repository.get(f'i{int(number)}'), repo, number, trusted)
    return found


def refusals_from(issue, repo, number, trusted):
    """What refuses issue `number` of `repo` a new lane from the `issue` object of a test 4
    answer, as `(line, merged_at)` pairs; `Failure` when it is malformed."""
    malformed = f'{repo}#{number}: the read of test 4 is malformed'
    if not isinstance(issue, dict):
        raise Failure(malformed)
    if 'state' in issue and not isinstance(issue['state'], str):
        raise Failure(malformed)
    try:
        lists = [issue[key]['nodes'] for key in
                 ('blockedBy', 'closedByPullRequestsReferences', 'timelineItems')]
    except (KeyError, TypeError):
        raise Failure(malformed)
    if not all(isinstance(nodes, list) for nodes in lists):
        raise Failure(malformed)
    blockers, closers, events = lists
    if not all(isinstance(node, dict) and isinstance(node.get('state'), str)
               for node in (*blockers, *closers)):
        raise Failure(malformed)
    reopened = []
    for event in events:
        if isinstance(event, dict) and event.get('__typename') == 'ReopenedEvent':
            if not isinstance(event.get('createdAt'), str):
                raise Failure(malformed)
            reopened.append(event['createdAt'])
    latest = max(reopened) if reopened else None

    def closes(node):
        try:
            if node['state'] == 'OPEN':
                return pull_request_trusted(node, repo, trusted)
            if node['state'] != 'MERGED':
                return False
            source = node['repository']['nameWithOwner']
            if source.lower() != repo.lower():
                if not pull_request_trusted(node, repo, trusted):
                    return False
            merged_at = node.get('mergedAt')
            return not (issue.get('state') == 'OPEN' and isinstance(merged_at, str)
                        and latest is not None and latest >= merged_at)
        except (AttributeError, KeyError, TypeError):
            raise Failure(malformed)

    found = [('blockedBy', None) for node in blockers if node['state'] == 'OPEN']
    found += [('closedBy', None) for node in closers if closes(node)]
    return found + lane_refusals(repo, number, events, trusted)


def lane_refusals(repo, number, events, trusted):
    """The `(line, merged_at)` pairs of the lane pull requests among the `events` of issue
    `number` of `repo`, as `read_refusals` gives them, in event order; a line appears once."""
    lanes = []
    for event in events:
        pull = (event or {}).get('source')
        if pull:
            line = refused_by(pull, repo, number, trusted)
            if line and line not in [seen for seen, _ in lanes]:
                merged_at = pull.get('mergedAt')
                if pull.get('state') != 'MERGED' or not isinstance(merged_at, str):
                    merged_at = None
                lanes.append((line, merged_at))
    return lanes


def read_refusals(repo, number, run=None, trusted=None):
    """What refuses issue `number` of `repo` a new lane, as `(line, merged_at)` pairs; `merged_at`
    is the `mergedAt` of a merged lane pull request, else None."""
    if trusted is None:
        trusted = trust.load_trust(config.load(), run=run or gh)
    owner, _, name = repo.partition('/')
    out = (run or gh)('api', 'graphql', '-f', f'owner={owner}', '-f', f'name={name}',
                      '-F', f'number={number}', '-f', f'query={REFUSALS_QUERY}')
    try:
        issue = json.loads(out)['data']['repository']['issue']
    except (ValueError, KeyError, TypeError):
        raise Failure(f'{repo}#{number}: the read of test 4 is malformed')
    return refusals_from(issue, repo, number, trusted)


def read_refusals_of(repo, numbers, run=None, trusted=None):
    """What refuses each of `numbers` of `repo`, as a dict from each number to the pairs
    `read_refusals` gives; `REFUSALS_TOGETHER` in one call, cut in halves when a call raises."""
    if trusted is None:
        trusted = trust.load_trust(config.load(), run=run or gh)
    found = {}
    numbers = list(numbers)
    for start in range(0, len(numbers), REFUSALS_TOGETHER):
        found.update(read_refusals_slice(repo, numbers[start:start + REFUSALS_TOGETHER], run,
                                         trusted))
    return found


def read_refusals_slice(repo, numbers, run=None, trusted=None):
    """`read_refusals_of` for one slice of at most `REFUSALS_TOGETHER` numbers."""
    if trusted is None:
        trusted = trust.load_trust(config.load(), run=run or gh)
    if len(numbers) == 1:
        return {numbers[0]: read_refusals(repo, numbers[0], run, trusted)}
    try:
        owner, _, name = repo.partition('/')
        out = (run or gh)('api', 'graphql', '-f', f'owner={owner}', '-f', f'name={name}',
                          '-f', f'query={refusals_query(numbers)}')
        try:
            repository = json.loads(out)['data']['repository']
        except (ValueError, KeyError, TypeError):
            raise Failure(f'{repo}#{numbers[0]}: the read of test 4 is malformed')
        if not isinstance(repository, dict):
            raise Failure(f'{repo}#{numbers[0]}: the read of test 4 is malformed')
        return {number: refusals_from(repository.get(f'i{int(number)}'), repo, number, trusted)
                for number in numbers}
    except Failure:
        middle = len(numbers) // 2
        found = read_refusals_slice(repo, numbers[:middle], run, trusted)
        found.update(read_refusals_slice(repo, numbers[middle:], run, trusted))
        return found


def read_refusals_many(by_repo, run=None, trusted=None):
    """`{repo: {number: pairs}}` of test 4 for a mapping of repository to numbers, one query per
    100 issue aliases, cutting a failed query in halves as `read_refusals_slice` does."""
    if trusted is None:
        trusted = trust.load_trust(config.load(), run=run or gh)
    items = [(repo, number) for repo in sorted(by_repo) for number in by_repo[repo]]

    def read(part):
        if not part:
            return {}
        chunk = {}
        for repo, number in part:
            chunk.setdefault(repo, []).append(number)
        try:
            out = (run or gh)('api', 'graphql', '-f', 'query=' + refusals_multi_query(chunk))
            return refusals_many_from(out, chunk, trusted)
        except Failure:
            if len(part) == 1:
                raise
            middle = len(part) // 2
            found = read(part[:middle])
            for repo, numbers in read(part[middle:]).items():
                found.setdefault(repo, {}).update(numbers)
            return found

    found = {}
    for start in range(0, len(items), 100):
        for repo, numbers in read(items[start:start + 100]).items():
            found.setdefault(repo, {}).update(numbers)
    return found


def refusals(repo, number, run=None, trusted=None):
    """What refuses issue `number` of `repo` a new lane, one string each."""
    return [line for line, _ in read_refusals(repo, number, run, trusted)]


def merged_parts(found, organizations):
    """The merged lane pull requests of `read_refusals`' pairs, as `<owner>/<repo>#<M>`, when
    nothing else refuses the issue and each owner is in `organizations`; else []."""
    trusted = {name.lower() for name in organizations}
    refs = [line.split()[0] for line, _ in found]
    for ref, (_, merged_at) in zip(refs, found):
        if merged_at is None or ref.split('/')[0].lower() not in trusted:
            return []
    return refs


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('graph', 'check', 'migrate', 'refusals'))
    parser.add_argument('repo')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    issue_ref = ISSUE_REF.fullmatch(args.repo)
    if ((args.dry_run and args.command != 'migrate')
            or (args.command == 'refusals' and (args.json or not issue_ref))):
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        settings = config.load()
        if args.command == 'migrate':
            return migrate(args.repo, settings, dry_run=args.dry_run)
        if args.command == 'refusals':
            trusted = trust.load_trust(settings, run=gh)
            found = refusals(issue_ref.group(1), int(issue_ref.group(2)), trusted=trusted)
            print('\n'.join(found) if found else f'{args.repo} clear')
            return 0
        trusted = trust.load_trust(settings, run=gh)
        open_refs = set()
        all_items = items(args.repo, settings, trusted, open_refs=open_refs)
        open_refs.update(item['ref'] for item in all_items)
        open_keys = {ref.lower() for ref in open_refs}
        withheld = [item['ref'] for item in all_items if not item['accepted']]
        cache = {}

        def state(ref):
            if ref.lower() in open_keys:
                return {'kind': 'issue', 'state': 'open'}
            if ref not in cache:
                cache[ref] = target_state(ref, trusted)
            return cache[ref]

        edges, cleared = split_graph(all_items, args.repo, state)
        if args.command == 'graph':
            if args.json:
                print(json.dumps([{'blocker': a, 'blocked': b} for a, b in edges], indent=2))
            else:
                for blocker, blocked in edges:
                    print(f'{blocker} -> {blocked}')
                for ref in withheld:
                    print(f'{ref} untrusted intake')
            return 0
        open_items = {item['ref'] for item in all_items}
        problems = []
        external = set()
        for blocker, blocked in edges:
            if blocker == blocked:
                problems.append(f'self edge: {blocker}')
            for ref in (blocker, blocked):
                owner_repo, _, number = ref.partition('#')
                if owner_repo != args.repo:
                    external.add(ref)
                    continue
                if ref not in open_items:
                    problems.append(f'dangling: {ref} is not open')
        for ref in withheld:
            print(f'{ref} untrusted intake')
        for ref in sorted(external):
            print(f'external: {ref} (not checked)')
        for line in cleared:
            print(line)
        for blocker, blocked in edges:
            if closed_by_another(state(blocker)):
                print(f'closed by another account: {blocker} -> {blocked}')
        for problem in sorted(set(problems)):
            print(problem)
        if problems:
            return 1
        print(f'deps: {len(edges)} edges, no dangling target in {args.repo}')
        return 0
    except Failure as err:
        print(f'deps.py: {err}', file=sys.stderr)
        return 1


def selftest():
    saved = trust.acceptance
    try:
        return selftest_body()
    finally:
        trust.acceptance = saved


def selftest_body():
    settings = config.load(env={})
    verdicts = {}
    fail_numbers = set()
    projections = []

    def fake_acceptance(repo, found, trusted, run=gh):
        projections.append(found)
        if found['number'] in fail_numbers:
            raise Failure('acceptance read failed')
        return verdicts.get(found['number'], trust.Verdict(False, trust.NO_ACCEPTANCE))

    trust.acceptance = fake_acceptance
    prior_values = {
        'lease': {
            'repository': 'nifeos/agent_workflow',
            'label': 'repo-owners',
            'title': 'Repo owners: the single-threaded lease for each repository',
            'ttl_minutes': 240,
        },
        'outbox': {
            'repository': '',
            'approver': 'partsfoundry-smelter[bot]',
            'pending_label': 'outbound-pending',
            'sent_label': 'outbound-sent',
        },
        'labels': {
            'ready': ('triaged', 'agent-ready'),
            'primary_ready': 'triaged',
            'holds': ('needs-architect', 'needs-bench', 'needs-owner', 'needs-settings',
                      'batching'),
            'closed': ('wontfix', 'duplicate', 'invalid'),
            'ledger': 'repo-ledger',
            'ledger_title': 'Repo ledger',
            'ledger_description': 'The roadmap, dependencies and health of this repository.',
            'request': 'request',
            'request_description': 'A request from another repository of the project.',
            'ready_description':
                'Assessed, ordered and claimable unless a hold label says otherwise.',
        },
        'claim': {
            'command': 'script/claim',
        },
        'triage': {'budget': 10, 'age_hours': 24, 'host_days': 7},
        'governance': {
            'decision_maker': 'calef',
        },
        'trust': {
            'organizations': ('nifeos', 'partsfoundry'),
            'bots': ('dependabot[bot]', 'github-actions[bot]', 'nife-smelter[bot]',
                     'partsfoundry-smelter[bot]'),
            'review_bots': ('nifeos-reviewer[bot]',),
            'wait_bots': ('nifeos-agents[bot]',),
            'accepted_label': 'intake-accepted',
            'acceptance_not_before': '',
            'untrusted_role': 'intake',
            'untrusted_label': 'intake-untrusted',
            'label_writes_per_run': 30,
            'pull_request_reads_per_run': 20,
        },
        'models': {
            'routes': {
                'repo-owner': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'senior-engineer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'lane': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'pull-request-reviewer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'junior-engineer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'research-gatherer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'shepherd': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'technical-writer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
                'organization-steward': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            },
            'trailers': {
                'vercel/deepseek/deepseek-v4.1-flash-1214': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
                'vercel/deepseek/deepseek-v4.1-flash-1017': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
                'openrouter/deepseek/deepseek-v4.1-flash-1214': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
                'openrouter/deepseek/deepseek-v4.1-flash-1017': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
            },
            'capabilities': config.DEFAULTS['models']['capabilities'],
        },
    }
    without_ignore = dict(settings)
    without_ignore['labels'] = {k: v for k, v in settings['labels'].items() if k != 'ignore'}
    def rest_user(author):
        if not isinstance(author, dict):
            return None
        login = author.get('login')
        if author.get('is_bot') and isinstance(login, str) and login.startswith('app/'):
            return {'login': login[4:] + '[bot]', 'type': 'Bot'}
        return {'login': login, 'type': 'Bot' if author.get('is_bot') else 'User'}

    def rest_issue(repo, old, blockers=None):
        count = len((old.get('blockedBy') or {}).get('nodes') or [])
        if blockers is not None:
            count = blockers
        return {
            'number': old['number'], 'title': old.get('title') or f"issue {old['number']}",
            'body': old.get('body'), 'user': rest_user(old.get('author')),
            'labels': list(old.get('labels') or []), 'assignees': [],
            'created_at': old.get('createdAt', '2026-12-01T00:00:00Z'),
            'updated_at': old.get('updatedAt', '2026-12-01T00:00:00Z'),
            'state': 'open', 'status': None,
            'issue_field_values': [], 'sub_issues_summary': {'total': 0, 'completed': 0},
            'issue_dependencies_summary': {'blocked_by': count},
            'repository_url': f'https://api.github.com/repos/{repo}',
        }

    def rest_pull(repo, old):
        return {
            'number': old['number'], 'title': old.get('title') or f"pull {old['number']}",
            'body': old.get('body'), 'user': rest_user(old.get('author')),
            'labels': list(old.get('labels') or []), 'assignees': [],
            'created_at': old.get('createdAt', '2026-12-01T00:00:00Z'),
            'updated_at': old.get('updatedAt', '2026-12-01T00:00:00Z'),
            'state': 'open', 'pull_request': {},
            'repository_url': f'https://api.github.com/repos/{repo}',
        }

    def rest_adapter(fake):
        old_blockers = {}

        def wrapped(*args, input_text=None):
            if (args[:3] == ('api', '--paginate', '--slurp') and len(args) == 4
                    and args[3].startswith('repos/')):
                found = re.fullmatch(
                    r'repos/([^/]+/[^/]+)/issues\?state=open&per_page=100', args[3])
                if found:
                    repo = found[1]
                    issues = json.loads(fake(
                        'issue', 'list', '-R', repo, '--state', 'open', '--json',
                        'number,body,blockedBy,author,labels', '--limit', '1000') or '[]')
                    pulls = json.loads(fake(
                        'pr', 'list', '-R', repo, '--state', 'open', '--json',
                        'number,body,author,labels', '--limit', '1000') or '[]')
                    items = []
                    for one in issues:
                        nodes = (one.get('blockedBy') or {}).get('nodes') or []
                        old_blockers[(repo, one['number'])] = nodes
                        items.append(rest_issue(repo, one, len(nodes)))
                    for one in pulls:
                        items.append(rest_pull(repo, one))
                    return json.dumps([items])
            if args[:1] == ('api',) and len(args) == 2:
                found = re.fullmatch(
                    r'repos/([^/]+/[^/]+)/issues/([0-9]+)/dependencies/blocked_by', args[1])
                if found:
                    nodes = old_blockers.get((found[1], int(found[2])), [])
                    return json.dumps([
                        {'state': one.get('state'), 'html_url': one.get('url')}
                        for one in nodes if isinstance(one, dict)])
            return fake(*args) if input_text is None else fake(*args, input_text=input_text)

        return wrapped

    item_calls = []

    def fake_items_gh(*args, input_text=None):
        item_calls.append(args)
        if args[:3] == ('api', '--paginate', '--slurp'):
            return '[]'
        return '[]'

    member_calls = []

    def fake_members(*args):
        member_calls.append(args)
        return 'calef\n'

    trusted = trust.load_trust(settings, run=fake_members)
    reads = trust.ReadBudget(trusted)
    real_gh = globals()['gh']
    globals()['gh'] = fake_items_gh
    try:
        items('o/r', settings, trusted, reads)
    finally:
        globals()['gh'] = real_gh

    def with_gh(fake, thunk):
        real = globals()['gh']
        globals()['gh'] = rest_adapter(fake)
        try:
            return thunk()
        finally:
            globals()['gh'] = real

    def safe(thunk):
        try:
            return thunk()
        except Failure as err:
            return f'Failure: {err}'

    def error_of(thunk):
        try:
            return thunk()
        except Failure as err:
            return str(err)
        return None

    merged_reply = ('{"number": 4, "state": "closed", "closed_at": "2026-12-21T00:31:40Z", '
                    '"pull_request": {"merged_at": "2026-12-21T00:31:39Z"}}')
    completed_reply = ('{"number": 5, "state": "closed", "state_reason": "completed", '
                       '"closed_at": "2026-12-21T00:01:02Z", "closed_by": "calef"}')
    native_reply = ('[{"number": 2, "body": "", "author": {"login": "calef", "is_bot": false}, '
                    '"labels": [], "blockedBy": {"nodes": [{"id": "I_kwDOAAAA", '
                    '"number": 3, "state": "OPEN", "title": "a target", "url": '
                    '"https://github.com/o/r/issues/3"}], "totalCount": 1}}]')

    def not_found(*args):
        raise Failure('gh: Not Found (HTTP 404)')

    def fake_issue_list(*args):
        return native_reply if args[0] == 'issue' else '[]'

    state_calls = []

    def fake_state_gh(*args):
        state_calls.append(args)
        return ('{"state": "open", "state_reason": null, "closed_at": null, '
                '"pull_request": null}')

    def closed_reply(login):
        return json.dumps({'state': 'closed', 'state_reason': 'completed',
                           'closed_at': '2026-12-21T00:01:02Z', 'closed_by': login})

    def trusted_close(ref, login):
        found = error_of(lambda: with_gh(lambda *args: closed_reply(login),
                                         lambda: target_state(ref, trusted)))
        return found['trusted_close'] if isinstance(found, dict) else found

    def issue(number, body='', author='calef', labels=(), blocked_by=()):
        nodes = []
        for target in blocked_by:
            ref, state = target if isinstance(target, tuple) else (target, None)
            node = {'url': f'https://github.com/{ref.partition("#")[0]}'
                           f'/issues/{ref.partition("#")[2]}'}
            if state is not None:
                node['state'] = state
            nodes.append(node)
        return {'number': number, 'body': body,
                'author': {'login': author, 'is_bot': False} if author else None,
                'labels': [{'name': name} for name in labels],
                'blockedBy': {'nodes': nodes}}

    def pull(number, body='', author='calef', labels=()):
        return {'number': number, 'body': body,
                'author': {'login': author, 'is_bot': False} if author else None,
                'labels': [{'name': name} for name in labels]}

    def list_gh(issues=(), pulls=()):
        def fake(*args, input_text=None):
            if args[:2] == ('api', '--paginate'):
                return 'calef\n'
            if args[:2] == ('issue', 'list'):
                return json.dumps(list(issues))
            if args[:2] == ('pr', 'list'):
                return json.dumps(list(pulls))
            raise Failure(f'unexpected gh call: {args}')

        return fake

    def read_items(issues=(), pulls=(), budget=None):
        """The items one `items` call reads, and the projections the fake verdict recorded."""
        projections.clear()
        found = safe(lambda: with_gh(list_gh(issues, pulls),
                                     lambda: items('o/r', settings, trusted,
                                                   trust.ReadBudget(trusted)
                                                   if budget is None else budget)))
        return found, list(projections)

    def edges_of(all_items):
        """The active edges of an `items` result, or its `Failure` text unchanged."""
        if not isinstance(all_items, list):
            return all_items
        return graph_from(all_items, 'o/r', lambda ref: {'kind': 'issue', 'state': 'open'})

    def untrusted_gh(*args, input_text=None):
        """The gh `main` needs: member reads, both lists and the `o/r#2` state read."""
        if args[:2] == ('api', '--paginate'):
            return 'calef\n'
        if args[:2] == ('issue', 'list'):
            return json.dumps([issue(1, 'Blocked-by: #2, x/y#5'),
                               issue(2, 'Blocked-by: #3\nSECRET-BODY', author='stranger')])
        if args[:2] == ('pr', 'list'):
            return '[]'
        if args[:1] == ('api',):
            return json.dumps({'number': 2, 'state': 'open'})
        raise Failure(f'unexpected gh call: {args}')

    def run_main(argv, fake=untrusted_gh):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = with_gh(fake, lambda: main(argv))
        return code, out.getvalue().splitlines(), err.getvalue().splitlines()

    open_refs = set()
    two_blockers = safe(lambda: with_gh(
        list_gh([issue(2, blocked_by=[('o/r#3', 'OPEN'), ('o/r#4', 'CLOSED')])]),
        lambda: items('o/r', settings, trusted, trust.ReadBudget(trusted),
                      open_refs=open_refs)))

    open_calls = []

    def open_blocker_gh(*args, input_text=None):
        if args[:2] == ('api', '--paginate'):
            return 'calef\n'
        if args[:2] == ('issue', 'list'):
            return json.dumps([issue(1, 'Blocked-by: #3'),
                               issue(2, blocked_by=[('o/r#3', 'OPEN')]), issue(3)])
        if args[:2] == ('pr', 'list'):
            return '[]'
        open_calls.append(args)
        raise Failure(f'unexpected gh call: {args}')

    open_blocker_edges = safe(lambda: with_gh(
        open_blocker_gh, lambda: edges_and_withheld(
            'o/r', settings, trusted, trust.ReadBudget(trusted))))
    open_blocker_main = run_main(['graph', 'o/r'], open_blocker_gh)
    closed_calls = []

    def closed_blocker_gh(*args, input_text=None):
        if args[:2] == ('api', '--paginate'):
            return 'calef\n'
        if args[:2] == ('issue', 'list'):
            return json.dumps([issue(1, 'Blocked-by: #3'),
                               issue(2, blocked_by=[('o/r#3', 'CLOSED')])])
        if args[:2] == ('pr', 'list'):
            return '[]'
        if args[:1] == ('api',) and args[1].startswith('repos/o/r/issues/'):
            closed_calls.append(args)
            return closed_reply('calef')
        raise Failure(f'unexpected gh call: {args}')

    closed_blocker_edges = safe(lambda: with_gh(
        closed_blocker_gh, lambda: edges_and_withheld(
            'o/r', settings, trusted, trust.ReadBudget(trusted))))
    closed_edges_reads = [call[1] for call in closed_calls]
    closed_calls.clear()
    closed_check = run_main(['check', 'o/r'], closed_blocker_gh)
    closed_check_reads = [call[1] for call in closed_calls]

    cases = [
        ('normalize hash', normalize('#4', 'o/r'), 'o/r#4'),
        ('normalize full', normalize('o/r#5', 'x/y'), 'o/r#5'),
        ('normalize url', normalize('https://github.com/o/r/issues/6', 'x/y'), 'o/r#6'),
        ('blocked-by line', refs('Blocked-by: #4', 'o/r'), [('blocked-by', 'o/r#4')]),
        ('blocks line', refs('Blocks: x/y#5, #6', 'o/r'),
         [('blocks', 'x/y#5'), ('blocks', 'o/r#6')]),
        ('bullet line', refs('- Blocked by: #7', 'o/r'), [('blocked-by', 'o/r#7')]),
        ('blocked-by edge', edge('o/r#1', 'blocked-by', 'o/r#2'), ('o/r#2', 'o/r#1')),
        ('blocks edge', edge('o/r#1', 'blocks', 'o/r#2'), ('o/r#1', 'o/r#2')),
        ('prose is ignored', refs('This is blocked by nothing.', 'o/r'), []),
        ('blocked on line', refs('Blocked on: #4', 'o/r'), [('blocked-by', 'o/r#4')]),
        ('blocked on prose is ignored', refs('Blocked on: none. See #72.', 'o/r'), []),
        ('clears: merged pull request clears',
         clears({'kind': 'pull-request', 'state': 'closed',
                 'merged_at': '2026-12-21T00:31:39Z'}), True),
        ('clears: completed issue clears',
         clears({'kind': 'issue', 'state': 'closed', 'state_reason': 'completed',
                 'closed_at': '2026-12-21T00:01:02Z', 'trusted_close': True}), True),
        ('clears: not-planned issue blocks',
         clears({'kind': 'issue', 'state': 'closed', 'state_reason': 'not_planned',
                 'closed_at': '2026-12-20T00:00:00Z'}), False),
        ('clears: closed unmerged pull request blocks',
         clears({'kind': 'pull-request', 'state': 'closed', 'merged_at': None}), False),
        ('clear reason merged pull request',
         clear_reason({'kind': 'pull-request', 'merged_at': '2026-12-21T00:31:39Z'}),
         'merged 2026-12-21T00:31:39Z'),
        ('clear reason completed issue, by whether a trusted account closed it',
         [clear_reason({'kind': 'issue', 'state': 'closed', 'state_reason': 'completed',
                        'closed_at': '2026-12-21T00:01:02Z', **close})
          for close in ({'trusted_close': True}, {'trusted_close': False}, {})],
         ['completed 2026-12-21T00:01:02Z', None, None]),
        ('graph reads native edges',
         graph_from([{'ref': 'o/r#2', 'kind': 'issue', 'accepted': True, 'body': '',
                      'blocked_by': ['o/r#3']}], 'o/r',
                    lambda ref: {'kind': 'issue', 'state': 'open'}),
         [('o/r#3', 'o/r#2')]),
        ('graph reads text lines',
         graph_from([{'ref': 'o/r#1', 'kind': 'issue', 'accepted': True,
                      'body': 'Blocked-by: #2', 'blocked_by': []}], 'o/r',
                    lambda ref: {'kind': 'issue', 'state': 'open'}),
         [('o/r#2', 'o/r#1')]),
        ('graph drops a cleared edge',
         graph_from([{'ref': 'o/r#1', 'kind': 'issue', 'accepted': True,
                      'body': 'Blocked-by: #2', 'blocked_by': []}], 'o/r',
                    lambda ref: {'kind': 'pull-request', 'state': 'closed',
                                 'merged_at': '2026-12-21T00:31:39Z'}),
         []),
        ('split graph lists cleared edge',
         split_graph([{'ref': 'o/r#1', 'kind': 'issue', 'accepted': True,
                       'body': 'Blocked-by: #2', 'blocked_by': []}], 'o/r',
                     lambda ref: {'kind': 'pull-request', 'state': 'closed',
                                  'merged_at': '2026-12-21T00:31:39Z'}),
         ([], ['cleared: o/r#2 -> o/r#1 (merged 2026-12-21T00:31:39Z)'])),
        ('target state reads merged pull request',
         safe(lambda: with_gh(lambda *args: merged_reply, lambda: target_state('o/r#4', trusted))),
         {'kind': 'pull-request', 'state': 'closed', 'merged_at': '2026-12-21T00:31:39Z',
          'closed_at': '2026-12-21T00:31:40Z'}),
        ('target state reads completed issue',
         safe(lambda: with_gh(lambda *args: completed_reply,
                              lambda: target_state('o/r#5', trusted))),
         {'kind': 'issue', 'state': 'closed', 'state_reason': 'completed',
          'closed_at': '2026-12-21T00:01:02Z', 'merged_at': None, 'trusted_close': True}),
        ('target state reads an issue whose pull_request is null',
         safe(lambda: with_gh(fake_state_gh, lambda: target_state('o/r#8', trusted))),
         {'kind': 'issue', 'state': 'open', 'state_reason': None, 'closed_at': None,
          'merged_at': None, 'trusted_close': False}),
        ('target state reads with a filter', state_calls,
         [('api', 'repos/o/r/issues/8', '--jq',
           '{state, state_reason, closed_at, closed_by: .closed_by.login, pull_request}')]),
        ('target state trusts a close by who closed it',
         [trusted_close(ref, login) for ref, login in (
             ('o/r#9', 'calef'), ('o/r#9', 'nifeos-agents[bot]'),
             ('nifeos/r#9', 'nife-smelter[bot]'), ('o/r#9', 'stranger'), ('o/r#9', None),
             ('o/r#9', ['calef']))],
         [True, True, True, False, False, 'o/r#9: issue read is malformed']),
        ('target state treats 404 as missing',
         safe(lambda: with_gh(not_found, lambda: target_state('o/r#6', trusted))),
         {'kind': 'missing'}),
        ('target state refuses malformed reply',
         error_of(lambda: with_gh(lambda *args: '[1]', lambda: target_state('o/r#7', trusted))),
         'o/r#7: issue read is malformed'),
        ('items reads native edge nodes',
         safe(lambda: with_gh(fake_issue_list, lambda: items('o/r', settings, trusted,
                                                             trust.ReadBudget(trusted)))),
         [{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'accepted': True, 'body': '',
           'blocked_by': ['o/r#3']}]),
        ('items records only open native blockers in open_refs',
         (two_blockers, sorted(open_refs)),
         ([{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'accepted': True, 'body': '',
            'blocked_by': ['o/r#3', 'o/r#4']}], ['o/r#3'])),
        ('deps open blockers need no REST read',
         (open_blocker_edges, open_calls, open_blocker_main),
         (([('o/r#3', 'o/r#1'), ('o/r#3', 'o/r#2')], []), [],
          (0, ['o/r#3 -> o/r#1', 'o/r#3 -> o/r#2'], []))),
        ('deps a closed blocker reads REST and clears the edge',
         (closed_blocker_edges, closed_edges_reads, closed_check_reads, closed_check),
         (([], []), ['repos/o/r/issues/3'], ['repos/o/r/issues/3'],
          (0, ['cleared: o/r#3 -> o/r#1 (completed 2026-12-21T00:01:02Z)',
               'cleared: o/r#3 -> o/r#2 (completed 2026-12-21T00:01:02Z)',
               'deps: 0 edges, no dangling target in o/r'], []))),
        ('shipped config equals defaults', settings, config.DEFAULTS),
        ('shipped decision-maker', settings['governance']['decision_maker'], 'calef'),
        ('resolved config keeps prior values', without_ignore, prior_values),
        ('resolved config adds ignore default', settings['labels']['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('items reads the list by REST with pages of 100',
         [call for call in item_calls if call[:3] == ('api', '--paginate', '--slurp')],
         [('api', '--paginate', '--slurp', 'repos/o/r/issues?state=open&per_page=100')]),
    ]

    def withheld_gh(*args, input_text=None):
        if args[:2] == ('issue', 'list'):
            return json.dumps([issue(1, 'Blocked-by: #3'),
                               issue(2, 'Blocked-by: #3', author='stranger')])
        if args[:2] == ('pr', 'list'):
            return '[]'
        return json.dumps({'number': 3, 'state': 'open'})

    def read_edges(function):
        return safe(lambda: with_gh(withheld_gh, lambda: function(
            'o/r', settings, trusted, trust.ReadBudget(trusted))))

    cases.append(('edges_and_withheld names the withheld issue, graph gives the edges alone',
                  (read_edges(edges_and_withheld), read_edges(graph)),
                  (([('o/r#3', 'o/r#1')], ['o/r#2']), [('o/r#3', 'o/r#1')])))
    secret_items, _ = read_items([issue(2, 'Blocked-by: #3\nSECRET-BODY', author='stranger',
                                        blocked_by=['o/r#9'])])
    cases.append((
        "deps withholds an unaccepted item's body and edges",
        (secret_items, edges_of(secret_items),
         graph_from([{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'accepted': False,
                      'body': 'Blocked-by: #3', 'blocked_by': ['o/r#9']}], 'o/r',
                    lambda ref: {'kind': 'issue', 'state': 'open'})),
        ([{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'accepted': False,
           'body': '', 'blocked_by': []}], [], [])))
    verdicts[2] = trust.Verdict(True, trust.ACCEPTED)
    labelled_items, labelled_seen = read_items([
        issue(2, 'Blocked-by: #3', author='stranger',
              labels=['intake-untrusted', 'intake-accepted'])])
    verdicts.clear()
    cases.append(('deps accepts an outside issue by verdict despite untrusted-intake label',
                  (labelled_items, edges_of(labelled_items), labelled_seen),
                  ([{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'accepted': True,
                     'body': 'Blocked-by: #3', 'blocked_by': []}],
                   [('o/r#3', 'o/r#2')],
                   [{'number': 2, 'author': 'stranger', 'author_type': 'User',
                     'labels': ['intake-accepted', 'intake-untrusted'],
                     'pull_request': False}])))
    refused_items, _ = read_items([issue(2, 'Blocked-by: #3', author='stranger',
                                         labels=['intake-accepted'])])
    cases.append(('deps refuses an outside issue with accepted label when the verdict refuses',
                  (refused_items, edges_of(refused_items)),
                  ([{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'accepted': False,
                     'body': '', 'blocked_by': []}], [])))
    pull_items, _ = read_items([], [pull(5, 'Blocked-by: #4', author='stranger')])
    verdicts[5] = trust.Verdict(True, trust.ACCEPTED)
    accepted_pull, pull_seen = read_items([], [pull(5, 'Blocked-by: #4', author='stranger')])
    verdicts.clear()
    cases.append(("deps withholds an unaccepted pull request's body",
                  (pull_items, edges_of(pull_items), edges_of(accepted_pull), pull_seen),
                  ([{'ref': 'o/r#5', 'number': 5, 'kind': 'pull-request', 'accepted': False,
                     'body': '', 'blocked_by': []}],
                   [], [('o/r#4', 'o/r#5')],
                   [{'number': 5, 'author': 'stranger', 'author_type': 'User', 'labels': [],
                     'pull_request': True}])))
    spent = trust.ReadBudget(trusted)
    spent.left = 0
    budget_items, budget_seen = read_items([], [pull(5, 'Blocked-by: #4', author='stranger')],
                                           budget=spent)
    cases.append(('deps withholds an outside pull request past the read budget',
                  (budget_items, budget_seen),
                  ([{'ref': 'o/r#5', 'number': 5, 'kind': 'pull-request', 'accepted': False,
                     'body': '', 'blocked_by': []}], [])))
    blocks_items, _ = read_items([issue(1)], [pull(2, 'Blocks: #1', author='stranger')])
    verdicts[2] = trust.Verdict(True, trust.ACCEPTED)
    accepted_blocks, _ = read_items([issue(1)], [pull(2, 'Blocks: #1', author='stranger')])
    verdicts.clear()
    blocks_pair = [
        {'ref': 'o/r#1', 'number': 1, 'kind': 'issue', 'accepted': True, 'body': '',
         'blocked_by': []},
        {'ref': 'o/r#2', 'number': 2, 'kind': 'pull-request', 'accepted': False,
         'body': 'Blocks: #1', 'blocked_by': []},
    ]
    hiding_blocks = graph_from(blocks_pair, 'o/r',
                               lambda ref: {'kind': 'issue', 'state': 'open'})
    blocks_pair[1]['accepted'] = True
    showing_blocks = graph_from(blocks_pair, 'o/r',
                                lambda ref: {'kind': 'issue', 'state': 'open'})
    cases.append(("deps drops an unaccepted item's Blocks line",
                  (edges_of(blocks_items), edges_of(accepted_blocks),
                   hiding_blocks, showing_blocks),
                  ([], [('o/r#2', 'o/r#1')], [], [('o/r#2', 'o/r#1')])))
    graph_out = run_main(['graph', 'o/r'])
    check_out = run_main(['check', 'o/r'])
    json_out = run_main(['graph', 'o/r', '--json'])
    printed = '\n'.join(graph_out[1] + check_out[1])
    cases.append(('deps graph prints a withheld item as untrusted intake',
                  (graph_out[0], graph_out[1], check_out[0], check_out[1],
                   'o/r#3' in printed or 'SECRET-BODY' in printed,
                   json_out[0], json.loads('\n'.join(json_out[1]))),
                  (0, ['o/r#2 -> o/r#1', 'x/y#5 -> o/r#1', 'o/r#2 untrusted intake'],
                   0, ['o/r#2 untrusted intake', 'external: x/y#5 (not checked)',
                       'deps: 2 edges, no dangling target in o/r'],
                   False, 0, [{'blocker': 'o/r#2', 'blocked': 'o/r#1'},
                              {'blocker': 'x/y#5', 'blocked': 'o/r#1'}])))
    fail_numbers.add(6)
    failed_items, _ = read_items([], [pull(6, 'Blocked-by: #4', author='stranger')])
    fail_numbers.clear()
    cases.append(('deps withholds on a trust failure',
                  (failed_items, edges_of(failed_items)),
                  ([{'ref': 'o/r#6', 'number': 6, 'kind': 'pull-request', 'accepted': False,
                     'body': '', 'blocked_by': []}], [])))

    read_members = []

    def trust_gh(*args, input_text=None):
        if args[:2] == ('api', '--paginate'):
            read_members.append(args)
            return 'calef\n'
        if args[:2] == ('issue', 'list'):
            return json.dumps([issue(1, 'Blocked-by: #2'),
                               issue(2, 'Blocked-by: #3', author='stranger')])
        if args[:2] == ('pr', 'list'):
            return '[]'
        if args[:1] == ('api',):
            return json.dumps({'number': 2, 'state': 'open'})
        raise Failure(f'unexpected gh call: {args}')

    read_members.clear()
    loaded_graph = safe(lambda: with_gh(trust_gh, lambda: graph('o/r')))
    loaded_reads = len(read_members)
    read_members.clear()
    given_graph = safe(lambda: with_gh(trust_gh, lambda: graph(
        'o/r', settings, trusted, trust.ReadBudget(trusted))))
    given_reads = len(read_members)
    cases.append(('deps graph loads trust only when not given it',
                  (loaded_graph, loaded_reads, given_graph, given_reads),
                  ([('o/r#2', 'o/r#1')], len(settings['trust']['organizations']),
                   [('o/r#2', 'o/r#1')], 0)))

    def closed_gh(body):
        """Issue 1 of `o/r` waits for `body`: `#3` was closed by a member, any other by a
        stranger."""
        def fake(*args, input_text=None):
            if args[:2] == ('api', '--paginate'):
                return 'calef\n'
            if args[:2] == ('issue', 'list'):
                return json.dumps([issue(1, body)])
            if args[:2] == ('pr', 'list'):
                return '[]'
            if args[:1] == ('api',):
                return closed_reply('calef' if args[1].endswith('/3') else 'stranger')
            raise Failure(f'unexpected gh call: {args}')

        return fake

    cases.append(('deps graph keeps the edge of a close by a stranger',
                  run_main(['graph', 'o/r'], closed_gh('Blocked-by: #2, #3')),
                  (0, ['o/r#2 -> o/r#1'], [])))
    cases.append(('deps check names a close by another account in this repository',
                  run_main(['check', 'o/r'], closed_gh('Blocked-by: #2, #3')),
                  (1, ['cleared: o/r#3 -> o/r#1 (completed 2026-12-21T00:01:02Z)',
                       'closed by another account: o/r#2 -> o/r#1',
                       'dangling: o/r#2 is not open'], [])))
    cases.append(('deps check names a close by another account elsewhere',
                  run_main(['check', 'o/r'], closed_gh('Blocked-by: x/y#5')),
                  (0, ['external: x/y#5 (not checked)',
                       'closed by another account: x/y#5 -> o/r#1',
                       'deps: 1 edges, no dangling target in o/r'], [])))

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[triage]\nbudget = 9\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': override_path})
        cases.append(('override triage budget', alt['triage']['budget'], 9))
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[triage]\nbudget = [\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))
        governance = os.path.join(tmp, 'governance.toml')
        with open(governance, 'w', encoding='utf-8') as f:
            f.write('[governance]\ndecision_maker = "nifeos/crate-maintainers"\n')
        cases.append(('alternate decision-maker loads',
                      config.load(env={'REPO_OWNER_CONFIG': governance})
                      ['governance']['decision_maker'],
                      'nifeos/crate-maintainers'))
        empty_governance = os.path.join(tmp, 'empty-governance.toml')
        with open(empty_governance, 'w', encoding='utf-8') as f:
            f.write('[governance]\ndecision_maker = ""\n')
        empty_error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': empty_governance})) or ''
        cases.append(('empty decision-maker refused',
                      empty_governance in empty_error
                      and 'decision_maker in [governance]' in empty_error
                      and 'non-empty string' in empty_error, True))
        wrong_governance = os.path.join(tmp, 'wrong-governance.toml')
        with open(wrong_governance, 'w', encoding='utf-8') as f:
            f.write('[governance]\ndecision_maker = 7\n')
        wrong_error = error_of(lambda: config.load(
            env={'REPO_OWNER_CONFIG': wrong_governance})) or ''
        cases.append(('non-string decision-maker refused',
                      wrong_governance in wrong_error
                      and 'decision_maker in [governance]' in wrong_error
                      and 'must be a string' in wrong_error, True))
    migration_issues = {
        1: '**Dependencies:** #2\nBlocked-by: #2\n',
        2: '',
        3: 'Blocked-by: o/r#10\n',
        4: 'Blocked-by: o/r#12\n',
        5: 'Blocked-by: o/r#13\n',
        6: 'Blocked-by: o/r#14\n',
        7: 'Blocked-by: #2\n',
        9: 'Customer: c\nDriver: d\nScope: s\nAcceptance: a\nBlocked-by: #2\nPriority: high\n',
        16: 'Blocked-by: o/r#12\n',
        18: 'Blocked-by: x/y#20, #2\n',
        19: 'Blocked-by: #10, #11\n',
        20: 'Blocked-by: #2\n',
        21: 'Blocked-by: #12\nBlocked on: #13\n',
        22: 'Blocked on: part 2 after #12 merges\n',
        23: 'Blocked-by: #2, and the names round\nBlocked-by: #2(later)\n',
        24: 'Blocked-by: #2\n',
        25: 'Blocked-by: #10\n',
        26: 'Blocked-by: #17\n',
        27: 'Blocked-by: x/y#5\n',
        28: 'Blocked-by: #30\n',
        29: 'Blocked-by: #31\n',
        32: 'Blocked-by: #11, #10\n',
        33: '- Blocked on: #12, #13.\n',
        34: 'Blocked-by: o/r#35\n',
        36: 'Blocked-by: o/r#37\n',
        38: 'Blocked-by: o/r#39\n',
        41: 'Blocked-by: o/r#41\n',
        42: 'Blocked-by: #2\n',
        43: 'Blocked-by: O/r#43\n',
        44: 'Blocked-by: #45\n',
        46: 'Blocked on: o/r#47\n',
    }
    migration_native = {7: 'https://github.com/o/r/issues/2',
                        25: 'https://github.com/o/r/issues/11'}
    migration_authors = {n: {'login': 'calef', 'is_bot': False}
                         for n in migration_issues if n != 24}
    migration_authors[20] = {'login': 'stranger', 'is_bot': False}
    migration_authors[42] = {'login': 'stranger', 'is_bot': False}
    reread_bodies = dict(migration_issues)
    reread_bodies[16] = 'Blocked-by: o/r#12\nEdited\n'
    target_replies = {
        'o/r#2': {'number': 2, 'state': 'open'},
        'o/r#10': {'number': 10, 'state': 'closed',
                   'closed_at': '2026-12-21T00:01:02Z',
                   'pull_request': {'merged_at': '2026-12-21T00:01:01Z'}},
        'o/r#11': {'number': 11, 'state': 'open'},
        'o/r#12': {'number': 12, 'state': 'closed',
                   'closed_at': '2026-12-21T00:31:40Z',
                   'pull_request': {'merged_at': '2026-12-21T00:31:39Z'}},
        'o/r#13': {'number': 13, 'state': 'closed',
                   'closed_at': '2026-12-20T00:00:00Z',
                   'pull_request': {'merged_at': None}},
        'o/r#14': {'number': 14, 'state': 'closed', 'state_reason': 'not_planned',
                   'closed_at': '2026-12-20T00:00:00Z'},
        'o/r#15': {'number': 15, 'state': 'closed', 'state_reason': 'completed',
                   'closed_at': '2026-12-21T00:01:02Z', 'closed_by': 'calef'},
        'o/r#17': {'number': 17, 'state': 'closed',
                   'closed_at': '2026-12-21T00:01:02Z',
                   'pull_request': {'merged_at': '2026-12-21T00:01:01Z'}},
        'o/r#30': {'number': 30, 'state': 'closed',
                   'closed_at': '2026-12-21T00:01:02Z',
                   'pull_request': {'merged_at': '2026-12-21T00:01:01Z'}},
        'o/r#31': {'number': 31, 'state': 'closed',
                   'closed_at': '2026-12-21T00:01:02Z',
                   'pull_request': {'merged_at': '2026-12-21T00:01:01Z'}},
        'o/r#35': {'number': 35, 'state': 'open', 'pull_request': {}},
        'o/r#37': {'number': 37, 'state': 'closed',
                   'closed_at': '2026-12-21T00:31:40Z',
                   'pull_request': {'merged_at': '2026-12-21T00:31:39Z'}},
        'o/r#39': {'number': 39, 'state': 'open', 'pull_request': {}},
        'o/r#41': {'number': 41, 'state': 'open'},
        'O/r#43': {'number': 43, 'state': 'open'},
        'o/r#45': {'number': 45, 'state': 'open', 'pull_request': {}},
        'o/r#47': {'number': 47, 'state': 'closed', 'state_reason': 'completed',
                   'closed_at': '2026-12-21T00:01:02Z', 'closed_by': 'stranger'},
        'x/y#20': {'number': 20, 'state': 'open'},
        'x/y#5': {'number': 5, 'state': 'closed', 'state_reason': 'completed',
                  'closed_at': '2026-12-21T00:01:02Z', 'closed_by': 'calef'},
    }
    closing_replies = {10: ['https://github.com/o/r/issues/11'],
                       17: ['https://github.com/x/y/issues/20'],
                       30: ['https://github.com/x/y/issues/20',
                            'https://github.com/x/y/issues/5'],
                       31: ['https://github.com/x/y/issues/5'], 12: [], 13: [],
                       35: ['https://github.com/o/r/issues/34'],
                       37: ['https://github.com/o/r/issues/36'],
                       39: ['https://github.com/o/r/issues/38',
                            'https://github.com/o/r/issues/40'],
                       45: ['https://github.com/O/r/issues/44']}
    refused_adds = ('https://github.com/x/y/issues/20',
                    'https://github.com/x/y/issues/5')
    record = {'writes': [], 'rereads': [], 'adds': []}

    def migration_gh(*args, input_text=None):
        if args[:2] == ('api', '--paginate'):
            return 'calef\n'
        if args[:2] == ('issue', 'list'):
            if 'number,author' in args:
                return json.dumps([{'number': n, 'author': migration_authors[n]}
                                   for n in sorted(migration_authors)])
            return json.dumps([
                {'number': n, 'body': body,
                 'author': migration_authors.get(n),
                 'labels': [{'name': 'intake-accepted'}] if n == 42 else [],
                 'blockedBy': {'nodes': ([{'url': migration_native[n]}]
                                         if n in migration_native else [])}}
                for n, body in sorted(migration_issues.items(),
                                       reverse=True)])
        if args[:2] == ('pr', 'list'):
            return json.dumps([{'number': 8, 'body': 'Blocked on: o/r#15\n',
                                'author': {'login': 'calef', 'is_bot': False},
                                'labels': []}])
        if args[:2] == ('issue', 'view'):
            number = int(args[2])
            record['rereads'].append(number)
            return json.dumps({'body': reread_bodies[number]})
        if args[:2] == ('pr', 'view'):
            return json.dumps({'closingIssuesReferences': [
                {'url': url} for url in closing_replies.get(int(args[2]), [])]})
        if args[:1] == ('api',):
            found = re.fullmatch(r'repos/([^/]+/[^/]+)/issues/([0-9]+)', args[1])
            ref = f'{found.group(1)}#{found.group(2)}'
            return json.dumps(target_replies[ref])
        if args[:2] in (('issue', 'edit'), ('issue', 'comment'),
                        ('pr', 'edit'), ('pr', 'comment')):
            record['writes'].append((args, input_text))
            if '--add-blocked-by' not in args:
                return ''
        if '--add-blocked-by' in args:
            url = args[args.index('--add-blocked-by') + 1]
            record['adds'].append((int(args[2]), url))
            if url in refused_adds:
                raise Failure('add refused')
            return ''
        raise Failure(f'unexpected gh call: {args}')

    def run_migration(dry_run=False):
        for key in record:
            record[key].clear()
        out = io.StringIO()
        err = io.StringIO()
        real = globals()['gh']
        globals()['gh'] = rest_adapter(migration_gh)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = migrate('o/r', settings, dry_run=dry_run)
        finally:
            globals()['gh'] = real
        return code, out.getvalue().splitlines(), err.getvalue().splitlines()

    migration_lines = [
        'o/r#1 native o/r#2',
        'o/r#3 native o/r#11',
        'o/r#4 cleared o/r#12',
        'o/r#5 kept o/r#13',
        'o/r#6 native o/r#14',
        'o/r#7 native o/r#2',
        'o/r#9 native o/r#2',
        'o/r#16 skipped body changed',
        'o/r#18 kept x/y#20',
        'o/r#18 native o/r#2',
        'o/r#19 native o/r#11',
        'o/r#21 cleared o/r#12',
        'o/r#21 kept o/r#13',
        'o/r#25 native o/r#11',
        'o/r#26 kept x/y#20',
        'o/r#27 cleared x/y#5',
        'o/r#28 kept x/y#20',
        'o/r#28 cleared x/y#5',
        'o/r#29 cleared x/y#5',
        'o/r#32 native o/r#11',
        'o/r#33 cleared o/r#12',
        'o/r#33 kept o/r#13',
        'o/r#34 kept o/r#35',
        'o/r#36 cleared o/r#37',
        'o/r#38 native o/r#40',
        'o/r#41 kept o/r#41',
        'o/r#42 untrusted intake',
        'o/r#43 kept O/r#43',
        'o/r#44 kept o/r#45',
        'o/r#46 kept o/r#47',
        'migrate: 10 native, 7 cleared, 11 kept',
    ]
    migration_adds = [
        (1, 'https://github.com/o/r/issues/2'),
        (3, 'https://github.com/o/r/issues/11'),
        (6, 'https://github.com/o/r/issues/14'),
        (9, 'https://github.com/o/r/issues/2'),
        (18, 'https://github.com/x/y/issues/20'),
        (18, 'https://github.com/o/r/issues/2'),
        (19, 'https://github.com/o/r/issues/11'),
        (26, 'https://github.com/x/y/issues/20'),
        (27, 'https://github.com/x/y/issues/5'),
        (28, 'https://github.com/x/y/issues/20'),
        (28, 'https://github.com/x/y/issues/5'),
        (29, 'https://github.com/x/y/issues/5'),
        (32, 'https://github.com/o/r/issues/11'),
        (38, 'https://github.com/o/r/issues/40'),
    ]
    migration_edits = [
        (1, '**Dependencies:** #2\n'),
        (3, 'Dependencies: o/r#11 (native)\n'),
        (4, 'Dependencies: none\n'),
        (6, 'Dependencies: o/r#14 (native)\n'),
        (7, 'Dependencies: o/r#2 (native)\n'),
        (9, 'Customer: c\nDriver: d\nScope: s\nAcceptance: a\n'
            'Dependencies: o/r#2 (native)\nPriority: high\n'),
        (18, 'Blocked-by: x/y#20\n'),
        (19, 'Dependencies: o/r#11 (native)\n'),
        (21, 'Dependencies: o/r#13\nBlocked on: #13\n'),
        (25, 'Dependencies: o/r#11 (native)\n'),
        (27, 'Dependencies: none\n'),
        (29, 'Dependencies: none\n'),
        (32, 'Dependencies: o/r#11 (native)\n'),
        (33, '- Blocked on: o/r#13\n'),
        (36, 'Dependencies: none\n'),
        (38, 'Dependencies: o/r#40 (native)\n'),
    ]
    cleared_comment = 'Dependency cleared: o/r#12 (merged 2026-12-21T00:31:39Z)'
    verdicts[42] = trust.Verdict(True, trust.ACCEPTED)
    code, lines, refused_errors = run_migration()
    writes = list(record['writes'])
    rereads = list(record['rereads'])
    adds = list(record['adds'])
    body_edits = [(int(args[2]), input_text) for args, input_text in writes
                  if args[:2] == ('issue', 'edit') and '--body-file' in args]
    migration_comments = [(int(args[2]), args[args.index('--body') + 1])
                          for args, _ in writes if args[:2] == ('issue', 'comment')]
    new_bodies = dict(body_edits)
    cases.append(('migrate returns 0', code, 0))
    cases.append(('migrate lines', lines, migration_lines))
    cases.append(('migrate native adds', adds, migration_adds))
    cases.append(('migrate body edits', body_edits, migration_edits))
    cases.append(('migrate comments', migration_comments,
                  [(4, cleared_comment), (21, cleared_comment),
                   (27, 'Dependency cleared: x/y#5 (completed 2026-12-21T00:01:02Z)'),
                   (29, 'Dependency cleared: x/y#5 (completed 2026-12-21T00:01:02Z)'),
                   (33, cleared_comment),
                   (36, 'Dependency cleared: o/r#37 (merged 2026-12-21T00:31:39Z)')]))
    cases.append(('migrate keeps Dependencies field',
                  triage.missing_fields(new_bodies.get(9)), []))
    cases.append(('migrate leaves pull requests alone',
                  (any(args[:1] == ('pr',) for args, _ in writes),
                   any('o/r#8' in line for line in lines),
                   8 in rereads), (False, False, False)))
    cases.append(('migrate re-reads only items with writes', rereads,
                  [1, 3, 4, 6, 7, 9, 16, 18, 19, 21, 25, 26, 27, 28, 29, 32, 33, 36, 38]))
    cases.append(('deps migrate withholds an unaccepted issue',
                  ([(args[2], args[:2]) for args, _ in writes if args[2] in ('20', '24')],
                   [n for n in (20, 24) if n in rereads],
                   [line for line in lines if 'o/r#20' in line or 'o/r#24' in line]),
                  ([], [], [])))
    cases.append(('deps migrate keeps its author gate for an accepted outside issue',
                  ([args[2] for args, _ in writes if args[2] == '42'], 42 in rereads,
                   'o/r#42 untrusted intake' in lines), ([], False, True)))
    four_writes = [args[1] for args, _ in writes if args[2] == '4']
    cases.append(('migrate comments before the body edit', four_writes,
                  ['comment', 'edit']))
    cases.append(('migrate reports a refused add', refused_errors, [
        'deps.py: o/r#18: add x/y#20 refused: add refused',
        'deps.py: o/r#26: add x/y#20 refused: add refused',
        'deps.py: o/r#27: add x/y#5 refused: add refused',
        'deps.py: o/r#28: add x/y#20 refused: add refused',
        'deps.py: o/r#28: add x/y#5 refused: add refused',
        'deps.py: o/r#29: add x/y#5 refused: add refused',
    ]))
    refused_error = io.StringIO()
    with contextlib.redirect_stderr(refused_error):
        refused = main(['graph', 'o/r', '--dry-run'])
    cases.append(('migrate dry run is refused elsewhere', refused, 2))
    dry_code, dry_lines, dry_errors = run_migration(dry_run=True)
    dry_writes = list(record['writes'])
    dry_rereads = list(record['rereads'])
    cases.append(('migrate dry run writes nothing', dry_writes, []))
    cases.append(('migrate dry run reports nothing refused', dry_errors, []))
    cases.append(('migrate dry run lines', dry_lines, [
        'o/r#1 native o/r#2',
        'o/r#3 native o/r#11',
        'o/r#4 cleared o/r#12',
        'o/r#5 kept o/r#13',
        'o/r#6 native o/r#14',
        'o/r#7 native o/r#2',
        'o/r#9 native o/r#2',
        'o/r#16 skipped body changed',
        'o/r#18 native x/y#20',
        'o/r#18 native o/r#2',
        'o/r#19 native o/r#11',
        'o/r#21 cleared o/r#12',
        'o/r#21 kept o/r#13',
        'o/r#25 native o/r#11',
        'o/r#26 native x/y#20',
        'o/r#27 native x/y#5',
        'o/r#28 native x/y#20',
        'o/r#28 native x/y#5',
        'o/r#29 native x/y#5',
        'o/r#32 native o/r#11',
        'o/r#33 cleared o/r#12',
        'o/r#33 kept o/r#13',
        'o/r#34 kept o/r#35',
        'o/r#36 cleared o/r#37',
        'o/r#38 native o/r#40',
        'o/r#41 kept o/r#41',
        'o/r#42 untrusted intake',
        'o/r#43 kept O/r#43',
        'o/r#44 kept o/r#45',
        'o/r#46 kept o/r#47',
        'migrate: 16 native, 4 cleared, 8 kept',
    ]))
    cases.append(('migrate dry run re-reads the same items', dry_rereads,
                  [1, 3, 4, 6, 7, 9, 16, 18, 19, 21, 25, 26, 27, 28, 29, 32, 33, 36, 38]))

    def author_field(author):
        if isinstance(author, dict) or author is None:
            return author
        return {'__typename': 'User', 'login': author}

    def cross(body, branch='lane/37-x', state='OPEN', repo='o/r', number=38, owned=True,
              fork=False, author='calef', omit_author=False):
        opening = f'**Lane:** `{branch}`\n\n' if owned else ''
        source = {'number': number, 'state': state, 'body': opening + body,
                  'headRefName': branch, 'isCrossRepository': fork,
                  'repository': {'nameWithOwner': repo}}
        if not omit_author:
            source['author'] = author_field(author)
        return {'source': source}

    def answer(events=(), blockers=(), closers=(), state='OPEN'):
        closer_nodes = []
        for node in closers:
            if not isinstance(node, dict):
                node = {'state': node}
            if 'repository' not in node:
                node = {'number': 38, 'isCrossRepository': False,
                        'repository': {'nameWithOwner': 'o/r'},
                        'author': {'__typename': 'User', 'login': 'calef'}, **node}
            closer_nodes.append(node)
        return {'state': state,
                'blockedBy': {'nodes': [{'state': s} for s in blockers]},
                'closedByPullRequestsReferences': {'nodes': closer_nodes},
                'timelineItems': {'nodes': list(events)}}

    def refusals_reply(events=(), **lists):
        return json.dumps({'data': {'repository': {'issue': answer(events, **lists)}}})

    refusal_calls = []

    def refusal_cli(issue_node, argv=('refusals', 'o/r#37'), failing=False):
        def fake(*args, input_text=None):
            refusal_calls.append(args)
            if args[:2] == ('api', '--paginate'):
                return 'calef\n'
            if failing:
                raise Failure('gh exited 1')
            return json.dumps({'data': {'repository': {'issue': issue_node}}})

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = with_gh(fake, lambda: main(list(argv)))
        return code, out.getvalue().splitlines(), err.getvalue().splitlines()

    def run_refusals(issue_node, argv=('refusals', 'o/r#37'), failing=False):
        code, out, _err = refusal_cli(issue_node, argv, failing)
        return code, out

    def printed(*events, **lists):
        return run_refusals(answer(events, **lists))

    clear = (0, ['o/r#37 clear'])
    cases.append(('refusals: a branch lane that refers to the issue',
                  printed(cross('Refs #37')), (0, ['o/r#38 OPEN (branch)'])))
    cases.append(('refusals sends variables in one call',
                  [call for call in refusal_calls if call[:2] == ('api', 'graphql')],
                  [('api', 'graphql', '-f', 'owner=o', '-f', 'name=r', '-F', 'number=37',
                    '-f', f'query={REFUSALS_QUERY}')]))
    cases.append(('refusals: no owner line', printed(cross('Refs #37', owned=False)), clear))
    cases.append(('refusals: a mention from another branch',
                  printed(cross('found in #37', branch='lane/40-y')), clear))
    cases.append(('refusals: a longer number in the branch',
                  printed(cross('Refs #37', branch='lane/370-x')), clear))
    cases.append(('refusals: a merged and a closed branch lane',
                  printed(cross('Refs #37', state='MERGED'),
                          cross('Refs #37', state='CLOSED', number=39)), clear))
    cases.append(('refusals: a branch lane of another repository',
                  printed(cross('Refs o/r#37', repo='x/y')), clear))
    cases.append(('refusals: two events print one line',
                  printed(cross('Refs #37'), cross('Refs #37')),
                  (0, ['o/r#38 OPEN (branch)'])))
    cases.append(('refusals: wrapped Part of, open and merged',
                  printed(cross('Part\nof #37', branch='lane/40-y'),
                          cross('Part\nof #37', branch='lane/41-z', state='MERGED', number=39)),
                  (0, ['o/r#38 OPEN', 'o/r#39 MERGED'])))
    cases.append(('refusals: Part of wins over the branch', printed(cross('Part of #37')),
                  (0, ['o/r#38 OPEN'])))
    cases.append(('refusals: a bare Part of in another repository',
                  printed(cross('Part of #37', repo='x/y', number=5)), clear))
    cases.append(('refusals: a full Part of in another repository',
                  printed(cross('part of O/R#37', repo='x/y', number=5)),
                  (0, ['x/y#5 OPEN'])))
    cases.append(('refusals: Part of another number',
                  printed(cross('Part of #370', branch='lane/40-y'),
                          cross('Part of #6 and #37', branch='lane/6-y', number=39)), clear))
    cases.append(('refusals: blockers and closers',
                  printed(blockers=('OPEN', 'CLOSED'), closers=('CLOSED', 'OPEN', 'MERGED')),
                  (0, ['blockedBy', 'closedBy', 'closedBy'])))
    cases.append(('refusals: a closed Part of',
                  printed(cross('Part of #37', branch='lane/40-y', state='CLOSED')), clear))
    cases.append(('refusals: other words and forms name none',
                  [printed(cross(body, branch='lane/40-y')) for body in (
                      'Counterpart of #37', 'part 2 of #37',
                      'Part of https://github.com/o/r/issues/37')], [clear] * 3))
    cases.append(('refusals: Part of in a code span',
                  printed(cross('`Part of #37`', branch='lane/40-y')), (0, ['o/r#38 OPEN'])))
    cases.append(('refusals: the repository in another letter case',
                  printed(cross('Refs #37', repo='O/R')), (0, ['O/R#38 OPEN (branch)'])))
    cases.append(('refusals: a fork part by an untrusted author clears',
                  [printed(cross('Part of #37', fork=True, author='stranger')),
                   printed(cross('Refs #37', fork=True, author='stranger'))], [clear, clear]))
    cases.append(('refusals: a fork part by a trusted author refuses',
                  [printed(cross('Part of #37', fork=True, author='calef')),
                   printed(cross('Refs #37', fork=True, author='calef'))],
                  [(0, ['o/r#38 OPEN']), (0, ['o/r#38 OPEN (branch)'])]))
    cases.append(('refusals: another repository part refuses by a trusted author only',
                  [printed(cross('Part of o/r#37', repo='x/y', number=5, fork=True,
                                 author='stranger')),
                   printed(cross('Part of o/r#37', repo='x/y', number=5, fork=True,
                                 author='calef'))],
                  [clear, (0, ['x/y#5 OPEN'])]))
    cases.append(('refusals: an own repository pull request refuses by an untrusted author',
                  [printed(cross('Refs #37', author='stranger')),
                   printed(cross('Part of #37', author='stranger'))],
                  [(0, ['o/r#38 OPEN (branch)']), (0, ['o/r#38 OPEN'])]))
    cases.append(('refusals: a fork with a deleted account clears',
                  printed(cross('Part of #37', fork=True, author=None)), clear))
    cases.append(('refusals: an own repository pull request with no author counts',
                  printed(cross('Part of #37', omit_author=True)), (0, ['o/r#38 OPEN'])))
    non_object = cross('Part of #37', fork=True)
    non_object['source']['author'] = 'calef'
    unreadable_events = [
        cross('Part of #37', fork=True, omit_author=True),
        non_object,
        cross('Part of #37', fork=True, author={'__typename': 'User', 'login': None}),
        cross('Part of #37', fork=True, author={'__typename': 'User', 'login': ''}),
    ]
    unreadable_error = (1, [], ['deps.py: o/r#38: the author cannot be read'])
    cases.append(('refusals: an unreadable author fails the read',
                  [refusal_cli(answer((event,))) for event in unreadable_events],
                  [unreadable_error] * len(unreadable_events)))
    cases.append(('read_refusals refuses an unreadable author',
                  [error_of(lambda event=event: read_refusals(
                      'o/r', 37, run=lambda *a, event=event: refusals_reply((event,)),
                      trusted=trusted)) for event in unreadable_events],
                  ['o/r#38: the author cannot be read'] * len(unreadable_events)))
    bot_trust = trust.Trust(
        members=frozenset(), bots=frozenset({'dependabot[bot]'}),
        settings={**settings['trust'], 'organizations': ('o',)})
    dependabot = cross('Part of #37', fork=True,
                       author={'__typename': 'Bot', 'login': 'app/dependabot'})
    cases.append(('refusals: a trusted bot on a fork counts in its organization',
                  read_refusals('o/r', 37, run=lambda *a: refusals_reply((dependabot,)),
                                trusted=bot_trust),
                  [('o/r#38 OPEN', None)]))
    cases.append(('refusals: bots count by repository',
                  [printed(cross('Part of o/r#37', repo='stranger/x', number=5, fork=True,
                                 author={'__typename': 'Bot', 'login': 'github-actions'})),
                   printed(cross('Part of o/r#37', repo='nifeos/nife', number=5, fork=True,
                                 author={'__typename': 'Bot', 'login': 'github-actions'})),
                   printed(cross('Part of o/r#37', repo='x/y', number=5, fork=True,
                                 author={'__typename': 'Bot', 'login': 'nifeos-agents'}))],
                  [clear, (0, ['nifeos/nife#5 OPEN']), (0, ['x/y#5 OPEN'])]))
    cases.append(('refusals: a dot in the repository is literal',
                  run_refusals(answer([cross('Part of o/rxs#37', repo='x/y')]),
                               argv=('refusals', 'o/r.s#37')), (0, ['o/r.s#37 clear'])))
    missing = answer()
    del missing['timelineItems']
    cases.append(('refusals: a failed read',
                  [run_refusals(None), run_refusals(missing),
                   run_refusals(answer(), failing=True)], [(1, [])] * 3))
    for field in ('blockedBy', 'closedByPullRequestsReferences'):
        got = []
        for node in (None, 'OPEN', {}, {'state': None}):
            broken = answer()
            broken[field]['nodes'] = [node]
            got.append(run_refusals(broken))
        cases.append((f'refusals: a malformed node of {field}', got, [(1, [])] * 4))
    malformed_closers = (
        {'state': 'OPEN', 'number': 5, 'isCrossRepository': True,
         'repository': {}, 'author': {'__typename': 'User', 'login': 'stranger'}},
        {'state': 'MERGED', 'number': 5, 'isCrossRepository': False,
         'repository': None, 'author': {'__typename': 'User', 'login': 'stranger'}},
    )
    cases.append((
        'refusals: a malformed closer is malformed',
        ([run_refusals(answer(closers=(node,))) for node in malformed_closers]
         + [refusal_cli(answer(closers=(node,))) for node in malformed_closers]
         + [error_of(lambda node=node: read_refusals(
             'o/r', 37,
             run=lambda *a, node=node: refusals_reply(closers=(node,)),
             trusted=trusted)) for node in malformed_closers]),
        ([(1, [])] * 2
         + [(1, [], ['deps.py: o/r#37: the read of test 4 is malformed'])] * 2
         + ['o/r#37: the read of test 4 is malformed'] * 2)))
    configured_events = (cross('Part of #37', fork=True, author='calef', branch='lane/37-x'),
                         cross('Part of #38', fork=True, author='calef', number=39,
                               branch='lane/38-y'))
    configured_issue = answer(configured_events)
    configured_calls = []

    def configured_run(*args, input_text=None):
        configured_calls.append(args)
        if args[:2] == ('api', '--paginate'):
            return 'calef\n'
        if any(a.startswith('number=') for a in args):
            return json.dumps({'data': {'repository': {'issue': configured_issue}}})
        query = next(a for a in args if a.startswith('query='))[6:]
        numbers = [int(n) for n in re.findall(
            r'i(\d+):issue\(number:\1\)\{\.\.\.refusals\}', query)]
        return json.dumps({'data': {'repository': {
            f'i{n}': configured_issue for n in numbers}}})

    configured_results, configured_member_reads = [], []
    for call in (lambda: read_refusals('o/r', 37, run=configured_run),
                 lambda: read_refusals_of('o/r', [37, 38], run=configured_run),
                 lambda: read_refusals_slice('o/r', [37, 38], run=configured_run)):
        configured_calls.clear()
        configured_results.append(call())
        configured_member_reads.append(
            sum(1 for args in configured_calls if args[:2] == ('api', '--paginate')))
    cases.append((
        'read_refusals, read_refusals_of and read_refusals_slice load trust when none is given',
        (configured_results, configured_member_reads),
        ([[('o/r#38 OPEN', None)],
          {37: [('o/r#38 OPEN', None)], 38: [('o/r#39 OPEN', None)]},
          {37: [('o/r#38 OPEN', None)], 38: [('o/r#39 OPEN', None)]}],
         [2, 2, 2])))
    when = '2026-12-20T00:00:00Z'

    def merged(number=38, repo='o/r', stamp=when):
        event = cross('Part of o/r#37', branch='lane/40-y', state='MERGED', repo=repo,
                      number=number)
        if stamp is not None:
            event['source']['mergedAt'] = stamp
        return event

    def read(*events, **lists):
        reply = refusals_reply(events, **lists)
        return read_refusals('o/r', 37, run=lambda *args: reply, trusted=trusted)

    def parts(*events, **lists):
        return merged_parts(read(*events, **lists), ('O', 'nifeos'))

    cases.append(('read_refusals gives the time',
                  read(merged(), cross('Part of #37', number=39), blockers=('OPEN',)),
                  [('blockedBy', None), ('o/r#38 MERGED', when), ('o/r#39 OPEN', None)]))
    cases.append(('merged_parts: nothing', parts(), []))
    cases.append(('merged_parts: one merged', parts(merged()), ['o/r#38']))
    cases.append(('merged_parts: two merged', parts(merged(), merged(39)), ['o/r#38', 'o/r#39']))
    cases.append(('merged_parts: beside an open part',
                  parts(merged(), cross('Part of #37', number=39)), []))
    cases.append(('merged_parts: beside blockedBy', parts(merged(), blockers=('OPEN',)), []))
    cases.append(('merged_parts: beside closedBy', parts(merged(), closers=('MERGED',)), []))
    cases.append(('merged_parts: stranger/x', parts(merged(repo='stranger/x')), []))
    cases.append(('merged_parts: stranger/x beside a trusted one',
                  parts(merged(), merged(5, repo='stranger/x')), []))
    cases.append(('merged_parts: no mergedAt', parts(merged(stamp=None)), []))
    refusal_issues = {
        1: answer([cross('Part of o/r#1', branch='lane/40-y', number=38)]),
        2: answer(blockers=('OPEN',)),
        3: answer(),
    }
    a_calls = []

    def fake_a(*args, input_text=None):
        a_calls.append(args)
        if any(a.startswith('number=') for a in args):
            number = int(next(a for a in args if a.startswith('number='))[7:])
            return json.dumps({'data': {'repository': {'issue': refusal_issues[number]}}})
        return json.dumps({'data': {'repository': {
            f'i{n}': refusal_issues[n] for n in (1, 2, 3)}}})

    got = read_refusals_of('o/r', [1, 2, 3], run=fake_a, trusted=trusted)
    want = {n: read_refusals('o/r', n, run=lambda *a, n=n: json.dumps(
        {'data': {'repository': {'issue': refusal_issues[n]}}}), trusted=trusted)
        for n in (1, 2, 3)}
    cases.append((
        'read_refusals_of reads three issues in one call', (got, list(a_calls)),
        (want, [('api', 'graphql', '-f', 'owner=o', '-f', 'name=r', '-f',
                 'query=' + refusals_query([1, 2, 3]))])))

    b_calls = []

    def fake_b(*args, input_text=None):
        b_calls.append(args)
        if any(a.startswith('number=') for a in args):
            return json.dumps({'data': {'repository': {'issue': answer()}}})
        query = next(a for a in args if a.startswith('query='))[6:]
        numbers = [int(n) for n in re.findall(
            r'i(\d+):issue\(number:\1\)\{\.\.\.refusals\}', query)]
        return json.dumps({'data': {'repository': {
            f'i{n}': answer() for n in numbers}}})

    got = read_refusals_of('o/r', list(range(1, 22)), run=fake_b, trusted=trusted)
    cases.append((
        'read_refusals_of reads 21 in a batch and a single query',
        (len(got), all(pairs == [] for pairs in got.values()), list(b_calls)),
        (21, True,
         [('api', 'graphql', '-f', 'owner=o', '-f', 'name=r', '-f',
           'query=' + refusals_query(range(1, 21))),
          ('api', 'graphql', '-f', 'owner=o', '-f', 'name=r', '-F', 'number=21',
           '-f', 'query=' + REFUSALS_QUERY)])))

    c_calls = []
    got = read_refusals_of('o/r', [], run=lambda *a: c_calls.append(a), trusted=trusted)
    cases.append(('read_refusals_of with no numbers makes no call',
                  (got, c_calls), ({}, [])))

    d_issues = {
        1: answer(blockers=('OPEN',)),
        2: answer(),
        3: answer([cross('Part of o/r#3', branch='lane/40-y', number=38)]),
        4: answer(closers=('MERGED',)),
    }
    d_calls = []

    def fake_d(*args, input_text=None):
        d_calls.append(args)
        if not any(a.startswith('number=') for a in args):
            raise Failure('gh exited 1')
        number = int(next(a for a in args if a.startswith('number='))[7:])
        return json.dumps({'data': {'repository': {'issue': d_issues[number]}}})

    got = read_refusals_of('o/r', [1, 2, 3, 4], run=fake_d, trusted=trusted)
    want = {n: read_refusals('o/r', n, run=lambda *a, n=n: json.dumps(
        {'data': {'repository': {'issue': d_issues[n]}}}), trusted=trusted)
        for n in (1, 2, 3, 4)}
    batches = [c for c in d_calls if not any(a.startswith('number=') for a in c)]
    cases.append(('read_refusals_of halves a failed batch down to single reads',
                  (got, len(batches)), (want, 3)))

    e_calls = []

    def fake_e(*args, input_text=None):
        e_calls.append(args)
        if any(a.startswith('number=') for a in args):
            number = int(next(a for a in args if a.startswith('number='))[7:])
            issue = None if number == 1 else answer()
            return json.dumps({'data': {'repository': {'issue': issue}}})
        return json.dumps({'data': {'repository': {'i1': None, 'i2': answer()}}})

    got = error_of(lambda: read_refusals_of('o/r', [1, 2], run=fake_e, trusted=trusted))
    single = error_of(lambda: read_refusals(
        'o/r', 1, run=lambda *a: json.dumps(
            {'data': {'repository': {'issue': None}}}), trusted=trusted))
    cases.append(('read_refusals_of and read_refusals refuse a null issue',
                  (got, single), ('o/r#1: the read of test 4 is malformed',) * 2))

    def fake_f(*args, input_text=None):
        if any(a.startswith('number=') for a in args):
            number = int(next(a for a in args if a.startswith('number='))[7:])
            issue = answer(blockers=('OPEN',)) if number == 2 else answer()
            return json.dumps({'data': {'repository': {'issue': issue}}})
        return json.dumps({'data': {'repository': {'i1': answer()}}})

    got = read_refusals_of('o/r', [1, 2], run=fake_f, trusted=trusted)
    cases.append(('read_refusals_of reads a missing alias alone',
                  got, {1: [], 2: [('blockedBy', None)]}))

    reads_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              '..', '..', '..', 'script', 'gh_reads.py')
    spec = importlib.util.spec_from_file_location('gh_reads', reads_path)
    gh_reads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gh_reads)
    batch_call = ('api', 'graphql', '-f', 'owner=o', '-f', 'name=r', '-f',
                  'query=' + refusals_query([1, 2]))
    cases.append(('the batch query stays off the App token',
                  gh_reads.moves(list(batch_call)), False))
    cases.append(('refusals: bad usage',
                  [run_refusals(answer(), argv=argv)[0] for argv in (
                      ('refusals', 'o/r'), ('refusals', 'o/r#37', '--json'),
                      ('refusals', 'o/r#37', '--dry-run'))], [2, 2, 2]))
    cases.append(('refusals: an open native dependency refuses the lane',
                  printed(blockers=('OPEN',)), (0, ['blockedBy'])))
    before = '2026-12-19T00:00:00Z'
    after = '2026-12-21T00:00:00Z'

    def reopen(stamp=when):
        return {'__typename': 'ReopenedEvent', 'createdAt': stamp}

    def closer(state='MERGED', stamp=when, fork=False, author='calef', repo='o/r', number=38):
        node = {'state': state, 'number': number, 'isCrossRepository': fork,
                'repository': {'nameWithOwner': repo}, 'author': author_field(author)}
        if stamp is not None:
            node['mergedAt'] = stamp
        return node

    cases.append(('refusals: a merged closer before a reopen clears',
                  printed(reopen(when), closers=(closer(stamp=before),)), clear))
    cases.append(('refusals: a merged closer at the reopen time clears',
                  printed(reopen(when), closers=(closer(stamp=when),)), clear))
    cases.append(('refusals: a merged closer after the reopen refuses',
                  printed(reopen(when), closers=(closer(stamp=after),)),
                  (0, ['closedBy'])))
    cases.append(('refusals: a merged closer without a reopen refuses',
                  printed(closers=(closer(stamp=before),)), (0, ['closedBy'])))
    cases.append(('refusals: an open closer still refuses after a reopen',
                  printed(reopen(when), closers=(closer(state='OPEN', stamp=None),)),
                  (0, ['closedBy'])))
    cases.append(('refusals: a closed issue keeps its merged closer',
                  printed(reopen(when), closers=(closer(stamp=before),), state='CLOSED'),
                  (0, ['closedBy'])))
    cases.append(('refusals: a merged closer without mergedAt refuses',
                  printed(reopen(when), closers=(closer(stamp=None),)), (0, ['closedBy'])))
    cases.append(('refusals: a malformed reopen event refuses',
                  [printed({'__typename': 'ReopenedEvent'}),
                   printed({'__typename': 'ReopenedEvent', 'createdAt': 7}),
                   printed(state=5)], [(1, [])] * 3))
    query = ' '.join(REFUSALS_QUERY.split())
    cases.append(('refusals query reads state, mergedAt and reopen events',
                  [text in query for text in (
                      'state', 'nodes{state mergedAt number',
                      'isCrossRepository', 'author{__typename login}',
                      'closedByPullRequestsReferences(first:20,includeClosedPrs:true)'
                      '{nodes{state mergedAt number isCrossRepository '
                      'author{__typename login} repository{nameWithOwner}}}',
                      '... on PullRequest{number state body headRefName mergedAt '
                      'isCrossRepository author{__typename login} '
                      'repository{nameWithOwner}}',
                      '[CROSS_REFERENCED_EVENT,REOPENED_EVENT]',
                      '__typename', '... on ReopenedEvent{createdAt}')],
                  [True] * 9))
    cases.append(('refusals: the latest reopen counts',
                  printed(reopen(before), reopen(after),
                          closers=(closer(stamp=when),)), clear))
    cases.append(('refusals: an open fork closer refuses only by a trusted author',
                  [printed(closers=(closer(state='OPEN', stamp=None, fork=True,
                                           author='stranger'),)),
                   printed(closers=(closer(state='OPEN', stamp=None, fork=True,
                                           author='calef'),))],
                  [clear, (0, ['closedBy'])]))
    cases.append(('refusals: an open own-branch closer refuses by an untrusted author',
                  printed(closers=(closer(state='OPEN', stamp=None, author='stranger'),)),
                  (0, ['closedBy'])))
    cases.append(('refusals: an open fork closer with a deleted account clears',
                  printed(closers=(closer(state='OPEN', stamp=None, fork=True, author=None),)),
                  clear))
    cases.append(('refusals: a merged fork closer of the issue repository refuses',
                  printed(closers=(closer(state='MERGED', fork=True, author='stranger'),)),
                  (0, ['closedBy'])))
    cases.append(('refusals: a merged closer of another repository refuses by a trusted '
                  'author only',
                  [printed(closers=(closer(state='MERGED', repo='x/y', fork=True,
                                           author='stranger'),)),
                   printed(closers=(closer(state='MERGED', repo='x/y', fork=True,
                                           author='calef'),))],
                  [clear, (0, ['closedBy'])]))
    cases.append(('refusals: an open closer of an outsider repository by a bot clears',
                  printed(closers=(closer(state='OPEN', stamp=None, repo='stranger/x',
                                          fork=True,
                                          author={'__typename': 'Bot',
                                                  'login': 'github-actions'}),)),
                  clear))

    def waiting_issue(number, priority=None, labels=(), title=None, body='',
                      ref=None, private=False, accepted=True, status=None):
        return {'ref': ref or f'o/r#{number}', 'repository': (ref or f'o/r#{number}').partition('#')[0],
                'private': private, 'number': number, 'accepted': accepted,
                'title': title if title is not None else f'issue {number}',
                'labels': [{'name': name} for name in labels], 'body': body,
                'priority': priority, 'status': status}

    low_high = waiting_order(
        [waiting_issue(1, 'low'), waiting_issue(2, 'high')],
        [('o/r#1', 'o/r#2')])
    cases.append(('waiting order: a low blocker takes high from the issue behind it',
                  low_high,
                  ({'o/r#1': {'own': 'low', 'level': 'high', 'behind': 1, 'source': 'o/r#2',
                              'started': False},
                    'o/r#2': {'own': 'high', 'level': 'high', 'behind': 0, 'source': None,
                              'started': False}},
                   [])))
    two_medium = waiting_order(
        [waiting_issue(10, 'medium'), waiting_issue(11, 'medium'),
         waiting_issue(20, 'low'), waiting_issue(21, 'low'), waiting_issue(22, 'low')],
        [('o/r#10', 'o/r#20'), ('o/r#11', 'o/r#21'), ('o/r#11', 'o/r#22')])
    cases.append(('waiting order: two medium issues count what is behind them',
                  {key: (value['level'], value['behind']) for key, value in two_medium[0].items()
                   if key in ('o/r#10', 'o/r#11')},
                  {'o/r#10': ('medium', 1), 'o/r#11': ('medium', 2)}))
    body_priority = waiting_order(
        [waiting_issue(30, None, body='Priority: high\n'),
         waiting_issue(31, 'medium', body='Priority: high\n')], [])
    cases.append(('waiting order: a body Priority line gives no level and the field counts',
                  {key: (value['own'], value['level'])
                   for key, value in body_priority[0].items()},
                  {'o/r#30': (None, 'medium'), 'o/r#31': ('medium', 'medium')}))
    excluded = waiting_order(
        [waiting_issue(20, 'low'), waiting_issue(21, 'high', labels=('needs-bench',)),
         waiting_issue(22, 'low'), waiting_issue(23, 'high', labels=('needs-architect',)),
         waiting_issue(24, 'high', title=triage.CLEANUP_TITLE),
         waiting_issue(25, 'low'), waiting_issue(26, 'low'),
         waiting_issue(27, 'medium', labels=('needs-bench',)), waiting_issue(28, 'high'),
         waiting_issue(29, 'low', labels=('needs-bench',)), waiting_issue(30, 'high'),
         waiting_issue(31, 'low')],
        [('o/r#20', 'o/r#21'), ('o/r#22', 'o/r#23'), ('o/r#25', 'o/r#24'),
         ('o/r#26', 'o/r#27'), ('o/r#27', 'o/r#28'),
         ('o/r#29', 'o/r#30'), ('o/r#31', 'o/r#29')])
    cases.append(('waiting order: excluded issues behind do not count or raise',
                  {key: (value['level'], value['behind'], value['source'])
                   for key, value in excluded[0].items()
                   if key in ('o/r#20', 'o/r#22', 'o/r#25', 'o/r#26', 'o/r#29', 'o/r#31')},
                  {'o/r#20': ('low', 0, None), 'o/r#22': ('low', 0, None),
                   'o/r#25': ('low', 0, None), 'o/r#26': ('low', 0, None),
                   'o/r#29': ('high', 1, 'o/r#30'), 'o/r#31': ('low', 0, None)}))
    private = waiting_order(
        [waiting_issue(40, 'low'),
         waiting_issue(41, 'high', ref='o/private#41', private=True)],
        [('o/r#40', 'o/private#41')])
    cases.append(('waiting order: a private high issue raises a public low issue',
                  private[0]['o/r#40'],
                  {'own': 'low', 'level': 'high', 'behind': 1,
                   'source': 'a private repository', 'started': False}))
    circle = waiting_order(
        [waiting_issue(50, 'low'), waiting_issue(51, 'medium')],
        [('o/r#50', 'o/r#51'), ('o/r#51', 'o/r#50')])
    cases.append(('waiting order: a circle of two ends and reports one cycle',
                  (circle[0]['o/r#50']['behind'], circle[1]),
                  (1, [('o/r#50', 'o/r#51', 'o/r#50')])))
    group = waiting_order(
        [waiting_issue(60), waiting_issue(61), waiting_issue(62)],
        [('o/r#60', 'o/r#61'), ('o/r#61', 'o/r#60'),
         ('o/r#61', 'o/r#62'), ('o/r#62', 'o/r#61')])
    cases.append(('waiting order: a group of three reports one cycle', group[1],
                  [('o/r#60', 'o/r#61', 'o/r#60')]))
    self_edge = waiting_order(
        [waiting_issue(70, 'low')], [('o/r#70', 'o/r#70')])
    cases.append(('waiting order: a self edge reports one cycle', self_edge[1],
                  [('o/r#70', 'o/r#70')]))
    self_in_circle = waiting_order(
        [waiting_issue(71), waiting_issue(72)],
        [('o/r#71', 'o/r#71'), ('o/r#71', 'o/r#72'), ('o/r#72', 'o/r#71')])
    cases.append(('waiting order: a self edge in a circle hides neither', self_in_circle[1],
                  [('o/r#71', 'o/r#71'), ('o/r#71', 'o/r#72', 'o/r#71')]))
    shown = {'o/r#1': {'private': False}, 'o/p#2': {'private': True}}
    cases.append(('circle text: a private ref is masked, save for a private repository',
                  [circle_text(('o/R#1', 'o/P#2', 'o/R#1'), shown),
                   circle_text(('o/R#1', 'o/P#2', 'o/R#1'), shown, private=True),
                   circle_text(('o/r#1', 'o/r#3', 'o/r#1'), shown)],
                  ['o/R#1 -> a private repository -> o/R#1', 'o/R#1 -> o/P#2 -> o/R#1',
                   'o/r#1 -> a private repository -> o/r#1']))
    old_out = waiting_order(
        [waiting_issue(610), waiting_issue(611), waiting_issue(612)],
        [('o/r#610', 'o/r#611'), ('o/r#611', 'o/r#610'),
         ('o/r#610', 'o/r#612')])
    cases.append(('waiting order: a cycle ignores an edge out of its group',
                  old_out[1], [('o/r#610', 'o/r#611', 'o/r#610')]))
    diamond = waiting_order(
        [waiting_issue(620), waiting_issue(621), waiting_issue(622)],
        [('o/r#620', 'o/r#621'), ('o/r#620', 'o/r#622'),
         ('o/r#621', 'o/r#622'), ('o/r#622', 'o/r#620')])
    cases.append(('waiting order: a cycle skips an issue it has already reached',
                  diamond[1], [('o/r#620', 'o/r#622', 'o/r#620')]))

    def waiting_node(number, priority=None, labels=(), title=None, body='', repo='o/r',
                     private=False, state='OPEN', blocked_by=(), total=None, author='calef'):
        values = [] if priority is None else [
            {'issue_field_name': 'Priority',
             'single_select_option': {'name': priority.capitalize()}}]
        blockers = []
        for target in blocked_by:
            target_repo, _, target_number = target.partition('#')
            blockers.append({'number': int(target_number), 'state': 'OPEN',
                             'repository': {'nameWithOwner': target_repo}})
        return {'number': number, 'title': title if title is not None else f'issue {number}',
                'state': state.lower(), 'body': body,
                'created_at': '2026-12-01T00:00:00Z',
                'updated_at': '2026-12-01T00:00:00Z',
                'repository_url': f'https://api.github.com/repos/{repo}',
                'user': {'login': author, 'type': 'User'},
                'labels': [{'name': name} for name in labels],
                'assignees': [],
                'issue_field_values': values,
                'sub_issues_summary': {'total': 0, 'completed': 0},
                'issue_dependencies_summary': {'blocked_by': max(len(blocked_by), 1)},
                '_private': private,
                '_blockers': {'totalCount': len(blockers) if total is None else total,
                              'nodes': blockers}}

    def waiting_search(pages, count=None):
        nodes = [node for page in pages for node in page]
        return json.dumps({'total_count': len(nodes) if count is None else count,
                           'items': nodes})

    def waiting_read(pages=(), trusted_value=trusted, count=None, search_reply=None,
                     repos_reply=None):
        calls = []
        nodes = [node for page in pages for node in page]
        by_ref = {}
        repos = {}
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if isinstance(node.get('repository_url'), str) and 'number' in node:
                name_part = node['repository_url'].rpartition('/repos/')[2]
                by_ref[f"{name_part}#{node['number']}"] = node
                repos[name_part] = node.get('_private', False)
        repo_pages = {org: [] for org in ('nifeos', 'partsfoundry')}
        repo_pages['nifeos'] = [{'full_name': name, 'private': value}
                                for name, value in repos.items()]

        def blocked_answer(query):
            data = {}
            position = 0
            while position < len(query):
                found = re.search(r'(r\d+):repository\(owner: "([^"]*)", name: "([^"]*)"\)\s*\{',
                                  query[position:])
                if not found:
                    break
                alias, owner, name = found.groups()
                brace = position + found.end() - 1
                depth = 0
                end = brace
                for index in range(brace, len(query)):
                    if query[index] == '{':
                        depth += 1
                    elif query[index] == '}':
                        depth -= 1
                        if depth == 0:
                            end = index
                            break
                text = query[brace + 1:end]
                answer = data.setdefault(alias, {})
                for ialias, number in re.findall(
                        r'(i[0-9]+):issue\(number:\s*([0-9]+)\)', text):
                    node = by_ref.get(f'{owner}/{name}#{int(number)}')
                    if node is not None:
                        answer[ialias] = {'blockedBy': node['_blockers']}
                position = end + 1
            return json.dumps({'data': data})

        def fake(*args, input_text=None):
            calls.append(args)
            if args[:4] == ('api', '-X', 'GET', 'search/issues'):
                if search_reply is not None:
                    return search_reply() if callable(search_reply) else search_reply
                page = int(next(a for a in args if a.startswith('page='))[5:])
                all_nodes = [node for page_nodes in pages for node in page_nodes]
                start = (page - 1) * 100
                chunk = all_nodes[start:start + 100]
                if page > 1:
                    chunk = all_nodes[start:start + 100] if start < len(all_nodes) else []
                return json.dumps({
                    'total_count': len(all_nodes) if count is None else count,
                    'items': chunk})
            if args[:3] == ('api', '--paginate', '--slurp'):
                if repos_reply is not None:
                    return repos_reply() if callable(repos_reply) else repos_reply
                org = args[3].split('/')[1]
                return json.dumps([repo_pages.get(org, [])])
            if args[:2] == ('api', '--paginate'):
                return 'calef\n'
            if args[:2] == ('api', 'graphql') and 'blockedBy(first: 100)' in (args[-1] or ''):
                query = next(a[len('query='):] for a in args if a.startswith('query='))
                return blocked_answer(query)
            raise Failure(f'unexpected gh call: {args}')

        return safe(lambda: with_gh(fake, lambda: waiting_graph(
            settings, trusted=trusted_value, run=globals()['gh']))), calls

    malformed_got = []
    for reply in ('not json', '{}', json.dumps({'total_count': 1, 'items': 'x'}),
                  json.dumps({'total_count': 1, 'items': [1]})):
        found, _calls = waiting_read(search_reply=reply)
        malformed_got.append(found if isinstance(found, str) else str(found))
    cases.append(('waiting graph: a malformed search answer raises',
                  malformed_got, ['Failure: the waiting graph is malformed'] * 4))
    partial, _calls = waiting_read([[waiting_node(1, 'low', total=2)]])
    cases.append(('waiting graph: a partial blockedBy raises', partial,
                  'Failure: the waiting graph is malformed'))
    found, _calls = waiting_read([[waiting_node(1)]], count=1001)
    cases.append(('waiting graph: the search cap raises', found,
                  'Failure: the waiting graph has more open issues than GitHub search returns'))
    unaccepted = waiting_read([[
        waiting_node(80, 'low', body='Blocked-by: #81', blocked_by=('o/r#81',)),
        waiting_node(81, 'high', author='stranger', blocked_by=('o/r#80',))]])
    cases.append(('waiting graph: an unaccepted issue and its edges are ignored',
                  (sorted(unaccepted[0]['issues']),
                   unaccepted[0]['order'].get('o/r#80'),
                   'o/r#81' in unaccepted[0]['order']),
                  (['o/r#80', 'o/r#81'],
                   {'own': 'low', 'level': 'low', 'behind': 0, 'source': None,
                    'started': False}, False)))
    paged, paged_calls = waiting_read([[waiting_node(90, 'low'), waiting_node(91, 'medium')]])
    search_call = next((call for call in paged_calls
                        if call[:4] == ('api', '-X', 'GET', 'search/issues')), ())
    cases.append(('waiting graph: the open issues are read by REST search and the private '
                  'flag per organization',
                  (search_call[:4], 'q=is:issue is:open org:nifeos org:partsfoundry'
                   in search_call, 'per_page=100' in search_call,
                   '--jq' in search_call,
                   len([call for call in paged_calls
                        if call[:3] == ('api', '--paginate', '--slurp')]),
                   sorted(paged['issues'])),
                  (('api', '-X', 'GET', 'search/issues'), True, True, False, 2,
                   ['o/r#90', 'o/r#91'])))
    more_pages, _calls = waiting_read([
        [waiting_node(150, 'low')], [waiting_node(151, 'high')]])
    cases.append(('waiting graph: two search pages with every node counted pass',
                  sorted(more_pages['issues']), ['o/r#150', 'o/r#151']))
    short, _calls = waiting_read([[waiting_node(152, 'low')],
                                  [waiting_node(153, 'low')]], count=3)
    cases.append(('waiting graph: fewer nodes than total raise', short,
                  'Failure: the waiting graph is incomplete: 2 of 3 open issues'))
    over, _calls = waiting_read([[waiting_node(154, 'low')],
                                 [waiting_node(155, 'low')]], count=1)
    cases.append(('waiting graph: more nodes than total raise', over,
                  'Failure: the waiting graph is incomplete: 2 of 1 open issues'))
    repeated, _calls = waiting_read([[waiting_node(156, 'low')],
                                     [waiting_node(156, 'low')]])
    cases.append(('waiting graph: a repeated issue does not count twice', repeated,
                  'Failure: the waiting graph is incomplete: 1 of 2 open issues'))

    def waiting_changed(node=None, **kwargs):
        item = waiting_node(1, 'low', **kwargs)
        if node:
            node(item)
        return [[item]]

    malformed_cases = [
        ('waiting graph: an answer that is not JSON raises',
         dict(search_reply='not json')),
        ('waiting graph: an answer that is not an object raises',
         dict(search_reply='[]')),
        ('waiting graph: a missing total_count raises',
         dict(search_reply=json.dumps({'items': []}))),
        ('waiting graph: a negative total_count raises',
         dict(search_reply=json.dumps({'total_count': -1, 'items': []}))),
        ('waiting graph: items not a list raises',
         dict(search_reply=json.dumps({'total_count': 0, 'items': {}}))),
        ('waiting graph: a node that is not an object raises',
         dict(pages=[[1]])),
        ('waiting graph: a node with a wrong number raises',
         dict(pages=waiting_changed(lambda node: node.update(number='1')))),
        ('waiting graph: a node with a wrong state raises',
         dict(pages=waiting_changed(lambda node: node.update(state=1)))),
        ('waiting graph: a node with a wrong title raises',
         dict(pages=waiting_changed(lambda node: node.update(title=1)))),
        ('waiting graph: a node whose repository URL is not text raises',
         dict(pages=waiting_changed(lambda node: node.update(repository_url=1)))),
        ('waiting graph: a node whose repository is not listed raises',
         dict(pages=waiting_changed(lambda node: node.update(
             repository_url='https://api.github.com/repos/x/y')),
             repos_reply=json.dumps([[]]))),
        ('waiting graph: a node whose repository privacy is not bool raises',
         dict(pages=waiting_changed(lambda node: node.update(_private='no')))),
        ('waiting graph: org repositories that are not JSON raise',
         dict(pages=[[waiting_node(1)]], repos_reply='not json')),
        ('waiting graph: org repositories that are not a list raise',
         dict(pages=[[waiting_node(1)]], repos_reply='{}')),
        ('waiting graph: a blockedBy that is not an object raises',
         dict(pages=waiting_changed(
             lambda node: node.update(_blockers=[])))),
        ('waiting graph: a blockedBy totalCount that is not an int raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers'].update(totalCount='0')))),
        ('waiting graph: a blockedBy nodes that is not a list raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers'].update(nodes={})))),
        ('waiting graph: a partial blockedBy raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers'].update(totalCount=2)))),
        ('waiting graph: a blockedBy node that is not an object raises',
         dict(pages=waiting_changed(
             lambda node: node.update(_blockers={'totalCount': 1, 'nodes': [1]})))),
        ('waiting graph: a blockedBy node with a wrong number raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers']['nodes'][0].update(number='2'),
             blocked_by=('o/r#2',)))),
        ('waiting graph: a blockedBy node with a wrong state raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers']['nodes'][0].update(state=1),
             blocked_by=('o/r#2',)))),
        ('waiting graph: a blockedBy node with a wrong repository raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers']['nodes'][0].update(repository='o/r'),
             blocked_by=('o/r#2',)))),
        ('waiting graph: a blockedBy node with a wrong owner raises',
         dict(pages=waiting_changed(
             lambda node: node['_blockers']['nodes'][0]['repository'].update(
                 nameWithOwner=1), blocked_by=('o/r#2',)))),
        ('waiting graph: a node with a label that is not a name raises',
         dict(pages=waiting_changed(
             lambda node: node.update(labels=[{}])))),
    ]
    for label, kwargs in malformed_cases:
        failed, _calls = waiting_read(**kwargs)
        cases.append((label, failed, 'Failure: the waiting graph is malformed'))
    non_open, _calls = waiting_read([[
        waiting_node(93, 'high', state='CLOSED'), waiting_node(94, 'low')]])
    cases.append((
        'waiting graph: a node whose state is not open is left out',
        (sorted(non_open['issues']), non_open['order'], non_open['cycles']),
        (['o/r#94'],
         {'o/r#94': {'own': 'low', 'level': 'low', 'behind': 0, 'source': None,
                     'started': False}},
         [])))
    loaded, loaded_calls = waiting_read([[waiting_node(95, 'medium')]], trusted_value=None)
    member_reads = [args[:3] for args in loaded_calls
                    if args[:2] == ('api', '--paginate') and '/members' in args[2]]
    cases.append((
        'waiting graph: trusted None loads trust through run and accepts a member issue',
        (loaded['issues']['o/r#95']['accepted'], loaded['order']['o/r#95'], member_reads),
        (True, {'own': 'medium', 'level': 'medium', 'behind': 0, 'source': None,
                'started': False},
         [('api', '--paginate', 'orgs/nifeos/members?per_page=100'),
          ('api', '--paginate', 'orgs/partsfoundry/members?per_page=100')])))
    native_edge, native_calls = waiting_read([[
        waiting_node(101, 'low'),
        waiting_node(102, 'high', blocked_by=('o/r#101',))]])
    cases.append(('waiting graph: a native edge raises the blocker through one login query',
                  (native_edge['order'].get('o/r#101'),
                   any('query=' in call[-1] and 'blockedBy(first: 100)' in call[-1]
                       for call in native_calls)),
                  ({'own': 'low', 'level': 'high', 'behind': 1, 'source': 'o/r#102',
                    'started': False}, True)))
    private_edge, _calls = waiting_read([[
        waiting_node(103, 'low', private=False),
        waiting_node(104, 'high', private=True)]])
    cases.append(('waiting graph: a private repository privacy is read from its organization',
                  private_edge['issues']['o/r#104']['private'], True))
    blocked_by_edge, _calls = waiting_read([[
        waiting_node(111, 'low'),
        waiting_node(112, 'high', body='Blocked-by: #111')]])
    cases.append(('waiting graph: a Blocked-by line raises the blocker',
                  blocked_by_edge['order'].get('o/r#111'),
                  {'own': 'low', 'level': 'high', 'behind': 1, 'source': 'o/r#112',
                   'started': False}))
    blocks_edge, _calls = waiting_read([[
        waiting_node(121, 'low', body='Blocks: #122'),
        waiting_node(122, 'high')]])
    cases.append(('waiting graph: a Blocks line raises the blocker',
                  blocks_edge['order'].get('o/r#121'),
                  {'own': 'low', 'level': 'high', 'behind': 1, 'source': 'o/r#122',
                   'started': False}))
    started_case = waiting_order(
        [waiting_issue(130, 'low', status='Todo'),
         waiting_issue(131, 'high', status='In progress')],
        [('o/r#130', 'o/r#131')])
    cases.append(('waiting order: a blocker of a started high issue is started and high',
                  started_case[0].get('o/r#130'),
                  {'own': 'low', 'level': 'high', 'behind': 1, 'source': 'o/r#131',
                   'started': True}))
    unset_raised = waiting_order(
        [waiting_issue(132, None, status='Todo'),
         waiting_issue(133, 'high', status='Todo')],
        [('o/r#132', 'o/r#133')])
    cases.append(('waiting order: an issue with no Priority behind a high issue is raised to high',
                  unset_raised[0].get('o/r#132'),
                  {'own': None, 'level': 'high', 'behind': 1, 'source': 'o/r#133',
                   'started': False}))
    edges_case, _calls = waiting_read([[
        waiting_node(92, 'low', body='Blocked-by: #93'),
        waiting_node(93, 'high')]])
    cases.append(('waiting graph: edges lists the accepted active pairs and each issue updatedAt',
                  (edges_case['edges'], edges_case['issues']['o/r#92'].get('updatedAt')),
                  ([('o/r#93', 'o/r#92', False)], '2026-12-01T00:00:00Z')))
    native_and_text, _calls = waiting_read([[
        waiting_node(140, 'high', body='Blocks: #141'),
        waiting_node(141, 'low', body='Blocked-by: #140', blocked_by=('o/r#140',)),
        waiting_node(143, 'high'),
        waiting_node(142, 'low', body='Blocked-by: #143'),
        waiting_node(144, 'low', body='Blocked-by: #145'),
        waiting_node(145, 'high', author='stranger')]])
    cases.append((
        'waiting graph: a native edge and a text edge both carry native, and an edge to an '
        'unaccepted issue is not listed',
        native_and_text['edges'],
        [('o/r#140', 'o/r#141', True), ('o/r#143', 'o/r#142', False)]))

    def search_pages(*pages):
        answers = [json.dumps({'total_count': sum(len(page) for page in pages),
                               'items': page}) for page in pages]
        calls = []

        def run(*args):
            calls.append(args)
            return answers.pop(0)

        total, items = rest_search_issues('is:issue is:open org:nifeos', run)
        return total, len(items), len(calls), [call[:4] for call in calls]

    page_one = [{'number': number} for number in range(1, 101)]
    cases.append(('rest_search_issues follows pages until a short page',
                  search_pages(page_one, [{'number': 101}]),
                  (101, 101, 2, [('api', '-X', 'GET', 'search/issues')] * 2)))
    cases.append(('rest_search_issues refuses a malformed answer',
                  [safe(lambda answer=answer: rest_search_issues(
                      'q', lambda *a, answer=answer: answer))
                   for answer in ('not json', '{}', '{"total_count": 1, "items": {}}')],
                  ['Failure: the issue search is malformed'] * 3))

    def multi_run(by_repo, answers):
        calls = []

        def run(*args):
            calls.append(args)
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        return calls, run

    query_one = refusals_multi_query({'o/a': [1, 2], 'o/b': [3]})
    cases.append(('refusals_multi_query names repository and issue aliases',
                  ('r0:repository(owner: "o", name: "a")' in query_one,
                   'r1:repository(owner: "o", name: "b")' in query_one,
                   'i1:issue(number:1){...refusals}' in query_one,
                   'i3:issue(number:3){...refusals}' in query_one,
                   'fragment refusals on Issue' in query_one),
                  (True, True, True, True, True)))
    many_answer = json.dumps({'data': {
        'r0': {'i1': answer(), 'i2': answer(blockers=('OPEN',))},
        'r1': {'i3': answer(closers=('MERGED',))}}})
    got = refusals_many_from(many_answer, {'o/a': [1, 2], 'o/b': [3]}, trusted)
    cases.append(('refusals_many_from maps repositories and numbers',
                  got,
                  {'o/a': {1: [], 2: [('blockedBy', None)]},
                   'o/b': {3: [('closedBy', None)]}}))
    calls, run = multi_run({'o/a': [1, 2]}, [many_answer])
    got = read_refusals_many({'o/a': [1, 2]}, run=run, trusted=trusted)
    cases.append(('read_refusals_many sends one multi query for its mapping',
                  (got, len(calls)),
                  ({'o/a': {1: [], 2: [('blockedBy', None)]}}, 1)))
    two_calls = []

    def two_run(*args):
        two_calls.append(args)
        query = next((arg[len('query='):] for arg in args if arg.startswith('query=')), '')
        data = {}
        for index, (alias, owner, name) in enumerate(re.findall(
                r'(r[0-9]+):repository\(owner: "([^"]*)", name: "([^"]*)"\)', query)):
            repo_name = f'{owner}/{name}'
            numbers = re.findall(r'i([0-9]+):issue\(number:\1\)\{\.\.\.refusals\}',
                                 query.split(f'{alias}:repository', 1)[1])
            data[alias] = {f'i{int(number)}': answer(
                blockers=('OPEN',) if repo_name == 'o/b' else ()) for number in numbers[:1]}
        return json.dumps({'data': data})

    got = read_refusals_many({'o/a': [1], 'o/b': [2]}, run=two_run, trusted=trusted)
    cases.append(('read_refusals_many reads two repositories in one query',
                  (got, len(two_calls)),
                  ({'o/a': {1: []}, 'o/b': {2: [('blockedBy', None)]}}, 1)))
    bad_multi = json.dumps({'data': {'r0': {'i1': answer(), 'i2': None}}})
    good_one = json.dumps({'data': {'r0': {'i1': answer(blockers=('OPEN',))}}})
    good_two = json.dumps({'data': {'r0': {'i2': answer()}}})
    calls, run = multi_run({'o/a': [1, 2]},
                           [bad_multi, good_one, good_two])
    got = read_refusals_many({'o/a': [1, 2]}, run=run, trusted=trusted)
    cases.append(('read_refusals_many cuts a failed query in halves',
                  (got, len(calls)),
                  ({'o/a': {1: [('blockedBy', None)], 2: []}}, 3)))
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'deps.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'deps.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
