"""The systemd system service that stops the agent_workflow fleet when the host shuts down.

`script/orchestrator` imports this module for `shutdown` and `shutdown install`; it is not a
command. Every function that asks systemd something takes `command`, a callable
`command(argv) -> (code, stdout, stderr)`; `run_command` is the real one, with no input, a limit of
`STOPPING_SECONDS` for `systemctl is-system-running` and `SYSTEMCTL_SECONDS` for every other
command, and a program that is missing or does not end in time gives code 127 or 124 with its
reason as stderr. A refusal is a `ShutdownError` that carries its message.

`is_stopping(command)` is true only when `systemctl is-system-running` prints `stopping`; its exit
code is ignored, since systemd exits non-zero for any other state, and a missing or failed command
gives false. `HOST_RUNNING` is the line the command prints when the host is not stopping.

`clean_path(path)` keeps the absolute entries of a `PATH` in order, without the empty ones, the
relative ones and doubles. `account(env, euid, lookup)` refuses a caller that is not root, one
without `SUDO_USER` or with `root` as that user, and a user that does not exist, and gives the
user, its home and its uid. `render(text, checkout, path, user, home, uid)` fills `@CHECKOUT@`,
`@PATH@`, `@USER@`, `@HOME@` and `@USER_UNIT@` (`user@<uid>.service`) of the unit file, and refuses
a value that could mean something to systemd before replacing anything. `write_unit(folder, name,
text)` replaces one unit file 0644 through a temporary file.

`turn_on(checkout, env, command, word, folder, euid, lookup)` resolves the account, then refuses a
checkout that cannot run the service (`word == 'on-branch'` for a checkout on a branch, and any
other value that is not None for one whose git state cannot be read), resolves the `PATH` and the
rendered template before it writes anything, creates the system unit folder 0755 when absent,
writes `agent-workflow-shutdown.service` there, runs `systemctl daemon-reload`, enables the unit
and restarts it in that order, and prints `shutdown on`. A restart of the unit while the host runs
runs its `ExecStop`, which the command's guard leaves alone. `word(path, command)` is `off` without
running a command when there is no unit file, and otherwise `on`, `off`, `unread` or
`<UnitFileState> and <ActiveState>`; it runs `systemctl show` when the file exists.

BUGS. The service is systemd only. The service runs with the installing user's default XDG folders,
not the variables of the shell. A changed unit file reaches a host only when a person runs
`shutdown install` again. `word` judges by the unit file and `systemctl show`; `status` does not
start anything. The `PATH` in the unit is the `PATH` that `sudo` gives the command, which on Ubuntu
is `secure_path` and not the `PATH` of the shell. `shutdown install` runs the code of this checkout
as root, so run it only from the fleet's checkout, at a commit of `origin/main`, with no local
change (`git status`); it refuses a checkout on a branch and one whose git state cannot be read.
The launcher of a run that was started from a login session is in that session's scope, which
systemd stops at the same time as this service, so it can end before the list is written and be
missing from it, while runs that a pass started are listed.

Name: provisional, minted 2026-12-29 (UTC) by lane/849-shutdown, with the module, its functions and
constants, the unit `agent-workflow-shutdown.service`, the subcommands `shutdown` and
`shutdown install`, the status line `shutdown <word>` and the messages named above.
"""

import contextlib
import os
import pwd
import re
import subprocess
import tempfile

SERVICE = 'agent-workflow-shutdown.service'
SYSTEM_FOLDER = '/etc/systemd/system'
UNIT_PATH = os.path.join(SYSTEM_FOLDER, SERVICE)
TEMPLATE_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'systemd')
SYSTEMCTL_SECONDS = 30
STOPPING_SECONDS = 5
HOST_RUNNING = 'the host is not stopping; the fleet is left alone'


class ShutdownError(Exception):
    """A refusal; its message says why."""


def execute(argv, seconds):
    """`(code, stdout, stderr)` of `argv`: 127 when it cannot be run, 124 when it takes too long."""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors='replace', timeout=seconds)
    except subprocess.TimeoutExpired as err:
        return 124, '', str(err)
    except OSError as err:
        return 127, '', str(err)
    return done.returncode, done.stdout, done.stderr


