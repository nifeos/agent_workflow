#!/usr/bin/env python3
"""Print an issue, a pull request, the ledger issue or a target repository's guidelines, gated.

    read.py item <owner>/<repo>#<N>
    read.py ledger <owner>/<repo>
    read.py target <owner>/<repo>
    read.py --selftest

`item` and `ledger` apply `trust.py` before a body is read and check again after the body is
read, so an edit or a push between the two checks is caught (the rule in `trust.py` `BUGS` 4).
The reader prints text through `script/visible_text`, so it prints only what a person sees on
GitHub. `target` reads the target's tree listings one directory at a time and falls back to the
account's default files in `<owner>/.github`.

Exit 0 is success, 1 is a refusal, a GitHub failure or a configuration failure, and 2 is bad
usage.

BUGS.

1. An item's comments are not read; comment text has no reader here.
2. `target` reads `CONTRIBUTING` only at the repository root, `docs/` and `.github/`, with one of
   the names `CONTRIBUTING`, `CONTRIBUTING.md`, `CONTRIBUTING.rst` and `CONTRIBUTING.txt`, and
   issue templates only as `.md`, `.yml` or `.yaml` files directly under
   `.github/ISSUE_TEMPLATE/`. Other locations and names are not read. When the target has no
   contributing file of its own, `target` reads the account's default contributing files from
   `<owner>/.github`, and when the target has no issue template of its own, it reads the account's
   default issue templates from `<owner>/.github`. A kind the target has is not taken from
   `<owner>/.github`, because GitHub does not merge an account's defaults with a repository's own
   file of that kind. Every matching contributing file is printed; GitHub shows only the first of
   `.github/`, the repository root and `docs/`, in that order.
3. Target files, own and account default, are not trust-gated, because there is no author for
   `trust.py` to check; the configured outbound approver still gates what leaves the repository.
   Markdown files pass through GitHub's rendered HTML and `visible_text.from_html`; `.yml`,
   `.yaml`, `.rst`, `.txt` and extensionless files pass through `visible_text.plain`, so an HTML
   comment in a non-Markdown target file is kept.
4. Every tree listing `target` reads is refused when GitHub truncates it, so a repository or an
   account's `.github` repository whose root, `docs`, `.github` or `.github/ISSUE_TEMPLATE`
   directory listing GitHub truncates is refused. Large repositories whose recursive tree GitHub
   truncates are read, because each directory is listed separately.
"""

import contextlib
import copy
import io
import json
import os
import re
import subprocess
import sys
from urllib.parse import quote

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'script'))

import config  # noqa: E402
import trust  # noqa: E402
import visible_text  # noqa: E402

Failure = config.Failure

REPOSITORY = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')
ITEM = re.compile(REPOSITORY.pattern + r'#[1-9][0-9]*')
NUMBER = re.compile(r'[1-9][0-9]*')
USAGE = ('usage: read.py item <owner>/<repo>#<N> | ledger <owner>/<repo> | '
         'target <owner>/<repo> | --selftest')
FULL = 'application/vnd.github.full+json'
HTML = 'application/vnd.github.html+json'
RAW = 'application/vnd.github.raw+json'
CONTRIBUTING_NAMES = ('contributing', 'contributing.md', 'contributing.rst',
                      'contributing.txt')
TEMPLATE_DIR = '.github/issue_template/'
TEMPLATE_SUFFIXES = ('.md', '.yml', '.yaml')


def gh(*args):
    """Run `gh` with these arguments and return its stdout; a nonzero exit is a `Failure`."""
    run = subprocess.run(['gh', *args], capture_output=True, text=True)
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def _check_document(reference, document, number):
    """Refuse a document that is not the requested item with a title and a body."""
    found = document.get('number') if isinstance(document, dict) else None
    ok = (
        isinstance(document, dict)
        and isinstance(found, int) and not isinstance(found, bool) and found == number
        and isinstance(document.get('title'), str)
        and 'body' in document
        and (document['body'] is None or isinstance(document['body'], str))
        and ('body_html' not in document or document['body_html'] is None
             or isinstance(document['body_html'], str)))
    if not ok:
        raise Failure(f'{reference}: the item read is malformed')


