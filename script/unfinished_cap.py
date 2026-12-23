"""The cap on unfinished pull requests: whether the launcher may start a new lane.

`script/opencode_junior` imports this module through `load_unfinished_cap()`; it is not a command.
It loads nothing and runs nothing by itself: the caller passes `run` (its `gh_read`) and the
functions of the repo-owner modules. The launcher calls it before it starts a new lane, and
`script/orchestrator pass` calls it, through that launcher, before it seats a repository owner for
a ready issue (`script/orchestrator_pass.py`, "THE SEATS"). `trusted_by` gives the pass its
`trusted`; `refuse_new_lane` in the launcher still builds the same function itself. The name
`trusted_by` is provisional, minted 2026-12-23 (UTC) by lane/388-pass-seat-policy.

THE COUNT. An open pull request in nifeos or partsfoundry, draft or ready, counts when its body
starts with `**Lane:**`, the test `agents/repo-owner.md` uses for a lane pull request; its author is
trusted (the caller's `trusted`, over the GraphQL author), since an outsider can write an owner line
and could otherwise stop the fleet; and it carries neither `needs-architect` nor `needs-bench`.
`blocked` counts. One GraphQL search reads them, 100 to a page, and the same request reads the
issue. The count is unreadable when `gh` fails or times out, the answer is malformed, a node is
null, the search reports more than 1000 results, the nodes read differ in number from
`issueCount`, or a trust list cannot be read. An unreadable count refuses a new lane and nothing
else.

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
5. It blocks unfinished work. A counted pull request's body names the issue in a `Blocked-by:` or
   `Blocked on:` line, as `deps.refs` reads it. Only that text form is read. A counted pull request
   has a trusted author, so an outsider cannot use this.

Repository names are compared in lower case in 1, 2 and 5. An exempt issue does not cover its
sub-issues or the issues it blocks: covering them would cost a read, and would let an edit on GitHub
widen a list that only the host's owner should widen.
"""

import json
import types

SEARCH = 'org:nifeos org:partsfoundry is:pr is:open'
SEARCH_LIMIT = 1000
_PULL_FIELDS = ('number body author{__typename login} repository{nameWithOwner} '
                'labels(first:100){nodes{name}} '
                'closingIssuesReferences(first:20){nodes{number repository{nameWithOwner}}}')
_SEARCH_FIELDS = ('search(type:ISSUE,query:$q,first:100,after:$after){issueCount '
                  'pageInfo{hasNextPage endCursor} nodes{... on PullRequest{'
                  + _PULL_FIELDS + '}}}')
ISSUE_QUERY = ('query($q:String!,$owner:String!,$name:String!,$number:Int!,$after:String){'
               'repository(owner:$owner,name:$name){issue(number:$number){body '
               'author{__typename login} labels(first:100){nodes{name}}}} ' + _SEARCH_FIELDS + '}')
SEARCH_QUERY = 'query($q:String!,$after:String){' + _SEARCH_FIELDS + '}'
LANE_PREFIX = '**Lane:**'
WAITS_ON_A_PERSON = frozenset(('needs-architect', 'needs-bench'))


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
    if not all(isinstance(text, str) for text in texts):
        raise TypeError


def read(issue, run):
    """`(issue node or None, pull request nodes)`: the issue `<owner>/<repo>#<N>`, when one is
    named, and every pull request of SEARCH. Raises `Unreadable`."""
    node, pulls, after = None, [], None
    while True:
        words = ['api', 'graphql', '-f', 'q=' + SEARCH]
        query = SEARCH_QUERY
        if issue is not None:
            repository, _, number = issue.partition('#')
            owner, _, name = repository.partition('/')
            words += ['-f', 'owner=' + owner, '-f', 'name=' + name, '-F', 'number=' + number]
            query = ISSUE_QUERY
        if after is not None:
            words += ['-f', 'after=' + after]
        try:
            data = json.loads(run(*words, '-f', 'query=' + query))['data']
            if issue is not None:
                node = data['repository']['issue']
                _check(node, False)
            found = data['search']
            total, page, more = found['issueCount'], found['nodes'], found['pageInfo']
            for one in page:
                _check(one, True)
            pulls += page
            if total > SEARCH_LIMIT:
                raise Unreadable(f'the search reports {total} results, over {SEARCH_LIMIT}')
            if not more['hasNextPage']:
                break
            after = more['endCursor']
            if not page or len(pulls) > total or not isinstance(after, str):
                raise Unreadable('the pages do not advance')
        except (KeyError, TypeError, ValueError):
            raise Unreadable('malformed answer')
        except Unreadable:
            raise
        except Exception as err:
            raise Unreadable(str(err))
    if len(pulls) != total:
        raise Unreadable(f'read {len(pulls)} of {total} results')
    return node, pulls


