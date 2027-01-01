#!/usr/bin/env python3
"""The `help` call of `script/helper`: an owner helps the item that its issue waits for, by the
rules of nifeos/agent_workflow#896. It is loaded by `script/helper` with its names bound, and is
not a command. Name: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""

import contextlib
import dataclasses
import datetime
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

# The labels that hold an item from being taken over, and the lines that keep it for someone.
# Names: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896.
HOLD_LABELS = frozenset(('needs-architect', 'needs-bench', 'blocked', 'needs-owner',
                         'held-by-lane'))
KEEP_LINE = re.compile(
    r'[\s>*_-]*(?:[0-9]+[.)]\s+)?[*_]*(?:do not mark this pull request ready\b|'
    r'do not take\b|held on\b|held for\b|kept for\b|reserved for\b|left for\b|'
    r'leave for\b)', re.IGNORECASE)
WAIT_NONE = re.compile(r'^[\W_]*(?:none|nothing)\b', re.IGNORECASE)
RULING_LINE = re.compile(
    r'^(?:Ruling:[ \t]*\S|Ruling[ \t]*\([^\n)]*\)[ \t]*:[ \t]*\S|#+[ \t]+Ruling\b)',
    re.MULTILINE)
OWNER_PART = re.compile(r'\*\*Owner:\*\*[ \t]*`?([^`\s]+)`?'
                        r'(?:[ \t]+since[ \t]+[0-9][0-9TZ:.+\-]*'
                        r'(?:[ \t]+[0-9]{2}:[0-9]{2}(?::[0-9]{2})?Z?)?)?')
BOUND = (
    'Refusal', 'CALL_SECONDS', 'GH_SECONDS', 'AGAIN', 'POLL_SECONDS', 'REVIEW_WAIT',
    'REVIEW_TIMEOUT', 'load_launcher', 'sessions_folder', 'load_record', 'save_record',
    'write_text', 'helpers_folder', 'next_record_id', 'matching_records', 'session_agent',
    'juniors_pending', 'gh_read', 'answer_client', 'ask_server', 'send_delivered',
    'unfinished_message',
)


def bind(names):
    """Bind the names of `script/helper` that this module calls."""
    globals_ = globals()
    for name in BOUND:
        globals_[name] = names[name]


def call_help(item, worktree, release=False):
    """The `help` call: take the item that the issue of this slot waits for, or release a held
    item. `(exit code)`, printing as the contract says. Name: provisional, minted 2027-01-01 (UTC)
    in nifeos/agent_workflow#896."""
    junior = load_launcher()
    try:
        table = junior.process_arguments()
        found = junior.launched_session(table) or junior.launched_claude(table)
        if found is None or found[1] not in junior.LANE_ROLES:
            raise Refusal('this is not a launched senior session')
        _launcher_pid, _role, session = found
        named = os.environ.get('OPENCODE_SESSION_ID')
        if named and named != session:
            raise Refusal('a subagent of a session cannot call its helper')
        worktree = os.path.abspath(worktree)
        try:
            os.chdir(sessions_folder(junior))
        except OSError as err:
            raise Refusal(f'cannot change to the session folder: {err.strerror}')
        began = time.monotonic()
        deadline = began + CALL_SECONDS
        socket_name = f'{session}.helper'
        payload = {'kind': 'help', 'item': item, 'worktree': worktree, 'release': release}
        request = json.dumps(payload) + '\n'
        answer, code, message = ask_server(socket_name, session, request, deadline, 'help',
                                           item, began)
        if code is not None:
            print(message, file=sys.stderr)
            return code
        if 'refused' in answer:
            raise Refusal(str(answer['refused']))
        if 'done' in answer and 'id' not in answer:
            print(answer['done'])
            return 0
        if 'id' not in answer:
            raise Refusal(f'the server of {session} has gone')
        record_id = answer['id']
        review_kind = answer.get('review_kind', 'final')
        pull_request = answer.get('pull_request', item)
        helpers = f'{session}.helpers'
        record_path = os.path.join(helpers, f'{record_id}.json')
        while True:
            record = load_record(record_path)
            if isinstance(record, dict) and 'exit' in record:
                break
            if not os.path.exists(socket_name):
                print(f'helper: the server of {session} has gone', file=sys.stderr)
                return 3
            if time.monotonic() >= deadline:
                print(unfinished_message(review_kind, pull_request, time.monotonic() - began),
                      file=sys.stderr)
                return AGAIN
            time.sleep(min(POLL_SECONDS, max(0, deadline - time.monotonic())))
        out_path = os.path.join(helpers, f'{record_id}.out')
        err_path = os.path.join(helpers, f'{record_id}.err')
        data_out = b''
        data_err = b''
        with contextlib.suppress(OSError):
            with open(out_path, 'rb') as f:
                data_out = f.read()
        with contextlib.suppress(OSError):
            with open(err_path, 'rb') as f:
                data_err = f.read()
        if data_out:
            if hasattr(sys.stdout, 'buffer'):
                sys.stdout.buffer.write(data_out)
            else:
                sys.stdout.write(data_out.decode('utf-8', 'replace'))
        if data_err:
            if hasattr(sys.stderr, 'buffer'):
                sys.stderr.buffer.write(data_err)
            else:
                sys.stderr.write(data_err.decode('utf-8', 'replace'))
        sys.stdout.flush()
        sys.stderr.flush()
        send_delivered(socket_name, record_id)
        exit_code = record['exit']
        if isinstance(exit_code, int) and exit_code < 0:
            exit_code = 128 + (-exit_code)
        return exit_code if isinstance(exit_code, int) else 1
    except Refusal as err:
        print(f'helper: {err}', file=sys.stderr)
        return 3
    except junior.Failure as err:
        print(f'helper: {err}', file=sys.stderr)
        return 3




# ---- helping the item that the issue of a slot waits for ---------------------------------------

def gh_call(args, what, writing=False):
    """Run `gh` with `args` and return its stdout; a Refusal when it fails. Name: provisional,
    minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    try:
        result = subprocess.run(['gh', *args], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=GH_SECONDS)
    except subprocess.TimeoutExpired:
        raise Refusal(f'GitHub did not answer for {what} within {GH_SECONDS} s')
    except OSError as err:
        raise Refusal(f'GitHub did not answer for {what}: {err}')
    if result.returncode != 0:
        detail = result.stderr.strip() or f'exit {result.returncode}'
        verb = 'write' if writing else 'answer'
        raise Refusal(f'GitHub did not {verb} for {what}: {detail}')
    return result.stdout


def gh_run(*args):
    """The stdout of `gh` with `args` for a caller that asks for `Failure`. Name: provisional,
    minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    return gh_call(list(args), 'the request')


