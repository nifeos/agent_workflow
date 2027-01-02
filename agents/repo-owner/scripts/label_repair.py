#!/usr/bin/env python3
"""Repair the labels of the owner's repository with the shared labels-only repair.

    label_repair.py <owner>/<repo> --owner <owner string> [--dry-run]
    label_repair.py <owner>/<repo> --no-lease [--dry-run] [--checkout DIR]
    label_repair.py --selftest

With `--owner`, it refuses a repository whose live lease `--owner` does not hold. `--no-lease`
takes no lease and, without `--dry-run`, can repair any repository's labels. It clones `main` of
partsfoundry/crate-workflows, or uses the checkout `--checkout DIR` names, and runs its
`script/apply-settings <owner>/<repo> --labels-only`, first with `--dry-run` and then, when the
plan has an entry and `--dry-run` was not given, without it. It holds no color and computes no
plan of its own. The last line names each label that the dry run planned to change.

It calls `gh` with the login that the session already has in its environment and passes that
environment to `apply-settings` unchanged. It reads, prints and stores no token, and the clone is
anonymous.

Exit 0 on success, 1 on a refused lease, a failed request or clone, a run past its limit or output
it does not know, 2 on bad usage, 3 on a host that is not Linux, and the code of `apply-settings`
when that is not 0.

Name: provisional

BUGS. The lease row and `--owner` stop a mistake, not a determined caller: an owner could first
take a free lease on another repository, which the public table shows. `--no-lease` takes no lease
and, without `--dry-run`, can repair any repository's labels, so the lease row and `--owner` stop
a mistake only when `--owner` is given. It runs what is on `main`
of crate-workflows, which requires checks but no approving review. The shared repair reads the
first 100 labels only. The last line is the plan of the dry run, so a label that another writer
changes between the two runs is not in it. A real run that fails partway has changed the labels
before the failure; running it again repairs the rest.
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import lease  # noqa: E402
import palette  # noqa: E402

Failure = config.Failure

USAGE = __doc__.split('\n\n')[1]
SIDE = r'(?!\.\.?(?:/|$))(?!-)[A-Za-z0-9_.-]+'
REPOSITORY = re.compile(f'{SIDE}/{SIDE}')
RUN_SECONDS = 300
PLAN = 'apply-settings: (dry run)'
ENTRY = re.compile(r'apply-settings: \(dry run\) label (.+) '
                   r'\((?:(POST|PATCH) color ([0-9A-Fa-f]{6})|PATCH description)\): \S+')
DRY_COMPLETE = 'apply-settings: dry run complete'
DECLINED = re.compile(r'apply-settings: nothing to apply; profile (.+) declines labels')
APPLIED = 'apply-settings: labels applied'


def apply_settings(command, run):
    """Run `command`, pass its output through, and return `(exit code, standard output)`."""
    try:
        result = run(command, capture_output=True, text=True, timeout=RUN_SECONDS)
    except subprocess.TimeoutExpired:
        raise Failure(f'apply-settings did not finish in {RUN_SECONDS} s') from None
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    return result.returncode, result.stdout


def last_line(output):
    lines = output.rstrip().splitlines()
    return lines[-1] if lines else ''


def read_plan(output, found):
    """The entries of a dry run's plan, in its order, with the colors `found` now set."""
    entries = []
    for line in output.splitlines():
        if not line.startswith(PLAN):
            continue
        match = ENTRY.fullmatch(line)
        if not match:
            raise Failure(f'apply-settings printed a plan line this script does not know: {line}')
        name, method, new = match.groups()
        if method is None:
            entries.append(f'{name} (description)')
        elif method == 'POST':
            entries.append(f'{name} (created {new})')
        else:
            entries.append(f'{name} ({found.get(name, "unknown")} to {new})')
    last = last_line(output)
    if last != DRY_COMPLETE and not DECLINED.fullmatch(last):
        raise Failure(f'apply-settings ended with a line this script does not know: {last}')
    return entries


def checkout_at(directory, run):
    """`directory` and the commit its HEAD names; `directory` must be a directory."""
    if not os.path.isdir(directory):
        raise Failure(f'{directory}: not a directory')
    try:
        rev = run(['git', '-C', directory, 'rev-parse', 'HEAD'], capture_output=True, text=True,
                  timeout=60)
    except subprocess.TimeoutExpired:
        raise Failure(f'git -C {directory} rev-parse HEAD timed out after 60 s') from None
    if rev.returncode != 0:
        detail = (rev.stderr or rev.stdout or 'no output').strip()
        raise Failure(f'git -C {directory} rev-parse HEAD failed: {detail}')
    return directory, rev.stdout.strip()


