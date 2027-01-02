"""What a pass asks on a pull request when it cannot start the Claude senior of a lane, Sonnet or
Opus, and on an issue when it cannot start the ordinary engineer of it.

`script/orchestrator_sonnets.py` and `script/orchestrator_opus_issues.py` call this module; it is
not a command. It loads nothing: the caller passes the modules that a function reads.

THE ASKS. A lane whose Claude senior, Sonnet or Opus, is due, and that only a person or another
agent can move, gets one `Ask:` comment and, when it fails the two-way test, the label
`needs-architect`, so that the reason is on the pull request and not only in `pass.log`. A
non-architect ask adds no label; its `Ask:` comment holds the pull request. There are two kinds of
due lane: a Sonnet lane, one with a `STOP sonnet-fallback`, and an Opus lane, a security lane after
an answered plan or final review, the end of its junior or the end of a named wait. The comment
holds the lane by rule 10 of `script/sonnet_fallback.py`, and `ruling.py asks` finds it.

An ask can also be on an issue: an open issue whose ordinary engineer a pass cannot start
(`script/orchestrator_opus_issues.py`). That is the third kind, `issue`, and its event is
`label <time>`, the time the ready label was last set by a trusted account. On an issue the comment
holds nothing: the `Waits for:` line `Waits for: a ruling on this issue's ask; the repository owner
looks again after it is ruled` holds it, added to the body when its author is trusted, and where
that line was refused, the count of runs or of refused starts since the ready label was set.

What is published: the constants of this file, the event, and nothing else. No message of the
launcher, no path and no text of the pull request, save that the event of an ended wait names its
items, which are taken from the lines of the lane. The list of causes, CAUSES, is closed. The write
goes through the `gh` login of the host, with which a pass already writes owner lines and hold
issues.

The bounds. A pass posts at most ASKS comments; an ask that fails the two-way test also asks for
the label `needs-architect`, and the pass then removes `architect-ruled`. A failed label write
fails the pass: no second comment is posted, and a label that was not set stays missing until a
person adds it. A lane gets at most one ask for one cause of
one event, and none while an ask there has no ruling, so each further ask needs a ruling by a
trusted author first. After an ask about a cause in SECURITY a lane gets no other ask about its
Sonnet senior. Posting an ask never removes or repeats `needs-architect` or `needs-owner`;
`Round.architect_asks` (`script/orchestrator_pass.py`, "THE ASK LABELS") can put `needs-architect`
back.

GitHub is the memory of an ask. The comment carries its cause and its event on lines of their own,
and `asked` reads them, so that a pass that dies after the post, a lost `pass.json`, a dropped entry
and a second host do not ask twice. The entry of a lane keeps `asked`, the cause, only to withhold a
post: a host whose login is not trusted does not see its own ask. An ask about the one kind of
senior does not count for the other.

BUGS. An ask older than the last 100 comments is not seen, but then neither is the STOP before it,
unless a newer STOP was posted. Two hosts that ask in the same seconds both post. An answer of
GitHub that is lost after the comment was made is counted as failed, and the next try finds the ask,
unless the login of the host is not trusted, and then it posts it again. A pass that dies after the
comment and before the save asks a second time when the login of the host is not trusted. A junior
whose launcher died twice gives one event, `junior <session> None`, both times, so a cause that was
asked about and ruled after the first is not asked about after the second. A lane that is due while
the host has no free slot is asked about only once one is free. `worktree`, `runs` and `starts` are
what one host sees, and the ask holds the lane on every host, so a host that lost its worktree stops
another that has one until the ask is ruled. An outage of GitHub, or another passing refusal, that
lasts over three tries, which is two hours or more, asks too. RUNS, FULL and REFUSED repeat the
wording of `script/opencode_junior`, and no test compares them, so a change there must change them
here. The prefix `Claude Code login is held ` repeats `hold_refusal` of `script/claude_login.py`,
and no test compares it either. The count of refused starts and the cause of an entry do not name
the kind of senior, so a
Sonnet lane that gets the label `security` with no new event keeps them. Another edit between the
fresh read of an issue's body and the write of the `Waits for:` line is overwritten. A
`Waits for:` line appended to a body whose code fence is unclosed falls inside the fence and holds
nothing.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#526: this module, `ASKS`,
`SONNET_ASK`, `REFUSED`, `CAUSES`, `SECURITY`, `RUNS`, `REASONS`, `EVENT`, `cause_of`, `event_of`,
`sonnet_text`, `asked`, `post` and the words `asked`, `ask-failed` and
`ask-cap`. Provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495: `OPUS_ASK`,
`ASKED_BY`, `NAMES`, `FULL`, `CLOSE`, `CLEAR`, `cause_text`, `plain`, `passes_by`, `opus_text`,
`text_of` and the cause `list`. Provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495:
`ISSUE_ASK`, `issue_text`, the kind `issue` and the event `label <time>`. Provisional, minted
2026-12-24 (UTC) in nifeos/agent_workflow#613: `STANDING_LINE`. Provisional, minted 2026-12-26
(UTC) in nifeos/agent_workflow#544: the event `wait <items> <time>`. `HOLDS` is removed
2026-12-30 (UTC) in nifeos/agent_workflow#1036. The issue ask's `ISSUE_ASK`, `NAMES` for
`issue`, `ISSUE_CAUSES`, `cause_text` for `issue` and `issue_text` are provisional, minted
2026-12-29 (UTC) in nifeos/agent_workflow#943. `FAILS` and `architect_ask` are provisional, minted
2026-12-30 (UTC) in nifeos/agent_workflow#948. `ASK_WAIT` and `ASK_WAIT_LINE` are provisional,
minted 2027-01-02 (UTC) in nifeos/agent_workflow#821.
"""

