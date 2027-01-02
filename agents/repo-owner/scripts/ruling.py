#!/usr/bin/env python3
"""Find trusted Ruling: lines on items labelled needs-architect, and print the ruling to record.

    ruling.py pending <owner>/<repo>
    ruling.py apply-pending [--dry-run]
    ruling.py apply <owner>/<repo>#<N> [--dry-run]
    ruling.py release <owner>/<repo>#<N> [--dry-run]
    ruling.py asks <owner>/<repo>
    ruling.py gate <owner>/<repo>#<N>
    ruling.py --selftest

`needs-architect` means a decision is ready to rule. The configured decision-maker reads
`label:needs-architect org:nifeos org:partsfoundry`, picks items in their own order, and replies on
the item with a line that starts `Ruling:`. This script finds that trusted reply and swaps
`needs-architect` for `architect-ruled`; the owner records the ruling where the repository keeps
decisions. An item held with `needs-owner` loses that label alone when a trusted ruling answers its
newest ask, and the ask's `Waits for:` line is removed from the body when its author is trusted.

`pending` reads the open issues and pull requests of one repository that carry `needs-architect` or
`needs-owner`, and open issues whose body has the ask's `Waits for:` line, in ascending item
number, and prints one line, `<owner>/<repo>#<N> <ruling text>`, for each item whose newest trusted
`Ruling:` line answers it: newer than its newest `needs-architect` label event, or, for a
`needs-owner` item or an item with neither label and the ask's `Waits for:` line, newer than its
newest trusted `Ask:` and its newest `needs-owner` label event. It changes nothing.

`apply-pending` finds the open issues and pull requests carrying `needs-architect` or
`needs-owner` across the trusted organizations with one `gh search issues` for each label, and
open items whose body has `a ruling on this issue's ask` with one `gh search issues` over the
trusted owners, keeping one with neither label only when its body has the ask's `Waits for:` line;
it applies each item with a trusted ruling, printing the lines of `apply` and a last line
`rulings <n> applied` (or `rulings <n> would apply` with `--dry-run`). A failed search or read exits
1 and leaves the item's label as it was.

`apply` acts on one item. It prints `<owner>/<repo>#<N> unchanged: no needs-architect or
needs-owner` and returns 0 when the item carries neither label and no ask's `Waits for:` line; it
prints `<owner>/<repo>#<N> unchanged: no trusted ruling` and returns 0 when no trusted ruling
answers the item; otherwise it removes `needs-architect` and adds `architect-ruled`, and prints the
ruling to record, or removes `needs-owner` alone and prints the ruling to record. An item with
neither label and the ask's `Waits for:` line is handled as a `needs-owner` item and removes that
line. Every labelled branch also removes the ask's `Waits for:` line from the body, read again
before the edit, when the body's author is trusted, and prints `<owner>/<repo>#<N> body not
edited: author is not trusted` otherwise. With `--dry-run` it prints that it would remove the label,
add `architect-ruled` where it would, remove the `Waits for:` line where it would, and record the
ruling, and changes nothing. When another reason keeps `needs-owner`, whoever rules takes it off
and adds it again after the ruling: the new label event is newer than the ruling, so `pending` and
`apply` pass the item by.

`release` removes a labeler's `needs-architect` from one pull request under rulings that the
architect gave elsewhere. It reads all of its proof at the moment of the release: the newest final
review at the current head says to merge and lists each change that needs the architect with the
comment that rules it, and no other; each comment is a ruling by the decision maker, not
provisional, not in an `Ask:`, not edited last by another account, and linked in the body of the
pull request; `github-actions[bot]` or `nife-smelter[bot]` put the label on; no ask waits; and
each ask that claims a category of the two-way test has a later ruling that is not provisional. It
then posts a comment that names the review and the rulings and removes the label. When the head
moves meanwhile, it puts the label back. It never adds `architect-ruled`, which makes the labelers
stand down for every later commit: without it the labeler judges the next push again, so the
release ends with the head it was given at. It refuses a new correction of error in nifeos/record.
With `--dry-run` it prints that it would remove the label, and changes nothing. A refusal is on
standard error, and the label stays on.

`asks` prints `<owner>/<repo>#<N> <verdict> <URL>` for each open item whose newest trusted `Ask:`
has no trusted ruling after it, and changes nothing. It reads the open items carrying
`needs-architect` or `needs-owner`, every open pull request, and open issues whose body has the
ask's `Waits for:` line, because an ask can be on a pull request with neither label. The verdict is
`owner` for an ask the owner rules provisionally or has to check before it goes
on, `review` for an ask that claims a category, has both lines (`Fails the two-way test:` and
`Standing rulings:`) and waits for the owner's check, `architect` for one that fails the two-way
test, and `owner no-ask` for an item that carries `needs-architect` with no ask. An item that
carries `needs-architect` is `architect` without a `Standing rulings:` line too, so an ask from
before that line stays in the queue. `asks` does not look for an earlier ruling on the item. A
withdrawn ask is not read, so the next older one is: an ask is withdrawn by a comment, from an
author who counts as an ask's author would, that starts `Ask withdrawn: <the ask's URL>`, followed
by white space or nothing. That form is provisional, minted 2026-12-24 (UTC) by
lane/304-dependency-review-results.

`gate` runs when the `needs-architect` label is added. It keeps the label on a whole ask: the newest
ask by an author who can write to the repository carries a valid `Fails the two-way test:` line and
a valid `Standing rulings:` line; when there is no ask, the item's own body counts only for an
author who can write, and needs both lines. A line that says `none found in` is not valid on an item
that has an earlier ruling by such an author: a comment older than the ask, or any comment when
there is no ask. The categories of the `Fails the two-way test:` line are one-way door, security
and trust, money, outward step, public name, standing approval and `calef acts` (provisional), an
act only calef can do asked with the `Fails the two-way test:` and `Standing rulings:` lines and no
options. When the newest ask by a writer lacks a line, the gate leaves `needs-architect` on and
posts a comment naming what the item lacks, so the author or the owner repairs the ask; the owner
takes the label off when the question is not the architect's. When the item carries
`architect-ruled`, a new `needs-architect` label removes it in the same call, in every branch that
keeps the label, so an older ruling cannot release the new hold. It changes
nothing when the label is absent. Write permission is what it reads, not organization membership:
the workflow's token sees only public organization members, so an organization read would refuse
every private member's ask, and an outsider never holds write permission. A withdrawn ask is not
read: here the comment `Ask withdrawn: <the ask's URL>`, the provisional form `asks` describes,
counts when its author can write. A comment with the output of a reproduction is left out by
`trust.outside_report`, here and by the other commands.

A comment that another account edited last does not speak for its author, unless that account is a
member of a trusted organization (`altered` in `trust.py`). An item where that happened to a trusted
author's comment is not decided here, since an older ask or ruling must not speak in its place:
`pending` leaves it out, `apply` prints `<owner>/<repo>#<N> unchanged: another account edited a
comment`, and `asks` prints it as `owner` with the comment's URL. The owner reads what was edited; a
member then deletes the comment, or vouches for its text by an edit that changes it. `gate` leaves
`needs-architect` on such an item and comments that another account edited a comment, removing a
stale `architect-ruled` if present; there the authors and the editors
that count are instead those who can write to the repository, member or not, and an editor is a
person.

`pending` and `apply` read the item and its comments under the trust gate in `trust.py`: a
`Ruling:` line from an untrusted author is ignored and changes nothing, and no untrusted text is
printed or returned. Membership is read once per run. A comment whose body starts with `Ask:`
never rules: the ask comment is the question, and a ruling quoted inside it is not an answer to it.
A trusted `Ruling:` line that carries a provisional mark, `(provisional)` or `<letter>,
provisional (<date>)`, is the repository owner's provisional ruling on a two-way door, so `pending`
and `apply` do not read it on a `needs-architect` item and it adds no `architect-ruled`; on a
`needs-owner` item or an item with neither label and the ask's `Waits for:` line they read it.

Exit 0 on success, 1 when GitHub or the configuration fails or a release is refused, 2 on bad
usage.

BUGS. `pending` and `asks` read the first 100 open items for each label; past that limit, rulings
and asks are missed. `apply-pending` searches at most 200 open items per label across the trusted
organizations; past that limit, pending rulings are missed. Under its own App token the owner cannot
comment on a pull request (#336), so
until that is settled (#158) an owner run posts its ruling under a person's login. A ruling posted
by an App is not a human member's, so an item it rules stays listed until #158 settles agents'
identities. An ask posted by an App that is not in `[trust] bots` is not read: `asks` does not list
it and `gate` refuses it, until the same issue. `pending` and `apply` do not read a ruling written
as a heading, so an item that keeps `needs-architect` after one is listed by neither `pending` nor
`asks`. The gate and `asks` test different author sets, for the reason above. A label added by a
workflow's own `GITHUB_TOKEN` starts no workflow, so the gate does not see it, and `asks` does. The
gate checks that a reason is stated, not that it is true, for both lines, and accepts `calef acts`
on the same `Fails the two-way test:` line as any category, and it does not check
that a ruling is named: the owner's audit does that. A ruling by
the architect whose `Ruling:` line carries a provisional mark (`(provisional)` or `<letter>,
provisional (<date>)`) is read as the owner's, so the item keeps `needs-architect` until a
`Ruling:` line without the mark is posted. `pending`, `apply` and rule 10 of
`script/sonnet_fallback.py` do not read the `Ruling (<who>, <when>):` form, so such an item keeps
`needs-architect`, and the launcher still refuses it, until a `Ruling:` line is posted; while the
item keeps `needs-architect`, `asks` goes on listing it. `pending`, `apply` and `asks` list no item
that keeps `needs-owner` after a ruling of an ask that fails the two-way test, so whoever rules such
an ask takes the label off by hand.

`release` reads what its proof says, not who wrote it. Every agent shares one GitHub login with the
architect, so it cannot tell his ruling from one that an agent wrote, nor a reviewer's review from
one that the lane wrote. It does not judge that a ruling names the change, that the list is
complete, or that a later ruling did not narrow the one linked: the final review does. A ruling
with no provisional mark that answers another ask on the pull request counts for each earlier ask
too. It reads no ruling that is written as a heading or in a file. When the head moves during a
release, the label that it puts back is a person's, so a later release refuses it and the change is
asked.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#613: `STANDING`, `standing`,
`lacks`, `earlier_ruling` and the form `Standing rulings:`. `apply-pending`, `pending_items`, `_pending_refs` and `apply_pending` are provisional, minted
2027-01-02 (UTC) in nifeos/agent_workflow#821.
Provisional, minted 2026-12-25 (UTC) by
lane/242-edited-comments (#242): `own_comments` and `LACKS_OWN_WORDS`. Provisional, minted
2026-12-25 (UTC) by lane/683-ruled-hold-release: `release`, `LANE_HOLD`, `LABELERS`,
`RECORD`, `CORRECTION`, `COMMENT_URL`, `COVERED`, `UNCOVERED`, `LOOSE`, `MERGES`, `pull_request`,
`labeler_hold`, `clean_review`, `named_ruling`, `release_cases`, and the line forms
`Covered by a ruling:` and `Not covered by a ruling:`. `OWNER_HOLD` is provisional, minted
2026-12-28 (UTC) in nifeos/agent_workflow#808; `HOLD` and `ask_hold` are removed 2026-12-30 (UTC)
in nifeos/agent_workflow#1036. `ask_label_verdict` is
provisional, minted 2026-12-30 (UTC) in nifeos/agent_workflow#948. `UNDATED_RULED` is provisional,
minted 2026-12-30 (UTC) in nifeos/agent_workflow#990. `KEPT` and the category `calef acts` are
provisional, minted 2026-12-30 (UTC) in nifeos/agent_workflow#995.
"""

import contextlib
import copy
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import trust  # noqa: E402

LABEL = 'needs-architect'
OWNER_HOLD = 'needs-owner'  # holds an ask until a trusted ruling answers it
RULED = 'architect-ruled'
RULING = re.compile(r'^Ruling:[ \t]*(.+?)[ \t]*$', re.M)
ASK_RULED = re.compile(
    r'^(?:Ruling:[ \t]*\S|Ruling[ \t]*\([^\n)]*\)[ \t]*:[ \t]*\S|#+[ \t]+Ruling\b)', re.M)
UNDATED_RULED = re.compile(r'^(?:Ruling:[ \t]*\S|#+[ \t]+Ruling\b)', re.M)
PROVISIONAL = re.compile(
    r'\(provisional[ \t]*[),;:]|,[ \t]+provisional[ \t]*(?:[(.,;:]|$)', re.I)
FAILS = re.compile(
    r'^Fails the two-way test:[ \t]*(one-way door|security and trust|money|outward step'
    r'|public name|standing approval|calef acts)[;:.,][ \t]+\S', re.M | re.I)
STANDING = re.compile(
    r'^Standing rulings:[ \t]*(?:(none found in)[ \t]+[^\s<]'
    r'|(?!none\b)[^\s<;][^\n;]*;[ \t]+[^\s<])',
    re.M | re.I)
LACKS_FAILS = 'a valid `Fails the two-way test: <category>; <why>` line'
LACKS_STANDING = 'a valid `Standing rulings:` line'
LACKS_OWN_WORDS = "its authors' own words, since another account edited a comment"
LACKS_CHANGE = ('a `Standing rulings:` line that says why the earlier ruling on this item no '
                'longer decides')
KEPT = ('`needs-architect` stays on: this item lacks {lacking}, so {step} '
        '(`skills/writing/SKILL.md` in nifeos/agent_workflow, "Asking for a ruling"). '
        'The author or the owner repairs the ask; the owner takes the label off when the '
        "question is not the architect's.")
CHECK_FIRST = "it is the repository owner's to check first"
RULE_FIRST = "the decision is the repository owner's to rule provisionally"
LANE_HOLD = 'held-by-lane'
LABELERS = ('github-actions[bot]', 'nife-smelter[bot]')
RECORD = 'nifeos/record'
CORRECTION = re.compile(r'notes/(?:coes|corrections)/[0-9]{4}-[0-9]{2}-[0-9]{2}[^/]*\.md')
COMMENT_URL = (r'https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)/(?:issues|pull)/[1-9][0-9]*'
               r'#issuecomment-([1-9][0-9]*)')
COVERED = re.compile(r'Covered by a ruling:[ \t]+(\S.*?)[ \t]*;[ \t]+(' + COMMENT_URL + r')[ \t]*')
UNCOVERED = 'Not covered by a ruling:'
LOOSE = re.compile(r'(?:[\s>*_`+#|-]|[0-9]+[.)]|\[[ xX]\])*(?:not[\s*_`]+)?'
                   r'covered[\s*_`]+by a ruling\b', re.I)
MERGES = ('merge as is', 'merge after the should-fix items')
REPOSITORY = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')
TARGET = re.compile(REPOSITORY.pattern + r'#[1-9][0-9]*')
USAGE = __doc__.split('\n\n')[1]


def gh(*args):
    run = subprocess.run(['gh', *args], capture_output=True, text=True)
    if run.returncode != 0:
        raise config.Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def pages(path):
    """Every item of a paginated GitHub array endpoint, with its pages flattened."""
    out = gh('api', '--paginate', '--slurp', path)
    try:
        found = json.loads(out or '[]')
    except ValueError:
        raise config.Failure(f'{path}: the answer is not JSON')
    if not isinstance(found, list):
        raise config.Failure(f'{path}: the answer is not a list of pages')
    items = []
    for page in found:
        if not isinstance(page, list):
            raise config.Failure(f'{path}: a page is not a list')
        items.extend(page)
    return items


def without_reports(comments, bots):
    """The comments, less those that carry the output of a reproduction."""
    return [comment for comment in comments
            if not (isinstance(comment, dict) and isinstance(comment.get('user'), dict)
                    and trust.outside_report(comment['user'].get('login'), comment.get('body'),
                                             bots))]


def own_comments(repo, number, trusted):
    """The comments of one item, without the output of a reproduction, and the first comment by a
    trusted author that an account other than its author and the members edited last, or None."""
    comments = pages(f'repos/{repo}/issues/{number}/comments?per_page=100')
    kept = [comment for comment in comments
            if isinstance(comment, dict) and trusted_ask(comment.get('user'), trusted)]
    edited = trust.altered(kept, lambda user: trust.human_member(user, trusted), run=gh)
    return without_reports(comments, trusted.bots), edited[0] if edited else None


def find_ruling(comments, trusted, since, provisional=False):
    """The newest trusted ruling as `(comment id, text)`, or None.

    A comment counts only when its author is a trusted human member and its `created_at` is
    strictly after `since`, or always when `since` is None. Its first `Ruling:` line with text
    after the colon is the ruling, stripped, so a line of whitespace or a carriage return is not
    one. A ruling that carries a provisional mark, `(provisional)` or `<letter>, provisional
    (<date>)`, is the owner's provisional ruling on a two-way door and is not read unless
    `provisional` is true. A comment whose body starts with `Ask:` never rules, and an untrusted
    comment is never read."""
    found = None
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        if not trust.human_member(comment.get('user') or {}, trusted):
            continue
        body = comment.get('body')
        if not isinstance(body, str) or body.startswith('Ask:'):
            continue
        created = comment.get('created_at')
        if since is not None and not (isinstance(created, str) and created > since):
            continue
        for match in RULING.finditer(body):
            text = match.group(1).strip()
            if text and (provisional or not PROVISIONAL.search(text)):
                found = (comment.get('id'), text)
                break
    return found


