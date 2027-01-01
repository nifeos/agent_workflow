#!/usr/bin/python3 -I
"""Pass a sandboxed session's model calls to its provider, with a credential the session never sees.

    script/sandbox_model.py --selftest
    script/sandbox_model.py serve --log PATH --socket PATH ROUTE [CONFIG]

This is a module: `ModelProxy` listens on a Unix socket outside a sandbox, reads one plain HTTP
request for each connection, and passes it to one fixed provider over verified TLS. `serve` runs it
in a process of its own. `--selftest` checks it.

THE ROUTES. There are three routes, by exact name, and the provider and paths are fixed when the
process starts: `vercel` is `ai-gateway.vercel.sh` on port 443 and admits `/v1/messages` and
`/v1/chat/completions` with the `vercel` row of opencode's store that opencode itself would use;
`claude` is `api.anthropic.com` on port 443 and admits `/v1/messages` and
`/v1/messages/count_tokens`, each alone or with `?beta=true`, with the access token of Claude Code's
login; `gateway` is the address in the host's `opencode.json` and admits `/v1/chat/completions`,
sent to `<path of the address>/chat/completions`, with the key file that the same `opencode.json`
names. Nothing that a client sends changes them. The home directory is the one in the passwd
database, as in `script/sandbox`, so no environment variable moves the store or the login that is
read. `gateway` takes its address and its key from one file, so a wrong file can send only its own
key, never the Vercel key or the login.

THE REQUEST. The proxy speaks plain HTTP on the socket, takes one request for each connection, and
makes its own verified TLS connection. Only a `POST` for one of the exact targets is passed on;
everything else gets 403 and reaches no provider. A request is read, judged and written anew. Only
listed request headers pass; the client's `Authorization` and `x-api-key` are never read or passed.
The proxy sets `Host`, `Authorization`, `Content-Length` and `Accept-Encoding: identity` itself. A
`Transfer-Encoding`, a missing or repeated `Content-Length`, a length over `BODY_LIMIT` or a short
body is refused. The body is not read, so a provider feature that fetches an address on its own can
send out what a session can read.

THE ANSWER. Only listed answer headers pass back, and the body passes unchanged, so
`content-encoding` is listed: a provider can compress although it was asked not to. A status below
200, a 3xx, or an answer with neither a length nor chunks is a 502. A 204 gets no length and no
chunks, also when a provider names chunks, and no chunk is sent. A chunked answer gets each piece as
one chunk and a closing chunk only when it ended whole; otherwise the outcome is `forwarded <status>
broken`, so a client can tell a cut answer from a complete one.

THE CREDENTIAL. It is read again for each request, so a refresh by a Claude Code session on the host
reaches a running proxy. It is in no argument, environment variable, log line or message of the
proxy. The proxy does not refresh the login: two holders of one refresh token would end each other's
login, and an expired login gives a 502 that says so in the log. The credential is read from the
passwd home's opencode store, the passwd home's Claude Code login, or the key file that the host's
`opencode.json` names, as THE ROUTES says.

SERVE. `serve` holds the matching credential outside the sandbox. It makes itself undumpable, sets
its core limit to 0 and sets its address-space limit to `MEMORY_LIMIT` (3 GiB) before it starts the
proxy, writes `ready` to standard output, reads its standard input to the end and stops the proxy.
The launcher holds the other end of that pipe, which the kernel closes however the launcher ends,
by `SIGKILL` too. There is nothing to revoke, so, unlike the broker of `script/sandbox_token.py`,
a signal may end it: the session then loses its model and nothing else.

THE LOG. One line for each request: `<YYYY-MM-DDTHH:MM:SSZ> <method> <path> <outcome>`. The path has
no query, and is `-` unless it matches `/[A-Za-z0-9/_.-]{0,200}`. The method is `-` when the first
line did not match. The log never holds a header or a body. A log that cannot be written stops
nothing.

EXITS. `--selftest`: 0 when every case passes, 1 otherwise. `serve`: 0 when its standard input ends,
and 3 when it did not start; it prints `sandbox model: did not start (<reason>)` on standard error.
Any other use prints the synopsis and exits 2.

BUGS. Every process of the session can make model calls on the account, with any model the
credential allows and with no limit on spending. The body is not read: some features of a provider
make the provider itself fetch an address (an image or document by URL, a web tool, a remote tool
server, or a key of the session's own account in the request), so a session can use one to send out
what it can read. An answer is not searched for the credential. An expired login is not refreshed,
and a login given only by `CLAUDE_CODE_OAUTH_TOKEN` is not found. opencode's
store is its own, and a new version can change it. Reading it can leave SQLite's `-wal` and `-shm`
files beside it. A chunked request is refused, and so is an answer with neither a length nor chunks,
which a gateway of a host might give. A client that leaves is noticed only when the provider next
sends something. A session can make the proxy hold `CONNECTION_LIMIT` bodies of `BODY_LIMIT` at
once, up to `MEMORY_LIMIT`, and over the limit a request can end with no answer and no log line.
Measured on 2027-01-01 (UTC) on route `vercel`: a request body of `32 * 1024 * 1024 - 1024` bytes
for a nonexistent model reached the provider and the log held `forwarded 404`, so the provider read
the body and answered. A request still running when the proxy ends may have no log line. A log
grows and nothing trims it. `serve` takes the trust store from its environment
(`SSL_CERT_FILE`), so a launcher that a session starts must give it one of its own. `serve` runs on
Linux alone, because of `prctl`.

Name: provisional, minted 2026-12-28 (UTC) by lane/773-model-proxy (#773).
"""

import collections
import contextlib
import dataclasses
import http.client
import json
import math
import os
import pwd
import re
import resource
import select
import shutil
import socket
import sqlite3
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sandbox_egress
import sandbox_token

BODY_LIMIT = 32 * 1024 * 1024
CONNECTION_LIMIT = 32
BODY_TIMEOUT = 60
CONNECT_TIMEOUT = 15
ANSWER_TIMEOUT = 900
PLACEHOLDER = "placeholder"
# Name: provisional, minted 2026-12-30 (UTC) by lane/1065-sandbox-model (#1085).
ROUTES = ("vercel", "claude", "gateway")
# Name: provisional, minted 2026-12-30 (UTC) by lane/1065-sandbox-model (#1085).
MEMORY_LIMIT = 3 * 1024 * 1024 * 1024
REQUEST_HEADERS = frozenset({"accept", "content-encoding", "content-type", "user-agent", "x-app",
                             "x-session-affinity"})
REQUEST_PREFIXES = ("anthropic-", "x-claude-code-", "x-stainless-")
ANSWER_HEADERS = frozenset({"content-type", "retry-after", "retry-after-ms", "x-should-retry",
                            "request-id", "x-request-id", "content-encoding"})
ANSWER_PREFIXES = ("anthropic-", "x-ratelimit-")
HEADER_LINE = re.compile(rb"([!#$%&'*+.^_`|~0-9A-Za-z-]+):[ \t]*([\t\x20-\x7e\x80-\xff]*)")
CREDENTIAL = re.compile(r"[!-~]{16,4096}")
USAGE = """usage: script/sandbox_model.py --selftest
       script/sandbox_model.py serve --log PATH --socket PATH ROUTE [CONFIG]"""
HOST_PATTERN = re.compile(r"(?=.{1,253}\Z)[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*")
PATH_PATTERN = re.compile(r"(?:/[A-Za-z0-9._~-]+)*")
DIGITS = re.compile(r"[0-9]{1,9}")


class ModelError(Exception):
    """A route that cannot be made or a credential that cannot be read. Its message names neither
    a path, an address nor a value."""


@dataclasses.dataclass(frozen=True)
class Route:
    """One fixed provider: its host, port, target map and credential reader. See THE ROUTES."""

    name: str
    host: str
    port: int
    targets: dict
    credential: object


