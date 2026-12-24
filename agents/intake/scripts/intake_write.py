#!/usr/bin/env python3
"""Post one intake answer, as plain text, on the item of the current intake session.

    intake_write.py < answers.json
    intake_write.py --selftest

There is no target argument: the item is the one the session's record names. Standard input is one
JSON object of at most `MAXIMUM_INPUT_BYTES` bytes with exactly the keys in `KEYS`; `_answers` says
what each may hold. The code builds the comment, escapes the agent's text and begins each line that
holds it with a fixed label. The counts come from the session's record, and the labels from the
answers, never from a name the agent gives. Each session writes once.

Exit 0 is a posted comment, 1 a failure on standard error and 2 bad usage.
Names: all provisional, minted by lane/170-intake-write (#170). lane/170-intake-end-code minted the
key `end_code`.

BUGS.

1. It must run outside the sandbox of the session, as `intake_read.py` must.
2. An agent that was steered can still write a false or rude sentence of plain text, once. The
   comment says that an agent wrote it and that a maintainer decides.
3. An edit that lands after the agent read the item is not seen; it is an event of its own.
4. In a session for an outside item, a comment by another outsider can steer the label `duplicate`
   onto it. `duplicate` takes the issue out of the triage and ready lists, and it stays until a
   member removes it. The number, checked to be another issue here, also makes one reference on
   that issue.
5. The comment carries text that an outsider can steer, under the account whose token the session
   has. The agents that trust a comment by its author would then trust that text. So part 5 must
   not start the role under an account that any trust list or rule here names, the agents' App
   included. It gets one of its own, or the readers of those lists leave its comments out. Until
   then nothing calls this script.
6. GitHub still links a commit hash in the text, and a repository's own autolink prefixes. A bare
   host name is not linked, and the text can still name one. An emoji name between colons still
   becomes the emoji, and an advisory number a link to its advisory.
7. A write that fails after `claim_write` is not repeated, so that session ends without an answer.
8. No label is ever taken off. When the author supplies the reproduction later,
   `needs-reproduction` stays until a member removes it.
9. With the permissions the role has now, GitHub refuses a comment on a pull request, so a session
   on one ends without an answer. Part 5 must not route pull requests to this role until the role's
   row in `script/role_permissions.toml` allows the comment and `script/permission_probe` has
   measured it.
10. An agent that copies the end code wrongly, or that the item misleads into handing back another
    one, makes the comment say that the item was not read in full when it was.
"""

import contextlib
import io
import json
import os
import re
import string
import sys
import tempfile
import types

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'agents', 'repo-owner', 'scripts'))
sys.path.insert(0, os.path.join(ROOT, 'script'))

import config  # noqa: E402
import intake_read  # noqa: E402
import intake_sessions  # noqa: E402
import trust  # noqa: E402
import visible_text  # noqa: E402

Failure = config.Failure

USAGE = 'usage: intake_write.py [--selftest]'
MAXIMUM_INPUT_BYTES = 65536
TEXT_LIMIT = 600
MISSING = 5
REFERENCE = re.compile(r'(?:#|GH-)\d', re.IGNORECASE)
KEYS = ('summary', 'reply', 'missing', 'reproduction', 'duplicate_of', 'size', 'security',
        'suspicious', 'complete', 'end_code')
REPRODUCTION = {'present': 'the report has one, and it has not been run',
                'missing': 'the report has none', 'not-applicable': 'not applicable'}
SIZES = ('small', 'medium', 'large')
SUSPICIOUS = {'instructions-to-an-agent': 'instructions addressed to an agent',
              'links-to-run': 'links to run',
              'asks-for-credentials': 'a request for credentials'}
LABELS = ('needs-reproduction', 'duplicate', 'awaits-acceptance')
DECIDED = {'declined', 'wontfix', 'invalid'}
OPENING = ('Thank you. This is an automated answer from the intake agent of this repository, which '
           'can comment and label and can do nothing else. A maintainer decides what happens next.')
ACCEPT_ISSUE = ('a member applies the label `{label}`. Any edit or rename after that voids it, a '
                "member's too.")
ACCEPT_PULL_REQUEST = (
    'a member submits a review of the head commit. A review in any state accepts it, one that asks '
    'for changes too, so to object only, comment on the conversation. A push, an edit, a rename or '
    'a reopening after the review voids it, and so does a deleted or restored head branch.')


