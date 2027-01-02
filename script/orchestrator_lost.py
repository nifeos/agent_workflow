"""Pick up a slot whose owner session is lost (part 5 of nifeos/agent_workflow#772).

`script/helper` calls `lost_slots` and `recover_slot` in its server loop, so a slot whose session
is lost while its server is alive starts its issue again at once. `script/orchestrator_pass.py`
loads this module as its lost-slot step and calls `candidates`, as the safety net for a loss that
no server saw: a crash, a restart or a shutdown of the host.

WHAT IT DOES. A lost slot is a slot owner (`senior-engineer` or `lane`, no seat and no `helper_of`)
whose session state is cut short (`script/orchestrator_stop.py`'s `interrupted`: an interrupted
entry whose launcher is gone, or a state that still says `running` with no launcher), whose
worktree is there and whose issue or pull request names it. A lane that another live row, queue
entry or run holds is not lost. The slot's loss is keyed by its session, runs, start and launcher
pid, so a resumed session that is lost again counts as a new loss, and the same loss seen by the
server and a pass counts once.

`recover_slot` claims the loss in the host state under the lock, so of two starters of one lost
slot only one starts an owner. It resumes the same session with `script/opencode_junior continue
<worktree> <session> <brief> --detach --recover <ref>`; when the launcher answers `no session`
(exit 2), or the session ran a Claude Code model that `continue` cannot resume, it starts one new
senior in the slot's worktree from the record on the pull request (or issue) with `start
<worktree> <brief> --agent senior-engineer --parent <parent|none> --detach --pull-request <pr> (or
--issue <issue>) --recover <ref>`. The brief of a resumed session names any helper call that was
running when the session was lost: the helper server goes on and the owner that comes back calls
the same command again to read its result. A replacement brief names the helper result files too.
A limit refusal is held for a later try; any other failure is recorded failed and not retried. A
failed maintainer notice is held and tried again. The pass rechecks before a start that the loss
still stands and the gate is open.

THE GATE. A lost slot is picked up only while the gate is open. While the gate is closed by the
shutdown service (`reason == 'shutdown'`), `script/helper`'s server waits for the fleet to start
again; while it is closed by a person (no reason), nothing starts by itself and the loss is marked
manual. The pass starts nothing while the fleet is paused, as every pass does, and the next pass
after a person's stop or pause does not start a loss marked manual.

THREE LOSSES. The host state keeps `lost`: a map from the lower-case issue or pull request to
`{"count", "keys", "notified", "claim"}`. `keys` holds each loss with its outcome (`started`,
`notified`, `manual`, `failed`, `held` or `claimed`). The third loss of one issue increments the
count to `LOSS_LIMIT` (3) and goes to the maintainer instead of a fourth start: no owner starts,
the issue gets a `Waits for:` line when its author is trusted and then a comment is written when
GitHub answers, and the reason is kept in the state and printed by `status`. A loss whose start is refused by a limit or a busy
run is `held` and may be tried again by a later pass or helper server without counting a second
loss; a permanent refusal is `failed` and not retried.

THE WORDS. `lost <session> <ref>`, `lost-held <ref> <reason>`, `lost-failed <ref> <reason>`,
`lost-given-up <ref> <reason>`, `lost-timeout <ref>`, and the briefs
`pass-briefs/lost--<owner>--<repo>--<N>--<resume|replace>.md`. A dry run prints
`would recover <session> <ref>`.

BUGS. A `Waits for:` line appended to a body whose code fence is unclosed falls inside the fence
and holds nothing.

Names: the module, `LOSS_LIMIT`, `CLAIM_SECONDS`, `lost_slots`, `lost_lines`, `gate_word`, `claim`,
`finish`, `mark_manual`, `recover_slot`, `default_notify`, `resume_brief`, `replacement_brief`,
`helper_pending`,
`lost_key`, `lane_live`, `launcher_message`, `session_of`, `TRANSIENT` and the words above are
provisional, minted 2027-01-01 (UTC) by lane/894-lost-sessions. `LOST_WAIT_LINE` is provisional,
minted 2027-01-02 (UTC) in nifeos/agent_workflow#821.
"""

import contextlib
import datetime
import json
import os
import re
import subprocess
import sys

