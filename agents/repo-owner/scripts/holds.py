#!/usr/bin/env python3
"""Record what a `blocked` hold waits for, and list the held issues whose blockers have all landed.

    holds.py landed <owner>/<repo>
    holds.py hold <owner>/<repo> <N> --for <owner>/<repo>#<M> [--for ...]
    holds.py --selftest

`hold` puts `blocked` on one open issue and records what it waits for, each an open issue or pull
request of the trusted organizations. The record is a comment of this one form:

    Held for: <ref>[, <ref>]

    `blocked` comes off when all of these have landed and nothing else holds this issue.

The record of a hold is the newest trusted comment that is exactly that text and is not older than
the label. `hold` refuses an issue that is already held.

`landed` reads the open issues of one repository that carry `blocked`, in number order, and prints
`<ref> owner its blockers have landed: <ref> (<reason>)[, ...]` for each one whose hold looks over,
and `<ref> untrusted intake` for each one the trust gate does not accept, of which it reads nothing
more. It writes nothing on GitHub. The owner decides each row (`agents/repo-owner.md`, "Landed
holds").

The blockers of an issue are those of its record, its native dependencies, the `Blocked-by:` and
`Blocked on:` lines of its body, and the references of the trusted comments
`Dependency cleared: <ref> (<reason>)` posted since the label was put on, or of all of them when
that time is unknown. A comment by an author who is not trusted is never used, so it neither lists
an issue nor takes one off the list.

An issue is listed when it has a blocker and nothing below holds it:

- another hold label, which has its own mover;
- an open trusted `Ask:`, which `ruling.py asks` lists;
- a blocker that has not landed, or an edge into the issue that `deps.graph` prints, which covers a
  `Blocks:` line in another item of the repository;
- in a hold with no record, a label put on after the newest landing, since it was put on for
  another reason. `hold` read each blocker of its record as open just before it wrote the label;
- a trusted comment `Hold kept: <reason>` newer than the newest landing and the label: the owner
  has decided. A later landing puts the issue back on the list.

Exit 0 on success, 1 when GitHub, the configuration or the read of one issue fails, 2 on bad usage.

Name: `holds.py`, `landed`, `hold`, `--for` and the comment forms `Hold kept:` and `Held for:` are
provisional (nifeos/agent_workflow#574).

BUGS. A deleted comment leaves no trace. A hold whose reason names its blocker only in prose has no
blocker here and is not listed. A blocker closed without landing still blocks and is not listed. At
most 1000 held issues are read. A `Blocks:` line in an item of another repository is not seen,
since `deps.graph` reads one repository. A person who adds `blocked` between the read of `hold`
and its write is not noticed, and the record then explains a hold that has a second reason. When
the comment fails after the label, or GitHub takes the label from a call that then fails, the issue
is held with no record, and only the error of that run says so. `hold` does not ask whether the
issue is accepted, as `triage.py hold` does not, and `landed` reports an issue that is not as
`untrusted intake`. A hold whose only edge is a `Blocks:` line in another item is not listed once
that item closes, since `deps.graph` reads open items.
"""

import contextlib
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import deps  # noqa: E402
import ruling  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

HOLD = ruling.HOLD
CLEARED = re.compile(r'Dependency cleared: (\S+) \([^\n]+\)')
KEPT = 'Hold kept: '
HELD = ('Held for: {refs}\n\n'
        '`blocked` comes off when all of these have landed and nothing else holds this issue.')
RECORD = re.compile(re.escape(HELD).replace(re.escape('{refs}'), '(.+)'))
USAGE = __doc__.split('\n\n')[1]


