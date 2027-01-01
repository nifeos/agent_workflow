"""The tracked list of repositories of both organizations, including private ones.

    repositories.py --selftest

`script/repositories.toml` beside this module holds one key, `repositories`: a list of
`<owner>/<repo>` names. `load(path)` returns the names as a sorted tuple, and `names(path)` returns
them as a sorted list. `AGENT_WORKFLOW_REPOSITORIES` names another file when set. A file that cannot
be read raises `OSError`; a file that cannot be parsed, a key other than `repositories`, a value that
is not a list of names, a name that is not `<owner>/<repo>`, a duplicate (compared without case) and
an empty list raise `ValueError`.

The list is the one tracked list of repositories that the passes, `script/opencode_junior`'s
launchable count and `skills/queue/SKILL.md` read in place of the `repo-ledger` label
(nifeos/agent_workflow#770, #821). A repository is added when it is created and removed when it is
deleted or transferred. `script/repositories.toml` holds every repository of both organizations.

Name: `repositories.py`, `FILE`, `load`, `names` and `selftest` are provisional, minted 2027-01-01
(UTC) in nifeos/agent_workflow#821.
"""

import os
import re
import sys
import tempfile
import tomllib

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'repositories.toml')
ENV = 'AGENT_WORKFLOW_REPOSITORIES'
NAME = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+\Z')


def load(path=None):
    """The sorted repository names of `path` as a tuple."""
    path = path or os.environ.get(ENV) or FILE
    with open(path, 'rb') as handle:
        document = tomllib.load(handle)
    if set(document) != {'repositories'}:
        raise ValueError(f'{path}: the only key is repositories')
    found = document['repositories']
    if not isinstance(found, list) or not found:
        raise ValueError(f'{path}: repositories must be a non-empty list')
    seen = set()
    names = []
    for name in found:
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ValueError(f'{path}: {name!r} is not owner/repo')
        key = name.lower()
        if key in seen:
            raise ValueError(f'{path}: {name} appears twice')
        seen.add(key)
        names.append(name)
    return tuple(sorted(names))


def names(path=None):
    """The sorted repository names of `path` as a list."""
    return list(load(path))


def selftest():
    cases = []

    def expect(label, got, want):
        cases.append((label, got, want))

    def raised(text):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'repositories.toml')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(text)
            try:
                load(path)
            except ValueError as err:
                return 'ValueError', str(err)
            except Exception as err:
                return type(err).__name__, str(err)
            return None, None

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, 'repositories.toml')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('repositories = ["o/b", "o/a"]\n')
        expect('names are sorted', (load(path), names(path)),
               (('o/a', 'o/b'), ['o/a', 'o/b']))
        expect('the shipped list is valid',
               (len(names()) > 0, names() == sorted(names()),
                'nifeos/agent_workflow' in names()), (True, True, True))
        missing = os.path.join(folder, 'absent.toml')
        try:
            load(missing)
            missing_kind = None
        except OSError as err:
            missing_kind = type(err).__name__
        expect('a missing file raises OSError', missing_kind, 'FileNotFoundError')
    expect('another key is refused',
           (raised('repositories = ["o/a"]\nother = 1\n')[0],
            'the only key is repositories' in (raised(
                'repositories = ["o/a"]\nother = 1\n')[1] or '')),
           ('ValueError', True))
    expect('a missing list is refused', raised('other = 1\n')[0], 'ValueError')
    expect('an empty list is refused', raised('repositories = []\n')[0], 'ValueError')
    expect('a bad name is refused', raised('repositories = ["not-a-repo"]\n')[0], 'ValueError')
    expect('a duplicate is refused', raised('repositories = ["o/a", "O/A"]\n')[0], 'ValueError')
    expect('a bad name says owner/repo',
           'not owner/repo' in (raised('repositories = ["not-a-repo"]\n')[1] or ''), True)
    expect('malformed TOML is refused', raised('repositories = [\n')[0], 'ValueError')
    failures = [(label, got, want) for label, got, want in cases if got != want]
    for label, got, want in failures:
        print(f'repositories selftest: {label}: got {got!r}, want {want!r}')
    if failures:
        return 1
    print(f'repositories selftest: {len(cases)} cases pass')
    return 0


def main(argv):
    if argv == ['--selftest']:
        return selftest()
    print('usage: repositories.py --selftest', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
