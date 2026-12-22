#!/usr/bin/env python3
"""Read the issue and pull request dependency graph of one repository.

    deps.py graph <owner>/<repo> [--json]
    deps.py check <owner>/<repo>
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

An edge whose blocker is a merged pull request or an issue closed as completed no longer blocks.
An issue closed as not planned, or a pull request closed without merging, still blocks. A native
`blockedBy` edge stays in GitHub and is filtered by the graph.

`graph` prints one line per active edge, `blocker -> blocked`. `check` reports a target in this
repository that is not open, a self edge, and every cross-repository target it does not check, and
prints `cleared: <blocker> -> <blocked> (<reason>)` for each edge the graph dropped; a cleared edge
does not change the exit code. Exit 1 when it finds a dangling edge, 0 otherwise.

Both read at most 1000 open issues and 1000 open pull requests of the repository.

Exit 2 on bad usage, 1 when GitHub fails or `check` finds a problem.

The repo-owner configuration is loaded before any GitHub call, so a malformed explicit
configuration path is refused here as it is in the other repo-owner action scripts.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

LINE = re.compile(r'^\s*(?:[-*]\s*)?(blocked[- ]by|blocked[- ]on|blocks|blocking)\s*:\s*(.+?)\s*$',
                  re.I)
FULL = re.compile(r'(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)'
                  r'(?:/(?:issues|pull)/|#)([0-9]+)')
HASH = re.compile(r'#([0-9]+)')

Failure = config.Failure


def gh(*args):
    run = subprocess.run(['gh', *args], capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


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


def items(repo):
    issues = json.loads(gh('issue', 'list', '-R', repo, '--state', 'open',
                           '--json', 'number,body,blockedBy', '--limit', '1000') or '[]')
    pulls = json.loads(gh('pr', 'list', '-R', repo, '--state', 'open',
                          '--json', 'number,body', '--limit', '1000') or '[]')
    out = []
    for item in issues:
        blocked_by = []
        for node in (item.get('blockedBy') or {}).get('nodes') or []:
            target = normalize((node or {}).get('url') or '', repo)
            if target and target not in blocked_by:
                blocked_by.append(target)
        out.append({'ref': f"{repo}#{item['number']}", 'number': item['number'],
                    'kind': 'issue', 'body': item.get('body') or '',
                    'blocked_by': blocked_by})
    for item in pulls:
        out.append({'ref': f"{repo}#{item['number']}", 'number': item['number'],
                    'kind': 'pull-request', 'body': item.get('body') or '',
                    'blocked_by': []})
    return out


def target_state(ref):
    owner_repo, _, number = ref.partition('#')
    try:
        out = gh('api', f'repos/{owner_repo}/issues/{number}')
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
    return {'kind': 'issue', 'state': data.get('state'),
            'state_reason': data.get('state_reason'), 'closed_at': data.get('closed_at'),
            'merged_at': None}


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
        if target.get('state') == 'closed' and target.get('state_reason') == 'completed':
            return f"completed {target.get('closed_at')}"
        return None
    return None


def clears(target):
    return clear_reason(target) is not None


def split_graph(all_items, repo, state):
    """Return (active edges, cleared edge lines)."""
    raw = []
    for item in all_items:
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


def graph(repo):
    all_items = items(repo)
    cache = {}

    def state(ref):
        if ref not in cache:
            cache[ref] = target_state(ref)
        return cache[ref]

    return graph_from(all_items, repo, state)


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('graph', 'check'))
    parser.add_argument('repo')
    parser.add_argument('--json', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        config.load()
        all_items = items(args.repo)
        cache = {}

        def state(ref):
            if ref not in cache:
                cache[ref] = target_state(ref)
            return cache[ref]

        edges, cleared = split_graph(all_items, args.repo, state)
        if args.command == 'graph':
            if args.json:
                print(json.dumps([{'blocker': a, 'blocked': b} for a, b in edges], indent=2))
            else:
                for blocker, blocked in edges:
                    print(f'{blocker} -> {blocked}')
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
        for ref in sorted(external):
            print(f'external: {ref} (not checked)')
        for line in cleared:
            print(line)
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
    settings = config.load(env={})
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
            'holds': ('needs-architect', 'needs-bench', 'blocked'),
            'closed': ('wontfix', 'duplicate', 'invalid'),
            'ledger': 'repo-ledger',
            'ledger_title': 'Repo ledger',
            'ledger_description': 'The roadmap, dependencies and health of this repository.',
            'request': 'request',
            'request_description': 'A request from another repository of the project.',
            'ready_color': 'fbca04',
            'ready_description':
                'Assessed, ordered and claimable unless a hold label says otherwise.',
        },
        'claim': {
            'command': 'script/claim',
        },
        'ledger': {
            'wip_limit': 4,
            'wip_limit_by_repository': {'nifeos/agent_workflow': 16},
        },
        'triage': {'budget': 10, 'age_hours': 24},
        'governance': {
            'decision_maker': 'calef',
        },
        'trust': {
            'organizations': ('nifeos', 'partsfoundry'),
            'bots': ('dependabot[bot]', 'github-actions[bot]', 'nife-smelter[bot]',
                     'partsfoundry-smelter[bot]'),
            'accepted_label': 'intake-accepted',
            'acceptance_not_before': '',
            'untrusted_role': 'intake',
            'untrusted_label': 'intake-untrusted',
            'label_writes_per_run': 30,
            'pull_request_reads_per_run': 20,
        },
        'models': {
            'routes': {
                'repo-owner': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'senior-engineer': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'lane': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'pull-request-reviewer': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
                'junior-engineer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'research-gatherer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'shepherd': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'technical-writer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
                'organization-steward': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
            },
            'trailers': {
                'openrouter/deepseek/deepseek-v4.1-flash-1214': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
                'openrouter/deepseek/deepseek-v4.1-flash-1017': {
                    'name': 'DeepSeek V4.1 Flash',
                    'address': 'noreply@deepseek.com',
                },
            },
        },
    }
    without_ignore = dict(settings)
    without_ignore['labels'] = {k: v for k, v in settings['labels'].items() if k != 'ignore'}
    item_calls = []

    def fake_items_gh(*args):
        item_calls.append(args)
        return '[]'

    real_gh = globals()['gh']
    globals()['gh'] = fake_items_gh
    try:
        items('o/r')
    finally:
        globals()['gh'] = real_gh

    def with_gh(fake, thunk):
        real = globals()['gh']
        globals()['gh'] = fake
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
                       '"closed_at": "2026-12-21T00:01:02Z"}')
    native_reply = ('[{"number": 2, "body": "", "blockedBy": {"nodes": [{"id": "I_kwDOAAAA", '
                    '"number": 3, "state": "OPEN", "title": "a target", "url": '
                    '"https://github.com/o/r/issues/3"}], "totalCount": 1}}]')

    def not_found(*args):
        raise Failure('gh: Not Found (HTTP 404)')

    def fake_issue_list(*args):
        return native_reply if args[0] == 'issue' else '[]'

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
                 'closed_at': '2026-12-21T00:01:02Z'}), True),
        ('clears: not-planned issue blocks',
         clears({'kind': 'issue', 'state': 'closed', 'state_reason': 'not_planned',
                 'closed_at': '2026-12-20T00:00:00Z'}), False),
        ('clears: closed unmerged pull request blocks',
         clears({'kind': 'pull-request', 'state': 'closed', 'merged_at': None}), False),
        ('clear reason merged pull request',
         clear_reason({'kind': 'pull-request', 'merged_at': '2026-12-21T00:31:39Z'}),
         'merged 2026-12-21T00:31:39Z'),
        ('clear reason completed issue',
         clear_reason({'kind': 'issue', 'state': 'closed', 'state_reason': 'completed',
                       'closed_at': '2026-12-21T00:01:02Z'}),
         'completed 2026-12-21T00:01:02Z'),
        ('graph reads native edges',
         graph_from([{'ref': 'o/r#2', 'kind': 'issue', 'body': '',
                      'blocked_by': ['o/r#3']}], 'o/r',
                    lambda ref: {'kind': 'issue', 'state': 'open'}),
         [('o/r#3', 'o/r#2')]),
        ('graph reads text lines',
         graph_from([{'ref': 'o/r#1', 'kind': 'issue', 'body': 'Blocked-by: #2',
                      'blocked_by': []}], 'o/r',
                    lambda ref: {'kind': 'issue', 'state': 'open'}),
         [('o/r#2', 'o/r#1')]),
        ('graph drops a cleared edge',
         graph_from([{'ref': 'o/r#1', 'kind': 'issue', 'body': 'Blocked-by: #2',
                      'blocked_by': []}], 'o/r',
                    lambda ref: {'kind': 'pull-request', 'state': 'closed',
                                 'merged_at': '2026-12-21T00:31:39Z'}),
         []),
        ('split graph lists cleared edge',
         split_graph([{'ref': 'o/r#1', 'kind': 'issue', 'body': 'Blocked-by: #2',
                       'blocked_by': []}], 'o/r',
                     lambda ref: {'kind': 'pull-request', 'state': 'closed',
                                  'merged_at': '2026-12-21T00:31:39Z'}),
         ([], ['cleared: o/r#2 -> o/r#1 (merged 2026-12-21T00:31:39Z)'])),
        ('target state reads merged pull request',
         safe(lambda: with_gh(lambda *args: merged_reply, lambda: target_state('o/r#4'))),
         {'kind': 'pull-request', 'state': 'closed', 'merged_at': '2026-12-21T00:31:39Z',
          'closed_at': '2026-12-21T00:31:40Z'}),
        ('target state reads completed issue',
         safe(lambda: with_gh(lambda *args: completed_reply, lambda: target_state('o/r#5'))),
         {'kind': 'issue', 'state': 'closed', 'state_reason': 'completed',
          'closed_at': '2026-12-21T00:01:02Z', 'merged_at': None}),
        ('target state treats 404 as missing',
         safe(lambda: with_gh(not_found, lambda: target_state('o/r#6'))),
         {'kind': 'missing'}),
        ('target state refuses malformed reply',
         error_of(lambda: with_gh(lambda *args: '[1]', lambda: target_state('o/r#7'))),
         'o/r#7: issue read is malformed'),
        ('items reads native edge nodes',
         safe(lambda: with_gh(fake_issue_list, lambda: items('o/r'))),
         [{'ref': 'o/r#2', 'number': 2, 'kind': 'issue', 'body': '',
           'blocked_by': ['o/r#3']}]),
        ('shipped config equals defaults', settings, config.DEFAULTS),
        ('shipped decision-maker', settings['governance']['decision_maker'], 'calef'),
        ('resolved config keeps prior values', without_ignore, prior_values),
        ('resolved config adds ignore default', settings['labels']['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('items reads past 30', [call[call.index('--limit') + 1] if '--limit' in call else None
                                 for call in item_calls], ['1000', '1000']),
    ]

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = 9\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': override_path})
        cases.append(('override wip limit', alt['ledger']['wip_limit'], 9))
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = [\n')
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
