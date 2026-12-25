#!/usr/bin/env python3
"""The proof that an ordinary issue may get a Claude Opus senior, and the rule that says when a host
has room for one.

    script/standard_senior.py --selftest

NOTHING CALLS IT until part 2 of nifeos/agent_workflow#556. No setting turns it on and no start
behaves differently. The caller passes the modules that a function reads; it loads none by itself
outside its selftest.

THE PROOF OF AN ISSUE. `issue_refusal` returns `(reason, issue)`: why no Opus senior starts on the
issue, or None with the issue as `triage.issues` gives it. The first rule that holds decides:

1. the issue is not an open issue of its repository;
2. `issue_opencode_refusal` of `script/security_senior.py` gives a line for its labels and body:
   `it shows security work`. The author is passed as trusted whoever it is, since here the words can
   only withhold the costlier model;
3. it is not ready: it is not triaged, is held, or is claimed;
4. what `work_refusal` of `script/security_senior.py` gives.

It catches nothing: the caller turns an exception into a refusal. No reason holds text of the issue.

THE ROOM. `room_refusal` returns why the host has no room for a standard Opus senior, or None. Its
`states` are only those of sessions of a lane role, which the caller filters. Nothing shows how much
of the week is used, so the rule is conservative, and a reading that is missing means no start. The
first rule that holds decides:

1. no end time is set;
2. the end time has passed;
3. the review queue was not read, or a review waits in it, a review that failed included;
4. the session states were not read;
5. a standard Opus senior already runs;
6. a Claude senior failed in the last `REST_HOURS` hours, with a launcher error or exit 1. The usage
   limit looks like that, and other failures that look the same withhold a start too;
7. `START_LIMIT` standard Opus seniors started in the last `START_HOURS` hours.

The place that stays free for a security lane is not here: the launcher's slots decide it.

WHAT IT DOES NOT SEE. Use by reviewers, by a person's own sessions and by other hosts, and a review
that was refused and is in no queue. A week that is nearly used and has refused nothing yet looks
like a fresh one. The worst case is `START_LIMIT` first seniors, and the reviews of their lanes,
in a day. Nothing reads a usage event yet; that is not to say that none can be read.

Name: provisional, minted 2026-12-25 (UTC) in nifeos/agent_workflow#556, for the module, its
functions `issue_refusal` and `room_refusal` and its constants `START_LIMIT`, `START_HOURS`,
`REST_HOURS` and `STANDARD`.
"""

import datetime
import importlib.machinery
import importlib.util
import os
import re
import sys
import types

START_LIMIT = 4
START_HOURS = 24
REST_HOURS = 24
# The value of `lane_class` in the session state of a standard Opus senior.
STANDARD = 'standard'
USAGE = 'usage: script/standard_senior.py --selftest'
TIME_FORM = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z')


def issue_refusal(repository, number, triage, deps, trust, settings, lists, classes, fallback,
                  security, run):
    """`(reason, issue)`: why no Opus senior starts on issue `number` of `repository`, or None with
    the issue. `classes` is the `senior_model` module, `fallback` `sonnet_fallback` and `security`
    `security_senior`; the other arguments are as `issue_refusal` of that last one takes them."""
    issue = next((one for one in triage.issues(repository) if one['number'] == number), None)
    if issue is None:
        return 'it is not an open issue', None
    item = {'body': issue['body'], 'labels': [label['name'] for label in issue['labels']]}
    if security.issue_opencode_refusal(repository, number, item, True, classes, fallback):
        return 'it shows security work', None
    if not triage.ready([issue], settings['labels']):
        return 'it is not ready: it is not triaged, is held, or is claimed', None
    reason = security.work_refusal(repository, number, deps, trust, settings, lists, run)
    if reason is not None:
        return reason, None
    return None, issue


def recent(value, clock, hours):
    """Whether the time `value` of a state is under `hours` old, in the future or unreadable."""
    if not isinstance(value, str) or not TIME_FORM.fullmatch(value):
        return True
    try:
        then = datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        return True
    return clock - then.replace(tzinfo=datetime.timezone.utc) < datetime.timedelta(hours=hours)


