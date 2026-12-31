"""Send a session's `gh` reads with a read-only App token, and everything else with the login.

    import gh_reads
    # True: an App's token may answer this call
    gh_reads.moves(["pr", "view", "1", "--json", "title"])
    # what `script/session_path/gh` does
    gh_reads.run(["pr", "view", "1", "--json", "title"])

The fleet's sessions share one login's hourly REST and GraphQL allowance, while the `agents` App
has an allowance of its own in each organization that nothing used (nifeos/agent_workflow#448). A
read moves to the `github-reads` row's token, which holds `read` alone, so no mistake here lets a
call change anything with it. A write never moves. The launcher puts the program first on the
`PATH` of each session it starts, `script/orchestrator pass` and `status --refresh` put it first on
their own, and the command in the README that starts the orchestrator's own session does it there.

THE RULE. `moves` is True only when every test holds, and an argument it does not know means
False. A call that stays runs as it does today, except `pr create` and `pr close` (THE RUN), so the
safe answer is always False.

1. No argument names something whose answer depends on who asks, or can be shorter with no error:
   the viewer, an author's association, `@me`, members, an organization or user lookup, a search,
   collaborators, releases (a draft is listed only for a login that can push), the rate limit,
   blockers (one in a repository the App cannot see may be left out, and a blocked issue would look
   ready), the native Priority field (`issueFieldValues`, which an App token sees as unset),
   closing references, `closedByPullRequestsReferences`, and `parent`, `sub_issues` and
   `projectItems` (a closing pull request, a parent, a sub-issue or a project the App cannot see
   may be left out with no error). `env` is there because a `--jq` filter can read the
   environment, and so could print the token.
2. `gh <noun> <verb>`: the pair and each flag are in `COMMANDS`. The one other argument a view,
   check or diff may take is a number in ASCII digits: a URL could name another host, and a branch
   name is rare. A `-R` or `--repo` value is `<owner>/<name>` with no host, so the token goes to no
   other host. A JSON list that carries the association needs a `--jq` filter. `--comments`,
   `--search`, a label, a milestone and a pull request's author or assignee stay, because `gh`
   prints the association or answers with a search. An `issue view` or a `pr view` with no `--json`
   stays, because `gh` then prints the parent, the sub-issues, the blockers and the projects, which
   rule 1 keeps with the login when a call names them.
3. `gh api`: one endpoint and known flags only. REST is a `GET` with a `--jq` filter under a
   repository's data; a raw answer, `{owner}` placeholders and `..` stay. GraphQL is one `query`
   with no `mutation` or `subscription`. No field's value is read from a file.

THE RUN. A call that moves tries the two allowances, from a random one, so the load spreads with no
state to keep. An answer that holds the token or an author's association is thrown away. A refusal
for the rate limit goes on to the other allowance. Every other failure, a missing configuration
included, runs the call again with the login and prints nothing of the try: reads are safe to
repeat, and the caller sees what it sees today. The token goes to the real `gh` in its environment
only, never in an argument, a message or a file. The two writes that stay, `pr create` and `pr
close`, run with the login and record issue status through `script/issue_status` after the real
`gh` succeeds: `pr create` calls `pull_request_opened` with the last line of its output that is a
pull request URL, and `pr close` calls `pull_request_closed` with the closed pull request. Every
exception from that note call is swallowed, and no exception changes what the caller sees or its
exit code. Only `pr create` and `pr close` are noted, and `pr close` only with a number and a
repository: `pr create` records nothing when it has `--dry-run` or `--web`, runs on a terminal, or
prints no line that is a pull request URL; `pr close` records nothing when `pr view` cannot resolve
the repository. A broken pipe on `pr create`'s output still records and exits 141.

BUGS. A filter that changes the token's text before it prints it would pass the check on the answer,
and only `env` in test 1 of the rule stops it. A filter that prints the association's bare value
without its name passes the check on the answer. An answer that names a private repository (a
cross-reference in a timeline) or a team asked for review may leave it out when an App's token reads
it. A read that fails for a true reason (`gh pr checks` with a failed check) runs twice. `gh search`
stays with the login. A login shell that puts the real `gh` first again goes past the program, and
so does a full path. A session that a person starts in another way than the
README says is not covered. The session could always mint these tokens (`installation_tokens.py`,
BUGS), so this adds no reach. The first read after a token runs out also mints one and takes longer
(1.65 to 2.15 s, against 0.54 to 0.59 s with the login), so a caller with a short limit may give up
on it. Two calls for two pages of one list may go to two installations that leave out different
entries, so an entry at the boundary can be missed.
The names `gh_reads`, `session_path` and `github-reads` are provisional. `PR_URL`,
`load_issue_status`, `_pr_write`, `_issue_status_run` and `_run_pr_write` are provisional, minted
2026-12-29 (UTC) by lane/960-issue-status-hooks in nifeos/agent_workflow#960.
"""

