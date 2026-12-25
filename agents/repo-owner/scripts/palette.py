#!/usr/bin/env python3
"""Create labels from the one checked copy of the shared label palette.

    palette.py create <owner>/<repo> <name> [--description TEXT]
    palette.py check-copy
    palette.py --selftest

`agents/repo-owner/label_palette.json` is a flat JSON object from label name to six lowercase
hexadecimal digits. It holds only the names the scripts and instructions of this repository create,
with the colors of `label_palette` in `settings/repository-settings.json` of partsfoundry/crate-workflows.
The copy is checked, not read at run time: no crate-workflows checkout exists where these scripts
run, `script/pin_drift` runs in Actions with only this repository, and the lease table lock is one
atomic POST whose color cannot wait on another repository's read. `palette.py check-copy` clones
crate-workflows into a temporary directory and refuses a copy that differs from its palette.
`script/lint` runs `check-copy` on every full run.

`create` reads the label first and creates it only when the read answers 404; an existing label is
left alone and never recolored. `ensure` is for the action scripts: it passes over a refusal,
because an existing label makes GitHub refuse the create too, and the caller adds the label next.

All names in this module and in the copy are provisional until calef's naming pass. The copy and
the commands are part of nifeos/agent_workflow#620.

Exit 0 on success, 1 when a request, the clone or the copy fails, 2 on bad usage.

BUGS. The copy is a snapshot: when an entry used here changes upstream, the copy is red on every
full lint until a commit follows it. These scripts never recolor a label whose color changed
upstream; the repair command is part 2 of nifeos/agent_workflow#620. `create` reads and then
creates, so a label made by another writer between the two calls is refused by GitHub and exits 1.
"""

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

Failure = config.Failure

SOURCE_URL = 'https://github.com/partsfoundry/crate-workflows.git'
COPY = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'label_palette.json')
COPY_NAME = 'agents/repo-owner/label_palette.json'
COLOR = re.compile(r'[0-9a-f]{6}')
LOADED = {}
USAGE = (__doc__.split('\n\n')[1]
         if len(__doc__.split('\n\n')) > 1 else 'palette.py create CHECK')


def load(path=COPY):
    """The palette copy at `path` as a dict, cached. A bad file is a config.Failure."""
    key = os.path.abspath(str(path))
    if key in LOADED:
        return LOADED[key]
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError) as err:
        raise Failure(f'{path}: cannot read the palette copy: {err}')
    if not isinstance(data, dict):
        raise Failure(f'{path}: the palette copy is not a flat JSON object')
    for name, value in data.items():
        if (not isinstance(name, str) or not isinstance(value, str)
                or not COLOR.fullmatch(value)):
            raise Failure(f'{path}: {name!r}: not six lowercase hexadecimal digits')
    LOADED[key] = data
    return data


def find(name):
    """The color of `name` in the copy, or None."""
    return load().get(name)


def color(name):
    """The color of `name` in the copy, or a config.Failure that says where to add it."""
    found = find(name)
    if found is None:
        raise Failure(
            f'{name} has no color in {COPY_NAME}; add it to label_palette in '
            'partsfoundry/crate-workflows first, then here')
    return found


def ensure(gh, repo, name, color, description):
    """Create a label with `color`, passing over a config.Failure as the action scripts do."""
    try:
        gh('label', 'create', name, '-R', repo, '--color', color, '--description', description)
    except Failure:
        pass


