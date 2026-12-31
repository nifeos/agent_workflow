"""Mint a role's GitHub App installation token, narrowed to its row and one repository.

    import installation_tokens
    token = installation_tokens.mint("lane", "nifeos/agent_workflow")

A role's row in `script/role_permissions.toml` names the App that mints its token: `agents` for
every row but `pull-request-reviewer`, which names `reviewer` (ruled 2026-12-19,
https://github.com/nifeos/agent_workflow/pull/159#issuecomment-7873123648). `mint` signs a JWT
for that App with `openssl`, asks GitHub which installation the token is for on one repository,
asks for the row's permissions on that repository alone, and checks what GitHub grants.

CONFIGURATION. The configuration is a TOML file at `INSTALLATION_TOKEN_CONFIG`, else
`$XDG_CONFIG_HOME/agent_workflow/installation_token.toml` (`XDG_CONFIG_HOME` defaults to
`~/.config`). It holds one `[apps.<name>]` table per App, each with a positive `app_id` and a
`key_file`, `~` expanded and absolute. `script/installation_token.example.toml` shows the shape.
An App may be absent; a role that needs it is refused at mint time. The API address is not
configurable: it is always `https://api.github.com`, so neither the file nor the environment can
send a JWT or a token to another host, loopback included. GitHub Enterprise Server is not
supported.

THE KEY FILE. `open_key_file` resolves the path (a symbolic link is judged by where it points),
opens the resolved file without following a link, and refuses it from `fstat` and a walk of its
parents when it is missing, not regular, readable or writable by group or others, owned by another
user, or inside a git work tree. The last check keeps the key out of every checkout. `mint` calls
it on every call, before signing, and signs from the descriptor it returns.

THE GRANT. A token is used only when GitHub reports exactly the requested permissions, or the
requested permissions plus `metadata: read`; one repository whose `full_name` is the repository
asked for, case-insensitively; an `expires_at` with a UTC offset after the mint and at most 3700
seconds after it; a JSON body; and a `token` that is a non-empty string of letters, digits,
underscores, hyphens and dots: GitHub's tokens hold `-` and `.`, and none of these characters can
end an `Authorization` header or a line. Any difference revokes the token when it is header-safe
and raises `MintError` naming what differed.

THE CACHE. `mint` caches each token at `<base>/agent_workflow/installation_token`, where `<base>`
is `XDG_CACHE_HOME` when it holds an absolute path, else `~/.cache`. A cache path that is not
absolute (a relative `HOME`), or that lies inside a git work tree, is refused, as the key file is.
The directory is mode 0700 and
each file mode 0600; the directory is opened once with `O_DIRECTORY | O_NOFOLLOW`, and every file
in it is opened, read and replaced through that descriptor, whose owner and mode the read checks
from `fstat`. A file's name is a digest of the App, the role, the lowercased repository and the
workflows flag. Each file holds eight fields: the App's name and `app_id`, the role, the
repository, the workflows flag, the token's value and `expires_at`, and the permissions GitHub
reported. A cached token is used only when all eight match the request, `expires_at` is more than
600 seconds and at most 3700 seconds after the mint, and its permissions are the request's or the
request's plus `metadata: read`; a file failing any check is ignored and replaced, and `os.replace`
replaces a symbolic link at the name and never its target. `forget` removes one file and needs no
configuration, key or request. `revoke` asks GitHub to revoke a token and then removes its file.
`mint(..., cache=False)` does none of this: it does not open the cache, and `revoke` leaves the
cache alone for the token it returns. It is for a caller that revokes what it mints, because every
session of the same user shares a cached token.

THE WORKFLOW CHECK. Before minting a writing role's token (a row whose `permissions` hold
`contents = "write"`), `mint` reads the workflow files on every branch of the repository through a
read-only installation token minted with `contents: read` and revoked after the check, and refuses
with `MintError` while a branch holds another version of the agent review job, another job named
`agent review` or with a name a pull request can change, or any other job with `statuses: write`
or `checks: write`. A read that fails is a refusal; a refusal names the branch and the file.
Roles without contents write are not checked, and a cached token is served without a check. The
read uses `GET /repos/<owner>/<name>` for `default_branch`, the branch list in pages of
`BRANCH_PAGE`, the root tree, the `.github` tree and the `.github/workflows` tree (trees and blobs
cached by SHA within one check), and reads every `.yml` or `.yaml` entry directly under
`.github/workflows`. A workflow file is screened line by line for YAML constructs a line-skipping
reader cannot judge, then read for top-level `permissions:` and `jobs:`, and each job's `name:`,
`uses:`, `permissions:` and (for a candidate whose `uses` names `agent-review.yml`) `with:`. A job's
effective permissions are its own `permissions:` when it has one, else the workflow's; a job with
neither is refused. The default branch's single candidate whose `uses` is
`AGENT_REVIEW_WORKFLOW` pinned to 40 lowercase hex and whose keys are a subset of `uses`, `with`
and `permissions` is the canonical agent review job; every other candidate on every branch must
equal its snapshot (its `uses`, its `with` mapping and its effective permissions), and a job that
is not the agent review job is refused when it grants `statuses: write`, `checks: write` or
`write-all`. `_workflow_check` has a time limit of `CHECK_LIMIT` seconds by `time.monotonic()`,
tested before each request; past it the check refuses, naming the repository, the branch it had
reached and the limit. After the check, `mint` signs a new JWT and takes a new `now` for the real
mint when the caller gave none. The read token is never cached, and no token, JWT or key is ever in
a message.

ERRORS. `ConfigError` is a usage or configuration fault: `script/installation_token` exits 2.
`CacheError`, a `ConfigError`, is a cache file that cannot be removed; it carries `status`,
GitHub's answer to a revocation that came first. `MintError` is a refusal or a wider grant: it
exits 1. A message names the HTTP status and GitHub's message when there is one, and never a token,
a JWT or key material.

BUGS. Until part 3's sandbox, the broker is a guard against accident, not a boundary: a session
running as the same user can read the key file and mint any row. The checks on the key file keep
the key out of every repository and away from other users. Two callers that find the cache stale
at the same moment both mint: tokens are independent, so this costs a request, not correctness. A
cache write that fails leaves the token uncached, and a temporary file a crash leaves behind
(`.tmp-*`) is never read and never removed. A token the cache holds stays valid at GitHub until it
expires; `forget` drops the file and does not revoke the token; `revoke` does both for a token that
`mint` cached. When GitHub's answer to a mint is lost, malformed or cut off, GitHub may have made a
token that nothing here knows: it is not revoked, and stays valid until it expires. The cache
directory follows `XDG_CACHE_HOME` and `HOME`, so a caller who controls the environment chooses
which cached token is served; `script/sandbox_token.py` uses no cache. The API address is fixed at
`https://api.github.com`, so GitHub Enterprise Server is not supported. The caller chooses the
configuration file (`INSTALLATION_TOKEN_CONFIG`), and so which App ID and which key file are used.
The address is
fixed and proxies are ignored, but
the TLS trust store (`SSL_CERT_FILE`, `SSL_CERT_DIR`) and the `openssl` found on `PATH` still
follow the environment, so a caller who controls the environment and the network can intercept the
JWT. `script/sandbox_token.py` therefore runs outside the sandbox and loads the configuration once.
It takes the environment of the process that makes it, so a launcher that a session starts must give
it an environment of its own. GitHub reported `metadata: read` in every narrowed grant
measured on the canary (#190); both shapes are still accepted. The grant check trusts GitHub's
response: it refuses a token whose reported grant is wider than asked, and cannot see a grant
GitHub does not report. The work-tree rule judges the resolved path's name, not the open file, so a
directory renamed between `realpath` and `open` is not seen; the mode and owner rules judge the
open file.
The workflow check has these limits. A branch pushed while a token lives is not seen until the
next mint (at most an hour). A token minted with `workflows=True` can push a workflow file, so its
holder can add a job that reports `agent review` while the token lives, and the check does not
guard against that holder. A branch created or changed between the branch list and the tree read is
not seen. A branch that adopts the caller before the default branch has it, or that moves its pin,
stops every writing token for that repository until it merges or is deleted. A cached token is
served without a check. The screen and reader refuse YAML outside their subset (among others a
quoted scalar or flow collection over two lines, a tab anywhere, and a further line of a plain
scalar that starts with a quote or `&`), so a repository whose workflow uses such a form is refused
a writing token. The screen is a subset check, not a YAML parser, and GitHub's own reader was not
compared with it. A job name with an expression is refused when it names `github.` or `inputs.`,
or when it can become `agent review`. The measured refused repositories are nifeos/nife (an
expression in a job name, and the time limit), nifeos/basalt (an expression in a job name),
nifeos/ext4 (three workflow files name no permissions) and partsfoundry/crate-workflows (an
expression in a job name, seven jobs that name no permissions, and a local caller of
`agent-review.yml`), and a writing role gets no token there until it is cleared. The check makes up
to three tree requests for each branch, cached by SHA within the check, and one blob request for
each distinct workflow file, against the installation's rate limit. nifeos/nife's 110 branches give
219 tree and 418 blob requests, about 67 seconds, over `CHECK_LIMIT = 60`, so nifeos/nife is
refused by the limit too. The read token may live until its expiry if its revocation fails after a
refusal. The check and the mint are not atomic. The names are provisional
(nifeos/record:design/naming.md).
"""

