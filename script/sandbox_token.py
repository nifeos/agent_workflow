#!/usr/bin/python3 -I
"""Serve a sandboxed session its role's GitHub token for one repository.

    script/sandbox_token.py --selftest
    script/sandbox_token.py git-credential --socket PATH OPERATION
    script/sandbox_token.py run --socket PATH -- COMMAND [ARG]...
    script/sandbox_token.py serve --log PATH --socket PATH ROLE OWNER/NAME

This is a module with two parts: the broker for outside a sandbox, where `TokenBroker` serves one
installation token on a Unix socket, `github_broker` makes one for a role and a repository and
`serve` holds one in a process of its own, and `fetch` and the commands for inside it, which read
that token. `script/sandbox run --token` starts `serve`, and no launcher may pass that option before
the check with a real token has passed (#242).

THE BROKER. The role and the repository are fixed for the broker's life. `start()` mints the first
token and listens on a socket, mode 0600, in a directory that must be the caller's alone: a real
directory with no group or other permission. A client connects and reads one line, `<expires_at>
<token>`. The broker reads nothing from a client, so there is no request to parse and a session
cannot ask for another role, another repository or a new token. A client that sends something has
its connection reset, because the broker closes it with input unread. One thread serves the clients
one at a time and owns the tokens and the log. `stop()` revokes and returns whether GitHub confirmed
every revocation. A `stop()` during `start()` makes `start()` raise, and returns `True` only when no
token is left. Every process of a session may read the token, which is what the session is
allowed to do; the boundary is the token's grant, which `installation_tokens` checks.

THE TOKEN. The broker holds it in memory alone: it is minted with `cache=False`, because `revoke`
ends a cached token for every session that shares it, and it is in no argument, file or log line.
The broker renews on demand, when 600 seconds or less are left, and tries at most once in 30
seconds. While a renewal fails it serves the token it holds for as long as that lives, and then an
empty answer. `stop()` revokes each token that still lives, the replaced ones too, since a command
may still be using one. For a writing role (a row whose `permissions` hold `contents: write`), a
mint first reads the workflow files on every branch of the repository through a read-only token
(`script/installation_tokens.py`, THE WORKFLOW CHECK), so it makes more requests and can take
longer.

THE LOG. `<YYYY-MM-DDTHH:MM:SSZ> <text>`, one line for each mint, failed renewal and revocation, in
printable ASCII and cut to 500 characters of text. A read is not logged and a token never is. A
log that cannot be written stops nothing.

SERVE. `serve` starts the broker, writes `ready` to standard output, reads standard input to its
end and then stops the broker, which revokes. The launcher holds the other end of that pipe, which
the kernel closes however the launcher ends, by `SIGKILL` too. So `serve` ignores `SIGTERM`,
`SIGINT`, `SIGHUP` and `SIGQUIT`. Before it mints it makes itself undumpable and sets its core
limit to 0, which keeps other processes of the user out of its memory and the token out of a core
dump. The launcher never holds the token. It gives `serve` an environment of its own.

THE COMMANDS. `git-credential` is a git credential helper. For `get` with `protocol=https` and
`host=github.com`, both exact, it prints the user name `x-access-token`, the token and its expiry,
and for anything else nothing. With no token it prints `quit=1`, so that git asks no other helper
and no person. `run` sets `GH_TOKEN` and becomes COMMAND by `exec`, so that signals, the exit code
and the standard streams are COMMAND's own. It first restores `SIGPIPE` and `SIGXFSZ`, which Python
ignores. The commands are no part of the boundary, which is the token's grant. The token is on the
standard output of `git-credential get` and in the environment of COMMAND and its children, and in
no argument, file or message.

EXITS. `--selftest`: 0 when every case passes, 1 otherwise. `git-credential`: 0, or 3 when there is
no token; git does not read that code. `run`: 3 when there is no token, 127 when COMMAND is not
found and 126 when it cannot run; otherwise COMMAND's own code, which may be any of these.
`serve`: 0, 1 when a token was not revoked and 3 when it did not start. Any other use prints the
synopsis and exits 2.

BUGS. Every process of the session can read the token and send it out by any way the session has. It
then works until `stop()` or its hour ends. The limits of the token do not hold for a credential of
a workflow that its holder starts. Revoking a token does not undo what was done with it, and a role
that writes contents and pull requests may be able to merge its own change. A process killed with
`SIGKILL`, `serve` too, revokes nothing, and a mint or a revocation that GitHub does not answer in
time leaves a token too. Each is valid for up to an hour. `stop()` returns `False` for the last two.
`serve` ends only at the end of its standard input, so a launcher that leaks the other end of the
pipe to a child that outlives it keeps the token alive. The broker cannot know of a token whose mint
lost its answer (`installation_tokens`, BUGS). A command that started
with a token within ten minutes of its end can outlive it. A token that somebody else revokes is
served until its renewal is due. One token is one repository, so a session that needs to write to
two needs two brokers. A writing role's mint includes the workflow check's requests, which read
the workflow files on every branch; a slow GitHub or a repository with many branches can exceed
`FETCH_TIMEOUT`, so the client gets no token, or `STOP_TIMEOUT`, so the broker does not start;
both are safe refusals. `start()` waits for GitHub, up to about a minute, or longer for a writing
role whose mint runs the workflow check, and the caller's signal handlers run but end that wait
only when they raise. GitHub may then have made a token that nothing
here knows, valid for up to an hour. A handler that raises while a failed `start()` revokes ends
that clean-up: the token can live on for up to an hour, the socket stays, and `stop()` returns
`False` and cannot try again. The broker takes the environment of the process that makes it, which
decides the configuration, the trust store and `openssl`. A launcher that a session starts must give
it an environment of its own, as `script/sandbox` does. The broker cannot check what a
sandbox mounts. The host's clock decides expiry, so a clock set back can serve a dead token, and a
clock set forward can leave a live token that `stop()` does not revoke and does not report. The
role's row is read at each mint, so a change to `script/role_permissions.toml` in the broker's
checkout reaches a running session at its next renewal. On Python 3.10, 3.11 and 3.12, and on
3.9.25, a `stop()` that is called again, after a signal handler that raised ended the first call,
can return `False` before the broker's thread has revoked the tokens, and self-test case 5 fails
there; 3.9.6, 3.13 and 3.14 wait for the thread. Self-test cases 8 and 12 do not run on Python
before 3.11 because `installation_tokens` imports `tomllib`. Python may add `LC_CTYPE` to the
environment that COMMAND gets, when no locale is set. `run` gives COMMAND the
token that lives when it starts, so a command that runs longer than that token fails then. The token
is in the environment of COMMAND and of every process that it starts, and so in a core dump of one.
`git-credential` answers for the exact host `github.com`, so a URL that names the port or spells the
host otherwise gets no token. git tells the helper when GitHub refuses a token, and the helper does
nothing about it, so the next call gets the same token.

Name: provisional, minted 2026-12-24 (UTC) by lane/242-token-broker (#242), and `git-credential`
and `run`, minted 2026-12-24 (UTC) by lane/242-token-commands (#242), and `serve`, minted
2026-12-24 (UTC) by lane/242-token-option (#242).
"""