LOSS_LIMIT = 3
CLAIM_SECONDS = 300
GH_SECONDS = 30
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
SESSION_LINE = re.compile(r'session (ses_[A-Za-z0-9]+)')
PREFIX = 'opencode_junior: '
LOST_FORM = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+$')
LOST_WAIT_LINE = ('Waits for: a person to start the lane again; '
                  'the repository owner looks again after a person starts it')


def utc_now(now=None):
    """The UTC time `now`, or the present one, as `%Y-%m-%dT%H:%M:%SZ`."""
    now = datetime.datetime.now(datetime.timezone.utc) if now is None else now
    return now.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware UTC time of `text`, or None."""
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def launcher_message(err):
    """The last line of `err` beginning with the launcher's prefix, without it, or None."""
    found = [line for line in (err or '').split('\n') if line.startswith(PREFIX)]
    return found[-1][len(PREFIX):] if found else None


def session_of(out):
    """The session that a launcher printed on its `session <ses_...>` line, or None."""
    found = next((SESSION_LINE.fullmatch(line) for line in (out or '').split('\n')
                  if SESSION_LINE.fullmatch(line)), None)
    return found[1] if found is not None else None


def gate_word(module, state):
    """`open`, `shutdown` or `person` for the gate of `state`."""
    word, _since = module.gate(state)
    if word == module.STARTED:
        return 'open'
    if module.stopped_reason(state) == module.SHUTDOWN_REASON:
        return 'shutdown'
    return 'person'


def lost_key(session, record):
    """The key of one loss of `session` with its `record` (a session state)."""
    return ':'.join(str(value) for value in (
        session, record.get('runs'), record.get('started'), record.get('launcher_pid')))


def _lost_state(state):
    """The `lost` map of `state`, or an empty one."""
    value = state.get('lost')
    return value if isinstance(value, dict) else {}


def lane_live(junior, module, state, record, ref):
    """Whether another live row, queued start or run already holds the lane of `record`."""
    wanted = {str(value).lower() for value in
              (ref, record.get('issue'), record.get('pull_request')) if value}
    session = record.get('session')
    for row in state.get('rows') or []:
        if not isinstance(row, dict) or row.get('session') == session:
            continue
        if not module.is_alive(row.get('pid')):
            continue
        if str(row.get('lane') or '').lower() in wanted:
            return True
        other = junior.read_state(junior.session_path(row.get('session'), '.json'))
        if isinstance(other, dict) and (
                str(other.get('issue') or '').lower() in wanted
                or str(other.get('pull_request') or '').lower() in wanted):
            return True
    for entry in state.get('queue') or []:
        if not isinstance(entry, dict):
            continue
        args = entry.get('args') if isinstance(entry.get('args'), dict) else {}
        names = (entry.get('lane'), args.get('pull_request'), args.get('issue'),
                 args.get('waiting'), args.get('recover'))
        if any(str(name or '').lower() in wanted for name in names):
            return True
    return False


def lost_slots(junior, module, state, now):
    """The lost slots of `state` and the host's session states, oldest first."""
    stopping = junior.load_beside('orchestrator_stop', junior.ORCHESTRATOR_STOP_PATH)
    try:
        cut = stopping.interrupted(junior, module, state, now)
    except Exception:
        cut = []
    lost = _lost_state(state)
    slots = []
    seen = set()
    for session, why, _owner, lane, _started in cut:
        record = junior.read_state(junior.session_path(session, '.json'))
        if not isinstance(record, dict):
            continue
        if record.get('agent') not in junior.LANE_ROLES:
            continue
        if record.get('seat_session') is not None or record.get('helper_of') is not None:
            continue
        worktree = record.get('worktree')
        issue = record.get('issue')
        pull_request = record.get('pull_request')
        ref = issue or pull_request or lane
        if (not isinstance(worktree, str) or not worktree or not os.path.isdir(worktree)
                or not isinstance(ref, str) or not LOST_FORM.fullmatch(ref)):
            continue
        key = lost_key(session, record)
        if (session, key) in seen:
            continue
        issue_record = lost.get(ref.lower())
        keys = issue_record.get('keys') if isinstance(issue_record, dict) else None
        entry = keys.get(key) if isinstance(keys, dict) else None
        if isinstance(entry, dict) and entry.get('outcome') in (
                'started', 'notified', 'manual', 'failed'):
            continue
        if lane_live(junior, module, state, record, ref):
            continue
        seen.add((session, key))
        slots.append({
            'session': session, 'record': record, 'loss': key, 'issue': issue,
            'pull_request': pull_request, 'ref': ref, 'worktree': os.path.realpath(worktree),
            'owner': record.get('owner'), 'role': record.get('agent'),
            'started': record.get('started'), 'runs': record.get('runs'), 'why': why,
            'lane': lane})
    return sorted(slots, key=lambda slot: (str(slot.get('started') or ''),
                                           str(slot.get('session') or '')))