from __future__ import annotations

import base64
import binascii
import datetime
import errno
import hashlib
import http.client
import json
import os
import re
import secrets
import stat
import subprocess
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field

import role_permissions

API = "https://api.github.com"
USER_AGENT = "agent-workflow-installation-token"
TIMEOUT = 30
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")
TOKEN = re.compile(r"^[A-Za-z0-9_.-]+$")
APP_KEYS = ("app_id", "key_file")
CACHE_MARGIN = 600          # a cached token is used only with more than this many seconds left
CACHE_NAME = re.compile(r"^[0-9a-f]{64}\.json$")
CACHE_LIMIT = 65536         # bytes read from one cache file at most

AGENT_REVIEW_WORKFLOW = "partsfoundry/crate-workflows/.github/workflows/agent-review.yml"
WORKFLOW_DIR = ".github/workflows"
REPORT_PERMISSIONS = ("statuses", "checks")
CHECK_PERMISSIONS = {"contents": "read"}
BRANCH_PAGE = 100
CHECK_LIMIT = 60

_HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
_KEY = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_./-]*):(?= |$)")
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\ufeff]")
_DOUBLE_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
_SINGLE_QUOTED = re.compile(r"'(?:[^']|'')*'")
_CANONICAL_USES = re.compile(re.escape(AGENT_REVIEW_WORKFLOW) + r"@[0-9a-f]{40}")
_TREE_MODES = ("04" + "0000", "4" + "0000")
_BLOB_MODES = ("10" + "0644", "10" + "0755")


class ConfigError(Exception):
    """A usage or configuration fault: the caller exits 2."""


class MintError(Exception):
    """GitHub refused, or granted something other than asked: the caller exits 1."""


class CacheError(ConfigError):
    """A cache file that cannot be removed. `status` is GitHub's answer to the revocation
    that came first, or `None` when there was none."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class _WorkflowSyntaxError(Exception):
    """A workflow file the screen or reader cannot judge safely, naming its line."""

    def __init__(self, line, reason):
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


@dataclass(frozen=True)
class App:
    """One `[apps.<name>]` table: the App's ID and the private key that signs for it."""

    app_id: int
    key_file: str


@dataclass(frozen=True)
class Config:
    """The loaded configuration. `api` is fixed; the selftest replaces it in process."""

    api: str = API
    apps: dict = field(default_factory=dict)
    path: str = ""


@dataclass(frozen=True)
class Token:
    """One minted token and the grant GitHub reported for it. `cached` is false for one minted
    with `cache=False`, whose cache file, if there is one, belongs to another token."""

    value: str
    expires_at: int
    permissions: dict
    repository: str
    app: str
    role: str
    cached: bool = True

    def __repr__(self):
        return (f"Token(value=<hidden>, expires_at={self.expires_at!r}, "
                f"permissions={self.permissions!r}, repository={self.repository!r}, "
                f"app={self.app!r}, role={self.role!r}, cached={self.cached!r})")


def config_path():
    """Where the configuration lives unless a caller names another path."""
    return os.environ.get("INSTALLATION_TOKEN_CONFIG") or os.path.join(
        os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
        "agent_workflow", "installation_token.toml")


def load_config(path=None):
    """Load and check the configuration; raise `ConfigError` naming the problem."""
    if path is None:
        path = config_path()
    try:
        with open(path, "rb") as handle:
            document = tomllib.load(handle)
    except FileNotFoundError:
        raise ConfigError(f"no configuration at {path}")
    except OSError as error:
        raise ConfigError(f"cannot read {path}: {error.strerror or error}")
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: {error}")
    for key in document:
        if key != "apps":
            raise ConfigError(f"{path}: {key}: an unknown top-level key; only apps")
    table = document.get("apps", {})
    if not isinstance(table, dict):
        raise ConfigError(f"{path}: apps: not a table")
    apps = {}
    for name, values in table.items():
        if name not in role_permissions.APPS:
            raise ConfigError(f"{path}: {name}: an unknown App; apps are "
                              f"{', '.join(role_permissions.APPS)}")
        if not isinstance(values, dict):
            raise ConfigError(f"{path}: [apps.{name}]: not a table")
        for key in values:
            if key not in APP_KEYS:
                raise ConfigError(f"{path}: [apps.{name}]: {key}: an unknown key; an App holds "
                                  f"{', '.join(APP_KEYS)}")
        app_id = values.get("app_id")
        if not isinstance(app_id, int) or isinstance(app_id, bool) or app_id <= 0:
            raise ConfigError(f"{path}: [apps.{name}]: app_id: not a positive integer")
        key_file = values.get("key_file")
        if not isinstance(key_file, str):
            raise ConfigError(f"{path}: [apps.{name}]: key_file: not a string")
        expanded = os.path.expanduser(key_file)
        if not os.path.isabs(expanded):
            raise ConfigError(f"{path}: [apps.{name}]: key_file: {key_file!r} is not absolute")
        apps[name] = App(app_id=app_id, key_file=expanded)
    return Config(api=API, apps=apps, path=path)


def inside_git_work_tree(path):
    """Whether the directory holding `path`, up to `/`, holds a `.git` entry."""
    resolved = os.path.abspath(path)
    directory = resolved if os.path.isdir(resolved) else os.path.dirname(resolved)
    while True:
        if os.path.exists(os.path.join(directory, ".git")):
            return True
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent


def open_key_file(path):
    """Open the key file, check the open file, and return its descriptor; else `ConfigError`."""
    resolved = os.path.realpath(path)
    try:
        key_fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        if error.errno == errno.ENOENT:
            raise ConfigError(f"{path}: no key file")
        raise ConfigError(f"{path}: cannot open the key file")
    try:
        status = os.fstat(key_fd)
        if not stat.S_ISREG(status.st_mode):
            raise ConfigError(f"{path}: not a regular file")
        if status.st_mode & 0o077:
            raise ConfigError(f"{path}: mode {oct(status.st_mode & 0o777)}; group or others can "
                              f"read it, and the key must be mode 0600")
        if status.st_uid != os.getuid():
            raise ConfigError(f"{path}: not owned by the current user")
        if inside_git_work_tree(resolved):
            raise ConfigError(f"{path}: inside a git work tree; the key belongs outside every "
                              f"checkout")
    except BaseException:
        os.close(key_fd)
        raise
    return key_fd


