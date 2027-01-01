#!/usr/bin/python3 -I
"""Carry a sandboxed session's connections to GitHub, and refuse every other.

    script/sandbox_egress.py --selftest
    script/sandbox_egress.py forward [--socket PATH] [--model-socket PATH] -- COMMAND [ARG]...

This is a module: `EgressProxy` is an HTTP CONNECT proxy that listens on a Unix socket outside a
sandbox. `script/sandbox run --egress github` uses it. `--selftest` checks it, and `forward` runs
inside the sandbox.

THE HOSTS. It admits `github.com` and `api.github.com` on port 443, as exact names and never as a
pattern or a suffix, and requires the TLS ClientHello after the 200 to name the same host as the
CONNECT target, compared without case. A CONNECT proxy sees the host a client names and then carries
TLS that it cannot read, so it limits a session to a front end and not to a site. A host is admitted
only when its front end was measured not to serve a site of another owner under another TLS name or
`Host`. The front end of `github.com` also serves `gist.github.com`, which is GitHub's own. It
serves that site by `Host` under the TLS name `github.com` too (measured 2026-12-30), so the
comparison of the TLS name does not close it. Measured on 2026-12-24: a request to `github.com` and
one to `api.github.com` that named another site in `Host` got no content of that site, and requests
to `raw.githubusercontent.com`, `ai-gateway.vercel.sh` and `openrouter.ai` did, so those three are
refused. 18 other names were tried on each admitted host.

THE REQUEST. Only the request line is read, and no header is. The proxy answers 400 to a request it
cannot read, 403 to another method, port or host, and 503 above 256 live connections. A refused
host is never resolved. For an admitted CONNECT the proxy answers 200 and reads the first TLS
ClientHello, within HEAD_TIMEOUT and HELLO_LIMIT bytes, requiring its server_name extension to name
the same host as the CONNECT target, compared without case. A ClientHello that names another host,
has no server name, is not a TLS ClientHello, is malformed or does not arrive in time is refused as
`refused tls name`: the client is closed, the upstream is never resolved or connected, and the log
line holds only the CONNECT target, never the name the client sent. An admitted host is resolved
once, a connection is made only to a public address among the answers, and `admitted` is logged
after the name matches and the upstream is connected, and before any byte reaches the upstream.
There is no 502 because the 200 has been sent.

THE DIRECTORIES. The socket is in a directory of its own, mode 0700, that no sandboxed process can
write. `script/sandbox` binds that directory read-only at `/run/egress` in the sandbox, and a
read-only mount does not stop `connect`. The log is outside every directory that the sandbox sees.
`start()` refuses a socket directory that is a symbolic link, is not a directory, is not the
caller's or has any group or other permission. It cannot check what a sandbox mounts, so the caller
has to.

THE FORWARDER. `git`, `gh`, `curl` and opencode reach a proxy at a TCP address and not at a Unix
socket. `forward` is the command that the sandbox's first process starts. It takes `--socket` for
the egress socket on `127.0.0.1:3128` and `--model-socket` for the model socket on `127.0.0.1:3129`,
at least one, and runs COMMAND. It carries each port's connections to its socket. With `--socket`
it sets `HTTPS_PROXY` and `https_proxy` to that address and `NO_PROXY` and `no_proxy` to the
loopback's names, and it removes `HTTP_PROXY`, `http_proxy`, `ALL_PROXY` and `all_proxy`; without
`--socket` it sets no proxy variable and removes them all. It is no part of the boundary: a command
that kills, replaces or goes around it reaches the same socket and gets the same answers, or reaches
nothing. The boundary is the sandbox's lack of a network and the proxy outside. So it decides
nothing, parses nothing and logs nothing.

THE LOG. One line for each request, `<YYYY-MM-DDTHH:MM:SSZ> <method> <target> <outcome>`. It never
holds a header, a path, a query or a byte that the request pattern did not accept. After 10000
refused lines, one line says that further refused requests are not logged; admitted requests always
are.

EXITS. `--selftest`: 0 when every case passes, 1 otherwise. `forward`: the command's own exit
code, 128 plus the number of the signal that ended it, 127 when it is not found, 126 when it cannot
run, 2 on a usage error and 3 when a socket does not answer or its port is taken. Any other use
prints the synopsis and exits 2.

BUGS. The tunnel is TLS from end to end, so the proxy sees the host and not the path, and a session
can send what it can read to any repository its token may write, to a gist, or to an account of its
own on an admitted host. The server name is compared with the target, and the request inside TLS is
not read. The `Host` inside TLS is not compared with the target, so the boundary is what an admitted
front end serves, and GitHub can change that. With an encrypted ClientHello the name compared is the
outer one, and the name inside it is not read. The proxy reads the first ClientHello alone. The
front end of `github.com` answers a ClientHello with no key share with a HelloRetryRequest, and then
answers a second ClientHello that names another host with a ServerHello (measured 2026-12-30). The
proxy does not compare that name. A client with no server name, a ClientHello fragmented past
`HELLO_LIMIT` or slower than `HEAD_TIMEOUT`, is refused. Model hosts,
`raw.githubusercontent.com`, run logs, artifacts, the cargo registry and `rustup` are refused.
There is no idle limit and no byte count. `forward` is for a network namespace of its own, because
both ports are open to every process on the same loopback, and a second forwarder that asks for a
taken one exits 3. A program that reads none of the variables reaches nothing. A command that
itself exits 2, 3, 126 or 127 reads as one of the exits above. Bytes that the command wrote to a
tunnel and did not wait for may be lost when it exits. In `script/sandbox`, `catatonit` is process
1 and `forward` is its child, and the processes that the command leaves behind end with the sandbox
when `forward` exits. A signal that arrives before the handler is installed ends `forward`, so the
command does not start.

Name: provisional, minted 2026-12-24 (UTC) by lane/242-egress-proxy (#242), and `forward`, minted
2026-12-24 (UTC) by lane/242-egress-forwarder (#242), and `--model-socket`, minted 2026-12-30 (UTC)
by lane/1065-sandbox-model (#1085). `HELLO_LIMIT`, `hello_name` and `_read_hello` are provisional,
minted 2026-12-30 (UTC) by lane/1063-egress-proxy (#1063).
"""

import contextlib
import ipaddress
import json
import os
import re
import select
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

GITHUB_HOSTS = frozenset({"github.com", "api.github.com"})
UPSTREAM_PORT = 443
HEAD_LIMIT = 8192
HELLO_LIMIT = 16384
HEAD_TIMEOUT = 10
CONNECT_TIMEOUT = 15
DRAIN_TIMEOUT = 1
CONNECTION_LIMIT = 256
REFUSED_LOG_LIMIT = 10000
FORWARD_PORT = 3128
# Name: provisional, minted 2026-12-30 (UTC) by lane/1065-sandbox-model (#1085).
MODEL_FORWARD_PORT = 3129
PROXY_VARIABLES = ("HTTPS_PROXY", "https_proxy")
NO_PROXY_VARIABLES = ("NO_PROXY", "no_proxy")
REMOVED_VARIABLES = ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")
NO_PROXY = "localhost,127.0.0.1,::1"

REQUEST_LINE = re.compile(r"([A-Z]{1,16}) ([^ ]+) HTTP/1\.[01]", re.ASCII)
TARGET = re.compile(r"([A-Za-z0-9.-]{1,253}):([0-9]{1,5})", re.ASCII)
UNSAFE_NETWORKS = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("::/96"))
REASONS = {400: "Bad Request", 403: "Forbidden", 503: "Service Unavailable"}


def decide(head, hosts):
    """What to do with a request head: `(status, outcome, method, target)`."""
    line = head.split(b"\r\n", 1)[0].decode("latin-1")
    request = REQUEST_LINE.fullmatch(line)
    if not request:
        return 400, "refused malformed request", "-", "-"
    method, target = request.groups()
    if method != "CONNECT":
        return 403, "refused method", method, "-"
    parts = TARGET.fullmatch(target)
    if not parts:
        return 400, "refused malformed target", method, "-"
    name, port = parts.groups()
    if port != "443":
        return 403, "refused port", method, target.lower()
    if name.lower() not in hosts:
        return 403, "refused host", method, target.lower()
    return 200, "admitted", method, target.lower()


