#!/usr/bin/env python3
"""Render the roadmap and dependency ledger of one repository.

    ledger.py render <owner>/<repo> [--owner <owner string>] [--write]
    ledger.py --selftest

The ledger is the repo owner's standing report and the roadmap every stakeholder reads. It is one
pinned issue carrying the configured ledger label (`labels.ledger`) in the repository. `render`
prints it; `--write` replaces the body of that issue, creating and pinning it when it does not
exist. When no open issue carries the label but exactly one carries the configured ledger title, that
issue is labeled and used instead: a ledger opened before the label existed is adopted, never
duplicated. Two open issues with that title are refused, and the message names both.

The `Now` header prints the number of work in progress items as `## Now (WIP <n>)`, with no
per-repository limit: the throttle is the organization's launcher slot pool (`agents/repo-owner.md`,
"The top-up").

Sections, in order: Now, Next, Blocked, Requests from, Dependencies, Not doing, Health. The script
fills what GitHub records. Blocked and Dependencies render the active graph from `deps.py` (native
and text edges, cleared edges omitted); a still-blocking closed target is named in Blocked. The
owner edits the prose that GitHub does not record, such as a refusal
reason or the settings state, in the issue itself. On `--write`, the Health lines whose keys the
script does not write are kept, in order, under the rendered Health lines. Issues carrying the
configured ledger label are not counted or listed, and neither are issues carrying a label in the
configured ignore list (`labels.ignore`); the configured `[lease] label` and `[outbox]` pending
and sent labels are added to that list. Health's `untriaged` count uses `triage.py`'s `untriaged`
definition, so it excludes ready, claimed, closed-label, ledger-label and ignored issues exactly as
`triage.py` does. An issue carrying a label in `labels.closed` is not listed in Next and is not
counted in Health's `ready` count, as `triage.ready` excludes it. `Now` lists assigned issues and
every lane: an open pull request whose body starts with the owner line, draft or ready, whatever
owner it names. Open issues are read through
`triage.py`'s paginated `issues()`, so every open issue is read.

Exit 0 on success, 1 when GitHub fails, 2 on bad usage.

BUGS. `read` lists the newest 200 open pull requests; past 200, the oldest pull requests are
missing from every section, and Health undercounts them.
"""

import argparse
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import deps  # noqa: E402
import triage  # noqa: E402

SCRIPT_HEALTH_KEYS = ('open issues', 'open pull requests', 'untriaged', 'ready')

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


def read(repo, labels):
    issues = triage.issues(repo)
    issues = [issue for issue in issues if labels['ledger'] not in names(issue)]
    ignored = set(labels.get('ignore', ()))
    issues = [issue for issue in issues if not (names(issue) & ignored)]
    pulls = json.loads(gh('pr', 'list', '-R', repo, '--state', 'open',
                          '--json', 'number,title,isDraft,labels,body',
                          '--limit', '200') or '[]')
    return issues, pulls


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


def sections(repo, issues, pulls, labels, edges=()):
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
    blocked = []
    requests = []
    for issue in issues:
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
        if request_label in found or 'Request from' in (issue.get('body') or ''):
            requests.append(f"- #{issue['number']} {issue['title']}")
        who = ', '.join(a['login'] for a in issue.get('assignees', []))
        if who:
            now_items.append(f"- #{issue['number']} {issue['title']}: {who}")
        elif not is_ready:
            continue
        else:
            next_items.append(f"- #{issue['number']} {issue['title']}")
    for pull in pulls:
        if not is_lane(pull.get('body')):
            continue
        now_items.append(f"- #{pull['number']} {pull['title']}: "
                         f"{owner_line(pull.get('body')) or 'none'}")
    out.append('## Now (WIP {})'.format(len(now_items)))
    out += now_items or ['- none']
    out.append('')
    out.append('## Next (ordered)')
    out += sorted(next_items, key=lambda line: int(line.split()[1].lstrip('#'))) or ['- none']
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
    out.append(f'- ready: {len(next_items)}')
    return '\n'.join(out)