def _encode(part):
    """One compact base64url part, unpadded, of a JWT."""
    text = json.dumps(part, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(text).rstrip(b"=").decode()


def app_jwt(app_id, key_fd, now):
    """A signed RS256 JWT for the App: `iat` 60 seconds back, `exp` 540 seconds ahead."""
    signing_input = _encode({"alg": "RS256", "typ": "JWT"}) + "." + _encode(
        {"iat": int(now) - 60, "exp": int(now) + 540, "iss": str(app_id)})
    result = subprocess.run(["openssl", "dgst", "-sha256", "-sign", f"/dev/fd/{key_fd}"],
                            input=signing_input.encode(), capture_output=True,
                            pass_fds=(key_fd,))
    if result.returncode != 0:
        raise MintError("openssl could not sign with the key file")
    signature = base64.urlsafe_b64encode(result.stdout).rstrip(b"=").decode()
    return signing_input + "." + signature


def requested(role, workflows):
    """The permissions to ask for: the row's, plus `workflows: write` on request."""
    if not role.token:
        raise ConfigError(f"role {role.name!r} mints no token")
    if workflows and not role.workflows_on_request:
        raise ConfigError(f"role {role.name!r} does not take workflows_on_request")
    permissions = dict(role.permissions)
    if workflows:
        permissions["workflows"] = "write"
    return permissions


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: it would resend the Authorization header wherever it points."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise MintError(f"GitHub answered {code} with a redirect, which is refused")


def _opener():
    """The opener every request uses: no proxy from the environment, no redirect followed."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _RefuseRedirects())


def _request(opener, method, url, *, jwt=None, token=None, body=None):
    """One request, returning its status and raw body. A 3xx, a network fault or a malformed or
    cut-off answer is a `MintError`."""
    data = None
    if body is not None:
        data = json.dumps(body).encode()
    message = urllib.request.Request(url, data=data, method=method)
    message.add_header("Accept", "application/vnd.github+json")
    message.add_header("X-GitHub-Api-Version", "2022-11-28")
    message.add_header("User-Agent", USER_AGENT)
    if jwt is not None:
        message.add_header("Authorization", "Bearer " + jwt)
    elif token is not None:
        message.add_header("Authorization", "Bearer " + token)
    if data is not None:
        message.add_header("Content-Type", "application/json")
    try:
        try:
            with opener.open(message, timeout=TIMEOUT) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            status = error.code
            if 300 <= status < 400:
                raise MintError(f"GitHub answered {status}, which is refused")
            return status, error.read()
    except http.client.HTTPException as error:
        # The exception's text can be the line the server sent, so only its name is reported.
        raise MintError(f"the request to GitHub failed: {type(error).__name__}") from None
    except OSError as error:
        raise MintError(f"the request to GitHub failed: {error}")


def _json(raw):
    """The body as JSON, or None when it is not one."""
    try:
        return json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def _status_message(what, status, raw):
    """A message naming the HTTP status and GitHub's message when the body carries one."""
    body = _json(raw)
    text = f"{what} answered HTTP {status}"
    if isinstance(body, dict) and isinstance(body.get("message"), str) and body["message"]:
        text += f": {body['message']}"
    return text


def _check_repository(repository):
    """Refuse a repository that is not a plain `owner/name`."""
    if not isinstance(repository, str) or not REPOSITORY.fullmatch(repository):
        raise ConfigError(f"repository {repository!r} is not owner/name")
    if repository.split("/", 1)[1] in (".", ".."):
        raise ConfigError(f"repository {repository!r} names no repository")


def _grant_differences(body, permissions, repository, now):
    """Every difference between the grant and the request, by key and level. Never raises."""
    try:
        return _differences(body, permissions, repository, now)
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        return [f"body: the response could not be checked ({type(error).__name__})"]


def _differences(body, permissions, repository, now):
    if not isinstance(body, dict):
        return ["body: not a JSON object"]
    differences = []
    token = body.get("token")
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        differences.append("token: missing, or not a header-safe value")
    reported = body.get("permissions")
    if not isinstance(reported, dict):
        differences.append("permissions: missing or not a table")
    elif not all(isinstance(key, str) and isinstance(value, str)
                 for key, value in reported.items()):
        differences.append("permissions: a key or a level is not a string")
    elif reported != permissions and reported != {**permissions, "metadata": "read"}:
        with_metadata = {**permissions, "metadata": "read"}
        differences.append(f"permissions: {reported!r} is not {permissions!r} or "
                           f"{with_metadata!r}")
    repositories = body.get("repositories")
    if not isinstance(repositories, list):
        differences.append("repositories: missing or not a list")
    elif len(repositories) != 1:
        differences.append(f"repositories: {len(repositories)} entries, not one")
    elif not isinstance(repositories[0], dict):
        differences.append("repositories.0: not an object")
    else:
        full_name = repositories[0].get("full_name")
        if not isinstance(full_name, str):
            differences.append("repositories.0.full_name: missing or not a string")
        elif full_name.lower() != repository.lower():
            differences.append(f"repositories.0.full_name: {full_name!r} is not {repository!r}")
    expires_at = body.get("expires_at")
    if not isinstance(expires_at, str):
        differences.append("expires_at: missing or not a string")
    else:
        try:
            moment = datetime.datetime.fromisoformat(expires_at)
        except ValueError:
            differences.append(f"expires_at: {expires_at!r} is not an ISO 8601 time")
        else:
            if moment.tzinfo is None:
                differences.append("expires_at: no UTC offset")
            else:
                seconds = moment.timestamp()
                if seconds <= now:
                    differences.append("expires_at: not after the mint")
                elif seconds - now > 3700:
                    differences.append(f"expires_at: {int(seconds - now)} seconds after the "
                                       f"mint, more than 3700")
    return differences


def _indent(line):
    """The number of leading spaces of `line`."""
    return len(line) - len(line.lstrip(" "))


def _blank_or_comment(line):
    """Whether `line` is blank or a comment."""
    stripped = line.lstrip(" ")
    return stripped == "" or stripped.startswith("#")


def _clean_tail(tail):
    """Whether `tail` is only spaces, or spaces and a `#` comment, to the end."""
    if tail.strip(" ") == "":
        return True
    return tail.startswith(" ") and tail.lstrip(" ").startswith("#")


def _key_at(line, col):
    """The `(key, value)` of a key line at column `col`, or `None`; a comment value is empty."""
    if _indent(line) != col:
        return None
    rest = line[col:]
    match = _KEY.match(rest)
    if not match:
        return None
    raw = rest[match.end():]
    value = raw.lstrip(" ")
    if value.startswith("#"):
        value = ""
    return match.group(1), value


def _scan_flow(value, number):
    """Check one line's flow collection; return the index after its closing bracket."""
    stack = []
    i = 0
    n = len(value)
    node_start = True
    while i < n:
        if node_start:
            while i < n and value[i] == " ":
                i += 1
            if i >= n:
                raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
            if value[i] in "\"'":
                pattern = _DOUBLE_QUOTED if value[i] == '"' else _SINGLE_QUOTED
                match = pattern.match(value, i)
                if not match:
                    raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
                i = match.end()
                while i < n and value[i] == " ":
                    i += 1
                if i >= n or value[i] not in ",]}:":
                    raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
                node_start = False
                continue
            node_start = False
        ch = value[i]
        if ch in "\"'":
            raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
        if ch in "&*!|>%@`?#":
            raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
        if ch in "[{":
            stack.append("]" if ch == "[" else "}")
            i += 1
            node_start = True
            continue
        if ch in "]}":
            if not stack or stack[-1] != ch:
                raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
            stack.pop()
            i += 1
            if not stack:
                return i
            node_start = False
            continue
        if ch == ",":
            i += 1
            node_start = True
            continue
        if ch == ":" and i + 1 < n and value[i + 1] == " ":
            i += 1
            node_start = True
            continue
        i += 1
        node_start = False
    raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")


def _screen_workflow(text):
    """Refuse any workflow line whose YAML the reader could not skip safely; else None."""
    text = text.replace("\r\n", "\n")
    block_column = None
    for number, line in enumerate(text.split("\n"), 1):
        if _CONTROL.search(line):
            raise _WorkflowSyntaxError(number, "the screen refuses a control character")
        if block_column is not None:
            if line.strip(" ") == "" or _indent(line) > block_column:
                continue
            block_column = None
        if line.strip(" ") == "" or line.lstrip(" ").startswith("#"):
            continue
        if line.startswith("---") or line.startswith("..."):
            raise _WorkflowSyntaxError(number, "the screen refuses a document marker")
        indent = _indent(line)
        col = indent
        owner = indent
        while True:
            rest = line[col:]
            if rest.startswith("- "):
                dash_col = col
                col += 1
                while col < len(line) and line[col] == " ":
                    col += 1
                owner = dash_col
                continue
            if rest == "-":
                owner = col
                col = len(line)
            break
        rest = line[col:]
        if rest == "" or rest.startswith("#"):
            continue
        match = _KEY.match(rest)
        if match:
            owner = col
            value = rest[match.end():].lstrip(" ")
        else:
            value = rest
        if value == "" or value.startswith("#"):
            continue
        first = value[0]
        if first in "|>":
            tail = value[1:]
            if tail[:1] in ("+", "-"):
                tail = tail[1:]
            if not _clean_tail(tail):
                raise _WorkflowSyntaxError(number, "the screen refuses a block scalar header")
            block_column = owner
            continue
        if first in "\"'":
            pattern = _DOUBLE_QUOTED if first == '"' else _SINGLE_QUOTED
            match = pattern.match(value)
            if not match or not _clean_tail(value[match.end():]):
                raise _WorkflowSyntaxError(number, "the screen refuses a quoted scalar")
            continue
        if first in "[{":
            end = _scan_flow(value, number)
            if not _clean_tail(value[end:]):
                raise _WorkflowSyntaxError(number, "the screen refuses a flow collection")
            continue
        if first in "]}&*!%@`,":
            raise _WorkflowSyntaxError(number, "the screen refuses a plain scalar")
        if first in "?:-" and (len(value) == 1 or value[1] == " "):
            raise _WorkflowSyntaxError(number, "the screen refuses a plain scalar")
        before = value.split(" #", 1)[0].rstrip(" ")
        if ": " in before or before.endswith(":"):
            raise _WorkflowSyntaxError(number, "the screen refuses a plain scalar")
    return None


def _parse_scalar(value, number):
    """Read one scalar value the reader accepts; refuse block scalars and flow collections."""
    if value[:1] in ("|", ">"):
        raise _WorkflowSyntaxError(number, "a block scalar is refused here")
    if value[:1] in ("[", "{"):
        raise _WorkflowSyntaxError(number, "a flow collection is refused here")
    if value[:1] in ("\"", "'"):
        pattern = _DOUBLE_QUOTED if value[0] == '"' else _SINGLE_QUOTED
        match = pattern.match(value)
        if not match or not _clean_tail(value[match.end():]):
            raise _WorkflowSyntaxError(number, "a malformed quoted scalar")
        inner = match.group(0)[1:-1]
        if value[0] == "'":
            return inner.replace("''", "'")
        out = []
        i = 0
        while i < len(inner):
            ch = inner[i]
            if ch == "\\":
                i += 1
                if i >= len(inner) or inner[i] not in ('"', "\\"):
                    raise _WorkflowSyntaxError(number, "an escape in a double-quoted scalar is refused")
                out.append(inner[i])
                i += 1
            else:
                out.append(ch)
                i += 1
        return "".join(out)
    return value.split(" #", 1)[0].strip(" ")


def _read_flow_token(text, pos, number, stop_chars):
    """Read one quoted or plain token of a one-line flow mapping."""
    n = len(text)
    if pos >= n:
        raise _WorkflowSyntaxError(number, "a malformed flow mapping")
    if text[pos] in "\"'":
        pattern = _DOUBLE_QUOTED if text[pos] == '"' else _SINGLE_QUOTED
        match = pattern.match(text, pos)
        if not match:
            raise _WorkflowSyntaxError(number, "a malformed flow mapping")
        token = _parse_scalar(text[pos:match.end()], number)
        return token, match.end()
    if text[pos] in "[{":
        raise _WorkflowSyntaxError(number, "a flow collection is refused here")
    start = pos
    while pos < n and text[pos] not in stop_chars:
        if text[pos] in "[]{}":
            raise _WorkflowSyntaxError(number, "a flow collection is refused here")
        pos += 1
    token = text[start:pos].strip(" ")
    if not token:
        raise _WorkflowSyntaxError(number, "a malformed flow mapping")
    return token, pos


def _parse_flow_mapping(collection, number):
    """Parse a one-line flow mapping of permission keys to levels."""
    if not (collection.startswith("{") and collection.endswith("}")):
        raise _WorkflowSyntaxError(number, "a flow mapping is not a mapping")
    inner = collection[1:-1]
    result = {}
    pos = 0
    n = len(inner)
    while pos < n and inner[pos] == " ":
        pos += 1
    if pos >= n:
        return result
    while True:
        while pos < n and inner[pos] == " ":
            pos += 1
        if pos >= n:
            raise _WorkflowSyntaxError(number, "a malformed flow mapping")
        key, pos = _read_flow_token(inner, pos, number, ":")
        while pos < n and inner[pos] == " ":
            pos += 1
        if pos >= n or inner[pos] != ":":
            raise _WorkflowSyntaxError(number, "a malformed flow mapping")
        pos += 1
        while pos < n and inner[pos] == " ":
            pos += 1
        if pos >= n:
            raise _WorkflowSyntaxError(number, "a malformed flow mapping")
        level, pos = _read_flow_token(inner, pos, number, ",")
        if key in result:
            raise _WorkflowSyntaxError(number, f"duplicate permission {key!r}")
        if level not in ("read", "write", "none"):
            raise _WorkflowSyntaxError(number, f"permission level {level!r} is refused")
        result[key] = level
        while pos < n and inner[pos] == " ":
            pos += 1
        if pos >= n:
            break
        if inner[pos] != ",":
            raise _WorkflowSyntaxError(number, "a malformed flow mapping")
        pos += 1
        while pos < n and inner[pos] == " ":
            pos += 1
        if pos >= n:
            break
    return result


def _parse_permissions_value(value, number):
    """A permissions value written on its own line: {}, read-all, write-all or a flow mapping."""
    if value[:1] in ("[", "{"):
        end = _scan_flow(value, number)
        if not _clean_tail(value[end:]):
            raise _WorkflowSyntaxError(number, "a malformed permissions value")
        return _parse_flow_mapping(value[:end], number)
    text = _parse_scalar(value, number)
    if text == "read-all":
        return {"*": "read"}
    if text == "write-all":
        return {"*": "write"}
    raise _WorkflowSyntaxError(number, "a permissions value is not {}, read-all, write-all or a mapping")


def _parse_block_permissions(lines, i, key_col):
    """A block permissions mapping after line `i`; return (permissions, next index)."""
    perms = {}
    j = i + 1
    entry_col = None
    while j < len(lines):
        line = lines[j]
        if _blank_or_comment(line):
            j += 1
            continue
        ind = _indent(line)
        if ind <= key_col:
            break
        if entry_col is None:
            entry_col = ind
        if ind != entry_col:
            raise _WorkflowSyntaxError(j + 1, "unexpected indentation")
        if line[entry_col:].startswith("- "):
            raise _WorkflowSyntaxError(j + 1, "a permissions entry is not key: value")
        keyval = _key_at(line, entry_col)
        if keyval is None:
            raise _WorkflowSyntaxError(j + 1, "a permissions entry is not key: value")
        key, value = keyval
        if value == "":
            raise _WorkflowSyntaxError(j + 1, "a permissions entry is not key: value")
        if key in perms:
            raise _WorkflowSyntaxError(j + 1, f"duplicate permission {key!r}")
        level = _parse_scalar(value, j + 1)
        if level not in ("read", "write", "none"):
            raise _WorkflowSyntaxError(j + 1, f"permission level {level!r} is refused")
        perms[key] = level
        j += 1
    if not perms:
        raise _WorkflowSyntaxError(i + 1, "permissions: has no value")
    return perms, j


def _skip_key(lines, i, col, has_value):
    """Skip a key's block; return the index of the first line after it."""
    j = i + 1
    while j < len(lines):
        line = lines[j]
        if _blank_or_comment(line):
            j += 1
            continue
        ind = _indent(line)
        if ind > col:
            j += 1
            continue
        if not has_value and ind == col and line[col:].startswith("- "):
            j += 1
            continue
        break
    return j


def _check_no_deeper(lines, i, col):
    """Refuse a scalar line that a following, deeper non-blank, non-comment line continues."""
    j = i + 1
    while j < len(lines):
        line = lines[j]
        if _blank_or_comment(line):
            j += 1
            continue
        if _indent(line) > col:
            raise _WorkflowSyntaxError(j + 1, "a scalar does not end on its own line")
        break


def _parse_with_block(value, following, key_col, key_line):
    """A candidate job's with: value: {} or a block mapping of one-line scalar values."""
    if value != "":
        for offset, line in enumerate(following):
            if not _blank_or_comment(line):
                raise _WorkflowSyntaxError(key_line + 2 + offset, "unexpected indentation")
        if value[:1] in ("[", "|", ">", "\"", "'"):
            raise _WorkflowSyntaxError(key_line + 1, "with: is not {} or a block mapping")
        if value[:1] != "{":
            raise _WorkflowSyntaxError(key_line + 1, "with: is not {} or a block mapping")
        end = _scan_flow(value, key_line + 1)
        if not _clean_tail(value[end:]):
            raise _WorkflowSyntaxError(key_line + 1, "with: is not {} or a block mapping")
        collection = value[:end]
        if collection[1:-1].strip(" ") != "":
            raise _WorkflowSyntaxError(key_line + 1, "with: is not {} or a block mapping")
        return {}
    result = {}
    entry_col = None
    for offset, line in enumerate(following):
        number = key_line + 2 + offset
        if _blank_or_comment(line):
            continue
        ind = _indent(line)
        if ind <= key_col:
            raise _WorkflowSyntaxError(number, "unexpected indentation")
        if entry_col is None:
            entry_col = ind
        if ind != entry_col:
            raise _WorkflowSyntaxError(number, "unexpected indentation")
        if line[entry_col:].startswith("- "):
            raise _WorkflowSyntaxError(number, "a with entry is not key: value")
        keyval = _key_at(line, entry_col)
        if keyval is None:
            raise _WorkflowSyntaxError(number, "a with entry is not key: value")
        key, scalar_text = keyval
        if scalar_text == "":
            raise _WorkflowSyntaxError(number, "a with entry is not key: value")
        if key in result:
            raise _WorkflowSyntaxError(number, f"duplicate with key {key!r}")
        result[key] = _parse_scalar(scalar_text, number)
    if not result:
        raise _WorkflowSyntaxError(key_line + 1, "with: has no value")
    return result


def _parse_job(lines, i, jid_col):
    """Read one job at line `i` (a job id line); return (job, next index)."""
    job = {"name": None, "uses": None, "permissions": None, "with": None, "keys": set()}
    j = i + 1
    jkey_col = None
    with_record = None
    while j < len(lines):
        line = lines[j]
        if _blank_or_comment(line):
            j += 1
            continue
        ind = _indent(line)
        if jkey_col is None:
            if ind <= jid_col:
                return job, j
            jkey_col = ind
        if ind < jkey_col:
            if ind > jid_col:
                raise _WorkflowSyntaxError(j + 1, "unexpected indentation")
            return job, j
        if ind > jkey_col:
            raise _WorkflowSyntaxError(j + 1, "unexpected indentation")
        if line[jkey_col:].startswith("- "):
            raise _WorkflowSyntaxError(j + 1, "a - line where job keys are read")
        keyval = _key_at(line, jkey_col)
        if keyval is None:
            raise _WorkflowSyntaxError(j + 1, "a job key line is not key:")
        key, value = keyval
        if key in job["keys"]:
            raise _WorkflowSyntaxError(j + 1, f"duplicate job key {key!r}")
        job["keys"].add(key)
        if key in ("name", "uses"):
            if value == "":
                raise _WorkflowSyntaxError(j + 1, f"{key} has no value")
            job[key] = _parse_scalar(value, j + 1)
            _check_no_deeper(lines, j, jkey_col)
            j += 1
        elif key == "permissions":
            if value == "":
                job["permissions"], j = _parse_block_permissions(lines, j, jkey_col)
            else:
                job["permissions"] = _parse_permissions_value(value, j + 1)
                _check_no_deeper(lines, j, jkey_col)
                j += 1
        elif key == "with":
            end = _skip_key(lines, j, jkey_col, value != "")
            with_record = (j, value, lines[j + 1:end])
            j = end
        else:
            j = _skip_key(lines, j, jkey_col, value != "")
    if job["uses"] is not None and _is_agent_review_uses(job["uses"]) and with_record is not None:
        key_line, value, following = with_record
        job["with"] = _parse_with_block(value, following, jkey_col, key_line)
    return job, j


def _parse_jobs(lines, i, jobs_col):
    """Read the jobs block after line `i`; return (jobs, next index)."""
    jobs = {}
    j = i + 1
    jid_col = None
    while j < len(lines):
        line = lines[j]
        if _blank_or_comment(line):
            j += 1
            continue
        ind = _indent(line)
        if jid_col is None:
            if ind <= jobs_col:
                raise _WorkflowSyntaxError(j + 1, "jobs: block has no job")
            jid_col = ind
        if ind < jid_col:
            if ind > jobs_col:
                raise _WorkflowSyntaxError(j + 1, "unexpected indentation")
            break
        if ind > jid_col:
            raise _WorkflowSyntaxError(j + 1, "unexpected indentation")
        if line[jid_col:].startswith("- "):
            raise _WorkflowSyntaxError(j + 1, "a - line where job ids are read")
        keyval = _key_at(line, jid_col)
        if keyval is None:
            raise _WorkflowSyntaxError(j + 1, "a job id line is not id:")
        job_id, value = keyval
        if job_id in jobs:
            raise _WorkflowSyntaxError(j + 1, f"duplicate job id {job_id!r}")
        if value != "":
            raise _WorkflowSyntaxError(j + 1, "a job id line carries a value")
        job, j = _parse_job(lines, j, jid_col)
        jobs[job_id] = job
    if not jobs:
        raise _WorkflowSyntaxError(i + 1, "jobs: block has no job")
    return jobs, j


def _parse_workflow(text):
    """Screen and read one workflow file's permissions and jobs, or raise `_WorkflowSyntaxError`."""
    text = text.replace("\r\n", "\n")
    _screen_workflow(text)
    lines = text.split("\n")
    i = 0
    n = len(lines)
    top_seen = set()
    permissions = None
    jobs = None
    jobs_seen = False
    while i < n:
        line = lines[i]
        if _blank_or_comment(line):
            i += 1
            continue
        if _indent(line) != 0:
            raise _WorkflowSyntaxError(i + 1, "unexpected indentation")
        if line.startswith("- "):
            raise _WorkflowSyntaxError(i + 1, "a - line where keys are read")
        keyval = _key_at(line, 0)
        if keyval is None:
            raise _WorkflowSyntaxError(i + 1, "the line is not a key")
        key, value = keyval
        if key in top_seen:
            raise _WorkflowSyntaxError(i + 1, f"duplicate key {key!r}")
        top_seen.add(key)
        if key == "permissions":
            if value == "":
                permissions, i = _parse_block_permissions(lines, i, 0)
            else:
                permissions = _parse_permissions_value(value, i + 1)
                _check_no_deeper(lines, i, 0)
                i += 1
        elif key == "jobs":
            if value != "":
                raise _WorkflowSyntaxError(i + 1, "jobs: carries a value")
            jobs, i = _parse_jobs(lines, i, 0)
            jobs_seen = True
        else:
            i = _skip_key(lines, i, 0, value != "")
    if not jobs_seen:
        raise _WorkflowSyntaxError(len(lines), "the file has no jobs key")
    return {"permissions": permissions, "jobs": jobs}


def _effective_permissions(workflow, job):
    """The job's permissions when it has one, else the workflow's; None when neither names any."""
    if job.get("permissions") is not None:
        return job["permissions"]
    return workflow.get("permissions")


def _report_writes(permissions):
    """The write grants the rule refuses, in the order statuses, checks, write-all."""
    if not isinstance(permissions, dict):
        return []
    reasons = []
    for key in REPORT_PERMISSIONS:
        if permissions.get(key) == "write":
            reasons.append(f"{key}: write")
    if permissions.get("*") == "write":
        reasons.append("write-all")
    return reasons


def _is_agent_review_uses(uses):
    """Whether `uses` names a workflow file `agent-review.yml`."""
    if not isinstance(uses, str):
        return False
    ref = uses.split("@", 1)[0]
    return (ref == "./.github/workflows/agent-review.yml"
            or ref.endswith("/.github/workflows/agent-review.yml"))


def _is_canonical_uses(uses):
    """Whether `uses` is the shared agent review workflow pinned to 40 lowercase hex."""
    return isinstance(uses, str) and _CANONICAL_USES.fullmatch(uses) is not None


def _job_snapshot(workflow, job):
    """A job's `uses`, its parsed `with` mapping (or absent), and its effective permissions."""
    return (job.get("uses"), job.get("with"), _effective_permissions(workflow, job))


def _workflow_error(branch, path, reason):
    """The refusal message for a branch's workflow file."""
    return f"the workflow check refuses branch {branch!r}, file {path!r}: {reason}"


def _branch_path_error(branch, path, reason):
    """The refusal message for a branch's path."""
    return f"the workflow check refuses branch {branch!r}, path {path!r}: {reason}"


def _name_refusal(job_id, name):
    """The refusal reason for a job's check name, or None."""
    collapsed = " ".join(name.split()).casefold()
    if collapsed == "agent review":
        return f"job {job_id!r} is named agent review"
    if "${{" not in name:
        return None
    if "github." in name or "inputs." in name:
        return f"job {job_id!r} has a name a pull request can change"
    pieces = []
    i = 0
    while i < len(name):
        start = name.find("${{", i)
        if start == -1:
            pieces.append(name[i:])
            break
        pieces.append(name[i:start])
        j = start + 3
        in_quote = False
        end = None
        while j < len(name):
            ch = name[j]
            if in_quote:
                if ch == "'":
                    if j + 1 < len(name) and name[j + 1] == "'":
                        j += 2
                        continue
                    in_quote = False
                j += 1
                continue
            if ch == "'":
                in_quote = True
                j += 1
                continue
            if ch == "}" and j + 1 < len(name) and name[j + 1] == "}":
                end = j + 2
                break
            j += 1
        if end is None:
            return f"job {job_id!r} has a name a pull request can change"
        pieces.append("\x00")
        i = end
    raw = " ".join("".join(pieces).split()).casefold()
    pattern = ".*".join(re.escape(part) for part in raw.split("\x00"))
    if re.fullmatch(pattern, "agent review"):
        return f"job {job_id!r} has a name a pull request can change"
    return None


def _canonical_job(default_branch, files):
    """The default branch's canonical agent review snapshot, or None; else a refusal."""
    candidates = []
    for path in sorted(files):
        workflow = files[path]
        for job_id, job in workflow["jobs"].items():
            uses = job.get("uses")
            if uses is not None and _is_agent_review_uses(uses):
                candidates.append((path, job_id, workflow, job))
    if not candidates:
        return None
    if len(candidates) > 1:
        raise MintError(_workflow_error(default_branch, candidates[1][0],
                                        "another version of the agent review job"))
    path, job_id, workflow, job = candidates[0]
    canonical = (_is_canonical_uses(job.get("uses"))
                 and set(job["keys"]) <= {"uses", "with", "permissions"}
                 and _effective_permissions(workflow, job) is not None)
    if not canonical:
        raise MintError(_workflow_error(default_branch, path,
                                        "another version of the agent review job"))
    return _job_snapshot(workflow, job)


def _check_branch(branch, files, canonical, is_default):
    """Evaluate every job of every workflow file on one branch; raise on the first refusal."""
    for path in sorted(files):
        workflow = files[path]
        for job_id, job in workflow["jobs"].items():
            effective = _effective_permissions(workflow, job)
            if effective is None:
                raise MintError(_workflow_error(branch, path,
                                                f"job {job_id!r} names no permissions"))
            name = job.get("name") if job.get("name") is not None else job_id
            reason = _name_refusal(job_id, name)
            if reason:
                raise MintError(_workflow_error(branch, path, reason))
            uses = job.get("uses")
            if uses is not None and _is_agent_review_uses(uses):
                if set(job["keys"]) - {"uses", "with", "permissions"}:
                    raise MintError(_workflow_error(branch, path,
                                                    "another version of the agent review job"))
                if canonical is None or _job_snapshot(workflow, job) != canonical:
                    raise MintError(_workflow_error(branch, path,
                                                    "another version of the agent review job"))
                continue
            reasons = _report_writes(effective)
            if reasons:
                raise MintError(_workflow_error(
                    branch, path, f"job {job_id!r} grants " + ", ".join(reasons)))


def _read_json(client, config, token, path, what, guard=None):
    """One GET with the read token; return its JSON body, or raise `MintError` naming `what`."""
    if guard is not None:
        guard()
    status, raw = _request(client, "GET", f"{config.api}{path}", token=token)
    if status != 200:
        raise MintError(_status_message(what, status, raw))
    body = _json(raw)
    if body is None:
        raise MintError(f"{what} returned a malformed answer")
    return body


def _read_tree(client, config, token, repository, sha, branch, path, trees=None, guard=None):
    """Read one git tree, cached by SHA within a check; return its entries."""
    if trees is not None and sha in trees:
        return trees[sha]
    what = f"the workflow check reading branch {branch!r}"
    if path:
        what += f", path {path!r}"
    body = _read_json(client, config, token, f"/repos/{repository}/git/trees/{sha}",
                      what, guard=guard)
    if (not isinstance(body, dict) or not isinstance(body.get("tree"), list)
            or not isinstance(body.get("truncated"), bool)):
        raise MintError(f"{what} returned a malformed tree")
    if body["truncated"]:
        raise MintError(f"{what}: the tree is truncated")
    entries = []
    for entry in body["tree"]:
        if (not isinstance(entry, dict)
                or not isinstance(entry.get("path"), str)
                or not isinstance(entry.get("type"), str)
                or not isinstance(entry.get("mode"), str)
                or not isinstance(entry.get("sha"), str)
                or not _HEX40.fullmatch(entry["sha"])):
            raise MintError(f"{what} returned a malformed tree entry")
        entries.append(entry)
    if trees is not None:
        trees[sha] = entries
    return entries


def _branch_workflows(client, config, token, repository, branch, sha, blobs, trees=None, guard=None):
    """Read and parse every workflow file on one branch; return {path: parsed workflow}."""
    root = _read_tree(client, config, token, repository, sha, branch, "", trees=trees, guard=guard)
    github = next((entry for entry in root if entry["path"] == ".github"), None)
    if github is None:
        return {}
    if github["type"] != "tree" or github["mode"] not in _TREE_MODES:
        raise MintError(_branch_path_error(branch, ".github", "is not a tree"))
    github_tree = _read_tree(client, config, token, repository, github["sha"], branch,
                             ".github", trees=trees, guard=guard)
    workflows = next((entry for entry in github_tree
                      if entry["path"] in ("workflows", ".github/workflows")), None)
    if workflows is None:
        return {}
    if workflows["type"] != "tree" or workflows["mode"] not in _TREE_MODES:
        raise MintError(_branch_path_error(branch, WORKFLOW_DIR, "is not a tree"))
    workflows_tree = _read_tree(client, config, token, repository, workflows["sha"], branch,
                                WORKFLOW_DIR, trees=trees, guard=guard)
    files = {}
    for entry in workflows_tree:
        path = entry["path"]
        if "/" in path or not path.lower().endswith((".yml", ".yaml")):
            continue
        full_path = f"{WORKFLOW_DIR}/{path}"
        if entry["type"] != "blob" or entry["mode"] not in _BLOB_MODES:
            raise MintError(_workflow_error(branch, full_path,
                                            "not a blob with mode 100644 or 100755"))
        blob_sha = entry["sha"]
        if blob_sha in blobs:
            text = blobs[blob_sha]
        else:
            what = f"the workflow check reading branch {branch!r}, path {full_path!r}"
            body = _read_json(client, config, token,
                              f"/repos/{repository}/git/blobs/{blob_sha}", what, guard=guard)
            if (not isinstance(body, dict) or body.get("encoding") != "base64"
                    or not isinstance(body.get("content"), str)):
                raise MintError(_workflow_error(branch, full_path, "the blob is not base64"))
            try:
                raw = base64.b64decode("".join(body["content"].split()), validate=True)
            except (binascii.Error, ValueError):
                raise MintError(_workflow_error(branch, full_path, "the blob is not base64"))
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise MintError(_workflow_error(branch, full_path, "the file is not UTF-8"))
            blobs[blob_sha] = text
        try:
            files[full_path] = _parse_workflow(text)
        except _WorkflowSyntaxError as error:
            raise MintError(_workflow_error(branch, full_path, str(error)))
    return files


def _mint_access_token(client, config, installation, jwt, repository, permissions, now, what):
    """POST one access token request, check its grant, and revoke it on any difference."""
    name = repository.split("/", 1)[1]
    status, raw = _request(
        client, "POST", f"{config.api}/app/installations/{installation}/access_tokens",
        jwt=jwt, body={"repositories": [name], "permissions": permissions})
    if not 200 <= status < 300:
        raise MintError(_status_message(what, status, raw))
    body = _json(raw)
    differences = _grant_differences(body, permissions, repository, now)
    if differences:
        note = "not revoked: there was no token to revoke"
        value = body.get("token") if isinstance(body, dict) else None
        if isinstance(value, str) and TOKEN.fullmatch(value):
            try:
                revoke_status, _raw = _request(client, "DELETE",
                                              f"{config.api}/installation/token", token=value)
            except MintError:
                note = "the revocation request failed"
            else:
                note = f"revocation answered {revoke_status}"
        elif isinstance(value, str) and value:
            note = "not revoked: the token is not a header-safe value"
        raise MintError("; ".join(differences) + "; " + note)
    expires = int(datetime.datetime.fromisoformat(body["expires_at"]).timestamp())
    return body["token"], expires, dict(body["permissions"])


def _workflow_check(client, config, installation, repository, now, jwt):
    """Read every branch's workflow files with a read-only token and refuse a writing role."""
    token, _expires, _permissions = _mint_access_token(
        client, config, installation, jwt, repository, CHECK_PERMISSIONS, now,
        "the workflow check's token mint")
    failure = None
    try:
        start = time.monotonic()
        state = {"branch": None}

        def guard():
            if time.monotonic() - start >= CHECK_LIMIT:
                raise MintError(
                    f"the workflow check on {repository} passed its {CHECK_LIMIT}-second "
                    f"limit at branch {state['branch']!r}")

        body = _read_json(client, config, token, f"/repos/{repository}",
                          f"the repository read for {repository}", guard=guard)
        if not isinstance(body, dict):
            raise MintError(f"the workflow check refuses {repository}: "
                            f"the repository read is not an object")
        default_branch = body.get("default_branch")
        if not isinstance(default_branch, str) or not default_branch:
            raise MintError(f"the workflow check refuses {repository}: "
                            f"the repository read named no default branch")
        branches = []
        seen = set()
        page = 1
        while True:
            body = _read_json(
                client, config, token,
                f"/repos/{repository}/branches?per_page={BRANCH_PAGE}&page={page}",
                f"the branch list for {repository}", guard=guard)
            if not isinstance(body, list):
                raise MintError(f"the workflow check refuses {repository}: "
                                f"the branch list is not a list")
            for entry in body:
                name = entry.get("name") if isinstance(entry, dict) else None
                commit = entry.get("commit") if isinstance(entry, dict) else None
                sha = commit.get("sha") if isinstance(commit, dict) else None
                if (not isinstance(name, str) or not name
                        or not isinstance(sha, str) or not _HEX40.fullmatch(sha)):
                    raise MintError(f"the workflow check refuses {repository}: "
                                    f"a branch entry is malformed")
                if name in seen:
                    raise MintError(f"the workflow check refuses {repository}: "
                                    f"branch {name!r} is listed twice")
                seen.add(name)
                branches.append((name, sha))
            if len(body) < BRANCH_PAGE:
                break
            page += 1
        if default_branch not in seen:
            raise MintError(f"the workflow check refuses {repository}: "
                            f"the default branch {default_branch!r} is not listed")
        branch_map = dict(branches)
        blobs = {}
        trees = {}
        state["branch"] = default_branch
        default_files = _branch_workflows(
            client, config, token, repository, default_branch, branch_map[default_branch],
            blobs, trees=trees, guard=guard)
        canonical = _canonical_job(default_branch, default_files)
        _check_branch(default_branch, default_files, canonical, True)
        for name, sha in branches:
            if name == default_branch:
                continue
            state["branch"] = name
            files = _branch_workflows(client, config, token, repository, name, sha,
                                      blobs, trees=trees, guard=guard)
            _check_branch(name, files, canonical, False)
    except BaseException as error:
        failure = error
    revoke_failure = None
    try:
        status, raw = _request(client, "DELETE", f"{config.api}/installation/token",
                               token=token)
        if status != 204:
            revoke_failure = MintError(_status_message(
                "the workflow check's token revocation", status, raw))
    except MintError as error:
        revoke_failure = error
    if failure is not None:
        raise failure
    if revoke_failure is not None:
        raise revoke_failure


def load_roles():
    """The role table as `Role` objects, or `ConfigError` when the table is not clean."""
    try:
        return role_permissions.load()
    except ValueError as error:
        raise ConfigError("the role table is not clean: "
                          + "; ".join(str(error).splitlines()))


def _row(role_name, roles=None):
    """The role's row; an unknown role and a row with no token are `ConfigError`."""
    if roles is None:
        roles = load_roles()
    role = roles.get(role_name)
    if role is None:
        raise ConfigError(f"no role {role_name!r} in the table")
    if not role.token:
        raise ConfigError(f"role {role_name!r} mints no token")
    return role


def _app_key(role, config):
    """The App that mints the row's token, the configuration, and its open key."""
    if config is None:
        config = load_config()
    app = config.apps.get(role.app)
    if app is None:
        raise ConfigError(f"no [apps.{role.app}] in {config.path}")
    return app, config, open_key_file(app.key_file)


def cache_directory():
    """The token cache's directory: `<base>/agent_workflow/installation_token`."""
    base = os.environ.get("XDG_CACHE_HOME")
    if not base or not os.path.isabs(base):
        base = os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "agent_workflow", "installation_token")