def lost_lines(state):
    """The `lost` lines of `status`: one for each issue that lost an owner."""
    lines = []
    for ref, record in sorted(_lost_state(state).items()):
        if not isinstance(record, dict):
            continue
        count = record.get('count')
        if not isinstance(count, int) or count <= 0:
            continue
        if record.get('notified'):
            lines.append(f'lost {ref} lost={count} given up: a person must start it again')
            continue
        keys = record.get('keys') if isinstance(record.get('keys'), dict) else {}
        active = [entry for entry in keys.values()
                  if isinstance(entry, dict)
                  and entry.get('outcome') in ('held', 'failed', 'manual')]
        if active:
            detail = active[-1].get('detail')
            suffix = f' ({detail})' if detail else ''
            lines.append(f'lost {ref} lost={count}{suffix}')
    return lines


def claim(module, path, slot, now, pid):
    """Claim the loss `slot` for `pid` under the state's lock; `(action, detail)` where action is
    `start`, `notify`, `done` or `claimed` and detail names the loss count for `notify`."""
    with module.locked(path):
        state = module.load_state(path)
        lost = state.get('lost')
        if not isinstance(lost, dict):
            lost = state['lost'] = {}
        issue_key = str(slot['ref']).lower()
        record = lost.get(issue_key)
        if not isinstance(record, dict):
            record = lost[issue_key] = {'count': 0, 'keys': {}, 'notified': False}
        keys = record.get('keys')
        if not isinstance(keys, dict):
            keys = record['keys'] = {}
        count = record.get('count') if isinstance(record.get('count'), int) else 0
        record['count'] = count
        key = slot['loss']
        entry = keys.get(key)
        if isinstance(entry, dict) and entry.get('outcome') in (
                'started', 'notified', 'manual', 'failed'):
            return 'done', None
        active = record.get('claim')
        if isinstance(active, dict):
            at = parse_time(active.get('at'))
            age = None if at is None else (now - at).total_seconds()
            if (age is not None and 0 <= age < CLAIM_SECONDS
                    and (module.is_alive(active.get('pid')) or age < 30)):
                return 'claimed', None
        if entry is None:
            count += 1
            record['count'] = count
            entry = keys[key] = {'at': utc_now(now), 'session': slot['session'],
                                 'outcome': 'new'}
        if count >= LOSS_LIMIT:
            if entry.get('outcome') == 'notified':
                module.save_state(path, state)
                return 'done', None
            record['claim'] = {'loss': key, 'pid': pid, 'at': utc_now(now)}
            entry['outcome'] = 'notifying'
            module.save_state(path, state)
            return 'notify', count
        record['claim'] = {'loss': key, 'pid': pid, 'at': utc_now(now)}
        entry['outcome'] = 'claimed'
        module.save_state(path, state)
        return 'start', count


def mark_manual(module, path, slot, detail, now=None):
    """Mark the loss `slot` manual, so that nothing starts it by itself later."""
    with module.locked(path):
        state = module.load_state(path)
        lost = state.get('lost')
        if not isinstance(lost, dict):
            lost = state['lost'] = {}
        issue_key = str(slot['ref']).lower()
        record = lost.get(issue_key)
        if not isinstance(record, dict):
            record = lost[issue_key] = {'count': 0, 'keys': {}, 'notified': False}
        keys = record.get('keys')
        if not isinstance(keys, dict):
            keys = record['keys'] = {}
        if slot['loss'] not in keys:
            record['count'] = (record.get('count')
                               if isinstance(record.get('count'), int) else 0) + 1
        keys[slot['loss']] = {'at': utc_now(now), 'session': slot['session'],
                              'outcome': 'manual', 'detail': str(detail),
                              'finished': utc_now(now)}
        module.save_state(path, state)


