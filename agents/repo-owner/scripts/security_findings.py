#!/usr/bin/env python3
"""Report open security reports and alerts across both organizations, and keep their findings.

    security_findings.py check
    security_findings.py --selftest

The check reads every repository of the configured organizations for security advisories in
`draft` or `triage` and for open code scanning, Dependabot and secret scanning alerts. A source
that is off or cannot be read is named as unread and is never counted as none. One rule holds for
every finding, our own as well as one that somebody else reports: it is private until its fix has
merged, no public branch, issue, pull request or ledger line speaks of it before that, and the
report itself is the item in the queue, not a copy of it.

A finding is covered by an open issue or open pull request in the same repository whose body links
it and whose author is trusted, and a Dependabot alert is also covered by an open pull request by
`dependabot[bot]` that carries its advisory identifier. A finding whose linked issue is closed as
done by a trusted author, or whose fix pull request has merged (a merged pull request by a trusted
author whose body links it, or a merged pull request by `dependabot[bot]` that carries its advisory
identifier), is named `close`. A finding not covered and not ready to close is named `report`, the
report itself being the item in the queue. A secret scanning alert is named `calef` and never for a
report or an issue. A line names only the action, repository, number, severity and link.

The state is `security.json` in the pass folder. The pass runs the check at most once an hour,
records its findings in `security.json` in the pass folder, hands `report` and `close` lines to the
repository's owner seat, and writes a `calef` line to `executive-message.md` once per alert.
`security.json` also holds `fixes`, the private record of the security-fix verdicts the dependency
review found, keyed by target with its `head` and `at`: `record_fix` adds or updates one under
`state_lock`, creating a missing state with the epoch `checked_at` of `1970-01-01T00:00:00Z` so
that `due` stays true, and `record` drops each entry more than `FIX_DAYS` days old.
`script/orchestrator status` prints the open count and the age of the oldest, the unread source
count, and `; last checked <checked_at>` when the state is more than `STALE_HOURS` hours old.

Exit 0 on a printed check, 1 on a GitHub or configuration failure with
`security_findings.py: <message>` on stderr, and 2 on bad usage.

BUGS: a finding for a repository that has no ledger seat waits in `security.json` and appears in
status; the pass hands it to the next owner seat when the repository has one; the issues read asks
for open issues and pull requests and for closed ones updated since the later of the oldest
non-secret finding of the repository and 30 days before now, so a report whose issue or pull request
closed more than 30 days ago is named `report` again, and a repository with a long closed issue
history costs one request for each 100 items updated since then; a check that fails records nothing,
so each later pass tries it once until one succeeds; the check reads every source of every
repository, including a private repository whose advisories endpoint answers 404, and names that
source unread; a malformed item makes its source unread for that repository.

Names in this file are provisional, minted by this lane: `security_findings.py`, `STATE_NAME`,
`INTERVAL_MINUTES`, `STALE_HOURS`, `HANDED_HOURS`, `WORKERS`, `SEVERITIES`, `SOURCES`,
`UNREAD_SOURCES`, `USAGE`,
`stamp`, `parse_time`, `severity_word`, `secret_severity`, `number_of`, `link_of`, `created_at_of`,
`text_for`, `finding_of`, `read_pages`, `endpoint`, `read_source`, `covers`, `author_counts`,
`pr_covers`, `check`, `report_lines`, `state_path`, `valid_state`, `read_state`, `save_state`,
`due`, `record`, `pending`, `mark_handed`, `calef_unnotified`, `mark_calef_notified`,
`status_lines`, `main` and `selftest`. `FIX_DAYS`, `state_lock` and `record_fix` are provisional,
minted 2027-01-02 (UTC) by lane/935-security-fix.
"""

import concurrent.futures
import contextlib
import datetime
import fcntl
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'script'))
import config  # noqa: E402
import triage  # noqa: E402
import trust  # noqa: E402

STATE_NAME = 'security.json'
INTERVAL_MINUTES = 60
# Name: provisional, minted 2027-01-02 (UTC) by lane/935-security-fix.
FIX_DAYS = 30
STALE_HOURS = 3
HANDED_HOURS = 24
WORKERS = 8
SEVERITIES = ('critical', 'high', 'medium', 'low')
SOURCES = ('advisories', 'code-scanning', 'dependabot', 'secret-scanning')
UNREAD_SOURCES = SOURCES + ('issues',)
USAGE = 'security_findings.py: usage: security_findings.py check | security_findings.py --selftest'

Failure = config.Failure
gh = triage.gh


def stamp(at):
    return at.strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_time(text):
    return triage.comment_time(text)


def severity_word(value):
    word = str(value or '').strip().lower()
    return word if word in SEVERITIES else 'medium'


def secret_severity(alert):
    return 'critical' if alert.get('validity') == 'active' else 'high'


def number_of(source, item):
    value = item.get('ghsa_id') if source == 'advisories' else item.get('number')
    if value is None:
        raise ValueError('missing number')
    text = str(value)
    if not text.strip():
        raise ValueError('empty number')
    return text


def link_of(item):
    value = item.get('html_url')
    if not isinstance(value, str) or not value.strip():
        raise ValueError('missing link')
    return value


def created_at_of(item):
    value = item.get('created_at')
    if value is None:
        raise ValueError('missing created_at')
    parsed = parse_time(value)
    if parsed is None:
        raise ValueError('malformed created_at')
    return parsed


def text_for(status, repository, number, severity, link):
    return f'{status} {repository} {number} {severity} {link}'


def endpoint(repository, source, since=None, state='open'):
    if source == 'advisories':
        return f'repos/{repository}/security-advisories?per_page=100'
    if source == 'code-scanning':
        return f'repos/{repository}/code-scanning/alerts?state=open&per_page=100'
    if source == 'dependabot':
        return f'repos/{repository}/dependabot/alerts?state=open&per_page=100'
    if source == 'secret-scanning':
        return f'repos/{repository}/secret-scanning/alerts?state=open&per_page=100'
    if source == 'issues':
        return (f'repos/{repository}/issues?state={state}&per_page=100'
                + (f'&since={since}' if since else ''))
    raise ValueError(f'unknown source: {source}')


def read_pages(run, address):
    try:
        out = run('api', '--paginate', '--slurp', address)
    except Failure:
        raise
    try:
        parsed = json.loads(out)
    except (TypeError, ValueError):
        raise Failure(f'{address}: the answer is not JSON')
    if isinstance(parsed, list):
        if all(isinstance(page, list) for page in parsed):
            items = []
            for page in parsed:
                items.extend(page)
            return items
        return parsed
    raise Failure(f'{address}: the answer is malformed')


def author_counts(login, trusted):
    return (trust.author_trusted(login, trusted)
            or trust.author_trusted(login, trust.wait_trust(trusted)))


def covers(finding, items):
    pattern = re.compile(re.escape(finding['link']) + r'(?![A-Za-z0-9_-])', re.IGNORECASE)
    for item in items:
        if not isinstance(item, dict):
            continue
        body = item.get('body')
        if isinstance(body, str) and pattern.search(body):
            return True
    return False


def pr_covers(finding, item):
    if covers(finding, [item]):
        return True
    if finding['source'] != 'dependabot':
        return False
    identifier = finding.get('identifier')
    if not identifier:
        return False
    body = item.get('body')
    if not isinstance(body, str):
        return False
    pattern = re.compile(re.escape(identifier) + r'(?![A-Za-z0-9_-])', re.IGNORECASE)
    if not pattern.search(body):
        return False
    login = (item.get('user') or {}).get('login')
    return isinstance(login, str) and login.lower() == 'dependabot[bot]'


