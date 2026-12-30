"""Wake an orchestrator session that has ended its turn.

A pass of `script/orchestrator` runs this step before its paused return, and `script/orchestrator
status` prints what it found. The session must run inside `tmux`, because the only way to send it
the fixed line is `tmux send-keys` to its pane. When the top-level orchestrator session has ended
its turn and its program is alive, the step waits `WAKE_MINUTES` (15) minutes after the end, checks
that the pane is not in a mode and has no typed input, and sends exactly `WAKE_LINE`:

    Read ~/.config/agent_workflow/directions.md again and go on with the round loop. A round
    never ends your turn.

The wake is recorded in `wake.json` in the pass state folder (`FILE_NAME`, mode 0600) before the
send, so that a full disk or a killed pass cannot send the line again every five minutes. The
record holds `session`, `sent`, `woke_for`, `stop`, `program`, `unanswered`, `held` and `socket`.
The rules are:

- If the program of the session is gone, the step notes `wake-ended <session>` on every pass,
  writes `program`, notifies the attached tmux clients once with `notify_host`, and never starts
  anything.
- If two processes could be the program, the step holds with `program not identified`.
- A session that is working clears the stop, unanswered and held fields. An unknown turn status
  holds with `turn unknown`.
- When the turn that was woken for is still the ended turn and `WAKE_MINUTES` have passed since the
  line was sent, the line was not taken: the step notes `wake-unanswered <session> <end>`, writes
  `unanswered` and notifies once.
- A session that ends its turn again within `REPEAT_MINUTES` (60) of the wake line is not woken a
  second time: the step notes `wake-stopped <session> <end>`, writes `stop` and notifies once when
  the stop is new.
- A held pass writes `held` with the reason (`input line unread`, `pane in a mode`, `text typed`,
  `program not identified` or `turn unknown`) and sends nothing.
- `status_lines` prints, in this order, `wake <session> stopped <stop> within an hour of <sent>`,
  `wake <session> program ended; not started`, `wake <session> did not take the line of <sent>`
  and `wake <session> held: <held>`.

`session_state` reads the opencode store read-only in one transaction, newest top-level
orchestrator row first, and prefers a row whose program is alive (`has_program`), then the row
`wake.json` names, then the newest. A store with a `job` table, a malformed background job row or
a job row naming the session is `unknown`; a pending `session_inbox` row is `working`; an idle last
message is `ended` with its whole-second UTC time. A store that cannot be read is `unread`, and a
store with no orchestrator row is `none`.

`process_for` first matches a process whose first word has base name `opencode`, whose second word
is not `run`, and that carries `--session` or `-s` followed by the session. When none matches, it
falls back to a process whose first word has base name `opencode`, whose remaining words with a
`--session <id>` or `-s <id>` pair removed are empty or `--standalone`, whose working directory is
the session's directory, whose start time is no later than the session's `time_updated`, and whose
default agent is `orchestrator`. A start time later than `time_updated` or unreadable, or a
default agent other than `orchestrator`, is not a candidate.

This module reads only standard library modules, writes only `wake.json`, never calls GitHub, and
never raises to the pass or status for a store, process, pane, notification or file error.

BUGS. A newer orchestrator session which a `run` made in the orchestrator's own checkout is read in
place of the TUI's. On a host with no `/proc`, a program started with no `--session` is reported as
ended. With a dialog such as the command palette open over the idle session, the line goes into the
dialog and is recorded as sent.

Name: provisional, minted 2026-12-30 (UTC) in nifeos/agent_workflow#966: this module,
`WAKE_LINE`, `WAKE_MINUTES`, `REPEAT_MINUTES`, `FILE_NAME`, `store_path`, `session_state`,
`process_for`, `cwd_of`, `started_of`, `default_agent_of`, `has_program`, `READ_CWD`,
`READ_STARTED`, `READ_DEFAULT_AGENT`, `pane_env`, `pane_of`, `pane_in_mode`, `screen_text`,
`typed_text`, `send_wake`, `notify_host`, `read_record`, `write_record`, `status_lines`, `stamp`,
`parse_time`, `run_command`, the turn key `time_updated` and `wake`.
"""

