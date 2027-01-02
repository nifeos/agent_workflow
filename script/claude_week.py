"""The Claude week limit: whether Claude work starts, from a share of the Claude week on.

From `claude_week_limit` (default 0.90) of the Claude week on, a pass and `script/review_wait`
start a Claude review or the stronger engineer only for urgent work, a repair of a red `main`,
and security work whose issue is urgent or high; everything else waits until the reset. A
review stays on the review queue with `week_reason`, spends no try and starts in the order of
work after the reset; a lane's stronger engineer is counted on the pass line and retried next pass.
The pass notes when `claude-usage.json` is unreadable or old, which counts as below the limit.

The settings are `[host]` `claude_week_limit` (0.90), `claude_week_reset` (a UTC time such as
`2027-01-02T00:00:00Z`, or None) and `claude_seniors_at_limit` (1); `claude_seniors` bounds the
live Claude seniors when the week limit does not apply, and `claude_seniors_at_limit` while it
does. A checkout older than these keys refuses a policy file that holds them.

Name: provisional, `claude_week`, `read`, `allowed`, `senior_cap`, `references`, `level_of`,
`red_main`, `security_work` and `selftest`, minted 2026-12-30 (UTC) by lane/1092-claude-usage-limit
in nifeos/agent_workflow#1092.
"""

import datetime
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile

DEFAULT_LIMIT = 0.90
LEVELS = ('low', 'medium', 'high', 'urgent')
DEFAULT_LEVEL = 'medium'
UTC_TIME = '%Y-%m-%dT%H:%M:%SZ'

_model_capabilities = None


def _load_model_capabilities():
    """`script/model_capabilities.py` by path, cached, with no `__pycache__` in the checkout."""
    global _model_capabilities
    if _model_capabilities is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model_capabilities')
        saved = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            loader = importlib.machinery.SourceFileLoader(
                'claude_week_model_capabilities', path)
            spec = importlib.util.spec_from_loader(loader.name, loader)
            module = importlib.util.module_from_spec(spec)
            loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = saved
        _model_capabilities = module
    return _model_capabilities


def _parse_time(text):
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text, UTC_TIME).replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def _raw_read(env):
    """The `read` text of `claude-usage.json` beside the state file, or None."""
    mc = _load_model_capabilities()
    try:
        path = os.path.join(os.path.dirname(mc._orchestrator().default_state_path(env)),
                            'claude-usage.json')
        with open(path, encoding='utf-8') as f:
            record = json.load(f)
    except Exception:
        return None
    if isinstance(record, dict) and isinstance(record.get('read'), str):
        return record['read']
    return None


def read(policy, env=None, now=None):
    """The reading of `claude-usage.json` for `policy` at `now`, an aware UTC time that is the
    present one when None.

    Returns a dict with `limited` (bool), `reason` (the one-line limit reason or None), `note`
    (`claude-usage-unread (<problem>)` or `claude-usage-old (<detail>)`, or None), `week` (the
    record's number or None), `problem` (None, `missing`, `unreadable`, `invalid` or `old`),
    `reset` (the policy's `claude_week_reset` text or None) and `record` (the parsed record or
    None). A valid record read before a reset that has passed counts as `old`.
    """
    env = os.environ if env is None else env
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    mc = _load_model_capabilities()
    record, problem = mc.claude_usage_record(env, now)
    reset = policy.get('claude_week_reset')
    detail = None
    if problem is None:
        reset_at = _parse_time(reset)
        if reset_at is not None and reset_at <= now:
            read_at = _parse_time(record.get('read'))
            if read_at is not None and read_at < reset_at:
                problem = 'old'
                detail = f"read {record.get('read')} before the reset {reset}"
    elif problem == 'old':
        raw = _raw_read(env)
        parsed = _parse_time(raw)
        if parsed is not None and parsed > now:
            detail = f'read {raw} is in the future'
        elif raw is not None:
            detail = f'read {raw} is older than {mc.CLAUDE_USAGE_HOURS} hours'
        else:
            detail = 'read is old'
    note = None
    if problem in ('missing', 'unreadable', 'invalid'):
        note = f'claude-usage-unread ({problem})'
    elif problem == 'old':
        note = f'claude-usage-old ({detail})'
    week = record.get('week') if isinstance(record, dict) else None
    limit = policy.get('claude_week_limit', DEFAULT_LIMIT)
    limited = (problem is None and isinstance(week, (int, float))
               and not isinstance(week, bool) and week >= limit)
    reason = None
    if limited:
        reason = (f'Claude week limit {limit:.2f} reached (week {week:.2f}); '
                  f'reset {reset or "not set"}')
    return {'limited': limited, 'reason': reason, 'note': note, 'week': week,
            'problem': problem, 'reset': reset, 'record': record}