def gh_json(args, what):
    """The JSON answer of `gh` with `args`. Name: provisional, minted 2027-01-01 (UTC) in
    nifeos/agent_workflow#896."""
    out = gh_call(args, what)
    try:
        return json.loads(out)
    except ValueError:
        raise Refusal(f'GitHub did not answer for {what}: the answer is not JSON')


def _login(author):
    if isinstance(author, dict):
        login = author.get('login')
        bot = (author.get('type') == 'Bot' or author.get('__typename') == 'Bot'
               or author.get('is_bot') is True)
    elif isinstance(author, str):
        login = author
        bot = False
    else:
        return None
    if not isinstance(login, str) or not login:
        return None
    if login.startswith('app/'):
        login = login[4:]
        bot = True
    if bot and not login.endswith('[bot]'):
        login += '[bot]'
    return login


def _labels(value):
    found = set()
    for label in value or []:
        if isinstance(label, dict) and isinstance(label.get('name'), str):
            found.add(label['name'])
        elif isinstance(label, str):
            found.add(label)
    return found


def _comments(value):
    found = []
    for comment in value or []:
        if not isinstance(comment, dict):
            continue
        found.append({
            'id': comment.get('id'),
            'author': _login(comment.get('author') or comment.get('user')),
            'body': comment.get('body') if isinstance(comment.get('body'), str) else '',
            'created': comment.get('createdAt') or comment.get('created_at') or '',
            'editor': _login(comment.get('editor')),
        })
    return found


def _reviews(value):
    found = []
    for review in value or []:
        if not isinstance(review, dict):
            continue
        commit = review.get('commit')
        if isinstance(commit, dict):
            commit = commit.get('oid')
        if not isinstance(commit, str):
            commit = review.get('commit_id') or review.get('commitId')
        found.append({
            'id': review.get('id'),
            'author': _login(review.get('author') or review.get('user')),
            'body': review.get('body') if isinstance(review.get('body'), str) else '',
            'submitted': review.get('submittedAt') or review.get('submitted_at') or '',
            'commit': commit,
            'state': review.get('state') or '',
        })
    return found


def _rest_pages(args, what):
    out = gh_json(args, what)
    if not isinstance(out, list):
        return []
    if out and all(isinstance(page, list) for page in out):
        return [item for page in out for item in page]
    if all(isinstance(item, dict) for item in out):
        return out
    return []


def _blocked_refs(value, repository):
    found = set()
    nodes = value.get('nodes') if isinstance(value, dict) else value
    for node in nodes or []:
        if not isinstance(node, dict) or node.get('state') not in (None, 'OPEN'):
            continue
        url = node.get('url')
        if isinstance(url, str):
            matched = re.search(
                r'github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(?:issues|pull)/([0-9]+)',
                url)
            if matched:
                found.add(f'{matched.group(1)}#{matched.group(2)}'.lower())
                continue
        number = node.get('number')
        if isinstance(number, int) and isinstance(repository, str):
            found.add(f'{repository}#{number}'.lower())
    return found


def read_gh_item(junior, ref):
    """One issue or pull request as a dict: `kind`, `state`, `body`, `author`, `labels`,
    `comments`, `reviews`, `blocked_by`, `is_fork`, `is_draft`, `head_ref`, `head_oid`,
    `merge_state`, `review_decision`. Name: provisional, minted 2027-01-01 (UTC) in
    nifeos/agent_workflow#896."""
    matched = re.fullmatch(junior.PULL_REQUEST_FORM, ref)
    if matched is None:
        raise Refusal(f'bad item {ref}')
    owner, repo, number = matched.groups()
    repository = f'{owner}/{repo}'
    meta = gh_json(['api', f'repos/{repository}/issues/{number}'], ref)
    if not isinstance(meta, dict):
        raise Refusal(f'GitHub did not answer for {ref}: unexpected response')
    is_pull = bool(meta.get('pull_request'))
    if is_pull:
        node = gh_json(
            ['pr', 'view', number, '-R', repository, '--json',
             'number,state,body,author,labels,isCrossRepository,isDraft,headRefName,headRefOid,'
             'comments,reviews,closingIssuesReferences,title,url,createdAt,updatedAt,'
             'reviewDecision,mergeStateStatus'], ref)
    else:
        node = gh_json(
            ['issue', 'view', number, '-R', repository, '--json',
             'number,state,body,author,labels,assignees,blockedBy,comments,title,url,createdAt,'
             'updatedAt'], ref)
    if not isinstance(node, dict):
        raise Refusal(f'GitHub did not answer for {ref}: unexpected response')
    state = node.get('state')
    if not isinstance(state, str):
        state = 'OPEN'
    comments = _rest_pages(
        ['api', '--paginate', '--slurp', f'repos/{repository}/issues/{number}/comments'], ref)
    reviews = []
    if is_pull:
        reviews = _rest_pages(
            ['api', '--paginate', '--slurp', f'repos/{repository}/pulls/{number}/reviews'], ref)
    item = {
        'ref': ref,
        'repository': repository,
        'number': int(number),
        'kind': 'pull_request' if is_pull else 'issue',
        'state': state.upper(),
        'body': node.get('body') if isinstance(node.get('body'), str) else '',
        'author': _login(node.get('author')),
        'labels': _labels(node.get('labels')),
        'assignees': node.get('assignees') or [],
        'comments': _comments(comments),
        'reviews': _reviews(reviews),
        'blocked_by': _blocked_refs(node.get('blockedBy'), repository),
        'is_fork': bool(node.get('isCrossRepository')) if is_pull else False,
        'is_draft': bool(node.get('isDraft')) if is_pull else False,
        'head_ref': node.get('headRefName') if isinstance(node.get('headRefName'), str) else '',
        'head_oid': node.get('headRefOid') if isinstance(node.get('headRefOid'), str) else '',
        'merge_state': node.get('mergeStateStatus') or '',
        'review_decision': node.get('reviewDecision') or '',
        'title': node.get('title') if isinstance(node.get('title'), str) else '',
        'url': node.get('url') if isinstance(node.get('url'), str) else '',
        'created_at': node.get('createdAt') or '',
        'updated_at': node.get('updatedAt') or '',
    }
    return item


