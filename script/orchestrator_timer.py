"""The systemd user timer that runs `script/orchestrator pass` every 5 minutes.

`script/orchestrator` imports this module for `timer on`, `timer off` and `status`; it is not a
command. Every function that asks systemd something takes `command`, a callable
`command(argv) -> (code, stdout, stderr)`; `run_command` is the real one, with no input and a limit
of `SYSTEMCTL_SECONDS`, and a program that is missing or does not end in time gives code 127 or 124
with its reason as stderr. A refusal is a `TimerError` that carries its message.

`unit_folder(env)` is `systemd/user` under `$XDG_CONFIG_HOME` when that is an absolute path, else
under `~/.config` of `$HOME`. `clean_path(path)` keeps the entries of a `PATH` in order, without
the empty ones, the relative ones and doubles. `render(text, checkout, path)` fills `@CHECKOUT@` and
`@PATH@` of a unit file, and refuses a value with a character that could mean something to systemd.

`turn_on(checkout, env, command, word, which)` refuses, before it writes anything, a checkout that
`word` says is on a branch or unread, a `PATH` without `gh` or `git`, a host with no systemd user
manager, a state, cache, configuration, policy or ledger variable that differs between this shell
and the manager, and a value that cannot be rendered. It then writes `agent-workflow-pass.service`
and `agent-workflow-pass.timer` (0644), from the files of those names in `script/systemd/`, into the
unit folder (created 0755), runs `daemon-reload`, `enable` and `restart`, and says whether the user
lingers. `turn_off(env, command)` disables and stops the timer alone; it leaves both files and every
run. `timer_word(env, command)` is `off`, `on`, `unread`, or `<UnitFileState> and <ActiveState>`; it
runs nothing when there is no timer file.

`selftest(expect)` uses a scratch `HOME` and `XDG_CONFIG_HOME` and a recording `command`; no case
reaches `systemctl` or `loginctl`.

BUGS. A changed unit file reaches a host only when a person runs `timer on` again. A run gets no
variable of the person's shell but `PATH`. systemd only, so a macOS host runs `pass` by hand or from
a job of its own. `turn_off` and `timer_word` judge by the file in this shell's configuration
folder, while `systemctl --user list-timers` shows what the manager runs. A value that
`show-environment` prints in quotes, as it does for one with a space, reads as different from the
shell's and refuses `timer on`. A unit folder or file that cannot be written is an `OSError`, not a
`TimerError`.

Name: provisional, minted 2026-12-22 (UTC) by lane/388-timer, with the module, its functions, the
unit names `agent-workflow-pass.service` and `agent-workflow-pass.timer`, `script/systemd/` and the
subcommand `timer`.
"""

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

TIMER = 'agent-workflow-pass.timer'
SERVICE = 'agent-workflow-pass.service'
SYSTEMCTL_SECONDS = 60
UNIT_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'systemd')
SHARED = ('XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
          'AGENT_WORKFLOW_LEDGER')


class TimerError(Exception):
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
    """The real `command`."""
    return execute(argv, SYSTEMCTL_SECONDS)


def unit_folder(env):
    """The folder of this user's units."""
    config = env.get('XDG_CONFIG_HOME', '')
    if not os.path.isabs(config):
        home = env.get('HOME', '')
        if not home:
            raise TimerError('neither XDG_CONFIG_HOME nor HOME names a configuration folder')
        config = os.path.join(home, '.config')
    return os.path.join(config, 'systemd', 'user')


def clean_path(path):
    """The absolute entries of `path`, in order, each once."""
    return os.pathsep.join(dict.fromkeys(
        entry for entry in path.split(os.pathsep) if os.path.isabs(entry)))


def render(text, checkout, path):
    """`text` with `@CHECKOUT@` and `@PATH@` filled in."""
    if not os.path.isabs(checkout) or not re.fullmatch(r'[A-Za-z0-9/._+-]+', checkout):
        raise TimerError(f'the checkout cannot be written into a unit file: {checkout!r}')
    if not re.fullmatch(r'[A-Za-z0-9/._+:@~ -]*', path):
        raise TimerError(f'PATH cannot be written into a unit file: {path!r}')
    return text.replace('@CHECKOUT@', checkout).replace('@PATH@', path)


def first_line(text):
    return text.split('\n')[0]


def checked(command, argv, advice=''):
    """Run `argv`; a `TimerError` when it fails."""
    code, _out, err = command(argv)
    if code != 0:
        raise TimerError(f"{' '.join(argv)} failed: {first_line(err)}{advice}")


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