def ask_ruled(comments, trusted, since, pattern=ASK_RULED):
    """True when a trusted member's comment newer than the ask carries a ruling.

    A ruling is a `Ruling:` line with text after the colon, or a heading that starts `Ruling`.
    The architect's rulings are relayed as a heading, which `find_ruling` does not read. A
    comment whose body starts with `Ask:` never rules, and an untrusted comment is never read."""
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        if not trust.human_member(comment.get('user') or {}, trusted):
            continue
        created = comment.get('created_at')
        if not isinstance(created, str) or not (isinstance(since, str) and created > since):
            continue
        body = comment.get('body')
        if not isinstance(body, str) or body.startswith('Ask:'):
            continue
        if pattern.search(body):
            return True
    return False


def latest_label_since(events, label=LABEL):
    """The `created_at` of the newest label event for `label`, or None."""
    newest = None
    for event in events:
        if not isinstance(event, dict) or event.get('event') != 'labeled':
            continue
        found = event.get('label')
        if not isinstance(found, dict) or found.get('name') != label:
            continue
        created = event.get('created_at')
        if not isinstance(created, str):
            continue
        if newest is None or created > newest:
            newest = created
    return newest


def item(repo, number):
    """The issue object of one item, with its label list."""
    out = gh('api', f'repos/{repo}/issues/{number}')
    try:
        found = json.loads(out or '{}')
    except ValueError:
        raise config.Failure(f'{repo}#{number}: the item is not JSON')
    labels = found.get('labels') if isinstance(found, dict) else None
    if not isinstance(labels, list):
        raise config.Failure(f'{repo}#{number}: the item has no label list')
    return found


def labelled(repo, label):
    """The open items carrying one label, as item objects."""
    out = gh('api', f'repos/{repo}/issues?state=open&labels={label}&per_page=100')
    try:
        listed = json.loads(out or '[]')
    except ValueError:
        raise config.Failure(f'{repo}: the item list is not JSON')
    if not isinstance(listed, list):
        raise config.Failure(f'{repo}: the item list is not a list')
    for found in listed:
        number = found.get('number') if isinstance(found, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: an item in the list has no number')
    return listed


_ASK_WAIT = "a ruling on this issue's ask"


def _has_ask_wait(body):
    """True when `body` has a `Waits for:` line whose wait is `a ruling on this issue's ask`."""
    import triage
    return isinstance(body, str) and any(
        what == _ASK_WAIT for what, _who in triage.wait_lines(body))


def _remove_ask_wait(body):
    """`(body, removed)` with each `Waits for:` line outside fenced code whose wait is
    `a ruling on this issue's ask` removed."""
    import triage
    lines = body.split('\n')
    outside = dict(triage._fence_outside(body))
    kept = []
    removed = 0
    for index, raw in enumerate(lines):
        if index in outside:
            stripped = re.sub(r'^[\s>*-]*', '', outside[index])
            match = triage.WAIT_LINE.match(stripped)
            if match and match.group(1).strip() == _ASK_WAIT:
                removed += 1
                continue
        kept.append(raw)
    return '\n'.join(kept), removed


def _edit_ask_wait(repo, number, reference, trusted, dry_run):
    """Remove the ask's `Waits for:` line from a freshly read issue body when its author is
    trusted, and print what it did or why it left the body alone."""
    import triage
    out = gh('api', f'repos/{repo}/issues/{number}')
    try:
        fresh = json.loads(out or '{}')
    except ValueError:
        raise config.Failure(f'{reference}: the issue answer is not JSON')
    if not isinstance(fresh, dict):
        raise config.Failure(f'{reference}: the issue answer is malformed')
    body = fresh.get('body')
    if body is None:
        body = ''
    user = fresh.get('user')
    if not isinstance(body, str) or not isinstance(user, dict):
        raise config.Failure(f'{reference}: the issue answer is malformed')
    new_body, removed = _remove_ask_wait(body)
    if not removed:
        return
    login = triage.author_login({'login': user.get('login'),
                                 'is_bot': user.get('type') == 'Bot'})
    if not trust.author_trusted(login, trusted):
        print(f'{reference} body not edited: author is not trusted')
        return
    if dry_run:
        print(f'{reference} would remove Waits for line')
    else:
        gh('issue', 'edit', str(number), '-R', repo, '--body', new_body)
        print(f'{reference} removed Waits for line')


def _pending_refs(repo, items, trusted):
    """The `(reference, ruling)` pairs of `repo` for `items`, number to label names. An item with
    neither label is treated as `needs-owner`, with `since` the ask's time."""
    found_items = []
    for number in sorted(items):
        labels = items[number]
        events = pages(f'repos/{repo}/issues/{number}/events?per_page=100')
        comments, edited = own_comments(repo, number, trusted)
        if edited is not None:
            continue
        if LABEL in labels:
            ruling = find_ruling(comments, trusted, latest_label_since(events, LABEL))
        else:
            ask = newest_ask(comments, lambda user: trusted_ask(user, trusted))
            if ask is None or fails_category(ask.get('body')) is not None:
                continue
            since = ask['created_at']
            if OWNER_HOLD in labels:
                label_since = latest_label_since(events, OWNER_HOLD)
                if label_since is not None and label_since > since:
                    since = label_since
            ruling = find_ruling(comments, trusted, since, provisional=True)
        if ruling is not None:
            found_items.append((f'{repo}#{number}', ruling[1]))
    return found_items


def pending_items(repo, settings, trusted=None):
    """The `(reference, ruling)` pairs of `repo` whose labelled item or open issue with the ask's
    `Waits for:` line has a trusted ruling."""
    if trusted is None:
        trusted = trust.load_trust(settings, run=gh)
    items = {}
    for label in (LABEL, OWNER_HOLD):
        for found in labelled(repo, label):
            number = found['number']
            items[number] = item_names(found, f'{repo}#{number}')
    for found in pages(f'repos/{repo}/issues?state=open&per_page=100'):
        number = found.get('number') if isinstance(found, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: an issue in the list has no number')
        if found.get('pull_request'):
            continue
        body = found.get('body')
        if body is None:
            body = ''
        if not isinstance(body, str):
            raise config.Failure(f'{repo}#{number}: the issue has no body')
        if number not in items and _has_ask_wait(body):
            items[number] = item_names(found, f'{repo}#{number}')
    return _pending_refs(repo, items, trusted)


def pending(repo, settings):
    """Print the trusted ruling of each labelled item, and change nothing."""
    for reference, text in pending_items(repo, settings):
        print(f'{reference} {text}')
    return 0


def fails_category(text):
    """The lowercased category of the first `Fails the two-way test:` line, or None."""
    if not isinstance(text, str):
        return None
    found = FAILS.search(text)
    return found.group(1).lower() if found else None


def standing(text):
    """What the first valid `Standing rulings:` line says: `'none'` when none was found and it says
    where, `'named'` when it names something and gives a reason after a semicolon, else None."""
    if not isinstance(text, str):
        return None
    found = STANDING.search(text)
    if not found:
        return None
    return 'none' if found.group(1) else 'named'


def lacks(text, ruled_before):
    """The lines that an ask lacks, empty when it is whole. `ruled_before` says whether the item
    has an earlier ruling, which `none found in` does not answer."""
    missing = []
    if fails_category(text) is None:
        missing.append(LACKS_FAILS)
    line = standing(text)
    if line is None:
        missing.append(LACKS_STANDING)
    elif line == 'none' and ruled_before:
        missing.append(LACKS_CHANGE)
    return missing


def earlier_ruling(comments, counts, before):
    """True when a comment older than `before`, by a user that satisfies `counts`, carries a
    ruling and does not start with `Ask:`. When `before` is None, every comment is older."""
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        body = comment.get('body')
        if not isinstance(body, str) or body.startswith('Ask:') or not ASK_RULED.search(body):
            continue
        created = comment.get('created_at')
        if before is not None and not (isinstance(created, str) and created < before):
            continue
        if counts(comment.get('user')):
            return True
    return False


def newest_ask(comments, counts):
    """The newest `Ask:` comment whose user satisfies `counts` and that is not withdrawn, or None.

    `counts` is called on no ask older than the one returned. An ask is withdrawn when a comment
    whose user satisfies `counts` starts `Ask withdrawn: <the ask's html_url>`, followed by white
    space or the end of the body (a provisional form, minted 2026-12-24 (UTC) by
    lane/304-dependency-review-results); `counts` is called on the author of such a comment only
    when it names an ask whose own author has passed. An ask with no `html_url` text is not
    withdrawn."""
    asked = [comment for comment in comments
             if isinstance(comment, dict)
             and isinstance(comment.get('created_at'), str)
             and isinstance(comment.get('body'), str)
             and comment['body'].startswith('Ask:')]
    asked.sort(key=lambda comment: comment['created_at'], reverse=True)
    for comment in asked:
        if counts(comment.get('user')) and not withdrawn(comment, comments, counts):
            return comment
    return None


def withdrawn(ask, comments, counts):
    """True when a comment whose user satisfies `counts` withdraws this ask."""
    url = ask.get('html_url')
    if not isinstance(url, str) or not url:
        return False
    names = re.compile(re.escape(f'Ask withdrawn: {url}') + r'(?=\s|\Z)')
    return any(isinstance(comment, dict)
               and isinstance(comment.get('body'), str)
               and names.match(comment['body'])
               and counts(comment.get('user'))
               for comment in comments)


def trusted_ask(user, trusted):
    """True when a comment's user is a trusted login."""
    login = user.get('login') if isinstance(user, dict) else None
    return isinstance(login, str) and trust.author_trusted(login, trusted)


def ask_label_verdict(comments, trusted, wait_trusted, gated=False):
    """The pass's verdict for one item's comments: `('architect', url)`,
    `('incomplete', url)`, `('ungated', url)` or `('owner', url)`, or None. The newest trusted
    `Ask:` that is not withdrawn decides; a later trusted member ruling gives None; an ask in a
    gated repository (`gated`) by a bot the trust lists do not name (`user['type']` is not `User`
    and the lowercased login is not in `trusted.bots`) is `ungated`; an ask without a valid
    `Fails the two-way test:` line is `owner`; one that lacks a valid `Standing rulings:` line is
    `incomplete`."""
    counts = lambda user: trusted_ask(user, wait_trusted)
    ask = newest_ask(comments, counts)
    if ask is None or ask_ruled(comments, trusted, ask['created_at']):
        return None
    url = ask.get('html_url')
    user = ask.get('user') if isinstance(ask.get('user'), dict) else {}
    login = user.get('login')
    if (gated and user.get('type') != 'User'
            and not (isinstance(login, str) and login.lower() in trusted.bots)):
        return ('ungated', url)
    if fails_category(ask['body']) is None:
        return ('owner', url)
    if lacks(ask['body'], earlier_ruling(comments, counts, ask['created_at'])):
        return ('incomplete', url)
    return ('architect', url)


def item_url(found, reference):
    """The item's URL, or a Failure when the read did not carry one."""
    url = found.get('html_url') if isinstance(found, dict) else None
    if not isinstance(url, str):
        raise config.Failure(f'{reference}: the item has no URL')
    return url


def item_names(found, reference):
    """The label names of a listed item or pull request."""
    labels = found.get('labels') if isinstance(found, dict) else None
    if not isinstance(labels, list):
        raise config.Failure(f'{reference}: the item has no label list')
    return {label['name'] for label in labels
            if isinstance(label, dict) and isinstance(label.get('name'), str)}


def asks(repo, settings):
    """Print each open item whose newest trusted ask waits on a ruling, and change nothing.

    Reads items carrying `needs-architect` or `needs-owner`, every open pull request, and open
    issues whose body has the ask's `Waits for:` line."""
    import triage
    trusted = trust.load_trust(settings, run=gh)
    items = {}
    for label in (LABEL, OWNER_HOLD):
        for found in labelled(repo, label):
            items.setdefault(found['number'], found)
    for found in pages(f'repos/{repo}/pulls?state=open&per_page=100'):
        number = found.get('number') if isinstance(found, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: a pull request in the list has no number')
        items.setdefault(number, found)
    for found in pages(f'repos/{repo}/issues?state=open&per_page=100'):
        number = found.get('number') if isinstance(found, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: an issue in the list has no number')
        if found.get('pull_request'):
            continue
        body = found.get('body')
        if body is None:
            body = ''
        if not isinstance(body, str):
            raise config.Failure(f'{repo}#{number}: the issue has no body')
        if any(what == _ASK_WAIT for what, _who in triage.wait_lines(body)):
            items.setdefault(number, found)
    for number in sorted(items):
        found = items[number]
        reference = f'{repo}#{number}'
        labels = item_names(found, reference)
        comments, edited = own_comments(repo, number, trusted)
        if edited is not None:
            print(f'{reference} owner {item_url(edited, reference)}')
            continue
        ask = newest_ask(comments, lambda user: trusted_ask(user, trusted))
        if ask is None:
            if LABEL not in labels:
                continue
            author = found.get('user')
            login = author.get('login') if isinstance(author, dict) else None
            if (isinstance(login, str) and trust.author_trusted(login, trusted)
                    and fails_category(found.get('body')) is not None):
                print(f'{reference} architect {item_url(found, reference)}')
            else:
                print(f'{reference} owner no-ask')
            continue
        if ask_ruled(comments, trusted, ask.get('created_at'),
                     UNDATED_RULED if LABEL in labels else ASK_RULED):
            continue
        category = fails_category(ask.get('body'))
        url = item_url(ask, reference)
        if category is None:
            print(f'{reference} owner {url}')
        elif LABEL in labels:
            print(f'{reference} architect {url}')
        elif standing(ask.get('body')) is None:
            print(f'{reference} owner {url}')
        else:
            print(f'{reference} review {url}')
    return 0


def writes(repo, user, bots):
    """True when the author can write to the repository, judged by its permission."""
    if not isinstance(user, dict):
        return False
    login = user.get('login')
    if not isinstance(login, str) or not login:
        return False
    if login.lower() in bots:
        return True
    if user.get('type') != 'User':
        return False
    if not trust.LOGIN.fullmatch(login):
        return False
    permission = gh('api', f'repos/{repo}/collaborators/{login}/permission',
                    '--jq', '.permission').strip()
    return permission in ('admin', 'write')


def gate(target, settings):
    """Keep the label on a valid ask; when a line is missing, keep the label and comment what the
    item lacks; when another account edited a comment, keep the label and comment that another
    account edited a comment.

    Every branch removes a stale `architect-ruled`, so an older ruling cannot release the new
    hold."""
    repo, _, number_text = target.partition('#')
    number = int(number_text)
    reference = f'{repo}#{number}'
    found = item(repo, number)
    labels = item_names(found, reference)
    if LABEL not in labels:
        print(f'{reference} unchanged: no needs-architect')
        return 0
    bots = frozenset(login.lower() for login in settings['trust']['bots'])
    known = {}

    def counts(user):
        login = user.get('login') if isinstance(user, dict) else None
        if login not in known:
            known[login] = writes(repo, user, bots)
        return known[login]

    # Only a comment whose author counts is looked up: a comment by anyone else changes nothing,
    # also when its text changes during this run, and no later run would judge the item again.
    comments = pages(f'repos/{repo}/issues/{number}/comments?per_page=100')
    edited = trust.altered([comment for comment in comments
                            if isinstance(comment, dict) and counts(comment.get('user'))],
                           lambda user: user.get('type') == 'User' and counts(user), run=gh)
    comments = without_reports(comments, bots)
    ask = newest_ask(comments, counts)
    if ask is None:
        text = found.get('body') if counts(found.get('user')) else None
        before = None
    else:
        text = ask.get('body')
        before = ask.get('created_at')
    if edited:
        if RULED in labels:
            gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{RULED}')
            print(f'{reference} removed architect-ruled')
        gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/comments',
           '-f', 'body=' + KEPT.format(lacking=LACKS_OWN_WORDS, step=CHECK_FIRST))
        print(f'{reference} kept needs-architect: another account edited a comment')
        return 0
    missing = lacks(text, earlier_ruling(comments, counts, before))
    if not missing:
        if RULED in labels:
            gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{RULED}')
            print(f'{reference} removed architect-ruled')
        print(f'{reference} kept needs-architect: {fails_category(text)}')
        return 0
    if RULED in labels:
        gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{RULED}')
        print(f'{reference} removed architect-ruled')
    lacking = ' and '.join(missing)
    step = RULE_FIRST if LACKS_FAILS in missing else CHECK_FIRST
    gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/comments',
       '-f', 'body=' + KEPT.format(lacking=lacking, step=step))
    print(f'{reference} kept needs-architect: this item lacks {lacking}')
    return 0


def apply(target, settings, dry_run, trusted=None):
    """Apply a trusted ruling to one item and print the ruling.

    An item carrying `needs-architect` swaps that label for `architect-ruled` when a
    non-provisional trusted ruling is newer than its newest `needs-architect` label event; when it
    also carries `needs-owner` and the same ruling answers its newest trusted, not withdrawn
    `Ask:` and its newest `needs-owner` label event, it removes `needs-owner` in the same step.
    An item carrying only `needs-owner`, or neither label and the ask's `Waits for:` line, needs a
    newest trusted, not withdrawn `Ask:` whose body does not fail the two-way test and a trusted
    ruling, provisional or not, newer than that ask and its newest `needs-owner` label event; it
    removes `needs-owner` alone and never adds `architect-ruled`. Every labelled branch also
    removes the ask's `Waits for:` line from the body, read again before the edit, when the body's
    author is trusted. An item carrying neither label and no ask's `Waits for:` line is left alone
    with no read of its comments or events. An item whose trusted comment another account edited
    is left alone."""
    repo, _, number_text = target.partition('#')
    number = int(number_text)
    reference = f'{repo}#{number}'
    found = item(repo, number)
    labels = item_names(found, reference)
    ask_wait_only = LABEL not in labels and OWNER_HOLD not in labels
    if ask_wait_only and not _has_ask_wait(found.get('body')):
        print(f'{reference} unchanged: no needs-architect or needs-owner')
        return 0
    if trusted is None:
        trusted = trust.load_trust(settings, run=gh)
    events = pages(f'repos/{repo}/issues/{number}/events?per_page=100')
    comments, edited = own_comments(repo, number, trusted)
    if edited is not None:
        print(f'{reference} unchanged: another account edited a comment')
        return 0
    if LABEL in labels:
        ruling = find_ruling(comments, trusted, latest_label_since(events, LABEL))
        if ruling is None:
            print(f'{reference} unchanged: no trusted ruling')
            return 0
        remove_owner = False
        if OWNER_HOLD in labels:
            ask = newest_ask(comments, lambda user: trusted_ask(user, trusted))
            if ask is not None:
                since = ask['created_at']
                label_since = latest_label_since(events, OWNER_HOLD)
                if label_since is not None and label_since > since:
                    since = label_since
                created = next((comment.get('created_at') for comment in comments
                                if isinstance(comment, dict)
                                and comment.get('id') == ruling[0]), None)
                remove_owner = isinstance(created, str) and created > since
        if dry_run:
            print(f'{reference} would remove needs-architect')
            print(f'{reference} would add architect-ruled')
            _edit_ask_wait(repo, number, reference, trusted, True)
            print(f'{reference} would record ruling: {ruling[1]}')
            if remove_owner:
                print(f'{reference} would remove needs-owner')
            return 0
        gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/labels',
           '-f', f'labels[]={RULED}')
        gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}')
        if remove_owner:
            gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{OWNER_HOLD}')
        print(f'{reference} removed needs-architect')
        print(f'{reference} added architect-ruled')
        _edit_ask_wait(repo, number, reference, trusted, False)
        print(f'{reference} record ruling: {ruling[1]}')
        if remove_owner:
            print(f'{reference} removed needs-owner')
        return 0
    ask = newest_ask(comments, lambda user: trusted_ask(user, trusted))
    if ask is None:
        print(f'{reference} unchanged: no ruled ask')
        return 0
    if fails_category(ask.get('body')) is not None:
        print(f'{reference} unchanged: the ask fails the two-way test')
        return 0
    since = ask['created_at']
    if OWNER_HOLD in labels:
        label_since = latest_label_since(events, OWNER_HOLD)
        if label_since is not None and label_since > since:
            since = label_since
    ruling = find_ruling(comments, trusted, since, provisional=True)
    if ruling is None:
        print(f'{reference} unchanged: no trusted ruling')
        return 0
    if dry_run:
        if not ask_wait_only:
            print(f'{reference} would remove needs-owner')
        _edit_ask_wait(repo, number, reference, trusted, True)
        print(f'{reference} would record ruling: {ruling[1]}')
        return 0
    if not ask_wait_only:
        gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{OWNER_HOLD}')
        print(f'{reference} removed needs-owner')
    _edit_ask_wait(repo, number, reference, trusted, False)
    print(f'{reference} record ruling: {ruling[1]}')
    return 0