import importlib.machinery
import importlib.util
import json
import os
import random
import re
import signal
import subprocess
import sys
import tempfile

# `installation_tokens` needs `tomllib`, which Python 3.9 lacks. It is imported only where a token
# is minted, inside a `try`, so that a failed import cannot stop a write.

ROLE = "github-reads"
# Each names the installation in one organization: a public repository that anchors the token.
REPOSITORIES = ("nifeos/agent_workflow", "partsfoundry/crate-workflows")
SESSION_PATH = "session_path"
# With any of these set the caller has chosen a token, a host or a debug log, or a repository that
# may name a host (`GH_REPO`): the login it is.
LOGIN_VARIABLES = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN",
                   "GH_HOST", "GH_DEBUG", "GH_REPO")

# Test 1 of the rule.
WHO_ASKS = re.compile(
    r"viewer|author_?association|@me|membersWithRole|organization\s*\(|\buser\s*\("
    r"|\bsearch\s*\(|repositoryOwner|collaborator|releases|rateLimit|blocked_?by|blocking"
    r"|issueFieldValues|closingIssuesReferences|closedByPullRequestsReferences|\bparent\b"
    r"|sub_?issues|projectItems|\benv\b", re.IGNORECASE)

# Test 2: (noun, verb) to (flags that take a value, flags that do not, numbers allowed).
REPOSITORY_FLAGS = frozenset({"-R", "--repo"})
FILTER_FLAGS = frozenset({"-q", "--jq"})
COMMON = REPOSITORY_FLAGS | FILTER_FLAGS | {"--json", "-t", "--template"}
NONE = frozenset()
COMMANDS = {
    ("issue", "view"): (COMMON, NONE, 1),
    ("pr", "view"): (COMMON, NONE, 1),
    ("issue", "list"): (
        COMMON | {"-L", "--limit", "-s", "--state", "-A", "--author", "-a", "--assignee"},
        NONE, 0),
    ("pr", "list"): (
        COMMON | {"-L", "--limit", "-s", "--state", "-H", "--head", "-B", "--base"}, NONE, 0),
    ("pr", "checks"): (COMMON, frozenset({"--required"}), 1),
    ("pr", "diff"): (REPOSITORY_FLAGS | {"--color"}, frozenset({"--name-only", "--patch"}), 1),
    ("run", "view"): (
        COMMON | {"-j", "--job", "-a", "--attempt"},
        frozenset({"--log", "--log-failed", "--exit-status", "-v", "--verbose"}), 1),
    ("run", "list"): (
        COMMON | {"-L", "--limit", "-w", "--workflow", "-b", "--branch", "-c", "--commit", "-e",
                  "--event", "-s", "--status", "-u", "--user"}, NONE, 0),
    ("label", "list"): (COMMON | {"-L", "--limit"}, NONE, 0),
}
# `<owner>/<name>` and nothing more: a third part would be a host.
OWNER_NAME = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
# An issue, pull request or run by number; never a URL or a branch.
NUMBER = re.compile(r"[0-9]+")
# A pull request URL on GitHub, as `gh pr create` prints it.
PR_URL = re.compile(r'https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([0-9]+)')
# The JSON fields whose entries carry the author's association.
ASSOCIATED = frozenset({"comments", "reviews", "latestReviews"})

# Test 3.
METHOD_FLAGS = frozenset({"-X", "--method"})
FIELD_FLAGS = frozenset({"-f", "--raw-field", "-F", "--field"})
API_VALUED = (FILTER_FLAGS | METHOD_FLAGS | FIELD_FLAGS
              | {"-t", "--template", "-H", "--header", "--cache", "-p", "--preview"})
API_PLAIN = frozenset({"--paginate", "--slurp", "--silent"})
REST = re.compile(
    r"/?repos/[^/?#]+/[^/?#]+/(?:issues|pulls|commits|contents|git|branches|tags|compare|labels"
    r"|milestones|readme|check-runs|check-suites|rules|statuses|actions/runs|actions/jobs"
    r"|actions/workflows|actions/artifacts)(?:[/?]|\Z)")
NOT_A_QUERY = re.compile(r"\b(?:mutation|subscription)\b")

# What an answer must not hold, and what a refusal for the rate limit says.
ASSOCIATION = re.compile(rb"author_association|authorAssociation")
RATE_LIMIT = re.compile(rb"(?i:rate limit)|HTTP 429")