def cache_file_name(app, role, repository, workflows):
    """The cache file's name: a digest of everything a cached token is good for."""
    text = f"{app}\n{role}\n{repository.lower()}\n{'workflows' if workflows else 'plain'}"
    return hashlib.sha256(text.encode()).hexdigest() + ".json"


def _open_cache_directory(create):
    """The cache directory's descriptor after its checks, or `None` when it is absent."""
    path = cache_directory()
    if not os.path.isabs(path):
        raise ConfigError(f"{path}: the token cache directory is not an absolute path")
    if inside_git_work_tree(path):
        raise ConfigError(f"{path}: the token cache directory is inside a git work tree; "
                          f"the cache belongs outside every checkout")
    if create:
        try:
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
            try:
                os.mkdir(path, 0o700)
            except FileExistsError:
                pass
            else:
                os.chmod(path, 0o700)
        except OSError:
            raise ConfigError(f"{path}: the token cache directory cannot be opened")
    elif not os.path.lexists(path):
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise ConfigError(f"{path}: the token cache directory cannot be opened")
    try:
        status = os.fstat(fd)
        if not stat.S_ISDIR(status.st_mode):
            raise ConfigError(f"{path}: the token cache directory is not a directory")
        if status.st_uid != os.getuid():
            raise ConfigError(f"{path}: the token cache directory is owned by another user")
        if status.st_mode & 0o077:
            raise ConfigError(f"{path}: the token cache directory has mode "
                              f"{oct(status.st_mode & 0o777)}; it must be 0700")
    except BaseException:
        os.close(fd)
        raise
    return fd