def turn_on(checkout, env, command, word, which=shutil.which):
    """Write both units, enable and restart the timer, and say what that did."""
    if word == 'on-branch':
        raise TimerError('the checkout is on a branch; run this from the checkout that the fleet '
                         'runs from')
    if word is not None:
        raise TimerError('the checkout cannot be read')
    path = clean_path(env.get('PATH', ''))
    for name in ('gh', 'git'):
        if which(name, path=path) is None:
            raise TimerError(f'{name} is not on PATH')
    code, out, err = command(['systemctl', '--user', 'show-environment'])
    if code != 0:
        raise TimerError(f'no systemd user manager answers: {first_line(err)}')
    manager = dict(line.split('=', 1) for line in out.split('\n') if '=' in line)
    for name in SHARED:
        if env.get(name, '') != manager.get(name, ''):
            raise TimerError(f'{name} differs between this shell and the systemd user manager; a '
                             'pass would use other files than this shell does')
    folder = unit_folder(env)
    units = []
    for name in (SERVICE, TIMER):
        with open(os.path.join(UNIT_FOLDER, name), encoding='utf-8') as f:
            units.append((name, render(f.read(), checkout, path)))
    if not os.path.isdir(folder):
        os.makedirs(folder)
        os.chmod(folder, 0o755)
    for name, text in units:
        write_unit(folder, name, text)
    for argv in (['systemctl', '--user', 'daemon-reload'],
                 ['systemctl', '--user', 'enable', TIMER],
                 ['systemctl', '--user', 'restart', TIMER]):
        checked(command, argv, '; run script/orchestrator timer off')
    print(f'timer on: a pass every 5 minutes from {checkout}')
    _code, out, _err = command(['loginctl', 'show-user', str(os.getuid()),
                                '--property=Linger', '--value'])
    if out.strip() != 'yes':
        print('no pass runs while you are logged out, and logging out ends the runs that passes '
              'started; to change that: loginctl enable-linger')


def turn_off(env, command):
    """Disable and stop the timer, when there is a timer file."""
    folder = unit_folder(env)
    if not os.path.exists(os.path.join(folder, TIMER)):
        print(f'timer off: no timer file in {folder}')
        return
    checked(command, ['systemctl', '--user', 'disable', '--now', TIMER])
    print('timer off')


