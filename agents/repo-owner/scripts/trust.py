#!/usr/bin/env python3
"""Decide in code whether an author, a comment or an accepting label is trusted.

    trust.py check <owner>/<repo>#<N>
    trust.py --selftest

Trust is decided in code, from organization membership and the configured bots, before any text is
read. An author is trusted when the login is a member of one of the configured organizations or one
of the configured bots. Membership is read from the organization's member list, never from a
comment's `author_association`. The item carries no free text: `{'number': int, 'author': str,
'author_type': str, 'labels': [str], 'pull_request': bool}`. Label names are text an organization
member wrote, so they are allowed; the title, the body and every comment stay outside this module.

An outside issue is accepted only when a human member of a trusted organization applies the
configured accepting label, and only after the configured `acceptance_not_before` time. A label
event counts only when the timeline's `labeled` event names a human (type `User`) with no
`performed_via_github_app`, falls strictly after `acceptance_not_before`, has no later `unlabeled`
event for the same label, and is not followed by a rename or an edit. An outside pull request is
refused whatever its labels: a push after acceptance changes what a seat would read, and leaves no
`renamed` event and no `lastEditedAt`. Until `acceptance_not_before` is set, no acceptance counts,
because until #158's cut-over an agent acts under a human login and its label event cannot be told
apart from a person's.

`check` prints one line, `<owner>/<repo>#<N> <reason>`, and exits 0 whatever the verdict. It reads
membership, the item and, when needed, the timeline and edit time, and it never prints a title, a
body or a comment.

Part 2a-ii (#183) adds the gate, the `route_untrusted` seam and the label cap. Nothing calls this
library unattended yet.

BUGS.

1. Membership is read with the session's own login, which sees private members. A login that cannot
   see them reads a smaller set and trusts less, never more.
2. Until `acceptance_not_before` is set, no outside issue is accepted (the ruling's cut-over).
3. After the cut-over, a label applied through a member's own user token (a `gh` login or a
   personal access token) still reads as that person's. The rule holds only while no agent holds
   such a token after `acceptance_not_before`.
4. A verdict holds for the moment it was read. A reader that fetches the body later (part 3) must
   take the verdict and the body from one read, or check again after it, or an edit in between goes
   unseen.
5. `github-actions[bot]` and `dependabot[bot]` are only as trusted as the text they copy (the
   configuration's comment).
6. Every session still acts as one login with broad scopes; a scoped token for owner sessions is
   not designed here (#158). Until it lands, this gate is the only barrier between public text and
   that login.
7. An outside pull request is refused here; #186 accepts one by a member's review of its head
   commit.
8. The acceptance check reads two things, the edit record with its event count and then the
   timeline. An event that arrives between them makes the counts differ, and the item is refused
   until the next run. Pull requests are not read this way; GitHub's filtered `totalCount` is wrong
   on them.
9. Unmeasured: whether GitHub's timeline names a label by its name when applied or by its current
   name. If the current name, renaming another label to the accepting label would make a member's
   old event read as acceptance. Renaming a label needs maintain rights, so only a member can do
   it.
"""

import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

Failure = config.Failure

REPOSITORY = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')
LOGIN = re.compile(r'[A-Za-z0-9-]+(\[bot\])?')


