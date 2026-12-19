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
seconds after it; a JSON body; and a `token` that is a non-empty string of letters, digits and
underscores, the only shape GitHub mints and one safe in an `Authorization` header. Any difference
revokes the token when it is header-safe and raises `MintError` naming what differed.

ERRORS. `ConfigError` is a usage or configuration fault: `script/installation_token` exits 2.
`MintError` is a refusal or a wider grant: it exits 1. A message names the HTTP status and
GitHub's message when there is one, and never a token, a JWT or key material.

BUGS. Until part 3's sandbox, the broker is a guard against accident, not a boundary: a session
running as the same user can read the key file and mint any row. The checks on the key file keep
the key out of every repository and away from other users. Every `token` call mints a fresh token;
#194 adds the cache. The API address is fixed at `https://api.github.com`, so GitHub Enterprise
Server is not supported. The caller chooses the configuration file (`INSTALLATION_TOKEN_CONFIG`),
and so which App ID and which key file are used. The address is fixed and proxies are ignored, but
the TLS trust store (`SSL_CERT_FILE`, `SSL_CERT_DIR`) and the `openssl` found on `PATH` still
follow the environment, so a caller who controls the environment and the network can intercept the
JWT. Part 3's broker therefore runs
with its own environment, not the session's, and keeps sessions from naming a configuration that
points at a key they cannot otherwise read: the broker that holds the keys reads its own
configuration, never the session's. Whether GitHub reports `metadata: read` in a narrowed grant is
unmeasured; both shapes are accepted until #190. The grant check trusts GitHub's response: it
refuses a token whose reported grant is wider than asked, and cannot see a grant GitHub does not
report. The work-tree rule judges the resolved path's name, not the open file, so a directory
renamed between `realpath` and `open` is not seen; the mode and owner rules judge the open file.
The names are provisional (nifeos/record:design/naming.md).
"""

from __future__ import annotations

import base64
import datetime
import errno
import json
import os
import re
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
TOKEN = re.compile(r"^[A-Za-z0-9_]+$")
APP_KEYS = ("app_id", "key_file")


class ConfigError(Exception):
    """A usage or configuration fault: the caller exits 2."""


class MintError(Exception):
    """GitHub refused, or granted something other than asked: the caller exits 1."""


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
    """One minted token and the grant GitHub reported for it."""

    value: str
    expires_at: int
    permissions: dict
    repository: str
    app: str
    role: str

    def __repr__(self):
        return (f"Token(value=<hidden>, expires_at={self.expires_at!r}, "
                f"permissions={self.permissions!r}, repository={self.repository!r}, "
                f"app={self.app!r}, role={self.role!r})")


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
    """One request, returning its status and raw body. A 3xx or a network fault is a `MintError`."""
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
        with opener.open(message, timeout=TIMEOUT) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        status = error.code
        if 300 <= status < 400:
            raise MintError(f"GitHub answered {status}, which is refused")
        return status, error.read()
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


def _row(role_name):
    """The role's row; an unknown role and a row with no token are `ConfigError`."""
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


def mint(role_name, repository, workflows=False, config=None, now=None):
    """Mint one token for `role_name` on `repository`, or raise `ConfigError`/`MintError`."""
    if now is None:
        now = int(time.time())
    _check_repository(repository)
    role = _row(role_name)
    permissions = requested(role, workflows)
    app, config, key_fd = _app_key(role, config)
    try:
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
    return Token(value=body["token"], expires_at=expires,
                 permissions=dict(body["permissions"]), repository=repository,
                 app=role.app, role=role_name)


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