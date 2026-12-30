#!/usr/bin/env python3
"""Claim an issue or a repository seat for a fleet on GitHub before a start.

    script/fleet_claim.py --selftest

A fleet claims an issue on the issue itself, or a repository seat on the lease issue, by posting a
comment whose last line is the marker

    <!-- fleet-claim: kind=<issue|seat> target=<target> fleet=<fleet> -->

under the visible line

    Fleet `<fleet>` claims the <issue|seat> `<target>` for 60 minutes.

The target of an issue is `<owner>/<repo>#<N>`; the target of a seat is `<owner>/<repo>`. The two
places are the issue's comments (`repos/<owner>/<repo>/issues/<N>/comments`) and the lease issue's
comments (`repos/<lease repository>/issues/<lease number>/comments`). A claim counts for 60 minutes
from the comment's `created_at`; it is not renewed or released, and `handover` (#918) does not
release the old fleet's claims. The earliest live claim wins: a fleet that already holds it posts
nothing and goes on; a fleet whose earliest live claim is another fleet's posts nothing and refuses;
with no live claim it posts one, reads the comments back, and deletes its own comment when another
fleet's is older. A claim counts only from a trusted author: a member of a trusted organization or a
bot in `[trust] bots`, with a bot's login read as `triage.author_login` reads it (`app/` stripped
and `[bot]` appended when absent).

BUGS.
- Claim comments accumulate on the lease issue and on issues; there is no release and no renewal,
  and reading comments is paginated over every comment.
- A failed read-back leaves the posted claim in place until its 60 minutes end.
- `handover` (#918) does not release the old fleet's claims; the new fleet waits until they end.
- The claim is by fleet, so two sessions of the same fleet both pass; the existing same-host senior
  guard still decides between them.
- The age of a claim is measured from GitHub's `created_at` against this host's clock, so a host
  whose clock is ahead or behind reads a claim stale early or late.
- A claim comment edited by another trusted account is not detected.
- A claim is made before admission, so a start that is then refused, queued or fails leaves its
  claim until its 60 minutes end. Another fleet does not start the work in that time; the same fleet
  can. A queued start claims again when `drain` starts it, and is dropped when another fleet holds
  the claim by then or when GitHub cannot be read.
- A start without `--detach` neither makes nor reads a claim. An owner session whose harness runs
  background commands starts its lanes that way (`agents/repo-owner.md`, "The top-up"), so such a
  start and another fleet's start can both go on.
- A claim counts only from a member or a bot of `[trust] bots`. The agents' App is not one, so a
  launcher that posts with its token refuses the start, because its claim is not read back.
- A start that goes on with a live claim of its own fleet does not renew it. When that claim ends
  before the lane has a pull request that closes the issue, another fleet can claim the issue and
  start it too.

The names `fleet_claim.py`, `CLAIM_MINUTES`, `ISSUE_TARGET`, `SEAT_TARGET`, `FLEET`, `MARKER`,
`TIME_FORMAT`, `ClaimError`, `claim_text`, `parse_time`, `trusted_author`, `live_claims`, `earliest`,
`read_comments`, `post_comment`, `delete_comment`, `claim`, `claim_issue` and `claim_seat` are
provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#920.
"""

import datetime
import json
import re
import sys

CLAIM_MINUTES = 60
ISSUE_TARGET = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+')
SEAT_TARGET = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')
FLEET = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]*')
MARKER = re.compile(r'^<!-- fleet-claim: kind=(issue|seat) target=(\S+) fleet=(\S+) -->$', re.M)
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'


class ClaimError(Exception):
    pass


