#!/usr/bin/env python3
"""Say whether the files of a pull request are low-risk, so a cheaper model may review them.

    script/low_risk_review.py --selftest

`refusal` returns None when the files changed by `commit` against `base` in `repository` are
low-risk, and otherwise one line saying why not. `run` is the command the caller passes, `trust.gh`
or a stand-in; this script loads no other script and starts no process.

THE CLASS. A low-risk pull request changes only documents, issue forms, or pins of our own
repositories: a workflow pin that moves one commit of an action of ours, a `Cargo.toml` dependency
line that moves one pin of ours, or a `Cargo.lock` package line that moves one pin of ours. A pin's
commit is looked up in the history of its repository's default branch: GitHub serves a fork's
commit under the parent's name, so without that check a workflow could be pinned to a stranger's
commit.

What is never low-risk: anything outside that list, since it may change code, an interface, a
decision or a contract that code is written against. A page under `docs/`, `notes/` or `design/`
is never low-risk, although many are no contract: a path does not say which. A file in a folder
such as `skills/`, `agents/` or `src/`, or whose path holds `contract`, is never a document. A file
named `AGENTS.md`, `CLAUDE.md` or `SKILL.md` is never low-risk in any folder, an issue form folder
included. A repository of instructions, policy or drafts is never low-risk, and a README that
states a contract is never low-risk. In doubt it is not low-risk: the ruling of
nifeos/agent_workflow#750 sends an uncertain pull request to Claude Opus.

This reads the files alone: `Security: no`, the labels, the author and the base branch are the
caller's. `refusal` lets every exception of `run`, `json` and a missing key through: the caller
must read any exception as not low-risk.

BUGS.
- A page under `docs/`, `notes/` or `design/` is never low-risk, although many are no contract: a
  path does not say which. This holds for a milestone of nifeos/record too, although most of its
  changes are small updates of its status.
- A README at the root can state a contract as well. The repositories known to do so are in
  `CONTRACT_READMES`; a new one has to be added there, and until then its README is low-risk.
- A README in another folder is never low-risk, although many state no contract: several under
  `crates/` of nifeos/nife do.
- `CONTRIBUTING.md` is never low-risk, because it states standing approvals and rules that agents
  follow.
- A README's examples can be compiled as doctests, so a change of a README can change code that a
  test runs. It is still low-risk: the required check `check / tests` runs those tests in the crate
  repositories.
- A pin of ours that only a multi-line table, `pins.toml` or another file holds is not low-risk.
- A pin change that also changes a generated table, `deny.toml` or `dependabot.yml` is not
  low-risk.
- A tag is not resolved: the lock file beside it holds the commit, and a crate without a lock file
  has none to read.
- The commit of a pin can be an older one. The reviewer judges that.

Name: provisional, minted 2026-12-27 (UTC) by lane/750-low-risk-review: for the module
`low_risk_review`, its functions `refusal`, `files_refusal`, `document`, `blocks`, `workflow_pin`,
`manifest_pin` and `lock_pin`, and its constants `OURS`, `FILES`, `NEVER_REPOSITORIES`,
`CONTRACT_READMES`, `NEVER_FOLDERS`, `INSTRUCTION_NAMES`, `DOCUMENT_NAMES`, `FORM`, `WORKFLOW`,
`USES`, `DEPENDENCY`, `SOURCE` and `VERSION`.
"""

import contextlib
import io
import json
import re
import sys

# A repository of ours, as a Cargo source names it.
OURS = r'https://github\.com/(?:nifeos|partsfoundry)/[A-Za-z0-9_-][A-Za-z0-9_.-]*'
# The most files that GitHub's comparison lists; at that number some may be missing.
FILES = 300
# The repositories, in lower case, whose documents are instructions, policy or drafts for others.
NEVER_REPOSITORIES = (
    'nifeos/agent_workflow', 'nifeos/lab', 'partsfoundry/org-policy', 'partsfoundry/outbound')
