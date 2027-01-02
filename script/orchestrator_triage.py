"""Run the mechanical triage of every repository in a pass, start one `issue-triager` for each
repository whose incomplete issues still lack a field or that has old issues to revisit, and
record what was untriaged.

THE STEP. After the issue-start step and before the seats, a pass runs `triage`, called by
`Round.triage_step` (`script/orchestrator_pass.py`). It reads the untriaged issues of both
organizations once each with `triage.untriaged_search`: one GraphQL search per organization in
`[trust] organizations`, for open issues of repositories that are not archived, unassigned, that
carry none of the configured ready, closed, ignore or ledger labels, with private repositories
included. A failed or malformed search counts `triage-unread <message>`, leaves the last
`untriaged.json` as it is, and ends the step. A pass that ends before this step (for example
`slots-full`, `seat-slots`, `daily-limit`, a credit word, `github-low` or a stopped word of an
earlier step) triages nothing.

For each repository the search finds, the pass computes a digest, the `sha256` of
`json.dumps(sorted((number, updatedAt) for each issue))`. A repository whose `triage_seen` entry
holds that digest and whose last `inbox` did not stop at its budget or have an unread acceptance
is skipped, with no read of its issues and no `inbox` call. Otherwise the pass loads `trusted =
round_.trust(scripts)` once (a `ReadFailed` counts `triage-failed trust <message>` and returns),
calls `triage.inbox(repository, settings, False, False, trusted, result)` in process with stdout
captured, and after it returns drops the repository's issues from `round_.issues`, also when
`inbox` failed. `comment=False` means that `inbox` labels complete issues (held ones included),
prints `#<N> missing: <names>` for incomplete accepted issues, and posts no comment; an untrusted
issue prints `#<N> untrusted intake` and is left alone. Each captured line holding ` missing: `,
`untrusted intake` or ` not written: `, or ending with ` no priority`, is printed as `triage
<owner>/<repo> <line>`, so that the output names what was left. Each captured `#<N> triaged: `
line is added to a total for the pass, and after the loop over repositories one note `triaged
<total>` is appended when the total is over 0. The pass then writes `triage_seen[repository] =
{'digest': <digest>, 'more': <bool(result['stopped'] or result['unread'])>}` and saves, so that a
repository with an unread acceptance is read again at the next pass. A failure of `inbox` counts
`triage-failed <repository> <message>`, leaves `triage_seen` as it was, and the pass goes on to
the next repository; the lines it had already printed are forwarded and its `triaged` count is
added before that, since an issue it labelled is not visited again. After a successful search,
and not in a dry run, the pass drops every `triage_seen` entry whose repository the search did not
return, and saves. A dry run reads no issues, calls no `inbox`, starts no agent and writes nothing:
it prints `would triage <repository>`, `would revisit <repository>` or `skip triage <repository>
unchanged`, and does not write the record.

THE REVISIT LIST. From the waiting graph's accepted open issues, the pass also collects each
repository's `triage.old_issues_from_graph` up to `triage.REVISIT_LIMIT` (three), those whose
look-again date has come first, then the rest oldest creation first, and passes them to the same
`issue-triager` start as the missing-field issues of that
repository, or starts one for a repository with only old issues. A repository whose issues are
unchanged rests as for a missing-field issue. The brief names the missing-field issues and the
revisit issues separately. A malformed issue in one repository counts `triage-failed` and the
other repositories are still handled.

THE ISSUE-TRIAGER START. After a successful `inbox` for a repository, `start_triage_agent` reads
`triage.needs_fields(repository, result['issues'], labels, trusted)`: the accepted untriaged
issues that lack a field, held issues included and issues waiting on their author included, and
adds the repository's revisit issues. When there are none it does nothing. When a live row or a
queue entry has the repository as its `lane`, it counts `triage-busy <repository>`, keeps
`triage_seen[repository]['more'] = True` and starts none. Otherwise it reads
`triage_agents[repository]`: an entry with `failed` less than `HAND_OFF_MINUTES` old rests the
repository and keeps `more` true; an issue whose number has `updatedAt` equal to the stored one
rests, and no issue starts less than `TRIAGE_AGENT_HOURS` after the last start. For the issues
that are eligible, it writes `triage_agents[repository]` with `at` and their `updatedAt` values,
saves, writes the brief `triage--<owner>--<repo>.md`, counts one start and starts
`script/opencode_junior start ... --agent issue-triager --repository <repository> --parent none
--detach`. A timeout keeps the entry, so the next pass starts none; a failed start sets `failed`
to the time, clears `issues`, sets `more` true and saves, resting the repository for
`HAND_OFF_MINUTES`. The step starts at most one agent for a repository, after trying every issue
that `inbox` read. A start with a revisit issue also needs a free slot, room under the daily
start limit and credit when the pass gives them; when any is used up, it sets `more` true and no
further revisit start runs that pass. A start decrements the free slots and credit the pass
returns to its later steps.

THE RECORD AND STATUS LINES. After every successful search, and not in a dry run, the pass writes
`untriaged.json` (mode 0600, written through a temporary file and `os.replace`) in its state
folder with `at`, the time of the read, `count`, the number of issues the search returned, and
`oldest`, the earliest `createdAt` or null when the count is 0. `read_record(folder_path)` returns
the record when `at` and `oldest` parse as `YYYY-MM-DDTHH:MM:SSZ`, `count` is an integer at least
0, and `oldest` is null exactly when `count` is 0; otherwise None. `status_lines(folder_path, now)`
makes no GitHub call and returns `untriaged <n>, oldest <hours>h, read <at>` with
`max(0, int((now - oldest).total_seconds() // 3600))` hours, or `untriaged 0, read <at>`,
`untriaged: no pass has read them` when the file is absent, and `untriaged: unread` when it is
malformed.

BUGS. A pass that ends before the step in `Round.run` triages nothing. The search returns at most
1,000 issues, since GitHub search returns no more. A label changed between the search and `inbox`
is still passed to `inbox`. `result['issues']` is the list before `inbox` labelled any of it.
A repository whose `inbox` stopped at its budget is searched and read again on the next pass even
when its issues did not change. An acceptance read that keeps failing makes its repository be read
at every pass, since `result['unread']` keeps its `triage_seen` entry `more` true.

Name: provisional, minted 2026-12-30 (UTC) in nifeos/agent_workflow#1035: this module,
`UNTRIAGED_FILE`, `write_record`, `read_record`, `status_lines` and `triage`.
`AGENT_ROLE`, `AGENT_KIND`, `TRIAGE_BRIEF`, `_triage_busy`, `start_triage_agent`, the key
`triage_agents` of `pass.json` and the words `triage-busy` and `triage-timeout` are provisional,
minted 2026-12-30 (UTC) in nifeos/agent_workflow#1043. The revisit list of `triage`, the
`free`, `limit` and `allowed` arguments of `triage`, the `revisit` and `budget` arguments of
`start_triage_agent` and the `triage_step` arguments are provisional, minted 2027-01-02 (UTC) in
nifeos/agent_workflow#821.
"""