import datetime
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import urllib.parse

WAKE_LINE = ('Read ~/.config/agent_workflow/directions.md again and go on with the '
             'round loop. A round never ends your turn.')
WAKE_MINUTES = 15
REPEAT_MINUTES = 60
FILE_NAME = 'wake.json'
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
COMPOSER_BORDER = '  \u2579'
COMPOSER_EDGE = '  \u2503'
PLACEHOLDERS = ('Ask anything, / for commands, @ for context',)


def stamp(at):
    """The `YYYY-MM-DDTHH:MM:SSZ` text of an aware UTC datetime."""
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware UTC datetime `text` names, or None."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def store_path(env):
    """opencode's store under `env`."""
    if env.get('OPENCODE_DB'):
        return env['OPENCODE_DB']
    base = env.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return os.path.join(base, 'opencode', 'opencode.db')


def _table(connection, name):
    """Whether the store has table `name`."""
    return connection.execute(
        "select 1 from sqlite_master where type = 'table' and name = ? limit 1",
        (name,)).fetchone() is not None


def _integer(value):
    """Whether `value` is an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _unread():
    return {'session': None, 'status': 'unread', 'ended': None, 'directory': None,
            'time_updated': None}


def session_state(store, has_program, recorded):
    """The state of the orchestrator session in the opencode store `store`."""
    connection = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        connection.execute('begin')
        rows = connection.execute(
            "select id, directory, time_updated from session_v2 "
            "where parent_id is null and agent = 'orchestrator' "
            "order by time_updated desc, time_created desc, id desc").fetchall()
        if not rows:
            return {'session': None, 'status': 'none', 'ended': None, 'directory': None,
                    'time_updated': None}
        chosen = None
        for session, directory, updated in rows:
            try:
                if has_program(session, directory, updated):
                    chosen = (session, directory, updated)
                    break
            except Exception:
                continue
        if chosen is None:
            if isinstance(recorded, str):
                chosen = next((row for row in rows if row[0] == recorded), None)
            if chosen is None:
                chosen = rows[0]
        session, directory, updated = chosen
        directory = directory if isinstance(directory, str) else None
        updated = updated if _integer(updated) else None
        base = {'session': session, 'status': 'unknown', 'ended': None,
                'directory': directory, 'time_updated': updated}
        if _table(connection, 'job'):
            return base
        message = connection.execute(
            "select type, time_created from session_message where session_id = ? "
            "order by seq desc, time_created desc, id desc limit 1", (session,)).fetchone()
        if message is None or message[0] != 'idle':
            return dict(base, status='working')
        created = message[1]
        if not _integer(created):
            return base
        if _table(connection, 'session_inbox') and connection.execute(
                'select 1 from session_inbox where session_id = ? limit 1',
                (session,)).fetchone() is not None:
            return dict(base, status='working')
        if _table(connection, 'kv'):
            for (value,) in connection.execute(
                    "select value from kv where key like 'job.background/%'"):
                try:
                    job = json.loads(value)
                except (TypeError, ValueError, RecursionError):
                    return base
                if not isinstance(job, dict):
                    return base
                recovery = job.get('recovery')
                if not isinstance(recovery, dict):
                    return base
                if not isinstance(job.get('status'), str):
                    return base
                if (recovery.get('sessionID') == session
                        or recovery.get('parentSessionID') == session):
                    return base
        try:
            ended = datetime.datetime.fromtimestamp(created // 1000, datetime.timezone.utc)
        except (ValueError, OverflowError, OSError):
            return base
        return dict(base, status='ended', ended=ended)
    except (sqlite3.Error, OSError, ValueError, TypeError):
        return _unread()
    finally:
        if connection is not None:
            try:
                connection.close()
            except sqlite3.Error:
                pass


def cwd_of(pid, proc='/proc'):
    """The real path of `/proc/<pid>/cwd`, or None when it cannot be read."""
    path = os.path.join(proc, str(pid), 'cwd')
    try:
        if not os.path.exists(path):
            return None
        return os.path.realpath(path)
    except OSError:
        return None


def started_of(pid, proc='/proc'):
    """The start time of `pid` in Unix seconds, or None when it cannot be read."""
    try:
        with open(os.path.join(proc, 'stat'), encoding='utf-8', errors='replace') as handle:
            btime = None
            for line in handle:
                if line.startswith('btime '):
                    btime = int(line.split()[1])
                    break
        if btime is None:
            return None
        with open(os.path.join(proc, str(pid), 'stat'), encoding='utf-8',
                  errors='replace') as handle:
            text = handle.read()
        close = text.rfind(')')
        if close < 0:
            return None
        fields = text[close + 1:].split()
        start = int(fields[19])
        return btime + start / os.sysconf('SC_CLK_TCK')
    except (OSError, ValueError, IndexError, KeyError):
        return None


def _read_environ(pid, proc='/proc'):
    """The environment of `pid` as a mapping, or None when it cannot be read."""
    try:
        with open(os.path.join(proc, str(pid), 'environ'), 'rb') as handle:
            raw = handle.read()
    except OSError:
        return None
    environ = {}
    for part in raw.decode('utf-8', 'replace').split('\0'):
        if '=' in part:
            key, value = part.split('=', 1)
            environ[key] = value
    return environ


def default_agent_of(pid, proc='/proc'):
    """The `default_agent` of `pid`'s opencode configuration, or None."""
    environ = _read_environ(pid, proc)
    if environ is None:
        return None
    value = environ.get('OPENCODE_CONFIG_CONTENT')
    if not isinstance(value, str):
        return None
    try:
        config = json.loads(value)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(config, dict):
        return None
    agent = config.get('default_agent')
    return agent if isinstance(agent, str) else None


