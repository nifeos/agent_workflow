"""The cap on unfinished pull requests: whether the launcher may start a new lane.

`script/opencode_junior` imports this module through `load_unfinished_cap()`; it is not a command.
It loads nothing and runs nothing by itself: the caller passes `run` (its `gh_read`) and the
functions of the repo-owner modules. The launcher calls it before it starts a new lane, and
`script/orchestrator pass` calls it, through that launcher, before it seats a repository owner for
a ready issue (`script/orchestrator_pass.py`, "THE SEATS"). `trusted_by` gives both their
`trusted`, so that they cannot disagree on the count. The name `trusted_by` is provisional, minted
2026-12-23 (UTC) by lane/388-pass-seat-policy.

THE COUNT. An open pull request in nifeos or partsfoundry, draft or ready, counts when its body
starts with `**Lane:**`, the test `agents/repo-owner.md` uses for a lane pull request; its author is
trusted (the caller's `trusted`, over the GraphQL author), since an outsider can write an owner line
and could otherwise stop the fleet; and it carries neither `needs-architect` nor `needs-bench`.
`blocked` counts. The pull requests are listed by REST search (`cap_rest_search`,
`api -X GET search/issues` with `q=SEARCH`, 100 to a page, with no `--jq` argument, so it stays with
the login and costs no GraphQL point), then their fields are read by two GraphQL queries over
repository and pull-request aliases: an App query (`cap_app_query`) for the body, author,
repository, labels and `comments(last: 30)`, and a login query (`cap_login_query`) for
`closingIssuesReferences(first: 20)`. With an issue named, the issue's blocking chain is still read
with `ISSUE_QUERY`, and the pull requests are read by the same REST search path. The count is
unreadable when `gh` fails or times out, the answer is malformed, a node is null, the search reports
more than 1000 results, the items read differ in number from `total_count`, or a trust list cannot
be read. An unreadable count refuses a new lane and nothing else.

WHEN A NEW LANE STARTS ANYWAY, in this order:

1. Exempt. The issue, or its repository, is in the policy's `unfinished_exempt`. This is decided
   first and reads nothing, so it holds when GitHub cannot be read.
2. It has an open pull request. A trusted open lane pull request closes the issue
   (`closingIssuesReferences`), so the lane is not new. `Part of` does not count: the caller names
   that pull request instead.
3. Under the limit. The count is less than `unfinished_limit`.
4. High-severity escaped defect. The issue carries the label `escaped-defect`, its author is
   trusted, and the severity word of its body is `high`. An outsider's own `Severity: high` does
   nothing, and neither does the text without the label, which only a person with triage rights can
   set.
5. It blocks unfinished work, or an issue that waits behind it. A counted pull request waits for
   the issue, or for an issue that waits for it, up to three `blocked by` links away, in a body
   line or in its newest `WAITING` line. A wait text whose first word is `none` or `nothing` names
   nothing. Only a trusted author's pull request counts, and only a comment by a trusted author
   that no untrusted account edited counts; an outsider cannot use this. A native `blocked by` link
   needs triage rights to set, so only a trusted account can add one.

Repository names are compared in lower case in 1, 2 and 5. An exempt issue does not cover its
sub-issues or the issues it blocks: covering them would cost a read, and would let an edit on GitHub
widen a list that only the host's owner should widen.

BUGS. A chain with a link that only a text line states, or with more than three links, is not seen,
so at the cap the launcher refuses that lane. A line in a code block counts. The pass passes
`blocking` for the end of a native chain of at most three issues that an open pull request waits
for; a chain with a text link or more than three links is still not seen at the cap. A `WAITING` line in a
review, or before the last 30 comments, is not read. An issue past the first 20 at one level of
`blocking` is not seen. The newest `WAITING` line still counts after a later comment that has none.
A null node of `blocking` makes the count unreadable, so it refuses that issue's lane also under
the limit. The REST search reads at most 1000 results, and the App query costs no login GraphQL
point unless it is refused, when `gh_reads` runs it again with the login. With an issue named,
`ISSUE_QUERY` is still sent as it was, so its search half is read and ignored while the pull
requests come from the REST search.

The names `waited_items`, `waiting_behind`, `WAIT_LINE`, `WAITING_LINE` and `NO_WAIT` are
provisional, minted 2026-12-28 (UTC) in nifeos/agent_workflow#859. `cap_rest_search`,
`cap_app_query` and `cap_login_query` are provisional, minted 2026-12-31 (UTC) by
lane/1115-seat-check-reads in nifeos/agent_workflow#1115.
"""