def pull_request(repo, number):
    """The pull request object, with the fields that `release` reads checked."""
    reference = f'{repo}#{number}'
    out = gh('api', f'repos/{repo}/pulls/{number}')
    try:
        found = json.loads(out or '{}')
    except ValueError:
        raise config.Failure(f'{reference}: the pull request is malformed')
    head = found.get('head') if isinstance(found, dict) else None
    sha = head.get('sha') if isinstance(head, dict) else None
    if not (isinstance(sha, str) and re.fullmatch(r'[0-9a-fA-F]{40}', sha)
            and isinstance(found.get('state'), str)
            and isinstance(found.get('labels'), list)
            and type(found.get('changed_files')) is int
            and 'body' in found and isinstance(found['body'], (str, type(None)))):
        raise config.Failure(f'{reference}: the pull request is malformed')
    return found


def labeler_hold(repo, number, pull, trusted):
    """The time at which a labeler put `needs-architect` on, when its hold is one that a ruling
    given elsewhere may release; otherwise a Failure."""
    reference = f'{repo}#{number}'

    def refuse(why):
        raise config.Failure(f'{reference}: {why}')

    if pull['state'] != 'open':
        refuse('the pull request is not open')
    if not trusted_ask(pull.get('user'), trust.wait_trust(trusted)):
        refuse('its author is not a lane')
    labels = item_names(pull, reference)
    if LABEL not in labels:
        refuse('it does not carry needs-architect')
    if LANE_HOLD in labels:
        refuse('it carries held-by-lane')
    newest = None
    for event in pages(f'repos/{repo}/issues/{number}/events?per_page=100'):
        if not isinstance(event, dict) or event.get('event') != 'labeled':
            continue
        label = event.get('label')
        if not isinstance(label, dict) or label.get('name') != LABEL:
            continue
        if not isinstance(event.get('created_at'), str):
            refuse('no event says who put needs-architect on')
        if newest is None or event['created_at'] >= newest['created_at']:
            newest = event
    actor = newest.get('actor') if newest is not None else None
    login = actor.get('login') if isinstance(actor, dict) else None
    if not isinstance(login, str) or not login:
        refuse('no event says who put needs-architect on')
    if login not in LABELERS:
        refuse(f'{login} put needs-architect on, not a labeler')
    if repo.lower() == RECORD:
        files = pages(f'repos/{repo}/pulls/{number}/files?per_page=100')
        if len(files) != pull['changed_files']:
            refuse(f'read {len(files)} changed files, GitHub counts {pull["changed_files"]}')
        for changed in files:
            filename = changed.get('filename') if isinstance(changed, dict) else None
            status = changed.get('status') if isinstance(changed, dict) else None
            if not isinstance(filename, str) or not isinstance(status, str):
                refuse('a changed file is malformed')
            if status not in ('modified', 'removed') and CORRECTION.fullmatch(filename):
                refuse(f'{filename} adds a correction of error, which only a ruling on this '
                       'pull request releases')
    return newest['created_at']


def clean_review(repo, number, head, held_since, settings, trusted):
    """`(review, covered)` for the newest final review, when it says to merge at `head` and lists
    each change with its ruling; `covered` is a list of `(change, url)`. Otherwise a Failure."""
    reference = f'{repo}#{number}'

    def refuse(why):
        raise config.Failure(f'{reference}: {why}')

    reviews = pages(f'repos/{repo}/pulls/{number}/reviews?per_page=100')
    reviewers = trust.load_review_trust(settings, run=gh)
    final = None
    newest = ''
    for review in reviews:
        if not isinstance(review, dict):
            continue
        body = review.get('body')
        if not (isinstance(body, str) and trusted_ask(review.get('user'), reviewers)):
            continue
        if not any(line.startswith('# Review of ') for line in body.splitlines()[:3]):
            continue
        submitted = review.get('submitted_at')
        submitted = submitted if isinstance(submitted, str) else ''
        if final is None or submitted >= newest:
            final, newest = review, submitted
    if final is None:
        refuse('no final review')
    url = final.get('html_url')
    if final.get('state') not in ('COMMENTED', 'APPROVED'):
        refuse(f'the final review {url} does not stand')
    if final.get('commit_id') != head:
        refuse(f'the final review {url} did not read the head {head}')
    if not newest > held_since:
        refuse(f'the final review {url} is not newer than the label')
    if trust.altered([final], lambda user: trust.human_member(user, trusted), run=gh):
        refuse(f'another account edited the final review {url}')
    lines = final['body'].splitlines()
    verdicts = [line[len('**Verdict:**'):].strip() for line in lines
                if line.startswith('**Verdict:**')]
    if len(verdicts) != 1 or verdicts[0] not in MERGES:
        refuse(f'the final review {url} does not say to merge')
    one_ruling = f'the final review {url} has a line that does not name one ruling: '
    for line in lines:
        if LOOSE.match(line) and not line.startswith(('Covered by a ruling:', UNCOVERED)):
            refuse(one_ruling + line)
    covered = []
    for line in lines:
        if not line.startswith('Covered by a ruling:'):
            continue
        match = COVERED.fullmatch(line)
        if match is None or '#issuecomment-' in match.group(1):
            refuse(one_ruling + line)
        covered.append((match.group(1), match.group(2)))
    uncovered = [line[len(UNCOVERED):].strip() for line in lines if line.startswith(UNCOVERED)]
    if uncovered != ['none']:
        refuse(f'the final review {url} does not say that every change is covered')
    if not covered:
        refuse(f'the final review {url} names no covered change')
    return final, covered


def named_ruling(url, pull, reference, settings, trusted):
    """A Failure unless the pull request links the comment at `url` and it is the decision
    maker's ruling, as he left it."""

    def refuse(why):
        raise config.Failure(f'{reference}: {why}')

    if not re.search(re.escape(url) + r'(?![0-9])', pull['body'] or ''):
        refuse(f'its body does not link {url}')
    owner, name, comment_id = re.fullmatch(COMMENT_URL, url).groups()
    if owner.lower() not in [org.lower() for org in settings['trust']['organizations']]:
        refuse(f'{url} is outside the trusted organizations')
    out = gh('api', f'repos/{owner}/{name}/issues/comments/{comment_id}')
    try:
        comment = json.loads(out or '{}')
    except ValueError:
        comment = None
    if not isinstance(comment, dict) or comment.get('html_url') != url:
        refuse(f"{url} is not the comment's own address")
    decision_maker = settings['governance']['decision_maker'].lower()

    def decides(user):
        return (isinstance(user, dict) and trust.human_member(user, trusted)
                and user['login'].lower() == decision_maker)

    if not decides(comment.get('user')):
        refuse(f'{url} is not by the decision maker')
    if trust.altered([comment], decides, run=gh):
        refuse(f'another account edited {url}')
    if find_ruling([comment], trusted, None) is None:
        refuse(f'{url} holds no ruling that is not provisional')


def apply_pending(settings, dry_run=False):
    """Apply every trusted ruling pending on an open item of the trusted organizations."""
    trusted = trust.load_trust(settings, run=gh)
    owners = []
    for organization in sorted(settings['trust']['organizations']):
        owners += ['--owner', organization]
    items = {}
    for label in (LABEL, OWNER_HOLD):
        out = gh('search', 'issues', *owners, '--label', label, '--state', 'open',
                 '--include-prs', '--limit', '200', '--json', 'number,repository,labels')
        try:
            listed = json.loads(out or '[]')
        except (ValueError, TypeError):
            raise config.Failure('the search answer is not JSON')
        if not isinstance(listed, list):
            raise config.Failure('the search answer is not a list')
        for found in listed:
            number = found.get('number') if isinstance(found, dict) else None
            repository = found.get('repository') if isinstance(found, dict) else None
            labels = found.get('labels') if isinstance(found, dict) else None
            name = repository.get('nameWithOwner') if isinstance(repository, dict) else None
            if (type(number) is not int or number < 1 or not isinstance(name, str)
                    or not REPOSITORY.fullmatch(name) or not isinstance(labels, list)):
                raise config.Failure('the search answer is malformed')
            names = {entry.get('name') for entry in labels
                     if isinstance(entry, dict) and isinstance(entry.get('name'), str)}
            items.setdefault((name, number), names)
    out = gh('search', 'issues', '"a ruling on this issue\'s ask"', *owners, '--state', 'open',
             '--match', 'body', '--limit', '200', '--json', 'number,repository,labels,body')
    try:
        listed = json.loads(out or '[]')
    except (ValueError, TypeError):
        raise config.Failure('the search answer is not JSON')
    if not isinstance(listed, list):
        raise config.Failure('the search answer is not a list')
    for found in listed:
        number = found.get('number') if isinstance(found, dict) else None
        repository = found.get('repository') if isinstance(found, dict) else None
        labels = found.get('labels') if isinstance(found, dict) else None
        body = found.get('body') if isinstance(found, dict) else None
        if body is None:
            body = ''
        name = repository.get('nameWithOwner') if isinstance(repository, dict) else None
        if (type(number) is not int or number < 1 or not isinstance(name, str)
                or not REPOSITORY.fullmatch(name) or not isinstance(labels, list)
                or not isinstance(body, str)):
            raise config.Failure('the search answer is malformed')
        names = {entry.get('name') for entry in labels
                 if isinstance(entry, dict) and isinstance(entry.get('name'), str)}
        if LABEL not in names and OWNER_HOLD not in names and not _has_ask_wait(body):
            continue
        items.setdefault((name, number), names)
    by_repo = {}
    for (repo, number), names in items.items():
        by_repo.setdefault(repo, {})[number] = names
    pending = []
    for repo in sorted(by_repo):
        pending.extend(_pending_refs(repo, by_repo[repo], trusted))
    for reference, _text in pending:
        apply(reference, settings, dry_run, trusted=trusted)
    word = 'would apply' if dry_run else 'applied'
    print(f'rulings {len(pending)} {word}')
    return 0


def release(target, settings, dry_run):
    """Remove a labeler's `needs-architect` when a final review at the head names a ruling of the
    architect for each change. `architect-ruled` is never added."""
    repo, _, number_text = target.partition('#')
    number = int(number_text)
    reference = f'{repo}#{number}'
    organizations = [org.lower() for org in settings['trust']['organizations']]
    if repo.partition('/')[0].lower() not in organizations:
        raise config.Failure(f'{reference}: not a repository of the trusted organizations')
    trusted = trust.load_trust(settings, run=gh)
    pull = pull_request(repo, number)
    held_since = labeler_hold(repo, number, pull, trusted)
    comments, edited = own_comments(repo, number, trusted)
    if edited is not None:
        raise config.Failure(f'{reference}: another account edited a comment')
    ask = newest_ask(comments, lambda user: trusted_ask(user, trusted))
    if ask is not None and not ask_ruled(comments, trusted, ask.get('created_at')):
        raise config.Failure(f'{reference}: the ask {ask.get("html_url")} waits for its ruling')
    for comment in comments:
        if not (isinstance(comment, dict) and isinstance(comment.get('body'), str)
                and comment['body'].startswith('Ask:')
                and trusted_ask(comment.get('user'), trusted)
                and not withdrawn(comment, comments, lambda user: trusted_ask(user, trusted))
                and fails_category(comment['body']) is not None):
            continue
        created = comment.get('created_at')
        if not isinstance(created, str) or find_ruling(comments, trusted, created) is None:
            raise config.Failure(f'{reference}: the ask {comment.get("html_url")} waits for a '
                                 'ruling of the architect')
    head = pull['head']['sha']
    review, covered = clean_review(repo, number, head, held_since, settings, trusted)
    urls = list(dict.fromkeys(url for _, url in covered))
    for url in urls:
        named_ruling(url, pull, reference, settings, trusted)
    if ask_ruled(comments, trusted, review['submitted_at']):
        raise config.Failure(f'{reference}: the final review {review.get("html_url")} is older '
                             'than a ruling on this pull request')
    if dry_run:
        print(f'{reference} would release needs-architect at {head}: {", ".join(urls)}')
        return 0
    text = '\n'.join([
        f'Hold released under a ruling: `needs-architect` comes off at {head}.',
        '',
        f'The final review {review.get("html_url")} read this head. It lists each change that '
        'needs the architect with the ruling of his that names it, and finds no other:',
        '',
        *(f'- {change}; {url}' for change, url in covered),
        '',
        'The next commit ends this release: `architect-ruled` is not added, so the labeler '
        'judges that commit again.',
    ])
    gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/comments', '-f', f'body={text}')
    try:
        gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}')
    except config.Failure:
        raise config.Failure(f'{reference}: needs-architect was not removed, though the comment '
                             'says so')
    try:
        moved = pull_request(repo, number)['head']['sha'] != head
    except config.Failure:
        moved = True
    if moved:
        try:
            gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/labels',
               '-f', f'labels[]={LABEL}')
        except config.Failure:
            raise config.Failure(f'{reference}: the head moved during the release and '
                                 'needs-architect is OFF: put it back on')
        raise config.Failure(f'{reference}: the head moved during the release, so '
                             'needs-architect is back on')
    print(f'{reference} released needs-architect at {head}')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    dry_run = '--dry-run' in argv
    words = [word for word in argv if word != '--dry-run']
    if words and words[0] in ('asks', 'gate') and dry_run:
        print(USAGE, file=sys.stderr)
        return 2
    if len(words) == 2 and words[0] == 'pending' and REPOSITORY.fullmatch(words[1]):
        try:
            return pending(words[1], config.load())
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    if words == ['apply-pending']:
        try:
            return apply_pending(config.load(), dry_run)
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    if len(words) == 2 and words[0] == 'apply' and TARGET.fullmatch(words[1]):
        try:
            return apply(words[1], config.load(), dry_run)
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    if len(words) == 2 and words[0] == 'release' and TARGET.fullmatch(words[1]):
        try:
            return release(words[1], config.load(), dry_run)
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    if len(words) == 2 and words[0] == 'asks' and REPOSITORY.fullmatch(words[1]):
        try:
            return asks(words[1], config.load())
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    if len(words) == 2 and words[0] == 'gate' and TARGET.fullmatch(words[1]):
        try:
            return gate(words[1], config.load())
        except config.Failure as err:
            print(f'ruling.py: {err}', file=sys.stderr)
            return 1
    print(USAGE, file=sys.stderr)
    return 2