def _parse(arguments, valued, plain):
    """`(flag, value)` pairs and the other arguments, or `None` for anything not listed.

    A long flag takes `--flag=value` or `--flag value`; a short flag takes the next argument.
    """
    flags, others = [], []
    rest = iter(arguments)
    for argument in rest:
        if not argument.startswith("-"):
            others.append(argument)
            continue
        if argument in plain:
            continue
        name, equals, value = argument, "", ""
        if argument.startswith("--"):
            name, equals, value = argument.partition("=")
        if name not in valued:
            return None
        if not equals:
            value = next(rest, "")
        if not value:
            return None
        flags.append((name, value))
    return flags, others


def _moves_command(arguments):
    """Test 2: a `gh <noun> <verb>` read whose every flag is known."""
    row = COMMANDS.get(tuple(arguments[:2]))
    if row is None:
        return False
    valued, plain, most = row
    parsed = _parse(arguments[2:], valued, plain)
    if parsed is None:
        return False
    flags, others = parsed
    if len(others) > most or not all(NUMBER.fullmatch(other) for other in others):
        return False
    if any(name in REPOSITORY_FLAGS and not OWNER_NAME.fullmatch(value) for name, value in flags):
        return False
    if arguments[1] == "view" and arguments[0] in ("issue", "pr"):
        if not any(name == "--json" for name, _value in flags):
            return False
    associated = any(name == "--json" and ASSOCIATED & {part.strip() for part in value.split(",")}
                     for name, value in flags)
    return not associated or any(name in FILTER_FLAGS for name, _value in flags)


def _moves_api(arguments):
    """Test 3: a `gh api` call that only reads, by REST or by GraphQL."""
    parsed = _parse(arguments, API_VALUED, API_PLAIN)
    if parsed is None:
        return False
    flags, others = parsed
    if len(others) != 1:
        return False
    endpoint = others[0]
    methods = [value for name, value in flags if name in METHOD_FLAGS]
    fields = [value.partition("=") for name, value in flags if name in FIELD_FLAGS]
    if any(value.startswith("@") for _key, _equals, value in fields):
        return False
    if endpoint == "graphql":
        queries = [value.lstrip() for key, _equals, value in fields if key == "query"]
        return (all(method == "POST" for method in methods) and len(queries) == 1
                and queries[0].startswith(("query", "{"))
                and not NOT_A_QUERY.search(queries[0]))
    if any(method != "GET" for method in methods) or (fields and not methods):
        return False
    if not any(name in FILTER_FLAGS for name, _value in flags):
        return False
    return ".." not in endpoint and "{" not in endpoint and bool(REST.match(endpoint))


def moves(arguments):
    """Whether an App's read-only token answers `gh <arguments>` as the login does."""
    if not arguments or any(WHO_ASKS.search(argument) for argument in arguments):
        return False
    if arguments[0] == "api":
        return _moves_api(arguments[1:])
    return _moves_command(arguments)


def real_gh():
    """The first executable `gh` on `PATH` outside every `session_path` folder, or `None`.

    A folder counts by its own name and by where links lead, so that two checkouts' programs on
    one `PATH` cannot call each other for ever.
    """
    for directory in os.environ.get("PATH", os.defpath).split(os.pathsep):
        directory = directory or "."
        path = os.path.join(directory, "gh")
        if not (os.path.isfile(path) and os.access(path, os.X_OK)):
            continue
        folders = (os.path.abspath(directory), os.path.realpath(directory),
                   os.path.dirname(os.path.realpath(path)))
        if any(os.path.basename(folder) == SESSION_PATH for folder in folders):
            continue
        return path
    return None


def _login(real, arguments):
    """Become the real `gh`, with the environment as it is. Does not return."""
    # Python ignores SIGPIPE, and a program inherits that across `execv`.
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    os.execv(real, ["gh", *arguments])


def _attempt(real, arguments, token):
    """One run of the real `gh` with `token`: its status, stdout and stderr, nothing printed."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        status = subprocess.run([real, *arguments], env={**os.environ, "GH_TOKEN": token},
                                stdin=subprocess.DEVNULL, stdout=out, stderr=err).returncode
        out.seek(0)
        err.seek(0)
        return status, out.read(), err.read()


def _deliver(out, err):
    """Copy a successful try's answer to the caller; 141 when the caller has stopped reading."""
    try:
        for descriptor, data in ((1, out), (2, err)):
            view = memoryview(data)
            while view:
                view = view[os.write(descriptor, view):]
    except BrokenPipeError:
        return 141
    return 0