def _trusted_login(login, trust_mod, *lists):
    return bool(login) and any(trust_mod.author_trusted(login, one) for one in lists)


def _wait_refs(text, repository, deps):
    """The refs that a trusted text waits for, from its wait lines only. Name: provisional, minted
    2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    found = set()
    if not isinstance(text, str) or not text:
        return found
    for line in text.splitlines():
        refs = deps.refs(line, repository)
        for kind, target in refs:
            if kind == 'blocked-by':
                found.add(target.lower())
        if re.match(r'(?i)^\s*(?:waits for|held on)\s*:', line):
            for target in _named_refs(line.split(':', 1)[1], repository, deps):
                found.add(target)
    return found


def _named_refs(text, repository, deps):
    found = set()
    pattern = re.compile(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:issues|pull)/'
                         r'[0-9]+|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+|#[0-9]+')
    for match in pattern.finditer(text or ''):
        target = deps.normalize(match.group(0), repository)
        if target:
            found.add(target.lower())
    return found


def item_wait_refs(item, deps, trust_mod, trust_lists, wait_lists=None):
    """The lower-case refs that `item` waits for: its native open blockers, wait lines that a
    trusted author wrote in its body or comments, and the newest trusted `WAITING` line. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    found = set(item.get('blocked_by') or ())
    repository = item['repository']
    lists = (wait_lists,) if wait_lists is not None else (trust_lists,)
    if _trusted_login(item.get('author'), trust_mod, *lists):
        found.update(_wait_refs(item.get('body') or '', repository, deps))
    waiting_candidates = []
    if _trusted_login(item.get('author'), trust_mod, *lists):
        for line in (item.get('body') or '').splitlines():
            stripped = re.sub(r'^[\s>*-]*', '', line)
            if stripped.startswith('WAITING '):
                waiting_candidates.append(
                    (item.get('updated_at') or item.get('created_at') or '',
                     stripped[len('WAITING '):]))
    for comment in item.get('comments') or []:
        if not _trusted_login(comment.get('author'), trust_mod, *lists):
            continue
        found.update(_wait_refs(comment.get('body') or '', repository, deps))
        for line in (comment.get('body') or '').splitlines():
            stripped = re.sub(r'^[\s>*-]*', '', line)
            if stripped.startswith('WAITING '):
                waiting_candidates.append((comment.get('created') or '',
                                           stripped[len('WAITING '):]))
    if waiting_candidates:
        _when, reason = max(waiting_candidates, key=lambda pair: pair[0])
        if not WAIT_NONE.match(reason):
            found.update(_named_refs(reason, repository, deps))
    found.discard(item['ref'].lower())
    return found


def _trusted_texts(item, trust_mod, trust_lists, wait_lists=None):
    texts = []
    lists = (wait_lists,) if wait_lists is not None else (trust_lists,)
    if _trusted_login(item.get('author'), trust_mod, *lists):
        texts.append((item.get('body') or '',
                      item.get('updated_at') or item.get('created_at') or '',
                      item.get('author')))
    for comment in item.get('comments') or []:
        if not _trusted_login(comment.get('author'), trust_mod, *lists):
            continue
        texts.append((comment.get('body') or '', comment.get('created') or '',
                      comment.get('author')))
    return texts


def ask_without_ruling(item, trust_mod, trust_lists, wait_lists=None):
    """True when `item` carries an `Ask:` from a trusted author with no newer ruling. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    asks, rulings = [], []
    members = getattr(trust_lists, 'members', frozenset())
    for text, when, author in _trusted_texts(item, trust_mod, trust_lists, wait_lists):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        is_ask = bool(lines and lines[0].startswith('Ask:'))
        if is_ask:
            asks.append(when)
        if is_ask or (author or '').lower() not in members:
            continue
        for match in RULING_LINE.finditer(text):
            rulings.append(when)
    if not asks:
        return False
    return not rulings or max(asks) > max(rulings)


def keep_line_present(item, trust_mod, trust_lists, wait_lists=None):
    """True when a trusted body or comment has a line that keeps `item` for someone. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    for text, _when, _author in _trusted_texts(item, trust_mod, trust_lists, wait_lists):
        for line in text.splitlines():
            if KEEP_LINE.match(line):
                return True
    return False


def hold_reasons(item, trust_mod, trust_lists, wait_lists=None):
    """The holds on `item` by the rules of nifeos/agent_workflow#896. Name: provisional, minted
    2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    found = []
    labels = sorted(item.get('labels') & HOLD_LABELS)
    if labels:
        found.append('the label ' + ', '.join(labels))
    if ask_without_ruling(item, trust_mod, trust_lists, wait_lists):
        found.append('an Ask without its ruling')
    if keep_line_present(item, trust_mod, trust_lists, wait_lists):
        found.append('a line that keeps it for someone')
    return found


def _clean_final_review(item, trust_mod, review_lists):
    head = item.get('head_oid') or ''
    verdict_line = re.compile(r'^\*\*Verdict:\*\*(.*)$', re.MULTILINE)
    found = []
    for review in item.get('reviews') or []:
        if not _trusted_login(review.get('author'), trust_mod, review_lists):
            continue
        body = review.get('body') or ''
        first = [line.lstrip() for line in body.splitlines()[:3]]
        if not any(line.startswith('# Review of') for line in first):
            continue
        found.append(review)
    if not found:
        return False
    newest = max(found, key=lambda one: one.get('submitted') or '')
    if str(newest.get('state') or '').upper() == 'DISMISSED':
        return False
    if not head or newest.get('commit') != head:
        return False
    verdicts = verdict_line.findall(newest.get('body') or '')
    return len(verdicts) == 1 and verdicts[0].strip().removesuffix('.') == 'merge as is'


def wait_right(own_item, own_pr, target_item, own_ref, target_ref, trust_mod, review_lists):
    """`('stands'|'off', reason)` of the wait of `own_item` on `target_ref`. Name: provisional,
    minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    if target_item.get('state') in ('CLOSED', 'MERGED'):
        return 'off', f'{target_ref} is {target_item["state"].lower()}'
    if own_pr is None:
        return 'stands', f'the next step of {own_ref} is to open its pull request'
    if own_pr.get('state') in ('CLOSED', 'MERGED'):
        return 'off', f'{own_pr["ref"]} is {own_pr["state"].lower()}'
    if _clean_final_review(own_pr, trust_mod, review_lists):
        return 'off', (f'the next step of {own_ref} is to mark {own_pr["ref"]} ready and merge, '
                       'which this wait does not stop')
    if (not own_pr.get('is_draft') and own_pr.get('review_decision') == 'APPROVED'
            and own_pr.get('merge_state') == 'CLEAN'):
        return 'off', (f'the next step of {own_ref} is to merge {own_pr["ref"]}, which this wait '
                       'does not stop')
    return 'stands', f'the next step of {own_ref} still needs its work'