def hello_name(data):
    """`(more, name)` for bytes from the client: `more` while `data` is a prefix of a TLS
    ClientHello, `name` the server_name host of a complete one, or `None` when it has none or is
    malformed."""
    def parse_body(body):
        if len(body) <= 34:
            return None
        pos = 34
        def take(size):
            nonlocal pos
            if pos + size > len(body):
                raise ValueError
            chunk = body[pos:pos + size]
            pos += size
            return chunk
        try:
            take(1 + body[pos])
            take(int.from_bytes(take(2), "big"))
            take(1 + body[pos])
            extensions = take(int.from_bytes(take(2), "big"))
        except (IndexError, ValueError):
            return None
        if pos != len(body):
            return None
        found, seen = None, False
        while extensions:
            if len(extensions) < 4:
                return None
            ext_type = int.from_bytes(extensions[:2], "big")
            ext_length = int.from_bytes(extensions[2:4], "big")
            if len(extensions) < 4 + ext_length:
                return None
            extension, extensions = extensions[4:4 + ext_length], extensions[4 + ext_length:]
            if ext_type != 0:
                continue
            if seen:
                return None
            seen = True
            if len(extension) < 2 or int.from_bytes(extension[:2], "big") != len(extension) - 2:
                return None
            cursor, name = 2, None
            while cursor < len(extension):
                if cursor + 3 > len(extension):
                    return None
                kind = extension[cursor]
                length = int.from_bytes(extension[cursor + 1:cursor + 3], "big")
                cursor += 3
                if cursor + length > len(extension) or kind != 0 or name is not None:
                    return None
                name, cursor = extension[cursor:cursor + length], cursor + length
            if not name:
                return None
            try:
                found = name.decode("ascii")
            except UnicodeDecodeError:
                return None
        return found if seen else None
    handshake = bytearray()
    offset = 0
    while True:
        rest = data[offset:]
        if not rest:
            return True, None
        if (rest[0] != 0x16 or (len(rest) > 1 and rest[1] != 0x03)
                or (len(rest) > 2 and rest[2] > 0x04)
                or (len(rest) > 3 and rest[3] > (HELLO_LIMIT >> 8))):
            return False, None
        if len(rest) < 5:
            return True, None
        length = int.from_bytes(rest[3:5], "big")
        if length < 1 or length > HELLO_LIMIT:
            return False, None
        if len(rest) < 5 + length:
            return True, None
        handshake += rest[5:5 + length]
        offset += 5 + length
        if handshake:
            if handshake[0] != 0x01:
                return False, None
            if len(handshake) >= 4:
                message_length = int.from_bytes(handshake[1:4], "big")
                if message_length > HELLO_LIMIT:
                    return False, None
                if len(handshake) >= 4 + message_length:
                    return False, parse_body(bytes(handshake[4:4 + message_length]))


def public_addresses(answers):
    """The `(family, address)` pairs of `socket.getaddrinfo` answers that are public."""
    public = []
    for family, _, _, _, address in answers:
        try:
            ip = ipaddress.ip_address(address[0])
        except ValueError:
            continue
        if not ip.is_global or ip.is_multicast:
            continue
        if ip.version == 6 and (ip.is_site_local or any(ip in net for net in UNSAFE_NETWORKS)):
            continue
        public.append((family, address))
    return public


def connect_public(host):
    """A socket connected to a public address of `host`, resolved once."""
    answers = socket.getaddrinfo(host, UPSTREAM_PORT, type=socket.SOCK_STREAM)
    failure = None
    for family, address in public_addresses(answers):
        upstream = None
        try:
            upstream = socket.socket(family, socket.SOCK_STREAM)
            upstream.settimeout(CONNECT_TIMEOUT)
            upstream.connect(address)
            upstream.settimeout(None)
            upstream.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            return upstream
        except OSError as error:
            failure = error
            if upstream is not None:
                upstream.close()
    raise OSError(f"no public address of {host} answers") from failure


def _shut(connection, how=socket.SHUT_RDWR):
    with contextlib.suppress(OSError):
        connection.shutdown(how)


def _copy(source, destination):
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            destination.sendall(data)
        destination.shutdown(socket.SHUT_WR)
    except OSError:
        _shut(source)
        _shut(destination)


def relay(left, right):
    """Copy both ways until both directions end, each direction in its own thread."""
    back = threading.Thread(target=_copy, args=(right, left), daemon=True)
    back.start()
    _copy(left, right)
    back.join()


def _read_head(client):
    """`(head, rest)`; `(None, b"")` when no whole head arrived within the time and the size; and
    `None` when the connection ended before it sent a byte, which is no request."""
    deadline = time.monotonic() + HEAD_TIMEOUT
    data = b""
    while True:
        end = data.find(b"\r\n\r\n")
        if end >= 0:
            return data[:end + 4], data[end + 4:]
        left = deadline - time.monotonic()
        if len(data) >= HEAD_LIMIT or left <= 0:
            return None, b""
        client.settimeout(left)
        try:
            piece = client.recv(HEAD_LIMIT - len(data))
        except (TimeoutError, socket.timeout):
            return None, b""
        except OSError:
            piece = b""
        if not piece:
            return (None, b"") if data else None
        data += piece


def _read_hello(client, rest):
    """`(more, name, data)` for the first TLS ClientHello after the CONNECT head, with `data` every
    byte read starting with `rest`."""
    deadline = time.monotonic() + HEAD_TIMEOUT
    data = rest
    while True:
        more, name = hello_name(data)
        if not more:
            return False, name, data
        left = deadline - time.monotonic()
        if len(data) >= HELLO_LIMIT or left <= 0:
            return True, None, data
        client.settimeout(left)
        try:
            piece = client.recv(HELLO_LIMIT)
        except OSError:
            return True, None, data
        if not piece:
            return True, None, data
        data += piece


