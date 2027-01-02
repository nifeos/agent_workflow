"""Compute what each step cost beside what it caught, for `script/lane_measures summary` and
`script/lane_tokens report`.

It writes nothing and changes no store; it opens the opencode store read-only. It reads the agent
ledger's run rows to place each session message and each Claude Code file in the step that was
running at its time: a run row's `step` holds from its `time` until the agent's next run row, and
a moment before the agent's first run row is `no run row`. The weights are input 1.0, cache write
1.25, cache read 0.1 and output 5.0, the same weights as `script/lane_tokens`. Findings come from
each review's parsed measures, by severity when the line carries severities and as `unclassified`
on an old-form line. An escaped defect counts for the step its `Should have caught` field names
when that is one of `script/agent_id`'s steps, else for `no step`.

Name: provisional. The names in this module were minted 2026-12-30 (UTC) by
lane/907-review-finding-value.
"""

import bisect
import datetime
import glob
import importlib.machinery
import importlib.util
import json
import os
import sqlite3
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT_ID_PATH = os.path.join(ROOT, 'script', 'agent_id')
TRIAGE_PATH = os.path.join(ROOT, 'agents', 'repo-owner', 'scripts', 'triage.py')

NO_RUN_ROW = 'no run row'
NO_STEP = 'no step'
SEVERITIES = ('blocking', 'should_fix', 'nit', 'question')
UNCLASSIFIED = 'unclassified'
FIELDS = ('input', 'output', 'cache_read', 'cache_write')
WEIGHTS = {'input': 1.0, 'cache_write': 1.25, 'cache_read': 0.1, 'output': 5.0}

_AGENT_ID = None
_TRIAGE = None