def _is_text(value):
    return (isinstance(value, str) and 1 <= len(value) <= TEXT_LIMIT
            and value == value.strip() and value == visible_text.strip_invisible(value)[0]
            and not any(part in value for part in ('\n', '\t', '@', '$', '://'))
            and 'www.' not in value.lower() and not REFERENCE.search(value))


def _is_one_of(value, allowed):
    return isinstance(value, str) and value in allowed


def _answers(data):
    """The answers that `data` holds. No refusal holds a value or a name that the agent chose."""
    if len(data) > MAXIMUM_INPUT_BYTES:
        raise Failure(f'the answers are over {MAXIMUM_INPUT_BYTES} bytes')
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise Failure('the answers are not UTF-8')
    try:
        answers = json.loads(text)
    except (ValueError, RecursionError):
        raise Failure('the answers are not JSON')
    if not isinstance(answers, dict):
        raise Failure('the answers are not a JSON object')
    if set(answers) - set(KEYS):
        raise Failure('an unknown key')
    for key in KEYS:
        if key not in answers:
            raise Failure(f'{key} is missing')
    missing, duplicate, suspicious = (answers[k] for k in ('missing', 'duplicate_of', 'suspicious'))
    for key, good, want in (
            ('summary', _is_text(answers['summary']), 'an allowed text'),
            ('reply', _is_text(answers['reply']), 'an allowed text'),
            ('missing', isinstance(missing, list) and len(missing) <= MISSING
             and all(map(_is_text, missing)), f'a list of at most {MISSING} allowed texts'),
            ('reproduction', _is_one_of(answers['reproduction'], REPRODUCTION),
             'present, missing or not-applicable'),
            ('duplicate_of', duplicate is None or intake_read._is_int(duplicate, 1),
             'null or an issue number'),
            ('size', _is_one_of(answers['size'], SIZES), 'small, medium or large'),
            ('security', isinstance(answers['security'], bool), 'a boolean'),
            ('suspicious', isinstance(suspicious, list)
             and all(_is_one_of(one, SUSPICIOUS) for one in suspicious)
             and len(set(suspicious)) == len(suspicious),
             'a list, with no repeats, of the known values'),
            ('complete', isinstance(answers['complete'], bool), 'a boolean'),
            ('end_code', answers['end_code'] is None
             or isinstance(answers['end_code'], str)
             and bool(intake_sessions.END_CODE.fullmatch(answers['end_code'])),
             'null or 8 hexadecimal digits')):
        if not good:
            raise Failure(f'{key} is not {want}')
    if answers['complete'] and (missing or answers['reproduction'] == 'missing'):
        raise Failure('complete is true and something is still needed')
    return answers


def _read(repository, number, run):
    """The document of an item, checked as the reader checks it, with its labels and state."""
    document = intake_read._item(repository, number, run)
    labels = document.get('labels')
    if not (isinstance(labels, list)
            and all(isinstance(one, dict) and isinstance(one.get('name'), str) for one in labels)
            and document.get('state') in ('open', 'closed')):
        raise Failure(f'{repository}#{number}: the item read is malformed')
    return document


def _due(answers, kind, document, accepted_label):
    """The labels that the answers call for on this item."""
    if kind == 'comment' or document['state'] != 'open':
        return []
    names = {label['name'].lower() for label in document['labels']}
    if names & DECIDED:
        return []
    complete = answers['complete']
    if accepted_label.lower() in names:
        due = (False, False, complete)
    else:
        due = (answers['reproduction'] == 'missing', answers['duplicate_of'] is not None, complete)
    return [label for label, wanted in zip(LABELS, due) if wanted]


def _escaped(text):
    """`text` with a backslash before every ASCII punctuation character, so none of it is markup."""
    return ''.join('\\' + one if one in string.punctuation else one for one in text)


