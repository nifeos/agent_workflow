"""What a pass reads that the executive writes: the order of issues, and text for owner seats.

`script/orchestrator_pass.py` calls this module; it is not a command. The executive writes
`directions.md` beside the host's policy file, as prose for the orchestrator's session. A program
must not pick issues out of prose, so a pass acts on one line, in one form, and on nothing else:

    Issues first: <owner>/<repo>#<N> <owner>/<repo>#<N>

The line stands at the start of a line, once, with one space between references and at most
`ISSUES_MAX` of them.

The second kind of file is in the folder `seat-briefs/` beside the host's policy file: `all.md`,
for every owner seat, and `<owner>--<repository>.md`, spelled as GitHub spells both, for the seats
of one repository. A pass copies their text, `all.md` first, to the end of the brief of each owner
that it seats, and acts on none of it.

TRUST. The file is trusted as the policy file beside it is: whoever can write one can write the
other, which already decides the slots, the starts and the skipped repositories. A pass checks the
owner and mode of neither. The only values that leave the file are repository names, which a pass
compares with the active repositories of both organizations, and issue numbers. No prose of the file reaches
a brief or a log. The text of the files of `seat-briefs/`, unlike that of `directions.md`, does
reach a brief, whole: whoever can write them can write the policy file beside them. No text of
theirs reaches a log.

THE REFUSALS. A line that is meant as the order and is not in the form, two such lines, too many
references, a file over `SIZE_MAX`, one that is not UTF-8, one that is not a regular file and one
that cannot be read give no issue and a reason, which holds fixed words and line numbers and never
text of the file. An absent file, or one with no such line, gives neither. A file of `seat-briefs/`
over `SEAT_SIZE_MAX`, one that holds a NUL character, and one that is refused for any reason above
but the form of a line, gives no text and a reason. It does not stop the other file from being used.

BUGS. A line inside a code fence counts as any other. A line under another name, such as
`First issues:`, is prose and is not reported. So is a line without its colon, such as `Issues first
<owner>/<repo>#<N>`: a dry run without `directions-ignored` does not show that each line was read.
An issue that has closed keeps its repository's place until the line drops it. A file of
`seat-briefs/` with a misspelled name has no effect and is not reported: the names in the line of
the pass show which files were used.

Name: provisional, this module, its constants and `first_issues`, minted 2026-12-25 (UTC) in
nifeos/agent_workflow#502; `read_text`, `seat_texts`, `SEAT_FOLDER`, `SEAT_FILE_ALL`,
`SEAT_SIZE_MAX` and the folder `seat-briefs/` with `all.md` and `<owner>--<repository>.md`,
provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#388.
"""

import os
import re
import stat

FILE_NAME = 'directions.md'
ISSUES_MAX = 20
# in bytes
SIZE_MAX = 256 * 1024
SEAT_FOLDER = 'seat-briefs'
SEAT_FILE_ALL = 'all.md'
# in bytes
SEAT_SIZE_MAX = 16 * 1024

PREFIX = 'Issues first: '
REFERENCE = r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+#[1-9][0-9]{0,8}'
ORDER_LINE = re.compile(f'{PREFIX}{REFERENCE}(?: {REFERENCE})*')
# a line that is meant as the order, so that a slip is reported and not silently without effect
LOOKS_LIKE = re.compile(r'\ufeff?[\s0-9>*_`#+\-.()\[\]"\']*issues?\s+first[ *_`]*:',
                        re.IGNORECASE)


def read_text(path, size_max):
    """`(text, problem)` for the file at `path`: `(None, None)` when it is absent, and `(None,
    <why>)` when it is refused, which includes a file of over `size_max` bytes."""
    try:
        # O_NONBLOCK, so that a pipe at the path does not block the open
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return None, None
    except OSError as err:
        return None, f'cannot read: {err.strerror}'
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, 'not a regular file'
        with os.fdopen(fd, 'rb', closefd=False) as f:
            data = f.read(size_max + 1)
    except OSError as err:
        return None, f'cannot read: {err.strerror}'
    finally:
        os.close(fd)
    if len(data) > size_max:
        return None, f'over {size_max // 1024} KiB'
    try:
        return data.decode('utf-8'), None
    except UnicodeDecodeError:
        return None, 'not UTF-8'


def seat_texts(folder, repository):
    """`(texts, problems)` for the seat of `repository`, from `seat-briefs/` in `folder`. `texts`
    is a list of `(<file name>, <text without white space at either end>)`, `all.md` first, and
    `problems` a list of `(<file name>, <why>)`. A file of only white space is in neither."""
    texts, problems = [], []
    for name in (SEAT_FILE_ALL, repository.replace('/', '--') + '.md'):
        text, problem = read_text(os.path.join(folder, SEAT_FOLDER, name), SEAT_SIZE_MAX)
        # the launcher passes the brief as an argument, which can hold no NUL
        if text is not None and '\0' in text:
            text, problem = None, 'holds a NUL character'
        if problem is not None:
            problems.append((name, problem))
        elif text is not None and text.strip():
            texts.append((name, text.strip()))
    return texts, problems


def first_issues(path):
    """`(issues, problem)` for the file at `path`. `issues` is a list of `(<owner>/<repo> in lower
    case, <number>)` in the line's order, each once. `problem` is None or why the file was ignored,
    and `issues` is empty with every problem."""
    text, problem = read_text(path, SIZE_MAX)
    if text is None:
        return [], problem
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
