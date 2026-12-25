#!/usr/bin/env python3
"""Find trusted Ruling: lines on items labelled needs-architect, and print the ruling to record.

    ruling.py pending <owner>/<repo>
    ruling.py apply <owner>/<repo>#<N> [--dry-run]
    ruling.py asks <owner>/<repo>
    ruling.py gate <owner>/<repo>#<N>
    ruling.py --selftest

`needs-architect` means a decision is ready to rule. The configured decision-maker reads
`label:needs-architect org:nifeos org:partsfoundry`, picks items in their own order, and replies on
the item with a line that starts `Ruling:`. This script finds that trusted reply and swaps
`needs-architect` for `architect-ruled`; the owner records the ruling where the repository keeps
decisions.

`pending` reads the open issues and pull requests of one repository that carry the label, in
ascending item number, and prints one line, `<owner>/<repo>#<N> <ruling text>`, for each item whose
newest trusted `Ruling:` line is newer than its newest `needs-architect` label event. It changes
nothing.

`apply` acts on one item. It prints `<owner>/<repo>#<N> unchanged: no needs-architect` and returns
0 when the item does not carry the label; it prints `<owner>/<repo>#<N> unchanged: no trusted
ruling` and returns 0 when no trusted ruling is newer than the newest label event; otherwise it
removes `needs-architect` and adds `architect-ruled`, and prints the ruling to record. With
`--dry-run` it prints that it would remove `needs-architect`, add `architect-ruled` and record the
ruling, and changes nothing.

`asks` prints `<owner>/<repo>#<N> <verdict> <URL>` for each open item whose newest trusted `Ask:`
has no trusted ruling after it, and changes nothing. It reads the open items carrying
`needs-architect`, those carrying `blocked`, and every open pull request, because a stale pull
requests workflow that labels with `blocked` also removes it from a pull request that still has an
ask. The verdict is `owner` for an ask the owner rules provisionally or has to check before it goes
on, `review` for an ask that claims a category, has both lines (`Fails the two-way test:` and
`Standing rulings:`) and waits for the owner's check, `architect` for one that fails the two-way
test, and `owner no-ask` for an item that carries `needs-architect` with no ask. An item that
carries `needs-architect` is `architect` without a `Standing rulings:` line too, so an ask from
before that line stays in the queue. `asks` does not look for an earlier ruling on the item. A
withdrawn ask is not read, so the next older one is: an ask is withdrawn by a comment, from an
author who counts as an ask's author would, that starts `Ask withdrawn: <the ask's URL>`, followed
by white space or nothing. That form is provisional, minted 2026-12-24 (UTC) by
lane/304-dependency-review-results.

`gate` runs when the `needs-architect` label is added. It keeps the label when the newest ask by
an author who can write to the repository carries a valid `Fails the two-way test:` line and a valid
`Standing rulings:` line; when there is no ask, the item's own body counts only for an author who
can write, and needs both lines. A line that says `none found in` is not valid on an item that has
an earlier ruling by such an author: a comment older than the ask, or any comment when there is no
ask. A comment with the output of a reproduction is left out by `trust.outside_report`, here and by
the other commands. Otherwise it adds `blocked`, removes `needs-architect`, and says in a comment
what the item lacks, in that order, so the item is never without a hold. When the item carries
`architect-ruled`, a new `needs-architect` label removes it in the same call, in both the kept branch and the branch
that replaces the label with `blocked`, so an older ruling cannot release the new hold. It changes
nothing when the label is absent. Write permission is what it reads, not organization membership:
the workflow's token sees only public organization members, so an organization read would refuse
every private member's ask, and an outsider never holds write permission. A withdrawn ask is not read: here the comment `Ask withdrawn:
<the ask's URL>`, the provisional form `asks` describes, counts when its author can write.

A comment that another account edited last does not speak for its author, unless that account is a
member of a trusted organization (`altered` in `trust.py`). An item where that happened to a trusted
author's comment is not decided here, since an older ask or ruling must not speak in its place:
`pending` leaves it out, `apply` prints `<owner>/<repo>#<N> unchanged: another account edited a
comment`, and `asks` prints it as `owner` with the comment's URL. The owner reads what was edited; a
member then deletes the comment, or vouches for its text by an edit that changes it. `gate` replaces
the label with `blocked` on such an item, so the owner reads it; there the authors and the editors
that count are instead those who can write to the repository, member or not, and an editor is a
person.

`pending` and `apply` read the item and its comments under the trust gate in `trust.py`: a
`Ruling:` line from an untrusted author is ignored and changes nothing, and no untrusted text is
printed or returned. Membership is read once per run. A comment whose body starts with `Ask:`
never rules: the ask comment is the question, and a ruling quoted inside it is not an answer to it.
A trusted `Ruling:` line that carries a provisional mark, `(provisional)` or `<letter>,
provisional (<date>)`, is the repository owner's provisional ruling on a two-way door, so `pending`
and `apply` do not read it and it adds no `architect-ruled`.

Exit 0 on success, 1 when GitHub or the configuration fails, 2 on bad usage.

BUGS. `pending` and `asks` read the first 100 open items for each label; past that limit, rulings
and asks are missed. Under its own App token the owner cannot comment on a pull request (#336), so
until that is settled (#158) an owner run posts its ruling under a person's login. A ruling posted
by an App is not a human member's, so an item it rules stays listed until #158 settles agents'
identities. An ask posted by an App that is not in `[trust] bots` is not read: `asks` does not list
it and `gate` refuses it, until the same issue. `pending` and `apply` do not read a ruling written
as a heading, so an item that keeps `needs-architect` after one is listed by neither `pending` nor
`asks`. The gate and `asks` test different author sets, for the reason above. A label added by a
workflow's own `GITHUB_TOKEN` starts no workflow, so the gate does not see it, and `asks` does. The
gate checks that a reason is stated, not that it is true, for both lines, and it does not check
that a ruling is named: the owner's audit does that. A ruling by
the architect whose `Ruling:` line carries a provisional mark (`(provisional)` or `<letter>,
provisional (<date>)`) is read as the owner's, so the item keeps `needs-architect` until a
`Ruling:` line without the mark is posted.

Name: provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#613: `STANDING`, `standing`,
`lacks`, `earlier_ruling` and the form `Standing rulings:`. Provisional, minted 2026-12-25 (UTC) by
lane/242-edited-comments (#242): `own_comments` and `LACKS_OWN_WORDS`.
"""

