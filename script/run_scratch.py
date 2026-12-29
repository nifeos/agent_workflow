#!/usr/bin/env python3
"""Give each run of the launcher a scratch folder on disk, and remove those of ended runs.

    script/run_scratch.py --selftest

`script/opencode_junior` loads this module, gives each run the folder `<cache>/tmp/runs/<session>`,
where `<cache>` is `$XDG_CACHE_HOME` and else `~/.cache`, and sweeps the folders of ended runs.
The launcher holds an exclusive `flock` on the folder itself while a run lasts, so a lock that can
be taken means that the launcher is gone.

The self-test runs over temporary folders only and exits 0 when every case passes.

BUGS.
- A launcher that is killed with SIGKILL can leave its opencode running. A sweep then removes the
  folder under it; nobody collects that run's result.
- A file that another user owns, as rootless podman leaves them, cannot be removed. It stays,
  `status` counts it under `dead`, and each sweep tries again.
- A signal that arrives while a large folder is removed at the end of a run ends the launcher
  before it records the end, so `wait` says `launcher gone`. The next sweep removes the rest.
- A Unix socket's path is at most 107 bytes on Linux and 103 on macOS, and the folder's own takes
  about 60 of them.
- A git worktree that a run adds in its folder goes with the run, but the parent repository keeps
  its record and refuses another worktree of that branch until `git worktree prune`.

Name: provisional, minted 2026-12-28 (UTC) by lane/733-run-scratch.
"""

import contextlib
import fcntl
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time

KEPT_SECONDS = 24 * 60 * 60
SWEEP_SECONDS = 20
SESSION = r'ses_[0-9A-Za-z]{26}'
KEPT = '.kept'
GONE = '.gone-'
USAGE = 'usage: script/run_scratch.py --selftest'


class Error(Exception):
    """The scratch folder cannot be used; the message says why."""


def root(environment):
    """The folder that holds the scratch folders of the runs: `<cache>/tmp/runs`, where `<cache>`
    is `$XDG_CACHE_HOME` and else `~/.cache`. `TMPDIR` is not read."""
    cache = environment.get('XDG_CACHE_HOME') or os.path.join(
        environment.get('HOME') or os.path.expanduser('~'), '.cache')
    return os.path.join(os.path.abspath(cache), 'tmp', 'runs')


def prepare(top):
    """Make the scratch root `top` with mode 0700, and raise Error when it cannot be made, is a
    link, has another owner or others may write in it."""
    try:
        os.makedirs(top, mode=0o700, exist_ok=True)
        status = os.lstat(top)
    except OSError as err:
        raise Error(f'the scratch root {top} cannot be made: {err}')
    if not stat.S_ISDIR(status.st_mode):
        raise Error(f'the scratch root {top} is a link')
    if status.st_uid != os.getuid():
        raise Error(f'the scratch root {top} has another owner')
    if status.st_mode & 0o022:
        raise Error(f'others may write in the scratch root {top}')


def locked(path):
    """A descriptor that holds the lock of the folder at `path`, or None: another process holds
    it, or the path no longer names the folder that was opened."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.samestat(os.fstat(fd), os.lstat(path)):
            return fd
    except (BlockingIOError, FileNotFoundError):
        pass
    except BaseException:
        os.close(fd)
        raise
    os.close(fd)
    return None


def remove(path):
    """Remove the folder or link at `path`, making its folders writable where its owner may, and
    leave a link's target alone."""
    if os.path.islink(path):
        os.unlink(path)
        return
    if not shutil.rmtree.avoids_symlink_attacks:
        return
    shutil.rmtree(path, ignore_errors=True)
    if not os.path.lexists(path):
        return
    with contextlib.suppress(OSError):
        os.chmod(path, 0o700)
    for folder, names, _files in os.walk(path):
        for name in names:
            inner = os.path.join(folder, name)
            with contextlib.suppress(OSError):
                if not os.path.islink(inner):
                    os.chmod(inner, 0o700)
    shutil.rmtree(path, ignore_errors=True)


def discard(path):
    """Rename the scratch folder at `path` out of the way, remove its mark, and remove the renamed
    folder, so that a start of the session never waits on a large removal."""
    gone = f'{path}{GONE}{secrets.token_hex(4)}'
    os.rename(path, gone)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path + KEPT)
    remove(gone)