def _read_cached(dir_fd, name, app, app_id, role, repository, workflows, permissions, now):
    """The cached token when the file passes every check; else `None`. Never raises."""
    fd = None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode):
            return None
        if status.st_uid != os.getuid():
            return None
        if status.st_mode & 0o777 != 0o600:
            return None
        raw = b""
        while len(raw) <= CACHE_LIMIT:
            chunk = os.read(fd, CACHE_LIMIT + 1 - len(raw))
            if not chunk:
                break
            raw += chunk
        if len(raw) > CACHE_LIMIT:
            return None
        entry = json.loads(raw.decode("utf-8"))
        if not isinstance(entry, dict):
            return None
        if set(entry) != {"app", "app_id", "role", "repository", "workflows", "value",
                          "expires_at", "permissions"}:
            return None
        if entry["app"] != app:
            return None
        if not isinstance(entry["app_id"], int) or isinstance(entry["app_id"], bool):
            return None
        if entry["app_id"] != app_id:
            return None
        if entry["role"] != role:
            return None
        if entry["repository"] != repository.lower():
            return None
        if entry["workflows"] is not workflows:
            return None
        value = entry["value"]
        if not isinstance(value, str) or not TOKEN.fullmatch(value):
            return None
        expires_at = entry["expires_at"]
        if not isinstance(expires_at, int) or isinstance(expires_at, bool):
            return None
        if not now + CACHE_MARGIN < expires_at <= now + 3700:
            return None
        cached_permissions = entry["permissions"]
        if not (cached_permissions == permissions
                or cached_permissions == {**permissions, "metadata": "read"}):
            return None
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    return Token(value=value, expires_at=expires_at, permissions=dict(cached_permissions),
                 repository=repository, app=app, role=role)