class EgressProxy:
    """A CONNECT proxy on a Unix socket that admits `hosts` alone. See THE DIRECTORIES above."""

    def __init__(self, socket_path, hosts, log_path, connect=connect_public):
        self.socket_path = socket_path
        self.hosts = hosts
        self.log_path = log_path
        self.connect = connect
        # The lock covers the log's descriptor, the refused count, the stopped flag, the live
        # sockets and the count of live connections.
        self._lock = threading.Lock()
        self._log_descriptor = None
        self._refused = 0
        self._noted = False
        self._stopped = False
        self._live = set()
        self._connections = 0
        self._listener = None
        self._acceptor = None

    def start(self):
        if self._listener is not None or self._stopped:
            raise OSError("the proxy was already started")
        directory = os.path.dirname(self.socket_path) or "."
        found = os.lstat(directory)
        if not stat.S_ISDIR(found.st_mode):
            raise OSError(f"the socket directory is not a directory: {directory}")
        if found.st_uid != os.getuid() or found.st_mode & 0o077:
            raise OSError(f"the socket directory is not the caller's alone: {directory}")
        log = os.open(self.log_path,
                      os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        listener = None
        bound = False
        try:
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(self.socket_path)
            bound = True
            os.chmod(self.socket_path, 0o600)
            listener.listen(64)
            # The timeout lets `stop()` wake `accept()`.
            listener.settimeout(0.1)
            self._log_descriptor = log
            self._listener = listener
            self._acceptor = threading.Thread(target=self._accept, args=(listener,), daemon=True)
            self._acceptor.start()
        except BaseException as error:
            self._listener = None
            if listener is not None:
                listener.close()
            if bound:
                os.unlink(self.socket_path)
            os.close(log)
            if isinstance(error, RuntimeError):
                raise OSError(str(error)) from error
            raise

    def stop(self):
        with self._lock:
            listener, self._listener = self._listener, None
            if listener is None:
                return
            self._stopped = True
            for connection in self._live:
                _shut(connection)
            os.close(self._log_descriptor)
        _shut(listener)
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
            connection.close()

    def _serve(self, client):
        try:
            self._handle(client)
        except OSError:
            pass
        finally:
            self._forget(client, counted=True)

    def _handle(self, client):
        request = _read_head(client)
        if request is None:
            return
        head, rest = request
        if head is None:
            self._refuse(client, 400, "refused malformed request", "-", "-")
            return
        status, outcome, method, target = decide(head, self.hosts)
        if status != 200:
            self._refuse(client, status, outcome, method, target)
            return
        host = target.rsplit(":", 1)[0]
        try:
            client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        except OSError:
            with contextlib.suppress(OSError):
                self._log(method, target, "refused tls name", refused=True)
            return
        more, name, data = _read_hello(client, rest)
        if more or name is None or name.lower() != host:
            with contextlib.suppress(OSError):
                self._log(method, target, "refused tls name", refused=True)
            return
        try:
            upstream = self.connect(host)
        except OSError:
            with contextlib.suppress(OSError):
                self._log(method, target, "refused upstream failed", refused=True)
            return
        with self._lock:
            if self._stopped:
                upstream.close()
                return
            self._live.add(upstream)
        try:
            try:
                self._log(method, target, outcome)
            except OSError:
                return
            client.settimeout(None)
            if data:
                upstream.sendall(data)
            relay(client, upstream)
        finally:
            self._forget(upstream)

    def _refuse(self, client, status, outcome, method, target):
        with contextlib.suppress(OSError):
            self._log(method, target, outcome, refused=True)
        body = f"sandbox egress: {outcome}\n".encode()
        answer = (f"HTTP/1.1 {status} {REASONS[status]}\r\nContent-Length: {len(body)}\r\n"
                  "Connection: close\r\n\r\n").encode() + body
        with contextlib.suppress(OSError):
            client.settimeout(DRAIN_TIMEOUT)
            client.sendall(answer)
            # Read what is left, so that closing with unread bytes does not destroy the answer.
            client.shutdown(socket.SHUT_WR)
            deadline = time.monotonic() + DRAIN_TIMEOUT
            while (left := deadline - time.monotonic()) > 0:
                client.settimeout(left)
                if not client.recv(65536):
                    break

    def _log(self, method, target, outcome, refused=False):
        with self._lock:
            if self._stopped:
                raise OSError("the proxy is stopped")
            if refused and self._refused >= REFUSED_LOG_LIMIT:
                if self._noted:
                    return
                self._noted = True
                method, target, outcome = "-", "-", "further refused requests are not logged"
            elif refused:
                self._refused += 1
            moment = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            line = f"{moment} {method} {target} {outcome}\n".encode("ascii")
            if os.write(self._log_descriptor, line) != len(line):
                raise OSError("the log line was cut short")


def forward_environment(environ, port):
    """A copy of `environ` that names the forwarder at `port` as the one proxy, or names no proxy
    when `port` is `None`."""
    environment = dict(environ)
    if port is None:
        for name in (*PROXY_VARIABLES, *NO_PROXY_VARIABLES, *REMOVED_VARIABLES):
            environment.pop(name, None)
        return environment
    for name in PROXY_VARIABLES:
        environment[name] = f"http://127.0.0.1:{port}"
    for name in NO_PROXY_VARIABLES:
        environment[name] = NO_PROXY
    for name in REMOVED_VARIABLES:
        environment.pop(name, None)
    return environment


def _connect_unix(path):
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.connect(path)
    except BaseException:
        connection.close()
        raise
    return connection


def _carry(client, path):
    upstream = None
    try:
        upstream = _connect_unix(path)
        relay(client, upstream)
    except (OSError, RuntimeError):
        pass
    finally:
        if upstream is not None:
            upstream.close()
        client.close()


def _accept_forward(listener, path):
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            time.sleep(0.05)
            continue
        try:
            threading.Thread(target=_carry, args=(client, path), daemon=True).start()
        except RuntimeError:
            client.close()


def _wait_for(process):
    """Reap every child until `process` ends, and return its exit code."""
    # Not `process.wait()`: when it is process 1 the forwarder inherits every orphan in the
    # sandbox, and each one stays a zombie until this process reaps it.
    while True:
        pid, status = os.wait()
        if pid == process.pid:
            process.returncode = os.waitstatus_to_exitcode(status)
            return process.returncode


def forward(egress_path, model_path, command):
    """Run `command` with a loopback proxy that leads to the egress socket at `egress_path` and the
    model socket at `model_path`, either of which may be `None`: its exit code."""
    holder = {"process": None, "signal": None}

    # This does not call `poll()`, which would reap the command behind `_wait_for`. No signal is
    # blocked while the command starts, since a child inherits a blocked mask.
    def handle(signum, _frame):
        process = holder["process"]
        if process is None:
            holder["signal"] = signum
            return
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                os.kill(process.pid, signum)

    # An ignored SIGCHLD is inherited, and the kernel then reaps a child before its code is read.
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, handle)
    listeners = []
    port = None
    try:
        for path, wanted, egress in ((egress_path, FORWARD_PORT, True),
                                     (model_path, MODEL_FORWARD_PORT, False)):
            if path is None:
                continue
            _connect_unix(path).close()
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listeners.append(listener)
            listener.bind(("127.0.0.1", wanted))
            listener.listen(64)
            if egress:
                port = listener.getsockname()[1]
            threading.Thread(target=_accept_forward, args=(listener, path), daemon=True).start()
    except (OSError, RuntimeError) as error:
        for listener in listeners:
            with contextlib.suppress(OSError):
                listener.close()
        reason = getattr(error, "strerror", None) or error
        print(f"sandbox egress: did not start ({reason})", file=sys.stderr)
        return 3
    if holder["signal"] is not None:
        return 128 + holder["signal"]
    try:
        process = subprocess.Popen(command, env=forward_environment(os.environ, port))
    except OSError as error:
        print(f"sandbox egress: did not run {command[0]} ({error.strerror or error})",
              file=sys.stderr)
        return 127 if isinstance(error, FileNotFoundError) else 126
    holder["process"] = process
    if holder["signal"] is not None:
        with contextlib.suppress(ProcessLookupError):
            os.kill(process.pid, holder["signal"])
    code = _wait_for(process)
    return 128 - code if code < 0 else code


# The self-test. Every case talks to the loopback and to Unix sockets in a temporary directory.

WAIT = 5  # seconds that a test socket waits before its case fails
OPENED = []  # what to stop or close after each case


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