import json
import re
import types

SEARCH = 'org:nifeos org:partsfoundry is:pr is:open'
SEARCH_LIMIT = 1000
_PULL_FIELDS = ('number body author{__typename login} repository{nameWithOwner} '
                'labels(first:100){nodes{name}} '
                'closingIssuesReferences(first:20){nodes{number repository{nameWithOwner}}} '
                'comments(last:30){nodes{createdAt body author{__typename login} '
                'lastEditedAt editor{__typename login}}}')
_SEARCH_FIELDS = ('search(type:ISSUE,query:$q,first:100,after:$after){issueCount '
                  'pageInfo{hasNextPage endCursor} nodes{... on PullRequest{'
                  + _PULL_FIELDS + '}}}')
_ISSUE_BLOCKING = ('blocking(first:20){nodes{number state repository{nameWithOwner} '
                   'blocking(first:20){nodes{number state repository{nameWithOwner} '
                   'blocking(first:20){nodes{number state repository{nameWithOwner}}}}}}}')
ISSUE_QUERY = ('query($q:String!,$owner:String!,$name:String!,$number:Int!,$after:String){'
               'repository(owner:$owner,name:$name){issue(number:$number){body '
               'author{__typename login} labels(first:100){nodes{name}} ' + _ISSUE_BLOCKING
               + '}} ' + _SEARCH_FIELDS + '}')
SEARCH_QUERY = 'query($q:String!,$after:String){' + _SEARCH_FIELDS + '}'
LANE_PREFIX = '**Lane:**'
WAITS_ON_A_PERSON = frozenset(('needs-architect', 'needs-bench'))
WAIT_LINE = re.compile(r'[\s>*_-]*(?:[0-9]+[.)]\s*)?[*_]*(?:held on|blocked[ -](?:on|by)|'
                       r'do not mark this pull request ready)\b(.*)', re.I)
WAITING_LINE = re.compile(r'[\s>*-]*WAITING (.*)')
NO_WAIT = re.compile(r'[\W_]*(?:none|nothing)\b', re.I)


class Unreadable(Exception):
    """The count cannot be read."""


def exempt(issue, entries):
    """True when `issue`, or its repository, is in `entries`, compared in lower case."""
    if issue is None:
        return False
    name = issue.lower()
    listed = {entry.lower() for entry in entries}
    return name in listed or name.partition('#')[0] in listed


def trusted_by(lists, trust, author_login):
    """The function of a GraphQL author that is true when `trust.author_trusted` accepts its
    login in `lists` or in `trust.wait_trust(lists)`. `trust` is the repo-owner module and
    `author_login` is `triage.author_login`."""
    both = (lists, trust.wait_trust(lists))

    def trusted(author):
        login = author_login(author)
        return any(trust.author_trusted(login, one) for one in both)

    return trusted


def _labels(node):
    return {label['name'] for label in node['labels']['nodes']}


def _author_shape(author):
    return author is None or (isinstance(author, dict)
                              and isinstance(author['__typename'], str))


def _comments_ok(node):
    comments = node['comments']
    if not isinstance(comments, dict) or not isinstance(comments['nodes'], list):
        raise TypeError
    for one in comments['nodes']:
        if not isinstance(one, dict):
            raise TypeError
        if not isinstance(one['createdAt'], str) or not isinstance(one['body'], str):
            raise TypeError
        if one['lastEditedAt'] is not None and not isinstance(one['lastEditedAt'], str):
            raise TypeError
        if not _author_shape(one['author']) or not _author_shape(one['editor']):
            raise TypeError


def _blocking_ok(node, depth):
    if 'blocking' not in node:
        return
    blocking = node['blocking']
    if not isinstance(blocking, dict) or not isinstance(blocking['nodes'], list):
        raise TypeError
    for one in blocking['nodes']:
        if not isinstance(one, dict):
            raise TypeError
        if not isinstance(one['number'], int) or not isinstance(one['state'], str):
            raise TypeError
        if not isinstance(one['repository'], dict) or not isinstance(
                one['repository']['nameWithOwner'], str):
            raise TypeError
        if depth > 1:
            _blocking_ok(one, depth - 1)