def gh(*args):
    run = subprocess.run(['gh', *args], capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


@dataclass(frozen=True)
class Trust:
    members: frozenset
    bots: frozenset
    settings: dict


def members(org, run=gh):
    """The lowercased logins of one organization's members, read with pagination."""
    out = run('api', '--paginate', f'orgs/{org}/members?per_page=100', '--jq', '.[].login')
    logins = [line.strip().lower() for line in out.splitlines() if line.strip()]
    if not logins:
        raise Failure(f'{org}: no members read; refusing to trust anyone')
    return logins


def load_trust(settings, run=gh):
    """The trusted members and bots from the configured `[trust]` section."""
    trust_settings = settings['trust']
    found = set()
    for org in trust_settings['organizations']:
        found.update(members(org, run=run))
    bots = frozenset(login.lower() for login in trust_settings['bots'])
    return Trust(members=frozenset(found), bots=bots, settings=trust_settings)


def author_trusted(login, trust):
    if not login:
        return False
    login = login.lower()
    return login in trust.members or login in trust.bots


def human_member(actor, trust):
    """True only for a timeline actor of type `User` whose login is a trusted member."""
    if actor.get('type') != 'User':
        return False
    login = actor.get('login')
    return bool(login) and login.lower() in trust.members


TRUSTED = 'trusted author'
ACCEPTED = 'accepted'
PULL_REQUEST = 'acceptance refused: a pull request'
NO_ACCEPTANCE = 'no acceptance'
REMOVED = 'acceptance removed'
BY_APP = 'acceptance refused: applied by an app'
BY_BOT = 'acceptance refused: applied by a bot'
NOT_MEMBER = 'acceptance refused: {login} is not a member'
BEFORE_CUT_OVER = 'acceptance before the cut-over'
RENAMED = 'renamed after acceptance'
EDITED = 'edited after acceptance'


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reason: str


PROJECTION = (
    '.[] | select(.event == "labeled" or .event == "unlabeled" or .event == "renamed") '
    '| {event, created_at, label: (.label.name // null), actor: {login: (.actor.login // null), '
    'type: (.actor.type // null)}, app: (.performed_via_github_app != null)}')

ISSUE_QUERY = (
    'query($owner: String!, $name: String!, $number: Int!) { '
    'repository(owner: $owner, name: $name) { '
    'issueOrPullRequest(number: $number) { __typename ... on Issue { lastEditedAt '
    'timelineItems(itemTypes: [LABELED_EVENT, UNLABELED_EVENT, RENAMED_TITLE_EVENT]) '
    '{ totalCount } } } } }')


def _when(text):
    try:
        return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ')
    except (TypeError, ValueError):
        raise Failure(f'cannot read the time {text!r}')


def _check_event(repository, number, event):
    actor = event.get('actor') if isinstance(event, dict) else None
    ok = (
        isinstance(event, dict)
        and set(('event', 'created_at', 'label', 'actor', 'app')) <= set(event)
        and isinstance(event['event'], str)
        and isinstance(event['created_at'], str)
        and (event['label'] is None or isinstance(event['label'], str))
        and isinstance(actor, dict)
        and set(('login', 'type')) <= set(actor)
        and (actor['login'] is None or isinstance(actor['login'], str))
        and (actor['type'] is None or isinstance(actor['type'], str))
        and isinstance(event['app'], bool))
    if not ok:
        raise Failure(f'{repository}#{number}: a timeline event is malformed')


def timeline(repository, number, run=gh):
    """The projected timeline events, sorted stably by their parsed `created_at`."""
    out = run('api', '--paginate',
              f'repos/{repository}/issues/{number}/timeline?per_page=100', '--jq', PROJECTION)
    events = []
    for line in out.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            raise Failure(f'{repository}#{number}: the timeline is not JSON')
        _check_event(repository, number, event)
        events.append(event)
    return sorted(events, key=lambda event: _when(event['created_at']))


def issue_edits(repository, number, run=gh):
    """The issue's last edit time and its count of label and rename events."""
    owner, name = repository.split('/')
    out = run('api', 'graphql', '-f', f'owner={owner}', '-f', f'name={name}',
              '-F', f'number={number}', '-f', 'query=' + ISSUE_QUERY,
              '--jq', '.data.repository.issueOrPullRequest')
    try:
        record = json.loads(out)
    except ValueError:
        raise Failure(f'{repository}#{number}: no such issue')
    if record is None:
        raise Failure(f'{repository}#{number}: no such issue')
    if not isinstance(record, dict):
        raise Failure(f'{repository}#{number}: the edit record is malformed')
    if record.get('__typename') != 'Issue':
        raise Failure(f'{repository}#{number}: not an issue')
    edited_at = record.get('lastEditedAt')
    items = record.get('timelineItems')
    count = items.get('totalCount') if isinstance(items, dict) else None
    if ((edited_at is not None and not isinstance(edited_at, str))
            or not isinstance(count, int) or isinstance(count, bool) or count < 0):
        raise Failure(f'{repository}#{number}: the edit record is malformed')
    return edited_at, count


def acceptance(item, trust, events, edited_at):
    """The verdict on one item, from its labels and timeline, with no network call."""
    if author_trusted(item['author'], trust):
        return Verdict(True, TRUSTED)
    if item['pull_request']:
        return Verdict(False, PULL_REQUEST)
    label = trust.settings['accepting_label']
    if label not in item['labels']:
        return Verdict(False, NO_ACCEPTANCE)
    at = None
    for index, event in enumerate(events):
        if event['event'] == 'labeled' and event.get('label') == label:
            at = index
    if at is None:
        return Verdict(False, NO_ACCEPTANCE)
    label_event = events[at]
    for event in events[at + 1:]:
        if event['event'] == 'unlabeled' and event.get('label') == label:
            return Verdict(False, REMOVED)
    if label_event['app']:
        return Verdict(False, BY_APP)
    if label_event['actor']['type'] != 'User':
        return Verdict(False, BY_BOT)
    actor = label_event['actor']
    if not human_member(actor, trust):
        login = actor.get('login')
        named = login if isinstance(login, str) and LOGIN.fullmatch(login) else (
            'an unreadable login')
        return Verdict(False, NOT_MEMBER.format(login=named))
    not_before = trust.settings['acceptance_not_before']
    label_time = _when(label_event['created_at'])
    if not not_before or label_time <= _when(not_before):
        return Verdict(False, BEFORE_CUT_OVER)
    for event in events:
        if event['event'] == 'renamed' and _when(event['created_at']) >= label_time:
            return Verdict(False, RENAMED)
    if edited_at is not None and _when(edited_at) >= label_time:
        return Verdict(False, EDITED)
    return Verdict(True, ACCEPTED)


def accept(repository, item, trust, run=gh):
    """The network form: checks the item first, and reads the issue only when it may count."""
    if author_trusted(item['author'], trust):
        return Verdict(True, TRUSTED)
    if item['pull_request']:
        return Verdict(False, PULL_REQUEST)
    if trust.settings['accepting_label'] not in item['labels']:
        return Verdict(False, NO_ACCEPTANCE)
    edited_at, event_count = issue_edits(repository, item['number'], run=run)
    events = timeline(repository, item['number'], run=run)
    if len(events) != event_count:
        raise Failure(f'{repository}#{item["number"]}: read {len(events)} label and rename '
                      f'events, GitHub counts {event_count}')
    return acceptance(item, trust, events, edited_at)


def trusted_comments(comments, trust):
    """The comments whose author is trusted, in input order, and the count of the rest."""
    kept = [comment for comment in comments if author_trusted(comment['author'], trust)]
    return kept, len(comments) - len(kept)


ITEM_PROJECTION = (
    '{number, author: .user.login, author_type: .user.type, labels: [.labels[].name], '
    'pull_request: (.pull_request != null)}')


def item(repository, number, run=gh):
    out = run('api', f'repos/{repository}/issues/{number}', '--jq', ITEM_PROJECTION)
    try:
        found = json.loads(out)
    except ValueError:
        raise Failure(f'{repository}#{number}: the item is not JSON')
    ok = (
        isinstance(found, dict)
        and set(('number', 'author', 'author_type', 'labels', 'pull_request')) <= set(found)
        and isinstance(found['number'], int) and not isinstance(found['number'], bool)
        and found['number'] == number
        and (found['author'] is None or isinstance(found['author'], str))
        and (found['author_type'] is None or isinstance(found['author_type'], str))
        and isinstance(found['labels'], list)
        and all(isinstance(label, str) for label in found['labels'])
        and isinstance(found['pull_request'], bool))
    if not ok:
        raise Failure(f'{repository}#{number}: the item is malformed')
    return found


CHECK = re.compile(REPOSITORY.pattern + r'#[1-9][0-9]*')
USAGE = 'usage: trust.py check <owner>/<repo>#<N>'


def main(argv, run=None, settings=None):
    if '--selftest' in argv:
        return selftest()
    if len(argv) != 2 or argv[0] != 'check' or not CHECK.fullmatch(argv[1]):
        print(USAGE, file=sys.stderr)
        return 2
    reference = argv[1]
    repository, _, number_text = reference.partition('#')
    number = int(number_text)
    try:
        if run is None:
            run = gh
        if settings is None:
            settings = config.load()
        trust = load_trust(settings, run=run)
        one = item(repository, number, run=run)
        verdict = accept(repository, one, trust, run=run)
    except Failure as err:
        print(f'trust.py: {err}', file=sys.stderr)
        return 1
    print(f'{repository}#{number} {verdict.reason}')
    return 0


BOTS = frozenset({'dependabot[bot]', 'github-actions[bot]', 'nife-smelter[bot]',
                  'partsfoundry-smelter[bot]'})
MEMBERS = frozenset({'calef', 'architect'})
LABEL_TIME = '2027-01-02T00:00:00Z'
NOT_BEFORE = '2027-01-01T00:00:00Z'


def _trust(**overrides):
    settings = dict(config.load(env={})['trust'])
    settings['acceptance_not_before'] = NOT_BEFORE
    settings.update(overrides)
    return Trust(members=MEMBERS, bots=BOTS, settings=settings)


def _outside(**overrides):
    out = {'number': 7, 'author': 'stranger', 'author_type': 'User',
           'labels': ['intake-accepted'], 'pull_request': False}
    out.update(overrides)
    return out


def _event(event='labeled', at=LABEL_TIME, label='intake-accepted', login='calef',
           actor_type='User', app=False):
    return {'event': event, 'created_at': at, 'label': label,
            'actor': {'login': login, 'type': actor_type}, 'app': app}


def _unlabeled(at, label='intake-accepted', login='calef'):
    return _event(event='unlabeled', at=at, label=label, login=login)


def _renamed(at):
    return {'event': 'renamed', 'created_at': at, 'label': None,
            'actor': {'login': 'calef', 'type': 'User'}, 'app': False}


def selftest():
    settings = config.load(env={})
    trust = _trust()
    cases = []

    def add(name, got, want):
        cases.append((name, got, want))

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    def verdict(one, events, edited_at=None, trust=trust):
        return acceptance(one, trust, events, edited_at)

    add('shipped trust equals defaults', settings['trust'], config.DEFAULTS['trust'])
    add('shipped acceptance is off', settings['trust']['acceptance_not_before'], '')

    with tempfile.TemporaryDirectory() as tmp:
        def write(name, text):
            path = os.path.join(tmp, name)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            return path

        alt_path = write('alt.toml', '[trust]\norganizations = ["a"]\n')
        alt = config.load(env={'REPO_OWNER_CONFIG': alt_path})['trust']
        add('trust section overlays',
            (alt['organizations'], alt['bots'], alt['accepting_label'],
             alt['acceptance_not_before']),
            (('a',), settings['trust']['bots'], 'intake-accepted', ''))

        empty_path = write('empty.toml', '[trust]\norganizations = []\n')
        empty_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': empty_path})) or ''
        add('empty organizations refused',
            (empty_path in empty_error
             and 'must name at least one organization' in empty_error), True)

        unknown_path = write('unknown.toml', '[trust]\nmembers = []\n')
        unknown_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': unknown_path})) or ''
        add('unknown trust key refused',
            unknown_path in unknown_error and "'members'" in unknown_error, True)

        bad_errors = []
        for index, text in enumerate(('"2027-01-01"', '"2027-13-01T00:00:00Z"',
                                      '"2027-01-01T00:00:00Z\\n"')):
            path = write(f'bad{index}.toml', '[trust]\nacceptance_not_before = ' + text + '\n')
            bad_errors.append(
                error_of(lambda path=path: config.load(
                    env={'REPO_OWNER_CONFIG': path})) or '')
        add('bad not-before refused',
            all('must be empty or a UTC time such as 2027-01-01T00:00:00Z' in err
                for err in bad_errors), True)

        add('trust keys default',
            (settings['trust']['untrusted_role'], settings['trust']['untrusted_label'],
             settings['trust']['label_writes_per_run']),
            ('intake', 'untrusted-intake', 30))

        role_path = write('bad-role.toml', '[trust]\nuntrusted_role = "Intake Role"\n')
        role_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': role_path})) or ''
        add('bad untrusted role refused', 'must be a role name' in role_error, True)

        zero_path = write('zero-writes.toml', '[trust]\nlabel_writes_per_run = 0\n')
        zero_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': zero_path})) or ''
        add('zero label writes refused', 'must be an integer at least 1' in zero_error, True)

        accept_path = write('accept-clash.toml',
                            '[trust]\nuntrusted_label = "intake-accepted"\n')
        accept_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': accept_path})) or ''
        add('labels must differ', 'must differ from [trust] accepting_label' in accept_error,
            True)

        clash_path = write('clash.toml', '[trust]\nuntrusted_label = "triaged"\n')
        clash_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': clash_path})) or ''
        hold_path = write('hold.toml', '[trust]\nuntrusted_label = "blocked"\n')
        hold_label = config.load(
            env={'REPO_OWNER_CONFIG': hold_path})['trust']['untrusted_label']
        add('untrusted label clash refused',
            ('must differ from [labels] ready' in clash_error, hold_label),
            (True, 'blocked'))

        type_path = write('role-type.toml', '[trust]\nuntrusted_role = 5\n')
        type_error = error_of(
            lambda: config.load(env={'REPO_OWNER_CONFIG': type_path})) or ''
        add('untrusted role type refused',
            (type_path in type_error, 'must be a string' in type_error), (True, True))

    add('member trusted', author_trusted('calef', trust), True)
    add('member trusted ignoring case',
        (author_trusted('ARCHITECT', trust), author_trusted('architect', trust)),
        (True, True))
    add('configured bot trusted',
        [author_trusted(bot, trust) for bot in settings['trust']['bots']],
        [True, True, True, True])
    add('other bot untrusted', author_trusted('renovate[bot]', trust), False)
    add('outsider untrusted',
        (author_trusted('stranger', trust), author_trusted(None, trust),
         author_trusted('', trust)),
        (False, False, False))

    member_calls = []

    def fake_members(*args):
        member_calls.append(args)
        return 'calef\nArchitect\n'

    read = members('nifeos', run=fake_members)
    add('members read with pagination',
        (member_calls[0], read),
        (('api', '--paginate', 'orgs/nifeos/members?per_page=100', '--jq', '.[].login'),
         ['calef', 'architect']))

    def fake_empty(*args):
        return ''

    empty_read = error_of(lambda: load_trust(settings, run=fake_empty)) or ''
    add('empty member list refused',
        'nifeos' in empty_read and 'refusing to trust anyone' in empty_read, True)

    def fake_failed(*args):
        if 'orgs/nifeos/' in ' '.join(args):
            return 'calef\n'
        raise Failure('partsfoundry: read failed')

    failed_read = error_of(lambda: load_trust(settings, run=fake_failed)) or ''
    add('failed member read refused', 'partsfoundry: read failed' in failed_read, True)

    add('trusted author needs no acceptance',
        verdict(_outside(author='calef'), []), Verdict(True, TRUSTED))
    add('outside pull request refused',
        verdict(_outside(pull_request=True), [_event()]), Verdict(False, PULL_REQUEST))
    add('no label no acceptance',
        verdict(_outside(labels=['triaged']), [_event()]), Verdict(False, NO_ACCEPTANCE))
    add('label without event no acceptance',
        verdict(_outside(), []), Verdict(False, NO_ACCEPTANCE))
    add('member accepts', verdict(_outside(), [_event()]), Verdict(True, ACCEPTED))
    add('cut-over not set',
        verdict(_outside(), [_event()], trust=_trust(acceptance_not_before='')),
        Verdict(False, BEFORE_CUT_OVER))
    add('label before cut-over',
        verdict(_outside(), [_event(at='2026-12-31T23:59:59Z')]),
        Verdict(False, BEFORE_CUT_OVER))
    add('label at cut-over',
        verdict(_outside(), [_event(at='2027-01-01T00:00:00Z')]),
        Verdict(False, BEFORE_CUT_OVER))
    add('app-applied refused',
        verdict(_outside(), [_event(app=True)]), Verdict(False, BY_APP))
    add('bot-applied refused',
        (verdict(_outside(), [_event(login='nife-smelter[bot]', actor_type='Bot')]),
         verdict(_outside(), [_event(login='github-actions[bot]', actor_type='Bot')]),
         verdict(_outside(), [_event(login='nife-smelter[bot]', actor_type='Bot')],
                 trust=Trust(MEMBERS | {'nife-smelter[bot]'}, BOTS, trust.settings))),
        (Verdict(False, BY_BOT), Verdict(False, BY_BOT), Verdict(False, BY_BOT)))
    add('outsider-applied refused',
        verdict(_outside(), [_event(login='stranger')]),
        Verdict(False, NOT_MEMBER.format(login='stranger')))
    add('unreadable login not printed',
        (verdict(_outside(), [_event(login='x y')]),
         verdict(_outside(), [_event(login='stranger\n')])),
        (Verdict(False, NOT_MEMBER.format(login='an unreadable login')),
         Verdict(False, NOT_MEMBER.format(login='an unreadable login'))))
    add('newest label event decides',
        verdict(_outside(), [_event(), _event(login='stranger', at='2027-01-02T00:00:01Z')]),
        Verdict(False, NOT_MEMBER.format(login='stranger')))
    add('removed acceptance',
        verdict(_outside(), [_event(), _unlabeled('2027-01-02T00:00:01Z')]),
        Verdict(False, REMOVED))
    add('accepted again',
        verdict(_outside(), [_event(), _unlabeled('2027-01-02T00:00:01Z'),
                             _event(at='2027-01-02T00:00:02Z')]),
        Verdict(True, ACCEPTED))
    add('other labels ignored',
        (verdict(_outside(), [_event(label='triaged')]),
         verdict(_outside(), [_event(),
                              _event(label='triaged', login='stranger',
                                     at='2027-01-02T00:00:01Z')])),
        (Verdict(False, NO_ACCEPTANCE), Verdict(True, ACCEPTED)))
    add('renamed after acceptance',
        (verdict(_outside(), [_event(), _renamed('2027-01-02T00:00:01Z')]),
         verdict(_outside(), [_event(), _renamed(LABEL_TIME)])),
        (Verdict(False, RENAMED), Verdict(False, RENAMED)))
    add('renamed before acceptance',
        verdict(_outside(), [_event(), _renamed('2027-01-01T23:59:59Z')]),
        Verdict(True, ACCEPTED))
    add('edited after acceptance',
        (verdict(_outside(), [_event()], edited_at='2027-01-02T00:00:01Z'),
         verdict(_outside(), [_event()], edited_at=LABEL_TIME)),
        (Verdict(False, EDITED), Verdict(False, EDITED)))
    add('edited before acceptance',
        (verdict(_outside(), [_event()], edited_at='2027-01-01T23:59:59Z'),
         verdict(_outside(), [_event()], edited_at=None)),
        (Verdict(True, ACCEPTED), Verdict(True, ACCEPTED)))
    add('bad time refused',
        error_of(lambda: acceptance(_outside(), trust, [_event(at='yesterday')], None))
        is not None, True)

    calls = []

    def fake_none(*args):
        calls.append(args)
        return ''

    add('unlabeled item costs no call',
        (accept('o/r', _outside(labels=[]), trust, run=fake_none), len(calls)),
        (Verdict(False, NO_ACCEPTANCE), 0))

    calls = []
    add('trusted item costs no call',
        (accept('o/r', _outside(author='calef'), trust, run=fake_none), len(calls)),
        (Verdict(True, TRUSTED), 0))

    calls = []
    add('pull request costs no call',
        (accept('o/r', _outside(pull_request=True), trust, run=fake_none), len(calls)),
        (Verdict(False, PULL_REQUEST), 0))

    calls = []

    def fake_network(*args):
        calls.append(args)
        if 'graphql' in args:
            return json.dumps({'__typename': 'Issue', 'lastEditedAt': None,
                               'timelineItems': {'totalCount': 0}})
        return ''

    add('labeled item reads timeline and edit time',
        (accept('o/r', _outside(), trust, run=fake_network), calls),
        (Verdict(False, NO_ACCEPTANCE),
         [('api', 'graphql', '-f', 'owner=o', '-f', 'name=r', '-F', 'number=7',
           '-f', 'query=' + ISSUE_QUERY, '--jq', '.data.repository.issueOrPullRequest'),
          ('api', '--paginate', 'repos/o/r/issues/7/timeline?per_page=100', '--jq',
           PROJECTION)]))

    def fake_out_of_order(*args):
        return (json.dumps(_event(at='2027-01-02T00:00:02Z')) + '\n'
                + json.dumps(_unlabeled('2027-01-02T00:00:01Z')) + '\n')

    sorted_events = timeline('o/r', 7, run=fake_out_of_order)

    def fake_same_second(*args):
        return (json.dumps(_event()) + '\n'
                + json.dumps(_unlabeled(LABEL_TIME)) + '\n')

    same_second = timeline('o/r', 7, run=fake_same_second)
    add('timeline sorted by time',
        (acceptance(_outside(), trust, sorted_events, None),
         [event['event'] for event in same_second]),
        (Verdict(True, ACCEPTED), ['labeled', 'unlabeled']))

    add('projection drops rename text',
        ('rename:' in PROJECTION, '.rename' in PROJECTION,
         '.body' in PROJECTION, '.title' in PROJECTION),
        (False, False, False, False))

    def fake_dropped(*args):
        if 'graphql' in args:
            return json.dumps({'__typename': 'Issue', 'lastEditedAt': None,
                               'timelineItems': {'totalCount': 3}})
        return (json.dumps(_event()) + '\n'
                + json.dumps(_unlabeled('2027-01-02T00:00:01Z')) + '\n')

    dropped = error_of(lambda: accept('o/r', _outside(), trust, run=fake_dropped)) or ''
    add('dropped page refused',
        ('read 2 label and rename events' in dropped
         and 'GitHub counts 3' in dropped), True)

    def fake_null_item(*args):
        return 'null'

    null_item = error_of(lambda: accept('o/r', _outside(), trust, run=fake_null_item)) or ''

    def fake_pull_request(*args):
        return json.dumps({'__typename': 'PullRequest'})

    pull_request = error_of(
        lambda: accept('o/r', _outside(), trust, run=fake_pull_request)) or ''
    add('missing item refused',
        ('no such issue' in null_item and 'not an issue' in pull_request), True)

    bad_items = ['not json', 'null',
                 json.dumps({'number': 7, 'author': 'stranger', 'author_type': 'User',
                             'labels': None, 'pull_request': False}),
                 json.dumps({'number': 7, 'author': 'stranger', 'author_type': 'User',
                             'labels': [], 'pull_request': 'false'})]
    item_errors = [
        error_of(lambda out=out: item('o/r', 7, run=lambda *args: out))
        for out in bad_items]
    timeline_errors = [
        error_of(lambda: timeline('o/r', 7, run=lambda *args: 'not json\n')),
        error_of(lambda: timeline('o/r', 7, run=lambda *args: json.dumps(
            {'event': 'labeled', 'created_at': LABEL_TIME, 'label': 'intake-accepted',
             'actor': {'login': 'calef', 'type': 'User'}}) + '\n')),
    ]
    stdout = io.StringIO()
    stderr = io.StringIO()

    def fake_not_json(*args):
        text = ' '.join(args)
        if 'members?per_page=100' in text:
            return 'calef\n'
        if 'issues/7' in text:
            return 'not json'
        return ''

    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        bad_main_rc = main(['check', 'o/r#7'], run=fake_not_json, settings=settings)
    add('bad reads refused',
        (all(err is not None for err in item_errors),
         all(err is not None for err in timeline_errors),
         bad_main_rc, stdout.getvalue(), 'trust.py:' in stderr.getvalue()),
        (True, True, 1, '', True))

    def fake_edited(last_edited):
        def fake(*args):
            if 'graphql' in args:
                return json.dumps({'__typename': 'Issue', 'lastEditedAt': last_edited,
                                   'timelineItems': {'totalCount': 1}})
            return json.dumps(_event()) + '\n'
        return fake

    add('accept passes the edit time',
        (accept('o/r', _outside(), trust, run=fake_edited('2027-01-02T00:00:01Z')),
         accept('o/r', _outside(), trust, run=fake_edited(None))),
        (Verdict(False, EDITED), Verdict(True, ACCEPTED)))

    add('projection text pinned',
        all(literal in PROJECTION for literal in (
            'app: (.performed_via_github_app != null)',
            'type: (.actor.type // null)',
            'label: (.label.name // null)',
            'login: (.actor.login // null)',
            'select(.event == "labeled" or .event == "unlabeled" or .event == "renamed")')),
        True)

    add('item projection text pinned',
        all(literal in ITEM_PROJECTION for literal in (
            'pull_request: (.pull_request != null)',
            'author: .user.login',
            'author_type: .user.type',
            'labels: [.labels[].name]')),
        True)

    add('issue query pinned',
        all(literal in ISSUE_QUERY for literal in (
            '__typename',
            'lastEditedAt',
            'timelineItems(itemTypes: [LABELED_EVENT, UNLABELED_EVENT, '
            'RENAMED_TITLE_EVENT]) { totalCount }')),
        True)

    comments = [{'author': 'calef'}, {'author': 'stranger'},
                {'author': 'github-actions[bot]'}]
    add('untrusted comments dropped', trusted_comments(comments, trust),
        ([{'author': 'calef'}, {'author': 'github-actions[bot]'}], 1))

    calls = []

    def fake_check(*args):
        calls.append(args)
        text = ' '.join(args)
        if 'members?per_page=100' in text:
            return 'calef\n'
        if 'issues/7' in text:
            return json.dumps(_outside(labels=[]))
        return ''

    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        check_rc = main(['check', 'o/r#7'], run=fake_check, settings=settings)
    add('check prints one verdict line',
        (stdout.getvalue(), check_rc, len(calls)), ('o/r#7 no acceptance\n', 0, 3))

    calls = []

    def fake_usage(*args):
        calls.append(args)
        return ''

    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
        short_rc = main(['check', 'o/r'], run=fake_usage, settings=settings)
        bad_ref_rc = main(['check', 'o/r#7\n'], run=fake_usage, settings=settings)
    add('check refuses a bad reference', (short_rc, bad_ref_rc, len(calls)), (2, 2, 0))

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'trust.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'trust.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))