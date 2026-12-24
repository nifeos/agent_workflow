#!/usr/bin/env python3
"""Keep the record of intake sessions, and the cap on them.

    intake_sessions.py --selftest

A session of the intake role reads text that anyone can write, so it starts only after `start` has
counted it. The launcher calls `start` with a record that `trust.route_untrusted` returned and the
numeric id of the account that wrote the text. The session's reader and writer call `current`, the
reader calls `record_read` and the writer calls `claim_write`, which lets each session write once.
This makes no network call and starts no process.

The caps count the sessions that started less than `WINDOW` ago: `SESSIONS_PER_DAY` in all,
`SESSIONS_PER_AUTHOR_PER_DAY` for one account and `SESSIONS_PER_ITEM_PER_DAY` for one item. They
are constants, so that a change is a reviewed commit and no environment variable raises them. The
record is saved before `start` returns, so a session that then fails to start still counts.

The state is `agent_workflow/intake.json` under `$XDG_STATE_HOME`, or `~/.local/state`. It holds
no title, body, comment or login. The account is its numeric id, which a rename does not change.
A malformed or unreadable state refuses every start.

Names: all provisional, minted by lane/170-intake-reader (#170). lane/170-intake-end-code minted
`end_code` and `END_CODE`.

BUGS.

1. The counts are per host.
2. A record is dropped by the first start that comes a day or more after its own, and that session
   can then no longer read or write.
3. One account can use up an item's three sessions with three comments, and nobody else's comment
   on that item then starts a session for up to a day.
4. Six accounts can use up `SESSIONS_PER_DAY`, and every other outsider then waits as long.
5. A session whose start is in the future, after the clock went back, counts until a day after that
   time.
"""

import contextlib
import datetime
import fcntl
import io
import json
import os
import re
import secrets
import sys
import tempfile
import uuid

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, 'agents', 'repo-owner', 'scripts'))
sys.path.insert(0, os.path.join(ROOT, 'script'))

import config  # noqa: E402
import trust  # noqa: E402
import visible_text  # noqa: E402

Failure = config.Failure

USAGE = 'usage: intake_sessions.py --selftest'
SESSIONS_PER_DAY = 30
SESSIONS_PER_AUTHOR_PER_DAY = 5
SESSIONS_PER_ITEM_PER_DAY = 3
WINDOW = datetime.timedelta(days=1)
SESSION = 'AGENT_WORKFLOW_INTAKE_SESSION'
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
END_CODE = re.compile(r'[0-9a-f]{8}')


class Refused(Failure):
    """A cap refused the start."""


def _is_int(value, least):
    return isinstance(value, int) and not isinstance(value, bool) and value >= least