def _check(node, pull):
    """Raise KeyError or TypeError unless `node` has the shape the queries ask for."""
    texts = [node['body'], *_labels(node)]
    if node['author'] is not None:
        texts.append(node['author']['__typename'])
    if pull:
        closed = node['closingIssuesReferences']['nodes']
        texts.append(node['repository']['nameWithOwner'])
        texts.extend(one['repository']['nameWithOwner'] for one in closed)
        if not all(isinstance(one['number'], int) for one in closed):
            raise TypeError
        if 'comments' in node:
            _comments_ok(node)
    elif 'blocking' in node:
        _blocking_ok(node, 3)
    if not all(isinstance(text, str) for text in texts):
        raise TypeError


def _repo_name(item):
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


def cap_rest_search(run):
    """The REST search items of SEARCH, following pages of 100; `Unreadable` otherwise."""
    items, total, page = [], None, 1
    while True:
        out = run('api', '-X', 'GET', 'search/issues', '-f', 'q=' + SEARCH,
                  '-f', 'per_page=100', '-f', f'page={page}')
        try:
            answer = json.loads(out)
        except ValueError:
            raise Unreadable('malformed answer')
        if not isinstance(answer, dict):
            raise Unreadable('malformed answer')
        count, found = answer.get('total_count'), answer.get('items')
        if type(count) is not int or count < 0 or not isinstance(found, list):
            raise Unreadable('malformed answer')
        if total is None:
            total = count
        elif count != total:
            raise Unreadable('malformed answer')
        if total > SEARCH_LIMIT:
            raise Unreadable(f'the search reports {total} results, over {SEARCH_LIMIT}')
        for item in found:
            if not isinstance(item, dict):
                raise Unreadable('malformed answer')
            items.append(item)
        if len(found) < 100:
            break
        page += 1
    if len(items) != total:
        raise Unreadable(f'read {len(items)} of {total} results')
    return items


def _cap_aliases(by_repo, fields):
    aliases = []
    for index, repo in enumerate(sorted(by_repo)):
        owner, _, name = repo.partition('/')
        pulls = ' '.join(
            f'p{int(number)}:pullRequest(number:{int(number)}) {{ {fields} }}'
            for number in by_repo[repo])
        aliases.append(
            f'r{index}:repository(owner: "{owner}", name: "{name}") {{ {pulls} }}')
    return 'query { ' + ' '.join(aliases) + ' }'


def cap_app_query(by_repo):
    """One App GraphQL query of the pull request fields of SEARCH for a mapping of repository to
    numbers, each repository an alias `r<k>` and each pull request `p<N>`."""
    return _cap_aliases(by_repo, (
        'number body author{__typename login} repository{nameWithOwner} '
        'labels(first:100){nodes{name}} '
        'comments(last:30){nodes{createdAt body author{__typename login} lastEditedAt '
        'editor{__typename login}}}'))


def cap_login_query(by_repo):
    """One login GraphQL query of the closing issues of SEARCH for a mapping of repository to
    numbers, each repository an alias `r<k>` and each pull request `p<N>`."""
    return _cap_aliases(by_repo, (
        'number closingIssuesReferences(first:20){nodes{number repository{nameWithOwner}}}'))


def _cap_answer(out, by_repo):
    try:
        data = json.loads(out)['data']
    except (ValueError, KeyError, TypeError):
        raise Unreadable('malformed answer')
    if not isinstance(data, dict):
        raise Unreadable('malformed answer')
    found = {}
    for index, repo in enumerate(sorted(by_repo)):
        repository = data.get(f'r{index}')
        if not isinstance(repository, dict):
            raise Unreadable('malformed answer')
        for number in by_repo[repo]:
            node = repository.get(f'p{int(number)}')
            if not isinstance(node, dict):
                raise Unreadable('malformed answer')
            found[f'{repo}#{int(number)}'] = node
    return found