def _load(name, path):
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader(name, path)
        spec = importlib.util.spec_from_loader(name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def load_agent_id():
    global _AGENT_ID
    if _AGENT_ID is None:
        _AGENT_ID = _load('agent_id', AGENT_ID_PATH)
    return _AGENT_ID


def load_triage():
    global _TRIAGE
    if _TRIAGE is None:
        _TRIAGE = _load('triage', TRIAGE_PATH)
    return _TRIAGE


def ledger_index(path):
    """`(handle_map, runs)` from the ledger's launch, handle and run rows."""
    ids = load_agent_id()
    rows = ids.read_rows(path, ('launch', 'handle', 'run'))
    records = ids.agents(rows)
    handle_map = {}
    handle_start = {}
    for record in records.values():
        handle = record.get('handle')
        if not isinstance(handle, str):
            continue
        start = record.get('start') or ''
        if handle not in handle_map or start >= handle_start[handle]:
            handle_map[handle] = record.get('agent')
            handle_start[handle] = start
    collected = {}
    for row in rows:
        if row.get('row') != 'run':
            continue
        agent = row.get('agent')
        if not isinstance(agent, str) or agent not in records:
            continue
        step = row.get('step')
        if step not in ids.STEPS:
            continue
        time = row.get('time')
        if not isinstance(time, str):
            continue
        try:
            moment = datetime.datetime.strptime(time, '%Y-%m-%dT%H:%M:%SZ')
        except ValueError:
            continue
        moment = moment.replace(tzinfo=datetime.timezone.utc)
        collected.setdefault(agent, []).append((moment, step))
    runs = {}
    for agent, entries in collected.items():
        entries.sort(key=lambda item: item[0])
        runs[agent] = ([item[0] for item in entries], [item[1] for item in entries])
    return handle_map, runs


def step_at(runs, agent, moment):
    """The step of the newest run row of `agent` at or before `moment`, else `NO_RUN_ROW`."""
    entry = runs.get(agent) if agent is not None else None
    if entry is None:
        return NO_RUN_ROW
    times, steps = entry
    index = bisect.bisect_right(times, moment) - 1
    if index < 0:
        return NO_RUN_ROW
    return steps[index]


def empty_row():
    return {'sessions': set(), 'input': 0, 'output': 0, 'cache_read': 0, 'cache_write': 0,
            'messages': 0}


def add_message(rows, step, session, fields):
    row = rows.get(step)
    if row is None:
        row = empty_row()
        rows[step] = row
    row['sessions'].add(session)
    for field in FIELDS:
        row[field] += fields.get(field) or 0
    row['messages'] += 1


def equivalent(row):
    return sum(row[field] * WEIGHTS[field] for field in FIELDS)


def norm(text):
    return ' '.join((text or '').split()).lower()[:300]


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ' '.join(block.get('text', '') for block in content if isinstance(block, dict))
    return ''


def usage_of(record):
    message = record.get('message') or {}
    usage = message.get('usage') or {}
    if not usage:
        return None
    return {
        'input': usage.get('input_tokens', 0) or 0,
        'output': usage.get('output_tokens', 0) or 0,
        'cache_read': usage.get('cache_read_input_tokens', 0) or 0,
        'cache_write': usage.get('cache_creation_input_tokens', 0) or 0,
    }


def moment_of(record):
    stamp = record.get('timestamp') or ''
    if not stamp:
        return None
    try:
        return datetime.datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    except ValueError:
        return None


def claude_scan(root, since, until, index=None):
    """`(files, calls, step_rows)` from the Claude Code store under `root`."""
    files = []
    calls = {}
    step_rows = {}
    if index is not None:
        handle_map, runs = index
    else:
        handle_map, runs = None, None
    paths = sorted(glob.glob(os.path.join(root, '**', '*.jsonl'), recursive=True))
    for path in paths:
        try:
            if os.path.getmtime(path) < since.timestamp():
                continue
        except OSError:
            continue
        is_sub = os.sep + 'subagents' + os.sep in path
        stem = os.path.splitext(os.path.basename(path))[0]
        if is_sub:
            handle = stem[len('agent-'):] if stem.startswith('agent-') else stem
        else:
            handle = 'session-' + stem
        summary = {'path': path, 'is_sub': is_sub, 'first_user': None, 'seen': False,
                   'input': 0, 'output': 0, 'cache_read': 0, 'cache_write': 0, 'messages': 0}
        try:
            handle_file = open(path, encoding='utf-8', errors='replace')
        except OSError:
            continue
        with handle_file:
            for line in handle_file:
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                kind = record.get('type')
                if kind == 'user':
                    if is_sub and summary['first_user'] is None:
                        summary['first_user'] = text_of(
                            (record.get('message') or {}).get('content'))
                    continue
                if kind != 'assistant':
                    continue
                for block in (record.get('message') or {}).get('content') or []:
                    if not isinstance(block, dict):
                        continue
                    if block.get('type') != 'tool_use':
                        continue
                    if block.get('name') not in ('Agent', 'Task'):
                        continue
                    tool = block.get('input') or {}
                    calls[norm(tool.get('prompt'))] = tool.get('subagent_type') or 'other'
                moment = moment_of(record)
                tokens = usage_of(record)
                if moment is None or tokens is None:
                    continue
                if not (since <= moment <= until):
                    continue
                for field in FIELDS:
                    summary[field] += tokens[field]
                summary['messages'] += 1
                summary['seen'] = True
                if index is not None:
                    agent = handle_map.get(handle)
                    step = step_at(runs, agent, moment)
                    add_message(step_rows, step, path, tokens)
        files.append(summary)
    return files, calls, step_rows


def opencode_steps(db, since, until, index):
    """`(step_rows, error)` from the opencode store, opened read-only."""
    handle_map, runs = index
    step_rows = {}
    uri = 'file:%s?mode=ro' % urllib.parse.quote(db)
    connection = None
    try:
        connection = sqlite3.connect(uri, uri=True)
        start = int(since.timestamp() * 1000)
        end = int(until.timestamp() * 1000)
        cursor = connection.execute(
            "select session_id, time_created, data from session_message "
            "where type = 'assistant' and time_created >= ? and time_created <= ?",
            (start, end))
        for session_id, time_created, data in cursor:
            try:
                record = json.loads(data)
            except (ValueError, TypeError):
                continue
            if not isinstance(record, dict):
                continue
            tokens = record.get('tokens') or {}
            if not tokens or not isinstance(tokens, dict):
                continue
            agent = handle_map.get(session_id)
            moment = datetime.datetime.fromtimestamp(time_created / 1000, datetime.timezone.utc)
            step = step_at(runs, agent, moment)
            cache = tokens.get('cache') or {}
            if not isinstance(cache, dict):
                cache = {}
            fields = {
                'input': tokens.get('input', 0) or 0,
                'output': (tokens.get('output', 0) or 0) + (tokens.get('reasoning', 0) or 0),
                'cache_read': cache.get('read', 0) or 0,
                'cache_write': cache.get('write', 0) or 0,
            }
            add_message(step_rows, step, session_id, fields)
        return step_rows, None
    except sqlite3.Error as error:
        return None, str(error)
    finally:
        if connection is not None:
            try:
                connection.close()
            except sqlite3.Error:
                pass


def finding_rows(measures_list):
    """`{step: {severity: [useful, findings]}}` for the two review steps."""
    rows = {
        'plan-review': {sev: [0, 0] for sev in SEVERITIES + (UNCLASSIFIED,)},
        'code-review': {sev: [0, 0] for sev in SEVERITIES + (UNCLASSIFIED,)},
    }
    for measures in measures_list:
        if not measures:
            continue
        for key, step in (('plan', 'plan-review'), ('code', 'code-review')):
            review = measures.get(key)
            if review is None:
                continue
            severities = review.get('severities')
            if severities is None:
                rows[step][UNCLASSIFIED][0] += review.get('useful', 0)
                rows[step][UNCLASSIFIED][1] += review.get('findings', 0)
            else:
                for severity in SEVERITIES:
                    counts = severities.get(severity) or [0, 0]
                    rows[step][severity][0] += counts[0]
                    rows[step][severity][1] += counts[1]
    return rows


def escaped_rows(issues):
    """`{step: count}` for the escaped defects, by their `Should have caught` field."""
    ids = load_agent_id()
    triage = load_triage()
    rows = {}
    for issue in issues:
        value = triage.field_text((issue or {}).get('body') or '', ('should have caught',))
        value = (value or '').strip().lower()
        step = value if value in ids.STEPS else NO_STEP
        rows[step] = rows.get(step, 0) + 1
    return rows


def merge_token_rows(*dicts):
    """One `{step: row}` from several, summing tokens and messages and unioning sessions."""
    merged = {}
    for rows in dicts:
        for step, row in (rows or {}).items():
            target = merged.get(step)
            if target is None:
                target = empty_row()
                merged[step] = target
            for field in FIELDS:
                target[field] += row.get(field, 0) or 0
            target['messages'] += row.get('messages', 0) or 0
            target['sessions'] |= set(row.get('sessions') or ())
    return merged


def step_table_data(token_rows, finding_rows, escaped_rows):
    """`{'steps': [...], 'total': {...}}` for the per-step table."""
    ids = load_agent_id()
    order = list(ids.STEPS) + [NO_RUN_ROW, NO_STEP]
    rows = []
    for step in order:
        token = token_rows.get(step) or empty_row()
        findings = finding_rows.get(step) if step in ('plan-review', 'code-review') else None
        rows.append({
            'step': step,
            'sessions': len(token.get('sessions') or ()),
            'tokens': int(round(equivalent(token))),
            'share': 0.0,
            'findings': findings,
            'escaped': int(escaped_rows.get(step, 0)),
        })
    total_tokens = sum(row['tokens'] for row in rows)
    for row in rows:
        row['share'] = 100.0 * row['tokens'] / total_tokens if total_tokens else 0.0
    total_findings = {sev: [0, 0] for sev in SEVERITIES + (UNCLASSIFIED,)}
    for review in ('plan-review', 'code-review'):
        found = finding_rows.get(review) or {}
        for severity in total_findings:
            counts = found.get(severity) or [0, 0]
            total_findings[severity][0] += counts[0]
            total_findings[severity][1] += counts[1]
    total = {
        'sessions': sum(row['sessions'] for row in rows),
        'tokens': total_tokens,
        'share': 100.0 if total_tokens else 0.0,
        'findings': total_findings,
        'escaped': sum(row['escaped'] for row in rows),
    }
    return {'steps': rows, 'total': total}


def step_table_text(data):
    """The per-step table as Markdown, ending with a newline."""
    headers = ('step', 'sessions', 'tokens', 'share', 'blocking', 'should fix', 'nit',
               'question', 'unclassified', 'escaped')
    columns = SEVERITIES + (UNCLASSIFIED,)

    def finding_cells(findings):
        if findings is None:
            return ['-'] * len(columns)
        return [f'{findings[sev][0]}/{findings[sev][1]}' for sev in columns]

    lines = ['| ' + ' | '.join(headers) + ' |', '|' + '---|' * len(headers)]
    for row in data['steps']:
        cells = [row['step'], str(row['sessions']), f"{row['tokens']:,}",
                 f"{row['share']:.1f}%"] + finding_cells(row['findings']) + [str(row['escaped'])]
        lines.append('| ' + ' | '.join(cells) + ' |')
    total = data['total']
    cells = ['total', str(total['sessions']), f"{total['tokens']:,}",
             f"{total['share']:.1f}%"] + finding_cells(total['findings']) + [str(total['escaped'])]
    lines.append('| ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines) + '\n'