def _free_port():
    """A port on the loopback that is free now."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]
    finally:
        listener.close()


def _listener():
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    OPENED.append(listener.close)
    listener.bind(("127.0.0.1", 0))
    listener.listen(16)
    listener.settimeout(WAIT)
    return listener


class _Rig:
    """A started proxy, its upstream on the loopback and the clients of both."""

    def __init__(self, directory, connect=None):
        os.mkdir(os.path.join(directory, "s"), 0o700)
        self.path = os.path.join(directory, "s", "egress.sock")
        self.log = os.path.join(directory, "egress.log")
        self.upstream = _listener()
        self.calls = []
        self.proxy = EgressProxy(self.path, GITHUB_HOSTS, self.log, connect or self.connect)
        self.proxy.start()
        OPENED.append(self.proxy.stop)

    def connect(self, host):
        self.calls.append(host)
        return socket.create_connection(self.upstream.getsockname())

    def client(self, send=b""):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        OPENED.append(client.close)
        client.settimeout(WAIT)
        client.connect(self.path)
        with contextlib.suppress(OSError):
            client.sendall(send)
        return client

    def accept(self):
        connection, _ = self.upstream.accept()
        OPENED.append(connection.close)
        connection.settimeout(WAIT)
        return connection

    def ask(self, request):
        client = self.client(request)
        answer = _read_all(client)
        client.close()
        return answer

    def tunnel(self, host="github.com", early=b"", hello=None):
        if hello is None:
            hello = _client_hello(host)
        client = self.client(_connect_head(host + ":443") + hello + early)
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            piece = client.recv(1)
            _expect(piece, f"the tunnel did not open: {head!r}")
            head += piece
        _expect(head == b"HTTP/1.1 200 Connection established\r\n\r\n", f"answer {head!r}")
        upstream = self.accept()
        _expect(_read_exact(upstream, len(hello)) == hello, "the hello did not reach the upstream")
        return client, upstream

    def lines(self):
        with open(self.log, encoding="ascii") as handle:
            return handle.read().splitlines()


def _connect_head(target, *headers):
    lines = [f"CONNECT {target} HTTP/1.1", *headers, "", ""]
    return "\r\n".join(lines).encode()


def _tls_record(payload):
    return b"\x16\x03\x01" + len(payload).to_bytes(2, "big") + payload


def _client_hello(name, *, split=False, names=None, extensions=None, extra=b"",
                  handshake_type=1, message_length=None):
    if extensions is None:
        if names is None:
            names = [(0, name.encode())] if name is not None else []
        entries = b"".join(bytes([kind]) + len(value).to_bytes(2, "big") + value
                           for kind, value in names)
        extensions = (b"\x00\x00" + (len(entries) + 2).to_bytes(2, "big")
                      + len(entries).to_bytes(2, "big") + entries) if names else b""
    body = (b"\x03\x03" + bytes(32) + b"\x00\x00\x02\x00\x2f\x01\x00"
            + len(extensions).to_bytes(2, "big") + extensions)
    length = len(body) if message_length is None else message_length
    message = bytes([handshake_type]) + length.to_bytes(3, "big") + body
    if split:
        middle = len(message) // 2
        return _tls_record(message[:middle]) + _tls_record(message[middle:]) + extra
    return _tls_record(message) + extra


def _read_all(connection):
    data = b""
    while True:
        try:
            piece = connection.recv(65536)
        except ConnectionResetError:
            return data
        if not piece:
            return data
        data += piece


def _read_exact(connection, size):
    data = bytearray()
    while len(data) < size:
        piece = connection.recv(size - len(data))
        _expect(piece, f"end of file after {len(data)} of {size} bytes")
        data += piece
    return bytes(data)


def _expect_answer(answer, status, outcome):
    body = f"sandbox egress: {outcome}\n".encode()
    expected = (f"HTTP/1.1 {status} {REASONS[status]}\r\nContent-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n").encode() + body
    _expect(answer == expected, f"expected {status} {outcome}, read {answer!r}")


def _carries(client, upstream):
    client.sendall(b"ping")
    _expect(_read_exact(upstream, 4) == b"ping", "client to upstream")
    upstream.sendall(b"pong")
    _expect(_read_exact(client, 4) == b"pong", "upstream to client")


def _case_hosts(directory):
    _expect(GITHUB_HOSTS == frozenset({"github.com", "api.github.com"}), f"{set(GITHUB_HOSTS)}")


def _case_admitted(directory):
    expected = (200, "admitted", "CONNECT", "api.github.com:443")
    for target in ("api.github.com:443", "API.GitHub.COM:443"):
        for headers in ((), ("Host: example.net:443",)):
            found = decide(_connect_head(target, *headers), GITHUB_HOSTS)
            _expect(found == expected, f"{target} {headers}: {found}")
    found = decide(_connect_head("example.net:443", "Host: api.github.com:443"), GITHUB_HOSTS)
    _expect(found[:2] == (403, "refused host"), f"Host admitted another target: {found}")


def _case_refused(directory):
    hosts = ["raw.githubusercontent.com", "ai-gateway.vercel.sh", "openrouter.ai",
             "api.github.com.", "notgithub.com", "x.github.com", "github.com.example.net",
             "140.82.112.3"]
    table = [(f"CONNECT {host}:443 HTTP/1.1", (403, "refused host", "CONNECT", f"{host}:443"))
             for host in hosts]
    table += [(f"CONNECT github.com:{port} HTTP/1.1",
               (403, "refused port", "CONNECT", f"github.com:{port}"))
              for port in ("80", "22", "0443")]
    table += [(f"CONNECT {target} HTTP/1.1", (400, "refused malformed target", "CONNECT", "-"))
              for target in ("[2606:4700::1111]:443", "a@github.com:443", "github.com",
                             "github.com:44\u0663")]
    table.append(("GET http://github.com/ HTTP/1.1", (403, "refused method", "GET", "-")))
    table += [(line, (400, "refused malformed request", "-", "-"))
              for line in ("CONNECT  github.com:443 HTTP/1.1", "",
                           "CONNECT github.com:443 HTTP/2.0",
                           "CONNECT github.com:443 HTTP/1.1\nHost: github.com")]
    for line, expected in table:
        found = decide(f"{line}\r\n\r\n".encode(), GITHUB_HOSTS)
        _expect(found == expected, f"{line!r}: {found}")


def _case_addresses(directory):
    def answer(address):
        if ":" in address:
            return socket.AF_INET6, socket.SOCK_STREAM, 6, "", (address, 443, 0, 0)
        return socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)

    for address in ("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.1.1",
                    "0.0.0.0", "224.0.1.1", "::1", "::", "fe80::1", "ff0e::1", "fec0::1",
                    "fc00::1", "fd12::1", "64:ff9b::7f00:1", "::7f00:1", "not-an-address"):
        found = public_addresses([answer(address)])
        _expect(found == [], f"kept {address}: {found}")
    found = public_addresses([answer(a) for a in ("10.0.0.1", "8.8.8.8", "2606:4700::1111")])
    _expect(found == [(socket.AF_INET, ("8.8.8.8", 443)),
                      (socket.AF_INET6, ("2606:4700::1111", 443, 0, 0))], f"{found}")


def _case_tunnel(directory):
    rig = _Rig(directory)
    client, upstream = rig.tunnel(early=b"early")
    _expect(rig.calls == ["github.com"], f"connected to {rig.calls}")
    _expect(_read_exact(upstream, 5) == b"early", "the bytes after the head")
    _carries(client, upstream)
    client.shutdown(socket.SHUT_WR)
    _expect(upstream.recv(1) == b"", "the client's end of file did not arrive")
    upstream.sendall(b"after")
    _expect(_read_exact(client, 5) == b"after", "after the client's end of file")
    upstream.close()
    _expect(client.recv(1) == b"", "the upstream's end of file did not arrive")

    with _patched(HEAD_TIMEOUT=0.3):
        client, upstream = rig.tunnel()
        time.sleep(0.6)
        _carries(client, upstream)

    # Each side starts to send before either reads. The upstream then reads all of its share
    # while the client still reads nothing, so one direction is blocked while the other goes on.
    client, upstream = rig.tunnel()
    size = 4 * 1024 * 1024
    unsent = []

    def send(connection, byte):
        try:
            connection.sendall(byte * size)
        except OSError as error:
            unsent.append(error)

    senders = [threading.Thread(target=send, args=pair, daemon=True)
               for pair in ((client, b"c"), (upstream, b"u"))]
    for sender in senders:
        sender.start()
    time.sleep(0.3)
    _expect(_read_exact(upstream, size) == b"c" * size, "4 MB to the upstream")
    _expect(_read_exact(client, size) == b"u" * size, "4 MB to the client")
    for sender in senders:
        sender.join(WAIT)
    _expect(not unsent, f"a send failed: {unsent}")


def _case_no_connect(directory):
    rig = _Rig(directory)
    _expect_answer(rig.ask(_connect_head("openrouter.ai:443")), 403, "refused host")
    _expect(rig.calls == [], f"connected to {rig.calls}")


def _case_failures(directory):
    def fail(host):
        raise OSError("no route")

    for name in ("upstream", "log"):
        os.mkdir(os.path.join(directory, name))
    rig = _Rig(os.path.join(directory, "upstream"), connect=fail)
    answer = rig.ask(_connect_head("github.com:443") + _client_hello("github.com"))
    _expect(answer == b"HTTP/1.1 200 Connection established\r\n\r\n", f"answer {answer!r}")
    _expect(rig.lines()[-1].endswith("CONNECT github.com:443 refused upstream failed"),
            f"{rig.lines()}")

    rig = _Rig(os.path.join(directory, "log"))
    # From here each write to the log fails: its descriptor is open for reading only.
    unwritable = os.open(os.devnull, os.O_RDONLY)
    os.dup2(unwritable, rig.proxy._log_descriptor)
    os.close(unwritable)
    answer = rig.ask(_connect_head("github.com:443") + _client_hello("github.com"))
    _expect(answer == b"HTTP/1.1 200 Connection established\r\n\r\n", f"answer {answer!r}")
    _expect(rig.accept().recv(5) == b"", "the upstream is not closed, or a tunnel opened")
    _expect_answer(rig.ask(_connect_head("openrouter.ai:443")), 403, "refused host")

    # A connection that resets before its head ends is no request.
    class _BrokenConnection:
        def settimeout(self, _timeout):
            pass
        def recv(self, _size):
            raise OSError("reset")
    _expect(_read_head(_BrokenConnection()) is None, "a reset head is a request")

    # A client that cannot be answered fails the 200 write, and the handler reports it.
    class _RefusingConnection:
        def __init__(self, request):
            self.request = request
        def settimeout(self, _timeout):
            pass
        def recv(self, _size):
            data, self.request = self.request, b""
            return data
        def sendall(self, _data):
            raise OSError("closed")
    proxy = EgressProxy(os.path.join(directory, "refusing.sock"), GITHUB_HOSTS,
                        os.path.join(directory, "refusing.log"))
    refused = []
    proxy._log = lambda *args, **kwargs: refused.append((args, kwargs))
    proxy._handle(_RefusingConnection(_connect_head("github.com:443")))
    _expect(refused == [(("CONNECT", "github.com:443", "refused tls name"), {"refused": True})],
            f"a client that could not be answered logged {refused}")

    # An OSError out of the handler ends the serving thread and forgets its client.
    class _ClosedConnection:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True
    broken = EgressProxy(os.path.join(directory, "broken.sock"), GITHUB_HOSTS,
                         os.path.join(directory, "broken.log"))
    def raising(_client):
        raise OSError("broken")
    broken._handle = raising
    connection = _ClosedConnection()
    broken._serve(connection)
    _expect(connection.closed, "a broken handler did not close its client")


def _case_head(directory):
    rig = _Rig(directory)
    with _patched(DRAIN_TIMEOUT=0.3):
        answer = rig.ask(b"CONNECT " + b"a" * (1 << 20))
        _expect_answer(answer, 400, "refused malformed request")
        with _patched(HEAD_TIMEOUT=0.5):
            # A client that sends nothing is ended by the time limit of its one read.
            _expect_answer(rig.ask(b""), 400, "refused malformed request")
            client = rig.client(b"CONNECT")
            began = time.monotonic()
            while time.monotonic() - began < 2:
                if select.select([client], [], [], 0.1)[0]:
                    break
                with contextlib.suppress(OSError):
                    client.send(b"a")
            took = time.monotonic() - began
            _expect_answer(_read_all(client), 400, "refused malformed request")
            _expect(took < 1.5, f"the head's limit did not end it: {took:.1f} seconds")


def _case_limit(directory):
    with _patched(CONNECTION_LIMIT=2, DRAIN_TIMEOUT=0.3):
        rig = _Rig(directory)
        first = rig.client()
        rig.client()
        log = rig.proxy._log

        def slow_log(*args, **kwargs):
            time.sleep(0.1)  # so that the request has arrived when the proxy answers
            log(*args, **kwargs)

        rig.proxy._log = slow_log
        request = _connect_head("openrouter.ai:443")
        _expect_answer(rig.ask(request), 503, "refused too many connections")
        _expect(rig.lines()[-1].endswith(" - - refused too many connections"), f"{rig.lines()}")
        first.close()
        deadline = time.monotonic() + 2
        # The loop always runs once, so the lines that run do not depend on when the slot is free.
        answer = b"HTTP/1.1 503"
        while answer.startswith(b"HTTP/1.1 503") and time.monotonic() < deadline:
            time.sleep(0.05)
            answer = rig.ask(request)
        _expect_answer(answer, 403, "refused host")


def _case_log(directory):
    headers = ("Host: canary-host.example", "Proxy-Authorization: Basic canary-secret")
    with _patched(REFUSED_LOG_LIMIT=3, DRAIN_TIMEOUT=0.3):
        rig = _Rig(directory)
        client, upstream = rig.tunnel()
        client.close()
        upstream.close()
        for request in (
                _connect_head("openrouter.ai:443", *headers),
                "\r\n".join(["GET /canary-path?canary-query HTTP/1.1", *headers, "", ""]).encode(),
                _connect_head("canary-user@github.com:443", *headers),
                _connect_head("github.com:80", *headers),
                _connect_head("github.com:22", *headers)):
            rig.ask(request)
        hello = _client_hello("API.GitHub.COM")
        client = rig.client(_connect_head("API.github.com:443", *headers) + hello)
        _expect(client.recv(12) == b"HTTP/1.1 200", "the admitted request after the limit")
        upstream = rig.accept()
        _expect(_read_exact(upstream, len(hello)) == hello, "the hello did not reach the upstream")
        lines = rig.lines()
    form = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (.*)")
    matches = [form.fullmatch(line) for line in lines]
    _expect(all(matches), f"a line without the time: {lines}")
    found = [match.group(1) for match in matches]
    _expect(found == ["CONNECT github.com:443 admitted",
                      "CONNECT openrouter.ai:443 refused host",
                      "GET - refused method",
                      "CONNECT - refused malformed target",
                      "- - further refused requests are not logged",
                      "CONNECT api.github.com:443 admitted"], f"{found}")
    _expect("canary" not in "".join(lines), "a header, path or user part is in the log")
    mode = stat.S_IMODE(os.stat(rig.log).st_mode)
    _expect(mode == 0o600, f"the log's mode is {mode:o}")
    os.mkdir(os.path.join(directory, "t"), 0o700)
    link = os.path.join(directory, "link.log")
    os.symlink(rig.log, link)
    proxy = EgressProxy(os.path.join(directory, "t", "egress.sock"), GITHUB_HOSTS, link)
    OPENED.append(proxy.stop)
    try:
        proxy.start()
    except OSError:
        return
    raise AssertionError("a log path that is a symbolic link was accepted")


def _case_start(directory):
    deadline = time.monotonic() + WAIT
    busy = True  # so that the loop always runs once, whatever the threads do
    while busy and time.monotonic() < deadline:
        time.sleep(0.02)  # threads of earlier cases still close descriptors
        busy = threading.active_count() > 1
    real, wide, taken = (os.path.join(directory, name) for name in ("real", "wide", "taken"))
    for path in (real, wide, taken):
        os.mkdir(path, 0o700)
    os.chmod(wide, 0o750)
    link = os.path.join(directory, "link")
    os.symlink(real, link)
    existing = os.path.join(taken, "egress.sock")
    with open(existing, "w", encoding="ascii") as handle:
        handle.write("keep")
    log = os.path.join(directory, "egress.log")
    for label, parent in (("a symbolic link", link), ("mode 0750", wide), ("taken", taken)):
        proxy = EgressProxy(os.path.join(parent, "egress.sock"), GITHUB_HOSTS, log)
        before = set(os.listdir("/dev/fd"))
        try:
            proxy.start()
        except OSError:
            pass
        else:
            OPENED.append(proxy.stop)
            raise AssertionError(f"start accepted: {label}")
        left = set(os.listdir("/dev/fd")) - before
        _expect(not left, f"{label}: descriptors {left} are still open")
    for path in (real, wide):
        _expect(os.listdir(path) == [], f"a socket was left in {os.path.basename(path)}")
    with open(existing, encoding="ascii") as handle:
        _expect(handle.read() == "keep", "the file at the socket path changed")
    _refuses_another_user(real, log)
    _starts_once(directory)


def _refuses_another_user(parent, log):
    proxy = EgressProxy(os.path.join(parent, "egress.sock"), GITHUB_HOSTS, log)
    before = set(os.listdir("/dev/fd"))
    getuid = os.getuid
    other = getuid() + 1
    try:
        os.getuid = lambda: other
        proxy.start()
    except OSError:
        pass
    else:
        OPENED.append(proxy.stop)
        raise AssertionError("start accepted a directory of another user")
    finally:
        os.getuid = getuid
    left = set(os.listdir("/dev/fd")) - before
    _expect(not left, f"another user: descriptors {left} are still open")
    _expect(os.listdir(parent) == [], "another user: a socket was left")


def _starts_once(directory):
    once = os.path.join(directory, "once")
    os.mkdir(once)
    rig = _Rig(once)

    def raises():
        try:
            rig.proxy.start()
        except OSError:
            return True
        OPENED.append(rig.proxy.stop)
        return False

    _expect(raises(), "a running proxy started again")
    _expect_answer(rig.ask(_connect_head("openrouter.ai:443")), 403, "refused host")
    rig.proxy.stop()
    _expect(not os.path.lexists(rig.path), "stop did not end the proxy after a second start")
    _expect(raises(), "a stopped proxy started again")


def _case_stop(directory):
    for name in ("live", "blocked", "silent"):
        os.mkdir(os.path.join(directory, name))
    rig = _Rig(os.path.join(directory, "live"))
    client, upstream = rig.tunnel()
    rig.proxy.stop()
    rig.proxy.stop()
    _expect(client.recv(1) == b"" and upstream.recv(1) == b"", "the tunnel is still open")
    _expect(not os.path.lexists(rig.path), "the socket file is still there")

    entered, release = threading.Event(), threading.Event()

    def blocked(host):
        entered.set()
        release.wait(WAIT)
        return rig.connect(host)

    rig = _Rig(os.path.join(directory, "blocked"), connect=blocked)
    OPENED.append(release.set)
    rig.client(_connect_head("github.com:443") + _client_hello("github.com"))
    _expect(entered.wait(WAIT), "connect was not called")
    stopper = threading.Thread(target=rig.proxy.stop, daemon=True)
    stopper.start()
    stopper.join(2)
    _expect(not stopper.is_alive(), "stop waits for connect")
    number = rig.proxy._log_descriptor
    victim = os.path.join(directory, "victim")
    descriptor = os.open(victim, os.O_WRONLY | os.O_CREAT, 0o600)
    if descriptor != number:
        os.dup2(descriptor, number)
        os.close(descriptor)
    try:
        release.set()
        _expect(rig.accept().recv(5) == b"", "the upstream is not closed, or a tunnel opened")
        _expect(os.path.getsize(victim) == 0, "written to the log's old descriptor number")
    finally:
        os.close(number)
    rig.proxy._acceptor.join(2)
    _expect(not rig.proxy._acceptor.is_alive(), "the accepting thread has not ended")

    rig = _Rig(os.path.join(directory, "silent"))
    client = rig.client(_connect_head("github.com:443"))
    head = b""
    while not head.endswith(b"\r\n\r\n"):
        piece = client.recv(1)
        _expect(piece, f"the tunnel did not open: {head!r}")
        head += piece
    _expect(head == b"HTTP/1.1 200 Connection established\r\n\r\n", f"answer {head!r}")
    rig.proxy.stop()
    _expect(client.recv(1) == b"", "the silent client is still open")
    rig.proxy._acceptor.join(2)
    _expect(not rig.proxy._acceptor.is_alive(), "the accepting thread has not ended")


def _case_loopback(directory):
    listener = _listener()
    port = listener.getsockname()[1]
    resolve = socket.getaddrinfo

    def loopback(*args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    socket.getaddrinfo = loopback
    try:
        with _patched(UPSTREAM_PORT=port):
            try:
                connect_public("github.com").close()
            except OSError:
                pass
            else:
                raise AssertionError("connected to a loopback address")
    finally:
        socket.getaddrinfo = resolve
    listener.settimeout(0.3)
    try:
        listener.accept()[0].close()
    except (TimeoutError, socket.timeout):
        pass
    else:
        raise AssertionError("the listener accepted a connection")
    _resolves_once()


def _recorded(answered):
    """`connect_public` with each resolution answered by `answered(count)` and no socket made:
    `(resolutions, sockets)`, where a socket records its calls. The first of two or more
    addresses of one answer refuses the connection."""
    resolutions, sockets = [], []

    def resolve_as_told(*args, **kwargs):
        resolutions.append(args)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))
                for address in answered(len(resolutions))]

    class Recorder:
        def __init__(self, *args):
            self.connected, self.timeouts, self.options, self.closed = [], [], [], False
            sockets.append(self)

        def connect(self, address):
            self.connected.append(address)
            if len(sockets) == 1 and len(answered(1)) > 1:
                raise OSError("refused")

        def settimeout(self, value):
            self.timeouts.append(value)

        def setsockopt(self, *args):
            self.options.append(args)

        def close(self):
            self.closed = True

    resolve, make = socket.getaddrinfo, socket.socket
    try:
        socket.getaddrinfo, socket.socket = resolve_as_told, Recorder
        returned = connect_public("github.com")
    finally:
        socket.getaddrinfo, socket.socket = resolve, make
    _expect(returned is sockets[-1], "the socket returned is not the one connected last")
    return resolutions, sockets


def _resolves_once():
    """The name is public when first resolved and the loopback ever after."""
    resolutions, sockets = _recorded(lambda count: ["8.8.8.8" if count == 1 else "127.0.0.1"])
    _expect(len(resolutions) == 1, f"resolved {len(resolutions)} times")
    connected = [address for made in sockets for address in made.connected]
    _expect(connected == [("8.8.8.8", 443)], f"connected to {connected}")
    timeouts, options = sockets[-1].timeouts, sockets[-1].options
    _expect(timeouts == [CONNECT_TIMEOUT, None], f"timeouts {timeouts}")
    _expect(options == [(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)], f"options {options}")

    _, sockets = _recorded(lambda count: ["8.8.8.8", "1.1.1.1"])
    connected = [made.connected for made in sockets]
    _expect(connected == [[("8.8.8.8", 443)], [("1.1.1.1", 443)]], f"connected to {connected}")
    _expect(sockets[0].closed and not sockets[1].closed, "the socket that failed is not closed")


# Runs the command line in a child, so that signals and exit codes are the real ones.
_DRIVER = """import sys
sys.path.insert(0, sys.argv[1])
import sandbox_egress as egress
egress.FORWARD_PORT = 0
egress.MODEL_FORWARD_PORT = 0
{before}
sys.exit(egress.main(sys.argv[2:]))
"""


def _forward(path, command, before="", model=None, **options):
    """A child that runs `forward`, in a process group of its own."""
    words = ["forward"]
    if model is not None:
        words += ["--model-socket", model]
    if path is not None:
        words += ["--socket", path]
    words += ["--", *command]
    child = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", _DRIVER.format(before=before),
         os.path.dirname(os.path.abspath(__file__)), *words],
        start_new_session=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, **options)

    def end():
        with contextlib.suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        for pipe in (child.stdin, child.stdout, child.stderr):
            with contextlib.suppress(OSError):
                pipe.close()

    OPENED.append(end)
    return child


def _finish(child, send=None):
    """`(exit code, standard output, standard error)`."""
    output, errors = child.communicate(send, timeout=4 * WAIT)
    return child.returncode, output, errors


def _ready(stream):
    _expect(select.select([stream], [], [], 4 * WAIT)[0], "no `ready` in time")
    line = stream.readline()
    _expect(line == b"ready\n", f"read {line!r} and not `ready`")


def _shell(script):
    return ["/bin/sh", "-c", script]


def _python(script):
    return [sys.executable, "-I", "-c", script]


def _case_variables(directory):
    _expect(FORWARD_PORT == 3128, f"the port is {FORWARD_PORT}")
    _expect(MODEL_FORWARD_PORT == 3129, f"the model port is {MODEL_FORWARD_PORT}")
    environment = {name: "http://old.example:1"
                   for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")}
    environment.update(PATH=os.environ.get("PATH", os.defpath), NO_PROXY="old", no_proxy="old",
                       HTTPS_PROXY="old", https_proxy="old", KEEP="1")
    cleared = forward_environment(environment, None)
    _expect(not [name for name in cleared if name.lower().endswith("proxy")],
            f"a proxy variable remains: {cleared}")
    _expect(cleared.get("KEEP") == "1", "forward_environment dropped KEEP")
    rig = _Rig(directory)
    script = "import json, os; print(json.dumps(dict(os.environ)))"
    code, output, errors = _finish(_forward(rig.path, _python(script), env=environment))
    _expect(code == 0, f"exit {code}: {errors!r}")
    found = json.loads(output)
    proxies = {name: value for name, value in found.items() if name.lower().endswith("proxy")}
    address = proxies.get("HTTPS_PROXY", "")
    _expect(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]*", address), f"{proxies}")
    local = "localhost,127.0.0.1,::1"
    _expect(proxies == {"HTTPS_PROXY": address, "https_proxy": address, "NO_PROXY": local,
                        "no_proxy": local}, f"{proxies}")
    _expect(found.get("KEEP") == "1", "another variable did not arrive")
    model_port = _free_port()
    refused = """
