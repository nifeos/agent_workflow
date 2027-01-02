"""The step of a pass that takes up an issue whose wait outside the factory is over.

`script/orchestrator_pass.py` imports this module in `Round.run` and calls `candidates`; it is not
a command. It reads the waiting records of the host's state and the `waiting_results` that
`script/orchestrator_issue_states.py` computed in this pass, so it makes no GitHub read of its own.

WHAT IT DOES. A record whose issue is no longer open is dropped from the host's state in the
finish and counted `wait-dropped <issue>`; a dry run prints `would drop waiting <issue>`. A record
whose wait still stands is left alone. A record whose wait is over gives one candidate whose order
item has `started` true, so that the one order of work puts it in the started place, ahead of
every not-started issue that is not urgent (red main and urgent not-started work stay ahead). The
candidate resumes the same session with `script/opencode_junior continue <worktree>
<session> <brief> --detach --waiting <issue>`. When the launcher answers `no session` (exit 2),
the pass removes the record and starts one new senior from the record on the issue with `start
<root> <brief> --agent senior-engineer --parent <parent|none> --detach --waiting <issue>` and
`--pull-request <pr>` when the record names one, else `--issue <issue>`. A refusal that begins `not
admitted` keeps the record and ends the step, counted `wait-held <issue> (<message>)`; an over
record that the step did not try is counted `wait-held <issue> <reason>` in the finish.

THE WORDS. `wait`, `wait-held`, `wait-dropped`, `wait-failed`, `wait-timeout`, and the brief
`pass-briefs/wait--<owner>--<repo>--<N>.md`. A dry run prints `would take up <issue>`.

Names: the module, `candidates`, the words above and the brief are provisional, minted 2026-12-31
(UTC) by lane/893-slot-record.
Name: provisional, minted 2026-12-31 (UTC) in nifeos/agent_workflow#1133: waited_lines.
"""

import os
import re
import sys

SESSION_LINE = re.compile(r'session (ses_[A-Za-z0-9]+)')
PREFIX = 'opencode_junior: '
WAIT_LINE = re.compile(r'[\s>*_-]*(?:[0-9]+[.)]\s*)?[*_]*(?:held on|blocked[ -](?:on|by)|'
                       r'do not mark this pull request ready)\b(.*)', re.I)
WAITING_LINE = re.compile(r'[\s>*-]*WAITING (.*)')
NO_WAIT = re.compile(r'[\W_]*(?:none|nothing)\b', re.I)
WAITS_ON_A_PERSON = frozenset(('needs-architect', 'needs-bench'))


def waited_lines(pull, trusted, refs):
    """`(target, reason)` pairs, one for each lower-case `<owner>/<repo>#<N>` that `pull` waits
    for, from its wait lines and the newest `WAITING` line of a trusted comment that has one.
    `reason` is the text beside the target refs on that line, or `''` when the line gives none."""
    repository = pull['repository']['nameWithOwner']
    texts = [WAIT_LINE.match(line).group(1) for line in pull['body'].split('\n')
             if WAIT_LINE.match(line)]
    comments = (pull.get('comments') or {}).get('nodes') or []
    for one in sorted(comments, key=lambda comment: comment['createdAt'], reverse=True):
        if not trusted(one['author']):
            continue
        if one['lastEditedAt'] is not None and not trusted(one['editor']):
            continue
        waiting = [WAITING_LINE.match(line).group(1) for line in one['body'].split('\n')
                   if WAITING_LINE.match(line)]
        if waiting:
            texts.append(waiting[-1])
            break
    own = f'{repository}#{pull["number"]}'.lower()
    found = []
    for text in texts:
        if NO_WAIT.match(text):
            continue
        targets, reason_parts = [], []
        for part in re.split(r'[,\s]+', text):
            if not part:
                continue
            targets_of = [target for kind, target in refs('Blocked-by: ' + part, repository)
                          if kind == 'blocked-by']
            if targets_of:
                targets.extend(target.lower() for target in targets_of)
            elif re.search(r'[A-Za-z0-9]', part):
                reason_parts.append(part)
        reason = ' '.join(reason_parts)
        for target in targets:
            if target != own:
                found.append((target, reason))
    return found


def waited_items(pull, trusted, refs):
    """The set of lower-case `<owner>/<repo>#<N>` that `pull` waits for, from its wait lines and
    the newest `WAITING` line of a trusted comment that has one."""
    return {target for target, _reason in waited_lines(pull, trusted, refs)}


def launcher_message(err):
    """The last line of `err` that begins with the launcher's prefix, without it, or None."""
    found = [line for line in (err or '').split('\n') if line.startswith(PREFIX)]
    return found[-1][len(PREFIX):] if found else None