def _gateway_address(config):
    """`(host, port, path, key_path)` from the host's `opencode.json`, or `ModelError`."""
    try:
        with open(config, encoding="utf-8") as handle:
            settings = json.load(handle)["providers"]["gateway"]["settings"]
        base, key_setting = settings["baseURL"], settings["apiKey"]
    except (OSError, ValueError, TypeError, KeyError):
        raise ModelError("the gateway configuration cannot be read") from None
    if not isinstance(base, str) or not isinstance(key_setting, str):
        raise ModelError("the gateway configuration cannot be read")

    if not key_setting.startswith("{file:") or not key_setting.endswith("}"):
        raise ModelError("the gateway key is not a file reference")
    key_path = key_setting[len("{file:"):-1]

    if not os.path.isabs(key_path) or any(c in key_path for c in "\0\r\n"):
        raise ModelError("the gateway key is not a file reference")

    # urlsplit drops a line break or a tab without a word.
    if not re.fullmatch(r"[!-~]+", base) or any(c in base for c in "?#@") or \
            not base.startswith("https://"):
        raise ModelError("the gateway address is not valid")
    try:
        parts = urllib.parse.urlsplit(base)
        port = parts.port
    except ValueError:
        raise ModelError("the gateway address is not valid") from None
    host = parts.hostname
    if not parts.netloc or not host or not HOST_PATTERN.fullmatch(host):
        raise ModelError("the gateway address is not valid")
    if port is None:
        port = 443
    if not 1 <= port <= 65535:
        raise ModelError("the gateway address is not valid")
    path = parts.path[:-1] if parts.path.endswith("/") else parts.path
    if not PATH_PATTERN.fullmatch(path):
        raise ModelError("the gateway address is not valid")
    return host, port, path, key_path


def make_route(name, home, config=None):
    """The `Route` of `name`, or `ModelError`."""
    if name == "vercel":
        if config is not None:
            raise ModelError("this route takes no config")
        return Route("vercel", "ai-gateway.vercel.sh", 443,
                     {"/v1/messages": "/v1/messages",
                      "/v1/chat/completions": "/v1/chat/completions"}, lambda: _vercel_key(home))
    if name == "claude":
        if config is not None:
            raise ModelError("this route takes no config")
        targets = {p: p for p in ("/v1/messages", "/v1/messages?beta=true",
                                  "/v1/messages/count_tokens",
                                  "/v1/messages/count_tokens?beta=true")}
        return Route("claude", "api.anthropic.com", 443, targets, lambda: _claude_token(home))
    if name == "gateway":
        if config is None:
            raise ModelError("this route needs a config")
        host, port, path, key_path = _gateway_address(config)
        return Route("gateway", host, port,
                     {"/v1/chat/completions": f"{path}/chat/completions"},
                     lambda: _file_key(key_path))
    raise ModelError("no such route")


def _vercel_key(home):
    path = os.path.join(home, ".local", "share", "opencode", "opencode.db")
    try:
        connection = sqlite3.connect(f"file:{urllib.parse.quote(path)}?mode=ro", uri=True,
                                     timeout=5)
        try:
            row = connection.execute(
                "select value from credential where integration_id = 'vercel' "
                "order by active desc, time_created desc, id desc limit 1").fetchone()
        finally:
            connection.close()
    except sqlite3.Error:
        raise ModelError("the credential cannot be read") from None
    if row is None:
        raise ModelError("the credential cannot be read")

    try:
        value = json.loads(row[0])
        if not isinstance(value, dict) or value.get("type") != "key":
            raise ValueError
        key = value["key"]
    except (TypeError, ValueError, KeyError):
        raise ModelError("the credential is malformed") from None
    if not isinstance(key, str) or not CREDENTIAL.fullmatch(key):
        raise ModelError("the credential is malformed")
    return key


def _claude_token(home):
    path = os.path.join(home, ".claude", ".credentials.json")
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        oauth = document["claudeAiOauth"]
        token, expires = oauth["accessToken"], oauth["expiresAt"]
    except (OSError, ValueError, TypeError, KeyError):
        raise ModelError("the login cannot be read") from None
    # NaN is a float, and NaN <= now is false.
    if not isinstance(expires, (int, float)) or isinstance(expires, bool) or \
            (isinstance(expires, float) and math.isnan(expires)):
        raise ModelError("the login cannot be read")
    if expires <= time.time() * 1000:
        raise ModelError("the login has expired")
    if not isinstance(token, str) or not CREDENTIAL.fullmatch(token):
        raise ModelError("the login cannot be read")
    return token


def _file_key(path):
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read().strip()
    except (OSError, ValueError):
        raise ModelError("the key file cannot be read") from None
    if not CREDENTIAL.fullmatch(text):
        raise ModelError("the key file cannot be read")
    return text


def _default_connection(route):
    return http.client.HTTPSConnection(route.host, route.port, timeout=CONNECT_TIMEOUT,
                                       context=ssl.create_default_context())


def _log_path(target):
    path = target.split("?", 1)[0]
    return path if re.fullmatch(r"/[A-Za-z0-9/_.-]{0,200}", path) else "-"


def _parse_head(head):
    """`(method, target, headers)`: method is None when the first line did not match, and headers
    is None when a header line did not match."""
    lines = head[:-4].split(b"\r\n")
    found = sandbox_egress.REQUEST_LINE.fullmatch(lines[0].decode("latin-1"))
    if found is None:
        return None, None, None
    method, target = found.groups()
    headers = []
    for line in lines[1:]:
        matched = HEADER_LINE.fullmatch(line)
        if matched is None:
            return method, target, None
        headers.append((matched.group(1).decode("latin-1"), matched.group(2).decode("latin-1")))
    return method, target, headers


def _header_value_allowed(value):
    try:
        raw = value.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return all(byte == 9 or 0x20 <= byte <= 0x7e or 0x80 <= byte <= 0xff for byte in raw)