import os, socket, sys
port = int(os.environ["TEST_MODEL_PORT"])
try:
    socket.create_connection(("127.0.0.1", port), timeout=5)
except ConnectionRefusedError:
    pass
else:
    sys.exit("the model port answered")
"""
    code, output, errors = _finish(_forward(
        rig.path, _python(refused), f"egress.MODEL_FORWARD_PORT = {model_port}",
        env={"PATH": os.environ.get("PATH", os.defpath), "TEST_MODEL_PORT": str(model_port)}))
    _expect((code, output, errors) == (0, b"", b""),
            f"a model port without --model-socket: exit {code}: {output!r} {errors[-200:]!r}")


def _case_model(directory):
    server_path = os.path.join(directory, "model.sock")
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(server_path)
    listener.listen(16)
    pings = []
    lock = threading.Lock()

    def serve(connection):
        with connection, contextlib.suppress(OSError):
            connection.settimeout(WAIT)
            if connection.recv(4) == b"ping":
                with lock:
                    pings.append(1)
                connection.sendall(b"pong")

    def accept():
        with contextlib.suppress(OSError):
            while True:
                connection, _ = listener.accept()
                threading.Thread(target=serve, args=(connection,), daemon=True).start()

    def stop():
        with contextlib.suppress(OSError):
            listener.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            listener.close()

    OPENED.append(stop)
    threading.Thread(target=accept, daemon=True).start()

    only = """