def gh(*args):
    try:
        run = subprocess.run(['gh', *args], capture_output=True, text=True,
                             timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise config.Failure(f'gh timed out after {config.GH_TIMEOUT} s')
    if run.returncode != 0:
        raise config.Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def parsed(out, what):
    """The JSON list in one answer of `gh`."""
    try:
        found = json.loads(out)
    except ValueError:
        raise config.Failure(f'{what}: the answer is not JSON')
    if not isinstance(found, list):
        raise config.Failure(f'{what}: the answer is not a list')
    return found


def held_issues(repo):
    """The open issues that carry the hold label, in number order."""
    listed = parsed(gh('issue', 'list', '-R', repo, '--state', 'open', '--label', HOLD,
                       '--json', 'number,author,labels,body,blockedBy', '--limit', '1000'), repo)
    for issue in listed:
        number = issue.get('number') if isinstance(issue, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: an issue in the list has no number')
    return sorted(listed, key=lambda issue: issue['number'])


def check_issue(issue):
    """Refuse a listed issue whose labels, author or body cannot be read."""
    labels = issue.get('labels')
    if not isinstance(labels, list) or not all(
            isinstance(label, dict) and isinstance(label.get('name'), str) for label in labels):
        raise config.Failure('the issue has no label list')
    author = issue.get('author')
    if not isinstance(author, dict) or not isinstance(author.get('login'), str):
        raise config.Failure('the issue has no author')
    if not isinstance(issue.get('body'), str):
        raise config.Failure('the issue has no body')


def trusted_comments(repo, number, trusted):
    """The comments of one issue whose author is trusted."""
    path = f'repos/{repo}/issues/{number}/comments?per_page=100'
    pages = parsed(gh('api', '--paginate', '--slurp', path), path)
    if not all(isinstance(page, list) for page in pages):
        raise config.Failure(f'{path}: a page is not a list')
    kept = []
    for comment in (comment for page in pages for comment in page):
        if (not isinstance(comment, dict) or 'user' not in comment
                or not isinstance(comment['user'], (dict, type(None)))):
            raise config.Failure(f'{path}: a comment has no author')
        if not ruling.trusted_ask(comment['user'], trusted):
            continue
        if not all(isinstance(comment.get(key), str) for key in ('body', 'created_at')):
            raise config.Failure(f'{path}: a comment has no body or time')
        kept.append(comment)
    return kept


def labelled_since(events):
    """The time of the newest `labeled` event for the hold, or None when it is unknown."""
    times = [event['created_at'] for event in events or []
             if event['event'] == 'labeled' and event['label'] == HOLD]
    return max(times, default=None)


def blockers(repo, issue, comments, since):
    """The references this issue waits on or has waited on."""
    native = issue.get('blockedBy')
    nodes = native.get('nodes') if isinstance(native, dict) else None
    if not isinstance(nodes, list):
        raise config.Failure('the issue has no list of native dependencies')
    total = native.get('totalCount')
    if not isinstance(total, int) or isinstance(total, bool) or total > len(nodes):
        raise config.Failure('GitHub gave only some of its native dependencies')
    found = set()
    for node in nodes:
        url = node.get('url') if isinstance(node, dict) else None
        target = deps.normalize(url, repo) if isinstance(url, str) else None
        if target is None:
            raise config.Failure('a native dependency cannot be read')
        found.add(target)
    found.update(target for kind, target in deps.refs(issue['body'], repo)
                 if kind == 'blocked-by')
    for comment in comments:
        cleared = CLEARED.fullmatch(comment['body'].rstrip())
        if cleared is None or (since is not None and comment['created_at'] < since):
            continue
        ref = cleared.group(1)
        if deps.FULL.fullmatch(ref) or deps.HASH.fullmatch(ref):
            found.add(deps.normalize(ref, repo))
    return sorted(found)


def record(comments, since):
    """The references in the record of this hold, or an empty list when it has none."""
    found = []
    for comment in sorted(comments, key=lambda comment: comment['created_at']):
        if since is not None and comment['created_at'] < since:
            continue
        match = RECORD.fullmatch(comment['body'].rstrip())
        if match is None:
            continue
        refs = match.group(1).split(', ')
        if all(deps.ISSUE_REF.fullmatch(ref) for ref in refs):
            found = refs
    return found


def landing(ref):
    """`(reason, time)` when the blocker has landed, or None while it still blocks."""
    target = deps.target_state(ref)
    if target['kind'] != 'missing' and (
            target.get('state') not in ('open', 'closed')
            or not isinstance(target.get('merged_at'), (str, type(None)))):
        raise config.Failure(f'{ref}: the state of the blocker cannot be read')
    reason = deps.clear_reason(target)
    if reason is None:
        return None
    at = target.get('merged_at') or target.get('closed_at')
    if not isinstance(at, str):
        raise config.Failure(f'{ref}: the blocker has no time of landing')
    return reason, at


class Graph:
    """The active edges of one repository, read at most once, when an issue first needs them."""

    def __init__(self, repo, settings, trusted):
        self.arguments = (repo, settings, trusted)
        self.edges = None
        self.failure = None

    def blocks(self, ref):
        """True when an active edge leads into `ref`."""
        if self.edges is None and self.failure is None:
            try:
                self.edges = deps.graph(*self.arguments)
            except config.Failure as err:
                self.failure = err
            except (ValueError, KeyError, TypeError, AttributeError) as err:
                self.failure = config.Failure(f'the graph read is malformed: {err!r}')
        if self.failure is not None:
            raise self.failure
        return any(blocked.lower() == ref.lower() for _, blocked in self.edges)


def look(repo, issue, labels, trusted, graph):
    """The line to print for one held issue, or None when it stays held."""
    check_issue(issue)
    number = issue['number']
    ref = f'{repo}#{number}'
    if not triage.issue_accepted(repo, issue, trusted, run=gh):
        return f'{ref} untrusted intake'
    if triage.names(issue) & (set(labels['holds']) - {HOLD}):
        return None
    comments = trusted_comments(repo, number, trusted)
    ask = ruling.newest_ask(comments, lambda user: True)
    if ask is not None and not ruling.ask_ruled(comments, trusted, ask['created_at']):
        return None
    since = labelled_since(trust.timeline(repo, number, run=gh))
    recorded = record(comments, since)
    waited_on = sorted({*blockers(repo, issue, comments, since), *recorded})
    if not waited_on:
        return None
    landed_on = []
    for target in waited_on:
        found = landing(target)
        if found is None:
            return None
        landed_on.append((target, *found))
    if graph.blocks(ref):
        return None
    newest = max(at for _, _, at in landed_on)
    if not recorded and since is not None and newest < since:
        return None
    floor = newest if since is None else max(newest, since)
    if any(comment['body'].startswith(KEPT) and comment['body'][len(KEPT):].strip()
           and comment['created_at'] > floor for comment in comments):
        return None
    listed = ', '.join(f'{target} ({reason})' for target, reason, _ in landed_on)
    return f'{ref} owner its blockers have landed: {listed}'


def landed(repo, settings):
    """Print each held issue whose blockers have landed, and change nothing."""
    trusted = trust.load_trust(settings, run=gh)
    graph = Graph(repo, settings, trusted)
    code = 0
    for issue in held_issues(repo):
        try:
            line = look(repo, issue, settings['labels'], trusted, graph)
        except config.Failure as err:
            print(f'holds.py: {repo}#{issue["number"]}: {err}', file=sys.stderr)
            code = 1
            continue
        if line is not None:
            print(line)
    return code


def waited_for(values, ref, organizations):
    """The `--for` values of `hold`, each once, or a Failure that names the one refused."""
    found = {}
    for value in values:
        match = deps.ISSUE_REF.fullmatch(value)
        if match is None:
            raise config.Failure(f'{value}: not <owner>/<repo>#<number>')
        if match.group(1).split('/')[0].lower() not in {org.lower() for org in organizations}:
            raise config.Failure(f'{value}: not in a trusted organization')
        if match.group(2).startswith('0'):
            raise config.Failure(f'{value}: the number begins with 0')
        if value.lower() == ref.lower():
            raise config.Failure(f'{value}: an issue cannot wait for itself')
        found.setdefault(value.lower(), value)
    return list(found.values())


def check_holdable(repo, number, labels):
    """Refuse what `hold` cannot put on hold: all but an open issue that nothing holds."""
    ref = f'{repo}#{number}'
    try:
        found = json.loads(gh('api', f'repos/{repo}/issues/{number}'))
    except ValueError:
        raise config.Failure(f'{ref}: the answer is not JSON')
    if not isinstance(found, dict) or not isinstance(found.get('state'), str):
        raise config.Failure(f'{ref}: the issue has no state')
    listed = found.get('labels')
    if not isinstance(listed, list) or not all(
            isinstance(label, dict) and isinstance(label.get('name'), str) for label in listed):
        raise config.Failure(f'{ref}: the issue has no label list')
    if found.get('pull_request') is not None:
        raise config.Failure(f'{ref} is a pull request')
    if found['state'] != 'open':
        raise config.Failure(f'{ref} is not open')
    holding = sorted(triage.names(found) & {*labels['holds'], HOLD})
    if holding:
        raise config.Failure(f'{ref} is already held by {", ".join(holding)}; say the second '
                             'reason in a comment')


def write_record(repo, number, refs, trusted):
    """Post the record, or raise a Failure that says why no script will read it."""
    out = gh('api', f'repos/{repo}/issues/{number}/comments', '-f',
             f'body={HELD.format(refs=refs)}')
    try:
        login = json.loads(out)['user']['login']
    except (ValueError, KeyError, TypeError):
        login = None
    if not isinstance(login, str):
        raise config.Failure('the answer to the comment names no author')
    if not trust.author_trusted(login, trusted):
        raise config.Failure(f'the author of the comment, {login}, is not trusted, so no script '
                             'will read it')


def hold(repo, number, values, settings):
    """Put one issue on hold for `values`, and record them."""
    ref = f'{repo}#{number}'
    wanted = waited_for(values, ref, settings['trust']['organizations'])
    check_holdable(repo, number, settings['labels'])
    for value in wanted:
        target = deps.target_state(value)
        if (target['kind'] == 'missing' or target.get('state') != 'open'
                or target.get('merged_at')):
            raise config.Failure(f'{value}: not open, so there is nothing to wait for')
    trusted = trust.load_trust(settings, run=gh)
    triage.ensure_label(repo, HOLD, 'd93f0b', 'Held: not claimable until the hold is cleared.')
    gh('issue', 'edit', number, '-R', repo, '--add-label', HOLD)
    refs = ', '.join(wanted)
    try:
        write_record(repo, number, refs, trusted)
    except config.Failure as err:
        raise config.Failure(
            f'{ref}: the reason is not recorded: {err}. `{HOLD}` stays on; take it off with '
            f'`triage.py release {repo} {number} --label {HOLD}`, then run `hold` again')
    print(f'{ref} held for {refs}')
    return 0


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    if len(argv) == 2 and argv[0] == 'landed' and ruling.REPOSITORY.fullmatch(argv[1]):
        try:
            return landed(argv[1], config.load())
        except config.Failure as err:
            print(f'holds.py: {err}', file=sys.stderr)
            return 1
    if (len(argv) >= 5 and argv[0] == 'hold' and len(argv) % 2 == 1
            and ruling.REPOSITORY.fullmatch(argv[1]) and re.fullmatch(r'[1-9][0-9]*', argv[2])
            and all(word == '--for' for word in argv[3::2])):
        try:
            return hold(argv[1], argv[2], argv[4::2], config.load())
        except config.Failure as err:
            print(f'holds.py: {err}', file=sys.stderr)
            return 1
    print(USAGE, file=sys.stderr)
    return 2


class FakeGitHub:
    """The issues, pull requests, comments and events of the self-test, behind one `gh`.

    It answers the reads of `landed` and `hold`, takes the three writes of `hold`, and raises on
    every other call."""

    def __init__(self):
        self.items = {}
        self.calls = []
        self.unknown = []
        self.failing = set()
        self.writes = []
        self.now = None
        self.commenter = 'member'

    def add(self, ref, pull=False, labels=(), body='', author='member', native=()):
        self.items[ref] = {
            'pull': pull, 'labels': None if labels is None else list(labels), 'body': body,
            'author': author,
            'native': list(native), 'unread': 0, 'state': 'open', 'state_reason': None,
            'closed_at': None,
            'merged_at': None, 'comments': [], 'events': [], 'long': False}
        return self.items[ref]

    def comment(self, ref, at, body, user='member'):
        self.items[ref]['comments'].append(
            {'created_at': at, 'body': body, 'user': {'login': user, 'type': 'User'}})

    def hold(self, ref, at, label=HOLD):
        self.items[ref]['events'].append(
            {'event': 'labeled', 'created_at': at, 'label': label,
             'actor': {'login': 'member', 'type': 'User'}, 'app': False})

    def close(self, ref, at, merged=False, reason='completed'):
        item = self.items[ref]
        item.update(state='closed', closed_at=at, state_reason=None if item['pull'] else reason,
                    merged_at=at if merged else None)

    def listed(self, repo, pull, label=None):
        found = []
        for ref, item in self.items.items():
            owner_repo, _, number = ref.partition('#')
            if (owner_repo != repo or item['pull'] != pull or item['state'] != 'open'
                    or (label is not None and label not in item['labels'])):
                continue
            nodes = [{'url': 'https://github.com/' + target.replace('#', '/issues/')}
                     for target in item['native']]
            found.append({'number': int(number), 'body': item['body'],
                          'labels': [{'name': name} for name in item['labels']],
                          'author': {'login': item['author'], 'is_bot': False},
                          'blockedBy': {'nodes': nodes,
                                        'totalCount': len(nodes) + item['unread']}})
        return found[::-1]

    def __call__(self, *args, input_text=None):
        self.calls.append(args)
        if args in self.failing or args[:4] in self.failing or args[:2] in self.failing:
            raise config.Failure('the read failed')
        if args[:2] == ('label', 'create'):
            self.writes.append(args)
            return ''
        if args[:2] == ('issue', 'edit') and len(args) == 7 and args[5] == '--add-label':
            ref = f'{args[4]}#{args[2]}'
            self.writes.append(args)
            if args[6] not in self.items[ref]['labels']:
                self.items[ref]['labels'].append(args[6])
                self.hold(ref, self.now, args[6])
            return ''
        if args[0] == 'api' and len(args) in (2, 4):
            one = re.fullmatch(r'repos/(.+)/issues/([0-9]+)(/comments)?', args[1])
            if one and one[3] and args[2:3] == ('-f',):
                self.writes.append(args)
                self.comment(f'{one[1]}#{one[2]}', self.now, args[3].removeprefix('body='),
                             user=self.commenter)
                return json.dumps({'user': {'login': self.commenter}})
            if one and not one[3] and len(args) == 2:
                item = self.items[f'{one[1]}#{one[2]}']
                found = {'state': item['state']}
                if item['labels'] is not None:
                    found['labels'] = [{'name': name} for name in item['labels']]
                if item['pull']:
                    found['pull_request'] = {'merged_at': item['merged_at']}
                return json.dumps(found)
        if args[:2] == ('api', '--paginate') and args[2].startswith('orgs/'):
            return 'member\n'
        if args[:2] in (('issue', 'list'), ('pr', 'list')) and input_text is None:
            label = args[args.index('--label') + 1] if '--label' in args else None
            return json.dumps(self.listed(args[3], args[0] == 'pr', label))
        if args[:3] == ('api', '--paginate', '--slurp') and len(args) == 4:
            found = re.fullmatch(r'repos/(.+)/issues/([0-9]+)/comments\?per_page=100', args[3])
            if found:
                return json.dumps([self.items[f'{found[1]}#{found[2]}']['comments']])
        if args[0] == 'api' and len(args) == 4 and args[2] == '--jq':
            page = re.fullmatch(r'repos/(.+)/issues/([0-9]+)/timeline\?per_page=100&page=[0-9]+',
                                args[1])
            if page:
                item = self.items[f'{page[1]}#{page[2]}']
                size = 100 if item['long'] else len(item['events'])
                return '\n'.join([str(size), *map(json.dumps, item['events'])])
            state = re.fullmatch(r'repos/(.+)/issues/([0-9]+)', args[1])
            if state:
                item = self.items.get(f'{state[1]}#{state[2]}')
                if item is None:
                    raise config.Failure('gh: Not Found (HTTP 404)')
                pull = {'merged_at': item['merged_at']} if item['pull'] else None
                return json.dumps({'state': item['state'], 'state_reason': item['state_reason'],
                                   'closed_at': item['closed_at'], 'pull_request': pull})
        self.unknown.append(args)
        raise config.Failure(f'unexpected call {args}')


def selftest():
    global gh
    saved = gh, deps.gh, triage.gh, os.environ.pop(config.ENV, None)
    fake = FakeGitHub()
    gh = deps.gh = triage.gh = fake
    try:
        cases = selftest_cases(fake)
    finally:
        gh, deps.gh, triage.gh = saved[:3]
        if saved[3] is not None:
            os.environ[config.ENV] = saved[3]
    bad = 0
    for name, got, want in cases:
        if got != want:
            print(f'holds.py selftest: {name}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'holds.py selftest: {len(cases)} cases pass')
    return 0


def selftest_cases(fake):
    """Each case as `(name, got, want)`."""
    cases = []
    t1, t2, t3, t4, t5, t6 = (f'2027-01-0{day}T00:00:00Z' for day in range(1, 7))
    settings = config.load(env={})

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def row(repo, number, *found):
        listed = ', '.join(f'{target} ({reason})' for target, reason in found)
        return f'{repo}#{number} owner its blockers have landed: {listed}\n'

    def held(repo, number=1, landed_pull=True, **fields):
        """Issue `number`, held at `t1` for the pull request `#100`, which merges at `t2`."""
        ref = f'{repo}#{number}'
        fields = {'labels': ['triaged', HOLD], 'body': 'Blocked-by: #100', **fields}
        fake.add(ref, **fields)
        fake.hold(ref, t1)
        if f'{repo}#100' not in fake.items:
            fake.add(f'{repo}#100', pull=True)
            if landed_pull:
                fake.close(f'{repo}#100', t2, merged=True)
        return ref

    def merged(repo, number=1):
        return (0, row(repo, number, (f'{repo}#100', f'merged {t2}')), '')

    nothing = (0, '', '')

    def ready():
        items = fake.listed('o/one', False)
        return [item['number'] for item in triage.ready(items, settings['labels'])]

    held('o/one', landed_pull=False)
    before = run('landed', 'o/one'), ready()
    fake.close('o/one#100', t2, merged=True)
    after = run('landed', 'o/one'), ready()
    cases += [
        ('1: an open pull request gives no row', before, (nothing, [])),
        ('1: a merged pull request gives a row', after, (merged('o/one'), [])),
    ]

    fake.add('nifeos/other#7')
    held('nifeos/two', landed_pull=False, native=['nifeos/other#7'])
    fake.close('nifeos/other#7', t2)
    first = run('landed', 'nifeos/two')
    fake.close('nifeos/two#100', t3, merged=True)
    cases += [
        ('2: one of two blockers gives no row', first, nothing),
        ('2: both blockers give a row', run('landed', 'nifeos/two'),
         (0, row('nifeos/two', 1, ('nifeos/other#7', f'completed {t2}'),
                 ('nifeos/two#100', f'merged {t3}')), '')),
    ]

    for name, label in (('architect', 'needs-architect'), ('bench', 'needs-bench')):
        held(f'o/{name}', labels=['triaged', HOLD, label])
        cases.append((f'3: {label} is also on', run('landed', f'o/{name}'), nothing))

    ref = held('o/ask')
    fake.comment(ref, t3, 'Ask: which option?')
    cases.append(('3: an open ask', run('landed', 'o/ask'), nothing))
    fake.comment(ref, t4, 'Ruling: A')
    cases.append(('3: a ruled ask', run('landed', 'o/ask'), merged('o/ask')))

    fake.add('o/native#2')
    held('o/native', native=['o/native#2'])
    cases.append(('3: a second native blocker is open', run('landed', 'o/native'), nothing))

    held('o/blocks')
    fake.add('o/blocks#2', body='Blocks: #1')
    cases.append(('3: a Blocks: line in another item', run('landed', 'o/blocks'), nothing))

    held('o/unmerged', landed_pull=False)
    fake.close('o/unmerged#100', t2)
    cases.append(('3: a blocker closed without merging', run('landed', 'o/unmerged'), nothing))

    ref = held('o/outsider', body='')
    fake.comment(ref, t3, f'Dependency cleared: #100 (merged {t2})', user='stranger')
    cases.append(("4: an outsider's Dependency cleared", run('landed', 'o/outsider'), nothing))

    ref = held('o/kept')
    fake.comment(ref, t3, 'Hold kept: x', user='stranger')
    fake.comment(ref, t4, 'Ask: x', user='stranger')
    cases.append(("4: an outsider's Hold kept and Ask", run('landed', 'o/kept'),
                  merged('o/kept')))

    held('o/intake', author='stranger')
    fake.calls.clear()
    found = run('landed', 'o/intake')
    cases.append(('4: an issue the trust gate does not accept',
                  (found, [call for call in fake.calls if 'comments' in ' '.join(call)]),
                  ((0, 'o/intake#1 untrusted intake\n', ''), [])))

    ref = held('o/nine', body='')
    fake.comment(ref, t1, 'Waits for the driver.')
    fake.comment(ref, t3, 'The wait is over.')
    fake.comment(ref, t3, f'Dependency cleared: o/nine#100 (merged {t2})')
    cases.append(('5: the label by hand and the comments', run('landed', 'o/nine'),
                  merged('o/nine')))
    fake.comment(ref, t4, 'Hold kept:')
    fake.comment(ref, t4, 'Hold kept: ')
    cases.append(('5: a bare Hold kept', run('landed', 'o/nine'), merged('o/nine')))
    fake.comment(ref, t4, 'Hold kept: the release is not out')
    cases.append(('5: Hold kept with a reason', run('landed', 'o/nine'), nothing))
    fake.add('o/nine#101', pull=True)
    fake.close('o/nine#101', t5, merged=True)
    fake.comment(ref, t6, f'Dependency cleared: #101 (merged {t5})')
    cases.append(('5: another blocker lands', run('landed', 'o/nine'),
                  (0, row('o/nine', 1, ('o/nine#100', f'merged {t2}'),
                          ('o/nine#101', f'merged {t5}')), '')))

    held('o/later')
    fake.items['o/later#1']['events'] = []
    fake.hold('o/later#1', t3)
    cases.append(('6: the label put on after the landing', run('landed', 'o/later'), nothing))

    ref = held('o/stale', body='')
    fake.comment(ref, '2026-12-31T00:00:00Z', f'Dependency cleared: #100 (merged {t2})')
    cases.append(('6: a Dependency cleared from before the label', run('landed', 'o/stale'),
                  nothing))

    ref = held('o/long')
    fake.items[ref]['long'] = True
    fake.comment(ref, t1, 'Hold kept: before the landing')
    cases.append(('7: a timeline too long to read', run('landed', 'o/long'), merged('o/long')))
    fake.comment(ref, t3, 'Hold kept: after the landing')
    cases.append(('7: Hold kept after the landing', run('landed', 'o/long'), nothing))

    held('o/fail')
    held('o/fail', number=2)
    fake.failing.add(('api', '--paginate', '--slurp',
                      'repos/o/fail/issues/1/comments?per_page=100'))
    cases.append(('8: a failed read of one issue', run('landed', 'o/fail'),
                  (1, merged('o/fail', 2)[1], 'holds.py: o/fail#1: the read failed\n')))

    held('o/graph')
    held('o/graph', number=2)
    fake.failing.add(('pr', 'list', '-R', 'o/graph'))
    fake.calls.clear()
    found = run('landed', 'o/graph')
    cases.append(('8: a failed graph read, read once',
                  (found, sum(call[:2] == ('pr', 'list') for call in fake.calls)),
                  ((1, '', 'holds.py: o/graph#1: the read failed\n'
                           'holds.py: o/graph#2: the read failed\n'), 1)))

    held('o/shape')
    fake.items['o/shape#1']['body'] = None
    cases.append(('8: a value of the wrong type', run('landed', 'o/shape'),
                  (1, '', 'holds.py: o/shape#1: the issue has no body\n')))

    fake.add('o/cut#2')
    fake.close('o/cut#2', t2)
    held('o/cut', native=['o/cut#2'])
    fake.items['o/cut#1']['unread'] = 1
    cases.append(('8: a cut list of native dependencies', run('landed', 'o/cut'),
                  (1, '', 'holds.py: o/cut#1: GitHub gave only some of its native '
                          'dependencies\n')))

    fake.calls.clear()
    usage = [run(*argv)[0] for argv in
             ((), ('landed',), ('landed', 'o'), ('held', 'o/one'), ('landed', 'o/one', '--all'),
              ('--all',))]
    cases.append(('9: bad usage', (usage, fake.calls), ([2] * 6, [])))
    def waits(repo, *targets, at=t1, merge=(), **fields):
        """Run `hold` at `at` on issue 1 of `repo`, for `targets` or else the open `#100`."""
        fields = {'labels': ['triaged'], **fields}
        fake.add(f'{repo}#1', **fields)
        if f'{repo}#100' not in fake.items:
            fake.add(f'{repo}#100', pull=True)
        fake.now = at
        fake.writes.clear()
        words = [word for target in targets or (f'{repo}#100',) for word in ('--for', target)]
        found = run('hold', repo, '1', *words)
        for number, when in merge:
            fake.close(f'{repo}#{number}', when, merged=True)
        return found

    def done(repo, *targets):
        return 0, f'{repo}#1 held for {", ".join(targets)}\n', ''

    repo = 'nifeos/h1'
    made = waits(repo)
    writes = list(fake.writes)
    before = run('landed', repo), [i['number'] for i in triage.ready(
        fake.listed(repo, False), settings['labels'])]
    fake.close(f'{repo}#100', t2, merged=True)
    fake.writes.clear()
    after = run('landed', repo), list(fake.writes)
    cases += [
        ('hold 1: the hold', made, done(repo, f'{repo}#100')),
        ('hold 1: the writes in order', writes,
         [('label', 'create', HOLD, '-R', repo, '--color', 'd93f0b', '--description',
           'Held: not claimable until the hold is cleared.'),
          ('issue', 'edit', '1', '-R', repo, '--add-label', HOLD),
          ('api', f'repos/{repo}/issues/1/comments', '-f',
           f'body={HELD.format(refs=f"{repo}#100")}')]),
        ('hold 1: an open blocker gives no row', before, (nothing, [])),
        ('hold 1: a merged blocker gives a row and no write', after, (merged(repo), [])),
    ]

    fake.add('partsfoundry/crate#7')
    waits('nifeos/h2', 'partsfoundry/crate#7', 'nifeos/h2#100')
    fake.close('partsfoundry/crate#7', t2)
    first = run('landed', 'nifeos/h2')
    fake.close('nifeos/h2#100', t3, merged=True)
    cases += [
        ('hold 2: one of two has landed', first, nothing),
        ('hold 2: both have landed', run('landed', 'nifeos/h2'),
         (0, row('nifeos/h2', 1, ('nifeos/h2#100', f'merged {t3}'),
                 ('partsfoundry/crate#7', f'completed {t2}')), '')),
    ]

    waits('nifeos/h3', at=t3, merge=[(100, t2)])
    first = run('landed', 'nifeos/h3')
    fake.comment('nifeos/h3#1', '2027-01-02T12:00:00Z', 'Hold kept: x')
    cases += [
        ('hold 3: a merge between the read and the label', first, merged('nifeos/h3')),
        ('hold 3: Hold kept from before the label', run('landed', 'nifeos/h3'),
         merged('nifeos/h3')),
    ]

    waits('nifeos/h4', merge=[(100, t2)], body='Blocked-by: #100')
    fake.hold('nifeos/h4#1', t3)
    cases.append(('hold 4: the label put on again by hand', run('landed', 'nifeos/h4'), nothing))

    for name, user, more in (('hold 5: a record by an outsider', 'stranger', ''),
                             ('hold 6: a record with more text', 'member', '\n\nAnd more.')):
        repo = f'nifeos/{user}'
        ref = held(repo, body='')
        fake.comment(ref, t1, HELD.format(refs=f'{repo}#100') + more, user=user)
        cases.append((name, run('landed', repo), nothing))

    ref = held('nifeos/newest', body='')
    fake.add('nifeos/newest#101', pull=True)
    fake.comment(ref, t1, HELD.format(refs='nifeos/newest#100'))
    fake.comment(ref, t3, HELD.format(refs='nifeos/newest#101'))
    cases.append(('hold 6: the newest of two records', run('landed', 'nifeos/newest'), nothing))

    waits('nifeos/h7', merge=[(100, t3)])
    fake.comment('nifeos/h7#1', t2, 'Hold kept: x')
    first = run('landed', 'nifeos/h7')
    fake.comment('nifeos/h7#1', t4, 'Hold kept: x')
    cases += [
        ('hold 7: Hold kept before the landing', first,
         (0, row('nifeos/h7', 1, ('nifeos/h7#100', f'merged {t3}')), '')),
        ('hold 7: Hold kept after the landing', run('landed', 'nifeos/h7'), nothing),
    ]

    fake.add('nifeos/h8#101', pull=True)
    fake.close('nifeos/h8#101', t2, merged=True)
    fake.add('nifeos/h8#102', pull=True)
    fake.close('nifeos/h8#102', t2)
    refusals = [
        ('a merged blocker', 'nifeos/h8#101', 'not open', {}),
        ('a blocker closed without merging', 'nifeos/h8#102', 'not open', {}),
        ('a missing blocker', 'nifeos/h8#999', 'not open', {}),
        ('the issue itself', 'NIFEOS/H8#1', 'wait for itself', {}),
        ('no repository', '#5', 'not <owner>', {}),
        ('a number that begins with 0', 'nifeos/h8#0100', 'begins with 0', {}),
        ('another organization', 'other/h8#100', 'trusted organization', {}),
        ('a pull request', 'nifeos/h8#100', 'is a pull request', {'pull': True}),
        ('a closed issue', 'nifeos/h8#100', 'is not open', {'state': 'closed'}),
        *[(f'held by {label}', 'nifeos/h8#100', f'already held by {label};',
           {'labels': [label]}) for label in settings['labels']['holds']],
    ]
    for name, target, why, changes in refusals:
        fake.add('nifeos/h8#1')
        fake.items.setdefault('nifeos/h8#100', dict(fake.items['nifeos/h8#1'], pull=True))
        fake.items['nifeos/h8#1'].update(changes)
        fake.writes.clear()
        code, out, err = run('hold', 'nifeos/h8', '1', '--for', target)
        cases.append((f'hold 8: {name}', (code, out, why in err, fake.writes),
                      (1, '', True, [])))

    for name, repo, commenter in (('a failed comment', 'nifeos/h9', 'member'),
                                  ('an untrusted commenter', 'nifeos/h10', 'stranger')):
        if commenter == 'member':
            fake.failing.add(('api', f'repos/{repo}/issues/1/comments'))
        fake.commenter = commenter
        code, out, err = waits(repo)
        cases.append((f'hold 9: {name}',
                      (code, out, 'the reason is not recorded' in err,
                       f'triage.py release {repo} 1 --label {HOLD}' in err,
                       fake.items[f'{repo}#1']['labels']),
                      (1, '', True, True, ['triaged', HOLD])))
    fake.commenter = 'member'

    repo = 'nifeos/h11'
    made = waits(repo, f'{repo}#100', 'NIFEOS/H11#100')
    cases.append(('hold 10: one blocker in two letter cases',
                  (made, fake.items[f'{repo}#1']['comments'][-1]['body']),
                  (done(repo, f'{repo}#100'), HELD.format(refs=f'{repo}#100'))))

    code, out, err = waits('nifeos/h12', labels=None)
    cases.append(('hold 11: an issue read without labels',
                  (code, out, 'no label list' in err, fake.writes), (1, '', True, [])))

    fake.calls.clear()
    usage = [run('hold', 'nifeos/h1', *words)[0] for words in
             (('1',), ('--for', 'nifeos/h1#100'), ('x', '--for', 'nifeos/h1#100'))]
    cases.append(('hold 12: bad usage', (usage, fake.calls), ([2] * 3, [])))
    cases.append(('no unknown call and no write', fake.unknown, []))
    return cases


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