class ModelProxy:
    """A model proxy on a Unix socket for one `Route`. See THE REQUEST, THE ANSWER and THE LOG."""

    def __init__(self, socket_path, log_path, route, connect=None):
        self.socket_path = socket_path
        self.log_path = log_path
        self.route = route
        self.connect = connect if connect is not None else lambda: _default_connection(route)
        # The lock covers the log descriptor, the stopped flag, the live
        # sockets and the count of live connections.
        self._lock = threading.Lock()
        self._log_descriptor = None
        self._stopped = False
        self._connections = 0
        self._live = set()
        self._listener = None
        self._acceptor = None

    def start(self):
        if self._listener is not None or self._stopped:
            raise ModelError("the proxy was already started")
        directory = os.path.dirname(self.socket_path) or "."
        try:
            found = os.lstat(directory)
        except OSError:
            raise ModelError("the socket directory is not a directory") from None
        if not stat.S_ISDIR(found.st_mode):
            raise ModelError("the socket directory is not a directory")
        if found.st_uid != os.getuid() or found.st_mode & 0o077:
            raise ModelError("the socket directory is not the caller's alone")

        log, listener, bound = None, None, False
        try:
            log = os.open(self.log_path,
                          os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            # Read the credential now, so that a missing one starts nothing.
            self.route.credential()
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(self.socket_path)
            bound = True
            os.chmod(self.socket_path, 0o600)
            listener.listen(64)
            listener.settimeout(0.1)
            self._log_descriptor = log
            self._listener = listener
            self._acceptor = threading.Thread(target=self._accept, args=(listener,), daemon=True)
            self._acceptor.start()
        except BaseException as error:
            self._listener = None
            if listener is not None:
                with contextlib.suppress(OSError):
                    listener.close()
            if bound:
                with contextlib.suppress(OSError):
                    os.unlink(self.socket_path)
            if log is not None:
                with contextlib.suppress(OSError):
                    os.close(log)
                self._log_descriptor = None
            if isinstance(error, RuntimeError):
                raise ModelError("the proxy could not start") from error
            raise

    def stop(self):
        with self._lock:
            listener, self._listener = self._listener, None
            if listener is None:
                return
            self._stopped = True
            live = list(self._live)
        # Shut live clients as EgressProxy.stop does. Leave the log open for a late thread.
        for connection in live:
            sandbox_egress._shut(connection)
        sandbox_egress._shut(listener)
        with contextlib.suppress(OSError):
            listener.close()
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.socket_path)

    def _accept(self, listener):
        while True:
            try:
                client, _ = listener.accept()
            except (TimeoutError, socket.timeout):
                if self._stopped or listener.fileno() < 0:
                    return
                continue
            except OSError:
                if self._stopped or listener.fileno() < 0:
                    return
                time.sleep(0.05)
                continue
            with self._lock:
                if self._stopped:
                    client.close()
                    continue
                self._live.add(client)
                over = self._connections >= CONNECTION_LIMIT
                if not over:
                    self._connections += 1
            if over:
                # Answered here, so that too many connections start no thread.
                self._refuse(client, 503, "refused too many connections", "-", "-")
                self._forget(client)
                continue
            try:
                threading.Thread(target=self._serve, args=(client,), daemon=True).start()
            except RuntimeError:
                self._forget(client, counted=True)

    def _forget(self, connection, counted=False):
        with self._lock:
            self._live.discard(connection)
            if counted:
                self._connections -= 1
            with contextlib.suppress(OSError):
                connection.close()

    def _serve(self, client):
        try:
            self._handle(client)
        except OSError:
            pass
        finally:
            self._forget(client, counted=True)

    def _handle(self, client):
        request = sandbox_egress._read_head(client)
        if request is None:
            return
        head, rest = request
        if head is None:
            self._refuse(client, 400, "refused malformed request", "-", "-")
            return
        method, target, headers = _parse_head(head)
        if method is None:
            self._refuse(client, 400, "refused malformed request", "-", "-")
            return
        path = _log_path(target)
        if headers is None:
            self._refuse(client, 400, "refused malformed request", method, path)
            return
        if method != "POST" or target not in self.route.targets:
            self._refuse(client, 403, "refused target", method, path)
            return

        transfer = [v for n, v in headers if n.lower() == "transfer-encoding"]
        lengths = [v for n, v in headers if n.lower() == "content-length"]
        if transfer or len(lengths) != 1 or not DIGITS.fullmatch(lengths[0]):
            self._refuse(client, 411, "refused length", method, path)
            return
        length = int(lengths[0])
        if length > BODY_LIMIT:
            self._refuse(client, 413, "refused size", method, path)
            return

        # Read only the body's length: bytes after it are no request.
        body = bytearray(rest[:length])
        if len(body) < length:
            client.settimeout(BODY_TIMEOUT)
            try:
                while len(body) < length:
                    piece = client.recv(min(65536, length - len(body)))
                    if not piece:
                        break
                    body.extend(piece)
            except OSError:
                pass
        if len(body) != length:
            self._refuse(client, 400, "refused short body", method, path)
            return

        try:
            credential = self.route.credential()
        except ModelError as error:
            self._refuse(client, 502, f"refused credential ({error})", method, path)
            return

        connection = None
        try:
            try:
                connection = self.connect()
                connection.connect()
                connection.sock.settimeout(ANSWER_TIMEOUT)
                connection.putrequest("POST", self.route.targets[target], skip_host=True,
                                      skip_accept_encoding=True)
                # Send only listed client headers, then the four headers that the proxy sets.
                for name, value in headers:
                    lower = name.lower()
                    if lower in REQUEST_HEADERS or lower.startswith(REQUEST_PREFIXES):
                        connection.putheader(name, value)
                host_header = self.route.host if self.route.port == 443 else \
                    f"{self.route.host}:{self.route.port}"
                connection.putheader("Host", host_header)
                connection.putheader("Authorization", f"Bearer {credential}")
                connection.putheader("Content-Length", str(length))
                connection.putheader("Accept-Encoding", "identity")
                connection.endheaders(bytes(body))

                response = connection.getresponse()
                status, answer_length, chunked = response.status, response.length, response.chunked
                # A 204 has no body, also when the provider names chunks.
                if status == 204:
                    chunked = False
                if status < 200 or 300 <= status < 400 or \
                        (answer_length is None and not chunked):
                    raise ValueError("answer cannot be passed on")
            except Exception:  # noqa: BLE001 - any failure is the provider's step
                self._refuse(client, 502, "refused provider failed", method, path)
                return

            whole = False
            try:
                client.settimeout(ANSWER_TIMEOUT)
                lines = [f"HTTP/1.1 {status} ".encode("ascii")]
                for name, value in response.getheaders():
                    lower = name.lower()
                    if (lower in ANSWER_HEADERS or lower.startswith(ANSWER_PREFIXES)) and \
                            _header_value_allowed(value):
                        lines.append(name.encode("latin-1") + b": " + value.encode("latin-1"))
                lines.append(b"Connection: close")
                if chunked:
                    lines.append(b"Transfer-Encoding: chunked")
                elif status != 204:
                    lines.append(f"Content-Length: {answer_length}".encode("ascii"))
                client.sendall(b"\r\n".join(lines) + b"\r\n\r\n")

                if status != 204:
                    while piece := response.read1(65536):
                        if chunked:
                            client.sendall(f"{len(piece):x}\r\n".encode("ascii") + piece +
                                           b"\r\n")
                        else:
                            client.sendall(piece)
                if status == 204 or response.length in (None, 0):
                    if chunked:
                        client.sendall(b"0\r\n\r\n")
                    whole = True
            except Exception:  # noqa: BLE001 - either side failed after the head
                whole = False

            self._log(method, path,
                      f"forwarded {status}" if whole else f"forwarded {status} broken")
        finally:
            if connection is not None:
                with contextlib.suppress(Exception):
                    connection.close()

    def _refuse(self, client, status, outcome, method, path):
        self._log(method, path, outcome)

        message = re.sub(r" \(.*\)\Z", "", outcome)
        body = json.dumps({"type": "error",
                           "error": {"type": "sandbox_model",
                                     "message": f"sandbox model: {message}"}},
                          separators=(",", ":")).encode("utf-8")
        reason = http.HTTPStatus(status).phrase

        answer = (f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode("ascii") + \
            body
        with contextlib.suppress(OSError):
            client.settimeout(sandbox_egress.DRAIN_TIMEOUT)
            client.sendall(answer)
            # Read what is left, so that closing with unread bytes does not destroy the answer.
            client.shutdown(socket.SHUT_WR)
            deadline = time.monotonic() + sandbox_egress.DRAIN_TIMEOUT
            while (left := deadline - time.monotonic()) > 0:
                client.settimeout(left)
                if not client.recv(65536):
                    break

    def _log(self, method, path, outcome):
        moment = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        line = f"{moment} {method} {path} {outcome}\n".encode("utf-8")
        with self._lock, contextlib.suppress(OSError):
            os.write(self._log_descriptor, line)


def _passwd_home():
    return pwd.getpwuid(os.getuid()).pw_dir


def _reason(error):
    if isinstance(error, ModelError):
        return str(error)
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return type(error).__name__


def _say(text):
    with contextlib.suppress(OSError):
        print(f"sandbox model: {text}", file=sys.stderr)


def _serve(log_path, socket_path, route_name, config):
    proxy = None
    try:
        sandbox_token._keep_out_of_core_dumps()
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
        proxy = ModelProxy(socket_path, log_path, make_route(route_name, _passwd_home(), config))
        proxy.start()
        sys.stdout.buffer.raw.write(b"ready\n")
        while sys.stdin.buffer.raw.read(4096):
            pass
    except Exception as error:  # noqa: BLE001 - reported as `serve` reports
        if proxy is not None:
            proxy.stop()
        _say(f"did not start ({_reason(error)})")
        return 3
    proxy.stop()
    return 0


# The self-test. Every case uses made-up homes, stores and keys under a temporary directory.
WAIT = 5  # seconds that a test waits before its case fails
OPENED = []  # what to stop or release after each case
_VERCEL_KEY = "made-up-vercel-key-0123456789"
_CLAUDE_TOKEN = "made-up-claude-token-0123456789"
_GATEWAY_KEY = "made-up-gateway-key-0123456789"
_DEFAULT_RESPONSE = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\n\r\nok"


@contextlib.contextmanager
def _patched(**values):
    saved = {name: globals()[name] for name in values}
    globals().update(values)
    try:
        yield
    finally:
        globals().update(saved)


def _expect(condition, detail):
    if not condition:
        raise AssertionError(detail)


def _raised(function, kind=ModelError):
    try:
        function()
    except kind as error:
        return error
    raise AssertionError(f"no {kind.__name__}")


def _until(condition, detail):
    deadline = time.monotonic() + WAIT
    while True:
        _expect(time.monotonic() < deadline, detail)
        time.sleep(0.01)
        if condition():
            return


def _check_secret(error, *secrets):
    message = str(error)
    for secret in secrets:
        if secret:
            _expect(secret not in message, f"message names {secret!r}: {message}")


def _read_all(connection):
    data = b""
    while piece := connection.recv(65536):
        data += piece
    return data


def _split_message(raw):
    head, separator, body = raw.partition(b"\r\n\r\n")
    _expect(separator, f"no head end in {raw[:100]!r}")
    return head, body


def _headers_of(head):
    lines = head.split(b"\r\n")
    return lines[0], [(n.decode("latin-1").lower(), v.strip().decode("latin-1"))
                      for n, _, v in (line.partition(b":") for line in lines[1:])]


def _values(headers, name):
    return [value for key, value in headers if key == name]


def _answer_parts(raw):
    head, body = _split_message(raw)
    line, headers = _headers_of(head)
    return line, int(line.split(b" ")[1]), headers, body


def _expect_refusal(raw, code, outcome):
    line, status, headers, body = _answer_parts(raw)
    wanted = f"HTTP/1.1 {code} {http.HTTPStatus(code).phrase}".encode("ascii")
    _expect(line == wanted and status == code, f"status line {line!r}, want {wanted!r}")
    _expect(_values(headers, "content-type") == ["application/json"] and
            _values(headers, "connection") == ["close"], f"headers {headers}")
    expected = {"type": "error", "error": {"type": "sandbox_model",
                "message": f"sandbox model: {outcome}"}}
    _expect(json.loads(body) == expected, f"answer {body!r}")


def _send(data):
    return lambda connection, _request: connection.sendall(data)


def _post(target, headers=(), body=b""):
    lines = [b"POST " + target.encode("ascii") + b" HTTP/1.1"]
    lines += [n.encode("latin-1") + b": " + v.encode("latin-1") for n, v in headers]
    lines.append(b"Content-Length: " + str(len(body)).encode("ascii"))
    return b"\r\n".join(lines + [b"", b""]) + body


def _write_json(path, document):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle)