import os, socket, sys
assert not [name for name in os.environ if name.lower().endswith("proxy")], os.environ
model_port = int(os.environ["TEST_MODEL_PORT"])
egress_port = int(os.environ["TEST_EGRESS_PORT"])
with socket.create_connection(("127.0.0.1", model_port), timeout=5) as made:
    made.sendall(b"ping")
    assert made.recv(4) == b"pong"
try:
    socket.create_connection(("127.0.0.1", egress_port), timeout=5)
except ConnectionRefusedError:
    pass
else:
    sys.exit("the egress port answered")
"""
    model_port, egress_port = _free_port(), _free_port()
    before = (f"egress.MODEL_FORWARD_PORT = {model_port}\n"
              f"egress.FORWARD_PORT = {egress_port}")
    env = {"PATH": os.environ.get("PATH", os.defpath),
           "TEST_MODEL_PORT": str(model_port), "TEST_EGRESS_PORT": str(egress_port)}
    code, output, errors = _finish(
        _forward(None, _python(only), before, model=server_path, env=env))
    _expect((code, output, errors) == (0, b"", b""),
            f"model only: exit {code}: {output!r} {errors[-200:]!r}")
    _expect(len(pings) == 1, f"model only: {len(pings)} pings")

    rig = _Rig(directory)
    both = """
import os, socket, sys
model_port = int(os.environ["TEST_MODEL_PORT"])
with socket.create_connection(("127.0.0.1", model_port), timeout=5) as made:
    made.sendall(b"ping")
    assert made.recv(4) == b"pong"
egress_port = int(os.environ["HTTPS_PROXY"].rsplit(":", 1)[1])
with socket.create_connection(("127.0.0.1", egress_port), timeout=5) as made:
    made.sendall(b"CONNECT example.net:443 HTTP/1.1\\r\\n\\r\\n")
    answer = b""
    while len(answer) < len(b"HTTP/1.1 403 "):
        piece = made.recv(65536)
        assert piece, answer
        answer += piece
    assert answer.startswith(b"HTTP/1.1 403 "), answer
"""
    model_port = _free_port()
    env = {"PATH": os.environ.get("PATH", os.defpath), "TEST_MODEL_PORT": str(model_port)}
    code, output, errors = _finish(_forward(
        rig.path, _python(both), f"egress.MODEL_FORWARD_PORT = {model_port}",
        model=server_path, env=env))
    _expect((code, output, errors) == (0, b"", b""),
            f"both: exit {code}: {output!r} {errors[-200:]!r}")
    _expect(len(pings) == 2, f"both: {len(pings)} pings")


_TWO_HOPS = """
import os, socket, sys
port = int(os.environ["HTTPS_PROXY"].rsplit(":", 1)[1])

def connect(target):
    made = socket.create_connection(("127.0.0.1", port), timeout=5)
    made.sendall(f"CONNECT {target} HTTP/1.1\\r\\n\\r\\n".encode())
    return made

def read(connection, size):
    data = b""
    while len(data) < size:
        piece = connection.recv(size - len(data))
        assert piece, data
        data += piece
    return data

first = connect("github.com:443")
opened = b"HTTP/1.1 200 Connection established\\r\\n\\r\\n"
assert read(first, len(opened)) == opened
hello = HELLO
first.sendall(hello)
first.sendall(b"ping")
assert read(first, 4) == b"pong"
second = connect("example.net:443")
while piece := second.recv(65536):
    sys.stdout.buffer.write(piece)