def run_command(argv):
    """The real `command`, with a short limit for `systemctl is-system-running`."""
    if argv == ['systemctl', 'is-system-running']:
        return execute(argv, STOPPING_SECONDS)
    return execute(argv, SYSTEMCTL_SECONDS)


def clean_path(path):
    """The absolute entries of `path`, in order, each once."""
    return os.pathsep.join(dict.fromkeys(
        entry for entry in path.split(os.pathsep) if os.path.isabs(entry)))


def is_stopping(command):
    """Whether systemd says the host is stopping; its exit code is ignored and a failure is false."""
    _code, out, _err = command(['systemctl', 'is-system-running'])
    return out.strip() == 'stopping'


def account(env, euid=None, lookup=pwd.getpwnam):
    """The fleet user's name, home and uid; refuses a caller that is not a sudo from that user."""
    if euid is None:
        euid = os.geteuid()
    if euid != 0:
        raise ShutdownError('the shutdown service needs root; run it with sudo: '
                            'sudo script/orchestrator shutdown install')
    user = env.get('SUDO_USER')
    if not user or user == 'root':
        raise ShutdownError("run it with sudo from the fleet user's shell, so the service runs "
                            "as that user")
    try:
        entry = lookup(user)
    except KeyError:
        raise ShutdownError(f'no such user: {user}')
    return user, entry.pw_dir, entry.pw_uid


def render(text, checkout, path, user, home, uid):
    """`text` with its tokens filled in; refuses any value that could mean something to systemd."""
    if (not isinstance(checkout, str) or not os.path.isabs(checkout)
            or not re.fullmatch(r'[A-Za-z0-9/._+-]+', checkout)):
        raise ShutdownError(f'the checkout cannot be written into a unit file: {checkout!r}')
    if not isinstance(path, str) or not re.fullmatch(r'[A-Za-z0-9/._+:@~ -]*', path):
        raise ShutdownError(f'PATH cannot be written into a unit file: {path!r}')
    if (not isinstance(user, str) or user.startswith('-')
            or not re.fullmatch(r'[A-Za-z0-9_.-]+', user)):
        raise ShutdownError(f'the user cannot be written into a unit file: {user!r}')
    if (not isinstance(home, str) or not os.path.isabs(home)
            or not re.fullmatch(r'[A-Za-z0-9/._+-]+', home)):
        raise ShutdownError(f'the home cannot be written into a unit file: {home!r}')
    if not isinstance(uid, int) or isinstance(uid, bool) or uid < 0:
        raise ShutdownError(f'the uid cannot be written into a unit file: {uid!r}')
    return (text.replace('@CHECKOUT@', checkout).replace('@PATH@', path)
            .replace('@USER_UNIT@', f'user@{uid}.service').replace('@USER@', user)
            .replace('@HOME@', home))


def first_line(text):
    return text.split('\n')[0]


def checked(command, argv):
    """Run `argv`; a `ShutdownError` when it fails."""
    code, _out, err = command(argv)
    if code != 0:
        raise ShutdownError(f"{' '.join(argv)} failed: {first_line(err)}")


def write_unit(folder, name, text):
    """Replace `name` in `folder` by `text`, 0644, through a temporary file."""
    handle, temporary = tempfile.mkstemp(prefix=f'.{name}.', dir=folder)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as f:
            os.fchmod(f.fileno(), 0o644)
            f.write(text)
        os.replace(temporary, os.path.join(folder, name))
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)


def turn_on(checkout, env, command, word=None, folder=SYSTEM_FOLDER, euid=None,
            lookup=pwd.getpwnam):
    """Write the shutdown unit, enable it and restart it, and say so."""
    user, home, uid = account(env, euid, lookup)
    if word == 'on-branch':
        raise ShutdownError('the checkout is on a branch; run this from the checkout that '
                            'the fleet runs from')
    if word is not None:
        raise ShutdownError('the checkout cannot be read')
    path = clean_path(env.get('PATH', ''))
    with open(os.path.join(TEMPLATE_FOLDER, SERVICE), encoding='utf-8') as f:
        template = f.read()
    text = render(template, checkout, path, user, home, uid)
    if not os.path.isdir(folder):
        os.makedirs(folder)
        os.chmod(folder, 0o755)
    write_unit(folder, SERVICE, text)
    for argv in (['systemctl', 'daemon-reload'],
                 ['systemctl', 'enable', SERVICE],
                 ['systemctl', 'restart', SERVICE]):
        checked(command, argv)
    print('shutdown on')