READ_CWD = cwd_of
READ_STARTED = started_of
READ_DEFAULT_AGENT = default_agent_of


def _session_pair(words, session):
    """Whether `words` carries `--session` or `-s` followed by `session`."""
    for index in range(len(words) - 1):
        if words[index] in ('--session', '-s') and words[index + 1] == session:
            return True
    return False


def _without_session(words):
    """`words` with each `--session <id>` or `-s <id>` pair removed."""
    kept = []
    index = 0
    while index < len(words):
        if words[index] in ('--session', '-s') and index + 1 < len(words):
            index += 2
            continue
        kept.append(words[index])
        index += 1
    return kept


def process_for(table, session, directory=None, cwd_of=None, started_of=None,
                default_agent_of=None, updated=None):
    """`(pid, count)` of the opencode process that is `session`'s program."""
    cwd_reader = READ_CWD if cwd_of is None else cwd_of
    started_reader = READ_STARTED if started_of is None else started_of
    agent_reader = READ_DEFAULT_AGENT if default_agent_of is None else default_agent_of
    pids = []
    for pid in sorted(table):
        _ppid, words = table[pid]
        if not words or os.path.basename(words[0]) != 'opencode':
            continue
        if len(words) > 1 and words[1] == 'run':
            continue
        if _session_pair(words, session):
            pids.append(pid)
    if not pids:
        if (not isinstance(directory, str) or not directory or not _integer(updated)):
            return None, 0
        target = os.path.realpath(directory)
        limit = updated / 1000
        for pid in sorted(table):
            _ppid, words = table[pid]
            if not words or os.path.basename(words[0]) != 'opencode':
                continue
            if _without_session(words[1:]) not in ([], ['--standalone']):
                continue
            found = cwd_reader(pid)
            if found is None or os.path.realpath(found) != target:
                continue
            began = started_reader(pid)
            if began is None or began > limit:
                continue
            if agent_reader(pid) != 'orchestrator':
                continue
            pids.append(pid)
    if not pids:
        return None, 0
    if len(pids) == 1:
        return pids[0], 1
    return None, len(pids)