def claim_text(kind, target, fleet):
    """The comment body that claims `target` of `kind` for `fleet`; ClaimError on a bad value."""
    if kind not in ('issue', 'seat'):
        raise ClaimError(f'bad kind {kind!r}')
    shape = ISSUE_TARGET if kind == 'issue' else SEAT_TARGET
    if not isinstance(target, str) or not shape.fullmatch(target):
        raise ClaimError(f'bad {kind} target {target!r}')
    if not isinstance(fleet, str) or not FLEET.fullmatch(fleet):
        raise ClaimError(f'bad fleet {fleet!r}')
    return (f'Fleet `{fleet}` claims the {kind} `{target}` for {CLAIM_MINUTES} minutes.\n\n'
            f'<!-- fleet-claim: kind={kind} target={target} fleet={fleet} -->')


def parse_time(text):
    """The aware UTC datetime of TIME_FORMAT, else None."""
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        return None
    if parsed.strftime(TIME_FORMAT) != text:
        return None
    return parsed.replace(tzinfo=datetime.timezone.utc)


def trusted_author(comment, trusted):
    """True when `comment`'s user is a trusted member or bot."""
    user = comment.get('user')
    if not isinstance(user, dict):
        return False
    login = user.get('login')
    if not isinstance(login, str):
        return False
    if user.get('type') == 'Bot':
        if login.startswith('app/'):
            login = login[4:]
        if not login.endswith('[bot]'):
            login = login + '[bot]'
    login = login.lower()
    return login in trusted.members or login in trusted.bots


def check_comment(comment):
    """Raise ClaimError unless `comment` has the REST shape that live_claims reads."""
    if not isinstance(comment, dict):
        raise ClaimError('a comment is not an object')
    if type(comment.get('id')) is not int:
        raise ClaimError('a comment has no integer id')
    if not isinstance(comment.get('body'), str):
        raise ClaimError('a comment has no string body')
    if not isinstance(comment.get('created_at'), str):
        raise ClaimError('a comment has no string created_at')
    if 'user' not in comment or not (comment['user'] is None or isinstance(comment['user'], dict)):
        raise ClaimError('a comment has a malformed user')


def live_claims(comments, kind, target, fleet, trusted, now):
    """The live claims among `comments` for `kind` and `target`, as records."""
    if not isinstance(comments, list):
        raise ClaimError('comments is not a list')
    shape = ISSUE_TARGET if kind == 'issue' else SEAT_TARGET if kind == 'seat' else None
    records = []
    for comment in comments:
        check_comment(comment)
        if not trusted_author(comment, trusted):
            continue
        created = parse_time(comment['created_at'])
        if created is None:
            continue
        markers = MARKER.findall(comment['body'])
        if len(markers) != 1:
            continue
        marker_kind, marker_target, marker_fleet = markers[0]
        if marker_kind != kind:
            continue
        if shape is None or not shape.fullmatch(marker_target):
            continue
        if marker_target.lower() != target.lower():
            continue
        if not FLEET.fullmatch(marker_fleet):
            continue
        if now - created < datetime.timedelta(minutes=CLAIM_MINUTES):
            records.append({'id': comment['id'], 'fleet': marker_fleet.lower(),
                            'created': created})
    return records


def earliest(records):
    """The record with the lowest (created, id)."""
    return min(records, key=lambda record: (record['created'], record['id']))


def read_comments(run, repository, number):
    """The issue's comments, read with pagination; ClaimError on a bad answer."""
    out = run('api', '--paginate', '--slurp',
              f'repos/{repository}/issues/{number}/comments?per_page=100')
    try:
        pages = json.loads(out)
    except (TypeError, ValueError) as err:
        raise ClaimError(f'the comments are not JSON: {err}')
    if not isinstance(pages, list):
        raise ClaimError('the comments are not a list of pages')
    comments = []
    for page in pages:
        if not isinstance(page, list):
            raise ClaimError('a page of comments is not a list')
        for comment in page:
            check_comment(comment)
            comments.append(comment)
    return comments