def word(path, command):
    """What `status` says of the shutdown service."""
    if not os.path.exists(path):
        return 'off'
    code, out, _err = command(['systemctl', 'show', SERVICE, '--property=ActiveState',
                               '--property=UnitFileState'])
    values = dict(line.split('=', 1) for line in out.split('\n') if '=' in line)
    active, enabled = values.get('ActiveState'), values.get('UnitFileState')
    if code != 0 or not active or not enabled:
        return 'unread'
    if (active, enabled) == ('active', 'enabled'):
        return 'on'
    if (active, enabled) == ('inactive', 'disabled'):
        return 'off'
    return f'{enabled} and {active}'


# ---- the self-test -----------------------------------------------------------------------------

def selftest(expect, _run_command=run_command):
    """The cases of this module; those of the command are in `script/orchestrator`."""
    import io
    import sys
    import types

    checkout = '/srv/fleet/agent_workflow'
    reload = ['systemctl', 'daemon-reload']
    enable = ['systemctl', 'enable', SERVICE]
    restart = ['systemctl', 'restart', SERVICE]
    show = ['systemctl', 'show', SERVICE, '--property=ActiveState',
            '--property=UnitFileState']
    stopping_check = ['systemctl', 'is-system-running']

    with open(os.path.join(TEMPLATE_FOLDER, SERVICE), encoding='utf-8') as f:
        template = f.read()
    directives = ('After=@USER_UNIT@ network-online.target', 'Environment="PATH=@PATH@"',
                  'TimeoutStopSec=60', 'RequiresMountsFor=@HOME@ @CHECKOUT@',
                  'ExecStop=@CHECKOUT@/script/orchestrator shutdown',
                  'WantedBy=multi-user.target')
    expect('the shutdown unit template has its directives',
           [directive in template.split('\n') for directive in directives], [True] * 6)

    class Host:
        """A scratch folder, a recording command and a fake user lookup."""

        def __init__(self, folder):
            self.folder = folder
            self.calls, self.replies = [], {}
            self.env = {'PATH': '/opt/a/bin::rel:/usr/bin:/opt/a/bin', 'SUDO_USER': 'fleet'}
            self.user = types.SimpleNamespace(pw_dir='/home/fleet', pw_uid=1000)

        def command(self, argv):
            self.calls.append(argv)
            if tuple(argv) in self.replies:
                return self.replies[tuple(argv)]
            return 0, '', ''

        def lookup(self, user):
            if user != 'fleet':
                raise KeyError(user)
            return self.user

        def say(self, function, *arguments, **options):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    function(*arguments, **options)
                except ShutdownError as err:
                    return str(err), out.getvalue()
            return None, out.getvalue()

        def files(self):
            found = {}
            if os.path.isdir(self.folder):
                for name in sorted(os.listdir(self.folder)):
                    path = os.path.join(self.folder, name)
                    with open(path, encoding='utf-8') as f:
                        found[name] = (f.read(), os.stat(path).st_mode & 0o777)
            return found

        def mode(self):
            return os.stat(self.folder).st_mode & 0o777

    with tempfile.TemporaryDirectory() as home:
        def for_stopping(code, out):
            h = Host(os.path.join(home, 'unused'))
            h.replies[tuple(stopping_check)] = (code, out, '')
            return is_stopping(h.command), h.calls

        expect('is_stopping',
               (for_stopping(0, 'running\n'), for_stopping(1, 'degraded\n'),
                for_stopping(1, 'stopping\n'), for_stopping(0, 'stopping\n'),
                for_stopping(127, '')),
               ((False, [stopping_check]), (False, [stopping_check]),
                (True, [stopping_check]), (True, [stopping_check]),
                (False, [stopping_check])))

        def refusal(function, *arguments, **options):
            try:
                function(*arguments, **options)
            except ShutdownError as err:
                return str(err)
            return None

        expect('account refuses',
               (refusal(account, {}, euid=1000),
                refusal(account, {}, euid=0),
                refusal(account, {'SUDO_USER': 'root'}, euid=0),
                refusal(account, {'SUDO_USER': 'ghost'}, euid=0,
                        lookup=Host('x').lookup)),
               ('the shutdown service needs root; run it with sudo: '
                'sudo script/orchestrator shutdown install',
                "run it with sudo from the fleet user's shell, so the service runs as that user",
                "run it with sudo from the fleet user's shell, so the service runs as that user",
                'no such user: ghost'))
        expect('account gives the user, home and uid',
               account({'SUDO_USER': 'fleet'}, euid=0, lookup=Host('x').lookup),
               ('fleet', '/home/fleet', 1000))

        good = render(template, checkout, '/opt/a/bin:/usr/bin', 'fleet', '/home/fleet', 1000)
        tokens = ('@CHECKOUT@', '@PATH@', '@USER@', '@HOME@', '@USER_UNIT@')
        expect('render replaces every token',
               ([token in good for token in tokens],
                'After=user@1000.service network-online.target' in good,
                'User=fleet' in good, 'Environment=HOME=/home/fleet' in good,
                f'ExecStop={checkout}/script/orchestrator shutdown' in good),
               ([False] * 5, True, True, True, True))
        expect('render refuses bad values',
               (refusal(render, template, '/srv/a%h', '/usr/bin', 'fleet', '/home/fleet', 1000),
                refusal(render, template, checkout, '/a"b', 'fleet', '/home/fleet', 1000),
                refusal(render, template, checkout, '/usr/bin', '-fleet', '/home/fleet', 1000),
                refusal(render, template, checkout, '/usr/bin', 'fleet', 'home/fleet', 1000),
                refusal(render, template, checkout, '/usr/bin', 'fleet', '/home/fleet', -1)),
               ("the checkout cannot be written into a unit file: '/srv/a%h'",
                'PATH cannot be written into a unit file: \'/a"b\'',
                "the user cannot be written into a unit file: '-fleet'",
                "the home cannot be written into a unit file: 'home/fleet'",
                'the uid cannot be written into a unit file: -1'))

        with tempfile.TemporaryDirectory() as scratch:
            missing = os.path.join(scratch, 'missing.service')
            h = Host(scratch)
            absent = (word(missing, h.command), list(h.calls))
            expect('word off with no file', absent, ('off', []))
            unit = os.path.join(scratch, 'present.service')
            with open(unit, 'w', encoding='utf-8') as f:
                f.write('x')
            for label, code, active, enabled, expected in (
                    ('on', 0, 'active', 'enabled', 'on'),
                    ('off', 0, 'inactive', 'disabled', 'off'),
                    ('unread for a failure', 1, 'active', 'enabled', 'unread'),
                    ('unread with no ActiveState', 0, '', 'enabled', 'unread'),
                    ('unread with no UnitFileState', 0, 'active', '', 'unread'),
                    ('mixed', 0, 'failed', 'enabled', 'enabled and failed')):
                h.calls.clear()
                h.replies[tuple(show)] = (
                    code, f'ActiveState={active}\nUnitFileState={enabled}\n', '')
                expect(f'word {label}', (word(unit, h.command), h.calls),
                       (expected, [show]))

        base = os.path.join(home, 'units')
        mask = os.umask(0o077)
        try:
            h = Host(base)
            told = h.say(turn_on, checkout, h.env, h.command, folder=base, euid=0,
                         lookup=h.lookup)
            files = h.files()
            text = files.get(SERVICE, ('', 0))[0]
            expect('turn_on writes and enables',
                   (told, files.get(SERVICE, ('', 0))[1], h.mode(), h.calls,
                    'Environment="PATH=/opt/a/bin:/usr/bin"' in text,
                    'User=fleet' in text, 'Environment=HOME=/home/fleet' in text,
                    'After=user@1000.service network-online.target' in text,
                    f'ExecStop={checkout}/script/orchestrator shutdown' in text),
                   ((None, 'shutdown on\n'), 0o644, 0o755, [reload, enable, restart],
                    True, True, True, True, True))
            os.chmod(base, 0o700)
            h.env['PATH'] = '/opt/b/bin:/usr/bin'
            h.calls.clear()
            told = h.say(turn_on, checkout, h.env, h.command, folder=base, euid=0,
                         lookup=h.lookup)
            text = h.files().get(SERVICE, ('', 0))[0]
            expect('turn_on again replaces the unit and keeps the folder mode',
                   (told, h.mode(), h.calls, 'Environment="PATH=/opt/b/bin:/usr/bin"' in text),
                   ((None, 'shutdown on\n'), 0o700, [reload, enable, restart], True))
        finally:
            os.umask(mask)

        for label, change, options, message in (
                ('account', lambda h: None, {'euid': 1000}, None),
                ('render', lambda h: h.env.update(PATH='/a"b'), {'euid': 0}, None),
                ('on-branch', lambda h: None, {'euid': 0, 'word': 'on-branch'},
                 'the checkout is on a branch; run this from the checkout that the fleet '
                 'runs from'),
                ('checkout-unread', lambda h: None, {'euid': 0, 'word': 'checkout-unread'},
                 'the checkout cannot be read')):
            folder = os.path.join(home, f'refused-{label}')
            h = Host(folder)
            change(h)
            told = h.say(turn_on, checkout, h.env, h.command, folder=folder,
                         lookup=h.lookup, **options)
            expect(f'turn_on refuses before writing: {label}',
                   (told[0] is not None, message is None or told[0] == message,
                    os.path.exists(folder), h.calls),
                   (True, True, False, []))

        for failing in (reload, enable, restart):
            folder = os.path.join(home, f'fail-{failing[-1]}')
            h = Host(folder)
            h.replies[tuple(failing)] = (1, '', 'no luck\nmore\n')
            told = h.say(turn_on, checkout, h.env, h.command, folder=folder, euid=0,
                         lookup=h.lookup)
            order = [reload, enable, restart]
            expect(f'turn_on command fails: {failing[-1]}',
                   (told, h.calls),
                   ((f"{' '.join(failing)} failed: no luck", ''),
                    order[:order.index(failing) + 1]))

        folder = os.path.join(home, 'broken-replace')
        h = Host(folder)
        real_replace = os.replace

        def broken(_source, _target):
            raise OSError('disk full')

        os.replace = broken
        try:
            try:
                told = h.say(turn_on, checkout, h.env, h.command, folder=folder, euid=0,
                             lookup=h.lookup)
            except OSError as err:
                told = (str(err), '')
        finally:
            os.replace = real_replace
        expect('turn_on write fails leaves no temporary file',
               (told, sorted(h.files())), (('disk full', ''), []))

    missing = execute(['/nonexistent/program'], 60)
    slow = execute([sys.executable, '-I', '-c', 'import time; time.sleep(30)'], 0.2)
    ran = execute([sys.executable, '-I', '-c',
                   'import sys; print(sys.stdin.read() or "none"); sys.exit(3)'], 60)
    expect('a command that is missing, slow or failing',
           (missing[0], bool(missing[2]), slow[0], bool(slow[2]), ran),
           (127, True, 124, True, (3, 'none\n', '')))

    calls = []
    real_execute = globals()['execute']
    globals()['execute'] = lambda argv, seconds: calls.append((argv, seconds)) or (0, '', '')
    try:
        _run_command(['systemctl', 'is-system-running'])
        _run_command(['systemctl', 'show', SERVICE, '--property=ActiveState'])
    finally:
        globals()['execute'] = real_execute
    expect('run_command limits',
           calls,
           [(stopping_check, STOPPING_SECONDS),
            (['systemctl', 'show', SERVICE, '--property=ActiveState'], SYSTEMCTL_SECONDS)])
