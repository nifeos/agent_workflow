#!/usr/bin/env python3
"""Render the roadmap and dependency state of one repository from GitHub.

    ledger.py render <owner>/<repo> [--owner <owner string>]
    ledger.py --selftest

`render` prints the `# Repo ledger: <repo>` heading, the `Updated:` line and the seven sections
from GitHub, and writes nothing.

The `Now` header prints the number of work in progress items as `## Now (WIP <n>)`, with no
per-repository limit: the throttle is the organization's launcher slot pool (`agents/repo-owner.md`,
"The top-up").

Sections, in order: Now, Next, Blocked, Requests from, Dependencies, Not doing, Health. Next is
ordered as `triage.by_priority` orders it, by the one order of work (`order_of_work.place`); it
leaves out an issue in `Backlog` when `triage.backlog_gate()` is true, while Health's ready count
still counts ready issues. A Next line appends ` [<priority_text>]` only when the waiting graph
raises the issue's Priority. When the waiting graph cannot be read, the order is still
`order_of_work.place` from each issue's own level and status, with `triage: waiting graph not read`
on standard error. The script
fills what GitHub records. Blocked and
Dependencies render the active graph from `deps.py` (native and text edges, cleared edges omitted);
a still-blocking closed target is named in Blocked. The owner edits the prose that GitHub does not
record, such as a refusal reason or the settings state, in the issue itself. An issue a
`Not before:` line holds is listed under Blocked as `- #<N> <title>: Not before <day>` (with the
ISO date) or `- #<N> <title>: Not before line has no valid date`, and is not in Next or in
Health's `ready` count. Issues carrying the
configured ledger label (`labels.ledger`) are not counted or listed, and neither are issues
carrying a label in the configured ignore list (`labels.ignore`); the configured `[lease] label`
and `[outbox]` pending and sent labels are added to that list. Health's `untriaged` count uses `triage.py`'s `untriaged`
definition, so it excludes ready, claimed, closed-label, ledger-label and ignored issues exactly as
`triage.py` does. Health's `priority` line counts the open issues at each level, urgent, high,
medium and low, by `triage.priority_for`, so an issue with no level is counted in none. It
counts the same set as `open issues`, so an issue that trust did not accept counts too; a
repository where most issues are `high` stands out. An issue carrying a label in `labels.closed` is
not listed in Next and is not counted in Health's `ready` count, as `triage.ready` excludes it, nor
is an issue that a `Not before:` line holds.
`Now` lists assigned issues and every lane: an open pull request whose body starts with the owner
line, draft or ready, whatever owner it names. Open issues and open pull requests are read once by
`_listed`: the issues through `triage.py`'s paginated `issues(repo, blockers=True)`, so every open
issue and its native blockers are read, and the newest 1000 open pull requests with
`number,title,isDraft,labels,body,author`. `render` and `deps.items` share those lists; the
rendered ledger keeps the first 200 pull requests, and `deps.items` fills `open_refs` so an open
item or an open native blocker is known without reading its state again.

An open issue or pull request is read under `trust.py`'s verdict, taken from `deps.items`. One that
is not accepted, or whose check fails, has only the line `- #<number> untrusted intake`, under
Blocked, with no title, body or owner line. Dependencies may still name its number in an edge that
an accepted item states. The `intake-untrusted` label is not consulted.

Exit 0 on success, 1 when GitHub fails, 2 on bad usage.

BUGS. The rendered ledger keeps the first 200 open pull requests; past 200, the oldest pull
requests are missing from every section, and Health undercounts them, although `deps.items` reads
all 1000. An item's text is read before its verdict, so an acceptance given between the two,
after an edit, prints text this run read before the edit; the window is one run's list-to-verdict
time. Past `pull_request_reads_per_run` outside pull requests in one run, the rest are withheld
unread, even one that a member's review accepted.

Name: `_listed` is provisional, minted 2026-12-29 (UTC) by lane/812-pass-reads in
nifeos/agent_workflow#812.
"""

import argparse
import contextlib
import datetime
import functools
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import deps  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

Failure = config.Failure


def gh(*args, input_text=None):
    run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def names(item):
    return {label['name'] for label in item.get('labels', [])}


def _listed(repo):
    issues = triage.issues(repo, blockers=True)
    pulls = json.loads(gh('pr', 'list', '-R', repo, '--state', 'open',
                          '--json', 'number,title,isDraft,labels,body,author',
                          '--limit', '1000') or '[]')
    return issues, pulls


def read(repo, labels):
    issues, pulls = _listed(repo)
    issues = [issue for issue in issues if labels['ledger'] not in names(issue)]
    ignored = set(labels.get('ignore', ()))
    issues = [issue for issue in issues if not (names(issue) & ignored)]
    return issues, pulls[:200]


def owner_line(body):
    for line in (body or '').split('\n')[:1]:
        if '**Owner:**' in line:
            part = line.split('**Owner:**', 1)[1]
            return part.strip().strip('`').split(' since ')[0].strip('`')
    return None


def is_lane(body):
    """Whether a pull request's body opens with the owner line, as every lane's does."""
    return (body or '').startswith('**Lane:**')


def short_ref(ref, repo):
    """`#N` for this repository, the full `owner/repo#N` otherwise."""
    prefix = repo + '#'
    return '#' + ref[len(prefix):] if ref.startswith(prefix) else ref