def read_item(reference, settings, run=gh):
    """Read one item under the trust gate, and return its verdict and its visible text.

    The gate is asked before the body is fetched, so a refused item costs no body read, and asked
    again after it, so an edit or a push between the two reads is caught. `visible` is `None`
    when the gate refuses.
    """
    if not ITEM.fullmatch(reference):
        raise Failure(f'{reference}: the item reference is malformed')
    repository, _, number_text = reference.partition('#')
    number = int(number_text)
    loaded = trust.load_trust(settings, run=run)
    found = trust.item(repository, number, run=run)
    verdict = trust.acceptance(repository, found, loaded, run=run)
    if not verdict.accepted:
        return verdict, None
    out = run('api', '-H', f'Accept: {FULL}', f'repos/{repository}/issues/{number}')
    try:
        document = json.loads(out)
    except ValueError:
        raise Failure(f'{reference}: the item read is malformed')
    _check_document(reference, document, number)
    found = trust.item(repository, number, run=run)
    verdict = trust.acceptance(repository, found, loaded, run=run)
    if not verdict.accepted:
        return verdict, None
    try:
        visible = visible_text.item(document)
    except visible_text.NotRendered as err:
        raise Failure(f'{reference}: {err}')
    return verdict, visible


def read_ledger(repository, settings, run=gh):
    """Find the one open issue carrying the configured ledger label, and read it.

    Returns `(reference, verdict, visible)`, where `visible` is `None` when the gate refuses.
    """
    label = settings['labels']['ledger']
    out = run('api', '--paginate',
              f'repos/{repository}/issues?state=open&labels={quote(label, safe="")}&per_page=100',
              '--jq', '.[] | select(.pull_request == null) | .number')
    numbers = []
    for line in out.splitlines():
        text = line.strip()
        if not text:
            continue
        if not NUMBER.fullmatch(text):
            raise Failure(f'{repository}: the ledger list is malformed')
        numbers.append(int(text))
    if not numbers:
        raise Failure(f'{repository}: no open issue carries label {label}')
    if len(numbers) > 1:
        raise Failure(f'{repository}: {len(numbers)} open issues carry label {label}; keep one')
    reference = f'{repository}#{numbers[0]}'
    return (reference, *read_item(reference, settings, run=run))


def select_target_paths(paths):
    """The target repository's `CONTRIBUTING` files and issue templates, from tree paths."""
    contributing = []
    templates = []
    for path in paths:
        lower = path.lower()
        parts = lower.split('/')
        if ((len(parts) == 1 or (len(parts) == 2 and parts[0] in ('docs', '.github')))
                and parts[-1] in CONTRIBUTING_NAMES):
            contributing.append(path)
            continue
        if lower.startswith(TEMPLATE_DIR):
            rest = lower[len(TEMPLATE_DIR):]
            if rest and '/' not in rest and rest.endswith(TEMPLATE_SUFFIXES):
                templates.append(path)
    return sorted(contributing) + sorted(templates)


def _tree_entries(repository, ref, run=gh):
    """One directory listing at `ref`, as `(path, type)` pairs, or `Failure` if it is truncated."""
    out = run('api', f'repos/{repository}/git/trees/{ref}')
    try:
        found = json.loads(out)
    except ValueError:
        raise Failure(f'{repository}: the file list is malformed')
    if not (isinstance(found, dict) and isinstance(found.get('truncated'), bool)
            and isinstance(found.get('tree'), list)):
        raise Failure(f'{repository}: the file list is malformed')
    if found['truncated']:
        raise Failure(f'{repository}: the file list is truncated')
    entries = []
    for entry in found['tree']:
        path = entry.get('path') if isinstance(entry, dict) else None
        kind = entry.get('type') if isinstance(entry, dict) else None
        if not (isinstance(path, str) and path and isinstance(kind, str)):
            raise Failure(f'{repository}: the file list is malformed')
        entries.append((path, kind))
    return entries


def _repository_paths(repository, run=gh):
    """The candidate paths in one repository, read one directory at a time and relative to root."""
    root = _tree_entries(repository, 'HEAD', run=run)
    paths = [path for path, kind in root if kind == 'blob']
    if any(path == 'docs' and kind == 'tree' for path, kind in root):
        paths.extend('docs/' + path
                     for path, kind in _tree_entries(repository, 'HEAD:docs', run=run)
                     if kind == 'blob')
    if any(path == '.github' and kind == 'tree' for path, kind in root):
        github = _tree_entries(repository, 'HEAD:.github', run=run)
        paths.extend('.github/' + path for path, kind in github if kind == 'blob')
        if any(path == 'ISSUE_TEMPLATE' and kind == 'tree' for path, kind in github):
            paths.extend(
                '.github/ISSUE_TEMPLATE/' + path
                for path, kind in _tree_entries(repository, 'HEAD:.github/ISSUE_TEMPLATE',
                                                run=run)
                if kind == 'blob')
    return paths