try:
    with socket.create_connection(("127.0.0.2", port), timeout=1):
        pass
except OSError:
    pass
else:
    sys.exit("127.0.0.2 answered")
first.shutdown(socket.SHUT_WR)
assert read(first, 5) == b"after"
"""


def _case_two_hops(directory):
    rig = _Rig(directory)
    hello = _client_hello("github.com")
    child = _forward(rig.path, _python(_TWO_HOPS.replace("HELLO", repr(hello))))
    upstream = rig.accept()
    _expect(_read_exact(upstream, len(hello)) == hello, "command to upstream")
    _expect(_read_exact(upstream, 4) == b"ping", "command to upstream")
    upstream.sendall(b"pong")
    _expect(upstream.recv(1) == b"", "the command's end of file did not arrive")
    upstream.sendall(b"after")
    code, output, errors = _finish(child)
    _expect(code == 0, f"exit {code}: {errors[-200:]!r}")
    _expect_answer(output, 403, "refused host")
    _expect(rig.calls == ["github.com"], f"connected to {rig.calls}")
    found = [line.split(" ", 1)[1] for line in rig.lines()]
    _expect(found == ["CONNECT github.com:443 admitted",
                      "CONNECT example.net:443 refused host"], f"{found}")


def _case_exits(directory):
    rig = _Rig(directory)
    plain = os.path.join(directory, "plain")
    with open(plain, "w", encoding="ascii") as handle:
        handle.write("exit 0\n")
    os.chmod(plain, 0o600)
    ran = _shell("echo ran")
    ignored = "egress.signal.signal(egress.signal.SIGCHLD, egress.signal.SIG_IGN)"
    taken = _listener().getsockname()[1]
    table = (("exit 37", rig.path, _shell("exit 37"), "", 37, 0),
             ("killed", rig.path, _shell("kill -9 $$"), "", 137, 0),
             ("SIGCHLD ignored", rig.path, _shell("exit 7"), ignored, 7, 0),
             ("not found", rig.path, [os.path.join(directory, "absent")], "", 127, 1),
             ("not executable", rig.path, [plain], "", 126, 1),
             ("no socket", os.path.join(directory, "absent.sock"), ran, "", 3, 1),
             ("port taken", rig.path, ran, f"egress.FORWARD_PORT = {taken}", 3, 1))
    for label, path, command, before, expected, lines in table:
        code, output, errors = _finish(_forward(path, command, before))
        _expect(code == expected, f"{label}: exit {code}: {errors[-200:]!r}")
        _expect(len(errors.splitlines()) == lines, f"{label}: standard error {errors!r}")
        _expect(output == b"", f"{label}: the command printed {output!r}")
    start = ["forward", "--socket", rig.path]
    for args in ([], ["forward"], [*start, "true"], [*start, "--"],
                 [*start, "--verbose", "--", "true"], ["forward", "--", "true"],
                 ["forward", "--model-socket", rig.path],
                 ["forward", "--model-socket", rig.path, "--model-socket", rig.path, "--", "true"],
                 [*start, "--socket", rig.path, "--", "true"]):
        with open(os.devnull, "w", encoding="ascii") as quiet, contextlib.redirect_stderr(quiet):
            code = main(args)
        _expect(code == 2, f"{args}: {code}")
    for label, model, before in (
            ("model socket absent", os.path.join(directory, "absent-model.sock"), ""),
            ("model port taken", rig.path, f"egress.MODEL_FORWARD_PORT = {taken}")):
        code, output, errors = _finish(_forward(rig.path, ran, before, model=model))
        _expect(code == 3, f"{label}: exit {code}: {errors[-200:]!r}")
        _expect(len(errors.splitlines()) == 1, f"{label}: standard error {errors!r}")
        _expect(output == b"", f"{label}: the command printed {output!r}")


def _case_signals(directory):
    rig = _Rig(directory)
    wait = _shell('trap "exit 7" TERM INT HUP; echo ready; i=0; '
                  "while [ $i -lt 600 ]; do sleep 0.05; i=$((i+1)); done")
    # `forward` says on standard error that it waits for the command. A signal sent before that
    # takes the path of `during_start` below. The two calls share a line, so no line starts between.
    waiting = """
wait = egress.os.wait
egress.os.wait = lambda: (print("ready", file=sys.stderr, flush=True), wait())[1]
"""
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        child = _forward(rig.path, wait, waiting)
        _ready(child.stdout)
        _ready(child.stderr)
        child.send_signal(signum)
        code, _, errors = _finish(child)
        _expect(code == 7, f"{signum.name}: exit {code}: {errors[-200:]!r}")

    before_start = """
connect = egress._connect_unix
def signal_then_connect(path):
    egress.os.kill(egress.os.getpid(), egress.signal.SIGTERM)
    return connect(path)
egress._connect_unix = signal_then_connect
popen = egress.subprocess.Popen
def announce(*args, **kwargs):
    print("started", flush=True)
    return popen(*args, **kwargs)
egress.subprocess.Popen = announce
"""
    code, output, _ = _finish(_forward(rig.path, _shell("exit 0"), before_start))
    _expect((code, output) == (143, b""), f"before the start: exit {code}, {output!r}")

    during_start = """
popen = egress.subprocess.Popen
def start_then_signal(*args, **kwargs):
    process = popen(*args, **kwargs)
    egress.os.kill(egress.os.getpid(), egress.signal.SIGTERM)
    return process
egress.subprocess.Popen = start_then_signal
"""
    code, _, errors = _finish(_forward(rig.path, _shell("exec sleep 60"), during_start))
    _expect(code == 143, f"during the start: exit {code}: {errors[-200:]!r}")


def _case_orphans(directory):
    other = """
other = egress.subprocess.Popen(["/bin/sh", "-c", "exit 9"])
egress.os.environ["OTHER"] = str(other.pid)
"""
    script = ("i=0; while [ $i -lt 100 ]; do kill -0 $OTHER 2>/dev/null || exit 5; "
              "sleep 0.05; i=$((i+1)); done; exit 8")
    code, _, errors = _finish(_forward(_Rig(directory).path, _shell(script), other))
    _expect(code == 5, f"exit {code}: {errors[-200:]!r}")


_UNTIL_THE_END = """
import os, socket, sys
port = int(os.environ["HTTPS_PROXY"].rsplit(":", 1)[1])
print("ready", flush=True)
sys.stdin.readline()
try:
    made = socket.create_connection(("127.0.0.1", port), timeout=5)
    while made.recv(65536):
        pass
except ConnectionResetError:
    pass