def finding_of(source, repository, item):
    number = number_of(source, item)
    link = link_of(item)
    created = created_at_of(item)
    if source == 'advisories':
        severity = severity_word(item.get('severity'))
    elif source == 'code-scanning':
        severity = severity_word((item.get('rule') or {}).get('security_severity_level'))
    elif source == 'dependabot':
        severity = severity_word((item.get('security_advisory') or {}).get('severity'))
    else:
        severity = secret_severity(item)
    finding = {
        'key': f'{source}:{repository.lower()}:{number}',
        'source': source,
        'repository': repository,
        'number': number,
        'link': link,
        'created_at': stamp(created),
        'severity': severity,
        'status': 'calef' if source == 'secret-scanning' else 'report',
        'text': '',
    }
    if source == 'dependabot':
        finding['identifier'] = (item.get('security_advisory') or {}).get('ghsa_id') or ''
    return finding


def read_source(run, repository, source):
    items = read_pages(run, endpoint(repository, source))
    kept = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('malformed item')
        state = item.get('state')
        if source == 'advisories':
            if state not in ('draft', 'triage'):
                continue
        elif 'state' in item and state != 'open':
            continue
        kept.append(finding_of(source, repository, item))
    return kept


def _split_issues(items, trusted):
    open_prs, merged_prs, open_issues, closed_done = [], [], [], []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('malformed issue item')
        state = item.get('state')
        if state not in ('open', 'closed'):
            raise ValueError('malformed issue state')
        user = item.get('user')
        if user is not None and not isinstance(user, dict):
            raise ValueError('malformed issue user')
        login = user.get('login') if isinstance(user, dict) else None
        accepted = author_counts(login, trusted)
        if item.get('pull_request') is not None:
            pull = item.get('pull_request')
            if not isinstance(pull, dict):
                raise ValueError('malformed pull request')
            if state == 'open' and accepted:
                open_prs.append(item)
            elif (state == 'closed' and pull.get('merged_at') is not None
                  and accepted):
                merged_prs.append(item)
        else:
            if state == 'open' and accepted:
                open_issues.append(item)
            elif (state == 'closed' and item.get('state_reason') in ('completed', None, '')
                  and accepted):
                closed_done.append(item)
    return open_prs, merged_prs, open_issues, closed_done


def check(settings, trusted=None, run=None, now=None):
    if run is None:
        run = gh
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    if trusted is None:
        trusted = trust.load_trust(settings, run=run)

    repositories = set()
    for org in list(settings['trust']['organizations']):
        try:
            items = read_pages(run, f'orgs/{org}/repos?per_page=100&type=all')
            for item in items:
                if not isinstance(item, dict):
                    raise Failure('malformed repository item')
                full_name = item.get('full_name')
                if not isinstance(full_name, str):
                    raise Failure('malformed repository item')
                if full_name.strip():
                    repositories.add(full_name)
        except Exception as err:
            raise Failure(f'{org}: {err}')
    names = sorted(repositories, key=str.lower)
    stop = threading.Event()

    def worker(repository):
        findings = []
        unread = []
        for source in SOURCES:
            if stop.is_set():
                return findings, unread
            try:
                findings.extend(read_source(run, repository, source))
            except Exception:
                unread.append({'repository': repository, 'source': source})
        non_secret = [item for item in findings if item['source'] != 'secret-scanning']
        if non_secret:
            earliest = min(parse_time(item['created_at']) for item in non_secret)
            floor = now - datetime.timedelta(days=30)
            since = stamp(max(earliest, floor))
            try:
                if stop.is_set():
                    return findings, unread
                open_items = read_pages(run, endpoint(repository, 'issues', state='open'))
                if stop.is_set():
                    return findings, unread
                closed_items = read_pages(
                    run, endpoint(repository, 'issues', since=since, state='closed'))
                open_prs, merged_prs, open_issues, closed_done = _split_issues(
                    open_items + closed_items, trusted)
            except Exception:
                unread.append({'repository': repository, 'source': 'issues'})
                for finding in findings:
                    if finding['source'] == 'secret-scanning':
                        finding['status'] = 'calef'
                        finding['text'] = text_for(
                            'calef', finding['repository'], finding['number'],
                            finding['severity'], finding['link'])
                    else:
                        finding['status'] = 'unread'
                        finding['text'] = ''
            else:
                for finding in findings:
                    if finding['source'] == 'secret-scanning':
                        finding['status'] = 'calef'
                        finding['text'] = text_for(
                            'calef', finding['repository'], finding['number'],
                            finding['severity'], finding['link'])
                        continue
                    covered = (covers(finding, open_issues)
                               or any(pr_covers(finding, item) for item in open_prs))
                    if covered:
                        finding['status'] = 'covered'
                        finding['text'] = ''
                    elif (covers(finding, closed_done)
                          or any(pr_covers(finding, item) for item in merged_prs)):
                        finding['status'] = 'close'
                        finding['text'] = text_for(
                            'close', finding['repository'], finding['number'],
                            finding['severity'], finding['link'])
                    else:
                        finding['status'] = 'report'
                        finding['text'] = text_for(
                            'report', finding['repository'], finding['number'],
                            finding['severity'], finding['link'])
        else:
            for finding in findings:
                finding['status'] = 'calef'
                finding['text'] = text_for(
                    'calef', finding['repository'], finding['number'],
                    finding['severity'], finding['link'])
        findings.sort(key=lambda item: (item['repository'].lower(), item['key']))
        unread.sort(key=lambda item: (item['repository'].lower(), item['source']))
        return findings, unread

    all_findings = []
    all_unread = []
    if names:
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = []
            try:
                futures = [pool.submit(worker, name) for name in names]
                for future in futures:
                    findings, unread = future.result()
                    all_findings.extend(findings)
                    all_unread.extend(unread)
            except BaseException:
                stop.set()
                for future in futures:
                    future.cancel()
                raise
    all_findings.sort(key=lambda item: (item['repository'].lower(), item['key']))
    all_unread.sort(key=lambda item: (item['repository'].lower(), item['source']))
    return {'findings': all_findings, 'unread': all_unread}


def report_lines(result):
    lines = [item['text'] for item in result['findings']
             if item['status'] in ('report', 'close', 'calef')]
    lines.extend(f"unread {entry['repository']} {entry['source']}"
                 for entry in result['unread'])
    return lines


def state_path(folder):
    return os.path.join(folder, STATE_NAME)


def _nonempty_str(value):
    return isinstance(value, str) and bool(value)


def valid_state(data):
    if not isinstance(data, dict):
        return False
    if parse_time(data.get('checked_at')) is None:
        return False
    findings = data.get('findings')
    unread = data.get('unread')
    if not isinstance(findings, dict) or not isinstance(unread, list):
        return False
    for key, entry in findings.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            return False
        if not _nonempty_str(entry.get('repository')):
            return False
        if not _nonempty_str(entry.get('number')):
            return False
        if entry.get('severity') not in SEVERITIES:
            return False
        if not _nonempty_str(entry.get('link')):
            return False
        if parse_time(entry.get('created_at')) is None:
            return False
        if entry.get('status') not in ('report', 'close', 'calef', 'covered', 'unread'):
            return False
        text = entry.get('text')
        if not isinstance(text, str) or len(text) > 500 or not text.isprintable():
            return False
        if parse_time(entry.get('first_seen')) is None:
            return False
        handed = entry.get('handed')
        if not isinstance(handed, dict):
            return False
        if not all(_nonempty_str(name) and parse_time(at) is not None
                   for name, at in handed.items()):
            return False
        if 'calef_notified' in entry and parse_time(entry['calef_notified']) is None:
            return False
    for entry in unread:
        if not isinstance(entry, dict):
            return False
        if not _nonempty_str(entry.get('repository')):
            return False
        if not _nonempty_str(entry.get('source')):
            return False
    if 'fixes' in data:
        fixes = data['fixes']
        if not isinstance(fixes, dict):
            return False
        for target, entry in fixes.items():
            if not _nonempty_str(target) or not isinstance(entry, dict):
                return False
            if not _nonempty_str(entry.get('head')):
                return False
            if parse_time(entry.get('at')) is None:
                return False
    return True