def finish(module, path, slot, outcome, detail=None, now=None):
    """Record the outcome of the loss `slot` and release its claim, under the lock."""
    with module.locked(path):
        state = module.load_state(path)
        record = _lost_state(state).get(str(slot['ref']).lower())
        if not isinstance(record, dict):
            return
        keys = record.get('keys')
        if not isinstance(keys, dict):
            return
        entry = keys.get(slot['loss'])
        if not isinstance(entry, dict):
            return
        active = record.get('claim')
        if isinstance(active, dict) and active.get('loss') == slot['loss']:
            del record['claim']
        if outcome in ('started', 'notified', 'manual', 'failed'):
            entry['outcome'] = outcome
        else:
            entry['outcome'] = 'held'
        if detail:
            entry['detail'] = str(detail)
        entry['finished'] = utc_now(now)
        if outcome == 'notified':
            record['notified'] = True
        module.save_state(path, state)


def helper_pending(junior, session):
    """The undelivered helper records of `session`, sorted by record number."""
    folder = os.path.join(os.path.dirname(junior.session_path(session, '.json')),
                          f'{session}.helpers')
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for name in names:
        if not re.fullmatch(r'[0-9]+\.json', name):
            continue
        try:
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                record = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict) or record.get('delivered') is True:
            continue
        kind = record.get('kind')
        if kind not in ('plan', 'final', 'junior', 'fix', 'watch'):
            continue
        found.append({
            'id': record.get('id') or name[:-5], 'kind': kind,
            'pull_request': record.get('pull_request'), 'worktree': record.get('worktree'),
            'ended': 'exit' in record,
            'out': os.path.join(folder, f"{record.get('id') or name[:-5]}.out")})
    return found


def _helper_lines(session, records, resumed):
    lines = []
    for record in records:
        kind = record['kind']
        pull_request = record.get('pull_request') or '?'
        if resumed:
            if record.get('ended'):
                lines.append(
                    f'The {kind} helper of {pull_request} has ended and its result waits '
                    f'(record {record["id"]}); run the same script/helper command again to '
                    f'read it.')
            else:
                lines.append(
                    f'A helper call was running when the session was lost: the {kind} helper '
                    f'of {pull_request} (record {record["id"]}) goes on; run the same '
                    f'script/helper command again to get its result.')
        else:
            result = ''
            if record.get('ended'):
                try:
                    with open(record['out'], encoding='utf-8', errors='replace') as f:
                        result = f.read(8000).rstrip('\n')
                except OSError:
                    result = ''
            line = (f'A helper of the lost session was running: the {kind} helper of '
                    f'{pull_request} (record {record["id"]}); its result is kept in '
                    f'{record["out"]}.')
            lines.append(line + (f'\n{result}' if result else ''))
    return lines


def resume_brief(slot, helpers):
    """The brief of the same session resumed after a loss."""
    lines = [
        f"The event is the loss of the session of {slot['ref']}: your run was cut short, and "
        f"this is the same session resumed. Read the state as it is now before changing "
        f"anything: git status and git log in your worktree, and the body, head and newest "
        f"comments of your pull request. Repeat no step that is already done. If your work was "
        f"complete, change nothing and give your last message again, in the form that your "
        f"definition asks for. Otherwise go on from the first step that is not done."]
    lines.extend(_helper_lines(slot['session'], helpers, True))
    return '\n'.join(lines) + '\n'


def replacement_brief(slot, helpers):
    """The brief of a new senior started from the record of a lost session."""
    lines = [
        f"The event is the loss of the session of {slot['ref']}: the previous owner "
        f"{slot['session']} was lost and could not be resumed.",
        f"Issue: {slot.get('issue') or slot['ref']}"]
    if slot.get('pull_request'):
        lines.append(f"Pull request: {slot['pull_request']}")
    lines.append(f"Worktree: {slot['worktree']}")
    lines.extend(_helper_lines(slot['session'], helpers, False))
    ref = slot.get('pull_request') or slot['ref']
    where = 'pull request' if slot.get('pull_request') else 'issue'
    lines.append(
        f"Read the record on the {where} with agents/repo-owner/scripts/inbox.py item "
        f"{ref} from a checkout of nifeos/agent_workflow, take the lane, and carry on from it.")
    return '\n'.join(lines) + '\n'