def pane_env(environ):
    """`(socket, pane)` from a tmux environment, or None without `TMUX_PANE`."""
    pane = environ.get('TMUX_PANE')
    if not isinstance(pane, str) or not pane:
        return None
    tmux = environ.get('TMUX')
    socket = None
    if isinstance(tmux, str) and tmux:
        socket = tmux.split(',', 1)[0]
    return socket, pane


def pane_of(pid, proc='/proc'):
    """`(socket, pane)` from `/proc/<pid>/environ`, or None."""
    environ = _read_environ(pid, proc)
    if environ is None:
        return None
    return pane_env(environ)


def run_command(argv, text=None):
    """`(code, stdout, stderr)` of one command, bounded in time."""
    try:
        done = subprocess.run(argv, input=text, capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired as err:
        return 124, '', str(err)
    except OSError as err:
        return 127, '', str(err)
    return done.returncode, done.stdout or '', done.stderr or ''


def _tmux(argv, socket):
    return ['tmux'] + (['-S', socket] if socket is not None else []) + argv


def pane_in_mode(socket, pane, run=None):
    """The pane's `pane_in_mode` value when the tmux call succeeds, else None."""
    runner = run_command if run is None else run
    code, out, _err = runner(_tmux(['display-message', '-p', '-t', pane,
                                    '#{pane_in_mode}'], socket))
    if code != 0:
        return None
    return out.strip()


def screen_text(socket, pane, run=None):
    """The plain capture of the pane when the tmux call succeeds, else None."""
    runner = run_command if run is None else run
    code, out, _err = runner(_tmux(['capture-pane', '-p', '-t', pane], socket))
    if code != 0:
        return None
    return out


def typed_text(screen):
    """Whether the opencode composer has typed text, else False or None."""
    if not isinstance(screen, str):
        return None
    lines = screen.splitlines()
    border = None
    for index, line in enumerate(lines):
        if line.startswith(COMPOSER_BORDER):
            border = index
    if border is None:
        return None
    match = re.match(r'  \u2579\u2580*', lines[border])
    width = match.end() if match is not None else len(COMPOSER_BORDER)
    footer = border - 1
    if footer < 0 or not lines[footer].startswith(COMPOSER_EDGE):
        return None
    if lines[footer][3:].strip() == 'Shell':
        return None
    collected = 0
    index = footer - 1
    while index >= 0 and lines[index].startswith(COMPOSER_EDGE):
        collected += 1
        text = lines[index][3:width].strip()
        if text and not text.startswith(PLACEHOLDERS):
            return True
        index -= 1
    if collected == 0:
        return None
    return False


def _why(code, err):
    lines = (err or '').splitlines()
    if lines and lines[0].strip():
        return lines[0].strip()
    return f'exit {code}'


def send_wake(socket, pane, run=None):
    """Send `WAKE_LINE` and `Enter` to `pane`; `(True, '')`, `(False, why)` or `(None, why)`."""
    runner = run_command if run is None else run
    code, _out, err = runner(_tmux(['send-keys', '-t', pane, '-l', WAKE_LINE], socket))
    if code != 0:
        return False, _why(code, err)
    code, _out, err = runner(_tmux(['send-keys', '-t', pane, 'Enter'], socket))
    if code != 0:
        return None, _why(code, err)
    return True, ''


def notify_host(socket, message, run=None):
    """Tell the attached tmux clients on `socket`; `(True, '')` or `(False, why)`."""
    if socket is None:
        return False, 'no terminal'
    runner = run_command if run is None else run
    code, out, _err = runner(_tmux(['list-clients', '-F', '#{client_name}'], socket))
    if code != 0:
        return False, 'no terminal'
    clients = [line.strip() for line in out.splitlines() if line.strip()]
    if not clients:
        return False, 'no terminal'
    told = False
    for client in clients:
        code, _out, _err = runner(_tmux(
            ['display-message', '-d', '0', '-c', client, message], socket))
        if code == 0:
            told = True
    if told:
        return True, ''
    return False, 'no terminal'


def read_record(directory):
    """The wake record in `directory`, or None when absent or invalid."""
    path = os.path.join(directory, FILE_NAME)
    try:
        with open(path, encoding='utf-8') as handle:
            record = json.load(handle)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(record, dict):
        return None
    for key in ('session', 'held', 'socket'):
        if key in record and not isinstance(record[key], str):
            return None
    for key in ('sent', 'woke_for', 'stop', 'program', 'unanswered'):
        if key in record and parse_time(record[key]) is None:
            return None
    return record


def write_record(directory, record):
    """Write `wake.json` in `directory`; True, or False on an OSError."""
    path = os.path.join(directory, FILE_NAME)
    temporary = None
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix='.wake-', dir=directory, text=True)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(record, sort_keys=True) + '\n')
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        temporary = None
        return True
    except (OSError, TypeError, ValueError):
        return False
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def status_lines(directory):
    """The status lines of the wake record in `directory`, in order."""
    record = read_record(directory)
    if record is None:
        return []
    session = record.get('session')
    lines = []
    if 'stop' in record:
        lines.append(f"wake {session} stopped {record['stop']} within an hour of "
                     f"{record.get('sent')}")
    if 'program' in record:
        lines.append(f'wake {session} program ended; not started')
    if 'unanswered' in record:
        lines.append(f"wake {session} did not take the line of {record.get('sent')}")
    if 'held' in record:
        lines.append(f"wake {session} held: {record['held']}")
    return lines


