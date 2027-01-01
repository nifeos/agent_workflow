"""The hold on Claude Code while its login is refused (nifeos/agent_workflow#1082).

`script/opencode_junior`, `script/orchestrator_pass.py` and `script/orchestrator` load this module;
it is not a command, and it loads nothing.

WHAT IT DOES. A refusal of the Claude Code login puts a hold on Claude Code runs. While it stands,
no Claude Code start runs: the launcher refuses with one line that says since when, before a
session, row, queue entry or admission. A start that is refused for the login records the hold.
The pass notes a standing hold and probes it with `script/opencode_junior claude-probe`; an answered
probe ends the hold, and so does removing the file by hand.

THE FILE. One for the host machine, `claude-login.json`, beside the orchestrator's state file:
`since`, and perhaps `session`, `probed`, `until` and `ended_by`. A file that cannot be read counts
as no hold. Each write is a temporary file, mode 0600, in a folder of mode 0700, and `os.replace`.

TOLD APART BY TEXT. A login refusal is text that holds `failed to authenticate`, `claude code login
is held` or `please run /login`, compared in lower case. Any other refusal makes no hold.

BUGS. No lock guards the file, so of two writes at one moment one is lost. A time is kept to the
second. If Claude Code changes its wording for a refused login, the hold is not written and the
start fails as it did before. No self-test or run has shown that the real Claude Code stops the
user's hooks for `disableAllHooks`, so a probe may still add an agent ledger row and an owner
record.

Name: provisional, minted 2026-12-30 (UTC) by lane/1082-claude-login in
nifeos/agent_workflow#1082: `claude_login`, `FILE_NAME`, `TIME_FORMAT`, `LOGIN_TEXT`, `HOLD_TEXT`,
`stamp`, `parse_time`, `path`, `read`, `write`, `standing`, `note`, `end`, `mark`,
`is_login_refusal` and `hold_refusal`.
"""

import contextlib
import datetime
import json
import os
import tempfile

FILE_NAME = 'claude-login.json'
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
LOGIN_TEXT = 'failed to authenticate'
HOLD_TEXT = 'claude code login is held'


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware time `text` names, or None."""
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def path(state_path):
    """`claude-login.json` in the folder of the orchestrator's state file."""
    return os.path.join(os.path.dirname(os.path.abspath(state_path)), FILE_NAME)


def read(path):
    """The record, or None when it is absent, unreadable or not of the form."""
    try:
        with open(path, encoding='utf-8') as f:
            record = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(record, dict):
        return None
    if not all(parse_time(record[key]) for key in ('since', 'probed', 'until')
               if key in record):
        return None
    if 'ended_by' in record and not isinstance(record['ended_by'], str):
        return None
    if 'session' in record and not isinstance(record['session'], (str, type(None))):
        return None
    return record


def write(path, record):
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.claude-login-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(record, sort_keys=True) + '\n')
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def standing(path):
    """The record when it holds a `since` and has not ended, else None."""
    record = read(path)
    if record is None or 'since' not in record or 'until' in record:
        return None
    return record


def note(path, session, now):
    """Record a login refusal. A standing hold keeps its `since` and `probed`."""
    if standing(path) is not None:
        return
    record = {'since': stamp(now)}
    if isinstance(session, str):
        record['session'] = session
    write(path, record)


def end(path, now):
    """End a standing hold with `until` and `ended_by = 'answer'`, or return None."""
    record = standing(path)
    if record is None:
        return None
    ended = dict(record, until=stamp(now), ended_by='answer')
    write(path, ended)
    return ended


def mark(path, field, now):
    """Set `field` on the record when one exists; return the record or None."""
    record = read(path)
    if record is None:
        return None
    marked = dict(record, **{field: stamp(now)})
    write(path, marked)
    return marked


def is_login_refusal(text):
    """True when `text` names a refused Claude Code login."""
    lowered = str(text).lower()
    return LOGIN_TEXT in lowered or HOLD_TEXT in lowered or 'please run /login' in lowered


def hold_refusal(record):
    """The refusal line of a standing hold."""
    return (f'Claude Code login is held since {record["since"]}; '
            f'script/opencode_junior claude-probe asks it again')
