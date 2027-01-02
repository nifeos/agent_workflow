#!/usr/bin/env python3
"""Check the active repositories' settings and labels against the template.

    settings_check.py report [--state FILE] [--dry-run] [--limit SECONDS]
    settings_check.py --selftest

`report` reads the active repositories of both organizations, each repository's `weekly.yml` pin
and root `Cargo.toml`, runs `script/check-settings` from partsfoundry/crate-workflows at the pin
and, when the pin reports a difference, at `main`, files a `Settings request:` issue held
`needs-settings` with medium priority or comments on an open trusted one for drift that both
readings report and is not a label and not an unreadable line, runs `label_repair.py <repo>
--no-lease --checkout <main clone> --dry-run` and repairs the difference with the same command
without `--dry-run`, unless a label was repaired to the same color before, which it only names, and
records the reading in the state file after each repository. The last write keeps only the
repositories of the active list. A label reading whose repository `is unclassified` is
`not judged: unclassified`. It takes no lease and itself never runs `apply-settings` or
`sync-labels`.

Exit 0 when the job completed and wrote its state (or finished a dry run), 1 when the active
repository list cannot be read, the state cannot be written, or an unexpected fault occurs, and 2
on bad usage. The last line of standard output is the summary `<n> repositories, <d> settings
differences, <o> requests opened, <m> requests named, <p> label repairs, <l> labels to repair, <u>
unread`.

Name: provisional, minted 2027-01-02 (UTC) in nifeos/agent_workflow#1209: `settings_check.py`,
its subcommand `report` and options `--state` and `--limit`, the state file `settings.json` and its
keys `summary` and `done`, the state's `labels.repairs` and its keys `color` and `at`, and the
options `--no-lease` and `--checkout` of `label_repair.py`.

BUGS. A script that fails after a repair and before the state write loses that repair's record,
and a repair that fails partway records none. A repository whose clone fails is unread for that
run and the clone is not retried. A label difference never files a `Settings request:` issue and
never takes a lease. A repository that keeps a second package outside its root `[workspace]
members` gets no `--member`, so `check-settings` reports its live `check-<m>` required checks as
missing or extra, in either a `required check` line or a `required checks differ` line; such a
reading is unread with message `member jobs without --member` and opens no request, because
applying it would remove correct required checks. A failed priority write on a new issue leaves
its `request` as `opened <repo>#<N>` with its digest and prints the failure.
"""

import argparse
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
import palette  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

Failure = config.Failure
LABEL_REPAIR = os.path.join(HERE, 'label_repair.py')
SOURCE_URL = 'https://github.com/partsfoundry/crate-workflows.git'
PIN = re.compile(r'partsfoundry/crate-workflows/\.github/workflows/weekly\.yml@'
                 r'([0-9a-fA-F]{40})')
MEMBER_JOBS = re.compile(
    r"required check '([^'/]+) / [^']+': no job in the most recent run of workflow "
    r"'[^']*' reports it; that run reports \1-[^ ]+ / ")
REQUIRED_CHECKS_DIFFER = re.compile(
    r'required checks differ; missing \[(.*?)\], extra \[(.*)\]\s*$')
LABEL_ENTRY = re.compile(
    r'(.+?) \((?:created ([0-9A-Fa-f]{6})|(?:[0-9A-Fa-f]{6}|unknown) to '
    r'([0-9A-Fa-f]{6})|description)\)(?:, |$)')
FAILED_READ_MARKS = ('unreadable', 'could not read', 'could not be judged', 'cannot read',
                     'cannot be read', 'unverifiable', 'needs repository Administration')
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
USAGE = __doc__.split('\n\n')[1]

settings = None
run = subprocess.run


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def message_of(text):
    for line in str(text).splitlines():
        line = line.strip()
        if line:
            return line[:120]
    return ''