def _lane_pulls(pulls, trusted):
    return [pull for pull in pulls
            if pull['body'].startswith(LANE_PREFIX) and trusted(pull['author'])]


def counted(pulls, trusted):
    """The nodes of `pulls` that count; `trusted` is a function of a GraphQL author."""
    return [pull for pull in _lane_pulls(pulls, trusted) if not _labels(pull) & WAITS_ON_A_PERSON]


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
    blocks = any(kind == 'blocked-by' and target.lower() == name
                 for pull in unfinished
                 for kind, target in refs(pull['body'], pull['repository']['nameWithOwner']))
    return count, blocks


def selftest(expect):
    """The pure cases, called from the launcher's self-test. No network."""
    def pull(number, *labels, body='**Lane:** x', author='m', closes=()):
        return {'number': number, 'body': body,
                'author': {'__typename': 'User', 'login': author},
                'repository': {'nameWithOwner': 'O/r'},
                'labels': {'nodes': [{'name': label} for label in labels]},
                'closingIssuesReferences': {'nodes': [
                    {'number': n, 'repository': {'nameWithOwner': 'O/R'}} for n in closes]}}

    def page(nodes, total=None, more=None, issue=None):
        data = {'search': {'issueCount': len(nodes) if total is None else total, 'nodes': nodes,
                           'pageInfo': {'hasNextPage': more is not None, 'endCursor': more}}}
        if issue is not None:
            data['repository'] = {'issue': issue}
        return json.dumps({'data': data})

    def reading(*answers, issue=None):
        calls, left = [], list(answers)

        def run(*words):
            calls.append(words)
            answer = left.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        try:
            node, pulls = read(issue, run)
        except Unreadable as err:
            return 'unreadable', str(err), calls
        return node, [p['number'] for p in pulls], calls

    node, numbers, calls = reading(page([pull(1)], total=2, more='c1'),
                                   page([pull(2)], total=2))
    expect('cap 10 two pages are followed and both count',
           (node, numbers, ['after=c1' in words for words in calls],
            calls[0][:4], calls[0][4] == '-f'),
           (None, [1, 2], [False, True], ('api', 'graphql', '-f', 'q=' + SEARCH), True))
    issue = {'body': 'b', 'author': None, 'labels': {'nodes': []}}
    node, numbers, calls = reading(page([], issue=issue), issue='o/r#7')
    expect('cap 10 the issue is read with the pull requests',
           (node, numbers, calls[0][4:10], calls[0][-1] == 'query=' + ISSUE_QUERY),
           (issue, [], ('-f', 'owner=o', '-f', 'name=r', '-F', 'number=7'), True))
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
        return [(kind, f'{repository}#{number}') for kind, number in
                (line.split() for line in body.split('\n')[1:])]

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
    blocked = pull(1, body='**Lane:** x\nblocked-by 7')
    expect('cap 6 an issue that blocks unfinished work',
           [verdict(found)[1] for found in
            ([blocked], full + [pull(2, author='outsider', body='**Lane:** x\nblocked-by 7')],
             [pull(1, body='**Lane:** x\nblocks 7')],
             full + [pull(2, 'needs-architect', body='**Lane:** x\nblocked-by 7')])],
           [True, False, False, False])
    expect('cap 7 an issue that an open lane pull request closes',
           [verdict(full + [found])[1] for found in
            (pull(2, closes=(7,)), pull(2, 'needs-architect', closes=(7,)),
             pull(2, author='outsider', closes=(7,)), pull(2, closes=(8,)),
             pull(2, body='no owner line', closes=(7,)))],
           [True, True, False, False, False])