# The standard library alone at the top: this file is to be copied into the sandbox, where no
# module of this repository is beside it. Only `github_broker` imports one.
import collections
import contextlib
import ctypes
import os
import re
import resource
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

RENEWAL_MARGIN = 600
MINT_INTERVAL = 30
STOP_TIMEOUT = 150  # a mint of two requests and two revocations, at up to 30 s each, and a margin; a writing role's mint also includes the workflow check's requests
FETCH_TIMEOUT = 90  # a client may wait for one mint; a writing role's mint includes the workflow check's requests
ANSWER_LIMIT = 4096
LOG_LIMIT = 500
USAGE = """usage: script/sandbox_token.py --selftest
       script/sandbox_token.py git-credential --socket PATH OPERATION
       script/sandbox_token.py run --socket PATH -- COMMAND [ARG]...
       script/sandbox_token.py serve --log PATH --socket PATH ROLE OWNER/NAME"""
BLOCKED_SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT)


class TokenBroker:
    """Serve one token on a Unix socket. `mint()` returns an `installation_tokens.Token` and
    `revoke(token)` returns GitHub's status. See THE BROKER above."""

    def __init__(self, socket_path, log_path, mint, revoke, clock=time.time):
        self.socket_path = socket_path
        self.log_path = log_path
        self.mint = mint
        self.revoke = revoke
        self.clock = clock
        # The thread owns these once it runs; before that, `start()` does.
        self._minted = []
        self._attempt = None
        self._revoked = True
        self._log_descriptor = None
        # The caller's.
        self._stopped = False
        self._listener = None
        self._thread = None

    def start(self):
        if self._thread is not None or self._stopped:
            raise OSError("the broker was already started")
        # Repeated from `sandbox_egress.EgressProxy.start`, so that this file needs no second one.
        directory = os.path.dirname(self.socket_path) or "."
        found = os.lstat(directory)
        if not stat.S_ISDIR(found.st_mode):
            raise OSError(f"the socket directory is not a directory: {directory}")
        if found.st_uid != os.getuid() or found.st_mode & 0o077:
            raise OSError(f"the socket directory is not the caller's alone: {directory}")
        self._log_descriptor = os.open(
            self.log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        listener = None
        thread = None
        bound = False
        try:
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(self.socket_path)
            bound = True
            os.chmod(self.socket_path, 0o600)
            self._revoked = False  # a `stop()` from here on cannot say that no token lives
            # `stop()` sets the flag before it reads `_revoked`, so a `True` is seen here.
            if self._stopped:
                raise OSError("the broker was stopped")
            self._renew()
            listener.listen(64)
            # The timeout lets `stop()` wake `accept()`.
            listener.settimeout(0.1)
            self._listener = listener
            thread = threading.Thread(target=self._run, args=(listener,), daemon=True)
            # The thread inherits the blocked mask, so a signal reaches the main thread. The old
            # mask is read first, since the call that blocks can itself raise.
            mask = signal.pthread_sigmask(signal.SIG_BLOCK, ())
            try:
                signal.pthread_sigmask(signal.SIG_BLOCK, BLOCKED_SIGNALS)
                try:
                    thread.start()
                except RuntimeError as error:
                    raise OSError(str(error)) from error
                self._thread = thread  # only now, so that `stop()` can join it
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, mask)
            # A `stop()` during the first mint found no thread to end, so this start ends here.
            if self._stopped:
                raise OSError("the broker was stopped")
        except BaseException:
            if thread is not None and thread.ident is not None:
                self._thread = thread
                self.stop()  # the thread runs, so it alone revokes and closes
                raise
            self._stopped = True
            self._revoke_all()
            if listener is not None:
                listener.close()
            if bound:
                os.unlink(self.socket_path)
            os.close(self._log_descriptor)
            raise

    def stop(self):
        """End the broker: whether the thread ended and each live token got 204. A call that an
        exception ended can be made again."""
        self._stopped = True
        if self._thread is None:
            return self._revoked
        with contextlib.suppress(OSError):
            self._listener.shutdown(socket.SHUT_RDWR)
        self._thread.join(STOP_TIMEOUT)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.socket_path)
        return not self._thread.is_alive() and self._revoked

    def _run(self, listener):
        try:
            while True:
                try:
                    client, _ = listener.accept()
                except (TimeoutError, socket.timeout):
                    if self._stopped:
                        return
                    continue
                except OSError:
                    if self._stopped:
                        return
                    time.sleep(0.05)
                    continue
                with client:
                    # `accept` still returns the clients that were queued at the shutdown.
                    if self._stopped:
                        return
                    with contextlib.suppress(OSError):
                        client.settimeout(1)
                        client.sendall(self._answer())
        finally:
            listener.close()
            self._revoke_all()
            os.close(self._log_descriptor)

    def _answer(self):
        now = self.clock()
        due = self._minted[-1].expires_at - now <= RENEWAL_MARGIN
        # `0 <=`, so that a clock set back does not stop renewal.
        if due and not 0 <= now - self._attempt < MINT_INTERVAL:
            try:
                self._renew()
            except Exception as error:  # noqa: BLE001 - the held token is still served
                self._log(f"failed {error}")
        token = self._minted[-1]
        if token.expires_at <= self.clock():
            return b""  # the reason can name a path on the host, so the client is not told it
        return f"{token.expires_at} {token.value}\n".encode("ascii")

    def _renew(self):
        self._attempt = self.clock()
        token = self.mint()
        # A replaced token stays until it expires: a command may still be using it.
        self._minted = [old for old in self._minted if old.expires_at > self._attempt]
        self._minted.append(token)
        self._log(f"minted {token.role} {token.repository} until {token.expires_at}")

    def _revoke_all(self):
        self._revoked = False  # until every answer is in
        confirmed = True
        for token in self._minted:
            if token.expires_at <= self.clock():
                continue
            try:
                status = self.revoke(token)
            except Exception as error:  # noqa: BLE001 - the next token is still revoked
                status = error
            if status == 204:
                self._log("revoked 204")
            else:
                confirmed = False
                self._log(f"not revoked {status}")
        self._revoked = confirmed

    def _log(self, text):
        moment = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        text = re.sub(r"[^ -~]", "?", text)[:LOG_LIMIT]
        with contextlib.suppress(OSError):
            os.write(self._log_descriptor, f"{moment} {text}\n".encode("ascii"))