def _gateway_config(directory, name, base, key="{file:/tmp/made-up-key}"):
    path = os.path.join(directory, name + ".json")
    _write_json(path, {"providers": {"gateway": {"settings": {"baseURL": base, "apiKey": key}}}})
    return path


def _credential(value, kind="key"):
    return json.dumps({"type": kind, "key": value})


def _store(home, rows):
    folder = os.path.join(home, ".local", "share", "opencode")
    os.makedirs(folder, exist_ok=True)
    connection = sqlite3.connect(os.path.join(folder, "opencode.db"))
    connection.execute("create table credential (id integer primary key, integration_id text, "
                       "value text, active integer, time_created integer)")
    connection.executemany("insert into credential (id, integration_id, value, active, "
                           "time_created) values (?, ?, ?, ?, ?)", rows)
    connection.commit()
    connection.close()


def _write_claude(home, token, expires):
    folder = os.path.join(home, ".claude")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, ".credentials.json")
    _write_json(path, {"claudeAiOauth": {"accessToken": token, "expiresAt": expires}})
    return path


def _make_home(directory, name="home", *, vercel=None, claude=None, gateway=None):
    home = os.path.join(directory, name)
    os.makedirs(home, 0o700, exist_ok=True)
    if vercel is not None:
        _store(home, [(1, "vercel", _credential(vercel), 1, 10)])
    if claude is not None:
        _write_claude(home, claude, int(time.time() * 1000) + 3600000)
    config = None
    if gateway is not None:
        key_path = os.path.join(home, "gateway.key")
        with open(key_path, "w", encoding="utf-8") as handle:
            handle.write(gateway + "\n")
        config = _gateway_config(directory, name + "-gateway",
                                 "https://gateway.example:8443/api/v1",
                                 f"{{file:{key_path}}}")
    return home, config


class _Provider:
    """A stand-in provider on the loopback that speaks plain HTTP and records each request."""

    def __init__(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        OPENED.append(self.listener.close)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(64)
        self.listener.settimeout(0.2)
        self.port = self.listener.getsockname()[1]
        self.lock = threading.Lock()
        self.requests = []
        self.responders = collections.deque()
        self.active = []
        self.connects = 0
        self.connections = 0
        self.running = True
        threading.Thread(target=self._accept, daemon=True).start()
        OPENED.append(self.stop)

    def connect(self):
        with self.lock:
            self.connects += 1
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=CONNECT_TIMEOUT)

    def respond(self, responder):
        with self.lock:
            self.responders.append(responder)

    def _accept(self):
        while self.running:
            try:
                connection, _ = self.listener.accept()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            with self.lock:
                self.connections += 1
                responder = self.responders.popleft() if self.responders else None
                self.active.append(connection)
            threading.Thread(target=self._serve_connection, args=(connection, responder),
                             daemon=True).start()

    def _serve_connection(self, connection, responder):
        connection.settimeout(WAIT)
        try:
            request = _read_request(connection)
            with self.lock:
                self.requests.append(request)
            if responder is None:
                connection.sendall(_DEFAULT_RESPONSE)
            else:
                responder(connection, request)
        except OSError:
            pass
        finally:
            with self.lock:
                if connection in self.active:
                    self.active.remove(connection)
            with contextlib.suppress(OSError):
                connection.close()

    def stop(self):
        self.running = False
        with contextlib.suppress(OSError):
            self.listener.close()
        with self.lock:
            active = list(self.active)
        for connection in active:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
            with contextlib.suppress(OSError):
                connection.close()


def _read_request(connection):
    data = b""
    while b"\r\n\r\n" not in data:
        piece = connection.recv(65536)
        if not piece:
            return data
        data += piece
    # Read the head and the exact Content-Length body, so that the record is whole.
    head, rest = data.split(b"\r\n\r\n", 1)
    length = 0
    for line in head.split(b"\r\n")[1:]:
        name, _, value = line.partition(b":")
        if name.strip().lower() == b"content-length":
            length = int(value.strip())
    while len(rest) < length:
        piece = connection.recv(65536)
        if not piece:
            break
        rest += piece
    return head + b"\r\n\r\n" + rest[:length]


class _Rig:
    """A started proxy with a stand-in provider behind it."""

    def __init__(self, directory, route, provider=None):
        os.mkdir(directory, 0o700)
        self.socket_path = os.path.join(directory, "model.sock")
        self.log = os.path.join(directory, "model.log")
        self.provider = provider if provider is not None else _Provider()
        self.proxy = ModelProxy(self.socket_path, self.log, route,
                                connect=self.provider.connect)
        self.proxy.start()
        OPENED.append(self.proxy.stop)

    def open(self, request=b""):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        OPENED.append(client.close)
        client.settimeout(WAIT)
        client.connect(self.socket_path)
        if request:
            client.sendall(request)
            with contextlib.suppress(OSError):
                client.shutdown(socket.SHUT_WR)
        return client

    def ask(self, request):
        return _read_all(self.open(request))

    def lines(self):
        with open(self.log, encoding="utf-8") as handle:
            return handle.read().splitlines()


def _rig_for(directory, route_name="vercel", *, name="rig", vercel=None, claude=None,
             gateway=None, config=False):
    home, config_path = _make_home(directory, "home-" + name, vercel=vercel, claude=claude,
                                   gateway=gateway)
    route = make_route(route_name, home, config_path if config else None)
    provider = _Provider()
    return _Rig(os.path.join(directory, "rig-" + name), route, provider), provider


def _case_routes(directory):
    _expect(ROUTES == ("vercel", "claude", "gateway"), f"the routes are {ROUTES}")
    route = make_route("vercel", directory)
    expected = ("vercel", "ai-gateway.vercel.sh", 443, {
        "/v1/messages": "/v1/messages", "/v1/chat/completions": "/v1/chat/completions"})
    _expect((route.name, route.host, route.port, route.targets) == expected, f"vercel: {route}")
    route = make_route("claude", directory)
    targets = {p: p for p in ("/v1/messages", "/v1/messages?beta=true",
                              "/v1/messages/count_tokens",
                              "/v1/messages/count_tokens?beta=true")}
    _expect((route.name, route.host, route.port, route.targets) ==
            ("claude", "api.anthropic.com", 443, targets), f"claude: {route}")
    connection = _default_connection(route)
    _expect(isinstance(connection, http.client.HTTPSConnection) and
            (connection.host, connection.port) == ("api.anthropic.com", 443) and
            connection._context.verify_mode == ssl.CERT_REQUIRED and
            connection._context.check_hostname, "the default connection does not verify TLS")
    saved = os.environ.get("HOME")
    os.environ["HOME"] = directory
    try:
        _expect(_passwd_home() == pwd.getpwuid(os.getuid()).pw_dir, "HOME moved the home")
    finally:
        if saved is None:
            del os.environ["HOME"]
        else:
            os.environ["HOME"] = saved
    good = (("https://gateway.example/v1", 443, "/v1/chat/completions"),
            ("https://gateway.example:8443/v1", 8443, "/v1/chat/completions"),
            ("https://gateway.example/v1/", 443, "/v1/chat/completions"),
            ("https://gateway.example", 443, "/chat/completions"),
            ("https://gateway.example/", 443, "/chat/completions"),
            ("https://gateway.example/api/v1", 443, "/api/v1/chat/completions"))
    for index, (base, port, target) in enumerate(good):
        route = make_route("gateway", directory, _gateway_config(directory, f"good-{index}", base))
        _expect((route.name, route.host, route.port, route.targets) ==
                ("gateway", "gateway.example", port, {"/v1/chat/completions": target}),
                f"{base}: {route}")
    bad = ("http://gateway.example/v1", "https://user@gateway.example/v1",
           "https://gateway.example/v1?x=1", "https://a..b/v1",
           "https://gateway.example/v 1", "https://gate\nway.example/v1",
           "https://[::1]/v1", "https://gateway.example:99999/v1")
    for index, base in enumerate(bad):
        path = _gateway_config(directory, f"bad-{index}", base)
        _check_secret(_raised(lambda: make_route("gateway", directory, path)),
                      "gateway.example", directory)
    for index, setting in enumerate((_GATEWAY_KEY, "{file:relative/key}")):
        path = _gateway_config(directory, f"key-{index}", "https://gateway.example/v1", setting)
        _check_secret(_raised(lambda: make_route("gateway", directory, path)),
                      _GATEWAY_KEY, "relative/key", directory)
    for args in (("other", directory, None), ("gateway", directory, None),
                 ("vercel", directory, _gateway_config(directory, "unwanted",
                                                       "https://gateway.example/v1")),
                 ("claude", directory, _gateway_config(directory, "unwanted2",
                                                       "https://gateway.example/v1")),
                 ("gateway", directory, os.path.join(directory, "absent.json"))):
        _raised(lambda: make_route(*args))