import json
import re

# the comments that one pass posts at most
ASKS = 3
SONNET_ASK = ('Ask: how does this lane go on, since an unattended pass cannot start its Claude '
              'Sonnet senior?')
OPUS_ASK = ('Ask: how does this lane go on, since an unattended pass cannot start its Claude '
            'Opus senior?')
ISSUE_ASK = ('Ask: how does this issue go on, since an unattended pass cannot start its ordinary '
             'engineer?')
ASKED_BY = {'sonnet': SONNET_ASK, 'opus': OPUS_ASK, 'issue': ISSUE_ASK}
NAMES = {'sonnet': 'Sonnet', 'opus': 'Opus', 'issue': 'ordinary'}
REFUSED = ('sonnet senior refused: ', 'opus senior refused: ',
           'senior-fallback senior refused: ')
# per key the published text, where `{name}` stands for that of NAMES
CAUSES = {
    'worktree': 'the host that runs the pass has no worktree of the lane',
    'runs': 'two {name} seniors ended without moving the lane',
    'starts': 'the launcher refused three starts of the {name} senior; the log of the pass on '
              'its host has the reasons',
    'list': 'the pull request has more labels, files or closing issues than one read shows, so '
            'the launcher cannot prove the start',
    'class-line': 'the body has no `Security: no` line that `script/senior_model` accepts; the '
                  'log of the pass on its host quotes a line that it refuses',
    'security-label': 'the pull request, or an issue that it closes, carries the `security` label',
    'security-issue': 'the issue of the lane is one that the security test lists',
    'security-file': 'the lane changes a file that the security test lists',
    'security-body': 'the body says `Security: yes`',
}
ISSUE_CAUSES = {
    'runs': 'two ordinary engineers ended without moving the issue',
    'starts': 'the launcher refused three starts of the ordinary engineer; the log of the pass on '
              'its host has the reasons',
}
SECURITY = ('security-label', 'security-issue', 'security-file', 'security-body')
FAILS = re.compile(
    r'^Fails the two-way test:[ \t]*(one-way door|security and trust|money|outward step'
    r'|public name|standing approval|calef acts)[;:.,][ \t]+\S', re.M | re.I)
# how a refusal begins that says the lane moves (RUNS), and one that says the host is full (FULL)
RUNS = ('a senior already runs or waits on ', 'a Sonnet senior already runs on ',
        'a Claude senior already runs on ')
FULL = re.compile(r'[0-9]+ Claude Code seniors run and this host allows ')
# how a reason of `security_refusal` in `script/senior_model` begins, and its key
REASONS = (
    ('it carries the security label', 'security-label'),
    ('its issue is ', 'security-issue'),
    ('it changes ', 'security-file'),
    ('its body says Security: yes', 'security-body'),
    ('its body has no Security: no line', 'class-line'),
    ('it has more ', 'list'),
)
# `None` stands where the state of a junior whose launcher died keeps no end time
EVENT = re.compile(r'stop [0-9TZ:-]+|(?:plan|final)-review https://github\.com/[\w./#-]+'
                   r'|junior ses_[0-9a-f]{26} (?:[0-9TZ:-]+|None)|label [0-9TZ:-]+'
                   r'|wait (?:[a-z0-9-]+/[a-z0-9._-]+#[0-9]+ ){1,10}[0-9TZ:-]+')

# the `Standing rulings:` line of each ask
STANDING_LINE = ('Standing rulings: `skills/queue/SKILL.md` and any earlier ruling here; they do '
                 'not say how this lane goes on after this event.')
# the last option of each ask, and the recommendation to clear the cause
CLOSE = '- C. Close the pull request. Cost to reverse: reopening it.'
CLEAR = 'Recommendation: A, because the work so far stays and only this cause holds it.'
ASK_WAIT = "a ruling on this issue's ask"
ASK_WAIT_LINE = (f'Waits for: {ASK_WAIT}; the repository owner looks again after it is ruled')