def allowed(level, security, red_main):
    """Whether Claude may start work of `level`, `security` and `red_main` under the week limit:
    red `main`, urgent work, or security work whose issue is high."""
    return bool(red_main or level == 'urgent' or (security and level == 'high'))


def senior_cap(policy, limited):
    """The most live Claude seniors that may run: `claude_seniors_at_limit` while the week limit
    applies, else `claude_seniors` when over 0, else None (no cap)."""
    if limited:
        return policy.get('claude_seniors_at_limit', 1)
    seniors = policy.get('claude_seniors')
    if isinstance(seniors, int) and not isinstance(seniors, bool) and seniors > 0:
        return seniors
    return None


def references(node, graph, triage, deps, status):
    """The lowercased issue refs of the pull request node: its closing issues, its `Part of`
    refs and every accepted open issue whose `Blocked-by:` line names the pull request."""
    repository = (node.get('repository') or {}).get('nameWithOwner')
    if not repository:
        repository = str(node.get('pull_request') or '').partition('#')[0]
    found = set()
    closing = node['closingIssuesReferences']['nodes']
    if not isinstance(closing, list):
        raise ValueError('closingIssuesReferences')
    for each in closing:
        found.add(f"{each['repository']['nameWithOwner']}#{each['number']}".lower())
    for match in status.PART_OF.finditer(status.strip_code(node.get('body') or '')):
        ref_repo = match.group(1) or repository
        found.add(f'{ref_repo}#{int(match.group(2))}'.lower())
    target = node['pull_request'].lower()
    for issue in (graph.get('issues') or {}).values():
        if not issue.get('accepted'):
            continue
        if issue.get('state') not in (None, 'OPEN'):
            continue
        if triage.names(issue) & {'needs-bench', 'needs-architect'}:
            continue
        if issue.get('title') == triage.CLEANUP_TITLE:
            continue
        for kind, named in deps.refs(issue.get('body') or '', issue['repository']):
            if kind == 'blocked-by' and named.lower() == target:
                found.add(issue['ref'].lower())
                break
    return found


def level_of(node, graph, triage, deps, status):
    """The highest level in `triage.LEVELS` of the pull request's references in `graph['order']`,
    ignoring an entry whose level is None or unknown, or `medium` when none."""
    levels = triage.LEVELS
    order = graph.get('order') or {}
    best = None
    for ref in references(node, graph, triage, deps, status):
        entry = order.get(ref)
        if not isinstance(entry, dict):
            continue
        level = entry.get('level')
        if level is None or level not in levels:
            continue
        if best is None or levels.index(level) > levels.index(best):
            best = level
    return DEFAULT_LEVEL if best is None else best


def red_main(node, graph, triage, deps, status):
    """True when one of the pull request's references is an issue in `graph['issues']` with the
    `main-red` label."""
    issues = graph.get('issues') or {}
    for ref in references(node, graph, triage, deps, status):
        issue = issues.get(ref)
        if isinstance(issue, dict) and 'main-red' in triage.names(issue):
            return True
    return False