def _case_credentials(directory):
    value = _VERCEL_KEY
    def home(name):
        path = os.path.join(directory, name)
        os.mkdir(path, 0o700)
        return path
    empty = home("no-store")
    _check_secret(_raised(lambda: _vercel_key(empty)), empty, value, ".db")
    null_home = home("null-active")
    _store(null_home, [(1, "vercel", _credential(value), None, 10)])
    _expect(_vercel_key(null_home) == value, "a row with a null active")
    three = home("three")
    _store(three, [(1, "vercel", _credential("z" * 32), None, 999),
                   (2, "vercel", _credential(value), 1, 10),
                   (3, "vercel", _credential("y" * 32), 0, 1000)])
    _expect(_vercel_key(three) == value, "the active row")
    for name, row in (("no-row", (1, "other", _credential(value), 1, 10)),
                      ("wrong-type", (1, "vercel", _credential(value, "oauth"), 1, 10)),
                      ("newline", (1, "vercel",
                                   _credential(value + "\nsecond-line-0123456789"), 1, 10))):
        folder = home(name)
        _store(folder, [row])
        _check_secret(_raised(lambda: _vercel_key(folder)), folder, value,
                      "second-line-0123456789")
    token, future = _CLAUDE_TOKEN, int(time.time() * 1000) + 3600000
    claude = home("claude")
    _write_claude(claude, token, future)
    _expect(_claude_token(claude) == token, "the claude token")
    _write_claude(claude, token, future - 7200000)
    error = _raised(lambda: _claude_token(claude))
    _expect(str(error) == "the login has expired", f"expired: {error}")
    _check_secret(error, claude, token)
    claude_path = os.path.join(claude, ".claude", ".credentials.json")
    for document in ({"claudeAiOauth": {"accessToken": token}},
                     {"claudeAiOauth": {"accessToken": token, "expiresAt": str(future)}},
                     {"claudeAiOauth": {"accessToken": token,
                                        "expiresAt": float("nan")}}):
        _write_json(claude_path, document)
        _check_secret(_raised(lambda: _claude_token(claude)), claude, token)
    _write_claude(claude, token + "\n", future)
    _check_secret(_raised(lambda: _claude_token(claude)), claude, token)
    absent = home("claude-absent")
    _check_secret(_raised(lambda: _claude_token(absent)), absent, token)
    key, folder = "made-up-file-key-0123456789", home("file-key")
    key_path = os.path.join(folder, "key")
    with open(key_path, "w", encoding="utf-8") as handle:
        handle.write("  \n" + key + "\n")
    _expect(_file_key(key_path) == key, "the key file value")
    for text in ("", key + "\nsecond-line-0123456789"):
        with open(key_path, "w", encoding="utf-8") as handle:
            handle.write(text)
        _check_secret(_raised(lambda: _file_key(key_path)), key_path, folder, key)


def _case_passed(directory):
    home, config = _make_home(directory, "home", vercel=_VERCEL_KEY, claude=_CLAUDE_TOKEN,
                              gateway=_GATEWAY_KEY)
    routes = (
        (make_route("vercel", home), _VERCEL_KEY, "ai-gateway.vercel.sh",
         ("/v1/messages", "/v1/chat/completions")),
        (make_route("claude", home), _CLAUDE_TOKEN, "api.anthropic.com",
         ("/v1/messages", "/v1/messages?beta=true", "/v1/messages/count_tokens",
          "/v1/messages/count_tokens?beta=true")),
        (make_route("gateway", home, config), _GATEWAY_KEY, "gateway.example:8443",
         ("/v1/chat/completions",)))
    allowed = (("Accept", "application/json"), ("Content-Encoding", "identity"),
               ("Content-Type", "application/json"), ("User-Agent", "test-agent/1"),
               ("X-App", "test-app"), ("X-Session-Affinity", "test-affinity"),
               ("Anthropic-Version", "2023-06-01"), ("X-Claude-Code-Test", "one"),
               ("X-Stainless-Test", "two"))
    body = b'{"model":"made-up","input":"hello"}'
    for route_index, (route, credential, host_header, targets) in enumerate(routes):
        for target_index, target in enumerate(targets):
            provider = _Provider()
            rig = _Rig(os.path.join(directory, f"rig-{route_index}-{target_index}"),
                       route, provider)
            _expect(_answer_parts(rig.ask(_post(target, allowed, body)))[1] == 200,
                    f"{route.name} {target}")
            head, sent_body = _split_message(provider.requests[-1])
            line, headers = _headers_of(head)
            expected_target = "/api/v1/chat/completions" if route.name == "gateway" else target
            _expect(line == f"POST {expected_target} HTTP/1.1".encode("ascii"),
                    f"{route.name} {target}: {line!r}")
            _expect(_values(headers, "host") == [host_header] and
                    _values(headers, "authorization") == [f"Bearer {credential}"] and
                    _values(headers, "content-length") == [str(len(body))] and
                    _values(headers, "accept-encoding") == ["identity"], f"{target}: {headers}")
            for name, value in allowed:
                _expect(_values(headers, name.lower()) == [value],
                        f"{target} header {name}: {headers}")
            _expect(sent_body == body, f"{target}: body")


def _case_kept_in(directory):
    rig, provider = _rig_for(directory, vercel=_VERCEL_KEY)
    forbidden = (("Authorization", "Bearer client-authorization-canary"),
                 ("x-api-key", "client-x-api-key-canary"), ("Cookie", "session=cookie-canary"),
                 ("Host", "client-host-canary.example"),
                 ("x-litellm-api-key", "litellm-api-key-canary"),
                 ("Forwarded", "for=forwarded-canary"), ("Connection", "connection-canary"))
    answer = rig.ask(_post("/v1/messages", [("Content-Type", "application/json"), *forbidden],
                           b"{}"))
    _expect(_answer_parts(answer)[1] == 200, f"answer {answer!r}")
    raw = provider.requests[-1]
    _line, sent_headers = _headers_of(_split_message(raw)[0])
    for name, value in forbidden:
        _expect(value.encode("latin-1") not in raw, f"the client's {name} was passed on")
    for name in ("cookie", "x-api-key", "x-litellm-api-key", "forwarded", "connection"):
        _expect(_values(sent_headers, name) == [], f"the client's {name} header passed on")
    _expect(_values(sent_headers, "authorization") == [f"Bearer {_VERCEL_KEY}"] and
            _values(sent_headers, "host") == ["ai-gateway.vercel.sh"], f"{sent_headers}")
    _expect(_VERCEL_KEY.encode() not in answer, "the credential is in the answer")
    with open(rig.log, "rb") as handle:
        log_bytes = handle.read()
    _expect(_VERCEL_KEY.encode() not in log_bytes, "the credential is in the log")
    form = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ POST /v1/messages forwarded 200")
    _expect([bool(form.fullmatch(line)) for line in rig.lines()] == [True],
            f"the log: {rig.lines()}")


