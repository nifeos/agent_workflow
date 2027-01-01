# The self-test of script/opencode_junior, in parts.
#
#     script/opencode_junior --selftest        every part at the same time
#     script/opencode_junior --selftest PART   one part alone, such as `hand-off`
#
# The launcher runs this file in its own names (`run_selftest`), so a case can replace a function
# of the launcher in `globals()`, and `__file__` is the launcher. That is why this file imports
# nothing, is not executable, and has no docstring, which would replace the launcher's.
#
# `SELFTEST_PARTS` lists the parts. `script/fixtures/opencode_junior/cases/<part>.txt` lists the
# cases that a part must run, one label on a line, and the part fails when one of them did not run.
# A new case need not be on a list. Only a change that removes a case on purpose takes it off.

# `drop_no_limit_line` is provisional, minted 2026-12-29 (UTC) by lane/629-run-memory-limit.
def drop_no_limit_line(err):
    """`err` without each line that says the run has no memory limit, which a host without a
    systemd user manager that can limit memory prints."""
    prefix = 'opencode_junior: this run has no memory limit: '
    return ''.join(line for line in err.splitlines(keepends=True)
                   if not line.startswith(prefix))


def gh_stand_in(tmp):
    """A directory with a stand-in `gh` for the self-test parts that write only a repository read,
    a DeepSeek review or the proof of an issue start: `api repos/<owner>/<repo>` answers
    `{"private": false}`, `api --paginate` answers `member`, a GraphQL query answers an open pull
    request by a trusted author that states `Security: no`, and the reads of the proof for
    `o/r#7` answer an open issue labelled `triaged` whose author and ready-label labeller are
    trusted, with no sub-issue, no blocker and a `labeled` timeline event (`proof.json` beside the
    stand-in changes those answers). Returns the directory, to put first on PATH."""
    bindir = os.path.join(tmp, 'gh-bin')
    os.makedirs(bindir, exist_ok=True)
    path = os.path.join(bindir, 'gh')
    script = '''#!/usr/bin/env python3
import datetime, json, os, re, sys
args = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
try:
    with open(os.path.join(here, 'proof.json')) as f:
        proof = json.load(f)
except (OSError, ValueError):
    proof = {}
labels = proof.get('labels', ['triaged'])
author = proof.get('author', 'member')
status = proof.get('status')
sub_issues = proof.get('sub_issues', [])
assignees = proof.get('assignees', [])
body = proof.get('body', '')
events = proof.get('events', [{'event': 'labeled',
                               'created_at': '2026-11-30T10:00:00Z',
                               'label': 'triaged',
                               'actor': {'login': 'member', 'type': 'User'},
                               'app': False}])
query = next((arg[len('query='):] for arg in args if arg.startswith('query=')), '')

def status_calls_path():
    return os.path.join(here, 'status-calls.json')

def load_status_calls():
    try:
        with open(status_calls_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []

def save_status_calls(calls):
    with open(status_calls_path(), 'w') as f:
        json.dump(calls, f)

def arg_params():
    params = {}
    index = 0
    while index < len(args):
        if args[index] in ('-f', '-F') and index + 1 < len(args):
            key, _, value = args[index + 1].partition('=')
            params[key] = value
            index += 2
        else:
            index += 1
    return params

def write_state():
    target = proof.get('write_state')
    if not isinstance(target, dict):
        return
    os.makedirs(os.path.dirname(target['path']), exist_ok=True)
    with open(target['path'], 'w') as f:
        json.dump(target['state'], f)

def claims_path():
    return os.path.join(here, 'claims.json')

def load_claims():
    try:
        with open(claims_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

def save_claims(claims):
    with open(claims_path(), 'w') as f:
        json.dump(claims, f)

def next_comment_id(claims):
    ids = [c.get('id') for value in claims.values() for c in value
           if isinstance(c, dict) and type(c.get('id')) is int]
    return max(ids + [0]) + 1

def now_stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

if args[:2] == ['api', 'graphql']:
    if 'fragment refusals on Issue' in query:
        repository = {f'i{n}': {'blockedBy': {'nodes': []},
                                'closedByPullRequestsReferences': {'nodes': []},
                                'timelineItems': {'nodes': []}}
                      for n in range(1, 30) if f'i{n}:issue' in query}
        print(json.dumps({'data': {'repository': repository}}))
    elif 'issues(first: 100' in query:
        write_state()
        node = {'number': 7, 'title': 't',
                'labels': {'nodes': [{'name': name} for name in labels]},
                'assignees': {'nodes': [{'login': login} for login in assignees]},
                'createdAt': '2026-11-30T10:00:00Z',
                'updatedAt': '2026-11-30T10:00:00Z',
                'status': {'name': status},
                'subIssues': {'totalCount': len(sub_issues),
                              'nodes': [{'state': state} for state in sub_issues]},
                'body': body, 'comments': {'nodes': []},
                'closedByPullRequestsReferences': {'nodes': []},
                'timelineItems': {'nodes': []},
                'issueFieldValues': {'nodes': []},
                'author': {'__typename': 'User', 'login': author}}
        nodes = [node] if proof.get('listed', True) else []
        print(json.dumps([{'data': {'repository': {'issues': {'nodes': nodes}}}}]))
    elif 'issue(number:$number)' in query and 'closedByPullRequestsReferences' in query:
        print(json.dumps({'data': {'repository': {'issue': {
            'blockedBy': {'nodes': []},
            'closedByPullRequestsReferences': {'nodes': []},
            'timelineItems': {'nodes': []}}}}}))
    elif 'planningStatuses' in query:
        params = arg_params()
        ref = '%s/%s#%s' % (params.get('owner', ''), params.get('name', ''),
                            params.get('number', ''))
        calls = load_status_calls()
        calls.append({'kind': 'ISSUE_QUERY', 'ref': ref, 'issue': 'I7'})
        save_status_calls(calls)
        print(json.dumps({'data': {'repository': {
            'planningStatuses': {'nodes': [
                {'id': 'S_BACKLOG', 'name': 'Backlog'},
                {'id': 'S_TODO', 'name': 'Todo'},
                {'id': 'S_PROGRESS', 'name': 'In progress'},
                {'id': 'S_REVIEW', 'name': 'In review'}]},
            'issue': {
                'id': 'I7', 'state': 'OPEN', 'title': 't',
                'status': {'id': 'S_BACKLOG', 'name': 'Backlog'},
                'viewerCanSetStatus': True,
                'labels': {'nodes': []}}}}}))
    elif 'setIssueStatus' in query:
        params = arg_params()
        issue = params.get('issue')
        status = params.get('status')
        calls = load_status_calls()
        ref = next((entry.get('ref') for entry in calls
                    if entry.get('kind') == 'ISSUE_QUERY'
                    and entry.get('issue') == issue), None)
        calls.append({'kind': 'SET_MUTATION', 'ref': ref, 'issue': issue,
                      'status': status})
        save_status_calls(calls)
        print(json.dumps({'data': {'setIssueStatus': {'issue': {'id': issue}}}}))
    else:
        print(json.dumps({'data': {'repository': {'pullRequest': {
            'state': 'OPEN', 'isDraft': True, 'isCrossRepository': False,
            'body': 'Security: no\\n', 'lastEditedAt': None,
            'createdAt': '2026-01-01T00:00:00Z',
            'author': {'__typename': 'User', 'login': 'member'},
            'labels': {'totalCount': 0, 'nodes': []},
            'files': {'totalCount': 0, 'nodes': []},
            'closingIssuesReferences': {'totalCount': 0, 'nodes': []},
            'comments': {'nodes': []}, 'reviews': {'nodes': []},
            'headRefOid': '0' * 40, 'changedFiles': 0}}}}))
    sys.exit(0)
if (len(args) == 4 and args[:3] == ['api', '--paginate', '--slurp']
        and args[3].startswith('repos/')):
    match = re.match(r'^repos/([^/]+/[^/]+)/issues/([0-9]+)/comments[?]per_page=100$', args[3])
    if match:
        if os.path.exists(os.path.join(here, 'gh-fails')):
            print('gh: no', file=sys.stderr)
            sys.exit(1)
        key = match.group(1) + '#' + match.group(2)
        print(json.dumps([load_claims().get(key, [])]))
        sys.exit(0)
if (len(args) == 6 and args[:3] == ['api', '-X', 'POST']
        and args[3].startswith('repos/') and args[4] == '-f'
        and args[5].startswith('body=')):
    match = re.match(r'^repos/([^/]+/[^/]+)/issues/([0-9]+)/comments$', args[3])
    if match:
        if os.path.exists(os.path.join(here, 'gh-fails')):
            print('gh: no', file=sys.stderr)
            sys.exit(1)
        claims = load_claims()
        key = match.group(1) + '#' + match.group(2)
        comment = {'id': next_comment_id(claims), 'body': args[5][len('body='):],
                   'created_at': now_stamp(),
                   'user': {'login': 'member', 'type': 'User'}}
        claims.setdefault(key, []).append(comment)
        save_claims(claims)
        print(json.dumps(comment))
        sys.exit(0)
if (len(args) == 4 and args[:3] == ['api', '-X', 'DELETE']
        and args[3].startswith('repos/')):
    match = re.match(r'^repos/([^/]+/[^/]+)/issues/comments/([0-9]+)$', args[3])
    if match:
        if os.path.exists(os.path.join(here, 'gh-fails')):
            print('gh: no', file=sys.stderr)
            sys.exit(1)
        claims = load_claims()
        repository, cid = match.group(1), int(match.group(2))
        for key in list(claims):
            if key.startswith(repository + '#'):
                claims[key] = [c for c in claims[key] if c.get('id') != cid]
        save_claims(claims)
        print('{}')
        sys.exit(0)
if args[:2] == ['api', '--paginate']:
    print('member')
    sys.exit(0)
if len(args) >= 2 and args[0] == 'api' and '/timeline?' in args[1]:
    print('\\n'.join([str(len(events)), *[json.dumps(event) for event in events]]))
    sys.exit(0)
if len(args) >= 3 and args[0] == 'api' and args[1] == 'repos/o/r/issues/7':
    print(json.dumps({'number': 7, 'author': author, 'author_type': 'User',
                      'labels': labels, 'pull_request': False}))
    sys.exit(0)
if len(args) == 2 and args[0] == 'api' and len(args[1].split('/')) == 3 \\
        and args[1].startswith('repos/'):
    print(json.dumps({'private': False}))
    sys.exit(0)
if args[:2] in (['issue', 'list'], ['pr', 'list']):
    print('[]')
    sys.exit(0)
sys.exit(1)
'''
    with open(path, 'w') as f:
        f.write(script)
    os.chmod(path, 0o755)
    return bindir


def selftest_tree(expect):
    """Runs this script against fake_opencode: a timeout, a SIGTERM and an orphaned job must leave
    nothing alive (the orphan only on Linux)."""
    fake = STAND_IN
    with tempfile.TemporaryDirectory() as tmp:
        brief = os.path.join(tmp, 'brief.md')
        with open(brief, 'w') as f:
            f.write('plan-review of o/r#9: do the thing')
        previous = os.environ.get('FAKE_OPENCODE_EXPORT')
        os.environ['FAKE_OPENCODE_EXPORT'] = '1'
        try:
            info = export_session(fake, 'ses_e', tmp)
        finally:
            if previous is None:
                del os.environ['FAKE_OPENCODE_EXPORT']
            else:
                os.environ['FAKE_OPENCODE_EXPORT'] = previous
        got = None
        if isinstance(info, dict):
            got = (info.get('cost'), info.get('tokens', {}).get('cache', {}).get('write'))
        expect('export through a file', got, ('0.25', 5))
        env = dict(os.environ, OPENCODE_BIN=fake, XDG_CACHE_HOME=tmp, XDG_STATE_HOME=tmp,
                   AGENT_WORKFLOW_ORCHESTRATOR=os.environ['AGENT_WORKFLOW_ORCHESTRATOR'])
        command = [os.path.abspath(__file__), 'start', tmp, brief, '--parent', 'none']
        sessions = os.path.join(tmp, 'agent_workflow', 'opencode', 'sessions')
        os.makedirs(sessions, exist_ok=True)

        def lock_held(path):
            """True while another process holds the lock at `path`."""
            fd = os.open(path, os.O_RDWR)
            try:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return True
                fcntl.flock(fd, fcntl.LOCK_UN)
                return False
            finally:
                os.close(fd)

        def held_locks():
            return [name for name in sorted(os.listdir(sessions))
                    if name.endswith('.lock') and lock_held(os.path.join(sessions, name))]

        pids, launchers = [], []
        try:
            env['FAKE_OPENCODE_PID_FILE'] = os.path.join(tmp, 'timeout.pid')
            r = subprocess.run(command + ['--timeout', '2'], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=60)
            expect('timeout exit', r.returncode, 1)
            expect('timeout line', 'exit timeout' in r.stdout.split('\n'), True)
            with open(env['FAKE_OPENCODE_PID_FILE']) as f:
                pids.append(int(f.read()))
            expect('timeout kills the grandchild', gone(pids[-1]), True)

            env['FAKE_OPENCODE_PID_FILE'] = os.path.join(tmp, 'signal.pid')
            launcher = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            launchers.append(launcher)
            for _ in range(200):
                if os.path.exists(env['FAKE_OPENCODE_PID_FILE']):
                    with open(env['FAKE_OPENCODE_PID_FILE']) as f:
                        if f.read():
                            break
                time.sleep(0.05)
            with open(env['FAKE_OPENCODE_PID_FILE']) as f:
                pids.append(int(f.read() or 0))
            expect('foreground start holds its lock', len(held_locks()), 1)
            launcher.send_signal(signal.SIGTERM)
            out, _ = launcher.communicate(timeout=30)
            expect('SIGTERM exit', launcher.returncode, 143)
            expect('SIGTERM line', 'exit signal SIGTERM' in out.split('\n'), True)
            expect('SIGTERM kills the grandchild', gone(pids[-1]), True)
            expect('foreground start lets its lock go', held_locks(), [])

            env['FAKE_OPENCODE_PID_FILE'] = os.path.join(tmp, 'orphan.pid')
            env['FAKE_OPENCODE_ORPHAN'] = '1'
            r = subprocess.run(command + ['--timeout', '2'], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=60)
            expect('orphan timeout exit', r.returncode, 1)
            with open(env['FAKE_OPENCODE_PID_FILE']) as f:
                pids.append(int(f.read()))
            expect('timeout kills the orphan', gone(pids[-1]), True)

            one = 'ses_' + '0' * 25 + '1'
            ids = load_agent_id()
            ids.mint(ids.default_ledger(), None, 'opencode', handle=one, model=FLASH,
                     agent_type=AGENT)
            fd = os.open(os.path.join(sessions, one + '.lock'), os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                r = subprocess.run([os.path.abspath(__file__), 'start', tmp, brief,
                                    '--session', one, '--timeout', '2'], env=env,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   timeout=60)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
            expect('a held lock refuses a foreground start',
                   (r.returncode, 'opencode_junior: the session lock is held' in r.stderr),
                   (1, True))

            two = 'ses_' + '0' * 25 + '2'
            fd = os.open(os.path.join(sessions, two + '.lock'), os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                r = subprocess.run([os.path.abspath(__file__), 'continue', tmp, two, brief,
                                    '--timeout', '2'],
                                   env=dict(env, FAKE_OPENCODE_EXPORT='1'),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   timeout=60)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
            expect('a held lock refuses a foreground continue',
                   (r.returncode, 'opencode_junior: the session lock is held' in r.stderr),
                   (1, True))

            r = subprocess.run([os.path.abspath(__file__), 'continue', tmp, '../escaped', brief,
                                '--timeout', '2'],
                               env=dict(env, FAKE_OPENCODE_EXPORT='1'),
                               stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               timeout=60)
            expect('a bad session refuses a foreground continue',
                   (r.returncode, 'opencode_junior: bad session' in r.stderr,
                    os.path.exists(os.path.join(tmp, 'agent_workflow', 'opencode',
                                                'escaped.lock'))),
                   (1, True, False))

            opencode_id = 'ses_4f3a2b1c0d9eAbCdEfGhIjKlMn'
            fd = os.open(os.path.join(sessions, opencode_id + '.lock'), os.O_RDWR | os.O_CREAT,
                         0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                r = subprocess.run([os.path.abspath(__file__), 'continue', tmp, opencode_id,
                                    brief, '--timeout', '2'],
                                   env=dict(env, FAKE_OPENCODE_EXPORT='1'),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   timeout=60)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
            expect('a held lock refuses a foreground continue of an opencode id',
                   (r.returncode, 'opencode_junior: the session lock is held' in r.stderr),
                   (1, True))
        finally:
            for launcher in launchers:
                if launcher.poll() is None:
                    launcher.kill()
                    launcher.communicate()
            for pid in pids:
                if pid > 1 and alive(pid):
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.kill(pid, signal.SIGKILL)


def selftest_scratch(expect):
    """The scratch folder of each run, the refusal of a worktree in one, and the scratch line of
    `status`: the acceptance case, a shepherd, a kept junior, SIGTERM, a Claude reviewer, the
    refusals, the root others may write in, `status` and the note. No model, no network."""
    script = os.path.abspath(__file__)
    q = shlex.quote
    kept_seconds = 24 * 60 * 60
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'XDG_CONFIG_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'OPENCODE_DB', 'TMPDIR', 'OPENCODE_BIN', 'CLAUDE_BIN',
             'INSTALLATION_TOKEN_CONFIG')
    previous = {name: os.environ.get(name) for name in names}
    processes, pids = [], []
    try:
        with tempfile.TemporaryDirectory() as raw:
            tmp = os.path.realpath(raw)
            cache = os.path.join(tmp, 'cache')
            trap = os.path.join(tmp, 'caller-tmp')
            os.makedirs(trap)
            state_dir = os.path.join(tmp, 'state')
            config_dir = os.path.join(tmp, 'config')
            policy = os.path.join(tmp, 'policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n\n'
                        'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')
            ledger = os.path.join(tmp, 'agents.jsonl')
            os.environ.update(
                XDG_CACHE_HOME=cache, XDG_STATE_HOME=state_dir, XDG_CONFIG_HOME=config_dir,
                AGENT_WORKFLOW_ORCHESTRATOR=policy, AGENT_WORKFLOW_LEDGER=ledger,
                OPENCODE_DB=os.path.join(tmp, 'opencode.db'), TMPDIR=trap,
                OPENCODE_BIN=STAND_IN,
                INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'))
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith(('FAKE_OPENCODE_', 'FAKE_CLAUDE_', 'GIT_'))
                   and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                   'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG',
                                   'OPENCODE_CONFIG_CONTENT', 'OPENROUTER_API_KEY',
                                   'CLAUDECODE', 'OPENCODE')}
            env.update(HOME=tmp, TMPDIR=trap, GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                       XDG_CACHE_HOME=cache, XDG_STATE_HOME=state_dir,
                       XDG_CONFIG_HOME=config_dir, AGENT_WORKFLOW_ORCHESTRATOR=policy,
                       AGENT_WORKFLOW_LEDGER=ledger, OPENCODE_BIN=STAND_IN,
                       OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'))
            top = os.path.join(cache, 'tmp', 'runs')
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: do the thing')
            message = os.path.join(tmp, 'message.md')
            with open(message, 'w', encoding='utf-8') as f:
                f.write('go on')
            ids = load_agent_id()

            def mint(session, role=AGENT):
                ids.mint(ledger, None, 'opencode', handle=session, model=FLASH, agent_type=role)

            def run(*args, **extra):
                return subprocess.run([script, *args], env=dict(env, **extra), text=True,
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=120)

            def touch(path):
                with open(path, 'w', encoding='utf-8'):
                    pass

            def wait_for(path, seconds=20):
                deadline = time.monotonic() + seconds
                while not os.path.exists(path) and time.monotonic() < deadline:
                    time.sleep(0.05)
                return os.path.exists(path)

            def read_file(path):
                try:
                    with open(path, encoding='utf-8') as f:
                        return f.read().strip()
                except OSError:
                    return ''

            # 1: the acceptance case.
            first, second = 'ses_' + '1' * 26, 'ses_' + '2' * 26
            mint(first)
            mint(second)
            work1, work2 = os.path.join(tmp, 'work1'), os.path.join(tmp, 'work2')
            os.mkdir(work1)
            os.mkdir(work2)
            info1, info2 = {}, {}

            def accept(session, work, info, tag):
                record = os.path.join(tmp, tag + '.tmpdir')
                pidfile = os.path.join(tmp, tag + '.pid')
                done = os.path.join(tmp, tag + '.done')
                command = (f'printf "%s" "$TMPDIR" > {q(record)}; '
                           f'printf "run" > "$TMPDIR/runfile"; '
                           f'printf "%s" "$PPID" > {q(pidfile)}')
                step = dict(env, FAKE_OPENCODE_RUN=command, FAKE_OPENCODE_RUN_DONE=done,
                            FAKE_OPENCODE_SAY='Outcome: done')
                proc = subprocess.Popen([script, 'start', work, brief, '--session', session,
                                         '--timeout', '60'], env=step, text=True,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE)
                processes.append(proc)
                info.update(proc=proc, record=record, pidfile=pidfile, done=done)
                return proc

            p1 = accept(first, work1, info1, 'accept1')
            p2 = accept(second, work2, info2, 'accept2')
            ready = all(wait_for(info1[k]) and wait_for(info2[k])
                        for k in ('record', 'pidfile'))
            for _ in range(100):
                if read_file(info1['pidfile']) and read_file(info2['pidfile']):
                    break
                time.sleep(0.05)
            both_initial = (os.path.isdir(os.path.join(top, first)),
                            os.path.isdir(os.path.join(top, second)),
                            os.path.exists(os.path.join(top, first, 'runfile')),
                            os.path.exists(os.path.join(top, second, 'runfile')),
                            read_file(info1['record']), read_file(info2['record']))
            p1.kill()
            p1.communicate(timeout=60)
            pid1 = int(read_file(info1['pidfile']) or 0)
            if pid1 > 1:
                pids.append(pid1)
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid1, signal.SIGKILL)
                gone(pid1)
            both_after_kill = (os.path.isdir(os.path.join(top, first)),
                               os.path.isdir(os.path.join(top, second)),
                               read_file(info1['pidfile']) != '')
            drained = run('drain')
            after_drain = (drained.returncode, os.path.exists(os.path.join(top, first)),
                           os.path.isdir(os.path.join(top, second)),
                           read_file(os.path.join(top, second, 'runfile')))
            touch(info2['done'])
            p2.communicate(timeout=60)
            processes.remove(p2)
            live_end = (p2.returncode, read_file(info2['record']),
                        os.path.isdir(os.path.join(top, second)),
                        os.path.lexists(os.path.join(top, second) + '.kept'),
                        sorted(os.listdir(trap)))
            expect('scratch 1 the acceptance case',
                   (ready, both_initial, both_after_kill, after_drain, live_end),
                   (True,
                    (True, True, True, True,
                     os.path.join(top, first), os.path.join(top, second)),
                    (True, True, True),
                    (0, False, True, 'run'),
                    (0, os.path.join(top, second), True, True, [])))

            # 2: a shepherd run.
            shep = 'ses_' + '3' * 26
            mint(shep, 'shepherd')
            work_s = os.path.join(tmp, 'work-shep')
            os.mkdir(work_s)
            record = os.path.join(tmp, 'shep.tmpdir')
            step = dict(env, FAKE_OPENCODE_RUN=f'printf "%s" "$TMPDIR" > {q(record)}',
                        FAKE_OPENCODE_RUN_DONE=brief, FAKE_OPENCODE_SAY='done')
            r = subprocess.run([script, 'start', work_s, brief, '--session', shep,
                                '--timeout', '60'], env=step, text=True,
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            expected_shep = os.path.join(top, shep)
            expect('scratch 2 a shepherd run',
                   (r.returncode, read_file(record), os.path.lexists(expected_shep)),
                   (0, expected_shep, False))

            # 3: a junior's folder stays with its mark.
            jr = 'ses_' + '4' * 26
            mint(jr)
            work_j = os.path.join(tmp, 'work-jr')
            os.mkdir(work_j)
            folder_j = os.path.join(top, jr)
            mark_j = folder_j + '.kept'
            step = dict(env, FAKE_OPENCODE_RUN='printf "kept" > "$TMPDIR/file"',
                        FAKE_OPENCODE_RUN_DONE=brief, FAKE_OPENCODE_SAY='Outcome: done')
            r = subprocess.run([script, 'start', work_j, brief, '--session', jr,
                                '--timeout', '60'], env=step, text=True,
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            stays = (r.returncode, os.path.isdir(folder_j), os.path.lexists(mark_j),
                     read_file(os.path.join(folder_j, 'file')))
            ready_j = os.path.join(tmp, 'continue.ready')
            found_j = os.path.join(tmp, 'continue.found')
            cont_done = os.path.join(tmp, 'continue.done')
            command = (f'if [ -f "$TMPDIR/file" ]; then printf "yes" > {q(found_j)}; '
                       f'else printf "no" > {q(found_j)}; fi; touch {q(ready_j)}')
            step = dict(env, FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_EXPORT_DIRECTORY=work_j,
                        FAKE_OPENCODE_RUN=command, FAKE_OPENCODE_RUN_DONE=cont_done,
                        FAKE_OPENCODE_SAY='Outcome: done')
            # a dead run's folder, which `continue` sweeps before its run starts
            dead_j = os.path.join(top, 'ses_' + '6' * 26)
            os.mkdir(dead_j, 0o700)
            cont = subprocess.Popen([script, 'continue', work_j, jr, message, '--timeout', '60'],
                                    env=step, text=True, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            processes.append(cont)
            ready = wait_for(ready_j)
            marks_during = os.path.lexists(mark_j) or os.path.lexists(dead_j)
            touch(cont_done)
            cont.communicate(timeout=60)
            processes.remove(cont)
            cont_ok = (cont.returncode, read_file(found_j), ready, marks_during,
                       os.path.lexists(mark_j))
            old = time.time() - kept_seconds - 60
            if os.path.lexists(mark_j):
                os.utime(mark_j, (old, old))
            drained = run('drain')
            after = (drained.returncode, os.path.lexists(folder_j), os.path.lexists(mark_j))
            expect("scratch 3 a junior's folder stays with its mark",
                   (stays, cont_ok, after),
                   ((0, True, True, 'kept'),
                    (0, 'yes', True, False, True),
                    (0, False, False)))

            # 4: a junior ended by SIGTERM.
            sig = 'ses_' + '5' * 26
            mint(sig)
            work_t = os.path.join(tmp, 'work-sig')
            os.mkdir(work_t)
            ready_t = os.path.join(tmp, 'sig.ready')
            never = os.path.join(tmp, 'sig.never')
            step = dict(env, FAKE_OPENCODE_RUN=f'touch {q(ready_t)}',
                        FAKE_OPENCODE_RUN_DONE=never, FAKE_OPENCODE_SAY='done')
            proc = subprocess.Popen([script, 'start', work_t, brief, '--session', sig,
                                     '--timeout', '60'], env=step, text=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            processes.append(proc)
            ready = wait_for(ready_t)
            folder_t = os.path.join(top, sig)
            existed = os.path.isdir(folder_t)
            proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=60)
            processes.remove(proc)
            expect('scratch 4 a junior ended by SIGTERM',
                   (ready, existed, proc.returncode, os.path.lexists(folder_t),
                    os.path.lexists(folder_t + '.kept')),
                   (True, True, 143, False, False))

            # 5: a Claude reviewer.
            work_c = os.path.join(tmp, 'work-claude')
            os.mkdir(work_c)
            brief_c = os.path.join(tmp, 'review.md')
            with open(brief_c, 'w', encoding='utf-8') as f:
                f.write('final o/r#1')
            fake_claude = os.path.join(tmp, 'fake_claude')
            with open(fake_claude, 'w', encoding='utf-8') as f:
                f.write('#!/bin/sh\n'
                        'printf "%s\\n" "$@" > "$FAKE_CLAUDE_ARGS"\n'
                        'cat > "$FAKE_CLAUDE_STDIN"\n'
                        'env > "$FAKE_CLAUDE_ENV"\n'
                        'printf "%s" "$FAKE_CLAUDE_OUT"\n'
                        'exit "${FAKE_CLAUDE_CODE:-0}"\n')
            os.chmod(fake_claude, 0o755)
            result = json.dumps({
                'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 12,
                'total_cost_usd': 0.034, 'result': 'Review posted',
                'usage': {'input_tokens': 100, 'output_tokens': 20,
                          'cache_read_input_tokens': 5, 'cache_creation_input_tokens': 7}})
            claude_env_file = os.path.join(tmp, 'claude.env')
            r = subprocess.run(
                [script, 'start', work_c, brief_c, '--agent', 'pull-request-reviewer',
                 '--model', CLAUDE_OPUS, '--parent', 'none', '--line'],
                env=dict(env, CLAUDE_BIN=fake_claude,
                         FAKE_CLAUDE_ARGS=os.path.join(tmp, 'claude.args'),
                         FAKE_CLAUDE_STDIN=os.path.join(tmp, 'claude.stdin'),
                         FAKE_CLAUDE_ENV=claude_env_file, FAKE_CLAUDE_OUT=result),
                text=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            first_line = r.stdout.splitlines()[0] if r.stdout.splitlines() else ''
            parts = first_line.split()
            session_c = parts[1] if len(parts) > 1 else ''
            expected_c = os.path.join(top, session_c)

            def env_value(text, key):
                for line in text.splitlines():
                    if line.startswith(key + '='):
                        return line[len(key) + 1:]
                return None

            text = read_file(claude_env_file)
            expect('scratch 5 a Claude reviewer',
                   (r.returncode, env_value(text, 'TMPDIR'),
                    env_value(text, 'CLAUDE_CODE_TMPDIR'), bool(session_c),
                    os.path.lexists(expected_c) if session_c else None),
                   (0, expected_c, expected_c, True, False))

            # 6: the refusal of a scratch worktree.
            module = load_run_scratch()
            scratch_top = module.root(os.environ)
            clone = os.path.join(scratch_top, 'ses_x', 'clone')
            os.makedirs(clone, exist_ok=True)
            refusal = (f'{clone} is in the scratch folder of a run, which is removed when that '
                       f'run ends; use a clone or a worktree outside {scratch_top}')
            before_rows = len(ids.read_rows(ledger))
            r = run('start', clone, brief, '--parent', 'none', '--timeout', '5',
                    FAKE_OPENCODE_SAY='done')
            after_rows = len(ids.read_rows(ledger))
            start_refusal = (r.returncode, r.stderr.split('\n')[0] if r.stderr else '')
            hand_args = parse(['hand-off', clone, brief, '--session', 'ses_' + 'f' * 26,
                               '--pull-request', 'o/r#1'])[1]
            try:
                run_hand_off(hand_args)
                hand_failure = None
            except Failure as err:
                hand_failure = str(err)
            expect('scratch 6 the refusal of a scratch worktree',
                   (start_refusal, after_rows - before_rows, hand_failure),
                   ((1, f'opencode_junior: {refusal}'), 0, refusal))

            # 7: a scratch root others may write in.
            work7 = os.path.join(tmp, 'work7')
            os.mkdir(work7)
            os.makedirs(top, mode=0o700, exist_ok=True)
            os.chmod(top, 0o777)
            try:
                before_rows = len(ids.read_rows(ledger))
                r = run('start', work7, brief, '--parent', 'none', '--timeout', '5',
                        FAKE_OPENCODE_SAY='done')
                after_rows = len(ids.read_rows(ledger))
                line = r.stderr.split('\n')[0] if r.stderr else ''
                writable_root = (r.returncode, line, after_rows - before_rows)
            finally:
                os.chmod(top, 0o700)
            expect('scratch 7 a scratch root others may write in',
                   writable_root,
                   (1, f'opencode_junior: others may write in the scratch root {top}', 0))

            # 8: status prints the scratch line.
            shutil.rmtree(top, ignore_errors=True)
            module.prepare(top)
            running8, kept8 = 'ses_' + 'a' * 26, 'ses_' + 'b' * 26
            kept_path8 = os.path.join(top, kept8)
            os.mkdir(kept_path8, 0o700)
            touch(kept_path8 + '.kept')
            with module.hold(top, running8):
                r = run('status')
                lines = [line for line in r.stdout.splitlines() if line.startswith('scratch ')]
            scratch_line = lines[0] if len(lines) == 1 else ''
            expect('scratch 8 status prints the scratch line',
                   (r.returncode, len(lines),
                    scratch_line.startswith(f'scratch {top} size='),
                    scratch_line.endswith(' running=1 kept=1 dead=0')),
                   (0, 1, True, True))

            # 9: launcher_notes ends with SCRATCH_NOTE.
            writing = launcher_notes(AGENT, 'h', 'a', 'T')
            reviewer = launcher_notes(REVIEW_ROLE, 'h', 'a', 'T', CLAUDE_OPUS)
            sonnet_reviewer = launcher_notes(REVIEW_ROLE, 'h', 'a', 'T', CLAUDE_SONNET)
            senior = launcher_notes('senior-engineer', 'h', 'a', 'T', CLAUDE_OPUS)
            research = launcher_notes('research-gatherer', 'h', 'a', 'T')
            expect('scratch 9 launcher_notes ends with the scratch note',
                   (writing[-1] == SCRATCH_NOTE, reviewer[-1] == SCRATCH_NOTE,
                    sonnet_reviewer[-1] == SCRATCH_NOTE, senior[-1] == SCRATCH_NOTE,
                    SCRATCH_NOTE in research),
                   (True, True, True, True, False))
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.kill()
                with contextlib.suppress(Exception):
                    proc.communicate(timeout=10)
        for pid in pids:
            if pid > 1 and alive(pid):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGKILL)
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


# Names: selftest_detach_fixtures, selftest_detach_1 to selftest_detach_7 and the parts detach-1
# to detach-7 are provisional, minted 2026-12-30 (UTC) by
# lane/1049-seat-lanes-claude-provider-detach.
@contextlib.contextmanager
def selftest_detach_fixtures():
    """The fixtures of the detach cases: a temporary directory, a brief and a message, the env, and
    helpers that run the launcher against fake_opencode."""
    fake = STAND_IN
    script = os.path.abspath(__file__)
    S = 'ses_' + 'b' * 26
    T = 'ses_' + 'c' * 26
    U = 'ses_' + 'd' * 26
    previous_cache = os.environ.get('XDG_CACHE_HOME')

    try:
        with tempfile.TemporaryDirectory() as tmp:

            os.environ['XDG_CACHE_HOME'] = tmp
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write('plan-review of o/r#9: do the thing')
            message = os.path.join(tmp, 'message.md')
            with open(message, 'w') as f:
                f.write('go on')
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
                   and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
            env['OPENCODE_BIN'] = fake
            env['XDG_CACHE_HOME'] = tmp
            env['XDG_STATE_HOME'] = tmp
            env['AGENT_WORKFLOW_ORCHESTRATOR'] = os.environ['AGENT_WORKFLOW_ORCHESTRATOR']
            env['GIT_CEILING_DIRECTORIES'] = os.path.dirname(os.path.realpath(tmp))
            pid_file = os.path.join(tmp, 'T.pid')
            ids = load_agent_id()
            ledger = ids.default_ledger()
            agent_s = ids.mint(ledger, None, 'opencode', handle=S, model=FLASH,
                               agent_type=AGENT)
            ids.mint(ledger, None, 'opencode', handle=T, model=FLASH, agent_type=AGENT)

            def run(*args, **extra):
                step_env = dict(env)
                step_env.update(extra)
                return subprocess.run([script, *args], env=step_env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=60)

            def continued_model(*words):
                """Run a detached continue of U to its end; its exit code and the word after
                `--model` in the arguments opencode was run with, else None."""
                args_file = os.path.join(tmp, 'U.args')
                done = os.path.join(tmp, 'U.done')
                for path in (args_file, done):
                    with contextlib.suppress(FileNotFoundError):
                        os.remove(path)
                r = run('continue', tmp, U, message, '--detach', *words,
                        FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='Outcome: done',
                        FAKE_OPENCODE_RUN=(f'ps -ww -o args= -p $PPID > '
                                           f'{shlex.quote(args_file)}; '
                                           f'touch {shlex.quote(done)}'),
                        FAKE_OPENCODE_RUN_DONE=done)
                run('wait', U, '--timeout', '30')
                args = []
                with contextlib.suppress(FileNotFoundError):
                    with open(args_file) as f:
                        args = f.read().split()
                if '--' in args:
                    args = args[:args.index('--')]
                word = args[args.index('--model') + 1] if '--model' in args else None
                return r.returncode, word

            def set_model(model):
                state = read_state(session_path(U, '.json'))
                state['model'] = model
                write_state(session_path(U, '.json'), state)

            def first(path):
                """The first line of `path`, or '' when it is missing or empty."""
                try:
                    with open(path) as f:
                        return f.readline().rstrip('\n')
                except FileNotFoundError:
                    return ''
            try:
                yield types.SimpleNamespace(
                    fake=fake, script=script, S=S, T=T, U=U, tmp=tmp, brief=brief,
                    message=message, env=env, pid_file=pid_file, ids=ids, ledger=ledger,
                    agent_s=agent_s, run=run, continued_model=continued_model,
                    set_model=set_model, first=first,
                )
            finally:
                for session in (S, T, U):
                    state = read_state(session_path(session, '.json'))
                    if state is not None and launcher_running(session):
                        with contextlib.suppress(ProcessLookupError, PermissionError):
                            os.kill(state['launcher_pid'], signal.SIGKILL)
                if os.path.exists(pid_file):
                    with open(pid_file) as f:
                        text = f.read().strip()
                    if text and alive(int(text)):
                        with contextlib.suppress(ProcessLookupError, PermissionError):
                            os.kill(int(text), signal.SIGKILL)
    finally:
        if previous_cache is None:
            del os.environ['XDG_CACHE_HOME']
        else:
            os.environ['XDG_CACHE_HOME'] = previous_cache


def selftest_detach_1(expect):
    """A detached start, its wait, its line and a sweep."""
    with selftest_detach_fixtures() as f:
        say = 'Outcome: done\\nAll gates pass.'
        r = f.run('start', f.tmp, f.brief, '--session', f.S, '--detach', '--pull-request',
                'o/r#1', FAKE_OPENCODE_SAY=say)
        expect('detach 1', (r.returncode, r.stdout),
               (0, f'session {f.S}\nstate {f.tmp}/agent_workflow/opencode/sessions/'
                   f'{f.S}.json\n'))

        r = f.run('wait', f.S, '--timeout', '30')
        lines = r.stdout.split('\n')
        expect('detach 2', (r.returncode, lines[0], 'Branch: unknown' in lines,
                            'Commits: unknown..unknown' in lines),
               (0, f'junior {f.S} done o/r#1', True, True))

        state = read_state(session_path(f.S, '.json'))
        r = f.run('wait', f.S, '--timeout', '30', '--line')
        expect('wait line', (r.returncode, r.stdout), (0, line_report(state)))

        expected = line_report({
            'session': '<s>', 'status': 'ended', 'exit': 0,
            'summary': 'head\n\nOutcome: done\nAll gates pass.\n',
            'agent': AGENT, 'pull_request': None, 'repository': None})
        r = f.run('start', f.tmp, f.brief, '--parent', 'none', '--line',
                FAKE_OPENCODE_SAY=say)
        expect('start line', (r.returncode,
                              re.sub(r'^(\S+) \S+ ', r'\1 <s> ', r.stdout, count=1)),
               (0, expected))

        sweep_start = ('start', f.tmp, f.brief, '--parent', 'none', '--agent', SWEEP_ROLE,
                       '--detach')
        r = f.run(*sweep_start, FAKE_OPENCODE_SAY='Result: swept')
        swept = session_of_text(r.stdout)
        r2 = f.run('wait', swept or 'ses_bad', '--timeout', '30')
        state = read_state(session_path(swept, '.json')) if swept else None
        state = state or {}
        expect('sweep state names no target',
               (r.returncode, state.get('agent'),
                [state.get(key, 'absent')
                 for key in ('pull_request', 'repository', 'issue')],
                r2.returncode, r2.stdout.split('\n')[0]),
               (0, SWEEP_ROLE, [None, None, None], 0, f'sweep {swept} succeeded'))
        r = f.run('wait', swept or 'ses_bad', '--timeout', '30', '--line')
        expect('sweep line names no target', (r.returncode, r.stdout),
               (0, f'shepherd {swept} ended - exit=0 \u00b7 swept\n'))

        sweep_pid_file = os.path.join(f.tmp, 'sweep.pid')
        r = f.run(*sweep_start, FAKE_OPENCODE_PID_FILE=sweep_pid_file)
        running = session_of_text(r.stdout)
        try:
            r2 = f.run('wait', running or 'ses_bad', '--timeout', '0')
            expect('sweep wait running', (r.returncode, r2.returncode, r2.stdout),
                   (0, 2, f'sweep {running} running\n'))
        finally:
            # the launcher is this case's own; SIGTERM makes it end its stand-in too
            if running and launcher_running(running):
                for _ in range(200):
                    if os.path.exists(sweep_pid_file):
                        break
                    time.sleep(0.05)
                state = read_state(session_path(running, '.json'))
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(state['launcher_pid'], signal.SIGTERM)
                f.run('wait', running, '--timeout', '30')


def selftest_detach_2(expect):
    """Continues of a session from the wrong directory and a started state."""
    with selftest_detach_fixtures() as f:
        say = 'Outcome: done\nAll gates pass.'
        f.run('start', f.tmp, f.brief, '--session', f.S, '--detach', '--pull-request',
              'o/r#1', FAKE_OPENCODE_SAY=say)
        f.run('wait', f.S, '--timeout', '30')
        wrong = os.path.join(f.tmp, 'wrong-directory')
        os.makedirs(wrong, exist_ok=True)
        before_runs = read_state(session_path(f.S, '.json'))['runs']
        r = f.run('continue', wrong, f.S, f.message, FAKE_OPENCODE_EXPORT='1',
                FAKE_OPENCODE_EXPORT_DIRECTORY=os.path.realpath(f.tmp))
        expect('detach 2a continue from the wrong directory is refused',
               (r.returncode, r.stderr,
                read_state(session_path(f.S, '.json'))['runs']),
               (2, f'opencode_junior: no session {f.S} in {wrong}; its row records '
                   f'dir={os.path.realpath(f.tmp)}\n', before_runs))
        absent = 'ses_' + '6' * 26
        r = f.run('continue', wrong, absent, f.message, FAKE_OPENCODE_EXPORT='1',
                FAKE_OPENCODE_EXPORT_DIRECTORY=os.path.realpath(f.tmp))
        expect('detach 2b continue with no row says so',
               (r.returncode, r.stderr),
               (2, f'opencode_junior: no session {absent} in {wrong}; no row exists for '
                   f'the session\n'))

        state = read_state(session_path(f.S, '.json'))
        expect('detach 3', (state['runs'], state['status'], state['exit'],
                            state['worktree'], state['owner']),
               (1, 'ended', 0, os.path.realpath(f.tmp),
                f'opencode@{local_host()}/{f.agent_s}'))

        r = f.run('start', f.tmp, f.brief, '--session', f.S, '--detach', '--pull-request',
                'o/r#1', FAKE_OPENCODE_SAY=say)
        expect('detach 4', (r.returncode, r.stderr.startswith(
            f'opencode_junior: session {f.S} already has a state file')), (1, True))

        r = f.run('continue', f.tmp, f.S, f.message, '--detach', FAKE_OPENCODE_EXPORT='1',
                FAKE_OPENCODE_SAY='Outcome: stopped\\nWhy.')
        r2 = f.run('wait', f.S, '--timeout', '30')
        state = read_state(session_path(f.S, '.json'))
        expect('detach 5', (r.returncode, r2.returncode, r2.stdout.split('\n')[0],
                            state['runs']),
               (0, 0, f'junior {f.S} stopped o/r#1', 2))


def selftest_detach_3(expect):
    """A second session, its status row, a refused continue and a SIGTERM."""
    with selftest_detach_fixtures() as f:
        r = f.run('start', f.tmp, f.brief, '--session', f.T, '--detach', '--pull-request',
                'o/r#2', FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_PID_FILE=f.pid_file)
        r2 = f.run('wait', f.T, '--timeout', '0')
        expect('detach 6', (r.returncode, r2.returncode, r2.stdout),
               (0, 2, f'junior {f.T} running o/r#2\n'))
        r = f.run('status')
        t_rows = [line for line in r.stdout.split('\n')
                  if line.startswith(f'row {f.T} ')]
        expect('detach 6a status row carries dir=',
               (r.returncode, len(t_rows),
                t_rows[0].endswith(f'dir={os.path.realpath(f.tmp)}') if t_rows else None),
               (0, 1, True))

        r = f.run('continue', f.tmp, f.T, f.message, '--detach', FAKE_OPENCODE_EXPORT='1')
        expect('detach 7', (r.returncode, r.stderr.startswith(
            f'opencode_junior: session {f.T} is still running')), (1, True))

        for _ in range(200):
            if os.path.exists(f.pid_file):
                with open(f.pid_file) as stream:
                    if stream.read():
                        break
            time.sleep(0.05)
        state = read_state(session_path(f.T, '.json'))
        os.kill(state['launcher_pid'], signal.SIGTERM)
        r = f.run('wait', f.T, '--timeout', '30')
        with open(f.pid_file) as stream:
            pid = int(stream.read())
        expect('detach 8', (r.returncode, r.stdout.split('\n')[0],
                            'exit signal SIGTERM' in r.stdout.split('\n'), gone(pid)),
               (0, f'junior {f.T} failed o/r#2', True, True))


def selftest_detach_4(expect):
    """A dead launcher continued, its model kept and the detach 11 cases."""
    with selftest_detach_fixtures() as f:
        p = subprocess.Popen(['true'])
        p.wait()
        write_state(session_path(f.U, '.json'),
                    {'session': f.U, 'owner': 'opencode@h/' + f.U,
                     'worktree': os.path.realpath(f.tmp), 'branch': '',
                     'pull_request': 'o/r#3', 'model': FLASH, 'base': '',
                     'runs': 1,
                     'status': 'running', 'launcher_pid': p.pid,
                     'started': '2026-12-13T00:00:00Z', 'ended': None, 'exit': None,
                     'summary': None})
        with open(session_path(f.U, '.json'), 'rb') as stream:
            before = stream.read()
        r = f.run('wait', f.U, '--timeout', '0')
        with open(session_path(f.U, '.json'), 'rb') as stream:
            after = stream.read()
        lines = r.stdout.split('\n')
        expect('detach 9', (r.returncode, lines[0],
                            f'Junior: session {f.U}, owner opencode@h/{f.U}, '
                            f'model {FLASH}, run 1, '
                            'exit launcher gone' in lines, before == after),
               (0, f'junior {f.U} failed o/r#3', True, True))

        r = f.run('continue', f.tmp, f.U, f.message, '--detach', FAKE_OPENCODE_EXPORT='1',
                FAKE_OPENCODE_SAY='Outcome: done')
        r2 = f.run('wait', f.U, '--timeout', '30')
        state = read_state(session_path(f.U, '.json'))
        expect('detach 10', (r.returncode, r2.stdout.split('\n')[0], state['runs'],
                             state['model']),
               (0, f'junior {f.U} done o/r#3', 2, FLASH))

        r = f.run('continue', f.tmp, f.U, f.message, '--detach', FAKE_OPENCODE_EXPORT='1',
                FAKE_OPENCODE_EXPORT_NOTIME='1', FAKE_OPENCODE_SAY='Outcome: done')
        r2 = f.run('wait', f.U, '--timeout', '30')
        state = read_state(session_path(f.U, '.json'))
        expect('detach 11', (r.returncode, r2.stdout.split('\n')[0], state['runs']),
               (0, f'junior {f.U} done o/r#3', 3))

        other = 'openrouter/deepseek/deepseek-v4.1-flash-1017'

        f.set_model(other)
        code, word = f.continued_model('--model', FLASH)
        expect('detach 11a a continue passes a --model equal to the route',
               (code, word, read_state(session_path(f.U, '.json'))['model']),
               (0, FLASH, FLASH))
        expect('detach 11b a continue without --model passes the session\'s model',
               f.continued_model(), (0, FLASH))
        f.set_model(other)
        code, word = f.continued_model()
        expect('detach 11c a continue without --model keeps a model that is not the route',
               (code, word, read_state(session_path(f.U, '.json'))['model']),
               (0, other, other))


def selftest_detach_5(expect):
    """Wait refusals and the refusal of --detach inside a lane session."""
    with selftest_detach_fixtures() as f:
        say = 'Outcome: done\nAll gates pass.'
        f.run('start', f.tmp, f.brief, '--session', f.S, '--detach', '--pull-request',
              'o/r#1', FAKE_OPENCODE_SAY=say)
        f.run('wait', f.S, '--timeout', '30')
        r = f.run('wait', 'ses_' + '0' * 26)
        expect('detach 12', (r.returncode, r.stderr.startswith(
            'opencode_junior: no detached session')), (1, True))

        mixed = 'ses_4f3a2b1c0d9eAbCdEfGhIjKlMn'
        r = f.run('wait', mixed, '--timeout', '0')
        expect('detach 12a a mixed-case session id reaches the state-file check',
               (r.returncode, r.stderr.startswith(
                   f'opencode_junior: no detached session {mixed}\n')), (1, True))
        for label, bad in (
                ('detach 12b a malformed character is refused as bad session',
                 'ses_' + '0' * 25 + '-'),
                ('detach 12c a wrong-length id is refused as bad session', 'ses_bad')):
            r = f.run('wait', bad, '--timeout', '0')
            expect(label, (r.returncode, r.stderr.startswith(
                f'opencode_junior: bad session {bad!r}\n')), (1, True))

        r = f.run('start', f.tmp, f.brief, '--detach', '--pull-request', 'o/r#4',
                '--session', 'ses_bad')
        expect('detach 13', (r.returncode, r.stderr.startswith(
            "opencode_junior: bad --session 'ses_bad'")), (1, True))
        r = f.run('start', f.tmp, f.brief, '--detach', '--pull-request', 'o/r#4',
                '--session', 'ses_' + 'e' * 26)
        expect('detach 14', (r.returncode, r.stderr.startswith(
            'opencode_junior: no opencode agent for session ses_' + 'e' * 26)), (1, True))

        rows_before = len(f.ids.read_rows(f.ledger))
        r = f.run('start', f.tmp, f.brief, '--detach', '--pull-request', 'o/r#5',
                '--parent', f.agent_s, OPENCODE_JUNIOR_LAUNCHED='1',
                FAKE_OPENCODE_SAY='Outcome: done')
        expect('detach 15', (r.returncode, r.stderr.startswith(
            'opencode_junior: --detach is refused inside a lane session: the detached '
            'launcher dies with this tool call; launch the child from the session that '
            'started this one'),
            len(f.ids.read_rows(f.ledger)) - rows_before), (1, True, 0))

        state_s = read_state(session_path(f.S, '.json'))
        r = f.run('continue', f.tmp, f.S, f.message, '--detach', OPENCODE_JUNIOR_LAUNCHED='1',
                FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='Outcome: done')
        after_s = read_state(session_path(f.S, '.json'))
        expect('detach 16', (r.returncode, r.stderr.startswith(
            'opencode_junior: --detach is refused inside a lane session:'),
            after_s['runs']), (1, True, state_s['runs']))


def selftest_detach_6(expect):
    """Nested starts refused, including an orphan, a forged ps and a link tree."""
    with selftest_detach_fixtures() as f:
        q = shlex.quote
        unset = (f'env -u OPENCODE_JUNIOR_LAUNCHED -u OPENCODE_SESSION_ID '
                 f'OPENCODE_BIN={q(os.path.join(f.tmp, "absent", "opencode"))} {q(f.script)}')
        nested_start = f'{unset} start {q(f.tmp)} {q(f.brief)} --session ses_{"f" * 26}'
        nested_continue = f'{unset} continue {q(f.tmp)} {f.S} {q(f.message)} --detach'
        refused_start = ('opencode_junior: start is refused inside a lane session: a '
                         'session the launcher started cannot start another')
        nest = {name: os.path.join(f.tmp, f'nest.{name}')
                for name in ('marker', 'e1', 'c1', 'e2', 'c2', 'done')}
        command = (f'echo "marker=${{OPENCODE_JUNIOR_LAUNCHED-unset}}" '
                   f'> {q(nest["marker"])}; '
                   f'{nested_start} 2> {q(nest["e1"])}; echo $? > {q(nest["c1"])}; '
                   f'{nested_continue} 2> {q(nest["e2"])}; echo $? > {q(nest["c2"])}; '
                   f'touch {q(nest["done"])}')
        r = f.run('start', f.tmp, f.brief, '--parent', 'none',
                FAKE_OPENCODE_SAY='Outcome: done', FAKE_OPENCODE_RUN=command,
                FAKE_OPENCODE_RUN_DONE=nest['done'])
        expect('nest 1 a start with both variables unset under a launcher is refused',
               (r.returncode, f.first(nest['marker']), f.first(nest['c1']),
                f.first(nest['e1'])),
               (0, 'marker=1', '1', refused_start))
        expect('nest 2 a continue --detach with both variables unset under a launcher '
               'is refused', (f.first(nest['c2']), f.first(nest['e2'])),
               ('1', 'opencode_junior: --detach is refused inside a lane session: the '
                     'detached launcher dies with this tool call; launch the child from '
                     'the session that started this one'))
        orphan = {name: os.path.join(f.tmp, f'orphan.{name}')
                  for name in ('e', 'c', 'done')}
        command = (f'( sleep 1; {nested_start} 2> {q(orphan["e"])}; '
                   f'echo $? > {q(orphan["c"])}; touch {q(orphan["done"])} ) '
                   f'> /dev/null 2>&1 &')
        r = f.run('start', f.tmp, f.brief, '--parent', 'none',
                FAKE_OPENCODE_SAY='Outcome: done', FAKE_OPENCODE_RUN=command,
                FAKE_OPENCODE_RUN_DONE=orphan['done'])
        expect('nest 3 an orphaned start under a launcher on Linux is refused',
               (r.returncode, f.first(orphan['c']), f.first(orphan['e'])),
               (0, '1', refused_start))

        fakebin = os.path.join(f.tmp, 'fakebin')
        os.makedirs(fakebin, exist_ok=True)
        with open(os.path.join(fakebin, 'ps'), 'w') as stream:
            stream.write('''#!/bin/sh
p=$PPID
pp=$(/bin/ps -o ppid= -p "$p" | tr -d ' ')
echo "    1     0 /sbin/init"
echo "$pp     1 sh"
echo "$p $pp python3 x"
''')
        os.chmod(os.path.join(fakebin, 'ps'), 0o755)
        pythonpath = os.path.join(f.tmp, 'pythonpath')
        os.makedirs(pythonpath, exist_ok=True)
        with open(os.path.join(pythonpath, 'sitecustomize.py'), 'w') as stream:
            stream.write('''import os
import subprocess
real = subprocess.run
def run(args, *rest, **options):
    if args and os.path.basename(str(args[0])) == 'ps':
        out = (f'    1     0 /sbin/init\\n{os.getppid()}     1 sh\\n'
               f'{os.getpid()} {os.getppid()} python3 x\\n')
        return subprocess.CompletedProcess(args, 0, out, '')
    return real(args, *rest, **options)
subprocess.run = run
''')
        forge = {name: os.path.join(f.tmp, f'forge.{name}')
                 for name in ('c4', 'e4', 'c5', 'e5', 'c6', 'e6', 'done')}
        forged_ps = (f'env -u OPENCODE_JUNIOR_LAUNCHED -u OPENCODE_SESSION_ID '
                     f'PATH={q(fakebin)}:$PATH '
                     f'OPENCODE_BIN={q(os.path.join(f.tmp, "absent", "opencode"))} '
                     f'{q(f.script)} start {q(f.tmp)} {q(f.brief)} --session ses_{"f" * 26}')
        sitecustomize = (f'env -u OPENCODE_JUNIOR_LAUNCHED -u OPENCODE_SESSION_ID '
                         f'PYTHONPATH={q(pythonpath)} '
                         f'OPENCODE_BIN={q(os.path.join(f.tmp, "absent", "opencode"))} '
                         f'{q(f.script)} start {q(f.tmp)} {q(f.brief)} --session '
                         f'ses_{"f" * 26}')
        tree = os.path.join(f.tmp, 'tree')
        os.makedirs(os.path.join(tree, 'script'), exist_ok=True)
        for name in os.listdir(os.path.join(ROOT, 'script')):
            if name != 'fixtures':
                os.symlink(os.path.join(ROOT, 'script', name),
                           os.path.join(tree, 'script', name))
        os.symlink(os.path.join(ROOT, 'opencode'), os.path.join(tree, 'opencode'))
        os.symlink(os.path.join(ROOT, 'agents'), os.path.join(tree, 'agents'))
        stand_in_tree = os.path.join(tree, 'script', 'fixtures', 'opencode_junior')
        os.makedirs(stand_in_tree, exist_ok=True)
        os.symlink(os.path.join(f.tmp, 'absent', 'opencode'),
                   os.path.join(stand_in_tree, 'fake_opencode'))
        tree_start = (f'env -u OPENCODE_JUNIOR_LAUNCHED -u OPENCODE_SESSION_ID '
                      f'OPENCODE_BIN={q(os.path.join(stand_in_tree, "fake_opencode"))} '
                      f'{q(os.path.join(tree, "script", "opencode_junior"))} start '
                      f'{q(f.tmp)} {q(f.brief)} --session ses_{"f" * 26}')
        command = (f'{forged_ps} 2> {q(forge["e4"])}; echo $? > {q(forge["c4"])}; '
                   f'{sitecustomize} 2> {q(forge["e5"])}; echo $? > {q(forge["c5"])}; '
                   f'{tree_start} 2> {q(forge["e6"])}; echo $? > {q(forge["c6"])}; '
                   f'touch {q(forge["done"])}')
        r = f.run('start', f.tmp, f.brief, '--parent', 'none',
                FAKE_OPENCODE_SAY='Outcome: done', FAKE_OPENCODE_RUN=command,
                FAKE_OPENCODE_RUN_DONE=forge['done'])
        expect('nest 4 a start with a forged ps first on PATH is refused',
               (r.returncode, f.first(forge['c4']), f.first(forge['e4'])),
               (0, '1', refused_start))
        expect('nest 5 a start with a sitecustomize on PYTHONPATH is refused',
               (f.first(forge['c5']), f.first(forge['e5'])), ('1', refused_start))
        expect('nest 6 a start through a tree of symbolic links to the checkout is '
               'refused', (f.first(forge['c6']), f.first(forge['e6'])),
               ('1', refused_start))


def selftest_detach_7(expect):
    """Refused starts, their line reports and an unwritable refused mark."""
    with selftest_detach_fixtures() as f:
        refused_error = 'provider.invalid-request no endpoint'
        refused_env = dict(FAKE_OPENCODE_ERROR=refused_error,
                           FAKE_OPENCODE_EXPORT='1',
                           FAKE_OPENCODE_EXPORT_UNUSED='1')
        r = f.run('start', f.tmp, f.brief, '--parent', 'none', '--detach',
                '--pull-request', 'o/r#9', **refused_env)
        refused_session = session_of_text(r.stdout)
        waited = f.run('wait', refused_session or 'ses_bad', '--timeout', '30')
        mark = (read_state(session_path(refused_session, REFUSED_MARK))
                if refused_session else None)
        expect('detach refused',
               (r.returncode, waited.returncode, waited.stdout.split('\n')[0],
                mark and mark.get('message')),
               (0, 0, f'junior {refused_session} refused o/r#9',
                'provider.invalid-request: no endpoint'))
        line_run = f.run('start', f.tmp, f.brief, '--parent', 'none', '--line', **refused_env)
        first_line = line_run.stdout.splitlines()[0] if line_run.stdout.splitlines() else ''
        line_session = first_line.split()[1] if len(first_line.split()) > 1 else None
        expect('start refused line',
               (line_run.returncode,
                re.sub(r'^(\S+) \S+ ', r'\1 <s> ', first_line, count=1)),
               (1, 'junior-engineer <s> refused - exit=1 · error '
                   'provider.invalid-request: no endpoint'))
        again = f.run('continue', f.tmp, line_session or 'ses_bad', f.message, '--line',
                    **refused_env)
        second_line = (again.stdout.splitlines()[0]
                       if again.stdout.splitlines() else '')
        expect('continue refused line',
               (again.returncode,
                second_line.split()[2] if len(second_line.split()) > 2 else None),
               (1, 'failed'))
        V = 'ses_abcdef0123456789abcdef0123'
        f.ids.mint(f.ledger, None, 'opencode', handle=V, model=FLASH, agent_type=AGENT)
        normal = f.run('start', f.tmp, f.brief, '--session', V, '--line', **refused_env)
        blocked_tmp = session_path(V, REFUSED_MARK) + '.tmp'
        os.makedirs(blocked_tmp, exist_ok=True)
        blocked = f.run('start', f.tmp, f.brief, '--session', V, '--line', **refused_env)
        expect('refused mark unwritable',
               (blocked.returncode, blocked.stdout, blocked.stderr,
                os.path.isdir(blocked_tmp)),
               (normal.returncode, normal.stdout, normal.stderr, True))


# Names: selftest_seat_lanes_fixtures, selftest_seat_lanes_1 to selftest_seat_lanes_5 and the
# parts seat-lanes-1 to seat-lanes-5 are provisional, minted 2026-12-30 (UTC) by
# lane/1049-seat-lanes-claude-provider-detach.
@contextlib.contextmanager
def selftest_seat_lanes_fixtures():
    """The fixtures of the seat-lanes cases: a temporary directory, a seat policy, a gh stand-in and
    helpers that run the launcher."""
    script = os.path.abspath(__file__)
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    q = shlex.quote
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR')
    previous = {name: os.environ.get(name) for name in names}

    try:
        with tempfile.TemporaryDirectory() as tmp:

            os.environ['XDG_CACHE_HOME'] = tmp
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write('plan-review of o/r#9: do the thing')
            policy = os.path.join(tmp, 'seat-policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 2\ndisk_floor_gb = 0\n'
                        'reserve_usd = 1.0\nunfinished_exempt = ["o/r", "o/s", "o/t"]\n\n'
                        '[remediate]\nprune_command = ""\n')
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
                   and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
            env['OPENCODE_BIN'] = STAND_IN
            env['GIT_CEILING_DIRECTORIES'] = os.path.dirname(os.path.realpath(tmp))
            gh_bin = gh_stand_in(tmp)
            env['PATH'] = gh_bin + os.pathsep + env.get('PATH', '')
            ids = load_agent_id()
            ledger = ids.default_ledger()
            other = ids.mint(ledger, None, 'opencode', handle='ses_' + '5' * 26, model=FLASH,
                             agent_type=AGENT)
            out = os.path.join(tmp, 'out')
            os.makedirs(out)
            host = local_host()
            watched = []
            fleet_claim = load_beside('fleet_claim', FLEET_CLAIM_PATH)
            fleet = load_beside('fleet_owner', FLEET_OWNER_PATH).local_fleet()

            def claims():
                try:
                    with open(os.path.join(gh_bin, 'claims.json'), encoding='utf-8') as f:
                        return json.load(f)
                except (OSError, ValueError):
                    return {}

            def put_claims(data):
                with open(os.path.join(gh_bin, 'claims.json'), 'w', encoding='utf-8') as f:
                    json.dump(data, f)

            def clear_claims():
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(os.path.join(gh_bin, 'claims.json'))

            def stamp_of(moment):
                return moment.strftime('%Y-%m-%dT%H:%M:%SZ')

            def claim_comment(target, fleet_name, minutes, cid=1):
                moment = utc_clock() - datetime.timedelta(minutes=minutes)
                return {'id': cid,
                        'body': fleet_claim.claim_text('issue', target, fleet_name),
                        'created_at': stamp_of(moment),
                        'user': {'login': 'member', 'type': 'User'}}

            def run(*args, **extra):
                step_env = dict(env)
                step_env.update(extra)
                return subprocess.run([script, *args], env=step_env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=600)

            def text(name):
                try:
                    with open(os.path.join(out, name)) as f:
                        return f.read()
                except FileNotFoundError:
                    return ''

            def first(name):
                return text(name).split('\n')[0]

            def launcher_of(session):
                state = read_state(session_path(session, '.json')) if session else None
                return state['launcher_pid'] if state else None

            def mark(path):
                return q(os.path.join(out, path))

            unset = ('env -u FAKE_OPENCODE_RUN -u FAKE_OPENCODE_SAY -u FAKE_OPENCODE_RUN_DONE')

            def nested(prefix, *words, pid_name='nested.pid'):
                """A nested launcher call, with `prefix` for the stand-in variables it runs with
                and a pid file of its own."""
                return ' '.join([prefix, f'FAKE_OPENCODE_PID_FILE={mark(pid_name)}',
                                q(script), *words])

            def lane_start(issue, parent, name, prefix=unset):
                call = nested(prefix, 'start', q(tmp), q(brief), '--agent', 'senior-engineer',
                              '--parent', parent, '--detach', '--issue', issue,
                              pid_name=name + '.pid')
                return (f'{call} > {mark(name + ".out")} 2> {mark(name + ".err")}; '
                        f'echo $? > {mark(name + ".code")}')

            def pr_lane_start(pull_request, parent, name, prefix=unset):
                call = nested(prefix, 'start', q(tmp), q(brief), '--agent', 'senior-engineer',
                              '--parent', parent, '--detach', '--pull-request', pull_request,
                              pid_name=name + '.pid')
                return (f'{call} > {mark(name + ".out")} 2> {mark(name + ".err")}; '
                        f'echo $? > {mark(name + ".code")}')

            def status(name):
                return f'{nested(unset, "status")} > {mark(name)} 2>&1'

            who = ('"$FAKE_OPENCODE_SESSION"')
            seat_line = (f"SEAT=$({q(agent_id)} show {who} | "
                         "awk '$1==\"agent\"{print $2; exit}')")

            def write_script(name, lines):
                path = os.path.join(tmp, name)
                with open(path, 'w') as f:
                    f.write('\n'.join(lines) + '\n')
                return path

            done = os.path.join(tmp, 'seat.done')
            lane7_done = os.path.join(tmp, 'lane7.done')
            lane7 = write_script('lane7.sh', [
                lane_start('o/r#11', '"$SEAT"', 'nested'), f'touch {q(lane7_done)}'])
            own_run = (f'env -u FAKE_OPENCODE_SAY '
                       f'FAKE_OPENCODE_RUN="SEAT=$SEAT sh {lane7}" '
                       f'FAKE_OPENCODE_RUN_DONE={q(lane7_done)}')
            session7 = (f"S7=$(awk '$1==\"session\"{{print $2}}' {mark('s7.out')})")
            wait_call = nested(unset, 'wait', '"$S7"', '--timeout', '0', pid_name='w.pid')
            wait7 = f'{wait_call} > {mark("w7.out")} 2>&1; echo $? > {mark("w7.code")}'
            seat = write_script('seat.sh', [
                seat_line,
                f'echo "$SEAT" > {mark("seat")}',
                status('status0'),
                lane_start('o/r#7', '"$SEAT"', 's7', own_run),
                lane_start('o/r#8', '"$SEAT"', 's8'),
                session7,
                wait7,
                status('status1'),
                lane_start('o/r#9', '"$SEAT"', 's9'),
                status('status2'),
                lane_start('o/other#1', '"$SEAT"', 'other'),
                lane_start('o/r#10', other, 'parent'),
                f'touch {q(done)}'])

            refusal = ('opencode_junior: --issue starts a seat lane, which only a '
                       'repo-owner seat may start')
            proof_path = os.path.join(gh_bin, 'proof.json')

            def set_proof(**changes):
                with open(proof_path, 'w', encoding='utf-8') as f:
                    json.dump(changes, f)

            def clear_proof():
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(proof_path)

            def state_files():
                directory = os.path.dirname(session_path('x', '.json'))
                try:
                    return {name for name in os.listdir(directory) if name.endswith('.json')}
                except FileNotFoundError:
                    return set()

            def ordinary_start(**extra):
                return run('start', tmp, brief, '--agent', 'senior-engineer',
                           '--parent', 'none', '--detach', '--issue', 'o/r#7',
                           FAKE_OPENCODE_SAY='done', **extra)

            orchestrator = load_orchestrator()
            queue_state = orchestrator.default_state_path()

            def issue_request(session):
                return {'worktree': os.path.abspath(tmp),
                        'brief': os.path.abspath(brief),
                        'model': None, 'title': None, 'timeout': DEFAULT_TIMEOUT,
                        'session': session, 'detach': True, 'pull_request': None,
                        'parent': 'none', 'agent': 'senior-engineer',
                        'repository': None, 'line': False,
                        'issue': 'o/r#7', 'swept_by': None, 'requested_by': None}

            def enqueue_issue(session):
                orchestrator.enqueue(queue_state, issue_request(session), 'none', 'o/r#7',
                                     'test')

            def start_issue():
                r = ordinary_start()
                session = session_of_text(r.stdout)
                watched.append(session)
                if session:
                    run('wait', session, '--timeout', '30')
                    give_up = time.monotonic() + 30
                    while launcher_running(session) and time.monotonic() < give_up:
                        time.sleep(0.05)
                return r, session

            def parse_message(*argv):
                try:
                    parse(['start', tmp, brief, '--agent', 'senior-engineer', '--parent',
                           'x', *argv])
                except Failure as err:
                    return str(err)
                return None

            def parse_message_for(agent, *argv):
                try:
                    parse(['start', tmp, brief, '--agent', agent, '--parent', 'x', *argv])
                except Failure as err:
                    return str(err)
                return None

            def caller_message(child_words, state_path):
                table = {500: (1, ['python3', 'x/opencode_junior', 'start', 'a', 'b']),
                         600: (500, child_words)}
                try:
                    seat_of_caller('o/r#7', other, table=table, pid=600,
                                   state_path=state_path)
                except Failure as err:
                    return f'opencode_junior: {err}'
                return None
            try:
                yield types.SimpleNamespace(
                    script=script, agent_id=agent_id, q=q, tmp=tmp, brief=brief, policy=policy,
                    env=env, gh_bin=gh_bin, ids=ids, ledger=ledger, other=other, out=out,
                    host=host, watched=watched, fleet_claim=fleet_claim, fleet=fleet,
                    claims=claims, put_claims=put_claims, clear_claims=clear_claims,
                    stamp_of=stamp_of, claim_comment=claim_comment, run=run, text=text,
                    first=first, launcher_of=launcher_of, mark=mark, unset=unset, nested=nested,
                    lane_start=lane_start, pr_lane_start=pr_lane_start, status=status, who=who,
                    seat_line=seat_line, write_script=write_script, done=done,
                    lane7_done=lane7_done, lane7=lane7, own_run=own_run, session7=session7,
                    wait_call=wait_call, wait7=wait7, seat=seat, refusal=refusal,
                    proof_path=proof_path, set_proof=set_proof, clear_proof=clear_proof,
                    state_files=state_files, ordinary_start=ordinary_start,
                    orchestrator=orchestrator, queue_state=queue_state,
                    issue_request=issue_request, enqueue_issue=enqueue_issue,
                    start_issue=start_issue, parse_message=parse_message,
                    parse_message_for=parse_message_for, caller_message=caller_message,
                )
            finally:
                for session in watched:
                    pid = launcher_of(session)
                    if isinstance(pid, int) and launcher_running(session):
                        with contextlib.suppress(ProcessLookupError, PermissionError):
                            os.kill(pid, signal.SIGKILL)
                for name in os.listdir(out):
                    if name.endswith('.pid'):
                        with open(os.path.join(out, name)) as f:
                            value = f.read().strip()
                        if value.isdigit() and alive(int(value)):
                            with contextlib.suppress(ProcessLookupError, PermissionError):
                                os.kill(int(value), signal.SIGKILL)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_seat_lanes_1(expect):
    """A repo-owner seat that starts, counts and stops its seat lanes."""
    with selftest_seat_lanes_fixtures() as f:
        r = f.run('start', f.tmp, f.brief, '--agent', 'repo-owner', '--repository', 'o/r',
                '--parent', 'none', '--detach', FAKE_OPENCODE_SAY='done',
                FAKE_OPENCODE_RUN=f'sh {f.q(f.seat)}', FAKE_OPENCODE_RUN_DONE=f.done)
        seat_session = session_of_text(r.stdout)
        f.watched.append(seat_session)
        rw = f.run('wait', seat_session, '--timeout', '60')
        seat_uuid = f.first('seat')
        lanes = {n: session_of_text(f.text(f's{n}.out')) for n in (7, 8)}
        f.watched.extend(lanes.values())
        lane_waits = {n: f.run('wait', session, '--timeout', '30') if session else None
                      for n, session in lanes.items()}
        final = f.run('status')
        owner = f'opencode@{f.host}/{seat_uuid}'
        lane_rows = {n: [line for line in f.text('status1').split('\n')
                         if line.startswith(f'row {lanes[n]} ')
                         and f' owner={owner} lane=o/r#{n} ' in line]
                     for n in (7, 8)}

        expect('seat lane 1 before any lane the seat alone is counted',
               f.first('status0'), 'slots 1/4')
        expect('seat lane 2 the second lane starts while the first still runs',
               (f.first('s7.code'), f.first('s8.code'), bool(lanes[7] and lanes[8]),
                f.first('w7.code'), f.first('w7.out')),
               ('0', '0', True, '2', f'lane {lanes[7]} running o/r#7'))
        expect('seat lane 3 both lanes are rows owned by the seat',
               (f.first('status1'), [len(rows) for rows in lane_rows.values()]),
               ('slots 3/4', [1, 1]))
        expect('seat lane 4 a third lane is refused at per_owner and not queued',
               (f.first('s9.code'), f.first('s9.err'), f.first('status2'),
                'queue 0' in f.text('status2').split('\n')),
               ('1', f'opencode_junior: not admitted (per_owner cap 2/2 for {owner}); '
                     f'a seat lane is never queued', 'slots 3/4', True))
        admitted_claim = f.claims().get('o/r#9', [])
        expect('claim issue: a start refused at admission still claimed',
               (len(admitted_claim),
                bool(admitted_claim) and (
                    f'<!-- fleet-claim: kind=issue target=o/r#9 fleet={f.fleet} -->'
                    in admitted_claim[0].get('body', '')),
                admitted_claim[0].get('user') if admitted_claim else None),
               (1, True, {'login': 'member', 'type': 'User'}))
        expect('seat lane 5 another repository is refused',
               (f.first('other.code'), f.first('other.err')),
               ('1', "opencode_junior: --issue o/other#1 is not this seat's "
                     'repository o/r'))
        expect('seat lane 6 another parent is refused',
               (f.first('parent.code'), f.first('parent.err')),
               ('1', f"opencode_junior: a seat lane needs --parent {seat_uuid}, the "
                     f"seat's own agent"))
        lane_lines = {}
        for n, w in lane_waits.items():
            lines = w.stdout.split('\n') if w else ['']
            lane_lines[n] = (w.returncode if w else None, lines[0],
                             any(line.startswith(f'Lane: session {lanes[n]},')
                                 and 'exit signal SIGTERM' in line for line in lines))
        pids = [f.launcher_of(session) for session in lanes.values()]
        expect('seat lane 7 the seat ends and stops both lanes',
               (rw.returncode, rw.stdout.split('\n')[0], lane_lines,
                final.stdout.split('\n')[0],
                [alive(pid) for pid in pids if isinstance(pid, int)]),
               (0, f'repo-owner {seat_session} succeeded o/r',
                {7: (0, f'lane {lanes[7]} failed o/r#7', True),
                 8: (0, f'lane {lanes[8]} failed o/r#8', True)}, 'slots 0/4',
                [False, False]))
        expect('seat lane 12 a seat lane cannot start a lane',
               (f.first('nested.code'), f.first('nested.err')), ('1', f.refusal))

        triage_done = os.path.join(f.tmp, 'triager.done')
        triage_script = f.write_script('triager.sh', [
            f.status('triage-status'), f'touch {shlex.quote(triage_done)}'])
        r = f.run('start', f.tmp, f.brief, '--agent', 'issue-triager', '--repository', 'o/r',
                  '--parent', 'none', '--detach', FAKE_OPENCODE_SAY='done',
                  FAKE_OPENCODE_RUN=f'sh {shlex.quote(triage_script)}',
                  FAKE_OPENCODE_RUN_DONE=triage_done)
        triage_session = session_of_text(r.stdout)
        f.watched.append(triage_session)
        triage_wait = (f.run('wait', triage_session, '--timeout', '30')
                       if triage_session else None)
        triage_status = [line for line in f.text('triage-status').split('\n')
                         if line.startswith(f'row {triage_session} ')]
        expect('triage 1 the launcher admits issue-triager with owner none',
               (r.returncode, len(triage_status),
                len(triage_status) == 1 and all(part in triage_status[0] for part in (
                    ' owner=none ', ' lane=o/r ', ' agent=issue-triager ', ' target=o/r '))),
               (0, 1, True))
        expect('triage 2 an issue-triager wait line names its role and repository',
               (triage_wait.returncode if triage_wait else None,
                triage_wait.stdout.split('\n')[0] if triage_wait else None),
               (0, f'issue-triager {triage_session} succeeded o/r'))
        expect('triage 3 issue-triager repository owner is none in the row',
               (len(triage_status) == 1 and ' owner=none ' in triage_status[0]), True)


def selftest_seat_lanes_2(expect):
    """An ordinary issue lane, the proof at the start and start_backlog."""
    with selftest_seat_lanes_fixtures() as f:
        r = f.ordinary_start()
        ordinary = session_of_text(r.stdout)
        f.watched.append(ordinary)
        if ordinary:
            f.run('wait', ordinary, '--timeout', '30')
            give_up = time.monotonic() + 30
            while launcher_running(ordinary) and time.monotonic() < give_up:
                time.sleep(0.05)
        ordinary_state = (read_state(session_path(ordinary, '.json'))
                          if ordinary else None)
        expect('seat lane 8 --issue outside a seat is an ordinary lane',
               (r.returncode, bool(ordinary), ordinary_state is not None
                and ordinary_state.get('seat_session') is None),
               (0, True, True))

        calls_path = os.path.join(f.gh_bin, 'status-calls.json')
        with contextlib.suppress(FileNotFoundError):
            os.unlink(calls_path)
        r = f.ordinary_start(AGENT_WORKFLOW_ISSUE_STATUS='on')
        marked = session_of_text(r.stdout)
        f.watched.append(marked)
        if marked:
            f.run('wait', marked, '--timeout', '30')
            give_up = time.monotonic() + 30
            while launcher_running(marked) and time.monotonic() < give_up:
                time.sleep(0.05)
        try:
            with open(calls_path, encoding='utf-8') as stream:
                status_calls = json.load(stream)
        except (OSError, ValueError):
            status_calls = []
        expect('seat lane 8 a start on an issue notes its status change',
               (r.returncode,
                any(entry.get('kind') == 'ISSUE_QUERY'
                    and entry.get('ref') == 'o/r#7' for entry in status_calls),
                any(entry.get('kind') == 'SET_MUTATION'
                    and entry.get('ref') == 'o/r#7'
                    and entry.get('status') == 'S_PROGRESS'
                    for entry in status_calls)),
               (0, True, True))

        with open(f.policy, encoding='utf-8') as stream:
            previous_policy = stream.read()
        with open(f.policy, 'w', encoding='utf-8') as stream:
            stream.write(previous_policy + '\n[pass]\nstart_backlog = false\n')
        f.set_proof(status='Backlog')
        r = f.ordinary_start()
        backlog_refused = (r.returncode, r.stderr.split('\n')[0])
        with open(f.policy, 'w', encoding='utf-8') as stream:
            stream.write(previous_policy)
        f.set_proof(status='Backlog')
        r = f.ordinary_start()
        backlog = session_of_text(r.stdout)
        f.watched.append(backlog)
        if backlog:
            f.run('wait', backlog, '--timeout', '30')
            give_up = time.monotonic() + 30
            while launcher_running(backlog) and time.monotonic() < give_up:
                time.sleep(0.05)
        backlog_state = (read_state(session_path(backlog, '.json'))
                         if backlog else None)
        f.clear_proof()
        with open(f.policy, 'w', encoding='utf-8') as stream:
            stream.write(previous_policy)
        expect('launcher issue start: start_backlog false refuses a Backlog issue',
               (backlog_refused, r.returncode, bool(backlog),
                backlog_state is not None and backlog_state.get('issue') == 'o/r#7'),
               ((2, 'opencode_junior: senior refused: it is in Backlog'), 0, True, True))

        f.set_proof(listed=False)
        before = f.state_files()
        r = f.ordinary_start()
        f.clear_proof()
        expect('launcher issue start: the proof refuses at the start',
               (r.returncode, r.stderr.split('\n')[0], f.state_files() == before,
                session_of_text(r.stdout)),
               (2, 'opencode_junior: senior refused: it is not an open issue',
                True, None))

        f.set_proof(events=[{'event': 'labeled'}])
        before = f.state_files()
        r = f.ordinary_start()
        f.clear_proof()
        expect('launcher issue start: a proof that cannot be read refuses',
               (r.returncode, r.stderr.split('\n')[0], f.state_files() == before,
                session_of_text(r.stdout)),
               (2, 'opencode_junior: senior refused: o/r#7: a timeline event is malformed',
                True, None))


def selftest_seat_lanes_3(expect):
    """A second start refused, a state appearing during the proof, and drain."""
    with selftest_seat_lanes_fixtures() as f:
        other_session = 'ses_' + 'b' * 26
        sessions_dir = os.path.dirname(session_path('x', '.json'))
        os.makedirs(sessions_dir, exist_ok=True)
        state_disk = session_path(other_session, '.json')
        lock_disk = session_path(other_session, '.lock')
        running = {'session': other_session, 'owner': f'opencode@{f.host}/{f.other}',
                   'agent': 'senior-engineer', 'issue': 'o/r#7',
                   'pull_request': None, 'status': 'running'}
        second = ('opencode_junior: senior refused: a senior already runs or waits on '
                  'o/r#7')
        with open(state_disk, 'w', encoding='utf-8') as stream:
            json.dump(running, stream)
        lock_fd = os.open(lock_disk, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            r_state = f.ordinary_start()
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
            os.unlink(state_disk)
            os.unlink(lock_disk)
        with f.orchestrator.locked(f.queue_state):
            saved_queue_state = f.orchestrator.load_state(f.queue_state)
            queued_entry = {'args': {'session': other_session,
                                     'agent': 'senior-engineer',
                                     'issue': 'o/r#7', 'pull_request': None},
                            'owner': 'o', 'lane': 'o/r#7', 'reason': 'test',
                            'position': 1}
            f.orchestrator.save_state(
                f.queue_state, dict(saved_queue_state,
                                  queue=[*saved_queue_state['queue'], queued_entry]))
        try:
            r_queued = f.ordinary_start()
        finally:
            f.orchestrator.save_state(f.queue_state, saved_queue_state)
        seat_blocked_done = os.path.join(f.tmp, 'seat-blocked.done')
        blocked_seat = f.write_script('blocked-seat.sh', [
            f.seat_line, f.lane_start('o/r#7', '"$SEAT"', 'blocked'),
            f'touch {f.q(seat_blocked_done)}'])
        with open(state_disk, 'w', encoding='utf-8') as stream:
            json.dump(running, stream)
        lock_fd = os.open(lock_disk, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            r_blocked = f.run('start', f.tmp, f.brief, '--agent', 'repo-owner',
                            '--repository', 'o/r', '--parent', 'none', '--detach',
                            FAKE_OPENCODE_SAY='done',
                            FAKE_OPENCODE_RUN=f'sh {f.q(blocked_seat)}',
                            FAKE_OPENCODE_RUN_DONE=seat_blocked_done)
            blocked_seat_session = session_of_text(r_blocked.stdout)
            f.watched.append(blocked_seat_session)
            if blocked_seat_session:
                f.run('wait', blocked_seat_session, '--timeout', '60')
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
            os.unlink(state_disk)
            os.unlink(lock_disk)
        expect('launcher issue start: a second start is refused',
               (r_state.returncode, r_state.stderr.split('\n')[0],
                r_queued.returncode, r_queued.stderr.split('\n')[0],
                f.first('blocked.code'), f.first('blocked.err')),
               (2, second, 2, second, '2', second))

        write_running = {'path': state_disk, 'state': running}
        f.set_proof(write_state=write_running)
        lock_fd = os.open(lock_disk, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            r_appears = f.ordinary_start()
        finally:
            f.clear_proof()
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(state_disk)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(lock_disk)
        expect('launcher issue start: a state that appears during the proof refuses',
               (r_appears.returncode, r_appears.stderr.split('\n')[0]),
               (2, second))


        refused_drain_session = 'ses_' + 'c' * 26
        sound_drain_session = 'ses_' + 'd' * 26
        f.set_proof(listed=False)
        before = f.state_files()
        f.enqueue_issue(refused_drain_session)
        r_refused = f.run('drain', FAKE_OPENCODE_SAY='done')
        f.clear_proof()
        refused_output = (r_refused.returncode,
                          'opencode_junior: dropped the queued start of o/r#7: '
                          'senior refused: it is not an open issue' in r_refused.stderr,
                          f.state_files() == before,
                          f.orchestrator.snapshot(f.queue_state)['queue'] == [],
                          session_of_text(r_refused.stdout))
        f.enqueue_issue(sound_drain_session)
        r_sound = f.run('drain', FAKE_OPENCODE_SAY='done')
        started = session_of_text(r_sound.stdout)
        f.watched.append(started)
        if started:
            f.run('wait', started, '--timeout', '30')
            give_up = time.monotonic() + 30
            while launcher_running(started) and time.monotonic() < give_up:
                time.sleep(0.05)
        sound_state = read_state(session_path(started, '.json')) if started else None
        expect('launcher issue start: drain asks the proof again',
               (refused_output, r_sound.returncode, started == sound_drain_session,
                sound_state is not None and sound_state.get('issue') == 'o/r#7'
                and sound_state.get('seat_session') is None),
               ((0, True, True, True, None), 0, True, True))


def selftest_seat_lanes_4(expect):
    """Fleet claims at the start of an issue lane, and a forged seat state."""
    with selftest_seat_lanes_fixtures() as f:
        f.clear_claims()
        r, session = f.start_issue()
        comments7 = f.claims().get('o/r#7', [])
        expect('claim issue',
               (r.returncode, bool(session), len(comments7),
                bool(comments7) and (
                    f'<!-- fleet-claim: kind=issue target=o/r#7 fleet={f.fleet} -->'
                    in comments7[0].get('body', '')),
                comments7[0].get('user') if comments7 else None),
               (0, True, 1, True, {'login': 'member', 'type': 'User'}))

        f.clear_claims()
        f.put_claims({'o/r#7': [f.claim_comment('o/r#7', f.fleet, 30)]})
        r, session = f.start_issue()
        expect('claim issue: own live claim posts nothing',
               (r.returncode, bool(session), len(f.claims().get('o/r#7', []))),
               (0, True, 1))

        f.clear_claims()
        f.put_claims({'o/r#7': [f.claim_comment('o/r#7', 'other', 30)]})
        before_states = f.state_files()
        before_rows = len(f.ids.read_rows(f.ledger))
        before_claims = f.claims()
        r = f.ordinary_start()
        expect('claim issue: another fleet refuses',
               (r.returncode, r.stderr.split('\n')[0], session_of_text(r.stdout),
                f.state_files() == before_states, len(f.ids.read_rows(f.ledger)) - before_rows,
                f.claims() == before_claims),
               (2, 'opencode_junior: claim refused: issue o/r#7 is claimed by other',
                None, True, 0, True))

        f.clear_claims()
        f.put_claims({'o/r#7': [f.claim_comment('o/r#7', 'other', 61)]})
        r, session = f.start_issue()
        expect('claim issue: stale claim is ignored',
               (r.returncode, bool(session), len(f.claims().get('o/r#7', []))),
               (0, True, 2))

        f.clear_claims()
        fail_path = os.path.join(f.gh_bin, 'gh-fails')
        with open(fail_path, 'w'):
            pass
        before_states = f.state_files()
        try:
            r = f.ordinary_start()
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(fail_path)
        expect('claim read failure refuses',
               (r.returncode,
                r.stderr.split('\n')[0].startswith(
                    'opencode_junior: claim refused: issue o/r#7: '),
                session_of_text(r.stdout), f.state_files() == before_states),
               (2, True, None, True))

        junior_done = os.path.join(f.tmp, 'junior.done')
        forged_home = os.path.join(f.tmp, 'forged')
        previous_home = os.environ.get('XDG_STATE_HOME')
        os.environ['XDG_STATE_HOME'] = forged_home
        forged_path = load_orchestrator().default_state_path()
        os.environ['XDG_STATE_HOME'] = previous_home
        forger = f.write_script('forge.py', [
            'import json, os, sys',
            "launcher = json.load(open(sys.argv[1]))['launcher_pid']",
            "now = sys.argv[3]",
            "row = {'session': sys.argv[4], 'owner': 'repo-owner:o/r', 'lane': 'o/r',",
            "       'pid': launcher, 'started': now, 'heartbeat': now}",
            'os.makedirs(os.path.dirname(sys.argv[2]), exist_ok=True)',
            "json.dump({'rows': [row], 'queue': [], 'last_prune': None},",
            "          open(sys.argv[2], 'w'))"])
        junior_state = session_path('SESSIONID', '.json').replace(
            'SESSIONID', '$FAKE_OPENCODE_SESSION')
        junior = f.write_script('junior.sh', [
            f'JUNIOR=$({f.q(f.agent_id)} show "$FAKE_OPENCODE_SESSION" | '
            "awk '$1==\"agent\"{print $2; exit}')",
            f'python3 -I {f.q(forger)} "{junior_state}" {f.q(forged_path)} {f.q(utc_now())} '
            '"$FAKE_OPENCODE_SESSION"',
            f.lane_start('o/r#7', '"$JUNIOR"', 'forged',
                       f'{f.unset} XDG_STATE_HOME={f.q(forged_home)}'),
            f.lane_start('o/r#7', 'none', 'junior'), f'touch {f.q(junior_done)}'])
        r = f.run('start', f.tmp, f.brief, '--parent', 'none', '--detach', '--pull-request',
                'o/r#3', FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_RUN=f'sh {f.q(junior)}',
                FAKE_OPENCODE_RUN_DONE=junior_done)
        junior_session = session_of_text(r.stdout)
        f.watched.append(junior_session)
        if junior_session:
            f.run('wait', junior_session, '--timeout', '30')
        expect('seat lane 9 --issue under a launcher that is not a seat is refused',
               (f.first('junior.code'), f.first('junior.err')), ('1', f.refusal))
        f.watched.append(session_of_text(f.text('forged.out')))
        expect('seat lane 15 a forged orchestrator state does not make a junior a seat',
               (f.first('forged.code'), f.first('forged.err')), ('1', f.refusal))


def selftest_seat_lanes_5(expect):
    """The parser, a timed-out seat, a gone seat, a signal and out-of-place words."""
    with selftest_seat_lanes_fixtures() as f:
        expect('seat lane 10 the parser refuses a malformed seat lane start',
               (f.parse_message('--issue', 'o/r#7'),
                f.parse_message_for('junior-engineer', '--issue', 'o/r#7', '--detach'),
                f.parse_message('--issue', 'o/r#7', '--pull-request', 'o/r#1'),
                f.parse_message('--issue', 'bad')),
               (None, '--issue needs --agent senior-engineer or --agent lane',
                '--issue names a seat lane; drop --pull-request, --repository and '
                '--session', "bad --issue 'bad'"))

        warm_done = os.path.join(f.tmp, 'warm.done')
        warm_seat = f.write_script('warm.sh', [
            f.seat_line, f.lane_start('o/t#9', '"$SEAT"', 'warm', f.unset),
            f'touch {f.q(warm_done)}'])
        began = time.monotonic()
        r = f.run('start', f.tmp, f.brief, '--agent', 'repo-owner', '--repository', 'o/t',
                '--parent', 'none', '--detach', FAKE_OPENCODE_SAY='done',
                FAKE_OPENCODE_RUN=f'sh {f.q(warm_seat)}',
                FAKE_OPENCODE_RUN_DONE=warm_done)
        warm_session = session_of_text(r.stdout)
        f.watched.append(warm_session)
        warm_lane = None
        if warm_session:
            give_up = time.monotonic() + 250
            while time.monotonic() < give_up:
                warm_lane = session_of_text(f.text('warm.out'))
                if warm_lane:
                    break
                time.sleep(0.05)
        measured = time.monotonic() - began
        f.watched.append(warm_lane)
        if warm_session:
            f.run('wait', warm_session, '--timeout', '300')
        expect('seat lane 20 a seat lane starts so its timeout can be timed',
               bool(warm_lane), True)
        timeout = min(300.0, max(5.0, measured * 1.5)) if warm_lane else 5.0
        for attempt in range(1, 4):
            timeout_done = os.path.join(f.tmp, f'timeout{attempt}.done')
            timeout_seat = f.write_script(f'timeout{attempt}.sh', [
                f.seat_line,
                f.lane_start(f'o/t#{attempt}', '"$SEAT"', f't{attempt}', f.unset),
                f'touch {f.q(timeout_done)}'])
            r = f.run('start', f.tmp, f.brief, '--agent', 'repo-owner', '--repository', 'o/t',
                    '--parent', 'none', '--detach', '--timeout', f'{timeout:.1f}',
                    FAKE_OPENCODE_PID_FILE=os.path.join(f.out, f'timeout{attempt}.pid'),
                    FAKE_OPENCODE_RUN=f'sh {f.q(timeout_seat)}',
                    FAKE_OPENCODE_RUN_DONE=timeout_done)
            timeout_session = session_of_text(r.stdout)
            f.watched.append(timeout_session)
            rw = (f.run('wait', timeout_session, '--timeout',
                        str(max(60, int(timeout) + 120)))
                  if timeout_session else None)
            t_lane = session_of_text(f.text(f't{attempt}.out'))
            f.watched.append(t_lane)
            lw = f.run('wait', t_lane, '--timeout', '300') if t_lane else None
            after = f.run('status')
            got = (rw.stdout.split('\n')[0] if rw else None,
                   any(line.startswith('Lane: ') and 'exit signal SIGTERM' in line
                       for line in (lw.stdout.split('\n') if lw else [])),
                   any(f'row {t_lane} ' in line for line in after.stdout.split('\n')))
            if t_lane is not None:
                break
            timeout = min(300.0, timeout * 2)
        expect('seat lane 11 a seat that times out stops its lane', got,
               (f'repo-owner {timeout_session} failed o/t', True, False))
        gone_state = os.path.join(f.tmp, 'gone-state.json')
        f.orchestrator.save_state(gone_state, {
            'rows': [{'session': 'ses_' + 'e' * 26, 'owner': 'repo-owner:o/r',
                      'lane': 'o/r', 'pid': 500, 'started': utc_now(),
                      'heartbeat': utc_now()}],
            'queue': [], 'last_prune': None})

        gone = 'ses_' + 'e' * 26
        expect('seat lane 13 a seat that is gone is refused',
               f.caller_message(['opencode', 'run', '--standalone', '--agent', 'repo-owner',
                               '--format', 'json', '--session', gone], gone_state),
               f.refusal)
        held = 'ses_' + 'f' * 26
        held_state = os.path.join(f.tmp, 'held-state.json')
        f.orchestrator.save_state(held_state, {
            'rows': [{'session': held, 'owner': 'repo-owner:o/r', 'lane': 'o/r',
                      'pid': 500, 'started': utc_now(), 'heartbeat': utc_now()}],
            'queue': [], 'last_prune': None})
        fd = take_lock(session_path(held, '.lock'))
        try:
            message = f.caller_message(['opencode', 'run', '--standalone', '--agent',
                                      'senior-engineer', '--format', 'json',
                                      '--session', held], held_state)
            other_seat = 'ses_' + 'd' * 26
            other_message = f.caller_message(
                ['opencode', 'run', '--standalone', '--agent', 'repo-owner', '--format',
                 'json', '--session', other_seat], held_state)
            placed = ['opencode', 'run', '--standalone', '--agent', 'senior-engineer',
                      '--format', 'json', '--session', held, '--title',
                      '--agent repo-owner --session ' + held]
            shell = ['sh', '-c', '--agent repo-owner --session ' + held]
            split = placed[:9] + ['--agent', 'repo-owner', '--session', held]
            split_shell = ['sh', '-c', '--agent', 'repo-owner', '--session', held]
            misplaced = tuple(f.caller_message(words, held_state)
                              for words in (placed, shell, split, split_shell))
        finally:
            os.close(fd)
        expect('seat lane 14 a launcher child that is not a seat is refused', message,
               f.refusal)
        expect('seat lane 17 a row of another session is refused', other_message, f.refusal)
        expect('seat lane 18 a seat\'s words out of place are refused', misplaced,
               (f.refusal,) * 4)
        signal_done = os.path.join(f.tmp, 'signal.done')
        signal_seat = f.write_script('signal.sh', [
            f.seat_line, f.pr_lane_start('o/s#2', '"$SEAT"', 'sg2', f.unset),
            f.lane_start('o/s#1', '"$SEAT"', 'sg1', f.unset),
            f'touch {f.q(signal_done)}'])
        r = f.run('start', f.tmp, f.brief, '--agent', 'repo-owner', '--repository', 'o/s',
                '--parent', 'none', '--detach',
                FAKE_OPENCODE_PID_FILE=os.path.join(f.out, 'signal.pid'),
                FAKE_OPENCODE_RUN=f'sh {f.q(signal_seat)}',
                FAKE_OPENCODE_RUN_DONE=signal_done)
        signal_session = session_of_text(r.stdout)
        f.watched.append(signal_session)
        s_lane = None
        give_up = time.monotonic() + 300
        while time.monotonic() < give_up:
            s_lane = session_of_text(f.text('sg1.out'))
            if s_lane:
                break
            time.sleep(0.1)
        f.watched.append(s_lane)
        s_pr_lane = session_of_text(f.text('sg2.out'))
        f.watched.append(s_pr_lane)
        seat_pid = f.launcher_of(signal_session)
        if seat_pid:
            os.kill(seat_pid, signal.SIGTERM)
        rw = f.run('wait', signal_session, '--timeout', '300') if signal_session else None
        lw = f.run('wait', s_lane, '--timeout', '300') if s_lane else None
        pr_wait = (f.run('wait', s_pr_lane, '--timeout', '300')
                   if s_pr_lane else None)
        after = f.run('status')
        expect('seat lane 16 a seat stopped by SIGTERM stops its lane',
               (rw.stdout.split('\n')[0] if rw else None,
                any(line.startswith('Lane: ') and 'exit signal SIGTERM' in line
                    for line in (lw.stdout.split('\n') if lw else [])),
                any(f'row {s_lane} ' in line for line in after.stdout.split('\n'))),
               (f'repo-owner {signal_session} failed o/s', True, False))
        expect('seat lane 19 a seat stopped by SIGTERM stops its lane on a pull request',
               (pr_wait.stdout.split('\n')[0] if pr_wait else None,
                any('exit signal SIGTERM' in line
                    for line in (pr_wait.stdout.split('\n') if pr_wait else [])),
                any(line.startswith(f'row {s_pr_lane} ')
                    for line in after.stdout.split('\n'))),
               (f'senior-engineer {s_pr_lane} failed o/s#2', True, False))


def selftest_nested_reviewers(expect):
    """A launched senior that starts its own pull-request-reviewer through the launcher (#294):
    the reviewer is a counted row owned by the senior, held to per_owner and never queued, held to
    the senior's own agent as parent, and refused to anyone that is not a launched senior. Each
    numbered case is one `expect`."""
    script = os.path.abspath(__file__)
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    q = shlex.quote
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR')
    previous = {name: os.environ.get(name) for name in names}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['XDG_CACHE_HOME'] = tmp
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write('plan-review of o/r#9: review the thing')
            policy = os.path.join(tmp, 'review-policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 1\ndisk_floor_gb = 0\n'
                        'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
                   and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
            env['OPENCODE_BIN'] = STAND_IN
            env['GIT_CEILING_DIRECTORIES'] = os.path.dirname(os.path.realpath(tmp))
            env['PATH'] = gh_stand_in(tmp) + os.pathsep + env.get('PATH', '')
            ids = load_agent_id()
            ledger = ids.default_ledger()
            other = ids.mint(ledger, None, 'opencode', handle='ses_nestedreviewerparent000000', model=FLASH,
                             agent_type=AGENT)
            out = os.path.join(tmp, 'out')
            os.makedirs(out)
            host = local_host()
            watched = []

            def run(*args, **extra):
                step_env = dict(env)
                step_env.update(extra)
                return subprocess.run([script, *args], env=step_env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=120)

            def text(name):
                try:
                    with open(os.path.join(out, name)) as f:
                        return f.read()
                except FileNotFoundError:
                    return ''

            def first(name):
                return text(name).split('\n')[0]

            def launcher_of(session):
                state = read_state(session_path(session, '.json')) if session else None
                return state['launcher_pid'] if state else None

            def mark(path):
                return q(os.path.join(out, path))

            def write_script(name, lines):
                path = os.path.join(tmp, name)
                with open(path, 'w') as f:
                    f.write('\n'.join(lines) + '\n')
                return path

            unset = 'env -u FAKE_OPENCODE_RUN -u FAKE_OPENCODE_SAY -u FAKE_OPENCODE_RUN_DONE'
            who = '"$FAKE_OPENCODE_SESSION"'
            self_line = (f"ME=$({q(agent_id)} show {who} | awk '$1==\"agent\"{{print $2; exit}}')")

            def nested(prefix, name, *words):
                return ' '.join([prefix, f'FAKE_OPENCODE_PID_FILE={mark(name + ".pid")}',
                                 q(script), *words])

            def reviewer_start(name, parent, prefix, *more):
                call = nested(prefix, name, 'start', q(tmp), q(brief), '--agent',
                              'pull-request-reviewer', '--parent', parent, *more)
                return (f'{call} > {mark(name + ".out")} 2> {mark(name + ".err")}; '
                        f'echo $? > {mark(name + ".code")}')

            def status(name):
                return f'{nested(unset, name + "-st", "status")} > {mark(name)} 2>&1'

            release = os.path.join(tmp, 'release')
            up = os.path.join(tmp, 'up')
            never = os.path.join(tmp, 'never')
            ready = os.path.join(tmp, 'ready')
            open(ready, 'w').close()
            inner = write_script('inner.sh', [
                status('inside'),
                reviewer_start('again', '"$FAKE_OPENCODE_PARENT"', unset)])
            held_run = (f'env FAKE_OPENCODE_SAY=held FAKE_OPENCODE_RUN_DONE={q(release)} '
                        f'FAKE_OPENCODE_PARENT="$ME" '
                        f'FAKE_OPENCODE_RUN="sh {q(inner)}; touch {q(up)}"')
            quick = (f'env FAKE_OPENCODE_SAY=done FAKE_OPENCODE_RUN_DONE={q(ready)} '
                     f'FAKE_OPENCODE_RUN=true')
            senior_done = os.path.join(tmp, 'senior.done')
            senior = write_script('senior.sh', [
                self_line, f'echo "$ME" > {mark("me")}',
                status('before'),
                f'( {reviewer_start("held", "$ME", held_run)} ) &',
                f'for i in $(seq 200); do [ -e {q(up)} ] && break; sleep 0.1; done',
                status('during'),
                reviewer_start('third', '"$ME"', quick),
                f'touch {q(release)}; wait',
                reviewer_start('after', '"$ME"', quick),
                reviewer_start('wrong', other, quick),
                reviewer_start('detached', '"$ME"', quick, '--detach'),
                status('end'),
                f'touch {q(senior_done)}'])
            junior_done = os.path.join(tmp, 'junior.done')
            junior = write_script('junior.sh', [
                self_line, reviewer_start('byjunior', '"$ME"', quick),
                f'touch {q(junior_done)}'])
            seat_done = os.path.join(tmp, 'seat.done')
            seat_call = nested(unset, 'secure', 'start', q(tmp), q(brief), '--agent',
                               'senior-engineer', '--model', CLAUDE_OPUS, '--parent', '"$SEAT"',
                               '--detach', '--issue', 'o/r#9')
            # the same seat again under a host that allows one Claude Code senior
            bounded = os.path.join(tmp, 'bounded-policy.toml')
            with open(policy, encoding='utf-8') as f, \
                    open(bounded, 'w', encoding='utf-8') as g:
                g.write(f.read().replace('[host]\n', '[host]\nclaude_seniors = 1\n'))
            forms = {'issue-detached': ('--detach', '--issue', 'o/r#9'),
                     'issue': ('--issue', 'o/r#9'),
                     'pull-detached': ('--detach', '--pull-request', "'o/r#9'"),
                     'pull': ('--pull-request', "'o/r#9'")}
            bounded_calls = []
            for name, form in forms.items():
                call = nested(f'{unset} AGENT_WORKFLOW_ORCHESTRATOR={q(bounded)}', name, 'start',
                              q(tmp), q(brief), '--agent', 'senior-engineer', '--model',
                              CLAUDE_OPUS, '--parent', '"$SEAT"', *form)
                bounded_calls.append(f'{call} > {mark(name + ".out")} 2> {mark(name + ".err")}; '
                                     f'echo $? > {mark(name + ".code")}')
            seat = write_script('seat.sh', [
                f"SEAT=$({q(agent_id)} show {who} | awk '$1==\"agent\"{{print $2; exit}}')",
                f'{seat_call} > {mark("secure.out")} 2> {mark("secure.err")}; '
                f'echo $? > {mark("secure.code")}', *bounded_calls, f'touch {q(seat_done)}'])
            shep_done = os.path.join(tmp, 'shep.done')
            # sessions that opencode's `subagent` tool started: opencode names the calling one in
            # OPENCODE_SESSION_ID, and the shell shares the launched session's process
            outside = ids.mint(ledger, None, 'opencode', handle='ses_nestedoutside', model=FLASH,
                               agent_type='senior-engineer')

            def minted(variable, handle, role):
                return (f'{variable}=$({q(agent_id)} new --parent "$ME" --harness opencode '
                        f'--handle {handle} --agent-type {role})')

            def calling(session):
                return f'{quick} OPENCODE_SESSION_ID={session}'

            shep = write_script('shep.sh', [
                self_line, f'echo "$ME" > {mark("shep.me")}',
                reviewer_start('byshep', '"$ME"', quick),
                reviewer_start('shepwrong', other, quick),
                minted('SUB', 'ses_nestedsenior', 'senior-engineer'),
                minted('SUBJUNIOR', 'ses_nestedjunior', AGENT),
                f'echo "$SUB" > {mark("sub.me")}',
                reviewer_start('subown', '"$SUB"', calling('ses_nestedsenior')),
                reviewer_start('subshep', '"$ME"', calling('ses_nestedsenior')),
                reviewer_start('shepown', '"$ME"', calling(who)),
                reviewer_start('shepsub', '"$SUB"', calling(who)),
                reviewer_start('juniorown', '"$SUBJUNIOR"', calling('ses_nestedjunior')),
                reviewer_start('juniorshep', '"$ME"', calling('ses_nestedjunior')),
                reviewer_start('outside', outside, calling('ses_nestedoutside')),
                reviewer_start('unknown', '"$ME"', calling('ses_nestedunknown')),
                f'touch {q(shep_done)}'])
            try:
                r = run('start', tmp, brief, '--agent', 'senior-engineer', '--parent', 'none',
                        '--detach', '--pull-request', 'o/r#3', FAKE_OPENCODE_SAY='done',
                        FAKE_OPENCODE_RUN=f'sh {q(senior)}',
                        FAKE_OPENCODE_RUN_DONE=senior_done)
                senior_session = session_of_text(r.stdout)
                watched.append(senior_session)
                rw = run('wait', senior_session, '--timeout', '60')
                expect('a senior that exits 0 without an Outcome line has ended',
                       (rw.returncode, rw.stdout.split('\n')[0]),
                       (0, f'senior-engineer {senior_session} ended o/r#3'))
                me = first('me')
                owner = f'opencode@{host}/{me}'
                during = text('during').split('\n')
                reviewer_rows = [line for line in during if ' agent=pull-request-reviewer ' in line
                                 or (f' owner={owner} ' in line and 'lane=' in line
                                     and not line.startswith(f'row {senior_session} '))]
                expect('nested reviewer 1 the reviewer is counted in status beside its senior',
                       (first('before'), first('during'), len(reviewer_rows)),
                       ('slots 1/4', 'slots 2/4', 1))
                expect('nested reviewer 2 the reviewer is owned by the senior',
                       any(f' owner={owner} ' in line and not line.startswith(
                           f'row {senior_session} ') for line in during), True)
                expect('nested reviewer 3 a second reviewer at per_owner is refused, not queued',
                       (first('third.code'), first('third.err'),
                        'queue 0' in text('during').split('\n')),
                       ('1', f'opencode_junior: not admitted (per_owner cap 1/1 for {owner}); '
                             f'script/review_wait run queues a plan or final reviewer, and any '
                             f'other is started again when a slot is free', True))
                expect('nested reviewer 4 a reviewer cannot start a reviewer',
                       first('again.code'), '1')
                expect('nested reviewer 5 the reviewer is gone when it ends',
                       (first('held.code'), first('after.code'), first('end')),
                       ('0', '0', 'slots 1/4'))
                expect('nested reviewer 6 another parent is refused',
                       (first('wrong.code'), first('wrong.err')),
                       ('1', f'opencode_junior: a reviewer needs --parent {me}, '
                             f"the caller's own agent"))
                expect('nested reviewer 7 a detached reviewer is refused',
                       (first('detached.code'), first('detached.err')),
                       ('1', f'opencode_junior: a {REVIEW_ROLE} started inside a lane session '
                             f'runs in the foreground with --parent; drop --detach and --session'))

                r = run('start', tmp, brief, '--agent', 'junior-engineer', '--parent', 'none',
                        '--detach', '--pull-request', 'o/r#3', FAKE_OPENCODE_SAY='done',
                        FAKE_OPENCODE_RUN=f'sh {q(junior)}',
                        FAKE_OPENCODE_RUN_DONE=junior_done)
                junior_session = session_of_text(r.stdout)
                watched.append(junior_session)
                if junior_session:
                    run('wait', junior_session, '--timeout', '30')
                r = run('start', tmp, brief, '--agent', 'repo-owner', '--repository', 'o/r',
                        '--parent', 'none', '--detach', FAKE_OPENCODE_SAY='done',
                        FAKE_OPENCODE_RUN=f'sh {q(seat)}', FAKE_OPENCODE_RUN_DONE=seat_done)
                seat_session = session_of_text(r.stdout)
                watched.append(seat_session)
                if seat_session:
                    run('wait', seat_session, '--timeout', '30')
                secure = session_of_text(text('secure.out'))
                watched.append(secure)
                no_detach = ('opencode_junior: --detach is refused inside a lane session: the '
                             'detached launcher dies with this tool call; launch the child from '
                             'the session that started this one')
                no_start = ('opencode_junior: start is refused inside a lane session: a session '
                            'the launcher started cannot start another')
                expect('nested reviewer 9 an owner seat cannot start a Claude senior',
                       (first('secure.code'), first('secure.err'), secure),
                       ('1', no_detach, None))
                started_by_seat = [session_of_text(text(name + '.out')) for name in forms]
                watched.extend(started_by_seat)
                expect('nested reviewer 9 nor at a bound of 1, from an issue or a pull request',
                       ([(first(name + '.code'), first(name + '.err')) for name in forms],
                        started_by_seat),
                       ([('1', no_detach), ('1', no_start)] * 2, [None] * 4))
                r = run('start', tmp, brief, '--agent', 'shepherd', '--parent', 'none',
                        '--detach', '--pull-request', 'o/r#3', FAKE_OPENCODE_SAY='done',
                        FAKE_OPENCODE_RUN=f'sh {q(shep)}', FAKE_OPENCODE_RUN_DONE=shep_done)
                shep_session = session_of_text(r.stdout)
                watched.append(shep_session)
                if shep_session:
                    run('wait', shep_session, '--timeout', '60')
                expect('nested reviewer 10 a launched shepherd starts a reviewer for its own agent',
                       (first('byshep.code'), first('shepwrong.code'), first('shepwrong.err')),
                       ('0', '1', f"opencode_junior: a reviewer needs --parent {first('shep.me')}, "
                                  f"the caller's own agent"))
                only_senior = (f'opencode_junior: --agent {REVIEW_ROLE} inside a lane session is '
                               f'allowed only to the senior-engineer, lane or shepherd that the '
                               f'launcher started, which waits for it')
                expect('nested reviewer 8 a junior may not start a reviewer',
                       (first('byjunior.code'), first('byjunior.err')), ('1', only_senior))

                def needs(agent):
                    return (f'opencode_junior: a reviewer needs --parent {agent}, '
                            f"the caller's own agent")

                def answer(name):
                    return first(name + '.code'), first(name + '.err')

                shep_me, sub_me = first('shep.me'), first('sub.me')
                records = ids.agents(ids.read_rows(ledger))
                expect('nested reviewer 11 a subagent senior starts a reviewer as its own child',
                       (first('subown.code'), [r['agent_type'] for r in records.values()
                                               if sub_me and r['parent'] == sub_me]),
                       ('0', [REVIEW_ROLE]))
                expect("nested reviewer 12 a subagent senior may not name the shepherd's agent",
                       answer('subshep'), ('1', needs(sub_me)))
                expect('nested reviewer 13 a shepherd names itself, not its subagent',
                       (first('shepown.code'), answer('shepsub')), ('0', ('1', needs(shep_me))))
                expect('nested reviewer 14 a subagent junior may not start a reviewer',
                       (answer('juniorown'), answer('juniorshep')), (('1', only_senior),) * 2)
                expect('nested reviewer 15 a session not under the launched one is refused',
                       (answer('outside'), answer('unknown')), (('1', needs('unknown')),) * 2)
            finally:
                for session in watched:
                    pid = launcher_of(session)
                    if isinstance(pid, int) and launcher_running(session):
                        with contextlib.suppress(ProcessLookupError, PermissionError):
                            os.kill(pid, signal.SIGKILL)
                for name in os.listdir(out):
                    if name.endswith('.pid'):
                        with open(os.path.join(out, name)) as f:
                            value = f.read().strip()
                        if value.isdigit() and alive(int(value)):
                            with contextlib.suppress(ProcessLookupError, PermissionError):
                                os.kill(int(value), signal.SIGKILL)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def capture(tmp):
    """The environment that has fake_opencode write down what it was given: `words` returns the
    words before `--`, the first paragraph of the prompt and `OPENCODE_CONFIG`, then forgets them.
    Name: provisional, minted 2026-12-24 (UTC)."""
    paths = [os.path.join(tmp, 'capture.' + name) for name in ('args', 'prompt', 'config', 'done')]
    args, prompt, config, done = map(shlex.quote, paths)
    env = {'FAKE_OPENCODE_EXPORT': '1', 'FAKE_OPENCODE_SAY': 'Outcome: done',
           'FAKE_OPENCODE_RUN': (f'ps -ww -o args= -p $PPID > {args}; '
                                 f'printf %s "$FAKE_OPENCODE_PROMPT" > {prompt}; '
                                 f'printf %s "${{OPENCODE_CONFIG-unset}}" > {config}; touch {done}'),
           'FAKE_OPENCODE_RUN_DONE': paths[3]}

    def words():
        found = []
        for path in paths:
            try:
                with open(path, encoding='utf-8') as f:
                    found.append(f.read())
                os.remove(path)
            except FileNotFoundError:
                found.append('')
        given = found[0].split()
        return (given[:given.index('--')] if '--' in given else given,
                found[1].split('\n\n')[0], found[2])

    return env, words


def model_word(words):
    """The word after `--model` in `words`, else None."""
    return words[words.index('--model') + 1] if '--model' in words else None


# Names: `selftest_routes_fixtures`, `selftest_host_routes_fixtures`, `selftest_routes_notes`,
# `selftest_routes_1` to `selftest_routes_15` and the parts `routes-1` to `routes-15` are
# provisional, minted 2026-12-30 (UTC) by lane/1002-fast-selftest-parts.
@contextlib.contextmanager
def selftest_routes_fixtures():
    """The fixtures of the routes cases: a worktree, a brief, a policy, and helpers that run the
    launcher against fake_opencode."""
    script = os.path.abspath(__file__)
    moved = 'gateway/deepseek-v4.1-flash'
    with tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, 'tree')
        os.mkdir(tree)
        brief = os.path.join(tmp, 'brief.md')
        with open(brief, 'w', encoding='utf-8') as f:
            f.write('plan-review of o/r#9: do the thing')
        policy = os.path.join(tmp, 'policy.toml')
        with open(policy, 'w', encoding='utf-8') as f:
            f.write('[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n\n'
                    '[remediate]\nprune_command = ""\n')
        given, words = capture(tmp)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
               and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                               'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')}
        env.update(given, OPENCODE_BIN=STAND_IN, XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                   XDG_STATE_HOME=os.path.join(tmp, 'state'),
                   XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                   XDG_DATA_HOME=os.path.join(tmp, 'data'), AGENT_WORKFLOW_ORCHESTRATOR=policy,
                   AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                   INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-installation-tokens.toml'),
                   GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(tmp)))
        ids = load_agent_id()
        sessions = os.path.join(env['XDG_CACHE_HOME'], 'agent_workflow', 'opencode', 'sessions')

        def state_file(session):
            return os.path.join(sessions, session + '.json')

        def run(*args, **extra):
            r = subprocess.run([script, *args], env=dict(env, **extra), text=True,
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            r.stderr = drop_no_limit_line(r.stderr)
            return r

        def session_with(row, state=None):
            """A session whose ledger row names `row` and whose state file, if any, `state`."""
            session = mint_session()
            ids.mint(env['AGENT_WORKFLOW_LEDGER'], None, 'opencode', handle=session, model=row,
                     agent_type=AGENT)
            if state is not None:
                write_state(state_file(session), {
                    'session': session, 'worktree': os.path.realpath(tree), 'agent': AGENT,
                    'model': state, 'runs': 1, 'status': 'ended', 'pull_request': 'o/r#1'})
            return session

        def continued(row, state=None, *flags):
            """`continue` of such a session: exit, the model in the words, the state's and the
            note's trailer, and stderr with the session written `S`."""
            session = session_with(row, state)
            r = run('continue', tree, session, brief, *flags)
            if '--detach' in flags:
                run('wait', session, '--timeout', '30')
            at, note, _ = words()
            stored = read_state(state_file(session))
            return (r.returncode, model_word(at), stored and stored['model'], note,
                    r.stderr.replace(session, 'S'))

        def plain(model):
            return trailer_note(trailer(model, BUILTIN_TRAILERS))

        line = (f'opencode_junior: S ran on {moved}, which has no trailer row here; it goes on '
                f'with {FLASH}\n')
        yield types.SimpleNamespace(
            script=script, moved=moved, tmp=tmp, tree=tree, brief=brief, policy=policy, env=env,
            ids=ids, sessions=sessions, state_file=state_file, run=run,
            session_with=session_with, continued=continued, plain=plain, line=line)


def selftest_routes_1(expect):
    """The detached and foreground continues of the old routes cases."""
    with selftest_routes_fixtures() as f:
        for label, flags in (('detached', ('--detach',)), ('foreground', ())):
            expect(f'routes: a {label} continue after the host\'s routes are gone',
                   f.continued(f.moved, f.moved, *flags),
                   (0, FLASH, FLASH, f.plain(FLASH), f.line))
            expect(f'routes: a {label} continue of a recorded model with a row says nothing',
                   f.continued(FLASH, FLASH_EARLIER, *flags),
                   (0, FLASH_EARLIER, FLASH_EARLIER, f.plain(FLASH_EARLIER), ''))


def selftest_routes_2(expect):
    """The foreground continues of the old routes cases: ledger row, state, --model and Opus."""
    with selftest_routes_fixtures() as f:
        expect('routes: a foreground continue runs on the ledger row\'s model (#557)',
               f.continued(FLASH_EARLIER),
               (0, FLASH_EARLIER, None, f.plain(FLASH_EARLIER), ''))
        expect('routes: a foreground continue reads the state before the ledger row',
               f.continued(FLASH, FLASH_EARLIER)[:4],
               (0, FLASH_EARLIER, FLASH_EARLIER, f.plain(FLASH_EARLIER)))
        expect('routes: a foreground continue with --model',
               f.continued(FLASH, FLASH, '--model', FLASH_EARLIER),
               (0, FLASH_EARLIER, FLASH_EARLIER, f.plain(FLASH_EARLIER), ''))
        expect('routes: a continue with --model after the host\'s routes are gone says nothing',
               f.continued(f.moved, f.moved, '--model', FLASH),
               (0, FLASH, FLASH, f.plain(FLASH), ''))
        got = f.continued(CLAUDE_OPUS, CLAUDE_OPUS)
        expect('routes: a foreground continue of a Claude Opus session is refused',
               (*got[:4], got[4].split('\n')[0]),
               (1, None, CLAUDE_OPUS, '',
                'opencode_junior: a Claude Code session is not continued; start a new one'))


@contextlib.contextmanager
def selftest_host_routes_fixtures():
    """A host's two files, a worktree and a brief, and helpers that run the launcher against
    fake_opencode."""
    moved = 'gateway/deepseek-v4.1-flash'
    shipped = resolve_models(env={})[0]
    with tempfile.TemporaryDirectory() as tmp:
        tree, folder, copy = (os.path.join(tmp, name) for name in ('tree', 'gateway', 'copy'))
        os.mkdir(tree)
        os.mkdir(folder)
        brief = os.path.join(tmp, 'brief.md')
        policy = os.path.join(tmp, 'policy.toml')
        route, settings = (os.path.join(folder, name)
                           for name in ('opencode.json', 'repo-owner.toml'))

        def write(path, text):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)

        write(brief, 'plan-review of o/r#9: do the thing')
        write(policy, '[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n'
                      '[remediate]\nprune_command = ""\n')
        model = {'name': 'DeepSeek V4.1 Flash',
                 'capabilities': {'tools': True, 'input': ['text'], 'output': ['text']},
                 'limit': {'context': 1000000, 'output': 65536}}
        document = {'providers': {'gateway': {
            'name': 'gateway', 'package': ROUTE_FILE_PACKAGE,
            'settings': {'baseURL': 'http://127.0.0.1:9/v1', 'apiKey': f'{{file:{folder}/key}}'},
            'compatibility': {'reasoningField': 'reasoning_content',
                              'maxTokensField': 'max_tokens'},
            'models': {'deepseek-v4.1-flash': model}}},
            'agents': {'junior-engineer': {'model': moved}}}
        step1 = (f'[models.routes]\njunior-engineer = "{moved}"\n\n'
                 f'[models.trailers."{moved}"]\nname = "DeepSeek V4.1 Flash"\n'
                 'address = "noreply@deepseek.com"\nsnapshot = "1214"\n')
        write(route + '.step1', json.dumps(document))
        document['agents']['repo-owner'] = {'model': moved}
        write(route + '.step2', json.dumps(document))
        write(settings + '.step1', step1)
        write(settings + '.step2',
              step1.replace('[models.routes]\n', f'[models.routes]\nrepo-owner = "{moved}"\n'))
        lines = ''.join(f'{role} = "{moved}"\n' for role in ROLES)
        write(route + '.step3',
              json.dumps(dict(document, agents={role: {'model': moved} for role in ROLES})))
        write(settings + '.step3', step1.replace(f'junior-engineer = "{moved}"\n', lines))

        def use(path, step):
            """Put the kept copy of `path` in use, by the runbook's own command."""
            name = os.path.basename(path)
            subprocess.run(['sh', '-c', f'cp {name}.step{step} {name}.new && mv {name}.new {name}'],
                           cwd=folder, check=True)

        use(route, 1)
        use(settings, 1)
        given, words = capture(tmp)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
               and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                               'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')}
        env.update(given, OPENCODE_BIN=STAND_IN, AGENT_WORKFLOW_ORCHESTRATOR=policy,
                   AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                   INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-installation-tokens.toml'),
                   GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(tmp)),
                   **{f'XDG_{kind}_HOME': os.path.join(tmp, kind.lower())
                      for kind in ('CACHE', 'STATE', 'CONFIG', 'DATA')})
        env['PATH'] = gh_stand_in(tmp) + os.pathsep + env.get('PATH', '')
        both = {'OPENCODE_CONFIG': route, 'REPO_OWNER_CONFIG': settings}
        ids = load_agent_id()
        sessions = os.path.join(env['XDG_CACHE_HOME'], 'agent_workflow', 'opencode', 'sessions')

        def run(*args, script=os.path.abspath(__file__), **extra):
            r = subprocess.run([script, *args], env=dict(env, **extra), text=True,
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            r.stderr = drop_no_limit_line(r.stderr)
            return r

        def seen(session):
            """What opencode was given for `session`, and what the ledger and the state say."""
            at, note, config = words()
            row = next((row for row in ids.read_rows(env['AGENT_WORKFLOW_LEDGER'])
                        if row.get('handle') == session), {})
            state = read_state(os.path.join(sessions, session + '.json'))
            return (at[at.index('run'):] if 'run' in at else at, note, config,
                    row.get('model'), state and state['model'], row.get('agent'))

        def start(expect, label, role, want, replaces=False, flags=(), files=None):
            """`start` of `role`, which must run on `want` everywhere."""
            detached = ('--detach', '--pull-request', 'o/r#1') if '--detach' in flags else ()
            named = ('--model', want) if '--model' in flags else ()
            r = run('start', tree, brief, '--parent', 'none', '--agent', role, '--title', 't',
                    *detached, *named, **(files or {}))
            session = session_of_text(r.stdout) or 'none'
            if detached:
                run('wait', session, '--timeout', '30')
            at, note, config, row, state, agent = seen(session)
            line = 'DeepSeek V4.1 Flash ' + (want[-4:] if want != moved else '1214')
            notes = ([read_only_note(role)] if read_only(role) else
                     [owner_note(local_host(), agent),
                      trailer_note(f'Co-Authored-By: {line} <noreply@deepseek.com>', replaces),
                      SCRATCH_NOTE])
            expect(f'routes: {label}: {role}',
                   (r.returncode, at, note, config.endswith('.route.json') if files else config,
                    row, state),
                   (0, ['run', '--standalone', '--agent', role, '--format', 'json', '--session',
                        session, '--title', 't', '--model', want],
                    '\n'.join([ids.brief_line(agent or 'none', None), *notes]),
                    True if files else 'unset',
                    want, want if detached else None))

        note = 'Launcher note (script/opencode_junior): '
        signed = (note + 'sign every commit with exactly this trailer, as its last line: '
                  'Co-Authored-By: DeepSeek V4.1 Flash {} <noreply@deepseek.com>. A brief written '
                  'before nifeos/agent_workflow#621 names DeepSeek V4.1 Flash 1017: this trailer '
                  'replaces that one, in NIFE_CLAIM_MODEL too, and that difference is no reason '
                  'to stop. If your brief names any other, stop and report the difference.')
        yield types.SimpleNamespace(
            moved=moved, shipped=shipped, owner_route=shipped['repo-owner'], tmp=tmp, tree=tree,
            folder=folder, copy=copy, brief=brief, policy=policy, route=route, settings=settings,
            write=write, use=use, env=env, both=both, ids=ids, sessions=sessions, run=run,
            seen=seen, start=start, words=words, note=note, signed=signed)


def selftest_routes_notes(expect, f, roles):
    """The notes and starts of each role in `roles`."""
    for role in roles:
        owner = (f.note + "your own owner string is opencode@h/a. The lane's owner is the one "
                 'your brief names; use your own string only where the brief tells you to take '
                 'a lane.')
        trailing = f.signed.format(f.shipped[role][-4:])
        only = (f.note + f'you run as {role}, a read-only role: you hold no edit and no shell, '
                'so you write no file, commit nothing and push nothing. Your last message is '
                'your report.')
        expect(f'routes: the notes of {role} are the same text',
               (launcher_notes(role, 'h', 'a', f'Co-Authored-By: DeepSeek V4.1 Flash '
                               f'{f.shipped[role][-4:]} <noreply@deepseek.com>', f.shipped[role]),
                continue_message(f.shipped[role], 'm', role)),
               ([only] if read_only(role) else [owner, trailing, SCRATCH_NOTE],
                (only if read_only(role) else trailing) + '\n\nm'))
        f.start(expect, 'no variable', role, f.shipped[role], flags=('--detach',))
        f.start(expect, 'no variable, --model', role, FLASH_EARLIER,
                flags=('--detach', '--model'))


def selftest_routes_3(expect):
    """The notes and starts of junior-engineer and research-gatherer."""
    with selftest_host_routes_fixtures() as f:
        selftest_routes_notes(expect, f, ('junior-engineer', 'research-gatherer'))


def selftest_routes_4(expect):
    """The notes and starts of senior-engineer and technical-writer."""
    with selftest_host_routes_fixtures() as f:
        selftest_routes_notes(expect, f, ('senior-engineer', 'technical-writer'))


def selftest_routes_5(expect):
    """The notes and starts of lane and shepherd."""
    with selftest_host_routes_fixtures() as f:
        selftest_routes_notes(expect, f, ('lane', 'shepherd'))


def selftest_routes_6(expect):
    """The notes and starts of pull-request-reviewer, repo-owner and issue-triager."""
    with selftest_host_routes_fixtures() as f:
        selftest_routes_notes(expect, f, ('pull-request-reviewer', 'repo-owner',
                                          'issue-triager'))


def selftest_routes_7(expect):
    """Every startable role is named, and the notes and starts of organization-steward."""
    with selftest_host_routes_fixtures() as f:
        # A new role also goes into one of `routes-3` to `routes-7` and one of `routes-9` to
        # `routes-11`.
        expect('routes: the parts name every role that can be started',
               sorted(role for role in ROLES if ROLES[role]['mode'] in ('primary', 'all')),
               ['issue-triager', 'junior-engineer', 'lane', 'organization-steward',
                'pull-request-reviewer', 'repo-owner', 'research-gatherer', 'senior-engineer',
                'shepherd', 'technical-writer'])
        selftest_routes_notes(expect, f, ('organization-steward',))


def selftest_routes_8(expect):
    """The replacing note, the moved-role starts and the role that did not move."""
    with selftest_host_routes_fixtures() as f:
        expect('routes: the replacing note', trailer_note('T', True),
               f.note + 'sign every commit with exactly this trailer, as its last line: T. This '
               'host runs your role on another model than the shipped one, so this trailer '
               'replaces the one that your brief names: that difference is no reason to stop. The '
               'same holds for NIFE_CLAIM_MODEL: give it the name and address of this trailer.')
        for flags in ((), ('--detach',)):
            f.start(expect, f'a moved role {flags}', AGENT, f.moved, replaces=True, flags=flags,
                    files=f.both)
        f.start(expect, 'a role that did not move', 'technical-writer', FLASH, files=f.both)
        f.start(expect, 'a moved role, --model', AGENT, FLASH, flags=('--model',), files=f.both)


def selftest_routes_9(expect):
    """Every role moved: junior-engineer, research-gatherer and senior-engineer."""
    with selftest_host_routes_fixtures() as f:
        f.use(f.route, 3)
        f.use(f.settings, 3)
        for role in ('junior-engineer', 'research-gatherer', 'senior-engineer'):
            f.start(expect, 'every role moved', role, f.moved, replaces=True, flags=('--detach',),
                    files=f.both)


def selftest_routes_10(expect):
    """Every role moved: lane, shepherd and technical-writer."""
    with selftest_host_routes_fixtures() as f:
        f.use(f.route, 3)
        f.use(f.settings, 3)
        for role in ('lane', 'shepherd', 'technical-writer'):
            f.start(expect, 'every role moved', role, f.moved, replaces=True, flags=('--detach',),
                    files=f.both)


def selftest_routes_11(expect):
    """Every role moved: pull-request-reviewer, organization-steward, repo-owner and
    issue-triager."""
    with selftest_host_routes_fixtures() as f:
        f.use(f.route, 3)
        f.use(f.settings, 3)
        for role in ('pull-request-reviewer', 'organization-steward', 'repo-owner',
                     'issue-triager'):
            f.start(expect, 'every role moved', role, f.moved, replaces=True, flags=('--detach',),
                    files=f.both)


def selftest_routes_12(expect):
    """Continues of sessions that began on the shipped or host route, and a queued start."""
    with selftest_host_routes_fixtures() as f:
        session = mint_session()
        f.ids.mint(f.env['AGENT_WORKFLOW_LEDGER'], None, 'opencode', handle=session, model=FLASH,
                   agent_type=AGENT)
        write_state(os.path.join(f.sessions, session + '.json'),
                    {'session': session, 'worktree': os.path.realpath(f.tree), 'agent': AGENT,
                     'model': FLASH, 'runs': 1, 'status': 'ended', 'pull_request': 'o/r#1'})
        f.run('continue', f.tree, session, f.brief, '--detach', **f.both)
        f.run('wait', session, '--timeout', '30')
        at, told = f.seen(session)[:2]
        expect('routes: a continue of a session that began on the shipped route stays there',
               (model_word(at), told), (FLASH, trailer_note(trailer(FLASH))))

        for flags in (('--detach',), ()):
            write_state(os.path.join(f.sessions, session + '.json'),
                        {'session': session, 'worktree': os.path.realpath(f.tree),
                         'agent': AGENT, 'model': f.moved, 'runs': 1, 'status': 'ended',
                         'pull_request': 'o/r#1'})
            f.run('continue', f.tree, session, f.brief, *flags, **f.both)
            if flags:
                f.run('wait', session, '--timeout', '30')
            at, told = f.seen(session)[:2]
            expect(f'routes: a continue of a session on the host\'s route {flags}',
                   (model_word(at), told),
                   (f.moved, trailer_note('Co-Authored-By: DeepSeek V4.1 Flash 1214 '
                                          '<noreply@deepseek.com>', True)))

        orchestrator = load_orchestrator()
        state_path = os.path.join(f.env['XDG_STATE_HOME'], 'agent_workflow', 'orchestrator.json')
        held = mint_session()
        orchestrator.admit(dict(orchestrator.load_policy(), slots=1), state_path, {}, held, 'none',
                           'lane', pid=os.getpid())
        f.write(f.policy + '.one', '[host]\nhelpers_per_slot = 0\nslots = 1\nper_owner = 1\ndisk_floor_gb = 0\n')
        queued = f.run('start', f.tree, f.brief, '--parent', 'none',
                       AGENT_WORKFLOW_ORCHESTRATOR=f.policy + '.one', **f.both)
        orchestrator.release(held, state_path)
        drained = f.run('drain')
        at = f.words()[0]
        expect('routes: a queued start takes the route in effect when it is let go',
               (queued.stdout.startswith('orchestrator: queued '), drained.returncode,
                model_word(at)), (True, 0, FLASH))


def selftest_routes_13(expect):
    """`check`, `agent`, the absent repo-owner file and the two step-2 cases."""
    with selftest_host_routes_fixtures() as f:
        shutil.copytree(ROOT, f.copy, ignore=shutil.ignore_patterns('.git', '__pycache__'))

        def contents():
            found = {}
            for where, _folders, names in os.walk(f.copy):
                for name in names:
                    with open(os.path.join(where, name), 'rb') as held:
                        found[os.path.join(where, name)] = held.read()
            return found

        before = contents()
        copied = os.path.join(f.copy, 'script', 'opencode_junior')
        checked, written = (f.run(word, script=copied, PYTHONDONTWRITEBYTECODE='1', **f.both)
                            for word in ('check', 'agent'))
        expect('routes: check and agent use the shipped routes',
               (checked.returncode, checked.stdout, written.returncode, contents() == before),
               (0, 'opencode_junior: clean\n', 0, True))
        absent = os.path.join(f.tmp, 'absent.toml')
        ran = [f.run(*args, REPO_OWNER_CONFIG=absent) for args in
               (('check',), ('start', f.tree, f.brief, '--parent', 'none'), ('status',))]
        expect('routes: an absent repo-owner file is refused, though not by check',
               ([r.returncode for r in ran], [absent in r.stderr for r in ran], f.words()[0]),
               ([0, 1, 1], [False, True, True], []))
        loader = load_repo_config()
        one, none = loader.load(env={'REPO_OWNER_CONFIG': f.settings}), loader.load(env={})
        expect('routes: the repo-owner file of step 1 changes the models alone',
               [key for key in one if one[key] != none[key]], ['models'])

        for label, steps, want in (('the route file alone', (2, 1), f.owner_route),
                                   ('the repo-owner file alone', (1, 2), f.moved)):
            f.use(f.route, steps[0])
            f.use(f.settings, steps[1])
            r = f.run('start', f.tree, f.brief, '--parent', 'none', '--agent', 'repo-owner',
                      **f.both)
            expect(f'routes: step 2 in {label}', (r.returncode, model_word(f.words()[0])),
                   (0, want))


def selftest_routes_14(expect):
    """Both steps and both undos of the runbook for repo-owner."""
    with selftest_host_routes_fixtures() as f:
        for position, step, order in (
                (1, 1, (f.route, f.settings)), (2, 2, (f.route, f.settings)),
                (3, 1, (f.settings, f.route)), (4, 2, (f.route, f.settings)),
                (5, 1, (f.settings, f.route))):
            for path in order:
                f.use(path, step)
            r = f.run('start', f.tree, f.brief, '--parent', 'none', '--agent', 'repo-owner',
                      **f.both)
            expect(f'routes: both steps and both undos of the runbook: {position} repo-owner',
                   (r.returncode, model_word(f.words()[0])),
                   (0, f.owner_route if position in (1, 3, 5) else f.moved))


def selftest_routes_15(expect):
    """Both steps and both undos of the runbook for junior-engineer, and the cost of a run."""
    with selftest_host_routes_fixtures() as f:
        for position, step, order in (
                (1, 1, (f.route, f.settings)), (2, 2, (f.route, f.settings)),
                (3, 1, (f.settings, f.route)), (4, 2, (f.route, f.settings)),
                (5, 1, (f.settings, f.route))):
            for path in order:
                f.use(path, step)
            r = f.run('start', f.tree, f.brief, '--parent', 'none', '--agent', AGENT, **f.both)
            expect(f'routes: both steps and both undos of the runbook: {position} junior-engineer',
                   (r.returncode, model_word(f.words()[0])), (0, f.moved))

        info = {'tokens': {'input': 1, 'output': 0, 'reasoning': 0,
                           'cache': {'read': 0, 'write': 0}}}
        idle = {'tokens': dict(info['tokens'], input=0)}
        costs = []
        none, cache = idle['tokens'], idle['tokens']['cache']
        alone = [dict(none, **{count: 1}) for count in ('input', 'output', 'reasoning')]
        alone += [dict(none, cache=dict(cache, **{count: 1})) for count in ('read', 'write')]
        for found in (dict(info, cost=0), dict(info, cost=0.25), info, dict(idle, cost=0),
                      *({'tokens': tokens, 'cost': 0} for tokens in alone)):
            text = summary([{'sessionID': 's'}], 0, '/l.jsonl', found, '/none')[0]
            costs.append(next(line for line in text.split('\n') if line.startswith('cost ')))
        expect('routes: the cost of a run with and without a price', costs,
               ['cost unknown', 'cost 0.25', 'cost unknown', 'cost 0', *['cost unknown'] * 5])


# Names: selftest_hand_off_fixtures, selftest_hand_off_1 to selftest_hand_off_12 and the
# parts hand-off-1 to hand-off-12 are provisional, minted 2026-12-30 (UTC) by
# lane/1048-hand-off-sonnet-parts.
@contextlib.contextmanager
def selftest_hand_off_fixtures():
    """The fixtures of the hand-off cases: a worktree, a brief, a policy, a stand-in gh,
    and helpers that run the launcher."""
    script = os.path.abspath(__file__)
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    q = shlex.quote
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR')
    previous = {name: os.environ.get(name) for name in names}
    watched = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['XDG_CACHE_HOME'] = tmp
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            policy = os.path.join(tmp, 'policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 9\nper_owner = 9\ndisk_floor_gb = 0\n'
                        'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            tree = os.path.join(tmp, 'tree')
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
                   and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
            env['OPENCODE_BIN'] = STAND_IN
            env['FAKE_OPENCODE_EXPORT'] = '1'
            env['FAKE_OPENCODE_EXPORT_DIRECTORY'] = tree
            env['FAKE_OPENCODE_PID_FILE'] = os.path.join(tmp, 'pid')
            answer = os.path.join(tmp, 'answer.json')
            opened = os.path.join(tmp, 'opened.json')
            broken = os.path.join(tmp, 'broken')
            bindir = os.path.join(tmp, 'bin')
            os.mkdir(bindir)
            with open(os.path.join(bindir, 'gh'), 'w') as f:
                f.write(f'#!/bin/sh\n'
                        f'if [ "$1" = api ]; then\n'
                        f'  case "$2" in\n'
                        f'    repos/*/issues/*) ;;\n'
                        f'    repos/*/*) printf \'%s\\n\' \'{{"private": false}}\'; exit 0;;\n'
                        f'  esac\n'
                        f'fi\n'
                        f'if [ "$1 $2" = "api graphql" ]; then\n'
                        f'  if [ -f {q(opened)} ]; then exec cat {q(opened)}; else exit 1; fi\n'
                        f'fi\n'
                        f'if [ -f {q(broken)} ]; then cat {q(broken)} >&2; exit 1; fi\n'
                        f'exec cat {q(answer)}\n')
            os.chmod(os.path.join(bindir, 'gh'), 0o755)
            env['PATH'] = bindir + os.pathsep + env['PATH']

            def breaks(text):
                """`gh pr view` fails with `text` until `breaks(None)`."""
                if text is None:
                    os.unlink(broken)
                    return
                with open(broken, 'w', encoding='utf-8') as f:
                    f.write(text + '\n')

            def answers(owner, state='OPEN'):
                with open(answer, 'w') as f:
                    json.dump({'state': state,
                               'body': f'**Lane:** `lane/x` · **Owner:** `{owner}` since t\n'}, f)

            for words in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, 'remote', 'add', 'origin', 'git@github.com:O/r.git'],
                          ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=env, check=True, capture_output=True)
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write('plan-review of o/r#9: carry it out')
            ids = load_agent_id()
            stranger = mint_session()
            ids.mint(ids.default_ledger(), None, 'opencode', handle=stranger, model=FLASH,
                     agent_type=AGENT)

            def run(*args, **extra):
                return subprocess.run([script, *args], env=dict(env, **extra), text=True,
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=120)

            def read(name):
                try:
                    with open(os.path.join(tmp, name)) as f:
                        return f.read().strip()
                except FileNotFoundError:
                    return ''

            def result(name):
                said = read(name + '.err') or read(name + '.out')
                return read(name + '.code'), said.split('\n')[0]

            def call(name, *words):
                at = q(os.path.join(tmp, name))
                return (f'env -u FAKE_OPENCODE_RUN {q(script)} {" ".join(words)} > {at}.out '
                        f'2> {at}.err; echo $? > {at}.code')

            def inside(role, name, lines, wait=True, parent='none'):
                """Run `lines` as the tool call of a launched `role`, and wait for its end; with
                `wait` false, return the session before its lines have run."""
                path, done = os.path.join(tmp, name + '.sh'), os.path.join(tmp, name + '.done')
                with open(path, 'w') as f:
                    f.write('\n'.join([
                        f"ME=$({q(agent_id)} show $FAKE_OPENCODE_SESSION"
                        " | awk '$1==\"agent\"{print $2; exit}')", *lines,
                        f'touch {q(done)}']) + '\n')
                r = run('start', tree, brief, '--agent', role, '--parent', parent, '--detach',
                        '--pull-request', 'o/r#3', FAKE_OPENCODE_SAY='done',
                        FAKE_OPENCODE_RUN=f'sh {q(path)}', FAKE_OPENCODE_RUN_DONE=done)
                session = session_of_text(r.stdout)
                if session is None:
                    raise RuntimeError(f'{name}: start exited {r.returncode}: '
                                       + r.stderr.split('\n')[0])
                watched.append(session)
                if wait:
                    r = run('wait', session, '--timeout', '60')
                    if r.returncode != 0:
                        raise RuntimeError(f'{name}: wait exited {r.returncode}: '
                                           + (r.stderr or r.stdout).split('\n')[0])
                return session

            def offer(session, pull_request='o/r#3', where=tree):
                return ('hand-off', q(where), q(brief), '--session', session, '--pull-request',
                        q(pull_request))

            writer = os.path.join(tmp, 'opened_answer.py')
            with open(writer, 'w', encoding='utf-8') as f:
                f.write('import json, sys\n'
                        'template, output = sys.argv[1:3]\n'
                        'text = open(template, encoding="utf-8").read()\n'
                        'for pair in sys.argv[3:]:\n'
                        '    key, sep, value = pair.partition("=")\n'
                        '    if sep:\n'
                        '        text = text.replace("@" + key + "@", value)\n'
                        'json.loads(text)\n'
                        'open(output, "w", encoding="utf-8").write(text)\n')

            def owner_line(owner, backticks=True):
                shown = f'`{owner}`' if backticks else owner
                return (f'**Lane:** `lane/x` · **Owner:** {shown} since '
                        '2026-12-24T00:00:00Z\n')

            def opened_answer(body, nodes=(), total=None, state='OPEN', created='@NOW@',
                              fork=False, head='lane/x'):
                return {'data': {'repository': {'pullRequest': {
                    'state': state, 'createdAt': created, 'isCrossRepository': fork,
                    'headRefName': head, 'body': body,
                    'userContentEdits': {
                        'totalCount': len(nodes) if total is None else total,
                        'nodes': [{'editedAt': at, 'diff': diff} for at, diff in nodes]}}}}}

            templates = [0]

            def template_of(answer):
                templates[0] += 1
                path = os.path.join(tmp, f'opened-{templates[0]}.json')
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(answer, f)
                return path

            def put_opened(answer, values=()):
                text = json.dumps(answer)
                for key, value in values:
                    text = text.replace('@' + key + '@', value)
                with open(opened, 'w', encoding='utf-8') as f:
                    f.write(text)

            def open_line(template, extra=()):
                pairs = ['ME="$ME"', 'J="$J"', 'JA="$JA"',
                         'SESSION="$FAKE_OPENCODE_SESSION"',
                         'NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"', *extra]
                return (f'python3 -I {q(writer)} {q(template)} {q(opened)} '
                        + ' '.join(pairs))

            def mint_at(name):
                return (f'J=$({q(script)} mint --parent "$ME" | '
                        f'awk \'$1=="session"{{print $2}}\'); '
                        f'JA=$({q(agent_id)} show "$J" | '
                        f'awk \'$1=="agent"{{print $2; exit}}\'); '
                        f'echo "$J" > {q(os.path.join(tmp, name))}')

            stranger_owner = f"opencode@{local_host()}/{agent_of_session(stranger)}"
            put_opened(opened_answer(owner_line(stranger_owner),
                                     created='2999-01-01T00:00:00Z'))
            said = {'FAKE_OPENCODE_SAY': 'done'}

            def mint_as(name):
                return (f'J=$({q(script)} mint --parent $ME | awk \'$1=="session"{{print $2}}\'); '
                        f'echo $J > {q(tmp)}/{name}')

            answers('none')
            # the state of a session on an issue names the issue and no pull request, and that of a
            # seat lane names its seat too. The new state replaces the file in one step: `wait` reads
            # the file at any moment, and one it finds empty ends it (#674).
            def on_issue(seat=None):
                code = ('import json, os, sys; p = sys.argv[1]; s = json.load(open(p)); '
                        f's.update(pull_request=None, issue="o/r#9", seat_session={seat!r}); '
                        'f = open(p + ".new", "w"); json.dump(s, f); f.close(); '
                        'os.replace(p + ".new", p)')
                return (f'python3 -I -c {q(code)} '
                        f'{q(session_path("", ""))}$FAKE_OPENCODE_SESSION.json')
            orchestrator = load_orchestrator()
            orchestrator_pass = load_beside(
                'orchestrator_pass', os.path.join(ROOT, 'script', 'orchestrator_pass.py'))
            yield types.SimpleNamespace(
                script=script, agent_id=agent_id, q=q, tmp=tmp, policy=policy, tree=tree,
                env=env, answer=answer, opened=opened, broken=broken, bindir=bindir,
                brief=brief, ids=ids, stranger=stranger, run=run, read=read,
                result=result, call=call, inside=inside, offer=offer, writer=writer,
                owner_line=owner_line, opened_answer=opened_answer,
                template_of=template_of, put_opened=put_opened, open_line=open_line,
                mint_at=mint_at, mint_as=mint_as, breaks=breaks, answers=answers,
                stranger_owner=stranger_owner, said=said, watched=watched,
                on_issue=on_issue, orchestrator=orchestrator,
                orchestrator_pass=orchestrator_pass)
    finally:
        for session in watched:
            state = read_state(session_path(session, '.json')) if session else None
            pid = state['launcher_pid'] if state else None
            if isinstance(pid, int) and launcher_running(session):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGKILL)
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_hand_off_1(expect):
    """The first hand-off cases: a launched senior records its junior, and each refusal."""
    with selftest_hand_off_fixtures() as f:
        f.inside('senior-engineer', 'senior', [
            f.mint_as('junior'), f.call('first', *f.offer('$J')), f.call('second', *f.offer('$J')),
            f.call('status', 'status'), f.call('nested', 'junior-start', '$J'),
            f.call('stranger', *f.offer(f.stranger)), f.call('other', *f.offer('$J', 'o/r#4')),
            f.call('nogit', *f.offer('$J', where=f.tmp))])
        junior = f.read('junior')
        f.watched.append(junior)
        owner = f"opencode@{local_host()}/{agent_of_session(junior)}"
        f.answers(owner)
        expect('hand-off 1 a launched senior records its junior and prints the wait line',
               f.result('first'), ('0', f'WAITING junior-start {junior} on o/r#3'))
        expect('hand-off 2 a second hand-off of one session is refused', f.result('second'),
               ('1', f'opencode_junior: session {junior} is already handed off'))
        expect('hand-off 3 status names the waiting hand-off',
               any(line.startswith(f'hand-off {junior} owner={owner} pull_request=o/r#3 '
                                   'kind=start ')
                   for line in f.read('status.out').split('\n')), True)
        expect('hand-off 4 junior-start is refused inside a lane session', f.result('nested'),
               ('1', 'opencode_junior: junior-start is refused inside a lane session: a '
                     'session the launcher started cannot start another; put its WAITING '
                     'junior-start line in the report'))
        expect('hand-off 5 a junior minted elsewhere is refused', f.result('stranger'),
               ('1', f'opencode_junior: session {f.stranger} was not minted under this session'))
        expect('hand-off 6 another pull request is refused', f.result('other'),
               ('1', 'opencode_junior: this session works on o/r#3, not o/r#4, and did not '
                     'open o/r#4'))
        expect('hand-off 7 a directory that is no worktree is refused', f.result('nogit'),
               ('1', f'opencode_junior: {f.tmp} is not a git worktree on a branch'))
        r = f.run(*[w.strip("'") for w in f.offer(junior)])
        expect('hand-off 8 a session the launcher did not start is refused',
               (r.returncode, r.stderr.split('\n')[0]),
               (1, 'opencode_junior: hand-off is only for a senior-engineer, lane or shepherd '
                   'session that this launcher started; elsewhere run start --detach'))
        f.inside('junior-engineer', 'byjunior', [f.call('byjunior', *f.offer(f.stranger))])
        expect('hand-off 9 a junior is refused', f.result('byjunior')[0], '1')
        f.inside('senior-engineer', 'reads', [
            f'command -v gh > {f.q(f.tmp)}/which',
            f'gh pr view 1 -R o/r --json state > {f.q(f.tmp)}/viewed'])
        with open(f.answer, encoding='utf-8') as stream:
            answered = stream.read().strip()
        expect('hand-off 23 a launched session finds the read-only gh first, and it falls back',
               (f.read('which'), f.read('viewed'),
                os.path.exists(os.path.join(f.tmp, 'agent_workflow', 'installation_token'))),
               (os.path.join(os.path.dirname(f.script), 'session_path', 'gh'), answered, False))


def selftest_hand_off_2(expect):
    """A waiting hand-off: a start that fails, no slot, another owner, and the start itself."""
    with selftest_hand_off_fixtures() as f:
        f.answers('none')
        f.inside('senior-engineer', 'setup', [f.mint_as('junior'), f.call('first', *f.offer('$J'))])
        junior = f.read('junior')
        f.watched.append(junior)
        owner = f"opencode@{local_host()}/{agent_of_session(junior)}"
        f.answers(owner)
        os.rename(f.tree, f.tree + '.away')
        r = f.run('junior-start', junior, **f.said)
        expect('hand-off 10 a start that fails leaves the hand-off waiting',
               (r.returncode, r.stderr.split('\n')[0],
                [record['session'] for record in hand_offs()]),
               (1, f'opencode_junior: {os.path.realpath(f.tree)} is not a directory',
                [junior]))
        os.rename(f.tree + '.away', f.tree)
        refused = []
        for who, how in (('claude-code@h/other', 'OPEN'), (owner, 'CLOSED')):
            f.answers(who, how)
            r = f.run('junior-start', junior, **f.said)
            refused.append((r.returncode, r.stderr.split('\n')[0],
                            [record['session'] for record in hand_offs()]))
        f.answers(owner)
        with open(f.policy, encoding='utf-8') as stream:
            roomy = stream.read()
        with open(f.policy, 'w', encoding='utf-8') as stream:
            stream.write(roomy.replace('slots = 9', 'slots = 1'))
        with subprocess.Popen(['sleep', '60']) as sleeper:
            try:
                f.orchestrator.admit(f.orchestrator.load_policy(),
                                   f.orchestrator.default_state_path(), {}, f.stranger, 'none',
                                   'lane', pid=sleeper.pid)
                r = f.run('junior-start', junior, **f.said)
            finally:
                sleeper.kill()
        queued = f.run('status').stdout
        f.orchestrator.release(f.stranger, f.orchestrator.default_state_path())
        with open(f.policy, 'w', encoding='utf-8') as stream:
            stream.write(roomy)
        expect('hand-off 20 a start that finds no slot is refused and not queued',
               (r.returncode, r.stderr.split('\n')[0],
                any(line.startswith('queued ') for line in queued.splitlines()),
                [record['session'] for record in hand_offs()]),
               (1, 'opencode_junior: not admitted (slots full 1/1); the hand-off waits', False,
                [junior]))
        expect('hand-off 11 a pull request with another owner, or closed, starts nothing',
               refused,
               [(1, f'opencode_junior: o/r#3 names the owner claude-code@h/other, not {owner}; '
                    'nothing started', [junior]),
                (1, f'opencode_junior: o/r#3 is closed; withdraw the hand-off of {junior}',
                 [junior])])
        r = f.run('junior-start', junior, **f.said)
        waited = f.run('wait', junior, '--timeout', '60')
        state = read_state(session_path(junior, '.json')) or {}
        expect('hand-off 12 junior-start starts the junior the record names',
               (r.returncode, session_of_text(r.stdout), state.get('pull_request'),
                state.get('worktree'), state.get('agent'), waited.returncode, hand_offs()),
               (0, junior, 'o/r#3', os.path.realpath(f.tree), AGENT, 0, []))
        r = f.run('junior-start', junior, **f.said)
        expect('hand-off 13 a hand-off starts once', (r.returncode, r.stderr.split('\n')[0]),
               (1, f'opencode_junior: no hand-off waits for session {junior}'))
        taken = session_path(junior, HAND_OFF_STARTING)
        write_state(taken, {'session': junior, 'kind': 'start', 'pull_request': 'o/r#3'})
        r = f.run('junior-start', junior, **f.said)
        shown = f.run('status').stdout.split('\n')
        os.unlink(taken)
        expect('hand-off 14 a start that was cut short is told apart and listed',
               (r.returncode, r.stderr.split('\n')[0],
                any(line.startswith(f'hand-off-starting {junior} ') for line in shown)),
               (1, f'opencode_junior: another junior-start has taken the hand-off of {junior}; '
                   'when none runs, it was cut short: report it to the architect', True))
        f.inside('senior-engineer', 'fix', [f.call('fix', *f.offer(junior))])
        kinds = [record['kind'] for record in hand_offs()]
        r = f.run('junior-start', junior, **f.said)
        f.run('wait', junior, '--timeout', '60')
        state = read_state(session_path(junior, '.json')) or {}
        expect('hand-off 15 a fix continues the same junior',
               (f.result('fix'), kinds, r.returncode, state.get('runs')),
               (('0', f'WAITING junior-start {junior} on o/r#3'), ['continue'], 0, 2))
        gateway = 'gateway/deepseek-v4.1-flash'
        write_state(session_path(junior, '.json'), dict(state, model=gateway))
        f.inside('senior-engineer', 'gone', [f.call('gone', *f.offer(junior))])
        given, words = capture(f.tmp)
        r = f.run('junior-start', junior, **given)
        f.run('wait', junior, '--timeout', '60')
        at, note, _ = words()
        expect('routes: a junior sent back after the host\'s routes are gone',
               (r.returncode, model_word(at), read_state(session_path(junior, '.json'))['model'],
                note, r.stderr),
               (0, FLASH, FLASH, trailer_note(trailer(FLASH)),
                f'opencode_junior: {junior} ran on {gateway}, which has no trailer row here; '
                f'it goes on with {FLASH}\n'))


def selftest_hand_off_3(expect):
    """A caller on an issue, a senior that still runs, and withdraw."""
    with selftest_hand_off_fixtures() as f:
        f.inside('lane', 'seat', [
            f.on_issue(),
            f.mint_as('later'), f.call('far', *f.offer('$J', 'o/other#3')),
            f.call('near', *f.offer('$J', 'o/r#4'))])
        later = f.read('later')
        expect('hand-off 16 a caller on an issue names only a pull request of its repository',
               (f.result('far'), f.result('near')),
               (('1', 'opencode_junior: this session works on o/r#9, not in the repository of '
                      'o/other#3, and did not open o/other#3'),
                ('0', f'WAITING junior-start {later} on o/r#4')))
        by = hand_offs()[0]['by']
        f.answers(hand_offs()[0]['owner'])
        held = take_lock(session_path(by, '.lock'))
        try:
            r = f.run('junior-start', later, **f.said)
        finally:
            os.close(held)
        expect('hand-off 17 a senior that still runs holds its junior back',
               (r.returncode, r.stderr.split('\n')[0]),
               (1, f'opencode_junior: the lane {by} still runs; start its junior once it ends'))
        f.inside('lane', 'thief', [f.call('thief', 'withdraw', later)])
        reviewer = f.run('withdraw', later, OPENCODE_JUNIOR_LAUNCHED='1')
        kept = [record['session'] for record in hand_offs()]
        r = f.run('withdraw', later)
        again = f.run('withdraw', later)
        expect('hand-off 18 the outside withdraws a record, a launched session only its own',
               (f.result('thief'), reviewer.returncode, kept, r.returncode, r.stdout, hand_offs(),
                again.returncode),
               (('1', 'opencode_junior: a launched session withdraws only a hand-off of its '
                      'own'), 1, [later], 0, f'withdrawn {later}\n', [], 1))
        f.inside('senior-engineer', 'own', [
            f.mint_as('spare'), f.call('offered', *f.offer('$J')),
            f.call('own', 'withdraw', '$J')])
        expect('hand-off 22 a launched session withdraws its own record',
               (f.result('offered')[0], f.result('own'), hand_offs()),
               ('0', ('0', f"withdrawn {f.read('spare')}"), []))


def selftest_hand_off_4(expect):
    """A worktree of another repository, or whose lane.owner is not the junior."""
    with selftest_hand_off_fixtures() as f:
        def refused_in(name, *words):
            """What `hand-off` says after `git <words>` in the worktree."""
            f.inside('senior-engineer', name, [
                f'git -C {f.q(f.tree)} {" ".join(words)}', f.mint_as(name + '-j'),
                f.call(name, *f.offer('$J'))])
            return f.result(name), hand_offs()

        got = [refused_in('far-origin', 'remote', 'set-url', 'origin',
                          'https://github.com/o/other'),
               refused_in('no-origin', 'remote', 'remove', 'origin')]
        subprocess.run(['git', '-C', f.tree, 'remote', 'add', 'origin',
                        'https://github.com/o/r'], env=f.env, check=True)
        expect('hand-off 36 a worktree of another repository is refused', got,
               [(('1', f'opencode_junior: the origin of {f.tree} is not o/r; nothing is handed '
                       'off'), [])] * 2)
        got = refused_in('far-owner', 'config', '--worktree', 'lane.owner', 'claude-code@h/x')
        far_owner = f"opencode@{local_host()}/{agent_of_session(f.read('far-owner-j'))}"
        expect('hand-off 37 a worktree whose lane.owner is not the junior is refused', got,
               (('1', f'opencode_junior: the lane.owner of {f.tree} is claude-code@h/x, so a git '
                      'hook would refuse the commits of the junior; nothing is handed off: run '
                      f'git config --worktree lane.owner {far_owner} there first'), []))
        f.inside('senior-engineer', 'near-owner', [
            f.mint_as('near-owner-j'),
            f'git -C {f.q(f.tree)} config --worktree lane.owner '
            f'"opencode@{local_host()}/$({f.q(f.agent_id)} show $J | '
            f'awk \'$1=="agent"{{print $2; exit}}\')"',
            f.call('near-owner', *f.offer('$J')), f.call('near-back', 'withdraw', '$J')])
        subprocess.run(['git', '-C', f.tree, 'config', '--worktree', '--unset', 'lane.owner'],
                       env=f.env, check=True)
        expect('hand-off 38 a worktree whose lane.owner is the junior is accepted',
               (f.result('near-owner'), f.result('near-back')[0]),
               (('0', f"WAITING junior-start {f.read('near-owner-j')} on o/r#3"), '0'))


def selftest_hand_off_5(expect):
    """A record that hand-off would not write, a busy directory, and the same record in its own file."""
    with selftest_hand_off_fixtures() as f:
        junior = mint_session()
        f.ids.mint(f.ids.default_ledger(), None, 'opencode', handle=junior, model=FLASH,
                   agent_type=AGENT)
        by = mint_session()
        f.ids.mint(f.ids.default_ledger(), None, 'opencode', handle=by, model=FLASH,
                   agent_type=AGENT)
        owner = f"opencode@{local_host()}/{agent_of_session(junior)}"
        write_state(session_path(junior, '.json'), {
            'session': junior, 'agent': AGENT, 'worktree': os.path.realpath(f.tree),
            'pull_request': 'o/r#3', 'status': 'ended', 'exit': 0})
        forged = mint_session()
        f.ids.mint(f.ids.default_ledger(), None, 'opencode', handle=forged, model=FLASH,
                 agent_type=AGENT)
        record = {'session': forged, 'owner': owner, 'kind': 'start', 'worktree': f.tree,
                  'pull_request': 'o/r#3', 'timeout': 60, 'requested': utc_now(), 'by': by,
                  'role': 'lane', 'text': session_path(forged, HAND_OFF_TEXT)}
        mine = mint_session()
        parent = agent_of_session(by)
        agent = f.ids.mint(f.ids.default_ledger(), parent, 'opencode', handle=mine, model=FLASH,
                         agent_type=AGENT)
        good = dict(record, session=mine, owner=f'opencode@{local_host()}/{agent}')
        f.answers(good['owner'])
        refused = []
        for name, wrong in (
                (forged, dict(record, owner=f'opencode@{local_host()}/'
                                            f'{agent_of_session(forged)}')),
                (forged, good), (mine, dict(good, owner=owner)),
                (mine, {key: value for key, value in good.items() if key != 'role'}),
                (mine, dict(good, kind='continue')),
                (junior, dict(good, session=junior, owner=owner, kind='continue',
                              pull_request='o/other#8')),
                (junior, dict(good, session=junior, owner=owner, kind='continue',
                              worktree=os.path.dirname(f.tree)))):
            write_hand_off(name, wrong, 'x')
            r = f.run('junior-start', name, **f.said)
            refused.append((r.returncode, r.stderr.split('\n')[0]))
            f.run('withdraw', name)
        expect('hand-off 19 a record that hand-off would not write starts nothing', refused,
               [(1, f'opencode_junior: the hand-off of {name} is not one that hand-off writes')
                for name in (forged, forged, mine, mine, mine, junior, junior)])
        write_hand_off(mine, good, 'x')
        other = mint_session()
        write_state(session_path(other, '.json'),
                    {'session': other, 'agent': AGENT, 'worktree': os.path.realpath(f.tree)})
        before = len(f.ids.read_rows(f.ids.default_ledger()))
        held = take_lock(session_path(other, '.lock'))
        try:
            r = f.run('junior-start', mine, **f.said)
        finally:
            os.close(held)
            os.unlink(session_path(other, '.lock'))
            os.unlink(session_path(other, '.json'))
        state = f.orchestrator.snapshot(f.orchestrator.default_state_path())
        line = r.stderr.split('\n')[0]
        expect('busy hand-off a junior-start on a busy directory waits',
               (r.returncode, line, [record['session'] for record in hand_offs()],
                [row for row in state['rows'] if row['session'] == mine], state['queue'],
                len(f.ids.read_rows(f.ids.default_ledger())) - before,
                f.orchestrator_pass.classify(line.removeprefix('opencode_junior: '), good)),
               (2, f'opencode_junior: the junior-engineer {other} in '
                   f'{os.path.realpath(f.tree)} still runs; start its junior once it ends',
                [mine], [], [], 0, 'senior-runs'))
        f.watched.append(mine)
        r = f.run('junior-start', mine, **f.said)
        f.run('wait', mine, '--timeout', '60')
        expect('hand-off 21 the same record, whole and in its own file, starts',
               (r.returncode, session_of_text(r.stdout)), (0, mine))


def selftest_hand_off_6(expect):
    """A hand-off whose number is an issue, and a request GitHub does not answer."""
    with selftest_hand_off_fixtures() as f:
        forged = mint_session()
        f.ids.mint(f.ids.default_ledger(), None, 'opencode', handle=forged, model=FLASH,
                   agent_type=AGENT)
        # The number of a hand-off can be an issue's (#554).
        limited = 'GraphQL: API rate limit already exceeded for user ID 1.'
        absent = UNRESOLVED.format(number=3)
        others = (limited, 'gh: Bad Gateway (HTTP 502)', absent.replace('of 3.', 'of 4.'),
                  'x ' + absent,
                  "GraphQL: Could not resolve to a Repository with the name 'o/r'. (repository)")
        text = 'o/r#3 is not a pull request: the number is an issue, or nothing'

        def asides():
            return [record['session'] for record in hand_offs(HAND_OFF_ASIDE)]

        f.breaks(absent)
        f.inside('senior-engineer', 'absent', [
            f.mint_as('absent-j'), f.call('absent', *f.offer('$J'))])
        expect('hand-off 29 a request for a number that is no pull request is refused',
               (f.result('absent'), hand_offs(),
                os.path.exists(session_path(f.read('absent-j'), HAND_OFF_TEXT))),
               (('1', f'opencode_junior: {text}; nothing is handed off: name the pull request '
                      'of the lane'), [], False))
        f.breaks(limited)
        f.inside('senior-engineer', 'limited', [
            f.mint_as('limited-j'), f.call('limited', *f.offer('$J'))])
        limited_junior = f.read('limited-j')
        expect('hand-off 30 a request that GitHub does not answer is recorded, and says so',
               (f.read('limited.code'), f.read('limited.out'), f.read('limited.err'),
                [record['session'] for record in hand_offs()]),
               ('0', f'WAITING junior-start {limited_junior} on o/r#3',
                f'opencode_junior: o/r#3 was not read ({limited}); junior-start reads it again',
                [limited_junior]))
        refused = []
        for message in others:
            f.breaks(message)
            r = f.run('junior-start', limited_junior, **f.said)
            refused.append((r.returncode, r.stderr.split('\n')[0],
                            [record['session'] for record in hand_offs()], asides()))
        expect('hand-off 31 a read that fails for another reason sets nothing aside', refused,
               [(1, f'opencode_junior: {message}', [limited_junior], [])
                for message in others])
        waited_as = junior_state(limited_junior)
        f.breaks(absent)
        story = 'opencode_junior: ' + aside_story(limited_junior, text)
        r = f.run('junior-start', limited_junior, **f.said)
        again = f.run('junior-start', limited_junior, **f.said)
        waiting = {'pull_request': 'o/r#3', 'session': limited_junior}
        expect('hand-off 32 a hand-off whose pull request does not exist is set aside',
               (r.returncode, r.stderr.split('\n')[0], again.returncode,
                again.stderr.split('\n')[0], hand_offs(), hand_offs(HAND_OFF_STARTING),
                asides(), f.orchestrator_pass.classify(
                    story.removeprefix('opencode_junior: '), waiting)),
               (1, story, 1, story, [], [], [limited_junior], 'set-aside'))
        expect('hand-off 35 a junior reads as ended only once its hand-off is set aside',
               (waited_as, junior_state(limited_junior)), ('unknown', 'ended'))
        shown = f.run('status').stdout.split('\n')
        limited_owner = f"opencode@{local_host()}/{agent_of_session(limited_junior)}"
        expect('hand-off 33 status names it with the reason, and counts it as not waiting',
               ('hand-offs waiting 0' in shown,
                [(line.startswith(f'hand-off-aside {limited_junior} owner={limited_owner} '
                                  'pull_request=o/r#3 kind=start '),
                  line.endswith(f' worktree={os.path.realpath(f.tree)} reason="{text}"'))
                 for line in shown if line.startswith('hand-off-aside ')]),
               (True, [(True, True)]))
        f.breaks(None)
        far_aside = dict(hand_offs(HAND_OFF_ASIDE)[0], session=forged, worktree='/elsewhere')
        write_state(session_path(forged, HAND_OFF_ASIDE), far_aside)
        f.inside('senior-engineer', 'renewed', [
            f.mint_as('renewed-j'), f.call('renewed', *f.offer('$J'))])
        renewed = f.read('renewed-j')
        kept = asides()
        left = [f.run('withdraw', session) for session in (forged, renewed)]
        expect('hand-off 34 a new hand-off of the worktree replaces the one set aside, and '
               'withdraw removes one',
               (f.result('renewed'), kept, [r.returncode for r in left], asides(), hand_offs()),
               (('0', f'WAITING junior-start {renewed} on o/r#3'), [forged], [0, 0], [], []))


def selftest_hand_off_7(expect):
    """A seat starts a senior on a pull request, and its hand-off starts its junior."""
    with selftest_hand_off_fixtures() as f:
        # The stand-in waits up to 30 seconds for `seat.done`; the old function found the one
        # of `inside('lane', 'seat', ...)`.
        open(os.path.join(f.tmp, 'seat.done'), 'w').close()
        # A seat starts a senior on an open pull request as a seat lane (#497): its hand-off
        # is accepted, junior-start starts its junior outside the seat, the seat's wait brief
        # names the seat, and the start is held to the seat's repository, parent and role.
        seat_done = os.path.join(f.tmp, 'seat.done')
        lane_gate = os.path.join(f.tmp, 'lane.gate')
        lane_done = os.path.join(f.tmp, 'lane.done')
        lane_run = os.path.join(f.tmp, 'lane-run.sh')
        with open(lane_run, 'w') as stream:
            stream.write('\n'.join([
                f"ME=$({f.q(f.agent_id)} show $FAKE_OPENCODE_SESSION | "
                "awk '$1==\"agent\"{print $2; exit}')",
                f.mint_as('lane-junior'),
                f.call('lane-hand', *f.offer('$J')),
                f'i=0; while [ ! -f {f.q(lane_gate)} ] && [ $i -lt 600 ]; do '
                'i=$((i+1)); sleep 0.1; done',
                f'touch {f.q(lane_done)}']) + '\n')

        def call_with(name, extra, *words):
            at = f.q(os.path.join(f.tmp, name))
            return (f'env -u FAKE_OPENCODE_RUN {extra} {f.q(f.script)} {" ".join(words)} '
                    f'> {at}.out 2> {at}.err; echo $? > {at}.code')

        lane_env = (f'FAKE_OPENCODE_RUN={f.q("sh " + lane_run)} '
                    f'FAKE_OPENCODE_RUN_DONE={f.q(lane_done)}')
        stranger_agent = agent_of_session(f.stranger)
        seat_run = os.path.join(f.tmp, 'seat-run.sh')
        with open(seat_run, 'w') as stream:
            stream.write('\n'.join([
                f"ME=$({f.q(f.agent_id)} show $FAKE_OPENCODE_SESSION | "
                "awk '$1==\"agent\"{print $2; exit}')",
                call_with('seat-start', lane_env, 'start', f.q(f.tree), f.q(f.brief), '--agent',
                          'senior-engineer', '--parent', '"$ME"', '--detach',
                          '--pull-request', 'o/r#3'),
                f'LANE=$(awk \'$1=="session"{{print $2}}\' '
                f'{f.q(os.path.join(f.tmp, "seat-start.out"))})',
                f.call('seat-status', 'status'),
                f.call('seat-again', 'start', f.q(f.tree), f.q(f.brief), '--agent', 'senior-engineer',
                     '--parent', '"$ME"', '--detach', '--pull-request', 'o/r#3'),
                f.call('other-pr', 'start', f.q(f.tree), f.q(f.brief), '--agent', 'senior-engineer',
                     '--parent', '"$ME"', '--detach', '--pull-request', 'o/other#3'),
                f.call('wrong-parent', 'start', f.q(f.tree), f.q(f.brief), '--agent',
                     'senior-engineer', '--parent', f.q(stranger_agent), '--detach',
                     '--pull-request', 'o/r#3'),
                f.call('junior-role', 'start', f.q(f.tree), f.q(f.brief), '--agent', 'junior-engineer',
                     '--parent', '"$ME"', '--detach', '--pull-request', 'o/r#3'),
                f.call('refused-status', 'status'),
                f'touch {f.q(lane_gate)}',
                f.call('seat-wait', 'wait', '"$LANE"', '--timeout', '60')]) + '\n')
        r = f.run('start', f.tree, f.brief, '--agent', 'repo-owner', '--repository', 'o/r',
                '--parent', 'none', '--detach', FAKE_OPENCODE_SAY='done',
                FAKE_OPENCODE_RUN=f'sh {f.q(seat_run)}', FAKE_OPENCODE_RUN_DONE=seat_done)
        seat_session = session_of_text(r.stdout)
        f.watched.append(seat_session)
        if seat_session:
            f.run('wait', seat_session, '--timeout', '60')
        lane_session = session_of_text(f.read('seat-start.out'))
        f.watched.append(lane_session)
        lane_junior = f.read('lane-junior')
        f.watched.append(lane_junior)
        lane_state = (read_state(session_path(lane_session, '.json')) or {}
                      if lane_session else {})
        seat_agent = agent_of_session(seat_session) if seat_session else None
        seat_owner = (f'opencode@{local_host()}/{seat_agent}' if seat_agent else '')
        seat_status = f.read('seat-status.out').split('\n')
        lane_row = next((line for line in seat_status
                         if line.startswith(f'row {lane_session} ')), '')
        expect('hand-off 24 a seat starts a senior on a pull request, and its hand-off is '
               'accepted',
               (f.read('seat-start.code'), lane_state.get('pull_request'),
                lane_state.get('issue'), lane_state.get('seat_session'),
                f.result('lane-hand'),
                f' owner={seat_owner} ' in lane_row and ' target=o/r#3 ' in lane_row,
                f.result('seat-again')),
               ('0', 'o/r#3', None, seat_session,
                ('0', f'WAITING junior-start {lane_junior} on o/r#3'), True,
                ('2', 'opencode_junior: senior refused: a senior already runs or waits on '
                      'o/r#3')))
        lane_junior_owner = (f"opencode@{local_host()}/{agent_of_session(lane_junior)}"
                             if lane_junior else '')
        f.answers(lane_junior_owner)
        started_junior = (f.run('junior-start', lane_junior, **f.said)
                          if lane_junior else None)
        if lane_junior:
            f.run('wait', lane_junior, '--timeout', '60')
        expect("hand-off 25 junior-start starts the junior of a seat's senior",
               (started_junior.returncode if started_junior else None,
                session_of_text(started_junior.stdout) if started_junior else None,
                hand_offs()),
               (0, lane_junior, []))
        wait_lines = f.read('seat-wait.out').splitlines()
        want_instruction = PULL_REQUEST_LANE_INSTRUCTION.format(
            seat=seat_session, pull_request='o/r#3', started=lane_state.get('started'))
        expect("hand-off 26 the wait brief of a seat's senior names its seat",
               (f.read('seat-wait.code'), wait_lines[0] if wait_lines else None,
                wait_lines[-1] if wait_lines else None),
               ('0', f'senior-engineer {lane_session} ended o/r#3', want_instruction))
        status_rows = [line for line in f.read('refused-status.out').split('\n')
                       if line.startswith('row ')]
        no_detach = ('--detach is refused inside a lane session: the detached launcher dies '
                     'with this tool call; launch the child from the session that started '
                     'this one')
        expect("hand-off 27 a seat's start on a pull request is held to its repository, "
               'agent and role',
               (f.result('other-pr'), f.result('wrong-parent'), f.result('junior-role'),
                len(status_rows)),
               (('1', f"opencode_junior: --pull-request o/other#3 is not this seat's "
                      f'repository o/r'),
                ('1', f"opencode_junior: a seat lane needs --parent {seat_agent}, the "
                      f"seat's own agent"),
                ('1', 'opencode_junior: ' + no_detach),
                2))
        pr_start = ('start', f.q(f.tree), f.q(f.brief), '--agent', 'senior-engineer', '--parent',
                    '"$ME"', '--detach', '--pull-request', 'o/r#3')
        f.inside('senior-engineer', 'pr-senior', [f.call('pr-senior-start', *pr_start)])
        shepherd_session = f.inside('shepherd', 'pr-shepherd', [
            f.call('pr-shepherd-start', *pr_start)])
        state_path = f.orchestrator.default_state_path()
        queue = f.orchestrator.snapshot(state_path)['queue']
        queued_entry = queue[0].get('args') if len(queue) == 1 else {}
        with f.orchestrator.locked(state_path):
            state = f.orchestrator.load_state(state_path)
            f.orchestrator.save_state(state_path, dict(state, queue=[]))
        queue_after = f.orchestrator.snapshot(state_path)['queue']
        expect('hand-off 28 under another role the start is refused, or queued for a '
               'shepherd',
               (f.result('pr-senior-start'), f.result('pr-shepherd-start'),
                len(queue) == 1 and queued_entry.get('pull_request') == 'o/r#3'
                and queued_entry.get('swept_by') == shepherd_session
                and queued_entry.get('seat_session') is None,
                queue_after),
               (('1', 'opencode_junior: ' + no_detach),
                ('0', "orchestrator: queued 1 (a shepherd's senior starts from the queue)"),
                True, []))


def selftest_hand_off_8(expect):
    """A paused fleet holds a junior-start back and leaves hand-off and withdraw alone."""
    with selftest_hand_off_fixtures() as f:
        # A paused fleet holds a junior-start back, and leaves hand-off and withdraw alone,
        # since they start nothing. The senior that hands off started before the pause and
        # waits for it.
        gate_file, waiting = os.path.join(f.tmp, 'gate-open'), os.path.join(f.tmp, 'gate-waiting')
        senior = f.inside('senior-engineer', 'pausedsenior', [
            f'touch {f.q(waiting)}; while [ ! -f {f.q(gate_file)} ]; do sleep 0.05; done',
            f.mint_as('held'), f.call('paused-held', *f.offer('$J')),
            f.mint_as('kept'), f.call('paused-kept', *f.offer('$J'))],
            wait=False)
        for _ in range(200):
            if os.path.exists(waiting):
                break
            time.sleep(0.05)
        since = f.orchestrator.set_gate(f.orchestrator.PAUSED)[1]
        with open(gate_file, 'w', encoding='utf-8') as stream:
            stream.write('open\n')
        f.run('wait', senior, '--timeout', '60')
        held, kept = f.read('held'), f.read('kept')
        f.watched.extend([held, kept])
        expect('paused leaves hand-off alone',
               (f.result('paused-held'), f.result('paused-kept')),
               (('0', f'WAITING junior-start {held} on o/r#3'),
                ('0', f'WAITING junior-start {kept} on o/r#3')))
        taken = f.run('withdraw', held)
        expect('paused leaves withdraw alone',
               (taken.returncode, taken.stdout,
                [record['session'] for record in hand_offs()]),
               (0, f'withdrawn {held}\n', [kept]))
        # the gh answer names another owner, so a junior-start that reads the pull request
        # refuses with exit 1 instead of the gate's exit 2
        f.answers('claude-code@h/other')
        stopped = f.run('junior-start', kept, **f.said)
        still = ([record['session'] for record in hand_offs()],
                 os.path.exists(session_path(kept, HAND_OFF_STARTING)))
        f.answers(f"opencode@{local_host()}/{agent_of_session(kept)}")
        f.orchestrator.set_gate(f.orchestrator.STARTED)
        started = f.run('junior-start', kept, **f.said)
        f.run('wait', kept, '--timeout', '60')
        expect('paused refuses junior-start',
               (stopped.returncode, stopped.stderr.split('\n')[0], still,
                started.returncode, session_of_text(started.stdout), hand_offs()),
               (2, f'opencode_junior: the fleet is paused since {since}; a person runs '
                   f'script/orchestrator start', ([kept], False),
                0, kept, []))


def selftest_hand_off_9(expect):
    """A pull request opened by the session or an agent under it."""
    with selftest_hand_off_fixtures() as f:
        # A session started for one pull request may hand off on another that it, or an agent
        # under it, opened; GitHub's description history and the ledger prove it.
        child_answer = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@JA@')),
                   ('2026-12-24T00:00:01Z', f.owner_line('@CHILD@'))]))
        f.inside('senior-engineer', 'opened-child', [
            f.mint_at('opened-child-junior'),
            f'C=$({f.q(f.agent_id)} new --parent "$ME" --harness opencode)',
            f.open_line(child_answer, ['CHILD="$C"']),
            f.call('opened-child', *f.offer('$J', 'o/r#4'))])
        opened_junior = f.read('opened-child-junior')
        f.watched.append(opened_junior)
        expect('hand-off: a pull request that an agent under the session opened',
               f.result('opened-child'),
               ('0', f'WAITING junior-start {opened_junior} on o/r#4'))
        f.answers(f"opencode@{local_host()}/{agent_of_session(opened_junior)}")
        gate = os.path.join(f.tmp, 'opened-gate')
        waiting = os.path.join(f.tmp, 'opened-waiting')
        r = f.run('junior-start', opened_junior, **f.said,
                FAKE_OPENCODE_RUN=(f'touch {f.q(waiting)}; while [ ! -f {f.q(gate)} ]; do '
                                   f'sleep 0.05; done'),
                FAKE_OPENCODE_RUN_DONE=gate)
        for _ in range(200):
            if os.path.exists(waiting):
                break
            time.sleep(0.05)
        rows = f.run('status').stdout.split('\n')
        row = next((line for line in rows if line.startswith(f'row {opened_junior} ')), '')
        with open(gate, 'w', encoding='utf-8') as stream:
            stream.write('open\n')
        f.run('wait', opened_junior, '--timeout', '60')
        expect('hand-off: the junior of an opened pull request starts on it',
               (r.returncode, session_of_text(r.stdout), 'target=o/r#4' in row),
               (0, opened_junior, True))

        self_answer = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@JA@')),
                   ('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        handle_answer = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@JA@')),
                   ('2026-12-24T00:00:01Z',
                    f.owner_line(f'opencode@{local_host()}/@SESSION@'))]))
        never_answer = f.template_of(f.opened_answer(f.owner_line('@ME@')))
        f.inside('senior-engineer', 'opened-same', [
            f.mint_at('self-junior'), f.open_line(self_answer),
            f.call('self-owner', *f.offer('$J', 'o/r#4')),
            f.mint_at('handle-junior'), f.open_line(handle_answer),
            f.call('handle-owner', *f.offer('$J', 'o/r#4')),
            f.mint_at('never-junior'), f.open_line(never_answer),
            f.call('never-edited', *f.offer('$J', 'o/r#4'))])
        same = [f.read(name) for name in ('self-junior', 'handle-junior', 'never-junior')]
        expect('hand-off 2: the caller itself, its session handle, or an unedited description',
               [f.result(name) for name in ('self-owner', 'handle-owner', 'never-edited')],
               [('0', f'WAITING junior-start {session} on o/r#4') for session in same])
        for session in same:
            f.run('withdraw', session)


def selftest_hand_off_10(expect):
    """The history of the description: who may open a pull request for a hand-off."""
    with selftest_hand_off_fixtures() as f:
        stranger_first = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@ME@')),
                   ('2026-12-24T00:00:01Z', f.owner_line(f.stranger_owner))]))
        no_backticks = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@ME@')),
                   ('2026-12-24T00:00:01Z',
                    f.owner_line(f.stranger_owner, backticks=False))]))
        none_first = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@ME@')),
                   ('2026-12-24T00:00:01Z', f.owner_line('none'))]))
        early = f.template_of(f.opened_answer(
            f.owner_line('@JA@'), created='2000-01-01T00:00:00Z',
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        other_branch = f.template_of(f.opened_answer(
            f.owner_line('@JA@'), head='lane/other',
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        fork = f.template_of(f.opened_answer(
            f.owner_line('@JA@'), fork=True,
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        merged = f.template_of(f.opened_answer(
            f.owner_line('@JA@'), state='MERGED',
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        no_owner = f.template_of(f.opened_answer(
            'no owner line here\n',
            nodes=[('2026-12-24T00:00:01Z', 'no owner line in this version\n')]))
        too_many = f.template_of(f.opened_answer(
            f.owner_line('@JA@'), total=101,
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        denied = ('1', 'opencode_junior: this session works on o/r#3, not o/r#4, and did not '
                        'open o/r#4')

        def refused_group(name, cases):
            f.inside('senior-engineer', name, [
                line for call_name, _label, template in cases for line in (
                    f.mint_at(call_name + '-j'), f.open_line(template),
                    f.call(call_name, *f.offer('$J', 'o/r#4')))])
            present = {record['session'] for record in hand_offs()}
            for call_name, label, _template in cases:
                expect(f'hand-off 3 {label} is refused',
                       (f.result(call_name), f.read(call_name + '-j') in present),
                       (denied, False))

        refused_group('refuse-a', [
            ('r-stranger', 'the stranger', stranger_first),
            ('r-nobt', 'the one without backticks', no_backticks),
            ('r-none', 'the one named none', none_first)])
        refused_group('refuse-b', [
            ('r-early', 'the early one', early),
            ('r-branch', 'the other branch', other_branch),
            ('r-fork', 'the fork', fork)])
        refused_group('refuse-c', [
            ('r-merged', 'the MERGED one', merged),
            ('r-noowner', 'the one with no owner line', no_owner),
            ('r-total', 'the one with totalCount 101', too_many)])


def selftest_hand_off_11(expect):
    """Refusals of the opened pull request history and of first_owner."""
    with selftest_hand_off_fixtures() as f:
        denied = ('1', 'opencode_junior: this session works on o/r#3, not o/r#4, and did not '
                        'open o/r#4')
        null_answer = f.template_of({'data': {'repository': {'pullRequest': None}}})
        no_history_answer = f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))])
        no_history_answer['data']['repository']['pullRequest']['userContentEdits'] = None
        no_history = f.template_of(no_history_answer)
        bad_time = f.template_of(f.opened_answer(
            f.owner_line('@JA@'), created='not a time',
            nodes=[('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        f.inside('senior-engineer', 'refuse-gh', [
            f.mint_at('r-ghfail-j'),
            f'rm -f {f.q(f.opened)}',
            f.call('r-ghfail', *f.offer('$J', 'o/r#4')),
            f.mint_at('r-null-j'),
            f.open_line(null_answer),
            f.call('r-null', *f.offer('$J', 'o/r#4')),
            f.mint_at('r-nohistory-j'),
            f.open_line(no_history),
            f.call('r-nohistory', *f.offer('$J', 'o/r#4')),
            f.mint_at('r-badtime-j'),
            f.open_line(bad_time),
            f.call('r-badtime', *f.offer('$J', 'o/r#4'))])
        present = {record['session'] for record in hand_offs()}
        expect('hand-off 4: gh exiting 1 refuses and records nothing',
               (f.result('r-ghfail'), f.read('r-ghfail-j') in present),
               (('1', 'opencode_junior: gh exited 1'), False))
        expect('hand-off 4: a null pullRequest refuses with gh gave no history',
               (f.result('r-null'), f.read('r-null-j') in present),
               (('1', 'opencode_junior: o/r#4: gh gave no history'), False))
        expect('hand-off 6: a null userContentEdits refuses with gh gave no history',
               (f.result('r-nohistory'), f.read('r-nohistory-j') in present),
               (('1', 'opencode_junior: o/r#4: gh gave no history'), False))
        expect('hand-off 6: a createdAt that is not a time is refused',
               (f.result('r-badtime'), f.read('r-badtime-j') in present),
               (denied, False))

        old_line, new_line = f.owner_line('first'), f.owner_line('later')

        def both(nodes):
            return {'userContentEdits': {'totalCount': 2, 'nodes': nodes}, 'body': new_line}

        newest_first = both([
            {'editedAt': '2026-12-24T00:00:02Z', 'diff': new_line},
            {'editedAt': '2026-12-24T00:00:01Z', 'diff': old_line}])
        oldest_first = both([
            {'editedAt': '2026-12-24T00:00:01Z', 'diff': old_line},
            {'editedAt': '2026-12-24T00:00:02Z', 'diff': new_line}])
        deleted = {'userContentEdits': {'totalCount': 1, 'nodes': [
            {'editedAt': '2026-12-24T00:00:01Z', 'diff': None}]}, 'body': ''}
        crlf = {'userContentEdits': {'totalCount': 1, 'nodes': [
            {'editedAt': '2026-12-24T00:00:01Z',
             'diff': f.owner_line('crlf').replace('\n', '\r\n')}]}, 'body': ''}
        expect('hand-off 5 first_owner: oldest in either order, null diff, and CRLF',
               (first_owner(newest_first), first_owner(oldest_first),
                first_owner(deleted), first_owner(crlf)),
               ('first', 'first', None, 'crlf'))
        bare = 'opencode@h/x'
        expect('hand-off 39 an owner line without backticks names its owner, but is no proof '
               'of who opened the pull request',
               [[found and found[1] for found in map(OWNER_LINE.search, (
                   f.owner_line(bare), f.owner_line(bare, backticks=False),
                   f.owner_line('none', backticks=False), f.owner_line('no such', False),
                   '**Lane:** `x` · **Owner:** `` since t\n'))],
                first_owner({'userContentEdits': {'totalCount': 0},
                             'body': f.owner_line(bare, backticks=False)})],
               [[bare, bare, 'none', None, None], None])
        expect('hand-off 6: first_owner gives None when userContentEdits is null',
               first_owner({'userContentEdits': None}), None)
        expect('hand-off 6: first_owner gives None when totalCount is null',
               first_owner({'userContentEdits': {'totalCount': None, 'nodes': []}}), None)
        expect('hand-off 6: first_owner gives None when a diff is a number',
               first_owner({'userContentEdits': {'totalCount': 1, 'nodes': [
                   {'editedAt': '2026-12-24T00:00:01Z', 'diff': 5}]}}), None)
        expect('hand-off 6: is_opened_by is False for a session the ledger does not know',
               is_opened_by(load_agent_id(), {}, mint_session(), 'o/r#4', 'lane/x'), False)


def selftest_hand_off_12(expect):
    """A session on an issue hands off in another repository."""
    with selftest_hand_off_fixtures() as f:
        self_answer = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@JA@')),
                   ('2026-12-24T00:00:01Z', f.owner_line('@ME@'))]))
        handle_answer = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@JA@')),
                   ('2026-12-24T00:00:01Z',
                    f.owner_line(f'opencode@{local_host()}/@SESSION@'))]))
        stranger_first = f.template_of(f.opened_answer(
            f.owner_line('@JA@'),
            nodes=[('2026-12-24T00:00:02Z', f.owner_line('@ME@')),
                   ('2026-12-24T00:00:01Z', f.owner_line(f.stranger_owner))]))
        # A session on an issue may hand off on a pull request that it opened in another
        # repository; a seat lane may not (#708). The worktree is one of that repository.
        subprocess.run(['git', '-C', f.tree, 'remote', 'set-url', 'origin',
                        'https://github.com/o/other'], env=f.env, check=True)
        f.inside('senior-engineer', 'issue-opened', [
            f.on_issue(), f.mint_at('issue-junior'), f.open_line(self_answer),
            f.call('issue-own', *f.offer('$J', 'o/other#4')),
            f.mint_at('issue-stranger-j'), f.open_line(stranger_first),
            f.call('issue-stranger', *f.offer('$J', 'o/other#4'))])
        f.inside('lane', 'issue-seat', [
            f.on_issue('ses_seat'), f.mint_at('issue-seat-j'), f.open_line(self_answer),
            f.call('issue-seat', *f.offer('$J', 'o/other#4'))])
        # A senior that a seat requested has the seat's agent as its parent and no `seat_session`.
        seat_handle = mint_session()
        f.ids.mint(f.ids.default_ledger(), None, 'opencode', handle=seat_handle, model=FLASH,
                 agent_type=SEAT_ROLE)
        f.inside('senior-engineer', 'issue-request', [
            f.on_issue(), f.mint_at('issue-request-j'), f.open_line(self_answer),
            f.call('issue-request', *f.offer('$J', 'o/other#4'))],
               parent=agent_of_session(seat_handle))
        issue_junior = f.read('issue-junior')
        f.watched.append(issue_junior)
        present = {record['session'] for record in hand_offs()}
        expect('hand-off issue 1 a pull request that the session opened in another repository',
               (f.result('issue-own'), issue_junior in present),
               (('0', f'WAITING junior-start {issue_junior} on o/other#4'), True))
        expect('hand-off issue 2 one that a stranger opened in another repository is refused',
               (f.result('issue-stranger'), f.read('issue-stranger-j') in present),
               (('1', 'opencode_junior: this session works on o/r#9, not in the repository of '
                      'o/other#4, and did not open o/other#4'), False))
        expect('hand-off issue 3 a seat lane is refused one that it opened',
               (f.result('issue-seat'), f.read('issue-seat-j') in present),
               (('1', 'opencode_junior: a repo-owner seat started this session on o/r#9, so it '
                      'hands off only in that repository, not on o/other#4'), False))
        expect('hand-off issue 5 a senior that a seat requested is refused one that it opened',
               (f.result('issue-request'), f.read('issue-request-j') in present),
               (('1', 'opencode_junior: a repo-owner seat started this session on o/r#9, so it '
                      'hands off only in that repository, not on o/other#4'), False))
        f.answers(f"opencode@{local_host()}/{agent_of_session(issue_junior)}")
        r = f.run('junior-start', issue_junior, **f.said)
        f.run('wait', issue_junior, '--timeout', '60')
        state = read_state(session_path(issue_junior, '.json')) or {}
        expect('hand-off issue 4 the junior starts on that pull request',
               (r.returncode, session_of_text(r.stdout), state.get('pull_request')),
               (0, issue_junior, 'o/other#4'))


def selftest_chain(expect):
    """What an ended senior's launcher goes on with (#772): the wait lines it reads, the ends that
    it leaves to a pass, and one real `exec` of `script/orchestrator chain`."""
    junior = 'ses_' + '1' * 26

    def ended(line, **fields):
        return {'session': 'ses_' + '2' * 26, 'agent': 'senior-engineer', 'status': 'ended',
                'exit': 0, 'seat_session': None,
                'summary': f'session x\nexit 0\n\nResult: done\n\n{line}\n', **fields}

    plan, final = 'WAITING plan-review on o/r#3', 'WAITING final-review on o/r#3'
    handed = f'WAITING junior-start {junior} on o/r#3'
    expect('chain 1 the waits that a launcher answers',
           [step_line(ended(line)) for line in (
               plan, final, handed, f'**{plan}**', f'- `{handed}`', f'{plan}\n{final}',
               f'{final}\nIt is in the report.')],
           [('plan-review', None, 'o/r#3'), ('final-review', None, 'o/r#3'),
            ('junior-start', junior, 'o/r#3'), ('plan-review', None, 'o/r#3'),
            ('junior-start', junior, 'o/r#3'), ('final-review', None, 'o/r#3'),
            ('final-review', None, 'o/r#3')])
    expect('chain 2 every other end',
           [line for line in (
               '', 'Done.', f'WAITING junior {junior} on o/r#3', 'WAITING watch o/r#3',
               'WAITING junior-start on o/r#3', f'WAITING plan-review {junior} on o/r#3',
               'WAITING junior-start ses_short on o/r#3', 'WAITING plan-review on o/r',
               'WAITING plan-review on o/r#03', f'{plan}.', f'{plan} and a ruling',
               f'{plan}\nSTOP sonnet-fallback', f'{plan}\nWAITING ruling', f'I post {plan}')
            if step_line(ended(line)) is not None], [])

    ran = []
    real = os.execv
    os.execv = lambda path, words: ran.append(
        (path, words, signal.pthread_sigmask(signal.SIG_BLOCK, ()) & set(SIGNALS)))
    before = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    try:
        follow_on(ended(plan, agent='lane'))
        for fields in ({'agent': AGENT}, {'agent': SWEEP_ROLE}, {'exit': 1}, {'exit': 'timeout'},
                       {'exit': 'launcher error'}, {'exit': None}, {'seat_session': junior},
                       {'summary': None}, {'summary': 'session x\nexit 0\n\nDone.'}):
            follow_on(ended(plan, **fields))
    finally:
        os.execv = real
        signal.pthread_sigmask(signal.SIG_SETMASK, before)
    expect('chain 3 only a senior that ended well outside a seat goes on, with no signal blocked',
           ran,
           [(sys.executable, [sys.executable, '-I', os.path.join(ROOT, 'script', 'orchestrator'),
                              'chain', 'ses_' + '2' * 26], set())])

    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR')
    previous = {name: os.environ.get(name) for name in names}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['XDG_CACHE_HOME'] = tmp
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            policy = os.path.join(tmp, 'policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                # the limit ends the chain before it reads GitHub or the branch of this checkout
                f.write('[host]\nhelpers_per_slot = 0\nslots = 9\nper_owner = 9\ndisk_floor_gb = 0\n'
                        'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n'
                        '\n'
                        '[pass]\nstarts_per_day = 0\n')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: specify it')
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('FAKE_OPENCODE_')}
            env.update(OPENCODE_BIN=STAND_IN, FAKE_OPENCODE_EXPORT='1',
                       FAKE_OPENCODE_EXPORT_DIRECTORY=tmp, FAKE_OPENCODE_SAY=plan)
            env['PATH'] = gh_stand_in(tmp) + os.pathsep + env.get('PATH', '')

            def end_of(role):
                """`(session, whether its lock is held, what a chain said)` of a real run."""
                r = subprocess.run([os.path.abspath(__file__), 'start', tmp, brief, '--agent',
                                    role, '--parent', 'none', '--detach', '--pull-request',
                                    'o/r#3'], env=env, text=True, stdin=subprocess.DEVNULL,
                                   capture_output=True, timeout=120)
                session = session_of_text(r.stdout)
                subprocess.run([os.path.abspath(__file__), 'wait', session, '--timeout', '60'],
                               env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
                pid = (read_state(session_path(session, '.json')) or {}).get('launcher_pid')
                for _ in range(1200):
                    if not alive(pid):
                        break
                    time.sleep(0.05)
                with open(session_path(session, '.launcher'), encoding='utf-8') as f:
                    said = [line for line in f.read().splitlines()
                            if ' chain: ' in line or line.startswith('orchestrator: only ')]
                return session, launcher_running(session), [
                    line[line.index('chain: '):] if ' chain: ' in line else line for line in said]

            junior_end = end_of(AGENT)
            senior_end = end_of('senior-engineer')
            # Inside a launched session, as in a junior's gate, the chain is that session's
            # descendant and its guard refuses it, which shows the `exec` as well.
            line = (f'chain: {senior_end[0]} plan-review o/r#3 \u00b7 left to a pass: daily-limit'
                    if launcher_ancestor() is None else
                    "orchestrator: only a person changes the fleet's state; this is a session the "
                    'launcher started')
            expect('chain 4 the launcher of an ended senior becomes the chain, and a junior\'s not',
                   (junior_end[1:], senior_end[1:]), ((False, []), (False, [line])))
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


# Names: `selftest_seat_requests_fixtures`, `selftest_seat_requests_1` to
# `selftest_seat_requests_11` and the parts `seat-requests-1` to `seat-requests-11` are provisional,
# minted 2026-12-30 (UTC) by lane/1002-fast-selftest-parts.
@contextlib.contextmanager
def selftest_seat_requests_fixtures():
    """The fixtures of the seat-request cases: a seat's policy, a stand-in `gh`, a worktree and a
    brief, and helpers that run the launcher. A launched repo-owner seat queues a senior's start
    that outlives it (`--request`, #166): it is recorded and never run inside the seat, `drain`
    starts it after the seat has ended, the item is read again then, and each refusal queues
    nothing. No model, no network."""
    script = os.path.abspath(__file__)
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    q = shlex.quote
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')
    previous = {n: os.environ.get(n) for n in names}
    tmp = tempfile.mkdtemp()
    mark = lambda n: os.path.join(tmp, n)
    try:
        os.environ.update(XDG_CACHE_HOME=tmp, XDG_STATE_HOME=mark('state'),
                          AGENT_WORKFLOW_ORCHESTRATOR=mark('policy.toml'))
        for n in names[3:]:
            os.environ.pop(n, None)
        with open(mark('policy.toml'), 'w', encoding='utf-8') as f:
            f.write('[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 2\ndisk_floor_gb = 0\nreserve_usd = 1.0\n'
                    'unfinished_exempt = ["o/r"]\n\n[remediate]\nprune_command = ""\n')
        tree, brief, bindir = mark('tree'), mark('brief.md'), mark('bin')
        os.mkdir(tree)
        os.mkdir(bindir)
        gh_script = '''#!/usr/bin/env python3
import datetime, json, os, re, sys
args = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))

def now_stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def claims_path():
    return os.path.join(here, 'claims.json')

def load_claims():
    try:
        with open(claims_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

def save_claims(claims):
    with open(claims_path(), 'w') as f:
        json.dump(claims, f)

def next_comment_id(claims):
    ids = [c.get('id') for value in claims.values() for c in value
           if isinstance(c, dict) and type(c.get('id')) is int]
    return max(ids + [0]) + 1

if (len(args) == 5 and args[:2] == ['api', '--paginate']
        and args[2].startswith('orgs/') and args[2].endswith('/members?per_page=100')
        and args[3] == '--jq' and args[4] == '.[].login'):
    print('member')
    sys.exit(0)
if (len(args) == 4 and args[:3] == ['api', '--paginate', '--slurp']
        and args[3].startswith('repos/')):
    match = re.match(r'^repos/([^/]+/[^/]+)/issues/([0-9]+)/comments[?]per_page=100$', args[3])
    if match:
        key = match.group(1) + '#' + match.group(2)
        print(json.dumps([load_claims().get(key, [])]))
        sys.exit(0)
if (len(args) == 6 and args[:3] == ['api', '-X', 'POST']
        and args[3].startswith('repos/') and args[4] == '-f'
        and args[5].startswith('body=')):
    match = re.match(r'^repos/([^/]+/[^/]+)/issues/([0-9]+)/comments$', args[3])
    if match:
        claims = load_claims()
        key = match.group(1) + '#' + match.group(2)
        comment = {'id': next_comment_id(claims), 'body': args[5][len('body='):],
                   'created_at': now_stamp(),
                   'user': {'login': 'member', 'type': 'User'}}
        claims.setdefault(key, []).append(comment)
        save_claims(claims)
        print(json.dumps(comment))
        sys.exit(0)
if (len(args) == 4 and args[:3] == ['api', '-X', 'DELETE']
        and args[3].startswith('repos/')):
    match = re.match(r'^repos/([^/]+/[^/]+)/issues/comments/([0-9]+)$', args[3])
    if match:
        claims = load_claims()
        repository, cid = match.group(1), int(match.group(2))
        for key in list(claims):
            if key.startswith(repository + '#'):
                claims[key] = [c for c in claims[key] if c.get('id') != cid]
        save_claims(claims)
        print('{}')
        sys.exit(0)
if len(args) == 2 and args[0] == 'api' and re.fullmatch(r'repos/[^/]+/[^/]+', args[1]):
    print(json.dumps({'private': False}))
    sys.exit(0)
joined = ' '.join(args)
if 'issues(first' in joined:
    with open('@ISSUES@') as f:
        sys.stdout.write(f.read())
    sys.exit(0)
if 'timelineItems' in joined:
    with open('@TEST4@') as f:
        sys.stdout.write(f.read())
    sys.exit(0)
sys.exit(1)
'''
        gh_script = gh_script.replace('@ISSUES@', mark('issues.json'))
        gh_script = gh_script.replace('@TEST4@', mark('test4.json'))
        with open(os.path.join(bindir, 'gh'), 'w') as f:
            f.write(gh_script)
        os.chmod(os.path.join(bindir, 'gh'), 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(('FAKE_OPENCODE_', 'GIT_'))
               and k not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
        env.update(OPENCODE_BIN=STAND_IN, PATH=bindir + os.pathsep + env['PATH'],
                   FAKE_OPENCODE_PID_FILE=mark('pid'), GIT_CEILING_DIRECTORIES=tmp)

        def put_issues(*numbers, labels=('triaged',)):
            nodes = [{'number': n, 'labels': {'nodes': [{'name': one} for one in labels]}}
                     for n in numbers]
            with open(mark('issues.json'), 'w') as f:
                json.dump([{'data': {'repository': {'issues': {'nodes': nodes}}}}], f)

        def put_test4(*closers):
            with open(mark('test4.json'), 'w') as f:
                json.dump({'data': {'repository': {'issue': {
                    'blockedBy': {'nodes': []}, 'timelineItems': {'nodes': []},
                    'closedByPullRequestsReferences': {
                        'nodes': [{'state': state, 'number': 9,
                                   'isCrossRepository': False,
                                   'repository': {'nameWithOwner': 'o/r'},
                                   'author': {'__typename': 'User', 'login': 'm'}}
                                  for state in closers]}}}}}, f)

        def put_brief():
            with open(brief, 'w') as f:
                f.write('plan-review of o/r#9: requested work')

        def run(*args, **extra):
            return subprocess.run([script, *args], env=dict(env, **extra), text=True,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=120)

        def read(n):
            try:
                with open(mark(n)) as f:
                    return f.read().strip()
            except FileNotFoundError:
                return ''

        def result(n):
            return read(n + '.code'), (read(n + '.err') or read(n + '.out')).split('\n')[0]

        def call(n, *words):
            at = q(mark(n))
            return (f'env -u FAKE_OPENCODE_RUN {q(script)} {" ".join(words)} > {at}.out '
                    f'2> {at}.err; echo $? > {at}.code')

        def ask(*target, parent='"$ME"', role='senior-engineer', detach=True):
            return ('start', q(tree), q(brief), '--agent', role, '--parent', parent,
                    *(['--detach'] if detach else []), '--request', *target)

        def inside(role, n, lines):
            path, done = mark(n + '.sh'), mark(n + '.done')
            who = (f"ME=$({q(agent_id)} show $FAKE_OPENCODE_SESSION | "
                   f"awk '$1==\"agent\"{{print $2; exit}}')")
            with open(path, 'w') as f:
                f.write('\n'.join([who, f'echo "$ME" > {q(mark(n + "-me"))}', *lines,
                                   f'touch {q(done)}']) + '\n')
            target = (['--repository', 'o/r'] if role == SEAT_ROLE
                      else ['--pull-request', 'o/r#3'])
            r = run('start', tree, brief, '--agent', role, '--parent', 'none', '--detach',
                    *target, FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_RUN=f'sh {q(path)}',
                    FAKE_OPENCODE_RUN_DONE=done)
            session = session_of_text(r.stdout) or 'ses_missing'
            run('wait', session, '--timeout', '60')
            return session

        def unreadable():
            with open(mark('issues.json'), 'w') as f:
                f.write('x')

        orchestrator = load_orchestrator()
        state_path = orchestrator.default_state_path()
        queue = lambda: orchestrator.snapshot(state_path)['queue']
        folder = os.path.dirname(session_path('x', '.json'))
        copies = lambda: len([n for n in os.listdir(folder) if n.endswith(QUEUED_BRIEF)])
        asked = lambda n: read(n + '.out').rpartition('\nrequested ')[2]
        queued = lambda position: ('0', f'orchestrator: queued {position} ({REQUESTED_REASON})')

        put_issues(7, 8, 9)
        put_test4()
        put_brief()
        yield types.SimpleNamespace(
            script=script, agent_id=agent_id, q=q, tmp=tmp, mark=mark, tree=tree, brief=brief,
            bindir=bindir, env=env, run=run, read=read, result=result, call=call, ask=ask,
            inside=inside, put_issues=put_issues, put_test4=put_test4, put_brief=put_brief,
            unreadable=unreadable, orchestrator=orchestrator, state_path=state_path, queue=queue,
            folder=folder, copies=copies, asked=asked, queued=queued)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        shutil.rmtree(tmp, ignore_errors=True)


def selftest_seat_requests_1(expect):
    """A seat queues a start on a free slot, and none runs."""
    with selftest_seat_requests_fixtures() as f:
        f.inside(SEAT_ROLE, 'seat', [
            f.call('first', *f.ask('--issue', 'o/r#7')), f.call('status', 'status')])
        owner = f'opencode@{local_host()}/{f.read("seat-me")}'
        status = f.read('status.out').split('\n')
        expect('seat request 1 a seat queues a start on a free slot, and none runs',
               (f.result('first'), bool(re.fullmatch(SESSION_FORM, f.asked('first'))),
                'slots 1/4' in status, 'queue 1' in status,
                any(line.startswith(f'queued 1 owner={owner} lane=o/r#7 ') for line in status)),
               (f.queued(1), True, True, True, True))


def selftest_seat_requests_2(expect):
    """A second start on the issue is refused, one on a pull request queued."""
    with selftest_seat_requests_fixtures() as f:
        f.inside(SEAT_ROLE, 'seat', [
            f.call('first', *f.ask('--issue', 'o/r#7')),
            f.call('again', *f.ask('--issue', 'o/r#7')),
            f.call('second', *f.ask('--pull-request', 'o/r#8'))])
        expect('seat request 2 a second start on the issue is refused, one on a pull request queued',
               (f.result('again'), f.result('second')),
               (('2', 'opencode_junior: senior refused: a senior already runs or waits on o/r#7'),
                f.queued(2)))


def selftest_seat_requests_3(expect):
    """The bound of the seat counts what it queued, and leaves no copy."""
    with selftest_seat_requests_fixtures() as f:
        f.inside(SEAT_ROLE, 'seat', [
            f.call('first', *f.ask('--issue', 'o/r#7')),
            f.call('second', *f.ask('--pull-request', 'o/r#8')),
            f.call('third', *f.ask('--issue', 'o/r#9')), f'rm {f.q(f.brief)}'])
        owner = f'opencode@{local_host()}/{f.read("seat-me")}'
        expect('seat request 3 the bound of the seat counts what it queued, and leaves no copy',
               (f.result('third'), len(f.queue()), f.copies()),
               (('1', f'opencode_junior: not admitted (per_owner cap 2/2 for {owner}, queued '
                      'starts included); nothing was queued'), 2, 2))


def selftest_seat_requests_4(expect):
    """Drain starts it once the seat has ended, with the copied brief."""
    with selftest_seat_requests_fixtures() as f:
        f.inside(SEAT_ROLE, 'seat', [
            f.call('first', *f.ask('--issue', 'o/r#7')), f'rm {f.q(f.brief)}'])
        first = f.asked('first')
        owner = f'opencode@{local_host()}/{f.read("seat-me")}'
        gate, prompt = f.mark('gate'), f.mark('prompt')
        r = f.run('drain', FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_RUN_DONE=gate,
                  FAKE_OPENCODE_RUN=f'printf %s "$FAKE_OPENCODE_PROMPT" > {f.q(prompt)}; '
                                    f'while [ ! -f {f.q(gate)} ]; do sleep 0.05; done')
        for _ in range(1200):
            if os.path.exists(prompt):
                break
            time.sleep(0.05)
        going = f.run('wait', first, '--timeout', '0')
        rows = [(row['session'], row['owner'], row['lane'])
                for row in f.orchestrator.snapshot(f.state_path)['rows']]
        state = read_state(session_path(first, '.json')) or {}
        open(gate, 'w').close()
        ended = f.run('wait', first, '--timeout', '60')
        expect('seat request 4 drain starts it once the seat has ended, with the copied brief',
               (session_of_text(r.stdout), going.stdout.strip(), rows, state.get('issue'),
                state.get('seat_session'),
                'plan-review of o/r#9: requested work' in f.read('prompt'),
                f.read('prompt').split('\n')[0].endswith(f'Parent: {f.read("seat-me")}'),
                ended.stdout.split('\n')[0]),
               (first, f'lane {first} running o/r#7', [(first, owner, 'o/r#7')], 'o/r#7', None,
                True, True, f'lane {first} succeeded o/r#7'))


def selftest_seat_requests_5(expect):
    """Drain drops an issue that no lane may start on any more: not-open."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4()
        f.put_brief()
        f.inside(SEAT_ROLE, 'later', [f.call('later', *f.ask('--issue', 'o/r#7'))])
        f.put_issues(9)
        r = f.run('drain')
        expect('seat request 5 drain drops an issue that no lane may start on any more: not-open',
               (f.result('later') == f.queued(1), r.returncode, r.stdout.strip(),
                r.stderr.split('\n')[0].removeprefix(
                    'opencode_junior: dropped the queued start of o/r#7: senior refused: ')),
               (True, 0, 'orchestrator: queue empty', 'o/r#7 is not an open issue'))


def selftest_seat_requests_6(expect):
    """Drain drops an issue that no lane may start on any more: not-ready."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4()
        f.put_brief()
        f.inside(SEAT_ROLE, 'later', [f.call('later', *f.ask('--issue', 'o/r#7'))])
        f.put_issues(7, labels=('triaged', 'needs-bench'))
        r = f.run('drain')
        expect('seat request 5 drain drops an issue that no lane may start on any more: not-ready',
               (f.result('later') == f.queued(1), r.returncode, r.stdout.strip(),
                r.stderr.split('\n')[0].removeprefix(
                    'opencode_junior: dropped the queued start of o/r#7: senior refused: ')),
               (True, 0, 'orchestrator: queue empty',
                'o/r#7 is not ready: it is not triaged, is held, or is claimed'))


def selftest_seat_requests_7(expect):
    """Drain drops an issue that no lane may start on any more: test-4."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4()
        f.put_brief()
        f.inside(SEAT_ROLE, 'later', [f.call('later', *f.ask('--issue', 'o/r#7'))])
        f.put_test4('OPEN')
        r = f.run('drain')
        expect('seat request 5 drain drops an issue that no lane may start on any more: test-4',
               (f.result('later') == f.queued(1), r.returncode, r.stdout.strip(),
                r.stderr.split('\n')[0].removeprefix(
                    'opencode_junior: dropped the queued start of o/r#7: senior refused: ')),
               (True, 0, 'orchestrator: queue empty', 'test 4 refuses o/r#7: closedBy'))


def selftest_seat_requests_8(expect):
    """Drain drops an issue that no lane may start on any more: not-json."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4()
        f.put_brief()
        f.inside(SEAT_ROLE, 'later', [f.call('later', *f.ask('--issue', 'o/r#7'))])
        f.unreadable()
        r = f.run('drain')
        expect('seat request 5 drain drops an issue that no lane may start on any more: not-json',
               (f.result('later') == f.queued(1), r.returncode, r.stdout.strip(),
                r.stderr.split('\n')[0].removeprefix(
                    'opencode_junior: dropped the queued start of o/r#7: senior refused: ')),
               (True, 0, 'orchestrator: queue empty', 'o/r: the issue list is not JSON'))


def selftest_seat_requests_9(expect):
    """The same reading refuses the request itself, and the bound counts one owner's rows."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4('MERGED')
        f.inside(SEAT_ROLE, 'taken', [f.call('taken', *f.ask('--issue', 'o/r#7'))])
        expect('seat request 6 the same reading refuses the request itself',
               (f.result('taken'), f.queue()),
               (('2', 'opencode_junior: senior refused: test 4 refuses o/r#7: closedBy'), []))
        scratch = f.mark('most.json')
        rows = [f.orchestrator._row(mint_session(), who, 'l', pid) for who, pid in (
            ('o', os.getpid()), ('o', 0), ('p', os.getpid()))]
        f.orchestrator.save_state(scratch, {'rows': rows, 'queue': [], 'last_prune': None})
        answers = [f.orchestrator.enqueue(scratch, {}, 'o', 'l', 'why', most)
                   for most in (1, 2, 2, None)]
        expect('seat request 9 the bound counts live rows and queued starts of that owner alone',
               ([(one['position'], one['reason']) for one in answers],
                len(f.orchestrator.snapshot(scratch)['queue'])),
               ([(None, 'per_owner cap 1/1 for o, queued starts included'), (1, 'why'),
                 (None, 'per_owner cap 2/2 for o, queued starts included'), (2, 'why')], 2))


def selftest_seat_requests_10(expect):
    """The form, the repository and the parent are held."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4()
        f.put_brief()
        form = ('1', 'opencode_junior: --request needs --detach, --agent senior-engineer or '
                     '--agent lane, and --issue or --pull-request, and no --model or --session')
        issue = ('--issue', 'o/r#7')
        f.inside(SEAT_ROLE, 'forms', [
            f.call('no-detach', *f.ask(*issue, detach=False)), f.call('no-target', *f.ask()),
            f.call('model', *f.ask(*issue, '--model', FLASH)),
            f.call('opus', *f.ask(*issue, '--model', CLAUDE_OPUS)),
            f.call('role', *f.ask(*issue, role='junior-engineer')),
            f.call('other', *f.ask('--issue', 'o/other#7')),
            f.call('other-pr', *f.ask('--pull-request', 'o/other#7')),
            f.call('parent', *f.ask(*issue, parent='none')), f.call('drain', 'drain')])
        me = f.read('forms-me')
        expect('seat request 7 the form, the repository and the parent are held',
               ([f.result(n) for n in ('no-detach', 'no-target', 'model', 'opus', 'role')],
                f.result('other'), f.result('other-pr'), f.result('parent'), f.result('drain'),
                f.queue()),
               ([form] * 5,
                ('1', "opencode_junior: --issue o/other#7 is not this seat's repository o/r"),
                ('1', "opencode_junior: --pull-request o/other#7 is not this seat's repository "
                      'o/r'),
                ('1', f"opencode_junior: a seat lane needs --parent {me}, the seat's own agent"),
                ('1', 'opencode_junior: drain is refused inside a lane session: a session the '
                      'launcher started cannot start another'), []))


def selftest_seat_requests_11(expect):
    """No other role and no caller outside a seat may ask."""
    with selftest_seat_requests_fixtures() as f:
        f.put_issues(7)
        f.put_test4()
        f.put_brief()
        issue = ('--issue', 'o/r#7')
        for role in ('shepherd', 'senior-engineer', AGENT):
            f.inside(role, role, [f.call(role + '-ask', *f.ask('--pull-request', 'o/r#7'))])
        outside = f.run('start', f.tree, f.brief, '--agent', 'lane', '--parent', 'none',
                        '--detach', '--request', *issue)
        only = ('opencode_junior: --request queues a start for a repo-owner seat that the launcher '
                'started, and only from inside it')
        expect('seat request 8 no other role and no caller outside a seat may ask',
               ([f.result(role + '-ask') for role in ('shepherd', 'senior-engineer', AGENT)],
                (outside.returncode, outside.stderr.split('\n')[0]), f.queue()),
               ([('1', only)] * 3, (1, only), []))


def selftest_shepherd_seniors(expect):
    """A launched shepherd's start of a standard lane's senior is queued and never run inside
    it, its brief is copied, a second senior on the pull request is refused, and the other
    refusals and the gate still hold (#323). No model, no network."""
    script = os.path.abspath(__file__)
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    q = shlex.quote
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')
    previous = {n: os.environ.get(n) for n in names}
    releases, tmp = [], tempfile.mkdtemp()
    mark = lambda n: os.path.join(tmp, n)
    try:
        os.environ.update(XDG_CACHE_HOME=tmp, XDG_STATE_HOME=mark('state'))
        for n in names[3:]:
            os.environ.pop(n, None)
        with open(mark('policy.toml'), 'w', encoding='utf-8') as f:
            f.write('[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 2\ndisk_floor_gb = 0\nreserve_usd = 1.0\n\n'
                    '[remediate]\nprune_command = ""\n\n')
        os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = mark('policy.toml')
        tree = mark('tree')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('FAKE_OPENCODE_', 'GIT_'))
               and k not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
        env.update(OPENCODE_BIN=STAND_IN, FAKE_OPENCODE_EXPORT='1',
                   FAKE_OPENCODE_EXPORT_DIRECTORY=tree, FAKE_OPENCODE_PID_FILE=mark('pid'))
        bindir = mark('bin'); os.mkdir(bindir)
        with open(os.path.join(bindir, 'gh'), 'w') as f:
            f.write(f'#!/bin/sh\n'
                    f'if [ "$1" = api ]; then\n'
                    f'  case "$2" in\n'
                    f'    repos/*/issues/*) ;;\n'
                    f'    repos/*/*) printf \'%s\\n\' \'{{"private": false}}\'; exit 0;;\n'
                    f'  esac\n'
                    f'fi\n'
                    f'[ "$1 $2" = "api graphql" ] && exit 1\n'
                    f'exec cat {q(mark("answer.json"))}\n')
        os.chmod(os.path.join(bindir, 'gh'), 0o755)
        env['PATH'] = bindir + os.pathsep + env['PATH']
        with open(mark('answer.json'), 'w') as f:
            json.dump({'state': 'OPEN', 'body': '**Owner:** `none`\n'}, f)
        def tree_at(path):
            for words in (['init', '-q', '-b', 'lane/x', path],
                          ['-C', path, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=env, check=True, capture_output=True)
        tree_at(tree)
        brief, other = mark('brief.md'), mark('other-brief.md')
        senior_brief = mark('senior-brief.md')
        senior_text = 'plan-review of o/r#9: senior work'
        for path, text in ((brief, 'plan-review of o/r#9: carry it out'), (other, 'plan-review of o/r#9: other work'),
                           (senior_brief, senior_text)):
            with open(path, 'w') as f:
                f.write(text)
        ids, orchestrator = load_agent_id(), load_orchestrator()
        other_agent = ids.mint(ids.default_ledger(), None, 'opencode', handle=mint_session(),
                               model=FLASH, agent_type=AGENT)
        def run(*args, **extra):
            return subprocess.run([script, *args], env=dict(env, **extra), text=True,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        def read(n):
            try:
                return open(mark(n)).read().strip()
            except FileNotFoundError:
                return ''
        def result(n):
            return read(n + '.code'), (read(n + '.err') or read(n + '.out')).split('\n')[0]
        def call(n, *words):
            at = q(mark(n))
            return (f'env -u FAKE_OPENCODE_RUN {q(script)} {" ".join(words)} > {at}.out '
                    f'2> {at}.err; echo $? > {at}.code')
        def inside(role, n, lines, wait=True):
            path, done = mark(n + '.sh'), mark(n + '.done')
            who = (f"ME=$({q(agent_id)} show $FAKE_OPENCODE_SESSION | "
                   f"awk '$1==\"agent\"{{print $2; exit}}')")
            with open(path, 'w') as f:
                f.write('\n'.join([who, *lines, f'touch {q(done)}']) + '\n')
            r = run('start', tree, brief, '--agent', role, '--parent', 'none', '--detach',
                    '--pull-request', 'o/r#3', FAKE_OPENCODE_SAY='done',
                    FAKE_OPENCODE_RUN=f'sh {q(path)}', FAKE_OPENCODE_RUN_DONE=done)
            session = session_of_text(r.stdout)
            if wait and session:
                run('wait', session, '--timeout', '60')
            return session
        def wait_file(path, seconds=60):
            for _ in range(int(seconds / 0.05)):
                if os.path.exists(path):
                    return
                time.sleep(0.05)
            expect(f'shepherd senior wait for {os.path.basename(path)}', 'timed out', 'found')
        def touch(path):
            with open(path, 'w'):
                pass
        def start_args(brief_path, parent='"$ME"', pull='o/r#7', detach=True, model=None):
            words = ['start', q(tree), q(brief_path), '--agent', 'senior-engineer',
                     '--parent', parent]
            words += ['--detach'] if detach else []
            words += ['--pull-request', pull] if pull is not None else []
            return tuple(words + (['--model', model] if model else []))

        queued_done, drained = mark('queued_done'), mark('drained')
        second_done = mark('second_done')
        shep_gate, prompt_file = mark('shep_gate'), mark('senior-prompt')
        senior_release = mark('senior-release')
        releases.extend([queued_done, drained, second_done, shep_gate, senior_release])
        shepherd_session = inside('shepherd', 'sweep', [
            f'echo "$ME" > {q(mark("shepherd-me"))}', call('queued7', *start_args(senior_brief)),
            call('inside-status', 'status'), call('queued7b', *start_args(other)),
            call('queued2-status', 'status'), f'rm -f {q(senior_brief)}',
            f'touch {q(queued_done)}', f'while [ ! -f {q(drained)} ]; do sleep 0.05; done',
            call('running7b', *start_args(other)), call('running2-status', 'status'),
            f'touch {q(second_done)}',
            f'while [ ! -f {q(shep_gate)} ]; do sleep 0.05; done'], wait=False)
        wait_file(queued_done)
        shep_agent = read('shepherd-me') or 'unknown'
        owner = owner_of(ids, shep_agent) if shep_agent != 'unknown' else 'unknown'
        inside_status = read('inside-status.out').split('\n')
        expect('shepherd senior 1 a launched shepherd queues its start on a free slot',
               (result('queued7'), 'slots 1/4' in inside_status, 'queue 1' in inside_status),
               (('0', "orchestrator: queued 1 (a shepherd's senior starts from the queue)"),
                True, True))
        senior_run = mark('senior_run.sh')
        with open(senior_run, 'w') as f:
            f.write(f'#!/bin/sh\nprintf %s "$FAKE_OPENCODE_PROMPT" > {q(prompt_file)}\n'
                    f'while [ ! -f {q(senior_release)} ]; do sleep 0.05; done\n')
        drained_start = run('drain', FAKE_OPENCODE_RUN=f'sh {q(senior_run)}',
                            FAKE_OPENCODE_RUN_DONE=senior_release, FAKE_OPENCODE_SAY='done')
        senior_session = session_of_text(drained_start.stdout) or 'ses_missing'
        wait_file(prompt_file)
        outside_status = run('status').stdout.split('\n')
        row = any(line.startswith(f'row {senior_session} ') and f' owner={owner} ' in line
                  and ' agent=senior-engineer ' in line and ' target=o/r#7 ' in line
                  and ' alive=yes' in line for line in outside_status)
        expect('shepherd senior 2 drain starts the queued senior under the shepherd owner',
               (drained_start.returncode, drained_start.stdout.split('\n')[0],
                'slots 2/4' in outside_status, 'queue 0' in outside_status, row),
               (0, f'session {senior_session}', True, True, True))
        prompt = read('senior-prompt'); first = prompt.split('\n')[0]
        expect('shepherd senior 3 the copied brief reaches the senior and names the shepherd',
               (os.path.exists(senior_brief), senior_text in prompt,
                first.startswith('Agent: ') and first.endswith(f' · Parent: {shep_agent}')),
               (False, True, True))
        touch(drained); wait_file(second_done)
        queued2 = read('queued2-status.out').split('\n')
        running2 = read('running2-status.out').split('\n')
        refused = ('2', 'opencode_junior: senior refused: a senior already runs or waits on o/r#7')
        expect('shepherd senior 5 a second senior on the pull request is refused both times',
               (result('queued7b'), 'queue 1' in queued2, result('running7b'),
                'queue 0' in running2),
               (refused, True, refused, True))
        touch(shep_gate)
        shepherd_wait = (run('wait', shepherd_session, '--timeout', '60')
                         if shepherd_session else None)
        running = run('wait', senior_session, '--timeout', '0')
        touch(senior_release)
        ended = run('wait', senior_session, '--timeout', '60')
        expect('shepherd senior 4 the senior outlives the shepherd and wait gives its end',
               (shepherd_wait.returncode if shepherd_wait else None, running.returncode,
                running.stdout.strip(), ended.returncode, ended.stdout.split('\n')[0]),
               (0, 2, f'senior-engineer {senior_session} running o/r#7', 0,
                f'senior-engineer {senior_session} ended o/r#7'))
        no_detach = ('--detach is refused inside a lane session: the detached launcher dies with '
                     'this tool call; launch the child from the session that started this one')
        inside('shepherd', 'checks', [
            f'echo "$ME" > {q(mark("checks-me"))}',
            call('bad-model', *start_args(brief, model=FLASH)),
            call('bad-parent', *start_args(brief, parent=q(other_agent))),
            call('no-detach', *start_args(brief, detach=False)),
            call('no-pr', *start_args(brief, pull=None)), call('checks-status', 'status')])
        checks_me = read('checks-me') or 'unknown'
        flags = ('a senior that a shepherd starts needs --detach and --pull-request, and no '
                 '--session')
        expect('shepherd senior 6 a shepherd start needs the route and its own parent',
               (result('bad-model'), result('bad-parent'), result('no-detach'), result('no-pr'),
                'queue 0' in read('checks-status.out').split('\n')),
               (('1', "opencode_junior: a senior that a shepherd starts runs on its role's "
                      'route; drop --model'),
                ('1', f"opencode_junior: a senior that a shepherd starts needs --parent "
                      f"{checks_me}, the shepherd's own agent"),
                ('1', 'opencode_junior: ' + flags), ('1', 'opencode_junior: ' + flags), True))
        sweep = start_args(brief)
        inside('senior-engineer', 'nested-senior', [call('nested-senior-start', *sweep)])
        inside('junior-engineer', 'nested-junior', [call('nested-junior-start', *sweep)])
        expect('shepherd senior 7 the same start inside a senior or junior is refused as before',
               (result('nested-senior-start'), result('nested-junior-start'),
                'queue 0' in run('status').stdout.split('\n')),
               (('1', 'opencode_junior: ' + no_detach),
                ('1', 'opencode_junior: ' + no_detach), True))
        inside('shepherd', 'refusals', [
            call('cont-refused', 'continue', q(tree), 'ses_' + '0' * 26, 'message'),
            call('drain-refused', 'drain'),
            call('jr-refused', 'start', q(tree), q(brief), '--agent', 'junior-engineer', '--parent',
                 '"$ME"', '--detach', '--pull-request', 'o/r#7'), call('refused-status', 'status'),
            f'XDG_STATE_HOME={q(mark("no-rows"))} ' + call('no-row', *start_args(brief))])
        expect('shepherd senior 8 continue, drain and a junior start inside a shepherd refuse',
               (result('cont-refused'), result('drain-refused'), result('jr-refused'),
                'queue 0' in read('refused-status.out').split('\n')),
               (('1', 'opencode_junior: continue is refused inside a lane session: a session '
                      'the launcher started cannot run another'),
                ('1', 'opencode_junior: drain is refused inside a lane session: a session the '
                      'launcher started cannot start another'),
                ('1', 'opencode_junior: ' + no_detach), True))
        expect('shepherd senior 11 a shepherd that holds no row keeps the nested refusal',
               result('no-row'), ('1', 'opencode_junior: ' + no_detach))
        tree2 = mark('tree2'); tree_at(tree2)
        lane8 = os.path.basename(os.path.realpath(tree2))
        first8, second8 = mint_session(), mint_session()
        started8_marker, release8 = mark('senior8-started'), mark('senior8-release')
        releases.extend([started8_marker, release8])
        def entry8(session):
            return {'worktree': os.path.abspath(tree2), 'brief': os.path.abspath(brief),
                    'model': None, 'title': None, 'timeout': DEFAULT_TIMEOUT,
                    'session': session, 'detach': True, 'pull_request': 'o/r#8',
                    'parent': shep_agent, 'agent': 'senior-engineer', 'repository': None,
                    'line': False, 'issue': None, 'swept_by': shepherd_session}
        state_path = orchestrator.default_state_path()
        orchestrator.enqueue(state_path, entry8(first8), owner, lane8, SWEPT_REASON)
        orchestrator.enqueue(state_path, entry8(second8), owner, lane8, SWEPT_REASON)
        senior8_run = mark('senior8_run.sh')
        with open(senior8_run, 'w') as f:
            f.write(f'#!/bin/sh\ntouch {q(started8_marker)}\n'
                    f'while [ ! -f {q(release8)} ]; do sleep 0.05; done\n')
        drain8 = run('drain', FAKE_OPENCODE_RUN=f'sh {q(senior8_run)}',
                     FAKE_OPENCODE_RUN_DONE=release8, FAKE_OPENCODE_SAY='done')
        started8 = session_of_text(drain8.stdout) or 'ses_missing'
        wait_file(started8_marker)
        status8 = run('status').stdout.split('\n')
        rows8 = [line for line in status8 if ' target=o/r#8 ' in line]
        expect('shepherd senior 9 drain drops the first entry and starts the second',
               (drain8.returncode, drain8.stdout.split('\n')[0],
                f'opencode_junior: dropped the queued start of {lane8}: senior refused: a '
                f'senior already runs or waits on o/r#8' in drain8.stderr, len(rows8),
                len([line for line in rows8 if line.startswith(f'row {started8} ')]),
                'queue 0' in status8),
               (0, f'session {second8}', True, 1, 1, True))
        touch(release8); run('wait', second8, '--timeout', '60')
        paused_waiting, paused_go = mark('paused-waiting'), mark('paused-go')
        releases.extend([paused_waiting, paused_go])
        paused_shepherd = inside('shepherd', 'paused', [
            f'touch {q(paused_waiting)}', f'while [ ! -f {q(paused_go)} ]; do sleep 0.05; done',
            call('paused-start', *start_args(brief)), call('paused-status', 'status')], wait=False)
        wait_file(paused_waiting)
        since = orchestrator.set_gate(orchestrator.PAUSED)[1]
        try:
            touch(paused_go)
            if paused_shepherd:
                run('wait', paused_shepherd, '--timeout', '60')
            paused_result = result('paused-start')
            paused_status = read('paused-status.out').split('\n')
        finally:
            orchestrator.set_gate(orchestrator.STARTED)
        expect('shepherd senior 10 a closed gate refuses the start and queues nothing',
               (paused_result, 'queue 0' in paused_status),
               (('2', f'opencode_junior: the fleet is paused since {since}; a person runs '
                      f'script/orchestrator start'), True))
        def unreadable(pull_request, session):
            raise Failure('bad\nstate ' + 'x' * 300)
        def closed(*_args):
            raise orchestrator.GateClosed('closed under the start')
        def refusal_of(thunk):
            try:
                return 'no refusal', thunk()
            except (Failure, Refusal) as err:
                return type(err).__name__, str(err)
        copies = lambda: [n for n in os.listdir(os.path.dirname(session_path('x', '.json')))
                          if n.endswith(QUEUED_BRIEF)]
        real = {n: globals()[n] for n in ('senior_present', 'load_orchestrator')}
        around = {n: os.environ.get(n) for n in ('OPENCODE_BIN', 'PATH')}
        try:
            globals()['senior_present'] = unreadable
            unread = refusal_of(lambda: refuse_second_senior('o/r#9', 'ses_x'))
            globals()['senior_present'] = lambda pull_request, session: False
            orchestrator.enqueue = closed
            globals()['load_orchestrator'] = lambda: orchestrator
            os.environ.update(OPENCODE_BIN=STAND_IN, PATH=env['PATH'])
            before = copies()
            late = refusal_of(lambda: start_run(
                queued_start({'args': dict(entry8(None), pull_request='o/r#9')}), None, []))
        finally:
            globals().update(real)
            for n, value in around.items():
                os.environ.pop(n, None) if value is None else os.environ.__setitem__(n, value)
        expect('shepherd senior 12 a state that cannot be read refuses the senior',
               unread, ('SeniorRefused', ('senior refused: bad state ' + 'x' * 300)[:216]))
        expect('shepherd senior 13 a gate that closes at the queue leaves no copied brief',
               (late, copies() == before), (('Refusal', 'closed under the start'), True))
    finally:
        for path in releases:
            with contextlib.suppress(OSError):
                open(path, 'w').close()
        directory = os.path.dirname(session_path('x', '.json'))
        cached = os.listdir(directory) if os.path.isdir(directory) else []
        roots = {s['launcher_pid'] for n in cached if n.endswith('.json')
                 for s in [read_state(os.path.join(directory, n)) or {}]
                 if isinstance(s.get('launcher_pid'), int) and launcher_running(n[:-len('.json')])}
        table = process_table()
        while True:
            more = {pid for pid, ppid in table.items() if ppid in roots and pid not in roots}
            if not more:
                break
            roots |= more
        for pid in roots:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
        for name, value in previous.items():
            os.environ.pop(name, None) if value is None else os.environ.__setitem__(name, value)
        shutil.rmtree(tmp, ignore_errors=True)


def selftest_busy(expect):
    """A start refuses a worktree where another writing run works (#388), and `status` lists each
    live `continue`. The locks are the test's own; no model, no network."""
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'FAKE_OPENCODE_EXPORT', 'FAKE_OPENCODE_EXPORT_DIRECTORY',
             'PATH')
    saved = {name: os.environ.get(name) for name in names}
    real_run_junior = globals()['run_junior']
    real_loader = globals()['load_orchestrator']
    held = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            os.environ['PATH'] = gh_stand_in(tmp) + os.pathsep + os.environ.get('PATH', '')
            os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, 'cache')
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(tmp, 'agents.jsonl')
            os.environ.pop('FAKE_OPENCODE_EXPORT', None)
            os.environ.pop('FAKE_OPENCODE_EXPORT_DIRECTORY', None)
            policy = os.path.join(tmp, 'policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 9\nper_owner = 9\ndisk_floor_gb = 0\nreserve_usd = 1.0\n'
                        'unfinished_exempt = ["o/r#9"]\n\n[remediate]\nprune_command = ""\n')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            work, elsewhere, link = (os.path.join(tmp, name) for name in ('work', 'else', 'link'))
            os.mkdir(work)
            os.mkdir(elsewhere)
            os.symlink(work, link)
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: carry it out')
            orchestrator = load_orchestrator()
            path = orchestrator.default_state_path()
            ids = load_agent_id()
            globals()['run_junior'] = lambda *a, override=None, host=None, ceiling=None, \
                memory=None, seconds=0, resets_timeout=False: ('', 0, 0)

            def state_of(rows=(), queue=()):
                orchestrator.save_state(path, {'rows': list(rows), 'queue': list(queue),
                                               'last_prune': None})

            def row(session, pid=None, **fields):
                return {'session': session, 'owner': 'none', 'lane': 'lane',
                        'started': '2026-01-01T00:00:00Z', 'heartbeat': '2026-01-01T00:00:00Z',
                        'pid': os.getpid() if pid is None else pid, **fields}

            def ledger_rows():
                return len(ids.read_rows(ids.default_ledger()))

            def hold(session, state=None):
                if state is not None:
                    write_state(session_path(session, '.json'), {'session': session, **state})
                held[session] = take_lock(session_path(session, '.lock'))

            def let_go():
                for session, fd in list(held.items()):
                    os.close(fd)
                    for ending in ('.lock', '.json'):
                        with contextlib.suppress(FileNotFoundError):
                            os.unlink(session_path(session, ending))
                    del held[session]

            def arguments(**fields):
                values = {'worktree': work, 'brief': brief, 'parent': 'none', 'timeout': 30,
                          'agent': 'senior-engineer', 'pull_request': 'o/r#3'}
                values.update(fields)
                return queued_start({'args': values})

            def outcome_of(thunk):
                """Exit, first line on stderr, the rows' sessions, the queue's length and the rows
                the ledger gained, with the refusals handled as `main` does."""
                out, err = io.StringIO(), io.StringIO()
                before = ledger_rows()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        code = thunk()
                    except Refusal as exc:
                        print(f'opencode_junior: {exc}', file=sys.stderr)
                        code = 2
                    except Failure as exc:
                        print(f'opencode_junior: {exc}', file=sys.stderr)
                        code = 1
                state = orchestrator.load_state(path)
                return (code, err.getvalue().split('\n')[0],
                        [each['session'] for each in state['rows']], len(state['queue']),
                        ledger_rows() - before)

            def start(**fields):
                return outcome_of(lambda: run_start(arguments(**fields)))

            def refused(session, rows=()):
                return (2, f'opencode_junior: the junior-engineer {session} still runs in {work}; '
                           'nothing started', list(rows), 0, 0)

            def started(rows=()):
                return (0, '', list(rows), 0, 1)

            junior = {'agent': AGENT, 'worktree': work, 'status': 'ended'}
            other = mint_session()
            got = []
            for fields in ({}, {'worktree': link}, {'worktree': elsewhere}):
                state_of([row(other, writes=True, dir=work)])
                got.append(start(**fields))
            with subprocess.Popen(['true']) as ended:
                pass
            state_of([row(other, ended.pid, writes=True, dir=work)])
            got.append(start())
            # the dead row is gone at admission, which says so
            stale = f'orchestrator: reclaimed stale row {other} (pid {ended.pid} gone)'
            expect('busy row', got, [refused(other, [other]), refused(other, [other]),
                                     started([other]), (0, stale, [], 0, 1)])

            state_of()
            hold(other, junior)
            got = [start()]
            let_go()
            os.environ['FAKE_OPENCODE_EXPORT'] = '1'
            os.environ['FAKE_OPENCODE_EXPORT_DIRECTORY'] = work
            hold(other)
            got.append(start())
            del os.environ['FAKE_OPENCODE_EXPORT']
            got.append(start())
            let_go()
            expect('busy continue', got, [refused(other), refused(other), started()])

            hold(other, junior)
            got = [start(agent=REVIEW_ROLE), start(agent='research-gatherer'),
                   start(agent=SWEEP_ROLE), start(pull_request=None, issue='o/r#9'),
                   start(agent=AGENT, pull_request=None)]
            let_go()
            expect('busy exempt', got, [started()] * 5)

            got = []
            for fields in ({'agent': REVIEW_ROLE}, {'agent': SEAT_ROLE},
                           {'agent': 'senior-engineer', 'issue': 'o/r#9'}):
                hold(other, {'worktree': work, **fields})
                got.append(start())
                let_go()
            expect('busy other', got, [started()] * 3)

            mine = mint_session()
            state_of([row(mine)])
            hold(other, junior)
            slept = []

            def release_it(seconds):
                slept.append(seconds)
                if other in held:
                    let_go()

            got = outcome_of(lambda: claim_directory(path, mine, work, True, True,
                                                     sleep=release_it))
            let_go()
            expect('busy ending', (got, bool(slept)), ((None, '', [mine], 0, 0), True))

            second = mint_session()
            state_of(queue=[
                {'requested': f'2026-01-01T00:00:0{number}Z', 'owner': 'none', 'lane': lane,
                 'args': {'worktree': tree, 'brief': brief, 'parent': 'none', 'timeout': 30,
                          'agent': 'senior-engineer', 'pull_request': 'o/r#3',
                          'session': session}}
                for number, lane, tree, session in ((1, 'first', work, mine),
                                                    (2, 'second', elsewhere, second))])
            hold(other, junior)
            got = outcome_of(lambda: run_drain(None))
            let_go()
            expect('busy queue', got,
                   (0, f'opencode_junior: dropped the queued start of first: the junior-engineer '
                       f'{other} still runs in {work}; nothing started', [], 0, 1))

            state_of([row(mine), row(second)])

            def race():
                reader, writer = os.pipe()
                sys.stdout.flush()
                sys.stderr.flush()
                children = []
                for session in (mine, second):
                    pid = os.fork()
                    if pid == 0:
                        code = 1
                        try:
                            os.read(reader, 1)
                            claim_directory(path, session, work, True, True)
                            code = 0
                        except Busy:
                            code = 2
                        finally:
                            os._exit(code)
                    children.append(pid)
                os.write(writer, b'gg')
                codes = [os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) for pid in children]
                os.close(reader)
                os.close(writer)
                return sorted(codes)

            got = outcome_of(race)
            expect('busy race',
                   (got, sum('writes' in each for each in orchestrator.load_state(path)['rows'])),
                   (([0, 2], '', [mine, second], 0, 0), 1))

            def dead_row(pid):
                state_of([row(mine), row(other, pid, writes=True, dir=work)])
                got = outcome_of(lambda: claim_directory(path, mine, work, True, True))
                kept = orchestrator.load_state(path)['rows'][0]
                return got, kept.get('writes'), kept.get('dir')

            with subprocess.Popen(['true']) as ended:
                pass
            expect('busy dead row', [dead_row(ended.pid), dead_row(os.getpid())],
                   [((None, '', [mine, other], 0, 0), True, work),
                    ((2, f'opencode_junior: the junior-engineer {other} still runs in {work}; '
                         'nothing started', [mine, other], 0, 0), None, None)])

            first_row, second_row = mint_session(), mint_session()
            state_of([row(mine)] + [row(each, writes=True, dir=elsewhere)
                                    for each in (first_row, second_row)])
            hold(first_row)
            hold(second_row)
            exported = []
            real_export = globals()['export_session']
            globals()['export_session'] = lambda binary, session, cwd: exported.append(session)
            try:
                got = outcome_of(lambda: claim_directory(path, mine, work, True, True))
            finally:
                globals()['export_session'] = real_export
            let_go()
            expect('busy known rows', (got, exported),
                   ((None, '', [mine, first_row, second_row], 0, 0), []))

            listed, rowed, probed = sorted(mint_session() for _ in range(3))
            admitted = mint_session()

            def shown():
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = run_status(None)
                lines = out.getvalue().split('\n')
                return (code, [line for line in lines
                               if line.startswith(('slots ', 'continues ', 'continue '))])

            def seen():
                result = []
                got = outcome_of(lambda: result.append(shown()) or result[0][0])
                return got, result[0][1]

            state_of([row(rowed, writes=True, dir=work)])
            hold(listed, {**junior, 'pull_request': 'o/r#3'})
            hold(rowed)
            os.makedirs(os.path.dirname(session_path(probed, '.lock')), exist_ok=True)
            probe = os.open(session_path(probed, '.lock'), os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(probe, fcntl.LOCK_SH)
            try:
                got = [seen()]
            finally:
                os.close(probe)
                os.unlink(session_path(probed, '.lock'))
            let_go()
            state_of()
            got.append(seen())
            module = load_orchestrator()

            def credit_state():
                state_of([row(admitted, writes=True, dir=work)])
                hold(admitted)
                return None, 0.0

            module.credit_state = credit_state
            globals()['load_orchestrator'] = lambda: module
            got.append(seen())
            globals()['load_orchestrator'] = real_loader
            let_go()
            line = (f'continue {listed} agent={AGENT} target=o/r#3 last_event=unknown '
                    f'dir={work}')
            # the last view's `slots` line is the first snapshot's, taken before the admission
            expect('status continues', got,
                   [((0, '', [rowed], 0, 0), ['slots 1/9', 'continues 1', line]),
                    ((0, '', [], 0, 0), ['slots 0/9', 'continues 0']),
                    ((0, '', [admitted], 0, 0), ['slots 0/9', 'continues 0'])])
    finally:
        globals()['run_junior'] = real_run_junior
        globals()['load_orchestrator'] = real_loader
        for fd in held.values():
            os.close(fd)
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_flash_host(expect):
    """`flash_host` against fake_opencode: what `OPENCODE_CONFIG_CONTENT` each run is given, and
    what a bad value refuses. `wait` has 300 seconds and each `subprocess` 360, above the 90
    seconds that the launcher gives a detached start, so a loaded host fails a correct run only
    when it takes longer than one of these limits (#674)."""
    script = os.path.abspath(__file__)
    both = [model.partition('/')[2] for model in (FLASH, FLASH_EARLIER)]
    sessions = ['ses_' + digit * 26 for digit in '1234']
    first, second, third, detached = sessions

    def override_of(gateway):
        return {'providers': {'vercel': {'models': {
            name: {'body': {'providerOptions': {'gateway': gateway}}} for name in both}}}}

    def parsed(text):
        """The JSON of `text`, or `text` itself when it holds none, such as `unset`."""
        try:
            return json.loads(text)
        except (TypeError, ValueError):
            return text

    def models_of(text):
        try:
            return parsed(text)['providers']['vercel']['models']
        except (KeyError, TypeError):
            return {}

    with tempfile.TemporaryDirectory() as tmp:
        brief = os.path.join(tmp, 'brief.md')
        with open(brief, 'w', encoding='utf-8') as f:
            f.write('plan-review of o/r#9: do the thing')
        policy = os.path.join(tmp, 'policy.toml')
        seen = os.path.join(tmp, 'seen')
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
               and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                               'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')}
        env.update(OPENCODE_BIN=STAND_IN,
                   # a home of its own, so that no file above the folder is named to a run
                   HOME=os.path.realpath(tmp),
                   XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                   XDG_STATE_HOME=os.path.join(tmp, 'state'),
                   XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                   AGENT_WORKFLOW_ORCHESTRATOR=policy,
                   AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                   INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-installation-tokens.toml'),
                   GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(tmp)),
                   OPENCODE_CONFIG_CONTENT='{"default_agent":"orchestrator"}',
                   FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='done',
                   FAKE_OPENCODE_RUN=('printf %s "${OPENCODE_CONFIG_CONTENT-unset}" > '
                                      + shlex.quote(seen)),
                   FAKE_OPENCODE_RUN_DONE=brief)
        ids = load_agent_id()
        for session in sessions:
            ids.mint(env['AGENT_WORKFLOW_LEDGER'], None, 'opencode', handle=session, model=FLASH,
                     agent_type=AGENT)
        cache = os.path.join(env['XDG_CACHE_HOME'], 'agent_workflow', 'opencode', 'sessions')
        state_file = os.path.join(env['XDG_STATE_HOME'], 'agent_workflow', 'orchestrator.json')

        def set_policy(host=None, slots=1024):
            with open(policy, 'w', encoding='utf-8') as f:
                f.write(f'[host]\nhelpers_per_slot = 0\nslots = {slots}\nper_owner = 1024\ndisk_floor_gb = 0\n'
                        + ('' if host is None else f'flash_host = "{host}"\n')
                        + '\n[remediate]\nprune_command = ""\n')

        def run(*args):
            """The launcher's result, and what opencode was given, or None when none ran."""
            if os.path.exists(seen):
                os.remove(seen)
            r = subprocess.run([script, *args], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=360)
            given = None
            if os.path.exists(seen):
                with open(seen, encoding='utf-8') as f:
                    given = f.read()
            return r, given

        def waited(session, *args):
            """What opencode was given by the detached run `args` of `session`. A run that did not
            start or end raises with what the launcher said."""
            r = run(*args)[0]
            if r.returncode == 0:
                r = subprocess.run([script, 'wait', session, '--timeout', '300'], env=env,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   timeout=360)
            if r.returncode != 0:
                said = (r.stderr or r.stdout).split('\n')[0] + '\n'
                with contextlib.suppress(OSError), open(
                        os.path.join(cache, session + '.launcher'), encoding='utf-8') as f:
                    said += f.read()
                raise RuntimeError(f'{r.args[1]} of {session} exited {r.returncode}: {said}')
            if not os.path.exists(seen):
                return None
            with open(seen, encoding='utf-8') as f:
                return f.read()

        def start(session, *more):
            return ('start', tmp, brief, '--session', session, *more)

        def resume(session, *more):
            return ('continue', tmp, session, brief, *more)

        set_policy()
        expect('flash_host start with no key', run(*start(first))[1], 'unset')
        set_policy('token-pass')
        expect('flash_host start at token-pass', run(*start(second))[1], 'unset')
        set_policy('deepinfra')
        deepinfra = run(*start(third))[1]
        models = models_of(deepinfra)
        expect('flash_host start at deepinfra',
               (sorted(models),
                [(pinned('vercel', model.get('body')),
                  model['body']['providerOptions']['gateway']['only'])
                 for model in models.values()],
                'default_agent' in str(deepinfra)),
               (sorted(both), [(True, ['deepinfra'])] * 2, False))
        expect('flash_host detached start at deepinfra',
               waited(detached, *start(detached, '--detach', '--pull-request', 'o/r#1')),
               deepinfra)
        set_policy('token-pass-then-deepinfra')
        expect('flash_host start with two hosts', parsed(run(*start(second))[1]),
               override_of({'only': ['token-pass', 'deepinfra'],
                            'order': ['token-pass', 'deepinfra'], 'sessionAffinity': False}))

        nothing, hosts = [], set()
        for value in load_orchestrator().FLASH_HOSTS:
            made = host_override(value)
            if made is None:
                nothing.append(value)
            for model in models_of(made).values():
                gateway = model['body']['providerOptions']['gateway']
                hosts.update(gateway.get('only', []), gateway.get('order', []))
        expect('flash_host no value reaches another host',
               (hosts - {'token-pass', 'deepinfra'}, nothing), (set(), ['token-pass']))

        set_policy('deepinfra')
        expect('flash_host continue at deepinfra', run(*resume(first))[1], deepinfra)
        set_policy()
        expect('flash_host continue with no key', run(*resume(third))[1], 'unset')
        set_policy('deepinfra')
        expect('flash_host detached continue at deepinfra',
               waited(detached, *resume(detached, '--detach')), deepinfra)

        # a start queued at token-pass, behind a row of this process, drained under another value
        set_policy('token-pass', slots=1)
        orchestrator = load_orchestrator()
        state = orchestrator.load_state(state_file)
        state['rows'] = [{'session': 'ses_held', 'owner': 'alice', 'lane': 'lane-a',
                          'pid': os.getpid(), 'started': utc_now(), 'heartbeat': utc_now()}]
        orchestrator.save_state(state_file, state)
        queued = run('start', tmp, brief, '--parent', 'none')
        set_policy('deepinfra')
        drained = run('drain')
        expect('flash_host drain reads the value of now',
               ('orchestrator: queued 1' in queued[0].stdout, queued[1], drained[1]),
               (True, None, deepinfra))

        set_policy(slots=1)
        run('start', tmp, brief, '--parent', 'none')

        def kept():
            contents = []
            for path in (state_file, env['AGENT_WORKFLOW_LEDGER'],
                         os.path.join(cache, detached + '.json')):
                with open(path, 'rb') as f:
                    contents.append(f.read())
            return contents

        set_policy('deep-infra')
        before = kept()
        expect('flash_host refusals have a queued start to keep',
               len(orchestrator.load_state(state_file)['queue']), 1)
        message = ("flash_host must be one of 'token-pass', 'token-pass-then-deepinfra', "
                   "'deepinfra'")
        for label, words in (('start', ('start', tmp, brief, '--parent', 'none')),
                             ('detached start', ('start', tmp, brief, '--parent', 'none',
                                                 '--detach', '--pull-request', 'o/r#1')),
                             ('continue', resume(detached)),
                             ('drain', ('drain',)),
                             ('status', ('status',))):
            r, given = run(*words)
            expect(f'flash_host bad value refuses {label}',
                   (r.returncode, message in r.stderr, given, kept() == before),
                   (1, True, None, True))

        expect('flash_host host_override at the default', host_override('token-pass'), None)
        tracked = os.path.join(CONFIG_DIR, 'opencode.json')
        with open(tracked, encoding='utf-8') as f:
            body = json.load(f)

        def failure_of(config):
            try:
                host_override('deepinfra', config)
            except Failure as err:
                return str(err)
            return None

        other = os.path.join(tmp, 'opencode.json')
        with open(other, 'w', encoding='utf-8') as f:
            json.dump({'providers': {'openrouter': {}}}, f)
        unnamed = 'opencode/opencode.json names no model to pin to deepinfra'
        expect('flash_host no vercel model, and no file',
               (failure_of(other), failure_of(os.path.join(tmp, 'absent.json'))),
               (unnamed, unnamed))
        body['providers']['vercel']['models'][both[0]]['body']['providerOptions']['gateway'] = {
            'only': ['deepinfra']}
        with open(other, 'w', encoding='utf-8') as f:
            json.dump(body, f)
        expect('flash_host a tracked pin to another host is a problem', config_problems(other),
               [f'opencode_junior: opencode/opencode.json pins {FLASH} to deepinfra, not to '
                'token-pass, which is what the default flash_host means'])
        expect('flash_host the tracked configuration', config_problems(tracked), [])

        unheld = 'opencode_junior: opencode/opencode.json does not pin every other vercel model ' \
                 'to token-pass'

        def write_tracked(change):
            """`other` as the tracked file with `change` applied to it."""
            with open(tracked, encoding='utf-8') as f:
                changed = json.load(f)
            change(changed['providers'])
            with open(other, 'w', encoding='utf-8') as f:
                json.dump(changed, f)

        def provider_hosts(hosts):
            return lambda providers: providers['vercel'].update(
                body={'providerOptions': {'gateway': {'only': hosts}}})

        for label, change in (('no provider body', lambda p: p['vercel'].pop('body', None)),
                              ('two hosts', provider_hosts(['token-pass', 'deepinfra'])),
                              ('deepinfra', provider_hosts(['deepinfra']))):
            write_tracked(change)
            expect(f'flash_host every other model, {label}', config_problems(other), [unheld])
        write_tracked(lambda providers: providers.update(vercel='none'))
        expect('flash_host every other model, vercel no object', unheld in config_problems(other),
               True)
        write_tracked(lambda providers: providers['vercel'].pop('body', None))
        try:
            session_config('token-pass', other)
            refused = None
        except Failure as err:
            refused = str(err)
        expect('flash_host session_config without the provider body', refused,
               'opencode/opencode.json does not pin every other vercel model to token-pass')

        def unpinned_model(body):
            return lambda providers: providers['vercel']['models'][both[0]].update(body=body)

        for label, change in (
                ('the provider on deepinfra', provider_hosts(['deepinfra'])),
                ('no models', lambda providers: providers['vercel'].update(models={})),
                ('a model on deepinfra', unpinned_model(
                    {'providerOptions': {'gateway': {'only': ['deepinfra']}}})),
                ('a model with no body', unpinned_model(None))):
            write_tracked(change)
            try:
                refused = session_config('token-pass', other)
            except Failure as err:
                refused = str(err)
            expect(f'flash_host session_config, {label}', refused,
                   'opencode/opencode.json does not pin every other vercel model to token-pass')

        write_tracked(provider_hosts(['deepinfra']))
        for value in ('deepinfra', 'token-pass-then-deepinfra'):
            try:
                refused = session_config(value, other)
            except Failure as err:
                refused = str(err)
            expect(f'flash_host session_config at {value}, the provider on deepinfra', refused,
                   'opencode/opencode.json does not pin every other vercel model to token-pass')

        def printed(gateway):
            """What `session-config` must print when both Flash models have `gateway`."""
            return {'default_agent': 'orchestrator', 'providers': {'vercel': {
                'body': {'providerOptions': {'gateway': {'only': ['token-pass']}}},
                'models': {name: {'body': {'providerOptions': {'gateway': gateway}}}
                           for name in both}}}}

        values = ((None, {'only': ['token-pass']}),
                  ('token-pass', {'only': ['token-pass']}),
                  ('token-pass-then-deepinfra',
                   {'only': ['token-pass', 'deepinfra'], 'order': ['token-pass', 'deepinfra'],
                    'sessionAffinity': False}),
                  ('deepinfra', {'only': ['deepinfra']}))
        for value, gateway in values:
            set_policy(value)
            r, given = run('session-config')
            lines = r.stdout.splitlines()
            expect(f'flash_host session-config at {value}',
                   (r.returncode, r.stderr, given, len(lines), parsed(r.stdout)),
                   (0, '', None, 1, printed(gateway)))

        # the README's own command, with a stand-in for opencode
        with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
            command = [line for line in f.read().splitlines() if line.startswith('config=$(')]
        expect('flash_host the README has one start command', len(command), 1)
        folder = os.path.join(tmp, 'bin')
        os.mkdir(folder)
        record = os.path.join(tmp, 'session')
        with open(os.path.join(folder, 'opencode'), 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\nprintf \'%s\\n\' "$@" "$OPENCODE_CONFIG_CONTENT" > '
                    + shlex.quote(record) + '\n')
        os.chmod(os.path.join(folder, 'opencode'), 0o755)

        def readme_command():
            if os.path.exists(record):
                os.remove(record)
            r = subprocess.run(['sh', '-c', ''.join(command)], cwd=ROOT, stdin=subprocess.DEVNULL,
                               env=dict(env, PATH=folder + os.pathsep + env['PATH']),
                               capture_output=True, text=True, timeout=360)
            lines = None
            if os.path.exists(record):
                with open(record, encoding='utf-8') as f:
                    lines = f.read().splitlines()
            return r, lines

        set_policy('deepinfra')
        r, lines = readme_command()
        expect('flash_host README command at deepinfra', (r.returncode, lines),
               (0, ['--standalone', *run('session-config')[0].stdout.splitlines()]))
        set_policy('deep-infra')
        r, lines = readme_command()
        expect('flash_host README command at a bad value', (r.returncode != 0, lines),
               (True, None))
        r, given = run('session-config')
        expect('flash_host session-config with a bad value',
               (r.returncode, message in r.stderr, r.stdout, given), (1, True, '', None))
        set_policy()
        r, given = run('session-config', 'x')
        expect('flash_host session-config takes no argument',
               (r.returncode, r.stdout, given), (1, '', None))

        # and its command for a host with a gateway, which reads the two files first
        set_policy('deepinfra')
        with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
            hosted = [line for line in f.read().splitlines()
                      if line.startswith('(set -a;') and 'session-config' in line]
        expect('flash_host the README has one start command with the files', len(hosted), 1)
        host = os.path.join(tmp, 'host')
        os.mkdir(host)
        route, settings = (os.path.join(host, name)
                           for name in ('opencode.json', 'repo-owner.toml'))
        with open(route, 'w', encoding='utf-8') as f:
            json.dump({'providers': {'gateway': {
                'package': ROUTE_FILE_PACKAGE,
                'settings': {'baseURL': 'http://127.0.0.1:9/v1', 'apiKey': '{file:/key}'},
                'models': {'m': {}}}},
                'agents': {'orchestrator': {'model': 'gateway/m'}}}, f)
        variables = os.path.join(tmp, 'variables')
        with open(os.path.join(folder, 'opencode'), 'a', encoding='utf-8') as f:
            f.write('printf \'%s\\n\' "$OPENCODE_CONFIG" "$REPO_OWNER_CONFIG" > '
                    + shlex.quote(variables) + '\n')

        def hosted_command(where):
            """The README's command for the files of `where`, run by bash, since `sh` stops at a
            missing file whatever follows it, and bash goes on after `;`."""
            if os.path.exists(record):
                os.remove(record)
            r = subprocess.run(['bash', '-c', ''.join(hosted).replace('<folder>', where)],
                               cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               env=dict(env, PATH=folder + os.pathsep + env['PATH']), timeout=360)
            lines = None
            if os.path.exists(record):
                with open(record, encoding='utf-8') as f:
                    lines = f.read().splitlines()
            return r, lines

        r, lines = hosted_command(host)
        expect('flash_host README command with no environment file', (r.returncode != 0, lines),
               (True, None))
        with open(os.path.join(host, 'environment'), 'w', encoding='utf-8') as f:
            f.write(f'OPENCODE_CONFIG={route}\nREPO_OWNER_CONFIG={settings}\n')
        r, lines = hosted_command(host)
        given = None
        if os.path.exists(variables):
            with open(variables, encoding='utf-8') as f:
                given = f.read().splitlines()
        expect('flash_host README command with the files',
               (r.returncode, lines and lines[:1], lines and parsed(lines[-1]), given),
               (0, ['--standalone'],
                dict(printed({'only': ['deepinfra']}),
                     agents={'orchestrator': {'model': 'gateway/m'}}), [route, settings]))


# Names: selftest_provider_fixtures, selftest_provider_1 to selftest_provider_5 and the parts
# provider-1 to provider-5 are provisional, minted 2026-12-30 (UTC) by
# lane/1049-seat-lanes-claude-provider-detach.
@contextlib.contextmanager
def selftest_provider_fixtures():
    """The fixtures of the provider cases: a temporary directory, a policy, stand-ins for gh and
    claude, a detached session, a queued start and a hand-off."""
    script = os.path.abspath(__file__)
    month = ('provider.auth Your Vercel Token Pass credits are used up until your next billing '
             'cycle.')
    bad_key = 'provider.auth Invalid API key'
    funds = 'provider.quota Insufficient funds. Add credits to go on.'
    window = 'Your Vercel Token Pass 5-hour limit is used up. Try again later.'
    hold = load_provider_hold()

    saved = dict(os.environ)
    names = ('WATCH_SECONDS', 'WAIT_SLICE', 'run_child')
    real = {name: globals()[name] for name in names}
    trailers = dict(TRAILERS)

    try:
        with tempfile.TemporaryDirectory() as tmp:

            tmp = os.path.realpath(tmp)

            def write(name, text, mode=None):
                path = os.path.join(tmp, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                if mode is not None:
                    os.chmod(path, mode)
                return path

            brief = write('brief.md', 'plan-review of o/r#9: do the thing')
            seen = os.path.join(tmp, 'seen')
            policy = os.path.join(tmp, 'policy.toml')
            bindir = os.path.join(tmp, 'bin')
            os.mkdir(bindir)
            answer = os.path.join(tmp, 'answer.json')
            write('bin/gh', f'#!/bin/sh\nexec cat {shlex.quote(answer)}\n', 0o755)
            claude = write('bin/claude', '#!/bin/sh\necho \'{"type":"result","is_error":false,'
                           '"result":"ok","num_turns":3,"total_cost_usd":1}\'\n', 0o755)
            env = {name: value for name, value in saved.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG',
                                    'OPENCODE_CONFIG_CONTENT')}
            env.update(OPENCODE_BIN=STAND_IN, CLAUDE_BIN=claude,
                       # a home of its own, so that no file above the folder is named to a run
                       HOME=tmp,
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                       AGENT_WORKFLOW_ORCHESTRATOR=policy,
                       AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'),
                       GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                       PATH=bindir + os.pathsep + saved.get('PATH', os.defpath),
                       FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'pid'))
            os.environ.clear()
            os.environ.update(env)
            said = dict(FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_EXPORT='1',
                        FAKE_OPENCODE_RUN=f': > {shlex.quote(seen)}', FAKE_OPENCODE_RUN_DONE=brief)

            def set_policy(host=None, slots=1024):
                write('policy.toml', f'[host]\nhelpers_per_slot = 0\nslots = {slots}\nper_owner = 1024\n'
                      'disk_floor_gb = 0\n'
                      + ('' if host is None else f'flash_host = "{host}"\n')
                      + '\n[remediate]\nprune_command = ""\n')

            def run(*args, error=None, **extra):
                """The launcher's result, and whether opencode's `run` ran."""
                if os.path.exists(seen):
                    os.remove(seen)
                given = dict(env, **said, **extra)
                if error is not None:
                    given['FAKE_OPENCODE_ERROR'] = error
                r = subprocess.run([script, *args], env=given, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=120)
                r.stderr = drop_no_limit_line(r.stderr)
                return r, os.path.exists(seen)

            set_policy()
            orchestrator = load_orchestrator()
            state_file = orchestrator.default_state_path()
            record_file = hold.path(state_file)
            ids = load_agent_id()
            ledger = env['AGENT_WORKFLOW_LEDGER']

            def record():
                return hold.read(record_file) or {}

            def clear():
                with contextlib.suppress(FileNotFoundError):
                    os.remove(record_file)

            def now():
                return datetime.datetime.now(datetime.timezone.utc)

            def held(host='token-pass', ago=100):
                clear()
                hold.note(record_file, host, host, 'month-used', 'ses_held',
                          now() - datetime.timedelta(seconds=ago))

            def started(*more):
                return ('start', tmp, brief, '--parent', 'none', '--chosen', *more)

            def refused(r, ran):
                return (r.returncode, ran, 'no start on token-pass: ' in r.stderr
                        and 'script/opencode_junior probe asks it again' in r.stderr)

            # what each refused command must leave as it is: a detached session, a queued start
            # and a hand-off
            r, _ran = run(*started('--detach', '--pull-request', 'o/r#1'))
            detached = session_of_text(r.stdout)
            run('wait', detached, '--timeout', '60')

            def state_host():
                return (read_state(session_path(detached, '.json')) or {}).get('host')

            set_policy(slots=1)
            state = orchestrator.load_state(state_file)
            state['rows'] = [{'session': 'ses_full', 'owner': 'alice', 'lane': 'lane-a',
                              'pid': os.getpid(), 'started': utc_now(), 'heartbeat': utc_now()}]
            orchestrator.save_state(state_file, state)
            queued, _ran = run(*started())
            state = orchestrator.load_state(state_file)
            state['rows'] = []
            orchestrator.save_state(state_file, state)
            set_policy()
            tree = os.path.join(tmp, 'tree')
            for words in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=env, check=True, capture_output=True)
            senior, junior = 'ses_' + 'a' * 26, 'ses_' + 'b' * 26
            over = ids.mint(ledger, None, 'opencode', handle=senior, model=FLASH,
                            agent_type='senior-engineer')
            under = ids.mint(ledger, over, 'opencode', handle=junior, model=FLASH,
                             agent_type=AGENT)
            owner = f'opencode@{local_host()}/{under}'
            write('answer.json', json.dumps(
                {'state': 'OPEN', 'body': f'**Lane:** `lane/x` · **Owner:** `{owner}` since t\n'}))
            write_hand_off(junior, {
                'session': junior, 'owner': owner, 'kind': 'start', 'worktree': tree,
                'pull_request': 'o/r#1', 'timeout': 30,
                'text': session_path(junior, HAND_OFF_TEXT), 'requested': utc_now(), 'by': senior,
                'role': 'senior-engineer'}, 'plan-review of o/r#9: carry it out')

            def contents():
                sessions = os.path.dirname(session_path(junior, '.json'))
                found = {}
                for path in [state_file, ledger, record_file,
                             *(os.path.join(sessions, name) for name in os.listdir(sessions))]:
                    with open(path, 'rb') as f:
                        found[path] = f.read()
                return found

            hold_r, hold_ran = run(*started(), error=month)
            first = session_of_text(hold_r.stdout)
            before = contents()

            def drained_over(gateway, *model):
                """`drain` of one queued start under a hold, with the roles of `gateway` on a
                gateway of the host, or the shipped routes when it is None: the result, whether
                opencode ran, the queue left and whether the state file is as it was."""
                clear()
                set_policy(slots=1)
                state = orchestrator.load_state(state_file)
                state['rows'] = [{'session': 'ses_full', 'owner': 'alice', 'lane': 'lane-a',
                                  'pid': os.getpid(), 'started': utc_now(),
                                  'heartbeat': utc_now()}]
                state['queue'] = []
                orchestrator.save_state(state_file, state)
                run(*started(*model))
                state = orchestrator.load_state(state_file)
                state['rows'] = []
                orchestrator.save_state(state_file, state)
                set_policy()
                held()
                extra = {}
                if gateway is not None:
                    extra['REPO_OWNER_CONFIG'] = write('routes.toml', '[models.routes]\n' + ''.join(
                        f'{role} = "gateway/test"\n' for role in gateway)
                        + '[models.trailers."gateway/test"]\nname = "Test"\n'
                        'address = "noreply@example.com"\nsnapshot = "none"\n')
                with open(state_file, 'rb') as f:
                    before = f.read()
                r, ran = run('drain', **extra)
                with open(state_file, 'rb') as f:
                    same = f.read() == before
                return r, ran, len(orchestrator.load_state(state_file)['queue']), same

            def stand_in(**values):
                os.environ.clear()
                os.environ.update(env, **values)

            def inside(thunk):
                """`(the exit, stdout)` of `thunk`."""
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    try:
                        code = thunk()
                    except Exception as err:  # so that the case that meets it is named
                        code = f'raised {type(err).__name__}: {err}'
                return code, out.getvalue()

            def row(at=7200000, message=window, provider='vercel', retry=True):
                millis = time.time() * 1000
                data = {'model': {'providerID': provider, 'id': 'deepseek'}}
                if retry:
                    when = at if at > 10**30 else int(millis + at)
                    data['retry'] = {'attempt': 2, 'at': when, 'error': {
                        'type': 'provider.rate-limit', 'message': message, 'status': 429}}
                return json.dumps(data)

            def store(rows=None, tables=True):
                """A store with `rows` of `(session, parent, milliseconds from now, data)`, or
                none when `rows` is None."""
                path = env['OPENCODE_DB']
                with contextlib.suppress(FileNotFoundError):
                    os.remove(path)
                if rows is None:
                    return
                with contextlib.closing(sqlite3.connect(path)) as db, db:
                    if not tables:
                        return
                    db.execute('create table session_v2 (id text primary key, parent_id text, '
                               'tokens_input integer, tokens_output integer, '
                               'tokens_reasoning integer, tokens_cache_read integer, '
                               'tokens_cache_write integer)')
                    db.execute('create table session_message (id text primary key, session_id '
                               'text, type text, seq integer, time_created integer, '
                               'time_updated integer, data text)')
                    for number, (session, parent, offset, data) in enumerate(rows):
                        db.execute('insert or ignore into session_v2 (id, parent_id) values (?, ?)',
                                   (session, parent))
                        made = int(time.time() * 1000 + offset)
                        db.execute('insert into session_message values (?, ?, ?, ?, ?, ?, ?)',
                                   (str(number), session, 'assistant', number, made, made, data))

            counts = [itertools.count(1)]

            def waiting(rows, seconds, silent=False, tables=True):
                """A start of a new session over a store of `rows(session)`: its exit, its
                output, the word held, whether its slot is free and the seconds it took."""
                clear()
                session = 'ses_' + f'{next(counts[0]):026x}'
                ids.mint(ledger, None, 'opencode', handle=session, model=FLASH, agent_type=AGENT)
                stand_in(**({'FAKE_OPENCODE_SILENT': '1'} if silent else {}))
                store(None if rows is None else rows(session), tables)
                args = parse(['start', tmp, brief, '--session', session, '--timeout',
                              str(seconds), '--chosen'])[1]
                began = time.monotonic()
                code, out = inside(lambda: run_start(args))
                taken = time.monotonic() - began
                free = all(each['session'] != session
                           for each in orchestrator.load_state(state_file)['rows'])
                return code, out, record().get('word'), free, taken

            def junior_run(host='token-pass'):
                session = mint_session()
                return inside(lambda: run_junior(STAND_IN, tmp, ['--session', session], 60,
                                                 host=host)[1])[0]
            yield types.SimpleNamespace(
                script=script, month=month, bad_key=bad_key, funds=funds, window=window,
                hold=hold, saved=saved, names=names, real=real, trailers=trailers, tmp=tmp,
                brief=brief, seen=seen, policy=policy, bindir=bindir, answer=answer,
                claude=claude, env=env, said=said, write=write, set_policy=set_policy, run=run,
                orchestrator=orchestrator, state_file=state_file, record_file=record_file,
                ids=ids, ledger=ledger, record=record, clear=clear, now=now, held=held,
                started=started, refused=refused, detached=detached, state_host=state_host,
                queued=queued, tree=tree, senior=senior, junior=junior, over=over, under=under,
                owner=owner, contents=contents, hold_r=hold_r, hold_ran=hold_ran, first=first,
                before=before, stand_in=stand_in, inside=inside, row=row, store=store,
                counts=counts, waiting=waiting, drained_over=drained_over, junior_run=junior_run,
            )
    finally:
        globals().update(real)
        TRAILERS.clear()
        TRAILERS.update(trailers)
        os.environ.clear()
        os.environ.update(saved)


def selftest_provider_1(expect):
    """The words of a refusal, a hold, a status, a reviewer and another host."""
    with selftest_provider_fixtures() as f:
        expect('provider the words of a refusal',
               [f.hold.refusal(*error.partition(' ')[::2]) for error in (f.month, f.bad_key, f.funds)]
               + [f.hold.refusal('provider.rate-limit', f.window)],
               ['month-used', 'key-refused', 'no-credit', 'window-used'])
        expect('provider errors that make no hold',
               [f.hold.refusal(kind, message) for kind, message in (
                   ('provider.rate-limit', 'Too many requests'),
                   ('provider.invalid-request', f.window), ('provider.transport', f.window),
                   (None, f.window), ('provider.auth', None))], [None] * 5)
        expect('provider a detached start writes its host', f.state_host(), 'token-pass')
        expect('provider the used-up month holds the host',
               (f.hold_r.returncode, f.hold_ran, f.record().get('word'), f.record().get('session') == f.first,
                f.record().get('host')), (1, False, 'month-used', True, 'token-pass'))
        expect('provider the cases have a queued start and a hand-off',
               ('orchestrator: queued 1' in f.queued.stdout,
                len(f.orchestrator.load_state(f.state_file)['queue']),
                os.path.exists(session_path(f.junior, HAND_OFF))), (True, 1, True))
        r, _ran = f.run('status')
        expect('provider status shows the hold',
               f"provider token-pass held month-used since={f.record()['since']} probed=never "
               f'session={f.first}' in r.stdout.split('\n'), True)
        r, _ran = f.run(*f.started('--agent', REVIEW_ROLE, '--model', CLAUDE_OPUS))
        expect('provider a Claude Code reviewer starts', (r.returncode, r.stderr), (0, ''))
        f.set_policy('deepinfra')
        r, ran = f.run(*f.started())
        expect('provider another flash_host starts', (r.returncode, ran), (0, True))
        expect('provider an answer of another host ends no hold',
               (f.record().get('host'), f.record().get('ended_by')), ('token-pass', None))
        f.run('continue', f.tmp, f.detached, f.brief, '--detach')
        f.run('wait', f.detached, '--timeout', '60')
        expect('provider a detached continue writes its host', f.state_host(), 'deepinfra')
        f.set_policy()


def selftest_provider_2(expect):
    """A hold refuses each command, the key and credit words, and flash_host_of."""
    with selftest_provider_fixtures() as f:
        before = f.contents()
        for label, words in (
                ('start', f.started()),
                ('detached start', f.started('--detach', '--pull-request', 'o/r#1')),
                ('continue', ('continue', f.tmp, f.detached, f.brief)),
                ('drain', ('drain',)),
                ('junior-start', ('junior-start', f.junior))):
            r, ran = f.run(*words)
            expect(f'provider a hold refuses {label}',
                   (f.refused(r, ran), f.contents() == before), ((2, False, True), True))
        f.clear()
        r, _ran = f.run(*f.started(), error=f.bad_key)
        output = r.stdout + r.stderr
        expect('provider a wrong key holds the host', (r.returncode, f.record().get('word')),
               (1, 'key-refused'))
        for words in (f.started(), ('status',), ('probe',)):
            r, _ran = f.run(*words, error=f.bad_key)
            output += r.stdout + r.stderr
        expect('provider a wrong key is not told as a used-up month',
               ('month' in output, 'used up' in output), (False, False))
        f.clear()
        r, _ran = f.run(*f.started(), error=f.funds)
        word = f.record().get('word')
        r, ran = f.run(*f.started())
        expect('provider no prepaid credit holds the host',
               (word, f.refused(r, ran)), ('no-credit', (2, False, True)))
        f.write(os.path.relpath(f.record_file, f.tmp), '{"host": "token-pass", "wo')
        r, ran = f.run(*f.started())
        expect('provider a file cut short holds nothing', (r.returncode, ran), (0, True))
        every = tuple(BUILTIN_ROUTES)
        all_but_one = tuple(role for role in every if role != 'shepherd')
        got = [flash_host_of(dict.fromkeys(every, 'gateway/test'), 'token-pass'),
               flash_host_of({**dict.fromkeys(every, 'gateway/test'), 'shepherd': 'vercel/x'},
                             'token-pass'),
               flash_host_of(resolve_models(env={})[0], 'token-pass')]
        expect('flash_host_of names the setting only while a role is on vercel',
               got, [None, 'token-pass', 'token-pass'])


def selftest_provider_3(expect):
    """A probe, the gateway role on the host and the probe role route."""
    with selftest_provider_fixtures() as f:
        r, _ran = f.run('probe', OPENCODE_JUNIOR_LAUNCHED='1')
        expect('provider probe is refused in a lane session',
               (r.returncode, 'probe is refused inside a lane session' in r.stderr,
                'probed' in f.record()), (1, True, False))
        since = f.record()['since']
        r, _ran = f.run('probe', error=f.month)
        expect('provider a refused probe leaves the hold',
               (r.returncode, r.stdout, f.record().get('since'), 'probed' in f.record(),
                'until' in f.record()),
               (1, f'provider token-pass held month-used since {since}\n', since, True, False))
        time.sleep(1)
        r, _ran = f.run('probe')
        expect('provider an answered probe ends the hold',
               (r.returncode, r.stdout, f.record().get('ended_by')),
               (0, 'provider token-pass answers\n', 'answer'))
        r, ran = f.run(*f.started())
        expect('provider a start after the hold', (r.returncode, ran), (0, True))
        r, _ran = f.run('status')
        expect('provider status with no hold',
               'provider token-pass no hold' in r.stdout.split('\n'), True)
        for label, more in (('attached', ()), ('detached', ('--detach',))):
            f.clear()
            f.run('continue', f.tmp, f.detached, f.brief, *more, error=f.month)
            if more:
                f.run('wait', f.detached, '--timeout', '60')
            expect(f'provider a refused {label} continue holds the host',
                   (f.record().get('word'), f.record().get('session') == f.detached),
                   ('month-used', True))
        f.clear()
        r, _ran = f.run('probe', error='provider.transport reset')
        expect('provider a probe with neither an answer nor a refusal',
               (r.returncode, r.stdout, f.record()),
               (1, 'provider token-pass unknown\n', {}))
        # ---- the probe asks the host of `flash_host`, whatever route its role has
        f.held()
        f.stand_in(FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_EXPORT='1')
        commands = []

        def noted(command, *more, **kwargs):
            commands.append(command)
            return f.real['run_child'](command, *more, **kwargs)

        routed = ROUTES[PROBE_ROLE]
        TRAILERS['gateway/probe-1214'] = {'name': 'Test', 'address': 'noreply@example.com'}
        ROUTES[PROBE_ROLE] = 'gateway/probe-1214'
        globals()['run_child'] = noted
        try:
            f.inside(lambda: run_probe(parse(['probe'])[1]))
        finally:
            ROUTES[PROBE_ROLE] = routed
            globals()['run_child'] = f.real['run_child']
        expect('provider the probe names FLASH when its role has another route',
               ([FLASH in command for command in commands], f.record().get('ended_by')),
               ([True], 'answer'))
        # ---- a role on the host's gateway
        gateway = 'gateway/test-1214'
        TRAILERS[gateway] = {'name': 'Test', 'address': 'noreply@example.com'}
        contents_given = []
        run_child_of_old = f.real['run_child']

        def spy(command, worktree, given, *more, **kwargs):
            contents_given.append(given.get('OPENCODE_CONFIG_CONTENT'))
            return run_child_of_old(command, worktree, given, *more, **kwargs)

        globals()['run_child'] = spy

        def on_gateway(**values):
            f.stand_in(**values)
            args = parse(['start', f.tmp, f.brief, '--parent', 'none', '--model', gateway,
                          '--chosen'])[1]
            return f.inside(lambda: run_start(args))

        f.clear()
        f.set_policy('deepinfra')
        code, out = on_gateway(FAKE_OPENCODE_ERROR=f.month)
        expect('provider a gateway role that is refused holds nothing and keeps the setting',
               (code, f.record(), contents_given), (1, {}, [host_override('deepinfra')]))
        f.set_policy()
        f.held()
        code, out = on_gateway(FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_EXPORT='1')
        session = session_of_text(out)
        expect('provider a gateway role starts while token-pass is held', code, 0)
        args = parse(['continue', f.tmp, session, f.brief])[1]
        code, out = f.inside(lambda: run_continue(args))
        expect('provider a gateway role goes on while token-pass is held', code, 0)


def selftest_provider_4(expect):
    """Drain under a hold, and how a run ends and settles the hold."""
    with selftest_provider_fixtures() as f:
        every = tuple(BUILTIN_ROUTES)
        all_but_one = tuple(role for role in every if role != 'shepherd')
        # -- `drain` under a hold: each with one queued start --
        with open(f.state_file, 'rb') as stream:
            before_cases = stream.read()

        r, ran, left, _same = f.drained_over(every)
        expect('provider drain starts a queued start when every role moved',
               (r.returncode, ran, left), (0, True, 0))
        for label, gateway, model in (
                ('one role is left', all_but_one, ()),
                ('a queued start names a Vercel model', every, ('--model', FLASH)),
                ('the routes are the shipped ones', None, ())):
            r, ran, left, same = f.drained_over(gateway, *model)
            expect(f'provider a hold refuses drain while {label}',
                   (f.refused(r, ran), left, same), ((2, False, True), 1, True))
        with open(f.state_file, 'wb') as stream:
            stream.write(before_cases)
        f.clear()
        f.set_policy()
        # ---- how a run ends
        f.held()
        kept = f.record()
        f.stand_in(FAKE_OPENCODE_ERROR=f.month)
        code = f.junior_run('deepinfra')
        expect('provider a refusal of a host no longer set leaves the hold of the one set',
               (code, f.record() == kept), (1, True))

        events = f.write('events.jsonl', ''.join(json.dumps(event) + '\n' for event in (
            {'type': 'error', 'timestamp': 1000, 'error': {
                'type': 'provider.auth', 'message': 'Invalid API key'}},
            {'type': 'text', 'part': {'text': 'done'}})))
        messages = f.write('messages.json', json.dumps([
            {'type': 'user', 'time': {'created': 900}},
            {'type': 'assistant', 'finish': 'stop', 'time': {'created': 2000}},
            {'type': 'idle', 'outcome': 'succeeded'}]))
        f.stand_in(FAKE_OPENCODE_EVENTS=events, FAKE_OPENCODE_EXPORT='1',
                 FAKE_OPENCODE_EXPORT_MESSAGES=messages)
        f.clear()
        code = f.junior_run()
        expect('provider a recovered run notes no hold', (code, f.record()), (0, {}))
        f.held()
        code = f.junior_run()
        expect('provider a recovered run ends a hold from before it',
               (code, f.record().get('ended_by')), (0, 'answer'))

        f.held(ago=0)
        settle_hold('token-pass', 0, [], 'ses_old', 0)
        expect('provider a run that began before a hold does not end it',
               f.record().get('ended_by'), None)

        auth = {'type': 'error',
                'error': {'type': 'provider.auth', 'message': 'Invalid API key'}}
        answered = f.write('answered.jsonl', ''.join(json.dumps(event) + '\n' for event in (
            auth, {'type': 'step_finish', 'part': {}},
            {'type': 'text', 'part': {'text': 'cut'}})))
        f.stand_in(FAKE_OPENCODE_EVENTS=answered)
        f.clear()
        code = f.junior_run()
        expect('provider an error that was answered makes no hold', (code, f.record()), (1, {}))
        for kind in ('step_finish', 'text', 'tool_use'):
            f.clear()
            settle_hold('token-pass', 1, [auth, {'type': kind}], 'ses_x', 0)
            expect(f'provider an error followed by {kind} makes no hold', f.record(), {})

        f.clear()
        settle_hold('token-pass', 1, [auth, {'type': 'error', 'error': {
            'type': 'provider.quota', 'message': 'Insufficient funds.'}}], 'ses_x', 0)
        expect('provider the last of two errors decides the word', f.record().get('word'),
               'no-credit')


def selftest_provider_5(expect):
    """A run that waits is ended, and a run that is not ended."""
    with selftest_provider_fixtures() as f:
        # ---- the run that waits, in this process, so that the watch can be quick
        globals().update(WATCH_SECONDS=0.1, WAIT_SLICE=0.1)

        line = f'error provider.rate-limit: {f.window}'
        for label, rows, silent in (
                ('the session', lambda s: [(s, None, 60000, f.row())], False),
                ('a child of the session',
                 lambda s: [('ses_child', s, 60000, f.row())], False),
                ('a run that printed no event', lambda s: [(s, None, 60000, f.row())], True)):
            code, out, word, free, taken = f.waiting(rows, 60, silent)
            expect(f'provider a run that waits is ended: {label}',
                   (code, line in out.split('\n'), word, free, taken < 30),
                   (1, True, 'window-used', True, True))
        for label, rows, tables in (
                ('a child row made before the run',
                 lambda s: [('ses_old', s, -60000, f.row())], True),
                ('a retry whose time has passed',
                 lambda s: [(s, None, 60000, f.row(at=-1000))], True),
                ('a retry 5 minutes ahead',
                 lambda s: [(s, None, 60000, f.row(at=300000))], True),
                ('another message',
                 lambda s: [(s, None, 60000, f.row(message='Too many requests'))], True),
                ('no retry', lambda s: [(s, None, 60000, f.row(retry=False))], True),
                ('a child on a gateway of the host',
                 lambda s: [('ses_gate', s, 60000, f.row(provider='gateway'))], True),
                ('a retry time too large to compare',
                 lambda s: [(s, None, 60000, f.row(at=10**400))], True),
                ('no table', lambda s: [], False),
                ('no store', None, True)):
            code, out, word, free, _taken = f.waiting(rows, 1.5, tables=tables)
            expect(f'provider a run is not ended: {label}',
                   (code, 'exit timeout' in out.split('\n'), word, free),
                   (1, True, None, True))
        globals().update(WATCH_SECONDS=f.real['WATCH_SECONDS'], WAIT_SLICE=f.real['WAIT_SLICE'])


def selftest_token_ceiling(expect):
    """The token ceiling (#375): a stopped run and its child and gateway route, the runs that are
    not stopped, a waiting run, a signal, a detached run, the refusals of `continue` and
    `hand-off`, the policy key and the `policy` line. No model, no network."""
    window = 'Your Vercel Token Pass 5-hour limit is used up. Try again later.'
    saved = dict(os.environ)
    names = ('WATCH_SECONDS', 'WAIT_SLICE')
    real = {name: globals()[name] for name in names}
    trailers = dict(TRAILERS)
    routes = dict(ROUTES)
    real_tokens = globals()['load_session_tokens']
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)

            def write(name, text, mode=None):
                path = os.path.join(tmp, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                if mode is not None:
                    os.chmod(path, mode)
                return path

            brief = write('brief.md', 'plan-review of o/r#9: do the thing')
            policy = os.path.join(tmp, 'policy.toml')
            bindir = os.path.join(tmp, 'bin')
            os.mkdir(bindir)
            env = {name: value for name, value in saved.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG',
                                    'OPENCODE_CONFIG_CONTENT')}
            env.update(OPENCODE_BIN=STAND_IN, HOME=tmp,
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                       AGENT_WORKFLOW_ORCHESTRATOR=policy,
                       AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'),
                       GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                       PATH=bindir + os.pathsep + saved.get('PATH', os.defpath),
                       FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'pid'))
            os.environ.clear()
            os.environ.update(env)

            def set_policy(tokens=1000, host=None, slots=1024):
                write('policy.toml', f'[host]\nhelpers_per_slot = 0\nslots = {slots}\nper_owner = 1024\n'
                      'disk_floor_gb = 0\n'
                      + ('' if host is None else f'flash_host = "{host}"\n')
                      + '\n[remediate]\nprune_command = ""\n\n[budget]\nsession_tokens = '
                      f'{tokens}\n')

            set_policy()
            ids = load_agent_id()
            ledger = env['AGENT_WORKFLOW_LEDGER']
            orchestrator = load_orchestrator()
            state_file = orchestrator.default_state_path()
            hold = load_provider_hold()
            record_file = hold.path(state_file)
            tokens_module = load_session_tokens()
            expect('token ceiling weighted_total counts output at four times input',
                   tokens_module.weighted_total(input=1000, output=1), 1004)
            expect('token ceiling weighted_total counts a cache read at a fiftieth',
                   tokens_module.weighted_total(cache_read=1000), 20)
            expect('token ceiling weighted_total counts the measured session',
                   tokens_module.weighted_total(input=3063490, output=141432, reasoning=209253,
                                                cache_read=146631596), 7398862)
            expect('token ceiling weighted_total of 150000000 input is unchanged',
                   tokens_module.weighted_total(input=150000000), 150000000)
            expect('token ceiling weighted_total of nothing is zero',
                   tokens_module.weighted_total(), 0)

            def clear_record():
                with contextlib.suppress(FileNotFoundError):
                    os.remove(record_file)

            def record():
                return hold.read(record_file) or {}

            def clear_pid():
                with contextlib.suppress(FileNotFoundError):
                    os.remove(env['FAKE_OPENCODE_PID_FILE'])

            def drop_store():
                with contextlib.suppress(FileNotFoundError):
                    os.remove(env['OPENCODE_DB'])

            def build_store(sessions=(), messages=(), columns=True):
                """A store with `sessions` of (session, parent, tokens) and `messages` of
                (session, data, offset_ms); `tokens` maps the five columns to integers or None."""
                path = env['OPENCODE_DB']
                drop_store()
                with contextlib.closing(sqlite3.connect(path)) as db, db:
                    if columns:
                        db.execute('create table session_v2 (id text primary key, parent_id text, '
                                   'tokens_input integer, tokens_output integer, '
                                   'tokens_reasoning integer, tokens_cache_read integer, '
                                   'tokens_cache_write integer)')
                    else:
                        db.execute('create table session_v2 (id text primary key, '
                                   'parent_id text)')
                    db.execute('create table session_message (id text primary key, session_id '
                               'text, type text, seq integer, time_created integer, '
                               'time_updated integer, data text)')
                    for session, parent, tokens in sessions:
                        if columns:
                            tokens = tokens or {}
                            db.execute(
                                'insert or replace into session_v2 values (?, ?, ?, ?, ?, ?, ?)',
                                (session, parent, tokens.get('input'), tokens.get('output'),
                                 tokens.get('reasoning'), tokens.get('cache_read'),
                                 tokens.get('cache_write')))
                        else:
                            db.execute('insert or replace into session_v2 values (?, ?)',
                                       (session, parent))
                    for number, (session, data, offset) in enumerate(messages):
                        made = int(time.time() * 1000 + offset)
                        db.execute('insert into session_message values (?, ?, ?, ?, ?, ?, ?)',
                                   (str(number), session, 'assistant', number, made, made, data))

            def wait_data():
                millis = time.time() * 1000
                return json.dumps({
                    'model': {'providerID': 'vercel', 'id': 'deepseek'},
                    'retry': {'attempt': 2, 'at': int(millis + 7200000),
                              'error': {'type': 'provider.rate-limit', 'message': window,
                                        'status': 429}}})

            counts = [itertools.count(1)]

            def mint(session):
                ids.mint(ledger, None, 'opencode', handle=session, model=FLASH,
                         agent_type=AGENT)

            def capture(thunk):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        code = thunk()
                    except Exception as story:
                        code = f'raised {type(story).__name__}: {story}'
                return code, out.getvalue(), err.getvalue()

            def foreground(rows, messages=lambda s: (), columns=True, seconds=0.8,
                           no_store=False):
                session = 'ses_' + f'{next(counts[0]):026x}'
                mint(session)
                clear_pid()
                clear_record()
                if no_store:
                    drop_store()
                else:
                    build_store(rows(session), messages(session), columns)
                args = parse(['start', tmp, brief, '--session', session, '--timeout',
                              str(seconds), '--chosen'])[1]
                began = time.monotonic()
                code, out, err = capture(lambda: run_start(args))
                taken = time.monotonic() - began
                free = all(each['session'] != session
                           for each in orchestrator.load_state(state_file)['rows'])
                return code, out, err, free, taken, session

            def failure_of(thunk):
                try:
                    return None, thunk()
                except Failure as err:
                    return str(err), None

            globals().update(WATCH_SECONDS=0.1, WAIT_SLICE=0.1)

            def written_pid():
                """The pid that the stand-in wrote to its pid file, or None before it did."""
                try:
                    with open(env['FAKE_OPENCODE_PID_FILE'], encoding='utf-8') as f:
                        return int(f.read() or 0) or None
                except FileNotFoundError:
                    return None

            class OnceStarted:
                """The real count, but 0 until the stand-in has written its pid file."""
                def tree_total(self, store, session):
                    return 0 if written_pid() is None else real_tokens().tree_total(store, session)

            # The stand-in waits 0.5 s before it starts its grandchild, as on a busy host. A stop
            # before it has written the pid would leave no grandchild to look for (#776).
            globals()['load_session_tokens'] = OnceStarted
            os.environ.update(FAKE_OPENCODE_RUN='sleep 0.5', FAKE_OPENCODE_RUN_DONE=brief)
            try:
                code, out, err, free, taken, session = foreground(
                    lambda s: [(s, None, {'input': 1000, 'output': 1})], seconds=60)
            finally:
                globals()['load_session_tokens'] = real_tokens
                os.environ.pop('FAKE_OPENCODE_RUN', None)
                os.environ.pop('FAKE_OPENCODE_RUN_DONE', None)
            pid = written_pid()
            lines = out.split('\n')
            expect('token ceiling a foreground start is stopped',
                   (code, 'exit stopped: token ceiling' in lines,
                    'error token-ceiling: 1004 weighted tokens, over [budget] session_tokens = 1000'
                    in lines, free, err, pid is not None and gone(pid), taken < 30),
                   (1, True, True, True, '', True, True))
            scratch_top = os.path.join(tmp, 'cache', 'tmp', 'runs')
            expect('token ceiling a stopped run leaves no scratch folder',
                   (os.path.isdir(scratch_top),
                    sorted(os.listdir(scratch_top)) if os.path.isdir(scratch_top) else None),
                   (True, []))

            code, out, err, free, _taken, session = foreground(
                lambda s: [(s, None, {}), ('ses_child', s, {'reasoning': 251})], seconds=60)
            expect('token ceiling a child session is counted',
                   (code, 'exit stopped: token ceiling' in out.split('\n'),
                    'error token-ceiling: 1004 weighted tokens, over [budget] session_tokens = 1000'
                    in out.split('\n'), free, err), (1, True, True, True, ''))

            original_agent = ROUTES[AGENT]
            ROUTES[AGENT] = 'gateway/ceiling-1214'
            TRAILERS['gateway/ceiling-1214'] = {'name': 'Test', 'address': 'noreply@example.com'}
            try:
                code, out, err, free, _taken, session = foreground(
                    lambda s: [(s, None, {'cache_write': 1001})], seconds=60)
            finally:
                ROUTES[AGENT] = original_agent
                TRAILERS.pop('gateway/ceiling-1214', None)
            expect('token ceiling a gateway run has the ceiling too',
                   (code, 'exit stopped: token ceiling' in out.split('\n'),
                    'error token-ceiling: 1001 weighted tokens, over [budget] session_tokens = 1000'
                    in out.split('\n'), free, err), (1, True, True, True, ''))

            code, out, err, free, _taken, session = foreground(
                lambda s: [(s, None, {'input': 1000})], seconds=0.8)
            expect('token ceiling exactly the ceiling is not stopped',
                   (code, 'exit timeout' in out.split('\n'), free, 'cannot be read' in err),
                   (1, True, True, False))

            code, out, err, free, _taken, session = foreground(
                lambda s: [(s, None, {'input': 1}), ('ses_unrelated', None, {'input': 1001})],
                seconds=0.8)
            expect('token ceiling an unrelated session is not counted',
                   (code, 'exit timeout' in out.split('\n'), free, 'cannot be read' in err),
                   (1, True, True, False))

            set_policy(tokens=150000000)
            try:
                code, out, err, free, _taken, session = foreground(
                    lambda s: [(s, None, {'input': 3063490, 'output': 141432,
                                          'reasoning': 209253, 'cache_read': 146631596})],
                    seconds=0.8)
                expect('token ceiling a cache-read-heavy session is not stopped',
                       (code, 'exit timeout' in out.split('\n'), free, 'cannot be read' in err),
                       (1, True, True, False))

                code, out, err, free, _taken, session = foreground(
                    lambda s: [(s, None, {'input': 150045771})], seconds=60)
                expect('token ceiling a session of the same raw length is stopped',
                       (code, 'exit stopped: token ceiling' in out.split('\n'),
                        'error token-ceiling: 150045771 weighted tokens, over [budget] '
                        'session_tokens = 150000000' in out.split('\n'), free, err),
                       (1, True, True, True, ''))
            finally:
                set_policy()

            code, out, err, free, _taken, session = foreground(
                lambda s: [], no_store=True, seconds=0.8)
            line = (f'opencode_junior: the tokens of {session} cannot be read; no token ceiling '
                    'holds\n')
            expect('token ceiling no store is not stopped and says so once',
                   (code, 'exit timeout' in out.split('\n'), err == line,
                    err.count('cannot be read') == 1), (1, True, True, True))

            code, out, err, free, _taken, session = foreground(
                lambda s: [(s, None, {})], columns=False, seconds=0.8)
            line = (f'opencode_junior: the tokens of {session} cannot be read; no token ceiling '
                    'holds\n')
            expect('token ceiling a store without token columns is not stopped and says so once',
                   (code, 'exit timeout' in out.split('\n'), err == line,
                    err.count('cannot be read') == 1), (1, True, True, True))

            code, out, err, free, taken, session = foreground(
                lambda s: [(s, None, {'input': 500})],
                lambda s: [(s, wait_data(), 60000)], seconds=60)
            expect('token ceiling a waiting run under the ceiling still ends as before',
                   (code, 'error provider.rate-limit: ' + window in out.split('\n'),
                    record().get('word'), free, 'error token-ceiling' not in out,
                    taken < 30),
                   (1, True, 'window-used', True, True, True))
            clear_record()

            class StandIn:
                def tree_total(self, store, session):
                    os.kill(os.getpid(), signal.SIGTERM)
                    return 1001

            globals()['load_session_tokens'] = lambda: StandIn()
            try:
                session = 'ses_' + f'{next(counts[0]):026x}'
                clear_pid()
                text, exit_code, code = run_junior(
                    STAND_IN, tmp, ['--session', session], 60, ceiling=1000)
            finally:
                globals()['load_session_tokens'] = real_tokens
            expect('token ceiling a signal during the watch keeps its own code',
                   (exit_code, 'exit signal SIGTERM' in text.split('\n'),
                    'error token-ceiling' not in text), (143, True, True))

            set_policy()
            session = 'ses_' + f'{next(counts[0]):026x}'
            mint(session)
            clear_pid()
            clear_record()
            build_store([(session, None, {'input': 1001})])
            args = parse(['start', tmp, brief, '--session', session, '--detach',
                          '--pull-request', 'o/r#1', '--timeout', '60'])[1]
            code, _out, _err = capture(lambda: run_start(args))
            deadline = time.monotonic() + 10
            state = None
            while time.monotonic() < deadline:
                state = read_state(session_path(session, '.json'))
                if (isinstance(state, dict) and state.get('status') == 'ended'
                        and not launcher_running(session)):
                    break
                time.sleep(0.05)
            stopped = dict(state or {}, summary='header\n\nOutcome: stopped\n')
            first = return_brief(state or {}, 'head').split('\n')[0] if state else None
            expect('token ceiling a detached stub records the exit and fails',
                   (code, (state or {}).get('status'), (state or {}).get('exit'),
                    outcome(state or {}), outcome(stopped), first),
                   (0, 'ended', TOKEN_CEILING, 'failed', 'failed',
                    f'junior {session} failed o/r#1'))

            tree = os.path.join(tmp, 'tree')
            for words in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, 'remote', 'add', 'origin', 'https://github.com/o/r.git'],
                          ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=env, check=True, capture_output=True)

            def continue_args(session):
                return parse(['continue', tree, session, brief])[1]

            set_policy()
            over_session = 'ses_' + f'{next(counts[0]):026x}'
            write_state(session_path(over_session, '.json'),
                        {'session': over_session, 'model': FLASH, 'status': 'ended', 'exit': 0})
            with open(session_path(over_session, '.json'), 'rb') as f:
                over_state = f.read()
            build_store([(over_session, None, {'input': 1001})])
            orchestrator_before = (open(state_file, 'rb').read()
                                   if os.path.exists(state_file) else None)
            failure, code = failure_of(lambda: run_continue(continue_args(over_session)))
            orchestrator_after = (open(state_file, 'rb').read()
                                  if os.path.exists(state_file) else None)
            message = (f'session {over_session} has used 1001 weighted tokens, over [budget] '
                       f'session_tokens = 1000; mint a fresh session for what is left')
            expect('token ceiling continue over the ceiling is refused',
                   (failure, code, open(session_path(over_session, '.json'), 'rb').read()
                    == over_state, orchestrator_after == orchestrator_before,
                    os.path.exists(session_path(over_session, HAND_OFF))),
                   (message, None, True, True, False))

            exact_session = 'ses_' + f'{next(counts[0]):026x}'
            write_state(session_path(exact_session, '.json'),
                        {'session': exact_session, 'model': FLASH, 'status': 'ended', 'exit': 0})
            build_store([(exact_session, None, {'input': 1000})])
            os.environ['FAKE_OPENCODE_EXPORT'] = '1'
            os.environ['FAKE_OPENCODE_SAY'] = 'done'
            try:
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    failure, code = failure_of(
                        lambda: run_continue(continue_args(exact_session)))
            finally:
                os.environ.pop('FAKE_OPENCODE_EXPORT', None)
                os.environ.pop('FAKE_OPENCODE_SAY', None)
            expect('token ceiling continue at the ceiling passes', (failure, code), (None, 0))

            def passes_the_ceiling(*extra):
                """Continue a session that is under the ceiling at the start and over it at the
                first look of the watch, with the words `extra`: what `capture` returns."""
                totals = iter((500,))

                class Passes:
                    def tree_total(self, store, session):
                        return next(totals, 1001)

                globals()['load_session_tokens'] = lambda: Passes()
                os.environ['FAKE_OPENCODE_EXPORT'] = '1'
                try:
                    args = parse(['continue', tree, exact_session, brief, *extra])[1]
                    return capture(lambda: run_continue(args))
                finally:
                    globals()['load_session_tokens'] = real_tokens
                    os.environ.pop('FAKE_OPENCODE_EXPORT', None)

            code, out, _err = passes_the_ceiling('--timeout', '5')
            expect('token ceiling a continued run is stopped',
                   (code, 'exit stopped: token ceiling' in out.split('\n')), (1, True))

            write_state(session_path(exact_session, '.json'),
                        {'session': exact_session, 'model': FLASH, 'status': 'ended', 'exit': 0,
                         'runs': 1})
            code, _out, _err = passes_the_ceiling('--timeout', '5', '--detach')
            deadline = time.monotonic() + 30
            state = None
            while time.monotonic() < deadline:
                state = read_state(session_path(exact_session, '.json')) or {}
                if (state.get('runs') == 2 and state.get('status') == 'ended'
                        and not launcher_running(exact_session)):
                    break
                time.sleep(0.05)
            expect('token ceiling a detached continued run is stopped',
                   (code, (state or {}).get('status'), (state or {}).get('exit')),
                   (0, 'ended', TOKEN_CEILING))

            def hand_off_case(total):
                caller = 'ses_' + f'{next(counts[0]):026x}'
                senior_agent = ids.mint(ledger, None, 'opencode', handle=caller, model=FLASH,
                                        agent_type='senior-engineer')
                junior = 'ses_' + f'{next(counts[0]):026x}'
                ids.mint(ledger, senior_agent, 'opencode', handle=junior, model=FLASH,
                         agent_type=AGENT)
                fd = take_lock(session_path(caller, '.lock'))
                try:
                    orchestrator.save_state(state_file, {'rows': [{
                        'session': caller, 'owner': 'none', 'lane': 'lane-x',
                        'started': utc_now(), 'heartbeat': utc_now(), 'pid': 20}],
                        'queue': [], 'last_prune': None})
                    write_state(session_path(junior, '.json'),
                                {'session': junior, 'status': 'ended',
                                 'pull_request': 'o/r#1', 'worktree': tree, 'model': FLASH})
                    build_store([(junior, None, {'input': total})])
                    table = {1: (0, ['/sbin/init']),
                             20: (1, ['python3', 'script/opencode_junior', 'start', '/w', '/b']),
                             50: (20, ['opencode', 'run', '--standalone', '--agent',
                                       'senior-engineer', '--format', 'json', '--session',
                                       caller])}
                    args = parse(['hand-off', tree, brief, '--session', junior,
                                  '--pull-request', 'o/r#1'])[1]
                    with open(session_path(junior, '.json'), 'rb') as f:
                        before = f.read()
                    orchestrator_before = (open(state_file, 'rb').read()
                                           if os.path.exists(state_file) else None)
                    out, err = io.StringIO(), io.StringIO()
                    failure = None
                    try:
                        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                            code = run_hand_off(args, table=table, pid=50, state_path=state_file)
                    except Failure as story:
                        failure = str(story)
                        code = None
                    with open(session_path(junior, '.json'), 'rb') as f:
                        unchanged = f.read() == before
                    orchestrator_after = (open(state_file, 'rb').read()
                                          if os.path.exists(state_file) else None)
                    exists = os.path.exists(session_path(junior, HAND_OFF))
                    return (failure, code, out.getvalue(), exists, unchanged,
                            orchestrator_after == orchestrator_before, junior)
                finally:
                    os.close(fd)
                    for ending in ('.lock', '.json'):
                        with contextlib.suppress(FileNotFoundError):
                            os.unlink(session_path(caller, ending))
                    for ending in ('.json', HAND_OFF, HAND_OFF_TEXT):
                        with contextlib.suppress(FileNotFoundError):
                            os.unlink(session_path(junior, ending))

            failure, code, out, exists, unchanged, same, junior = hand_off_case(1001)
            message = (f'session {junior} has used 1001 weighted tokens, over [budget] '
                       f'session_tokens = 1000; mint a fresh session for what is left')
            expect('token ceiling hand-off over the ceiling is refused',
                   (failure, code, out, exists, unchanged, same),
                   (message, None, '', False, True, True))

            failure, code, out, exists, unchanged, same, junior = hand_off_case(1000)
            expect('token ceiling hand-off at the ceiling passes',
                   (failure, code, out.strip(), exists),
                   (None, 0, f'WAITING junior-start {junior} on o/r#1', True))

            def error_of(thunk):
                try:
                    thunk()
                except orchestrator.Error as err:
                    return str(err)
                return None

            absent = write('budget-absent.toml', '[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 1\n')
            got = orchestrator.load_policy(
                env={'AGENT_WORKFLOW_ORCHESTRATOR': absent}, announce=False)
            expect('token ceiling policy defaults to 150000000', got['session_tokens'],
                   150000000)
            valued = write('budget-valued.toml', '[budget]\nsession_tokens = 5000\n')
            got = orchestrator.load_policy(
                env={'AGENT_WORKFLOW_ORCHESTRATOR': valued}, announce=False)
            expect('token ceiling policy reads the value', got['session_tokens'], 5000)
            for label, body in (
                    ('zero', '[budget]\nsession_tokens = 0\n'),
                    ('negative', '[budget]\nsession_tokens = -1\n'),
                    ('a bool', '[budget]\nsession_tokens = true\n'),
                    ('a float', '[budget]\nsession_tokens = 1.5\n'),
                    ('text', '[budget]\nsession_tokens = "x"\n')):
                bad = write('budget-bad.toml', body)
                expect(f'token ceiling policy refuses {label}',
                       error_of(lambda: orchestrator.load_policy(
                           env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)),
                       f'{bad}: session_tokens must be an integer at least 1')
            unknown = write('budget-unknown.toml', '[budget]\nother = 1\n')
            expect('token ceiling policy refuses an unknown key',
                   error_of(lambda: orchestrator.load_policy(
                       env={'AGENT_WORKFLOW_ORCHESTRATOR': unknown}, announce=False)),
                   f"{unknown}: unknown key 'other' in [budget]")

            set_policy()
            real_credit = orchestrator.credit_state
            out, err = io.StringIO(), io.StringIO()
            try:
                orchestrator.credit_state = lambda *a, **k: (None, 0.0)
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = run_status(None)
            finally:
                orchestrator.credit_state = real_credit
            policy_line = next((line for line in out.getvalue().split('\n')
                                if line.startswith('policy ')), '')
            expect('token ceiling status ends its policy line with session_tokens',
                   (code, policy_line.endswith(' session_tokens=1000')), (0, True))
    finally:
        globals().update(real)
        globals()['load_session_tokens'] = real_tokens
        TRAILERS.clear()
        TRAILERS.update(trailers)
        ROUTES.clear()
        ROUTES.update(routes)
        os.environ.clear()
        os.environ.update(saved)


def selftest_memory_limit(expect):
    """The memory limit of a run (#629): the policy key, a host that cannot limit, and, where a
    systemd user manager runs, real runs in scopes of their own. No model, no network."""
    live = ('memory limit a run past its limit ends and names it',
            'memory limit the scope of a run that goes on has the MemoryMax of the policy',
            'memory limit a run beside it goes on, and keeps its scope until its end',
            'memory limit a detached run records the exit and fails',
            'memory limit a Claude run past its limit names it',
            'memory limit a failed run and a killed run do not name it',
            'memory limit the arguments of a run are unchanged and it has no swap',
            'memory limit no scope is left behind')
    saved = dict(os.environ)
    stubbed = globals()['run_scope']
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)

            def write(name, text, mode=0o600):
                path = os.path.join(tmp, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                os.chmod(path, mode)
                return path

            def capture(thunk):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        got = thunk()
                    except Exception as story:
                        got = f'raised {type(story).__name__}: {story}'
                return got, out.getvalue(), err.getvalue()

            orchestrator = load_orchestrator()

            def policy_of(body):
                path = write('host.toml', body)
                try:
                    return orchestrator.load_policy(
                        env={'AGENT_WORKFLOW_ORCHESTRATOR': path}, announce=False)['run_memory']
                except orchestrator.Error as err:
                    return str(err).replace(path, 'P')

            refused = 'P: run_memory must be a size such as "16G" or "512M"'
            expect('memory limit policy defaults to 16G', policy_of('[host]\nslots = 4\n'), '16G')
            expect('memory limit policy reads the value',
                   [policy_of(f'[host]\nrun_memory = "{size}"\n') for size in ('512M', '40G')],
                   ['512M', '40G'])
            expect('memory limit policy refuses what is not a size',
                   [policy_of(f'[host]\nrun_memory = {value}\n') for value in
                    ('16', '"16"', '"0G"', '"016G"', '"16g"', '"1.5G"', '"infinity"', '"50%"',
                     '"16G\\n"', '"1234567G"', 'true')], [refused] * 11)

            globals()['run_scope'] = RUN_SCOPE
            expect('memory limit none asked for', capture(lambda: run_scope(None, 's')),
                   (([], None), '', ''))
            empty = os.path.join(tmp, 'empty')
            os.mkdir(empty)
            os.environ['PATH'] = empty
            try:
                got = capture(lambda: run_scope('64M', 's'))
                no_systemctl = ended_by_memory('x.scope', 1)
            finally:
                os.environ['PATH'] = saved.get('PATH', os.defpath)
            expect('memory limit a host without systemd starts the run and says so', got,
                   (([], None), '',
                    'opencode_junior: this run has no memory limit: systemctl is missing\n'))
            expect('memory limit a systemctl that cannot run is no memory end',
                   no_systemctl, False)
            expect('memory limit no scope, a good exit and a word are no memory end',
                   [ended_by_memory(None, -9), ended_by_memory('x.scope', 0),
                    ended_by_memory('x.scope', 'timeout')], [False] * 3)

            bad_policy = write('bad-policy.toml', '[host]\nhelpers_per_slot = 0\nrun_memory = 16\n')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = bad_policy
            try:
                stopped = capture(lambda: run_memory(orchestrator))
            finally:
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = saved['AGENT_WORKFLOW_ORCHESTRATOR']
            expect('memory limit a policy that cannot be read stops the run', stopped,
                   (f'raised Failure: {bad_policy}: run_memory must be a size such as "16G" or '
                    '"512M"', '', ''))

            bindir = os.path.join(tmp, 'systemctl-bin')
            os.mkdir(bindir)
            called = os.path.join(tmp, 'systemctl-called')
            write('systemctl-bin/systemctl', (
                '#!/bin/sh\n'
                'if [ "$1" = "--user" ] && [ "$2" = "show" ]; then\n'
                f'  if [ -e {shlex.quote(called)} ]; then\n'
                '    printf "ActiveState=failed\\nResult=oom-kill\\n"\n'
                '  else\n'
                f'    : > {shlex.quote(called)}\n'
                '    printf "ActiveState=active\\nResult=success\\n"\n'
                '  fi\n'
                'fi\n'
                'exit 0\n'), 0o755)
            os.environ['PATH'] = bindir + os.pathsep + saved.get('PATH', os.defpath)
            try:
                active = ended_by_memory('x.scope', -9)
            finally:
                os.environ['PATH'] = saved.get('PATH', os.defpath)
            expect('memory limit a scope still active is asked again', active, True)

            if capture(lambda: run_scope('64M', 's'))[0] == ([], None):
                print('opencode_junior: selftest: no user manager, the live memory cases did not '
                      'run')
                for label in live:
                    expect(label, None, None)
                return

            # An earlier part made this process the subreaper through `run_child`; clear the flag
            # so that the next `run_child`'s `kill_tree(..., orphans=True)` does not end the
            # detached launcher of `beside`.
            import ctypes
            ctypes.CDLL(None, use_errno=True).prctl(36, 0, 0, 0, 0)

            tag = uuid.uuid4().hex[:20]
            numbers = itertools.count(1)

            def session():
                """A session of this self-test alone, minted, so that its scope can be found."""
                made = f'ses_{tag}{next(numbers):06x}'
                ids.mint(os.environ['AGENT_WORKFLOW_LEDGER'], None, 'opencode', handle=made,
                         model=FLASH, agent_type=AGENT)
                return made

            def units(name):
                shown = subprocess.run(
                    ['systemctl', '--user', 'list-units', '--all', '--plain', '--no-legend',
                     f'agent_workflow_run_{name}*'], capture_output=True, text=True).stdout
                return [line.split()[0] for line in shown.splitlines()]

            def until(condition):
                deadline = time.monotonic() + 30
                while not condition():
                    if time.monotonic() >= deadline:
                        return False
                    time.sleep(0.05)
                return True

            ids = load_agent_id()
            os.environ.update(
                HOME=tmp, OPENCODE_BIN=STAND_IN, OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                AGENT_WORKFLOW_ORCHESTRATOR=write(
                    'policy.toml', '[host]\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n'
                    'run_memory = "96M"\n\n[remediate]\nprune_command = ""\n'),
                GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'pid'))
            brief = write('brief.md', 'plan-review of o/r#9: do the thing')
            done = os.path.join(tmp, 'done')
            eat = write('eat.py', 'held = bytearray(400 * 1024 * 1024)\n')
            eating = f'{shlex.quote(sys.executable)} {shlex.quote(eat)}'
            story = ('error memory-limit: the run and the commands in it passed [host] run_memory '
                     '= 96M, and the kernel ended them all; do not start the same command again '
                     'without script/heavy --memory')

            def start(name, *more, command, wait_for=brief):
                os.environ.update(FAKE_OPENCODE_RUN=command, FAKE_OPENCODE_RUN_DONE=wait_for,
                                  FAKE_OPENCODE_SAY='Outcome: done')
                args = parse(['start', tmp, brief, '--session', name, '--timeout', '60',
                              *more])[1]
                return capture(lambda: run_start(args))

            def state_of(name):
                return read_state(session_path(name, '.json')) or {}

            beside = session()
            code, _out, _err = start(beside, '--detach', '--pull-request', 'o/r#1',
                                     command='true', wait_for=done)
            until(lambda: units(beside))
            shown = [subprocess.run(['systemctl', '--user', 'show', unit, '-p', 'MemoryMax',
                                     '-p', 'OOMPolicy'], capture_output=True, text=True)
                     .stdout.split() for unit in units(beside)]

            alone = session()
            code_alone, out, err = start(alone, command=eating)
            lines = out.split('\n\n')[0].split('\n')
            expect(live[0], (code_alone, 'exit stopped: memory limit' in lines, story in lines,
                             err), (1, True, True, ''))
            expect(live[1], (code, [sorted(one) for one in shown]),
                   (0, [['MemoryMax=100663296', 'OOMPolicy=kill']]))
            going = (state_of(beside).get('status'), len(units(beside)))
            write('done', '')
            until(lambda: state_of(beside).get('status') == 'ended')
            expect(live[2], (going, state_of(beside).get('exit'), outcome(state_of(beside))),
                   (('running', 1), 0, 'done'))

            detached = session()
            code, _out, _err = start(detached, '--detach', '--pull-request', 'o/r#1',
                                     command=eating)
            until(lambda: state_of(detached).get('status') == 'ended')
            state = state_of(detached)
            expect(live[3], (code, state.get('exit'), outcome(state),
                             outcome(dict(state, summary='header\n\nOutcome: stopped\n')),
                             story in str(state.get('summary'))),
                   (0, MEMORY_LIMIT, 'failed', 'failed', True))

            claude = write('claude', f'#!/bin/sh\n{eating}\nsleep 60\n', 0o700)
            text, exit_code, code = run_claude(claude, tmp, session(), CLAUDE_OPUS, REVIEW_ROLE,
                                               'review', 60, memory='96M')
            expect(live[4], (exit_code, code, story in text.split('\n\n')[0].split('\n')),
                   (137, 137, True))

            ends = []
            for command in ('exit 1', 'kill -9 $$'):
                prefix, unit = run_scope('96M', session())
                code = run_child([*prefix, 'sh', '-c', command], tmp, dict(os.environ), 60)[0]
                ends.append((code, ended_by_memory(unit, code)))
            expect(live[5], ends, [(1, False), (-9, False)])

            prefix, unit = run_scope('96M', session())
            script = ('printf "%s|" "$@"; '
                      'cat "/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.swap.max"')
            log = run_child([*prefix, 'sh', '-c', script, 'sh', '$HOME', '${HOME}', 'a$$b', '%h'],
                            tmp, dict(os.environ), 60)[2]
            expect(live[6], read_text(log, 'log'), '$HOME|${HOME}|a$$b|%h|0\n')
            until(lambda: not units(f'ses_{tag}'))
            expect(live[7], units(f'ses_{tag}'), [])
    finally:
        globals()['run_scope'] = stubbed
        os.environ.clear()
        os.environ.update(saved)


def selftest_short_calls(expect):
    """Short calls (#763): the variables of a Flash run, a gateway role, FLASH_EARLIER, 0, a
    probe, Claude Code, a run left waiting, its folder and processes, `wait`, and the policy.
    Names `selftest_short_calls` and the part `short-calls` are provisional, minted 2026-12-29
    (UTC) by lane/763-short-calls. No model, no network."""
    saved = dict(os.environ)
    trailers = dict(TRAILERS)
    routes = dict(ROUTES)
    short = load_short_wait()
    held_fd = None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)

            def write(name, text, mode=None):
                path = os.path.join(tmp, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                if mode is not None:
                    os.chmod(path, mode)
                return path

            brief = write('brief.md', 'plan-review of o/r#9: do the thing')
            policy = os.path.join(tmp, 'policy.toml')
            envfile = os.path.join(tmp, 'opencode.env')
            env = {name: value for name, value in saved.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG',
                                    'OPENCODE_CONFIG_CONTENT', 'OPENCODE_JUNIOR_CALL_SECONDS',
                                    'OPENCODE_JUNIOR_CALLS')}
            env.update(OPENCODE_BIN=STAND_IN, HOME=tmp,
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                       AGENT_WORKFLOW_ORCHESTRATOR=policy,
                       AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'),
                       GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                       PATH=saved.get('PATH', os.defpath))
            os.environ.clear()
            os.environ.update(env)

            def set_policy(seconds=37, tokens=150000000):
                write('policy.toml', '[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\n'
                      'disk_floor_gb = 0\n\n[remediate]\nprune_command = ""\n\n[budget]\n'
                      f'session_tokens = {tokens}\n'
                      + ('' if seconds is None else f'call_seconds = {seconds}\n'))

            set_policy()
            ids = load_agent_id()
            ledger = env['AGENT_WORKFLOW_LEDGER']
            orchestrator = load_orchestrator()
            counts = [itertools.count(1)]

            def mint(session):
                ids.mint(ledger, None, 'opencode', handle=session, model=FLASH,
                         agent_type=AGENT)

            def capture(thunk):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        code = thunk()
                    except Exception as story:
                        code = f'raised {type(story).__name__}: {story}'
                return code, out.getvalue(), err.getvalue()

            def foreground(model=None):
                if model is None:
                    session = 'ses_' + f'{next(counts[0]):026x}'
                    mint(session)
                    argv = ['start', tmp, brief, '--session', session, '--timeout', '60']
                else:
                    argv = ['start', tmp, brief, '--parent', 'none', '--timeout', '60',
                            '--model', model]
                args = parse(argv)[1]
                return capture(lambda: run_start(args))

            def with_env_file():
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(envfile)
                os.environ['FAKE_OPENCODE_RUN'] = f'env > {shlex.quote(envfile)}'
                os.environ['FAKE_OPENCODE_RUN_DONE'] = brief
                os.environ['FAKE_OPENCODE_SAY'] = 'done'

            def read_env_file():
                with open(envfile, encoding='utf-8') as f:
                    pairs = [line.split('=', 1) for line in f.read().splitlines() if '=' in line]
                return {name: value for name, value in pairs}

            def calls_of(made):
                return (made.get('OPENCODE_JUNIOR_CALL_SECONDS'),
                        made.get('OPENCODE_JUNIOR_CALLS'))

            def log_of(text):
                line = next((line[4:] for line in text.split('\n')
                             if line.startswith('log ')), '')
                return line[:-len('.jsonl')] if line.endswith('.jsonl') else line

            set_policy(37)
            with_env_file()
            code, out, err = foreground()
            made = read_env_file()
            seconds, folder = calls_of(made)
            expect('short calls a Flash run gets both variables',
                   (code, seconds, isinstance(folder, str) and folder.endswith('.calls'),
                    folder == log_of(out) + '.calls'),
                   (0, '37', True, True))

            original_agent = ROUTES[AGENT]
            ROUTES[AGENT] = 'gateway/deepseek-1214'
            TRAILERS['gateway/deepseek-1214'] = {
                'name': 'DeepSeek V4.1 Flash', 'address': 'noreply@deepseek.com'}
            try:
                set_policy(37)
                with_env_file()
                code, out, err = foreground()
                made = read_env_file()
            finally:
                ROUTES[AGENT] = original_agent
                TRAILERS.pop('gateway/deepseek-1214', None)
            seconds, folder = calls_of(made)
            expect('short calls a gateway role on the same snapshot gets both',
                   (code, seconds, isinstance(folder, str) and folder.endswith('.calls')),
                   (0, '37', True))

            set_policy(37)
            with_env_file()
            code, out, err = foreground(model=FLASH_EARLIER)
            made = read_env_file()
            expect('short calls a run on FLASH_EARLIER gets neither',
                   (code, calls_of(made)), (0, (None, None)))

            set_policy(0)
            os.environ['OPENCODE_JUNIOR_CALL_SECONDS'] = '9'
            os.environ['OPENCODE_JUNIOR_CALLS'] = os.path.join(tmp, 'inherited')
            try:
                with_env_file()
                code, out, err = foreground()
            finally:
                os.environ.pop('OPENCODE_JUNIOR_CALL_SECONDS', None)
                os.environ.pop('OPENCODE_JUNIOR_CALLS', None)
            made = read_env_file()
            expect('short calls call_seconds = 0 gives neither',
                   (code, calls_of(made)), (0, (None, None)))

            set_policy(37)
            os.environ['OPENCODE_JUNIOR_CALL_SECONDS'] = '9'
            os.environ['OPENCODE_JUNIOR_CALLS'] = os.path.join(tmp, 'inherited')
            try:
                with_env_file()
                code, out, err = capture(lambda: run_probe(parse(['probe'])[1]))
            finally:
                os.environ.pop('OPENCODE_JUNIOR_CALL_SECONDS', None)
                os.environ.pop('OPENCODE_JUNIOR_CALLS', None)
            made = read_env_file()
            expect('short calls a probe gets neither', calls_of(made), (None, None))

            os.environ['OPENCODE_JUNIOR_CALL_SECONDS'] = '9'
            os.environ['OPENCODE_JUNIOR_CALLS'] = os.path.join(tmp, 'inherited')
            try:
                made = claude_env(tmp)
            finally:
                os.environ.pop('OPENCODE_JUNIOR_CALL_SECONDS', None)
                os.environ.pop('OPENCODE_JUNIOR_CALLS', None)
            expect('short calls a Claude run gets neither',
                   (made.get('OPENCODE_JUNIOR_CALL_SECONDS'),
                    made.get('OPENCODE_JUNIOR_CALLS')), (None, None))

            status_file = os.path.join(tmp, 'left.status')
            folder_file = os.path.join(tmp, 'left.folder')
            pids_file = os.path.join(tmp, 'left.pids')
            runner = write('left_runner.py', (
                'import json, os, sys\n'
                f'sys.path.insert(0, {os.path.dirname(SHORT_WAIT_PATH)!r})\n'
                'import short_wait\n'
                "os.environ['OPENCODE_JUNIOR_CALL_SECONDS'] = '1'\n"
                "code = short_wait.run(['sleep', '300'], 'short_wait', 'sleep 300')\n"
                f"with open({status_file!r}, 'w') as f:\n"
                '    f.write(str(code))\n'
                "folder = os.environ['OPENCODE_JUNIOR_CALLS']\n"
                f"with open({folder_file!r}, 'w') as f:\n"
                '    f.write(folder)\n'
                'pids = []\n'
                'for name in os.listdir(folder):\n'
                '    record = os.path.join(folder, name)\n'
                '    if len(name) != 32 or not os.path.isdir(record):\n'
                '        continue\n'
                "    path = os.path.join(record, 'pid')\n"
                '    if os.path.exists(path):\n'
                '        with open(path) as f:\n'
                '            pids.append(int(f.read().strip()))\n'
                'children = []\n'
                "for entry in os.listdir('/proc'):\n"
                '    if not entry.isdigit():\n'
                '        continue\n'
                '    try:\n'
                "        with open(f'/proc/{entry}/stat') as f:\n"
                '            text = f.read()\n'
                "        rest = text[text.rfind(')') + 2:].split()\n"
                '        if int(rest[1]) in pids:\n'
                '            children.append(int(entry))\n'
                '    except Exception:\n'
                '        pass\n'
                f"with open({pids_file!r}, 'w') as f:\n"
                '    json.dump(pids + children, f)\n'))
            set_policy(37)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(status_file)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(folder_file)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(pids_file)
            os.environ['FAKE_OPENCODE_RUN'] = (
                f'{shlex.quote(sys.executable)} {shlex.quote(runner)}')
            os.environ['FAKE_OPENCODE_RUN_DONE'] = brief
            os.environ['FAKE_OPENCODE_SAY'] = 'done'
            code, out, err = foreground()
            with open(status_file, encoding='utf-8') as f:
                left_status = f.read().strip()
            lines = out.split('\n')
            at = next((index for index, line in enumerate(lines)
                       if line.startswith('commands ')), None)
            left_line = lines[at + 1] if at is not None and at + 1 < len(lines) else None
            expect('short calls a run that is left prints left waiting',
                   (code, left_status, left_line), (0, '76', 'left waiting sleep 300'))
            with open(folder_file, encoding='utf-8') as f:
                left_folder = f.read()
            expect('short calls the folder of the records is gone',
                   os.path.exists(left_folder), False)
            with open(pids_file, encoding='utf-8') as f:
                left_pids = json.load(f)
            expect('short calls no process of a left run is alive',
                   (len(left_pids) >= 2, all(gone(pid) for pid in left_pids)), (True, True))

            running_session = 'ses_' + f'{next(counts[0]):026x}'
            running_state = {'session': running_session, 'status': 'running', 'agent': AGENT,
                             'pull_request': 'o/r#1', 'worktree': tmp}
            write_state(session_path(running_session, '.json'), running_state)
            held_fd = take_lock(session_path(running_session, '.lock'))
            os.environ[short.SECONDS] = '1'
            os.environ[short.FOLDER] = os.path.join(tmp, 'calls')
            try:
                running = f'junior {running_session} running o/r#1\n'
                request = (f'opencode_junior: {running_session} still runs. Run exactly the same '
                           f'command again now, with no other call and no text before it.\n')
                began = time.monotonic()
                code, out, err = capture(
                    lambda: run_wait(parse(['wait', running_session, '--timeout', '30'])[1]))
                taken = time.monotonic() - began
                expect('short calls wait returns at the limit',
                       (code, taken < 15, out, err), (2, True, running, request))

                code, out, err = capture(
                    lambda: run_wait(parse(['wait', running_session, '--timeout', '0'])[1]))
                expect('short calls wait --timeout 0 asks for nothing',
                       (code, out, err), (2, running, ''))

                code, out, err = capture(
                    lambda: run_wait(parse(['wait', running_session, '--timeout', '0.5'])[1]))
                expect('short calls wait with a shorter --timeout asks for nothing',
                       (code, out, err), (2, running, ''))
            finally:
                os.environ.pop(short.SECONDS, None)
                os.environ.pop(short.FOLDER, None)
                os.close(held_fd)
                held_fd = None

            ended_session = 'ses_' + f'{next(counts[0]):026x}'
            ended_state = {'session': ended_session, 'status': 'ended', 'exit': 0,
                           'agent': AGENT, 'pull_request': 'o/r#1', 'worktree': tmp,
                           'base': None, 'branch': None, 'owner': 'none', 'model': FLASH,
                           'runs': 1, 'started': '2026-12-29T00:00:00Z',
                           'summary': 'exit 0\nlog /l.jsonl\n\nOutcome: done\n'}
            write_state(session_path(ended_session, '.json'), ended_state)
            code, out, err = capture(
                lambda: run_wait(parse(['wait', ended_session, '--timeout', '30'])[1]))
            brief_text = return_brief(
                ended_state, git_out(ended_state['worktree'], 'rev-parse', 'HEAD'))
            expect('short calls wait of an ended session gives the brief',
                   (code, out, err), (0, brief_text, ''))

            def error_of(thunk):
                try:
                    thunk()
                except orchestrator.Error as err:
                    return str(err)
                return None

            absent = write('short-budget-absent.toml', '[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 1\n')
            got = orchestrator.load_policy(
                env={'AGENT_WORKFLOW_ORCHESTRATOR': absent}, announce=False)
            expect('short calls policy defaults to 110', got['call_seconds'], 110)
            valued = write('short-budget-valued.toml', '[budget]\ncall_seconds = 5\n')
            got = orchestrator.load_policy(
                env={'AGENT_WORKFLOW_ORCHESTRATOR': valued}, announce=False)
            expect('short calls policy reads the value', got['call_seconds'], 5)
            zero = write('short-budget-zero.toml', '[budget]\ncall_seconds = 0\n')
            got = orchestrator.load_policy(
                env={'AGENT_WORKFLOW_ORCHESTRATOR': zero}, announce=False)
            expect('short calls policy reads 0', got['call_seconds'], 0)
            for label, body in (
                    ('negative', '[budget]\ncall_seconds = -1\n'),
                    ('a bool', '[budget]\ncall_seconds = true\n'),
                    ('a float', '[budget]\ncall_seconds = 1.5\n'),
                    ('text', '[budget]\ncall_seconds = "x"\n')):
                bad = write('short-budget-bad.toml', body)
                expect(f'short calls policy refuses {label}',
                       error_of(lambda: orchestrator.load_policy(
                           env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)),
                       f'{bad}: call_seconds must be an integer at least 0')

            set_policy(110, 1000)
            real_credit = orchestrator.credit_state
            out, err = io.StringIO(), io.StringIO()
            try:
                orchestrator.credit_state = lambda *a, **k: (None, 0.0)
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = run_status(None)
            finally:
                orchestrator.credit_state = real_credit
            policy_line = next((line for line in out.getvalue().split('\n')
                                if line.startswith('policy ')), '')
            expect('short calls status names call_seconds before session_tokens',
                   (code, policy_line.endswith(' call_seconds=110 session_tokens=1000'),
                    policy_line.find('call_seconds=110') < policy_line.find('session_tokens=1000')),
                   (0, True, True))
    finally:
        if held_fd is not None:
            os.close(held_fd)
        TRAILERS.clear()
        TRAILERS.update(trailers)
        ROUTES.clear()
        ROUTES.update(routes)
        os.environ.clear()
        os.environ.update(saved)



def selftest_no_event(expect):
    """A run that prints no event after its start (#817): the reason it ends with, one whose first
    event is late, the hand-off that starts a junior once more, the second such end of a lane, a
    Claude Code run, and what `status` says of a run's last event. No model, no network."""
    saved = dict(os.environ)
    names = ('WATCH_SECONDS', 'WAIT_SLICE', 'FIRST_EVENT_SECONDS', 'view_pull_request')
    real = {name: globals()[name] for name in names}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)

            def write(name, text, mode=0o644):
                path = os.path.join(tmp, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                os.chmod(path, mode)
                return path

            brief = write('brief.md', 'plan-review of o/r#9: do the thing')
            env = {name: value for name, value in saved.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG',
                                    'OPENCODE_CONFIG_CONTENT')}
            env.update(OPENCODE_BIN=STAND_IN, HOME=tmp,
                       PATH=gh_stand_in(tmp) + os.pathsep + saved.get('PATH', ''),
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                       AGENT_WORKFLOW_ORCHESTRATOR=write(
                           'policy.toml', '[host]\nslots = 1024\nper_owner = 1024\n'
                           'disk_floor_gb = 0\n\n[remediate]\nprune_command = ""\n'),
                       AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'),
                       GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                       FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_EXPORT_DIRECTORY=tmp,
                       FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'pid'))
            os.environ.clear()
            os.environ.update(env)
            ids = load_agent_id()
            globals().update(WATCH_SECONDS=0.1, WAIT_SLICE=0.1)
            told = 'error no-event: no event in the {} seconds after the start'

            def quiet(thunk):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        return thunk(), out.getvalue(), err.getvalue()
                    except Failure as story:
                        return str(story), out.getvalue(), err.getvalue()

            def minted():
                session = mint_session()
                ids.mint(ids.default_ledger(), None, 'opencode', handle=session, model=FLASH,
                         agent_type=AGENT)
                return session

            def ended(session):
                """The state of `session` once its launcher has gone."""
                for _ in range(1200):
                    state = read_state(session_path(session, '.json'))
                    if (state is not None and state['status'] == 'ended'
                            and not launcher_running(session)):
                        return state
                    time.sleep(0.05)
                return {}

            def silent(limit, thunk, **extra):
                """`thunk` with a limit of `limit` seconds and a stand-in that prints nothing."""
                globals()['FIRST_EVENT_SECONDS'] = limit
                os.environ.update(FAKE_OPENCODE_SILENT='1', **extra)
                try:
                    return quiet(thunk)
                finally:
                    globals()['FIRST_EVENT_SECONDS'] = real['FIRST_EVENT_SECONDS']
                    for name in ('FAKE_OPENCODE_SILENT', *extra):
                        del os.environ[name]

            def detached(session, pull_request, *words):
                return run_start(parse(['start', tmp, brief, '--session', session, '--detach',
                                        '--pull-request', pull_request, '--timeout', '60',
                                        *words])[1])

            began = time.monotonic()
            code, out, _err = silent(0, lambda: run_start(parse(
                ['start', tmp, brief, '--session', minted(), '--timeout', '60'])[1]))
            lines = out.split('\n')
            expect('no event a foreground run ends with its reason',
                   (code, 'exit stopped: no event' in lines, told.format(0) in lines,
                    time.monotonic() - began < 30), (1, True, True, True))
            late = ('sleep 1; echo \'{"type":"step_start","sessionID":"ses_x"}\'; sleep 6')
            code, out, _err = silent(
                5, lambda: run_start(parse(['start', tmp, brief, '--session', minted(),
                                            '--timeout', '60'])[1]),
                FAKE_OPENCODE_RUN=late, FAKE_OPENCODE_RUN_DONE=brief, FAKE_OPENCODE_SAY='done')
            expect('no event a run whose first event is late goes on',
                   (code, 'exit 0' in out.split('\n'), out.endswith('\n\ndone\n')),
                   (0, True, True))
            log = write('log.jsonl', 'a warning\n[1]\n')
            found = [has_event(log), has_event(os.path.join(tmp, 'absent'))]
            write('log.jsonl', 'a warning\n{"type": "x"}\n')
            expect('no event what counts as an event', [*found, has_event(log)],
                   [False, True, True])

            session, pull_request = minted(), 'o/r#3'
            silent(0, lambda: detached(session, pull_request))
            state = ended(session)
            records = hand_offs()
            owner = state.get('owner')
            expect('no event a detached junior is handed off again',
                   (state.get('exit'), outcome(state), refused_start(state),
                    state.get('no_event'), len(records),
                    records and {key: records[0][key] for key in (
                        'session', 'owner', 'kind', 'worktree', 'pull_request', 'timeout', 'by',
                        'role')},
                    records and read_text(records[0]['text'], 'text')),
                   (NO_EVENT, 'failed', None, [state.get('ended')], 1,
                    {'session': session, 'owner': owner, 'kind': 'start', 'worktree': tmp,
                     'pull_request': pull_request, 'timeout': 60, 'by': session, 'role': AGENT},
                    'plan-review of o/r#9: do the thing'))
            answer = {'state': 'OPEN',
                      'body': f'**Lane:** `x` \u00b7 **Owner:** `{owner}` since t\n'}
            globals()['view_pull_request'] = lambda *_words: json.dumps(answer)

            def again(one):
                return run_junior_start(parse(['junior-start', one])[1])

            path = session_path(session, '.json')
            write_state(path, dict(state, exit='timeout'))
            refused = quiet(lambda: again(session))[0]
            write_state(path, state)
            expect('no event its record is refused for any other end', (refused, len(hand_offs())),
                   (f'the hand-off of {session} is not one that hand-off writes', 1))
            answer['body'] = answer['body'].replace(owner, 'none')
            refused = quiet(lambda: again(session))[0]
            answer['body'] = answer['body'].replace('none', owner)
            expect('no event a lane that somebody took is left',
                   (refused, len(hand_offs()), read_state(path)),
                   (f'{pull_request} names the owner none, not {owner}; nothing started', 1,
                    state))
            expect('no event only a hand-off starts the session again',
                   quiet(lambda: detached(session, pull_request))[0],
                   f'session {session} already has a state file')
            os.environ['FAKE_OPENCODE_SAY'] = 'Outcome: done'
            code = quiet(lambda: again(session))[0]
            del os.environ['FAKE_OPENCODE_SAY']
            second = ended(session)
            expect('no event the second start runs under the same owner',
                   (code, outcome(second), second.get('runs'), second.get('owner'),
                    second.get('no_event'), hand_offs()),
                   (0, 'done', 2, owner, state['no_event'], []))

            message = write('message.md', 'fix it')
            other = 'o/r#4'
            lane = minted()
            os.environ['FAKE_OPENCODE_SAY'] = 'Outcome: done'
            quiet(lambda: detached(lane, other))
            ended(lane)
            del os.environ['FAKE_OPENCODE_SAY']
            silent(0, lambda: run_continue(parse(['continue', tmp, lane, message, '--detach',
                                                  '--timeout', '60'])[1]))
            state = ended(lane)
            records = hand_offs()

            def held_lines():
                return [line.lower() for line in quiet(lambda: run_status(None))[1].split('\n')
                        if line.startswith('held ')]

            first_held = held_lines()
            expect('no event a continued junior is handed off again',
                   (state.get('exit'), [(one['session'], one['kind']) for one in records],
                    records and read_text(records[0]['text'], 'text')),
                   (NO_EVENT, [(lane, 'continue')], 'fix it'))
            answer['body'] = f"**Lane:** `x` \u00b7 **Owner:** `{state['owner']}` since t\n"
            silent(0, lambda: again(lane))
            state = ended(lane)
            newer = minted()
            silent(0, lambda: detached(newer, other.upper()))
            third = ended(newer)
            now = utc_clock()
            states = [state, third]
            expect('no event status names a held lane after its second end only',
                   (first_held, held_lines()),
                   ([], [f'held {other} (no event twice)']))
            expect('no event a second end of the lane is not handed off',
                   (state.get('runs'), len(state.get('no_event', ())), third.get('exit'),
                    hand_offs(), no_event_ends(states, other, now),
                    no_event_ends(states, other, now + datetime.timedelta(hours=25)),
                    no_event_ends([{'pull_request': other, 'no_event': ['x', None]},
                                   {'pull_request': other, 'no_event': 3}], other, now)),
                   (3, 2, NO_EVENT, [], 3, 0, 0))
            senior = silent(0, lambda: run_start(parse(
                ['start', tmp, brief, '--agent', 'senior-engineer', '--parent', 'none',
                 '--detach', '--pull-request', 'o/r#5', '--timeout', '60'])[1]))[1]
            state = ended(session_of_text(senior))
            expect('no event a senior is not handed off',
                   (state.get('exit'), len(state.get('no_event', ())), hand_offs()),
                   (NO_EVENT, 1, []))

            claude = write('claude', '#!/bin/sh\ncat > /dev/null\nexec sleep 60\n', 0o755)
            globals()['FIRST_EVENT_SECONDS'] = 0
            try:
                text, exit_code, code = run_claude(claude, tmp, mint_session(), CLAUDE_OPUS,
                                                   REVIEW_ROLE, 'review it', 60)
            finally:
                globals()['FIRST_EVENT_SECONDS'] = real['FIRST_EVENT_SECONDS']
            expect('no event a Claude Code run ends the same way',
                   (exit_code, code, 'exit stopped: no event' in text.split('\n'),
                    told.format(0) in text.split('\n')), (1, NO_EVENT, True, True))

            orchestrator = load_orchestrator()
            pid, started = os.getpid(), utc_now()
            base = os.path.join(cache_dir(), utc_clock().strftime('%Y%m%dT%H%M%SZ') + f'-{pid}')
            for one in os.listdir(cache_dir()):
                if one.endswith(f'-{pid}.jsonl'):
                    os.unlink(os.path.join(cache_dir(), one))
            orchestrator.save_state(orchestrator.default_state_path(), {
                'rows': [{'session': mint_session(), 'owner': 'o', 'lane': 'l', 'pid': pid,
                          'started': started, 'heartbeat': started, 'dir': tmp}],
                'queue': [], 'last_prune': None})

            def shown():
                rows = [line for line in quiet(lambda: run_status(None))[1].split('\n')
                        if line.startswith('row ')]
                return [word for line in rows for word in line.split()
                        if word.startswith(('heartbeat=', 'last_event='))]

            said = [shown()]
            open(base + '.jsonl', 'w', encoding='utf-8').close()
            said.append(shown())
            with open(base + '.jsonl', 'w', encoding='utf-8') as f:
                f.write('{"type": "step_start"}\n')
            os.utime(base + '.jsonl', (time.time() - 3600, time.time() - 3600))
            said.append(shown())
            ages = [words[1:] for words in said]
            expect('no event status shows the age of the last event',
                   (ages[:2], 3600 <= int(ages[2][0][len('last_event='):-1]) < 3660),
                   ([['last_event=unknown'], ['last_event=none']], True))
    finally:
        globals().update(real)
        os.environ.clear()
        os.environ.update(saved)



def selftest_steps(expect):
    """The step, the subject and the reason of each run (#630): every brief that a pass or the
    canary writes gives them, a start without them is refused and leaves nothing, and the run
    record and the ledger hold them for a start, a queued start and a `continue`."""
    script = os.path.abspath(__file__)
    ids = load_agent_id()

    def of_folder(name):
        return load_beside(name, os.path.join(ROOT, 'script', f'{name}.py'))

    passing, idle = of_folder('orchestrator_pass'), of_folder('orchestrator_idle')
    sonnets, issues = of_folder('orchestrator_sonnets'), of_folder('orchestrator_opus_issues')
    session, item = 'ses_' + '1' * 26, 'o/r#7'
    url = 'https://github.com/o/r/pull/7#pullrequestreview-1'
    senior = LANE_ROLES[0]
    node = {'repository': {'nameWithOwner': 'o/r'}, 'number': 7, 'comments': {'nodes': []},
            'labels': {'nodes': []}}
    step = type('Step', (), {'passing': passing, 'states': []})()

    def claude_brief(kind, detail):
        return sonnets.Step.brief(step, node, (kind, detail))

    def ended(word):
        last, code = {'done': ('Outcome: done', 0), 'stopped': ('Outcome: stopped', 0),
                      'failed': ('', 1)}[word]
        return return_brief({'session': session, 'pull_request': item, 'agent': AGENT,
                             'status': 'ended', 'exit': code, 'summary': f'exit {code}\n\n{last}',
                             'worktree': '/w', 'branch': 'b', 'base': 'a', 'owner': 'none',
                             'model': FLASH, 'runs': 1}, 'def')

    last = {'session': session, 'ended': '2026-12-28T00:00:00Z'}
    for role, text, issue, want in (
            (SEAT_ROLE, passing.SEAT_BRIEF.format(repository='o/r'), False, ('seat', 'turn')),
            (SWEEP_ROLE, 'sweep the board\n', False, ('sweep', 'due')),
            (SWEEP_ROLE, f'watch {item}\n', False, ('sweep', 'watch')),
            (senior, ended('done'), False, ('final-review', 'junior-done')),
            (senior, ended('stopped'), False, ('repair', 'junior-stopped')),
            (senior, ended('failed'), False, ('repair', 'junior-failed')),
            (senior, idle.brief(item, last, 'none', [], None, 'senior', '2026-12-30T00:00:00Z'),
             False, ('pick-up', 'idle-lane')),
            (senior, idle.brief(item, last, 'none', ['o/r#8'], None, 'senior',
                                '2026-12-30T00:00:00Z'), False, ('pick-up', 'idle-lane')),
            (senior, claude_brief('review', f'plan-review {url}'), False,
             ('plan-answer', 'plan-review')),
            (senior, claude_brief('review', f'final-review {url}'), False,
             ('final-review', 'final-review')),
            (senior, claude_brief('wait', ['o/r#8']), False, ('pick-up', 'wait-ended')),
            (senior, claude_brief('stop', None), False, ('plan-answer', 'sonnet-fallback')),
            (senior, issues.brief_text(item, passing.RETURN_MAY_ARM), True, ('specify', 'issue')),
            (senior, load_beside('canary', os.path.join(ROOT, 'script', 'canary'))
             .WAITED_BRIEF.format(pull_request=item, kind='final'), False,
             ('pick-up', 'wait-ended'))):
        expect(f'steps a written brief names {" ".join(want)}: {text.split(chr(10))[0][:40]}',
               (ids.launch_step(role, text, issue=issue), role == SEAT_ROLE
                or text.startswith('sweep') or ids.named_item(text)), (want, True
                if role == SEAT_ROLE or text.startswith('sweep') else item))

    with tempfile.TemporaryDirectory() as tmp:
        policy = os.path.join(tmp, 'policy.toml')
        ledger = os.path.join(tmp, 'agents.jsonl')
        with open(policy, 'w', encoding='utf-8') as f:
            f.write('[host]\nhelpers_per_slot = 0\nslots = 9\nper_owner = 9\ndisk_floor_gb = 0\n\n'
                    '[remediate]\nprune_command = ""\n')
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
               and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                               'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')}
        env.update(OPENCODE_BIN=STAND_IN, HOME=os.path.realpath(tmp),
                   XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                   XDG_STATE_HOME=os.path.join(tmp, 'state'),
                   XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                   AGENT_WORKFLOW_ORCHESTRATOR=policy, AGENT_WORKFLOW_LEDGER=ledger,
                   INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-installation-tokens.toml'),
                   GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(tmp)),
                   FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='done')
        env['PATH'] = gh_stand_in(tmp) + os.pathsep + env.get('PATH', '')
        states = os.path.join(env['XDG_CACHE_HOME'], 'agent_workflow', 'opencode', 'sessions')

        def run(*args):
            r = subprocess.run([script, *args], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout, r.stderr

        def written(name, text):
            path = os.path.join(tmp, name)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            return path

        def rows():
            """What the ledger holds of runs since the last call."""
            found = [(row['step'], row['subject'], row['reason'])
                     for row in ids.read_rows(ledger, ('run',))]
            new, rows.seen = found[rows.seen:], len(found)
            return new
        rows.seen = 0

        def start(brief, *more, role=senior):
            return run('start', tmp, brief, '--agent', role, '--parent', 'none', *more)

        prose = written('prose.md', 'Go on with the lane.\n')
        event = written('event.md', f'plan-review {url} {item}\n')
        refused = [start(prose, '--pull-request', item), start(prose, role=REVIEW_ROLE)]
        expect('steps a start whose brief names no step is refused, and leaves nothing',
               ([(code, out, 'does not say which step' in err) for code, out, err in refused],
                rows(), ids.read_rows(ledger), os.path.exists(states)),
               ([(1, '', True)] * 2, [], [], False))
        code, _out, err = start(written('bare.md', 'plan-review the lane\n'))
        expect('steps a senior whose start names no item is refused',
               (code, 'names no pull request or issue' in err, rows()), (1, True, []))
        bad = [start(prose, '--pull-request', item, *more)[::2] for more in (
            ('--step', 'repair'), ('--reason', 'ruling'), ('--step', 'work', '--reason', 'ruling'),
            ('--step', 'repair', '--reason', 'Two words'))]
        expect('steps the two options go together and take known words',
               ([(code, err.split('\n')[0].split(':')[1].split("'")[0].strip())
                 for code, err in bad], rows()),
               ([(1, '--step and --reason go together')] * 2
                + [(1, 'bad --step'), (1, 'bad --reason')], []))
        code, _out, _err = start(prose, '--pull-request', item, '--step', 'repair', '--reason',
                                 'ruling')
        expect('steps the two options name the step', (code, rows()),
               (0, [('repair', item, 'ruling')]))
        code, _out, _err = start(written('final.md', 'final https://github.com/o/r/pull/7\n'),
                                 role=REVIEW_ROLE)
        expect('steps a reviewer gets its pull request from the brief', (code, rows()),
               (0, [('code-review', item, 'final')]))

        def record(session):
            run('wait', session, '--timeout', '30')
            with open(os.path.join(states, session + '.json'), encoding='utf-8') as f:
                state = json.load(f)
            return [state.get(key) for key in ('step', 'subject', 'reason', 'runs')]

        code, out, _err = start(event, '--detach', '--pull-request', item)
        found = re.search(SESSION_FORM, out)
        begun = found.group(0) if found else 'none'
        expect('steps a detached start has them in its record and the ledger',
               (code, record(begun), rows()),
               (0, ['plan-answer', item, 'plan-review', 1],
                [('plan-answer', item, 'plan-review')]))
        code, _out, _err = run('continue', tmp, begun, prose, '--detach')
        expect('steps a continue has its own', (code, record(begun), rows()),
               (0, ['repair', item, 'continued', 2], [('repair', item, 'continued')]))

        stored = {'worktree': tmp, 'brief': prose, 'parent': 'none', 'agent': senior,
                  'pull_request': item, 'timeout': 30}
        fields = [start_fields(ids, queued_start({'args': dict(stored, **more)}), senior,
                               'Go on with the lane.', {'session': session})
                  for more in ({}, {'step': 'repair', 'reason': 'ruling'})]
        expect('steps a queued start keeps its own, and one queued without them is not lost',
               fields, [('pick-up', item, 'unstated'), ('repair', item, 'ruling')])

        with open(policy, 'w', encoding='utf-8') as f:
            f.write('[host]\nhelpers_per_slot = 0\nslots = 1\nper_owner = 1\ndisk_floor_gb = 0\n\n'
                    '[remediate]\nprune_command = ""\n')
        state_path = os.path.join(env['XDG_STATE_HOME'], 'agent_workflow', 'orchestrator.json')
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        with open(state_path, 'w', encoding='utf-8') as f:
            json.dump({'rows': [{'session': session, 'owner': 'none', 'lane': 'other',
                                 'started': '2026-01-01T00:00:00Z',
                                 'heartbeat': '2026-01-01T00:00:00Z', 'pid': os.getpid()}],
                       'queue': [], 'last_prune': None}, f)
        code, out, _err = start(prose, '--pull-request', item, '--step', 'repair', '--reason',
                                'ruling')
        with open(state_path, encoding='utf-8') as f:
            queued = json.load(f)['queue'][0]['args']
        expect('steps a queued start keeps its two options',
               (code, out, queued.get('step'), queued.get('reason'), rows()),
               (0, 'orchestrator: queued 1 (slots full 1/1)\n', 'repair', 'ruling', []))


def selftest_reasoning(expect):
    """The reasoning lines of `status` (#737): the lines for each role and model, the shapes
    `reasoning_steps` skips, a window with no step, a store that cannot be read, and
    `status --line`, which does not read the store.
    Name: provisional, minted 2026-12-28 (UTC) by lane/737-reasoning-per-step."""
    moment = datetime.datetime(2026, 12, 28, 12, 0, 0, tzinfo=datetime.timezone.utc)
    moment_ms = int(moment.timestamp() * 1000)

    def said(agent, provider, model, reasoning, at_ms, kind='assistant'):
        data = {'agent': agent, 'model': {'providerID': provider, 'id': model}}
        if reasoning is not None:
            data['tokens'] = {'reasoning': reasoning}
        return (kind, json.dumps(data), moment_ms - at_ms)

    store_a = [
        said('senior-engineer', 'gateway', 'a', 10, 1000),
        said('senior-engineer', 'gateway', 'a', 5, 86400000),
        said('senior-engineer', 'openrouter', 'b/c', 7, 1000),
        said('junior-engineer', 'gateway', 'a', 0, 1000),
        said('junior-engineer', 'gateway', 'a', 1, 1000),
        said('junior-engineer', 'gateway', 'a', 0, 1000),
        said('junior-engineer', 'gateway', 'a', 900, 86400001),
        said('junior-engineer', 'gateway', 'a', None, 1000),
        said('junior-engineer', 'gateway', 'a', 700, 1000, 'user'),
        said('build', 'gateway', 'a', 800, 1000),
    ]
    saved_store = os.environ.get('OPENCODE_DB')
    orchestrator = load_orchestrator()
    real_credit = orchestrator.credit_state
    real_tokens = globals()['load_session_tokens']
    try:
        orchestrator.credit_state = lambda *a, **k: (None, 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'opencode.db')
            os.environ['OPENCODE_DB'] = path

            def build(rows):
                with contextlib.suppress(FileNotFoundError):
                    os.remove(path)
                with contextlib.closing(sqlite3.connect(path)) as db, db:
                    db.execute('create table session_message (id text primary key, session_id '
                               'text, type text, seq integer, time_created integer, '
                               'time_updated integer, data text)')
                    for number, (kind, data, made) in enumerate(rows):
                        db.execute('insert into session_message values '
                                   '(?, ?, ?, ?, ?, ?, ?)',
                                   (str(number), 'ses_reasoning', kind, number, made, made,
                                    data))

            def status():
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = run_status(None, now=lambda: moment)
                return code, out.getvalue().split('\n')

            def steps(store):
                return load_session_tokens().reasoning_steps(
                    store, moment_ms - REASONING_SECONDS * 1000)

            build(store_a)
            code, lines = status()
            unfinished = next(line for line in lines if line.startswith('unfinished '))
            budget = next(line for line in lines if line.startswith('budget '))
            between = lines[lines.index(unfinished) + 1:lines.index(budget)]
            expect('reasoning status prints a line for each role and model',
                   (code, between),
                   (0, [
                       'reasoning junior-engineer model=gateway/a steps=3 tokens=1 '
                       'per_step=0.3',
                       'reasoning senior-engineer model=gateway/a steps=2 tokens=15 '
                       'per_step=7.5',
                       'reasoning senior-engineer model=openrouter/b/c steps=1 tokens=7 '
                       'per_step=7.0',
                   ]))
            expect('reasoning steps counts every agent of the store',
                   steps(path),
                   {('junior-engineer', 'gateway/a'): [3, 1],
                    ('senior-engineer', 'gateway/a'): [2, 15],
                    ('senior-engineer', 'openrouter/b/c'): [1, 7],
                    ('build', 'gateway/a'): [1, 800]})

            build([
                said('senior-engineer', 'gateway', 'a', True, 1000),
                said('senior-engineer', 'gateway', 'a', 1.5, 1000),
                said('senior-engineer', 'gateway', 'a', '3', 1000),
                said(5, 'gateway', 'a', 10, 1000),
                said('senior-engineer', 5, 'a', 10, 1000),
                said('senior-engineer', 'gateway', 5, 10, 1000),
            ])
            expect('reasoning steps skips a row of another shape', steps(path), {})

            build([('assistant', 'not json', moment_ms - 1000)])
            expect('reasoning steps is None on a row that is not JSON', steps(path), None)

            build([])
            code, lines = status()
            expect('reasoning status prints no line for an empty window',
                   (code, [line for line in lines if line.startswith('reasoning')]),
                   (0, []))

            with contextlib.suppress(FileNotFoundError):
                os.remove(path)
            code, lines = status()
            expect('reasoning status prints unread without a store',
                   (code, [line for line in lines if line.startswith('reasoning')],
                    os.path.exists(path)),
                   (0, ['reasoning unread'], False))

            class StandIn:
                def reasoning_steps(self, store, since):
                    raise AssertionError('reasoning_steps read the store')

            globals()['load_session_tokens'] = lambda: StandIn()
            try:
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    code = run_status(parse(['status', '--line'])[1], count=lambda: 0)
            finally:
                globals()['load_session_tokens'] = real_tokens
            expect('reasoning status --line does not read the store',
                   (code, [line for line in out.getvalue().split('\n')
                           if line.startswith('reasoning')]),
                   (0, []))
    finally:
        orchestrator.credit_state = real_credit
        globals()['load_session_tokens'] = real_tokens
        if saved_store is None:
            os.environ.pop('OPENCODE_DB', None)
        else:
            os.environ['OPENCODE_DB'] = saved_store


def readme_gateway(folder):
    """The README's section "A gateway of the host": its text and its fenced blocks, each as
    `(language, body)` without the indentation of a list item, with the placeholders filled with
    made-up values for the files in `folder`.

    Name: provisional, minted 2026-12-24 (UTC)."""
    with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
        text = f.read()
    section = text.split('\n## A gateway of the host\n', 1)[-1].split('\n## ', 1)[0]
    values = {'address of the gateway': 'http://gw.invalid:4000',
              'absolute path of the key file': os.path.join(folder, 'key'),
              'absolute path of the folder': folder}
    blocks = []
    for found in re.finditer(r'^( *)```(\w*)\n(.*?)^\1```$', section, re.M | re.S):
        indent, language, body = found.groups()
        body = ''.join(line.removeprefix(indent) for line in body.splitlines(True))
        for name, value in values.items():
            body = body.replace(f'<{name}>', value)
        body = re.sub(r'<the snapshot [^>]*>', '1214', body.replace('<folder>', folder))
        blocks.append((language, body))
    return section, blocks


def selftest_routes_command(expect):
    """`routes` over the README's two files of a gateway and over changes to them. The README's
    drop-in and prose are not covered. Nothing is started, and no model is called.

    Name: provisional, minted 2026-12-24 (UTC)."""
    script = os.path.abspath(__file__)
    moved, other = 'gateway/deepseek-v4.1-flash', 'gateway/other'
    shipped, trailers = resolve_models(env={})
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        folder = os.path.join(tmp, 'gateway')
        os.mkdir(folder)
        route, settings, environment, key = (os.path.join(folder, name) for name in (
            'opencode.json', 'repo-owner.toml', 'environment', 'key'))
        section, blocks = readme_gateway(folder)

        def block(label, language, holds):
            found = [body for given, body in blocks if given == language and holds(body)]
            expect(f'routes command: the README has one {label}', len(found), 1)
            body = found[0] if found else ''
            expect(f'routes command: no placeholder is left in the {label}', '<' in body, False)
            return body

        commands = [
            block('command of step 1', 'sh', lambda body: f'. {folder}/environment' in body),
            block('command of step 2', 'sh', lambda body: 'opencode.json.step2' in body)]
        document = block('json block', 'json', lambda body: '"providers"' in body)
        toml = block('toml block', 'toml', lambda body: True)
        lines = block('environment block', '', lambda body: body.startswith('OPENCODE_CONFIG='))
        expect('routes command: each line of the environment block is one that systemd reads',
               [line for line in lines.splitlines()
                if not re.fullmatch(r"[A-Z_]+=/[^\s\"'$~\\]*", line)], [])
        added = [re.findall(pattern, section) for pattern in
                 (r'`("repo-owner": \{[^`]*\})`', r'`(repo-owner = "[^`]*")`')]
        expect('routes command: the README names the two lines of step 2',
               [len(found) for found in added], [1, 1])

        def write(path, text):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)

        try:
            good = json.loads(document)
            both = json.loads(document)
            both['agents'].update(json.loads('{' + added[0][0] + '}'))
            second = toml.replace('[models.routes]\n', f'[models.routes]\n{added[1][0]}\n')
        except (ValueError, KeyError, IndexError):
            expect('routes command: the README\'s blocks and lines can be read', False, True)
            return
        write(environment, lines)
        write(route + '.step2', json.dumps(both))
        write(settings + '.step2', second)
        fails = os.path.join(tmp, 'opencode')
        write(fails, '#!/bin/sh\nexit 97\n')
        os.chmod(fails, 0o755)
        env = {name: value for name, value in os.environ.items()
               if not name.startswith('FAKE_OPENCODE_') and not name.startswith('GIT_')
               and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')}
        env.update(OPENCODE_BIN=fails, GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                   AGENT_WORKFLOW_ORCHESTRATOR=os.path.join(tmp, 'policy.toml'),
                   AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                   INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-installation-tokens.toml'),
                   **{f'XDG_{kind}_HOME': os.path.join(tmp, kind.lower())
                      for kind in ('CACHE', 'STATE', 'CONFIG', 'DATA')})
        files = {'OPENCODE_CONFIG': route, 'REPO_OWNER_CONFIG': settings}
        secret = 'sk-made-up-key-text'

        def contents():
            found = {}
            for where, _folders, names in os.walk(tmp):
                for name in names:
                    path = os.path.join(where, name)
                    # a named pipe is left unread, since the read would wait on it
                    if os.path.isfile(path):
                        with open(path, 'rb') as f:
                            found[path] = f.read()
            return found

        def run(label, command, cwd, extra):
            before = contents()
            try:
                r = subprocess.run(command, env=dict(env, **extra), cwd=cwd, text=True,
                                   stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
                got = r.returncode, r.stdout, r.stderr
            except subprocess.TimeoutExpired:
                got = 'timeout', '', ''
            expect(f'routes command: {label} prints no secret and writes nothing',
                   ([one for one in ('gw.invalid', secret, key, tmp)
                     if one in got[1] + got[2]], contents() == before), ([], True))
            return got

        def routes(label, extra, *args, cwd=ROOT):
            return run(label, [script, 'routes', *args], cwd, extra)

        def put(doc=None, text=None):
            """The step 1 files, with `doc` or `text` in the place of one, and a good key."""
            write(route, json.dumps(good if doc is None else doc))
            write(settings, toml if text is None else text)
            if os.path.isdir(key):
                os.rmdir(key)
            elif os.path.lexists(key):
                os.remove(key)
            write(key, secret)

        def output(hosts, state, session='- shipped'):
            """The whole stdout of a whole pair that moves `hosts`, with `session` for the model
            and origin of the orchestrator."""
            made = []
            for role in ROLES:
                model = moved if role in hosts else shipped[role]
                signed = ('Co-Authored-By: DeepSeek V4.1 Flash 1214 <noreply@deepseek.com>'
                          if role in hosts else trailer(model, trailers))
                made.append(f'{role} {model} {"host" if role in hosts else "shipped"} {signed}')
            made += [f'orchestrator {session} -',
                     f'REPO_OWNER_CONFIG {state}', f'OPENCODE_CONFIG {state}',
                     'opencode_junior: the routes are whole']
            return '\n'.join(made) + '\n'

        put()
        none = (0, output((), 'unset'), '')
        first = (0, output((AGENT,), 'set'), '')
        second = (0, output((AGENT, 'repo-owner'), 'set'), '')
        expect('routes command: no variable', routes('no variable', {}), none)
        expect('routes command: the step 1 files', routes('step 1', files), first)
        expect('routes command: the step 2 files',
               routes('step 2', {name: path + '.step2' for name, path in files.items()}), second)
        put(doc=dict(good, agents=dict(good['agents'], orchestrator={'model': moved})))
        expect('routes command: the step 1 files with the orchestrator',
               routes('orchestrator', files),
               (0, output((AGENT,), 'set', f'{moved} host'), ''))
        every = dict(both, agents={role: {'model': moved} for role in ROLES})
        every_toml = toml.replace(f'{AGENT} = "{moved}"\n',
                                  ''.join(f'{role} = "{moved}"\n' for role in ROLES))
        put(doc=every, text=every_toml)
        expect('routes command: every role', routes('every role', files),
               (0, output(tuple(ROLES), 'set'), ''))
        put()
        for step, command, want in ((1, commands[0], first), (2, commands[1], second)):
            label = f'the README\'s command of step {step}'
            expect(f'routes command: {label}', run(label, ['sh', '-c', command], ROOT, {}), want)
        expect('routes command: inside a lane session',
               routes('lane session', dict(files, OPENCODE_JUNIOR_LAUNCHED='1')), first)
        for label, word, first_line in (
                ('an argument', 'now', 'opencode_junior: routes takes no arguments'),
                ('an option', '--line', 'opencode_junior: bad option --line')):
            code, out, err = routes(label, files, word)
            expect(f'routes command: {label}',
                   (code, out, err.split('\n')[0], USAGE in err), (1, '', first_line, True))
        expect('routes command: both variables misspelt',
               routes('misspelt', {name + 'S': path for name, path in files.items()}), none)

        def problems(label, want, extra=None, **how):
            code, out, err = routes(label, files if extra is None else extra, **how)
            expect(f'routes command: {label}',
                   (code, err.splitlines(), 'the routes are whole' in out),
                   (1, [f'opencode_junior: {line}' for line in want], False))

        unused = ('REPO_OWNER_CONFIG: the file cannot be used; script/opencode_junior status, run '
                  'with the same variables, says why')
        keyless = ('the key file that settings.apiKey names is not a regular file with content '
                   'that this user can read')

        def differs(role, model, entry):
            return f'{role}: runs on {model}, but the route file names {entry} for it'

        def undefined(role, model):
            return f'{role}: no opencode file defines the model {model}'

        put(doc=dict(every, agents={role: entry for role, entry in every['agents'].items()
                                    if role != 'shepherd'}), text=every_toml)
        problems('every role, one line left out of the route file',
                 [differs('shepherd', moved, 'no model')])
        put(text=re.sub(r'(?m)^snapshot = .*\n', '', toml))
        problems('1, a trailer with no snapshot',
                 [f"the model '{moved}' names no snapshot, so its trailer cannot say which build "
                  "ran; put the snapshot in its TRAILERS row in script/opencode_junior (or run a "
                  "model whose id names one)"])
        put(text=toml + '\n[models.routes\n')
        problems('2, a table left open', [unused])
        put(text='a = ' + '[' * 100000)
        problems('2, a file nested very deeply', [unused])
        put(doc=dict(good, extra=1))
        problems('2, a key that the route file may not have',
                 ['OPENCODE_CONFIG: extra is not allowed'])
        put(text=toml.replace(moved, other))
        problems('3, a model that no file defines',
                 [undefined(AGENT, other), differs(AGENT, other, moved)])
        put(doc=dict(good, agents={}))
        problems('4, no entry', [differs(AGENT, moved, 'no model')])
        doc = json.loads(document)
        doc['providers']['gateway']['models']['other'] = (
            doc['providers']['gateway']['models'][moved.split('/')[1]])
        doc['agents'][AGENT]['model'] = other
        put(doc=doc)
        problems('4, another model', [differs(AGENT, moved, other)])
        put(doc=both)
        problems('4, an entry of a role that did not move',
                 [differs('repo-owner', shipped['repo-owner'], moved)])
        for label, make in (('no key file', None), ('a directory', os.mkdir),
                            ('an empty file', lambda path: write(path, '')),
                            ('a named pipe', os.mkfifo)):
            put()
            os.remove(key)
            if make:
                make(key)
            problems(f'5, {label}', [keyless])
        put(text=toml + '\n[triage]\nbudget = 11\n')
        problems('6, one section', [
            'REPO_OWNER_CONFIG holds [triage], and it should hold [models] alone'])
        with open(REPO_CONFIG_PATH, encoding='utf-8') as f:
            tables = re.split(r'(?m)^(?=\[)', f.read())[1:]
        copied = ''.join(table for table in tables if not table.startswith('[models'))
        loader = load_repo_config()
        put(text=toml + '\n' + copied)
        problems('6, a copy of the shipped sections', [
            f'REPO_OWNER_CONFIG holds [{name}], and it should hold [models] alone'
            for name in loader.SECTIONS if name in loader.tomllib.loads(copied)])
        put()
        problems('7, a relative path', ['REPO_OWNER_CONFIG: the path is not absolute'],
                 dict(files, REPO_OWNER_CONFIG=os.path.basename(settings)), cwd=folder)

        put(text=toml.replace(f'{AGENT} = "{moved}"', f'{AGENT} = "gateway/a\\nAFTER"'))
        code, out, err = routes('a newline in a model', files)
        expect('routes command: a newline in a model breaks no line',
               (code, [line for line in (out + err).splitlines() if line.startswith('AFTER')]),
               (1, []))
        put()
        problems('only REPO_OWNER_CONFIG set',
                 [undefined(AGENT, moved), differs(AGENT, moved, 'no model')],
                 {'REPO_OWNER_CONFIG': settings})
        problems('only OPENCODE_CONFIG set', [differs(AGENT, shipped[AGENT], moved)],
                 {'OPENCODE_CONFIG': route})


def selftest_route_file(expect):
    """The host's route file may set routes and nothing else (#583): the closed form, the copy a
    run reads, and the commands that refuse any other file. No model, no network."""
    script, q = os.path.abspath(__file__), shlex.quote
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'OPENCODE_CONFIG')
    previous = {name: os.environ.get(name) for name in names}
    real = {name: globals()[name] for name in ('run_child', 'run_agent')}
    watched = []
    drop = object()
    gateway = ('providers', 'gateway')
    model = (*gateway, 'models', 'm')
    role = ('agents', 'junior-engineer')
    address = 'http://gw.invalid:4000/v1'
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            route, bad, tree, other, seen, brief, policy = (os.path.join(tmp, name) for name in (
                'route.json', 'bad.json', 'tree', 'other', 'seen', 'brief.md', 'policy.toml'))
            key = '{file:' + os.path.join(tmp, 'secret-key') + '}'
            secrets_of = ('gw.invalid', 'secret-key', 'sk-plain', tmp)

            def write(path, content):
                with open(path, 'wb') as f:
                    f.write(content if isinstance(content, bytes) else content.encode('utf-8'))

            def read(path):
                try:
                    with open(path, 'rb') as f:
                        return f.read().decode('utf-8')
                except FileNotFoundError:
                    return ''

            def good():
                return {'providers': {'gateway': {
                    'name': 'The gateway (1)', 'package': ROUTE_FILE_PACKAGE,
                    'settings': {'baseURL': address, 'apiKey': key},
                    'compatibility': {'reasoningField': 'reasoning',
                                      'maxTokensField': 'max_tokens'},
                    'models': {'m': {'name': 'M', 'limit': {'context': 100, 'output': 10},
                                     'capabilities': {'tools': True, 'input': ['text'],
                                                      'output': ['text']}}}}},
                        'agents': {name: {'model': 'gateway/m'}
                                   for name in (AGENT, 'repo-owner')}}

            def put(path, value):
                """A change of `good()`: the value at `path`, or no key there for `drop`."""
                def change(doc):
                    for step in path[:-1]:
                        doc = doc[step]
                    if value is drop:
                        del doc[path[-1]]
                    else:
                        doc[path[-1]] = value
                return change

            def raw(path, text):
                """A change that writes `text` as it stands for the value at `path`."""
                def change(doc):
                    put(path, 'MARK')(doc)
                    return json.dumps(doc).replace('"MARK"', text)
                return change

            def checked(path):
                try:
                    return '', check_route_file({'OPENCODE_CONFIG': path})
                except Failure as err:
                    return str(err), None
                except Exception as err:
                    return f'raised {type(err).__name__}', None

            def changed(change):
                doc = good()
                made = change(doc)
                write(route, json.dumps(doc) if made is None else made)
                return checked(route)

            def refusal(label, message, words):
                expect(f'route file refuses {label}',
                       (words if words in message else message,
                        any(one in message for one in secrets_of)), (words, False))

            expect('route file the form is as specified',
                   (ROUTE_FILE_PROVIDER, ROUTE_FILE_PACKAGE, ROUTE_FILE_REASONING,
                    ROUTE_FILE_MAX_TOKENS, ROUTE_FILE_MEDIA, ROUTE_FILE_LIMIT),
                   ('gateway',
                    '@opencode/ai/providers/openai-compatible',
                    ('reasoning', 'reasoning_content', 'reasoning_text'),
                    ('max_tokens', 'max_completion_tokens'),
                    ('text', 'image', 'audio', 'video', 'pdf'), 9007199254740991))
            expect('route file the roles are those that a run may have', tuple(ROLES),
                   ('junior-engineer', 'research-gatherer', 'senior-engineer', 'lane', 'shepherd',
                    'technical-writer', 'pull-request-reviewer', 'organization-steward',
                    'repo-owner', 'issue-triager'))

            refused = []

            def refuse(label, path, value, words):
                refused.append((label, put(path, value), words))

            with open(os.path.join(CONFIG_DIR, 'opencode.json'), encoding='utf-8') as f:
                tracked = json.load(f)
            front = {'color'}
            for name in os.listdir(os.path.join(CONFIG_DIR, 'agents')):
                head = read(os.path.join(CONFIG_DIR, 'agents', name)).split('\n---\n')[0]
                front.update(re.findall(r'(?m)^([A-Za-z_][A-Za-z0-9_-]*):', head))
            for word in sorted(front - {'model'}):
                refuse(f'{word} in a role', (*role, word), 1, f'junior-engineer.{word} is not all')
            for word in sorted(set(tracked) - {'providers'}):
                refuse(f'{word} at the top', (word,), {}, f': {word} is not allowed')
            refuse('the role no-such-role', ('agents', 'no-such-role'), {'model': 'gateway/m'},
                   'agents.no-such-role is not allowed')
            for word in ('permissions', 'mode', 'prompt'):
                refuse(f'{word} for the orchestrator', ('agents', 'orchestrator'),
                       {'model': 'gateway/m', word: 1},
                       f'agents.orchestrator.{word} is not allowed')
            refuse('a tracked route for the orchestrator', ('agents', 'orchestrator'),
                   {'model': FLASH}, 'agents.orchestrator.model is not gateway/<a')
            for name in ROLES:
                for word in ('permissions', 'mode'):
                    refuse(f'{word} for {name}', ('agents', name), {word: 1},
                           f'agents.{name}.{word} is not allowed')
            for word in tracked['providers']:
                refuse(f'{word} beside gateway', ('providers', word), {}, f'providers.{word} is no')
                refuse(f'{word} for gateway', ('providers',), {word: good()['providers'][
                    'gateway']}, f'providers.{word} is not allowed')
            for at in (gateway, (*gateway, 'settings'), (*gateway, 'compatibility'), model,
                       (*model, 'capabilities'), (*model, 'limit'), ('providers',), ('agents',)):
                refuse(f'one more key at {at[-1]}', (*at, 'extra'), 1,
                       f'{".".join(at)}.extra is not allowed')
            refuse('a long key', ('k\n' * 60,), 1, ': ' + 'k\\n' * 20 + ' is not allowed')
            for at in ((*gateway, 'package'), (*gateway, 'settings'), (*gateway, 'models'),
                       (*gateway, 'settings', 'baseURL'), (*gateway, 'settings', 'apiKey'),
                       (*role, 'model')):
                refuse(f'no {at[-1]}', at, drop, f'{".".join(at)} is required')
            for at, values in (
                    (('providers',), [[]]), (('agents',), [[]]), (gateway, ['x']), (role, ['x']),
                    ((*gateway, 'settings'), [[]]), ((*gateway, 'compatibility'), [[]]),
                    ((*gateway, 'models'), [[], {}]), (model, [1]), ((*model, 'limit'), [[]]),
                    ((*model, 'capabilities'), [[]]), ((*model, 'capabilities', 'tools'), ['y', 1]),
                    ((*model, 'capabilities', 'input'), ['text', [1]]),
                    ((*model, 'capabilities', 'output'), [{}]),
                    ((*model, 'limit', 'context'), ['1', True, 0, 2 ** 53]),
                    ((*model, 'limit', 'output'), [True]),
                    ((*gateway, 'name'), [1]), ((*model, 'name'), [1]), ((*role, 'model'), [1]),
                    ((*gateway, 'package'), [1, ROUTE_FILE_PACKAGE + 'x', '@ai-sdk/openai']),
                    ((*gateway, 'compatibility', 'reasoningField'), [1, 'thought']),
                    ((*gateway, 'compatibility', 'maxTokensField'), [1, 'maxTokens']),
                    ((*gateway, 'settings', 'baseURL'), [
                        1, 'http://u:p@gw.invalid/v1', address + '?a=1', 'ftp://gw.invalid',
                        'http:///v1']),
                    ((*gateway, 'settings', 'apiKey'), [
                        1, 'sk-plain', '{env:X}', '{file:secret-key}', key + 'x'])):
                for value in values:
                    refuse(f'{at[-1]} {value!r}', at, value, at[-1])
            for mark in ('$', '{', '}', '\\', '\n'):
                refuse(f'{mark!r} in baseURL', (*gateway, 'settings', 'baseURL'), address + mark,
                       'baseURL is not')
                refuse(f'{mark!r} in name', (*gateway, 'name'), 'n' + mark, 'name is not a name')
                refuse(f'{mark!r} in input', (*model, 'capabilities', 'input'), ['text' + mark],
                       'input is not one of')
                if mark != '$':
                    refuse(f'{mark!r} in apiKey', (*gateway, 'settings', 'apiKey'),
                           '{file:/secret-key' + mark + '}', 'apiKey is not')
            refuse('a name of 61', (*model, 'name'), 'n' * 61, 'name is not a name')
            for word in ('M', 'm$', 'm{', 'm/a', '.m'):
                refused.append((f'the model key {word}', lambda doc, word=word: (
                    put((*gateway, 'models'), {word: {}})(doc),
                    put(('agents',), {name: {'model': f'gateway/{word}'}
                                      for name in ROLES})(doc)) and None,
                    'is not a model key'))
            for text in ('1e6', '1e400'):
                refused.append((f'a limit of {text}', raw((*model, 'limit', 'context'), text),
                                'context is not an integer'))
            refused.append(('half a surrogate pair', raw(
                (*gateway, 'settings', 'apiKey'), '"{file:/secret-key\\ud800}"'), 'apiKey is not'))
            for at in ((*gateway, 'name'), (*gateway, 'settings', 'baseURL'),
                       (*model, 'capabilities', 'input')):
                for text in ('{file:/secret-key}', '{env:X}', '\\u007bfile:/secret-key}',
                             '\\u007benv:X}'):
                    value = f'["{text}"]' if at[-1] == 'input' else f'"{text}"'
                    refused.append((f'{text} in {at[-1]}', raw(at, value), f'{at[-1]} is not'))
            for label, value in (('the same model', 'gateway/nope'), ('a tracked route', FLASH)):
                refuse(f'{label} in a role', (*role, 'model'), value, 'model is not gateway/<a')
            unread = 'cannot be read as UTF-8 strict JSON'
            for label, text in (
                    ('a key twice at the top', '{"agents": {}, "agents": {}}'),
                    ('a key twice in a role', json.dumps(good()).replace(
                        '"model": "gateway/m"', '"model": "gateway/m", "model": "gateway/m"', 1)),
                    ('NaN', '{"providers": NaN}'), ('Infinity', '{"providers": Infinity}'),
                    ('malformed JSON', '{'), ('a comment', '// c\n{}'), ('no UTF-8', b'\xff{}'),
                    ('an empty file', ''), ('200000 brackets', '[' * 200000),
                    ('5000 digits', '{"providers": ' + '1' * 5000 + '}')):
                refused.append((label, lambda doc, text=text: text, unread))
            refused.append(('a list', lambda doc: '[]', 'the file is not an object'))
            for label, change, words in refused:
                refusal(label, changed(change)[0], words)

            accepted = [('the good file', lambda doc: None), ('{}', lambda doc: '{}'),
                        ('no agents', put(('agents',), drop)),
                        ('one role', put(('agents', 'repo-owner'), drop))]
            for at, values in (
                    ((*gateway, 'settings', 'baseURL'), ['https://[::1]:8/v1']),
                    ((*gateway, 'settings', 'apiKey'), ['{file:/a$b}']),
                    ((*model, 'limit', 'context'), [2 ** 53 - 1]),
                    ((*gateway, 'compatibility', 'reasoningField'), ROUTE_FILE_REASONING),
                    ((*gateway, 'compatibility', 'maxTokensField'), ROUTE_FILE_MAX_TOKENS),
                    ((*model, 'capabilities', 'input'), [list(ROUTE_FILE_MEDIA)])):
                accepted.extend((f'{at[-1]} {value}', put(at, value)) for value in values)
            accepted.extend((f'the role {name} alone',
                             put(('agents',), {name: {'model': 'gateway/m'}}))
                            for name in (*ROLES, 'orchestrator'))
            for label, change in accepted:
                expect(f'route file accepts {label}', changed(change)[0], '')

            write(route, json.dumps(good()))
            os.mkdir(tree)
            os.mkdir(other)
            os.mkfifo(os.path.join(tmp, 'pipe'))
            closed = os.path.join(tmp, 'closed')
            write(closed, '{}')
            os.chmod(closed, 0)
            files = [('a named pipe', os.path.join(tmp, 'pipe'), 'not a regular file'),
                     ('an absent file', os.path.join(tmp, 'none'), 'not a regular file'),
                     ('a folder', tree, 'not a regular file'),
                     ('a relative path', 'route.json', 'the path is not absolute')]
            if os.geteuid() != 0:
                files.append(('no read permission', closed, unread))
            here = os.getcwd()
            os.chdir(tmp)
            try:
                for label, path, words in files:
                    refusal(label, checked(path)[0], words)
            finally:
                os.chdir(here)

            os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, 'cache')
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(tmp, 'agents.jsonl')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            calls = []

            def fake(command, worktree, env, timeout, stdin=None, seat=None, paths=None,
                     collected=None, watch=None, silent=None, resets_timeout=False):
                log, err = paths or log_paths()
                write(log, '')
                write(err, '')
                named = env.get('OPENCODE_CONFIG')
                calls.append((command, named and read(named), paths is None))
                return 0, None, log, err

            globals()['run_child'] = fake

            def junior(value):
                if value is None:
                    os.environ.pop('OPENCODE_CONFIG', None)
                else:
                    os.environ['OPENCODE_CONFIG'] = value
                calls.clear()
                try:
                    run_junior(STAND_IN, tree, ['x'], 5)
                except Failure as err:
                    return str(err), calls
                return '', calls

            words = [STAND_IN, 'run', '--standalone', '--agent', AGENT, '--format', 'json', 'x']
            expect('route file unset and empty leave the run as it was',
                   [(junior(value)[0], list(calls)) for value in (None, '')],
                   [('', [(words, None, True)])] * 2)
            write(route, '{}')
            expect('route file {} is copied too', junior(route)[1], [(words, '{}', False)])
            changed(raw((*gateway, 'settings', 'apiKey'), '"\\u007bfile:/a}"'))
            expect('route file copy has the plain brace',
                   '"apiKey": "{file:/a}"' in (junior(route)[1][0][1] or ''), True)
            write(bad, '{"extra": 1}')
            expect('route file run_junior refuses a bad file', junior(bad),
                   ('OPENCODE_CONFIG: extra is not allowed', []))
            globals()['run_child'] = real['run_child']

            paths = (os.path.join(tmp, 'mine.log'), os.path.join(tmp, 'mine.err'))
            made = run_child(['sh', '-c', 'echo out; echo err >&2'], tree, dict(os.environ), 30,
                             paths=paths)
            expect('route file run_child uses the paths it is given',
                   (made[2:], [read(path) for path in paths]), (paths, ['out\n', 'err\n']))

            def set_policy(slots):
                write(policy, f'[host]\nhelpers_per_slot = 0\nslots = {slots}\nper_owner = 9\ndisk_floor_gb = 0\n'
                              'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')

            set_policy(9)
            bindir = os.path.join(tmp, 'bin')
            os.mkdir(bindir)
            write(os.path.join(bindir, 'gh'),
                  '#!/bin/sh\n'
                  'if [ "$1" = api ]; then\n'
                  '  case "$2" in\n'
                  '    repos/*/issues/*) ;;\n'
                  '    repos/*/*) printf \'%s\\n\' \'{"private": false}\'; exit 0;;\n'
                  '  esac\n'
                  'fi\n'
                  'exit 1\n')
            os.chmod(os.path.join(bindir, 'gh'), 0o755)
            env = {name: value for name, value in os.environ.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'OPENCODE_CONFIG')}
            env.update(OPENCODE_BIN=STAND_IN, FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='done',
                       FAKE_OPENCODE_RUN_DONE=brief, PATH=bindir + os.pathsep + env['PATH'],
                       GIT_CEILING_DIRECTORIES=os.path.dirname(tmp))
            write(brief, 'plan-review of o/r#9: carry it out')
            for command in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, 'remote', 'add', 'origin', 'https://github.com/o/r.git'],
                            ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                             'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *command], env=env, check=True, capture_output=True)

            def run(*args, named=None, cwd=None, **extra):
                given = dict(env, **extra)
                if named is not None:
                    given['OPENCODE_CONFIG'] = named
                return subprocess.run([script, *args], env=given, cwd=cwd, text=True,
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=120)

            def result(r):
                return [line for line in r.stdout.split('\n')
                        if not line.startswith(('session ', 'log ', 'commands '))]

            start = ('start', tree, brief, '--parent', 'none')
            seated = good()
            seated['agents']['orchestrator'] = {'model': 'gateway/m'}
            write(route, json.dumps(seated))
            plain = session_config('token-pass')
            expect('route file session_config without a route is as before',
                   'agents' in json.loads(plain), False)
            expect('route file session_config with roles alone adds nothing',
                   session_config('token-pass', route=good()), plain)
            expect('route file session_config adds the model of the session alone',
                   json.loads(session_config('token-pass', route=seated)),
                   dict(json.loads(plain), agents={'orchestrator': {'model': 'gateway/m'}}))
            r = run('session-config', named=route)
            expect('route file session-config carries the model of the session',
                   (r.returncode, r.stdout),
                   (0, session_config('token-pass', route=seated) + '\n'))
            write(bad, '{"extra": 1}')
            r = run('session-config', named=bad)
            expect('route file session-config refuses a bad file',
                   (r.returncode, r.stdout, r.stderr.split('\n')[0]),
                   (1, '', 'opencode_junior: OPENCODE_CONFIG: extra is not allowed'))

            given = os.path.join(tmp, 'given')

            def copied(*args):
                """The exit of the run `args` under `route`, and the copy opencode was given."""
                if os.path.exists(given):
                    os.remove(given)
                r = run(*args, named=route,
                        FAKE_OPENCODE_RUN=f'cp "$OPENCODE_CONFIG" {q(given)}')
                return (r.returncode, json.loads(read(given) or 'null')), r

            want = (0, good())
            got, r = copied(*start)
            expect('route file a start leaves the orchestrator out of the copy', got, want)
            got, _ = copied('continue', tree, session_of_text(r.stdout) or 'none', brief)
            expect('route file a continue leaves the orchestrator out of the copy', got, want)
            alone = dict(seated, agents={'orchestrator': {'model': 'gateway/m'}})
            write(route, json.dumps(alone))
            expect('route file the copy of the orchestrator alone has no agents',
                   copied(*start)[0], (0, {'providers': good()['providers']}))
            r = run(*start, '--agent', 'orchestrator', named=route,
                    FAKE_OPENCODE_RUN=f'touch {q(seen)}')
            expect('route file start refuses the orchestrator as an agent',
                   (r.returncode, r.stderr.split('\n')[0], os.path.exists(seen)),
                   (1, "opencode_junior: no agent 'orchestrator'; ROLES names no such role",
                    False))

            write(route, json.dumps(good()))
            copies = [os.path.join(tmp, f'copy{i}') for i in range(2)]
            inside = (f'printf %s "$OPENCODE_CONFIG" > {q(seen)}; echo x > {q(route)}; '
                      f'cp "$OPENCODE_CONFIG" {q(copies[0])}; rm {q(route)}; '
                      f'cp "$OPENCODE_CONFIG" {q(copies[1])}')
            mask = os.umask(0o002)
            try:
                r = run(*start, named=route, FAKE_OPENCODE_RUN=inside)
            finally:
                os.umask(mask)
            log = next((line[4:] for line in r.stdout.split('\n') if line.startswith('log ')), '')
            copy = log.removesuffix('.jsonl') + '.route.json'
            expect('route file a start gives opencode the copy, mode 0600',
                   (r.returncode, read(seen), os.path.exists(copy)
                    and os.stat(copy).st_mode & 0o777), (0, copy, 0o600))
            expect('route file the copy stays when the host file changes and goes',
                   [read(path) for path in copies], [json.dumps(good())] * 2)
            expect('route file the result and cost are as without it', result(r),
                   result(run(*start)))

            write(route, json.dumps(good()))
            r = run(*start, named=route, cwd=other, XDG_CACHE_HOME='rel',
                    FAKE_OPENCODE_RUN=f'test -f "$OPENCODE_CONFIG" && printf %s '
                                      f'"$OPENCODE_CONFIG" > {q(seen)}.rel')
            expect('route file a relative cache folder gives an absolute copy',
                   (r.returncode, read(seen + '.rel').startswith(os.path.join(other, 'rel', ''))
                    and read(seen + '.rel').endswith('.route.json')), (0, True))

            write(bad, json.dumps({'agents': {AGENT: {'not found': 1}}}))
            message = 'OPENCODE_CONFIG: agents.junior-engineer.not found is not allowed'
            orchestrator = load_orchestrator()
            state_path = orchestrator.default_state_path()

            def kept():
                sessions = os.path.dirname(session_path('x', ''))
                return (read(state_path), read(env['AGENT_WORKFLOW_LEDGER']),
                        sorted(os.listdir(sessions)) if os.path.isdir(sessions) else [])

            def said(r):
                return (r.returncode, r.stderr.split('\n')[0], USAGE in r.stderr,
                        any(one in r.stdout + r.stderr for one in secrets_of))

            want = (1, f'opencode_junior: {message}', True, False)
            stranger = mint_session()
            for label, args in (
                    ('start', (*start, '--detach', '--pull-request', 'o/r#1')),
                    ('continue', ('continue', tree, stranger, brief)), ('drain', ('drain',)),
                    ('junior-start', ('junior-start', stranger)), ('status', ('status',))):
                before = kept()
                os.remove(seen) if os.path.exists(seen) else None
                r = run(*args, named=bad, FAKE_OPENCODE_RUN=f'touch {q(seen)}')
                expect(f'route file {label} refuses a bad file',
                       (said(r), kept() == before, os.path.exists(seen)), (want, True, False))

            junior_file, code = os.path.join(tmp, 'junior'), os.path.join(tmp, 'code')
            done, lines = os.path.join(tmp, 'done'), os.path.join(tmp, 'senior.sh')
            write(lines, f"ME=$({q(agent_id)} show $FAKE_OPENCODE_SESSION"
                         " | awk '$1==\"agent\"{print $2; exit}')\n"
                         f'J=$(OPENCODE_CONFIG={q(bad)} {q(script)} mint --parent $ME'
                         ' | awk \'$1=="session"{print $2}\')\n'
                         f'echo $J > {q(junior_file)}\n'
                         f'OPENCODE_CONFIG={q(bad)} {q(script)} hand-off {q(tree)} {q(brief)} '
                         f'--session $J --pull-request o/r#3\necho $? > {q(code)}\n'
                         f'touch {q(done)}\n')
            r = run(*start, '--agent', 'senior-engineer', '--detach', '--pull-request', 'o/r#3',
                    FAKE_OPENCODE_RUN=f'sh {q(lines)}', FAKE_OPENCODE_RUN_DONE=done)
            watched.append(session_of_text(r.stdout))
            run('wait', watched[-1], '--timeout', '60')
            junior_session = read(junior_file).strip()
            expect('route file hand-off takes no note of a bad file',
                   (read(code).strip(), [record['session'] for record in hand_offs()]),
                   ('0', [junior_session]))

            set_policy(1)
            state = orchestrator.load_state(state_path)
            state['rows'] = [{'session': 'ses_held', 'owner': 'alice', 'lane': 'a',
                              'pid': os.getpid(), 'started': utc_now(), 'heartbeat': utc_now()}]
            orchestrator.save_state(state_path, state)
            run(*start)
            exits = [run(*args, named=bad).returncode
                     for args in (('drain',), ('junior-start', junior_session))]
            expect('route file a queued start and a hand-off go on waiting',
                   (exits, len(orchestrator.load_state(state_path)['queue']),
                    [record['session'] for record in hand_offs()]),
                   ([1, 1], 1, [junior_session]))
            orchestrator.save_state(state_path, dict(state, rows=[], queue=[]))
            set_policy(9)
            r = run('withdraw', junior_session, named=bad)
            expect('route file withdraw takes no note of a bad file',
                   (r.returncode, r.stdout, hand_offs()),
                   (0, f'withdrawn {junior_session}\n', []))

            ids = load_agent_id()
            parent = ids.mint(ids.default_ledger(), None, 'opencode', handle=mint_session(),
                              model=FLASH, agent_type=AGENT)
            pid_file = os.path.join(tmp, 'pid')
            r = run('start', tree, brief, '--parent', parent, '--detach', '--pull-request',
                    'o/r#3', FAKE_OPENCODE_PID_FILE=pid_file, FAKE_OPENCODE_SAY='')
            del env['FAKE_OPENCODE_SAY']
            watched.append(session_of_text(r.stdout))
            run('stop', watched[-1], '--parent', parent, named=bad)
            r = run('start', tree, brief, '--parent', parent, '--detach', '--pull-request',
                    'o/r#3', FAKE_OPENCODE_PID_FILE=pid_file)
            running = session_of_text(r.stdout)
            watched.append(running)
            for _ in range(400):
                if read(pid_file):
                    break
                time.sleep(0.05)
            waiting = run('wait', running, '--timeout', '0', named=bad)
            r = run('stop', running, '--parent', parent, named=bad)
            expect('route file wait and stop of a running session go on',
                   (waiting.returncode, r.returncode, r.stdout), (2, 0, f'stopped {running}\n'))
            expect('route file check goes on', run('check', named=bad).returncode,
                   run('check').returncode)
            os.environ['OPENCODE_CONFIG'] = bad
            globals()['run_agent'] = lambda: 0
            expect('route file agent goes on', main([script, 'agent']), 0)
    finally:
        globals().update(real)
        for session in watched:
            state = read_state(session_path(session, '.json')) if session else None
            pid = state.get('launcher_pid') if state else None
            if isinstance(pid, int) and launcher_running(session):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGTERM)
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_stop(expect):
    """`stop` ends a run for the agent that started it and refuses everyone else (#276). The first
    runs are real detached launchers of the stand-in. No model, no network."""
    script = os.path.abspath(__file__)
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER')
    previous = {name: os.environ.get(name) for name in names}
    watched, grandchildren, launchers, held = [], [], [], []

    def end_all():
        """End what a failed case left: only the launchers and grandchildren of these cases."""
        for session in watched:
            state = read_state(session_path(session, '.json')) if session else None
            pid = state.get('launcher_pid') if state else None
            if isinstance(pid, int) and launcher_running(session):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGTERM)
                for _ in range(600):
                    if not launcher_running(session):
                        break
                    time.sleep(0.05)
                else:
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.kill(pid, signal.SIGKILL)
        for launcher in launchers:
            if launcher.poll() is None:
                launcher.terminate()
                try:
                    launcher.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    launcher.kill()
                    launcher.communicate()
        table = process_arguments()
        for pid in grandchildren:
            if pid in table and table[pid][1] == ['sleep', '300']:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGKILL)
        for handle in held:
            os.close(handle)

    try:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.environ['XDG_CACHE_HOME'] = tmp
                os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
                os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(tmp, 'agents.jsonl')
                policy = os.path.join(tmp, 'policy.toml')
                with open(policy, 'w', encoding='utf-8') as f:
                    f.write('[host]\nhelpers_per_slot = 0\nslots = 9\nper_owner = 9\ndisk_floor_gb = 0\n'
                            'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
                tree = os.path.join(tmp, 'tree')
                os.mkdir(tree)
                env = {key: value for key, value in os.environ.items()
                       if not key.startswith('FAKE_OPENCODE_') and not key.startswith('GIT_')
                       and key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')}
                env['OPENCODE_BIN'] = STAND_IN
                env['FAKE_OPENCODE_EXPORT'] = '1'
                env['FAKE_OPENCODE_EXPORT_DIRECTORY'] = tree
                bindir = os.path.join(tmp, 'bin')
                os.mkdir(bindir)
                with open(os.path.join(bindir, 'gh'), 'w') as f:
                    f.write('#!/bin/sh\nexit 1\n')
                os.chmod(os.path.join(bindir, 'gh'), 0o755)
                env['PATH'] = bindir + os.pathsep + env['PATH']
                brief = os.path.join(tmp, 'brief.md')
                with open(brief, 'w') as f:
                    f.write('plan-review of o/r#9: carry it out')
                ids = load_agent_id()
                orchestrator = load_orchestrator()

                def agent(parent, session=None, harness='opencode', model=FLASH, role=AGENT):
                    """`(session, agent id)` of a new ledger row."""
                    session = mint_session() if session is None else session
                    handle = session
                    if harness == 'claude-code':
                        handle = 'session-' + claude_session_id(session)
                    return session, ids.mint(ids.default_ledger(), parent, harness, handle=handle,
                                             model=model, agent_type=role)

                def run(*args, **extra):
                    return subprocess.run([script, *args], env=dict(env, **extra), text=True,
                                          stdin=subprocess.DEVNULL, capture_output=True,
                                          timeout=120)

                def said(r):
                    return r.returncode, r.stderr.split('\n')[0]

                def grandchild(name):
                    """The pid of the stand-in's grandchild, once written, else 0."""
                    for _ in range(400):
                        with contextlib.suppress(FileNotFoundError, ValueError):
                            with open(os.path.join(tmp, name)) as f:
                                grandchildren.append(int(f.read()))
                            return grandchildren[-1]
                        time.sleep(0.05)
                    return 0

                def detached(parent, name):
                    r = run('start', tree, brief, '--parent', parent, '--detach', '--pull-request',
                            'o/r#3', FAKE_OPENCODE_PID_FILE=os.path.join(tmp, name))
                    session = session_of_text(r.stdout)
                    watched.append(session)
                    return session, grandchild(name)

                def rows(session):
                    return [row for row in orchestrator.snapshot(orchestrator.default_state_path())
                            ['rows'] if row['session'] == session]

                def mark(session):
                    return read_state(session_path(session, STOP_MARK))

                _, grandparent = agent(None)
                _, parent = agent(grandparent)
                _, other = agent(None)

                session, child = detached(parent, 'first.pid')
                r = run('stop', session, '--parent', parent)
                state = read_state(session_path(session, '.json')) or {}
                expect('stop: the parent ends its run',
                       (r.returncode, r.stdout, state.get('status'), state.get('exit'),
                        child > 1 and gone(child), rows(session)),
                       (0, f'stopped {session}\n', 'ended', 'signal SIGTERM', True, []))

                brief_said = run('wait', session, '--timeout', '60').stdout
                line_said = run('wait', session, '--timeout', '60', '--line').stdout
                expect('stop: wait says who stopped it',
                       (f'exit signal SIGTERM, stopped by {parent}\n' in brief_said,
                        f' exit=signal SIGTERM stopped-by={parent} ' in line_said),
                       (True, True))

                going, _child = detached(parent, 'second.pid')
                refused = [said(run('stop', going, '--parent', who))
                           for who in (other, grandparent, 'none')]
                expect('stop: another agent is refused',
                       (refused, mark(going), launcher_running(going)),
                       ([(1, f'opencode_junior: session {going} was started by {parent}, '
                             f'not by {other}'),
                         (1, f'opencode_junior: session {going} was started by {parent}, '
                             f'not by {grandparent}'),
                         (1, 'opencode_junior: stop needs the agent that started the run; a person '
                             'ends a run that has no parent')], None, True))
                run('stop', going, '--parent', parent)

                minted = run('mint', '--parent', parent).stdout.split()[1]
                unknown = mint_session()

                def not_running(which):
                    return (1, f'opencode_junior: session {which} is not running; a start of it '
                               f'that waits still begins')

                expect('stop: a run that is not going is refused',
                       [said(run('stop', which, '--parent', parent))
                        for which in (session, minted, unknown)],
                       [not_running(session), not_running(minted),
                        (1, f'opencode_junior: no agent for session {unknown}')])

                def arguments(session, parent):
                    return parse(['stop', session, '--parent', parent])[1]

                def refusal(session, parent, **options):
                    try:
                        with contextlib.redirect_stdout(io.StringIO()):
                            run_stop(arguments(session, parent), **options)
                    except Failure as err:
                        return str(err)
                    return None

                _, stranger = agent(None)
                stranger_run = agent(stranger)[0]
                own_only = 'a launched session stops only a run that its own agent started'
                got, want = [], []
                seniors = []
                for harness in ('opencode', 'claude-code'):
                    model = FLASH if harness == 'opencode' else CLAUDE_OPUS
                    senior, senior_agent = agent(None, harness=harness, model=model,
                                                 role='senior-engineer')
                    own_run = agent(senior_agent)[0]
                    if harness == 'opencode':
                        words = ['opencode', 'run', '--standalone', '--agent', 'senior-engineer',
                                 '--format', 'json', '--session', senior]
                    else:
                        words = ['claude', '-p', '--agent', 'senior-engineer', '--session-id',
                                 claude_session_id(senior)]
                    seniors.append((words, senior_agent, own_run))
                # a session under a launcher whose arguments name no session
                seniors.append((['sh'], seniors[0][1], seniors[0][2]))
                launched = os.environ.get('OPENCODE_JUNIOR_LAUNCHED')
                os.environ['OPENCODE_JUNIOR_LAUNCHED'] = '1'
                try:
                    for words, senior_agent, own_run in seniors:
                        table = {900000001: (1, ['python3', 'script/opencode_junior', 'start']),
                                 900000002: (900000001, words),
                                 900000003: (900000002, ['sh'])}
                        options = {'table': table, 'pid': 900000003}
                        got.append((refusal(stranger_run, stranger, **options),
                                    refusal(own_run, senior_agent, **options)))
                        passes = (f'session {own_run} is not running; a start of it that '
                                  f'waits still begins')
                        want.append((own_only, passes if words != ['sh'] else own_only))
                finally:
                    if launched is None:
                        os.environ.pop('OPENCODE_JUNIOR_LAUNCHED', None)
                    else:
                        os.environ['OPENCODE_JUNIOR_LAUNCHED'] = launched
                expect('stop: a launched session stops only its own', got, want)

                real = load_beside('orchestrator_stop', ORCHESTRATOR_STOP_PATH)
                fake_pid = 900000004
                sent = []

                def stand_in(session, find):
                    def kill_process(target, signum):
                        sent.append((target, signum, mark(session)))

                    return types.SimpleNamespace(
                        launcher_pid=find, kill_process=kill_process, younger=real.younger,
                        ENDING_SECONDS=real.ENDING_SECONDS)

                def locked():
                    session = agent(parent)[0]
                    held.append(take_lock(session_path(session, '.lock')))
                    return session

                session = locked()
                stopping = stand_in(session, lambda *a: fake_pid)
                write_state(session_path(session, STOP_MARK),
                            {'by': parent, 'at': utc_now(), 'pid': fake_pid})
                first = refusal(session, parent, table={}, stopping=stopping, grace=0)
                before = list(sent)
                write_state(session_path(session, STOP_MARK),
                            {'by': parent, 'at': utc_now(), 'pid': fake_pid + 1})
                refusal(session, parent, table={}, stopping=stopping, grace=0)
                expect('stop: a second stop sends no second signal',
                       (first, before,
                        [(target, signum, (at or {}).get('pid'), (at or {}).get('by'))
                         for target, signum, at in sent]),
                       (f'session {session} still runs, pid {fake_pid}; it was told to end', [],
                        [(fake_pid, signal.SIGTERM, fake_pid, parent)]))

                session = locked()
                del sent[:]
                got = refusal(session, parent, table={},
                              stopping=stand_in(session, real.launcher_pid), grace=0)
                expect('stop: no process found', (got, sent, mark(session)),
                       (f'cannot tell which process runs session {session}; nothing signalled', [],
                        None))

                def refused_after(signalled):
                    """What `stop` says of a held session when `kill_process` is `signalled`."""
                    session = locked()
                    stopping = stand_in(session, lambda *a: fake_pid)

                    def kill_process(target, signum):
                        signalled()

                    stopping.kill_process = kill_process
                    return session, refusal(session, parent, table={}, stopping=stopping, grace=0)

                def denied():
                    raise PermissionError

                def vanished():
                    os.close(held.pop())
                    raise ProcessLookupError

                session, got = refused_after(denied)
                expect('stop: a signal that is not permitted is refused', (got, mark(session)),
                       (f'may not signal pid {fake_pid}', None))

                session, got = refused_after(vanished)
                expect('stop: a launcher that is gone at the signal has ended', got, None)

                session = locked()
                damaged = os.path.join(tmp, 'damaged.json')
                with open(damaged, 'w', encoding='utf-8') as f:
                    f.write('[]\n')
                del sent[:]
                got = refusal(session, parent, table={}, state_path=damaged,
                              stopping=stand_in(session, lambda *a: fake_pid), grace=0)
                expect('stop: a damaged orchestrator state is refused', (got, sent),
                       (f'{damaged}: the state is not an object', []))

                ledger = os.environ['AGENT_WORKFLOW_LEDGER']
                os.environ['AGENT_WORKFLOW_LEDGER'] = tmp
                try:
                    got = refusal(session, parent, table={},
                                  stopping=stand_in(session, lambda *a: fake_pid), grace=0)
                finally:
                    os.environ['AGENT_WORKFLOW_LEDGER'] = ledger
                expect('stop: a ledger that cannot be read is refused', (got, sent),
                       (f'cannot read the agent ledger {tmp}: Is a directory', []))

                session = locked()
                shared = os.path.join(tmp, 'shared.json')
                with open(shared, 'w', encoding='utf-8') as f:
                    json.dump({'rows': [{'session': session, 'pid': fake_pid},
                                        {'session': mint_session(), 'pid': fake_pid}]}, f)
                del sent[:]
                got = refusal(session, parent, table={}, state_path=shared,
                              stopping=stand_in(session, lambda *a: fake_pid), grace=0)
                expect('stop: a pid that another session holds is refused',
                       (got, sent, mark(session)),
                       (f'pid {fake_pid} runs another session; nothing signalled', [], None))

                session = mint_session()
                ended = {'session': session, 'launcher_pid': fake_pid, 'exit': 'signal SIGTERM'}
                unmarked = with_stop_mark(ended)
                write_state(session_path(session, STOP_MARK),
                            {'by': parent, 'at': utc_now(), 'pid': fake_pid})
                another = dict(ended, launcher_pid=fake_pid + 1)
                finished = dict(ended, exit=0)
                expect('stop: a mark of an earlier run is not shown',
                       (with_stop_mark(another), with_stop_mark(finished), unmarked),
                       (another, finished, ended))

                session = run('mint', '--parent', parent).stdout.split()[1]
                launcher = subprocess.Popen(
                    [script, 'start', tree, brief, '--session', session],
                    env=dict(env, FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'front.pid')),
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True)
                launchers.append(launcher)
                grandchild('front.pid')
                r = run('stop', session, '--parent', parent)
                out = launcher.communicate(timeout=60)[0]
                expect('stop: a foreground run',
                       (r.returncode, r.stdout, 'exit signal SIGTERM' in out.split('\n')),
                       (0, f'stopped {session}\n', True))

                def parsed(*words):
                    try:
                        parse(['stop', *words])
                    except Failure as err:
                        return str(err)
                    return None

                expect('stop: parse',
                       (parsed(session), parsed('bad', '--parent', parent),
                        parsed(session, '--parent', parent, '--detach')),
                       ('stop needs --parent', "bad session 'bad'", 'bad option --detach'))
            finally:
                end_all()
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


COUNT_STAND_IN = """\
import json, re, sys, time

args = sys.argv[1:]
with open(LOG, 'a', encoding='utf-8') as f:
    f.write(json.dumps(args) + '\\n')
fields = dict(arg.split('=', 1) for arg in args if '=' in arg)
query = fields.get('query', '')
label = [{'name': 'triaged'}]
closed = {'state': 'closed', 'state_reason': None, 'closed_at': '2026-12-01T00:00:00Z',
          'pull_request': None}
targets = {'11': dict(closed, pull_request={'merged_at': '2026-12-01T00:00:00Z'}),
           '12': dict(closed, state_reason='completed', closed_by='calef'),
           '13': dict(closed, state_reason='not_planned'),
           '14': dict(closed, pull_request={'merged_at': None}),
           '15': dict(closed, state_reason='completed', closed_by='stranger')}


def answer(value):
    print(json.dumps(value))
    sys.exit(0)


if args[:2] == ['search', 'issues']:
    print('\\n'.join(REPOSITORIES))
    sys.exit(0)
if args[:2] == ['api', '--paginate'] and args[2].startswith('orgs/'):
    if STALL:
        time.sleep(30)
    print('calef')
    sys.exit(0)
if args[:2] == ['api', 'graphql']:
    repository = fields.get('owner', '') + '/' + fields.get('name', '')
    if 'issues(first:' in query:
        nodes = [{'number': number, 'title': 't', 'createdAt': '2026-12-01T00:00:00Z',
                  'body': body, 'author': {'__typename': 'User', 'login': 'calef'},
                  'labels': {'nodes': label}, 'assignees': {'nodes': []},
                  'comments': {'nodes': []}}
                 for number, body in REPOSITORIES[repository].items()]
        answer([{'data': {'repository': {'issues': {'nodes': nodes}}}}])
    if 'closedByPullRequestsReferences' in query:
        def test_four(number):
            events = []
            if (repository, number) == ('o/a', '6'):
                events = [{'source': {
                    'number': 8, 'state': 'OPEN', 'headRefName': 'lane/x',
                    'body': '**Lane:** `lane/x` \\u00b7 **Owner:** `none`\\n\\nPart of #6',
                    'isCrossRepository': False,
                    'repository': {'nameWithOwner': 'o/a'}}}]
            return {'blockedBy': {'nodes': []},
                    'closedByPullRequestsReferences': {'nodes': []},
                    'timelineItems': {'nodes': events}}
        if 'number' in fields:
            answer({'data': {'repository': {'issue': test_four(fields['number'])}}})
        numbers = re.findall(r'i(\\d+):issue\\(number:\\1\\)\\{\\.\\.\\.refusals\\}', query)
        answer({'data': {'repository': {
            f'i{number}': test_four(number) for number in numbers}}})
if args[:2] == ['issue', 'list']:
    if args[7] == 'number,labels,assignees':
        answer([{'number': number, 'labels': label, 'assignees': []}
                for number in REPOSITORIES[args[3]]])
    answer([{'number': number, 'body': body, 'author': {'login': 'calef', 'is_bot': False},
             'labels': label, 'blockedBy': {'nodes': []}}
            for number, body in REPOSITORIES[args[3]].items()])
if args[:2] == ['pr', 'list']:
    answer([{'number': 9, 'body': '', 'author': {'login': 'stranger', 'is_bot': False},
             'labels': []}])
if args[:1] == ['api'] and args[1].startswith('repos/'):
    _, owner, name, _, number = args[1].split('/')
    if owner + '/' + name == 'o/x':
        answer(targets[number])
    answer({'number': int(number), 'author': 'calef', 'author_type': 'User',
            'labels': ['triaged'], 'pull_request': False})
sys.exit(1)
"""


def selftest_orchestrator(expect):
    """The orchestrator module and the launcher integration: policy lookup and defaults, state,
    admission and the queue, disk remediation, the credit read and reserve, status and drain, and
    the depth refusal. No network and no real opencode."""
    orchestrator = load_orchestrator()
    fleet_claim = load_beside('fleet_claim', FLEET_CLAIM_PATH)
    fleet_owner = load_beside('fleet_owner', FLEET_OWNER_PATH)
    real_loader = globals()['load_orchestrator']
    globals()['load_orchestrator'] = lambda: orchestrator
    names = ('XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR', 'OPENROUTER_API_KEY',
             'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')
    saved = {name: os.environ.get(name) for name in names}
    ids = load_agent_id()
    ledger = ids.default_ledger()

    def error_of(thunk):
        try:
            thunk()
        except orchestrator.Error as err:
            return str(err)
        return None

    def failure_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    def repo_failure_of(thunk):
        try:
            thunk()
        except load_repo_script('deps').Failure as err:
            return str(err)
        return None

    def pol(**fields):
        values = dict(orchestrator.DEFAULTS)
        values['disk_floor_gb'] = 0
        values.update(fields)
        values['source'] = 'test'
        return values

    def row(pid, session, owner='none', lane='lane', directory=None):
        value = {'session': session, 'owner': owner, 'lane': lane,
                 'started': '2026-01-01T00:00:00Z', 'heartbeat': '2026-01-01T00:00:00Z',
                 'pid': pid}
        if directory is not None:
            value['dir'] = directory
        return value

    review_node = json.dumps({'data': {'repository': {'pullRequest': {
        'state': 'OPEN', 'isDraft': True, 'isCrossRepository': False,
        'body': 'Security: no\n', 'lastEditedAt': None,
        'createdAt': '2026-01-01T00:00:00Z',
        'author': {'__typename': 'User', 'login': 'member'},
        'labels': {'totalCount': 0, 'nodes': []},
        'files': {'totalCount': 0, 'nodes': []},
        'closingIssuesReferences': {'totalCount': 0, 'nodes': []},
        'comments': {'nodes': []}, 'reviews': {'nodes': []},
        'headRefOid': '0' * 40, 'changedFiles': 0}}}})

    def called(thunk):
        recorded = []

        class Recorder:
            def __init__(self, command, **kwargs):
                recorded.append(command)
                self.pid = 0
                self.returncode = 0

            def wait(self, timeout=None):
                return 0

        real_popen = subprocess.Popen
        real_find = globals()['find_binary']
        real_export = globals()['export_session']
        real_kill = globals()['kill_tree']
        real_gh = globals()['gh_read']
        real_run = subprocess.run

        def gh(*words):
            if words[:2] == ('api', 'graphql') and 'number=9' in words:
                return review_node
            return real_gh(*words)

        def run(command, *rest, **kwargs):
            if command[:3] == ['gh', 'api', '--paginate']:
                return subprocess.CompletedProcess(command, 0, 'member\n', '')
            return real_run(command, *rest, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        result = {'code': None, 'refusal': None}
        subprocess.Popen = Recorder
        subprocess.run = run
        globals()['find_binary'] = lambda: 'opencode'
        globals()['export_session'] = lambda *a: None
        globals()['kill_tree'] = lambda *a, **k: None
        globals()['gh_read'] = gh
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    result['code'] = thunk()
                except Failure as exc:
                    result['refusal'] = str(exc)
        finally:
            subprocess.Popen = real_popen
            subprocess.run = real_run
            globals()['find_binary'] = real_find
            globals()['export_session'] = real_export
            globals()['kill_tree'] = real_kill
            globals()['gh_read'] = real_gh
        return result['code'], result['refusal'], recorded, out.getvalue(), err.getvalue()

    try:
        with tempfile.TemporaryDirectory() as work:
            def write_policy(name, slots=1024, per_owner=1024, floor=0, reserve=1.0, prune='',
                             cap='', skip=()):
                path = os.path.join(work, 'policy-' + name + '.toml')
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('[host]\nhelpers_per_slot = 0\nslots = %d\nper_owner = %d\ndisk_floor_gb = %s\n'
                            'reserve_usd = %r\n%s\n[remediate]\nprune_command = %s\n'
                            ''
                            % (slots, per_owner, floor, reserve, cap, json.dumps(prune)))
                    if skip:
                        f.write('\n[pass]\nseat_skip = %s\n' % json.dumps(list(skip)))
                return path

            def use(name, **fields):
                base = os.path.join(work, 'state-' + name)
                os.environ['XDG_STATE_HOME'] = base
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = write_policy(name, **fields)
                return os.path.join(base, 'agent_workflow', 'orchestrator.json')

            def request(session, **extra):
                values = {'worktree': '/w', 'brief': '/b', 'model': None, 'title': None,
                          'timeout': 5, 'session': session, 'detach': False,
                          'pull_request': None, 'parent': 'none', 'agent': None}
                values.update(extra)
                return values

            def admit_once(policy, path, session='ses_new', owner='none', lane='lane', **extra):
                return orchestrator.admit(policy, path, request(session), session, owner, lane,
                                          os.getpid(), **extra)

            def recorded_start(brief_text, **fields):
                with tempfile.TemporaryDirectory() as tree:
                    brief = os.path.join(tree, 'brief.md')
                    with open(brief, 'w', encoding='utf-8') as f:
                        f.write(brief_text)

                    class Args:
                        pass
                    args = Args()
                    args.worktree = tree
                    args.brief = brief
                    args.model = fields.get('model')
                    args.title = fields.get('title')
                    args.timeout = fields.get('timeout', 5)
                    args.session = fields.get('session')
                    args.detach = fields.get('detach', False)
                    args.pull_request = fields.get('pull_request')
                    args.repository = fields.get('repository')
                    args.parent = fields.get('parent', 'none')
                    args.agent = fields.get('agent')
                    args.chosen = fields.get('chosen', False)
                    return called(lambda: run_start(args))

            example = os.path.join(ROOT, 'orchestrator.example.toml')
            got = orchestrator.load_policy(env={'AGENT_WORKFLOW_ORCHESTRATOR': example},
                                           announce=False)
            expect('orchestrator example policy',
                   {key: got[key] for key in orchestrator.DEFAULTS},
                   {'slots': 24, 'per_owner': 2, 'disk_floor_gb': 20, 'reserve_usd': 1.0,
                    'prune_command': 'python3 helpers/prune_worktrees.py --remove && '
                                     'python3 helpers/prune_build_output.py --remove'})
            expect('orchestrator example leaves flash_host at token-pass', got['flash_host'],
                   'token-pass')
            expect('orchestrator example cap keys',
                   (got['unfinished_limit'], got['unfinished_exempt']), (24, ['o/r', 'o/r#7']))
            expect('orchestrator example leaves claude_seniors off', got['claude_seniors'], 0)
            expect('orchestrator example leaves claude_standard_until off',
                   got['claude_standard_until'], None)
            empty_config = os.path.join(work, 'empty-config')
            buffer = io.StringIO()
            with contextlib.redirect_stderr(buffer):
                got = orchestrator.load_policy(env={'XDG_CONFIG_HOME': empty_config})
            expect('orchestrator defaults source', got['source'], 'built-in-defaults')
            expect('orchestrator defaults values',
                   {key: got[key] for key in orchestrator.DEFAULTS},
                   dict(orchestrator.DEFAULTS))
            expect('cap 14 the cap keys default',
                   (got['unfinished_limit'], got['unfinished_exempt']), (24, []))
            expect('cap 14 claude_seniors defaults to 0', got['claude_seniors'], 0)
            expect('claude_standard_until defaults to None', got['claude_standard_until'], None)
            expect('flash_host defaults to token-pass', got['flash_host'], 'token-pass')
            expect('orchestrator defaults line', buffer.getvalue(),
                   'orchestrator: using built-in defaults (slots=4 per_owner=1 '
                   'disk_floor_gb=10 reserve_usd=1.0 prune_command="")\n')

            bad = os.path.join(work, 'bad-key.toml')
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nbogus = 1\n')
            expect('orchestrator refuses an unknown key',
                   (error_of(lambda: orchestrator.load_policy(
                       env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)) or '')
                   .endswith("unknown key 'bogus' in [host]"), True)
            bad = os.path.join(work, 'bad-section.toml')
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[nope]\nx = 1\n')
            expect('orchestrator refuses an unknown section',
                   'unknown section [nope]' in
                   (error_of(lambda: orchestrator.load_policy(
                       env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)) or ''), True)
            for label, body in (
                    ('slots zero', '[host]\nslots = 0\n'),
                    ('slots a bool', '[host]\nslots = true\n'),
                    ('per_owner text', '[host]\nper_owner = "2"\n'),
                    ('floor negative', '[host]\ndisk_floor_gb = -1\n'),
                    ('reserve text', '[host]\nreserve_usd = "1"\n'),
                    ('prune a number', '[remediate]\nprune_command = 1\n'),
                    ('cap 14 limit negative', '[host]\nunfinished_limit = -1\n'),
                    ('cap 14 limit a bool', '[host]\nunfinished_limit = true\n'),
                    ('cap 14 limit text', '[host]\nunfinished_limit = "3"\n'),
                    ('cap 14 exempt a string', '[host]\nunfinished_exempt = "o/r"\n'),
                    ('cap 14 exempt a number', '[host]\nunfinished_exempt = ["o/r", 1]\n'),
                    ('cap 14 exempt no owner', '[host]\nunfinished_exempt = ["r"]\n'),
                    ('cap 14 exempt number zero', '[host]\nunfinished_exempt = ["o/r#0"]\n'),
                    ('cap 14 claude_seniors a bool', '[host]\nclaude_seniors = true\n'),
                    ('cap 14 claude_seniors negative', '[host]\nclaude_seniors = -1\n'),
                    ('cap 14 claude_seniors text', '[host]\nclaude_seniors = "2"\n'),
                    ('cap 14 claude_seniors a float', '[host]\nclaude_seniors = 1.0\n'),
                    ('claude_standard_until a date only',
                     '[host]\nclaude_standard_until = "2027-01-03"\n'),
                    ('claude_standard_until an offset',
                     '[host]\nclaude_standard_until = "2027-01-03T23:00:00+01:00"\n'),
                    ('claude_standard_until no zone',
                     '[host]\nclaude_standard_until = "2027-01-03T23:00:00"\n'),
                    ('claude_standard_until no such day',
                     '[host]\nclaude_standard_until = "2027-02-30T00:00:00Z"\n'),
                    ('claude_standard_until a TOML time',
                     '[host]\nclaude_standard_until = 2027-01-03T23:00:00Z\n'),
                    ('claude_standard_until a bool', '[host]\nclaude_standard_until = true\n'),
                    ('claude_standard_until empty', '[host]\nclaude_standard_until = ""\n'),
                    ('flash_host an unknown name', '[host]\nflash_host = "deep-infra"\n'),
                    ('flash_host empty', '[host]\nflash_host = ""\n'),
                    ('flash_host a list', '[host]\nflash_host = ["deepinfra"]\n'),
                    ('flash_host a bool', '[host]\nflash_host = true\n')):
                bad = os.path.join(work, 'bad-value.toml')
                with open(bad, 'w', encoding='utf-8') as f:
                    f.write(body)
                expect('orchestrator refuses ' + label,
                       error_of(lambda: orchestrator.load_policy(
                           env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)) is not None,
                       True)
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nunfinished_limit = 0\nunfinished_exempt = ["O/r", "o/r#70"]\n')
            got = orchestrator.load_policy(env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)
            expect('cap 14 the cap keys are read',
                   (got['unfinished_limit'], got['unfinished_exempt']), (0, ['O/r', 'o/r#70']))
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nclaude_seniors = 2\n')
            got = orchestrator.load_policy(env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)
            expect('cap 14 claude_seniors is read', got['claude_seniors'], 2)
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nclaude_standard_until = "2027-01-03T23:00:00Z"\n')
            got = orchestrator.load_policy(env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)
            expect('claude_standard_until is read', got['claude_standard_until'],
                   '2027-01-03T23:00:00Z')
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nclaude_standard_until = "2020-01-01T00:00:00Z"\n')
            got = orchestrator.load_policy(env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)
            expect('claude_standard_until in the past is read', got['claude_standard_until'],
                   '2020-01-01T00:00:00Z')
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nclaude_standard_until = "2027-01-03"\n')
            expect('claude_standard_until message',
                   (error_of(lambda: orchestrator.load_policy(
                       env={'AGENT_WORKFLOW_ORCHESTRATOR': bad}, announce=False)) or '')
                   .endswith('claude_standard_until must be a UTC time such as '
                             '"2027-01-03T23:00:00Z"'), True)
            expect('orchestrator refuses an explicit missing policy',
                   'no such policy file' in
                   (error_of(lambda: orchestrator.load_policy(
                       env={'AGENT_WORKFLOW_ORCHESTRATOR': os.path.join(work, 'absent.toml')},
                       announce=False)) or ''), True)

            path = use('slots', slots=1, per_owner=1024)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed')],
                                           'queue': [], 'last_prune': None})
            decision = admit_once(pol(slots=1, per_owner=1024), path, measure=lambda p: 1000.0)
            state = orchestrator.load_state(path)
            expect('orchestrator queues a full slot table',
                   (decision['admitted'], decision['position'],
                    decision['reason'].startswith('slots full 1/1'),
                    len(state['rows']), len(state['queue'])), (False, 1, True, 1, 1))

            path = use('slots-start', slots=1, per_owner=1024)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed')],
                                           'queue': [], 'last_prune': None})
            before = len(ids.read_rows(ledger))
            code, refusal, recorded, out, err = recorded_start('plan-review of o/r#9: do the thing')
            after = len(ids.read_rows(ledger))
            state = orchestrator.load_state(path)
            expect('orchestrator queues a start with a full slot table',
                   (code, refusal, recorded, out,
                    after - before, len(orchestrator.load_state(path)['queue'])),
                   (0, None, [], 'orchestrator: queued 1 (slots full 1/1)\n', 0, 1))

            path = use('noqueue-slots', slots=1, per_owner=1024)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed')],
                                           'queue': [], 'last_prune': None})
            decision = admit_once(pol(slots=1, per_owner=1024), path, measure=lambda p: 1000.0,
                                  queue=False)
            expect('orchestrator admit without a queue refuses a full table and records nothing',
                   (decision, len(orchestrator.load_state(path)['queue'])),
                   ({'admitted': False, 'position': None, 'reason': 'slots full 1/1'}, 0))
            path = use('noqueue-owner', slots=10, per_owner=1)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed', 'none')],
                                           'queue': [], 'last_prune': None})
            decision = admit_once(pol(slots=10, per_owner=1), path, measure=lambda p: 1000.0,
                                  queue=False)
            expect('orchestrator admit without a queue refuses an owner overrun and records nothing',
                   (decision, len(orchestrator.load_state(path)['queue'])),
                   ({'admitted': False, 'position': None,
                     'reason': 'per_owner cap 1/1 for none'}, 0))

            path = use('owner', slots=10, per_owner=1)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed', 'none')],
                                           'queue': [], 'last_prune': None})
            decision = admit_once(pol(slots=10, per_owner=1), path, measure=lambda p: 1000.0)
            expect('orchestrator queues a per-owner overrun',
                   (decision['admitted'], decision['position'],
                    decision['reason'] == 'per_owner cap 1/1 for none',
                    len(orchestrator.load_state(path)['queue'])), (False, 1, True, 1))
            decision = admit_once(pol(slots=10, per_owner=1), path, session='ses_other',
                                  owner='other', measure=lambda p: 1000.0)
            expect('orchestrator admits a different owner', decision, {'admitted': True})

            path = use('owner-start', slots=10, per_owner=1)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed', 'none')],
                                           'queue': [], 'last_prune': None})
            before = len(ids.read_rows(ledger))
            code, refusal, recorded, out, err = recorded_start('plan-review of o/r#9: do the thing')
            expect('orchestrator queues a start over the owner cap',
                   (code, refusal, recorded, out, len(ids.read_rows(ledger)) - before),
                   (0, None, [],
                    'orchestrator: queued 1 (per_owner cap 1/1 for none)\n', 0))

            path = use('enqueue-free', slots=10, per_owner=10)
            orchestrator.save_state(path, {'rows': [], 'queue': [], 'last_prune': None})
            reason = "a shepherd's senior starts from the queue"
            decision = orchestrator.enqueue(path, request('ses_enqueued'), 'owner', 'lane',
                                            reason)
            after_enqueue = orchestrator.load_state(path)
            drained = orchestrator.drain(pol(slots=10, per_owner=10), path,
                                         lambda: 'ses_made', measure=lambda p: 1000.0)
            after_drain = orchestrator.load_state(path)
            expect('orchestrator enqueue records a request without a slot and drain starts it',
                   (decision, len(after_enqueue['queue']), after_enqueue['rows'],
                    after_enqueue['queue'][0]['args']['session'],
                    drained.get('session'),
                    [r['session'] for r in after_drain['rows']], after_drain['queue']),
                   ({'admitted': False, 'position': 1, 'reason': reason}, 1, [], 'ses_enqueued',
                    'ses_enqueued', ['ses_enqueued'], []))

            path = use('enqueue-closed', slots=10, per_owner=10)
            existing = {'requested': '2026-01-01T00:00:00Z', 'owner': 'o', 'lane': 'lane',
                        'args': request('ses_waiting')}
            orchestrator.save_state(path, {'rows': [], 'queue': [existing], 'last_prune': None})
            orchestrator.set_gate(orchestrator.PAUSED, path)
            try:
                orchestrator.enqueue(path, request('ses_blocked'), 'owner', 'lane', reason)
                closed = None
            except orchestrator.GateClosed:
                closed = 'GateClosed'
            except orchestrator.Error as err:
                closed = type(err).__name__
            kept = orchestrator.load_state(path)['queue']
            orchestrator.set_gate(orchestrator.STARTED, path)
            expect('orchestrator enqueue refuses a closed gate and leaves the queue',
                   (closed, kept), ('GateClosed', [existing]))

            script = os.path.join(work, 'prune.sh')
            with open(script, 'w', encoding='utf-8') as f:
                f.write('#!/bin/sh\ncase " $* " in\n'
                        '  *" --remove "*) echo removing;;\n'
                        '  *) echo "held worktree /w";;\n'
                        'esac\n')
            os.chmod(script, 0o755)
            command = f'sh {script} --remove'
            path = use('disk-freed', slots=10, per_owner=10)
            calls = []

            def shell(cmd):
                calls.append(cmd)
                return orchestrator.run_shell(cmd)

            values = iter([5.0, 50.0])
            buffer = io.StringIO()
            decision = admit_once(
                pol(slots=10, per_owner=10, disk_floor_gb=20, prune_command=command), path,
                session='ses_disk', measure=lambda p: next(values), run_shell=shell, out=buffer)
            state = orchestrator.load_state(path)
            expect('orchestrator prunes and admits',
                   (decision, state['last_prune'] is not None,
                    state['last_prune']['freed_gb'] > 0 if state['last_prune'] else False,
                    'pruned disk: freed 45.0 GB' in buffer.getvalue(),
                    calls[:1] == [command]), ({'admitted': True}, True, True, True, True))

            path = use('disk-still', slots=10, per_owner=10)
            calls = []
            values = iter([5.0, 5.0])
            buffer = io.StringIO()
            refusal = error_of(lambda: admit_once(
                pol(slots=10, per_owner=10, disk_floor_gb=20, prune_command=command), path,
                session='ses_disk', measure=lambda p: next(values), run_shell=shell, out=buffer))
            state = orchestrator.load_state(path)
            expect('orchestrator refuses a disk still below the floor',
                   (refusal, 'held worktree /w' in buffer.getvalue(),
                    'still below floor 20 GB' in buffer.getvalue(),
                    '--remove' not in calls[1], '--force' not in calls[1],
                    state['rows'], state['queue'], state['last_prune'] is not None),
                   ('disk still below floor', True, True, True, True, [], [], True))

            path = use('disk-none', slots=10, per_owner=10)
            buffer = io.StringIO()

            def never(cmd):
                raise AssertionError('no prune command means no run')

            refusal = error_of(lambda: admit_once(
                pol(slots=10, per_owner=10, disk_floor_gb=20, prune_command=''), path,
                session='ses_disk', measure=lambda p: 5.0, run_shell=never, out=buffer))
            expect('orchestrator refuses a floor with no prune command',
                   (refusal, 'no prune command configured' in buffer.getvalue(),
                    orchestrator.load_state(path)['rows']),
                   ('disk below floor', True, []))

            key = 'sk-dummy-secret'
            cache = os.path.join(work, 'credit-cache')
            sessions = os.path.join(cache, 'agent_workflow', 'opencode', 'sessions')
            os.makedirs(sessions)
            with open(os.path.join(sessions, 'one.json'), 'w', encoding='utf-8') as f:
                json.dump({'summary': 'cost 0.10\n\nOutcome: done\n'}, f)
            with open(os.path.join(sessions, 'two.json'), 'w', encoding='utf-8') as f:
                json.dump({'summary': 'cost 0.25\n'}, f)
            expect('orchestrator measured cost',
                   orchestrator.measured_cost(env={'XDG_CACHE_HOME': cache}), 0.35)

            class Response:
                def __init__(self, payload):
                    self.payload = payload

                def read(self):
                    return json.dumps(self.payload).encode('utf-8')

                def close(self):
                    pass

            def opener_for(payloads, failing=()):
                def opener(req, timeout=None):
                    if req.full_url in failing:
                        raise OSError('unreachable')
                    return Response(payloads[req.full_url])
                return opener

            credits = {orchestrator.CREDITS_URL: {'data': {'total_credits': 10,
                                                           'total_usage': 4}},
                       orchestrator.KEY_URL: {'data': {'limit_remaining': 5}}}
            value, _cost = orchestrator.credit_state(
                env={'OPENROUTER_API_KEY': key, 'XDG_CACHE_HOME': cache},
                opener=opener_for(credits), out=io.StringIO())
            expect('orchestrator credit takes the smallest answer', value, 5.0)
            value, _cost = orchestrator.credit_state(
                env={'OPENROUTER_API_KEY': key, 'XDG_CACHE_HOME': cache},
                opener=opener_for(credits, failing=(orchestrator.CREDITS_URL,)),
                out=io.StringIO())
            expect('orchestrator credit ignores a failed endpoint', value, 5.0)
            keyless = {orchestrator.CREDITS_URL: {'data': {'total_credits': 10,
                                                           'total_usage': 4}},
                       orchestrator.KEY_URL: {'data': {'limit': 10, 'usage': 4}}}
            value, _cost = orchestrator.credit_state(
                env={'OPENROUTER_API_KEY': key, 'XDG_CACHE_HOME': cache},
                opener=opener_for(keyless), out=io.StringIO())
            expect('orchestrator credit reads limit and usage', value, 6.0)
            null_limit = {orchestrator.CREDITS_URL: {'data': {'total_credits': 10,
                                                              'total_usage': 4}},
                          orchestrator.KEY_URL: {'data': {'limit': None, 'usage': 4}}}
            value, _cost = orchestrator.credit_state(
                env={'OPENROUTER_API_KEY': key, 'XDG_CACHE_HOME': cache},
                opener=opener_for(null_limit), out=io.StringIO())
            expect('orchestrator credit ignores a null limit', value, 6.0)
            buffer = io.StringIO()
            value, cost = orchestrator.credit_state(
                env={'OPENROUTER_API_KEY': key, 'XDG_CACHE_HOME': cache},
                opener=opener_for({}, failing=(orchestrator.CREDITS_URL,
                                                orchestrator.KEY_URL)), out=buffer)
            expect('orchestrator credit unread',
                   (value, cost, 'orchestrator: credit unread\n' in buffer.getvalue(),
                    'orchestrator: measured cost 0.35 USD' in buffer.getvalue(),
                    key not in buffer.getvalue()), (None, 0.35, True, True, True))

            os.environ['OPENROUTER_API_KEY'] = key
            path = use('reserve', slots=10, per_owner=10, reserve=1.0)
            real_credit = orchestrator.credit_state
            try:
                orchestrator.credit_state = lambda *a, **k: (0.5, 0.0)
                before = len(ids.read_rows(ledger))
                code, refusal, recorded, out, err = recorded_start('plan-review of o/r#9: do the thing')
            finally:
                orchestrator.credit_state = real_credit
            state = orchestrator.load_state(path)
            expect('orchestrator refuses under the reserve',
                   (code, refusal, recorded, len(ids.read_rows(ledger)) - before,
                    len(state['queue']), key in out + err),
                   (None, 'remaining credit 0.50 USD is under reserve 1.00 USD', [], 0, 0,
                    False))

            path = use('unread', slots=10, per_owner=10)
            buffer = io.StringIO()
            try:
                orchestrator.credit_state = lambda *a, **k: real_credit(
                    env={'OPENROUTER_API_KEY': key, 'XDG_CACHE_HOME': cache},
                    opener=opener_for({}, failing=(orchestrator.CREDITS_URL,
                                                    orchestrator.KEY_URL)), out=buffer)
                code, refusal, recorded, out, err = recorded_start('plan-review of o/r#9: do the thing')
            finally:
                orchestrator.credit_state = real_credit
                os.environ.pop('OPENROUTER_API_KEY', None)
            expect('orchestrator proceeds on an unread credit',
                   (refusal, len(recorded),
                    'orchestrator: credit unread\n' in buffer.getvalue()),
                   (None, 1, True))

            path = use('stale', slots=1, per_owner=10)
            dead = subprocess.Popen(['true'])
            dead.wait()
            orchestrator.save_state(path, {'rows': [row(dead.pid, 'ses_dead')],
                                           'queue': [], 'last_prune': None})
            buffer = io.StringIO()
            decision = admit_once(pol(slots=1, per_owner=10), path, session='ses_live',
                                  measure=lambda p: 1000.0, out=buffer)
            state = orchestrator.load_state(path)
            expect('orchestrator reclaims a stale row',
                   (decision, f'orchestrator: reclaimed stale row ses_dead '
                              f'(pid {dead.pid} gone)\n' in buffer.getvalue(),
                    [r['session'] for r in state['rows']]),
                   ({'admitted': True}, True, ['ses_live']))

            status_state = {
                'rows': [row(os.getpid(), 'ses_s', 'alice', 'lane-a', '/work/s')],
                'queue': [{'requested': '2026-01-01T00:00:00Z', 'owner': 'bob',
                           'lane': 'lane-b',
                           'args': request('ses_q', worktree='/w/b')}],
                'last_prune': None}
            path = use('status', slots=7, per_owner=2, floor=3)
            orchestrator.save_state(path, status_state)
            out = io.StringIO()
            try:
                orchestrator.credit_state = lambda *a, **k: (None, 0.0)
                with contextlib.redirect_stdout(out):
                    code = run_status(None)
            finally:
                orchestrator.credit_state = real_credit
            lines = out.getvalue().split('\n')
            policy_source = os.environ['AGENT_WORKFLOW_ORCHESTRATOR']
            expect('orchestrator status',
                   (code, 'slots 1/7' in lines,
                    any(line.startswith('row ses_s owner=alice lane=lane-a ')
                        and line.endswith(' dir=/work/s') for line in lines),
                    'queue 1' in lines,
                    any(line.startswith('queued 1 owner=bob lane=lane-b worktree=/w/b '
                                        'requested=2026-01-01T00:00:00Z')
                        for line in lines),
                    f'policy {policy_source} slots=7 per_owner=2 disk_floor_gb=3 '
                    'reserve_usd=1.0 prune_command="" flash_host=token-pass run_memory=16G '
                    'call_seconds=110 session_tokens=150000000' in lines,
                    'budget credit unread (measured cost 0.00 USD)' in lines),
                   (0, True, True, True, True, True, True))
            out = io.StringIO()
            try:
                orchestrator.credit_state = lambda *a, **k: (3.5, 0.0)
                with contextlib.redirect_stdout(out):
                    run_status(None)
            finally:
                orchestrator.credit_state = real_credit
            expect('orchestrator status budget',
                   'budget 3.50 USD reserve=1.00 USD' in out.getvalue().split('\n'), True)

            sep = '\u00b7'
            ns = parse(['status', '--line'])[1]

            def credit_forbidden(*a, **k):
                raise AssertionError('credit read')

            def line_run(count, now=None, folder='status-line', skip=()):
                where = use(folder, slots=7, per_owner=2, floor=3, skip=skip)
                orchestrator.save_state(where, status_state)
                out, err = io.StringIO(), io.StringIO()
                try:
                    orchestrator.credit_state = credit_forbidden
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = run_status(ns, count=count, now=now)
                finally:
                    orchestrator.credit_state = real_credit
                return code, out.getvalue(), err.getvalue()

            class Clock:
                """An aware UTC clock the test moves by hand."""

                def __init__(self):
                    self.base = datetime.datetime(2026, 12, 22, 12, 0, 0,
                                                  tzinfo=datetime.timezone.utc)
                    self.seconds = 0

                def __call__(self):
                    return self.base + datetime.timedelta(seconds=self.seconds)

            def stamp(moment):
                return moment.strftime('%Y-%m-%dT%H:%M:%SZ')

            code, out_text, err_text = line_run(lambda: 3)
            expect('orchestrator status line', (code, out_text),
                   (0, f'slots 1/7 {sep} launchable 3 {sep} queued 1\n'))

            def no_network():
                raise RuntimeError('no network')

            expect('orchestrator status line unread',
                   line_run(no_network, folder='status-unread'),
                   (1, f'slots 1/7 {sep} launchable unread {sep} queued 1\n',
                    'opencode_junior: launchable unread: RuntimeError: no network\n'))

            clock = Clock()
            kept_calls = []

            def kept_count():
                kept_calls.append(clock())
                return 3

            first, tenth = None, None
            for step in range(10):
                clock.seconds = min(step * 27, 240)
                ran = line_run(kept_count, now=clock, folder='launchable-kept')
                if step == 0:
                    first = ran
                tenth = ran
            expect('orchestrator status line keeps the count for 5 minutes',
                   (len(kept_calls), first[0], first[1], first[2], tenth[0],
                    'launchable 3 (4 min old)' in tenth[1], tenth[2]),
                   (1, 0, f'slots 1/7 {sep} launchable 3 {sep} queued 1\n', '', 0, True, ''))

            clock = Clock()
            again_calls = []

            def count_again():
                again_calls.append(clock.seconds)
                return 4

            line_run(count_again, now=clock, folder='launchable-again')
            clock.seconds = 300
            line_run(count_again, now=clock, folder='launchable-again')
            expect('orchestrator status line reads again after 300 seconds',
                   len(again_calls), 2)

            clock = Clock()
            refused_calls = []

            def count_five():
                refused_calls.append('read')
                return 5

            def refused():
                refused_calls.append('read')
                raise RuntimeError('no network')

            fresh_five = line_run(count_five, now=clock, folder='launchable-refused')
            clock.seconds = 300
            refreshed = line_run(refused, now=clock, folder='launchable-refused')
            clock.seconds = 330
            still_kept = line_run(refused, now=clock, folder='launchable-refused')
            refresh_message = ('opencode_junior: launchable count not refreshed: '
                               'RuntimeError: no network\n')
            expect('orchestrator status line keeps an older count through a refused refresh',
                   (fresh_five[0], fresh_five[1],
                    refreshed[0], 'launchable 5 (5 min old)' in refreshed[1],
                    refreshed[2],
                    still_kept[0], 'launchable 5 (5 min old)' in still_kept[1],
                    still_kept[2], len(refused_calls)),
                   (0, f'slots 1/7 {sep} launchable 5 {sep} queued 1\n',
                    0, True, refresh_message,
                    0, True, refresh_message, 2))

            clock = Clock()
            unread_calls = []

            def refused_first():
                unread_calls.append('read')
                raise RuntimeError('no network')

            unread_first = line_run(refused_first, now=clock, folder='launchable-unread')
            clock.seconds = 60
            unread_again = line_run(refused_first, now=clock, folder='launchable-unread')
            unread_line = f'slots 1/7 {sep} launchable unread {sep} queued 1\n'
            unread_message = 'opencode_junior: launchable unread: RuntimeError: no network\n'
            expect('orchestrator status line keeps a refused first read',
                   (unread_first[0], unread_first[1], unread_first[2],
                    unread_again[0], unread_again[1], unread_again[2], len(unread_calls)),
                   (1, unread_line, unread_message, 1, unread_line, unread_message, 1))

            clock = Clock()
            locked_folder = use('launchable-locked', slots=7, per_owner=2, floor=3)
            orchestrator.save_state(locked_folder, status_state)
            kept_file = os.path.join(os.path.dirname(locked_folder), 'launchable.json')
            old = stamp(clock() - datetime.timedelta(minutes=10))
            write_launchable(kept_file, {'count': 6, 'read': old, 'tried': old, 'problem': None})
            locked_calls = []

            def count_locked():
                locked_calls.append('read')
                return 99

            handle = os.open(kept_file + '.lock', os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(handle, fcntl.LOCK_EX)
                held = line_run(count_locked, now=clock, folder='launchable-locked')
            finally:
                os.close(handle)
            expect('orchestrator status line uses an older count while the lock is held',
                   (held[0], 'launchable 6 (10 min old)' in held[1], held[2],
                    len(locked_calls)),
                   (0, True, '', 0))

            clock = Clock()
            waits_folder = use('launchable-waits', slots=7, per_owner=2, floor=3)
            orchestrator.save_state(waits_folder, status_state)
            waits_file = os.path.join(os.path.dirname(waits_folder), 'launchable.json')
            handle = os.open(waits_file + '.lock', os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(handle, fcntl.LOCK_EX)
            waits_calls = []

            def count_waits():
                waits_calls.append('read')
                return 99

            def holder():
                time.sleep(0.5)
                moment = clock()
                write_launchable(waits_file, {
                    'count': 7, 'read': stamp(moment - datetime.timedelta(minutes=2)),
                    'tried': stamp(moment), 'problem': None})
                os.close(handle)

            writer = threading.Thread(target=holder)
            writer.start()
            try:
                waited = line_run(count_waits, now=clock, folder='launchable-waits')
            finally:
                writer.join()
            expect('orchestrator status line waits for the lock and prints what it wrote',
                   (waited[0], 'launchable 7 (2 min old)' in waited[1], waited[2],
                    len(waits_calls)),
                   (0, True, '', 0))

            clock = Clock()
            malformed_folder = use('launchable-malformed', slots=7, per_owner=2, floor=3)
            orchestrator.save_state(malformed_folder, status_state)
            malformed_file = os.path.join(os.path.dirname(malformed_folder), 'launchable.json')
            os.makedirs(os.path.dirname(malformed_file), mode=0o700, exist_ok=True)
            with open(malformed_file, 'w', encoding='utf-8') as f:
                f.write('{not json')
            malformed_calls = []

            def count_malformed():
                malformed_calls.append('read')
                return 8

            broken = line_run(count_malformed, now=clock, folder='launchable-malformed')
            ahead = stamp(clock() + datetime.timedelta(minutes=1))
            write_launchable(malformed_file,
                             {'count': 9, 'read': ahead, 'tried': ahead, 'problem': None})
            future = line_run(count_malformed, now=clock, folder='launchable-malformed')
            expect('orchestrator status line reads a malformed record and a future try again',
                   (broken[0], f'launchable 8 {sep}' in broken[1], future[0],
                    f'launchable 8 {sep}' in future[1], len(malformed_calls)),
                   (0, True, 0, True, 2))

            clock = Clock()
            failed_folder = use('launchable-write-fails', slots=7, per_owner=2, floor=3)
            orchestrator.save_state(failed_folder, status_state)
            real_write_launchable = globals()['write_launchable']

            def failing_write(path, record):
                raise OSError('disk full')

            globals()['write_launchable'] = failing_write
            try:
                failed = line_run(lambda: 10, now=clock, folder='launchable-write-fails')
            finally:
                globals()['write_launchable'] = real_write_launchable
            expect('orchestrator status line keeps the count when the write fails',
                   (failed[0], f'launchable 10 {sep}' in failed[1], failed[2]),
                   (0, True,
                    'opencode_junior: launchable count not kept: disk full\n'))

            def launch_calls(workers, failing=None):
                edges_calls, clear_calls, trusted_calls = [], [], []
                ready = {'o/a': [1, 2, 3, 4, 6], 'o/b': [5], 'o/c': []}
                edges = {'o/a': [('o/x#9', 'o/a#2')], 'o/b': []}
                withheld = {'o/a': ['o/a#6'], 'o/b': []}

                def edges_of(repo):
                    edges_calls.append(repo)
                    return edges[repo], withheld[repo]

                def clear(repo, numbers):
                    clear_calls.append((repo, numbers))
                    if failing and failing[0] == repo and failing[1] in numbers:
                        raise RuntimeError('read')
                    return {number for number in numbers if (repo, number) != ('o/a', 3)}

                def trusted(repo, number):
                    trusted_calls.append((repo, number))
                    return (repo, number) != ('o/a', 4)

                result = launchable_issues(['o/a', 'o/b', 'o/c'], lambda repo: ready[repo],
                                           edges_of, trusted, clear, workers=workers)
                return result, edges_calls, clear_calls, trusted_calls

            result, edges_calls, clear_calls, trusted_calls = launch_calls(1)
            expect('orchestrator launchable tests', result, ['o/a#1', 'o/b#5'])
            expect('orchestrator launchable tests stop at the first refusal',
                   (clear_calls, ('o/a', 2) in trusted_calls,
                    ('o/a', 3) in trusted_calls, 'o/c' in edges_calls,
                    ('o/a', 6) in trusted_calls),
                   ([('o/a', [1, 3, 4]), ('o/b', [5])], False, False, False, False))
            expect('orchestrator launchable tests keep order on threads',
                   launch_calls(4)[0], ['o/a#1', 'o/b#5'])
            try:
                launch_calls(1, failing=('o/b', 5))
                read_failure = None
            except RuntimeError as err:
                read_failure = str(err)
            expect('orchestrator launchable tests raise a read failure', read_failure, 'read')

            test_four_calls = []
            refusals_query = load_repo_script('deps').REFUSALS_QUERY
            test_four_trusted = load_repo_script('trust').Trust(
                members=frozenset({'calef'}), bots=frozenset(),
                settings=load_repo_script('deps').config.load(env={})['trust'])

            def test_four(blocker='CLOSED', closer='CLOSED', lanes=()):
                """`github_clear` of o/r#7, where `lanes` holds `(branch, state, body)` rows."""
                reply = json.dumps({'data': {'repository': {'issue': {
                    'blockedBy': {'nodes': [{'state': blocker}]},
                    'closedByPullRequestsReferences': {'nodes': [
                        {'state': closer, 'number': 9, 'isCrossRepository': False,
                         'repository': {'nameWithOwner': 'o/r'},
                         'author': {'__typename': 'User', 'login': 'm'}}]},
                    'timelineItems': {'nodes': [{'source': {
                        'number': 9, 'state': state, 'headRefName': branch,
                        'body': f'**Lane:** `{branch}`\n\n{body}',
                        'isCrossRepository': False,
                        'repository': {'nameWithOwner': 'o/r'}}}
                        for branch, state, body in lanes]}}}}})

                def fake(*a):
                    test_four_calls.append(a)
                    return reply

                return github_clear('o/r', 7, run=fake, trusted=test_four_trusted)

            expect('orchestrator launchable test 4 reads',
                   (test_four(), test_four(blocker='OPEN'), test_four(closer='MERGED'),
                    test_four(lanes=[('lane/8-x', 'MERGED', 'Part of #7')]),
                    test_four(lanes=[('lane/7-x', 'OPEN', 'Refs #7')]),
                    test_four(lanes=[('lane/8-x', 'OPEN', 'Part of #8')])),
                   (True, False, False, False, False, True))
            first_args = test_four_calls[0] if test_four_calls else ()
            expect('orchestrator launchable test 4 sends the refusals query',
                   (any(first_args[k] == '-F' and first_args[k + 1] == 'number=7'
                        for k in range(len(first_args) - 1)),
                    'query=' + refusals_query in first_args), (True, True))
            expect('orchestrator launchable test 4 refuses a malformed read',
                   repo_failure_of(
                       lambda: github_clear('o/r', 7, run=lambda *a: '{"data":{}}',
                                            trusted=test_four_trusted)),
                   'o/r#7: the read of test 4 is malformed')

            ledger_calls = []

            def ledger_run(*a):
                ledger_calls.append(a)
                return 'o/b\no/a\no/b\n\n'

            def pair_in(first, second):
                args = ledger_calls[0]
                return any(args[k] == first and args[k + 1] == second
                           for k in range(len(args) - 1))

            names = ledger_repositories('repo-ledger', run=ledger_run)
            expect('orchestrator ledger repositories',
                   (names, pair_in('--owner', 'nifeos'), pair_in('--owner', 'partsfoundry'),
                    pair_in('--label', 'repo-ledger')), (['o/a', 'o/b'], True, True, True))

            saved_path, saved_timeout = os.environ['PATH'], GH_TIMEOUT
            try:
                bindir = os.path.join(work, 'fakegh')
                os.makedirs(bindir, exist_ok=True)
                os.environ['PATH'] = bindir + os.pathsep + saved_path
                globals()['GH_TIMEOUT'] = 0.2
                stub = os.path.join(bindir, 'gh')
                with open(stub, 'w', encoding='utf-8') as f:
                    f.write('#!/bin/sh\nexec sleep 5\n')
                os.chmod(stub, 0o755)
                timed_out = failure_of(lambda: gh_read('api', 'graphql'))
                with open(stub, 'w', encoding='utf-8') as f:
                    f.write('#!/bin/sh\necho nope >&2\nexit 3\n')
                failed = failure_of(lambda: gh_read('api', 'graphql'))
            finally:
                os.environ['PATH'] = saved_path
                globals()['GH_TIMEOUT'] = saved_timeout
            expect('orchestrator gh read times out', timed_out, 'gh timed out after 0.2 s')
            expect('orchestrator gh read failure', failed, 'nope')

            def with_stand_in_gh(folder, source, thunk):
                """`thunk()` with a `gh` of `source` first on `PATH`."""
                bindir = os.path.join(work, folder)
                os.makedirs(bindir, exist_ok=True)
                stub = os.path.join(bindir, 'gh')
                with open(stub, 'w', encoding='utf-8') as f:
                    f.write(source)
                os.chmod(stub, 0o755)
                path_before = os.environ['PATH']
                try:
                    os.environ['PATH'] = bindir + os.pathsep + path_before
                    return thunk()
                finally:
                    os.environ['PATH'] = path_before

            def with_repo_timeout(seconds, thunk):
                """`thunk()` with the `GH_TIMEOUT` the repo-owner scripts read set to `seconds`."""
                repo_config = load_repo_script('deps').config
                before = repo_config.GH_TIMEOUT
                try:
                    repo_config.GH_TIMEOUT = seconds
                    return thunk()
                finally:
                    repo_config.GH_TIMEOUT = before

            stalled = with_stand_in_gh(
                'stalled-read',
                '#!/bin/sh\n[ "$1" = search ] && { echo o/r; exit 0; }\nexec sleep 5\n',
                lambda: with_repo_timeout(
                    0.2, lambda: line_run(None, folder='status-stalled')))
            expect('orchestrator status line with a stalled read',
                   (stalled[0], stalled[1], stalled[2].endswith('gh timed out after 0.2 s\n')),
                   (1, f'slots 1/7 {sep} launchable unread {sep} queued 1\n', True))

            bounded = with_stand_in_gh(
                'stalled-scripts', '#!/bin/sh\nexec sleep 5\n',
                lambda: with_repo_timeout(0.2, lambda: [
                    repo_failure_of(lambda: load_repo_script(name).gh('x'))
                    for name in ('triage', 'deps', 'trust')]))
            expect('orchestrator repo scripts bound gh',
                   (bounded, load_repo_script('deps').config.GH_TIMEOUT == GH_TIMEOUT),
                   (['gh timed out after 0.2 s'] * 3, True))

            count_log = os.path.join(work, 'count-gh.log')
            count_config = os.path.join(work, 'count-config.toml')
            with open(count_config, 'w', encoding='utf-8') as f:
                f.write('[trust]\npull_request_reads_per_run = 1\n')

            def counted(folder, repositories, stall, seconds, read=None):
                """The launchable count over a stand-in `gh` that serves `repositories`, a dict of
                repository to `{number: body}`, and the arguments of every call. With `stall` a
                member list does not answer. `read` is called in place of `launchable_count`."""
                with contextlib.suppress(OSError):
                    os.unlink(count_log)
                world = (f'#!{sys.executable}\n'
                         f'LOG, REPOSITORIES, STALL = {count_log!r}, {repositories!r}, {stall!r}\n'
                         + COUNT_STAND_IN)

                def run():
                    before = os.environ.get('REPO_OWNER_CONFIG')
                    try:
                        os.environ['REPO_OWNER_CONFIG'] = count_config
                        return with_repo_timeout(seconds, read or launchable_count)
                    finally:
                        if before is None:
                            os.environ.pop('REPO_OWNER_CONFIG', None)
                        else:
                            os.environ['REPO_OWNER_CONFIG'] = before

                try:
                    value = with_stand_in_gh(folder, world, run)
                except load_repo_script('deps').Failure as err:
                    value = str(err)
                calls = []
                with contextlib.suppress(OSError):
                    with open(count_log, encoding='utf-8') as f:
                        calls = [json.loads(line) for line in f]
                return value, calls

            def member_reads(calls):
                return sum(1 for args in calls if args[1:2] == ['--paginate']
                           and args[2].startswith('orgs/'))

            value, calls = counted(
                'count', {'o/a': {1: 'Blocked-by: o/x#11', 2: 'Blocked-by: o/x#12',
                                  3: 'Blocked-by: o/x#13', 4: 'Blocked-by: o/x#14', 6: '',
                                  7: 'Blocked-by: o/x#15'},
                          'o/b': {5: ''}}, False, 60)
            outside_query = 'query=' + load_repo_script('trust').PULL_REQUEST_QUERY
            expect('orchestrator launchable count',
                   (value, member_reads(calls),
                    sum(1 for args in calls if outside_query in args),
                    sum(1 for args in calls if args[1:] and args[1].startswith('repos/o/x/')),
                    sum(1 for args in calls if any('issues(first:' in a for a in args)),
                    sum(1 for args in calls
                        if any('closedByPullRequestsReferences' in a for a in args))),
                   (3, 2, 1, 5, 0, 2))

            value, calls = counted(
                'count-skip', {'o/a': {1: ''}, 'O/b': {2: ''}}, False, 60,
                read=lambda: line_run(None, folder='launchable-skip', skip=['o/B']))
            expect('orchestrator launchable count leaves out seat_skip',
                   (value[:2], any('name=b' in args or 'O/b' in args for args in calls)),
                   ((0, f'slots 1/7 {sep} launchable 1 {sep} queued 1\n'), False))

            value, calls = counted('count-stalled',
                                   {'o/a': {1: ''}, 'o/b': {2: ''}, 'o/c': {3: ''}}, True, 1)
            expect('orchestrator launchable count with a stalled member list',
                   (value, member_reads(calls)), ('gh timed out after 1 s', 1))

            expect('orchestrator parse status line',
                   (parse(['status', '--line'])[1].line, parse(['status'])[1].line,
                    failure_of(lambda: parse(['drain', '--line']))),
                   (True, False, 'bad option --line'))
            triage_module = load_repo_script('triage')
            trust_module = load_repo_script('trust')
            expect('orchestrator repo scripts load',
                   (all(hasattr(triage_module, n) for n in ('ready', 'issues', 'config')),
                    trust_module.TRUSTED, trust_module.ACCEPTED,
                    all(hasattr(load_repo_script('deps'), n)
                        for n in ('graph', 'edges_and_withheld', 'refusals'))),
                   (True, 'trusted author', 'accepted', True))

            use('drain-empty', slots=10, per_owner=10)
            code, refusal, recorded, out, err = called(lambda: run_drain(None))
            expect('orchestrator drain on an empty queue',
                   (code, refusal, out), (0, None, 'orchestrator: queue empty\n'))

            path = use('drain-start', slots=10, per_owner=10)
            tree = os.path.join(work, 'worktree')
            os.makedirs(tree, exist_ok=True)
            brief = os.path.join(work, 'brief.md')
            with open(brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: do the thing')
            queued = 'ses_' + '7' * 26
            orchestrator.save_state(path, {
                'rows': [],
                'queue': [{'requested': '2026-01-01T00:00:00Z', 'owner': 'none',
                           'lane': 'lane',
                           'args': request(queued, worktree=tree, brief=brief)}],
                'last_prune': None})
            code, refusal, recorded, out, err = called(lambda: run_drain(None))
            state = orchestrator.load_state(path)
            session_at = recorded[0].index('--session') if recorded else -1
            expect('orchestrator drain starts the oldest request',
                   (refusal, len(state['queue']), state['rows'],
                    recorded[0][session_at + 1] if session_at >= 0 else None),
                   (None, 0, [], queued))

            path = use('drain-line', slots=10, per_owner=10)
            queued_line = 'ses_' + '6' * 26
            orchestrator.save_state(path, {
                'rows': [],
                'queue': [{'requested': '2026-01-01T00:00:00Z', 'owner': 'none',
                           'lane': 'lane',
                           'args': dict(request(queued_line, worktree=tree, brief=brief),
                                        line=True)}],
                'last_prune': None})
            code, refusal, recorded, out, err = called(lambda: run_drain(None))
            shown = out.rstrip('\n')
            expect('drain line',
                   (out.startswith(f'junior-engineer {queued_line} failed - exit=0 · log '),
                    out.count('\n'),
                    shown.endswith('.jsonl')
                    or (len(shown) == RESULT_LIMIT and shown.endswith('...'))),
                   (True, 1, True))

            path = use('drain-blocked', slots=1, per_owner=10)
            orchestrator.save_state(path, {
                'rows': [row(os.getpid(), 'ses_seed')],
                'queue': [{'requested': '2026-01-01T00:00:00Z', 'owner': 'none',
                           'lane': 'lane',
                           'args': request('ses_' + '8' * 26, worktree=work,
                                           brief=brief)}],
                'last_prune': None})
            code, refusal, recorded, out, err = called(lambda: run_drain(None))
            expect('orchestrator drain leaves a blocked queue',
                   (code, refusal, out, len(orchestrator.load_state(path)['queue'])),
                   (0, None, 'orchestrator: queued 1 (slots full 1/1)\n', 1))

            # The one order of work: red main, urgent, started work, not-started work, oldest
            # first within each set; the retired [queue] settings are ignored with one line.
            def queued(owner, session, requested='2026-01-01T00:00:00Z', args_extra=None,
                       **fields):
                args = request(session, worktree='/w/' + session)
                args.update(args_extra or {})
                entry = {'requested': requested, 'owner': owner, 'lane': 'lane', 'args': args}
                entry.update(fields)
                return entry

            old_settings_file = os.path.join(work, 'old-queue-settings.toml')
            with open(old_settings_file, 'w', encoding='utf-8') as f:
                f.write('[queue]\norder = "earliest-deadline-first"\nminutes_per_rank = 30\n')
            buffer = io.StringIO()
            with contextlib.redirect_stderr(buffer):
                loaded = orchestrator.load_policy(
                    env={'AGENT_WORKFLOW_ORCHESTRATOR': old_settings_file}, announce=True)
            expect('orchestrator old queue settings ignored',
                   (buffer.getvalue(),
                    'order' in loaded, 'minutes_per_rank' in loaded),
                   ('orchestrator: ignoring [queue] order and minutes_per_rank; the order of '
                    'work is fixed (skills/queue/order-of-work.md)\n', False, False))

            def drain_all(name, entries):
                state_path = use(name, slots=10, per_owner=10)
                orchestrator.save_state(state_path, {
                    'rows': [], 'queue': entries, 'last_prune': None})
                started = []
                for _ in range(len(entries) + 1):
                    result = orchestrator.drain(
                        pol(slots=10, per_owner=10), state_path, lambda: 'ses_made',
                        measure=lambda p: 1000.0)
                    if result.get('empty'):
                        break
                    started.append(result['request']['args']['session'])
                return started

            three_entries = [
                queued('repo-owner:o/a', 'ses_H', '2026-01-01T00:00:00Z',
                       level='high', status='Todo', created='2026-01-01T00:00:00Z'),
                queued('repo-owner:o/b', 'ses_U', '2026-01-01T00:00:01Z',
                       level='urgent', status='Todo', created='2026-01-01T00:00:01Z'),
                queued('repo-owner:o/c', 'ses_R', '2026-01-01T00:00:02Z',
                       level='low', status='Todo', created='2026-01-01T00:00:02Z', red=True)]
            expect('orchestrator queue order drains red before urgent before high',
                   drain_all('queue-red', three_entries),
                   ['ses_R', 'ses_U', 'ses_H'])
            expect('orchestrator queue order next_index picks the red request',
                   orchestrator.next_index(pol(slots=10, per_owner=10),
                                           {'rows': [], 'queue': three_entries}), 2)
            expect('orchestrator queue order drains started before not started',
                   drain_all('queue-started', [
                       queued('repo-owner:o/a', 'ses_Todo', '2026-01-01T00:00:00Z',
                              level='medium', status='Todo', created='2026-01-01T00:00:00Z'),
                       queued('repo-owner:o/b', 'ses_Started', '2026-01-01T00:00:01Z',
                              level='medium', status='In progress',
                              created='2026-01-01T00:00:01Z')]),
                   ['ses_Started', 'ses_Todo'])
            expect('orchestrator queue order drains a stored urgent level before older medium',
                   drain_all('queue-urgent', [
                       queued('repo-owner:o/a', 'ses_medium', '2026-01-01T00:00:00Z',
                              level='medium', status='Todo', created='2026-01-01T00:00:00Z'),
                       queued('repo-owner:o/b', 'ses_urgent', '2026-01-01T00:10:00Z',
                              level='urgent', status='Todo', created='2026-01-01T00:10:00Z')]),
                   ['ses_urgent', 'ses_medium'])
            expect('orchestrator queue order drains a stored started flag before not started',
                   drain_all('queue-flag', [
                       queued('repo-owner:o/a', 'ses_not', '2026-01-01T00:00:00Z',
                              level='medium', created='2026-01-01T00:00:00Z', started=False),
                       queued('repo-owner:o/b', 'ses_yes', '2026-01-01T00:00:01Z',
                              level='medium', created='2026-01-01T00:00:01Z', started=True)]),
                   ['ses_yes', 'ses_not'])

            now = '2026-06-01T00:00:00Z'
            real_utc_now = orchestrator.utc_now
            orchestrator.utc_now = lambda: now
            try:
                def admit_behind(name, entries, behind_queue=True, rows=None,
                                 owner='repo-owner:o/n', lane='o/n'):
                    state_path = use(name, slots=10, per_owner=1)
                    orchestrator.save_state(state_path, {
                        'rows': rows if rows is not None else [],
                        'queue': entries, 'last_prune': None})
                    decision = orchestrator.admit(
                        pol(slots=10, per_owner=1), state_path,
                        request('ses_new', repository='o/n'), 'ses_new', owner, lane,
                        os.getpid(), measure=lambda p: 1000.0, behind_queue=behind_queue)
                    state = orchestrator.load_state(state_path)
                    return decision, [entry['owner'] for entry in state['queue']]

                behind = queued('repo-owner:o/q', 'ses_Q', '2026-01-01T00:00:00Z',
                                args_extra={'issue': 'o/r#5'}, level='urgent', status='Todo')
                expect('orchestrator queue order refuses a new request behind a queued ref',
                       admit_behind('queue-behind', [behind]),
                       ({'admitted': False, 'position': 2,
                         'reason': 'queued behind o/r#5'},
                        ['repo-owner:o/q', 'repo-owner:o/n']))
                lane_behind = queued('repo-owner:o/q', 'ses_Q', '2026-01-01T00:00:00Z',
                                     level='urgent', status='Todo')
                expect('orchestrator queue order refuses a new request behind a queued lane',
                       admit_behind('queue-behind-lane', [lane_behind]),
                       ({'admitted': False, 'position': 2,
                         'reason': 'queued behind lane'},
                        ['repo-owner:o/q', 'repo-owner:o/n']))
                expect('orchestrator queue order counts only queued owners under the cap',
                       admit_behind('queue-capped', [behind],
                                    rows=[row(os.getpid(), 'ses_seed', 'repo-owner:o/q')]),
                       ({'admitted': True}, ['repo-owner:o/q']))
                expect('orchestrator queue order admits when behind_queue is false',
                       admit_behind('queue-chosen', [behind], behind_queue=False),
                       ({'admitted': True}, ['repo-owner:o/q']))
                later = queued('repo-owner:o/q', 'ses_Q', '2026-07-01T00:00:00Z',
                               args_extra={'issue': 'o/r#5'}, level='medium', status='Todo')
                expect('orchestrator queue order admits ahead of a later queued entry',
                       admit_behind('queue-ahead', [later]),
                       ({'admitted': True}, ['repo-owner:o/q']))
            finally:
                orchestrator.utc_now = real_utc_now

            # A repo-owner start's admission owner is `repo-owner:<owner>/<repo>`, not the
            # launcher's owner string, so `per_owner` counts seats per repository.
            path = use('seat-queued', slots=10, per_owner=1)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed', 'repo-owner:o/r')],
                                           'queue': [], 'last_prune': None})
            code, refusal, recorded, out, err = recorded_start(
                'plan-review of o/r#9: do the thing', agent='repo-owner', repository='o/r')
            state = orchestrator.load_state(path)
            entry = state['queue'][0] if state['queue'] else {}
            stored = entry.get('args') or {}
            expect('orchestrator repo-owner start queues by repository',
                   (code, refusal, recorded, out, entry.get('owner'), entry.get('lane'),
                    stored.get('repository')),
                   (0, None, [],
                    'orchestrator: queued 1 (per_owner cap 1/1 for repo-owner:o/r)\n',
                    'repo-owner:o/r', 'o/r', 'o/r'))

            path = use('seat-clear', slots=10, per_owner=1)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed', 'none')],
                                           'queue': [], 'last_prune': None})
            code, refusal, recorded, out, err = recorded_start(
                'plan-review of o/r#9: do the thing', agent='repo-owner', repository='o/r')
            expect("orchestrator repo-owner start ignores the launcher's cap",
                   (refusal, len(recorded) > 0, 'queued' in out), (None, True, False))

            refused_review = ('not admitted (slots full 1/1); script/review_wait run queues a '
                              'plan or final reviewer, and any other is started again when a slot '
                              'is free')
            path = use('review-full', slots=1, per_owner=10)
            orchestrator.save_state(path, {'rows': [row(os.getpid(), 'ses_seed', 'other')],
                                           'queue': [], 'last_prune': None})
            code, refusal, recorded, out, err = recorded_start(
                'final o/r#9', agent=REVIEW_ROLE, model=FLASH)
            state = orchestrator.load_state(path)
            expect('a top-level reviewer at full slots is refused, not queued',
                   (code, refusal, recorded, out, state['queue'], len(state['rows'])),
                   (None, refused_review, [], '', [], 1))

            path = use('review-queued', slots=10, per_owner=10)
            passed_request = queued('repo-owner:o/q', 'ses_Q', requested='2020-01-01T00:00:00Z',
                                    args_extra={'issue': 'o/r#5'}, level='urgent',
                                    status='Todo', created='2020-01-01T00:00:00Z')
            orchestrator.save_state(path, {'rows': [], 'queue': [passed_request],
                                           'last_prune': None})
            code, refusal, recorded, out, err = recorded_start(
                'final o/r#9', agent=REVIEW_ROLE, model=FLASH)
            expect('a queued start does not hold a reviewer back',
                   (refusal, len(recorded) > 0, orchestrator.load_state(path)['queue']),
                   (None, True, [passed_request]))

            path = use('chosen-queue', slots=10, per_owner=10)
            earlier = queued('repo-owner:o/q', 'ses_Q', requested='2026-01-01T00:00:00Z',
                             args_extra={'issue': 'o/r#5'}, level='urgent', status='Todo',
                             created='2026-01-01T00:00:00Z')
            orchestrator.save_state(path, {'rows': [], 'queue': [earlier],
                                           'last_prune': None})
            code, refusal, recorded, out, err = recorded_start(
                'plan-review of o/r#9: do the thing')
            expect('a start without --chosen is refused behind the queue',
                   (code, refusal, recorded, out),
                   (0, None, [], 'orchestrator: queued 2 (queued behind o/r#5)\n'))
            orchestrator.save_state(path, {'rows': [], 'queue': [earlier],
                                           'last_prune': None})
            code, refusal, recorded, out, err = recorded_start(
                'plan-review of o/r#9: do the thing', chosen=True)
            expect('a start with --chosen is admitted behind the queue',
                   (refusal, len(recorded) > 0, orchestrator.load_state(path)['queue']),
                   (None, True, [earlier]))

            def status_of(path):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = main(['opencode_junior', 'status'])
                return code, out.getvalue().split('\n'), err.getvalue()

            def review_lines(lines):
                return [line for line in lines
                        if line.startswith(('reviews waiting ', 'review ', 'hand-offs waiting '))]

            def review_entry(number, **fields):
                value = {'pull_request': f'o/r#{number}', 'owner': f'owner{number}',
                         'requested': '2026-01-01T00:00:00Z',
                         'queued': '2026-01-01T00:00:00Z', 'accepted': True, 'pid': None,
                         'held': None, 'timeout': 3000, 'failures': 0,
                         'brief': 'THE BRIEF TEXT'}
                value.update(fields)
                return value

            saved_cache = os.environ.get('XDG_CACHE_HOME')
            os.environ['XDG_CACHE_HOME'] = os.path.join(work, 'status-cache')
            try:
                path = use('status-reviews', slots=10, per_owner=10)
                code, lines, err = status_of(path)
                expect('status counts no reviews and no hand-offs',
                       (code, review_lines(lines)),
                       (0, ['reviews waiting 0', 'hand-offs waiting 0']))

                running = review_entry(1, pid=os.getpid(), held=orchestrator.utc_now())
                orchestrator.save_state(path, {'rows': [], 'queue': [], 'last_prune': None,
                                               'reviews': [running,
                                                           review_entry(2, failures=1)]})
                with open(path, 'rb') as f:
                    before_bytes = f.read()
                code, lines, err = status_of(path)
                with open(path, 'rb') as f:
                    after_bytes = f.read()
                expect('status lists the reviews, the waiting one first, without the brief',
                       (code, review_lines(lines), 'THE BRIEF TEXT' in '\n'.join(lines),
                        after_bytes == before_bytes),
                       (0, ['reviews waiting 1',
                            'review o/r#2 state=waiting owner=owner2 '
                            'requested=2026-01-01T00:00:00Z failures=1',
                            'review o/r#1 state=running owner=owner1 '
                            'requested=2026-01-01T00:00:00Z failures=0',
                            'hand-offs waiting 0'], False, True))

                damaged = review_entry(3, queued=None)
                del damaged['owner']
                orchestrator.save_state(path, {'rows': [], 'queue': [], 'last_prune': None,
                                               'reviews': [damaged, review_entry(2)]})
                code, lines, err = status_of(path)
                expect('status prints a damaged review beside a good one',
                       (code, [line.split(' requested=')[0] for line in review_lines(lines)
                               if line.startswith('review ')]),
                       (0, ['review o/r#2 state=waiting owner=owner2',
                            'review o/r#3 state=waiting owner=None']))

                orchestrator.save_state(path, {'rows': [], 'queue': [], 'last_prune': None,
                                               'reviews': {}})
                code, lines, err = status_of(path)
                expect('status refuses reviews that are no list',
                       (code, err.split('\n')[0]),
                       (1, "opencode_junior: the state's reviews are not a list of objects"))

                orchestrator.save_state(path, {'rows': [], 'queue': [], 'last_prune': None})
                waiting_hand, taken_hand = 'ses_' + 'c' * 26, 'ses_' + 'd' * 26
                for hand in (waiting_hand, taken_hand):
                    write_hand_off(hand, {'session': hand, 'text': session_path(hand, HAND_OFF_TEXT),
                                          'requested': '2026-01-01T00:00:00Z'}, 'x')
                os.rename(session_path(taken_hand, HAND_OFF),
                          session_path(taken_hand, HAND_OFF_STARTING))
                code, lines, err = status_of(path)
                expect('status counts the hand-off that waits, not the one starting',
                       (code, review_lines(lines)[-1],
                        [line.split(' owner=')[0] for line in lines
                         if line.startswith(('hand-off ', 'hand-off-starting '))]),
                       (0, 'hand-offs waiting 1',
                        [f'hand-off {waiting_hand}', f'hand-off-starting {taken_hand}']))
            finally:
                if saved_cache is None:
                    os.environ.pop('XDG_CACHE_HOME', None)
                else:
                    os.environ['XDG_CACHE_HOME'] = saved_cache

            carried = queued_start({'args': request('ses_q', repository='o/r', chosen=True)})
            expect('queued start carries the repository',
                   (carried.repository, carried.chosen), ('o/r', True))

            seat_session = 'ses_' + 'b' * 26
            seat_state = {'session': seat_session, 'owner': 'opencode@h/' + seat_session,
                          'worktree': '/w', 'branch': 'lane/x', 'pull_request': None,
                          'repository': 'o/r', 'model': FLASH, 'base': '1111111', 'runs': 1,
                          'status': 'ended', 'launcher_pid': 1,
                          'started': '2026-12-19T00:00:00Z', 'ended': '2026-12-19T01:00:00Z',
                          'exit': 0,
                          'summary': ('session ' + seat_session + '\nexit 0\nlog /l.jsonl\n\n'
                                      'From: x · To: y\nA seat report.\n')}
            lines = return_brief(seat_state, '2222222').split('\n')
            expect('repo-owner return brief',
                   (lines[0], 'Repository: https://github.com/o/r' in lines,
                    any(line.startswith('Pull request:') for line in lines),
                    any(line.startswith('Seat: session') for line in lines),
                    "The seat's last message:" in lines,
                    lines[-2] if lines[-1] == '' else lines[-1]),
                   (f'repo-owner {seat_session} succeeded o/r', True, False, True, True,
                    SEAT_INSTRUCTION.format(repository='o/r')))
            failed = return_brief(dict(seat_state, exit=1), '2222222').split('\n')
            expect('repo-owner return brief failed', failed[0],
                   f'repo-owner {seat_session} failed o/r')
            old_seat = {key: value for key, value in seat_state.items()
                        if key != 'repository'}
            old_seat.update({'seat': None, 'pull_request': 'o/r#1', 'status': 'ended',
                             'exit': 0,
                             'summary': ('session ' + seat_session +
                                         '\nexit 0\nlog /l.jsonl\n\n'
                                         'Outcome: done\nA report.\n')})
            expect('return brief reads an old null seat key',
                   return_brief(old_seat, '2222222').split('\n')[0],
                   f'junior {seat_session} done o/r#1')

            s = 'ses_' + '1' * 26
            state = {'session': s, 'agent': 'junior-engineer', 'pull_request': 'o/r#7',
                     'status': 'ended', 'exit': 0,
                     'summary': 'head\n\nOutcome: done\nResult: merged the fix '
                                'https://github.com/o/r/pull/7\nWAITING junior s2 on o/r#7'}
            expect('result line junior', line_report(state),
                   f'junior-engineer {s} done o/r#7 exit=0 · merged the fix '
                   'https://github.com/o/r/pull/7\nWAITING junior s2 on o/r#7\n')
            state = {'session': s, 'agent': 'repo-owner', 'repository': 'o/r',
                     'status': 'ended', 'exit': 1,
                     'summary': 'head\n\nFrom: a · To: b\nA report.\n'}
            expect('result line seat', result_line(state),
                   f'repo-owner {s} failed o/r exit=1 · From: a · To: b')
            state = {'session': s, 'agent': 'shepherd', 'status': 'ended', 'exit': 0,
                     'summary': 'head\n\nFrom: a · To: b\nResult: open 12, armed 3\n'
                                'ORCHESTRATOR https://github.com/o/r/pull/9 a credential'}
            expect('result line other role', line_report(state),
                   f'shepherd {s} ended - exit=0 · open 12, armed 3\n'
                   'ORCHESTRATOR https://github.com/o/r/pull/9 a credential\n')
            state = {'session': s, 'pull_request': 'o/r#7', 'status': 'ended',
                     'exit': 'launcher gone', 'summary': None}
            expect('result line empty', result_line(state),
                   f'junior-engineer {s} failed o/r#7 exit=launcher gone · (no message)')
            state = {'session': s, 'agent': 'junior-engineer', 'pull_request': 'o/r#7',
                     'status': 'ended', 'exit': 0,
                     'summary': 'head\n\nOutcome: done\nPushed abc123.'}
            expect('result line skips the outcome', result_line(state),
                   f'junior-engineer {s} done o/r#7 exit=0 · Pushed abc123.')
            long_state = {'session': s, 'agent': 'junior-engineer',
                          'pull_request': 'o/r#7', 'status': 'ended', 'exit': 0,
                          'summary': 'head\n\nOutcome: done\nResult: ' + 'x' * 500}
            line = result_line(long_state)
            waiting = 'WAITING ' + 'y' * 292
            passed_state = {'session': s, 'agent': 'shepherd', 'status': 'ended', 'exit': 0,
                            'summary': 'head\n\n' + waiting}
            passed = passed_lines(passed_state)
            expect('result line cut',
                   (len(line), line.endswith('...'),
                    len(passed[0]) if passed else None,
                    passed[0].endswith('...') if passed else None),
                   (200, True, 200, True))
            state = {'session': s, 'agent': 'junior-engineer', 'pull_request': 'o/r#7',
                     'status': 'ended', 'exit': 0,
                     'summary': 'head\n\nOutcome: done\nResult:   a\t b'}
            expect('result line collapses whitespace',
                   result_line(state).split(' · ', 1)[1], 'a b')
            url = 'https://github.com/nifeos/agent_workflow/pull/321'
            url_state = {'session': 'ses_0123456789abcdefghijklmnop',
                         'agent': 'senior-engineer',
                         'pull_request': 'nifeos/agent_workflow#321', 'status': 'ended',
                         'exit': 0,
                         'summary': 'head\n\nOutcome: done\nResult: ready, gates green ' + url}
            line = result_line(url_state)
            expect('result line keeps the URL',
                   (len(line) <= 200, line.endswith(url)), (True, True))
            failed = {'session': s, 'agent': 'junior-engineer', 'pull_request': 'o/r#7',
                      'status': 'ended', 'exit': 1,
                      'summary': 'session ' + s + '\nexit 1\nlog /l.jsonl\n'
                                  'error ProviderAuthError: key rejected\n\n'}
            expect('result line failed run',
                   (result_line(failed),
                    result_line(dict(failed, summary='exit 1\nlog /l.jsonl\n'))),
                   (f'junior-engineer {s} failed o/r#7 exit=1 · '
                    'error ProviderAuthError: key rejected',
                    f'junior-engineer {s} failed o/r#7 exit=1 · log /l.jsonl'))

            seat_s = 'ses_' + '3' * 26
            watch_s = 'ses_' + '4' * 26
            ledger_s = 'ses_' + '2' * 26
            write_state(session_path(seat_s, '.json'),
                        {'session': seat_s, 'agent': 'repo-owner', 'repository': 'o/r',
                         'status': 'running'})
            write_state(session_path(watch_s, '.json'),
                        {'session': watch_s, 'agent': 'shepherd', 'pull_request': 'o/r#7',
                         'status': 'running'})
            ids.mint(ledger, None, 'opencode', handle=ledger_s, model=FLASH,
                     agent_type='shepherd')
            dead = subprocess.Popen(['true'])
            dead.wait()
            path = use('row-fields', slots=10, per_owner=10)
            orchestrator.save_state(path, {
                'rows': [row(os.getpid(), seat_s, 'none', 'lane', '/w/seat'),
                         row(os.getpid(), watch_s, 'none', 'lane', '/w/watch'),
                         row(dead.pid, ledger_s, 'none', 'lane', '/w/ledger')],
                'queue': [], 'last_prune': None})
            out = io.StringIO()
            try:
                orchestrator.credit_state = lambda *a, **k: (None, 0.0)
                with contextlib.redirect_stdout(out):
                    run_status(None)
            finally:
                orchestrator.credit_state = real_credit
            rows_out = [line for line in out.getvalue().split('\n') if line.startswith('row ')]
            expect('status row fields',
                   (any(f'row {seat_s} ' in line
                        and 'agent=repo-owner target=o/r alive=yes' in line
                        for line in rows_out),
                    any(f'row {watch_s} ' in line
                        and 'agent=shepherd target=o/r#7 alive=yes' in line
                        for line in rows_out),
                    any(f'row {ledger_s} ' in line
                        and 'agent=shepherd target=- alive=no' in line
                        for line in rows_out)),
                   (True, True, True))

            os.environ['OPENCODE_JUNIOR_LAUNCHED'] = '1'
            expect('orchestrator refuses a marked start',
                   failure_of(lambda: parse(['start', '/w', 'b', '--parent', 'none'])),
                   'start is refused inside a lane session: a session the launcher started '
                   'cannot start another')
            expect('orchestrator refuses a marked drain', failure_of(lambda: parse(['drain'])),
                   'drain is refused inside a lane session: a session the launcher started '
                   'cannot start another')
            expect('orchestrator refuses a marked continue',
                   failure_of(lambda: parse(['continue', '/w', 'ses_x', 'm'])),
                   'continue is refused inside a lane session: a session the launcher started '
                   'cannot run another')
            os.environ.pop('OPENCODE_JUNIOR_LAUNCHED', None)
            ours = 'ses_' + '9' * 26
            ids.mint(ledger, None, 'opencode', handle=ours, model=FLASH, agent_type=AGENT)
            os.environ['OPENCODE_SESSION_ID'] = ours
            expect('orchestrator refuses a start in a launcher-started session',
                   failure_of(lambda: parse(['start', '/w', 'b', '--parent', 'none'])),
                   'start is refused inside a lane session: a session the launcher started '
                   'cannot start another')
            expect('orchestrator refuses a detach in a launcher-started session',
                   (failure_of(lambda: parse(['continue', '/w', 'ses_x', 'm', '--detach']))
                    or '').startswith('--detach is refused inside a lane session:'), True)
            os.environ['OPENCODE_SESSION_ID'] = 'ses_' + 'a' * 26
            expect('orchestrator allows a start in a top-level session',
                   parse(['start', '/w', 'b', '--parent', 'none'])[0], 'start')
            expect('orchestrator allows a detach in a top-level session',
                   parse(['continue', '/w', 'ses_x', 'm', '--detach'])[0], 'continue')
            os.environ.pop('OPENCODE_SESSION_ID', None)
            expect('orchestrator parse accepts drain and status',
                   (parse(['drain'])[0], parse(['status'])[0]), ('drain', 'status'))
            expect('orchestrator parse refuses drain arguments',
                   failure_of(lambda: parse(['drain', 'x'])), 'drain takes no arguments')
            expect('orchestrator parse refuses status arguments',
                   failure_of(lambda: parse(['status', '--timeout', '5'])),
                   'bad option --timeout')
            expect('parse line',
                   (parse(['wait', 's', '--line'])[1].line,
                    failure_of(lambda: parse(['start', 'w', 'b', '--line', '--detach'])),
                    failure_of(lambda: parse(['drain', '--line']))),
                   (True, '--line needs a foreground run', 'bad option --line'))
            before = len(ids.read_rows(ledger))
            os.environ['OPENCODE_JUNIOR_LAUNCHED'] = '1'
            out, err = io.StringIO(), io.StringIO()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = main(['opencode_junior', 'start', tree, brief, '--parent', 'none'])
            finally:
                os.environ.pop('OPENCODE_JUNIOR_LAUNCHED', None)
            expect('orchestrator a marked start mints nothing and starts nothing',
                   (code, 'opencode_junior: start is refused inside a lane session' in
                    err.getvalue(), len(ids.read_rows(ledger)) - before), (1, True, 0))

            # The fleet's gate: a paused fleet refuses every start before it reads or renames a
            # file, reads the credit or mints an agent, and leaves the commands that start nothing
            # alone.
            paused_brief = os.path.join(work, 'paused-brief.md')
            with open(paused_brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: do the thing')

            def gate_args(**fields):
                class Start:
                    pass
                args = Start()
                args.worktree = fields.get('worktree', work)
                args.brief = fields.get('brief', paused_brief)
                args.model = fields.get('model')
                args.title = fields.get('title')
                args.timeout = fields.get('timeout', 5)
                args.session = fields.get('session')
                args.message = fields.get('message', paused_brief)
                args.detach = fields.get('detach', False)
                args.pull_request = fields.get('pull_request')
                args.repository = fields.get('repository')
                args.issue = fields.get('issue')
                args.seat_session = fields.get('seat_session')
                args.reviewer_of = fields.get('reviewer_of')
                args.line = fields.get('line', False)
                args.parent = fields.get('parent', 'none')
                args.agent = fields.get('agent')
                args.handed_off = fields.get('handed_off', False)
                return args

            def gate_refusal(thunk):
                """`(class, message)` of the refusal `thunk` raises, with its output kept out."""
                try:
                    with contextlib.redirect_stdout(io.StringIO()), \
                            contextlib.redirect_stderr(io.StringIO()):
                        thunk()
                except Refusal as exc:
                    return 'Refusal', str(exc)
                except Failure as exc:
                    return 'Failure', str(exc)
                return 'none', None

            def gate_refused(thunk):
                """The refusal of `thunk`, the processes it started and whether it read credit."""
                started = []
                credit = {'read': False}

                class Recorder:
                    def __init__(self, command, **kwargs):
                        started.append(command)
                        self.pid = 0
                        self.returncode = 0

                    def wait(self, timeout=None):
                        return 0

                def counted(*args, **kwargs):
                    credit['read'] = True
                    return (None, 0.0)

                real = (subprocess.Popen, orchestrator.credit_state, globals()['find_binary'],
                        globals()['export_session'], globals()['kill_tree'])
                subprocess.Popen, orchestrator.credit_state = Recorder, counted
                globals()['find_binary'] = lambda: 'opencode'
                globals()['export_session'] = lambda *args: None
                globals()['kill_tree'] = lambda *args, **kwargs: None
                try:
                    kind, message = gate_refusal(thunk)
                finally:
                    (subprocess.Popen, orchestrator.credit_state, globals()['find_binary'],
                     globals()['export_session'], globals()['kill_tree']) = real
                return kind, message, started, credit['read']

            def gate_close(word):
                """Close or open the gate through the orchestrator module, and return its time."""
                return orchestrator.set_gate(word)[1]

            def paused_message(since):
                return (f'the fleet is paused since {since}; a person runs '
                        f'script/orchestrator start')

            path = use('paused-start', slots=10, per_owner=10)
            since = gate_close(orchestrator.PAUSED)
            before = len(ids.read_rows(ledger))
            kind, message, started, credit = gate_refused(lambda: run_start(gate_args()))
            state = orchestrator.load_state(path)
            expect('paused refuses a start',
                   (kind, (message or '').startswith('the fleet is paused since'),
                    message == paused_message(since), started, credit, state['queue'],
                    state['rows'], len(ids.read_rows(ledger)) - before),
                   ('Refusal', True, True, [], False, [], [], 0))

            path = use('paused-seat', slots=10, per_owner=10)
            since = gate_close(orchestrator.PAUSED)
            seat = gate_refused(lambda: run_start(gate_args(
                issue='o/r#9', agent='senior-engineer', detach=True,
                seat_session='ses_' + '7' * 26)))
            nested = gate_refused(lambda: run_start(gate_args(
                agent=REVIEW_ROLE, parent='none', reviewer_of='ses_' + '8' * 26)))
            expect('paused refuses a seat lane and a nested reviewer',
                   ([(case[0], case[1] == paused_message(since), case[2], case[3])
                     for case in (seat, nested)],
                    orchestrator.load_state(path)['queue']),
                   ([('Refusal', True, [], False)] * 2, []))

            path = use('paused-claude', slots=10, per_owner=10)
            since = gate_close(orchestrator.PAUSED)
            kind, message, started, credit = gate_refused(lambda: run_start(gate_args(
                agent=REVIEW_ROLE, model=CLAUDE_OPUS, parent='none')))
            expect('paused refuses a Claude Code reviewer',
                   (kind, message == paused_message(since), started, credit),
                   ('Refusal', True, [], False))

            path = use('paused-continue', slots=10, per_owner=10)
            since = gate_close(orchestrator.PAUSED)
            paused_session = 'ses_' + '6' * 26
            write_state(session_path(paused_session, '.json'),
                        {'session': paused_session, 'pull_request': 'o/r#7', 'status': 'ended',
                         'runs': 1, 'model': FLASH})
            with open(session_path(paused_session, '.json'), 'rb') as f:
                before_bytes = f.read()
            continuing = [gate_refused(lambda: run_continue(gate_args(
                              session=paused_session, message=paused_brief))),
                          gate_refused(lambda: run_continue(gate_args(
                              session=paused_session, message=paused_brief, detach=True)))]
            with open(session_path(paused_session, '.json'), 'rb') as f:
                after_bytes = f.read()
            expect('paused refuses continue',
                   ([(case[0], case[1] == paused_message(since), case[2], case[3])
                     for case in continuing], after_bytes == before_bytes),
                   ([('Refusal', True, [], False)] * 2, True))

            path = use('paused-drain', slots=10, per_owner=10)
            orchestrator.save_state(path, {
                'rows': [],
                'queue': [{'requested': '2026-01-01T00:00:00Z', 'owner': 'none',
                           'lane': 'lane',
                           'args': request('ses_' + '5' * 26, worktree=work,
                                           brief=paused_brief)}],
                'last_prune': None})
            since = gate_close(orchestrator.PAUSED)
            kind, message, started, credit = gate_refused(lambda: run_drain(None))
            state = orchestrator.load_state(path)
            expect('paused refuses drain',
                   (kind, message == paused_message(since), started, credit,
                    [entry.get('args', {}).get('session') for entry in state['queue']],
                    state['rows']),
                   ('Refusal', True, [], False, ['ses_' + '5' * 26], []))

            path = use('gate-closes', slots=10, per_owner=10)
            orchestrator.save_state(path, {'rows': [], 'queue': [], 'last_prune': None})
            since = gate_close(orchestrator.PAUSED)
            real_refuse_gate = globals()['refuse_gate']
            globals()['refuse_gate'] = lambda: None
            try:
                admitted = gate_refusal(lambda: run_start(gate_args()))
                drained = gate_refusal(lambda: run_drain(None))
            finally:
                globals()['refuse_gate'] = real_refuse_gate
            state = orchestrator.load_state(path)
            expect('gate closes before admission',
                   ([case for case in (admitted, drained)], state['rows'], state['queue']),
                   ([('Refusal', paused_message(since))] * 2, [], []))

            path = use('started-again', slots=10, per_owner=10)
            gate_close(orchestrator.PAUSED)
            gate_close(orchestrator.STARTED)
            before = len(ids.read_rows(ledger))
            code, said, started, out, err = called(lambda: run_start(gate_args()))
            state = orchestrator.load_state(path)
            expect('started again allows a start',
                   (said, len(started), len(ids.read_rows(ledger)) - before,
                    state['queue'], state['rows']),
                   (None, 1, 1, [], []))

            path = use('paused-leaves', slots=10, per_owner=10)
            gate_close(orchestrator.PAUSED)
            waited_session = 'ses_' + '9' * 26
            write_state(session_path(waited_session, '.json'),
                        {'session': waited_session, 'agent': AGENT, 'pull_request': 'o/r#7',
                         'worktree': work, 'status': 'ended', 'exit': 0, 'runs': 1,
                         'summary': 'session x\nexit 0\nlog /l.jsonl\n\nOutcome: done\n'
                                    'Report.\n'})
            waited = io.StringIO()
            with contextlib.redirect_stdout(waited), contextlib.redirect_stderr(io.StringIO()):
                waited_code = run_wait(gate_args(session=waited_session, timeout=0, line=True))
            text = io.StringIO()
            try:
                orchestrator.credit_state = credit_forbidden
                with contextlib.redirect_stdout(text), \
                        contextlib.redirect_stderr(io.StringIO()):
                    status_code = run_status(parse(['status', '--line'])[1], count=lambda: 2)
            finally:
                orchestrator.credit_state = real_credit
            before = len(ids.read_rows(ledger))
            minted = io.StringIO()
            with contextlib.redirect_stdout(minted), contextlib.redirect_stderr(io.StringIO()):
                mint_code = run_mint(gate_args(parent='none'))
            mint_lines = minted.getvalue().split('\n')
            expect('paused leaves wait, status, mint, hand-off and withdraw',
                   (waited_code, waited.getvalue().split('\n')[0], status_code, text.getvalue(),
                    mint_code, mint_lines[0].startswith('session ses_'),
                    mint_lines[1].startswith('agent '), mint_lines[2].startswith('owner '),
                    len(ids.read_rows(ledger)) - before),
                   (0, f'junior-engineer {waited_session} done o/r#7 exit=0 \u00b7 Report.', 0,
                    'slots 0/10 \u00b7 launchable 2 \u00b7 queued 0\n',
                    0, True, True, True, 1))

            # The cap on unfinished pull requests.
            gh_calls = []

            def unfinished(count, fail=None, reason='gh: no', author=('User', 'm'), body='',
                           issue=''):
                """Answer `gh_read` with one member and `count` lane pull requests by `author`
                whose body ends `body`, and an issue of body `issue` by the member, labelled an
                escaped defect; fail a call that holds `fail`."""
                def gh(*words):
                    gh_calls.append(words)
                    if (len(words) == 2 and words[0] == 'api' and words[1].startswith('repos/')
                            and len(words[1].split('/')) == 3):
                        return json.dumps({'private': False})
                    if fail is not None and fail in ' '.join(words):
                        raise Failure(reason)
                    if (len(words) == 4 and words[:3] == ('api', '--paginate', '--slurp')
                            and words[3].startswith('repos/')):
                        match = re.fullmatch(
                            r'repos/([^/]+/[^/]+)/issues/([0-9]+)/comments\?per_page=100',
                            words[3])
                        if match:
                            target = f'{match.group(1)}#{int(match.group(2))}'
                            return json.dumps([[{
                                'id': 1,
                                'body': fleet_claim.claim_text(
                                    'issue', target, fleet_owner.local_fleet()),
                                'created_at': utc_clock().strftime(fleet_claim.TIME_FORMAT),
                                'user': {'login': 'm', 'type': 'User'}}]])
                    if words[1] == '--paginate':
                        return 'm\n'
                    nodes = [{'number': n, 'body': '**Lane:** x\n' + body,
                              'author': {'__typename': author[0], 'login': author[1]},
                              'repository': {'nameWithOwner': 'o/r'}, 'labels': {'nodes': []},
                              'closingIssuesReferences': {'nodes': []}} for n in range(count)]
                    data = {'search': {'issueCount': count, 'nodes': nodes,
                                       'pageInfo': {'hasNextPage': False, 'endCursor': None}}}
                    if any(word.startswith('number=') for word in words):
                        data['repository'] = {'issue': {
                            'body': issue, 'author': {'__typename': 'User', 'login': 'm'},
                            'labels': {'nodes': [{'name': 'escaped-defect'}]}}}
                    return json.dumps({'data': data})

                gh_calls.clear()
                globals()['gh_read'] = gh

            def capped(name, limit, exempt=(), slots=10):
                return use(name, slots=slots, per_owner=10,
                           cap='unfinished_limit = %d\nunfinished_exempt = %s\n'
                               % (limit, json.dumps(list(exempt))))

            def lane_args(**fields):
                return gate_args(**{'agent': 'senior-engineer', **fields})

            entry_sessions = itertools.count(0xcab000)

            def entry(number, **extra):
                lane = extra.get('issue') or 'lane'
                return {'requested': f'2026-01-01T00:00:0{number}Z', 'owner': 'none',
                        'lane': lane,
                        'args': request(f'ses_{next(entry_sessions):026x}', worktree=work,
                                        brief=paused_brief, agent='senior-engineer', **extra)}

            def queue_of(path, *entries):
                orchestrator.save_state(path, {'rows': [], 'queue': list(entries),
                                               'last_prune': None})

            def left(path):
                state = orchestrator.load_state(path)
                return len(state['rows']), len(state['queue'])

            def over(count, issue, limit=1):
                return (f'{count} unfinished pull requests, limit {limit}: no new lane for '
                        f'{issue}')

            def line_of(*said):
                return 'opencode_junior: ' + over(*said) + '\n'

            def drained():
                code, refusal, recorded, out, err = called(lambda: run_drain(None))
                return code, refusal, len(recorded), out, err

            real_gh_read, real_detach, real_git_out = gh_read, detach, git_out
            try:
                path = capped('cap-full', 1)
                unfinished(1)
                before = len(ids.read_rows(ledger))
                code, refusal, recorded, out, err = called(lambda: main(
                    ['opencode_junior', 'start', work, paused_brief, '--agent', 'senior-engineer',
                     '--parent', 'none', '--issue', 'o/r#7']))
                expect('cap 1 at the limit a new issue is refused and nothing is left',
                       (code, err, out, recorded, left(path),
                        len(ids.read_rows(ledger)) - before),
                       (2, line_of(1, 'o/r#7'), '', [], (0, 0), 0))
                capped('cap-under', 2)
                unfinished(1)
                code, refusal, recorded, out, err = called(
                    lambda: run_start(lane_args(issue='o/r#7')))
                expect('cap 2 one under the limit it starts', (refusal, len(recorded)), (None, 1))

                path = capped('cap-unchecked', 0)
                unfinished(0, fail='api')
                globals()['detach'] = lambda *a, **_again: 0
                globals()['git_out'] = lambda *a: 'x'
                lane_tree = os.path.join(work, 'lane-tree')
                os.mkdir(lane_tree)
                said = [called(lambda: run_start(gate_args(**fields)))[1] for fields in (
                    {'agent': REVIEW_ROLE},
                    {'handed_off': True, 'pull_request': 'o/r#3'},
                    {'agent': 'senior-engineer', 'pull_request': 'o/r#3', 'detach': True},
                    {'agent': 'lane', 'pull_request': 'o/r#3', 'worktree': lane_tree},
                    {'agent': SEAT_ROLE, 'repository': 'o/r'},
                    {'agent': SWEEP_ROLE, 'detach': True})]
                globals()['detach'], globals()['git_out'] = real_detach, real_git_out
                queue_of(path, entry(1, pull_request='o/r#3'))
                said.append(drained()[1])
                expect('cap 3 only a new lane is checked', (said, gh_calls),
                       ([None] * 7, [('api', 'repos/o/r')] * 3))

                capped('cap-exempt', 0, exempt=('O/r#7', 'o/Whole'))
                unfinished(0, fail='api')
                said = [called(lambda: run_start(lane_args(issue=issue)))[1]
                        for issue in ('o/r#7', 'o/whole#1')]
                calls = list(gh_calls)
                unfinished(0)
                said.append(called(lambda: run_start(lane_args(issue='o/r#8')))[1])
                expect('cap 4 an exempt issue starts and reads nothing', (said, calls),
                       ([None, None, over(0, 'o/r#8', limit=0)],
                        [('api', 'repos/o/r'), ('api', 'repos/o/whole')]))

                capped('cap-unreadable', 1)
                said = []
                for fail, reason in (('graphql', 'gh:\n  no ' + 'x' * 300), ('orgs/', 'gh: no')):
                    unfinished(0, fail=fail, reason=reason)
                    said.append(called(lambda: run_start(lane_args(issue='o/r#7')))[1])
                cannot = 'cannot count the unfinished pull requests (%s), limit 1: no new lane for '
                expect('cap 9 an unreadable count refuses a new lane', said,
                       [cannot % ('gh: no ' + 'x' * 193) + 'o/r#7', cannot % 'gh: no' + 'o/r#7'])
                expect('cap 9 a start that names no issue',
                       called(lambda: run_start(lane_args()))[1],
                       cannot % 'gh: no' + 'a start that names no issue')

                capped('cap-author', 1)
                said = []
                for fields in ({'author': ('Bot', 'nifeos-agents')},
                               {'author': ('User', 'nifeos-agents')},
                               {'body': 'Blocked-by: #7'}, {'issue': 'Severity: high'}):
                    unfinished(1, **fields)
                    said.append(called(lambda: run_start(lane_args(issue='o/r#7')))[1])
                expect('cap 8 the App is trusted and a user of its login is not; the real '
                       'blocker and severity readers', said, [over(1, 'o/r#7'), None, None, None])

                path = capped('cap-head', 1)
                unfinished(1)
                first = entry(1, issue='o/r#7')
                first['status'] = 'In progress'
                queue_of(path, first, entry(2, pull_request='o/r#3', detach=True))
                started = []
                globals()['detach'] = lambda path, state, work, **_again: (
                    started.append(state) or 0)
                globals()['git_out'] = lambda *a: 'x'
                code, refusal, _processes, out, err = drained()
                globals()['detach'], globals()['git_out'] = real_detach, real_git_out
                dropped = 'opencode_junior: dropped the queued start of o/r#7: ' + over(1, 'o/r#7')
                expect('cap 11 a capped entry is dropped and the next one starts',
                       (code, refusal, [one['pull_request'] for one in started], err,
                        orchestrator.load_state(path)['queue'],
                        [r['session'] for r in orchestrator.load_state(path)['rows']]
                        == [one['session'] for one in started]),
                       (0, None, ['o/r#3'], dropped + '\n', [], True))
                queue_of(path, entry(1, issue='o/r#7'))
                code, refusal, started, out, err = drained()
                expect('cap 12 a capped entry alone leaves the queue empty',
                       (code, out, started, left(path)),
                       (0, 'orchestrator: queue empty\n', 0, (0, 0)))
                broken = entry(1, pull_request='o/r#3')
                broken['args']['brief'] = os.path.join(work, 'no-such-brief')
                queue_of(path, broken)
                code, refusal, started, out, err = drained()
                expect('cap 12 another failure still ends the drain',
                       (code, 'brief' in str(refusal), out, left(path)), (None, True, '', (0, 0)))

                path = capped('cap-queued', 1, slots=1)
                seeded = {'rows': [row(os.getpid(), 'ses_seed')], 'queue': [], 'last_prune': None}
                orchestrator.save_state(path, seeded)
                unfinished(0)
                queued = called(lambda: run_start(lane_args(issue='o/r#7')))
                refused = called(lambda: run_start(lane_args(
                    issue='o/r#8', detach=True, seat_session='ses_' + '7' * 26)))
                expect('cap 18 only a seat lane is never queued',
                       (queued[1], queued[3], refused[1], left(path)),
                       (None, 'orchestrator: queued 1 (slots full 1/1)\n',
                        'not admitted (slots full 1/1); a seat lane is never queued', (1, 1)))
                state = orchestrator.load_state(path)
                state['rows'] = []
                orchestrator.save_state(path, state)
                unfinished(1)
                code, refusal, started, out, err = drained()
                expect('cap 13 a queued start is checked again when drain lets it go',
                       (code, started, over(1, 'o/r#7') in err, left(path)),
                       (0, 0, True, (0, 0)))

                path = capped('cap-queued-named', 0, slots=1)
                orchestrator.save_state(path, seeded)
                unfinished(0, fail='api')
                globals()['detach'] = lambda path, state, work, **_again: (
                    started.append(state) or 0)
                globals()['git_out'] = lambda *a: 'x'
                queued = called(lambda: run_start(lane_args(pull_request='o/r#3', detach=True)))
                state = orchestrator.load_state(path)
                state['rows'] = []
                orchestrator.save_state(path, state)
                started = []
                code, refusal, _processes, out, err = drained()
                globals()['detach'], globals()['git_out'] = real_detach, real_git_out
                expect('cap 19 a senior queued for a pull request keeps its exemption',
                       (queued[1], queued[3], code, refusal,
                        [one['pull_request'] for one in started], err, gh_calls,
                        orchestrator.load_state(path)['queue']),
                       (None, 'orchestrator: queued 1 (slots full 1/1)\n', 0, None, ['o/r#3'], '',
                        [('api', 'repos/o/r')] * 2, []))

                path = capped('cap-named', 1, exempt=('o/r#7',))
                unfinished(1)
                direct = [called(lambda: run_start(lane_args(issue=issue)))[1]
                          for issue in ('o/r#7', 'o/r#8')]
                queue_of(path, entry(1, issue='o/r#7'))
                first_drain = drained()
                queue_of(path, entry(2, issue='o/r#8'))
                expect('cap 17 the named issue is the one checked, direct and drained',
                       (direct, first_drain[1:3], over(1, 'o/r#8') in drained()[4]),
                       ([None, over(1, 'o/r#8')], (None, 1), True))

                def parsed(agent, *words):
                    try:
                        ns = parse(['start', work, paused_brief, '--agent', agent, '--parent',
                                    'none', *words])[1]
                    except Failure as err:
                        return str(err)
                    return ns.seat_session

                by_role = {agent: (parsed(agent, '--pull-request', 'o/r#1'),
                                   parsed(agent, '--issue', 'o/r#7'))
                           for agent in ('senior-engineer', 'lane', AGENT, SEAT_ROLE)}
                refusals = ('--pull-request needs --detach',
                            '--issue needs --agent senior-engineer or --agent lane')
                expect('cap 16 a lane role may name its target in the foreground', by_role,
                       {'senior-engineer': (None, None), 'lane': (None, None),
                        AGENT: refusals, SEAT_ROLE: refusals})

                path = capped('cap-kept', 24, exempt=('o/r',))
                kept = os.path.join(os.path.dirname(path), 'unfinished.json')
                unfinished(0, fail='api')

                def shown():
                    return [line for line in status_of(path)[1]
                            if line.startswith('unfinished ')]

                absent = shown()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(kept, 'w', encoding='utf-8') as f:
                    f.write('{"count": true, "read": "2026-12-22T20:00:00Z"}')
                unread = 'unfinished unread/24 read=none exempt=["o/r"]'
                expect('cap 15 status with no kept count reads nothing',
                       (absent, shown(), gh_calls), ([unread], [unread], []))
                capped('cap-kept', 24)
                unfinished(2)
                called(lambda: run_start(lane_args(issue='o/r#7')))
                with open(kept, 'rb') as f:
                    before_bytes = f.read()
                unfinished(0, fail='api')
                called(lambda: run_start(lane_args(issue='o/r#7')))
                with open(kept, 'rb') as f:
                    after_bytes = f.read()
                line = shown()[0]
                expect('cap 15 the count that was read is kept and an unreadable one is not',
                       (line.startswith('unfinished 2/24 read=2'), line.endswith(' exempt=[]'),
                        after_bytes == before_bytes, gh_calls[2:]), (True, True, True, []))
                os.remove(kept)
                os.mkdir(kept)
                unfinished(0)
                code, refusal, recorded, out, err = called(
                    lambda: run_start(lane_args(issue='o/r#7')))
                expect('cap 15 a count that cannot be kept does not stop the start',
                       (refusal, len(recorded), 'unfinished count not kept:' in err),
                       (None, 1, True))
            finally:
                globals().update({'gh_read': real_gh_read, 'detach': real_detach,
                                  'git_out': real_git_out})
    finally:
        globals()['load_orchestrator'] = real_loader
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_models(expect):
    """The [models] overlay on ROUTES and TRAILERS, the explicit-config refusals and the built-in
    fallback when no configuration file exists."""
    def failure_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    builtin_routes = dict(BUILTIN_ROUTES)
    builtin_trailers = {model: dict(row) for model, row in BUILTIN_TRAILERS.items()}
    routes, trailers = resolve_models(env={})
    expect('config defaults match the built-in routes', routes, builtin_routes)
    expect('config defaults match the built-in trailers', trailers, builtin_trailers)
    shipped_routes, shipped_trailers = resolve_models(
        env={'REPO_OWNER_CONFIG': REPO_CONFIG_PATH})
    expect('shipped config path resolves to the same routes', shipped_routes, routes)
    expect('shipped config path resolves to the same trailers', shipped_trailers, trailers)

    with tempfile.TemporaryDirectory() as tmp:
        absent = os.path.join(tmp, 'absent.toml')
        expect('no config file falls back to the built-in tables',
               resolve_models(env={}, config_path=absent), (routes, trailers))
        override = os.path.join(tmp, 'override.toml')
        with open(override, 'w', encoding='utf-8') as f:
            f.write('[models.routes]\nrepo-owner = "openrouter/x/model-1214"\n'
                    'shepherd = "openrouter/x/model-1017"\n\n'
                    '[models.trailers."openrouter/x/model-1214"]\n'
                    'name = "X Model"\naddress = "noreply@x.example"\n\n'
                    '[models.trailers."openrouter/x/model-1017"]\n'
                    'name = "X Model"\naddress = "noreply@x.example"\n')
        alt_routes, alt_trailers = resolve_models(env={'REPO_OWNER_CONFIG': override})
        expect('config overrides a route', alt_routes['repo-owner'],
               'openrouter/x/model-1214')
        expect('config overrides another route', alt_routes['shepherd'],
               'openrouter/x/model-1017')
        expect('config keeps an unoverridden route', alt_routes['junior-engineer'], FLASH)
        expect('config adds a trailer', alt_trailers['openrouter/x/model-1214'],
               {'name': 'X Model', 'address': 'noreply@x.example'})
        expect('config keeps the built-in router trailer',
               alt_trailers['openrouter/openrouter/free']['snapshot'], NO_SNAPSHOT)
        expect('configured trailer resolves', trailer('openrouter/x/model-1214', alt_trailers),
               'Co-Authored-By: X Model 1214 <noreply@x.example>')

        stated = os.path.join(tmp, 'stated-snapshot.toml')
        with open(stated, 'w', encoding='utf-8') as f:
            f.write('[models.routes]\n'
                    'repo-owner = "anthropic/claude-sonnet-4.5"\n\n'
                    '[models.trailers."anthropic/claude-sonnet-4.5"]\n'
                    'name = "Claude Sonnet 4.5"\n'
                    'address = "noreply@anthropic.com"\n'
                    'snapshot = "20250929"\n')
        stated_routes, stated_trailers = resolve_models(
            env={'REPO_OWNER_CONFIG': stated})
        expect('a digit-free id with a stated snapshot writes that build',
               (stated_routes['repo-owner'],
                trailer('anthropic/claude-sonnet-4.5', stated_trailers)),
               ('anthropic/claude-sonnet-4.5',
                'Co-Authored-By: Claude Sonnet 4.5 20250929 <noreply@anthropic.com>'))

        router = os.path.join(tmp, 'router-snapshot.toml')
        with open(router, 'w', encoding='utf-8') as f:
            f.write('[models.routes]\n'
                    'repo-owner = "anthropic/claude-sonnet-4.5"\n\n'
                    '[models.trailers."anthropic/claude-sonnet-4.5"]\n'
                    'name = "Claude Sonnet 4.5"\n'
                    'address = "noreply@anthropic.com"\n'
                    'snapshot = "none"\n')
        router_routes, router_trailers = resolve_models(
            env={'REPO_OWNER_CONFIG': router})
        expect('a digit-free id with snapshot none writes no build',
               (router_routes['repo-owner'],
                trailer('anthropic/claude-sonnet-4.5', router_trailers)),
               ('anthropic/claude-sonnet-4.5',
                'Co-Authored-By: Claude Sonnet 4.5 <noreply@anthropic.com>'))

        bare = os.path.join(tmp, 'no-snapshot.toml')
        with open(bare, 'w', encoding='utf-8') as f:
            f.write('[models.trailers."anthropic/claude-sonnet-4.5"]\n'
                    'name = "Claude Sonnet 4.5"\n'
                    'address = "noreply@anthropic.com"\n')
        _, bare_trailers = resolve_models(env={'REPO_OWNER_CONFIG': bare})
        expect('a digit-free id with no snapshot is refused',
               (failure_of(lambda: trailer('anthropic/claude-sonnet-4.5', bare_trailers))
                or '').startswith(
                    "the model 'anthropic/claude-sonnet-4.5' names no snapshot"), True)

        free_override = os.path.join(tmp, 'free-override.toml')
        with open(free_override, 'w', encoding='utf-8') as f:
            f.write('[models.trailers."openrouter/openrouter/free"]\n'
                    'name = "Custom Free Router"\n'
                    'address = "noreply@example.org"\n')
        _, free_trailers = resolve_models(env={'REPO_OWNER_CONFIG': free_override})
        expect('overriding the free row keeps snapshot none',
               (free_trailers['openrouter/openrouter/free'].get('snapshot'),
                trailer('openrouter/openrouter/free', free_trailers)),
               (NO_SNAPSHOT, 'Co-Authored-By: Custom Free Router <noreply@example.org>'))

        bad_snapshot = os.path.join(tmp, 'bad-snapshot.toml')
        with open(bad_snapshot, 'w', encoding='utf-8') as f:
            f.write('[models.trailers."anthropic/claude-sonnet-4.5"]\n'
                    'name = "Claude Sonnet 4.5"\n'
                    'address = "noreply@anthropic.com"\n'
                    'snapshot = 7\n')
        bad_snapshot_error = failure_of(lambda: resolve_models(
            env={'REPO_OWNER_CONFIG': bad_snapshot})) or ''
        expect('a non-string snapshot is refused naming the path and key',
               (bad_snapshot in bad_snapshot_error
                and 'snapshot' in bad_snapshot_error
                and 'must be a string' in bad_snapshot_error), True)

        bad_route = os.path.join(tmp, 'bad-route.toml')
        with open(bad_route, 'w', encoding='utf-8') as f:
            f.write('[models.routes]\nrepo-owner = "openrouter/x/unknown"\n')
        bad_routes, bad_trailers = resolve_models(env={'REPO_OWNER_CONFIG': bad_route})
        expect('a configured route with no trailer row is refused',
               any('TRAILERS has no row for the model openrouter/x/unknown' in line
                   for line in model_problems(bad_routes.values(), bad_trailers)), True)

        expect('the Claude model has its exact trailer (#376)',
               trailer(CLAUDE_OPUS),
               'Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>')
        expect('trailer claude fallback', trailer(CLAUDE_OPUS_FALLBACK),
               'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>')

        missing = os.path.join(tmp, 'missing.toml')
        missing_error = failure_of(lambda: resolve_models(
            env={'REPO_OWNER_CONFIG': missing})) or ''
        expect('launcher refuses a missing explicit config',
               missing in missing_error and 'no such config file' in missing_error, True)
        bad_section = os.path.join(tmp, 'bad-section.toml')
        with open(bad_section, 'w', encoding='utf-8') as f:
            f.write('[nope]\nx = 1\n')
        bad_error = failure_of(lambda: resolve_models(
            env={'REPO_OWNER_CONFIG': bad_section})) or ''
        expect('launcher refuses a malformed config',
               bad_section in bad_error and 'unknown section [nope]' in bad_error, True)

        saved_routes = dict(ROUTES)
        saved_trailers = {model: dict(row) for model, row in TRAILERS.items()}
        saved_env = os.environ.get('REPO_OWNER_CONFIG')
        try:
            os.environ['REPO_OWNER_CONFIG'] = override
            configure_models()
            expect('configure_models updates ROUTES',
                   (ROUTES['repo-owner'], ROUTES['shepherd']),
                   ('openrouter/x/model-1214', 'openrouter/x/model-1017'))
            expect('configure_models updates TRAILERS',
                   TRAILERS['openrouter/x/model-1214'],
                   {'name': 'X Model', 'address': 'noreply@x.example'})
        finally:
            if saved_env is None:
                os.environ.pop('REPO_OWNER_CONFIG', None)
            else:
                os.environ['REPO_OWNER_CONFIG'] = saved_env
            ROUTES.clear()
            ROUTES.update(saved_routes)
            TRAILERS.clear()
            TRAILERS.update(saved_trailers)


def selftest_reap(expect):
    """`reap_orphans` in process, and a run whose command leaves an orphan that exits at once: the
    orphan is reaped while the run lasts and opencode's exit code is never taken."""
    opencode = subprocess.Popen(['sh', '-c', 'sleep 2; exit 3'])
    other = subprocess.Popen(['true'])
    os.waitid(os.P_PID, other.pid, os.WEXITED | os.WNOWAIT)
    stop = threading.Event()
    reaper = threading.Thread(target=reap_orphans, args=(opencode.pid, stop), daemon=True)
    reaper.start()
    try:
        for _ in range(40):
            if not alive(other.pid):
                break
            time.sleep(0.05)
        collected = not alive(other.pid)
        os.waitid(os.P_PID, opencode.pid, os.WEXITED | os.WNOWAIT)
        time.sleep(1.5)
    finally:
        stop.set()
        reaper.join(timeout=5)
    expect('reap_orphans waits for every finished child but opencode',
           (collected, opencode.wait()), (True, 3))
    other.wait()
    fake = STAND_IN
    with tempfile.TemporaryDirectory() as tmp:
        brief = os.path.join(tmp, 'brief.md')
        with open(brief, 'w') as f:
            f.write('plan-review of o/r#9: do the thing')
        pid_file = os.path.join(tmp, 'zombie.pid')
        env = dict(os.environ, OPENCODE_BIN=fake, XDG_CACHE_HOME=tmp, FAKE_OPENCODE_ZOMBIE='5',
                   FAKE_OPENCODE_PID_FILE=pid_file)
        launcher = subprocess.Popen([os.path.abspath(__file__), 'start', tmp, brief,
                                     '--parent', 'none', '--timeout', '60'],
                                    env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
        try:
            orphan = 0
            for _ in range(200):
                with contextlib.suppress(OSError, ValueError):
                    with open(pid_file) as f:
                        orphan = int(f.read())
                if orphan:
                    break
                time.sleep(0.05)
            expect('the orphan started', orphan > 0, True)
            if orphan > 0:
                for _ in range(40):
                    if not alive(orphan):
                        break
                    time.sleep(0.05)
                expect('the launcher reaps an orphan while the run lasts',
                       (alive(orphan), launcher.poll()), (False, None))
            out, _ = launcher.communicate(timeout=60)
            expect('the launcher reports opencode exit 3',
                   (launcher.returncode, 'exit 3' in out.split('\n')), (3, True))
        finally:
            if launcher.poll() is None:
                launcher.kill()
                launcher.communicate()
    real_popen = subprocess.Popen
    saved = {name: os.environ.get(name) for name in
             ('XDG_CACHE_HOME', 'FAKE_OPENCODE_ZOMBIE', 'FAKE_OPENCODE_PID_FILE')}

    class SlowWait(real_popen):
        def wait(self, timeout=None):
            if self.returncode is None and self.args[:1] == [fake]:
                os.waitid(os.P_PID, self.pid, os.WEXITED | os.WNOWAIT)
                time.sleep(1.5)
            return super().wait(timeout)

    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CACHE_HOME=tmp, FAKE_OPENCODE_ZOMBIE='0.1',
                          FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'zombie.pid'))
        subprocess.Popen = SlowWait
        try:
            _, _, code = run_junior(fake, tmp, [], 60)
        finally:
            subprocess.Popen = real_popen
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
    expect('run_junior never lets the reaper take opencode', code, 3)


def selftest_recovered(expect):
    """`recovered` over events and exports shaped as opencode 2.2.0 writes them, and `run_junior`
    over the stand-in."""
    session = 'ses_' + 'r' * 26

    def error(at=1000):
        return {'type': 'error', 'sessionID': session, 'timestamp': at,
                'error': {'type': 'provider.invalid-output', 'message': 'cut'}}

    def turn(created=2000, finish='stop', **more):
        return {'type': 'assistant', 'finish': finish, 'time': {'created': created}, **more}

    def idle(outcome='succeeded'):
        return {'type': 'idle', 'outcome': outcome}

    user = {'type': 'user', 'time': {'created': 900}}
    good = [user, turn(), idle()]
    refused_turn = turn(finish='error', error={'type': 'provider.api', 'message': '402'})

    def told(messages=good, events=None, code=1, ended=3000, **document):
        found = {'messages': messages} if not document else document['document']
        try:
            return recovered([error()] if events is None else events, code, found, ended)
        except Exception as err:  # so that the case that meets it is named
            return f'raised {type(err).__name__}: {err}'

    expect('recovered: a stop made after the error', told(), True)
    text, code = summary([error()], 0, '/l.jsonl', None, '/none', recovered=True)
    lines = text.split('\n')
    expect('recovered: the summary',
           (code, lines[1], 'recovered provider.invalid-output: cut' in lines,
            [line for line in lines if line.startswith('error ')]), (0, 'exit 0', True, []))
    for label, messages in (
            ('two idle succeeded', [*good, idle()]),
            ('an idle failed before the answer', [user, idle('failed'), turn(), idle()])):
        expect(f'recovered: {label}', told(messages), True)

    # Each fails on one condition; `run_junior` is run over those of the first list too.
    ran = [
        ('nothing after the error', [user, idle()]),
        ('tool-calls', [user, turn(finish='tool-calls'), idle()]),
        ('length', [user, turn(finish='length'), idle()]),
        ('no finish', [user, {'type': 'assistant', 'time': {'created': 2000}}, idle()]),
        ('stop and an error', [user, turn(error={'type': 'unknown'}), idle()]),
        ('a refusal', [user, refused_turn, idle()]),
        ('idle failed', [user, turn(), idle('failed')]),
        ('idle interrupted', [user, turn(), idle('interrupted')]),
        ('no idle', [user, turn()]),
        ('the only idle before the answer', [user, idle(), turn()]),
        ('idle failed then succeeded', [user, turn(), idle('failed'), idle()]),
        ('idle interrupted then succeeded', [user, turn(), idle('interrupted'), idle()]),
        ('idle succeeded then failed', [user, turn(), idle(), idle('failed')])]
    for label, messages in ran:
        expect(f'not recovered: {label}', told(messages), False)
    for label, messages, events in (
            ('a second error after the stop', good, [error(), error(3000)]),
            ('the first error after the stop, the second before', good, [error(2500), error()]),
            ('an older stop, a user message, an error', [turn(500), user, idle()], None),
            ('an older stop as the last turn', [user, turn(500), idle()], None),
            ('a user message after the stop', [turn(), user, idle()], None),
            ('a synthetic message after the stop', [turn(), {'type': 'synthetic'}, idle()], None),
            ('no error event', good, [{'type': 'text'}]),
            ('an error with no timestamp', good, [{'type': 'error'}]),
            ('a text timestamp', good, [error('1000')]),
            ('a boolean timestamp', good, [error(True)]),
            ('an answer made after the end', [user, turn(4000), idle()], None),
            ('a message that is not an object', [*good, 5], None),
            ('no time', [user, {'type': 'assistant', 'finish': 'stop'}, idle()], None),
            ('a time that is a text', [user, turn('2000'), idle()], None),
            ('an error in the same millisecond', good, [error(2000)])):
        expect(f'not recovered: {label}', told(messages, events), False)
    for label, document in (('no export', None), ('no messages', {'info': {}}),
                            ('messages that are not a list', {'messages': {}})):
        expect(f'not recovered: {label}', told(document=document), False)
    for code in (0, 'timeout', 2, -9, 'signal SIGTERM', 130):
        expect(f'not recovered: code {code}', told(code=code), False)

    passing = load_beside('orchestrator_pass', os.path.join(ROOT, 'script', 'orchestrator_pass.py'))
    names = ('FAKE_OPENCODE_EVENTS', 'FAKE_OPENCODE_EXPORT', 'FAKE_OPENCODE_EXPORT_MESSAGES')
    saved = {name: os.environ.get(name) for name in names}
    real_stop = globals()['stop_seat_lanes']
    try:
        with tempfile.TemporaryDirectory() as tmp:
            events_path = os.path.join(tmp, 'events.jsonl')
            messages_path = os.path.join(tmp, 'messages.json')
            with open(events_path, 'w', encoding='utf-8') as f:
                for event in (error(), {'type': 'text', 'part': {'text': 'Outcome: done'}}):
                    f.write(json.dumps(event) + '\n')
            os.environ.update(FAKE_OPENCODE_EVENTS=events_path, FAKE_OPENCODE_EXPORT='1')

            def write(messages):
                with open(messages_path, 'w', encoding='utf-8') as f:
                    json.dump(messages, f)

            def run(messages, agent=AGENT):
                """`(exit, the state's code, judge's word, whether the text is as given)`."""
                if messages is None:
                    os.environ.pop('FAKE_OPENCODE_EXPORT_MESSAGES', None)
                else:
                    os.environ['FAKE_OPENCODE_EXPORT_MESSAGES'] = messages_path
                    write(messages)
                text, exit_code, code = run_junior(STAND_IN, tmp, ['--session', session], 60,
                                                   agent)
                log = next((line[4:] for line in text.split('\n') if line.startswith('log ')), '')
                word = 'recovered' if code == 0 else 'error'
                want = (f'session {session}\nexit {code}\nlog {log}\n'
                        f'commands {commands_path(log)} total=0 failed=0\n'
                        'tokens input=1 output=2 reasoning=3 cache_read=4 cache_write=5\n'
                        f'cost 0.25\n{word} provider.invalid-output: cut\n\nOutcome: done\n')
                said = passing.judge({'exit': code, 'summary': text})
                return exit_code, code, said, True if text == want else text

            expect('recovered: a whole run', run(good), (0, 0, 'answered', True))
            for label, messages in ran:
                expect(f'not recovered, a whole run: {label}', run(messages),
                       (1, 1, 'refused', True))
            expect('not recovered, a whole run: an export with no messages', run(None),
                   (1, 1, 'refused', True))

            def stop_lanes(seat, grace=None):
                time.sleep(0.2)
                write([user, refused_turn, idle('failed'), user,
                       turn(int(time.time() * 1000)), idle()])

            globals()['stop_seat_lanes'] = stop_lanes
            expect('not recovered: a turn another client adds while the seat\'s lanes stop',
                   run([user, refused_turn, idle('failed')], SEAT_ROLE),
                   (1, 1, 'refused', True))
    finally:
        globals()['stop_seat_lanes'] = real_stop
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_signals(expect):
    """`run_child` in process, with a signal raised at a chosen step by a `Popen` subclass or by a
    stand-in for the wait's lock, `kill_tree` or `threading` (before the child can be ended among
    them), and at any line before the wait by a trace function; a long wait, a wait's timeout, a
    child that cannot start, a failure after the start, and a status row read from a directory that
    is gone. A signal is raised only while the handlers of `run_child` are installed, so that a
    fault cannot end the self-test."""
    real_popen = subprocess.Popen
    real_kill_tree = kill_tree
    real_threading = threading
    outside = {sig: signal.getsignal(sig) for sig in SIGNALS}
    cache = os.environ.get('XDG_CACHE_HOME')
    sleep = ['sleep', '60']

    def raise_in_run(signum):
        if signal.getsignal(signum) != outside[signum]:
            signal.raise_signal(signum)

    def run(command, timeout=30, lock=None, waiting=None, first=None):
        """What `run_child(command)` gives, `(code, interrupted)` or its exception, and the pid of
        its child. `lock` stands in for the child's wait lock and `waiting` for its `wait`."""
        children = []

        class Child(real_popen):
            def __init__(self, args, *rest, **options):
                super().__init__(args, *rest, **options)
                if self.args == command:
                    children.append(self.pid)
                    if lock is not None:
                        self._waitpid_lock = lock
                    if first is not None:
                        raise_in_run(first)

            if lock is not None:
                # Python 3.15 waits on a pidfd or a kqueue first, and takes the lock only later.
                def _wait_pidfd(self, timeout):
                    return False

                _wait_kqueue = _wait_pidfd

            def wait(self, timeout=None):
                if self.args == command and waiting is not None:
                    return waiting(super().wait, timeout)
                return super().wait(timeout)

        subprocess.Popen = Child
        try:
            code, interrupted, _, _ = run_child(command, tmp, dict(os.environ), timeout)
            got = (code, interrupted)
        except Exception as err:
            got = err
            with contextlib.suppress(ChildProcessError, ProcessLookupError):
                os.kill(children[0], signal.SIGKILL)
                os.waitpid(children[0], 0)
        finally:
            subprocess.Popen = real_popen
        return got, children[0]

    def run_counting(command, first=None, **options):
        """As `run`, with the number of calls of `kill_tree`, whose first call raises `first`."""
        calls = []

        def counting(pid, orphans=False):
            calls.append(pid)
            if first is not None and len(calls) == 1:
                raise_in_run(first)
            real_kill_tree(pid, orphans)

        globals()['kill_tree'] = counting
        try:
            got, _ = run(command, **options)
        finally:
            globals()['kill_tree'] = real_kill_tree
        return (*got, len(calls)) if isinstance(got, tuple) else got

    class Lock:
        """The wait's lock: the first take raises SIGTERM before it returns, and a take that would
        block for ever raises instead."""

        def __init__(self):
            self.lock = real_threading.Lock()
            self.takes = itertools.count()

        def acquire(self, blocking=True):
            if self.lock.acquire(blocking=False):
                if next(self.takes) == 0:
                    raise_in_run(signal.SIGTERM)
                return True
            if blocking:
                raise RuntimeError('the lock is still held')
            return False

        def release(self):
            self.lock.release()

        def __enter__(self):
            self.acquire()

        def __exit__(self, *exc):
            self.release()

    exits = itertools.count()

    def signal_after_exit(wait, timeout):
        code = wait(timeout)
        if next(exits) == 0:
            raise_in_run(signal.SIGTERM)
        return code

    waits = itertools.count()

    def signal_and_time_out(wait, timeout):
        if next(waits) == 0:
            raise_in_run(signal.SIGTERM)
            raise subprocess.TimeoutExpired(sleep, timeout)
        return wait(timeout)

    sets = itertools.count()

    class Event(real_threading.Event):
        """The first `set` raises SIGTERM, and a `set` inside another raises instead of waiting for
        the event's lock."""
        entered = False

        def set(self):
            if self.entered:
                raise RuntimeError('set was entered again')
            self.entered = True
            try:
                if next(sets) == 0:
                    raise_in_run(signal.SIGTERM)
                super().set()
            finally:
                self.entered = False

    stopped = ('signal SIGTERM', signal.SIGTERM)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['XDG_CACHE_HOME'] = tmp
        try:
            got, pid = run(sleep, lock=Lock())
            expect('a signal that finds the wait\'s lock taken ends the run',
                   (got, gone(pid)), (stopped, True))
            expect('a second signal during the ending is ignored',
                   run_counting(sleep, first=signal.SIGINT, lock=Lock()), (*stopped, 1))
            expect('a signal after the exit was collected leaves the result',
                   run(['sh', '-c', 'exit 3'], waiting=signal_after_exit)[0], (3, None))
            expect('a signal wins over a timeout',
                   run(sleep, timeout=0.5, waiting=signal_and_time_out)[0], stopped)
            asked = []

            def note(wait, timeout):
                if timeout is not None:
                    asked.append(timeout)
                return wait(timeout)

            expect('a signal before the child can be ended ends it before the wait',
                   (run(sleep, timeout=3, first=signal.SIGTERM, waiting=note)[0], len(asked)),
                   (stopped, 1))
            asked.clear()
            expect('a long wait is taken in slices',
                   (run(['sleep', '1.5'], waiting=note)[0], len(asked) > 1,
                    max(asked) <= WAIT_SLICE), ((0, None), True, True))
            expect('a wait in slices ends at its timeout',
                   run(['sleep', '5'], timeout=1.2)[0], ('timeout', None))
            try:
                run_child([os.path.join(tmp, 'none')], tmp, dict(os.environ), 30)
                got = 'started'
            except FileNotFoundError:
                got = 'not found'
            expect('a child that cannot start leaves the signal handlers as they were',
                   (got, {sig: signal.getsignal(sig) for sig in SIGNALS}), ('not found', outside))
            ended = []

            def ending_tree(pid, orphans=False):
                ended.append(pid)
                real_kill_tree(pid, orphans)

            def fail(wait, timeout):
                raise RuntimeError('no wait')

            globals()['kill_tree'] = ending_tree
            try:
                got, pid = run(sleep, waiting=fail)
            finally:
                globals()['kill_tree'] = real_kill_tree
            expect('a failure after the start ends the child',
                   (str(got), ended == [pid], {sig: signal.getsignal(sig) for sig in SIGNALS}),
                   ('no wait', True, outside))

            def state_of(work):
                """The state that a detached launcher leaves whose `work` is `work`."""
                session = mint_session()
                path = session_path(session, '.json')
                with contextlib.redirect_stdout(io.StringIO()):
                    detach(path, {'session': session, 'status': 'running'}, work)
                give_up = time.monotonic() + 20
                while launcher_running(session) and time.monotonic() < give_up:
                    time.sleep(0.05)
                return read_state(path)

            def early():
                signal.raise_signal(signal.SIGTERM)
                code, _, _, _ = run_child(sleep, tmp, dict(os.environ), 5)
                return 'early', 1, code

            def late():
                code, _, _, _ = run_child(['sh', '-c', 'exit 3'], tmp, dict(os.environ), 5)
                signal.raise_signal(signal.SIGTERM)
                return 'late', 3, code

            # the row is `launch`'s to register, and the case has none
            orchestrator = load_orchestrator()
            loader = load_orchestrator
            globals()['load_orchestrator'] = lambda: types.SimpleNamespace(
                Error=orchestrator.Error, register_pid=lambda *_: None, release=lambda *_: None)
            try:
                got = [state_of(work) for work in (early, late)]
            finally:
                globals()['load_orchestrator'] = loader
            expect('a signal before or after the child does not cost a detached run its result',
                   [(state['status'], state.get('exit'), state.get('summary')) for state in got],
                   [('ended', 'signal SIGTERM', 'early'), ('ended', 3, 'late')])
            bad, tried = [], 0
            while True:
                at, ran_out = [], []

                def trace(frame, event, arg):
                    """Raise SIGTERM at the line event `tried` of `run_child` under its handlers."""
                    if frame.f_code is not run_child.__code__:
                        return None
                    if (event == 'line'
                            and signal.getsignal(signal.SIGTERM) != outside[signal.SIGTERM]):
                        at.append(frame.f_lineno)
                        if len(at) == tried + 1:
                            raise_in_run(signal.SIGTERM)
                    return trace

                def waited(wait, timeout):
                    sys.settrace(None)
                    try:
                        return wait(timeout)
                    except subprocess.TimeoutExpired:
                        ran_out.append(timeout)
                        raise

                before = sys.gettrace()
                sys.settrace(trace)
                try:
                    got, pid = run(sleep, timeout=2, waiting=waited)
                finally:
                    sys.settrace(before)
                if len(at) <= tried:
                    break
                if got != stopped or not gone(pid) or ran_out:
                    bad.append((at[tried], got))
                tried += 1
            expect('a signal at any line before the wait ends the child',
                   (bad, tried > 5), ([], True))
            asked_in = []
            real = (os.getcwd, find_binary, export_session)

            def no_directory():
                raise FileNotFoundError(2, 'No such file or directory')

            try:
                os.getcwd = no_directory
                globals()['find_binary'] = lambda: 'opencode'
                globals()['export_session'] = lambda binary, session, cwd: asked_in.append(cwd)
                got = status_row_directory({'session': 'ses_none'})
            except OSError as err:
                got = err
            finally:
                os.getcwd, globals()['find_binary'], globals()['export_session'] = real
            expect('a status row asks from the checkout when the current directory is gone',
                   (got, asked_in), ('unknown', [ROOT]))
            globals()['threading'] = types.SimpleNamespace(Thread=real_threading.Thread,
                                                           Event=Event)
            expect('a signal during a timeout\'s ending starts no second one',
                   run_counting(sleep, timeout=0.3), (*stopped, 1))
        finally:
            globals()['threading'] = real_threading
            if cache is None:
                os.environ.pop('XDG_CACHE_HOME', None)
            else:
                os.environ['XDG_CACHE_HOME'] = cache


# Names: selftest_claude_fixtures, selftest_claude_1 to selftest_claude_5 and the parts claude-1
# to claude-5 are provisional, minted 2026-12-30 (UTC) by
# lane/1049-seat-lanes-claude-provider-detach.
@contextlib.contextmanager
def selftest_claude_fixtures():
    """The fixtures of the claude cases: a temporary directory, a policy, a fake claude, the wanted
    arguments and helpers for the usage record."""
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'CLAUDE_BIN', 'FAKE_CLAUDE_ARGS', 'FAKE_CLAUDE_STDIN',
             'FAKE_CLAUDE_ENV', 'FAKE_CLAUDE_RUN', 'FAKE_CLAUDE_OUT', 'FAKE_CLAUDE_CODE')
    previous = {name: os.environ.get(name) for name in names}
    script = os.path.abspath(__file__)

    def load_review_wait():
        saved = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            loader = importlib.machinery.SourceFileLoader(
                'review_wait', os.path.join(ROOT, 'script', 'review_wait'))
            spec = importlib.util.spec_from_loader('review_wait', loader)
            module = importlib.util.module_from_spec(spec)
            loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = saved
        return module

    def result(**fields):
        base = {'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 12,
                'total_cost_usd': 0.034,
                'result': 'Review posted: https://github.com/o/r/pull/1#pullrequestreview-1',
                'usage': {'input_tokens': 100, 'output_tokens': 20,
                          'cache_read_input_tokens': 5,
                          'cache_creation_input_tokens': 7}}
        base.update(fields)
        return json.dumps(base)

    try:
        with tempfile.TemporaryDirectory() as tmp:

            os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, 'cache')
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(tmp, 'agents.jsonl')
            policy = os.path.join(tmp, 'claude-policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 4\nper_owner = 4\ndisk_floor_gb = 0\n'
                        'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write('final o/r#1')
            message = os.path.join(tmp, 'message.md')
            with open(message, 'w') as f:
                f.write('answer the stop')
            out = os.path.join(tmp, 'out')
            os.makedirs(out)
            fake = os.path.join(tmp, 'fake_claude')
            with open(fake, 'w') as f:
                f.write('#!/bin/sh\n'
                        'printf "%s\\n" "$@" > "$FAKE_CLAUDE_ARGS"\n'
                        'cat > "$FAKE_CLAUDE_STDIN"\n'
                        'env > "$FAKE_CLAUDE_ENV"\n'
                        'if [ -n "$FAKE_CLAUDE_RUN" ]; then sh -c "$FAKE_CLAUDE_RUN"; fi\n'
                        'if [ -n "$FAKE_CLAUDE_OUT" ]; then printf "%s" "$FAKE_CLAUDE_OUT"; fi\n'
                        'exit "${FAKE_CLAUDE_CODE:-0}"\n')
            os.chmod(fake, 0o755)
            env = {key: value for key, value in os.environ.items()
                   if key not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID')
                   and not key.startswith('FAKE_CLAUDE_')}
            env['OPENCODE_BIN'] = STAND_IN
            env['CLAUDE_BIN'] = fake
            # a home of its own, so that no file above the folder is named to a run
            env['HOME'] = os.path.realpath(tmp)
            env['GIT_CEILING_DIRECTORIES'] = os.path.dirname(os.path.realpath(tmp))

            def out_path(name):
                return os.path.join(out, name)

            def text(name):
                try:
                    with open(out_path(name)) as f:
                        return f.read()
                except FileNotFoundError:
                    return ''

            def env_value(name, key):
                for line in text(name).splitlines():
                    if line.startswith(key + '='):
                        return line[len(key) + 1:]
                return None

            def launcher(*args, **extra):
                step = dict(env)
                step.update(FAKE_CLAUDE_ARGS=out_path('args'),
                            FAKE_CLAUDE_STDIN=out_path('stdin'),
                            FAKE_CLAUDE_ENV=out_path('env'))
                step.update(extra)
                r = subprocess.run([script, *args], env=step, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=120)
                r.stderr = drop_no_limit_line(r.stderr)
                return r

            def status():
                return subprocess.run([script, 'status'], env=env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=120).stdout

            start = ['start', tmp, brief, '--agent', 'pull-request-reviewer',
                     '--model', CLAUDE_OPUS, '--parent', 'none']
            fallback_start = ['start', tmp, brief, '--agent', 'pull-request-reviewer',
                              '--model', CLAUDE_OPUS_FALLBACK, '--parent', 'none']
            with open(os.path.join(ROOT, 'agents', 'pull-request-reviewer.md')) as f:
                definition = f.read()
            description, body = split_source(definition)
            tools = role_tools(definition)
            agents = json.dumps({'pull-request-reviewer': {
                'description': ' '.join(line.strip() for line in description),
                'prompt': body, 'tools': tools}})
            wanted = ['-p', '--agent', 'pull-request-reviewer', '--session-id', '<uuid>',
                      '--agents', agents, '--model', 'claude-opus-5-6', '--output-format',
                      'stream-json', '--verbose', '--settings',
                      '{"switchModelsOnFlag": false}', '--setting-sources', 'user',
                      '--strict-mcp-config', '--permission-mode', 'dontAsk',
                      '--allowedTools', ', '.join(tools).replace(', ', ',')]
            marked = [w if w is not None else '<uuid>' for w in wanted]

            def refused_marks():
                directory = os.path.dirname(session_path('x', REFUSED_MARK))
                try:
                    names = os.listdir(directory)
                except OSError:
                    return []
                return sorted(name for name in names if name.endswith(REFUSED_MARK))

            def new_mark(before):
                found = [name for name in refused_marks() if name not in before]
                if len(found) != 1:
                    return None
                directory = os.path.dirname(session_path('x', REFUSED_MARK))
                return read_state(os.path.join(directory, found[0]))

            def line(kind, **fields):
                return json.dumps({'type': kind, **fields})

            def stream(*ends, limit='allowed'):
                return '\n'.join((line('system', subtype='init'), line('assistant'),
                                  line('rate_limit_event', rate_limit_info={'status': limit}),
                                  *ends))

            def header(run):
                return [row for row in run.stdout.splitlines()
                        if not row.startswith(('session ', 'log '))]

            good = result(result='Reviewed.')

            did_not = 'opencode_junior: Claude Code did not start the reviewer: '

            refused = result(is_error=True, num_turns=1, total_cost_usd=0, result='usage limit')

            ids = load_agent_id()
            ledger = ids.default_ledger()
            openrouter_session = 'ses_' + 'd' * 26
            ids.mint(ledger, None, 'opencode', handle=openrouter_session, model=FLASH,
                     agent_type=AGENT)
            claude_session = 'ses_' + 'c' * 26
            ids.mint(ledger, None, 'opencode', handle=claude_session, model=CLAUDE_OPUS,
                     agent_type=REVIEW_ROLE)

            module = load_orchestrator()

            def empty_state():
                state = module.snapshot(module.default_state_path())
                return (len(state['rows']), len(state['queue']))

            def clean(run):
                return [row for row in run.stderr.splitlines() if row]

            week_path = claude_week_path(module)

            def stored():
                try:
                    with open(week_path, 'rb') as f:
                        return f.read()
                except OSError:
                    return None

            def put(content):
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(week_path)
                if content is not None:
                    with open(week_path, 'w', encoding='utf-8') as f:
                        f.write(content if isinstance(content, str) else json.dumps(content))

            def limited(week=0.4, status='allowed', windows=None, scopes=None, **more):
                return {'status': status,
                        'unifiedWindows': windows if windows is not None else
                        {'five_hour': {'utilization': 0.99}, 'seven_day': {'utilization': week}},
                        'usageScopes': scopes if scopes is not None else {'others': {}}, **more}

            def event(limit):
                return line('rate_limit_event', rate_limit_info=limit)

            moment = utc_clock().replace(microsecond=0)

            def before(minutes):
                return moment - datetime.timedelta(minutes=minutes)

            def week_of(**fields):
                return claude_reading(limited(**fields), moment)['week']

            def windows(**other):
                return {'seven_day': {'utilization': 0.4}, **other}

            def entry(share, at_limit=False):
                return {'utilization': share, 'at_limit': at_limit, 'resets_at': 1}

            def others(*entries, **more):
                return {'others': {f'id{n}': one for n, one in enumerate(entries)}, **more}

            def record(minutes, week, status='allowed'):
                return {'read': utc_stamp(before(minutes)), 'status': status, 'week': week}

            def kept(old, minutes=120, **fields):
                """The record after a run started `minutes` ago keeps its reading over `old`."""
                put(old)
                keep_claude_reading(limited(**fields), before(minutes))
                return json.loads(stored())

            def no_orchestrator():
                raise Failure('cannot load it')
            yield types.SimpleNamespace(
                names=names, previous=previous, script=script, load_review_wait=load_review_wait,
                result=result, tmp=tmp, policy=policy, brief=brief, message=message, out=out,
                fake=fake, env=env, out_path=out_path, text=text, env_value=env_value,
                launcher=launcher, status=status, start=start, fallback_start=fallback_start,
                wanted=wanted, marked=marked, refused_marks=refused_marks, new_mark=new_mark,
                line=line, stream=stream, header=header, good=good, did_not=did_not,
                refused=refused, ids=ids, ledger=ledger, openrouter_session=openrouter_session,
                claude_session=claude_session, module=module, empty_state=empty_state,
                clean=clean, week_path=week_path, stored=stored, put=put, limited=limited,
                event=event, moment=moment, before=before, week_of=week_of, windows=windows,
                entry=entry, others=others, record=record, kept=kept,
                no_orchestrator=no_orchestrator,
            )
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_claude_1(expect):
    """The Claude reviewer start, its fallback, environment and result lines."""
    with selftest_claude_fixtures() as f:
        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result())
        got = f.text('args').splitlines()
        exact = list(got)
        session_value = got[f.wanted.index('<uuid>')] if len(got) > f.wanted.index('<uuid>') \
            else ''
        if len(got) == len(f.wanted):
            exact[f.wanted.index('<uuid>')] = '<uuid>'
        launcher_session = session_of_text(r.stdout)
        expected_session = claude_session_id(launcher_session) if launcher_session else None
        stdin_text = f.text('stdin')
        expect('claude reviewer is started',
               (r.returncode, exact, session_value == expected_session,
                stdin_text.endswith('\n' + trailer_note(
                    'Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>')
                    + '\n' + SCRATCH_NOTE + '\n\nfinal o/r#1'),
                'your own owner string' in stdin_text,
                any('final o/r#1' in word for word in got),
                any('dangerously' in word or 'bypass' in word for word in got)),
               (0, f.marked, True, True, False, False, False))

        # Opus 5.5 stays startable by name: a review `script/review_wait` starts once more on
        # the fallback names it, gets its own trailer, and its header names the model that ran.
        r = f.launcher(*f.fallback_start, FAKE_CLAUDE_OUT=f.result(modelUsage={'claude-opus-5-5': {}}))
        got = f.text('args').splitlines()
        stdin_text = f.text('stdin')
        expect('claude fallback is started by name',
               (r.returncode,
                got[got.index('--model') + 1] if '--model' in got else None,
                stdin_text.endswith('\n' + trailer_note(
                    'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>')
                    + '\n' + SCRATCH_NOTE + '\n\nfinal o/r#1'),
                'model claude-opus-5-5' in r.stdout.splitlines()),
               (0, 'claude-opus-5-5', True, True))

        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result(), CLAUDECODE='1', OPENCODE='1',
                     OPENCODE_SESSION_ID='ses_' + 'b' * 26, ANTHROPIC_API_KEY='sk-x',
                     ANTHROPIC_AUTH_TOKEN='token',
                     ANTHROPIC_BASE_URL='https://elsewhere.example',
                     CLAUDE_CODE_ENTRYPOINT='cli',
                     CLAUDE_CODE_OAUTH_TOKEN='oauth-token')
        carried = {line.split('=', 1)[0] for line in f.text('env').splitlines() if '=' in line}
        expect('claude environment',
               (sorted(carried & {'CLAUDECODE', 'OPENCODE', 'OPENCODE_SESSION_ID',
                                  'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN',
                                  'ANTHROPIC_BASE_URL', 'CLAUDE_CODE_ENTRYPOINT'}),
                f.env_value('env', 'OPENCODE_JUNIOR_LAUNCHED'),
                f.env_value('env', 'CLAUDE_CODE_OAUTH_TOKEN')),
               ([], '1', 'oauth-token'))

        r = f.launcher(*f.start, '--line', FAKE_CLAUDE_OUT=f.result())
        first = r.stdout.splitlines()[0] if r.stdout.splitlines() else ''
        expect('claude result line',
               (r.returncode, bool(f.load_review_wait().RESULT.match(first))), (0, True))

        r = f.launcher(*f.start, '--line', FAKE_CLAUDE_OUT=f.result(
            is_error=True, subtype='error_during_execution', num_turns=9,
            total_cost_usd=0.5, result='the review failed after nine turns'))
        first = r.stdout.splitlines()[0] if r.stdout.splitlines() else ''
        expect('claude error after work',
               (r.returncode, 'exit=1' in first,
                'Claude Code did not start' in r.stderr), (1, True, False))

        # A declined run exits 1 and names the fallback a second run may use; a decline by the
        # fallback names no further one.
        declined = f.result(is_error=True, subtype='error_during_execution',
                          stop_reason='refusal', num_turns=1, total_cost_usd=0,
                          result='I cannot help with that.')
        r = f.launcher(*f.start, '--line', FAKE_CLAUDE_OUT=declined)
        first = r.stdout.splitlines()[0] if r.stdout.splitlines() else ''
        fallback_run = f.launcher(*f.fallback_start, '--line', FAKE_CLAUDE_OUT=declined)
        second = (fallback_run.stdout.splitlines()[0]
                  if fallback_run.stdout.splitlines() else '')
        expect('claude declined',
               (r.returncode,
                first.endswith(' · declined by claude-code/claude-opus-5.6; fallback '
                               'claude-code/claude-opus-5.5'),
                fallback_run.returncode,
                second.endswith(' · declined by claude-code/claude-opus-5.5')),
               (1, True, 1, True))

        never = {'type': 'result', 'subtype': 'error', 'is_error': True,
                 'num_turns': 1, 'result': 'Not started.'}
        before = f.refused_marks()
        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=json.dumps(never))
        mark = f.new_mark(before)
        expect('claude never started',
               (r.returncode, 'pull-request-reviewer ' not in r.stdout,
                'opencode_junior: Claude Code did not start the reviewer:' in r.stderr,
                mark is not None and mark.get('agent') == REVIEW_ROLE
                and mark.get('message') == 'Claude Code did not start the reviewer: Not '
                                          'started.'),
               (1, True, True, True))
        before = f.refused_marks()
        r = f.launcher(*f.start, FAKE_CLAUDE_CODE='1')
        mark = f.new_mark(before)
        expect('claude never started without output',
               (r.returncode, r.stdout.strip() == '',
                'Claude Code did not start the reviewer: exit 1' in r.stderr,
                mark is not None and mark.get('agent') == REVIEW_ROLE
                and mark.get('message') == 'Claude Code did not start the reviewer: exit 1'),
               (1, True, True, True))
        # An exit 0 with no result object is a run without a review, not a refused start.
        r = f.launcher(*f.start)
        expect('claude exit 0 without a result object',
               (r.returncode, 'error no result object' in r.stdout.splitlines(),
                'Claude Code did not start' in r.stderr),
               (1, True, False))


def selftest_claude_2(expect):
    """The Claude stream cases and the private log and err."""
    with selftest_claude_fixtures() as f:
        one = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result())
        many = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.stream(f.result()))
        expect('claude stream reads as one object',
               (many.returncode, f.header(many)), (one.returncode, f.header(one)))

        partial = (1, 'error no result object')
        fine = (0, 'Reviewed.')
        kill, sleep = 'kill -9 $PPID', 'sleep 30'
        failed = f.result(is_error=True, subtype='error_during_execution', result=None)
        declined_stream = f.result(is_error=True, stop_reason='refusal', result='No.')
        # (label, stream, exit of Claude Code, what it does after the stream,
        #  (exit, the text of the result line, or else stderr))
        rows = [
            ('the last result decides',
             f.stream(f.result(is_error=True, result='first'), f.good), 0, None, fine),
            ('blank and foreign lines before a result',
             f.stream('', '[1]', 'no json', f.good), 0, None, fine),
            ('cut in the result line', f.stream(f.good[:40]), 0, None, partial),
            ('cut before the result', f.stream(), 0, None, partial),
            ('an assistant line after a result',
             f.stream(f.good, f.line('assistant', parent_tool_use_id=None)), 0, None, partial),
            ('a user line after a result', f.stream(f.good, f.line('user')), 0, None, partial),
            ('half a line after a result',
             f.stream(f.good, f.line('assistant')[:9]), 0, None, partial),
            ('system and event after a result',
             f.stream(f.good, f.line('system'), f.line('rate_limit_event')), 0, None, fine),
            ('an unknown type after a result', f.stream(f.good, f.line('new')), 0, None, fine),
            ('a subagent line after a result',
             f.stream(f.good, f.line('assistant', parent_tool_use_id='toolu_1')), 0, None, fine),
            ('a quoted result and event',
             f.stream(f.good, f.line('system', text=f.result(result='quoted') + f.line(
                 'rate_limit_event'))), 0, None, fine),
            ('a quoted result and event in an assistant line',
             f.stream(f.line('assistant', text=f.result(result='quoted') + f.line(
                 'rate_limit_event'))), 0, None, partial),
            ('killed', f.stream(), 0, kill, (137, 'log')),
            ('killed after a result', f.stream(f.good), 0, kill, (137, 'Reviewed.')),
            ('timed out', f.stream(), 0, sleep, (1, 'log')),
            ('timed out after a result', f.stream(f.good), 0, sleep, (1, 'Reviewed.')),
            ('declined', f.stream(declined_stream), 0, None,
             (1, 'declined by claude-code/claude-opus-5.6; fallback '
                 'claude-code/claude-opus-5.5')),
            ('the limit before the first turn', f.stream(f.refused, limit='rejected'), 1, None,
             (1, f.did_not + 'usage limit')),
            ('the limit with no result', f.stream(limit='rejected'), 1,
             'echo "usage limit reached" >&2', (1, f.did_not + 'usage limit reached')),
            ('the limit after some turns', f.stream(failed, limit='rejected'), 1, None,
             (1, 'error error_during_execution')),
            ('cut off with a code', f.stream(), 3, None, (1, f.did_not + 'exit 3')),
        ]
        for label, output, exited, then, wanted_end in rows:
            extra = {'FAKE_CLAUDE_CODE': str(exited), 'FAKE_CLAUDE_OUT': output}
            if then in (kill, sleep):
                # printed before the run is ended
                extra = {'FAKE_CLAUDE_STREAM': output,
                         'FAKE_CLAUDE_RUN': f'printf "%s\\n" "$FAKE_CLAUDE_STREAM"; {then}'}
            elif then:
                extra['FAKE_CLAUDE_RUN'] = then
            limit = ['--timeout', '3'] if then == sleep else []
            r = f.launcher(*f.start, '--line', *limit, **extra)
            first = r.stdout.split('\n')[0]
            said = first.split(' \u00b7 ')[-1] if first else r.stderr.split('\n')[0]
            expect('claude stream: ' + label,
                   (r.returncode, 'log' if said.startswith('log ') else said,
                    not first or f'exit={r.returncode} ' in first),
                   (*wanted_end, True))

        mask = os.umask(0o002)
        try:
            r = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.stream(f.good))
        finally:
            os.umask(mask)
        log = next((row[4:] for row in r.stdout.splitlines() if row.startswith('log ')), '')
        expect('claude log and err are private',
               [os.stat(path).st_mode & 0o777 if os.path.exists(path) else None
                for path in (log, log.removesuffix('.jsonl') + '.err')], [0o600, 0o600])


def selftest_claude_3(expect):
    """The Claude reviewer slot, credit reserve, cost and a killed run."""
    with selftest_claude_fixtures() as f:
        f.launcher(*f.start, FAKE_CLAUDE_CODE='1')
        after_refused = f.status()
        slow = dict(f.env)
        slow.update(FAKE_CLAUDE_ARGS=f.out_path('slow_args'),
                    FAKE_CLAUDE_STDIN=f.out_path('slow_stdin'),
                    FAKE_CLAUDE_ENV=f.out_path('slow_env'),
                    FAKE_CLAUDE_OUT=f.result(), FAKE_CLAUDE_RUN='sleep 3')
        proc = subprocess.Popen([f.script, *f.start], env=slow, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        during = ''
        for _ in range(120):
            during = f.status()
            if 'slots 1/4' in during:
                break
            time.sleep(0.05)
        proc.communicate(timeout=120)
        expect('claude reviewer holds a slot',
               ('slots 1/4' in during, 'slots 0/4' in after_refused,
                'slots 0/4' in f.status()), (True, True, True))

        os.environ.update(CLAUDE_BIN=f.fake, FAKE_CLAUDE_ARGS=f.out_path('args'),
                          FAKE_CLAUDE_STDIN=f.out_path('stdin'),
                          FAKE_CLAUDE_ENV=f.out_path('env'), FAKE_CLAUDE_OUT=f.result())
        orchestrator = load_orchestrator()
        real_loader = globals()['load_orchestrator']

        def forbid(*_args, **_kwargs):
            raise AssertionError('the credit read ran for a Claude Code start')

        orchestrator.credit_state = forbid
        globals()['load_orchestrator'] = lambda: orchestrator
        refusal = None
        code = None
        try:
            args = type('ClaudeStart', (), {})()
            args.worktree = f.tmp
            args.brief = f.brief
            args.model = CLAUDE_OPUS
            args.agent = 'pull-request-reviewer'
            args.parent = 'none'
            args.session = None
            args.detach = False
            args.timeout = 60
            args.title = None
            args.line = False
            args.pull_request = None
            args.repository = None
            args.issue = None
            args.seat_session = None
            args.reviewer_of = None
            with contextlib.redirect_stdout(io.StringIO()):
                code = run_start(args)
        except Failure as err:
            refusal = str(err)
        except AssertionError as err:
            refusal = str(err)
        finally:
            globals()['load_orchestrator'] = real_loader
        expect('claude reviewer skips the credit reserve', (code, refusal), (0, None))
        for name in ('CLAUDE_BIN', 'FAKE_CLAUDE_ARGS', 'FAKE_CLAUDE_STDIN',
                     'FAKE_CLAUDE_ENV', 'FAKE_CLAUDE_OUT'):
            os.environ.pop(name, None)

        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result())
        expect('claude cost is not summed',
               any(line.startswith('cost ') for line in r.stdout.splitlines()), False)

        r = f.launcher(*f.start, '--line', FAKE_CLAUDE_RUN='kill -9 $PPID')
        first = r.stdout.splitlines()[0] if r.stdout.splitlines() else ''
        expect('claude killed after work',
               (r.returncode, 'exit=137' in first,
                'Claude Code did not start' in r.stderr), (137, True, False))


def selftest_claude_4(expect):
    """The Claude usage log, record, weekly limits and record file."""
    with selftest_claude_fixtures() as f:
        os.makedirs(os.path.dirname(f.week_path), exist_ok=True)
        events = os.path.join(f.tmp, 'events.jsonl')
        quoted = f.line('assistant', message=f.event(f.limited(status='rejected')))
        with open(events, 'w', encoding='utf-8') as stream:
            stream.write('\n'.join((f.event(f.limited(week=0.1)), f.event(f.limited(week=0.2)),
                               f.event(None), quoted, f.result())) + '\n')
        found, limit = claude_log(events)
        expect('claude log gives the last event',
               (limit, found == claude_result(events), found['type']),
               (f.limited(week=0.2), True, 'result'))
        expect('claude record is whole',
               claude_reading(f.limited(overageStatus='x'), f.moment),
               {'read': utc_stamp(f.moment), 'status': 'allowed', 'week': 0.4})

        included = 'seven_day_overage_included'
        weeks = [
            ('a second weekly window',
             f.week_of(windows=f.windows(**{included: {'utilization': 0.95}})), 0.95),
            ('true in the second window',
             f.week_of(windows=f.windows(**{included: {'utilization': True}})), None),
            ('the second window alone',
             f.week_of(windows={included: {'utilization': 0.95}}), None),
            ('no unifiedWindows',
             claude_reading({'status': 'allowed', 'usageScopes': {'others': {}}},
                            f.moment)['week'], None),
            ('an entry of others', f.week_of(scopes=f.others(f.entry(0.9))), 0.9),
            ('claimed', f.week_of(scopes={'others': {}, 'claimed': f.entry(0.9)}), 0.9),
            ('at_limit counts as 1', f.week_of(scopes=f.others(f.entry(0.5, True))), 1),
            ('at_limit over 1', f.week_of(scopes=f.others(f.entry(1.2, True))), 1.2),
            ('an empty others', f.week_of(scopes={'others': {}}), 0.4),
            ('claimed is null', f.week_of(scopes={'others': {}, 'claimed': None}), 0.4),
            ('no usageScopes',
             claude_reading({'status': 'allowed', 'unifiedWindows': f.windows()},
                            f.moment)['week'], None),
            ('usageScopes is a list', f.week_of(scopes=[]), None),
            ('usageScopes without others', f.week_of(scopes={'claimed': f.entry(0.1)}), None),
            ('an entry without utilization',
             f.week_of(scopes=f.others({'at_limit': False})), None),
            ('at_limit is a string', f.week_of(scopes=f.others(f.entry(0.1, 'no'))), None),
            *((f'week {value!r}', f.week_of(week=value), None)
              for value in (True, '0.5', float('nan'), -1)),
        ]
        expect('claude week: all weekly limits count',
               [(label, got) for label, got, _want in weeks],
               [(label, want) for label, _got, want in weeks])

        f.put(f.record(10, 0.81))
        untouched = f.stored()
        keep_claude_reading(f.limited(status='new'), f.moment)
        keep_claude_reading(None, f.moment)
        expect('claude record stays without a reading', f.stored(), untouched)

        expect('claude overlapping runs keep the higher reading',
               [f.kept(f.record(10, 0.81), week=0.5), f.kept(f.record(10, 0.81), week=0.85),
                f.kept(f.record(10, 0.5, 'rejected'), week=0.4, status='allowed_warning'),
                f.kept(f.record(10, 0.4, 'allowed_warning'), week=0.5, status='rejected')],
               [f.record(10, 0.81), f.record(10, 0.85), f.record(10, 0.5, 'rejected'),
                f.record(10, 0.5, 'rejected')])
        expect('claude record in the future or not JSON is replaced',
               [f.kept(f.record(-60, 0.81), week=0.5), f.kept('{', week=0.5)],
               [f.record(120, 0.5)] * 2)
        expect('claude later run replaces the record',
               f.kept(f.record(10, 0.81, 'rejected'), minutes=5, week=0.2), f.record(5, 0.2))
        f.put(None)
        keep_claude_reading(f.limited(week=0.85), f.moment)
        keep_claude_reading(f.limited(week=0.5), f.moment.replace(microsecond=500000))
        expect('claude runs of one second overlap', json.loads(f.stored()), f.record(0, 0.85))
        no_week = {'status': 'allowed'}
        f.put(f.record(10, None))
        keep_claude_reading(f.limited(week=0.5), f.before(120))
        first_null = json.loads(f.stored())
        f.put(f.record(10, 0.5))
        keep_claude_reading(no_week, f.before(120))
        expect('claude overlapping runs keep a null week',
               [first_null, json.loads(f.stored())], [f.record(10, None)] * 2)
        expect('claude stored record that is not valid is replaced',
               [f.kept([], week=0.5), f.kept(f.record(10, True), week=0.5),
                f.kept(f.record(10, 0.9, 'new'), week=0.5)],
               [f.record(120, 0.5)] * 3)

        f.put(None)
        real_loader = globals()['load_orchestrator']
        globals()['load_orchestrator'] = f.no_orchestrator
        said = io.StringIO()
        try:
            with contextlib.redirect_stderr(said):
                keep_claude_reading(f.limited(), f.moment)
            raised = False
        except Failure:
            raised = True
        finally:
            globals()['load_orchestrator'] = real_loader
        expect('claude record with no orchestrator',
               (raised, said.getvalue(), f.stored()),
               (False, 'opencode_junior: Claude usage not kept: cannot load it\n', None))

        whole = f.stream(f.good, limit='allowed').replace(
            f.line('rate_limit_event', rate_limit_info={'status': 'allowed'}),
            f.event(f.limited()))
        began_file = f.out_path('began')
        r = f.launcher(*f.start, FAKE_CLAUDE_STREAM=whole, FAKE_CLAUDE_RUN=(
            f'date -u +%Y-%m-%dT%H:%M:%SZ > {shlex.quote(began_file)}; '
            'printf "%s\\n" "$FAKE_CLAUDE_STREAM"; sleep 2'))
        got = json.loads(f.stored() or b'{}')
        began = f.text('began').strip()
        expect('claude record has the start of the run',
               (r.returncode, sorted(got), got.get('week'),
                bool(got) and parse_utc(got['read']) <= parse_utc(began)),
               (0, ['read', 'status', 'week'], 0.4, True))

        f.put(None)
        r = f.launcher(*f.start, FAKE_CLAUDE_CODE='1',
                     FAKE_CLAUDE_OUT=f.stream(f.refused, limit='rejected'))
        got = json.loads(f.stored() or b'{}')
        expect('claude refused run keeps its reading',
               (r.returncode, f.did_not + 'usage limit' in r.stderr, got.get('status')),
               (1, True, 'rejected'))

        f.put(None)
        sound = f.launcher(*f.start, FAKE_CLAUDE_OUT=whole)
        f.put(None)
        os.mkdir(f.week_path)
        faulted = f.launcher(*f.start, FAKE_CLAUDE_OUT=whole)
        os.rmdir(f.week_path)
        extra_lines = [row for row in f.clean(faulted) if row not in f.clean(sound)]
        expect('claude record that cannot be written changes nothing',
               (faulted.returncode, f.header(faulted), len(extra_lines),
                all(row.startswith('opencode_junior: Claude usage not kept: ')
                    for row in extra_lines)),
               (sound.returncode, f.header(sound), 1, True))


def selftest_claude_5(expect):
    """The Claude refusals of start and continue."""
    with selftest_claude_fixtures() as f:
        refusals = [
            ('opus through OpenRouter',
             f.launcher('start', f.tmp, f.brief, '--model',
                      'openrouter/anthropic/claude-opus-5.5', '--parent', 'none'),
             'Claude runs only under Claude Code; start a reviewer with --model '
             'claude-code/claude-opus-5.6'),
            ('sonnet through OpenRouter',
             f.launcher('start', f.tmp, f.brief, '--model',
                      'openrouter/anthropic/claude-sonnet-5.5', '--parent', 'none'),
             'Claude runs only under Claude Code; start a reviewer with --model '
             'claude-code/claude-opus-5.6'),
            ('opus through Vercel',
             f.launcher('start', f.tmp, f.brief, '--model',
                      'vercel/anthropic/claude-opus-5.6', '--parent', 'none'),
             'Claude runs only under Claude Code; start a reviewer with --model '
             'claude-code/claude-opus-5.6'),
            ('a Claude senior',
             f.launcher('start', f.tmp, f.brief, '--agent', 'senior-engineer', '--model',
                      CLAUDE_OPUS, '--parent', 'none'),
             'only a pull-request-reviewer runs on Claude Opus through this launcher; '
             'start a senior on the default model'),
            ('a Claude junior',
             f.launcher('start', f.tmp, f.brief, '--model', CLAUDE_OPUS, '--parent', 'none'),
             'only a pull-request-reviewer runs on Claude Opus through this launcher; '
             'start a senior on the default model'),
            ('a detached Claude reviewer',
             f.launcher('start', f.tmp, f.brief, '--agent', 'pull-request-reviewer', '--model',
                      CLAUDE_OPUS, '--parent', 'none', '--detach', '--pull-request',
                      'o/r#1'),
             'a Claude Code reviewer runs in the foreground; drop --detach'),
            ('continue on OpenRouter',
             f.launcher('continue', f.tmp, f.openrouter_session, f.message, '--model',
                      'openrouter/anthropic/claude-opus-5.5'),
             'Claude runs only under Claude Code; start a reviewer with --model '
             'claude-code/claude-opus-5.6'),
            ('continue a Claude Code session',
             f.launcher('continue', f.tmp, f.claude_session, f.message),
             'a Claude Code session is not continued; start a new one'),
        ]
        expect('claude refusals',
               [(label, r.returncode, message in r.stderr, f.empty_state())
                for label, r, message in refusals],
               [(label, 1, True, (0, 0)) for label, _r, _m in refusals])


def selftest_claude_6(expect):
    """Resuming a reviewer's Claude Code session (#767), and its refusals."""
    with selftest_claude_fixtures() as f:
        def transcript(uuid_value, tree=f.tmp):
            for project in claude_project_name(tree):
                folder = os.path.join(f.env['HOME'], '.claude', 'projects', project)
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, uuid_value + '.jsonl'), 'w') as out_file:
                    out_file.write('{}\n')

        opus_resume = claude_session_id(f.claude_session)
        transcript(opus_resume)
        missing_session = 'ses_' + '1' * 26
        f.ids.mint(f.ledger, None, 'opencode', handle=missing_session, model=CLAUDE_OPUS,
                 agent_type=REVIEW_ROLE)
        senior_session = 'ses_' + '2' * 26
        f.ids.mint(f.ledger, None, 'opencode', handle=senior_session, model=CLAUDE_OPUS,
                 agent_type='senior-engineer')
        transcript(claude_session_id(senior_session))
        sonnet_session = 'ses_' + 'f' * 26
        f.ids.mint(f.ledger, None, 'opencode', handle=sonnet_session, model=CLAUDE_SONNET,
                 agent_type=REVIEW_ROLE)
        sonnet_resume = claude_session_id(sonnet_session)
        transcript(sonnet_resume)

        r = f.launcher(*f.start, '--resume', opus_resume, FAKE_CLAUDE_OUT=f.result())
        got = f.text('args').splitlines()
        expect('claude reviewer resumes its session',
               (r.returncode, '--resume' in got, '--session-id' in got,
                got[got.index('--resume') + 1] if '--resume' in got else None),
               (0, True, False, opus_resume))

        r = f.launcher(*f.start, '--resume', opus_resume, FAKE_CLAUDE_CODE='1')
        expect('a resumed claude run that exits 1 with no result object',
               (r.returncode, f.load_review_wait().RESUME_FAILED in r.stderr),
               (1, True))

        r = f.launcher(*f.start, '--resume', opus_resume, FAKE_CLAUDE_CODE='1',
                     FAKE_CLAUDE_OUT=f.result(is_error=True,
                                            subtype='error_during_execution',
                                            num_turns=0, total_cost_usd=0, result=''))
        expect('a resumed claude run that exits 1 with an error result before its first turn',
               (r.returncode, f.load_review_wait().RESUME_FAILED in r.stderr),
               (1, True))

        login = load_claude_login()
        login_path = login.path(f.module.default_state_path())

        def clear_login_hold():
            with contextlib.suppress(FileNotFoundError):
                os.unlink(login_path)

        clear_login_hold()
        r = f.launcher(*f.start, '--resume', opus_resume, FAKE_CLAUDE_OUT=f.result(
            is_error=True, num_turns=1, total_cost_usd=0, result='Failed to authenticate'))
        held = login.read(login_path)
        first_ok = (held is not None and login.parse_time(held.get('since')) is not None
                    and isinstance(held.get('session'), str))
        clear_login_hold()
        r2 = f.launcher(*f.start, '--resume', opus_resume, FAKE_CLAUDE_CODE='1',
                        FAKE_CLAUDE_OUT='',
                        FAKE_CLAUDE_RUN='echo "Failed to authenticate" >&2')
        held2 = login.read(login_path)
        second_ok = (held2 is not None and login.parse_time(held2.get('since')) is not None
                     and isinstance(held2.get('session'), str))
        clear_login_hold()
        expect('a resumed claude run whose login is refused writes the hold',
               (r.returncode, f.load_review_wait().RESUME_FAILED in r.stderr, first_ok,
                r2.returncode, f.load_review_wait().RESUME_FAILED in r2.stderr, second_ok),
               (1, True, True, 1, True, True))

        many = {'totalCount': 0, 'nodes': []}
        node = {'state': 'OPEN', 'isDraft': True, 'isCrossRepository': False,
                'body': 'Security: no', 'lastEditedAt': None, 'createdAt': '',
                'author': {'__typename': 'User', 'login': 'calef'},
                'labels': many, 'files': many, 'closingIssuesReferences': many,
                'comments': {'nodes': []}, 'reviews': {'nodes': []}}
        fake_gh = os.path.join(f.tmp, 'fake-gh')
        with open(fake_gh, 'w') as out_file:
            out_file.write(f'#!{sys.executable}\n'
                    'import json, sys\n'
                    'args = sys.argv[1:]\n'
                    'if "graphql" in args:\n'
                    f'    print(json.dumps({{"data": {{"repository": {{"pullRequest": '
                    f'{node!r}}}}}}}))\n'
                    'elif "--slurp" in args:\n'
                    '    print("[[]]")\n'
                    'else:\n'
                    '    print("calef")\n')
        os.chmod(fake_gh, 0o755)
        ghdir = os.path.join(f.tmp, 'ghbin')
        os.makedirs(ghdir, exist_ok=True)
        os.symlink(fake_gh, os.path.join(ghdir, 'gh'))
        gh_path = ghdir + os.pathsep + f.env['PATH']
        sonnet_brief = os.path.join(f.tmp, 'sonnet-brief.md')
        with open(sonnet_brief, 'w', encoding='utf-8') as out_file:
            out_file.write('plan https://github.com/o/r/pull/9\n\n'
                    + f.load_review_wait().CONTINUED_PLAN_NOTE.format(
                        url='https://github.com/o/r/pull/9#pullrequestreview-1'))
        sonnet_args = ['start', f.tmp, sonnet_brief, '--agent', 'pull-request-reviewer',
                       '--model', CLAUDE_SONNET, '--parent', 'none']
        r = f.launcher(*sonnet_args, '--resume', sonnet_resume, FAKE_CLAUDE_OUT=f.result(),
                     PATH=gh_path)
        got = f.text('args').splitlines()
        expect('a Sonnet plan brief with the continued note runs with --resume',
               (r.returncode, '--resume' in got, '--session-id' in got,
                got[got.index('--resume') + 1] if '--resume' in got else None),
               (0, True, False, sonnet_resume))
        before_args = f.text('args')
        r = f.launcher(*sonnet_args, FAKE_CLAUDE_OUT=f.result(), PATH=gh_path)
        expect('a Sonnet plan brief with the continued note is refused without --resume',
               (r.returncode, 'a review on Claude Sonnet is refused: the brief is not one plan '
                'line; start it with --model claude-code/claude-opus-5.6' in r.stderr,
                f.text('args') == before_args),
               (1, True, True))

        refusals = [
            ('resume with a missing transcript',
             f.launcher(*f.start, '--resume', claude_session_id(missing_session),
                      FAKE_CLAUDE_OUT=f.result()),
             f'cannot resume Claude Code session {claude_session_id(missing_session)}'),
            ('resume a ledger row that is not a reviewer',
             f.launcher(*f.start, '--resume', claude_session_id(senior_session),
                      FAKE_CLAUDE_OUT=f.result()),
             f'cannot resume Claude Code session {claude_session_id(senior_session)}'),
            ('resume on a different model',
             f.launcher('start', f.tmp, f.brief, '--agent', 'pull-request-reviewer', '--model',
                      CLAUDE_OPUS_FALLBACK, '--parent', 'none', '--resume', opus_resume,
                      FAKE_CLAUDE_OUT=f.result()),
             f'cannot resume Claude Code session {opus_resume}'),
            ('resume a detached start',
             f.launcher(*f.start, '--resume', opus_resume, '--detach', '--pull-request',
                      'o/r#1', FAKE_CLAUDE_OUT=f.result()),
             '--resume needs a foreground pull-request-reviewer start on a Claude Code '
             'model'),
            ('resume with a bad UUID',
             f.launcher(*f.start, '--resume', 'not-a-uuid', FAKE_CLAUDE_OUT=f.result()),
             "bad --resume 'not-a-uuid'"),
        ]
        expect('claude resume refusals',
               [(label, r.returncode, message in r.stderr, f.empty_state())
                for label, r, message in refusals],
               [(label, 1, True, (0, 0)) for label, _r, _m in refusals])


def selftest_claude_login(expect):
    """The Claude Code login hold, its refusal, the probe and the drain."""
    with selftest_claude_fixtures() as f:
        login = load_claude_login()
        login_path = login.path(f.module.default_state_path())

        def clear():
            with contextlib.suppress(FileNotFoundError):
                os.unlink(login_path)

        def record():
            return login.read(login_path)

        def put(minutes=5, **fields):
            clear()
            login.write(login_path, {
                'since': login.stamp(utc_clock() - datetime.timedelta(minutes=minutes)),
                **fields})

        auth_failure = f.result(is_error=True, num_turns=1, total_cost_usd=0,
                                result='Failed to authenticate')
        good_result = f.result(result='OK.')

        clear()
        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=auth_failure)
        held = record()
        first_ok = (held is not None and login.parse_time(held.get('since')) is not None
                    and isinstance(held.get('session'), str)
                    and not any(key in held for key in ('until', 'ended_by', 'probed')))
        clear()
        r2 = f.launcher(*f.start, FAKE_CLAUDE_CODE='1', FAKE_CLAUDE_OUT='',
                        FAKE_CLAUDE_RUN='echo "Failed to authenticate" >&2')
        held2 = record()
        second_ok = (held2 is not None and login.parse_time(held2.get('since')) is not None
                     and isinstance(held2.get('session'), str))
        expect('claude login: a login refusal writes the hold',
               (r.returncode, first_ok, r2.returncode, second_ok),
               (1, True, 1, True))

        clear()
        f.launcher(*f.start, FAKE_CLAUDE_OUT=auth_failure)
        before_args = f.text('args')
        second = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result())
        expect('claude login: a second start is refused while the hold stands',
               (second.returncode, 'Claude Code login is held since' in second.stderr,
                f.text('args') == before_args),
               (2, True, True))

        clear()
        put(minutes=5)
        since = record()['since']
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=auth_failure)
        after = record()
        expect('claude login: the probe keeps the hold while the login fails',
               (r.returncode, f'claude-login held since {since}' in r.stdout,
                after is not None and after.get('since') == since,
                login.parse_time(after.get('probed')) is not None,
                'until' not in after),
               (1, True, True, True, True))

        clear()
        put(minutes=5)
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=good_result)
        after = record()
        expect('claude login: an answered probe ends the hold',
               (r.returncode, 'claude-login answers' in r.stdout,
                after is not None and login.parse_time(after.get('until')) is not None,
                after.get('ended_by') == 'answer',
                login.parse_time(after.get('probed')) is not None,
                login.standing(login_path)),
               (0, True, True, True, True, None))

        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result())
        expect('claude login: a start runs after the probe answers',
               (r.returncode, 'claude-opus-5-6' in f.text('args')),
               (0, True))

        clear()
        put(minutes=5)
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=good_result)
        argv = f.text('args').splitlines()
        wanted = ['-p', '--model', 'claude-haiku-5-5', '--max-turns', '1', '--tools',
                  '--no-session-persistence']
        settings = (json.loads(argv[argv.index('--settings') + 1])
                    if '--settings' in argv else None)
        expect('claude login: the probe asks at haiku with no tools',
               (r.returncode, all(word in argv for word in wanted), settings),
               (0, True, {'switchModelsOnFlag': False, 'disableAllHooks': True}))

        r = f.launcher('claude-probe', OPENCODE_JUNIOR_LAUNCHED='1',
                       FAKE_CLAUDE_OUT=good_result)
        expect('claude login: the probe is refused inside a lane session',
               (r.returncode, r.stderr.splitlines()[:1]),
               (1, ['opencode_junior: claude-probe is refused inside a lane session: a session '
                    'the launcher started cannot start another']))

        clear()
        r1 = f.launcher(*f.start, FAKE_CLAUDE_OUT=f.result(
            is_error=True, num_turns=1, total_cost_usd=0, result='usage limit'))
        no1 = record() is None
        clear()
        r2 = f.launcher(*f.start, FAKE_CLAUDE_CODE='1', FAKE_CLAUDE_OUT='',
                        FAKE_CLAUDE_RUN='echo "boom" >&2')
        no2 = record() is None
        expect('claude login: a refusal for another reason writes no hold',
               (r1.returncode, no1, r2.returncode, no2),
               (1, True, 1, True))

        clear()
        put(minutes=5)
        state_path = f.module.default_state_path()
        f.module.enqueue(state_path, {
            'worktree': f.tmp, 'brief': f.brief, 'model': CLAUDE_OPUS,
            'agent': REVIEW_ROLE, 'parent': 'none', 'detach': False,
        }, 'o', 'o/r#1', 'queued')
        f.module.enqueue(state_path, {
            'worktree': f.tmp, 'brief': f.brief, 'parent': 'none', 'detach': False,
        }, 'o', 'o/r#2', 'queued')
        r = f.launcher('drain', FAKE_OPENCODE_SAY='done')
        expect('claude login: a drain drops a held Claude start and starts the next entry',
               (r.returncode,
                'opencode_junior: dropped the queued start of o/r#1: Claude Code login is held '
                'since' in r.stderr,
                f.module.snapshot(state_path)['queue'], 'done' in r.stdout),
               (0, True, [], True))

        clear()
        put(minutes=5)
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=f.result(
            is_error=True, num_turns=1, total_cost_usd=0, result='the request failed'))
        expect('claude login: a failed probe result that is not a refusal keeps the hold',
               (r.returncode, 'claude-login unknown' in r.stdout,
                login.standing(login_path) is not None,
                'the request failed' in r.stderr.splitlines()),
               (1, True, True, True))

        clear()
        put(minutes=5)
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=f.result(
            is_error=True, num_turns=1, total_cost_usd=0,
            result='Not logged in \u00b7 Please run /login'))
        expect('claude login: a please-run-login refusal keeps the hold',
               (r.returncode, 'claude-login held since' in r.stdout,
                login.standing(login_path) is not None),
               (1, True, True))

        clear()
        put(minutes=5)
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=f.result(
            is_error=True, num_turns=1, total_cost_usd=0, result='usage limit reached'))
        after = record()
        expect('claude login: a usage-limit result ends the hold',
               (r.returncode, 'claude-login answers' in r.stdout,
                after is not None and after.get('ended_by') == 'answer',
                login.standing(login_path)),
               (0, True, True, None))

        clear()
        os.makedirs(login_path)
        r = f.launcher(*f.start, FAKE_CLAUDE_OUT=auth_failure)
        os.rmdir(login_path)
        expect('claude login: a refused start whose hold cannot be written still fails',
               (r.returncode,
                'opencode_junior: Claude Code did not start the reviewer: Failed to authenticate'
                in r.stderr.splitlines(),
                any(line.startswith('opencode_junior: Claude login hold not kept:')
                    for line in r.stderr.splitlines())),
               (1, True, True))

        clear()
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT=auth_failure)
        expect('claude login: a probe refused with no hold standing prints failed',
               (r.returncode, r.stdout.splitlines(), record()),
               (1, ['claude-login failed'], None))

        clear()
        r = f.launcher('claude-probe', FAKE_CLAUDE_OUT='not json', FAKE_CLAUDE_CODE='1',
                       FAKE_CLAUDE_RUN='echo first line >&2; echo last line >&2')
        expect('claude login: an unknown probe with no result object prints the last stderr line',
               (r.returncode, r.stdout.splitlines(), r.stderr.splitlines()),
               (1, ['claude-login unknown'], ['last line']))

        clear()
        missing = os.path.join(f.tmp, 'missing-claude')
        r = f.launcher('claude-probe', CLAUDE_BIN=missing, FAKE_CLAUDE_OUT=good_result)
        expect('claude login: a probe whose binary cannot run prints the exception',
               (r.returncode, r.stdout.splitlines(), len(r.stderr.splitlines()),
                missing in r.stderr, 'No such file or directory' in r.stderr),
               (1, ['claude-login unknown'], 1, True, True))


# Names: selftest_sonnet_senior_fixtures, selftest_sonnet_senior_1 to
# selftest_sonnet_senior_10 and the parts sonnet-senior-1 to sonnet-senior-10 are
# provisional, minted 2026-12-30 (UTC) by lane/1048-hand-off-sonnet-parts.
@contextlib.contextmanager
def selftest_sonnet_senior_fixtures():
    """The fixtures of the sonnet-senior cases: a worktree, a brief, a policy, a
    stand-in gh and claude, and helpers that run the launcher."""
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'CLAUDE_BIN', 'PATH', 'FAKE_CLAUDE_OUT', 'FAKE_CLAUDE_CODE',
             'FAKE_CLAUDE_ERR', 'FAKE_CLAUDE_RUN', 'FAKE_CLAUDE_DIR', 'OPENCODE_BIN',
             'FAKE_OPENCODE_SAY', 'OPENROUTER_API_KEY', 'HOME')
    previous = {name: os.environ.get(name) for name in names}
    script = os.path.abspath(__file__)
    agent_id = os.path.join(os.path.dirname(script), 'agent_id')
    q = shlex.quote
    watched = []
    stand_in_gh = r'''
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
with open(os.path.join(ROOT, 'gh-calls'), 'a') as f:
    f.write(' '.join(args[:2]) + '\n')
if args[:3] == ['api', '--paginate', '--slurp']:
    if os.path.exists(os.path.join(ROOT, 'gh-fails')):
        sys.exit('gh: no')
    path = os.path.join(ROOT, 'rest-%s-%s.json' % tuple(args[3].split('/')[-2:]))
    found = []
    if os.path.exists(path):
        with open(path) as f:
            found = json.load(f)
    print(json.dumps([found]))
    sys.exit(0)
if args[:2] == ['api', 'graphql'] and any(word.startswith('ids[]=') for word in args):
    with open(os.path.join(ROOT, 'item-edits.json')) as f:
        edits = json.load(f)
    ids = [word.removeprefix('ids[]=') for word in args if word.startswith('ids[]=')]
    print(json.dumps([edits[one] for one in ids if one in edits]))
    sys.exit(0)
if args[:2] == ['api', '--paginate']:
    if os.path.exists(os.path.join(ROOT, 'gh-fails')):
        sys.exit('gh: no')
    print('member')
    sys.exit(0)


def proof_answer(one):
    number = one['number']
    names = [{'name': name} for name in one['labels']]
    query = next((word for word in args if word.startswith('query=')), '')
    if 'issues(first:' in query:
        node = {'number': number, 'title': 't', 'labels': {'nodes': names},
                'assignees': {'nodes': []}, 'createdAt': '2026-01-01T00:00:00Z',
                'body': one['body'], 'comments': {'nodes': []},
                'author': {'__typename': 'User', 'login': 'member'}}
        return json.dumps([{'data': {'repository': {'issues': {'nodes': [node]}}}}])
    if 'closedByPullRequestsReferences' in query:
        empty = {'nodes': []}
        return json.dumps({'data': {'repository': {'issue': {
            'blockedBy': empty, 'closedByPullRequestsReferences': empty,
            'timelineItems': empty}}}})
    if args[:2] == ['issue', 'list']:
        return json.dumps([{'number': number, 'body': one['body'], 'blockedBy': {'nodes': []},
                            'author': {'login': 'member', 'is_bot': False}, 'labels': names}])
    if args[:2] == ['pr', 'list']:
        return '[]'
    path = 'repos/o/r/issues/%d' % number
    if args[:2] == ['api', path]:
        return json.dumps({'number': number, 'author': 'member', 'author_type': 'User',
                           'labels': one['labels'], 'pull_request': False})
    if args[0] == 'api' and args[1].startswith(path + '/timeline?'):
        events = [{'event': 'labeled', 'created_at': '2026-01-01T01:00:00Z',
                   'label': 'security', 'actor': {'login': one['actor'], 'type': 'User'},
                   'app': False}]
        return ''.join(json.dumps(found) + '\n' for found in [len(events), *events])
    return None


if os.path.exists(os.path.join(ROOT, 'proof.json')) \
        and not os.path.exists(os.path.join(ROOT, 'gh-fails')):
    with open(os.path.join(ROOT, 'proof.json')) as f:
        answer = proof_answer(json.load(f))
    if answer is not None:
        print(answer)
        sys.exit(0)
issue = len(args) == 2 and args[0] == 'api' and args[1].startswith('repos/')
if issue:
    with open(os.path.join(ROOT, 'issue-calls'), 'a') as f:
        f.write(args[1] + '\\n')
if os.path.exists(os.path.join(ROOT, 'gh-fails')):
    sys.exit('gh: no')
if issue:
    with open(os.path.join(ROOT, args[1].replace('/', '-') + '.json')) as f:
        print(f.read())
    sys.exit(0)
if sys.argv[1:3] == ['pr', 'view']:
    with open(os.path.join(ROOT, 'pr-%s.json' % sys.argv[3])) as f:
        print(json.dumps({'state': json.load(f)['state']}))
    sys.exit(0)
words = dict(word.split('=', 1) for word in args if '=' in word)
tokens = re.findall(r'\w+|[{}()]|[^\s\w{}()]+', words['query'])


def past(i):
    depth = 0
    while True:
        depth += {'(': 1, ')': -1}.get(tokens[i], 0)
        i += 1
        if not depth:
            return i


def selection(i):
    tree, i = {}, i + 1
    while tokens[i] != '}':
        name, i = tokens[i], i + 1
        if name == '...':
            if tokens[i] == 'on':
                i += 1
                if tokens[i] not in ('{', '}'):
                    i += 1
            sub = {}
            if tokens[i] == '{':
                sub, i = selection(i)
            tree.update(sub)
            continue
        if tokens[i] == '(':
            i = past(i)
        sub = {}
        if tokens[i] == '{':
            sub, i = selection(i)
        tree[name] = sub
    return tree, i + 1


def prune(value, tree):
    if isinstance(value, list):
        return [prune(one, tree) for one in value]
    if isinstance(value, dict):
        return {key: prune(value[key], sub) if sub else value[key]
                for key, sub in tree.items() if key in value}
    return value


with open(os.path.join(ROOT, 'pr-calls'), 'a') as f:
    f.write(words.get('after', 'first') + '\n')
with open(os.path.join(ROOT, 'pr-%s.json' % words['number'])) as f:
    node = json.load(f)
if 'after' in words:
    node = node['later'].get(words['after']) or sys.exit('gh: no page')
tree = selection(past(tokens.index('(')))[0]
print(json.dumps({'data': prune({'repository': {'pullRequest': node}}, tree)}))
'''
    member = {'__typename': 'User', 'login': 'member'}
    app = {'__typename': 'Bot', 'login': 'nifeos-agents'}
    outsider = {'__typename': 'User', 'login': 'stranger'}
    stop = 'STOP sonnet-fallback'
    body = '**Lane:** `lane/x` \u00b7 **Owner:** `none` since t\n\nSecurity: no\n'

    def when(hour):
        return f'2026-01-01T{hour:02d}:00:00Z'

    def said(hour, text, author=member):
        return {'createdAt': when(hour), 'body': text, 'author': author}

    def raises_failure(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    def reviewed(hour, text, author=member):
        return {'submittedAt': when(hour), 'body': text, 'author': author}

    def listed(key, values, total=None):
        return {'totalCount': len(values) if total is None else total,
                'nodes': [{key: value} for value in values]}

    def pull(comments=None, reviews=(), **changes):
        node = {'state': 'OPEN', 'isDraft': True, 'isCrossRepository': False, 'body': body,
                'lastEditedAt': None, 'createdAt': when(0), 'author': member,
                'labels': listed('name', []), 'files': listed('path', []),
                'closingIssuesReferences': {'totalCount': 0, 'nodes': []},
                'comments': {'nodes': [said(1, stop)] if comments is None else list(comments)},
                'reviews': {'nodes': list(reviews)},
                'timelineItems': {'nodes': []}}
        node.update(changes)
        return node

    try:
        with tempfile.TemporaryDirectory() as tmp:
            # a home of its own, so that no file above the folder is named to a run
            os.environ['HOME'] = os.path.realpath(tmp)
            os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, 'cache')
            os.environ['XDG_STATE_HOME'] = os.path.join(tmp, 'state')
            os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(tmp, 'agents.jsonl')
            policy = os.path.join(tmp, 'policy.toml')

            # what `claude_seniors` of the policy holds, as TOML; None for no key
            bound_of = [None]
            # further lines of `[host]`
            host_lines = ['']

            def slots(count):
                key = '' if bound_of[0] is None else f'claude_seniors = {bound_of[0]}\n'
                key += host_lines[0]
                with open(policy, 'w', encoding='utf-8') as f:
                    f.write(f'[host]\nhelpers_per_slot = 0\nslots = {count}\nper_owner = 9\ndisk_floor_gb = 0\n'
                            f'reserve_usd = 1.0\n{key}\n[remediate]\nprune_command = ""\n')

            def bound(value):
                bound_of[0] = value
                slots(9)

            slots(9)
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            bindir = os.path.join(tmp, 'bin')
            os.mkdir(bindir)
            with open(os.path.join(bindir, 'gh'), 'w') as f:
                f.write(f'#!{sys.executable}\n{stand_in_gh}')
            os.chmod(os.path.join(bindir, 'gh'), 0o755)
            fake = os.path.join(tmp, 'fake_claude')
            with open(fake, 'w') as f:
                f.write('#!/bin/sh\n'
                        'echo run >> "$FAKE_CLAUDE_DIR/runs"\n'
                        'printf "%s\\n" "$@" > "$FAKE_CLAUDE_DIR/args"\n'
                        'cat > "$FAKE_CLAUDE_DIR/stdin"\n'
                        'if [ -n "$FAKE_CLAUDE_RUN" ]; then sh -c "$FAKE_CLAUDE_RUN"; fi\n'
                        'printf "%s" "$FAKE_CLAUDE_ERR" >&2\n'
                        'printf "%s" "$FAKE_CLAUDE_OUT"\n'
                        'exit "${FAKE_CLAUDE_CODE:-0}"\n')
            os.chmod(fake, 0o755)
            os.environ['CLAUDE_BIN'] = fake
            os.environ['PATH'] = bindir + os.pathsep + os.environ['PATH']
            os.environ['FAKE_CLAUDE_DIR'] = tmp
            os.environ['FAKE_CLAUDE_OUT'] = json.dumps(
                {'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 9,
                 'total_cost_usd': 0.1, 'result': 'done'})
            for name in ('FAKE_CLAUDE_CODE', 'FAKE_CLAUDE_ERR', 'FAKE_CLAUDE_RUN'):
                os.environ.pop(name, None)
            tree = os.path.join(tmp, 'tree')
            git_env = {key: value for key, value in os.environ.items()
                       if not key.startswith('GIT_')}
            for words in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, 'remote', 'add', 'origin', 'https://github.com/o/r.git'],
                          ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=git_env, check=True, capture_output=True)
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write('plan-review of o/r#9: carry on')
            ids = load_agent_id()
            orchestrator = load_orchestrator()
            parent = ids.mint(ids.default_ledger(), None, 'claude-code')

            def put(number, node):
                with open(os.path.join(tmp, f'pr-{number}.json'), 'w') as f:
                    json.dump(node, f)

            def put_repo(repository, answer=None):
                with open(os.path.join(tmp, 'repos-' + repository.replace('/', '-') + '.json'),
                          'w') as f:
                    json.dump({'private': False} if answer is None else answer, f)

            for name in ('o/r', 'nifeos/agent_workflow', 'nifeos/nife'):
                put_repo(name)

            def read(name):
                try:
                    with open(os.path.join(tmp, name)) as f:
                        return f.read()
                except FileNotFoundError:
                    return ''

            def forget(*found):
                for name in found:
                    with contextlib.suppress(FileNotFoundError):
                        os.unlink(os.path.join(tmp, name))

            def words_of(pull_request):
                return ['start', tree, brief, '--agent', 'senior-engineer', '--parent', parent,
                        '--model', CLAUDE_SONNET, '--detach', '--pull-request', pull_request]

            def run(*args, **extra):
                r = subprocess.run([script, *args], env=dict(os.environ, **extra), text=True,
                                   stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
                r.stderr = drop_no_limit_line(r.stderr)
                return r

            def start(pull_request, **extra):
                r = run(*words_of(pull_request), **extra)
                session = session_of_text(r.stdout)
                if session:
                    watched.append(session)
                return r, session

            def until(test):
                for _ in range(600):
                    if test():
                        return True
                    time.sleep(0.05)
                return False

            def ended(session):
                if session is None:
                    return {}
                until(lambda: not launcher_running(session))
                return read_state(session_path(session, '.json')) or {}

            def rows():
                state = orchestrator.snapshot(orchestrator.default_state_path())
                return len(state['rows']), len(state['queue'])

            def said_by(r):
                return r.returncode, r.stderr.split('\n')[0]

            def refused(reason):
                return 2, f'opencode_junior: sonnet senior refused: {reason}'

            def proof(node, pull_request='o/r#2'):
                """The refusal's reason for `node`, or None when the senior would start."""
                put(pull_request.split('#')[1], node)
                try:
                    os.close(refuse_sonnet_start(pull_request, mint_session()))
                except SeniorRefused as err:
                    return str(err).replace('sonnet senior refused: ', '', 1)
                return None

            def lock_free(pull_request):
                try:
                    os.close(senior_lock(pull_request, 'Sonnet'))
                except SeniorRefused:
                    return False
                return True

            def session_file(session, **fields):
                write_state(session_path(session, '.json'), dict(fields, session=session))

            none = 'no trusted STOP sonnet-fallback line'
            issue = {'number': 156, 'repository': {'nameWithOwner': 'nifeos/agent_workflow'},
                     'labels': listed('name', [])}
            draft = 'it is not an open draft'
            ours = 'its branch or its author is not ours'
            asked = 'an Ask: waits for its ruling'
            secure = body.replace('Security: no', 'Security: yes (a token)')
            lane = body.replace('Security: no\n', '')
            lane_body = body.replace('Security: no\n', '')
            opus_only = ('only a pull-request-reviewer runs on Claude Opus through this launcher; '
                         'start a senior on the default model')
            not_shown = ('it is not shown to be a security lane; apply the test in '
                         'script/senior_model, then add a Security: yes line or start a senior on '
                         'the default model')
            not_a_line = 'its class is not stated by one line that begins Security: yes'
            principal = '; the principal starts the senior of a private report'
            fork = 'o/fork-ghsa-aaaa-bbbb-cccc'
            labelled = [{'name': 'security'}]
            yes_body = 'Security: yes (a token)\n'
            blocker = 'ses_' + 'd' * 26
            started_well = (0, '', 0)
            states_dir = os.path.dirname(session_path('x', '.json'))
            def review_words(number, text=None):
                path = os.path.join(tmp, f'review-{number}.md')
                with open(path, 'w') as f:
                    f.write(text or f'plan https://github.com/o/r/pull/{number}\n')
                return ['start', tree, path, '--agent', REVIEW_ROLE, '--parent', parent,
                        '--model', CLAUDE_SONNET]
            def paged(count, last='README.md', **later):
                """What a pull request of `count` files changes in `pull`, `last` being the path of
                the last one. `later` holds changes to the node of its last page."""
                paths = [f'src/{n}' for n in range(count - 1)] + [last]
                parts = [paths[at:at + 100] for at in range(0, count, 100)]
                nodes = [{'headRefOid': 'a' * 40, 'changedFiles': count, 'files': dict(
                    listed('path', part, total=min(count, 3000)),
                    pageInfo={'hasNextPage': n < len(parts), 'endCursor': f'p{n}'})}
                         for n, part in enumerate(parts, 1)]
                nodes[-1].update(later)
                return dict(nodes[0], later={f'p{n}': node for n, node in enumerate(nodes[1:], 1)})
            def reads_of(thunk):
                """What `thunk` gives, and the pages that it read."""
                forget('pr-calls')
                return thunk(), read('pr-calls').split()
            def repository(name):
                path = os.path.join(tmp, name)
                for words in (['init', '-q', '-b', 'lane/x', path],
                              ['-C', path, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                               'commit', '-q', '--allow-empty', '-m', 'x']):
                    subprocess.run(['git', *words], env=git_env, check=True, capture_output=True)
                return path
            other_tree = repository('tree2')
            def flash_words(pull_request, worktree=tree):
                return ['start', worktree, brief, '--agent', 'senior-engineer', '--parent', parent,
                        '--detach', '--pull-request', pull_request]
            def opus_words(pull_request, worktree=tree):
                return [*flash_words(pull_request, worktree), '--model', CLAUDE_OPUS]
            def without(words, *options):
                words = list(words)
                for option in options:
                    at = words.index(option)
                    del words[at:at + (1 if option == '--detach' else 2)]
                return words
            def environment(**extra):
                # FAKE_OPENCODE_SAY makes the stand-in for opencode exit at once.
                env = dict(os.environ, OPENCODE_BIN=STAND_IN, FAKE_OPENCODE_SAY='done', **extra)
                env.pop('OPENROUTER_API_KEY', None)
                return env
            def forged(words, **extra):
                r = subprocess.run([script, *words], env=environment(**extra), text=True,
                                   stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
                r.stderr = drop_no_limit_line(r.stderr)
                return r
            def begin(words, **extra):
                r = forged(words, **extra)
                session = session_of_text(r.stdout)
                if session:
                    watched.append(session)
                return r, session
            def finished(words, **extra):
                """`(exit code, first line of stderr, the run's own exit)`, once it has ended."""
                r, session = begin(words, **extra)
                return (*said_by(r), ended(session).get('exit'))
            def refused_by(line):
                return 2, f'opencode_junior: {line}'
            def secured(**changes):
                return pull(**dict({'comments': [], 'body': secure}, **changes))
            def opus_proof(node, pull_request='o/r#41'):
                """The refusal's reason for `node`, or None when the Opus senior would start."""
                put(pull_request.split('#')[1], node)
                try:
                    os.close(refuse_claude_start(CLAUDE_OPUS, pull_request, mint_session()))
                except SeniorRefused as err:
                    return str(err).replace('opus senior refused: ', '', 1)
                return None
            def held_file(session, suffix):
                return take_lock(session_path(session, suffix))
            def live(session, **fields):
                """A session state of a running launcher; the descriptor of its lock."""
                session_file(session, status='running', **fields)
                return held_file(session, '.lock')
            def gone_live(session, fd):
                os.close(fd)
                os.unlink(session_path(session, '.json'))
            def private(why):
                return why + ', and its repository is private' + principal
            def flash_refused(why):
                return (*refused_by('senior refused: ' + why), None)
            def sonnet_refused(why):
                return (*refused_by('sonnet senior refused: ' + why), None)
            def review_brief(name, text, *extra):
                path = os.path.join(tmp, name)
                with open(path, 'w') as f:
                    f.write(text)
                return ['start', tree, path, '--agent', REVIEW_ROLE, '--parent', parent, *extra]
            def free(*thunks):
                for thunk in thunks:
                    try:
                        os.close(thunk())
                    except (SeniorRefused, Failure, BlockingIOError):
                        return False
                return True
            def states():
                directory = os.path.dirname(session_path('x', '.json'))
                return sorted(name for name in os.listdir(directory) if name.endswith('.json'))
            def put_issue(issue, without_key=None, **changes):
                repository, _, number = issue.rpartition('#')
                answer = dict({'number': int(number), 'body': 'A task.', 'labels': [],
                               'user': {'login': 'member'}}, **changes)
                answer.pop(without_key, None)
                name = f'repos/{repository}/issues/{number}'.replace('/', '-')
                with open(os.path.join(tmp, name + '.json'), 'w') as f:
                    json.dump(answer, f)
            def issue_words(issue):
                return ['start', tree, brief, '--agent', 'senior-engineer', '--parent', parent,
                        '--issue', issue]
            def recorded():
                return states(), len(ids.read_rows(ids.default_ledger())), rows()
            def refused_issue(issue, **changes):
                put_issue(issue, **changes)
                before = recorded()
                r = forged(issue_words(issue))
                return (r.returncode, r.stderr.splitlines(), session_of_text(r.stdout),
                        recorded() == before)
            def told(line):
                return 2, [f'opencode_junior: {line}'], None, True
            def started_issue(**changes):
                put_issue('o/r#7', **changes)
                return said_by(forged(issue_words('o/r#7')))
            def time_at(seconds):
                return utc_stamp(utc_clock() + datetime.timedelta(seconds=seconds))
            def key_in_host(until=None):
                text = 'unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n'
                if until is not None:
                    text += f'claude_standard_until = "{until}"\n'
                host_lines[0] = text
                slots(9)
            def write_usage(read_at=None, status='allowed', week=0.1):
                write_launchable(claude_week_path(orchestrator), {
                    'read': utc_stamp(read_at or (utc_clock() - datetime.timedelta(minutes=1))),
                    'status': status, 'week': week})
            def clean_room():
                try:
                    names = os.listdir(states_dir)
                except FileNotFoundError:
                    names = []
                for name in names:
                    if name.endswith('.json'):
                        with contextlib.suppress(FileNotFoundError):
                            os.unlink(os.path.join(states_dir, name))
                write_usage()
            def set_reviews(entries):
                path = orchestrator.default_state_path()
                state = orchestrator.snapshot(path)
                state['reviews'] = entries
                orchestrator.save_state(path, state)
            def read_bytes(path):
                try:
                    with open(path, 'rb') as f:
                        return f.read()
                except FileNotFoundError:
                    return None
            def room_files():
                try:
                    names = sorted(name for name in os.listdir(states_dir)
                                   if name.endswith('.json'))
                    session_map = {name: read_bytes(os.path.join(states_dir, name))
                                   for name in names}
                except FileNotFoundError:
                    session_map = None
                return (session_map, read_bytes(orchestrator.default_state_path()),
                        read_bytes(policy), read_bytes(claude_week_path(orchestrator)))
            def put_proof(number, labels=('triaged', 'security'), actor='member',
                          body='A task.'):
                with open(os.path.join(tmp, 'proof.json'), 'w') as f:
                    json.dump({'number': number, 'labels': list(labels), 'actor': actor,
                               'body': body}, f)
            yield types.SimpleNamespace(
                script=script, agent_id=agent_id, q=q, watched=watched, tmp=tmp, policy=policy,
                tree=tree, brief=brief, ids=ids, orchestrator=orchestrator, parent=parent,
                bound_of=bound_of, host_lines=host_lines, slots=slots, bound=bound, put=put,
                put_repo=put_repo, read=read, forget=forget, words_of=words_of, run=run,
                start=start, until=until, ended=ended, rows=rows, said_by=said_by,
                refused=refused, proof=proof, lock_free=lock_free, session_file=session_file,
                states_dir=states_dir, member=member, app=app, outsider=outsider, stop=stop,
                body=body, when=when, said=said, raises_failure=raises_failure, reviewed=reviewed,
                listed=listed, pull=pull, issue=issue, draft=draft, ours=ours, asked=asked,
                none=none, secure=secure, lane=lane, lane_body=lane_body, secured=secured,
                opus_only=opus_only, not_shown=not_shown, not_a_line=not_a_line,
                principal=principal, fork=fork, labelled=labelled, yes_body=yes_body,
                blocker=blocker, started_well=started_well, other_tree=other_tree,
                review_words=review_words, paged=paged, reads_of=reads_of, free=free,
                states=states, put_issue=put_issue, issue_words=issue_words, recorded=recorded,
                refused_issue=refused_issue, told=told, started_issue=started_issue,
                time_at=time_at, key_in_host=key_in_host, write_usage=write_usage,
                clean_room=clean_room, set_reviews=set_reviews, read_bytes=read_bytes,
                room_files=room_files, put_proof=put_proof, repository=repository,
                flash_words=flash_words, opus_words=opus_words, without=without,
                environment=environment, forged=forged, begin=begin, finished=finished,
                refused_by=refused_by, opus_proof=opus_proof, held_file=held_file, live=live,
                gone_live=gone_live, private=private, flash_refused=flash_refused,
                sonnet_refused=sonnet_refused, review_brief=review_brief)
    finally:
        for session in watched:
            state = read_state(session_path(session, '.json'))
            if state is not None and launcher_running(session):
                with contextlib.suppress(ProcessLookupError, PermissionError, TypeError):
                    os.kill(state['launcher_pid'], signal.SIGTERM)
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_sonnet_senior_1(expect):
    """The Sonnet senior's start, exact command, identity, and plan review."""
    with selftest_sonnet_senior_fixtures() as f:
        # 1: the start, and 12 and 13 from the same run
        f.put(1, f.pull())
        f.forget('runs', 'args')
        r, first = f.start('o/r#1')
        state = f.ended(first)
        owner = re.fullmatch(r'claude-code@([^/]+)/(.+)', str(state.get('owner')))
        expect('sonnet 1 a proven pull request starts a senior',
               (r.returncode, state.get('model'), state.get('pull_request'),
                state.get('agent'), bool(owner), state.get('exit')),
               (0, CLAUDE_SONNET, 'o/r#1', 'senior-engineer', True, 0))
        first = first or mint_session()
        derived = claude_session_id(first)
        got = f.read('args').splitlines()
        tools = 'Bash,Read,Edit,Write,ToolSearch,WebFetch,WebSearch'
        with open(os.path.join(ROOT, 'agents', 'senior-engineer.md')) as stream:
            description, prompt = split_source(stream.read())
        agents = json.dumps({'senior-engineer': {
            'description': ' '.join(line.strip() for line in description),
            'prompt': prompt, 'tools': tools.split(',')}})
        expect('sonnet 12 the exact command', got,
               ['-p', '--agent', 'senior-engineer', '--session-id', derived, '--agents',
                agents, '--model', 'claude-sonnet-5-6', '--output-format', 'stream-json',
                '--verbose', '--settings', '{"switchModelsOnFlag": false}', '--setting-sources',
                'user', '--strict-mcp-config', '--permission-mode', 'dontAsk',
                '--allowedTools', tools])
        agent = owner.group(2) if owner else None
        expect('sonnet 12 the notes above the brief', f.read('stdin').split('\n')[1:5],
               [owner_note(local_host(), agent, 'claude-code'),
                trailer_note('Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>'),
                SENIOR_NOTE.format(name='Sonnet'), SCRATCH_NOTE])
        sample = 'ses_0123456789abcdef0123456789'
        records = f.ids.agents(f.ids.read_rows(f.ids.default_ledger()))
        expect('sonnet 13 one identity for the session',
               (claude_session_id(sample), session_of_claude(claude_session_id(sample)),
                uuid.UUID(claude_session_id(sample)).version,
                session_of_claude(str(uuid.UUID(int=0))),
                [(record['agent'], record['harness'], record['handle'])
                 for record in records.values()
                 if record['handle'] in (first, 'session-' + derived)]),
               ('01234567-89ab-4cde-8f01-234567890000', sample, 4, None,
                [(agent, 'claude-code', 'session-' + derived)]))

        # A reviewer on Claude Sonnet, for a plan review alone (#699)

        f.put(90, f.pull())
        f.forget('runs', 'args', 'stdin')
        r = f.run(*f.review_words(90))
        expect('sonnet review 1: a plan review runs, with its note',
               (r.returncode, f.read('runs'), f.rows(), SONNET_REVIEW_NOTE in f.read('stdin'),
                'claude-sonnet-5-6' in f.read('args').splitlines()),
               (0, 'run\n', (0, 0), True, True))
        f.put(91, f.pull(labels=f.listed('name', ['security'])))
        for number, heading in ((92, '# Plan review of o/r#92'), (94, '# Review of o/r#94')):
            f.put(number, f.pull())
            with open(os.path.join(f.tmp, f'rest-{number}-comments.json'), 'w') as stream:
                json.dump([{'created_at': f.when(1), 'body': heading,
                            'html_url': f'https://r/{number}',
                            'user': {'login': 'member', 'type': 'User'}}], stream)
        f.put(95, f.pull(labels=f.listed('name', ['security'])))
        with open(os.path.join(f.tmp, 'rest-95-comments.json'), 'w') as stream:
            json.dump([{'created_at': f.when(1), 'body': '# Plan review of o/r#95',
                        'html_url': 'https://r/95',
                        'user': {'login': 'member', 'type': 'User'}}], stream)
        f.forget('runs')
        r = f.run(*f.review_words(92))
        expect('sonnet review 1: a repeat plan review runs',
               (r.returncode, f.read('runs'), f.rows()), (0, 'run\n', (0, 0)))
        f.forget('runs')
        r = f.run(*f.review_words(95))
        expect('sonnet review 1: a repeat plan review of a security lane runs',
               (r.returncode, f.read('runs'), f.rows()), (0, 'run\n', (0, 0)))
        unread = 'the review history or the security test cannot be read: gh: no'
        for label, words, why, fails in (
                ('a security lane', f.review_words(91), 'it carries the security label', False),
                ('an earlier final review', f.review_words(94),
                 'https://r/94 reviewed it already', False),
                ('a final brief', f.review_words(90, 'final https://github.com/o/r/pull/90\n'),
                 'the brief is not one plan line', False),
                ('a history that cannot be read', f.review_words(93), unread, True)):
            f.forget('runs', 'gh-fails')
            if fails:
                with open(os.path.join(f.tmp, 'gh-fails'), 'w') as stream:
                    stream.write('')
            before = len(f.ids.read_rows(f.ids.default_ledger()))
            r = f.run(*words)
            f.forget('gh-fails')
            expect(f'sonnet review 2: {label} is refused',
                   (f.said_by(r), f.read('runs'), f.rows(),
                    len(f.ids.read_rows(f.ids.default_ledger())) - before),
                   ((1, f'opencode_junior: a review on Claude Sonnet is refused: {why}; start '
                        f'it with --model {CLAUDE_OPUS}'), '', (0, 0), 0))
        f.forget('runs')
        r = f.run(*f.review_words(90), '--detach', '--pull-request', 'o/r#90')
        expect('sonnet review 3: a detached reviewer stays refused',
               (f.said_by(r), f.read('runs')),
               ((1, 'opencode_junior: a Claude Code reviewer runs in the foreground; drop '
                    '--detach'), ''))
        r = f.run('start', f.tree, f.brief, '--agent', AGENT, '--parent', f.parent, '--model',
                CLAUDE_SONNET, '--detach', '--pull-request', 'o/r#90')
        expect('sonnet review 4: a junior on Sonnet is refused', (f.said_by(r), f.read('runs')),
               ((1, 'opencode_junior: only a senior-engineer, a lane or a '
                    'pull-request-reviewer runs on Claude Sonnet through this launcher'), ''))

        # in this process, since only here can the script that is asked be made to be missing
        missing = os.path.join(f.tmp, 'no-review-wait')
        asked_of = REVIEW_WAIT_PATH
        f.forget('runs')
        before = len(f.ids.read_rows(f.ids.default_ledger()))
        globals()['REVIEW_WAIT_PATH'] = missing
        try:
            namespace = parse(f.review_words(90))[1]
            said_why = str(f.raises_failure(lambda: run_start(namespace)))
        finally:
            globals()['REVIEW_WAIT_PATH'] = asked_of
        expect('sonnet review 5: with no script/review_wait to ask, the start is refused',
               (said_why.startswith('a review on Claude Sonnet is refused: cannot load '
                                    f'{missing}: '),
                said_why.endswith(f'; start it with --model {CLAUDE_OPUS}'), f.read('runs'),
                f.rows(), len(f.ids.read_rows(f.ids.default_ledger())) - before),
               (True, True, '', (0, 0), 0))


def selftest_sonnet_senior_2(expect):
    """The STOP line, its author, the security lane and the pull request itself."""
    with selftest_sonnet_senior_fixtures() as f:
        # 2: no STOP
        f.put(2, f.pull(comments=[]))
        f.forget('runs')
        before = len(f.ids.read_rows(f.ids.default_ledger()))
        r, session = f.start('o/r#2')
        expect('sonnet 2 with no STOP nothing starts',
               (f.said_by(r), f.read('runs'), f.rows(),
                len(f.ids.read_rows(f.ids.default_ledger())) - before, session),
               (f.refused('no trusted STOP sonnet-fallback line'), '', (0, 0), 0, None))

        # 3: who may write the STOP, and where
        expect('sonnet 3 the STOP line and its author',
               [f.proof(f.pull(comments=[f.said(1, f.stop, f.app)])),
                f.proof(f.pull(comments=[f.said(1, f.stop, f.app),
                                     f.said(2, 'WAITING plan-review o/r#2', f.app)])),
                f.proof(f.pull(comments=[f.said(1, f.stop, f.outsider)])),
                f.proof(f.pull(comments=[f.said(1, f'```\n{f.stop}\n```')])),
                f.proof(f.pull(comments=[], body=f.body + f.stop + '\n')),
                f.proof(f.pull(comments=[f.said(1, f.stop + ' is what the shepherd writes')]))],
               [None, 'it waits on plan-review o/r#2', f.none, f.none, f.none, f.none])

        # 4: a security lane: the class picks the reviewers, not the Sonnet proof
        expect('sonnet 4 a security lane is not refused',
               [f.proof(f.pull(labels=f.listed('name', ['security']))),
                f.proof(f.pull(files=f.listed('path', ['kernel/src/revoke.rs'])), 'nifeos/nife#2'),
                f.proof(f.pull(body=f.lane + 'Security: yes (a token)\n')),
                f.proof(f.pull(body=f.lane)),
                f.proof(f.pull(body=f.lane + 'Security: not decided\n')),
                f.proof(f.pull(body=f.lane + 'Security: no (texts only)\n'))],
               [None] * 6)
        expect('sonnet 4 a security issue is not refused',
               f.proof(f.pull(closingIssuesReferences={'totalCount': 1, 'nodes': [f.issue]})),
               None)

        # 5: the state of the pull request
        expect('sonnet 5 the pull request itself',
               [f.proof(f.pull(body=f.body.replace('`none`', '`claude-code@h/x`'))),
                f.proof(f.pull(state='CLOSED')), f.proof(f.pull(isDraft=False)),
                f.proof(f.pull(isCrossRepository=True)), f.proof(f.pull(author=f.outsider)),
                f.proof(f.pull(labels=f.listed('name', ['needs-architect']))),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(2, 'Ask: which way?')])),
                f.proof(f.pull(comments=[f.said(1, 'Ask: which way?'), f.said(2, f.stop)])),
                f.proof(f.pull(comments=[f.said(1, 'Ask: which way?'),
                                     f.said(2, '## Ruling\n\ngo'), f.said(3, f.stop)])),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(2, 'Ask: which way?')],
                           reviews=[f.reviewed(3, '## Rulings read')]))],
               ['its owner line names claude-code@h/x', f.draft, f.draft, f.ours, f.ours,
                'it waits on needs-architect', f.asked, f.asked, None, f.asked])

        def label_event(hour, actor):
            return {'createdAt': f.when(hour), 'actor': actor,
                    'label': {'name': 'needs-architect'}}

        labelers = ({'__typename': 'Bot', 'login': 'github-actions'},
                    {'__typename': 'Bot', 'login': 'nife-smelter'})
        ruled_comments = [f.said(1, f.stop), f.said(2, 'Ask: which way?'),
                          f.said(3, 'Ruling: go on.')]

        def labeler_pull(comments, hour, actor, labels=('needs-architect',)):
            return f.pull(labels=f.listed('name', list(labels)), comments=comments,
                          timelineItems={'nodes': [label_event(hour, actor)]})

        expect('sonnet 5 a labeler relabel after a ruled Ask',
               [f.proof(labeler_pull(ruled_comments, 4, labeler)) for labeler in labelers]
               + [
                   f.proof(labeler_pull([f.said(1, f.stop), f.said(2, 'Ask: which way?')], 3,
                                        labelers[0])),
                   f.proof(labeler_pull(ruled_comments, 2, labelers[0])),
                   f.proof(labeler_pull(ruled_comments, 4, f.member)),
                   f.proof(labeler_pull(ruled_comments, 4,
                                        {'__typename': 'User', 'login': 'github-actions'})),
                   f.proof(labeler_pull(ruled_comments, 4,
                                        {'__typename': 'Bot', 'login': None})),
                   f.proof(labeler_pull(
                       [f.said(1, f.stop),
                        dict(f.said(2, 'Ask: which way?'), lastEditedAt=f.when(4),
                             editor=f.outsider),
                        f.said(3, 'Ruling: go on.')], 4, labelers[0])),
                   f.proof(labeler_pull(ruled_comments, 4, labelers[0],
                                        labels=('needs-architect', 'needs-bench'))),
               ],
               [None, None,
                'it waits on needs-architect', 'it waits on needs-architect',
                'it waits on needs-architect', 'it waits on needs-architect',
                'it waits on needs-architect', 'it waits on needs-architect',
                'it waits on needs-bench'])
        expect('sonnet labeler logins match ruling.LABELERS',
               set(load_sonnet_fallback().LABELER_LOGINS),
               set(load_repo_script('ruling').LABELERS))
        fb = load_sonnet_fallback()
        wait_trusted = lambda author: author == f.member
        guard_node = f.pull(labels=f.listed('name', ['needs-architect']),
                            comments=[f.said(2, 'Ask: which way?'), f.said(3, 'Ruling: go on.')])
        no_timeline = dict(guard_node)
        del no_timeline['timelineItems']
        expect('sonnet 5 a labeler hold covers its guards',
               [fb.ruled_labeler_hold(f.pull(labels=f.listed('name', [])), wait_trusted),
                fb.ruled_labeler_hold(no_timeline, wait_trusted),
                fb.ruled_labeler_hold(dict(guard_node, timelineItems={'nodes': []}),
                                      wait_trusted)],
               [False, False, False])

        # 6: what followed the STOP
        gone_junior, busy_junior, no_junior = ('ses_' + c * 26 for c in 'abc')
        f.session_file(gone_junior, status='ended', exit=0)
        f.session_file(busy_junior, status='running')
        held = take_lock(session_path(busy_junior, '.lock'))
        try:
            wait = 'WAITING plan-review o/r#2'
            after = [
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(2, wait)])),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(2, f'WAITING junior {busy_junior}')])),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(2, wait)],
                           reviews=[f.reviewed(3, '# Plan review of o/r#2\n\nfine')])),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(2, f'WAITING junior {gone_junior}')])),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(
                    2, f'WAITING junior-start {gone_junior} on o/r#2')])),
                f.proof(f.pull(comments=[f.said(1, f.stop), f.said(
                    2, f'WAITING junior-start {no_junior} on o/r#2')]))]
        finally:
            os.close(held)
        expect('sonnet 6 a stale or answered STOP', after,
               ['it waits on plan-review o/r#2', f'it waits on junior {busy_junior}', None,
                None, None, f'it waits on junior-start {no_junior} on o/r#2'])

        ruling_comment = {'user': f.member, 'created_at': '2026-01-01T03:00:00Z',
                          'body': 'Ruling: go on.', 'node_id': 'C_1'}
        ruling_edit = {'id': 'C_1', 'body': 'Ruling: go on.', 'lastEditedAt': None,
                       'author': {'__typename': 'User', 'login': 'member'}, 'editor': None}
        comments_file = os.path.join(f.tmp, 'rest-2-comments?per_page=100.json')
        edits_file = os.path.join(f.tmp, 'item-edits.json')
        with open(comments_file, 'w') as stream:
            json.dump([ruling_comment], stream)
        with open(edits_file, 'w') as stream:
            json.dump({'C_1': ruling_edit}, stream)
        ruling_pull = f.pull(comments=[f.said(1, f.stop),
                                       f.said(2, 'WAITING ruling on nifeos/r#2')])
        ruling_after = [f.proof(ruling_pull)]
        with open(comments_file, 'w') as stream:
            json.dump([], stream)
        ruling_after.append(f.proof(ruling_pull))
        with open(comments_file, 'w') as stream:
            json.dump([ruling_comment], stream)
        with open(edits_file, 'w') as stream:
            json.dump({'C_1': dict(ruling_edit, lastEditedAt='2026-01-01T04:00:00Z',
                                   editor={'__typename': 'User', 'login': 'stranger'})}, stream)
        ruling_after.append(f.proof(ruling_pull))
        ruling_after.append(f.proof(f.pull(comments=[f.said(1, f.stop),
                                                     f.said(2, 'WAITING o/r#2')])))
        with open(os.path.join(f.tmp, 'repos-nifeos-r-issues-3.json'), 'w') as stream:
            json.dump({'state': 'closed', 'closed_at': '2026-01-01T02:00:00Z',
                       'pull_request': {'merged_at': '2026-01-01T02:00:00Z'}}, stream)
        ruling_after.append(f.proof(f.pull(comments=[
            f.said(1, f.stop), f.said(2, 'WAITING o/r#2 on nifeos/r#3')])))
        f.forget('rest-2-comments?per_page=100.json', 'item-edits.json',
                 'repos-nifeos-r-issues-3.json')
        expect('sonnet 6 a ruling wait and a self wait', ruling_after,
               [None, 'it waits on ruling on nifeos/r#2',
                'it waits on ruling on nifeos/r#2',
                'a WAITING line waits on its own pull request', None])


def selftest_sonnet_senior_3(expect):
    """A second start, the start limit, a queued entry, and what cannot be read."""
    with selftest_sonnet_senior_fixtures() as f:
        # 7 and 16: a second start while the first runs, and status of the first
        f.put(7, f.pull())
        f.forget('runs')
        release = os.path.join(f.tmp, 'release')
        holding = f'while [ ! -e {f.q(release)} ]; do sleep 0.05; done'
        r, held_session = f.start('o/r#7', FAKE_CLAUDE_RUN=holding)
        second, other = f.start('o/r#7', FAKE_CLAUDE_RUN=holding)
        f.until(lambda: f.read('runs'))
        held_session = held_session or mint_session()

        def shown():
            for line in f.run('status').stdout.split('\n'):
                if line.startswith(f'row {held_session} '):
                    return (re.search(r' agent=(\S+)', line).group(1),
                            re.search(r' target=(\S+)', line).group(1))
            return None

        with_state = shown()
        state_file = session_path(held_session, '.json')
        without_state = None
        if os.path.exists(state_file):
            os.rename(state_file, state_file + '.away')
            without_state = shown()
            os.rename(state_file + '.away', state_file)
        open(release, 'w').close()
        f.ended(held_session)
        f.ended(other)
        os.unlink(release)
        expect('sonnet 7 a second start while the first runs is refused',
               (f.said_by(second), f.read('runs')),
               (f.refused('a Sonnet senior already runs on o/r#7'), 'run\n'))
        expect('sonnet 16 status shows the run with its role and target',
               (with_state, without_state and without_state[0]),
               (('senior-engineer', 'o/r#7'), 'senior-engineer'))

        # 8: the start limit
        now = utc_now()
        numbers = itertools.count(0x808000)

        def started(count, **fields):
            for _ in range(count):
                f.session_file(f'ses_{next(numbers):026x}', **dict(
                    {'model': CLAUDE_SONNET, 'pull_request': 'o/r#8', 'started': now,
                     'status': 'ended', 'exit': 0}, **fields))

        started(9)
        started(1, exit='launcher error')
        started(1, started=f.when(0))
        started(1, pull_request='o/r#88')
        started(1, model=FLASH)
        tenth = f.proof(f.pull(), 'o/r#8')
        started(1)
        expect('sonnet 8 the tenth start is allowed and the eleventh refused',
               (tenth, f.proof(f.pull(), 'o/r#8')),
               (None, '10 Sonnet seniors started on o/r#8 in 24 hours'))

        # 9: a queued entry whose STOP is superseded
        f.put(9, f.pull())
        f.put(10, f.pull())
        f.forget('runs')
        f.slots(1)
        with subprocess.Popen(['sleep', '60']) as sleeper:
            try:
                f.orchestrator.admit(f.orchestrator.load_policy(),
                                   f.orchestrator.default_state_path(), {}, f.blocker, 'none',
                                   'lane', pid=sleeper.pid)
                queued = [f.run(*f.words_of(f'o/r#{n}')).stdout.split(' (')[0] for n in (9, 10)]
            finally:
                sleeper.kill()
        f.orchestrator.release(f.blocker, f.orchestrator.default_state_path())
        f.put(9, f.pull(body=f.body.replace('`none`', '`claude-code@h/x`')))
        r = f.run('drain')
        drained = session_of_text(r.stdout)
        if drained:
            f.watched.append(drained)
        state = f.ended(drained)
        expect('sonnet 9 drain drops a refused entry and starts the one behind it',
               (queued, r.returncode, r.stderr.split('\n')[0], state.get('pull_request'),
                f.read('runs'), f.rows()),
               (['orchestrator: queued 1', 'orchestrator: queued 2'], 0,
                'opencode_junior: dropped the queued start of tree: sonnet senior refused: '
                'its owner line names claude-code@h/x', 'o/r#10', 'run\n', (0, 0)))
        f.slots(9)

        # 10: what cannot be read
        open(os.path.join(f.tmp, 'gh-fails'), 'w').close()
        failed = f.proof(f.pull())
        f.forget('gh-fails')
        expect('sonnet 10 an unreadable pull request is refused',
               (failed, f.proof(f.pull(files=f.listed('path', ['README.md'], total=2))),
                f.proof(f.pull(labels=None))),
               ('it cannot be shown to be public or ordinary work: gh: no',
                'it has more files than one read shows',
                'the pull request cannot be read'))


def selftest_sonnet_senior_4(expect):
    """The pages of the files and the usage limit."""
    with selftest_sonnet_senior_fixtures() as f:
        # 10b: every page of the files

        expect('sonnet 10b every page is read, and one page costs one read',
               [f.reads_of(lambda count=count: f.proof(f.pull(**f.paged(count))))
                for count in (1, 100, 101, 250)],
               [(None, ['first']), (None, ['first']), (None, ['first', 'p1']),
                (None, ['first', 'p1', 'p2'])])
        hook_last = f.pull(**f.paged(250, last='script/hooks/x'))
        expect('sonnet 10b a listed path on the last page only',
               f.proof(hook_last, 'nifeos/agent_workflow#2'), None)
        moved = 'its head commit or its count of files changed while its files were read'
        no_page = f.pull(**f.paged(250))
        del no_page['later']['p2']
        many = 'it has more files than one read shows'
        expect('sonnet 10b a list that is not whole is refused',
               [f.proof(f.pull(**f.paged(250, headRefOid='b' * 40))),
                f.proof(f.pull(**f.paged(250, changedFiles=251))),
                f.proof(f.pull(**f.paged(250, files=dict(
                    f.listed('path', ['x'] * 51), pageInfo={'hasNextPage': False})))),
                f.proof(no_page),
                f.proof(f.pull(**f.paged(250, files=dict(
                    f.listed('path', ['x'] * 49), pageInfo={'hasNextPage': False})))),
                f.proof(f.pull(**f.paged(250, files=dict(
                    f.listed('path', []), pageInfo={'hasNextPage': True, 'endCursor': 'p2'}))))],
               [moved, moved, moved, 'gh: no page', many, many])
        expect('sonnet 10b the most files that GitHub lists',
               [(found, len(pages)) for found, pages in (
                   f.reads_of(lambda count=count: f.proof(f.pull(**f.paged(count))))
                   for count in (3000, 3001))], [(None, 30), (many, 1)])

        # 11: the usage limit. This process is the parent, so a lock it keeps shows.
        f.put(11, f.pull())
        f.forget('runs')
        os.environ.update(FAKE_CLAUDE_CODE='1', FAKE_CLAUDE_OUT='',
                          FAKE_CLAUDE_ERR='usage limit reached')
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            try:
                code = run_start(parse(f.words_of('o/r#11'))[1])
            except Failure as err:
                code = str(err)
        limited = session_of_text(text.getvalue())
        if limited:
            f.watched.append(limited)
        state = f.ended(limited)
        free = (f.lock_free('o/r#11'), f.rows())
        r, again = f.start('o/r#11')
        f.ended(again)
        for name in ('FAKE_CLAUDE_CODE', 'FAKE_CLAUDE_ERR'):
            os.environ.pop(name)
        expect('sonnet 11 the usage limit changes nothing',
               (code, state.get('exit'), state.get('summary'), free, r.returncode,
                f.read('runs')),
               (0, 'launcher error',
                'launcher error: Claude Code did not start the senior-engineer: usage limit '
                'reached', (True, (0, 0)), 0, 'run\nrun\n'))
        waited = f.run('wait', limited or 'ses_bad', '--timeout', '30')
        mark = read_state(session_path(limited, REFUSED_MARK)) if limited else None
        expect('sonnet 11 the usage limit reads refused',
               (waited.returncode, waited.stdout.split('\n')[0],
                mark and mark.get('agent'), mark and mark.get('message')),
               (0, f'senior-engineer {limited} refused o/r#11', 'senior-engineer',
                'Claude Code did not start the senior-engineer: usage limit reached'))
        _r, cut = f.start('o/r#11', FAKE_CLAUDE_OUT='{"type": "system"}\n{"type": "assistant"}\n')
        expect('sonnet 11 a stream cut off with code 0 fails', f.ended(cut).get('exit'), 1)
        _r, crashed = f.start('o/r#11', FAKE_CLAUDE_CODE='3',
                            FAKE_CLAUDE_OUT='{"type": "assistant"}\n')
        f.ended(crashed)
        waited = f.run('wait', crashed or 'ses_bad', '--timeout', '30')
        expect('claude worked then crashed',
               (waited.returncode, waited.stdout.split('\n')[0],
                bool(crashed) and os.path.exists(session_path(crashed, REFUSED_MARK))),
               (0, f'senior-engineer {crashed} failed o/r#11', False))


def selftest_sonnet_senior_5(expect):
    """From inside the senior, the STOP forms, a live or queued senior, and the start form."""
    with selftest_sonnet_senior_fixtures() as f:
        f.put(1, f.pull())
        r, first = f.start('o/r#1')
        f.ended(first)
        # 14: from inside the senior
        f.put(14, f.pull())
        another = 'ses_' + 'e' * 26
        write_state(session_path(another, HAND_OFF), {'session': another,
                                                       'by': 'ses_' + 'f' * 26})
        done = os.path.join(f.tmp, 'inside.done')

        def call(name, *words):
            at = f.q(os.path.join(f.tmp, name))
            return (f'env -u FAKE_CLAUDE_RUN {f.q(f.script)} {" ".join(words)} > {at}.out '
                    f'2> {at}.err; echo $? > {at}.code')

        inside = os.path.join(f.tmp, 'inside.sh')
        start_words = [f.q(f.tree), f.q(f.brief), '--parent', '"$ME"']
        with open(inside, 'w') as stream:
            stream.write('\n'.join([
                'U=$(awk \'/^--session-id$/{getline; print; exit}\' "$FAKE_CLAUDE_DIR/args")',
                f'ME=$({f.q(f.agent_id)} show "session-$U" | '
                "awk '$1==\"agent\"{print $2; exit}')",
                f'J=$({f.q(f.script)} mint --parent "$ME" | '
                "awk '$1==\"session\"{print $2}')",
                f'echo "$J" > {f.q(f.tmp)}/junior',
                call('offer', 'hand-off', f.q(f.tree), f.q(f.brief), '--session', '"$J"',
                     '--pull-request', "'o/r#14'"),
                call('mine', 'withdraw', '"$J"'),
                call('theirs', 'withdraw', another),
                call('reviewer', 'start', *start_words, '--agent', 'pull-request-reviewer',
                     '--model', CLAUDE_OPUS),
                call('senior', 'start', *start_words, '--agent', 'senior-engineer',
                     '--model', CLAUDE_SONNET, '--detach', '--pull-request', "'o/r#14'"),
                f'touch {f.q(done)}']) + '\n')
        r, session = f.start('o/r#14', FAKE_CLAUDE_RUN=f'sh {f.q(inside)}')
        f.ended(session)

        def result(name):
            text = f.read(name + '.err') or f.read(name + '.out')
            return f.read(name + '.code').strip(), text.split('\n')[0]

        junior = f.read('junior').strip()
        expect('sonnet 14 a senior hands off and withdraws its junior',
               (os.path.exists(done), result('offer'), result('mine'), result('theirs')),
               (True, ('0', f'WAITING junior-start {junior} on o/r#14'),
                ('0', f'withdrawn {junior}'),
                ('1', 'opencode_junior: a launched session withdraws only a hand-off of its '
                      'own')))
        expect('sonnet 14 a senior starts no reviewer and no senior',
               (result('reviewer'), result('senior')),
               (('1', f'opencode_junior: --agent {REVIEW_ROLE} inside a lane session is '
                      'allowed only to the senior-engineer, lane or shepherd that the '
                      'launcher started, which waits for it'),
                ('1', 'opencode_junior: --detach is refused inside a lane session: the '
                      'detached launcher dies with this tool call; launch the child from the '
                      'session that started this one')))
        os.unlink(session_path(another, HAND_OFF))

        # 17a: only a comment line that the pass sees too
        stop_forms = [f.pull(comments=[], reviews=[f.reviewed(1, f.stop)]),
                      f.pull(comments=[f.said(1, f'> {f.stop}')]),
                      f.pull(comments=[f.said(1, f'- {f.stop}')]),
                      f.pull(comments=[f.said(1, f'  {f.stop}  ')])]
        expect('sonnet 17a only a comment line that is the STOP starts',
               [f.proof(node, 'o/r#17') for node in stop_forms], [f.none, f.none, f.none, None])

        # 17b: a senior that runs or waits on the pull request
        f.put(18, f.pull())
        f.forget('runs')
        own, other = 'ses_' + '1' * 26, 'ses_' + '2' * 26
        already = 'a senior already runs or waits on o/r#18'
        waiting = {'session': other, 'agent': 'senior-engineer', 'pull_request': 'o/r#18',
                   'worktree': f.tree}
        state_path = f.orchestrator.default_state_path()

        def queue_holds(*entries):
            f.orchestrator.save_state(state_path, {'rows': [], 'last_prune': None, 'queue': [
                {'requested': f.when(0), 'owner': 'none', 'lane': 'tree', 'args': entry}
                for entry in entries]})

        def seen(session, running, **fields):
            state = dict({'status': 'running', 'agent': 'lane', 'pull_request': 'o/r#18'},
                         **fields)
            f.session_file(session, **state)
            held = take_lock(session_path(session, '.lock')) if running else None
            try:
                r, started_session = f.start('o/r#18')
                f.ended(started_session)
                return f.said_by(r), f.rows()
            finally:
                if held is not None:
                    os.close(held)
                os.unlink(session_path(session, '.json'))

        live = seen(other, True)
        queue_holds(waiting)
        r, _session = f.start('o/r#18')
        queued_one = (f.said_by(r), f.rows(), f.read('runs'))
        queue_holds()
        said_refused = f'opencode_junior: sonnet senior refused: {already}'
        expect('sonnet 17b a live or a queued senior holds the start',
               (live, queued_one),
               (((2, said_refused), (0, 0)), ((2, said_refused), (0, 1), '')))
        quiet = [seen(other, False, status='ended'),
                 seen(other, True, pull_request='o/r#19'),
                 seen(other, True, agent=AGENT)]
        f.session_file(own, status='running', agent='senior-engineer', pull_request='o/r#18')
        held = take_lock(session_path(own, '.lock'))
        queue_holds(dict(waiting, session=own))
        try:
            os.close(refuse_sonnet_start('o/r#18', own))
            mine = None
        except SeniorRefused as err:
            mine = str(err)
        finally:
            os.close(held)
            queue_holds()
            os.unlink(session_path(own, '.json'))
        expect('sonnet 17b an ended senior, another pull request and the start itself do not',
               (quiet, mine), ([((0, ''), (0, 0))] * 3, None))

        # 17c: whatever starts Sonnet also holds the pass
        passing = load_beside('orchestrator_pass',
                              os.path.join(ROOT, 'script', 'orchestrator_pass.py'))
        stale = load_beside('stale_lanes', STALE_LANES_PATH)
        fallback = load_sonnet_fallback()
        triage = load_repo_script('triage')
        stale.load_review_trust = lambda: (triage, triage.trust.load_review_trust(
            triage.config.load(), run=gh_read))
        records = {'own': {'handle': 'ses_junior', 'parent': 'senior'},
                   'senior': {'handle': 'ses_senior', 'parent': None, 'model': FLASH,
                              'harness': 'opencode', 'agent_type': 'senior-engineer'}}
        stub_ids = type('Ids', (), {'by_handle': staticmethod(
            lambda found, handle: next((record for record in found.values()
                                        if record['handle'] == handle), None))})()
        launcher = type('Launcher', (), {
            '__getattr__': lambda self, name: globals()[name]})()
        stub = type('Stub', (), {'junior': launcher, 'clock': staticmethod(utc_clock)})()
        found = {'session': 'ses_junior', 'worktree': f.tree, 'pull_request': 'o/r#17'}

        def held_by_pass(text):
            answer = type('Answer', (), {'labels': [], 'total': 1, 'comments': [text]})()
            return passing.Round.why_held(stub, found, answer, stub_ids, records)

        table = [f.stop, f'  {f.stop}\t', f'{f.stop}\r\nmore', f'said\n{f.stop}\nmore', f'> {f.stop}',
                 f'- {f.stop}', f'```\n{f.stop}\n```', f'{f.stop} is what the shepherd writes']
        starts = [fallback.refusal(
            f.pull(comments=[f.said(1, text)]), 'o/r#17', stale, stale.wait_author_trusted,
            junior_state) is None for text in table]
        expect('sonnet 17c what starts Sonnet holds the pass',
               (starts, [held_by_pass(text) for text, one in zip(table, starts) if one]),
               ([True] * 4 + [False] * 4, ['sonnet fallback'] * 4))

        # 18: the refusals of the parse form and of continue
        words = f.words_of('o/r#1')
        forms = [[word for word in words if word != '--detach'],
                 words[:words.index('--pull-request')],
                 [*words, '--issue', 'o/r#1']]
        r = f.run('continue', f.tree, first, f.brief)
        expect('sonnet 18 the start form and continue are refused',
               ([f.raises_failure(lambda form=form: parse(form)) for form in forms], f.said_by(r)),
               (['a Claude Sonnet senior needs --detach and --pull-request'] * 3,
                (1, 'opencode_junior: a Claude Code session is not continued; start a new one')))

        # 19: the lock of a start is not a session's lock, which `script/canary` counts
        def locks():
            directory = os.path.dirname(session_path('x', '.json'))
            return sorted(name for name in os.listdir(directory) if name.endswith('.lock'))

        f.put(31, f.pull(comments=[]))
        before = locks()
        r, _session = f.start('o/r#31')
        expect('sonnet 19 the lock of a start is no session',
               (f.said_by(r), locks(),
                os.path.exists(session_path('o-r-31', '.sonnet-lock'))),
               (f.refused(f.none), before, True))

        # 15: which role runs on which Claude model
        sonnet_only = ('only a senior-engineer, a lane or a pull-request-reviewer runs on '
                       'Claude Sonnet through this launcher')
        expect('sonnet 15 each Claude model has its roles',
               [f.raises_failure(lambda m=m, role=role: refuse_model(m, role))
                for m, role in ((CLAUDE_SONNET, REVIEW_ROLE), (CLAUDE_SONNET, AGENT),
                                (CLAUDE_OPUS, 'senior-engineer'),
                                (CLAUDE_SONNET, 'senior-engineer'), (CLAUDE_SONNET, 'lane'),
                                (CLAUDE_OPUS, REVIEW_ROLE))],
               [None, sonnet_only,
                'only a pull-request-reviewer runs on Claude Opus through this launcher; '
                'start a senior on the default model',
                None, None, None])


def selftest_sonnet_senior_6(expect):
    """The Opus senior, the security issue, one senior, and the standard Opus room."""
    with selftest_sonnet_senior_fixtures() as f:
        gone_junior, busy_junior, no_junior = ('ses_' + c * 26 for c in 'abc')
        f.session_file(gone_junior, status='ended', exit=0)
        f.session_file(busy_junior, status='running')
        # THE OPUS SENIOR (#495).
        f.slots(9)
        # `sonnet 11` left the stand-in saying nothing.
        os.environ['FAKE_CLAUDE_OUT'] = json.dumps(
            {'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 9,
             'total_cost_usd': 0.1, 'result': 'done'})

        # opus 3: the class
        f.bound(1)
        hook = f.listed('path', ['script/hooks/x'])
        expect('opus 3 the class needs a positive reason',
               [f.opus_proof(f.secured(body=f.body)), f.opus_proof(f.secured(body=f.lane)),
                f.opus_proof(f.secured(body=f.lane + 'It is not Security: yes work.\n')),
                f.opus_proof(f.secured(body=f.lane + 'Security: yes\nSecurity: no\n')),
                f.opus_proof(f.secured())],
               [f.not_shown, f.not_shown, f.not_a_line, f.not_a_line, None])
        expect('opus 3 the label, the issue and a listed path decide',
               [f.opus_proof(f.secured(body=f.body, labels=f.listed('name', ['security']))),
                f.opus_proof(f.secured(body=f.body, closingIssuesReferences={
                    'totalCount': 1, 'nodes': [f.issue]})),
                f.opus_proof(f.secured(body=f.body, files=hook), 'nifeos/agent_workflow#41')],
               [None, None, None])

        far = f.paged(250, last='script/hooks/x')
        expect('opus 3 a listed path on the last page only',
               [f.opus_proof(f.secured(body=f.body, **far), 'nifeos/agent_workflow#41'),
                f.opus_proof(f.secured(body=f.body, **f.paged(250)), 'nifeos/agent_workflow#41')],
               [None, f.not_shown])
        f.put(41, f.secured(body=f.body, **far))

        # opus 4: only trusted text
        reviewer = {'__typename': 'Bot', 'login': 'nifeos-reviewer'}
        waiting = [f.said(1, 'WAITING plan-review o/r#41')]

        def answered_by(author):
            return f.opus_proof(f.secured(comments=waiting, reviews=[
                f.reviewed(3, '# Plan review of o/r#41\n\nfine', author)]))

        expect('opus 4 only a trusted author',
               [f.opus_proof(f.secured(author=f.outsider)),
                f.opus_proof(f.secured(isCrossRepository=True)),
                f.opus_proof(f.secured(comments=[f.said(1, 'Ask: which way?', f.outsider)])),
                f.opus_proof(f.secured(comments=[f.said(1, 'Ask: which way?')]))],
               [f.ours, f.ours, None, f.asked])
        on_review = 'it waits on plan-review o/r#41'
        expect('opus 4 only a trusted review answers a wait',
               [answered_by(f.outsider), answered_by(f.app), answered_by(f.member),
                answered_by(reviewer)],
               [on_review, on_review, None, None])

        # opus 5: the state of the pull request
        held = f.held_file(busy_junior, '.lock')
        try:
            running_one = f.opus_proof(f.secured(
                comments=[f.said(1, f'WAITING junior {busy_junior}')]))
        finally:
            os.close(held)
        open(os.path.join(f.tmp, 'gh-fails'), 'w').close()
        unread = f.opus_proof(f.secured())
        f.forget('gh-fails')
        waits_in_body = f.secure + 'WAITING plan-review o/r#41\n'
        expect('opus 5 the pull request itself',
               [f.opus_proof(f.secured(body=f.secure.replace('`none`', '`claude-code@h/x`'))),
                f.opus_proof(f.secured(labels=f.listed('name', ['needs-architect']))),
                f.opus_proof(f.secured(isDraft=False)),
                f.opus_proof(f.secured(files=f.listed('path', ['README.md'], total=2))),
                running_one, unread,
                f.opus_proof(f.secured(comments=[f.said(1, f'WAITING junior {gone_junior}')])),
                f.opus_proof(f.secured(body=waits_in_body)),
                f.opus_proof(f.secured(body=waits_in_body, reviews=[
                    f.reviewed(3, '# Plan review of o/r#41\n\nfine')]))],
               ['its owner line names claude-code@h/x', 'it waits on needs-architect', f.draft,
                'it has more files than one read shows', f'it waits on junior {busy_junior}',
                'gh: no', None, on_review, None])

        # opus 9: the subscription's limit
        f.bound(1)
        f.put(47, f.secured())
        f.put(48, f.pull())
        r, session = f.begin(f.opus_words('o/r#47'), FAKE_CLAUDE_CODE='1', FAKE_CLAUDE_OUT='',
                           FAKE_CLAUDE_ERR='usage limit reached')
        state = f.ended(session)


        # opus 11: an opencode senior on a security lane

        # opus 13: a queued start
        def queued(first, second, change):
            """Queue two starts behind a full slot table, then make `change` and drain."""
            f.slots(1)
            with subprocess.Popen(['sleep', '60']) as sleeper:
                try:
                    f.orchestrator.admit(f.orchestrator.load_policy(),
                                       f.orchestrator.default_state_path(), {}, f.blocker, 'none',
                                       'lane', pid=sleeper.pid)
                    places = [f.forged(one).stdout.split(' (')[0] for one in (first, second)]
                finally:
                    sleeper.kill()
            f.orchestrator.release(f.blocker, f.orchestrator.default_state_path())
            change()
            f.forget('runs')
            r, session = f.begin(['drain'])
            state = f.ended(session)
            f.slots(9)
            return (places, *f.said_by(r), state.get('pull_request'), state.get('model'),
                    f.read('runs'), f.rows())

        # THE SECURITY ISSUE (#495). The repositories are exempt from the cap on unfinished
        # pull requests, so that it reads nothing.
        f.host_lines[0] = 'unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n'
        f.bound(1)


        expect('issue 2 what shows no security issue does not refuse',
               [f.started_issue(body=f.yes_body, user={'login': 'stranger'}),
                f.started_issue(body=f.yes_body, user={'login': 'dependabot[bot]'}),
                f.started_issue(body='Security: no\nIt is not Security: yes work.\n'),
                f.started_issue(body='**Security:** no\nIt is not Security: yes work.\n'),
                f.started_issue(), f.started_issue(body=None)],
               [(0, '')] * 6)

        # 3
        f.bound(0)
        f.put_issue('o/r#7', labels=f.labelled)
        f.forget('issue-calls')
        unbounded = f.said_by(f.forged(f.issue_words('o/r#7')))
        expect('issue 3 at a bound of 0 the issue is not read',
               (unbounded, f.read('issue-calls')), ((0, ''), 'repos/o/r\\n'))
        f.bound(1)

        f.put_issue('o/r#7')
        f.put_issue('o/r#8')
        f.slots(1)
        with subprocess.Popen(['sleep', '60']) as sleeper:
            try:
                f.orchestrator.admit(f.orchestrator.load_policy(),
                                   f.orchestrator.default_state_path(), {}, f.blocker, 'none',
                                   'lane', pid=sleeper.pid)
                places = [f.forged(f.issue_words(issue)).stdout.split(' (')[0]
                          for issue in ('o/r#7', 'o/r#8')]
            finally:
                sleeper.kill()
        f.orchestrator.release(f.blocker, f.orchestrator.default_state_path())
        f.put_issue('o/r#7', labels=f.labelled)
        before = len(f.ids.read_rows(f.ids.default_ledger()))
        r = f.forged(['drain'])
        remaining = [entry.get('args', {}).get('issue')
                     for entry in f.orchestrator.snapshot()['queue']]
        f.slots(9)
        expect('issue 4 drain drops a labelled issue and starts the one behind it',
               (places, *f.said_by(r), remaining, 'done' in r.stdout,
                len(f.ids.read_rows(f.ids.default_ledger())) - before, f.rows()),
               (['orchestrator: queued 1', 'orchestrator: queued 2'], 0, '',
                ['o/r#8'], True, 1, (0, 1)))
        f.host_lines[0] = ''
        f.slots(9)

        # 5
        expect('issue 5 --issue is for a senior or lane only',
               [f.raises_failure(lambda role=role: parse(
                   ['start', f.tree, f.brief, '--parent', f.parent, '--issue', 'o/r#7',
                    '--agent', role]))
                for role in ('technical-writer', 'junior-engineer')],
               ['--issue needs --agent senior-engineer or --agent lane'] * 2)

        # ONE SENIOR, NOT TWO. An opencode senior on an issue does not start beside a Claude
        # senior of the same issue.
        f.host_lines[0] = 'unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n'
        f.bound(1)

        # one senior 1: an opencode start while a Claude senior runs on the issue
        held = senior_lock('o/r#78', 'Opus')
        try:
            beside = f.refused_issue('o/r#78')
        finally:
            os.close(held)
        after = f.said_by(f.forged(f.issue_words('o/r#78')))
        expect('one senior 1 an opencode senior does not start beside a Claude senior',
               (beside, after),
               (f.told('senior refused: a Claude senior runs or waits on o/r#78'), (0, '')))

        # one senior 3: two opencode seniors on one issue
        shared = share_issue('o/r#80')
        f.put_issue('o/r#80')
        together = f.said_by(f.forged(f.issue_words('o/r#80')))

        def shared_pair():
            try:
                first = share_issue('o/r#80')
                second = share_issue('o/r#80')
            except SeniorRefused as err:
                return str(err)
            os.close(first)
            os.close(second)
            return 'both'

        os.close(shared)
        expect('one senior 3 two opencode seniors on one issue both start',
               (together, shared_pair()), ((0, ''), 'both'))

        # one senior 6: a queue that cannot be read
        real_loader = globals()['load_orchestrator']

        def unread_snapshot(path):
            raise f.orchestrator.Error('bad\nstate ' + 'x' * 300)

        globals()['load_orchestrator'] = lambda: types.SimpleNamespace(
            default_state_path=f.orchestrator.default_state_path, snapshot=unread_snapshot)
        try:
            try:
                share_issue('o/r#83')
                unread = None
            except SeniorRefused as err:
                unread = str(err)
        finally:
            globals()['load_orchestrator'] = real_loader
        expect('one senior 6 a queue that cannot be read refuses and closes the lock',
               (unread, f.free(lambda: senior_lock('o/r#83', 'Opus'))),
               (('senior refused: bad state ' + 'x' * 300)[:216], True))

        # THE STANDARD OPUS SENIOR AND THE END TIME.
        f.clean_room()
        f.key_in_host(f.time_at(3600))
        f.bound(2)

        def bad_snapshot(path):
            raise f.orchestrator.Error('bad\nstate ' + 'x' * 300)

        def not_list_snapshot(path):
            return {'rows': [], 'queue': [], 'last_prune': None, 'reviews': 'bad'}

        stand_ins = [types.SimpleNamespace(
            load_policy=f.orchestrator.load_policy,
            default_state_path=f.orchestrator.default_state_path,
            waiting_reviews=f.orchestrator.waiting_reviews, snapshot=bad)
            for bad in (bad_snapshot, not_list_snapshot)]
        expect('standard 14 standard_room refuses on a failed or malformed snapshot',
               [standard_room(stand_in, utc_clock()) for stand_in in stand_ins],
               ['the review queue was not read'] * 2)

        f.clean_room()
        f.key_in_host(f.time_at(3600))
        f.bound(1)
        f.put_proof(118, labels=('triaged',))
        real_room = globals()['standard_room']

        def bad_room(_orchestrator, _clock):
            raise ValueError('bad\nplace ' + 'x' * 300)

        globals()['standard_room'] = bad_room
        try:
            try:
                refuse_opus_start('o/r#118', mint_session(), 1, issue=True)
                bad_place = None
            except SeniorRefused as err:
                bad_place = str(err)
        finally:
            globals()['standard_room'] = real_room
        expect('standard 15 an exception inside standard_place is a refusal and closes its '
               'locks',
               (bad_place,
                f.free(lambda: f.held_file('claude-senior-1', '.opus-slot'),
                     lambda: senior_lock('o/r#118', 'Opus'),
                     lambda: f.held_file('claude-standard', '.senior-lock'))),
               (('opus senior refused: bad place ' + 'x' * 300)[:221], True))

        def check_room(setup=lambda: None, cleanup=lambda: None):
            f.clean_room()
            f.key_in_host(f.time_at(3600))
            f.bound(2)
            setup()
            try:
                before = f.room_files()
                got = standard_room(f.orchestrator, utc_clock())
                same = f.room_files() == before
            finally:
                cleanup()
            return got, same

        def waiting():
            f.set_reviews([{'pull_request': 'o/r#1', 'accepted': True,
                          'queued': utc_stamp(utc_clock()
                                              - datetime.timedelta(minutes=1))}])

        def no_usage():
            with contextlib.suppress(FileNotFoundError):
                os.unlink(claude_week_path(f.orchestrator))

        def warning():
            f.write_usage(status='allowed_warning')

        def eighty():
            f.write_usage(week=0.8)

        def failed_state():
            f.session_file('ses_' + 'e' * 26, model=CLAUDE_OPUS, agent='senior-engineer',
                         status='ended', exit=1, started=f.time_at(-120), ended=f.time_at(-60))

        def four_standard_states():
            for index in range(4):
                f.session_file(f'ses_{0x9300 + index:026x}', model=CLAUDE_OPUS,
                             agent='senior-engineer', status='ended', exit=0,
                             started=f.time_at(-120), ended=f.time_at(-60),
                             lane_class='standard')

        def broken_state():
            with open(os.path.join(f.states_dir, 'ses_broken.json'), 'w') as stream:
                stream.write('{')

        def other_role_state():
            f.session_file('ses_' + 'f' * 26, model=CLAUDE_OPUS, agent='repo-owner',
                         status='ended', exit=1, started=f.time_at(-120), ended=f.time_at(-60))

        running_session = 'ses_' + 'd' * 26
        running_lock = []

        def standard_running():
            running_lock.append(f.live(running_session, model=CLAUDE_OPUS,
                                     agent='senior-engineer', lane_class='standard',
                                     started=f.time_at(-120), ended=None, exit=None))

        def standard_stopped():
            f.gone_live(running_session, running_lock.pop())

        def key_absent():
            f.key_in_host(None)

        def key_past():
            f.key_in_host(f.time_at(-60))

        cases = [
            ('with room', None, other_role_state, lambda: None),
            ('no end time', 'no end time is set', key_absent, lambda: None),
            ('end time past', 'the end time has passed', key_past, lambda: None),
            ('a waiting review', 'a review waits', waiting, lambda: f.set_reviews([])),
            ('no usage record', 'the use of the week was not read in the last 6 hours',
             no_usage, lambda: None),
            ('a warning', 'Claude Code warns of a usage limit', warning, lambda: None),
            ('80%', '80% of the week is used', eighty, lambda: None),
            ('session states unread', 'the session states were not read', broken_state,
             lambda: None),
            ('a failed Claude senior', 'a Claude senior failed in the last 24 hours',
             failed_state, lambda: None),
            ('4 starts', '4 standard Opus seniors started in the last 24 hours',
             four_standard_states, lambda: None),
            ('a standard senior running', 'a standard Opus senior already runs',
             standard_running, standard_stopped),
        ]
        room_results = []
        label_expected = []
        for label, want, setup, cleanup in cases:
            got, same = check_room(setup, cleanup)
            room_results.append((label, got, same))
            label_expected.append((label, want, True))
        expect('standard 16 standard_room alone: each reason and its files unchanged',
               room_results, label_expected)

        f.clean_room()
        f.key_in_host(f.time_at(3600))
        f.bound(2)
        os.makedirs(f.states_dir, exist_ok=True)
        absent_dir = f.states_dir + '.away'
        os.rename(f.states_dir, absent_dir)
        try:
            before = f.room_files()
            got = standard_room(f.orchestrator, utc_clock())
            same = f.room_files() == before
        finally:
            os.rename(absent_dir, f.states_dir)
        expect('standard 16 standard_room alone with the session states directory absent',
               (got, same), (None, True))

        f.clean_room()
        f.key_in_host(f.time_at(3600))
        f.bound(2)

        def outcome(thunk):
            try:
                return thunk()
            except Exception as err:
                return (type(err).__name__, str(err))

        def bad_policy(announce=False):
            raise f.orchestrator.Error('bad policy')

        bad_error = types.SimpleNamespace(Error=f.orchestrator.Error,
                                          load_policy=bad_policy)
        no_time = types.SimpleNamespace(
            Error=f.orchestrator.Error,
            load_policy=lambda announce=False: {'claude_standard_until': 'no time'})
        no_text = types.SimpleNamespace(
            Error=f.orchestrator.Error,
            load_policy=lambda announce=False: {'claude_standard_until': 5})
        real_week = globals()['read_claude_week']

        def bad_week(path):
            raise ValueError('bad week')

        globals()['read_claude_week'] = bad_week
        try:
            week = outcome(lambda: standard_room(f.orchestrator, utc_clock()))
        finally:
            globals()['read_claude_week'] = real_week
        expect('standard 18 a policy error is a Failure, and a time or a week that cannot be '
               'read gives none',
               [outcome(lambda: standard_until(bad_error)),
                outcome(lambda: standard_until(no_time)),
                outcome(lambda: standard_until(no_text)), week],
               [('Failure', 'bad policy'), None, None,
                'the use of the week was not read in the last 6 hours'])

        f.host_lines[0] = 'unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n'
        f.bound(1)
        f.forget('proof.json')


def selftest_sonnet_senior_7(expect):
    """The security lanes: labelled pull requests and issues, Opus refusal and a STOP."""
    with selftest_sonnet_senior_fixtures() as f:
        # THE SECURITY LANES (#861). The class picks the reviewers; a private repository's
        # security work is refused, and a DeepSeek review of a security lane is refused.
        f.put_repo('o/private', {'private': True})
        f.put_repo(f.fork, {'private': True})
        # security 1: a labelled pull request gets the ordinary senior, at 0 and at 1
        f.put(301, f.pull(labels=f.listed('name', ['security'])))
        starts = []
        for count in (0, 0, 1, 1):
            f.bound(count)
            starts.append(f.finished(f.flash_words('o/r#301')))
        expect('security 1 a labelled pull request gets the ordinary senior',
               starts, [f.started_well] * 4)

        # security 2: the same with --issue
        f.put_issue('o/r#302', labels=f.labelled)
        f.host_lines[0] = 'unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n'
        f.slots(9)
        starts = []
        for count in (0, 0, 1, 1):
            f.bound(count)
            starts.append(f.said_by(f.forged(f.issue_words('o/r#302'))))
        expect('security 2 a labelled issue gets the ordinary senior',
               starts, [(0, '')] * 4)

        # security 3: a senior on Claude Opus is refused, and a queued one is dropped
        f.put(303, f.pull(labels=f.listed('name', ['security'])))
        answers = []
        for count in (0, 1):
            f.bound(count)
            answers.append(f.finished(f.opus_words('o/private#303')))
        expect('security 3 a senior on Claude Opus is refused',
               answers, [(1, f'opencode_junior: {f.opus_only}', None)] * 2)
        f.bound(1)
        f.put(304, f.pull())
        state_path_q = f.orchestrator.default_state_path()
        state_q = f.orchestrator.snapshot(state_path_q)
        state_q['queue'] = []
        state_q['rows'] = []
        f.orchestrator.save_state(state_path_q, state_q)
        for model, number in ((CLAUDE_OPUS, 303), (FLASH, 304)):
            f.orchestrator.enqueue(state_path_q, {
                'worktree': f.tree, 'brief': f.brief, 'model': model, 'title': 't',
                'timeout': 60, 'detach': True, 'pull_request': f'o/private#{number}',
                'parent': f.parent, 'agent': 'senior-engineer', 'repository': None,
                'issue': None, 'line': False}, 'none', 'tree', 'queued for test')
        f.forget('runs')
        r, session = f.begin(['drain'])
        state = f.ended(session)
        f.slots(9)
        expect('security 3 a queued Opus start is dropped and the next starts',
               (*f.said_by(r), state.get('pull_request'), state.get('model'),
                f.read('runs'), f.rows()),
               (0, 'opencode_junior: dropped the queued start of tree: opus senior refused: '
                'no senior runs on Claude Opus', 'o/private#304', FLASH, '', (0, 0)))

        # security 4: a STOP on a security lane starts the Sonnet senior
        f.put(311, f.pull(labels=f.listed('name', ['security'])))
        f.put(312, f.pull(files=f.listed('path', ['kernel/src/revoke.rs'])))
        f.put(313, f.pull(body=f.lane_body + 'Security: yes (a token)\n'))
        f.put(314, f.pull(body=f.lane_body))
        expect('security 4 a STOP on a security lane starts the Sonnet senior',
               [f.proof(f.pull(labels=f.listed('name', ['security'])), 'o/r#311'),
                f.proof(f.pull(files=f.listed('path', ['kernel/src/revoke.rs'])),
                      'nifeos/nife#312'),
                f.proof(f.pull(body=f.lane_body + 'Security: yes (a token)\n'), 'o/r#313'),
                f.proof(f.pull(body=f.lane_body), 'o/r#314')],
               [None] * 4)


def selftest_sonnet_senior_8(expect):
    """The security lanes: a private report."""
    with selftest_sonnet_senior_fixtures() as f:
        f.put_repo('o/private', {'private': True})
        f.put_repo(f.fork, {'private': True})
        # security 5: a private report is refused
        f.put(321, f.pull(labels=f.listed('name', ['security'])))
        expected = f.private('it carries the security label')
        expect('security 5 a private report is refused',
               [f.finished(f.flash_words('o/private#321')),
                f.finished(f.words_of('o/private#321'))],
               [f.flash_refused(expected), f.sonnet_refused(expected)])
        f.put_repo('nifeos/nife', {'private': True})
        f.put(322, f.pull(files=f.listed('path', ['kernel/src/revoke.rs'])))
        listed_reason = f.private('it changes kernel/src/revoke.rs, which the security test lists')
        expect('security 5 a private report is refused for a listed path',
               [f.finished(f.flash_words('nifeos/nife#322')),
                f.finished(f.words_of('nifeos/nife#322'))],
               [f.flash_refused(listed_reason), f.sonnet_refused(listed_reason)])
        f.put_repo('nifeos/nife')
        f.put(323, f.pull(body=f.body.replace('Security: no\n', 'Security: yes (a token)\n')))
        says_yes = f.private('its body says Security: yes')
        expect('security 5 a private report is refused for Security: yes',
               [f.finished(f.flash_words('o/private#323')),
                f.finished(f.words_of('o/private#323'))],
               [f.flash_refused(says_yes), f.sonnet_refused(says_yes)])
        f.put(324, f.pull(body=f.lane_body, comments=[]))
        advisory = 'it is the private fork of a security advisory' + f.principal
        expect('security 5 an advisory fork is refused',
               [f.finished(f.flash_words(f'{f.fork}#324')),
                f.finished(f.words_of(f'{f.fork}#324'))],
               [f.flash_refused(advisory), f.sonnet_refused(advisory)])
        f.put(325, f.pull(body=f.lane_body))
        no_line = f.private('its body has no Security: no line')
        expect('security 5 a private pull request with no class line is refused',
               [f.finished(f.flash_words('o/private#325')),
                f.finished(f.words_of('o/private#325'))],
               [f.flash_refused(no_line), f.sonnet_refused(no_line)])
        f.put(326, f.pull(body=f.lane_body + 'Security: no, I think\n'))
        quoted_line = f.private('its body has no Security: no line; the line "Security: no, I '
                              'think" has text after Security: no that is not a reason in '
                              'parentheses')
        expect('security 5 a private pull request with a refused Security: no line quotes it',
               [f.finished(f.flash_words('o/private#326')),
                f.finished(f.words_of('o/private#326'))],
               [f.flash_refused(quoted_line), f.sonnet_refused(quoted_line)])


def selftest_sonnet_senior_9(expect):
    """The security lanes: a private issue, a private lane and an unreadable repository."""
    with selftest_sonnet_senior_fixtures() as f:
        f.put_repo('o/private', {'private': True})
        f.put_repo(f.fork, {'private': True})
        f.bound(1)
        f.host_lines[0] = ('unfinished_exempt = ["o/r", "nifeos/agent_workflow", '
                         '"o/private"]\n')
        f.slots(9)
        f.put_issue('o/private#331', labels=f.labelled)
        label_issue = f.private('it carries the security label')
        f.put_issue('o/private#332', body=f.yes_body)
        yes_issue = f.private('its body says Security: yes')
        f.put_issue(f'{f.fork}#333')
        fork_issue = 'it is the private fork of a security advisory' + f.principal
        expect('security 5 a private issue is refused',
               [f.finished(f.issue_words('o/private#331')),
                f.finished(f.issue_words('o/private#332')),
                f.finished(f.issue_words(f'{f.fork}#333'))],
               [f.flash_refused(label_issue), f.flash_refused(yes_issue),
                f.flash_refused(fork_issue)])

        # security 6: a private lane that is not security work starts
        f.put(341, f.pull())
        f.put(342, f.pull(body=f.body + 'It is not Security: yes work.\n'))
        expect('security 6 a private lane that is not security work starts',
               [f.finished(f.flash_words('o/private#341')),
                f.finished(f.words_of('o/private#341')),
                f.finished(f.flash_words('o/private#342')),
                f.finished(f.words_of('o/private#342'))],
               [f.started_well] * 4)
        f.put_issue('o/private#343')
        expect('security 6 a private issue with no class line starts',
               f.said_by(f.forged(f.issue_words('o/private#343'))), (0, ''))

        # security 7: an unreadable repository is refused, and names no principal
        unread = 'it cannot be shown to be public or ordinary work: gh: no'
        open(os.path.join(f.tmp, 'gh-fails'), 'w').close()
        answers = []
        for count in (0, 1):
            f.bound(count)
            for model in (f.flash_words('o/r#351'), f.words_of('o/r#351')):
                answers.append(f.finished(model))
        f.forget('gh-fails')
        f.put_repo('o/r', {'private': 'no'})
        bad_private = 'it cannot be shown to be public or ordinary work: its repository ' \
                      'cannot be read'
        more = []
        for count in (0, 1):
            f.bound(count)
            for model in (f.flash_words('o/r#351'), f.words_of('o/r#351')):
                more.append(f.finished(model))
        f.put_repo('o/r')
        both = answers + more
        expect('security 7 an unreadable repository is refused',
               (both, any('principal' in line for _code, line, _exit in both)),
               ([f.flash_refused(unread), f.sonnet_refused(unread),
                 f.flash_refused(unread), f.sonnet_refused(unread),
                 f.flash_refused(bad_private), f.sonnet_refused(bad_private),
                 f.flash_refused(bad_private), f.sonnet_refused(bad_private)], False))


def selftest_sonnet_senior_10(expect):
    """DeepSeek reviews of security lanes, an Opus review, and a link out of the worktree."""
    with selftest_sonnet_senior_fixtures() as f:
        # security 8: a DeepSeek review of a security lane is refused
        for number, node in (
                (361, f.pull(labels=f.listed('name', ['security']))),
                (362, f.pull(labels=f.listed('name', ['security']))),
                (363, f.pull(labels=f.listed('name', ['security']))),
                (364, f.pull(body=f.lane_body)),
                (365, f.pull(labels=f.listed('name', ['security'])))):
            f.put(number, node)

        def deepseek_refusal(number, why):
            return (1, f'opencode_junior: a review on DeepSeek is refused: o/r#{number}: '
                       f'{why}; start it with script/review_wait, or with --model '
                       f'{CLAUDE_OPUS}')

        answers = []
        answers.append(f.said_by(f.forged(f.review_brief(
            'deepseek-url.md', 'plan https://github.com/o/r/pull/361\n'))))
        answers.append(f.said_by(f.forged(f.review_brief(
            'deepseek-first.md', 'plan o/r#362\n'))))
        answers.append(f.said_by(f.forged(f.review_brief(
            'deepseek-option.md', 'final o/r#363\n', '--detach',
            '--pull-request', 'o/r#363'))))
        answers.append(f.said_by(f.forged(f.review_brief(
            'deepseek-noclass.md', 'plan https://github.com/o/r/pull/364\n'))))
        open(os.path.join(f.tmp, 'gh-fails'), 'w').close()
        answers.append(f.said_by(f.forged(f.review_brief(
            'deepseek-fail.md', 'plan https://github.com/o/r/pull/365\n'))))
        f.forget('gh-fails')
        expect('security 8 a DeepSeek review of a security lane is refused', answers,
               [deepseek_refusal(361, 'it carries the security label'),
                deepseek_refusal(362, 'it carries the security label'),
                deepseek_refusal(363, 'it carries the security label'),
                deepseek_refusal(364, 'its body has no Security: no line'),
                deepseek_refusal(365, 'gh: no')])

        # security 9: other DeepSeek reviews start
        f.put(371, f.pull())
        dependabot = {'__typename': 'Bot', 'login': 'dependabot[bot]'}
        f.put(372, f.pull(author=dependabot))
        starts = []
        r = f.forged(f.review_brief('deepseek-private.md',
                                'plan https://github.com/o/r/pull/371\n'))
        starts.append((r.returncode, r.stderr.splitlines()))
        r = f.forged(f.review_brief('deepseek-item.md', 'final o/r#371\n'))
        starts.append((r.returncode, r.stderr.splitlines()))
        f.forget('pr-calls')
        r = f.forged(f.review_brief('deepseek-dependency.md',
                                'dependency https://github.com/o/r/pull/372\n'))
        starts.append((r.returncode, r.stderr.splitlines(), f.read('pr-calls')))
        expect('security 9 other DeepSeek reviews start', starts,
               [(0, []), (0, []), (0, [], '')])
        second = f.said_by(f.forged(f.review_brief(
            'deepseek-dependency-two.md',
            'dependency https://github.com/o/r/pull/372\nand more\n')))
        expect('security 9 a dependency brief with a second line is refused', second,
               deepseek_refusal(372, 'its branch or its author is not ours'))

        # security 10: an Opus review of a security lane starts, and reads no class
        f.put(381, f.pull(labels=f.listed('name', ['security'])))
        f.forget('pr-calls', 'runs')
        r = f.run(*f.review_brief('opus-review.md',
                              'plan https://github.com/o/r/pull/381\n',
                              '--model', CLAUDE_OPUS))
        expect('security 10 an Opus review of a security lane starts',
               (r.returncode, f.read('pr-calls'), f.read('runs')), (0, '', 'run\n'))

        # security 11: no second senior beside an Opus one, at claude_seniors 0
        f.bound(0)
        f.host_lines[0] = ('unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n')
        f.slots(9)
        f.put_issue('o/r#391')
        held = senior_lock('o/r#391', 'Opus')
        try:
            before = f.recorded()
            beside = f.said_by(f.forged(f.issue_words('o/r#391')))
            same = f.recorded() == before
        finally:
            os.close(held)
        expect('security 11 no second senior beside an Opus one',
               (beside, same),
               (f.refused_by('senior refused: a Claude senior runs or waits on o/r#391'),
                True))
        f.bound(1)
        f.host_lines[0] = 'unfinished_exempt = ["o/r", "nifeos/agent_workflow"]\n'
        f.slots(9)

        # a link that leads out of the worktree, met by a senior that the proof lets through
        with open(os.path.join(f.tmp, 'outside.md'), 'w') as stream:
            stream.write('rules\n')
        os.mkdir(os.path.join(f.tree, 'sub'))
        os.symlink(os.path.join(f.tmp, 'outside.md'), os.path.join(f.tree, 'sub', 'AGENTS.md'))
        f.put(990, f.pull())
        f.forget('runs')
        r, session = f.start('o/r#990')
        f.ended(session)
        name = json.dumps('sub/AGENTS.md')
        message = (f'a link leads out of the worktree: {name}, to '
                   f'{json.dumps(os.path.realpath(os.path.join(f.tmp, "outside.md")))}')
        whole = f.run('wait', session or 'none', '--timeout', '60').stdout.split('\n')
        line = f.run('wait', session or 'none', '--timeout', '60', '--line').stdout
        expect('configuration a refused Claude Code run is a launcher error',
               (f'launcher error: {message}' in whole, 'exit=launcher error' in line,
                f'a link leads out of the worktree: {name}' in line, f.read('runs')),
               (True, True, True, ''))


def selftest_stable(expect):
    """Following the promoted commit (S1 to S8), with stand-ins for `enter`, `keep`, `line` and
    `execv`, a scratch state folder and no real opencode."""
    orchestrator = load_orchestrator()
    stable = load_stable_worktree()
    calls = {'enter': [], 'keep': [], 'execv': [], 'ran': []}
    answers = {'enter': None, 'line': 'commit c from=stable behind=0', 'execv': None}
    real = dict(globals())
    real_execv = os.execv
    names = ('XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR', 'OPENCODE_BIN')
    saved = {name: os.environ.get(name) for name in names}

    class Execed(Exception):
        pass

    def enter(root, nested, env=None):
        calls['enter'].append(root)
        if isinstance(answers['enter'], Exception):
            raise answers['enter']
        return answers['enter']

    def keep(root, directory, env=None):
        calls['keep'].append(directory)
        os.makedirs(directory, exist_ok=True)

    def line(root, env=None):
        if isinstance(answers['line'], Exception):
            raise answers['line']
        return answers['line']

    def execv(program, words):
        calls['execv'].append((program, words))
        raise answers['execv'] or Execed()

    def launch(*words):
        """`(exit code or 'execed', stdout, stderr)` of `main` over `words`."""
        for found in calls.values():
            found.clear()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(['opencode_junior', *words])
            except Execed:
                code = 'execed'
            except Exception as error:  # so that the case that meets it is named
                code = f'raised {type(error).__name__}: {error}'
        return code, out.getvalue(), err.getvalue()

    try:
        with tempfile.TemporaryDirectory() as work:
            work = os.path.realpath(work)
            policy = os.path.join(work, 'policy.toml')

            def write_policy(slots):
                with open(policy, 'w', encoding='utf-8') as f:
                    f.write('[host]\nhelpers_per_slot = 0\nslots = %d\nper_owner = 1024\ndisk_floor_gb = 0\n'
                            'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n'
                            '' % slots)

            write_policy(1024)
            os.environ['XDG_STATE_HOME'] = os.path.join(work, 'state')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
            os.environ['OPENCODE_BIN'] = STAND_IN
            # Some cases name another program, and then a self-test run inside a launched session
            # would find that launcher above it and be refused.
            globals()['inside_lane_session'] = lambda *args, **kwargs: False
            brief = os.path.join(work, 'brief.md')
            with open(brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: do the thing')
            stable.enter, stable.keep, stable.line = enter, keep, line
            globals()['load_stable_worktree'] = lambda: stable
            os.execv = execv

            session = 'ses_' + 'e' * 26
            commands = {
                'start': (work, brief, '--parent', 'none'),
                'continue': (work, session, brief),
                'drain': (),
                'junior-start': (session,),
                'mint': ('--parent', 'none'),
                'wait': (session,),
                'agent': (),
                'check': (),
                'status': (),
                'hand-off': (work, brief, '--session', session, '--pull-request', 'o/r#1'),
                'withdraw': (session,)}
            runners = ('run_start', 'run_continue', 'run_drain', 'run_junior_start', 'run_mint',
                       'run_wait', 'run_agent', 'run_check', 'run_status', 'run_hand_off',
                       'run_withdraw')

            def ran(*args, **kwargs):
                calls['ran'].append(True)
                return 0

            globals().update({name: ran for name in runners})
            got = {}
            for command, words in commands.items():
                launch(command, *words)
                got[command] = len(calls['enter'])
            expect('S1 enter is called for the commands that follow and no other', got,
                   {command: int(command in ('start', 'continue', 'drain', 'junior-start'))
                    for command in commands})

            orchestrator.set_gate('paused')
            code, _out, _err = launch('drain')
            expect('S2 a paused fleet reads nothing',
                   (code, calls['enter'], calls['ran']), (2, [], []))
            orchestrator.set_gate('started')

            code, _out, _err = launch('drain')
            expect('S3 with no worktree the command runs here',
                   (code, calls['execv'], calls['ran']), (0, [], [True]))

            tree = os.path.join(work, 'tree')
            answers['enter'] = tree
            words = ('continue', work, session, brief, '--timeout', '5')
            for label, binary, want in (
                    ('the stand-in', STAND_IN,
                     os.path.join(tree, 'script', 'fixtures', 'opencode_junior',
                                  'fake_opencode')),
                    ('another program', '/elsewhere/opencode', '/elsewhere/opencode')):
                os.environ['OPENCODE_BIN'] = binary
                code, _out, _err = launch(*words)
                expect(f'S4 execv of the worktree\'s launcher, {label}',
                       (code, calls['execv'], os.environ['OPENCODE_BIN'], calls['ran']),
                       ('execed', [(sys.executable,
                                    [sys.executable, '-I',
                                     os.path.join(tree, 'script', 'opencode_junior'), *words])],
                        want, []))

            answers['enter'] = stable.Error('the state is damaged')
            code, _out, err = launch('drain')
            expect('S5 an Error of enter starts nothing',
                   (code, 'the state is damaged' in err, calls['execv'], calls['ran']),
                   (1, True, [], []))
            answers['enter'], answers['execv'] = tree, OSError('no such interpreter')
            code, _out, err = launch('drain')
            expect('S5 an OSError of execv starts nothing',
                   (code, 'no such interpreter' in err, calls['ran']), (1, True, []))
            answers['enter'], answers['execv'] = None, None
            globals().update({name: real[name] for name in runners})

            # S6: where a start runs, and what its lane and title are named after
            os.environ['OPENCODE_BIN'] = STAND_IN
            state_path = orchestrator.default_state_path()
            folder = stable.state_folder()
            first, second = (os.path.join(folder, digit * 40) for digit in 'ab')
            outside = os.path.join(work, 'outside')
            checkout = os.path.join(work, 'checkout')
            for path in (first, second, outside, checkout):
                os.makedirs(path)
            started = []

            def run_junior(binary, worktree, run_args, timeout, role, override=None, host=None,
                           ceiling=None, memory=None, seconds=0, resets_timeout=False):
                rows = orchestrator.snapshot(state_path)['rows']
                row = next(r for r in rows if r['session'] == run_args[1])
                started.append((worktree, row['lane'], run_args[3]))
                return '', 0, 0

            def gh(*words):
                if words[1] == '--paginate':
                    return 'm\n'
                return json.dumps({'data': {'search': {
                    'issueCount': 0, 'nodes': [],
                    'pageInfo': {'hasNextPage': False, 'endCursor': None}}}})

            globals().update({'run_junior': run_junior, 'find_binary': lambda: 'opencode',
                              'gh_read': gh})
            for root, inside in ((first, True), (outside, False)):
                globals()['ROOT'] = root
                for role in ('repo-owner', 'shepherd', 'senior-engineer'):
                    started.clear()
                    code, _out, err = launch('start', checkout, brief, '--parent', 'none',
                                             '--agent', role)
                    where = root if inside and role != 'senior-engineer' else checkout
                    expect(f'S6 {role}, {"in" if inside else "outside"} a worktree ({err})',
                           (code, started), (0, [(where, 'checkout', 'junior checkout')]))

            def queue_start():
                """Queue a repo-owner start from the first worktree: the directory requested."""
                write_policy(1)
                orchestrator.save_state(state_path, {
                    'rows': [{'session': 'ses_seed', 'owner': 'none', 'lane': 'seed',
                              'started': utc_now(), 'heartbeat': utc_now(), 'pid': os.getpid()}],
                    'queue': [], 'last_prune': None})
                globals()['ROOT'] = first
                launch('start', checkout, brief, '--parent', 'none', '--agent', 'repo-owner')
                requested = [entry['args']['worktree']
                             for entry in orchestrator.load_state(state_path)['queue']]
                state = orchestrator.load_state(state_path)
                state['rows'] = []
                orchestrator.save_state(state_path, state)
                return requested

            for label, root, gone_too, where in (
                    ('in another worktree', second, (), second),
                    ('in a worktree, the directory named removed', second, (checkout,), second),
                    ('outside one, the first worktree removed', outside, (first,), checkout)):
                for path in (first, checkout):
                    os.makedirs(path, exist_ok=True)
                expect(f'S6 a queued start holds the directory named, {label}', queue_start(),
                       [checkout])
                for path in gone_too:
                    os.rmdir(path)
                globals()['ROOT'] = root
                started.clear()
                code, _out, err = launch('drain')
                expect(f'S6 drained {label} ({err})',
                       (code, [(w, title) for w, _lane, title in started]),
                       (0, [(where, 'junior checkout')]))
            globals()['ROOT'] = real['ROOT']
            write_policy(1024)

            # S7: a continued session's directory is kept before it is needed
            def export_session(binary, session, cwd):
                return {'id': session, 'directory': cwd}

            globals().update({'export_session': export_session,
                              'check_hand_off': lambda record, session: None,
                              'detach': lambda path, state, work, **_again: 0})
            globals()['run_junior'] = lambda *a, **k: ('', 0, 0)
            gone_tree = os.path.join(work, 'gone')
            code, _out, err = launch('continue', gone_tree, session, brief)
            expect(f'S7 continue keeps the directory first ({err})', (code, calls['keep']),
                   (0, [gone_tree]))
            gone_tree = os.path.join(work, 'gone-hand-off')
            os.makedirs(os.path.dirname(session_path(session, '.json')), exist_ok=True)
            write_state(session_path(session, '.json'), {'runs': 1, 'worktree': gone_tree})
            write_state(session_path(session, HAND_OFF), {
                'kind': 'continue', 'worktree': gone_tree, 'text': brief, 'timeout': 5,
                'pull_request': 'o/r#1'})
            code, _out, err = launch('junior-start', session)
            expect(f'S7 junior-start of a fix keeps the directory first ({err})',
                   (code, calls['keep']), (0, [gone_tree]))
            os.unlink(session_path(session, '.json'))

            # S8: the second line of status
            code, out, err = launch('status')
            expect(f'S8 status prints the line second ({err})', (code, out.split('\n')[1]),
                   (0, answers['line']))
            answers['line'] = stable.Error('a "damaged" state')
            code, out, err = launch('status')
            expect(f'S8 status says it cannot tell ({err})', (code, out.split('\n')[1:2]),
                   (0, ['commit unknown problem="a \\"damaged\\" state"']))
    finally:
        os.execv = real_execv
        globals().update(real)
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_run_configuration(expect):
    """What a launched opencode run is configured with: the switch, the `AGENTS.md` files of its
    folder and the pins. No model, no network.

    Name: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#718."""
    script = os.path.abspath(__file__)
    saved = dict(os.environ)
    try:
        for name in ('OPENCODE_CONFIG_PROJECT_DISABLE', 'OPENCODE_DISABLE_PROJECT_CONFIG'):
            os.environ.clear()
            os.environ.update(saved)
            os.environ[name] = '0'
            expect(f'configuration the switch is set over {name}=0',
                   opencode_env('/some/dir').get('OPENCODE_CONFIG_PROJECT_DISABLE'), '1')
        os.environ.clear()
        os.environ.update(saved)

        def tell(store, session, value, key='core/instructions'):
            """Store `value` as the instruction list that `session` was told as `key`."""
            import hashlib
            with contextlib.closing(sqlite3.connect(store)) as db, db:
                db.execute('create table if not exists instruction_blob '
                           '(hash text primary key, value text)')
                db.execute('create table if not exists instruction_state '
                           '(session_id text primary key, current_values text)')
                digest = hashlib.sha256(value.encode('utf-8')).hexdigest()
                db.execute('insert or replace into instruction_blob (hash, value) values (?, ?)',
                           (digest, value))
                db.execute('insert or replace into instruction_state (session_id, current_values) '
                           'values (?, ?)', (session, json.dumps({key: digest})))

        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)

            def at(path):
                return os.path.join(tmp, path)

            def put(path, text='rules\n'):
                os.makedirs(os.path.dirname(at(path)), exist_ok=True)
                with open(at(path), 'w', encoding='utf-8') as f:
                    f.write(text)

            def link(path, target):
                os.makedirs(os.path.dirname(at(path)), exist_ok=True)
                os.symlink(at(target), at(path))

            def repository(path):
                os.makedirs(at(os.path.join(path, '.git')))

            def found(home, folder):
                """The files of a run in `folder` under the home `home`, or the Failure."""
                os.environ['HOME'] = at(home)
                try:
                    return project_instructions(at(folder))
                except Failure as err:
                    return str(err)

            def out(path, target):
                return (f'a link leads out of the worktree: {json.dumps(path)}, to '
                        f'{json.dumps(at(target))}')

            put('outside.md')
            put('shared.md')

            put('a/AGENTS.md')
            repository('a/repo')
            put('a/repo/AGENTS.md')
            expect('configuration a file above the folder comes first', found('a', 'a/repo'),
                   [at('a/AGENTS.md'), at('a/repo/AGENTS.md')])

            link('b/AGENTS.md', 'shared.md')
            link('b/mid/AGENTS.md', 'shared.md')
            repository('b/mid/repo')
            expect('configuration a link above the worktree is kept once, resolved',
                   found('b', 'b/mid/repo'), [at('shared.md')])

            repository('c/top')
            link('c/top/AGENTS.md', 'outside.md')
            os.makedirs(at('c/top/sub/deeper'))
            expect('configuration a link out at the top is refused', found('c', 'c/top'),
                   out('AGENTS.md', 'outside.md'))
            expect('configuration a link out above the folder of the run is refused',
                   found('c', 'c/top/sub/deeper'), out('AGENTS.md', 'outside.md'))
            repository('c/below')
            link('c/below/sub/AGENTS.md', 'outside.md')
            expect('configuration a link out in a subfolder is refused', found('c', 'c/below'),
                   out('sub/AGENTS.md', 'outside.md'))
            repository('c/cased')
            link('c/cased/x/Agents.MD', 'outside.md')
            expect('configuration a link out under another letter case is refused',
                   found('c', 'c/cased'), out('x/Agents.MD', 'outside.md'))
            os.makedirs(at('outside-rules'))
            repository('c/folder')
            link('c/folder/AGENTS.md', 'outside-rules')
            expect('configuration a link out to a folder is refused', found('c', 'c/folder'),
                   out('AGENTS.md', 'outside-rules'))

            repository('d/repo')
            put('d/repo/docs/rules.md')
            link('d/repo/AGENTS.md', 'd/repo/docs/rules.md')
            link('d/repo/sub/AGENTS.md', 'd/repo/docs/rules.md')
            link('d/repo/.git/AGENTS.md', 'outside.md')
            expect('configuration a link that stays inside is allowed, listed once',
                   (found('d', 'd/repo'), found('d', 'd/repo/sub')),
                   ([at('d/repo/docs/rules.md')], [at('d/repo/docs/rules.md')]))

            link('e/plain/AGENTS.md', 'shared.md')
            expect('configuration a link in no worktree is kept', found('e', 'e/plain'),
                   [at('shared.md')])

            repository('f/outer')
            link('f/outer/AGENTS.md', 'outside.md')
            repository('f/outer/inner')
            expect('configuration a link out of an outer worktree is refused',
                   found('f', 'f/outer/inner'), out(at('f/outer/AGENTS.md'), 'outside.md'))

            os.makedirs(at('g/home'))
            put('g/away/AGENTS.md')
            repository('g/away/repo')
            put('g/away/repo/AGENTS.md')
            put('g/away/repo/sub/AGENTS.md')
            put('g/away/bare/AGENTS.md')
            put('g/away/bare/sub/AGENTS.md')
            expect('configuration outside the home, up to the top level, else the folder alone',
                   (found('g/home', 'g/away/repo/sub'), found('g/home', 'g/away/bare/sub')),
                   ([at('g/away/repo/AGENTS.md'), at('g/away/repo/sub/AGENTS.md')],
                    [at('g/away/bare/sub/AGENTS.md')]))

            os.makedirs(at('h/repo'))
            expect('configuration no file', found('h', 'h/repo'), [])

            put('i/repo/AGENTS.md')
            os.chmod(at('i/repo/AGENTS.md'), 0)
            if os.geteuid() != 0:
                expect('configuration an unreadable file is refused', found('i', 'i/repo'),
                       f'cannot read the instructions {json.dumps(at("i/repo/AGENTS.md"))}: '
                       'Permission denied')

            pins = '{"providers":{}}'

            def configured(folder, override, told=()):
                try:
                    made = run_config(at(folder), override, told)
                except Failure as err:
                    return str(err)
                return made if made is None else json.loads(made)

            files = [at('a/AGENTS.md'), at('a/repo/AGENTS.md')]
            os.environ['HOME'] = at('a')
            expect('configuration pins and files', configured('a/repo', pins),
                   {'providers': {}, 'instructions': files})
            expect('configuration files alone', configured('a/repo', None),
                   {'instructions': files})
            expect('configuration the order a session was told is kept',
                   configured('a/repo', None, [at('elsewhere.md'), *files[::-1]]),
                   {'instructions': files[::-1]})
            expect('configuration with a file the session was not told, the outermost comes first',
                   configured('a/repo', None, [files[1]]),
                   {'instructions': files})
            store = at('told.db')
            two = json.dumps([{'path': path, 'content': 'rules\n'} for path in files])
            tell(store, 'ses_two', two)
            tell(store, 'ses_empty', '[]')
            tell(store, 'ses_date', two, key='core/date')
            tell(store, 'ses_bad', 'not json')
            tell(store, 'ses_strings', '["a"]')
            expect('configuration the files a store says a session was told',
                   [told_instructions(store, one) for one in (
                       'ses_two', 'ses_empty', 'ses_date', 'ses_bad', 'ses_strings', 'ses_absent')],
                   [files, [], [], [], [], []])
            missing = at('missing.db')
            expect('configuration a store that is not there tells nothing',
                   (told_instructions(missing, 'ses_two'), os.path.exists(missing)), ([], False))
            os.environ['HOME'] = at('h')
            expect('configuration pins alone', configured('h/repo', pins), {'providers': {}})
            expect('configuration neither', configured('h/repo', None), None)
            expect('configuration instructions from another source are refused',
                   configured('h/repo', '{"instructions":[]}'),
                   'the configuration of the run already names instructions')

        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            home, brief, seen, policy, route = (os.path.join(tmp, name) for name in (
                'home', 'brief.md', 'seen', 'policy.toml', 'route.json'))
            tree = os.path.join(home, 'tree')
            os.mkdir(home)
            env = {name: value for name, value in saved.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG',
                                    'OPENCODE_CONFIG_CONTENT')}
            env.update(OPENCODE_BIN=STAND_IN, HOME=home, OPENCODE_CONFIG_PROJECT_DISABLE='0',
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       OPENCODE_DB=os.path.join(tmp, 'opencode.db'),
                       AGENT_WORKFLOW_ORCHESTRATOR=policy,
                       AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'),
                       GIT_CEILING_DIRECTORIES=tmp,
                       FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='done',
                       FAKE_OPENCODE_RUN=(
                           'printf "%s\\n" "$OPENCODE_CONFIG_PROJECT_DISABLE" '
                           '"${OPENCODE_CONFIG_CONTENT-unset}" "${OPENCODE_CONFIG-unset}" > '
                           + shlex.quote(seen)),
                       FAKE_OPENCODE_RUN_DONE=brief)

            def write(path, text):
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)

            def set_policy(host=None):
                write(policy, '[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n'
                      + ('' if host is None else f'flash_host = "{host}"\n')
                      + '\n[remediate]\nprune_command = ""\n')

            write(brief, 'plan-review of o/r#9: do the thing')
            set_policy()
            for words in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=env, check=True, capture_output=True)
            rules = os.path.join(tree, 'AGENTS.md')
            write(rules, 'rules\n')

            def run(*args, **extra):
                """The launcher's result, and `(switch, content, route file)` as opencode got
                them, or None when none ran."""
                if os.path.exists(seen):
                    os.remove(seen)
                r = subprocess.run([script, *args], env=dict(env, **extra),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   timeout=120)
                if not os.path.exists(seen):
                    return r, None
                with open(seen, encoding='utf-8') as f:
                    switch, content, copy = f.read().splitlines()
                return r, (switch, content if content == 'unset' else json.loads(content), copy)

            r, given = run('start', tree, brief, '--parent', 'none')
            expect('configuration a start gets the switch and the file of the folder', given,
                   ('1', {'instructions': [rules]}, 'unset'))
            r, given = run('continue', tree, session_of_text(r.stdout) or 'none', brief)
            expect('configuration a continue gets them too', given,
                   ('1', {'instructions': [rules]}, 'unset'))
            home_rules = os.path.join(home, 'AGENTS.md')
            write(home_rules, 'home rules\n')
            r, given = run('start', tree, brief, '--parent', 'none',
                           FAKE_OPENCODE_INSTRUCTIONS='1')
            expect('configuration a start names the outermost file first', given,
                   ('1', {'instructions': [home_rules, rules]}, 'unset'))
            session = session_of_text(r.stdout) or 'none'
            store = env['OPENCODE_DB']
            with contextlib.closing(sqlite3.connect(store)) as db:
                row = db.execute(
                    'select b.value from instruction_state s join instruction_blob b on b.hash = '
                    "json_extract(s.current_values, '$.\"core/instructions\"') "
                    'where s.session_id = ?', (session,)).fetchone()
            entries = json.loads(row[0]) if row else []
            tell(store, session, json.dumps(entries[::-1]))
            r, given = run('continue', tree, session, brief, FAKE_OPENCODE_INSTRUCTIONS='1')
            expect('configuration a continue keeps the order its session was told',
                   (r.returncode, given),
                   (0, ('1', {'instructions': [rules, home_rules]}, 'unset')))
            os.remove(home_rules)
            set_policy('deepinfra')
            pins = json.loads(host_override('deepinfra'))
            r, given = run('probe')
            expect('configuration a probe gets the switch and its pins alone', given,
                   ('1', pins, 'unset'))
            write(route, json.dumps({'providers': {'gateway': {
                'package': ROUTE_FILE_PACKAGE,
                'settings': {'baseURL': 'http://127.0.0.1:9/v1', 'apiKey': '{file:/key}'},
                'models': {'m': {}}}}}))
            r, given = run('start', tree, brief, '--parent', 'none', OPENCODE_CONFIG=route)
            expect('configuration a route copy, the pins and the file stand together',
                   given and (given[0], given[1], given[2].endswith('.route.json')),
                   ('1', dict(pins, instructions=[rules]), True))

            def copies():
                return sorted(os.path.join(folder, name)
                              for folder, _, names in os.walk(os.path.join(tmp, 'cache'))
                              for name in names if name.endswith('.route.json'))

            before = copies()
            os.remove(rules)
            os.symlink(brief, rules)
            r, given = run('start', tree, brief, '--parent', 'none', OPENCODE_CONFIG=route)
            expect('configuration a refused start leaves no route copy',
                   (r.returncode != 0, given,
                    'a link leads out of the worktree: "AGENTS.md"' in r.stderr,
                    bool(before), copies() == before),
                   (True, None, True, True, True))
    finally:
        os.environ.clear()
        os.environ.update(saved)


def selftest_claude_run_configuration(expect):
    """What a launched Claude Code run is configured with, and how an opencode run that a link
    refuses ends; `selftest_sonnet_senior_10` holds the same for a Claude senior. Stand-ins for both
    harnesses and for `gh`. No model, no network.

    Name: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#718."""
    script = os.path.abspath(__file__)
    saved = dict(os.environ)
    watched = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            home, brief, policy, args_path, copy, ran = (os.path.join(tmp, name) for name in (
                'home', 'brief.md', 'policy.toml', 'args', 'copy', 'ran'))
            tree, plain = os.path.join(home, 'tree'), os.path.join(home, 'plain')
            bindir = os.path.join(tmp, 'bin')
            for folder in (home, plain, bindir):
                os.mkdir(folder)

            def write(path, text, mode=None):
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                if mode is not None:
                    os.chmod(path, mode)

            claude = os.path.join(bindir, 'claude')
            write(claude, '#!/bin/sh\n'
                  f'printf "%s\\0" "$@" > {shlex.quote(args_path)}\n'
                  f': > {shlex.quote(ran)}\n'
                  'while [ $# -gt 0 ]; do\n'
                  '  if [ "$1" = --append-system-prompt-file ]; then\n'
                  '    python3 -c \'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode'
                  f' & 0o777)[2:])\' "$2" > {shlex.quote(copy)}\n'
                  f'    cat "$2" >> {shlex.quote(copy)}\n'
                  '  fi\n'
                  '  shift\n'
                  'done\n'
                  'cat > /dev/null\n'
                  'echo \'{"type":"result","is_error":false,"result":"ok","num_turns":3,'
                  '"total_cost_usd":1}\'\n', 0o755)
            write(os.path.join(bindir, 'gh'), '#!/bin/sh\nexit 1\n', 0o755)
            write(policy, '[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n'
                  '\n[remediate]\nprune_command = ""\n')
            write(brief, 'plan-review of o/r#9: do the thing')
            env = {name: value for name, value in saved.items()
                   if not name.startswith(('FAKE_OPENCODE_', 'GIT_'))
                   and name not in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
                                    'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'OPENCODE_CONFIG')}
            env.update(HOME=home, CLAUDE_BIN=claude, OPENCODE_BIN=STAND_IN,
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       AGENT_WORKFLOW_ORCHESTRATOR=policy,
                       AGENT_WORKFLOW_LEDGER=os.path.join(tmp, 'agents.jsonl'),
                       INSTALLATION_TOKEN_CONFIG=os.path.join(tmp, 'no-tokens.toml'),
                       GIT_CEILING_DIRECTORIES=tmp,
                       PATH=bindir + os.pathsep + saved.get('PATH', os.defpath),
                       FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_EXPORT='1',
                       FAKE_OPENCODE_RUN=f': > {shlex.quote(ran)}',
                       FAKE_OPENCODE_RUN_DONE=brief)
            os.environ.clear()
            os.environ.update(env)
            for words in (['init', '-q', '-b', 'lane/x', tree],
                          ['-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           'commit', '-q', '--allow-empty', '-m', 'x']):
                subprocess.run(['git', *words], env=env, check=True, capture_output=True)
            rules = os.path.join(tree, 'AGENTS.md')
            write(rules, 'rules\n')

            def read(path):
                try:
                    with open(path, encoding='utf-8') as f:
                        return f.read()
                except FileNotFoundError:
                    return ''

            for role, model in ((REVIEW_ROLE, CLAUDE_OPUS), ('senior-engineer', CLAUDE_SONNET)):
                for folder in (tree, plain):
                    for path in (args_path, copy):
                        with contextlib.suppress(FileNotFoundError):
                            os.remove(path)
                    text, exit_code, _code = run_claude(claude, folder, mint_session(), model,
                                                        role, 'plan-review of o/r#9: do the thing', 60)
                    words = read(args_path).split('\0')[:-1]
                    at = words.index('--setting-sources') if '--setting-sources' in words else 0
                    log = next((line[4:] for line in text.split('\n')
                                if line.startswith('log ')), '')
                    given = log.removesuffix('.jsonl') + '.instructions.md'
                    after = (words[words.index('--append-system-prompt-file') + 1:][:1]
                             if '--append-system-prompt-file' in words else None)
                    where = 'with a file' if folder == tree else 'with none'
                    expect(f'configuration the arguments of a Claude {role} {where}',
                           (exit_code, words[at:at + 3], after, any('\n' in one for one in words),
                            read(copy)),
                           (0, ['--setting-sources', 'user', '--strict-mcp-config'],
                            [given] if folder == tree else None, False,
                            f'600\nInstructions from: {rules}\nrules\n'
                            if folder == tree else ''))

            write(os.path.join(tmp, 'outside.md'), 'rules\n')
            os.mkdir(os.path.join(tree, 'sub'))
            os.symlink(os.path.join(tmp, 'outside.md'), os.path.join(tree, 'sub', 'AGENTS.md'))
            name = json.dumps('sub/AGENTS.md')
            message = (f'a link leads out of the worktree: {name}, to '
                       f'{json.dumps(os.path.join(tmp, "outside.md"))}')

            def run(*args):
                return subprocess.run([script, *args], env=env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=120)

            with contextlib.suppress(FileNotFoundError):
                os.remove(ran)
            r = run('start', tree, brief, '--parent', 'none', '--detach', '--pull-request',
                    'o/r#1')
            session = session_of_text(r.stdout) or 'none'
            watched.append(session)
            whole = run('wait', session, '--timeout', '60').stdout.split('\n')
            line = run('wait', session, '--timeout', '60', '--line').stdout
            expect('configuration a refused opencode run is a launcher error',
                   (f'launcher error: {message}' in whole, 'exit=launcher error' in line,
                    f'a link leads out of the worktree: {name}' in line, os.path.exists(ran)),
                   (True, True, True, False))
    finally:
        for session in watched:
            state = read_state(session_path(session, '.json'))
            pid = state.get('launcher_pid') if state else None
            if isinstance(pid, int) and launcher_running(session):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGTERM)
        os.environ.clear()
        os.environ.update(saved)


# The real `run_scope`. The self-test's own process has no scope for the parts but `memory-limit`,
# while a part that starts the launcher as a subprocess still has the real one and drops the line
# it prints when no systemd user manager can limit memory (`drop_no_limit_line`).
RUN_SCOPE = run_scope


def selftest(part):
    """The self-test, with the agent ledger, the orchestrator state and policy, the config and the
    cache in a scratch directory."""
    names = ('AGENT_WORKFLOW_LEDGER', 'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID',
             'XDG_STATE_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME',
             'AGENT_WORKFLOW_ORCHESTRATOR', 'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG',
             'OPENCODE_BIN', 'INSTALLATION_TOKEN_CONFIG', 'OPENCODE_CONFIG', 'OPENCODE_DB',
             'AGENT_WORKFLOW_ISSUE_STATUS')
    saved = {name: os.environ.get(name) for name in names}
    with tempfile.TemporaryDirectory() as home:
        policy = os.path.join(home, 'orchestrator.toml')
        with open(policy, 'w', encoding='utf-8') as f:
            f.write('[host]\nhelpers_per_slot = 0\nslots = 1024\nper_owner = 1024\ndisk_floor_gb = 0\n\n'
                    'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n')
        os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(home, 'agents.jsonl')
        os.environ['OPENCODE_BIN'] = STAND_IN
        os.environ.pop('OPENCODE_JUNIOR_LAUNCHED', None)
        os.environ.pop('OPENCODE_SESSION_ID', None)
        os.environ.pop('REPO_OWNER_CONFIG', None)
        os.environ.pop('OPENCODE_CONFIG', None)
        os.environ['XDG_STATE_HOME'] = os.path.join(home, 'state')
        os.environ['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
        os.environ['XDG_CACHE_HOME'] = os.path.join(home, 'cache')
        # a run on a `vercel/` model reads opencode's store, and no case reads the host's own
        os.environ['OPENCODE_DB'] = os.path.join(home, 'opencode.db')
        os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
        os.environ.pop('OPENROUTER_API_KEY', None)
        # A session's `gh` mints a token where a configuration is found, and a caller may export
        # one: name a missing file, so a stand-in session's `gh` falls back to the stand-in.
        os.environ['INSTALLATION_TOKEN_CONFIG'] = os.path.join(home, 'no-installation-tokens.toml')
        os.environ['AGENT_WORKFLOW_ISSUE_STATUS'] = 'off'
        globals()['run_scope'] = lambda _memory, _session: ([], None)
        try:
            return selftest_cases(part)
        finally:
            globals()['run_scope'] = RUN_SCOPE
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


def selftest_base(expect):
    """The cases that need no run of their own, and the check of the list of parts."""
    def raises(thunk):
        """The text of the Failure `thunk()` raises, or None when it returns."""
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    def fixture(name):
        with open(os.path.join(FIXTURES, name), encoding='utf-8') as f:
            return f.read()

    with tempfile.TemporaryDirectory() as tmp:
        err_path = os.path.join(tmp, 'run.err')
        with open(err_path, 'w') as f:
            f.write(''.join(f'line {i}\n' for i in range(1, 31)))

        def stream(name):
            path = os.path.join(tmp, name)
            with open(path, 'w') as f:
                f.write(fixture(name))
            return read_events(path)

        info = parse_export(fixture('export.json'))
        events = stream('run.jsonl')
        expect('events read', len(events), 5)
        expect('export info id', info and info['id'], 'ses_fixture1')

        started = parse_export(fixture('export_start.json'))
        notime = parse_export(fixture('export_notime.json'))
        expect('a recorded start export resumes', resumable(started, 'ses_fixture2', '/work/repo'),
               True)
        expect('a session the export does not name is gone',
               resumable(started, 'ses_absent', '/work/repo'), False)
        expect('a failed export is gone', resumable(None, 'ses_fixture2', '/work/repo'), False)
        expect('a session from another worktree is not resumed',
               resumable(started, 'ses_fixture2', '/work/elsewhere'), False)
        expect('an older export whose location is the worktree resumes',
               resumable(info, 'ses_fixture1', '/work/repo'), True)
        expect('an export with no readable start time resumes',
               resumable(notime, 'ses_fixture3', '/work/repo'), True)
        text, code = summary(events, 0, '/cache/agent_workflow/opencode/run.jsonl', info, err_path)
        expect('summary text', text, fixture('expected_summary.txt'))
        expect('summary exit', code, 0)
        text, code = summary(events, 3, '/cache/agent_workflow/opencode/run.jsonl', info, err_path)
        expect('summary exit follows opencode', code, 3)
        expect('summary exit line', text.split('\n')[1], 'exit 3')
        text, code = summary(events, 'timeout', '/l.jsonl', info, err_path)
        expect('summary timeout line', text.split('\n')[1], 'exit timeout')
        expect('summary timeout exit', code, 1)
        text, code = summary(events, 0, '/l.jsonl', None, err_path)
        expect('summary without export',
               text.split('\n')[4:6], ['tokens unknown', 'cost unknown'])
        expect('summary without export exit', code, 0)

        errors = stream('run_error.jsonl')
        text, code = summary(errors, 1, '/cache/agent_workflow/opencode/run_error.jsonl', None,
                             err_path)
        expect('error summary text', text, fixture('expected_error.txt'))
        expect('error summary exit', code, 1)

        E = [
            {'type': 'tool_use', 'part': {'tool': 'shell', 'state': {
                'input': {'command': 'script/lint'},
                'metadata': {'metadata': {'exit': 0}}}}},
            {'type': 'tool_use', 'part': {'tool': 'shell', 'state': {
                'input': {'command': "printf 'a\tb'\necho \\x"},
                'metadata': {'metadata': {'exit': 1}}}}},
            {'type': 'tool_use', 'part': {'tool': 'edit', 'state': {'input': {'command': 'no'}}}},
            {'type': 'tool_use',
             'part': {'tool': 'shell', 'state': {'input': {'command': 'git push'}}}},
            {'type': 'tool_use', 'part': {'tool': 'shell', 'state': {
                'input': {'command': 'true'}, 'metadata': {'metadata': {'exit': True}}}}},
            {'type': 'tool_use', 'part': {'tool': 'shell', 'state': {'input': {}}}},
            {'type': 'tool_use', 'part': 'shell'},
            {'type': 'text',
             'part': {'tool': 'shell', 'state': {'input': {'command': 'no'}}}},
        ]
        L = ['0\tscript/lint', "1\tprintf 'a\\tb'\\necho \\\\x", '-\tgit push', '-\ttrue']
        expect('command log', command_log(E), L)
        cut = [{'type': 'tool_use', 'part': {'tool': 'shell', 'state': {
            'input': {'command': 'x' * (COMMAND_WIDTH + 1)}}}}]
        expect('command log cut', command_log(cut),
               ['-\t' + 'x' * (COMMAND_WIDTH - 3) + '...'])
        whole = [{'type': 'tool_use', 'part': {'tool': 'shell', 'state': {
            'input': {'command': 'x' * COMMAND_WIDTH}}}}]
        expect('command log width', command_log(whole), ['-\t' + 'x' * COMMAND_WIDTH])
        expect('commands path jsonl', commands_path('/c/a.jsonl'), '/c/a.commands')
        expect('commands path other', commands_path('/c/a.log'), '/c/a.log.commands')
        E = [{'type': 'step_start', 'sessionID': 'ses_c'}] + E
        text, code = summary(E, 0, '/l.jsonl', None, err_path)
        expect('summary failed count', text.split('\n')[3],
               'commands /l.commands total=4 failed=1')

        text, code = summary([{'type': 'step_start'}], 1, '/l.jsonl', None, err_path)
        expect('no session text', text,
               'exit 1\nlog /l.jsonl\n' + ''.join(f'line {i}\n' for i in range(11, 31)))
        expect('no session exit', code, 1)
        text, code = summary([], 0, '/l.jsonl', None, os.path.join(tmp, 'absent.err'))
        expect('no session, no err', (text, code), ('exit 0\nlog /l.jsonl\n', 1))

        events = [{'type': 'step_start', 'sessionID': 'ses_f'},
                  {'type': 'error', 'error': {'type': 'APIError',
                                              'message': 'rate limited\n\nretrying'}},
                  {'type': 'text', 'part': {'type': 'text', 'text': 'Outcome: done'}}]
        text, code = summary(events, 0, '/l.jsonl', None, os.path.join(tmp, 'absent.err'))
        expect('summary folds an error',
               ('error APIError: rate limited retrying' in text.split('\n'),
                outcome({'status': 'ended', 'exit': 0, 'summary': text})), (True, 'done'))
        blank = os.path.join(tmp, 'blank.err')
        with open(blank, 'w') as f:
            f.write('a\n\n  \nb\n')
        expect('no session drops blank stderr', summary([], 1, '/l.jsonl', None, blank)[0],
               'exit 1\nlog /l.jsonl\na\nb\n')

        expect('export after noise', parse_export('note\n' + fixture('export.json'))['id'],
               'ses_fixture1')
        expect('export garbage', parse_export('not json'), None)

        source = os.path.join(tmp, 'source.md')
        target = os.path.join(tmp, 'target.md')
        config = os.path.join(tmp, 'opencode.json')
        with open(source, 'w') as f:
            f.write(fixture('agent_source.md'))
        expect('agent text', agent_text(fixture('agent_source.md')), fixture('agent_expected.md'))
        expect('agent text is stable',
               agent_text(fixture('agent_source.md')),
               agent_text(fixture('agent_source.md')))
        reviewer = role_text('pull-request-reviewer', fixture('agent_source.md'))
        expect('reviewer mode', '\nmode: all\n' in reviewer, True)
        expect('reviewer cannot edit', 'action: edit' in reviewer, False)
        expect('reviewer names its source',
               'Generated from agents/pull-request-reviewer.md' in reviewer, True)
        research = role_text('research-gatherer', fixture('agent_source.md'))
        expect('research runs either way and is read-only',
               ('\nmode: all\n' in research, 'action: edit' in research,
                'action: shell' in research, 'action: webfetch' in research),
               (True, False, False, True))
        expect('research names its source',
               'Generated from agents/research-gatherer.md' in research, True)
        expect('research routes to Flash', role_model('research-gatherer'), FLASH)
        expect('a read-only role is read_only', read_only('research-gatherer'), True)
        expect('a writing role is not read_only', read_only('junior-engineer'), False)
        expect('--agent names a role that may start a session',
               primary_role('research-gatherer'), 'research-gatherer')
        expect('an unknown agent is refused',
               raises(lambda: primary_role('no-such-role')),
               "no agent 'no-such-role'; ROLES names no such role")
        ROLES['selftest-subagent'] = {'mode': 'subagent'}
        try:
            expect('a subagent-only role is refused',
                   raises(lambda: primary_role('selftest-subagent')),
                   "agent 'selftest-subagent' runs only as a subagent")
        finally:
            del ROLES['selftest-subagent']
        expect('the reviewer starts as a session (#294)',
               primary_role('pull-request-reviewer'), 'pull-request-reviewer')
        writer = role_text('technical-writer', fixture('agent_source.md'))
        expect('writer runs either way and launches one',
               ('\nmode: all\n' in writer,
                '  - { action: subagent, resource: "*", effect: allow }' in writer),
               (True, True))
        expect('senior launches subagents',
               '  - { action: subagent, resource: "*", effect: allow }' in
               role_text('senior-engineer', fixture('agent_source.md')), True)
        expect('every role pins its routed model',
               {role: role_text(role, fixture('agent_source.md')).count(
                   f'model: {role_model(role)}') for role in ROLES},
               {role: 1 for role in ROLES})
        missing = dict(ROUTES)
        del missing['senior-engineer']
        expect('a role with no route is refused',
               (raises(lambda: role_text('senior-engineer', fixture('agent_source.md'),
                                         routes=missing)) or '').startswith(
                   "no model route for role 'senior-engineer'"), True)
        expect('a missing route is named',
               route_problems(missing),
               ['opencode_junior: ROUTES has no model for the role senior-engineer'])
        expect('an unknown role is named',
               route_problems(dict(ROUTES, bench_operator=FLASH)),
               ['opencode_junior: ROUTES names an unknown role bench_operator'])
        expect('the bracket agrees with ROUTES', bracket_problems(), [])
        good_bracket = ('| specify | `senior-engineer` | `%s` |\n'
                        '| carry out | `junior-engineer` | `%s` |\n'
                        '| judge | `senior-engineer`, a fresh launch | `%s` |\n'
                        % (ROUTES['senior-engineer'], ROUTES['junior-engineer'],
                           ROUTES['senior-engineer']))
        carry_row = '| carry out | `junior-engineer` | `%s` |' % ROUTES['junior-engineer']
        expect('a bracket row with another model is refused',
               bracket_problems(good_bracket.replace(
                   carry_row, '| carry out | `junior-engineer` | `openrouter/x/other` |')),
               ['opencode_junior: the bracket row for \'carry out\' names openrouter/x/other; '
                'ROUTES gives ' + ROUTES['junior-engineer']])
        expect('a missing bracket row is refused',
               bracket_problems(good_bracket.split('\n')[0]),
               ['opencode_junior: agents/senior-engineer.md has no \'carry out\' row in '
                '"The bracket"',
                'opencode_junior: agents/senior-engineer.md has no \'judge\' row in "The bracket"'])
        unknown_route = dict(ROUTES, shepherd='openrouter/x/unknown')
        expect('a route to a model with no trailer row is refused',
               any('TRAILERS has no row for the model openrouter/x/unknown' in line
                   for line in check_problems(source, target, config, routes=unknown_route)),
               True)
        expect('a route with no configuration pin is refused',
               any('does not pin openrouter/x/unknown to one host with no fallback'
                   in line for line in config_problems(config, ['openrouter/x/unknown'])),
               True)
        def gateway(**rules):
            return {'providerOptions': {'gateway': rules}}
        routed = {'provider': {'order': ['a'], 'allow_fallbacks': False}}
        expect('each provider is pinned in its own form',
               (pinned('vercel', gateway(only=['a'])), pinned('openrouter', routed)), (True, True))
        expect('no other form is a pin',
               [pinned(*case) for case in (
                   ('vercel', routed), ('vercel', gateway(order=['a'])),
                   ('vercel', gateway(only=[])), ('vercel', gateway(only=['a', 'b'])),
                   ('vercel', gateway(only='a')), ('vercel', gateway(only=[''])),
                   ('vercel', gateway(only=['a'], models=['x/other'])),
                   ('vercel', dict(gateway(only=['a']), model='x/other')),
                   ('vercel', {'providerOptions': {'gateway': {'only': ['a']}, 'x': {}}}),
                   ('vercel', {'providerOptions': None}), ('vercel', {}), ('vercel', None),
                   ('openrouter', gateway(only=['a'])),
                   ('openrouter', {'provider': {'order': ['a'], 'allow_fallbacks': True}}),
                   ('other', gateway(only=['a'])), ('other', routed))],
               [False] * 16)
        saved_route = ROUTES['shepherd']
        ROUTES['shepherd'] = 'openrouter/x/unknown'
        try:
            expect('agent refuses a route with no trailer row',
                   (raises(lambda: run_agent(tmp)) or '').startswith(
                       'TRAILERS has no row for the model openrouter/x/unknown'), True)
        finally:
            ROUTES['shepherd'] = saved_route

        role_root = os.path.join(tmp, 'roles')
        for role in ROLES:
            role_source, _ = role_paths(role, role_root)
            os.makedirs(os.path.dirname(role_source), exist_ok=True)
            with open(role_source, 'w') as f:
                f.write(fixture('agent_source.md'))
        expect('agent writes every role', run_agent(role_root), 0)
        expect('every role is written',
               all(os.path.isfile(role_paths(role, role_root)[1]) for role in ROLES), True)
        with open(config, 'w') as f:
            f.write(fixture('config_pinned.json'))
        expect('every role clean', roles_problems(config, root=role_root), [])
        _, senior_target = role_paths('senior-engineer', role_root)
        with open(senior_target, 'a') as f:
            f.write('edited\n')
        expect('one stale role', roles_problems(config, root=role_root),
               ['opencode_junior: opencode/agents/senior-engineer.md is stale; '
                'run script/opencode_junior agent'])

        with open(target, 'w') as f:
            f.write(fixture('agent_expected.md'))
        expect('check clean', check_problems(source, target, config), [])
        for label, name in (('unpinned', 'config_unpinned.json'),
                            ('fallbacks on', 'config_fallbacks.json'),
                            ('two providers', 'config_two.json')):
            with open(config, 'w') as f:
                f.write(fixture(name))
            expect(f'check {label}', len(check_problems(source, target, config)), 1)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = report_problems(check_problems(source, target, config))
            expect(f'check {label} exit', code, 1)
            expect(f'check {label} stdout', out.getvalue(), '')
        for label, setting in (('of 2', '"subagent_depth": 2'),
                               ('of 0', '"subagent_depth": 0'),
                               ('of true', '"subagent_depth": true'),
                               ('left out', '"other": 1')):
            with open(config, 'w') as f:
                f.write(fixture('config_pinned.json').replace('"subagent_depth": 1', setting))
            expect(f'check depth {label}', check_problems(source, target, config),
                   ['opencode_junior: opencode/opencode.json does not set '
                    'experimental.subagent_depth to 1'])
        with open(config, 'w') as f:
            f.write(fixture('config_pinned.json'))
        with open(target, 'w') as f:
            f.write(fixture('agent_expected.md') + 'edited\n')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = report_problems(check_problems(source, target, config))
        expect('check stale exit', code, 1)
        expect('check stale line', err.getvalue(),
               'opencode_junior: opencode/agents/junior-engineer.md is stale; '
               'run script/opencode_junior agent\n')
        os.remove(target)
        expect('check missing target', len(check_problems(source, target, config)), 1)
        with open(target, 'w') as f:
            f.write(fixture('agent_expected.md'))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = report_problems(check_problems(source, target, config))
        expect('check clean exit', (code, out.getvalue()), (0, 'opencode_junior: clean\n'))
        real_config = os.path.join(CONFIG_DIR, 'opencode.json')
        junior_source, junior_target = role_paths(AGENT)
        expect('check without a row for the model',
               f'opencode_junior: TRAILERS has no row for the model {FLASH}'
               in check_problems(junior_source, junior_target, real_config, trailers={}), True)
        expect('check with the model row',
               f'opencode_junior: TRAILERS has no row for the model {FLASH}'
               in check_problems(junior_source, junior_target, real_config), False)
        # A routed model whose id names no snapshot and whose row states none fails the check, so
        # a lane cannot merge an unpinnable trailer (#96). Flash's own id carries `1214`, so its row
        # needs no snapshot key: that is the read-at-run-time path.
        alien = 'openrouter/deepseek/deepseek-v4.1-flash'
        unpinned = {alien: {'name': 'DeepSeek V4.1 Flash', 'address': 'noreply@deepseek.com'}}
        saved = ROUTES['junior-engineer']
        ROUTES['junior-engineer'] = alien
        try:
            expect('check refuses a routed model whose id names no snapshot',
                   any('names no snapshot' in line for line in
                       check_problems(junior_source, junior_target, real_config,
                                      trailers=unpinned)), True)
        finally:
            ROUTES['junior-engineer'] = saved

    for argv, want in ((['start', '/w', 'b', '--parent', 'none'], 'start'), (['agent'], 'agent'),
                       (['continue', '/w', 'ses_1', 'm', '--timeout', '5'], 'continue'),
                       (['mint', '--parent', 'none'], 'mint'), (['wait', 'ses_x'], 'wait'),
                       (['wait', 'ses_x', '--timeout', '0'], 'wait'),
                       (['start', '/w', 'b', '--parent', 'none', '--detach', '--pull-request',
                         'o/r#1'], 'start'),
                       (['start', '/w', 'b', '--session', 'ses_x'], 'start'),
                       (['start', '/w', 'b', '--parent', 'none', '--agent', 'research-gatherer'],
                        'start'),
                       (['continue', '/w', 's', 'm', '--detach'], 'continue')):
        expect(f'parse {argv}', parse(argv)[0], want)
    for argv in ([], ['start', '/w'], ['start', '/w', 'b', '--auto'], ['agent', 'x'],
                 ['continue', '/w', 's', 'm', '--title', 't'],
                 ['start', '/w', 'b', '--timeout', '0'], ['mint', 'x'], ['wait'],
                 ['wait', 's', '--timeout', '-1'], ['start', '/w', 'b', '--detach'],
                 ['start', '/w', 'b', '--pull-request', 'o/r#1'],
                 ['start', '/w', 'b', '--detach', '--pull-request', 'o/r'],
                 ['continue', '/w', 's', 'm', '--pull-request', 'o/r#1'],
                 ['wait', 's', '--detach'], ['start', '/w', 'b'], ['mint'],
                 ['start', '/w', 'b', '--parent', 'none', '--session', 'ses_x'],
                 ['start', '/w', 'b', '--session', 'ses_x', '--model', 'm'],
                 ['start', '/w', 'b', '--parent', 'none', '--agent', 'no-such-role'],
                 ['start', '/w', 'b', '--session', 'ses_x', '--agent', 'research-gatherer'],
                 ['continue', '/w', 's', 'm', '--parent', 'none']):
        try:
            parse(argv)
            got = 'parsed'
        except Failure:
            got = 'refused'
        expect(f'parse refuses {argv}', got, 'refused')
    expect('parse wait timeout default', parse(['wait', 's'])[1].timeout, DEFAULT_WAIT)
    expect('parse start timeout default',
           parse(['start', '/w', 'b', '--parent', 'none'])[1].timeout, DEFAULT_TIMEOUT)
    detach_ns = parse(['start', '/w', 'b', '--parent', 'none', '--detach', '--pull-request',
                       'o/r#1'])[1]
    expect('parse detach', (detach_ns.detach, detach_ns.pull_request), (True, 'o/r#1'))
    sweep_argv = ['start', '/w', 'b', '--parent', 'none', '--agent', 'shepherd', '--detach']
    try:
        sweep_ns = parse(sweep_argv)[1]
        got = (sweep_ns.detach, sweep_ns.pull_request, sweep_ns.repository, sweep_ns.issue)
    except Failure as err:
        got = str(err)
    expect('parse sweep detaches', got, (True, None, None, None))
    launched = os.environ.get('OPENCODE_JUNIOR_LAUNCHED')
    os.environ['OPENCODE_JUNIOR_LAUNCHED'] = '1'
    try:
        expect('sweep start inside a session refused', raises(lambda: parse(sweep_argv)),
               '--detach is refused inside a lane session: the detached launcher dies with this '
               'tool call; launch the child from the session that started this one')
    finally:
        if launched is None:
            del os.environ['OPENCODE_JUNIOR_LAUNCHED']
        else:
            os.environ['OPENCODE_JUNIOR_LAUNCHED'] = launched
    try:
        repository_ns = parse(['start', '/w', 'b', '--parent', 'none', '--agent', 'repo-owner',
                               '--repository', 'o/r', '--detach'])[1]
        got = (repository_ns.repository, repository_ns.detach,
               repository_ns.pull_request)
    except Failure as err:
        got = str(err)
    expect('parse repository', got, ('o/r', True, None))
    chosen_ns = parse(['start', '/w', 'b', '--parent', 'none', '--chosen'])[1]
    expect('parse chosen start', chosen_ns.chosen, True)
    junior_ns = parse(['junior-start', 'ses_' + 'a' * 26, '--chosen'])[1]
    expect('parse chosen junior-start', junior_ns.chosen, True)
    expect('parse chosen refused on another command',
           raises(lambda: parse(['drain', '--chosen'])), 'bad option --chosen')
    for label, argv, want in (
            ('parse repository needs a repository role', ['--repository', 'o/r'],
             '--repository needs --agent repo-owner or issue-triager'),
            ('parse repository other role', ['--agent', 'junior-engineer', '--repository', 'o/r'],
             '--repository needs --agent repo-owner or issue-triager'),
            ('parse bad repository',
             ['--agent', 'repo-owner', '--repository', 'bad'],
             "bad --repository 'bad'"),
            ('parse repository and pull request',
             ['--agent', 'repo-owner', '--repository', 'o/r', '--detach', '--pull-request',
              'o/r#1'],
             '--repository names the repository; drop --pull-request'),
            ('parse detach needs a target', ['--detach'],
             '--detach needs --pull-request, --repository or --issue, except with --agent '
             'shepherd'),
            ('parse detach needs a target', ['--agent', 'technical-writer', '--detach'],
             '--detach needs --pull-request, --repository or --issue, except with --agent '
             'shepherd'),
            ('parse old seat option refused', ['--agent', 'repo-owner', '--seat', 'o/r'],
             'bad option --seat')):
        expect(label, raises(lambda: parse(['start', '/w', 'b', '--parent', 'none'] + argv)),
               want)

    states = [
        {'status': 'running', 'exit': None, 'summary': None},
        {'status': 'ended', 'exit': 0, 'summary': 's\n\nOutcome: done\nok\n'},
        {'status': 'ended', 'exit': 1, 'summary': 's\n\nOutcome: done\nok\n'},
        {'status': 'ended', 'exit': 1, 'summary': 's\n\nOutcome: stopped\nwhy\n'},
        {'status': 'ended', 'exit': 0, 'summary': 's\n\nOutcome: stopped  \n'},
        {'status': 'ended', 'exit': 0, 'summary': 's\n\nAll done.\n'},
        {'status': 'ended', 'exit': 0, 'summary': 'exit 0\nlog /l\n'},
        {'status': 'ended', 'exit': 'launcher gone', 'summary': None},
        {'status': 'ended', 'exit': 0, 'summary': 's\n\nOutcome: doneFrom: x\nok\n'},
        {'status': 'ended', 'exit': 1, 'summary': 's\n\nOutcome: stoppedFrom: x\nwhy\n'},
        {'status': 'ended', 'exit': 1, 'summary': 's\n\nOutcome: doneFrom: x\nok\n'},
        {'status': 'ended', 'exit': 0, 'summary': 's\n\nOutcome: done, mostly\n'},
    ]
    for number, (state, want) in enumerate(zip(states, (
            'running', 'done', 'failed', 'stopped', 'stopped', 'failed', 'failed', 'failed',
            'done', 'stopped', 'failed', 'failed')), 1):
        expect(f'outcome {number}', outcome(state), want)

    S = 'ses_' + 'a' * 26
    R = {'session': S, 'status': 'ended', 'exit': 1, 'runs': 1,
         'summary': (f'session {S}\nexit 1\nlog /l.jsonl\n'
                     'commands /l.commands total=0 failed=0\n'
                     f'{NO_TOKENS}\ncost 0\nerror provider.quota: no credit\n\n')}
    expect('refused start',
           [refused_start({key: value for key, value in R.items() if key != 'runs'}),
            refused_start(R)],
           ['provider.quota: no credit'] * 2)
    started_refusal = {'session': S, 'status': 'ended', 'exit': 'launcher error',
                       'summary': 'launcher error: Claude Code did not start the reviewer: x'}
    expect('refused start launcher error', refused_start(started_refusal),
           'Claude Code did not start the reviewer: x')
    header_without_error = (f'session {S}\nexit 1\nlog /l.jsonl\n'
                            'commands /l.commands total=0 failed=0\n'
                            f'{NO_TOKENS}\ncost 0\n\n')
    reject_rows = [
        ('status running', dict(R, status='running')),
        ('exit 0', dict(R, exit=0)),
        ('runs 2', dict(R, runs=2)),
        ('total=1 failed=0', dict(R, summary=R['summary'].replace(
            'total=0 failed=0', 'total=1 failed=0'))),
        ('output=1', dict(R, summary=R['summary'].replace('output=0', 'output=1'))),
        ('tokens unknown', dict(R, summary=R['summary'].replace(NO_TOKENS, 'tokens unknown'))),
        ('exit timeout', dict(R, summary=R['summary'].replace('exit 1\n', 'exit timeout\n'))),
        ('exit signal SIGTERM', dict(R, exit='signal SIGTERM')),
        ('recovered provider.quota:', dict(R, summary=R['summary'].replace(
            'error provider.quota:', 'recovered provider.quota:'))),
        ('error UnknownError:', dict(R, summary=R['summary'].replace(
            'error provider.quota:', 'error UnknownError:'))),
        ('the error line only in the last message',
         dict(R, summary=header_without_error + 'error provider.quota: no credit\n')),
        ('launcher error: x', dict(R, exit='launcher error', summary='launcher error: x')),
        ('summary None', dict(R, summary=None)),
    ]
    expect('refused start rejects',
           [(label, refused_start(state)) for label, state in reject_rows],
           [(label, None) for label, _state in reject_rows])
    expect('refused start worked', refused_start(dict(started_refusal, worked=True)), None)
    expect('outcome refused',
           [outcome(dict(R, agent=role)) for role in (AGENT, 'senior-engineer', SWEEP_ROLE)],
           ['refused'] * 3)

    refusal_state = dict(
        {'session': S, 'owner': 'opencode@h/' + S, 'worktree': '/w', 'branch': 'lane/x',
         'model': FLASH, 'base': '1111111', 'runs': 1, 'status': 'ended', 'launcher_pid': 1,
         'started': '2026-12-13T00:00:00Z', 'ended': '2026-12-13T01:00:00Z', 'exit': 1,
         'summary': R['summary']}, pull_request='o/r#5')
    refusal_cases = [
        ('junior', dict(refusal_state, agent=AGENT),
         f'junior {S} refused o/r#5',
         f'junior-engineer {S} refused o/r#5 exit=1 · error provider.quota: no credit'),
        ('senior', dict(refusal_state, agent='senior-engineer'),
         f'senior-engineer {S} refused o/r#5',
         f'senior-engineer {S} refused o/r#5 exit=1 · error provider.quota: no credit'),
        ('seat', dict(refusal_state, agent=SEAT_ROLE, pull_request=None, repository='o/r'),
         f'repo-owner {S} refused o/r',
         f'repo-owner {S} refused o/r exit=1 · error provider.quota: no credit'),
        ('issue lane', dict(refusal_state, agent='senior-engineer', pull_request=None,
                            issue='o/r#4'),
         f'lane {S} refused o/r#4',
         f'senior-engineer {S} refused o/r#4 exit=1 · '
         'error provider.quota: no credit'),
        ('sweep', dict(refusal_state, agent=SWEEP_ROLE, pull_request=None, issue=None,
                       repository=None),
         f'sweep {S} refused',
         f'shepherd {S} refused - exit=1 · error provider.quota: no credit'),
    ]
    briefs, lines, junior_last = [], [], None
    for index, (_label, one, _want_brief, _want_line) in enumerate(refusal_cases):
        rendered = return_brief(one, '2222222').rstrip('\n').split('\n')
        briefs.append(rendered[0])
        lines.append(result_line(one))
        if index == 0:
            junior_last = rendered[-1]
    expect('refused first words',
           (briefs, lines, junior_last),
           ([one[2] for one in refusal_cases], [one[3] for one in refusal_cases],
            INSTRUCTIONS['refused']))

    saved_cache = os.environ.get('XDG_CACHE_HOME')
    os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, 'refused-marks-cache')
    try:
        now = utc_clock().replace(microsecond=0)
        sessions = os.path.dirname(session_path('x', REFUSED_MARK))
        os.makedirs(sessions, exist_ok=True)

        def put_mark(name, at, message='m'):
            write_state(os.path.join(sessions, name + REFUSED_MARK),
                        {'session': name, 'agent': AGENT, 'at': at, 'message': message})

        put_mark('mark-1s', utc_stamp(now - datetime.timedelta(seconds=1)), 'one')
        put_mark('mark-3599s', utc_stamp(now - datetime.timedelta(seconds=3599)), 'two')
        put_mark('mark-3600s', utc_stamp(now - datetime.timedelta(seconds=3600)), 'three')
        put_mark('mark-future', utc_stamp(now + datetime.timedelta(seconds=60)), 'four')
        put_mark('mark-damaged', 'yesterday', 'five')
        expect('refused marks',
               [mark.get('message') for mark in recent_refusals(now)],
               ['two', 'one'])
    finally:
        if saved_cache is None:
            os.environ.pop('XDG_CACHE_HOME', None)
        else:
            os.environ['XDG_CACHE_HOME'] = saved_cache
    os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, 'refused-status-cache')
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run_status(None)
        no_refused = [line for line in out.getvalue().splitlines()
                      if line.startswith('refused')]
        now = utc_clock().replace(microsecond=0)
        sessions = os.path.dirname(session_path('x', REFUSED_MARK))
        os.makedirs(sessions, exist_ok=True)
        for name, ago, message in (
                ('status-older', 100, '\x1b[31mthe oldest\x1b[0m'),
                ('status-newer', 10, 'the newer')):
            write_state(os.path.join(sessions, name + REFUSED_MARK),
                        {'session': name, 'agent': AGENT,
                         'at': utc_stamp(now - datetime.timedelta(seconds=ago)),
                         'message': message})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run_status(None, now=lambda: now)
        refused_lines = [line for line in out.getvalue().splitlines()
                         if line.startswith('refused')]
        expect('status refused',
               (no_refused, refused_lines),
               ([], ['refused 2 in the last hour: \\x1b[31mthe oldest\\x1b[0m']))
    finally:
        if saved_cache is None:
            os.environ.pop('XDG_CACHE_HOME', None)
        else:
            os.environ['XDG_CACHE_HOME'] = saved_cache

    state = {'session': S, 'owner': 'opencode@h/' + S, 'worktree': '/w', 'branch': 'lane/x',
             'pull_request': 'o/r#5', 'model': FLASH, 'base': '1111111', 'runs': 1,
             'status': 'ended', 'launcher_pid': 1, 'started': '2026-12-13T00:00:00Z',
             'ended': '2026-12-13T01:00:00Z', 'exit': 0,
             'summary': ('session ' + S + '\nexit 0\nlog /l.jsonl\n'
                         'commands /l.commands total=3 failed=1\n'
                         'tokens input=1 output=2 reasoning=3 cache_read=4 cache_write=5\n'
                         'cost 0.01\n\nOutcome: done\nAll three commits pushed.\n')}
    expected = (
        f'junior {S} done o/r#5\n'
        '\n'
        'Pull request: https://github.com/o/r/pull/5\n'
        'Worktree: /w\n'
        'Branch: lane/x\n'
        f'Junior: session {S}, owner opencode@h/{S}, model {FLASH}, run 1, exit 0\n'
        'Commits: 1111111..2222222\n'
        'Launcher summary:\n'
        f'session {S}\n'
        'exit 0\n'
        'log /l.jsonl\n'
        'commands /l.commands total=3 failed=1\n'
        'tokens input=1 output=2 reasoning=3 cache_read=4 cache_write=5\n'
        'cost 0.01\n'
        '\n'
        "The junior's last message:\n"
        '\n'
        'Outcome: done\n'
        'All three commits pushed.\n'
        '\n'
        'You are the returning senior engineer: follow "Return" in agents/senior-engineer.md '
        'of nifeos/agent_workflow. Judge the diff (git -C /w log -p 1111111..2222222) and the '
        'commands file named above against the specification. Do not read the junior\'s log or '
        'session.\n')
    expect('return brief done', return_brief(state, '2222222'), expected)

    stopped = dict(state, summary='exit 0\n\nOutcome: stopped\nThe spec is silent on X.\n')
    text = return_brief(stopped, '2222222')
    expect('return brief stopped first line', text.split('\n')[0], f'junior {S} stopped o/r#5')
    expect('return brief stopped instruction', text.rstrip('\n').split('\n')[-1],
           INSTRUCTIONS['stopped'])

    absent = dict(state, branch='', base='', exit='launcher gone', summary=None)
    lines = return_brief(absent, '').split('\n')
    at = lines.index('Commits: unknown..unknown')
    expect('return brief gone', (lines[0].endswith(' failed o/r#5'),
                                 lines[at:at + 6] == ['Commits: unknown..unknown',
                                                      'Launcher summary: none', '',
                                                      "The junior's last message:", '', '(none)'],
                                 'Branch: unknown' in lines), (True, True, True))

    # nifeos/agent_workflow#489: only a junior's last message is read for its outcome.
    said = 'exit 0\n\nFrom: a \u00b7 To: b\nResult: ready to arm\n'
    for role in ('senior-engineer', 'lane', 'shepherd'):
        report = dict(state, agent=role, summary=said)
        lines = return_brief(report, '2222222').rstrip('\n').split('\n')
        expect(f'return brief {role} ended',
               (lines[0], any(line.startswith(f'{role}: session {S}, ') for line in lines),
                f"The {role}'s last message:" in lines, 'From: a \u00b7 To: b' in lines, lines[-1]),
               (f'{role} {S} ended o/r#5', True, True, True,
                ROLE_INSTRUCTION.format(role=role, started='2026-12-13T00:00:00Z')))
        expect(f'return brief {role} takes nothing of a junior',
               [text for text in ('Junior: ', "junior's", 'Answer a stop', 'follow "Return"')
                if text in '\n'.join(lines)], [])
    senior = dict(state, agent='senior-engineer')
    for label, change, want in (
            ('empty message', {'summary': 'exit 0\nlog /l\n'}, 'ended'),
            ('a junior\'s stop line', {'summary': 's\n\nOutcome: stopped\nx\n'}, 'ended'),
            ('a junior\'s done line and exit 1', {'exit': 1}, 'failed'),
            ('timeout', {'exit': 1, 'summary': 'exit timeout\nlog /l\n'}, 'failed'),
            ('signal', {'exit': 'signal SIGTERM', 'summary': None}, 'failed'),
            ('launcher gone', {'exit': 'launcher gone', 'summary': None}, 'failed')):
        ended = dict(senior, **change)
        expect(f'senior end {label}',
               (return_brief(ended, '').split('\n')[0], result_line(ended).split(' ')[2]),
               (f'senior-engineer {S} {want} o/r#5', want))
    for role in (None, 'no-such-role', AGENT):
        expect(f'return brief agent {role} is a junior',
               return_brief(dict(state, agent=role), '2222222'), expected)
    for change, want in (
            ({}, f'junior {S} running o/r#5'),
            ({'agent': AGENT}, f'junior {S} running o/r#5'),
            ({'agent': 'senior-engineer'}, f'senior-engineer {S} running o/r#5'),
            ({'agent': 'senior-engineer', 'pull_request': None, 'issue': 'o/r#4'},
             f'lane {S} running o/r#4'),
            ({'agent': 'repo-owner', 'pull_request': None, 'repository': 'o/r'},
             f'repo-owner {S} running o/r'),
            ({'agent': SWEEP_ROLE, 'pull_request': None}, f'sweep {S} running')):
        expect(f'running line {want.split(" ")[0]} {change.get("agent")}',
               running_line(dict(state, **change)), want)

    failed_sweep = dict(state, pull_request=None, repository=None, issue=None, agent=SWEEP_ROLE,
                        exit=1)
    try:
        lines = return_brief(failed_sweep, '2222222').split('\n')
        got = (lines[0], lines[2], any(line.startswith('Pull request:') for line in lines),
               any(line.startswith('Sweep: session') for line in lines),
               "The sweep's last message:" in lines, lines[-2])
    except TypeError as err:
        got = str(err)
    expect('sweep return brief failed', got,
           (f'sweep {S} failed', 'Worktree: /w', False, True, True, SWEEP_INSTRUCTION))

    ids = load_agent_id()
    ledger = ids.default_ledger()
    root = ids.mint(ledger, None, 'claude-code', handle='session-selftest')
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_mint(type('Args', (), {'parent': root}))
    found = re.fullmatch(r'session (ses_[0-9a-f]{26})\nagent ([0-9a-f-]{36})\nowner opencode@'
                         + re.escape(local_host()) + r'/\2\n', out.getvalue())
    expect('mint output', (code, found is not None), (0, True))
    minted_session, minted_agent = found.groups() if found else ('', '')

    def junior(session):
        record = ids.by_handle(ids.agents(ids.read_rows(ledger)), session) or {}
        return [record.get(key) for key in ('agent', 'parent', 'harness', 'agent_type', 'model')]

    expect('mint row', junior(minted_session),
           [minted_agent, root, 'opencode', AGENT, FLASH])
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            run_mint(type('Args', (), {'parent': ids.uuid7()}))
        got = 'minted'
    except Failure as err:
        got = str(err)
    expect('mint refuses an unknown parent', got.startswith('no agent '), True)

    expect('mint matches', re.fullmatch(r'ses_[0-9a-f]{26}', mint_session()) is not None, True)
    expect('mint differs', mint_session() != mint_session(), True)
    expect('owner note', owner_note('h', 'ses_x'),
           'Launcher note (script/opencode_junior): your own owner string is opencode@h/ses_x. '
           "The lane's owner is the one your brief names; use your own string only where the "
           'brief tells you to take a lane.')
    expect('read-only note', read_only_note('research-gatherer'),
           'Launcher note (script/opencode_junior): you run as research-gatherer, a read-only '
           'role: you hold no edit and no shell, so you write no file, commit nothing and push '
           'nothing. Your last message is your report.')
    expect('a writing role gets the owner and trailer notes',
           launcher_notes('junior-engineer', 'h', 'ses_x', 'T'),
           [owner_note('h', 'ses_x'), trailer_note('T'), SCRATCH_NOTE])
    expect('a read-only role gets one note, and no trailer note',
           launcher_notes('research-gatherer', 'h', 'ses_x', 'T'),
           [read_only_note('research-gatherer')])
    ROUTER_LINE = 'Co-Authored-By: OpenRouter Free Models Router <noreply@openrouter.ai>'
    DEFAULT_LINE = 'Co-Authored-By: DeepSeek V4.1 Flash 1214 <noreply@deepseek.com>'
    expect('the default model id names its snapshot', snapshot_of(FLASH), '1214')
    expect('a dated snapshot is read', snapshot_of('openrouter/x/m-20260910'), '20260910')
    expect('an id with no snapshot', snapshot_of('openrouter/openrouter/free'), None)
    expect('trailer of the default',
           raises(lambda: trailer(FLASH)) or trailer(FLASH), DEFAULT_LINE)
    expect('the default trailer names the snapshot, not the alias',
           trailer(FLASH).endswith('DeepSeek V4.1 Flash 1214 <noreply@deepseek.com>'), True)
    expect('the earlier snapshot still has its trailer and its pin',
           (raises(lambda: trailer(FLASH_EARLIER)) or trailer(FLASH_EARLIER),
            config_problems(os.path.join(CONFIG_DIR, 'opencode.json'), [FLASH_EARLIER])),
           ('Co-Authored-By: DeepSeek V4.1 Flash 1017 <noreply@deepseek.com>', []))
    expect('every role is routed to one Flash model', set(BUILTIN_ROUTES.values()), {FLASH})
    expect('trailer of the router',
           raises(lambda: trailer('openrouter/openrouter/free'))
           or trailer('openrouter/openrouter/free'), ROUTER_LINE)
    expect('trailer of an unknown model',
           (raises(lambda: trailer('openrouter/x/unknown')) or '').startswith(
               "no trailer for model 'openrouter/x/unknown'"), True)
    # A row whose model id names no snapshot and which states none is refused, never given the
    # bare alias: the launcher writes no trailer it cannot pin (#96).
    unpinned = {'openrouter/x/flash': {'name': 'X Flash', 'address': 'noreply@x.ai'}}
    expect('a model with no snapshot is refused',
           (raises(lambda: trailer('openrouter/x/flash', unpinned)) or '').startswith(
               "the model 'openrouter/x/flash' names no snapshot"), True)
    named = {'openrouter/x/flash': {'name': 'X Flash', 'address': 'noreply@x.ai',
                                    'snapshot': '20260910'}}
    expect('a row that names the snapshot is taken',
           raises(lambda: trailer('openrouter/x/flash', named))
           or trailer('openrouter/x/flash', named),
           'Co-Authored-By: X Flash 20260910 <noreply@x.ai>')
    wrong = {'openrouter/x/flash-1017': {'name': 'X Flash', 'address': 'noreply@x.ai',
                                         'snapshot': '20260910'}}
    expect('a row that contradicts the id is refused',
           (raises(lambda: trailer('openrouter/x/flash-1017', wrong)) or '').startswith(
               "the TRAILERS row for 'openrouter/x/flash-1017' states snapshot '20260910'"), True)
    expect('trailer note', trailer_note('T'),
           'Launcher note (script/opencode_junior): sign every commit with exactly this trailer, '
           'as its last line: T. If your brief names another, stop and report the difference.')
    before_621 = ('A brief written before nifeos/agent_workflow#621 names DeepSeek V4.1 Flash '
                  '1017: this trailer replaces that one')
    expect('the note accepts a brief from before #621',
           [before_621 in trailer_note(line) for line in
            (trailer(FLASH), trailer(FLASH_EARLIER), trailer(CLAUDE_SONNET))],
           [True, False, False])
    expect('continue message of the router',
           raises(lambda: continue_message('openrouter/openrouter/free', 'm'))
           or continue_message('openrouter/openrouter/free', 'm'),
           trailer_note(ROUTER_LINE) + '\n\nm')
    expect('continue message of an unknown model',
           (raises(lambda: continue_message('x/y', 'm')) or '').startswith('no trailer for model'),
           True)
    expect('continue message of a read-only role',
           continue_message(FLASH, 'm', 'research-gatherer'),
           read_only_note('research-gatherer') + '\n\nm')

    def start_with(brief_text, **fields):
        """run_start against a recording Popen: (the commands it ran, its refusal or None)."""
        recorded = []

        class Recorder:
            def __init__(self, command, **kwargs):
                recorded.append(command)
                self.pid = 0
                self.returncode = 0

            def wait(self, timeout=None):
                return 0

        with tempfile.TemporaryDirectory() as tmp:
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w') as f:
                f.write(brief_text)
            real_popen, real_find = subprocess.Popen, find_binary
            real_export, real_stdout, real_kill = export_session, sys.stdout, kill_tree
            real_cache = os.environ.get('XDG_CACHE_HOME')
            subprocess.Popen = Recorder
            globals()['find_binary'] = lambda: 'opencode'
            globals()['export_session'] = lambda *a: None
            globals()['kill_tree'] = lambda *a, **k: None
            os.environ['XDG_CACHE_HOME'] = tmp
            sys.stdout = io.StringIO()
            refusal = None
            try:
                class Args:
                    worktree, title, model, timeout = tmp, None, None, 5
                    session, detach, pull_request, parent = None, False, None, 'none'
                    agent = None

                Args.brief = brief
                for key, value in fields.items():
                    setattr(Args, key, value)
                run_start(Args)
            except Failure as err:
                refusal = str(err)
            finally:
                sys.stdout = real_stdout
                subprocess.Popen = real_popen
                globals()['find_binary'] = real_find
                globals()['export_session'] = real_export
                globals()['kill_tree'] = real_kill
                if real_cache is None:
                    del os.environ['XDG_CACHE_HOME']
                else:
                    os.environ['XDG_CACHE_HOME'] = real_cache
        return recorded, refusal

    recorded, refusal = start_with('plan-review of o/r#9: do the thing')
    command = recorded[0] if recorded else []
    at = command.index('--session') if '--session' in command else -1
    minted = command[at + 1] if at >= 0 else ''
    expect('start passes --session', re.fullmatch(r'ses_[0-9a-f]{26}', minted) is not None,
           True)
    message = command[-1] if command else ''
    expect('start puts -- before the message', command[-2:-1], ['--'])
    agent = junior(minted)[0]
    expect('start mints the junior', junior(minted)[1:],
           [None, 'opencode', AGENT, FLASH])
    expect('start message opens with the line', message.split('\n')[0],
           ids.brief_line(agent, None) if agent else 'no row')
    expect('start message gives the owner', message.split('\n\n')[0].split('\n')[1:],
           [owner_note(local_host(), agent), trailer_note(DEFAULT_LINE), SCRATCH_NOTE])
    expect('start message keeps the brief', message.split('\n\n', 1)[1:], ['plan-review of o/r#9: do the thing'])

    recorded, refusal = start_with('what is X', agent='research-gatherer')
    command = recorded[0] if recorded else []
    at = command.index('--session') if '--session' in command else -1
    research_session = command[at + 1] if at >= 0 else ''
    expect('start --agent passes the role to opencode',
           command[command.index('--agent') + 1] if '--agent' in command else None,
           'research-gatherer')
    expect('start --agent records the role and its model',
           junior(research_session)[3:], ['research-gatherer', FLASH])
    expect('start --agent gives the read-only note, and no trailer note',
           (command[-1] if command else '').split('\n\n')[0].split('\n')[1:],
           [read_only_note('research-gatherer')])
    expect('start --agent keeps the brief',
           (command[-1] if command else '').split('\n\n', 1)[1:], ['what is X'])
    expect('the role a session recorded', session_role(ids, research_session),
           'research-gatherer')
    expect('a session with no row runs the junior',
           session_role(ids, 'ses_' + '9' * 26), AGENT)

    before = len(ids.read_rows(ledger))
    recorded, refusal = start_with('what is X', agent='no-such-role')
    expect('start refuses an unknown agent',
           (recorded, (refusal or '').startswith("no agent 'no-such-role'"),
            len(ids.read_rows(ledger)) - before), ([], True, 0))

    recorded, refusal = start_with('plan-review of o/r#9: do the thing', model='openrouter/openrouter/free')
    command = recorded[0] if recorded else []
    at = command.index('--session') if '--session' in command else -1
    router = command[at + 1] if at >= 0 else ''
    expect('start message gives the router trailer',
           (command[-1] if command else '').split('\n\n')[0].split('\n')[2:],
           [trailer_note(ROUTER_LINE), SCRATCH_NOTE])
    expect('start records the router model', junior(router)[4], 'openrouter/openrouter/free')

    before = len(ids.read_rows(ledger))
    recorded, refusal = start_with('plan-review of o/r#9: do the thing', model='openrouter/x/unknown')
    expect('start refuses an unknown model',
           (recorded, (refusal or '').startswith('no trailer for model'),
            len(ids.read_rows(ledger)) - before), ([], True, 0))

    recorded, refusal = start_with('plan-review of o/r#9: do the thing', parent=ids.uuid7())
    expect('start refuses an unknown parent',
           (recorded, (refusal or '').startswith('no agent ')), ([], True))
    recorded, refusal = start_with(ids.brief_line(root, None) + '\ndo the thing')
    expect('start refuses a brief with an Agent line', (recorded, refusal),
           ([], 'the brief begins with an Agent line; the launcher writes it'))
    recorded, refusal = start_with('plan-review of o/r#9: do the thing', parent=None, session=minted_session)
    command = recorded[0] if recorded else []
    expect('start --session runs the minted junior',
           (command[command.index('--session') + 1] if '--session' in command else None,
            (command[-1] if command else '').split('\n')[0]),
           (minted_session, ids.brief_line(minted_agent, root) if minted_agent else 'no row'))
    expect('start --session mints no second row',
           sum(1 for row in ids.read_rows(ledger) if row.get('handle') == minted_session), 1)
    recorded, refusal = start_with('plan-review of o/r#9: do the thing', parent=None, session='ses_' + 'f' * 26)
    expect('start --session refuses a session mint did not write',
           (recorded, (refusal or '').startswith('no opencode agent for session ses_' + 'f' * 26)),
           ([], True))

    reached = []
    real_find = find_binary
    globals()['find_binary'] = lambda: reached.append('find_binary') or 'opencode'
    try:
        with tempfile.TemporaryDirectory() as tmp:
            class ContinueArgs:
                worktree, session, model = tmp, 'ses_' + 'a' * 26, 'x/y'
                message, detach, timeout = os.path.join(tmp, 'absent.md'), False, 5
            got = raises(lambda: run_continue(ContinueArgs)) or ''
    finally:
        globals()['find_binary'] = real_find
    expect('continue refuses an unknown model', got.startswith('no trailer for model'), True)
    expect('continue refuses before opencode', reached, [])

    launcher = ['python3', '/a/script/opencode_junior', 'start', '/w', '/b', '--session', 'ses_x']
    nested = ['/usr/bin/python3', 'script/opencode_junior', 'start', '/w', '/b']
    ancestors = {1: (0, ['/sbin/init']), 20: (1, launcher),
                 30: (20, ['/usr/local/bin/opencode', 'run', '--standalone']),
                 40: (30, ['/bin/zsh', '-c', 'env', '-u', 'OPENCODE_JUNIOR_LAUNCHED',
                           'script/opencode_junior', 'start']),
                 50: (40, nested)}
    alone = {1: (0, ['/sbin/init']), 50: (1, nested)}
    expect('ancestry finds the launcher above opencode', launcher_ancestor(ancestors, 50), 20)
    expect('ancestry ignores a shell whose command names the launcher',
           launcher_ancestor({1: (0, ['/sbin/init']),
                              40: (1, ['/bin/bash', '-c', 'script/opencode_junior', 'start']),
                              50: (40, nested)}, 50), None)
    expect('ancestry does not count the process itself', launcher_ancestor(alone, 50), None)
    expect('ancestry stops at a loop',
           launcher_ancestor({1: (2, ['a']), 2: (1, ['b']), 50: (1, nested)}, 50), None)
    expect('ancestry refuses a table without this process',
           raises(lambda: launcher_ancestor({}, 50)),
           'the process table does not list this process, so whether it is inside a lane '
           'session cannot be told')
    expect('ancestry refuses a parent the table contradicts',
           raises(lambda: launcher_ancestor({os.getpid(): (os.getppid() + 1, ['x'])})),
           'the process table disagrees with this process about its parent, so whether it is '
           'inside a lane session cannot be told')
    expect('process table reads ps output',
           process_arguments('    1     0 /sbin/init\n   50     1 python3 x/opencode_junior start\n'
                             '   51    50\n'),
           {1: (0, ['/sbin/init']), 50: (1, ['python3', 'x/opencode_junior', 'start']),
            51: (50, [])})
    expect('process table refuses a duplicated pid',
           process_arguments('    1     0 /sbin/init\n   50     1 a\n   50     1 forged\n'), {})
    expect('launcher runs', [is_launcher_run(words) for words in (
        ['python3', 'x/opencode_junior', 'continue', '/w', 's', 'm'],
        ['/x/script/opencode_junior', 'drain'],
        ['Python', '-I', '/x/opencode_junior', 'start', '/w', '/b'],
        ['python3', 'x/opencode_junior', 'wait', 's'],
        ['python3', 'x/opencode_junior', '--selftest'],
        ['python3', 'x/opencode_junior'],
        ['python3', '-c', 'x', 'x/opencode_junior', 'start'],
        ['sh', 'x/opencode_junior', 'start'])],
           [True, True, True, False, False, False, False, False])
    expect('ancestry reads this process',
           '--selftest' in process_arguments().get(os.getpid(), (0, []))[1], True)
    expect('the launcher runs isolated', sys.flags.isolated, 1)
    expect('inside by ancestry with neither variable', inside_lane_session({}, ancestors, 50),
           True)
    expect('inside: the stand-in skips ancestry',
           inside_lane_session({'OPENCODE_BIN': STAND_IN}, ancestors, 50), False)
    expect('inside: a stand-in elsewhere does not',
           inside_lane_session({'OPENCODE_BIN': '/elsewhere/fake_opencode'}, ancestors, 50), True)
    expect('inside: no launcher above', inside_lane_session({}, alone, 50), False)

    table = {10: 1, 11: 10, 12: 11, 13: 12, 20: 1, 21: 20, 30: 11}
    expect('descendants', descendants(10, table), {11, 12, 13, 30})
    expect('descendants of a leaf', descendants(13, table), set())
    expect('descendants of an unknown pid', descendants(99, table), set())
    expect('process table has this process', process_table().get(os.getpid()), os.getppid())
    expect('env PWD', opencode_env('/some/dir')['PWD'], '/some/dir')
    expect('env PWD absolute', os.path.isabs(opencode_env('rel')['PWD']), True)
    expect('env marks a launched session',
           opencode_env('/some/dir').get('OPENCODE_JUNIOR_LAUNCHED'), '1')
    content = os.environ.get('OPENCODE_CONFIG_CONTENT')
    os.environ['OPENCODE_CONFIG_CONTENT'] = '{"default_agent":"orchestrator"}'
    try:
        made = opencode_env('/some/dir')
    finally:
        if content is None:
            del os.environ['OPENCODE_CONFIG_CONTENT']
        else:
            os.environ['OPENCODE_CONFIG_CONTENT'] = content
    expect('config content dropped',
           ('OPENCODE_CONFIG_CONTENT' in made, made.get('OPENCODE_CONFIG_DIR')),
           (False, CONFIG_DIR))

    folder = os.path.join(ROOT, 'script', 'session_path')
    program = os.path.join(folder, 'gh')
    join = os.pathsep.join
    other = os.path.join(os.sep, 'elsewhere', 'script', 'session_path')
    expect('session path goes first and the rest keeps its order',
           with_session_path(join(['/a', '/b'])), join([folder, '/a', '/b']))
    expect('session path held twice is first and once',
           (with_session_path(join([folder, '/a', folder, '/b'])),
            with_session_path(join(['/a', folder, '/b', folder]))),
           (join([folder, '/a', '/b']), join([folder, '/a', '/b'])))
    expect('session path with no PATH comes before the default one',
           (with_session_path(None), with_session_path('')),
           (join([folder, os.defpath]), join([folder, os.defpath])))
    expect('session path leaves the folder of another checkout',
           with_session_path(join(['/a', other])), join([folder, '/a', other]))
    before = os.environ.get('PATH')
    # A self-test run inside a launched session already has the folder: start without it.
    bare = join(p for p in (before or os.defpath).split(os.pathsep) if p != folder)
    os.environ['PATH'] = bare
    try:
        for label, make in (('opencode', opencode_env), ('claude', claude_env)):
            entries = make('/some/dir')['PATH'].split(os.pathsep)
            expect(f'env {label} finds the read-only gh first',
                   (entries[0], entries.count(folder),
                    shutil.which('gh', path=join(entries))), (folder, 1, program))
        expect('env leaves the process PATH alone', os.environ.get('PATH'), bare)
    finally:
        if before is None:
            del os.environ['PATH']
        else:
            os.environ['PATH'] = before
    config = os.environ.get('INSTALLATION_TOKEN_CONFIG')
    expect('selftest names a missing installation token configuration',
           bool(config) and not os.path.exists(config), True)

    barrier = threading.Barrier(2, timeout=30)

    def together(part):
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            return (1, '', '')
        return (0, f'x selftest: {2 if part == "two" else 3} cases pass\n', '')

    expect('selftest parts: two run at the same time and their counts add',
           run_selftest_parts('x', ['two', 'three'], together, limit=2),
           (0, 'x selftest: 5 cases pass\n', ''))

    lock = threading.Lock()
    state = {'running': 0, 'most': 0}

    def counted(part):
        with lock:
            state['running'] += 1
            state['most'] = max(state['most'], state['running'])
        time.sleep(0.05)
        with lock:
            state['running'] -= 1
        return (0, 'x selftest: 1 cases pass\n', '')

    run_selftest_parts('x', ['a', 'b', 'c'], counted, limit=1)
    expect('selftest parts: a limit of one runs one at a time', state['most'], 1)

    def one_failed(part):
        if part == 'bad':
            return (1, '', 'boom\n')
        return (0, 'x selftest: 1 cases pass\n', '')

    code, out, err = run_selftest_parts('x', ['ok', 'bad'], one_failed, limit=2)
    expect('selftest parts: a failed part fails the run with its stderr',
           (code, out, 'boom' in err and 'part bad failed (exit status 1)' in err),
           (1, '', True))

    def no_summary(part):
        return (0, 'hello\n', '')

    code, out, err = run_selftest_parts('x', ['p'], no_summary, limit=1)
    expect('selftest parts: a part with no summary fails',
           (code, 'printed no summary' in err), (1, True))

    def zero_cases(part):
        return (0, 'x selftest: 0 cases pass\n', '')

    code, out, err = run_selftest_parts('x', ['p'], zero_cases, limit=1)
    expect('selftest parts: a part with a summary of no case fails',
           (code, 'ran no case' in err), (1, True))

    def killed(part):
        return (-9, '', '')

    code, out, err = run_selftest_parts('x', ['p'], killed, limit=1)
    expect('selftest parts: a part ended by a signal names its status',
           (code, 'exit status -9' in err), (1, True))

    seen = []

    def recorded(part):
        seen.append(part)
        return (0, 'opencode_junior selftest: 1 cases pass\n', '')

    real_start = globals()['start_selftest_part']
    globals()['start_selftest_part'] = recorded
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_whole_selftest()
    finally:
        globals()['start_selftest_part'] = real_start
    names = sorted(name for name, _ in SELFTEST_PARTS)
    expect('selftest parts: the run with no part starts each part once',
           (code, sorted(seen), out.getvalue(), err.getvalue()),
           (0, names, f'opencode_junior selftest: {len(names)} cases pass\n', ''))

    globals()['start_selftest_part'] = lambda part: (1, '', 'boom\n')
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_whole_selftest()
    finally:
        globals()['start_selftest_part'] = real_start
    expect('selftest parts: the run with no part passes a failure on',
           (code, out.getvalue(), err.getvalue().count('boom')), (1, '', len(names)))

    code, out, err = start_selftest_part('nope')
    expect('selftest parts: a child runs the launcher with the part it is given',
           (code, out, err.startswith("opencode_junior selftest: no part 'nope'")),
           (1, '', True))

    real_parts = SELFTEST_PARTS
    real_missing = globals()['selftest_missing']
    globals()['SELFTEST_PARTS'] = (('empty', lambda expect: None),)
    globals()['selftest_missing'] = lambda part, labels: []
    err = io.StringIO()
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = selftest_cases('empty')
    finally:
        globals()['SELFTEST_PARTS'] = real_parts
        globals()['selftest_missing'] = real_missing
    expect('selftest parts: a part that runs no case fails',
           (code, 'empty: ran no case' in err.getvalue()), (1, True))

    saved_status_env = os.environ.get('AGENT_WORKFLOW_ISSUE_STATUS')
    real_status_loader = globals()['load_issue_status']
    status_calls = []

    class FakeStatus:
        @staticmethod
        def first_work(ref):
            status_calls.append(ref)

    def broken_status_loader():
        raise Failure('no issue status')

    class RecordingStatus:
        @staticmethod
        def first_work(ref):
            status_calls.append(ref)

    try:
        os.environ.pop('AGENT_WORKFLOW_ISSUE_STATUS', None)
        globals()['load_issue_status'] = lambda: FakeStatus
        status_calls.clear()
        note_issue_status('o/r#7')
        noted = list(status_calls)
        globals()['load_issue_status'] = broken_status_loader
        try:
            note_issue_status('o/r#7')
            swallowed = True
        except Exception:
            swallowed = False
        os.environ['AGENT_WORKFLOW_ISSUE_STATUS'] = 'off'
        globals()['load_issue_status'] = lambda: RecordingStatus
        status_calls.clear()
        note_issue_status('o/r#7')
        off_calls = list(status_calls)
        expect('issue status noted on a start', (noted, swallowed, off_calls),
               (['o/r#7'], True, []))
    finally:
        globals()['load_issue_status'] = real_status_loader
        if saved_status_env is None:
            os.environ.pop('AGENT_WORKFLOW_ISSUE_STATUS', None)
        else:
            os.environ['AGENT_WORKFLOW_ISSUE_STATUS'] = saved_status_env

    selftest_parts_listed(expect)



def selftest_waits(expect):
    """Waiting records on the launcher: `--waiting` refusals, a waiting start that a kept slot
    does not refuse, `continue --waiting` on a resumable and an unresumable session, and the
    `slot` and `waiting` lines of `status`. Stand-ins only; no model, no network."""
    script = os.path.abspath(__file__)
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'XDG_CONFIG_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'OPENCODE_BIN', 'HOME', 'OPENCODE_JUNIOR_LAUNCHED',
             'OPENCODE_SESSION_ID', 'FAKE_OPENCODE_EXPORT', 'FAKE_OPENCODE_SAY',
             'FAKE_OPENCODE_RUN', 'FAKE_OPENCODE_RUN_DONE', 'GIT_CEILING_DIRECTORIES')
    previous = {name: os.environ.get(name) for name in names}
    original_path = os.environ.get('PATH') or os.defpath
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            for name in names:
                os.environ.pop(name, None)
            worktree = os.path.join(tmp, 'worktree')
            other = os.path.join(tmp, 'other')
            os.makedirs(worktree)
            os.makedirs(other)
            policy = os.path.join(tmp, 'policy.toml')
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 2\nper_owner = 3\n'
                        'disk_floor_gb = 0\n\n[remediate]\nprune_command = ""\n')
            ledger = os.path.join(tmp, 'agents.jsonl')
            env = {name: value for name, value in os.environ.items()
                   if not name.startswith('FAKE_OPENCODE_') and not name.startswith('GIT_')}
            env.update(OPENCODE_BIN=STAND_IN, HOME=tmp,
                       XDG_CACHE_HOME=os.path.join(tmp, 'cache'),
                       XDG_STATE_HOME=os.path.join(tmp, 'state'),
                       XDG_CONFIG_HOME=os.path.join(tmp, 'config'),
                       AGENT_WORKFLOW_ORCHESTRATOR=policy, AGENT_WORKFLOW_LEDGER=ledger,
                       GIT_CEILING_DIRECTORIES=os.path.dirname(tmp),
                       FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_SAY='done',
                       PYTHONDONTWRITEBYTECODE='1')
            env['PATH'] = gh_stand_in(tmp) + os.pathsep + original_path
            state_path = os.path.join(env['XDG_STATE_HOME'], 'agent_workflow', 'orchestrator.json')
            sessions = os.path.join(env['XDG_CACHE_HOME'], 'agent_workflow', 'opencode',
                                    'sessions')

            def run(*args, extra=None):
                call_env = dict(env)
                if extra:
                    for name, value in extra.items():
                        if value is None:
                            call_env.pop(name, None)
                        else:
                            call_env[name] = value
                r = subprocess.run([script, *args], env=call_env, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=60)
                return r.returncode, r.stdout, r.stderr

            def write_state(state):
                os.makedirs(os.path.dirname(state_path), exist_ok=True)
                with open(state_path, 'w', encoding='utf-8') as f:
                    json.dump(state, f)

            def load_state():
                with open(state_path, encoding='utf-8') as f:
                    return json.load(f)

            def write_file(name, text):
                path = os.path.join(tmp, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                return path

            def session_of(out):
                found = re.search(SESSION_FORM, out)
                return found.group(0) if found else ''

            def wait_ended(session):
                run('wait', session, '--timeout', '30')

            brief = write_file('brief.md', 'The event is the end of a wait on o/r#7: its wait '
                               'for architect is over.\n')
            message = write_file('message.md', 'The event is the end of a wait on o/r#7: its '
                                 'wait for architect is over.\n')
            refused = [
                run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                    '--pull-request', 'o/r#7', '--waiting', 'o/r#7'),
                run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                    '--detach', '--pull-request', 'o/r#7', '--waiting', 'bad'),
                run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                    '--detach', '--issue', 'o/r#7', '--waiting', 'o/r#8'),
                run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                    '--detach', '--pull-request', 'o/r#7', '--waiting', 'o/r#7',
                    extra={'OPENCODE_JUNIOR_LAUNCHED': '1'}),
            ]
            expect('waiting --waiting refusals',
                   [(code, ('--waiting needs --detach and an issue' in err,
                            '--waiting must name the --issue it takes up' in err,
                            'inside a lane session' in err))
                    for code, _out, err in refused],
                   [(1, (True, False, False)), (1, (True, False, False)),
                    (1, (False, True, False)), (1, (False, False, True))])

            write_state({'rows': [], 'queue': [], 'last_prune': None,
                         'kept': {'slots': 2, 'at': datetime.datetime.now(
                             datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}})
            new_work = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent',
                           'none', '--detach', '--pull-request', 'o/r#8')
            waiting_start = run('start', worktree, brief, '--agent', 'senior-engineer',
                                '--parent', 'none', '--detach', '--pull-request', 'o/r#7',
                                '--waiting', 'o/r#7')
            waiting_session = session_of(waiting_start[1])
            if waiting_session:
                wait_ended(waiting_session)
            queued = load_state().get('queue') or []
            expect('waiting start --waiting admits a slot a kept slot refuses new work',
                   (new_work[0], 'orchestrator: queued' in new_work[1], waiting_start[0],
                    bool(waiting_session), len(queued),
                    queued[0].get('args', {}).get('pull_request') if queued else None),
                   (0, True, 0, True, 1, 'o/r#8'))

            write_state({'rows': [
                {'session': 'ses_' + 'l' * 26, 'owner': 'o', 'lane': 'o/r#8',
                 'started': '2026-12-01T11:00:00Z', 'heartbeat': '2026-12-01T11:00:00Z',
                 'pid': os.getpid()},
                {'session': 'ses_' + 'm' * 26, 'owner': 'o', 'lane': 'o/r#9',
                 'started': '2026-12-01T11:00:00Z', 'heartbeat': '2026-12-01T11:00:00Z',
                 'pid': os.getpid()}], 'queue': [], 'last_prune': None})
            refused_slot = run('start', worktree, brief, '--agent', 'senior-engineer',
                               '--parent', 'none', '--detach', '--pull-request', 'o/r#7',
                               '--waiting', 'o/r#7')
            expect('waiting start never queues when the slot is refused',
                   (refused_slot[0],
                    'not admitted (slots full' in refused_slot[2]
                    and 'a waiting issue takes the next free slot' in refused_slot[2],
                    load_state().get('queue')),
                   (1, True, []))

            write_state({'rows': [], 'queue': [], 'last_prune': None})
            with open(policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nhelpers_per_slot = 0\nslots = 2\nper_owner = 3\n'
                        'disk_floor_gb = 0\nunfinished_limit = 0\n\n'
                        '[remediate]\nprune_command = ""\n')
            plain_start = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent',
                              'none', '--detach', '--issue', 'o/r#7')
            write_state({'rows': [], 'queue': [], 'last_prune': None})
            issue_start = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent',
                              'none', '--detach', '--issue', 'o/r#7', '--waiting', 'o/r#7')
            issue_session = session_of(issue_start[1])
            if issue_session:
                wait_ended(issue_session)
            claims_path = os.path.join(os.path.dirname(env['PATH'].split(os.pathsep)[0]),
                                       'claims.json')
            expect('waiting start --waiting with --issue makes no claim write',
                   (issue_start[0], bool(issue_session), os.path.exists(claims_path)),
                   (0, True, False))
            expect('waiting start --waiting is not refused by the unfinished cap',
                   (plain_start[0], 'unfinished' in plain_start[2] or 'limit 0' in plain_start[2],
                    issue_start[0]),
                   (2, True, 0))
            write_state({'rows': [], 'queue': [], 'last_prune': None})
            started = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent',
                          'none', '--detach', '--pull-request', 'o/r#7')
            old = session_of(started[1])
            if old:
                wait_ended(old)
            old_state = read_state(os.path.join(sessions, f'{old}.json')) or {}
            record = {'issue': 'o/r#7', 'owner': old_state.get('owner'), 'session': old,
                      'worktree': worktree, 'pull_request': 'o/r#7',
                      'wait': {'kind': 'architect', 'target': None, 'date': None},
                      'since': '2026-12-01T11:30:00Z'}
            write_state({'rows': [], 'queue': [], 'last_prune': None})
            no_record = run('continue', worktree, old, message, '--detach', '--waiting', 'o/r#7')
            write_state({'rows': [], 'queue': [], 'last_prune': None, 'waiting': [record]})
            other_worktree = run('continue', other, old, message, '--detach', '--waiting',
                                 'o/r#7')
            unresumable = run('continue', worktree, old, message, '--detach', '--waiting',
                              'o/r#7', extra={'FAKE_OPENCODE_EXPORT': None})
            expect('waiting continue --waiting refusals',
                   (no_record[0], other_worktree[0], unresumable[0],
                    'no waiting record for o/r#7 names session ' in no_record[2],
                    'does not belong' in other_worktree[2],
                    f'no session {old} in {worktree}' in unresumable[2],
                    load_state().get('rows')),
                   (1, 1, 2, True, True, True, []))

            release = os.path.join(tmp, 'release')
            running = run('continue', worktree, old, message, '--detach', '--waiting', 'o/r#7',
                          extra={'FAKE_OPENCODE_RUN': f'while [ ! -e {release} ]; do sleep '
                                 f'0.05; done', 'FAKE_OPENCODE_RUN_DONE': release})
            row = None
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                rows = [one for one in load_state().get('rows', [])
                        if one.get('session') == old]
                if rows:
                    row = rows[0]
                    break
                time.sleep(0.05)
            running_state = read_state(os.path.join(sessions, f'{old}.json')) or {}
            with open(release, 'w', encoding='utf-8'):
                pass
            if old:
                wait_ended(old)
            expect('waiting continue --waiting resumes the session in its slot',
                   (running[0], session_of(running[1]) == old,
                    (row or {}).get('lane'), running_state.get('owner'),
                    old_state.get('owner'), old_state.get('issue'), old_state.get('pull_request')),
                   (0, True, 'o/r#7', old_state.get('owner'), old_state.get('owner'), None,
                    'o/r#7'))

            slot = 'ses_' + 'q' * 26
            helper = 'ses_' + 'h' * 26
            os.makedirs(sessions, exist_ok=True)
            for name, state in ((slot, {'session': slot, 'issue': 'o/r#1', 'owner': 'o@x',
                                        'step': 'build'}),
                                (helper, {'session': helper, 'step': 'plan-review'})):
                with open(os.path.join(sessions, f'{name}.json'), 'w', encoding='utf-8') as f:
                    json.dump(state, f)
            write_state({
                'rows': [{'session': slot, 'owner': 'o', 'lane': 'o/r#1',
                          'started': '2026-12-31T11:30:00Z',
                          'heartbeat': '2026-12-31T11:30:00Z', 'pid': os.getpid()}],
                'helpers': [{'session': helper, 'slot': slot, 'owner': 'o', 'lane': 'o/r#1',
                             'started': '2026-12-31T11:31:00Z',
                             'heartbeat': '2026-12-31T11:31:00Z', 'pid': os.getpid()}],
                'queue': [], 'last_prune': None,
                'waiting': [{'issue': 'o/r#2', 'owner': 'o', 'session': slot,
                             'worktree': worktree, 'pull_request': None,
                             'wait': {'kind': 'architect', 'target': None, 'date': None},
                             'since': '2026-12-31T11:30:00Z'}]})
            code, out, _err = run('status')
            lines = out.split('\n')
            slot_lines = [line for line in lines if line.startswith(f'slot {slot} ')]
            waiting_lines = [line for line in lines if line.startswith('waiting ')]
            expect('waiting status prints one slot line and one waiting line',
                   (code, len(slot_lines),
                    slot_lines[0].startswith(
                        f'slot {slot} issue=o/r#1 owner=o@x step=plan-review helper={helper} '
                        f'since=2026-12-31T11:30:00Z held='),
                    waiting_lines),
                   (0, 1, True,
                    [f'waiting o/r#2 owner=o waits=architect since=2026-12-31T11:30:00Z '
                     f'session={slot}']))
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        os.environ['PATH'] = original_path

def selftest_helpers(expect):
    """Helpers in a slot (#890): the `--slot` refusals, a helper that takes no slot, the helper
    limit, a slot whose senior has ended, a paused fleet, one real run with the helper server and
    `script/review_wait`, no server or note for limit 0, a seat's lane, a foreground senior and a
    `continue`, and a server that cannot start. Stand-ins only; no model, no network."""
    script = os.path.abspath(__file__)
    q = shlex.quote
    names = ('XDG_CACHE_HOME', 'XDG_STATE_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'AGENT_WORKFLOW_LEDGER', 'OPENCODE_BIN', 'CLAUDE_BIN', 'HOME',
             'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'REPO_OWNER_CONFIG',
             'GIT_CEILING_DIRECTORIES', 'FAKE_OPENCODE_RUN', 'FAKE_OPENCODE_RUN_DONE',
             'FAKE_OPENCODE_SAY', 'FAKE_OPENCODE_PROMPT', 'FAKE_OPENCODE_EXPORT',
             'FAKE_OPENCODE_EXPORT_DIRECTORY', 'FAKE_CLAUDE_ARGS', 'FAKE_CLAUDE_RUN',
             'FAKE_CLAUDE_OUT', 'FAKE_CLAUDE_CODE')
    previous = {name: os.environ.get(name) for name in names}
    original_path = os.environ.get('PATH') or os.defpath
    procs, handles, watched = [], [], []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            for name in names:
                os.environ.pop(name, None)
            worktree = os.path.join(tmp, 'worktree')
            os.makedirs(worktree)
            os.environ['HOME'] = tmp
            os.environ['AGENT_WORKFLOW_LEDGER'] = os.path.join(tmp, 'agents.jsonl')
            os.environ['OPENCODE_BIN'] = STAND_IN
            os.environ['GIT_CEILING_DIRECTORIES'] = os.path.dirname(tmp)
            brief = os.path.join(tmp, 'brief.md')
            with open(brief, 'w', encoding='utf-8') as f:
                f.write('plan-review of o/r#9: specify it')
            review_brief = os.path.join(tmp, 'review.md')
            with open(review_brief, 'w', encoding='utf-8') as f:
                f.write('final o/r#1\n')

            policies = {}
            for key, slots, helpers in (('one', 1, 1), ('two', 4, 2), ('zero', 4, 0),
                                        ('four', 4, 1)):
                path = os.path.join(tmp, f'policy-{key}.toml')
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(f'[host]\nslots = {slots}\nper_owner = 4\ndisk_floor_gb = 0\n'
                            f'reserve_usd = 1.0\nhelpers_per_slot = {helpers}\n\n'
                            '[remediate]\nprune_command = ""\n')
                policies[key] = path

            fake_claude = os.path.join(tmp, 'fake_claude')
            with open(fake_claude, 'w', encoding='utf-8') as f:
                f.write('#!/bin/sh\n'
                        'if [ -n "$FAKE_CLAUDE_ARGS" ]; then printf \'%s\\n\' "$@" > '
                        '"$FAKE_CLAUDE_ARGS"; fi\n'
                        'if [ -n "$FAKE_CLAUDE_RUN" ]; then sh -c "$FAKE_CLAUDE_RUN"; fi\n'
                        'if [ -n "$FAKE_CLAUDE_OUT" ]; then printf \'%s\' "$FAKE_CLAUDE_OUT"; fi\n'
                        'exit "${FAKE_CLAUDE_CODE:-0}"\n')
            os.chmod(fake_claude, 0o755)
            os.environ['CLAUDE_BIN'] = fake_claude
            result = json.dumps({
                'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 1,
                'total_cost_usd': 0.01,
                'result': 'Review posted: https://github.com/o/r/pull/1#pullrequestreview-1',
                'usage': {'input_tokens': 1, 'output_tokens': 1,
                          'cache_read_input_tokens': 0, 'cache_creation_input_tokens': 0}})

            gh_plain_dir = os.path.join(tmp, 'gh-plain')
            os.mkdir(gh_plain_dir)
            gh_plain = os.path.join(gh_plain_dir, 'gh')
            with open(gh_plain, 'w', encoding='utf-8') as f:
                f.write('#!/usr/bin/env python3\n'
                        'import json, sys\n'
                        'args = sys.argv[1:]\n'
                        "if args[:2] == ['api', 'repos/o/r']:\n"
                        "    print(json.dumps({'private': False}))\n"
                        '    sys.exit(0)\n'
                        "if args[:2] == ['search', 'issues']:\n"
                        '    sys.exit(0)\n'
                        "sys.stderr.write('gh: no answer\\n')\n"
                        'sys.exit(1)\n')
            os.chmod(gh_plain, 0o755)
            answer_file = os.path.join(tmp, 'gh-answer.json')
            gh_read_dir = os.path.join(tmp, 'gh-read')
            os.mkdir(gh_read_dir)
            gh_read = os.path.join(gh_read_dir, 'gh')
            with open(gh_read, 'w', encoding='utf-8') as f:
                f.write('#!/usr/bin/env python3\n'
                        'import json, sys\n'
                        'args = sys.argv[1:]\n'
                        f'ANSWER = {answer_file!r}\n'
                        "if args[:2] == ['api', 'repos/o/r']:\n"
                        "    print(json.dumps({'private': False}))\n"
                        '    sys.exit(0)\n'
                        "if args[:2] == ['pr', 'view'] and '-R' in args \\\n"
                        "        and args[args.index('-R') + 1] == 'o/r' \\\n"
                        "        and 'state,headRefOid,body' in args:\n"
                        '    with open(ANSWER, encoding="utf-8") as f:\n'
                        '        sys.stdout.write(f.read())\n'
                        '    sys.exit(0)\n'
                        "if args[:2] == ['search', 'issues']:\n"
                        '    sys.exit(0)\n'
                        "sys.stderr.write('gh: no answer\\n')\n"
                        'sys.exit(1)\n')
            os.chmod(gh_read, 0o755)

            def read(path):
                try:
                    with open(path, encoding='utf-8') as f:
                        return f.read()
                except OSError:
                    return ''

            def until(test, seconds=15):
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    try:
                        if test():
                            return True
                    except Exception:
                        pass
                    time.sleep(0.05)
                return False

            def run(*args, timeout=120, **extra):
                env = dict(os.environ)
                for name, value in extra.items():
                    if value is None:
                        env.pop(name, None)
                    else:
                        env[name] = str(value)
                return subprocess.run([script, *args], env=env, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, timeout=timeout)

            def background(*args, **extra):
                env = dict(os.environ)
                for name, value in extra.items():
                    if value is None:
                        env.pop(name, None)
                    else:
                        env[name] = str(value)
                number = len(procs)
                out_path = os.path.join(tmp, f'bg-{number}.out')
                err_path = os.path.join(tmp, f'bg-{number}.err')
                out = open(out_path, 'wb')
                err = open(err_path, 'wb')
                handles.extend([out, err])
                proc = subprocess.Popen([script, *args], env=env, stdin=subprocess.DEVNULL,
                                        stdout=out, stderr=err)
                procs.append(proc)
                return proc, out_path, err_path

            def group(tag, policy, gh_dir):
                os.environ['XDG_CACHE_HOME'] = os.path.join(tmp, tag, 'cache')
                os.environ['XDG_STATE_HOME'] = os.path.join(tmp, tag, 'state')
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy
                os.environ['PATH'] = gh_dir + os.pathsep + original_path

            orchestrator = load_orchestrator()

            def watch(session):
                if session:
                    watched.append((os.environ.get('XDG_CACHE_HOME'), session))

            def state_path():
                return orchestrator.default_state_path()

            def snapshot():
                return orchestrator.snapshot(state_path())

            def helpers_now():
                return orchestrator.helpers(snapshot())

            # 7 to 11: a senior runs in the one slot of a limit of 1.
            group('a', policies['one'], gh_plain_dir)
            release = os.path.join(tmp, 'release-a')
            r = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                    '--detach', '--pull-request', 'o/r#1',
                    FAKE_OPENCODE_RUN=f'while [ ! -e {q(release)} ]; do sleep 0.05; done',
                    FAKE_OPENCODE_RUN_DONE=release, FAKE_OPENCODE_SAY='Outcome: done')
            senior = session_of_text(r.stdout)
            watch(senior)
            started = bool(senior) and until(
                lambda: any(row.get('session') == senior for row in snapshot()['rows']))
            senior_agent = agent_of_session(senior) if senior else None
            senior_owner = (read_state(session_path(senior, '.json')) or {}).get('owner') \
                if senior else None
            review_start = ['start', worktree, review_brief, '--agent', 'pull-request-reviewer',
                            '--parent', senior_agent, '--model', CLAUDE_OPUS, '--slot', senior,
                            '--line']
            inside = run(*review_start, OPENCODE_JUNIOR_LAUNCHED='1')
            detached = run('start', worktree, review_brief, '--agent', 'pull-request-reviewer',
                           '--parent', senior_agent, '--model', CLAUDE_OPUS, '--slot', senior,
                           '--detach')
            wrong_role = run('start', worktree, review_brief, '--agent', 'senior-engineer',
                             '--parent', senior_agent, '--model', FLASH, '--slot', senior)
            wrong_parent = run('start', worktree, review_brief, '--agent',
                               'pull-request-reviewer', '--parent', 'none', '--model',
                               CLAUDE_OPUS, '--slot', senior, '--line')
            wrong_command = run('status', '--slot', senior)
            expect('helper 7 --slot is refused inside a session, detached, for another role, '
                   'for another parent, and outside start',
                   (r.returncode, started, senior_agent is not None,
                    inside.returncode, inside.stderr.split('\n')[0],
                    detached.returncode, detached.stderr.split('\n')[0],
                    wrong_role.returncode, wrong_role.stderr.split('\n')[0],
                    wrong_parent.returncode, wrong_parent.stderr.split('\n')[0],
                    wrong_command.returncode, wrong_command.stderr.split('\n')[0]),
                   (0, True, True,
                    1, 'opencode_junior: --slot is for the helper server of a slot, outside '
                       'every session',
                    1, 'opencode_junior: --slot needs a foreground start of a '
                       'pull-request-reviewer',
                    1, 'opencode_junior: --slot needs a foreground start of a '
                       'pull-request-reviewer',
                    1, f'opencode_junior: --slot needs --parent {senior_agent}, the agent of '
                       'that slot',
                    1, 'opencode_junior: --slot needs a foreground start of a '
                       'pull-request-reviewer'))

            other_session = 'ses_' + 'b' * 26
            junior_slot_inside = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--detach', '--pull-request', 'o/r#1',
                OPENCODE_JUNIOR_LAUNCHED='1')
            junior_slot_no_detach = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--pull-request', 'o/r#1')
            junior_slot_no_parent = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--slot', senior,
                '--detach', '--pull-request', 'o/r#1')
            junior_slot_no_pr = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--detach')
            junior_slot_session = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--detach', '--pull-request', 'o/r#1', '--session',
                other_session)
            junior_slot_model = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--detach', '--pull-request', 'o/r#1', '--model', FLASH)
            continue_slot_no_detach = run(
                'continue', worktree, other_session, brief, '--slot', senior, '--pull-request',
                'o/r#1')
            continue_slot_no_pr = run(
                'continue', worktree, other_session, brief, '--slot', senior, '--detach')
            continue_slot_model = run(
                'continue', worktree, other_session, brief, '--slot', senior, '--detach',
                '--pull-request', 'o/r#1', '--model', FLASH)
            continue_pr_no_slot = run(
                'continue', worktree, other_session, brief, '--detach', '--pull-request',
                'o/r#1')
            junior_slot_refusal = ('opencode_junior: --slot for a junior needs --detach, '
                                   '--parent and --pull-request, and no --session or --model')
            continue_slot_refusal = ('opencode_junior: --slot for a junior fix needs --detach '
                                     'and --pull-request, and no --model')
            expect('helper 15 --slot for a junior is refused inside a session, without --detach, '
                   '--parent or --pull-request, with --session or --model, and on a continue '
                   'without --detach or --pull-request or with --model, and --pull-request on a '
                   'continue needs --slot',
                   (junior_slot_inside.returncode, junior_slot_inside.stderr.split('\n')[0],
                    junior_slot_no_detach.returncode,
                    junior_slot_no_detach.stderr.split('\n')[0],
                    junior_slot_no_parent.returncode,
                    junior_slot_no_parent.stderr.split('\n')[0],
                    junior_slot_no_pr.returncode, junior_slot_no_pr.stderr.split('\n')[0],
                    junior_slot_session.returncode,
                    junior_slot_session.stderr.split('\n')[0],
                    junior_slot_model.returncode, junior_slot_model.stderr.split('\n')[0],
                    continue_slot_no_detach.returncode,
                    continue_slot_no_detach.stderr.split('\n')[0],
                    continue_slot_no_pr.returncode, continue_slot_no_pr.stderr.split('\n')[0],
                    continue_slot_model.returncode,
                    continue_slot_model.stderr.split('\n')[0],
                    continue_pr_no_slot.returncode,
                    continue_pr_no_slot.stderr.split('\n')[0]),
                   (1, 'opencode_junior: --slot is for the helper server of a slot, outside '
                       'every session',
                    1, junior_slot_refusal, 1, junior_slot_refusal, 1, junior_slot_refusal,
                    1, junior_slot_refusal, 1, junior_slot_refusal,
                    1, continue_slot_refusal, 1, continue_slot_refusal,
                    1, continue_slot_refusal, 1,
                    'opencode_junior: --pull-request on a continue needs --slot'))

            release_one = os.path.join(tmp, 'release-one')
            claude_one = os.path.join(tmp, 'claude-one.pid')
            args_one = os.path.join(tmp, 'args-one')
            proc, _out, _err = background(
                *review_start,
                FAKE_CLAUDE_ARGS=args_one,
                FAKE_CLAUDE_OUT=result,
                FAKE_CLAUDE_RUN=f'echo $PPID > {q(claude_one)}; '
                                f'while [ ! -e {q(release_one)} ]; do sleep 0.05; done')
            held = until(lambda: any(row.get('slot') == senior for row in helpers_now()))
            rows = helpers_now()
            helper_session = rows[0]['session'] if rows else None
            status_line_run = run('status', '--line')
            full = run('status')
            lines = full.stdout.splitlines()
            helper_lines = [line for line in lines if line.startswith('helper ')]
            row_lines = [line for line in lines if line.startswith('row ')]
            helper_line = helper_lines[0] if len(helper_lines) == 1 else ''
            expect('helper 8 a helper takes no slot, and status shows it beside its senior',
                   (held, len(rows), rows[0].get('slot') if rows else None,
                    status_line_run.returncode,
                    status_line_run.stdout.splitlines()[:1],
                    lines[:1], len(row_lines),
                    helper_line.startswith(
                        f'helper {helper_session} slot={senior} owner={senior_owner} '),
                    ' agent=pull-request-reviewer ' in helper_line,
                    ' alive=yes ' in helper_line,
                    ' dir=' in helper_line and helper_line.index('dir=')
                    > helper_line.index('agent='),
                    [line for line in lines if line.startswith('continue ')]),
                   (True, 1, senior, 0,
                    [f'slots 1/1 \u00b7 launchable 0 \u00b7 queued 0'],
                    ['slots 1/1'], 1, True, True, True, True, []))

            second_args = os.path.join(tmp, 'args-two')
            second = run(*review_start, FAKE_CLAUDE_ARGS=second_args, FAKE_CLAUDE_OUT=result)
            expect('helper 9 a second helper at the limit is refused, and nothing is queued',
                   (second.returncode, second.stderr.split('\n')[0],
                    len(snapshot()['queue']), len(helpers_now()),
                    os.path.exists(second_args)),
                   (1, f'opencode_junior: helper not admitted (helpers full 1/1 for {senior}); '
                       'a helper is never queued', 0, 1, False))

            paused_args = os.path.join(tmp, 'args-paused')
            before_paused = len(helpers_now())
            orchestrator.set_gate(orchestrator.PAUSED)
            try:
                paused = run(*review_start, FAKE_CLAUDE_ARGS=paused_args, FAKE_CLAUDE_OUT=result)
                paused_state = snapshot()
            finally:
                orchestrator.set_gate(orchestrator.STARTED)
            paused_first = paused.stderr.split('\n')[0]
            expect('helper 11 a paused fleet refuses a helper',
                   (paused.returncode,
                    paused_first.startswith('opencode_junior: the fleet is paused since '),
                    'person runs script/orchestrator start' in paused_first,
                    len(orchestrator.helpers(paused_state)), before_paused,
                    len(paused_state['queue']), os.path.exists(paused_args)),
                   (2, True, True, before_paused, before_paused, 0, False))

            with open(release_one, 'w', encoding='utf-8'):
                pass
            code = proc.wait(timeout=30)
            until(lambda: not helpers_now())
            expect('helper 8 the helper ended and released its row',
                   (code, len(helpers_now()), len(snapshot()['rows'])), (0, 0, 1))

            release_j16 = os.path.join(tmp, 'release-j16')
            prompt_j16 = os.path.join(tmp, 'prompt-j16')
            start_j16 = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--detach', '--pull-request', 'o/r#1',
                FAKE_OPENCODE_RUN=(f'printf %s "$FAKE_OPENCODE_PROMPT" > {q(prompt_j16)}; '
                                   f'while [ ! -e {q(release_j16)} ]; do sleep 0.05; done'),
                FAKE_OPENCODE_RUN_DONE=release_j16, FAKE_OPENCODE_SAY='Outcome: done')
            junior16 = session_of_text(start_j16.stdout)
            watch(junior16)
            held_j16 = bool(junior16) and until(
                lambda: any(row.get('session') == junior16 and row.get('slot') == senior
                            for row in helpers_now()))
            until(lambda: os.path.exists(prompt_j16))
            prompt16 = read(prompt_j16)
            state16 = read_state(session_path(junior16, '.json')) if junior16 else {}
            agent16 = agent_of_session(junior16) if junior16 else None
            status16 = run('status')
            helper16_lines = [line for line in status16.stdout.splitlines()
                              if line.startswith('helper ')]
            second_j16 = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior_agent,
                '--slot', senior, '--detach', '--pull-request', 'o/r#1')
            with open(release_j16, 'w', encoding='utf-8'):
                pass
            if junior16:
                run('wait', junior16, '--timeout', '30')
            until(lambda: not helpers_now())
            expect('helper 16 a junior helper starts in its senior\'s slot, under the senior\'s '
                   'owner, and a second helper is refused',
                   (start_j16.returncode,
                    bool(junior16) and start_j16.stdout.startswith(f'session {junior16}\n'),
                    held_j16, len(helper16_lines),
                    bool(helper16_lines) and helper16_lines[0].startswith(
                        f'helper {junior16} slot={senior} '),
                    bool(helper16_lines) and ' agent=junior-engineer ' in helper16_lines[0],
                    (state16 or {}).get('owner'), (state16 or {}).get('helper_of'),
                    bool(agent16) and HELPER_OWNER_NOTE.format(
                        host=local_host(), agent=agent16, owner=senior_owner) in prompt16,
                    f"The lane's owner is {senior_owner}" in prompt16,
                    all(row.get('session') != junior16 for row in snapshot()['rows']),
                    second_j16.returncode, second_j16.stderr.split('\n')[0],
                    len(snapshot()['queue'])),
                   (0, True, True, 1, True, True, senior_owner, senior, True, True, True,
                    1, f'opencode_junior: helper not admitted (helpers full 1/1 for {senior}); '
                       'a helper is never queued', 0))

            fast_launcher = os.path.join(tmp, 'fast-launcher.py')
            with open(fast_launcher, 'w', encoding='utf-8') as f:
                f.write('import importlib.machinery, importlib.util, sys\n'
                        'sys.dont_write_bytecode = True\n'
                        f'path = {script!r}\n'
                        "loader = importlib.machinery.SourceFileLoader('opencode_junior', path)\n"
                        "spec = importlib.util.spec_from_loader('opencode_junior', loader)\n"
                        'module = importlib.util.module_from_spec(spec)\n'
                        'loader.exec_module(module)\n'
                        'module.FIRST_EVENT_SECONDS = 0\n'
                        'module.WATCH_SECONDS = 0.1\n'
                        'module.WAIT_SLICE = 0.1\n'
                        "sys.exit(module.main(['opencode_junior', *sys.argv[1:]]))\n")
            j18_env = dict(os.environ, FAKE_OPENCODE_SILENT='1',
                           FAKE_OPENCODE_PID_FILE=os.path.join(tmp, 'pid-j18'))
            j18 = subprocess.run(
                [sys.executable, fast_launcher, 'start', worktree, brief, '--agent',
                 'junior-engineer', '--parent', senior_agent, '--slot', senior, '--detach',
                 '--pull-request', 'o/r#1'],
                env=j18_env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=120)
            junior18 = session_of_text(j18.stdout)
            watch(junior18)
            done_j18 = bool(junior18) and until(
                lambda: isinstance(read_state(session_path(junior18, '.json')), dict)
                and read_state(session_path(junior18, '.json')).get('status') == 'ended', 20)
            state18 = read_state(session_path(junior18, '.json')) if junior18 else {}
            hand_offs18 = hand_offs()
            until(lambda: not helpers_now(), 10)
            expect('helper 18 a helper junior that ends with no event leaves no hand-off',
                   (j18.returncode, done_j18, (state18 or {}).get('exit'), hand_offs18,
                    bool(junior18) and os.path.exists(session_path(junior18, '.json'))),
                   (0, True, 'stopped: no event', [], True))

            with open(release, 'w', encoding='utf-8'):
                pass
            ended = run('wait', senior, '--timeout', '30')
            until(lambda: not launcher_running(senior)
                  and not os.path.exists(session_path(senior, '.helper')))
            no_slot = run(*review_start, FAKE_CLAUDE_OUT=result)
            expect('helper 10 a slot whose senior has ended holds no slot',
                   (ended.returncode, no_slot.returncode, no_slot.stderr.split('\n')[0],
                    len(helpers_now()), len(snapshot()['queue'])),
                   (0, 1, f'opencode_junior: helper not admitted ({senior} holds no slot); '
                          'a helper is never queued', 0, 0))

            # 12: one real run of the helper server and script/review_wait.
            group('b', policies['two'], gh_read_dir)
            writer = os.path.join(tmp, 'write-answer.py')
            with open(writer, 'w', encoding='utf-8') as f:
                f.write('import json, sys\n'
                        'state = json.load(open(sys.argv[1], encoding="utf-8"))\n'
                        'owner = state["owner"]\n'
                        'body = (f"**Lane:** `lane/x` \\u00b7 **Fleet:** `h` \\u00b7 '
                        '**Owner:** `{owner}` since 2026-12-29T00:00Z\\n")\n'
                        'json.dump({"state": "OPEN", "headRefOid": "a" * 40, "body": body}, '
                        'open(sys.argv[2], "w", encoding="utf-8"))\n')
            helper_path = os.path.join(os.path.dirname(script), 'helper')
            session_file = os.path.join('$XDG_CACHE_HOME', 'agent_workflow', 'opencode',
                                        'sessions', '$FAKE_OPENCODE_SESSION.json')
            socket_shell = os.path.join('$XDG_CACHE_HOME', 'agent_workflow', 'opencode',
                                        'sessions', '$FAKE_OPENCODE_SESSION.helper')

            def senior_script(pull_request, out, err, code_path, fake_pid):
                return (f'python3 {q(writer)} "{session_file}" {q(answer_file)}; '
                        f'echo $PPID > {q(fake_pid)}; '
                        f'for i in $(seq 200); do [ -e "{socket_shell}" ] && break; '
                        'sleep 0.05; done; '
                        f'{q(helper_path)} review plan {pull_request} {q(worktree)} > {q(out)} '
                        f'2> {q(err)}; echo $? > {q(code_path)}')

            release_claude = os.path.join(tmp, 'release-b')
            claude_b = os.path.join(tmp, 'claude-b.pid')
            args_b = os.path.join(tmp, 'args-b')
            fake_b = os.path.join(tmp, 'fake-b.pid')
            out_b = os.path.join(tmp, 'helper-b.out')
            err_b = os.path.join(tmp, 'helper-b.err')
            code_b = os.path.join(tmp, 'helper-b.code')
            done_b = os.path.join(tmp, 'done-b')
            start_b = run(
                'start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#1',
                FAKE_OPENCODE_RUN=(senior_script('o/r#1', out_b, err_b, code_b, fake_b)
                                   + '; touch ' + q(done_b)),
                FAKE_OPENCODE_RUN_DONE=done_b, FAKE_OPENCODE_SAY='Outcome: done',
                FAKE_CLAUDE_ARGS=args_b, FAKE_CLAUDE_OUT=result,
                FAKE_CLAUDE_RUN=f'echo $PPID > {q(claude_b)}; '
                                f'while [ ! -e {q(release_claude)} ]; do sleep 0.05; done')
            senior_b = session_of_text(start_b.stdout)
            watch(senior_b)
            running_review = until(lambda: (lambda reviews: len(reviews) == 1
                                            and reviews[0].get('pull_request') == 'o/r#1')(
                orchestrator.reviews(snapshot())))
            during_reviews = orchestrator.reviews(snapshot())
            with open(release_claude, 'w', encoding='utf-8'):
                pass
            finished_b = run('wait', senior_b, '--timeout', '60')
            until(lambda: not helpers_now())
            record_dir_b = session_path(senior_b, '.helpers') if senior_b else ''
            records_b = []
            try:
                records_b = [json.loads(read(os.path.join(record_dir_b, name)))
                             for name in sorted(os.listdir(record_dir_b))
                             if name.endswith('.json')]
            except OSError:
                records_b = []
            record_b = records_b[0] if records_b else {}
            after_b = orchestrator.reviews(snapshot())
            returned = [((e.get('accepted'), e.get('pid'), e.get('held'), e.get('tried')))
                        for e in after_b]
            expect('helper 12 one real run: the review runs in its slot, is returned to wait after '
                   'the failed read, and the call reports the read failure',
                   (start_b.returncode, running_review,
                    [(e.get('pull_request'), e.get('model')) for e in during_reviews],
                    finished_b.returncode,
                    read(code_b).strip(), helpers_now(), returned,
                    record_b.get('exit'), record_b.get('delivered'),
                    'claude-code/claude-opus-5.6' in read(err_b),
                    'review_wait: gh could not read o/r#1' in read(err_b),
                    'claude-opus-5-6' in read(args_b),
                    'pull-request-reviewer' in read(args_b)),
                   (0, True, [('o/r#1', CLAUDE_OPUS)], 0,
                    '1', [], [(True, None, None, [CLAUDE_OPUS])], 1, True,
                    True, True, True, True))
            expect('helper 12 the record holds the read failure',
                   ('review_wait: gh could not read o/r#1' in read(os.path.join(record_dir_b,
                                                                               '1.err'))
                    if senior_b else False),
                   True)

            # A second senior is ended with SIGTERM to its launcher during its call.
            release_c = os.path.join(tmp, 'release-c')
            claude_c = os.path.join(tmp, 'claude-c.pid')
            args_c = os.path.join(tmp, 'args-c')
            fake_c = os.path.join(tmp, 'fake-c.pid')
            out_c = os.path.join(tmp, 'helper-c.out')
            err_c = os.path.join(tmp, 'helper-c.err')
            code_c = os.path.join(tmp, 'helper-c.code')
            done_c = os.path.join(tmp, 'done-c')
            start_c = run(
                'start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#2',
                FAKE_OPENCODE_RUN=(senior_script('o/r#2', out_c, err_c, code_c, fake_c)
                                   + '; touch ' + q(done_c)),
                FAKE_OPENCODE_RUN_DONE=done_c, FAKE_OPENCODE_SAY='Outcome: done',
                FAKE_CLAUDE_ARGS=args_c, FAKE_CLAUDE_OUT=result,
                FAKE_CLAUDE_RUN=f'echo $PPID > {q(claude_c)}; '
                                f'while [ ! -e {q(release_c)} ]; do sleep 0.05; done')
            senior_c = session_of_text(start_c.stdout)
            watch(senior_c)
            open_c = until(lambda: any(entry.get('pull_request') == 'o/r#2'
                                       for entry in orchestrator.reviews(snapshot())))
            until(lambda: read(claude_c).strip())
            state_c = read_state(session_path(senior_c, '.json')) if senior_c else None
            claude_pid = int(read(claude_c).strip() or '0')
            launcher_c = state_c.get('launcher_pid') if isinstance(state_c, dict) else None
            if isinstance(launcher_c, int):
                os.kill(launcher_c, signal.SIGTERM)
            was_killed = until(lambda: not launcher_running(senior_c))
            reviewer_alone = alive(claude_pid) and claude_pid > 1
            with open(release_c, 'w', encoding='utf-8'):
                pass
            record_c = os.path.join(session_path(senior_c, '.helpers'), '1.json') \
                if senior_c else ''
            record_done = until(lambda: isinstance(
                (json.loads(read(record_c)) if read(record_c) else None), dict)
                and 'exit' in json.loads(read(record_c)), 20)
            until(lambda: not helpers_now())
            socket_gone = until(lambda: not os.path.exists(
                session_path(senior_c, '.helper')), 15)
            all_gone = until(lambda: not alive(claude_pid) and not alive(int(
                read(fake_c).strip() or '0'))
                and not any(senior_c in words and 'serve' in words
                            for _pid, (_ppid, words) in process_arguments().items()), 15)
            final_c = json.loads(read(record_c)) if read(record_c) else {}
            expect('helper 12 a second senior ended with SIGTERM leaves the reviewer to end '
                   'by itself, with the result in its record',
                   (start_c.returncode, open_c, was_killed, reviewer_alone,
                    record_done, final_c.get('exit'),
                    'review_wait: gh could not read o/r#2'
                    in read(os.path.join(session_path(senior_c, '.helpers'), '1.err'))
                    if senior_c else False,
                    helpers_now(), socket_gone, all_gone),
                   (0, True, True, True, True, 1, True, [], True, True))

            # 13 and 14: no server and no note where none belongs, and a server that cannot start.
            group('c', policies['zero'], gh_plain_dir)
            release_zero = os.path.join(tmp, 'release-zero')
            prompt_zero = os.path.join(tmp, 'prompt-zero')
            count_zero = os.path.join(tmp, 'count-zero')
            ready_zero = os.path.join(tmp, 'ready-zero')
            helper_glob = ('ls "$XDG_CACHE_HOME/agent_workflow/opencode/sessions"/*.helper '
                           '2>/dev/null | wc -l')
            zero_script = (f'printf %s "$FAKE_OPENCODE_PROMPT" > {q(prompt_zero)}; '
                           f'{helper_glob} > {q(count_zero)}; touch {q(ready_zero)}; '
                           f'while [ ! -e {q(release_zero)} ]; do sleep 0.05; done')
            zero = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                       '--detach', '--pull-request', 'o/r#1',
                       FAKE_OPENCODE_RUN=zero_script, FAKE_OPENCODE_RUN_DONE=release_zero,
                       FAKE_OPENCODE_SAY='Outcome: done')
            zero_session = session_of_text(zero.stdout)
            watch(zero_session)
            zero_ready = until(lambda: os.path.exists(ready_zero))
            zero_state = read_state(session_path(zero_session, '.json')) if zero_session else {}
            zero_agent = (zero_state.get('owner') or '').rsplit('/', 1)[-1]
            zero_model = ROUTES['senior-engineer']
            expected = '\n'.join([
                load_agent_id().brief_line(zero_agent, None),
                *launcher_notes('senior-engineer', local_host(), zero_agent,
                                trailer(zero_model), zero_model, helper=False)]) \
                + '\n\n' + read(brief)
            zero_socket = session_path(zero_session, '.helper') if zero_session else ''
            zero_notes = (read(prompt_zero) == expected,
                          HELPER_NOTE.format(helper=HELPER_PATH) not in read(prompt_zero),
                          read(count_zero).strip(), not os.path.exists(zero_socket))
            with open(release_zero, 'w', encoding='utf-8'):
                pass
            zero_wait = run('wait', zero_session, '--timeout', '30') if zero_session else None
            expect('helper 13 at limit 0 the detached senior gets no server and no note, and the '
                   'notes equal today\'s',
                   (zero.returncode, zero_ready, zero_notes,
                    zero_wait.returncode if zero_wait else 1,
                    not os.path.exists(zero_socket),
                    'helpers' in (orchestrator.load_state(state_path()) or {})),
                   (0, True, (True, True, '0', True), 0, True, False))

            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policies['four']
            direct = launcher_notes('senior-engineer', local_host(), 'a', trailer(FLASH), FLASH,
                                    helper=False)
            with_helper = launcher_notes('senior-engineer', local_host(), 'a', trailer(FLASH),
                                         FLASH, helper=True)
            expect('helper 13 a seat\'s lane, a foreground senior and a continue have no server '
                   'or note',
                   (serves_helpers(orchestrator, 'senior-engineer', True, 'ses_seat'),
                    serves_helpers(orchestrator, 'senior-engineer', False, None),
                    serves_helpers(orchestrator, 'junior-engineer', True, None),
                    serves_helpers(orchestrator, 'senior-engineer', True, None),
                    HELPER_NOTE.format(helper=HELPER_PATH) in '\n'.join(direct),
                    with_helper[-1] == SCRATCH_NOTE
                    and with_helper[-2] == HELPER_NOTE.format(helper=HELPER_PATH)),
                   (False, False, False, True, False, True))
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policies['zero']
            expect('helper 13 limit 0 serves no helpers',
                   serves_helpers(orchestrator, 'senior-engineer', True, None), False)

            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policies['four']
            prompt_fg = os.path.join(tmp, 'prompt-fg')
            count_fg = os.path.join(tmp, 'count-fg')
            done_fg = os.path.join(tmp, 'done-fg')
            fg = run('start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                     '--pull-request', 'o/r#1',
                     FAKE_OPENCODE_RUN=(f'printf %s "$FAKE_OPENCODE_PROMPT" > {q(prompt_fg)}; '
                                        f'{helper_glob} > {q(count_fg)}; touch {q(done_fg)}'),
                     FAKE_OPENCODE_RUN_DONE=done_fg, FAKE_OPENCODE_SAY='Outcome: done')
            expect('helper 13 a foreground senior has no server and no note',
                   (fg.returncode, read(count_fg).strip(),
                    HELPER_NOTE.format(helper=HELPER_PATH) in read(prompt_fg)),
                   (0, '0', False))

            cont_done = os.path.join(tmp, 'done-cont')
            cont_prompt = os.path.join(tmp, 'prompt-cont')
            cont_count = os.path.join(tmp, 'count-cont')
            cont_message = os.path.join(tmp, 'message-cont')
            with open(cont_message, 'w', encoding='utf-8') as f:
                f.write('carry on')
            first_cont = run('start', worktree, brief, '--agent', 'senior-engineer',
                             '--parent', 'none', '--detach', '--pull-request', 'o/r#1',
                             FAKE_OPENCODE_EXPORT='1',
                             FAKE_OPENCODE_EXPORT_DIRECTORY=worktree,
                             FAKE_OPENCODE_SAY='Outcome: done')
            cont_session = session_of_text(first_cont.stdout)
            watch(cont_session)
            if cont_session:
                run('wait', cont_session, '--timeout', '30')
                until(lambda: not launcher_running(cont_session))
                until(lambda: not os.path.exists(session_path(cont_session, '.helper')))
            cont = run('continue', worktree, cont_session, cont_message, '--detach',
                       FAKE_OPENCODE_EXPORT='1', FAKE_OPENCODE_EXPORT_DIRECTORY=worktree,
                       FAKE_OPENCODE_RUN=(f'printf %s "$FAKE_OPENCODE_PROMPT" > {q(cont_prompt)}; '
                                          f'{helper_glob} > {q(cont_count)}; touch {q(cont_done)}'),
                       FAKE_OPENCODE_RUN_DONE=cont_done, FAKE_OPENCODE_SAY='Outcome: done')
            if cont_session:
                run('wait', cont_session, '--timeout', '30')
            expect('helper 13 a continue has no server and no note',
                   (first_cont.returncode, cont.returncode, read(cont_count).strip(),
                    HELPER_NOTE.format(helper=HELPER_PATH) in read(cont_prompt)),
                   (0, 0, '0', False))

            wrapper = os.path.join(tmp, 'patched-launcher.py')
            with open(wrapper, 'w', encoding='utf-8') as f:
                f.write('import importlib.machinery, importlib.util, sys\n'
                        'sys.dont_write_bytecode = True\n'
                        f'path = {script!r}\n'
                        "loader = importlib.machinery.SourceFileLoader('opencode_junior', path)\n"
                        "spec = importlib.util.spec_from_loader('opencode_junior', loader)\n"
                        'module = importlib.util.module_from_spec(spec)\n'
                        'loader.exec_module(module)\n'
                        "module.HELPER_PATH = '/nonexistent/helper-for-test'\n"
                        "sys.exit(module.main(['opencode_junior', *sys.argv[1:]]))\n")
            release_14 = os.path.join(tmp, 'release-14')
            fourteen = subprocess.run(
                [sys.executable, wrapper, 'start', worktree, brief, '--agent', 'senior-engineer',
                 '--parent', 'none', '--detach', '--pull-request', 'o/r#1'],
                env=dict(os.environ,
                         FAKE_OPENCODE_RUN=f'while [ ! -e {q(release_14)}; do sleep 0.05; done',
                         FAKE_OPENCODE_RUN_DONE=release_14, FAKE_OPENCODE_SAY='Outcome: done'),
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
            fourteen_session = session_of_text(fourteen.stdout)
            watch(fourteen_session)
            launcher_text = ''
            if fourteen_session:
                until(lambda: 'helper server did not start'
                      in read(session_path(fourteen_session, '.launcher')))
                launcher_text = read(session_path(fourteen_session, '.launcher'))
            running_14 = (isinstance(read_state(session_path(fourteen_session, '.json')), dict)
                          and launcher_running(fourteen_session)) if fourteen_session else False
            with open(release_14, 'w', encoding='utf-8'):
                pass
            fourteen_wait = run('wait', fourteen_session, '--timeout', '30') \
                if fourteen_session else None
            fourteen_end = read_state(session_path(fourteen_session, '.json')) \
                if fourteen_session else {}
            expect('helper 14 a server that cannot start leaves the senior running, with the '
                   'reason in its launcher log',
                   (fourteen.returncode, running_14,
                    'opencode_junior: helper server did not start' in launcher_text,
                    'helper-for-test' in launcher_text,
                    fourteen_wait.returncode if fourteen_wait else 1,
                    (fourteen_end or {}).get('status'), (fourteen_end or {}).get('exit')),
                   (0, True, True, True, 0, 'ended', 0))

            missing_policy = os.path.join(tmp, 'absent-policy.toml')
            saved_policy = os.environ['AGENT_WORKFLOW_ORCHESTRATOR']
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = missing_policy
            limit_failure = None
            try:
                helper_limit(orchestrator)
            except Failure as err:
                limit_failure = str(err)
            finally:
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = saved_policy
            expect('helper 13 helper_limit reports a policy error', limit_failure,
                   f'{missing_policy}: no such policy file')

            real_run = subprocess.run

            def broken_run(*_args, **_kwargs):
                raise OSError('no helper')

            subprocess.run = broken_run
            server_error = io.StringIO()
            try:
                with contextlib.redirect_stderr(server_error):
                    start_helper_server({'session': 'ses_' + '0' * 26})
            finally:
                subprocess.run = real_run
            patched_module = load_orchestrator()
            real_live = patched_module.live_rows

            def broken_live(_state):
                raise patched_module.Error('live rows broken')

            patched_module.live_rows = broken_live
            real_load = globals()['load_orchestrator']
            globals()['load_orchestrator'] = lambda *args, **kwargs: patched_module
            status_failure = None
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    try:
                        run_status(None)
                    except Failure as err:
                        status_failure = str(err)
                ids = load_agent_id()
                ledger = ids.default_ledger()
                stop_parent = ids.mint(ledger, None, 'opencode')
                stop_session = 'ses_' + 'f' * 26
                ids.mint(ledger, stop_parent, 'opencode', handle=stop_session, model=FLASH,
                         agent_type=AGENT)
                real_running = globals()['launcher_running']
                globals()['launcher_running'] = lambda _session: True
                stop_failure = None
                try:
                    try:
                        run_stop(types.SimpleNamespace(session=stop_session,
                                                       parent=stop_parent))
                    except Failure as err:
                        stop_failure = str(err)
                finally:
                    globals()['launcher_running'] = real_running
            finally:
                globals()['load_orchestrator'] = real_load
                patched_module.live_rows = real_live
            expect('helper 14 the server, status and stop report their errors',
                   (server_error.getvalue(), status_failure, stop_failure),
                   ('opencode_junior: helper server did not start: no helper\n',
                    'live rows broken', 'live rows broken'))

            # 17: a helper junior writes in its senior's worktree, a second junior there is
            # refused, and a continue --slot is admitted and checks the reserve.
            group('d', policies['two'], gh_plain_dir)
            other_tree = os.path.join(tmp, 'other-worktree')
            os.makedirs(other_tree, exist_ok=True)
            release_s17 = os.path.join(tmp, 'release-s17')
            start_s17 = run(
                'start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#1',
                FAKE_OPENCODE_RUN=f'while [ ! -e {q(release_s17)} ]; do sleep 0.05; done',
                FAKE_OPENCODE_RUN_DONE=release_s17, FAKE_OPENCODE_SAY='Outcome: done')
            senior17 = session_of_text(start_s17.stdout)
            watch(senior17)
            until(lambda: any(row.get('session') == senior17 for row in snapshot()['rows']))
            senior17_agent = agent_of_session(senior17) if senior17 else None
            senior17_owner = (read_state(session_path(senior17, '.json')) or {}).get('owner') \
                if senior17 else None
            release_o17 = os.path.join(tmp, 'release-o17')
            start_o17 = run(
                'start', other_tree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#2',
                FAKE_OPENCODE_RUN=f'while [ ! -e {q(release_o17)} ]; do sleep 0.05; done',
                FAKE_OPENCODE_RUN_DONE=release_o17, FAKE_OPENCODE_SAY='Outcome: done')
            other17 = session_of_text(start_o17.stdout)
            watch(other17)
            until(lambda: any(row.get('session') == other17 for row in snapshot()['rows']))
            other17_agent = agent_of_session(other17) if other17 else None
            release_j17 = os.path.join(tmp, 'release-j17')
            start_j17 = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent',
                senior17_agent, '--slot', senior17, '--detach', '--pull-request', 'o/r#1',
                FAKE_OPENCODE_RUN=f'while [ ! -e {q(release_j17)} ]; do sleep 0.05; done',
                FAKE_OPENCODE_RUN_DONE=release_j17, FAKE_OPENCODE_SAY='Outcome: done')
            junior17 = session_of_text(start_j17.stdout)
            watch(junior17)
            held_j17 = bool(junior17) and until(
                lambda: any(row.get('session') == junior17 and row.get('slot') == senior17
                            for row in helpers_now()))
            plain17 = run('start', worktree, brief, '--agent', 'junior-engineer', '--parent',
                          'none', '--detach', '--pull-request', 'o/r#1')
            other_helper17 = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent',
                other17_agent, '--slot', other17, '--detach', '--pull-request', 'o/r#1')
            with open(release_j17, 'w', encoding='utf-8'):
                pass
            if junior17:
                run('wait', junior17, '--timeout', '30')
            until(lambda: not launcher_running(junior17) and not helpers_now(), 15)
            cont17_release = os.path.join(tmp, 'release-cont17')
            cont17 = run(
                'continue', worktree, junior17, brief, '--detach', '--slot', senior17,
                '--pull-request', 'o/r#1', FAKE_OPENCODE_EXPORT='1',
                FAKE_OPENCODE_EXPORT_DIRECTORY=worktree,
                FAKE_OPENCODE_RUN=(f'while [ ! -e {q(cont17_release)} ]; do sleep 0.05; done'),
                FAKE_OPENCODE_RUN_DONE=cont17_release, FAKE_OPENCODE_SAY='Outcome: done')
            held_cont17 = bool(junior17) and until(
                lambda: any(row.get('session') == junior17 and row.get('slot') == senior17
                            for row in helpers_now()))
            state_cont17 = read_state(session_path(junior17, '.json')) if junior17 else {}
            with open(cont17_release, 'w', encoding='utf-8'):
                pass
            if junior17:
                run('wait', junior17, '--timeout', '30')
            until(lambda: not launcher_running(junior17) and not helpers_now(), 15)
            credit_wrapper = os.path.join(tmp, 'credit-wrapper.py')
            with open(credit_wrapper, 'w', encoding='utf-8') as f:
                f.write('import importlib.machinery, importlib.util, sys\n'
                        'sys.dont_write_bytecode = True\n'
                        f'path = {script!r}\n'
                        "loader = importlib.machinery.SourceFileLoader('opencode_junior', path)\n"
                        "spec = importlib.util.spec_from_loader('opencode_junior', loader)\n"
                        'module = importlib.util.module_from_spec(spec)\n'
                        'loader.exec_module(module)\n'
                        'orchestrator = module.load_orchestrator()\n'
                        'orchestrator.credit_state = lambda *a, **k: (0.5, 0.0)\n'
                        'module.load_orchestrator = lambda *a, **k: orchestrator\n'
                        "sys.exit(module.main(['opencode_junior', *sys.argv[1:]]))\n")
            credit17 = subprocess.run(
                [sys.executable, credit_wrapper, 'continue', worktree, junior17, brief,
                 '--detach', '--slot', senior17, '--pull-request', 'o/r#1'],
                env=dict(os.environ, FAKE_OPENCODE_EXPORT='1',
                         FAKE_OPENCODE_EXPORT_DIRECTORY=worktree),
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
            credit_rows = [row.get('session') for row in (*snapshot()['rows'], *helpers_now())]
            release_j17b = os.path.join(tmp, 'release-j17b')
            start_j17b = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent',
                senior17_agent, '--slot', senior17, '--detach', '--pull-request', 'o/r#1',
                FAKE_OPENCODE_RUN=f'while [ ! -e {q(release_j17b)} ]; do sleep 0.05; done',
                FAKE_OPENCODE_RUN_DONE=release_j17b, FAKE_OPENCODE_SAY='Outcome: done')
            junior17b = session_of_text(start_j17b.stdout)
            watch(junior17b)
            held_j17b = bool(junior17b) and until(
                lambda: any(row.get('session') == junior17b and row.get('slot') == senior17
                            for row in helpers_now()))
            with open(release_s17, 'w', encoding='utf-8'):
                pass
            run('wait', senior17, '--timeout', '30')
            senior_gone17 = until(
                lambda: not launcher_running(senior17)
                and not any(row.get('session') == senior17 for row in snapshot()['rows']), 15)
            plain17b = run('start', worktree, brief, '--agent', 'junior-engineer', '--parent',
                           'none', '--detach', '--pull-request', 'o/r#1')
            with open(release_j17b, 'w', encoding='utf-8'):
                pass
            if junior17b:
                run('wait', junior17b, '--timeout', '30')
            until(lambda: not launcher_running(junior17b) and not helpers_now(), 15)
            with open(release_o17, 'w', encoding='utf-8'):
                pass
            if other17:
                run('wait', other17, '--timeout', '30')
            expect('helper 17 a helper junior writes in its senior\'s worktree, a second junior '
                   'there is refused, and a continue --slot is admitted and checks the reserve',
                   (start_j17.returncode, held_j17, plain17.returncode,
                    plain17.stderr.split('\n')[0], other_helper17.returncode,
                    other_helper17.stderr.split('\n')[0],
                    cont17.returncode, held_cont17,
                    (state_cont17 or {}).get('owner'),
                    (state_cont17 or {}).get('helper_of'),
                    all(row.get('session') != junior17 for row in snapshot()['rows']),
                    credit17.returncode, credit17.stderr.split('\n')[0],
                    junior17 in credit_rows, not launcher_running(junior17),
                    held_j17b, senior_gone17, plain17b.returncode,
                    plain17b.stderr.split('\n')[0]),
                   (0, True, 2,
                    f'opencode_junior: the senior-engineer {senior17} still runs in {worktree}; '
                    'nothing started', 2,
                    f'opencode_junior: the senior-engineer {senior17} still runs in {worktree}; '
                    'nothing started',
                    0, True, senior17_owner, senior17, True,
                    1, 'opencode_junior: remaining credit 0.50 USD is under reserve 1.00 USD',
                    False, True, True, True, 2,
                    f'opencode_junior: the junior-engineer {junior17b} still runs in '
                    f'{worktree}; nothing started'))

            # 19: a Claude senior's helper junior is told the senior's owner string.
            group('e', policies['one'], gh_plain_dir)
            notes19 = launcher_notes(AGENT, local_host(), 'a', trailer(FLASH),
                                     owner=f'claude-code@{local_host()}/{"0" * 36}')
            slot19 = 'ses_' + 'c' * 26
            ledger19 = ids.default_ledger()
            root19 = ids.mint(ledger19, None, 'claude-code')
            senior19 = ids.mint(ledger19, root19, 'claude-code',
                                handle='session-' + claude_session_id(slot19),
                                model=CLAUDE_SONNET, agent_type='senior-engineer')
            claude_owner19 = owner_of(ids, senior19)
            state19_path = orchestrator.default_state_path()
            orchestrator.save_state(state19_path, {
                'rows': [{'session': slot19, 'owner': claude_owner19, 'lane': 'l',
                          'pid': os.getpid(), 'started': utc_now(), 'heartbeat': utc_now(),
                          'dir': worktree, 'writes': True}],
                'queue': [], 'last_prune': None})
            start_j19 = run(
                'start', worktree, brief, '--agent', 'junior-engineer', '--parent', senior19,
                '--slot', slot19, '--detach', '--pull-request', 'o/r#1',
                FAKE_OPENCODE_SAY='Outcome: done')
            junior19 = session_of_text(start_j19.stdout)
            watch(junior19)
            if junior19:
                run('wait', junior19, '--timeout', '30')
            state19 = read_state(session_path(junior19, '.json')) if junior19 else {}
            until(lambda: not launcher_running(junior19), 10)
            expect('helper 19 a Claude senior\'s helper junior is told the senior\'s owner '
                   'string',
                   (f"The lane's owner is claude-code@{local_host()}/{'0' * 36}"
                    in '\n'.join(notes19),
                    start_j19.returncode, (state19 or {}).get('owner'), claude_owner19),
                   (True, 0, claude_owner19, claude_owner19))

            # 20: a continue --slot for a junior refuses what it cannot admit.
            group('f', policies['two'], gh_plain_dir)
            ids20 = load_agent_id()
            ledger20 = ids20.default_ledger()
            senior20 = 'ses_a0b1c2d3e4f5a6b7c8d9e0f1a2'
            senior20_agent = ids20.mint(ledger20, None, 'opencode', handle=senior20,
                                        model=FLASH, agent_type='senior-engineer')
            senior20_owner = owner_of(ids20, senior20_agent)
            junior20 = 'ses_a0b1c2d3e4f5a6b7c8d9e0f1a3'
            ids20.mint(ledger20, senior20_agent, 'opencode', handle=junior20,
                       model=FLASH, agent_type=AGENT)
            not_junior20 = 'ses_a0b1c2d3e4f5a6b7c8d9e0f1a4'
            ids20.mint(ledger20, None, 'opencode', handle=not_junior20, model=FLASH,
                       agent_type='senior-engineer')
            other20_agent = ids20.mint(ledger20, None, 'opencode', model=FLASH,
                                       agent_type='senior-engineer')
            wrong_parent20 = 'ses_a0b1c2d3e4f5a6b7c8d9e0f1a5'
            ids20.mint(ledger20, other20_agent, 'opencode', handle=wrong_parent20,
                       model=FLASH, agent_type=AGENT)
            message20 = os.path.join(tmp, 'message-20')
            with open(message20, 'w', encoding='utf-8') as f:
                f.write('carry on')
            state20_base = {
                'session': junior20, 'status': 'ended', 'exit': 0, 'summary': '',
                'model': FLASH, 'ended': utc_now(), 'agent': AGENT,
                'owner': senior20_owner, 'worktree': worktree, 'pull_request': 'o/r#1',
                'branch': 'lane/x', 'base': '', 'runs': 1, 'helper_of': senior20,
            }
            for name20 in (junior20, not_junior20, wrong_parent20):
                write_state(session_path(name20, '.json'),
                            dict(state20_base, session=name20))

            def rows20(any_rows=True):
                slot_rows = [{'session': senior20, 'owner': senior20_owner, 'lane': 'l',
                              'pid': os.getpid(), 'started': utc_now(),
                              'heartbeat': utc_now(), 'dir': worktree, 'writes': True}] \
                    if any_rows else []
                orchestrator.save_state(state_path(), {'rows': slot_rows, 'queue': [],
                                                       'last_prune': None})

            rows20()

            def nothing20(any_rows=True):
                snap = snapshot()
                state_now = read_state(session_path(junior20, '.json')) or {}
                return (len(orchestrator.helpers(snap)),
                        [row.get('session') for row in snap['rows']],
                        len(snap['queue']), launcher_running(junior20),
                        state_now.get('status'))

            def cont20(session=junior20, **env):
                return run('continue', worktree, session, message20, '--detach', '--slot',
                           senior20, '--pull-request', 'o/r#1', **env)

            continue_wrapper = os.path.join(tmp, 'continue-wrapper-20.py')
            with open(continue_wrapper, 'w', encoding='utf-8') as f:
                f.write('import importlib.machinery, importlib.util, os, sys\n'
                        'sys.dont_write_bytecode = True\n'
                        f'path = {script!r}\n'
                        "loader = importlib.machinery.SourceFileLoader('opencode_junior', path)\n"
                        "spec = importlib.util.spec_from_loader('opencode_junior', loader)\n"
                        'module = importlib.util.module_from_spec(spec)\n'
                        'loader.exec_module(module)\n'
                        'orchestrator = module.load_orchestrator()\n'
                        'module.load_orchestrator = lambda *a, **k: orchestrator\n'
                        'mode = os.environ.get("CONTINUE_TEST_PATCH")\n'
                        'if mode == "policy-gate":\n'
                        '    def load_policy(*a, **k):\n'
                        '        raise orchestrator.GateClosed("fleet paused for helper 20")\n'
                        '    orchestrator.load_policy = load_policy\n'
                        'elif mode == "credit-error":\n'
                        '    def credit_state(*a, **k):\n'
                        '        raise orchestrator.Error("credit unreadable for helper 20")\n'
                        '    orchestrator.credit_state = credit_state\n'
                        'elif mode == "admit-gate":\n'
                        '    def admit_helper(*a, **k):\n'
                        '        raise orchestrator.GateClosed("admission gate for helper 20")\n'
                        '    orchestrator.admit_helper = admit_helper\n'
                        'elif mode == "admit-error":\n'
                        '    def admit_helper(*a, **k):\n'
                        '        raise orchestrator.Error("admission error for helper 20")\n'
                        '    orchestrator.admit_helper = admit_helper\n'
                        'elif mode == "detach-fail":\n'
                        '    def detach(*a, **k):\n'
                        '        raise module.Failure("detach failed for helper 20")\n'
                        '    module.detach = detach\n'
                        'elif mode == "detach-release-fail":\n'
                        '    def detach(*a, **k):\n'
                        '        raise module.Failure("detach failed for helper 20")\n'
                        '    module.detach = detach\n'
                        '    def release(*a, **k):\n'
                        '        raise orchestrator.Error("release failed for helper 20")\n'
                        '    orchestrator.release = release\n'
                        "sys.exit(module.main(['opencode_junior', *sys.argv[1:]]))\n")

            def wrapped20(mode, **env):
                return subprocess.run(
                    [sys.executable, continue_wrapper, 'continue', worktree, junior20,
                     message20, '--detach', '--slot', senior20, '--pull-request', 'o/r#1'],
                    env=dict(os.environ, CONTINUE_TEST_PATCH=mode, **env),
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)

            got20, want20 = [], []

            def refusal20(result, line, code=1, any_rows=True):
                got20.append((result.returncode, result.stderr.split('\n')[0],
                              nothing20(any_rows)))
                want20.append((code, f'opencode_junior: {line}',
                               (0, [senior20] if any_rows else [], 0, False, 'ended')))

            bad_ledger20 = os.path.join(tmp, 'ledger-20')
            os.mkdir(bad_ledger20)
            refusal20(cont20(AGENT_WORKFLOW_LEDGER=bad_ledger20),
                      f'cannot read the agent ledger {bad_ledger20}: Is a directory')
            junior_message20 = f'--slot needs a junior of {senior20_agent}, the agent of that slot'
            refusal20(cont20(not_junior20), junior_message20)
            refusal20(cont20(wrong_parent20), junior_message20)
            wrong_pr_state20 = dict(state20_base, pull_request='o/r#2')
            write_state(session_path(junior20, '.json'), wrong_pr_state20)
            refusal20(cont20(), "--slot's junior worked on o/r#2, not o/r#1")
            write_state(session_path(junior20, '.json'), state20_base)
            missing_policy20 = os.path.join(tmp, 'missing-policy-20.toml')
            refusal20(cont20(AGENT_WORKFLOW_ORCHESTRATOR=missing_policy20),
                      f'{missing_policy20}: no such policy file')
            refusal20(wrapped20('policy-gate'), 'fleet paused for helper 20', code=2)
            refusal20(wrapped20('credit-error'), 'credit unreadable for helper 20')
            rows20(any_rows=False)
            refusal20(cont20(FAKE_OPENCODE_EXPORT='1',
                             FAKE_OPENCODE_EXPORT_DIRECTORY=worktree),
                      f'helper not admitted ({senior20} holds no slot); a helper is never queued',
                      any_rows=False)
            rows20()
            refusal20(wrapped20('admit-gate', FAKE_OPENCODE_EXPORT='1',
                                FAKE_OPENCODE_EXPORT_DIRECTORY=worktree),
                      'admission gate for helper 20', code=2)
            refusal20(wrapped20('admit-error', FAKE_OPENCODE_EXPORT='1',
                                FAKE_OPENCODE_EXPORT_DIRECTORY=worktree),
                      'admission error for helper 20')
            refusal20(wrapped20('detach-fail', FAKE_OPENCODE_EXPORT='1',
                                FAKE_OPENCODE_EXPORT_DIRECTORY=worktree),
                      'detach failed for helper 20')
            release_fail20 = wrapped20('detach-release-fail', FAKE_OPENCODE_EXPORT='1',
                                       FAKE_OPENCODE_EXPORT_DIRECTORY=worktree)
            got20.append((release_fail20.returncode, release_fail20.stderr.split('\n')[0],
                          len(helpers_now()), launcher_running(junior20)))
            want20.append((1, 'opencode_junior: release failed for helper 20', 1, False))
            rows20()
            expect('helper 20 a continue --slot for a junior refuses what it cannot admit',
                   (tuple(got20),), (tuple(want20),))

            # 21: a helper junior continued without --slot takes its own owner.
            group('g', policies['two'], gh_plain_dir)
            ids21 = load_agent_id()
            ledger21 = ids21.default_ledger()
            senior21 = 'ses_b0b1c2d3e4f5a6b7c8d9e0f1a2'
            senior21_agent = ids21.mint(ledger21, None, 'opencode', handle=senior21,
                                        model=FLASH, agent_type='senior-engineer')
            senior21_owner = owner_of(ids21, senior21_agent)
            junior21 = 'ses_b0b1c2d3e4f5a6b7c8d9e0f1a3'
            junior21_agent = ids21.mint(ledger21, senior21_agent, 'opencode', handle=junior21,
                                        model=FLASH, agent_type=AGENT)
            own21 = f'opencode@{local_host()}/{junior21_agent}'
            message21 = os.path.join(tmp, 'message-21')
            with open(message21, 'w', encoding='utf-8') as f:
                f.write('carry on')
            state21 = {
                'session': junior21, 'status': 'ended', 'exit': 0, 'summary': '',
                'model': FLASH, 'ended': utc_now(), 'agent': AGENT,
                'owner': senior21_owner, 'worktree': worktree, 'pull_request': 'o/r#1',
                'branch': 'lane/x', 'base': '', 'runs': 1, 'helper_of': senior21,
            }
            write_state(session_path(junior21, '.json'), state21)
            brief21 = return_brief(read_state(session_path(junior21, '.json')), '2222222')
            brief_line21 = next((line for line in brief21.splitlines()
                                 if line.startswith('Junior: ')), '')
            cont21 = run('continue', worktree, junior21, message21, '--detach',
                         FAKE_OPENCODE_EXPORT='1',
                         FAKE_OPENCODE_EXPORT_DIRECTORY=worktree,
                         FAKE_OPENCODE_SAY='Outcome: done')
            if cont21.returncode == 0:
                run('wait', junior21, '--timeout', '30')
            state21_after = read_state(session_path(junior21, '.json')) or {}
            orchestrator.save_state(state_path(), {
                'rows': [{'session': senior21, 'owner': senior21_owner, 'lane': 'l',
                          'pid': os.getpid(), 'started': utc_now(), 'heartbeat': utc_now(),
                          'dir': worktree, 'writes': True}],
                'queue': [], 'last_prune': None})
            write_state(session_path(junior21, '.json'), dict(state21, owner=own21))
            cont21_slot = run('continue', worktree, junior21, message21, '--detach', '--slot',
                              senior21, '--pull-request', 'o/r#1',
                              FAKE_OPENCODE_EXPORT='1',
                              FAKE_OPENCODE_EXPORT_DIRECTORY=worktree,
                              FAKE_OPENCODE_SAY='Outcome: done')
            if cont21_slot.returncode == 0:
                run('wait', junior21, '--timeout', '30')
            state21_slot = read_state(session_path(junior21, '.json')) or {}
            expect('helper 21 a helper junior continued without --slot takes its own owner',
                   (brief_line21.split('owner ', 1)[-1].split(', model', 1)[0]
                    if 'owner ' in brief_line21 else '',
                    cont21.returncode, state21_after.get('owner'),
                    state21_after.get('helper_of'),
                    cont21_slot.returncode, state21_slot.get('owner'),
                    state21_slot.get('helper_of')),
                   (own21, 0, own21, None, 0, senior21_owner, senior21))

            # 22: a helper owner's time limit is one of quiet.
            group('h', policies['one'], gh_plain_dir)
            quiet_done = os.path.join(tmp, 'quiet-done')
            quiet_run = ("for i in $(seq 13); do echo '{\"type\":\"step_start\"}'; "
                         f'sleep 0.2; done; touch {q(quiet_done)}')
            quiet_on = run(
                'start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#1', '--timeout', '1',
                FAKE_OPENCODE_RUN=quiet_run, FAKE_OPENCODE_RUN_DONE=quiet_done,
                FAKE_OPENCODE_SAY='Outcome: done')
            quiet_on_session = session_of_text(quiet_on.stdout)
            watch(quiet_on_session)
            quiet_on_wait = run('wait', quiet_on_session, '--timeout', '30') \
                if quiet_on_session else None
            quiet_on_state = read_state(session_path(quiet_on_session, '.json')) \
                if quiet_on_session else {}
            until(lambda: not helpers_now(), 10)
            group('i', policies['zero'], gh_plain_dir)
            quiet_off_done = os.path.join(tmp, 'quiet-off-done')
            quiet_off_run = ("for i in $(seq 13); do echo '{\"type\":\"step_start\"}'; "
                             f'sleep 0.2; done; touch {q(quiet_off_done)}')
            quiet_off = run(
                'start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#1', '--timeout', '1',
                FAKE_OPENCODE_RUN=quiet_off_run, FAKE_OPENCODE_RUN_DONE=quiet_off_done,
                FAKE_OPENCODE_SAY='Outcome: done')
            quiet_off_session = session_of_text(quiet_off.stdout)
            watch(quiet_off_session)
            quiet_off_wait = run('wait', quiet_off_session, '--timeout', '30') \
                if quiet_off_session else None
            quiet_off_state = read_state(session_path(quiet_off_session, '.json')) \
                if quiet_off_session else {}
            expect("helper 22 a helper owner's time limit is one of quiet",
                   (quiet_on.returncode,
                    quiet_on_wait.returncode if quiet_on_wait else 1,
                    (quiet_on_state or {}).get('exit'),
                    'exit timeout' in ((quiet_on_state or {}).get('summary') or ''),
                    quiet_off.returncode,
                    quiet_off_wait.returncode if quiet_off_wait else 1,
                    (quiet_off_state or {}).get('exit'),
                    'exit timeout' in ((quiet_off_state or {}).get('summary') or '')),
                   (0, 0, 0, False, 0, 0, 'timeout', True))

            group('j', policies['one'], gh_plain_dir)
            silent_done = os.path.join(tmp, 'silent-done')
            silent_run = ("echo '{\"type\":\"step_start\"}'; sleep 3; touch "
                          + q(silent_done))
            silent = run(
                'start', worktree, brief, '--agent', 'senior-engineer', '--parent', 'none',
                '--detach', '--pull-request', 'o/r#1', '--timeout', '1',
                FAKE_OPENCODE_RUN=silent_run, FAKE_OPENCODE_RUN_DONE=silent_done,
                FAKE_OPENCODE_SAY='Outcome: done')
            silent_session = session_of_text(silent.stdout)
            watch(silent_session)
            silent_wait = run('wait', silent_session, '--timeout', '30') \
                if silent_session else None
            silent_state = read_state(session_path(silent_session, '.json')) \
                if silent_session else {}
            until(lambda: not helpers_now(), 10)
            expect('helper 22 a helper owner that goes quiet ends at its time limit',
                   (silent.returncode, silent_wait.returncode if silent_wait else 1,
                    (silent_state or {}).get('exit'),
                    'exit timeout' in ((silent_state or {}).get('summary') or '')),
                   (0, 0, 'timeout', True))

            # 23: a policy without helpers_per_slot has helpers on.
            default_policy = os.path.join(tmp, 'default-helpers-policy.toml')
            with open(default_policy, 'w', encoding='utf-8') as f:
                f.write('[host]\nslots = 4\nper_owner = 4\ndisk_floor_gb = 0\n'
                        'reserve_usd = 1.0\n\n[remediate]\nprune_command = ""\n\n'
                        '[queue]\norder = "oldest-waiting-first"\n')
            saved_policy23 = os.environ.get('AGENT_WORKFLOW_ORCHESTRATOR')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = default_policy
            try:
                default_limit = helper_limit(load_orchestrator())
                default_serves = serves_helpers(orchestrator, 'senior-engineer', True, None)
            finally:
                os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = saved_policy23
            expect('helper 23 a policy without helpers_per_slot has helpers on',
                   (default_limit, default_serves), (2, True))

            # 24: a Claude Sonnet senior with a helper server keeps the wall-clock limit.
            claude_wrapper = os.path.join(tmp, 'claude-helper-wrapper.py')
            with open(claude_wrapper, 'w', encoding='utf-8') as f:
                f.write('import importlib.machinery, importlib.util, os, sys\n'
                        'sys.dont_write_bytecode = True\n'
                        f'path = {script!r}\n'
                        "loader = importlib.machinery.SourceFileLoader('opencode_junior', path)\n"
                        "spec = importlib.util.spec_from_loader('opencode_junior', loader)\n"
                        'module = importlib.util.module_from_spec(spec)\n'
                        'loader.exec_module(module)\n'
                        'module.refuse_sonnet_start = lambda lane, session: os.open(os.devnull, '
                        'os.O_RDONLY)\n'
                        "sys.exit(module.main(['opencode_junior', *sys.argv[1:]]))\n")
            group('k', policies['one'], gh_plain_dir)
            claude_done = os.path.join(tmp, 'claude-done')
            claude_run = ("for i in $(seq 13); do echo line; sleep 0.2; done; touch "
                          + q(claude_done))
            claude_start = subprocess.run(
                [sys.executable, claude_wrapper, 'start', worktree, brief, '--agent',
                 'senior-engineer', '--parent', 'none', '--detach', '--pull-request', 'o/r#1',
                 '--timeout', '1', '--model', 'claude-code/claude-sonnet-5.6'],
                env=dict(os.environ, FAKE_CLAUDE_RUN=claude_run),
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
            claude_session = session_of_text(claude_start.stdout)
            watch(claude_session)
            claude_wait = run('wait', claude_session, '--timeout', '30') \
                if claude_session else None
            claude_state = read_state(session_path(claude_session, '.json')) \
                if claude_session else {}
            expect('helper 24 a Claude Sonnet senior keeps the wall-clock limit',
                   (claude_start.returncode, claude_wait.returncode if claude_wait else 1,
                    (claude_state or {}).get('exit'), os.path.exists(claude_done)),
                   (0, 0, 1, False))
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
            with contextlib.suppress(Exception):
                proc.wait(timeout=5)
        for handle in handles:
            with contextlib.suppress(Exception):
                handle.close()
        for cache, session in watched:
            if not session:
                continue
            os.environ['XDG_CACHE_HOME'] = cache
            state = read_state(session_path(session, '.json'))
            pid = state.get('launcher_pid') if isinstance(state, dict) else None
            if isinstance(pid, int) and launcher_running(session):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGKILL)
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def selftest_parts_listed(expect):
    """No function of a case is left out of the parts, and each part has its list of cases."""
    with open(SELFTEST_PATH, encoding='utf-8') as f:
        source = re.sub(r'(?m)^ *#.*$', '', f.read())
    expect('selftest: a function of cases that nothing runs',
           [name for name in re.findall(r'^def (selftest_\w+)\(', source, re.M)
            if len(re.findall(rf'\b{name}\b', source)) == 1], [])
    expect('selftest: the lists of cases are those of the parts',
           sorted(os.listdir(SELFTEST_CASES)),
           sorted(name + '.txt' for name, _ in SELFTEST_PARTS))


# The parts, in the order that the whole self-test starts them and reports their failures.
# `script/lint` runs each part as a check of its own, by the names of the files in `SELFTEST_CASES`.
# A new function of cases gets a line here and a file there. Names: `SELFTEST_PARTS`,
# `SELFTEST_CASES`, `selftest_base`, `selftest_parts_listed`, `selftest_missing` and the names of
# the parts are provisional, minted 2026-12-28 (UTC) by lane/690-split-launcher-selftest.
# The parts `routes-1` to `routes-15` and `seat-requests-1` to `seat-requests-11` are provisional,
# minted 2026-12-30 (UTC) by lane/1002-fast-selftest-parts. The parts `detach-1` to `detach-7`,
# `seat-lanes-1` to `seat-lanes-5`, `provider-1` to `provider-5` and `claude-1` to `claude-5` are
# provisional, minted 2026-12-30 (UTC) by lane/1049-seat-lanes-claude-provider-detach.
# The part `claude-6` and `selftest_claude_6` are provisional, minted 2026-12-31 (UTC) by
# lane/767-repeat-review-session.
# The parts `hand-off-1` to `hand-off-12` and `sonnet-senior-1` to `sonnet-senior-10` are
# provisional, minted 2026-12-30 (UTC) by lane/1048-hand-off-sonnet-parts.
SELFTEST_CASES = os.path.join(FIXTURES, 'cases')
SELFTEST_PARTS = (
    ('base', selftest_base),
    ('tree', selftest_tree),
    ('scratch', selftest_scratch),
    ('detach-1', selftest_detach_1),
    ('detach-2', selftest_detach_2),
    ('detach-3', selftest_detach_3),
    ('detach-4', selftest_detach_4),
    ('detach-5', selftest_detach_5),
    ('detach-6', selftest_detach_6),
    ('detach-7', selftest_detach_7),
    ('seat-lanes-1', selftest_seat_lanes_1),
    ('seat-lanes-2', selftest_seat_lanes_2),
    ('seat-lanes-3', selftest_seat_lanes_3),
    ('seat-lanes-4', selftest_seat_lanes_4),
    ('seat-lanes-5', selftest_seat_lanes_5),
    ('nested-reviewers', selftest_nested_reviewers),
    ('helpers', selftest_helpers),
    ('hand-off-1', selftest_hand_off_1),
    ('hand-off-2', selftest_hand_off_2),
    ('hand-off-3', selftest_hand_off_3),
    ('hand-off-4', selftest_hand_off_4),
    ('hand-off-5', selftest_hand_off_5),
    ('hand-off-6', selftest_hand_off_6),
    ('hand-off-7', selftest_hand_off_7),
    ('hand-off-8', selftest_hand_off_8),
    ('hand-off-9', selftest_hand_off_9),
    ('hand-off-10', selftest_hand_off_10),
    ('hand-off-11', selftest_hand_off_11),
    ('hand-off-12', selftest_hand_off_12),
    ('chain', selftest_chain),
    ('shepherd-seniors', selftest_shepherd_seniors),
    ('seat-requests-1', selftest_seat_requests_1),
    ('seat-requests-2', selftest_seat_requests_2),
    ('seat-requests-3', selftest_seat_requests_3),
    ('seat-requests-4', selftest_seat_requests_4),
    ('seat-requests-5', selftest_seat_requests_5),
    ('seat-requests-6', selftest_seat_requests_6),
    ('seat-requests-7', selftest_seat_requests_7),
    ('seat-requests-8', selftest_seat_requests_8),
    ('seat-requests-9', selftest_seat_requests_9),
    ('seat-requests-10', selftest_seat_requests_10),
    ('seat-requests-11', selftest_seat_requests_11),
    ('busy', selftest_busy),
    ('routes-1', selftest_routes_1),
    ('routes-2', selftest_routes_2),
    ('routes-3', selftest_routes_3),
    ('routes-4', selftest_routes_4),
    ('routes-5', selftest_routes_5),
    ('routes-6', selftest_routes_6),
    ('routes-7', selftest_routes_7),
    ('routes-8', selftest_routes_8),
    ('routes-9', selftest_routes_9),
    ('routes-10', selftest_routes_10),
    ('routes-11', selftest_routes_11),
    ('routes-12', selftest_routes_12),
    ('routes-13', selftest_routes_13),
    ('routes-14', selftest_routes_14),
    ('routes-15', selftest_routes_15),
    ('routes-command', selftest_routes_command),
    ('flash-host', selftest_flash_host),
    ('route-file', selftest_route_file),
    ('provider-1', selftest_provider_1),
    ('provider-2', selftest_provider_2),
    ('provider-3', selftest_provider_3),
    ('provider-4', selftest_provider_4),
    ('provider-5', selftest_provider_5),
    ('token-ceiling', selftest_token_ceiling),
    ('memory-limit', selftest_memory_limit),
    ('short-calls', selftest_short_calls),
    ('no-event', selftest_no_event),
    ('reasoning', selftest_reasoning),
    ('steps', selftest_steps),
    ('stop', selftest_stop),
    ('waits', selftest_waits),
    ('claude-1', selftest_claude_1),
    ('claude-2', selftest_claude_2),
    ('claude-3', selftest_claude_3),
    ('claude-4', selftest_claude_4),
    ('claude-5', selftest_claude_5),
    ('claude-6', selftest_claude_6),
    ('claude-login', selftest_claude_login),
    ('sonnet-senior-1', selftest_sonnet_senior_1),
    ('sonnet-senior-2', selftest_sonnet_senior_2),
    ('sonnet-senior-3', selftest_sonnet_senior_3),
    ('sonnet-senior-4', selftest_sonnet_senior_4),
    ('sonnet-senior-5', selftest_sonnet_senior_5),
    ('sonnet-senior-6', selftest_sonnet_senior_6),
    ('sonnet-senior-7', selftest_sonnet_senior_7),
    ('sonnet-senior-8', selftest_sonnet_senior_8),
    ('sonnet-senior-9', selftest_sonnet_senior_9),
    ('sonnet-senior-10', selftest_sonnet_senior_10),
    ('run-configuration', selftest_run_configuration),
    ('claude-run-configuration', selftest_claude_run_configuration),
    ('reap', selftest_reap),
    ('recovered', selftest_recovered),
    ('signals', selftest_signals),
    ('orchestrator', selftest_orchestrator),
    ('unfinished-cap', lambda expect: load_unfinished_cap().selftest(expect)),
    ('models', selftest_models),
    ('stable', selftest_stable),
)


def selftest_missing(part, labels):
    """The cases on the list of `part` that are not in `labels`, each as often as it is missing.

    A scratch folder in a label reads `<tmp>`. The lists are those of an ordinary user on Linux. A
    few of their cases do not run for root, who can read a file that has no read permission, so
    nothing is missing for root."""
    if os.geteuid() == 0:
        return []
    with open(os.path.join(SELFTEST_CASES, part + '.txt'), encoding='utf-8') as f:
        listed = f.read().splitlines()
    for label in labels:
        label = re.sub(r'/\S*/tmp\w{8}(?=/)', '<tmp>', label)
        if label in listed:
            listed.remove(label)
    return listed


def selftest_cases(part):
    failures = []
    cases = 0
    labels = []

    def expect(label, got, want):
        nonlocal cases
        cases += 1
        labels.append(label)
        if got != want:
            failures.append(f'{label}: got {got!r}, want {want!r}')

    names = [name for name, _ in SELFTEST_PARTS]
    if part not in names:
        print(f'opencode_junior selftest: no part {part!r}; the parts are {", ".join(names)}',
              file=sys.stderr)
        return 1
    for name, run in SELFTEST_PARTS:
        if part == name:
            labels.clear()
            try:
                run(expect)
            except Exception:
                # The cases before it are printed too: what they found is often the cause (#674).
                failures.append(f'{name}: ended early: {traceback.format_exc()}')
                continue
            if not labels:
                failures.append(f'{name}: ran no case')
                continue
            failures += [f'{name}: a case on its list did not run: {label}'
                         for label in selftest_missing(name, labels)]

    if failures:
        for f in failures:
            print(f'opencode_junior selftest: {f}', file=sys.stderr)
        return 1
    print(f'opencode_junior selftest: {cases} cases pass')
    return 0

