#!/usr/bin/env python3
"""Take the pull requests that DeepSeek reviews beside Claude, and score the pairs
(nifeos/agent_workflow#762).

    script/trial_review.py status
    script/trial_review.py score <owner>/<repo>#<N> --claude <n> --deepseek <n> --missed <n>
                                 --wrong-claude <n> --wrong-deepseek <n>
    script/trial_review.py --selftest

A trial review decides nothing: Claude's verdict stands, and no review changes its model by it. This
script starts no review: that part comes after it (BUGS).

THE PAIRS. `script/review_wait` calls `note` when a final review on Claude has landed. The pull
request is taken, once, when that review is the first final review of it by Claude, is a pull
request review and so names the commit it read, and the pull request is a simple code change at that
commit (`script/review_wait`, "THE CLASS"). The class is not asked again, so a later push does not
take a pair out. A low-risk pull request is never simple, and one whose body says
`Senior made the change: yes` is refused with the class. One of a private repository is not taken,
since its review would be published. The pair keeps the commit, its merge base with the default
branch, and the title and body as they were, because a comparison of a merged commit with the
default branch shows no file and a later body can tell what Claude found. A failure in `note` is
one line on stderr of `review_wait` and changes nothing about the review.

THE SCORE. `score` records the numbers that the executive gives for one posted pair; a second call
replaces them. A serious problem is a finding marked Blocking or Should fix that is right.
`--claude` and `--deepseek` count those of each review, `--missed` those of Claude that DeepSeek did
not raise, and `--wrong-claude` and `--wrong-deepseek` the findings of any severity that are wrong.
A pair that is `held`, after `TRIES` runs that did not count, is passed over and the next one takes
its place. The trial ends at `SIZES[0]` scored pairs, or, when Claude raised fewer than `SERIOUS`
serious problems in them, at `SIZES[1]`. It passes when DeepSeek missed at most `MISSED`. `status`
and `score` then print `trial pass` or `trial fail`, and nothing more is taken. `status` names each
run that was thrown away.

THE FILES, readable by this user alone, are in the folder `trial/` beside the orchestrator's state:
`pairs.json`, and for each pair its title and body. A pair holds `pull_request`, `review` (the URL
of Claude's), `commit`, `base`, `taken` and `score`, and for the runs `timeout`, `pid`, `held`,
`failed_at`, `refused`, `tries`, `runs` (each `session`, `reasoning` and `thrown`, why it does not
count or null), `ready` and `comment` (the URL of the posted review). Its `held` is the time at which
the process `pid` took the pair, and not the state `held` that `status` prints.

BUGS

- A review that the queue finds on the pull request after its run was killed is not noted.
- The class is read once, when Claude's review lands. A read that fails then loses the pair, and so
  does a pull request that has merged by then.
- Nothing runs the trial review of a pair yet (nifeos/agent_workflow#925), so `comment` stays null
  and no pair can be scored.
- `score` refuses a launched session by its process, as `script/review_wait` does. It does not bind
  another process of the same user, which can write `pairs.json`.

Name: provisional, minted 2026-12-29 (UTC) by lane/879-trial-reviews (#879): this file, its commands
and every name in it.
"""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The time limit of one trial review, the launcher's own default: one answer alone can take 6
# minutes.
RUN_SECONDS = 7200
# The runs of a pair that may be thrown away before it is held.
TRIES = 3
# The pairs of the trial, and of one in which Claude raised too few serious problems.
SIZES = (20, 40)
SERIOUS = 3
MISSED = 1
NUMBERS = ('claude', 'deepseek', 'missed', 'wrong-claude', 'wrong-deepseek')
PULL_REQUEST = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*')
REVIEW_URL = re.compile(r'https://github\.com/[^/\s]+/[^/\s]+/pull/[0-9]+'
                        r'#pullrequestreview-([0-9]+)')
USAGE = ('usage: script/trial_review.py status |\n'
         '       script/trial_review.py score <owner>/<repo>#<N> '
         + ' '.join(f'--{name} <n>' for name in NUMBERS))


class Failure(Exception):
    """A message for stderr, exit 1."""


_loaded = {}