def post_comment(run, repository, number, body):
    """Post `body` on the issue and return the comment; ClaimError on a bad answer."""
    out = run('api', '-X', 'POST', f'repos/{repository}/issues/{number}/comments',
              '-f', 'body=' + body)
    try:
        posted = json.loads(out)
    except (TypeError, ValueError) as err:
        raise ClaimError(f'the posted comment is not JSON: {err}')
    if not isinstance(posted, dict):
        raise ClaimError('the posted comment is not an object')
    if type(posted.get('id')) is not int:
        raise ClaimError('the posted comment has no integer id')
    created = posted.get('created_at')
    if not isinstance(created, str) or parse_time(created) is None:
        raise ClaimError('the posted comment has no readable created_at')
    return posted


def delete_comment(run, repository, comment_id):
    """Delete the issue comment `comment_id`; its output is not read."""
    run('api', '-X', 'DELETE', f'repos/{repository}/issues/comments/{comment_id}')


def claim(run, repository, number, kind, target, fleet, trusted, now=None):
    """Claim `target` on `(repository, number)`; return (allowed, holder)."""
    body = claim_text(kind, target, fleet)
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    comments = read_comments(run, repository, number)
    live = live_claims(comments, kind, target, fleet, trusted, now)
    if live:
        first = earliest(live)
        if first['fleet'] == fleet.lower():
            return True, None
        return False, first['fleet']
    posted = post_comment(run, repository, number, body)
    comments = read_comments(run, repository, number)
    live = live_claims(comments, kind, target, fleet, trusted, now)
    if not any(record['id'] == posted['id'] for record in live):
        raise ClaimError('the claim comment was not read back')
    first = earliest(live)
    if first['fleet'] != fleet.lower():
        delete_comment(run, repository, posted['id'])
        return False, first['fleet']
    return True, None


def claim_issue(run, issue, fleet, trusted, now=None):
    """Claim an issue target `<owner>/<repo>#<N>`; return (allowed, holder)."""
    if not isinstance(issue, str) or not ISSUE_TARGET.fullmatch(issue):
        raise ClaimError(f'bad issue {issue!r}')
    repository, _, number = issue.rpartition('#')
    return claim(run, repository, int(number), 'issue', issue, fleet, trusted, now)


def claim_seat(run, lease_repository, lease_number, repository, fleet, trusted, now=None):
    """Claim a repository seat on its lease issue; return (allowed, holder)."""
    if not isinstance(lease_repository, str) or not SEAT_TARGET.fullmatch(lease_repository):
        raise ClaimError(f'bad lease repository {lease_repository!r}')
    if type(lease_number) is not int or lease_number <= 0:
        raise ClaimError(f'bad lease number {lease_number!r}')
    if not isinstance(repository, str) or not SEAT_TARGET.fullmatch(repository):
        raise ClaimError(f'bad seat target {repository!r}')
    return claim(run, lease_repository, lease_number, 'seat', repository, fleet, trusted, now)


