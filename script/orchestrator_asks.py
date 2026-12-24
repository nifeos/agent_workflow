"""What a pass asks on a pull request when it cannot start the Claude Sonnet senior of a lane.

`script/orchestrator_sonnets.py` loads this module and calls it; it is not a command. It loads
nothing: the caller passes the modules that a function reads.

THE ASKS. A lane with a `STOP sonnet-fallback` that is due, and that only a person or another agent
can move, gets one `Ask:` comment and the label `blocked`, so that the reason is on the pull request
and not only in `pass.log`. The comment holds the lane by rule 9 of `script/sonnet_fallback.py`, and
`ruling.py asks` finds it.

What is published: the constants of this file, the event, and nothing else. No message of the
launcher, no path and no text of the pull request. The list of causes, CAUSES, is closed. The write
goes through the `gh` login of the host, with which a pass already writes owner lines and hold
issues.

The bounds. A pass posts at most ASKS comments, each with one label request. A lane gets at most one
ask for one cause of one event, and none while an ask there has no ruling, so each further ask needs
a ruling by a trusted author first. After an ask about a cause in SECURITY a lane gets no other one.
The pass never adds `needs-architect`, and it never reads, repeats or removes `blocked`.

GitHub is the memory of an ask. The comment carries its cause and its event on lines of their own,
and `asked` reads them, so that a pass that dies after the post, a lost `pass.json`, a dropped entry
and a second host do not ask twice. The entry of a lane keeps `asked`, the cause, only to withhold a
post: a host whose login is not trusted does not see its own ask.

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
lasts over three tries, which is two hours or more, asks too. RUNS and REFUSED repeat the wording of
`script/opencode_junior`, and no test compares them, so a change there must change them here.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#526: this module, `ASKS`,
`SONNET_ASK`, `REFUSED`, `CAUSES`, `SECURITY`, `RUNS`, `REASONS`, `EVENT`, `cause_of`, `event_of`,
`sonnet_text`, `asked`, `post` and the words `asked`, `ask-failed`, `ask-label-failed` and
`ask-cap`.
"""

import re

# the comments that one pass posts at most
ASKS = 3
SONNET_ASK = ('Ask: how does this lane go on, since an unattended pass cannot start its Claude '
              'Sonnet senior?')
REFUSED = 'sonnet senior refused: '
# per key the published text
CAUSES = {
    'worktree': 'the host that runs the pass has no worktree of the lane',
    'runs': 'two Sonnet seniors ended without moving the lane',
    'starts': 'the launcher refused three starts of the Sonnet senior; the log of the pass on '
              'its host has the reasons',
    'class-line': 'the body has no `Security: no` line',
    'security-label': 'the pull request, or an issue that it closes, carries the `security` label',
    'security-issue': 'the issue of the lane is one that the security test lists',
    'security-file': 'the lane changes a file that the security test lists',
    'security-body': 'the body says `Security: yes`',
}
SECURITY = ('security-label', 'security-issue', 'security-file', 'security-body')
# how a refusal begins that says the lane moves
RUNS = ('a senior already runs or waits on ', 'a Sonnet senior already runs on ')
# how a reason of `security_refusal` in `script/senior_model` begins, and its key
REASONS = (
    ('it carries the security label', 'security-label'),
    ('its issue is ', 'security-issue'),
    ('it changes ', 'security-file'),
    ('its body says Security: yes', 'security-body'),
    ('its body has no Security: no line', 'class-line'),
)
# `None` stands where the state of a junior whose launcher died keeps no end time
EVENT = re.compile(r'stop [0-9TZ:-]+|(?:plan|final)-review https://github\.com/[\w./#-]+'
                   r'|junior ses_[0-9a-f]{26} (?:[0-9TZ:-]+|None)')


def cause_of(reason):
    """The key of CAUSES that the refusal `reason` gives, with or without REFUSED, or None."""
    reason = reason.removeprefix(REFUSED)
    return next((key for start, key in REASONS if reason.startswith(start)), None)


def event_of(event):
    """`event` of a step without its ruling, or None when that is not a form that is published."""
    part = event.split(' ruled ')[0]
    return part if EVENT.fullmatch(part) else None


def sonnet_text(key, event, opus):
    """The body of the ask about the cause `key` on `event`. `opus` says whether a pass of this
    host starts Opus seniors."""
    security = key in SECURITY
    paragraphs = [SONNET_ASK]
    if security and not opus:
        paragraphs.append('Fails the two-way test: security and trust; only a person starts the '
                          'senior of a security lane.')
    take_over = ('A person takes the lane over, with a Claude Opus senior for a security lane, and '
                 'puts the new owner on the owner line before the ruling is posted. Cost to '
                 'reverse: nothing outside this pull request.')
    if security and opus:
        take_over = ('Add the label `security`, then post the ruling, and a pass starts a Claude '
                     'Opus senior once a plan or final review is answered or a junior has ended. '
                     'Cost to reverse: removing the label.')
    options = ('Options:',
               '- A. Clear the cause, then post the ruling, and a pass starts the Sonnet senior. '
               'For a missing security line, apply the test in `script/senior_model` of '
               'nifeos/agent_workflow first, and add the line only when it passes. Cost to '
               'reverse: one edit of the body.',
               '- B. ' + take_over,
               '- C. Close the pull request. Cost to reverse: reopening it.')
    paragraphs += [
        'Background: the lane has a `STOP sonnet-fallback` that is due, and nothing else moves '
        'it. A pass tries again once a `Ruling:` answers this comment. It does not ask twice '
        'about one cause of one event.',
        f'Cause: {CAUSES[key]}.',
        f'Event: `{event}`.',
        '\n'.join(options),
        'Recommendation: B, because the Sonnet senior may not have a security lane.' if security
        else 'Recommendation: A, because the work so far stays and only this cause holds it.',
    ]
    return '\n\n'.join(paragraphs) + '\n'


def asked(node, key, event, fallback, trusted):
    """Whether the comments of `node` already have the ask about `key` on `event`, or one about a
    cause in SECURITY. `fallback` is the `sonnet_fallback` module, and `trusted(author)` says
    whether a comment by a GraphQL author counts."""
    security = {f'Cause: {CAUSES[name]}.' for name in SECURITY}
    for comment in (node.get('comments') or {}).get('nodes') or []:
        if not trusted(comment['author']):
            continue
        found = list(fallback.lines(comment['body'] or ''))
        if next((line for line in found if line), '') != SONNET_ASK:
            continue
        if security.intersection(found) or (f'Cause: {CAUSES[key]}.' in found
                                            and f'Event: `{event}`.' in found):
            return True
    return False


def post(round_, passing, pull_request, text):
    """Comment `text` on `pull_request` and label it `blocked`; whether the comment was posted."""
    repository, _, number = pull_request.partition('#')
    path = f'repos/{repository}/issues/{number}'
    try:
        round_.read(round_.gh_read, 'api', '-X', 'POST', path + '/comments', '-f', 'body=' + text)
    except passing.ReadFailed as err:
        round_.count('ask-failed', f'{pull_request} {err}')
        return False
    try:
        round_.read(round_.gh_read, 'api', '-X', 'POST', path + '/labels', '-f',
                    'labels[]=blocked')
    except passing.ReadFailed as err:
        # not tried again, since the comment holds the lane
        round_.count('ask-label-failed', f'{pull_request} {err}')
    return True