def read_target(repository, run=gh):
    """Read a target repository's `CONTRIBUTING` files and issue templates at `HEAD`.

    Returns a list of `(source, path, visible)` triples. A kind the target does not have is read
    from the account's `<owner>/.github` defaults, because GitHub does not merge the two. A
    truncated file list is refused, because it may hide a file the reader would otherwise print.
    """
    owner = repository.partition('/')[0]
    default_repository = f'{owner}/.github'
    target = select_target_paths(_repository_paths(repository, run=run))
    own_contributing = [path for path in target if not path.lower().startswith(TEMPLATE_DIR)]
    own_templates = [path for path in target if path.lower().startswith(TEMPLATE_DIR)]
    default_contributing = []
    default_templates = []
    if not own_contributing or not own_templates:
        try:
            default = select_target_paths(_repository_paths(default_repository, run=run))
        except Failure as err:
            if 'HTTP 404' not in str(err):
                raise
            default = []
        default_contributing = [path for path in default
                                if not path.lower().startswith(TEMPLATE_DIR)]
        default_templates = [path for path in default if path.lower().startswith(TEMPLATE_DIR)]
    if own_contributing:
        contributing = [(repository, path) for path in own_contributing]
    else:
        contributing = [(default_repository, path) for path in default_contributing]
    if own_templates:
        templates = [(repository, path) for path in own_templates]
    else:
        templates = [(default_repository, path) for path in default_templates]
    files = []
    for source, path in contributing + templates:
        address = f'repos/{source}/contents/{quote(path, safe="/")}?ref=HEAD'
        if path.lower().endswith('.md'):
            visible = visible_text.from_html(run('api', '-H', f'Accept: {HTML}', address))
        else:
            visible = visible_text.plain(run('api', '-H', f'Accept: {RAW}', address))
        files.append((source, path, visible))
    return files


def _print_item(reference, verdict, visible):
    """Print one read item or ledger issue, and return the exit status."""
    if visible is None:
        print(f'{reference} refused: {verdict.reason}')
        return 1
    print(f'{reference} {verdict.reason}')
    print(visible.text.rstrip('\n'))
    print()
    print(visible.note())
    return 0


def main(argv, run=None, settings=None):
    if '--selftest' in argv:
        return selftest()
    if len(argv) != 2:
        print(USAGE, file=sys.stderr)
        return 2
    command, argument = argv
    if command == 'item':
        if not ITEM.fullmatch(argument):
            print(USAGE, file=sys.stderr)
            return 2
    elif command in ('ledger', 'target'):
        if not REPOSITORY.fullmatch(argument):
            print(USAGE, file=sys.stderr)
            return 2
    else:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        if run is None:
            run = gh
        if settings is None:
            settings = config.load()
        if command == 'item':
            return _print_item(argument, *read_item(argument, settings, run=run))
        if command == 'ledger':
            return _print_item(*read_ledger(argument, settings, run=run))
        files = read_target(argument, run=run)
    except Failure as err:
        print(f'read.py: {err}', file=sys.stderr)
        return 1
    if not files:
        print(f'{argument} no CONTRIBUTING or issue templates')
        return 0
    blocks = [f'{source} {path}\n{visible.text.rstrip(chr(10))}\n\n{visible.note()}'
              for source, path, visible in files]
    print('\n\n'.join(blocks))
    return 0


HEAD = 'a' * 40
OLD_HEAD = 'b' * 40
NOT_BEFORE = '2027-01-01T00:00:00Z'
LABEL_TIME = '2027-01-02T00:00:00Z'
REVIEW_TIME = '2027-01-03T00:00:00Z'
EDITED_TIME = '2027-01-02T00:00:01Z'
TARGET_PATHS = ['README.md', 'CONTRIBUTING.md', 'docs/CONTRIBUTING.rst', '.github/CONTRIBUTING',
                '.github/ISSUE_TEMPLATE/work.yml', '.github/ISSUE_TEMPLATE/bug.md',
                '.github/ISSUE_TEMPLATE/config.yaml', '.github/ISSUE_TEMPLATE/sub/nested.md',
                '.github/ISSUE_TEMPLATE/notes.txt', 'other/CONTRIBUTING.md',
                'docs/sub/CONTRIBUTING.md', '.github/ISSUE_TEMPLATE']
SELECTED_PATHS = ['.github/CONTRIBUTING', 'CONTRIBUTING.md', 'docs/CONTRIBUTING.rst',
                  '.github/ISSUE_TEMPLATE/bug.md', '.github/ISSUE_TEMPLATE/config.yaml',
                  '.github/ISSUE_TEMPLATE/work.yml']


def _tree(*entries):
    return {'truncated': False,
            'tree': [{'path': path, 'type': kind} for path, kind in entries]}