# The repositories, in lower case, whose README states a contract, a format or a policy that others
# follow.
CONTRACT_READMES = (
    'nifeos/caretaker_start_conventions', 'nifeos/measured_boot', 'nifeos/moho_abi',
    'nifeos/nifefs', 'partsfoundry/byte_glob', 'partsfoundry/crate-workflows',
    'partsfoundry/globally_unique_id_partition_table', 'partsfoundry/intrusive_queue',
    'partsfoundry/line_editor', 'partsfoundry/master_boot_record')
# The folders, in lower case and at any depth, whose Markdown is never low-risk.
NEVER_FOLDERS = frozenset((
    'docs', 'notes', 'design', 'agents', 'skills', 'opencode', 'briefs', 'src', 'script',
    'scripts', 'scaffold', 'scaffold-workspace', 'sample', 'sample-workspace', 'fixtures', 'tests',
    'falsifications', 'vendor', 'patches'))
# The file names, in lower case, that hold instructions for agents: never low-risk in any folder.
INSTRUCTION_NAMES = frozenset(('agents.md', 'claude.md', 'skill.md'))
# The file names, in lower case, that are documents outside those folders. A README has its own
# rule.
DOCUMENT_NAMES = frozenset((
    'changelog.md', 'changes.md', 'security.md', 'code_of_conduct.md'))
FORM = re.compile(r'\.github/ISSUE_TEMPLATE/[^/]+\.(?:yml|yaml|md)'
                  r'|\.github/pull_request_template\.md')
WORKFLOW = re.compile(r'\.github/workflows/[^/]+\.ya?ml')
USES = re.compile(r'(\s*(?:- )?uses: ((?:nifeos|partsfoundry)/[A-Za-z0-9_.-]+)'
                  r'(?:/[A-Za-z0-9_./-]+)?@)'
                  r'([0-9a-f]{40})(?: # [A-Za-z0-9_.-]+)?')
DEPENDENCY = re.compile(r'[A-Za-z0-9_-]+ = \{ [^{}#]*\}')
SOURCE = re.compile(
    r'source = "git\+(' + OURS + r')\?(?:rev|tag)=[A-Za-z0-9_.+-]+#([0-9a-f]{40})"')
VERSION = re.compile(r'version = "[A-Za-z0-9_.+-]+"')
USAGE = 'usage: script/low_risk_review.py --selftest'


def document(repository, path):
    """True when a change of `path` in `repository` is a change of a document or a form."""
    if path.lower().rsplit('/', 1)[-1] in INSTRUCTION_NAMES:
        return False
    if FORM.fullmatch(path):
        return True
    if repository.lower() in NEVER_REPOSITORIES or not path.endswith('.md'):
        return False
    lower = path.lower()
    parts = lower.split('/')
    if any(part in NEVER_FOLDERS or part.startswith('.') for part in parts):
        return False
    if 'contract' in lower:
        return False
    if lower == 'readme.md':
        return repository.lower() not in CONTRACT_READMES
    if parts[-1] in DOCUMENT_NAMES:
        return True
    if len(parts) == 2 and parts[0] == 'changelog.d':
        return True
    return False


def blocks(patch):
    """The runs of changed lines of unified diff `patch`, each `(old, new)`."""
    runs = []
    old, new = [], []

    def flush():
        nonlocal old, new
        if old or new:
            runs.append((old, new))
        old, new = [], []

    for line in patch.split('\n'):
        if line.startswith('-'):
            if new:
                flush()
            old.append(line[1:])
        elif line.startswith('+'):
            new.append(line[1:])
        else:
            flush()
    flush()
    return runs


def workflow_pin(old, new):
    """`(owner/repo, commit)` of the new line when `USES` matches both lines equally, else None."""
    old_match = USES.fullmatch(old)
    new_match = USES.fullmatch(new)
    if old_match is None or new_match is None:
        return None
    if old_match.group(1) != new_match.group(1):
        return None
    return new_match.group(2), new_match.group(3)