def candidates(round_, passing, free, limit, allowed):
    """The candidates for the issues whose wait outside is over: `(candidates, stop, finish)`."""
    noop = lambda free, allowed: None
    state = round_.module.snapshot()
    records = round_.module.waiting(state)
    if not records:
        return [], False, noop
    results = getattr(round_, 'waiting_results', None)
    if results is None:
        return [], False, noop

    gone = []
    over = []
    for record in records:
        issue_ref = record.get('issue') if isinstance(record, dict) else None
        if not isinstance(issue_ref, str):
            continue
        result = results.get(issue_ref.lower())
        if result == 'gone':
            gone.append(record)
        elif result == 'over':
            over.append(record)

    issues = None
    if over:
        try:
            scripts = round_.scripts()
            graph = round_.waiting_graph(scripts)
            issues = graph.get('issues') if isinstance(graph, dict) else None
        except (passing.ReadFailed, round_.junior.Failure, OSError, round_.module.Error):
            issues = None
    stopped = [False]
    tried = set()

    def finish(free, allowed):
        for record in gone:
            issue_ref = record.get('issue')
            if round_.dry:
                print(f'would drop waiting {issue_ref}')
            else:
                round_.module.remove_waiting(round_.module.default_state_path(), issue_ref,
                                             record.get('session'))
            round_.count('wait-dropped', issue_ref)
        if free <= 0:
            reason = 'slots-full'
        elif len(round_.memory['starts']) >= limit:
            reason = 'daily-limit'
        elif allowed == 0:
            reason = f'credit-{round_.word}'
        else:
            reason = None
        if reason is not None:
            for record in over:
                if id(record) in tried:
                    continue
                round_.count('wait-held', f"{record.get('issue')} {reason}")

    if not isinstance(issues, dict):
        return [], False, finish

    order = round_.order_module()
    candidates = []
    for record in over:
        issue_ref = record.get('issue')
        issue = issues.get(str(issue_ref).lower())
        if not isinstance(issue, dict):
            continue
        item = order.issue_item(issue, issue.get('repository'))
        item['started'] = True

        def still_there(issue_ref=issue_ref, session=record.get('session')):
            try:
                current = round_.module.snapshot()
                return any(str(other.get('issue') or '').lower() == str(issue_ref).lower()
                           and other.get('session') == session
                           for other in round_.module.waiting(current))
            except (round_.module.Error, OSError):
                return False

        def can_start(free, still_there=still_there):
            return not stopped[0] and still_there()

        def make_start(record=record, issue_ref=issue_ref):
            def start(free):
                tried.add(id(record))
                if stopped[0]:
                    return 'settled'
                session = record.get('session')
                worktree = record.get('worktree')
                pull_request = record.get('pull_request')
                ref = pull_request or issue_ref
                try:
                    words = round_.module.wait_text(record.get('wait'))
                except round_.module.Error as err:
                    round_.count('wait-failed', f'{issue_ref} {err}')
                    return 'settled'
                first = (f'The event is the end of a wait on {ref}: its wait for {words} is '
                         f'over.')
                resume_text = first + '\nTake the lane again as its owner; the slot is yours ' \
                    'again.\n'
                name = 'wait--' + issue_ref.replace('/', '--').replace('#', '--') + '.md'
                if round_.dry:
                    round_.count_start()
                    print(f'would take up {issue_ref}')
                    round_.started.append(f'would take up {issue_ref}')
                    return 'started'
                root = round_.run_root()
                if root is None:
                    stopped[0] = True
                    round_.count('wait-failed', f'{issue_ref} no stable checkout')
                    return 'stop'
                brief = round_.write_brief(name, resume_text)
                at = round_.count_start()
                round_.allow_interrupt()
                script = os.path.join(root, 'script', 'opencode_junior')
                code, out, err, timed_out = round_.command(
                    [sys.executable, script, 'continue', worktree, session, brief, '--detach',
                     '--waiting', issue_ref], passing.START_SECONDS, passing.STOP_SECONDS)
                if timed_out:
                    stopped[0] = True
                    round_.count('wait-timeout', issue_ref)
                    return 'stop'
                if code == 0:
                    found = next(filter(None, map(SESSION_LINE.fullmatch, out.split('\n'))), None)
                    if found is not None:
                        said = f'wait {found[1]} {issue_ref}'
                        print(said)
                        round_.started.append(said)
                        round_.module.remove_waiting(round_.module.default_state_path(),
                                                     issue_ref, session)
                        return 'started'
                message = launcher_message(err) or ''
                if code == 1 and message.startswith('not admitted'):
                    stopped[0] = True
                    round_.uncount(at)
                    round_.count('wait-held', f'{issue_ref} {message}')
                    return 'stop'
                if code == 2 and message.startswith('no session'):
                    round_.uncount(at)
                    removed = round_.module.remove_waiting(round_.module.default_state_path(),
                                                           issue_ref, session)
                    if removed is None:
                        return 'settled'
                    try:
                        ids = round_.junior.load_agent_id()
                        old = round_.junior.ledger_record(ids, session)
                    except (OSError, round_.junior.Failure):
                        old = None
                    parent = old.get('parent') if isinstance(old, dict) else None
                    replacement = (first + '\n'
                                   + f'Issue: {issue_ref}\n'
                                   + (f'Pull request: {pull_request}\n' if pull_request else '')
                                   + f'Worktree: {worktree}\n'
                                   + f'The previous session {session} could not be resumed.\n'
                                   + 'Read the record on the issue with '
                                   + 'agents/repo-owner/scripts/inbox.py item '
                                   + f'{issue_ref} from a checkout of nifeos/agent_workflow, '
                                   + 'take the lane, and carry on from it.\n')
                    brief = round_.write_brief(name, replacement)
                    target = (['--pull-request', pull_request] if pull_request
                              else ['--issue', issue_ref])
                    said = round_.begin(
                        ['start', root, brief, '--agent', 'senior-engineer', '--parent',
                         parent or 'none', '--detach', *target, '--waiting', issue_ref],
                        round_.count_start(), 'wait', issue_ref, root)
                    if said == 'started':
                        return 'started'
                    return 'settled'
                round_.uncount(at)
                round_.count('wait-failed', f'{issue_ref} {message}'.strip())
                return 'settled'
            return start

        candidates.append(passing.candidate(item, make_start(), can_start, kind='wait'))

    return candidates, False, finish