def repair(repo, owner, no_lease, dry_run, checkout, run):
    """Steps 3 to 9 of the repair; the exit code."""
    if not no_lease:
        settings = config.load()['lease']
        _number, body = lease.find_issue(settings)
        row = lease.parse_table(body).get(repo)
        if (row is None or not lease.live(row, lease.now(), settings['ttl_minutes'])
                or row['owner'] != owner):
            print(f'{repo}: no live lease held by {owner}; an owner repairs only its own '
                  'repository')
            return 1
    labels = json.loads(lease.gh('api', f'repos/{repo}/labels?per_page=100'))
    found = {label['name']: label['color'] for label in labels}
    with contextlib.ExitStack() as stack:
        if checkout is not None:
            clone, commit = checkout_at(checkout, run)
        else:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            clone, commit = palette.clone(tmp, run=run)
        print(f'crate-workflows {commit}', flush=True)
        command = [os.path.join(clone, 'script', 'apply-settings'), repo, '--labels-only']
        code, output = apply_settings(command + ['--dry-run'], run)
        if code != 0:
            return code
        entries = read_plan(output, found)
        declined = DECLINED.fullmatch(last_line(output))
        if declined:
            print(f'labels not judged {lease.now()}: profile {declined[1]} declines them')
        elif not entries:
            print(f'labels clean {lease.now()}')
        elif dry_run:
            print(f'labels to repair {lease.now()}: {", ".join(entries)}')
        else:
            code, output = apply_settings(command, run)
            if code != 0:
                return code
            if last_line(output) != APPLIED:
                raise Failure(f'apply-settings did not end with "{APPLIED}"; read the labels '
                              'again')
            print(f'labels repaired {lease.now()}: {", ".join(entries)}')
        return 0