def manifest_pin(old, new):
    """`(owner/repo, commit)` of a dependency line whose pin moved, or None."""
    if not DEPENDENCY.fullmatch(old) or not DEPENDENCY.fullmatch(new):
        return None
    git = re.compile(r'\bgit = "' + OURS + r'"')
    if len(git.findall(old)) != 1:
        return None
    version = re.compile(r'\bversion = "[A-Za-z0-9_.+=-]+"')
    pin = re.compile(r'\b(?:rev = "[0-9a-f]{40}"|tag = "[A-Za-z0-9_.+-]+")')
    if len(pin.findall(old)) != 1 or len(pin.findall(new)) != 1:
        return None
    normalized_old = pin.sub('<pin>', version.sub('<version>', old))
    normalized_new = pin.sub('<pin>', version.sub('<version>', new))
    if normalized_old != normalized_new:
        return None
    url = git.search(old).group(0).split('"')[1]
    repository = url.removeprefix('https://github.com/')
    found = pin.search(new).group(0)
    commit = found.split('"')[1] if found.startswith('rev') else None
    return repository, commit


def lock_pin(old, new):
    """`(owner/repo, commit)` of a lock-file run whose source pin moved, or None."""
    if len(old) != len(new) or len(old) not in (1, 2):
        return None
    if len(old) == 2:
        if not VERSION.fullmatch(old[0]) or not VERSION.fullmatch(new[0]):
            return None
    old_source = SOURCE.fullmatch(old[-1])
    new_source = SOURCE.fullmatch(new[-1])
    if old_source is None or new_source is None:
        return None
    if old_source.group(1) != new_source.group(1):
        return None
    repository = new_source.group(1).removeprefix('https://github.com/')
    return repository, new_source.group(2)


def files_refusal(repository, files):
    """`(why, pins)`: why the files are not low-risk, or None, and the pins with a commit."""
    pins = set()
    for file in files:
        path = file['filename']
        before = file.get('previous_filename')
        if document(repository, path) and (not before or document(repository, before)):
            continue
        if file['status'] != 'modified' or before:
            return f'it changes {path}, which is no document, form or pin', pins
        if WORKFLOW.fullmatch(path):
            kind = 'workflow'
        elif path.rsplit('/', 1)[-1] == 'Cargo.toml':
            kind = 'manifest'
        elif path.rsplit('/', 1)[-1] == 'Cargo.lock':
            kind = 'lock'
        else:
            return f'it changes {path}, which is no document, form or pin', pins
        patch = file.get('patch')
        runs = blocks(patch) if patch else []
        if not patch or sum(len(old) + len(new) for old, new in runs) != file['changes']:
            return f'the change of {path} cannot be read whole', pins
        for old, new in runs:
            if kind == 'lock':
                pin = lock_pin(old, new)
                if pin is None:
                    return f'it changes more of {path} than a pin of ours', pins
            else:
                if len(old) != len(new):
                    return f'it changes more of {path} than a pin of ours', pins
                pin = None
                for old_line, new_line in zip(old, new):
                    if kind == 'workflow':
                        pin = workflow_pin(old_line, new_line)
                    else:
                        pin = manifest_pin(old_line, new_line)
                    if pin is None:
                        return f'it changes more of {path} than a pin of ours', pins
                    if pin[1] is not None:
                        pins.add(pin)
                continue
            if pin[1] is not None:
                pins.add(pin)
    return None, pins


def refusal(repository, base, commit, run):
    """None when the files of `commit` against `base` are low-risk, else why."""
    data = json.loads(run('api', f'repos/{repository}/compare/{base}...{commit}'))
    files = data['files']
    if not files:
        return 'it changes no file'
    if len(files) >= FILES:
        return 'it changes more files than one read shows'
    why, pins = files_refusal(repository, files)
    if why is not None:
        return why
    for owner_repo, pinned in sorted(pins):
        status = run('api', f'repos/{owner_repo}/compare/HEAD...{pinned}',
                     '--jq', '.status').strip()
        if status not in ('behind', 'identical'):
            return f'{owner_repo}@{pinned[:12]} is not in the history of its default branch'
    return None


