"""The one line of the directions file that a pass acts on: which issues go first.

`script/orchestrator_pass.py` calls this module; it is not a command. The executive writes
`directions.md` beside the host's policy file, as prose for the orchestrator's session. A program
must not pick issues out of prose, so a pass acts on one line, in one form, and on nothing else:

    Issues first: <owner>/<repo>#<N> <owner>/<repo>#<N>

The line stands at the start of a line, once, with one space between references and at most
`ISSUES_MAX` of them.

TRUST. The file is trusted as the policy file beside it is: whoever can write one can write the
other, which already decides the slots, the starts and the skipped repositories. A pass checks the
owner and mode of neither. The only values that leave the file are repository names, which a pass
compares with the repositories that have a ledger, and issue numbers. No prose of the file reaches
a brief or a log.

THE REFUSALS. A line that is meant as the order and is not in the form, two such lines, too many
references, a file over `SIZE_MAX`, one that is not UTF-8, one that is not a regular file and one
that cannot be read give no issue and a reason, which holds fixed words and line numbers and never
text of the file. An absent file, or one with no such line, gives neither.

BUGS. A line inside a code fence counts as any other. A line under another name, such as
`First issues:`, is prose and is not reported. An issue that has closed keeps its repository's
place until the line drops it.

Name: provisional, this module, its constants and `first_issues`, minted 2026-12-25 (UTC) in
nifeos/agent_workflow#502.
"""

import os
import re
import stat

FILE_NAME = 'directions.md'
ISSUES_MAX = 20
# in bytes
SIZE_MAX = 256 * 1024

PREFIX = 'Issues first: '
REFERENCE = r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+#[1-9][0-9]{0,8}'
ORDER_LINE = re.compile(f'{PREFIX}{REFERENCE}(?: {REFERENCE})*')
# a line that is meant as the order, so that a slip is reported and not silently without effect
LOOKS_LIKE = re.compile(r'\ufeff?[\s0-9>*_`#+\-.()\[\]"\']*issues?\s+first[ *_`]*:',
                        re.IGNORECASE)


def first_issues(path):
    """`(issues, problem)` for the file at `path`. `issues` is a list of `(<owner>/<repo> in lower
    case, <number>)` in the line's order, each once. `problem` is None or why the file was ignored,
    and `issues` is empty with every problem."""
    try:
        # O_NONBLOCK, so that a pipe at the path does not block the open
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return [], None
    except OSError as err:
        return [], f'cannot read: {err.strerror}'
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return [], 'not a regular file'
        with os.fdopen(fd, 'rb', closefd=False) as f:
            data = f.read(SIZE_MAX + 1)
    except OSError as err:
        return [], f'cannot read: {err.strerror}'
    finally:
        os.close(fd)
    if len(data) > SIZE_MAX:
        return [], f'over {SIZE_MAX // 1024} KiB'
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return [], 'not UTF-8'
    found = [(number, line) for number, line in enumerate(text.split('\n'), 1)
             if LOOKS_LIKE.match(line)]
    if not found:
        return [], None
    if len(found) > 1:
        return [], f'lines {found[0][0]} and {found[1][0]} both give an order'
    number, line = found[0]
    if not ORDER_LINE.fullmatch(line):
        return [], f'line {number} is not in the form "{PREFIX}<owner>/<repo>#<N> ..."'
    references = line[len(PREFIX):].split(' ')
    if len(references) > ISSUES_MAX:
        return [], f'line {number} names over {ISSUES_MAX} issues'
    issues = []
    for reference in references:
        repository, _, issue = reference.partition('#')
        issues.append((repository.lower(), int(issue)))
    return list(dict.fromkeys(issues)), None