def wake(junior, directory, now, started, dry=False, env=None, table=None, turn=None,
         pane=None, typed=None, run=None, cwd_of=None, started_of=None,
         default_agent_of=None):
    """Run the wake step and return the notes to append to the pass line."""
    if table is None:
        table = junior.process_arguments()
    if not table:
        return []
    record = read_record(directory)
    recorded = record.get('session') if isinstance(record, dict) else None
    if not isinstance(recorded, str):
        recorded = None
    if turn is None:
        def has_program(session, session_directory, updated):
            _pid, count = process_for(table, session, session_directory, cwd_of, started_of,
                                      default_agent_of, updated)
            return count > 0
        turn = session_state(store_path(os.environ if env is None else env), has_program,
                             recorded)
    session = turn.get('session') if isinstance(turn, dict) else None
    if session is None or turn.get('status') == 'unread':
        return []
    if record is None or record.get('session') != session:
        record = {'session': session}
        dirty = True
    else:
        record = {key: record[key] for key in
                  ('session', 'sent', 'woke_for', 'stop', 'program', 'unanswered', 'held',
                   'socket') if key in record}
        dirty = False

    def put(key, value):
        nonlocal dirty
        if record.get(key) != value:
            record[key] = value
            dirty = True

    def drop(key):
        nonlocal dirty
        if key in record:
            del record[key]
            dirty = True

    def save():
        nonlocal dirty
        if dry or not dirty:
            return True
        dirty = False
        return write_record(directory, record)

    pid, count = process_for(table, session, turn.get('directory'), cwd_of, started_of,
                             default_agent_of, turn.get('time_updated'))
    notes = []
    if count == 0:
        if dry:
            return [f'would-wake-ended {session}']
        newly = 'program' not in record
        if newly:
            put('program', stamp(now))
        drop('unanswered')
        drop('held')
        notes.append(f'wake-ended {session}')
        if newly:
            ok, reason = notify_host(
                record.get('socket'),
                f'orchestrator session {session} program ended; it was not started', run)
            if not ok:
                notes.append(f'wake-notify-failed ({reason})')
        save()
        return notes
    if count > 1:
        if not dry:
            put('held', 'program not identified')
            save()
        return ['wake-held (program not identified)']
    drop('program')
    if pane is None:
        pane = pane_of(pid)
    if pane is not None and pane[0] is not None:
        put('socket', pane[0])
    save()
    status = turn.get('status')
    if status == 'working':
        drop('stop')
        drop('unanswered')
        drop('held')
        save()
        return notes
    if status == 'unknown':
        if not dry:
            put('held', 'turn unknown')
            save()
        return ['wake-held (turn unknown)']
    end = turn.get('ended')
    sent = parse_time(record.get('sent'))
    woke_for = parse_time(record.get('woke_for'))
    if woke_for is not None and end == woke_for:
        if sent is not None and now - sent >= datetime.timedelta(minutes=WAKE_MINUTES):
            if dry:
                return [f'would-wake-unanswered {session} {stamp(end)}']
            newly = record.get('unanswered') != stamp(end)
            put('unanswered', stamp(end))
            drop('held')
            notes.append(f'wake-unanswered {session} {stamp(end)}')
            if newly:
                ok, reason = notify_host(
                    record.get('socket'),
                    f'orchestrator session {session} did not take the wake line of {stamp(sent)}',
                    run)
                if not ok:
                    notes.append(f'wake-notify-failed ({reason})')
            save()
            return notes
        save()
        return notes
    if (woke_for is not None and sent is not None and end > woke_for
            and end < sent + datetime.timedelta(minutes=REPEAT_MINUTES)):
        if dry:
            return [f'would-wake-stopped {session} {stamp(end)}']
        previous = record.get('stop')
        put('stop', stamp(end))
        drop('unanswered')
        drop('held')
        notes.append(f'wake-stopped {session} {stamp(end)}')
        if previous != stamp(end):
            ok, reason = notify_host(
                record.get('socket'),
                f'orchestrator session {session} ended its turn again at {stamp(end)} within an '
                f'hour of the wake at {stamp(sent)}', run)
            if not ok:
                notes.append(f'wake-notify-failed ({reason})')
        save()
        return notes
    if woke_for is not None and end <= woke_for:
        save()
        return notes
    if not started:
        drop('held')
        save()
        return notes
    if now - end < datetime.timedelta(minutes=WAKE_MINUTES):
        drop('held')
        save()
        return notes
    if pane is None:
        pane = pane_of(pid)
    if pane is None:
        if not dry:
            put('held', 'input line unread')
            save()
        return ['wake-held (input line unread)']
    socket, pane_text = pane
    if typed is None:
        mode = pane_in_mode(socket, pane_text, run)
        if mode != '0':
            if not dry:
                put('held', 'pane in a mode')
                save()
            return ['wake-held (pane in a mode)']
        screen = screen_text(socket, pane_text, run)
        typed = typed_text(screen) if screen is not None else None
        if typed is None:
            if not dry:
                put('held', 'input line unread')
                save()
            return ['wake-held (input line unread)']
    if typed:
        if not dry:
            put('held', 'text typed')
            save()
        return ['wake-held (text typed)']
    if dry:
        return [f'would-wake {session} {stamp(now)}']
    kept = dict(record)
    put('sent', stamp(now))
    put('woke_for', stamp(end))
    drop('stop')
    drop('unanswered')
    drop('held')
    dirty = False
    if not write_record(directory, record):
        notes.append(f'wake-failed {session} (record not written)')
        return notes
    result, reason = send_wake(socket, pane_text, run)
    if result is True:
        notes.append(f'woke {session} {stamp(now)}')
        return notes
    if result is False:
        write_record(directory, kept)
        notes.append(f'wake-failed {session} ({reason})')
        return notes
    notes.append(f'wake-failed {session} ({reason})')
    return notes