def room_refusal(until, clock, reviews, states, models, running):
    """Why no standard Opus senior starts on this host now, or None. `until` is the aware end time
    or None, `clock` the aware time now, `reviews` the number of reviews that wait or None when it
    was not read, `states` a list of `(session, state)` of sessions of a lane role, with None for a
    state that cannot be read, or None when they were not read, `models` the models of Claude
    seniors and `running(session)` says whether a launcher runs."""
    if until is None:
        return 'no end time is set'
    if clock >= until:
        return 'the end time has passed'
    if reviews is None:
        return 'the review queue was not read'
    if reviews > 0:
        return 'a review waits'
    if states is None or any(state is None for _session, state in states):
        return 'the session states were not read'
    if any(state.get('lane_class') == STANDARD and running(session) for session, state in states):
        return 'a standard Opus senior already runs'
    for _session, state in states:
        code = state.get('exit')
        # `True` equals 1 and is not an exit code
        failed = type(code) in (str, int) and code in ('launcher error', 1)
        if failed and state.get('model') in models \
                and recent(state.get('ended'), clock, REST_HOURS):
            return f'a Claude senior failed in the last {REST_HOURS} hours'
    started = sum(1 for _session, state in states if state.get('lane_class') == STANDARD
                  and recent(state.get('started'), clock, START_HOURS))
    if started >= START_LIMIT:
        return f'{START_LIMIT} standard Opus seniors started in the last {START_HOURS} hours'
    return None