def render(repo, issues, pulls, owner, labels, edges=()):
    head = [f'# Repo ledger: {repo}', '', f'Updated: {now()} by `{owner}`', '']
    return ('\n'.join(head) + '\n' + sections(repo, issues, pulls, labels, edges)
            + '\n')


def find(repo, label):
    out = gh('api', f'repos/{repo}/issues?state=open'
                    f'&labels={urllib.parse.quote(label)}&per_page=10')
    found = [issue for issue in json.loads(out or '[]') if 'pull_request' not in issue]
    if len(found) > 1:
        raise Failure(f'{len(found)} open issues in {repo} are labeled {label}; keep one')
    return found[0] if found else None


def ensure_label(repo, labels):
    """Create the ledger label if the repository has none. An existing label is left alone."""
    try:
        gh('label', 'create', labels['ledger'], '-R', repo, '--color', '0e8a16',
           '--description', labels['ledger_description'])
    except Failure:
        pass


def title_key(text):
    """A title reduced to its words, so case, spaces and punctuation do not hide a ledger."""
    return ' '.join(re.findall(r'[a-z0-9]+', (text or '').casefold()))


def find_by_title(repo, labels):
    """Use an open issue that carries the ledger title but not its label, or name the ambiguity.

    A ledger opened by hand, or by a script that predates the label, carries the title and no
    label. Adopting it here is what stops the next `--write` from opening a second ledger beside
    the pinned one; two title matches are a person's call, not a guess. The comparison ignores
    case, spaces and punctuation: the hand-opened ledgers measured on 2026-12-18 (UTC) write the
    shipped title as `Repo ledger` or as `repo-ledger`.
    """
    issues = triage.issues(repo)
    title = title_key(labels['ledger_title'])
    found = [issue for issue in issues if title_key(issue.get('title')) == title]
    if not found:
        return None
    if len(found) > 1:
        numbers = ', '.join(f'#{issue["number"]}' for issue in found)
        raise Failure(f'{numbers} in {repo} carry a title matching '
                      f'{labels["ledger_title"]!r}; keep one, or label the one that is the '
                      f'ledger {labels["ledger"]}')
    ensure_label(repo, labels)
    number = found[0]['number']
    gh('issue', 'edit', str(number), '-R', repo, '--add-label', labels['ledger'])
    print(f'ledger: adopted {repo}#{number} (it carried a title matching '
          f'{labels["ledger_title"]!r} without the label {labels["ledger"]})')
    return found[0]


def health_entries(body):
    """The bullet entries of an existing body's Health section, each as its lines."""
    lines = (body or '').split('\n')
    start = next((i + 1 for i, line in enumerate(lines) if line.strip() == '## Health'), None)
    if start is None:
        return []
    entries = []
    for line in lines[start:]:
        if line.startswith('## '):
            break
        if line.startswith('- '):
            entries.append([line])
        elif entries and line.strip():
            entries[-1].append(line)
    return entries


def health_key(line):
    head = line[2:]
    return head.split(':', 1)[0].strip() if ':' in head else None


def merge_health(text, body):
    """Append the existing Health entries whose keys the script does not write."""
    keep = []
    for entry in health_entries(body):
        if health_key(entry[0]) not in SCRIPT_HEALTH_KEYS:
            keep.extend(entry)
    if not keep:
        return text
    return text.rstrip('\n') + '\n' + '\n'.join(keep) + '\n'


def write(repo, text, labels):
    found = find(repo, labels['ledger']) or find_by_title(repo, labels)
    if found:
        text = merge_health(text, found.get('body'))
        gh('issue', 'edit', str(found['number']), '-R', repo, '--body-file', '-',
           input_text=text)
        print(f'ledger: updated {repo}#{found["number"]}')
        return
    ensure_label(repo, labels)
    url = gh('issue', 'create', '-R', repo, '--title', labels['ledger_title'],
             '--label', labels['ledger'], '--body-file', '-', input_text=text).strip()
    print(f'ledger: created {url}')
    number = url.rstrip('/').rsplit('/', 1)[-1]
    try:
        gh('issue', 'pin', number, '-R', repo)
        print(f'ledger: pinned {repo}#{number}')
    except Failure as err:
        print(f'ledger: created, not pinned: {err}', file=sys.stderr)