def selftest():
    """Exercise the claim functions; 0 when every case holds."""
    checks = []

    def check(label, got, want):
        checks.append((label, got, want))

    def raises(label, thunk):
        try:
            thunk()
        except ClaimError:
            check(label, 'ClaimError', 'ClaimError')
        except Exception as err:
            check(label, type(err).__name__, 'ClaimError')
        else:
            check(label, 'no error', 'ClaimError')

    class Trusted:
        members = frozenset({'m'})
        bots = frozenset({'filer[bot]'})

    trusted = Trusted()
    now = datetime.datetime(2026, 12, 29, 12, 0, 0, tzinfo=datetime.timezone.utc)

    def stamp(moment):
        return moment.strftime(TIME_FORMAT)

    def make_comment(cid, body, created, login='m', utype='User'):
        return {'id': cid, 'body': body, 'created_at': stamp(created),
                'user': {'login': login, 'type': utype}}

    def marker(kind, target, fleet):
        return f'<!-- fleet-claim: kind={kind} target={target} fleet={fleet} -->'

    class FakeRun:
        def __init__(self, comments=None, on_post=None):
            self.comments = {key: [dict(comment) for comment in value]
                             for key, value in (comments or {}).items()}
            self.calls = []
            self.on_post = on_post
            self.posted = []
            self.deleted = []
            ids = [comment['id'] for value in self.comments.values()
                   for comment in value if type(comment.get('id')) is int]
            self.next_id = max(ids + [0]) + 1

        def __call__(self, *args):
            self.calls.append(args)
            if (len(args) == 4 and args[:3] == ('api', '--paginate', '--slurp')
                    and args[3].startswith('repos/')):
                match = re.fullmatch(
                    r'repos/([^/]+/[^/]+)/issues/([0-9]+)/comments\?per_page=100', args[3])
                if not match:
                    raise AssertionError(args)
                key = (match.group(1), int(match.group(2)))
                return json.dumps([self.comments.get(key, [])])
            if (len(args) == 6 and args[:3] == ('api', '-X', 'POST')
                    and args[3].startswith('repos/')):
                match = re.fullmatch(
                    r'repos/([^/]+/[^/]+)/issues/([0-9]+)/comments', args[3])
                if not match:
                    raise AssertionError(args)
                key = (match.group(1), int(match.group(2)))
                comment = {'id': self.next_id, 'body': args[5][len('body='):],
                           'created_at': stamp(now),
                           'user': {'login': 'm', 'type': 'User'}}
                self.next_id += 1
                self.comments.setdefault(key, []).append(comment)
                self.posted.append(comment['id'])
                if self.on_post is not None:
                    self.on_post(self, key, comment)
                return json.dumps(comment)
            if (len(args) == 4 and args[:3] == ('api', '-X', 'DELETE')
                    and args[3].startswith('repos/')):
                match = re.fullmatch(
                    r'repos/([^/]+/[^/]+)/issues/comments/([0-9]+)', args[3])
                if not match:
                    raise AssertionError(args)
                repository, cid = match.group(1), int(match.group(2))
                self.deleted.append(cid)
                for key, value in list(self.comments.items()):
                    if key[0] == repository:
                        self.comments[key] = [c for c in value if c.get('id') != cid]
                return '{}'
            raise AssertionError(args)

    # 1. claim_text and parse_time.
    issue_text = claim_text('issue', 'o/r#7', 'anvil')
    check('claim_text: issue', issue_text,
          'Fleet `anvil` claims the issue `o/r#7` for 60 minutes.\n\n'
          '<!-- fleet-claim: kind=issue target=o/r#7 fleet=anvil -->')
    seat_text = claim_text('seat', 'o/a', 'anvil')
    check('claim_text: seat', seat_text,
          'Fleet `anvil` claims the seat `o/a` for 60 minutes.\n\n'
          '<!-- fleet-claim: kind=seat target=o/a fleet=anvil -->')
    for label, args in (
            ('claim_text: bad kind', ('other', 'o/r#7', 'anvil')),
            ('claim_text: bad issue target', ('issue', 'o/r', 'anvil')),
            ('claim_text: bad seat target', ('seat', 'o/r#7', 'anvil')),
            ('claim_text: bad fleet', ('issue', 'o/r#7', 'bad!'))):
        raises(label, lambda args=args: claim_text(*args))
    check('parse_time: TIME_FORMAT', parse_time('2026-12-29T12:00:00Z'), now)
    check('parse_time: malformed', parse_time('2026-12-29 12:00:00'), None)
    check('parse_time: None', parse_time(None), None)

    # 2. live_claims.
    comments = [
        make_comment(1, claim_text('issue', 'o/r#7', 'Other'),
                     now - datetime.timedelta(minutes=10)),
        make_comment(2, claim_text('issue', 'o/r#7', 'anvil'),
                     now - datetime.timedelta(minutes=59, seconds=59),
                     login='filer', utype='Bot'),
        make_comment(3, claim_text('issue', 'o/r#7', 'anvil'),
                     now - datetime.timedelta(minutes=60)),
        make_comment(4, marker('seat', 'o/r', 'anvil'),
                     now - datetime.timedelta(minutes=10)),
        make_comment(5, claim_text('issue', 'o/r#8', 'anvil'),
                     now - datetime.timedelta(minutes=10)),
        make_comment(6, marker('issue', 'o/r#7', 'bad!'),
                     now - datetime.timedelta(minutes=10)),
        make_comment(7, claim_text('issue', 'o/r#7', 'anvil'),
                     now - datetime.timedelta(minutes=10), login='outsider'),
        make_comment(8, '<!-- fleet-claim kind=issue target=o/r#7 fleet=anvil -->',
                     now - datetime.timedelta(minutes=10)),
        make_comment(9, marker('issue', 'o/r#7', 'anvil') + '\n'
                     + marker('issue', 'o/r#7', 'anvil'),
                     now - datetime.timedelta(minutes=10)),
        make_comment(10, claim_text('issue', 'o/r#7', 'anvil'),
                     now - datetime.timedelta(minutes=10)),
        make_comment(11, claim_text('issue', 'o/r#7', 'anvil'),
                     now + datetime.timedelta(minutes=5)),
        make_comment(12, claim_text('issue', 'o/r#7', 'anvil'),
                     now - datetime.timedelta(minutes=10), login='app/filer', utype='Bot'),
    ]
    comments[9]['created_at'] = 'not a time'
    live = live_claims(comments, 'issue', 'o/r#7', 'anvil', trusted, now)
    check('live_claims: the live claims', [(record['id'], record['fleet']) for record in live],
          [(1, 'other'), (2, 'anvil'), (11, 'anvil'), (12, 'anvil')])

    # 3. earliest.
    early = now - datetime.timedelta(minutes=5)
    late = now - datetime.timedelta(minutes=2)
    check('earliest: earlier created_at',
          earliest([{'id': 9, 'fleet': 'a', 'created': late},
                    {'id': 4, 'fleet': 'b', 'created': early}])['id'], 4)
    check('earliest: lower id at the same time',
          earliest([{'id': 9, 'fleet': 'a', 'created': early},
                    {'id': 4, 'fleet': 'b', 'created': early}])['id'], 4)

    # 4. claim_issue.
    fresh = FakeRun()
    check('claim_issue: no live claim posts',
          claim_issue(fresh, 'o/r#7', 'anvil', trusted, now), (True, None))
    posted = fresh.comments.get(('o/r', 7), [])
    check('claim_issue: one comment', len(posted), 1)
    check('claim_issue: the posted body', posted[0]['body'], issue_text)
    check('claim_issue: the posted user', posted[0]['user'], {'login': 'm', 'type': 'User'})
    check('claim_issue: read, post, read',
          [call[:3] for call in fresh.calls],
          [('api', '--paginate', '--slurp'), ('api', '-X', 'POST'),
           ('api', '--paginate', '--slurp')])
    before = len(fresh.calls)
    check('claim_issue: own live claim posts nothing',
          claim_issue(fresh, 'o/r#7', 'anvil', trusted, now), (True, None))
    check('claim_issue: own live claim keeps one', len(fresh.comments[('o/r', 7)]), 1)
    check('claim_issue: own live claim writes nothing',
          [call for call in fresh.calls[before:] if call[1] == '-X'], [])
    other_world = FakeRun({('o/r', 7): [
        make_comment(1, claim_text('issue', 'o/r#7', 'other'),
                     now - datetime.timedelta(minutes=30))]})
    check('claim_issue: another fleet refuses',
          claim_issue(other_world, 'o/r#7', 'anvil', trusted, now), (False, 'other'))
    check('claim_issue: another fleet posts nothing',
          [call for call in other_world.calls if call[1] == '-X'], [])
    check('claim_issue: another fleet keeps one',
          len(other_world.comments[('o/r', 7)]), 1)
    stale_world = FakeRun({('o/r', 7): [
        make_comment(1, claim_text('issue', 'o/r#7', 'other'),
                     now - datetime.timedelta(minutes=61))]})
    check('claim_issue: stale other is ignored',
          claim_issue(stale_world, 'o/r#7', 'anvil', trusted, now), (True, None))
    check('claim_issue: stale other posts',
          len(stale_world.comments[('o/r', 7)]), 2)

    # 5. race lost.
    race_lost = FakeRun()

    def lost(run, key, _posted):
        run.comments.setdefault(key, []).append(make_comment(
            500, claim_text('issue', 'o/r#7', 'other'),
            now - datetime.timedelta(minutes=1)))

    race_lost.on_post = lost
    check('race lost: refuses',
          claim_issue(race_lost, 'o/r#7', 'anvil', trusted, now), (False, 'other'))
    ours = race_lost.posted[0]
    check('race lost: deletes ours', race_lost.deleted, [ours])
    check('race lost: only other remains',
          [(comment['id'], comment['body']) for comment in race_lost.comments[('o/r', 7)]],
          [(500, claim_text('issue', 'o/r#7', 'other'))])

    # 6. race won.
    race_won = FakeRun()

    def won(run, key, _posted):
        run.comments.setdefault(key, []).append(make_comment(
            500, claim_text('issue', 'o/r#7', 'other'),
            now + datetime.timedelta(minutes=1)))

    race_won.on_post = won
    check('race won: allows',
          claim_issue(race_won, 'o/r#7', 'anvil', trusted, now), (True, None))
    ours = race_won.posted[0]
    check('race won: deletes nothing', race_won.deleted, [])
    check('race won: ours remains',
          [comment['id'] for comment in race_won.comments[('o/r', 7)]], [ours, 500])

    # 7. own claim and another fleet.
    own_race = FakeRun()

    def own_post(run, key, _posted):
        run.comments.setdefault(key, []).extend([
            make_comment(600, claim_text('issue', 'o/r#7', 'anvil'),
                         now - datetime.timedelta(seconds=2)),
            make_comment(601, claim_text('issue', 'o/r#7', 'other'),
                         now - datetime.timedelta(seconds=1))])

    own_race.on_post = own_post
    check('own claim and another fleet: allows',
          claim_issue(own_race, 'o/r#7', 'anvil', trusted, now), (True, None))
    ours = own_race.posted[0]
    check('own claim and another fleet: deletes nothing', own_race.deleted, [])
    check('own claim and another fleet: ours remains',
          ours in [comment['id'] for comment in own_race.comments[('o/r', 7)]], True)

    # 8. claim_seat.
    lease = ('nifeos/agent_workflow', 1)
    seat_run = FakeRun()
    check('claim_seat: no live claim posts',
          claim_seat(seat_run, 'nifeos/agent_workflow', 1, 'o/a', 'anvil', trusted, now),
          (True, None))
    seat_comments = seat_run.comments.get(lease, [])
    check('claim_seat: one comment', len(seat_comments), 1)
    check('claim_seat: the posted body', seat_comments[0]['body'], seat_text)
    check('claim_seat: own live claim posts nothing',
          claim_seat(seat_run, 'nifeos/agent_workflow', 1, 'o/a', 'anvil', trusted, now),
          (True, None))
    check('claim_seat: own live claim keeps one', len(seat_run.comments[lease]), 1)
    seat_other = FakeRun({lease: [
        make_comment(1, claim_text('seat', 'o/a', 'other'),
                     now - datetime.timedelta(minutes=30))]})
    check('claim_seat: another fleet refuses',
          claim_seat(seat_other, 'nifeos/agent_workflow', 1, 'o/a', 'anvil', trusted, now),
          (False, 'other'))
    check('claim_seat: another fleet posts nothing',
          [call for call in seat_other.calls if call[1] == '-X'], [])
    seat_stale = FakeRun({lease: [
        make_comment(1, claim_text('seat', 'o/a', 'other'),
                     now - datetime.timedelta(minutes=61))]})
    check('claim_seat: stale other is ignored',
          claim_seat(seat_stale, 'nifeos/agent_workflow', 1, 'o/a', 'anvil', trusted, now),
          (True, None))
    check('claim_seat: stale other posts', len(seat_stale.comments[lease]), 2)
    seat_target = FakeRun({lease: [
        make_comment(1, claim_text('seat', 'o/b', 'other'),
                     now - datetime.timedelta(minutes=30))]})
    check('claim_seat: another target is ignored',
          claim_seat(seat_target, 'nifeos/agent_workflow', 1, 'o/a', 'anvil', trusted, now),
          (True, None))
    check('claim_seat: another target posts', len(seat_target.comments[lease]), 2)
    raises('claim_seat: bad lease repository',
           lambda: claim_seat(FakeRun(), 'not-a-repo', 1, 'o/a', 'anvil', trusted, now))
    raises('claim_seat: bad lease number',
           lambda: claim_seat(FakeRun(), 'nifeos/agent_workflow', 0, 'o/a', 'anvil', trusted, now))
    raises('claim_seat: bool lease number',
           lambda: claim_seat(FakeRun(), 'nifeos/agent_workflow', True, 'o/a', 'anvil', trusted,
                              now))
    raises('claim_seat: bad target',
           lambda: claim_seat(FakeRun(), 'nifeos/agent_workflow', 1, 'o/a#1', 'anvil', trusted,
                              now))
    raises('claim_issue: bad issue',
           lambda: claim_issue(FakeRun(), 'o/r', 'anvil', trusted, now))

    # 9. failures, malformed answers and a missing read-back.
    def boom(*_args):
        raise RuntimeError('runner broke')

    try:
        claim_issue(boom, 'o/r#7', 'anvil', trusted, now)
    except RuntimeError as err:
        check('claim: a runner failure propagates', str(err), 'runner broke')
    except Exception as err:
        check('claim: a runner failure propagates', type(err).__name__, 'RuntimeError')
    else:
        check('claim: a runner failure propagates', 'no error', 'RuntimeError')

    def bad_json(*_args):
        return 'not json'

    raises('read_comments: malformed JSON', lambda: read_comments(bad_json, 'o/r', 7))
    raises('post_comment: malformed JSON',
           lambda: post_comment(bad_json, 'o/r', 7, 'body'))
    raises('read_comments: not a list of pages',
           lambda: read_comments(lambda *a: '{}', 'o/r', 7))
    raises('read_comments: a page is not a list',
           lambda: read_comments(lambda *a: '[{}]', 'o/r', 7))
    raises('read_comments: a comment without id',
           lambda: read_comments(
               lambda *a: json.dumps([[{'body': 'b', 'created_at': stamp(now), 'user': None}]]),
               'o/r', 7))
    raises('post_comment: no readable created_at',
           lambda: post_comment(lambda *a: json.dumps({'id': 1, 'created_at': 'bad'}),
                                'o/r', 7, 'body'))

    def no_read_back(*args):
        if args[1] == '-X':
            return json.dumps({'id': 7, 'created_at': stamp(now)})
        return json.dumps([[]])

    try:
        claim_issue(no_read_back, 'o/r#7', 'anvil', trusted, now)
    except ClaimError as err:
        check('claim: a missing read-back raises', str(err), 'the claim comment was not read back')
    except Exception as err:
        check('claim: a missing read-back raises', type(err).__name__, 'ClaimError')
    else:
        check('claim: a missing read-back raises', 'no error', 'ClaimError')

    bad = 0
    for label, got, want in checks:
        if got != want:
            print(f'fleet_claim selftest: {label}: got {got!r}, want {want!r}',
                  file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'fleet_claim selftest: {len(checks)} cases pass')
    return 0


def main(argv):
    if argv[1:] == ['--selftest']:
        return selftest()
    print(__doc__.split('\n\n')[1], file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