def release_cases():
    """The self-test cases of `release`, as `(name, got, want)`, with a fake GitHub of their own."""
    target = 'partsfoundry/crate#7'
    head = 'a' * 40
    older = 'c' * 40
    removed_url = 'https://github.com/nifeos/agent_workflow/issues/555#issuecomment-801'
    edit_url = 'https://github.com/nifeos/record/issues/898#issuecomment-802'
    other_url = 'https://github.com/other/repo/issues/1#issuecomment-803'
    elsewhere_url = 'https://github.com/nifeos/agent_workflow/issues/554#issuecomment-801'
    pull_url = 'https://github.com/nifeos/agent_workflow/pull/555#issuecomment-801'
    ask_url = 'https://github.com/partsfoundry/crate/pull/7#issuecomment-901'
    review_url = 'https://github.com/partsfoundry/crate/pull/7#pullrequestreview-700'
    none = 'Not covered by a ruling: none'
    first = f'Covered by a ruling: a removed method; {removed_url}'
    second = f'Covered by a ruling: an edit of decision 5; {edit_url}'
    app = {'__typename': 'Bot', 'login': 'nifeos-agents'}
    member_editor = {'__typename': 'User', 'login': 'member'}

    def user(login, kind='User'):
        return {'login': login, 'type': kind}

    def comment(comment_id, url, body, at='2027-01-02T00:00:00Z', login='calef'):
        return {'id': comment_id, 'node_id': f'C{comment_id}', 'html_url': url, 'body': body,
                'created_at': at, 'user': user(login), 'editor': None}

    def review_body(*lines, verdict='merge as is'):
        return '\n'.join([f'# Review of {target}', '', f'**Verdict:** {verdict}', '',
                          '## Changes that a ruling covers', '', *lines, ''])

    def review(review_id=700, body=None, commit=head, at='2027-01-03T00:00:00Z'):
        return {'node_id': f'R{review_id}', 'html_url': review_url,
                'body': review_body(first, second, none) if body is None else body,
                'commit_id': commit, 'submitted_at': at, 'state': 'COMMENTED',
                'user': user('member'), 'editor': None}

    def labeled(actor='github-actions[bot]', at='2027-01-01T00:00:00Z'):
        return {'event': 'labeled', 'created_at': at, 'label': {'name': LABEL},
                'actor': {'login': actor}}

    valid = {
        'target': target,
        'pull': {'state': 'open', 'head': {'sha': head}, 'changed_files': 1,
                 'labels': [{'name': LABEL}], 'user': user('member'),
                 'body': f'Ruled: {removed_url} and {edit_url}\n'},
        'events': [labeled()],
        'comments': [],
        'reviews': [review()],
        'rulings': {
            'nifeos/agent_workflow/801': comment(801, removed_url, 'Ruling: Remove it.'),
            'nifeos/record/802': comment(802, edit_url, 'Ruling: Edit it.'),
            'other/repo/803': comment(803, other_url, 'Ruling: Yes.'),
        },
        'files': [{'filename': 'design/decisions/1.md', 'status': 'modified'}],
        'fail': (),
        'later_head': head,
        'dry': False,
    }

    def run(world):
        repo, _, number = world['target'].partition('#')
        calls, made = [], []
        pull_reads = []

        def fail(what):
            if what in world['fail']:
                raise config.Failure(f'no {what}')

        def nodes(ids):
            found = [*world['comments'], *world['reviews'], *world['rulings'].values()]
            return json.dumps([
                {'id': one['node_id'], 'body': one['body'],
                 'lastEditedAt': one['editor'] and '2027-03-01T00:00:00Z',
                 'author': {'__typename': 'User', 'login': one['user']['login']},
                 'editor': one['editor']}
                for one in found if one['node_id'] in ids])

        def fake(*args):
            calls.append(args)
            base = f'repos/{repo}'
            if args[:2] == ('api', 'graphql'):
                fail('edit record')
                return nodes({word[len('ids[]='):] for word in args if word.startswith('ids[]=')})
            if args[:2] == ('api', '--paginate') and args[2].startswith('orgs/'):
                return 'calef\nmember\n'
            if args[:3] == ('api', '--paginate', '--slurp'):
                kinds = {f'{base}/issues/{number}/events?per_page=100': 'events',
                         f'{base}/issues/{number}/comments?per_page=100': 'comments',
                         f'{base}/pulls/{number}/reviews?per_page=100': 'reviews',
                         f'{base}/pulls/{number}/files?per_page=100': 'files'}
                if args[3] in kinds:
                    fail(kinds[args[3]])
                    return json.dumps([world[kinds[args[3]]]])
            if args == ('api', f'{base}/pulls/{number}'):
                pull_reads.append(args)
                fail('pull request')
                pull = copy.deepcopy(world['pull'])
                if len(pull_reads) > 1:
                    fail('second read')
                    pull['head']['sha'] = world['later_head']
                return json.dumps(pull)
            found = re.fullmatch(r'repos/(.+)/issues/comments/([0-9]+)', args[1])
            if len(args) == 2 and found is not None:
                key = f'{found.group(1)}/{found.group(2)}'
                if key in world['rulings']:
                    fail('ruling comment')
                    return json.dumps(world['rulings'][key])
            if args[:4] == ('api', '--method', 'POST', f'{base}/issues/{number}/comments'):
                made.append(args)
                return ''
            if args[:4] == ('api', '--method', 'POST', f'{base}/issues/{number}/labels'):
                made.append(args)
                fail('POST of the label')
                return ''
            if args[:3] == ('api', '-X', 'DELETE') and args[3].startswith(
                    f'{base}/issues/{number}/labels/'):
                made.append(args)
                fail('DELETE')
                return ''
            raise config.Failure(f'unexpected call {args}')

        saved_gh = gh
        saved_env = os.environ.pop(config.ENV, None)
        globals()['gh'] = fake
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(['release', world['target'],
                             *(['--dry-run'] if world['dry'] else [])])
        finally:
            globals()['gh'] = saved_gh
            if saved_env is not None:
                os.environ[config.ENV] = saved_env
        return (code, out.getvalue(), err.getvalue(), made), calls

    def released_text(pairs=None):
        pairs = pairs or [first, second]
        return '\n'.join([
            f'Hold released under a ruling: `needs-architect` comes off at {head}.',
            '',
            f'The final review {review_url} read this head. It lists each change that needs the '
            'architect with the ruling of his that names it, and finds no other:',
            '',
            *(f'- {line[len("Covered by a ruling: "):]}' for line in pairs),
            '',
            'The next commit ends this release: `architect-ruled` is not added, so the labeler '
            'judges that commit again.',
        ])

    def posted(repo='partsfoundry/crate', pairs=None):
        return ('api', '--method', 'POST', f'repos/{repo}/issues/7/comments',
                '-f', f'body={released_text(pairs)}')

    def deleted(repo='partsfoundry/crate'):
        return ('api', '-X', 'DELETE', f'repos/{repo}/issues/7/labels/{LABEL}')

    restored = ('api', '--method', 'POST', 'repos/partsfoundry/crate/issues/7/labels',
                '-f', f'labels[]={LABEL}')

    def done(reference=target, repo='partsfoundry/crate', pairs=None):
        return (0, f'{reference} released needs-architect at {head}\n', '',
                [posted(repo, pairs), deleted(repo)])

    def refused(message, made=(), reference=target):
        return (1, '', f'ruling.py: {reference}: {message}\n', list(made))

    def change(edit):
        world = copy.deepcopy(valid)
        edit(world)
        return world

    cases = []

    def case(name, edit, want):
        cases.append((f'release: {name}', run(change(edit))[0], want))

    def body_of(*lines, **verdict):
        def edit(world):
            world['reviews'][0]['body'] = review_body(*lines, **verdict)
        return edit

    def put(*path_and_value):
        *path, key, value = path_and_value

        def edit(world):
            for step in path:
                world = world[step]
            world[key] = value
        return edit

    def both(*edits):
        def edit(world):
            for one in edits:
                one(world)
        return edit

    case('released', lambda world: None, done())

    shared = f'Covered by a ruling: a removed trait; {removed_url}'
    got, calls = run(change(body_of(first, shared, none)))
    reads_of_it = [call for call in calls if call[-1].endswith('/issues/comments/801')]
    cases.append(('release: released with one ruling for two changes', (got, len(reads_of_it)),
                  (done(pairs=[first, shared]), 1)))

    case('dry run', put('dry', True),
         (0, f'{target} would release needs-architect at {head}: {removed_url}, {edit_url}\n',
          '', []))

    at = f'the final review {review_url} '
    unnamed = refused(at + 'does not say that every change is covered')
    case('an unnamed break',
         body_of(first, second, 'Not covered by a ruling: the removed method x'), unnamed)
    case('both answers', body_of(first, second, none, 'Not covered by a ruling: x'), unnamed)
    case('no Not covered line', body_of(first, second), unnamed)
    case('no covered line', body_of(none), refused(at + 'names no covered change'))

    def loose(name, line):
        case(name, body_of(first, second, none, line),
             refused(at + f'has a line that does not name one ruling: {line}'))

    loose('a covered line with no link', 'Covered by a ruling: x; see above')
    loose('a covered line with two rulings',
          f'Covered by a ruling: x; {removed_url}; {edit_url}')
    loose('a covered line in a list', '- Covered by a ruling: y; see above')
    loose('a covered line in bold', '**Covered by a ruling:** y; see above')
    loose('an uncovered line in a list', '- Not covered by a ruling: y')
    loose('an uncovered line as a heading', '### Not covered by a ruling: y')
    loose('an uncovered line in a table', '| Not covered by a ruling: y |')
    loose('an uncovered line partly bold', '**Not** covered by a ruling: y')

    stale = refused(at + f'did not read the head {head}')
    case('an older head', put('reviews', 0, 'commit_id', older), stale)
    case('a newer review at an older head',
         lambda world: world['reviews'].append(
             review(701, commit=older, at='2027-01-04T00:00:00Z')), stale)
    case('older than the label', put('events', [labeled(at='2027-01-04T00:00:00Z')]),
         refused(at + 'is not newer than the label'))
    case('a review by a stranger', put('reviews', 0, 'user', user('stranger')),
         refused('no final review'))
    case('a dismissed review', put('reviews', 0, 'state', 'DISMISSED'),
         refused(at + 'does not stand'))
    case('a review that another account edited', put('reviews', 0, 'editor', app),
         refused(f'another account edited the final review {review_url}'))
    no_merge = refused(at + 'does not say to merge')
    case('verdict needs the architect',
         body_of(first, second, none, verdict='needs the architect'), no_merge)
    case('a verdict with a condition',
         body_of(first, second, none, verdict='merge as is, once the hold is ruled'), no_merge)

    unlinked = refused(f'its body does not link {edit_url}')
    case('not linked', put('pull', 'body', f'Ruled: {removed_url}\n'), unlinked)
    case('linked as the start of a longer number',
         put('pull', 'body', f'Ruled: {removed_url} and {edit_url}9\n'), unlinked)

    def ruling(field, value):
        return put('rulings', 'nifeos/agent_workflow/801', field, value)

    no_ruling = refused(f'{removed_url} holds no ruling that is not provisional')
    case('a provisional ruling', ruling('body', 'Ruling: B (provisional)'), no_ruling)
    case('a ruling quoted in an ask', ruling('body', 'Ask: which?\n\nRuling: B'), no_ruling)
    case('a ruling by another member', ruling('user', user('member')),
         refused(f'{removed_url} is not by the decision maker'))
    case('a ruling edited by another member', ruling('editor', member_editor),
         refused(f'another account edited {removed_url}'))

    def linked(url):
        return both(body_of(f'Covered by a ruling: x; {url}', none),
                    put('pull', 'body', f'Ruled: {url}\n'))

    case('a ruling outside the organizations', linked(other_url),
         refused(f'{other_url} is outside the trusted organizations'))
    case('a comment of another item', linked(elsewhere_url),
         refused(f"{elsewhere_url} is not the comment's own address"))
    case('a pull link to a comment on an issue', linked(pull_url),
         refused(f"{pull_url} is not the comment's own address"))

    case('a label that a person put on', put('events', [labeled(actor='calef')]),
         refused('calef put needs-architect on, not a labeler'))
    case('held-by-lane', put('pull', 'labels', [{'name': LABEL}, {'name': LANE_HOLD}]),
         refused('it carries held-by-lane'))
    case('no label', put('pull', 'labels', []), refused('it does not carry needs-architect'))
    case('closed', put('pull', 'state', 'closed'), refused('the pull request is not open'))
    outside = refused('its author is not a lane')
    case('an outside author', put('pull', 'user', user('stranger')), outside)
    case('Dependabot', put('pull', 'user', user('dependabot[bot]', 'Bot')), outside)

    def said(comment_id, body, at, url=None):
        return comment(comment_id, url or f'{ask_url}{comment_id}', body, at=at)

    asked = said(901, 'Ask: which?', '2027-01-02T00:00:00Z', url=ask_url)
    case('a waiting ask', put('comments', [asked]),
         refused(f'the ask {ask_url} waits for its ruling'))
    case('a ruled ask',
         put('comments', [asked, said(902, 'Ruling: yes', '2027-01-02T01:00:00Z')]), done())
    after = refused(at + 'is older than a ruling on this pull request')
    for form, body in (('a line', 'Ruling: no'), ('a heading', '## Ruling\n\nNo.')):
        case(f'a ruling after the final review, as {form}',
             put('comments', [asked, said(902, body, '2027-01-04T00:00:00Z')]), after)
    case('a withdrawn ask',
         put('comments', [asked, said(902, f'Ask withdrawn: {ask_url}', '2027-01-02T01:00:00Z')]),
         done())

    claimed = said(901, 'Ask: which?\n\nFails the two-way test: public name; it names.',
                   '2027-01-02T00:00:00Z', url=ask_url)
    unruled = refused(f'the ask {ask_url} waits for a ruling of the architect')
    case('an ask of the architect under an answer to a later ask',
         put('comments', [claimed, said(902, 'Ask: and this?', '2027-01-02T01:00:00Z'),
                          said(903, 'Ruling: B (provisional)', '2027-01-02T02:00:00Z')]), unruled)
    case('an ask of the architect with a provisional ruling',
         put('comments', [claimed, said(902, 'Ruling: A (provisional)', '2027-01-02T01:00:00Z')]),
         unruled)
    case('an ask of the architect that he ruled',
         put('comments', [claimed, said(902, 'Ruling: A', '2027-01-02T01:00:00Z')]), done())
    case('a withdrawn ask of the architect',
         put('comments', [claimed,
                          said(902, f'Ask withdrawn: {ask_url}', '2027-01-02T01:00:00Z')]),
         done())
    theirs = said(904, claimed['body'], '2027-01-01T12:00:00Z')
    theirs['user'] = user('stranger')
    case('an ask of the architect by a stranger', put('comments', [theirs]), done())
    undated = dict(claimed, created_at=None)
    case('an ask of the architect with no time',
         put('comments', [undated, said(902, 'Ask: and this?', '2027-01-02T01:00:00Z'),
                          said(903, 'Ruling: B', '2027-01-02T02:00:00Z')]), unruled)
    case('a label that a person put on again',
         put('events', [labeled(), labeled(actor='calef', at='2027-01-02T00:00:00Z')]),
         refused('calef put needs-architect on, not a labeler'))
    case('two verdicts',
         body_of(first, second, none, '**Verdict:** needs the architect'), no_merge)
    edited_comment = said(902, 'Hello.', '2027-01-02T00:00:00Z')
    edited_comment['editor'] = app
    case('a comment that another account edited', put('comments', [edited_comment]),
         refused('another account edited a comment'))
    loose('an uncovered line bold up to covered', '**Not covered** by a ruling: y')
    loose('an uncovered line in a task list', '- [ ] Not covered by a ruling: y')

    case('nifeos/nife', put('target', 'nifeos/nife#7'), done('nifeos/nife#7', 'nifeos/nife'))
    got, calls = run(change(put('target', 'other/crate#7')))
    cases.append(('release: a repository outside the organizations', (got, calls),
                  (refused('not a repository of the trusted organizations',
                           reference='other/crate#7'), [])))
    case('a hold that nife-smelter[bot] put on',
         put('events', [labeled(actor='nife-smelter[bot]')]), done())

    record = put('target', 'nifeos/record#7')
    case('nifeos/record, decision edit', record, done('nifeos/record#7', 'nifeos/record'))
    correction = put('files', [{'filename': 'notes/coes/2027-01-01-x.md', 'status': 'added'}])
    for name, other in (('a new correction of error', 'nifeos/record#7'),
                        ('a new correction of error on nifeos/Record', 'nifeos/Record#7')):
        case(f'nifeos/record, {name}', both(put('target', other), correction),
             refused('notes/coes/2027-01-01-x.md adds a correction of error, which only a ruling '
                     'on this pull request releases', reference=other))
    case('nifeos/record, files cut short', both(record, put('pull', 'changed_files', 2)),
         refused('read 1 changed files, GitHub counts 2', reference='nifeos/record#7'))

    for what in ('pull request', 'events', 'comments', 'reviews', 'ruling comment',
                 'edit record'):
        case(f'a failed read of the {what}', put('fail', (what,)),
             (1, '', f'ruling.py: no {what}\n', []))

    moved = refused('the head moved during the release, so needs-architect is back on',
                    [posted(), deleted(), restored])
    case('the head moves', put('later_head', older), moved)
    case('the second read fails', put('fail', ('second read',)), moved)
    case('the DELETE fails', put('fail', ('DELETE',)),
         refused('needs-architect was not removed, though the comment says so',
                 [posted(), deleted()]))
    case('the head moves and the POST fails',
         both(put('later_head', older), put('fail', ('POST of the label',))),
         refused('the head moved during the release and needs-architect is OFF: put it back on',
                 [posted(), deleted(), restored]))
    return cases