def _read_pulls(run):
    items = cap_rest_search(run)
    by_repo, order = {}, []
    for item in items:
        number, repo = item.get('number'), _repo_name(item)
        if type(number) is not int or not isinstance(repo, str):
            raise Unreadable('malformed answer')
        by_repo.setdefault(repo, [])
        if number not in by_repo[repo]:
            by_repo[repo].append(number)
        order.append((repo, number))
    app = login = {}
    if by_repo:
        try:
            _a = run('api', 'graphql', '-f', 'query=' + cap_app_query(by_repo))
            _l = run('api', 'graphql', '-f', 'query=' + cap_login_query(by_repo))
            app = _cap_answer(_a, by_repo)
            login = _cap_answer(_l, by_repo)
        except Unreadable:
            raise
        except Exception as err:
            raise Unreadable(str(err))
    pulls = []
    for repo, number in order:
        key = f'{repo}#{number}'
        node = dict(app[key])
        closing = login[key].get('closingIssuesReferences')
        if not isinstance(closing, dict):
            raise Unreadable('malformed answer')
        node['closingIssuesReferences'] = closing
        node['number'] = number
        node['repository'] = {'nameWithOwner': repo}
        try:
            _check(node, True)
        except (KeyError, TypeError):
            raise Unreadable('malformed answer')
        pulls.append(node)
    return pulls


def read(issue, run):
    """`(issue node or None, pull request nodes)`: the issue `<owner>/<repo>#<N>`, when one is
    named, and every pull request of SEARCH. Raises `Unreadable`."""
    node = None
    if issue is not None:
        repository, _, number = issue.partition('#')
        owner, _, name = repository.partition('/')
        try:
            words = ['api', 'graphql', '-f', 'q=' + SEARCH,
                     '-f', 'owner=' + owner, '-f', 'name=' + name, '-F', 'number=' + number]
            data = json.loads(run(*words, '-f', 'query=' + ISSUE_QUERY))['data']
            node = data['repository']['issue']
            _check(node, False)
        except (KeyError, TypeError, ValueError):
            raise Unreadable('malformed answer')
        except Unreadable:
            raise
        except Exception as err:
            raise Unreadable(str(err))
    try:
        return node, _read_pulls(run)
    except Unreadable:
        raise
    except Exception as err:
        raise Unreadable(str(err))


def _lane_pulls(pulls, trusted):
    return [pull for pull in pulls
            if pull['body'].startswith(LANE_PREFIX) and trusted(pull['author'])]


def counted(pulls, trusted):
    """The nodes of `pulls` that count; `trusted` is a function of a GraphQL author."""
    return [pull for pull in _lane_pulls(pulls, trusted) if not _labels(pull) & WAITS_ON_A_PERSON]


def waited_items(pull, trusted, refs):
    """The set of lower-case `<owner>/<repo>#<N>` that `pull` waits for, from its wait lines and
    the newest `WAITING` line of a trusted comment that has one."""
    repository = pull['repository']['nameWithOwner']
    texts = [WAIT_LINE.match(line).group(1) for line in pull['body'].split('\n')
             if WAIT_LINE.match(line)]
    comments = (pull.get('comments') or {}).get('nodes') or []
    for one in sorted(comments, key=lambda comment: comment['createdAt'], reverse=True):
        if not trusted(one['author']):
            continue
        if one['lastEditedAt'] is not None and not trusted(one['editor']):
            continue
        waiting = [WAITING_LINE.match(line).group(1) for line in one['body'].split('\n')
                   if WAITING_LINE.match(line)]
        if waiting:
            texts.append(waiting[-1])
            break
    found = set()
    for text in texts:
        if not NO_WAIT.match(text):
            found.update(target.lower() for kind, target in
                         refs('Blocked-by: ' + text, repository) if kind == 'blocked-by')
    found.discard(f'{repository}#{pull["number"]}'.lower())
    return found


def waiting_behind(node):
    """The set of lower-case `<owner>/<repo>#<N>` of each open issue that `node` blocks, up to
    three `blocking` links away."""
    found, layer = set(), [] if node is None else [node]
    for _ in range(3):
        following = []
        for one in layer:
            for child in ((one.get('blocking') or {}).get('nodes') or []):
                if child['state'] != 'OPEN':
                    continue
                found.add(f"{child['repository']['nameWithOwner']}#{child['number']}".lower())
                following.append(child)
        layer = following
    return found