import contextlib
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
HOLD = 'blocked'
RULED = 'architect-ruled'
RULING = re.compile(r'^Ruling:[ \t]*(.+?)[ \t]*$', re.M)
ASK_RULED = re.compile(r'^(?:Ruling:[ \t]*\S|#+[ \t]+Ruling\b)', re.M)
PROVISIONAL = re.compile(
    r'\(provisional[ \t]*[),;:]|,[ \t]+provisional[ \t]*(?:[(.,;:]|$)', re.I)
FAILS = re.compile(
    r'^Fails the two-way test:[ \t]*(one-way door|security and trust|money|outward step'
    r'|public name|standing approval)[;:.,][ \t]+\S', re.M | re.I)
STANDING = re.compile(
    r'^Standing rulings:[ \t]*(?:(none found in)[ \t]+[^\s<]'
    r'|(?!none\b)[^\s<;][^\n;]*;[ \t]+[^\s<])',
    re.M | re.I)
LACKS_FAILS = 'a valid `Fails the two-way test: <category>; <why>` line'
LACKS_STANDING = 'a valid `Standing rulings:` line'
LACKS_OWN_WORDS = "its authors' own words, since another account edited a comment"
LACKS_CHANGE = ('a `Standing rulings:` line that says why the earlier ruling on this item no '
                'longer decides')
REFUSED = ('`needs-architect` was replaced with `blocked`: this item lacks {lacking}, so {step} '
           '(`skills/writing/SKILL.md` in nifeos/agent_workflow, "Asking for a ruling").')
CHECK_FIRST = "it is the repository owner's to check first"
RULE_FIRST = "the decision is the repository owner's to rule provisionally"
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


def find_ruling(comments, trusted, since):
    """The newest trusted ruling as `(comment id, text)`, or None.

    A comment counts only when its author is a trusted human member and its `created_at` is
    strictly after `since`, or always when `since` is None. Its first `Ruling:` line with text
    after the colon is the ruling, stripped, so a line of whitespace or a carriage return is not
    one. A ruling that carries a provisional mark, `(provisional)` or `<letter>, provisional
    (<date>)`, is the owner's provisional ruling on a two-way door and is not read. A comment
    whose body starts with `Ask:` never rules, and an untrusted comment is never read."""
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
            if text and not PROVISIONAL.search(text):
                found = (comment.get('id'), text)
                break
    return found


def ask_ruled(comments, trusted, since):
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
        if ASK_RULED.search(body):
            return True
    return False