def clone(directory, run=subprocess.run):
    """Clone SOURCE_URL into a new empty directory under `directory`; return (path, commit).

    The clone uses GIT_TERMINAL_PROMPT=0 and a 60 s limit, and tries three times. A failed attempt
    leaves its directory behind for `directory`'s owner to remove, and the next attempt makes a
    new one."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    detail = 'no attempt made'
    for _attempt in range(3):
        target = tempfile.mkdtemp(prefix='crate-workflows-', dir=directory)
        try:
            result = run(['git', 'clone', '--quiet', '--depth', '1', '--single-branch',
                          '--branch', 'main', SOURCE_URL, target],
                         capture_output=True, text=True, timeout=60, env=env)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or 'no output').strip()
                continue
            rev = run(['git', '-C', target, 'rev-parse', 'HEAD'], capture_output=True, text=True,
                      timeout=60, env=env)
        except subprocess.TimeoutExpired:
            detail = 'timed out after 60 s'
            continue
        if rev.returncode != 0:
            detail = (rev.stderr or rev.stdout or 'no output').strip()
            continue
        return target, rev.stdout.strip()
    raise Failure(f'git clone {SOURCE_URL} failed after 3 attempts: {detail}')


def differences(copy, shared):
    """One line for each entry of `copy` that differs from, or is missing in, `shared`."""
    lines = []
    for name in sorted(copy):
        if name not in shared:
            lines.append(f'{name}: copy {copy[name]}, missing in the shared label_palette')
        elif shared[name] != copy[name]:
            lines.append(f'{name}: copy {copy[name]}, shared {shared[name]}')
    return lines


def gh(*args, input_text=None):
    try:
        run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True,
                             timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Failure(f'gh timed out after {config.GH_TIMEOUT} s')
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def create(repo, name, description=None):
    """Create `name` in `repo` when a GET answers 404, and leave an existing label alone."""
    found = color(name)
    path = f'repos/{repo}/labels/{urllib.parse.quote(name, safe="")}'
    try:
        gh('api', path)
    except Failure as err:
        if 'HTTP 404' not in str(err) and 'Not Found' not in str(err):
            raise
    else:
        print(f'{name}: exists, left alone')
        return
    args = ['label', 'create', name, '-R', repo, '--color', found]
    if description is not None:
        args += ['--description', description]
    gh(*args)
    print(f'{name}: created {found}')


def check_copy(run=subprocess.run):
    """Clone crate-workflows and return the differences between its palette and the copy."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            path, _commit = clone(tmp, run=run)
        except Failure as err:
            raise Failure(f'the palette could not be read: {err}')
        settings_path = os.path.join(path, 'settings', 'repository-settings.json')
        try:
            with open(settings_path, encoding='utf-8') as handle:
                settings = json.load(handle)
        except (OSError, ValueError) as err:
            raise Failure(f'the palette could not be read: {settings_path}: {err}')
        shared = settings.get('label_palette') if isinstance(settings, dict) else None
        if not isinstance(shared, dict):
            raise Failure(f'the palette could not be read: {settings_path} has no label_palette')
        return differences(load(), shared)


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    if argv == ['check-copy']:
        try:
            lines = check_copy()
        except Failure as err:
            print(f'palette.py: {err}', file=sys.stderr)
            return 1
        for line in lines:
            print(line)
        return 1 if lines else 0
    if argv[:1] == ['create']:
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument('repo')
        parser.add_argument('name')
        parser.add_argument('--description')
        try:
            args = parser.parse_args(argv[1:])
        except SystemExit:
            print(USAGE, file=sys.stderr)
            return 2
        try:
            create(args.repo, args.name, args.description)
        except Failure as err:
            print(f'palette.py: {err}', file=sys.stderr)
            return 1
        return 0
    print(USAGE, file=sys.stderr)
    return 2