def github_broker(socket_path, log_path, role, repository, workflows=False):
    """A `TokenBroker` for `role`'s token on `repository`."""
    # Here and not at the top; see the comment on the imports.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import installation_tokens
    config = installation_tokens.load_config()
    return TokenBroker(
        socket_path, log_path,
        lambda: installation_tokens.mint(role, repository, workflows, config, cache=False),
        lambda token: installation_tokens.revoke(token, config))


def fetch(path):
    """`(expires_at, token)` from the broker's socket at `path`; `OSError` when there is none."""
    data = b""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(FETCH_TIMEOUT)
        deadline = time.monotonic() + FETCH_TIMEOUT
        while True:
            try:
                connection.connect(path)
                break
            except BlockingIOError:  # the queue is full
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        while len(data) < ANSWER_LIMIT:
            piece = connection.recv(ANSWER_LIMIT - len(data))
            if not piece:
                break
            data += piece
    if not data:
        raise OSError("the broker has no token")
    match = re.fullmatch(rb"([0-9]+) ([!-~]+)\n", data)
    if match is None:  # not shown: it may hold a token
        raise OSError("the broker's answer is malformed")
    return int(match[1]), match[2].decode("ascii")


def git_credential(path, operation, request):
    """Answer git's credential helper protocol from the bytes of `request`: the exit code."""
    fields = dict(line.partition(b"=")[::2] for line in request.split(b"\n"))
    asked = (operation, fields.get(b"protocol"), fields.get(b"host"))
    if asked != ("get", b"https", b"github.com"):
        return 0
    try:
        expires_at, value = fetch(path)
    except OSError as error:
        print("quit=1")  # else git asks another helper, and then a person
        print(f"sandbox token: {error.strerror or error}", file=sys.stderr)
        return 3
    print(f"username=x-access-token\npassword={value}\npassword_expiry_utc={expires_at}")
    return 0


def run(path, command):
    """Become `command` with the token as `GH_TOKEN`: an exit code when that fails."""
    try:
        _, value = fetch(path)
    except OSError as error:
        print(f"sandbox token: {error.strerror or error}", file=sys.stderr)
        return 3
    # Python ignores these two, and an ignored signal stays ignored across `exec`.
    for signum in (signal.SIGPIPE, signal.SIGXFSZ):
        signal.signal(signum, signal.SIG_DFL)
    try:
        os.execvpe(command[0], command, {**os.environ, "GH_TOKEN": value})
    except OSError as error:
        print(f"sandbox token: did not run {command[0]} ({error.strerror or error})",
              file=sys.stderr)
        return 127 if isinstance(error, FileNotFoundError) else 126