def notify_text(slot, count):
    """The text that goes to the maintainer when an issue has lost its owner `count` times. A
    pull request slot gets an `Ask:` comment that holds it until a ruling."""
    pull_request = slot.get('pull_request')
    lines = [f"Owner lost {count} times on {slot['ref']}: a person must start it again.",
             f"Last session: {slot['session']} in {slot['worktree']}."]
    if pull_request and pull_request != slot['ref']:
        lines.append(f'Pull request: {pull_request}.')
    lines.append('script/orchestrator status shows the slot and the losses.')
    issue = slot.get('issue') or (None if pull_request else slot.get('ref'))
    if issue:
        lines.append('After the lane is started, remove the line "Waits for: a person to start the '
                     f'lane again" from {issue}.')
    text = '\n'.join(lines) + '\n'
    if pull_request:
        text = (f'Ask: how does this lane go on, since its owner was lost {count} times?\n\n'
                'Standing rulings: `skills/queue/SKILL.md` and any earlier ruling here; they do '
                'not say how this lane goes on after this event.\n\n' + text)
    return text


def _gh(args):
    try:
        done = subprocess.run(['gh', *args], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=GH_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        return str(err)
    if done.returncode != 0:
        return done.stderr.strip() or f'exit {done.returncode}'
    return None


def _read_issue_body(ref):
    """`(problem, body, author)` of the issue `ref`."""
    matched = re.fullmatch(r'([^/]+/[^#]+)#([0-9]+)', ref)
    if matched is None:
        return f'bad ref {ref}', None, None
    repository, number = matched.groups()
    try:
        done = subprocess.run(['gh', 'api', f'repos/{repository}/issues/{number}'],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=GH_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        return str(err), None, None
    if done.returncode != 0:
        return done.stderr.strip() or f'exit {done.returncode}', None, None
    try:
        found = json.loads(done.stdout or '{}')
    except ValueError:
        return 'the issue answer is not JSON', None, None
    if not isinstance(found, dict):
        return 'the issue answer is malformed', None, None
    body = found.get('body')
    if body is None:
        body = ''
    user = found.get('user')
    if not isinstance(body, str) or not isinstance(user, dict):
        return 'the issue answer is malformed', None, None
    return None, body, {'login': user.get('login'), 'is_bot': user.get('type') == 'Bot'}


def default_notify(junior, slot, count, text, gh=_gh, read=_read_issue_body, trusted=None):
    """Put `LOST_WAIT_LINE` on the issue when its author is trusted, and comment on the item;
    return a note or None. A problem returns it and adds no label."""
    issue_ref = slot.get('issue') or (None if slot.get('pull_request') else slot['ref'])
    if issue_ref:
        problem, body, author = read(issue_ref)
        if problem is not None:
            return problem
        if trusted is None:
            trust = junior.load_repo_script('trust')
            settings = junior.load_repo_script('config').load()
            lists = trust.load_trust(settings, run=junior.gh_read)
            trusted = lambda login: trust.author_trusted(login, lists)
        login = author.get('login') if isinstance(author, dict) else None
        if not trusted(login):
            print(f'{issue_ref}: body not edited: author is not trusted')
        elif not any(line.rstrip('\r') == LOST_WAIT_LINE for line in body.split('\n')):
            matched = re.fullmatch(r'([^/]+/[^#]+)#([0-9]+)', issue_ref)
            if matched is None:
                return f'bad ref {issue_ref}'
            repository, number = matched.groups()
            new_body = (LOST_WAIT_LINE + '\n' if body == ''
                        else body.rstrip('\n') + '\n' + LOST_WAIT_LINE + '\n')
            problem = gh(['issue', 'edit', number, '-R', repository, '--body', new_body])
            if problem is not None:
                return problem
    ref = slot.get('pull_request') or slot['ref']
    matched = re.fullmatch(r'([^/]+/[^#]+)#([0-9]+)', ref)
    if matched is None:
        return None
    repository, number = matched.groups()
    return gh(['issue', 'comment', number, '-R', repository, '--body', text])


TRANSIENT = ('not admitted', 'no start on ', 'remaining credit ',
             'Claude Code login is held', 'the fleet is paused')


def _transient(message):
    """Whether a launcher refusal is one that a later try can pass."""
    return (any(message.startswith(prefix) for prefix in TRANSIENT)
            or 'still runs' in message)


def recover_slot(junior, module, slot, root, run, write_brief, notify=None, now=None, pid=None,
                 count_start=None, uncount=None, count=None):
    """Pick up the lost `slot`: resume its session, else start a replacement. Returns a dict with
    `outcome` (`started`, `given_up`, `held`, `failed`, `timeout`, `shutdown`, `person` or
    `skipped`), and `session`, `kind`, `reason` or `detail` as they apply."""
    now = datetime.datetime.now(datetime.timezone.utc) if now is None else now
    pid = os.getpid() if pid is None else pid
    path = module.default_state_path()
    state = module.snapshot(path)
    gate = gate_word(module, state)
    if gate == 'shutdown':
        return {'outcome': 'shutdown', 'reason': 'the fleet is stopped by the shutdown service'}
    if gate == 'person':
        mark_manual(module, path, slot, 'a person stopped or paused the fleet', now)
        return {'outcome': 'person', 'reason': 'the fleet is paused by a person'}
    action, detail = claim(module, path, slot, now, pid)
    if action == 'done':
        return {'outcome': 'skipped'}
    if action == 'claimed':
        return {'outcome': 'skipped', 'reason': 'another starter has it'}
    if action == 'notify':
        text = notify_text(slot, detail)
        note = None
        if notify is not None:
            try:
                note = notify(slot, detail, text)
            except Exception as err:
                note = f'{type(err).__name__}: {err}'
        if note is not None:
            reason = f'notification failed: {note}'
            finish(module, path, slot, 'held', reason, now)
            return {'outcome': 'failed', 'detail': reason}
        finish(module, path, slot, 'notified', f'owner lost {detail} times', now)
        if count is not None:
            count('lost-given-up', slot['ref'])
        return {'outcome': 'given_up', 'reason': f'owner lost {detail} times'}

    def failed_or_held(message, code):
        reason = message or f'exit {code}'
        if _transient(reason):
            finish(module, path, slot, 'held', reason, now)
            return {'outcome': 'held', 'reason': reason}
        finish(module, path, slot, 'failed', reason, now)
        return {'outcome': 'failed', 'detail': reason}

    def replacement():
        try:
            ids = junior.load_agent_id()
            old = junior.ledger_record(ids, slot['session'])
        except Exception:
            old = None
        parent = old.get('parent') if isinstance(old, dict) else None
        helpers = helper_pending(junior, slot['session'])
        brief = write_brief(slot, replacement_brief(slot, helpers), 'replace')
        target = (['--pull-request', slot['pull_request']] if slot.get('pull_request')
                  else ['--issue', slot.get('issue') or slot['ref']])
        words = ['start', slot['worktree'], brief, '--agent', 'senior-engineer', '--parent',
                 parent or 'none', '--detach', *target, '--recover', slot['ref'],
                 '--replacesession', slot['session']]
        at2 = count_start() if count_start is not None else None
        code2, out2, err2, timed_out2 = run(words)
        if timed_out2:
            finish(module, path, slot, 'held', 'timeout', now)
            return {'outcome': 'timeout', 'detail': 'timeout'}
        message2 = launcher_message(err2) or ''
        if code2 == 0:
            found = session_of(out2)
            if found is not None:
                finish(module, path, slot, 'started', f'replaced {slot["session"]}', now)
                return {'outcome': 'started', 'session': found, 'kind': 'start'}
            message2 = message2 or 'the launcher named no session'
        if uncount is not None and at2 is not None:
            uncount(at2)
        return failed_or_held(message2, code2)

    record = slot.get('record') if isinstance(slot.get('record'), dict) else {}
    claude_models = getattr(junior, 'CLAUDE_CODE_MODELS', ())
    if record.get('model') in claude_models:
        return replacement()
    helpers = helper_pending(junior, slot['session'])
    brief_path = write_brief(slot, resume_brief(slot, helpers), 'resume')
    at = count_start() if count_start is not None else None
    words = ['continue', slot['worktree'], slot['session'], brief_path, '--detach',
             '--recover', slot['ref']]
    code, out, err, timed_out = run(words)
    if timed_out:
        finish(module, path, slot, 'held', 'timeout', now)
        return {'outcome': 'timeout', 'detail': 'timeout'}
    message = launcher_message(err) or ''
    if code == 0:
        found = session_of(out)
        if found is not None:
            finish(module, path, slot, 'started', 'resumed', now)
            return {'outcome': 'started', 'session': found, 'kind': 'continue'}
        if uncount is not None and at is not None:
            uncount(at)
        return failed_or_held(message or 'the launcher named no session', code)
    if ((code == 2 and message.startswith('no session'))
            or 'a Claude Code session is not continued' in message):
        if uncount is not None and at is not None:
            uncount(at)
        return replacement()
    if uncount is not None and at is not None:
        uncount(at)
    return failed_or_held(message, code)


def candidates(round_, passing, free, limit, allowed):
    """The pass candidates for the lost slots: `(candidates, stop, finish)`."""
    noop = lambda free, allowed: None
    state = round_.module.snapshot()
    slots = lost_slots(round_.junior, round_.module, state, round_.clock())
    if not slots:
        return [], False, noop
    stopped = [False]
    tried = set()

    def finish(free, allowed):
        if free <= 0:
            reason = 'slots-full'
        elif len(round_.memory['starts']) >= limit:
            reason = 'daily-limit'
        elif allowed == 0:
            reason = f'credit-{round_.word}'
        else:
            reason = None
        if reason is not None:
            for slot in slots:
                if slot['loss'] in tried:
                    continue
                round_.count('lost-held', f"{slot['ref']} {reason}")

    def still_there(slot):
        try:
            current = round_.module.snapshot()
            if gate_word(round_.module, current) != 'open':
                return False
            return any(other.get('session') == slot['session']
                       and other.get('loss') == slot['loss']
                       for other in lost_slots(round_.junior, round_.module, current,
                                               round_.clock()))
        except Exception:
            return False

    def can_start(free, slot=None):
        return not stopped[0] and still_there(slot)

    def make_start(slot):
        def start(free):
            tried.add(slot['loss'])
            if stopped[0]:
                return 'settled'
            if round_.dry:
                round_.count_start()
                said = f"would recover {slot['session']} {slot['ref']}"
                print(said)
                round_.started.append(said)
                return 'started'
            root = round_.run_root()
            if root is None:
                stopped[0] = True
                round_.count('lost-failed', f"{slot['ref']} no stable checkout")
                return 'stop'

            def write_brief(lost_slot, text, suffix):
                name = ('lost--' + lost_slot['ref'].replace('/', '--').replace('#', '--')
                        + '--' + suffix + '.md')
                return round_.write_brief(name, text)

            def run(words):
                script = os.path.join(root, 'script', 'opencode_junior')
                return round_.command([sys.executable, script, *words],
                                      passing.START_SECONDS, passing.STOP_SECONDS)

            result = recover_slot(
                round_.junior, round_.module, slot, root, run, write_brief,
                notify=lambda s, c, text: default_notify(round_.junior, s, c, text),
                now=round_.clock(), pid=os.getpid(), count_start=round_.count_start,
                uncount=round_.uncount, count=round_.count)
            outcome = result.get('outcome')
            if outcome == 'started':
                said = f"lost {result.get('session')} {slot['ref']}"
                print(said)
                round_.started.append(said)
                return 'started'
            if outcome == 'timeout':
                stopped[0] = True
                round_.count('lost-timeout', slot['ref'])
                return 'stop'
            if outcome == 'held':
                stopped[0] = True
                round_.count('lost-held', f"{slot['ref']} {result.get('reason', '')}".strip())
                return 'stop'
            if outcome == 'given_up':
                if result.get('reason'):
                    round_.notes.append(f"lost-given-up {slot['ref']} {result['reason']}")
                return 'settled'
            if outcome == 'failed':
                round_.count('lost-failed', f"{slot['ref']} {result.get('detail', '')}".strip())
                return 'settled'
            return 'settled'
        return start

    candidates = []
    for slot in slots:
        item = {'ref': str(slot['ref']).lower(), 'status': 'In progress', 'level': None,
                'created': str(slot.get('started') or ''), 'red': False, 'started': True,
                'open_pull_request': bool(slot.get('pull_request'))}
        candidates.append(passing.candidate(
            item, make_start(slot), lambda free, slot=slot: can_start(free, slot), kind='lost'))
    return candidates, False, finish