def _case_refused(directory):
    rig, provider = _rig_for(directory, vercel=_VERCEL_KEY)
    requests = [
        b"GET /v1/messages HTTP/1.1\r\nContent-Length: 0\r\n\r\n",
        b"HEAD /v1/messages HTTP/1.1\r\nContent-Length: 0\r\n\r\n",
        _post("/v1/models"), _post("/v1/credits"), _post("/v1/messages/"),
        _post("/v1/messages/../models"), _post("/v1/messages?beta=false"),
        _post("/v1/messages?beta=true&x=1"), _post("//v1/messages"),
        _post("/%76%31/messages"), _post("https://example.com/v1/messages"),
        b"CONNECT example.com:443 HTTP/1.1\r\nContent-Length: 0\r\n\r\n"]
    for request in requests:
        _expect_refusal(rig.ask(request), 403, "refused target")
    _expect(provider.connects == 0 and provider.requests == [], "the stand-in was reached")
    _expect(len(rig.lines()) == len(requests) and
            all(line.endswith(" refused target") for line in rig.lines()),
            f"the log: {rig.lines()}")


def _case_malformed(directory):
    rig, provider = _rig_for(directory, vercel=_VERCEL_KEY)
    head = b"POST /v1/messages HTTP/1.1\r\n"
    table = [
        (head + b"BadHeader\r\nContent-Length: 0\r\n\r\n", 400, "refused malformed request"),
        (head + b"X-Test: one\r\n two\r\nContent-Length: 0\r\n\r\n", 400,
         "refused malformed request"),
        (b"POST /v1/messages HTTP/1.1\nContent-Length: 0\r\n\r\n", 400,
         "refused malformed request"),
        (head + b"Accept: a\nX-Test: b\r\nContent-Length: 0\r\n\r\n", 400,
         "refused malformed request"),
        (head + b"Content-Length: 1\r\nContent-Length: 1\r\n\r\nx", 411, "refused length"),
        (head + b"Content-Length: +1\r\n\r\nx", 411, "refused length"),
        (head + b"Content-Length: -1\r\n\r\nx", 411, "refused length"),
        (head + b"Transfer-Encoding: chunked\r\nContent-Length: 0\r\n\r\n", 411,
         "refused length"),
        (head + b"Transfer-Encoding: chunked\r\n\r\n", 411, "refused length")]
    for request, code, outcome in table:
        _expect_refusal(rig.ask(request), code, outcome)
        _expect(rig.lines()[-1].endswith(" " + outcome), f"the log: {rig.lines()[-1]}")
    with _patched(BODY_LIMIT=8):
        _expect_refusal(rig.ask(_post("/v1/messages", body=b"123456789")), 413, "refused size")
    _expect(rig.lines()[-1].endswith(" refused size"), f"the log: {rig.lines()[-1]}")
    _expect_refusal(rig.ask(head + b"Content-Length: 5\r\n\r\nabc"), 400, "refused short body")
    _expect(rig.lines()[-1].endswith(" refused short body"), f"the log: {rig.lines()[-1]}")
    _expect(provider.connects == 0 and provider.requests == [], "the stand-in was reached")


def _case_one_request(directory):
    rig, provider = _rig_for(directory, vercel=_VERCEL_KEY)
    answer = rig.ask(_post("/v1/messages", body=b"hi") +
                     _post("/v1/credits", body=b"second-canary"))
    _expect(_answer_parts(answer)[1] == 200, f"answer {answer!r}")
    _expect(len(provider.requests) == 1, f"requests {provider.requests}")
    raw = provider.requests[0]
    _expect(_split_message(raw)[1] == b"hi", f"the first body: {raw!r}")
    _expect(b"second-canary" not in raw and b"/v1/credits" not in raw,
            f"the second request reached the stand-in: {raw!r}")
    _expect(answer.count(b"HTTP/1.1") == 1 and len(rig.lines()) == 1,
            f"the answer or log: {answer!r} {rig.lines()}")
    # The stand-in's request reader handles pieces and ends that arrive separately.
    class _Chunks:
        def __init__(self, pieces):
            self.pieces = list(pieces)
        def recv(self, _size):
            return self.pieces.pop(0)
    head = b"POST /v1/messages HTTP/1.1\r\nContent-Length: 4"
    request = head + b"\r\n\r\n"
    _expect(_read_request(_Chunks([request, b"ab", b"cd"])) == request + b"abcd",
            "a body in two pieces")
    _expect(_read_request(_Chunks([request, b"ab", b""])) == request + b"ab",
            "a short body")
    _expect(_read_request(_Chunks([head, b""])) == head, "a request without a head end")
    _expect(_read_request(_Chunks([b""])) == b"", "an empty request")


def _dechunk(body):
    data, rest = bytearray(), body
    while True:
        line, separator, rest = rest.partition(b"\r\n")
        _expect(separator, f"broken chunk line in {body!r}")
        size = int(line, 16)
        if size == 0:
            _expect(rest == b"\r\n", f"after the closing chunk: {rest!r}")
            return bytes(data)
        _expect(len(rest) >= size + 2 and rest[size:size + 2] == b"\r\n",
                f"broken chunk in {body!r}")
        data += rest[:size]
        rest = rest[size + 2:]


def _read_until(connection, marker, timeout=WAIT):
    data, deadline = b"", time.monotonic() + timeout
    while marker not in data:
        left = deadline - time.monotonic()
        _expect(left > 0, f"no {marker!r} in {data!r}")
        connection.settimeout(left)
        try:
            piece = connection.recv(65536)
        except (TimeoutError, socket.timeout):
            raise AssertionError(f"no {marker!r} in {data!r}") from None
        _expect(piece, f"end of file before {marker!r} in {data!r}")
        data += piece
    return data


def _exchange(rig, provider, responder, request):
    provider.respond(responder)
    return _answer_parts(rig.ask(request))


def _case_answers(directory):
    rig, provider = _rig_for(directory, vercel=_VERCEL_KEY)
    request = _post("/v1/messages", body=b"{}")
    release = threading.Event()
    def stream(connection, _request):
        connection.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
                           b"Content-Type: text/plain\r\n\r\n5\r\nfirst\r\n")
        # Longer than the client waits, so a proxy that holds the first piece back fails.
        release.wait(2 * WAIT)
        connection.sendall(b"5\r\nlater\r\n0\r\n\r\n")
    provider.respond(stream)
    client = rig.open(request)
    try:
        partial = _read_until(client, b"5\r\nfirst\r\n")
        release.set()
        rest = _read_all(client)
    finally:
        client.close()
    line, status, headers, body = _answer_parts(partial + rest)
    _expect(status == 200 and _values(headers, "transfer-encoding") == ["chunked"] and
            _values(headers, "content-length") == [] and
            _values(headers, "connection") == ["close"], f"stream {line!r} {headers}")
    _expect(_dechunk(body) == b"firstlater" and
            rig.lines()[-1].endswith(" forwarded 200"), f"stream {body!r} {rig.lines()[-1]}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                             b"5\r\nhello\r\n"), request)
    _expect(status == 200 and _values(headers, "transfer-encoding") == ["chunked"] and
            b"hello" in body and b"0\r\n\r\n" not in body,
            f"broken stream {line!r} {headers} {body!r}")
    _expect(rig.lines()[-1].endswith(" forwarded 200 broken"), f"broken log {rig.lines()[-1]}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                             b"Content-Length: 5\r\n\r\nhello"), request)
    _expect(status == 200 and _values(headers, "content-length") == ["5"] and body == b"hello" and
            rig.lines()[-1].endswith(" forwarded 200"),
            f"length answer {line!r} {headers} {body!r}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nabc"), request)
    _expect(status == 200 and _values(headers, "content-length") == ["10"] and body == b"abc" and
            rig.lines()[-1].endswith(" forwarded 200 broken"),
            f"short answer {line!r} {headers} {body!r} {rig.lines()[-1]}")
    provider.respond(_send(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nbody"))
    _expect_refusal(rig.ask(request), 502, "refused provider failed")
    _expect(rig.lines()[-1].endswith(" refused provider failed"), f"log {rig.lines()[-1]}")
    provider.respond(_send(b"HTTP/1.1 103 Early Hints\r\n\r\n"))
    _expect_refusal(rig.ask(request), 502, "refused provider failed")
    _expect(rig.lines()[-1].endswith(" refused provider failed"), f"log {rig.lines()[-1]}")
    for header in (b"", b"Transfer-Encoding: chunked\r\n"):
        line, status, headers, body = _exchange(
            rig, provider, _send(b"HTTP/1.1 204 No Content\r\n" + header + b"\r\n"), request)
        _expect(status == 204 and body == b"" and
                _values(headers, "content-length") == [] and
                _values(headers, "transfer-encoding") == [] and
                rig.lines()[-1].endswith(" forwarded 204"),
                f"204 answer {line!r} {headers} {body!r} {rig.lines()[-1]}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 529 Overloaded\r\nContent-Length: 0\r\n\r\n"), request)
    _expect(line == b"HTTP/1.1 529 " and status == 529 and body == b"" and
            rig.lines()[-1].endswith(" forwarded 529"),
            f"529 answer {line!r} {body!r} {rig.lines()[-1]}")
    payload = b"\x1f\x8b\x08\x00made-up-gzip"
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: " +
                             str(len(payload)).encode("ascii") + b"\r\n\r\n" + payload), request)
    _expect(status == 200 and _values(headers, "content-encoding") == ["gzip"] and
            body == payload, f"encoded answer {headers} {body!r}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 200 OK\r\nX-Request-Id: abc\r\n def\r\n"
                             b"Content-Length: 0\r\n\r\n"), request)
    _expect(status == 200 and _values(headers, "x-request-id") == [],
            f"folded header passed: {headers}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 7\r\n"
                             b"Anthropic-RateLimit-Unified-Status: rejected\r\n"
                             b"Content-Length: 4\r\n\r\nbusy"), request)
    _expect(line == b"HTTP/1.1 429 " and status == 429 and
            _values(headers, "retry-after") == ["7"] and
            _values(headers, "anthropic-ratelimit-unified-status") == ["rejected"] and
            body == b"busy" and rig.lines()[-1].endswith(" forwarded 429"),
            f"429 answer {line!r} {headers} {body!r} {rig.lines()[-1]}")
    line, status, headers, body = _exchange(
        rig, provider, _send(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n"
                             b"Set-Cookie: secret=cookie\r\n"
                             b"Location: https://other.example/\r\n"
                             b"Server: test-server\r\n\r\n"), request)
    names = {name for name, _value in headers}
    _expect(not ({"set-cookie", "location", "server"} & names),
            f"unscreened headers passed: {headers}")
    before = provider.connections
    provider.respond(_send(b"HTTP/1.1 302 Found\r\nLocation: https://other.example/\r\n"
                           b"Content-Length: 0\r\n\r\n"))
    _expect_refusal(rig.ask(request), 502, "refused provider failed")
    _expect(provider.connections == before + 1 and
            rig.lines()[-1].endswith(" refused provider failed"),
            f"redirect: {provider.connections - before} connections, {rig.lines()[-1]}")