def state_path(env):
    base = env.get('XDG_STATE_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'state')
    return os.path.join(base, 'agent_workflow', 'intake.json')


@contextlib.contextmanager
def _locked(path):
    """Hold the one lock of the state file until the block ends."""
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        handle = open(path + '.lock', 'a')
    except OSError:
        raise Failure('the intake state file cannot be locked')
    with handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
        except OSError:
            raise Failure('the intake state file cannot be locked')
        yield


def _check_session(record):
    if not (isinstance(record, dict)
            and set(record) == {'repository', 'number', 'kind', 'author', 'started', 'removed',
                                'partial', 'written', 'end_code'}
            and isinstance(record['repository'], str)
            and _is_int(record['number'], 1)
            and isinstance(record['kind'], str)
            and _is_int(record['author'], 1)
            and isinstance(record['partial'], bool)
            and isinstance(record['written'], bool)):
        return False
    try:
        trust._when(record['started'])
    except Failure:
        return False
    removed, code = record['removed'], record['end_code']
    if removed is None:
        return code is None
    return (
        isinstance(code, str) and bool(END_CODE.fullmatch(code))
        and isinstance(removed, dict)
        and all(isinstance(name, str) and _is_int(count, 0) for name, count in removed.items()))


def _check_state(state):
    if not (isinstance(state, dict) and set(state) == {'sessions'}
            and isinstance(state['sessions'], dict)
            and all(isinstance(session, str) and UUID.fullmatch(session) and _check_session(record)
                    for session, record in state['sessions'].items())):
        raise Failure('the intake state file is malformed')


def _load(path):
    try:
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
    except FileNotFoundError:
        return {'sessions': {}}
    except (OSError, UnicodeDecodeError):
        raise Failure('the intake state file cannot be read')
    try:
        state = json.loads(text)
    except ValueError:
        raise Failure('the intake state file is malformed')
    _check_state(state)
    return state


def _save(path, state):
    """Replace the state file. The caller holds the lock, which makes `<path>.new` safe."""
    _check_state(state)
    try:
        descriptor = os.open(path + '.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(state, handle)
        os.replace(path + '.new', path)
    except OSError:
        raise Failure('the intake state file cannot be written')


def _check_start(record, author, settings):
    organizations = [name.lower() for name in settings['trust']['organizations']]
    if not (isinstance(record, dict)
            and set(record) == {'repository', 'number', 'kind', 'role'}
            and isinstance(record['repository'], str)
            and trust.REPOSITORY.fullmatch(record['repository'])
            and record['repository'].split('/')[0].lower() in organizations
            and _is_int(record['number'], 1)
            and record['kind'] in trust.KINDS
            and record['role'] == settings['trust']['untrusted_role']):
        raise Failure('intake: the routed record is malformed')
    if not _is_int(author, 1):
        raise Failure('intake: the account id is malformed')


def start(record, author, settings, env=None, now=None):
    """Count a session for the routed `record` by `author`, and return its id.

    `now` is a UTC `datetime` with no zone, to the second. Raises `Refused` when a cap is full.
    """
    env = os.environ if env is None else env
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    _check_start(record, author, settings)
    repository, number = record['repository'], record['number']
    path = state_path(env)
    with _locked(path):
        state = _load(path)
        sessions = {session: old for session, old in state['sessions'].items()
                    if now - trust._when(old['started']) < WINDOW}
        by_author = [old for old in sessions.values() if old['author'] == author]
        by_item = [old for old in sessions.values()
                   if old['repository'].lower() == repository.lower() and old['number'] == number]
        for count, limit, scope in (
                (len(sessions), SESSIONS_PER_DAY, 'in all'),
                (len(by_author), SESSIONS_PER_AUTHOR_PER_DAY, 'for this account'),
                (len(by_item), SESSIONS_PER_ITEM_PER_DAY, f'for {repository}#{number}')):
            if count >= limit:
                raise Refused(f'intake: {count} sessions in a day {scope}, the limit is {limit}')
        session = str(uuid.uuid4())
        sessions[session] = {
            'repository': repository, 'number': number, 'kind': record['kind'], 'author': author,
            'started': now.strftime(TIME_FORMAT), 'removed': None, 'partial': False,
            'written': False, 'end_code': None}
        _save(path, {'sessions': sessions})
    return session


def current(env=None):
    """The id and the record of the session that `SESSION` names."""
    env = os.environ if env is None else env
    session = env.get(SESSION)
    if not session:
        raise Failure(f'intake: {SESSION} is not set')
    if not UUID.fullmatch(session):
        raise Failure(f'intake: {SESSION} is not a session id')
    record = _load(state_path(env))['sessions'].get(session)
    if record is None:
        raise Failure('intake: there is no such session')
    return session, record


def record_read(session, removed, partial, env=None):
    """Keep the greater count of each removed class for `session`, and `partial` once set.

    Return a new end code, which replaces the one before. The reader prints it on its last line, so
    an agent that hands it back to the writer has seen the end of that output. It is new in each
    call, because a later read can be cut when the first was not.
    """
    env = os.environ if env is None else env
    if not (isinstance(removed, dict)
            and all(name in visible_text.CLASSES and _is_int(count, 0)
                    for name, count in removed.items())):
        raise Failure('intake: the removed counts are malformed')
    if not isinstance(partial, bool):
        raise Failure('intake: partial is not a boolean')
    path = state_path(env)
    with _locked(path):
        state = _load(path)
        record = state['sessions'].get(session)
        if record is None:
            raise Failure('intake: there is no such session')
        kept = dict(record['removed'] or {})
        for name, count in removed.items():
            kept[name] = max(count, kept.get(name, 0))
        record['removed'] = kept
        record['partial'] = record['partial'] or partial
        code = record['end_code'] = secrets.token_hex(4)
        _save(path, state)
    return code


def claim_write(session, env=None):
    """Take the one write of `session`, and return its record as saved.

    The writer calls this before its request to GitHub, so a write that fails is not tried again:
    a second comment is worse than none.
    """
    env = os.environ if env is None else env
    path = state_path(env)
    with _locked(path):
        state = _load(path)
        record = state['sessions'].get(session)
        if record is None:
            raise Failure('intake: there is no such session')
        if record['removed'] is None:
            raise Failure('intake: read the item before writing')
        if record['written']:
            raise Failure('intake: this session has already written')
        record['written'] = True
        _save(path, state)
    return record


def selftest():
    settings = {'trust': {'organizations': ('nifeos', 'partsfoundry'),
                          'untrusted_role': 'intake'}}
    now = datetime.datetime(2026, 12, 24, 12, 0, 0)
    second = datetime.timedelta(seconds=1)
    account = 900000001

    def routed(number=1, repository='nifeos/nife'):
        return {'repository': repository, 'number': number, 'kind': 'issue', 'role': 'intake'}

    def begin(env, number=1, author=account, repository='nifeos/nife', when=now):
        return start(routed(number, repository), author, settings, env=env, now=when)

    def contents(env):
        try:
            with open(state_path(env), 'rb') as handle:
                return handle.read()
        except FileNotFoundError:
            return None

    def refusal(call, kind=Failure):
        """The text of the `kind` that `call` raises."""
        try:
            call()
        except kind as err:
            return str(err)
        raise AssertionError('nothing was refused')

    def expect(got, want, label):
        if got != want:
            raise AssertionError(f'{label}: {got!r}, want {want!r}')

    def fill_author(env):
        for number in range(1, 6):
            begin(env, number=number)

    def fill_item(env, when=now):
        for offset in range(3):
            begin(env, author=account + offset, when=when)

    def fill_all(env):
        for offset in range(30):
            begin(env, number=offset + 1, author=account + offset)

    def one(env):
        with contextlib.redirect_stdout(io.StringIO()):
            record = trust.route_untrusted(
                [{'repository': 'nifeos/nife', 'number': 7, 'kind': 'comment'}], settings)[0]
        session = start(record, account, settings, env=env, now=now)
        expect(json.loads(contents(env)), {'sessions': {session: {
            'repository': 'nifeos/nife', 'number': 7, 'kind': 'comment', 'author': account,
            'started': '2026-12-24T12:00:00Z', 'removed': None, 'partial': False,
            'written': False, 'end_code': None}}}, 'state')

    def two(env):
        bad = [dict(routed(), title='text'), dict(routed(), role='lane'),
               dict(routed(), kind='review'), routed(number=0), routed(number=True),
               routed(repository='other/nife')]
        for record in bad:
            refusal(lambda: start(record, account, settings, env=env, now=now))
        for author in (0, True, str(account)):
            refusal(lambda: start(routed(), author, settings, env=env, now=now))
        expect(contents(env), None, 'state')

    def three(env):
        fill_author(env)
        refusal(lambda: begin(env, number=6), Refused)
        begin(env, number=6, author=account + 1)

    def four(env):
        fill_item(env)
        other = dict(routed(repository='NifeOS/Nife'), kind='comment')
        refusal(lambda: start(other, account + 3, settings, env=env, now=now), Refused)

    def five(env):
        fill_all(env)
        refusal(lambda: begin(env, number=31, author=account + 30), Refused)

    def six(env):
        for fill, number, author, scope, limit in (
                (fill_author, 6, account, 'for this account', 5),
                (fill_item, 1, account + 3, 'for nifeos/nife#1', 3),
                (fill_all, 31, account + 30, 'in all', 30)):
            own = {'XDG_STATE_HOME': os.path.join(env['XDG_STATE_HOME'], str(limit))}
            fill(own)
            before = contents(own)
            text = refusal(lambda: begin(own, number=number, author=author), Refused)
            expect(text, f'intake: {limit} sessions in a day {scope}, the limit is {limit}',
                   'message')
            expect(str(author) in text, False, 'account id in the message')
            expect(contents(own), before, 'state')

    def seven(env):
        for name, when, counts in (('a day', now - WINDOW, False),
                                   ('younger', now - WINDOW + second, True),
                                   ('future', now + WINDOW, True)):
            own = {'XDG_STATE_HOME': os.path.join(env['XDG_STATE_HOME'], name)}
            fill_item(own, when=when)
            try:
                begin(own, author=account + 3)
            except Refused:
                expect(True, counts, name)
            else:
                expect(False, counts, name)
                expect(len(json.loads(contents(own))['sessions']), 1, 'sessions left')

    def eight(env):
        session = begin(env)
        short = json.loads(contents(env))
        del short['sessions'][session]['partial']
        texts = ['{"sessions": ', json.dumps(short)]
        for changes in ({'author': str(account)},
                        {'removed': {'control': -1}, 'end_code': '0a1b2c3d'},
                        {'written': 0}, {'removed': {}, 'end_code': None},
                        {'end_code': '0a1b2c3d'}, {'removed': {}, 'end_code': '0a1b2c3'}):
            state = json.loads(contents(env))
            state['sessions'][session].update(changes)
            texts.append(json.dumps(state))
        for text in texts:
            with open(state_path(env), 'w', encoding='utf-8') as handle:
                handle.write(text)
            for number, author in ((1, account), (2, account + 1)):
                refusal(lambda: begin(env, number=number, author=author))
            expect(contents(env), text.encode(), 'state')

    def nine(env):
        session = begin(env)
        expect(current(dict(env, **{SESSION: session}))[0], session, 'the session')
        refusal(lambda: current(env))
        for value in ('seven', str(uuid.uuid4())):
            refusal(lambda: current(dict(env, **{SESSION: value})))

    def ten(env):
        session = begin(env)
        own = dict(env, **{SESSION: session})
        first = record_read(session, {'tag-character': 3, 'control': 1}, True, env=env)
        expect(current(own)[1]['end_code'], first, 'the first code')
        second = record_read(session, {'tag-character': 1, 'bidi-control': 2}, False, env=env)
        record = current(own)[1]
        expect(record['end_code'], second, 'the second code')
        expect(second != first, True, 'a new code')
        expect(record['removed'], {'tag-character': 3, 'control': 1, 'bidi-control': 2},
               'removed')
        expect(record['partial'], True, 'partial')

    def eleven(env):
        seen = []

        def probed(name, real):
            def call(path, *rest):
                with open(path + '.lock', 'a') as handle:
                    try:
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        seen.append((name, True))
                    else:
                        seen.append((name, False))
                return real(path, *rest)
            return call

        real = {name: globals()[name] for name in ('_load', '_save')}
        try:
            globals().update({name: probed(name, function) for name, function in real.items()})
            first = start(routed(), account, settings, env=env)
            start(routed(), account, settings, env=env)
            record_read(first, {}, False, env=env)
            claim_write(first, env=env)
        finally:
            globals().update(real)
        expect(seen, [('_load', True), ('_save', True)] * 4, 'lock held')
        expect(os.stat(state_path(env)).st_mode & 0o777, 0o600, 'file mode')
        before = contents(env)
        refusal(lambda: record_read(str(uuid.uuid4()), {}, False, env=env))
        for removed, partial in (({'spoken': 1}, False), ({'control': True}, False),
                                 ({'control': -1}, False), ({}, None)):
            refusal(lambda: record_read(first, removed, partial, env=env))
        refusal(lambda: _save(state_path(env), {}))
        expect(contents(env), before, 'state')

    def twelve(env):
        session = begin(env)

        def refused(one, want):
            before = contents(env)
            expect(refusal(lambda: claim_write(one, env=env)), want, 'message')
            expect(contents(env), before, 'state')

        refused(session, 'intake: read the item before writing')
        record_read(session, {}, False, env=env)
        claimed = claim_write(session, env=env)
        expect(claimed, current(dict(env, **{SESSION: session}))[1], 'the record returned')
        expect(claimed['written'], True, 'written')
        refused(session, 'intake: this session has already written')
        refused(str(uuid.uuid4()), 'intake: there is no such session')

    cases = (one, two, three, four, five, six, seven, eight, nine, ten, eleven, twelve)
    bad = 0
    for number, case in enumerate(cases, 1):
        with tempfile.TemporaryDirectory() as folder:
            try:
                case({'XDG_STATE_HOME': folder})
            except Exception as err:  # A case that cannot finish has failed.
                print(f'intake_sessions.py selftest: case {number}: {type(err).__name__}: {err}',
                      file=sys.stderr)
                bad += 1
    if bad:
        return 1
    print(f'intake_sessions.py selftest: {len(cases)} cases pass')
    return 0


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