def _remove_wait_lines(body, target_ref, repository, deps):
    kept = []
    removed = False
    target = target_ref.lower()
    pattern = re.compile(
        r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:issues|pull)/[0-9]+|'
        r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+|#[0-9]+')
    for line in (body or '').splitlines():
        refs = deps.refs(line, repository)
        blocked = {name.lower() for kind, name in refs if kind == 'blocked-by'}
        stripped = re.sub(r'^[\s>*-]*', '', line)
        wait_line = re.match(r'(?i)^\s*(?:waits for|held on|blocked[- ]by|blocked[- ]on)\b',
                             line)
        if stripped.startswith('WAITING ') and target in _named_refs(line, repository, deps):
            removed = True
            continue
        if target in blocked:
            if len(blocked) == 1:
                removed = True
                continue
            def drop(match):
                if deps.normalize(match.group(0), repository) and \
                        deps.normalize(match.group(0), repository).lower() == target:
                    return ''
                return match.group(0)
            edited = pattern.sub(drop, line)
            edited = re.sub(r',\s*,', ',', edited)
            edited = re.sub(r'[ \t]+,', ',', edited)
            edited = re.sub(r',\s*$', '', edited).rstrip()
            removed = True
            if edited and not re.match(r'(?i)^\s*(?:blocked[- ]by|blocked[- ]on)\s*:\s*$',
                                       edited):
                kept.append(edited)
            continue
        if wait_line and target in _named_refs(line, repository, deps):
            removed = True
            continue
        kept.append(line)
    text = '\n'.join(kept)
    if body and body.endswith('\n'):
        text += '\n'
    return text, removed


def _temporary_text(folder, text):
    fd, path = tempfile.mkstemp(dir=folder, prefix='help-', suffix='.md')
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        os.chmod(path, 0o600)
        handle.write(text)
    return path


def remove_wait_from_item(junior, session, own_ref, own_item, target_ref, reason, deps,
                          trust_mod, trust_lists, target_kind='issue', wait_lists=None):
    """Take the wait on `target_ref` off `own_item` and say why on it. Name: provisional, minted
    2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    repository = own_item['repository']
    number = str(own_item['number'])
    target = target_ref.lower()
    if own_item['kind'] == 'issue' and target in (own_item.get('blocked_by') or set()):
        target_repo, _, target_number = target_ref.rpartition('#')
        part = 'pull' if target_kind == 'pull_request' else 'issues'
        url = f'https://github.com/{target_repo}/{part}/{target_number}'
        gh_call(['issue', 'edit', number, '-R', repository, '--remove-blocked-by', url],
                own_ref, writing=True)
    body, removed = _remove_wait_lines(own_item.get('body') or '', target_ref, repository, deps)
    if removed:
        folder = helpers_folder(session)
        path = _temporary_text(folder, body)
        try:
            verb = 'issue' if own_item['kind'] == 'issue' else 'pr'
            gh_call([verb, 'edit', number, '-R', repository, '--body-file', path], own_ref,
                    writing=True)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(path)
    for comment in own_item.get('comments') or []:
        comment_author = comment.get('author')
        comment_lists = (wait_lists,) if wait_lists is not None else (trust_lists,)
        if not _trusted_login(comment_author, trust_mod, *comment_lists):
            continue
        comment_id = comment.get('id')
        if not isinstance(comment_id, int) or isinstance(comment_id, bool):
            continue
        edited_body, changed = _remove_wait_lines(comment.get('body') or '', target_ref,
                                                  repository, deps)
        if not changed:
            continue
        edited_body = edited_body.strip() or f'Wait on {target_ref} taken off.'
        gh_call(['api', '-X', 'PATCH',
                 f'repos/{repository}/issues/comments/{comment_id}',
                 '-f', f'body={edited_body}'], own_ref, writing=True)
    gh_call(['issue', 'comment', number, '-R', repository, '--body',
             f'Wait on {target_ref} taken off: {reason}.'], own_ref, writing=True)


def _owner_of_body(body):
    matched = OWNER_PART.search((body or '').split('\n', 1)[0])
    return matched.group(1) if matched else 'none'


def _fleet_module(junior):
    return junior.load_beside('fleet_owner', junior.FLEET_OWNER_PATH)


def set_pr_owner_line(junior, session, ref, body, old, new):
    """Write the owner line of `ref` from `old` to `new`, keeping the Fleet field. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    fleet = _fleet_module(junior)
    line, newline, rest = (body or '').partition('\n')
    if not line.startswith('**Lane:**'):
        raise Refusal(f'the first line of {ref} does not start with `**Lane:**`')
    matched = OWNER_PART.search(line)
    current = matched.group(1) if matched else 'none'
    if current != old:
        raise Refusal(f'{ref} names the owner {current}, not {old}; nothing sent')
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    part = f'**Owner:** `{new}` since {now}'
    if matched:
        line = line[:matched.start()] + part + line[matched.end():]
    else:
        end = '\r' if line.endswith('\r') else ''
        line = f'{line.removesuffix(end)} \u00b7 {part}{end}'
    updated = fleet.with_fleet(line + newline + rest, fleet.fleet_for(old, new))
    folder = helpers_folder(session)
    path = _temporary_text(folder, updated)
    repository, _, number = ref.rpartition('#')
    try:
        gh_call(['pr', 'edit', number, '-R', repository, '--body-file', path], ref, writing=True)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(path)
    return updated


def _session_states(junior):
    folder = sessions_folder(junior)
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for name in names:
        if not name.endswith('.json'):
            continue
        state = junior.read_state(os.path.join(folder, name))
        if isinstance(state, dict):
            found.append((name[:-len('.json')], state))
    return found


def owner_ended(junior, owner):
    """True when `owner` is on this host and no session of it runs; False for another host or an
    owner the host does not know. Name: provisional, minted 2027-01-01 (UTC) in
    nifeos/agent_workflow#896."""
    if not isinstance(owner, str) or owner == 'none':
        return False
    fleet = _fleet_module(junior)
    host = fleet.owner_host(owner)
    if host is None or host != fleet.local_fleet():
        return False
    found = False
    for session, state in _session_states(junior):
        if state.get('owner') != owner:
            continue
        found = True
        if junior.launcher_running(session):
            return False
        if state.get('status') == 'running' and state.get('ended') is None:
            return False
    return found