def security_work(node, pr, senior_model, fallback, files):
    """True when the pull request is security work by the test of `script/senior_model`. With
    `files` true the node has files and issue labels, and an unstated or malformed `Security: no`
    line counts as security; without files the node's pull request labels and closing issue refs
    are passed to `senior_model.security_reason`, and a class line other than `no` counts."""
    if files:
        if senior_model.security_reason(*fallback.class_arguments(node, pr)) is not None:
            return True
        return not senior_model.class_statements(
            list(fallback.lines(node.get('body') or '')))[1]
    labels_field = node.get('labels')
    raw_labels = labels_field.get('nodes') if isinstance(labels_field, dict) else []
    labels = []
    for label in raw_labels if isinstance(raw_labels, list) else []:
        name = label.get('name') if isinstance(label, dict) else label
        if isinstance(name, str):
            labels.append(name)
    closing = node.get('closingIssuesReferences')
    raw_issues = closing.get('nodes') if isinstance(closing, dict) else []
    issues = []
    for issue in raw_issues if isinstance(raw_issues, list) else []:
        if not isinstance(issue, dict):
            continue
        repository_field = issue.get('repository')
        name = repository_field.get('nameWithOwner') \
            if isinstance(repository_field, dict) else None
        number = issue.get('number')
        if isinstance(name, str) and isinstance(number, int) and not isinstance(number, bool):
            issues.append((name, number))
    repository = pr.partition('#')[0] if isinstance(pr, str) else ''
    body = node.get('body')
    body = body if isinstance(body, str) else ''
    if senior_model.security_reason(repository, body, labels, issues, [], []) is not None:
        return True
    return senior_model.class_line(list(fallback.lines(body))) != 'no'