def _case_refresh(directory):
    old, new = "made-up-claude-token-old-0123456789", "made-up-claude-token-new-0123456789"
    rig, provider = _rig_for(directory, "claude", claude=old)
    home = os.path.join(directory, "home-rig")
    request = _post("/v1/messages", body=b"{}")
    def authorization(raw):
        _line, headers = _headers_of(_split_message(raw)[0])
        return _values(headers, "authorization")
    _expect(_answer_parts(rig.ask(request))[1] == 200, "the first request")
    _expect(authorization(provider.requests[-1]) == [f"Bearer {old}"],
            f"first authorization {authorization(provider.requests[-1])}")
    _write_claude(home, new, int(time.time() * 1000) + 3600000)
    _expect(_answer_parts(rig.ask(request))[1] == 200, "the second request")
    _expect(authorization(provider.requests[-1]) == [f"Bearer {new}"] and
            rig.lines()[-1].endswith(" forwarded 200"),
            f"refreshed authorization {authorization(provider.requests[-1])}")
    _write_claude(home, new, int(time.time() * 1000) - 1000)
    answer = rig.ask(request)
    _expect_refusal(answer, 502, "refused credential")
    _expect(b"the login has expired" not in answer and new.encode() not in answer,
            f"the answer names the reason or token: {answer!r}")
    _expect(rig.lines()[-1].endswith("refused credential (the login has expired)"),
            f"log {rig.lines()[-1]}")


def _case_limits(directory):
    _expect(MEMORY_LIMIT > 2 * CONNECTION_LIMIT * BODY_LIMIT,
            f"the memory limit is {MEMORY_LIMIT}")
    provider = _Provider()
    with _patched(CONNECTION_LIMIT=2):
        home, _config = _make_home(directory, "home", vercel=_VERCEL_KEY)
        rig = _Rig(os.path.join(directory, "rig"), make_route("vercel", home), provider)
        first, second = rig.open(), rig.open()
        _until(lambda: rig.proxy._connections == 2, f"connections {rig.proxy._connections}")
        _expect_refusal(rig.ask(_post("/v1/messages", body=b"{}")), 503,
                        "refused too many connections")
        _expect(rig.lines()[-1].endswith(" - - refused too many connections"),
                f"log {rig.lines()[-1]}")
        first.close()
        _until(lambda: rig.proxy._connections < 2, f"connections {rig.proxy._connections}")
        _expect(_answer_parts(rig.ask(_post("/v1/messages", body=b"{}")))[1] == 200 and
                rig.lines()[-1].endswith(" forwarded 200"), f"log {rig.lines()[-1]}")
        second.close()


def _case_start_stop(directory):
    home, _config = _make_home(directory, "home", claude=_CLAUDE_TOKEN)
    route = make_route("claude", home)
    real, wide, plain = (os.path.join(directory, name) for name in ("real", "wide", "plain"))
    os.mkdir(real, 0o700)
    os.mkdir(wide, 0o700)
    os.chmod(wide, 0o750)
    open(plain, "w", encoding="ascii").close()
    link = os.path.join(directory, "link")
    os.symlink(real, link)
    log = os.path.join(directory, "model.log")
    for parent, message in ((link, "the socket directory is not a directory"),
                            (plain, "the socket directory is not a directory"),
                            (wide, "the socket directory is not the caller's alone")):
        proxy = ModelProxy(os.path.join(parent, "model.sock"), log, route)
        error = _raised(proxy.start, ModelError)
        _expect(str(error) == message and parent not in str(error) and
                directory not in str(error) and
                not os.path.lexists(os.path.join(parent, "model.sock")),
                f"{parent}: {error}")
    _expect(os.listdir(real) == [] and os.listdir(wide) == [], "a refusal left a file")
    mine = os.path.join(directory, "mine")
    os.mkdir(mine, 0o700)
    proxy = ModelProxy(os.path.join(mine, "model.sock"), log, route)
    getuid, other = os.getuid, os.getuid() + 1
    try:
        os.getuid = lambda: other
        error = _raised(proxy.start, ModelError)
    finally:
        os.getuid = getuid
    _expect(str(error) == "the socket directory is not the caller's alone" and
            not os.path.lexists(os.path.join(mine, "model.sock")), f"other user: {error}")
    existing = os.path.join(directory, "existing.log")
    open(existing, "a", encoding="ascii").close()
    link_log = os.path.join(directory, "link.log")
    os.symlink(existing, link_log)
    proxy = ModelProxy(os.path.join(mine, "model.sock"), link_log, route)
    _raised(proxy.start, OSError)
    _expect(not os.path.lexists(os.path.join(mine, "model.sock")),
            "a symbolic link log left a socket")
    proxy = ModelProxy(os.path.join(mine, "model.sock"), log, route)
    proxy.start()
    OPENED.append(proxy.stop)
    mode = stat.S_IMODE(os.lstat(proxy.socket_path).st_mode)
    _expect(mode == 0o600, f"the socket's mode is {mode:o}")
    mode = stat.S_IMODE(os.lstat(log).st_mode)
    _expect(mode == 0o600, f"the log's mode is {mode:o}")
    proxy.stop()
    _expect(not os.path.lexists(proxy.socket_path), "stop did not remove the socket")
    empty_home, _config = _make_home(directory, "empty")
    missing = os.path.join(directory, "missing")
    os.mkdir(missing, 0o700)
    proxy = ModelProxy(os.path.join(missing, "model.sock"), log,
                       make_route("claude", empty_home))
    error = _raised(proxy.start, ModelError)
    _expect(not os.path.lexists(proxy.socket_path) and
            empty_home not in str(error) and directory not in str(error),
            f"a missing credential: {error}")
    proxy.stop()

    # The accept loop's failure paths, with a listener that fails in a fixed order.
    class _FakeListener:
        def __init__(self, results, filenos):
            self.results = list(results)
            self.filenos = list(filenos)
        def accept(self):
            result = self.results.pop(0)
            if isinstance(result, BaseException):
                raise result
            return result, None
        def fileno(self):
            return self.filenos.pop(0) if self.filenos else 5
    stopped = ModelProxy(os.path.join(mine, "stopped.sock"), log, route)
    stopped._stopped = True
    stopped._accept(_FakeListener([TimeoutError()], []))
    retried = ModelProxy(os.path.join(mine, "retried.sock"), log, route)
    failing = _FakeListener([TimeoutError(), OSError(), OSError()], [5, 5, -1])
    retried._accept(failing)
    _expect(failing.results == [], "the accept loop ended at a failure it should pass over")
    closed = []
    class _Client:
        def close(self):
            closed.append(True)
    stopping = ModelProxy(os.path.join(mine, "stopping.sock"), log, route)
    stopping._stopped = True
    stopping._accept(_FakeListener([_Client(), TimeoutError()], []))
    _expect(closed == [True], "a stopped proxy closed an accepted client")
    idle = _Provider.__new__(_Provider)
    idle.running = True
    idle.listener = _FakeListener([TimeoutError(), OSError()], [])
    idle._accept()
    # A provider that stops ends a connection that is still active.
    ending = _Provider()
    held, peer = socket.socketpair()
    OPENED.append(peer.close)
    peer.settimeout(WAIT)
    ending.active.append(held)
    ending.stop()
    _expect(held.fileno() < 0 and peer.recv(1) == b"", "a stopped provider kept a connection")