def main(argv, run=subprocess.run, platform=sys.platform):
    if argv == ['--selftest']:
        return selftest()
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('repo')
    parser.add_argument('--owner')
    parser.add_argument('--no-lease', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--checkout')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(USAGE, file=sys.stderr)
        return 2
    if not REPOSITORY.fullmatch(args.repo):
        print(USAGE, file=sys.stderr)
        return 2
    if (args.owner is not None) == args.no_lease:
        print(USAGE, file=sys.stderr)
        return 2
    if args.checkout is not None and not args.no_lease:
        print(USAGE, file=sys.stderr)
        return 2
    if not platform.startswith('linux'):
        print('labels not read: the repair needs a Linux host')
        return 3
    try:
        return repair(args.repo, args.owner, args.no_lease, args.dry_run, args.checkout, run)
    except (Failure, OSError, ValueError) as err:
        print(f'label_repair.py: {err}', file=sys.stderr)
        return 1


def selftest():
    ok = True

    def expect(label, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f'label_repair.py selftest: {label}: got {got!r}, want {want!r}',
                  file=sys.stderr)

    at = '2026-12-25T12:00Z'
    old, new, made = 'e' * 6, 'f' * 6, 'd' * 6
    sha = 'a' * 40
    ttl = config.load()['lease']['ttl_minutes']
    stale = '2000-01-01T00:00Z'

    def table(owner='me', heartbeat=at, repo='o/r'):
        row = {'owner': owner, 'since': heartbeat, 'heartbeat': heartbeat}
        return lease.replace_table(lease.initial_body(), {repo: row})

    def line(text):
        return f'apply-settings: (dry run) label {text}: repos/o/r/labels\n'

    plan = ('profile: p\n'
            + line(f'help wanted (PATCH color {new})')
            + line(f'blocked (by) (POST color {made})')
            + line('triaged (PATCH description)')
            + DRY_COMPLETE + '\n')
    entries = (f'help wanted ({old} to {new}), blocked (by) (created {made}), '
               'triaged (description)')
    clean = f'profile: p\n{DRY_COMPLETE}\n'
    real = f'profile: p\n{APPLIED}\n'

    def case(argv=('o/r', '--owner', 'me'), body=None, dry=(0, clean), wet=(0, real),
             platform='linux', issue=True, labels=None, said='', errors=None, rev=None):
        """Run `main` with fakes: `(exit code, output, requests, runs, clone still there)`."""
        requests, runs, clones = [], [], []

        def fake_gh(*args, input_text=None):
            requests.append(args)
            if '/issues?' in args[1]:
                found = {'number': 1, 'body': table() if body is None else body}
                return json.dumps([found] if issue else [])
            if args == ('api', 'repos/o/r/labels?per_page=100'):
                if labels is not None:
                    return labels
                return json.dumps([{'name': 'help wanted', 'color': old}])
            raise AssertionError(args)

        def fake_run(command, **kwargs):
            runs.append((command, kwargs.get('timeout')))
            if 'clone' in command:
                clones.append(command[-1])
                return subprocess.CompletedProcess(command, 0, '', '')
            if 'rev-parse' in command:
                if isinstance(rev, BaseException):
                    raise rev
                if rev is not None:
                    return subprocess.CompletedProcess(command, rev[0], rev[1], rev[2])
                return subprocess.CompletedProcess(command, 0, sha + '\n', '')
            result = dry if '--dry-run' in command else wet
            if isinstance(result, OSError):
                raise result
            if result is None:
                raise subprocess.TimeoutExpired(command, RUN_SECONDS)
            return subprocess.CompletedProcess(command, result[0], result[1], said)

        out = io.StringIO()
        with lease.replaced(gh=fake_gh, now=lambda: at):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors or out):
                try:
                    code = main(list(argv), run=fake_run, platform=platform)
                except Exception as err:  # a traceback is a failed case, not the end of the test
                    code = f'traceback: {type(err).__name__}'
        applies = [(command, limit) for command, limit in runs if command[0] != 'git']
        for command, limit in applies:
            base = (argv[argv.index('--checkout') + 1] if '--checkout' in argv
                    else clones[-1])
            expect('apply-settings command and limit',
                   (command[:3], limit),
                   ([os.path.join(base, 'script', 'apply-settings'), 'o/r',
                     '--labels-only'], RUN_SECONDS))
        return (code, out.getvalue(), requests, runs,
                any(os.path.exists(path) for path in clones))

    def dry_runs(runs):
        return ['--dry-run' in command for command, _limit in runs if command[0] != 'git']

    refusals = [
        ('malformed repository', {'argv': ('o', '--owner', 'me')}, 2),
        ('o/r/x', {'argv': ('o/r/x', '--owner', 'me')}, 2),
        ('one side ..', {'argv': ('o/..', '--owner', 'me')}, 2),
        ('leading -', {'argv': ('o/-r', '--owner', 'me')}, 2),
        ('no --owner', {'argv': ('o/r',)}, 2),
        ('unknown option', {'argv': ('o/r', '--owner', 'me', '--bogus')}, 2),
        ('--owner with --no-lease',
         {'argv': ('o/r', '--owner', 'me', '--no-lease')}, 2),
        ('--checkout without --no-lease',
         {'argv': ('o/r', '--owner', 'me', '--checkout', '/tmp')}, 2),
        ('--checkout with neither mode', {'argv': ('o/r', '--checkout', '/tmp')}, 2),
        ('not Linux', {'platform': 'win32'}, 3),
        ('no lease issue', {'issue': False}, 1),
        ('no row', {'body': table(repo='o/other')}, 1),
        ('a stale row', {'body': table(heartbeat=stale)}, 1),
        ("another owner's row", {'body': table(owner='them')}, 1),
    ]
    for label, arguments, want in refusals:
        code, output, requests, runs, _there = case(**arguments)
        expect(label, (code, runs), (want, []))
        if want != 1:
            expect(f'{label}: no request', requests, [])
        if want == 3:
            expect(label, output, 'labels not read: the repair needs a Linux host\n')

    dry_argv = ('o/r', '--owner', 'me', '--dry-run')
    declined = 'profile: p\napply-settings: nothing to apply; profile p declines labels\n'
    for label, arguments, result in [
            ('a clean plan', {}, f'labels clean {at}'),
            ('a declined profile', {'dry': (0, declined)},
             f'labels not judged {at}: profile p declines them'),
            ('--dry-run with a full plan', {'argv': dry_argv, 'dry': (0, plan)},
             f'labels to repair {at}: {entries}')]:
        code, output, _requests, runs, there = case(**arguments)
        expect(label, (code, last_line(output), dry_runs(runs), there), (0, result, [True], False))
        expect(f'{label}: the commit', f'crate-workflows {sha}\n' in output, True)

    code, output, _requests, runs, there = case(dry=(0, plan))
    applies = [command for command, _limit in runs if command[0] != 'git']
    expect('a full repair', (code, last_line(output), dry_runs(runs), there),
           (0, f'labels repaired {at}: {entries}', [True, False], False))
    expect('the real run is the dry run without --dry-run', applies[1:],
           [applies[0][:-1]] if applies else None)

    for label, arguments, want, made_runs in [
            ('a nonzero dry run', {'dry': (7, plan)}, 7, [True]),
            ('a nonzero real run', {'dry': (0, plan), 'wet': (8, real)}, 8, [True, False]),
            ('an unknown plan line', {'dry': (0, line('x (DELETE)') + clean)}, 1, [True]),
            ('no known last line', {'dry': (0, 'profile: p\n')}, 1, [True]),
            ('a real run without its last line', {'dry': (0, plan), 'wet': (0, 'profile: p\n')},
             1, [True, False]),
            ('a run past its limit', {'dry': None}, 1, [True])]:
        code, output, _requests, runs, there = case(**arguments)
        expect(label, (code, dry_runs(runs), there, 'labels repaired' in output),
               (want, made_runs, False, False))

    for label, arguments, result, want_runs in [
            ('--no-lease --dry-run with a full plan',
             {'argv': ('o/r', '--no-lease', '--dry-run'), 'dry': (0, plan)},
             f'labels to repair {at}: {entries}', [True]),
            ('--no-lease full repair',
             {'argv': ('o/r', '--no-lease'), 'dry': (0, plan)},
             f'labels repaired {at}: {entries}', [True, False])]:
        code, output, requests, runs, there = case(**arguments)
        expect(label, (code, last_line(output), dry_runs(runs), there,
                       f'crate-workflows {sha}\n' in output),
               (0, result, want_runs, False, True))
        expect(f'{label}: no lease issue read',
               [request for request in requests if '/issues?' in request[1]], [])

    with tempfile.TemporaryDirectory() as checkout_dir:
        code, output, requests, runs, _there = case(
            argv=('o/r', '--no-lease', '--checkout', checkout_dir, '--dry-run'),
            dry=(0, plan))
        applies = [command for command, _limit in runs if command[0] != 'git']
        expect('--no-lease --checkout --dry-run',
               (code, last_line(output),
                any('clone' in command for command, _limit in runs),
                applies,
                f'crate-workflows {sha}\n' in output,
                os.path.isdir(checkout_dir),
                [request for request in requests if '/issues?' in request[1]]),
               (0, f'labels to repair {at}: {entries}', False,
                [[os.path.join(checkout_dir, 'script', 'apply-settings'), 'o/r',
                  '--labels-only', '--dry-run']],
                True, True, []))
        expect('--checkout rev-parse limit',
               [limit for command, limit in runs if 'rev-parse' in command], [60])

        missing = os.path.join(checkout_dir, 'missing')
        code, output, requests, runs, _there = case(
            argv=('o/r', '--no-lease', '--checkout', missing, '--dry-run'),
            dry=(0, plan))
        expect('--checkout that is not a directory',
               (code, [command for command, _limit in runs if command[0] != 'git'],
                'not a directory' in output,
                [request for request in requests if '/issues?' in request[1]]),
               (1, [], True, []))

        for label, value, wanted in [
                ('--checkout rev-parse failure', (128, '', 'fatal: not a repository\n'),
                 'rev-parse HEAD failed: fatal: not a repository'),
                ('--checkout rev-parse timeout', subprocess.TimeoutExpired(['git'], 60),
                 'rev-parse HEAD timed out after 60 s')]:
            code, output, requests, runs, _there = case(
                argv=('o/r', '--no-lease', '--checkout', checkout_dir, '--dry-run'),
                dry=(0, plan), rev=value)
            expect(label,
                   (code, [command for command, _limit in runs if command[0] != 'git'],
                    wanted in output,
                    [request for request in requests if '/issues?' in request[1]]),
                   (1, [], True, []))

    absent = f'profile: p\n{line(f"absent (PATCH color {new})")}{DRY_COMPLETE}\n'
    code, output, *_rest = case(argv=dry_argv, dry=(0, absent))
    expect('a recolor of a label the reading lacks', (code, last_line(output)),
           (0, f'labels to repair {at}: absent (unknown to {new})'))

    errors = io.StringIO()
    code, output, *_rest = case(said='a warning\n', errors=errors)
    expect('standard error', (code, errors.getvalue(), 'a warning' in output),
           (0, 'a warning\n', False))

    for label, arguments, made_runs in [
            ('an apply-settings that cannot start', {'dry': OSError('cannot start')}, [True]),
            ('an answer that is not JSON', {'labels': 'not json'}, [])]:
        code, output, _requests, runs, there = case(**arguments)
        named = any(text.startswith('label_repair.py: ') for text in output.splitlines())
        expect(label, (code, dry_runs(runs), there, named, 'labels repaired' in output),
               (1, made_runs, False, True, False))
        if not made_runs:
            expect(f'{label}: no run', runs, [])

    if not ok:
        return 1
    print('label_repair.py selftest: cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