class Held:
    """The scratch folder that `hold` gives a run: `path`, and `keep`, which a run that leaves its
    folder sets before it ends."""

    def __init__(self, path):
        self.path = path
        self.keep = False


@contextlib.contextmanager
def hold(top, session):
    """Hold the scratch folder `<top>/<session>` for a run: make it with mode 0700, take its lock,
    remove its mark, and yield the `Held` folder. At the end, leave the folder and write
    `<session>.kept` when `keep` is set, and otherwise discard the folder."""
    if not re.fullmatch(SESSION, session):
        raise Error(f'bad session {session!r}')
    prepare(top)
    path = os.path.join(top, session)
    fd = None
    for _ in range(40):
        try:
            with contextlib.suppress(FileExistsError):
                os.mkdir(path, 0o700)
            fd = locked(path)
        except FileNotFoundError:
            continue
        except OSError as err:
            raise Error(f'the scratch folder {path} cannot be used: {err}')
        if fd is not None:
            break
        time.sleep(0.05)
    else:
        raise Error(f'the scratch folder {path} is in use')
    held = Held(path)
    try:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path + KEPT)
        yield held
    finally:
        try:
            with contextlib.suppress(OSError):
                if held.keep:
                    with open(path + KEPT, 'w', encoding='utf-8'):
                        pass
                else:
                    discard(path)
        finally:
            os.close(fd)


def kept(path, now):
    """Whether the scratch folder at `path` has a mark that is less than a day old at `now`."""
    try:
        return now - os.lstat(path + KEPT).st_mtime < KEPT_SECONDS
    except FileNotFoundError:
        return False


def sweep(top, now=None):
    """Remove what a sweep of `top` removes: a folder a removal left, a mark without a folder, and
    the folder of a dead run (no lock and no mark, or a mark a day old at `now`). It takes no
    further folder after `SWEEP_SECONDS` seconds."""
    prepare(top)
    now = time.time() if now is None else now
    began = time.monotonic()
    for name in sorted(os.listdir(top)):
        if time.monotonic() - began >= SWEEP_SECONDS:
            return
        path = os.path.join(top, name)
        with contextlib.suppress(OSError):
            if re.fullmatch(SESSION + re.escape(GONE) + '[0-9a-f]{8}', name):
                remove(path)
            elif re.fullmatch(SESSION + re.escape(KEPT), name):
                if not os.path.lexists(path[:-len(KEPT)]):
                    os.unlink(path)
            elif re.fullmatch(SESSION, name) and not kept(path, now):
                fd = locked(path)
                if fd is not None:
                    try:
                        # a run that ended since the test above may have left its mark
                        if not kept(path, now):
                            discard(path)
                    finally:
                        os.close(fd)


def usage(top):
    """`(running, kept, dead, size)` of the scratch root `top`, where `size` counts the bytes on
    disk of its files and folders and a file with two hard links once."""
    counts, size, seen = {'running': 0, 'kept': 0, 'dead': 0}, 0, set()
    try:
        names = os.listdir(top)
    except FileNotFoundError:
        names = []
    for name in names:
        path = os.path.join(top, name)
        if re.fullmatch(SESSION, name):
            word = 'dead'
            with contextlib.suppress(OSError):
                fd = locked(path)
                if fd is None:
                    word = 'running'
                else:
                    os.close(fd)
                    if os.path.lexists(path + KEPT):
                        word = 'kept'
            counts[word] += 1
        elif GONE in name:
            counts['dead'] += 1
    pending = [top] if names else []
    while pending:
        with contextlib.suppress(OSError), os.scandir(pending.pop()) as entries:
            for entry in entries:
                with contextlib.suppress(OSError):
                    status = entry.stat(follow_symlinks=False)
                    if status.st_nlink > 1 and not stat.S_ISDIR(status.st_mode):
                        if (status.st_dev, status.st_ino) in seen:
                            continue
                        seen.add((status.st_dev, status.st_ino))
                    size += status.st_blocks * 512
                    if stat.S_ISDIR(status.st_mode):
                        pending.append(entry.path)
    return counts['running'], counts['kept'], counts['dead'], size