def load_issue_status():
    """Load the sibling `script/issue_status`, writing no `__pycache__` beside the script."""
    path = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'issue_status')
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader('issue_status', path)
        spec = importlib.util.spec_from_loader('issue_status', loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def _pr_write(arguments):
    """`('create', None)` or `('close', '<owner>/<repo>#<number>')` for a noted write, else None."""
    if arguments[:2] == ['pr', 'create']:
        return ('create', None)
    if arguments[:2] != ['pr', 'close']:
        return None
    repository = None
    positional = None
    rest = iter(arguments[2:])
    for argument in rest:
        if argument in ('-R', '--repo', '-c', '--comment'):
            value = next(rest, None)
            if value is None or value == '':
                return None
            if argument in ('-R', '--repo'):
                repository = value
        elif argument.startswith('--repo='):
            value = argument[len('--repo='):]
            if not value:
                return None
            repository = value
        elif argument.startswith('--comment='):
            if not argument[len('--comment='):]:
                return None
        elif argument.startswith('-R='):
            value = argument[len('-R='):]
            if not value:
                return None
            repository = value
        elif argument.startswith('-R') and len(argument) > 2:
            repository = argument[2:]
        elif argument in ('-d', '--delete-branch') or argument.startswith('--delete-branch='):
            continue
        elif argument.startswith('-'):
            return None
        elif positional is None:
            positional = argument
    if positional is None:
        return None
    match = PR_URL.fullmatch(positional)
    if match:
        repository, number = match.group(1), match.group(2)
    elif NUMBER.fullmatch(positional):
        number = positional
        if repository is None:
            real = real_gh()
            if real is None:
                return None
            try:
                completed = subprocess.run(
                    [real, 'pr', 'view', number, '--json', 'url'],
                    capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                return None
            if completed.returncode != 0:
                return None
            try:
                url = json.loads(completed.stdout).get('url')
            except (ValueError, TypeError, AttributeError):
                return None
            if not isinstance(url, str):
                return None
            found = PR_URL.fullmatch(url)
            if not found:
                return None
            repository = found.group(1)
    else:
        return None
    if not repository or not OWNER_NAME.fullmatch(repository):
        return None
    return ('close', f'{repository}#{number}')


def _issue_status_run(real):
    """A `run` for `script/issue_status` that runs the real `gh`, not the session's wrapper."""
    def run(*arguments):
        completed = subprocess.run(
            [real, *arguments], capture_output=True, text=True, timeout=30)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr or f'gh exited {completed.returncode}')
        return completed.stdout
    return run


def _run_pr_write(real, arguments, write):
    """Run a noted `pr create` or `pr close` with the login and record its issue status."""
    kind, ref = write
    if kind == 'close':
        status = subprocess.run([real, *arguments]).returncode
        if status == 0:
            try:
                load_issue_status().pull_request_closed(ref, run=_issue_status_run(real))
            except Exception:
                pass
        return status
    completed = subprocess.run([real, *arguments], stdout=subprocess.PIPE)
    status = completed.returncode
    broken = _deliver(completed.stdout, b'') == 141
    skipped = any(argument.partition('=')[0] in ('--dry-run', '--web')
                  for argument in arguments)
    if status == 0 and not skipped:
        text = completed.stdout.decode('utf-8', errors='replace')
        for line in reversed(text.splitlines()):
            match = PR_URL.fullmatch(line.strip())
            if match:
                try:
                    load_issue_status().pull_request_opened(
                        f'{match.group(1)}#{match.group(2)}', run=_issue_status_run(real))
                except Exception:
                    pass
                break
    return 141 if broken else status


def run(arguments):
    """Run `gh <arguments>` and return the exit status, unless the login's `gh` takes over."""
    real = real_gh()
    if real is None:
        print("gh: not found", file=sys.stderr)
        return 127
    write = _pr_write(arguments)
    if write and not (write[0] == 'create' and os.isatty(1)):
        return _run_pr_write(real, arguments, write)
    if (not moves(arguments) or any(name in os.environ for name in LOGIN_VARIABLES)
            or os.isatty(1)):
        _login(real, arguments)
    first = random.randrange(len(REPOSITORIES))
    for repository in REPOSITORIES[first:] + REPOSITORIES[:first]:
        try:
            import installation_tokens
            token = installation_tokens.mint(ROLE, repository).value
            status, out, err = _attempt(real, arguments, token)
        except Exception:  # noqa: BLE001 - whatever went wrong, the login still answers
            break
        if token.encode() in out or token.encode() in err:
            break
        if status == 0:
            if ASSOCIATION.search(out):
                break
            return _deliver(out, err)
        if not RATE_LIMIT.search(err):
            break
    _login(real, arguments)