def starts(issue, node, pulls, limit, trusted, severity_word, refs):
    """`(count, bool)`: the number of counted pull requests, and whether the new lane for `issue`
    starts by exceptions 2 to 5. `node` and `pulls` are what `read` gives, `severity_word` is
    `triage.severity_word` and `refs` is `deps.refs`."""
    unfinished = counted(pulls, trusted)
    count = len(unfinished)
    name = None if issue is None else issue.lower()
    closes = any(f"{one['repository']['nameWithOwner']}#{one['number']}".lower() == name
                 for pull in _lane_pulls(pulls, trusted)
                 for one in pull['closingIssuesReferences']['nodes'])
    if closes or count < limit:
        return count, True
    if (node is not None and 'escaped-defect' in _labels(node) and trusted(node['author'])
            and severity_word(node['body']) == 'high'):
        return count, True
    if name is None:
        return count, False
    behind = waiting_behind(node) | {name}
    blocks = any(waited_items(pull, trusted, refs) & behind for pull in unfinished)
    return count, blocks


def selftest(expect):
    """The pure cases, called from the launcher's self-test. No network."""
    def pull(number, *labels, body='**Lane:** x', author='m', closes=(), comments=None):
        one = {'number': number, 'body': body,
               'author': {'__typename': 'User', 'login': author},
               'repository': {'nameWithOwner': 'O/r'},
               'labels': {'nodes': [{'name': label} for label in labels]},
               'closingIssuesReferences': {'nodes': [
                   {'number': n, 'repository': {'nameWithOwner': 'O/R'}} for n in closes]}}
        if comments is not None:
            one['comments'] = {'nodes': list(comments)}
        return one

    def page(nodes, total=None, more=None, issue=None):
        data = {'search': {'issueCount': len(nodes) if total is None else total, 'nodes': nodes,
                           'pageInfo': {'hasNextPage': more is not None, 'endCursor': more}}}
        if issue is not None:
            data['repository'] = {'issue': issue}
        return json.dumps({'data': data})

    def reading(*answers, issue=None, full=False):
        calls = []
        texts = [a for a in answers]
        parsed = []
        for answer in texts:
            try:
                parsed.append(json.loads(answer))
            except Exception:
                parsed.append(answer)
        nodes = []
        total = None
        for answer in parsed:
            if isinstance(answer, dict):
                search = (answer.get('data') or {}).get('search')
                if isinstance(search, dict):
                    if type(search.get('issueCount')) is int:
                        total = search['issueCount']
                    if isinstance(search.get('nodes'), list):
                        nodes += search['nodes']

        def rest_of(node):
            if not isinstance(node, dict):
                return node
            repo = (node.get('repository') or {}).get('nameWithOwner', 'O/r')
            author = node.get('author') or {}
            login = author.get('login')
            if author.get('__typename') == 'Bot' and isinstance(login, str) \
                    and not login.endswith('[bot]'):
                login += '[bot]'
            return {'number': node.get('number'), 'body': node.get('body'),
                    'user': {'login': login,
                             'type': 'Bot' if author.get('__typename') == 'Bot' else 'User'},
                    'labels': list(((node.get('labels') or {}).get('nodes') or [])),
                    'repository_url': f'https://api.github.com/repos/{repo}',
                    'repository': {'full_name': repo}, 'pull_request': {}}

        by_ref = {}
        for node in nodes:
            if isinstance(node, dict):
                repo = (node.get('repository') or {}).get('nameWithOwner', 'O/r')
                by_ref[f"{repo}#{node.get('number')}"] = node
        used_issue = []

        def run(*words):
            calls.append(words)
            if words[:2] == ('api', 'graphql') and any(
                    w.startswith('owner=') for w in words):
                if not used_issue:
                    used_issue.append(1)
                    answer = texts[0]
                    if isinstance(answer, Exception):
                        raise answer
                    return answer
            if words[:4] == ('api', '-X', 'GET', 'search/issues'):
                first = parsed[0] if parsed else {}
                if isinstance(first, Exception):
                    raise first
                if not isinstance(first, dict):
                    return first if isinstance(first, str) else '{'
                items = [rest_of(node) for node in nodes]
                return json.dumps({'total_count': len(items) if total is None else total,
                                   'items': items})
            if words[:2] == ('api', 'graphql'):
                query = next((w[len('query='):] for w in words
                              if w.startswith('query=')), '')
                data = {}
                for alias, owner, name, text in re.findall(
                        r'(r[0-9]+):repository\(owner: "([^"]*)", name: "([^"]*)"\)\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}',
                        query):
                    pass
                position = 0
                while True:
                    found = re.search(
                        r'(r[0-9]+):repository\(owner: "([^"]*)", name: "([^"]*)"\)\s*\{',
                        query[position:])
                    if not found:
                        break
                    alias, owner, name = found.groups()
                    brace = position + found.end() - 1
                    depth, end = 0, brace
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
                    for palias, number in re.findall(
                            r'(p[0-9]+):pullRequest\(number:\s*([0-9]+)\)', text):
                        node = by_ref.get(f'{owner}/{name}#{int(number)}')
                        if node is None:
                            answer[palias] = None
                        elif 'comments(last:30)' in query:
                            answer[palias] = {
                                key: node[key] for key in
                                ('number', 'body', 'author', 'repository', 'labels',
                                 'comments') if key in node}
                        else:
                            answer[palias] = {
                                'number': node.get('number'),
                                'closingIssuesReferences':
                                    node.get('closingIssuesReferences', {'nodes': []})}
                    position = end + 1
                return json.dumps({'data': data})
            raise AssertionError(words)

        try:
            node, pulls = read(issue, run)
        except Unreadable as err:
            return 'unreadable', str(err), calls
        if full:
            return node, pulls, calls
        return node, [p['number'] for p in pulls], calls

    node, numbers, calls = reading(page([pull(1)], total=2, more='c1'),
                                   page([pull(2)], total=2))
    expect('cap 10 two pages are followed and both count',
           (node, numbers, calls[0][:4], 'q=' + SEARCH in calls[0],
            '--jq' in [w for call in calls for w in call]),
           (None, [1, 2], ('api', '-X', 'GET', 'search/issues'), True, False))
    issue = {'body': 'b', 'author': None, 'labels': {'nodes': []}}
    node, numbers, calls = reading(page([], issue=issue), issue='o/r#7')
    expect('cap 10 the issue is read with the pull requests',
           (node, numbers, 'owner=o' in calls[0], 'name=r' in calls[0],
            'number=7' in calls[0], calls[0][-1] == 'query=' + ISSUE_QUERY),
           (issue, [], True, True, True, True))
    unreadable = {
        'gh fails': reading(RuntimeError('gh: no')),
        'bad JSON': reading('{'),
        'a null node': reading(page([None])),
        'a null issue': reading(json.dumps({'data': {'repository': {'issue': None}}}),
                                issue='o/r#7'),
        'over 1000': reading(page([pull(1)], total=1001)),
        'too few': reading(page([pull(1)], total=2))}
    expect('cap 9 an unreadable count', {label: got[:2] for label, got in unreadable.items()},
           {'gh fails': ('unreadable', 'gh: no'),
            'bad JSON': ('unreadable', 'malformed answer'),
            'a null node': ('unreadable', 'malformed answer'),
            'a null issue': ('unreadable', 'malformed answer'),
            'over 1000': ('unreadable', 'the search reports 1001 results, over 1000'),
            'too few': ('unreadable', 'read 1 of 2 results')})

    def trusted(author):
        return author is not None and author['login'] == 'm'

    pulls = [pull(1), pull(2, 'needs-architect'), pull(3, 'needs-bench'), pull(4, 'blocked'),
             pull(5, body='no owner line'), pull(6, author='outsider')]
    expect('cap 8 the count', [p['number'] for p in counted(pulls, trusted)], [1, 4])

    stand_in = types.SimpleNamespace(wait_trust=lambda _lists: {'wait[bot]'},
                                     author_trusted=lambda login, one: login in one)
    accepted = trusted_by({'m'}, stand_in, lambda author: author and author['login'])
    expect('trusted_by', [accepted(author) for author in
                          ({'login': 'm'}, {'login': 'wait[bot]'}, {'login': 'outsider'}, None)],
           [True, True, False, False])

    def severity(body):
        return body.rpartition('Severity: ')[2] if 'Severity: ' in body else None

    def refs(body, repository):
        return [('blocked-by', f'{repository}#{number}')
                for number in re.findall(r'#(\d+)', body)]

    def defect(labels=('escaped-defect',), author='m', word='high'):
        return {'body': 'Severity: ' + word, 'author': {'__typename': 'User', 'login': author},
                'labels': {'nodes': [{'name': label} for label in labels]}}

    def verdict(pulls, node=None, limit=1, issue='o/r#7'):
        return starts(issue, node, pulls, limit, trusted, severity, refs)

    full = [pull(1)]
    expect('cap 1 and 2 the limit', (verdict(full), verdict(full, limit=2),
                                     verdict(full, limit=2, issue=None),
                                     verdict(full, issue=None)),
           ((1, False), (1, True), (1, True), (1, False)))
    expect('cap 4 exempt entries', [exempt(issue, ['O/R#7', 'o/Whole']) for issue in
                                    ('o/r#7', 'o/R#7', 'o/r#8', 'O/whole#3', None)],
           [True, True, False, True, False])
    expect('cap 5 a high-severity escaped defect',
           [verdict(full, node)[1] for node in
            (defect(), defect(author='outsider'), defect(labels=()), defect(word='medium'))],
           [True, False, False, False])
    blocked = pull(1, body='**Lane:** x\nBlocked-by: #7')
    expect('cap 6 an issue that blocks unfinished work',
           [verdict(found)[1] for found in
            ([blocked], full + [pull(2, author='outsider', body='**Lane:** x\nBlocked-by: #7')],
             [pull(1, body='**Lane:** x\nBlocks: #7')],
             full + [pull(2, 'needs-architect', body='**Lane:** x\nBlocked-by: #7')])],
           [True, False, False, False])
    expect('cap 7 an issue that an open lane pull request closes',
           [verdict(full + [found])[1] for found in
            (pull(2, closes=(7,)), pull(2, 'needs-architect', closes=(7,)),
             pull(2, author='outsider', closes=(7,)), pull(2, closes=(8,)),
             pull(2, body='no owner line', closes=(7,)))],
           [True, True, False, False, False])
    def severity_word(body):
        return severity(body)
    def refs_stand_in(body, repository):
        return refs(body, repository)
    _node, _pulls, _calls = reading(page([pull(2, closes=(7,))]), full=True)
    expect('cap 23 a closing pull request is read from the login query',
           (starts('o/r#7', None, _pulls, 1, trusted, severity_word, refs_stand_in),
            any('closingIssuesReferences(first:20)' in ' '.join(call) for call in _calls)),
           ((1, True), True))

    def comment(body, author='m', editor=None, created='2026-01-01T00:00:00Z'):
        return {'createdAt': created, 'body': body,
                'author': None if author is None else {'__typename': 'User', 'login': author},
                'lastEditedAt': None if editor is None else '2026-01-02T00:00:00Z',
                'editor': None if editor is None else {'__typename': 'User', 'login': editor}}

    def waits(body='**Lane:** x', comments=None, number=1):
        return waited_items(pull(number, body=body, comments=comments), trusted, refs)

    expect('cap 20 what a pull request waits for', (
        waits(body='**Lane:** x\nBlocked-by: #7'),
        waits(body='**Lane:** x\nHeld on #8'),
        waits(comments=[comment('WAITING see O/r#9 now')]),
        waits(body='**Lane:** x\n**Blocked-by:** #7'),
        waits(body='**Lane:** x\nBlocked on: nothing; #45 landed'),
        waits(body='**Lane:** x\n**Blocked on:** none. See #72.'),
        waits(comments=[comment('WAITING review O/r#1', created='2026-01-01'),
                        comment('WAITING review O/r#2', created='2026-01-02')]),
        waits(comments=[comment('WAITING review O/r#3', created='2026-01-01'),
                        comment('nothing here', created='2026-01-02')]),
        waits(comments=[comment('WAITING review O/r#4', created='2026-01-01'),
                        comment('WAITING review O/r#5', author='outsider',
                                created='2026-01-02')]),
        waits(comments=[comment('WAITING review O/r#6', created='2026-01-01'),
                        comment('WAITING review O/r#7', editor='outsider',
                                created='2026-01-02')]),
        waits(comments=[comment('WAITING review O/r#1')]),
        waits(body='**Lane:** x\nBlocked-by: O/r#1'),
        waits(body='**Lane:** x\nDo not mark this pull request ready before #8'),
        waits(comments=[comment('WAITING on #3', created='2026-01-02'),
                        comment('WAITING on #2', created='2026-01-01')]),
        waits(comments=[comment('WAITING on #2\nWAITING on #3')])),
        ({'o/r#7'}, {'o/r#8'}, {'o/r#9'}, {'o/r#7'}, set(), set(),
         {'o/r#2'}, {'o/r#3'}, {'o/r#4'}, {'o/r#6'}, set(), set(),
         {'o/r#8'}, {'o/r#3'}, {'o/r#3'}))

    def blocker(number, state='OPEN', children=()):
        one = {'number': number, 'state': state, 'repository': {'nameWithOwner': 'O/r'}}
        if children:
            one['blocking'] = {'nodes': list(children)}
        return one

    def issue_behind(*children):
        return {'body': 'b', 'author': None, 'labels': {'nodes': []},
                'blocking': {'nodes': list(children)}}

    named = pull(1, body='**Lane:** x\nBlocked-by: #12')
    chain = issue_behind(blocker(10, children=[blocker(11, children=[blocker(12)])]))
    broken = issue_behind(blocker(10, children=[blocker(11, 'CLOSED', [blocker(12)])]))
    expect('cap 21 an issue at the end of a chain',
           (verdict([named], node=chain)[1], verdict([named], node=broken)[1],
            verdict(full + [pull(2, author='outsider',
                                 body='**Lane:** x\nBlocked-by: #12')], node=chain)[1],
            verdict([named], node=chain, issue=None)[1]),
           (True, False, False, False))

    def bad_pull(comments):
        one = pull(1)
        one['comments'] = comments
        return one

    def bad_comment(**fields):
        one = comment('b')
        one.update(fields)
        return bad_pull({'nodes': [one]})

    missing = object()

    def blocked_node(number=1, state='OPEN', repo='O/r', blocking=missing):
        one = {'number': number, 'state': state, 'repository': {'nameWithOwner': repo}}
        if blocking is not missing:
            one['blocking'] = blocking
        return one

    def issue_blocking(blocking):
        return {'body': 'b', 'author': None, 'labels': {'nodes': []}, 'blocking': blocking}

    def nest(depth, value):
        for _ in range(depth - 1):
            value = {'nodes': [blocked_node(blocking=value)]}
        return issue_blocking(value)

    pull_shapes = {
        'comments null': bad_pull(None),
        'comments nodes null': bad_pull({'nodes': None}),
        'a null comment': bad_pull({'nodes': [None]}),
        'createdAt not a string': bad_comment(createdAt=7),
        'body not a string': bad_comment(body=None),
        'lastEditedAt not a string': bad_comment(lastEditedAt=7),
        'author not an author': bad_comment(author='m'),
        'author typename not a string': bad_comment(author={'__typename': 7}),
        'author without typename': bad_comment(author={'login': 'm'}),
        'editor not an author': bad_comment(editor='m'),
        'editor typename not a string': bad_comment(editor={'__typename': []}),
        'editor without typename': bad_comment(editor={'login': 'm'})}
    issue_shapes = {
        'number not an integer': issue_blocking({'nodes': [blocked_node(number='1')]}),
        'state not a string': issue_blocking({'nodes': [blocked_node(state=None)]}),
        'nameWithOwner not a string': issue_blocking({'nodes': [blocked_node(repo=7)]})}
    for depth in (1, 2, 3):
        issue_shapes[f'depth {depth} blocking null'] = nest(depth, None)
        issue_shapes[f'depth {depth} nodes null'] = nest(depth, {'nodes': None})
        issue_shapes[f'depth {depth} null node'] = nest(depth, {'nodes': [None]})

    def read_shape(answer, issue=None):
        return reading(answer, issue=issue)[:2]

    shapes = {label: read_shape(page([one])) for label, one in pull_shapes.items()}
    shapes.update({label: read_shape(page([], issue=one), issue='o/r#7')
                   for label, one in issue_shapes.items()})
    good = (read_shape(page([pull(1)])),
            read_shape(page([], issue=issue), issue='o/r#7'))
    expect('cap 22 comments and blocking of another shape',
           (shapes, good),
           ({label: ('unreadable', 'malformed answer')
             for label in [*pull_shapes, *issue_shapes]}, ((None, [1]), (issue, []))))
