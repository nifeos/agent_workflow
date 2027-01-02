#!/usr/bin/env python3
"""Return from a long call early, and deliver its result on a later call.

`script/short_wait.py --selftest` checks this module. Its callers are `script/heavy` and
`script/opencode_junior`.

When `OPENCODE_JUNIOR_CALL_SECONDS` and `OPENCODE_JUNIOR_CALLS` are set, a call returns with
status 76 after that many seconds while its command goes on. The next identical call returns to
the command, and the last one prints its whole output and exits with its status. Every name in
this module is provisional, minted 2026-12-28 (UTC) by lane/763-short-waits (#837).
Names: the `key` parameter of `run` and `started` are provisional, minted 2027-01-02 (UTC) by
lane/835-review-wait-short-wait in nifeos/agent_workflow#835.

CONSTANTS.
`SECONDS = 'OPENCODE_JUNIOR_CALL_SECONDS'`, `FOLDER = 'OPENCODE_JUNIOR_CALLS'`, `AGAIN = 76`,
`POLL_SECONDS = 0.2`.

FUNCTIONS.
- `bare(env)`: a copy of `env` without the two variables.
- `call_seconds(env)`: the integer above 0 in `SECONDS` when `FOLDER` is set and not empty, else
  None. Anything else in `SECONDS` is None.
- `left(folder)`: the `label` of each record in `folder`, oldest first by the modification time of
  its `begun` file. A record is a folder whose name has 32 characters, which leaves out the `.old`
  folders that `_remove_record` makes. An absent `folder` gives an empty list, and a record without
  `begun` is left out. A `begun` that cannot be read, or that has no `label` of type string, gives
  `(unreadable)`. A run that finished and whose result no call collected counts too, since its
  record is still there. `script/opencode_junior` calls it after `run_child` has ended every process
  of the session, and then removes the folder; the end of a session ends the run, since the
  launcher is its subreaper and kills every descendant.
- `stamp(path)`: the list `[path, inode, st_ctime_ns]` from `lstat`. When the path does not exist,
  the same for the nearest folder above it that does. When `lstat` fails in another way,
  `[path, null, null]`.
- `snapshot()`: the object with `folder`, `born`, `top`, `head`, `tree` and `stamps` of rule 7.
- `changed(begun)`: None when the files are as `begun` holds them, else the text that names what
  changed, by rule 7.
- `run(command, name, label, key=None)`: the contract below; returns an exit status. `name` begins
  each message and `label` is the command as shown. `key`, when given, is 32 lowercase hexadecimal
  digits and names the record `<FOLDER>/<key>` instead of one that `_key` derives, so that a caller
  whose repeated calls have different arguments gives the same key to find the same run; a keyed
  run never compares the checkout.
- `started(folder, key)`: the `at` string of the `begun` of the record `key` in `folder`, or None
  when the record or its `begun` cannot be read, is not a JSON object, or has no `at` of type
  string.

THE CONTRACT OF `run`.
1. The record is the folder `<FOLDER>/<key>`, folders 0700, files 0600; `FOLDER` is made when it is
   absent. When the folder, the record or a file that rule 3 needs cannot be made, opened or
   written, or the supervisor cannot be forked, the call prints `<name>: cannot make or open the
   record <path>: <error>; nothing started`, leaves no `begun` and returns 2, and no command
   starts. When the working directory is gone, it does the same with `<name>: cannot read the
   working directory: <error>; nothing started`. `key` is the first 32 hexadecimal digits of the
   SHA-256 of the JSON of `[OPENCODE_SESSION_ID or null, the working directory, command, the
   environment as sorted pairs]`. The environment leaves out `_`, `SHLVL`, `PWD`, `OLDPWD` and each
   name that begins `OPENCODE`. So `CARGO_TARGET_DIR=a` and `CARGO_TARGET_DIR=b` before one command
   are two runs. A `key` given to `run` is the record's name instead: `<FOLDER>/<key>`, which must
   be 32 lowercase hexadecimal digits so that `left` lists it; a caller whose repeated calls have
   different arguments gives the same key to find the same run. `started(folder, key)` gives the
   `at` string of the `begun` of that record, or None when the record or its `begun` cannot be
   read, is not a JSON object, or has no `at` of type string.
2. One caller. A call takes an exclusive `flock` on `caller` without waiting. When another holds
   it, the call looks again every `POLL_SECONDS` seconds until its own limit, counted from its
   start, and only then says `another call waits for it` and returns 76. After taking it, the
   call checks that `caller` is still the same file (inode), and starts over when it is not or is
   gone, since a call that delivers a result removes the record. So of two identical calls at the
   same time, the second returns to the run when the first gives up, and runs the command anew
   when the first delivered, as two calls do today.
3. Start, when the record has no `begun`: take an exclusive `flock` on `lock`, open `out`, and
   open `err`, or use `out` for both when descriptors 1 and 2 are the same file (`st_dev`,
   `st_ino`); all three in append mode where they are written. Write `begun` (through
   `begun.new` and a rename), a JSON object with `label`, `at` (UTC) and the object of
   `snapshot()` (rule 7). Flush the standard streams. Then fork the supervisor.
4. The supervisor calls `setsid`, closes its copy of the `caller` descriptor, and puts `out` and
   `err` in place of descriptors 1 and 2 before anything else. Without this the shell call does
   not end while the command runs. It writes its process ID to `pid` (through `pid.new` and a
   rename) and runs the command with standard input inherited and the environment `bare`, in the
   supervisor's own process group. It writes the return code to `exit.new`, renames that to
   `exit`, and leaves with `os._exit`, also after an exception. A command that cannot be started
   gives 127 and a line in `err`.
5. The descriptors of the locks. The call closes its copy of `lock` right after the fork, and the
   supervisor closes its copy of `caller`. Neither calls `LOCK_UN`, which would release the lock
   for both, since they share it. The command inherits `lock` (`pass_fds`). So `lock` is free
   only once the supervisor and the command have both ended, and a supervisor that is killed
   alone does not make the next call start the command a second time beside the first. The
   command also inherits each descriptor above 2 that the call itself was given, such as the one
   of `<(...)` or `3<file`: `run` lists them from `/proc/self/fd` before it opens a file, and
   passes them beside `lock`.
6. Wait: look for `exit` every `POLL_SECONDS` seconds. When `lock` can be taken and there still
   is no `exit`, looked for once more after taking it, the run is gone: remove the record, say
   `its run ended without a result`, and return 76. When the seconds since the start of this call
   reach the limit, say `still running after <n> s`, counted from `at`, and return 76. When this
   call did not start the run and `changed` names something at that moment, the message goes on:
   `; <what> changed since it began, so its result may be dropped. If you made that change, first
   end the run with: kill -- "-$(cat <the record>/pid)"`. That ends the command too when it has no
   `timeout`, since it is in the group, and it is the form of `kill` that the rule hook allows.
7. A result holds for the files it read. `snapshot()` also holds `folder`, the pair `[st_dev,
   st_ino]` of the working directory, inside a repository or not. `changed` compares it first, also
   when `top` is null, and returns `the working directory`. The comparison of `folder` takes `born`
   with it: the text that `stat -c %w .` prints, the time the folder was made, or null when that
   command fails or is absent. When either differs, the working directory changed. The
   inode number alone is not enough: once the run has ended, ext4 can give the number of the
   deleted folder to the new one. `top` is the folder that `git rev-parse --show-toplevel` names.
   `head` is `git rev-parse HEAD`. `tree` is the SHA-256 of `git diff HEAD --binary --no-ext-diff
   --no-textconv`. `stamps` is an object from absolute path to `stamp(path)`, for each path that
   `git diff HEAD --name-only --no-renames --no-ext-diff -z` lists at the start, and each that `git
   ls-files --others --exclude-standard -z` lists then. It leaves out an untracked file that is
   descriptor 1 or 2 of the call itself (the same `st_dev` and `st_ino`), since the output of a
   call is not an input of its command. A stamp differs after any write, also when the content is
   the same again. A file that such a call deletes and restores is caught by the stamp of its
   folder. Each git command runs with `git --no-optional-locks` in `top`, since `ls-files` lists
   only what is below its working directory. When one of them fails at the start (outside a
   repository, or before its first commit), `top` is null and nothing but `folder` is compared.
   `changed` looks in this order and returns the first that differs: `folder`, as above; `HEAD`;
   the path of a stamp; for `tree`, the first path that `git diff HEAD --name-only --no-renames
   --no-ext-diff -z` lists now and `stamps` does not hold, or `a tracked file` when there is none.
   It returns `the repository` when git now fails. When a call other than the one that started the
   run finds `exit`, and `changed` names something, it prints none of the output, removes the
   record and returns 76 with the message for a dropped result (below). A file that was clean at
   the start has no stamp, so a command that changes such a file and restores it still delivers. A
   file that appeared since the start does not drop the result, since a gate may write one. A run
   with a given `key` does not compare the checkout: its `begun` holds no snapshot, and a changed
   file never drops its result.
8. Deliver, when `exit` is there and rule 7 does not drop it: write `out` to standard output and
   `err` to standard error, byte for byte, ignoring a closed pipe; then remove the record (rename
   it, then delete it) and return the code. A negative code `-n` is returned as `128 + n`, which
   is what the shell shows today.

Every message goes to standard error on one line:
`<name>: NOT FINISHED (exit 76): <what happened>: <label>. Run exactly the same command again
now, with no other call and no text before it.` Only a dropped result ends in another way, since
the same call can drop the next one too: `<name>: NOT FINISHED (exit 76): <what> changed while it
ran, so its result is dropped: <label>. If the command writes that path, have it write outside
the repository or have git ignore the path. If this shell call changes the path and puts it
back, change it in a call of its own before this one, and put it back only after the result. If
this shell call makes its folder again, do that in a call of its own before this one. Otherwise
run exactly the same command again now, with no other call and no text before it.`

BUGS.
- The status is lost when the shell call pipes the command or runs something after it, and the
  message too when a filter reads standard error. The call must be the last command of its shell
  call, with no pipe after it.
- A file that was clean at the start, and is changed and put back between two calls, is not seen,
  by an edit or by a commit that is taken back. A file created after the start does not drop the
  result, and neither does an edit in a repository outside the working directory that the command
  reads. Ignored files are not looked at.
- An ignored file or folder that the shell call removes or writes before this command, such as a
  cache under `target/`, is changed under the running command at each repeated call, and nothing
  notices it.
- `git add` of an untracked file between two calls drops the result.
- Outside a repository, or before its first commit, a change of a file's content is not seen.
- An argument or a variable whose value differs at each call, such as `$(mktemp -d)`, makes each
  call a new run beside the last. Set such a value in a call of its own, and write it out here.
- Where `stat -c %w` gives no time, a working directory that is made anew after the run has ended
  can have the inode number of the old one, and then the result is delivered.
- While a tracked file is deleted and the deletion is not committed, any file that is made or
  removed in its folder drops the result.
- A command that takes longer than the limit never delivers when each run writes a tracked file,
  or a file that was untracked at its start, such as a report or a log that git does not ignore.
  The message names the file. The file that the redirection of the call itself writes does not
  count, unless git tracks it; a file behind a pipe does (`| tee -a gate.log`).
- A command that changes files and restores them, as `script/falsifications --sweep` in nifeos/nife
  does, delivers only when those files were clean at its start.
- The end of the shell call does not end the command, so a limit such as `timeout 900` bounds it
  only when it stands in the command, and not before the call.
- "timeout" puts itself and its command in a group of their own, so the kill line of rule 6 ends
  the supervisor and not the command, and the same call returns 76 until the limit of "timeout"
  ends it.
- A process that the command starts in a session of its own is not in the group.
- Standard input, and each other descriptor that the command inherits, is that of the call that
  starts the run. None is part of the key, so a later call with other input gets the first result.
  One that is a copy of the call's own output, such as `3>&1`, keeps the shell call open until the
  command ends.
- A command that itself exits 76 is delivered as 76 with no message, so a session that follows the
  status alone runs it again without end.
- A `key` given to `run` is trusted as the record's name: a key that is not 32 lowercase
  hexadecimal digits makes a record that `left` does not list, and two runs with the same key are
  one run.
- A keyed run delivers a result even if the files it read changed; the caller's key promises that
  the work does not depend on the checkout.
- The output comes at the end and not while the command runs.
- The records are files of the same user, so a process of that user can write a false one.
"""

