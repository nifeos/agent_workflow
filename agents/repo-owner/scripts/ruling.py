#!/usr/bin/env python3
"""Find trusted Ruling: lines on items labelled needs-architect, and print the ruling to record.

    ruling.py pending <owner>/<repo>
    ruling.py apply <owner>/<repo>#<N> [--dry-run]
    ruling.py --selftest

`needs-architect` means a decision is ready to rule. The configured decision-maker reads
`label:needs-architect org:nifeos org:partsfoundry`, picks items in their own order, and replies on
the item with a line that starts `Ruling:`. This script finds that reply and removes the label;
the owner records the ruling where the repository keeps decisions.

`pending` reads the open issues and pull requests of one repository that carry the label, in
ascending item number, and prints one line, `<owner>/<repo>#<N> <ruling text>`, for each item whose
newest trusted `Ruling:` line is newer than its newest `needs-architect` label event. It changes
nothing.

`apply` acts on one item. It prints `<owner>/<repo>#<N> unchanged: no needs-architect` and returns
0 when the item does not carry the label; it prints `<owner>/<repo>#<N> unchanged: no trusted
ruling` and returns 0 when no trusted ruling is newer than the newest label event; otherwise it
removes the label and prints the ruling to record. With `--dry-run` it prints what it would do and
changes nothing.

Both commands read the item and its comments under the trust gate in `trust.py`: a `Ruling:` line
from an untrusted author is ignored and changes nothing, and no untrusted text is printed or
returned. Membership is read once per run. A comment whose body starts with `Ask:` never rules: the
ask comment is the question, and a ruling quoted inside it is not an answer to it.

Exit 0 on success, 1 when GitHub or the configuration fails, 2 on bad usage.

BUGS. `pending` reads the first 100 open items carrying the label; past that limit, rulings are
missed. Until agents act under their own App tokens (#158), an agent's comment and the
decision-maker's look the same; a line starting `Ruling:` in any member's comment after the label
counts.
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
import trust  # noqa: E402

LABEL = 'needs-architect'
RULING = re.compile(r'^Ruling:[ \t]*(.+?)[ \t]*$', re.M)
REPOSITORY = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')
TARGET = re.compile(REPOSITORY.pattern + r'#[1-9][0-9]*')
USAGE = __doc__.split('\n\n')[1]


def gh(*args):
    run = subprocess.run(['gh', *args], capture_output=True, text=True)
    if run.returncode != 0:
        raise config.Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def pages(path):
    """Every item of a paginated GitHub array endpoint, with its pages flattened."""
    out = gh('api', '--paginate', '--slurp', path)
    try:
        found = json.loads(out or '[]')
    except ValueError:
        raise config.Failure(f'{path}: the answer is not JSON')
    if not isinstance(found, list):
        raise config.Failure(f'{path}: the answer is not a list of pages')
    items = []
    for page in found:
        if not isinstance(page, list):
            raise config.Failure(f'{path}: a page is not a list')
        items.extend(page)
    return items


def find_ruling(comments, trusted, since):
    """The newest trusted ruling as `(comment id, text)`, or None.

    A comment counts only when its author is a trusted human member and its `created_at` is
    strictly after `since`, or always when `since` is None. Its first `Ruling:` line with text
    after the colon is the ruling, stripped, so a line of whitespace or a carriage return is not
    one. A comment whose body starts with `Ask:` never rules, and an untrusted comment is never
    read."""
    found = None
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        if not trust.human_member(comment.get('user') or {}, trusted):
            continue
        body = comment.get('body')
        if not isinstance(body, str) or body.startswith('Ask:'):
            continue
        created = comment.get('created_at')
        if since is not None and not (isinstance(created, str) and created > since):
            continue
        for match in RULING.finditer(body):
            text = match.group(1).strip()
            if text:
                found = (comment.get('id'), text)
                break
    return found


def latest_label_since(events):
    """The `created_at` of the newest label event for the architect hold, or None."""
    newest = None
    for event in events:
        if not isinstance(event, dict) or event.get('event') != 'labeled':
            continue
        label = event.get('label')
        if not isinstance(label, dict) or label.get('name') != LABEL:
            continue
        created = event.get('created_at')
        if not isinstance(created, str):
            continue
        if newest is None or created > newest:
            newest = created
    return newest


def item_labels(repo, number):
    """The label names on one item, read in one call."""
    out = gh('api', f'repos/{repo}/issues/{number}')
    try:
        item = json.loads(out or '{}')
    except ValueError:
        raise config.Failure(f'{repo}#{number}: the item is not JSON')
    labels = item.get('labels') if isinstance(item, dict) else None
    if not isinstance(labels, list):
        raise config.Failure(f'{repo}#{number}: the item has no label list')
    return {label['name'] for label in labels
            if isinstance(label, dict) and isinstance(label.get('name'), str)}


def pending(repo, settings):
    """Print the trusted ruling of each labelled item, and change nothing."""
    trusted = trust.load_trust(settings, run=gh)
    out = gh('api', f'repos/{repo}/issues?state=open&labels={LABEL}&per_page=100')
    try:
        listed = json.loads(out or '[]')
    except ValueError:
        raise config.Failure(f'{repo}: the item list is not JSON')
    if not isinstance(listed, list):
        raise config.Failure(f'{repo}: the item list is not a list')
    numbers = set()
    for item in listed:
        number = item.get('number') if isinstance(item, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: an item in the list has no number')
        numbers.add(number)
    for number in sorted(numbers):
        events = pages(f'repos/{repo}/issues/{number}/events?per_page=100')
        comments = pages(f'repos/{repo}/issues/{number}/comments?per_page=100')
        found = find_ruling(comments, trusted, latest_label_since(events))
        if found is not None:
            print(f'{repo}#{number} {found[1]}')
    return 0


def apply(target, settings, dry_run):
    """Remove the architect hold from one item with a trusted ruling, and print the ruling."""
    repo, _, number_text = target.partition('#')
    number = int(number_text)
    reference = f'{repo}#{number}'
    trusted = trust.load_trust(settings, run=gh)
    if LABEL not in item_labels(repo, number):
        print(f'{reference} unchanged: no needs-architect')
        return 0
    events = pages(f'repos/{repo}/issues/{number}/events?per_page=100')
    comments = pages(f'repos/{repo}/issues/{number}/comments?per_page=100')
    found = find_ruling(comments, trusted, latest_label_since(events))
    if found is None:
        print(f'{reference} unchanged: no trusted ruling')
        return 0
    if dry_run:
        print(f'{reference} would remove needs-architect')
        print(f'{reference} would record ruling: {found[1]}')
        return 0
    gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}')
    print(f'{reference} removed needs-architect')
    print(f'{reference} record ruling: {found[1]}')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    dry_run = '--dry-run' in argv
    words = [word for word in argv if word != '--dry-run']
    if len(words) == 2 and words[0] == 'pending' and REPOSITORY.fullmatch(words[1]):
        try:
            return pending(words[1], config.load())
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    if len(words) == 2 and words[0] == 'apply' and TARGET.fullmatch(words[1]):
        try:
            return apply(words[1], config.load(), dry_run)
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    print(USAGE, file=sys.stderr)
    return 2


def selftest():
    member = {'login': 'member', 'type': 'User'}
    stranger = {'login': 'stranger', 'type': 'User'}
    bot = {'login': 'github-actions[bot]', 'type': 'Bot'}

    def event(name, at, label=None):
        found = {'event': name, 'created_at': at}
        if label is not None:
            found['label'] = {'name': label}
        return found

    def comment(comment_id, at, body, user=member):
        return {'id': comment_id, 'created_at': at, 'body': body, 'user': user}

    events = {
        7: [event('labeled', '2027-01-01T00:00:00Z', LABEL),
            event('labeled', '2027-01-01T04:00:00Z', 'triaged')],
        31: [event('labeled', '2027-01-01T00:00:00Z', LABEL)],
        9: [event('labeled', '2027-01-05T00:00:00Z', LABEL)],
        10: [event('labeled', '2027-01-05T00:00:00Z', LABEL)],
        8: [],
    }
    pages_by_item = {
        7: [[comment(101, '2027-01-01T01:00:00Z', 'Ruling: Use option B.')],
            [comment(102, '2027-01-01T02:00:00Z', 'Ruling: Use option C.', stranger),
             comment(105, '2027-01-01T03:00:00Z', 'Ruling: Use option D.', bot)]],
        31: [[comment(103, '2027-01-02T00:00:00Z', 'Ruling: Do not apply this.', stranger)]],
        9: [[comment(106, '2027-01-04T00:00:00Z', 'Ruling: Old answer.')]],
        10: [[comment(107, '2027-01-05T01:00:00Z',
                      'Ask: which option?\n\nRuling: Quoted answer.')]],
        8: [[comment(104, '2027-01-01T01:00:00Z', 'Ruling: Ignored.')]],
    }
    carried = {7: [LABEL], 31: [LABEL], 9: [LABEL], 10: [LABEL], 8: []}
    listed = [31, 10, 7, 9]
    quoted = [comment(201, '2027-01-06T00:00:00Z', 'Ruling:  \nUse option E.'),
              comment(202, '2027-01-06T00:00:00Z',
                      'Ruling: \nRuling: Use option E.'),
              comment(203, '2027-01-06T00:00:00Z', 'Ruling: Use option E.\r\n')]
    calls = []
    writes = []

    def fake(*args):
        calls.append(args)
        if args[:3] == ('api', '--paginate', '--slurp'):
            page = re.fullmatch(
                r'repos/o/r/issues/([0-9]+)/(events|comments)\?per_page=100', args[3])
            if page is None:
                raise config.Failure(f'unexpected path {args[3]}')
            number = int(page.group(1))
            return json.dumps([events[number]] if page.group(2) == 'events'
                              else pages_by_item[number])
        if args[:2] == ('api', '--paginate'):
            return 'member\n'
        if args[:2] == ('api', '-X'):
            writes.append(args)
            return ''
        if args[:1] == ('api',) and args[1:2] == (
                f'repos/o/r/issues?state=open&labels={LABEL}&per_page=100',):
            return json.dumps([{'number': number} for number in listed])
        found = re.fullmatch(r'repos/o/r/issues/([0-9]+)', args[1]) if (
            len(args) == 2 and args[0] == 'api') else None
        if found is not None:
            number = int(found.group(1))
            return json.dumps({'number': number,
                               'labels': [{'name': name} for name in carried[number]]})
        raise config.Failure(f'unexpected call {args}')

    saved_gh = gh
    saved_env = os.environ.pop(config.ENV, None)
    globals()['gh'] = fake
    try:
        settings = config.load(env={})
        trusted = trust.load_trust(settings, run=fake)

        def all_comments(number):
            return [found for page in pages_by_item[number] for found in page]

        def run_main(argv):
            previous = os.environ.pop(config.ENV, None)
            out, err = io.StringIO(), io.StringIO()
            started = len(calls)
            written = len(writes)
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = main(list(argv))
            finally:
                os.environ.pop(config.ENV, None)
                if previous is not None:
                    os.environ[config.ENV] = previous
            return (rc, out.getvalue(), err.getvalue(), tuple(calls[started:]),
                    tuple(writes[written:]))

        def reads(made_calls):
            return [call for call in made_calls
                    if 'events' in ' '.join(call) or 'comments' in ' '.join(call)]

        cases = [
            ('a trusted ruling is the last trusted comment',
             find_ruling(all_comments(7), trusted, latest_label_since(events[7])),
             (101, 'Use option B.')),
            ('an untrusted ruling is not found',
             find_ruling(all_comments(31), trusted, latest_label_since(events[31])), None),
            ('a ruling older than the label is not found',
             find_ruling(all_comments(9), trusted, latest_label_since(events[9])), None),
            ('a ruling inside an ask is not found',
             find_ruling(all_comments(10), trusted, latest_label_since(events[10])), None),
            ('another label event does not move the floor',
             latest_label_since(events[7]), '2027-01-01T00:00:00Z'),
            ('pages are flattened',
             [found['id'] for found in pages('repos/o/r/issues/7/comments?per_page=100')],
             [101, 102, 105]),
            ('a Ruling line of whitespace is not a ruling',
             find_ruling([quoted[0]], trusted, None), None),
            ('a later Ruling line with text is the ruling',
             find_ruling([quoted[1]], trusted, None), (202, 'Use option E.')),
            ('a carriage return is stripped from the ruling',
             find_ruling([quoted[2]], trusted, None), (203, 'Use option E.')),
        ]

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#7', '--dry-run'])
        cases.append((
            'a dry run prints the ruling and changes nothing',
            (rc, out, made_writes),
            (0, 'o/r#7 would remove needs-architect\n'
                'o/r#7 would record ruling: Use option B.\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#7'])
        cases.append((
            'apply removes the label and prints the ruling',
            (rc, out, made_writes),
            (0, 'o/r#7 removed needs-architect\no/r#7 record ruling: Use option B.\n',
             (('api', '-X', 'DELETE', 'repos/o/r/issues/7/labels/needs-architect'),))))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#31'])
        cases.append((
            'falsifier: an untrusted Ruling changes nothing',
            (rc, out, made_writes),
            (0, 'o/r#31 unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#9'])
        cases.append((
            'falsifier: an old Ruling changes nothing',
            (rc, out, made_writes),
            (0, 'o/r#9 unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#10'])
        cases.append((
            'an ask comment never rules',
            (rc, out, made_writes),
            (0, 'o/r#10 unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#8'])
        cases.append((
            'an item without the label gets no read of its comments',
            (rc, out, made_writes, reads(made_calls)),
            (0, 'o/r#8 unchanged: no needs-architect\n', (), [])))

        rc, out, err, made_calls, made_writes = run_main(['pending', 'o/r'])
        cases.append((
            'pending prints the item with a trusted ruling alone',
            (rc, out, made_writes), (0, 'o/r#7 Use option B.\n', ())))

        cases += [
            ('bad usage with no command', run_main([])[0], 2),
            ('bad usage with no item number', run_main(['apply', 'o/r'])[0], 2),
        ]
    finally:
        globals()['gh'] = saved_gh
        if saved_env is not None:
            os.environ[config.ENV] = saved_env
    bad = 0
    for name, got, want in cases:
        if got != want:
            print(f'ruling.py selftest: {name}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'ruling.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