def load_launcher():
    """`script/opencode_junior` as a module, loaded once."""
    if 'launcher' not in _loaded:
        # stale_lanes' selftest fails when script/__pycache__ exists
        sys.dont_write_bytecode = True
        path = os.path.join(ROOT, 'script', 'opencode_junior')
        loader = importlib.machinery.SourceFileLoader('opencode_junior', path)
        module = importlib.util.module_from_spec(
            importlib.util.spec_from_loader('opencode_junior', loader))
        loader.exec_module(module)
        _loaded['launcher'] = module
        _loaded['orchestrator'] = module.load_orchestrator()
    return _loaded['launcher']


def load_orchestrator():
    load_launcher()
    return _loaded['orchestrator']


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def folder(orchestrator):
    return os.path.join(os.path.dirname(orchestrator.default_state_path()), 'trial')


def file_of(orchestrator, pull_request, kind):
    name = pull_request.lower().replace('/', '--').replace('#', '--')
    return os.path.join(folder(orchestrator), f'{name}.{kind}.md')


def write_private(path, text):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(fd, 'w', encoding='utf-8') as f:
        f.write(text)


def read_pairs(orchestrator):
    path = os.path.join(folder(orchestrator), 'pairs.json')
    try:
        with open(path, encoding='utf-8') as f:
            pairs = json.load(f)['pairs']
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Failure(f'{path}: cannot read: {error!r}')
    return pairs


@contextlib.contextmanager
def changed(orchestrator):
    """The pairs, under their lock, and written when the block ends without an exception."""
    path = os.path.join(folder(orchestrator), 'pairs.json')
    with orchestrator.locked(path):
        pairs = read_pairs(orchestrator)
        yield pairs
        orchestrator.save_state(path, {'pairs': pairs})


def find(pairs, pull_request):
    return next((pair for pair in pairs
                 if pair['pull_request'].lower() == pull_request.lower()), None)


def counted(pairs):
    """The pairs that are not held after `TRIES` thrown runs."""
    return [pair for pair in pairs if pair['comment'] or pair['tries'] < TRIES]


def standing(pairs):
    """`(size, word)`: how many pairs the trial has for now, and `pass`, `fail` or None."""
    pairs = counted(pairs)
    for size in SIZES:
        first = pairs[:size]
        if len(first) < size or any(pair['score'] is None for pair in first):
            return size, None
        if size == SIZES[-1] or sum(pair['score']['claude'] for pair in first) >= SERIOUS:
            missed = sum(pair['score']['missed'] for pair in first)
            return size, 'pass' if missed <= MISSED else 'fail'


def note(pull_request, reviews, url, low_risk_line, refusal, run):
    """Take `pull_request` as a pair when "THE PAIRS" says so; a line for stderr, or None when the
    review at `url` is not Claude's first. `reviews` are its final reviews, oldest first,
    `low_risk_line` the line that marks one by DeepSeek, or a template with `{name}` for the
    model name, `refusal` is `class_refusal` of `script/review_wait` and `run` reads GitHub."""
    if '{name}' in low_risk_line:
        before, after = low_risk_line.split('{name}', 1)
        pattern = re.escape(before) + r'[^\n]+' + re.escape(after)
    else:
        pattern = re.escape(low_risk_line)
    line = re.compile(pattern)
    first = next((review for review in reviews if line.search(review['body']) is None), None)
    if first is None or first['url'] != url:
        return None
    orchestrator = load_orchestrator()

    def left_out(pairs):
        if find(pairs, pull_request) is not None:
            return 'it is taken already'
        if standing(pairs)[1] is not None or len(counted(pairs)) >= SIZES[-1]:
            return 'the trial has its pairs'
        return None

    why = left_out(read_pairs(orchestrator))
    commit = first['commit']
    if why is None and (commit is None or not REVIEW_URL.fullmatch(url)):
        why = 'the review names no commit'
    if why is None:
        why = refusal(pull_request, test='simple_refusal', commit=commit)
    if why is None:
        repository, _, number = pull_request.partition('#')
        pull = json.loads(run('api', f'repos/{repository}/pulls/{number}'))
        if pull['base']['repo']['private'] is not False:
            why = 'its repository is private'
    if why is None:
        compared = json.loads(run(
            'api', f"repos/{repository}/compare/{pull['base']['ref']}...{commit}"))
        with changed(orchestrator) as pairs:
            why = left_out(pairs)
            if why is None:
                write_private(file_of(orchestrator, pull_request, 'body'),
                              f"{pull['title']}\n\n{pull['body'] or ''}\n")
                pairs.append({
                    'pull_request': pull_request, 'review': url, 'commit': commit,
                    'base': compared['merge_base_commit']['sha'], 'taken': utc_now(),
                    'timeout': RUN_SECONDS, 'pid': None, 'held': None, 'failed_at': None,
                    'refused': None, 'tries': 0, 'runs': [], 'ready': False, 'comment': None,
                    'score': None})
    return f'{pull_request} is a pair of the trial' if why is None \
        else f'{pull_request} is no pair of the trial: {why}'