def timer_word(env, command):
    """What `status` says of the timer."""
    if not os.path.exists(os.path.join(unit_folder(env), TIMER)):
        return 'off'
    code, out, _err = command(['systemctl', '--user', 'show', TIMER, '--property=ActiveState',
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

def selftest(expect):
    """The cases of this module; those of the command are in `script/orchestrator`."""
    import io

    checkout = '/srv/fleet/agent_workflow'
    linger = ['loginctl', 'show-user', str(os.getuid()), '--property=Linger', '--value']
    shown = ['systemctl', '--user', 'show-environment']
    reload = ['systemctl', '--user', 'daemon-reload']
    enable = ['systemctl', '--user', 'enable', 'agent-workflow-pass.timer']
    restart = ['systemctl', '--user', 'restart', 'agent-workflow-pass.timer']
    disable = ['systemctl', '--user', 'disable', '--now', 'agent-workflow-pass.timer']
    show = ['systemctl', '--user', 'show', 'agent-workflow-pass.timer', '--property=ActiveState',
            '--property=UnitFileState']
    logged_out = ('no pass runs while you are logged out, and logging out ends the runs that '
                  'passes started; to change that: loginctl enable-linger\n')
    done = f'timer on: a pass every 5 minutes from {checkout}\n'

    def service_text(path):
        return ('[Unit]\n'
                'Description=One unattended pass of the agent_workflow fleet\n'
                '\n'
                '[Service]\n'
                'Type=oneshot\n'
                f'Environment="PATH={path}"\n'
                f'ExecStart={checkout}/script/orchestrator pass\n'
                "# The runs that a pass starts stay in this unit's control group and must outlive "
                'the pass.\n'
                'KillMode=process\n'
                'OOMPolicy=continue\n'
                '# A pass that hangs holds pass.lock and would stop every later one.\n'
                'TimeoutStartSec=1h\n')

    timer_text = ('[Unit]\n'
                  'Description=Run a pass of the agent_workflow fleet every 5 minutes\n'
                  '\n'
                  '[Timer]\n'
                  'OnCalendar=*:0/5\n'
                  'AccuracySec=30s\n'
                  '\n'
                  '[Install]\n'
                  'WantedBy=timers.target\n')

    class Host:
        """A scratch home, a recording command and a stand-in for `which`."""

        def __init__(self, home):
            self.env = {'HOME': home, 'XDG_CONFIG_HOME': os.path.join(home, 'config'),
                        'PATH': '/opt/a/bin:/usr/bin'}
            self.folder = os.path.join(home, 'config', 'systemd', 'user')
            self.manager = {'XDG_CONFIG_HOME': self.env['XDG_CONFIG_HOME']}
            self.calls, self.searched, self.missing, self.replies = [], [], set(), {}

        def command(self, argv):
            self.calls.append(argv)
            if tuple(argv) in self.replies:
                return self.replies[tuple(argv)]
            if argv == shown:
                return 0, ''.join(f'{k}={v}\n' for k, v in self.manager.items()), ''
            return 0, 'yes\n' if argv == linger else '', ''

        def which(self, name, path=None):
            self.searched.append((name, path))
            return None if name in self.missing else f'/usr/bin/{name}'

        def say(self, function, *arguments):
            """`(message of the TimerError or None, stdout)`."""
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    function(*arguments)
                except TimerError as err:
                    return str(err), out.getvalue()
            return None, out.getvalue()

        def on(self, where=checkout, word=None):
            return self.say(turn_on, where, self.env, self.command, word, self.which)

        def off(self):
            return self.say(turn_off, self.env, self.command)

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

        def place(self, name=TIMER):
            os.makedirs(self.folder, exist_ok=True)
            with open(os.path.join(self.folder, name), 'w', encoding='utf-8') as f:
                f.write('x')

    @contextlib.contextmanager
    def host():
        with tempfile.TemporaryDirectory() as home:
            yield Host(home)

    def written(path):
        return {'agent-workflow-pass.service': (service_text(path), 0o644),
                'agent-workflow-pass.timer': (timer_text, 0o644)}

    with host() as h:
        h.env['PATH'] = '/opt/a/bin::rel:/usr/bin:/opt/a/bin'
        replaced, real_replace = [], os.replace

        def replace(source, target):
            replaced.append((os.path.dirname(source), os.path.basename(target)))
            real_replace(source, target)

        mask = os.umask(0o077)
        os.replace = replace
        try:
            told = h.on()
        finally:
            os.replace = real_replace
            os.umask(mask)
        expect('timer on writes and enables',
               (told, h.files(), h.mode(), h.calls, replaced, h.searched),
               ((None, done), written('/opt/a/bin:/usr/bin'), 0o755,
                [shown, reload, enable, restart, linger],
                [(h.folder, 'agent-workflow-pass.service'),
                 (h.folder, 'agent-workflow-pass.timer')],
                [('gh', '/opt/a/bin:/usr/bin'), ('git', '/opt/a/bin:/usr/bin')]))
        os.chmod(h.folder, 0o700)
        h.env['PATH'] = '/opt/b/bin:/usr/bin'
        h.calls.clear()
        told = h.on()
        expect('timer on again', (told, h.files(), h.mode(), h.calls),
               ((None, done), written('/opt/b/bin:/usr/bin'), 0o700,
                [shown, reload, enable, restart, linger]))

    def refusal(label, message, calls, change=None, **options):
        with host() as h:
            if change:
                change(h)
            told = h.on(**options)
            expect(f'timer on refusals: {label}', (told, h.files(), h.calls),
                   ((message, ''), {}, calls))

    on_branch = ('the checkout is on a branch; run this from the checkout that the fleet runs '
                 'from')

    def no_manager(h):
        h.replies[tuple(shown)] = (1, '', 'Failed to connect to bus\nmore\n')

    def differs(name):
        return (f'{name} differs between this shell and the systemd user manager; a pass would '
                'use other files than this shell does')

    refusal('on a branch', on_branch, [], word='on-branch')
    refusal('unread checkout', 'the checkout cannot be read', [], word='checkout-unread')
    refusal('on a branch and no gh', on_branch, [], lambda h: h.missing.add('gh'),
            word='on-branch')
    refusal('no gh', 'gh is not on PATH', [], lambda h: h.missing.add('gh'))
    refusal('no git', 'git is not on PATH', [], lambda h: h.missing.add('git'))
    refusal('no gh and no user manager', 'gh is not on PATH', [],
            lambda h: (h.missing.add('gh'), no_manager(h)))
    refusal('no user manager', 'no systemd user manager answers: Failed to connect to bus',
            [shown], no_manager)
    refusal('a checkout with %', "the checkout cannot be written into a unit file: '/srv/a%h'",
            [shown], where='/srv/a%h')
    refusal('a relative checkout', "the checkout cannot be written into a unit file: 'srv/a'",
            [shown], where='srv/a')
    refusal('a PATH with a quote', 'PATH cannot be written into a unit file: \'/a"b\'',
            [shown], lambda h: h.env.update(PATH='/a"b'))
    for name in ('XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME',
                 'AGENT_WORKFLOW_ORCHESTRATOR', 'AGENT_WORKFLOW_LEDGER'):
        refusal(f'{name} set only in the shell', differs(name), [shown],
                lambda h: (h.env.update({name: '/x'}), h.manager.pop(name, None)))
        refusal(f'{name} set only in the manager', differs(name), [shown],
                lambda h: (h.env.pop(name, None), h.manager.update({name: '/y'})))
    refusal('no configuration folder',
            'neither XDG_CONFIG_HOME nor HOME names a configuration folder', [shown],
            lambda h: (h.env.pop('HOME'), h.env.pop('XDG_CONFIG_HOME'), h.manager.clear()))

    with host() as h:
        h.env['XDG_STATE_HOME'] = ''
        h.manager['XDG_CACHE_HOME'] = ''
        expect('timer on takes unset and empty as the same', h.on(), (None, done))

    for failing in (reload, enable, restart):
        with host() as h:
            h.replies[tuple(failing)] = (1, '', 'no luck\nmore\n')
            told = h.on()
            order = [shown, reload, enable, restart]
            expect(f'timer on command fails: {failing[2]}', (told, h.calls),
                   ((f"{' '.join(failing)} failed: no luck; run script/orchestrator timer off",
                     ''), order[:order.index(failing) + 1]))

    for label, reply, line in (('no', (0, 'no\n', ''), logged_out),
                               ('unread', (1, '', 'no user\n'), logged_out),
                               ('yes', (0, 'yes\n', ''), '')):
        with host() as h:
            h.replies[tuple(linger)] = reply
            expect(f'timer on without linger: {label}', h.on(), (None, done + line))

    with host() as h:
        real_replace = os.replace

        def broken(_source, _target):
            raise OSError('disk full')

        os.replace = broken
        try:
            h.on()
            raised = None
        except OSError as err:
            raised = str(err)
        finally:
            os.replace = real_replace
        expect('timer on write fails leaves no temporary file', (raised, h.files()),
               ('disk full', {}))

    with host() as h:
        none = h.off()
        expect('timer off with no file', (none, h.calls),
               ((None, f'timer off: no timer file in {h.folder}\n'), []))
        h.place()
        h.place(SERVICE)
        told = h.off()
        expect('timer off', (told, h.calls, sorted(h.files())),
               ((None, 'timer off\n'), [disable],
                ['agent-workflow-pass.service', 'agent-workflow-pass.timer']))
        h.replies[tuple(disable)] = (1, '', 'refused\nmore\n')
        expect('timer off failure is reported', h.off(),
               (f"{' '.join(disable)} failed: refused", ''))

    with host() as h:
        absent = (timer_word(h.env, h.command), list(h.calls))
        expect('timer word off with no file', absent, ('off', []))
        h.place()
        for label, code, active, enabled, word in (
                ('off', 0, 'inactive', 'disabled', 'off'),
                ('on', 0, 'active', 'enabled', 'on'),
                ('unread for a failure', 1, 'active', 'enabled', 'unread'),
                ('unread with no ActiveState', 0, '', 'enabled', 'unread'),
                ('unread with no UnitFileState', 0, 'active', '', 'unread'),
                ('failed', 0, 'failed', 'enabled', 'enabled and failed'),
                ('active but disabled', 0, 'active', 'disabled', 'disabled and active'),
                ('enabled but inactive', 0, 'inactive', 'enabled', 'enabled and inactive')):
            h.calls.clear()
            h.replies[tuple(show)] = (
                code, f'ActiveState={active}\nUnitFileState={enabled}\n', '')
            expect(f'timer word {label}', (timer_word(h.env, h.command), h.calls),
                   (word, [show]))

    expect('unit folder under HOME when XDG_CONFIG_HOME is relative or unset',
           (unit_folder({'HOME': '/h', 'XDG_CONFIG_HOME': 'rel'}), unit_folder({'HOME': '/h'})),
           ('/h/.config/systemd/user', '/h/.config/systemd/user'))

    missing = execute(['/nonexistent/program'], 60)
    slow = execute([sys.executable, '-I', '-c', 'import time; time.sleep(30)'], 0.2)
    ran = execute([sys.executable, '-I', '-c',
                   'import sys; print(sys.stdin.read() or "none"); sys.exit(3)'], 60)
    expect('a command that is missing, slow or failing',
           (missing[0], bool(missing[2]), slow[0], bool(slow[2]), ran),
           (127, True, 124, True, (3, 'none\n', '')))

    with open(os.path.join(UNIT_FOLDER, SERVICE), encoding='utf-8') as f:
        lines = f.read().split('\n')
    expect('unit files keep the runs',
           ('KillMode=process' in lines, 'Type=oneshot' in lines,
            [line for line in lines if line.startswith(('[Install]', 'Memory', 'WantedBy'))]),
           (True, True, []))