def cause_text(kind, key):
    """The published text of the cause `key` for the `kind` of senior or issue."""
    if kind == 'issue' and key in ISSUE_CAUSES:
        return ISSUE_CAUSES[key]
    return CAUSES[key].format(name=NAMES[kind])


def plain(message):
    """`message` without the one of REFUSED that it begins with."""
    for refused in REFUSED:
        if message.startswith(refused):
            return message.removeprefix(refused)
    return message


def passes_by(message):
    """Whether the refusal `message` says that the lane moves, that the host is full, that the
    Claude Code login is held, or that another fleet holds the issue's claim (`claim refused: `,
    nifeos/agent_workflow#955)."""
    if message.startswith('claim refused: '):
        return True
    reason = plain(message)
    return (reason.startswith('Claude Code login is held ') or reason.startswith(RUNS)
            or FULL.match(reason) is not None)


def cause_of(reason):
    """The key of CAUSES that the refusal `reason` gives, with or without one of REFUSED, or
    None."""
    reason = plain(reason)
    return next((key for start, key in REASONS if reason.startswith(start)), None)


def event_of(event):
    """`event` of a step without its ruling, or None when that is not a form that is published."""
    part = event.split(' ruled ')[0]
    return part if EVENT.fullmatch(part) else None


def architect_ask(text):
    """True when the ask `text` carries a valid `Fails the two-way test:` line."""
    return isinstance(text, str) and FAILS.search(text) is not None


def _account(kind, due, key, event):
    """The paragraphs `Background`, `Cause` and `Event` of an ask; `due` says why the lane is
    due."""
    return [f'Background: {due}, and nothing else moves it. A pass tries again once a `Ruling:` '
            'answers this comment. It does not ask twice about one cause of one event.',
            f'Cause: {cause_text(kind, key)}.',
            f'Event: `{event}`.']


def sonnet_text(key, event, opus):
    """The body of the ask about the cause `key` on `event`. `opus` says whether a pass of this
    host starts Opus seniors."""
    security = key in SECURITY
    paragraphs = [SONNET_ASK]
    if security and not opus:
        paragraphs.append('Fails the two-way test: security and trust; only a person starts the '
                          'senior of a security lane.')
    paragraphs.append(STANDING_LINE)
    take_over = ('A person takes the lane over, and '
                 'puts the new owner on the owner line before the ruling is posted. Cost to '
                 'reverse: nothing outside this pull request.')
    if security and opus:
        take_over = ('Add the label `security`, then post the ruling, and a pass starts a Claude '
                     'Opus senior once a plan or final review is answered, a junior has ended or a '
                     'named wait has ended. Cost to reverse: removing the label.')
    options = ('Options:',
               '- A. Clear the cause, then post the ruling, and a pass starts the Sonnet senior. '
               'For a missing security line, apply the test in `script/senior_model` of '
               'nifeos/agent_workflow first, and add the line only when it passes. Cost to '
               'reverse: one edit of the body.',
               '- B. ' + take_over,
               CLOSE)
    paragraphs += _account('sonnet', 'the lane has a `STOP sonnet-fallback` that is due', key,
                           event)
    paragraphs += [
        '\n'.join(options),
        'Recommendation: B, because the Sonnet senior may not have a security lane.' if security
        else CLEAR,
    ]
    return '\n\n'.join(paragraphs) + '\n'


def opus_text(key, event):
    """The body of the ask about the cause `key` on `event` of an Opus lane."""
    options = ('Options:',
               '- A. Clear the cause, then post the ruling, and a pass starts the Opus senior. For '
               'a missing worktree, add one of the branch on that host. For two seniors that '
               'ended, say in the ruling what is left to do. For three refused starts, read the '
               'log of the pass on that host and remove the reason it gives. For a list that is '
               'too long, divide the pull request. Cost to reverse: nothing outside this pull '
               'request.',
               '- B. A person takes the lane over with a Claude Opus senior that the person '
               'starts, and puts the new owner on the owner line before the ruling is posted. '
               'Cost to reverse: nothing outside this pull request.',
               CLOSE)
    paragraphs = [OPUS_ASK,
                  STANDING_LINE,
                  *_account('opus', 'the lane is security work, its Claude Opus senior is due', key,
                            event),
                  '\n'.join(options),
                  CLEAR]
    return '\n\n'.join(paragraphs) + '\n'