def selftest():
    failures = []
    count = [0]

    def check(label, got, want):
        count[0] += 1
        if got != want:
            failures.append(label)
            print(f'low_risk_review selftest: {label}: got {got}, want {want}', file=sys.stderr)

    def runner(table):
        def run(*args):
            path = args[1]
            if path not in table:
                raise OSError('gh: no')
            return table[path]
        return run

    def answer(repository, files, statuses=(), base='base', commit='head'):
        table = {f'repos/{repository}/compare/{base}...{commit}': json.dumps({'files': files})}
        for owner_repo, pinned, status in statuses:
            table[f'repos/{owner_repo}/compare/HEAD...{pinned}'] = status + '\n'
        return refusal(repository, base, commit, runner(table))

    def raised(action):
        try:
            action()
        except Exception as error:
            return type(error).__name__
        return None

    def plain(path, status='modified', before=None, changes=1):
        entry = {'filename': path, 'status': status, 'changes': changes}
        if before is not None:
            entry['previous_filename'] = before
        return entry

    def patch(*runs):
        lines = []
        for old, new in runs:
            lines += ['-' + line for line in old]
            lines += ['+' + line for line in new]
        return '@@ -1 +1 @@\n' + '\n'.join(lines) + '\n'

    def changed(path, *runs, status='modified', before=None, changes=None):
        if changes is None:
            changes = sum(len(old) + len(new) for old, new in runs)
        entry = {'filename': path, 'status': status, 'changes': changes, 'patch': patch(*runs)}
        if before is not None:
            entry['previous_filename'] = before
        return entry

    def refused(path):
        return f'it changes {path}, which is no document, form or pin'

    for path in ('README.md', 'SECURITY.md', 'crates/a/CHANGELOG.md',
                 'changelog.d/1-x.md', '.github/ISSUE_TEMPLATE/work.yml'):
        check(f'document accepted nifeos/ext4:{path}',
              answer('nifeos/ext4', [plain(path)]), None)
    check('document added CHANGELOG.md',
          answer('nifeos/ext4', [plain('CHANGELOG.md', status='added')]), None)
    check('document removed changelog.d/1-old.md',
          answer('nifeos/ext4', [plain('changelog.d/1-old.md', status='removed')]), None)
    check('document renamed changelog.d/2-a.md to changelog.d/2-b.md',
          answer('nifeos/ext4', [plain('changelog.d/2-b.md', status='renamed',
                                      before='changelog.d/2-a.md')]), None)
    check('rename out of skills/ refused naming new path',
          answer('nifeos/ext4', [plain('changelog.d/x.md', status='renamed',
                                      before='skills/x/SKILL.md')]),
          refused('changelog.d/x.md'))
    check('rename into skills/ refused naming new path',
          answer('nifeos/ext4', [plain('skills/x/SKILL.md', status='renamed',
                                      before='changelog.d/x.md')]),
          refused('skills/x/SKILL.md'))
    for path in ('AGENTS.md', 'CLAUDE.md', 'format.md', 'docs/README.md',
                 'docs/stranger-test.md', 'notes/skills/x/SKILL.md', 'agents/README.md',
                 '.claude/README.md', 'briefs/README.md', 'src/README.md',
                 'crates/a_contract/README.md', 'scaffold/README.md', 'changelog.d/a/x.md'):
        check(f'not a document nifeos/ext4:{path}',
              answer('nifeos/ext4', [plain(path)]), refused(path))
    for repository, path in (('nifeos/nifefs', 'docs/format.md'),
                             ('nifeos/moho_abi', 'docs/trap.md'),
                             ('nifeos/record', 'notes/abi.md')):
        check(f'not a document {repository}:{path}',
              answer(repository, [plain(path)]), refused(path))
    check('nifeos/record README.md accepted',
          answer('nifeos/record', [plain('README.md')]), None)
    for path in ('notes/std/net.md', 'notes/README.md', 'design/decisions/0001-x.md',
                 'design/roadmap/README.md', 'design/naming.md'):
        check(f'not a document nifeos/record:{path}',
              answer('nifeos/record', [plain(path)]), refused(path))
    contract_readmes = (
        'nifeos/caretaker_start_conventions', 'nifeos/measured_boot', 'nifeos/moho_abi',
        'nifeos/nifefs', 'partsfoundry/byte_glob', 'partsfoundry/crate-workflows',
        'partsfoundry/globally_unique_id_partition_table', 'partsfoundry/intrusive_queue',
        'partsfoundry/line_editor', 'partsfoundry/master_boot_record')
    for repository in contract_readmes:
        check(f'contract README refused:{repository}',
              answer(repository, [plain('README.md')]), refused('README.md'))
    check('contract README refused:PartsFoundry/Line_Editor',
          answer('PartsFoundry/Line_Editor', [plain('README.md')]), refused('README.md'))
    check('nifeos/moho_abi changelog.d/1-x.md accepted',
          answer('nifeos/moho_abi', [plain('changelog.d/1-x.md')]), None)
    for repository, path in (('nifeos/ext4', 'CONTRIBUTING.md'),
                             ('nifeos/ext4', 'crates/a/README.md'),
                             ('nifeos/ext4', 'fuzz/README.md'),
                             ('nifeos/nife', 'crates/boot_ladder/README.md')):
        check(f'README outside root refused {repository}:{path}',
              answer(repository, [plain(path)]), refused(path))
    check('nifeos/agent_workflow README.md refused',
          answer('nifeos/agent_workflow', [plain('README.md')]), refused('README.md'))
    check('nifeos/agent_workflow issue form accepted',
          answer('nifeos/agent_workflow', [plain('.github/ISSUE_TEMPLATE/work.yml')]), None)
    for repository in ('NifeOS/Agent_Workflow', 'nifeos/lab'):
        check(f'README refused in never repository:{repository}',
              answer(repository, [plain('README.md')]), refused('README.md'))
    for path in ('agents/CHANGELOG.md', 'skills/x/SECURITY.md', 'docs/CHANGELOG.md',
                 'src/CHANGELOG.md', '.claude/CHANGELOG.md', 'crates/a_contract/CHANGELOG.md'):
        check(f'never folder document refused:{path}',
              answer('nifeos/ext4', [plain(path)]), refused(path))
    for repository, path in (('nifeos/ext4', 'changelog.d/AGENTS.md'),
                             ('nifeos/ext4', 'changelog.d/CLAUDE.md'),
                             ('nifeos/ext4', 'changelog.d/SKILL.md'),
                             ('nifeos/ext4', '.github/ISSUE_TEMPLATE/AGENTS.md'),
                             ('nifeos/ext4', '.github/ISSUE_TEMPLATE/CLAUDE.md'),
                             ('nifeos/agent_workflow',
                              '.github/ISSUE_TEMPLATE/CLAUDE.md')):
        check(f'instruction file refused:{repository}:{path}',
              answer(repository, [plain(path)]), refused(path))

    hold_path = '.github/workflows/hold.yml'
    hold_old = ('    uses: partsfoundry/crate-workflows/.github/workflows/hold.yml@'
                '17ebcb54a2e5753b2d88722a54f73d792afe1f85 # v35')
    hold_new = ('    uses: partsfoundry/crate-workflows/.github/workflows/hold.yml@'
                '894ab0b3168d3c16732504d09461661967a17da0 # v36')
    hold_commit = '894ab0b3168d3c16732504d09461661967a17da0'
    hold_statuses = (('partsfoundry/crate-workflows', hold_commit, 'identical'),)
    more_hold = f'it changes more of {hold_path} than a pin of ours'
    check('workflow pin moves from v35 to v36',
          answer('nifeos/ext4', [changed(hold_path, ([hold_old], [hold_new]))],
                 statuses=hold_statuses), None)
    check('workflow with another changed run refused',
          answer('nifeos/ext4', [changed(hold_path, ([hold_old], [hold_new]),
                                         (['  contents: read'], ['  contents: write']))],
                 statuses=hold_statuses), more_hold)
    check('workflow with a changed with: line in the same run refused',
          answer('nifeos/ext4', [changed(hold_path, (
              [hold_old, '      with: { ref: a }'],
              [hold_new, '      with: { ref: b }']))], statuses=hold_statuses), more_hold)
    other_workflow = ('    uses: partsfoundry/crate-workflows/.github/workflows/other.yml@'
                      '894ab0b3168d3c16732504d09461661967a17da0 # v36')
    check('workflow pin with changed workflow path refused',
          answer('nifeos/ext4', [changed(hold_path, ([hold_old], [other_workflow]))],
                 statuses=hold_statuses), more_hold)
    checkout_old = '    uses: actions/checkout@1111111111111111111111111111111111111111 # v4'
    checkout_new = '    uses: actions/checkout@2222222222222222222222222222222222222222 # v5'
    check('workflow pin of actions/checkout refused',
          answer('nifeos/ext4', [changed(hold_path, ([checkout_old], [checkout_new]))]),
          more_hold)
    tag_workflow = ('    uses: partsfoundry/crate-workflows/.github/workflows/hold.yml@v36')
    check('workflow pin with tag in place of commit refused',
          answer('nifeos/ext4', [changed(hold_path, ([hold_old], [tag_workflow]))]),
          more_hold)
    hold_cr = hold_new + '\r    permissions: write-all'
    check('workflow pin with carriage return in new line refused',
          answer('nifeos/ext4', [changed(hold_path, ([hold_old], [hold_cr]))],
                 statuses=hold_statuses), more_hold)

    old_rev = '9151e33b5d5a9dcc4f550cc215cfbbae8b710afc'
    new_rev = 'a48dd443513375ebfe03098032bb13c4cc964dec'
    moho_url = 'git = "https://github.com/nifeos/moho_abi"'
    dep_old = ('moho_abi = { version = "0.1.0-pre.2", '
               f'{moho_url}, rev = "{old_rev}" }}')
    dep_new = ('moho_abi = { version = "0.1.0-pre.4", '
               f'{moho_url}, rev = "{new_rev}" }}')
    dep_tag = ('moho_abi = { version = "0.1.0-pre.4", '
               f'{moho_url}, tag = "v0.1.0-pre.4" }}')
    lock_old_version = 'version = "0.1.0-pre.2"'
    lock_new_version = 'version = "0.1.0-pre.4"'
    lock_old_source = (f'source = "git+https://github.com/nifeos/moho_abi?rev='
                       f'{old_rev}#{old_rev}"')
    lock_new_source = (f'source = "git+https://github.com/nifeos/moho_abi?rev='
                       f'{new_rev}#{new_rev}"')
    lock_tag_source = (f'source = "git+https://github.com/nifeos/moho_abi?tag='
                       f'v0.1.0-pre.4#{new_rev}"')
    moho_statuses = (('nifeos/moho_abi', new_rev, 'identical'),)
    more_cargo = 'it changes more of Cargo.toml than a pin of ours'
    more_lock = 'it changes more of Cargo.lock than a pin of ours'
    dep_ff = dep_new + '\f evil = 1'
    check('Cargo.toml pin with form feed in new line refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([dep_old], [dep_ff]))],
                 statuses=moho_statuses), more_cargo)
    check('Cargo.toml and Cargo.lock pin with new rev and version',
          answer('nifeos/ext4', [
              changed('Cargo.toml', ([dep_old], [dep_new])),
              changed('Cargo.lock', ([lock_old_version, lock_old_source],
                                     [lock_new_version, lock_new_source]))],
              statuses=(('nifeos/moho_abi', new_rev, 'behind'),)), None)
    tag_files = [
        changed('Cargo.toml', ([dep_old], [dep_tag])),
        changed('Cargo.lock', ([lock_old_version, lock_old_source],
                               [lock_new_version, lock_tag_source]))]
    check('Cargo.toml and Cargo.lock pin moved from rev to tag',
          answer('nifeos/ext4', tag_files, statuses=moho_statuses), None)
    check('Cargo.toml and Cargo.lock pin moved to tag with lock commit diverged refused',
          answer('nifeos/ext4', tag_files,
                 statuses=(('nifeos/moho_abi', new_rev, 'diverged'),)),
          f'nifeos/moho_abi@{new_rev[:12]} is not in the history of its default branch')
    lock_nifefs_new = lock_new_source.replace('nifeos/moho_abi', 'nifeos/nifefs')
    check('Cargo.lock source moves from nifeos/moho_abi to nifeos/nifefs refused',
          answer('nifeos/ext4',
                 [changed('Cargo.lock', ([lock_old_source], [lock_nifefs_new]))],
                 statuses=(('nifeos/nifefs', new_rev, 'identical'),)),
          more_lock)
    check('Cargo.lock run of two lines with a renamed package over a source move refused',
          answer('nifeos/ext4',
                 [changed('Cargo.lock', (
                     ['name = "a"', lock_old_source],
                     ['name = "b"', lock_new_source]))],
                 statuses=moho_statuses),
          more_lock)
    check('pins with a changed src/lib.rs refused naming src/lib.rs',
          answer('nifeos/ext4', [
              changed('Cargo.toml', ([dep_old], [dep_new])),
              changed('Cargo.lock', ([lock_old_version, lock_old_source],
                                     [lock_new_version, lock_new_source])),
              plain('src/lib.rs')], statuses=moho_statuses), refused('src/lib.rs'))
    feature_old = ('moho_abi = { version = "0.1.0-pre.2", '
                   f'{moho_url}, rev = "{old_rev}", features = ["a"] }}')
    feature_new = ('moho_abi = { version = "0.1.0-pre.4", '
                   f'{moho_url}, rev = "{new_rev}", features = ["b"] }}')
    check('Cargo.toml changed feature beside rev refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([feature_old], [feature_new]))],
                 statuses=moho_statuses), more_cargo)
    comment_old = '# `no_std` and dependency-free.'
    comment_new = ('# `no_std`; it brings in `memory_address_kinds` and '
                   '`domain_name_stub_resolver`.')
    check('Cargo.toml changed comment line refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([comment_old], [comment_new]))],
                 statuses=moho_statuses), more_cargo)
    added_dep = ('new_dep = { version = "1.0.0", '
                 'git = "https://github.com/nifeos/other", '
                 'rev = "0000000000000000000000000000000000000001" }')
    check('Cargo.toml new dependency line refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([], [added_dep]))],
                 statuses=moho_statuses), more_cargo)
    outside_old = ('other = { version = "1.0.0", git = "https://github.com/other/repo", '
                   'rev = "0000000000000000000000000000000000000001" }')
    outside_new = ('other = { version = "1.0.0", git = "https://github.com/other/repo", '
                   'rev = "0000000000000000000000000000000000000002" }')
    check('Cargo.toml repository outside ours refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([outside_old], [outside_new]))],
                 statuses=moho_statuses), more_cargo)
    comment_after_old = outside_old + ' # ' + moho_url
    comment_after_new = (outside_new + ' # ' + moho_url)
    check('Cargo.toml ours only in comment after another repository refused',
          answer('nifeos/ext4', [changed('Cargo.toml',
                                         ([comment_after_old], [comment_after_new]))],
                 statuses=moho_statuses), more_cargo)
    registry_old = 'serde = { version = "1.0.1" }'
    registry_new = 'serde = { version = "1.0.2" }'
    check('Cargo.toml registry version refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([registry_old], [registry_new]))],
                 statuses=moho_statuses), more_cargo)
    package_old = 'version = "0.1.0-pre.2"'
    package_new = 'version = "0.1.0-pre.4"'
    check('Cargo.toml package own version refused',
          answer('nifeos/ext4', [changed('Cargo.toml', ([package_old], [package_new]))],
                 statuses=moho_statuses), more_cargo)

    checksum_old = 'checksum = "4e7648175b45a9a48536d676f68d918270699102aa8dab5496df06904c914600"'
    checksum_new = 'checksum = "cf8baf1c55e62ffcace7a9f06f4bd9cd3f0c4beb022d3b367256b91b87513d98"'
    check('Cargo.lock changed checksum refused',
          answer('nifeos/ext4', [changed('Cargo.lock', ([checksum_old], [checksum_new]))],
                 statuses=moho_statuses), more_lock)
    check('Cargo.lock new package refused',
          answer('nifeos/ext4', [changed('Cargo.lock', (
              [], ['[[package]]', 'name = "new"', 'version = "1.0.0"']))],
              statuses=moho_statuses), more_lock)
    other_source = (f'source = "git+https://github.com/other/repo?rev='
                    f'{new_rev}#{new_rev}"')
    check('Cargo.lock another repository in new source refused',
          answer('nifeos/ext4', [changed('Cargo.lock', (
              [lock_old_source], [other_source]))], statuses=moho_statuses), more_lock)
    check('Cargo.toml added refused',
          answer('nifeos/ext4', [plain('Cargo.toml', status='added')]),
          refused('Cargo.toml'))
    check('Cargo.toml renamed refused',
          answer('nifeos/ext4', [plain('Cargo.toml', status='renamed',
                                      before='old/Cargo.toml')]), refused('Cargo.toml'))
    check('Cargo.toml with no patch refused as unreadable',
          answer('nifeos/ext4', [plain('Cargo.toml')]),
          'the change of Cargo.toml cannot be read whole')
    check('Cargo.toml changes one more than patch shows refused as unreadable',
          answer('nifeos/ext4', [changed('Cargo.toml', ([dep_old], [dep_new]), changes=3)],
                 statuses=moho_statuses), 'the change of Cargo.toml cannot be read whole')

    not_on_branch = (f'partsfoundry/crate-workflows@{hold_commit[:12]} '
                     'is not in the history of its default branch')
    for status, want in (('diverged', not_on_branch), ('ahead', not_on_branch),
                         ('identical', None)):
        check(f'pin comparison status {status}',
              answer('nifeos/ext4', [changed(hold_path, ([hold_old], [hold_new]))],
                     statuses=(('partsfoundry/crate-workflows', hold_commit, status),)),
              want)
    check('no files refused', answer('nifeos/ext4', []), 'it changes no file')
    check('300 files refused',
          answer('nifeos/ext4', [plain(f'changelog.d/{n}-x.md') for n in range(300)]),
          'it changes more files than one read shows')
    check('299 changelog documents pass',
          answer('nifeos/ext4', [plain(f'changelog.d/{n}-x.md') for n in range(299)]), None)
    two_commits = {
        'repos/nifeos/ext4/compare/base...first': json.dumps(
            {'files': [plain('README.md')]}),
        'repos/nifeos/ext4/compare/base...second': json.dumps(
            {'files': [plain('README.md'), plain('src/lib.rs')]}),
    }
    two_runs = runner(two_commits)
    check('two commits: documents alone pass',
          refusal('nifeos/ext4', 'base', 'first', two_runs), None)
    check('two commits: push adding src/lib.rs refused naming src/lib.rs',
          refusal('nifeos/ext4', 'base', 'second', two_runs), refused('src/lib.rs'))
    check('comparison cannot be read raises OSError',
          raised(lambda: refusal('nifeos/ext4', 'base', 'head', runner({}))), 'OSError')
    no_files_table = {'repos/nifeos/ext4/compare/base...head': json.dumps({})}
    check('comparison answer with no files raises KeyError',
          raised(lambda: refusal('nifeos/ext4', 'base', 'head', runner(no_files_table))),
          'KeyError')
    pin_table = {
        'repos/nifeos/ext4/compare/base...head': json.dumps(
            {'files': [changed(hold_path, ([hold_old], [hold_new]))]})}
    check('comparison of a pin cannot be read raises OSError',
          raised(lambda: refusal('nifeos/ext4', 'base', 'head', runner(pin_table))), 'OSError')

    def run_main(args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(['low_risk_review.py', *args])
        return code, out.getvalue(), err.getvalue()

    check('main with no argument prints usage and exits 2',
          run_main(()), (2, '', USAGE + '\n'))
    check('main with --selftest x prints usage and exits 2',
          run_main(('--selftest', 'x')), (2, '', USAGE + '\n'))

    if failures:
        return 1
    print(f'low_risk_review selftest: {count[0]} cases pass')
    return 0


def main(argv):
    if argv[1:] == ['--selftest']:
        return selftest()
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