CASE17_TREES = {
    ('o/t', 'HEAD'): _tree(('README.md', 'blob'), ('CONTRIBUTING.md', 'blob'),
                           ('docs', 'tree'), ('.github', 'tree'), ('other', 'tree')),
    ('o/t', 'HEAD:docs'): _tree(('CONTRIBUTING.rst', 'blob')),
    ('o/t', 'HEAD:.github'): _tree(('ISSUE_TEMPLATE', 'tree')),
    ('o/t', 'HEAD:.github/ISSUE_TEMPLATE'): _tree(('work.yml', 'blob'), ('sub', 'tree')),
}
CASE17_CONTENTS = {
    ('o/t', 'CONTRIBUTING.md'): (
        '<article><p>Be kind.</p><div hidden>CANARY</div><p>Open issues.</p></article>',
        'Be kind.\n\n<!-- CANARY -->\nOpen issues.\n'),
    ('o/t', 'docs/CONTRIBUTING.rst'): (None, 'Write tests.\n'),
    ('o/t', '.github/ISSUE_TEMPLATE/work.yml'): (None, 'name: Work\u200b\n'),
}
TARGET_OUT = (
    'o/t CONTRIBUTING.md\n'
    'Be kind.\n\n'
    'Open issues.\n\n'
    'removed: hidden-element 1\n\n'
    'o/t docs/CONTRIBUTING.rst\n'
    'Write tests.\n\n'
    'removed: nothing\n\n'
    'o/t .github/ISSUE_TEMPLATE/work.yml\n'
    'name: Work\n\n'
    'removed: invisible-format 1\n')

CASE22_TREES = {
    ('o/t', 'HEAD'): _tree(('README.md', 'blob'), ('CONTRIBUTING.md', 'blob'),
                           ('.github', 'tree')),
    ('o/t', 'HEAD:.github'): _tree(('ISSUE_TEMPLATE', 'tree')),
    ('o/t', 'HEAD:.github/ISSUE_TEMPLATE'): _tree(('work.yml', 'blob')),
}
CASE22_CONTENTS = {
    ('o/t', 'CONTRIBUTING.md'): ('<article><p>Be kind.</p></article>',
                                 'Be kind.\n\n<!-- CANARY -->\n'),
    ('o/t', '.github/ISSUE_TEMPLATE/work.yml'): (None, 'name: Work\u200b\n'),
}
CASE22_OUT = (
    'o/t CONTRIBUTING.md\n'
    'Be kind.\n\n'
    'removed: nothing\n\n'
    'o/t .github/ISSUE_TEMPLATE/work.yml\n'
    'name: Work\n\n'
    'removed: invisible-format 1\n')

CASE23_TREES = {
    ('o/t', 'HEAD'): _tree(('README.md', 'blob')),
    ('o/.github', 'HEAD'): _tree(('CONTRIBUTING.md', 'blob'), ('.github', 'tree')),
    ('o/.github', 'HEAD:.github'): _tree(('ISSUE_TEMPLATE', 'tree')),
    ('o/.github', 'HEAD:.github/ISSUE_TEMPLATE'): _tree(('bug.md', 'blob')),
}
CASE23_CONTENTS = {
    ('o/.github', 'CONTRIBUTING.md'): ('<article><p>Be kind.</p></article>',
                                       'Be kind.\n\n<!-- CANARY -->\n'),
    ('o/.github', '.github/ISSUE_TEMPLATE/bug.md'): ('<article><p>Bug form.</p></article>',
                                                     'Bug form.\n\n<!-- CANARY -->\n'),
}
CASE23_OUT = (
    'o/.github CONTRIBUTING.md\n'
    'Be kind.\n\n'
    'removed: nothing\n\n'
    'o/.github .github/ISSUE_TEMPLATE/bug.md\n'
    'Bug form.\n\n'
    'removed: nothing\n')

CASE24_TREES = {
    ('o/t', 'HEAD'): _tree(('CONTRIBUTING.md', 'blob')),
    ('o/.github', 'HEAD'): _tree(('CONTRIBUTING.md', 'blob'), ('.github', 'tree')),
    ('o/.github', 'HEAD:.github'): _tree(('ISSUE_TEMPLATE', 'tree')),
    ('o/.github', 'HEAD:.github/ISSUE_TEMPLATE'): _tree(('work.yml', 'blob')),
}
CASE24_CONTENTS = {
    ('o/t', 'CONTRIBUTING.md'): ('<article><p>Own.</p></article>',
                                 'Own.\n\n<!-- CANARY -->\n'),
    ('o/.github', 'CONTRIBUTING.md'): ('<article><p>Default.</p></article>', 'Default.\n'),
    ('o/.github', '.github/ISSUE_TEMPLATE/work.yml'): (None, 'name: Work\n'),
}
CASE24_OUT = (
    'o/t CONTRIBUTING.md\n'
    'Own.\n\n'
    'removed: nothing\n\n'
    'o/.github .github/ISSUE_TEMPLATE/work.yml\n'
    'name: Work\n\n'
    'removed: nothing\n')