import contextlib
import datetime
import errno
import fcntl
import hashlib
import io
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time

SECONDS = "OPENCODE_JUNIOR_CALL_SECONDS"
FOLDER = "OPENCODE_JUNIOR_CALLS"
AGAIN = 76
POLL_SECONDS = 0.2


def bare(env):
    """A copy of `env` without the two variables of a short call."""
    return {name: value for name, value in env.items() if name not in (SECONDS, FOLDER)}


def call_seconds(env):
    """The integer above 0 in SECONDS when FOLDER is set and not empty, else None."""
    if not env.get(FOLDER):
        return None
    try:
        seconds = int(env.get(SECONDS))
    except (TypeError, ValueError):
        return None
    return seconds if seconds > 0 else None


def left(folder):
    """The label of each record in FOLDER, oldest first by the mtime of its `begun`."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    found = []
    for name in names:
        if len(name) != 32:
            continue
        record = os.path.join(folder, name)
        if not os.path.isdir(record):
            continue
        begun = os.path.join(record, "begun")
        try:
            mtime = os.stat(begun).st_mtime_ns
        except FileNotFoundError:
            continue
        except OSError:
            mtime = 0
        label = "(unreadable)"
        try:
            with open(begun, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict) and isinstance(data.get("label"), str):
                label = data["label"]
        except (OSError, ValueError, TypeError):
            pass
        found.append((mtime, name, label))
    found.sort()
    return [label for _mtime, _name, label in found]


def started(folder, key):
    """The `at` string of `begun` of the record `key` in `folder`, or None."""
    try:
        with open(os.path.join(folder, key, "begun"), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    at = data.get("at")
    return at if isinstance(at, str) else None


def stamp(path):
    """`[path, inode, st_ctime_ns]` from lstat, or the nearest folder above a missing path."""
    candidate = path
    while True:
        try:
            info = os.lstat(candidate)
        except FileNotFoundError:
            parent = os.path.dirname(candidate)
            if parent == candidate or parent == "":
                if candidate != "." and not os.path.isabs(candidate):
                    candidate = "."
                    continue
                return [path, None, None]
            candidate = parent
            continue
        except OSError:
            return [path, None, None]
        return [candidate, info.st_ino, info.st_ctime_ns]


def _run_git(arguments, cwd=None):
    """The finished git command, or None when git cannot run."""
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", *arguments], cwd=cwd,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def _text(data):
    return os.fsdecode(data)


def _line(data):
    text = _text(data)
    return text[:-1] if text.endswith("\n") else text


def _folder_pair():
    try:
        info = os.stat(".")
    except OSError:
        return [None, None]
    return [info.st_dev, info.st_ino]


def _born():
    try:
        run = subprocess.run(["stat", "-c", "%w", "."], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return None
    if run.returncode != 0:
        return None
    return run.stdout.strip()


def _output_ids():
    found = set()
    for descriptor in (1, 2):
        try:
            info = os.fstat(descriptor)
        except OSError:
            continue
        found.add((info.st_dev, info.st_ino))
    return found


def _split_nul(data):
    return [os.fsdecode(part) for part in data.split(b"\0") if part]


def snapshot():
    """The object of rule 7: folder, born, top, head, tree and stamps."""
    folder, born = _folder_pair(), _born()
    empty = {"folder": folder, "born": born, "top": None, "head": None,
             "tree": None, "stamps": {}}
    top_run = _run_git(["rev-parse", "--show-toplevel"])
    if top_run is None or top_run.returncode != 0:
        return empty
    top = _line(top_run.stdout)
    head_run = _run_git(["rev-parse", "HEAD"], top)
    if head_run is None or head_run.returncode != 0:
        return empty
    head = _line(head_run.stdout)
    tree_run = _run_git(["diff", "HEAD", "--binary", "--no-ext-diff", "--no-textconv"], top)
    if tree_run is None or tree_run.returncode != 0:
        return empty
    tree = hashlib.sha256(tree_run.stdout).hexdigest()
    diff_names = _run_git(
        ["diff", "HEAD", "--name-only", "--no-renames", "--no-ext-diff", "-z"], top)
    untracked = _run_git(["ls-files", "--others", "--exclude-standard", "-z"], top)
    if (diff_names is None or diff_names.returncode != 0
            or untracked is None or untracked.returncode != 0):
        return empty
    stamps = {}
    output_ids = _output_ids()

    def add(relative, check_output):
        path = os.path.normpath(os.path.join(top, relative))
        if check_output:
            try:
                info = os.stat(path)
                if (info.st_dev, info.st_ino) in output_ids:
                    return
            except OSError:
                pass
        stamps[path] = stamp(path)

    for relative in _split_nul(diff_names.stdout):
        add(relative, False)
    for relative in _split_nul(untracked.stdout):
        add(relative, True)
    return {"folder": folder, "born": born, "top": top, "head": head,
            "tree": tree, "stamps": stamps}


def changed(begun):
    """None when the files are as `begun` holds them, else what changed, by rule 7."""
    if _folder_pair() != begun.get("folder") or _born() != begun.get("born"):
        return "the working directory"
    if begun.get("top") is None:
        return None
    top = begun["top"]
    head_run = _run_git(["rev-parse", "HEAD"], top)
    if head_run is None or head_run.returncode != 0:
        return "the repository"
    if _line(head_run.stdout) != begun.get("head"):
        return "HEAD"
    stamps = begun.get("stamps") or {}
    for path in stamps:
        if stamp(path) != stamps[path]:
            return path
    tree_run = _run_git(["diff", "HEAD", "--binary", "--no-ext-diff", "--no-textconv"], top)
    if tree_run is None or tree_run.returncode != 0:
        return "the repository"
    if hashlib.sha256(tree_run.stdout).hexdigest() != begun.get("tree"):
        names_run = _run_git(
            ["diff", "HEAD", "--name-only", "--no-renames", "--no-ext-diff", "-z"], top)
        if names_run is None or names_run.returncode != 0:
            return "the repository"
        for relative in _split_nul(names_run.stdout):
            path = os.path.normpath(os.path.join(top, relative))
            if path not in stamps:
                return path
        return "a tracked file"
    return None


def _key(command, folder):
    environment = [
        [name, value] for name, value in sorted(os.environ.items())
        if name not in ("_", "SHLVL", "PWD", "OLDPWD") and not name.startswith("OPENCODE")]
    data = [os.environ.get("OPENCODE_SESSION_ID") or None, folder, list(command), environment]
    return hashlib.sha256(json.dumps(data).encode("utf-8")).hexdigest()[:32]


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _seconds_since(at):
    moment = None
    if isinstance(at, (int, float)):
        moment = float(at)
    elif isinstance(at, str):
        try:
            moment = datetime.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
        except ValueError:
            moment = None
    if moment is None:
        return 0
    return max(0, int(time.time() - moment))


def _open_file(path, flags):
    descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
    except OSError:
        pass
    return descriptor


def _write_new(path, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    temp = path + ".new"
    descriptor = _open_file(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        view = memoryview(data)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                break
            view = view[written:]
    finally:
        os.close(descriptor)
    os.replace(temp, path)


def _write_json_new(path, data):
    _write_new(path, json.dumps(data))


def _same_output():
    try:
        first, second = os.fstat(1), os.fstat(2)
    except OSError:
        return False
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _remove_record(record):
    gone = f"{record}.{os.getpid()}.{time.monotonic_ns()}.old"
    try:
        os.rename(record, gone)
    except FileNotFoundError:
        return
    shutil.rmtree(gone, ignore_errors=True)


def _say(line):
    try:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except (BrokenPipeError, OSError):
        pass


def _message(name, what, label):
    _say(f"{name}: NOT FINISHED (exit {AGAIN}): {what}: {label}. "
         "Run exactly the same command again now, with no other call and no text before it.")


def _dropped(name, what, label):
    _say(f"{name}: NOT FINISHED (exit {AGAIN}): {what} changed while it ran, so its result is "
         f"dropped: {label}. If the command writes that path, have it write outside the "
         "repository or have git ignore the path. If this shell call changes the path and puts "
         "it back, change it in a call of its own before this one, and put it back only after "
         "the result. If this shell call makes its folder again, do that in a call of its own "
         "before this one. Otherwise run exactly the same command again now, with no other call "
         "and no text before it.")


def _emit(descriptor, data):
    view = memoryview(data)
    while view:
        try:
            written = os.write(descriptor, view)
        except BrokenPipeError:
            return
        except OSError as error:
            if error.errno in (errno.EPIPE, errno.EBADF):
                return
            raise
        if written <= 0:
            return
        view = view[written:]


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return b""


def _deliver(record, out_path, err_path, exit_path):
    out_data = _read_bytes(out_path)
    err_data = _read_bytes(err_path) if os.path.exists(err_path) else None
    try:
        code = int(_read_bytes(exit_path).decode("utf-8").strip())
    except (OSError, ValueError):
        code = 1
    if code < 0:
        code = 128 + (-code)
    _emit(1, out_data)
    if err_data is not None:
        _emit(2, err_data)
    _remove_record(record)
    return code


def _probe_lock(record, exit_path):
    """(True, exit_exists) when lock is free, else (False, False)."""
    lock_path = os.path.join(record, "lock")
    try:
        descriptor = os.open(lock_path, os.O_RDWR)
    except FileNotFoundError:
        return True, os.path.exists(exit_path)
    except OSError:
        return False, False
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False, False
        return True, os.path.exists(exit_path)
    finally:
        os.close(descriptor)


def _inherited():
    """The descriptors above 2 that a command started with `exec` would inherit."""
    found = []
    try:
        names = os.listdir("/proc/self/fd")
    except OSError:
        return found
    for descriptor in sorted(int(name) for name in names):
        # The descriptor that the listing itself used is closed by now.
        with contextlib.suppress(OSError):
            if descriptor > 2 and os.get_inheritable(descriptor):
                found.append(descriptor)
    return found


def _supervisor(command, name, record, lock_descriptor, caller_descriptor,
                out_descriptor, err_descriptor, inherited):
    status = 127
    try:
        os.setsid()
        os.close(caller_descriptor)
        os.dup2(out_descriptor, 1)
        os.dup2(err_descriptor, 2)
        for descriptor in {out_descriptor, err_descriptor}:
            if descriptor > 2:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
        _write_new(os.path.join(record, "pid"), str(os.getpid()))
        try:
            process = subprocess.Popen(
                command, env=bare(os.environ), stdin=None, stdout=None, stderr=None,
                pass_fds=(lock_descriptor, *inherited))
        except OSError as error:
            try:
                os.write(2, f"{name}: {command[0]}: {error.strerror or error}\n".encode())
            except OSError:
                pass
            status = 127
        else:
            status = process.wait()
    except BaseException:
        status = 1 if status == 127 else status
    finally:
        try:
            _write_new(os.path.join(record, "exit"), str(status))
        except BaseException:
            pass
        os._exit(0)


def _acquire_caller(record, name, label, start):
    limit = call_seconds(os.environ) or 0
    while True:
        os.makedirs(record, mode=0o700, exist_ok=True)
        caller_path = os.path.join(record, "caller")
        try:
            descriptor = _open_file(caller_path, os.O_RDWR | os.O_CREAT)
        except FileNotFoundError:
            continue
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                now = time.monotonic()
                if now - start >= limit:
                    os.close(descriptor)
                    _message(name, "another call waits for it", label)
                    return None
                time.sleep(min(POLL_SECONDS, max(0.0, limit - (now - start))))
        try:
            held = os.fstat(descriptor)
            present = os.stat(caller_path)
        except OSError:
            os.close(descriptor)
            continue
        if (held.st_dev, held.st_ino) != (present.st_dev, present.st_ino):
            os.close(descriptor)
            continue
        return descriptor


def _finish(record, out_path, err_path, exit_path, started, begun, name, label, keyed=False):
    if not started and not keyed:
        change = changed(begun)
        if change is not None:
            _remove_record(record)
            _dropped(name, change, label)
            return AGAIN
    return _deliver(record, out_path, err_path, exit_path)


def _refused(name, record, error):
    _say(f"{name}: cannot make or open the record {record}: {error.strerror or error}; "
         "nothing started")
    return 2


def _begin(command, name, record, label, caller, inherited, keyed=False):
    """Start the run of a new record, and return what `begun` holds."""
    descriptors = []
    try:
        lock = _open_file(os.path.join(record, "lock"), os.O_RDWR | os.O_CREAT)
        descriptors.append(lock)
        fcntl.flock(lock, fcntl.LOCK_EX)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        out = err = _open_file(os.path.join(record, "out"), flags)
        descriptors.append(out)
        if not _same_output():
            err = _open_file(os.path.join(record, "err"), flags)
            descriptors.append(err)
        begun = {"label": label, "at": _utc_now()}
        if not keyed:
            begun.update(snapshot())
        _write_json_new(os.path.join(record, "begun"), begun)
        for stream in (sys.stdout, sys.stderr):
            with contextlib.suppress(OSError):
                stream.flush()
        if os.fork() == 0:
            _supervisor(command, name, record, lock, caller, out, err, inherited)
        return begun
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def run(command, name, label, key=None):
    """Run `command` under the contract, and return its exit status."""
    inherited = _inherited()
    command = list(command)
    start = time.monotonic()
    limit = call_seconds(os.environ) or 0
    folder = os.environ.get(FOLDER) or ""
    keyed = key is not None
    try:
        here = os.getcwd()
    except OSError as error:
        _say(f"{name}: cannot read the working directory: {error.strerror or error}; "
             "nothing started")
        return 2
    record = os.path.join(folder, key if keyed else _key(command, here))
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        caller = _acquire_caller(record, name, label, start)
    except OSError as error:
        return _refused(name, record, error)
    if caller is None:
        return AGAIN
    begun_path = os.path.join(record, "begun")
    out_path = os.path.join(record, "out")
    err_path = os.path.join(record, "err")
    exit_path = os.path.join(record, "exit")
    started = False
    begun = None
    try:
        if not os.path.exists(begun_path):
            try:
                begun = _begin(command, name, record, label, caller, inherited, keyed=keyed)
            except OSError as error:
                with contextlib.suppress(OSError):
                    _remove_record(record)
                return _refused(name, record, error)
            started = True
        else:
            with open(begun_path, encoding="utf-8") as handle:
                begun = json.load(handle)
        while True:
            if os.path.exists(exit_path):
                return _finish(record, out_path, err_path, exit_path, started, begun,
                               name, label, keyed=keyed)
            free, exit_now = _probe_lock(record, exit_path)
            if free:
                if not exit_now:
                    _remove_record(record)
                    _message(name, "its run ended without a result", label)
                    return AGAIN
                return _finish(record, out_path, err_path, exit_path, started, begun,
                               name, label, keyed=keyed)
            now = time.monotonic()
            if now - start >= limit:
                what = f"still running after {_seconds_since(begun.get('at'))} s"
                if not started and not keyed:
                    change = changed(begun)
                    if change is not None:
                        what += (f"; {change} changed since it began, so its result may be "
                                 f"dropped. If you made that change, first end the run with: "
                                 f'kill -- "-$(cat {record}/pid)"')
                _message(name, what, label)
                return AGAIN
            time.sleep(min(POLL_SECONDS, max(0.0, limit - (now - start))))
    finally:
        try:
            os.close(caller)
        except OSError:
            pass


SELFTEST_RUNNER = (
    "import json, sys\n"
    "sys.path.insert(0, sys.argv[-1])\n"
    "import short_wait\n"
    "if len(sys.argv) > 5:\n"
    "    sys.exit(short_wait.run(json.loads(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]))\n"
    "sys.exit(short_wait.run(json.loads(sys.argv[1]), sys.argv[2], sys.argv[3]))\n"
)

WAIT_STATUS = (
    "import os, sys, time\n"
    "with open(sys.argv[1], 'a') as handle:\n"
    "    handle.write('run\\n')\n"
    "end = time.monotonic() + 60\n"
    "while not os.path.exists(sys.argv[2]) and time.monotonic() < end:\n"
    "    time.sleep(0.05)\n"
    "print('RESULT')\n"
    "print('ERRTEXT', file=sys.stderr)\n"
    "sys.exit(5)\n"
)

WAIT_DONE = (
    "import os, sys, time\n"
    "with open(sys.argv[1], 'a') as handle:\n"
    "    handle.write('run\\n')\n"
    "end = time.monotonic() + 60\n"
    "while not os.path.exists(sys.argv[2]) and time.monotonic() < end:\n"
    "    time.sleep(0.05)\n"
    "print('RESULT')\n"
)

HOLD_PID = (
    "import os, sys, time\n"
    "with open(sys.argv[1], 'a') as handle:\n"
    "    handle.write('run\\n')\n"
    "with open(sys.argv[2], 'w') as handle:\n"
    "    handle.write(str(os.getpid()))\n"
    "end = time.monotonic() + 60\n"
    "while not os.path.exists(sys.argv[3]) and time.monotonic() < end:\n"
    "    time.sleep(0.05)\n"
    "print('RESULT')\n"
)

WAIT_READ = (
    "import os, sys, time\n"
    "end = time.monotonic() + 60\n"
    "while not os.path.exists(sys.argv[1]) and time.monotonic() < end:\n"
    "    time.sleep(0.05)\n"
    "try:\n"
    "    with open(sys.argv[2]) as handle:\n"
    "        print('CONTENT', handle.read().strip())\n"
    "except OSError as error:\n"
    "    print('TEST-FAILED', error)\n"
    "    sys.exit(1)\n"
)

WAIT_WRITE = (
    "import os, sys, time\n"
    "end = time.monotonic() + 60\n"
    "while not os.path.exists(sys.argv[1]) and time.monotonic() < end:\n"
    "    time.sleep(0.05)\n"
    "with open(sys.argv[2], 'w') as handle:\n"
    "    handle.write('new file\\n')\n"
    "print('RESULT')\n"
)

WAIT_CLEAN_RESTORE = (
    "import os, sys, time\n"
    "end = time.monotonic() + 60\n"
    "while not os.path.exists(sys.argv[1]) and time.monotonic() < end:\n"
    "    time.sleep(0.05)\n"
    "with open(sys.argv[2]) as handle:\n"
    "    original = handle.read()\n"
    "with open(sys.argv[2], 'w') as handle:\n"
    "    handle.write('broken\\n')\n"
    "with open(sys.argv[2], 'w') as handle:\n"
    "    handle.write(original)\n"
    "print('RESULT')\n"
)


class Call:
    def __init__(self, scene, command, name="short_wait", label=None, seconds=1,
                 folder=None, cwd=None, extra=None, session=None, stdout=subprocess.PIPE,
                 stderr=subprocess.PIPE, key=None, **options):
        command = list(command)
        env = dict(scene.base)
        env[SECONDS] = str(seconds)
        env[FOLDER] = folder if folder is not None else scene.folder
        if session is None:
            env.pop("OPENCODE_SESSION_ID", None)
        else:
            env["OPENCODE_SESSION_ID"] = session
        if extra:
            env.update(extra)
        if label is None:
            text = " ".join(" ".join(str(part).split()) for part in command)
            label = text if len(text) <= 100 else text[:100] + "..."
        self.label = label
        runner = [json.dumps(command), name, label]
        if key is not None:
            runner.append(key)
        runner.append(scene.module_dir)
        self.process = subprocess.Popen(
            [sys.executable, "-c", SELFTEST_RUNNER, *runner],
            cwd=cwd or scene.root, env=env, stdin=subprocess.DEVNULL,
            stdout=stdout, stderr=stderr, start_new_session=True, **options)
        scene.processes.append(self.process)

    def wait(self, timeout=30):
        try:
            out, err = self.process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                self.process.communicate(timeout=5)
            except Exception:
                pass
            raise AssertionError(f"call did not end within {timeout} s: {self.label}") from None
        return self.process.returncode, out, err


class Scene:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="short_wait_selftest_")
        self.folder = os.path.join(self.root, "calls")
        self.module_dir = os.path.dirname(os.path.abspath(__file__))
        self.base = {name: value for name, value in os.environ.items()
                     if not name.startswith("OPENCODE")}
        self.processes = []

    def __enter__(self):
        return self

    def __exit__(self, _kind, _value, _traceback):
        self.close()
        return False

    def call(self, command, **options):
        return Call(self, command, **options)

    def close(self):
        for process in self.processes:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                process.wait(timeout=5)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        if os.path.isdir(self.root):
            for directory, _subdirs, files in os.walk(self.root):
                if "pid" in files:
                    try:
                        with open(os.path.join(directory, "pid"), encoding="utf-8") as handle:
                            pid = int(handle.read().strip())
                    except (OSError, ValueError):
                        continue
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except OSError:
                        pass
        shutil.rmtree(self.root, ignore_errors=True)


def _write(path, text):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _git(cwd, *arguments):
    return subprocess.run(
        ["git", *arguments], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, check=True)


def _repo(scene, name="repo", files=None):
    path = os.path.join(scene.root, name)
    os.makedirs(path, exist_ok=True)
    _git(path, "init", "-q")
    _git(path, "config", "user.email", "selftest@example.com")
    _git(path, "config", "user.name", "selftest")
    _git(path, "config", "commit.gpgsign", "false")
    for relative, content in (files or {"tracked.txt": "good\n"}).items():
        _write(os.path.join(path, relative), content)
    _git(path, "add", "-A")
    _git(path, "commit", "-qm", "initial")
    return path


def _records(folder):
    if not os.path.isdir(folder):
        return []
    found = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if len(name) == 32 and os.path.isdir(path):
            found.append(path)
    return found


def _wait_until(condition, message, timeout=30):
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise AssertionError(message)
        time.sleep(0.05)


def _wait_exit(folder, message="the run did not write exit within 30 s"):
    def have():
        return any(os.path.exists(os.path.join(record, "exit"))
                   for record in _records(folder))

    _wait_until(have, message)
    for record in _records(folder):
        if os.path.exists(os.path.join(record, "exit")):
            return record
    raise AssertionError(message)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as handle:
            parts = handle.read().split()
        if len(parts) > 2 and parts[2] == "Z":
            return False
    except OSError:
        pass
    return True


def _record_pid(record):
    _wait_until(lambda: os.path.exists(os.path.join(record, "pid")),
                "the record did not write pid within 30 s")
    with open(os.path.join(record, "pid"), encoding="utf-8") as handle:
        return int(handle.read().strip())


def _require(condition, message):
    if not condition:
        raise AssertionError(message)


def _waiting_call(scene, command, release, cwd, seconds=1, **options):
    status, out, err = scene.call(command, seconds=seconds, cwd=cwd, **options).wait()
    _require(status == 76, f"expected 76, got {status}: {err!r}")
    _require(b"still running" in err, f"not a still-running message: {err!r}")
    _require(out == b"", f"a short call printed to stdout: {out!r}")
    _write(release, "")
    record = _wait_exit(scene.folder)
    return record


def case_01_quick(scene):
    command = [sys.executable, "-c",
               "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"]
    status, out, err = scene.call(command, cwd=scene.root).wait()
    _require(status == 3, f"status was {status}, not 3")
    _require(out == b"out\n", f"stdout was {out!r}")
    _require(err == b"err\n", f"stderr was {err!r}")
    _require(not _records(scene.folder), "a record was left behind")


def case_02_limit_pipe(scene):
    release = os.path.join(scene.root, "release")
    counter = os.path.join(scene.root, "counter")
    command = [sys.executable, "-c", WAIT_STATUS, counter, release]
    status, out, err = scene.call(command, cwd=scene.root, seconds=1).wait(timeout=30)
    _require(status == 76, f"expected 76, got {status}: {err!r}")
    _require(out == b"", f"stdout was {out!r}")
    _require(err.startswith(b"short_wait: NOT FINISHED (exit 76): still running"),
             f"message was {err!r}")
    _write(release, "")
    _wait_exit(scene.folder)


def case_03_outlives_calls(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_STATUS, counter, release]
    status1, _out1, err1 = scene.call(command, cwd=scene.root).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    status2, _out2, err2 = scene.call(command, cwd=scene.root).wait()
    _require(status2 == 76 and b"still running" in err2,
             f"second call: {status2} {err2!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    status3, out3, err3 = scene.call(command, cwd=scene.root).wait()
    _require(status3 == 5, f"third call status {status3}: {err3!r}")
    _require(out3 == b"RESULT\n", f"third call stdout {out3!r}")
    _require(err3 == b"ERRTEXT\n", f"third call stderr {err3!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")
    _require(not _records(scene.folder), "a record was left behind")


def case_04_finished(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_STATUS, counter, release]
    status1, _out1, err1 = scene.call(command, cwd=scene.root).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    status2, out2, err2 = scene.call(command, cwd=scene.root).wait()
    _require(status2 == 5, f"second call status {status2}: {err2!r}")
    _require(out2 == b"RESULT\n" and err2 == b"ERRTEXT\n",
             f"second call output {out2!r} {err2!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")


def case_05_commit_head(scene):
    repo = _repo(scene)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, repo)
    _write(os.path.join(repo, "tracked.txt"), "changed\n")
    _git(repo, "add", "tracked.txt")
    _git(repo, "commit", "-qm", "change")
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 76 and out == b"", f"expected a drop, got {status} {out!r} {err!r}")
    _require(b"HEAD changed while it ran, so its result is dropped" in err,
             f"message did not name HEAD: {err!r}")
    _require(not _records(scene.folder), "the dropped record was left")
    status2, out2, _err2 = scene.call(command, cwd=repo).wait()
    _require(status2 == 0 and out2 == b"RESULT\n", f"next call: {status2} {out2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")


def case_05_edit_tracked(scene):
    repo = _repo(scene)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, repo)
    _write(os.path.join(repo, "tracked.txt"), "changed\n")
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 76 and out == b"", f"expected a drop, got {status} {out!r} {err!r}")
    _require(b"tracked.txt changed while it ran, so its result is dropped" in err,
             f"message did not name the file: {err!r}")
    status2, out2, _err2 = scene.call(command, cwd=repo).wait()
    _require(status2 == 0 and out2 == b"RESULT\n", f"next call: {status2} {out2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")


def case_05_edit_untracked_above(scene):
    repo = _repo(scene)
    sub = os.path.join(repo, "sub")
    os.mkdir(sub)
    extra = os.path.join(repo, "extra.txt")
    _write(extra, "one\n")
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, sub)
    _write(extra, "two\n")
    status, out, err = scene.call(command, cwd=sub).wait()
    _require(status == 76 and out == b"", f"expected a drop, got {status} {out!r} {err!r}")
    _require(b"extra.txt changed while it ran, so its result is dropped" in err,
             f"message did not name the file: {err!r}")
    status2, out2, _err2 = scene.call(command, cwd=sub).wait()
    _require(status2 == 0 and out2 == b"RESULT\n", f"next call: {status2} {out2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")


def case_05_remove_untracked(scene):
    repo = _repo(scene)
    extra = os.path.join(repo, "gone.txt")
    _write(extra, "one\n")
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, repo)
    os.unlink(extra)
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 76 and out == b"", f"expected a drop, got {status} {out!r} {err!r}")
    _require(b"gone.txt changed while it ran, so its result is dropped" in err,
             f"message did not name the file: {err!r}")
    status2, out2, _err2 = scene.call(command, cwd=repo).wait()
    _require(status2 == 0 and out2 == b"RESULT\n", f"next call: {status2} {out2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")


def case_05_name_with_quotes(scene):
    repo = _repo(scene, files={"a/\u00e9.txt": "good\n", "z.txt": "good\n"})
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _write(os.path.join(repo, "a/\u00e9.txt"), "changed\n")
    _waiting_call(scene, command, release, repo)
    _write(os.path.join(repo, "z.txt"), "changed\n")
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 76 and out == b"", f"expected a drop, got {status} {out!r} {err!r}")
    _require(b"/z.txt changed while it ran, so its result is dropped" in err,
             f"message did not name z.txt: {err!r}")


def case_05_break_restore_edit(scene):
    repo = _repo(scene)
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_READ, release, "tracked.txt"]

    def step():
        _write(os.path.join(repo, "tracked.txt"), "broken\n")
        outcome = scene.call(command, cwd=repo).wait()
        _write(os.path.join(repo, "tracked.txt"), "good\n")
        return outcome

    status1, _out1, err1 = step()
    _require(status1 == 76 and b"still running" in err1, f"first call: {status1} {err1!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    status2, out2, err2 = step()
    _require(status2 == 76 and out2 == b"", f"expected a drop, got {status2} {out2!r} {err2!r}")
    _require(b"tracked.txt changed while it ran, so its result is dropped" in err2,
             f"message did not name the file: {err2!r}")


def case_05_break_restore_delete(scene):
    repo = _repo(scene)
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_READ, release, "tracked.txt"]

    def step():
        os.unlink(os.path.join(repo, "tracked.txt"))
        outcome = scene.call(command, cwd=repo).wait()
        _write(os.path.join(repo, "tracked.txt"), "good\n")
        return outcome

    status1, _out1, err1 = step()
    _require(status1 == 76 and b"still running" in err1, f"first call: {status1} {err1!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    status2, out2, err2 = step()
    _require(status2 == 76 and out2 == b"", f"expected a drop, got {status2} {out2!r} {err2!r}")
    _require(b"tracked.txt changed while it ran, so its result is dropped" in err2,
             f"message did not name the file: {err2!r}")


def case_05_break_restore_untracked(scene):
    repo = _repo(scene)
    untracked = os.path.join(repo, "extra.txt")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_READ, release, "extra.txt"]

    def step():
        _write(untracked, "made\n")
        outcome = scene.call(command, cwd=repo).wait()
        os.unlink(untracked)
        return outcome

    status1, _out1, err1 = step()
    _require(status1 == 76 and b"still running" in err1, f"first call: {status1} {err1!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    status2, out2, err2 = step()
    _require(status2 == 76 and out2 == b"", f"expected a drop, got {status2} {out2!r} {err2!r}")
    _require(b"extra.txt changed while it ran, so its result is dropped" in err2,
             f"message did not name the file: {err2!r}")


def case_05_folder_anew(scene):
    for method in ("clone", "copy"):
        source = _repo(scene, name=f"source-{method}", files={"data.txt": "good\n"})
        work = os.path.join(scene.root, f"work-{method}")
        folder = os.path.join(scene.root, f"calls-{method}")
        release = os.path.join(scene.root, f"release-{method}")
        command = [sys.executable, "-c", WAIT_READ, release, "data.txt"]

        def remake():
            if os.path.exists(work):
                shutil.rmtree(work)
            if method == "clone":
                subprocess.run(["git", "clone", "-q", source, work], check=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            else:
                shutil.copytree(source, work)

        remake()
        status1, _out1, err1 = scene.call(
            command, cwd=work, folder=folder, seconds=1).wait()
        _require(status1 == 76 and b"still running" in err1,
                 f"{method}: first call: {status1} {err1!r}")
        remake()
        status2, _out2, err2 = scene.call(
            command, cwd=work, folder=folder, seconds=1).wait()
        _require(status2 == 76 and b"still running" in err2,
                 f"{method}: second call: {status2} {err2!r}")
        _write(release, "")
        _wait_exit(folder)
        remake()
        status3, out3, err3 = scene.call(
            command, cwd=work, folder=folder, seconds=1).wait()
        _require(status3 == 76 and out3 == b"",
                 f"{method}: third call: {status3} {out3!r} {err3!r}")
        _require(b"the working directory changed while it ran, so its result is dropped" in err3,
                 f"{method}: message did not name the working directory: {err3!r}")


def case_05_born_changed(scene):
    repo = _repo(scene)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    record = _waiting_call(scene, command, release, repo)
    begun_path = os.path.join(record, "begun")
    with open(begun_path, encoding="utf-8") as handle:
        begun = json.load(handle)
    begun["born"] = f"{begun['born']}-other"
    _write(begun_path, json.dumps(begun))
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 76 and out == b"", f"expected a drop, got {status} {out!r} {err!r}")
    _require(b"the working directory changed while it ran, so its result is dropped" in err,
             f"message did not name the working directory: {err!r}")


def case_05_deliver_changed_before(scene):
    repo = _repo(scene)
    _write(os.path.join(repo, "tracked.txt"), "dirty\n")
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, repo)
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 0 and out == b"RESULT\n",
             f"expected delivery, got {status} {out!r} {err!r}")


def case_05_deliver_new_file(scene):
    repo = _repo(scene)
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_WRITE, release, "written.txt"]
    _waiting_call(scene, command, release, repo)
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 0 and out == b"RESULT\n",
             f"expected delivery, got {status} {out!r} {err!r}")
    _require(os.path.exists(os.path.join(repo, "written.txt")), "the new file was not written")


def case_05_deliver_clean_restored(scene):
    repo = _repo(scene, files={"tracked.txt": "clean\n", "other.txt": "other\n"})
    _write(os.path.join(repo, "other.txt"), "changed before\n")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_CLEAN_RESTORE, release, "tracked.txt"]
    _waiting_call(scene, command, release, repo)
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 0 and out == b"RESULT\n",
             f"expected delivery, got {status} {out!r} {err!r}")


def case_05_deliver_git_add(scene):
    repo = _repo(scene)
    _write(os.path.join(repo, "tracked.txt"), "dirty\n")
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, repo)
    _git(repo, "add", "tracked.txt")
    status, out, err = scene.call(command, cwd=repo).wait()
    _require(status == 0 and out == b"RESULT\n",
             f"expected delivery, got {status} {out!r} {err!r}")


def _log_case(scene, mode):
    repo = _repo(scene)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    log = os.path.join(repo, "gate.log")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]

    def opened():
        return open(log, "ab" if mode == "append" else "wb")

    with opened() as handle:
        status1, _out1, _err1 = scene.call(
            command, cwd=repo, stdout=handle, stderr=handle).wait()
    _require(status1 == 76, f"{mode}: first call status {status1}")
    _write(release, "")
    _wait_exit(scene.folder)
    with opened() as handle:
        status2, _out2, _err2 = scene.call(
            command, cwd=repo, stdout=handle, stderr=handle).wait()
    _require(status2 == 0, f"{mode}: second call status {status2}")
    with open(log, "rb") as handle:
        content = handle.read()
    _require(b"RESULT\n" in content, f"{mode}: log did not hold the result: {content!r}")


def case_05_deliver_log_append(scene):
    _log_case(scene, "append")


def case_05_deliver_log_truncate(scene):
    _log_case(scene, "truncate")


def case_05_deliver_outside_repo(scene):
    plain = os.path.join(scene.root, "plain")
    os.makedirs(plain)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    _waiting_call(scene, command, release, plain)
    status, out, err = scene.call(command, cwd=plain).wait()
    _require(status == 0 and out == b"RESULT\n",
             f"expected delivery, got {status} {out!r} {err!r}")


def case_06_group_killed(scene):
    counter = os.path.join(scene.root, "counter")
    cmdpid = os.path.join(scene.root, "cmdpid")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", HOLD_PID, counter, cmdpid, release]
    call = scene.call(command, cwd=scene.root, seconds=60)
    _wait_until(lambda: bool(_records(scene.folder))
                and os.path.exists(os.path.join(_records(scene.folder)[0], "pid"))
                and os.path.exists(cmdpid),
                "the starting call did not start the command within 30 s")
    record = _records(scene.folder)[0]
    pid = _record_pid(record)
    with open(cmdpid, encoding="utf-8") as handle:
        command_pid = int(handle.read().strip())
    os.killpg(pid, signal.SIGKILL)
    status, out, err = call.wait(timeout=30)
    _require(status == 76 and out == b"", f"expected 76, got {status} {out!r} {err!r}")
    _require(b"its run ended without a result" in err, f"wrong message: {err!r}")
    _wait_until(lambda: not _alive(command_pid),
                "the command is still alive after its group was killed", timeout=30)
    _require(not _records(scene.folder), "the gone record was left")
    _write(release, "")
    status2, out2, err2 = scene.call(command, cwd=scene.root, seconds=1).wait()
    _require(status2 == 0 and out2 == b"RESULT\n",
             f"next call: {status2} {out2!r} {err2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")


def case_06_supervisor_killed(scene):
    counter = os.path.join(scene.root, "counter")
    cmdpid = os.path.join(scene.root, "cmdpid")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", HOLD_PID, counter, cmdpid, release]
    status1, _out1, err1 = scene.call(command, cwd=scene.root, seconds=1).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    record = _records(scene.folder)[0]
    pid = _record_pid(record)
    _wait_until(lambda: os.path.exists(cmdpid), "the command did not write its pid within 30 s")
    with open(cmdpid, encoding="utf-8") as handle:
        command_pid = int(handle.read().strip())
    os.kill(pid, signal.SIGKILL)
    _require(_alive(command_pid), "the command did not outlive the supervisor")
    status2, _out2, err2 = scene.call(command, cwd=scene.root, seconds=1).wait()
    _require(status2 == 76 and b"still running" in err2,
             f"second call: {status2} {err2!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")


def case_06_kill_line_sigterm(scene):
    repo = _repo(scene)
    counter = os.path.join(scene.root, "counter")
    cmdpid = os.path.join(scene.root, "cmdpid")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", HOLD_PID, counter, cmdpid, release]
    status1, _out1, err1 = scene.call(command, cwd=repo, seconds=1).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    record = _records(scene.folder)[0]
    pid = _record_pid(record)
    _wait_until(lambda: os.path.exists(cmdpid), "the command did not write its pid within 30 s")
    with open(cmdpid, encoding="utf-8") as handle:
        command_pid = int(handle.read().strip())
    _write(os.path.join(repo, "tracked.txt"), "changed\n")
    status2, _out2, err2 = scene.call(command, cwd=repo, seconds=1).wait()
    _require(status2 == 76, f"second call: {status2} {err2!r}")
    text = err2.decode("utf-8", "replace")
    _require("still running" in text, f"wrong message: {err2!r}")
    _require("tracked.txt changed since it began, so its result may be dropped." in text,
             f"message did not name the changed file: {err2!r}")
    _require(f'kill -- "-$(cat {record}/pid)"' in text,
             f"message did not name the kill line: {err2!r}")
    os.killpg(pid, signal.SIGTERM)
    _wait_until(lambda: not _alive(command_pid),
                "the command did not end on SIGTERM", timeout=30)


def case_07_first_long_second_short(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_STATUS, counter, release]
    first = scene.call(command, cwd=scene.root, seconds=60)
    _wait_until(lambda: bool(_records(scene.folder))
                and os.path.exists(os.path.join(_records(scene.folder)[0], "pid")),
                "the first call did not start its run within 30 s")
    status2, _out2, err2 = scene.call(command, cwd=scene.root, seconds=1).wait()
    _require(status2 == 76 and b"another call waits for it" in err2,
             f"second call: {status2} {err2!r}")
    _write(release, "")
    status1, out1, _err1 = first.wait(timeout=30)
    _require(status1 == 5 and out1 == b"RESULT\n", f"first call: {status1} {out1!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")


def case_07_first_short_second_long(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_STATUS, counter, release]
    first = scene.call(command, cwd=scene.root, seconds=5)
    _wait_until(lambda: bool(_records(scene.folder))
                and os.path.exists(os.path.join(_records(scene.folder)[0], "pid")),
                "the first call did not start its run within 30 s")
    second = scene.call(command, cwd=scene.root, seconds=60)
    status1, _out1, err1 = first.wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    _write(release, "")
    status2, out2, err2 = second.wait(timeout=30)
    _require(status2 == 5 and out2 == b"RESULT\n",
             f"second call: {status2} {out2!r} {err2!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")


def case_08_env_var(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    status1, _out1, err1 = scene.call(
        command, cwd=scene.root, seconds=1, extra={"EXTRA_TEST": "one"}).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    status2, _out2, err2 = scene.call(
        command, cwd=scene.root, seconds=1, extra={"EXTRA_TEST": "two"}).wait()
    _require(status2 == 76 and b"still running" in err2,
             f"second call: {status2} {err2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")
    _require(len(_records(scene.folder)) == 2,
             f"found {len(_records(scene.folder))} records, not two")


def case_08_working_dir(scene):
    first_dir = os.path.join(scene.root, "first")
    second_dir = os.path.join(scene.root, "second")
    os.makedirs(first_dir)
    os.makedirs(second_dir)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    status1, _out1, err1 = scene.call(command, cwd=first_dir, seconds=1).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    status2, _out2, err2 = scene.call(command, cwd=second_dir, seconds=1).wait()
    _require(status2 == 76 and b"still running" in err2,
             f"second call: {status2} {err2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")
    _require(len(_records(scene.folder)) == 2,
             f"found {len(_records(scene.folder))} records, not two")


def case_08_session(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    status1, _out1, err1 = scene.call(
        command, cwd=scene.root, seconds=1, session="one").wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    status2, _out2, err2 = scene.call(
        command, cwd=scene.root, seconds=1, session="two").wait()
    _require(status2 == 76 and b"still running" in err2,
             f"second call: {status2} {err2!r}")
    _require(_read(counter) == "run\nrun\n", f"counter was {_read(counter)!r}")
    _require(len(_records(scene.folder)) == 2,
             f"found {len(_records(scene.folder))} records, not two")


def case_08_ignored_env(scene):
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    status1, _out1, err1 = scene.call(
        command, cwd=scene.root, seconds=1, session="same",
        extra={"SHLVL": "1", "OPENCODE_X": "a"}).wait()
    _require(status1 == 76 and b"still running" in err1,
             f"first call: {status1} {err1!r}")
    status2, _out2, err2 = scene.call(
        command, cwd=scene.root, seconds=1, session="same",
        extra={"SHLVL": "2", "OPENCODE_X": "b"}).wait()
    _require(status2 == 76 and b"still running" in err2,
             f"second call: {status2} {err2!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")
    _require(len(_records(scene.folder)) == 1,
             f"found {len(_records(scene.folder))} records, not one")


def case_09_statuses(scene):
    killed = [sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"]
    status, _out, _err = scene.call(killed, cwd=scene.root).wait()
    _require(status == 137, f"a killed command gave {status}, not 137")
    missing = os.path.join(scene.root, "no-such-command")
    status, _out, err = scene.call([missing], cwd=scene.root).wait()
    _require(status == 127, f"a missing command gave {status}, not 127")
    _require(err != b"", "a missing command wrote no line in err")


def case_10_variables(scene):
    original = {"A": "1", SECONDS: "5", FOLDER: "/x"}
    stripped = bare(original)
    _require(stripped == {"A": "1"}, f"bare left {stripped!r}")
    _require(SECONDS in original and FOLDER in original, "bare changed its argument")
    _require(call_seconds({SECONDS: "110", FOLDER: "/x"}) == 110,
             "call_seconds did not read 110")
    for env in ({}, {SECONDS: "110"}, {SECONDS: "110", FOLDER: ""}, {FOLDER: "/x"},
                {SECONDS: "", FOLDER: "/x"}, {SECONDS: "0", FOLDER: "/x"},
                {SECONDS: "-1", FOLDER: "/x"}, {SECONDS: "x", FOLDER: "/x"}):
        _require(call_seconds(env) is None, f"call_seconds({env!r}) was not None")
    command = [sys.executable, "-c",
               "import os, sys; sys.exit(1 if 'OPENCODE_JUNIOR_CALL_SECONDS' in os.environ "
               "or 'OPENCODE_JUNIOR_CALLS' in os.environ else 0)"]
    status, _out, err = scene.call(command, cwd=scene.root).wait()
    _require(status == 0, f"the command saw a short-call variable: {status} {err!r}")


def case_11_folder_refused(scene):
    if os.geteuid() == 0:
        return
    counter = os.path.join(scene.root, "counter")
    closed = os.path.join(scene.root, "closed")
    os.mkdir(closed, 0o500)
    below_file = os.path.join(scene.root, "file")
    _write(below_file, "")
    command = [sys.executable, "-c", "import sys; open(sys.argv[1], 'w').close()", counter]
    for folder in (closed, os.path.join(below_file, "calls")):
        status, out, err = scene.call(command, cwd=scene.root, folder=folder).wait()
        _require(status == 2 and out == b"", f"{folder}: {status} {out!r} {err!r}")
        _require(err.startswith(b"short_wait: cannot make or open the record ")
                 and err.endswith(b"; nothing started\n") and err.count(b"\n") == 1,
                 f"{folder}: message was {err!r}")
    _require(not os.path.exists(counter), "the command was started")


def case_11_begun_refused(scene):
    counter = os.path.join(scene.root, "counter")
    os.mkdir(counter)
    command = [sys.executable, "-c", "import os, sys; os.rmdir(sys.argv[1])", counter]
    # With this limit a file can be made and not written, as on a full disk.
    status, out, err = scene.call(
        command, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))).wait()
    _require(status == 2 and out == b"", f"{status} {out!r} {err!r}")
    _require(err.startswith(b"short_wait: cannot make or open the record ")
             and err.endswith(b"; nothing started\n") and err.count(b"\n") == 1,
             f"message was {err!r}")
    _require(os.path.isdir(counter), "the command was started")
    _require(not _records(scene.folder), "a record was left behind")


def case_11_working_directory_gone(scene):
    gone = os.path.join(scene.root, "gone")
    os.mkdir(gone)
    status, out, err = scene.call(
        ["true"], cwd=gone, preexec_fn=lambda: os.rmdir(gone)).wait()
    _require(status == 2 and out == b"", f"{status} {out!r} {err!r}")
    _require(err.startswith(b"short_wait: cannot read the working directory: ")
             and err.endswith(b"; nothing started\n") and err.count(b"\n") == 1,
             f"message was {err!r}")


def case_12_descriptors(scene):
    reader, writer = os.pipe()
    try:
        os.write(writer, b"passed on\n")
        os.close(writer)
        status, out, err = scene.call(
            ["cat", f"/dev/fd/{reader}"], seconds=30, pass_fds=(reader,)).wait()
    finally:
        os.close(reader)
    _require(status == 0 and out == b"passed on\n", f"{status} {out!r} {err!r}")


def case_13_left(scene):
    absent = os.path.join(scene.root, "absent")
    _require(left(absent) == [], f"an absent folder gave {left(absent)!r}")
    folder = scene.folder
    os.makedirs(folder, exist_ok=True)
    first = os.path.join(folder, "a" * 32)
    second = os.path.join(folder, "b" * 32)
    unreadable = os.path.join(folder, "c" * 32)
    missing = os.path.join(folder, "d" * 32)
    old = os.path.join(folder, "e" * 32 + ".1.old")
    for record in (first, second, unreadable, missing, old):
        os.mkdir(record)
    _write(os.path.join(first, "begun"), json.dumps({"label": "first"}))
    _write(os.path.join(second, "begun"), json.dumps({"label": "second"}))
    _write(os.path.join(unreadable, "begun"), "not json")
    _write(os.path.join(old, "begun"), json.dumps({"label": "old"}))
    os.utime(os.path.join(first, "begun"), (100, 100))
    os.utime(os.path.join(unreadable, "begun"), (200, 200))
    os.utime(os.path.join(second, "begun"), (300, 300))
    got = left(folder)
    _require(got == ["first", "(unreadable)", "second"], f"left gave {got!r}")


def case_15_key(scene):
    repo = _repo(scene)
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    key = "a" * 32
    first = [sys.executable, "-c", WAIT_STATUS, counter, release]
    other = [sys.executable, "-c", "print('OTHER')"]
    status1, out1, err1 = scene.call(
        first, cwd=repo, seconds=1, key=key, label="first label").wait()
    _require(status1 == 76 and out1 == b"" and b"still running" in err1,
             f"first call: {status1} {out1!r} {err1!r}")
    _write(os.path.join(repo, "tracked.txt"), "changed\n")
    _git(repo, "add", "tracked.txt")
    _git(repo, "commit", "-qm", "change")
    status2, out2, err2 = scene.call(
        other, cwd=repo, seconds=1, key=key, label="other label").wait()
    _require(status2 == 76 and out2 == b"" and b"still running" in err2,
             f"second call: {status2} {out2!r} {err2!r}")
    _require(left(scene.folder) == ["first label"], f"left gave {left(scene.folder)!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    status3, out3, err3 = scene.call(
        other, cwd=repo, seconds=1, key=key, label="other label").wait()
    _require(status3 == 5 and out3 == b"RESULT\n",
             f"third call: {status3} {out3!r} {err3!r}")
    _require(_read(counter) == "run\n", f"counter was {_read(counter)!r}")


def case_16_started(scene):
    key = "b" * 32
    absent = os.path.join(scene.root, "absent")
    _require(started(absent, key) is None, "an absent folder gave a value")
    _require(started(scene.folder, key) is None, "an absent key gave a value")
    counter = os.path.join(scene.root, "counter")
    release = os.path.join(scene.root, "release")
    command = [sys.executable, "-c", WAIT_DONE, counter, release]
    status, out, err = scene.call(command, cwd=scene.root, seconds=1, key=key).wait()
    _require(status == 76 and out == b"" and b"still running" in err,
             f"first call: {status} {out!r} {err!r}")
    record = os.path.join(scene.folder, key)
    with open(os.path.join(record, "begun"), encoding="utf-8") as handle:
        begun = json.load(handle)
    _require(started(scene.folder, key) == begun["at"],
             f"started gave {started(scene.folder, key)!r}, not {begun['at']!r}")
    _write(release, "")
    _wait_exit(scene.folder)
    for index, text in enumerate(("not json", "[]", '{"at": 3}')):
        bad_key = f"{index + 1}" * 32
        path = os.path.join(scene.folder, bad_key)
        os.makedirs(path, exist_ok=True)
        _write(os.path.join(path, "begun"), text)
        _require(started(scene.folder, bad_key) is None,
                 f"started on {text!r} gave {started(scene.folder, bad_key)!r}")


def case_14_kill_line(scene):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "agents", "pull-request-reviewer.md")
    kill_line = None
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip().startswith('for p in "$OPENCODE_JUNIOR_CALLS"'):
                kill_line = line.strip()
                break
    _require(kill_line is not None, f"no kill line in {path}")
    pids = []
    for index in (1, 2):
        counter = os.path.join(scene.root, f"counter-{index}")
        cmdpid = os.path.join(scene.root, f"cmdpid-{index}")
        release = os.path.join(scene.root, f"release-{index}")
        command = [sys.executable, "-c", HOLD_PID, counter, cmdpid, release]
        status, _out, err = scene.call(command, cwd=scene.root, seconds=1).wait()
        _require(status == 76 and b"still running" in err,
                 f"run {index}: {status} {err!r}")
        _wait_until(lambda: os.path.exists(cmdpid),
                    f"run {index} did not write its command pid within 30 s")
        with open(cmdpid, encoding="utf-8") as handle:
            pids.append(int(handle.read().strip()))
    env = dict(scene.base)
    env[FOLDER] = scene.folder
    subprocess.run(["bash", "-c", kill_line], env=env, check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _wait_until(lambda: all(not _alive(pid) for pid in pids),
                "the kill line did not end both commands", timeout=30)


CASES = (
    case_01_quick,
    case_02_limit_pipe,
    case_03_outlives_calls,
    case_04_finished,
    case_05_commit_head,
    case_05_edit_tracked,
    case_05_edit_untracked_above,
    case_05_remove_untracked,
    case_05_name_with_quotes,
    case_05_break_restore_edit,
    case_05_break_restore_delete,
    case_05_break_restore_untracked,
    case_05_folder_anew,
    case_05_born_changed,
    case_05_deliver_changed_before,
    case_05_deliver_new_file,
    case_05_deliver_clean_restored,
    case_05_deliver_git_add,
    case_05_deliver_log_append,
    case_05_deliver_log_truncate,
    case_05_deliver_outside_repo,
    case_06_group_killed,
    case_06_supervisor_killed,
    case_06_kill_line_sigterm,
    case_07_first_long_second_short,
    case_07_first_short_second_long,
    case_08_env_var,
    case_08_working_dir,
    case_08_session,
    case_08_ignored_env,
    case_09_statuses,
    case_10_variables,
    case_11_folder_refused,
    case_11_begun_refused,
    case_11_working_directory_gone,
    case_12_descriptors,
    case_13_left,
    case_14_kill_line,
    case_15_key,
    case_16_started,
)


def selftest():
    for name in (SECONDS, FOLDER):
        os.environ.pop(name, None)
    failed, passed = [], io.StringIO()

    def check(label, ok):
        if ok:
            print(label, file=passed)
        else:
            failed.append(label)
            print(f"short_wait: selftest: FAILED: {label}", file=sys.stderr)

    for case in CASES:
        try:
            with Scene() as scene:
                case(scene)
        except Exception as error:
            check(f"{case.__name__}: {error}", False)
        else:
            check(case.__name__, True)
    if failed:
        return 1
    print(f"short_wait: selftest: {len(passed.getvalue().splitlines())} checks pass")
    return 0


def main(argv):
    if argv[1:] == ["--selftest"]:
        return selftest()
    print("short_wait: usage: script/short_wait.py --selftest", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
