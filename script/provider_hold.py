"""The hold on the Flash host while the provider refuses calls (nifeos/agent_workflow#429).

`script/opencode_junior`, `script/orchestrator_pass.py` and `script/orchestrator` load this module;
it is not a command, and it loads nothing.

WHAT IT DOES. A refusal of the provider that will not pass by itself in minutes puts a hold on the
host that `flash_host` names. While it stands, nothing new starts or continues on that host: the
launcher refuses with one line that says since when and why, before anything is taken from a queue.
A run that waits on the five-hour limit of the Token Pass is ended within a minute, unless its next
try is less than ten minutes away, and counts as such a refusal. A pass reports a hold once, and
both `status` commands show it for as long as it stands. Once an hour a pass asks the provider with
one very small run. An answer ends the hold, and so does another value of `flash_host`.

TOLD APART BY MESSAGE, NOT BY CODE. Four words: `month-used` (`provider.auth` whose message begins
`Your Vercel Token Pass credits are used up`), `no-credit` (`provider.quota`), `window-used`
(`provider.rate-limit` whose message begins `Your Vercel Token Pass`) and `key-refused` (any other
`provider.auth`). Any other error makes no hold: a short rate limit of a paid host is opencode's to
wait out. A refusal by a gateway of the host makes none either, since the hold is about the hosts of
`flash_host`.

THE FILE. One for the host machine, `provider.json`, beside the orchestrator's state file: `host`,
`word`, `session`, `since`, `earlier`, and perhaps `probed`, `reported`, `until` and `ended_by`.
`earlier` holds the spans of the newest `EARLIER_KEPT` holds before this one. A file that cannot be
read counts as no hold: the first refused run writes a new one, and the pass still judges by the
last runs. Each write is a temporary file, mode 0600, and `os.replace`.

BUGS. If Vercel changes its wording, a used-up month reads as `key-refused`: the starts are still
held, the report is wrong about the reason and names the session whose log has the message. The
schema of opencode's store is opencode's own, so a release can end the sight of a run that waits,
which then ends at its timeout. No lock guards the file, so of two writes at one moment one is lost.
A time is kept to the second.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#579.
"""

import contextlib
import datetime
import json
import os
import sqlite3
import tempfile
import urllib.parse

TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
# a retry whose next attempt is nearer than this is one that opencode is about to make
WAIT_MINUTES = 10
EARLIER_KEPT = 10
MONTH_USED = 'Your Vercel Token Pass credits are used up'
TOKEN_PASS = 'Your Vercel Token Pass'
TEXTS = {
    'month-used': 'the Token Pass credits are used up until the next billing cycle',
    'no-credit': 'the gateway has no prepaid credit left',
    'window-used': 'the five-hour limit of the Token Pass is used up',
    'key-refused': 'the gateway refused the key',
}
# the value of `flash_host` under which the gateway moves on to a second host by itself
TWO_HOSTS = 'token-pass-then-deepinfra'


def refusal(kind, message):
    """The word for the error `kind` with `message`, or None for one that makes no hold."""
    if not isinstance(kind, str) or not isinstance(message, str):
        return None
    if kind == 'provider.auth':
        return 'month-used' if message.startswith(MONTH_USED) else 'key-refused'
    if kind == 'provider.quota':
        return 'no-credit'
    if kind == 'provider.rate-limit' and message.startswith(TOKEN_PASS):
        return 'window-used'
    return None


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware time `text` names, or None."""
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def path(state_path):
    """`provider.json` in the folder of the orchestrator's state file."""
    return os.path.join(os.path.dirname(os.path.abspath(state_path)), 'provider.json')


def read(path):
    """The record, or None when it is absent, unreadable or not of the form."""
    try:
        with open(path, encoding='utf-8') as f:
            record = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(record, dict):
        return None
    if not (isinstance(record.get('host'), str) and isinstance(record.get('word'), str)
            and record['word'] in TEXTS and isinstance(record.get('session'), str)
            and parse_time(record.get('since'))):
        return None
    earlier = record.get('earlier')
    if not (isinstance(earlier, list)
            and all(isinstance(span, list) and len(span) == 2 and all(map(parse_time, span))
                    for span in earlier)):
        return None
    if not all(parse_time(record[key]) for key in ('probed', 'reported', 'until')
               if key in record):
        return None
    return record