def selftest():
    global gh
    ok = True

    def expect(label, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f'palette.py selftest: {label}: got {got!r}, want {want!r}', file=sys.stderr)

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    expect('known name find', find('triaged'), load()['triaged'])
    expect('known name color', color('triaged'), load()['triaged'])
    expect('unknown name find', find('no-such-label'), None)
    expect('unknown name color message', error_of(lambda: color('no-such-label')),
           'no-such-label has no color in agents/repo-owner/label_palette.json; add it to '
           'label_palette in partsfoundry/crate-workflows first, then here')

    with tempfile.TemporaryDirectory() as tmp:
        malformed = os.path.join(tmp, 'malformed.json')
        with open(malformed, 'w', encoding='utf-8') as handle:
            handle.write('not json')
        expect('malformed copy is refused', 'cannot read the palette copy' in (
            error_of(lambda: load(malformed)) or ''), True)
        not_flat = os.path.join(tmp, 'list.json')
        with open(not_flat, 'w', encoding='utf-8') as handle:
            handle.write('[]')
        expect('a non-object copy is refused', 'not a flat JSON object' in (
            error_of(lambda: load(not_flat)) or ''), True)
        bad_value = os.path.join(tmp, 'bad-value.json')
        with open(bad_value, 'w', encoding='utf-8') as handle:
            handle.write('{"triaged": "12345"}')
        expect('a bad value is refused', 'not six lowercase hexadecimal digits' in (
            error_of(lambda: load(bad_value)) or ''), True)

    recorded = []

    def fake_ensure_gh(*args, input_text=None):
        recorded.append(args)
        return ''

    palette_color = color('triaged')
    ensure(fake_ensure_gh, 'o/r', 'triaged', palette_color, 'Assessed.')
    expect('ensure passes the color', recorded,
           [('label', 'create', 'triaged', '-R', 'o/r', '--color', palette_color,
             '--description', 'Assessed.')])

    def failing_gh(*args, input_text=None):
        raise Failure('already exists')

    expect('ensure passes over a Failure', error_of(
        lambda: ensure(failing_gh, 'o/r', 'triaged', palette_color, 'Assessed.')), None)

    saved_gh = gh
    calls = []
    mode = {'exists': False}

    def fake_gh(*args, input_text=None):
        calls.append(args)
        if args[:2] == ('api', 'repos/o/r/labels/triaged'):
            if mode['exists']:
                return '{}'
            raise Failure('gh: Not Found (HTTP 404)')
        if args[:2] == ('label', 'create'):
            return ''
        raise AssertionError(args)

    gh = fake_gh
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            create('o/r', 'triaged', 'Assessed.')
        expect('create missing label', (out.getvalue(), calls),
               ('triaged: created ' + palette_color + '\n',
                [('api', 'repos/o/r/labels/triaged'),
                 ('label', 'create', 'triaged', '-R', 'o/r', '--color', palette_color,
                  '--description', 'Assessed.')]))
        calls.clear()
        mode['exists'] = True
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            create('o/r', 'triaged')
        expect('create present label', (out.getvalue(), calls),
               ('triaged: exists, left alone\n', [('api', 'repos/o/r/labels/triaged')]))
        calls.clear()
        expect('create unknown label', (error_of(lambda: create('o/r', 'no-such-label')),
                                        calls),
               ('no-such-label has no color in agents/repo-owner/label_palette.json; add it to '
                'label_palette in partsfoundry/crate-workflows first, then here', []))
    finally:
        gh = saved_gh

    expect('differences equal', differences({'triaged': palette_color},
                                            {'triaged': palette_color}), [])
    changed = 'f' * 6
    expect('differences changed',
           differences({'triaged': changed}, {'triaged': palette_color}),
           [f'triaged: copy {changed}, shared {palette_color}'])
    expect('differences missing',
           differences({'triaged': palette_color}, {}),
           [f'triaged: copy {palette_color}, missing in the shared label_palette'])
    expect('differences extra upstream',
           differences({'triaged': palette_color},
                       {'triaged': palette_color, 'extra': changed}), [])

    attempts = {'clone': 0}
    sha = 'a' * 40

    class Result:
        def __init__(self, returncode, stdout='', stderr=''):
            self.returncode = returncode
            self.stdout = stdout
            self.stderr = stderr

    def fake_run_success(argv, **kwargs):
        if 'clone' in argv:
            attempts['clone'] += 1
            attempts.setdefault('env', kwargs.get('env'))
            attempts.setdefault('timeout', kwargs.get('timeout'))
            attempts.setdefault('dirs', []).append(argv[-1])
            if attempts['clone'] < 3:
                return Result(1, stderr='network down')
            return Result(0)
        if 'rev-parse' in argv:
            return Result(0, stdout=sha + '\n')
        raise AssertionError(argv)

    with tempfile.TemporaryDirectory() as tmp:
        path, commit = clone(tmp, run=fake_run_success)
        expect('clone succeeds at the third attempt',
               (commit, attempts['clone'], len(set(attempts['dirs'])),
                attempts['env']['GIT_TERMINAL_PROMPT'], attempts['timeout'],
                os.path.isdir(path)),
               (sha, 3, 3, '0', 60, True))

    def fake_run_fail(argv, **kwargs):
        return Result(1, stderr='network down')

    with tempfile.TemporaryDirectory() as tmp:
        message = error_of(lambda: clone(tmp, run=fake_run_fail))
        expect('clone fails after three attempts',
               ('failed after 3 attempts' in (message or ''), 'network down' in (message or '')),
               (True, True))

    timeouts = {'count': 0}

    def fake_run_timeout(argv, **kwargs):
        timeouts['count'] += 1
        raise subprocess.TimeoutExpired(argv, 60)

    with tempfile.TemporaryDirectory() as tmp:
        message = error_of(lambda: clone(tmp, run=fake_run_timeout))
        expect('clone fails after three timed-out attempts',
               ('failed after 3 attempts' in (message or ''),
                'timed out after 60 s' in (message or ''), timeouts['count']),
               (True, True, 3))

    def fake_check_run(argv, **kwargs):
        if 'clone' in argv:
            target = argv[-1]
            settings = os.path.join(target, 'settings')
            os.makedirs(settings)
            with open(os.path.join(settings, 'repository-settings.json'), 'w',
                      encoding='utf-8') as handle:
                json.dump({'label_palette': load()}, handle)
            return Result(0)
        if 'rev-parse' in argv:
            return Result(0, stdout=sha + '\n')
        raise AssertionError(argv)

    expect('check-copy matches the shared palette', check_copy(run=fake_check_run), [])
    expect('check-copy names an unreadable palette',
           'the palette could not be read' in (
               error_of(lambda: check_copy(run=fake_run_fail)) or ''), True)

    if not ok:
        return 1
    print('palette.py selftest: cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
