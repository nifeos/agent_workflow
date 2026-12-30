"""A live run that has given no output for `SILENT_MINUTES` minutes is a task.

A run is live when its row's pid is alive, or when a launcher holds its session lock and no live
row names that session, as `going` of `script/orchestrator` says. Its output is read from the
host's files alone: the mtime of its log files (`<stamp>-<pid>.jsonl` and `.err` in the launcher's
cache folder), the newest message in opencode's session store over the session and every session
below it, and, when the store has no row for the session, the end of an open Claude Code task in
its `.jsonl` log whose call states a timeout. A command still within its own limit, in opencode's
store or a Claude Code log, counts as output now. A run with no readable output source is not
listed. A pass notes `no-output <n>` when `n` live runs are silent (`silent_runs`), and `status`
prints one line for each, oldest first:

    task <session> <m>m lane=<lane> has given no output

The age `<m>` is floored to whole minutes. A store, log, state or directory that cannot be read
is ignored: it never raises and never names the run as silent because of its own error. This
module reads only standard library modules, never calls `gh` and never writes a file.

BUGS. A run with no readable output source is not listed. A log file whose name stamp is more
than `LOG_WINDOW_SECONDS` from the run's start is not found, and a pid reused within that window
could name another run's log. A command without a numeric timeout is not counted as output. A run
on another host is invisible. A foreground `continue` has neither a row, a start time nor a
launcher pid to read its logs from, so only the store is read for it. The age is floored to whole
minutes, and the pass count is as of the pass start.

Name: provisional, minted 2026-12-28 (UTC) in nifeos/agent_workflow#819: this module,
`SILENT_MINUTES`, `LOG_WINDOW_SECONDS`, `live_runs`, `_parse_time`, `_number`,
`_milliseconds_to_time`, `log_base`, `store_output`, `claude_busy_until`, `output_time`, `_lane`,
`silent_runs` and `status_lines`.
"""

import contextlib
import datetime
import json
import math
import os
import re
import sqlite3
import stat
import urllib.parse

# whole minutes without output before a live run is a task
SILENT_MINUTES = 60
# how far the timestamp in a run's log file name may be from the run's start
LOG_WINDOW_SECONDS = 300


def live_runs(junior, module, state):
    """Each run going as `(session, row)`, where `row` is the live row or None.

    A run is going when its row's pid is alive, or when a launcher holds its session lock and no
    live row names that session.
    """
    live = [row for row in module.live_rows(state)
            if module.is_alive(row.get('pid')) and isinstance(row.get('session'), str)]
    found = [(row['session'], row) for row in live]
    named = {session for session, _row in found}
    folder = os.path.dirname(junior.session_path('x', '.lock'))
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    for name in names:
        if not name.endswith('.lock'):
            continue
        session = name[:-len('.lock')]
        if session not in named and junior.launcher_running(session):
            found.append((session, None))
    return found


def _parse_time(text):
    """The aware UTC time of `YYYY-MM-DDTHH:MM:SSZ`, else None."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def _number(value):
    """Whether `value` is a finite int or float that is not a bool."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