def issue_text(key, event):
    """The body of the ask about the cause `key` on `event` of an issue with no pull request."""
    options = ('Options:',
               '- A. Clear the cause (read the reports of two ended engineers, or the pass log for '
               'three refused starts), then remove and set again the ready label (the label '
               '`triaged` in the shipped configuration), post the ruling, and remove the '
               '`Waits for:` line: a pass starts the ordinary engineer again. Cost to reverse: '
               'nothing outside this issue.',
               '- B. A person starts the lane in the foreground (`start` with `--issue` and no '
               '`--detach`), and leaves the `Waits for:` line on the issue until its draft is open. '
               'Cost to reverse: nothing outside this issue.',
               '- C. Close the issue. Cost to reverse: reopening it.')
    paragraphs = [ISSUE_ASK,
                  STANDING_LINE,
                  "Background: the issue is open, ready and has no pull request. "
                  "`Waits for: a ruling on this issue's ask` keeps the issue out of the ready "
                  'list until this is ruled.',
                  f'Cause: {cause_text("issue", key)}.',
                  f'Event: `{event}`.',
                  '\n'.join(options),
                  'Recommendation: A, because only this cause holds the issue.']
    return '\n\n'.join(paragraphs) + '\n'


def text_of(kind, key, event, opus):
    """The body of the ask about a `kind` lane or issue; `opus` is as `sonnet_text` takes it."""
    if kind == 'issue':
        return issue_text(key, event)
    return opus_text(key, event) if kind == 'opus' else sonnet_text(key, event, opus)


def asked(node, kind, key, event, fallback, trusted):
    """Whether the comments of `node` already have the ask about `key` on `event` for the `kind`
    of senior, or, for `sonnet`, one about a cause in SECURITY. `fallback` is the `sonnet_fallback`
    module, and `trusted(author)` says whether a comment by a GraphQL author counts."""
    security = ({f'Cause: {cause_text(kind, name)}.' for name in SECURITY}
                if kind == 'sonnet' else set())
    for comment in (node.get('comments') or {}).get('nodes') or []:
        if not trusted(comment['author']):
            continue
        found = list(fallback.lines(comment['body'] or ''))
        if next((line for line in found if line), '') != ASKED_BY[kind]:
            continue
        if security.intersection(found) or (f'Cause: {cause_text(kind, key)}.' in found
                                            and f'Event: `{event}`.' in found):
            return True
    return False


def post(round_, passing, pull_request, text, kind, posted):
    """Comment `text` on `pull_request`, which may be an issue, add `needs-architect` when the ask
    fails the two-way test and remove an `architect-ruled` left from an earlier ruling for it, hold
    an issue with `ASK_WAIT_LINE` when its author is trusted, and call `posted` once the comment is
    posted. A non-architect ask on a pull request adds no label and edits no body; its `Ask:`
    comment holds it."""
    repository, _, number = pull_request.partition('#')
    path = f'repos/{repository}/issues/{number}'
    try:
        round_.read(round_.gh_read, 'api', '-X', 'POST', path + '/comments', '-f', 'body=' + text)
    except passing.ReadFailed as err:
        round_.count('ask-failed', f'{pull_request} {err}')
        return
    posted()
    if architect_ask(text):
        try:
            round_.read(round_.gh_read, 'api', '-X', 'POST', path + '/labels',
                        '-f', 'labels[]=needs-architect')
        except passing.ReadFailed as err:
            raise round_.junior.Failure(f'{pull_request}: ask labels not set: {err}')
        try:
            round_.read(round_.gh_read, 'api', '-X', 'DELETE',
                        path + '/labels/architect-ruled')
        except passing.ReadFailed as err:
            if 'HTTP 404' not in str(err):
                raise round_.junior.Failure(
                    f'{pull_request}: architect-ruled not removed: {err}')
    if kind == 'issue':
        try:
            answer = round_.read(round_.gh_read, 'api', f'repos/{repository}/issues/{number}')
            found = json.loads(answer or '{}')
            if not isinstance(found, dict):
                raise ValueError('malformed answer')
            body = found.get('body')
            if body is None:
                body = ''
            user = found.get('user')
            if not isinstance(body, str) or not isinstance(user, dict):
                raise ValueError('malformed answer')
        except (passing.ReadFailed, ValueError, TypeError) as err:
            raise round_.junior.Failure(f'{pull_request}: ask hold not set: {err}')
        trusted = round_.trust(round_.scripts())
        login = round_.scripts().triage.author_login(
            {'login': user.get('login'), 'is_bot': user.get('type') == 'Bot'})
        if not round_.scripts().trust.author_trusted(login, trusted):
            print(f'{pull_request}: body not edited: author is not trusted')
            return
        if any(line.rstrip('\r') == ASK_WAIT_LINE for line in body.split('\n')):
            return
        new_body = (ASK_WAIT_LINE + '\n' if body == ''
                    else body.rstrip('\n') + '\n' + ASK_WAIT_LINE + '\n')
        try:
            round_.read(round_.gh_read, 'api', '-X', 'PATCH',
                        f'repos/{repository}/issues/{number}', '-f', 'body=' + new_body)
        except passing.ReadFailed as err:
            raise round_.junior.Failure(f'{pull_request}: ask hold not set: {err}')