_SERVE_FIXTURE = """
import http.client, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("sandbox_model", MODULE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
HOME = os.environ["SANDBOX_TEST_HOME"]
PORT = int(os.environ["SANDBOX_TEST_PORT"])

def passwd_home():
    return HOME

def connection(route):
    with open(os.path.join(HOME, "environ"), "w", encoding="utf-8") as handle:
        handle.write(repr(dict(os.environ)))
    return http.client.HTTPConnection("127.0.0.1", PORT, timeout=module.CONNECT_TIMEOUT)

module._passwd_home = passwd_home
module._default_connection = connection
sys.exit(module.main(sys.argv[1:]))
"""


def _environment(home, port):
    return {"PATH": os.environ.get("PATH", os.defpath), "LC_ALL": "C",
            "SANDBOX_TEST_HOME": home, "SANDBOX_TEST_PORT": str(port)}


def _reap(child):
    if child.poll() is None:
        child.kill()
    with contextlib.suppress(Exception):
        child.wait(WAIT)
    for stream in (child.stdin, child.stdout, child.stderr):
        if stream is not None:
            with contextlib.suppress(OSError):
                stream.close()


def _write_serve_fixture(directory):
    path = os.path.join(directory, "serve_fixture.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(f"MODULE = {os.path.abspath(__file__)!r}{_SERVE_FIXTURE}")
    return path


def _serve_words(home):
    return (["serve", "--log", os.path.join(home, "model.log"),
             "--socket", os.path.join(home, "model.sock"), "claude"],
            os.path.join(home, "model.sock"))


def _spawn_serve(fixture, words, home, port, stdin=subprocess.PIPE):
    process = subprocess.Popen(
        [sys.executable, "-I", "-B", fixture, *words], stdin=stdin, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, bufsize=0, env=_environment(home, port))
    OPENED.append(lambda: _reap(process))
    return process


def _expect_ready(process):
    _expect(select.select([process.stdout], [], [], WAIT)[0], "no ready")
    _expect(process.stdout.readline() == b"ready\n", "not ready")


def _unix_client(path):
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    OPENED.append(client.close)
    client.settimeout(WAIT)
    client.connect(path)
    return client


def _case_serve(directory):
    fixture = _write_serve_fixture(directory)
    credential = "made-up-serve-credential-0123456789"
    credential_bytes = credential.encode()
    provider = _Provider()
    home, _config = _make_home(directory, "ok", claude=credential)
    words, socket_path = _serve_words(home)
    process = _spawn_serve(fixture, words, home, provider.port)
    _expect_ready(process)
    with open(f"/proc/{process.pid}/limits", encoding="ascii") as handle:
        line = next(line for line in handle if line.startswith("Max address space"))
    numbers = [int(value) for value in line.split()[3:5]]
    _expect(numbers == [MEMORY_LIMIT, MEMORY_LIMIT],
            f"the address-space limit: {line!r}")
    client = _unix_client(socket_path)
    client.sendall(_post("/v1/messages", body=b"{}"))
    with contextlib.suppress(OSError):
        client.shutdown(socket.SHUT_WR)
    _expect(_answer_parts(_read_all(client))[1] == 200 and len(provider.requests) == 1,
            "the serve answer")
    client.close()
    with open(f"/proc/{process.pid}/cmdline", "rb") as handle:
        _expect(credential_bytes not in handle.read(), "the credential is in the command line")
    if os.geteuid() == 0:
        with open(f"/proc/{process.pid}/environ", "rb") as handle:
            _expect(credential_bytes not in handle.read(), "the credential is in the environment")
    else:
        try:
            with open(f"/proc/{process.pid}/environ", "rb") as handle:
                handle.read()
        except PermissionError:
            pass
        else:
            raise AssertionError("the process's environment was readable")
    with open(os.path.join(home, "environ"), "rb") as handle:
        _expect(credential_bytes not in handle.read(), "the credential is in the environment file")
    process.stdin.close()
    _expect(process.wait(4 * WAIT) == 0 and process.stdout.read() == b"" and
            process.stderr.read() == b"" and not os.path.lexists(socket_path),
            "serve did not end cleanly at the end of its input")
    provider = _Provider()
    home, _config = _make_home(directory, "stream", claude=credential)
    words, socket_path = _serve_words(home)
    first, release = threading.Event(), threading.Event()
    def responder(connection, _request):
        connection.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                           b"5\r\nfirst\r\n")
        first.set()
        release.wait(WAIT)
    provider.respond(responder)
    reader, writer = os.pipe()
    holder = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import time; time.sleep(60)"],
                              pass_fds=(writer,), stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    OPENED.append(lambda: _reap(holder))
    process = _spawn_serve(fixture, words, home, provider.port, stdin=reader)
    os.close(reader)
    os.close(writer)
    _expect_ready(process)
    client = _unix_client(socket_path)
    client.sendall(_post("/v1/messages", body=b"{}"))
    with contextlib.suppress(OSError):
        client.shutdown(socket.SHUT_WR)
    _expect(first.wait(WAIT), "the answer did not start streaming")
    _read_until(client, b"first", WAIT)
    holder.kill()
    holder.wait(WAIT)
    _expect(process.wait(4 * WAIT) == 0 and not os.path.lexists(socket_path),
            "serve did not end cleanly when the pipe holder died")
    release.set()
    client.close()
    fail_home, _config = _make_home(directory, "none")
    words, socket_path = _serve_words(fail_home)
    done = subprocess.run([sys.executable, "-I", "-B", fixture, *words], input=b"",
                          capture_output=True, timeout=4 * WAIT,
                          env=_environment(fail_home, 1))
    expected = b"sandbox model: did not start (the login cannot be read)\n"
    _expect((done.returncode, done.stdout, done.stderr) == (3, b"", expected) and
            not os.path.lexists(socket_path), "a start without a credential")
    wrong_home, _config = _make_home(directory, "words")
    words, _socket = _serve_words(wrong_home)
    for args in (words[:-1], [*words, "claude", "more"],
                 ["serve", *words[3:5], *words[1:3], *words[5:]]):
        done = subprocess.run([sys.executable, "-I", "-B", fixture, *args], input=b"",
                              capture_output=True, timeout=4 * WAIT,
                              env=_environment(wrong_home, 1))
        found = (done.returncode, done.stdout, done.stderr)
        _expect(found == (2, b"", (USAGE + "\n").encode()), f"{args[1:]}: {found}")


CASES = (_case_routes, _case_credentials, _case_passed, _case_kept_in, _case_refused,
         _case_malformed, _case_one_request, _case_answers, _case_refresh, _case_limits,
         _case_start_stop, _case_serve)


def selftest():
    failures = 0
    for number, case in enumerate(CASES, 1):
        directory = tempfile.mkdtemp(prefix="model-", dir="/tmp")
        try:
            case(directory)
        except KeyboardInterrupt:
            raise
        except BaseException as error:  # noqa: BLE001 - a selftest reports any failure
            print(f"FAIL {number}: {type(error).__name__}: {error}"[:300], file=sys.stderr)
            failures += 1
        finally:
            while OPENED:
                with contextlib.suppress(OSError, RuntimeError):
                    OPENED.pop()()
            shutil.rmtree(directory, ignore_errors=True)
    if failures:
        return 1
    print(f"sandbox_model selftest: {len(CASES)} cases pass")
    return 0


def main(args):
    if args == ["--selftest"]:
        return selftest()
    if len(args) in (6, 7) and args[:2] == ["serve", "--log"] and args[3] == "--socket":
        return _serve(args[2], args[4], args[5], args[6] if len(args) == 7 else None)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
