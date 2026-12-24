#!/usr/bin/python3 -I
"""Serve a sandboxed session its role's GitHub token for one repository.

    script/sandbox_token.py --selftest

This is a module: `TokenBroker` serves one installation token on a Unix socket outside a sandbox,
`github_broker` makes one for a role and a repository, and `fetch` reads the token inside the
sandbox. Nothing calls it yet.

THE BROKER. The role and the repository are fixed for the broker's life. `start()` mints the first
token and listens on a socket, mode 0600, in a directory that must be the caller's alone: a real
directory with no group or other permission. A client connects and reads one line, `<expires_at>
<token>`. The broker reads nothing from a client, so there is no request to parse and a session
cannot ask for another role, another repository or a new token. A client that sends something has
its connection reset, because the broker closes it with input unread. One thread serves the clients
one at a time and owns the tokens and the log. `stop()` revokes and returns whether GitHub confirmed
every revocation. A `stop()` during `start()` returns `False` and makes `start()` raise. Every
process of a session may read the token, which is what the session is allowed to do; the boundary is
the token's grant, which `installation_tokens` checks.

THE TOKEN. It is only in the broker's memory: it is minted with `cache=False`, because `revoke`
ends a cached token for every session that shares it, and it is in no argument, file or log line.
The broker renews on demand, when 600 seconds or less are left, and tries at most once in 30
seconds. While a renewal fails it serves the token it holds for as long as that lives, and then an
empty answer. `stop()` revokes each token that still lives, the replaced ones too, since a command
may still be using one.

THE LOG. `<YYYY-MM-DDTHH:MM:SSZ> <text>`, one line for each mint, failed renewal and revocation, in
printable ASCII and cut to 500 characters of text. A read is not logged and a token never is. A
log that cannot be written stops nothing.

EXITS. `--selftest`: 0 when every case passes, 1 otherwise. Any other use prints the synopsis and
exits 2.

BUGS. Every process of the session can read the token and send it out by any way the session has. It
then works until `stop()` or its hour ends. The limits of the token do not hold for a credential of
a workflow that its holder starts. Revoking a token does not undo what was done with it, and a role
that writes contents and pull requests may be able to merge its own change. A process killed with
`SIGKILL` revokes nothing, and a mint or a revocation that GitHub does not answer in time leaves a
token too. Each is valid for up to an hour. `stop()` returns `False` for the last two. It cannot
know of a token whose mint lost its answer (`installation_tokens`, BUGS). A command that started
with a token within ten minutes of its end can outlive it. A token that somebody else revokes is
served until its renewal is due. One token is one repository, so a session that needs to write to
two needs two brokers. `start()` waits for GitHub, up to about a minute, and the caller's signal
handlers run but end that wait only when they raise. GitHub may then have made a token that nothing
here knows, valid for up to an hour. A handler that raises while a failed `start()` revokes ends
that clean-up: the token can live on for up to an hour, the socket stays, and `stop()` returns
`False` and cannot try again. The broker takes the environment of the process that makes it, which
decides the configuration, the trust store and `openssl`. A launcher that a session starts must give
it an environment of its own. The broker cannot check what a sandbox mounts. The host's clock
decides expiry, so a clock set back can serve a dead token, and a clock set forward can leave a live
token that `stop()` does not revoke and does not report. The role's row is read at each mint, so a
change to `script/role_permissions.toml` in the broker's checkout reaches a running session at its
next renewal. It has run on Linux alone.

Name: provisional, minted 2026-12-24 (UTC) by lane/242-token-broker (#242).
"""

# The standard library alone at the top: this file is to be copied into the sandbox, where no
# module of this repository is beside it. Only `github_broker` imports one.
import collections
import contextlib
import os
import re
import shutil
import signal
import socket
import stat
import sys
import tempfile
import threading
import time

RENEWAL_MARGIN = 600
MINT_INTERVAL = 30
STOP_TIMEOUT = 150  # a mint of two requests and two revocations, at up to 30 s each, and a margin
FETCH_TIMEOUT = 90  # a client may wait for one mint
ANSWER_LIMIT = 4096
LOG_LIMIT = 500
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
            # After that line, not before: `stop()` sets the flag before it reads `_revoked`, so one
            # that returned `True` is seen here, and nothing is minted.
            if self._stopped:
                raise OSError("the broker was stopped")
            self._renew()
            listener.listen(64)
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
    expires_at, _, value = data.decode("ascii").rstrip("\n").partition(" ")
    if not data.endswith(b"\n") or not value:
        raise OSError("the broker has no token")
    return int(expires_at), value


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
        _expect(str(error) == "the broker was stopped", f"{name}: {error}")
        _expect(result == [False], f"{name}: stop() during start() was {result}")
        _expect(rig.revoked == ["made-up-1"], f"{name}: revoked {rig.revoked}")
        _expect(not rig.broker._thread.is_alive(), f"{name}: a thread was left")
        _expect(not os.path.lexists(rig.path), f"{name}: a socket was left")
        _expect(rig.broker.stop() is True, f"{name}: a later stop()")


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
    _expect(str(error) == "the broker was stopped", f"before the mint: {error}")
    _expect(result == [True], f"before the mint: stop() was {result}")
    _expect(rig.attempts == 0, "before the mint: a token was minted")
    _expect(rig.broker._thread is None, "before the mint: a thread was made")
    _expect_nothing_left(rig, before)
    _expect(rig.broker.stop() is True, "before the mint: a later stop()")

    rig = _Rig(directory, "at-the-start", start=False)
    real, threads, result = threading.Thread.start, [], []

    def start(thread):
        result.append(rig.broker.stop())
        threads.append(thread)
        real(thread)

    with _patched(threading.Thread, start=start):
        error = _raised(rig.broker.start)
    _expect(str(error) == "the broker was stopped", f"at the thread's start: {error}")
    _expect(result == [False], f"at the thread's start: stop() was {result}")
    _expect(rig.revoked == ["made-up-1"], f"at the thread's start: revoked {rig.revoked}")
    _expect(not threads[0].is_alive(), "at the thread's start: a thread was left")
    _expect(not os.path.lexists(rig.path), "at the thread's start: a socket was left")
    _expect(rig.broker.stop() is True, "at the thread's start: a later stop()")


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


CASES = (_case_answer, _case_renewal, _case_failing, _case_stop, _case_stop_during_mint,
         _case_refused, _case_log, _case_github_broker)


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
    print("usage: script/sandbox_token.py --selftest", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