"""


def _case_gone(directory):
    rig = _Rig(directory)
    child = _forward(rig.path, _python(_UNTIL_THE_END))
    _ready(child.stdout)
    rig.proxy.stop()
    code, _, errors = _finish(child, b"go\n")
    _expect(code == 0, f"exit {code}: {errors[-200:]!r}")


def _case_hello(directory):
    def extension(ext_type, data):
        return ext_type.to_bytes(2, "big") + len(data).to_bytes(2, "big") + data

    def sni(value):
        entry = b"\x00" + len(value).to_bytes(2, "big") + value
        return extension(0, len(entry).to_bytes(2, "big") + entry)

    def raw(body):
        return _tls_record(b"\x01" + len(body).to_bytes(3, "big") + body)
    prefix = b"\x03\x03" + bytes(32)
    hello = _client_hello("github.com")
    table = [
        (_client_hello("github.com"), (False, "github.com")),
        (_client_hello("API.GitHub.COM"), (False, "API.GitHub.COM")),
        (_client_hello("github.com", split=True), (False, "github.com")),
        (_client_hello("github.com", extra=b"after"), (False, "github.com")),
        (_client_hello("github.com", extensions=extension(0x000a, b"") + sni(b"github.com")), (False, "github.com")),
        (_client_hello(None), (False, None)),
        (_client_hello("github.com", extensions=b"\x00\x00\x00\x02\x00\x00"), (False, None)),
        (_client_hello("github.com", names=[(1, b"x")]), (False, None)),
        (_client_hello("github.com", names=[(0, b"github.com"), (0, b"api.github.com")]), (False, None)),
        (_client_hello("github.com", extensions=sni(b"github.com") + sni(b"github.com")), (False, None)),
        (_client_hello("github.com", handshake_type=2), (False, None)),
        (_client_hello("github.com", message_length=HELLO_LIMIT + 1), (False, None)),
        (b"\x17\x03\x01\x00\x01\x00", (False, None)),
        (b"\x16\x03\x01\x00\x00", (False, None)),
        (b"\x16\x02\x01\x00\x01\x00", (False, None)),
        (b"\x16\x03\x01" + (HELLO_LIMIT + 1).to_bytes(2, "big"), (False, None)),
        (_client_hello("github.com", names=[(0, b"github.com\xff")]), (False, None)),
        (_client_hello("github.com", extensions=extension(0, b"\x00\x10\x00\x00\x00")), (False, None)),
        (_client_hello("github.com", extensions=extension(0, b"\x00\x04\x00\x00\x09a")), (False, None)),
        (raw(bytes(34)), (False, None)),
        (raw(prefix + b"\x05\x00"), (False, None)),
        (raw(prefix + b"\x00\x00\x10\x00\x2f"), (False, None)),
        (raw(prefix + b"\x00\x00\x02\x00\x2f\x05\x00"), (False, None)),
        (raw(prefix + b"\x00\x00\x02\x00\x2f\x01\x00\x00\x10\x00"), (False, None)),
        (raw(prefix + b"\x00\x00\x02\x00\x2f\x01\x00\x00\x00\x00"), (False, None)),
        (raw(prefix + b"\x00\x00\x02\x00\x2f\x01\x00\x00\x02\x00\x00"), (False, None)),
        (raw(prefix + b"\x00\x00\x02\x00\x2f\x01\x00\x00\x05\x00\x0a\x00\x10\x00"), (False, None)),
        (_client_hello("github.com", extensions=extension(0, b"\x00\x01\x00")), (False, None)),
        (_client_hello("x", extensions=extension(0, b"\x00\x0e\x00\x00\x0agithub.com")),
         (False, None)),
        (raw(hello[9:] + b"\x00"), (False, None)),
        (b"early", (False, None)),
        (b"", (True, None)),
    ]
    for prefix in (1, 2, 4, 5, 10, len(hello) - 1):
        table.append((hello[:prefix], (True, None)))
    message = hello[5:]
    table.append((_tls_record(message[:5]) + b"\x17" + _tls_record(message[5:])[1:], (False, None)))
    for data, expected in table:
        found = hello_name(data)
        _expect(found == expected, f"{data[:20]!r}: {found} != {expected}")


def _case_tls_name(directory):
    def fresh():
        return _Rig(tempfile.mkdtemp(dir=directory))

    def opened(client):
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            piece = client.recv(1)
            _expect(piece, f"the tunnel did not open: {head!r}")
            head += piece
        _expect(head == b"HTTP/1.1 200 Connection established\r\n\r\n", f"answer {head!r}")

    def refuse(rig, request):
        before = len(rig.lines())
        client = rig.client(request)
        opened(client)
        _expect(_read_all(client) == b"", "a byte arrived after the 200")
        lines = rig.lines()
        _expect(len(lines) == before + 1, f"lines {lines[before:]}")
        _expect(lines[-1].endswith("CONNECT github.com:443 refused tls name"), f"{lines[-1]}")

    def ends(client):
        began = time.monotonic()
        _expect(_read_all(client) == b"" and time.monotonic() - began < 1.5,
                "the client was not ended in 1.5 seconds")
    rig = fresh()
    for request in (_connect_head("github.com:443") + _client_hello("canary-secret.example"),
                    _connect_head("github.com:443") + _client_hello(None),
                    _connect_head("github.com:443") + b"early"):
        refuse(rig, request)
    _expect(rig.calls == [], f"connected to {rig.calls}")
    _expect("canary" not in "".join(rig.lines()), "the client's name is in the log")
    with _patched(HELLO_LIMIT=64):
        refuse(rig, _connect_head("github.com:443") + _client_hello("a", message_length=65))
    _expect(rig.calls == [], f"connected to {rig.calls}")
    before = len(rig.lines())
    rig.client(_connect_head("github.com:443")).close()
    deadline = time.monotonic() + 2
    ready = False  # so that the loop always runs once, whatever the threads do
    while not ready and time.monotonic() < deadline:
        time.sleep(0.02)
        ready = len(rig.lines()) > before
    time.sleep(0.1)
    lines = rig.lines()
    _expect(len(lines) == before + 1 and lines[-1].endswith("CONNECT github.com:443 refused tls name"),
            f"lines {lines[before:]}")
    with _patched(HEAD_TIMEOUT=0.3):
        rig = fresh()
        client = rig.client(_connect_head("github.com:443"))
        opened(client)
        ends(client)
        _expect(rig.calls == [], f"connected to {rig.calls}")
        _expect(rig.lines()[-1].endswith("CONNECT github.com:443 refused tls name"), f"{rig.lines()}")
    with _patched(HEAD_TIMEOUT=0.5):
        rig = fresh()
        client = rig.client(_connect_head("github.com:443"))
        opened(client)
        hello = _client_hello("github.com")
        began = time.monotonic()
        for byte in hello:
            if time.monotonic() - began > 1.5 or select.select([client], [], [], 0)[0]:
                break
            with contextlib.suppress(OSError):
                client.sendall(bytes([byte]))
            time.sleep(0.1)
        left = 1.5 - (time.monotonic() - began)
        if left > 0:
            select.select([client], [], [], left)
        _expect(time.monotonic() - began < 1.5 and _read_all(client) == b"",
                "the slow client was not ended in 1.5 seconds")
        _expect(rig.calls == [], f"connected to {rig.calls}")
    with _patched(HELLO_LIMIT=64):
        rig = fresh()
        client = rig.client(_connect_head("github.com:443"))
        opened(client)
        hello = _tls_record(b"\x01\0\0\x40" + bytes(28)) + _tls_record(bytes(28))
        client.sendall(hello)
        ends(client)
        _expect(rig.calls == [], f"connected to {rig.calls}")
    rig = fresh()
    client, upstream = rig.tunnel(host="api.github.com", hello=_client_hello("API.GitHub.COM"))
    _carries(client, upstream)
    _expect(rig.lines()[-1].endswith("CONNECT api.github.com:443 admitted"), f"{rig.lines()}")
    client, upstream = rig.tunnel(hello=_client_hello("github.com", split=True))
    _carries(client, upstream)
    client, upstream = rig.tunnel(early=b"after")
    _expect(_read_exact(upstream, 5) == b"after", "the bytes after the hello")


def _case_accept(directory):
    class _Listener:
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

    class _Client:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True

    log = os.path.join(directory, "accept.log")
    stopped = EgressProxy(os.path.join(directory, "stopped.sock"), GITHUB_HOSTS, log)
    stopped._stopped = True
    stopped._accept(_Listener([TimeoutError()], []))
    retried = EgressProxy(os.path.join(directory, "retried.sock"), GITHUB_HOSTS, log)
    failing = _Listener([TimeoutError(), OSError(), OSError()], [5, 5, -1])
    retried._accept(failing)
    _expect(failing.results == [], "the proxy accept loop ended at a failure it should pass over")
    closing = EgressProxy(os.path.join(directory, "closing.sock"), GITHUB_HOSTS, log)
    closing._stopped = True
    client = _Client()
    closing._accept(_Listener([client, TimeoutError()], []))
    _expect(client.closed, "a stopped proxy did not close an accepted client")

    class _ForwardListener:
        def __init__(self):
            self.calls = 0
        def accept(self):
            self.calls += 1
            if self.calls == 1:
                raise OSError("closed")
            raise SystemExit

    forward = _ForwardListener()
    thread = threading.Thread(target=_accept_forward, args=(forward, "/nonexistent"), daemon=True)
    thread.start()
    thread.join(WAIT)
    _expect(not thread.is_alive() and forward.calls == 2,
            f"the forwarder accept loop: alive {thread.is_alive()}, calls {forward.calls}")


CASES = (_case_hosts, _case_admitted, _case_refused, _case_addresses, _case_tunnel,
         _case_no_connect, _case_failures, _case_head, _case_limit, _case_log, _case_start,
         _case_stop, _case_accept, _case_loopback, _case_variables, _case_model, _case_two_hops,
         _case_exits, _case_signals, _case_orphans, _case_gone, _case_hello, _case_tls_name)


def selftest():
    failures = 0
    for number, case in enumerate(CASES, 1):
        directory = tempfile.mkdtemp(prefix="egress-", dir="/tmp")
        try:
            case(directory)
        except Exception as error:  # noqa: BLE001 - a selftest reports any failure
            print(f"FAIL {number}: {type(error).__name__}: {error}"[:300], file=sys.stderr)
            failures += 1
        finally:
            while OPENED:
                with contextlib.suppress(OSError):
                    OPENED.pop()()
            shutil.rmtree(directory, ignore_errors=True)
    if failures:
        return 1
    print(f"sandbox_egress selftest: {len(CASES)} cases pass")
    return 0


def main(args):
    if args == ["--selftest"]:
        return selftest()
    if args and args[0] == "forward":
        socket_path = model_socket_path = None
        index = 1
        while index < len(args) and args[index] != "--":
            option = args[index]
            if option not in ("--socket", "--model-socket") or index + 1 >= len(args):
                break
            value = args[index + 1]
            if option == "--socket":
                if socket_path is not None:
                    break
                socket_path = value
            else:
                if model_socket_path is not None:
                    break
                model_socket_path = value
            index += 2
        if index < len(args) and args[index] == "--" and index + 1 < len(args) and \
                (socket_path is not None or model_socket_path is not None):
            return forward(socket_path, model_socket_path, args[index + 1:])
    print("usage: script/sandbox_egress.py --selftest\n"
          "       script/sandbox_egress.py forward [--socket PATH] [--model-socket PATH] -- "
          "COMMAND [ARG]...",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