def selftest():
    member = {'login': 'member', 'type': 'User'}
    stranger = {'login': 'stranger', 'type': 'User'}
    bot = {'login': 'github-actions[bot]', 'type': 'Bot'}
    unlisted_bot = {'login': 'renovate[bot]', 'type': 'Bot'}
    broken = {'login': 'broken', 'type': 'User'}

    def event(name, at, label=None):
        found = {'event': name, 'created_at': at}
        if label is not None:
            found['label'] = {'name': label}
        return found

    def comment(comment_id, at, body, user=member, url=None, editor=None, later=None):
        return {'id': comment_id, 'created_at': at, 'body': body, 'user': user,
                'node_id': f'{comment_id} {body}', 'editor': editor, 'later': later or body,
                'html_url': url or f'https://github.com/o/r/issues/0#issuecomment-{comment_id}'}

    found_items = {}
    label_lists = {}
    pull_lists = {}
    permissions = {}

    def add(repo, number, labels=(), body='', user=stranger, events=(), comments=(),
            pull_request=None):
        found_items[(repo, number)] = {
            'number': number, 'labels': list(labels), 'body': body, 'user': user,
            'events': [list(page) for page in events],
            'comments': [list(page) for page in comments],
            'html_url': f'https://github.com/{repo}/issues/{number}',
            **({} if pull_request is None else {'pull_request': pull_request}),
        }

    def listing(repo, label, numbers):
        label_lists[(repo, label)] = list(numbers)

    def pulls(repo, numbers):
        pull_lists[repo] = list(numbers)

    def can(repo, login, permission):
        permissions[(repo, login)] = permission

    quoted = [comment(201, '2027-01-06T00:00:00Z', 'Ruling:  \nUse option E.'),
              comment(202, '2027-01-06T00:00:00Z',
                      'Ruling: \nRuling: Use option E.'),
              comment(203, '2027-01-06T00:00:00Z', 'Ruling: Use option E.\r\n')]
    calls = []
    writes = []

    def item_of(repo, number):
        found = found_items.get((repo, number))
        if found is None:
            raise config.Failure(f'unexpected item {repo}#{number}')
        return {'number': number,
                'labels': [{'name': name} for name in found['labels']],
                'body': found['body'], 'user': found['user'],
                'html_url': found['html_url'],
                **({} if 'pull_request' not in found
                   else {'pull_request': found['pull_request']})}

    def edits(ids):
        found = [one for item in found_items.values() for page in item['comments'] for one in page
                 if isinstance(one, dict) and one.get('node_id') in ids]
        return json.dumps([
            {'id': one['node_id'], 'body': one['later'] or '',
             'lastEditedAt': one['editor'] and '2027-03-01T00:00:00Z',
             'author': {'__typename': 'User', 'login': 'member'}, 'editor': one['editor']}
            for one in found])

    def fake(*args):
        calls.append(args)
        if args[:2] == ('search', 'issues'):
            if '--label' in args:
                label = args[args.index('--label') + 1]
                repos = sorted({repo for (repo, name), numbers in label_lists.items()
                                if name == label and numbers})
                if '--include-prs' not in args:
                    repos = [repo for repo in repos if repo != 'o/pronly']
                return json.dumps([
                    {'number': number, 'repository': {'nameWithOwner': repo},
                     'labels': [{'name': name}
                                for name in found_items[(repo, number)]['labels']]}
                    for repo in repos for number in label_lists.get((repo, label), [])])
            return json.dumps([
                {'number': number, 'repository': {'nameWithOwner': repo},
                 'labels': [{'name': name} for name in found['labels']],
                 'body': found['body']}
                for (repo, number), found in sorted(found_items.items())
                if _has_ask_wait(found['body'])])
        if args[:2] == ('api', 'graphql'):
            return edits({word[len('ids[]='):] for word in args if word.startswith('ids[]=')})
        if args[:3] == ('api', '--paginate', '--slurp'):
            path = args[3]
            page = re.fullmatch(
                r'repos/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/issues/([0-9]+)/'
                r'(events|comments)\?per_page=100', path)
            if page is not None:
                repo, number, kind = page.group(1), int(page.group(2)), page.group(3)
                found = found_items.get((repo, number))
                if found is None:
                    raise config.Failure(f'unexpected path {path}')
                return json.dumps(found[kind])
            page = re.fullmatch(
                r'repos/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/pulls\?state=open&per_page=100',
                path)
            if page is not None:
                repo = page.group(1)
                return json.dumps([[item_of(repo, number)
                                    for number in pull_lists.get(repo, [])]])
            page = re.fullmatch(
                r'repos/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/issues\?state=open&per_page=100',
                path)
            if page is not None:
                repo = page.group(1)
                return json.dumps([[item_of(repo, number)
                                    for (name, number) in sorted(found_items)
                                    if name == repo]])
            raise config.Failure(f'unexpected path {path}')
        if args[:2] == ('api', '--paginate'):
            return 'member\n'
        if args[:2] in (('api', '-X'), ('api', '--method')):
            writes.append(args)
            return ''
        if args[:2] == ('issue', 'edit'):
            writes.append(args)
            return ''
        listed = re.fullmatch(
            r'repos/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/issues\?state=open&labels=([^&]+)'
            r'&per_page=100', args[1]) if len(args) == 2 and args[0] == 'api' else None
        if listed is not None:
            repo, label = listed.group(1), listed.group(2)
            return json.dumps([item_of(repo, number)
                               for number in label_lists.get((repo, label), [])])
        permission = re.fullmatch(
            r'repos/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/collaborators/([^/]+)/permission',
            args[1]) if len(args) == 4 and args[0] == 'api' else None
        if permission is not None and args[2:] == ('--jq', '.permission'):
            value = permissions.get((permission.group(1), permission.group(2)), 'read')
            if isinstance(value, config.Failure):
                raise value
            return value + '\n'
        found = re.fullmatch(
            r'repos/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/issues/([0-9]+)',
            args[1]) if len(args) == 2 and args[0] == 'api' else None
        if found is not None:
            return json.dumps(item_of(found.group(1), int(found.group(2))))
        raise config.Failure(f'unexpected call {args}')

    add('o/pronly', 7, [LABEL], pull_request={'url': 'https://github.com/o/pronly/pull/7'},
        comments=[[comment(700, '2027-01-01T01:00:00Z', 'Ruling: Use option B.')]])
    listing('o/pronly', LABEL, [7])
    add('o/r', 7, [LABEL], events=[
        [event('labeled', '2027-01-01T00:00:00Z', LABEL),
         event('labeled', '2027-01-01T04:00:00Z', 'triaged')]], comments=[
        [comment(101, '2027-01-01T01:00:00Z', 'Ruling: Use option B.')],
        [comment(102, '2027-01-01T02:00:00Z', 'Ruling: Use option C.', stranger),
         comment(105, '2027-01-01T03:00:00Z', 'Ruling: Use option D.', bot)]])
    add('o/r', 31, [LABEL], events=[[event('labeled', '2027-01-01T00:00:00Z', LABEL)]],
        comments=[[comment(103, '2027-01-02T00:00:00Z', 'Ruling: Do not apply this.',
                           stranger)]])
    add('o/r', 9, [LABEL], events=[[event('labeled', '2027-01-05T00:00:00Z', LABEL)]],
        comments=[[comment(106, '2027-01-04T00:00:00Z', 'Ruling: Old answer.')]])
    add('o/r', 10, [LABEL], events=[[event('labeled', '2027-01-05T00:00:00Z', LABEL)]],
        comments=[[comment(107, '2027-01-05T01:00:00Z',
                           'Ask: which option?\n\nRuling: Quoted answer.')]])
    add('o/r', 8, comments=[[comment(104, '2027-01-01T01:00:00Z', 'Ruling: Ignored.')]])
    add('o/r', 11, [LABEL], events=[[event('labeled', '2027-01-05T00:00:00Z', LABEL)]],
        comments=[[comment(111, '2027-01-05T01:00:00Z',
                           'Ruling: Use option B. (provisional)')]])
    add('o/r', 12, [LABEL], events=[[event('labeled', '2027-01-05T00:00:00Z', LABEL)]],
        comments=[[comment(112, '2027-01-05T01:00:00Z', 'Ruling: A (provisional).')]])
    add('o/r', 13, [LABEL], events=[[event('labeled', '2027-01-05T00:00:00Z', LABEL)]],
        comments=[[comment(113, '2027-01-05T01:00:00Z',
                           'Ruling: A (provisional), correcting the earlier ruling.')]])
    add('o/r', 14, [LABEL], events=[[event('labeled', '2027-01-05T00:00:00Z', LABEL)]],
        comments=[[comment(114, '2027-01-05T01:00:00Z',
                           'Ruling: A, provisional (2027-01-05 UTC). Keep it.')]])
    listing('o/r', LABEL, [31, 10, 7, 9, 11, 12, 13, 14])

    second = '\n\nStanding rulings: #1; it is silent.'
    app = {'__typename': 'Bot', 'login': 'nifeos-agents'}
    person = {'__typename': 'User', 'login': 'member'}
    whole = 'Ask: which?\n\nFails the two-way test: money; it costs.' + second
    held = [[event('labeled', '2027-01-01T00:00:00Z', LABEL)]]
    add('o/edited', 1, [LABEL], events=held, comments=[[
        comment(901, '2027-01-02T00:00:00Z', 'Ruling: Use option A.'),
        comment(902, '2027-01-03T00:00:00Z', 'Use option C.', editor=app,
                url='u902')]])
    add('o/edited', 2, [LABEL], events=held, comments=[[
        comment(903, '2027-01-02T00:00:00Z', whole, editor=app, url='u903')]])
    add('o/edited', 3, [LABEL], events=held, comments=[[
        comment(904, '2027-01-03T00:00:00Z', 'Ruling: Use option D.', editor=person)]])
    # Asks that `gate` judges: the older one is whole and the newer one lost its opening words, an
    # outsider's comment, one that another writer edited, one that a bot edited, and an outsider's
    # comment whose text changes between the two reads.
    outsider = {'login': 'outsider', 'type': 'User'}
    asked = '2027-01-02T00:00:00Z'
    add('o/edited', 4, [LABEL], events=held, comments=[[
        comment(905, asked, whole), comment(906, '2027-01-03T00:00:00Z', 'Hello.', editor=app)]])
    add('o/edited', 5, [LABEL], comments=[[
        comment(907, asked, whole), comment(908, asked, 'Hello.', user=outsider, editor=app)]])
    add('o/edited', 6, [LABEL], comments=[[
        comment(909, asked, whole, editor={'__typename': 'User', 'login': 'writer'})]])
    add('o/edited', 7, [LABEL], comments=[[
        comment(910, asked, whole, editor={'__typename': 'Bot', 'login': 'github-actions'})]])
    add('o/edited', 8, [LABEL], comments=[[
        comment(911, asked, whole),
        comment(912, asked, 'Hello.', user=outsider, later='Hello again.')]])
    can('o/edited', 'outsider', 'read')
    can('o/edited', 'writer', 'write')
    listing('o/edited', LABEL, [1, 2, 3, 5])
    can('o/edited', 'member', 'admin')
    u41 = 'https://github.com/o/asks/issues/41#issuecomment-410'
    u42 = 'https://github.com/o/asks/issues/42#issuecomment-420'
    u43 = 'https://github.com/o/asks/issues/43#issuecomment-430'
    add('o/asks', 40, [LABEL], comments=[[
        comment(400, '2027-02-01T05:00:00Z', 'Ask: which option?\n\nNo line.'),
        comment(401, '2027-02-01T05:01:00Z', 'Ruling: Do it.')]])
    add('o/asks', 41, [OWNER_HOLD], comments=[[
        comment(410, '2027-02-01T05:00:00Z', 'Ask: which option?\n\nNo line.', url=u41)]])
    add('o/asks', 42, [LABEL], comments=[[
        comment(420, '2027-02-01T05:00:00Z',
                'Ask: which option?\n\nFails the two-way test: money; it costs.', url=u42)]])
    add('o/asks', 43, [OWNER_HOLD], comments=[[
        comment(430, '2027-02-01T05:00:00Z',
                'Ask: which option?\n\nFails the two-way test: security and trust; it does.'
                + second, url=u43)]])
    add('o/asks', 44, [LABEL], user=member,
        body='Fails the two-way test: public name; it names.')
    add('o/asks', 45, [LABEL], user=member, body='An ask without the line.')
    add('o/asks', 46, [LABEL], body='Fails the two-way test: money; it costs.')
    u47 = 'https://github.com/o/asks/issues/47#issuecomment-470'
    ask_wait_line = ("Waits for: a ruling on this issue's ask; "
                     'the repository owner looks again after it is ruled')
    add('o/asks', 47, body=ask_wait_line, comments=[[
        comment(470, '2027-02-01T05:00:00Z', 'Ask: which option?\n\nNo line.', url=u47)]])
    add('o/asks', 48, body=ask_wait_line)
    add('o/asks', 49, body='Waits for: release o/t v1.0; calef looks again Monday', comments=[[
        comment(490, '2027-02-01T05:00:00Z', 'Ask: which option?\n\nNo line.')]])
    add('o/asks', 61)
    listing('o/asks', LABEL, [40, 42, 44, 45, 46])
    listing('o/asks', OWNER_HOLD, [41, 43])
    pulls('o/asks', [61])

    u50 = 'https://github.com/o/mixed/issues/50#issuecomment-500'
    add('o/mixed', 50, [LABEL], comments=[[
        comment(501, '2027-02-01T06:02:00Z', 'Ask: which option?\n\nNo line.', stranger),
        comment(500, '2027-02-01T06:01:00Z',
                'Ask: which option?\n\nFails the two-way test: money; it costs.' + second,
                url=u50)]])
    listing('o/mixed', LABEL, [50])
    can('o/mixed', 'member', 'admin')
    can('o/mixed', 'stranger', 'read')

    u55 = 'https://github.com/o/newest/issues/55#issuecomment-551'
    add('o/newest', 55, [OWNER_HOLD], comments=[[
        comment(550, '2027-02-01T07:01:00Z',
                'Ask: which option?\n\nFails the two-way test: money; it costs.'),
        comment(551, '2027-02-01T07:02:00Z', 'Ask: which option?\n\nNo line.', url=u55)]])
    listing('o/newest', OWNER_HOLD, [55])

    u52 = 'https://github.com/o/rulingheading/issues/52#issuecomment-520'
    u53 = 'https://github.com/o/rulingheading/issues/53#issuecomment-530'
    add('o/rulingheading', 51, [OWNER_HOLD], comments=[[
        comment(510, '2027-01-01T04:06:00Z', 'Ask: which option?\n\nNo line.'),
        comment(511, '2027-01-01T04:07:00Z', '## Ruling (member, 04:07Z)')]])
    add('o/rulingheading', 52, [OWNER_HOLD], comments=[[
        comment(520, '2027-01-01T04:08:00Z', 'Ask: which option?\n\nNo line.', url=u52),
        comment(521, '2027-01-01T04:07:00Z', '## Ruling (member, 04:07Z)')]])
    add('o/rulingheading', 53, [OWNER_HOLD], comments=[[
        comment(530, '2027-01-01T04:06:00Z', 'Ask: which option?\n\nNo line.', url=u53),
        comment(531, '2027-01-01T04:07:00Z', '## Ruling (member, 04:07Z)', stranger)]])
    listing('o/rulingheading', OWNER_HOLD, [51, 52, 53])

    u610 = 'https://github.com/o/pulls/issues/61#issuecomment-610'
    u620 = 'https://github.com/o/pulls/issues/62#issuecomment-620'
    add('o/pulls', 61, comments=[[
        comment(610, '2027-02-01T08:00:00Z', 'Ask: which option?\n\nNo line.', url=u610)]])
    add('o/pulls', 62, [LABEL, OWNER_HOLD], comments=[[
        comment(620, '2027-02-01T08:00:00Z', 'Ask: which option?\n\nNo line.', url=u620)]])
    listing('o/pulls', LABEL, [62])
    listing('o/pulls', OWNER_HOLD, [62])
    pulls('o/pulls', [61, 62])

    u101 = 'https://github.com/o/datedruled/issues/101#issuecomment-1010'
    u102 = 'https://github.com/o/datedruled/issues/102#issuecomment-1020'
    u103 = 'https://github.com/o/datedruled/issues/103#issuecomment-1030'
    dated_line = 'Ask: which option?\n\nFails the two-way test: money; it costs.'
    add('o/datedruled', 101, [LABEL], comments=[[
        comment(1010, '2027-02-03T00:00:00Z', dated_line, url=u101),
        comment(1011, '2027-02-03T00:01:00Z', 'Ruling (calef, 2027-02-03 UTC): B.')]])
    add('o/datedruled', 102, [LABEL], comments=[[
        comment(1020, '2027-02-03T00:00:00Z', dated_line, url=u102),
        comment(1021, '2027-02-03T00:01:00Z', 'Ruling: B.')]])
    add('o/datedruled', 103, [OWNER_HOLD], comments=[[
        comment(1030, '2027-02-03T00:00:00Z', dated_line, url=u103),
        comment(1031, '2027-02-03T00:01:00Z', 'Ruling (calef, 2027-02-03 UTC): B.')]])
    listing('o/datedruled', LABEL, [101, 102])
    listing('o/datedruled', OWNER_HOLD, [103])

    failing_line = 'Ask: which option?\n\nFails the two-way test: money; it costs.' + second
    plain_line = 'Ask: which option?\n\nNo line.'

    def withdrawal(comment_id, url, user=member, tail=' is about aaa; u judges bbb'):
        return comment(comment_id, '2027-02-02T00:00:00Z', f'Ask withdrawn: {url}{tail}', user)

    def url_of(number, comment_id):
        return f'https://github.com/o/withdrawn/issues/{number}#issuecomment-{comment_id}'

    def withdrawn_item(number, asked, *after):
        add('o/withdrawn', number, [OWNER_HOLD], comments=[[
            comment(comment_id, at, body, url=url_of(number, comment_id))
            for comment_id, at, body in asked] + list(after)])

    at = '2027-02-01T05:00:00Z'
    withdrawn_item(90, [(900, at, failing_line)], withdrawal(901, url_of(90, 900)))
    withdrawn_item(91, [(910, at, plain_line)], withdrawal(911, url_of(91, 910), tail=''))
    withdrawn_item(92, [(920, at, plain_line)], withdrawal(921, url_of(92, 920), stranger))
    withdrawn_item(93, [(930, at, plain_line)], withdrawal(931, url_of(90, 900)))
    withdrawn_item(94, [(41, at, plain_line)], withdrawal(941, url_of(94, 410)))
    withdrawn_item(95, [(950, at, plain_line), (951, '2027-02-01T06:00:00Z', failing_line)],
                   withdrawal(952, url_of(95, 951), tail='\nmore'))
    listing('o/withdrawn', OWNER_HOLD, [90, 91, 92, 93, 94, 95])
    add('o/gatewithdrawn', 96, [LABEL], user=member, body='No line here.', comments=[[
        comment(960, at, failing_line),
        withdrawal(961, 'https://github.com/o/r/issues/0#issuecomment-960')]])
    can('o/gatewithdrawn', 'member', 'admin')

    add('o/gatekeep', 70, [LABEL], comments=[[
        comment(700, '2027-02-01T09:00:00Z', failing_line)]])
    add('o/gategone', 71, [LABEL], comments=[[
        comment(710, '2027-02-01T09:00:00Z', 'Ask: which option?\n\nNo line.')]])
    add('o/gatenoask', 72, [LABEL], user=member, body='No line here.')
    add('o/gatescript', 73, [LABEL], user=member,
        body='Fails the two-way test: security and trust; it matters.' + second)
    add('o/gateoutside', 74, [LABEL],
        body='Fails the two-way test: security and trust; it matters.')
    add('o/gatelabel', 75, [RULED], user=member, comments=[[
        comment(750, '2027-02-01T09:00:00Z', 'Ask: which option?')]])
    add('o/gatebot', 76, [LABEL], user=bot, comments=[[
        comment(760, '2027-02-01T09:00:00Z', failing_line, bot)]])
    add('o/gatebot', 77, [LABEL], user=unlisted_bot, comments=[[
        comment(770, '2027-02-01T09:00:00Z',
                'Ask: which option?\n\nFails the two-way test: money; it costs.',
                unlisted_bot)]])
    add('o/gatefail', 78, [LABEL], user=broken, comments=[[
        comment(780, '2027-02-01T09:00:00Z', 'Ask: which option?\n\nNo line.', broken)]])
    add('o/gatesecond', 80, [LABEL, RULED], comments=[[
        comment(800, '2027-02-01T09:00:00Z', failing_line)]])
    add('o/gatesecond', 81, [LABEL, RULED], comments=[[
        comment(810, '2027-02-01T09:00:00Z', 'Ask: which option?\n\nNo line.')]])
    add('o/gatepull', 82, [LABEL], comments=[[
        comment(820, '2027-02-01T09:00:00Z', 'Ask: which option?\n\nNo line.')]],
        pull_request={'url': 'https://github.com/o/gatepull/pull/82'})
    two_way = 'Fails the two-way test: money; it costs.'
    named = 'Standing rulings: #1; it is silent.'
    none_found = 'Standing rulings: none found in design/decisions/'
    ruled_early = comment(1, '2027-02-01T08:00:00Z', 'Ruling: B.')
    # number: the ask's lines, the comments beside the ask
    lines_items = {
        300: ([two_way], ()),
        301: ([two_way, named], ()),
        302: ([named], ()),
        303: ([], ()),
        310: ([two_way, none_found], (ruled_early,)),
        311: ([two_way, named], (ruled_early,)),
        312: ([two_way, none_found],
              (comment(1, '2027-02-01T08:00:00Z', 'Ruling: B.', stranger),)),
        313: ([two_way, none_found],
              (comment(1, '2027-02-01T08:00:00Z', 'Ask: which?\n\nRuling: B.'),)),
        314: ([two_way, none_found],
              (comment(1, '2027-02-01T10:00:00Z', 'Ruling: B.'),)),
        315: ([two_way, none_found],
              (comment(1, '2027-02-01T08:00:00Z', 'No answer yet.'),)),
    }
    for number, (lines, beside) in lines_items.items():
        body = '\n\n'.join(['Ask: which option?', *lines])
        add('o/lines', number, [LABEL], comments=[[
            comment(number, '2027-02-01T09:00:00Z', body), *beside]])
    add('o/lines', 304, [LABEL], comments=[[
        comment(304, '2027-02-01T09:00:00Z',
                'Ask: Confirm a time for one reboot.\n\nFails the two-way test: calef acts; '
                'calef names the time.\n\nStanding rulings: none found in design/decisions/')]])
    add('o/lines', 305, [LABEL], comments=[[
        comment(305, '2027-02-01T09:00:00Z',
                'Ask: Confirm a time for one reboot.\n\nFails the two-way test: calef acts; '
                'calef names the time.')]])
    for number, lines, beside in ((320, [two_way, named], ()), (321, [two_way], ()),
                                  (322, [named], ()),
                                  (323, [two_way, none_found], (ruled_early,))):
        add('o/lines', number, [LABEL], user=member, body='\n\n'.join(lines),
            comments=[list(beside)])
    can('o/lines', 'member', 'admin')
    can('o/lines', 'stranger', 'read')

    for number, labels, lines in ((330, [OWNER_HOLD], [two_way]), (331, [OWNER_HOLD], [two_way, named]),
                                  (332, [LABEL], [two_way]),
                                  (333, [OWNER_HOLD], [two_way, named])):
        add('o/verdicts', number, labels, comments=[[
            comment(number, '2027-02-01T09:00:00Z',
                    '\n\n'.join(['Ask: which option?', *lines]),
                    url=f'https://github.com/o/verdicts/issues/{number}')]])
    listing('o/verdicts', OWNER_HOLD, [330, 331, 333])
    listing('o/verdicts', LABEL, [332])

    # Owner-held asks: a two-way door ask is released only by a trusted ruling newer than the ask
    # and its newest needs-owner label event.
    own_events = [[event('labeled', '2027-03-01T00:00:00Z', OWNER_HOLD)]]
    ask_plain = 'Ask: which option?\n\nNo line.'
    ask_fails = 'Ask: which option?\n\nFails the two-way test: money; it costs.'
    add('o/owner', 1, [OWNER_HOLD], events=own_events, comments=[[
        comment(1001, '2027-03-01T01:00:00Z', ask_plain),
        comment(1002, '2027-03-01T02:00:00Z', 'Ruling: A (provisional).')]])
    add('o/owner', 2, [OWNER_HOLD], events=own_events, comments=[[
        comment(1011, '2027-03-01T01:00:00Z', ask_plain),
        comment(1012, '2027-03-01T02:00:00Z', 'Ruling: B.')]])
    add('o/owner', 3, [OWNER_HOLD],
        events=[[event('labeled', '2027-03-01T02:00:00Z', OWNER_HOLD)]], comments=[[
            comment(1021, '2027-03-01T00:30:00Z', ask_plain),
            comment(1022, '2027-03-01T01:00:00Z', 'Ruling: C.')]])
    add('o/owner', 4, [OWNER_HOLD], events=own_events, comments=[[
        comment(1031, '2027-03-01T01:00:00Z', ask_plain)]])
    add('o/owner', 5, [OWNER_HOLD], events=own_events, comments=[[
        comment(1041, '2027-03-01T01:00:00Z', ask_plain),
        comment(1042, '2027-03-01T02:00:00Z', 'Ruling: D.', stranger)]])
    add('o/owner', 6, [OWNER_HOLD], events=own_events, comments=[[
        comment(1051, '2027-03-01T01:00:00Z', ask_plain, stranger),
        comment(1052, '2027-03-01T02:00:00Z', 'Ruling: E.')]])
    add('o/owner', 7, [OWNER_HOLD], events=own_events, comments=[[
        comment(1061, '2027-03-01T01:00:00Z', ask_plain),
        comment(1062, '2027-03-02T00:00:00Z', 'Ruling: F.'),
        comment(1063, '2027-03-03T00:00:00Z', ask_plain)]])
    both_events = [[event('labeled', '2027-03-01T00:00:00Z', LABEL),
                    event('labeled', '2027-03-01T00:30:00Z', OWNER_HOLD)]]
    add('o/owner', 8, [LABEL, OWNER_HOLD], events=both_events, comments=[[
        comment(1071, '2027-03-01T01:00:00Z', ask_plain),
        comment(1072, '2027-03-01T02:00:00Z', 'Ruling: G.')]])
    add('o/owner', 9, [LABEL, OWNER_HOLD], events=both_events, comments=[[
        comment(1081, '2027-03-01T00:45:00Z', ask_plain),
        comment(1082, '2027-03-01T01:00:00Z', 'Ruling: H.'),
        comment(1083, '2027-03-01T02:00:00Z', ask_plain)]])
    add('o/owner', 10, [OWNER_HOLD], events=own_events, comments=[[
        comment(1091, '2027-03-01T01:00:00Z', ask_fails),
        comment(1092, '2027-03-01T02:00:00Z', 'Ruling: I (provisional).')]])
    add('o/owner', 11, [OWNER_HOLD], events=own_events, comments=[[
        comment(1101, '2027-03-01T01:00:00Z', ask_fails),
        comment(1102, '2027-03-01T02:00:00Z', 'Ruling: J.')]])
    add('o/owner', 12, [OWNER_HOLD], events=own_events, comments=[[
        comment(1111, '2027-03-01T01:00:00Z', ask_plain),
        comment(1112, '2027-03-01T02:00:00Z', 'Ruling: K.'),
        comment(1113, '2027-03-01T03:00:00Z', 'Hello.', editor=app)]])
    add('o/owner', 13, [OWNER_HOLD], events=[[
        event('labeled', '2027-03-01T00:00:00Z', OWNER_HOLD),
        event('unlabeled', '2027-03-01T03:00:00Z', OWNER_HOLD),
        event('labeled', '2027-03-01T04:00:00Z', OWNER_HOLD)]], comments=[[
            comment(1121, '2027-03-01T01:00:00Z', ask_plain),
            comment(1122, '2027-03-01T02:00:00Z', 'Ruling: L (provisional).')]])
    listing('o/owner', LABEL, [8, 9])
    listing('o/owner', OWNER_HOLD, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13])

    add('o/askwait', 1, body=ask_wait_line, user=member, comments=[[
        comment(2001, '2027-03-01T01:00:00Z', ask_plain),
        comment(2002, '2027-03-01T02:00:00Z', 'Ruling: Ask wait one.')]])
    add('o/askwait', 2, [OWNER_HOLD], body=ask_wait_line, user=member, events=own_events,
        comments=[[
            comment(2011, '2027-03-01T01:00:00Z', ask_plain),
            comment(2012, '2027-03-01T02:00:00Z', 'Ruling: Ask wait two.')]])
    add('o/askwait', 3, [OWNER_HOLD], body=ask_wait_line, user=stranger, events=own_events,
        comments=[[
            comment(2021, '2027-03-01T01:00:00Z', ask_plain),
            comment(2022, '2027-03-01T02:00:00Z', 'Ruling: Ask wait three.')]])

    report = trust.HOSTILE_REPORT
    add('o/report', 1, comments=[[comment(970, asked, report, bot),
                                  comment(971, asked, 'Stale.', bot)]])
    for number, earlier in ((340, report), (341, report.replace(trust.REPORT_OPENS, ''))):
        add('o/lines', number, [LABEL], comments=[[
            comment(number * 10, '2027-02-01T08:00:00Z', earlier, bot),
            comment(number, '2027-02-01T09:00:00Z',
                    '\n\n'.join(['Ask: which?', two_way, none_found]))]])
    for number, beside in ((1, []), (2, [comment(972, '2027-02-02T00:00:00Z', report, bot)])):
        add('o/reportasks', number, [LABEL], comments=[[comment(973, asked, whole), *beside]])
    listing('o/reportasks', LABEL, [1, 2])

    listing('o/gatekeep', LABEL, [70])
    listing('o/gategone', LABEL, [71])
    listing('o/gatenoask', LABEL, [72])
    listing('o/gatescript', LABEL, [73])
    listing('o/gateoutside', LABEL, [74])
    listing('o/gatelabel', LABEL, [])
    listing('o/gatebot', LABEL, [76, 77])
    listing('o/gatefail', LABEL, [78])
    listing('o/gatepull', LABEL, [82])
    can('o/gatekeep', 'member', 'admin')
    can('o/gategone', 'member', 'admin')
    can('o/gatenoask', 'member', 'admin')
    can('o/gatescript', 'member', 'write')
    can('o/gateoutside', 'stranger', 'read')
    can('o/gatelabel', 'member', 'admin')
    can('o/gatesecond', 'member', 'admin')
    can('o/gatepull', 'member', 'admin')
    can('o/gatefail', 'broken', config.Failure('permission read failed'))

    saved_gh = gh
    saved_env = os.environ.pop(config.ENV, None)
    globals()['gh'] = fake
    try:
        settings = config.load(env={})
        trusted = trust.load_trust(settings, run=fake)

        def all_comments(number):
            return [found for page in found_items[('o/r', number)]['comments']
                    for found in page]

        def all_events(number):
            return [found for page in found_items[('o/r', number)]['events']
                    for found in page]

        def run_main(argv):
            previous = os.environ.pop(config.ENV, None)
            out, err = io.StringIO(), io.StringIO()
            started = len(calls)
            written = len(writes)
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = main(list(argv))
            finally:
                os.environ.pop(config.ENV, None)
                if previous is not None:
                    os.environ[config.ENV] = previous
            return (rc, out.getvalue(), err.getvalue(), tuple(calls[started:]),
                    tuple(writes[written:]))

        def reads(made_calls):
            return [call for call in made_calls
                    if 'events' in ' '.join(call) or 'comments' in ' '.join(call)]

        both_lines = ('a valid `Fails the two-way test: <category>; <why>` line and a valid '
                      '`Standing rulings:` line')
        provisionally = "the decision is the repository owner's to rule provisionally"
        check_first = "it is the repository owner's to check first"

        def replaced_writes(repo, number, lacking=both_lines, step=provisionally,
                            label=OWNER_HOLD):
            body = (f'`needs-architect` was replaced with `{label}`: this item lacks '
                    f'{lacking}, so {step} (`skills/writing/SKILL.md` in nifeos/agent_workflow, '
                    '"Asking for a ruling").')
            return (
                ('api', '--method', 'POST', f'repos/{repo}/issues/{number}/labels',
                 '-f', f'labels[]={label}'),
                ('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}'),
                ('api', '--method', 'POST', f'repos/{repo}/issues/{number}/comments',
                 '-f', f'body={body}'),
            )

        def left_writes(repo, number, lacking, step):
            body = KEPT.format(lacking=lacking, step=step)
            return (
                ('api', '--method', 'POST', f'repos/{repo}/issues/{number}/comments',
                 '-f', f'body={body}'),
            )

        def upper_first(text):
            return text[0].upper() + text[1:]

        cases = [
            ('a trusted ruling is the last trusted comment',
             find_ruling(all_comments(7), trusted, latest_label_since(all_events(7))),
             (101, 'Use option B.')),
            ('an untrusted ruling is not found',
             find_ruling(all_comments(31), trusted, latest_label_since(all_events(31))), None),
            ('a ruling older than the label is not found',
             find_ruling(all_comments(9), trusted, latest_label_since(all_events(9))), None),
            ('a ruling inside an ask is not found',
             find_ruling(all_comments(10), trusted, latest_label_since(all_events(10))), None),
            ('another label event does not move the floor',
             latest_label_since(all_events(7)), '2027-01-01T00:00:00Z'),
            ('pages are flattened',
             [found['id'] for found in pages('repos/o/r/issues/7/comments?per_page=100')],
             [101, 102, 105]),
            ('a Ruling line of whitespace is not a ruling',
             find_ruling([quoted[0]], trusted, None), None),
            ('a later Ruling line with text is the ruling',
             find_ruling([quoted[1]], trusted, None), (202, 'Use option E.')),
            ('a carriage return is stripped from the ruling',
             find_ruling([quoted[2]], trusted, None), (203, 'Use option E.')),
        ]

        for category in ('one-way door', 'security and trust', 'money', 'outward step',
                         'public name', 'standing approval', 'calef acts'):
            cases.append((
                f'each category is read: {category}',
                (fails_category(f'Fails the two-way test: {category}; it matters.'),
                 fails_category(
                     f'Fails the two-way test: {upper_first(category)}; it matters.')),
                (category, category)))
        cases += [
            ('a category without a reason is refused',
             (fails_category('Fails the two-way test: money'),
              fails_category('Fails the two-way test: money;'),
              fails_category('Fails the two-way test: money; ')),
             (None, None, None)),
            ('an unknown category is refused',
             (fails_category(
                 'Fails the two-way test: <category>; <one sentence saying why>'),
              fails_category('Fails the two-way test: naming; it is a name.')),
             (None, None)),
            ('the line counts only at the start of a line',
             fails_category('x Fails the two-way test: money; it costs.'), None),
        ]

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#7', '--dry-run'])
        cases.append((
            'a dry run prints the ruling and changes nothing',
            (rc, out, made_writes),
            (0, 'o/r#7 would remove needs-architect\n'
                'o/r#7 would add architect-ruled\n'
                'o/r#7 would record ruling: Use option B.\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#7'])
        cases.append((
            'apply swaps the label and prints the ruling',
            (rc, out, made_writes),
            (0, 'o/r#7 removed needs-architect\n'
                'o/r#7 added architect-ruled\n'
                'o/r#7 record ruling: Use option B.\n',
             (('api', '--method', 'POST', 'repos/o/r/issues/7/labels',
               '-f', 'labels[]=architect-ruled'),
              ('api', '-X', 'DELETE', 'repos/o/r/issues/7/labels/needs-architect')))))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#31'])
        cases.append((
            'falsifier: an untrusted Ruling changes nothing',
            (rc, out, made_writes),
            (0, 'o/r#31 unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#9'])
        cases.append((
            'falsifier: an old Ruling changes nothing',
            (rc, out, made_writes),
            (0, 'o/r#9 unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#10'])
        cases.append((
            'an ask comment never rules',
            (rc, out, made_writes),
            (0, 'o/r#10 unchanged: no trusted ruling\n', ())))

        provisional = (run_main(['apply', 'o/r#11']), run_main(['apply', 'o/r#12']),
                       run_main(['apply', 'o/r#13']))
        for name, number, found in zip(
                ('a provisional ruling by the owner adds nothing',
                 'a provisional ruling with a full stop adds nothing',
                 'a provisional ruling with text after the mark adds nothing'),
                (11, 12, 13), provisional):
            cases.append((name, (found[0], found[1], found[4]),
                          (0, f'o/r#{number} unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#14'])
        cases.append((
            'a provisional ruling written with a comma adds nothing',
            (rc, out, made_writes),
            (0, 'o/r#14 unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/r#8'])
        cases.append((
            'an item without the label gets no read of its comments',
            (rc, out, made_writes, reads(made_calls)),
            (0, 'o/r#8 unchanged: no needs-architect or needs-owner\n', (), [])))

        rc, out, err, made_calls, made_writes = run_main(['pending', 'o/r'])
        cases.append((
            'pending prints the item with a trusted ruling alone',
            (rc, out, made_writes), (0, 'o/r#7 Use option B.\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['asks', 'o/newest'])
        cases.append((
            'the newest ask decides',
            (rc, out, made_writes),
            (0, f'o/newest#55 owner {u55}\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['asks', 'o/asks'])
        cases.append((
            'asks prints each verdict',
            (rc, out, made_writes),
            (0,
             f'o/asks#41 owner {u41}\n'
             f'o/asks#42 architect {u42}\n'
             f'o/asks#43 review {u43}\n'
             'o/asks#44 architect https://github.com/o/asks/issues/44\n'
             'o/asks#45 owner no-ask\n'
             'o/asks#46 owner no-ask\n'
             f'o/asks#47 owner {u47}\n', ())))

        edited = [run_main(argv)[:3] for argv in (
            ['pending', 'o/edited'], ['apply', 'o/edited#1'], ['asks', 'o/edited'],
            *(['gate', f'o/edited#{number}'] for number in (2, 4, 5, 6, 7, 8)))]
        cases.append((
            'an item with a comment that an app edited is the owner\'s, whatever else it says',
            edited,
            [(0, 'o/edited#3 Use option D.\n', ''),
             (0, 'o/edited#1 unchanged: another account edited a comment\n', ''),
             (0, 'o/edited#1 owner u902\no/edited#2 owner u903\no/edited#3 owner no-ask\n'
                 'o/edited#5 architect https://github.com/o/r/issues/0#issuecomment-907\n', ''),
             *((0, f'o/edited#{number} {said}\n', '') for number, said in (
                 (2, 'kept needs-architect: another account edited a comment'),
                 (4, 'kept needs-architect: another account edited a comment'),
                 (5, 'kept needs-architect: money'), (6, 'kept needs-architect: money'),
                 (7, 'kept needs-architect: another account edited a comment'),
                 (8, 'kept needs-architect: money')))]))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/edited#2'])
        cases.append((
            'gate keeps the label and comments over an edited comment',
            (rc, out, made_writes),
            (0, 'o/edited#2 kept needs-architect: another account edited a comment\n',
             left_writes('o/edited', 2, LACKS_OWN_WORDS, check_first))))

        asked, gate_kept = run_main(['asks', 'o/mixed']), run_main(['gate', 'o/mixed#50'])
        cases.append((
            'an untrusted ask is not read',
            ((asked[0], asked[1], asked[4]),
             (gate_kept[0], gate_kept[1], gate_kept[4])),
            ((0, f'o/mixed#50 architect {u50}\n', ()),
             (0, 'o/mixed#50 kept needs-architect: money\n', ()))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatekeep#70'])
        cases.append((
            'gate keeps a labelled ask with its line',
            (rc, out, made_writes),
            (0, 'o/gatekeep#70 kept needs-architect: money\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gategone#71'])
        cases.append((
            'gate keeps the label and says what is missing without the line',
            (rc, out, made_writes),
            (0, f'o/gategone#71 kept needs-architect: this item lacks {both_lines}\n',
             left_writes('o/gategone', 71, both_lines, provisionally))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatenoask#72'])
        cases.append((
            'gate keeps the label and says what is missing on an item with no ask',
            (rc, out, made_writes),
            (0, f'o/gatenoask#72 kept needs-architect: this item lacks {both_lines}\n',
             left_writes('o/gatenoask', 72, both_lines, provisionally))))

        scripted, outside = (run_main(['gate', 'o/gatescript#73']),
                             run_main(['gate', 'o/gateoutside#74']))
        cases.append((
            'gate keeps a script-filed issue whose body has the line',
            (scripted[0], scripted[1], scripted[4]),
            (0, 'o/gatescript#73 kept needs-architect: security and trust\n', ())))
        cases.append((
            'gate ignores the body of an outside author',
            (outside[0], outside[1], outside[4]),
            (0, f'o/gateoutside#74 kept needs-architect: this item lacks {both_lines}\n',
             left_writes('o/gateoutside', 74, both_lines, provisionally))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatepull#82'])
        cases.append((
            'gate keeps the label and says what is missing on a pull request',
            (rc, out, made_writes),
            (0, f'o/gatepull#82 kept needs-architect: this item lacks {both_lines}\n',
             left_writes('o/gatepull', 82, both_lines, provisionally))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatelabel#75'])
        cases.append((
            'gate changes nothing without the label',
            (rc, out, made_writes, reads(made_calls)),
            (0, 'o/gatelabel#75 unchanged: no needs-architect\n', (), [])))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatesecond#80'])
        cases.append((
            'a new needs-architect ask removes an old architect-ruled',
            (rc, out, made_writes),
            (0, 'o/gatesecond#80 removed architect-ruled\n'
                'o/gatesecond#80 kept needs-architect: money\n',
             (('api', '-X', 'DELETE',
               'repos/o/gatesecond/issues/80/labels/architect-ruled'),))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatesecond#81'])
        cases.append((
            'gate keeps the label and says what is missing and removes an old architect-ruled',
            (rc, out, made_writes),
            (0, 'o/gatesecond#81 removed architect-ruled\n'
                f'o/gatesecond#81 kept needs-architect: this item lacks {both_lines}\n',
             (('api', '-X', 'DELETE',
               'repos/o/gatesecond/issues/81/labels/architect-ruled'),
              *left_writes('o/gatesecond', 81, both_lines, provisionally)))))
        permission_reads = [call for call in made_calls if 'collaborators' in ' '.join(call)]
        cases.append((
            'gate reads the permission of each login once',
            len(permission_reads), len(set(permission_reads))))

        kept_bot = run_main(['gate', 'o/gatebot#76'])
        gone_bot = run_main(['gate', 'o/gatebot#77'])
        called = [any('collaborators' in ' '.join(call) for call in made_calls)
                  for made_calls in (kept_bot[3], gone_bot[3])]
        cases.append((
            'gate reads a bot by the configuration',
            ((kept_bot[0], kept_bot[1], kept_bot[4], called[0]),
             (gone_bot[0], gone_bot[1], gone_bot[4], called[1])),
            ((0, 'o/gatebot#76 kept needs-architect: money\n', (), False),
             (0, f'o/gatebot#77 kept needs-architect: this item lacks {both_lines}\n',
              left_writes('o/gatebot', 77, both_lines, provisionally), False))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatefail#78'])
        cases.append((
            'gate fails when the permission read fails',
            (rc, made_writes), (1, ())))

        rc, out, err, made_calls, made_writes = run_main(['asks', 'o/rulingheading'])
        cases.append((
            'asks reads a ruling written as a heading',
            (rc, out, made_writes),
            (0, f'o/rulingheading#52 owner {u52}\n'
                f'o/rulingheading#53 owner {u53}\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['asks', 'o/datedruled'])
        cases.append((
            'asks keeps an item that only a dated ruling rules',
            (rc, out, made_writes),
            (0, f'o/datedruled#101 architect {u101}\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['asks', 'o/pulls'])
        cases.append((
            'asks reads an open pull request with neither label',
            (rc, out, made_writes),
            (0, f'o/pulls#61 owner {u610}\n'
                f'o/pulls#62 owner {u620}\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['asks', 'o/withdrawn'])
        listed = dict(line.split(' ', 1) for line in out.splitlines())
        for name, number, want in (
                ('a withdrawn ask with the verdict review is not listed', 90, None),
                ('a withdrawn ask with the verdict owner is not listed', 91, None),
                ('a withdrawal by an untrusted author withdraws nothing', 92,
                 f'owner {url_of(92, 920)}'),
                ("a withdrawal of another ask's URL withdraws nothing", 93,
                 f'owner {url_of(93, 930)}'),
                ('a withdrawal of a longer URL withdraws nothing', 94,
                 f'owner {url_of(94, 41)}'),
                ('a withdrawn newest ask lists the older one', 95, f'owner {url_of(95, 950)}')):
            cases.append((name, (rc, listed.get(f'o/withdrawn#{number}'), made_writes),
                          (0, want, ())))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatewithdrawn#96'])
        cases.append((
            'gate keeps the label and says what is missing when the only ask is withdrawn',
            (rc, out, made_writes),
            (0, f'o/gatewithdrawn#96 kept needs-architect: this item lacks {both_lines}\n',
             left_writes('o/gatewithdrawn', 96, both_lines, provisionally))))

        for name, text, want_line in (
                ('links and a reason', 'Standing rulings: #1, #2; neither names it.', 'named'),
                ('none found and where', 'Standing rulings: none found in design/decisions/',
                 'none'),
                ('none found with a capital', 'Standing rulings: None found in AGENTS.md',
                 'none'),
                ('a line after other lines', 'Ask: x?\n\nStanding rulings: #1; silent.',
                 'named'),
                ('the placeholders of a named line',
                 'Standing rulings: <links>; <why they do not decide it>', None),
                ('the placeholder of the none line',
                 'Standing rulings: none found in <where you looked>', None),
                ('a placeholder for the reason', 'Standing rulings: #1; <why>', None),
                ('a placeholder for the links', 'Standing rulings: <links>; it is silent.', None),
                ('empty', 'Standing rulings:', None),
                ('none', 'Standing rulings: none', None),
                ('none with a reason', 'Standing rulings: none; nothing applies', None),
                ('a reason without links', 'Standing rulings: ; it is silent.', None),
                ('empty links before two semicolons',
                 'Standing rulings: ; it is silent; truly.', None),
                ('links without a reason', 'Standing rulings: #1, #2', None),
                ('a semicolon on a later line', 'Standing rulings: #1\nx; y', None),
                ('a placeholder before another semicolon',
                 'Standing rulings: #1; <why; really>', None),
                ('a line inside a sentence', 'See Standing rulings: #1; silent.', None),
                ('a text that is not a string', None, None)):
            cases.append((f'standing: {name}', standing(text), want_line))

        def gated(number):
            found = run_main(['gate', f'o/lines#{number}'])
            return (found[0], found[1], found[4])

        def kept(number):
            return (0, f'o/lines#{number} kept needs-architect: money\n', ())

        def refused(number, lacking, step):
            return (0, f'o/lines#{number} kept needs-architect: this item lacks {lacking}\n',
                    left_writes('o/lines', number, lacking, step))

        only_standing = 'a valid `Standing rulings:` line'
        only_two_way = 'a valid `Fails the two-way test: <category>; <why>` line'
        changed = ('a `Standing rulings:` line that says why the earlier ruling on this item no '
                   'longer decides')
        for name, number, want_gate in (
                ('gate refuses an ask with no standing line', 300,
                 refused(300, only_standing, check_first)),
                ('gate keeps an ask with both lines', 301, kept(301)),
                ('gate names the two-way line alone', 302,
                 refused(302, only_two_way, provisionally)),
                ('gate names both lines', 303, refused(303, both_lines, provisionally)),
                ('none found on a ruled item is refused', 310,
                 refused(310, changed, check_first)),
                ('a named ruling on a ruled item is kept', 311, kept(311)),
                ('a ruling by a stranger is no earlier ruling', 312, kept(312)),
                ('a ruling quoted in an older ask is no earlier ruling', 313, kept(313)),
                ('a ruling newer than the ask is no earlier ruling', 314, kept(314)),
                ('a comment with no ruling is no earlier ruling', 315, kept(315)),
                ('a body with both lines is kept', 320, kept(320)),
                ('a body without the standing line keeps the label and says what is missing', 321,
                 refused(321, only_standing, check_first)),
                ('a body without the two-way line keeps the label and says what is missing', 322,
                 refused(322, only_two_way, provisionally)),
                ('a ruled item without an ask needs a named ruling', 323,
                 refused(323, changed, check_first)),
                ('gate keeps an ask with the calef acts category', 304,
                 (0, 'o/lines#304 kept needs-architect: calef acts\n', ())),
                ('gate names the standing line when a calef acts ask lacks it', 305,
                 refused(305, only_standing, check_first))):
            cases.append((name, gated(number), want_gate))

        kept_own = own_comments('o/report', 1, trust.load_trust(config.load(env={}), run=fake))[0]
        cases.append(('own comments are without a report',
                      [found['body'] for found in kept_own], ['Stale.']))
        cases.append(('gate finds no earlier ruling in a report', gated(340), kept(340)))
        cases.append(('gate finds one when the marker is off', gated(341),
                      refused(341, changed, check_first)))
        found = run_main(['asks', 'o/reportasks'])
        cases.append((
            'asks prints the same beside a report',
            (found[0], found[1]),
            (0, ''.join(f'o/reportasks#{number} architect '
                        'https://github.com/o/r/issues/0#issuecomment-973\n'
                        for number in (1, 2)))))

        found = run_main(['asks', 'o/verdicts'])
        cases.append((
            'asks reads the standing line without the label alone',
            (found[0], found[1], found[4]),
            (0, ''.join(f'o/verdicts#{number} {verdict} '
                        f'https://github.com/o/verdicts/issues/{number}\n'
                        for number, verdict in ((330, 'owner'), (331, 'review'),
                                                (332, 'architect'), (333, 'review'))), ())))

        waiter = {'login': 'nifeos-agents[bot]', 'type': 'Bot'}
        wait_trusted = trust.wait_trust(trusted)

        def ask_at(comment_id, at, body, user=member):
            return comment(
                comment_id, at, body, user,
                url=f'https://github.com/o/label/issues/{comment_id}'
                    f'#issuecomment-{comment_id}')

        start = '2027-02-01T05:00:00Z'
        later = '2027-02-01T06:00:00Z'
        architect_ask = ask_at(1, start, whole)
        owner_ask = ask_at(1, start, 'Ask: which option?\n\nStanding rulings: #1; it is silent.')
        incomplete_ask = ask_at(
            1, start, 'Ask: which option?\n\nFails the two-way test: money; it costs.')
        older = ask_at(2, start, whole)
        newer = ask_at(3, '2027-02-01T05:30:00Z', whole)
        fenced = '```\n' + whole + '\n```'
        indented = '\n'.join('    ' + line for line in whole.splitlines())
        bot_ask = ask_at(1, start, whole, waiter)
        for name, comments, gated, want in (
                ('an architect ask', [architect_ask], False,
                 ('architect', architect_ask['html_url'])),
                ('an ask without the two-way line', [owner_ask], False,
                 ('owner', owner_ask['html_url'])),
                ('an ask without the standing line', [incomplete_ask], False,
                 ('incomplete', incomplete_ask['html_url'])),
                ('an ask ruled later', [architect_ask, comment(2, later, 'Ruling: B.')], False,
                 None),
                ('an ask ruled later in the dated form',
                 [architect_ask, comment(2, later, 'Ruling (calef, 2027-01-02 UTC): B.')], False,
                 None),
                ('a withdrawn ask',
                 [architect_ask,
                  comment(2, later, f'Ask withdrawn: {architect_ask["html_url"]}')], False, None),
                ('an ask by a stranger', [ask_at(1, start, whole, stranger)], False, None),
                ('an ask in a fenced code block', [ask_at(1, start, fenced)], False, None),
                ('an ask indented four spaces', [ask_at(1, start, indented)], False, None),
                ('an older ask behind a withdrawn newer one',
                 [older, newer, comment(4, '2027-02-01T07:00:00Z',
                                        f'Ask withdrawn: {newer["html_url"]}')], False,
                 ('architect', older['html_url'])),
                ('a stranger withdrawal',
                 [architect_ask,
                  comment(2, later, f'Ask withdrawn: {architect_ask["html_url"]}', stranger)],
                 False, ('architect', architect_ask['html_url'])),
                ('a stranger ruling',
                 [architect_ask, comment(2, later, 'Ruling: B.', stranger)], False,
                 ('architect', architect_ask['html_url'])),
                ('a bot ask in a gated repository', [bot_ask], True,
                 ('architect', bot_ask['html_url'])),
                ('a bot ask outside a gated repository', [bot_ask], False,
                 ('architect', bot_ask['html_url']))):
            cases.append((f'ask label verdict: {name}',
                          ask_label_verdict(comments, trusted, wait_trusted, gated), want))
        unlisted = trust.Trust(members=trusted.members, bots=frozenset(),
                               settings=trusted.settings)
        cases.append((
            'ask label verdict: a bot ask that bots does not name',
            ask_label_verdict([bot_ask], unlisted, wait_trusted, True),
            ('ungated', bot_ask['html_url'])))

        skill = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..',
                             'skills', 'writing', 'SKILL.md')
        with open(skill, encoding='utf-8') as handle:
            forms = re.findall(r'^```markdown\n(Ask: .*?)^```$', handle.read(), re.M | re.S)
        full = next((form for form in forms if not form.startswith('Ask: Confirm:')), '')
        confirm = next((form for form in forms if form.startswith('Ask: Confirm:')), '')
        prefixes = [re.search(r'`([^`:]+:)', missing).group(1) for missing in lacks('', False)]
        cases += [
            ('the form of the skill is invalid with its placeholders',
             lacks(full, False), [LACKS_FAILS, LACKS_STANDING]),
            ('the form of the skill has the lines that the script names',
             [line[:line.index(':') + 1] for line in full.splitlines()
              if line.startswith(tuple(prefixes))], prefixes),
            ('the confirmation form lacks the standing line with its placeholders',
             lacks(confirm, False), [LACKS_STANDING]),
            ('the confirmation form filled in is whole',
             lacks(re.sub(r'<[^>\n]*>', 'x', confirm), True), []),
        ]

        rc, out, err, made_calls, made_writes = run_main(['pending', 'o/owner'])
        cases.append((
            'pending lists owner-held asks answered by a trusted ruling',
            (rc, out, made_writes),
            (0, 'o/owner#1 A (provisional).\n'
                'o/owner#2 B.\n'
                'o/owner#8 G.\n'
                'o/owner#9 H.\n', ())))

        rc, out, err, made_calls, made_writes = run_main(
            ['apply', 'o/owner#1', '--dry-run'])
        cases.append((
            'a dry run on an owner-held ask with a provisional ruling changes nothing',
            (rc, out, made_writes),
            (0, 'o/owner#1 would remove needs-owner\n'
                'o/owner#1 would record ruling: A (provisional).\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/owner#1'])
        cases.append((
            'an owner-held ask with a provisional ruling loses needs-owner alone',
            (rc, out, made_writes),
            (0, 'o/owner#1 removed needs-owner\n'
                'o/owner#1 record ruling: A (provisional).\n',
             (('api', '-X', 'DELETE', 'repos/o/owner/issues/1/labels/needs-owner'),))))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/owner#2'])
        cases.append((
            'an owner-held ask with a plain ruling loses needs-owner alone',
            (rc, out, made_writes),
            (0, 'o/owner#2 removed needs-owner\n'
                'o/owner#2 record ruling: B.\n',
             (('api', '-X', 'DELETE', 'repos/o/owner/issues/2/labels/needs-owner'),))))

        for number, name in ((3, 'a ruling older than its label event'),
                             (4, 'no ruling'),
                             (5, 'only an untrusted ruling'),
                             (7, 'a ruling older than the newest ask'),
                             (13, 'a label event newer than the ruling')):
            rc, out, err, made_calls, made_writes = run_main(['apply', f'o/owner#{number}'])
            cases.append((
                f'an owner-held ask with {name} gets no trusted ruling',
                (rc, out, made_writes),
                (0, f'o/owner#{number} unchanged: no trusted ruling\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/owner#6'])
        cases.append((
            'an owner-held item with no trusted ask is unchanged',
            (rc, out, made_writes),
            (0, 'o/owner#6 unchanged: no ruled ask\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/owner#8'])
        cases.append((
            'a ruling that answers the newest ask removes both labels',
            (rc, out, made_writes),
            (0, 'o/owner#8 removed needs-architect\n'
                'o/owner#8 added architect-ruled\n'
                'o/owner#8 record ruling: G.\n'
                'o/owner#8 removed needs-owner\n',
             (('api', '--method', 'POST', 'repos/o/owner/issues/8/labels',
               '-f', 'labels[]=architect-ruled'),
              ('api', '-X', 'DELETE', 'repos/o/owner/issues/8/labels/needs-architect'),
              ('api', '-X', 'DELETE', 'repos/o/owner/issues/8/labels/needs-owner')))))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/owner#9'])
        cases.append((
            'a ruling older than the newest ask leaves needs-owner',
            (rc, out, made_writes),
            (0, 'o/owner#9 removed needs-architect\n'
                'o/owner#9 added architect-ruled\n'
                'o/owner#9 record ruling: H.\n',
             (('api', '--method', 'POST', 'repos/o/owner/issues/9/labels',
               '-f', 'labels[]=architect-ruled'),
              ('api', '-X', 'DELETE', 'repos/o/owner/issues/9/labels/needs-architect')))))

        for number in (10, 11):
            rc, out, err, made_calls, made_writes = run_main(['apply', f'o/owner#{number}'])
            cases.append((
                f'an owner-held ask that fails the two-way test is not released ({number})',
                (rc, out, made_writes),
                (0, f'o/owner#{number} unchanged: the ask fails the two-way test\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/owner#12'])
        cases.append((
            'an owner-held item with an edited comment is unchanged',
            (rc, out, made_writes),
            (0, 'o/owner#12 unchanged: another account edited a comment\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['pending', 'o/askwait'])
        cases.append((
            'pending lists an open issue with the ask wait line',
            (rc, out, made_writes),
            (0, 'o/askwait#1 Ask wait one.\n'
                'o/askwait#2 Ask wait two.\n'
                'o/askwait#3 Ask wait three.\n', ())))

        rc, out, err, made_calls, made_writes = run_main(
            ['apply', 'o/askwait#1', '--dry-run'])
        cases.append((
            'apply dry run on an issue with no label and the ask wait line',
            (rc, out, made_writes),
            (0, 'o/askwait#1 would remove Waits for line\n'
                'o/askwait#1 would record ruling: Ask wait one.\n', ())))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/askwait#1'])
        cases.append((
            'apply removes the ask wait line from an issue with no label',
            (rc, out, made_writes),
            (0, 'o/askwait#1 removed Waits for line\n'
                'o/askwait#1 record ruling: Ask wait one.\n',
             (('issue', 'edit', '1', '-R', 'o/askwait', '--body', ''),))))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/askwait#2'])
        cases.append((
            'apply removes needs-owner and the ask wait line in one step',
            (rc, out, made_writes),
            (0, 'o/askwait#2 removed needs-owner\n'
                'o/askwait#2 removed Waits for line\n'
                'o/askwait#2 record ruling: Ask wait two.\n',
             (('api', '-X', 'DELETE', 'repos/o/askwait/issues/2/labels/needs-owner'),
              ('issue', 'edit', '2', '-R', 'o/askwait', '--body', '')))))

        rc, out, err, made_calls, made_writes = run_main(['apply', 'o/askwait#3'])
        cases.append((
            'apply leaves the ask wait line when the body author is not trusted',
            (rc, out, made_writes),
            (0, 'o/askwait#3 removed needs-owner\n'
                'o/askwait#3 body not edited: author is not trusted\n'
                'o/askwait#3 record ruling: Ask wait three.\n',
             (('api', '-X', 'DELETE', 'repos/o/askwait/issues/3/labels/needs-owner'),))))

        base_gh = globals()['gh']

        def with_gh(wrapper, run):
            globals()['gh'] = wrapper
            try:
                return run()
            finally:
                globals()['gh'] = base_gh

        def fresh_after_first(answer):
            seen = [0]

            def wrapped(*args):
                if args == ('api', 'repos/o/askwait/issues/1'):
                    seen[0] += 1
                    if seen[0] == 2:
                        return answer
                return base_gh(*args)
            return wrapped

        for name, answer, want in (
                ('the issue answer is not JSON', 'not json',
                 (1, '', 'ruling.py: o/askwait#1: the issue answer is not JSON\n', ())),
                ('the issue answer is not a dict', '[]',
                 (1, '', 'ruling.py: o/askwait#1: the issue answer is malformed\n', ())),
                ('the issue answer has a body of the wrong type',
                 json.dumps({'body': 5, 'user': {'login': 'calef', 'type': 'User'}}),
                 (1, '', 'ruling.py: o/askwait#1: the issue answer is malformed\n', ())),
                ('the issue answer has a user of the wrong type',
                 json.dumps({'body': ask_wait_line, 'user': None}),
                 (1, '', 'ruling.py: o/askwait#1: the issue answer is malformed\n', ())),
                ('the issue answer has a null body',
                 json.dumps({'body': None, 'user': {'login': 'calef', 'type': 'User'}}),
                 (0, 'o/askwait#1 record ruling: Ask wait one.\n', '', ()))):
            found = with_gh(fresh_after_first(answer),
                            lambda: run_main(['apply', 'o/askwait#1']))
            cases.append((f'apply removing the ask wait line when {name}',
                          (found[0], found[1], found[2], found[4]), want))

        def list_answer(repo, pages_text):
            path = f'repos/{repo}/issues?state=open&per_page=100'

            def wrapped(*args):
                if args[:3] == ('api', '--paginate', '--slurp') and args[3] == path:
                    return pages_text
                return base_gh(*args)
            return wrapped

        null_list = json.dumps([[{'number': 1, 'body': None}]])
        pull_list = json.dumps([[{'number': 2, 'body': 5,
                                  'pull_request': {'url': 'https://github.com/o/x/pull/2'}}]])
        nonumber_list = json.dumps([[{'body': ''}]])
        badbody_list = json.dumps([[{'number': 3, 'body': 5}]])
        for command, repo, pages_text, want in (
                ('pending', 'o/null', null_list, (0, '', '')),
                ('asks', 'o/null', null_list, (0, '', '')),
                ('pending', 'o/pullskip', pull_list, (0, '', '')),
                ('asks', 'o/pullskip', pull_list, (0, '', '')),
                ('pending', 'o/nonumber', nonumber_list,
                 (1, '', 'ruling.py: o/nonumber: an issue in the list has no number\n')),
                ('asks', 'o/nonumber', nonumber_list,
                 (1, '', 'ruling.py: o/nonumber: an issue in the list has no number\n')),
                ('pending', 'o/badbody', badbody_list,
                 (1, '', 'ruling.py: o/badbody#3: the issue has no body\n')),
                ('asks', 'o/badbody', badbody_list,
                 (1, '', 'ruling.py: o/badbody#3: the issue has no body\n'))):
            found = with_gh(list_answer(repo, pages_text),
                            lambda: run_main([command, repo]))
            cases.append((f'{command} reads the open issue list: {repo} {pages_text}',
                          found[:3], want))

        def body_search(second_answer):
            def wrapped(*args):
                if args[:2] == ('search', 'issues'):
                    if '--match' in args:
                        return second_answer
                    return '[]'
                return base_gh(*args)
            return wrapped

        null_search = json.dumps([{
            'number': 1, 'repository': {'nameWithOwner': 'o/askwait'},
            'labels': [], 'body': None}])
        found = with_gh(body_search(null_search),
                        lambda: run_main(['apply-pending']))
        cases.append(('apply-pending takes a null body in the ask wait search as empty',
                      (found[0], found[1], found[2], found[4]),
                      (0, 'rulings 0 applied\n', '', ())))
        for name, answer, message in (
                ('not JSON', 'not json', 'the search answer is not JSON'),
                ('not a list', '{}', 'the search answer is not a list'),
                ('malformed', json.dumps([{
                    'number': 1, 'repository': {'nameWithOwner': 'o/askwait'},
                    'labels': [], 'body': 5}]), 'the search answer is malformed')):
            found = with_gh(body_search(answer), lambda: run_main(['apply-pending']))
            cases.append((f'apply-pending refuses an ask wait search answer that is {name}',
                          (found[0], found[2]),
                          (1, f'ruling.py: {message}\n')))

        current_gh = globals()['gh']
        searches = []

        def only_ask_wait_search(*args):
            if args[:2] == ('search', 'issues'):
                if '--match' in args:
                    searches.append(args)
                    return json.dumps([
                        {'number': 1, 'repository': {'nameWithOwner': 'o/askwait'},
                         'labels': [], 'body': ask_wait_line},
                        {'number': 4, 'repository': {'nameWithOwner': 'o/askwait'},
                         'labels': [], 'body': "prose mentions a ruling on this issue's ask"}])
                return '[]'
            return current_gh(*args)

        try:
            globals()['gh'] = only_ask_wait_search
            dry_pending = run_main(['apply-pending', '--dry-run'])
            real_pending = run_main(['apply-pending'])
        finally:
            globals()['gh'] = current_gh
        cases.append((
            'apply-pending finds an issue with no label by its ask wait line',
            (dry_pending[0], dry_pending[1], dry_pending[4],
             real_pending[0], real_pending[1], real_pending[4],
             len(searches), '"a ruling on this issue\'s ask"' in searches[0],
             '--match' in searches[0], 'number,repository,labels,body' in searches[0]),
            (0, 'o/askwait#1 would remove Waits for line\n'
                'o/askwait#1 would record ruling: Ask wait one.\n'
                'rulings 1 would apply\n', (),
             0, 'o/askwait#1 removed Waits for line\n'
                'o/askwait#1 record ruling: Ask wait one.\n'
                'rulings 1 applied\n',
             (('issue', 'edit', '1', '-R', 'o/askwait', '--body', ''),),
             2, True, True, True)))

        saved_refs, saved_apply, saved_apply_pending = _pending_refs, apply, apply_pending
        try:
            seen = []
            repos_seen = []
            globals()['_pending_refs'] = lambda repo, items, trusted: (
                repos_seen.append(repo) or
                ([('o/pronly#7', 'Use option B.')] if repo == 'o/pronly' else []))
            globals()['apply'] = lambda target, _settings, dry, trusted=None: seen.append(
                (target, dry))
            applied = run_main(['apply-pending'])
            dry = run_main(['apply-pending', '--dry-run'])
            globals()['apply_pending'] = lambda _settings, _dry: (_ for _ in ()).throw(
                config.Failure('search failed'))
            failed = run_main(['apply-pending'])
            globals()['apply_pending'] = saved_apply_pending
            current = globals()['gh']
            malformed = []
            try:
                for answer in ('not json', '{}',
                               '[{"number": "7", "repository": {"nameWithOwner": "o/r"}, '
                               '"labels": []}]'):
                    def bad_search(*args, answer=answer):
                        if args[:2] == ('api', '--paginate'):
                            return 'member\n'
                        if args[:2] == ('search', 'issues'):
                            return answer
                        raise AssertionError(args)
                    globals()['gh'] = bad_search
                    malformed.append(run_main(['apply-pending'])[:3])
            finally:
                globals()['gh'] = current
        finally:
            globals()['_pending_refs'] = saved_refs
            globals()['apply'] = saved_apply
            globals()['apply_pending'] = saved_apply_pending
        cases.append((
            'apply-pending applies each pending ruling',
            (applied[0], applied[1], dry[0], dry[1], failed[0], failed[2], seen,
             'o/pronly' in repos_seen),
            (0, 'rulings 1 applied\n', 0, 'rulings 1 would apply\n', 1,
             'ruling.py: search failed\n',
             [('o/pronly#7', False), ('o/pronly#7', True)], True)))
        cases.append((
            'apply-pending refuses a malformed search answer',
            malformed,
            [(1, '', 'ruling.py: the search answer is not JSON\n'),
             (1, '', 'ruling.py: the search answer is not a list\n'),
             (1, '', 'ruling.py: the search answer is malformed\n')]))

        bad_asks = run_main(['asks'])
        bad_gate = run_main(['gate', 'o/r'])
        bad_asks_dry = run_main(['asks', 'o/r', '--dry-run'])
        bad_gate_dry = run_main(['gate', 'o/r#7', '--dry-run'])
        cases += [
            ('bad usage with no command', run_main([])[0], 2),
            ('bad usage with no item number', run_main(['apply', 'o/r'])[0], 2),
            ('asks refuses a missing repository', (bad_asks[0], bad_asks[3]), (2, ())),
            ('gate refuses a missing item number', (bad_gate[0], bad_gate[3]), (2, ())),
            ('asks refuses --dry-run', (bad_asks_dry[0], bad_asks_dry[3]), (2, ())),
            ('gate refuses --dry-run', (bad_gate_dry[0], bad_gate_dry[3]), (2, ())),
        ]
        cases += release_cases()
    finally:
        globals()['gh'] = saved_gh
        if saved_env is not None:
            os.environ[config.ENV] = saved_env
    bad = 0
    for name, got, want in cases:
        if got != want:
            print(f'ruling.py selftest: {name}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'ruling.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