def _item(number, author, labels=(), pull_request=False):
    return {'number': number, 'author': author, 'author_type': 'User',
            'labels': list(labels), 'pull_request': pull_request}


def _edits(edited_at=None, count=1):
    return {'__typename': 'Issue', 'lastEditedAt': edited_at,
            'timelineItems': {'totalCount': count}}


def _state(head=HEAD, reviews=()):
    return {'__typename': 'PullRequest', 'headRefOid': head, 'lastEditedAt': None,
            'reviews': {'nodes': list(reviews)}, 'renames': {'nodes': []},
            'forcePushes': {'nodes': []}, 'deletions': {'nodes': []},
            'restores': {'nodes': []}, 'reopenings': {'nodes': []}}


REVIEW = {'state': 'COMMENTED', 'submittedAt': REVIEW_TIME, 'commit': {'oid': HEAD},
          'author': {'__typename': 'User', 'login': 'calef'}}
TIMELINE = [{'event': 'labeled', 'created_at': LABEL_TIME, 'label': 'intake-accepted',
             'actor': {'login': 'calef', 'type': 'User'}, 'app': False}]


def _fake(items, documents, states=(), edits=(), ledger='', trees=None, contents=None):
    """A `gh` stand-in that returns fixtures and records every call, and starts nothing."""
    calls = []
    state_reads = list(states)
    edit_reads = list(edits)
    trees = trees or {}
    contents = contents or {}

    def fake(*args):
        calls.append(args)
        if args[:2] == ('api', '--paginate'):
            path = args[2]
            if path.startswith('orgs/nifeos/'):
                return 'calef\narchitect\n'
            if path.startswith('orgs/partsfoundry/'):
                return 'calef\n'
            if path.startswith('repos/o/r/issues?'):
                return ledger
            raise AssertionError(args)
        if args[:2] == ('api', 'graphql'):
            if 'reviews' in args[-3]:
                record = state_reads.pop(0) if len(state_reads) > 1 else state_reads[0]
            else:
                record = edit_reads.pop(0) if len(edit_reads) > 1 else edit_reads[0]
            return json.dumps(record)
        if args[:1] == ('api',) and '/git/trees/' in args[1]:
            repository, _, ref = args[1][len('repos/'):].partition('/git/trees/')
            if (repository, ref) not in trees:
                raise Failure('gh: Not Found (HTTP 404)')
            return json.dumps(trees[(repository, ref)])
        if args[:2] == ('api', '-H') and '/contents/' in args[3]:
            repository, _, path = args[3][len('repos/'):].partition('/contents/')
            if not path.endswith('?ref=HEAD'):
                raise AssertionError(args)
            html_text, raw_text = contents[(repository, path[:-len('?ref=HEAD')])]
            if args[2] == f'Accept: {HTML}' and html_text is not None:
                return html_text
            return raw_text
        if args[:2] == ('api', '-H'):
            number = int(args[3].rsplit('/', 1)[1])
            document = documents[number]
            return document if isinstance(document, str) else json.dumps(document)
        if args[:1] == ('api',) and args[1].endswith('/timeline?per_page=100&page=1'):
            return '\n'.join(json.dumps(line) for line in (len(TIMELINE), *TIMELINE))
        if args[:1] == ('api',) and args[1].startswith('repos/o/r/issues/'):
            return json.dumps(items[int(args[1].rsplit('/', 1)[1])])
        raise AssertionError(args)

    return fake, calls


def _outcome(fake, calls, argv, settings):
    """`main`'s exit status, stdout and stderr, and the calls it made, with no process started."""
    out, err = io.StringIO(), io.StringIO()
    start = len(calls)
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(list(argv), run=fake, settings=settings)
    return rc, out.getvalue(), err.getvalue(), tuple(calls[start:])


def _contents_calls(made):
    return [call for call in made if call[:2] == ('api', '-H') and '/contents/' in call[3]]


def _tree_calls(made):
    return [call for call in made if call[:1] == ('api',) and len(call) == 2
            and '/git/trees/' in call[1]]


def _calls_text(made):
    return '\n'.join(' '.join(call) for call in made)