# ---- the commands -------------------------------------------------------------------------------

def refuse_inside_session(command):
    launcher = load_launcher()
    try:
        inside = launcher.inside_lane_session()
    except launcher.Failure as error:
        raise Failure(str(error))
    if inside:
        raise Failure(f'{command} is refused inside a session that the launcher started')


def thrown(pair):
    return [run['thrown'] for run in pair['runs'] if run['thrown']]


def report(pairs):
    """The lines of `status`."""
    size, word = standing(pairs)
    lines = []
    for number, pair in enumerate(pairs, 1):
        state = pair['comment'] or ('held' if pair['tries'] >= TRIES else 'runs' if pair['pid']
                                    else 'waits')
        line = f"pair {number} {pair['pull_request']} {state}"
        if pair['score'] is not None:
            line += ''.join(f" {name}={pair['score'][name]}" for name in NUMBERS)
        if thrown(pair):
            line += f" thrown-away={len(thrown(pair))} ({'; '.join(thrown(pair))})"
        if pair['refused'] and not pair['comment']:
            line += f" ({pair['refused']})"
        lines.append(line)
    first = counted(pairs)[:size]
    scores = [pair['score'] for pair in first if pair['score'] is not None]
    serious, missed = (sum(score[name] for score in scores) for name in ('claude', 'missed'))
    lines.append(f"trial {word or 'open'}: {sum(1 for pair in first if pair['comment'])} of {size} "
                 f'pairs reviewed, {len(scores)} scored; Claude raised {serious} serious problems '
                 f'and DeepSeek missed {missed}')
    return lines


def score(pull_request, options):
    """Record the executive's numbers for a posted pair."""
    if options[::2] != [f'--{name}' for name in NUMBERS] \
            or not all(re.fullmatch(r'[0-9]{1,3}', value) for value in options[1::2]) \
            or len(options) != 2 * len(NUMBERS):
        raise Failure(USAGE)
    numbers = dict(zip(NUMBERS, map(int, options[1::2])))
    if numbers['missed'] > numbers['claude']:
        raise Failure('DeepSeek cannot miss more serious problems than Claude raised')
    refuse_inside_session('score')
    orchestrator = load_orchestrator()
    with changed(orchestrator) as pairs:
        pair = find(pairs, pull_request)
        if pair is None or not pair['comment']:
            raise Failure(f'{pull_request} has no trial review that is posted')
        pair['score'] = numbers
    print(report(read_pairs(orchestrator))[-1])
    return 0


def main(argv):
    args = argv[1:]
    if args == ['--selftest']:
        return selftest()
    try:
        if args == ['status']:
            print('\n'.join(report(read_pairs(load_orchestrator()))))
            return 0
        if len(args) > 1 and args[0] == 'score' and PULL_REQUEST.fullmatch(args[1]):
            return score(args[1], args[2:])
        raise Failure(USAGE)
    except (Failure, load_orchestrator().Error) as error:
        print(f'trial_review: {error}' if str(error) != USAGE else USAGE, file=sys.stderr)
        return 1


# ---- the self-test ------------------------------------------------------------------------------

def selftest():
    """The self-test, in a scratch state folder, with GitHub faked."""
    names = ('XDG_STATE_HOME', 'OPENCODE_BIN', 'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')
    saved = {name: os.environ.get(name) for name in names}
    try:
        with tempfile.TemporaryDirectory() as home:
            for name in names:
                os.environ.pop(name, None)
            os.environ['OPENCODE_BIN'] = load_launcher().STAND_IN
            return selftest_cases(home)
    finally:
        for name, value in saved.items():
            os.environ.pop(name, None)
            if value is not None:
                os.environ[name] = value