def _milliseconds_to_time(milliseconds):
    """The aware UTC time of an epoch-millisecond number, else None."""
    if not _number(milliseconds):
        return None
    try:
        return datetime.datetime.fromtimestamp(milliseconds / 1000, datetime.timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def log_base(junior, pid, started):
    """The path, without its suffix, of the run's log files, else None."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    if not (isinstance(started, datetime.datetime) and started.tzinfo is not None
            and started.utcoffset() is not None):
        return None
    directory = junior.cache_dir()
    try:
        names = os.listdir(directory)
    except OSError:
        return None
    pattern = re.compile(r'^([0-9]{8}T[0-9]{6}Z)-%d\.(?:jsonl|err)$' % pid)
    found = []
    for name in names:
        match = pattern.fullmatch(name)
        if match is None:
            continue
        try:
            stamp = datetime.datetime.strptime(match[1], '%Y%m%dT%H%M%SZ').replace(
                tzinfo=datetime.timezone.utc)
        except ValueError:
            continue
        if abs((stamp - started).total_seconds()) <= LOG_WINDOW_SECONDS:
            found.append((stamp, match[1]))
    if not found:
        return None
    stamp, text = min(found, key=lambda item: (abs((item[0] - started).total_seconds()),
                                               -item[0].timestamp()))
    return os.path.join(directory, f'{text}-{pid}')


def store_output(store, session):
    """`(newest_milliseconds, busy_milliseconds, present)` for opencode's session store."""
    connection = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        if connection.execute('select 1 from session_v2 where id = ? limit 1',
                              (session,)).fetchone() is None:
            return None, None, False
        tree = connection.execute(
            'with recursive tree(id) as (values(?) union select s.id from session_v2 s '
            'join tree t on s.parent_id = t.id) select id from tree', (session,)).fetchall()
        newest = None
        busy = None
        for (each,) in tree:
            row = connection.execute(
                'select max(time_created) from session_message where session_id = ?',
                (each,)).fetchone()
            if row is not None:
                value = row[0]
                if (_number(value) and value > 0
                        and (newest is None or value > newest)):
                    newest = value
            row = connection.execute(
                "select data from session_message where session_id = ? and type = 'assistant' "
                "order by seq desc, time_created desc, id desc limit 1", (each,)).fetchone()
            if row is None:
                continue
            try:
                data = json.loads(row[0])
            except (TypeError, ValueError, RecursionError):
                continue
            if not isinstance(data, dict):
                continue
            content = data.get('content')
            if not isinstance(content, list):
                continue
            for entry in content:
                if not isinstance(entry, dict) or entry.get('type') != 'tool':
                    continue
                state = entry.get('state')
                if not isinstance(state, dict) or state.get('status') != 'running':
                    continue
                given = state.get('input')
                when = entry.get('time')
                if not isinstance(given, dict) or not isinstance(when, dict):
                    continue
                timeout = given.get('timeout')
                ran = when.get('ran')
                if not _number(timeout) or timeout <= 0 or not _number(ran):
                    continue
                try:
                    end = ran + timeout
                except OverflowError:
                    continue
                if not _number(end):
                    continue
                if busy is None or end > busy:
                    busy = end
        return newest, busy, True
    except (sqlite3.Error, OSError, ValueError):
        return None, None, False
    finally:
        if connection is not None:
            with contextlib.suppress(sqlite3.Error):
                connection.close()


def claude_busy_until(log_path):
    """The latest end in epoch milliseconds of an open Claude Code task whose call states a
    timeout, else None."""
    try:
        handle = open(log_path, encoding='utf-8', errors='replace')
    except OSError:
        return None
    timeouts = {}
    tasks = {}
    with handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(record, dict):
                continue
            kind = record.get('type')
            if kind == 'assistant':
                message = record.get('message')
                if not isinstance(message, dict):
                    continue
                content = message.get('content')
                if not isinstance(content, list):
                    continue
                for entry in content:
                    if not isinstance(entry, dict) or entry.get('type') != 'tool_use':
                        continue
                    key = entry.get('id')
                    given = entry.get('input')
                    if not isinstance(key, str) or not isinstance(given, dict):
                        continue
                    timeout = given.get('timeout')
                    if _number(timeout) and timeout > 0:
                        timeouts[key] = timeout
            elif kind == 'system':
                subtype = record.get('subtype')
                if subtype == 'task_started':
                    tool_id = record.get('tool_use_id')
                    task_id = record.get('task_id')
                    if isinstance(tool_id, str):
                        key = tool_id
                    elif isinstance(task_id, str):
                        key = task_id
                    else:
                        continue
                    start = None
                    written = record.get('written_at')
                    if isinstance(written, str):
                        text = (written[:-1] + '+00:00'
                                if written.endswith('Z') else written)
                        try:
                            when = datetime.datetime.fromisoformat(text)
                        except ValueError:
                            when = None
                        if when is not None:
                            if when.tzinfo is None:
                                when = when.replace(tzinfo=datetime.timezone.utc)
                            try:
                                start = when.timestamp() * 1000
                            except (ValueError, OverflowError, OSError):
                                start = None
                    if start is None:
                        stamp = record.get('timestamp')
                        if (_number(stamp)
                                and _milliseconds_to_time(stamp) is not None):
                            start = stamp
                    if start is None:
                        continue
                    tasks[key] = {'start': start,
                                  'tool_use_id': tool_id if isinstance(tool_id, str) else None}
                elif subtype == 'task_notification':
                    tool_id = record.get('tool_use_id')
                    task_id = record.get('task_id')
                    if isinstance(tool_id, str):
                        key = tool_id
                    elif isinstance(task_id, str):
                        key = task_id
                    else:
                        continue
                    tasks.pop(key, None)
    latest = None
    for task in tasks.values():
        tool_id = task['tool_use_id']
        if tool_id not in timeouts:
            continue
        try:
            end = task['start'] + timeouts[tool_id]
        except OverflowError:
            continue
        if not _number(end):
            continue
        if latest is None or end > latest:
            latest = end
    return latest


def output_time(junior, module, session, row, record, now, env=None):
    """The aware UTC time of the run's last output, or None when no output source can be read."""
    started = None
    pid = None
    if isinstance(row, dict):
        pid = row.get('pid')
        valid = []
        for value in (row.get('started'),
                      record.get('started') if isinstance(record, dict) else None):
            at = _parse_time(value)
            if at is not None:
                valid.append(at)
        if valid:
            started = max(valid)
    elif row is None and isinstance(record, dict) and record.get('status') == 'running':
        started = _parse_time(record.get('started'))
        pid = record.get('launcher_pid')
    times = []
    base = log_base(junior, pid, started)
    if base is not None:
        for suffix in ('.jsonl', '.err'):
            try:
                info = os.stat(base + suffix)
                if stat.S_ISREG(info.st_mode):
                    times.append(datetime.datetime.fromtimestamp(
                        info.st_mtime, datetime.timezone.utc))
            except (OSError, ValueError, OverflowError):
                continue
    now_milliseconds = int(now.timestamp() * 1000)
    store = junior.load_provider_hold().store_path(os.environ if env is None else env)
    newest_milliseconds, busy_milliseconds, present = store_output(store, session)
    if present:
        if _number(busy_milliseconds) and now_milliseconds < busy_milliseconds:
            return now
        converted = _milliseconds_to_time(newest_milliseconds)
        if converted is not None:
            times.append(converted)
    elif base is not None:
        busy = claude_busy_until(base + '.jsonl')
        if _number(busy) and now_milliseconds < busy:
            return now
    if times and started is not None:
        times.append(started)
    return max(times) if times else None


def _lane(row, record):
    """The lane of a run, with each run of whitespace replaced by one `_`."""
    value = None
    if isinstance(row, dict):
        lane = row.get('lane')
        if isinstance(lane, str) and lane:
            value = lane
    if value is None and isinstance(record, dict):
        for key in ('pull_request', 'issue', 'repository'):
            candidate = record.get(key)
            if isinstance(candidate, str) and candidate:
                value = candidate
                break
    if value is None:
        value = '-'
    return re.sub(r'\s+', '_', value)


def silent_runs(junior, module, state, now, env=None):
    """Each silent live run as `(last_output, session, lane)`, oldest first."""
    found = []
    limit = datetime.timedelta(minutes=SILENT_MINUTES)
    for session, row in live_runs(junior, module, state):
        record = junior.read_state(junior.session_path(session, '.json'))
        if not isinstance(record, dict):
            record = None
        try:
            last_output = output_time(junior, module, session, row, record, now, env)
        except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError,
                RecursionError):
            continue
        if last_output is None or now - last_output < limit:
            continue
        found.append((last_output, session, _lane(row, record)))
    found.sort(key=lambda item: (item[0], item[1]))
    return found


def status_lines(junior, module, state, now, env=None):
    """One `task` line for each silent live run, oldest first."""
    lines = []
    for last_output, session, lane in silent_runs(junior, module, state, now, env):
        minutes = max(0, int((now - last_output).total_seconds() // 60))
        lines.append(f'task {session} {minutes}m lane={lane} has given no output')
    return lines