def selftest():
    """Run the 25 cases with fixed records and no network call, and start no process."""
    saved = (subprocess.run, subprocess.Popen, os.system)
    previous = os.environ.pop(config.ENV, None)

    def refuse(*args, **kwargs):
        raise AssertionError('started a process')

    subprocess.run = subprocess.Popen = refuse
    os.system = refuse
    bad = 0
    try:
        settings = config.load(env={})
        outside = copy.deepcopy(settings)
        outside['trust']['acceptance_not_before'] = NOT_BEFORE
        trusted_issue = _item(7, 'calef')
        trusted_document = {
            'number': 7, 'title': 'T\u200b', 'body': 'Source <!-- CANARY2 -->',
            'body_html': '<p>Visible <span>text</span></p><div hidden>CANARY</div>'}
        def _secret(number):
            return {'number': number, 'title': 'SECRET', 'body': 'SECRET',
                    'body_html': '<p>SECRET</p>'}

        secret_ledger_issue = _secret(7)
        cases = [
            ('select target paths', select_target_paths(TARGET_PATHS), SELECTED_PATHS),
        ]

        fake, calls = _fake({7: trusted_issue}, {7: trusted_document}, edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#7'], settings)
        cases.append((
            'trusted issue prints visible text',
            (rc, out, err, ('api', '-H', f'Accept: {FULL}', 'repos/o/r/issues/7') in made,
             'CANARY' in out),
            (0, 'o/r#7 trusted author\nTitle: T\n\nVisible text\n\n'
                'removed: invisible-format 1, hidden-element 1, source-html-comment 1\n',
             '', True, False)))

        fake, calls = _fake(
            {8: _item(8, 'calef', pull_request=True)},
            {8: {'number': 8, 'title': 'Fix', 'body': 'Body', 'body_html': '<p>Body</p>'}},
            edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#8'], settings)
        cases.append((
            'trusted pull request prints visible text',
            (rc, out, err, any('graphql' in call for call in made)),
            (0, 'o/r#8 trusted author\nTitle: Fix\n\nBody\n\nremoved: nothing\n', '', False)))

        fake, calls = _fake({9: _item(9, 'stranger')}, {9: _secret(9)}, edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#9'], settings)
        cases.append((
            'untrusted issue is refused without a body read',
            (rc, out, err, 'SECRET' in out, any(call[:2] == ('api', '-H') for call in made)),
            (1, 'o/r#9 refused: no acceptance\n', '', False, False)))

        fake, calls = _fake({10: _item(10, 'stranger', pull_request=True)},
                            {10: _secret(10)}, states=(_state(),), edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#10'], settings)
        cases.append((
            'untrusted pull request is refused without a body read',
            (rc, out, err, 'SECRET' in out, any(call[:2] == ('api', '-H') for call in made)),
            (1, 'o/r#10 refused: no acceptance\n', '', False, False)))

        fake, calls = _fake(
            {11: _item(11, 'stranger', ('intake-accepted',))},
            {11: {'number': 11, 'title': 'Accepted', 'body': 'Body',
                  'body_html': '<p>Body</p>'}}, edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#11'], outside)
        cases.append((
            'outside issue accepted by a member label is printed',
            (rc, out, err),
            (0, 'o/r#11 accepted\nTitle: Accepted\n\nBody\n\nremoved: nothing\n', '')))

        fake, calls = _fake(
            {12: _item(12, 'stranger', pull_request=True)},
            {12: {'number': 12, 'title': 'Accepted PR', 'body': 'Body',
                  'body_html': '<p>Body</p>'}},
            states=(_state(reviews=(REVIEW,)),), edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#12'], outside)
        cases.append((
            'outside pull request accepted by a member review is printed',
            (rc, out, err),
            (0, 'o/r#12 accepted\nTitle: Accepted PR\n\nBody\n\nremoved: nothing\n', '')))

        fake, calls = _fake({11: _item(11, 'stranger', ('intake-accepted',))},
                            {11: _secret(11)},
                            edits=(_edits(), _edits(EDITED_TIME)))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#11'], outside)
        cases.append((
            'issue edited after acceptance during the body read is refused',
            (rc, out, err, 'SECRET' in out,
             ('api', '-H', f'Accept: {FULL}', 'repos/o/r/issues/11') in made),
            (1, 'o/r#11 refused: edited after acceptance\n', '', False, True)))

        fake, calls = _fake(
            {12: _item(12, 'stranger', pull_request=True)}, {12: _secret(12)},
            states=(_state(reviews=(REVIEW,)), _state(head=OLD_HEAD, reviews=(REVIEW,))),
            edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#12'], outside)
        cases.append((
            'pull request pushed after acceptance during the body read is refused',
            (rc, out, err, 'SECRET' in out,
             ('api', '-H', f'Accept: {FULL}', 'repos/o/r/issues/12') in made),
            (1, 'o/r#12 refused: acceptance refused: the review is of an older commit\n', '',
             False, True)))

        fake, calls = _fake({7: trusted_issue},
                            {7: {'number': 7, 'title': 'T', 'body': 'visible'}},
                            edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#7'], settings)
        cases.append((
            'item body without a rendering is refused',
            (rc, out, err),
            (1, '', 'read.py: o/r#7: body has no body_html; fetch with Accept: '
                    'application/vnd.github.full+json\n')))

        malformed = []
        for document in ('not json', {'number': 99, 'title': 'T', 'body': 'Body',
                                      'body_html': '<p>Body</p>'}):
            fake, calls = _fake({7: trusted_issue}, {7: document}, edits=(_edits(),))
            rc, out, err, made = _outcome(fake, calls, ['item', 'o/r#7'], settings)
            malformed.append((rc, out, err))
        cases.append((
            'malformed item document is refused',
            tuple(malformed),
            ((1, '', 'read.py: o/r#7: the item read is malformed\n'),) * 2))

        fake, calls = _fake({7: trusted_issue},
                            {7: {'number': 7, 'title': 'Repo ledger', 'body': 'Body',
                                 'body_html': '<p>Body</p>'}}, ledger='7\n',
                            edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['ledger', 'o/r'], settings)
        query = ('api', '--paginate',
                 'repos/o/r/issues?state=open&labels=repo-ledger&per_page=100',
                 '--jq', '.[] | select(.pull_request == null) | .number')
        cases.append((
            'ledger issue is found and printed',
            (rc, out, err, query in made),
            (0, 'o/r#7 trusted author\nTitle: Repo ledger\n\nBody\n\nremoved: nothing\n', '',
             True)))

        fake, calls = _fake({}, {}, ledger='', edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['ledger', 'o/r'], settings)
        cases.append((
            'missing ledger issue is refused',
            (rc, out, err),
            (1, '', 'read.py: o/r: no open issue carries label repo-ledger\n')))

        fake, calls = _fake({}, {}, ledger='7\n8\n', edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['ledger', 'o/r'], settings)
        cases.append((
            'two ledger issues are refused',
            (rc, out, err),
            (1, '', 'read.py: o/r: 2 open issues carry label repo-ledger; keep one\n')))

        malformed = []
        for ledger in ('x\n', '0\n'):
            fake, calls = _fake({}, {}, ledger=ledger, edits=(_edits(),))
            rc, out, err, made = _outcome(fake, calls, ['ledger', 'o/r'], settings)
            malformed.append((rc, out, err))
        cases.append((
            'malformed ledger list is refused',
            tuple(malformed),
            ((1, '', 'read.py: o/r: the ledger list is malformed\n'),) * 2))

        fake, calls = _fake({7: _item(7, 'stranger')}, {7: secret_ledger_issue},
                            ledger='7\n', edits=(_edits(),))
        rc, out, err, made = _outcome(fake, calls, ['ledger', 'o/r'], settings)
        cases.append((
            'untrusted ledger issue is refused without a body read',
            (rc, out, err, 'SECRET' in out, any(call[:2] == ('api', '-H') for call in made)),
            (1, 'o/r#7 refused: no acceptance\n', '', False, False)))

        fake, calls = _fake({}, {}, trees=CASE17_TREES, contents=CASE17_CONTENTS)
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        contents = _contents_calls(made)
        trees = _tree_calls(made)
        text = _calls_text(made)
        cases.append((
            'target prints CONTRIBUTING and issue templates',
            (rc, out, err, 'CANARY' in out,
             [call[3] for call in contents if call[2] == f'Accept: {HTML}'],
             [call[3] for call in contents if call[2] == f'Accept: {RAW}'],
             all(call[3].endswith('?ref=HEAD') for call in contents),
             'recursive' in text, 'HEAD:other' in text,
             'HEAD:.github/ISSUE_TEMPLATE/sub' in text,
             'README.md' in text or 'nested.md' in text,
             [call[1] for call in trees]),
            (0, TARGET_OUT, '', False,
             ['repos/o/t/contents/CONTRIBUTING.md?ref=HEAD'],
             ['repos/o/t/contents/docs/CONTRIBUTING.rst?ref=HEAD',
              'repos/o/t/contents/.github/ISSUE_TEMPLATE/work.yml?ref=HEAD'],
             True, False, False, False, False,
             ['repos/o/t/git/trees/HEAD', 'repos/o/t/git/trees/HEAD:docs',
              'repos/o/t/git/trees/HEAD:.github',
              'repos/o/t/git/trees/HEAD:.github/ISSUE_TEMPLATE'])))

        fake, calls = _fake({}, {}, trees={
            ('o/t', 'HEAD'): _tree(('README.md', 'blob')),
            ('o/.github', 'HEAD'): _tree(('README.md', 'blob'))})
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        cases.append((
            'target with no matching files prints a line',
            (rc, out, err, _contents_calls(made)),
            (0, 'o/t no CONTRIBUTING or issue templates\n', '', [])))

        truncated = []
        for trees in (
                {('o/t', 'HEAD'): {'truncated': True,
                                   'tree': [{'path': 'CONTRIBUTING.md', 'type': 'blob'}]}},
                {('o/t', 'HEAD'): _tree(('.github', 'tree')),
                 ('o/t', 'HEAD:.github'): {'truncated': True,
                                           'tree': [{'path': 'ISSUE_TEMPLATE',
                                                     'type': 'tree'}]}}):
            fake, calls = _fake(
                {}, {}, trees=trees,
                contents={('o/t', 'CONTRIBUTING.md'): (None, 'Be kind.\n')})
            rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
            truncated.append((rc, out, err, _contents_calls(made)))
        cases.append((
            'truncated target file list is refused',
            tuple(truncated),
            ((1, '', 'read.py: o/t: the file list is truncated\n', []),) * 2))

        fake, calls = _fake({}, {}, trees={
            ('o/t', 'HEAD'): {'truncated': False,
                              'tree': [{'path': 'CONTRIBUTING.md'}]}})
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        cases.append((
            'malformed target file list is refused',
            (rc, out, err, _contents_calls(made)),
            (1, '', 'read.py: o/t: the file list is malformed\n', [])))

        refused = []
        for argv in ([], ['item', 'o/r'], ['item', 'o/r#0'], ['item', 'o/r#07'],
                     ['ledger', 'o/r/x'], ['target', 'o/t#1'], ['other', 'o/r']):
            fake, calls = _fake({}, {}, edits=(_edits(),))
            rc, out, err, made = _outcome(fake, calls, argv, settings)
            refused.append((rc, out, err, made))
        cases.append((
            'bad usage refused', tuple(refused), ((2, '', USAGE + '\n', ()),) * 7))

        fake, calls = _fake({}, {}, trees=CASE22_TREES, contents=CASE22_CONTENTS)
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        contents = _contents_calls(made)
        trees = _tree_calls(made)
        text = _calls_text(made)
        cases.append((
            'target reads the trees one directory at a time',
            (rc, out, err, 'CANARY' in out, 'recursive' in text, 'HEAD:docs' in text,
             [call[1] for call in trees],
             [(call[2], call[3]) for call in contents]),
            (0, CASE22_OUT, '', False, False, False,
             ['repos/o/t/git/trees/HEAD', 'repos/o/t/git/trees/HEAD:.github',
              'repos/o/t/git/trees/HEAD:.github/ISSUE_TEMPLATE'],
             [(f'Accept: {HTML}', 'repos/o/t/contents/CONTRIBUTING.md?ref=HEAD'),
              (f'Accept: {RAW}',
               'repos/o/t/contents/.github/ISSUE_TEMPLATE/work.yml?ref=HEAD')])))

        fake, calls = _fake({}, {}, trees=CASE23_TREES, contents=CASE23_CONTENTS)
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        contents = _contents_calls(made)
        cases.append((
            'target takes an account\'s default contributing files and templates',
            (rc, out, err, 'CANARY' in out,
             [(call[2], call[3]) for call in contents],
             any(call[3].startswith('repos/o/t/contents/') for call in contents)),
            (0, CASE23_OUT, '', False,
             [(f'Accept: {HTML}', 'repos/o/.github/contents/CONTRIBUTING.md?ref=HEAD'),
              (f'Accept: {HTML}',
               'repos/o/.github/contents/.github/ISSUE_TEMPLATE/bug.md?ref=HEAD')],
             False)))

        fake, calls = _fake({}, {}, trees=CASE24_TREES, contents=CASE24_CONTENTS)
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        contents = [call[3] for call in _contents_calls(made)]
        cases.append((
            'target takes only the missing kind from an account\'s defaults',
            (rc, out, err,
             'repos/o/.github/contents/CONTRIBUTING.md?ref=HEAD' in contents,
             'repos/o/t/contents/CONTRIBUTING.md?ref=HEAD' in contents,
             'repos/o/.github/contents/.github/ISSUE_TEMPLATE/work.yml?ref=HEAD' in contents),
            (0, CASE24_OUT, '', False, True, True)))

        fake, calls = _fake({}, {}, trees={
            ('o/t', 'HEAD'): _tree(('README.md', 'blob'))})
        rc, out, err, made = _outcome(fake, calls, ['target', 'o/t'], settings)
        cases.append((
            'target with no defaults prints a line',
            (rc, out, err, _contents_calls(made),
             ('api', 'repos/o/.github/git/trees/HEAD') in made),
            (0, 'o/t no CONTRIBUTING or issue templates\n', '', [], True)))

        for name, got, want in cases:
            if got != want:
                print(f'read.py selftest: {name}: {got!r}, want {want!r}', file=sys.stderr)
                bad += 1
    finally:
        subprocess.run, subprocess.Popen, os.system = saved
        os.environ.pop(config.ENV, None)
        if previous is not None:
            os.environ[config.ENV] = previous
    if bad:
        return 1
    print(f'read.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