def _session_running(junior, orchestrator, snapshot, session):
    """True when `session` still runs on this host: its launcher lock is held or a row of it is
    alive. Name: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    if not isinstance(session, str) or not session:
        return False
    try:
        if junior.launcher_running(session):
            return True
    except Exception:
        pass
    for row in snapshot.get('rows', []):
        if row.get('session') == session and orchestrator.is_alive(row.get('pid')):
            return True
    return False


def local_holder(junior, orchestrator, snapshot, item, session):
    """The other session or slot on this host that works on `item`, or None. Name: provisional,
    minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    lower = item.lower()
    try:
        for record in orchestrator.taken(snapshot):
            if (str(record.get('item') or '').lower() == lower
                    and record.get('session') != session
                    and _session_running(junior, orchestrator, snapshot,
                                         record.get('session'))):
                return f"the slot {record.get('session')}"
    except orchestrator.Error:
        pass
    for row in snapshot.get('rows', []):
        if (str(row.get('lane') or '').lower() == lower
                and orchestrator.is_alive(row.get('pid'))):
            return f"session {row.get('session')}"
    for entry in snapshot.get('queue', []):
        if str(entry.get('lane') or '').lower() == lower:
            return f"the queue"
    for row in orchestrator.helpers(snapshot):
        if not orchestrator.is_alive(row.get('pid')):
            continue
        state = junior.read_state(junior.session_path(row.get('session'), '.json')) or {}
        if any(str(state.get(key) or '').lower() == lower
               for key in ('issue', 'pull_request')):
            return f"session {row.get('session')}"
    for other, state in _session_states(junior):
        if other == session or not junior.launcher_running(other):
            continue
        if any(str(state.get(key) or '').lower() == lower for key in ('issue', 'pull_request')):
            return f"session {other}"
    return None


def _repo_owned(ref):
    owner = ref.partition('/')[0].lower()
    return owner in ('nifeos', 'partsfoundry')


def _private_refusal(junior, item):
    """Why private work refuses `item`, or None. Name: provisional, minted 2027-01-01 (UTC) in
    nifeos/agent_workflow#896."""
    repository = item['repository']
    try:
        answer = json.loads(gh_run('api', f'repos/{repository}'))
        if not (isinstance(answer, dict) and isinstance(answer.get('private'), bool)):
            return 'its repository cannot be read'
    except Exception as err:
        return ('it cannot be shown to be public or ordinary work: '
                + ' '.join(str(err).split())[:200])
    if answer['private'] is False:
        return None
    if re.search(r'-ghsa(?:-[0-9a-z]{4}){3}$', repository.rsplit('/', 1)[-1], re.IGNORECASE):
        return 'it is the private fork of a security advisory; the principal starts the report'
    body = item.get('body') or ''
    labels = item.get('labels') or set()
    security = ('security' in labels
                or any(line.strip().startswith('Security: yes') for line in body.splitlines()))
    ordinary = any(line.strip().startswith('Security: no') for line in body.splitlines())
    if security or not ordinary:
        return ('it is private security work, or its class is unstated; '
                'the principal starts the senior of a private report')
    return None


def _issue_refusal_for(junior, issue):
    """Why the launchable test refuses `issue`, or None. Name: provisional, minted 2027-01-01
    (UTC) in nifeos/agent_workflow#896."""
    try:
        junior.refuse_issue_start(issue)
    except Exception as err:
        message = str(err)
        if message.startswith('senior refused: '):
            message = message[len('senior refused: '):]
        return message
    return None


