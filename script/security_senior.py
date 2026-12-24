"""The proof that a security lane may start a Claude Opus senior, and that an opencode senior may
not start on one.

`script/opencode_junior` imports this module through `load_beside`; it is not a command. It loads
nothing and runs nothing by itself: the caller passes the pull request node that `read` of
`script/sonnet_fallback.py` gives, that module, the `stale_lanes` module, the `senior_model` module
as `classes`, and the functions that decide trust.

THE PROOF. An Opus senior starts only from what the pull request itself shows. `refusal` returns one
line that says why no senior starts, or None. The first rule that holds decides:

1. rules 1 to 4 of `script/sonnet_fallback.py`: the pull request can be read, it is an open draft,
   it is not from a fork, a trusted author wrote it, and no list of it is longer than one read;
2. `security_reason` of `script/senior_model` gives nothing:
   `it is not shown to be a security lane; apply the test in script/senior_model, then add a
   Security: yes line or start a senior on the default model`;
3. the only reason is that the body says `Security: yes` somewhere, and no one line of it outside
   fenced code begins with those words and holds nothing more than a full stop or a reason in
   parentheses, or a line also says `Security: no`:
   `its class is not stated by one line that begins Security: yes`;
4. rules 6 and 7 of `script/sonnet_fallback.py`: it carries `needs-architect` or `needs-bench`, or
   the first line of its body names an owner other than `none`;
5. rules 9 and 10 of it: an `Ask:` waits for its ruling, or a wait is not answered. A security lane
   carries no STOP line to read from, so every event counts, and the body counts too, as in
   `script/stale_lanes`.

THE CLASS, IN EACH DIRECTION. The two questions fail in opposite directions.

- An Opus senior is a costlier model that can write, so it needs a positive reason: the `security`
  label, a worked example of the class as the issue, a listed path, or the body's own
  `Security: yes` line. No stated class is no Opus. `security_refusal` reads an unstated class as
  security, which is right for refusing a cheaper model and wrong for granting a costlier one.
- An opencode senior is refused only on a positive reason too (`opencode_refusal` for a pull
  request, `issue_opencode_refusal` for an issue that has none), since most pull requests and issues
  state no class and refusing them all would stop the fleet. A mention of `Security: yes` in a
  sentence does not refuse one whose body states `Security: no` on a line; the label, the issue and
  a listed path still do.

WHO IS TRUSTED. These repositories are public. The Opus proof refuses a pull request from a fork or
by an author that `wait_author_trusted` of `script/stale_lanes` does not accept (a member of a
trusted organization, or a bot in `[trust] wait_bots`), and only such an author's comments and only
a trusted reviewer's reviews answer a wait. `opencode_refusal` and `issue_opencode_refusal` read
such a stranger's body, of a pull request or of an issue, as empty, so that a stranger's words
cannot turn a lane away from its senior; the labels, issues and paths still count.

BUGS. Only the first 100 files are read, so an opencode senior is not refused for a listed path past
them, though an Opus senior is refused for the long list. The class is read at the start and not
again while the senior runs. `continue` of an opencode senior does not read it. A pull request that
cannot be read refuses an opencode senior while the bound of the host is over 0, so a GitHub outage
refuses such starts, and `drain` drops every queued one, a standard lane's too, until a sweep or a
pass starts it again. An issue that cannot be read drops its queued start too, and no sweep finds a
draft of it, so it waits for the next top-up. An issue is refused only for what is on it now, so a
lane whose issue is labelled later goes on; the pull request's own rules hold it once it has a draft
that closes the issue. The label of an issue that a pull request only names as `Part of` is not read.
`--issue` names the first issue of a bundle, so the others are not read here, and only the seat's
test 6 looks at them.

Name: provisional, minted 2026-12-23 (UTC) in nifeos/agent_workflow#495, with its functions
`refusal`, `opencode_refusal` and `class_reason`. The functions `issue_opencode_refusal` and
`opencode_line` are provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495.
"""

NOT_SHOWN = ('it is not shown to be a security lane; apply the test in script/senior_model, then '
             'add a Security: yes line or start a senior on the default model')
NOT_ONE_LINE = 'its class is not stated by one line that begins Security: yes'


def class_reason(node, pull_request, fallback, classes, body=None):
    """What `classes.security_reason` says of `node`, with `body` in place of the node's when it is
    given. It raises KeyError or TypeError when a field is missing."""
    repository, read_body, *rest = fallback.class_arguments(node, pull_request)
    return classes.security_reason(repository, read_body if body is None else body, *rest)


def refusal(node, pull_request, fallback, stale, wait_trusted, classes, running):
    """One line that says why no Opus senior starts on `pull_request`, or None. `node` is what
    `fallback.read` gives, `stale` is the `stale_lanes` module, `wait_trusted(author)` says whether
    a line by a GraphQL author counts, `classes` is the `senior_model` module and
    `running(session)` returns `running`, `ended` or `unknown`."""
    found = fallback.open_refusal(node, wait_trusted)
    if found is not None:
        return found
    reason = class_reason(node, pull_request, fallback, classes)
    if reason is None:
        return NOT_SHOWN
    if reason == classes.SAYS_YES \
            and classes.class_line(list(fallback.lines(node['body']))) != 'yes':
        return NOT_ONE_LINE
    return (fallback.owner_refusal(node, stale)
            or fallback.event_refusal(node, stale, wait_trusted, running, body=node['body'],
                                      body_time=node['lastEditedAt'] or node['createdAt']))


def opencode_refusal(node, pull_request, fallback, wait_trusted, classes):
    """One line that says why no opencode senior starts on `pull_request`, or None. The arguments
    are as `refusal` takes them."""
    try:
        fallback._fields(node)
    except (KeyError, TypeError):
        return fallback.UNREADABLE
    trusted = node['isCrossRepository'] is False and wait_trusted(node['author'])
    body = node['body'] if trusted else ''
    reason = class_reason(node, pull_request, fallback, classes, body=body)
    return opencode_line(reason, body, classes, fallback)


def issue_opencode_refusal(repository, number, item, trusted, classes, fallback):
    """One line that says why no opencode senior starts on issue `number` of `repository`, or None.
    `number` is an integer, `item` is `{'body': <text or None>, 'labels': [<names>]}` and `trusted`
    says whether the issue's author may state its class. Bold marks are left out, since issues
    state the class as `**Security:** yes`."""
    body = (item['body'] or '').replace('**', '') if trusted else ''
    reason = classes.security_reason(repository, body, item['labels'], [(repository, number)], (),
                                     ())
    return opencode_line(reason, body, classes, fallback)


def opencode_line(reason, body, classes, fallback):
    """The refusal line for `reason`, which `classes.security_reason` gave of the text `body`, or
    None when it refuses no opencode senior."""
    if reason is None:
        return None
    if reason == classes.SAYS_YES and classes.class_line(list(fallback.lines(body))) == 'no':
        return None
    return f'{reason}; a security lane takes a Claude Opus senior'