def sections(repo, issues, pulls, labels, accepted, edges=(), waiting=None):
    ready_labels = set(labels['ready'])
    hold_labels = set(labels['holds'])
    closed_labels = set(labels['closed'])
    request_label = labels['request']
    rendered = {f'{repo}#{issue["number"]}' for issue in issues}
    rendered |= {f'{repo}#{pull["number"]}' for pull in pulls}
    active = [(blocker, blocked) for blocker, blocked in edges if blocked in rendered]
    out = []
    now_items = []
    next_items = []
    ready_count = 0
    blocked = []
    requests = []
    gate = triage.backlog_gate()
    for issue in issues:
        if issue['number'] not in accepted:
            blocked.append(f"- #{issue['number']} untrusted intake")
            continue
        found = names(issue)
        is_ready = bool(found & ready_labels) and not bool(found & closed_labels)
        holds = sorted(found & hold_labels)
        ref = f"{repo}#{issue['number']}"
        blockers = sorted({blocker for blocker, blocked in active if blocked == ref})
        if holds or blockers:
            parts = list(holds)
            if blockers:
                parts.append('Blocked-by: ' + ', '.join(
                    short_ref(blocker, repo) for blocker in blockers))
            blocked.append(f"- #{issue['number']} {issue['title']}: {', '.join(parts)}")
            continue
        if is_ready and not issue.get('assignees'):
            held, day, bad = triage.not_before(issue.get('body') or '', triage.now())
            if held:
                why = ('Not before line has no valid date' if bad is not None
                       else f'Not before {day.isoformat()}')
                blocked.append(f"- #{issue['number']} {issue['title']}: {why}")
                continue
        if request_label in found or 'Request from' in (issue.get('body') or ''):
            requests.append(f"- #{issue['number']} {issue['title']}")
        who = ', '.join(a['login'] for a in issue.get('assignees', []))
        if who:
            now_items.append(f"- #{issue['number']} {issue['title']}: {who}")
        elif not is_ready:
            continue
        else:
            ready_count += 1
            if not triage.order_of_work.startable(
                    triage.order_of_work.issue_item(issue, repo), backlog_gate=gate):
                continue
            line = f"- #{issue['number']} {issue['title']}"
            entry = ((waiting or {}).get('order') or {}).get(
                f'{repo}#{issue["number"]}'.lower())
            if entry and entry.get('source'):
                line += f" [{triage.priority_text(issue, waiting, repo)}]"
            next_items.append((issue, line))
    for pull in pulls:
        if pull['number'] not in accepted:
            blocked.append(f"- #{pull['number']} untrusted intake")
            continue
        if not is_lane(pull.get('body')):
            continue
        now_items.append(f"- #{pull['number']} {pull['title']}: "
                         f"{owner_line(pull.get('body')) or 'none'}")
    out.append('## Now (WIP {})'.format(len(now_items)))
    out += now_items or ['- none']
    out.append('')
    out.append('## Next (ordered)')
    ordered = sorted(next_items, key=lambda pair: triage.by_priority(pair[0], waiting, repo))
    out += [line for _, line in ordered] or ['- none']
    out.append('')
    out.append('## Blocked')
    out += sorted(blocked) or ['- none']
    out.append('')
    out.append('## Requests from')
    out += sorted(requests) or ['- none']
    out.append('')
    out.append('## Dependencies')
    dependencies = sorted({f'- {blocked}: waits on {blocker}' for blocker, blocked in active})
    out += dependencies or ['- none']
    out.append('')
    out.append('## Not doing')
    out.append('- none recorded')
    out.append('')
    out.append('## Health')
    out.append(f'- open issues: {len(issues)}')
    out.append(f'- open pull requests: {len(pulls)}')
    out.append(f'- untriaged: {len(triage.untriaged(issues, labels))}')
    out.append(f'- ready: {ready_count}')
    levels = dict.fromkeys(triage.LEVELS, 0)
    for issue in issues:
        level = triage.priority_for(issue)
        if level is not None:
            levels[level] += 1
    out.append('- priority: ' + ', '.join(
        f'{level} {levels[level]}' for level in reversed(triage.LEVELS)))
    return '\n'.join(out)


def render(repo, issues, pulls, owner, labels, accepted, edges=(), waiting=None):
    head = [f'# Repo ledger: {repo}', '', f'Updated: {now()} by `{owner}`', '']
    return ('\n'.join(head) + '\n'
            + sections(repo, issues, pulls, labels, accepted, edges, waiting) + '\n')


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('render',))
    parser.add_argument('repo')
    parser.add_argument('--owner', default='unknown')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        settings = config.load()
        labels = settings['labels']
        trusted = trust.load_trust(settings, run=gh)
        issues, pulls = _listed(args.repo)
        # The text is read before the verdict, so an edit after an acceptance is not printed.
        open_refs = set()
        items = deps.items(args.repo, settings, trusted, listed=(issues, pulls),
                           open_refs=open_refs)
        open_refs.update(item['ref'] for item in items)
        open_keys = {ref.lower() for ref in open_refs}
        accepted = {item['number'] for item in items if item['accepted']}
        state = functools.cache(
            lambda ref: {'kind': 'issue', 'state': 'open'} if ref.lower() in open_keys
            else deps.target_state(ref, trusted))
        edges = deps.graph_from(items, args.repo, state)
        ignored = set(labels.get('ignore', ()))
        issues = [issue for issue in issues if labels['ledger'] not in names(issue)]
        issues = [issue for issue in issues if not (names(issue) & ignored)]
        pulls = pulls[:200]
        waiting = None
        try:
            waiting = deps.waiting_graph(settings, trusted=trusted, run=gh)
        except Failure:
            print('triage: waiting graph not read', file=sys.stderr)
        text = render(args.repo, issues, pulls, args.owner, labels, accepted, edges,
                      waiting=waiting)
        print(text, end='')
        return 0
    except Failure as err:
        print(f'ledger.py: {err}', file=sys.stderr)
        return 1