def selftest():
    cases = []

    def check(label, got, want):
        cases.append((label, got, want))

    now = datetime.datetime(2026, 12, 31, 12, 0, 0, tzinfo=datetime.timezone.utc)
    stamp = now.strftime(UTC_TIME)
    future_reset = '2027-01-02T00:00:00Z'
    past_reset = '2026-12-31T11:00:00Z'

    with tempfile.TemporaryDirectory() as tmp:
        env = {'XDG_STATE_HOME': os.path.join(tmp, 'state')}
        folder = os.path.join(tmp, 'state', 'agent_workflow')
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, 'claude-usage.json')

        def write(text):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)

        def usage(read=stamp, week=0.90, status='allowed'):
            write(json.dumps({'read': read, 'status': status, 'week': week}))

        def fields(reading):
            return (reading['limited'], reading['reason'], reading['note'], reading['week'],
                    reading['problem'], reading['reset'])

        base = {'claude_week_limit': 0.90, 'claude_week_reset': future_reset}
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        check('read: missing', fields(read(base, env, now)),
              (False, None, 'claude-usage-unread (missing)', None, 'missing', future_reset))
        write('{bad')
        check('read: unreadable', fields(read(base, env, now)),
              (False, None, 'claude-usage-unread (unreadable)', None, 'unreadable',
               future_reset))
        usage(week=True)
        check('read: invalid', fields(read(base, env, now)),
              (False, None, 'claude-usage-unread (invalid)', None, 'invalid', future_reset))
        old_read = (now - datetime.timedelta(hours=2)).strftime(UTC_TIME)
        usage(read=old_read, week=0.90)
        check('read: old by age', fields(read(base, env, now)),
              (False, None, f'claude-usage-old (read {old_read} is older than 2 hours)',
               None, 'old', future_reset))
        ahead = (now + datetime.timedelta(hours=1)).strftime(UTC_TIME)
        usage(read=ahead, week=0.90)
        check('read: old in the future', fields(read(base, env, now)),
              (False, None, f'claude-usage-old (read {ahead} is in the future)',
               None, 'old', future_reset))
        before_reset = '2026-12-31T10:30:00Z'
        usage(read=before_reset, week=0.90)
        past = {**base, 'claude_week_reset': past_reset}
        check('read: before a passed reset', fields(read(past, env, now)),
              (False, None,
               f'claude-usage-old (read {before_reset} before the reset {past_reset})',
               0.90, 'old', past_reset))
        usage(read=before_reset, week=0.93)
        check('read: before a passed reset at 0.93', read(past, env, now)['limited'], False)
        usage(read=stamp, week=0.89)
        check('read: valid at 0.89', fields(read(base, env, now)),
              (False, None, None, 0.89, None, future_reset))
        usage(read=stamp, week=0.90)
        check('read: valid at 0.90',
              fields(read(base, env, now)),
              (True,
               f'Claude week limit 0.90 reached (week 0.90); reset {future_reset}',
               None, 0.90, None, future_reset))
        no_reset = {'claude_week_limit': 0.90, 'claude_week_reset': None}
        check('read: no reset reason', read(no_reset, env, now)['reason'],
              'Claude week limit 0.90 reached (week 0.90); reset not set')
        usage(read=stamp, week=0.90)
        check('read: fresh after a passed reset',
              (read(past, env, now)['limited'], read(past, env, now)['problem']),
              (True, None))
        check('read: record kept', read(base, env, now)['record']['week'], 0.90)

    check('allowed: urgent', allowed('urgent', False, False), True)
    check('allowed: high security', allowed('high', True, False), True)
    check('allowed: urgent security', allowed('urgent', True, False), True)
    check('allowed: medium security', allowed('medium', True, False), False)
    check('allowed: low security', allowed('low', True, False), False)
    check('allowed: medium', allowed('medium', False, False), False)
    check('allowed: red main', allowed('medium', False, True), True)

    check('senior_cap: limited 0', senior_cap({'claude_seniors_at_limit': 0,
                                               'claude_seniors': 5}, True), 0)
    check('senior_cap: limited 1', senior_cap({'claude_seniors_at_limit': 1,
                                               'claude_seniors': 5}, True), 1)
    check('senior_cap: limited 3', senior_cap({'claude_seniors_at_limit': 3,
                                               'claude_seniors': 0}, True), 3)
    check('senior_cap: normal 0', senior_cap({'claude_seniors': 0}, False), None)
    check('senior_cap: normal None', senior_cap({'claude_seniors': None}, False), None)
    check('senior_cap: normal 5', senior_cap({'claude_seniors': 5}, False), 5)

    class Status:
        PART_OF = __import__('re').compile(
            r'(?<!\w)Part\s+of\s+(?:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+))?#([1-9][0-9]*)\b',
            __import__('re').I)

        @staticmethod
        def strip_code(text):
            return text

    class Deps:
        @staticmethod
        def refs(body, repository):
            for line in (body or '').split('\n'):
                if line.startswith('Blocked-by:'):
                    yield ('blocked-by', f'{repository}#{line.split("#", 1)[1].strip()}')

    class Triage:
        LEVELS = LEVELS
        CLEANUP_TITLE = 'Cleanup: small findings'

        @staticmethod
        def names(issue):
            return {label['name'] for label in issue.get('labels', [])}

    node = {'pull_request': 'o/r#9', 'repository': {'nameWithOwner': 'o/r'},
            'body': 'Part of o/r#5\nBlocked-by: o/r#99',
            'closingIssuesReferences': {'nodes': [
                {'repository': {'nameWithOwner': 'o/r'}, 'number': 1}]}}
    graph = {
        'issues': {
            'o/r#1': {'ref': 'o/r#1', 'repository': 'o/r', 'accepted': True,
                      'title': 'one', 'body': '', 'labels': [{'name': 'main-red'}]},
            'o/r#3': {'ref': 'o/r#3', 'repository': 'o/r', 'accepted': True,
                      'title': 'three', 'body': 'Blocked-by: o/r#9', 'labels': []},
            'o/r#4': {'ref': 'o/r#4', 'repository': 'o/r', 'accepted': True,
                      'title': 'four', 'body': 'Blocked-by: o/r#9',
                      'labels': [{'name': 'needs-bench'}]},
            'o/r#5': {'ref': 'o/r#5', 'repository': 'o/r', 'accepted': True,
                      'title': 'five', 'body': '', 'labels': []},
        },
        'order': {'o/r#1': {'level': 'high'}, 'o/r#3': {'level': 'urgent'},
                  'o/r#5': {'level': 'low'}, 'o/r#99': {'level': None}},
    }
    refs = references(node, graph, Triage, Deps, Status)
    check('references', sorted(refs), ['o/r#1', 'o/r#3', 'o/r#5'])
    check('level_of: highest', level_of(node, graph, Triage, Deps, Status), 'urgent')
    check('level_of: none is medium',
          level_of({**node, 'closingIssuesReferences': {'nodes': []}, 'body': ''},
                   {'issues': {}, 'order': {'o/r#99': {'level': 'bogus'}}},
                   Triage, Deps, Status), 'medium')
    check('red_main: main-red reference', red_main(node, graph, Triage, Deps, Status), True)
    check('red_main: none',
          red_main({**node, 'closingIssuesReferences': {'nodes': []}, 'body': ''},
                   graph, Triage, Deps, Status), False)

    class SeniorModel:
        @staticmethod
        def security_reason(*args):
            if len(args) != 6:
                return None
            _repository, body, labels, issues, issue_labels, _paths = args
            if 'security' in labels or 'security' in issue_labels:
                return 'it carries the security label'
            if any(name.lower() == 'nifeos/agent_workflow' and number == 156
                   for name, number in issues):
                return 'its issue is nifeos/agent_workflow#156, a security lane'
            if 'nifeos/agent_workflow#156' in body:
                return 'its issue is nifeos/agent_workflow#156, a security lane'
            if 'Security: yes' in body:
                return 'its body says Security: yes'
            return None

        @staticmethod
        def class_statements(lines):
            return (False, any(line.strip() == 'Security: no' for line in lines), None)

        @staticmethod
        def class_line(lines):
            if any(line.strip() == 'Security: yes' for line in lines):
                return 'yes'
            if any(line.strip() == 'Security: no' for line in lines):
                return 'no'
            return None

    class Fallback:
        @staticmethod
        def lines(text):
            return text.split('\n')

        @staticmethod
        def class_arguments(_node, _pr):
            return ()

    check('security_work: files, Security: no',
          security_work({'body': 'Security: no'}, 'o/r#9', SeniorModel, Fallback, True), False)
    check('security_work: files, unstated',
          security_work({'body': 'text'}, 'o/r#9', SeniorModel, Fallback, True), True)
    check('security_work: no files, security label',
          security_work({'body': 'Security: no', 'labels': {'nodes': [{'name': 'security'}]}},
                        'o/r#9', SeniorModel, Fallback, False), True)
    check('security_work: no files, Security: yes',
          security_work({'body': 'Security: yes', 'labels': {'nodes': []}},
                        'o/r#9', SeniorModel, Fallback, False), True)
    check('security_work: no files, Security: no',
          security_work({'body': 'Security: no', 'labels': {'nodes': []}},
                        'o/r#9', SeniorModel, Fallback, False), False)
    check('security_work: no files, closing issue nifeos/agent_workflow#156',
          security_work({'body': 'Security: no', 'labels': {'nodes': []},
                         'closingIssuesReferences': {'nodes': [
                             {'number': 156,
                              'repository': {'nameWithOwner': 'nifeos/agent_workflow'}}]}},
                        'o/r#9', SeniorModel, Fallback, False), True)
    check('security_work: no files, body names nifeos/agent_workflow#156',
          security_work({'body': 'Part of nifeos/agent_workflow#156\nSecurity: no',
                         'labels': {'nodes': []}},
                        'o/r#9', SeniorModel, Fallback, False), True)

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'claude_week selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'claude_week selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(selftest() if '--selftest' in sys.argv[1:] else 2)
