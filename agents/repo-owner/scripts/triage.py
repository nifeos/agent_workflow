#!/usr/bin/env python3
"""Triage the open issues of a repository, and report the repositories whose inbox is stale.

    triage.py list <owner>/<repo>              open issues that are not triaged
    triage.py ready <owner>/<repo>             triaged issues that are claimable
    triage.py blockers <owner>/<repo>          blockers with the most open issues behind them
    triage.py revisit <owner>/<repo>           list old open issues to look at again
    triage.py label <owner>/<repo> <N>         add the triaged label
    triage.py security <owner>/<repo> <N>      state that its lane is security work
    triage.py hold <owner>/<repo> <N> --label L
    triage.py release <owner>/<repo> <N> --label L
    triage.py release-over [--dry-run]         release holds whose wait is over
    triage.py inbox <owner>/<repo> [--dry-run] triage the inbox within the configured budget
    triage.py missing <owner>/<repo>           incomplete trusted issues for the owner to fill
    triage.py claimed <owner>/<repo>           assigned issues whose standing claim has lapsed
    triage.py pieces <owner>/<repo>            open issues that break the one-piece rule
    triage.py escaped <owner>/<repo>           open escaped defects lacking a required field
    triage.py migrate <owner>/<repo> --dry-run | --write <count>
                                               fill in the Priority and type of triaged issues
    triage.py set-priority <owner>/<repo> <N> --priority <word> --reason <why>
                                               set the Priority of one issue
    triage.py stale <owner>/<repo> [<owner>/<repo>...]
                                               print repositories with a stale untriaged issue
    triage.py text-priority <owner>/<repo> [<owner>/<repo>...]
                                               print open issues whose text states a Priority
    triage.py --selftest

The configured ready label (default `triaged`) means the repo owner has assessed the issue, placed
it in the roadmap with a priority, and made it claimable. The configured hold labels (default
`needs-architect`, `needs-bench`, `needs-owner`, `needs-settings` and `batching`) keep it out of
the ready list, and a `Waits for:` line outside fenced code holds an issue whatever the wait names;
`hold` refuses `blocked` and `needs-owner`, which are retired on issues and pull requests, while
`release` still removes an existing `needs-owner` label. An
assignee means a lane has claimed it. `list` and `untriaged` exclude a
claimed issue, the issue labeled with the configured ledger label (default `repo-ledger`), and any
issue carrying a label in the configured ignore list (default `repo-owners`, `outbound-pending` and
`outbound-sent`, plus the configured `[lease] label` and `[outbox]` pending and sent labels).

The configured transition ready label (default `agent-ready`) is accepted during the transition
and is removed when `label` runs. The claim itself belongs to the repository claim command from the
configuration (`claim.command`); this script reads and labels, and does not claim.

`ready` reads test 4 (`deps.py refusals`) for each accepted issue, up to 20 in one call
(`deps.read_refusals_of`), and marks only the
issue that merged lane pull requests alone refuse (`deps.merged_parts`); the owner's definition says
what to do with it. An open pull request that closes or holds an issue does not take it off the
list: the configured claim command refuses such an issue, so a stale ready line is a report to
check. A cleanup issue (`CLEANUP_TITLE`) is neither read nor marked, since its parts merge while it
stays open. A read that fails leaves the line unmarked and prints `triage: #<N>: test 4 not read` on
standard error; the exit code stays 0.

`ready` also holds an issue whose body has a `Not before:` line outside fenced code until that day
begins in UTC, or whenever the line has no valid date; with two valid lines the later holds,
whatever their order. A malformed line is named on standard error as `triage: #<N>: Not before line
has no valid date: <line>`. After that check it holds an issue whose body has a `Waits for:` line
outside fenced code that `wait_lines` matches, whatever the wait names, and adds no warning. The
trust gate decides first: an issue that is not accepted is kept without its body being read, and
carries no warning.

`ready` prints the accepted issues in the order of `order_of_work.place`: a red `main`; urgent
work, started or not, oldest first; started work high to low, oldest first within each level; work
not started high to low, oldest first within each level; tie by lowercased ref. It leaves out an
issue in `Backlog` silently when `backlog_gate()` is true. Each line is
`#<number> <title> [<priority text>]`, where `priority_text` is the issue's own level (urgent,
high, medium, low) or `no priority`, or for a raised issue its own level and the higher level with
its source, as `[low, high from <ref>]`; then each untrusted one by number, with neither level nor
title. A marked line goes on ` merged part: <refs, one space between>`, each ref
`<owner>/<repo>#<M>`.

`ready` reads the waiting graph once with `deps.waiting_graph` before the issue list, and caches
it for the whole listing; it never reads it once per issue. When that read succeeds and the
repository owner is in `[trust] organizations`, `ready` builds its list from the graph's issues
of the repository, sorted by creation time and number, and uses the graph's accepted flag, so no
separate issue list is read; otherwise it reads `issues()` and checks acceptance per issue. The
waiting graph orders by effective Priority across open issues of the trusted organizations, and an
issue behind carrying `needs-bench` or `needs-architect`, or a cleanup issue, does not count. When
that read raises `Failure`, `ready` prints `triage: waiting graph not read` on standard error,
keeps exit code 0, and still orders by `order_of_work.place` from each issue's own level and
status. When the read succeeds, `print_circles` prints `triage: circle <ref> -> <ref> -> <ref>` on
standard error
for each circle that contains an issue of the repository; a circle ends the walk and is reported.
`a private repository` stands in place of the ref, in a circle and as the source of a level, when
the issue it names is private and the repository is public.

`blockers` (`triage.py blockers <owner>/<repo>`) loads trust, reads the waiting graph once, prints
its circles on standard error, and lists each accepted open issue of the repository with an issue
behind it that is not startable, most issues behind first and then by effective Priority and
number, as `#<N> <title> [<priority text>] <behind> behind: <reason>`. An issue carrying a label
in `labels['closed']`, `labels['ignore']` or `labels['ledger']` is skipped. The reason is the first
that applies: `not triaged` when it carries no ready label; `claim` when it has an assignee;
`hold: <labels>` with the sorted hold labels separated by `, ` when it carries one; `Not before
<day>` or `Not before line has no valid date` when a `Not before:` line holds it; `Waits for <what>`
for the first `wait_lines` entry when no `Not before:` line holds it, checked for an accepted issue
that has a ready label, no hold label, no blocker and no assignee; `deps.py refusals` when
`deps.refusals` prints a refusal; `deps.py refusals unread` when that read raises `Failure`;
otherwise the issue is startable and is not listed. With no line it prints nothing and exits 0.

`list` and `ready` print an issue's title only when its author is trusted or `trust.py` accepts it.
An issue that is not accepted is printed as `#<number> untrusted intake`, with no title, body or
comment. The `intake-untrusted` label is never consulted: an accepted issue that still carries it is
printed normally.

An issue's Priority is its native `Priority` issue field (Urgent, High, Medium or Low) alone. The
body states no level, and a `**Priority:**` line or `### Priority` section is ignored; a Severity
gives no level to an escaped defect. An issue with the field unset has no level, and a repository
whose owner is a user has no `Priority` field and so no level. The field is visible to organization
members only, and a token that cannot see it gets an answer without it and no error, which reads as
unset. So the query asks for `viewerCanSetFields`, which keeps the read on the login's token
(`script/gh_reads.py`), at the cost of about 6 points a page from the login's GraphQL allowance.

Every command except `ready` and `blockers` reads every open issue, oldest first, by paging through
the repository's open issues in creation order (`issues`), so a repository with more open issues
than one page loses none of them. `ready` and `blockers` take their issues from the search behind
`deps.waiting_graph`. `issues(repo, blockers=True)` sends `ISSUES_BLOCKERS_QUERY`, the same query
with each issue's native `blockedBy` node states and URLs, which `ledger.py` reads; without
`blockers` it sends `ISSUES_QUERY`. Each issue carries its native status name (`status`, or None
when unset) and the count of its open sub-issues (`open_sub_issues`), adding one when
`subIssues.totalCount` is more than the nodes read, since an unread remainder counts as open. It
also carries the count of all its sub-issues (`sub_issue_count`).

`untriaged_search_text(org, settings)` builds the search text for one organization, `org:<org>
is:issue is:open archived:false no:assignee` followed by `-label:"<name>"` for each name in the
configured ready, closed, ignore and ledger labels, deduplicated and sorted; holds are not excluded.
`untriaged_search(settings, run=gh)` sends one GraphQL search (`UNTRIAGED_QUERY`) per organization
in sorted `[trust] organizations`, with private repositories included, and returns each issue as
`number`, `repository`, `createdAt`, `updatedAt` and `private`, sorted by repository and number.
It raises `Failure` on malformed JSON, a missing search, a non-integer `issueCount`, an
`issueCount` over 1,000, or a distinct `(repository, number)` count that differs from `issueCount`.

A fleet-agent issue is one whose author is a role App, `github-actions[bot]` in a repository of a
trusted organization, or the host account naming its agent ID or whose oldest trusted
`Triage: missing` comment is at least `[triage] host_days` days before now. A role App is
`nife-smelter[bot]` or `partsfoundry-smelter[bot]`, trusted under `[trust] bots`; the other trusted
bots are not role Apps. `github-actions[bot]` is a fleet agent only in a repository whose owner is
one of `[trust] organizations`. The host account is `governance.decision_maker` when it is a
GitHub login and not an `org/team` slug. The issue names its filer's agent ID only on a line of the
exact form `Agent ID: <lowercase UUIDv7>` (`script/agent_id`'s form), in its body or in a comment by
a trusted author. A comment that another account edited last does not count, here or as a
`Triage: missing` comment, unless that account is a member (`edited_by_another` in `trust.py`). A
UUID not on such a line (an owner string, a cited ID) does not count. A comment with the output of a
reproduction is left out by `trust.outside_report`. The host account's `Triage: missing` comment is
its oldest trusted one that starts with the prefix; `[triage] host_days` defaults to 7. An
incomplete fleet-agent issue with a trusted `Triage: missing` comment is not waiting on its author:
`missing` lists it for the owner to fill, and `stale` reports it as waiting on its owner.

An issue carrying any configured hold label (`labels.holds`) or a `Waits for:` line is held:
`missing` skips it, which cannot finish it, and an incomplete held issue is not reported by
`stale`. A complete held issue is still reported by `stale`, and `inbox` labels it as at the base.

`inbox` lets every owner run triage the open issues within a bounded budget. The `[triage]` section
supplies `budget`, at most this many untriaged issues one run acts on, oldest first, `age_hours`,
the age past which an untriaged issue is stale for `stale`, and `host_days`, the age in days of a
host-account issue's oldest trusted `Triage: missing` comment after which it is fleet-agent-filed;
the shipped values remain 10, 24 and 7, and all three are integers at least 1. `inbox` reads the
untriaged issues oldest first and
stops after the configured budget. Before the pending loop, it makes one pass over the accepted
open issues carrying `main-red`, in number order: when `main_red_in_force` holds,
`set_main_red_priority` raises a missing or lower native `Priority` field to `urgent` (in a dry
run it prints the line and writes nothing). That pass counts against neither the budget nor the
triaged or missing counts, and `inbox` posts no comment and never edits a body. An issue is acted
on when its author is trusted under `[trust]`
or `trust.py` accepts it (`trust.acceptance`); an issue that is not accepted is printed as
`#<number> untrusted intake`, with no title, body or comment, is neither labelled nor commented on,
and does not count against the budget. An acceptance check that raises `config.Failure` withholds
the issue. An issue with the five labelled fields, Customer, Driver, Scope or What, Acceptance,
Dependencies or Needs or a non-empty `Blocked-by:` or `Blocked by:` line, bold or plain and
case-insensitive, each with non-empty text after the colon or written as an issue form renders it
(a `### <name>` heading whose section, up to the next heading, holds text other than `_No
response_`), gets the configured primary ready label (`labels.primary_ready`). An issue without
them gets one comment, `Triage: missing <names>.`, with the missing names in field order joined by a
comma and a space, and no ready label. Priority is never a missing field. An issue with the five
labelled fields gets the configured primary ready label even when it carries a hold label. An
incomplete issue already carrying a `Triage: missing` comment that counts is skipped; once its
fields are added, by its author or its owner, a later run labels it, comment or not. A fleet-agent
issue with a trusted `Triage: missing` comment is left for the owner, as a human-filed one is. An
issue labelled `escaped-defect` is also missing Severity, Origin or Should have caught when the
body lacks that field, read in the same two shapes; Should have caught is not required of an issue
created before `ESCAPED_CHECK_SINCE`. `Triage: missing` names them first, in the order Severity,
Origin, Should have caught, Customer, Driver, Scope, Acceptance, Dependencies.

An escaped defect with no field takes its first level from its Severity (`high`, `medium` or `low`):
`urgent` for `high`, else the Severity. No level comes from the body, and a set field is never
raised or lowered, even below the Severity, save that a trusted `main-red` label raises a missing
or lower field to `urgent`. GitHub shows the same login for an owner's write and a person's, so
`inbox` never lowers a set field, whoever set it, and a level set later by a person or
`set-priority` is kept.

For each complete, accepted issue, directly before the ready label, `inbox` reads the issue again
and writes the native `Priority` field when it is unset and `initial_priority` derives a level, or
when a trusted `main-red` label raises a missing or lower field to `urgent`, and the issue type
when the issue has none: `Bug` for an escaped defect, else `Task`. A set type is never changed, and
a field holding an option that is not a level is never written over. It posts no comment and never
edits a body. An organization without the field, the option or an enabled type of that name is left
as it is, and so is a repository owned by a user. A read or write that fails prints `#<number>
native <field|type> not written: <reason>`, and the issue is labelled all the same. After the
`#<N> triaged: <primary>` line, when the field is unset and `initial_priority` is None and no
trusted `main-red` label raises it, `inbox` also prints `#<N> no priority`.

`migrate` fills in the native `Priority` field and the type of the issues that are triaged already,
which `inbox` does not revisit. It takes each open issue that carries a ready label and no closed,
ledger or ignored label, held and claimed ones included, by number. An issue that is not accepted
prints `#<N> untrusted intake`, and nothing else about it is read or written. It writes only what is
unset: a set field is never written over, not even one below an escaped defect's Severity, a set
type is never changed, and no body is edited. An escaped defect with no field takes its first level
from its Severity. A level with no option, or a type that is not enabled, stops the run. Exactly one of two options is needed. `--dry-run` sends reads only, and prints a line
for each issue to write, `#<N> Priority <level>, type <name>` with only the unset parts (`no
priority` when no level is in force), one for each untrusted issue and each with no priority, and a
last line of counts. `--write <count>` writes nothing unless `<count>` is the number of issues to
write. It then prints the untrusted lines, reads each issue again directly before writing it, sends
the field and then the type, waits one second after each mutation, and prints a line for each issue
of the plan as it is done: what it wrote, `set already`, or `no priority`. The first read or
mutation that fails stops the run, with `triage.py: #<N>: <reason>` and no last line; what was
written stays, and a field written before a refused type is printed first. To go on, run
`--dry-run` again and give its count.

`set-priority` sets the native `Priority` field of one open issue to `--priority <word>` (`low`,
`medium`, `high` or `urgent`), higher or lower, and needs `--reason <why>` with non-empty stripped
text. `urgent` is accepted for work that meets the definition and is not an escaped defect; an
escaped defect takes it only with Severity `high`. While a trusted `main-red` label stands it
refuses any word other than `urgent`, and it accepts `urgent` there even for an escaped defect of
Severity not `high` and a field set by hand. It takes held, claimed and untriaged issues
too. It comments `Priority set to <word>:
<reason>` on the issue as the record of the level it set; a level with no such trusted comment, and
no older `Priority raised from <old> to <new>:` comment, is read as set by hand when it differs
from the first level the issue takes from its Severity (`initial_priority`). It refuses, with
`triage.py: <reason>` and exit 1, in this order: an issue that is not open (`#<N> is not an open
issue`); one that is not accepted (`#<N> untrusted intake`), of which nothing else is read or
printed; a field set to an option that is not a level; a word below what an open accepted issue
that waits behind it needs (`urgent` is a `high` floor unless this issue is an escaped defect with
Severity `high`), refused only when the word is also below the level in force, so a raise and the
level in force are never refused by this floor; a level set by hand, where the field differs from
`initial_priority` and from the last trusted record, an older record of the same value not
counting; `urgent` for an escaped defect whose Severity is not `high`; and an organization with no
`Priority` option of that name. A word below an escaped defect's Severity is accepted, because a
level set later is kept.
When the field holds the word already, it prints `#<N> Priority is <word>` and writes nothing.
Else it writes the field, posts the record comment, and prints `#<N> Priority <old or unset> to
<word>`. It writes no type, label or body.

`inbox` also takes `comment=False` to label and print without posting a `Triage: missing`
comment, `trusted` to use trust lists already read, and a `result` dict that it fills with
`triaged` (the count of labelled issues), `missing` (the count of issues printed missing), `stopped`
(true when the loop ended at the budget with `len(pending) > triaged`), `issues` (the pending
untriaged list it read, before processing) and `unread` (the numbers of the issues whose
acceptance could not be read). With `comment=False`, an issue printed as missing does not count
against `budget`: only a labelled issue does; with the default `comment=True` the count is
unchanged. `issue_accepted` takes `unread=None`: when it is a list and `trust.acceptance` raises
`Failure`, it appends the issue's number; it still returns False.

`inbox --dry-run` prints the same lines, except a `not written` line, which it never prints, and
changes nothing. `inbox` prints one line for each acted
or untrusted issue and a final line `inbox: triaged <n>, missing <n>, untriaged remaining <n>`.

`missing` reads as `inbox` does and changes nothing. It prints `#<number> missing: <names>` for each
untriaged issue from a trusted author that lacks a field, does not carry a configured hold label or
a `Waits for:` line, and either carries no trusted `Triage: missing` comment or is fleet-agent-filed,
oldest first, at most the configured budget. An issue that is not accepted prints `#<number> untrusted intake`
before the budget check and does not count against it. An accepted issue whose author is outside
`[trust]` is skipped silently, without a missing line or an `untrusted intake` line, and does not
count against the budget, because the owner fills only issues authored by a trusted author and must
not edit its body. The owner fills those issues' fields from what they already say before `inbox`
runs (`agents/repo-owner.md`, "Triage").

`escaped` prints `#<number> missing: <names>` for each open issue with the label `escaped-defect`
created on or after `ESCAPED_CHECK_SINCE` (`2026-12-31T00:00:00Z`) whose body lacks Severity, Origin
or Should have caught, oldest first, and changes nothing. An issue that is not accepted prints
`#<number> untrusted intake` and its body is not read. When the author is not trusted and the issue
is accepted, it prints `#<number> outside author, comment, do not edit: <names>` instead, because
the owner comments the exact text and does not edit the body. Issues created before that time are
not reported: they are not filled in afterwards. The repository owner runs it in the triage step of
every turn (`skills/escaped-defects/SKILL.md`).

`claimed` reports assigned issues whose standing claim has lapsed, and changes nothing. It prints
`#<number> <title> claim lapsed: <detail>` for an assigned issue whose lane pull request is merged
or closed, whose lane claim comment has no pull request after 6 hours, whose person claim has no
pull request after 14 days, or which is assigned with no claim comment after 6 hours. It skips an
issue carrying an ignored, held, closed or ledger label, or a `Waits for:` line, and an issue with
no assignee; an issue
that is not accepted prints `#<number> untrusted intake` and no title or detail. It loads trust
once, reads the issues once, prints nothing else, and returns 0. A claim marker is an HTML comment
on its own line of the form
`<!-- issue-claim: claim holder=<login> lane=<lane> pull=<owner>/<repo>#<N> -->` or
`<!-- issue-claim: release holder=<login> -->`. `standing_claim` walks comments oldest first, trusts
only one that passes `own_words` and is not `trust.outside_report`, clears the standing claim on a
release, and sets one on a claim only when none stands; its `at` is the comment's `createdAt`,
and it adds the flags `ready` (`ready=yes`) and `assigned` (`assigned=yes`). A pull reference is
read with `gh pr view` for its `state`, `closedAt` and `body`: `OPEN` is live, and `CLOSED` or
`MERGED` reports after `CLAIM_QUIET_HOURS` from `closedAt` (a missing or malformed `closedAt`
reports). `CLAIM_QUIET_HOURS` is 6 and applies to a lane claim with no pull request and
to an assignment with no claim comment; `CLAIM_PERSON_DAYS` is 14 and applies to a person's claim
with no lane and no pull request. Before printing any detail `claim_lapsed` knows no open pull
request holds the issue: `OPEN` among `issue['closed_by']` returns no detail, and
`deps.read_refusals` (imported inside `claim_lapsed`) returns no detail when any line has `OPEN` as
its second word. `CLAIM_QUIET_HOURS` also applies to the `mergedAt` of any merged lane part that
`deps.read_refusals` returns: a lane with a part merged within the window returns no detail. A pull
read that raises `Failure` prints
`triage: #<number>: claim pull not read` on standard error, prints no line for that issue, and keeps
the exit code 0.

`settle_lapsed_claim` settles a lapsed lane claim of an assigned issue that has no live lane or
open pull request: it adds the configured ready label when the claim had `ready=yes` and the issue
lacks it, posts the release comment with the release marker, and removes the assignee unless the
claim had `assigned=yes`. It never closes an issue. A claim pull closed or merged less than
`CLAIM_QUIET_HOURS` ago, or a merged refusal line newer than that, writes nothing and returns
`{'pending': True}`; a claim pull of another fleet writes nothing and returns
`{'other_fleet': True}`; a `closedBy` refusal line (a closing pull request, open or merged) holds
the claim and returns None. A person's claim with no lane and an assignment with no claim comment
are left alone.

`revisit` prints up to three open issues that nobody has looked at for 14 days or whose `Waits for:`
look-again date has come, each as `#<number> <title>`, those whose look-again date has come first,
then each by creation. It takes each accepted issue, held and claimed ones included, whose
`updatedAt` is more than 14 days before now or whose `wait_look_again_due` is true, and that carries
no ignored, ledger or closed label. An issue that is not accepted is skipped and not printed. It
changes nothing. It takes no issue number, `--label`, `--dry-run`, `--write` or `--priority`.

`inbox`, `missing`, `stale`, `list`, `ready` and `revisit` load trust once with
`trust.load_trust(settings, run=gh)`, and each acts on an issue, or prints its title, only when the
author is trusted or `trust.py` accepts it. An acceptance check that raises `config.Failure`
withholds the issue, and an unaccepted issue is never labelled, commented on or printed with its
title. The `intake-untrusted` label never decides withholding. A `Triage: missing` comment counts
only when its author is trusted and its words are its author's, as above; a GraphQL `Bot` comment
author is mapped to `<login>[bot]`, as the issue author is, while a user comment author is checked
as given.
Never edit the body of an accepted issue whose author is outside `[trust]`: any body edit to an
accepted issue, by its author or its owner, voids its acceptance until a member reapplies the
accepted label. `missing` does not list such an issue to fill.

`stale` is the trigger command. For each listed repository, `triage.py stale <owner>/<repo>
[<owner>/<repo>...]` prints `<owner>/<repo>#<number> <hours>h`, with no title, when the oldest
untriaged accepted issue that is not an incomplete issue carrying a configured hold label and is not
waiting on its author is older than `age_hours` (strictly greater), in the order given. It prints
nothing for a repository with no such issue older than `age_hours`: every untriaged issue is fresh,
not accepted, waiting on its author, or held incomplete, or there is none. Waiting on its author
means the issue is incomplete, carries a trusted `Triage: missing` comment, and is not
fleet-agent-filed. A fleet-agent issue waiting on its owner is reported, for the owner to fill. A
complete issue carrying such a comment is reported too, as `inbox` labels it.

`stale` calls `now()` once, loads trust once with `trust.load_trust(settings, run=gh)`, reports only
accepted issues, and prints no title.

`stale` is the trigger command and adds no timer or polling agent.

`text-priority` (`triage.py text-priority <owner>/<repo> [<owner>/<repo>...]`) names accepted open
issues whose body still states a Priority level, as `<owner>/<repo>#<number>`, and prints
`<owner>/<repo>#<number> untrusted intake` for an issue that is not accepted, without reading its
body. It reads open issues oldest first, accepts several repositories in order, prints no title,
changes nothing, and exits 0, or 2 with usage when no repository is given or an argument starts
with `-`. A level only in the native field is ignored.

`pieces` (`triage.py pieces <owner>/<repo>`) prints `#<number> <title>: <reasons>` for each
accepted open issue that breaks the one-piece rule (`skills/writing/one-piece.md`), oldest
first, and changes nothing. The reasons, joined by `; `, are `acceptance asks for a measurement
after its merge` when the issue's body has no `Waits for:` line and its Acceptance field holds a
phrase that asks for something after the merge (`after the merge`, `after <number>`, `once
merged`, `posted here` and the like) and a measurement word (`count`, `how many`, `number of`,
`median`, `percent`, `%`, `sample`, `reported` and the like), and `scope says the work needs
several pull requests and the issue has no sub-issues` when the Scope field (or `What`) matches `PLANNED`
(planned wording such as `each` ... `in its own pull request`, or `needs several pull requests`; a scope that only cites pull
requests is not named) and `sub_issue_count` is 0. `reported here` and `measured here` are
both such a phrase and such a word, so each counts alone. An issue that is not accepted prints
`#<number> untrusted intake` and its body is not read. It skips an issue whose title is
`CLEANUP_TITLE` or begins `Checklist:`, and one carrying a configured closed, ignored or ledger
label. It reads every open issue oldest first and changes nothing.

A triage-only run is an owner run whose brief's first line after any `Agent:` line is `triage-only
<owner>/<repo>`. It does steps 1, 2 and 4 of the start of every turn, and not steps 3, 5, 6 and 7:
it takes the seat, delegates nothing, launches no lane, runs the triage step within the configured
budget, updates the ledger Health with `ledger.py render <owner>/<repo> --owner <your owner
string> --write`, and releases the seat as the last action. It names no other item. Its trigger is
a person or the orchestrator running `triage.py stale <owner>/<repo>...` and launching that brief
for each listed repository; no unattended timer or polling agent is added, and a scheduled trigger
needs the configured decision-maker's approval.

`security` adds the label `security` to an issue, creating the label first when the repository has
none, and prints `#<N>: security`. A repository owner runs it when the issue's lane is security
work (`agents/repo-owner.md`, test 6); the label picks the reviewers (`script/senior_model`). It
takes no `--label` and no `--dry-run`.
`release --label security` takes the label off again.

`release-over` scans the accepted open issues of the waiting graph and releases a hold label whose
wait is over: `batching` on a cleanup list when its repository has no other ready issue;
`needs-owner` on an issue whose valid `Not before:` date has begun; and `needs-owner` when every
`Waits for:` line of the issue is a `release <owner>/<repo> <tag>` wait whose tag exists. It also
removes a `Waits for:` release line whose tag exists from every accepted issue, with or without a
hold label, and from an issue carrying `needs-owner` only when `needs-owner` is released in the
same run or a valid `Not before:` date still decides the label. Before it edits a body it reads
the issue again for its body and author, edits only when the author is trusted, and removes the
lines from that fresh body. It prints `<ref>: release <label>` for each release, `<ref>: removed
wait line` for each removed wait line, and ends with `release-over: <n> holds`; `--dry-run` prints
`would release <ref> <label>` and `would remove <ref> wait line` and writes nothing. A hold is left
alone when the body has a future or malformed date, a `Waits for:` line that is not a matching wait
line, a release tag read that fails, or a trusted comment whose first non-fenced line begins `Ask:`
or `Needs:`, or has a line outside fenced code that `WAIT_LINE` matches; a release wait line whose
tag does not exist or whose issue body is not editable stays too.

`for_owner` still serves `stale` and the triage-only run's `missing`; the pass no longer uses it
for an untriaged seat. `needs_fields` gives the accepted untriaged issues that lack a field, held
issues included, and the pass starts one `issue-triager` for the issues its triage step read with
`inbox` (`script/orchestrator_triage.py`). Its triage step runs `inbox` with `comment=False`, and
starts an `issue-triager`, never a full owner run or a triage-only run.

Exit 0 on success, 1 when GitHub fails, the count of `migrate --write` differs or `set-priority`
refuses, 2 on bad usage.

BUGS.

1. `inbox` reads an issue's first 100 comments; a `Triage: missing` comment past them is not seen,
   and the issue is commented again.
2. A field that a person sets between the read and the write of `inbox`, `migrate` or
   `set-priority` is overwritten.
3. A field, type or comment that was not written is not tried again, because `inbox` does not
   revisit a labelled issue. `migrate` writes the field or type.
4. `triage.py label` writes neither field nor type.
5. An issue that is closed or relabelled while `migrate` runs is still written, and one whose body
   is edited while it runs is written from the body that the list gave.
6. The labels, body and comments that `set-priority` judges by are those that the list gave just
   before.
7. `claimed` reads only an issue's first 100 comments, so a claim marker past them is seen as no
   claim comment.
8. `claimed` prints a reserved issue on every run, because a comment saying why an assignee keeps it
   is not a claim marker.
9. `revisit` goes by `updatedAt`, which any comment or label moves, the `Triage: missing` comment
   of `inbox` included. Such an issue is not listed for another 14 days, although nobody asked
   whether it still applies.
10. `set-priority` reads only the first 100 comments of an issue, so a record past them is not seen
    and the level reads as set by hand.
11. `set-priority` does not see a waiter in another repository, or one behind a chain through
    another repository or through a pull request, because `deps.py graph` reads one repository and
    the walk follows issues only.
12. `ready` and `set-priority` can disagree about the need of a waiter, since `set-priority` reads
    one repository and `ready` reads the waiting graph across repositories.
13. A refused comment after the field write leaves the new level with no record, which a later run
    reads as set by hand. Posting `Priority set to <word>: <reason>` on the issue restores the
    record.
14. A set field is never raised by Severity, so a level set below an escaped defect's Severity is
    kept; a trusted `main-red` label still raises it to `urgent`.
15. A level that a person sets by hand to `initial_priority`, or to the last recorded level, is not
    told from an agent's.
16. A body Priority line or `### Priority` section is ignored.
17. The waiting graph search reads at most 1000 open issues, since GitHub search returns no more.
18. An edge to or from a pull request is ignored, so a chain through a pull request is not followed,
    and a `Blocks:` line in a pull request body is not read.
19. `deps.refusals` reads native blockers only, so `blockers` takes an issue blocked only by a text
    line as startable.
20. A circle is printed by `triage.py` and not written to any issue.
21. `script/opencode_junior`'s `launchable_count` reads `open_issues`, which carries no body, so it
    still counts an issue that a `Not before:` line or a `Waits for:` line holds.
22. `not_before` takes a fence marker indented by four or more spaces as a fence, so an unpaired one
    hides a later `Not before:` line. So does a code block that opens on a list item's own line,
    such as `- ```sh`, since only its closing marker is seen.
23. A level raised by `inbox` for a `main-red` label or set by the record follow-up has no
    `Priority set to <word>: <reason>` record comment, so after the label is removed
    `set-priority` reads it as set by hand; posting the comment on the issue restores the record.
24. A `main-red` label whose timeline fills `TIMELINE_PAGES` pages reads as not trusted, and a
    timeline read failure ends `inbox` with exit 1.
25. The untriaged search returns at most 1,000 issues, since GitHub search returns no more.
26. A label changed between the search and `inbox` is still passed to `inbox`.
27. `result['issues']` is the list before `inbox` labelled any of it.
28. An acceptance read that keeps failing makes its repository be read at every pass, since
    `result['unread']` keeps its `triage_seen` entry `more` true.
29. A settlement whose release comment lands and whose `--remove-assignee` then fails leaves the
    issue assigned with no standing claim; nothing retries it, so it raises the `claimed` alarm and
    that alarm's engineer unassigns it. Any other failed write leaves the claim standing and the
    next pass retries.
30. A merged closing pull request that left the issue open holds the claim.
31. A claim with no pull request names no fleet, so any fleet's pass may release it.
32. `release-over` reads each release target's tags once; a failed tag read leaves that wait's hold
    in place. It removes a release wait line only when its tag exists and its issue body may be
    edited; a line inside a fence, a non-release wait line, a release wait line whose tag does not
    exist, and `needs-bench`, `needs-settings`, `needs-architect` and other `needs-owner` holds are
    left alone.
33. `release-over` acts on the labels and bodies of the waiting graph read, so a label added or
    removed after that read is not seen, and removing a label that was already removed fails the
    command.
34. The waiting graph search reads at most 1000 open issues.
35. `release-over` reads a candidate `needs-owner` issue's comments through REST, which names only
    the comment's author and not an editor, so a comment edited by another account is trusted by
    its author; a failed comment read leaves the hold in place. Before it edits a body it reads the
    issue again for its body and author, and a failed or malformed read raises `Failure`.
36. `release-over` reads an issue's body again before editing it, so an edit by another account
    between that fresh read and the body write is overwritten.
37. `release-over` writes each issue as it goes, so a failed read of one issue ends the run after
    the earlier issues' writes.

Name: the command security is provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#495,
and so are NATIVE_QUERY, SET_PRIORITY_MUTATION, SET_TYPE_MUTATION and write_native, minted
2026-12-24 (UTC) in nifeos/agent_workflow#571. read_native, native_writes, set_priority and
set_type are provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#586, and so is the
command migrate with `--write <count>`, minted 2026-12-24 (UTC) in nifeos/agent_workflow#594.
set-priority with `--reason <why>`, set_priority_level, PRIORITY_SET_COMMENT, PRIORITY_RECORD,
last_priority_record, hand_set and waiting_behind are provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#716. The command `raise` and `raise_to`, minted 2026-12-24 (UTC) in
nifeos/agent_workflow#602, and the old form of `PRIORITY_RAISED_COMMENT`, added 2026-12-20 (UTC) in
nifeos/agent_workflow#300, are removed. own_words is provisional, minted 2026-12-25 (UTC) by
lane/242-edited-readers. CLEANUP_TITLE and the mark `merged part:` are provisional, minted
2026-12-26 (UTC) in nifeos/agent_workflow#724. The command claimed, CLAIM_MARKER, CLAIM_FIELD,
CLAIM_QUIET_HOURS, CLAIM_PERSON_DAYS, in_trusted_org, comment_time, trusted_triage_time,
standing_claim, pull_state and claim_lapsed, and the setting host_days, are provisional, minted
2026-12-26 (UTC) in nifeos/agent_workflow#705. `pull_ref_parts` is provisional, minted
2026-12-27 (UTC) in nifeos/agent_workflow#757. The command revisit, with
REVISIT_DAYS, REVISIT_LIMIT, updated_at and old_issues, is provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#713. open_issues is provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#448. priority_text, print_circles and the command blockers are provisional,
minted 2026-12-26 (UTC) by lane/706-waiting-issues. `RETIRED_HOLD`, `RETIRED_ANSWER` and
`HOLD_DESCRIPTIONS` are provisional, minted 2026-12-28 (UTC) in nifeos/agent_workflow#808.
`NOT_BEFORE_LINE` and `not_before` are provisional, minted 2026-12-28 (UTC) in
nifeos/agent_workflow#809. `initial_priority`, `set_filed_priority` and the command `text-priority`
are provisional names, minted 2026-12-29 (UTC) in nifeos/agent_workflow#822. The argument
`blockers` of `issues`, `ISSUES_BLOCKERS_QUERY`, and the argument `current` of `apply_ready_label`
are provisional, minted 2026-12-29 (UTC) by lane/812-pass-reads in nifeos/agent_workflow#812.
`backlog_gate` is provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#965;
`_load_orchestrator` is private. `UNTRIAGED_QUERY`, `untriaged_search_text`, `untriaged_search`,
the keywords `comment`, `trusted` and `result` of `inbox`, and `needs_fields` are provisional,
minted 2026-12-30 (UTC) in nifeos/agent_workflow#1035. The command `pieces`, the constants `AFTER_MERGE`,
`MEASUREMENT` and `PLANNED`, the functions `acceptance_after_merge`, `pieces_reasons` and `pieces`,
and the field `sub_issue_count` are provisional, minted 2026-12-30 (UTC) in
nifeos/agent_workflow#1028. `MAIN_RED_LABEL`, `main_red_in_force` and `set_main_red_priority` are
provisional names, minted 2026-12-30 (UTC) in nifeos/agent_workflow#928.
`release_comment` and `settle_lapsed_claim` are provisional names, minted 2026-12-31 (UTC) in
nifeos/agent_workflow#1136; `_load_fleet_owner` is private. The command `release-over` and
`release_over`, `WAITS_FOR_LINE` and `old_issues_from_graph` are provisional, minted 2027-01-02
(UTC) in nifeos/agent_workflow#821; `WAIT_LINE`, `RELEASE_WAIT` and `wait_lines` keep the
provisional names minted 2026-12-28 (UTC) by lane/852-daily-waits-check, now defined here and
shared with `findings.py`. `unfenced_lines`, `stripped_unfenced`, `OWNER_HOLD` and
`wait_look_again_due` are provisional, minted 2027-01-02 (UTC) in nifeos/agent_workflow#821.
"""

import argparse
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', '..', 'script'))
import config  # noqa: E402
import order_of_work  # noqa: E402
import palette  # noqa: E402
import sonnet_fallback  # noqa: E402
import trust  # noqa: E402

Failure = config.Failure

FIELDS = (
    ('Customer', ('customer',)),
    ('Driver', ('driver',)),
    ('Scope', ('scope', 'what')),
    ('Acceptance', ('acceptance',)),
    ('Dependencies', ('dependencies', 'needs')),
)
BLOCKED_NAMES = ('blocked-by', 'blocked by')
# The label that no longer holds an issue, and what `hold` answers to it.
RETIRED_HOLD = 'blocked'
RETIRED_ANSWER = ('the label blocked is retired on issues and pull requests: hold blocked items '
                  'with needs-settings, needs-bench or batching, or record the wait with a '
                  '`Waits for:` line (agents/repo-owner.md, "What holds an issue")')
OWNER_HOLD = 'needs-owner'
_OWNER_HOLD_ANSWER = ('the label needs-owner is retired: record the wait with a `Waits for:` line '
                      'in the issue body, or hold it with needs-settings, needs-bench or batching '
                      '(agents/repo-owner.md, "What holds an issue")')
HOLD_DESCRIPTIONS = {
    'needs-owner': "Waits for the repository's owner to decide or review.",
    'needs-settings': 'Waits for a repository setting that somebody must apply.',
    'batching': 'A cleanup list that waits until its repository has nothing else ready.',
}
TRIAGE_MISSING_PREFIX = 'Triage: missing'
FORM_HEADING = re.compile(r'###\s+(.*?)\s*$')
ANY_HEADING = re.compile(r'#{1,6}\s')
AGENT_ID_LINE = re.compile(
    r'^Agent ID: [0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b',
    re.MULTILINE)
ROLE_APPS = frozenset({'nife-smelter[bot]', 'partsfoundry-smelter[bot]'})
CLAIM_QUIET_HOURS = 6
CLAIM_PERSON_DAYS = 14
CLAIM_MARKER = re.compile(r'^<!-- issue-claim: (claim|release)((?: [a-z]+=[^ ]+)*) -->$', re.M)
CLAIM_FIELD = re.compile(r' ([a-z]+)=([^ ]+)')
NO_RESPONSE = '_No response_'
CLEANUP_TITLE = 'Cleanup: small findings'
NOT_BEFORE_LINE = re.compile(r'^Not before:\s*([0-9]{4}-[0-9]{2}-[0-9]{2});\s*\S.*$')
WAITS_FOR_LINE = re.compile(r'^\s*Waits for:')
WAIT_LINE = re.compile(r'^\s*Waits for:\s*(\S.*?)\s*;\s*(\S(?:.*\S)?)\s+looks again\b(.*)$')
RELEASE_WAIT = re.compile(r'^release\s+([A-Za-z0-9-]+/[A-Za-z0-9._-]+)\s+(\S+)$')
AFTER_MERGE = re.compile(
    r'\b(?:after (?:the |its |this |it )?(?:merge|merges|last part lands|last part|last one|[0-9]+)'
    r'|once (?:merged|it merges|this merges|this lands)'
    r'|when (?:it|this) (?:merges|lands)'
    r'|posted here|linked here|reported here|measured here)\b',
    re.IGNORECASE)
MEASUREMENT = re.compile(
    r'\b(?:count|counts|number of|how many|how often|median|average|mean|percent|percentage'
    r'|rate|sample|share|fraction|measured|reported)\b|%',
    re.IGNORECASE)
PLANNED = re.compile(
    r'\beach\s+(?:as\s+)?(?:(?:a|an)\s+|its\s+own\s+)pull\s+request\b'
    r'|\b(?:in|as)\s+its\s+own\s+pull\s+request\b'
    r'|\bneeds\s+(?:several|two|three|four|five|six)\s+pull\s+requests\b',
    re.IGNORECASE)
REVISIT_DAYS = 14
REVISIT_LIMIT = 3
PRIORITIES = ('low', 'medium', 'high')
# The levels in force, lowest first. The body's line cannot say `urgent`; the field can, and a
# Severity of `high` gives it.
LEVELS = (*PRIORITIES, 'urgent')
ESCAPED_DEFECT_LABEL = 'escaped-defect'
MAIN_RED_LABEL = 'main-red'
PRIORITY_SET_COMMENT = 'Priority set to {level}: {reason}'
PRIORITY_RECORD = re.compile(
    r'^Priority (?:set to (low|medium|high|urgent)|raised from \S+ to '
    r'(low|medium|high|urgent)):')
WORK_FORM = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', '..', '..',
    '.github', 'ISSUE_TEMPLATE', 'work.yml'))
ESCAPED_FORM = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', '..', '..',
    '.github', 'ISSUE_TEMPLATE', 'escaped-defect.yml'))
ESCAPED_FIELDS = (
    ('Severity', ('severity',)),
    ('Origin', ('origin',)),
    ('Should have caught', ('should have caught',)),
)
ESCAPED_CHECK_SINCE = '2026-12-31T00:00:00Z'
# The value of `viewerCanSetFields` is not used. The word `viewer` and the native `Priority` field
# through `issueFieldValues` keep this read on the login's token (`WHO_ASKS` in
# `script/gh_reads.py`): a token that cannot see the Priority field gets an answer without it and
# no error, which reads as unset.
ISSUES_QUERY = '''query($owner: String!, $name: String!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    issues(first: 100, after: $endCursor, states: OPEN,
           orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        title
        createdAt
        updatedAt
        body
        status { name }
        subIssues(first: 100) { totalCount nodes { state } }
        viewerCanSetFields
        issueFieldValues(first: 100) {
          nodes {
            ... on IssueFieldSingleSelectValue {
              name
              field { ... on IssueFieldSingleSelect { name } }
            }
          }
        }
        author { __typename login }
        labels(first: 100) { nodes { name } }
        assignees(first: 100) { nodes { login } }
        comments(first: 100) {
          nodes { author { __typename login } body createdAt lastEditedAt editor { __typename login } }
        }
        closedByPullRequestsReferences(first: 20, includeClosedPrs: false) { nodes { state } }
        timelineItems(last: 1, itemTypes: [ASSIGNED_EVENT]) {
          nodes { ... on AssignedEvent { createdAt } }
        }
      }
    }
  }
}'''
ISSUES_BLOCKERS_QUERY = ISSUES_QUERY.replace(
    '        timelineItems(last: 1, itemTypes: [ASSIGNED_EVENT]) {',
    '        blockedBy(first: 100) { nodes { state url } }\n'
    '        timelineItems(last: 1, itemTypes: [ASSIGNED_EVENT]) {')
# The value of `viewerCanSetFields` is read: without it the writes are not tried. The word `viewer`
# and the native `Priority` field through `issueFieldValues` also keep this read on the login's
# token (`script/gh_reads.py`), as for `ISSUES_QUERY`.
NATIVE_QUERY = '''query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    owner {
      ... on Organization {
        issueTypes(first: 100) { nodes { id name isEnabled } }
        issueFields(first: 100) {
          nodes { ... on IssueFieldSingleSelect { id name options { id name } } }
        }
      }
    }
    issue(number: $number) {
      id viewerCanSetFields
      issueType { name }
      issueFieldValues(first: 100) {
        nodes {
          ... on IssueFieldSingleSelectValue {
            name field { ... on IssueFieldSingleSelect { name } }
          }
        }
      }
    }
  }
}'''
SET_PRIORITY_MUTATION = '''mutation($issue: ID!, $field: ID!, $option: ID!) {
  setIssueFieldValue(input: {issueId: $issue, issueFields: [{fieldId: $field, singleSelectOptionId: $option}]}) { issue { id } }
}'''
SET_TYPE_MUTATION = '''mutation($issue: ID!, $type: ID!) {
  updateIssueIssueType(input: {issueId: $issue, issueTypeId: $type}) { issue { id } }
}'''
UNTRIAGED_QUERY = '''
query($search: String!, $endCursor: String) {
  search(query: $search, type: ISSUE, first: 100, after: $endCursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes { ... on Issue {
      number createdAt updatedAt
      repository { nameWithOwner isPrivate }
    } }
  }
}
'''


def gh(*args, input_text=None):
    try:
        run = subprocess.run(['gh', *args], input=input_text, capture_output=True, text=True,
                             timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Failure(f'gh timed out after {config.GH_TIMEOUT} s')
    if run.returncode != 0:
        raise Failure(run.stderr.strip() or f'gh exited {run.returncode}')
    return run.stdout


def issues(repo, blockers=False):
    owner, sep, name = repo.partition('/')
    if not sep or not owner or not name:
        raise Failure(f'{repo}: expected <owner>/<repo>')
    out = gh('api', 'graphql', '--paginate', '--slurp',
             '-f', f'owner={owner}', '-f', f'name={name}',
             '-f', 'query=' + (ISSUES_BLOCKERS_QUERY if blockers else ISSUES_QUERY))
    try:
        pages = json.loads(out or '[]')
    except ValueError:
        raise Failure(f'{repo}: the issue list is not JSON')
    if not isinstance(pages, list):
        raise Failure(f'{repo}: the issue list is malformed')
    items = []
    for page in pages:
        try:
            nodes = page['data']['repository']['issues']['nodes']
        except (KeyError, TypeError):
            raise Failure(f'{repo}: the issue list is malformed')
        if not isinstance(nodes, list):
            raise Failure(f'{repo}: the issue list is malformed')
        items.extend(_issue_from_node(node) for node in nodes)
    return items


def open_issues(repo):
    """The open issues of `repo`, as `gh issue list` gives them, which `ready` and `untriaged` can
    read. It carries no title, body, author or Priority, reads at most 1,000 issues, and has only
    the number, labels and assignees fields so that the App's token can answer
    (`script/gh_reads.py`)."""
    out = gh('issue', 'list', '-R', repo, '--state', 'open', '--json',
             'number,labels,assignees', '--limit', '1000')
    try:
        found = json.loads(out)
    except ValueError:
        raise Failure(f'{repo}: the issue list is malformed')
    if not isinstance(found, list):
        raise Failure(f'{repo}: the issue list is malformed')
    return found


def untriaged_search_text(org, settings):
    """The search text for the untriaged issues of `org`: open, unassigned issues without a
    configured ready, closed, ignore or ledger label; holds are not excluded."""
    labels = settings['labels']
    excluded = (set(labels['ready']) | set(labels['closed'])
                | set(labels.get('ignore', ())) | {labels['ledger']})
    parts = [f'org:{org}', 'is:issue', 'is:open', 'archived:false', 'no:assignee']
    parts += [f'-label:"{name}"' for name in sorted(excluded)]
    return ' '.join(parts)


def untriaged_search(settings, run=gh):
    """The untriaged issues of the trusted organizations, one search per organization.

    Returns a list of `{'number', 'repository', 'createdAt', 'updatedAt', 'private'}` sorted by
    repository and number. Raises `Failure` on malformed JSON, a missing search, a non-integer
    `issueCount`, an `issueCount` over 1,000, or a distinct `(repository, number)` count that
    differs from `issueCount`."""
    def malformed(org):
        return Failure(f'{org}: the untriaged search is malformed')

    found = {}
    for org in sorted(settings['trust']['organizations']):
        text = untriaged_search_text(org, settings)
        out = run('api', 'graphql', '--paginate', '--slurp', '-f', f'search={text}',
                  '-f', 'query=' + UNTRIAGED_QUERY)
        try:
            pages = json.loads(out or '[]')
        except ValueError:
            raise Failure(f'{org}: the untriaged search is not JSON')
        if not isinstance(pages, list):
            raise malformed(org)
        seen = set()
        count = None
        for page in pages:
            if not isinstance(page, dict) or not isinstance(page.get('data'), dict):
                raise malformed(org)
            search = page['data'].get('search')
            if not isinstance(search, dict):
                raise malformed(org)
            page_count = search.get('issueCount')
            if type(page_count) is not int or page_count < 0:
                raise malformed(org)
            if page_count > 1000:
                raise Failure(f'{org}: the untriaged search has more open issues than GitHub '
                              'search returns')
            nodes = search.get('nodes')
            if not isinstance(nodes, list):
                raise malformed(org)
            count = page_count
            for node in nodes:
                if not isinstance(node, dict):
                    raise malformed(org)
                number = node.get('number')
                created = node.get('createdAt')
                updated = node.get('updatedAt')
                repository = node.get('repository')
                if (type(number) is not int or number < 1
                        or comment_time(created) is None or comment_time(updated) is None
                        or not isinstance(repository, dict)
                        or not isinstance(repository.get('nameWithOwner'), str)
                        or not repository['nameWithOwner']
                        or not isinstance(repository.get('isPrivate'), bool)):
                    raise malformed(org)
                name = repository['nameWithOwner']
                seen.add((name, number))
                found[(name, number)] = {
                    'number': number, 'repository': name, 'createdAt': created,
                    'updatedAt': updated, 'private': repository['isPrivate']}
        if pages and count is not None and len(seen) != count:
            raise Failure(f'{org}: the untriaged search is incomplete: '
                          f'{len(seen)} of {count} open issues')
    return [found[key] for key in sorted(found)]


def native_priority(node):
    """The option name of the node's native `Priority` field, or None."""
    for value in (node.get('issueFieldValues') or {}).get('nodes') or []:
        if ((value or {}).get('field') or {}).get('name') == 'Priority':
            return value.get('name')
    return None


def _issue_from_node(node):
    author = node.get('author')
    if author is None:
        mapped_author = None
    elif author.get('__typename') == 'Bot':
        mapped_author = {'login': 'app/' + (author.get('login') or ''), 'is_bot': True}
    else:
        mapped_author = {'login': author.get('login'), 'is_bot': False}
    labels = node.get('labels') or {}
    assignees = node.get('assignees') or {}
    comments = node.get('comments') or {}
    closed = node.get('closedByPullRequestsReferences')
    closed_by = []
    if isinstance(closed, dict) and isinstance(closed.get('nodes'), list):
        closed_by = [entry.get('state') for entry in closed['nodes']
                     if isinstance(entry, dict) and isinstance(entry.get('state'), str)]
    blocked = node.get('blockedBy')
    blocked_nodes = []
    if isinstance(blocked, dict) and isinstance(blocked.get('nodes'), list):
        blocked_nodes = [{'state': entry.get('state'), 'url': entry.get('url')}
                         for entry in blocked['nodes'] if isinstance(entry, dict)]
    timeline = node.get('timelineItems')
    assigned_at = None
    if isinstance(timeline, dict):
        entries = timeline.get('nodes')
        if isinstance(entries, list) and entries and isinstance(entries[0], dict):
            assigned_at = entries[0].get('createdAt')
    level = (native_priority(node) or '').lower()
    status = node.get('status')
    mapped_status = (status.get('name') if isinstance(status, dict)
                     and isinstance(status.get('name'), str) else None)
    sub_issues = node.get('subIssues')
    open_sub_issues = 0
    sub_issue_count = 0
    if (isinstance(sub_issues, dict) and isinstance(sub_issues.get('nodes'), list)
            and type(sub_issues.get('totalCount')) is int):
        sub_nodes = sub_issues['nodes']
        open_sub_issues = sum(1 for sub in sub_nodes
                              if isinstance(sub, dict) and sub.get('state') == 'OPEN')
        if sub_issues['totalCount'] > len(sub_nodes):
            open_sub_issues += 1
        sub_issue_count = sub_issues['totalCount']
    return {
        'number': node['number'],
        'title': node.get('title'),
        'labels': [{'name': label['name']} for label in labels.get('nodes', [])],
        'assignees': [{'login': assignee['login']} for assignee in assignees.get('nodes', [])],
        'createdAt': node.get('createdAt'),
        'updatedAt': node.get('updatedAt'),
        'status': mapped_status,
        'open_sub_issues': open_sub_issues,
        'sub_issue_count': sub_issue_count,
        'body': node.get('body'),
        'comments': [
            {'author': ({'login': author_login(comment['author'])}
                        if comment.get('author') else None),
             'body': comment.get('body'),
             'createdAt': comment.get('createdAt'),
             'edit': {key: comment.get(key) for key in ('author', 'lastEditedAt', 'editor')}}
            for comment in comments.get('nodes', [])
        ],
        'author': mapped_author,
        'priority': level if level in LEVELS else None,
        'closed_by': closed_by,
        'blockedBy': {'nodes': blocked_nodes},
        'assignedAt': assigned_at,
    }


def names(issue):
    return {label['name'] for label in issue.get('labels', [])}


def classify(issue, labels):
    found = names(issue)
    return {
        'triaged': bool(found & set(labels['ready'])),
        'holds': sorted(found & set(labels['holds'])),
        'closed': bool(found & set(labels['closed'])),
        'claimed': bool(issue.get('assignees')),
        'ledger': labels['ledger'] in found,
    }


def untriaged(items, labels):
    ignored = set(labels.get('ignore', ()))
    return [i for i in items if not (names(i) & ignored)
            and not classify(i, labels)['triaged']
            and not classify(i, labels)['closed'] and not classify(i, labels)['claimed']
            and not classify(i, labels)['ledger']]


def _fence_outside(body):
    """Yield `(index, line)` for each line of `body` outside fenced code.

    A fence opens on a line whose first non-space characters are three or more backticks or
    tildes, unless a backtick opener has a further backtick on the line, and closes on a line of
    the same character, at least as long, with nothing but spaces after it; an unclosed fence
    runs to the end."""
    fence = None
    for index, raw in enumerate((body or '').split('\n')):
        line = raw[:-1] if raw.endswith('\r') else raw
        stripped = line.lstrip()
        if fence is not None:
            opener, length = fence
            run = 0
            while run < len(stripped) and stripped[run] == opener:
                run += 1
            if run >= length and stripped[run:].strip(' ') == '':
                fence = None
            continue
        run = 0
        if stripped.startswith('`'):
            while run < len(stripped) and stripped[run] == '`':
                run += 1
            if run >= 3 and '`' not in stripped[run:]:
                fence = ('`', run)
                continue
        elif stripped.startswith('~'):
            while run < len(stripped) and stripped[run] == '~':
                run += 1
            if run >= 3:
                fence = ('~', run)
                continue
        yield index, line


def unfenced_lines(body):
    """Yield each line of `body` outside fenced code."""
    for _index, line in _fence_outside(body):
        yield line


def stripped_unfenced(body):
    """Yield each line of `body` outside fenced code, with list and quote marks removed."""
    for line in unfenced_lines(body):
        yield re.sub(r'^[\s>*-]*', '', line)


def not_before(body, current):
    """`(held, day, bad)` of an issue body and an aware UTC datetime `current`.

    `day` is the latest valid `Not before: <YYYY-MM-DD>; <reason>` line outside fenced code, or
    None; `bad` is the first line beginning `Not before:` that has no valid date, or None; `held`
    is true when `bad` is not None or `day` is later than `current`'s date."""
    day = None
    bad = None
    for line in unfenced_lines(body):
        if not line.startswith('Not before:'):
            continue
        found = NOT_BEFORE_LINE.match(line)
        if found:
            try:
                when = datetime.datetime.strptime(found.group(1), '%Y-%m-%d').date()
            except ValueError:
                when = None
            if when is not None:
                if day is None or when > day:
                    day = when
                continue
        if bad is None:
            bad = line
    held = bad is not None or (day is not None and day > current.date())
    return held, day, bad


def ready(items, labels, current=None, accepted=None, warnings=None):
    ignored = set(labels.get('ignore', ()))
    if current is None:
        current = now()
    kept = []
    for issue in items:
        if not (not (names(issue) & ignored)
                and classify(issue, labels)['triaged']
                and not classify(issue, labels)['holds']
                and not classify(issue, labels)['closed']
                and not classify(issue, labels)['claimed']):
            continue
        if accepted is not None and not accepted(issue):
            kept.append(issue)
            continue
        held, _day, bad = not_before(issue.get('body') or '', current)
        if held:
            if bad is not None and warnings is not None:
                warnings.append((issue['number'], bad))
            continue
        if wait_lines(issue.get('body') or ''):
            continue
        kept.append(issue)
    return kept


def section_text(lines):
    """The text of an issue form's section: the lines before the next heading, stripped.

    None when the section is empty or holds only `_No response_`, which GitHub writes for an
    input left blank."""
    kept = []
    for line in lines:
        if ANY_HEADING.match(line):
            break
        kept.append(line)
    text = '\n'.join(kept).strip()
    if not text or text == NO_RESPONSE:
        return None
    return text


def field_text(body, names):
    """The text of the first matching field with non-empty text, else None.

    A field is a line `<name>: <text>`, bold or plain and in any case, or a `### <name>`
    heading and its section, as GitHub renders an issue form's input."""
    lines = (body or '').splitlines()
    for index, line in enumerate(lines):
        heading = FORM_HEADING.match(line)
        for name in names:
            found = re.match(r'\s*(?:\*\*)?' + re.escape(name) + r'(?:\*\*)?:\s*'
                             r'(?:\*\*)?(.*)$', line, re.IGNORECASE)
            if found and found.group(1).strip():
                return found.group(1).strip()
            if heading and heading.group(1).lower() == name:
                text = section_text(lines[index + 1:])
                if text:
                    return text
    return None


def priority_word(text, words=PRIORITIES):
    """The priority word a field's text leads with, lowercased, or None."""
    found = re.match(r'[A-Za-z]+', (text or '').strip())
    word = found.group(0).lower() if found else None
    return word if word in words else None


def severity_word(body):
    """The severity vocabulary word an escaped defect's Severity field leads with, or None."""
    return priority_word(field_text(body, ('severity',)))


def origin_text(body):
    """The text of an escaped defect's Origin field, or None."""
    return field_text(body, ('origin',))


def priority_for(issue):
    """The Priority in force for an issue: the native field alone, when it is a level."""
    level = issue.get('priority')
    return level if level in LEVELS else None


def initial_priority(issue):
    """The first level triage derives from Severity when an escaped defect's field is unset."""
    if ESCAPED_DEFECT_LABEL not in names(issue):
        return None
    severity = severity_word(issue.get('body') or '')
    if severity is None:
        return None
    return 'urgent' if severity == 'high' else severity


def priority_text(issue, waiting, repo):
    """The issue's own level or `no priority`, and the raised level and source when waiting has
    one."""
    own = priority_for(issue) or 'no priority'
    entry = ((waiting or {}).get('order') or {}).get(
        f"{repo}#{issue['number']}".lower()) if repo else None
    if entry and entry.get('source'):
        return f"{own}, {entry.get('level')} from {entry['source']}"
    return own


def print_circles(repo, waiting):
    """Print to stderr one line for each cycle of `waiting` that contains an issue of `repo`, with
    the refs of private issues only when `repo` is private."""
    import deps  # here, since deps imports this module
    issues = waiting['issues']
    for cycle in waiting['cycles']:
        ours = [ref for ref in cycle if ref.partition('#')[0].lower() == repo.lower()]
        if ours:
            text = deps.circle_text(cycle, issues, issues[ours[0].lower()]['private'])
            print(f'triage: circle {text}', file=sys.stderr)


def last_priority_record(issue, trusted):
    """The level of the last trusted Priority record comment, or None."""
    level = None
    for comment in issue.get('comments', []):
        if not own_words(comment, trusted):
            continue
        login = author_login(comment.get('author'))
        body = comment.get('body')
        if trust.outside_report(login, body, trusted.bots):
            continue
        if not isinstance(body, str):
            continue
        found = PRIORITY_RECORD.match(body.split('\n', 1)[0])
        if found:
            level = found.group(1) or found.group(2)
    return level


def hand_set(issue, value, trusted):
    """True when a set field's level counts as set by hand."""
    if value is None:
        return False
    filed = initial_priority(issue)
    if value == filed:
        return False
    return last_priority_record(issue, trusted) != value


def waiting_behind(repo, number, settings, items, trusted):
    """The highest Priority needed by an accepted open issue that waits behind this one."""
    import deps  # here, since deps imports this module
    by_ref = {f'{repo}#{issue["number"]}'.lower(): issue for issue in items}
    edges = [(blocker.lower(), blocked.lower())
             for blocker, blocked in deps.graph(repo, settings, trusted)]
    start = f'{repo}#{number}'.lower()
    reached = {start}
    accepted = {}
    changed = True
    while changed:
        changed = False
        for blocker, blocked in edges:
            if blocker not in reached or blocked in reached or blocked not in by_ref:
                continue
            if blocked not in accepted:
                accepted[blocked] = issue_accepted(
                    repo, by_ref[blocked], trusted, run=gh)
            if accepted[blocked]:
                reached.add(blocked)
                changed = True
    levels = {}
    for ref in reached:
        if ref == start:
            continue
        issue = by_ref[ref]
        if (names(issue) & {'needs-bench', 'needs-architect'}
                or issue.get('title') == CLEANUP_TITLE):
            continue
        level = priority_for(issue)
        if level is not None:
            levels.setdefault(level, []).append(issue['number'])
    if not levels:
        return (None, [])
    needed = max(levels, key=LEVELS.index)
    return (needed, [f'{repo}#{issue_number}' for issue_number in sorted(levels[needed])])


def _load_orchestrator():
    """`script/orchestrator.py` loaded by path, with no `__pycache__` left."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        '..', '..', '..', 'script', 'orchestrator.py')
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader('orchestrator', path)
        spec = importlib.util.spec_from_loader('orchestrator', loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def backlog_gate(env=None):
    """True when the pass does not offer issues in `Backlog` (`[pass] start_backlog` false); the
    gate is off when the policy cannot be read."""
    try:
        return not _load_orchestrator().load_policy(env=env, announce=False).get(
            'start_backlog', True)
    except Exception:
        return False


def by_priority(issue, waiting=None, repo=None):
    """A sort key: the one order of work from `order_of_work.place`."""
    return order_of_work.place(order_of_work.issue_item(issue, repo),
                               (waiting or {}).get('order') or {})


def escaped_missing(body):
    """The canonical escaped-defect field names the body lacks, in form order."""
    return [name for name, names_ in ESCAPED_FIELDS if not field_text(body, names_)]


def missing_fields(body, labels=(), created=None):
    """The canonical field names, in form order, that the body does not carry.

    An escaped defect's Severity, Origin and Should have caught are missing when the body
    lacks them; Should have caught is not required of an issue created before
    ESCAPED_CHECK_SINCE. Priority is never reported missing."""
    absent = escaped_missing(body) if ESCAPED_DEFECT_LABEL in labels else []
    if 'Should have caught' in absent:
        when = comment_time(created)
        if when is not None and when < comment_time(ESCAPED_CHECK_SINCE):
            absent.remove('Should have caught')
    for name, names_ in FIELDS:
        if field_text(body, names_):
            continue
        if name == 'Dependencies' and field_text(body, BLOCKED_NAMES):
            continue
        absent.append(name)
    return absent


def form_fields(path):
    """Each input, textarea and dropdown of an issue form, in order, as a dict with `type`,
    `label`, `required` and `options`.

    It reads the layout this repository's forms are written in (two-space indentation, one key
    per line), not YAML."""
    elements = []
    with open(path, encoding='utf-8') as f:
        for line in f.read().splitlines():
            start = re.fullmatch(r'  - type: (\S+)', line)
            label = re.fullmatch(r'      label: (.+)', line)
            required = re.fullmatch(r'      required: (true|false)', line)
            option = re.fullmatch(r'        - (.+)', line)
            if start:
                elements.append({'type': start.group(1), 'label': None, 'required': False,
                                 'options': []})
            elif elements and label:
                elements[-1]['label'] = label.group(1).strip('"')
            elif elements and required:
                elements[-1]['required'] = required.group(1) == 'true'
            elif elements and option:
                elements[-1]['options'].append(option.group(1).strip('"'))
    return [element for element in elements if element['type'] != 'markdown']


def form_labels(path):
    """The top-level `labels` of an issue form, as a list, empty when the form has none."""
    labels = []
    with open(path, encoding='utf-8') as f:
        for line in f.read().splitlines():
            found = re.fullmatch(r'labels:\s*\[(.*)\]\s*', line)
            if found:
                labels = [item.strip().strip('"')
                          for item in found.group(1).split(',') if item.strip()]
                break
    return labels


def form_body(elements, values):
    """The issue body GitHub renders from a form's elements and the values typed into them."""
    return '\n\n'.join(
        f"### {element['label']}\n\n{values.get(element['label']) or NO_RESPONSE}"
        for element in elements) + '\n'


def author_login(author):
    """The login to pass to `trust.author_trusted`, with a bot written as `<name>[bot]`.

    A GraphQL bot whose login is `app/<name>` becomes `<name>[bot]`, a bot login without the suffix
    gets it, an already suffixed bot login is unchanged, and no author returns None."""
    if not author:
        return None
    login = author.get('login')
    bot = author.get('is_bot') or author.get('__typename') == 'Bot'
    if not bot or not isinstance(login, str):
        return login
    if login.startswith('app/'):
        login = login[4:]
    if not login.endswith('[bot]'):
        login = login + '[bot]'
    return login


def issue_author_trusted(issue, trusted):
    return trust.author_trusted(author_login(issue.get('author')), trusted)


def main_red_in_force(repo, issue, trusted, run=None):
    """True when `issue`'s `main-red` label is in force: its newest `main-red` label event is a
    `labeled` event by a trusted account. A `Failure` of the timeline read propagates."""
    run = run or gh
    if MAIN_RED_LABEL not in names(issue):
        return False
    events = trust.timeline(repo, issue['number'], run=run)
    if events is None:
        return False
    newest = None
    for event in events:
        if event.get('label') == MAIN_RED_LABEL and event.get('event') in (
                'labeled', 'unlabeled'):
            newest = event
    if newest is None or newest['event'] != 'labeled':
        return False
    actor = newest.get('actor') or {}
    login = author_login({'login': actor.get('login'),
                          '__typename': 'Bot' if actor.get('type') == 'Bot' else 'User'})
    return trust.author_trusted(login, trusted)


def issue_accepted(repo, issue, trusted, run=gh, unread=None):
    """True when the author is trusted or `trust.acceptance` accepts the issue.

    When `unread` is a list and `trust.acceptance` raises `Failure`, it appends the issue's number
    and the result is False."""
    login = author_login(issue.get('author'))
    if trust.author_trusted(login, trusted):
        return True
    item = {
        'number': issue['number'],
        'author': login,
        'author_type': 'Bot' if (issue.get('author') or {}).get('is_bot') else 'User',
        'labels': sorted(names(issue)),
        'pull_request': False,
    }
    try:
        verdict = trust.acceptance(repo, item, trusted, run=run)
    except Failure:
        if isinstance(unread, list):
            unread.append(issue['number'])
        return False
    return isinstance(verdict, trust.Verdict) and verdict.accepted


def own_words(comment, trusted):
    """True when a trusted author wrote `comment` and no other account edited it last
    (`trust.edited_by_another`)."""
    return (trust.author_trusted(author_login(comment.get('author')), trusted)
            and not trust.edited_by_another(comment.get('edit') or {}, trusted))


def has_triage_comment(issue, trusted):
    for comment in issue.get('comments', []):
        if not own_words(comment, trusted):
            continue
        body = comment.get('body')
        if isinstance(body, str) and body.startswith(TRIAGE_MISSING_PREFIX):
            return True
    return False


def in_trusted_org(repo, settings):
    """True when `repo` is `<owner>/<name>` of an organization in `[trust] organizations`."""
    if not isinstance(repo, str):
        return False
    owner, sep, name = repo.partition('/')
    if not sep or not owner or not name or '/' in name:
        return False
    organizations = {name.lower() for name in settings['trust']['organizations']}
    return owner.lower() in organizations


def comment_time(text):
    """The UTC datetime of a `YYYY-MM-DDTHH:MM:SSZ` string, else None."""
    if not isinstance(text, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', text):
        return None
    try:
        return datetime.datetime.strptime(
            text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def trusted_triage_time(issue, trusted):
    """The earliest trusted `Triage: missing` comment's creation time, else None."""
    times = []
    for comment in issue.get('comments') or []:
        if not own_words(comment, trusted):
            continue
        body = comment.get('body')
        if not isinstance(body, str) or not body.startswith(TRIAGE_MISSING_PREFIX):
            continue
        if trust.outside_report(author_login(comment.get('author')), body, trusted.bots):
            continue
        when = comment_time(comment.get('createdAt'))
        if when is not None:
            times.append(when)
    return min(times) if times else None


def is_fleet_agent(issue, trusted, settings, repo=None, current=None):
    """True when the issue's author is a role App, a trusted-organization github-actions[bot], or
    the host account naming its agent ID or past `host_days` from its oldest trusted Triage
    comment."""
    if not issue_author_trusted(issue, trusted):
        return False
    author = issue.get('author') or {}
    if author.get('is_bot') or author.get('__typename') == 'Bot':
        login = (author_login(author) or '').lower()
        if login in ROLE_APPS:
            return True
        return (login == 'github-actions[bot]' and repo is not None
                and in_trusted_org(repo, settings))
    host = settings['governance']['decision_maker']
    if '/' in host or (author.get('login') or '').lower() != host.lower():
        return False
    texts = [issue.get('body') or '']
    for comment in issue.get('comments') or []:
        login = author_login(comment.get('author'))
        body = comment.get('body')
        if own_words(comment, trusted) and not trust.outside_report(login, body, trusted.bots):
            texts.append(body or '')
    if any(AGENT_ID_LINE.search(text) for text in texts):
        return True
    if current is not None:
        when = trusted_triage_time(issue, trusted)
        if when is not None and current - when >= datetime.timedelta(
                days=settings['triage']['host_days']):
            return True
    return False


def standing_claim(issue, trusted):
    """The standing claim marker on an issue, or None, reading trusted comments oldest first.

    The dict carries `holder`, `lane`, `pull`, `at`, and the flags `ready` (`ready=yes`) and
    `assigned` (`assigned=yes`)."""
    claim = None
    for comment in issue.get('comments') or []:
        if not own_words(comment, trusted):
            continue
        body = comment.get('body')
        if not isinstance(body, str):
            continue
        if trust.outside_report(author_login(comment.get('author')), body, trusted.bots):
            continue
        for kind, raw in CLAIM_MARKER.findall(body):
            values = dict(CLAIM_FIELD.findall(raw))
            if kind == 'release':
                claim = None
            elif claim is None:
                claim = {
                    'holder': values.get('holder'),
                    'lane': values.get('lane'),
                    'pull': values.get('pull'),
                    'at': comment_time(comment.get('createdAt')),
                    'ready': 'ready' in values,
                    'assigned': 'assigned' in values,
                }
    return claim


def pull_ref_parts(ref):
    """`(repo, owner, name, number)` of a pull reference, or None when malformed."""
    repo, sep, number = ref.partition('#') if isinstance(ref, str) else ('', '', '')
    owner, slash, name = repo.partition('/')
    if (not sep or not slash or not owner or not name or '/' in name
            or not re.fullmatch(r'[0-9]+', number) or int(number) < 1):
        return None
    return repo, owner, name, int(number)


def pull_state(ref, run=None):
    """The `(state, closedAt, body)` of a pull reference, or a `Failure` when it cannot be read."""
    parts = pull_ref_parts(ref)
    if parts is None:
        raise Failure(f'{ref!r}: expected <owner>/<repo>#<N>')
    repo, _, _, number = parts
    out = (run or gh)('pr', 'view', str(number), '-R', repo, '--json', 'state,closedAt,body')
    try:
        answer = json.loads(out)
    except (ValueError, TypeError):
        raise Failure(f'{ref}: the pull request state is not JSON')
    if not isinstance(answer, dict):
        raise Failure(f'{ref}: the pull request state is malformed')
    state = answer.get('state')
    if state not in ('OPEN', 'CLOSED', 'MERGED'):
        raise Failure(f'{ref}: the pull request state is malformed')
    return state, answer.get('closedAt'), answer.get('body')


def claim_lapsed(repo, issue, trusted, current, run=None):
    """The detail of a lapsed claim on `issue`, None when it is live, or a `Failure` from a read."""
    if 'OPEN' in (issue.get('closed_by') or []):
        return None
    claim = standing_claim(issue, trusted)
    detail = None
    if claim is not None and claim.get('pull'):
        ref = claim['pull']
        state, closed_at, _body = pull_state(ref, run)
        if state == 'OPEN':
            return None
        closed = comment_time(closed_at)
        if closed is not None and current - closed < datetime.timedelta(
                hours=CLAIM_QUIET_HOURS):
            return None
        if claim.get('lane'):
            detail = f"lane `{claim['lane']}` pull {ref} {state}"
        else:
            detail = f"pull {ref} {state}"
    elif claim is not None and claim.get('lane'):
        at = claim.get('at')
        if at is not None and current - at < datetime.timedelta(hours=CLAIM_QUIET_HOURS):
            return None
        detail = f"lane `{claim['lane']}` has no pull request"
    elif claim is not None:
        at = claim.get('at')
        if at is not None and current - at < datetime.timedelta(days=CLAIM_PERSON_DAYS):
            return None
        holder = claim.get('holder') or 'unknown'
        detail = f"@{holder} has no pull request"
    else:
        assigned = comment_time(issue.get('assignedAt'))
        if assigned is not None and current - assigned < datetime.timedelta(
                hours=CLAIM_QUIET_HOURS):
            return None
        holders = ', '.join('@' + assignee['login']
                            for assignee in issue.get('assignees') or [])
        detail = f"assigned to {holders}, no claim comment"
    import deps  # here, since deps imports this module
    found = deps.read_refusals(repo, issue['number'], run=run or gh, trusted=trusted)
    for line, merged_at in found:
        words = line.split()
        if len(words) >= 2 and words[1] == 'OPEN':
            return None
        merged = comment_time(merged_at)
        if merged is not None and current - merged < datetime.timedelta(
                hours=CLAIM_QUIET_HOURS):
            return None
    return detail


def release_comment(claim, state):
    """The body of the release comment for a settled lane claim."""
    holder = claim['holder']
    lane = claim['lane']
    if claim.get('pull'):
        text = (f'Released by the pass: lane `{lane}` pull {claim["pull"]} {state}. '
                'The label and assignee are as the claim found them.')
    else:
        text = (f'Released by the pass: lane `{lane}` has no pull request after '
                f'{CLAIM_QUIET_HOURS} hours. The label and assignee are as the claim found them.')
    return f'{text}\n\n<!-- issue-claim: release holder={holder} -->'


def _load_fleet_owner():
    """`script/fleet_owner.py` loaded by path, with no `__pycache__` left."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        '..', '..', '..', 'script', 'fleet_owner.py')
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader('fleet_owner', path)
        spec = importlib.util.spec_from_loader('fleet_owner', loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def settle_lapsed_claim(repo, issue, labels, trusted, current, dry=False, run=None):
    """Settle a lapsed lane claim on `issue` and return `{'claim', 'state', 'refusals'}`, or None.

    It returns None when the issue carries an ignored, closed or ledger label, has no standing
    claim, has a claim with no lane or holder, has an open claim pull request, has a `closedBy`
    refusal line, or has a refusal line whose second word is `OPEN`. It returns `{'pending': True}`
    when the claim pull or a merged refusal line is newer than `CLAIM_QUIET_HOURS`, or a claim with
    no pull request is younger than that, and `{'other_fleet': True}` when the claim pull names
    another fleet. Otherwise, unless `dry`, it writes the ready label when the claim had
    `ready=yes` and the issue lacks it, posts the release comment, and removes the holder unless
    the claim had `assigned=yes`. It never closes an issue. A `Failure` propagates."""
    run = run or gh
    found = names(issue)
    if (found & set(labels.get('ignore', ())) or found & set(labels['closed'])
            or labels['ledger'] in found):
        return None
    claim = standing_claim(issue, trusted)
    if claim is None:
        return None
    if not claim.get('lane') or not claim.get('holder'):
        return None
    if claim.get('pull'):
        state, closed_at, body = pull_state(claim['pull'], run)
        if state == 'OPEN':
            return None
        fleet = _load_fleet_owner()
        if fleet.fleet_of(body or '', fleet.local_fleet()) != fleet.local_fleet():
            return {'other_fleet': True}
        closed = comment_time(closed_at)
        if closed is not None and current - closed < datetime.timedelta(
                hours=CLAIM_QUIET_HOURS):
            return {'pending': True}
    else:
        at = claim.get('at')
        if at is not None and current - at < datetime.timedelta(hours=CLAIM_QUIET_HOURS):
            return {'pending': True}
        state = None
    import deps  # here, since deps imports this module
    refusals = deps.read_refusals(repo, issue['number'], run=run, trusted=trusted)
    for line, merged_at in refusals:
        words = line.split()
        if line == 'closedBy' or (len(words) >= 2 and words[1] == 'OPEN'):
            return None
        merged = comment_time(merged_at)
        if merged is not None and current - merged < datetime.timedelta(
                hours=CLAIM_QUIET_HOURS):
            return {'pending': True}
    if not dry:
        if claim['ready'] and labels['primary_ready'] not in found:
            run('issue', 'edit', str(issue['number']), '-R', repo, '--add-label',
                labels['primary_ready'])
        run('issue', 'comment', str(issue['number']), '-R', repo, '--body',
            release_comment(claim, state))
        if not claim['assigned']:
            run('issue', 'edit', str(issue['number']), '-R', repo, '--remove-assignee',
                claim['holder'])
    return {'claim': claim, 'state': state, 'refusals': refusals}


def is_held(issue, labels):
    """True when the issue carries any configured hold label or a `Waits for:` line."""
    return (bool(names(issue) & set(labels['holds']))
            or bool(wait_lines(issue.get('body') or '')))


def created_at(issue):
    value = issue.get('createdAt')
    try:
        return datetime.datetime.strptime(
            value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        raise Failure(f"issue #{issue.get('number')}: bad createdAt {value!r}")


def updated_at(issue):
    value = issue.get('updatedAt')
    try:
        return datetime.datetime.strptime(
            value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        raise Failure(f"issue #{issue.get('number')}: bad updatedAt {value!r}")


def for_owner(repo, items, labels, trusted, settings, current=None):
    """The untriaged issues of `items` that an owner can act on, in the order of `items`: without
    those not accepted, those held and incomplete, and those that wait on their author."""
    if current is None:
        current = now()
    kept = []
    for issue in untriaged(items, labels):
        if not issue_accepted(repo, issue, trusted):
            continue
        if is_held(issue, labels) and missing_fields(issue.get('body'), names(issue),
                                                     created=issue.get('createdAt')):
            continue
        if (missing_fields(issue.get('body'), names(issue), created=issue.get('createdAt'))
                and has_triage_comment(issue, trusted)
                and not is_fleet_agent(issue, trusted, settings, repo=repo, current=current)):
            continue
        kept.append(issue)
    return kept


def needs_fields(repo, items, labels, trusted, settings=None, current=None):
    """The accepted untriaged issues of `items` that lack a field, in the order of `items`, held
    issues included and issues waiting on their author included. Malformed issues raise Failure
    through `missing_fields` where the caller does not catch it."""
    kept = []
    for issue in untriaged(items, labels):
        if not issue_accepted(repo, issue, trusted):
            continue
        if missing_fields(issue.get('body'), names(issue),
                          created=issue.get('createdAt')):
            kept.append(issue)
    return kept


def oldest_untriaged(repo, items, labels, trusted, settings, current=None):
    kept = for_owner(repo, items, labels, trusted, settings, current=current)
    if not kept:
        return None
    return min(kept, key=lambda issue: (created_at(issue), issue['number']))


def _is_old_issue(issue, labels, current):
    ignored = set(labels.get('ignore', ()))
    found = names(issue)
    if found & ignored:
        return False
    state = classify(issue, labels)
    if state['ledger'] or state['closed']:
        return False
    cutoff = current - datetime.timedelta(days=REVISIT_DAYS)
    return (updated_at(issue) < cutoff
            or wait_look_again_due(issue.get('body') or '', current))


def _revisit_order(issue, current):
    due = wait_look_again_due(issue.get('body') or '', current)
    return (not due, created_at(issue), issue['number'])


def old_issues(repo, items, labels, trusted, current):
    """The accepted issues of `items` that nobody has looked at for REVISIT_DAYS or whose
    look-again date has come, those whose date has come first, then each by creation, held and
    claimed ones included."""
    kept = []
    for issue in items:
        if not issue_accepted(repo, issue, trusted):
            continue
        if _is_old_issue(issue, labels, current):
            kept.append(issue)
    return sorted(kept, key=lambda issue: _revisit_order(issue, current))


def old_issues_from_graph(items, labels, current, limit=REVISIT_LIMIT):
    """Up to `limit` old accepted issues of a waiting graph, those whose look-again date has come
    first, then each by creation."""
    kept = [issue for issue in items
            if issue.get('accepted') and _is_old_issue(issue, labels, current)]
    return sorted(kept, key=lambda issue: _revisit_order(issue, current))[:limit]


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def stale_line(repo, items, labels, age_hours, current, trusted, settings):
    oldest = oldest_untriaged(repo, items, labels, trusted, settings, current=current)
    if oldest is None:
        return None
    age = current - created_at(oldest)
    if age <= datetime.timedelta(hours=age_hours):
        return None
    return f"{repo}#{oldest['number']} {int(age.total_seconds() // 3600)}h"


def ensure_label(repo, name, color, description):
    palette.ensure(gh, repo, name, color, description)


def apply_ready_label(repo, number, labels, current=None):
    """Add the primary ready label and drop the other ready labels; return the primary."""
    primary = labels['primary_ready']
    ensure_label(repo, primary, palette.color('triaged'), labels['ready_description'])
    if current is None:
        current = json.loads(gh('issue', 'view', str(number), '-R', repo,
                                '--json', 'labels') or '{}')
    gh('issue', 'edit', str(number), '-R', repo, '--add-label', primary)
    for other in labels['ready']:
        if other != primary and other in names(current):
            gh('issue', 'edit', str(number), '-R', repo, '--remove-label', other)
    return primary


def read_native(repo, number, run=None):
    """What the native writes need of an issue, or a `Failure` when the read fails, the answer is
    not what the query asks for, or the login cannot set fields."""
    run = run or gh
    owner, _, name = repo.partition('/')
    out = run('api', 'graphql', '-f', f'owner={owner}', '-f', f'name={name}',
              '-F', f'number={number}', '-f', 'query=' + NATIVE_QUERY)
    try:
        answer = json.loads(out)
    except ValueError:
        raise Failure('the answer is not JSON')
    try:
        repository = answer['data']['repository']
        issue = repository['issue']
        if not issue['viewerCanSetFields']:
            raise Failure('viewerCanSetFields is false')
        fields = {}
        for field in ((repository['owner'].get('issueFields') or {}).get('nodes') or []):
            if field == {}:  # not single-select
                continue
            fields[field['name']] = (field['id'], {
                option['name'].lower(): option['id'] for option in field['options']})
        types = {}
        for kind in ((repository['owner'].get('issueTypes') or {}).get('nodes') or []):
            if kind['isEnabled']:
                types[kind['name']] = kind['id']
        values = issue['issueFieldValues']['nodes']
        if not isinstance(values, list) or None in values:
            raise Failure('the answer is malformed')
        # A value that is only partly there would read as an unset field.
        if any(value != {} and not (value.get('name') and value.get('field'))
               for value in values):
            raise Failure('the answer is malformed')
        value = native_priority(issue)
        kind = issue['issueType']
        return {
            'id': issue['id'],
            'value': None if value is None else value.lower(),
            'type': None if kind is None else kind['name'],
            'field': fields.get('Priority'),
            'types': types,
        }
    except (KeyError, TypeError, AttributeError, IndexError, ValueError):
        raise Failure('the answer is malformed')


def native_writes(issue, found, main_red=False):
    """`(level, option, type_name, type_id)`: what is to be written to an issue, given what
    `read_native` found. `issue` carries the `priority` just read. Sends nothing.

    `level` is None when the field needs no write, and `option`, the field's and the option's ID,
    is then None too, as it is when the organization lacks either. A set field is never written
    over, raised or lowered, even when it is an option outside `LEVELS`, save that `main_red`
    raises a missing or lower field to `urgent`. `type_name` is None when the issue has a type,
    and `type_id` is None when no enabled type has that name."""
    value = found['value']
    level = None
    option = None
    if main_red and (value is None or (value in LEVELS and value != 'urgent')):
        level = 'urgent'
    elif value is None:
        level = initial_priority(issue)
    if level is not None and found['field'] is not None:
        field, options = found['field']
        if level in options:
            option = (field, options[level])
    type_name = None
    if found['type'] is None:
        type_name = 'Bug' if ESCAPED_DEFECT_LABEL in names(issue) else 'Task'
    return level, option, type_name, found['types'].get(type_name)


def set_priority(issue_id, option, run=None):
    """Set the native `Priority` field; `option` is the field's ID and the option's."""
    run = run or gh
    field, option_id = option
    run('api', 'graphql', '-f', f'issue={issue_id}', '-f', f'field={field}',
        '-f', f'option={option_id}', '-f', 'query=' + SET_PRIORITY_MUTATION)


def set_main_red_priority(repo, issue, dry_run=False):
    """Raise the native `Priority` field of one accepted open issue whose trusted `main-red` label
    is in force to `urgent`, when it is unset or below. A dry run prints the line and writes
    nothing. It never lowers a level and posts no comment."""
    number = issue['number']
    if dry_run:
        old = priority_for(issue)
        if old is None or old != 'urgent':
            print(f'#{number} Priority {old or "unset"} to urgent')
        return
    try:
        found = read_native(repo, number)
    except Failure as err:
        first = next(iter(str(err).strip().splitlines()), '')
        print(f'#{number} native field not written: {first}')
        return
    value = found['value']
    option = found['field']
    if (value is None or (value in LEVELS and value != 'urgent')) \
            and option is not None and 'urgent' in option[1]:
        try:
            set_priority(found['id'], (option[0], option[1]['urgent']))
        except Failure as err:
            first = next(iter(str(err).strip().splitlines()), '')
            print(f'#{number} native field not written: {first}')
            return
        print(f'#{number} Priority {value or "unset"} to urgent')


def set_filed_priority(repo, number, word, reason, run=None):
    """Set the native `Priority` field of a filed issue to `word`, and post the record comment."""
    run = run or gh
    found = read_native(repo, number, run=run)
    if found['field'] is None or word not in found['field'][1]:
        raise Failure(f'#{number} the organization has no Priority option {word}')
    field, options = found['field']
    set_priority(found['id'], (field, options[word]), run=run)
    try:
        run('issue', 'comment', str(number), '-R', repo, '--body',
            PRIORITY_SET_COMMENT.format(level=word, reason=reason))
    except Failure as err:
        raise Failure(
            f"#{number} Priority is now {word}, and the comment was refused ({err}); post "
            f"'Priority set to {word}: {reason}' on the issue to restore the record")


def set_type(issue_id, type_id):
    """Set the issue type."""
    gh('api', 'graphql', '-f', f'issue={issue_id}', '-f', f'type={type_id}',
       '-f', 'query=' + SET_TYPE_MUTATION)


def write_native(repo, issue, main_red=False):
    """Write the native `Priority` field and the issue type of an issue being triaged.

    A failure is printed, not raised."""
    number = issue['number']

    def not_written(step, reason):
        first = next(iter(str(reason).strip().splitlines()), '')
        print(f'#{number} native {step} not written: {first}')

    try:
        found = read_native(repo, number)
    except Failure as err:
        not_written('field', err)
        return
    value = found['value']
    fresh = dict(issue, priority=value if value in LEVELS else None)
    _, option, _, type_id = native_writes(fresh, found, main_red=main_red)
    if option is not None:
        try:
            set_priority(found['id'], option)
        except Failure as err:
            not_written('field', err)
    if type_id is not None:
        try:
            set_type(found['id'], type_id)
        except Failure as err:
            not_written('type', err)


def inbox(repo, settings, dry_run=False, comment=True, trusted=None, result=None):
    labels = settings['labels']
    budget = settings['triage']['budget']
    if trusted is None:
        trusted = trust.load_trust(settings, run=gh)
    items = issues(repo)
    pending = sorted(untriaged(items, labels),
                     key=lambda i: (i.get('createdAt') or '', i['number']))
    main_red = set()
    for issue in sorted(items, key=lambda i: i['number']):
        if MAIN_RED_LABEL not in names(issue):
            continue
        if not issue_accepted(repo, issue, trusted):
            continue
        if main_red_in_force(repo, issue, trusted):
            main_red.add(issue['number'])
            set_main_red_priority(repo, issue, dry_run=dry_run)
    acted = 0
    triaged = 0
    missing = 0
    unread = []
    stopped = False
    for issue in pending:
        if acted >= budget:
            stopped = True
            break
        number = issue['number']
        if not issue_accepted(repo, issue, trusted, unread=unread):
            print(f'#{number} untrusted intake')
            continue
        absent = missing_fields(issue.get('body'), names(issue),
                                created=issue.get('createdAt'))
        if not absent:
            if dry_run:
                primary = labels['primary_ready']
            else:
                write_native(repo, issue, main_red=number in main_red)
                primary = apply_ready_label(repo, number, labels, current=issue)
            print(f'#{number} triaged: {primary}')
            if (issue.get('priority') is None and initial_priority(issue) is None
                    and number not in main_red):
                print(f'#{number} no priority')
            triaged += 1
            acted += 1
            continue
        if has_triage_comment(issue, trusted):
            continue
        text = ', '.join(absent)
        if not dry_run and comment:
            gh('issue', 'comment', str(number), '-R', repo, '--body',
               f'{TRIAGE_MISSING_PREFIX} {text}.')
        print(f'#{number} missing: {text}')
        missing += 1
        if comment:
            acted += 1
    print(f'inbox: triaged {triaged}, missing {missing}, '
          f'untriaged remaining {len(pending) - triaged}')
    if isinstance(result, dict):
        result['triaged'] = triaged
        result['missing'] = missing
        result['stopped'] = stopped and len(pending) > triaged
        result['issues'] = list(pending)
        result['unread'] = list(unread)
    return 0


def migrate(repo, settings, expected=None):
    """Fill in the unset native `Priority` field and type of the triaged issues.

    `expected` is None in a dry run, else the number of issues that must be left to write."""
    labels = settings['labels']
    trusted = trust.load_trust(settings, run=gh)
    ignored = set(labels.get('ignore', ()))
    chosen = sorted((i for i in issues(repo) if not (names(i) & ignored)
                     and classify(i, labels)['triaged'] and not classify(i, labels)['closed']
                     and not classify(i, labels)['ledger']), key=lambda i: i['number'])

    def unset(issue):
        """What a fresh read leaves to write, and whether no priority is set or in force."""
        found = read_native(repo, issue['number'])
        value = found['value']
        fresh = dict(issue, priority=value if value in LEVELS else None)
        level, option, type_name, type_id = native_writes(fresh, found)
        if value is not None:  # a set field is never written over
            level, option = None, None
        if level is not None and option is None:
            raise Failure(f'the organization has no Priority option {level}')
        if type_name is not None and type_id is None:
            raise Failure(f'the organization has no enabled type {type_name}')
        unprioritized = value is None and level is None
        return found['id'], level, option, type_name, type_id, unprioritized

    def line(number, level, type_name, unprioritized):
        parts = [f'Priority {level}'] if level else ['no priority'] if unprioritized else []
        if type_name:
            parts.append(f'type {type_name}')
        return f"#{number} {', '.join(parts) or 'set already'}"

    def stopped(number, err):
        print(f'triage.py: #{number}: {err}', file=sys.stderr)
        return 1

    counts = dict.fromkeys(('write', 'set', 'untrusted', 'none', *LEVELS, 'Bug', 'Task'), 0)

    def count(level, type_name, unprioritized):
        if level or type_name:
            counts['write'] += 1
        elif not unprioritized:
            counts['set'] += 1
        counts['none'] += unprioritized
        for key in (level, type_name):
            if key:
                counts[key] += 1

    lines, refused, plan = [], [], []
    for issue in chosen:
        number = issue['number']
        if not issue_accepted(repo, issue, trusted):
            refused.append(f'#{number} untrusted intake')
            lines.append(refused[-1])
            counts['untrusted'] += 1
            continue
        try:
            _, level, _, type_name, _, unprioritized = unset(issue)
        except Failure as err:
            return stopped(number, err)
        if level or type_name or unprioritized:
            lines.append(line(number, level, type_name, unprioritized))
        if level or type_name:
            plan.append(issue)
            if expected is not None:
                continue  # counted by the second read
        count(level, type_name, unprioritized)

    if expected is None:
        for text in lines:
            print(text)
    else:
        if len(plan) != expected:
            print(f'triage.py: {len(plan)} issues to write, not {expected}: run --dry-run again',
                  file=sys.stderr)
            return 1
        for text in refused:
            print(text, flush=True)
        for issue in plan:
            number = issue['number']
            written = None
            try:
                ident, level, option, type_name, type_id, unprioritized = unset(issue)
                if option is not None:
                    set_priority(ident, option)
                    written = level
                    time.sleep(1)
                if type_id is not None:
                    set_type(ident, type_id)
                    time.sleep(1)
            except Failure as err:
                if written:
                    print(f'#{number} Priority {written}', flush=True)
                return stopped(number, err)
            print(line(number, level, type_name, unprioritized), flush=True)
            count(level, type_name, unprioritized)

    head, done = (('migrate --dry-run', 'to write') if expected is None
                  else ('migrate', 'written'))
    print(f"{head}: {len(chosen)} triaged, {counts['write']} {done}, {counts['set']} set already, "
          f"{counts['untrusted']} untrusted, {counts['none']} with no priority; Priority: "
          + ', '.join(f'{level} {counts[level]}' for level in reversed(LEVELS))
          + f"; type: Bug {counts['Bug']}, Task {counts['Task']}")
    return 0


def set_priority_level(repo, number, word, reason, settings):
    """Set the native `Priority` field of one issue to `word`, higher or lower, and comment."""
    items = issues(repo)
    issue = next((i for i in items if i['number'] == number), None)
    if issue is None:
        raise Failure(f'#{number} is not an open issue')
    trusted = trust.load_trust(settings, run=gh)
    if not issue_accepted(repo, issue, trusted):
        raise Failure(f'#{number} untrusted intake')
    found = read_native(repo, number)
    value = found['value']
    if value is not None and value not in LEVELS:
        raise Failure(f'#{number} Priority is set to an option that is not a level')
    red = main_red_in_force(repo, issue, trusted)
    if red and word != 'urgent':
        raise Failure(f'#{number} Priority cannot be set to {word} while '
                      f'{MAIN_RED_LABEL} stands')
    escaped = ESCAPED_DEFECT_LABEL in names(issue)
    severity = severity_word(issue.get('body') or '') if escaped else None
    needed, refs = waiting_behind(repo, number, settings, items, trusted)
    if needed is not None:
        floor = needed
        if needed == 'urgent' and not (escaped and severity == 'high'):
            floor = 'high'
        current = priority_for(dict(issue, priority=value))
        if (LEVELS.index(word) < LEVELS.index(floor)
                and (current is None or LEVELS.index(word) < LEVELS.index(current))):
            raise Failure(f'#{number} Priority {word} is below {floor} needed by '
                          f"{', '.join(refs)}, which wait behind it")
    if value == word:
        print(f'#{number} Priority is {word}')
        return 0
    if hand_set(issue, value, trusted) and not red:
        raise Failure(f'#{number} Priority {value} was set by hand, so it is left; comment on '
                      'the issue instead')
    if word == 'urgent' and escaped and severity != 'high' and not red:
        raise Failure(f'#{number} urgent is only for an escaped defect with Severity high')
    if found['field'] is None or word not in found['field'][1]:
        raise Failure(f'#{number} the organization has no Priority option {word}')
    field, options = found['field']
    set_priority(found['id'], (field, options[word]))
    try:
        gh('issue', 'comment', str(number), '-R', repo, '--body',
           PRIORITY_SET_COMMENT.format(level=word, reason=reason))
    except Failure as err:
        raise Failure(
            f"#{number} Priority is now {word}, and the comment was refused ({err}); post "
            f"'Priority set to {word}: {reason}' on the issue to restore the record")
    print(f"#{number} Priority {value or 'unset'} to {word}")
    return 0


def missing(repo, settings):
    """Print the incomplete trusted issues for the owner to fill, oldest first, and change nothing."""
    labels = settings['labels']
    budget = settings['triage']['budget']
    trusted = trust.load_trust(settings, run=gh)
    current = now()
    pending = sorted(untriaged(issues(repo), labels),
                     key=lambda i: (i.get('createdAt') or '', i['number']))
    shown = 0
    for issue in pending:
        if not issue_accepted(repo, issue, trusted):
            print(f"#{issue['number']} untrusted intake")
            continue
        if not issue_author_trusted(issue, trusted):
            continue
        if shown >= budget:
            break
        if is_held(issue, labels):
            continue
        absent = missing_fields(issue.get('body'), names(issue),
                                created=issue.get('createdAt'))
        if not absent:
            continue
        if (has_triage_comment(issue, trusted)
                and not is_fleet_agent(issue, trusted, settings, repo=repo, current=current)):
            continue
        print(f"#{issue['number']} missing: {', '.join(absent)}")
        shown += 1
    return 0


def escaped(repo, settings):
    """Print open escaped-defect issues created since the change that lack a required field."""
    trusted = trust.load_trust(settings, run=gh)
    since = comment_time(ESCAPED_CHECK_SINCE)
    for issue in issues(repo):
        if ESCAPED_DEFECT_LABEL not in names(issue):
            continue
        if created_at(issue) < since:
            continue
        if not issue_accepted(repo, issue, trusted):
            print(f"#{issue['number']} untrusted intake")
            continue
        absent = escaped_missing(issue.get('body'))
        if not absent:
            continue
        if not issue_author_trusted(issue, trusted):
            print(f"#{issue['number']} outside author, comment, do not edit: {', '.join(absent)}")
            continue
        print(f"#{issue['number']} missing: {', '.join(absent)}")
    return 0


def claimed(repo, settings):
    """Print the assigned issues whose standing claim has lapsed, in order, and change nothing."""
    labels = settings['labels']
    trusted = trust.load_trust(settings, run=gh)
    current = now()
    items = issues(repo)
    ignored = set(labels.get('ignore', ()))
    holds = set(labels['holds'])
    closed_labels = set(labels['closed'])
    for issue in items:
        found = names(issue)
        if (found & ignored or found & holds or wait_lines(issue.get('body') or '')
                or labels['ledger'] in found or found & closed_labels
                or not issue.get('assignees')):
            continue
        if not issue_accepted(repo, issue, trusted):
            print(f"#{issue['number']} untrusted intake")
            continue
        try:
            detail = claim_lapsed(repo, issue, trusted, current)
        except Failure:
            print(f"triage: #{issue['number']}: claim pull not read", file=sys.stderr)
            continue
        if detail is not None:
            print(f"#{issue['number']} {issue['title']} claim lapsed: {detail}")
    return 0


def acceptance_after_merge(body):
    """True when the Acceptance field asks for a measurement after the issue's merge."""
    if re.search(r'^Waits for: ', body or '', re.MULTILINE):
        return False
    acceptance = field_text(body or '', ('acceptance',)) or ''
    return bool(AFTER_MERGE.search(acceptance) and MEASUREMENT.search(acceptance))


def pieces_reasons(issue):
    """The one-piece reasons an issue breaks, in order: acceptance after the merge, then
    scope."""
    reasons = []
    body = issue.get('body') or ''
    if acceptance_after_merge(body):
        reasons.append('acceptance asks for a measurement after its merge')
    scope = field_text(body, ('scope', 'what')) or ''
    if PLANNED.search(scope) and not issue.get('sub_issue_count', 0):
        reasons.append(
            'scope says the work needs several pull requests and the issue has no sub-issues')
    return reasons


def pieces(repo, settings):
    """Print the accepted open issues that break the one-piece rule, oldest first, and
    change nothing."""
    labels = settings['labels']
    trusted = trust.load_trust(settings, run=gh)
    ignored = set(labels.get('ignore', ()))
    closed = set(labels.get('closed', ()))
    for issue in issues(repo):
        title = issue.get('title') or ''
        if title == CLEANUP_TITLE or title.startswith('Checklist:'):
            continue
        found = names(issue)
        if found & ignored or found & closed or labels['ledger'] in found:
            continue
        if not issue_accepted(repo, issue, trusted):
            print(f"#{issue['number']} untrusted intake")
            continue
        reasons = pieces_reasons(issue)
        if reasons:
            print(f"#{issue['number']} {issue['title']}: {'; '.join(reasons)}")
    return 0


def stale(repos, settings):
    labels = settings['labels']
    age_hours = settings['triage']['age_hours']
    current = now()
    trusted = trust.load_trust(settings, run=gh)
    for repo in repos:
        line = stale_line(repo, issues(repo), labels, age_hours, current, trusted, settings)
        if line is not None:
            print(line)
    return 0


def text_priority(repos, settings):
    """Print the accepted open issues whose body still states a Priority level."""
    trusted = trust.load_trust(settings, run=gh)
    for repo in repos:
        for issue in issues(repo):
            ref = f"{repo}#{issue['number']}"
            if not issue_accepted(repo, issue, trusted):
                print(f'{ref} untrusted intake')
                continue
            if priority_word(field_text(issue.get('body') or '', ('priority',)),
                             LEVELS) is not None:
                print(ref)
    return 0


def revisit(repo, settings):
    """Print up to REVISIT_LIMIT old issues to look at again, those whose look-again date has come
    first, then each by creation, and change nothing."""
    labels = settings['labels']
    trusted = trust.load_trust(settings, run=gh)
    current = now()
    for issue in old_issues(repo, issues(repo), labels, trusted, current)[:REVISIT_LIMIT]:
        print(f"#{issue['number']} {issue['title']}")
    return 0


def blockers(repo, settings):
    """List the accepted open issues with work behind them that cannot start, and why."""
    labels = settings['labels']
    trusted = trust.load_trust(settings, run=gh)
    import deps  # here, since deps imports this module
    waiting = deps.waiting_graph(settings, trusted=trusted, run=gh)
    print_circles(repo, waiting)
    order = waiting['order']
    skip_labels = set(labels['closed']) | set(labels.get('ignore', ())) | {labels['ledger']}
    listed = []
    for key, issue in waiting['issues'].items():
        if not issue.get('accepted') or issue['repository'].lower() != repo.lower():
            continue
        if names(issue) & skip_labels:
            continue
        entry = order.get(key)
        if not entry or not entry.get('behind'):
            continue
        reason = None
        if not classify(issue, labels)['triaged']:
            reason = 'not triaged'
        elif issue.get('assignees'):
            reason = 'claim'
        else:
            holds = sorted(names(issue) & set(labels['holds']))
            if holds:
                reason = f"hold: {', '.join(holds)}"
            else:
                body = issue.get('body') or ''
                held, day, bad = not_before(body, now())
                waits = wait_lines(body)
                if held:
                    reason = ('Not before line has no valid date' if bad is not None
                              else f'Not before {day.isoformat()}')
                elif waits:
                    reason = f'Waits for {waits[0][0]}'
                else:
                    try:
                        found = deps.refusals(repo, issue['number'], run=gh, trusted=trusted)
                    except Failure:
                        reason = 'deps.py refusals unread'
                    else:
                        if found:
                            reason = 'deps.py refusals'
        if reason is None:
            continue
        listed.append((entry['behind'], entry.get('level'), issue['number'],
                       f"#{issue['number']} {issue['title']} "
                       f"[{priority_text(issue, waiting, repo)}] {entry['behind']} behind: {reason}"))
    listed.sort(key=lambda item: (-item[0], -LEVELS.index(item[1]) if item[1] else 1, item[2]))
    for item in listed:
        print(item[3])
    return 0


def wait_lines(body):
    """A list of `(what, who)` for each `Waits for:` line of `body` outside fenced code."""
    found = []
    for line in stripped_unfenced(body):
        match = WAIT_LINE.match(line)
        if match:
            found.append((match.group(1).strip(), match.group(2).strip()))
    return found


def wait_look_again_due(body, current):
    """Whether a `Waits for:` line's first valid date after `looks again` is on or before
    `current`'s UTC date."""
    for line in stripped_unfenced(body):
        match = WAIT_LINE.match(line)
        if not match:
            continue
        for found in re.finditer(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', match.group(3)):
            try:
                when = datetime.datetime.strptime(found.group(0), '%Y-%m-%d').date()
            except ValueError:
                continue
            if when <= current.date():
                return True
            break
    return False


def _comment_wait(repo, number, run, trusted):
    """Whether a trusted comment carries an `Ask:`, `Needs:` or `Waits for:` wait."""
    out = run('api', '--paginate', '--slurp',
              f'repos/{repo}/issues/{number}/comments?per_page=100')
    try:
        pages = json.loads(out or '[]')
    except (ValueError, TypeError):
        raise Failure('the comments answer is not JSON')
    if not isinstance(pages, list):
        raise Failure('the comments answer is not a list')
    wait_trusted = trust.wait_trust(trusted)
    for page in pages:
        if not isinstance(page, list):
            raise Failure('the comments answer is malformed')
        for comment in page:
            if not isinstance(comment, dict):
                raise Failure('the comments answer is malformed')
            user = comment.get('user')
            login = user.get('login') if isinstance(user, dict) else None
            body = comment.get('body')
            if not isinstance(login, str) or not isinstance(body, str):
                raise Failure('the comments answer is malformed')
            if not trust.author_trusted(login, wait_trusted):
                continue
            lines = list(sonnet_fallback.lines(body))
            first = next((line for line in lines if line), '')
            if first.startswith('Ask:') or first.startswith('Needs:'):
                return True
            if any(WAIT_LINE.match(line) for line in lines):
                return True
    return False


def _remove_wait_lines(body, targets):
    """`body` with each line outside fenced code matching one of `targets` removed, and the count."""
    lines = body.split('\n')
    outside = dict(_fence_outside(body))
    kept = []
    removed = 0
    for index, raw in enumerate(lines):
        if index in outside:
            stripped = re.sub(r'^[\s>*-]*', '', outside[index])
            match = WAIT_LINE.match(stripped)
            if match and (match.group(1).strip(), match.group(2).strip()) in targets:
                removed += 1
                continue
        kept.append(raw)
    return '\n'.join(kept), removed


def release_over(settings, dry_run=False, trusted=None, run=None, current=None):
    """Release hold labels whose wait is over, remove release wait lines whose tag exists, and
    print each release or removal."""
    import deps  # here, since deps imports this module
    run = run or gh
    if current is None:
        current = now()
    if trusted is None:
        trusted = trust.load_trust(settings, run=run)
    labels = settings['labels']
    waiting = deps.waiting_graph(settings, trusted=trusted, run=run)
    issues = waiting['issues']
    accepted = sorted((issue for issue in issues.values() if issue.get('accepted')),
                      key=lambda issue: str(issue.get('ref') or '').lower())
    ignored = (set(labels['closed']) | set(labels.get('ignore', ()))
               | {labels['ledger']})
    groups = {}
    for issue in accepted:
        groups.setdefault(issue['repository'].lower(), []).append(issue)
    ready_repositories = {repository: bool(ready(items, labels, current=current))
                          for repository, items in groups.items()}
    tags = {}
    for issue in accepted:
        for what, _who in wait_lines(issue.get('body') or ''):
            match = RELEASE_WAIT.fullmatch(what.replace('`', ''))
            if not match or match.group(1) in tags:
                continue
            target = match.group(1)
            try:
                out = run('api', '--paginate', f'repos/{target}/tags?per_page=100',
                          '--jq', '.[].name')
            except Failure:
                tags[target] = set()
            else:
                tags[target] = {line.strip() for line in out.splitlines() if line.strip()}
    count = 0
    for issue in accepted:
        found = names(issue)
        repository = issue['repository']
        number = issue['number']
        ref = issue.get('ref') or f'{repository}#{number}'
        body = issue.get('body') or ''
        waits = wait_lines(body)
        unmatched = sum(1 for line in stripped_unfenced(body)
                        if WAITS_FOR_LINE.match(line)) != len(waits)
        if unmatched:
            continue
        to_release = []
        if ('batching' in found and not (found & ignored)
                and not ready_repositories[repository.lower()]):
            to_release.append('batching')
        date_holds = False
        comment_holds = False
        if 'needs-owner' in found:
            _held, day, bad = not_before(body, current)
            date_holds = bad is not None or (day is not None and day > current.date())
            if not date_holds:
                if waits:
                    targets = []
                    for what, _who in waits:
                        match = RELEASE_WAIT.fullmatch(what.replace('`', ''))
                        if not match:
                            targets = None
                            break
                        targets.append((match.group(1), match.group(2)))
                    if targets and all(tag in tags.get(target, set())
                                       for target, tag in targets):
                        to_release.append('needs-owner')
                elif day is not None and day <= current.date():
                    to_release.append('needs-owner')
            if 'needs-owner' in to_release:
                try:
                    comment_holds = _comment_wait(repository, number, run, trusted)
                except Failure:
                    comment_holds = True
                if comment_holds:
                    to_release.remove('needs-owner')
        release_waits = []
        for what, who in waits:
            match = RELEASE_WAIT.fullmatch(what.replace('`', ''))
            if not match:
                continue
            target, tag = match.group(1), match.group(2)
            if tag not in tags.get(target, set()):
                continue
            if 'needs-owner' in found:
                if not ('needs-owner' in to_release or date_holds):
                    continue
            release_waits.append((what, who))
        new_body = None
        removed = 0
        if release_waits:
            answer = run('api', f'repos/{repository}/issues/{number}')
            try:
                fresh = json.loads(answer)
            except (ValueError, TypeError):
                raise Failure(f'{ref}: the issue answer is not JSON')
            if not isinstance(fresh, dict):
                raise Failure(f'{ref}: the issue answer is malformed')
            fresh_body = fresh.get('body')
            if fresh_body is None:
                fresh_body = ''
            user = fresh.get('user')
            if not isinstance(fresh_body, str) or not isinstance(user, dict):
                raise Failure(f'{ref}: the issue answer is malformed')
            if not trust.author_trusted(
                    author_login({'login': user.get('login'),
                                  'is_bot': user.get('type') == 'Bot'}), trusted):
                print(f'{ref}: body not edited: author is not trusted')
                continue
            new_body, removed = _remove_wait_lines(fresh_body, release_waits)
        for label in sorted(to_release):
            if dry_run:
                print(f'would release {ref} {label}')
            else:
                run('issue', 'edit', str(number), '-R', repository, '--remove-label', label)
                print(f'{ref}: release {label}')
            count += 1
        if removed:
            if dry_run:
                for _ in range(removed):
                    print(f'would remove {ref} wait line')
            else:
                run('issue', 'edit', str(number), '-R', repository, '--body', new_body)
                for _ in range(removed):
                    print(f'{ref}: removed wait line')
            count += removed
    print(f'release-over: {count} holds')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    usage = __doc__.split('\n\n')[1]
    if argv[:1] == ['release-over']:
        if argv not in (['release-over'], ['release-over', '--dry-run']):
            print(usage, file=sys.stderr)
            return 2
        try:
            return release_over(config.load(), dry_run='--dry-run' in argv)
        except Failure as err:
            print(f'triage.py: {err}', file=sys.stderr)
            return 1
    if argv[:1] in (['stale'], ['text-priority']):
        command = argv[0]
        repos = argv[1:]
        if not repos or any(repo.startswith('-') for repo in repos):
            print(usage, file=sys.stderr)
            return 2
        try:
            settings = config.load()
            if command == 'stale':
                return stale(repos, settings)
            return text_priority(repos, settings)
        except Failure as err:
            print(f'triage.py: {err}', file=sys.stderr)
            return 1
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('command',
                        choices=('list', 'ready', 'blockers', 'revisit', 'label', 'security',
                                 'hold', 'release', 'inbox', 'missing', 'claimed', 'pieces',
                                 'escaped', 'migrate', 'set-priority'))
    parser.add_argument('repo')
    parser.add_argument('number', nargs='?', type=int)
    parser.add_argument('--label')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--write')
    parser.add_argument('--priority')
    parser.add_argument('--reason')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(usage, file=sys.stderr)
        return 2
    if args.command in ('inbox', 'missing', 'blockers', 'claimed', 'pieces', 'revisit',
                        'escaped') and (
            args.number is not None or args.label is not None):
        print(usage, file=sys.stderr)
        return 2
    if args.dry_run and args.command not in ('inbox', 'migrate'):
        print(usage, file=sys.stderr)
        return 2
    if args.write is not None and (args.command != 'migrate'
                                   or not re.fullmatch(r'[0-9]+', args.write)
                                   or int(args.write) < 1):
        print(usage, file=sys.stderr)
        return 2
    if args.command == 'migrate' and (args.number is not None or args.label is not None
                                      or args.dry_run == (args.write is not None)):
        print(usage, file=sys.stderr)
        return 2
    if args.command == 'security' and (args.number is None or args.label is not None):
        print(usage, file=sys.stderr)
        return 2
    if args.command == 'set-priority':
        if (args.number is None or args.priority not in LEVELS
                or args.reason is None or not args.reason.strip()
                or args.label is not None):
            print(usage, file=sys.stderr)
            return 2
    elif args.priority is not None or args.reason is not None:
        print(usage, file=sys.stderr)
        return 2
    try:
        settings = config.load()
        labels = settings['labels']
        if args.command == 'inbox':
            return inbox(args.repo, settings, dry_run=args.dry_run)
        if args.command == 'missing':
            return missing(args.repo, settings)
        if args.command == 'claimed':
            return claimed(args.repo, settings)
        if args.command == 'pieces':
            return pieces(args.repo, settings)
        if args.command == 'revisit':
            return revisit(args.repo, settings)
        if args.command == 'migrate':
            return migrate(args.repo, settings,
                           expected=None if args.dry_run else int(args.write))
        if args.command == 'set-priority':
            return set_priority_level(args.repo, args.number, args.priority, args.reason,
                                      settings)
        if args.command == 'escaped':
            return escaped(args.repo, settings)
        if args.command == 'list':
            trusted = trust.load_trust(settings, run=gh)
            for issue in untriaged(issues(args.repo), labels):
                if not issue_accepted(args.repo, issue, trusted):
                    print(f"#{issue['number']} untrusted intake")
                    continue
                state = classify(issue, labels)
                holds = f" [{', '.join(state['holds'])}]" if state['holds'] else ''
                print(f"#{issue['number']} {issue['title']}{holds}")
            return 0
        if args.command == 'ready':
            import deps  # here, since deps imports this module
            trusted = trust.load_trust(settings, run=gh)
            accepted, refused = [], []
            warnings = []
            waiting = None
            try:
                waiting = deps.waiting_graph(settings, trusted=trusted, run=gh)
            except Failure:
                pass
            if waiting is not None and in_trusted_org(args.repo, settings):
                pool = sorted(
                    (issue for issue in waiting['issues'].values()
                     if issue['repository'].lower() == args.repo.lower()),
                    key=lambda issue: (issue.get('createdAt'), issue['number']))

                def accepted_issue(issue):
                    return issue.get('accepted')
            else:
                verdicts = {}

                def accepted_issue(issue):
                    number = issue['number']
                    if number not in verdicts:
                        verdicts[number] = issue_accepted(args.repo, issue, trusted)
                    return verdicts[number]

                pool = issues(args.repo)
            gate = backlog_gate()
            for issue in ready(pool, labels, accepted=accepted_issue, warnings=warnings):
                if not order_of_work.startable(order_of_work.issue_item(issue, args.repo),
                                               backlog_gate=gate):
                    continue
                kept = accepted if accepted_issue(issue) else refused
                kept.append(issue)
            for number, line in warnings:
                print(f'triage: #{number}: Not before line has no valid date: {line}',
                      file=sys.stderr)
            if waiting is None:
                print('triage: waiting graph not read', file=sys.stderr)
            if waiting is not None:
                print_circles(args.repo, waiting)
            ordered = sorted(accepted,
                             key=lambda issue: by_priority(issue, waiting, args.repo))
            numbers = [issue['number'] for issue in ordered
                       if issue['title'] != CLEANUP_TITLE]
            refusals = {}
            for start in range(0, len(numbers), deps.REFUSALS_TOGETHER):
                chunk = numbers[start:start + deps.REFUSALS_TOGETHER]
                try:
                    refusals.update(deps.read_refusals_of(args.repo, chunk, run=gh,
                                                          trusted=trusted))
                except Failure:
                    pass
            for issue in ordered:
                level = priority_text(issue, waiting, args.repo)
                mark = ''
                if issue['title'] != CLEANUP_TITLE:
                    try:
                        if issue['number'] in refusals:
                            found = refusals[issue['number']]
                        else:
                            found = deps.read_refusals(args.repo, issue['number'], run=gh,
                                                       trusted=trusted)
                        parts = deps.merged_parts(found, settings['trust']['organizations'])
                        if parts:
                            mark = f" merged part: {' '.join(parts)}"
                    except Failure:
                        print(f"triage: #{issue['number']}: test 4 not read", file=sys.stderr)
                print(f"#{issue['number']} {issue['title']} [{level}]{mark}")
            for issue in sorted(refused, key=lambda item: item['number']):
                print(f"#{issue['number']} untrusted intake")
            return 0
        if args.command == 'blockers':
            return blockers(args.repo, settings)
        if args.number is None:
            print(f'{args.command} needs an issue number', file=sys.stderr)
            return 2
        if args.command == 'label':
            primary = apply_ready_label(args.repo, args.number, labels)
            print(f'#{args.number}: {primary}')
            return 0
        if args.command == 'security':
            ensure_label(args.repo, 'security', palette.color('security'),
                         'Security work: its class picks its reviewers (script/senior_model).')
            gh('issue', 'edit', str(args.number), '-R', args.repo, '--add-label', 'security')
            print(f'#{args.number}: security')
            return 0
        if not args.label:
            print(f'{args.command} needs --label', file=sys.stderr)
            return 2
        if args.command == 'hold':
            if args.label == RETIRED_HOLD:
                raise Failure(RETIRED_ANSWER)
            if args.label == OWNER_HOLD:
                raise Failure(_OWNER_HOLD_ANSWER)
            color = palette.find(args.label)
            if color is not None:
                ensure_label(args.repo, args.label, color,
                             HOLD_DESCRIPTIONS.get(args.label,
                                                   'Held: not claimable until the hold is cleared.'))
        action = '--add-label' if args.command == 'hold' else '--remove-label'
        gh('issue', 'edit', str(args.number), '-R', args.repo, action, args.label)
        print(f'#{args.number}: {args.command} {args.label}')
        return 0
    except Failure as err:
        print(f'triage.py: {err}', file=sys.stderr)
        return 1


def selftest():
    import deps
    real_gh = gh
    real_acceptance = trust.acceptance
    settings = config.load(env={})
    labels = settings['labels']
    items = [
        {'number': 1, 'title': 'fresh', 'labels': [], 'assignees': []},
        {'number': 2, 'title': 'triaged', 'labels': [{'name': 'triaged'}], 'assignees': []},
        {'number': 3, 'title': 'held', 'labels': [{'name': 'triaged'},
                                                  {'name': 'needs-bench'}], 'assignees': []},
        {'number': 4, 'title': 'claimed', 'labels': [{'name': 'agent-ready'}],
         'assignees': [{'login': 'calef'}]},
        {'number': 5, 'title': 'closed', 'labels': [{'name': 'wontfix'}], 'assignees': []},
        {'number': 6, 'title': 'claimed-untriaged', 'labels': [],
         'assignees': [{'login': 'calef'}]},
        {'number': 7, 'title': 'ledger-issue', 'labels': [{'name': 'repo-ledger'}],
         'assignees': []},
        {'number': 8, 'title': 'lease-issue', 'labels': [{'name': 'repo-owners'}],
         'assignees': []},
        {'number': 9, 'title': 'outbox-pending-issue',
         'labels': [{'name': 'outbound-pending'}], 'assignees': []},
        {'number': 10, 'title': 'outbox-sent-issue',
         'labels': [{'name': 'outbound-sent'}], 'assignees': []},
        {'number': 11, 'title': 'ignored-ready',
         'labels': [{'name': 'triaged'}, {'name': 'outbound-sent'}], 'assignees': []},
    ]
    cases = [
        ('fresh is untriaged', [i['number'] for i in untriaged(items, labels)], [1]),
        ('triaged is ready', [i['number'] for i in ready(items, labels)], [2]),
        ('held is not ready', 3 in [i['number'] for i in ready(items, labels)], False),
        ('claimed is not ready', 4 in [i['number'] for i in ready(items, labels)], False),
        ('wontfix is not untriaged', 5 in [i['number'] for i in untriaged(items, labels)],
         False),
        ('claimed untriaged is not untriaged',
         6 in [i['number'] for i in untriaged(items, labels)], False),
        ('ledger issue is not untriaged',
         7 in [i['number'] for i in untriaged(items, labels)], False),
        ('lease issue is not untriaged',
         8 in [i['number'] for i in untriaged(items, labels)], False),
        ('outbox pending issue is not untriaged',
         9 in [i['number'] for i in untriaged(items, labels)], False),
        ('outbox sent issue is not untriaged',
         10 in [i['number'] for i in untriaged(items, labels)], False),
        ('ignored issue is not ready',
         11 in [i['number'] for i in ready(items, labels)], False),
        ('classify holds', classify(items[2], labels)['holds'], ['needs-bench']),
        ('classify transition label', classify(items[3], labels)['triaged'], True),
        ('default ready labels', labels['ready'], ('triaged', 'agent-ready')),
        ('default primary ready', labels['primary_ready'], 'triaged'),
        ('default holds', labels['holds'],
         ('needs-architect', 'needs-bench', 'needs-owner', 'needs-settings', 'batching')),
        ('default closed', labels['closed'], ('wontfix', 'duplicate', 'invalid')),
        ('default ignore labels', labels['ignore'],
         ('repo-owners', 'outbound-pending', 'outbound-sent')),
        ('default ledger label', labels['ledger'], 'repo-ledger'),
        ('default ready description', labels['ready_description'],
         'Assessed, ordered and claimable unless a hold label says otherwise.'),
        ('default claim command', settings['claim']['command'], 'script/claim'),
    ]
    old_blocked = {'number': 12, 'title': 'old blocked',
                   'labels': [{'name': 'triaged'}, {'name': 'blocked'}], 'assignees': []}
    cases += [
        ('blocked no longer holds an issue',
         (classify(old_blocked, labels)['holds'],
          [i['number'] for i in ready([old_blocked], labels)]), ([], [12])),
    ]
    held_labels = ('needs-architect', 'needs-bench', 'needs-owner', 'needs-settings',
                   'batching')
    held_items = [{'number': 20 + index, 'title': f'held {name}', 'assignees': [],
                   'labels': [{'name': 'triaged'}, {'name': name}]}
                  for index, name in enumerate(held_labels)]
    cases += [
        (f'ready leaves out {name}', [i['number'] for i in ready([item], labels)], [])
        for item, name in zip(held_items, held_labels)
    ]
    elements = form_fields(WORK_FORM)
    form_values = {'Customer': 'a user', 'Driver': 'the scheduler', 'Scope': 'triage',
                   'Acceptance': 'the label', 'Dependencies': 'none'}
    all_names = [name for name, _ in FIELDS]
    cases += [
        ('work form labels', [e['label'] for e in elements],
         ['Customer', 'Driver', 'Scope', 'Acceptance', 'Dependencies', 'The engineer', 'Details']),
        ('work form labels are the field names', [e['label'] for e in elements[:5]], all_names),
        ('work form required', [e['required'] for e in elements], [True] * 5 + [False, False]),
        ('work form has no Priority element',
         [e['label'] for e in elements if e['label'] == 'Priority'], []),
        ('form body triages', missing_fields(form_body(elements, form_values)), []),
        ('form body with no Priority field is complete',
         ('### Priority' in form_body(elements, form_values),
          missing_fields(form_body(elements, form_values))), (False, [])),
        ('empty form section is missing',
         missing_fields('### Customer\n\n### Driver\n\nthe scheduler\n'),
         ['Customer', 'Scope', 'Acceptance', 'Dependencies']),
        ('other heading level is not a field', missing_fields('## Customer\n\na user\n'),
         all_names),
        ('form heading in any case', field_text('### customer\n\na user\n', ('customer',)),
         'a user'),
        ('form section stops at a heading',
         field_text('### Scope\n\ntriage\n\n## Notes\n\nmore\n', ('scope',)), 'triage'),
        ('field lines still triage',
         missing_fields('**Customer:** a user\nDriver: the scheduler\n**What:** triage\n'
                        'Acceptance: the label\nNeeds: none\n**Priority:** high\n'), []),
    ]
    cases += [
        ('acceptance_after_merge: after merge count',
         acceptance_after_merge(
             '### Acceptance\n\nAfter the merge, the count of merged lanes is posted here.\n'),
         True),
        ('acceptance_after_merge: plain acceptance',
         acceptance_after_merge('### Acceptance\n\nThe self-tests pass.\n'), False),
        ('acceptance_after_merge: after merge with no measurement',
         acceptance_after_merge('### Acceptance\n\nAfter the merge, the command exits 0.\n'),
         False),
        ('acceptance_after_merge: count with no after merge',
         acceptance_after_merge('### Acceptance\n\nThe count of lines does not grow.\n'),
         False),
        ('acceptance_after_merge: after a number and a median',
         acceptance_after_merge(
             '### Acceptance\n\nAfter 30 short reviews, the median time is posted on #630.\n'),
         True),
        ('acceptance_after_merge: sample alone',
         acceptance_after_merge('### Acceptance\n\nThe sample is posted.\n'), False),
        ('acceptance_after_merge: linked here alone',
         acceptance_after_merge('### Acceptance\n\nThe trial output is linked here.\n'),
         False),
        ('acceptance_after_merge: Waits for line holds it',
         acceptance_after_merge(
             '### Acceptance\n\nAfter the merge, the count of merged lanes is posted here.\n\n'
             'Waits for: the merge; the owner looks again then\n'),
         False),
        ('pieces_reasons: planned scope with no sub-issues',
         pieces_reasons({'body': '### Scope\n\nEach part lands in its own pull request.\n',
                         'sub_issue_count': 0}),
         ['scope says the work needs several pull requests and the issue has no sub-issues']),
        ('pieces_reasons: planned scope with sub-issues',
         pieces_reasons({'body': '### Scope\n\nEach part lands in its own pull request.\n',
                         'sub_issue_count': 2}),
         []),
        ('pieces_reasons: scope citing pull requests',
         pieces_reasons({'body': '### Scope\n\nSee https://github.com/o/r/pull/11 and '
                         'https://github.com/o/r/pull/12.\n',
                         'sub_issue_count': 0}),
         []),
        ('pieces_reasons: ordinary scope',
         pieces_reasons({'body': '### Scope\n\nadd the check\n', 'sub_issue_count': 0}),
         []),
        ('pieces_reasons: scope says needs several pull requests',
         pieces_reasons({'body': '### Scope\n\nThis needs several pull requests.\n',
                         'sub_issue_count': 0}),
         ['scope says the work needs several pull requests and the issue has no sub-issues']),
        ('pieces_reasons: What field with planned wording',
         pieces_reasons({'body': '**What:** Each part lands in its own pull request.\n',
                         'sub_issue_count': 0}),
         ['scope says the work needs several pull requests and the issue has no sub-issues']),
        ('pieces_reasons: each a pull request',
         pieces_reasons({'body': '### Scope\n\nThe three parts, each a pull request.\n',
                         'sub_issue_count': 0}),
         ['scope says the work needs several pull requests and the issue has no sub-issues']),
        ('acceptance_after_merge: once merged count',
         acceptance_after_merge(
             '### Acceptance\n\nOnce merged, the count of runs is posted.\n'),
         True),
        ('acceptance_after_merge: when this lands median',
         acceptance_after_merge(
             '### Acceptance\n\nWhen this lands, the median is known.\n'),
         True),
        ('acceptance_after_merge: reported here',
         acceptance_after_merge('### Acceptance\n\nThe total is reported here.\n'), True),
        ('acceptance_after_merge: measured here',
         acceptance_after_merge('### Acceptance\n\nThe time is measured here.\n'), True),
    ]
    escaped_elements = form_fields(ESCAPED_FORM)
    escaped_values = {
        'Severity': escaped_elements[0]['options'][0],
        'Origin': 'nifeos/agent_workflow#1 (merge abc1234); senior: Claude Opus 5.5',
        'Should have caught': 'code-review',
        'Customer': 'a user', 'Driver': 'the scheduler', 'Scope': 'triage',
        'Acceptance': 'the label', 'Dependencies': 'none'}
    escaped_body = form_body(escaped_elements, escaped_values)
    agent_id_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 '..', '..', '..', 'script', 'agent_id')
    saved_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        agent_id_loader = importlib.machinery.SourceFileLoader('agent_id', agent_id_path)
        agent_id_spec = importlib.util.spec_from_loader('agent_id', agent_id_loader)
        agent_id = importlib.util.module_from_spec(agent_id_spec)
        agent_id_loader.exec_module(agent_id)
    finally:
        sys.dont_write_bytecode = saved_bytecode
    caught_element = next(e for e in escaped_elements if e['label'] == 'Should have caught')
    old_escaped_body = ('Severity: high\n'
                        'Origin: nifeos/agent_workflow#1 (merge abc1234); '
                        'senior: Claude Opus 5.5\n'
                        '**Customer:** a user\n**Driver:** the scheduler\n**Scope:** triage\n'
                        '**Acceptance:** the label\n**Dependencies:** none\n')
    cases += [
        ('escaped form labels', [e['label'] for e in escaped_elements],
         ['Severity', 'Origin', 'Should have caught', 'Customer', 'Driver', 'Scope',
          'Acceptance', 'Dependencies', 'Details']),
        ('escaped form required', [e['required'] for e in escaped_elements],
         [True] * 8 + [False]),
        ('escaped form has no Priority element',
         [e['label'] for e in escaped_elements if e['label'] == 'Priority'], []),
        ('escaped form severity options',
         [priority_word(option) for option in escaped_elements[0]['options']],
         ['high', 'medium', 'low']),
        ('escaped form caught options', caught_element['options'],
         ['specify', 'plan-review', 'ask-review', 'build', 'plan-answer', 'code-review',
          'dependency-review', 'final-review', 'repair', 'pick-up']),
        ('escaped form caught options are steps',
         all(option in agent_id.STEPS for option in caught_element['options']), True),
        ('escaped form label', form_labels(ESCAPED_FORM), ['escaped-defect']),
        ('escaped form body reads severity', severity_word(escaped_body), 'high'),
        ('escaped form body reads origin', origin_text(escaped_body), escaped_values['Origin']),
        ('escaped form body reads caught',
         field_text(escaped_body, ('should have caught',)), 'code-review'),
        ('escaped form body triages',
         missing_fields(escaped_body, (ESCAPED_DEFECT_LABEL,)), []),
        ('escaped form body with Severity high and no field derives urgent',
         (missing_fields(escaped_body, (ESCAPED_DEFECT_LABEL,)),
          initial_priority({'labels': [{'name': ESCAPED_DEFECT_LABEL}],
                            'body': escaped_body})),
         ([], 'urgent')),
        ('escaped form body without origin names it',
         missing_fields(form_body(escaped_elements, dict(escaped_values, Origin=None)),
                        (ESCAPED_DEFECT_LABEL,)), ['Origin']),
        ('escaped form body without severity names it',
         missing_fields(form_body(escaped_elements, dict(escaped_values, Severity=None)),
                        (ESCAPED_DEFECT_LABEL,)), ['Severity']),
        ('escaped form body without caught names it',
         missing_fields(form_body(escaped_elements, dict(escaped_values,
                                                         **{'Should have caught': None})),
                        (ESCAPED_DEFECT_LABEL,)), ['Should have caught']),
        ('escaped defect names Severity, Origin and Should have caught first',
         missing_fields('### Customer\n\na user\n', (ESCAPED_DEFECT_LABEL,)),
         ['Severity', 'Origin', 'Should have caught', 'Driver', 'Scope', 'Acceptance',
          'Dependencies']),
        ('an old-form escaped defect created before the cutoff is not missing '
         'Should have caught',
         (missing_fields(old_escaped_body, (ESCAPED_DEFECT_LABEL,),
                         created='2026-12-30T23:59:59Z'),
          missing_fields(old_escaped_body, (ESCAPED_DEFECT_LABEL,),
                         created='2026-12-31T00:00:00Z'),
          missing_fields(old_escaped_body, (ESCAPED_DEFECT_LABEL,))),
         ([], ['Should have caught'], ['Should have caught'])),
    ]
    calls = []

    def fake_hold_gh(*args, input_text=None):
        calls.append(args)
        return ''

    saved_gh = gh
    saved_env = os.environ.pop('REPO_OWNER_CONFIG', None)
    globals()['gh'] = fake_hold_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            hold_rc = main(['hold', 'o/r', '4', '--label', labels['holds'][0]])
    finally:
        globals()['gh'] = saved_gh
        if saved_env is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_env
    cases += [
        ('hold label created on demand', (hold_rc, calls[:2], len(calls)),
         (0, [('label', 'create', labels['holds'][0], '-R', 'o/r', '--color',
               palette.color(labels['holds'][0]),
               '--description', 'Held: not claimable until the hold is cleared.'),
              ('issue', 'edit', '4', '-R', 'o/r', '--add-label', labels['holds'][0])], 2)),
    ]
    del calls[:]
    saved_env = os.environ.pop('REPO_OWNER_CONFIG', None)
    globals()['gh'] = fake_hold_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            unknown_rc = main(['hold', 'o/r', '4', '--label', 'no-such-label'])
    finally:
        globals()['gh'] = saved_gh
        if saved_env is not None:
            os.environ['REPO_OWNER_CONFIG'] = saved_env
    cases.append(
        ('hold with an unknown label creates no label',
         (unknown_rc, [call for call in calls if call[:2] == ('label', 'create')]),
         (0, [])))
    ready_calls = []

    def fake_ready_gh(*args, input_text=None):
        ready_calls.append(args)
        if args[:2] == ('issue', 'view'):
            return '{"labels": []}'
        return ''

    globals()['gh'] = fake_ready_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ready_primary = apply_ready_label('o/r', 1, labels)
    finally:
        globals()['gh'] = saved_gh
    ready_creates = [call for call in ready_calls if call[:2] == ('label', 'create')]
    cases.append(
        ('apply_ready_label creates the ready label with the color of triaged',
         (ready_primary, [call[call.index('--color') + 1] for call in ready_creates]),
         (labels['primary_ready'], [palette.color('triaged')])))
    cases.append(
        ('apply_ready_label without current reads the issue view',
         [call for call in ready_calls if call[:2] == ('issue', 'view')],
         [('issue', 'view', '1', '-R', 'o/r', '--json', 'labels')]))
    del ready_calls[:]
    globals()['gh'] = fake_ready_gh
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            given_primary = apply_ready_label(
                'o/r', 1, labels, current={'labels': [{'name': 'agent-ready'}]})
    finally:
        globals()['gh'] = saved_gh
    cases.append((
        'apply_ready_label with current makes no view call and removes the other ready label',
        (given_primary,
         [call for call in ready_calls if call[:2] == ('issue', 'view')],
         [call for call in ready_calls if call[:2] == ('issue', 'edit')]),
        (labels['primary_ready'], [],
         [('issue', 'edit', '1', '-R', 'o/r', '--add-label', 'triaged'),
          ('issue', 'edit', '1', '-R', 'o/r', '--remove-label', 'agent-ready')])))

    def run_security(argv):
        del calls[:]
        saved_env = os.environ.pop('REPO_OWNER_CONFIG', None)
        out, err = io.StringIO(), io.StringIO()
        globals()['gh'] = fake_hold_gh
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = main(argv)
        finally:
            globals()['gh'] = saved_gh
            if saved_env is not None:
                os.environ['REPO_OWNER_CONFIG'] = saved_env
        return rc, out.getvalue(), list(calls)

    cases.append(
        ('security creates the label and then adds it', run_security(['security', 'o/r', '4']),
         (0, '#4: security\n',
          [('label', 'create', 'security', '-R', 'o/r', '--color', palette.color('security'),
            '--description',
            'Security work: its class picks its reviewers (script/senior_model).'),
           ('issue', 'edit', '4', '-R', 'o/r', '--add-label', 'security')])))
    cases.append(
        ('security refuses no number, --label and --dry-run',
         [run_security(argv) for argv in (
             ['security', 'o/r'], ['security', 'o/r', '4', '--label', 'blocked'],
             ['security', 'o/r', '4', '--dry-run'])],
         [(2, '', [])] * 3))

    def error_of(thunk):
        try:
            thunk()
        except Failure as err:
            return str(err)
        return None

    policy_calls = []

    def policy_stand_in(result=None, error=None):
        class StandIn:
            def load_policy(self, env=None, announce=True):
                policy_calls.append((env, announce))
                if error is not None:
                    raise error
                return result

        return lambda: StandIn()

    saved_load = globals()['_load_orchestrator']
    try:
        globals()['_load_orchestrator'] = policy_stand_in({'start_backlog': False})
        gate_on = backlog_gate({'X': '1'})
        gate_call = policy_calls[-1]
        globals()['_load_orchestrator'] = policy_stand_in({'start_backlog': True})
        gate_off = backlog_gate()
        globals()['_load_orchestrator'] = policy_stand_in({})
        gate_empty = backlog_gate()
        globals()['_load_orchestrator'] = policy_stand_in(error=RuntimeError('bad'))
        gate_error = backlog_gate()
    finally:
        globals()['_load_orchestrator'] = saved_load
    cases.append((
        'backlog_gate is true only when start_backlog is false',
        (gate_on, gate_call, gate_off, gate_empty, gate_error),
        (True, ({'X': '1'}, False), False, False, False)))

    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[labels]\nready = ["go"]\nprimary_ready = "go"\n'
                    'ready_description = "Go now."\n')
        override = config.load(env={'REPO_OWNER_CONFIG': override_path})['labels']
        cases += [
            ('override ready labels', override['ready'], ('go',)),
            ('override primary ready', override['primary_ready'], 'go'),
            ('default triage budget', settings['triage']['budget'], 10),
            ('default triage age hours', settings['triage']['age_hours'], 24),
            ('default triage host days', settings['triage']['host_days'], 7),
        ]
        triage_override_path = os.path.join(tmp, 'triage-override.toml')
        with open(triage_override_path, 'w', encoding='utf-8') as f:
            f.write('[triage]\nbudget = 3\nage_hours = 6\nhost_days = 5\n')
        triage_override = config.load(
            env={'REPO_OWNER_CONFIG': triage_override_path})['triage']
        cases += [
            ('override triage budget', triage_override['budget'], 3),
            ('override triage age hours', triage_override['age_hours'], 6),
            ('override triage host days', triage_override['host_days'], 5),
        ]
        refusal_files = (
            ('budget refusal', 'budget = 0', 'budget', ()),
            ('budget type refusal', 'budget = "10"', 'budget', ('integer',)),
            ('age hours refusal', 'age_hours = 0', 'age_hours', ()),
            ('age hours type refusal', 'age_hours = "24"', 'age_hours', ('integer',)),
            ('host days refusal', 'host_days = 0', 'host_days', ()),
            ('host days type refusal', 'host_days = "7"', 'host_days', ('integer',)),
        )
        for name, line, key, extra in refusal_files:
            path = os.path.join(tmp, name.replace(' ', '-') + '.toml')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('[triage]\n' + line + '\n')
            error = error_of(lambda path=path: config.load(
                env={'REPO_OWNER_CONFIG': path})) or ''
            cases.append((name, (path in error, key in error)
                          + tuple(word in error for word in extra),
                          (True, True) + (True,) * len(extra)))
        missing = os.path.join(tmp, 'missing.toml')
        cases.append(('missing config refused',
                      missing in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': missing})) or ''), True))
        malformed = os.path.join(tmp, 'malformed.toml')
        with open(malformed, 'w', encoding='utf-8') as f:
            f.write('[labels\n')
        cases.append(('malformed config refused',
                      malformed in (error_of(lambda: config.load(
                          env={'REPO_OWNER_CONFIG': malformed})) or ''), True))

        custom_ignore_path = os.path.join(tmp, 'custom-ignore.toml')
        with open(custom_ignore_path, 'w', encoding='utf-8') as f:
            f.write('[lease]\nlabel = "lease-rows"\n'
                    '[outbox]\npending_label = "pending-mail"\n'
                    'sent_label = "sent-mail"\n')
        custom_labels = config.load(
            env={'REPO_OWNER_CONFIG': custom_ignore_path})['labels']
        custom_items = [
            {'number': 20, 'title': 'lease', 'labels': [{'name': 'lease-rows'}],
             'assignees': []},
            {'number': 21, 'title': 'pending', 'labels': [{'name': 'pending-mail'}],
             'assignees': []},
            {'number': 22, 'title': 'sent', 'labels': [{'name': 'sent-mail'}],
             'assignees': []},
            {'number': 23, 'title': 'triaged-sent',
             'labels': [{'name': 'triaged'}, {'name': 'sent-mail'}], 'assignees': []},
            {'number': 24, 'title': 'fresh', 'labels': [], 'assignees': []},
        ]
        cases += [
            ('custom lease label added to ignore',
             'lease-rows' in custom_labels['ignore'], True),
            ('custom outbox pending label added to ignore',
             'pending-mail' in custom_labels['ignore'], True),
            ('custom outbox sent label added to ignore',
             'sent-mail' in custom_labels['ignore'], True),
            ('custom ignored issues are not untriaged',
             [i['number'] for i in untriaged(custom_items, custom_labels)], [24]),
            ('custom ignored issues are not ready',
             [i['number'] for i in ready(custom_items, custom_labels)], []),
        ]

        def write(name, text):
            path = os.path.join(tmp, name)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            return path

        def issue(number, created, body, title=None, author=None, comments=(),
                  label_names=(), assignees=(), priority=None, closed_by=(),
                  assigned_at=None, updated=None, blocked_by=(), private=False,
                  status=None, sub_issue_count=0):
            return {'priority': priority, 'number': number, 'title': title or f'issue {number}',
                    'labels': [{'name': name} for name in label_names],
                    'assignees': [{'login': login} for login in assignees],
                    'createdAt': created,
                    'updatedAt': created if updated is None else updated,
                    'body': body, 'comments': list(comments),
                    'blocked_by': list(blocked_by), 'private': private,
                    'author': author or {'login': 'member'},
                    'closed_by': list(closed_by), 'assignedAt': assigned_at,
                    'status': status, 'sub_issue_count': sub_issue_count}

        def comment(body, login='member', bot=False, created=None, lastEditedAt=None,
                    editor=None):
            return {'author': {'login': login, 'is_bot': bot}, 'body': body,
                    'createdAt': created, 'lastEditedAt': lastEditedAt, 'editor': editor}

        def issue_node(item):
            author = item.get('author')
            if author is None:
                node_author = None
            else:
                login = author.get('login')
                if author.get('is_bot') and isinstance(login, str) and login.startswith('app/'):
                    node_author = {'__typename': 'Bot', 'login': login[4:]}
                else:
                    node_author = {'__typename': 'User', 'login': login}
            comment_nodes = []
            for entry in item.get('comments', []):
                author = entry.get('author')
                login = (author or {}).get('login')
                comment_nodes.append({
                    'author': ({'__typename': 'Bot' if author.get('is_bot') else 'User',
                                'login': login}
                               if login is not None else None),
                    'body': entry.get('body'),
                    'createdAt': entry.get('createdAt'),
                    'lastEditedAt': entry.get('lastEditedAt'),
                    'editor': entry.get('editor')})
            values = []
            if item.get('priority'):
                values = [{'name': item['priority'].capitalize(), 'field': {'name': 'Priority'}}]
            return {
                'issueFieldValues': {'nodes': values},
                'number': item['number'],
                'title': item.get('title'),
                'status': {'name': item['status']} if item.get('status') else None,
                'createdAt': item.get('createdAt'),
                'updatedAt': item.get('updatedAt'),
                'body': item.get('body'),
                'labels': {'nodes': item.get('labels', [])},
                'assignees': {'nodes': item.get('assignees', [])},
                'comments': {'nodes': comment_nodes},
                'closedByPullRequestsReferences': {
                    'nodes': [{'state': state} for state in item.get('closed_by', ())]},
                'subIssues': {
                    'totalCount': item.get('sub_issue_count', 0),
                    'nodes': [{'state': 'OPEN'}] * item.get('open_sub_issues', 0)},
                'timelineItems': {
                    'nodes': ([{'createdAt': item.get('assignedAt')}]
                              if item.get('assignedAt') is not None else [])},
                'author': node_author,
            }

        def issue_pages(fixture, page_size=None):
            nodes = [issue_node(item) for item in fixture]
            if page_size is None:
                chunks = [nodes]
            else:
                chunks = [nodes[start:start + page_size]
                          for start in range(0, len(nodes), page_size)]
                if not chunks:
                    chunks = [[]]
            return [
                {'data': {'repository': {'issues': {
                    'pageInfo': {'hasNextPage': index < len(chunks) - 1,
                                 'endCursor': 'cursor'},
                    'nodes': chunk}}}}
                for index, chunk in enumerate(chunks)]

        def called(calls, *args):
            return any(call == args for call in calls)

        def run_main(argv, fake, path=None):
            globals()['gh'] = fake
            previous = os.environ.pop(config.ENV, None)
            if path is not None:
                os.environ[config.ENV] = path
            out, err = io.StringIO(), io.StringIO()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = main(list(argv))
            finally:
                os.environ.pop(config.ENV, None)
                if previous is not None:
                    os.environ[config.ENV] = previous
            return rc, out.getvalue(), err.getvalue()

        def single_field(ident, name, options):
            return {'id': ident, 'name': name,
                    'options': [{'id': f'{ident}_{option}', 'name': option}
                                for option in options]}

        effort_field = single_field('F_effort', 'Effort', ('High', 'Medium', 'Low'))
        priority_field = single_field('F_priority', 'Priority',
                                      ('Urgent', 'High', 'Medium', 'Low'))
        issue_types = [{'id': f'T_{name}', 'name': name, 'isEnabled': True}
                       for name in ('Task', 'Bug', 'Feature')]

        def organization(fields=None, types=None):
            fields = [{}, effort_field, priority_field] if fields is None else fields
            types = issue_types if types is None else types
            return {'issueTypes': {'nodes': types}, 'issueFields': {'nodes': fields}}

        def native_answer(item, owner=None, values=None, kind=None, can_set=True):
            if values is None:
                values = issue_node(item)['issueFieldValues']['nodes']
            return {'data': {'repository': {
                'owner': organization() if owner is None else owner,
                'issue': {'id': f"I_{item['number']}", 'viewerCanSetFields': can_set,
                          'issueType': None if kind is None else {'name': kind},
                          'issueFieldValues': {'nodes': values}}}}}

        def fake_inbox(fixture, page_size=None, raw=None, fail=None, repository='o/r',
                       timelines=None, **native):
            """`raw` is the text of the answer to `NATIVE_QUERY`, `fail` maps a step (`read`,
            `field`, `type` or `comment`) to the message its call is refused with, `timelines`
            maps an issue number to its projected timeline events, and `native` goes to
            `native_answer`."""
            recorded = []
            fail = fail or {}

            def refuse(step):
                if step in fail:
                    raise Failure(fail[step])

            def waiting_pages():
                nodes = []
                for item in fixture:
                    base = issue_node(item)
                    blockers = []
                    for ref in item.get('blocked_by', ()):
                        repo, _, number = ref.partition('#')
                        blockers.append({'number': int(number), 'state': 'OPEN',
                                         'repository': {'nameWithOwner': repo}})
                    nodes.append({**base, 'state': 'OPEN',
                                  'repository': {
                                      'nameWithOwner': item.get('repository', repository),
                                      'isPrivate': item.get('private', False)},
                                  'blockedBy': {'totalCount': len(blockers),
                                                'nodes': blockers}})
                return [{'data': {'search': {
                    'issueCount': len(nodes), 'nodes': nodes,
                    'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}]

            def fake(*args, input_text=None):
                recorded.append(args)
                if args[:1] == ('api',) and len(args) > 1 and '/timeline?' in args[1]:
                    number = int(args[1].split('/issues/')[1].split('/')[0])
                    events = (timelines or {}).get(number, [])
                    return '\n'.join(
                        [json.dumps(len(events)), *(json.dumps(e) for e in events)]) + '\n'
                if args[:2] == ('api', 'graphql'):
                    if 'query=' + NATIVE_QUERY in args:
                        refuse('read')
                        if raw is not None:
                            return raw
                        number = next(a for a in args if a.startswith('number='))[7:]
                        item = next(i for i in fixture if str(i['number']) == number)
                        return json.dumps(native_answer(item, **native))
                    if 'query=' + SET_PRIORITY_MUTATION in args:
                        refuse('field')
                        return ''
                    if 'query=' + SET_TYPE_MUTATION in args:
                        refuse('type')
                        return ''
                    if 'query=' + deps.WAITING_QUERY in args:
                        refuse('waiting')
                        return json.dumps(waiting_pages())
                    return json.dumps(issue_pages(fixture, page_size))
                if args[:2] == ('api', '--paginate'):
                    return 'calef\nmember\n'
                if args[:2] == ('issue', 'view'):
                    found = [i for i in fixture if str(i['number']) == args[2]]
                    return json.dumps(
                        {'labels': found[0].get('labels', []) if found else []})
                if args[:2] == ('issue', 'comment'):
                    refuse('comment')
                return ''
            return fake, recorded

        def writes(recorded):
            """The mutations a run sent, as `('field', <field>, <option>)` and
            `('type', <type>)`."""
            found = []
            for call in recorded:
                given = dict(a.split('=', 1) for a in call if '=' in a)
                if 'query=' + SET_PRIORITY_MUTATION in call:
                    found.append(('field', given['field'], given['option']))
                elif 'query=' + SET_TYPE_MUTATION in call:
                    found.append(('type', given['type']))
            return found

        all_fields = ('**Customer:** a user\n**Driver:** the scheduler\n**Scope:** triage\n'
                      '**Acceptance:** the label\n**Dependencies:** none\n**Priority:** high\n')
        half_fields = ('**Customer:** a user\n**Driver:** the scheduler\n**Scope:** triage\n'
                       '**Dependencies:** none\n')
        wait_line = ('Waits for: the repository owner to decide; calef looks again 2026-12-21\n')
        saved_gh = globals()['gh']
        saved_config = os.environ.pop(config.ENV, None)
        fleet_id = '01a28a5e-52db-7577-ae0f-1cf594cfb160'
        fleet_trust = trust.Trust(
            members=frozenset({'calef', 'member'}),
            bots=frozenset(login.lower() for login in settings['trust']['bots']),
            settings=settings['trust'])

        def agent_issue(body='', author=None, comments=()):
            return {'author': author, 'body': body, 'comments': list(comments)}

        host_now = datetime.datetime(2026, 12, 20, 0, 0, tzinfo=datetime.timezone.utc)
        cases += [
            ('fleet agent: trusted role App',
             is_fleet_agent(agent_issue(
                 author={'login': 'app/nife-smelter', 'is_bot': True}),
                 fleet_trust, settings), True),
            ('fleet agent: github-actions in a trusted organization',
             is_fleet_agent(agent_issue(
                 author={'login': 'app/github-actions', 'is_bot': True}),
                 fleet_trust, settings, repo='nifeos/x'), True),
            ('fleet agent: github-actions outside our organizations',
             is_fleet_agent(agent_issue(
                 author={'login': 'app/github-actions', 'is_bot': True}),
                 fleet_trust, settings, repo='stranger/x'), False),
            ('fleet agent: github-actions with no repository',
             is_fleet_agent(agent_issue(
                 author={'login': 'app/github-actions', 'is_bot': True}),
                 fleet_trust, settings), False),
            ('fleet agent: host account after host_days',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment('Triage: missing Priority.',
                                   created='2026-12-10T00:00:00Z')]),
                 fleet_trust, settings, current=host_now), True),
            ('fleet agent: host account before host_days',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment('Triage: missing Priority.',
                                   created='2026-12-19T00:00:00Z')]),
                 fleet_trust, settings, current=host_now), False),
            ('fleet agent: host account without Triage comment',
             is_fleet_agent(agent_issue(author={'login': 'calef'}),
                            fleet_trust, settings, current=host_now), False),
            ('fleet agent: host account Triage comment by outsider does not count',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment('Triage: missing Priority.', login='outsider',
                                   created='2026-12-10T00:00:00Z')]),
                 fleet_trust, settings, current=host_now), False),
            ('fleet agent: host account trusted comment that is not Triage missing '
             'does not count',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment('a note', login='member',
                                   created='2026-12-10T00:00:00Z')]),
                 fleet_trust, settings, current=host_now), False),
            ('fleet agent: host account with agent ID in body',
             is_fleet_agent(agent_issue(
                 body=f'Agent ID: {fleet_id}\n', author={'login': 'calef'}),
                 fleet_trust, settings), True),
            ('fleet agent: host account with agent ID in trusted comment',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment(f'Agent ID: {fleet_id}', login='member')]),
                 fleet_trust, settings), True),
            ('fleet agent: owner string in a trusted comment is not an agent ID',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment(
                     f'Lane: opencode@anvil/{fleet_id}\nsenior {fleet_id}', login='member')]),
                 fleet_trust, settings), False),
            ('fleet agent: untrusted comment agent ID ignored',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment(f'Agent ID: {fleet_id}', login='outsider')]),
                 fleet_trust, settings), False),
            ('fleet agent: host account without agent ID is human',
             is_fleet_agent(agent_issue(author={'login': 'calef'}),
                            fleet_trust, settings), False),
            ('fleet agent: other member with agent ID is human',
             is_fleet_agent(agent_issue(body=f'Agent ID: {fleet_id}\n',
                                        author={'login': 'member'}),
                            fleet_trust, settings), False),
            ('fleet agent: untrusted role App',
             is_fleet_agent(agent_issue(
                 author={'login': 'app/unknown', 'is_bot': True}),
                 fleet_trust, settings), False),
            ('fleet agent: agent ID not on its own line',
             is_fleet_agent(agent_issue(
                 body=f'note Agent ID: {fleet_id}\n', author={'login': 'calef'}),
                 fleet_trust, settings), False),
            ('fleet agent: org-team decision maker names no host account',
             is_fleet_agent(
                 agent_issue(body=f'Agent ID: {fleet_id}\n', author={'login': 'calef'}),
                 fleet_trust,
                 {**settings, 'governance': {**settings['governance'],
                                             'decision_maker': 'nifeos/team'}}), False),
            ('fleet agent: host account with agent ID in trusted App comment',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment(f'Agent ID: {fleet_id}', login='nife-smelter',
                                   bot=True)]),
                 fleet_trust, settings), True),
            ('fleet agent: GraphQL Bot comment author with agent ID',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[{'author': {'__typename': 'Bot', 'login': 'nife-smelter'},
                            'body': f'Agent ID: {fleet_id}'}]),
                 fleet_trust, settings), True),
            ('fleet agent: untrusted App comment author agent ID ignored',
             is_fleet_agent(agent_issue(
                 author={'login': 'calef'},
                 comments=[comment(f'Agent ID: {fleet_id}', login='member', bot=True)]),
                 fleet_trust, settings), False),
        ]

        def pull_error(reply):
            saved = globals()['gh']
            globals()['gh'] = lambda *args, input_text=None: reply
            try:
                return error_of(lambda: pull_state('o/r#1')) is not None
            finally:
                globals()['gh'] = saved

        cases += [
            ('in_trusted_org refuses None, a bare owner and an extra path',
             (in_trusted_org(None, settings), in_trusted_org('nifeos', settings),
              in_trusted_org('nifeos/x/y', settings)),
             (False, False, False)),
            ('comment_time refuses an impossible date',
             comment_time('2026-02-30T00:00:00Z'), None),
            ('pull_state refuses a malformed reference',
             error_of(lambda: pull_state('o/r')) is not None, True),
            ('pull_state refuses a non-JSON answer', pull_error('not json'), True),
            ('pull_state refuses a list answer', pull_error('[]'), True),
            ('pull_state refuses an unknown state',
             pull_error('{"state": "OTHER"}'), True),
        ]

        def posted(body):
            return agent_issue(author={'login': 'calef'},
                               comments=[comment(body, login='github-actions', bot=True)])

        report = trust.HOSTILE_REPORT
        cases += [
            ('triage comment: the output of a reproduction is not one',
             has_triage_comment(posted(report), fleet_trust), False),
            ('fleet agent: the output of a reproduction names no agent ID',
             is_fleet_agent(posted(report), fleet_trust, settings), False),
            ('fleet agent: the same text without the marker does',
             is_fleet_agent(posted(report.replace(trust.REPORT_OPENS, '')), fleet_trust,
                            settings), True),
        ]

        triage_comment = comment('Triage: missing Acceptance, Priority.')

        def edited_issue(body, editor):
            """An issue of the host account whose one comment, an App's, `editor` edited last."""
            app = {'__typename': 'Bot', 'login': 'nife-smelter'}
            return {**_issue_from_node({
                'number': 1, 'author': {'__typename': 'User', 'login': 'calef'}, 'comments': {
                    'nodes': [{'author': app, 'body': body, 'editor': editor,
                               'lastEditedAt': '2026-12-25T00:00:00Z'}]}})}

        for editor, counts in (({'__typename': 'Bot', 'login': 'nife-smelter'}, True),
                               ({'__typename': 'User', 'login': 'member'}, True),
                               ({'__typename': 'Bot', 'login': 'nifeos-agents'}, False),
                               (None, False)):
            who = (editor or {}).get('login', 'a deleted account')
            cases += [
                (f'triage comment: edited by {who}', has_triage_comment(
                    edited_issue('Triage: missing Priority.', editor), fleet_trust), counts),
                (f'fleet agent: the agent ID in a comment edited by {who}', is_fleet_agent(
                    edited_issue(f'Agent ID: {fleet_id}', editor), fleet_trust, settings),
                 counts),
            ]
        cases += [
            ('triage comment: trusted App comment author counts',
             has_triage_comment(agent_issue(
                 comments=[comment('Triage: missing Priority.', login='nife-smelter',
                                   bot=True)]),
                 fleet_trust), True),
            ('triage comment: GraphQL Bot comment author counts',
             has_triage_comment(agent_issue(
                 comments=[{'author': {'__typename': 'Bot', 'login': 'nife-smelter'},
                            'body': 'Triage: missing Priority.'}]),
                 fleet_trust), True),
            ('triage comment: user comment author is checked as given',
             has_triage_comment(agent_issue(
                 comments=[comment('Triage: missing Priority.',
                                   login='nife-smelter')]),
                 fleet_trust), False),
        ]

        fake, recorded = fake_inbox([
            issue(106, '2026-12-18T00:00:00Z', half_fields, author={'login': 'calef'},
                  comments=[comment(f'Agent ID: {fleet_id}', login='nife-smelter',
                                    bot=True),
                            triage_comment])])
        missing_rc, missing_out, _ = run_main(['missing', 'o/r'], fake)
        cases.append(
            ('missing lists host-account issue with App agent ID comment',
             (missing_rc, missing_out.splitlines()),
             (0, ['#106 missing: Acceptance'])))

        fleet_body = half_fields + f'Agent ID: {fleet_id}\n'

        fake, recorded = fake_inbox([
            issue(100, '2026-12-15T00:00:00Z', fleet_body, author={'login': 'calef'},
                  comments=[triage_comment])])
        missing_rc, missing_out, _ = run_main(['missing', 'o/r'], fake)
        fake, recorded = fake_inbox([
            issue(100, '2026-12-15T00:00:00Z', all_fields + f'Agent ID: {fleet_id}\n',
                  author={'login': 'calef'},
                  comments=[triage_comment,
                            comment('Fields completed by the owner: Acceptance, Priority',
                                    login='calef')])])
        inbox_rc, inbox_out, _ = run_main(['inbox', 'o/r'], fake)
        cases.append(
            ('agent-filed issue that gets completed',
             (missing_rc, missing_out.splitlines(), inbox_rc,
              called(recorded, 'issue', 'edit', '100', '-R', 'o/r', '--add-label', 'triaged'),
              [call for call in recorded if call[:3] == ('issue', 'comment', '100')],
              inbox_out.splitlines()),
             (0, ['#100 missing: Acceptance'], 0, True, [],
              ['#100 triaged: triaged', '#100 no priority',
               'inbox: triaged 1, missing 0, untriaged remaining 0'])))

        human_issue = issue(101, '2026-12-13T00:00:00Z', half_fields,
                            author={'login': 'calef'}, comments=[triage_comment])
        fake, recorded = fake_inbox([human_issue])
        missing_rc, missing_out, _ = run_main(['missing', 'o/r'], fake)
        fake, recorded = fake_inbox([human_issue])
        inbox_rc, inbox_out, _ = run_main(['inbox', 'o/r'], fake)
        cases.append(
            ('human-filed issue keeps waiting',
             (missing_rc, missing_out.splitlines(), inbox_rc,
              [call for call in recorded if call[2:3] == ('101',)
               and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
              inbox_out.splitlines()),
             (0, [], 0, [],
              ['inbox: triaged 0, missing 0, untriaged remaining 1'])))

        held_issue = issue(102, '2026-12-17T00:00:00Z', fleet_body,
                           author={'login': 'calef'},
                           comments=[triage_comment,
                                     comment('Ask: whether the acceptance is the label.',
                                             login='calef')])
        fake, recorded = fake_inbox([held_issue])
        hold_blocked_rc, hold_blocked_out, hold_blocked_err = run_main(
            ['hold', 'o/r', '102', '--label', 'blocked'], fake)
        hold_blocked_calls = list(recorded)
        fake, recorded = fake_inbox([held_issue])
        hold_owner_rc, hold_owner_out, hold_owner_err = run_main(
            ['hold', 'o/r', '102', '--label', 'needs-owner'], fake)
        hold_owner = list(recorded)
        fake, recorded = fake_inbox([held_issue])
        hold_architect_rc, _, _ = run_main(
            ['hold', 'o/r', '102', '--label', 'needs-architect'], fake)
        hold_architect = called(recorded, 'issue', 'edit', '102', '-R', 'o/r',
                                '--add-label', 'needs-architect')
        fake, recorded = fake_inbox([held_issue])
        release_rc, _, _ = run_main(['release', 'o/r', '102', '--label', 'blocked'], fake)
        release_blocked = called(recorded, 'issue', 'edit', '102', '-R', 'o/r',
                                 '--remove-label', 'blocked')
        fake, recorded = fake_inbox([held_issue])
        release_owner_rc, _, _ = run_main(
            ['release', 'o/r', '102', '--label', 'needs-owner'], fake)
        release_owner = called(recorded, 'issue', 'edit', '102', '-R', 'o/r',
                               '--remove-label', 'needs-owner')
        held_fixture = issue(102, '2026-12-17T00:00:00Z', fleet_body,
                             author={'login': 'calef'}, label_names=('needs-architect',),
                             comments=[triage_comment,
                                       comment('Ask: whether the acceptance is the label.',
                                               login='calef')])
        fake, recorded = fake_inbox([held_fixture])
        missing_rc, missing_out, _ = run_main(['missing', 'o/r'], fake)
        fake, recorded = fake_inbox([held_fixture])
        inbox_rc, inbox_out, _ = run_main(['inbox', 'o/r'], fake)
        cases.append(
            ('hold refuses the retired blocked label',
             (hold_blocked_rc, hold_blocked_out, hold_blocked_err, hold_blocked_calls),
             (1, '', f'triage.py: {RETIRED_ANSWER}\n', [])))
        cases.append(
            ('hold refuses the retired needs-owner label',
             (hold_owner_rc, hold_owner_out, hold_owner_err, hold_owner),
             (1, '', f'triage.py: {_OWNER_HOLD_ANSWER}\n', [])))
        cases.append(
            ('release still removes needs-owner',
             (release_owner_rc, release_owner), (0, True)))
        cases.append(
            ('agent-filed issue without Acceptance gets needs-architect',
             (hold_architect_rc, hold_architect,
              release_rc, release_blocked, missing_rc, missing_out.splitlines(), inbox_rc,
              [call for call in recorded if call[2:3] == ('102',)
               and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
              inbox_out.splitlines()),
             (0, True, 0, True, 0, [], 0, [],
              ['inbox: triaged 0, missing 0, untriaged remaining 1'])))

        fake, recorded = fake_inbox([
            issue(104, '2026-12-16T00:00:00Z', half_fields, author={'login': 'calef'},
                  comments=[triage_comment,
                            comment(f'Agent ID: {fleet_id} (from nifeos/nife#4824, '
                                    'Lane measures)', login='calef')])])
        rc, out, _ = run_main(['missing', 'o/r'], fake)
        cases.append(
            ('linked-lane agent ID comment lists the issue',
             (rc, out.splitlines()),
             (0, ['#104 missing: Acceptance'])))

        projections = []
        accepted_numbers = set()
        failing_numbers = set()

        def fake_acceptance(repository, item, trust_state, run=None):
            projections.append(item)
            if item['number'] in failing_numbers:
                raise Failure('acceptance unreadable')
            if item['number'] in accepted_numbers:
                return trust.Verdict(True, trust.ACCEPTED)
            return trust.Verdict(False, trust.NO_ACCEPTANCE)

        saved_acceptance = trust.acceptance
        trust.acceptance = fake_acceptance
        try:
            fixture_a = [
                issue(30, '2026-12-18T00:00:00Z', all_fields),
                issue(31, '2026-12-19T00:00:00Z', half_fields),
            ]
            fake, recorded = fake_inbox(fixture_a)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            graphql_calls = [call for call in recorded if call[:2] == ('api', 'graphql')]
            query_call = graphql_calls[0] if graphql_calls else None
            cases.append(
                ('issues query pages through every open issue',
                 (query_call is not None
                  and query_call[:4] == ('api', 'graphql', '--paginate', '--slurp')
                  and 'owner=o' in query_call and 'name=r' in query_call
                  and 'query=' + ISSUES_QUERY in query_call
                  and all(text in ISSUES_QUERY for text in (
                      'states: OPEN', 'orderBy: {field: CREATED_AT, direction: ASC}',
                      '$endCursor: String', 'after: $endCursor', 'first: 100',
                      'hasNextPage', 'endCursor', 'number', 'title', 'createdAt', 'updatedAt',
                      'body', 'labels', 'assignees', 'comments', 'author'))),
                 True))
            reads_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      '..', '..', '..', 'script', 'gh_reads.py')
            spec = importlib.util.spec_from_file_location('gh_reads', reads_path)
            gh_reads = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(gh_reads)
            cases.append(('the issues query stays on the login token',
                          gh_reads.moves(list(query_call or ())), False))
            open_fixture = [
                {'number': 1, 'labels': [{'name': 'triaged'}, {'name': 'needs-bench'}],
                 'assignees': []},
                {'number': 2, 'labels': [{'name': 'triaged'}],
                 'assignees': [{'login': 'calef'}]},
                {'number': 3, 'labels': [], 'assignees': []},
                {'number': 4, 'labels': [{'name': 'triaged'}], 'assignees': []},
            ]
            open_calls = []

            def fake_open(*args, input_text=None):
                open_calls.append(args)
                return json.dumps(open_fixture)

            direct_gh = globals()['gh']
            globals()['gh'] = fake_open
            try:
                opened = open_issues('o/r')
            finally:
                globals()['gh'] = direct_gh
            cases.append((
                'open_issues sends the App-readable issue list',
                (list(open_calls),
                 gh_reads.moves(list(open_calls[0])) if open_calls else None,
                 [i['number'] for i in ready(opened, labels)]),
                ([('issue', 'list', '-R', 'o/r', '--state', 'open', '--json',
                   'number,labels,assignees', '--limit', '1000')],
                 True, [4])))
            bad_open = []
            for text in ('not json', '{}'):
                direct_gh = globals()['gh']
                globals()['gh'] = lambda *a, text=text, **k: text
                try:
                    bad_open.append(error_of(lambda: open_issues('o/r')))
                finally:
                    globals()['gh'] = direct_gh
            cases.append(('open_issues refuses a malformed answer', bad_open,
                          ['o/r: the issue list is malformed'] * 2))
            cases += [
                ('issues query requests __typename for comment authors',
                 'nodes { author { __typename login } body createdAt lastEditedAt '
                 'editor { __typename login } }'
                 in ISSUES_QUERY, True),
                ('inbox complete issue is labelled',
                 (rc, called(recorded, 'issue', 'edit', '30', '-R', 'o/r',
                             '--add-label', 'triaged'),
                  [call for call in recorded if call[:3] == ('issue', 'comment', '30')]),
                 (0, True, [])),
                ('inbox makes no issue view call for a triaged issue',
                 [call for call in recorded if call[:2] == ('issue', 'view')], []),
                ('inbox incomplete issue is commented',
                 (called(recorded, 'issue', 'comment', '31', '-R', 'o/r', '--body',
                         'Triage: missing Acceptance.'),
                  [call for call in recorded if call[:3] == ('issue', 'edit', '31')]),
                 (True, [])),
                ('inbox output lines', out.splitlines(),
                 ['#30 triaged: triaged', '#30 no priority', '#31 missing: Acceptance',
                  'inbox: triaged 1, missing 1, untriaged remaining 1']),
            ]

            fixture_s = [
                issue(1, '2026-12-18T00:00:00Z', all_fields, title='fresh'),
                issue(2, '2026-12-18T01:00:00Z', all_fields, title='SECRET-TITLE',
                      author={'login': 'stranger'}),
                issue(3, '2026-12-18T02:00:00Z', all_fields, title='ACCEPTED-TITLE',
                      author={'login': 'stranger'},
                      label_names=('intake-accepted', 'intake-untrusted')),
                issue(4, '2026-12-18T03:00:00Z', all_fields, title='REFUSED-TITLE',
                      author={'login': 'stranger'}, label_names=('intake-accepted',)),
            ]
            accepted_numbers.add(3)
            fake, recorded = fake_inbox(fixture_s)
            rc, out, _ = run_main(['list', 'o/r'], fake)
            cases.append(
                ('list withholds untrusted and prints accepted outside issues',
                 (rc, out.splitlines(), 'SECRET-TITLE' in out, 'REFUSED-TITLE' in out),
                 (0, ['#1 fresh', '#2 untrusted intake', '#3 ACCEPTED-TITLE',
                      '#4 untrusted intake'], False, False)))
            accepted_numbers.clear()

            fixture_sr = [
                issue(1, '2026-12-18T00:00:00Z', all_fields, title='fresh',
                      label_names=('triaged',)),
                issue(2, '2026-12-18T01:00:00Z', all_fields, title='SECRET-TITLE',
                      author={'login': 'stranger'}, label_names=('triaged',)),
                issue(3, '2026-12-18T02:00:00Z', all_fields, title='ACCEPTED-TITLE',
                      author={'login': 'stranger'},
                      label_names=('triaged', 'intake-accepted', 'intake-untrusted')),
                issue(4, '2026-12-18T03:00:00Z', all_fields, title='REFUSED-TITLE',
                      author={'login': 'stranger'}, label_names=('triaged', 'intake-accepted')),
            ]
            accepted_numbers.add(3)
            fake, recorded = fake_inbox(fixture_sr)
            rc, out, _ = run_main(['ready', 'o/r'], fake)
            cases.append(
                ('ready withholds untrusted and prints accepted outside issues',
                 (rc, out.splitlines(), 'SECRET-TITLE' in out, 'REFUSED-TITLE' in out),
                 (0, ['#1 fresh [no priority]', '#3 ACCEPTED-TITLE [no priority]',
                      '#2 untrusted intake', '#4 untrusted intake'], False, False)))
            accepted_numbers.clear()

            def ready_issue(number, priority=None, body='', **given):
                return issue(number, '2026-12-18T00:00:00Z', body, priority=priority,
                             label_names=('triaged',), **given)

            in_progress_issue = issue(60, '2026-12-18T00:00:00Z', '', priority='medium',
                                      status='In progress')
            older_todo_issue = issue(61, '2026-12-17T00:00:00Z', '', priority='medium',
                                     status='Todo')
            cases.append((
                'by_priority puts an In progress issue without a pull request before an older Todo',
                by_priority(in_progress_issue, None, 'o/r')
                < by_priority(older_todo_issue, None, 'o/r'), True))
            low_blocker_issue = {**issue(62, '2026-12-18T00:00:00Z', '', priority='low',
                                         status='Todo'),
                                 'ref': 'o/r#62', 'repository': 'o/r', 'accepted': True}
            started_high_issue = {**issue(63, '2026-12-18T00:00:00Z', '', priority='high',
                                          status='In progress'),
                                  'ref': 'o/r#63', 'repository': 'o/r', 'accepted': True}
            order_map, cycles = deps.waiting_order(
                [low_blocker_issue, started_high_issue], [('o/r#62', 'o/r#63')])
            whole_graph = {'issues': {}, 'order': order_map, 'cycles': cycles, 'edges': []}
            high_todo_issue = issue(64, '2026-12-18T00:00:00Z', '', priority='high',
                                    status='Todo')
            cases.append((
                'by_priority raises a low blocker of a started high issue from the whole graph',
                (by_priority(low_blocker_issue, whole_graph, 'o/r')
                 < by_priority(high_todo_issue, whole_graph, 'o/r'),
                 order_map['o/r#62'].get('started'), order_map['o/r#62'].get('level')),
                (True, True, 'high')))

            fake, recorded = fake_inbox(
                [ready_issue(9, 'urgent', author={'login': 'stranger'}), ready_issue(1),
                 ready_issue(2, 'low'), ready_issue(3, 'medium'), ready_issue(6, 'high'),
                 ready_issue(4, 'high'), ready_issue(5, 'urgent'),
                 ready_issue(8, author={'login': 'stranger'})])
            rc, out, _ = run_main(['ready', 'o/r'], fake)
            cases.append((
                'ready is in priority order, untrusted last', out.splitlines(),
                ['#5 issue 5 [urgent]', '#4 issue 4 [high]', '#6 issue 6 [high]',
                 '#1 issue 1 [no priority]', '#3 issue 3 [medium]', '#2 issue 2 [low]',
                 '#8 untrusted intake', '#9 untrusted intake']))
            cases.append((
                'ready o/r reads ISSUES_QUERY once when the waiting graph succeeds',
                len([call for call in recorded if 'query=' + ISSUES_QUERY in call]), 1))
            other_repo_issue = ready_issue(77, 'urgent')
            other_repo_issue['repository'] = 'nifeos/other'
            nr_fixture = [ready_issue(9, 'urgent', author={'login': 'stranger'}),
                          ready_issue(1), ready_issue(2, 'low'), ready_issue(3, 'medium'),
                          ready_issue(6, 'high'), ready_issue(4, 'high'),
                          ready_issue(5, 'urgent'),
                          ready_issue(8, author={'login': 'stranger'}),
                          other_repo_issue]
            fake_nr, recorded_nr = fake_inbox(nr_fixture, repository='nifeos/r')
            rc_nr, out_nr, _ = run_main(['ready', 'nifeos/r'], fake_nr)
            cases.append((
                'ready nifeos/r reads no ISSUES_QUERY',
                [call for call in recorded_nr if 'query=' + ISSUES_QUERY in call], []))
            cases.append((
                'ready nifeos/r lists the same lines as the o/r case',
                out_nr.splitlines(),
                ['#5 issue 5 [urgent]', '#4 issue 4 [high]', '#6 issue 6 [high]',
                 '#1 issue 1 [no priority]', '#3 issue 3 [medium]', '#2 issue 2 [low]',
                 '#8 untrusted intake', '#9 untrusted intake']))
            cases.append((
                'ready nifeos/r lists an untrusted issue last',
                out_nr.splitlines()[-2:], ['#8 untrusted intake', '#9 untrusted intake']))
            cases.append((
                'ready nifeos/r leaves out an issue of another repository',
                '#77' in out_nr, False))
            nr_warnings = [
                issue(60, '2026-12-18T02:00:00Z', '\nNot before: 2026-02-30; second\n',
                      label_names=('triaged',)),
                issue(61, '2026-12-18T01:00:00Z', '\nNot before: 2026-02-30; first\n',
                      label_names=('triaged',)),
            ]
            fake_w, _ = fake_inbox(nr_warnings, repository='nifeos/r')
            rc_w, out_w, err_w = run_main(['ready', 'nifeos/r'], fake_w)
            cases.append((
                'ready nifeos/r prints two Not before warnings in creation order',
                (rc_w, out_w.splitlines(), err_w.splitlines()),
                (0, [], ['triage: #61: Not before line has no valid date: '
                         'Not before: 2026-02-30; first',
                         'triage: #60: Not before line has no valid date: '
                         'Not before: 2026-02-30; second'])))

            def part(number, state='MERGED', repo='nifeos/x', fork=False, author=None):
                if author is None:
                    author = {'__typename': 'User', 'login': 'calef'}
                return {'source': {
                    'number': 38, 'state': state, 'headRefName': 'lane/40-y',
                    'body': f'**Lane:** `lane/40-y`\n\nPart of o/r#{number}',
                    'mergedAt': '2026-12-20T00:00:00Z' if state == 'MERGED' else None,
                    'isCrossRepository': fork, 'author': author,
                    'repository': {'nameWithOwner': repo}}}

            def part_run(events, fixture, blocked=()):
                listing, _ = fake_inbox(fixture)
                read = []

                def refusal(number):
                    if number not in events:
                        raise Failure('gh exited 1')
                    return {
                        'blockedBy': {'nodes': [{'state': 'OPEN'}] if number in blocked else []},
                        'closedByPullRequestsReferences': {'nodes': []},
                        'timelineItems': {'nodes': [events[number]]}}

                def fake(*args, input_text=None):
                    query = next((a for a in args if a.startswith('query=')), '')
                    if query == 'query=' + deps.REFUSALS_QUERY:
                        number = int(next(a for a in args
                                          if a.startswith('number='))[7:])
                        read.append(number)
                        return json.dumps({'data': {'repository': {'issue': refusal(number)}}})
                    if 'fragment refusals on Issue{' in query:
                        numbers = [int(n) for n in re.findall(
                            r'i(\d+):issue\(number:\1\)\{\.\.\.refusals\}', query)]
                        read.append(tuple(numbers))
                        if any(number not in events for number in numbers):
                            raise Failure('gh exited 1')
                        return json.dumps({'data': {'repository': {
                            f'i{n}': refusal(n) for n in numbers}}})
                    return listing(*args, input_text=input_text)

                rc, out, err = run_main(['ready', 'o/r'], fake)
                return (rc, out.splitlines(), err.splitlines()), sorted(read, key=repr)

            got, _ = part_run({1: part(1)}, [ready_issue(1)])
            cases.append(('ready marks a merged part', got,
                          (0, ['#1 issue 1 [no priority] merged part: nifeos/x#38'], [])))
            got, _ = part_run({2: part(2, 'OPEN')}, [ready_issue(2)])
            cases.append(('ready does not mark an open part', got,
                          (0, ['#2 issue 2 [no priority]'], [])))
            got, _ = part_run({3: part(3)}, [ready_issue(3)], blocked=(3,))
            cases.append(('ready does not mark a blocked issue', got,
                          (0, ['#3 issue 3 [no priority]'], [])))
            got, _ = part_run({4: part(4, repo='stranger/x')}, [ready_issue(4)])
            cases.append(('ready does not mark a part of stranger/x', got,
                          (0, ['#4 issue 4 [no priority]'], [])))
            got, _ = part_run(
                {8: part(8, fork=True, author={'__typename': 'User', 'login': 'stranger'})},
                [ready_issue(8)])
            cases.append(('ready does not mark a fork part by an untrusted author', got,
                          (0, ['#8 issue 8 [no priority]'], [])))
            cleanup = ready_issue(5, title='Cleanup: small findings')
            cases.append(('ready neither reads nor marks the cleanup issue',
                          part_run({5: part(5)}, [cleanup]),
                          ((0, ['#5 Cleanup: small findings [no priority]'], []), [])))
            got, _ = part_run({1: part(1)}, [ready_issue(6), ready_issue(1)])
            cases.append(('ready leaves the line of a failed read', got,
                          (0, ['#1 issue 1 [no priority] merged part: nifeos/x#38',
                               '#6 issue 6 [no priority]'], ['triage: #6: test 4 not read'])))
            got, read = part_run(
                {1: part(1), 2: part(2, 'OPEN'), 3: part(3, 'OPEN')},
                [ready_issue(1), ready_issue(2), ready_issue(3)])
            cases.append((
                'ready reads test 4 of three issues in one call', (got, read),
                ((0, ['#1 issue 1 [no priority] merged part: nifeos/x#38',
                      '#2 issue 2 [no priority]', '#3 issue 3 [no priority]'], []),
                 [(1, 2, 3)])))
            got, read = part_run({n: part(n, 'OPEN') for n in range(1, 42) if n != 3},
                                 [ready_issue(n) for n in range(1, 42)])
            chunk_one = (1, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 2, 20, 21, 22,
                         23, 24, 25, 26, 27)
            cases.append((
                'ready keeps a failed read to its own 20 issues',
                (got[0], len(got[1]), got[2], chunk_one in read,
                 sorted(n for n in read if isinstance(n, int) and n > 20)),
                (0, 41, ['triage: #3: test 4 not read'], True,
                 [28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41])))
            cases.append(('ready makes no read for an untrusted issue',
                          part_run({}, [ready_issue(7, author={'login': 'stranger'})]),
                          ((0, ['#7 untrusted intake'], []), [])))

            def ready_fixture(fixture, waiting_fail=None, refusals=None, refusals_fail=()):
                listing, recorded = fake_inbox(
                    fixture, fail={'waiting': waiting_fail} if waiting_fail else None)
                refusals = refusals or {}

                def fake(*args, input_text=None):
                    if 'query=' + deps.REFUSALS_QUERY in args:
                        recorded.append(args)
                        number = int(next(a for a in args
                                          if a.startswith('number='))[7:])
                        if number in refusals_fail:
                            raise Failure('gh refused')
                        states = refusals.get(number, ())
                        return json.dumps({'data': {'repository': {'issue': {
                            'blockedBy': {'nodes': [{'state': state} for state in states]},
                            'closedByPullRequestsReferences': {'nodes': []},
                            'timelineItems': {'nodes': []}}}}})
                    return listing(*args, input_text=input_text)

                return fake, recorded

            fixture_a = [ready_issue(1, 'low'),
                         ready_issue(2, 'high', body='Blocked-by: #1'),
                         ready_issue(3, 'medium')]
            fake, recorded = ready_fixture(fixture_a)
            rc, out, err = run_main(['ready', 'o/r'], fake)
            cases.append(('ready raises a low blocker to the high issue behind it',
                          (rc, out.splitlines(), err),
                          (0, ['#1 issue 1 [low, high from o/r#2]', '#2 issue 2 [high]',
                               '#3 issue 3 [medium]'], '')))

            fixture_b = [ready_issue(10, 'medium'), ready_issue(11, 'medium'),
                         issue(12, '2026-12-18T00:00:00Z', 'Blocked-by: #10'),
                         issue(13, '2026-12-18T00:00:00Z', 'Blocked-by: #11'),
                         issue(14, '2026-12-18T00:00:00Z', 'Blocked-by: #11')]
            fake, recorded = ready_fixture(fixture_b)
            rc, out, err = run_main(['ready', 'o/r'], fake)
            cases.append(('ready ignores the count behind in the one order of work',
                          (rc, out.splitlines(), err),
                          (0, ['#10 issue 10 [medium]', '#11 issue 11 [medium]'], '')))

            fixture_b2 = [ready_issue(15, 'medium'), ready_issue(17, 'medium'),
                          issue(16, '2026-12-18T00:00:00Z', 'Blocked-by: #15'),
                          issue(18, '2026-12-18T00:00:00Z', 'Blocked-by: #17')]
            fake, recorded = ready_fixture(fixture_b2)
            rc, out, err = run_main(['ready', 'o/r'], fake)
            cases.append(('ready breaks a tie by ref',
                          (rc, out.splitlines(), err),
                          (0, ['#15 issue 15 [medium]', '#17 issue 17 [medium]'], '')))

            fixture_c = [
                ready_issue(20, 'low'),
                issue(21, '2026-12-18T00:00:00Z', 'Blocked-by: #20', priority='high',
                      label_names=('needs-bench',)),
                ready_issue(22, 'low'),
                issue(23, '2026-12-18T00:00:00Z', 'Blocked-by: #22', priority='high',
                      label_names=('needs-architect',)),
                issue(24, '2026-12-18T00:00:00Z', 'Blocked-by: #25', priority='high',
                      title=CLEANUP_TITLE),
                ready_issue(25, 'low'), ready_issue(26, 'medium')]
            fake, recorded = ready_fixture(fixture_c)
            rc, out, err = run_main(['ready', 'o/r'], fake)
            waiting_c = deps.waiting_graph(
                settings, trusted=trust.load_trust(settings, run=fake), run=fake)
            cases.append((
                'ready does not count or raise an excluded issue behind it',
                (rc, out.splitlines(), err,
                 {key: waiting_c['order'][key]['behind']
                  for key in ('o/r#20', 'o/r#22', 'o/r#25')}),
                (0, ['#26 issue 26 [medium]', '#20 issue 20 [low]', '#22 issue 22 [low]',
                     '#25 issue 25 [low]'], '',
                 {'o/r#20': 0, 'o/r#22': 0, 'o/r#25': 0})))

            fixture_d = [ready_issue(30, 'low', body='Blocked-by: #31'),
                         ready_issue(31, 'medium', body='Blocked-by: #30')]
            fake, recorded = ready_fixture(fixture_d)
            rc, out, err = run_main(['ready', 'o/r'], fake)
            cases.append((
                'ready ends a circle and reports it',
                (rc, out.splitlines(), err),
                (0, ['#30 issue 30 [low, medium from o/r#31]', '#31 issue 31 [medium]'],
                 'triage: circle o/r#30 -> o/r#31 -> o/r#30\n')))
            masked, _ = ready_fixture([
                ready_issue(30, 'low', body='Blocked-by: #31'),
                issue(31, '2026-12-18T00:00:00Z', 'Blocked-by: #30', private=True)])
            cases.append((
                'ready names a private issue in a circle without its ref',
                run_main(['ready', 'o/r'], masked)[2],
                'triage: circle o/r#30 -> a private repository -> o/r#30\n'))
            cases.append((
                'ready reads the waiting graph once',
                len([call for call in recorded if 'query=' + deps.WAITING_QUERY in call]),
                1))

            wait_ready_items = [
                {'number': 81, 'title': 'waiting', 'labels': [{'name': 'triaged'}],
                 'assignees': [],
                 'body': 'Waits for: release o/t v1.0; calef looks again Monday'},
                {'number': 82, 'title': 'plain', 'labels': [{'name': 'triaged'}],
                 'assignees': [], 'body': ''},
                {'number': 83, 'title': 'fenced backticks', 'labels': [{'name': 'triaged'}],
                 'assignees': [],
                 'body': '```\nWaits for: release o/t v1.0; calef looks again Monday\n```'},
                {'number': 84, 'title': 'fenced tildes', 'labels': [{'name': 'triaged'}],
                 'assignees': [],
                 'body': '~~~\nWaits for: release o/t v1.0; calef looks again Monday\n~~~'},
                {'number': 85, 'title': 'malformed', 'labels': [{'name': 'triaged'}],
                 'assignees': [], 'body': 'Waits for: release o/t v1.0'},
            ]
            wait_ready_kept = ready(
                wait_ready_items, labels,
                current=datetime.datetime(2026, 12, 21, 0, 0, tzinfo=datetime.timezone.utc))
            cases.append((
                'ready holds a Waits for line and ignores fenced and malformed lines',
                [i['number'] for i in wait_ready_kept], [82, 83, 84, 85]))

            fixture_f = [ready_issue(40, 'low'),
                         ready_issue(41, 'high', body='Blocked-by: #40'),
                         ready_issue(42, 'medium')]
            fake, recorded = ready_fixture(fixture_f, waiting_fail='gh refused')
            rc, out, err = run_main(['ready', 'o/r'], fake)
            cases.append((
                'ready falls back when the waiting graph cannot be read',
                (rc, out.splitlines(), err),
                (0, ['#41 issue 41 [high]', '#42 issue 42 [medium]',
                     '#40 issue 40 [low]'], 'triage: waiting graph not read\n')))
            cases.append((
                'ready waiting_fail fallback reads ISSUES_QUERY once',
                len([call for call in recorded if 'query=' + ISSUES_QUERY in call]), 1))

            fixture_i = [ready_issue(50, 'low'),
                         issue(51, '2026-12-18T00:00:00Z', 'Blocked-by: #50',
                               priority='high', private=True)]
            fake, recorded = ready_fixture(fixture_i)
            rc, out, err = run_main(['ready', 'o/r'], fake)
            cases.append((
                'ready names a private issue behind without its ref',
                (rc, out.splitlines(), err),
                (0, ['#50 issue 50 [low, high from a private repository]'], '')))

            backlog_fixture = [ready_issue(70, 'high', status='Backlog'),
                               ready_issue(71, 'low', status='Todo')]
            fake, recorded = ready_fixture(backlog_fixture)
            saved_gate = globals()['backlog_gate']
            try:
                globals()['backlog_gate'] = lambda: True
                rc_on, out_on, err_on = run_main(['ready', 'o/r'], fake)
                globals()['backlog_gate'] = lambda: False
                rc_off, out_off, err_off = run_main(['ready', 'o/r'], fake)
            finally:
                globals()['backlog_gate'] = saved_gate
            cases.append((
                'ready leaves out a Backlog issue when backlog_gate is true',
                (rc_on, out_on.splitlines(), err_on,
                 rc_off, out_off.splitlines(), err_off),
                (0, ['#71 issue 71 [low]'], '',
                 0, ['#70 issue 70 [high]', '#71 issue 71 [low]'], '')))

            with tempfile.TemporaryDirectory() as policy_dir:
                policy_file = os.path.join(policy_dir, 'orchestrator.toml')
                before_policy = os.environ.get('AGENT_WORKFLOW_ORCHESTRATOR')
                try:
                    with open(policy_file, 'w', encoding='utf-8') as f:
                        f.write('[pass]\nstart_backlog = false\n')
                    os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = policy_file
                    gate_file_on = backlog_gate()
                    fake_on, _ = ready_fixture(backlog_fixture)
                    rc_file_on, out_file_on, err_file_on = run_main(['ready', 'o/r'], fake_on)
                    with open(policy_file, 'w', encoding='utf-8') as f:
                        f.write('[pass]\nstart_backlog = true\n')
                    gate_file_off = backlog_gate()
                    fake_off, _ = ready_fixture(backlog_fixture)
                    rc_file_off, out_file_off, err_file_off = run_main(['ready', 'o/r'], fake_off)
                finally:
                    if before_policy is None:
                        os.environ.pop('AGENT_WORKFLOW_ORCHESTRATOR', None)
                    else:
                        os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = before_policy
            cases.append((
                'ready policy file start_backlog gates a Backlog issue',
                (gate_file_on, rc_file_on, out_file_on.splitlines(), err_file_on,
                 gate_file_off, rc_file_off, out_file_off.splitlines(), err_file_off),
                (True, 0, ['#71 issue 71 [low]'], '',
                 False, 0, ['#70 issue 70 [high]', '#71 issue 71 [low]'], '')))

            blocker_fixture = [
                issue(10, '2026-12-18T00:00:00Z', '', priority='high'),
                issue(11, '2026-12-18T00:00:00Z', '', priority='high', assignees=('calef',)),
                issue(12, '2026-12-18T00:00:00Z', '', priority='medium',
                      label_names=('triaged',), assignees=('calef',)),
                issue(13, '2026-12-18T00:00:00Z', '', priority='low',
                      label_names=('triaged', 'needs-bench')),
                issue(14, '2026-12-18T00:00:00Z', '', priority='high',
                      label_names=('triaged',)),
                issue(15, '2026-12-18T00:00:00Z', '', priority='medium',
                      label_names=('triaged',))]
            blocker_fixture += [
                issue(number, '2026-12-18T00:00:00Z', f'Blocked-by: #{blocker}')
                for number, blocker in (
                    (101, 10), (102, 10), (103, 11), (104, 11),
                    (105, 12), (106, 12), (107, 12), (108, 13), (109, 13),
                    (110, 14), (111, 15))]
            fake, recorded = ready_fixture(blocker_fixture, refusals={14: ('OPEN',)})
            rc, out, err = run_main(['blockers', 'o/r'], fake)
            cases.append((
                'blockers lists blockers most behind first with reasons',
                (rc, out.splitlines(), err),
                (0, ['#12 issue 12 [medium] 3 behind: claim',
                     '#10 issue 10 [high] 2 behind: not triaged',
                     '#11 issue 11 [high] 2 behind: not triaged',
                     '#13 issue 13 [low, medium from o/r#108] 2 behind: hold: needs-bench',
                     '#14 issue 14 [high] 1 behind: deps.py refusals'], '')))

            fixture_h = [ready_issue(20, 'medium'),
                         issue(120, '2026-12-18T00:00:00Z', 'Blocked-by: #20')]
            fake, recorded = ready_fixture(fixture_h, refusals_fail=(20,))
            rc, out, err = run_main(['blockers', 'o/r'], fake)
            cases.append((
                'blockers reports a failed refusals read',
                (rc, out.splitlines(), err),
                (0, ['#20 issue 20 [medium] 1 behind: deps.py refusals unread'], '')))

            skipped_fixture = [
                issue(number, '2026-12-18T00:00:00Z', '', priority='high',
                      label_names=('triaged', label), assignees=('calef',))
                for number, label in ((10, 'wontfix'), (11, 'repo-owners'),
                                      (12, 'repo-ledger'))]
            skipped_fixture += [
                issue(number, '2026-12-18T00:00:00Z', f'Blocked-by: #{blocker}',
                      priority='high', label_names=('triaged',))
                for number, blocker in ((101, 10), (102, 11), (103, 12))]
            fake, recorded = ready_fixture(skipped_fixture)
            rc, out, err = run_main(['blockers', 'o/r'], fake)
            cases.append((
                'blockers skips closed, ignored and ledger blockers',
                (rc, out, err), (0, '', '')))

            blockers_usage_got = []
            for argv in (['blockers'], ['blockers', 'o/r', '4'],
                         ['blockers', 'o/r', '--label', 'blocked'],
                         ['blockers', 'o/r', '--dry-run'],
                         ['blockers', 'o/r', '--write', '1'],
                         ['blockers', 'o/r', '--priority', 'high']):
                fake, recorded = ready_fixture([])
                blockers_usage_got.append(run_main(argv, fake)[0])
            cases.append(('blockers: bad usage exits 2', blockers_usage_got, [2] * 6))
            def claimed_run(fixture, states, refusals=None):
                listing, _ = fake_inbox(fixture)
                refusals = refusals or {}

                def fake(*args, input_text=None):
                    if args[:2] == ('pr', 'view'):
                        key = f'{args[4]}#{args[2]}'
                        if key not in states:
                            raise Failure('gh refused')
                        state, closed_at = states[key]
                        return json.dumps({'state': state, 'closedAt': closed_at})
                    if 'query=' + deps.REFUSALS_QUERY in args:
                        number = int(next(a for a in args
                                          if a.startswith('number='))[7:])
                        issue_data = {
                            'blockedBy': {'nodes': []},
                            'closedByPullRequestsReferences': {'nodes': []},
                            'timelineItems': {'nodes': []},
                        }
                        issue_data.update(refusals.get(number, {}))
                        return json.dumps({'data': {'repository': {
                            'issue': issue_data}}})
                    return listing(*args, input_text=input_text)

                return run_main(['claimed', 'o/r'], fake)

            claim_pull_a = (
                '\n\n<!-- issue-claim: claim holder=calef lane=lane/a pull=o/r#24 -->')
            claim_pull_b = (
                '\n\n<!-- issue-claim: claim holder=calef lane=lane/b pull=o/r#25 -->')
            claim_lane_b = '\n\n<!-- issue-claim: claim holder=calef lane=lane/b -->'
            claim_person = '\n\n<!-- issue-claim: claim holder=calef -->'
            release_marker = '\n\n<!-- issue-claim: release holder=calef -->'
            claim_saved_now = globals()['now']

            def claim_now():
                return datetime.datetime(2026, 12, 20, 0, 0,
                                         tzinfo=datetime.timezone.utc)

            globals()['now'] = claim_now
            try:
                rc, out, err = claimed_run(
                    [issue(1, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')])],
                    {'o/r#24': ('MERGED', '2026-12-01T00:00:00Z')})
                cases.append((
                    'claimed reports a merged pull request',
                    (rc, out.splitlines(), err),
                    (0, ['#1 issue 1 claim lapsed: lane `lane/a` pull o/r#24 MERGED'], '')))
                rc, out, err = claimed_run(
                    [issue(2, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')])],
                    {'o/r#24': ('CLOSED', '2026-12-01T00:00:00Z')})
                cases.append((
                    'claimed reports a closed pull request',
                    (rc, out.splitlines(), err),
                    (0, ['#2 issue 2 claim lapsed: lane `lane/a` pull o/r#24 CLOSED'], '')))
                rc, out, err = claimed_run(
                    [issue(2, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')])],
                    {'o/r#24': ('OPEN', None)})
                cases.append(('claimed omits an open pull request',
                              (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(17, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')])],
                    {'o/r#24': ('MERGED', '2026-12-19T23:00:00Z')})
                cases.append(('claimed omits a pull request merged an hour ago',
                              (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(3, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')],
                           closed_by=('OPEN',))],
                    {'o/r#24': ('MERGED', '2026-12-01T00:00:00Z')})
                cases.append((
                    'claimed omits an issue with a second open closing pull request',
                    (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(9, '2026-12-01T00:00:00Z', '', assignees=('calef',))],
                    {},
                    refusals={9: {'timelineItems': {'nodes': [{
                        'source': {
                            'number': 24, 'state': 'OPEN',
                            'headRefName': 'lane/9-x',
                            'body': '**Lane:** `lane/9-x`\n\nPart of o/r#9',
                            'mergedAt': None, 'isCrossRepository': False,
                            'repository': {'nameWithOwner': 'o/r'}}}]}}})
                cases.append((
                    'claimed omits an issue whose open lane draft holds it',
                    (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(4, '2026-12-01T00:00:00Z', '', assignees=('calef',))], {})
                cases.append((
                    'claimed reports an assignment with no claim comment',
                    (rc, out.splitlines(), err),
                    (0, ['#4 issue 4 claim lapsed: assigned to @calef, no claim comment'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(13, '2026-12-01T00:00:00Z', wait_line,
                           assignees=('calef',))], {})
                cases.append((
                    'claimed omits an assigned issue held by a Waits for: line',
                    (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(10, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           assigned_at='2026-12-19T22:00:00Z')], {})
                cases.append(('claimed omits an assignment 2 hours old',
                              (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(5, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_lane_b, login='calef',
                                             created='2026-12-19T22:00:00Z')])], {})
                cases.append(('claimed omits a live session with no pull request',
                              (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(6, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_lane_b, login='calef',
                                             created='2026-12-19T17:00:00Z')])], {})
                cases.append((
                    'claimed reports a quiet claim with no pull request',
                    (rc, out.splitlines(), err),
                    (0, ['#6 issue 6 claim lapsed: lane `lane/b` has no pull request'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(11, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_person, login='calef',
                                             created='2026-12-19T22:00:00Z')])], {})
                cases.append(('claimed omits a recent person claim',
                              (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(12, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_person, login='calef',
                                             created='2026-12-05T00:00:00Z')])], {})
                cases.append((
                    'claimed reports an old person claim',
                    (rc, out.splitlines(), err),
                    (0, ['#12 issue 12 claim lapsed: @calef has no pull request'], '')))
                rc, out, err = claimed_run(
                    [issue(7, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')])], {})
                cases.append((
                    'claimed leaves a failed pull read unprinted',
                    (rc, out.splitlines(), err),
                    (0, [], 'triage: #7: claim pull not read\n')))
                rc, out, err = claimed_run(
                    [issue(8, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           author={'login': 'stranger'}, title='SECRET-TITLE')], {})
                cases.append((
                    'claimed withholds an untrusted issue\'s title',
                    (rc, out.splitlines(), err),
                    (0, ['#8 untrusted intake'], '')))
                rc, out, err = claimed_run(
                    [issue(number, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           label_names=(label_name,))
                     for number, label_name in enumerate(
                         ('repo-owners', 'needs-architect', 'needs-bench', 'wontfix',
                          'repo-ledger'), start=21)],
                    {})
                cases.append((
                    'claimed skips ignored, held, closed-label and ledger issues',
                    (rc, out.splitlines(), err), (0, [], '')))
                bad_fake, _ = fake_inbox([])
                bad_claimed = [
                    run_main(['claimed', 'o/r', '1'], bad_fake),
                    run_main(['claimed', 'o/r', '--label', 'blocked'], bad_fake)]
                cases.append((
                    'claimed bad usage exits 2',
                    [(code, 'triage.py claimed <owner>/<repo>' in error)
                     for code, _, error in bad_claimed],
                    [(2, True), (2, True)]))
                pieces_body_after = ('### Scope\n\nadd the check\n\n### Acceptance\n\n'
                                     'After the merge, the count of merged lanes is posted '
                                     'here.\n')
                pieces_body_scope = ('### Scope\n\nEach part lands in its own pull request.\n\n'
                                     '### Acceptance\n\nThe self-tests pass.\n')
                pieces_body_plain = ('### Scope\n\nadd the check\n\n### Acceptance\n\n'
                                     'The self-tests pass.\n')
                pieces_fixture = [
                    issue(61, '2026-12-01T00:00:00Z', pieces_body_after),
                    issue(62, '2026-12-01T00:00:01Z', pieces_body_scope),
                    issue(63, '2026-12-01T00:00:02Z', pieces_body_plain),
                    issue(64, '2026-12-01T00:00:03Z', pieces_body_scope,
                          sub_issue_count=2),
                    issue(65, '2026-12-01T00:00:04Z', pieces_body_after,
                          author={'login': 'stranger'}),
                    issue(66, '2026-12-01T00:00:05Z', pieces_body_after,
                          label_names=('wontfix',)),
                    issue(67, '2026-12-01T00:00:06Z',
                          '### Scope\n\nEach part lands in its own pull request.\n\n'
                          '### Acceptance\n\nAfter the merge, the count of merged lanes is '
                          'posted here.\n'),
                    issue(68, '2026-12-01T00:00:07Z',
                          '### Scope\n\nSee https://github.com/o/r/pull/11 and '
                          'https://github.com/o/r/pull/12.\n\n'
                          '### Acceptance\n\nThe self-tests pass.\n'),
                    issue(69, '2026-12-01T00:00:08Z', pieces_body_after,
                          title=CLEANUP_TITLE),
                    issue(70, '2026-12-01T00:00:09Z', pieces_body_after,
                          title='Checklist: one change per repository'),
                ]
                fake, recorded = fake_inbox(pieces_fixture)
                rc, out, err = run_main(['pieces', 'o/r'], fake)
                cases.append((
                    'pieces names issues that break the one-piece rule',
                    (rc, out.splitlines(), err),
                    (0,
                     ['#61 issue 61: acceptance asks for a measurement after its merge',
                      '#62 issue 62: scope says the work needs several pull requests and the '
                      'issue has no sub-issues',
                      '#65 untrusted intake',
                      '#67 issue 67: acceptance asks for a measurement after its merge; '
                      'scope says the work needs several pull requests and the issue has no '
                      'sub-issues'],
                     '')))
                cases.append((
                    'pieces changes nothing',
                    [call for call in recorded
                     if call[:2] in (('issue', 'edit'), ('issue', 'comment'),
                                     ('label', 'create'))],
                    []))
                bad_pieces, _ = fake_inbox([])
                pieces_usage = [
                    run_main(argv, bad_pieces)[0]
                    for argv in (['pieces', 'o/r', '1'],
                                 ['pieces', 'o/r', '--label', 'blocked'],
                                 ['pieces', 'o/r', '--dry-run'])]
                cases.append(('pieces bad usage exits 2', pieces_usage, [2, 2, 2]))
                rc, out, err = claimed_run(
                    [issue(13, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='stranger')])],
                    {'o/r#24': ('OPEN', None)})
                cases.append((
                    'claimed ignores an outsider claim marker',
                    (rc, out.splitlines(), err),
                    (0, ['#13 issue 13 claim lapsed: assigned to @calef, no claim comment'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(14, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef'),
                                     comment(release_marker, login='stranger')])],
                    {'o/r#24': ('CLOSED', '2026-12-01T00:00:00Z')})
                cases.append((
                    'claimed ignores an outsider release marker',
                    (rc, out.splitlines(), err),
                    (0, ['#14 issue 14 claim lapsed: lane `lane/a` pull o/r#24 CLOSED'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(15, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef'),
                                     comment(claim_pull_b, login='calef')])],
                    {'o/r#24': ('CLOSED', '2026-12-01T00:00:00Z'),
                     'o/r#25': ('OPEN', None)})
                cases.append((
                    'claimed keeps the first member claim',
                    (rc, out.splitlines(), err),
                    (0, ['#15 issue 15 claim lapsed: lane `lane/a` pull o/r#24 CLOSED'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(16, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef'),
                                     comment(release_marker, login='calef')])],
                    {'o/r#24': ('OPEN', None)})
                cases.append((
                    'claimed reports after a member release',
                    (rc, out.splitlines(), err),
                    (0, ['#16 issue 16 claim lapsed: assigned to @calef, no claim comment'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(18, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_a, login='calef')])],
                    {'o/r#24': ('MERGED', '2026-12-01T00:00:00Z')},
                    refusals={18: {'timelineItems': {'nodes': [{
                        'source': {
                            'number': 25, 'state': 'MERGED',
                            'headRefName': 'lane/18-x',
                            'body': '**Lane:** `lane/18-x`\n\nPart of o/r#18',
                            'mergedAt': '2026-12-19T23:00:00Z',
                            'isCrossRepository': False,
                            'repository': {'nameWithOwner': 'o/r'}}}]}}})
                cases.append((
                    'claimed omits a lane with a later part merged an hour ago',
                    (rc, out.splitlines(), err), (0, [], '')))
                rc, out, err = claimed_run(
                    [issue(19, '2026-12-01T00:00:00Z', '', assignees=('calef',))], {},
                    refusals={19: {'timelineItems': {'nodes': [{
                        'source': {
                            'number': 26, 'state': 'MERGED',
                            'headRefName': 'lane/19-x',
                            'body': '**Lane:** `lane/19-x`\n\nPart of o/r#19',
                            'mergedAt': '2026-12-19T23:00:00Z',
                            'isCrossRepository': False,
                            'repository': {'nameWithOwner': 'o/r'}}}]}}})
                cases.append((
                    'claimed omits an assignment whose later part merged an hour ago',
                    (rc, out.splitlines(), err), (0, [], '')))
                claim_pull_no_lane = (
                    '\n\n<!-- issue-claim: claim holder=calef pull=o/r#24 -->')
                rc, out, err = claimed_run(
                    [issue(20, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(claim_pull_no_lane, login='calef')])],
                    {'o/r#24': ('MERGED', '2026-12-01T00:00:00Z')})
                cases.append((
                    'claimed reports a pull with no lane',
                    (rc, out.splitlines(), err),
                    (0, ['#20 issue 20 claim lapsed: pull o/r#24 MERGED'], '')))
                rc, out, err = claimed_run(
                    [issue(21, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(
                               trust.REPORT_OPENS + '\n\n' + claim_pull_a,
                               login='nife-smelter', bot=True)])],
                    {'o/r#24': ('OPEN', None)})
                cases.append((
                    'claimed ignores a claim marker in a trusted bot report',
                    (rc, out.splitlines(), err),
                    (0, ['#21 issue 21 claim lapsed: assigned to @calef, no claim comment'],
                     '')))
                rc, out, err = claimed_run(
                    [issue(22, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                           comments=[comment(None, login='calef')])], {})
                cases.append((
                    'claimed skips a non-string comment body',
                    (rc, out.splitlines(), err),
                    (0, ['#22 issue 22 claim lapsed: assigned to @calef, no claim comment'],
                     '')))
            finally:
                globals()['now'] = claim_saved_now

            settle_claim = (
                '\n\n<!-- issue-claim: claim holder=calef lane=lane/a pull=o/r#24 ready=yes -->')
            settle_claim_assigned = (
                '\n\n<!-- issue-claim: claim holder=calef lane=lane/a pull=o/r#24 '
                'assigned=yes -->')
            settle_claim_nopull = (
                '\n\n<!-- issue-claim: claim holder=calef lane=lane/a ready=yes -->')
            settle_claim_person = '\n\n<!-- issue-claim: claim holder=calef -->'
            fleet_body_local = (
                '**Lane:** `lane/a` · **Fleet:** `'
                + _load_fleet_owner().local_fleet()
                + '` · **Owner:** `opencode@host/agent` since 2026-12-30T00:00Z')
            fleet_body_other = '**Lane:** `lane/a` · **Fleet:** `elsewhere`'
            settle_now = claim_now()
            settle_old = '2026-12-19T17:00:00Z'
            settle_recent = '2026-12-19T23:00:00Z'
            settle_release_merged = (
                'Released by the pass: lane `lane/a` pull o/r#24 MERGED. '
                'The label and assignee are as the claim found them.\n\n'
                '<!-- issue-claim: release holder=calef -->')
            settle_release_closed = (
                'Released by the pass: lane `lane/a` pull o/r#24 CLOSED. '
                'The label and assignee are as the claim found them.\n\n'
                '<!-- issue-claim: release holder=calef -->')
            settle_release_nopull = (
                'Released by the pass: lane `lane/a` has no pull request after 6 hours. '
                'The label and assignee are as the claim found them.\n\n'
                '<!-- issue-claim: release holder=calef -->')

            def lane_event(number, state, merged_at):
                return {
                    '__typename': 'CrossReferencedEvent',
                    'source': {
                        'number': number, 'state': state,
                        'body': '**Lane:** `lane/a`\n\nPart of o/r#7',
                        'headRefName': 'lane/7-x', 'mergedAt': merged_at,
                        'isCrossRepository': False,
                        'repository': {'nameWithOwner': 'o/r'},
                        'author': {'__typename': 'User', 'login': 'member'}}}

            def settle_fake(states, refusals=None, calls=None, fail_remove=False):
                refusals = refusals or {}

                def fake(*args, input_text=None):
                    calls.append(args)
                    if args[:2] == ('pr', 'view'):
                        key = f'{args[4]}#{args[2]}'
                        if key not in states:
                            raise Failure('gh refused')
                        state, closed_at, body = states[key]
                        return json.dumps({'state': state, 'closedAt': closed_at,
                                           'body': body})
                    if args[:2] == ('api', 'graphql'):
                        number = int(next(a for a in args
                                          if a.startswith('number='))[7:])
                        issue_data = {
                            'blockedBy': {'nodes': []},
                            'closedByPullRequestsReferences': {'nodes': []},
                            'timelineItems': {'nodes': []},
                        }
                        issue_data.update(refusals.get(number, {}))
                        return json.dumps({'data': {'repository': {
                            'issue': issue_data}}})
                    if (fail_remove and args[:2] == ('issue', 'edit')
                            and '--remove-assignee' in args):
                        raise Failure('gh refused')
                    return ''

                return fake

            def settle_case(item, states, refusals=None, fail_remove=False):
                calls = []
                got = settle_lapsed_claim(
                    'o/r', item, labels, fleet_trust, settle_now,
                    run=settle_fake(states, refusals, calls, fail_remove))
                settle_writes = [call for call in calls if call[:1] == ('issue',)]
                return got, settle_writes, calls

            def settle_issue(claim_body, created=None):
                return issue(7, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                             comments=[comment(claim_body, login='calef',
                                               created=created)])

            cases.append((
                'pull_state returns state, closedAt and body',
                pull_state('o/r#24', lambda *args, **kwargs: json.dumps({
                    'state': 'MERGED', 'closedAt': settle_old,
                    'body': fleet_body_local})),
                ('MERGED', settle_old, fleet_body_local)))
            cases.append((
                'pull_state missing body is None',
                pull_state('o/r#24', lambda *args, **kwargs: json.dumps({
                    'state': 'OPEN', 'closedAt': None})),
                ('OPEN', None, None)))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('MERGED', settle_old, fleet_body_local)},
                refusals={7: {'timelineItems': {'nodes': [
                    lane_event(24, 'MERGED', settle_old)]}}})
            cases.append((
                'settle_lapsed_claim settles a merged lane claim with no blocker',
                (got['state'], got['refusals'], settle_writes,
                 any(call[:2] == ('issue', 'close') for call in calls),
                 got['claim']['ready'], got['claim']['assigned']),
                ('MERGED', [('o/r#24 MERGED', settle_old)],
                 [('issue', 'edit', '7', '-R', 'o/r', '--add-label', 'triaged'),
                  ('issue', 'comment', '7', '-R', 'o/r', '--body',
                   settle_release_merged),
                  ('issue', 'edit', '7', '-R', 'o/r', '--remove-assignee', 'calef')],
                 False, True, False)))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('MERGED', settle_old, fleet_body_local)},
                refusals={7: {
                    'blockedBy': {'nodes': [{'state': 'OPEN'}]},
                    'timelineItems': {'nodes': [
                        lane_event(24, 'MERGED', settle_old)]}}})
            cases.append((
                'settle_lapsed_claim settles a merged lane claim with a blockedBy refusal',
                (got['state'], got['refusals'], settle_writes,
                 any(call[:2] == ('issue', 'close') for call in calls)),
                ('MERGED', [('blockedBy', None), ('o/r#24 MERGED', settle_old)],
                 [('issue', 'edit', '7', '-R', 'o/r', '--add-label', 'triaged'),
                  ('issue', 'comment', '7', '-R', 'o/r', '--body',
                   settle_release_merged),
                  ('issue', 'edit', '7', '-R', 'o/r', '--remove-assignee', 'calef')],
                 False)))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('CLOSED', settle_old, fleet_body_local)})
            cases.append((
                'settle_lapsed_claim settles a closed lane claim',
                (got['state'], got['refusals'], settle_writes,
                 any(call[:2] == ('issue', 'close') for call in calls)),
                ('CLOSED', [],
                 [('issue', 'edit', '7', '-R', 'o/r', '--add-label', 'triaged'),
                  ('issue', 'comment', '7', '-R', 'o/r', '--body',
                   settle_release_closed),
                  ('issue', 'edit', '7', '-R', 'o/r', '--remove-assignee', 'calef')],
                 False)))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim_nopull, created=settle_old), {})
            cases.append((
                'settle_lapsed_claim settles a lane claim with no pull request',
                (got['state'], got['refusals'], settle_writes),
                (None, [],
                 [('issue', 'edit', '7', '-R', 'o/r', '--add-label', 'triaged'),
                  ('issue', 'comment', '7', '-R', 'o/r', '--body',
                   settle_release_nopull),
                  ('issue', 'edit', '7', '-R', 'o/r', '--remove-assignee', 'calef')])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim_assigned),
                {'o/r#24': ('MERGED', settle_old, fleet_body_local)})
            cases.append((
                'settle_lapsed_claim leaves an assigned claim and adds no label without ready',
                (got['claim']['assigned'], got['claim']['ready'], settle_writes),
                (True, False,
                 [('issue', 'comment', '7', '-R', 'o/r', '--body',
                   settle_release_merged)])))

            got, settle_writes, calls = settle_case(
                issue(7, '2026-12-01T00:00:00Z', '', assignees=('calef',)), {})
            cases.append((
                'settle_lapsed_claim leaves a hand assignment alone',
                (got, settle_writes), (None, [])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim_person), {})
            cases.append((
                'settle_lapsed_claim leaves a person claim alone',
                (got, settle_writes), (None, [])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('OPEN', None, fleet_body_local)})
            cases.append((
                'settle_lapsed_claim leaves an open claim pull alone',
                (got, settle_writes), (None, [])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('MERGED', settle_old, fleet_body_local)},
                refusals={7: {'timelineItems': {'nodes': [
                    lane_event(25, 'OPEN', None)]}}})
            cases.append((
                'settle_lapsed_claim leaves an open refusal line alone',
                (got, settle_writes), (None, [])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('MERGED', settle_recent, fleet_body_local)})
            cases.append((
                'settle_lapsed_claim waits for a claim pull closed an hour ago',
                (got, settle_writes), ({'pending': True}, [])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('MERGED', settle_old, fleet_body_local)},
                refusals={7: {'timelineItems': {'nodes': [
                    lane_event(24, 'MERGED', settle_recent)]}}})
            cases.append((
                'settle_lapsed_claim waits for a merged refusal line an hour ago',
                (got, settle_writes), ({'pending': True}, [])))

            got, settle_writes, calls = settle_case(
                settle_issue(settle_claim),
                {'o/r#24': ('MERGED', settle_old, fleet_body_other)})
            cases.append((
                'settle_lapsed_claim skips another fleet claim pull',
                (got, settle_writes), ({'other_fleet': True}, [])))

            closed_by_results = []
            for node in (
                    {'state': 'MERGED', 'repository': {'nameWithOwner': 'o/r'},
                     'mergedAt': settle_old},
                    {'state': 'OPEN', 'repository': {'nameWithOwner': 'o/r'},
                     'isCrossRepository': False}):
                got, settle_writes, calls = settle_case(
                    settle_issue(settle_claim),
                    {'o/r#24': ('MERGED', settle_old, fleet_body_local)},
                    refusals={7: {'closedByPullRequestsReferences': {'nodes': [node]}}})
                closed_by_results.append((got, settle_writes))
            cases.append((
                'settle_lapsed_claim leaves a closedBy refusal line alone',
                closed_by_results, [(None, []), (None, [])]))

            failing_calls = []
            failing = error_of(lambda: settle_lapsed_claim(
                'o/r', settle_issue(settle_claim), labels, fleet_trust, settle_now,
                run=settle_fake(
                    {'o/r#24': ('MERGED', settle_old, fleet_body_local)},
                    calls=failing_calls, fail_remove=True)))
            comment_index = next((index for index, call in enumerate(failing_calls)
                                  if call[:2] == ('issue', 'comment')), None)
            remove_index = next((index for index, call in enumerate(failing_calls)
                                 if call[:2] == ('issue', 'edit')
                                 and '--remove-assignee' in call), None)
            cases.append((
                'settle_lapsed_claim raises when remove-assignee fails after the comment',
                (failing,
                 comment_index is not None and remove_index is not None
                 and comment_index < remove_index),
                ('gh refused', True)))
            retry_item = issue(
                7, '2026-12-01T00:00:00Z', '', assignees=('calef',),
                comments=[comment(settle_claim, login='calef'),
                          comment(settle_release_merged, login='calef')])
            got, settle_writes, calls = settle_case(
                retry_item,
                {'o/r#24': ('MERGED', settle_old, fleet_body_local)})
            cases.append((
                'settle_lapsed_claim does not retry from a release comment',
                (got, settle_writes), (None, [])))

            def fake_paged(*args, input_text=None):
                return json.dumps(issue_pages(
                    [issue(91, '2026-12-19T00:00:00Z', all_fields),
                     issue(90, '2026-12-15T00:00:00Z', all_fields)], page_size=1))

            direct_gh = globals()['gh']
            globals()['gh'] = fake_paged
            try:
                paged_numbers = [item['number'] for item in issues('o/r')]
            finally:
                globals()['gh'] = direct_gh
            cases.append(('issues combines every page', paged_numbers, [91, 90]))

            mapped_fixture = [issue(
                92, '2026-12-19T00:00:00Z', 'body text', title='mapped',
                author={'login': 'app/github-actions', 'is_bot': True},
                comments=[comment('Triage: missing Priority.')],
                label_names=('triaged',), assignees=('calef',))]

            def fake_mapped(*args, input_text=None):
                return json.dumps(issue_pages(mapped_fixture))

            direct_gh = globals()['gh']
            globals()['gh'] = fake_mapped
            try:
                mapped_issues = issues('o/r')
            finally:
                globals()['gh'] = direct_gh
            cases.append((
                'issues maps the node fields', mapped_issues,
                [{'number': 92, 'title': 'mapped',
                  'labels': [{'name': 'triaged'}],
                  'assignees': [{'login': 'calef'}],
                  'createdAt': '2026-12-19T00:00:00Z',
                  'updatedAt': '2026-12-19T00:00:00Z',
                  'status': None,
                  'open_sub_issues': 0,
                  'sub_issue_count': 0,
                  'body': 'body text',
                  'comments': [{'author': {'login': 'member'},
                                'body': 'Triage: missing Priority.',
                                'createdAt': None,
                                'edit': {'author': {'__typename': 'User', 'login': 'member'},
                                         'lastEditedAt': None, 'editor': None}}],
                  'author': {'login': 'app/github-actions', 'is_bot': True},
                  'priority': None,
                  'closed_by': [],
                  'blockedBy': {'nodes': []},
                  'assignedAt': None}]))
            mapped_blockers = _issue_from_node({
                'number': 1,
                'blockedBy': {'nodes': [
                    {'state': 'OPEN', 'url': 'https://github.com/o/r/issues/2'},
                    {'state': 'CLOSED', 'url': 'https://github.com/o/r/issues/3'},
                    'not a node']}})
            cases.append((
                'issues map blockedBy nodes with state and url',
                mapped_blockers['blockedBy'],
                {'nodes': [{'state': 'OPEN', 'url': 'https://github.com/o/r/issues/2'},
                           {'state': 'CLOSED', 'url': 'https://github.com/o/r/issues/3'}]}))
            status_nodes = [
                ({'number': 1, 'status': {'name': 'Backlog'},
                  'subIssues': {'totalCount': 2,
                                'nodes': [{'state': 'OPEN'}, {'state': 'CLOSED'}]}},
                 ('Backlog', 1)),
                ({'number': 2, 'status': {'name': 'In Progress'},
                  'subIssues': {'totalCount': 3,
                                'nodes': [{'state': 'CLOSED'}, {'state': 'OPEN'}]}},
                 ('In Progress', 2)),
                ({'number': 3, 'status': {'name': 'Done'},
                  'subIssues': {'totalCount': 2,
                                'nodes': [{'state': 'CLOSED'}, {'state': 'CLOSED'}]}},
                 ('Done', 0)),
                ({'number': 4, 'status': {'name': None},
                  'subIssues': {'totalCount': 0, 'nodes': []}}, (None, 0)),
                ({'number': 5}, (None, 0)),
            ]
            mapped_status = [(_issue_from_node(node)['status'],
                              _issue_from_node(node)['open_sub_issues'])
                             for node, _want in status_nodes]
            cases.append((
                'issues map status and open sub-issues', mapped_status,
                [want for _node, want in status_nodes]))

            mapped_bot_fixture = [issue(
                93, '2026-12-19T00:00:00Z', 'body text',
                comments=[comment('Triage: missing Priority.',
                                  login='nife-smelter', bot=True),
                          comment('a user comment', login='member')])]

            def fake_mapped_bot(*args, input_text=None):
                return json.dumps(issue_pages(mapped_bot_fixture))

            direct_gh = globals()['gh']
            globals()['gh'] = fake_mapped_bot
            try:
                mapped_bot_issues = issues('o/r')
            finally:
                globals()['gh'] = direct_gh
            cases.append((
                'issues maps a Bot comment author to <login>[bot]',
                [entry['author'] for entry in mapped_bot_issues[0]['comments']],
                [{'login': 'nife-smelter[bot]'}, {'login': 'member'}]))

            def fake_not_json(*args, input_text=None):
                return 'not json'

            def fake_repository_none(*args, input_text=None):
                return json.dumps([{'data': {'repository': None}}])

            direct_gh = globals()['gh']
            try:
                globals()['gh'] = fake_not_json
                no_repo_error = error_of(lambda: issues('nope')) or ''
                not_json_error = error_of(lambda: issues('o/r')) or ''
                globals()['gh'] = fake_repository_none
                malformed_error = error_of(lambda: issues('o/r')) or ''
            finally:
                globals()['gh'] = direct_gh
            cases.append((
                'issues refuses a malformed read',
                ('expected <owner>/<repo>' in no_repo_error,
                 'is not JSON' in not_json_error,
                 'malformed' in malformed_error),
                (True, True, True)))

            search_text = untriaged_search_text('nifeos', settings)
            quoted_settings = {
                'labels': {'ready': ('go', 'go'), 'closed': ('nope',),
                           'ignore': ('ignore me',), 'ledger': 'ledger',
                           'holds': ('needs-bench',)},
                'trust': {'organizations': ['o']}}
            cases += [
                ('untriaged search text excludes labels, deduplicates and sorts',
                 (search_text,
                  untriaged_search_text('o', quoted_settings)),
                 ('org:nifeos is:issue is:open archived:false no:assignee '
                  '-label:"agent-ready" -label:"duplicate" -label:"invalid" '
                  '-label:"outbound-pending" -label:"outbound-sent" -label:"repo-ledger" '
                  '-label:"repo-owners" -label:"triaged" -label:"wontfix"',
                  'org:o is:issue is:open archived:false no:assignee -label:"go" '
                  '-label:"ignore me" -label:"ledger" -label:"nope"')),
                ('untriaged search text excludes archived repositories',
                 'archived:false' in search_text, True),
                ('untriaged search text keeps holds out of the exclusions',
                 ('-label:"needs-bench"' in search_text, '-label:"needs-architect"'
                  in search_text),
                 (False, False)),
            ]

            def search_node(number, repo='nifeos/r', private=False,
                            created='2026-12-01T00:00:00Z', updated='2026-12-02T00:00:00Z'):
                return {'number': number, 'createdAt': created, 'updatedAt': updated,
                        'repository': {'nameWithOwner': repo, 'isPrivate': private}}

            def search_pages(pages, count=None):
                total = sum(len(nodes) for nodes in pages) if count is None else count
                return json.dumps([{'data': {'search': {
                    'issueCount': total, 'nodes': nodes,
                    'pageInfo': {'hasNextPage': index < len(pages) - 1,
                                 'endCursor': None}}}}
                    for index, nodes in enumerate(pages)])

            search_calls = []

            def search_fake(*args, input_text=None):
                search_calls.append(args)
                text = next(arg[len('search='):] for arg in args
                            if arg.startswith('search='))
                if 'org:nifeos' in text:
                    return search_pages([
                        [search_node(2), search_node(1, private=True)],
                        [search_node(1, repo='nifeos/s')]])
                return search_pages([[]])

            searched = untriaged_search(settings, run=search_fake)
            cases += [
                ('untriaged search sends two searches and sorts the issues',
                 (len(search_calls), search_calls[0][:4],
                  'query=' + UNTRIAGED_QUERY in search_calls[0],
                  'search=' + untriaged_search_text('nifeos', settings)
                  in search_calls[0],
                  'search=' + untriaged_search_text('partsfoundry', settings)
                  in search_calls[1],
                  sorted(arg for call in search_calls for arg in call
                         if arg.startswith('search='))),
                 (2, ('api', 'graphql', '--paginate', '--slurp'), True, True, True,
                  ['search=org:nifeos is:issue is:open archived:false no:assignee '
                   '-label:"agent-ready" -label:"duplicate" -label:"invalid" '
                   '-label:"outbound-pending" -label:"outbound-sent" -label:"repo-ledger" '
                   '-label:"repo-owners" -label:"triaged" -label:"wontfix"',
                   'search=org:partsfoundry is:issue is:open archived:false no:assignee '
                   '-label:"agent-ready" -label:"duplicate" -label:"invalid" '
                   '-label:"outbound-pending" -label:"outbound-sent" -label:"repo-ledger" '
                   '-label:"repo-owners" -label:"triaged" -label:"wontfix"'])),
                ('untriaged search returns the issues in repository and number order',
                 [(item['repository'], item['number'], item['private'])
                  for item in searched],
                 [('nifeos/r', 1, True), ('nifeos/r', 2, False),
                  ('nifeos/s', 1, False)]),
            ]

            search_refusals = [
                ('not JSON', 'not json', 'not JSON'),
                ('not a list', '{}', 'malformed'),
                ('page without data', json.dumps([{}]), 'malformed'),
                ('missing search', json.dumps([{'data': {}}]), 'malformed'),
                ('non-integer issueCount',
                 json.dumps([{'data': {'search': {
                     'issueCount': '1', 'nodes': []}}}]), 'malformed'),
                ('over 1000',
                 search_pages([[]], count=1001), 'more open issues'),
                ('nodes not a list',
                 json.dumps([{'data': {'search': {
                     'issueCount': 0, 'nodes': 'x'}}}]), 'malformed'),
                ('node not an object', search_pages([[1]]), 'malformed'),
                ('node missing repository', search_pages([[
                    {'number': 1, 'createdAt': '2026-12-01T00:00:00Z',
                     'updatedAt': '2026-12-02T00:00:00Z'}]]), 'malformed'),
                ('incomplete', search_pages([[search_node(1)]], count=2), 'incomplete'),
            ]
            search_errors = []
            for label, reply, word in search_refusals:
                error = error_of(lambda reply=reply: untriaged_search(
                    settings, run=lambda *a, input_text=None, reply=reply: reply))
                search_errors.append((label, error is not None and word in error))
            cases.append(('untriaged search refuses malformed, over-limit and incomplete reads',
                          search_errors, [(label, True)
                                          for label, _reply, _word in search_refusals]))

            def inbox_direct(fixture, inbox_settings=None, **options):
                fake, recorded = fake_inbox(fixture)
                saved = globals()['gh']
                globals()['gh'] = fake
                out = io.StringIO()
                try:
                    with contextlib.redirect_stdout(out):
                        rc = inbox('o/r', settings if inbox_settings is None else inbox_settings,
                                   **options)
                finally:
                    globals()['gh'] = saved
                return rc, out.getvalue().splitlines(), recorded

            fixture_no_comment = [
                issue(60, '2026-12-18T00:00:00Z', all_fields),
                issue(61, '2026-12-19T00:00:00Z', half_fields),
            ]
            result = {}
            rc, lines, recorded = inbox_direct(fixture_no_comment, comment=False,
                                               result=result)
            cases += [
                ('inbox comment=False labels complete, prints missing and posts no comment',
                 (rc, called(recorded, 'issue', 'edit', '60', '-R', 'o/r',
                             '--add-label', 'triaged'),
                  [call for call in recorded if call[:2] == ('issue', 'comment')],
                  lines),
                 (0, True, [], ['#60 triaged: triaged', '#60 no priority',
                                '#61 missing: Acceptance',
                                'inbox: triaged 1, missing 1, untriaged remaining 1'])),
                ('inbox comment=False fills result',
                 (result.get('triaged'), result.get('missing'), result.get('stopped'),
                  [item['number'] for item in result.get('issues', [])]),
                 (1, 1, False, [60, 61])),
            ]
            low_budget = dict(settings, triage=dict(settings['triage'], budget=1))
            result = {}
            rc, lines, recorded = inbox_direct(
                [issue(62, '2026-12-18T00:00:00Z', all_fields),
                 issue(63, '2026-12-19T00:00:00Z', all_fields)],
                inbox_settings=low_budget, comment=False, result=result)
            cases.append((
                'inbox comment=False stops at the budget with more left',
                (called(recorded, 'issue', 'edit', '63', '-R', 'o/r',
                        '--add-label', 'triaged'),
                 result.get('triaged'), result.get('stopped'),
                 len(result.get('issues', []))),
                (False, 1, True, 2)))

            older_incomplete = [issue(number, f'2026-12-{10 + number:02d}T00:00:00Z',
                                      half_fields)
                                for number in range(1, 11)]
            fixture_complete_last = older_incomplete + [
                issue(11, '2026-12-29T00:00:00Z', all_fields)]
            result = {}
            rc, lines, recorded = inbox_direct(fixture_complete_last, comment=False,
                                               result=result)
            cases += [
                ('inbox comment=False labels a newer complete issue past ten older missing '
                 'ones in one call',
                 (rc, called(recorded, 'issue', 'edit', '11', '-R', 'o/r',
                             '--add-label', 'triaged'),
                  [call for call in recorded if call[:2] == ('issue', 'comment')],
                  result.get('triaged'), result.get('stopped')),
                 (0, True, [], 1, False)),
            ]

            fixture_comment = [issue(64, '2026-12-18T00:00:00Z', half_fields)]
            rc, lines, recorded = inbox_direct(fixture_comment, trusted=fleet_trust)
            cases += [
                ('inbox default comment=True posts the missing comment with a given trusted',
                 (rc, called(recorded, 'issue', 'comment', '64', '-R', 'o/r', '--body',
                             'Triage: missing Acceptance.'),
                  [call for call in recorded if call[:2] == ('api', '--paginate')],
                  lines),
                 (0, True, [],
                  ['#64 missing: Acceptance',
                   'inbox: triaged 0, missing 1, untriaged remaining 1'])),
            ]

            failing_numbers.add(65)
            result = {}
            rc, lines, recorded = inbox_direct(
                [issue(65, '2026-12-18T00:00:00Z', all_fields,
                       author={'login': 'stranger'})], comment=False, result=result)
            failing_numbers.discard(65)
            cases.append((
                'inbox result unread names an issue whose acceptance read failed',
                (rc, result.get('unread'), result.get('triaged'), lines),
                (0, [65], 0, ['#65 untrusted intake',
                              'inbox: triaged 0, missing 0, untriaged remaining 1'])))
            accepted_numbers.add(66)
            result = {}
            rc, lines, recorded = inbox_direct(
                [issue(66, '2026-12-18T00:00:00Z', all_fields,
                       author={'login': 'stranger'})], comment=False, result=result)
            accepted_numbers.discard(66)
            cases.append((
                'inbox result unread is empty when the acceptance read succeeds',
                (rc, result.get('unread'), result.get('triaged'),
                 called(recorded, 'issue', 'edit', '66', '-R', 'o/r',
                        '--add-label', 'triaged')),
                (0, [], 1, True)))

            budget_one = write('budget-one.toml', '[triage]\nbudget = 1\n')
            fixture_b = [
                issue(35, '2026-12-18T00:00:00Z', all_fields),
                issue(36, '2026-12-19T00:00:00Z', all_fields),
            ]
            fake, recorded = fake_inbox(fixture_b)
            rc, out, _ = run_main(['inbox', 'o/r'], fake, budget_one)
            cases.append(
                ('inbox budget stops at configured number',
                 (called(recorded, 'issue', 'edit', '35', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  [call for call in recorded if call[2:3] == ('36',)
                   and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
                  out.splitlines()),
                 (True, [], ['#35 triaged: triaged', '#35 no priority',
                             'inbox: triaged 1, missing 0, untriaged remaining 1'])))

            fixture_paged_inbox = [
                issue(91, '2026-12-19T00:00:00Z', all_fields),
                issue(90, '2026-12-15T00:00:00Z', all_fields),
            ]
            fake, recorded = fake_inbox(fixture_paged_inbox, page_size=1)
            rc, out, _ = run_main(['inbox', 'o/r'], fake, budget_one)
            cases.append(
                ('inbox reads an old issue past the first page',
                 (called(recorded, 'issue', 'edit', '90', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  [call for call in recorded if call[2:3] == ('91',)
                   and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
                  out.splitlines()),
                 (True, [], ['#90 triaged: triaged', '#90 no priority',
                             'inbox: triaged 1, missing 0, untriaged remaining 1'])))

            fixture_c = [
                issue(50, '2026-12-18T00:00:00Z', half_fields,
                      comments=[comment('Triage: missing Priority.')]),
                issue(51, '2026-12-19T00:00:00Z', all_fields),
            ]
            fake, recorded = fake_inbox(fixture_c)
            rc, out, _ = run_main(['inbox', 'o/r'], fake, budget_one)
            cases.append(
                ('inbox commented issue is skipped',
                 ([call for call in recorded if call[:3] == ('issue', 'comment', '50')],
                  called(recorded, 'issue', 'edit', '51', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  out.splitlines()),
                 ([], True, ['#51 triaged: triaged', '#51 no priority',
                             'inbox: triaged 1, missing 0, untriaged remaining 1'])))

            budget_two = write('budget-two.toml', '[triage]\nbudget = 2\n')
            fixture_d = [
                issue(45, '2026-12-16T00:00:00Z', all_fields,
                      author={'login': 'outsider'}),
                issue(46, '2026-12-17T00:00:00Z', all_fields),
                issue(47, '2026-12-18T00:00:00Z', half_fields,
                      comments=[comment('Triage: missing Acceptance.', login='outsider')]),
            ]
            fake, recorded = fake_inbox(fixture_d)
            rc, out, _ = run_main(['inbox', 'o/r'], fake, budget_two)
            cases += [
                ('inbox untrusted author is not labelled',
                 ([call for call in recorded if call[2:3] == ('45',)
                   and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
                  '#45 untrusted intake' in out.splitlines()),
                 ([], True)),
                ('inbox untrusted author does not use budget',
                 (called(recorded, 'issue', 'edit', '46', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  called(recorded, 'issue', 'comment', '47', '-R', 'o/r', '--body',
                         'Triage: missing Acceptance.'),
                  out.splitlines()),
                 (True, True, ['#45 untrusted intake', '#46 triaged: triaged',
                               '#46 no priority', '#47 missing: Acceptance',
                               'inbox: triaged 1, missing 1, untriaged remaining 2'])),
                ('inbox untrusted triage comment is ignored',
                 called(recorded, 'issue', 'comment', '47', '-R', 'o/r', '--body',
                        'Triage: missing Acceptance.'),
                 True),
            ]

            fixture_u = [
                issue(97, '2026-12-19T00:00:00Z', all_fields,
                      author={'login': 'stranger'},
                      label_names=('intake-accepted', 'intake-untrusted')),
            ]
            accepted_numbers.add(97)
            fake, recorded = fake_inbox(fixture_u)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox accepts an outside issue by verdict despite untrusted-intake label',
                 (called(recorded, 'issue', 'edit', '97', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  [line for line in out.splitlines() if 'untrusted intake' in line],
                  '#97 triaged: triaged' in out.splitlines()),
                 (True, [], True)))
            accepted_numbers.clear()

            fixture_w = [
                issue(98, '2026-12-19T00:00:00Z', all_fields,
                      author={'login': 'stranger'}, label_names=('intake-accepted',)),
            ]
            fake, recorded = fake_inbox(fixture_w)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox refuses an outside issue with accepted label when the verdict refuses',
                 ([call for call in recorded
                   if call[2:3] == ('98',)
                   and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
                  out.splitlines()),
                 ([], ['#98 untrusted intake',
                       'inbox: triaged 0, missing 0, untriaged remaining 1'])))

            projections.clear()
            outside = issue(99, '2026-12-19T00:00:00Z', all_fields,
                            author={'login': 'stranger'},
                            label_names=('intake-accepted',))
            fake, recorded = fake_inbox([outside])
            projection_trust = trust.load_trust(settings, run=fake)
            outside_accepted = issue_accepted('o/r', outside, projection_trust)
            bot_login = author_login({'login': 'app/github-actions', 'is_bot': True})
            cases.append(
                ('triage passes the exact trust projection',
                 (outside_accepted, projections[:], bot_login),
                 (False,
                  [{'number': 99, 'author': 'stranger', 'author_type': 'User',
                    'labels': ['intake-accepted'], 'pull_request': False}],
                  'github-actions[bot]')))

            fixture_x = [
                issue(101, '2026-12-19T00:00:00Z', all_fields,
                      author={'login': 'stranger'}, label_names=('intake-accepted',)),
            ]
            failing_numbers.add(101)
            fake, recorded = fake_inbox(fixture_x)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('triage withholds on an acceptance failure',
                 ([call for call in recorded
                   if call[2:3] == ('101',)
                   and call[:2] in (('issue', 'edit'), ('issue', 'comment'))],
                  '#101 untrusted intake' in out.splitlines()),
                 ([], True)))
            failing_numbers.clear()

            fixture_e = [
                issue(52, '2026-12-19T00:00:00Z', all_fields,
                      comments=[comment('Triage: missing Priority.')]),
            ]
            fake, recorded = fake_inbox(fixture_e)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox commented complete issue is labelled',
                 (called(recorded, 'issue', 'edit', '52', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  [call for call in recorded if call[:3] == ('issue', 'comment', '52')],
                  out.splitlines()),
                 (True, [], ['#52 triaged: triaged', '#52 no priority',
                             'inbox: triaged 1, missing 0, untriaged remaining 0'])))

            escaped_prefix = ('Severity: {severity}\n'
                              'Origin: nifeos/agent_workflow#1 (merge abc1234); '
                              'senior: Claude Opus 5.5\n'
                              'Should have caught: code-review\n'
                              '**Customer:** a user\n**Driver:** the scheduler\n**Scope:** triage\n'
                              '**Acceptance:** the label\n**Dependencies:** none\n')
            for severity in ('high', 'medium', 'low'):
                body = escaped_prefix.format(severity=severity)
                item = issue(70, '2026-12-19T00:00:00Z', body,
                             label_names=('escaped-defect',))
                cases.append(
                    (f'escaped defect with no field takes its first level from {severity} severity',
                     (priority_for(item), initial_priority(item),
                      missing_fields(body, names(item))),
                     (None, 'urgent' if severity == 'high' else severity, [])))
            lower = escaped_prefix.format(severity='high') + '**Priority:** low\n'
            lower_issue = issue(71, '2026-12-19T00:00:00Z', lower,
                                label_names=('escaped-defect',))
            higher = escaped_prefix.format(severity='low') + '**Priority:** high\n'
            higher_issue = issue(72, '2026-12-19T00:00:00Z', higher,
                                 label_names=('escaped-defect',))
            no_priority = escaped_prefix.format(severity='high')
            plain_issue = issue(73, '2026-12-19T00:00:00Z', no_priority)
            plain_low = issue(74, '2026-12-19T00:00:00Z',
                              escaped_prefix.format(severity='high') + '**Priority:** low\n')
            lowered_issue = issue(75, '2026-12-19T00:00:00Z',
                                  escaped_prefix.format(severity='high'), priority='low',
                                  label_names=('escaped-defect',))
            medium_issue = issue(76, '2026-12-19T00:00:00Z',
                                 escaped_prefix.format(severity='high'), priority='medium',
                                 label_names=('escaped-defect',))
            cases += [
                ('a body Priority line gives no level',
                 (priority_for(lower_issue), priority_for(higher_issue),
                  initial_priority(lower_issue)),
                 (None, None, 'urgent')),
                ('non-defect issue is left as it is',
                 (priority_for(plain_issue), initial_priority(plain_issue),
                  'Priority' in missing_fields(no_priority, ())),
                 (None, None, False)),
                ('non-defect body Priority line gives no level', priority_for(plain_low), None),
                ('an escaped defect lowered by hand stays lowered',
                 (priority_for(lowered_issue), initial_priority(lowered_issue),
                  priority_for(medium_issue)),
                 ('low', 'urgent', 'medium')),
                ('initial_priority is None for an escaped defect without Severity and a non-defect',
                 (initial_priority(issue(77, '2026-12-19T00:00:00Z',
                                         'Customer: a user\n', label_names=('escaped-defect',))),
                  initial_priority(issue(78, '2026-12-19T00:00:00Z',
                                         'Severity: high\nCustomer: a user\n'))),
                 (None, None)),
            ]
            def single(field, option):
                return {'name': option, 'field': {'name': field}}

            def read_level(*values):
                return _issue_from_node(
                    {'number': 1, 'issueFieldValues': {'nodes': list(values)}})['priority']

            cases.append((
                'the native Priority field is read, and no other',
                (read_level(single('Priority', 'High')),
                 read_level(single('Effort', 'Low'), single('Priority', 'High')),
                 read_level(single('Effort', 'Low')),
                 read_level(), read_level({}),
                 _issue_from_node({'number': 1})['priority'],
                 read_level(single('Priority', 'Someday'))),
                ('high', 'high', None, None, None, None, None)))

            def level(body, field=None, label_names=()):
                return priority_for(issue(75, '2026-12-19T00:00:00Z', body,
                                          label_names=label_names, priority=field))

            cases.append((
                'the body line gives no level, and the field wins when set',
                (level('**Priority:** low\n'), level('**Priority:** low\n', 'high'),
                 level('**Priority:** high\n', 'medium')),
                (None, 'high', 'medium')))
            cases.append((
                'escaped defect field below its Severity is kept',
                (level('Severity: medium\n', 'low', ('escaped-defect',)),
                 level('Severity: low\n', 'urgent', ('escaped-defect',))),
                ('low', 'urgent')))
            soon = 'Severity: high\n**Priority:** soon\n'
            cases.append((
                'a stated Priority that is not a word is None unless the field is set',
                (level(soon, None, ('escaped-defect',)),
                 level(soon, 'urgent', ('escaped-defect',))),
                (None, 'urgent')))

            five_fields_body = all_fields.replace('**Priority:** high\n', '')
            text_only_issue = issue(130, '2026-12-19T00:00:00Z', all_fields)
            fake, recorded = fake_inbox([text_only_issue])
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'an issue with a level only in its text has none, and inbox prints no priority',
                (priority_for(text_only_issue), missing_fields(five_fields_body),
                 [w for w in writes(recorded) if w[0] == 'field'],
                 called(recorded, 'issue', 'edit', '130', '-R', 'o/r',
                        '--add-label', 'triaged'),
                 out.splitlines()),
                (None, [], [], True,
                 ['#130 triaged: triaged', '#130 no priority',
                  'inbox: triaged 1, missing 0, untriaged remaining 0'])))

            def hand(value, body='', priority=None, labels=(), comments=()):
                return hand_set(issue(131, '2026-12-19T00:00:00Z', body, priority=priority,
                                      label_names=labels, comments=list(comments)),
                                value, fleet_trust)

            cases += [
                ('hand_set: a set field with no record is set by hand unless it equals '
                 'initial_priority',
                 (hand('high', five_fields_body, 'high'),
                  hand('urgent', 'Severity: high\n', None, ('escaped-defect',)),
                  hand('low', 'Severity: high\n', 'low', ('escaped-defect',)),
                  hand('low', 'Severity: high\n', 'low', ('escaped-defect',),
                       [comment('Priority set to low: earlier')])),
                 (True, False, True, False)),
                ('hand_set: value None is not set by hand', hand(None), False),
            ]

            no_line = all_fields.replace('**Priority:** high\n', '')
            fake, recorded = fake_inbox(
                [issue(76, '2026-12-19T00:00:00Z', no_line, priority='high')])
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'inbox: a set field is not a missing Priority', out.splitlines(),
                ['#76 triaged: triaged',
                 'inbox: triaged 1, missing 0, untriaged remaining 0']))
            fake, recorded = fake_inbox(
                [issue(76, '2026-12-19T00:00:00Z', no_line, priority='high')])
            rc, out, _ = run_main(['missing', 'o/r'], fake)
            cases.append(('missing: a set field is not a missing Priority', (rc, out), (0, '')))

            fixture_p = [
                issue(80, '2026-12-19T00:00:00Z', no_priority,
                      label_names=('escaped-defect',)),
            ]
            fake, recorded = fake_inbox(fixture_p)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox labels an escaped defect with no Priority',
                 (called(recorded, 'issue', 'edit', '80', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  [call for call in recorded if call[:3] == ('issue', 'comment', '80')],
                  out.splitlines()),
                 (True, [], ['#80 triaged: triaged',
                             'inbox: triaged 1, missing 0, untriaged remaining 0'])))

            done = ['#{} triaged: triaged',
                    'inbox: triaged 1, missing 0, untriaged remaining 0']

            def done_lines(number, *before):
                return [*before, done[0].format(number), done[1]]

            def triage(number, body, priority=None, label_names=(), author=None,
                       timelines=None, **native):
                """One `inbox` run over one issue: its mutations, its comments' texts, its output,
                whether it was labelled, and its calls."""
                fake, recorded = fake_inbox(
                    [issue(number, '2026-12-19T00:00:00Z', body, priority=priority,
                           label_names=label_names, author=author)],
                    timelines=timelines, **native)
                rc, out, _ = run_main(['inbox', 'o/r'], fake)
                return (writes(recorded),
                        [call[-1] for call in recorded if call[:2] == ('issue', 'comment')],
                        out.splitlines(),
                        called(recorded, 'issue', 'edit', str(number), '-R', 'o/r',
                               '--add-label', 'triaged'),
                        recorded)

            def priority_write(level):
                return ('field', 'F_priority', f'F_priority_{level}')

            def field_writes(found):
                return [write for write in found if write[0] == 'field']

            def type_writes(found):
                return [write for write in found if write[0] == 'type']

            def red_event(event='labeled', login='member', kind='User',
                          created='2026-12-19T01:00:00Z'):
                return {'event': event, 'created_at': created, 'label': 'main-red',
                        'actor': {'login': login, 'type': kind}, 'app': False}

            low_fields = all_fields.replace('**Priority:** high', '**Priority:** low')
            defect = ('escaped-defect',)

            def severe(severity, stated=None):
                body = escaped_prefix.format(severity=severity)
                return body if stated is None else body + f'**Priority:** {stated}\n'

            cases.append((
                'a set field is not written over by the body Priority line or by inbox',
                (field_writes(triage(119, '**Priority:** high\n' + five_fields_body,
                                     priority='medium')[0]),
                 field_writes(triage(120, low_fields, priority='urgent')[0])),
                ([], [])))

            found, comments, out, labelled, recorded = triage(
                132, severe('high'), priority='low', label_names=defect)
            cases.append((
                'an escaped defect lowered by hand stays lowered in inbox, with no raise comment',
                (field_writes(found), comments, labelled, out),
                ([], [], True, done_lines(132))))

            form_body_text = form_body(elements, form_values)
            cases.append((
                'a Work form body has no Priority level and is complete',
                (missing_fields(form_body_text), '### Priority' in form_body_text,
                 '**Priority:**' in form_body_text),
                ([], False, False)))
            form_issue = issue(133, '2026-12-19T00:00:00Z', form_body_text, priority='medium')
            fake, recorded = fake_inbox([form_issue])
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'a Work form body plus the native field is labelled without a field write',
                (missing_fields(form_body_text), [w for w in writes(recorded) if w[0] == 'field'],
                 called(recorded, 'issue', 'edit', '133', '-R', 'o/r',
                        '--add-label', 'triaged'),
                 out.splitlines()),
                ([], [], True,
                 ['#133 triaged: triaged',
                  'inbox: triaged 1, missing 0, untriaged remaining 0'])))

            escaped_form_text = form_body(escaped_elements, escaped_values)
            escaped_issue = issue(134, '2026-12-19T00:00:00Z', escaped_form_text,
                                  label_names=('escaped-defect',))
            fake, recorded = fake_inbox([escaped_issue])
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'an escaped-defect form body with Severity high and no field is complete '
                'and inbox derives its first level',
                (missing_fields(escaped_form_text, ('escaped-defect',)),
                 [w for w in writes(recorded) if w[0] == 'field'],
                 [w for w in writes(recorded) if w[0] == 'type'],
                 [call for call in recorded if call[:3] == ('issue', 'comment', '134')],
                 out.splitlines()),
                ([], [priority_write('Urgent')], [('type', 'T_Bug')], [],
                 done_lines(134))))

            skill_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..',
                                      '..', 'skills', 'writing', 'SKILL.md')
            with open(skill_path, encoding='utf-8') as handle:
                skill_text = ' '.join(handle.read().split())
            cases.append((
                'a cleanup list body is the Work form fields and the skill sets its '
                'Priority field with set-priority',
                (missing_fields(form_body_text), '### Priority' in form_body_text,
                 "open it with the Work form's fields and set its native Priority field "
                 'to `low` with `triage.py set-priority` in the same step' in skill_text),
                ([], False, True)))

            cases.append((
                'a set field is not written over by the body word',
                field_writes(triage(120, low_fields, priority='urgent')[0]), []))
            cases.append((
                'the fresh read wins over the list',
                field_writes(triage(
                    121, low_fields,
                    values=[{'name': 'High', 'field': {'name': 'Priority'}}])[0]), []))
            cases.append((
                'an option outside the levels is not written over',
                field_writes(triage(
                    122, low_fields,
                    values=[{'name': 'Someday', 'field': {'name': 'Priority'}}])[0]), []))
            got = [triage(123, severe('high'), label_names=defect),
                   triage(123, severe('high'), priority='high', label_names=defect),
                   triage(123, severe('high', 'high'), label_names=defect),
                   triage(123, severe('medium'), priority='low', label_names=defect),
                   triage(123, severe('medium'), label_names=defect),
                   triage(123, severe('low'), label_names=defect)]
            cases.append((
                'Severity derives the first level when the field is unset and never raises a set field',
                [(field_writes(found), comments) for found, comments, *_ in got],
                [([priority_write('Urgent')], []), ([], []),
                 ([priority_write('Urgent')], []), ([], []),
                 ([priority_write('Medium')], []),
                 ([priority_write('Low')], [])]))

            accepted_numbers.add(110)
            found, comments, out, labelled, recorded = triage(
                110, severe('high'), priority='low', author={'login': 'stranger'},
                label_names=('intake-accepted', 'escaped-defect'))
            cases.append((
                'a set field of an accepted outside escaped defect is left alone, with no body edit',
                (field_writes(found), comments, any('--body-file' in c for c in recorded),
                 out, labelled),
                ([], [], False, done_lines(110), True)))
            accepted_numbers.clear()

            cases.append((
                'an escaped defect gets type Bug, another Task, and a set type is kept',
                [type_writes(triage(124, severe('low'), label_names=defect)[0]),
                 type_writes(triage(124, all_fields)[0]),
                 type_writes(triage(124, all_fields, kind='Feature')[0])],
                [[('type', 'T_Bug')], [('type', 'T_Task')], []]))

            def left_alone(**native):
                found, comments, out, labelled, _ = triage(125, all_fields, **native)
                return found, comments, out, labelled

            quiet = ([], ['#125 triaged: triaged', '#125 no priority',
                           'inbox: triaged 1, missing 0, untriaged remaining 0'], True)
            cases.append((
                'an organization without the field, the option or the type is left as it is',
                [left_alone(owner=organization(fields=[{}, effort_field])),
                 left_alone(owner=organization(fields=[{}, effort_field, single_field(
                     'F_priority', 'Priority', ('Low',))])),
                 left_alone(owner=organization(types=issue_types[2:])),
                 left_alone(owner={})],
                [([('type', 'T_Task')], *quiet), ([('type', 'T_Task')], *quiet),
                 ([], *quiet), ([], *quiet)]))
            cases.append((
                'a type that is not enabled is not written',
                left_alone(owner=organization(types=[
                    {'id': 'T_Task', 'name': 'Task', 'isEnabled': False}])),
                ([], *quiet)))
            cases.append((
                'a field named priority is not the field Priority',
                field_writes(triage(
                    126, low_fields,
                    owner=organization(fields=[{}, effort_field, single_field(
                        'F_priority', 'priority', ('Urgent', 'High', 'Medium', 'Low'))]),
                    values=[{'name': 'Urgent', 'field': {'name': 'priority'}}])[0]), []))

            def refused(step, **given):
                found, comments, out, labelled, _ = triage(
                    127, severe('medium'), label_names=defect,
                    fail={step: 'gh: refused\nmore'}, **given)
                return found, comments, out, labelled

            attempted = [priority_write('Medium'), ('type', 'T_Bug')]
            cases.append((
                'a refused field or type write prints its line and the issue is labelled',
                [refused('field'), refused('type')],
                [(attempted, [],
                  done_lines(127, '#127 native field not written: gh: refused'), True),
                 (attempted, [],
                  done_lines(127, '#127 native type not written: gh: refused'), True)]))

            def unread(**native):
                found, comments, out, labelled, _ = triage(128, all_fields, **native)
                return found, comments, out, labelled

            def unwritten(reason):
                return ([], [], [f'#128 native field not written: {reason}',
                                 '#128 triaged: triaged', '#128 no priority',
                                 'inbox: triaged 1, missing 0, untriaged remaining 0'],
                        True)

            cases.append((
                'a login that cannot set fields writes nothing and says so',
                unread(can_set=False), unwritten('viewerCanSetFields is false')))
            def with_field_values(*given):
                """An answer whose issue has `issueFieldValues` as given, or no such key."""
                answer = native_answer({'number': 128}, values=[])
                found = answer['data']['repository']['issue']
                del found['issueFieldValues']
                if given:
                    found['issueFieldValues'] = given[0]
                return json.dumps(answer)

            cases.append((
                'a failed or malformed read writes nothing and says so',
                [unread(fail={'read': 'gh: refused\nmore'}), unread(raw='not json'),
                 unread(raw=json.dumps({'data': {'repository': None}})),
                 unread(raw=json.dumps({'data': {'repository': {'owner': {}}}})),
                 unread(owner={'issueFields': {'nodes': 'x'}}),
                 unread(values=['x']),
                 unread(raw=with_field_values(None)), unread(raw=with_field_values()),
                 unread(raw=with_field_values({'nodes': None})),
                 unread(raw=with_field_values({'nodes': [None]}))],
                [unwritten('gh: refused'), unwritten('the answer is not JSON')]
                + [unwritten('the answer is malformed')] * 8))
            cases.append((
                'a named value with a null or absent field is malformed, and {} is skipped',
                [unread(values=[{'name': 'High', 'field': None}]),
                 unread(values=[{'name': 'High'}]), unread(values=[{}])],
                [unwritten('the answer is malformed')] * 2
                + [([('type', 'T_Task')], [], ['#128 triaged: triaged', '#128 no priority',
                                               'inbox: triaged 1, missing 0, '
                                               'untriaged remaining 0'], True)]))

            recorded = triage(129, severe('medium'), priority='low', label_names=defect)[4]
            native_calls = [c for c in recorded if 'query=' + NATIVE_QUERY in c]
            cases.append((
                'the native query stays on the login token',
                [gh_reads.moves(list(c)) for c in native_calls], [False]))
            writing = [c for c in recorded
                       if c[:2] in (('issue', 'edit'), ('issue', 'comment'), ('label', 'create'))
                       or 'query=' + SET_PRIORITY_MUTATION in c
                       or 'query=' + SET_TYPE_MUTATION in c]
            cases.append((
                'the label is the last write',
                (len(writing), writing[-1]),
                (3, ('issue', 'edit', '129', '-R', 'o/r', '--add-label', 'triaged'))))

            def fake_migrate(fixture, states=None, later=None, refuse=None, **native):
                """A stand-in that keeps each issue's field and type and applies the mutations.

                `states` maps a number to its first field and type, `later` to what a person sets
                before its second read, and `refuse` is `(number, step)`, refused once."""
                states = states or {}
                kept = {i['number']: {'value': None, 'type': None,
                                      **states.get(i['number'], {})} for i in fixture}
                events, reads, refusals = [], [], [refuse]

                def fake(*args, input_text=None):
                    if args[:2] == ('api', '--paginate'):
                        return 'calef\nmember\n'
                    given = dict(a.split('=', 1) for a in args if '=' in a)
                    if 'query=' + ISSUES_QUERY in args:
                        events.append(('list',))
                        return json.dumps(issue_pages(fixture))
                    if 'query=' + NATIVE_QUERY in args:
                        number = int(given['number'])
                        reads.append(number)
                        if reads.count(number) == 2:
                            kept[number].update((later or {}).get(number, {}))
                        state = kept[number]
                        values = [] if state['value'] is None else [
                            {'name': state['value'], 'field': {'name': 'Priority'}}]
                        return json.dumps(native_answer({'number': number}, values=values,
                                                        kind=state['type'], **native))
                    number = int(given['issue'][2:])
                    step = 'field' if 'query=' + SET_PRIORITY_MUTATION in args else 'type'
                    if (number, step) in refusals:
                        refusals.remove((number, step))
                        raise Failure('gh: refused')
                    value = (given['option'] if step == 'field' else given['type']).split('_')[-1]
                    kept[number]['value' if step == 'field' else 'type'] = value
                    events.append((step, number, value))
                    return ''
                return fake, events, reads

            def migrate_run(flags, stand_in):
                fake, events, reads = stand_in
                del events[:], reads[:]
                real_sleep = time.sleep
                time.sleep = lambda seconds: events.append(('sleep', seconds))
                try:
                    rc, out, err = run_main(['migrate', 'o/r', *flags], fake)
                finally:
                    time.sleep = real_sleep
                return rc, out.splitlines(), err

            def sent(stand_in):
                return [e for e in stand_in[1] if e[0] in ('field', 'type')]

            def old(number, priority_line='medium', label_names=('triaged',), **given):
                body = all_fields.replace('**Priority:** high',
                                          f'**Priority:** {priority_line}')
                return issue(number, '2026-12-19T00:00:00Z', given.pop('body', body),
                             label_names=label_names, **given)

            def summary(triaged, write, already=0, untrusted=0, none=0, urgent=0, high=0,
                        medium=0, low=0, bug=0, task=0, dry=False):
                head, done = (('migrate --dry-run', 'to write') if dry
                              else ('migrate', 'written'))
                return (f'{head}: {triaged} triaged, {write} {done}, {already} set already, '
                        f'{untrusted} untrusted, {none} with no priority; Priority: urgent '
                        f'{urgent}, high {high}, medium {medium}, low {low}; type: Bug {bug}, '
                        f'Task {task}')

            usage_stand_in = fake_migrate([old(1)])
            got = []
            for argv in (['migrate', 'o/r'],
                         ['migrate', 'o/r', '--dry-run', '--write', '1'],
                         ['migrate', 'o/r', '--write'], ['migrate', 'o/r', '--write', '0'],
                         ['migrate', 'o/r', '--write', 'two'], ['inbox', 'o/r', '--write', '1'],
                         ['list', 'o/r', '--write', '1'], ['migrate', 'o/r', '4', '--dry-run'],
                         ['migrate', 'o/r', '--dry-run', '--label', 'blocked']):
                calls_made = []

                def counting(*args, input_text=None):
                    calls_made.append(args)
                    return usage_stand_in[0](*args)

                rc, out, _ = run_main(argv, counting)
                got.append((rc, out, calls_made))
            cases.append(('migrate: bad usage exits 2 and calls nothing', got,
                          [(2, '', [])] * 9))

            two = fake_migrate([old(1), old(2)])
            cases.append((
                'migrate: a count that differs writes nothing',
                [(migrate_run(['--write', count], two), sent(two)) for count in ('3', '1')],
                [((1, [], f'triage.py: 2 issues to write, not {count}: run --dry-run again\n'),
                  []) for count in ('3', '1')]))

            plain = fake_migrate([old(1, body=severe('medium'),
                                      label_names=('triaged', *defect))])
            cases.append((
                'migrate: the field and then the type are sent, with a wait after each',
                (migrate_run(['--write', '1'], plain), plain[1][1:]),
                ((0, ['#1 Priority medium, type Bug',
                      summary(1, 1, medium=1, bug=1)], ''),
                 [('field', 1, 'Medium'), ('sleep', 1), ('type', 1, 'Bug'), ('sleep', 1)])))

            late = fake_migrate([old(1)], later={1: {'value': 'High'}})
            cases.append((
                'migrate: a field set after the plan is not written over',
                (migrate_run(['--write', '1'], late), sent(late)),
                ((0, ['#1 type Task', summary(1, 1, task=1)], ''), [('type', 1, 'Task')])))

            late = fake_migrate(
                [old(1), old(2, 'soon')],
                later={1: {'value': 'High', 'type': 'Bug'}, 2: {'type': 'Task'}})
            cases.append((
                'migrate: nothing left at the second read is set already or no priority',
                (migrate_run(['--write', '2'], late), sent(late)),
                ((0, ['#1 set already', '#2 no priority',
                      summary(2, 0, already=1, none=1)], ''), [])))

            keeping = fake_migrate([old(1, 'high'), old(2)],
                                   states={1: {'value': 'Low', 'type': 'Feature'}})
            cases.append((
                'migrate: a set field and a set type are kept',
                (migrate_run(['--write', '1'], keeping)[0], sent(keeping)),
                (0, [('type', 2, 'Task')])))

            defects = fake_migrate(
                [old(1, body=severe('high'), label_names=('triaged', *defect)),
                 old(2, body=severe('high'), label_names=('triaged', *defect)),
                 old(3, body=severe('low'), label_names=('triaged', *defect))],
                states={2: {'value': 'Low'}})
            cases.append((
                'migrate: an escaped defect gets its first level from Severity and Bug, '
                'and a set low field is left',
                (migrate_run(['--write', '3'], defects)[0], sent(defects)),
                (0, [('field', 1, 'Urgent'), ('type', 1, 'Bug'), ('type', 2, 'Bug'),
                     ('field', 3, 'Low'), ('type', 3, 'Bug')])))

            stale_list = fake_migrate([old(1, 'low')], states={1: {'value': 'High'}})
            cases.append((
                'migrate: the fresh read says the field is set, though the list does not',
                (migrate_run(['--write', '1'], stale_list)[0], sent(stale_list)),
                (0, [('type', 1, 'Task')])))

            wordless = fake_migrate([old(1, 'soon'), old(2, 'soon')],
                                    states={2: {'type': 'Task'}})
            cases.append((
                'migrate: no priority word is said, counted, and the type is still written',
                (migrate_run(['--dry-run'], wordless)[1],
                 migrate_run(['--write', '1'], wordless)[1], sent(wordless)),
                (['#1 no priority, type Task', '#2 no priority',
                  summary(2, 1, none=2, task=1, dry=True)],
                 ['#1 no priority, type Task', summary(2, 1, none=2, task=1)],
                 [('type', 1, 'Task')])))

            text_only_migrate = fake_migrate([old(1, 'high')])
            cases.append((
                'migrate: an issue with a level only in its text says no priority and '
                'writes no field',
                (migrate_run(['--write', '1'], text_only_migrate),
                 sent(text_only_migrate)),
                ((0, ['#1 no priority, type Task',
                      summary(1, 1, none=1, task=1)], ''),
                 [('type', 1, 'Task')])))

            chosen = fake_migrate([
                old(1, label_names=('triaged', 'needs-bench')),
                old(2, assignees=('calef',)),
                old(3, label_names=()),
                old(4, label_names=('triaged', 'repo-ledger')),
                old(5, label_names=('triaged', 'wontfix')),
                old(6, label_names=('triaged', 'outbound-sent'))])
            cases.append((
                'migrate: held and claimed issues are written, and no others are read',
                (migrate_run(['--write', '2'], chosen)[0], sorted(set(chosen[2])),
                 sorted({e[1] for e in sent(chosen)})),
                (0, [1, 2], [1, 2])))

            outside = fake_migrate([old(1, author={'login': 'stranger'}), old(2)])
            cases.append((
                'migrate: an issue that is not accepted is not read',
                (migrate_run(['--write', '1'], outside)[1][:2], sorted(set(outside[2]))),
                (['#1 untrusted intake', '#2 no priority, type Task'], [2])))

            every = [old(1, 'high'), old(2, 'soon'), old(3), old(4, author={'login': 'stranger'}),
                     old(5, 'soon'),
                     old(6, body=severe('high'), label_names=('triaged', *defect)),
                     old(7, 'low')]
            every_states = {3: {'value': 'Low', 'type': 'Task'}, 5: {'type': 'Task'}}
            dry = fake_migrate(every, states=every_states)
            planned = ['#1 no priority, type Task', '#2 no priority, type Task',
                       '#4 untrusted intake', '#5 no priority', '#6 Priority urgent, type Bug',
                       '#7 no priority, type Task']
            cases.append((
                'migrate: a dry run prints the plan and the counts, and only reads',
                (migrate_run(['--dry-run'], dry), dry[1], dry[2]),
                ((0, [*planned, summary(7, 4, 1, 1, 4, urgent=1, bug=1, task=3,
                                        dry=True)], ''),
                 [('list',)], [1, 2, 3, 5, 6, 7])))
            full = fake_migrate(every, states=every_states,
                                later={7: {'value': 'Low', 'type': 'Task'}})
            cases.append((
                'migrate: the counts of a write run over every kind of issue',
                migrate_run(['--write', '4'], full)[1],
                ['#4 untrusted intake', '#1 no priority, type Task',
                 '#2 no priority, type Task', '#6 Priority urgent, type Bug', '#7 set already',
                 summary(7, 3, 2, 1, 3, urgent=1, bug=1, task=2)]))

            broken = fake_migrate([old(1, body=severe('medium'),
                                       label_names=('triaged', *defect)),
                                   old(2, body=severe('medium'),
                                       label_names=('triaged', *defect)),
                                   old(3, body=severe('medium'),
                                       label_names=('triaged', *defect))],
                                  refuse=(2, 'field'))
            first = migrate_run(['--write', '3'], broken)
            cases.append((
                'migrate: a refused write stops the run and names the issue',
                (first, broken[2].count(3), [e[1] for e in sent(broken)]),
                ((1, ['#1 Priority medium, type Bug'], 'triage.py: #2: gh: refused\n'),
                 1, [1, 1])))
            cases.append((
                'migrate: after a stop the old count is refused and the new one writes the rest',
                (migrate_run(['--write', '3'], broken)[0],
                 migrate_run(['--write', '2'], broken)[0], [e[1] for e in sent(broken)]),
                (1, 0, [2, 2, 3, 3])))

            half = fake_migrate([old(1, body=severe('medium'),
                                     label_names=('triaged', *defect))],
                                refuse=(1, 'type'))
            cases.append((
                'migrate: a refused type prints the written field, and the next run adds it',
                (migrate_run(['--write', '1'], half), migrate_run(['--write', '1'], half),
                 sent(half)),
                ((1, ['#1 Priority medium'], 'triage.py: #1: gh: refused\n'),
                 (0, ['#1 type Bug', summary(1, 1, bug=1)], ''), [('type', 1, 'Bug')])))

            cases.append((
                'migrate: an organization without the field, the option or the type stops it',
                [migrate_run(['--dry-run'], fake_migrate(
                    [old(1, body=severe('medium'), label_names=('triaged', *defect))],
                    owner=owner))
                 for owner in (organization(fields=[{}, effort_field]),
                               organization(fields=[single_field('F_priority', 'Priority',
                                                                 ('Low',))]),
                               organization(types=issue_types[2:]))],
                [(1, [], f'triage.py: #1: the organization has no {reason}\n')
                 for reason in ('Priority option medium', 'Priority option medium',
                                'enabled type Bug')]))

            cases.append((
                'a value with an empty field or no name is malformed',
                [unread(values=[value]) for value in (
                    {'name': 'Low', 'field': {}},
                    {'name': None, 'field': {'name': 'Priority'}},
                    {'field': {'name': 'Priority'}})],
                [unwritten('the answer is malformed')] * 3))

            def set_priority_run(word, fixture, number=140, reason='because', fail=None,
                                 repo='o/r', timelines=None, **native):
                if isinstance(fixture, dict):
                    fixture = [fixture]
                fake, recorded = fake_inbox(fixture, fail=fail, timelines=timelines, **native)
                rc, out, err = run_main(
                    ['set-priority', repo, str(number), '--priority', word, '--reason', reason],
                    fake)
                return rc, out, err, writes(recorded), recorded

            def target(body=None, priority=None, label_names=(), **given):
                return issue(140, '2026-12-19T00:00:00Z',
                             all_fields if body is None else body, priority=priority,
                             label_names=label_names, **given)

            def wrote(level, old_value):
                return (0, f'#140 Priority {old_value} to {level}\n', '',
                        [priority_write(level.capitalize())])

            def kept(level):
                return (0, f'#140 Priority is {level}\n', '', [])

            def refusal(reason):
                return (1, '', f'triage.py: #140 {reason}\n', [])

            def record_call(number=140, word='high', reason='because', repo='o/r'):
                return ('issue', 'comment', str(number), '-R', repo, '--body',
                        f'Priority set to {word}: {reason}')

            def issue_comments(got):
                return [call for call in got[4] if call[:2] == ('issue', 'comment')]

            only_urgent = refusal('urgent is only for an escaped defect with Severity high')
            unstated = all_fields.replace('**Priority:** high\n', '')
            hand_refusal = refusal('Priority high was set by hand, so it is left; comment on '
                                   'the issue instead')
            saved_graph = deps.graph

            def empty_graph(repo, settings=None, trusted=None, reads=None):
                return []

            deps.graph = empty_graph

            usage_got = []
            for argv in (
                    ['set-priority', 'o/r', '--priority', 'high', '--reason', 'why'],
                    ['set-priority', 'o/r', '140', '--priority', 'high'],
                    ['set-priority', 'o/r', '140', '--priority', 'high', '--reason', '   '],
                    ['set-priority', 'o/r', '140', '--reason', 'why'],
                    ['set-priority', 'o/r', '140', '--priority', 'High', '--reason', 'why'],
                    ['set-priority', 'o/r', '140', '--priority', 'x', '--reason', 'why'],
                    ['set-priority', 'o/r', '140', '--priority', 'high', '--reason', 'why',
                     '--label', 'blocked'],
                    ['set-priority', 'o/r', '140', '--priority', 'high', '--reason', 'why',
                     '--dry-run'],
                    ['set-priority', 'o/r', '140', '--priority', 'high', '--reason', 'why',
                     '--write', '1'],
                    ['inbox', 'o/r', '--priority', 'high'],
                    ['label', 'o/r', '140', '--priority', 'high'],
                    ['inbox', 'o/r', '--reason', 'why'],
                    ['label', 'o/r', '140', '--reason', 'why']):
                fake, recorded = fake_inbox([target()])
                usage_got.append((run_main(argv, fake)[0], recorded))
            cases.append(('set-priority: bad usage exits 2 and calls nothing', usage_got,
                          [(2, [])] * len(usage_got)))

            filed_record = lambda level: [comment(f'Priority set to {level}: earlier')]
            got = set_priority_run(
                'high', target(low_fields, 'low', comments=filed_record('low')))
            cases.append((
                'set-priority: a low field is raised, commented and printed',
                (got[:4], issue_comments(got), [c for c in got[4] if c[:1] == ('issue',)]),
                (wrote('high', 'low'), [record_call()], [record_call()])))
            cases.append((
                'set-priority: the old value of an unset field is unset, not the body word',
                set_priority_run('high', target(low_fields))[:4], wrote('high', 'unset')))
            cases.append((
                'set-priority: an unset field is written and the old value is unset',
                set_priority_run('high', target())[:4], wrote('high', 'unset')))
            got = set_priority_run(
                'high', target(low_fields, 'low', comments=filed_record('low')),
                reason='the roadmap changed')
            cases.append((
                'set-priority: posts the reason in the record comment',
                (got[:4], issue_comments(got)),
                (wrote('high', 'low'), [record_call(reason='the roadmap changed')])))

            got = set_priority_run(
                'medium', target(low_fields, 'high',
                                 comments=[comment('Priority set to high: raised')]))
            cases.append((
                'set-priority: lowers a level an agent set by its record',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))
            got = set_priority_run('medium', target(all_fields, 'high'))
            cases.append((
                'set-priority: body Priority text is not the filed level, so a set field '
                'without a record is left',
                got[:4], hand_refusal))
            got = set_priority_run(
                'low', target(severe('medium'), 'medium', defect))
            cases.append((
                'set-priority: lowers a field equal to initial_priority with no record',
                (got[:4], issue_comments(got)),
                (wrote('low', 'medium'), [record_call(word='low')])))
            got = set_priority_run(
                'medium', target(low_fields, 'high',
                                 comments=[comment(
                                     'Priority raised from low to high: an escaped defect\'s '
                                     'Priority is at least its Severity.')]))
            cases.append((
                'set-priority: accepts the old Priority raised from record',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))

            cases.append((
                'set-priority: refuses a level set by hand with no record',
                set_priority_run('medium', target(low_fields, 'high'))[:4], hand_refusal))
            cases.append((
                'set-priority: refuses a level set by hand with a record for another level',
                set_priority_run(
                    'medium', target(low_fields, 'high',
                                     comments=[comment('Priority set to medium: other')]))[:4],
                hand_refusal))
            cases.append((
                'set-priority: refuses a level with a record by an untrusted author',
                set_priority_run(
                    'medium', target(low_fields, 'high',
                                     comments=[comment('Priority set to high: raised',
                                                       login='outsider')]))[:4],
                hand_refusal))
            outsider_edit = {'__typename': 'User', 'login': 'outsider'}
            cases.append((
                'set-priority: a record edited last by an account outside the members is not '
                'one',
                set_priority_run(
                    'medium', target(low_fields, 'high',
                                     comments=[comment('Priority set to high: raised',
                                                       lastEditedAt='2026-12-25T00:00:00Z',
                                                       editor=outsider_edit)]))[:4],
                hand_refusal))
            member_edit = {'__typename': 'User', 'login': 'member'}
            got = set_priority_run(
                'medium', target(low_fields, 'high',
                                 comments=[comment('Priority set to high: raised',
                                                   lastEditedAt='2026-12-25T00:00:00Z',
                                                   editor=member_edit)]))
            cases.append((
                'set-priority: a record edited last by a member counts',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))
            cases.append((
                'set-priority: a record in a bot reproduction report is not one',
                set_priority_run(
                    'medium', target(low_fields, 'high',
                                     comments=[comment(
                                         trust.HOSTILE_REPORT
                                         + '\nPriority set to high: raised',
                                         login='github-actions', bot=True)]))[:4],
                hand_refusal))
            got = set_priority_run(
                'medium', target(low_fields, 'high',
                                 comments=[comment('Priority set to medium: first'),
                                           comment('Priority set to high: second')]))
            cases.append((
                'set-priority: the last record counts',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))
            cases.append((
                'set-priority: an older record of the value does not count',
                set_priority_run(
                    'medium', target(low_fields, 'high',
                                     comments=[comment('Priority set to high: first'),
                                               comment('Priority set to medium: second')]))[:4],
                hand_refusal))

            got = set_priority_run(
                'medium', target(severe('high', 'high'), 'high', defect,
                                 comments=[comment('Priority set to high: earlier')]))
            cases.append((
                'set-priority: with a trusted record, a Severity-high escaped defect is set '
                'medium and is not raised',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))
            cases.append((
                'set-priority: an escaped defect lowered by hand is refused as set by hand',
                set_priority_run('medium', target(severe('high'), 'low', defect))[:4],
                refusal('Priority low was set by hand, so it is left; comment on the issue '
                        'instead')))
            cases.append((
                'set-priority: a word below an escaped defect Severity is accepted',
                set_priority_run('low', target(severe('medium'), label_names=defect))[:4],
                wrote('low', 'unset')))
            cases.append((
                'set-priority: a field already High is kept with a high Severity',
                set_priority_run('high', target(severe('high', 'high'), 'high',
                                                defect))[:4],
                kept('high')))
            cases.append((
                'set-priority: the fresh read wins over the list',
                set_priority_run('medium', target(unstated, 'low'),
                                 values=[{'name': 'High',
                                          'field': {'name': 'Priority'}}])[:4],
                hand_refusal))
            got = set_priority_run(
                'high', target(severe('high', 'low'), 'low',
                               comments=filed_record('low')))
            cases.append((
                'set-priority: a Severity without the label gives no floor',
                got[:4], wrote('high', 'low')))
            got = set_priority_run('urgent', target(severe('high')))
            cases.append((
                'set-priority: a Severity without the label gives urgent',
                (got[:4], issue_comments(got)),
                (wrote('urgent', 'unset'), [record_call(word='urgent')])))
            got = set_priority_run('urgent', target())
            cases.append((
                'set-priority: urgent is set on ordinary work',
                (got[:4], issue_comments(got)),
                (wrote('urgent', 'unset'), [record_call(word='urgent')])))
            cases.append((
                'set-priority: an escaped defect without Severity high is not set urgent',
                [set_priority_run('urgent', target(body, label_names=defect))[:4]
                 for body in (severe('medium'), all_fields)],
                [only_urgent] * 2))
            got = set_priority_run(
                'urgent', target(severe('high', 'high'), 'high', defect,
                                 comments=[comment('Priority set to high: earlier')]))
            cases.append((
                'set-priority: an escaped defect of Severity high is set urgent',
                (got[:4], issue_comments(got)),
                (wrote('urgent', 'high'), [record_call(word='urgent')])))
            cases.append((
                'set-priority: a field that holds the word is kept',
                set_priority_run('high', target(priority='high'))[:4], kept('high')))
            cases.append((
                'set-priority: a field that is urgent already is kept',
                set_priority_run('urgent', target(priority='urgent'))[:4], kept('urgent')))

            unread_got = [
                set_priority_run('high', target(low_fields, title='secret title',
                                                author={'login': 'stranger'})),
                set_priority_run('high', target(low_fields, title='secret title'), number=141)]
            cases.append((
                'set-priority: an issue that is not accepted or not open is not read',
                [(got[:4], [c for c in got[4] if 'query=' + NATIVE_QUERY in c],
                  'secret title' in got[1] + got[2]) for got in unread_got],
                [(refusal('untrusted intake'), [], False),
                 ((1, '', 'triage.py: #141 is not an open issue\n', []), [], False)]))

            cases.append((
                'set-priority: an option outside the levels is not written over',
                set_priority_run('high', target(unstated),
                                 values=[{'name': 'Someday',
                                          'field': {'name': 'Priority'}}])[:4],
                refusal('Priority is set to an option that is not a level')))
            cases.append((
                'set-priority: an organization without the field or the option is left',
                [set_priority_run('high', target(low_fields), owner=owner)[:4]
                 for owner in (organization(fields=[{}, effort_field]),
                               organization(fields=[single_field('F_priority', 'Priority',
                                                                 ('Low',))]))],
                [refusal('the organization has no Priority option high')] * 2))
            got = set_priority_run(
                'high', target(low_fields, 'low', comments=filed_record('low')),
                fail={'field': 'gh: refused'})
            cases.append((
                'set-priority: a refused mutation exits 1 and prints no change',
                (got[:3], issue_comments(got)), ((1, '', 'triage.py: gh: refused\n'), [])))
            got = set_priority_run(
                'high', target(low_fields, 'low', comments=filed_record('low')),
                fail={'comment': 'gh: refused'})
            cases.append((
                'set-priority: a refused comment exits 1 after the field write',
                (got[:3], writes(got[4]), issue_comments(got)),
                ((1, '', "triage.py: #140 Priority is now high, and the comment was refused "
                  "(gh: refused); post 'Priority set to high: because' on the issue to restore "
                  'the record\n'),
                 [priority_write('High')], [record_call()])))

            def waiter(number, level, **given):
                return issue(number, '2026-12-19T00:00:00Z', all_fields, priority=level,
                             **given)

            def with_edges(edges, thunk):
                deps.graph = lambda repo, settings=None, trusted=None, reads=None: list(edges)
                try:
                    return thunk()
                finally:
                    deps.graph = empty_graph

            got = with_edges(
                [('o/r#140', 'o/r#150')],
                lambda: set_priority_run('medium',
                                         [target(all_fields, 'high'), waiter(150, 'high')]))
            cases.append((
                'set-priority: refuses below a high waiter',
                got[:4],
                refusal('Priority medium is below high needed by o/r#150, which wait behind '
                        'it')))
            got = with_edges(
                [('o/r#140', 'o/r#150')],
                lambda: set_priority_run(
                    'high', [target(low_fields, 'low', comments=filed_record('low')),
                             waiter(150, 'urgent')]))
            cases.append((
                'set-priority: an urgent waiter sets a low issue to high',
                (got[:4], issue_comments(got)),
                (wrote('high', 'low'), [record_call()])))
            got = with_edges(
                [('o/r#140', 'o/r#150')],
                lambda: set_priority_run(
                    'medium', [target(low_fields, 'low', comments=filed_record('low')),
                               waiter(150, 'high')]))
            cases.append((
                'set-priority: a high waiter allows a low issue to be raised to medium',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'low'), [record_call(word='medium')])))
            got = with_edges(
                [('o/r#140', 'o/r#150'), ('o/r#150', 'o/r#151')],
                lambda: set_priority_run(
                    'medium', [target(all_fields, 'high'), waiter(150, 'medium'),
                               waiter(151, 'high')]))
            cases.append((
                'set-priority: the waiting floor is transitive and names the highest waiter',
                got[:4],
                refusal('Priority medium is below high needed by o/r#151, which wait behind '
                        'it')))
            excluded = [
                waiter(150, 'urgent', label_names=('needs-bench',)),
                waiter(150, 'urgent', label_names=('needs-architect',)),
                waiter(150, 'urgent', title=CLEANUP_TITLE)]
            got = [with_edges(
                [('o/r#140', 'o/r#150'), ('o/r#150', 'o/r#151')],
                lambda item=item: set_priority_run(
                    'low', [target(all_fields, 'high'), item, waiter(151, 'medium')]))[:4]
                for item in excluded]
            cases.append((
                'set-priority: a held or cleanup waiter is walked through but gives no floor',
                got,
                [refusal('Priority low is below medium needed by o/r#151, which wait behind '
                         'it')] * 3))
            got = with_edges(
                [('nifeos/r#5', 'NifeOS/r#6')],
                lambda: set_priority_run(
                    'medium',
                    [issue(5, '2026-12-19T00:00:00Z', all_fields, priority='high'),
                     issue(6, '2026-12-19T00:00:00Z', all_fields, priority='high')],
                    number=5, repo='NifeOS/r'))
            cases.append((
                'set-priority: compares refs without letter case',
                got[:4],
                (1, '', 'triage.py: #5 Priority medium is below high needed by NifeOS/r#6, '
                 'which wait behind it\n', [])))
            got = with_edges(
                [('o/r#140', 'o/r#150')],
                lambda: set_priority_run(
                    'medium', [target(all_fields, 'high', comments=filed_record('high')),
                               waiter(150, 'urgent', author={'login': 'stranger'})]))
            cases.append((
                'set-priority: an unaccepted waiter gives no floor',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))
            got = with_edges(
                [('o/r#140', 'o/r#150'), ('o/r#150', 'o/r#151')],
                lambda: set_priority_run(
                    'medium', [target(all_fields, 'high', comments=filed_record('high')),
                               waiter(150, 'urgent', author={'login': 'stranger'}),
                               waiter(151, 'high')]))
            cases.append((
                'set-priority: a high issue behind an unaccepted waiter gives no floor',
                (got[:4], issue_comments(got)),
                (wrote('medium', 'high'), [record_call(word='medium')])))
            got = with_edges(
                [('o/r#140', 'o/r#150'), ('o/r#150', 'o/r#151'),
                 ('o/r#151', 'o/r#150')],
                lambda: set_priority_run(
                    'medium', [target(all_fields, 'high'), waiter(150, 'high'),
                               waiter(151, 'high')]))
            cases.append((
                'set-priority: waiters that block each other end the walk and give their floor',
                got[:4],
                refusal('Priority medium is below high needed by o/r#150, o/r#151, which '
                        'wait behind it')))
            red_refusal = refusal('Priority cannot be set to high while main-red stands')
            got = set_priority_run(
                'high', target(low_fields, 'low', ('main-red',)),
                timelines={140: [red_event()]})
            cases.append((
                'set-priority: a trusted main-red label refuses a non-urgent word',
                (got[:4], issue_comments(got)), (red_refusal, [])))
            got = set_priority_run(
                'urgent', target(severe('medium'), label_names=defect + ('main-red',)),
                timelines={140: [red_event()]})
            cases.append((
                'set-priority: a trusted main-red label accepts urgent for an escaped defect '
                'of Severity medium',
                (got[:4], issue_comments(got)),
                (wrote('urgent', 'unset'), [record_call(word='urgent')])))
            got = set_priority_run(
                'high', target(low_fields, label_names=('main-red',)),
                timelines={140: [red_event(login='outsider')]})
            cases.append((
                'set-priority: an untrusted main-red label does not stop a change',
                (got[:4], issue_comments(got)),
                (wrote('high', 'unset'), [record_call()])))
            deps.graph = saved_graph
            cases.append(('set-priority: restores deps graph', deps.graph is saved_graph, True))

            got = triage(150, all_fields, label_names=('main-red',),
                         timelines={150: [red_event()]})
            cases.append((
                'a trusted main-red label makes an untriaged issue urgent',
                (field_writes(got[0]), type_writes(got[0]), got[1], got[2], got[3]),
                ([priority_write('Urgent'), priority_write('Urgent')], [('type', 'T_Task')],
                 [], ['#150 Priority unset to urgent', '#150 triaged: triaged',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'], True)))
            got = triage(151, all_fields,
                         author={'login': 'app/nife-smelter', 'is_bot': True},
                         label_names=('main-red',),
                         timelines={151: [red_event(login='nife-smelter[bot]', kind='Bot')]})
            cases.append((
                'an App-filed issue with a trusted bot main-red label is urgent without a '
                'comment',
                (field_writes(got[0]), type_writes(got[0]), got[1], got[2], got[3]),
                ([priority_write('Urgent'), priority_write('Urgent')], [('type', 'T_Task')],
                 [], ['#151 Priority unset to urgent', '#151 triaged: triaged',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'], True)))
            got = triage(152, all_fields, priority='low', label_names=('main-red',),
                         timelines={152: [red_event()]})
            cases.append((
                'a main-red label raises a low field to urgent',
                (field_writes(got[0]), type_writes(got[0]), got[2]),
                ([priority_write('Urgent'), priority_write('Urgent')], [('type', 'T_Task')],
                 ['#152 Priority low to urgent', '#152 triaged: triaged',
                  'inbox: triaged 1, missing 0, untriaged remaining 0'])))
            got = triage(153, all_fields, priority='urgent', label_names=('main-red',),
                         timelines={153: [red_event()]})
            cases.append((
                'a main-red label does not write a field already urgent',
                (field_writes(got[0]), type_writes(got[0]), got[2]),
                ([], [('type', 'T_Task')],
                 ['#153 triaged: triaged',
                  'inbox: triaged 1, missing 0, untriaged remaining 0'])))
            got = triage(154, all_fields, label_names=('main-red',),
                         timelines={154: [red_event()]},
                         values=[{'name': 'Someday', 'field': {'name': 'Priority'}}])
            cases.append((
                'a main-red label does not write over an option outside the levels',
                (field_writes(got[0]), got[2]),
                ([], ['#154 triaged: triaged',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'])))
            got = triage(155, all_fields, label_names=('main-red',),
                         timelines={155: [red_event(login='outsider')]})
            cases.append((
                'a main-red label by an untrusted account changes nothing',
                (field_writes(got[0]), got[2]),
                ([], ['#155 triaged: triaged', '#155 no priority',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'])))
            got = triage(156, all_fields, label_names=('main-red',),
                         timelines={156: [red_event(created='2026-12-19T01:00:00Z'),
                                          red_event('unlabeled',
                                                    created='2026-12-19T02:00:00Z')]})
            cases.append((
                'a main-red label followed by its removal changes nothing',
                (field_writes(got[0]), got[2]),
                ([], ['#156 triaged: triaged', '#156 no priority',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'])))
            got = triage(157, all_fields)
            cases.append((
                'an issue without a main-red label changes nothing',
                (field_writes(got[0]), got[2],
                 [call for call in got[4] if '/timeline?' in ' '.join(call)]),
                ([], ['#157 triaged: triaged', '#157 no priority',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'], [])))
            got = triage(163, all_fields, label_names=('main-red',),
                         timelines={163: [red_event(login='nifeos-agents[bot]', kind='Bot')]})
            cases.append((
                'a main-red label by the agents App makes an untriaged issue urgent',
                (field_writes(got[0]), type_writes(got[0]), got[1], got[2], got[3]),
                ([priority_write('Urgent'), priority_write('Urgent')], [('type', 'T_Task')],
                 [], ['#163 Priority unset to urgent', '#163 triaged: triaged',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'], True)))
            got = triage(164, all_fields,
                         author={'login': 'app/nifeos-agents', 'is_bot': True},
                         label_names=('main-red',),
                         timelines={164: [red_event(login='nifeos-agents[bot]', kind='Bot')]})
            cases.append((
                'an App-filed issue with a main-red label by the agents App is urgent without '
                'a comment',
                (field_writes(got[0]), type_writes(got[0]), got[1], got[2], got[3]),
                ([priority_write('Urgent'), priority_write('Urgent')], [('type', 'T_Task')],
                 [], ['#164 Priority unset to urgent', '#164 triaged: triaged',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'], True)))

            fake, recorded = fake_inbox(
                [issue(158, '2026-12-19T00:00:00Z', all_fields, priority='low',
                       label_names=('triaged', 'main-red'))],
                timelines={158: [red_event()]})
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'inbox raises an already triaged issue for a trusted main-red label',
                (rc, field_writes(writes(recorded)), out.splitlines(),
                 [call for call in recorded
                  if call[:2] in (('issue', 'edit'), ('issue', 'comment'))]),
                (0, [priority_write('Urgent')],
                 ['#158 Priority low to urgent',
                  'inbox: triaged 0, missing 0, untriaged remaining 0'], [])))
            fake, recorded = fake_inbox(
                [issue(158, '2026-12-19T00:00:00Z', all_fields, priority='low',
                       label_names=('triaged', 'main-red'))],
                timelines={158: [red_event()]})
            rc, out, _ = run_main(['inbox', 'o/r', '--dry-run'], fake)
            cases.append((
                'inbox --dry-run prints the main-red raise and writes nothing',
                (rc, out.splitlines(), writes(recorded),
                 [call for call in recorded
                  if call[:2] in (('issue', 'edit'), ('issue', 'comment'))
                  or 'query=' + NATIVE_QUERY in call]),
                (0, ['#158 Priority low to urgent',
                     'inbox: triaged 0, missing 0, untriaged remaining 0'], [], [])))

            got = triage(159, all_fields, label_names=('main-red',),
                         timelines={159: [red_event()] * 100})
            cases.append((
                'a main-red timeline filling TIMELINE_PAGES reads as not trusted',
                (field_writes(got[0]), got[2],
                 len([call for call in got[4] if '/timeline?' in ' '.join(call)])),
                ([], ['#159 triaged: triaged', '#159 no priority',
                      'inbox: triaged 1, missing 0, untriaged remaining 0'], 5)))
            fake, recorded = fake_inbox(
                [issue(160, '2026-12-19T00:00:00Z', all_fields, priority='low',
                       label_names=('triaged', 'main-red'))],
                timelines={160: [red_event()]}, fail={'read': 'read refused'})
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'set_main_red_priority prints a failed native read',
                (rc, out.splitlines(), writes(recorded),
                 [call for call in recorded
                  if call[:2] in (('issue', 'edit'), ('issue', 'comment'))]),
                (0, ['#160 native field not written: read refused',
                     'inbox: triaged 0, missing 0, untriaged remaining 0'], [], [])))
            fake, recorded = fake_inbox(
                [issue(161, '2026-12-19T00:00:00Z', all_fields, priority='low',
                       label_names=('triaged', 'main-red'))],
                timelines={161: [red_event()]}, fail={'field': 'field refused'})
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'set_main_red_priority prints a refused Priority write',
                (rc, out.splitlines(), writes(recorded),
                 [call for call in recorded
                  if call[:2] in (('issue', 'edit'), ('issue', 'comment'))]),
                (0, ['#161 native field not written: field refused',
                     'inbox: triaged 0, missing 0, untriaged remaining 0'],
                 [priority_write('Urgent')], [])))
            fake, recorded = fake_inbox(
                [issue(162, '2026-12-19T00:00:00Z', all_fields,
                       author={'login': 'stranger'}, label_names=('main-red',))])
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append((
                'inbox skips a main-red issue that is not accepted',
                (rc, out.splitlines(), writes(recorded),
                 [call for call in recorded if '/timeline?' in ' '.join(call)]),
                (0, ['#162 untrusted intake',
                     'inbox: triaged 0, missing 0, untriaged remaining 1'], [], [])))

            def native_found(value):
                return {'id': 'I_150', 'value': value, 'type': None,
                        'field': ('F_priority', {'urgent': 'F_priority_Urgent',
                                                 'low': 'F_priority_Low'}),
                        'types': {'Task': 'T_Task', 'Bug': 'T_Bug'}}

            plain = issue(150, '2026-12-19T00:00:00Z', all_fields)
            cases.append((
                'native_writes with main_red raises a missing or lower field to urgent',
                [native_writes(plain, native_found(value), main_red=True)[:2]
                 for value in (None, 'low', 'urgent')],
                [('urgent', ('F_priority', 'F_priority_Urgent')),
                 ('urgent', ('F_priority', 'F_priority_Urgent')),
                 (None, None)]))

            fixture_ob = [
                issue(111, '2026-12-19T00:00:00Z', half_fields,
                      author={'login': 'stranger'}, label_names=('intake-accepted',)),
            ]
            accepted_numbers.add(111)
            fake, recorded = fake_inbox(fixture_ob)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox comments Triage: missing on an accepted outside issue',
                 (called(recorded, 'issue', 'comment', '111', '-R', 'o/r', '--body',
                         'Triage: missing Acceptance.'),
                  not any('--body-file' in call for call in recorded),
                  out.splitlines()),
                 (True, True,
                  ['#111 missing: Acceptance',
                   'inbox: triaged 0, missing 1, untriaged remaining 1'])))
            accepted_numbers.clear()

            fixture_oc = [
                issue(112, '2026-12-18T00:00:00Z', half_fields,
                      author={'login': 'stranger'}, label_names=('intake-accepted',)),
                issue(113, '2026-12-19T00:00:00Z', half_fields),
            ]
            accepted_numbers.add(112)
            fake, recorded = fake_inbox(fixture_oc)
            rc, out, _ = run_main(['missing', 'o/r'], fake, budget_one)
            cases.append(
                ('missing skips an accepted outside issue', out.splitlines(),
                 ['#113 missing: Acceptance']))
            accepted_numbers.clear()

            fixture_r = [
                issue(82, '2026-12-18T00:00:00Z', all_fields),
                issue(83, '2026-12-18T01:00:00Z', half_fields),
                issue(84, '2026-12-18T02:00:00Z', no_priority,
                      label_names=('escaped-defect',)),
                issue(85, '2026-12-18T03:00:00Z', lower,
                      label_names=('escaped-defect',)),
            ]
            fake, recorded = fake_inbox(fixture_r)
            rc, out, _ = run_main(['inbox', 'o/r', '--dry-run'], fake)
            cases.append(
                ('a dry run sends no native query and no mutation',
                 ([c for c in recorded if 'query=' + NATIVE_QUERY in c], writes(recorded)),
                 ([], [])))
            cases.append(
                ('inbox dry run changes nothing',
                 (rc,
                  [call for call in recorded
                   if call[:2] in (('issue', 'edit'), ('issue', 'comment'),
                                   ('issue', 'view'), ('label', 'create'))],
                  out.splitlines()),
                 (0, [], ['#82 triaged: triaged', '#82 no priority',
                          '#83 missing: Acceptance',
                          '#84 triaged: triaged', '#85 triaged: triaged',
                          'inbox: triaged 3, missing 1, untriaged remaining 1'])))

            fixture_m = [
                issue(60, '2026-12-15T00:00:00Z', half_fields, author={'login': 'outsider'}),
                issue(61, '2026-12-16T00:00:00Z', all_fields),
                issue(62, '2026-12-17T00:00:00Z', half_fields,
                      comments=[comment('Triage: missing Acceptance, Priority.')]),
                issue(63, '2026-12-18T00:00:00Z', half_fields),
                issue(64, '2026-12-19T00:00:00Z', 'no fields here\n'),
            ]
            fake, recorded = fake_inbox(fixture_m)
            rc, out, _ = run_main(['missing', 'o/r'], fake)
            cases.append(
                ('missing lists trusted incomplete uncommented issues',
                 (rc, out.splitlines()),
                 (0, ['#60 untrusted intake', '#63 missing: Acceptance',
                      '#64 missing: Customer, Driver, Scope, Acceptance, Dependencies'])))
            cases.append(
                ('missing changes nothing',
                 [call for call in recorded
                  if call[:2] in (('issue', 'edit'), ('issue', 'comment'))], []))
            fake, recorded = fake_inbox(fixture_m)
            rc, out, _ = run_main(['missing', 'o/r'], fake, budget_one)
            cases.append(('missing stops at the budget', (rc, out.splitlines()),
                          (0, ['#60 untrusted intake', '#63 missing: Acceptance'])))
            fake, recorded = fake_inbox(fixture_m)
            rc, out, err = run_main(['missing', 'o/r', '4'], fake)
            cases.append(('missing refuses an issue number', rc, 2))
            fixture_wait = [
                issue(65, '2026-12-18T00:00:00Z', half_fields + wait_line),
                issue(66, '2026-12-18T01:00:00Z', half_fields),
            ]
            fake, recorded = fake_inbox(fixture_wait)
            rc, out, _ = run_main(['missing', 'o/r'], fake)
            cases.append((
                'missing leaves out an issue held by a Waits for: line and lists one without it',
                (rc, out.splitlines()), (0, ['#66 missing: Acceptance'])))

            escaped_full = escaped_prefix.format(severity='high')
            escaped_no_severity = escaped_full.replace('Severity: high\n', '')
            escaped_no_origin = escaped_full.replace(
                'Origin: nifeos/agent_workflow#1 (merge abc1234); '
                'senior: Claude Opus 5.5\n', '')
            escaped_no_caught = escaped_full.replace('Should have caught: code-review\n', '')
            fixture_escaped = [
                issue(201, '2026-12-31T01:00:00Z', escaped_no_severity,
                      label_names=('escaped-defect',)),
                issue(202, '2026-12-31T02:00:00Z', escaped_no_origin,
                      label_names=('escaped-defect',)),
                issue(203, '2026-12-31T03:00:00Z', escaped_no_caught,
                      label_names=('escaped-defect',)),
                issue(204, '2026-12-31T04:00:00Z', escaped_full,
                      label_names=('escaped-defect',)),
                issue(205, '2026-12-30T23:59:59Z', escaped_no_severity,
                      label_names=('escaped-defect',)),
                issue(206, '2026-12-31T05:00:00Z', escaped_no_severity,
                      label_names=('triaged',)),
                issue(207, '2026-12-31T06:00:00Z', escaped_no_severity,
                      label_names=('escaped-defect', 'triaged')),
                issue(208, '2026-12-31T07:00:00Z', escaped_no_severity,
                      label_names=('escaped-defect',), author={'login': 'outsider'}),
                issue(209, '2026-12-31T00:00:00Z', escaped_no_origin,
                      label_names=('escaped-defect',)),
                issue(210, '2026-12-31T08:00:00Z', escaped_no_origin,
                      label_names=('escaped-defect', 'intake-accepted'),
                      author={'login': 'outsider'}),
            ]
            accepted_numbers.add(210)
            fake, recorded = fake_inbox(fixture_escaped)
            rc, out, _ = run_main(['escaped', 'o/r'], fake)
            cases.append(
                ('escaped reports open escaped defects lacking a required field',
                 (rc, out.splitlines()),
                 (0, ['#201 missing: Severity', '#202 missing: Origin',
                      '#203 missing: Should have caught', '#207 missing: Severity',
                      '#208 untrusted intake', '#209 missing: Origin',
                      '#210 outside author, comment, do not edit: Origin'])))
            cases.append(
                ('escaped changes nothing',
                 [call for call in recorded
                  if call[:2] in (('issue', 'edit'), ('issue', 'comment'),
                                  ('label', 'create'))], []))
            accepted_numbers.clear()
            fake, recorded = fake_inbox(fixture_escaped)
            rc_number, _, _ = run_main(['escaped', 'o/r', '201'], fake)
            fake, recorded = fake_inbox(fixture_escaped)
            rc_label, _, _ = run_main(['escaped', 'o/r', '--label', 'escaped-defect'], fake)
            cases.append(('escaped refuses an issue number and --label',
                          (rc_number, rc_label), (2, 2)))

            fixture_cutoff = [
                issue(211, '2026-12-30T23:59:59Z', escaped_no_caught,
                      label_names=('escaped-defect',)),
                issue(212, '2026-12-31T00:00:00Z', escaped_no_caught,
                      label_names=('escaped-defect',)),
            ]
            fake, recorded = fake_inbox(fixture_cutoff)
            rc, out, _ = run_main(['missing', 'o/r'], fake)
            cases.append(('missing does not require Should have caught before the cutoff',
                          (rc, out.splitlines()),
                          (0, ['#212 missing: Should have caught'])))
            fake, recorded = fake_inbox(fixture_cutoff)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox comments Should have caught only from the cutoff',
                 (rc,
                  called(recorded, 'issue', 'comment', '212', '-R', 'o/r', '--body',
                         'Triage: missing Should have caught.'),
                  [call for call in recorded
                   if call[:3] == ('issue', 'comment', '211')]),
                 (0, True, [])))
            cases.append((
                'for_owner keeps a held old escaped defect without Should have caught',
                [item['number'] for item in for_owner(
                    'o/r', [issue(213, '2026-12-30T23:59:59Z', escaped_no_caught,
                                  label_names=('escaped-defect', 'needs-bench'))],
                    labels, fleet_trust, settings)], [213]))
            cases.append((
                'for_owner keeps a commented old escaped defect without Should have caught',
                [item['number'] for item in for_owner(
                    'o/r', [issue(214, '2026-12-30T23:59:59Z', escaped_no_caught,
                                  label_names=('escaped-defect',),
                                  comments=[comment('Triage: missing Should have caught.')])],
                    labels, fleet_trust, settings)], [214]))

            fixture_n = [
                issue(65, '2026-12-19T00:00:00Z', form_body(elements, form_values),
                      comments=[comment('Triage: missing Priority.')]),
            ]
            fake, recorded = fake_inbox(fixture_n)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases.append(
                ('inbox labels a form issue edited after its comment',
                 (called(recorded, 'issue', 'edit', '65', '-R', 'o/r',
                         '--add-label', 'triaged'),
                  [call for call in recorded if call[:3] == ('issue', 'comment', '65')],
                  out.splitlines()),
                 (True, [], ['#65 triaged: triaged', '#65 no priority',
                             'inbox: triaged 1, missing 0, untriaged remaining 0'])))

            fixture_f = [
                issue(53, '2026-12-19T00:00:00Z', all_fields,
                      author={'login': 'app/github-actions', 'is_bot': True}),
                issue(54, '2026-12-19T01:00:00Z', half_fields,
                      comments=[comment('Triage: missing Acceptance.',
                                        login='github-actions')]),
                issue(55, '2026-12-19T02:00:00Z', half_fields,
                      comments=[comment('Triage: missing Acceptance.',
                                        login='nife-smelter', bot=True)]),
            ]
            fake, recorded = fake_inbox(fixture_f)
            rc, out, _ = run_main(['inbox', 'o/r'], fake)
            cases += [
                ('inbox trusted bot author is labelled',
                 called(recorded, 'issue', 'edit', '53', '-R', 'o/r',
                        '--add-label', 'triaged'), True),
                ('inbox bare comment author is not a bot',
                 called(recorded, 'issue', 'comment', '54', '-R', 'o/r', '--body',
                        'Triage: missing Acceptance.'), True),
                ('inbox trusted App comment author skips commenting',
                 [call for call in recorded if call[:3] == ('issue', 'comment', '55')],
                 []),
            ]

            saved_now = globals()['now']
            by_repo = {
                'o/old': [
                    issue(38, '2026-12-13T00:00:00Z', '', title='outsider untriaged',
                          author={'login': 'outsider'}),
                    issue(39, '2026-12-14T00:00:00Z', '', title='commented untriaged',
                          comments=[comment('Triage: missing Priority.')]),
                    issue(40, '2026-12-18T00:00:00Z', '', title='old untriaged'),
                    issue(41, '2026-12-19T23:00:00Z', '', title='fresh untriaged'),
                    issue(42, '2026-12-15T00:00:00Z', '', title='ready',
                          label_names=('triaged',)),
                    issue(43, '2026-12-15T00:00:00Z', '', title='claimed',
                          assignees=('calef',)),
                    issue(44, '2026-12-15T00:00:00Z', '', title='closed',
                          label_names=('wontfix',)),
                    issue(45, '2026-12-15T00:00:00Z', '', title='ledger',
                          label_names=('repo-ledger',)),
                    issue(46, '2026-12-15T00:00:00Z', '', title='ignored',
                          label_names=('repo-owners',)),
                ],
                'o/fresh': [
                    issue(60, '2026-12-19T23:00:00Z', '', title='fresh only'),
                ],
                'o/answered': [
                    issue(70, '2026-12-17T00:00:00Z', all_fields, title='answered untriaged',
                          comments=[comment('Triage: missing Priority.')]),
                ],
                'o/paged': (
                    [issue(96, '2026-12-19T23:00:00Z', '', title='fresh on page one'),
                     issue(95, '2026-12-18T00:00:00Z', '', title='old on page two')], 1),
                'o/human': [human_issue],
                'o/held': [held_fixture],
                'o/heldcomplete': [
                    issue(105, '2026-12-17T00:00:00Z', all_fields,
                          author={'login': 'member'}, label_names=('needs-bench',)),
                ],
                'o/fleet': [
                    issue(103, '2026-12-17T00:00:00Z', fleet_body,
                          author={'login': 'calef'}, comments=[triage_comment]),
                ],
                'o/fieldheld': [
                    issue(106, '2026-12-17T00:00:00Z',
                          all_fields.replace('**Priority:** high\n', ''),
                          label_names=('needs-bench',), priority='high'),
                ],
                'o/fieldasked': [
                    issue(107, '2026-12-17T00:00:00Z',
                          all_fields.replace('**Priority:** high\n', ''),
                          comments=[comment('Triage: missing Priority.')], priority='low'),
                ],
                'o/waitline': [
                    issue(120, '2026-12-17T00:00:00Z', half_fields + wait_line),
                ],
                'o/waitline-none': [
                    issue(121, '2026-12-17T00:00:00Z', half_fields),
                ],
                'o/outside': [
                    issue(49, '2026-12-18T00:00:00Z', '', title='refused outside',
                          author={'login': 'outsider'}),
                    issue(50, '2026-12-18T00:00:00Z', '', title='accepted outside',
                          author={'login': 'outsider'},
                          label_names=('intake-accepted',)),
                ],
                'o/hostold': [
                    issue(108, '2026-12-17T00:00:00Z', half_fields,
                          author={'login': 'calef'},
                          comments=[comment('Triage: missing Acceptance, Priority.',
                                            created='2026-12-10T00:00:00Z')]),
                ],
                'o/hostnew': [
                    issue(108, '2026-12-17T00:00:00Z', half_fields,
                          author={'login': 'calef'},
                          comments=[comment('Triage: missing Acceptance, Priority.',
                                            created='2026-12-19T00:00:00Z')]),
                ],
                'o/revisit': [
                    issue(71, '2026-12-01T00:00:00Z', '', title='old issue',
                          updated='2026-12-05T00:00:00Z'),
                    issue(72, '2026-12-01T00:00:00Z', '', title='updated yesterday',
                          updated='2026-12-19T00:00:00Z'),
                ],
                'o/revisit-held': [
                    issue(73, '2026-12-01T00:00:00Z', '', title='held old',
                          updated='2026-12-05T00:00:00Z', label_names=('needs-bench',)),
                    issue(74, '2026-12-01T01:00:00Z', '', title='claimed old',
                          updated='2026-12-05T00:00:00Z', assignees=('calef',)),
                ],
                'o/revisit-excluded': [
                    issue(75, '2026-12-01T00:00:00Z', '', title='ignored old',
                          updated='2026-12-05T00:00:00Z', label_names=('repo-owners',)),
                    issue(76, '2026-12-01T00:00:00Z', '', title='ledger old',
                          updated='2026-12-05T00:00:00Z', label_names=('repo-ledger',)),
                    issue(77, '2026-12-01T00:00:00Z', '', title='closed old',
                          updated='2026-12-05T00:00:00Z', label_names=('wontfix',)),
                    issue(78, '2026-12-01T00:00:00Z', '', title='unaccepted old',
                          updated='2026-12-05T00:00:00Z', author={'login': 'outsider'}),
                ],
                'o/revisit-four': [
                    issue(21, '2026-12-03T00:00:00Z', '', title='four 21'),
                    issue(24, '2026-12-01T00:00:00Z', '', title='four 24'),
                    issue(22, '2026-12-04T00:00:00Z', '', title='four 22'),
                    issue(23, '2026-12-02T00:00:00Z', '', title='four 23'),
                ],
                'o/revisit-edge': [
                    issue(79, '2026-12-01T00:00:00Z', '', title='exactly fourteen days',
                          updated='2026-12-06T00:00:00Z'),
                ],
                'o/revisit-none': [
                    issue(80, '2026-12-01T00:00:00Z', '', title='not old',
                          updated='2026-12-19T00:00:00Z'),
                ],
                'o/revisit-waits': [
                    issue(91, '2026-12-10T00:00:00Z',
                          'Waits for: release o/t v1.0; calef looks again 2026-12-20',
                          title='due wait', updated='2026-12-20T00:00:00Z'),
                    issue(92, '2026-12-09T00:00:00Z',
                          'Waits for: release o/t v1.0; calef looks again 2027-01-01',
                          title='future wait', updated='2026-12-20T00:00:00Z'),
                    issue(93, '2026-12-08T00:00:00Z',
                          'Waits for: release o/t v1.0; calef looks again each sweep',
                          title='no date wait', updated='2026-12-20T00:00:00Z'),
                    issue(94, '2026-12-01T00:00:00Z', '', title='old no wait',
                          updated='2026-12-05T00:00:00Z'),
                    issue(95, '2026-12-07T00:00:00Z',
                          'Waits for: release o/t v1.0; calef looks again 2026-02-30',
                          title='invalid date wait', updated='2026-12-20T00:00:00Z'),
                ],
                'o/tp1': [
                    issue(1, '2026-12-01T00:00:00Z', '**Priority:** high\n'),
                    issue(2, '2026-12-01T00:00:00Z', '**Priority:** urgent\n'),
                    issue(3, '2026-12-01T00:00:00Z', '### Priority\n\nmedium\n'),
                    issue(4, '2026-12-01T00:00:00Z', 'no level\n', priority='high'),
                    issue(5, '2026-12-01T00:00:00Z', '**Priority:** soon\n'),
                    issue(6, '2026-12-01T00:00:00Z', 123,
                          author={'login': 'outsider'}),
                ],
                'o/tp2': [
                    issue(7, '2026-12-01T00:00:00Z', 'Priority: low\n'),
                    issue(8, '2026-12-01T00:00:00Z', 'no level\n', priority='low'),
                ],
            }
            stale_calls = []

            def fake_stale(*args, input_text=None):
                stale_calls.append(args)
                if args[:2] == ('api', '--paginate'):
                    return 'calef\nmember\n'
                if args[:2] == ('api', 'graphql'):
                    owner = next(arg.split('=', 1)[1] for arg in args
                                 if arg.startswith('owner='))
                    name = next(arg.split('=', 1)[1] for arg in args
                                if arg.startswith('name='))
                    entry = by_repo[f'{owner}/{name}']
                    if isinstance(entry, tuple):
                        fixture, page_size = entry
                    else:
                        fixture, page_size = entry, None
                    return json.dumps(issue_pages(fixture, page_size))
                return ''

            def fake_now():
                return datetime.datetime(2026, 12, 20, 0, 0, tzinfo=datetime.timezone.utc)

            try:
                globals()['now'] = fake_now
                actions_issue = issue(
                    110, '2026-12-10T00:00:00Z', half_fields,
                    author={'login': 'app/github-actions', 'is_bot': True},
                    comments=[comment('Triage: missing Acceptance, Priority.',
                                      login='github-actions', bot=True,
                                      created='2026-12-10T00:00:00Z')])
                fake, _ = fake_inbox([actions_issue])
                rc, out, _ = run_main(['missing', 'nifeos/x'], fake)
                cases.append((
                    'missing lists a github-actions issue with a Triage comment',
                    (rc, out.splitlines()),
                    (0, ['#110 missing: Acceptance'])))
                fake, _ = fake_inbox([actions_issue])
                rc, out, _ = run_main(['missing', 'stranger/x'], fake)
                cases.append((
                    'missing omits a github-actions issue outside our organizations',
                    (rc, out.splitlines()), (0, [])))
                host_old_issue = issue(
                    111, '2026-12-13T00:00:00Z', half_fields, author={'login': 'calef'},
                    comments=[comment('Triage: missing Acceptance, Priority.',
                                      created='2026-12-10T00:00:00Z')])
                fake, _ = fake_inbox([host_old_issue])
                rc, out, _ = run_main(['missing', 'o/r'], fake)
                cases.append((
                    'missing lists a host-account issue after host_days',
                    (rc, out.splitlines()),
                    (0, ['#111 missing: Acceptance'])))
                host_new_issue = issue(
                    111, '2026-12-13T00:00:00Z', half_fields, author={'login': 'calef'},
                    comments=[comment('Triage: missing Acceptance, Priority.',
                                      created='2026-12-19T00:00:00Z')])
                fake, _ = fake_inbox([host_new_issue])
                rc, out, _ = run_main(['missing', 'o/r'], fake)
                cases.append((
                    'missing omits a host-account issue before host_days',
                    (rc, out.splitlines()), (0, [])))
                rc, out, _ = run_main(['stale', 'o/old', 'o/fresh', 'o/answered'], fake_stale)
                cases += [
                    ('stale lists old untriaged issue', (rc, out),
                     (0, 'o/old#40 48h\no/answered#70 72h\n')),
                    ('stale prints no title',
                     'old untriaged' in out or 'fresh only' in out
                     or 'answered untriaged' in out, False),
                    ('stale omits fresh, commented and excluded issues',
                     [n for n in ('#38', '#39', '#41', '#42', '#43', '#44', '#45', '#46')
                      if n in out], []),
                    ('stale omits repo with fresh oldest', 'o/fresh' in out, False),
                ]
                rc, out, _ = run_main(['text-priority', 'o/tp1', 'o/tp2'], fake_stale)
                cases.append((
                    'text-priority names accepted open issues with a text level and untrusted '
                    'intake without reading its body',
                    (rc, out.splitlines()),
                    (0, ['o/tp1#1', 'o/tp1#2', 'o/tp1#3', 'o/tp1#6 untrusted intake',
                         'o/tp2#7'])))
                tp_usage = [run_main(['text-priority'], fake_stale)[0],
                            run_main(['text-priority', '-x'], fake_stale)[0]]
                cases.append(('text-priority: bad usage exits 2', tp_usage, [2, 2]))
                rc, out, _ = run_main(['stale', 'o/paged'], fake_stale)
                cases.append(
                    ('stale reads an old issue past the first page', (rc, out),
                     (0, 'o/paged#95 48h\n')))
                rc, out, _ = run_main(['stale', 'o/human'], fake_stale)
                cases.append(('human-filed issue keeps waiting', (rc, out), (0, '')))
                rc, out, _ = run_main(['stale', 'o/held'], fake_stale)
                cases.append(
                    ('agent-filed issue without Acceptance gets needs-architect',
                     (rc, out), (0, '')))
                rc, out, _ = run_main(['stale', 'o/heldcomplete'], fake_stale)
                cases.append(('stale reports a complete held issue', (rc, out),
                              (0, 'o/heldcomplete#105 72h\n')))
                rc, out, _ = run_main(['stale', 'o/fleet'], fake_stale)
                cases.append(
                    ('stale reports a fleet-agent issue with a Triage comment',
                     (rc, out), (0, 'o/fleet#103 72h\n')))
                rc, out, _ = run_main(['stale', 'o/fieldheld'], fake_stale)
                cases.append(('stale reports a held issue whose field is set', (rc, out),
                              (0, 'o/fieldheld#106 72h\n')))
                rc, out, _ = run_main(['stale', 'o/fieldasked'], fake_stale)
                cases.append(('stale reports a commented issue whose field is set', (rc, out),
                              (0, 'o/fieldasked#107 72h\n')))
                rc, out, _ = run_main(['stale', 'o/hostold'], fake_stale)
                cases.append((
                    'stale reports a host-account issue after host_days',
                    (rc, out), (0, 'o/hostold#108 72h\n')))
                rc, out, _ = run_main(['stale', 'o/hostnew'], fake_stale)
                cases.append((
                    'stale omits a host-account issue before host_days',
                    (rc, out), (0, '')))
                accepted_numbers.add(50)
                rc, out, _ = run_main(['stale', 'o/outside'], fake_stale)
                accepted_numbers.clear()
                cases.append(
                    ('stale reports an accepted outside issue', (rc, out),
                     (0, 'o/outside#50 48h\n')))
                rc, out, _ = run_main(['stale', 'o/waitline', 'o/waitline-none'], fake_stale)
                cases.append((
                    'stale leaves out an incomplete issue held by a Waits for: line',
                    (rc, out), (0, 'o/waitline-none#121 72h\n')))
                # not by age, so that the order of `items` shows
                mine = [by_repo['o/old'][2], by_repo['o/old'][0], by_repo['o/old'][1],
                        by_repo['o/heldcomplete'][0], held_fixture, by_repo['o/fleet'][0],
                        by_repo['o/outside'][1]]
                accepted_numbers.add(50)
                got = for_owner('o/r', mine, labels, fleet_trust, settings)
                accepted_numbers.clear()
                cases.append(
                    ('for_owner gives every issue an owner can act on',
                     [i['number'] for i in got], [40, 105, 103, 50]))
                got = for_owner('o/r', mine, labels, fleet_trust, settings)
                cases.append(
                    ('for_owner leaves out an issue that is not accepted',
                     [i['number'] for i in got], [40, 105, 103]))
                got = for_owner('o/r', [by_repo['o/hostold'][0]], labels,
                                fleet_trust, settings)
                cases.append(
                    ('for_owner keeps a host-account issue after host_days',
                     [i['number'] for i in got], [108]))
                got = for_owner('o/r', [
                    issue(122, '2026-12-18T00:00:00Z', half_fields + wait_line),
                    issue(123, '2026-12-18T00:00:00Z', half_fields),
                ], labels, fleet_trust, settings)
                cases.append((
                    'for_owner leaves out an incomplete issue held by a Waits for: line',
                    [i['number'] for i in got], [123]))
                rc, out, _ = run_main(['revisit', 'o/revisit'], fake_stale)
                cases += [
                    ('revisit lists an old issue', (rc, out.splitlines()),
                     (0, ['#71 old issue'])),
                    ('revisit skips an issue updated yesterday', '#72' in out, False),
                ]
                rc, out, _ = run_main(['revisit', 'o/revisit-held'], fake_stale)
                cases.append(
                    ('revisit: held and claimed old issues', (rc, out.splitlines()),
                     (0, ['#73 held old', '#74 claimed old'])))
                rc, out, _ = run_main(['revisit', 'o/revisit-excluded'], fake_stale)
                cases.append(
                    ('revisit: ignored, ledger, closed and unaccepted old issues print nothing',
                     (rc, out), (0, '')))
                rc, out, _ = run_main(['revisit', 'o/revisit-four'], fake_stale)
                cases += [
                    ('revisit: oldest first', (rc, out.splitlines()),
                     (0, ['#24 four 24', '#23 four 23', '#21 four 21'])),
                    ('revisit: stops at three', len(out.splitlines()), 3),
                ]
                rc, out, _ = run_main(['revisit', 'o/revisit-edge'], fake_stale)
                cases.append(
                    ('revisit: an issue updated exactly 14 days ago is not printed',
                     (rc, out), (0, '')))
                rc, out, _ = run_main(['revisit', 'o/revisit-none'], fake_stale)
                cases.append(
                    ('revisit: none old prints nothing', (rc, out), (0, '')))
                rc, out, _ = run_main(['revisit', 'o/revisit-waits'], fake_stale)
                cases.append((
                    'revisit: a due wait line is listed first, a future or undated one is not',
                    (rc, out.splitlines()),
                    (0, ['#91 due wait', '#94 old no wait'])))
                graph_items = [
                    dict(by_repo['o/revisit'][0], accepted=True),
                    dict(by_repo['o/revisit'][1], accepted=True),
                    dict(by_repo['o/revisit-excluded'][0], accepted=True),
                    dict(by_repo['o/revisit-excluded'][1], accepted=True),
                    dict(by_repo['o/revisit-excluded'][2], accepted=True),
                    dict(by_repo['o/revisit-excluded'][3], accepted=False),
                    dict(by_repo['o/revisit-four'][3], accepted=True),
                    dict(by_repo['o/revisit-four'][0], accepted=True),
                    dict(by_repo['o/revisit-four'][2], accepted=True),
                    dict(by_repo['o/revisit-four'][1], accepted=False),
                    dict(by_repo['o/revisit-waits'][0], accepted=True),
                ]
                graph_old = old_issues_from_graph(graph_items, labels, fake_now())
                cases.append((
                    'old_issues_from_graph filters accepted old issues, due first, stops at three',
                    [issue['number'] for issue in graph_old], [91, 71, 23]))
                revisit_usage_got = []
                for argv in (['revisit'], ['revisit', 'o/r', '4'],
                             ['revisit', 'o/r', '--label', 'blocked'],
                             ['revisit', 'o/r', '--dry-run'],
                             ['revisit', 'o/r', '--write', '1'],
                             ['revisit', 'o/r', '--priority', 'high']):
                    fake, recorded = fake_inbox(by_repo['o/revisit'])
                    revisit_usage_got.append(run_main(argv, fake)[0])
                cases.append(
                    ('revisit: bad usage exits 2', revisit_usage_got, [2] * 6))

                def fake_revisit_fail(*args, input_text=None):
                    if args[:2] == ('api', '--paginate'):
                        return 'calef\nmember\n'
                    raise Failure('gh: refused')

                rc, out, err = run_main(['revisit', 'o/revisit'], fake_revisit_fail)
                cases.append(
                    ('revisit: GitHub fails with exit 1 and the reason',
                     (rc, out, err), (1, '', 'triage.py: gh: refused\n')))
                cases.append((
                    'updated_at refuses a missing or malformed updatedAt',
                    [error_of(lambda: updated_at({'number': 1})) or '',
                     error_of(lambda: updated_at({'number': 1, 'updatedAt': 'yesterday'}))
                     or ''],
                    ['issue #1: bad updatedAt None',
                     "issue #1: bad updatedAt 'yesterday'"]))

                def date_issue(number, extra, **given):
                    return issue(number, '2026-12-18T00:00:00Z', all_fields + extra,
                                 label_names=('triaged',), **given)

                def at_date(year, month, day):
                    return lambda: datetime.datetime(
                        year, month, day, 0, 0, tzinfo=datetime.timezone.utc)

                fake, _ = fake_inbox([date_issue(
                    40, '\nNot before: 2026-12-21; next weekly run\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready holds an issue the day before its Not before line',
                    (rc, out, err), (0, '', '')))

                fake, _ = fake_inbox([date_issue(
                    41, '\nNot before: 2026-12-20; next weekly run\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready lists an issue on its Not before day',
                    (rc, out, err),
                    (0, '#41 issue 41 [no priority]\n',
                     'triage: #41: test 4 not read\n')))

                fake, _ = fake_inbox([date_issue(
                    42, '\nNot before: 2026-02-30; next weekly run\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready holds an issue with an invalid Not before date and names it',
                    (rc, out, err),
                    (0, '', 'triage: #42: Not before line has no valid date: '
                            'Not before: 2026-02-30; next weekly run\n')))

                fake, _ = fake_inbox([date_issue(43, '\nNot before: 2026-12-21\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready holds a Not before line with no reason and names it',
                    (rc, out, err),
                    (0, '', 'triage: #43: Not before line has no valid date: '
                            'Not before: 2026-12-21\n')))

                for number, lines in (
                        (44, ['Not before: 2026-12-21; first',
                              'Not before: 2026-12-25; later']),
                        (45, ['Not before: 2026-12-25; later',
                              'Not before: 2026-12-21; first'])):
                    extra = '\n' + '\n'.join(lines) + '\n'
                    for day in (22, 24, 25):
                        globals()['now'] = at_date(2026, 12, day)
                        try:
                            fake, _ = fake_inbox([date_issue(number, extra)])
                            rc, out, err = run_main(['ready', 'o/r'], fake)
                        finally:
                            globals()['now'] = fake_now
                        want = ((0, '', '') if day < 25
                                else (0, f'#{number} issue {number} [no priority]\n',
                                      f'triage: #{number}: test 4 not read\n'))
                        cases.append((
                            f'ready takes the later of two Not before lines, #{number} '
                            f'on day {day}', (rc, out, err), want))

                fake, _ = fake_inbox([date_issue(
                    46, '\n```\nNot before: 2030-01-01; next weekly run\n```\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready ignores a Not before line inside a code block',
                    (rc, out, err),
                    (0, '#46 issue 46 [no priority]\n',
                     'triage: #46: test 4 not read\n')))

                for number, extra in (
                        (47, '\n```\n~~~\n```\nNot before: 2030-01-01; next weekly run\n'),
                        (48, '\n````\n```\n````\nNot before: 2030-01-01; next weekly run\n'),
                        (49, '\n```make``` fails\nNot before: 2030-01-01; '
                             'next weekly run\n')):
                    fake, _ = fake_inbox([date_issue(number, extra)])
                    rc, out, err = run_main(['ready', 'o/r'], fake)
                    cases.append((
                        f'ready reads a Not before line after a code fence, #{number}',
                        (rc, out, err), (0, '', '')))

                fake, _ = fake_inbox([date_issue(
                    52, '\n~~~\nNot before: 2030-01-01; next weekly run\n~~~\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready ignores a Not before line inside a tilde code block',
                    (rc, out, err),
                    (0, '#52 issue 52 [no priority]\n',
                     'triage: #52: test 4 not read\n')))

                fake, _ = fake_inbox([date_issue(
                    53, '\n~~~\n~~~\nNot before: 2030-01-01; next weekly run\n')])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready reads a Not before line after a tilde code fence',
                    (rc, out, err), (0, '', '')))

                fake, _ = fake_inbox([date_issue(
                    50, '\nNot before: not-a-date; SECRET-REASON\n',
                    title='SECRET-TITLE', author={'login': 'stranger'})])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready trust gate hides an untrusted Not before line',
                    (rc, out, err, 'SECRET-TITLE' in out + err, 'SECRET-REASON' in out + err),
                    (0, '#50 untrusted intake\n', '', False, False)))
                accepted_numbers.clear()

                accepted_numbers.add(51)
                fake, _ = fake_inbox([date_issue(
                    51, '\nNot before: 2026-12-21; next weekly run\n',
                    author={'login': 'stranger'})])
                rc, out, err = run_main(['ready', 'o/r'], fake)
                cases.append((
                    'ready applies the date hold to an accepted outside issue',
                    (rc, out, err), (0, '', '')))
                accepted_numbers.clear()

                date_blockers = [
                    date_issue(16, '').copy(),
                    date_issue(17, '').copy(),
                    date_issue(18, '').copy(),
                    issue(101, '2026-12-18T00:00:00Z', 'Blocked-by: #16'),
                    issue(102, '2026-12-18T00:00:00Z', 'Blocked-by: #17'),
                    issue(103, '2026-12-18T00:00:00Z', 'Blocked-by: #18'),
                ]
                date_blockers[0]['body'] = 'Not before: 2026-12-21; next weekly run'
                date_blockers[1]['body'] = 'Not before: 2026-12-20; next weekly run'
                date_blockers[2]['body'] = 'Not before: 2026-02-30; next weekly run'
                fake, _ = ready_fixture(date_blockers)
                rc, out, err = run_main(['blockers', 'o/r'], fake)
                cases.append((
                    'blockers lists a Not before line as the reason',
                    (rc, out.splitlines(), err),
                    (0, ['#16 issue 16 [no priority] 1 behind: Not before 2026-12-21',
                         '#18 issue 18 [no priority] 1 behind: '
                         'Not before line has no valid date'], '')))

                wait_blockers = [
                    date_issue(19, '').copy(),
                    issue(104, '2026-12-18T00:00:00Z', 'Blocked-by: #19'),
                ]
                wait_blockers[0]['body'] = (
                    'Waits for: release o/t v1.0; calef looks again Monday')
                fake, _ = ready_fixture(wait_blockers)
                rc, out, err = run_main(['blockers', 'o/r'], fake)
                cases.append((
                    'blockers lists a Waits for line as the reason',
                    (rc, out.splitlines(), err),
                    (0, ['#19 issue 19 [no priority] 1 behind: '
                         'Waits for release o/t v1.0'], '')))
            finally:
                globals()['now'] = saved_now
        finally:
            globals()['gh'] = saved_gh
            trust.acceptance = saved_acceptance
            if saved_config is not None:
                os.environ[config.ENV] = saved_config
    current = datetime.datetime(2026, 12, 21, 12, 0, 0, tzinfo=datetime.timezone.utc)
    trusted = trust.Trust(members=frozenset({'calef'}), bots=frozenset(),
                          settings=settings['trust'])

    def release_issue(repo, number, labels_, body='', accepted=True, author=None):
        return {'ref': f'{repo}#{number}', 'repository': repo, 'number': number,
                'title': f'issue {number}', 'labels': [{'name': name} for name in labels_],
                'body': body, 'assignees': [], 'accepted': accepted,
                'author': author or {'login': 'calef', 'is_bot': False}}

    release_graph = {'issues': {
        'o/a#1': release_issue('o/a', 1, ('triaged', 'batching')),
        'o/b#1': release_issue('o/b', 1, ('triaged', 'batching')),
        'o/b#2': release_issue('o/b', 2, ('triaged',)),
        'o/c#1': release_issue('o/c', 1, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; next weekly run'),
        'o/c#2': release_issue('o/c', 2, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-25; next weekly run'),
        'o/c#3': release_issue('o/c', 3, ('triaged', 'needs-owner'),
                               'Not before: 2026-02-30; next weekly run'),
        'o/c#4': release_issue('o/c', 4, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; next weekly run'),
        'o/c#5': release_issue('o/c', 5, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; next weekly run'),
        'o/c#6': release_issue('o/c', 6, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; next weekly run'),
        'o/d#1': release_issue('o/d', 1, ('triaged', 'needs-owner'),
                               'Waits for: release o/t v1.0; calef looks again Monday'),
        'o/d#2': release_issue('o/d', 2, ('triaged', 'needs-owner'),
                               'Waits for: release o/t v2.0; calef looks again Monday'),
        'o/d#3': release_issue('o/d', 3, ('triaged', 'needs-owner'),
                               'Waits for: release o/t v1.0; calef looks again Monday\n'
                               'Waits for: calef at the bench; calef looks again Monday'),
        'o/d#4': release_issue('o/d', 4, ('triaged', 'needs-owner'),
                               'Waits for: `release o/t v1.0`; calef looks again Monday'),
        'o/d#5': release_issue('o/d', 5, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-25; later\n'
                               'Waits for: release o/t v1.0; calef looks again Monday'),
        'o/d#6': release_issue('o/d', 6, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; weekly\n'
                               'Waits for: calef at the bench'),
        'o/d#7': release_issue('o/d', 7, ('triaged', 'needs-owner'),
                               'Waits for: release o/t v1.0; calef looks again Monday\n'
                               'Waits for: calef at the bench'),
        'o/d#8': release_issue('o/d', 8, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; weekly\n'
                               '- Waits for: release o/t v2.0; calef looks again Monday'),
        'o/d#9': release_issue('o/d', 9, ('triaged', 'needs-owner'),
                               'Not before: 2026-12-20; weekly\n'
                               '> Waits for: release o/t v1.0; calef looks again Monday'),
        'o/d#10': release_issue('o/d', 10, ('triaged', 'needs-owner'),
                                'Not before: 2026-12-20; weekly\n'
                                '- Waits for: calef at the bench'),
        'o/e#1': release_issue('o/e', 1, ('triaged', 'needs-bench')),
        'o/f#1': release_issue('o/f', 1, ('triaged', 'needs-owner'),
                               'Waits for: release o/fail v1; calef looks again Monday'),
        'o/g#1': release_issue('o/g', 1, ('triaged', 'needs-owner'),
                               'Waits for: release o/t v1.0; calef looks again Monday',
                               accepted=False),
        'o/h#1': release_issue('o/h', 1, ('triaged',),
                               'Waits for: release o/t v1.0; calef looks again Monday'),
        'o/i#1': release_issue('o/i', 1, ('triaged',),
                               '```\nWaits for: release o/fenced v1.0; '
                               'calef looks again Monday\n```'),
        'o/j#1': release_issue('o/j', 1, ('triaged', 'needs-owner'),
                               'Waits for: release o/t v1.0; calef looks again Monday'),
    }, 'edges': [], 'cycles': [], 'order': {}}
    release_calls = []

    def release_gh(*args, input_text=None):
        release_calls.append(args)
        if args[:2] == ('api', '--paginate') and len(args) > 3 and args[2] == '--slurp':
            path = args[3]
            if path.startswith('repos/o/c/issues/6/'):
                raise Failure('comments unread')
            if path.startswith('repos/o/j/issues/1/'):
                raise Failure('comments unread')
            if path.startswith('repos/o/c/issues/4/'):
                return json.dumps([[{'user': {'login': 'calef'},
                                     'body': 'Needs: calef decides X'}]])
            if path.startswith('repos/o/c/issues/5/'):
                return json.dumps([[{'user': {'login': 'stranger'},
                                     'body': 'Ask: outsider'}]])
            return json.dumps([[]])
        if (args[:2] == ('api', '--paginate') and len(args) > 2
                and args[2].startswith('repos/')):
            if args[2].startswith('repos/o/fail/'):
                raise Failure('tags unread')
            return 'v1.0\n'
        if args[:1] == ('api',) and len(args) == 2 and args[1].startswith('repos/'):
            found = re.fullmatch(r'repos/([^/]+/[^/]+)/issues/([0-9]+)', args[1])
            if not found:
                raise Failure(f'unexpected gh call: {args}')
            key = f'{found.group(1)}#{found.group(2)}'
            issue = release_graph['issues'][key]
            author = issue.get('author') or {'login': 'calef', 'is_bot': False}
            return json.dumps({
                'body': issue.get('body') or '',
                'user': {'login': author.get('login'),
                         'type': 'Bot' if author.get('is_bot') else 'User'}})
        if args[:2] == ('issue', 'edit'):
            return ''
        raise Failure(f'unexpected gh call: {args}')

    saved_waiting = deps.waiting_graph
    saved_load = trust.load_trust
    saved_now = globals()['now']
    saved_gh = globals()['gh']
    try:
        deps.waiting_graph = lambda _settings, trusted=None, run=None: release_graph
        trust.load_trust = lambda _settings, run=None: trusted
        globals()['now'] = lambda: current
        globals()['gh'] = release_gh
        dry_out = io.StringIO()
        with contextlib.redirect_stdout(dry_out):
            dry_rc = main(['release-over', '--dry-run'])
        dry_lines = dry_out.getvalue().splitlines()
        dry_writes = [call for call in release_calls if call[:2] == ('issue', 'edit')]
        dry_reads = []
        for call in release_calls:
            if call[:1] != ('api',):
                continue
            if len(call) > 3 and call[2] == '--slurp':
                dry_reads.append(call[3])
            elif len(call) > 2 and call[2].startswith('repos/'):
                dry_reads.append(call[2])
            elif len(call) > 1 and call[1].startswith('repos/'):
                dry_reads.append(call[1])
        dry_tag_reads = [path for path in dry_reads if path.endswith('/tags?per_page=100')]
        dry_comment_reads = [path for path in dry_reads if '/comments?per_page=100' in path]
        dry_issue_reads = [path for path in dry_reads
                           if re.fullmatch(r'repos/[^/]+/[^/]+/issues/[0-9]+', path)]
        release_calls.clear()
        real_out = io.StringIO()
        with contextlib.redirect_stdout(real_out):
            real_rc = main(['release-over'])
        real_lines = real_out.getvalue().splitlines()
        real_writes = [call for call in release_calls if call[:2] == ('issue', 'edit')]
        usage_err = io.StringIO()
        with contextlib.redirect_stderr(usage_err):
            usage_rc = main(['release-over', 'o/r'])
        deps.waiting_graph = lambda _settings, trusted=None, run=None: (_ for _ in ()).throw(
            Failure('graph down'))
        failure_err = io.StringIO()
        with contextlib.redirect_stderr(failure_err):
            failure_rc = main(['release-over'])
    finally:
        deps.waiting_graph = saved_waiting
        trust.load_trust = saved_load
        globals()['now'] = saved_now
        globals()['gh'] = saved_gh
    cases.append((
        'release-over dry run lists the over holds and writes nothing',
        (dry_rc, dry_lines, dry_writes, dry_tag_reads, dry_comment_reads, dry_issue_reads),
        (0, ['would release o/a#1 batching',
             'would release o/c#1 needs-owner',
             'would release o/c#5 needs-owner',
             'would release o/d#1 needs-owner',
             'would remove o/d#1 wait line',
             'would release o/d#4 needs-owner',
             'would remove o/d#4 wait line',
             'would remove o/d#5 wait line',
             'would release o/d#9 needs-owner',
             'would remove o/d#9 wait line',
             'would remove o/h#1 wait line',
             'release-over: 11 holds'], [],
         ['repos/o/t/tags?per_page=100', 'repos/o/fail/tags?per_page=100'],
         ['repos/o/c/issues/1/comments?per_page=100',
          'repos/o/c/issues/4/comments?per_page=100',
          'repos/o/c/issues/5/comments?per_page=100',
          'repos/o/c/issues/6/comments?per_page=100',
          'repos/o/d/issues/1/comments?per_page=100',
          'repos/o/d/issues/4/comments?per_page=100',
          'repos/o/d/issues/9/comments?per_page=100',
          'repos/o/j/issues/1/comments?per_page=100'],
         ['repos/o/d/issues/1', 'repos/o/d/issues/4', 'repos/o/d/issues/5',
          'repos/o/d/issues/9', 'repos/o/h/issues/1'])))
    cases.append((
        'release-over releases only over holds',
        (real_rc, real_lines, real_writes),
        (0, ['o/a#1: release batching',
             'o/c#1: release needs-owner',
             'o/c#5: release needs-owner',
             'o/d#1: release needs-owner',
             'o/d#1: removed wait line',
             'o/d#4: release needs-owner',
             'o/d#4: removed wait line',
             'o/d#5: removed wait line',
             'o/d#9: release needs-owner',
             'o/d#9: removed wait line',
             'o/h#1: removed wait line',
             'release-over: 11 holds'],
         [('issue', 'edit', '1', '-R', 'o/a', '--remove-label', 'batching'),
          ('issue', 'edit', '1', '-R', 'o/c', '--remove-label', 'needs-owner'),
          ('issue', 'edit', '5', '-R', 'o/c', '--remove-label', 'needs-owner'),
          ('issue', 'edit', '1', '-R', 'o/d', '--remove-label', 'needs-owner'),
          ('issue', 'edit', '1', '-R', 'o/d', '--body', ''),
          ('issue', 'edit', '4', '-R', 'o/d', '--remove-label', 'needs-owner'),
          ('issue', 'edit', '4', '-R', 'o/d', '--body', ''),
          ('issue', 'edit', '5', '-R', 'o/d', '--body', 'Not before: 2026-12-25; later'),
          ('issue', 'edit', '9', '-R', 'o/d', '--remove-label', 'needs-owner'),
          ('issue', 'edit', '9', '-R', 'o/d', '--body', 'Not before: 2026-12-20; weekly'),
          ('issue', 'edit', '1', '-R', 'o/h', '--body', '')])))
    cases.append((
        'release-over refuses extra arguments and reports an unread graph',
        (usage_rc, failure_rc, failure_err.getvalue().strip()),
        (2, 1, 'triage.py: graph down')))

    def single_release(body, fresh_answer, labels_=('triaged',)):
        issue = release_issue('o/x', 1, labels_, body)
        graph = {'issues': {'o/x#1': issue}, 'edges': [], 'cycles': [], 'order': {}}
        writes = []

        def run(*args, input_text=None):
            if args[:2] == ('issue', 'edit'):
                writes.append(args)
                return ''
            if args[:2] == ('api', '--paginate') and len(args) > 2:
                if args[2].startswith('repos/o/t/tags'):
                    return 'v1.0\n'
                if len(args) > 3 and args[2] == '--slurp':
                    return json.dumps([[]])
            if (args[:1] == ('api',) and len(args) == 2
                    and args[1] == 'repos/o/x/issues/1'):
                return fresh_answer
            raise Failure(f'unexpected gh call: {args}')

        out = io.StringIO()
        saved_waiting = deps.waiting_graph
        try:
            deps.waiting_graph = lambda _settings, trusted=None, run=None: graph
            with contextlib.redirect_stdout(out):
                rc = release_over(settings, run=run, trusted=trusted, current=current)
            return (rc, out.getvalue().splitlines(), writes)
        except Failure as err:
            return (1, str(err), writes)
        finally:
            deps.waiting_graph = saved_waiting

    wait_body = 'Waits for: release o/t v1.0; calef looks again Monday'
    trusted_author = {'login': 'calef', 'type': 'User'}
    for name, fresh_answer, want in (
            ('a null body is taken as empty',
             json.dumps({'body': None, 'user': trusted_author}),
             (0, ['release-over: 0 holds'], [])),
            ('an untrusted author leaves the body alone',
             json.dumps({'body': wait_body, 'user': {'login': 'stranger', 'type': 'User'}}),
             (0, ['o/x#1: body not edited: author is not trusted', 'release-over: 0 holds'], [])),
            ('a non-JSON answer fails',
             'not json', (1, 'o/x#1: the issue answer is not JSON', [])),
            ('an answer that is not a dict fails',
             '[]', (1, 'o/x#1: the issue answer is malformed', [])),
            ('a body of the wrong type fails',
             json.dumps({'body': 5, 'user': trusted_author}),
             (1, 'o/x#1: the issue answer is malformed', [])),
            ('a user of the wrong type fails',
             json.dumps({'body': wait_body, 'user': None}),
             (1, 'o/x#1: the issue answer is malformed', [])),
            ('a trusted author removes the wait line',
             json.dumps({'body': wait_body, 'user': trusted_author}),
             (0, ['o/x#1: removed wait line', 'release-over: 1 holds'],
              [('issue', 'edit', '1', '-R', 'o/x', '--body', '')]))):
        cases.append((f'release-over fresh body read: {name}',
                      single_release(wait_body, fresh_answer), want))
    def comment_run(answer):
        def run(*args, input_text=None):
            if args[:3] == ('api', '--paginate', '--slurp'):
                return answer
            raise Failure(f'unexpected gh call: {args}')
        return run

    comment_results = []
    for answer in (
            'not json', '{}', json.dumps([{}]), json.dumps([[1]]),
            json.dumps([[{'user': {}, 'body': 'x'}]]),
            json.dumps([[{'user': {'login': 'calef'}}]]),
            json.dumps([[{'user': {'login': 'calef'},
                          'body': '```\nAsk: fenced\n```\nplain'}]]),
            json.dumps([[{'user': {'login': 'calef'},
                          'body': 'text\n'
                                  'Waits for: release o/t v1.0; calef looks again Monday'}]])):
        try:
            comment_results.append(_comment_wait('o/r', 1, comment_run(answer), trusted))
        except Failure as err:
            comment_results.append(str(err))
    cases.append((
        'release-over comment waits refuse malformed answers and read wait lines',
        comment_results,
        ['the comments answer is not JSON', 'the comments answer is not a list',
         'the comments answer is malformed', 'the comments answer is malformed',
         'the comments answer is malformed', 'the comments answer is malformed',
         False, True]))
    cases.append(('stale restores gh', globals()['gh'] is real_gh, True))
    cases.append(('selftest restores trust acceptance',
                  trust.acceptance is real_acceptance, True))
    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'triage.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'triage.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