def selftest_cases(home):
    import io
    orchestrator = load_orchestrator()
    bad = []
    count = [0]

    def check(label, got, want):
        count[0] += 1
        if got != want:
            bad.append(label)
            print(f'trial_review selftest: {label}: got {got!r}, want {want!r}', file=sys.stderr)

    commit, base = 'c' * 40, 'b' * 40
    low = 'This pull request is low-risk.'
    asked, refusals, private = [], [], [False]

    def url_of(number):
        return f'https://github.com/o/r/pull/{number}#pullrequestreview-7{number}'

    def fake_gh(*args):
        asked.append(args[1])
        if '/compare/' in args[1]:
            return json.dumps({'merge_base_commit': {'sha': base}})
        return json.dumps({'title': 'T', 'body': 'The body then', 'head': {'sha': 'd' * 40},
                           'base': {'ref': 'main', 'repo': {'private': private[0]}}})

    def fake_refusal(pull_request, test, commit):
        refusals.append((pull_request, test, commit))
        return 'it changes the kernel' if pull_request == 'o/r#99' else None

    def fresh():
        os.environ['XDG_STATE_HOME'] = tempfile.mkdtemp(dir=home)
        asked.clear()
        refusals.clear()
        private[0] = False

    def review(number=1, body='# Review of o/r#1', commit=commit):
        return {'url': url_of(number), 'body': body, 'commit': commit}

    def take(number=1, reviews=None, name=None, line=low):
        return note(name or f'o/r#{number}', reviews or [review(number)], url_of(number), line,
                    fake_refusal, fake_gh)

    def pairs():
        return read_pairs(orchestrator)

    def quiet(call, *args):
        """`(exit code, stdout)` of a command, or the Failure's text."""
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                return call(*args), out.getvalue()
        except Failure as error:
            return str(error)

    # The pairs.
    fresh()
    check('no pairs yet', report(pairs()), [
        'trial open: 0 of 20 pairs reviewed, 0 scored; Claude raised 0 serious problems and '
        'DeepSeek missed 0'])
    check('a pair is taken', take(), 'o/r#1 is a pair of the trial')
    check('the class and the base are asked at the commit and not at the head', (refusals, asked),
          ([('o/r#1', 'simple_refusal', commit)],
           ['repos/o/r/pulls/1', f'repos/o/r/compare/main...{commit}']))
    pair = pairs()[0]
    check('the pair', (pair['commit'], pair['base'], pair['review']), (commit, base, url_of(1)))
    path = file_of(orchestrator, 'o/r#1', 'body')
    with open(path, encoding='utf-8') as f:
        check('the title and the body as they were, for this user alone',
              (f.read(), os.stat(path).st_mode & 0o777), ('T\n\nThe body then\n', 0o600))
    check('a pair is taken once', [take(), take(name='O/R#1'), len(pairs()), len(refusals)],
          ['o/r#1 is no pair of the trial: it is taken already',
           'O/R#1 is no pair of the trial: it is taken already', 1, 1])
    check('a later review of Claude is not noted',
          take(2, [dict(review(2), url='https://earlier'), review(2)]), None)
    check('a review by DeepSeek before it does not count',
          take(3, [dict(review(3, f'# Review of o/r#3\n{low}'), url='https://flash'), review(3)]),
          'o/r#3 is a pair of the trial')
    template = 'This pull request is low-risk, and {name} reviewed it.'
    for number, name in ((8, 'DeepSeek V4.1 Flash 1214'), (9, 'DeepSeek V4.1 Flash 1017')):
        check(f'a formatted low-risk review by {name} is not Claude\'s',
              take(number, [review(number, f'# Review of o/r#{number}\n'
                                            + template.format(name=name))], line=template),
              None)
    check('a change that is not simple', take(99),
          'o/r#99 is no pair of the trial: it changes the kernel')
    check('a review that names no commit', take(5, [review(5, commit=None)]),
          'o/r#5 is no pair of the trial: the review names no commit')
    private[0] = True
    check('a private repository', take(6),
          'o/r#6 is no pair of the trial: its repository is private')
    check('the pairs that were taken', [pair['pull_request'] for pair in pairs()],
          ['o/r#1', 'o/r#3'])
    with open(os.path.join(folder(orchestrator), 'pairs.json'), 'w', encoding='utf-8') as f:
        f.write('{')
    check('pairs that cannot be read', 'cannot read' in str(quiet(take, 7)), True)

    # The score.
    def marks(claude=0, missed=0):
        return ['--claude', str(claude), '--deepseek', '1', '--missed', str(missed),
                '--wrong-claude', '0', '--wrong-deepseek', '2']

    def scored(size, serious, missed, held=0):
        """`standing` of `size` pairs whose numbers sum to `serious` and `missed`, after `held`
        pairs that are held."""
        fresh()
        with changed(orchestrator) as kept:
            for number in range(1, held + size + 1):
                kept.append({'pull_request': f'o/r#{number}', 'comment': 'u', 'tries': 0,
                             'runs': [], 'pid': None, 'refused': None,
                             'score': dict.fromkeys(NUMBERS, 0)})
            for pair in kept[:held]:
                pair.update(comment=None, tries=TRIES, score=None)
            kept[held]['score'].update(claude=serious, missed=missed)
        return standing(pairs())

    check('the end at 20', [scored(20, 3, 1), scored(20, 3, 2), scored(20, 2, 0),
                            scored(19, 5, 0), scored(20, 3, 1, held=2)],
          [(20, 'pass'), (20, 'fail'), (40, None), (20, None), (20, 'pass')])
    check('the end at 40', [scored(40, 2, 1), scored(40, 2, 2), scored(39, 2, 0)],
          [(40, 'pass'), (40, 'fail'), (40, None)])
    scored(20, 3, 1)
    check('nothing is taken after the end', take(50),
          'o/r#50 is no pair of the trial: the trial has its pairs')
    fresh()
    for number in range(1, 42):
        said = take(number)
    check('at most 40 pairs are taken', (said, len(pairs())),
          ('o/r#41 is no pair of the trial: the trial has its pairs', 40))
    with changed(orchestrator) as kept:
        kept[4]['tries'] = TRIES
    check('a held pair gives its place to one more', [take(41), take(42)],
          ['o/r#41 is a pair of the trial',
           'o/r#42 is no pair of the trial: the trial has its pairs'])
    fresh()
    check('a pair that another process took during the reads', [
        note('o/r#1', [review()], url_of(1), low, lambda *_args, **_options: take() and None,
             fake_gh), len(pairs())], ['o/r#1 is no pair of the trial: it is taken already', 1])
    for number in range(2, 41):
        take(number)
    check('a score before the trial review is posted', quiet(score, 'o/r#1', marks()),
          'o/r#1 has no trial review that is posted')
    with changed(orchestrator) as kept:
        for pair in kept[:20]:
            pair['comment'] = 'u'
        kept[0]['runs'] = [{'session': 's', 'reasoning': 0, 'thrown': 'no reasoning tokens'},
                           {'session': 's', 'reasoning': 9, 'thrown': None}]
        kept[20].update(tries=TRIES, runs=[{'session': 's', 'reasoning': 0, 'thrown': 'exit 1'}])
        kept[21].update(refused='no slot')
        kept[22].update(pid=1)
    check('a score that cannot be', quiet(score, 'o/r#1', marks(1, 2)),
          'DeepSeek cannot miss more serious problems than Claude raised')
    check('bad options', [quiet(score, 'o/r#1', options) for options in
                          ([], marks()[:-1], ['--missed', *marks()[1:]], [*marks()[:-1], 'x'])],
          [USAGE] * 4)
    for number in range(1, 21):
        said = quiet(score, f'o/r#{number}', marks())
    check('20 scores with nothing serious go on', said,
          (0, 'trial open: 20 of 40 pairs reviewed, 20 scored; Claude raised 0 serious problems '
              'and DeepSeek missed 0\n'))
    lines = report(pairs())
    check('the lines of status', [lines[0], *lines[20:24]], [
        'pair 1 o/r#1 u claude=0 deepseek=1 missed=0 wrong-claude=0 wrong-deepseek=2 '
        'thrown-away=1 (no reasoning tokens)', 'pair 21 o/r#21 held thrown-away=1 (exit 1)',
        'pair 22 o/r#22 waits (no slot)', 'pair 23 o/r#23 runs', 'pair 24 o/r#24 waits'])
    quiet(score, 'o/r#1', marks(3, 2))
    check('a second score replaces the first', standing(pairs()), (20, 'fail'))
    os.environ['OPENCODE_JUNIOR_LAUNCHED'] = '1'
    check('a score inside a launched session', quiet(score, 'o/r#1', marks()),
          'score is refused inside a session that the launcher started')
    if bad:
        print(f'trial_review selftest: {len(bad)} of {count[0]} cases failed', file=sys.stderr)
        return 1
    print(f'trial_review selftest: {count[0]} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