def selftest():
    settings = config.load(env={})
    labels = settings['labels']
    issues = [
        {'number': 1, 'title': 'fresh', 'labels': [], 'assignees': [], 'body': ''},
        {'number': 2, 'title': 'ready', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': ''},
        {'number': 3, 'title': 'active', 'labels': [{'name': 'triaged'}],
         'assignees': [{'login': 'calef'}], 'body': ''},
        {'number': 4, 'title': 'held', 'labels': [{'name': 'triaged'},
                                                  {'name': 'needs-bench'}],
         'assignees': [], 'body': ''},
        {'number': 5, 'title': 'waits', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Blocked-by: #2',
         'native_blockers': [('o/r#99', 'CLOSED')]},
        {'number': 6, 'title': 'request', 'labels': [{'name': 'request'}],
         'assignees': [], 'body': 'Request from: nifeos/nife#9'},
        {'number': 9, 'title': 'ledger-issue', 'labels': [{'name': 'repo-ledger'}],
         'assignees': [], 'body': 'Blocked-by: #2'},
        {'number': 10, 'title': 'claimed', 'labels': [],
         'assignees': [{'login': 'calef'}], 'body': ''},
        {'number': 11, 'title': 'heldassigned', 'labels': [{'name': 'needs-bench'}],
         'assignees': [{'login': 'calef'}], 'body': ''},
        {'number': 12, 'title': 'spaced', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Blocked by: #2',
         'native_blockers': [('x/y#9', 'OPEN')]},
        {'number': 13, 'title': 'lease-issue', 'labels': [{'name': 'repo-owners'}],
         'assignees': [], 'body': ''},
        {'number': 14, 'title': 'outbox-pending-issue',
         'labels': [{'name': 'outbound-pending'}], 'assignees': [], 'body': ''},
        {'number': 15, 'title': 'outbox-sent-issue',
         'labels': [{'name': 'outbound-sent'}], 'assignees': [], 'body': ''},
        {'number': 16, 'title': 'closed-label', 'labels': [{'name': 'wontfix'}],
         'assignees': [], 'body': ''},
        {'number': 17, 'title': 'closed-ready',
         'labels': [{'name': 'triaged'}, {'name': 'duplicate'}],
         'assignees': [], 'body': ''},
    ]
    pulls = [
        {'number': 7, 'title': 'lane', 'isDraft': False, 'labels': [],
         'body': '**Lane:** `x` · **Owner:** `opencode@h/ses_a` since 2026-12-17T00:00Z'},
        {'number': 8, 'title': 'draft', 'isDraft': True, 'labels': [],
         'body': '**Lane:** `y` · **Owner:** `opencode@h/ses_b` since 2026-12-17T00:00Z'},
    ]

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    everyone = set(range(1, 1000))

    def limit_of(args):
        """The value after `--limit` in a recorded call, or None when the call has none."""
        at = args.index('--limit') if '--limit' in args else None
        return args[at + 1] if at is not None and at + 1 < len(args) else None

    def issue_pages(nodes, page_size=None):
        if page_size is None:
            chunks = [nodes]
        else:
            chunks = [nodes[start:start + page_size]
                      for start in range(0, len(nodes), page_size)]
            if not chunks:
                chunks = [[]]
        return [
            {'data': {'repository': {'issues': {
                'pageInfo': {'hasNextPage': index < len(chunks) - 1,
                             'endCursor': 'cursor'},
                'nodes': chunk}}}}
            for index, chunk in enumerate(chunks)]

    def fake_triage_gh(nodes, page_size=None, calls=None):
        def fake(*args, input_text=None):
            if calls is not None:
                calls.append(args)
            if args[:2] == ('api', 'graphql'):
                return json.dumps(issue_pages(nodes, page_size))
            raise AssertionError(args)
        return fake

    member = {'__typename': 'User', 'login': 'calef'}
    stranger = {'__typename': 'User', 'login': 'stranger'}

    def as_node(issue):
        values = [] if not issue.get('priority') else [
            {'name': issue['priority'].capitalize(), 'field': {'name': 'Priority'}}]
        return {
            'author': stranger if (issue.get('author') or {}).get('login') == 'stranger'
            else member,
            'number': issue['number'],
            'title': issue.get('title'),
            'body': issue.get('body'),
            'labels': {'nodes': issue.get('labels', [])},
            'assignees': {'nodes': issue.get('assignees', [])},
            'issueFieldValues': {'nodes': values},
            'blockedBy': {'nodes': [
                {'state': state,
                 'url': f'https://github.com/{ref.partition("#")[0]}'
                        f'/issues/{ref.partition("#")[2]}'}
                for ref, state in issue.get('native_blockers', ())]},
        }

    def fake_ledger_gh(pull_items, calls):
        def fake(*args, **kwargs):
            calls.append(args)
            if args[:2] == ('pr', 'list'):
                if (args[7] != 'number,title,isDraft,labels,body,author'
                        or limit_of(args) != '1000'):
                    raise AssertionError(args)
                limit = int(limit_of(args) or 30)
                return json.dumps(pull_items[:limit])
            raise AssertionError(args)
        return fake

    saved_gh = gh
    saved_triage_gh = triage.gh
    edges = [('o/r#2', 'o/r#5'), ('o/r#2', 'o/r#12')]
    read_calls = []
    issue_calls = []
    triage.gh = fake_triage_gh([as_node(issue) for issue in issues], calls=issue_calls)
    globals()['gh'] = fake_ledger_gh(pulls, read_calls)
    try:
        read_issues, read_pulls = read('o/r', labels)
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    many_pulls = [{'number': number, 'title': f'pr-{number}', 'isDraft': False,
                   'labels': [], 'body': ''} for number in range(1, 206)]
    many_calls = []
    triage.gh = fake_triage_gh([])
    globals()['gh'] = fake_ledger_gh(many_pulls, many_calls)
    try:
        _, limited_pulls = read('o/r', labels)
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    text = sections('o/r', read_issues, read_pulls, labels, everyone, edges)
    cases = [
        ('now header counts work in progress without a limit',
         ('## Now (WIP 4)' in text, '## Now (WIP 4/' in text), (True, False)),
        ('now has claimed issue', '- #3 active: calef' in text, True),
        ('now has lane', '- #7 lane: opencode@h/ses_a' in text, True),
        ('now lists a draft lane', '- #8 draft: opencode@h/ses_b' in text, True),
        ('next has ready issue', '- #2 ready' in text, True),
        ('blocked has hold', '- #4 held: needs-bench' in text, True),
        ('blocked has dependency', '- #5 waits: Blocked-by: #2' in text, True),
        ('blocked has spaced dependency', '- #12 spaced: Blocked-by: #2' in text, True),
        ('blocked names a still-blocking edge',
         '- #5 waits: Blocked-by: #20' in sections(
             'o/r', read_issues, read_pulls, labels, everyone, [('o/r#20', 'o/r#5')]), True),
        ('still-blocking edge in Dependencies',
         '- o/r#5: waits on o/r#20' in sections(
             'o/r', read_issues, read_pulls, labels, everyone, [('o/r#20', 'o/r#5')]), True),
        ('cleared edge is not blocked',
         '- #5 waits: Blocked-by:' in sections(
             'o/r', read_issues, read_pulls, labels, everyone, []), False),
        ('cleared edge is in Next',
         '\n- #5 waits\n' in sections(
             'o/r', read_issues, read_pulls, labels, everyone, []), True),
        ('request listed', '- #6 request' in text, True),
        ('dependency edge', '- o/r#5: waits on o/r#2' in text, True),
        ('spaced dependency edge', '- o/r#12: waits on o/r#2' in text, True),
        ('untriaged count', '- untriaged: 2' in text, True),
        ('ledger issue is absent', '#9' in text or 'ledger-issue' in text, False),
        ('lease issue is absent', '#13' in text or 'lease-issue' in text, False),
        ('outbox pending issue is absent',
         '#14' in text or 'outbox-pending-issue' in text, False),
        ('outbox sent issue is absent',
         '#15' in text or 'outbox-sent-issue' in text, False),
        ('open issue count excludes ledger and ignored', '- open issues: 11' in text, True),
        ('assigned issue is in Now', '- #10 claimed: calef' in text, True),
        ('assigned issue is counted once', text.count('#10'), 1),
        ('assigned issue is not untriaged', '- untriaged: 2' in text, True),
        ('closed label unassigned issue is not untriaged', '- untriaged: 2' in text, True),
        ('closed ready label issue is read and absent from Next and ready count',
         (17 in [i['number'] for i in read_issues],
          '- #17 closed-ready' not in text,
          '- ready: 1' in text,
          [i['number'] for i in triage.ready(read_issues, labels)].count(17)),
         (True, True, True, 0)),
        ('read queries open issues and their blockers through the oldest-first GraphQL read',
         (bool(issue_calls)
          and issue_calls[0][:4] == ('api', 'graphql', '--paginate', '--slurp')
          and 'owner=o' in issue_calls[0] and 'name=r' in issue_calls[0]
          and 'query=' + triage.ISSUES_BLOCKERS_QUERY in issue_calls[0]), True),
        ('read keeps the pull request limit 200',
         ({args[:2] for args in many_calls} == {('pr', 'list')}
          and all(limit_of(args) == '1000' for args in many_calls)
          and len(limited_pulls) == 200
          and [limited_pulls[0]['number'], limited_pulls[-1]['number']] == [1, 200]), True),
        ('assigned held issue stays blocked', '- #11 heldassigned: needs-bench' in text,
         True),
        ('assigned held issue is not in Now', '#11 heldassigned: calef' in text, False),
        ('next is in priority order',
         sections('o/r', [
             {'number': number, 'title': title, 'labels': [{'name': 'triaged'}],
              'assignees': [], 'body': body, **({'priority': priority} if priority else {})}
             for number, title, body, priority in (
                 (20, 'none', '', None), (21, 'low', '**Priority:** low', 'low'),
                 (22, 'high', '**Priority:** high', 'high'))
         ], [], labels, everyone).split('## Next (ordered)\n')[1].split('\n\n')[0],
         '- #22 high\n- #20 none\n- #21 low'),
        ('health counts open issues at each Priority level',
         '- priority: urgent 1, high 1, medium 1, low 1' in sections('o/r', [
             {'number': 30, 'title': 'urgent', 'labels': [{'name': 'escaped-defect'}],
              'assignees': [], 'body': 'Severity: high\n', 'priority': 'urgent'},
             {'number': 31, 'title': 'high', 'labels': [], 'assignees': [],
              'body': '', 'priority': 'high'},
             {'number': 32, 'title': 'medium', 'labels': [], 'assignees': [],
              'body': '**Priority:** medium\n', 'priority': 'medium'},
             {'number': 33, 'title': 'low', 'labels': [], 'assignees': [],
              'body': '**Priority:** low\n', 'priority': 'low'},
             {'number': 34, 'title': 'none', 'labels': [], 'assignees': [], 'body': ''},
         ], [], labels, everyone), True),
        ('health counts a body Priority line with a medium field as medium',
         '- priority: urgent 0, high 0, medium 1, low 0' in sections('o/r', [
             {'number': 35, 'title': 'text high field medium', 'labels': [],
              'assignees': [], 'body': '**Priority:** high\n', 'priority': 'medium'},
         ], [], labels, everyone), True),
        ('health counts a body Priority line with no field in none',
         '- priority: urgent 0, high 0, medium 0, low 0' in sections('o/r', [
             {'number': 36, 'title': 'text high no field', 'labels': [],
              'assignees': [], 'body': '**Priority:** high\n'},
         ], [], labels, everyone), True),
        ('default ledger label', labels['ledger'], 'repo-ledger'),
        ('default holds', labels['holds'],
         ('needs-architect', 'needs-bench', 'needs-owner', 'needs-settings', 'batching')),
        ('default ignore labels', labels['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('default ready', labels['ready'], ('triaged', 'agent-ready')),
    ]

    next_ready = [
        {'number': 1, 'title': 'low blocker', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': '', 'priority': 'low'},
        {'number': 2, 'title': 'high', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': '', 'priority': 'high'},
        {'number': 3, 'title': 'medium', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': '', 'priority': 'medium'},
    ]
    waiting_issues = [{**issue, 'ref': f"o/r#{issue['number']}", 'repository': 'o/r',
                       'private': False, 'accepted': True} for issue in next_ready]
    waiting_order_map, waiting_cycles = deps.waiting_order(
        waiting_issues, [('o/r#1', 'o/r#2')])
    next_with_waiting = sections(
        'o/r', next_ready, [], labels, everyone, [('o/r#1', 'o/r#2')],
        {'order': waiting_order_map, 'cycles': waiting_cycles})
    cases.append((
        'next shows the bracket of a low blocker raised by a high issue behind it',
        next_with_waiting.split('## Next (ordered)\n')[1].split('\n\n')[0],
        '- #1 low blocker [low, high from o/r#2]\n- #3 medium'))

    backlog_issues = [
        {'number': 50, 'title': 'backlog high', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': '', 'priority': 'high', 'status': 'Backlog'},
        {'number': 51, 'title': 'todo low', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': '', 'priority': 'low', 'status': 'Todo'},
    ]
    saved_backlog_gate = triage.backlog_gate
    try:
        triage.backlog_gate = lambda: True
        gated_text = sections('o/r', backlog_issues, [], labels, everyone)
        triage.backlog_gate = lambda: False
        open_text = sections('o/r', backlog_issues, [], labels, everyone)
    finally:
        triage.backlog_gate = saved_backlog_gate
    gated_next = gated_text.split('## Next (ordered)\n')[1].split('\n\n')[0]
    open_next = open_text.split('## Next (ordered)\n')[1].split('\n\n')[0]
    cases += [
        ('next leaves out a Backlog issue when backlog_gate is true',
         (gated_next, '- ready: 2' in gated_text), ('- #51 todo low', True)),
        ('next lists a Backlog issue when backlog_gate is false',
         open_next, '- #50 backlog high\n- #51 todo low'),
    ]

    with tempfile.TemporaryDirectory() as policy_dir:
        policy_file = os.path.join(policy_dir, 'orchestrator.toml')
        before_policy = os.environ.get('AGENT_WORKFLOW_ORCHESTRATOR')
        try:
            with open(policy_file, 'w', encoding='utf-8') as f:
                f.write('[pass]\nstart_backlog = false\n')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy_file
            gate_file_on = triage.backlog_gate()
            gated_file_text = sections('o/r', backlog_issues, [], labels, everyone)
            with open(policy_file, 'w', encoding='utf-8') as f:
                f.write('[pass]\nstart_backlog = true\n')
            gate_file_off = triage.backlog_gate()
            open_file_text = sections('o/r', backlog_issues, [], labels, everyone)
        finally:
            if before_policy is None:
                os.environ.pop('AGENT_WORKFLOW_ORCHESTRATOR', None)
            else:
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = before_policy
    gated_file_next = gated_file_text.split('## Next (ordered)\n')[1].split('\n\n')[0]
    open_file_next = open_file_text.split('## Next (ordered)\n')[1].split('\n\n')[0]
    cases += [
        ('next policy file start_backlog gates a Backlog issue',
         (gate_file_on, gated_file_next, gate_file_off, open_file_next),
         (True, '- #51 todo low', False, '- #50 backlog high\n- #51 todo low')),
    ]

    date_issues = [
        {'number': 40, 'title': 'future', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Not before: 2026-12-21; next weekly run'},
        {'number': 41, 'title': 'today', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Not before: 2026-12-20; next weekly run'},
        {'number': 42, 'title': 'malformed', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Not before: 2026-02-30; next weekly run'},
    ]
    saved_triage_now = triage.now
    try:
        triage.now = lambda: datetime.datetime(
            2026, 12, 20, 0, 0, tzinfo=datetime.timezone.utc)
        date_text = sections('o/r', date_issues, [], labels, everyone)
    finally:
        triage.now = saved_triage_now
    date_blocked = date_text.split('## Blocked\n')[1].split('\n\n')[0]
    date_next = date_text.split('## Next (ordered)\n')[1].split('\n\n')[0]
    cases += [
        ('date hold lists a future issue under Blocked',
         '- #40 future: Not before 2026-12-21' in date_blocked, True),
        ('date hold leaves a future issue out of Next', '#40' in date_next, False),
        ('date hold lists a malformed line under Blocked',
         '- #42 malformed: Not before line has no valid date' in date_blocked, True),
        ('date hold leaves a malformed issue out of Next', '#42' in date_next, False),
        ('date hold leaves the day itself in Next and counts only it ready',
         (date_next, '- ready: 1' in date_text), ('- #41 today', True)),
    ]

    def stand_in(calls, all_issues, all_pulls, waiting_fail=False):
        """One recording stand-in for `gh` in this module, `triage` and `deps`."""

        def with_author(item):
            return {'number': item['number'], 'title': item.get('title'),
                    'isDraft': item.get('isDraft', False), 'body': item.get('body'),
                    'labels': item.get('labels', []),
                    'author': item.get('author') or {'login': 'calef', 'is_bot': False}}

        def fake(*args, input_text=None):
            calls.append(args)
            if args[:2] == ('api', '--paginate') and args[2].startswith('orgs/'):
                return 'calef\n'
            if args[:2] == ('api', 'graphql') and 'query=' + deps.WAITING_QUERY in args:
                if waiting_fail:
                    raise Failure('gh refused')
                nodes = []
                for issue in all_issues:
                    blockers = []
                    for ref in issue.get('blocked_by', ()):
                        repo_name, _, number = ref.partition('#')
                        blockers.append({'number': int(number), 'state': 'OPEN',
                                         'repository': {'nameWithOwner': repo_name}})
                    nodes.append({**as_node(issue), 'title': issue.get('title') or '',
                                  'state': 'OPEN',
                                  'repository': {'nameWithOwner': issue.get('repository', 'o/r'),
                                                 'isPrivate': issue.get('private', False)},
                                  'blockedBy': {'totalCount': len(blockers),
                                                'nodes': blockers}})
                return json.dumps([{'data': {'search': {
                    'issueCount': len(nodes), 'nodes': nodes,
                    'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}])
            if args[:2] == ('api', 'graphql'):
                return json.dumps(issue_pages([as_node(issue) for issue in all_issues]))
            if args[:2] == ('pr', 'list'):
                if (args[7] not in ('number,title,isDraft,labels,body,author',
                                    'number,body,author,labels')
                        or limit_of(args) != '1000'):
                    raise AssertionError(args)
                return json.dumps([with_author(pull) for pull in all_pulls])
            if args[:2] == ('issue', 'list'):
                return json.dumps([with_author(issue) for issue in all_issues])
            if args[0] == 'api' and args[1].startswith('repos/') and '--jq' in args:
                return json.dumps({'state': 'open'})
            raise AssertionError(args)

        return fake

    # 201 untriaged issues over three pages: the oldest must still be read.
    fresh = [{'number': number, 'title': f'fresh-{number}'} for number in range(101, 302)]
    fresh_calls = []
    triage.gh = fake_triage_gh(fresh, page_size=100)
    globals()['gh'] = fake_ledger_gh(pulls, fresh_calls)
    try:
        fresh_issues, fresh_pulls = read('o/r', labels)
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    fresh_text = sections('o/r', fresh_issues, fresh_pulls, labels, everyone)
    cases.append(
        ('read reads every open issue past 200',
         (len(fresh_issues), '- open issues: 201' in fresh_text, '- untriaged: 201' in fresh_text),
         (201, True, True)))

    unowned = sections('o/r', [], [
        {'number': 30, 'title': 'unowned', 'isDraft': True, 'labels': [],
         'body': '**Lane:** `z` · **Owner:** `none`'}], labels, everyone)
    cases.append(('now lists a lane that nobody owns',
                  ('- #30 unowned: none' in unowned, '## Now (WIP 1)' in unowned), (True, True)))
    other = sections('o/r', [], [
        {'number': 31, 'title': 'other', 'isDraft': False, 'labels': [],
         'body': 'A fix.\n**Owner:** `opencode@h/ses_c`'}], labels, everyone)
    cases.append(('now leaves out a pull request that is no lane',
                  ('#31' in other, '## Now (WIP 0)' in other), (False, True)))

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[labels]\nledger = "ledger-x"\nledger_title = "Ledger X"\n'
                    'ledger_description = "Custom ledger."\nready = ["go"]\nholds = ["wait"]\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': override_path})
        alt_labels = alt['labels']
        alt_text = sections('o/r', read_issues, read_pulls, alt_labels, everyone, edges)
        cases += [
            ('override ledger label', alt_labels['ledger'], 'ledger-x'),
            ('override labels keep the WIP header without a limit',
             ('## Now (WIP 5)' in alt_text and '## Now (WIP 5/' not in alt_text), True),
        ]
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

        custom_ignore_path = os.path.join(tmp, 'custom-ignore.toml')
        with open(custom_ignore_path, 'w', encoding='utf-8') as f:
            f.write('[lease]\nlabel = "lease-rows"\n'
                    '[outbox]\npending_label = "pending-mail"\n'
                    'sent_label = "sent-mail"\n')
        custom = config.load(env={'REPO_OWNER_CONFIG': custom_ignore_path})
        custom_labels = custom['labels']
        custom_issues = [
            {'number': 20, 'title': 'custom-lease', 'labels': [{'name': 'lease-rows'}],
             'assignees': [], 'body': ''},
            {'number': 21, 'title': 'custom-pending',
             'labels': [{'name': 'pending-mail'}], 'assignees': [], 'body': ''},
            {'number': 22, 'title': 'custom-sent', 'labels': [{'name': 'sent-mail'}],
             'assignees': [], 'body': ''},
            {'number': 23, 'title': 'fresh-custom', 'labels': [], 'assignees': [],
             'body': ''},
        ]

        custom_calls = []
        triage.gh = fake_triage_gh([as_node(issue) for issue in custom_issues])
        globals()['gh'] = fake_ledger_gh(pulls, custom_calls)
        try:
            custom_read, custom_pulls = read('o/r', custom_labels)
        finally:
            globals()['gh'] = saved_gh
            triage.gh = saved_triage_gh
        custom_text = sections('o/r', custom_read, custom_pulls, custom_labels, everyone)
        cases += [
            ('custom lease label added to ignore',
             'lease-rows' in custom_labels['ignore'], True),
            ('custom outbox pending label added to ignore',
             'pending-mail' in custom_labels['ignore'], True),
            ('custom outbox sent label added to ignore',
             'sent-mail' in custom_labels['ignore'], True),
            ('custom ignored issues are not read',
             [issue['number'] for issue in custom_read], [23]),
            ('custom ignored issues are not counted',
             ('- open issues: 1' in custom_text
              and '- untriaged: 1' in custom_text), True),
            ('custom ignored issues are absent from text',
             any(f'#{n}' in custom_text for n in (20, 21, 22)), False),
        ]

        render_path = os.path.join(tmp, 'render.toml')
        with open(render_path, 'w', encoding='utf-8') as f:
            f.write('[triage]\nbudget = 5\n')
        retired_path = os.path.join(tmp, 'retired.toml')
        with open(retired_path, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = 8\n')
        saved_env = os.environ.get(config.ENV)
        saved_gh = globals()['gh']
        saved_deps_gh = deps.gh
        render_calls = []
        triage.gh = globals()['gh'] = deps.gh = stand_in(render_calls, issues, pulls)
        out = io.StringIO()
        err = io.StringIO()
        try:
            os.environ[config.ENV] = render_path
            with contextlib.redirect_stdout(out):
                code = main(['render', 'o/r'])
            first_render_calls = list(render_calls)
            os.environ[config.ENV] = retired_path
            with contextlib.redirect_stderr(err):
                retired_code = main(['render', 'o/r'])
        finally:
            globals()['gh'] = saved_gh
            triage.gh = saved_triage_gh
            deps.gh = saved_deps_gh
            if saved_env is None:
                del os.environ[config.ENV]
            else:
                os.environ[config.ENV] = saved_env
        state_calls = [call[1] for call in first_render_calls
                       if call[:1] == ('api',) and call[2:3] == ('--jq',)
                       and call[1].startswith('repos/')]
        cases += [
            ('render prints the Now count without a limit',
             (code, '## Now (WIP 4)' in out.getvalue(),
              '## Now (WIP 4/' not in out.getvalue()), (0, True, True)),
            ('render reads the edges',
             '- o/r#5: waits on o/r#2' in out.getvalue(), True),
            ('render reads no issue list and one pull request list',
             (len([call for call in first_render_calls if call[:2] == ('issue', 'list')]),
              len([call for call in first_render_calls
                   if call[:2] == ('pr', 'list') and limit_of(call) == '1000'])),
             (0, 1)),
            ('render reads no state for an open item or open native blocker',
             ([call for call in state_calls
               if call in ('repos/o/r/issues/2', 'repos/x/y/issues/9')],
              state_calls.count('repos/o/r/issues/99'),
              state_calls),
             ([], 1, ['repos/o/r/issues/99'])),
            ('retired ledger config is refused by render',
             (retired_code, 'unknown section [ledger]' in err.getvalue()), (1, True)),
        ]

        fail_issues = [
            {'number': 1, 'title': 'low', 'labels': [{'name': 'triaged'}],
             'assignees': [], 'body': '', 'priority': 'low'},
            {'number': 2, 'title': 'high', 'labels': [{'name': 'triaged'}],
             'assignees': [], 'body': 'Blocked-by: #1', 'priority': 'high'},
            {'number': 3, 'title': 'medium', 'labels': [{'name': 'triaged'}],
             'assignees': [], 'body': '', 'priority': 'medium'},
        ]
        fail_calls = []
        fail_out, fail_err = io.StringIO(), io.StringIO()
        triage.gh = globals()['gh'] = deps.gh = stand_in(
            fail_calls, fail_issues, [], waiting_fail=True)
        try:
            os.environ[config.ENV] = render_path
            with contextlib.redirect_stdout(fail_out), contextlib.redirect_stderr(fail_err):
                fail_code = main(['render', 'o/r'])
        finally:
            globals()['gh'] = saved_gh
            triage.gh = saved_triage_gh
            deps.gh = saved_deps_gh
            if saved_env is None:
                del os.environ[config.ENV]
            else:
                os.environ[config.ENV] = saved_env
        fail_next = fail_out.getvalue().split('## Next (ordered)\n')[1].split('\n\n')[0]
        cases += [
            ('render falls back when the waiting graph cannot be read',
             (fail_code, fail_next, fail_err.getvalue()),
             (0, '- #3 medium\n- #1 low', 'triage: waiting graph not read\n')),
        ]

    def outsider(number, title, body='', labels_of=('triaged',)):
        return {'number': number, 'title': title, 'body': body, 'assignees': [],
                'labels': [{'name': name} for name in labels_of],
                'author': {'login': 'stranger', 'is_bot': False}}

    gate_issues = [
        outsider(60, 'SENTINEL-ISSUE-TITLE', 'SENTINEL-ISSUE-BODY'),
        outsider(61, 'SENTINEL-FAILS'),
        outsider(62, 'welcome', labels_of=('triaged', 'intake-untrusted')),
    ]
    gate_pulls = [
        {**outsider(70, 'SENTINEL-PULL-TITLE',
                    '**Lane:** `a` · **Owner:** `SENTINEL-OWNER`'), 'isDraft': True},
        {**outsider(71, 'guest', '**Lane:** `b` · **Owner:** `opencode@h/ses_d`'),
         'isDraft': False},
    ]

    acceptance_at = []

    def fake_acceptance(repository, item, trust_of, run=None):
        acceptance_at.append(len(gate_calls))
        if item['number'] == 61:
            raise config.Failure('the check failed')
        return trust.Verdict(item['number'] in (62, 71), 'faked')

    gate_calls = []
    saved_env = os.environ.pop(config.ENV, None)
    saved_gh = globals()['gh']
    saved_deps_gh = deps.gh
    saved_acceptance = trust.acceptance
    out = io.StringIO()
    try:
        triage.gh = globals()['gh'] = deps.gh = stand_in(
            gate_calls, gate_issues, gate_pulls)
        trust.acceptance = fake_acceptance
        with contextlib.redirect_stdout(out):
            gate_code = main(['render', 'o/r'])
    finally:
        trust.acceptance = saved_acceptance
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
        deps.gh = saved_deps_gh
        if saved_env is not None:
            os.environ[config.ENV] = saved_env
    gated = out.getvalue()
    parts = {}
    for line in gated.split('\n'):
        if line.startswith('## '):
            parts[line[3:].split('(')[0].strip().casefold()] = []
        elif parts:
            next(reversed(parts.values())).append(line)
    withheld = parts.get('blocked', [])
    org_reads = [args[2] for args in gate_calls
                 if args[:2] == ('api', '--paginate') and args[2].startswith('orgs/')]
    issue_read = next((i for i, args in enumerate(gate_calls)
                       if args[:2] == ('api', 'graphql')
                       and 'query=' + triage.ISSUES_BLOCKERS_QUERY in args), None)
    pull_read = next((i for i, args in enumerate(gate_calls)
                      if args[:2] == ('pr', 'list') and limit_of(args) == '1000'), None)
    verdict_read = min(acceptance_at) if acceptance_at else None
    cases += [
        ('render withholds an unaccepted issue',
         (gate_code, '- #60 untrusted intake' in withheld, 'SENTINEL-ISSUE' in gated,
          '- ready: 1' in gated), (0, True, False, True)),
        ('render withholds an unaccepted pull request',
         ('- #70 untrusted intake' in withheld, 'SENTINEL-PULL' in gated,
          'SENTINEL-OWNER' in gated, any('#70' in line for line in parts.get('now', []))),
         (True, False, False, False)),
        ('render withholds an item whose check fails',
         ('- #61 untrusted intake' in withheld, 'SENTINEL-FAILS' in gated), (True, False)),
        ('render prints an accepted outside issue despite the untrusted label',
         '- #62 welcome' in parts.get('next', []), True),
        ('render prints an accepted outside pull request',
         '- #71 guest: opencode@h/ses_d' in parts.get('now', []), True),
        ('render reads the text before the verdict',
         (issue_read is not None and pull_read is not None and verdict_read is not None
          and issue_read < verdict_read and pull_read < verdict_read,
          len([args for args in gate_calls if args[:2] == ('api', 'graphql')
               and 'query=' + triage.ISSUES_BLOCKERS_QUERY in args]),
          len([args for args in gate_calls if args[:2] == ('pr', 'list')
               and limit_of(args) == '1000'])),
         (True, 1, 1)),
        ('render loads trust once',
         (sorted(org_reads), len(org_reads) > 0),
         (sorted({f'orgs/{org}/members?per_page=100'
                  for org in settings['trust']['organizations']}), True)),
    ]

    cases += [
        ('docstring names the configured ledger label',
         '`labels.ledger`' in __doc__, True),
        ('docstring avoids shipped label names',
         any(name in __doc__ for name in (
             'repo-ledger', 'repo-owners', 'outbound-pending', 'outbound-sent')), False),
        ('docstring names no wip_limit', 'wip_limit' in __doc__, False),
    ]

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'ledger.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'ledger.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