def _write_cached(dir_fd, name, token, app_id, workflows):
    """Write one cache file; a failure leaves the token uncached and is ignored."""
    tmp = f".tmp-{secrets.token_hex(8)}"
    fd = None
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                     dir_fd=dir_fd)
        os.fchmod(fd, 0o600)
        data = json.dumps({
            "app": token.app,
            "app_id": app_id,
            "role": token.role,
            "repository": token.repository.lower(),
            "workflows": workflows,
            "value": token.value,
            "expires_at": token.expires_at,
            "permissions": token.permissions,
        }, sort_keys=True).encode()
        while data:
            written = os.write(fd, data)
            data = data[written:]
        os.close(fd)
        fd = None
        os.replace(tmp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except OSError:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.unlink(tmp, dir_fd=dir_fd)
        except OSError:
            pass


def forget(role_name, repository, workflows=False, roles=None):
    """Remove the cache file for one role, repository and workflows flag."""
    _check_repository(repository)
    role = _row(role_name, roles)
    fd = _open_cache_directory(create=False)
    if fd is None:
        return
    name = cache_file_name(role.app, role_name, repository, workflows)
    try:
        os.unlink(name, dir_fd=fd)
    except FileNotFoundError:
        pass
    except OSError as error:
        raise CacheError(f"{name}: the cache file cannot be removed: {error.strerror}") from None
    finally:
        os.close(fd)


def revoke(token, config=None, roles=None):
    """Ask GitHub to revoke `token`, then remove its cache file; return GitHub's status.

    204 means revoked. A value that is not header-safe is never sent and raises `MintError`, as
    does a network fault, a malformed answer or a redirect. The cache file is removed in every case,
    unless the token was minted with `cache=False`; then the cache is left alone. When the request
    failed, its `MintError` is raised even if the removal failed too. When only the removal failed,
    `CacheError` carries GitHub's status. `roles` replaces the role table for the selftest in
    process only.
    """
    api = (config or Config()).api
    failure = None
    status = None
    if not isinstance(token.value, str) or not TOKEN.fullmatch(token.value):
        failure = MintError("not revoked: the token is not a header-safe value")
    else:
        try:
            status, _raw = _request(_opener(), "DELETE", f"{api}/installation/token",
                                    token=token.value)
        except MintError as error:
            failure = error
    try:
        if token.cached:
            forget(token.role, token.repository, "workflows" in token.permissions, roles)
    except ConfigError as error:
        if failure is not None:
            raise failure from None
        raise CacheError(f"GitHub answered {status} to the revocation, but the cache file "
                         f"was not removed: {error}", status) from None
    if failure is not None:
        raise failure
    return status


def mint(role_name, repository, workflows=False, config=None, now=None, roles=None, *,
         cache=True):
    """Mint one token for `role_name` on `repository`, or raise `ConfigError`/`MintError`.

    `roles` replaces the role table for the selftest in process only; no flag or environment
    variable reaches it. `cache=False` neither reads nor writes the shared cache. A caller that
    revokes what it mints uses it, since revoking a cached token ends it for every session that
    holds it.
    """
    caller_now = now is not None
    if now is None:
        now = int(time.time())
    _check_repository(repository)
    role = _row(role_name, roles)
    permissions = requested(role, workflows)
    app, config, key_fd = _app_key(role, config)
    dir_fd = None
    try:
        if cache:
            dir_fd = _open_cache_directory(create=True)
            cache_name = cache_file_name(role.app, role_name, repository, workflows)
            cached = _read_cached(dir_fd, cache_name, role.app, app.app_id, role_name,
                                  repository, workflows, permissions, now)
            if cached is not None:
                return cached
        writing = role.permissions.get("contents") == "write"
        jwt = app_jwt(app.app_id, key_fd, now)
        if not writing:
            os.close(key_fd)
            key_fd = None
        client = _opener()
        status, raw = _request(client, "GET",
                              f"{config.api}/repos/{repository}/installation", jwt=jwt)
        if status == 404:
            raise MintError(f"the {role.app} App is not installed on {repository}")
        if not 200 <= status < 300:
            raise MintError(_status_message("the installation lookup", status, raw))
        lookup = _json(raw)
        installation = lookup.get("id") if isinstance(lookup, dict) else None
        if not isinstance(installation, int) or isinstance(installation, bool):
            raise MintError("the installation lookup named no installation id")
        if writing:
            _workflow_check(client, config, installation, repository, now, jwt)
            if not caller_now:
                now = int(time.time())
            jwt = app_jwt(app.app_id, key_fd, now)
            os.close(key_fd)
            key_fd = None
        value, expires, reported = _mint_access_token(
            client, config, installation, jwt, repository, permissions, now,
            "the token mint")
        token = Token(value=value, expires_at=expires, permissions=dict(reported),
                      repository=repository, app=role.app, role=role_name, cached=cache)
        if cache:
            _write_cached(dir_fd, cache_name, token, app.app_id, workflows)
        return token
    finally:
        if key_fd is not None:
            os.close(key_fd)
        if dir_fd is not None:
            os.close(dir_fd)

def identity(role_name, config=None, now=None):
    """The login GitHub shows for the App's tokens: the App's slug followed by `[bot]`."""
    if now is None:
        now = int(time.time())
    role = _row(role_name)
    app, config, key_fd = _app_key(role, config)
    try:
        jwt = app_jwt(app.app_id, key_fd, now)
    finally:
        os.close(key_fd)
    client = _opener()
    status, raw = _request(client, "GET", f"{config.api}/app", jwt=jwt)
    if not 200 <= status < 300:
        raise MintError(_status_message("the App lookup", status, raw))
    body = _json(raw)
    slug = body.get("slug") if isinstance(body, dict) else None
    if not isinstance(slug, str) or not slug:
        raise MintError("the App lookup named no slug")
    return slug + "[bot]"


def required_app_permissions(roles):
    """For each App, the union of its rows' permissions at the highest level any row asks for."""
    required = {}
    for role in roles.values():
        if not role.token:
            continue
        app = role.app
        current = required.setdefault(app, {})
        for permission, level in role.permissions.items():
            if current.get(permission) != "write":
                current[permission] = "write" if level == "write" else "read"
        if role.workflows_on_request:
            current["workflows"] = "write"
    for permissions in required.values():
        permissions["metadata"] = "read"
    return required