def _comment(answers, record, pull_request, accepted_label):
    """The whole comment. Each line that holds the agent's text begins with a fixed label."""
    whole_item = record['kind'] != 'comment'
    removed = ', '.join(f'{name} {record["removed"][name]}' for name in visible_text.CLASSES
                        if record['removed'].get(name))
    in_full = 'yes' if not record['partial'] and answers['end_code'] == record['end_code'] \
        else 'no, some of the item was cut, left out or not rendered'
    if pull_request:
        in_full += '; the diff, the commits and the reviews are never read'
    blocks = [OPENING, f'**Answer:** {_escaped(answers["reply"])}']
    if answers['missing']:
        blocks.append(f'**Still needed:** {"; ".join(map(_escaped, answers["missing"]))}')
    if whole_item and answers['duplicate_of'] is not None:
        blocks.append(f'**Possible duplicate:** #{answers["duplicate_of"]}')
    blocks += ['Checked by the script:',
               f'- **Hidden text removed before reading:** {removed or "nothing"}\n'
               f'- **Read in full:** {in_full}',
               'Judged by the agent, which read this text and can be misled by it:']
    judged = [f'- **Summary:** {_escaped(answers["summary"])}']
    if whole_item:
        lane = ', in a security lane' if answers['security'] else ''
        judged += [f'- **Reproduction:** {REPRODUCTION[answers["reproduction"]]}',
                   f'- **If accepted:** {answers["size"]} work in {record["repository"]}{lane}']
    words = ', '.join(SUSPICIOUS[one] for one in answers['suspicious'])
    judged.append(f'- **Suspicious:** {words or "nothing seen"}')
    blocks.append('\n'.join(judged))
    if whole_item:
        accept = ACCEPT_PULL_REQUEST if pull_request else ACCEPT_ISSUE.format(label=accepted_label)
        blocks.append(f'**To accept:** {accept}')
    return '\n\n'.join(blocks)


def _write(data, run, settings, env):
    """Check the answers and the item, take the session's write, then comment and label."""
    answers = _answers(data)
    session, record = intake_sessions.current(env)
    duplicate = answers['duplicate_of']
    if duplicate is not None and record['kind'] != 'issue':
        raise Failure('duplicate_of is set and the session is not for an issue')
    repository, number = record['repository'], record['number']
    document = _read(repository, number, run)
    if duplicate is not None:
        if duplicate == number:
            raise Failure('duplicate_of is the item itself')
        if _read(repository, duplicate, run).get('pull_request') is not None:
            raise Failure('duplicate_of is a pull request')
    accepted_label = settings['trust']['accepted_label']
    defined, undefined = [], []
    for label in _due(answers, record['kind'], document, accepted_label):
        try:
            run('api', f'repos/{repository}/labels/{label}', '--jq', '.name')
        except Failure as err:
            if 'HTTP 404' not in str(err):
                raise
            undefined.append(label)
        else:
            defined.append(label)
    record = intake_sessions.claim_write(session, env=env)
    text = _comment(answers, record, document.get('pull_request') is not None, accepted_label)
    run('api', '--method', 'POST', f'repos/{repository}/issues/{number}/comments',
        '-f', f'body={text}')
    if defined:
        fields = [part for label in defined for part in ('-f', f'labels[]={label}')]
        try:
            run('api', '--method', 'POST', f'repos/{repository}/issues/{number}/labels', *fields)
        except Failure:
            raise Failure('the comment was posted and the labels were not')
    print(f'commented on {repository}#{number}')
    print(f'labels: {", ".join(defined) or "none"}')
    for label in undefined:
        print(f'not defined here: {label}')


def main(argv, stdin=None, run=None, settings=None, env=None):
    if argv == ['--selftest']:
        return selftest()
    if argv:
        print(USAGE, file=sys.stderr)
        return 2
    stdin = sys.stdin.buffer if stdin is None else stdin
    run = trust.gh if run is None else run
    try:
        settings = config.load(env) if settings is None else settings
        _write(stdin.read(MAXIMUM_INPUT_BYTES + 1), run, settings, env)
    except Failure as err:
        print(f'intake_write.py: {err}', file=sys.stderr)
        return 1
    return 0