def gh(*args, input_text=None):
    try:
        result = run(['gh', *args], input=input_text, capture_output=True, text=True,
                     timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Failure(f'gh timed out after {config.GH_TIMEOUT} s') from None
    if result.returncode != 0:
        raise Failure(result.stderr.strip() or f'gh exited {result.returncode}')
    return result.stdout


def last_line(output):
    lines = output.rstrip().splitlines()
    return lines[-1] if lines else ''


def active_repositories():
    names = set()
    for org in settings['trust']['organizations']:
        out = gh('api', '--paginate', f'orgs/{org}/repos?type=all&per_page=100', '--jq',
                 '.[] | [.full_name, .archived, .has_issues, .disabled] | @tsv')
        for line in out.splitlines():
            if not line.strip():
                continue
            parts = line.split('\t')
            if (len(parts) != 4 or not parts[0] or '/' not in parts[0]
                    or any(part not in ('true', 'false') for part in parts[1:])):
                raise Failure(f'malformed repository line: {line[:120]}')
            name, archived, has_issues, disabled = parts
            if archived == 'false' and has_issues == 'true' and disabled == 'false':
                names.add(name)
    return sorted(names)


def member_jobs_line(line):
    """Whether one difference line reports per-member jobs without `--member`."""
    if MEMBER_JOBS.search(line):
        return True
    match = REQUIRED_CHECKS_DIFFER.search(line)
    if not match:
        return False
    missing = re.findall(r"'([^']*)'", match.group(1))
    extra = re.findall(r"'([^']*)'", match.group(2))
    jobs = {entry.split(' / ', 1)[0] for entry in missing if ' / ' in entry}
    return any(' / ' in entry and entry.split(' / ', 1)[0].startswith(job + '-')
               for entry in extra for job in jobs)


def parse_check(code, stdout, stderr, members=False):
    profile = None
    for line in stdout.splitlines():
        if line.startswith('profile: '):
            profile = line[len('profile: '):].strip()
            break
    reading = {'code': code, 'profile': profile, 'differences': [], 'unread': None,
               'not_judged': False, 'stdout': stdout, 'stderr': stderr}
    if code == 0:
        reading['not_judged'] = 'is not judged by this template' in stdout
        return reading
    if code == 1:
        lines = [line[4:] for line in stdout.splitlines() if line.startswith('  - ')]
        if not lines:
            reading['unread'] = 'unparsed output'
            return reading
        if not members and any(member_jobs_line(line) for line in lines):
            reading['unread'] = 'member jobs without --member'
            return reading
        differences, unread = [], None
        for line in lines:
            if line.startswith('label '):
                continue
            if 'actions allowlist unreadable' in line and '(Conflict)' in line:
                continue
            if 'environment' in line and 'HTTP 404' in line:
                differences.append(line)
                continue
            if (line.startswith('metadata.description:')
                    and ('HTTP 404' in line or 'Not Found' in line)):
                differences.append(line)
                continue
            if any(mark in line for mark in FAILED_READ_MARKS):
                if unread is None:
                    unread = message_of(line)
                continue
            differences.append(line)
        reading['differences'] = differences
        reading['unread'] = unread
        return reading
    if code == 2:
        if 'is unclassified' in stderr:
            reading['not_judged'] = True
        else:
            reading['unread'] = message_of(stderr) or 'exit 2'
        return reading
    reading['unread'] = str(code)
    return reading


def run_check(checkout, repo, members):
    command = [sys.executable, os.path.join(checkout, 'script', 'check-settings'), repo]
    for member in members:
        command += ['--member', member]
    try:
        result = run(command, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {'code': None, 'profile': None, 'differences': [], 'unread': 'timeout',
                'not_judged': False, 'stdout': '', 'stderr': ''}
    except OSError as err:
        return {'code': None, 'profile': None, 'differences': [],
                'unread': message_of(str(err)) or 'not started', 'not_judged': False,
                'stdout': '', 'stderr': ''}
    return parse_check(result.returncode, result.stdout or '', result.stderr or '',
                       bool(members))


def parse_label_entries(text):
    matches = list(LABEL_ENTRY.finditer(text))
    if not matches:
        return None
    entries, position = [], 0
    for match in matches:
        if match.start() != position:
            return None
        position = match.end()
        entries.append({'name': match.group(1),
                        'color': match.group(2) or match.group(3)})
    if position != len(text):
        return None
    return entries


def labels_reading(repo, main_checkout, main_error, dry_run, previous_repairs):
    repairs = dict(previous_repairs)
    if main_error is not None:
        return {'code': None, 'state': f'unread ({main_error})', 'repairs': repairs}
    try:
        result = run([sys.executable, LABEL_REPAIR, repo, '--no-lease', '--checkout',
                      main_checkout, '--dry-run'],
                     capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {'code': None, 'state': 'unread (timeout)', 'repairs': repairs}
    except OSError as err:
        return {'code': None, 'state': f'unread ({message_of(str(err))})',
                'repairs': repairs}
    code, out, err = result.returncode, result.stdout or '', result.stderr or ''
    if code == 3 or 'needs a Linux host' in (out + '\n' + err):
        return {'code': 3, 'state': 'unread (not read)', 'repairs': repairs}
    if code != 0 and 'is unclassified' in (out + '\n' + err):
        return {'code': 0, 'state': 'not judged: unclassified', 'repairs': repairs}
    if code != 0:
        return {'code': code, 'state': f'unread ({code})', 'repairs': repairs}
    last = last_line(out)
    if re.fullmatch(r'labels clean \S+', last):
        return {'code': 0, 'state': 'clean', 'repairs': repairs}
    match = re.fullmatch(r'labels not judged \S+: profile (.+) declines them', last)
    if match:
        return {'code': 0, 'state': f'not judged: {match.group(1)}', 'repairs': repairs}
    match = re.fullmatch(r'labels to repair \S+: (.*)', last)
    if match:
        entries_text = match.group(1)
        parsed = parse_label_entries(entries_text)
        conflict = False
        if parsed is not None:
            for entry in parsed:
                color = entry['color']
                if color is None:
                    continue
                recorded = repairs.get(entry['name'])
                if (isinstance(recorded, dict)
                        and isinstance(recorded.get('color'), str)
                        and recorded['color'].lower() == color.lower()):
                    conflict = True
        if parsed is None or conflict:
            print(f'label difference {repo}: {entries_text}')
            return {'code': 0, 'state': f'to repair: {entries_text}', 'repairs': repairs}
        if dry_run:
            print(f'would repair labels {repo}: {entries_text}')
            return {'code': 0, 'state': f'to repair: {entries_text}', 'repairs': repairs}
        try:
            fixed = run([sys.executable, LABEL_REPAIR, repo, '--no-lease', '--checkout',
                         main_checkout], capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            return {'code': None, 'state': 'unread (repair: timeout)', 'repairs': repairs}
        except OSError as err:
            return {'code': None, 'state': f'unread (repair: {message_of(str(err))})',
                    'repairs': repairs}
        repair_code, repair_out = fixed.returncode, fixed.stdout or ''
        repair_err = fixed.stderr or ''
        if repair_code != 0 and 'is unclassified' in (repair_out + '\n' + repair_err):
            return {'code': 0, 'state': 'not judged: unclassified', 'repairs': repairs}
        if repair_code != 0:
            return {'code': repair_code, 'state': f'unread (repair: {repair_code})',
                    'repairs': repairs}
        match = re.fullmatch(r'labels repaired \S+: (.*)', last_line(repair_out))
        if not match:
            return {'code': repair_code, 'state': 'unread (repair: unknown answer)',
                    'repairs': repairs}
        repaired_text = match.group(1)
        parsed = parse_label_entries(repaired_text)
        if parsed is None:
            return {'code': repair_code, 'state': 'unread (repair: unknown answer)',
                    'repairs': repairs}
        today = now().strftime('%Y-%m-%d')
        for entry in parsed:
            if entry['color'] is not None:
                repairs[entry['name']] = {'color': entry['color'], 'at': today}
        print(f'label repair {repo}: {repaired_text}')
        return {'code': 0, 'state': f'repaired: {repaired_text}', 'repairs': repairs}
    return {'code': code, 'state': 'unread (unknown answer)', 'repairs': repairs}


def title_keys(differences):
    keys = []
    for line in differences:
        match = re.match(r'^(ruleset "[^"]*"|required check \'[^\']*\')', line)
        key = match.group(1) if match else line.split(':', 1)[0]
        if key not in keys:
            keys.append(key)
    return keys


def issue_title(drift):
    keys = title_keys(drift)
    if not keys:
        return 'Settings request: repository settings'
    title = f'Settings request: {", ".join(keys)}'
    if len(title) > 200:
        title = f'Settings request: {keys[0]} and {len(keys) - 1} more'
    return title


def fenced(text):
    return (text or '').rstrip('\n')


def issue_body(repo, pin, pinned_stdout, main_code, main_stdout):
    return (
        "### Customer\n\n"
        "The repository owner and the maintainer, who read this repository's live settings "
        "against the template.\n\n"
        "### Driver\n\n"
        f"`script/check-settings` reports differences between this repository's live settings "
        f"and partsfoundry/crate-workflows at `{pin}`, the commit its `weekly.yml` pins, and at "
        f"`main`.\n\n"
        "### Scope\n\n"
        f"Apply the settings differences below to `{repo}`, or change the template if the file "
        f"is wrong. The check read partsfoundry/crate-workflows at `{pin}` and at `main`. Apply "
        f"only a difference that both readings report; a difference that only one reports waits "
        f"for the pin.\n\n"
        "### Acceptance\n\n"
        f"`script/check-settings {repo}` at `{pin}` reports no difference.\n\n"
        "### Dependencies\n\n"
        "none\n\n"
        "### Details\n\n"
        "Opened by the pass settings and labels check; no lane is briefed on it.\n\n"
        f"Whole output of `script/check-settings {repo}` from partsfoundry/crate-workflows at "
        f"`{pin}`, exit 1:\n\n"
        f"```\n{fenced(pinned_stdout)}\n```\n\n"
        f"Whole output of `script/check-settings {repo}` from partsfoundry/crate-workflows at "
        f"`main`, exit {main_code}:\n\n"
        f"```\n{fenced(main_stdout)}\n```\n"
    )


def comment_body(repo, pin, pinned_stdout, main_code, main_stdout):
    return (
        f"`script/check-settings {repo}` still reports differences at "
        f"partsfoundry/crate-workflows `{pin}` and at `main`.\n\n"
        f"Whole output at `{pin}`, exit 1:\n\n"
        f"```\n{fenced(pinned_stdout)}\n```\n\n"
        f"Whole output at `main`, exit {main_code}:\n\n"
        f"```\n{fenced(main_stdout)}\n```\n"
    )


def handle_request(repo, drift, pin, pinned_stdout, main_code, main_stdout, previous_request,
                   previous_digest, dry_run, trust_box):
    digest = hashlib.sha256('\n'.join(drift).encode('utf-8')).hexdigest()
    try:
        out = gh('api', '--paginate', f'repos/{repo}/issues?state=open&per_page=100', '--jq',
                 '.[] | {number, title, body: (.body // ""), login: (.user.login // ""), '
                 'pull_request: (.pull_request != null)} | tojson')
        issues = []
        for line in out.splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except ValueError:
                raise Failure('malformed issue line') from None
            if (not isinstance(item, dict)
                    or not isinstance(item.get('number'), int)
                    or isinstance(item.get('number'), bool) or item['number'] < 1
                    or not isinstance(item.get('title'), str)
                    or not isinstance(item.get('body'), str)
                    or not isinstance(item.get('login'), str)
                    or not isinstance(item.get('pull_request'), bool)):
                raise Failure('malformed issue line')
            issues.append(item)
        if trust_box.get('trust') is None:
            trust_box['trust'] = trust.load_trust(settings, run=gh)
    except Failure as err:
        return {'unread': message_of(str(err)) or 'request read failed',
                'request': previous_request, 'pinned_digest': previous_digest}
    trusted = trust_box['trust']
    candidates = sorted(
        (item for item in issues
         if not item['pull_request'] and item['title'].startswith('Settings request:')
         and trust.author_trusted(item['login'], trusted)),
        key=lambda item: item['number'])
    if candidates:
        number = candidates[0]['number']
        named = f'named {repo}#{number}'
        if (previous_request in (f'opened {repo}#{number}', named)
                and previous_digest == digest):
            return {'unread': None, 'request': named, 'pinned_digest': digest}
        if dry_run:
            print(f'would name issue {repo}#{number}')
            return {'unread': None, 'request': named, 'pinned_digest': digest}
        text = comment_body(repo, pin, pinned_stdout, main_code, main_stdout)
        try:
            gh('api', '-X', 'POST', f'repos/{repo}/issues/{number}/comments', '--input', '-',
               input_text=json.dumps({'body': text}))
        except Failure as err:
            return {'unread': message_of(str(err)) or 'comment failed',
                    'request': previous_request, 'pinned_digest': previous_digest}
        print(f'name issue {repo}#{number}')
        return {'unread': None, 'request': named, 'pinned_digest': digest}
    title = issue_title(drift)
    text = issue_body(repo, pin, pinned_stdout, main_code, main_stdout)
    if dry_run:
        print(f'would open issue {repo}')
        return {'unread': None, 'request': f'opened {repo}', 'pinned_digest': digest}
    try:
        palette.ensure(gh, repo, 'needs-settings', palette.color('needs-settings'),
                       'Waits for a repository setting that somebody must apply.')
        answer = gh('api', '-X', 'POST', f'repos/{repo}/issues', '--input', '-',
                    input_text=json.dumps({'title': title, 'body': text,
                                           'labels': ['needs-settings']}))
        try:
            created = json.loads(answer)
            number = created['number']
        except (ValueError, KeyError, TypeError):
            raise Failure('malformed issue answer') from None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise Failure('malformed issue answer')
    except Failure as err:
        return {'unread': message_of(str(err)) or 'issue write failed',
                'request': previous_request, 'pinned_digest': previous_digest}
    print(f'open issue {repo}#{number}')
    try:
        triage.set_filed_priority(
            repo, number, 'medium', 'Settings request opened by the pass settings check', run=gh)
    except Failure as err:
        print(f'priority not set {repo}#{number}: '
              f'{message_of(str(err)) or "priority write failed"}')
    return {'unread': None, 'request': f'opened {repo}#{number}', 'pinned_digest': digest}


def summary_line(repositories, state_repositories):
    settings_differences = opened = named = repairs = to_repair = unread = 0
    for repo in repositories:
        entry = state_repositories.get(repo)
        if not isinstance(entry, dict):
            continue
        reading = entry.get('settings') if isinstance(entry.get('settings'), dict) else {}
        labels = entry.get('labels') if isinstance(entry.get('labels'), dict) else {}
        if reading.get('unread') is None:
            differences = reading.get('differences')
            main = reading.get('main')
            main_differences = main.get('differences') if isinstance(main, dict) else []
            if ((isinstance(differences, list) and differences)
                    or (isinstance(main_differences, list) and main_differences)):
                settings_differences += 1
        request = reading.get('request')
        if isinstance(request, str):
            if request.startswith('opened '):
                opened += 1
            if request.startswith('named '):
                named += 1
        state = labels.get('state')
        if isinstance(state, str):
            if state.startswith('repaired: '):
                repairs += 1
            if state.startswith('to repair: '):
                to_repair += 1
        if (reading.get('unread') is not None
                or (isinstance(state, str) and state.startswith('unread ('))):
            unread += 1
    return (f'{len(repositories)} repositories, {settings_differences} settings differences, '
            f'{opened} requests opened, {named} requests named, {repairs} label repairs, '
            f'{to_repair} labels to repair, {unread} unread')


def write_state(path, document):
    directory = os.path.dirname(os.path.abspath(path)) or '.'
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.settings-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(document, handle)
            handle.write('\n')
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def make_cloner(directory):
    cache = {}

    def clone_ref(ref):
        if ref in cache:
            return cache[ref]
        env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
        detail = 'no attempt made'
        for _attempt in range(3):
            target = tempfile.mkdtemp(prefix='crate-workflows-', dir=directory)
            try:
                ok = True
                for command in (
                        ['git', 'init'],
                        ['git', 'remote', 'add', 'origin', SOURCE_URL],
                        ['git', 'fetch', '--quiet', '--depth', '1', 'origin', ref],
                        ['git', 'checkout', '--quiet', 'FETCH_HEAD']):
                    result = run(command, capture_output=True, text=True, timeout=60, env=env,
                                 cwd=target)
                    if result.returncode != 0:
                        detail = (result.stderr or result.stdout or 'no output').strip()
                        ok = False
                        break
                if not ok:
                    continue
                rev = run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True,
                          timeout=60, env=env, cwd=target)
            except subprocess.TimeoutExpired:
                detail = 'timed out after 60 s'
                continue
            except OSError as err:
                detail = str(err)
                continue
            if rev.returncode != 0:
                detail = (rev.stderr or rev.stdout or 'no output').strip()
                continue
            cache[ref] = ('ok', target, rev.stdout.strip())
            return cache[ref]
        cache[ref] = ('fail', message_of(detail) or 'clone failed', None)
        return cache[ref]

    return clone_ref


def report(state_file=None, dry_run=False, limit=3600):
    global settings
    if settings is None:
        settings = config.load()
    try:
        repositories = active_repositories()
    except Failure as err:
        print(message_of(str(err)), file=sys.stderr)
        return 1
    deadline = now() + datetime.timedelta(seconds=limit)
    existing = {}
    if state_file and not dry_run:
        try:
            with open(state_file, encoding='utf-8') as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                existing = loaded
        except (OSError, ValueError):
            existing = {}
    existing_at = existing.get('at')
    at_text = existing_at if parse_time(existing_at) is not None else stamp(now())
    base_code = existing.get('code')
    base_action = existing.get('action')
    repositories_state = {}
    if isinstance(existing.get('repositories'), dict):
        repositories_state = dict(existing['repositories'])
    trust_box = {'trust': None}

    def write_after(done):
        if not state_file or dry_run:
            return True
        entries = repositories_state
        if done:
            active = set(repositories)
            entries = {name: entry for name, entry in repositories_state.items()
                       if name in active}
        document = {'at': at_text, 'code': base_code, 'action': base_action,
                    'summary': summary_line(repositories, repositories_state),
                    'done': done, 'repositories': entries}
        try:
            write_state(state_file, document)
        except (OSError, TypeError, ValueError) as err:
            print(message_of(str(err)), file=sys.stderr)
            return False
        return True

    with tempfile.TemporaryDirectory(prefix='settings-check-') as tmp:
        clone_ref = make_cloner(tmp)
        total = len(repositories)
        for index, repo in enumerate(repositories):
            last = index == total - 1
            previous = repositories_state.get(repo)
            if not isinstance(previous, dict):
                previous = {}
            previous_settings = (previous.get('settings')
                                 if isinstance(previous.get('settings'), dict) else {})
            previous_labels = (previous.get('labels')
                               if isinstance(previous.get('labels'), dict) else {})
            previous_repairs = (previous_labels.get('repairs')
                                if isinstance(previous_labels.get('repairs'), dict) else {})
            previous_request = previous_settings.get('request')
            previous_digest = previous_settings.get('pinned_digest')
            if now() >= deadline:
                repositories_state[repo] = {
                    'weekly': 'unread (limit)',
                    'settings': {'code': None, 'profile': None, 'differences': [],
                                 'main': None, 'drift': [], 'pinned_digest': previous_digest,
                                 'request': previous_request, 'unread': 'limit'},
                    'labels': {'code': None, 'state': 'unread (limit)',
                               'repairs': dict(previous_repairs)},
                }
                if not write_after(last):
                    return 1
                continue
            weekly_value, pin, skip_settings, settings_unread = None, None, False, None
            weekly_text = None
            try:
                weekly_text = gh('api',
                                 f'repos/{repo}/contents/.github/workflows/weekly.yml', '-H',
                                 'Accept: application/vnd.github.raw')
            except Failure as err:
                raw = str(err)
                if '404' in raw or 'Not Found' in raw:
                    weekly_value = 'none'
                else:
                    settings_unread = message_of(raw)
                    weekly_value = f'unread ({settings_unread})'
                    skip_settings = True
            if not skip_settings and weekly_text is not None:
                match = PIN.search(weekly_text)
                if match:
                    pin = match.group(1).lower()
                    weekly_value = f'pin {pin}'
                else:
                    weekly_value = 'none'
            members = []
            if not skip_settings:
                try:
                    cargo_text = gh('api', f'repos/{repo}/contents/Cargo.toml', '-H',
                                    'Accept: application/vnd.github.raw')
                except Failure as err:
                    raw = str(err)
                    if '404' in raw or 'Not Found' in raw:
                        cargo_text = None
                    else:
                        settings_unread = message_of(raw)
                        skip_settings = True
                        cargo_text = None
                if not skip_settings and cargo_text is not None:
                    try:
                        document = tomllib.loads(cargo_text)
                    except (tomllib.TOMLDecodeError, TypeError) as err:
                        settings_unread = message_of(str(err)) or 'Cargo.toml unreadable'
                        skip_settings = True
                    else:
                        workspace = (document.get('workspace')
                                     if isinstance(document, dict) else None)
                        raw_members = (workspace.get('members')
                                       if isinstance(workspace, dict) else None)
                        if raw_members is None:
                            members = []
                        elif (isinstance(raw_members, list)
                              and all(isinstance(member, str) for member in raw_members)):
                            members = raw_members
                        else:
                            settings_unread = 'Cargo.toml members malformed'
                            skip_settings = True
                if (not skip_settings
                        and any(any(mark in member for mark in '*?[')
                                for member in members)):
                    settings_unread = 'workspace glob'
                    skip_settings = True
            member_names = []
            if not skip_settings and len(members) >= 2:
                member_names = [member.rstrip('/').rsplit('/', 1)[-1]
                                for member in members]
            if skip_settings:
                settings_entry = {
                    'code': None, 'profile': None, 'differences': [], 'main': None,
                    'drift': [], 'pinned_digest': previous_digest,
                    'request': previous_request, 'unread': settings_unread}
            elif pin is not None:
                status, path_or_message, _commit = clone_ref(pin)
                if status == 'fail':
                    settings_entry = {
                        'code': None, 'profile': None, 'differences': [], 'main': None,
                        'drift': [], 'pinned_digest': previous_digest,
                        'request': previous_request, 'unread': path_or_message}
                else:
                    pinned = run_check(path_or_message, repo, member_names)
                    main_entry, drift = None, []
                    code, profile = pinned['code'], pinned['profile']
                    differences, unread = pinned['differences'], pinned['unread']
                    if differences:
                        main_status, main_path_or_message, _main_commit = clone_ref('main')
                        if main_status == 'fail':
                            main_reading = {
                                'code': None, 'profile': None, 'differences': [],
                                'unread': main_path_or_message, 'not_judged': False,
                                'stdout': '', 'stderr': ''}
                        else:
                            main_reading = run_check(main_path_or_message, repo, member_names)
                        main_entry = {'code': main_reading['code'],
                                      'differences': main_reading['differences']}
                        if main_reading['code'] == 1:
                            drift = [line for line in differences
                                     if line in main_reading['differences']]
                        if unread is None and main_reading['unread'] is not None:
                            unread = main_reading['unread']
                        if drift:
                            outcome = handle_request(
                                repo, drift, pin, pinned['stdout'], main_reading['code'],
                                main_reading['stdout'], previous_request, previous_digest,
                                dry_run, trust_box)
                            if outcome['unread'] is not None:
                                unread = outcome['unread']
                            request = outcome['request']
                            pinned_digest = outcome['pinned_digest']
                        elif unread is not None:
                            request, pinned_digest = previous_request, previous_digest
                        else:
                            request, pinned_digest = 'waiting for pin', None
                    elif unread is not None:
                        request, pinned_digest = previous_request, previous_digest
                    elif pinned['not_judged']:
                        request, pinned_digest = 'not judged', None
                    else:
                        request, pinned_digest = 'none', None
                    settings_entry = {
                        'code': code, 'profile': profile, 'differences': differences,
                        'main': main_entry, 'drift': drift, 'pinned_digest': pinned_digest,
                        'request': request, 'unread': unread}
            else:
                main_status, main_path_or_message, _main_commit = clone_ref('main')
                if main_status == 'fail':
                    settings_entry = {
                        'code': None, 'profile': None, 'differences': [], 'main': None,
                        'drift': [], 'pinned_digest': previous_digest,
                        'request': previous_request, 'unread': main_path_or_message}
                else:
                    main_reading = run_check(main_path_or_message, repo, member_names)
                    unread = main_reading['unread']
                    if unread is not None:
                        request, pinned_digest = previous_request, previous_digest
                    elif main_reading['not_judged']:
                        request, pinned_digest = 'not judged', None
                    else:
                        request, pinned_digest = 'none', None
                    settings_entry = {
                        'code': main_reading['code'], 'profile': main_reading['profile'],
                        'differences': main_reading['differences'], 'main': None, 'drift': [],
                        'pinned_digest': pinned_digest, 'request': request, 'unread': unread}
            main_status, main_path_or_message, _main_commit = clone_ref('main')
            if main_status == 'fail':
                labels_entry = labels_reading(repo, None, main_path_or_message, dry_run,
                                              previous_repairs)
            else:
                labels_entry = labels_reading(repo, main_path_or_message, None, dry_run,
                                              previous_repairs)
            repositories_state[repo] = {'weekly': weekly_value, 'settings': settings_entry,
                                        'labels': labels_entry}
            if not write_after(last):
                return 1
        if total == 0 and not write_after(True):
            return 1
    print(summary_line(repositories, repositories_state))
    return 0


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    if not argv or argv[0] != 'report':
        print(USAGE, file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--state')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--limit', default='3600')
    try:
        args = parser.parse_args(argv[1:])
    except SystemExit:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        limit = int(args.limit)
    except (TypeError, ValueError):
        print(USAGE, file=sys.stderr)
        return 2
    if limit < 1:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        return report(args.state, args.dry_run, limit)
    except Exception as err:
        print(message_of(str(err)) or type(err).__name__, file=sys.stderr)
        return 1


def selftest():
    ok = True
    violations = []
    saved_settings = globals()['settings']
    globals()['settings'] = {'trust': dict(config.DEFAULTS['trust'])}

    def expect(label, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f'settings_check.py selftest: {label}: got {got!r}, want {want!r}',
                  file=sys.stderr)

    class World:
        def __init__(self):
            self.org_repos = {'nifeos': ['nifeos/r\tfalse\ttrue\tfalse'],
                              'partsfoundry': []}
            self.org_fail = {}
            self.weekly = {}
            self.cargo = {}
            self.checks = {}
            self.issues = {}
            self.members = ['alice']
            self.members_fail = None
            self.create_number = 7
            self.create_fail = None
            self.comment_fail = None
            self.label_fail = None
            self.priority_fail = None
            self.label_dry = {}
            self.label_repair = {}
            self.git_fail_refs = set()
            self.git_attempts = {}
            self.checkouts = {}
            self.gh_calls = []
            self.writes = []
            self.check_calls = []
            self.label_calls = []
            self.git_calls = []
            self.violations = []
            self.hook = None
            self.clock = datetime.datetime(2027, 1, 2, 12, 0, 0,
                                           tzinfo=datetime.timezone.utc)

        def now(self):
            return self.clock

        def check_free(self, command, kwargs):
            if command[0] == 'gh':
                args = command[1:]
                if any('repo-owners' in str(part) for part in args) or any(
                        '/issues?' in str(part) and 'labels=' in str(part) for part in args):
                    self.violations.append(('lease read', args))
            if '--owner' in command:
                self.violations.append(('--owner', command))
            if len(command) > 1 and os.path.basename(str(command[1])) == 'label_repair.py':
                if '--no-lease' not in command:
                    self.violations.append(('label_repair options', command))

        def fake_run(self, command, **kwargs):
            if self.hook:
                self.hook(self, command, kwargs)
            self.check_free(command, kwargs)
            if command[0] == 'git':
                self.git_calls.append(command)
                if 'fetch' in command:
                    ref = command[-1]
                    target = kwargs.get('cwd')
                    self.checkouts[target] = ref
                    self.git_attempts[ref] = self.git_attempts.get(ref, 0) + 1
                    if ref in self.git_fail_refs:
                        return subprocess.CompletedProcess(command, 1, '', 'network down')
                    return subprocess.CompletedProcess(command, 0, '', '')
                if 'rev-parse' in command:
                    target = kwargs.get('cwd')
                    ref = self.checkouts.get(target, 'main')
                    sha = 'a' * 40 if ref == 'main' else ref
                    return subprocess.CompletedProcess(command, 0, sha + '\n', '')
                return subprocess.CompletedProcess(command, 0, '', '')
            if command[0] == 'gh':
                args = tuple(command[1:])
                self.gh_calls.append((args, kwargs.get('input')))
                if args[:2] == ('api', '--paginate') and len(args) >= 3:
                    path = args[2]
                    if path.startswith('orgs/') and '/repos?' in path:
                        org = path.split('/')[1]
                        if org in self.org_fail:
                            raise Failure(self.org_fail[org])
                        lines = self.org_repos.get(org, [])
                        return subprocess.CompletedProcess(
                            command, 0, ''.join(line + '\n' for line in lines), '')
                    if path.startswith('orgs/') and '/members?' in path:
                        if self.members_fail:
                            raise Failure(self.members_fail)
                        return subprocess.CompletedProcess(
                            command, 0, ''.join(login + '\n' for login in self.members), '')
                    match = re.fullmatch(
                        r'repos/([^/]+/[^/]+)/issues\?state=open&per_page=100', path)
                    if match:
                        value = self.issues.get(match.group(1), [])
                        if isinstance(value, BaseException):
                            raise value
                        if isinstance(value, str):
                            return subprocess.CompletedProcess(command, 0, value, '')
                        return subprocess.CompletedProcess(
                            command, 0, ''.join(json.dumps(item) + '\n' for item in value), '')
                if args[:1] == ('api',) and len(args) >= 2:
                    path = args[1]
                    match = re.fullmatch(
                        r'repos/([^/]+/[^/]+)/contents/\.github/workflows/weekly\.yml', path)
                    if match:
                        value = self.weekly.get(
                            match.group(1), Failure('gh: Not Found (HTTP 404)'))
                        if isinstance(value, BaseException):
                            raise value
                        return subprocess.CompletedProcess(command, 0, value, '')
                    match = re.fullmatch(r'repos/([^/]+/[^/]+)/contents/Cargo\.toml', path)
                    if match:
                        value = self.cargo.get(
                            match.group(1), Failure('gh: Not Found (HTTP 404)'))
                        if isinstance(value, BaseException):
                            raise value
                        return subprocess.CompletedProcess(command, 0, value, '')
                if len(args) >= 4 and args[:3] == ('api', '-X', 'POST'):
                    path = args[3]
                    if re.fullmatch(r'repos/[^/]+/[^/]+/issues', path):
                        if self.create_fail:
                            raise Failure(self.create_fail)
                        payload = json.loads(kwargs.get('input'))
                        self.writes.append(('create', path, payload))
                        number = self.create_number
                        self.create_number += 1
                        return subprocess.CompletedProcess(
                            command, 0, json.dumps({'number': number}), '')
                    match = re.fullmatch(r'repos/([^/]+/[^/]+)/issues/([0-9]+)/comments', path)
                    if match:
                        if self.comment_fail:
                            raise Failure(self.comment_fail)
                        payload = json.loads(kwargs.get('input'))
                        self.writes.append(('comment', path, payload))
                        return subprocess.CompletedProcess(command, 0, '{}', '')
                if args[:2] == ('label', 'create'):
                    if self.label_fail:
                        raise Failure(self.label_fail)
                    self.writes.append(('label', args[2], args[3:]))
                    return subprocess.CompletedProcess(command, 0, '', '')
                if args[:2] == ('api', 'graphql'):
                    if self.priority_fail:
                        raise Failure(self.priority_fail)
                    joined = ' '.join(str(part) for part in args)
                    if 'issue=' in joined:
                        values = {part.split('=', 1)[0]: part.split('=', 1)[1]
                                  for part in args if isinstance(part, str) and '=' in part}
                        self.writes.append(('priority', values.get('issue'),
                                            values.get('field'), values.get('option')))
                        return subprocess.CompletedProcess(command, 0, '{}', '')
                    answer = {'data': {'repository': {
                        'issue': {'id': 'ISSUE_ID', 'viewerCanSetFields': True,
                                  'issueType': None,
                                  'issueFieldValues': {'nodes': []}},
                        'owner': {
                            'issueFields': {'nodes': [
                                {'name': 'Priority', 'id': 'FIELD_ID',
                                 'options': [{'name': 'Medium', 'id': 'MEDIUM_ID'}]}]},
                            'issueTypes': {'nodes': []}}}}}
                    return subprocess.CompletedProcess(command, 0, json.dumps(answer), '')
                if args[:2] == ('issue', 'comment'):
                    if self.priority_fail:
                        raise Failure(self.priority_fail)
                    self.writes.append(('priority-comment', args[2], args[3:]))
                    return subprocess.CompletedProcess(command, 0, '', '')
                raise AssertionError(('gh', args))
            if len(command) > 1 and os.path.basename(str(command[1])) == 'check-settings':
                checkout = os.path.dirname(os.path.dirname(command[1]))
                ref = self.checkouts.get(checkout, 'main')
                if ref == 'main':
                    ref = 'a' * 40
                repo = command[2]
                self.check_calls.append((repo, ref, command, kwargs.get('timeout')))
                value = self.checks.get((repo, ref))
                if value is None:
                    value = (0, f'profile: published-crate\n==> check-settings: {repo} '
                                'matches the template\n', '')
                if callable(value):
                    value = value(command)
                if isinstance(value, BaseException):
                    raise value
                return subprocess.CompletedProcess(command, value[0], value[1], value[2])
            if len(command) > 1 and os.path.basename(str(command[1])) == 'label_repair.py':
                repo = command[2]
                dry = '--dry-run' in command
                self.label_calls.append((command, kwargs.get('timeout')))
                table = self.label_dry if dry else self.label_repair
                value = table.get(repo)
                if value is None:
                    value = (0, 'labels clean 2027-01-02T12:00Z\n', '')
                if callable(value):
                    value = value(command)
                if isinstance(value, BaseException):
                    raise value
                if isinstance(value, str):
                    value = (0, value, '')
                return subprocess.CompletedProcess(command, value[0], value[1], value[2])
            raise AssertionError(command)

    def run_world(world, state_path=None, dry=False, limit=None, extra=()):
        argv = ['report']
        if state_path is not None:
            argv += ['--state', state_path]
        if dry:
            argv += ['--dry-run']
        if limit is not None:
            argv += ['--limit', str(limit)]
        argv += list(extra)
        out, err = io.StringIO(), io.StringIO()
        saved_run, saved_now = run, now
        globals()['run'] = world.fake_run
        globals()['now'] = world.now
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(argv)
        finally:
            globals()['run'] = saved_run
            globals()['now'] = saved_now
        violations.extend(world.violations)
        return {'code': code, 'out': out.getvalue(), 'err': err.getvalue(),
                'last': last_line(out.getvalue()), 'world': world}

    def read_state(path):
        with open(path, encoding='utf-8') as handle:
            return json.load(handle)

    def write_initial(path, document):
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(document, handle)

    pin = 'b' * 40
    main_sha = 'a' * 40
    white, white_upper, gray = 'f' * 6, 'F' * 6, 'd' * 6
    keep_a, keep_b = '1' * 6, '2' * 6
    recorded_color = '12' * 3
    weekly_pin = (f'uses: partsfoundry/crate-workflows/.github/workflows/'
                  f'weekly.yml@{pin}\n')
    match_out = 'profile: published-crate\n==> check-settings: match\n'
    diff1 = 'ruleset "main": enforcement is evaluate'
    diff2 = 'topics: file says x, repository has y'
    diff3 = 'required check \'check / fmt\': no job in the most recent run reports it'
    pinned_out = (f'profile: published-crate\ncheck-settings: 2 difference(s):\n'
                  f'  - {diff1}\n  - {diff2}\n')
    main_out = (f'profile: published-crate\ncheck-settings: 3 difference(s):\n'
                f'  - {diff1}\n  - {diff2}\n  - {diff3}\n')
    drift = [diff1, diff2]
    digest = hashlib.sha256('\n'.join(drift).encode('utf-8')).hexdigest()

    def difference_world(**updates):
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.checks[('nifeos/r', pin)] = (1, pinned_out, '')
        world.checks[('nifeos/r', main_sha)] = (1, main_out, '')
        for key, value in updates.items():
            setattr(world, key, value)
        return world

    with tempfile.TemporaryDirectory() as tmp:
        # 1. active repository filtering and a malformed line
        world = World()
        world.org_repos = {
            'nifeos': ['nifeos/a\tfalse\ttrue\tfalse', 'nifeos/b\ttrue\ttrue\tfalse',
                       'nifeos/c\tfalse\tfalse\tfalse', 'nifeos/d\tfalse\ttrue\ttrue'],
            'partsfoundry': ['partsfoundry/e\tfalse\ttrue\tfalse']}
        state_path = os.path.join(tmp, 'active.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        expect('active repositories filtered',
               (result['code'], sorted(state['repositories']),
                result['last']),
               (0, ['nifeos/a', 'partsfoundry/e'],
                '2 repositories, 0 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 0 unread'))
        world = World()
        world.org_repos = {'nifeos': ['not a line'], 'partsfoundry': []}
        result = run_world(world)
        expect('malformed repository line fails',
               (result['code'], 'malformed repository line' in result['err']), (1, True))
        world = World()
        world.org_fail = {'nifeos': 'gh: HTTP 500'}
        result = run_world(world)
        expect('failed repository list fails',
               (result['code'], 'HTTP 500' in result['err']), (1, True))

        # 2. settings difference with no open request
        world = difference_world()
        state_path = os.path.join(tmp, 'open.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        creates = [write for write in world.writes if write[0] == 'create']
        labels = [write for write in world.writes if write[0] == 'label']
        body = creates[0][2]['body'] if creates else ''
        expect('a difference opens an issue',
               (result['code'], settings['request'], settings['drift'],
                settings['pinned_digest'], settings['unread'], settings['main'],
                len(creates), creates[0][2]['title'] if creates else None,
                creates[0][2]['labels'] if creates else None,
                len(labels), labels[0][1] if labels else None,
                all(section in body for section in (
                    '### Customer', '### Driver', '### Scope', '### Acceptance',
                    '### Dependencies', '### Details')),
                '### The engineer' in body,
                f'```\n{pinned_out.rstrip()}\n```' in body,
                f'```\n{main_out.rstrip()}\n```' in body,
                'open issue nifeos/r#7' in result['out'],
                result['last']),
               (0, 'opened nifeos/r#7', drift, digest, None,
                {'code': 1, 'differences': [diff1, diff2, diff3]},
                1, 'Settings request: ruleset "main", topics', ['needs-settings'],
                1, 'needs-settings', True, False, True, True, True,
                '1 repositories, 1 settings differences, 1 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 0 unread'))

        # a created issue gets medium priority
        world = difference_world()
        state_path = os.path.join(tmp, 'priority.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        priority = [write for write in world.writes if write[0] == 'priority']
        priority_comments = [write for write in world.writes
                             if write[0] == 'priority-comment']
        expect('a created issue gets medium priority',
               (settings['request'], settings['pinned_digest'], priority,
                len(priority_comments),
                priority_comments[0][2][-1] if priority_comments else None),
               ('opened nifeos/r#7', digest,
                [('priority', 'ISSUE_ID', 'FIELD_ID', 'MEDIUM_ID')], 1,
                'Priority set to medium: Settings request opened by the pass settings check'))

        # a failed priority write keeps the opened request and prints it
        world = difference_world()
        world.priority_fail = 'priority write refused'
        state_path = os.path.join(tmp, 'priority-fail.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        expect('a failed priority write keeps the opened request and prints it',
               (settings['request'], settings['pinned_digest'], settings['unread'],
                'priority not set nifeos/r#7: priority write refused' in result['out'],
                len([write for write in world.writes if write[0] == 'create'])),
               ('opened nifeos/r#7', digest, None, True, 1))

        # 3. a difference with an open trusted issue comments on it
        world = difference_world()
        world.issues['nifeos/r'] = [
            {'number': 2, 'title': 'Settings request: old', 'body': '', 'login': 'mallory',
             'pull_request': False},
            {'number': 3, 'title': 'Settings request: pull', 'body': '', 'login': 'alice',
             'pull_request': True},
            {'number': 5, 'title': 'Settings request: current', 'body': '', 'login': 'alice',
             'pull_request': False}]
        state_path = os.path.join(tmp, 'named.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        comments = [write for write in world.writes if write[0] == 'comment']
        expect('a difference names an open trusted issue',
               (result['code'], state['repositories']['nifeos/r']['settings']['request'],
                len(comments), comments[0][1] if comments else None,
                len([write for write in world.writes if write[0] == 'create']),
                f'```\n{pinned_out.rstrip()}\n```' in (comments[0][2]['body'] if comments else ''),
                f'```\n{main_out.rstrip()}\n```' in (comments[0][2]['body'] if comments else ''),
                'name issue nifeos/r#5' in result['out']),
               (0, 'named nifeos/r#5', 1, 'repos/nifeos/r/issues/5/comments', 0, True, True,
                True))

        # 4. the same open issue and digest makes no comment, opened counts too,
        #    an unread run keeps the previous values, and a drift beside an unread line
        #    opens once and comments nothing
        world = difference_world()
        world.issues['nifeos/r'] = [
            {'number': 5, 'title': 'Settings request: current', 'body': '', 'login': 'alice',
             'pull_request': False}]
        state_path = os.path.join(tmp, 'repeat.json')
        previous_entry = {'weekly': f'pin {pin}',
                          'settings': {'request': 'named nifeos/r#5',
                                       'pinned_digest': digest},
                          'labels': {'code': 0, 'state': 'clean', 'repairs': {}}}
        for previous_request in ('named nifeos/r#5', 'opened nifeos/r#5'):
            entry = json.loads(json.dumps(previous_entry))
            entry['settings']['request'] = previous_request
            write_initial(state_path, {'at': '2027-01-02T10:00:00Z', 'code': 0,
                                       'action': 'started', 'summary': None, 'done': False,
                                       'repositories': {'nifeos/r': entry}})
            world = difference_world()
            world.issues['nifeos/r'] = [
                {'number': 5, 'title': 'Settings request: current', 'body': '', 'login': 'alice',
                 'pull_request': False}]
            result = run_world(world, state_path)
            state = read_state(state_path)
            expect(f'same digest and previous {previous_request} comments nothing',
                   (state['repositories']['nifeos/r']['settings']['request'],
                    state['repositories']['nifeos/r']['settings']['pinned_digest'],
                    [write for write in world.writes if write[0] == 'comment']),
                   ('named nifeos/r#5', digest, []))

        # an unread run in between keeps request and digest, then the next run comments nothing
        write_initial(state_path, {'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started',
                                   'summary': None, 'done': False,
                                   'repositories': {'nifeos/r': previous_entry}})
        world = difference_world()
        world.issues['nifeos/r'] = [
            {'number': 5, 'title': 'Settings request: current', 'body': '', 'login': 'alice',
             'pull_request': False}]
        world.checks[('nifeos/r', pin)] = (
            1, 'profile: published-crate\ncheck-settings: 1 difference(s):\n'
               '  - security/secret_scanning unreadable: HTTP 500\n', '')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        expect('an unread run keeps request and digest',
               (settings['request'], settings['pinned_digest'], settings['unread'],
                [write for write in world.writes if write[0] == 'comment']),
               ('named nifeos/r#5', digest, 'security/secret_scanning unreadable: HTTP 500', []))
        world = difference_world()
        world.issues['nifeos/r'] = [
            {'number': 5, 'title': 'Settings request: current', 'body': '', 'login': 'alice',
             'pull_request': False}]
        result = run_world(world, state_path)
        expect('the next successful run with the same digest comments nothing',
               ([write for write in world.writes if write[0] == 'comment'],),
               ([],))

        # a drift beside an unread line, run twice, opens once and comments nothing
        state_path = os.path.join(tmp, 'unread-drift.json')
        unread_pinned = (f'profile: published-crate\ncheck-settings: 2 difference(s):\n'
                         f'  - {diff1}\n'
                         f'  - security/secret_scanning unreadable: HTTP 500\n')
        unread_main = (f'profile: published-crate\ncheck-settings: 2 difference(s):\n'
                       f'  - {diff1}\n'
                       f'  - security/secret_scanning unreadable: HTTP 500\n')
        world = difference_world()
        world.checks[('nifeos/r', pin)] = (1, unread_pinned, '')
        world.checks[('nifeos/r', main_sha)] = (1, unread_main, '')
        result = run_world(world, state_path)
        first_writes = list(world.writes)
        first_state = read_state(state_path)
        world = difference_world()
        world.checks[('nifeos/r', pin)] = (1, unread_pinned, '')
        world.checks[('nifeos/r', main_sha)] = (1, unread_main, '')
        world.issues['nifeos/r'] = [
            {'number': 7, 'title': 'Settings request: ruleset "main"', 'body': '',
             'login': 'alice', 'pull_request': False}]
        result = run_world(world, state_path)
        second_writes = list(world.writes)
        second_state = read_state(state_path)
        expect('a drift beside an unread line opens once and comments nothing',
               (first_state['repositories']['nifeos/r']['settings']['request'],
                first_state['repositories']['nifeos/r']['settings']['unread'],
                len([write for write in first_writes if write[0] == 'create']),
                len([write for write in first_writes if write[0] == 'comment']),
                second_writes,
                second_state['repositories']['nifeos/r']['settings']['request']),
               ('opened nifeos/r#7', 'security/secret_scanning unreadable: HTTP 500', 1, 0, [],
                'named nifeos/r#7'))

        # 5. a difference only at the pin, with main clean
        world = difference_world()
        world.checks[('nifeos/r', main_sha)] = (0, match_out, '')
        state_path = os.path.join(tmp, 'waiting.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        expect('a difference only at the pin waits for the pin',
               (settings['request'], settings['drift'], settings['differences'],
                settings['pinned_digest'], settings['unread'], world.writes, result['last']),
               ('waiting for pin', [], [diff1, diff2], None, None, [],
                '1 repositories, 1 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 0 unread'))

        # 6. no pin with differences at main
        world = World()
        world.checks[('nifeos/r', main_sha)] = (1, main_out, '')
        state_path = os.path.join(tmp, 'no-pin.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        expect('no pin with differences at main',
               (settings['request'], settings['differences'], settings['main'],
                settings['unread'], world.writes, result['last']),
               ('none', [diff1, diff2, diff3], None, None, [],
                '1 repositories, 1 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 0 unread'))

        # 7. labels
        label_plan = ('labels to repair 2027-01-02T12:00Z: help wanted (e5e5e5 to ffffff), '
                      'blocked (by) (created dddddd), triaged (description)')
        label_fixed = ('labels repaired 2027-01-02T12:00Z: help wanted (e5e5e5 to ffffff), '
                       'blocked (by) (created dddddd), triaged (description)')
        world = World()
        world.label_dry['nifeos/r'] = label_plan + '\n'
        world.label_repair['nifeos/r'] = label_fixed + '\n'
        state_path = os.path.join(tmp, 'labels.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        labels = state['repositories']['nifeos/r']['labels']
        main_dir = next(path for path, ref in world.checkouts.items() if ref == 'main')
        expect('a label difference repairs and records colors',
               (result['code'], labels['state'], labels['code'], labels['repairs'],
                len(world.label_calls),
                [call[0] for call in world.label_calls],
                [call[1] for call in world.label_calls],
                'label repair nifeos/r:' in result['out'],
                result['last']),
               (0, f'repaired: {label_fixed.split(": ", 1)[1]}', 0,
                {'help wanted': {'color': white, 'at': '2027-01-02'},
                 'blocked (by)': {'color': gray, 'at': '2027-01-02'}},
                2,
                [[sys.executable, LABEL_REPAIR, 'nifeos/r', '--no-lease', '--checkout',
                  main_dir, '--dry-run'],
                 [sys.executable, LABEL_REPAIR, 'nifeos/r', '--no-lease', '--checkout',
                  main_dir]],
                [120, 300], True,
                '1 repositories, 0 settings differences, 0 requests opened, 0 requests named, '
                '1 label repairs, 0 labels to repair, 0 unread'))

        # the same planned color as recorded runs only the dry run
        world = World()
        world.label_dry['nifeos/r'] = label_plan + '\n'
        state_path = os.path.join(tmp, 'labels-recorded.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {'nifeos/r': {
                'weekly': 'none', 'settings': {'request': None, 'pinned_digest': None},
                'labels': {'code': 0, 'state': 'clean',
                           'repairs': {'help wanted': {'color': white_upper,
                                                       'at': '2027-01-01'}}}}}})
        result = run_world(world, state_path)
        state = read_state(state_path)
        labels = state['repositories']['nifeos/r']['labels']
        expect('a label recorded at the planned color is only named',
               (len(world.label_calls), labels['state'],
                labels['repairs']['help wanted'],
                'label difference nifeos/r: help wanted (e5e5e5 to ffffff), '
                'blocked (by) (created dddddd), triaged (description)' in result['out'],
                result['last']),
               (1, f'to repair: {label_plan.split(": ", 1)[1]}',
                {'color': white_upper, 'at': '2027-01-01'}, True,
                '1 repositories, 0 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 1 labels to repair, 0 unread'))

        # a description-only plan repairs despite the record
        world = World()
        world.label_dry['nifeos/r'] = 'labels to repair 2027-01-02T12:00Z: triaged (description)\n'
        world.label_repair['nifeos/r'] = ('labels repaired 2027-01-02T12:00Z: '
                                          'triaged (description)\n')
        state_path = os.path.join(tmp, 'labels-description.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {'nifeos/r': {
                'weekly': 'none', 'settings': {'request': None, 'pinned_digest': None},
                'labels': {'code': 0, 'state': 'clean',
                           'repairs': {'triaged': {'color': recorded_color,
                                                   'at': '2027-01-01'}}}}}})
        result = run_world(world, state_path)
        state = read_state(state_path)
        labels = state['repositories']['nifeos/r']['labels']
        expect('a description-only plan repairs despite the record',
               (len(world.label_calls), labels['state'], labels['repairs']),
               (2, 'repaired: triaged (description)',
                {'triaged': {'color': recorded_color, 'at': '2027-01-01'}}))

        # a failed repair is unread and changes no repairs
        world = World()
        world.label_dry['nifeos/r'] = 'labels to repair 2027-01-02T12:00Z: x (created 111111)\n'
        world.label_repair['nifeos/r'] = (1, '', 'label_repair.py: failed\n')
        state_path = os.path.join(tmp, 'labels-failed.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {'nifeos/r': {
                'weekly': 'none', 'settings': {'request': None, 'pinned_digest': None},
                'labels': {'code': 0, 'state': 'clean',
                           'repairs': {'old': {'color': keep_b, 'at': '2027-01-01'}}}}}})
        result = run_world(world, state_path)
        state = read_state(state_path)
        labels = state['repositories']['nifeos/r']['labels']
        expect('a failed repair is unread and changes no repairs',
               (labels['state'], labels['code'], labels['repairs']),
               ('unread (repair: 1)', 1,
                {'old': {'color': keep_b, 'at': '2027-01-01'}}))

        # an unclassified repository is not judged, not unread
        world = World()
        world.label_dry['nifeos/r'] = (
            1, '', 'apply-settings: nifeos/r is unclassified: this template does not judge it\n')
        state_path = os.path.join(tmp, 'labels-unclassified.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        labels = state['repositories']['nifeos/r']['labels']
        expect('an unclassified labels reading is not judged',
               (labels['state'], labels['code'], labels['repairs'], len(world.label_calls),
                world.writes, result['last']),
               ('not judged: unclassified', 0, {}, 1, [],
                '1 repositories, 0 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 0 unread'))

        # a dry-run answer starting labels repaired is unknown and changes no repairs
        world = World()
        world.label_dry['nifeos/r'] = 'labels repaired 2027-01-02T12:00Z: x (created 111111)\n'
        state_path = os.path.join(tmp, 'labels-dry-repaired.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {'nifeos/r': {
                'weekly': 'none', 'settings': {'request': None, 'pinned_digest': None},
                'labels': {'code': 0, 'state': 'clean',
                           'repairs': {'old': {'color': keep_b, 'at': '2027-01-01'}}}}}})
        result = run_world(world, state_path)
        state = read_state(state_path)
        labels = state['repositories']['nifeos/r']['labels']
        expect('a dry run answering labels repaired is unknown and changes no repairs',
               (labels['state'], labels['code'], labels['repairs'], len(world.label_calls),
                'label repair nifeos/r' in result['out']),
               ('unread (unknown answer)', 0,
                {'old': {'color': keep_b, 'at': '2027-01-01'}}, 1, False))

        # 8. workspace members and a glob
        world = World()
        world.cargo['nifeos/r'] = (
            '[workspace]\nmembers = ["ext4/ext4_server", "ext4/rsext4_volume/"]\n')
        result = run_world(world)
        expect('workspace members are passed',
               (result['code'], world.check_calls[0][2][3:] if world.check_calls else None),
               (0, ['--member', 'ext4_server', '--member', 'rsext4_volume']))
        world = World()
        world.cargo['nifeos/r'] = '[workspace]\nmembers = ["crates/one/"]\n'
        result = run_world(world)
        expect('a single member workspace passes no --member',
               (result['code'], world.check_calls[0][2][3:] if world.check_calls else None),
               (0, []))
        world = World()
        world.cargo['nifeos/r'] = '[workspace]\nmembers = ["crates/*"]\n'
        state_path = os.path.join(tmp, 'glob.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        expect('a workspace glob records unread and opens no request',
               (settings['unread'], settings['request'], world.check_calls, world.writes,
                result['last']),
               ('workspace glob', None, [], [],
                '1 repositories, 0 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 1 unread'))

        # 9. exit 2 and not judged
        for index, (label, response, want) in enumerate([
                ('exit 2 unclassified is not judged',
                 (2, '', 'check-settings: nifeos/r is unclassified: no kind\n'),
                 ('not judged', None, 2)),
                ('not judged by this template output is not judged',
                 (0, 'profile: p\ncheck-settings: nifeos/r is not judged by this template '
                     '(profile: p)\n', ''),
                 ('not judged', None, 0)),
                ('exit 2 without unclassified is unread',
                 (2, '', 'check-settings: boom\n'),
                 (None, 'check-settings: boom', 2))]):
            world = World()
            world.checks[('nifeos/r', main_sha)] = response
            state_path = os.path.join(tmp, f'exit2-{index}.json')
            result = run_world(world, state_path)
            state = read_state(state_path)
            settings = state['repositories']['nifeos/r']['settings']
            expect(label, (settings['request'], settings['unread'], settings['code'],
                           world.writes),
                   (want[0], want[1], want[2], []))

        # 10. dry run writes nothing and bad usage
        world = difference_world()
        world.label_dry['nifeos/r'] = label_plan + '\n'
        state_path = os.path.join(tmp, 'dry.json')
        result = run_world(world, state_path, dry=True)
        expect('dry run writes nothing and says what it would do',
               (result['code'], world.writes, os.path.exists(state_path),
                len(world.label_calls),
                all('--dry-run' in call[0] for call in world.label_calls),
                'would open issue nifeos/r' in result['out'],
                'would repair labels nifeos/r:' in result['out'],
                any(line.startswith('open issue ') for line in result['out'].splitlines())),
               (0, [], False, 1, True, True, True, False))
        usage = []
        for argv in (['report', '--limit', '0'], ['report', '--limit', 'x'],
                     ['report', '--limit', '-1'], ['bogus'], []):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(argv)
            usage.append((code, USAGE in err.getvalue()))
        expect('bad usage exits 2 with USAGE', usage, [(2, True)] * 5)

        # 12. label lines are dropped
        world = difference_world()
        label_only = ('profile: published-crate\ncheck-settings: 1 difference(s):\n'
                      '  - label needs-settings: missing\n')
        world.checks[('nifeos/r', pin)] = (1, label_only, '')
        state_path = os.path.join(tmp, 'label-line.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        settings = state['repositories']['nifeos/r']['settings']
        expect('a label difference opens and comments nothing',
               (settings['request'], settings['differences'], world.writes,
                [call[1] for call in world.check_calls]),
               ('none', [], [], [pin]))

        # 13. failed reads
        world = difference_world()
        conflict = ('profile: published-crate\ncheck-settings: 1 difference(s):\n'
                    '  - actions allowlist unreadable: gh: Conflict (HTTP 409) (Conflict)\n')
        world.checks[('nifeos/r', pin)] = (1, conflict, '')
        state_path = os.path.join(tmp, 'conflict.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('a conflict on the actions allowlist is dropped',
               (settings['differences'], settings['unread'], settings['request']),
               ([], None, 'none'))
        world = difference_world()
        env_line = 'rulesets unreadable: environment crates-io: gh: Not Found (HTTP 404)'
        desc_line = 'metadata.description: gh: Not Found (HTTP 404)'
        exception_out = (f'profile: published-crate\ncheck-settings: 2 difference(s):\n'
                         f'  - {env_line}\n  - {desc_line}\n')
        world.checks[('nifeos/r', pin)] = (1, exception_out, '')
        world.checks[('nifeos/r', main_sha)] = (0, match_out, '')
        state_path = os.path.join(tmp, 'exceptions.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('environment and description 404 lines are differences',
               (settings['differences'], settings['unread'], settings['request']),
               ([env_line, desc_line], None, 'waiting for pin'))
        world = difference_world()
        failed_out = ('profile: published-crate\ncheck-settings: 2 difference(s):\n'
                      '  - security/secret_scanning unreadable: HTTP 500\n'
                      '  - rulesets unreadable: HTTP 500\n')
        world.checks[('nifeos/r', pin)] = (1, failed_out, '')
        state_path = os.path.join(tmp, 'failed-read.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('failed reads make the reading unread',
               (settings['differences'], settings['unread'],
                settings['unread'].startswith('security/secret_scanning unreadable')),
               ([], 'security/secret_scanning unreadable: HTTP 500', True))
        world = difference_world()
        drift_failed = (f'profile: published-crate\ncheck-settings: 2 difference(s):\n'
                        f'  - {diff1}\n  - security/secret_scanning unreadable: HTTP 500\n')
        world.checks[('nifeos/r', pin)] = (1, drift_failed, '')
        world.checks[('nifeos/r', main_sha)] = (1, drift_failed, '')
        state_path = os.path.join(tmp, 'drift-failed.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('a real drift beside a failed read opens a request',
               (settings['request'], settings['unread'],
                len([write for write in world.writes if write[0] == 'create'])),
               ('opened nifeos/r#7', 'security/secret_scanning unreadable: HTTP 500', 1))
        world = difference_world()
        world.checks[('nifeos/r', pin)] = (1, failed_out, '')
        state_path = os.path.join(tmp, 'failed-prev.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {'nifeos/r': {
                'weekly': f'pin {pin}',
                'settings': {'request': 'named nifeos/r#5', 'pinned_digest': 'old'},
                'labels': {'code': 0, 'state': 'clean', 'repairs': {}}}}})
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('an unread reading keeps previous request and digest',
               (settings['request'], settings['pinned_digest'], settings['unread'],
                world.writes),
               ('named nifeos/r#5', 'old', 'security/secret_scanning unreadable: HTTP 500', []))

        # 14. --limit stops starting readings
        world = World()
        world.org_repos['nifeos'] = ['nifeos/a\tfalse\ttrue\tfalse',
                                     'nifeos/b\tfalse\ttrue\tfalse']
        state_path = os.path.join(tmp, 'limit.json')

        def limit_hook(w, command, _kwargs):
            if (len(command) > 1
                    and os.path.basename(str(command[1])) == 'label_repair.py'
                    and command[2] == 'nifeos/a'):
                w.clock = datetime.datetime(2027, 1, 2, 12, 0, 20,
                                            tzinfo=datetime.timezone.utc)

        world.hook = limit_hook
        result = run_world(world, state_path, limit=10)
        state = read_state(state_path)
        skipped = state['repositories'].get('nifeos/b', {})
        weekly_b_calls = [call for call in world.gh_calls
                          if 'nifeos/b' in ' '.join(str(part) for part in call[0])
                          and '/contents/' in ' '.join(str(part) for part in call[0])]
        expect('--limit stops and records the rest unread',
               (result['code'], skipped.get('weekly'),
                skipped.get('settings', {}).get('unread'),
                skipped.get('labels', {}).get('state'),
                skipped.get('labels', {}).get('code'),
                state['done'], weekly_b_calls,
                result['last'] == state['summary'],
                result['last']),
               (0, 'unread (limit)', 'limit', 'unread (limit)', None, True, [],
                True,
                '2 repositories, 0 settings differences, 0 requests opened, 0 requests named, '
                '0 label repairs, 0 labels to repair, 1 unread'))

        # 15. state written after each repository, keeping previous entries and repairs
        world = World()
        world.org_repos['nifeos'] = ['nifeos/a\tfalse\ttrue\tfalse',
                                     'nifeos/b\tfalse\ttrue\tfalse']
        state_path = os.path.join(tmp, 'each.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {
                'nifeos/a': {'weekly': 'none',
                             'settings': {'request': 'named nifeos/a#1',
                                          'pinned_digest': 'old-a'},
                             'labels': {'code': 0, 'state': 'clean',
                                        'repairs': {'keep': {'color': keep_a,
                                                             'at': '2027-01-01'}}}},
                'nifeos/b': {'weekly': 'none',
                             'settings': {'request': 'named nifeos/b#2',
                                          'pinned_digest': 'old-b'},
                             'labels': {'code': 0, 'state': 'clean',
                                        'repairs': {'keepb': {'color': keep_b,
                                                              'at': '2027-01-01'}}}}}})
        mid = []

        def each_hook(w, command, _kwargs):
            if (not mid and len(command) > 1
                    and os.path.basename(str(command[1])) == 'check-settings'
                    and command[2] == 'nifeos/b'):
                mid.append(read_state(state_path))

        world.hook = each_hook
        result = run_world(world, state_path)
        state = read_state(state_path)
        mid_state = mid[0] if mid else {}
        expect('state is written after each repository',
               (mid_state.get('done'), mid_state.get('at'),
                mid_state.get('repositories', {}).get('nifeos/a', {})
                .get('labels', {}).get('repairs'),
                mid_state.get('repositories', {}).get('nifeos/b', {})
                .get('settings', {}).get('request'),
                state.get('done'), state.get('at'),
                state.get('repositories', {}).get('nifeos/a', {})
                .get('labels', {}).get('repairs'),
                state.get('repositories', {}).get('nifeos/b', {})
                .get('labels', {}).get('repairs'),
                result['last'] == state.get('summary')),
               (False, '2027-01-02T10:00:00Z',
                {'keep': {'color': keep_a, 'at': '2027-01-01'}},
                'named nifeos/b#2', True, '2027-01-02T10:00:00Z',
                {'keep': {'color': keep_a, 'at': '2027-01-01'}},
                {'keepb': {'color': keep_b, 'at': '2027-01-01'}}, True))

        # 16. per-member jobs without --member are unread and open nothing
        member_line = ("required check 'check / fmt': no job in the most recent run of workflow "
                       "'ci.yml' reports it; that run reports check-linux / fmt")
        member_out = (f'profile: published-crate\ncheck-settings: 1 difference(s):\n'
                      f'  - {member_line}\n')
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.checks[('nifeos/r', pin)] = (1, member_out, '')
        state_path = os.path.join(tmp, 'member-jobs.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {'nifeos/r': {
                'weekly': f'pin {pin}',
                'settings': {'request': 'named nifeos/r#5', 'pinned_digest': 'old'},
                'labels': {'code': 0, 'state': 'clean', 'repairs': {}}}}})
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('per-member jobs without --member are unread and open nothing',
               (result['code'], settings['unread'], settings['differences'],
                settings['request'], settings['pinned_digest'], world.writes,
                [call[1] for call in world.check_calls]),
               (0, 'member jobs without --member', [], 'named nifeos/r#5', 'old', [], [pin]))

        # the same line with --member passed is an ordinary difference
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.cargo['nifeos/r'] = '[workspace]\nmembers = ["pkg_a", "pkg_b"]\n'
        world.checks[('nifeos/r', pin)] = (1, member_out, '')
        world.checks[('nifeos/r', main_sha)] = (1, member_out, '')
        state_path = os.path.join(tmp, 'member-jobs-member.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('per-member jobs line with --member is an ordinary difference',
               (settings['unread'], settings['differences'], settings['request'],
                len([write for write in world.writes if write[0] == 'create']),
                all('--member' in call[2] for call in world.check_calls)),
               (None, [member_line], 'opened nifeos/r#7', 1, True))

        # a report naming other jobs is an ordinary difference
        other_line = ("required check 'check / fmt': no job in the most recent run of workflow "
                      "'ci.yml' reports it; that run reports other-linux / fmt")
        other_out = (f'profile: published-crate\ncheck-settings: 1 difference(s):\n'
                     f'  - {other_line}\n')
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.checks[('nifeos/r', pin)] = (1, other_out, '')
        world.checks[('nifeos/r', main_sha)] = (1, other_out, '')
        state_path = os.path.join(tmp, 'member-jobs-other.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('a report naming other jobs is an ordinary difference',
               (settings['unread'], settings['differences'], settings['request'],
                len([write for write in world.writes if write[0] == 'create'])),
               (None, [other_line], 'opened nifeos/r#7', 1))

        # the live required checks differ line without --member is unread
        live_line = ('ruleset "main": required checks differ; missing '
                     "['check / fmt', 'check / clippy', 'check / test (32-bit)', "
                     "'check / test [linux]'], extra ['check-ext4_server / fmt', "
                     "'check-ext4_server / clippy', 'check-rsext4_volume / test (32-bit)', "
                     "'check-rsext4_volume / test [linux]']")
        live_out = (f'profile: published-crate\ncheck-settings: 1 difference(s):\n'
                    f'  - {live_line}\n')
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.checks[('nifeos/r', pin)] = (1, live_out, '')
        state_path = os.path.join(tmp, 'member-jobs-live.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('the live required checks differ line without --member is unread',
               (result['code'], settings['unread'], settings['differences'],
                settings['request'], world.writes,
                [call[1] for call in world.check_calls]),
               (0, 'member jobs without --member', [], None, [], [pin]))

        # the live line beside a no-jobs required check line without --member is unread
        live_no_jobs_line = ("required check 'check / fmt': no job in the most recent run of "
                             "workflow 'ci.yml' reports it; that run reports no jobs")
        live_no_jobs_out = (f'profile: published-crate\ncheck-settings: 2 difference(s):\n'
                            f'  - {live_line}\n  - {live_no_jobs_line}\n')
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.checks[('nifeos/r', pin)] = (1, live_no_jobs_out, '')
        state_path = os.path.join(tmp, 'member-jobs-live-no-jobs.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('the live required checks differ line with a no-jobs line is unread',
               (result['code'], settings['unread'], settings['differences'],
                settings['request'], world.writes,
                [call[1] for call in world.check_calls]),
               (0, 'member jobs without --member', [], None, [], [pin]))

        # a report with no jobs is an ordinary difference
        no_jobs_line = ("required check 'check / fmt': no job in the most recent run of "
                        "workflow 'ci.yml' reports it; that run reports no jobs")
        no_jobs_out = (f'profile: published-crate\ncheck-settings: 1 difference(s):\n'
                       f'  - {no_jobs_line}\n')
        world = World()
        world.weekly['nifeos/r'] = weekly_pin
        world.checks[('nifeos/r', pin)] = (1, no_jobs_out, '')
        world.checks[('nifeos/r', main_sha)] = (1, no_jobs_out, '')
        state_path = os.path.join(tmp, 'member-jobs-no-jobs.json')
        result = run_world(world, state_path)
        settings = read_state(state_path)['repositories']['nifeos/r']['settings']
        expect('a report with no jobs is an ordinary difference',
               (settings['unread'], settings['differences'], settings['request'],
                len([write for write in world.writes if write[0] == 'create'])),
               (None, [no_jobs_line], 'opened nifeos/r#7', 1))

        # a failed clone is not retried in the same run
        world = World()
        world.org_repos['nifeos'] = ['nifeos/a\tfalse\ttrue\tfalse',
                                     'nifeos/b\tfalse\ttrue\tfalse']
        world.weekly['nifeos/a'] = weekly_pin
        world.weekly['nifeos/b'] = weekly_pin
        world.git_fail_refs = {pin}
        state_path = os.path.join(tmp, 'clone-fail.json')
        result = run_world(world, state_path)
        state = read_state(state_path)
        expect('a failed clone is recorded unread and not retried',
               (result['code'], world.git_attempts.get(pin),
                state['repositories']['nifeos/a']['settings']['unread'],
                state['repositories']['nifeos/b']['settings']['unread'],
                world.writes),
               (0, 3, 'network down', 'network down', []))

        # the last write keeps only active repositories; earlier writes keep old entries
        world = World()
        world.org_repos['nifeos'] = ['nifeos/a\tfalse\ttrue\tfalse',
                                     'nifeos/b\tfalse\ttrue\tfalse']
        state_path = os.path.join(tmp, 'active-only.json')
        write_initial(state_path, {
            'at': '2027-01-02T10:00:00Z', 'code': 0, 'action': 'started', 'summary': None,
            'done': False, 'repositories': {
                'nifeos/a': {'weekly': 'none', 'settings': {}, 'labels': {}},
                'nifeos/old': {'weekly': 'none',
                               'settings': {'request': 'named nifeos/old#1',
                                            'pinned_digest': 'old'},
                               'labels': {'code': 0, 'state': 'clean', 'repairs': {}}}}})
        mid = []

        def active_hook(w, command, _kwargs):
            if (not mid and len(command) > 1
                    and os.path.basename(str(command[1])) == 'check-settings'
                    and command[2] == 'nifeos/b'):
                mid.append(read_state(state_path))

        world.hook = active_hook
        result = run_world(world, state_path)
        state = read_state(state_path)
        mid_state = mid[0] if mid else {}
        expect('the last write keeps only active repositories',
               (sorted(mid_state.get('repositories', {})),
                sorted(state.get('repositories', {})), state.get('done')),
               (['nifeos/a', 'nifeos/old'], ['nifeos/a', 'nifeos/b'], True))

        # a failed state write returns 1
        world = World()
        result = run_world(world, os.path.join(tmp, 'missing', 'settings.json'))
        expect('a failed state write returns 1', result['code'], 1)

    expect('every case read no lease and used no --owner', violations, [])
    globals()['settings'] = saved_settings
    if not ok:
        return 1
    print('settings_check.py selftest: cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