def read_state(folder):
    path = state_path(folder)
    try:
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
    except FileNotFoundError:
        return 'missing', None
    except (OSError, UnicodeDecodeError):
        return 'unread', None
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return 'unread', None
    if not valid_state(data):
        return 'unread', None
    return 'ok', data


def save_state(folder, data):
    if not os.path.isdir(folder):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
    fd, temporary = tempfile.mkstemp(dir=folder, prefix='.security-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(data, sort_keys=True) + '\n')
        os.replace(temporary, state_path(folder))
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def due(folder, now):
    status, data = read_state(folder)
    if status != 'ok':
        return True
    return now - parse_time(data['checked_at']) >= datetime.timedelta(
        minutes=INTERVAL_MINUTES)


@contextlib.contextmanager
def state_lock(folder):
    """The exclusive lock around a read-modify-write of `security.json`. Name: provisional, minted
    2027-01-02 (UTC) by lane/935-security-fix."""
    if not os.path.isdir(folder):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
    path = os.path.join(folder, 'security.json.lock')
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def record(folder, result, now):
    with state_lock(folder):
        status, previous = read_state(folder)
        old = previous['findings'] if status == 'ok' else {}
        fixes = {}
        if status == 'ok':
            previous_fixes = previous.get('fixes')
            if isinstance(previous_fixes, dict):
                for target, entry in previous_fixes.items():
                    at = parse_time(entry.get('at'))
                    if at is not None and now - at <= datetime.timedelta(days=FIX_DAYS):
                        fixes[target] = dict(entry)
        entries = {}
        unread_pairs = {(entry['repository'].lower(), entry['source'])
                        for entry in result['unread']}
        issues_unread = {entry['repository'].lower() for entry in result['unread']
                         if entry['source'] == 'issues'}
        for item in result['findings']:
            key = item['key']
            prev = old.get(key)
            text = (item.get('text') or '')[:500]
            new_status = item.get('status')
            first_seen = prev['first_seen'] if prev is not None else stamp(now)
            if (prev is not None and prev.get('status') == new_status
                    and prev.get('text') == text):
                handed = dict(prev['handed'])
            else:
                handed = {}
            entry = {
                'repository': item['repository'],
                'number': item['number'],
                'severity': item['severity'],
                'link': item['link'],
                'created_at': item['created_at'],
                'status': new_status,
                'text': text,
                'first_seen': first_seen,
                'handed': handed,
            }
            if (prev is not None and prev.get('status') == 'calef'
                    and new_status == 'calef' and 'calef_notified' in prev):
                entry['calef_notified'] = prev['calef_notified']
            if (new_status == 'unread' and item.get('source') != 'secret-scanning'
                    and item['repository'].lower() in issues_unread):
                if prev is not None:
                    entry['status'] = prev['status']
                    entry['text'] = prev['text']
                    entry['handed'] = dict(prev['handed'])
                else:
                    entry['status'] = 'unread'
                    entry['text'] = ''
                    entry['handed'] = {}
            entries[key] = entry
        for repository_lower, source in unread_pairs:
            if source == 'issues':
                continue
            for key, prev in old.items():
                if key in entries:
                    continue
                parts = key.split(':', 2)
                if len(parts) != 3:
                    continue
                prev_source, prev_repo, _number = parts
                if prev_source == source and prev_repo == repository_lower:
                    kept = dict(prev)
                    kept['handed'] = dict(prev.get('handed', {}))
                    entries[key] = kept
        data = {
            'checked_at': stamp(now),
            'findings': entries,
            'unread': [dict(entry) for entry in result['unread']],
            'fixes': fixes,
        }
        save_state(folder, data)
        return data


def record_fix(folder, target, head, now):
    """Record one dependency review's security-fix verdict in `security.json`. Name: provisional,
    minted 2027-01-02 (UTC) by lane/935-security-fix."""
    with state_lock(folder):
        status, data = read_state(folder)
        if status == 'unread':
            return False
        if status == 'missing':
            data = {'checked_at': '1970-01-01T00:00:00Z', 'findings': {}, 'unread': [],
                    'fixes': {}}
        fixes = data.get('fixes')
        if not isinstance(fixes, dict):
            fixes = {}
        data['fixes'] = fixes
        current = fixes.get(target)
        if current is None or current.get('head') != head:
            fixes[target] = {'head': head, 'at': stamp(now)}
        save_state(folder, data)
        return True


def pending(folder, repository, now=None):
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    status, data = read_state(folder)
    if status != 'ok':
        return []
    target = repository.lower()
    found = []
    for key, entry in data['findings'].items():
        if entry.get('status') not in ('report', 'close'):
            continue
        if entry['repository'].lower() != target:
            continue
        marks = [parse_time(at) for name, at in entry['handed'].items()
                 if name.lower() == target]
        if not marks:
            found.append((key, entry['text']))
        elif any(at is not None and now - at > datetime.timedelta(hours=HANDED_HOURS)
                 for at in marks):
            found.append((key, entry['text']))
    return sorted(found)


def mark_handed(folder, repository, keys, now):
    with state_lock(folder):
        status, data = read_state(folder)
        if status != 'ok':
            return 0
        target = repository.lower()
        at = stamp(now)
        changed = 0
        for key in keys:
            entry = data['findings'].get(key)
            if entry is None:
                continue
            if entry.get('status') not in ('report', 'close'):
                continue
            if entry['handed'].get(target) != at:
                entry['handed'][target] = at
                changed += 1
        if changed:
            save_state(folder, data)
        return changed


def calef_unnotified(folder):
    status, data = read_state(folder)
    if status != 'ok':
        return []
    return sorted((key, entry['text']) for key, entry in data['findings'].items()
                  if entry.get('status') == 'calef' and 'calef_notified' not in entry)


def mark_calef_notified(folder, keys, now):
    with state_lock(folder):
        status, data = read_state(folder)
        if status != 'ok':
            return 0
        at = stamp(now)
        changed = 0
        for key in keys:
            entry = data['findings'].get(key)
            if entry is None or entry.get('status') != 'calef':
                continue
            if 'calef_notified' in entry:
                continue
            entry['calef_notified'] = at
            changed += 1
        if changed:
            save_state(folder, data)
        return changed


def status_lines(folder, now):
    status, data = read_state(folder)
    if status == 'missing':
        return []
    if status == 'unread':
        return ['security: unread']
    findings = data['findings']
    n = len(findings)
    if n:
        oldest = min(parse_time(entry['created_at']) for entry in findings.values())
        days = max(0, int((now - oldest).total_seconds() // 86400))
    else:
        days = 0
    line = f'security: {n} open, oldest {days}d'
    if data['unread']:
        line += f'; {len(data["unread"])} sources unread'
    if now - parse_time(data['checked_at']) > datetime.timedelta(hours=STALE_HOURS):
        line += f'; last checked {data["checked_at"]}'
    return [line]


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    if argv == ['check']:
        try:
            settings = config.load()
            result = check(settings)
        except Failure as err:
            print(f'security_findings.py: {err}', file=sys.stderr)
            return 1
        for line in report_lines(result):
            print(line)
        return 0
    print(USAGE, file=sys.stderr)
    return 2


def selftest():
    settings = config.load(env={})
    now = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)
    marker_values = ('MARKER-SUMMARY', 'MARKER-DESCRIPTION', 'MARKER-RULE',
                     'MARKER-PACKAGE', 'MARKER-SECRET')

    def markers():
        return {
            'summary': 'MARKER-SUMMARY',
            'description': 'MARKER-DESCRIPTION',
            'rule': {'name': 'MARKER-RULE'},
            'dependency': {'package': {'name': 'MARKER-PACKAGE'}},
            'secret': 'MARKER-SECRET',
        }

    def advisory(repo, ghsa, severity='high', state='draft',
                 created='2026-12-29T00:00:00Z', author='calef'):
        item = markers()
        item.update({
            'ghsa_id': ghsa,
            'state': state,
            'severity': severity,
            'html_url': f'https://github.com/{repo}/security/advisories/{ghsa}',
            'created_at': created,
            'user': {'login': author},
        })
        return item

    def code_scanning(repo, number, severity='high',
                      created='2026-12-29T00:00:00Z', author='calef'):
        item = markers()
        item['rule'] = {'name': 'MARKER-RULE', 'security_severity_level': severity}
        item.update({
            'number': number,
            'state': 'open',
            'html_url': f'https://github.com/{repo}/security/code-scanning/{number}',
            'created_at': created,
            'user': {'login': author},
        })
        return item

    def dependabot(repo, number, ghsa, severity='high',
                   created='2026-12-29T00:00:00Z', author='calef'):
        item = markers()
        item['security_advisory'] = {'severity': severity, 'ghsa_id': ghsa}
        item['dependency'] = {'package': {'name': 'MARKER-PACKAGE'}}
        item.update({
            'number': number,
            'state': 'open',
            'html_url': f'https://github.com/{repo}/security/dependabot/{number}',
            'created_at': created,
            'user': {'login': author},
        })
        return item

    def secret_scanning(repo, number, validity='active',
                        created='2026-12-29T00:00:00Z', author='calef'):
        item = markers()
        item.update({
            'number': number,
            'state': 'open',
            'validity': validity,
            'html_url': f'https://github.com/{repo}/security/secret-scanning/{number}',
            'created_at': created,
            'user': {'login': author},
        })
        return item

    def issue_item(repo, number, body='', author='calef', state='open', state_reason=None):
        item = markers()
        item.update({
            'number': number,
            'state': state,
            'body': body,
            'user': {'login': author},
            'created_at': '2026-12-29T00:00:00Z',
        })
        if state_reason is not None:
            item['state_reason'] = state_reason
        return item

    def pr_item(repo, number, body='', author='calef', state='open', merged=False):
        item = markers()
        pull = {'url': f'https://api.github.com/repos/{repo}/pulls/{number}'}
        if merged:
            pull['merged_at'] = '2026-12-29T00:00:00Z'
        item.update({
            'number': number,
            'state': state,
            'body': body,
            'user': {'login': author},
            'created_at': '2026-12-29T00:00:00Z',
            'pull_request': pull,
        })
        return item

    def base_fixture():
        empty = lambda: {'advisories': [], 'code-scanning': [], 'dependabot': [],
                         'secret-scanning': [], 'issues': {'open': [], 'closed': []}}
        return {
            'members': {'nifeos': 'calef\n', 'partsfoundry': 'calef\n'},
            'orgs': {
                'nifeos': [{'full_name': 'nifeos/one'}, {'full_name': 'nifeos/nife'}],
                'partsfoundry': [{'full_name': 'partsfoundry/two'}],
            },
            'sources': {
                'nifeos/one': empty(),
                'nifeos/nife': empty(),
                'partsfoundry/two': empty(),
            },
        }

    stand_in = '''#!/usr/bin/env python3
import fcntl
import json
import os
import re
import sys


def answer(value, fail):
    if isinstance(value, dict) and 'error' in value:
        return fail('gh: %s (HTTP %s)' % (value.get('reason', 'error'), value['error']))
    sys.stdout.write(json.dumps([value]) + '\\n')
    return 0


def main():
    args = sys.argv[1:]
    log_path = os.environ['SECURITY_GH_LOG']
    with open(log_path, 'a', encoding='utf-8') as log:
        fcntl.flock(log.fileno(), fcntl.LOCK_EX)
        log.write(json.dumps(args) + '\\n')
        log.flush()
        fcntl.flock(log.fileno(), fcntl.LOCK_UN)
    with open(os.environ['SECURITY_GH_FIXTURE'], encoding='utf-8') as handle:
        fixture = json.load(handle)

    def fail(message):
        sys.stderr.write(message + '\\n')
        return 1

    if (len(args) == 5 and args[:2] == ['api', '--paginate']
            and args[2].startswith('orgs/')
            and args[2].endswith('/members?per_page=100')
            and args[3:] == ['--jq', '.[].login']):
        org = args[2][len('orgs/'):-len('/members?per_page=100')]
        sys.stdout.write(fixture['members'].get(org, ''))
        return 0
    if (len(args) == 4 and args[:3] == ['api', '--paginate', '--slurp']
            and args[3].startswith('orgs/')
            and args[3].endswith('/repos?per_page=100&type=all')):
        org = args[3][len('orgs/'):-len('/repos?per_page=100&type=all')]
        sys.stdout.write(json.dumps([fixture['orgs'].get(org, [])]) + '\\n')
        return 0
    if len(args) == 4 and args[:3] == ['api', '--paginate', '--slurp']:
        endpoint = args[3]
        match = re.match(r'^repos/([^/?]+/[^/?]+)/([^?]+)\\?(.*)$', endpoint)
        if match:
            repo, kind, query = match.groups()
            sources = fixture['sources'].get(repo, {})
            if kind == 'security-advisories' and query == 'per_page=100':
                return answer(sources.get('advisories', []), fail)
            if kind == 'code-scanning/alerts' and query == 'state=open&per_page=100':
                return answer(sources.get('code-scanning', []), fail)
            if kind == 'dependabot/alerts' and query == 'state=open&per_page=100':
                return answer(sources.get('dependabot', []), fail)
            if kind == 'secret-scanning/alerts' and query == 'state=open&per_page=100':
                return answer(sources.get('secret-scanning', []), fail)
            if kind == 'issues':
                value = sources.get('issues', {'open': [], 'closed': []})
                if isinstance(value, dict) and 'error' in value:
                    return fail('gh: %s (HTTP %s)'
                                % (value.get('reason', 'error'), value['error']))
                if query == 'state=open&per_page=100':
                    return answer(value.get('open', []), fail)
                if query.startswith('state=closed&per_page=100&since='):
                    return answer(value.get('closed', []), fail)
    sys.stderr.write('unexpected gh call: ' + json.dumps(args) + '\\n')
    return 1


sys.exit(main())
'''

    old_path = os.environ.get('PATH', '')
    old_fixture = os.environ.get('SECURITY_GH_FIXTURE')
    old_log = os.environ.get('SECURITY_GH_LOG')
    old_config = os.environ.pop('REPO_OWNER_CONFIG', None)
    cases = []
    try:
        with tempfile.TemporaryDirectory() as work:
            bin_dir = os.path.join(work, 'bin')
            os.makedirs(bin_dir)
            gh_path = os.path.join(bin_dir, 'gh')
            with open(gh_path, 'w', encoding='utf-8') as handle:
                handle.write(stand_in)
            os.chmod(gh_path, 0o755)
            os.environ['PATH'] = bin_dir + os.pathsep + old_path

            def run_check(fixture):
                fixture_path = os.path.join(work, 'fixture.json')
                log_path = os.path.join(work, 'calls.jsonl')
                with open(fixture_path, 'w', encoding='utf-8') as handle:
                    json.dump(fixture, handle)
                with open(log_path, 'w', encoding='utf-8') as handle:
                    handle.write('')
                os.environ['SECURITY_GH_FIXTURE'] = fixture_path
                os.environ['SECURITY_GH_LOG'] = log_path
                result = check(settings, now=now)
                lines = report_lines(result)
                with open(log_path, encoding='utf-8') as handle:
                    calls = [json.loads(line) for line in handle if line.strip()]
                return result, lines, calls

            # 1. draft advisories, covered or not
            fixture = base_fixture()
            dddd_link = 'https://github.com/nifeos/one/security/advisories/GHSA-dddd-eeee-ffff'
            aaaa_link = 'https://github.com/nifeos/one/security/advisories/GHSA-aaaa-bbbb-cccc'
            fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-dddd-eeee-ffff'),
                advisory('nifeos/one', 'GHSA-aaaa-bbbb-cccc'),
            ]
            fixture['sources']['nifeos/one']['issues'] = {
                'open': [issue_item('nifeos/one', 1, body=f'See {aaaa_link}')],
                'closed': [],
            }
            _result, lines, _calls = run_check(fixture)
            cases.append((
                'draft advisories report or are covered by a trusted issue',
                lines,
                [f'report nifeos/one GHSA-dddd-eeee-ffff high {dddd_link}']))

            fixture = base_fixture()
            fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-aaaa-bbbb-cccc')]
            fixture['sources']['nifeos/one']['issues'] = {
                'open': [issue_item('nifeos/one', 2, body=f'See {aaaa_link}',
                                    author='outsider')],
                'closed': [],
            }
            _result, lines, _calls = run_check(fixture)
            cases.append((
                'an outsider issue does not cover',
                lines,
                [f'report nifeos/one GHSA-aaaa-bbbb-cccc high {aaaa_link}']))

            fixture = base_fixture()
            fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-1111-aaaa-bbbb', state='triage'),
                advisory('nifeos/one', 'GHSA-2222-cccc-dddd', state='published'),
                advisory('nifeos/one', 'GHSA-3333-eeee-ffff', state='closed'),
            ]
            _result, lines, _calls = run_check(fixture)
            cases.append((
                'triage advisories report and published or closed do not',
                lines,
                ['report nifeos/one GHSA-1111-aaaa-bbbb high '
                 'https://github.com/nifeos/one/security/advisories/GHSA-1111-aaaa-bbbb']))

            # 2. close and coverage by issues and pull requests
            def advisory_with(ghsa, open_items=(), closed_items=()):
                fixture = base_fixture()
                link = f'https://github.com/nifeos/one/security/advisories/{ghsa}'
                fixture['sources']['nifeos/one']['advisories'] = [
                    advisory('nifeos/one', ghsa)]
                fixture['sources']['nifeos/one']['issues'] = {
                    'open': list(open_items), 'closed': list(closed_items)}
                return fixture, link

            ghsa = 'GHSA-1111-2222-3333'
            link = f'https://github.com/nifeos/one/security/advisories/{ghsa}'
            fixture, _link = advisory_with(
                ghsa, closed_items=[issue_item('nifeos/one', 3, body=link, state='closed',
                                               state_reason='completed')])
            _result, lines, _calls = run_check(fixture)
            cases.append(('a closed done issue by a trusted author closes a finding',
                          lines, [f'close nifeos/one {ghsa} high {link}']))

            fixture, _link = advisory_with(
                ghsa, closed_items=[issue_item('nifeos/one', 4, body=link,
                                               author='outsider', state='closed',
                                               state_reason='completed')])
            _result, lines, _calls = run_check(fixture)
            cases.append(('a closed issue by an outsider does not close a finding',
                          lines, [f'report nifeos/one {ghsa} high {link}']))

            fixture, _link = advisory_with(
                ghsa, closed_items=[issue_item('nifeos/one', 5, body=link,
                                               state='closed', state_reason='not_planned')])
            _result, lines, _calls = run_check(fixture)
            cases.append(('a closed not planned issue does not close a finding',
                          lines, [f'report nifeos/one {ghsa} high {link}']))

            fixture, _link = advisory_with(
                ghsa, closed_items=[pr_item('nifeos/one', 6, body=link, state='closed',
                                            merged=True)])
            _result, lines, _calls = run_check(fixture)
            cases.append(('a merged pull request by a trusted author closes a finding',
                          lines, [f'close nifeos/one {ghsa} high {link}']))

            fixture, _link = advisory_with(
                ghsa, closed_items=[pr_item('nifeos/one', 7, body=link, author='outsider',
                                            state='closed', merged=True)])
            _result, lines, _calls = run_check(fixture)
            cases.append(('a merged pull request by an outsider does not close a finding',
                          lines, [f'report nifeos/one {ghsa} high {link}']))

            fixture, _link = advisory_with(
                ghsa, open_items=[pr_item('nifeos/one', 8, body=link)])
            _result, lines, _calls = run_check(fixture)
            cases.append(('an open pull request by a trusted author covers a finding',
                          lines, []))

            # 3. unread sources
            fixture = base_fixture()
            fixture['sources']['nifeos/one']['code-scanning'] = {
                'error': 403, 'reason': 'Resource not accessible'}
            fixture['sources']['partsfoundry/two']['secret-scanning'] = {
                'error': 404, 'reason': 'Not Found'}
            result, lines, _calls = run_check(fixture)
            cases.append((
                'unread sources are named and never treated as none',
                (lines, result['unread']),
                (['unread nifeos/one code-scanning',
                  'unread partsfoundry/two secret-scanning'],
                 [{'repository': 'nifeos/one', 'source': 'code-scanning'},
                  {'repository': 'partsfoundry/two', 'source': 'secret-scanning'}])))

            # 4. secret scanning alert
            secret_link = 'https://github.com/nifeos/one/security/secret-scanning/7'
            fixture = base_fixture()
            fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-9999-aaaa-bbbb')]
            fixture['sources']['nifeos/one']['secret-scanning'] = [
                secret_scanning('nifeos/one', 7, validity='active')]
            fixture['sources']['nifeos/one']['issues'] = {
                'open': [issue_item('nifeos/one', 9, body=f'See {secret_link}')],
                'closed': [],
            }
            result, lines, _calls = run_check(fixture)
            cases.append((
                'a secret scanning alert is named calef and never report or close',
                (lines, any('report nifeos/one 7 ' in line or 'close nifeos/one 7 ' in line
                            for line in lines)),
                ([
                    'report nifeos/one GHSA-9999-aaaa-bbbb high '
                    'https://github.com/nifeos/one/security/advisories/GHSA-9999-aaaa-bbbb',
                    f'calef nifeos/one 7 critical {secret_link}',
                ], False)))

            # 5. Dependabot alerts
            dep_ghsa = 'GHSA-5555-6666-7777'
            dep_link4 = 'https://github.com/nifeos/one/security/dependabot/4'
            fixture = base_fixture()
            fixture['sources']['nifeos/one']['dependabot'] = [
                dependabot('nifeos/one', 4, dep_ghsa)]
            fixture['sources']['nifeos/one']['issues'] = {
                'open': [pr_item('nifeos/one', 10, body=f'Fixes {dep_ghsa}',
                                 author='dependabot[bot]')],
                'closed': [],
            }
            _result, lines, _calls = run_check(fixture)
            cases.append(('a dependabot pull request covers its alert', lines, []))

            fixture = base_fixture()
            fixture['sources']['nifeos/one']['dependabot'] = [
                dependabot('nifeos/one', 4, dep_ghsa),
                dependabot('nifeos/one', 5, 'GHSA-6666-7777-8888'),
            ]
            fixture['sources']['nifeos/one']['issues'] = {
                'open': [
                    pr_item('nifeos/one', 11, body=f'Fixes {dep_ghsa}', author='outsider'),
                    issue_item('nifeos/one', 12,
                               body='See https://github.com/nifeos/one/security/dependabot/42'),
                ],
                'closed': [],
            }
            _result, lines, _calls = run_check(fixture)
            cases.append((
                'an outsider pull request and a longer link do not cover an alert',
                lines,
                [
                    f'report nifeos/one 4 high {dep_link4}',
                    'report nifeos/one 5 high '
                    'https://github.com/nifeos/one/security/dependabot/5',
                ]))

            fixture = base_fixture()
            fixture['sources']['nifeos/one']['dependabot'] = [
                dependabot('nifeos/one', 4, dep_ghsa)]
            fixture['sources']['nifeos/one']['issues'] = {
                'open': [],
                'closed': [pr_item('nifeos/one', 13, body=f'Fixes {dep_ghsa}',
                                   author='dependabot[bot]', state='closed', merged=True)],
            }
            _result, lines, _calls = run_check(fixture)
            cases.append(('a merged dependabot pull request closes its alert',
                          lines, [f'close nifeos/one 4 high {dep_link4}']))

            # 6. nifeos/nife advisories
            fixture = base_fixture()
            nife_created = stamp(now - datetime.timedelta(days=2))
            nife_created2 = stamp(now - datetime.timedelta(days=1))
            fixture['sources']['nifeos/nife']['advisories'] = [
                advisory('nifeos/nife', 'GHSA-aaaa-0000-0001', created=nife_created),
                advisory('nifeos/nife', 'GHSA-bbbb-0000-0002', created=nife_created2),
            ]
            nife_link1 = 'https://github.com/nifeos/nife/security/advisories/GHSA-aaaa-0000-0001'
            nife_link2 = 'https://github.com/nifeos/nife/security/advisories/GHSA-bbbb-0000-0002'
            fixture['sources']['nifeos/nife']['issues'] = {
                'open': [],
                'closed': [issue_item('nifeos/nife', 14, body=nife_link2, state='closed',
                                      state_reason='completed')],
            }
            result, lines, _calls = run_check(fixture)
            folder6 = os.path.join(work, 'state6')
            record(folder6, result, now)
            status6 = status_lines(folder6, now)
            cases.append((
                'nifeos/nife advisories are report and close like any other',
                (lines, any(line.startswith('issue ') for line in lines), status6),
                ([
                    f'report nifeos/nife GHSA-aaaa-0000-0001 high {nife_link1}',
                    f'close nifeos/nife GHSA-bbbb-0000-0002 high {nife_link2}',
                ], False, ['security: 2 open, oldest 2d'])))

            # 7. no details beyond number, repository, severity and link
            fixture = base_fixture()
            fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-7777-8888-9999')]
            fixture['sources']['nifeos/one']['code-scanning'] = [
                code_scanning('nifeos/one', 1)]
            fixture['sources']['nifeos/one']['dependabot'] = [
                dependabot('nifeos/one', 2, 'GHSA-2222-3333-4444', severity='medium')]
            fixture['sources']['nifeos/one']['secret-scanning'] = [
                secret_scanning('nifeos/one', 3, validity='inactive')]
            result, lines, _calls = run_check(fixture)
            folder7 = os.path.join(work, 'state7')
            record(folder7, result, now)
            with open(state_path(folder7), encoding='utf-8') as handle:
                state_text = handle.read()
            state_data = json.loads(state_text)
            line_pattern = re.compile(
                r'^(report|close|calef) [A-Za-z0-9-]+/[A-Za-z0-9._-]+ \S+ '
                r'(critical|high|medium|low) \S+$')
            output_text = '\n'.join(lines)
            allowed_keys = {'repository', 'number', 'severity', 'link', 'created_at',
                            'status', 'text', 'first_seen', 'handed', 'calef_notified'}
            no_detail_keys = all(set(entry) <= allowed_keys
                                 for entry in state_data['findings'].values())
            cases.append((
                'no detail beyond number, repository, severity and link',
                (
                    any(marker in output_text for marker in marker_values),
                    any(marker in state_text for marker in marker_values),
                    all(line_pattern.fullmatch(line) for line in lines),
                    any(line.startswith('issue ') for line in lines),
                    no_detail_keys,
                    len(state_data['findings']),
                ),
                (False, False, True, False, True, 4)))

            # 8. state functions
            f_report = {
                'key': 'advisories:o/r:GHSA-1',
                'source': 'advisories',
                'repository': 'o/r',
                'number': 'GHSA-1',
                'severity': 'high',
                'link': 'https://github.com/o/r/security/advisories/GHSA-1',
                'created_at': stamp(now - datetime.timedelta(days=3)),
                'status': 'report',
                'text': 'report o/r GHSA-1 high https://github.com/o/r/security/advisories/GHSA-1',
            }
            f_calef = {
                'key': 'secret-scanning:o/r:7',
                'source': 'secret-scanning',
                'repository': 'o/r',
                'number': '7',
                'severity': 'critical',
                'link': 'https://github.com/o/r/security/secret-scanning/7',
                'created_at': stamp(now - datetime.timedelta(days=1)),
                'status': 'calef',
                'text': 'calef o/r 7 critical https://github.com/o/r/security/secret-scanning/7',
            }
            folder8 = os.path.join(work, 'state8')
            record(folder8, {'findings': [f_report, f_calef], 'unread': []}, now)
            status_two = status_lines(folder8, now)
            due_now = due(folder8, now)
            due_59 = due(folder8, now + datetime.timedelta(minutes=59))
            due_60 = due(folder8, now + datetime.timedelta(minutes=60))
            pending_now = pending(folder8, 'o/r', now)
            calef_now = calef_unnotified(folder8)
            mark_handed(folder8, 'o/r', [f_report['key']], now)
            pending_23 = pending(folder8, 'o/r', now + datetime.timedelta(hours=23))
            pending_25 = pending(folder8, 'o/r', now + datetime.timedelta(hours=25))
            mark_handed(folder8, 'o/r', [f_report['key']],
                        now + datetime.timedelta(hours=25))
            state8 = read_state(folder8)[1]
            pending_26 = pending(folder8, 'o/r', now + datetime.timedelta(hours=26))
            calef_mark1 = mark_calef_notified(folder8, [f_calef['key']], now)
            calef_mark2 = mark_calef_notified(folder8, [f_calef['key']], now)
            calef_after = calef_unnotified(folder8)
            cases.append((
                'state functions record, due, pending, handed and calef',
                (status_two, due_now, due_59, due_60, pending_now, calef_now,
                 pending_23, pending_25, state8['findings'][f_report['key']]['handed'],
                 pending_26, calef_mark1, calef_mark2, calef_after),
                (['security: 2 open, oldest 3d'], False, False, True,
                 [(f_report['key'], f_report['text'])],
                 [(f_calef['key'], f_calef['text'])],
                 [], [(f_report['key'], f_report['text'])],
                 {'o/r': stamp(now + datetime.timedelta(hours=25))},
                 [], 1, 0, [])))

            folder8b = os.path.join(work, 'state8b')
            record(folder8b, {'findings': [f_report, f_calef],
                              'unread': [{'repository': 'o/r', 'source': 'code-scanning'}]},
                   now)
            status_unread = status_lines(folder8b, now)
            cases.append(('status names unread sources', status_unread,
                          ['security: 2 open, oldest 3d; 1 sources unread']))
            status_stale = status_lines(folder8b, now + datetime.timedelta(hours=4))
            cases.append((
                'status names a stale state and omits it when fresh',
                (status_unread, status_stale),
                (['security: 2 open, oldest 3d; 1 sources unread'],
                 [f'security: 2 open, oldest 3d; 1 sources unread; '
                  f'last checked {stamp(now)}'])))

            folder8c = os.path.join(work, 'state8c')
            record(folder8c, {'findings': [f_report], 'unread': []}, now)
            mark_handed(folder8c, 'o/r', [f_report['key']], now)
            close_finding = dict(f_report, status='close',
                                 text='close o/r GHSA-1 high '
                                      'https://github.com/o/r/security/advisories/GHSA-1')
            kept = record(folder8c, {'findings': [close_finding], 'unread': []},
                          now + datetime.timedelta(hours=2))
            pending_reset = pending(folder8c, 'o/r', now + datetime.timedelta(hours=2))
            cases.append((
                'a finding that changes status resets handed and keeps first_seen',
                (kept['findings'][f_report['key']]['handed'],
                 kept['findings'][f_report['key']]['first_seen'],
                 pending_reset),
                ({}, stamp(now), [(f_report['key'], close_finding['text'])])))

            folder8d = os.path.join(work, 'state8d')
            missing_status = status_lines(folder8d, now)
            os.makedirs(folder8d, exist_ok=True)
            with open(state_path(folder8d), 'w', encoding='utf-8') as handle:
                handle.write('{')
            malformed_status = status_lines(folder8d, now)
            cases.append(('missing and malformed states', (missing_status, malformed_status),
                          ([], ['security: unread'])))

            # fixes: valid_state, record, record_fix, mark_handed and mark_calef_notified
            good_fix = {'checked_at': stamp(now), 'findings': {}, 'unread': [],
                        'fixes': {'o/r#1': {'head': 'a' * 40, 'at': stamp(now)}}}
            cases.append(('a state with fixes is valid', valid_state(good_fix), True))
            bad_fix_states = [
                {'checked_at': stamp(now), 'findings': {}, 'unread': [], 'fixes': []},
                {'checked_at': stamp(now), 'findings': {}, 'unread': [],
                 'fixes': {'': {'head': 'a' * 40, 'at': stamp(now)}}},
                {'checked_at': stamp(now), 'findings': {}, 'unread': [],
                 'fixes': {'o/r#1': {'head': '', 'at': stamp(now)}}},
                {'checked_at': stamp(now), 'findings': {}, 'unread': [],
                 'fixes': {'o/r#1': {'head': 'a' * 40, 'at': 'bad'}}},
                {'checked_at': stamp(now), 'findings': {}, 'unread': [],
                 'fixes': {'o/r#1': 'x'}},
            ]
            cases.append(('a bad fixes object is not valid',
                          [valid_state(item) for item in bad_fix_states],
                          [False] * len(bad_fix_states)))

            folder_fix = os.path.join(work, 'state-fix')
            old_at = stamp(now - datetime.timedelta(days=31))
            recent_at = stamp(now - datetime.timedelta(days=29))
            save_state(folder_fix, {
                'checked_at': stamp(now), 'findings': {}, 'unread': [],
                'fixes': {'o/r#old': {'head': 'c' * 40, 'at': old_at},
                          'o/r#new': {'head': 'd' * 40, 'at': recent_at}}})
            kept_fixes = record(folder_fix, {'findings': [], 'unread': []}, now)['fixes']
            cases.append((
                'record keeps an existing fix and drops one older than 30 days',
                (sorted(kept_fixes), kept_fixes.get('o/r#new')),
                (['o/r#new'], {'head': 'd' * 40, 'at': recent_at})))

            folder_fix2 = os.path.join(work, 'state-fix2')
            rf_missing = record_fix(folder_fix2, 'o/r#1', 'a' * 40, now)
            rf_state = read_state(folder_fix2)[1]
            rf_due = due(folder_fix2, now)
            cases.append((
                'record_fix creates a missing state with the epoch and stays due',
                (rf_missing, rf_state['checked_at'], rf_due),
                (True, '1970-01-01T00:00:00Z', True)))
            rf_add = record_fix(folder_fix2, 'o/r#2', 'b' * 40, now)
            rf_state2 = read_state(folder_fix2)[1]
            cases.append((
                'record_fix adds a target to an existing state',
                (rf_add, sorted(rf_state2['fixes']), rf_state2['fixes']['o/r#1']),
                (True, ['o/r#1', 'o/r#2'], {'head': 'a' * 40, 'at': stamp(now)})))
            later = now + datetime.timedelta(hours=2)
            rf_same = record_fix(folder_fix2, 'o/r#1', 'a' * 40, later)
            rf_state3 = read_state(folder_fix2)[1]
            cases.append((
                'record_fix on the same head keeps the first at',
                (rf_same, rf_state3['fixes']['o/r#1']),
                (True, {'head': 'a' * 40, 'at': stamp(now)})))
            rf_diff = record_fix(folder_fix2, 'o/r#1', 'e' * 40, later)
            rf_state4 = read_state(folder_fix2)[1]
            cases.append((
                'record_fix on a new head updates the entry',
                (rf_diff, rf_state4['fixes']['o/r#1']),
                (True, {'head': 'e' * 40, 'at': stamp(later)})))
            folder_unread = os.path.join(work, 'state-unread-fix')
            os.makedirs(folder_unread, exist_ok=True)
            with open(state_path(folder_unread), 'w', encoding='utf-8') as handle:
                handle.write('{')
            rf_unread = record_fix(folder_unread, 'o/r#1', 'a' * 40, now)
            with open(state_path(folder_unread), encoding='utf-8') as handle:
                unread_text = handle.read()
            cases.append((
                'record_fix on an unread state returns False and writes nothing',
                (rf_unread, unread_text), (False, '{')))

            folder_fix3 = os.path.join(work, 'state-fix3')
            record(folder_fix3, {'findings': [f_report, f_calef], 'unread': []}, now)
            record_fix(folder_fix3, 'o/r#1', 'a' * 40, now)
            mark_handed(folder_fix3, 'o/r', [f_report['key']], now)
            fixes_after_handed = read_state(folder_fix3)[1].get('fixes')
            mark_calef_notified(folder_fix3, [f_calef['key']], now)
            fixes_after_calef = read_state(folder_fix3)[1].get('fixes')
            cases.append((
                'mark_handed and mark_calef_notified keep fixes',
                (fixes_after_handed, fixes_after_calef),
                ({'o/r#1': {'head': 'a' * 40, 'at': stamp(now)}},
                 {'o/r#1': {'head': 'a' * 40, 'at': stamp(now)}})))

            # sequence: complete read, incomplete read, complete read again
            complete = base_fixture()
            complete['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-seq1-0000-0000',
                         created=stamp(now - datetime.timedelta(days=1)))]
            complete['sources']['nifeos/one']['secret-scanning'] = [
                secret_scanning('nifeos/one', 9, validity='active',
                                created=stamp(now - datetime.timedelta(days=1)))]
            folder8e = os.path.join(work, 'state8e')
            first_result, _first_lines, _calls = run_check(complete)
            first_data = record(folder8e, first_result, now)
            first_keys = sorted(first_data['findings'])
            first_seen = {key: first_data['findings'][key]['first_seen']
                          for key in first_keys}
            first_status = status_lines(folder8e, now)
            handouts = pending(folder8e, 'nifeos/one', now)
            calef_messages = calef_unnotified(folder8e)
            mark_handed(folder8e, 'nifeos/one', [key for key, _text in handouts], now)
            mark_calef_notified(folder8e, [key for key, _text in calef_messages], now)
            marked = read_state(folder8e)[1]['findings']
            incomplete = base_fixture()
            incomplete['sources']['nifeos/one']['advisories'] = (
                complete['sources']['nifeos/one']['advisories'])
            incomplete['sources']['nifeos/one']['secret-scanning'] = {
                'error': 404, 'reason': 'Not Found'}
            incomplete['sources']['nifeos/one']['issues'] = {
                'error': 403, 'reason': 'Forbidden'}
            incomplete_result, _lines, _calls = run_check(incomplete)
            incomplete_data = record(folder8e, incomplete_result,
                                     now + datetime.timedelta(hours=1))
            incomplete_pending = pending(folder8e, 'nifeos/one',
                                         now + datetime.timedelta(hours=1))
            incomplete_calef = calef_unnotified(folder8e)
            incomplete_status = status_lines(folder8e, now + datetime.timedelta(hours=1))
            again_result, _lines, _calls = run_check(complete)
            again_data = record(folder8e, again_result, now + datetime.timedelta(hours=2))
            again_pending = pending(folder8e, 'nifeos/one',
                                    now + datetime.timedelta(hours=2))
            again_calef = calef_unnotified(folder8e)
            again_status = status_lines(folder8e, now + datetime.timedelta(hours=2))
            cases.append((
                'a failed read keeps entries, handed marks and first_seen',
                (len(handouts), len(calef_messages), len(first_data['findings']),
                 len(incomplete_data['findings']), incomplete_pending, incomplete_calef,
                 len(again_data['findings']), again_pending, again_calef,
                 incomplete_status[0].startswith('security: 2 open'),
                 again_status[0].startswith('security: 2 open'),
                 {key: again_data['findings'][key]['first_seen'] for key in first_keys}
                 == first_seen,
                 all(incomplete_data['findings'][key]['handed']
                     == marked[key]['handed']
                     and again_data['findings'][key]['handed'] == marked[key]['handed']
                     for key in first_keys)),
                (1, 1, 2, 2, [], [], 2, [], [], True, True, True, True)))

            # 9. call budget and reads only, and main(['check'])
            fixture = base_fixture()
            fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-9000-1111-2222',
                         created='2026-12-29T00:00:00Z')]
            _result, _lines, calls = run_check(fixture)
            bound = (2 * len(settings['trust']['organizations'])
                     + 4 * 3 + 2 * 1)
            closed_calls = [call[3] for call in calls if len(call) == 4
                            and call[3].startswith('repos/nifeos/one/issues?state=closed')]
            expected_since = ('repos/nifeos/one/issues?state=closed&per_page=100'
                              '&since=2026-12-29T00:00:00Z')
            budget_ok = len(calls) <= bound
            reads_only = (
                all(call[:2] == ['api', '--paginate'] for call in calls)
                and not any(arg in ('-X', '-f', '-F', 'POST', 'PATCH', 'DELETE')
                            for call in calls for arg in call))
            fixture_old = base_fixture()
            fixture_old['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-9000-1111-2222',
                         created='2026-11-01T00:00:00Z')]
            _result_old, _lines_old, calls_old = run_check(fixture_old)
            old_since = stamp(now - datetime.timedelta(days=30))
            old_closed = [call[3] for call in calls_old if len(call) == 4
                          and call[3].startswith('repos/nifeos/one/issues?state=closed')]
            cases.append((
                'calls stay within the budget and are reads only',
                (budget_ok, closed_calls, reads_only, old_closed),
                (True, [expected_since], True,
                 [f'repos/nifeos/one/issues?state=closed&per_page=100&since={old_since}'])))

            # 10. an interrupted check begins no further read
            calls = []
            call_lock = threading.Lock()
            b_started = threading.Event()
            c_started = threading.Event()
            interrupt_at = [None]

            class Interrupt(BaseException):
                pass

            def slow_run(*args):
                endpoint = args[3] if len(args) > 3 else ''
                with call_lock:
                    calls.append((time.monotonic(), endpoint))
                if endpoint == 'orgs/nifeos/repos?per_page=100&type=all':
                    return json.dumps([[
                        {'full_name': 'nifeos/a'},
                        {'full_name': 'nifeos/b'},
                        {'full_name': 'nifeos/c'},
                    ]])
                if endpoint == 'orgs/partsfoundry/repos?per_page=100&type=all':
                    return json.dumps([[]])
                if endpoint.startswith('repos/nifeos/a/'):
                    b_started.wait(5)
                    c_started.wait(5)
                    interrupt_at[0] = time.monotonic()
                    raise Interrupt('alarm')
                if endpoint.startswith('repos/nifeos/b/'):
                    b_started.set()
                    threading.Event().wait(0.5)
                    return json.dumps([[]])
                if endpoint.startswith('repos/nifeos/c/'):
                    if endpoint == 'repos/nifeos/c/security-advisories?per_page=100':
                        return json.dumps([[advisory(
                            'nifeos/c', 'GHSA-0000-0000-0009',
                            created='2026-12-29T00:00:00Z')]])
                    if endpoint.startswith('repos/nifeos/c/issues?state=open'):
                        c_started.set()
                        threading.Event().wait(0.5)
                        return json.dumps([[]])
                    return json.dumps([[]])
                raise AssertionError(f'unexpected call: {args}')

            raised = False
            try:
                check(settings, trusted=trust.Trust(
                    members=frozenset({'calef'}), bots=frozenset(),
                    settings=settings['trust']), run=slow_run, now=now)
            except Interrupt:
                raised = True
            later = [entry for entry in calls
                     if interrupt_at[0] is not None and entry[0] > interrupt_at[0]]
            closed_calls = [entry[1] for entry in calls
                            if 'issues?state=closed' in entry[1]]
            cases.append((
                'an interrupted check begins no further read',
                (raised, b_started.is_set(), c_started.is_set(), later, closed_calls),
                (True, True, True, [], [])))

            main_fixture = base_fixture()
            main_fixture['sources']['nifeos/one']['advisories'] = [
                advisory('nifeos/one', 'GHSA-0000-1111-2222')]
            fixture_path = os.path.join(work, 'main-fixture.json')
            log_path = os.path.join(work, 'main-calls.jsonl')
            with open(fixture_path, 'w', encoding='utf-8') as handle:
                json.dump(main_fixture, handle)
            with open(log_path, 'w', encoding='utf-8') as handle:
                handle.write('')
            os.environ['SECURITY_GH_FIXTURE'] = fixture_path
            os.environ['SECURITY_GH_LOG'] = log_path
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(['check'])
            expected_main = [
                'report nifeos/one GHSA-0000-1111-2222 high '
                'https://github.com/nifeos/one/security/advisories/GHSA-0000-1111-2222']
            cases.append((
                'main check prints the report lines and exits 0',
                (code, out.getvalue().splitlines(), err.getvalue()),
                (0, expected_main, '')))
    finally:
        os.environ['PATH'] = old_path
        if old_fixture is None:
            os.environ.pop('SECURITY_GH_FIXTURE', None)
        else:
            os.environ['SECURITY_GH_FIXTURE'] = old_fixture
        if old_log is None:
            os.environ.pop('SECURITY_GH_LOG', None)
        else:
            os.environ['SECURITY_GH_LOG'] = old_log
        if old_config is not None:
            os.environ['REPO_OWNER_CONFIG'] = old_config

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'security_findings.py selftest: {label}: {got!r}, want {want!r}',
                  file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'security_findings selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