def main(argv):
    if '--selftest' in argv:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command', choices=('render',))
    parser.add_argument('repo')
    parser.add_argument('--owner', default='unknown')
    parser.add_argument('--write', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    try:
        settings = config.load()
        labels = settings['labels']
        issues, pulls = read(args.repo, labels)
        edges = deps.graph(args.repo)
        text = render(args.repo, issues, pulls, args.owner, labels, edges)
        if args.write:
            write(args.repo, text, labels)
        else:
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
         'assignees': [], 'body': 'Blocked-by: #2'},
        {'number': 6, 'title': 'request', 'labels': [{'name': 'request'}],
         'assignees': [], 'body': 'Request from: nifeos/nife#9'},
        {'number': 9, 'title': 'ledger-issue', 'labels': [{'name': 'repo-ledger'}],
         'assignees': [], 'body': 'Blocked-by: #2'},
        {'number': 10, 'title': 'claimed', 'labels': [],
         'assignees': [{'login': 'calef'}], 'body': ''},
        {'number': 11, 'title': 'heldassigned', 'labels': [{'name': 'needs-bench'}],
         'assignees': [{'login': 'calef'}], 'body': ''},
        {'number': 12, 'title': 'spaced', 'labels': [{'name': 'triaged'}],
         'assignees': [], 'body': 'Blocked by: #2'},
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

    def as_node(issue):
        return {
            'number': issue['number'],
            'title': issue.get('title'),
            'body': issue.get('body'),
            'labels': {'nodes': issue.get('labels', [])},
            'assignees': {'nodes': issue.get('assignees', [])},
        }

    def fake_ledger_gh(pull_items, calls):
        def fake(*args, **kwargs):
            calls.append(args)
            if args[:2] == ('pr', 'list'):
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
    text = sections('o/r', read_issues, read_pulls, labels, edges)
    existing = '\n'.join([
        '# Repo ledger: o/r',
        '',
        '## Health',
        '',
        '- open issues: 99',
        '- settings drift: clean',
        '- weekly: all green',
        '- ready: 99',
    ])
    edits = []

    def fake_write_gh(*args, input_text=None):
        if args[:1] == ('api',):
            return json.dumps([{'number': 42, 'body': existing}])
        if args[:2] == ('issue', 'edit'):
            edits.append(input_text)
            return ''
        raise AssertionError(args)

    globals()['gh'] = fake_write_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            write('o/r', text, labels)
    finally:
        globals()['gh'] = saved_gh
    merged = edits[0] if edits else ''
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
             'o/r', read_issues, read_pulls, labels, [('o/r#20', 'o/r#5')]), True),
        ('still-blocking edge in Dependencies',
         '- o/r#5: waits on o/r#20' in sections(
             'o/r', read_issues, read_pulls, labels, [('o/r#20', 'o/r#5')]), True),
        ('cleared edge is not blocked',
         '- #5 waits: Blocked-by:' in sections(
             'o/r', read_issues, read_pulls, labels, []), False),
        ('cleared edge is in Next',
         '\n- #5 waits\n' in sections(
             'o/r', read_issues, read_pulls, labels, []), True),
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
        ('read queries open issues through the oldest-first GraphQL read',
         (bool(issue_calls)
          and issue_calls[0][:4] == ('api', 'graphql', '--paginate', '--slurp')
          and 'owner=o' in issue_calls[0] and 'name=r' in issue_calls[0]
          and 'query=' + triage.ISSUES_QUERY in issue_calls[0]), True),
        ('read keeps the pull request limit 200',
         ({args[:2] for args in read_calls} == {('pr', 'list')}
          and all(limit_of(args) == '200' for args in read_calls)), True),
        ('assigned held issue stays blocked', '- #11 heldassigned: needs-bench' in text,
         True),
        ('assigned held issue is not in Now', '#11 heldassigned: calef' in text, False),
        ('health keeps settings drift', '- settings drift: clean' in merged, True),
        ('health keeps weekly', '- weekly: all green' in merged, True),
        ('health keeps owner order',
         0 <= merged.find('- settings drift: clean') < merged.find('- weekly: all green'),
         True),
        ('health replaces open issues', '- open issues: 11' in merged
         and merged.count('- open issues:') == 1, True),
        ('health does not duplicate settings drift',
         merged.count('- settings drift:') == 1, True),
        ('default ledger label', labels['ledger'], 'repo-ledger'),
        ('default ledger title', labels['ledger_title'], 'Repo ledger'),
        ('default ledger description', labels['ledger_description'],
         'The roadmap, dependencies and health of this repository.'),
        ('default holds', labels['holds'],
         ('needs-architect', 'needs-bench', 'blocked')),
        ('default ignore labels', labels['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('default ready', labels['ready'], ('triaged', 'agent-ready')),
    ]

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
    fresh_text = sections('o/r', fresh_issues, fresh_pulls, labels)
    cases.append(
        ('read reads every open issue past 200',
         (len(fresh_issues), '- open issues: 201' in fresh_text, '- untriaged: 201' in fresh_text),
         (201, True, True)))

    unowned = sections('o/r', [], [
        {'number': 30, 'title': 'unowned', 'isDraft': True, 'labels': [],
         'body': '**Lane:** `z` · **Owner:** `none`'}], labels)
    cases.append(('now lists a lane that nobody owns',
                  ('- #30 unowned: none' in unowned, '## Now (WIP 1)' in unowned), (True, True)))
    other = sections('o/r', [], [
        {'number': 31, 'title': 'other', 'isDraft': False, 'labels': [],
         'body': 'A fix.\n**Owner:** `opencode@h/ses_c`'}], labels)
    cases.append(('now leaves out a pull request that is no lane',
                  ('#31' in other, '## Now (WIP 0)' in other), (False, True)))

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[labels]\nledger = "ledger-x"\nledger_title = "Ledger X"\n'
                    'ledger_description = "Custom ledger."\nready = ["go"]\nholds = ["wait"]\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': override_path})
        alt_labels = alt['labels']
        alt_text = sections('o/r', read_issues, read_pulls, alt_labels, edges)
        cases += [
            ('override ledger label', alt_labels['ledger'], 'ledger-x'),
            ('override ledger title', alt_labels['ledger_title'], 'Ledger X'),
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
        custom_text = sections('o/r', custom_read, custom_pulls, custom_labels)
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
        triage.gh = fake_triage_gh([as_node(issue) for issue in issues])
        globals()['gh'] = fake_ledger_gh(pulls, [])
        deps.gh = lambda *args: '[]'
        out = io.StringIO()
        err = io.StringIO()
        try:
            os.environ[config.ENV] = render_path
            with contextlib.redirect_stdout(out):
                code = main(['render', 'o/r'])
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
        cases += [
            ('render prints the Now count without a limit',
             (code, '## Now (WIP 4)' in out.getvalue(),
              '## Now (WIP 4/' not in out.getvalue()), (0, True, True)),
            ('retired ledger config is refused by render',
             (retired_code, 'unknown section [ledger]' in err.getvalue()), (1, True)),
        ]

    find_calls = []

    def fake_find_gh(*args, input_text=None):
        find_calls.append(args)
        return json.dumps([
            {'number': 3, 'body': 'x', 'pull_request': {'url': 'https://example/pr/3'}},
            {'number': 4, 'body': 'the ledger'},
        ])

    saved_gh = gh
    globals()['gh'] = fake_find_gh
    try:
        found = find('o/r', 'repo-ledger')
    finally:
        globals()['gh'] = saved_gh
    cases += [
        ('find reads the REST issues endpoint',
         ('api', 'repos/o/r/issues?state=open&labels=repo-ledger&per_page=10')
         in find_calls, True),
        ('find skips pull requests', found['number'], 4),
        ('docstring names the configured ledger label',
         '`labels.ledger`' in __doc__, True),
        ('docstring avoids shipped label names',
         any(name in __doc__ for name in (
             'repo-ledger', 'repo-owners', 'outbound-pending', 'outbound-sent')), False),
        ('docstring names no wip_limit', 'wip_limit' in __doc__, False),
    ]

    # A ledger opened before the label existed is adopted; two candidates are refused.
    adopt_calls = []

    def fake_adopt_gh(*args, input_text=None):
        adopt_calls.append(args)
        if args[:1] == ('label',) or args[:2] == ('issue', 'edit'):
            return ''
        raise AssertionError(args)

    triage.gh = fake_triage_gh([{'number': 21, 'title': labels['ledger_title']},
                                {'number': 22, 'title': 'unrelated'}])
    globals()['gh'] = fake_adopt_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            adopted = find_by_title('o/r', labels)
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    labeled = [args for args in adopt_calls
               if args[:2] == ('issue', 'edit') and '--add-label' in args]
    cases += [
        ('an unlabeled ledger is adopted', adopted['number'], 21),
        ('adoption adds the configured label',
         bool(labeled) and labels['ledger'] in labeled[0], True),
        ('adoption edits the adopted number', labeled[0][2] if labeled else None, '21'),
    ]

    hyphen_calls = []

    def fake_hyphen_gh(*args, input_text=None):
        hyphen_calls.append(args)
        if args[:1] == ('label',) or args[:2] == ('issue', 'edit'):
            return ''
        raise AssertionError(args)

    triage.gh = fake_triage_gh([{'number': 31, 'title': 'repo-ledger'}])
    globals()['gh'] = fake_hyphen_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            hyphenated = find_by_title('o/r', labels)
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    cases += [
        ('a hyphenated hand-written title is adopted', hyphenated['number'], 31),
        ('the hyphenated adoption adds the label',
         any(args[:2] == ('issue', 'edit') and '--add-label' in args
             for args in hyphen_calls), True),
    ]

    def fake_dup_gh(*args, input_text=None):
        raise AssertionError(args)

    triage.gh = fake_triage_gh([{'number': 21, 'title': labels['ledger_title']},
                                {'number': 23, 'title': labels['ledger_title']}])
    globals()['gh'] = fake_dup_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            dup = error_of(lambda: find_by_title('o/r', labels))
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    cases += [
        ('two title matches are refused', dup is not None, True),
        ('the refusal names both numbers',
         bool(dup) and '#21' in dup and '#23' in dup, True),
    ]

    # A ledger title on a later page is still found and adopted.
    adopt_late_calls = []
    late_nodes = ([{'number': number, 'title': f'unrelated-{number}'}
                   for number in range(101, 301)]
                  + [{'number': 301, 'title': labels['ledger_title']}])

    def fake_adopt_late_gh(*args, input_text=None):
        adopt_late_calls.append(args)
        if args[:1] == ('label',) or args[:2] == ('issue', 'edit'):
            return ''
        raise AssertionError(args)

    triage.gh = fake_triage_gh(late_nodes, page_size=100)
    globals()['gh'] = fake_adopt_late_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            adopted_late = find_by_title('o/r', labels)
    finally:
        globals()['gh'] = saved_gh
        triage.gh = saved_triage_gh
    cases += [
        ('ledger title on a later page is adopted',
         adopted_late['number'] if adopted_late else None, 301),
        ('later-page adoption edits the matched number and adds the label',
         any(args[:2] == ('issue', 'edit') and args[2] == '301'
             and '--add-label' in args and labels['ledger'] in args
             for args in adopt_late_calls), True),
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