def latest_label_since(events):
    """The `created_at` of the newest label event for the architect hold, or None."""
    newest = None
    for event in events:
        if not isinstance(event, dict) or event.get('event') != 'labeled':
            continue
        label = event.get('label')
        if not isinstance(label, dict) or label.get('name') != LABEL:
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


def item_labels(repo, number):
    """The label names on one item, read in one call."""
    found = item(repo, number)
    return {label['name'] for label in found['labels']
            if isinstance(label, dict) and isinstance(label.get('name'), str)}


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


def pending(repo, settings):
    """Print the trusted ruling of each labelled item, and change nothing."""
    trusted = trust.load_trust(settings, run=gh)
    numbers = {found['number'] for found in labelled(repo, LABEL)}
    for number in sorted(numbers):
        events = pages(f'repos/{repo}/issues/{number}/events?per_page=100')
        comments, edited = own_comments(repo, number, trusted)
        if edited is not None:
            continue
        found = find_ruling(comments, trusted, latest_label_since(events))
        if found is not None:
            print(f'{repo}#{number} {found[1]}')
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
    """Print each open item whose newest trusted ask waits on a ruling, and change nothing."""
    trusted = trust.load_trust(settings, run=gh)
    items = {}
    for label in (LABEL, HOLD):
        for found in labelled(repo, label):
            items.setdefault(found['number'], found)
    for found in pages(f'repos/{repo}/pulls?state=open&per_page=100'):
        number = found.get('number') if isinstance(found, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise config.Failure(f'{repo}: a pull request in the list has no number')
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
        if ask_ruled(comments, trusted, ask.get('created_at')):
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
    """Keep the architect hold on a valid one-way ask, or replace it with `blocked`.

    Both branches remove a stale `architect-ruled`, so an older ruling cannot release the new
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
        missing = [LACKS_OWN_WORDS]
    else:
        missing = lacks(text, earlier_ruling(comments, counts, before))
    if not missing:
        if RULED in labels:
            gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{RULED}')
            print(f'{reference} removed architect-ruled')
        print(f'{reference} kept needs-architect: {fails_category(text)}')
        return 0
    gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/labels',
       '-f', f'labels[]={HOLD}')
    gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}')
    if RULED in labels:
        gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{RULED}')
        print(f'{reference} removed architect-ruled')
    gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/comments',
       '-f', 'body=' + REFUSED.format(
           lacking=' and '.join(missing),
           step=RULE_FIRST if LACKS_FAILS in missing else CHECK_FIRST))
    print(f'{reference} replaced needs-architect with blocked')
    return 0


def apply(target, settings, dry_run):
    """Swap the architect hold for `architect-ruled` on one item with a trusted ruling, and
    print the ruling."""
    repo, _, number_text = target.partition('#')
    number = int(number_text)
    reference = f'{repo}#{number}'
    trusted = trust.load_trust(settings, run=gh)
    if LABEL not in item_labels(repo, number):
        print(f'{reference} unchanged: no needs-architect')
        return 0
    events = pages(f'repos/{repo}/issues/{number}/events?per_page=100')
    comments, edited = own_comments(repo, number, trusted)
    if edited is not None:
        print(f'{reference} unchanged: another account edited a comment')
        return 0
    found = find_ruling(comments, trusted, latest_label_since(events))
    if found is None:
        print(f'{reference} unchanged: no trusted ruling')
        return 0
    if dry_run:
        print(f'{reference} would remove needs-architect')
        print(f'{reference} would add architect-ruled')
        print(f'{reference} would record ruling: {found[1]}')
        return 0
    gh('api', '--method', 'POST', f'repos/{repo}/issues/{number}/labels',
       '-f', f'labels[]={RULED}')
    gh('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}')
    print(f'{reference} removed needs-architect')
    print(f'{reference} added architect-ruled')
    print(f'{reference} record ruling: {found[1]}')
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
    if len(words) == 2 and words[0] == 'apply' and TARGET.fullmatch(words[1]):
        try:
            return apply(words[1], config.load(), dry_run)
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

    def add(repo, number, labels=(), body='', user=stranger, events=(), comments=()):
        found_items[(repo, number)] = {
            'number': number, 'labels': list(labels), 'body': body, 'user': user,
            'events': [list(page) for page in events],
            'comments': [list(page) for page in comments],
            'html_url': f'https://github.com/{repo}/issues/{number}',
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
                'html_url': found['html_url']}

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
            raise config.Failure(f'unexpected path {path}')
        if args[:2] == ('api', '--paginate'):
            return 'member\n'
        if args[:2] in (('api', '-X'), ('api', '--method')):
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
    add('o/asks', 41, [HOLD], comments=[[
        comment(410, '2027-02-01T05:00:00Z', 'Ask: which option?\n\nNo line.', url=u41)]])
    add('o/asks', 42, [LABEL], comments=[[
        comment(420, '2027-02-01T05:00:00Z',
                'Ask: which option?\n\nFails the two-way test: money; it costs.', url=u42)]])
    add('o/asks', 43, [HOLD], comments=[[
        comment(430, '2027-02-01T05:00:00Z',
                'Ask: which option?\n\nFails the two-way test: security and trust; it does.'
                + second, url=u43)]])
    add('o/asks', 44, [LABEL], user=member,
        body='Fails the two-way test: public name; it names.')
    add('o/asks', 45, [LABEL], user=member, body='An ask without the line.')
    add('o/asks', 46, [LABEL], body='Fails the two-way test: money; it costs.')
    add('o/asks', 61)
    listing('o/asks', LABEL, [40, 42, 44, 45, 46])
    listing('o/asks', HOLD, [41, 43])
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
    add('o/newest', 55, [HOLD], comments=[[
        comment(550, '2027-02-01T07:01:00Z',
                'Ask: which option?\n\nFails the two-way test: money; it costs.'),
        comment(551, '2027-02-01T07:02:00Z', 'Ask: which option?\n\nNo line.', url=u55)]])
    listing('o/newest', HOLD, [55])

    u52 = 'https://github.com/o/rulingheading/issues/52#issuecomment-520'
    u53 = 'https://github.com/o/rulingheading/issues/53#issuecomment-530'
    add('o/rulingheading', 51, [HOLD], comments=[[
        comment(510, '2027-01-01T04:06:00Z', 'Ask: which option?\n\nNo line.'),
        comment(511, '2027-01-01T04:07:00Z', '## Ruling (member, 04:07Z)')]])
    add('o/rulingheading', 52, [HOLD], comments=[[
        comment(520, '2027-01-01T04:08:00Z', 'Ask: which option?\n\nNo line.', url=u52),
        comment(521, '2027-01-01T04:07:00Z', '## Ruling (member, 04:07Z)')]])
    add('o/rulingheading', 53, [HOLD], comments=[[
        comment(530, '2027-01-01T04:06:00Z', 'Ask: which option?\n\nNo line.', url=u53),
        comment(531, '2027-01-01T04:07:00Z', '## Ruling (member, 04:07Z)', stranger)]])
    listing('o/rulingheading', HOLD, [51, 52, 53])

    u610 = 'https://github.com/o/pulls/issues/61#issuecomment-610'
    u620 = 'https://github.com/o/pulls/issues/62#issuecomment-620'
    add('o/pulls', 61, comments=[[
        comment(610, '2027-02-01T08:00:00Z', 'Ask: which option?\n\nNo line.', url=u610)]])
    add('o/pulls', 62, [LABEL, HOLD], comments=[[
        comment(620, '2027-02-01T08:00:00Z', 'Ask: which option?\n\nNo line.', url=u620)]])
    listing('o/pulls', LABEL, [62])
    listing('o/pulls', HOLD, [62])
    pulls('o/pulls', [61, 62])

    failing_line = 'Ask: which option?\n\nFails the two-way test: money; it costs.' + second
    plain_line = 'Ask: which option?\n\nNo line.'

    def withdrawal(comment_id, url, user=member, tail=' is about aaa; u judges bbb'):
        return comment(comment_id, '2027-02-02T00:00:00Z', f'Ask withdrawn: {url}{tail}', user)

    def url_of(number, comment_id):
        return f'https://github.com/o/withdrawn/issues/{number}#issuecomment-{comment_id}'

    def withdrawn_item(number, asked, *after):
        add('o/withdrawn', number, [HOLD], comments=[[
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
    listing('o/withdrawn', HOLD, [90, 91, 92, 93, 94, 95])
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
    for number, lines, beside in ((320, [two_way, named], ()), (321, [two_way], ()),
                                  (322, [named], ()),
                                  (323, [two_way, none_found], (ruled_early,))):
        add('o/lines', number, [LABEL], user=member, body='\n\n'.join(lines),
            comments=[list(beside)])
    can('o/lines', 'member', 'admin')
    can('o/lines', 'stranger', 'read')

    for number, labels, lines in ((330, [HOLD], [two_way]), (331, [HOLD], [two_way, named]),
                                  (332, [LABEL], [two_way])):
        add('o/verdicts', number, labels, comments=[[
            comment(number, '2027-02-01T09:00:00Z',
                    '\n\n'.join(['Ask: which option?', *lines]),
                    url=f'https://github.com/o/verdicts/issues/{number}')]])
    listing('o/verdicts', HOLD, [330, 331])
    listing('o/verdicts', LABEL, [332])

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
    can('o/gatekeep', 'member', 'admin')
    can('o/gategone', 'member', 'admin')
    can('o/gatenoask', 'member', 'admin')
    can('o/gatescript', 'member', 'write')
    can('o/gateoutside', 'stranger', 'read')
    can('o/gatelabel', 'member', 'admin')
    can('o/gatesecond', 'member', 'admin')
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

        def replaced_writes(repo, number, lacking=both_lines, step=provisionally):
            body = ('`needs-architect` was replaced with `blocked`: this item lacks '
                    f'{lacking}, so {step} (`skills/writing/SKILL.md` in nifeos/agent_workflow, '
                    '"Asking for a ruling").')
            return (
                ('api', '--method', 'POST', f'repos/{repo}/issues/{number}/labels',
                 '-f', f'labels[]={HOLD}'),
                ('api', '-X', 'DELETE', f'repos/{repo}/issues/{number}/labels/{LABEL}'),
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
                         'public name', 'standing approval'):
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
            (0, 'o/r#8 unchanged: no needs-architect\n', (), [])))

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
             'o/asks#46 owner no-ask\n', ())))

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
                 (2, 'replaced needs-architect with blocked'),
                 (4, 'replaced needs-architect with blocked'),
                 (5, 'kept needs-architect: money'), (6, 'kept needs-architect: money'),
                 (7, 'replaced needs-architect with blocked'),
                 (8, 'kept needs-architect: money')))]))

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
            'gate replaces the label without the line',
            (rc, out, made_writes),
            (0, 'o/gategone#71 replaced needs-architect with blocked\n',
             replaced_writes('o/gategone', 71))))

        rc, out, err, made_calls, made_writes = run_main(['gate', 'o/gatenoask#72'])
        cases.append((
            'gate replaces the label on an item with no ask',
            (rc, out, made_writes),
            (0, 'o/gatenoask#72 replaced needs-architect with blocked\n',
             replaced_writes('o/gatenoask', 72))))

        scripted, outside = (run_main(['gate', 'o/gatescript#73']),
                             run_main(['gate', 'o/gateoutside#74']))
        cases.append((
            'gate keeps a script-filed issue whose body has the line',
            (scripted[0], scripted[1], scripted[4]),
            (0, 'o/gatescript#73 kept needs-architect: security and trust\n', ())))
        cases.append((
            'gate ignores the body of an outside author',
            (outside[0], outside[1], outside[4]),
            (0, 'o/gateoutside#74 replaced needs-architect with blocked\n',
             replaced_writes('o/gateoutside', 74))))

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
            'gate removes an old architect-ruled when it replaces the hold',
            (rc, out, made_writes),
            (0, 'o/gatesecond#81 removed architect-ruled\n'
                'o/gatesecond#81 replaced needs-architect with blocked\n',
             (('api', '--method', 'POST', 'repos/o/gatesecond/issues/81/labels',
               '-f', 'labels[]=blocked'),
              ('api', '-X', 'DELETE', 'repos/o/gatesecond/issues/81/labels/needs-architect'),
              ('api', '-X', 'DELETE', 'repos/o/gatesecond/issues/81/labels/architect-ruled'),
              replaced_writes('o/gatesecond', 81)[2]))))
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
             (0, 'o/gatebot#77 replaced needs-architect with blocked\n',
              replaced_writes('o/gatebot', 77), False))))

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
            'gate replaces the label when the only ask is withdrawn',
            (rc, out, made_writes),
            (0, 'o/gatewithdrawn#96 replaced needs-architect with blocked\n',
             replaced_writes('o/gatewithdrawn', 96))))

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
            return (0, f'o/lines#{number} replaced needs-architect with blocked\n',
                    replaced_writes('o/lines', number, lacking, step))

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
                ('a body without the standing line is replaced', 321,
                 refused(321, only_standing, check_first)),
                ('a body without the two-way line is replaced', 322,
                 refused(322, only_two_way, provisionally)),
                ('a ruled item without an ask needs a named ruling', 323,
                 refused(323, changed, check_first))):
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
                                                (332, 'architect'))), ())))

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