import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import tempfile

UNTRIAGED_FILE = 'untriaged.json'
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
TRIAGED_LINE = re.compile(r'^#[0-9]+ triaged: ')
AGENT_ROLE = 'issue-triager'
AGENT_KIND = 'triage'
TRIAGE_BRIEF = (
    'Triage the issues of {repository} named in this brief.\n\n'
    'Repository: https://github.com/{repository}\n'
    'Missing fields: {references}\n'
    'Revisit: {revisit}\n\n'
    'Read each issue with `agents/repo-owner/scripts/inbox.py item <owner>/<repo>#<N>` and follow '
    '`agents/issue-triager.md`. Fill missing fields only from the issue\'s own text and its '
    'trusted links, ask and hold when a fact is missing, and revisit each old issue as that '
    'definition says. Run `triage.py inbox {repository}` at the end. Never change a status or '
    'project field, or edit the body of an accepted issue whose author is outside [trust].\n')


def _parse_time(text):
    """The aware UTC time `text` names, or None when it is not a UTC stamp."""
    if not isinstance(text, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', text):
        return None
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def write_record(folder_path, at, count, oldest):
    """Write `untriaged.json` atomically, 0600 in a 0700 folder, through a temporary file."""
    os.makedirs(folder_path, mode=0o700, exist_ok=True)
    os.chmod(folder_path, 0o700)
    text = json.dumps({'at': at, 'count': count, 'oldest': oldest}, sort_keys=True) + '\n'
    fd, temporary = tempfile.mkstemp(dir=folder_path, prefix='.untriaged-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(text)
        os.replace(temporary, os.path.join(folder_path, UNTRIAGED_FILE))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def read_record(folder_path):
    """The validated `untriaged.json` record, or None when absent or malformed."""
    path = os.path.join(folder_path, UNTRIAGED_FILE)
    try:
        with open(path, encoding='utf-8') as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or set(record) != {'at', 'count', 'oldest'}:
        return None
    if _parse_time(record.get('at')) is None:
        return None
    count = record.get('count')
    if type(count) is not int or count < 0:
        return None
    oldest = record.get('oldest')
    if count == 0:
        if oldest is not None:
            return None
    elif _parse_time(oldest) is None:
        return None
    return record


def status_lines(folder_path, now):
    """The lines `script/orchestrator status` prints for the untriaged record, from the file alone."""
    path = os.path.join(folder_path, UNTRIAGED_FILE)
    if not os.path.exists(path):
        return ['untriaged: no pass has read them']
    record = read_record(folder_path)
    if record is None:
        return ['untriaged: unread']
    if record['count'] == 0:
        return [f"untriaged 0, read {record['at']}"]
    oldest = _parse_time(record['oldest'])
    hours = max(0, int((now - oldest).total_seconds() // 3600))
    return [f"untriaged {record['count']}, oldest {hours}h, read {record['at']}"]


def triage(round_, passing, free=None, limit=None, allowed=None):
    """Run `triage.inbox` once for each changed repository, record the untriaged count, and note
    `triaged <total>` once when any issue was labelled. `free`, `limit` and `allowed` bound the
    `issue-triager` starts of the pass; returns the remaining `free` and `allowed`."""
    starts_left = None
    if limit is not None:
        starts_left = max(0, limit - len(round_.memory.get('starts') or []))
    budget = {'free': free, 'starts_left': starts_left, 'allowed': allowed}
    try:
        scripts = round_.scripts()
    except passing.ReadFailed as err:
        round_.count('triage-unread', str(err))
        return budget.get('free'), budget.get('allowed')
    try:
        found = round_.read(scripts.triage.untriaged_search, scripts.settings, round_.gh_read)
    except passing.ReadFailed as err:
        round_.count('triage-unread', str(err))
        return budget.get('free'), budget.get('allowed')
    by_repository = {}
    for issue in found:
        by_repository.setdefault(issue['repository'], []).append(issue)
    dry = getattr(round_, 'dry', False)
    if not dry:
        seen = round_.memory.setdefault('triage_seen', {})
        for repository in list(seen):
            if repository not in by_repository:
                del seen[repository]
        round_.save()
        now = round_.clock()
        count = len(found)
        oldest = min(issue['createdAt'] for issue in found) if count else None
        write_record(passing.folder(round_.module), now.strftime(TIME_FORMAT), count, oldest)
    trusted = None
    triaged_total = 0
    labels = scripts.settings['labels']
    graph = round_.waiting_graph(scripts)
    graph_issues = graph.get('issues') if isinstance(graph, dict) else None
    graph_issues = graph_issues if isinstance(graph_issues, dict) else {}
    grouped = {}
    for issue in graph_issues.values():
        if issue.get('accepted'):
            grouped.setdefault(issue['repository'], []).append(issue)
    revisit = {}
    current = round_.clock()
    for repository in sorted(grouped):
        try:
            old = scripts.triage.old_issues_from_graph(
                grouped[repository], labels, current, scripts.triage.REVISIT_LIMIT)
        except scripts.triage.Failure as err:
            round_.count('triage-failed', f'{repository} {err}')
            continue
        if old:
            revisit[repository] = old
    for repository in sorted(by_repository):
        issues_for = by_repository[repository]
        digest = hashlib.sha256(json.dumps(
            sorted((issue['number'], issue['updatedAt']) for issue in issues_for)
        ).encode('utf-8')).hexdigest()
        entry = (round_.memory.get('triage_seen') or {}).get(repository)
        changed = not (isinstance(entry, dict) and entry.get('digest') == digest
                       and entry.get('more') is False)
        if not changed:
            if dry:
                print(f'skip triage {repository} unchanged')
            continue
        if dry:
            print(f'would triage {repository}')
            continue
        if trusted is None:
            try:
                trusted = round_.trust(scripts)
            except passing.ReadFailed as err:
                round_.count('triage-failed', f'trust {err}')
                return budget.get('free'), budget.get('allowed')
        result = {}
        captured = io.StringIO()
        failed = None
        try:
            with contextlib.redirect_stdout(captured):
                round_.read(scripts.triage.inbox, repository, scripts.settings,
                            False, False, trusted, result)
        except passing.ReadFailed as err:
            failed = err
        round_.issues.pop(repository, None)
        lines = captured.getvalue().splitlines()
        for line in lines:
            if (' missing: ' in line or 'untrusted intake' in line
                    or ' not written: ' in line or line.endswith(' no priority')):
                print(f'triage {repository} {line}')
        triaged_total += sum(1 for line in lines if TRIAGED_LINE.match(line))
        if failed is not None:
            round_.count('triage-failed', f'{repository} {failed}')
            continue
        seen = round_.memory.setdefault('triage_seen', {})[repository] = {
            'digest': digest,
            'more': bool(result.get('stopped') or result.get('unread'))}
        round_.save()
        start_triage_agent(round_, passing, scripts, repository, result, trusted, labels, seen,
                           revisit.pop(repository, ()), budget=budget)
    for repository in sorted(revisit):
        if dry:
            print(f'would revisit {repository}')
            continue
        start_triage_agent(round_, passing, scripts, repository, {'issues': []}, trusted,
                           labels, {}, revisit=revisit[repository], budget=budget)
    if triaged_total > 0:
        round_.notes.append(f'triaged {triaged_total}')
    return budget.get('free'), budget.get('allowed')


def _stamp(now):
    return now.strftime(TIME_FORMAT)


def _triage_busy(round_, repository):
    """Whether a live row or a queue entry has `repository` as its lane."""
    state = round_.module.snapshot()
    wanted = repository.lower()
    for row in state.get('rows') or []:
        if (isinstance(row, dict) and round_.module.is_alive(row.get('pid'))
                and isinstance(row.get('lane'), str) and row['lane'].lower() == wanted):
            return True
    for entry in state.get('queue') or []:
        if (isinstance(entry, dict) and isinstance(entry.get('lane'), str)
                and entry['lane'].lower() == wanted):
            return True
    return False


def start_triage_agent(round_, passing, scripts, repository, result, trusted, labels, seen,
                       revisit=(), budget=None):
    """Start one `issue-triager` for the accepted untriaged issues `inbox` read that still lack a
    field and the repository's revisit issues. `triage_agents` is written before the start; a
    timeout keeps it, a failed start rests the repository `HAND_OFF_MINUTES`, and an unchanged
    issue rests until its `updatedAt` differs from the one its last agent started with, with at
    least `TRIAGE_AGENT_HOURS` between agents."""
    try:
        needed = round_.read(scripts.triage.needs_fields, repository,
                             result.get('issues') or [], labels, trusted)
    except passing.ReadFailed as err:
        round_.count('triage-failed', f'{repository} {err}')
        seen['more'] = True
        round_.save()
        return
    field_numbers = {str(issue['number']) for issue in needed}
    candidates = [(issue, 'field') for issue in needed]
    candidates += [(issue, 'revisit') for issue in revisit
                   if str(issue['number']) not in field_numbers]
    if not candidates:
        return
    has_revisit = any(kind == 'revisit' for _issue, kind in candidates)
    if has_revisit and budget is not None and (
            (budget.get('free') is not None and budget['free'] <= 0)
            or (budget.get('starts_left') is not None and budget['starts_left'] <= 0)
            or (budget.get('allowed') is not None and budget['allowed'] <= 0)):
        seen['more'] = True
        round_.save()
        return
    if _triage_busy(round_, repository):
        round_.count('triage-busy', repository)
        seen['more'] = True
        round_.save()
        return
    memory = round_.memory.setdefault('triage_agents', {})
    entry = memory.get(repository)
    now = round_.clock()
    if isinstance(entry, dict) and entry.get('failed'):
        failed = _parse_time(entry['failed'])
        if failed is not None and now - failed < datetime.timedelta(
                minutes=passing.HAND_OFF_MINUTES):
            seen['more'] = True
            round_.save()
            return
    last = entry.get('issues') if isinstance(entry, dict) else None
    last = last if isinstance(last, dict) else {}
    started = _parse_time(entry.get('at')) if last and isinstance(entry, dict) else None
    eligible = []
    rested = False
    for issue, kind in candidates:
        number = str(issue['number'])
        updated = issue.get('updatedAt')
        if number in last and last[number] == updated:
            continue
        if started is not None and now - started < datetime.timedelta(
                hours=passing.TRIAGE_AGENT_HOURS):
            rested = True
            continue
        eligible.append((issue, kind))
    if not eligible:
        if rested:
            seen['more'] = True
            round_.save()
        return
    root = round_.run_root()
    if root is None:
        return
    issues = {key: value for key, value in last.items()
              if key in {str(issue['number']) for issue, _kind in candidates}}
    for issue, _kind in eligible:
        issues[str(issue['number'])] = issue.get('updatedAt')
    written = {'at': _stamp(now), 'issues': issues}
    memory[repository] = written
    round_.save()
    references = ' '.join(f"{repository}#{issue['number']}"
                          for issue, kind in eligible if kind == 'field') or 'none'
    revisit_refs = ' '.join(f"{repository}#{issue['number']}"
                            for issue, kind in eligible if kind == 'revisit') or 'none'
    text = TRIAGE_BRIEF.format(repository=repository, references=references,
                               revisit=revisit_refs)
    brief = round_.write_brief(
        'triage--' + repository.replace('/', '--') + '.md', text)
    at = round_.count_start()
    outcome = round_.begin(
        ['start', root, brief, '--agent', AGENT_ROLE, '--repository', repository,
         '--parent', 'none', '--detach'], at, AGENT_KIND, repository, root)
    if outcome == 'failed':
        written['failed'] = _stamp(round_.clock())
        written.pop('issues', None)
        seen['more'] = True
        round_.save()
    elif budget is not None and outcome in ('started', 'queued', 'timeout'):
        if budget.get('free') is not None:
            budget['free'] = max(0, budget['free'] - 1)
        if budget.get('starts_left') is not None:
            budget['starts_left'] = max(0, budget['starts_left'] - 1)
        if budget.get('allowed') is not None:
            budget['allowed'] = max(0, budget['allowed'] - 1)
        if outcome in ('queued', 'timeout'):
            budget['free'] = 0