def _keep_out_of_core_dumps():
    """No core dump of this process, and no other process of the user reads its memory."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # A pipe handler takes a dump whatever the limit says; `PR_SET_DUMPABLE` stops that too.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(4, 0, 0, 0, 0) != 0:
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number))


def _say(text):
    # A standard error with no reader must not change the exit code by an exception.
    with contextlib.suppress(OSError):
        print(f"sandbox token: {text}", file=sys.stderr)


def serve(broker, requests, answers):
    """Hold `broker` until `requests` ends, having written `ready` to `answers`: the exit code.
    Both streams are unbuffered. See SERVE above."""
    reason = None
    try:
        broker.start()
        answers.write(b"ready\n")
        while requests.read(4096):
            pass
    except Exception as error:  # noqa: BLE001 - the token is still revoked
        reason = getattr(error, "strerror", None) or error
    # No message before this: a write to a full pipe waits.
    stopped = broker.stop()
    if reason is not None:
        _say(f"did not start ({reason})")
    if stopped is not True:
        _say("a token was not revoked; it is valid for up to an hour")
    if reason is not None:
        return 3
    return 0 if stopped is True else 1


def _serve_github(log_path, socket_path, role, repository):
    # The pipe alone ends this process, so that no signal ends it with the token live.
    for signum in BLOCKED_SIGNALS:
        signal.signal(signum, signal.SIG_IGN)
    try:
        _keep_out_of_core_dumps()
        broker = github_broker(socket_path, log_path, role, repository)
    except Exception as error:  # noqa: BLE001 - reported as `serve` reports
        _say(f"did not start ({getattr(error, 'strerror', None) or error})")
        return 3
    return serve(broker, sys.stdin.buffer.raw, sys.stdout.buffer.raw)


# The self-test. A made-up token, a fake mint and a fake clock, on Unix sockets under /tmp.

WAIT = 5  # seconds that a test waits before its case fails
OPENED = []  # what to stop or release after each case
_Token = collections.namedtuple("_Token", "value expires_at role repository")


class _Signalled(BaseException):
    pass


@contextlib.contextmanager
def _patched(target, **values):
    saved = {name: getattr(target, name) for name in values}
    try:
        for name, value in values.items():
            setattr(target, name, value)
        yield
    finally:
        for name, value in saved.items():
            setattr(target, name, value)


@contextlib.contextmanager
def _handler(signum):
    def raises(*_):
        raise _Signalled

    saved = signal.signal(signum, raises)
    try:
        yield
    finally:
        signal.signal(signum, saved)


def _expect(condition, detail):
    if not condition:
        raise AssertionError(detail)


def _raised(function, kind=OSError):
    try:
        function()
    except kind as error:
        return error
    raise AssertionError(f"no {kind.__name__}")


def _background(function):
    """A started thread that runs `function`, and the list that gets its result or its error."""
    result = []

    def run():
        try:
            result.append(function())
        except Exception as error:  # noqa: BLE001 - the case looks at it
            result.append(error)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, result


def _until(condition, detail):
    deadline = time.monotonic() + WAIT
    while not condition():
        _expect(time.monotonic() < deadline, detail)
        time.sleep(0.01)


class _Rig:
    """A broker with a fake clock, mint and revoke. The first token expires at 4600."""

    def __init__(self, directory, name="s", start=True):
        parent = os.path.join(directory, name)
        os.mkdir(parent, 0o700)
        self.path = os.path.join(parent, "token.sock")
        self.log = os.path.join(parent, "token.log")
        self.now = 1000
        self.attempts = 0
        self.tokens = []
        self.revoked = []
        self.answers = {}  # a token's value: what its revocation answers or raises
        self.failure = None
        self.gate, self.entered = threading.Event(), threading.Event()
        self.gate.set()
        self.broker = TokenBroker(self.path, self.log, self.mint, self.revoke, lambda: self.now)
        OPENED.extend((self.broker.stop, self.gate.set))
        if start:
            self.broker.start()

    def mint(self):
        self.attempts += 1
        if not self.gate.is_set():
            self.entered.set()
            self.gate.wait(WAIT)
        if self.failure is not None:
            raise self.failure
        self.tokens.append(f"made-up-{len(self.tokens) + 1}")
        return _Token(self.tokens[-1], self.now + 3600, "lane", "owner/name")

    def revoke(self, token):
        self.revoked.append(token.value)
        answer = self.answers.get(token.value, 204)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def client(self):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        OPENED.append(client.close)
        client.settimeout(WAIT)
        client.connect(self.path)
        return client

    def read(self):
        client, data = self.client(), b""
        while piece := client.recv(65536):
            data += piece
        client.close()
        return data

    def fetch(self):
        return fetch(self.path)

    def held(self):
        """A client whose read has made a renewal, which waits for `gate`."""
        self.gate.clear()
        self.now = 4000
        client = _background(self.fetch)
        _expect(self.entered.wait(WAIT), "no renewal")
        return client

    def stopping(self):
        """`stop()` in another thread, returned once it has had time to wait for the broker."""
        stopper = _background(self.broker.stop)
        _until(lambda: self.broker._stopped, "stop() did not begin")
        time.sleep(0.1)
        return stopper

    def lines(self):
        with open(self.log, encoding="ascii") as handle:
            return handle.read().splitlines()


def _case_answer(directory):
    rig = _Rig(directory)
    _expect(rig.fetch() == (4600, "made-up-1"), "the token and its expiry")
    _expect(rig.read() == b"4600 made-up-1\n", "the answer is not one line")
    mode = stat.S_IMODE(os.lstat(rig.path).st_mode)
    _expect(mode == 0o600, f"the socket's mode is {mode:o}")
    talker = rig.client()
    with contextlib.suppress(OSError):
        talker.sendall(b"x" * 65536)
    _expect(rig.read() == b"4600 made-up-1\n", "after a client that sends")

    first = rig.held()
    clients = [first] + [_background(rig.fetch) for _ in range(100)]

    def full():
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        OPENED.append(probe.close)
        probe.setblocking(False)
        try:
            probe.connect(rig.path)
        except BlockingIOError:
            return True
        return False

    _until(full, "the queue did not fill")
    time.sleep(0.3)
    rig.gate.set()
    for thread, result in clients:
        thread.join(WAIT)
        _expect(result == [(7600, "made-up-2")], f"a client of a full queue got {result}")


def _case_renewal(directory):
    rig = _Rig(directory)
    rig.now = 4600 - 601
    _expect(rig.fetch() == (4600, "made-up-1") and rig.attempts == 1, "601 seconds left")
    rig.now = 4600 - 600
    _expect(rig.fetch() == (7600, "made-up-2") and rig.attempts == 2, "600 seconds left")


def _case_failing(directory):
    rig = _Rig(directory)
    rig.failure = OSError("first line\nsecond line")
    held = b"4600 made-up-1\n"
    for now, attempts in ((4000, 2), (4029, 2), (4030, 3), (4590, 4), (4100, 5)):
        rig.now = now
        answer = rig.read()
        _expect(answer == held, f"at {now}: {answer!r}")
        _expect(rig.attempts == attempts, f"at {now}: {rig.attempts} attempts")
    rig.now = 4600
    answer = rig.read()
    _expect(answer == b"" and rig.attempts == 6, f"at the expiry: {answer!r}, {rig.attempts}")
    error = _raised(rig.fetch)
    _expect(str(error) == "the broker has no token", f"at the expiry: {error}")
    failed = [line.split(" ", 1)[1] for line in rig.lines() if "failed" in line]
    _expect(failed == ["failed first line?second line"] * 5, f"the log: {failed}")
    _expect(len(rig.lines()) == 6, f"the log: {rig.lines()}")


def _case_stop(directory):
    rig = _Rig(directory, "both")
    rig.now = 4000
    rig.fetch()
    _expect(rig.broker.stop() is True, "204 for each")
    _expect(rig.revoked == ["made-up-1", "made-up-2"], f"revoked {rig.revoked}")
    _expect(not os.path.lexists(rig.path), "the socket is left")
    _expect(rig.broker.stop() is True and len(rig.revoked) == 2, "a second stop()")

    rig = _Rig(directory, "expired")
    rig.now = 4000
    rig.fetch()
    rig.now = 5000
    _expect(rig.broker.stop() is True, "one expired")
    _expect(rig.revoked == ["made-up-2"], f"with one expired, revoked {rig.revoked}")

    for name, answer in (("raises", OSError("no answer")), ("401", 401)):
        rig = _Rig(directory, name)
        rig.answers["made-up-1"] = answer
        rig.now = 4000
        rig.fetch()
        _expect(rig.broker.stop() is False, f"{name}: stop() is not False")
        _expect(rig.revoked == ["made-up-1", "made-up-2"], f"{name}: revoked {rig.revoked}")
        _expect(rig.broker.stop() is False and len(rig.revoked) == 2, f"{name}: a second stop()")
        ends = [line.split(" ", 1)[1] for line in rig.lines()[-2:]]
        _expect(ends == [f"not revoked {answer}", "revoked 204"], f"{name}: {ends}")


def _case_stop_during_mint(directory):
    both = ["made-up-1", "made-up-2"]
    rig = _Rig(directory, "late")
    rig.held()
    stopper, result = rig.stopping()
    rig.gate.set()
    stopper.join(WAIT)
    _expect(result == [True] and rig.revoked == both, f"a late token: {result}, {rig.revoked}")

    rig = _Rig(directory, "short")
    rig.held()
    with _patched(sys.modules[__name__], STOP_TIMEOUT=0.2):
        _expect(rig.broker.stop() is False, "True while the mint is held")
    rig.gate.set()
    _expect(rig.broker.stop() is True, "after the mint ended")

    # Every token is revoked and the thread has not ended: it is held as it closes the log.
    rig = _Rig(directory, "closing")
    release, close, log = threading.Event(), os.close, rig.broker._log_descriptor

    def held_close(descriptor):
        if descriptor == log:
            release.wait(WAIT)
        close(descriptor)

    with _patched(os, close=held_close), _patched(sys.modules[__name__], STOP_TIMEOUT=0.2):
        _expect(rig.broker.stop() is False, "True while the thread runs")
        release.set()
        rig.broker._thread.join(WAIT)
    _expect(rig.broker.stop() is True, "after the thread ended")

    rig = _Rig(directory, "signal")
    rig.held()
    main = threading.main_thread().ident
    timer = threading.Timer(0.3, signal.pthread_kill, (main, signal.SIGTERM))
    with _handler(signal.SIGTERM):
        try:
            timer.start()
            _raised(rig.broker.stop, _Signalled)
        finally:
            timer.cancel()
            timer.join()
    _expect(rig.revoked == [], f"an ended stop() revoked {rig.revoked}")
    release = threading.Timer(0.3, rig.gate.set)
    release.start()
    again = rig.broker.stop()
    _expect(again is True and rig.revoked == both, f"called again: {again}, {rig.revoked}")

    _stops_during_first_mint(directory)
    _stops_around_first_mint(directory)

    rig = _Rig(directory, "queued")
    rig.held()
    for _ in range(3):
        rig.client()
    stopper, result = rig.stopping()
    rig.failure = OSError("no network")
    rig.now = 4060
    rig.gate.set()
    stopper.join(WAIT)
    _expect(rig.attempts == 2, f"{rig.attempts - 2} attempts after the held one")
    _expect(result == [True] and rig.revoked == ["made-up-1"], f"{result}, {rig.revoked}")


def _expect_stopped(rig, name, error, answers, answer, thread_left):
    _expect(str(error) == "the broker was stopped", f"{name}: {error}")
    _expect(answers == [answer], f"{name}: stop() during start() was {answers}")
    _expect(rig.revoked == ([] if answer else ["made-up-1"]), f"{name}: revoked {rig.revoked}")
    _expect(not thread_left, f"{name}: a thread was left")
    _expect(not os.path.lexists(rig.path), f"{name}: a socket was left")
    _expect(rig.broker.stop() is True, f"{name}: a later stop()")


def _stops_during_first_mint(directory):
    for name in ("handler", "another thread"):
        rig = _Rig(directory, f"first-{name}", start=False)
        rig.gate.clear()
        result = []

        def stop(*_):
            result.append(rig.broker.stop())
            rig.gate.set()

        def interrupt():
            if rig.entered.wait(WAIT):
                if name == "handler":
                    signal.pthread_kill(threading.main_thread().ident, signal.SIGTERM)
                else:
                    stop()

        saved = signal.signal(signal.SIGTERM, stop)
        helper = threading.Thread(target=interrupt, daemon=True)
        try:
            helper.start()
            error = _raised(rig.broker.start)
        finally:
            helper.join()
            signal.signal(signal.SIGTERM, saved)
        _expect_stopped(rig, name, error, result, False, rig.broker._thread.is_alive())


def _stops_around_first_mint(directory):
    # As `start()` sets `_revoked` to `False`, before the assignment: `stop()` still answers True.
    rig = _Rig(directory, "before-mint", start=False)
    result = []

    def assign(broker, name, value):
        if name == "_revoked" and value is False and not result:
            result.append(broker.stop())
        object.__setattr__(broker, name, value)

    before = set(os.listdir("/dev/fd"))
    with _patched(TokenBroker, __setattr__=assign):
        error = _raised(rig.broker.start)
    _expect(rig.attempts == 0, "before the mint: a token was minted")
    _expect_nothing_left(rig, before)
    _expect_stopped(rig, "before the mint", error, result, True, rig.broker._thread is not None)

    rig = _Rig(directory, "at-the-start", start=False)
    real, threads, result = threading.Thread.start, [], []

    def start(thread):
        threads.append(thread)
        result.append(rig.broker.stop())
        real(thread)

    with _patched(threading.Thread, start=start):
        error = _raised(rig.broker.start)
    _expect_stopped(rig, "at the thread's start", error, result, False, threads[0].is_alive())


def _case_refused(directory):
    deadline = time.monotonic() + WAIT
    while threading.active_count() > 1 and time.monotonic() < deadline:
        time.sleep(0.02)  # threads of earlier cases still close descriptors
    _refuses_directories(directory)
    _refuses_a_failed_mint(directory)
    _refuses_without_a_thread(directory)
    _starts_once(directory)


def _expect_nothing_left(rig, before):
    left = set(os.listdir("/dev/fd")) - before
    _expect(not left, f"descriptors {left} are still open")
    _expect(not os.path.lexists(rig.path), "a socket was left")


def _refuses_directories(directory):
    real, wide, plain = (os.path.join(directory, name) for name in ("real", "wide", "plain"))
    for path in (real, wide):
        os.mkdir(path, 0o700)
    os.chmod(wide, 0o750)
    with open(plain, "w", encoding="ascii"):
        pass
    link = os.path.join(directory, "link")
    os.symlink(real, link)
    for label, parent in (("a symbolic link", link), ("a file", plain), ("mode 0750", wide)):
        rig = _Rig(directory, f"rig-{os.path.basename(parent)}", start=False)
        rig.broker.socket_path = rig.path = os.path.join(parent, "token.sock")
        before = set(os.listdir("/dev/fd"))
        try:
            _raised(rig.broker.start)
        except AssertionError:
            raise AssertionError(f"start accepted: {label}") from None
        _expect_nothing_left(rig, before)
        _expect(rig.attempts == 0, f"{label}: a token was minted")

    rig = _Rig(directory, "another", start=False)
    before = set(os.listdir("/dev/fd"))
    other = os.getuid() + 1
    with _patched(os, getuid=lambda: other):
        try:
            _raised(rig.broker.start)
        except AssertionError:
            raise AssertionError("start accepted a directory of another user") from None
    _expect_nothing_left(rig, before)
    _expect(rig.attempts == 0, "another user: a token was minted")


def _refuses_a_failed_mint(directory):
    for number, failure in enumerate((ValueError("refused"), _Signalled())):
        rig = _Rig(directory, f"mint-{number}", start=False)
        rig.failure = failure
        before = set(os.listdir("/dev/fd"))
        started = []
        with _patched(threading.Thread, start=started.append):
            error = _raised(rig.broker.start, type(failure))
        _expect(error is failure, f"the error changed: {error!r}")
        _expect_nothing_left(rig, before)
        _expect(not started, "a thread was started")
        _raised(rig.broker.start)


def _refuses_without_a_thread(directory):
    def cannot(_thread):
        raise RuntimeError("cannot start a thread")

    for status, confirmed in ((204, True), (401, False)):
        rig = _Rig(directory, f"thread-{status}", start=False)
        rig.answers["made-up-1"] = status
        before = set(os.listdir("/dev/fd"))
        with _patched(threading.Thread, start=cannot):
            _raised(rig.broker.start)
        _expect(rig.revoked == ["made-up-1"], f"no thread: revoked {rig.revoked}")
        _expect_nothing_left(rig, before)
        _expect(rig.broker.stop() is confirmed, f"no thread, {status}: stop()")

    # A signal that arrives once the thread runs is delivered as the mask is restored.
    rig = _Rig(directory, "late-signal", start=False)
    real, threads, held = threading.Thread.start, [], []

    def start(thread):
        real(thread)
        threads.append(thread)
        time.sleep(0.1)  # until it waits in `accept`
        signal.raise_signal(signal.SIGTERM)
        held.append(True)

    before = set(os.listdir("/dev/fd"))
    with _handler(signal.SIGTERM), _patched(threading.Thread, start=start):
        _raised(rig.broker.start, _Signalled)
    _expect(held == [True], "the signal was not held until the thread had started")
    threads[0].join(1)
    _expect(not threads[0].is_alive(), "the thread was left")
    _expect(rig.revoked == ["made-up-1"], f"a late signal: revoked {rig.revoked}")
    _expect_nothing_left(rig, before)


def _starts_once(directory):
    rig = _Rig(directory, "once")

    def again():
        error = _raised(rig.broker.start)
        _expect(str(error) == "the broker was already started", f"a second start: {error}")

    again()
    _expect(rig.fetch()[1] == "made-up-1", "a second start ended the broker")
    rig.broker.stop()
    again()
    rig = _Rig(directory, "never", start=False)
    _expect(rig.broker.stop() is True, "stop() before start()")
    again()


def _case_log(directory):
    rig = _Rig(directory)
    rig.failure = OSError("no network")
    rig.now = 4000
    rig.fetch()
    rig.failure = None
    rig.now = 4030
    rig.fetch()
    rig.answers["made-up-2"] = 401
    rig.broker.stop()
    stamp = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (.*)")
    found = [(match := stamp.fullmatch(line)) and match[1] for line in rig.lines()]
    expected = ["minted lane owner/name until 4600", "failed no network",
                "minted lane owner/name until 7630", "revoked 204", "not revoked 401"]
    _expect(found == expected, f"the log: {rig.lines()}")
    _expect(not any(token in line for line in rig.lines() for token in rig.tokens),
            "the log holds a token")

    rig = _Rig(directory, "unwritable")
    rig.now = 4000

    def fails(*_):
        raise OSError("no space")

    with _patched(os, write=fails):
        answer = rig.read()
    _expect(answer == b"7600 made-up-2\n", f"with a log that fails: {answer!r}")


def _case_github_broker(directory):
    if sys.version_info < (3, 11):
        return  # `installation_tokens` imports `tomllib`, which this Python lacks
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import installation_tokens
    loads, mints, revocations = [], [], []

    def load_config():
        loads.append(object())
        return loads[-1]

    def mint(role, repository, workflows=False, config=None, cache=True):
        mints.append((role, repository, workflows, config, cache))
        return _Token("made-up", int(time.time()) + 3600, role, repository)

    def revoke(token, config=None):
        revocations.append((token.value, config))
        return 204

    rig = _Rig(directory, start=False)
    with _patched(installation_tokens, load_config=load_config, mint=mint, revoke=revoke):
        broker = github_broker(rig.path, rig.log, "lane", "owner/name", workflows=True)
        OPENED.append(broker.stop)
        broker.start()
        broker.mint()
        _expect(broker.stop() is True, "stop()")
    _expect(len(loads) == 1, f"the configuration was loaded {len(loads)} times")
    expected = ("lane", "owner/name", True, loads[0], False)
    _expect(mints == [expected] * 2, f"mint got {mints}")
    _expect(revocations == [("made-up", loads[0])], f"revoke got {revocations}")


def _environment(directory, **more):
    # `LC_ALL`, or Python adds `LC_CTYPE` to its own environment, which `run` passes on.
    return {"PATH": os.environ.get("PATH", os.defpath), "HOME": directory, "LC_ALL": "C", **more}


def _called(directory, command, request=b"", env=None):
    return subprocess.run(command, input=request, capture_output=True, cwd=directory,
                          env=env or _environment(directory), timeout=WAIT * 6)


def _script(*args):
    return [sys.executable, "-I", "-B", os.path.abspath(__file__), *args]


def _request(host="github.com", protocol="https"):
    return f"protocol={protocol}\nhost={host}\n\n".encode()


def _answer_lines(token, expires_at):
    return f"username=x-access-token\npassword={token}\npassword_expiry_utc={expires_at}\n".encode()


def _case_git_credential(directory):
    rig = _Rig(directory, start=False)
    rig.now = int(time.time())  # git drops a password whose expiry has passed
    rig.broker.start()
    git_env = _environment(directory, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
                           GIT_TERMINAL_PROMPT="0")
    mark = os.path.join(directory, "mark")
    second = f"!f() {{ : >{shlex.quote(mark)}; echo username=x; echo password=other; }}; f"

    def fill(path, host="github.com", more=()):
        ours = "!" + shlex.join(_script("git-credential", "--socket", path))
        command = ["git", "-c", f"credential.helper={ours}"]
        for helper in more:
            command += ["-c", f"credential.helper={helper}"]
        return _called(directory, [*command, "credential", "fill"], _request(host), git_env)

    def helper(operation, request, path=rig.path):
        done = _called(directory, _script("git-credential", "--socket", path, operation), request)
        return done.returncode, done.stdout, done.stderr

    token = _answer_lines("made-up-1", rig.now + 3600)
    filled = fill(rig.path)
    _expect(filled.returncode == 0 and set(token.splitlines()) <= set(filled.stdout.splitlines()),
            f"git got {filled}")
    silent = [("get", _request(protocol="http"))]
    silent += [("get", _request(host))
               for host in ("example.com", "github.com:443", "github.com.example.com")]
    silent += [(operation, _request()) for operation in ("store", "erase", "unknown")]
    silent.append(("get", b"username=\xff\xfe\n" + _request("example.com")))
    for operation, request in silent:
        found = helper(operation, request)
        _expect(found == (0, b"", b""), f"{operation} {request}: {found}")
    found = helper("get", b"username=\xff\xfe\n" + _request())
    _expect(found == (0, token, b""), f"bytes that are not UTF-8: {found}")
    fill(rig.path, "example.com", [second])
    _expect(os.path.exists(mark), "the second helper does not answer")
    os.unlink(mark)

    rig.now += 3601
    rig.failure = OSError("no network")
    absent = os.path.join(directory, "absent.sock")
    for path, reason in ((rig.path, b"the broker has no token"),
                         (absent, b"No such file or directory")):
        filled = fill(path, more=[second])
        _expect(filled.returncode != 0, f"git went on: {filled}")
        _expect(not os.path.exists(mark), "git asked the second helper")
        found = helper("get", _request(), path)
        _expect(found == (3, b"quit=1\n", b"sandbox token: " + reason + b"\n"), f"{found}")

    for number, answer in enumerate((b"made-up-1 4600\n", b"4600 made-up-1", b"4600 made up\n")):
        path = os.path.join(directory, f"bad-{number}.sock")
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        OPENED.append(listener.close)
        listener.settimeout(WAIT)
        listener.bind(path)
        listener.listen()

        def serve(listener=listener, answer=answer):
            with listener.accept()[0] as client:
                client.sendall(answer)

        _background(serve)
        code, out, err = helper("get", _request(), path)
        _expect(b"made-up" not in out + err, f"{answer}: the answer is shown")
        expected = b"sandbox token: the broker's answer is malformed\n"
        _expect((code, err) == (3, expected), f"{answer}: {(code, out, err)}")


def _case_run(directory):
    rig = _Rig(directory)
    env = _environment(directory, GH_TOKEN="older", OTHER="kept")

    def run_it(*command, path=rig.path):
        return _called(directory, _script("run", "--socket", path, "--", *command), env=env)

    done = run_it("env")
    found = sorted(done.stdout.decode().splitlines())
    control = _called(
        directory,
        [sys.executable, "-I", "-B", "-c",
         "import os; print(chr(10).join(f'{k}={v}' for k, v in os.environ.items()))"],
        env=env)
    expected = sorted(
        "GH_TOKEN=made-up-1" if line.startswith("GH_TOKEN=") else line
        for line in control.stdout.decode().splitlines())
    _expect(done.returncode == 0 and found == expected, f"the environment: {done}")

    with subprocess.Popen(_script("run", "--socket", rig.path, "--", "sh", "-c", "echo $$"),
                          env=env, stdout=subprocess.PIPE) as process:
        out = process.communicate(timeout=WAIT * 6)[0]
    _expect(out == f"{process.pid}\n".encode(), f"not an exec: {out} from {process.pid}")

    calls = []

    def record(path, args, *more):
        calls.append((os.fsdecode(path), list(args), dict(*more)))
        raise _Signalled

    signals = (signal.SIGPIPE, signal.SIGXFSZ)
    saved = [signal.getsignal(signum) for signum in signals]
    before = dict(os.environ)
    try:
        with _patched(os, execve=record, execv=record):
            _raised(lambda: run(rig.path, ["true", "x"]), _Signalled)
    finally:
        for signum, handler in zip(signals, saved):
            signal.signal(signum, handler)
    path, args, given = calls[0]
    _expect(args == ["true", "x"] and "made-up" not in path, f"exec got {path} {args}")
    _expect(given.get("GH_TOKEN") == "made-up-1", "the token is not in the environment")
    _expect(dict(os.environ) == before, "os.environ changed")

    for name in ("PIPE", "XFSZ"):
        done = run_it("sh", "-c", f"ulimit -c 0; kill -{name} $$")
        _expect(done.returncode == -getattr(signal, f"SIG{name}"), f"SIG{name} is ignored: {done}")

    _expect(run_it("sh", "-c", "exit 7").returncode == 7, "exit 7")
    plain = os.path.join(directory, "plain")
    with open(plain, "w", encoding="ascii"):
        pass
    for command, code, reason in (("made-up-absent", 127, "No such file or directory"),
                                  (plain, 126, "Permission denied")):
        done = run_it(command)
        message = f"sandbox token: did not run {command} ({reason})\n".encode()
        _expect((done.returncode, done.stderr) == (code, message), f"{command}: {done}")

    made = os.path.join(directory, "made")
    done = run_it("touch", made, path=os.path.join(directory, "absent.sock"))
    message = b"sandbox token: No such file or directory\n"
    _expect((done.returncode, done.stderr) == (3, message), f"with no token: {done}")
    _expect(not os.path.exists(made), "COMMAND ran with no token")


def _case_alone(directory):
    rig = _Rig(directory, start=False)
    rig.now = int(time.time())
    rig.broker.start()
    alone = os.path.join(directory, "alone")
    os.mkdir(alone)
    copy = shutil.copy(__file__, os.path.join(alone, "sandbox_token.py"))
    os.chmod(copy, 0o755)
    env = _environment(directory)

    def call(args, request=b""):
        done = _called(alone, [copy, *args], request, env)
        return done.returncode, done.stdout, done.stderr

    found = call(["git-credential", "--socket", rig.path, "get"], _request())
    _expect(found == (0, _answer_lines("made-up-1", rig.now + 3600), b""), f"alone: {found}")
    found = call(["run", "--socket", rig.path, "--", "sh", "-c", "echo $GH_TOKEN"])
    _expect(found == (0, b"made-up-1\n", b""), f"alone: {found}")
    for args in ([], ["git-credential", "--socket", rig.path],
                 ["git-credential", "--socket", rig.path, "get", "get"],
                 ["run", "--socket", rig.path, "true"], ["run", "--socket", rig.path, "--"],
                 ["run", "--socket", rig.path, "--", ""], ["git-credential", rig.path, "get"],
                 ["run", rig.path, "--", "true"]):
        found = call(args)
        _expect(found == (2, b"", f"{USAGE}\n".encode()), f"{args}: {found}")
    _expect(os.listdir(alone) == ["sandbox_token.py"], f"alone: {os.listdir(alone)}")


# `serve` in a process of its own, always with this made-up `github_broker`: the real one mints a
# real token. `MODE` picks what goes wrong, and `HOME` is where the mint and the revocation note.
_SERVE_FIXTURE = """
import ctypes, importlib.util, os, resource, sys, time
spec = importlib.util.spec_from_file_location("sandbox_token", MODULE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
sys.path.insert(0, os.path.dirname(MODULE))
import installation_tokens
MODE, HOME = os.environ["MODE"], os.environ["HOME"]

def note(text):
    with open(os.path.join(HOME, "notes"), "a") as handle:
        handle.write(text + "\\n")

def mint():
    dumpable = ctypes.CDLL(None).prctl(3, 0, 0, 0, 0)  # PR_GET_DUMPABLE
    note(f"mint {resource.getrlimit(resource.RLIMIT_CORE)} {dumpable}")
    deadline = time.monotonic() + 30
    while MODE == "wait" and not os.path.exists(os.path.join(HOME, "go")):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    if MODE == "refused":
        raise installation_tokens.MintError("made-up refusal")
    return module._Token("made-up-serve", int(time.time()) + 3600, "lane", "owner/name")

def revoke(token):
    note("revoke")
    return 500 if MODE == "500" else 204

def github_broker(socket_path, log_path, role, repository):
    if MODE == "config":
        raise installation_tokens.ConfigError("made-up fault")
    return module.TokenBroker(socket_path, log_path, mint, revoke)

module.github_broker = github_broker
sys.exit(module.main(sys.argv[1:]))
"""
_MINTED = "mint (0, 0) 0"  # no core limit above 0, and undumpable, as the mint found them


def _serve_words(home):
    log, sock = (os.path.join(home, name) for name in ("token.log", "token.sock"))
    return ["serve", "--log", log, "--socket", sock, "lane", "owner/name"]


@contextlib.contextmanager
def _serving(directory, name, mode="", stderr=subprocess.PIPE):
    home = os.path.join(directory, name)
    os.mkdir(home, 0o700)
    command = [sys.executable, "-I", "-B", os.path.join(directory, "serve.py"), *_serve_words(home)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
                          bufsize=0, env=_environment(home, MODE=mode)) as process:
        try:
            yield process, home
        finally:
            process.kill()


def _noted(home):
    try:
        with open(os.path.join(home, "notes"), encoding="ascii") as handle:
            return handle.read().splitlines()
    except FileNotFoundError:
        return []


def _go(home):
    with open(os.path.join(home, "go"), "w", encoding="ascii"):
        pass


def _expect_ready(process):
    _expect(select.select([process.stdout], [], [], WAIT)[0], "no ready")
    line = process.stdout.read(64)
    _expect(line == b"ready\n", f"not ready: {line}")


def _expect_end(process, home, code, err=b"", revocations=1):
    if process.stdin.closed:
        process.stdin = None  # before Python 3.13, `communicate` flushes it and fails
    out, found = process.communicate(timeout=WAIT)  # closes standard input
    _expect((process.returncode, out, found) == (code, b"", err),
            f"{os.path.basename(home)}: {process.returncode} {out} {found}")
    _expect(_noted(home) == [_MINTED] + ["revoke"] * revocations,
            f"{os.path.basename(home)}: {_noted(home)}")
    _expect(not os.path.lexists(os.path.join(home, "token.sock")), "a socket was left")


def _case_serve(directory):
    if sys.version_info < (3, 11):
        return  # as in case 8, `installation_tokens` imports `tomllib`
    fixture = os.path.join(directory, "serve.py")
    with open(fixture, "w", encoding="utf-8") as handle:
        handle.write(f"MODULE = {os.path.abspath(__file__)!r}{_SERVE_FIXTURE}")

    with _serving(directory, "signals", "wait") as (process, home):
        _until(lambda: _noted(home), "no mint")
        _expect(not select.select([process.stdout], [], [], 0.2)[0], "ready before the mint")
        _go(home)
        _expect_ready(process)
        process.stdin.write(b"x")  # so that what follows shows that `serve` reads to the end
        for signum in BLOCKED_SIGNALS:
            process.send_signal(signum)
        time.sleep(0.2)
        _expect(process.poll() is None, f"a signal ended it: {process.returncode}")
        value = fetch(os.path.join(home, "token.sock"))[1]
        _expect(value == "made-up-serve" and _noted(home) == [_MINTED],
                f"after the signals: {_noted(home)}")
        _expect_end(process, home, 0)

    with _serving(directory, "early-end", "wait") as (process, home):
        _until(lambda: _noted(home), "no mint")
        process.stdin.close()
        _go(home)
        _expect_ready(process)
        _expect_end(process, home, 0)

    with _serving(directory, "all-closed", "wait") as (process, home):
        _until(lambda: _noted(home), "no mint")
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()
        _go(home)
        process.wait(WAIT)
        _expect(_noted(home) == [_MINTED, "revoke"], f"all closed: {_noted(home)}")

    reader, writer = os.pipe()
    OPENED.extend((lambda: os.close(reader), lambda: os.close(writer)))
    with _serving(directory, "full", "wait", writer) as (process, home):
        _until(lambda: _noted(home), "no mint")
        os.set_blocking(writer, False)
        with contextlib.suppress(BlockingIOError):
            while True:
                os.write(writer, b"x" * 4096)
        os.set_blocking(writer, True)  # the child shares this flag
        process.stdin.close()
        process.stdout.close()
        _go(home)
        _until(lambda: "revoke" in _noted(home), "not revoked while standard error is full")

    for name, mode, reason, noted in (("mint", "refused", b"made-up refusal", [_MINTED]),
                                      ("fault", "config", b"made-up fault", [])):
        with _serving(directory, name, mode) as (process, home):
            _expect(process.wait(WAIT) == 3, f"{name}: exit {process.returncode}")
            found = (process.stdout.read(), process.stderr.read(), _noted(home))
            expected = (b"", b"sandbox token: did not start (" + reason + b")\n", noted)
            _expect(found == expected, f"{name}: {found}")

    with _serving(directory, "unrevoked", "500") as (process, home):
        _expect_ready(process)
        message = b"sandbox token: a token was not revoked; it is valid for up to an hour\n"
        _expect_end(process, home, 1, message)

    home = os.path.join(directory, "words")
    os.mkdir(home, 0o700)
    words = _serve_words(home)
    for args in (words[:-1], [*words, "more"], ["serve", *words[3:5], *words[1:3], *words[5:]]):
        done = _called(directory, [sys.executable, "-I", "-B", fixture, *args],
                       env=_environment(home, MODE=""))
        found = (done.returncode, done.stdout, done.stderr)
        _expect(found == (2, b"", f"{USAGE}\n".encode()), f"{args[1:]}: {found}")


CASES = (_case_answer, _case_renewal, _case_failing, _case_stop, _case_stop_during_mint,
         _case_refused, _case_log, _case_github_broker, _case_git_credential, _case_run,
         _case_alone, _case_serve)


def selftest():
    failures = 0
    for number, case in enumerate(CASES, 1):
        directory = tempfile.mkdtemp(prefix="token-", dir="/tmp")
        try:
            case(directory)
        except KeyboardInterrupt:
            raise
        except BaseException as error:  # noqa: BLE001 - a selftest reports any failure
            print(f"FAIL {number}: {type(error).__name__}: {error}"[:300], file=sys.stderr)
            failures += 1
        finally:
            while OPENED:
                # RuntimeError: a `stop()` that joins a thread that never started.
                with contextlib.suppress(OSError, RuntimeError):
                    OPENED.pop()()
            shutil.rmtree(directory, ignore_errors=True)
    if failures:
        return 1
    print(f"sandbox_token selftest: {len(CASES)} cases pass")
    return 0


def main(args):
    if args == ["--selftest"]:
        return selftest()
    if len(args) == 4 and args[:2] == ["git-credential", "--socket"]:
        return git_credential(args[2], args[3], sys.stdin.buffer.read())
    if len(args) > 4 and args[:2] == ["run", "--socket"] and args[3] == "--" and args[4]:
        return run(args[2], args[4:])
    if len(args) == 7 and args[:2] == ["serve", "--log"] and args[3] == "--socket":
        return _serve_github(args[2], args[4], args[5], args[6])
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
