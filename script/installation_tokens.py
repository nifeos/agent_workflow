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
which cached token is served; part 3's broker sets its own. The API address is fixed at
`https://api.github.com`, so GitHub Enterprise Server is not supported. The caller chooses the
configuration file (`INSTALLATION_TOKEN_CONFIG`), and so which App ID and which key file are used.
The address is
fixed and proxies are ignored, but
the TLS trust store (`SSL_CERT_FILE`, `SSL_CERT_DIR`) and the `openssl` found on `PATH` still
follow the environment, so a caller who controls the environment and the network can intercept the
JWT. Part 3's broker therefore runs
with its own environment, not the session's, and keeps sessions from naming a configuration that
points at a key they cannot otherwise read: the broker that holds the keys reads its own
configuration, never the session's. GitHub reported `metadata: read` in every narrowed grant
measured on the canary (#190); both shapes are still accepted. The grant check trusts GitHub's
response: it refuses a token whose reported grant is wider than asked, and cannot see a grant
GitHub does not report. The work-tree rule judges the resolved path's name, not the open file, so a
directory renamed between `realpath` and `open` is not seen; the mode and owner rules judge the
open file.
The names are provisional (nifeos/record:design/naming.md).
"""

from __future__ import annotations

import base64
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
    if now is None:
        now = int(time.time())
    _check_repository(repository)
    role = _row(role_name, roles)
    permissions = requested(role, workflows)
    app, config, key_fd = _app_key(role, config)
    dir_fd = None
    try:
        try:
            if cache:
                dir_fd = _open_cache_directory(create=True)
                cache_name = cache_file_name(role.app, role_name, repository, workflows)
                cached = _read_cached(dir_fd, cache_name, role.app, app.app_id, role_name,
                                      repository, workflows, permissions, now)
                if cached is not None:
                    return cached
            jwt = app_jwt(app.app_id, key_fd, now)
        finally:
            os.close(key_fd)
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
        name = repository.split("/", 1)[1]
        status, raw = _request(
            client, "POST", f"{config.api}/app/installations/{installation}/access_tokens",
            jwt=jwt, body={"repositories": [name], "permissions": permissions})
        if not 200 <= status < 300:
            raise MintError(_status_message("the token mint", status, raw))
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
        token = Token(value=body["token"], expires_at=expires,
                      permissions=dict(body["permissions"]), repository=repository,
                      app=role.app, role=role_name, cached=cache)
        if cache:
            _write_cached(dir_fd, cache_name, token, app.app_id, workflows)
        return token
    finally:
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