def write(path, record):
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.provider-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(record, sort_keys=True) + '\n')
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def standing(path, host):
    """The record when it holds `host` and has not ended, else None."""
    record = read(path)
    if record is None or record['host'] != host or 'until' in record:
        return None
    return record


def note(path, host, setting, word, session, now):
    """Record that `host` refused with `word`. `setting` is the host that `flash_host` names now: a
    run that began before the setting changed must not replace the hold of that host."""
    if host != setting and standing(path, setting) is not None:
        return
    old = read(path)
    if old is not None and old['host'] == host and old['word'] == word and 'until' not in old:
        return
    earlier = []
    if old is not None:
        earlier = [*old['earlier'], [old['since'], old.get('until') or stamp(now)]]
    write(path, {'host': host, 'word': word, 'session': session, 'since': stamp(now),
                 'earlier': earlier[-EARLIER_KEPT:]})


def end(path, by, host, now):
    """End the standing record: with `answer` one of `host`, the host that answered; with `setting`
    one of another host than `host`, the one now set."""
    record = read(path)
    if record is None or 'until' in record:
        return
    if (record['host'] == host) != (by == 'answer'):
        return
    write(path, dict(record, until=stamp(now), ended_by=by))


def mark(path, field, now):
    """Set `probed` or `reported`."""
    record = read(path)
    if record is not None:
        write(path, dict(record, **{field: stamp(now)}))


def held_time(record, ended, now):
    """How much of the time between `ended` and `now` fell inside a hold that `record` names, each
    moment counted once."""
    total = datetime.timedelta()
    if record is None:
        return total
    spans = [(parse_time(record['since']), parse_time(record.get('until')) or now)]
    spans += [(parse_time(first), parse_time(last)) for first, last in record['earlier']]
    counted = ended
    for first, last in sorted(spans):
        first, last = max(first, counted), min(last, now)
        if last > first:
            total += last - first
            counted = last
    return total


def store_path(env):
    """opencode's store under `env`."""
    if env.get('OPENCODE_DB'):
        return env['OPENCODE_DB']
    base = env.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return os.path.join(base, 'opencode', 'opencode.db')


def waiting_row(data, now):
    """`(kind, message)` of the retry that the `data` of one assistant row waits out at the
    five-hour limit, else None."""
    try:
        row = json.loads(data)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(row, dict):
        return None
    model, retry = row.get('model'), row.get('retry')
    if not isinstance(model, dict) or model.get('providerID') != 'vercel':
        return None
    if not isinstance(retry, dict):
        return None
    at, error = retry.get('at'), retry.get('error')
    if not isinstance(at, (int, float)) or isinstance(at, bool) or not isinstance(error, dict):
        return None
    try:
        if at - now < WAIT_MINUTES * 60 * 1000:
            return None
    except OverflowError:  # an integer too large to compare with a float
        return None
    kind, message = error.get('type'), error.get('message')
    return (kind, message) if refusal(kind, message) == 'window-used' else None


def retry_refusal(store, session, began, now):
    """`(kind, message)` of the five-hour limit that the run of `session`, or a session below it,
    waits out, else None. `began` and `now` are epoch milliseconds: a row made before the run began
    is that of an earlier one."""
    connection = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        below = connection.execute(
            'with recursive tree(id) as (values(?) union select s.id from session_v2 s '
            'join tree t on s.parent_id = t.id) select id from tree', (session,)).fetchall()
        for (each,) in below:
            row = connection.execute(
                "select data, time_created from session_message where session_id = ? "
                "and type = 'assistant' order by seq desc, time_created desc, id desc limit 1",
                (each,)).fetchone()
            if row is None or not isinstance(row[1], int) or row[1] < began:
                continue
            found = waiting_row(row[0], now)
            if found is not None:
                return found
    except sqlite3.Error:
        return None
    finally:
        if connection is not None:
            connection.close()
    return None


def text(record):
    """The reason in words. No text of the provider goes in."""
    said = TEXTS[record['word']]
    if record['host'] == TWO_HOSTS:
        said += ', and the prepaid credit did not pay either'
    if record['word'] == 'key-refused':
        said += f" (the log of {record['session']} has its message)"
    return said