def _missing_step(item, trust_mod, review_lists):
    """`(kind, detail)` of the missing step of a pull request that nobody works on. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    body = item.get('body') or ''
    plan = code = None
    for line in body.splitlines():
        stripped = line.strip().strip('*')
        lowered = stripped.lower()
        if lowered.startswith('plan review:'):
            plan = stripped.split(':', 1)[1].strip()
        elif lowered.startswith('code review:'):
            code = stripped.split(':', 1)[1].strip()
    security = ('security' in (item.get('labels') or set())
                or any(line.strip().startswith('Security: yes')
                       for line in body.splitlines()))

    def answered(value):
        if value is None:
            return False
        lowered = value.lower()
        if 'each finding answered' in lowered:
            return True
        return 'not required' in lowered and not security

    def has_review(kind):
        if kind == 'plan':
            headers = ('# Plan review of', '# Plan re-review of')
        else:
            headers = ('# Review of',)
        for comment in item.get('comments') or []:
            if not _trusted_login(comment.get('author'), trust_mod, review_lists):
                continue
            first = [line.lstrip() for line in (comment.get('body') or '').splitlines()[:3]]
            if any(any(line.startswith(header) for header in headers) for line in first):
                return True
        for review in item.get('reviews') or []:
            if not _trusted_login(review.get('author'), trust_mod, review_lists):
                continue
            if str(review.get('state') or '').upper() == 'DISMISSED':
                continue
            first = [line.lstrip() for line in (review.get('body') or '').splitlines()[:3]]
            if any(any(line.startswith(header) for header in headers) for line in first):
                return True
        return False

    if plan is not None and not answered(plan) and not has_review('plan'):
        return 'plan', 'the plan review is pending'
    final_clean = _clean_final_review(item, trust_mod, review_lists)
    has_final = has_review('final')
    if code is None:
        if not has_final:
            return 'final', 'the pull request has no code review'
    elif not answered(code) and not has_final:
        return 'final', 'the code review is pending'
    if not final_clean:
        if has_final:
            return 'work', 'the final review is not clean on the current head'
        return 'final', 'the final review is not clean on the current head'
    return 'work', 'its final review is clean; the missing step is to mark it ready and arm it'


def _find_pr_worktree(junior, item):
    """A worktree on this host of the branch of pull request `item`, or None. Name: provisional,
    minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    repository = item['repository'].lower()
    branch = item.get('head_ref') or ''
    for _session, state in _session_states(junior):
        if str(state.get('pull_request') or '').lower() != item['ref'].lower():
            continue
        worktree = state.get('worktree')
        if isinstance(worktree, str) and os.path.isdir(worktree):
            return worktree
    for _session, state in _session_states(junior):
        if str(state.get('repository') or '').lower() != repository:
            continue
        worktree = state.get('worktree')
        if not isinstance(worktree, str) or not os.path.isdir(worktree):
            continue
        try:
            listed = subprocess.run(['git', '-C', worktree, 'worktree', 'list', '--porcelain'],
                                    capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        for block in listed.split('\n\n'):
            lines = block.splitlines()
            if not lines or not lines[0].startswith('worktree '):
                continue
            path = lines[0][len('worktree '):]
            if branch and f'branch refs/heads/{branch}' in lines and os.path.isdir(path):
                return path
    return None


def _start_review(junior, session, state, children, pull_request, worktree, kind):
    """Start a review of `pull_request` in this slot and answer its record id; a refusal string
    otherwise. Name: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    try:
        state_word, head, body = gh_read(junior, pull_request)
    except Refusal as err:
        return None, str(err)
    if state_word != 'OPEN':
        return None, f'{pull_request} is {str(state_word).lower()}'
    owner = state.get('owner')
    named = junior.OWNER_LINE.search(body or '')
    name = named[1] if named is not None else 'none'
    if name != owner:
        return None, f'{pull_request} names the owner {name}, not {owner}; take the lane first'
    helpers = helpers_folder(session)
    body_hash = hashlib.sha256((body or '').encode('utf-8')).hexdigest()
    for _number, path, record in matching_records(helpers, kind, pull_request, worktree):
        differs = (record.get('head') != head
                   or (kind == 'plan' and record.get('body') != body_hash))
        if 'exit' not in record:
            return record.get('id'), None
        if differs:
            record['delivered'] = True
            save_record(path, record)
            continue
        return record.get('id'), None
    record_id = next_record_id(helpers)
    owner_name, repository, number = re.fullmatch(junior.PULL_REQUEST_FORM,
                                                  pull_request).groups()
    url = f'https://github.com/{owner_name}/{repository}/pull/{number}'
    brief_path = os.path.abspath(os.path.join(helpers, f'{record_id}.md'))
    write_text(brief_path, f'{kind} {url}\n', 0o600)
    record = {'id': record_id, 'kind': kind, 'pull_request': pull_request,
              'worktree': worktree, 'head': head, 'body': body_hash,
              'delivered': False, 'started': junior.utc_now()}
    record_path = os.path.join(helpers, f'{record_id}.json')
    parent = session_agent(junior, session, state)
    if parent is None:
        return None, 'the session has no agent for the reviewer parent'
    out_path = os.path.join(helpers, f'{record_id}.out')
    err_path = os.path.join(helpers, f'{record_id}.err')
    command = [sys.executable, REVIEW_WAIT, 'run', pull_request, '--', 'start', worktree,
               brief_path, '--agent', 'pull-request-reviewer', '--parent', parent,
               '--slot', session, '--line', '--timeout', str(REVIEW_TIMEOUT)]
    try:
        out_fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except OSError as err:
        return None, f'the review could not start: {err}'
    try:
        err_fd = os.open(err_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except OSError as err:
        os.close(out_fd)
        return None, f'the review could not start: {err}'
    try:
        save_record(record_path, record)
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out_fd,
                                 stderr=err_fd, start_new_session=True)
    except OSError as err:
        record['delivered'] = True
        record['exit'] = 1
        save_record(record_path, record)
        return None, f'the review could not start: {err}'
    finally:
        os.close(out_fd)
        os.close(err_fd)
    children[child.pid] = (child, record_path)
    return record_id, None


def _follow_chain(junior, own_ref, first_target, deps, trust_mod, trust_lists, wait_lists):
    """`(path, end_ref, end_item, status)` of the wait chain from `own_ref` down to its end.
    Name: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    path = [own_ref.lower()]
    seen = {own_ref.lower()}
    current = first_target.lower()
    links = 0
    nodes = {}
    while True:
        if current in seen:
            path.append(current)
            return path, current, nodes.get(current), 'circle'
        seen.add(current)
        links += 1
        if links > 3:
            path.append(current)
            return path, current, None, 'too_long'
        path.append(current)
        item = read_gh_item(junior, current)
        nodes[current] = item
        if item.get('state') != 'OPEN':
            return path, current, item, 'end'
        if hold_reasons(item, trust_mod, trust_lists, wait_lists):
            return path, current, item, 'end'
        if item['kind'] == 'issue' and item.get('assignees'):
            return path, current, item, 'end'
        if item['kind'] == 'pull_request':
            owner = _owner_of_body(item.get('body'))
            if owner != 'none' and not owner_ended(junior, owner):
                return path, current, item, 'end'
        waits = sorted(item_wait_refs(item, deps, trust_mod, trust_lists, wait_lists))
        if not waits:
            return path, current, item, 'end'
        current = waits[0]


def _active_owner_refusal(junior, own_ref, end_ref, holder, owner=None):
    """Post what `own_ref` needs on `end_ref` and return the refusal message. Name: provisional,
    minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    repository, _, number = end_ref.rpartition('#')
    text = f'{own_ref} waits on this item; its owner needs it carried to its merge.'
    with contextlib.suppress(Refusal):
        gh_call(['issue', 'comment', number, '-R', repository, '--body', text], end_ref,
                writing=True)
    if owner:
        return f'work on {end_ref} has an active owner {owner}; said what {own_ref} needs there'
    return f'work on {end_ref} has an active owner ({holder}); said what {own_ref} needs there'


@contextlib.contextmanager
def _item_lock(state_path, item):
    """The host lock for one item. Name: provisional, minted 2027-01-01 (UTC) in
    nifeos/agent_workflow#896."""
    directory = os.path.dirname(os.path.abspath(state_path))
    os.makedirs(directory, mode=0o700, exist_ok=True)
    safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', item.lower())
    path = os.path.join(directory, f'help.{safe}.lock')
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def release_taken(junior, orchestrator, state_path, session, record):
    """Give a held item back: set its owner line to `none` when it is a pull request and remove
    its taken record. Returns None or why it could not. Name: provisional, minted 2027-01-01
    (UTC) in nifeos/agent_workflow#896."""
    item = record.get('item')
    if record.get('kind') == 'pull_request':
        try:
            _state, _head, body = gh_read(junior, item)
            current = _owner_of_body(body)
            if current == record.get('owner'):
                set_pr_owner_line(junior, session, item, body, current, 'none')
        except Refusal as err:
            return str(err)
    orchestrator.remove_taken(state_path, item, session)
    return None


def release_all(junior, session):
    """Give back every item that `session` holds when its server stops. Name: provisional, minted
    2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    orchestrator = junior.load_orchestrator()
    state_path = orchestrator.default_state_path()
    snapshot = orchestrator.snapshot(state_path)
    for held in orchestrator.taken(snapshot):
        if held.get('session') == session:
            release_taken(junior, orchestrator, state_path, session, held)


def handle_help_call(conn, session, junior, state, request, children):
    """The `help` call: help the item that the issue of this slot waits for, by the rules of
    nifeos/agent_workflow#896. Name: provisional, minted 2027-01-01 (UTC)."""
    def refuse(message):
        answer_client(conn, {'refused': message})

    item = request.get('item')
    worktree = request.get('worktree')
    release = bool(request.get('release'))
    if not isinstance(item, str) or not re.fullmatch(junior.PULL_REQUEST_FORM, item):
        refuse('bad item')
        return
    if not isinstance(worktree, str) or not os.path.isdir(worktree):
        refuse(f'{worktree} is not a folder')
        return
    try:
        orchestrator = junior.load_orchestrator()
        policy = orchestrator.load_policy(announce=False)
        state_path = orchestrator.default_state_path()
    except Exception as err:
        refuse(f'cannot read the orchestrator state: {err}')
        return
    try:
        snapshot = orchestrator.snapshot(state_path)
        helpers = orchestrator.helpers(snapshot)
    except Exception as err:
        refuse(f'cannot read the orchestrator state: {err}')
        return
    if release:
        record = next((held for held in orchestrator.taken(snapshot)
                       if str(held.get('item') or '').lower() == item.lower()
                       and held.get('session') == session), None)
        if record is None:
            refuse(f'this slot holds no {item}')
            return
        error = release_taken(junior, orchestrator, state_path, session, record)
        if error is not None:
            refuse(error)
            return
        answer_client(conn, {'done': f'released {item}'})
        return
    if not policy.get('help_waits', False):
        refuse('the host policy does not turn helping waits on (help_waits)')
        return
    own_ref = state.get('issue') or state.get('pull_request')
    if not isinstance(own_ref, str) or not re.fullmatch(junior.PULL_REQUEST_FORM, own_ref):
        refuse('this slot serves no issue or pull request')
        return
    if own_ref.lower() == item.lower():
        refuse('an item does not wait on itself')
        return
    try:
        settings = junior.load_repo_script('config').load()
        trust_mod = junior.load_repo_script('trust')
        deps = junior.load_repo_script('deps')
        trust_lists = trust_mod.load_trust(settings, run=gh_run)
        wait_lists = trust_mod.wait_trust(trust_lists)
        review_lists = dataclasses.replace(
            trust_lists, bots=frozenset(login.lower()
                                        for login in settings['trust']['review_bots']))
    except Exception as err:
        refuse(f'cannot read trust: {err}')
        return
    try:
        own_item = read_gh_item(junior, own_ref)
        target_item = read_gh_item(junior, item)
    except Refusal as err:
        refuse(str(err))
        return
    if item.lower() not in item_wait_refs(own_item, deps, trust_mod, trust_lists, wait_lists):
        refuse(f'{own_ref} does not wait on {item} in a trusted line or a native dependency')
        return
    own_holds = hold_reasons(own_item, trust_mod, trust_lists, wait_lists)
    if own_holds:
        refuse(f'the wait on {item} stays: {own_ref} carries {"; ".join(own_holds)}')
        return
    own_pr = None
    if isinstance(state.get('pull_request'), str):
        try:
            own_pr = read_gh_item(junior, state['pull_request'])
        except Refusal:
            own_pr = None
    elif own_item['kind'] == 'pull_request':
        own_pr = own_item
    if own_pr is not None:
        own_pr_holds = hold_reasons(own_pr, trust_mod, trust_lists, wait_lists)
        if own_pr_holds:
            refuse(f'the wait on {item} stays: {own_pr["ref"]} carries '
                   f'{"; ".join(own_pr_holds)}')
            return
    verdict, reason = wait_right(own_item, own_pr, target_item, own_ref, item, trust_mod,
                                 review_lists)
    if verdict == 'off':
        try:
            remove_wait_from_item(junior, session, own_ref, own_item, item, reason, deps,
                                  trust_mod, trust_lists, target_kind=target_item['kind'],
                                  wait_lists=wait_lists)
        except Refusal as err:
            refuse(str(err))
            return
        answer_client(conn, {'done': f'wait on {item} taken off: {reason}; nothing taken over'})
        return
    try:
        path, end_ref, end_item, status = _follow_chain(junior, own_ref, item, deps, trust_mod,
                                                         trust_lists, wait_lists)
    except Refusal as err:
        refuse(str(err))
        return
    if status == 'circle':
        refuse(f'the wait chain is a circle: {" -> ".join(path)}')
        return
    if status == 'too_long':
        for held in orchestrator.taken(snapshot):
            if held.get('session') == session:
                refuse(f"this slot already holds {held.get('item')}; work on one taken item at a "
                       'time')
                return
        chain_text = ' -> '.join(path)
        repository, _, number = own_ref.rpartition('#')
        try:
            gh_call(['issue', 'comment', number, '-R', repository, '--body',
                     f'Wait chain of more than three links: {chain_text}; the slot is released.'],
                    own_ref, writing=True)
        except Refusal as err:
            refuse(str(err))
            return
        launcher = state.get('launcher_pid')
        if (not isinstance(launcher, int) or isinstance(launcher, bool)
                or not junior.launcher_running(session)):
            refuse(f'cannot tell which process runs session {session}; nothing signalled')
            return
        wait = {'kind': 'issue', 'target': item, 'date': None}
        record = {'issue': own_ref, 'owner': state.get('owner'), 'session': session,
                  'worktree': os.path.realpath(worktree),
                  'pull_request': state.get('pull_request'), 'wait': wait,
                  'since': orchestrator.utc_now()}
        try:
            orchestrator.add_waiting(state_path, record)
        except Exception as err:
            refuse(f'could not record the wait: {err}')
            return
        try:
            stopping = junior.load_beside('orchestrator_stop', junior.ORCHESTRATOR_STOP_PATH)
            stopping.kill_process(launcher, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except Exception as err:
            refuse(f'cannot signal session {session}: {err}')
            return
        answer_client(conn, {'done': f'wait chain {chain_text} is longer than three links; the '
                                     'slot is released'})
        return
    if end_item is None:
        refuse(f'the wait chain ends at {end_ref}, which could not be read')
        return
    folder = helpers_folder(session)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    for name in names:
        if not name.endswith('.json'):
            continue
        old_record = load_record(os.path.join(folder, name))
        if (isinstance(old_record, dict) and old_record.get('kind') in ('plan', 'final')
                and str(old_record.get('pull_request') or '').lower() == end_ref.lower()
                and 'exit' not in old_record):
            answer_client(conn, {'id': old_record.get('id'),
                                 'review_kind': old_record.get('kind'),
                                 'pull_request': end_ref,
                                 'worktree': old_record.get('worktree')})
            return
    if (any(row.get('slot') == session and orchestrator.is_alive(row.get('pid'))
            for row in helpers)
            or any(child.poll() is None for child, _path in children.values())
            or juniors_pending(junior, session)):
        refuse('a helper of this slot runs; read its result first')
        return
    for held in orchestrator.taken(snapshot):
        if (held.get('session') == session
                and str(held.get('item') or '').lower() != end_ref.lower()):
            refuse(f"this slot already holds {held.get('item')}; work on one taken item at a "
                   'time')
            return
    own_owner = state.get('owner')
    try:
        with _item_lock(state_path, end_ref):
            try:
                fresh = read_gh_item(junior, end_ref)
                snapshot = orchestrator.snapshot(state_path)
            except (Refusal, orchestrator.Error) as err:
                refuse(str(err))
                return
            if not _repo_owned(end_ref):
                refuse(f'the repository of {end_ref} is not nifeos or partsfoundry')
                return
            if not _trusted_login(fresh.get('author'), trust_mod, trust_lists, wait_lists):
                refuse(f'the author of {end_ref} is not trusted')
                return
            if fresh['kind'] == 'pull_request':
                if fresh.get('is_fork'):
                    refuse(f'{end_ref} is from a fork; it is never taken')
                    return
                if str(fresh.get('author') or '').lower() == 'dependabot[bot]':
                    refuse(f'{end_ref} is by Dependabot; it is never taken')
                    return
            holds = hold_reasons(fresh, trust_mod, trust_lists, wait_lists)
            if holds:
                refuse(f'{end_ref} carries a hold: {"; ".join(holds)}')
                return
            if fresh['state'] != 'OPEN':
                refuse(f'{end_ref} is {fresh["state"].lower()}')
                return
            if fresh['kind'] == 'issue':
                if fresh.get('assignees'):
                    refuse(_active_owner_refusal(junior, own_ref, end_ref, 'the assignee'))
                    return
                holder = local_holder(junior, orchestrator, snapshot, end_ref, session)
                if holder is not None:
                    refuse(_active_owner_refusal(junior, own_ref, end_ref, holder))
                    return
                reason = _private_refusal(junior, fresh)
                if reason is not None:
                    refuse(f'the issue {end_ref} cannot start: {reason}')
                    return
                reason = _issue_refusal_for(junior, end_ref)
                if reason is not None:
                    refuse(f'the issue {end_ref} cannot start: {reason}')
                    return
                try:
                    fleet = _fleet_module(junior)
                    fleet_claim = junior.load_beside('fleet_claim', junior.FLEET_CLAIM_PATH)
                    allowed, holder_fleet = fleet_claim.claim_issue(
                        gh_run, end_ref, fleet.local_fleet(), trust_lists,
                        datetime.datetime.now(datetime.timezone.utc))
                except Exception as err:
                    refuse(f'the issue {end_ref} could not be claimed: {err}')
                    return
                if not allowed:
                    refuse(f'the issue {end_ref} is claimed by {holder_fleet}')
                    return
                try:
                    orchestrator.add_taken(state_path, {
                        'item': end_ref, 'session': session, 'owner': own_owner, 'kind': 'issue',
                        'since': orchestrator.utc_now()})
                except Exception as err:
                    refuse(f'could not record {end_ref}: {err}')
                    return
                answer_client(conn, {'done': f'took {end_ref}; open its pull request'})
                return
            reason = _private_refusal(junior, fresh)
            if reason is not None:
                refuse(f'{end_ref} cannot be taken: {reason}')
                return
            owner = _owner_of_body(fresh.get('body'))
            if owner != 'none' and owner != own_owner:
                if not owner_ended(junior, owner):
                    refuse(_active_owner_refusal(junior, own_ref, end_ref, owner, owner=owner))
                    return
            holder = local_holder(junior, orchestrator, snapshot, end_ref, session)
            if holder is not None:
                refuse(_active_owner_refusal(junior, own_ref, end_ref, holder))
                return
            try:
                set_pr_owner_line(junior, session, end_ref, fresh.get('body') or '', owner,
                                  own_owner)
                state_word, _head, body = gh_read(junior, end_ref)
            except Refusal as err:
                refuse(str(err))
                return
            named = junior.OWNER_LINE.search(body or '')
            now_owner = named[1] if named is not None else 'none'
            if now_owner != own_owner:
                refuse(f'lost {end_ref} to {now_owner}; nothing taken')
                return
            kind, detail = _missing_step(fresh, trust_mod, review_lists)
            try:
                orchestrator.add_taken(state_path, {
                    'item': end_ref, 'session': session, 'owner': own_owner,
                    'kind': 'pull_request', 'since': orchestrator.utc_now()})
            except Exception as err:
                release_taken(junior, orchestrator, state_path, session,
                              {'item': end_ref, 'owner': own_owner, 'kind': 'pull_request'})
                refuse(f'could not record {end_ref}: {err}')
                return
            if kind in ('plan', 'final'):
                target_tree = _find_pr_worktree(junior, fresh)
                if target_tree is None:
                    release_taken(junior, orchestrator, state_path, session,
                                  {'item': end_ref, 'owner': own_owner,
                                   'kind': 'pull_request'})
                    refuse(f'no worktree of {end_ref} on this host for its review')
                    return
                record_id, error = _start_review(junior, session, state, children, end_ref,
                                                 target_tree, kind)
                if error is not None:
                    release_taken(junior, orchestrator, state_path, session,
                                  {'item': end_ref, 'owner': own_owner,
                                   'kind': 'pull_request'})
                    refuse(error)
                    return
                answer_client(conn, {'id': record_id, 'review_kind': kind,
                                     'pull_request': end_ref, 'worktree': target_tree,
                                     'done': f'took {end_ref} and started its {kind} review'})
                return
            answer_client(conn, {'done': f'took {end_ref}; the missing step is {kind}: {detail}'})
            return
    except OSError as err:
        refuse(f'the lock for {end_ref} could not be taken: {err}')
        return