def selftest():
    """Run the cases of the module over temporary folders only, and exit 0 when they pass."""
    global SWEEP_SECONDS
    failures = []
    count = [0]

    def check(label, got, want):
        count[0] += 1
        if got != want:
            failures.append(f'{label}: got {got!r}, want {want!r}')

    def error_of(top, session):
        try:
            with hold(top, session):
                return None
        except Error as err:
            return str(err)

    with tempfile.TemporaryDirectory() as tmp:
        def make_top(name):
            top = os.path.join(tmp, name)
            prepare(top)
            return top

        check('run_scratch 1 root uses XDG_CACHE_HOME, HOME and ignores TMPDIR',
              (root({'XDG_CACHE_HOME': '/c', 'HOME': '/h', 'TMPDIR': '/t'}),
               root({'HOME': '/h', 'TMPDIR': '/t'})),
              ('/c/tmp/runs', '/h/.cache/tmp/runs'))

        top = make_top('case2')
        outside = os.path.join(tmp, 'outside2')
        os.makedirs(outside)
        os.chmod(outside, 0o750)
        with open(os.path.join(outside, 'kept.txt'), 'w', encoding='utf-8') as f:
            f.write('keep')
        with hold(top, 'ses_' + '2' * 26) as held:
            mode = stat.S_IMODE(os.lstat(held.path).st_mode)
            locked_dir = os.path.join(held.path, 'readonly')
            os.mkdir(locked_dir, 0o700)
            with open(os.path.join(locked_dir, 'file'), 'w', encoding='utf-8') as f:
                f.write('x')
            os.chmod(locked_dir, 0o500)
            nothing = os.path.join(held.path, 'nothing')
            os.mkdir(nothing, 0o700)
            os.chmod(nothing, 0o000)
            os.symlink(outside, os.path.join(held.path, 'link'))
            sweep(top)
            survived = os.path.isdir(held.path)
        outside_ok = (os.path.isdir(outside), os.path.exists(os.path.join(outside, 'kept.txt')),
                      stat.S_IMODE(os.lstat(outside).st_mode))
        check('run_scratch 2 a held folder has mode 0700, a sweep leaves it, and it is gone at the '
              'end, leaving what is outside',
              (mode, survived, sorted(os.listdir(top)), outside_ok),
              (0o700, True, [], (True, True, 0o750)))

        top = make_top('case3')
        session = 'ses_' + '3' * 26
        with hold(top, session) as held:
            with open(os.path.join(held.path, 'file'), 'w', encoding='utf-8') as f:
                f.write('data')
            held.keep = True
        kept_after = (os.path.isdir(held.path), os.path.lexists(held.path + KEPT),
                      os.path.exists(os.path.join(held.path, 'file')))
        sweep(top)
        swept_keeps = (os.path.isdir(held.path), os.path.lexists(held.path + KEPT))
        with hold(top, session) as held:
            next_hold = (os.path.exists(os.path.join(held.path, 'file')),
                         os.path.lexists(held.path + KEPT))
            held.keep = True
        sweep(top, now=time.time() + KEPT_SECONDS + 1)
        later = (os.path.lexists(held.path), os.path.lexists(held.path + KEPT))
        check('run_scratch 3 keep leaves the folder and its mark, a sweep leaves both, the next '
              'hold takes the mark back, and a day later a sweep removes both',
              (kept_after, swept_keeps, next_hold, later),
              ((True, True, True), (True, True), (True, False), (False, False)))

        top = make_top('case4')
        mine, other = 'ses_' + '4' * 26, 'ses_' + '5' * 26
        ready = os.path.join(tmp, 'case4.ready')
        program = (
            "import importlib.machinery, importlib.util, sys, time\n"
            "loader = importlib.machinery.SourceFileLoader('run_scratch_child', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('run_scratch_child', loader)\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(module)\n"
            "with module.hold(sys.argv[2], sys.argv[3]) as held:\n"
            "    open(sys.argv[4], 'w').close()\n"
            "    time.sleep(300)\n")
        with hold(top, mine) as held:
            with open(os.path.join(held.path, 'file'), 'w', encoding='utf-8') as f:
                f.write('mine')
            child = subprocess.Popen(
                [sys.executable, '-B', '-c', program, os.path.abspath(__file__), top, other,
                 ready], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 10
                while not os.path.exists(ready) and time.monotonic() < deadline:
                    time.sleep(0.05)
                child.kill()
                child.wait(timeout=30)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
            sweep(top)
            check('run_scratch 4 a child that holds a folder and gets SIGKILL has its folder swept, '
                  'and the folder this process holds stays',
                  (os.path.exists(ready), os.path.isdir(held.path),
                   os.path.exists(os.path.join(held.path, 'file')),
                   os.path.lexists(os.path.join(top, other))),
                  (True, True, True, False))

        top = make_top('case5')
        outside = os.path.join(tmp, 'outside5')
        os.makedirs(outside)
        os.chmod(outside, 0o750)
        with open(os.path.join(outside, 'kept.txt'), 'w', encoding='utf-8') as f:
            f.write('keep')
        gone_folder = os.path.join(top, 'ses_' + '6' * 26 + GONE + 'deadbeef')
        os.mkdir(gone_folder, 0o700)
        gone_link = os.path.join(top, 'ses_' + '7' * 26 + GONE + 'feedface')
        os.symlink(outside, gone_link)
        orphan = os.path.join(top, 'ses_' + '8' * 26 + KEPT)
        open(orphan, 'w', encoding='utf-8').close()
        other_file = os.path.join(top, 'stray.txt')
        with open(other_file, 'w', encoding='utf-8') as f:
            f.write('stray')
        other_dir = os.path.join(top, 'other')
        os.mkdir(other_dir, 0o700)
        sweep(top)
        check('run_scratch 5 a gone folder, a gone link and a mark without a folder are swept, and '
              'other names and a link target stay',
              (os.path.lexists(gone_folder), os.path.lexists(gone_link),
               os.path.lexists(orphan), os.path.isdir(outside),
               os.path.exists(os.path.join(outside, 'kept.txt')),
               stat.S_IMODE(os.lstat(outside).st_mode), os.path.exists(other_file),
               os.path.isdir(other_dir)),
              (False, False, False, True, True, 0o750, True, True))

        real = os.path.join(tmp, 'real6')
        os.makedirs(real)
        link_top = os.path.join(tmp, 'link6')
        os.symlink(real, link_top)
        writable = os.path.join(tmp, 'open6')
        os.makedirs(writable)
        os.chmod(writable, 0o777)
        good = make_top('case6')
        link_msg = error_of(link_top, 'ses_' + '9' * 26)
        open_msg = error_of(writable, 'ses_' + '9' * 26)
        bad_msg = error_of(good, '../escape')
        session = 'ses_' + 'a' * 26
        with hold(good, session):
            second_msg = error_of(good, session)
        check('run_scratch 6 a link root, a writable root and a bad session raise Error, and a '
              'second hold of a held session is in use',
              (bool(link_msg and 'is a link' in link_msg),
               bool(open_msg and 'others may write' in open_msg),
               bool(bad_msg and 'bad session' in bad_msg),
               bool(second_msg and 'is in use' in second_msg)),
              (True, True, True, True))

        top = make_top('case7')
        running, mark = 'ses_' + 'b' * 26, 'ses_' + 'c' * 26
        kept_path = os.path.join(top, mark)
        os.mkdir(kept_path, 0o700)
        open(kept_path + KEPT, 'w', encoding='utf-8').close()
        dead = os.path.join(top, 'ses_' + 'd' * 26)
        os.mkdir(dead, 0o700)
        with hold(top, running):
            counts = usage(top)[:3]
        top2 = make_top('case7size')
        linked = os.path.join(top2, 'real')
        with open(linked, 'wb') as f:
            f.write(b'x' * 100000)
        os.link(linked, os.path.join(top2, 'link'))
        size = usage(top2)[3]
        check('run_scratch 7 usage counts one running, one kept and one dead folder, and counts '
              'a file with two hard links once',
              (counts, size), ((1, 1, 1), os.lstat(linked).st_blocks * 512))

        top = make_top('case8')
        dead = os.path.join(top, 'ses_' + 'd' * 26)
        os.mkdir(dead, 0o700)
        saved = SWEEP_SECONDS
        try:
            SWEEP_SECONDS = 0
            sweep(top)
            left = os.path.lexists(dead)
            SWEEP_SECONDS = saved
            sweep(top)
            gone = not os.path.lexists(dead)
        finally:
            SWEEP_SECONDS = saved
        check('run_scratch 8 with SWEEP_SECONDS 0 a sweep leaves a dead folder, and with its value '
              'put back the next one removes it', (left, gone), (True, True))

    for line in failures:
        print(f'run_scratch selftest: {line}', file=sys.stderr)
    if failures:
        return 1
    print(f'run_scratch selftest: {count[0]} cases pass')
    return 0


def main(argv):
    """Run `--selftest`, or print usage and return 2."""
    if argv[1:] == ['--selftest']:
        return selftest()
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