def load(name):
    """The script `name` beside this one as a module, without a `__pycache__` in the checkout."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        loader = importlib.machinery.SourceFileLoader(name.removesuffix('.py'), path)
        module = importlib.util.module_from_spec(
            importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def selftest():
    security, fallback, classes = (load(name) for name in (
        'security_senior.py', 'sonnet_fallback.py', 'senior_model'))
    failures = []
    count = [0]

    def check(label, got, want):
        count[0] += 1
        if got != want:
            failures.append(label)
            print(f'standard_senior selftest: {label}: got {got}, want {want}', file=sys.stderr)

    def issue(labels=('triaged',), body='', author='m'):
        return {'number': 1, 'body': body, 'author': {'login': author},
                'labels': [{'name': name} for name in labels]}

    def proved(one, verdict='trusted', found=(), edges=(), withheld=(), fails=False):
        def refusals(_repository, _number, _run):
            if fails:
                raise OSError('gh: no')
            return list(found)

        triage = types.SimpleNamespace(
            issues=lambda _repository: [] if one is None else [one],
            ready=lambda items, labels: [
                item for item in items
                if not {label['name'] for label in item['labels']} & set(labels['holds'])])
        deps = types.SimpleNamespace(
            refusals=refusals,
            edges_and_withheld=lambda *_args: (list(edges), list(withheld)))
        trust = types.SimpleNamespace(
            TRUSTED='trusted', ACCEPTED='accepted', ReadBudget=lambda _lists: None,
            item=lambda _repository, _number, run: {},
            acceptance=lambda _repository, _item, _lists, run:
                types.SimpleNamespace(reason=verdict))
        return issue_refusal('o/r', 1, triage, deps, trust, {'labels': {'holds': ['blocked']}},
                             None, classes, fallback, security, None)

    sound = issue()
    shows = ('it shows security work', None)
    not_ready = ('it is not ready: it is not triaged, is held, or is claimed', None)
    check('a sound issue', proved(sound), (None, sound))
    check('an accepted issue', proved(sound, verdict='accepted'), (None, sound))
    check('rule 1 no open issue', proved(None), ('it is not an open issue', None))
    check('rule 2 the label', proved(issue(labels=['triaged', 'security'])), shows)
    check('rule 2 a body line', proved(issue(body='Security: yes\n')), shows)
    check('rule 2 the line in bold', proved(issue(body='**Security:** yes\n')), shows)
    check('rule 2 by an untrusted author',
          proved(issue(body='Security: yes\n', author='x'), verdict='unaccepted'), shows)
    no = issue(body='Security: no\n')
    check('rule 2 a body with Security: no passes', proved(no), (None, no))
    check('rule 2 comes before rule 3',
          proved(issue(labels=['security', 'blocked'])), shows)
    check('rule 3 not ready', proved(issue(labels=['triaged', 'blocked'])), not_ready)
    check('rule 4 not accepted', proved(sound, verdict='unaccepted'),
          ('its author is not trusted and nobody has accepted it', None))
    check('rule 4 test 4', proved(sound, found=['o/r#9 OPEN']),
          ('test 4 refuses it: o/r#9 OPEN', None))
    check('rule 4 blocked', proved(sound, edges=[('o/r#2', 'O/r#1')]),
          ('another issue blocks it', None))
    check('rule 4 withheld', proved(sound, withheld=['o/r#1']),
          ('its Dependencies field was not read', None))
    try:
        got = proved(sound, fails=True)
    except OSError:
        got = 'raised'
    check('an exception is raised', got, 'raised')

    clock = datetime.datetime(2026, 12, 26, 12, tzinfo=datetime.timezone.utc)
    later = clock + datetime.timedelta(days=1)

    def ago(hours=0, minutes=0):
        then = clock - datetime.timedelta(hours=hours, minutes=minutes)
        return then.strftime('%Y-%m-%dT%H:%M:%SZ')

    def state(model='opus', lane_class=None, started=ago(1), ended=ago(minutes=5), code=0):
        one = {'model': model, 'started': started, 'ended': ended, 'exit': code}
        return one if lane_class is None else dict(one, lane_class=lane_class)

    def room(*states, until=later, reviews=0, live=()):
        listed = [(f's{n}', one) for n, one in enumerate(states)]
        return room_refusal(until, clock, reviews, listed, ('opus',), lambda s: s in live)

    check('room all clear', room(state()), None)
    check('rule 1 no end time', room(until=None), 'no end time is set')
    passed = 'the end time has passed'
    check('rule 2 the end time is past', room(until=clock - datetime.timedelta(hours=1)), passed)
    check('rule 2 the end time is now', room(until=clock), passed)
    check('rule 2 one second ahead', room(until=clock + datetime.timedelta(seconds=1)), None)
    check('rule 3 reviews not read', room(reviews=None), 'the review queue was not read')
    check('rule 3 no review', room(reviews=0), None)
    check('rule 3 a review', room(reviews=1), 'a review waits')
    unread = 'the session states were not read'
    check('rule 4 states not read',
          room_refusal(later, clock, 0, None, ('opus',), lambda _session: False), unread)
    check('rule 4 no states', room(), None)
    check('rule 4 a state not read', room(state(), None), unread)
    runs = 'a standard Opus senior already runs'
    standard = state(lane_class=STANDARD)
    check('rule 5 a standard senior runs', room(standard, live=['s0']), runs)
    check('rule 5 a standard senior ended', room(standard), None)
    check('rule 5 a security Opus senior runs',
          room(state(ended=None, code=None), live=['s0']), None)
    failed = 'a Claude senior failed in the last 24 hours'
    error = 'launcher error'
    check('rule 6 launcher error at 23:59',
          room(state(code=error, ended=ago(23, 59))), failed)
    check('rule 6 launcher error at 24 hours', room(state(code=error, ended=ago(24))), None)
    check('rule 6 in the future', room(state(code=error, ended=ago(-1))), failed)
    check('rule 6 an unreadable time', room(state(code=error, ended='yesterday')), failed)
    check('rule 6 not a Claude senior', room(state(model='flash', code=error)), None)
    check('rule 6 exit 1', room(state(code=1)), failed)
    check('rule 6 exit 0', room(state(code=0)), None)
    four = '4 standard Opus seniors started in the last 24 hours'
    check('rule 7 3 starts', room(*[standard] * 3), None)
    check('rule 7 4 starts', room(*[standard] * 4), four)
    check('rule 7 one is 24 hours old',
          room(*[standard] * 3, state(lane_class=STANDARD, started=ago(24))), None)
    check('rule 7 one has an unreadable time',
          room(*[standard] * 3, state(lane_class=STANDARD, started=None)), four)
    check('rule 7 4 Opus starts with no lane_class', room(*[state()] * 4), None)

    if failures:
        return 1
    print(f'standard_senior selftest: {count[0]} cases pass')
    return 0


def main(argv):
    if argv[1:] == ['--selftest']:
        return selftest()
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