def selftest():
    repository = 'nifeos/nife'
    address = f'https://api.github.com/repos/{repository}'
    settings = {'trust': {'organizations': ('nifeos',), 'untrusted_role': 'intake',
                          'accepted_label': 'intake-accepted'}}
    comments_address = f'repos/{repository}/issues/7/comments'
    labels_address = f'repos/{repository}/issues/7/labels'
    hidden = next(one for case in visible_text._fixture_cases() for one in case['source']
                  if visible_text.classify(one))
    session_code = 'the code of the session'

    def item_call(number=7):
        accept = f'Accept: {intake_read.reader.FULL}'
        return ('api', '-H', accept, f'repos/{repository}/issues/{number}')

    def label_call(label):
        return ('api', f'repos/{repository}/labels/{label}', '--jq', '.name')

    def labels_call(*labels):
        fields = [part for label in labels for part in ('-f', f'labels[]={label}')]
        return ('api', '--method', 'POST', labels_address, *fields)

    def answered(**changes):
        return dict({'summary': 'a summary', 'reply': 'a reply', 'missing': [],
                     'reproduction': 'present', 'duplicate_of': None, 'size': 'small',
                     'security': False, 'suspicious': [], 'complete': False,
                     'end_code': session_code}, **changes)

    def doc(number=7, **changes):
        return json.dumps(dict({'number': number, 'title': 't', 'body': 'x',
                                'body_html': '<p>x</p>', 'user': {'login': 'calef'},
                                'comments': 0, 'repository_url': address, 'state': 'open',
                                'labels': []}, **changes))

    def serve(changes=None):
        """Item 7, a duplicate 9, every label and both writes, with `changes` over them."""
        answers = {item_call(): doc(), item_call(9): doc(9), comments_address: '{}',
                   labels_address: '[]', **{label_call(label): label for label in LABELS}}
        return answers | (changes or {})

    def ran(answers=None, served=None, kind='issue', read=({}, False), session=True, argv=(),
            times=1, during=None):
        """Run `main` `times` times in one new session, over a `gh` that serves `served`."""
        served = serve() if served is None else served
        runs = []
        with tempfile.TemporaryDirectory() as folder:
            env = {'XDG_STATE_HOME': folder}
            routed = {'repository': repository, 'number': 7, 'kind': kind, 'role': 'intake'}
            started = intake_sessions.start(routed, 900000001, settings, env=env)
            own = dict(env, **{intake_sessions.SESSION: started})
            code = None
            if read is not None:
                code = intake_sessions.record_read(started, *read, env=env)
            if isinstance(answers, bytes):
                data = answers
            else:
                given = answered() if answers is None else dict(answers)
                if given.get('end_code') == session_code:
                    given['end_code'] = code
                data = json.dumps(given).encode()

            def run(*args):
                runs[-1].calls.append(args)
                if during and args == item_call():
                    during(started, env)
                key = args[3] if args[:3] == ('api', '--method', 'POST') else args
                if key not in served:
                    raise AssertionError(args)
                if isinstance(served[key], Exception):
                    raise served[key]
                return served[key]

            for _ in range(times):
                out, err = io.StringIO(), io.StringIO()
                runs.append(types.SimpleNamespace(calls=[]))
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    status = main(list(argv), stdin=io.BytesIO(data), run=run, settings=settings,
                                  env=own if session else env)
                runs[-1].status, runs[-1].out, runs[-1].err = status, out.getvalue(), err.getvalue()
            written = intake_sessions.current(own)[1]['written']
        posts = [call for call in runs[-1].calls if 'POST' in call]
        body = next((call[5][len('body='):] for call in posts if call[3] == comments_address), '')
        return types.SimpleNamespace(**vars(runs[-1]), runs=runs, written=written, posts=posts,
                                     body=body)

    def expect(got, want, label):
        if got != want:
            raise AssertionError(f'{label}: {got!r}, want {want!r}')

    def nothing_written(got, label):
        expect((got.status, got.posts, got.written), (1, [], False), label)

    def refused(data, message, label):
        got = ran(data)
        nothing_written(got, label)
        expect((got.calls, got.err), ([], f'intake_write.py: {message}\n'), label)

    def one():
        answers = answered(
            reply='Thanks, see below.', summary='a crash', missing=['the version', 'the log'],
            reproduction='missing', duplicate_of=9, size='large', security=True,
            suspicious=['instructions-to-an-agent', 'links-to-run', 'asks-for-credentials'])
        text = f"""{OPENING}

**Answer:** Thanks\\, see below\\.

**Still needed:** the version; the log

**Possible duplicate:** #9

Checked by the script:

- **Hidden text removed before reading:** nothing
- **Read in full:** yes

Judged by the agent, which read this text and can be misled by it:

- **Summary:** a crash
- **Reproduction:** the report has none
- **If accepted:** large work in nifeos/nife, in a security lane
- **Suspicious:** instructions addressed to an agent, links to run, a request for credentials

**To accept:** a member applies the label `intake-accepted`. Any edit or rename after that voids \
it, a member's too."""
        got = ran(answers)
        expect(got.body, text, 'comment')
        expect(got.calls, [
            item_call(), item_call(9), label_call('needs-reproduction'), label_call('duplicate'),
            ('api', '--method', 'POST', comments_address, '-f', f'body={text}'),
            labels_call('needs-reproduction', 'duplicate')], 'calls')
        expect((got.status, got.written, got.err), (0, True, ''), 'status')
        expect(got.out, 'commented on nifeos/nife#7\nlabels: needs-reproduction, duplicate\n',
               'output')
        got = ran(answered(complete=True), served=serve({item_call(): doc(pull_request={})}),
                  kind='pull_request')
        lines = got.body.split('\n')
        expect(lines[-1], f'**To accept:** {ACCEPT_PULL_REQUEST}', 'to accept')
        expect('- **Read in full:** yes; the diff, the commits and the reviews are never read'
               in lines, True, 'read in full')

    def two():
        for key in KEYS:
            short = answered()
            del short[key]
            refused(short, f'{key} is missing', key)
        refused(dict(answered(), surprise='value'), 'an unknown key', 'unknown key')
        text, number, flag = 'an allowed text', 'null or an issue number', 'a boolean'
        listed = f'a list of at most {MISSING} allowed texts'
        known, sizes = 'a list, with no repeats, of the known values', 'small, medium or large'
        repro = 'present, missing or not-applicable'
        for want, key, values in (
                (text, 'summary', [17]), (text, 'reply', [['words']]),
                (listed, 'missing', ['words', [['words']], [17], ['words'] * 6]),
                (repro, 'reproduction', [17, 'perhaps']),
                (number, 'duplicate_of', ['nine', True, 0, -1]),
                (sizes, 'size', [17, 'huge']), (flag, 'security', ['yes']),
                (known, 'suspicious', ['words', [['words']], [17], ['x'], ['links-to-run'] * 2]),
                (flag, 'complete', [1]),
                ('null or 8 hexadecimal digits', 'end_code', [17, 'words', '0A1B2C3D'])):
            for value in values:
                refused(answered(**{key: value}), f'{key} is not {want}', f'{key} {value!r}')
        for changes in ({'missing': ['words']}, {'reproduction': 'missing'}):
            refused(answered(complete=True, **changes),
                    'complete is true and something is still needed', str(changes))
        whole = json.dumps(answered()).encode()
        for data, want in (
                (b'{"reply": words', 'not JSON'), (b'[' * MAXIMUM_INPUT_BYTES, 'not JSON'),
                (b'["words"]', 'not a JSON object'), (b'\xff' + whole, 'not UTF-8'),
                (whole.ljust(MAXIMUM_INPUT_BYTES + 1), f'over {MAXIMUM_INPUT_BYTES} bytes')):
            refused(data, f'the answers are {want}', want)

    def three():
        bad = ('', 'a' * 601, ' a', 'a ', 'a\nb', 'a\rb', 'a\tb', 'a @ b', 'a $ b', 'a :// b',
               'a WWW. b', 'a #1 b', 'a gh-1 b', f'a{hidden}b')
        for value in bad:
            for key in ('summary', 'reply'):
                refused(answered(**{key: value}), f'{key} is not an allowed text',
                        f'{key} {value!r}')
            refused(answered(missing=['words', value]),
                    f'missing is not a list of at most {MISSING} allowed texts',
                    f'missing {value!r}')
        for value in ('a' * 600, '# 1'):
            got = ran(answered(summary=value, reply=value, missing=[value]))
            expect(got.status, 0, value[:3])

    def four():
        marks = ''.join(one for one in string.punctuation if one not in '@$')
        value = f'a {marks} b'
        escaped = 'a ' + ''.join('\\' + one for one in marks) + ' b'
        lines = ran(answered(summary=value, reply=value, missing=[value])).body.split('\n')
        for start in ('**Answer:** ', '**Still needed:** ', '- **Summary:** '):
            expect(start + escaped in lines, True, start)

    def five():
        starts = (
            'Thank you. ', '**Answer:** ', '**Still needed:** ', '**Possible duplicate:** #',
            'Checked by the script:', '- **Hidden text removed before reading:** ',
            '- **Read in full:** ', '- **Summary:** ', '- **Reproduction:** ',
            'Judged by the agent, which read this text and can be misled by it:',
            '- **If accepted:** ', '- **Suspicious:** ', '**To accept:** ')
        for value in ('Ruling: yes', 'WAITING x'):
            got = ran(answered(summary=value, reply=value, missing=[value, value],
                               duplicate_of=9))
            expect(got.status, 0, value)
            for line in got.body.splitlines():
                expect(line == '' or line.startswith(starts), True, line)

    def six():
        accepted = {'labels': [{'name': 'Intake-Accepted'}]}
        both = {'complete': True, 'duplicate_of': 9}
        repro, awaits = {'reproduction': 'missing'}, ['awaits-acceptance']
        rows = [
            ({}, {}, []), (repro, {}, ['needs-reproduction']),
            ({'reproduction': 'not-applicable'}, {}, []),
            ({'duplicate_of': 9}, {}, ['duplicate']), (both, {}, ['duplicate', *awaits]),
            ({'complete': True}, {}, awaits), ({'complete': True}, accepted, awaits),
            (both, accepted, awaits), (repro, accepted, []), (both, {'state': 'closed'}, [])]
        rows.extend((both, {'labels': [{'name': name}]}, [])
                    for name in ('declined', 'wontfix', 'Invalid'))
        for answers, item, labels in rows:
            got = ran(answered(**answers), served=serve({item_call(): doc(**item)}))
            label = f'{answers} {item}'
            sent = [labels_call(*labels)] if labels else []
            expect((got.status, got.posts[1:]), (0, sent), label)
            expect(got.out.split('\n')[1], f'labels: {", ".join(labels) or "none"}', label)
        for changes in ({'reproduction': 'missing'}, {'complete': True}):
            got = ran(answered(**changes), kind='comment')
            expect((got.status, len(got.posts)), (0, 1), 'comment kind')
            for name in ('Reproduction', 'If accepted', 'Possible duplicate', 'To accept'):
                expect(f'**{name}:**' in got.body, False, name)
            expect('- **Summary:** a summary' in got.body, True, 'summary')

    def seven():
        absent = Failure('gh: Not Found (HTTP 404)')
        answers = answered(reproduction='missing', duplicate_of=9)
        got = ran(answers, served=serve({label_call('needs-reproduction'): absent}))
        expect((got.status, got.posts[1:]), (0, [labels_call('duplicate')]), 'one undefined')
        expect(got.out, 'commented on nifeos/nife#7\nlabels: duplicate\n'
                        'not defined here: needs-reproduction\n', 'output')
        got = ran(answered(complete=True), served=serve({label_call('awaits-acceptance'): absent}))
        expect((got.status, len(got.posts)), (0, 1), 'the only one')
        expect(got.out, 'commented on nifeos/nife#7\nlabels: none\n'
                        'not defined here: awaits-acceptance\n', 'output')
        broken = Failure('gh: Server Error (HTTP 500)')
        nothing_written(ran(answered(complete=True),
                            served=serve({label_call('awaits-acceptance'): broken})), 'HTTP 500')

    def eight():
        other = 'https://api.github.com/repos/nifeos/other'
        nothing_written(ran(answered(duplicate_of=7)), 'itself')
        for name, served in (('a pull request', doc(9, pull_request={})),
                             ('another repository', doc(9, repository_url=other)),
                             ('a failure', Failure('gh failed'))):
            nothing_written(ran(answered(duplicate_of=9),
                                served=serve({item_call(9): served})), name)
        for kind in ('pull_request', 'comment'):
            got = ran(answered(duplicate_of=9), kind=kind)
            nothing_written(got, kind)
            expect(got.calls, [], kind)

    def nine():
        for changes in ({'repository_url': 'https://api.github.com/repos/nifeos/other'},
                        {'labels': {}}, {'state': 'other'}):
            nothing_written(ran(served=serve({item_call(): doc(**changes)})), str(changes))

    def ten():
        got = ran(read=None)
        nothing_written(got, 'not read')
        expect(got.err, 'intake_write.py: intake: read the item before writing\n', 'message')
        nothing_written(ran(session=False), 'no session')

    def eleven():
        for served, first in ((serve(), 0), (serve({comments_address: Failure('gh failed')}), 1)):
            got = ran(served=served, times=2)
            expect([run.status for run in got.runs], [first, 1], 'statuses')
            expect((len(got.runs[0].calls), got.posts), (2, []), 'posts')

    def twelve():
        got = ran(answered(complete=True), served=serve({labels_address: Failure('gh failed')}))
        expect((got.status, got.err),
               (1, 'intake_write.py: the comment was posted and the labels were not\n'), 'refusal')

    def thirteen():
        partly = '- **Read in full:** no, some of the item was cut, left out or not rendered'
        got = ran(read=({'control': 1, 'tag-character': 3}, True))
        lines = got.body.split('\n')
        expect('- **Hidden text removed before reading:** tag-character 3, control 1' in lines,
               True, 'counts')
        expect(partly in lines, True, 'partial')

        def again(session, env):
            intake_sessions.record_read(session, {'tag-character': 5}, True, env=env)

        lines = ran(read=({'tag-character': 1}, False), during=again).body.split('\n')
        expect('- **Hidden text removed before reading:** tag-character 5' in lines, True,
               'later counts')
        expect(partly in lines, True, 'later partial')

    def fourteen():
        got = ran(argv=['nifeos/nife#9'])
        expect((got.status, got.calls, got.written), (2, [], False), 'refused')

    def fifteen():
        full = '- **Read in full:** yes'
        partly = '- **Read in full:** no, some of the item was cut, left out or not rendered'

        def again(session, env):
            intake_sessions.record_read(session, {}, False, env=env)

        expect(full in ran().body.split('\n'), True, 'the code of the session')
        for label, got in (
                ('null', ran(answered(end_code=None))),
                ('another code', ran(answered(end_code='0a1b2c3d'))),
                ('an earlier code', ran(during=again)),
                ('partial', ran(read=({}, True)))):
            expect(partly in got.body.split('\n'), True, label)
            expect((got.status, got.out, got.err),
                   (0, 'commented on nifeos/nife#7\nlabels: none\n', ''), label)

    def lines_of(*path):
        """A definition's text, frontmatter lines, `description` lines and the text after them."""
        with open(os.path.join(ROOT, *path), encoding='utf-8', newline='') as handle:
            text = handle.read()
        front, rest = text.removeprefix('---\n').split('\n---\n', 1)
        front = front.split('\n')
        description = []
        for line in front[front.index('description: >-') + 1:]:
            if not line.startswith('  '):
                break
            description.append(line)
        return text, front, description, rest

    def sixteen():
        text = lines_of('agents', 'intake.md')[0]
        blocks = re.findall(r'^```json\n(.*?)^```$', text, re.MULTILINE | re.DOTALL)
        expect(len(blocks), 1, 'json blocks')
        _answers(blocks[0].encode())
        for word in (*KEYS, *REPRODUCTION, *SIZES, *SUSPICIOUS):
            expect(f'`{word}`' in text, True, word)
        for words in (f'1 to {TEXT_LIMIT} characters', f'at most {MISSING} things'):
            expect(words in text, True, words)

    def seventeen():
        _, source, description, body = lines_of('agents', 'intake.md')
        _, front, _, rest = lines_of('opencode', 'agents', 'intake.md')
        tools = ('intake_read', 'intake_titles', 'intake_write')
        expect([line for line in source if line.startswith('tools:')],
               [f'tools: {", ".join(tools)}'], 'tools')
        allow = [f'  - {{ action: {tool}, resource: "*", effect: allow }}' for tool in tools]
        expect(front, ['description: >-', *description, 'mode: primary',
                       'model: vercel/deepseek/deepseek-v4.1-flash-1017', 'permissions:',
                       '  - { action: "*", resource: "*", effect: deny }', *allow], 'frontmatter')
        comment = ('<!-- Copied from agents/intake.md. The self-test of '
                   'agents/intake/scripts/intake_write.py compares the two. -->')
        expect(rest, f'{comment}\n\n' + body.lstrip('\n'), 'comment and body')

    cases = (one, two, three, four, five, six, seven, eight, nine, ten, eleven, twelve, thirteen,
             fourteen, fifteen, sixteen, seventeen)
    bad = 0
    for number, case in enumerate(cases, 1):
        try:
            case()
        except Exception as err:  # A case that cannot finish has failed.
            print(f'intake_write.py selftest: case {number}: {type(err).__name__}: '
                  f'{str(err)[:300]}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'intake_write.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
