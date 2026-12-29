#!/usr/bin/env python3
"""One unattended round of the fleet: start the work that waits on this host, then the hourly
sweep when it is due, then seat repository owners.

`script/orchestrator` imports this module for `pass`, `take` and `status`; it is not a command. A
pass calls no model, except in the small run that asks a held provider, and it waits for no other
run. It starts, in this order, the plan and final reviews that
wait, the junior hand-offs that wait (highest level first, then oldest), the starts that the
launcher queued, the
seniors for the juniors that ended and that nobody took, the Claude Sonnet seniors that are
due, the seniors for the lanes whose senior ended with nothing to wait for, the sweep that is due,
the watch runs that ended runs ask for, then, once it has asked whether new work waits ("NEW
WORK"), a repository owner in each repository that passes the seating tests of
`skills/queue/SKILL.md` ("Seating owners"), within the limits below. A person runs it, or the timer that `script/orchestrator timer on` installs;
nothing here starts, enables or installs a unit.

THE FILES, in the folder of the orchestrator's state file, created 0600. `pass.lock` is held by the
one pass that runs, or for a moment by a `take`. `pass.json` holds `hand_offs`, per session `at`,
the time of its last failure (an entry with no record left is dropped); `starts`, the times of the
last 24 hours' starts; `sweep`, `at`, the time a pass last tried to start a sweep, or empty;
`watches`, per pull request `at`, the time a start of a watch run last failed; `returns`, per ended
junior session `ended`, the end it is about, `at`, `step` (`releasing`, `started`, `resting` or
`done`), `failures`, for `releasing` and `started`, `written`, the time the pass writes on the lane
line with `none`, and, for an end that `take` claimed, `taken`, the time of the claim, and `seen`,
true once a pass read that the owner line no longer names the junior; `sonnets`,
per pull request with a trusted `STOP sonnet-fallback`, `event`, `since` and `at`, `failed` once a
start was refused, and `asked` once a pass asked
(`script/orchestrator_sonnets.py`); `opus_issues` and the per Opus lane entries of `sonnets` stay
for nifeos/agent_workflow#867, and no pass writes them now; `repositories`, the list of
repositories with a ledger, as `at` and `names`, or empty; `seats`, per repository `at`, the time a
pass last tried to seat it or failed to read it, and, for a seat of the second round, `triage`, the
time of the repository's place before that seat; `capped_seats`, per session of a seat, the time a
pass last found that the cap may have stopped it; `checked`, per repository `at` and `activity`,
written when the full check found no work, with `cap`, true, when the cap dropped a ready or an
untriaged issue there; `untriaged`, per repository `issues`, the digest of the untriaged issues and
the lapsed claims of its last seat, `seats`, how many it has had for that digest, `at`, the time of
the newest, and `claims`, the lines of lapsed claims kept for that digest: the last complete read's,
with each fresh line a partial read sees replacing the stored line of its number and the other
stored lines staying; and `holds`, `since`, the time from which failed seats count, and
`repositories`, per repository `since`, `issue` (its hold issue, or null) and `tried` (the time the
issue last could not be written, or null). `seats`, `checked` and `untriaged` drop every name that
is not in a list that has names; the names under `holds` stay. `idle`, there only while one is under
24 hours old, holds per pull request, in lower case, the times of the starts of the idle lanes.
`review_asks`, there only while the board holds one of them, holds per pull request, in lower case,
the time of the wait line whose review a pass asked for. `remainders` holds, per issue that only
merged pull requests hold, `merged`, its newest merge, and `seated`, the time of the start of its
last seat, or null ("THE SEATS"). `blockers` holds, per issue in lower case, `at` and `seats`,
there only while under `BLOCKER_HOURS` old. `standing.json` (0600) holds the standing lanes that
`script/orchestrator_unstarted.py` writes and `script/orchestrator status` prints. A pass notes
`no-output <n>` when `n` live runs have given no output for `SILENT_MINUTES` minutes
(`script/orchestrator_silent.py`), computed from host files before the gate and early ends; this
adds no GitHub read. `sweep_counted`,
there once a pass read the report of an ended sweep, holds the session of the last one.
`new_work_held_since` and `new_work_held_at`, there from a read of the gateway's status that said
new work waits until one that says it starts, hold the time of the first read of those in a row and
of the newest ("NEW WORK"); a pass that would ask and has no `new_work_status` removes both, so that
a key added again starts the hours afresh. It
is written through a temporary file and `os.replace`.
`pass.log` has one line for each pass, and `chain.log` one for each chain ("THE CHAIN"). The
folder also holds `findings.json` (0600), written by `agents/repo-owner/scripts/findings.py`, the
state of the daily wait check. A
`pass.json` that cannot be parsed refuses the pass, because
the count of starts is unknown. A pass that holds the lock and fails writes `<time> pass: failed
<error>` there and exits 1. The folder `pass-briefs/` (0700) holds one brief for each repository a
pass seated, `<owner>--<repository>.md` (0600), `sweep.md` (0600) for the sweeps,
`watch--<owner>--<repository>--<N>.md` (0600) for each watch run, `return--<session>.md` (0600) for
each junior a pass returned a senior to, and `sonnet--<owner>--<repo>--<N>.md` (0600) for each
Sonnet senior; the files for the left-over Opus seniors of a lane and of an issue go with
nifeos/agent_workflow#867; and
`idle--<owner>--<repo>--<N>.md` (0600) for each senior of an idle lane; each stays, because a
queued start keeps its path and reads it later. `drain-<pid>-<n>.log` (0600) holds the output of the
`n`th `drain` of the pass whose process is `<pid>`. The pass removes it when the command has ended,
and leaves it otherwise.

THE STEPS, in order. The hand-offs, the returns, the Claude Sonnet seniors and the idle lanes (with
the review asks) order the open pull requests they start or ask for by level, highest first, then
by the order of that step. A pull request's level is that of the most urgent open issue it closes,
is part of, or lets go on; one that names no open issue, or whose level cannot be read, counts as
medium (`PULL_LEVEL_DEFAULT`). A pass that orders two or more pull requests reads the waiting graph
once, and the hand-off and return steps also read the open board once. A step that ends the pass
writes its line and exits 0. Take the lock, or print
that a pass is running. End when the fleet is paused (`paused`). End when the checkout that holds
the launcher is on a branch other than `main` (`on-branch`) or cannot be read (`checkout-unread`),
since a run would start with that branch's launcher, roles and hook; a dry run reports any branch,
`main` too, or `checkout-unread`, and goes on. Run `script/stable_worktree move`, which detaches a
`main` that has no change and no commit of its own, and calls any other `main` a branch. End when it
moved the checkout (`checkout-moved`, since this process has the old code), did not end in time
(`move-timeout`), found changes (`checkout-changed (<files>)`) or a branch (`on-branch`), or failed
(`move-failed`); `already at` and any other `not moved` go on. A change of the executable bit alone
is no such change: `move` puts the recorded modes back, and the pass notes `modes-restored <count>`.
The second pass in a row that ends `checkout-changed` also writes one line to `pass.log`, with
`ORCHESTRATOR`, the files and the time of the first, and `script/orchestrator status` prints the same
for as long as it lasts (`checkout_changed`).
Seats, sweeps, watch runs and the reviews' `review_wait` start from the checkout that `run_root`
gives, not from this one, so a checkout that a session keeps behind holds none of them back. When
the first of them is about to start, the pass asks `script/stable_worktree make`, once. `following
stable` gives this checkout, whose launcher then goes to the promoted commit by itself. `worktree
<path>` gives the worktree of `origin/main` at that path, when the path is absolute, ends in 40
hexadecimal digits and is a directory. Anything else gives none: the pass notes `worktree-failed
(<message>)`, starts no review, sweep, watch run or seat, and rests nothing for it. The pass
itself, its hand-offs, its queued starts (a queued seat or sweep included) and the seniors it
returns use the code of this checkout. After a move that goes on, the state is read again, and a
fleet paused meanwhile ends the pass (`paused`). Then report a hold on the provider and, when it is
due, ask the provider again ("THE CREDIT"). End when no slot is free (`slots-full`). When no
review, hand-off or queued start waits and every free slot is spoken for, end without a read of
GitHub (`seat-slots`), unless a sweep is due or an ended junior waits to be returned to. A ledger
that cannot be read fails the pass before anything starts. End on the daily limit (`daily-limit`,
`[pass] starts_per_day`). Every pass that read its memory and policy, one that ends early too, says
on its line when starts come back, after `credit <word>` and `kept <n>`: `starts <n>/<limit>, back
<time>` at the limit, `starts <n>/<limit>, seats back <time>` from the share at which seats stop
("THE SEATS"), and `starts <n>/0`, with no time, under a limit of 0. The time is the earliest one,
since starts made in the meantime move it back. End on `credit-<word>` when the word allows nothing
and no review waits: reviews run on the Claude subscription, save the final review of a low-risk
pull request (`script/review_wait`, "THE CLASS"), so the word of the fleet's provider does not stop
the others. End when GitHub's hourly GraphQL or REST allowance is under `GITHUB_FLOOR`
(`github-low`) or cannot be read (`github-failed`).

THE REVIEWS. When a review waits and does not rest after a failure, run `script/review_wait next`
of the checkout that `run_root` gives, once, so that the shepherd that follows a review uses it too.
With no such checkout the pass starts no review, counts no start, and goes on. It takes no count of
its own, so when fewer starts are left in the day than it could make, the pass ends (`daily-limit`)
without it. Each start is counted before the command runs, and those that did not happen are taken
back. The pass prints `review <pull request>` for each start and tallies `review-dropped (<pull
request> <cause>)`, `review-failed (<last line>)` for an exit other than 0, and `review-timeout`,
which keeps the count. Then the pass ends on `credit-<word>` when the word allows nothing.
Later in the pass `script/orchestrator_idle.py` queues a review that a lane waits for and that
nobody asked for ("THE REVIEWS" there), and the line of the pass then counts `review-asked`,
`review-ask-held`, `review-ask-parked` or `review-ask-failed`.

THE HAND-OFFS. Run `script/opencode_junior junior-start` for each record while a slot is free and
the limits allow one more. `junior-start` makes every check itself; `TABLE` below says what each of
its refusals does to the pass. A refusal of the host or of a person (`STOPS`) ends the pass. While
no role of the launcher runs on a `vercel/` model ("THE CREDIT"), a refusal that begins
`no start on ` is one of a session that began on Vercel: it stops only that hand-off, which waits
and is asked again by each pass.

THE QUEUED STARTS. Unless the hand-offs stopped for a reason in `STOPS` other than `behind-queue`,
which means that a queued start has the earlier deadline, run `script/opencode_junior drain` once
for each queued start while a slot is free, the day has a start left and the credit word allows one.
The command runs in a session of its own and is never stopped, since it may be the parent of a run
by then. A detached entry gets `START_SECONDS` and any other 30 seconds. The pass prints
`queued <session> <lane>` for each start, or `queued foreground <lane>` for one that still runs. The
step ends when the queue is empty, when the launcher's next entry waits (`queue-waits`), when a
start fails (`queue-failed`) and when a command still runs (`queue-timeout` for a detached one and
`queue-foreground` for another, each with the path of its log). Before the first `drain` the pass
looks for opencode (`host-refused`), since `drain` takes the entry off the queue before the launcher
does. A refusal of the host or of a person (`paused`, `host-refused`) ends the pass, so that no seat
meets the same refusal. A stop in `STOPS` of the hand-offs ends the pass here too.

THE RETURNS. A pass does what the junior-waiter row of "Routing" says, for the lanes that row lets
it start, after the queued starts and before the sweep; it calls no model and waits for nothing. It
takes, highest level first, then oldest end, each session of a `junior-engineer` that ended
between `RETURN_MINUTES` and
`RETURN_HOURS` ago, whose pull request belongs to a ledger owner, that `returns` does not mark done,
and that nothing else on this host moves: no live session, the junior's own included, and no queue
entry or hand-off names the pull request, the launcher of the junior's parent does not run, and no
other run works in the junior's worktree (a live row or a running launcher whose directory it is).
These names are compared in lower case. It looks once more, just before it releases the lane.

An agent that routes an ended junior itself, such as a sweep's shepherd, runs
`script/orchestrator take <session>` first. Under `pass.lock` it looks for a record or a run that
has the lane, and else writes the record of this end as `done` with `taken`, so that no pass takes
it; a second `take` is refused for `RETURN_MINUTES`. A pass keeps that record until its `taken` is
`RETURN_HOURS` old, however old the end is. Its answer is `taken`, `left` or `untracked` (`take`).
The agent then has `TAKEN_MINUTES` to start the senior. When none that names the pull request
started since `taken`, a pass takes the end as one that nobody took (`untaken`): it returns the lane
or names it as `return-held`, and the record it writes holds no `taken`, so one `take` leads to one
such return. A senior that a shepherd started with the `subagent` tool has no session state, so the
owner line decides there: when it no longer names the junior, the pass starts nothing, keeps
`taken`, which holds the watch runs off the lane, and adds `seen`, so that no later pass reads it
again.
So a return does not wait for a sweep. One query reads every candidate's pull request. A pull
request that GitHub does not know fails that query, so the pass then reads each one alone and holds
the unknown one (`return-held <pull request> (unknown to GitHub)`); its record stays as it is. A
pull request that is closed or merged ends the matter; so does a body with no owner line
(`return-held (no owner line)`), or an owner that is no longer the junior's, save a line that is
still the pass's own: `none`, with exactly the record's `written`. A pass starts only a Flash senior
on a lane that a Flash or a Claude Opus engineer specified, and holds the others, leaving the line,
as `return-held <pull request> (<why>)`: `claude lane`, `unknown parent`, `too many labels` (100
labels), `no event twice` (below), `sonnet fallback` (a comment line `STOP sonnet-fallback`, or over
100 comments), `no worktree` and
`over the limit` (`RETURN_LIMIT` senior starts on the pull request in 24 hours). A lane held as
`sonnet fallback` is the next step's. Where the line is the pass's own, the hold writes the junior's
owner back in the same pass, as giving up does below, and then counts `return-held`; when that edit
fails, the record stays `releasing` for the next pass.

A junior that printed no event after its start is started once more: its launcher ends it and hands
it off again (`hand_on` in `script/opencode_junior`), so the hand-offs of the next pass start it and
no senior returns to it. When it was not the first run of its lane that ended so in 24 hours,
nothing is handed off, and the pass holds the lane as `no event twice`, before any other reason;
`take` refuses it too, and the sweep does not route it.

For each other one, while a slot, the daily limit and the credit allow, the pass takes the brief
from `script/opencode_junior wait <session> --timeout 0` and adds a last line that repeats the rule
of "Ready and arm" in agents/senior-engineer.md, or, for a pull request labelled `needs-architect`
or `needs-bench`, refuses both (`return-failed` and a rest when the waiter fails); writes the record
as `releasing`; reads the body again and sets the owner on the lane line to `none` (only that line
changes, and an empty body is never written); and runs
`start --agent senior-engineer --parent <the junior's parent> --detach --pull-request`, printing
`return <session> <pull request>`. A start that was queued adds no failure. Any other result adds
one failure. Except after a start, the step ends and no sweep and no seat starts. A failed end is
tried again after `HAND_OFF_MINUTES`. A ledger that cannot be read at this step counts
`return-ledger-unread` and ends the pass's starts.

A released lane is followed until somebody writes its line: a senior can end before it takes the
lane, for example when the provider refuses its first request. After a start the record is
`started`; it and a `releasing` one stay candidates whatever their age, and a pass reads the pull
request once no session that names it runs. A line that is not the pass's own ends the matter. On
the pass's own line, a `started` record, or a senior that started at or after `written`, means that
the senior ended without taking the lane: the pass writes the junior's owner back and starts
nothing. Otherwise the start is tried again. At `RETURN_TRIES` failures, or when a `releasing` end
is `RETURN_HOURS` old, the pass writes the owner back too, on its own line only, save that a third
failure that finds such a senior makes the record `started`. Each time it counts `return-given-up
<pull request>`; a failed edit keeps the record for the next pass. Writing an owner back needs no
slot and no start once the pass gets this far; one that ends before this step (`slots-full`,
`daily-limit` or `credit-<word>`) leaves it for a later pass.

THE IDLE LANES. After the Claude seniors and before the sweep, a pass starts the next Flash senior of
each open draft that is due per `script/orchestrator_idle.py`, "THE RULE": its last senior on this
host ended and left nothing to wait for, with no `WAITING`, `STOP` or open `Ask:`, no comment that
another account edited, no hold in its labels or body, and an owner line that names nobody else. A
pass starts these lanes highest level first and then oldest end, and asks for their reviews highest
level first and then oldest wait line first. A label `parked` holds, and so does `blocked` outside
`SWEEP_SETS_BLOCKED`. It waits ten minutes after
a senior that ended within 24 hours, and 60 quiet minutes after one that ended over 24 hours ago. A
wait, in a `WAITING` or `Blocked-by:` line, whose named items have all ended
(`script/sonnet_fallback.py`, "WHAT ENDS A WAIT") holds nothing; an item that is an open pull
request of the board is not read and holds the lane. When GitHub does not answer for an item, the
pass's line has `idle-wait-unread 1 (<pull request>)`. It puts a clean worktree on no branch back on
the branch before the start, and counts `idle-loose 1 (<pull request>)` when it cannot. It leaves
the owner line as it is, starts none within `SUBAGENT_MINUTES` of a `subagent` senior that has no
session state and does not count as ended (`script/orchestrator_idle.py`, "THE RULE"), and starts at
most `IDLE_RETURNS` on one pull request in 24 hours, within `RETURN_LIMIT` senior starts of any
kind. It prints `idle <session> <pull request>` for each, and `idle-held <pull request> (over the
limit)` in each pass while only a limit holds the lane, or `idle-held <pull request> (no event
twice)` when its last senior printed no event and was not the first run of its lane to end so in 24
hours. It starts none on a lane whose review is on the list, or that the same pass queued. When the
step starts nothing, the pass's line has `idle-skipped 1 (<reason>)` (`script/orchestrator_idle.py`,
"THE RULE"). The same step writes the standing lanes to `standing.json`, with the reason
(`script/orchestrator_unstarted.py`).

THE SONNET SENIORS. After the returns and before the sweep, a pass starts the Claude Sonnet senior
of each lane that is due, or releases the lane for the next pass (`script/orchestrator_sonnets.py`,
"THE SONNET SENIORS"). `classes` and `security` are None at any `claude_seniors`, so a lane with
the STOP is a `sonnet` lane whatever its class and no Opus lane exists; over a `claude_seniors` of
0 the step still rests its Sonnet starts after a refusal (`claude-rests`). A named wait that has
ended makes the lane due too; an item of it that cannot be read leaves the lane, and the pass's
line has `claude-wait-unread 1 (<pull request>)`. When only a person
or another agent can clear what stops a start, the step asks on the pull request
(`script/orchestrator_asks.py`).

THE SWEEP. The hourly sweep of `skills/queue/SKILL.md` ("The hourly sweep") starts after the queued
starts and before the seats, when a slot is free, the day has a start left, the credit word allows
one and a sweep is due. It needs one slot, and may take the one kept for a seat's lane. The previous
sweep is the newest opencode `shepherd` launch row of the agent ledger whose session state names no
`pull_request`. A sweep is due unless, by the first that holds: a `shepherd` start without a pull
request is queued (`sweep-queued`); the previous sweep still runs (`sweep-runs`); its start does not
parse or is over a minute in the future (`sweep-unread`); it began under `SWEEP_MINUTES` ago
(`sweep-later`); or a pass tried to start one under `REST_MINUTES` ago (`sweep-rests`), since a
start that fails leaves no ledger row. The pass writes the brief `sweep the board` to
`pass-briefs/sweep.md`, runs `start --agent shepherd --detach` with the launcher of the checkout
that `run_root` gives, in it, and prints `sweep <session>`. The line of the pass counts why none
started, except `sweep-later`, for which a dry run prints nothing either. A start that does not
answer with a session ends the pass. A ledger that cannot be read at this step counts
`sweep-ledger-unread` and ends the pass too, with what it had started.

THE WATCH RUNS. A pull request that is ready, with checks that still run, needs a shepherd that
waits on it and arms it ("The watch run" in `skills/queue/SKILL.md`), which a run asks for with a
line `WAITING watch <owner>/<repo>#<N>` in its last message. A pass starts that run after the sweep
and before the seats, with the slots that are not spoken for, and hands the rest to the seats. A
pass that started a sweep, or in a dry run would, starts none, since that sweep's report comes
next. The step reads nothing unless two slots are free beyond those spoken for, the day has a start
left and the credit word allows one.

It reads the last message in the session states on this host and no comment on GitHub. The sources
are the states of a `shepherd`, a `senior-engineer` or a `lane` that ended with exit 0 at most
`WATCH_MINUTES` ago, oldest first. A source that ended before the previous sweep began is left out,
since that sweep read the whole board later; when the start of that sweep does not parse, there is
no target. A line is read after `strip(' \\t*`-')`, and one that begins `WAITING watch ` must match
`WAITING watch <owner>/<repo>#<N>` whole, with an owner of the ledger and at most 9 digits with no
leading zero. A source whose state has a pull request may name only that one, else one with an issue
only pull requests of its repository, else a shepherd any and a senior none. A line that fails any
of this is counted `watch-refused`, with none of its text. Of the different pull requests of one
source the first `WATCH_LIMIT` count and each further one is counted `watch-over-limit`. A pull
request is dropped when another session state names it that still runs or started since the source
ended, when the launcher of the source runs, when a queue entry or a hand-off names it, or when the
record of `returns` for the end of a junior that names it has the step `releasing` or a `taken` not
before the source ended. One that
`WATCH_RUNS` shepherd runs have had in 24 hours is counted `watch-held`, which ends a loop. GitHub
ignores letter case in these names, so every comparison of a pull request or a repository in this
step, the keys of `watches` included, is of lower-case forms; the start, the brief and the printed
line keep the spelling of the line that came first.

A failed start is recorded in `watches` of `pass.json` and that pull request rests
`HAND_OFF_MINUTES` (`watch-rests`); normally the next sweep names it first. The step stops with
`watch-owner-cap` when `per_owner`, less the live runs whose owner is `none` before the first start
of the step, less the watch runs it has started, is under 2. Each start writes the brief
`watch <owner>/<repo>#<N>`, runs `start --agent shepherd --detach --pull-request` with the
launcher of the checkout that `run_root` gives, in it, and prints `watch <session> <pull request>`.
A start that is queued ends the pass's starts, as one that fails or times out does. A ledger that
cannot be read counts `watch-ledger-unread` and ends them too. The pass reads nothing of the pull
request and writes no row of the ownership table.

THE TRIAL REVIEWS. After the watch runs, or the sweep of a pass that starts no watch run, a pass
runs `script/trial_review.py next` of the checkout that `run_root` gives when a pair of the trial of
nifeos/agent_workflow#762 is due (`script/trial_review.py`, "THE RUNS"), within the limits of a
watch run. It reads the pairs from a file of the host and asks GitHub nothing. It prints `trial
review <pull request>` for a start, and tallies `trial-waits (<why>)`, `trial-failed (<message>)`
and `trial-timeout`, which keeps the count of the start. None of these ends the pass.

THE OPUS SENIORS OF ISSUES. No pass runs this step now: `Round.opus_issues` and
`script/orchestrator_opus_issues.py` go with nifeos/agent_workflow#867. When it ran, after the
watch runs and before the seats, over a `claude_seniors` of 0 in `[host]`, a pass started at most
one Claude Opus senior for a security issue that has no pull
request: the label `security`, set by a trusted account, was the proof of its class
(`script/orchestrator_opus_issues.py`, "WHAT IT DOES"). It came after every lane under way and the
slots kept for waiting work, and before new seats, since one seat starts several lanes. It needed
one slot, proved at most 5 issues in a pass, and started at most 2 runs for one setting of the
label, then asked on the issue. It cost one search request in each pass that had a slot free, and
for each issue it proved the reads of the seating tests.

THE SEATS. The slots spoken for come off the slots that seats may use: one for each queued start,
for each review that waits and does not rest, and for each running seat that has no lane, because
work that already waits and the first lane of a seat keep their slots. What waits starts first and
may take the slot kept for a seat's lane. A pass ends this step with `seat-slots` while fewer than
`SEAT_SLOTS` slots are free, with `daily-limit` or `credit-<word>` at those limits, with
`seat-daily-limit` once `SEAT_SHARE_PERCENT` (80) percent of `starts_per_day` are used, rounded up,
so that the rest of the day's starts finish work that is already open (reviews, juniors, queued
starts, returns, Claude seniors, sweeps and watch runs; a seat that is already queued still starts),
and with `github-failed
<message>` when a read fails; what already started stays started. It reads the repositories that
have a ledger (kept `REPOSITORIES_MINUTES`), the lease issue, and one probe query for each
`PROBE_SIZE` repositories that counts the ready and held issues, the open issues and the open pull
requests and gives the newest update, the repository's activity, and the `STARTABLE_ISSUES` oldest
ready issues. The pass reads the other ready issues of a repository that has more in a query of its
own, `READY_PAGE` at a time (`ready_query`), so that all of them are read. Such an issue is
startable when it has no assignee, no label of `[labels]` `holds`, `closed` or `ignore`, and no
open issue that blocks it; it has been
startable since the newest of its creation, its labellings with a `ready` label, the removals of a
`holds` label, its unassignments and the closings of its blockers (`startable_since`). A
`Not before:` line in its body outside fenced code holds it from being startable until that day
begins in UTC, and a line with no valid date holds it too; on the day and after it, the startable
time counts from the day's beginning in UTC. The probe
also reads its body and its Priority field, and its level is the
Priority in force (`triage.priority_for`). The pass drops a repository that has a
seat running or queued (`seated`), has a live lease (`leased`), rests (`resting`: `REST_MINUTES`
after an attempt or a seat, and `IDLE_REST_MINUTES` after a seat that failed or started no lane,
save one that the cap stopped), has not changed since the full check found no work (`nothing-new`:
`RECHECK_MINUTES`, or `CHANGED_MINUTES` whatever changed), or has nothing counted (`no-work`); save
a repository with a due `main-red` issue or a blocker of open work, which is never dropped for
`resting`, `nothing-new` or `no-work`. The others are taken one at a time, by their best startable
issue (`best_startable`): the
Priority of an issue in `best_startable` is its effective Priority from `deps.waiting_graph`, the
highest Priority of itself and every open issue behind it through the chain and across the trusted
organizations, the field on GitHub unchanged; an issue behind that carries `needs-bench` or
`needs-architect`, or is the cleanup issue, does not count and is not walked through. The highest
rank comes first, where the rank is that of its level in `triage.LEVELS`, or below all of them with
no Priority, and each full 24 hours that it has been startable raises a rank below `high` by one, up
to `high`. Among equals, more
issues behind come first, then the earliest `since`. The graph is read once in a pass and cached,
and its read is the one cached read of the graph the order costs; a failed read does not end the
step: the pass notes `waiting-unread <message>` and orders by each issue's own Priority. Each cycle
of `waiting_graph` is added once to the pass's notes as `circle <ref> -> <ref> -> <ref>`, with
`a private repository` in place of the ref of a private issue; `triage.py ready` for that repository
has the refs. Repositories with no
startable issue come after all of these: one never tried first, then by the newest of the attempt
and the seat, the longest ago first. A seat that the second round below started writes `triage` in
its entry of `seats`: the repository's place before it, which is the `triage` of the entry that it
replaces, else the newest of the earlier attempt and seat, else the time of this attempt. While the
newest entry has it, an issue there that was startable by the end of the first seat that ended
after the entry's `at` counts as startable from that time when that is earlier; its rank still
comes from its own days. Such a seat
does not rest its repository when it was the newest to end, exited 0, and an issue there has been
startable only since after the pass started it. For
each seat of a repository with a startable issue, the line of the pass has
`waited <repository>#<number> <minutes>m` for the oldest one. A repository qualifies for a ready
issue that passes tests 1 to 4 of the launchable test, for an ask that waits on the owner or, when
it has neither, for an untriaged issue that an owner can act on (`triage.for_owner`). A repository
also qualifies for a lapsed claim: an accepted assigned issue whose standing claim has lapsed
(`triage.lapsed_claims`), read from the issues that the second round or the step of the security
issues already read, in one GraphQL read when one of them has an assignee and no read when none has;
on a refused read the pass counts `lapsed-unread` with the repository or per unread number and loses
no other seating of that repository; a lapsed claim joins the `untriaged` digest and the
`UNTRIAGED_SEATS` rest, and the seat's brief names no lapsed claim.

A repository also qualifies for a remainder: a ready issue that the probe finds startable, whose
lane the cap admits, that is not the cleanup issue, that no edge of the graph blocks, and that only
merged lane pull requests of the trusted organizations refuse (`deps.merged_parts`). Its since is
the later of the time that the probe gives it and its newest merge. It is due when no seat counts
for it, when its since is later than the start of that seat, or when that start is `REMAINDER_DAYS`
(7) days old or older. A seat that ended with an exit other than 0 does not count, since it may
have read nothing. An issue that is not due raises no rank, gives no `waited` and lifts no rest.
A startable issue comes first, and its seat is told of no remainder. Without one, the due and
accepted remainders give the repository one seat, before its asks, and the brief has
`REMAINDER_BRIEF` with a line for each, except where a due `main-red` issue is seated.

So there are two rounds over the candidates
in the same order: the first for ready issues and asks, the second, over those it found nothing in,
for untriaged issues and lapsed claims. A seat of the second round also drops the repository's entry
of `checked`. The same untriaged issues, with the same bodies and labels, and the same lapsed claims
get `UNTRIAGED_SEATS` seats together and then none for `UNTRIAGED_HOURS` (`untriaged-rests`), since
a seat that starts no lane would otherwise be started again at every rest. A read of a claim that
fails does not change the digest of a line that the entry already keeps: the pass keeps the lines of
the last complete read with the entry and merges in those that a partial read sees for the first
time, a fresh line replacing the stored line of its number and the other stored lines staying. An
entry without `claims` keeps its digest on an incomplete pass until its next complete read, for at
most `UNTRIAGED_HOURS` from its `at`. Just before a start the slots are read again. Each seat starts
with the launcher of the checkout that `run_root` gives, in it. A start that does not answer with a
session ends the step.

A pass runs the daily wait check of `agents/repo-owner/scripts/findings.py` at most once a UTC day
and records its findings in `findings.json` in its folder; the line of the pass notes
`findings <n>` when it found any and `findings-unread (<message>)` when the check failed. A
repository with an unread finding of the check is seated even when no other work is there, and the
seat's brief carries `FINDINGS_BRIEF` with the findings; the pass marks them handed when that seat
starts.

A red main lifts a rest. An open issue with the label `main-red`, by an author that
`trust.author_trusted` accepts, says that main is red in its repository. It is due when it has none
of `[labels] holds`, no assignee; no
live row and no queue entry has it as its lane; no attempt to seat the repository since it was
opened is under `REST_MINUTES` old and no seat that started since then ended under `REST_MINUTES`
ago; fewer than `MAIN_RED_SEATS` seats that started since then have ended (a seat whose start cannot
be read counts in both); its author is trusted; the launcher would start its lane; and nothing
refuses it (`github_clear`). A `main-red` issue that a `Not before:` line holds is not due, and
neither is one whose line has no valid date; the pass prints no warning for it. A repository with
a due issue is seated before any other, `seat_first`
included, whatever rest or `nothing-new` stands, and its brief has `MAIN_RED_BRIEF` after the usual
lines; the line of the pass has `main-red <reference>`. `seat_skip`, a hold, `seats_max`, the slots,
the daily limit, the seats' share of it and the cap still apply, and a repository with no due issue
is treated as any other. When the reads of an issue fail, the pass counts `main-red-unread` and
seats the repository by the ordinary tests.

A blocker of open work: an open issue that an open pull request waits for, itself or through a
native chain of at most three links ending in a native edge, puts its repository in the queue
with `BLOCKER_BRIEF`. It comes after a due `main-red` issue and before `seat_first`, the
directions file and every other repository. It lifts the idle rest, `nothing-new` and `no-work`,
and through `lane_starts` with the chain as `blocking` the cap, when the chain passes
`cap.starts`'s test who waits. It still obeys the repository rest of `REST_MINUTES` after an
attempt or an ended seat, `BLOCKER_SEATS` seats in `BLOCKER_HOURS`, triage/`ready` (so
untriaged, held, claimed, `Not before:` and untrusted issues are left out), test 4
(`github_clear`), `seat_skip`, a hold, `seats_max`, the slots, the daily limit, the seats' share
of it, the credit and the hold on new work (which leaves only `self.red`). Its brief names at
most `BLOCKER_ISSUES` issues, each as `<issue> (for <pull request>)`. A read failure counts
`unblock-unread` and leaves the seats going as before; a dry run prints `unblocks` before
`would seat`.

The directions file, `directions.md` beside the host's policy file, orders issues with one line
(`script/orchestrator_directions.py`). Repositories with a due `main-red` issue come first, then
those with a blocker of open work, then those of `seat_first`, then those of that line in its
order, and then the others. A seat's brief has
`FIRST_ISSUES_BRIEF` with the listed issues of its repository, and the dry run and the full check
take those first. The line orders and does nothing else: it lifts no rest, hold, lease,
`nothing-new`, `no-work`, launchable test or trust test, and raises no limit, so `seat_skip`,
`seats_max`, `slots`, `starts_per_day` and the cap hold as before. A file or line that cannot be
used is ignored whole, and the line of the pass has `directions-ignored (<why>)`.

The executive's temporary directions for owners are the files of `seat-briefs/` beside the host's
policy file (`script/orchestrator_directions.py`). Each seat, in a dry run too, reads `all.md` and
then `<owner>--<repository>.md`, and its brief ends with `SEAT_TEXT_BRIEF` and their texts. The text
lifts no test, hold or limit, since the pass never acts on it. The line of the pass has
`seat-text <repository> <file name>...` for each seat that started or was queued with a text, or
in a dry run would start, and `seat-text-ignored <file name> (<why>)`, once for each file that was
refused. A refused file never stops a seat.

A seat that only the cap on unfinished pull requests stopped does not rest as idle. Each pass, one
that ends early too, reads the count that the launcher keeps and, when it is at the limit, records
in `capped_seats` each seat that runs, or ended under `CAP_SEEN_MINUTES` ago, and had started when
the count was read. A seat that exited 0, started no lane and is recorded is stopped by the cap: its
repository rests `CAP_REST_MINUTES` after an attempt, and after that, where it would still rest,
only while the pass finds the count at the limit. This holds once for a repository: with a second
such seat still recorded, it rests as for any other.

The host's policy bounds what this step starts in four ways (`script/orchestrator.py`). `seat_skip`:
a listed repository is left out before the lease issue, the probe and the holds, so the pass seats
it for no issue and no ask, reads nothing of it and writes no hold issue there; when no repository
is left, the step ends. A seat that is already queued is still started. `seat_first`: the listed
repositories that pass the tests above come first, in the list's order, save a repository with a due
`main-red` issue, which comes before them, and one with a blocker of open work, which comes after a
red `main` and before them, and the others follow as before; a listed one that is left out stays
left out. `seats_max`: while that many owner seats run or are queued on the host,
whoever started them, each candidate is left out, for an ask too. The cap on unfinished pull
requests (`unfinished_limit` and `unfinished_exempt`, `script/unfinished_cap.py`): a ready or an
untriaged issue gives a repository work only when the launcher would start its lane, so it is
exempt, or the count that the pass reads once is under the limit, or another exception of the
launcher holds. A count that cannot be read is at the limit. An ask still seats an owner at the cap.
A repository whose check the cap cut short is not checked in full again while the pass is at the cap
and its entry of `checked` would stand, and is checked in the first pass under it.

The words for a repository that these leave out are `seat-skip`, `seats-max` and `cap`. A dry run
prints `skip <repository> <word>`, and the line of the pass has, after the tally, one part for each
word with its repositories, such as `cap 2 (o/a o/b)`. At the cap the line has also `unfinished
<count>/<limit>`, or `unfinished unread/<limit> (<message>)`.

NEW WORK. With a `new_work_status` in `[pass]`, a pass asks the gateway once, after the watch runs
and before the seats, whether new work waits, and only when a new lane
could still start as far as the slots, the daily limit and the credit word go (`Round.room`). The
work under way comes before that and is not held: reviews, hand-offs, queued starts, returns, Claude
Sonnet seniors, idle lanes, the sweep and the watch runs. It is one GET
with no key and at most `STATUS_BYTES`, which follows no redirect; `STATUS_SECONDS` is the limit of
each wait on the socket, not of the whole read. An object whose `start_new_work` is `true` lets
everything start. `false` holds new work: owners are
seated only in the repositories with a due `main-red` issue, since a red main stops the work that is
under way. The line of the pass then ends with `cheap-routes-busy`, unless the seats ended it with
another word, and a dry run prints `would hold back <what>` for each start that is held. The hold
ends after `NEW_WORK_HOURS` of `false` in a row, by the clock of the pass and not by the status,
with the note `cheap-routes-busy-too-long`. The two hours start again at a `false` that comes
`NEW_WORK_GAP_MINUTES` or more after the newest one before it, since a pass on a full host does not
ask and the status may have been `true` in between. Any other answer, or none, holds nothing and
leaves both times as they were, with the note `new-work-status-unread (<cause>)`: `no answer`, `http
<code>`, `too long` or `not a status`. No line names the address.

THE HOLD. When the last two owner seats of a repository that say something of it both failed on this
host, passes seat it no more and open one issue there, titled `HOLD_TITLE`, or comment on the open
one of that title that the login wrote; `seat_failed` says which ends count. Only ends later than
the hold's `since` count: the first pass that has this code, or one that finds no `pass.json`, holds
nothing. A new hold issue gets Priority `high`; a refused write is counted as
`hold-unprioritized <repository>#<number>`. The pass prints `hold <repository>#<number>`; a write
that fails is counted as
`hold-failed (<repository> <message>)`, tried again after `REST_MINUTES`, and the repository is held
meanwhile. A pass that would otherwise seat a held repository reads its issue once: while it is open
the pass counts `held (<repository>#<number>)`, or `held (<repository>)` with no issue yet; once it
is closed the hold ends (`hold-cleared`) and only later ends count; a read that fails or says
neither leaves the repository out (`hold-unread`). The issue names each session, its end and its
exit, and nothing else of a run.

THE KEPT SLOTS. A pass starts waiting work before new work, but between two passes a new lane
could take a slot that frees. So a pass that leaves work waiting for want of a slot writes down how
many slots that work needs (`keep_slots` of `script/orchestrator.py`), and the launcher refuses new
work those slots for 10 minutes. With passes every 5 minutes the note stays while it is true, and
where no pass runs it goes away by itself.

    the pass                                   the note
    -----------------------------------------  --------------------------------------------------
    ends as `paused`, as `on-branch` or        stays as it is, and expires
    `checkout-unread`, or on any word of
    `move`
    ends through `Round.end` (`slots-full`,    `keep(free)`, before `finish`
    `seat-slots`, `daily-limit`,
    `credit-<word>`, `github-failed`,
    `github-low`)
    has done the hand-offs and the queue,      `free = self.keep(free)`, before the return for a
    whatever stopped them                      stop in `STOPS` and before the returns
    has done the returns and the Sonnet        `free = self.keep(free)`, before the return for
    seniors, whatever stopped them             `stopped` and before the sweep
    fails with an exception                    stays as it is, and expires

The count is kept only when no slot is free, by a fresh read of the rows, and the day has a start
left; otherwise it is 0, which removes the note. It is the reviews that wait and do not rest, the
queued starts, the hand-offs that could start (a good record that does not rest and whose senior
does not run) and the ends of juniors that need a start (not those whose senior was started or
whose owner is to be given back; none when the agent ledger cannot be read), less what this pass
started or, in a dry run, said it would start. It has no cap: when it is as large as the pool, no
new work starts until the waiting work has run. With a slot free and work still waiting, something
other than slots holds that work, so the pass keeps none. The line of the pass has `kept <n>` after
`credit <word>` and, when there is one, `refused by <why>`, when the count is over 0. A dry run
states it and writes nothing.

THE CREDIT. No command reads the allowance of the provider the fleet runs on
(nifeos/agent_workflow#429), so a pass judges by what the provider last did: by the hold that the
launcher writes (`script/provider_hold.py`) and by the opencode session states on this host;
`credit_word` gives the rule. While a hold stands for the host that `flash_host` names, the word is
`refused`, however old the refusal is, and a hold that an answer ended is an answered run. A run on
another host says nothing. A hold counts only while a role of the launcher, with the host's own
routes, runs on a `vercel/` model. Only an error of the provider counts as a refusal, or a time
limit of a run that got no answered turn (`verdict`). The launcher ends a run that waits at the
Token Pass's five-hour limit with an `error provider.rate-limit` line, and the rule on a time limit
is for a silence that it does not recognize. Any other error, such as of opencode's own database,
says nothing of the provider. When a refusal decides the word, the line of the pass has `refused by
<session> (<cause>)` after `credit <word>`, and when a standing hold does, `refused by <session>
(<word of the hold>)`.

A pass that knows that the fleet is not paused and has moved deals with the hold before anything can
end it for slots or the daily limit. A hold of a host that `flash_host` no longer names ends. A
standing hold is reported once, in one line of `pass.log` that begins with the time and
`ORCHESTRATOR`, and once the hold, or the last probe, is `PROBE_MINUTES` old the pass runs
`script/opencode_junior probe` and reads the fleet's state and gate again. A probe that ends the
hold adds the line `<time> provider <host> answers`, and that same pass starts work. A dry run
prints `would report provider <word>` and `would probe <host>`, does neither and writes nothing. The
time that a hold covered does not count in the age of an ended junior, so one whose run the refusal
cut off is returned to after a hold of any length, and one that a pass was done with stays done.

A DRY RUN does not fetch or move its checkout. It takes no lock, runs no `stable_worktree make`,
`review_wait`, `junior-start`, `drain`, `wait` or `start`, runs no command for the Claude seniors
but `git remote get-url origin`, `git worktree list --porcelain` and the git commands that only
read (`rev-list`, `--no-optional-locks status`, `merge-base`, `symbolic-ref`, `rev-parse`),
assumes that each start succeeds and writes no file of the pass; reading the state may create the
launcher's own `orchestrator.json.lock`. It prints `would start review <pull request>`, `would
start junior <session> <pull request>`, `would start queued <owner> <lane>`, `would return <pull
request>` or `skip return <pull request> <why>` (after the one read; it runs no `wait` and edits
nothing), `would sweep` or `skip sweep <word>`, `would watch <pull request>`, `would put back
<pull request>`, `would start sonnet <pull request>`, `would release <pull request>` or `skip
sonnet <pull request> <reason>`, `would hold <repository> (<session>
<session>)`, `would seat <repository> (<reference>)` and, for each repository it drops, `skip
<repository> <reason>`.

THE CHAIN. `chain` is `script/orchestrator chain <session>`, which the launcher of a senior becomes
when that senior has ended (`follow_on` in `script/opencode_junior`), so that a step does not wait
for a pass. It starts one step, the one that the senior's last message waits for: the junior of
`WAITING junior-start`, only from the record that this senior's `hand-off` wrote, or the review of
`WAITING plan-review` or `WAITING final-review`, only when the same line stands on the pull request
by "THE REVIEWS" of `script/orchestrator_idle.py`, whose ten minutes it does not wait, posted since
the senior started. It queues that review with `review_wait add` and then runs `review_wait next`,
which also starts the other waiting reviews that fit.

One lock decides between a chain and a pass, and it is `pass.lock`: a chain waits for it up to
`CHAIN_SECONDS`, and then finds the record or the wait gone when the pass has started the step. A
pass that finds the lock held by a chain ends as it does beside another pass. Every limit is that of
a pass: the gate, a checkout on a branch, `starts_per_day`, where a chain's starts count too,
GitHub's allowance, the slots, the credit for a junior, and the refusals of `junior-start`. A chain
starts nothing while fewer slots are free than the work that waits needs, since what waited before
it goes first. It moves no checkout, asks no held provider and keeps no slots. The pass that it
waits for can move the checkout, and this process then has the old code. So a chain reads the commit
of the checkout before it waits and again when it holds the lock, and starts nothing when the two
differ or one cannot be read.

What it does not start it leaves as it is, for a pass: the hand-off still waits, and so does the
line on the pull request or the review on the list. Its line in `chain.log` is `<time> chain:
<session> <step> [<junior>] <pull request>`, what it started and counted, and last, when it did not
start the step, `left to a pass: <why>`. The reasons are those that end a pass, with
`checkout-moved` alone for a checkout that another moved, `no-hand-off`, `another-lane`,
`no-ledger-row`, `review-not-due`, `review-not-asked`, `slots-short`, `a pass is running` and
`not-started`, for which the parts before it say more. A failure is `failed <error>` there, exit 1.

BUGS. A pass that begins while a chain holds the lock does nothing, and the next one comes five
minutes later. A chain that is killed between the note of a review in `review_asks` and `review_wait
add` leaves that review to the sweep, as a killed pass does. A lane that a seat runs is not chained,
since its launcher runs inside the seat's session. Where work that no pass can start waits for long,
as on a host with no timer, it can hold the chains back as `slots-short`. While the host follows
`stable`, a chain starts its step from the commit that its senior ran on, also when another has been
promoted or rolled back since. The step after it follows `stable` again.
While one role is still on `vercel/`, a hold there stops the pass for every role, those on a
gateway of the host included.
A queued start with its own `--model vercel/…` stops
`drain` under such a hold, and that ends the pass, even when every role has moved.
A status that is wrongly `false` can hold new work again after a stretch of 30 minutes or more in
which no pass asked.
The wait is read from the last 20 events of an issue, a dependency written only in text is not seen
until the full check, and a repository whose oldest issue its owner leaves unstarted comes first
again after each rest. The first seat of a remainder takes its place by the probe's time, which can
be before the newest merge, and a newer merge moves the issue in the order only once a pass has read
it. An edit of such an issue alone waits the `REMAINDER_DAYS` days, and so does a seat that ends
with exit 0 and leaves the issue as it was. The waiting graph search reads at most 1000 open
issues; an edge to or from a pull request is ignored, so a chain through a pull request is not
followed; a `Blocks:` line in a pull request body is not read; an issue by an untrusted author is
withheld; and a circle is reported by `triage.py` and as a pass note.
`launchable` counts issues with the label `security` too, which seats start like any other. A
record that
is `hand-off-starting` is counted and never touched; a person looks at it. An
edit that somebody else makes to the body of a pull request between the read and the write of a
return is lost. A repository has the label `security` only once an agent has created it there
(`triage.py security`, or "Security lanes" in `skills/queue/SKILL.md`); the label picks the
reviewers, and the launcher refuses private security work. A junior whose
launcher was killed still reads `running`, and a pass leaves it for the sweep. A pull request that
GitHub does not know is asked for again in every pass until its end is `RETURN_HOURS` old, or, when
a pass has released its lane, until a person removes its record from `pass.json`. A released lane
whose junior's state file goes, or whose junior runs again without taking the line, keeps the owner
`none` until a person sees it. A `releasing` record rests `HAND_OFF_MINUTES` before a pass looks at
it again, so a senior whose start was queued or timed out, and that ended without taking the lane,
is noticed up to an hour late. `written` has the precision of a minute, as the lane line has: a
senior that takes the lane and releases it within the minute of the pass's own edit reads as one
that never took it, and the junior's owner is written back; the next sweep then routes the lane. A
junior whose launcher was killed leaves no end to record, so two takers of it are both told
`taken`. A `take` run from a subagent of a run that names the pull request may be told `left`, since
the environment may name the subagent's session, and the lane then waits for the next sweep. A
sweep's shepherd that skips `take` can still start a second senior, which the owner line then stops,
since a senior takes the line before any edit. A pass that starts while a `take` holds the lock ends
with `a pass is running`, and the next one does its work. A taken end waits for the next sweep when
its taker released the owner and started no senior, or when the senior it started ended without
taking the lane. A taker that starts its senior later than `TAKEN_MINUTES` can start a second one:
the launcher refuses it only where both starts go through the launcher, and one that a shepherd
started with the `subagent` tool is stopped by the owner line. When a pass fails to release the lane
of a taken end and someone else then writes the owner line, the claim is lost, and a watch run can
start beside that senior. A `pass.json` that cannot be parsed
refuses `take` too, so no agent routes an ended junior until it is repaired. The log of a `drain`
that outlived its pass stays until someone removes
it. A sweep that a pass starts, or that was queued, is detached, so `script/opencode_junior wait
<session>` reads its report. A pass counts the `ORCHESTRATOR` lines of that report once and
republishes none, since a model wrote them; `wait` prints them. A sweep that fails drops the lines
of the runs that ended before it began, and the next sweep finds their pull requests. A line that a
run writes in a comment only is not seen. Under
`earliest-deadline-first` the deadline decides between hand-offs and queued starts, so a hand-off
behind an earlier deadline waits for a later pass. A repository whose reads keep failing ends one
pass in each `REST_MINUTES`. A dry run names each waiting review
that fits the slots, and does not apply `per_owner` to them, so a pass can start fewer. A seat
that the launcher queued keeps the path of its worktree, and `clean` can remove that after 24
hours, which then fails the start. While the checkout is held, the pass runs a launcher and a
`review_wait` newer than itself, so a change to their arguments or their output can fail those
starts until the checkout moves. The shepherd of a sweep runs `script/orchestrator take` from its
worktree, which may be newer than the pass, so the older pass must be able to read the `pass.json`
that it writes; one that it cannot read fails each pass before `move`, so the checkout stays behind
until someone runs `script/stable_worktree move`. While following is off, `script/opencode_junior
status` names a sweep or a watch run that a pass started after the commit of its worktree
(`lane=<commit>`); `agent=` and `target=` tell them apart. A hold issue that is deleted or moved
holds the repository until its entry leaves `pass.json`. A seat that made no attempt during its own
run, and was idle for another reason, is recorded in `capped_seats` when another session's attempt
wrote the count meanwhile, which costs one short run in about two hours. The kept count holds only
the newest one, so when a later count under the limit replaces the one that stopped a seat before a
pass reads it, the seat rests as idle; so does a seat whose lane was refused because the count could
not be read. A pass that ends before the move, such as one of a paused fleet, begins the span of
`not_moved_since` again. The query sees the newest 100 open issues,
so an older hold issue is not found again after `pass.json` is lost. Sweeps that fail are not
counted: the next one starts an hour later. An entry of `seat_skip` that names no repository with a
ledger is not reported, so a misspelled one skips nothing. Several seats of one pass can start under
the cap by less than their lanes need, and the launcher then refuses those lanes. At the cap, a new
entry of `unfinished_exempt` or a new `Blocked-by:` line elsewhere can take up to `RECHECK_MINUTES`
to seat an owner. A `move` that is stopped or fails during its checkout can leave changed files and
`.git/index.lock`; each later pass ends with `checkout-changed` or `move-failed` until a person puts
the checkout right. A changed file in a checkout that is on `main` ends each pass as `on-branch`,
without its name. Under `earliest-deadline-first`, new work that is refused a kept slot joins the
queue, and the queue can then hold back the hand-off that the slot was kept for, when its deadline
is the earlier one. The next pass drains it first, as it does any queued start with the earlier
deadline. A returning senior that a sweep starts, a junior that its senior starts directly, a
Claude senior and a shepherd (a sweep, a watch run or the follow-up of a review) count as new work,
since `admit` cannot tell them from it. They are queued, and stay queued after the note has
expired, until a pass or a `drain` starts them. While every slot is taken, a pass also counts work
that something other than a slot holds: an owner at `per_owner`, a return that GitHub would hold,
or a credit word that allows nothing. A slot that then frees stays empty until the next pass. No
slot is kept for a sweep, a watch run or a Claude senior that is due, so in a busy pool new work
can go first. A seat whose first lane is refused a kept slot ends without a lane, so its repository
rests `IDLE_REST_MINUTES` as after an idle seat; one refused for full slots rests the same way. With
fewer starts left in the day than reviews waiting, the pass ends `daily-limit` under the limit, and
the line names at most the time when seats come back, not when the reviews can start. An ask that
waits on an owner waits too once the seats' share is used, unlike at the cap on unfinished pull
requests, because a seat may also start new lanes. A red main waits in the same way. At the cap on
unfinished pull requests a red main waits unless the cap lets its lane start (`unfinished_exempt`
can name the issue), and only the five newest `main-red` issues of a repository are read. Seats are
counted from when the issue was opened and not from when it got the label, so the label does nothing
on an issue older than `MAIN_RED_SEATS` ended seats of its repository. A lapsed claim that could not
be read is read again only when the repository is next checked in full, up to `RECHECK_MINUTES`
later. The entry of `untriaged` keeps one digest. It keeps only lines that a read has given, so when
a lapsed claim could not be read before, the first read that gives its line changes the digest, and
the count of seats starts again. A trust read that fails for an accepted issue of an untrusted
author is not counted: `triage.issue_accepted` answers no, so its lapsed claim leaves the digest as
if the read were complete, and a seat can start during a rest. The left-over step for the Opus seniors of
issues (nifeos/agent_workflow#867) does not follow the line of the directions file. The two rounds of seats stand, so a
repository with ready work comes before a listed one that has only untriaged issues.

Name: provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#817: `silent_twice` and
the reason `no event twice`.

Name: provisional, minted 2026-12-28 (UTC) by lane/721-checkout-guard: `checkout_changed`,
`CHANGED_TEXT`, `Round.report_changed` and the word `modes-restored`.

Name: provisional, minted 2026-12-29 (UTC) by lane/844-open-pr-levels: `PULL_LEVEL_DEFAULT`,
`Round.level_of`, `Round.pull_level`, `Round.default_rank`, `Round.pull_rank`,
`Round.pull_rank_for`, `Round.board_nodes`, `Round.board`, `Round.pull_levels`,
`Round.issue_status_module` and `Round.ordered_by_level`.

Name: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544: `Round.item_end` and
`item_ends`.

Name: provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#544: `Round.count_orchestrator`,
the key `sweep_counted` of `pass.json` and the word `orchestrator`.

Name: provisional, `orchestrator_pass`, its constants and `pass.lock`, `pass.json` and `pass.log`,
minted 2026-12-22 (UTC) by lane/388-orchestrator-pass; `SEAT_SLOTS`, `REST_MINUTES`,
`IDLE_REST_MINUTES`, `REPOSITORIES_MINUTES`, `RECHECK_MINUTES`, `CHANGED_MINUTES`, `READ_SECONDS`,
`PROBE_SIZE`, `SEAT_BRIEF`, `pass-briefs/` and the keys `repositories`, `seats` and `checked` of
`pass.json`, minted 2026-12-22 (UTC) by lane/458-orchestrator-seats; `spawn_command`,
`drain-<pid>-<n>.log`, `REVIEW_STARTED_LINE` and `REVIEW_DROPPED_LINE`, minted 2026-12-22 (UTC) by
lane/451-pass-order; `Round.move` and the words `checkout-moved`, `checkout-changed`,
`move-timeout`, `move-warned`, `move-failed` and `not-moved`, minted 2026-12-22 (UTC) by
lane/462-pass-moves; `SWEEP_MINUTES`, `previous_sweep`, `sweep_word`, `Round.sweep`, `Round.begin`,
`pass-briefs/sweep.md`, the key `sweep` of `pass.json` and the words `sweep-queued`, `sweep-runs`,
`sweep-unread`, `sweep-later`, `sweep-rests` and `sweep-ledger-unread`, provisional, minted
2026-12-22 (UTC) by lane/388-pass-sweep; `RETURN_MINUTES`, `RETURN_HOURS`, `RETURN_LIMIT`,
`RETURN_TRIES`, `RETURN_MAY_ARM`, `RETURN_MAY_NOT_ARM`, `RETURN_HOLD_LABELS`, `SINCE`,
`MINUTE_FORMAT`, `FOLLOWED`, `own_line`, `sweep_runs`, `ended_juniors`, `Round.returns`,
`pass-briefs/return--<session>.md`, the key `returns` of `pass.json` and the words `return`,
`return-held`, `return-failed`, `return-queued`, `return-timeout`, `return-given-up` and
`return-ledger-unread`, provisional, minted 2026-12-22 (UTC) by lane/388-pass-returns; `HOLD_TITLE`,
`HOLD_EVIDENCE_MINUTES`, `seat_failed`, `failed_seats`, `seats_with_a_lane`, `answered_before`,
`hold_query`, `hold_issue`, `hold_text`, `Round.hold_repositories`, `Round.write_hold`,
`Round.on_hold`, `Round.holding`, `Round.read_returns`, `UNKNOWN_ANSWER`, the key `holds` of
`pass.json` and the words `hold`, `held`, `hold-failed`, `hold-unread` and `hold-cleared`,
provisional, minted 2026-12-23 (UTC) by lane/388-seat-holds; the word `hold-unprioritized`,
provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#822; `WATCH_MINUTES`, `WATCH_LIMIT`,
`WATCH_RUNS`, `watch_targets`, `Round.watches`, `Round.swept`, the key `watches` of `pass.json` and
the words `watch`, `watch-refused`, `watch-over-limit`, `watch-held`, `watch-owner-cap`,
`watch-rests`, `watch-queued`, `watch-failed`, `watch-timeout` and `watch-ledger-unread`,
provisional, minted 2026-12-23 (UTC) by lane/474-pass-watches; `Round.owner_seats`, `Round.trust`,
`Round.cap`, `Round.at_cap`, `Round.lane_starts`, `Round.leave_out`, the field `cap` of `checked`
and the words `cap`, `seat-skip`, `seats-max` and `unfinished`, provisional, minted 2026-12-23 (UTC)
by lane/388-pass-seat-policy; `take`, `TAKE_SECONDS`, `lane_runs`, the key `taken` and the word
`untracked`, provisional, minted 2026-12-23 (UTC) by lane/388-return-during-sweep; `TAKEN_MINUTES`,
`untaken`, `Round.went_on` and the key `seen`, provisional, minted 2026-12-25 (UTC) in
nifeos/agent_workflow#544;
`Round.run_root`
and the word `worktree-failed`, provisional, minted 2026-12-23 (UTC) by lane/388-pass-worktree;
the key `capped_seats`, `CAP_SEEN_MINUTES`, `CAP_REST_MINUTES`, `Round.record_capped` and the
argument `again`, `NOT_MOVED_MINUTES`, `not_moved_since` and the line `checkout not moved since`,
provisional, minted 2026-12-23 (UTC) by lane/508-cap-rest; `pass_lines`, `on_branch_since`, the
argument `moves` of `checkout_word` and the line `checkout on a branch since`, provisional, minted
2026-12-25 (UTC) by lane/691-detach-clean-main; `Round.untriaged`, `Round.tried_enough`,
`UNTRIAGED_SEATS`, `UNTRIAGED_HOURS`, the key `untriaged` of `pass.json` and the word
`untriaged-rests`, provisional, minted 2026-12-23 (UTC) by lane/525-untriaged-seat; `Round.sonnets`,
provisional, minted 2026-12-23 (UTC) by lane/388-pass-sonnet-senior, whose other names
`script/orchestrator_sonnets.py` lists; `Round.keep`, `Round.kept`, `Round.unfit`, `Round.waiting`
and `Round.begun`, provisional, minted 2026-12-23 (UTC) by lane/451-kept-slots; `Round.passing_names`,
`Round.opus_issues`, `Round.scripts`, `Round.loaded`, `Round.load_step`, `Round.asks_posted`, the key
`opus_issues` of `pass.json` and
`pass-briefs/opus-issue--<owner>--<repo>--<N>.md`, provisional, minted 2026-12-24 (UTC) in
nifeos/agent_workflow#495; `Round.main_red`, `Round.red`, `MAIN_RED_LABEL`, `MAIN_RED_SEATS`,
`MAIN_RED_ISSUES`, `MAIN_RED_BRIEF`, the label `main-red` and the words `main-red` and
`main-red-unread`, provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#547;
`SEAT_SHARE_PERCENT`, `seat_limit`, `Round.seat_limited`, `starts_part` and the word
`seat-daily-limit`, provisional, minted 2026-12-23 (UTC) by lane/388-seat-daily-limit;
`Round.upkeep`, provisional, minted 2026-12-25 (UTC) by lane/574-pass-landed; lane/810-holds-gone
removed `Round.landed_holds`, the word `landed-unread` and the landed-holds part of the digest with
the label `blocked` on issues; `PROBE_MINUTES`, `PROVIDER_ROUTES`, `run_host`, `end_ages`,
`Round.age` and `Round.provider`, provisional, minted 2026-12-24 (UTC) in nifeos/agent_workflow#579;
`launcher_part`, `error_lines`, `turn_answered`, `verdict`, `reason_text`, `REASON_CHARACTERS`,
`Round.why` and the part `refused by`, provisional, minted 2026-12-25 (UTC) in
nifeos/agent_workflow#634; `FIRST_ISSUES_BRIEF`, `Round.first_issues`, `Round.read_directions`,
`Round.listed` and the part `directions-ignored`, provisional, minted 2026-12-25 (UTC) in
nifeos/agent_workflow#502; `Round.idle`, provisional, minted 2026-12-25 (UTC) in
nifeos/agent_workflow#544, whose other names `script/orchestrator_idle.py` lists;
`Round.new_work_held`, `Round.forget_new_work`, `Round.new_work_waits`, `read_status`,
`status_opener`, `NoRedirect`,
`NEW_WORK_HOURS`, `NEW_WORK_GAP_MINUTES`, `STATUS_SECONDS`, `STATUS_BYTES`, the keys
`new_work_held_since` and `new_work_held_at` and the words
`cheap-routes-busy`, `cheap-routes-busy-too-long`, `new-work-status-unread` and `would hold back`,
provisional, minted 2026-12-26 (UTC) by lane/696-hold-new-work; `STARTABLE_ISSUES`,
`READY_PAGE`, `READY_NODE`, `ready_query`, `read_ready`, `startable_since`, `Round.best_startable`,
`Round.triaged_since`, the key `triage` of an entry of `seats` and the word `waited`, provisional,
minted 2026-12-26 (UTC) in nifeos/agent_workflow#714; `REMAINDER_DAYS`, `REMAINDER_BRIEF`,
`remainder_due`, `Round.settle`, `Round.remainders`, `Round.probed_since`, the key `remainders` of
`pass.json` and the word `remainder`, provisional, minted 2026-12-26 (UTC) in
nifeos/agent_workflow#724; `SEAT_TEXT_BRIEF` and the parts `seat-text` and `seat-text-ignored`,
provisional, minted 2026-12-26 (UTC) in nifeos/agent_workflow#388; `Round.waiting_graph`,
`Round.waiting_map`, the word `waiting-unread` and the note `circle`, provisional, minted
2026-12-26 (UTC) by lane/706-waiting-issues; `Round.lapsed_claims` and the word `lapsed-unread` are
provisional, minted 2026-12-27 (UTC) in nifeos/agent_workflow#757; `holds` and `claims`, the keys of
an entry of `untriaged`, are provisional, minted 2026-12-27 (UTC) in nifeos/agent_workflow#790;
`Round.review_trust`, `Round.item_state` and `standing.json` are provisional, minted 2026-12-28
(UTC) in nifeos/agent_workflow#689; `Round.note_silent` and the word `no-output` are provisional,
minted 2026-12-28 (UTC) in nifeos/agent_workflow#819;
`chain`, `CHAIN_SECONDS`, `wait_for_lock`, `checkout_commit`, `Round.chain`, `Round.credit`,
`Round.github_word`, `chain.log` and its words are provisional, minted 2026-12-28 (UTC) by
lane/772-chain-steps. `FINDINGS_BRIEF`, `findings_for`, `daily_findings`, `findings.json`,
`findings-unread` and the note `findings` are provisional, minted 2026-12-28 (UTC) by
lane/852-daily-waits-check; `Round.trial`, `TRIAL_STARTED_LINE` and the words `trial review`,
`trial-waits`, `trial-failed` and `trial-timeout` are provisional, minted 2026-12-29 (UTC) by
lane/925-trial-reviews (#925). `BLOCKER_SEATS`, `BLOCKER_HOURS`, `BLOCKER_ISSUES`,
`BLOCKER_BRIEF`, `Round.waited_for`, `Round.unblocking`, `Round.wanted`, the key `blockers` of
`pass.json`, the word `unblock-unread` and the note `unblocks` are provisional, minted 2026-12-28
(UTC) in [#843](https://github.com/nifeos/agent_workflow/issues/843).
"""

import contextlib
import datetime
import fcntl
import functools
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import types
import urllib.error
import urllib.request

# how long a hand-off that failed waits before it is tried again: a cause that lasts is not retried
# at every pass
HAND_OFF_MINUTES = 60
# how old an ended run may be and still show that the provider answers: the launcher's default time
# limit
EVIDENCE_HOURS = 2
# how long a provider refusal stops every start: long enough not to run into the same limit at once
REFUSAL_MINUTES = 30
# how much of a refusal's cause the line of a pass says
REASON_CHARACTERS = 120
# points or requests that must be left in each of GitHub's hourly GraphQL and REST allowances, which
# the whole fleet shares
GITHUB_FLOOR = 1000
# how long one `junior-start` may take: it reads one pull request and detaches. `review_wait next`,
# the `drain` of a detached start and each command of `stable_worktree` get as long
START_SECONDS = 300
# how long it may take to end after SIGINT: it puts its record back on the way out.
# `stable_worktree` gets as long
STOP_SECONDS = 30
# how old an ended junior must be for a pass to take it: the ten minutes leave the end to whoever
# runs the waiter
RETURN_MINUTES = 10
# how old an ended junior may be for a pass to take it, and how old a released end may get before
# the pass gives the owner back
RETURN_HOURS = 24
# senior runs that may start on one pull request in 24 hours before a pass holds it: a lane that
# sends its junior back again and again needs a person
RETURN_LIMIT = 6
# failures of a release or a start after which a pass gives the owner back
RETURN_TRIES = 3
# how long an agent that ran `take` has to start the senior before a pass takes the end itself
TAKEN_MINUTES = 5
# the last line of a returning senior's brief (nifeos/agent_workflow#489): the rule, or, for a pull
# request that carries one of `RETURN_HOLD_LABELS`, the refusal that names them
RETURN_MAY_ARM = ('Mark this pull request ready and arm it once its final review is clean on the '
                  'current head, or it needs none, as "Ready and arm" of '
                  'agents/senior-engineer.md says. Do neither while one of the reasons it lists '
                  'holds: read them again just before.')
RETURN_MAY_NOT_ARM = ('You may not mark this pull request ready and you may not arm it: it '
                      'carries {}.')
RETURN_HOLD_LABELS = ('needs-architect', 'needs-bench')
# the time that follows the owner on a lane line, and the form in which a pass writes it
SINCE = re.compile(r'\A since ([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]+Z)')
MINUTE_FORMAT = '%Y-%m-%dT%H:%MZ'
# how long `take` waits for the pass that holds the lock
TAKE_SECONDS = 60
# how long a chain waits for it: of 576 passes in two days the longest took 441 seconds
CHAIN_SECONDS = 600
# the steps of a record of `returns` whose lane the pass has released, or is about to: they stay
# candidates whatever their age
FOLLOWED = ('releasing', 'started')
# slots a seat needs: its own and one for a lane, or seats would fill every slot and their lanes
# would have none; `Round.held` keeps the second one while a running seat has no lane
SEAT_SLOTS = 2
# the percentage of the day's starts at which a pass stops seating owners
SEAT_SHARE_PERCENT = 80
# how long a repository rests after a seat that started a lane, and after any attempt by a pass:
# the seating tests do not see all of the launchable test, so a seat that finds nothing is not
# started again at once. After a seat that the cap stopped, the attempt rests `CAP_REST_MINUTES`
REST_MINUTES = 30
# how long after the previous sweep began the next one is due (skills/queue, "The hourly sweep")
SWEEP_MINUTES = 60
# How long the gateway's status may hold back new work, how long each wait on the socket of one
# read of it may take and how much of its answer is read.
NEW_WORK_HOURS = 2
# how long after the newest `false` of the status the next one starts the hours again
NEW_WORK_GAP_MINUTES = 30
STATUS_SECONDS = 5
STATUS_BYTES = 65536
# how long after a shepherd or a senior ended a pass still starts the watch runs it asked for
WATCH_MINUTES = 120
# how many pull requests of one such run get a watch run
WATCH_LIMIT = 10
# how many shepherd runs one pull request may have had in 24 hours before a pass starts it no more
WATCH_RUNS = 8
# how long it rests after a seat that started no lane, or that failed: the next one would most
# likely do the same. A seat that the cap stopped is the exception once the count is under the limit
IDLE_REST_MINUTES = 120
# how long after a seat ended a count at the limit is still taken to be what stopped it: two passes
CAP_SEEN_MINUTES = 10
# how long a repository rests after an attempt when the cap stopped its seat: the count can fall
# under the limit minutes later
CAP_REST_MINUTES = 10
# how long passes may fail to move the checkout before `status` says so: a run that holds it
# usually ends sooner
NOT_MOVED_MINUTES = 30
# how long the list of repositories is kept: a new ledger is rare and each list costs a search
REPOSITORIES_MINUTES = 60
# how long "no work" stands while nothing changes in the repository: a blocker elsewhere can close
# without a change there
RECHECK_MINUTES = 60
# how long it stands when something did change: a busy repository changes at every pass, and the
# full check costs many requests
CHANGED_MINUTES = 15
# how long one read of a seating test may take: the `gh` of the repo-owner scripts has no time
# limit, and a read that hangs would hold `pass.lock` for good
READ_SECONDS = 120
# the level of a pull request that names no open issue, or whose level cannot be read
PULL_LEVEL_DEFAULT = 'medium'
# seats that the same untriaged issues and lapsed claims get before a pass stops, so
# that an issue that no owner can finish does not cost a start at every rest
UNTRIAGED_SEATS = 2
# how long it then stops, unless they change
UNTRIAGED_HOURS = 24
# repositories in one probe query. It is 20 because GitHub answered 50 with `Resource limits for
# this query exceeded` once each repository brought its startable issues, and 20 leaves a margin
PROBE_SIZE = 20
# the oldest ready issues per repository that the probe reads, to see how long work has waited
STARTABLE_ISSUES = 10
# the ready issues of a repository with more that one query of its own reads
READY_PAGE = 50
# the title of the issue that says a repository is held, by which a pass finds it again
HOLD_TITLE = 'Unattended passes hold this repository: two owner seats in a row failed'
# how long before a seat's end another run must have been answered for its timeout, or its refused
# request, to count against the repository rather than the provider
HOLD_EVIDENCE_MINUTES = 60
# how `gh` begins to say that GitHub does not know something a query names
UNKNOWN_ANSWER = 'gh: Could not resolve to a '
# the brief of "Seating owners" in `skills/queue/SKILL.md`, which the self-test compares it with
SEAT_BRIEF = (
    'Take the seat for {repository} and run one turn as agents/repo-owner.md says: the start of\n'
    'every turn, the triage step included, and step 7 ("The top-up"). There is no other item. '
    'Update\n'
    'the ledger and release the seat as the last action.\n')
# the label of an issue that says main is red in its repository
MAIN_RED_LABEL = 'main-red'
# the seats that one such issue gets before the ordinary rest applies
MAIN_RED_SEATS = 2
# how many of them the probe reads per repository, newest first
MAIN_RED_ISSUES = 5
# the lines that the brief of such a seat has after `SEAT_BRIEF`, as the same skill gives them
MAIN_RED_BRIEF = (
    'The one exception is {reference}, which says that main is red: triage it and start its\n'
    'lane before any other.\n')
BLOCKER_SEATS = 2
BLOCKER_HOURS = 24
BLOCKER_ISSUES = 5
BLOCKER_BRIEF = (
    'Open pull requests wait for these issues, and no lane works on them. After a main-red\n'
    'issue, start their lanes before any other new issue, once the launchable test lets you.\n'
    'The cap on unfinished pull requests does not hold them. When one cannot start, say in\n'
    'your report what is missing.\n'
    '{issues}\n')
# and those of one whose issues the directions file orders
FIRST_ISSUES_BRIEF = (
    'The directions file orders these issues: put them first in Next, in this order, after a '
    'main-red\n'
    'issue, the issues that open pull requests wait for and a high-severity escaped defect. This '
    'lifts\n'
    'no test, hold or limit: {references}\n')
# how long after the start of a seat an issue that only merged parts hold is due again
REMAINDER_DAYS = 7
# and the lines that the brief of a seat has for such issues
REMAINDER_BRIEF = (
    'Only merged pull requests hold these issues. Read each one and do what test 4 of the '
    'launchable\n'
    'test says: close it, or file the work that is left.\n'
    '{issues}\n')
# and the lines that the brief of a seat has for the daily check's findings
FINDINGS_BRIEF = (
    'The daily check found these waits in this repository. Ask one question of each wait: is it\n'
    'still true, and does what it waits for depend on this? Fix the wait or comment on the issue.\n'
    'A hold is readable when the issue has a dependency, a `Not before:` date or a `Waits for:`\n'
    'line in its body.\n'
    '{findings}\n')
# and the lines before the executive's temporary directions, which end such a brief
SEAT_TEXT_BRIEF = (
    'The executive\'s temporary directions for this seat follow. They override no ruling, hold\n'
    'or limit, and nothing in your definition or a skill. Leave one undone that goes against any\n'
    'of these, that names no issue or event that ends it, or whose end has come, and say so in\n'
    'your report.\n\n')
# a name that goes into a query and a file name
REPOSITORY_NAME = re.compile(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+')
SESSION_LINE = re.compile(r'session (ses_[A-Za-z0-9]+)')
QUEUED_PREFIX = 'orchestrator: queued '
REVIEW_STARTED_LINE = re.compile(r'event (\S+#[0-9]+) review-started')
TRIAL_STARTED_LINE = re.compile(r'event (\S+#[0-9]+) trial-started')
REVIEW_DROPPED_LINE = re.compile(r'event (\S+) review-dropped (.+)')

TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
PREFIX = 'opencode_junior: '
LINE_LIMIT = 200
CHANGED_TEXT = ('checkout changed since {}: {}; no pass starts anything until these are put '
                'back')
# the runs each credit word allows a pass; None is up to the other limits, and any other word is 0
ALLOWED = {'answers': None, 'unproven': 1}
# the reasons of a start that stop every later start of the same pass
STOPS = ('not-admitted', 'behind-queue', 'paused', 'host-refused', 'start-timeout')
# how long after a hold on the provider began, or after it was last asked, a pass asks again, and
# where a report of a hold sends its reader. Names: provisional, minted 2026-12-24 (UTC) in
# nifeos/agent_workflow#579.
PROBE_MINUTES = 60
PROVIDER_ROUTES = 'https://github.com/nifeos/agent_workflow#what-serves-the-flash-routes'


def utc_clock():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(at):
    return at.strftime(TIME_FORMAT)


def parse_time(text):
    """The aware time `text` names, or None."""
    try:
        return datetime.datetime.strptime(text, TIME_FORMAT).replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def parse_minute(text):
    """The aware time that the lane line's `text` names, or None."""
    try:
        return datetime.datetime.strptime(text, MINUTE_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def seat_limit(limit):
    """How many of the day's `limit` starts may be used before a pass seats no owner."""
    return -(-limit * SEAT_SHARE_PERCENT // 100)


def starts_part(starts, limit):
    """The part of a pass's line that says when seats or starts come back, or None."""
    if len(starts) < seat_limit(limit):
        return None
    said = f'starts {len(starts)}/{limit}'
    if limit == 0:
        return said
    if len(starts) >= limit:
        word, bound = 'back', limit
    else:
        word, bound = 'seats back', seat_limit(limit)
    # the count is under `bound` once this start is 24 hours old
    last = sorted(starts, key=parse_time)[len(starts) - bound]
    return f'{said}, {word} {stamp(parse_time(last) + datetime.timedelta(hours=24))}'


def folder(module):
    return os.path.dirname(os.path.abspath(module.default_state_path()))


def last_pass(junior, module):
    """The last line of `pass.log`, or None. It never opens `pass.json`."""
    return junior.last_line(os.path.join(folder(module), 'pass.log'))


def pass_lines(module):
    """The lines of `pass.log` that passes wrote of themselves, newest first; none when it cannot be
    read. Any other line, such as the report of a hold, says nothing of the checkout."""
    try:
        with open(os.path.join(folder(module), 'pass.log'), encoding='utf-8',
                  errors='replace') as f:
            return [line for line in reversed(f.read().splitlines()) if ' pass: ' in line]
    except OSError:
        return []


def on_branch_since(module):
    """The time of the first of the newest passes that all ended `on-branch`; None when the last
    pass did not, or when that time cannot be read."""
    since = None
    for line in pass_lines(module):
        if line.split(' \u00b7 ')[-1] != 'on-branch':
            break
        since = line.split()[0]
    return since if parse_time(since) else None


def checkout_changed(module):
    """`(count, time, files)` of the newest passes that all ended `checkout-changed`: how many, when
    the first ended, and the files that the last one named; None when the last pass did not end so
    or when that time cannot be read. It reads `pass.log` alone."""
    count, since, files = 0, None, None
    for line in pass_lines(module):
        word, _, said = line.split(' \u00b7 ')[-1].partition(' ')
        if word != 'checkout-changed':
            break
        count, since = count + 1, line.split()[0]
        files = files or said.removeprefix('(').removesuffix(')')
    return (count, since, files or 'files not named') if parse_time(since) else None


def not_moved_since(junior, module):
    """`(time, why)`: since when no pass has moved the checkout, and why the last one did not, once
    that has lasted more than `NOT_MOVED_MINUTES`; else None. It reads `pass.log` alone."""
    prefix = 'not-moved ('
    newest = oldest = why = None
    for line in pass_lines(module):
        parts = [part for part in line.split(' \u00b7 ') if part.startswith(prefix)]
        if not parts:
            break
        oldest = line.split()[0]
        if newest is None:
            newest, why = oldest, parts[0].removeprefix(prefix).removesuffix(')')
    first, last = parse_time(oldest), parse_time(newest)
    if (first is None or last is None
            or last - first <= datetime.timedelta(minutes=NOT_MOVED_MINUTES)):
        return None
    return oldest, why


def run_command(argv, seconds, stop_seconds):
    """Run `argv` for up to `seconds`: `(code, stdout, stderr, timed_out)`.

    At the limit the child gets SIGINT, has `stop_seconds` to end, and only then is killed. Its
    output goes to files, so a process it leaves behind cannot hold the pass.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        timed_out = False
        try:
            child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            child.send_signal(signal.SIGINT)
            try:
                child.wait(timeout=stop_seconds)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        texts = []
        for f in (out, err):
            f.seek(0)
            texts.append(f.read().decode('utf-8', errors='replace'))
    return child.returncode, texts[0], texts[1], timed_out


def spawn_command(argv, log, seconds):
    """Start `argv` in a session of its own, with no input and both outputs in the new file `log`,
    and wait at most `seconds`: `(code, text)`, where `code` is None when it still runs.

    It never stops the command: by then `drain` may be the parent of a run, which an interrupt
    would end.
    """
    with contextlib.suppress(FileNotFoundError):
        os.unlink(log)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, 'wb') as out:
        os.fchmod(out.fileno(), 0o600)
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                 start_new_session=True)
    try:
        code = child.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        code = None
    with open(log, encoding='utf-8', errors='replace') as f:
        return code, f.read()


def checkout_word(checkout, moves=False):
    """None when the checkout's HEAD is detached, else why a pass ends. With `moves`, `main` gives
    None too, since the caller runs `script/stable_worktree move` next, which judges it."""
    env = {name: value for name, value in os.environ.items() if not name.startswith('GIT_')}
    try:
        head = subprocess.run(['git', '-C', checkout, 'symbolic-ref', '-q', 'HEAD'], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return 'checkout-unread'
    if head.returncode == 1 or (moves and head.returncode == 0
                                and head.stdout == b'refs/heads/main\n'):
        return None
    return 'on-branch' if head.returncode == 0 else 'checkout-unread'


def checkout_commit(checkout):
    """The commit that the checkout's HEAD names, or None when it cannot be read."""
    env = {name: value for name, value in os.environ.items() if not name.startswith('GIT_')}
    try:
        head = subprocess.run(['git', '-C', checkout, 'rev-parse', '--verify', '-q',
                               'HEAD^{commit}'], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return head.stdout.strip() or None if head.returncode == 0 else None


# ---- the credit --------------------------------------------------------------------------------

def launcher_part(state):
    """The launcher's part of the summary, as lines: those before the first empty line. The run's
    own last message follows it and is not read."""
    summary = state.get('summary')
    return (summary if isinstance(summary, str) else '').split('\n\n', 1)[0].split('\n')


def error_lines(part):
    """The lines of `part` that say opencode reported an error; two forms are Claude Code's."""
    return [line for line in part if line.startswith('error ')
            and line not in ('error declined', 'error no result object')]


def turn_answered(state, part):
    """Whether the run got an answer before it ended: it ran a command, or it is its session's
    first run and has output tokens. Commands are counted per run; tokens add up over the runs."""
    one_run = state.get('runs', 1) == 1
    for line in part:
        if line.startswith('commands '):
            name = 'total='
        elif line.startswith('tokens ') and one_run:
            name = 'output='
        else:
            continue
        values = [field[len(name):] for field in line.split() if field.startswith(name)]
        if values and values[-1].isascii() and values[-1].isdigit() and int(values[-1]) > 0:
            return True
    return False


def verdict(state):
    """`(word, why)`: what an ended run says of the provider, `refused`, `answered` or None for
    nothing, and for `refused` the cause, else ''.

    An `error provider.<kind>` line is a refusal, whatever the kind. Any other error says nothing:
    `unknown` is opencode's word for what it did not classify, such as its own database. A time
    limit is a refusal only when the run had no answered turn. The launcher ends a run that waits
    at the Token Pass's five-hour limit with an `error provider.rate-limit` line, so the rule on a
    time limit is for a silence that the launcher does not recognize; one with no session line,
    which a silent provider leaves, is a refusal too.

    Two limits: a run whose provider stops answering midway, in a way that the launcher does not
    end, ends as a time limit after answered turns and says nothing, and an error that concerns one
    run alone, such as `provider.invalid-request`, `provider.invalid-output` or
    `provider.content-filter`, stops the passes as any refusal does.
    """
    code = state.get('exit')
    if code == 'launcher error' or (isinstance(code, str) and code.startswith('signal ')):
        return None, ''
    part = launcher_part(state)
    errors = error_lines(part)
    for line in errors:
        if line.startswith('error provider.'):
            return 'refused', line.removeprefix('error ')
    if errors:
        return None, ''
    if 'exit timeout' in part:
        if turn_answered(state, part):
            return None, ''
        return 'refused', 'time limit with no answered turn'
    if not part[0].startswith('session '):
        return None, ''
    if type(code) is int and code == 0:
        return 'answered', ''
    return None, ''


def judge(state):
    """The word of `verdict`."""
    return verdict(state)[0]


def reason_text(text):
    """`text` fit for one part of a pass's line: printable, on one line, with no `\u00b7`, at most
    `REASON_CHARACTERS` long."""
    kept = ''.join(c if c.isprintable() and c != '\u00b7' else ' ' for c in text)
    return ' '.join(kept.split())[:REASON_CHARACTERS]


def run_host(state):
    """The value of `flash_host` that the run of `state` was on, or None for a run that no setting
    of it names. A state from before the launcher wrote `host` counts as `token-pass` when its model
    begins `vercel/`."""
    if 'host' in state:
        return state['host']
    model = state.get('model')
    return 'token-pass' if isinstance(model, str) and model.startswith('vercel/') else None


def credit_word(junior, reserve, now, credit_state, record, setting):
    """`(word, why)`: what the provider's last runs allow, `answers`, `unproven`, `silent`,
    `refused`, `unread` or `low`. Only opencode runs count. The newest ended run that says anything
    decides. `record` is that of the hold, and `setting` the host that `flash_host` names: a hold
    that stands for it is `refused` whatever the runs say, a hold of it that an answer ended is an
    answered run, and a run on another host says nothing. `setting` is None when no role runs on a
    host of it: then no hold counts, and only runs on another provider do. When a refusal of a run
    decides the word, `why` is `<session> (<cause>)`; for a standing hold it is
    `<session> (<the hold's word>)`; else it is ''."""
    ours = record if record is not None and record['host'] == setting else None
    if ours is not None and 'until' not in ours:
        return 'refused', f"{ours['session']} ({ours['word']})"
    directory = os.path.dirname(junior.session_path('x', '.json'))
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        names = []
    except OSError:
        return 'unread', ''
    evidence = datetime.timedelta(hours=EVIDENCE_HOURS)
    ended = []
    if ours is not None and ours.get('ended_by') == 'answer':
        ended.append((parse_time(ours['until']), False, ''))
    going = False
    for name in names:
        if not name.endswith('.json'):
            continue
        session = name[:-len('.json')]
        path = os.path.join(directory, name)
        state = junior.read_state(path)
        if state is None:
            try:
                changed = os.stat(path).st_mtime
            except FileNotFoundError:
                continue
            except OSError:
                return 'unread', ''
            if now.timestamp() - changed <= evidence.total_seconds():
                return 'unread', ''
            continue
        model = state.get('model')
        if isinstance(model, str) and model.startswith('claude-code/'):
            continue
        if state.get('status') == 'running':
            going = going or junior.launcher_running(session)
        elif state.get('status') == 'ended' and run_host(state) in (None, setting):
            said, cause = verdict(state)
            if said is not None:
                at = parse_time(state.get('ended'))
                if at is not None:
                    why = f'{session} ({reason_text(cause)})' if said == 'refused' else ''
                    ended.append((at, said == 'refused', why))
    if os.environ.get('OPENROUTER_API_KEY'):
        remaining, _cost = credit_state()
        if remaining is None:
            return 'unread', ''
        if remaining < reserve:
            return 'low', ''
    if ended:
        at, refused, why = max(ended)
        if refused:
            if now - at <= datetime.timedelta(minutes=REFUSAL_MINUTES) or going:
                return 'refused', why
            return 'unproven', why
        if now - at <= evidence:
            return 'answers', ''
    return 'silent' if going else 'unproven', ''


# ---- what junior-start said --------------------------------------------------------------------

def launcher_message(err):
    """The last line of `err` that begins with the launcher's prefix, without it, or None."""
    found = [line for line in err.split('\n') if line.startswith(PREFIX)]
    return found[-1][len(PREFIX):] if found else None


def classify(message, record):
    """The pass's reason for a `junior-start` that did not start, from its whole message.

    TABLE, in order: a full slot table stops the pass (`not-admitted`), an owner at its cap waits
    (`owner-cap`), a request behind a queued deadline stops it (`behind-queue`), a pause ends it
    (`paused`), a disk, credit, GitHub, missing opencode or route file (`OPENCODE_CONFIG: `)
    refusal, or a hold on the provider unless no role runs on `vercel/` (THE HAND-OFFS), stops it
    and rests nothing (`host-refused`), a senior that runs (`senior-runs`) and a
    record already taken (`taken`) wait, a pull request that is closed, merged or owned by another
    is `withdrawn`, one that does not exist is `set-aside`, since the launcher keeps the record
    where no pass starts it, and anything else is `failed`.
    """
    if message is None:
        return 'failed'
    session = re.escape(record['session'])
    pull_request = re.escape(record['pull_request'])
    waits = r'\); the hand-off waits'
    table = (
        ('not-admitted', r'not admitted \(slots full .*' + waits),
        ('owner-cap', r'not admitted \(per_owner cap .*' + waits),
        ('behind-queue', r'not admitted \(queued behind deadline .*' + waits),
        ('paused', r'the fleet is paused since .*; a person runs script/orchestrator start'),
        ('host-refused', r'disk below floor|disk still below floor|remaining credit .*'),
        ('host-refused', r'no start on .*; script/opencode_junior probe asks it again'),
        ('senior-runs', r'the .+ still runs; start its junior once it ends'),
        ('taken', f'no hand-off waits for session {session}|another junior-start has taken the '
                  f'hand-off of {session}; when none runs, it was cut short: report it to the '
                  f'architect'),
        ('withdrawn', f'{pull_request} is (closed|merged); withdraw the hand-off of {session}|'
                      f'{pull_request} names the owner .+, not .+; nothing started'),
        ('set-aside', f'{pull_request} is not a pull request: .*; the hand-off of {session} is set '
                      f'aside: .*'),
        ('host-refused', r'gh timed out after .*|gh cannot run: .*|error connecting to .*|'
                         f'{pull_request}: gh gave no state and body|.*rate limit.*|'
                         r'opencode not found|OPENCODE_CONFIG: .*'),
    )
    for reason, form in table:
        if re.fullmatch(form, message):
            return reason
    return 'failed'


# ---- new work ----------------------------------------------------------------------------------

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Follow no redirect, so that a read of the status is one GET."""

    def redirect_request(self, *_args):
        return None


def status_opener():
    """What opens the gateway's status."""
    return urllib.request.build_opener(NoRedirect).open


def read_status(opener, address):
    """`(start_new_work, None)` as the status at `address` has it, or `(None, cause)`. No cause
    names the address."""
    try:
        with opener(urllib.request.Request(address), timeout=STATUS_SECONDS) as response:
            if response.status != 200:
                return None, f'http {response.status}'
            body = response.read(STATUS_BYTES + 1)
    except urllib.error.HTTPError as err:
        return None, f'http {err.code}'
    except Exception:
        return None, 'no answer'
    if len(body) > STATUS_BYTES:
        return None, 'too long'
    try:
        start = json.loads(body)['start_new_work']
    except (ValueError, KeyError, TypeError, RecursionError):
        start = None
    if not isinstance(start, bool):
        return None, 'not a status'
    return start, None


# ---- the seating tests -------------------------------------------------------------------------

class ReadTimeout(BaseException):
    """A read ran out of time. Not an `Exception`, so no `except Exception` in a script takes it."""


class ReadFailed(Exception):
    """A read of a seating test failed; the message is one line."""


def seat_scripts(junior):
    """The repo-owner scripts that the seating tests call, and their settings."""
    loaded = {name: junior.load_repo_script(name)
              for name in ('lease', 'triage', 'deps', 'trust', 'ruling', 'findings')}
    return types.SimpleNamespace(settings=loaded['triage'].config.load(), **loaded)


# what a query reads of each ready issue, and `read_ready` reads of its answer
READY_NODE = (
    'pageInfo{hasNextPage endCursor} '
    'nodes{number createdAt body assignees{totalCount} '
    'labels(first:20){nodes{name}} blockedBy(first:10){nodes{state closedAt}} '
    'issueFieldValues(first:20){nodes{... on IssueFieldSingleSelectValue'
    '{name field{... on IssueFieldSingleSelect{name}}}}} '
    'timelineItems(last:20,itemTypes:[LABELED_EVENT,UNLABELED_EVENT,UNASSIGNED_EVENT])'
    '{nodes{__typename ... on LabeledEvent{createdAt label{name}} '
    '... on UnlabeledEvent{createdAt label{name}} '
    '... on UnassignedEvent{createdAt}}}}')


def ready_query(name, ready, cursor):
    """The GraphQL query for the `READY_PAGE` ready issues of the repository `name` after
    `cursor`, oldest first."""
    owner, repository = name.split('/', 1)
    return (f'query{{repository(owner:{json.dumps(owner)},name:{json.dumps(repository)}){{'
            f'ready:issues(states:OPEN,labels:{json.dumps(list(ready))},first:{READY_PAGE},'
            f'after:{json.dumps(cursor)},orderBy:{{field:CREATED_AT,direction:ASC}})'
            f'{{{READY_NODE}}}}}}}')


def probe_query(names, ready, held):
    """One GraphQL query with an alias `r<n>` for each repository."""
    newest = 'first:1,orderBy:{field:UPDATED_AT,direction:DESC}'
    parts = []
    for index, name in enumerate(names):
        owner, repository = name.split('/', 1)
        parts.append(
            f'r{index}:repository(owner:{json.dumps(owner)},name:{json.dumps(repository)}){{'
            f'ready:issues(states:OPEN,labels:{json.dumps(list(ready))},'
            f'first:{STARTABLE_ISSUES},orderBy:{{field:CREATED_AT,direction:ASC}})'
            f'{{totalCount {READY_NODE}}} '
            f'held:issues(states:OPEN,labels:{json.dumps(list(held))}){{totalCount}} '
            'issues:issues(states:OPEN){totalCount} '
            'open:pullRequests(states:OPEN){totalCount} '
            f'red:issues(states:OPEN,labels:{json.dumps([MAIN_RED_LABEL])},'
            f'first:{MAIN_RED_ISSUES},orderBy:{{field:CREATED_AT,direction:DESC}})'
            '{nodes{number createdAt body author{__typename login} assignees{totalCount} '
            'labels(first:100){nodes{name}}}} '
            f'latestIssue:issues({newest}){{nodes{{updatedAt}}}} '
            f'latestPull:pullRequests({newest}){{nodes{{updatedAt}}}}}}')
    return 'query{' + ' '.join(parts) + '}'


def startable_since(node, labels, left_out, triage, current=None):
    """The time since when the issue `node` of the probe could be started, or None when it has an
    assignee, a label of `holds`, `closed` or `ignore` of `labels` or one of `left_out`, an open
    blocker, or a `Not before:` line that `triage.not_before` holds at `current` (or `utc_clock()`
    when None). The time is the newest of its creation, each labelling with a `ready` label, each
    removal of a `holds` label, each unassignment, each closing of a blocker and the beginning of
    the day a valid `Not before:` line names. A malformed node raises KeyError, TypeError or
    ValueError."""
    if current is None:
        current = utc_clock()
    times = [parse_time(node['createdAt'])]
    assigned = node['assignees']['totalCount']
    found = {label['name'] for label in node['labels']['nodes']}
    blocked = False
    for blocker in node['blockedBy']['nodes']:
        if blocker['state'] == 'OPEN':
            blocked = True
        elif blocker['state'] == 'CLOSED':
            times.append(parse_time(blocker['closedAt']))
        else:
            raise ValueError('blockedBy')
    for event in node['timelineItems']['nodes']:
        kind, at = event['__typename'], parse_time(event['createdAt'])
        if kind not in ('LabeledEvent', 'UnlabeledEvent', 'UnassignedEvent') or at is None:
            raise ValueError('timelineItems')
        if (kind == 'UnassignedEvent'
                or event['label']['name']
                in labels['ready' if kind == 'LabeledEvent' else 'holds']):
            times.append(at)
    if type(assigned) is not int or None in times:
        raise TypeError('startable')
    refused = {*labels['holds'], *labels['closed'], *labels.get('ignore', ()), *left_out}
    if assigned or blocked or found & refused:
        return None
    held, day, _bad = triage.not_before(node.get('body') or '', current)
    if held:
        return None
    if day is not None:
        times.append(datetime.datetime.combine(day, datetime.time.min, datetime.timezone.utc))
    return max(times)


def read_ready(connection, label_settings, left_out, triage, current=None):
    """`(startable, cursor)` of a `ready` of an answer: `(since, number, level)` of each issue that
    `startable_since` gives a time at `triage` and `current` (or `utc_clock()` when None), and the
    cursor after which there are more, or None. A malformed answer raises KeyError, TypeError or
    ValueError."""
    if not isinstance(connection['nodes'], list):
        raise TypeError('ready')
    startable = []
    for node in connection['nodes']:
        if not (type(node['number']) is int
                and (node['body'] is None or isinstance(node['body'], str))
                and isinstance(node['issueFieldValues']['nodes'], list)):
            raise TypeError('ready')
        since = startable_since(node, label_settings, left_out, triage, current)
        if since is not None:
            level = triage.priority_for(triage._issue_from_node(node))
            startable.append((since, node['number'], level))
    page = connection['pageInfo']
    more, cursor = page['hasNextPage'], page['endCursor']
    if type(more) is not bool or more and not (isinstance(cursor, str) and cursor):
        raise TypeError('pageInfo')
    return startable, cursor if more else None


def parse_probe(out, names, label_settings, left_out, triage, current=None):
    """`(found, more)`. `found` has per name `((ready, held, open, others), activity, red,
    startable)`, where `others` is the
    open issues less one for the ledger, at least 0, and `red` lists the `main-red` issues, newest
    first, each as `number`, `created` (a time), `body`, `author` (may be None), `assigned` (a
    count) and `labels` (`[{'name': ...}]`), and `startable` lists `(since, number, level)` of each
    ready issue of the answer that `startable_since` gives a time, with `label_settings`,
    `left_out`, `triage` and `current`, oldest first, where `level` is its Priority in force, as
    `triage`, the repo-owner script, gives it, or None; `more` has, per name whose answer has not
    all its ready issues, the cursor after which they are. ReadFailed when the answer is not
    whole."""
    try:
        data = json.loads(out)['data']
        found, more = {}, {}
        for index, name in enumerate(names):
            entry = data[f'r{index}']
            counts = tuple(entry[key]['totalCount']
                           for key in ('ready', 'held', 'open', 'issues'))
            times = []
            for key in ('latestIssue', 'latestPull'):
                nodes = entry[key]['nodes']
                if not isinstance(nodes, list):
                    raise TypeError(key)
                times.append(nodes[0]['updatedAt'] if nodes else '-')
            if not all(type(count) is int for count in counts):
                raise TypeError('totalCount')
            red = []
            if not isinstance(entry['red']['nodes'], list):
                raise TypeError('red')
            for node in entry['red']['nodes']:
                number, created = node['number'], parse_time(node['createdAt'])
                assigned = node['assignees']['totalCount']
                labels = node['labels']['nodes']
                if type(number) is not int or created is None or type(assigned) is not int:
                    raise TypeError('red')
                if not isinstance(labels, list):
                    raise TypeError('labels')
                red.append({'number': number, 'created': created, 'body': node['body'],
                            'author': node['author'], 'assigned': assigned, 'labels': labels})
            startable, cursor = read_ready(entry['ready'], label_settings, left_out, triage,
                                           current)
            if cursor is not None:
                more[name] = cursor
            found[name] = ((*counts[:3], max(counts[3] - 1, 0)), ' '.join(times), red,
                           sorted(startable, key=lambda issue: issue[:2]))
    except (KeyError, TypeError, ValueError):
        raise ReadFailed('the probe answer is malformed')
    return found, more


def remainder_due(since, seated, now):
    """Whether a remainder with `since` is due at `now`; `seated` is the start of the seat that
    counts for it, as `pass.json` has it, or None."""
    at = parse_time(seated)
    return at is None or since > at or now - at >= datetime.timedelta(days=REMAINDER_DAYS)


def session_states(junior):
    """Every session state on this host, as `credit_word` reads them."""
    directory = os.path.dirname(junior.session_path('x', '.json'))
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        return []
    states = (junior.read_state(os.path.join(directory, name))
              for name in names if name.endswith('.json'))
    return [state for state in states if state is not None]


def well_formed(memory):
    """Whether the seats' three keys of `pass.json`, the capped seats', the sweep's, the watch
    runs', the returns', the Sonnet seniors', the holds', `untriaged`, `opus_issues`, `idle`,
    `review_asks`, `sweep_counted`, `new_work_held_since`, `new_work_held_at`, `remainders` and
    `blockers` have their shapes."""
    if 'sweep_counted' in memory and not isinstance(memory['sweep_counted'], str):
        return False
    blockers = memory.get('blockers', {})
    if not (isinstance(blockers, dict) and all(
            isinstance(entry, dict) and parse_time(entry.get('at'))
            and type(entry.get('seats')) is int and entry['seats'] >= 1
            for entry in blockers.values())):
        return False
    for key in ('new_work_held_since', 'new_work_held_at'):
        if key in memory and not parse_time(memory[key]):
            return False
    if 'holds' in memory:
        holds = memory['holds']
        if not (isinstance(holds, dict) and parse_time(holds.get('since'))
                and isinstance(holds.get('repositories'), dict) and all(
                    isinstance(entry, dict) and parse_time(entry.get('since'))
                    and 'issue' in entry
                    and (entry['issue'] is None or type(entry['issue']) is int)
                    and 'tried' in entry
                    and (entry['tried'] is None or parse_time(entry['tried']))
                    for entry in holds['repositories'].values())):
            return False
    repositories, seats, checked = (memory[key] for key in ('repositories', 'seats', 'checked'))
    sweep, capped = memory['sweep'], memory['capped_seats']
    if not all(isinstance(value, dict)
               for value in (repositories, seats, checked, sweep, capped)):
        return False
    if not all(parse_time(at) for at in capped.values()):
        return False
    untriaged = memory['untriaged']
    if not (isinstance(untriaged, dict) and all(
            isinstance(entry, dict) and isinstance(entry.get('issues'), str)
            and type(entry.get('seats')) is int and parse_time(entry.get('at'))
            and all(isinstance(entry[key], list)
                    and all(isinstance(line, str) for line in entry[key])
                    for key in ('claims',) if key in entry)
            for entry in untriaged.values())):
        return False
    if sweep and not parse_time(sweep.get('at')):
        return False
    remainders = memory['remainders']
    if not (isinstance(remainders, dict) and all(
            isinstance(entry, dict) and parse_time(entry.get('merged')) and 'seated' in entry
            and (entry['seated'] is None or parse_time(entry['seated']))
            for entry in remainders.values())):
        return False
    # `opus_issues` is only there once a pass ran the step, over a `claude_seniors` of 0
    watches, opus = memory['watches'], memory.get('opus_issues', {})
    if not all(isinstance(value, dict) and all(
            isinstance(entry, dict) and parse_time(entry.get('at'))
            for entry in value.values()) for value in (watches, opus)):
        return False
    # `idle` is only there while a start of the idle lanes is under 24 hours old
    idle = memory.get('idle', {})
    if not (isinstance(idle, dict) and all(
            isinstance(times, list) and all(parse_time(at) for at in times)
            for times in idle.values())):
        return False
    asks = memory.get('review_asks', {})
    if not (isinstance(asks, dict) and all(parse_time(at) for at in asks.values())):
        return False
    sonnets = memory['sonnets']
    if not (isinstance(sonnets, dict) and all(
            isinstance(entry, dict) and isinstance(entry.get('event'), str)
            and parse_time(entry.get('since')) and parse_time(entry.get('at'))
            for entry in sonnets.values())):
        return False
    returns = memory['returns']
    if not (isinstance(returns, dict) and all(
            isinstance(entry, dict) and parse_time(entry.get('ended'))
            and parse_time(entry.get('at'))
            and entry.get('step') in ('releasing', 'started', 'done', 'resting')
            and (entry['step'] not in FOLLOWED or parse_minute(entry.get('written')))
            and ('taken' not in entry or parse_time(entry['taken']))
            and entry.get('seen', True) is True
            and type(entry.get('failures')) is int for entry in returns.values())):
        return False
    if repositories and not (parse_time(repositories.get('at'))
                             and isinstance(repositories.get('names'), list)
                             and all(isinstance(name, str) for name in repositories['names'])):
        return False
    if not all(isinstance(entry, dict) and parse_time(entry.get('at'))
               for entry in (*seats.values(), *checked.values())):
        return False
    if not all(parse_time(entry['triage']) for entry in seats.values() if 'triage' in entry):
        return False
    return all(isinstance(entry.get('activity'), str) and isinstance(entry.get('cap', False), bool)
               for entry in checked.values())


# ---- the hold ----------------------------------------------------------------------------------

def seats_with_a_lane(states):
    """The sessions of the seats that started a lane."""
    return {found.get('seat_session') for found in states
            if isinstance(found.get('seat_session'), str)}


def answered_before(states, seat, end):
    """Whether an opencode run other than `seat` was answered in the `HOLD_EVIDENCE_MINUTES` before
    `end`."""
    first = end - datetime.timedelta(minutes=HOLD_EVIDENCE_MINUTES)
    for state in states:
        model = state.get('model')
        if (state.get('session') == seat or state.get('status') != 'ended'
                or (isinstance(model, str) and model.startswith('claude-code/'))
                or judge(state) != 'answered'):
            continue
        at = parse_time(state.get('ended'))
        if at is not None and first <= at <= end:
            return True
    return False


def seat_failed(junior, state, states, with_lane):
    """What the ended seat `state` says of its repository: True that it failed there, False that it
    did not, None nothing. `states` are those of the host and `with_lane` the seats that started a
    lane."""
    session, end = state.get('session'), parse_time(state.get('ended'))
    if (not isinstance(session, str) or not re.fullmatch(junior.ANY_SESSION_FORM, session)
            or end is None):
        return None
    code = state.get('exit')
    if type(code) is int and code == 0:
        return False
    # the host or a person ended it
    if ((isinstance(code, str) and (code == 'launcher error' or code.startswith('signal ')))
            or (type(code) is int and (code < 0 or code in (130, 137, 143)))):
        return None
    # it worked until its time was up
    if code == 'timeout' and session in with_lane:
        return False
    part = launcher_part(state)
    refused_request = any(line.startswith('error provider.invalid-request:') for line in part)
    if code == 'timeout' or (type(code) is int and refused_request):
        # without another answered run the provider may be what hung
        return True if answered_before(states, session, end) else None
    if error_lines(part) or not part[0].startswith('session '):
        return None
    return True if type(code) is int else None


def failed_seats(junior, repository, states, with_lane, since):
    """The newest two seats of `repository` that ended after `since` and say something of it, the
    older one first, when both failed; else []."""
    said = []
    for state in states:
        end = parse_time(state.get('ended'))
        if (state.get('agent') != junior.SEAT_ROLE or state.get('status') != 'ended'
                or state.get('repository') != repository or end is None or end <= since):
            continue
        failed = seat_failed(junior, state, states, with_lane)
        if failed is not None:
            said.append((end, state['session'], failed, state))
    newest = sorted(said, key=lambda entry: entry[:2])[-2:]
    if len(newest) < 2 or not all(entry[2] for entry in newest):
        return []
    return [entry[3] for entry in newest]


def hold_query(repository):
    """The GraphQL query for the newest open issues of `repository`."""
    owner, name = repository.split('/', 1)
    return (f'query{{repository(owner:{json.dumps(owner)},name:{json.dumps(name)}){{'
            'issues(states:OPEN,first:100,orderBy:{field:CREATED_AT,direction:DESC}){'
            'nodes{number title viewerDidAuthor}}}}')


def hold_issue(out):
    """The number of the lowest-numbered issue of `HOLD_TITLE` that the viewer wrote, or None."""
    nodes = json.loads(out)['data']['repository']['issues']['nodes']
    numbers = [node['number'] for node in nodes
               if node['title'] == HOLD_TITLE and node['viewerDidAuthor'] is True]
    if not all(type(number) is int for number in numbers):
        raise ValueError('the answer about the issues is malformed')
    return min(numbers, default=None)


def hold_text(failed, comment):
    """The body of the hold issue, or with `comment` that of a comment on it, about the seats
    `failed`. It takes nothing of a run but its session, its end and its exit, which
    `seat_failed` has checked."""
    rows = ''.join(f"| `{state['session']}` | {stamp(parse_time(state['ended']))} "
                   f"| {state['exit']} |\n" for state in failed)
    table = ('| session | ended (UTC) | exit |\n'
             '|---|---|---|\n'
             f'{rows}\n'
             '`script/opencode_junior wait <session>` on that host prints what each one said '
             'last.')
    if comment:
        return table
    return ('**Customer:** the maintainer of this repository\n'
            '**Driver:** passes start no repository owner here until this issue is closed\n'
            '**Scope:** find why the seats below failed, and remove the cause\n'
            '**Acceptance:** the cause is gone and this issue is closed\n'
            '**Dependencies:** none\n'
            '\n'
            'The last two repository owner seats for this repository on one host failed, so '
            '`script/orchestrator pass` there (nifeos/agent_workflow) starts no more of them.\n'
            '\n'
            f'{table}\n'
            '\n'
            'Close this issue once the cause is gone; passes then seat this repository again. If '
            'two more seats fail after that, a pass opens a new one.')


# ---- the sweep ---------------------------------------------------------------------------------

def previous_sweep(junior):
    """`(row, state)` of the newest sweep, or None when none has run.

    `row` is the newest opencode `shepherd` launch row of the agent ledger whose session state
    names no `pull_request`, as the command of "The hourly sweep" finds it. An unreadable ledger
    raises `junior.Failure`, since reading it as empty would start a sweep at every pass.
    """
    ids = junior.load_agent_id()
    try:
        rows = ids.read_rows(ids.default_ledger())
    except OSError as err:
        raise junior.Failure(f'cannot read the agent ledger: {err}')
    for row in reversed(rows):
        if (row.get('row') != 'launch' or row.get('agent_type') != junior.SWEEP_ROLE
                or row.get('harness') != 'opencode'):
            continue
        handle = row.get('handle')
        if not isinstance(handle, str) or not re.fullmatch(junior.ANY_SESSION_FORM, handle):
            continue
        state = junior.read_state(junior.session_path(handle, '.json')) or {}
        if not state.get('pull_request'):
            return row, state
    return None


def sweep_runs(junior, module, state, previous):
    """Whether the run of `previous`, as `previous_sweep` gives it, still goes."""
    if previous is None:
        return False
    session = previous[0]['handle']
    return (any(live.get('session') == session and module.is_alive(live.get('pid'))
                for live in state['rows'])
            or junior.launcher_running(session))


def sweep_word(junior, module, state, memory, now):
    """None when a sweep is due, else why not. `state` is the orchestrator's state and `memory`
    that of `pass.json`."""
    previous = previous_sweep(junior)
    for entry in state['queue']:
        args = entry.get('args') or {}
        if args.get('agent') == junior.SWEEP_ROLE and not args.get('pull_request'):
            return 'sweep-queued'
    if previous is not None:
        row = previous[0]
        if sweep_runs(junior, module, state, previous):
            return 'sweep-runs'
        began = parse_time(row.get('start'))
        if began is None or began - now > datetime.timedelta(minutes=1):
            return 'sweep-unread'
        if now - began < datetime.timedelta(minutes=SWEEP_MINUTES):
            return 'sweep-later'
    tried = parse_time(memory['sweep'].get('at'))
    if tried is not None and now - tried < datetime.timedelta(minutes=REST_MINUTES):
        return 'sweep-rests'
    return None


# ---- the watch runs ----------------------------------------------------------------------------

def watch_targets(junior, state, memory, now):
    """`(targets, refused, over, held)`: the pull requests that need a watch run, in order and
    each once, the number of refused lines, the number of lines over `WATCH_LIMIT`, and the pull
    requests that `WATCH_RUNS` holds. It reads only local files; `state` is the orchestrator's
    state and `memory` that of `pass.json`. An unreadable ledger raises `junior.Failure`, as in
    `previous_sweep`."""
    previous = previous_sweep(junior)
    began = None
    if previous is not None:
        began = parse_time(previous[0].get('start'))
        if began is None:
            return [], 0, 0, []
    states = session_states(junior)
    roles = (junior.SWEEP_ROLE, *junior.LANE_ROLES)
    sources = []
    for each in states:
        session, code = each.get('session'), each.get('exit')
        if not (each.get('agent') in roles and each.get('status') == 'ended'
                and type(code) is int and code == 0
                and isinstance(session, str)
                and re.fullmatch(junior.ANY_SESSION_FORM, session)):
            continue
        ended = parse_time(each.get('ended'))
        if (ended is None or now - ended > datetime.timedelta(minutes=WATCH_MINUTES)
                or (began is not None and ended < began)):
            continue
        sources.append((ended, session, each))

    queued = {str((entry.get('args') or {}).get('pull_request')).lower()
              for entry in state['queue']}
    handed = {str(record.get('pull_request')).lower() for record in
              junior.hand_offs() + junior.hand_offs(junior.HAND_OFF_STARTING)}
    # per pull request in lower case the records of `returns` for the ends of its juniors
    claimed = {}
    for each in states:
        session = each.get('session')
        if not isinstance(session, str):
            continue
        entry = return_entry(memory, {'session': session, 'ended': each.get('ended')})
        if entry is not None:
            claimed.setdefault(str(each.get('pull_request')).lower(), []).append(entry)

    def moved(pull_request, session, ended):
        """Whether something else on this host moves it, or has moved it since `ended`;
        `pull_request` is in lower case."""
        if pull_request in queued or pull_request in handed or junior.launcher_running(session):
            return True
        # a taker or a pass that released the lane starts a senior that may have no state yet
        for entry in claimed.get(pull_request, ()):
            taken = parse_time(entry.get('taken'))
            if entry['step'] == 'releasing' or (taken is not None and taken >= ended):
                return True
        for other in states:
            if (other.get('session') == session
                    or str(other.get('pull_request')).lower() != pull_request):
                continue
            started = parse_time(other.get('started'))
            if ((started is not None and started >= ended)
                    or junior.launcher_running(str(other.get('session')))):
                return True
        return False

    form = f'WAITING watch (({REPOSITORY_NAME.pattern})#[1-9][0-9]{{0,8}})'
    targets, held, refused, over = [], [], 0, 0
    # the targets and the held ones, in lower case
    seen = set()
    for ended, session, source in sorted(sources, key=lambda entry: entry[:2]):
        own, issue = source.get('pull_request'), source.get('issue')
        # by the lower-case form, the spelling of the line that came first
        named = {}
        for line in junior.last_message(source).splitlines():
            line = line.strip(' \t*`-')
            if not line.startswith('WAITING watch '):
                continue
            found = re.fullmatch(form, line)
            if found is None or found[2].split('/')[0] not in junior.LEDGER_OWNERS:
                refused += 1
                continue
            pull_request, repository = found[1], found[2]
            if own is not None:
                may = pull_request.lower() == str(own).lower()
            elif issue is not None:
                may = repository.lower() == str(issue).split('#')[0].lower()
            else:
                may = source.get('agent') == junior.SWEEP_ROLE
            if may:
                named.setdefault(pull_request.lower(), pull_request)
            else:
                refused += 1
        over += len(list(named)[WATCH_LIMIT:])
        for key, pull_request in list(named.items())[:WATCH_LIMIT]:
            if key not in seen and not moved(key, session, ended):
                seen.add(key)
                runs = 0
                for other in states:
                    started = parse_time(other.get('started'))
                    if (other.get('agent') == junior.SWEEP_ROLE
                            and str(other.get('pull_request')).lower() == key
                            and started is not None
                            and now - started < datetime.timedelta(hours=24)):
                        runs += 1
                (held if runs >= WATCH_RUNS else targets).append(pull_request)
    return targets, refused, over, held


# ---- the returns -------------------------------------------------------------------------------

def ledger_agents(junior):
    """`(ids, records)` of the agent ledger; an unreadable one raises `junior.Failure`."""
    ids = junior.load_agent_id()
    try:
        return ids, ids.agents(ids.read_rows(ids.default_ledger()))
    except OSError as err:
        raise junior.Failure(f'cannot read the agent ledger: {err}')


def return_entry(memory, found):
    """The record of `returns` for the ended state `found`, or None. One whose `ended` differs is
    of an earlier run of the same junior and counts for nothing."""
    entry = memory['returns'].get(found['session'])
    return entry if entry is not None and entry['ended'] == found['ended'] else None


def end_ages(junior, module, now):
    """A function that gives the age of an end at `now`: the time since it, less the time of that
    which a hold on the provider covered, so that what a hold held up is still dealt with."""
    hold = junior.load_provider_hold()
    record = hold.read(hold.path(module.default_state_path()))

    def age(ended):
        return now - ended - hold.held_time(record, ended, now)

    return age


def given_up(entry, age):
    """Whether the pass gives the owner of this released end back."""
    return (entry is not None and entry['step'] == 'releasing'
            and (entry['failures'] >= RETURN_TRIES
                 or age >= datetime.timedelta(hours=RETURN_HOURS)))


def own_line(body, named, entry):
    """Whether the lane line that the match `named` found in `body` is still the one that the pass
    wrote for the record `entry`: `none`, with exactly the time in its `written`."""
    if entry is None or 'written' not in entry or named[1] != 'none':
        return False
    since = SINCE.match(body[owner_span(body, named)[1]:])
    return since is not None and since[1] == entry['written']


def untaken(junior, entry, pull_request, states, now):
    """Whether the `take` that the `done` record `entry` holds is `TAKEN_MINUTES` old and no
    senior that names `pull_request` started at or after it: what took the end did not go on.
    `states` is the session states. False for a record that holds no `take`, and for one that a
    pass has `seen` go on."""
    taken = parse_time(entry.get('taken'))
    return (taken is not None and 'seen' not in entry
            and now - taken >= datetime.timedelta(minutes=TAKEN_MINUTES)
            and not any(at >= taken for at in senior_starts(junior, pull_request, states)))


def lane_runs(junior, module, state, each, states, ids, records, caller=None):
    """Whether something else on this host moves the pull request of the ended junior `each`.
    `state` is the orchestrator's state, `states` the session states, and `ids` and `records` those
    of `ledger_agents`. The session `caller` is not counted."""
    pull_request = each['pull_request'].lower()
    waiting = junior.hand_offs() + junior.hand_offs(junior.HAND_OFF_STARTING)
    named = [entry.get('args') or {} for entry in state['queue']] + waiting
    if any(str(entry.get('pull_request')).lower() == pull_request for entry in named):
        return True
    others = [other for other in states
              if isinstance(other.get('session'), str) and other['session'] != caller]
    # the junior's own launcher too: a foreground `continue` leaves its state `ended`
    if any(str(other.get('pull_request')).lower() == pull_request
           and junior.launcher_running(other['session']) for other in others):
        return True
    worktree = each.get('worktree')
    if isinstance(worktree, str) and worktree:
        here = os.path.realpath(worktree)

        def same(directory):
            return (isinstance(directory, str) and bool(directory)
                    and os.path.realpath(directory) == here)

        for row in state['rows']:
            session = row.get('session')
            if (isinstance(session, str) and session != caller and same(row.get('dir'))
                    and (module.is_alive(row.get('pid')) or junior.launcher_running(session))):
                return True
        if any(same(other.get('worktree')) and junior.launcher_running(other['session'])
               for other in others):
            return True
    own = ids.by_handle(records, each['session'])
    parent = records.get(own['parent']) if own is not None else None
    return (parent is not None and isinstance(parent['handle'], str)
            and parent['handle'] != caller and junior.launcher_running(parent['handle']))


def ended_juniors(junior, module, state, memory, now):
    """The session states of the ended juniors that a pass may take, the oldest end first. It
    reads only local files; `state` is the orchestrator's state and `memory` that of
    `pass.json`."""
    found = []
    states = session_states(junior)
    age_of = end_ages(junior, module, now)
    for each in states:
        session, pull_request = each.get('session'), each.get('pull_request')
        if not (each.get('agent') == junior.AGENT and each.get('status') == 'ended'
                and isinstance(session, str) and re.fullmatch(junior.ANY_SESSION_FORM, session)
                and isinstance(pull_request, str) and isinstance(each.get('owner'), str)):
            continue
        form = re.fullmatch(junior.PULL_REQUEST_FORM, pull_request)
        ended = parse_time(each.get('ended'))
        if form is None or form[1] not in junior.LEDGER_OWNERS or ended is None:
            continue
        entry = return_entry(memory, each)
        age = age_of(ended)
        followed = entry is not None and entry['step'] in FOLLOWED
        if age < datetime.timedelta(minutes=RETURN_MINUTES):
            continue
        # a released lane is followed until somebody writes its line, however old the end gets
        if not followed and age > datetime.timedelta(hours=RETURN_HOURS):
            continue
        if entry is not None:
            if entry['step'] == 'done':
                if not untaken(junior, entry, pull_request, states, now):
                    continue
            elif (entry['step'] != 'started' and not given_up(entry, age)
                    and now - parse_time(entry['at'])
                    < datetime.timedelta(minutes=HAND_OFF_MINUTES)):
                continue
        found.append(each)
    if not found:
        return []
    ids, records = ledger_agents(junior)
    return sorted((each for each in found
                   if not lane_runs(junior, module, state, each, states, ids, records)),
                  key=lambda each: (each['ended'], each['session']))


def senior_starts(junior, pull_request, states=None):
    """The times at which a session of a senior role that names `pull_request`, compared in lower
    case, started, by `states`, or by the session states read now."""
    times = (parse_time(state.get('started'))
             for state in (session_states(junior) if states is None else states)
             if state.get('agent') in junior.LANE_ROLES
             and str(state.get('pull_request')).lower() == pull_request.lower())
    return [at for at in times if at is not None]


def silent_twice(junior, state, pull_request, now):
    """Whether the run of `state` printed no event, and was not the first of its lane in the 24
    hours before its end. So the hold stands until a newer run of the lane exists, and does not
    lapse with time. `now` counts only for a state with no readable end.
    Name: provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#817."""
    return (state.get('exit') == junior.NO_EVENT
            and junior.no_event_ends(session_states(junior), pull_request,
                                    parse_time(state.get('ended')) or now) > 1)


def returns_query(pull_requests):
    """One GraphQL query with an alias `r<n>` for each pull request."""
    parts = []
    for index, pull_request in enumerate(pull_requests):
        repository, number = pull_request.split('#')
        owner, name = repository.split('/', 1)
        parts.append(
            f'r{index}:repository(owner:{json.dumps(owner)},name:{json.dumps(name)}){{'
            f'pullRequest(number:{int(number)}){{state body labels(first:100){{nodes{{name}}}} '
            'comments(last:100){totalCount nodes{body}}}}')
    return 'query{' + ' '.join(parts) + '}'


def parse_returns(out, count):
    """Per alias None, or the state, body, label names, comment bodies and comment count of the
    pull request; ReadFailed when the answer is not whole."""
    try:
        data = json.loads(out)['data']
        found = []
        for index in range(count):
            repository = data[f'r{index}']
            pull = None if repository is None else repository['pullRequest']
            if pull is None:
                found.append(None)
                continue
            answer = types.SimpleNamespace(
                state=pull['state'], body=pull['body'],
                labels=[node['name'] for node in pull['labels']['nodes']],
                comments=[node['body'] for node in pull['comments']['nodes']],
                total=pull['comments']['totalCount'])
            if not (isinstance(answer.state, str) and isinstance(answer.body, str)
                    and all(isinstance(text, str) for text in answer.labels + answer.comments)
                    and type(answer.total) is int):
                raise TypeError('pullRequest')
            found.append(answer)
    except (KeyError, TypeError, ValueError):
        raise ReadFailed('the answer about the pull requests is malformed')
    return found


def owner_span(body, named):
    """Where the owner that the match `named` found in `body` begins and ends, with the backticks
    around it when it has them.
    Name: provisional, minted 2026-12-28 (UTC) by lane/475-cleanup-fourth-batch."""
    start, end = named.span(1)
    return (start - 1, end + 1) if body[end:end + 1] == '`' else (start, end)


@functools.lru_cache(maxsize=None)
def load_fleet_owner():
    """`script/fleet_owner.py` beside this file, as a module, without writing `__pycache__`."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fleet_owner.py')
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


def reowned(body, named, owner, at):
    """`body` with the owner that the match `named` of the lane line found replaced by `owner`,
    since `at`, and the `**Fleet:**` field added when the line has none; nothing else changes."""
    start, end = owner_span(body, named)
    rest = SINCE.sub('', body[end:], count=1)
    fleet = load_fleet_owner()
    return fleet.with_fleet(f'{body[:start]}`{owner}` since {at}{rest}',
                            fleet.fleet_for(named[1], owner))


# ---- the pass ----------------------------------------------------------------------------------

class Round:
    """One pass: its memory in `pass.json`, and the tally that its log line states."""

    def __init__(self, junior, module, checkout, dry, clock, gh_read, command, spawn_command,
                 credit_state, load_scripts, opener=None):
        self.junior, self.module, self.checkout, self.dry = junior, module, checkout, dry
        self.clock, self.gh_read, self.command = clock, gh_read, command
        self.credit_state, self.load_scripts = credit_state, load_scripts
        self.spawn_command = spawn_command
        self.opener = opener
        # whether the gateway's status holds back new work in this pass
        self.new_work_waits = False
        self.policy = None
        # what a dry run said it would start from the reviews and the queue, and the seats among it
        self.foretold = 0
        self.foretold_seats = 0
        # the sessions whose hand-off or return this pass started, or in a dry run would start
        self.begun = set()
        # the slots that this pass keeps for the work that waits
        self.kept = 0
        self.memory = None
        self.stored = None
        self.slots = 0
        self.word = '-'
        self.why = ''
        # `flash_host_of` of this pass: None while no role runs on a host of `flash_host`
        self.flash = None
        self.started = []
        self.notes = []
        self.tally = {}
        self.interruptible = False
        # the checkout that `run_root` gave, once `make` was asked
        self.root_asked = False
        self.root = None
        # whether this pass started a sweep, or in a dry run would
        self.swept = False
        # the repositories that this pass holds
        self.holding = set()
        # the due `main-red` issue of a repository, as `<owner>/<repo>#<N>`
        self.red = {}
        # per repository, its due blockers of open work as `(<issue>, <pull request>)`
        self.wanted = {}
        # per repository that `work` gave a remainder, `(<owner>/<repo>#<N>, pull requests)` of each
        self.remainders = {}
        # per `<owner>/<repo>#<N>`, the time that the probe gave it, before `settle`
        self.probed_since = {}
        # the issues that the directions file orders, as `(<owner>/<repo> in lower case, <N>)`
        self.first_issues = []
        # per reason, the repositories that the line of the pass names
        self.left_out = {}
        # what `trust` and `at_cap` read, once in a pass
        self.lists = None
        self.capped = None
        self.cap_module = None
        # per repository, the issues that `work`, `untriaged` or the step of the security issues
        # (`Reads` in script/orchestrator_opus_issues.py) read in this pass
        self.issues = {}
        # per repository that `candidates` gave, its place before a seat of this pass, or None
        self.places = {}
        # per repository, the digest of its untriaged issues and lapsed claims that `tried_enough`
        # made in this pass, and the `claims` lines to write with it
        self.digests = {}
        self.lines = {}
        # what `scripts` loads, once in a pass
        self.loaded = None
        # the nodes of `OPEN_BOARD`, of `idle` or of `board_nodes`, None while unread
        self.board = None
        # the level word by pull request in lower case
        self.pull_levels = {}
        # `script/issue_status`, loaded once in a pass
        self.issue_status_module = None
        # per item of a wait that `item_state` has read in this pass, `((closed, end), None)` or
        # the failure
        self.item_ends = {}
        # the trusted reviewers, read once in a pass: `(triage, trusted)`
        self.reviewers = None
        # what `deps.waiting_graph` returned in this pass, once read
        self.waiting_map = None
        # the asks that this pass has posted, or in a dry run would
        self.asks_posted = 0
        # What the two security steps found in this pass. As they stand, nobody looked, and a
        # reader must take that as security work that waits; nothing reads them yet (#556).
        # `claude_live` means something only when `security_issues` is a list.
        self.security_lanes = False
        self.security_issues = None
        self.claude_live = 0

    # -- pass.json and pass.log --

    def read_memory(self):
        path = os.path.join(folder(self.module), 'pass.json')
        try:
            with open(path, encoding='utf-8') as f:
                memory = json.load(f)
        except FileNotFoundError:
            memory = {'hand_offs': {}, 'starts': []}
        except (OSError, ValueError) as err:
            raise self.junior.Failure(f'{path}: cannot parse: {err}')
        if isinstance(memory, dict):
            for key in ('repositories', 'seats', 'checked', 'sweep', 'watches', 'returns',
                        'capped_seats', 'sonnets', 'untriaged', 'remainders'):
                memory.setdefault(key, {})
        if not (isinstance(memory, dict) and isinstance(memory.get('hand_offs'), dict)
                and isinstance(memory.get('starts'), list)
                and all(parse_time(at) for at in memory['starts'])
                and all(isinstance(entry, dict) and parse_time(entry.get('at'))
                        for entry in memory['hand_offs'].values())
                and well_formed(memory)):
            raise self.junior.Failure(f'{path}: cannot parse: not the record of a pass')
        self.stored = json.dumps(memory, sort_keys=True)
        memory.pop('unstarted', None)
        # added after `stored`, so that `finish` saves the first `since` in a pass with no change
        memory.setdefault('holds', {'since': stamp(self.clock()), 'repositories': {}})
        day_ago = self.clock() - datetime.timedelta(hours=24)
        memory['starts'] = [at for at in memory['starts'] if parse_time(at) > day_ago]
        self.memory = memory

    def read_directions(self):
        """Keep in `first_issues` what `directions.md` beside the host's policy file orders, and
        note why a file was ignored (`script/orchestrator_directions.py`)."""
        step = self.load_step('orchestrator_directions')
        path = os.path.join(os.path.dirname(self.module.policy_path()), step.FILE_NAME)
        self.first_issues, problem = step.first_issues(path)
        if problem is not None:
            self.notes.append(f'directions-ignored ({problem})')

    def listed(self, repository):
        """The numbers that `first_issues` orders in `repository`, in its order."""
        lower = repository.lower()
        return [number for name, number in self.first_issues if name == lower]

    def save(self):
        if self.dry:
            return
        directory = folder(self.module)
        text = json.dumps(self.memory, sort_keys=True)
        fd, temporary = tempfile.mkstemp(dir=directory, prefix='.pass-', suffix='.tmp')
        try:
            os.chmod(fd, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text + '\n')
            os.replace(temporary, os.path.join(directory, 'pass.json'))
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        self.stored = text

    def log(self, line):
        line = line.replace('\r', ' ').replace('\n', ' ')
        if self.dry:
            print(f'dry-run {line}')
            return
        path = os.path.join(folder(self.module), 'pass.log')
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
        print(line)

    def finish(self, ended=None):
        """Save what changed and write the pass's line; `ended` says why the pass ended."""
        if json.dumps(self.memory, sort_keys=True) != self.stored:
            self.save()
        state = self.module.snapshot()
        live = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        starting = self.junior.hand_offs(self.junior.HAND_OFF_STARTING)
        back = starts_part(self.memory['starts'], self.policy['starts_per_day'])
        parts = [f'{stamp(self.clock())} pass: started {len(self.started)}',
                 f'slots {len(live)}/{self.slots}', f"queued {len(state['queue'])}",
                 f'starting {len(starting)}', f'credit {self.word}',
                 *([f'refused by {self.why}'] if self.why else []),
                 *([f'kept {self.kept}'] if self.kept > 0 else []), *([back] if back else []),
                 *self.started, *self.notes]
        for (reason, detail), count in self.tally.items():
            parts.append(f'{reason} {count}' + (f' ({detail})' if detail else ''))
        for reason, names in self.left_out.items():
            parts.append(f"{reason} {len(names)} ({' '.join(names)})")
        if ended:
            parts.append(ended)
        self.log(' \u00b7 '.join(parts))
        return 0

    # -- the steps --

    def count(self, reason, detail=''):
        self.tally[reason, detail] = self.tally.get((reason, detail), 0) + 1

    def skip(self, record, reason, detail=''):
        print(f"skip {record.get('session')} {reason}")
        self.count(reason, detail)

    def end(self, records, word, free):
        for record in records:
            print(f"skip {record.get('session')} {word}")
        self.keep(free)
        return self.finish(word)

    def keep(self, free):
        """Note the slots that the work that waits needs, when none is free for it, and return the
        free slots: `free`, or fewer when another start took one."""
        state = self.module.snapshot()
        free = min(free, self.slots - self.live(state))
        count = 0
        if free <= 0 and len(self.memory['starts']) < self.policy['starts_per_day']:
            count = self.waiting(state)
        self.kept = count
        if not self.dry:
            self.module.keep_slots(count)
        return free

    def waiting(self, state):
        """How many slots the work that waits needs: the reviews and the queued starts of `state`,
        the hand-offs that could start and the ends that need a start."""
        # what a dry run said it would start from the reviews and the queue is still in the state
        count = (len(self.module.startable_reviews(state)) + len(state['queue'])
                 - self.foretold)
        count += sum(1 for record in self.junior.hand_offs()
                     if self.unfit(record) is None and record['session'] not in self.begun)
        try:
            ends = ended_juniors(self.junior, self.module, state, self.memory, self.clock())
        except self.junior.Failure:
            ends = []
        for found in ends:
            if found['session'] in self.begun:
                continue
            entry = return_entry(self.memory, found)
            age = self.age(found['ended'])
            if entry is None or (entry['step'] != 'started' and not given_up(entry, age)):
                count += 1
        return count

    def age(self, ended):
        """The age of the end that the time `ended` names."""
        return end_ages(self.junior, self.module, self.clock())(parse_time(ended))

    def unfit(self, record):
        """Why the hand-off `record` cannot start now whatever the slots: `bad-record`, `resting`,
        `senior-runs` or None."""
        if (not self.junior.HAND_OFF_KEYS <= set(record)
                or not all(isinstance(record[key], str)
                           for key in ('session', 'by', 'pull_request'))):
            return 'bad-record'
        failed = self.memory['hand_offs'].get(record['session'])
        if (failed is not None and self.clock() - parse_time(failed['at'])
                < datetime.timedelta(minutes=HAND_OFF_MINUTES)):
            return 'resting'
        if self.junior.launcher_running(record['by']):
            return 'senior-runs'
        return None

    def run(self):
        policy = self.policy = self.module.load_policy()
        self.slots = policy['slots']
        self.read_memory()
        self.read_directions()
        state = self.module.snapshot()
        # before every end of a pass, since a seat is seen only for a few passes
        self.record_capped(state)
        self.note_silent(state)
        if self.module.gate(state)[0] == self.module.PAUSED:
            return self.finish('paused')
        word = checkout_word(self.checkout, moves=not self.dry)
        if word is not None:
            if not self.dry:
                return self.finish(word)
            self.notes.append(word)
        if not self.dry:
            word = self.move()
            if word is not None:
                self.report_changed(word)
                return self.finish(word)
            # a move can take minutes, in which runs end and a person can pause the fleet
            state = self.module.snapshot()
            if self.module.gate(state)[0] == self.module.PAUSED:
                return self.finish('paused')
        # before every end for slots or the daily limit, so that a hold is reported and asked about
        if self.provider(policy):
            # a probe takes time too
            state = self.module.snapshot()
            if self.module.gate(state)[0] == self.module.PAUSED:
                return self.finish('paused')
        records = self.junior.hand_offs()
        left = {record.get('session') for record in
                records + self.junior.hand_offs(self.junior.HAND_OFF_STARTING)
                if isinstance(record.get('session'), str)}
        self.memory['hand_offs'] = {session: entry for session, entry in
                                    self.memory['hand_offs'].items() if session in left}
        # a released lane stays until the returns have dealt with it, and a claim for as long as
        # an end would, whatever the age of the end that it is about
        age_of = end_ages(self.junior, self.module, self.clock())
        self.memory['returns'] = {
            session: entry for session, entry in self.memory['returns'].items()
            if entry['step'] in FOLLOWED
            or age_of(parse_time(entry.get('taken')) or parse_time(entry['ended']))
            <= datetime.timedelta(hours=RETURN_HOURS)}
        reviews = self.module.startable_reviews(state)
        free = self.slots - self.live(state)
        if free <= 0:
            return self.end(records, 'slots-full', free)
        # read before anything starts, so that an unreadable ledger fails the pass here
        due = sweep_word(self.junior, self.module, state, self.memory, self.clock()) is None
        ends = ended_juniors(self.junior, self.module, state, self.memory, self.clock())
        if (not reviews and not records and not state['queue'] and not ends
                and free - self.held(state) < 1 and not due):
            return self.end(records, 'seat-slots', free)
        limit = policy['starts_per_day']
        if len(self.memory['starts']) >= limit:
            return self.end(records, 'daily-limit', free)
        allowed = self.credit(policy)
        if allowed == 0 and not reviews:
            return self.end(records, f'credit-{self.word}', free)
        word = self.github_word()
        if word is not None:
            return self.end(records, word, free)
        free, word = self.reviews(reviews, free, limit)
        if word is not None:
            return self.end(records, word, free)
        if allowed == 0:
            return self.end(records, f'credit-{self.word}', free)
        free, allowed, stop = self.starts(records, free, limit, allowed)
        if stop is None or stop[0] == 'behind-queue' or stop[0] not in STOPS:
            free, allowed, queue_stop = self.queued(free, limit, allowed)
            stop = queue_stop or stop
        # before the returns: `admit` takes a returning senior for new work, which an old note
        # would refuse
        free = self.keep(free)
        if stop is not None and stop[0] in STOPS:
            return self.finish()
        free, allowed, stopped = self.returns(free, limit, allowed)
        if not stopped:
            free, allowed, stopped = self.sonnets(free, limit, allowed)
        if not stopped:
            free, allowed, stopped = self.idle(free, limit, allowed)
        free = self.keep(free)
        if stopped:
            return self.finish()
        free, allowed, stopped = self.sweep(free, limit, allowed)
        if stopped:
            return self.finish()
        # a dry run leaves in the state what it said it would start, which is off `free` already
        free -= self.held(self.module.snapshot()) - self.foretold
        # the report of a sweep that this pass started comes next
        if not self.swept:
            free, allowed, stopped = self.watches(free, limit, allowed)
            if stopped:
                return self.finish()
        free, allowed = self.trial(free, limit, allowed)
        # only when a new lane could still start, so that no other pass asks
        self.new_work_waits = self.room(free, limit, allowed) and self.new_work_held()
        # a new lane goes before new seats, since one seat starts several lanes
        word = self.seats(free, limit, allowed)
        return self.finish(word or ('cheap-routes-busy' if self.new_work_waits else None))

    def credit(self, policy):
        """Read the credit word into `word`, `why` and `flash`: how many runs it allows, None for no
        limit of its own."""
        hold = self.junior.load_provider_hold()
        self.flash = self.junior.flash_host_of(self.junior.resolve_models()[0],
                                               policy['flash_host'])
        self.word, self.why = credit_word(
            self.junior, policy['reserve_usd'], self.clock(), self.credit_state,
            hold.read(hold.path(self.module.default_state_path())), self.flash)
        return ALLOWED.get(self.word, 0)

    def github_word(self):
        """`github-low` under `GITHUB_FLOOR`, `github-failed` when GitHub does not say, or None."""
        try:
            answer = json.loads(self.gh_read('api', 'rate_limit'))
            low = any([answer['resources'][name]['remaining'] < GITHUB_FLOOR
                       for name in ('graphql', 'core')])
        except (self.junior.Failure, KeyError, TypeError, ValueError):
            return 'github-failed'
        return 'github-low' if low else None

    def chain(self, state, step):
        """Start `step`, what `step_line` gives for the ended senior of `state`, within the limits
        of a pass: None, or why it is left to a pass ("THE CHAIN")."""
        kind, session, pull_request = step
        policy = self.policy = self.module.load_policy()
        self.slots, limit = policy['slots'], policy['starts_per_day']
        self.read_memory()
        if self.module.gate(self.module.snapshot())[0] == self.module.PAUSED:
            return 'paused'
        # before anything is asked for: the canary, which starts each step itself, sets a limit of 0
        if len(self.memory['starts']) >= limit:
            return 'daily-limit'
        word = checkout_word(self.checkout, moves=True)
        if word is not None:
            return word
        records = [record for record in self.junior.hand_offs()
                   if record.get('session') == session and record.get('by') == state['session']]
        if session is not None and not records:
            return 'no-hand-off'
        word = self.github_word()
        if word is not None:
            return word
        if session is None:
            word = self.load_step('orchestrator_idle').ask_now(
                self, self.passing_names(), self.load_step('orchestrator_sonnets'), state,
                kind.removesuffix('-review'), pull_request)
            if word is not None:
                return word
        board = self.module.snapshot()
        free = self.slots - self.live(board)
        # what waited before goes first, in the order of a pass
        if self.waiting(board) > free:
            return 'slots-short'
        if session is None:
            word = self.reviews(self.module.startable_reviews(board), free, limit)[1]
        else:
            self.starts(records, free, limit, self.credit(policy))
        # `review_wait next` starts each waiting review that fits, so another's may be all it started
        begun = self.started if session else f'review {pull_request}' in self.started
        return word or (None if begun else 'not-started')

    def forget_new_work(self):
        """Drop the times of the status's `false`."""
        for key in ('new_work_held_since', 'new_work_held_at'):
            self.memory.pop(key, None)

    def new_work_held(self):
        """Whether new work waits: the gateway's status says that only a dearer route is open
        ("NEW WORK" above)."""
        address = self.policy['new_work_status']
        if address is None:
            self.forget_new_work()
            return False
        start, cause = read_status(self.opener, address)
        if cause is not None:
            self.notes.append(f'new-work-status-unread ({cause})')
            return False
        if start:
            self.forget_new_work()
            return False
        now = stamp(self.clock())
        newest = self.memory.get('new_work_held_at')
        if (newest is None or self.clock() - parse_time(newest)
                >= datetime.timedelta(minutes=NEW_WORK_GAP_MINUTES)):
            self.memory['new_work_held_since'] = now
        since = self.memory.setdefault('new_work_held_since', now)
        self.memory['new_work_held_at'] = now
        if self.clock() - parse_time(since) < datetime.timedelta(hours=NEW_WORK_HOURS):
            return True
        self.notes.append('cheap-routes-busy-too-long')
        return False

    def provider(self, policy):
        """Report a hold on the Flash host once, ask the provider again when the hold, or the last
        probe, is PROBE_MINUTES old, and end the hold of a host that `flash_host` no longer names.
        True when a probe ran."""
        hold = self.junior.load_provider_hold()
        path = hold.path(self.module.default_state_path())
        host, now = policy['flash_host'], self.clock()
        record = hold.read(path)
        if record is not None and record['host'] != host:
            if not self.dry:
                hold.end(path, 'setting', host, now)
            return False
        record = hold.standing(path, host)
        if record is None:
            return False
        if 'reported' not in record:
            if self.dry:
                print(f"would report provider {record['word']}")
            else:
                self.log(f'{stamp(now)} ORCHESTRATOR {PROVIDER_ROUTES} {host}: {hold.text(record)};'
                         f' nothing starts on it until it answers or flash_host changes')
                hold.mark(path, 'reported', now)
        asked = hold.parse_time(record.get('probed', record['since']))
        if now - asked < datetime.timedelta(minutes=PROBE_MINUTES):
            return False
        if self.dry:
            print(f'would probe {host}')
            return False
        script = os.path.join(self.checkout, 'script', 'opencode_junior')
        self.allow_interrupt()
        self.command([sys.executable, script, 'probe'], START_SECONDS, STOP_SECONDS)
        record = hold.read(path)
        if record is not None and record.get('ended_by') == 'answer':
            self.log(f'{stamp(self.clock())} provider {host} answers')
        return True

    def note_silent(self, state):
        """Note `no-output <n>` when `n` live runs have given no output for `SILENT_MINUTES`
        (`script/orchestrator_silent.py`); it reads host files only."""
        runs = self.load_step('orchestrator_silent').silent_runs(
            self.junior, self.module, state, self.clock())
        if runs:
            self.notes.append(f'no-output {len(runs)}')

    def record_capped(self, state):
        """Keep in `capped_seats` each seat that runs, or ended a moment ago, when the kept count
        of unfinished pull requests is at the limit. A dry run records nothing."""
        now = self.clock()
        rest = datetime.timedelta(minutes=IDLE_REST_MINUTES)
        capped = self.memory['capped_seats'] = {
            session: at for session, at in self.memory['capped_seats'].items()
            if now - parse_time(at) < rest}
        if self.dry:
            return
        record = self.junior.read_unfinished(self.junior.unfinished_path(self.module))
        if record is None or record['count'] < self.policy['unfinished_limit']:
            return
        read = parse_time(record['read'])
        prefix = self.junior.SEAT_OWNER.format(repository='')
        seats = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))
                 and str(row.get('owner')).startswith(prefix)]
        for found in session_states(self.junior):
            ended = parse_time(found.get('ended'))
            if (found.get('agent') == self.junior.SEAT_ROLE and found.get('status') == 'ended'
                    and ended is not None
                    and now - ended < datetime.timedelta(minutes=CAP_SEEN_MINUTES)):
                seats.append(found)
        for seat in seats:
            session, started = seat.get('session'), parse_time(seat.get('started'))
            # a count from before the seat says nothing of why it stopped
            if isinstance(session, str) and started is not None and started <= read:
                capped[session] = stamp(now)

    def move(self):
        """Move the checkout with `script/stable_worktree move`: the word that ends the pass, or
        None."""
        script = os.path.join(self.checkout, 'script', 'stable_worktree')
        self.allow_interrupt()
        code, out, err, timed_out = self.command([sys.executable, script, 'move'], START_SECONDS,
                                                 STOP_SECONDS)
        lines = out.split('\n')
        if re.fullmatch(r'modes-restored [1-9][0-9]*', lines[0]):
            self.notes.append(lines.pop(0))
        if timed_out:
            return 'move-timeout'
        first = lines[0] if lines else ''
        prefix = 'stable_worktree: '
        moved = re.fullmatch(r'moved ([0-9a-f]{40}) to ([0-9a-f]{40})', first)
        if code == 0 and moved:
            return f'checkout-moved {moved[1][:12]} {moved[2][:12]}'
        if code == 1 and first.startswith('not moved: '):
            why = first.removeprefix('not moved: ')
            if why.startswith('it is on branch '):
                return 'on-branch'
            if why.startswith('it has changes: '):
                return f"checkout-changed ({why.removeprefix('it has changes: ')[:LINE_LIMIT]})"
            self.notes.append(f'not-moved ({why[:LINE_LIMIT]})')
        elif not (code == 0 and re.fullmatch(r'already at [0-9a-f]{40}', first)):
            lines = err.strip().splitlines()
            said = lines[-1].removeprefix(prefix) if lines else f'exit {code}'
            return f'move-failed ({said[:LINE_LIMIT]})'
        warned = [line for line in err.split('\n') if line.startswith(prefix)]
        if warned:
            self.notes.append(f'move-warned ({warned[-1].removeprefix(prefix)[:LINE_LIMIT]})')
        return None

    def report_changed(self, word):
        """Write one `ORCHESTRATOR` line when this pass is the second in a row that ends
        `checkout-changed`."""
        before = checkout_changed(self.module)
        if word.startswith('checkout-changed ') and before is not None and before[0] == 1:
            files = word.removeprefix('checkout-changed (').removesuffix(')')
            self.log(f'{stamp(self.clock())} ORCHESTRATOR '
                     + CHANGED_TEXT.format(before[1], files))

    def run_root(self):
        """The checkout that seats, sweeps, watch runs and `review_wait` start from, or None when
        `stable_worktree make` gives none; it asks once in a pass, at the first of them."""
        if self.root_asked:
            return self.root
        self.root_asked = True
        script = os.path.join(self.checkout, 'script', 'stable_worktree')
        self.allow_interrupt()
        code, out, err, timed_out = self.command([sys.executable, script, 'make'], START_SECONDS,
                                                 STOP_SECONDS)
        if timed_out:
            said = 'timeout'
        elif code != 0:
            lines = err.strip().splitlines()
            said = lines[-1].removeprefix('stable_worktree: ') if lines else f'exit {code}'
        else:
            line = out.removesuffix('\n')
            path = line.removeprefix('worktree ')
            if line == 'following stable':
                self.root = self.checkout
            elif (line.startswith('worktree ') and os.path.isabs(path)
                    and re.fullmatch(r'[0-9a-f]{40}', os.path.basename(path))
                    and os.path.isdir(path)):
                self.root = path
            said = 'unexpected answer'
        if self.root is None:
            self.notes.append(f'worktree-failed ({said[:LINE_LIMIT]})')
        return self.root

    def live(self, state):
        return sum(1 for row in state['rows'] if self.module.is_alive(row.get('pid')))

    def held(self, state):
        """The free slots that are spoken for: the queue, the waiting reviews that do not rest,
        and one for the first lane of each live seat that has none, which in a dry run includes
        each queued seat that it said it would start."""
        prefix = self.junior.SEAT_OWNER.format(repository='')
        alive = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        seats_with_lane = {self.seat_of(row) for row in alive} - {None}
        without_lane = sum(
            1 for row in alive if str(row.get('owner')).startswith(prefix)
            and not (isinstance(row.get('session'), str) and row['session'] in seats_with_lane))
        return (len(state['queue']) + len(self.module.startable_reviews(state)) + without_lane
                + self.foretold_seats)

    def seat_of(self, row):
        """The session of the seat that the run of `row` is a lane of, or None."""
        session = row.get('session')
        if not isinstance(session, str):
            return None
        found = self.junior.read_state(self.junior.session_path(session, '.json'))
        seat = None if found is None else found.get('seat_session')
        return seat if isinstance(seat, str) else None

    def starts(self, records, free, limit, allowed):
        stop = None
        ordered = self.ordered_by_level(
            records, lambda record: self.pull_rank_for(record.get('pull_request')))
        for record in ordered:
            if stop is None:
                if free <= 0:
                    stop = ('slots-full', '')
                elif len(self.memory['starts']) >= limit:
                    stop = ('daily-limit', '')
                elif allowed == 0:
                    stop = (f'credit-{self.word}', '')
            if stop is not None:
                self.skip(record, *stop)
                continue
            why = self.unfit(record)
            if why is not None:
                self.skip(record, why)
                continue
            reason, detail = self.start(record)
            if reason == 'started':
                self.begun.add(record['session'])
                free -= 1
                if allowed is not None:
                    allowed -= 1
                said = f"junior {record['session']} {record['pull_request']}"
                print(f'would start {said}' if self.dry else said)
                self.started.append(said)
                continue
            self.skip(record, reason, detail)
            if self.flash is None and detail.startswith('no start on '):
                continue
            if reason in STOPS:
                stop = (reason, detail)
        return free, allowed, stop

    def launch(self, verb, session):
        script = os.path.join(self.checkout, 'script', 'opencode_junior')
        return self.command([sys.executable, script, verb, session], START_SECONDS, STOP_SECONDS)

    def rest(self, session):
        self.memory['hand_offs'][session] = {'at': stamp(self.clock())}
        self.save()

    def count_start(self):
        """Count one start and save before it runs, so that a crash counts one too many and never
        one too few; returns the time counted."""
        at = stamp(self.clock())
        self.memory['starts'].append(at)
        self.save()
        return at

    def allow_interrupt(self):
        if not self.interruptible:
            # so that a child does not inherit an ignored SIGINT
            signal.signal(signal.SIGINT, signal.default_int_handler)
            self.interruptible = True

    def start(self, record):
        """One `junior-start`: `(reason, detail)`. The start is counted before it runs, so that a
        crash counts a start that may not have happened and never misses one."""
        session = record['session']
        at = self.count_start()
        if self.dry:
            return 'started', ''
        self.allow_interrupt()
        code, out, err, timed_out = self.launch('junior-start', session)
        if timed_out:
            self.rest(session)
            return 'start-timeout', ''
        if code == 0 and f'session {session}' in out.split('\n'):
            return 'started', ''
        if code != 0:
            self.memory['starts'].remove(at)
            self.save()
        message = launcher_message(err)
        reason = classify(message, record)
        if reason == 'host-refused':
            return reason, message
        if reason == 'withdrawn':
            return self.withdraw(session)
        if reason == 'set-aside':
            return reason, record['pull_request']
        if reason == 'failed':
            self.rest(session)
            return reason, (message or '')[:LINE_LIMIT]
        return reason, ''

    def withdraw(self, session):
        code, _out, err, timed_out = self.launch('withdraw', session)
        if code == 0 and not timed_out:
            return 'withdrawn', ''
        return 'withdraw-failed', (launcher_message(err) or '')[:LINE_LIMIT]

    # -- the reviews and the queue --

    def say(self, said):
        """Print one start and add it to the pass's line."""
        print(f'would start {said}' if self.dry else said)
        self.started.append(said)

    def uncount(self, at):
        self.memory['starts'].remove(at)
        self.save()

    def reviews(self, waiting, free, limit):
        """Start the waiting reviews with `review_wait next`: `(free, word)`, the slots left, and
        `daily-limit` when too few starts are left, else None."""
        if not waiting or free <= 0:
            return free, None
        most = min(free, len(waiting))
        if limit - len(self.memory['starts']) < most:
            return free, 'daily-limit'
        if not self.dry:
            root = self.run_root()
            if root is None:
                return free, None
        times = [self.count_start() for _ in range(most)]
        if self.dry:
            for entry in waiting[:most]:
                self.say(f"review {entry.get('pull_request')}")
            self.foretold += most
            return free - most, None
        self.allow_interrupt()
        script = os.path.join(root, 'script', 'review_wait')
        code, out, err, timed_out = self.command([sys.executable, script, 'next'], START_SECONDS,
                                                 STOP_SECONDS)
        started = 0
        for line in out.split('\n'):
            found = REVIEW_STARTED_LINE.fullmatch(line)
            if found:
                self.say(f'review {found[1]}')
                started += 1
                continue
            found = REVIEW_DROPPED_LINE.fullmatch(line)
            if found:
                self.count('review-dropped', f'{found[1]} {found[2]}')
        if timed_out:
            self.count('review-timeout')
            return free - most, None
        for at in times[started:]:
            self.uncount(at)
        if code != 0:
            lines = err.strip().splitlines() or out.strip().splitlines() or ['']
            self.count('review-failed', lines[-1][:LINE_LIMIT])
        return free - started, None

    def queue_state(self):
        """A fresh state without the rows whose process is gone, as `drain` sees it."""
        state = self.module.snapshot()
        state['rows'] = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        return state

    def queued(self, free, limit, allowed):
        """Start the queued entries that the limits allow: `(free, allowed, stop)`, where `stop`
        is None or the `(reason, detail)` of a refusal that ends the pass."""
        if self.dry:
            return (*self.foretell(free, limit, allowed), None)
        number = 0
        while free > 0 and len(self.memory['starts']) < limit and allowed != 0:
            state = self.queue_state()
            if not state['queue']:
                break
            entry = state['queue'][self.module.next_index(self.policy, state)]
            if number == 0:
                try:
                    self.junior.find_binary()
                except self.junior.Failure as err:
                    self.count('host-refused', str(err))
                    return free, allowed, ('host-refused', str(err))
            number += 1
            owner, lane = entry.get('owner'), entry.get('lane')
            detached = (entry.get('args') or {}).get('detach') is True
            at = self.count_start()
            self.allow_interrupt()
            log = os.path.join(folder(self.module), f'drain-{os.getpid()}-{number}.log')
            script = os.path.join(self.checkout, 'script', 'opencode_junior')
            # a refusal comes back within 30 seconds, and a foreground run holds the pass no longer
            code, out = self.spawn_command([sys.executable, script, 'drain'], log,
                                           START_SECONDS if detached else 30)
            less = allowed if allowed is None else allowed - 1
            if code is None:
                if detached:
                    self.count('queue-timeout', log)
                else:
                    self.say(f'queued foreground {lane}')
                    # the log holds the only copy of that run's report
                    self.count('queue-foreground', log)
                return free - 1, less, None
            with contextlib.suppress(OSError):
                os.unlink(log)
            lines = out.split('\n')
            if code == 0:
                found = next(filter(None, map(SESSION_LINE.fullmatch, lines)), None)
                if found:
                    self.say(f'queued {found[1]} {lane}')
                    free, allowed = free - 1, less
                    continue
                if 'orchestrator: queue empty' in lines:
                    self.uncount(at)
                    break
                waits = re.escape(QUEUED_PREFIX) + r'[0-9]+ \((.*)\)'
                found = next(filter(None, (re.fullmatch(waits, line) for line in lines)), None)
                if found:
                    self.uncount(at)
                    self.count('queue-waits', found[1])
                    break
            message = launcher_message(out)
            said = (message or '')[:LINE_LIMIT]
            if code != 0:
                self.uncount(at)
                reason = classify(message, {'session': '', 'pull_request': ''})
                if reason in ('paused', 'host-refused'):
                    self.count(reason, said)
                    return free, allowed, (reason, said)
            self.count('queue-failed', f'{owner} {lane} {said}'.rstrip())
            break
        return free, allowed, None

    def foretell(self, free, limit, allowed):
        """The queued starts of a dry run, taken off a copy of the queue: `(free, allowed)`."""
        state = self.queue_state()
        queue = state['queue']
        while queue and free > 0 and len(self.memory['starts']) < limit and allowed != 0:
            index = self.module.next_index(self.policy, state)
            entry = queue[index]
            owner = entry.get('owner')
            if (sum(1 for row in state['rows'] if row.get('owner') == owner)
                    >= self.policy['per_owner']):
                break
            del queue[index]
            state['rows'].append({'owner': owner, 'pid': os.getpid()})
            self.count_start()
            self.say(f"queued {owner} {entry.get('lane')}")
            free -= 1
            if allowed is not None:
                allowed -= 1
            self.foretold += 1
            if str(owner).startswith(self.junior.SEAT_OWNER.format(repository='')):
                self.foretold_seats += 1
            if (entry.get('args') or {}).get('detach') is not True:
                break
        return free, allowed

    # -- the returns --

    def room(self, free, limit, allowed):
        """Whether one more start fits."""
        return free > 0 and len(self.memory['starts']) < limit and allowed != 0

    def returns(self, free, limit, allowed):
        """Start a senior for each ended junior that nobody took: `(free, allowed, stop)`, where
        `stop` ends the pass's new starts."""
        try:
            state = self.module.snapshot()
            ends = ended_juniors(self.junior, self.module, state, self.memory, self.clock())
            if not ends:
                return free, allowed, False
            if not self.room(free, limit, allowed):
                # only a released lane can need something that is no start
                ends = [found for found in ends
                        if (return_entry(self.memory, found) or {}).get('step') in FOLLOWED]
                if not ends:
                    return free, allowed, False
            ids, records = ledger_agents(self.junior)
        except self.junior.Failure:
            self.count('return-ledger-unread')
            return free, allowed, True
        ends = self.ordered_by_level(
            ends, lambda found: self.pull_rank_for(found.get('pull_request')))
        try:
            answers = self.read_returns(ends)
        except ReadFailed as err:
            self.notes.append(f'github-failed {err}')
            return free, allowed, False
        for found, answer in zip(ends, answers):
            word = self.one_return(found, answer, ids, records,
                                   self.room(free, limit, allowed))
            if word == 'started':
                self.begun.add(found['session'])
                free -= 1
                if allowed is not None:
                    allowed -= 1
            elif word == 'rest':
                return free, allowed, True
        return free, allowed, False

    def read_returns(self, ends):
        """What GitHub says of the pull request of each of `ends`, in their order: one query for
        all, and one each when GitHub does not know one of them, which then gives None."""
        def ask(pull_requests):
            query = returns_query(pull_requests)
            return self.read(lambda: parse_returns(
                self.gh_read('api', 'graphql', '-f', 'query=' + query), len(pull_requests)))

        pull_requests = [found['pull_request'] for found in ends]
        try:
            return ask(pull_requests)
        except ReadFailed as err:
            if not str(err).startswith(UNKNOWN_ANSWER):
                raise
        if len(pull_requests) == 1:
            return [None]
        answers = []
        for pull_request in pull_requests:
            try:
                answers += ask([pull_request])
            except ReadFailed as err:
                if not str(err).startswith(UNKNOWN_ANSWER):
                    raise
                answers.append(None)
        return answers

    def one_return(self, found, answer, ids, records, room):
        """Deal with one ended junior: 'started', 'rest' when nothing else may start in this
        pass, or None. Without `room` it starts nothing."""
        session, pull_request = found['session'], found['pull_request']
        if answer is None:
            # not done: GitHub says the same of a pull request that the login cannot see for a
            # while, and a released lane would then be lost to the sweep
            self.skip_return(pull_request, 'unknown to GitHub')
            self.notes.append(f'return-held {pull_request} (unknown to GitHub)')
            return None
        entry = return_entry(self.memory, found)
        releasing = entry is not None and entry['step'] == 'releasing'
        started = entry is not None and entry['step'] == 'started'
        if answer.state != 'OPEN':
            self.done(found)
            self.skip_return(pull_request, 'closed')
            return None
        named = self.junior.OWNER_LINE.search(answer.body)
        if named is None:
            self.no_owner_line(found)
            return None
        mine = own_line(answer.body, named, entry)
        # after a start only the pass's own line is of interest: any other was written since
        if not mine and (started or named[1] != found['owner']):
            self.went_on(found, entry)
            self.skip_return(pull_request, 'taken')
            return None
        # a senior that ran and left the pass's own line ended without taking the lane
        if ((mine and (started or self.senior_since(found, entry)))
                or given_up(entry, self.age(found['ended']))):
            self.give_up(found)
            return None
        why = self.why_held(found, answer, ids, records)
        if why is not None:
            # a line that this pass left at `none` would be lost to every sweep
            if mine:
                self.give_up(found)
                if return_entry(self.memory, found)['step'] != 'done':
                    return None
            else:
                self.done(found)
            self.skip_return(pull_request, why)
            self.notes.append(f'return-held {pull_request} ({why})')
            return None
        if not room:
            return None
        if self.dry:
            self.count_start()
            print(f'would return {pull_request}')
            self.started.append(f'would return {pull_request}')
            return 'started'
        brief = self.waited(session, pull_request, answer.labels)
        if brief is None:
            self.count('return-failed', pull_request)
            # a record that released nothing must not let a pass accept the owner `none`
            kept = {'written': entry['written']} if releasing else {}
            self.memory['returns'][session] = {
                'ended': found['ended'], 'at': stamp(self.clock()),
                'step': 'releasing' if releasing else 'resting',
                'failures': entry['failures'] if releasing else 0, **kept}
            self.save()
            return None
        path = self.write_brief(f'return--{session}.md', brief)
        # saved before the line is touched: a pass cut short after the edit would otherwise leave
        # an owner `none`, which no sweep lists
        # a line that is the pass's own already keeps its time, or the record would not know it
        written = entry['written'] if mine else self.minute()
        # a second look: this pass may have started juniors and read GitHub since the first
        if lane_runs(self.junior, self.module, self.module.snapshot(), found,
                     session_states(self.junior), ids, records):
            return None
        self.memory['returns'][session] = {
            'ended': found['ended'], 'at': stamp(self.clock()), 'step': 'releasing',
            'written': written, 'failures': entry['failures'] if releasing else 0}
        self.save()
        try:
            said = self.set_owner(found, 'none')
        except ReadFailed:
            self.count('return-failed', pull_request)
            self.return_failed(found)
            return 'rest'
        if said == 'empty':
            self.no_owner_line(found)
            return None
        if said != 'set' and not (said == 'already' and releasing):
            self.went_on(found, entry)
            return None
        parent = ids.by_handle(records, session)['parent']
        at = self.count_start()
        word = self.begin(['start', found['worktree'], path, '--agent', 'senior-engineer',
                           '--parent', parent, '--detach', '--pull-request', pull_request],
                          at, 'return', pull_request)
        if word == 'started':
            self.memory['returns'][session]['step'] = 'started'
            self.save()
            return 'started'
        if word != 'queued':
            self.return_failed(found)
        return 'rest'

    def why_held(self, found, answer, ids, records):
        """Why a pass may not start this senior, or None."""
        if silent_twice(self.junior, found, found['pull_request'], self.clock()):
            return 'no event twice'
        own = ids.by_handle(records, found['session'])
        parent = records.get(own['parent']) if own is not None else None
        if parent is None:
            return 'unknown parent'
        model = parent['model']
        ordinary_opus = (parent['harness'] == 'claude-code'
                         and parent['agent_type'] in self.junior.LANE_ROLES
                         and model == self.junior.CLAUDE_OPUS)
        if not ordinary_opus and (parent['harness'] != 'opencode'
                                  or (isinstance(model, str)
                                      and model.startswith('claude-code/'))):
            return 'claude lane'
        if parent['agent_type'] not in self.junior.LANE_ROLES or not isinstance(model, str):
            return 'unknown parent'
        if len(answer.labels) >= 100:
            return 'too many labels'
        # the author is not read: the line only holds the lane for the next sweep
        if (answer.total > 100
                or any(line.strip() == 'STOP sonnet-fallback'
                       for text in answer.comments for line in text.splitlines())):
            return 'sonnet fallback'
        worktree = found.get('worktree')
        if not (isinstance(worktree, str) and os.path.isdir(worktree)):
            return 'no worktree'
        day_ago = self.clock() - datetime.timedelta(hours=24)
        recent = [at for at in senior_starts(self.junior, found['pull_request']) if at > day_ago]
        if len(recent) >= RETURN_LIMIT:
            return 'over the limit'
        return None

    def done(self, found):
        """Mark this end as dealt with."""
        entry = return_entry(self.memory, found)
        self.memory['returns'][found['session']] = {
            'ended': found['ended'], 'at': stamp(self.clock()), 'step': 'done',
            'failures': entry['failures'] if entry is not None else 0}

    def went_on(self, found, entry):
        """Mark this end as dealt with by whoever wrote the owner line. The claim of a `take`,
        which `entry` holds, stays for the watch runs."""
        self.done(found)
        if entry is not None and 'taken' in entry:
            self.memory['returns'][found['session']].update(taken=entry['taken'], seen=True)

    def skip_return(self, pull_request, why):
        if self.dry:
            print(f'skip return {pull_request} {why}')

    def no_owner_line(self, found):
        self.done(found)
        self.skip_return(found['pull_request'], 'no owner line')
        self.notes.append('return-held (no owner line)')

    def waited(self, session, pull_request, labels):
        """The brief of the returning senior, from the junior's waiter and the labels of the pull
        request, or None."""
        self.allow_interrupt()
        script = os.path.join(self.checkout, 'script', 'opencode_junior')
        code, out, _err, timed_out = self.command(
            [sys.executable, script, 'wait', session, '--timeout', '0'], START_SECONDS,
            STOP_SECONDS)
        first = (f'junior {re.escape(session)} (done|stopped|failed|refused) '
                 f'{re.escape(pull_request)}')
        if timed_out or code != 0 or not re.fullmatch(first, out.split('\n', 1)[0]):
            return None
        holds = [label for label in RETURN_HOLD_LABELS if label in labels]
        last = RETURN_MAY_NOT_ARM.format(' and '.join(holds)) if holds else RETURN_MAY_ARM
        return out + ('' if out.endswith('\n') else '\n') + '\n' + last + '\n'

    def minute(self):
        return self.clock().strftime(MINUTE_FORMAT)

    def set_owner(self, found, owner):
        """Read the body again and write `owner` on its lane line: `none`, with the record's
        `written`, over the junior's owner, or the junior's owner, with the present time, over the
        pass's own line. 'set' when it did, 'already' when there is nothing to write, 'other' when
        somebody else wrote the line, and 'empty' when the body has no lane line. ReadFailed when
        `gh` fails."""
        repository, number = found['pull_request'].split('#')
        entry = return_entry(self.memory, found)

        def view():
            out = self.gh_read('pr', 'view', number, '--repo', repository, '--json', 'body')
            return json.loads(out)['body'] or ''

        body = self.read(view)
        named = self.junior.OWNER_LINE.search(body)
        if named is None:
            return 'empty'
        mine = own_line(body, named, entry)
        if owner == 'none':
            if mine:
                return 'already'
            if named[1] != found['owner']:
                return 'other'
            at = entry['written']
        else:
            if named[1] == owner:
                return 'already'
            if not mine:
                return 'other'
            at = self.minute()
        new = reowned(body, named, owner, at)
        fd, path = tempfile.mkstemp(dir=folder(self.module), prefix='.body-', suffix='.md')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='') as f:
                f.write(new)
            self.read(self.gh_read, 'pr', 'edit', number, '--repo', repository, '--body-file',
                      path)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(path)
        return 'set'

    def return_failed(self, found):
        """Count one failure of a release or a start against its record."""
        entry = self.memory['returns'][found['session']]
        entry['failures'] += 1
        entry['at'] = stamp(self.clock())
        if entry['failures'] >= RETURN_TRIES:
            # a senior that the last start left behind may still run: it is followed, not undone
            if self.senior_since(found, entry):
                entry['step'] = 'started'
            else:
                self.save()
                self.give_up(found)
                return
        self.save()

    def senior_since(self, found, entry):
        """Whether a senior that names the pull request started at or after `written`."""
        written = parse_minute(entry['written'])
        return any(at >= written
                   for at in senior_starts(self.junior, found['pull_request']))

    def give_up(self, found):
        """Give the owner of a released lane back to the junior, so that the sweep lists it. When
        the edit fails, the record stays for the next pass."""
        pull_request = found['pull_request']
        if self.dry:
            self.skip_return(pull_request, 'given up')
            return
        try:
            said = self.set_owner(found, found['owner'])
        except ReadFailed:
            self.count('return-failed', pull_request)
            return
        if said == 'empty':
            self.no_owner_line(found)
            return
        self.done(found)
        if said != 'other':
            self.notes.append(f'return-given-up {pull_request}')

    # -- the Sonnet seniors --

    def sonnets(self, free, limit, allowed):
        """Start the Claude seniors that are due (`script/orchestrator_sonnets.py`):
        `(free, allowed, stop)`, where `stop` ends the pass's new starts."""
        step = self.load_step('orchestrator_sonnets')
        return step.sonnets(self, self.passing_names(), free, limit, allowed)

    # -- the idle lanes --

    def idle(self, free, limit, allowed):
        """Queue each review that a lane waits for and nobody queued, and start a senior for each
        lane whose senior ended with nothing to wait for (`script/orchestrator_idle.py`): `(free,
        allowed, stop)`, where `stop` ends the pass's new starts."""
        step = self.load_step('orchestrator_idle')
        report = functools.partial(self.load_step('orchestrator_unstarted').unstarted, idle=step)
        return step.idle(self, self.passing_names(), self.load_step('orchestrator_sonnets'), report,
                         free, limit, allowed)

    def load_step(self, name):
        """The module `script/<name>.py` that lies beside this one."""
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
        return self.junior.load_beside(name, path)

    def passing_names(self):
        """What the steps for the Claude seniors and the idle lanes take from this module."""
        return types.SimpleNamespace(
            HAND_OFF_MINUTES=HAND_OFF_MINUTES, RETURN_MAY_ARM=RETURN_MAY_ARM,
            START_SECONDS=START_SECONDS, STOP_SECONDS=STOP_SECONDS, LINE_LIMIT=LINE_LIMIT,
            ReadFailed=ReadFailed,
            parse_time=parse_time, stamp=stamp, session_states=session_states,
            ledger_agents=ledger_agents, lane_runs=lane_runs, return_entry=return_entry,
            reowned=reowned, RETURN_MINUTES=RETURN_MINUTES, RETURN_HOURS=RETURN_HOURS,
            RETURN_LIMIT=RETURN_LIMIT, senior_starts=senior_starts, end_ages=end_ages,
            silent_twice=silent_twice, folder=folder)

    # -- the trial reviews --

    def trial(self, free, limit, allowed):
        """Start the trial review that is due with `trial_review.py next`: `(free, allowed)`."""
        if (self.limited(free, limit, allowed) is not None
                or not self.load_step('trial_review').waits(self.module)):
            return free, allowed
        unowned = sum(1 for row in self.module.snapshot()['rows']
                      if row.get('owner') == 'none' and self.module.is_alive(row.get('pid')))
        if self.policy['per_owner'] - unowned < 2:
            self.count('trial-waits', 'owner cap')
            return free, allowed
        root = None if self.dry else self.run_root()
        if root is None and not self.dry:
            return free, allowed
        at = self.count_start()
        if self.dry:
            self.say('trial review')
        else:
            self.allow_interrupt()
            script = os.path.join(root, 'script', 'trial_review.py')
            code, out, err, timed_out = self.command([sys.executable, script, 'next'],
                                                     START_SECONDS, STOP_SECONDS)
            found = TRIAL_STARTED_LINE.fullmatch(out.removesuffix('\n'))
            if found is None and not timed_out:
                self.uncount(at)
                lines = (err if code else out).strip().splitlines() or [f'exit {code}']
                self.count('trial-failed' if code else 'trial-waits', lines[-1][:LINE_LIMIT])
                return free, allowed
            if timed_out:
                self.count('trial-timeout')
            else:
                self.say(f'trial review {found[1]}')
        return free - 1, allowed if allowed is None else allowed - 1

    # -- the Opus seniors of security issues --

    def opus_issues(self, free, limit, allowed):
        """Start the first Claude Opus senior of a security issue with no pull request
        (`script/orchestrator_opus_issues.py`): `(free, allowed, stop)`, where `stop` ends the
        pass's new starts."""
        step = self.load_step('orchestrator_opus_issues')
        return step.opus_issues(self, self.passing_names(),
                                self.load_step('orchestrator_sonnets'),
                                self.load_step('orchestrator_asks'), self.scripts, free, limit,
                                allowed)

    # -- the sweep --

    def count_orchestrator(self):
        """Note once how many `ORCHESTRATOR` lines the report of an ended sweep holds. A ledger that
        cannot be read leaves them to a later pass."""
        try:
            previous = previous_sweep(self.junior)
        except self.junior.Failure:
            return
        if previous is None:
            return
        session, state = previous[0]['handle'], previous[1]
        if state.get('status') != 'ended' or self.memory.get('sweep_counted') == session:
            return
        count = sum(line.strip(' \t*`-').startswith('ORCHESTRATOR ')
                    for line in self.junior.last_message(state).split('\n'))
        self.memory['sweep_counted'] = session
        if count:
            self.notes.append(f'orchestrator {count} ({session})')

    def sweep(self, free, limit, allowed):
        """Start the sweep that is due: `(free, allowed, stop)`, where `stop` ends the pass's new
        starts."""
        self.count_orchestrator()
        if free <= 0 or len(self.memory['starts']) >= limit or allowed == 0:
            return free, allowed, False
        try:
            word = sweep_word(self.junior, self.module, self.module.snapshot(), self.memory,
                              self.clock())
        except self.junior.Failure:
            self.count('sweep-ledger-unread')
            return free, allowed, True
        if word is not None:
            # `sweep-later` would be on nearly every line, and `status` says when one is due
            if word != 'sweep-later':
                if self.dry:
                    print(f'skip sweep {word}')
                self.count(word)
            return free, allowed, False
        root = None
        if not self.dry:
            root = self.run_root()
            if root is None:
                return free, allowed, True
        brief = None if self.dry else self.write_brief('sweep.md', 'sweep the board\n')
        self.memory['sweep'] = {'at': stamp(self.clock())}
        at = self.count_start()
        if self.dry:
            print('would sweep')
            self.started.append('would sweep')
        elif self.begin(['start', root, brief, '--agent', self.junior.SWEEP_ROLE,
                         '--parent', 'none', '--detach'], at, 'sweep', '', root) != 'started':
            return free, allowed, True
        self.swept = True
        return free - 1, allowed if allowed is None else allowed - 1, False

    # -- the watch runs --

    def watches(self, free, limit, allowed):
        """Start the watch runs that ended runs ask for: `(free, allowed, stop)`, where `stop`
        ends the pass's new starts."""
        if self.limited(free, limit, allowed) is not None:
            return free, allowed, False
        try:
            targets, refused, over, held = watch_targets(self.junior, self.module.snapshot(),
                                                         self.memory, self.clock())
        except self.junior.Failure:
            self.count('watch-ledger-unread')
            return free, allowed, True
        for _ in range(refused):
            self.count('watch-refused')
        for _ in range(over):
            self.count('watch-over-limit')
        for pull_request in held:
            self.count('watch-held', pull_request)
        rest = datetime.timedelta(minutes=HAND_OFF_MINUTES)
        self.memory['watches'] = {
            name: entry for name, entry in self.memory['watches'].items()
            if self.clock() - parse_time(entry['at']) < rest}
        # from before the first start of this step, since each start adds such a row
        unowned = sum(1 for row in self.module.snapshot()['rows']
                      if row.get('owner') == 'none' and self.module.is_alive(row.get('pid')))
        number = 0
        for pull_request in targets:
            if self.limited(free, limit, allowed) is not None:
                break
            # one admission of the passes' own owner stays for the next sweep
            if self.policy['per_owner'] - unowned - number < 2:
                self.count('watch-owner-cap')
                break
            if pull_request.lower() in self.memory['watches']:
                self.count('watch-rests', pull_request)
                continue
            root = None
            if not self.dry:
                root = self.run_root()
                if root is None:
                    return free, allowed, True
            number += 1
            brief = None
            if not self.dry:
                name = 'watch--' + pull_request.replace('/', '--').replace('#', '--') + '.md'
                brief = self.write_brief(name, f'watch {pull_request}\n')
            at = self.count_start()
            if self.dry:
                print(f'would watch {pull_request}')
                self.started.append(f'would watch {pull_request}')
            else:
                said = self.begin(['start', root, brief, '--agent', self.junior.SWEEP_ROLE,
                                   '--parent', 'none', '--detach', '--pull-request',
                                   pull_request], at, 'watch', pull_request, root)
                if said != 'started':
                    if said != 'queued':
                        self.memory['watches'][pull_request.lower()] = {'at': stamp(self.clock())}
                    return free, allowed, True
            free -= 1
            if allowed is not None:
                allowed -= 1
        return free, allowed, False

    # -- the seats --

    def item_state(self, item, wait_trusted):
        """`item_state` of `script/sonnet_fallback.py` for `item`, read once in a pass; ReadFailed
        when it cannot be read, and again for each later ask."""
        if item not in self.item_ends:
            fallback = self.junior.load_sonnet_fallback()
            try:
                self.item_ends[item] = (self.read(fallback.item_state, self.gh_read, item,
                                                  wait_trusted), None)
            except ReadFailed as err:
                self.item_ends[item] = (None, err)
        state, failed = self.item_ends[item]
        if failed is not None:
            raise failed
        return state

    def item_end(self, item, wait_trusted):
        """`item_end` of `script/sonnet_fallback.py` for `item`, read once in a pass; ReadFailed
        when it cannot be read, and again for each later ask."""
        return self.item_state(item, wait_trusted)[1]

    def read(self, function, *args):
        """`function(*args)`, a read of GitHub, within `READ_SECONDS`; ReadFailed otherwise. A
        read inside another keeps the time limit of the outer one, which goes on after it."""
        def alarm(_signum, _frame):
            raise ReadTimeout()

        former = signal.signal(signal.SIGALRM, alarm)
        # the seconds that an outer read has left, 0 when there is none
        outer, began = 0, time.monotonic()
        try:
            try:
                try:
                    outer = signal.setitimer(signal.ITIMER_REAL, READ_SECONDS)[0]
                    if 0 < outer < READ_SECONDS:
                        signal.setitimer(signal.ITIMER_REAL, outer)
                    return function(*args)
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
            except ReadTimeout:
                raise ReadFailed(f'no answer in {READ_SECONDS} s')
            except Exception as err:
                first = (str(err).splitlines() or [''])[0][:LINE_LIMIT]
                raise ReadFailed(first or type(err).__name__)
        finally:
            signal.signal(signal.SIGALRM, signal.SIG_DFL if former is None else former)
            if outer:
                signal.setitimer(signal.ITIMER_REAL,
                                 max(outer - (time.monotonic() - began), 0.01))

    def limited(self, free, limit, allowed):
        """The word that lets no seat start, or None."""
        if free < SEAT_SLOTS:
            return 'seat-slots'
        if len(self.memory['starts']) >= limit:
            return 'daily-limit'
        if allowed == 0:
            return f'credit-{self.word}'
        return None

    def seat_limited(self, free, limit, allowed):
        """`limited`, or `seat-daily-limit` once the seats' share of the day's starts is used."""
        word = self.limited(free, limit, allowed)
        if word is not None:
            return word
        if len(self.memory['starts']) >= seat_limit(limit):
            return 'seat-daily-limit'
        return None

    def drop(self, repository, reason):
        """Leave a repository out. A real pass only counts it: the list is long and the same at
        each pass."""
        if self.dry:
            print(f'skip {repository} {reason}')
        self.count(reason)

    def leave_out(self, repository, reason):
        """Leave a repository out, and name it on the line of the pass."""
        if self.dry:
            print(f'skip {repository} {reason}')
        self.left_out.setdefault(reason, []).append(repository)

    def owner_seats(self, state):
        """The seats that run or are queued on this host, whoever started them; a seat's lane
        has another owner."""
        prefix = self.junior.SEAT_OWNER.format(repository='')
        running = sum(1 for row in state['rows'] if self.module.is_alive(row.get('pid'))
                      and str(row.get('owner')).startswith(prefix))
        return running + sum(1 for entry in state['queue']
                             if str(entry.get('owner')).startswith(prefix))

    def scripts(self):
        """The repo-owner scripts that the seating tests call, loaded once in a pass."""
        if self.loaded is None:
            self.loaded = self.read(self.load_scripts)
        return self.loaded

    def trust(self, scripts):
        """The trust lists, read once in a pass."""
        if self.lists is None:
            self.lists = self.read(scripts.trust.load_trust, scripts.settings)
        return self.lists

    def review_trust(self):
        """The trusted reviewers, read once in a pass: `(triage, trusted)`. A read that raises
        keeps nothing, so a later caller tries again."""
        if self.reviewers is None:
            triage = self.junior.load_repo_script('triage')
            self.reviewers = (triage, self.read(
                lambda: triage.trust.load_review_trust(triage.config.load(),
                                                       run=self.gh_read)))
        return self.reviewers

    def waiting_graph(self, scripts):
        """The waiting graph of deps.py, read once in a pass; a failed read is noted and leaves
        the order by each issue's own Priority."""
        if self.waiting_map is None:
            try:
                found = self.read(scripts.deps.waiting_graph, scripts.settings,
                                  self.trust(scripts), self.gh_read)
            except ReadFailed as err:
                self.notes.append(f'waiting-unread {err}')
                self.waiting_map = {'order': {}, 'cycles': []}
            else:
                self.waiting_map = found
                for cycle in found['cycles']:
                    self.notes.append(
                        f"circle {scripts.deps.circle_text(cycle, found['issues'])}")
        return self.waiting_map

    def board_nodes(self):
        """The nodes of `OPEN_BOARD`, read once in a pass; a failed read is kept as `[]` so that
        no later item reads again, and notes nothing."""
        if self.board is not None:
            return self.board
        try:
            step = self.load_step('orchestrator_sonnets')
            stale = self.junior.load_beside('stale_lanes', self.junior.STALE_LANES_PATH)
            found = step.read_board(self, self.passing_names(), stale, step.OPEN_BOARD)
        except ReadFailed:
            found = []
        self.board = found
        return found

    def level_of(self, node):
        """The level word of the board node `node`, from the issues that it closes, is part of,
        or lets go on."""
        if self.issue_status_module is None:
            self.issue_status_module = self.junior.load_beside(
                'issue_status', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                             'issue_status'))
        status = self.issue_status_module
        scripts = self.scripts()
        graph = self.waiting_graph(scripts)
        repository = node['repository']['nameWithOwner']
        references = set()
        closing = node['closingIssuesReferences']['nodes']
        if not isinstance(closing, list):
            raise ValueError('closingIssuesReferences')
        for each in closing:
            references.add(
                f"{each['repository']['nameWithOwner']}#{each['number']}".lower())
        for match in status.PART_OF.finditer(status.strip_code(node.get('body') or '')):
            ref_repo = match.group(1) or repository
            references.add(f'{ref_repo}#{int(match.group(2))}'.lower())
        target = node['pull_request'].lower()
        for issue in (graph.get('issues') or {}).values():
            if not issue.get('accepted'):
                continue
            if scripts.triage.names(issue) & {'needs-bench', 'needs-architect'}:
                continue
            if issue.get('title') == scripts.triage.CLEANUP_TITLE:
                continue
            for kind, named in scripts.deps.refs(issue.get('body') or '',
                                                  issue['repository']):
                if kind == 'blocked-by' and named.lower() == target:
                    references.add(issue['ref'].lower())
                    break
        levels = scripts.triage.LEVELS
        best = None
        for reference in references:
            entry = (graph.get('order') or {}).get(reference)
            if entry is None:
                continue
            level = entry.get('level')
            if level is None:
                level = PULL_LEVEL_DEFAULT
            if level not in levels:
                raise ValueError('level')
            if best is None or levels.index(level) > levels.index(best):
                best = level
        return PULL_LEVEL_DEFAULT if best is None else best

    def pull_level(self, node):
        """The level of the pull request of the board node `node`: `low`, `medium`, `high` or
        `urgent`; `PULL_LEVEL_DEFAULT` on any failure. Cached by pull request in lower case."""
        try:
            key = node['pull_request'].lower()
        except Exception:
            return PULL_LEVEL_DEFAULT
        if key in self.pull_levels:
            return self.pull_levels[key]
        try:
            level = self.level_of(node)
        except Exception:
            level = PULL_LEVEL_DEFAULT
        self.pull_levels[key] = level
        return level

    def default_rank(self):
        """The rank of `PULL_LEVEL_DEFAULT` in `triage.LEVELS`, or 1 when it cannot be read."""
        try:
            return list(self.scripts().triage.LEVELS).index(PULL_LEVEL_DEFAULT)
        except Exception:
            return 1

    def pull_rank(self, node):
        """The index of `pull_level(node)` in `triage.LEVELS`."""
        try:
            return list(self.scripts().triage.LEVELS).index(self.pull_level(node))
        except Exception:
            return self.default_rank()

    def pull_rank_for(self, pull_request):
        """The rank of the pull request `pull_request`, read from its cached level or its node
        of `board_nodes()`, else the rank of `PULL_LEVEL_DEFAULT`; no read for another type."""
        try:
            if not isinstance(pull_request, str):
                return self.default_rank()
            key = pull_request.lower()
            if key in self.pull_levels:
                return list(self.scripts().triage.LEVELS).index(self.pull_levels[key])
            for node in self.board_nodes():
                if (isinstance(node, dict) and isinstance(node.get('pull_request'), str)
                        and node['pull_request'].lower() == key):
                    return self.pull_rank(node)
            return self.default_rank()
        except Exception:
            return self.default_rank()

    def ordered_by_level(self, items, rank_of):
        """`items` unchanged when it holds fewer than two, else a stable sort of `items` by
        descending `rank_of(item)`."""
        if len(items) < 2:
            return items
        try:
            return sorted(items, key=rank_of, reverse=True)
        except Exception:
            return list(items)

    def findings_for(self, repository):
        """The daily check's findings of `repository` that no owner seat has read yet."""
        return self.scripts().findings.pending(folder(self.module), repository)

    def daily_findings(self, scripts):
        """Run the daily wait check once a UTC day and record its findings."""
        if self.dry:
            return
        path = folder(self.module)
        if not scripts.findings.due(path, self.clock()):
            return
        try:
            found = self.read(scripts.findings.check, scripts.settings, self.trust(scripts),
                              self.gh_read, self.clock())
        except ReadFailed as err:
            self.notes.append(f'findings-unread ({err})')
            return
        scripts.findings.record(path, found, self.clock())
        if found:
            self.notes.append(f'findings {len(found)}')

    def cap(self):
        """script/unfinished_cap.py, loaded once in a pass."""
        if self.cap_module is None:
            self.cap_module = self.junior.load_unfinished_cap()
        return self.cap_module

    def at_cap(self, scripts):
        """Whether the unfinished pull requests are at `unfinished_limit`, read once in a pass.
        A count that cannot be read is at the limit, as the launcher takes it."""
        if self.capped is None:
            cap = self.cap()
            limit = self.policy['unfinished_limit']
            try:
                trusted = cap.trusted_by(self.trust(scripts), scripts.trust,
                                         scripts.triage.author_login)
                _issue, pulls = self.read(cap.read, None, self.gh_read)
                count = len(cap.counted(pulls, trusted))
            except ReadFailed as err:
                self.capped = types.SimpleNamespace(full=True, pulls=None, trusted=None)
                self.notes.append(f'unfinished unread/{limit} ({err})')
            else:
                self.capped = types.SimpleNamespace(full=count >= limit, pulls=pulls,
                                                    trusted=trusted)
                if self.capped.full:
                    self.notes.append(f'unfinished {count}/{limit}')
        return self.capped.full

    def lane_starts(self, scripts, reference, issue):
        """Whether the launcher would start the lane of the ready or untriaged `issue`, as
        `triage.issues` gives it, so that a seat for it is of use."""
        cap = self.cap()
        if cap.exempt(reference, self.policy['unfinished_exempt']):
            return True
        if not self.at_cap(scripts):
            return True
        found = self.capped
        if found.pulls is None:
            return False
        node = {'body': issue.get('body') or '', 'author': issue.get('author'),
                'labels': {'nodes': issue.get('labels')}}
        if 'blocking' in issue:
            node['blocking'] = issue['blocking']
        return cap.starts(reference, node, found.pulls, self.policy['unfinished_limit'],
                          found.trusted, scripts.triage.severity_word, scripts.deps.refs)[1]

    def seated(self, state, repository):
        """Test 2: a live row or a queue entry has the repository's seat owner."""
        owner = self.junior.SEAT_OWNER.format(repository=repository)
        return (any(row.get('owner') == owner and self.module.is_alive(row.get('pid'))
                    for row in state['rows'])
                or any(entry.get('owner') == owner for entry in state['queue']))

    def seats(self, free, limit, allowed):
        """Seat an owner in each repository that qualifies; the word that ended the pass, or
        None."""
        try:
            return self.fill(free, limit, allowed)
        except ReadFailed as err:
            return f'github-failed {err}'

    def fill(self, free, limit, allowed):
        word = self.seat_limited(free, limit, allowed)
        if word is not None:
            return word
        scripts = self.scripts()
        self.daily_findings(scripts)
        names = self.repositories(scripts.settings)
        if not names:
            return None
        for key in ('seats', 'checked', 'untriaged'):
            self.memory[key] = {name: entry for name, entry in self.memory[key].items()
                                if name in names}
        self.memory['remainders'] = {
            reference: entry for reference, entry in self.memory['remainders'].items()
            if reference.rpartition('#')[0] in names}
        if 'blockers' in self.memory:
            self.memory['blockers'] = {
                issue: entry for issue, entry in self.memory['blockers'].items()
                if self.clock() - parse_time(entry['at'])
                < datetime.timedelta(hours=BLOCKER_HOURS)}
            if not self.memory['blockers']:
                del self.memory['blockers']
        # before anything of a repository is read or written
        skipped = {name.lower() for name in self.policy['seat_skip']}
        for name in names:
            if name.lower() in skipped:
                self.leave_out(name, 'seat-skip')
        names = [name for name in names if name.lower() not in skipped]
        if not names:
            return None
        leased = self.leased(scripts, names)
        probed = self.probe(scripts, names)
        states = session_states(self.junior)
        probed = self.settle(probed, states)
        self.hold_repositories(names, states)
        most = self.policy['seats_max']
        owners = self.owner_seats(self.module.snapshot())
        # first the launchable work of each candidate; then, over those with none, the untriaged
        # issues and lapsed claims. Each entry says whether the cap has cut short the check of its
        # repository.
        entries = [(name, False) for name in self.candidates(scripts, names, probed, leased)]
        # a dry run checks them all, to say which starts it holds back
        if self.new_work_waits and not self.dry:
            entries = [entry for entry in entries if entry[0] in self.red]
        for second in (False, True):
            check = self.upkeep if second else self.work
            later = []
            for repository, capped in entries:
                word = self.seat_limited(free, limit, allowed)
                if word is not None:
                    return word
                if most is not None and owners >= most:
                    self.leave_out(repository, 'seats-max')
                    continue
                if self.on_hold(repository):
                    continue
                counts, activity, _red, startable = probed[repository]
                try:
                    if repository in self.red:
                        reference, cut = self.red[repository], False
                    elif repository in self.wanted:
                        reference, cut = self.wanted[repository][0][0], False
                    else:
                        reference, cut = check(scripts, repository, counts)
                except ReadFailed as err:
                    # it rests, so that the next pass goes on to the others
                    self.memory['seats'][repository] = {'at': stamp(self.clock())}
                    self.save()
                    return f'github-failed {repository} {err}'
                capped = capped or cut
                if reference is None:
                    if not second:
                        later.append((repository, capped))
                        continue
                    entry = {'at': stamp(self.clock()), 'activity': activity}
                    self.memory['checked'][repository] = entry
                    if capped:
                        entry['cap'] = True
                        self.leave_out(repository, 'cap')
                    elif repository not in self.left_out.get('untriaged-rests', ()):
                        self.drop(repository, 'no-work')
                    continue
                # the reads can take minutes, and a start that finds no slot would stay queued
                state = self.module.snapshot()
                owners = max(owners, self.owner_seats(state))
                free = min(free, self.slots - self.live(state) - self.held(state))
                word = self.seat_limited(free, limit, allowed)
                if word is not None:
                    return word
                if self.seated(state, repository):
                    self.drop(repository, 'seated')
                    continue
                if most is not None and owners >= most:
                    self.leave_out(repository, 'seats-max')
                    continue
                if self.new_work_waits and repository not in self.red:
                    print(f'would hold back {repository} ({reference})')
                    continue
                if repository in self.wanted:
                    for issue, pull_request in self.wanted[repository]:
                        self.notes.append(f'unblocks {issue} for {pull_request}')
                if repository in self.red:
                    self.notes.append(f'main-red {reference}')
                if not self.seat(repository, reference):
                    return None
                if startable:
                    since, number, _level = startable[0]
                    minutes = int((self.clock() - since).total_seconds() // 60)
                    self.notes.append(f'waited {repository}#{number} {minutes}m')
                if second:
                    seated = self.memory['seats'][repository]
                    place = self.places[repository]
                    seated['triage'] = seated['at'] if place is None else stamp(place)
                    self.memory['checked'].pop(repository, None)
                    # a new digest, or an entry that is old enough, starts again at 1
                    entry = self.memory['untriaged'].get(repository)
                    same = (entry is not None and entry['issues'] == self.digests[repository]
                            and self.clock() - parse_time(entry['at'])
                            < datetime.timedelta(hours=UNTRIAGED_HOURS))
                    written = {
                        'issues': self.digests[repository],
                        'seats': entry['seats'] + 1 if same else 1,
                        'at': stamp(self.clock())}
                    written.update(self.lines[repository])
                    self.memory['untriaged'][repository] = written
                    self.save()
                owners += 1
                free -= SEAT_SLOTS
                if allowed is not None:
                    allowed -= 1
            entries = later
        return None

    def repositories(self, settings):
        """The repositories with a ledger, from `pass.json` while it is fresh. An empty answer is
        not kept, so it costs one pass and not an hour."""
        kept = self.memory['repositories']
        if (kept and self.clock() - parse_time(kept['at'])
                < datetime.timedelta(minutes=REPOSITORIES_MINUTES)):
            return kept['names']
        names = self.read(self.junior.ledger_repositories, settings['labels']['ledger'],
                          self.gh_read)
        for name in names:
            if not REPOSITORY_NAME.fullmatch(name):
                raise ReadFailed(f'not a repository name: {name!r}'[:LINE_LIMIT])
        if not names:
            return names
        self.memory['repositories'] = {'at': stamp(self.clock()), 'names': names}
        return names

    def leased(self, scripts, names):
        """Test 1: the names with a live row in the lease issue, which one read gives."""
        lease = scripts.settings['lease']
        _number, body = self.read(scripts.lease.find_issue, lease)
        rows = scripts.lease.parse_table(body)
        at = self.clock().strftime('%Y-%m-%dT%H:%MZ')
        return {name for name in names
                if name in rows and scripts.lease.live(rows[name], at, lease['ttl_minutes'])}

    def probe(self, scripts, names):
        ready = scripts.settings['labels']['ready']
        held = (scripts.ruling.LABEL, scripts.ruling.OWNER_HOLD, scripts.ruling.HOLD)
        found = {}
        left_out = ()
        try:
            for first in range(0, len(names), PROBE_SIZE):
                part = names[first:first + PROBE_SIZE]
                out = self.read(self.gh_read, 'api', 'graphql', '-f',
                                'query=' + probe_query(part, ready, held))
                answered, more = parse_probe(out, part, scripts.settings['labels'], left_out,
                                             scripts.triage, self.clock())
                for name, cursor in more.items():
                    startable = answered[name][3] + self.rest_of_ready(scripts, name, cursor,
                                                                       left_out)
                    answered[name] = (*answered[name][:3],
                                      sorted(startable, key=lambda issue: issue[:2]))
                found.update(answered)
        except ReadFailed:
            # so that a renamed repository is not asked for again until the list says so
            self.memory['repositories'] = {}
            raise
        return found

    def rest_of_ready(self, scripts, name, cursor, left_out):
        """The startable issues among the ready ones of `name` after `cursor`, as `read_ready` gives
        them at the pass clock; ReadFailed when a page fails or is malformed, a cursor given twice
        included."""
        labels = scripts.settings['labels']
        found, seen = [], set()
        while cursor is not None:
            seen.add(cursor)
            out = self.read(self.gh_read, 'api', 'graphql', '-f',
                            'query=' + ready_query(name, labels['ready'], cursor))
            try:
                startable, cursor = read_ready(json.loads(out)['data']['repository']['ready'],
                                               labels, left_out, scripts.triage, self.clock())
                if cursor in seen:
                    raise ValueError('endCursor')
            except (KeyError, TypeError, ValueError):
                raise ReadFailed('the probe answer is malformed')
            found += startable
        return found

    def hold_repositories(self, names, states):
        """Put each repository of `names` whose last two seats failed on hold, and write the issue
        of each hold that has none."""
        holds = self.memory['holds']
        with_lane = seats_with_a_lane(states)
        for repository in names:
            entry = holds['repositories'].get(repository)
            if entry is not None and entry['issue'] is not None:
                self.holding.add(repository)
                continue
            since = max(parse_time(holds['since']), parse_time((entry or holds)['since']))
            failed = failed_seats(self.junior, repository, states, with_lane, since)
            if not failed:
                continue
            self.holding.add(repository)
            if entry is None:
                entry = holds['repositories'][repository] = {
                    'since': stamp(since), 'issue': None, 'tried': None}
            tried = parse_time(entry['tried'])
            if tried is not None and self.clock() - tried < datetime.timedelta(
                    minutes=REST_MINUTES):
                continue
            self.write_hold(repository, entry, failed)

    def write_hold(self, repository, entry, failed):
        """Comment on the open hold issue of `repository`, or open one, and keep its number. A
        dry run reads and says so."""
        opened = False
        try:
            number = self.read(lambda: hold_issue(self.gh_read(
                'api', 'graphql', '-f', 'query=' + hold_query(repository))))
            if self.dry:
                sessions = ' '.join(state['session'] for state in failed)
                print(f'would hold {repository} ({sessions})')
                return
            if number is None:
                opened = True
                number = self.read(lambda: int(self.gh_read(
                    'api', '-X', 'POST', f'repos/{repository}/issues', '-f',
                    f'title={HOLD_TITLE}', '-f', 'body=' + hold_text(failed, False), '--jq',
                    '.number')))
            else:
                self.read(self.gh_read, 'api', '-X', 'POST',
                          f'repos/{repository}/issues/{number}/comments', '-f',
                          'body=' + hold_text(failed, True))
        except ReadFailed as err:
            # one repository's settings must not keep the others from their seats
            entry['tried'] = stamp(self.clock())
            self.count('hold-failed', f'{repository} {err}')
            return
        entry['issue'] = number
        self.save()
        if opened:
            try:
                self.read(lambda: self.scripts().triage.set_filed_priority(
                    repository, number, 'high', 'seat failures hold', run=self.gh_read))
            except ReadFailed:
                self.count('hold-unprioritized', f'{repository}#{number}')
        print(f'hold {repository}#{number}')
        self.count('hold', f'{repository}#{number}')

    def on_hold(self, repository):
        """Whether `repository` is left out for its hold, which this counts. A closed issue ends
        the hold."""
        if repository not in self.holding:
            return False
        entries = self.memory['holds']['repositories']
        number = entries[repository]['issue']
        if number is not None:
            def closed_at():
                """None while the issue is open, else when it was closed."""
                answer = json.loads(self.gh_read('api', f'repos/{repository}/issues/{number}'))
                if answer['state'] == 'open':
                    return None
                if answer['state'] != 'closed' or not parse_time(answer['closed_at']):
                    raise ValueError('no state of the issue')
                return answer['closed_at']

            try:
                closed = self.read(closed_at)
            except ReadFailed:
                self.drop(repository, 'hold-unread')
                return True
            if closed is not None:
                entries[repository] = {'since': closed, 'issue': None, 'tried': None}
                # the second round asks again, and the hold has ended
                self.holding.discard(repository)
                self.count('hold-cleared', repository)
                return False
        if self.dry:
            print(f'skip {repository} held')
        self.count('held', repository if number is None else f'{repository}#{number}')
        return True

    def settle(self, probed, states):
        """`probed` without the issues with an entry of `remainders` that are not due, and each
        other issue with an entry from the time of its newest merge at the earliest. It keeps the
        probe's time of each issue in `probed_since`, clears `seated` where the newest ended seat
        of the repository failed, and drops the entries of issues that the probe no longer gives.
        `states` is every session state."""
        entries = self.memory['remainders']
        newest = {}
        for found in states:
            repository, ended = found.get('repository'), parse_time(found.get('ended'))
            if (found.get('agent') != self.junior.SEAT_ROLE or found.get('status') != 'ended'
                    or ended is None or not isinstance(repository, str)):
                continue
            if repository not in newest or ended > newest[repository][0]:
                newest[repository] = (ended, found)
        for reference, entry in entries.items():
            seat = newest.get(reference.rpartition('#')[0])
            seated = parse_time(entry['seated'])
            if seat is None or seated is None:
                continue
            code, started = seat[1].get('exit'), parse_time(seat[1].get('started'))
            if (type(code) is not int or code != 0) and started is not None and started >= seated:
                entry['seated'] = None
        settled = {}
        for repository, (counts, activity, red, startable) in probed.items():
            kept = []
            for since, number, level in startable:
                reference = f'{repository}#{number}'
                self.probed_since[reference] = since
                entry = entries.get(reference)
                if entry is not None:
                    since = max(since, parse_time(entry['merged']))
                    if not remainder_due(since, entry['seated'], self.clock()):
                        continue
                kept.append((since, number, level))
            settled[repository] = (counts, activity, red,
                                   sorted(kept, key=lambda issue: issue[:2]))
        for reference in list(entries):
            if reference.rpartition('#')[0] in probed and reference not in self.probed_since:
                del entries[reference]
        return settled

    def candidates(self, scripts, names, probed, leased):
        """The names that may have work: those with a due `main-red` issue, which it puts in
        `red`, then those with a blocker of open work, which it puts in `wanted`, before the
        others; among each, those of `seat_first` in its order, then those of
        `first_issues` in the order of their first issue, then the rest. Among each, those with a
        startable issue by `best_startable`, then the others, one never tried first, then by the
        newest of the attempt and the seat."""
        first = [name.lower() for name in self.policy['seat_first']]
        ordered = [name for name, _number in self.first_issues]
        state = self.module.snapshot()
        wanted = self.waited_for(scripts, state)
        # read again, after the snapshot: a seat can end while a hold is written
        states = session_states(self.junior)
        with_lane = seats_with_a_lane(states)
        newest = {}
        # per repository, its seats that exited 0, started no lane and are in `capped_seats`
        capped = {}
        # per repository, its ended seats as `(ended, started or None)`
        seats = {}
        for found in states:
            repository, ended = found.get('repository'), parse_time(found.get('ended'))
            if (found.get('agent') != self.junior.SEAT_ROLE or found.get('status') != 'ended'
                    or ended is None or not isinstance(repository, str)):
                continue
            code, session = found.get('exit'), found.get('session')
            if (type(code) is int and code == 0 and session not in with_lane
                    and session in self.memory['capped_seats']):
                capped[repository] = capped.get(repository, 0) + 1
            seats.setdefault(repository, []).append((ended, parse_time(found.get('started'))))
            if repository not in newest or ended > newest[repository][0]:
                newest[repository] = (ended, found)
        order = []
        waiting = None
        if any(probed[name][3] for name in names):
            waiting = self.waiting_graph(scripts)
        for repository in names:
            counts, activity, red, startable = probed[repository]
            entry = self.memory['seats'].get(repository, {})
            tried = parse_time(entry.get('at'))
            seat = newest.get(repository)
            if self.seated(state, repository):
                self.drop(repository, 'seated')
                continue
            if repository in leased:
                self.drop(repository, 'leased')
                continue
            reference = self.main_red(scripts, repository, red, state, tried,
                                      seats.get(repository, ()))
            if reference is not None:
                self.red[repository] = reference
            else:
                due = (self.unblocking(scripts, repository, wanted[repository.lower()],
                                       tried, seats.get(repository, ()))
                       if wanted.get(repository.lower()) else [])
                if due:
                    self.wanted[repository] = due
                elif (not self.triaged_since(entry, seat, startable)
                      and self.resting(scripts, tried, seat, with_lane,
                                       capped.get(repository, 0) > 1)):
                    self.drop(repository, 'resting')
                    continue
                elif reason := self.nothing_new(scripts, repository, activity):
                    (self.leave_out if reason == 'cap' else self.drop)(repository, reason)
                    continue
                elif not any(counts) and not self.findings_for(repository):
                    self.drop(repository, 'no-work')
                    continue
            times = [at for at in (tried, seat and seat[0]) if at is not None]
            lower = repository.lower()
            position = first.index(lower) if lower in first else len(first)
            directed = ordered.index(lower) if lower in ordered else len(ordered)
            last = max(times, default=None)
            place = parse_time(entry.get('triage'))
            self.places[repository] = place or last
            ended = None
            if place is not None:
                at = parse_time(entry.get('at'))
                if at is not None:
                    after = [end for end, _started in seats.get(repository, ()) if end > at]
                    ended = min(after) if after else None
            best = self.best_startable(startable, self.clock(), place, ended,
                                       waiting, repository)
            order.append((repository not in self.red, repository not in self.wanted, position,
                          directed, best is None, best or (last is not None, last), repository))
        return [entry[-1] for entry in sorted(order)]

    def main_red(self, scripts, repository, red, state, tried, seats):
        """The reference of the newest due `main-red` issue of `repository`, or None. `red` is what
        the probe gives, `state` the snapshot, `tried` the last attempt or None and `seats` the
        ended owner seats as `(ended, started or None)`. The docstring above says when an issue is
        due, including that a `Not before:` line holds it out; the tests that cost a request come
        last."""
        now = self.clock()
        rest = datetime.timedelta(minutes=REST_MINUTES)
        holds = set(scripts.settings['labels']['holds'])
        running = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        lanes = {str(each.get('lane')).lower() for each in [*running, *state['queue']]}
        for issue in red:
            reference = f"{repository}#{issue['number']}"
            if issue['assigned'] or holds & {label['name'] for label in issue['labels']}:
                continue
            if reference.lower() in lanes:
                continue
            opened = issue['created']
            if tried is not None and tried >= opened and now - tried < rest:
                continue
            since = [ended for ended, started in seats if started is None or started >= opened]
            if any(now - ended < rest for ended in since):
                continue
            if len(since) >= MAIN_RED_SEATS:
                continue
            try:
                lists = self.trust(scripts)
                login = scripts.triage.author_login(issue['author'])
                if not scripts.trust.author_trusted(login, lists):
                    continue
                held, _day, _bad = scripts.triage.not_before(issue.get('body') or '', now)
                if held:
                    continue
                if not self.lane_starts(scripts, reference, issue):
                    continue
                if not self.read(self.junior.github_clear, repository, issue['number'],
                                 self.gh_read):
                    continue
            except ReadFailed as err:
                self.count('main-red-unread', f'{reference} {err}')
                return None
            return reference
        return None

    def waited_for(self, scripts, state):
        """Per repository in lower case, the ends of the blocker chains of the issues that the
        open pull requests board waits for: `(issue, pull request, between)`, where `issue` is the
        graph's issue dict, `pull request` is `<owner>/<repo>#<N>` and `between` is what
        `chain_ends` gives. The docstring above says the rule."""
        if self.board is None:
            return {}
        cap = self.cap()

        def asks_any():
            for pull in cap.counted(self.board, lambda _author: True):
                if (cap.waited_items({**pull, 'comments': {'nodes': []}},
                                     lambda _author: True, scripts.deps.refs) - board_refs):
                    return True
                for comment in pull['comments']['nodes']:
                    if (cap.waited_items({**pull, 'comments': {'nodes': [comment]}},
                                         lambda _author: True, scripts.deps.refs) - board_refs):
                        return True
            return False

        try:
            board_refs = self.read(lambda: {
                f"{node['repository']['nameWithOwner']}#{node['number']}".lower()
                for node in self.board})
            if not self.read(asks_any):
                return {}
            trusted = cap.trusted_by(self.trust(scripts), scripts.trust,
                                     scripts.triage.author_login)
        except ReadFailed as err:
            self.count('unblock-unread', str(err))
            return {}

        def computation():
            kept = []
            for pull in cap.counted(self.board, trusted):
                waited = cap.waited_items(pull, trusted, scripts.deps.refs) - board_refs
                if waited:
                    kept.append((pull, waited))
            return kept

        try:
            kept = self.read(computation)
        except ReadFailed as err:
            self.count('unblock-unread', str(err))
            return {}
        if not kept:
            return {}
        if self.waiting_map is None:
            try:
                found = self.read(scripts.deps.waiting_graph, scripts.settings,
                                  self.trust(scripts), self.gh_read)
            except ReadFailed as err:
                self.count('unblock-unread', str(err))
                self.waiting_map = {'order': {}, 'cycles': [], 'issues': {}, 'edges': []}
                return {}
            self.waiting_map = found
            for cycle in found['cycles']:
                self.notes.append(
                    f"circle {scripts.deps.circle_text(cycle, found['issues'])}")
        graph = self.waiting_map
        blockers = self.load_step('orchestrator_blockers')
        running = [row for row in state['rows'] if self.module.is_alive(row.get('pid'))]
        lanes = {str(each.get('lane')).lower() for each in [*running, *state['queue']]}

        def taken(key, issue):
            if issue.get('assignees'):
                return True
            if key in lanes:
                return True
            repository = str(issue.get('repository', '')).lower()
            prefix = f"lane/{issue['number']}-"
            return any(node['isCrossRepository'] is False
                       and str(node['repository']['nameWithOwner']).lower() == repository
                       and str(node['headRefName']).startswith(prefix)
                       for node in self.board)

        def ends_of():
            found_ends = {}
            for pull, waited in kept:
                ends = blockers.chain_ends(sorted(waited), graph, taken)
                label = f"{pull['repository']['nameWithOwner']}#{pull['number']}"
                order_key = (pull.get('createdAt'), label.lower())
                for end, between in ends.items():
                    previous = found_ends.get(end)
                    if previous is None or order_key < previous[0]:
                        found_ends[end] = (order_key, label, between)
            return found_ends

        try:
            found_ends = self.read(ends_of)
        except ReadFailed as err:
            self.count('unblock-unread', str(err))
            return {}
        levels = scripts.triage.LEVELS
        issues = graph.get('issues') or {}
        order_map = graph.get('order') or {}
        grouped = {}
        for end, (_key, label, between) in found_ends.items():
            issue = issues[end]
            entry = order_map.get(end)
            level = entry.get('level') if isinstance(entry, dict) else None
            rank = levels.index(level) if level in levels else -1
            grouped.setdefault(issue['repository'].lower(), []).append(
                (-rank, issue['number'], issue, label, between))
        wanted = {}
        for repository, entries in grouped.items():
            entries.sort(key=lambda one: (one[0], one[1]))
            wanted[repository] = [(issue, label, between)
                                  for _rank, _number, issue, label, between in entries]
        return wanted

    def unblocking(self, scripts, repository, found, tried, seats):
        """The due blockers of open work of `found` for `repository`: `(issue, pull request)`,
        at most `BLOCKER_ISSUES`. The docstring above says the rule."""
        now = self.clock()
        rest = datetime.timedelta(minutes=REST_MINUTES)
        if tried is not None and now - tried < rest:
            return []
        if any(now - ended < rest for ended, started in seats):
            return []
        due, attempts = [], 0
        for issue, pull_request, between in found:
            if attempts >= BLOCKER_ISSUES or len(due) >= BLOCKER_ISSUES:
                break
            entry = self.memory.get('blockers', {}).get(issue['ref'].lower())
            if entry is not None and entry['seats'] >= BLOCKER_SEATS:
                continue
            if not scripts.triage.ready([issue], scripts.settings['labels'], current=now):
                continue
            issue_with_blocking = dict(issue)
            edges = self.waiting_graph(scripts).get('edges') or []
            native = {(str(blocker).lower(), str(blocked).lower())
                      for blocker, blocked, is_native in edges if is_native}
            keys = [*between, issue['ref'].lower()]
            links = [(keys[index + 1], keys[index]) for index in range(len(keys) - 1)]
            if len(between) <= 3 and all(link in native for link in links):
                outermost = None
                for key in between:
                    repository_part, _, number = key.rpartition('#')
                    node = {'number': int(number), 'state': 'OPEN',
                            'repository': {'nameWithOwner': repository_part}}
                    if outermost is not None:
                        node['blocking'] = {'nodes': [outermost]}
                    outermost = node
                issue_with_blocking['blocking'] = {'nodes': [outermost] if outermost else []}
            if not self.lane_starts(scripts, issue['ref'], issue_with_blocking):
                continue
            attempts += 1
            try:
                clear = self.read(self.junior.github_clear, issue['repository'],
                                  issue['number'], self.gh_read)
            except ReadFailed as err:
                self.count('unblock-unread', f'{issue["ref"]} {err}')
                continue
            if clear:
                due.append((issue['ref'], pull_request))
        return due

    def best_startable(self, startable, now, place, ended, waiting=None, repository=None):
        """The sort key of a repository by its best issue of `startable`, as the probe gives it, or
        None when that is empty: `(-rank, -behind, since)`, so that the smallest comes first. The
        docstring above says what the rank is. The level is the effective Priority of `waiting`'s
        `order` when both `waiting` and `repository` are given, else the issue's own; `behind` is
        the count in that entry, else 0. The `since` of an issue is `place`, that of a triage-only
        seat or None, when that is earlier and the issue was startable by `ended`, the end of the
        first seat that ended after the entry's `at`, or None."""
        if not startable:
            return None
        levels = self.scripts().triage.LEVELS
        high = levels.index('high')
        keys = []
        for since, number, level in startable:
            behind = 0
            if waiting is not None and repository is not None:
                entry = (waiting.get('order') or {}).get(
                    f'{repository}#{number}'.lower())
                if entry is not None:
                    if entry.get('level') is not None:
                        level = entry['level']
                    behind = entry.get('behind', 0)
            rank = -1 if level is None else levels.index(level)
            if rank < high:
                rank = min(high, rank + max((now - since).days, 0))
            if place is not None and ended is not None and since <= ended:
                since = min(since, place)
            keys.append((-rank, -behind, since))
        return min(keys)

    def triaged_since(self, entry, seat, startable):
        """Whether a triage-only seat made work startable, which lifts its rest. `entry` is that
        of `seats`, `seat` `(ended, state)` of the newest ended seat or None and `startable` that
        of the probe."""
        if not entry.get('triage') or seat is None:
            return False
        at = parse_time(entry['at'])
        ended, state = seat
        return (type(state.get('exit')) is int and state['exit'] == 0 and ended > at
                and any(since > at for since, _number, _level in startable))

    def resting(self, scripts, tried, seat, with_lane, again):
        """Whether a repository rests. `tried` is the last attempt and `seat` `(ended, state)` of
        its newest ended seat, each or None; `again` says that more than one of its seats that the
        cap stopped is recorded."""
        now = self.clock()
        rests = tried is not None and now - tried < datetime.timedelta(minutes=REST_MINUTES)
        if seat is None:
            return rests
        ended, state = seat
        code = state.get('exit')
        idle = type(code) is not int or code != 0 or state.get('session') not in with_lane
        rests = rests or now - ended < datetime.timedelta(
            minutes=IDLE_REST_MINUTES if idle else REST_MINUTES)
        stopped = (not again and type(code) is int and code == 0
                   and state.get('session') not in with_lane
                   and state.get('session') in self.memory['capped_seats'])
        if not stopped:
            return rests
        if tried is not None and now - tried < datetime.timedelta(minutes=CAP_REST_MINUTES):
            return True
        # the count is read only where it decides something
        return rests and self.at_cap(scripts)

    def nothing_new(self, scripts, repository, activity):
        """Why the last full check still stands, `nothing-new` or `cap`, or None."""
        entry = self.memory['checked'].get(repository)
        if entry is None:
            return None
        age = self.clock() - parse_time(entry['at'])
        if not (age < datetime.timedelta(minutes=CHANGED_MINUTES)
                or (entry['activity'] == activity
                    and age < datetime.timedelta(minutes=RECHECK_MINUTES))):
            return None
        if not entry.get('cap'):
            return 'nothing-new'
        # what the cap left out stands only while the fleet is at the cap
        return 'cap' if self.at_cap(scripts) else None

    def work(self, scripts, repository, counts):
        """`(reference, capped)`: the reference that gives the repository work, or None, and
        whether the cap dropped a ready issue. `triage.ready` reads the date hold at the pass
        clock."""
        ready, held, pulls, _others = counts
        settings = scripts.settings
        capped = False
        if ready > 0:
            # the step of the security issues may have read them in this pass
            issues = self.issues.get(repository)
            if issues is None:
                issues = self.issues[repository] = self.read(scripts.triage.issues, repository)
            found = scripts.triage.ready(issues, settings['labels'], current=self.clock())
            # before the blockers are read, which at the cap would be for nothing
            kept = [issue for issue in found if self.lane_starts(
                scripts, f"{repository}#{issue['number']}", issue)]
            capped = len(kept) < len(found)
            listed = self.listed(repository)
            numbers = sorted(
                (issue['number'] for issue in kept),
                key=lambda n: (listed.index(n) if n in listed else len(listed), n))
            blocked = set()
            if numbers:
                blocked = {b for _a, b in self.read(scripts.deps.graph, repository)}
            titles = {issue['number']: issue['title'] for issue in kept}
            entries = self.memory['remainders']
            remainders = []
            for number in numbers:
                reference = f'{repository}#{number}'
                if reference in blocked:
                    # the probe's time does not move when a `Blocked-by:` line in text goes
                    entries.pop(reference, None)
                    continue
                found = self.read(scripts.deps.read_refusals, repository, number, self.gh_read)
                parts = []
                if found:
                    parts = scripts.deps.merged_parts(found, self.junior.LEDGER_OWNERS)
                    since = self.probed_since.get(reference)
                    if (not parts or since is None
                            or titles[number] == scripts.triage.CLEANUP_TITLE):
                        entries.pop(reference, None)
                        continue
                    merged = [parse_time(at) for _line, at in found]
                    if None in merged:
                        raise ReadFailed(f'{reference}: the read of test 4 is malformed')
                    seated = entries.get(reference, {}).get('seated')
                    entries[reference] = {'merged': stamp(max(merged)), 'seated': seated}
                    if not remainder_due(max(since, *merged), seated, self.clock()):
                        continue
                else:
                    entries.pop(reference, None)
                lists = self.trust(scripts)
                item = self.read(scripts.trust.item, repository, number)
                reason = self.read(scripts.trust.acceptance, repository, item, lists).reason
                if reason in (scripts.trust.TRUSTED, scripts.trust.ACCEPTED):
                    if not parts:
                        return reference, capped
                    remainders.append((reference, parts))
            if remainders:
                self.remainders[repository] = remainders
                return remainders[0][0], capped
        if held > 0 or pulls > 0:
            def asked():
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    scripts.ruling.asks(repository, settings)
                return out.getvalue()

            for line in self.read(asked).splitlines():
                words = line.split()
                if len(words) > 1 and words[1] in ('owner', 'review'):
                    return words[0], capped
        pending = self.findings_for(repository)
        if pending:
            return f'findings {len(pending)}', capped
        return None, capped

    def upkeep(self, scripts, repository, counts):
        """`(reference, capped)` as `work` gives it, for the second round."""
        found, kept = self.untriaged(scripts, repository, counts)
        claims, claims_unread = self.lapsed_claims(scripts, repository)
        if not kept and not claims:
            if claims_unread:
                if self.tried_enough(repository, found, claims, claims_unread):
                    self.leave_out(repository, 'untriaged-rests')
                    return None, False
            return None, len(kept) < len(found)
        # over `found`: an owner triages every one of them, whatever the cap is
        if self.tried_enough(repository, found, claims, claims_unread):
            self.leave_out(repository, 'untriaged-rests')
            return None, False
        if kept:
            return f'untriaged {len(kept)}', False
        return claims[0].split()[0], False

    def lapsed_claims(self, scripts, repository):
        """The `(lines, unread)` of the repository's lapsed claims as
        `o/r#N claim lapsed: <detail>`, in issue number order, from the issues that this pass
        already read; one read when one of them has an assignee, and none otherwise.
        `unread` is true when the read fails or any issue cannot be read."""
        issues = self.issues.get(repository) or []
        if not any(issue.get('assignees') for issue in issues):
            return [], False
        try:
            found, unread = self.read(scripts.triage.lapsed_claims, repository, issues,
                                      scripts.settings['labels'], self.trust(scripts),
                                      self.clock(), self.gh_read)
        except ReadFailed as err:
            self.count('lapsed-unread', f'{repository} {err}')
            return [], True
        for number in unread:
            self.count('lapsed-unread', f'{repository}#{number}')
        return ([f'{repository}#{number} claim lapsed: {detail}'
                 for number, detail in sorted(found)], bool(unread))

    def untriaged(self, scripts, repository, counts):
        """`(found, kept)`: the untriaged issues that an owner can act on, and those of them whose
        lane the launcher would start."""
        if counts[3] == 0:
            return [], []
        issues = self.issues.get(repository)
        if issues is None:
            issues = self.issues[repository] = self.read(scripts.triage.issues, repository)
        labels = scripts.settings['labels']
        if not scripts.triage.untriaged(issues, labels):
            return [], []
        found = self.read(scripts.triage.for_owner, repository, issues, labels,
                          self.trust(scripts), scripts.settings)
        # at the cap an owner could start no lane for the others, so they wait
        kept = [issue for issue in found if self.lane_starts(
            scripts, f"{repository}#{issue['number']}", issue)]
        return found, kept

    def tried_enough(self, repository, found, claims, claims_unread):
        """Whether the issues `found` and the lapsed claims `claims` have
        had their seats. It keeps their digest in `digests` and the lines to write in `lines`,
        merging the lines a partial read saw into those stored with the entry."""
        entry = self.memory['untriaged'].get(repository)
        within = (entry is not None
                  and self.clock() - parse_time(entry['at'])
                  < datetime.timedelta(hours=UNTRIAGED_HOURS))

        def merge(stored, fresh):
            by_number = {}
            for line in stored + fresh:
                by_number[int(line.split()[0].split('#')[1])] = line
            return [by_number[number] for number in sorted(by_number)]

        lines, old = {}, False
        if not claims_unread:
            lines['claims'] = claims
            claim_lines = claims
        elif entry is not None and 'claims' in entry:
            lines['claims'] = merge(entry['claims'], claims)
            claim_lines = lines['claims']
        elif within:
            old = True
            claim_lines = claims
        else:
            lines['claims'] = claims
            claim_lines = claims
        listed = sorted([issue['number'], issue.get('body') or '',
                         sorted(label['name'] for label in issue.get('labels', []))]
                        for issue in found)
        listed += claim_lines
        digest = hashlib.sha256(json.dumps(listed).encode('utf-8')).hexdigest()
        if old:
            digest = entry['issues']
        self.digests[repository] = digest
        self.lines[repository] = lines
        if not claims_unread and entry is not None and digest == entry['issues']:
            entry['claims'] = claims
        return (entry is not None and entry['issues'] == digest
                and entry['seats'] >= UNTRIAGED_SEATS and within)

    def write_brief(self, name, text):
        directory = os.path.join(folder(self.module), 'pass-briefs')
        os.makedirs(directory, mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)
        path = os.path.join(directory, name)
        fd, temporary = tempfile.mkstemp(dir=directory, prefix='.brief-', suffix='.tmp')
        try:
            os.chmod(fd, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        return path

    def seat(self, repository, reference):
        """Start one repository owner; True when it started."""
        root = None
        if not self.dry:
            root = self.run_root()
            if root is None:
                return False
        self.memory['seats'][repository] = {'at': stamp(self.clock())}
        at = self.count_start()
        step = self.load_step('orchestrator_directions')
        texts, problems = step.seat_texts(os.path.dirname(self.module.policy_path()), repository)
        for name, why in problems:
            part = f'seat-text-ignored {name} '
            if not any(note.startswith(part) for note in self.notes):
                self.notes.append(f'{part}({why})')
        used = ' '.join(['seat-text', repository, *(name for name, _text in texts)])
        remainders = [] if repository in self.red else self.remainders.get(repository, [])
        pending = self.findings_for(repository)
        if self.dry:
            if repository in self.wanted:
                for issue, pull_request in self.wanted[repository]:
                    print(f'unblocks {issue} for {pull_request}')
            for found, parts in remainders:
                print(f"remainder {found} {' '.join(parts)}")
            said = f'would seat {repository} ({reference})'
            print(said)
            self.started.append(said)
            if texts:
                self.notes.append(used)
            return True
        text = SEAT_BRIEF.format(repository=repository)
        if repository in self.red:
            text += MAIN_RED_BRIEF.format(reference=self.red[repository])
        if repository in self.wanted:
            text += BLOCKER_BRIEF.format(issues='\n'.join(
                f'{issue} (for {pull_request})' for issue, pull_request in self.wanted[repository]))
        listed = self.listed(repository)
        if listed:
            text += FIRST_ISSUES_BRIEF.format(
                references=' '.join(f'{repository}#{number}' for number in listed))
        if remainders:
            text += REMAINDER_BRIEF.format(issues='\n'.join(
                f"{found} ({' '.join(parts)})" for found, parts in remainders))
        if pending:
            text += FINDINGS_BRIEF.format(
                findings='\n'.join(f'- {finding}' for _key, finding in pending))
        if texts:
            # joined and never formatted, since it may hold braces
            text += SEAT_TEXT_BRIEF + '\n\n'.join(body for _name, body in texts) + '\n'
        brief = self.write_brief(repository.replace('/', '--') + '.md', text)
        outcome = self.begin(['start', root, brief, '--agent', self.junior.SEAT_ROLE,
                              '--repository', repository, '--parent', 'none', '--detach'], at,
                             'seat', repository, root)
        if pending and outcome in ('started', 'queued'):
            self.scripts().findings.mark_handed(
                folder(self.module), repository, [key for key, _text in pending], self.clock())
        if outcome in ('started', 'queued') and repository in self.wanted:
            for issue, _pull_request in self.wanted[repository]:
                entry = self.memory.setdefault('blockers', {}).get(issue.lower())
                seats = entry['seats'] if entry is not None else 0
                self.memory['blockers'][issue.lower()] = {'at': at, 'seats': seats + 1}
            self.save()
        if texts and outcome in ('started', 'queued'):
            self.notes.append(used)
        if remainders and outcome in ('started', 'queued'):
            for found, _parts in remainders:
                self.memory['remainders'][found]['seated'] = at
            self.save()
        return outcome == 'started'

    def begin(self, arguments, at, what, target, checkout=None):
        """Run one detached `start` that was counted at `at`: 'started' when it answered with a
        session, else 'queued', 'timeout' or 'failed'. `what` names it in the lines of the pass,
        and `target`, which may be empty, what it was for. The launcher is that of `checkout`, or
        of the pass's own checkout when it is None."""
        self.allow_interrupt()
        script = os.path.join(checkout or self.checkout, 'script', 'opencode_junior')
        code, out, err, timed_out = self.command([sys.executable, script, *arguments],
                                                 START_SECONDS, STOP_SECONDS)
        if timed_out:
            self.count(f'{what}-timeout', target)
            return 'timeout'
        lines = out.split('\n')
        if code == 0:
            for line in lines:
                found = SESSION_LINE.fullmatch(line)
                if found:
                    said = f'{what} {found[1]} {target}'.rstrip()
                    print(said)
                    self.started.append(said)
                    return 'started'
            for line in lines:
                if line.startswith(QUEUED_PREFIX):
                    self.count(f'{what}-queued',
                               f'{target} {line[len(QUEUED_PREFIX):]}'.strip())
                    return 'queued'
        else:
            self.uncount(at)
        message = (launcher_message(err) or '')[:LINE_LIMIT]
        self.count(f'{what}-failed', f'{target} {message}'.strip())
        return 'failed'


def run_pass(junior, module, checkout, dry=False, clock=utc_clock, gh_read=None, command=None,
             credit_state=None, scripts=None, spawn_command=spawn_command, opener=None):
    """Carry out one pass over the checkout `checkout`; its exit code."""
    round_ = Round(junior, module, checkout, dry, clock, gh_read or junior.gh_read,
                   command or run_command, spawn_command,
                   credit_state or module.credit_state,
                   scripts or (lambda: seat_scripts(junior)), opener or status_opener())
    errors = (junior.Failure, module.Error, OSError)
    lock = None
    try:
        if not dry:
            os.makedirs(folder(module), mode=0o700, exist_ok=True)
            lock = os.open(os.path.join(folder(module), 'pass.lock'),
                           os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print('orchestrator: a pass is running')
                return 0
        try:
            return round_.run()
        except errors as err:
            print(f'orchestrator: {err}', file=sys.stderr)
            if not dry:
                first = (str(err).splitlines() or [''])[0][:LINE_LIMIT]
                round_.log(f'{stamp(clock())} pass: failed {first}')
            return 1
    except OSError as err:
        print(f'orchestrator: {err}', file=sys.stderr)
        return 1
    finally:
        if lock is not None:
            os.close(lock)


def wait_for_lock(module, seconds, sleep):
    """The descriptor that holds `pass.lock`, or None when another held it for `seconds`."""
    os.makedirs(folder(module), mode=0o700, exist_ok=True)
    lock = os.open(os.path.join(folder(module), 'pass.lock'),
                   os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    waited = 0
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock
        except BlockingIOError:
            if waited >= seconds:
                os.close(lock)
                return None
        except BaseException:
            os.close(lock)
            raise
        sleep(1)
        waited += 1


def chain(junior, module, checkout, session, clock=utc_clock, gh_read=None, command=None,
          credit_state=None, seconds=CHAIN_SECONDS, sleep=time.sleep):
    """Start the step that the ended senior `session` waits for, and write one line to `chain.log`
    ("THE CHAIN"). The exit code is 0, or 1 when a file could not be read or written."""
    state = (junior.read_state(junior.session_path(session, '.json'))
             if re.fullmatch(junior.ANY_SESSION_FORM, session) else None)
    if (state is None or state.get('agent') not in junior.LANE_ROLES
            or state.get('status') != 'ended' or junior.launcher_running(session)):
        raise junior.Failure(f'{session}: not the session of a senior that has ended')
    step = junior.step_line(state)
    if step is None:
        raise junior.Failure(f'{session}: its last message waits for no step of a launcher')
    round_ = Round(junior, module, checkout, False, clock, gh_read or junior.gh_read,
                   command or run_command, None, credit_state or module.credit_state, None)
    lock, code = None, 0
    try:
        before = checkout_commit(checkout)
        lock = wait_for_lock(module, seconds, sleep)
        if lock is None:
            word = 'a pass is running'
        else:
            # this process has the code of `before`, and the pass it waited for may have moved it
            after = checkout_commit(checkout)
            word = ('checkout-unread' if None in (before, after) else
                    'checkout-moved' if after != before else round_.chain(state, step))
    except (junior.Failure, module.Error, OSError) as err:
        word, code = 'failed ' + (str(err).splitlines() or [''])[0][:LINE_LIMIT], 1
    finally:
        if lock is not None:
            os.close(lock)
    said = [*round_.started, *round_.notes]
    said += [reason + (f' ({detail})' if detail else '') for reason, detail in round_.tally]
    if word is not None:
        said.append(f'left to a pass: {word}')
    waits = ' '.join(part for part in step if part is not None)
    line = ' \u00b7 '.join([f'{stamp(clock())} chain: {session} {waits}', *said])
    path = os.path.join(folder(module), 'chain.log')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as f:
        f.write(line.replace('\r', ' ').replace('\n', ' ') + '\n')
    print(line)
    return code


def take(junior, module, session, clock=utc_clock, caller=None, seconds=TAKE_SECONDS,
         sleep=time.sleep):
    """Claim the lane of the ended junior `session` for an agent that routes it itself, under the
    lock that a pass holds: print one line and return the exit code, 0 for `taken`, 3 for `left`
    and 4 for `untracked`. `caller` is the session that asks, which counts as no run. It reads
    local files only."""
    refused = f'{session}: not the session of a junior'
    if not re.fullmatch(junior.ANY_SESSION_FORM, session):
        raise junior.Failure(refused)

    def read():
        """The state of the junior, or None when no pass can take its end."""
        path = junior.session_path(session, '.json')
        found = junior.read_state(path)
        if found is None:
            # `read_state` says None of a file that does not parse too
            if os.path.lexists(path):
                raise junior.Failure(f'{path}: cannot parse')
            return None
        if found.get('agent') != junior.AGENT:
            raise junior.Failure(refused)
        pull_request = found.get('pull_request')
        form = (re.fullmatch(junior.PULL_REQUEST_FORM, pull_request)
                if isinstance(pull_request, str) else None)
        if form is None or form[1] not in junior.LEDGER_OWNERS:
            return None
        return {**found, 'session': session, 'ended': found.get('ended')}

    def untracked():
        print(f'untracked {session}')
        return 4

    def left(found, why):
        print(f"left {session} {found['pull_request']} ({why})")
        return 3

    lock = None
    try:
        found = read()
        if found is None:
            return untracked()
        lock = wait_for_lock(module, seconds, sleep)
        if lock is None:
            return left(found, 'a pass is running')
        found = read()
        if found is None:
            return untracked()
        round_ = Round(junior, module, None, False, clock, None, None, None, None, None)
        round_.read_memory()
        entry = return_entry(round_.memory, found)
        if entry is not None and entry['step'] in FOLLOWED:
            return left(found, 'a pass has it')
        if (entry is not None and 'taken' in entry and clock() - parse_time(entry['taken'])
                < datetime.timedelta(minutes=RETURN_MINUTES)):
            return left(found, f"taken at {entry['taken']}")
        ids, records = ledger_agents(junior)
        if lane_runs(junior, module, module.snapshot(), found, session_states(junior), ids,
                     records, caller):
            return left(found, 'a run has it')
        if silent_twice(junior, found, found['pull_request'], clock()):
            return left(found, 'no event twice')
        # a pass takes no other end, so there is nothing to record for one
        if found.get('status') == 'ended' and parse_time(found['ended']) is not None:
            round_.done(found)
            round_.memory['returns'][session]['taken'] = stamp(clock())
            round_.save()
        print(f"taken {session} {found['pull_request']}")
        return 0
    except OSError as err:
        raise junior.Failure(str(err))
    finally:
        if lock is not None:
            os.close(lock)


# ---- the self-test -----------------------------------------------------------------------------

def selftest(junior, module):
    """Every case over a scratch state, cache and policy, with stand-ins for the reads of GitHub
    and for the commands that run `review_wait next`, `junior-start`, `withdraw`, `drain` and
    `start`, and a fixed clock; no network and no opencode. The stand-ins for `next` and `drain`
    change the scratch state as those commands do. Returns `(cases, failures)`."""
    import copy
    import importlib.machinery
    import importlib.util
    import itertools
    import shlex
    import shutil
    import sqlite3
    import textwrap
    import time

    names = ('XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'AGENT_WORKFLOW_ORCHESTRATOR',
             'OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'OPENCODE_BIN',
             'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'AGENT_WORKFLOW_LEDGER', 'OPENCODE_DB')
    saved = {name: os.environ.get(name) for name in names}
    interrupt = signal.getsignal(signal.SIGINT)
    now = datetime.datetime(2026, 12, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)
    failures = []
    cases = 0

    def expect(label, got, want):
        nonlocal cases
        cases += 1
        if got != want:
            failures.append(f'{label}: got {got!r}, want {want!r}')

    def ago(**span):
        return stamp(now - datetime.timedelta(**span))

    def sid(letter):
        return 'ses_' + letter * 26

    a, b, c = sid('a'), sid('b'), sid('c')
    senior = sid('5')

    def policy_text(slots=4, limit=None, order='oldest-waiting-first', per_owner=1,
                    seat_first=None, seat_skip=None, seats_max=None, unfinished_limit=None,
                    unfinished_exempt=None, claude_seniors=None, new_work_status=None):
        def lines(**values):
            return ''.join(f'{key} = {json.dumps(value)}\n' for key, value in values.items()
                           if value is not None)

        text = (f'[host]\nslots = {slots}\nper_owner = {per_owner}\ndisk_floor_gb = 0\n'
                'reserve_usd = 1.0\n'
                + lines(unfinished_limit=unfinished_limit, unfinished_exempt=unfinished_exempt,
                        claude_seniors=claude_seniors)
                + f'\n[remediate]\nprune_command = ""\n\n[queue]\norder = "{order}"\n')
        passes = lines(starts_per_day=limit, seat_first=seat_first, seat_skip=seat_skip,
                       seats_max=seats_max, new_work_status=new_work_status)
        return text + f'\n[pass]\n{passes}' if passes else text

    def set_policy(**options):
        with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'w', encoding='utf-8') as f:
            f.write(policy_text(**options))

    def hand_off(session, minutes=10, **fields):
        record = {'session': session, 'owner': 'opencode@h/j', 'kind': 'start', 'worktree': '/w',
                  'pull_request': 'o/r#3', 'timeout': 60, 'text': '/t',
                  'requested': ago(minutes=minutes), 'by': senior, 'role': 'lane'}
        record.update(fields)
        junior.write_state(junior.session_path(session, junior.HAND_OFF),
                           {key: value for key, value in record.items() if value is not None})

    def ran(name, minutes=10, code=0, summary=None, **fields):
        """An ended opencode run's state file."""
        session = sid(name)
        if summary is None:
            summary = f'session {session}\nexit {code}\nlog /l\n\ndone\n'
        state = {'session': session, 'status': 'ended', 'exit': code, 'summary': summary,
                 'model': 'vercel/x', 'ended': ago(minutes=minutes)}
        state.update(fields)
        junior.write_state(junior.session_path(session, '.json'), state)

    @contextlib.contextmanager
    def held(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def running(name, **fields):
        """A state that says `running`, and the lock a live launcher holds on it."""
        ran(name, status='running', ended=None, summary=None, exit=None, **fields)
        return held(junior.session_path(sid(name), '.lock'))

    ids = junior.load_agent_id()
    previous = 'ses_' + 'w' * 26

    def launch_row(session, minutes=0, agent_type='shepherd', harness='opencode', start=None):
        """A launch row of the agent ledger."""
        ids.append_row(ids.default_ledger(), {
            'row': 'launch', 'agent': ids.uuid7(), 'parent': None, 'harness': harness,
            'handle': session, 'model': None, 'agent_type': agent_type, 'host': 'h',
            'start': ago(minutes=minutes) if start is None else start, 'tool_use_id': None})

    @contextlib.contextmanager
    def scratch(answered=True, swept=10):
        """A fresh state, cache and policy; with `answered`, the provider answered just now. The
        previous sweep began `swept` minutes ago, so that none is due; None: none has run."""
        with tempfile.TemporaryDirectory() as home:
            os.environ['XDG_STATE_HOME'] = os.path.join(home, 'state')
            os.environ['XDG_CACHE_HOME'] = os.path.join(home, 'cache')
            os.environ['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
            os.environ['AGENT_WORKFLOW_ORCHESTRATOR'] = os.path.join(home, 'policy.toml')
            os.environ['OPENCODE_DB'] = os.path.join(home, 'store.db')
            for name in ('OPENCODE_JUNIOR_LAUNCHED', 'OPENCODE_SESSION_ID', 'OPENCODE_BIN',
                         'OPENROUTER_API_KEY', 'REPO_OWNER_CONFIG', 'AGENT_WORKFLOW_LEDGER'):
                os.environ.pop(name, None)
            os.environ['OPENCODE_BIN'] = junior.STAND_IN
            set_policy()
            if swept is not None:
                launch_row(previous, swept)
            if answered:
                ran('9')
            yield home

    def state_with(rows=0, queue=(), **fields):
        state = {'rows': [{'session': sid(str(i)), 'owner': 'o', 'lane': 'l',
                           'pid': os.getpid()} for i in range(rows)],
                 'queue': list(queue), 'last_prune': None}
        state.update(fields)
        module.save_state(module.default_state_path(), state)

    def read(name):
        try:
            with open(os.path.join(folder(module), name), encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            return None

    def memory():
        return json.loads(read('pass.json') or '{"hand_offs": {}, "starts": []}')

    def refuse(message, code=1, usage=True):
        said = PREFIX + message + '\n' + (junior.USAGE + '\n' if usage else '')
        return lambda argv: (code, '', said, False)

    def started(argv):
        os.unlink(junior.session_path(argv[3], junior.HAND_OFF))
        return 0, f'session {argv[3]}\nstate /s\n', '', False

    seat_session = 'ses_' + 's' * 26

    def seat_started(_argv):
        return 0, f'session {seat_session}\nstate /s\n', '', False

    def next_review(_argv):
        """What `review_wait next` does and prints, with a process that is this one."""
        began, dropped, waiting, reason = module.start_reviews(
            module.load_policy(announce=False), lambda _pull_request: os.getpid())
        lines = [f'event {name} review-dropped {cause}' for name, cause in dropped]
        lines += [f'event {name} review-started' for name in began]
        lines.append(f'reviews waiting {waiting}' + (f' ({reason})' if reason else ''))
        return 0, ''.join(line + '\n' for line in lines), '', False

    numbers = itertools.count()

    def drained(_argv):
        """What `drain` does and prints."""
        result = module.drain(module.load_policy(announce=False), module.default_state_path(),
                              lambda: f'ses_{next(numbers):026}', out=io.StringIO())
        if result.get('empty'):
            return 0, 'orchestrator: queue empty\n'
        if not result['started']:
            return 0, f"orchestrator: queued {result['position']} ({result['reason']})\n"
        return 0, f"session {result['session']}\nstate /s\n"

    class Commands:
        """The stand-ins for `command` and `spawn_command`: they record each argument list."""

        def __init__(self, answers=None):
            self.answers = answers or {}
            self.calls = []
            self.spawned = []
            # the calls of `git` and `stable_worktree`, apart, so that `calls` holds those of the
            # launcher
            self.gits = []
            self.moves = []
            self.makes = []

        def __call__(self, argv, seconds, stop_seconds):
            if argv[0] == 'git':
                self.gits.append(argv)
                env = {name: value for name, value in os.environ.items()
                       if not name.startswith('GIT_')}
                done = subprocess.run(argv, env=env, capture_output=True, text=True)
                return done.returncode, done.stdout, done.stderr, False
            if os.path.basename(argv[1]) == 'stable_worktree':
                if argv[2] == 'make':
                    self.makes.append(argv)
                    return self.answers.get(
                        ('make',), lambda _a: (0, 'following stable\n', '', False))(argv)
                self.moves.append(argv)
                said = {'move': f'already at {"0" * 40}\n',
                        'status': f'commit {"0" * 40} from=checkout behind=0\n'}[argv[2]]
                return self.answers.get((argv[2],), lambda _a: (0, said, '', False))(argv)
            self.calls.append(argv)
            default = {'junior-start': started, 'start': seat_started, 'next': next_review}.get(
                argv[2], lambda _a: (0, '', '', False))
            return self.answers.get((argv[2], *argv[3:4]), default)(argv)

        def spawn(self, argv, log, seconds):
            self.calls.append(argv)
            self.spawned.append((log, seconds))
            code, said = self.answers.get(('drain',), drained)(argv)
            with open(log, 'w', encoding='utf-8') as f:
                f.write(said)
            return code, said

        def made(self):
            return [(argv[2], *argv[3:4]) for argv in self.calls]

    def ready_node(number, created='2026-11-30T00:00:00Z', labels=('triaged',), assigned=0,
                   blockers=(), events=(), body='', priority=None):
        """A node of `ready` of the probe. `blockers` holds the time each closed, or None for an
        open one; `events` holds `(kind, time, label or None)`; `priority` is the option of the
        native field."""
        field = [] if priority is None else [{'name': priority, 'field': {'name': 'Priority'}}]
        return {'number': number, 'createdAt': created, 'assignees': {'totalCount': assigned},
                'body': body, 'issueFieldValues': {'nodes': field},
                'labels': {'nodes': [{'name': label} for label in labels]},
                'blockedBy': {'nodes': [{'state': 'OPEN' if at is None else 'CLOSED',
                                         'closedAt': at} for at in blockers]},
                'timelineItems': {'nodes': [
                    {'__typename': kind, 'createdAt': at,
                     **({} if label is None else {'label': {'name': label}})}
                    for kind, at, label in events]}}

    def ready_nodes(repo):
        """What the probe reads of the ready issues of `repo`; `fields` may give `created`,
        `events`, `body` and `priority` of each."""
        nodes = []
        for number in repo['ready']:
            fields = repo['fields'].get(number, {})
            nodes.append(ready_node(
                number, labels=('triaged', *fields.get('labels', ())),
                **{key: fields[key]
                   for key in ('created', 'blockers', 'events', 'body', 'priority')
                   if key in fields}))
        return sorted(nodes, key=lambda node: node['createdAt'])

    def ready_page(nodes, first, size):
        """The `size` of `nodes` after `first`, with the `pageInfo` of GitHub; a cursor is the
        count of the nodes before the next page."""
        end = first + size
        return {'pageInfo': {'hasNextPage': len(nodes) > end, 'endCursor': str(end)},
                'nodes': nodes[first:end]}

    class Allowance:
        """The stand-in for `gh_read`: it answers by its arguments, from the repositories of
        `world`."""

        def __init__(self, remaining=5000, fails=None, core=5000, world=None):
            self.remaining, self.core, self.fails, self.calls = remaining, core, fails, []
            self.world = world or World()
            # the reads for the Sonnet seniors, apart, so that `calls` holds the others
            self.reads = []

        def sonnet_read(self, args):
            """The answer to a read for the Sonnet seniors, or None for any other."""
            if args[:2] == ('api', '--paginate'):
                self.reads.append(args)
                if self.world.members_fail:
                    raise junior.Failure('gh: no members')
                return 'm\n'
            nodes = [dict(node, body=getattr(self, 'pulls', {}).get(
                f"nifeos/r#{node['number']}", node)['body']) for node in self.world.lanes]
            if 'query=' + stale_query in args:
                self.reads.append(args)
                board = next((arg[2:] for arg in args if arg.startswith('q=')), None)
                if board == board_text:
                    nodes = [node for node in nodes if node['isDraft'] is True]
                elif board != open_board_text:
                    raise junior.Failure('gh: no board')
                return json.dumps({'data': {'search': {
                    'nodes': nodes, 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}})
            if 'query=' + proof_query not in args:
                return None
            self.reads.append(args)
            number = int(args[args.index('-F') + 1].removeprefix('number='))
            node = next(node for node in nodes if node['number'] == number)
            for key in ('labels', 'files', 'closingIssuesReferences'):
                found = node.get(key, {'nodes': []})['nodes']
                node[key] = {'totalCount': len(found), 'nodes': found}
            return json.dumps({'data': {'repository': {'pullRequest': dict(node, state='OPEN')}}})

        def __call__(self, *args):
            said = self.sonnet_read(args)
            if said is not None:
                return said
            self.calls.append(args)
            if self.fails is not None:
                raise junior.Failure(self.fails)
            if args[:2] == ('pr', 'view'):
                repo = args[args.index('-R') + 1]
                number = args[2]
                state = self.world.repos[repo]['claim_pulls'].get(f'{repo}#{number}')
                if state is None:
                    raise junior.Failure('gh: not found')
                return json.dumps({'state': state[0], 'closedAt': state[1]})
            if args[:2] == ('api', 'rate_limit'):
                return json.dumps({'resources': {'graphql': {'remaining': self.remaining},
                                                 'core': {'remaining': self.core}}})
            if args[:2] == ('search', 'issues'):
                return ''.join(name + '\n' for name in self.world.names())
            query = args[-1][len('query='):]
            if query == cap.SEARCH_QUERY:
                if self.world.search_fails:
                    raise junior.Failure('gh: no')
                nodes = self.world.pulls
                return json.dumps({'data': {'search': {
                    'issueCount': len(nodes), 'nodes': nodes,
                    'pageInfo': {'hasNextPage': False, 'endCursor': None}}}})
            if query == junior.load_repo_script('deps').REFUSALS_QUERY:
                words = dict(word.split('=', 1) for word in args if '=' in word[:8])
                name = f"{words['owner']}/{words['name']}"
                repo, number = self.world.repos[name], int(words['number'])
                return json.dumps({'data': {'repository': {'issue': {
                    'blockedBy': {'nodes': [{'state': state}
                                            for state in repo['native'].get(number, ())]},
                    'closedByPullRequestsReferences': {
                        'nodes': [{'state': state}
                                  for state in repo['closers'].get(number, ())]},
                    'timelineItems': {'nodes': [{'source': pull}
                                                for pull in repo['parts'].get(number, [])]}}}}})
            if query.startswith('query Claims'):
                return self.claims_query(query)
            return self.probe(query)

        def claims_query(self, query):
            if self.world.claims_fail == 'malformed':
                return '{}'
            if self.world.claims_fail:
                raise junior.Failure('claim read refused')
            data = {}
            for block in re.finditer(
                    r'(r[0-9]+):repository\(owner:"([^"]*)",name:"([^"]*)"\)\{', query):
                alias, owner, name = block.groups()
                depth, end = 0, None
                for position in range(block.end() - 1, len(query)):
                    if query[position] == '{':
                        depth += 1
                    elif query[position] == '}':
                        depth -= 1
                        if depth == 0:
                            end = position
                            break
                text = query[block.end():end]
                repo = self.world.repos[f'{owner}/{name}']
                answer = data.setdefault(alias, {})
                for ialias, number in re.findall(
                        r'(i[0-9]+):issue\(number:([0-9]+)\)', text):
                    answer[ialias] = {'timelineItems': {'nodes': [
                        {'source': pull}
                        for pull in repo['parts'].get(int(number), [])]}}
                for palias, number in re.findall(
                        r'(p[0-9]+):pullRequest\(number:([0-9]+)\)', text):
                    state = repo['claim_pulls'].get(f'{owner}/{name}#{int(number)}')
                    answer[palias] = (None if state is None else
                                      {'state': state[0], 'closedAt': state[1]})
            return json.dumps({'data': data})

        def page(self, query, owner, name, cursor):
            repo = self.world.repos[f'{owner}/{name}']
            if self.world.page_fails is True:
                raise junior.Failure('page refused')
            found = ready_page(ready_nodes(repo), int(cursor),
                               int(re.search(r'first:([0-9]+),after', query)[1]))
            if self.world.page_fails == 'cursor':
                found['pageInfo'] = {'hasNextPage': True, 'endCursor': cursor}
            return json.dumps({'data': {'repository': {'ready': found}}})

        def pages(self):
            """The repository and the cursor of each query for further ready issues."""
            found = (re.search(r'repository\(owner:"([^"]*)",name:"([^"]*)"\)\{ready:.*after:"'
                               r'([^"]*)"', call[-1]) for call in self.calls)
            return [(f'{each[1]}/{each[2]}', each[3]) for each in found if each]

        def probe(self, query):
            single = re.match(r'query\{repository\(owner:"([^"]*)",name:"([^"]*)"\)\{ready:'
                              r'issues\([^)]*after:"([^"]*)"', query)
            if single:
                return self.page(query, *single.groups())
            if self.world.probe_fails:
                raise junior.Failure('probe refused')
            data = {}
            form = r'(r[0-9]+):repository\(owner:"([^"]*)",name:"([^"]*)"\)'
            for alias, owner, name in re.findall(form, query):
                repo = self.world.repos[f'{owner}/{name}']
                at = [] if repo['updated'] is None else [{'updatedAt': repo['updated']}]
                red = re.search(r'red:issues\(([^)]*)\)', query)
                asked = re.search(r'labels:(\[[^\]]*\])', red[1])
                wanted = None if asked is None else set(json.loads(asked[1]))
                found = sorted(
                    ({'number': number, 'createdAt': issue.get('at', ago(minutes=40)),
                      'body': issue.get('body', ''),
                      'author': issue.get('author', {'__typename': 'User', 'login': 'm'}),
                      'assignees': {'totalCount': issue.get('assigned', 0)},
                      'labels': {'nodes': [{'name': label}
                                           for label in issue.get('labels', ['main-red'])]}}
                     for number, issue in repo['red'].items()
                     if wanted is None or wanted & set(issue.get('labels', ['main-red']))),
                    key=lambda node: node['createdAt'], reverse=True)
                data[alias] = {'red': {'nodes': found},
                               'ready': {'totalCount': len(repo['ready']),
                                         **ready_page(ready_nodes(repo), 0, STARTABLE_ISSUES)},
                               'held': {'totalCount': repo['held']},
                               'open': {'totalCount': repo['open']},
                               # the last one is the ledger
                               'issues': {'totalCount': len(
                                   {*repo['ready'], *repo['untriaged'],
                                    *repo['assigned']}) + 1},
                               'latestIssue': {'nodes': at}, 'latestPull': {'nodes': []}}
            return json.dumps({'data': data})

        def probes(self):
            return [call for call in self.calls
                    if call[:2] == ('api', 'graphql') and 'r0:' in call[-1]]

        def searches(self):
            return [call for call in self.calls if call[:2] == ('search', 'issues')]

        def counts(self):
            """The searches for the unfinished pull requests."""
            return [call for call in self.calls if call[-1] == 'query=' + cap.SEARCH_QUERY]

    class World:
        """What GitHub holds: per repository, its ready issues, their bodies, authors and further
        labels, its untriaged issues, its blocked edges and native blockers, the closing pull
        requests and the lane pull requests that name it as part of their work, the authors that are
        not accepted, the counts and the asks; and the open pull requests that the cap counts. The
        stand-ins for the repo-owner scripts answer from it; `lease.parse_table`, `lease.live`,
        `triage.ready`, `triage.untriaged`, `triage.for_owner`, `triage.author_login`,
        `triage.severity_word`, `deps.refs`, `trust.wait_trust`, `trust.author_trusted` and the
        configuration are the real ones."""

        def __init__(self, *names):
            self.repos = {}
            self.leases = {}
            self.probe_fails = False
            self.claims_fail = False
            # True, or 'cursor' for a page that gives its own cursor again
            self.page_fails = False
            self.hooks = {}
            self.graphs = []
            self.items = []
            self.pulls = []
            self.lanes = []
            self.members_fail = False
            self.search_fails = False
            # True, or the number of reads of the trust lists that fail
            self.trust_fails = False
            # the reads of the waiting graph, whether they fail, and a stored answer
            self.waiting_reads = 0
            self.waiting_fails = False
            self.waiting = None
            self.findings_due = False
            self.findings_found = []
            # the issues whose timeline was read
            self.timelines = []
            # the repositories whose issues were read, and the reads of the lease issue
            self.read_issues = []
            self.lease_reads = 0
            # the numbers of each read of test 4, and the repositories whose edges were read
            # for the security issues
            self.test_4 = []
            self.edge_reads = []
            for name in names:
                self.add(name)

        def add(self, name, **fields):
            repo = {'ready': [1], 'edges': [], 'closers': {}, 'untrusted': (), 'held': 0,
                    'open': 0, 'asks': [], 'updated': '2026-11-30T00:00:00Z', 'fields': {},
                    'untriaged': {}, 'red': {}, 'parts': {}, 'native': {},
                    'assigned': {}, 'claim_pulls': {}, 'linked': {}}
            repo.update(fields)
            self.repos[name] = repo
            return self

        def names(self):
            return sorted(self.repos)

        def find_issue(self, _lease):
            self.lease_reads += 1
            return 1, shipped.lease.render(self.leases)

        def issues(self, name):
            self.read_issues.append(name)
            found = []
            for number in self.repos[name]['ready']:
                fields = self.repos[name]['fields'].get(number, {})
                labels = ('triaged', *fields.get('labels', ()))
                found.append({'number': number, 'labels': [{'name': each} for each in labels],
                              'assignees': [], 'body': fields.get('body', ''),
                              'title': fields.get('title', ''),
                              'author': {'login': fields.get('author', 'm'), 'is_bot': False}})
            for number, fields in self.repos[name]['untriaged'].items():
                found.append({'number': number,
                              'labels': [{'name': each} for each in fields.get('labels', ())],
                              'assignees': [], 'body': fields.get('body', ''),
                              'comments': fields.get('comments', []),
                              'author': {'login': fields.get('author', 'm'), 'is_bot': False}})
            for number, fields in self.repos[name]['assigned'].items():
                found.append({
                    'number': number,
                    'labels': [{'name': each} for each in fields.get('labels', ())],
                    'assignees': [{'login': login}
                                  for login in fields.get('assignees', ('m',))],
                    'body': fields.get('body', ''),
                    'title': fields.get('title', ''),
                    'comments': fields.get('comments', []),
                    'closed_by': fields.get('closed_by', ()),
                    'assignedAt': fields.get('assignedAt', '2026-11-30T00:00:00Z'),
                    'author': {'login': fields.get('author', 'm'), 'is_bot': False}})
            return found

        def load_trust(self, _settings):
            if self.trust_fails:
                if self.trust_fails is not True:
                    self.trust_fails -= 1
                raise ValueError('trust refused')
            return shipped.trust.Trust(members=frozenset(('m',)),
                                       bots=frozenset(('filer[bot]',)),
                                       settings=shipped.settings['trust'])

        def graph(self, name):
            self.graphs.append(name)
            if name in self.hooks:
                self.hooks[name]()
            return [(edge[0], edge[1]) for edge in self.repos[name]['edges']]

        def waiting_issue(self, name, number, fields, labels):
            return {'ref': f'{name}#{number}', 'repository': name,
                    'private': fields.get('private', False),
                    'number': number, 'accepted': number not in self.repos[name]['untrusted'],
                    'title': fields.get('title') or '', 'body': fields.get('body') or '',
                    'labels': [{'name': label} for label in labels],
                    'assignees': [{'login': login} for login in fields.get('assignees', ())],
                    'priority': (fields.get('priority') or '').lower() or None}

        def waiting_graph(self, _settings=None, _trust=None, _run=None):
            self.waiting_reads += 1
            if self.waiting_fails:
                raise ValueError(self.waiting_fails if isinstance(self.waiting_fails, str)
                                 else 'waiting graph failed')
            if self.waiting is not None:
                return self.waiting
            issues, triples = [], []
            for name, repo in self.repos.items():
                for number in repo['ready']:
                    fields = repo['fields'].get(number, {})
                    labels = ('triaged', *fields.get('labels', ()))
                    issues.append(self.waiting_issue(name, number, fields, labels))
                for number, fields in repo['untriaged'].items():
                    labels = tuple(fields.get('labels', ()))
                    issues.append(self.waiting_issue(name, number, fields, labels))
                for number, fields in repo['assigned'].items():
                    labels = tuple(fields.get('labels', ()))
                    issues.append(self.waiting_issue(
                        name, number, dict(fields, assignees=fields.get('assignees', ('m',))),
                        labels))
                for number, fields in repo.get('linked', {}).items():
                    labels = tuple(fields.get('labels', ()))
                    issues.append(self.waiting_issue(name, number, fields, labels))
                for entry in repo.get('edges', ()):
                    if len(entry) == 2:
                        triples.append((entry[0], entry[1], True))
                    else:
                        triples.append(tuple(entry))
            order, cycles = shipped.deps.waiting_order(
                issues, [(blocker, blocked) for blocker, blocked, _native in triples])
            return {'issues': {issue['ref'].lower(): issue for issue in issues},
                    'order': order, 'cycles': cycles, 'edges': sorted(triples)}

        def findings_due_now(self, _folder, _now):
            return self.findings_due

        def findings_check(self, _settings, _trusted, _run, _now):
            return list(self.findings_found)

        def findings_record(self, folder, found, now):
            return shipped.findings.record(folder, found, now)

        def findings_pending(self, folder, repository):
            return shipped.findings.pending(folder, repository)

        def findings_mark_handed(self, folder, repository, keys, now):
            return shipped.findings.mark_handed(folder, repository, keys, now)

        def item(self, name, number, run=None):
            self.items.append(f'{name}#{number}')
            return (name, number)

        def timeline(self, name, number, run=None):
            self.timelines.append(f'{name}#{number}')
            set_at = self.repos[name]['fields'].get(number, {}).get('set_at',
                                                                   '2026-12-01T09:00:00Z')
            return [{'event': 'labeled', 'created_at': set_at, 'label': 'security',
                     'actor': {'login': 'm', 'type': 'User'}, 'app': False}]

        def refusals(self, name, number, _run):
            self.test_4.append([number])
            if number in self.repos[name].get('broken', ()):
                raise shipped.deps.Failure('boom')
            return self.repos[name].get('refused', {}).get(number, [])

        def read_refusals_of(self, name, numbers, _run):
            self.test_4.append(list(numbers))
            if set(numbers) & set(self.repos[name].get('broken', ())):
                raise shipped.deps.Failure('boom')
            return {number: [(line, None) for line in
                             self.repos[name].get('refused', {}).get(number, [])]
                    for number in numbers}

        def edges_and_withheld(self, name, _settings, _lists, _reads):
            self.edge_reads.append(name)
            return self.repos[name]['edges'], []

        def acceptance(self, name, item, _trust, run=None):
            refused = item[1] in self.repos[name]['untrusted']
            return types.SimpleNamespace(
                reason=shipped.trust.NO_ACCEPTANCE if refused else shipped.trust.ACCEPTED)

        def asks(self, name, _settings):
            for line in self.repos[name]['asks']:
                print(line)
            return 0

        def scripts(self):
            return types.SimpleNamespace(
                settings=shipped.settings,
                lease=types.SimpleNamespace(find_issue=self.find_issue,
                                            parse_table=shipped.lease.parse_table,
                                            live=shipped.lease.live),
                triage=types.SimpleNamespace(
                    issues=self.issues, ready=shipped.triage.ready,
                    untriaged=shipped.triage.untriaged, for_owner=shipped.triage.for_owner,
                    author_login=shipped.triage.author_login,
                    severity_word=shipped.triage.severity_word, LEVELS=shipped.triage.LEVELS,
                    names=shipped.triage.names,
                    priority_for=shipped.triage.priority_for,
                    set_filed_priority=shipped.triage.set_filed_priority,
                    CLEANUP_TITLE=shipped.triage.CLEANUP_TITLE,
                    lapsed_claims=shipped.triage.lapsed_claims,
                    not_before=shipped.triage.not_before,
                    _issue_from_node=shipped.triage._issue_from_node),
                deps=types.SimpleNamespace(
                    graph=self.graph, refs=shipped.deps.refs, refusals=self.refusals,
                    edges_and_withheld=self.edges_and_withheld,
                    read_refusals_of=self.read_refusals_of, Failure=shipped.deps.Failure,
                    read_refusals=shipped.deps.read_refusals,
                    merged_parts=shipped.deps.merged_parts,
                    waiting_graph=self.waiting_graph, circle_text=shipped.deps.circle_text),
                trust=types.SimpleNamespace(
                    load_trust=self.load_trust, item=self.item,
                    wait_trust=shipped.trust.wait_trust,
                    author_trusted=shipped.trust.author_trusted,
                    acceptance=self.acceptance, timeline=self.timeline,
                    ReadBudget=shipped.trust.ReadBudget, TRUSTED=shipped.trust.TRUSTED,
                    ACCEPTED=shipped.trust.ACCEPTED),
                ruling=types.SimpleNamespace(asks=self.asks, LABEL=shipped.ruling.LABEL,
                                             OWNER_HOLD=shipped.ruling.OWNER_HOLD,
                                             HOLD=shipped.ruling.HOLD),
                findings=types.SimpleNamespace(
                    due=self.findings_due_now, check=self.findings_check,
                    record=self.findings_record, pending=self.findings_pending,
                    mark_handed=self.findings_mark_handed))

    class Result:
        def __init__(self, code, out, err, commands, gh):
            self.code, self.out, self.err = code, out, err
            self.commands, self.gh = commands, gh
            self.lines = out.strip().split('\n') if out.strip() else []
            self.line = self.lines[-1] if self.lines else ''
            self.parts = self.line.split(' \u00b7 ')

        def skips(self):
            return [line for line in self.lines if line.startswith('skip ')]

    os.environ.pop('REPO_OWNER_CONFIG', None)
    shipped = seat_scripts(junior)
    cap = junior.load_unfinished_cap()
    stale_query = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH).SEARCH_QUERY
    proof_query = junior.load_sonnet_fallback().QUERY
    sonnets_step = junior.load_beside('orchestrator_sonnets', os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'orchestrator_sonnets.py'))
    unstarted_step = junior.load_beside('orchestrator_unstarted', os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'orchestrator_unstarted.py'))
    board_text, open_board_text = sonnets_step.BOARD, sonnets_step.OPEN_BOARD
    chain_ends = junior.load_beside('orchestrator_blockers', os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'orchestrator_blockers.py')).chain_ends
    blocker_issued = {key: {'accepted': True}
                      for key in ('o/r#1', 'o/r#2', 'o/r#3')}
    blocker_edges = [('o/r#2', 'o/r#1', True), ('o/r#3', 'o/r#2', True)]
    blocker_graph = {'issues': blocker_issued, 'edges': blocker_edges}
    expect('blocker chain ends: a chain of three',
           chain_ends(['o/r#1'], blocker_graph, lambda key, issue: False),
           {'o/r#3': ('o/r#1', 'o/r#2')})
    blocker_refused = dict(blocker_issued)
    blocker_refused['o/r#4'] = {'accepted': False}
    blocker_refused_graph = {'issues': blocker_refused, 'edges': blocker_edges}
    expect('blocker chain ends: a taken issue, a non-accepted issue and a missing issue',
           (chain_ends(['o/r#1'], blocker_graph, lambda key, issue: key == 'o/r#2'),
            chain_ends(['o/r#4'], blocker_refused_graph, lambda key, issue: False),
            chain_ends(['o/r#9'], blocker_graph, lambda key, issue: False)),
           ({}, {}, {}))
    blocker_circle_graph = {
        'issues': {key: {'accepted': True} for key in ('o/r#1', 'o/r#2')},
        'edges': [('o/r#2', 'o/r#1', True), ('o/r#1', 'o/r#2', True)]}
    expect('blocker chain ends: a circle',
           chain_ends(['o/r#1'], blocker_circle_graph, lambda key, issue: False), {})
    expect('blocker chain ends: missing parts',
           (chain_ends(['o/r#1'], {}, lambda key, issue: False),
            chain_ends(['o/r#1'], {'issues': {}}, lambda key, issue: False),
            chain_ends(['o/r#1'], {'edges': []}, lambda key, issue: False)),
           ({}, {}, {}))
    expect('blocker chain ends: letter case, two items, two blockers and no blocker',
           (chain_ends(['O/R#1'], {'issues': blocker_issued,
                                   'edges': [('O/R#2', 'O/R#1', True)]},
                       lambda key, issue: False),
            chain_ends(['o/r#2', 'o/r#1'], blocker_graph, lambda key, issue: False),
            chain_ends(['o/r#1'], {'issues': blocker_issued,
                                   'edges': [('o/r#2', 'o/r#1', True),
                                             ('o/r#3', 'o/r#1', False)]},
                       lambda key, issue: False),
            chain_ends(['o/r#3'], blocker_graph, lambda key, issue: False)),
           ({'o/r#2': ('o/r#1',)},
            {'o/r#3': ('o/r#1', 'o/r#2')},
            {'o/r#2': ('o/r#1',), 'o/r#3': ('o/r#1',)},
            {'o/r#3': ()}))
    comments_query = 'query=' + junior.load_beside('orchestrator_opus_issues', os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'orchestrator_opus_issues.py')).COMMENTS_QUERY

    with tempfile.TemporaryDirectory() as checkouts:
        def git(*words):
            env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
            return subprocess.run(['git', *words], env=env, check=True, capture_output=True,
                                  text=True).stdout.strip()

        detached = os.path.join(checkouts, 'detached')
        branch, on_main = (os.path.join(checkouts, name) for name in ('branch', 'on-main'))
        for tree, name in ((detached, 'main'), (branch, 'lane/x'), (on_main, 'main')):
            git('init', '-q', '-b', name, tree)
            git('-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x')
        git('-C', detached, 'checkout', '-q', '--detach')
        script = os.path.join(detached, 'script', 'opencode_junior')

        def once(commands=None, gh=None, dry=False, at=now, checkout=detached, credit=None,
                 scripts=None, opener=None):
            commands = Commands() if commands is None else commands
            gh = Allowance() if gh is None else gh
            scripts = scripts or gh.world.scripts

            def no_credit():
                raise AssertionError('the credit was read with no key set')

            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = run_pass(junior, module, checkout, dry=dry, clock=lambda: at, gh_read=gh,
                                command=commands, spawn_command=commands.spawn,
                                credit_state=credit or no_credit, scripts=scripts, opener=opener)
            return Result(code, out.getvalue(), err.getvalue(), commands, gh)

        def argv(verb, session):
            return [sys.executable, script, verb, session]

        def queued_entry(owner='p', lane='l', detach=True, minutes=1):
            return {'requested': ago(minutes=minutes), 'owner': owner, 'lane': lane,
                    'args': {'detach': detach}}

        def waiting_review(number, owner=None, **fields):
            entry = {'pull_request': f'o/r#{number}', 'owner': owner or f'p{number}',
                     'accepted': True, 'requested': ago(minutes=1), 'queued': ago(minutes=1),
                     'pid': None, 'held': None, 'timeout': 60, 'failures': 0}
            entry.update(fields)
            return entry

        # A pass asks the launcher for its routes, which parses the whole launcher, and hundreds of
        # cases run a pass. One answer is kept per route file, by its path and its text.
        resolve, resolved = junior.resolve_models, {}

        def kept_models(env=None, **options):
            if env is not None or options:
                return resolve(env, **options)
            path = os.environ.get('REPO_OWNER_CONFIG')
            key = None
            if path:
                try:
                    with open(path, 'rb') as f:
                        key = path, f.read()
                except OSError:
                    return resolve()
            if key not in resolved:
                resolved[key] = resolve()
            return copy.deepcopy(resolved[key])

        junior.resolve_models = kept_models
        try:
            with scratch():
                fields = {'by': a, 'role': junior.AGENT}
                ran('a', minutes=0, code=junior.NO_EVENT, agent=junior.AGENT,
                    pull_request='nifeos/r#3', owner='opencode@h/j', no_event=[ago(minutes=0)])
                hand_off(a, 0, pull_request='nifeos/r#3', **fields)
                with held(junior.session_path(a, '.lock')):
                    waits = once().commands.made()
                expect('pass starts a run that printed no event once more',
                       (waits, once().commands.made()), ([], [('junior-start', a)]))

            with scratch():
                hand_off(a)
                r = once()
                expect('pass starts a hand-off',
                       (r.code, r.commands.calls, r.gh.calls, r.lines[0], r.line,
                        read('pass.log'), memory()['starts'],
                        [os.stat(os.path.join(folder(module), name)).st_mode & 0o777
                         for name in ('pass.lock', 'pass.json', 'pass.log')]),
                       (0, [argv('junior-start', a)],
                        [('api', 'rate_limit'),
                         ('search', 'issues', '--owner', 'nifeos', '--owner', 'partsfoundry',
                          '--label', 'repo-ledger', '--state', 'open', '--limit', '200',
                          '--json', 'repository', '--jq', '.[].repository.nameWithOwner')],
                        f'junior {a} o/r#3',
                        f'{stamp(now)} pass: started 1 \u00b7 slots 0/4 \u00b7 queued 0 \u00b7 '
                        f'starting 0 \u00b7 credit answers \u00b7 junior {a} o/r#3 \u00b7 '
                        'idle-skipped 1 (no-ended-senior)',
                        r.line + '\n', [stamp(now)], [0o600, 0o600, 0o600]))

            with scratch():
                for session, minutes in ((a, 5), (b, 30), (c, 20)):
                    hand_off(session, minutes)
                expect('pass oldest first', once().commands.made(),
                       [('junior-start', b), ('junior-start', c), ('junior-start', a)])

            with scratch():
                state_with(rows=3)
                hand_off(a, 20)
                hand_off(b, 10)
                r = once()
                expect('pass one free slot starts one', (r.commands.made(), r.skips()),
                       ([('junior-start', a)], [f'skip {b} slots-full']))

            with scratch():
                state_with(queue=[queued_entry('o')])
                hand_off(a)
                r = once()
                expect('pass queue does not hold it', (r.commands.made(), 'queued 0' in r.parts),
                       ([('junior-start', a), ('drain',)], True))

            def ends(label, word, credit='-', arrange=lambda: None, waits=True, **options):
                with scratch(**options):
                    arrange()
                    if waits:
                        hand_off(a)
                    r = once()
                    expect(label,
                           (r.code, r.commands.calls, r.gh.calls, r.parts[-1],
                            f'credit {credit}' in r.parts),
                           (0, [], [], word, True))

            ends('pass nothing waits reads nothing', 'slots-full', waits=False,
                 arrange=lambda: state_with(rows=4))

            def seat_holds_the_slot():
                state_with(rows=3)
                state = module.snapshot()
                state['rows'][0]['owner'] = junior.SEAT_OWNER.format(repository='o/r')
                module.save_state(module.default_state_path(), state)

            ends('pass one free slot that a seat holds', 'seat-slots', waits=False,
                 arrange=seat_holds_the_slot)
            with scratch():
                state_with(rows=3)
                r = once()
                expect('pass one free slot that nothing holds reads GitHub',
                       (r.gh.calls[:1], 'seat-slots' in r.parts),
                       ([('api', 'rate_limit')], True))
            ends('pass paused reads nothing', 'paused',
                 arrange=lambda: state_with(gate={'state': 'paused', 'since': ago(hours=1)}))
            ends('pass slots full reads nothing', 'slots-full', arrange=lambda: state_with(rows=4))

            def used_up():
                set_policy(limit=2)
                os.makedirs(folder(module), exist_ok=True)
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    json.dump({'hand_offs': {}, 'starts': [ago(hours=1), ago(hours=23)]}, f)

            ends('pass daily limit reads nothing', 'daily-limit', arrange=used_up)
            ends('pass credit reads nothing', 'credit-refused', credit='refused',
                 arrange=lambda: ran('8', minutes=5, code=1,
                                     summary=f'session {sid("8")}\nexit 1\n'
                                             'error provider.quota: x\n'))

            with scratch():
                hand_off(a)
                r = once(checkout=branch)
                expect('pass on a branch ends',
                       (r.code, r.commands.calls, r.commands.moves, r.gh.calls, r.parts[-1]),
                       (0, [], [], [], 'on-branch'))
                for tree in (branch, on_main):
                    r = once(checkout=tree, dry=True)
                    expect('pass dry run on a branch goes on',
                           (r.lines[0], 'on-branch' in r.parts, r.commands.moves),
                           (f'would start junior {a} o/r#3', True, []))
                kept = Commands({('move',): lambda _argv: (
                    1, 'not moved: it is on branch main, with changes\n', '', False)})
                r = once(kept, checkout=on_main)
                expect('pass on a main that move keeps ends',
                       (r.commands.calls, len(r.commands.moves), r.gh.calls, r.parts[-1]),
                       ([], 1, [], 'on-branch'))
                r = once(checkout=on_main)
                expect('pass on a main that move detaches goes on',
                       (r.commands.made()[:1], len(r.commands.moves), 'on-branch' in r.parts),
                       ([('junior-start', a)], 1, False))
                r = once(checkout=os.path.join(checkouts, 'absent'))
                expect('pass checkout unread ends', (r.code, r.commands.calls, r.parts[-1]),
                       (0, [], 'checkout-unread'))

            def two(answer, label, made, skips, resting=(), starts=None, part=None):
                """Two hand-offs wait; `answer` is what the start of the older one does."""
                with scratch():
                    hand_off(a, 20)
                    hand_off(b, 10)
                    r = once(Commands({('junior-start', a): answer}))
                    got = [r.code, r.commands.made(), r.skips(), sorted(memory()['hand_offs']),
                           len(memory()['starts'])]
                    want = [0, made, skips, list(resting),
                            sum(1 for verb, _s in made[1:] if verb == 'junior-start')
                            if starts is None else starts]
                    if part is not None:
                        got.append(part in r.parts)
                        want.append(True)
                    expect(label, got, want)

            only_a = [('junior-start', a)]
            both = [('junior-start', a), ('junior-start', b)]

            def stopped(word):
                return [f'skip {a} {word}', f'skip {b} {word}']

            two(refuse('not admitted (per_owner cap 1/1 for opencode@h/j); the hand-off waits'),
                'pass owner cap goes on', both, [f'skip {a} owner-cap'])
            two(refuse(f'not admitted (queued behind deadline {ago(hours=1)}); the hand-off '
                       'waits'), 'pass behind queue stops', only_a, stopped('behind-queue'),
                part='behind-queue 2')
            two(refuse(f'the fleet is paused since {ago(hours=1)}; a person runs '
                       'script/orchestrator start', code=2, usage=False),
                'pass paused midway rests nothing', only_a, stopped('paused'))

            def host_refused(label, messages):
                for message in messages:
                    two(refuse(message), label, only_a, stopped('host-refused'),
                        part=f'host-refused 2 ({message})')

            host_refused('pass a hold on the provider rests nothing', [
                'no start on token-pass: the gateway has no prepaid credit left (since '
                f'{ago(minutes=1)}); script/opencode_junior probe asks it again'] * 2)
            host_refused('pass disk floor rests nothing',
                         ('disk below floor', 'disk still below floor',
                          'remaining credit 0.50 USD is under reserve 1.00 USD',
                          'opencode not found'))
            host_refused('pass bad route file rests nothing',
                         ('OPENCODE_CONFIG: agents.junior-engineer.color is not allowed',))
            host_refused('pass github failed midway rests nothing',
                         ('gh timed out after 60 s', 'gh cannot run: no such file',
                          'error connecting to api.github.com', 'o/r#3: gh gave no state and body',
                          'GraphQL: API rate limit already exceeded'))

            two(refuse('not admitted (slots full 4/4); the hand-off waits'),
                'pass not admitted stops', only_a, stopped('not-admitted'))
            two(refuse(f'the senior-engineer {senior} still runs; start its junior once it ends'),
                'pass senior runs goes on', both, [f'skip {a} senior-runs'])
            with scratch():
                hand_off(a)
                with held(junior.session_path(senior, '.lock')):
                    r = once()
                expect('pass senior runs goes on', (r.commands.calls, r.skips()),
                       ([], [f'skip {a} senior-runs']))
            for message in (f'no hand-off waits for session {a}',
                            f'another junior-start has taken the hand-off of {a}; when none runs, '
                            'it was cut short: report it to the architect'):
                two(refuse(message), 'pass taken goes on', both, [f'skip {a} taken'])

            for label, message in (
                    ('pass merged is withdrawn',
                     f'o/r#3 is merged; withdraw the hand-off of {a}'),
                    ('pass closed is withdrawn',
                     f'o/r#3 is closed; withdraw the hand-off of {a}'),
                    ('pass other owner is withdrawn',
                     'o/r#3 names the owner claude-code@h/x, not opencode@h/j; nothing started')):
                two(refuse(message), label, [only_a[0], ('withdraw', a), both[1]],
                    [f'skip {a} withdrawn'], starts=1, part='withdrawn 1')
            aside = ('o/r#3 is not a pull request: the number is an issue, or nothing; the '
                     f'hand-off of {a} is set aside: hand the lane off again with the number of '
                     'its pull request')
            two(refuse(aside), 'pass a number that is no pull request is set aside', both,
                [f'skip {a} set-aside'], part='set-aside 1 (o/r#3)')
            quoted = f'o/r#4 is merged; withdraw the hand-off of {a}'
            two(refuse(quoted), 'pass quoted refusal is not withdrawn', both,
                [f'skip {a} failed'], resting=[a], part=f'failed 1 ({quoted})')

            for answer in (refuse('cannot remove it'), lambda _argv: (-2, '', '', True)):
                with scratch():
                    hand_off(a, 20)
                    hand_off(b, 10)
                    r = once(Commands({
                        ('junior-start', a): refuse(f'o/r#3 is merged; withdraw the hand-off of '
                                                    f'{a}'),
                        ('withdraw', a): answer}))
                    expect('pass withdraw failed goes on',
                           (r.commands.made(), r.skips(), memory()['hand_offs']),
                           ([only_a[0], ('withdraw', a), both[1]], [f'skip {a} withdraw-failed'],
                            {}))

            with scratch():
                hand_off(a, 30, role=None)
                hand_off(b, 20, pull_request=3)
                hand_off(c, 10)
                r = once()
                expect('pass bad record goes on', (r.commands.made(), r.skips()),
                       ([('junior-start', c)],
                        [f'skip {a} bad-record', f'skip {b} bad-record']))

            with scratch():
                hand_off(a)
                os.environ['OPENCODE_BIN'] = junior.STAND_IN
                path = junior.session_path(a, junior.HAND_OFF)

                def real(given):
                    os.unlink(path)
                    return run_command([sys.executable, junior.__file__, *given[2:]],
                                       START_SECONDS, STOP_SECONDS)

                r = once(Commands({('junior-start', a): real}))
                expect('pass reads the launcher\'s own refusal', (r.code, r.skips()),
                       (0, [f'skip {a} taken']))

            for label, gh, word in (
                    ('pass github low', Allowance(remaining=GITHUB_FLOOR - 1), 'github-low'),
                    ('pass github failed', Allowance(fails='gh exited 1'), 'github-failed')):
                with scratch():
                    hand_off(a)
                    r = once(gh=gh)
                    expect(label, (r.code, r.commands.calls, r.parts[-1]), (0, [], word))

            with scratch():
                hand_off(a)
                failing = Commands({('junior-start', a): refuse('something broke')})
                first = once(failing)
                kept = memory()['hand_offs']
                early = once(failing, at=now + datetime.timedelta(minutes=HAND_OFF_MINUTES - 1))
                before = len(failing.calls)
                once(failing, at=now + datetime.timedelta(minutes=HAND_OFF_MINUTES))
                expect('pass failed rests an hour',
                       (first.skips(), kept, early.skips(), before, len(failing.calls)),
                       ([f'skip {a} failed'], {a: {'at': stamp(now)}}, [f'skip {a} resting'],
                        2, 3))

            with scratch():
                hand_off(a)
                once(Commands({('junior-start', a): refuse('something broke')}))
                expect('pass refused start is not counted', memory()['starts'], [])

            with scratch():
                hand_off(a)

                def crash(_argv):
                    raise RuntimeError('crash')

                try:
                    once(Commands({('junior-start', a): crash}))
                    raised = False
                except RuntimeError:
                    raised = True
                expect('pass counts before it starts', (raised, len(memory()['starts'])),
                       (True, 1))

            with scratch():
                set_policy(limit=1)
                hand_off(a)
                once()
                hand_off(b)
                r = once()
                expect('pass daily limit counts across passes',
                       (r.commands.calls, r.parts[-1]), ([], 'daily-limit'))
                r = once(at=now + datetime.timedelta(hours=24))
                expect('pass daily limit forgets after a day',
                       (r.commands.made(), memory()['starts']),
                       ([('junior-start', b)], [stamp(now + datetime.timedelta(hours=24))]))

            with scratch() as home:
                hand_off(a, 20)
                hand_off(b, 10)
                marker = os.path.join(home, 'interrupted')
                child = ('import sys, time\ntry:\n    time.sleep(60)\n'
                         'except KeyboardInterrupt:\n    open(sys.argv[1], "w").close()\n'
                         '    sys.exit(3)\n')
                results = []

                def slow(_argv):
                    results.append(run_command([sys.executable, '-c', child, marker], 2,
                                               STOP_SECONDS))
                    return results[-1]

                commands = Commands({('junior-start', a): slow})
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                try:
                    first = once(commands)
                    remembered = (sorted(memory()['hand_offs']), len(memory()['starts']))
                    second = once(commands)
                finally:
                    signal.signal(signal.SIGINT, interrupt)
                expect('pass start time limit',
                       ((results[0][0], results[0][3]), os.path.exists(marker), first.skips(),
                        remembered, second.commands.made()),
                       ((3, True), True, stopped('start-timeout'), ([a], 1),
                        [('junior-start', a), ('junior-start', b)]))

            def credit(label, word, arrange, key=None, remaining=None):
                """Two hand-offs wait after `arrange`; the word and the starts it allows."""
                with scratch(answered=False):
                    hand_off(a, 20)
                    hand_off(b, 10)
                    if key:
                        os.environ['OPENROUTER_API_KEY'] = key
                    with arrange() or contextlib.nullcontext():
                        r = once(credit=(lambda: (remaining, 0.0)) if key else None)
                    want = {'answers': 2, 'unproven': 1}.get(word, 0)
                    expect(label, (f'credit {word}' in r.parts, len(r.commands.calls)),
                           (True, want))

            def nothing():
                return None

            def refused(minutes):
                ran('1', minutes=minutes, code=1,
                    summary=f'session {sid("1")}\nexit 1\nerror provider.quota: spent\n')

            def old_answer_and_run():
                ran('1', minutes=180)
                return running('2')

            def old_refusal_and_run():
                refused(40)
                return running('2')

            def broken(seconds):
                def arrange():
                    path = junior.session_path(sid('1'), '.json')
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write('{')
                    at = now.timestamp() - seconds
                    os.utime(path, (at, at))
                return arrange

            credit('pass credit answers', 'answers', lambda: ran('1', minutes=119))
            credit('pass credit unproven', 'unproven', nothing)
            credit('pass credit unproven', 'unproven', lambda: ran('1', minutes=121))
            credit('pass credit unproven', 'unproven', lambda: refused(31))
            credit('pass credit unproven', 'unproven', broken(3 * 3600))
            credit('pass credit silent', 'silent', lambda: running('2'))
            credit('pass credit silent', 'silent', old_answer_and_run)
            credit('pass credit refused', 'refused', lambda: refused(29))
            credit('pass credit refused', 'refused', old_refusal_and_run)
            credit('pass credit unread', 'unread', broken(60))
            credit('pass credit unread', 'unread', lambda: ran('1'), key='k')
            credit('pass credit low', 'low', lambda: ran('1'), key='k', remaining=0.5)
            credit('pass credit low', 'answers', lambda: ran('1'), key='k', remaining=5.0)
            credit('pass credit unproven starts one', 'unproven', nothing)
            credit('pass credit timeout is refused', 'refused',
                   lambda: ran('1', code='timeout',
                               summary=f'session {sid("1")}\nexit timeout\nlog /l\n\n'))
            credit('pass credit no session says nothing', 'unproven',
                   lambda: ran('1', code=1, summary='exit 1\nlog /l\nboom\n'))

            def local_errors():
                ran('1', minutes=20)
                for name, minutes in (('2', 3), ('3', 2), ('4', 1)):
                    ran(name, minutes=minutes, code=1,
                        summary=f'session {sid(name)}\nexit 1\n'
                                'error unknown: Failed to execute statement\n')

            credit('pass credit passes over local errors', 'answers', local_errors)

            head = f'session {sid("1")}\n'
            late = head + 'exit timeout\nlog /l\n'
            idle = 'commands /l total=0 failed=0\n'
            silent = 'tokens input=0 output=0 reasoning=0\n'
            spoke = 'tokens input=5 output=7 reasoning=0\n'
            for label, code, summary, runs, word in (
                    ('judge local database error', 1,
                     head + 'error unknown: Failed to execute statement\n', 1, None),
                    ('judge local transport error', 130,
                     head + 'error unknown: Transport: ECONNRESET: x\n', 1, None),
                    ('judge local error with exit 0', 0, head + 'error unknown: x\n', 1, None),
                    ('judge time limit after commands', 'timeout',
                     late + 'commands /l total=3 failed=0\ntokens unknown\n', 1, None),
                    ('judge time limit after an answer', 'timeout', late + idle + spoke, 1,
                     None),
                    ('judge time limit with no answer', 'timeout', late + idle + silent, 1,
                     'refused'),
                    ('judge time limit of a continued run', 'timeout', late + idle + spoke, 2,
                     'refused'),
                    ('judge no credit', 1, head + 'error provider.quota: 402 x\n', 1,
                     'refused'),
                    ('judge rate limit', 1, head + 'error provider.rate-limit: 429 x\n', 1,
                     'refused'),
                    ('judge refused key', 1, head + 'error provider.auth: 401 x\n', 1,
                     'refused'),
                    ('judge provider not reached', 1, head + 'error provider.transport: x\n', 1,
                     'refused'),
                    ('judge new provider kind', 1, head + 'error provider.brand-new: x\n', 1,
                     'refused'),
                    ('judge both errors', 1,
                     head + 'error unknown: x\nerror provider.quota: y\n', 1, 'refused'),
                    ('judge no session', 1, 'exit 1\nlog /l\nboom\n', 1, None),
                    ('judge time limit with no session', 'timeout', 'exit timeout\nlog /l\n', 1,
                     'refused')):
                expect(label, judge({'exit': code, 'summary': summary, 'runs': runs}), word)

            def parts_after(arrange):
                """The parts of the line of a pass after `arrange`, with a hand-off waiting."""
                with scratch(answered=False):
                    hand_off(a)
                    arrange()
                    return once().parts

            def long_refusal(minutes):
                ran('1', minutes=minutes, code=1,
                    summary=f'session {sid("1")}\nexit 1\n'
                            f'error provider.quota: a  b \u00b7 c {"x" * 150}\n')

            named = f'refused by {sid("1")} (provider.quota: a b c {"x" * 98})'
            for label, word, minutes in (('pass line names the refusal', 'refused', 5),
                                         ('pass line names an old refusal', 'unproven', 31)):
                parts = parts_after(lambda: long_refusal(minutes))
                after = parts.index(f'credit {word}') + 1 if f'credit {word}' in parts else 0
                expect(label, (after > 0, parts[after:after + 1]), (True, [named]))
            parts = parts_after(lambda: ran('1'))
            expect('pass line names no answer',
                   ('credit answers' in parts,
                    [part for part in parts if part.startswith('refused by')]), (True, []))

            def passed_over():
                ran('1', minutes=20)
                ran('2', minutes=3, code='signal SIGTERM')
                ran('3', minutes=2, code='launcher error', summary='launcher error: x')
                ran('4', minutes=1, code=1,
                    summary=f'session {sid("4")}\nexit 1\nerror declined\n\n')

            credit('pass credit passes over a signal', 'answers', passed_over)

            def dead():
                ran('2', status='running', ended=None, summary=None, exit=None)

            credit('pass credit ignores a dead running state', 'unproven', dead)

            def claude():
                ran('1', minutes=130)
                ran('2', minutes=1, code=1, model='claude-code/x', summary='exit 1\n')
                return running('3', model='claude-code/x')

            credit('pass credit ignores claude runs', 'unproven', claude)
            credit('pass credit ignores the last message', 'answers',
                   lambda: ran('1', summary=f'session {sid("1")}\nexit 0\nlog /l\n\n'
                                            'error provider.quota: quoted\n'))

            with scratch():
                hand_off(a)
                hand_off(b)

                def admitted(given):
                    state = module.snapshot()
                    state['rows'].append({'session': given[3], 'owner': 'o', 'lane': 'l',
                                          'pid': os.getpid()})
                    module.save_state(module.default_state_path(), state)
                    return started(given)

                commands = Commands({('junior-start', a): admitted, ('junior-start', b): admitted})
                first = once(commands)
                second = once(commands)
                expect('pass twice starts nothing twice',
                       (second.commands.made(), second.parts[0].endswith('pass: started 0'),
                        'slots 2/4' in second.parts),
                       ([('junior-start', a), ('junior-start', b)], True, True))

            with scratch():
                hand_off(a)
                with held(os.path.join(folder(module), 'pass.lock')):
                    r = once()
                expect('pass overlap',
                       (r.code, r.out, r.commands.calls, r.gh.calls, read('pass.log'),
                        read('pass.json')),
                       (0, 'orchestrator: a pass is running\n', [], [], None, None))

            got = []
            for name in ('pass.json', 'orchestrator.json'):
                with scratch():
                    hand_off(a)
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), name), 'w', encoding='utf-8') as f:
                        f.write('{')
                    r = once()
                    log = (read('pass.log') or '').split('\n')
                    got.append((r.code, r.commands.calls, r.err.startswith('orchestrator: '),
                                log[0].startswith(f'{stamp(now)} pass: failed '), len(log)))
            expect('pass damaged state refuses', got, [(1, [], True, True, 2)] * 2)

            with scratch():
                state_with()
                module.snapshot()
                hand_off(a, 20)
                hand_off(b, 10)

                def files():
                    found = {}
                    for name in sorted(os.listdir(folder(module))):
                        with open(os.path.join(folder(module), name), 'rb') as f:
                            found[name] = f.read()
                    return found

                before = files()
                dry = once(dry=True)
                after = files()
                real_pass = once()
                expect('pass dry run writes nothing',
                       ('orchestrator.json.lock' in before, after == before, dry.commands.calls,
                        dry.line.startswith('dry-run '),
                        [line for line in dry.lines[:-1]],
                        [line for line in real_pass.lines[:-1]]),
                       (True, True, [], True,
                        [f'would start junior {a} o/r#3', f'would start junior {b} o/r#3'],
                        [f'junior {a} o/r#3', f'junior {b} o/r#3']))

            # -- the seats --

            def seats_of(result):
                """The repositories that `start` was run for, in order."""
                return [call[call.index('--repository') + 1]
                        for call in result.commands.calls if call[2] == 'start']

            def remember(**keys):
                os.makedirs(folder(module), exist_ok=True)
                kept = {'hand_offs': {}, 'starts': [], **keys}
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    json.dump(kept, f)

            def seat_ran(name, repository, minutes, code=0, lane=True, started=None):
                """An ended seat of `repository`, with a lane of its own when `lane`."""
                ran(name, minutes=minutes, code=code, agent='repo-owner', repository=repository,
                    **({} if started is None else {'started': ago(minutes=started)}))
                if lane:
                    ran(name + 'l', minutes=200, seat_session=sid(name))

            def row(owner, pid=None):
                return {'session': sid('7'), 'owner': owner, 'lane': 'l',
                        'pid': os.getpid() if pid is None else pid}

            def only_row(entry):
                module.save_state(module.default_state_path(),
                                  {'rows': [entry], 'queue': [], 'last_prune': None})

            def seat_owner(repository):
                return junior.SEAT_OWNER.format(repository=repository)

            def later(minutes):
                return now + datetime.timedelta(minutes=minutes)

            def brief_of(repository):
                return SEAT_BRIEF.format(repository=repository)

            def brief_file(repository):
                return os.path.join(folder(module), 'pass-briefs',
                                    repository.replace('/', '--') + '.md')

            def mode(path):
                try:
                    return os.stat(path).st_mode & 0o777
                except FileNotFoundError:
                    return None

            def contents(path):
                try:
                    with open(path, encoding='utf-8') as f:
                        return f.read()
                except FileNotFoundError:
                    return None

            one = ['o/r']
            three = ['o/a', 'o/b', 'o/c']

            with scratch():
                r = once(gh=Allowance(world=World(*one)))
                path = brief_file('o/r')
                expect('pass seats a launchable repository',
                       (r.commands.calls, contents(path), mode(path),
                        mode(os.path.dirname(path)), r.lines, read('pass.log'),
                        memory()['starts'], memory()['seats']),
                       ([[sys.executable, script, 'start', detached, path, '--agent',
                          'repo-owner', '--repository', 'o/r', '--parent', 'none', '--detach']],
                        brief_of('o/r'), 0o600, 0o700,
                        [f'seat {seat_session} o/r', r.line], r.line + '\n', [stamp(now)],
                        {'o/r': {'at': stamp(now)}}))
                expect('pass seats a launchable repository',
                       r.line,
                       f'{stamp(now)} pass: started 1 \u00b7 slots 0/4 \u00b7 queued 0 \u00b7 '
                       f'starting 0 \u00b7 credit answers \u00b7 seat {seat_session} o/r \u00b7 '
                       'waited o/r#1 2160m \u00b7 idle-skipped 1 (no-ended-senior)')

            skill = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills',
                                 'queue', 'SKILL.md')
            fenced = re.findall(r'^```\n(Take the seat for.*?\n)```$', contents(skill),
                                re.MULTILINE | re.DOTALL)
            expect('pass brief is the skill\'s',
                   [block.replace('<owner>/<repo>', '{repository}') for block in fenced],
                   [SEAT_BRIEF])

            with scratch():
                set_policy(slots=16)
                remember(seats={'o/b': {'at': ago(hours=3)}})
                seat_ran('1', 'o/a', minutes=300)
                r = once(gh=Allowance(world=World(*three)))
                expect('pass seats every qualifying repository', seats_of(r),
                       ['o/a', 'o/b', 'o/c'])

            with scratch():
                set_policy(slots=5)
                r = once(gh=Allowance(world=World('o/a', 'o/b', 'o/c', 'o/d')))
                expect('pass keeps a slot for each seat', (seats_of(r), r.parts[-1]),
                       (['o/a', 'o/b'], 'seat-slots'))

            queued = [queued_entry('o')] * 2
            with scratch():
                set_policy(slots=5)
                state_with(queue=queued)
                r = once(gh=Allowance(world=World(*three)))
                expect('pass queue takes slots',
                       (seats_of(r), r.parts[-1], [call[2] for call in r.commands.calls]),
                       (['o/a'], 'seat-slots', ['drain', 'drain', 'start']))
            with scratch():
                set_policy(slots=5)
                state_with(queue=queued)
                world = World(*three)
                world.hooks['o/a'] = state_with
                r = once(gh=Allowance(world=world))
                expect('pass queue takes slots',
                       (seats_of(r), [call[2] for call in r.commands.calls]),
                       (['o/a'], ['drain', 'drain', 'start']))

            waiting = [waiting_review(number) for number in (1, 2)]
            with scratch():
                set_policy(slots=5)
                state_with(reviews=waiting)
                r = once(gh=Allowance(world=World(*three)))
                expect('pass waiting reviews take slots', (seats_of(r), r.parts[-1]),
                       (['o/a'], 'seat-slots'))
            with scratch():
                set_policy(slots=5)
                world = World(*three)
                world.hooks['o/a'] = lambda: state_with(reviews=waiting)
                r = once(gh=Allowance(world=world))
                expect('pass waiting reviews take slots', seats_of(r), ['o/a'])
            with scratch():
                state_with(rows=2, reviews=waiting[:1])
                gh = Allowance(world=World(*one))
                r = once(gh=gh)
                expect('pass waiting reviews take slots', (gh.calls, r.parts[-1]),
                       ([('api', 'rate_limit')], 'seat-slots'))

            with scratch():
                hand_off(a)
                r = once(gh=Allowance(world=World(*one)))
                expect('pass hand-offs before seats',
                       [call[2] for call in r.commands.calls], ['junior-start', 'start'])

            with scratch():
                state_with(rows=3)
                hand_off(a)
                gh = Allowance(world=World(*one))
                r = once(gh=gh)
                expect('pass hand-off takes the last slot',
                       (r.commands.made(), len(gh.searches()), r.parts[-1]),
                       ([('junior-start', a)], 0, 'seat-slots'))

            with scratch():
                hand_off(a)
                gh = Allowance(world=World(*one))
                r = once(Commands({('junior-start', a): refuse('disk below floor')}), gh)
                expect('pass stopped hand-off seats nobody',
                       (r.commands.made(), len(gh.searches())), ([('junior-start', a)], 0))

            with scratch(answered=False):
                hand_off(a)
                r = once(gh=Allowance(world=World(*one)))
                first = (r.commands.made(), r.parts[-1])
            with scratch(answered=False):
                r = once(gh=Allowance(world=World(*three)))
                expect('pass credit unproven starts one in all',
                       (first, seats_of(r), r.parts[-1]),
                       (([('junior-start', a)], 'credit-unproven'), ['o/a'], 'credit-unproven'))

            with scratch():
                set_policy(limit=1)
                gh = Allowance(world=World(*three))
                r = once(gh=gh)
                again = once(gh=gh, at=later(1))
                expect('pass daily limit counts seats',
                       (seats_of(r), r.parts[-1], seats_of(again), again.parts[-1]),
                       (['o/a'], 'daily-limit', [], 'daily-limit'))

            def one_repository(label, want, arrange=lambda world: None, **fields):
                """One repository after `arrange`: the seats of a dry run and of a real one."""
                with scratch():
                    world = World().add('o/r', **fields)
                    arrange(world)
                    r = once(gh=Allowance(world=world), dry=True)
                    real_pass = once(gh=Allowance(world=world))
                    expect(label, (r.skips(), seats_of(real_pass)),
                           ([], one) if want is None else ([f'skip o/r {want}'], []))
                    return real_pass

            def lease(at):
                return lambda world: world.leases.update(
                    {'o/r': {'owner': 'x', 'since': at, 'heartbeat': at}})

            one_repository('pass test 1 leased', 'leased', lease('2026-12-01T11:00Z'))
            one_repository('pass test 1 stale lease seats', None, lease('2026-12-01T07:00Z'))
            gone = subprocess.Popen([sys.executable, '-c', ''])
            gone.wait()
            one_repository('pass test 2 row', 'seated',
                           lambda _world: only_row(row(seat_owner('o/r'))))
            one_repository('pass test 2 dead row seats', None,
                           lambda _world: only_row(row(seat_owner('o/r'), gone.pid)))
            r = one_repository('pass test 2 queued', 'seated', lambda _world: state_with(
                queue=[queued_entry(seat_owner('o/r'))]))
            expect('pass test 2 queued', r.commands.made(), [('drain',)])

            def refuses(label, **fields):
                with scratch():
                    world = World().add('o/r', **fields)
                    r = once(gh=Allowance(world=world))
                    expect(label, (seats_of(r), memory()['checked']),
                           ([], {'o/r': {'at': stamp(now),
                                         'activity': '2026-11-30T00:00:00Z -'}}))

            refuses('pass test 4 blocked edge', edges=[('o/x#9', 'o/r#1')])
            refuses('pass test 4 open closer', closers={1: ['OPEN']})
            refuses('pass test 4 untrusted author', untrusted=(1,))
            with scratch():
                world = World().add('o/r', ready=[2, 1], edges=[('o/x#9', 'o/r#1')])
                dry = once(gh=Allowance(world=world), dry=True)
                r = once(gh=Allowance(world=world))
                expect('pass test 4 second issue passes',
                       (dry.lines[0], seats_of(r), world.items),
                       ('would seat o/r (o/r#2)', one, ['o/r#2', 'o/r#2']))

            for label, asks, seated in (
                    ('pass ask owner seats', ['o/r#4 owner https://x'], one),
                    ('pass ask owner seats', ['o/r#4 owner no-ask'], one),
                    ('pass ask review seats', ['o/r#4 review https://x'], one),
                    ('pass ask architect does not seat', ['o/r#4 architect https://x'], [])):
                for counts in ({'held': 1}, {'open': 1}):
                    with scratch():
                        world = World().add('o/r', ready=[], asks=asks, **counts)
                        dry = once(gh=Allowance(world=world), dry=True)
                        r = once(gh=Allowance(world=world))
                        expect(label, (dry.lines[0], seats_of(r)),
                               ('would seat o/r (o/r#4)' if seated else 'skip o/r no-work',
                                seated))

            def rests(label, limit, arrange):
                """A repository after `arrange`, one minute before its rest ends and at it."""
                got = []
                for minutes in (limit - 1, limit):
                    with scratch():
                        arrange(minutes)
                        r = once(gh=Allowance(world=World(*one)))
                        got.append((seats_of(r), 'resting 1' in r.parts))
                expect(label, got, [([], True), (one, False)])

            rests('pass rests after a seat', REST_MINUTES,
                  lambda minutes: remember(seats={'o/r': {'at': ago(minutes=minutes)}}))
            rests('pass rests after a seat', REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes))
            rests('pass rests longer after an idle seat', IDLE_REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes, lane=False))
            rests('pass rests longer after a failed seat', IDLE_REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes, code=1))
            rests('pass rests longer after a failed seat', IDLE_REST_MINUTES,
                  lambda minutes: seat_ran('1', 'o/r', minutes, code='timeout'))
            with scratch():
                gh = Allowance(world=World(*one))
                failing = Commands({('start', detached): refuse('nope')})
                once(failing, gh)
                once(failing, gh, at=later(REST_MINUTES - 1))
                early = len(failing.calls)
                once(failing, gh, at=later(REST_MINUTES))
                expect('pass rests after a failed start', (early, len(failing.calls)), (1, 2))

            def quiet(**fields):
                """A repository whose one ready issue is blocked: the full check finds none."""
                return World().add('o/r', edges=[('o/x#9', 'o/r#1')], **fields)

            def checks(label, limit, changed):
                with scratch():
                    world = quiet()
                    once(gh=Allowance(world=world))
                    if changed:
                        world.repos['o/r']['updated'] = '2026-12-01T12:01:00Z'
                    early = once(gh=Allowance(world=world), at=later(limit - 1))
                    before = len(world.graphs)
                    once(gh=Allowance(world=world), at=later(limit))
                    expect(label, ('nothing-new 1' in early.parts, before, len(world.graphs)),
                           (True, 1, 2))

            checks('pass nothing new', RECHECK_MINUTES, changed=False)
            checks('pass changed is checked again', CHANGED_MINUTES, changed=True)

            with scratch():
                gh = Allowance(world=quiet())
                counts = []
                for minutes in (0, REPOSITORIES_MINUTES - 1, REPOSITORIES_MINUTES):
                    once(gh=gh, at=later(minutes))
                    counts.append(len(gh.searches()))
                expect('pass repositories kept an hour', counts, [1, 1, 2])

            with scratch():
                old = {'repositories': {'at': ago(minutes=REPOSITORIES_MINUTES + 1),
                                        'names': ['o/r']},
                       'seats': {'o/r': {'at': ago(hours=3)}},
                       'checked': {'o/r': {'at': ago(hours=2), 'activity': '-'}}}
                remember(**old)
                empty = once(gh=Allowance(world=World()))
                kept = {key: memory()[key] for key in old}
                gh = Allowance(world=World(*one))
                r = once(gh=gh, at=later(1))
                expect('pass empty list is not kept',
                       (seats_of(empty), kept, len(gh.searches()), seats_of(r)),
                       ([], old, 1, one))

            def add_row(session, owner, pid=None):
                state = module.snapshot()
                state['rows'].append(dict(row(owner, pid), session=session))
                module.save_state(module.default_state_path(), state)

            def seated_and_running(argv):
                """`start` for a seat that runs on: it adds the seat's row, and no lane."""
                repository = argv[argv.index('--repository') + 1]
                session = 'ses_' + repository[-1] * 26
                add_row(session, seat_owner(repository))
                return 0, f'session {session}\n', '', False

            with scratch():
                set_policy(slots=6)
                gh = Allowance(world=World(*(f'o/{letter}' for letter in 'abcdefghij')))
                commands = Commands({('start', detached): seated_and_running})
                for number in range(5):
                    r = once(commands, gh, at=later(number))
                expect('pass seat without a lane keeps a slot',
                       (seats_of(r), r.parts[-1]), (['o/a', 'o/b', 'o/c'], 'seat-slots'))

            def beside_a_seat(lane_of=None, pid=None, unread=False):
                """A seat and one lane run: the seats of the next pass. Two slots are left beside
                the live rows, so it seats one unless one slot is kept for the seat's lane."""
                with scratch():
                    # a dead lane row takes no slot itself
                    set_policy(slots=4 if pid is None else 3)
                    add_row(sid('1'), seat_owner('o/x'))
                    add_row(sid('2'), 'opencode@h/x', pid)
                    ran('2', status='running', ended=None, summary=None, exit=None,
                        seat_session=lane_of)
                    if unread:
                        with open(junior.session_path(sid('2'), '.json'), 'w',
                                  encoding='utf-8') as f:
                            f.write('{')
                        os.utime(junior.session_path(sid('2'), '.json'), (0, 0))
                    return seats_of(once(gh=Allowance(world=World(*one))))

            expect('pass seat without a lane keeps a slot', beside_a_seat(lane_of=sid('1')), one)
            expect('pass seat without a lane keeps a slot',
                   [beside_a_seat(lane_of=sid('1'), pid=gone.pid),
                    beside_a_seat(lane_of=sid('3')),
                    beside_a_seat(lane_of=sid('1'), unread=True)], [[], [], []])
            with scratch():
                set_policy(slots=2)
                add_row(sid('1'), seat_owner('o/x'), gone.pid)
                expect('pass seat without a lane keeps a slot',
                       seats_of(once(gh=Allowance(world=World(*one)))), one)

            with scratch():
                world = quiet()
                world.probe_fails = True
                gh = Allowance(world=world)
                remember(repositories={'at': ago(minutes=1), 'names': ['o/r']})
                r = once(gh=gh)
                kept, before = memory()['repositories'], len(gh.searches())
                once(gh=gh, at=later(1))
                expect('pass probe failed reads the list again',
                       (r.parts[-1], kept, before, len(gh.searches())),
                       ('github-failed probe refused', {}, 0, 1))

            with scratch():
                gh = Allowance(world=World('o/r"x'))
                r = once(gh=gh)
                expect('pass odd repository name refused',
                       (r.commands.calls, gh.probes(), r.parts[-1].startswith(
                           'github-failed not a repository name')), ([], [], True))

            with scratch():
                world = World()
                for number in range(PROBE_SIZE + 1):
                    world.add(f'o/r{number:02}', ready=[])
                gh = Allowance(world=world)
                r = once(gh=gh)
                expect('pass probe in two parts',
                       ([call[-1].count(':repository(') for call in gh.probes()],
                        f'no-work {PROBE_SIZE + 1}' in r.parts),
                       ([PROBE_SIZE, 1], True))

            with scratch():
                gh = Allowance(world=World('o/r'))
                once(gh=gh)
                expect('pass probe query counts needs-owner among the held labels',
                       [('needs-owner' in json.loads(re.search(
                           r'held:issues\(states:OPEN,labels:(\[[^\]]*\])\)', call[-1])[1]))
                        for call in gh.probes()], [True])

            def failing_graph():
                raise ValueError('graph broke\nand more')

            with scratch():
                set_policy(slots=16)
                world = World(*three)
                world.hooks['o/b'] = failing_graph
                r = once(gh=Allowance(world=world))
                expect('pass github failed keeps earlier seats',
                       (seats_of(r), r.parts[-1], len(memory()['starts']),
                        f'seat {seat_session} o/a' in r.parts),
                       (['o/a'], 'github-failed o/b graph broke', 1, True))

            with scratch():
                world = World('o/a', 'o/b')
                world.hooks['o/a'] = failing_graph
                gh = Allowance(world=world)
                first = once(gh=gh)
                kept = memory()['seats']
                second = once(gh=gh, at=later(5))
                expect('pass unreadable repository does not hold the rest',
                       (seats_of(first), kept, seats_of(second)),
                       ([], {'o/a': {'at': stamp(now)}}, ['o/b']))

            def hang():
                try:
                    time.sleep(5)
                except Exception:
                    pass

            def former(_signum, _frame):
                pass

            with scratch():
                world = World(*one)
                world.hooks['o/r'] = hang
                before = signal.signal(signal.SIGALRM, former)
                seconds = READ_SECONDS
                globals()['READ_SECONDS'] = 0.2
                try:
                    r = once(gh=Allowance(world=world))
                    after = (signal.getsignal(signal.SIGALRM),
                             signal.getitimer(signal.ITIMER_REAL))
                finally:
                    globals()['READ_SECONDS'] = seconds
                    signal.signal(signal.SIGALRM, before)
                expect('pass github hangs', (seats_of(r), r.parts[-1], after),
                       ([], 'github-failed o/r no answer in 0.2 s', (former, (0.0, 0.0))))

            def limited_read(first, then):
                '''What an outer `Round.read` of an inner read of `first` and then `then` gives,
                and the timer after it.'''
                def both():
                    try:
                        Round.read(None, first)
                    except ReadFailed:
                        pass
                    then()
                    return 'ended'

                try:
                    got = Round.read(None, both)
                except ReadFailed as err:
                    got = str(err)
                return got, signal.getitimer(signal.ITIMER_REAL)

            seconds = READ_SECONDS
            globals()['READ_SECONDS'] = 0.2
            try:
                got = [limited_read(lambda: None, lambda: time.sleep(1)),
                       limited_read(lambda: time.sleep(1), lambda: time.sleep(1)),
                       limited_read(lambda: None, lambda: None)]
            finally:
                globals()['READ_SECONDS'] = seconds
            late = ('no answer in 0.2 s', (0.0, 0.0))
            expect('read limit', got, [late, late, ('ended', (0.0, 0.0))])

            with scratch():
                world = World(*one)
                world.hooks['o/r'] = lambda: state_with(rows=3)
                r = once(gh=Allowance(world=world))
                expect('pass slots filled during the reads',
                       (r.commands.calls, r.parts[-1]), ([], 'seat-slots'))

            with scratch():
                world = World('o/a', 'o/b')
                world.hooks['o/a'] = lambda: only_row(row(seat_owner('o/a')))
                r = once(gh=Allowance(world=world))
                expect('pass seated during the reads', (seats_of(r), 'seated 1' in r.parts),
                       (['o/b'], True))

            with scratch():
                gh = Allowance(core=GITHUB_FLOOR - 1, world=World(*one))
                r = once(gh=gh)
                expect('pass rest allowance low',
                       (r.commands.calls, r.parts[-1], len(gh.searches())), ([], 'github-low', 0))

            def answering(answer):
                """Two repositories qualify and each `start` gets `answer`."""
                set_policy(slots=16)
                return (Commands({('start', detached): answer}),
                        Allowance(world=World('o/a', 'o/b')))

            with scratch():
                said = 'orchestrator: queued 1 (slots full 16/16)\n'
                commands, gh = answering(lambda _argv: (0, said, '', False))
                r = once(commands, gh)
                expect('pass seat queued stops',
                       (seats_of(r), 'seat-queued 1 (o/a 1 (slots full 16/16))' in r.parts,
                        len(memory()['starts']), sorted(memory()['seats'])),
                       (['o/a'], True, 1, ['o/a']))
                expect('pass queued brief survives', contents(r.commands.calls[0][4]),
                       brief_of('o/a'))

            with scratch():
                commands, gh = answering(refuse('nope'))
                r = once(commands, gh)
                failed = (seats_of(r), 'seat-failed 1 (o/a nope)' in r.parts,
                          len(memory()['starts']), sorted(memory()['seats']))
            with scratch():
                commands, gh = answering(lambda _argv: (0, 'something else\n', '', False))
                r = once(commands, gh)
                expect('pass seat failed stops',
                       (failed, seats_of(r), 'seat-failed 1 (o/a)' in r.parts,
                        len(memory()['starts'])),
                       ((['o/a'], True, 0, ['o/a']), ['o/a'], True, 1))

            with scratch():
                commands, gh = answering(lambda _argv: (-2, '', '', True))
                r = once(commands, gh)
                expect('pass seat time limit',
                       (seats_of(r), 'seat-timeout 1 (o/a)' in r.parts, len(memory()['starts']),
                        sorted(memory()['seats'])),
                       (['o/a'], True, 1, ['o/a']))

            with scratch():
                remember(starts=[ago(hours=1)])
                r = once(gh=Allowance(world=World(*one)))
                expect('pass part 1 memory still reads',
                       (r.code, seats_of(r), sorted(memory()), len(memory()['starts'])),
                       (0, one, ['capped_seats', 'checked', 'hand_offs', 'holds', 'remainders',
                                 'repositories', 'returns', 'seats', 'sonnets', 'starts', 'sweep',
                                 'untriaged', 'watches'], 2))

            got = []
            damaged = ({'repositories': []}, {'repositories': {'at': 'x', 'names': []}},
                       {'repositories': {'at': ago(minutes=1), 'names': [1]}},
                       {'seats': []}, {'seats': {'o/r': {}}},
                       {'checked': {'o/r': {'at': ago(minutes=1)}}},
                       {'checked': {'o/r': {'at': 'x', 'activity': ''}}},
                       {'capped_seats': []}, {'capped_seats': {'ses_x': 'x'}},
                       {'seats': {'o/r': {'at': ago(minutes=1), 'triage': 1}}},
                       {'seats': {'o/r': {'at': ago(minutes=1), 'triage': True}}})
            for keys in damaged:
                with scratch():
                    remember(**keys)
                    before = read('pass.json')
                    r = once(gh=Allowance(world=World(*one)))
                    got.append((r.code, r.commands.calls,
                                'cannot parse: not the record of a pass' in r.err,
                                read('pass.json') == before))
            expect('pass damaged seats memory refuses', got, [(1, [], True, True)] * len(damaged))

            with scratch():
                remember(seats={'o/gone': {'at': ago(hours=5)}})
                state_with()
                module.snapshot()
                world = World(*one)
                world.add('o/s', ready=[])
                gh = Allowance(world=world)

                def tree():
                    found = {}
                    for directory, _directories, files_in in os.walk(folder(module)):
                        for name in files_in:
                            with open(os.path.join(directory, name), 'rb') as f:
                                found[os.path.relpath(os.path.join(directory, name),
                                                      folder(module))] = f.read()
                    return found

                before = tree()
                r = once(gh=gh, dry=True)
                expect('pass dry run seats write nothing',
                       (tree() == before, os.path.exists(os.path.dirname(brief_file('o/r'))),
                        r.commands.calls, r.lines[:-1], 'would seat o/r (o/r#1)' in r.parts),
                       (True, False, [], ['skip o/s no-work', 'would seat o/r (o/r#1)'], True))

            with scratch():
                world = World('o/r')
                world.add('o/r', ready=[])
                world.findings_due = True
                world.findings_found = [{
                    'key': 'hold:o/r#1', 'kind': 'hold',
                    'text': 'hold o/r#1 (needs-owner) names no readable wait',
                    'repositories': ['o/r']}]
                r = once(gh=Allowance(world=world))
                expect('pass seats a repository for a finding',
                       (seats_of(r), contents(brief_file('o/r')), 'findings 1' in r.parts,
                        shipped.findings.pending(folder(module), 'o/r')),
                       (['o/r'],
                        SEAT_BRIEF.format(repository='o/r') + FINDINGS_BRIEF.format(
                            findings='- hold o/r#1 (needs-owner) names no readable wait'),
                        True, []))
                world.findings_due = False
                world.add('o/r', ready=[])
                at = now + datetime.timedelta(hours=3)
                # a sweep ran just before the later pass, so it does not hold back the seat
                before = int((now - at).total_seconds() // 60) + 10
                ran('8', minutes=before)
                launch_row('ses_' + 'v' * 26, before)
                second = once(gh=Allowance(world=world), at=at)
                expect('pass leaves a handed finding alone',
                       (seats_of(second),
                        [call for call in second.commands.calls if call[2] == 'start'],
                        [line for line in second.lines if line.startswith('seat ')],
                        'no-work 1' in second.parts),
                       ([], [], [], True))

            # -- the seating values and the cap --

            def policy_of(text):
                """The three values of a policy that ends in `text`, or why it is refused."""
                with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'w', encoding='utf-8') as f:
                    f.write(text)
                try:
                    got = module.load_policy(announce=False)
                except module.Error as err:
                    return str(err).split(': ', 1)[1]
                return [got['seat_first'], got['seat_skip'], got['seats_max']]

            with scratch():
                absent = policy_of('')
                del os.environ['AGENT_WORKFLOW_ORCHESTRATOR']
                built_in = module.load_policy(announce=False)
                expect('policy seat keys',
                       (absent, built_in['source'], built_in['seat_first'],
                        built_in['seat_skip'], built_in['seats_max']),
                       ([[], [], None], 'built-in-defaults', [], [], None))
            with scratch():
                expect('policy seat keys',
                       policy_of('[pass]\nseat_first = ["o/r", "O/s.t"]\nseat_skip = ["o/u"]\n'
                                 'seats_max = 0\n'),
                       [['o/r', 'O/s.t'], ['o/u'], 0])
                got, want = [], []
                for key in ('seat_first', 'seat_skip'):
                    for value in ('"o/r"', '["o/r", 1]', '["r"]', '["o/r#7"]'):
                        got.append(policy_of(f'[pass]\n{key} = {value}\n'))
                        want.append(f"{key} must be a list of '<owner>/<repo>' strings")
                for value in ('-1', 'true', '"3"'):
                    got.append(policy_of(f'[pass]\nseats_max = {value}\n'))
                    want.append('seats_max must be an integer at least 0')
                expect('policy seat keys', got, want)

            def status_of(text):
                """`new_work_status` of a policy that ends in `text`, or why it is refused."""
                with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'w', encoding='utf-8') as f:
                    f.write(text)
                try:
                    return module.load_policy(announce=False)['new_work_status']
                except module.Error as err:
                    return str(err).split(': ', 1)[1]

            with scratch():
                expect('policy new work status',
                       [status_of('')]
                       + [status_of(f'[pass]\nnew_work_status = "{address}"\n')
                          for address in ('http://h/s', 'https://h.invalid:81/s')],
                       [None, 'http://h/s', 'https://h.invalid:81/s'])
                refusal = 'new_work_status must be an http:// or https:// address with a host'
                expect('policy new work status refused',
                       [status_of(f'[pass]\nnew_work_status = {value}\n') for value in (
                           '7', '""', '"ftp://x/"', '"https://"', '"http://:80/"', '"http://["')],
                       [refusal] * 6)

            def seated_in(result):
                """The repositories that an owner was started for, among the other starts."""
                return [call[call.index('--repository') + 1]
                        for call in result.commands.calls if '--repository' in call]

            def said(result, *words):
                """The parts of the pass's line that begin with one of `words`."""
                return [part for part in result.parts if part.split(' ')[0] in words]

            seating = ('cap', 'seat-skip', 'seats-max', 'unfinished')

            def seat_pass(world, **policy):
                """One pass over `world` with 16 slots and `policy`."""
                set_policy(slots=16, **policy)
                return once(gh=Allowance(world=world))

            def lane_pull(number=9, *labels, body='**Lane:** x\n', author='m'):
                return {'number': number, 'body': body,
                        'author': {'__typename': 'User', 'login': author},
                        'repository': {'nameWithOwner': 'o/r'},
                        'labels': {'nodes': [{'name': label} for label in labels]},
                        'closingIssuesReferences': {'nodes': []}}

            def full(*names, pulls=None):
                """A world of `names` with one unfinished lane pull request, or `pulls`."""
                world = World(*names)
                world.pulls = [lane_pull()] if pulls is None else pulls
                return world

            got = []
            for first in (['O/c', 'o/b'], ['o/c', 'o/b', 'O/c']):
                with scratch():
                    got.append(seated_in(seat_pass(World(*three), seat_first=first)))
            expect('seat first', got, [['o/c', 'o/b', 'o/a']] * 2)
            with scratch():
                remember(seats={'o/a': {'at': ago(hours=3)}, 'o/b': {'at': ago(hours=5)}})
                r = seat_pass(World('o/a', 'o/b', 'o/c', 'o/d', 'o/e'), seat_first=['o/e'])
                expect('seat first', seated_in(r), ['o/e', 'o/a', 'o/b', 'o/c', 'o/d'])
            with scratch():
                remember(seats={'o/c': {'at': ago(minutes=5)}})
                r = seat_pass(World(*three), seat_first=['o/c'])
                expect('seat first', (seated_in(r), 'resting 1' in r.parts),
                       (['o/a', 'o/b'], True))

            # -- the directions file --

            steps = junior.load_beside('orchestrator_directions', os.path.join(
                os.path.dirname(os.path.abspath(__file__)), 'orchestrator_directions.py'))

            def directions_path():
                return os.path.join(os.path.dirname(os.environ['AGENT_WORKFLOW_ORCHESTRATOR']),
                                    steps.FILE_NAME)

            def write_directions(text):
                with open(directions_path(), 'wb') as f:
                    f.write(text if isinstance(text, bytes) else text.encode('utf-8'))

            def read_of(text):
                write_directions(text)
                return steps.first_issues(directions_path())

            def ignored(why):
                return ([], why)

            def bad_form(number=1):
                return ignored(f'line {number} is not in the form '
                               '"Issues first: <owner>/<repo>#<N> ..."')

            def references(count):
                return 'Issues first: ' + ' '.join(f'o/a#{n}' for n in range(1, count + 1)) + '\n'

            with scratch():
                expect('directions form', steps.first_issues(directions_path()), ([], None))
                got = [read_of(text) for text in (
                    'Issues first: o/a#2 o/b#1\n', 'Issues first: O/A#2 o/a#2 o/B#1\n',
                    'prose\nissues first is what we want: o/a#1\nFirst o/a#1\n',
                    'x' * steps.SIZE_MAX, 'x' * (steps.SIZE_MAX + 1), b'\xff\n',
                    'Issues first: o/a#1\nIssues first: o/a#2\n')]
                expect('directions form', got, [
                    ([('o/a', 2), ('o/b', 1)], None), ([('o/a', 2), ('o/b', 1)], None),
                    ([], None), ([], None), ignored('over 256 KiB'), ignored('not UTF-8'),
                    ignored('lines 1 and 2 both give an order')])
                wrong = ('Issues first: o/a#01', 'Issues first: o/a#0', 'Issues first:  o/a#1',
                         'Issues first: o/a#1 ', 'Issues first: o/a#1, o/a#2',
                         'Issues first: o/a#1\r', ' Issues first: o/a#1', '- Issues first: o/a#1',
                         '**Issues first:** o/a#1', 'issues first: o/a#1', '1) Issues first: o/a#1',
                         '- [ ] Issues first: o/a#1', '"Issues first: o/a#1',
                         '\ufeffIssues first: o/a#1')
                expect('directions form', [read_of(f'{line}\n') for line in wrong],
                       [bad_form()] * len(wrong))
                expect('directions form',
                       [(len(read_of(references(n))[0]), read_of(references(n))[1])
                        for n in (20, 21)],
                       [(20, None), (0, 'line 1 names over 20 issues')])
                for make, why in ((os.mkdir, 'not a regular file'),
                                  (os.mkfifo, 'not a regular file')):
                    os.unlink(directions_path())
                    make(directions_path())
                    expect('directions form', steps.first_issues(directions_path()), ignored(why))
                    if make is os.mkdir:
                        os.rmdir(directions_path())
                        write_directions('')
                if os.geteuid() != 0:
                    os.unlink(directions_path())
                    write_directions('Issues first: o/a#1\n')
                    os.chmod(directions_path(), 0)
                    expect('directions form', steps.first_issues(directions_path()),
                           ignored('cannot read: Permission denied'))

            def directed(text, world, **policy):
                """A pass over `world` with `text` in the directions file, or none when None."""
                if text is not None:
                    write_directions(text)
                r = seat_pass(world, **policy)
                r.briefs = [contents(brief_file(name)) for name in seated_in(r)]
                return r

            got = []
            for text in (None, 'Prose that names o/c#1 first.\n'):
                with scratch():
                    r = directed(text, World(*three))
                    got.append((seated_in(r), r.briefs, r.line))
            expect('directions absent', got[1], got[0])

            with scratch():
                r = directed('Issues first: o/c#1 o/b#1\n', World(*three))
                expect('directions order', seated_in(r), ['o/c', 'o/b', 'o/a'])
            with scratch():
                r = directed('Issues first: o/c#1\n', World(*three), seat_first=['o/b'])
                expect('directions after seat_first', seated_in(r), ['o/b', 'o/c', 'o/a'])
            with scratch():
                world = World(*three)
                world.repos['o/b']['red'] = {5: {}}
                r = directed('Issues first: o/c#1\n', world)
                expect('directions after main red', seated_in(r), ['o/b', 'o/c', 'o/a'])

            with scratch():
                remember(seats={'o/b': {'at': ago(minutes=5)}})
                world = World('o/a', 'o/b', 'o/d')
                world.add('o/c', ready=[])
                r = directed('Issues first: o/a#1 o/b#1 o/c#1 o/x#1\n', world, seat_skip=['o/a'])
                expect('directions lift nothing', seated_in(r), ['o/d'])
            with scratch():
                r = directed('Issues first: o/c#1 o/b#1\n', World(*three), seats_max=1)
                expect('directions lift nothing', seated_in(r), ['o/c'])

            def named(**repo):
                """The dry run and the brief over `o/r` with three ready issues."""
                got = []
                for dry in (True, False):
                    with scratch():
                        set_policy(slots=16)
                        write_directions('Issues first: O/R#3 o/a#1 o/r#2\n')
                        world = World().add('o/r', **{'ready': [1, 2, 3], **repo})
                        r = once(gh=Allowance(world=world), dry=dry)
                        got.append([line for line in r.lines if line.startswith('would seat')]
                                   if dry else contents(brief_file('o/r')))
                return got

            def ordered_brief(*numbers):
                return FIRST_ISSUES_BRIEF.format(
                    references=' '.join(f'o/r#{n}' for n in numbers))

            expect('directions name the issue', named(),
                   [['would seat o/r (o/r#3)'], brief_of('o/r') + ordered_brief(3, 2)])
            expect('directions name the issue', named(edges=[('o/x#9', 'o/r#3')])[0],
                   ['would seat o/r (o/r#2)'])
            expect('directions name the issue', named(red={5: {}})[1],
                   brief_of('o/r') + MAIN_RED_BRIEF.format(reference='o/r#5') + ordered_brief(3, 2))
            with scratch():
                r = directed('Issues first: o/x#1\n', World('o/r'))
                expect('directions name the issue', r.briefs, [brief_of('o/r')])

            why = ('directions-ignored (line 1 is not in the form '
                   '"Issues first: <owner>/<repo>#<N> ...")')
            with scratch():
                plain = seated_in(directed(None, World(*three)))
            with scratch():
                r = directed('Issues first: o/c#1 SECRET\n', World(*three))
                expect('directions ignored',
                       (r.code, seated_in(r), why in r.parts, 'SECRET' in r.out + r.err),
                       (0, plain, True, False))
            with scratch():
                write_directions('Issues first: o/c#1 SECRET\n')
                state_with(gate={'state': 'paused', 'since': ago(hours=1)})
                r = once()
                expect('directions ignored', (why in r.parts, r.parts[-1]), (True, 'paused'))
            with scratch():
                os.mkdir(directions_path())
                r = seat_pass(World(*three))
                expect('directions ignored',
                       (seated_in(r), 'directions-ignored (not a regular file)' in r.parts),
                       (plain, True))

            fenced = re.findall(r'^```\n(The directions file orders.*?\n)```$', contents(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'queue',
                             'SKILL.md')), re.MULTILINE | re.DOTALL)
            expect('directions brief is the skill\'s',
                   [block.replace('<issues>', '{references}') for block in fenced],
                   [FIRST_ISSUES_BRIEF])

            # -- the text for owner seats --

            def seat_path(name):
                return os.path.join(os.path.dirname(os.environ['AGENT_WORKFLOW_ORCHESTRATOR']),
                                    steps.SEAT_FOLDER, name)

            def write_seat(name, text):
                os.makedirs(os.path.dirname(seat_path(name)), exist_ok=True)
                with open(seat_path(name), 'wb') as f:
                    f.write(text if isinstance(text, bytes) else text.encode('utf-8'))

            def briefs_of(result):
                return [contents(brief_file(name)) for name in seated_in(result)]

            def with_text(repository, *texts):
                return brief_of(repository) + SEAT_TEXT_BRIEF + '\n\n'.join(texts) + '\n'

            def seat_parts(result):
                return said(result, 'seat-text', 'seat-text-ignored')

            two = ['o/a', 'o/b']

            got = []
            for folder_made in (False, True):
                with scratch():
                    if folder_made:
                        os.mkdir(seat_path(''))
                    r = seat_pass(World(*two))
                    got.append((briefs_of(r), r.line))
            expect('seat text absent',
                   (got[0][0], got[1], 'seat-text' in got[0][1]),
                   ([brief_of(name) for name in two], got[0], False))

            with scratch():
                write_seat('all.md', '\n  Ask first.\n\n')
                r = seat_pass(World(*two))
                expect('seat text all', (briefs_of(r), seat_parts(r)),
                       ([with_text(name, 'Ask first.') for name in two],
                        ['seat-text o/a all.md', 'seat-text o/b all.md']))

            with scratch():
                write_seat('o--a.md', 'Only here.\n')
                r = seat_pass(World(*two))
                expect('seat text one', (briefs_of(r), seat_parts(r)),
                       ([with_text('o/a', 'Only here.'), brief_of('o/b')],
                        ['seat-text o/a o--a.md']))

            with scratch():
                braced = 'All of {x} {repository}, 100% or %s.'
                write_seat('o--a.md', 'One.\n')
                write_seat('all.md', braced + '\n')
                write_directions('Issues first: o/a#1\n')
                world = World('o/a')
                world.repos['o/a']['red'] = {5: {}}
                r = seat_pass(world)
                expect('seat text both', (briefs_of(r), seat_parts(r)),
                       ([brief_of('o/a') + MAIN_RED_BRIEF.format(reference='o/a#5')
                         + FIRST_ISSUES_BRIEF.format(references='o/a#1') + SEAT_TEXT_BRIEF
                         + braced + '\n\nOne.\n'], ['seat-text o/a all.md o--a.md']))

            with scratch():
                write_seat('all.md', ' \n\t\n\n')
                r = seat_pass(World(*two))
                expect('seat text blank', (briefs_of(r), seat_parts(r)),
                       ([brief_of(name) for name in two], []))

            def refused_pass(make):
                """A pass over two repositories, where `make` makes `all.md`."""
                with scratch():
                    write_seat('o--a.md', 'One.\n')
                    make(seat_path('all.md'))
                    r = seat_pass(World(*two))
                    return (briefs_of(r), seat_parts(r), 'SECRET' in r.out + r.err)

            def refused(why):
                return ([with_text('o/a', 'One.'), brief_of('o/b')],
                        [f'seat-text-ignored all.md ({why})', 'seat-text o/a o--a.md'], False)

            def holding(data):
                return lambda _path: write_seat('all.md', data)

            def unreadable(path):
                write_seat('all.md', 'SECRET\n')
                os.chmod(path, 0)

            over = 'SECRET' + 'x' * (steps.SEAT_SIZE_MAX - 5)
            kinds = [(os.mkdir, 'not a regular file'), (os.mkfifo, 'not a regular file'),
                     (holding(b'SECRET\xff\n'), 'not UTF-8'),
                     (holding('SECRET\0\n'), 'holds a NUL character'),
                     (holding(over), 'over 16 KiB')]
            if os.geteuid() != 0:
                kinds.append((unreadable, 'cannot read: Permission denied'))
            for make, why in kinds:
                expect('seat text refused', refused_pass(make), refused(why))
            with scratch():
                exact = 'x' * steps.SEAT_SIZE_MAX
                write_seat('all.md', exact)
                r = seat_pass(World('o/a'))
                expect('seat text refused', (briefs_of(r), seat_parts(r)),
                       ([with_text('o/a', exact)], ['seat-text o/a all.md']))

            with scratch():
                write_seat('all.md', 'Ask first.\n')
                write_seat('o--a.md', b'\xff')
                set_policy(slots=16)
                r = once(gh=Allowance(world=World(*two)), dry=True)
                expect('seat text dry run',
                       (seat_parts(r), r.commands.calls,
                        os.path.exists(os.path.dirname(brief_file('o/a'))), read('pass.json'),
                        read('pass.log')),
                       (['seat-text-ignored o--a.md (not UTF-8)', 'seat-text o/a all.md',
                         'seat-text o/b all.md'], [], False, None, None))

            got = []
            for answer in (refuse('nope'),
                           lambda _argv: (0, 'orchestrator: queued 1 (slots)\n', '', False)):
                with scratch():
                    write_seat('all.md', 'Ask first.\n')
                    commands, gh = answering(answer)
                    r = once(commands, gh)
                    got.append((seated_in(r), seat_parts(r)))
            expect('seat text not started', got,
                   [(['o/a'], []), (['o/a'], ['seat-text o/a all.md'])])

            fenced = re.findall(r'^```\n(The executive\'s temporary directions.*?\n)```$', contents(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skills', 'queue',
                             'SKILL.md')), re.MULTILINE | re.DOTALL)
            expect('seat text is the skill\'s', fenced, [SEAT_TEXT_BRIEF[:-1]])

            # -- a red main --

            def red_pass(issue=None, seats=((60, 100),), tried=None, lane_row=None, queue=(),
                         policy=None, commands=None, pulls=None, **repo):
                """One pass over `o/r`, whose only issue is the main-red issue 5 unless `repo`
                says otherwise. `seats` are its idle seats as minutes ago of their end and start,
                or None for no start, and `tried` the minutes since the last attempt."""
                with scratch():
                    if tried is not None:
                        remember(seats={'o/r': {'at': ago(minutes=tried)}})
                    for name, (ended, started) in zip('12', seats):
                        seat_ran(name, 'o/r', minutes=ended, lane=False, started=started)
                    if queue:
                        state_with(queue=list(queue))
                    if lane_row is not None:
                        only_row(lane_row)
                    fields = {'ready': [], 'red': {5: issue or {}}, **repo}
                    world = World().add('o/r', **fields)
                    world.pulls = pulls or []
                    set_policy(slots=16, **(policy or {}))
                    r = once(commands, Allowance(world=world))
                    r.brief = contents(brief_file('o/r'))
                    return r

            def red_seats(**fields):
                return seated_in(red_pass(**fields))

            resting, seated = [], ['o/r']

            r, without = red_pass(), red_pass(red={})
            expect('pass main red lifts a rest',
                   (seated_in(r), seated_in(without), 'resting 1' in without.parts),
                   (seated, resting, True))

            def checked_red(**fields):
                with scratch():
                    remember(checked={'o/r': {'at': ago(minutes=5),
                                              'activity': '2026-11-30T00:00:00Z -'}})
                    world = World().add('o/r', ready=[], **fields)
                    return seat_pass(world)

            r, without = checked_red(red={5: {}}), checked_red()
            expect('pass main red over nothing-new',
                   (seated_in(r), seated_in(without), 'nothing-new 1' in without.parts),
                   (seated, resting, True))

            with scratch():
                world = World(*three)
                world.repos['o/c']['red'] = {5: {}}
                expect('pass main red comes first',
                       seated_in(seat_pass(world, seat_first=['o/a'])), ['o/c', 'o/a', 'o/b'])

            r = red_pass()
            expect('pass main red is named', (r.brief, 'main-red o/r#5' in r.parts),
                   (brief_of('o/r') + MAIN_RED_BRIEF.format(reference='o/r#5'), True))

            after_seat = [red_seats(seats=((minutes, 35),))
                          for minutes in (REST_MINUTES - 1, REST_MINUTES)]
            after_attempt = [red_seats(tried=minutes)
                             for minutes in (REST_MINUTES - 1, REST_MINUTES)]
            expect('pass main red rests after its seat',
                   (after_seat, after_attempt,
                    red_seats(issue={'at': ago(minutes=3)}, tried=5),
                    red_seats(seats=((5, 50),))),
                   ([resting, seated], [resting, seated], seated, seated))

            expect('pass main red seats twice',
                   [red_seats(seats=seats) for seats in (
                       ((REST_MINUTES, 35), (31, 38)), ((REST_MINUTES, 35), (31, 50)),
                       ((REST_MINUTES, 35), (31, None)), ((5, None),))],
                   [resting, seated, resting, resting])

            expect('pass main red with a lane',
                   (red_seats(lane_row=dict(row('p'), lane='O/R#5')),
                    red_seats(queue=[queued_entry('p', 'O/R#5')], commands=Commands(
                        {('drain',): lambda _a: (0, 'orchestrator: queued 1 (slots)\n')})),
                    red_seats(lane_row=dict(row('p', gone.pid), lane='O/R#5'))),
                   (resting, resting, seated))

            expect('pass main red by a stranger',
                   [red_seats(issue={'author': author}) for author in (
                       {'__typename': 'User', 'login': 'outsider'},
                       {'__typename': 'Bot', 'login': 'm'}, None,
                       {'__typename': 'Bot', 'login': 'filer'})],
                   [resting, resting, resting, seated])

            expect('pass main red needs the label', red_seats(issue={'labels': []}), resting)

            expect('pass main red respects a Not before line',
                   [red_seats(issue={'body': body}) for body in (
                       'Not before: 2026-12-02; next weekly run',
                       'Not before: no date; next weekly run',
                       'Not before: 2026-12-01; next weekly run')],
                   [resting, resting, seated])

            holding = shipped.settings['labels']['holds']
            expect('pass main red held',
                   [red_seats(issue={'labels': ['main-red', label]}) for label in holding]
                   + [red_seats(issue={'assigned': 1}),
                      red_seats(issue={'labels': ['main-red', 'security']},
                                policy={'claude_seniors': 1}),
                      red_seats(issue={'labels': ['main-red', 'security']})],
                   [resting] * (len(holding) + 1) + [seated, seated])

            expect('pass main red already has a pull request',
                   red_seats(closers={5: ['OPEN']}), resting)

            expect('pass main red at the cap',
                   [red_seats(policy={'unfinished_limit': 1, **exempt}, pulls=[lane_pull()])
                    for exempt in ({}, {'unfinished_exempt': ['o/r#5']})],
                   [resting, seated])

            with scratch():
                seat_ran('1', 'o/a', minutes=60, lane=False, started=100)
                world = World('o/b')
                world.add('o/a', ready=[], red={5: {}}, closers={5: None})
                r = seat_pass(world)
                expect('pass main red unread',
                       (seated_in(r), 'resting 1' in r.parts,
                        [part for part in r.parts
                         if part.startswith('main-red-unread 1 (o/a#5 ')] != []),
                       (['o/b'], True, True))

            fenced = re.findall(r'^```\n(The one exception is.*?\n)```$', contents(skill),
                                re.MULTILINE | re.DOTALL)
            expect('pass main red brief is the skill\'s',
                   [block.replace('<owner>/<repo>#<N>', '{reference}') for block in fenced],
                   [MAIN_RED_BRIEF])

            # -- issues that only merged parts hold --

            def part(number=9, issue='o/r#1', state='MERGED', repo='nifeos/r', merged=None):
                """A lane pull request `repo#number` that says it is part of `issue`; the default
                is in a trusted organization."""
                when = (merged or ago(hours=30)) if state == 'MERGED' else None
                return {'number': number, 'state': state, 'headRefName': 'lane/x',
                        'body': f'**Lane:** `lane/x`\n\nPart of {issue}', 'mergedAt': when,
                        'repository': {'nameWithOwner': repo}}

            def parted(**fields):
                """A world of `o/r`, whose issue 1 one merged part holds unless `fields` says
                otherwise."""
                return World().add('o/r', **{'parts': {1: [part()]}, **fields})

            def kept_entry(seated=None, merged=None):
                return {'merged': merged or ago(hours=30), 'seated': seated}

            def entry_of(reference='o/r#1'):
                return memory()['remainders'].get(reference)

            def seated_at(reference='o/r#1'):
                """`seated` of the entry, so that a case without one fails and does not stop the
                run."""
                return (entry_of(reference) or {}).get('seated', 'no entry')

            def remainder_brief(*lines, repository='o/r'):
                return brief_of(repository) + REMAINDER_BRIEF.format(issues='\n'.join(lines))

            def at_time(world, at=now, commands=None, dry=False, **policy):
                if at != now:
                    # a later pass: the provider answered and a sweep ran just before it, so that
                    # neither holds back the seat
                    before = int((now - at).total_seconds() // 60) + 10
                    ran('8', minutes=before)
                    launch_row('ses_' + 'v' * 26, before)
                set_policy(slots=16, **policy)
                return once(commands, Allowance(world=world), dry=dry, at=at)

            with scratch():
                r = at_time(parted())
                expect('remainder: only a merged part',
                       (seated_in(r), contents(brief_file('o/r')), entry_of()),
                       (['o/r'], remainder_brief('o/r#1 (nifeos/r#9)'), kept_entry(stamp(now))))

            for label, fields in (
                    ('a merged part and an open one',
                     {'parts': {1: [part(), part(10, state='OPEN')]}}),
                    ('an open one alone', {'parts': {1: [part(state='OPEN')]}}),
                    ('a closing pull request', {'closers': {1: ['MERGED']}})):
                with scratch():
                    remember(remainders={'o/r#1': kept_entry()})
                    r = at_time(parted(**fields))
                    expect(f'remainder: {label}', (seated_in(r), memory()['remainders']), ([], {}))

            with scratch():
                r = at_time(parted(parts={1: [part(repo='stranger/x', issue='o/r#1')]}))
                expect('remainder: another organization',
                       (seated_in(r), memory()['remainders']), ([], {}))

            for label, fields in (('an edge of the graph into it', {'edges': [('o/x#9', 'o/r#1')]}),
                                  ('an open native blocker', {'native': {1: ['OPEN']}}),
                                  ('the cleanup issue',
                                   {'fields': {1: {'title': shipped.triage.CLEANUP_TITLE}}}),
                                  ('an untrusted author', {'untrusted': (1,)})):
                with scratch():
                    expect(f'remainder: {label}', seated_in(at_time(parted(**fields))), [])

            with scratch():
                world = parted(ready=[1, 2])
                dry = at_time(world, dry=True)
                r = at_time(world)
                expect('remainder: a startable issue with a higher number',
                       (dry.lines[:-1], seated_in(r), contents(brief_file('o/r'))),
                       (['would seat o/r (o/r#2)'], ['o/r'], brief_of('o/r')))

            with scratch():
                r = at_time(parted(ready=[1, 2], parts={1: [part()], 2: [
                    part(10, issue='o/r#2'), part(11, issue='o/r#2')]}))
                expect('remainder: two remainders',
                       (seated_in(r), contents(brief_file('o/r')),
                        [seated_at(f'o/r#{n}') for n in (1, 2)]),
                       (['o/r'],
                        remainder_brief('o/r#1 (nifeos/r#9)', 'o/r#2 (nifeos/r#10 nifeos/r#11)'),
                        [stamp(now)] * 2))

            with scratch():
                r = at_time(parted(asks=['o/r#4 owner https://x'], held=1), dry=True)
                expect('remainder: before an ask', r.lines[:-1],
                       ['remainder o/r#1 nifeos/r#9', 'would seat o/r (o/r#1)'])

            def after_seat(change=lambda world: None, at=later(200), **fields):
                """A pass that seats an owner for the remainder, `change` to the world, and the
                seats of a pass at `at`."""
                with scratch():
                    world = parted(**fields)
                    first = seated_in(at_time(world))
                    change(world)
                    return first, seated_in(at_time(world, at=at))

            old = {'fields': {1: {'created': '2026-11-01T00:00:00Z'}},
                   'parts': {1: [part(merged='2026-11-02T00:00:00Z')]}}
            expect('remainder: seated, nothing changed',
                   [after_seat(at=later(minutes), **old)
                    for minutes in (7 * 24 * 60 - 60, 7 * 24 * 60)],
                   [(['o/r'], []), (['o/r'], ['o/r'])])

            def newer_merge(world):
                world.repos['o/r']['parts'][1].append(part(10, merged=ago(minutes=-10)))

            def closed_blocker(world):
                world.repos['o/r']['fields'] = {1: {'blockers': [ago(minutes=-10)]}}

            def hold_off(world):
                world.repos['o/r']['fields'] = {1: {'events': [
                    ('UnlabeledEvent', ago(minutes=-10),
                     shipped.settings['labels']['holds'][0])]}}

            for label, change in (('a newer merge', newer_merge),
                                  ('a blocker that opened and closed', closed_blocker),
                                  ('a hold that came off', hold_off)):
                expect(f'remainder: seated, then {label}', after_seat(change),
                       (['o/r'], ['o/r']))

            with scratch():
                remember(remainders={'o/a#1': kept_entry(ago(hours=1))})
                world = World()
                world.add('o/a', parts={1: [part(issue='o/a#1')]}, held=1,
                          asks=['o/a#4 owner https://x'], fields={1: {'priority': 'High'}})
                world.add('o/b', fields={1: {'priority': 'Medium'}})
                r = at_time(world)
                expect('remainder: seated and not due',
                       (seated_in(r), said(r, 'waited')),
                       (['o/b', 'o/a'], ['waited o/b#1 2160m']))

            with scratch():
                world = parted()
                first = seated_in(at_time(world))
                world.repos['o/r']['edges'] = [('o/x#9', 'o/r#1')]
                blocked = seated_in(at_time(world, at=later(200))), entry_of()
                world.repos['o/r']['edges'] = []
                expect('remainder: seated, then an edge of the graph into it',
                       (first, blocked, seated_in(at_time(world, at=later(400)))),
                       (['o/r'], ([], None), ['o/r']))

            got = []
            for code in (1, 0):
                with scratch():
                    world = parted()
                    first = seated_in(at_time(world))
                    seat_ran('1', 'o/r', minutes=-10, code=code, lane=False, started=-1)
                    got.append((first, seated_in(at_time(world, at=later(200)))))
            expect('remainder: its seat ended with exit 1, with exit 0', got,
                   [(['o/r'], ['o/r']), (['o/r'], [])])

            got = []
            for entries in ({}, {'o/a#1': kept_entry(merged=ago(hours=1))}):
                with scratch():
                    remember(remainders=entries)
                    world = World()
                    world.add('o/a', fields={1: {'created': '2026-11-28T00:00:00Z'}},
                              parts={1: [part(issue='o/a#1', merged=ago(hours=1))]
                                     if entries else []})
                    world.add('o/b', fields={1: {'created': '2026-11-29T00:00:00Z'}})
                    got.append(seated_in(at_time(world)))
            expect('remainder: its place is that of the newer merge', got,
                   [['o/a', 'o/b'], ['o/b', 'o/a']])

            got = []
            for label, answer in (
                    ('queued', (0, 'orchestrator: queued 1 (slots)\n', '', False)),
                    ('fails', (1, '', PREFIX + 'nope\n', False)),
                    ('times out', (-2, '', '', True))):
                with scratch():
                    commands = Commands({('start', detached): lambda _argv, said=answer: said})
                    at_time(parted(), commands=commands)
                    got.append((label, seated_at()))
            expect('remainder: the start is queued', got[:1], [('queued', stamp(now))])
            expect('remainder: the start fails', got[1:], [('fails', None), ('times out', None)])

            with scratch():
                before = kept_entry(merged=ago(hours=40))
                remember(remainders={'o/r#1': before})
                world = parted()
                world.pulls = [lane_pull()]
                r = at_time(world, unfinished_limit=1)
                expect('remainder: the cap refuses its lane', (seated_in(r), entry_of()),
                       ([], before))

            with scratch():
                remember(remainders={'o/r#1': kept_entry()})
                r = at_time(parted(red={5: {}}))
                expect('remainder: a due main-red issue',
                       (seated_in(r), contents(brief_file('o/r')), entry_of()),
                       (['o/r'],
                        brief_of('o/r') + MAIN_RED_BRIEF.format(reference='o/r#5'),
                        kept_entry()))

            with scratch():
                remember(remainders={'o/r#1': kept_entry()})
                before = read('pass.json')
                r = at_time(parted(), dry=True)
                expect('remainder: a dry run', (r.lines[:-1], read('pass.json') == before),
                       (['remainder o/r#1 nifeos/r#9', 'would seat o/r (o/r#1)'], True))

            got = []
            damaged = ([], {'o/r#1': []}, {'o/r#1': {'seated': None}},
                       {'o/r#1': {'merged': 'x', 'seated': None}},
                       {'o/r#1': {'merged': ago(hours=1)}},
                       {'o/r#1': kept_entry('x')})
            for entries in damaged:
                with scratch():
                    remember(remainders=entries)
                    before = read('pass.json')
                    r = at_time(parted())
                    got.append((r.code, seated_in(r),
                                'cannot parse: not the record of a pass' in r.err,
                                read('pass.json') == before))
            expect('remainder: a pass.json with a malformed entry', got,
                   [(1, [], True, True)] * len(damaged))

            got = []
            for fields in ({'parts': {1: None}}, {'closers': {1: None}}):
                with scratch():
                    r = at_time(parted(**fields))
                    got.append((seated_in(r), sorted(memory()['seats']),
                                r.parts[-1].startswith('github-failed o/r ')))
            expect('remainder: the read of the refusals fails', got, [([], ['o/r'], True)] * 2)

            fenced = re.findall(r'^```\n(Only merged pull requests hold.*?\n)```$', contents(skill),
                                re.MULTILINE | re.DOTALL)
            expect('remainder brief is the skill\'s',
                   [block.replace('<issues>', '{issues}') for block in fenced],
                   [REMAINDER_BRIEF])

            def parsed(change):
                world = World().add('o/r', red={5: {'author': None}})
                query = probe_query(['o/r'], ('triaged',), ('needs-bench',))
                answer = json.loads(Allowance(world=world).probe(query))
                change(answer['data']['r0']['red'])
                try:
                    parse_probe(json.dumps(answer), ['o/r'], shipped.settings['labels'], (),
                                shipped.triage)
                except ReadFailed:
                    return 'failed'
                return 'read'

            def node(**fields):
                return lambda red: red['nodes'][0].update(fields)

            expect('pass main red malformed',
                   [parsed(change) for change in (
                       lambda red: None, node(number='5'), node(createdAt='today'),
                       node(assignees={'totalCount': None}), lambda red: red.update(nodes={}),
                       node(labels={'nodes': {}}))],
                   ['read'] + ['failed'] * 5)

            def ready_parsed(change):
                world = World('o/r')
                query = probe_query(['o/r'], ('triaged',), ('needs-bench',))
                answer = json.loads(Allowance(world=world).probe(query))
                change(answer['data']['r0']['ready'])
                try:
                    parse_probe(json.dumps(answer), ['o/r'], shipped.settings['labels'], (),
                                shipped.triage)
                except ReadFailed:
                    return 'failed'
                return 'read'

            def of_node(**fields):
                return lambda ready: ready['nodes'][0].update(fields)

            def blocker(state, closed):
                return of_node(blockedBy={'nodes': [{'state': state, 'closedAt': closed}]})

            def event(kind, at):
                return of_node(timelineItems={'nodes': [
                    {'__typename': kind, 'createdAt': at, 'label': {'name': 'triaged'}}]})

            expect('pass ready malformed',
                   [ready_parsed(change) for change in (
                       lambda ready: None, blocker('MERGED', None),
                       event('ClosedEvent', ago(days=1)), event('LabeledEvent', None),
                       blocker('CLOSED', None), of_node(assignees={'totalCount': None}),
                       lambda ready: ready.update(nodes={}), of_node(number='1'),
                       of_node(body=1), of_node(issueFieldValues={'nodes': {}}),
                       lambda ready: ready.pop('pageInfo'),
                       lambda ready: ready.update(
                           pageInfo={'hasNextPage': True, 'endCursor': None}))],
                   ['read'] + ['failed'] * 11)

            with scratch():
                remember(holds={'since': ago(days=1), 'repositories': {}},
                         seats={'o/a': {'at': ago(hours=5)}})
                seat_ran('1', 'o/a', minutes=200, code=1)
                seat_ran('2', 'o/a', minutes=150, code=1)
                world = World('o/b')
                world.add('o/a', asks=['o/a#4 owner https://x'], held=1)
                r = seat_pass(world, seat_skip=['O/A'], seat_first=['o/a'])
                expect('seat skip',
                       (seated_in(r), said(r, *seating), world.read_issues,
                        [call for call in r.gh.calls
                         if any('o/a' in word or 'name:"a"' in word for word in call)],
                        sorted(memory()['seats'])),
                       (['o/b'], ['seat-skip 1 (o/a)'], ['o/b'], [], ['o/a', 'o/b']))
            with scratch():
                world = World('o/a')
                r = seat_pass(world, seat_skip=['o/a'])
                expect('seat skip',
                       (said(r, *seating), [call[:2] for call in r.gh.calls], world.lease_reads),
                       (['seat-skip 1 (o/a)'], [('api', 'rate_limit'), ('search', 'issues')], 0))

            def live_seats(rows=(), arrange=lambda world: None, names=three, **policy):
                """A pass beside the live `rows`: the seats, the parts and the full checks."""
                with scratch():
                    state_with()
                    for session, owner, pid in rows:
                        add_row(session, owner, pid)
                    world = World(*names)
                    arrange(world)
                    r = seat_pass(world, **policy)
                    return seated_in(r), said(r, *seating), world.read_issues

            other = (sid('1'), seat_owner('o/x'), None)
            expect('seats max', live_seats([other], seats_max=2),
                   (['o/a'], ['seats-max 2 (o/b o/c)'], ['o/a']))

            def dead_and_lane(world):
                ran('2', status='running', ended=None, summary=None, exit=None,
                    seat_session=sid('1'))

            expect('seats max',
                   live_seats([(sid('1'), seat_owner('o/x'), gone.pid),
                               (sid('2'), 'opencode@h/x', None)], dead_and_lane,
                              seats_max=1),
                   (['o/a'], ['seats-max 2 (o/b o/c)'], ['o/a']))

            def only_an_ask(world):
                world.add('o/r', ready=[], held=1, asks=['o/r#4 owner https://x'])

            expect('seats max', live_seats([other], only_an_ask, names=(), seats_max=1),
                   ([], ['seats-max 1 (o/r)'], []))
            expect('seats max', live_seats(seats_max=0),
                   ([], ['seats-max 3 (o/a o/b o/c)'], []))
            expect('seats max', live_seats([other]), (three, [], three))

            def seat_appears(world):
                world.hooks['o/a'] = lambda: only_row(row(seat_owner('o/x')))

            expect('seats max', live_seats(arrange=seat_appears, names=('o/a',), seats_max=1),
                   ([], ['seats-max 1 (o/a)'], ['o/a']))
            with scratch():
                state_with(queue=[queued_entry(seat_owner('o/x'))])
                add_row(sid('1'), seat_owner('o/x'))
                r = seat_pass(World(*three), seats_max=2)
                expect('seats max',
                       (seated_in(r), said(r, *seating),
                        [part.split(' (')[0] for part in said(r, 'queue-waits')]),
                       ([], ['seats-max 3 (o/a o/b o/c)'], ['queue-waits 1']))

            def capped_world():
                world = full()
                world.add('o/a')
                world.add('o/b', ready=[], held=1, asks=['o/b#4 owner https://x'])
                world.add('o/c', held=1, asks=['o/c#4 owner https://x'])
                return world

            with scratch():
                world = capped_world()
                r = seat_pass(world, unfinished_limit=1)
                expect('seat at the cap', (seated_in(r), said(r, *seating), world.graphs),
                       (['o/c', 'o/b'], ['unfinished 1/1', 'cap 1 (o/a)'], []))
            with scratch(swept=120):
                state_with(reviews=[waiting_review(1)])
                hand_off(a)
                r = seat_pass(capped_world(), unfinished_limit=1)
                expect('seat at the cap', ([call[2] for call in r.commands.calls], seated_in(r)),
                       (['next', 'junior-start', 'start', 'start', 'start'], ['o/c', 'o/b']))

            with scratch():
                world = full('o/a', pulls=[lane_pull(1, author='outsider'),
                                           lane_pull(2, 'needs-architect'),
                                           lane_pull(3, body='no owner line')])
                r = seat_pass(world, unfinished_limit=1)
                expect('seat under the cap',
                       (seated_in(r), said(r, *seating), len(r.gh.counts())), (['o/a'], [], 1))

            with scratch():
                world = full('o/a')
                world.add('o/b', ready=[], held=1, asks=['o/b#4 owner https://x'])
                world.search_fails = True
                r = seat_pass(world, unfinished_limit=1)
                expect('seat cap unread', (r.code, seated_in(r), said(r, *seating)),
                       (0, ['o/b'], ['unfinished unread/1 (gh: no)', 'cap 1 (o/a)']))
            with scratch():
                world = full('o/a')
                world.trust_fails = True
                r = seat_pass(world, unfinished_limit=1)
                expect('seat cap unread', (r.code, seated_in(r), said(r, *seating)),
                       (0, [], ['unfinished unread/1 (trust refused)', 'cap 1 (o/a)']))

            with scratch():
                r = seat_pass(full('o/r'), unfinished_limit=1, unfinished_exempt=['O/R'])
                expect('seat cap exempt', (seated_in(r), r.gh.counts()), (one, []))
            with scratch():
                world = full()
                world.add('o/r', ready=[1, 2])
                set_policy(slots=16, unfinished_limit=1, unfinished_exempt=['o/r#2'])
                r = once(gh=Allowance(world=world), dry=True)
                expect('seat cap exempt', r.lines[0], 'would seat o/r (o/r#2)')

            def at_the_cap(fields=None, pull_body='**Lane:** x\n'):
                with scratch():
                    world = full(pulls=[lane_pull(body=pull_body)])
                    world.add('o/r', fields={1: fields or {}})
                    return seated_in(seat_pass(world, unfinished_limit=1))

            def defect(author):
                return {'labels': ['escaped-defect'], 'body': 'Severity: high', 'author': author}

            expect('seat cap exceptions',
                   [at_the_cap(defect('m')),
                    at_the_cap(pull_body='**Lane:** x\nBlocked-by: o/r#1\n'),
                    at_the_cap(defect('outsider'))],
                   [one, one, []])

            with scratch():
                world = full('o/r')
                set_policy(slots=16, unfinished_limit=1)
                gh = Allowance(world=world)
                first = once(gh=gh)
                kept = memory()['checked']
                again = once(gh=gh, at=later(5))
                reads = len(world.read_issues)
                world.pulls = []
                lifted = once(gh=gh, at=later(10))
                expect('seat cap memory',
                       (said(first, *seating), kept, said(again, *seating), reads,
                        seated_in(lifted)),
                       (['unfinished 1/1', 'cap 1 (o/r)'],
                        {'o/r': {'at': stamp(now), 'activity': '2026-11-30T00:00:00Z -',
                                 'cap': True}},
                        ['unfinished 1/1', 'cap 1 (o/r)'], 1, one))

            def checked_at(minutes, **fields):
                """What `pass.json` keeps of a check that the cap cut short `minutes` ago."""
                return {'o/r': {'at': ago(minutes=minutes),
                                'activity': '2026-11-30T00:00:00Z -', 'cap': True, **fields}}

            got = []
            for minutes in (RECHECK_MINUTES - 1, RECHECK_MINUTES):
                with scratch():
                    remember(checked=checked_at(minutes))
                    world = full('o/r')
                    r = seat_pass(world, unfinished_limit=1)
                    got.append((world.read_issues, said(r, 'cap')))
            expect('seat cap memory', got, [([], ['cap 1 (o/r)']), (one, ['cap 1 (o/r)'])])
            with scratch():
                remember(checked=checked_at(5, cap='yes'))
                r = seat_pass(full('o/r'), unfinished_limit=1)
                expect('seat cap memory',
                       (r.code, r.commands.calls,
                        'cannot parse: not the record of a pass' in r.err), (1, [], True))

            def cap_rest(minutes=11, code=0, lane=False, recorded=True, count='under'):
                """A pass `minutes` after a seat of `o/r` that the cap may have stopped: the seats,
                whether it rested and the searches for the unfinished pull requests."""
                with scratch():
                    remember(seats={'o/r': {'at': ago(minutes=minutes)}},
                             capped_seats={sid('1'): ago(minutes=11)} if recorded else {})
                    seat_ran('1', 'o/r', 11, code=code, lane=lane)
                    world = full(pulls=[] if count == 'under' else None)
                    if count == 'under':
                        world.add('o/r')
                    else:
                        world.add('o/r', ready=[], held=1, asks=['o/r#4 owner https://x'])
                        world.search_fails = count == 'unread'
                    r = seat_pass(world, unfinished_limit=1)
                    return seated_in(r), 'resting 1' in r.parts, len(r.gh.counts())

            rested = ([], True)
            expect('cap rest', cap_rest()[:2], (one, False))
            expect('cap rest',
                   [cap_rest(count='full')[:2], cap_rest(count='unread')[:2],
                    cap_rest(recorded=False)[:2], cap_rest(code=1)[:2], cap_rest(lane=True)[:2]],
                   [rested] * 5)
            expect('cap rest', cap_rest(minutes=9), ([], True, 0))
            with scratch():
                remember(seats={'o/r': {'at': ago(minutes=121)}},
                         capped_seats={sid('1'): ago(minutes=119)})
                seat_ran('1', 'o/r', 121, lane=False)
                world = full()
                world.add('o/r', ready=[], held=1, asks=['o/r#4 owner https://x'])
                r = seat_pass(world, unfinished_limit=1)
                expect('cap rest', (seated_in(r), 'resting 1' in r.parts), (one, False))

            def cap_rest_once(code=0, lane=False):
                """A pass with two recorded seats of `o/r`; `code` and `lane` are the older's."""
                with scratch():
                    remember(seats={'o/r': {'at': ago(minutes=11)}},
                             capped_seats={sid('1'): ago(minutes=11), sid('2'): ago(minutes=40)})
                    seat_ran('1', 'o/r', 11, lane=False)
                    seat_ran('2', 'o/r', 40, code=code, lane=lane)
                    r = seat_pass(full('o/r', pulls=[]), unfinished_limit=1)
                    return seated_in(r), 'resting 1' in r.parts

            expect('cap rest once',
                   [cap_rest_once(), cap_rest_once(lane=True), cap_rest_once(code=1)],
                   [([], True), (one, False), (one, False)])

            def keep_count(count, minutes=20):
                junior.write_launchable(junior.unfinished_path(module),
                                        {'count': count, 'read': ago(minutes=minutes)})

            def capped_keys():
                return sorted(memory().get('capped_seats', {}))

            def seat_row(name, owner=None, pid=None, started=30):
                return dict(row(owner or seat_owner('o/x'), pid), session=sid(name),
                            started=started if isinstance(started, str)
                            else ago(minutes=started))

            def seat_ended(name, minutes, started=30):
                ran(name, minutes=minutes, agent='repo-owner', repository='o/x',
                    started=started if isinstance(started, str) else ago(minutes=started))

            def seats_on_host():
                state_with()
                state = module.snapshot()
                state['rows'] = [seat_row('1'), seat_row('5', owner='opencode@h/x'),
                                 seat_row('6', pid=gone.pid)]
                module.save_state(module.default_state_path(), state)
                seat_ended('2', 9)
                seat_ended('3', 11)
                seat_ended('4', 5, started=15)
                seat_ended('7', 5, started='x')

            with scratch():
                set_policy(slots=16, unfinished_limit=1)
                seats_on_host()
                keep_count(1)
                r = once()
                expect('capped seats are recorded',
                       (r.code, capped_keys(), memory()['capped_seats'].get(sid('1'))),
                       (0, [sid('1'), sid('2')], stamp(now)))

            got = []
            for count, dry in ((0, False), (None, False), (1, True)):
                with scratch():
                    set_policy(slots=16, unfinished_limit=1)
                    seats_on_host()
                    if count is not None:
                        keep_count(count)
                    remember()
                    before = read('pass.json')
                    r = once(dry=dry)
                    got.append((r.code, capped_keys(), read('pass.json') == before if dry else None))
            expect('capped seats are recorded', got,
                   [(0, [], None), (0, [], None), (0, [], True)])

            got = []
            moved = (0, f'moved {"1" * 40} to {"2" * 40}\n', '', False)
            for end in ('slots-full', 'paused', 'checkout-moved'):
                with scratch():
                    set_policy(slots=1, unfinished_limit=1)
                    state_with()
                    only_row(seat_row('1'))
                    if end == 'paused':
                        state = module.snapshot()
                        state['gate'] = {'state': 'paused', 'since': ago(hours=1)}
                        module.save_state(module.default_state_path(), state)
                    keep_count(1)
                    answers = {('move',): lambda _a: moved} if end == 'checkout-moved' else {}
                    r = once(Commands(answers))
                    got.append((r.parts[-1].split(' ')[0], capped_keys()))
            expect('capped seats are recorded', got,
                   [(end, [sid('1')]) for end in ('slots-full', 'paused', 'checkout-moved')])

            with scratch():
                remember(capped_seats={sid('1'): ago(minutes=119), sid('2'): ago(minutes=120)})
                once()
                expect('capped seats are recorded', capped_keys(), [sid('1')])

            with scratch():
                remember(checked={'o/b': checked_at(5)['o/r']})
                set_policy(slots=16, seat_skip=['o/a'], seats_max=0, unfinished_limit=1)
                before = read('pass.json')
                r = once(gh=Allowance(world=full(*three)), dry=True)
                expect('seat values dry run',
                       (r.skips(), r.commands.calls, read('pass.json') == before,
                        read('pass.log'), os.path.exists(os.path.dirname(brief_file('o/c')))),
                       (['skip o/a seat-skip', 'skip o/b cap', 'skip o/c seats-max'], [], True,
                        None, False))
            with scratch():
                set_policy(slots=16, unfinished_limit=1)
                r = once(gh=Allowance(world=full('o/r')), dry=True)
                expect('seat values dry run',
                       (r.skips(), r.commands.calls, read('pass.json')),
                       (['skip o/r cap'], [], None))

            # -- the second round: untriaged issues --

            complete = ('Customer: a\nDriver: b\nScope: c\nAcceptance: d\n'
                        'Dependencies: none\nPriority: low')

            def inbox(issues, name='o/a', **fields):
                """A world in which `name` has the untriaged `issues` and no ready one."""
                return World().add(name, ready=[], untriaged=issues, **fields)

            def asked_of(author):
                return [{'author': {'login': author}, 'body': 'Triage: missing Driver.'}]

            def second_round(world, **policy):
                """One pass over `world`: the seats, and the words for the repositories."""
                with scratch():
                    r = seat_pass(world, **policy)
                    return seated_in(r), said(r, 'no-work', *seating)

            expect('pass untriaged issues seat',
                   [second_round(inbox({1: {}}))[0],
                    second_round(inbox({1: {'body': complete}, 2: {}}))[0]], [['o/a']] * 2)
            expect('pass held issues alone seat nobody',
                   second_round(World().add('o/a', ready=[], held=1)), ([], ['no-work 1']))
            world = World().add('o/a', ready=[])
            expect('pass only the ledger open', (second_round(world), world.read_issues),
                   (([], ['no-work 1']), []))
            expect('pass issue waiting on its author',
                   second_round(inbox({1: {'comments': asked_of('m')}})), ([], ['no-work 1']))
            expect('pass comment of an untrusted author',
                   second_round(inbox({1: {'comments': asked_of('outsider')}}))[0], ['o/a'])
            expect('pass waiting issue once complete',
                   second_round(inbox({1: {'body': complete, 'comments': asked_of('m')}}))[0],
                   ['o/a'])
            expect('pass held incomplete issue',
                   second_round(inbox({1: {'labels': ['needs-bench']}})), ([], ['no-work 1']))

            def inbox_and_ready():
                """`o/a` untriaged and never tried, `o/b` ready and tried longest ago."""
                remember(seats={'o/b': {'at': ago(hours=5)}})
                return inbox({1: {}}).add('o/b')

            with scratch():
                set_policy(slots=2)
                r = once(gh=Allowance(world=inbox_and_ready()))
                expect('pass ready work first, slots for one', seated_in(r), ['o/b'])
            with scratch():
                r = seat_pass(inbox_and_ready())
                expect('pass ready work first, slots for both', seated_in(r), ['o/b', 'o/a'])
            expect('pass ready work first, seat_first',
                   second_round(inbox({1: {}}).add('o/b'), seat_first=['o/a'])[0],
                   ['o/b', 'o/a'])

            world = World().add('o/a', edges=[('o/x#9', 'o/a#1')], untriaged={2: {}})
            expect('pass blocked and untriaged issues',
                   (second_round(world)[0], world.read_issues), (['o/a'], ['o/a']))

            def full_inbox(issues):
                world = full()
                world.add('o/a', ready=[], untriaged=issues)
                return world

            with scratch():
                r = seat_pass(full_inbox({1: {}}), unfinished_limit=1)
                expect('pass untriaged at the cap',
                       (seated_in(r), said(r, *seating), memory()['checked']),
                       ([], ['unfinished 1/1', 'cap 1 (o/a)'],
                        {'o/a': {'at': stamp(now), 'activity': '2026-11-30T00:00:00Z -',
                                 'cap': True}}))
            expect('pass untriaged escaped defect at the cap',
                   second_round(full_inbox({1: defect('m')}), unfinished_limit=1)[0], ['o/a'])

            def pass_at(world, minute, commands=None, **policy):
                """A pass `minute` minutes after `now` in the state of `scratch`, the provider
                just heard from and no sweep due."""
                set_policy(slots=16, **policy)
                ran('9', minutes=10 - minute)
                kept = memory()
                kept['sweep'] = {'at': stamp(later(minute))}
                remember(**kept)
                return once(commands, Allowance(world=world), at=later(minute))

            def outcome(result):
                return seated_in(result), said(result, 'untriaged-rests')

            seated, rests_now = (['o/a'], []), ([], ['untriaged-rests 1 (o/a)'])
            # past the rest of a repository that was tried
            turn = REST_MINUTES + 1

            def two_seats(world):
                """The two passes that seat `o/a`."""
                return [outcome(pass_at(world, minute)) for minute in (0, turn)]

            with scratch():
                world = inbox({1: {}})
                first = two_seats(world)
                third = pass_at(world, 2 * turn)
                expect('pass two seats then rests',
                       (first, outcome(third), said(third, 'no-work'),
                        memory()['untriaged']['o/a']['seats'],
                        memory()['untriaged']['o/a']['at'], 'o/a' in memory()['checked']),
                       ([seated] * 2, rests_now, [], 2, stamp(later(turn)), True))

            with scratch():
                world = inbox({1: {}, 2: {}})
                two_seats(world)
                world.repos['o/a']['untriaged'][2] = {'body': 'more'}
                r = pass_at(world, 2 * turn)
                expect('pass changed issue seats again',
                       (outcome(r), memory()['untriaged']['o/a']['seats']), (seated, 1))

            with scratch():
                world = inbox({1: {}})
                two_seats(world)
                day = turn + UNTRIAGED_HOURS * 60
                early = pass_at(world, day - 1)
                # past the hour for which the check that found no work stands
                r = pass_at(world, day + RECHECK_MINUTES)
                expect('pass seats again a day later',
                       (outcome(early), outcome(r), memory()['untriaged']['o/a']['seats']),
                       (rests_now, seated, 1))

            with scratch():
                # a high-severity escaped defect, which the cap lets through, and another issue;
                # the cap is on at every second pass
                world = full()
                world.add('o/a', ready=[], untriaged={1: defect('m'), 2: {}})
                pulls, got = world.pulls, []
                for number in range(3):
                    world.pulls = pulls if number % 2 else []
                    got.append(outcome(pass_at(world, number * turn, unfinished_limit=1)))
                expect('pass the cap on at every second pass', got, [seated, seated, rests_now])

            with scratch():
                queued = Commands({('start', detached): lambda _argv: (
                    0, 'orchestrator: queued 1 (slots full 16/16)\n', '', False)})
                r = pass_at(inbox({1: {}}), 0, queued)
                expect('pass queued start is not counted',
                       ('seat-queued 1 (o/a 1 (slots full 16/16))' in r.parts,
                        memory()['untriaged']), (True, {}))

            with scratch():
                set_policy(slots=16)
                r = once(gh=Allowance(world=inbox({number: {} for number in range(1, 6)})),
                         dry=True)
                expect('pass untriaged dry run', (r.lines[0], read('pass.json')),
                       ('would seat o/a (untriaged 5)', None))

            # -- the second round: lapsed claims --

            def assigned_world(claim_state, **fields):
                marker = '<!-- issue-claim: claim holder=m lane=lane/a pull=o/a#24 -->'
                issue = {'comments': [{'author': {'login': 'm'}, 'body': marker,
                                       'createdAt': '2026-11-30T00:00:00Z'}],
                         'assignees': ('m',), **fields}
                return World().add('o/a', ready=[], assigned={7: issue},
                                   claim_pulls={'o/a#24': claim_state})

            with scratch():
                r = seat_pass(assigned_world(('MERGED', '2026-11-30T00:00:00Z')))
                got_seat = (seated_in(r), r.parts[0].endswith('pass: started 1'),
                            sum(1 for call in r.gh.calls
                                if 'query Claims' in ' '.join(call)))
            with scratch():
                set_policy(slots=16)
                dry = once(gh=Allowance(world=assigned_world(
                    ('MERGED', '2026-11-30T00:00:00Z'))), dry=True).lines[0]
            expect('pass lapsed claim seats',
                   (got_seat, dry), ((['o/a'], True, 1), 'would seat o/a (o/a#7)'))

            with scratch():
                r = seat_pass(assigned_world(('OPEN', None)))
                expect('pass lapsed claim open pull does not seat',
                       (seated_in(r), said(r, 'no-work'),
                        sum(1 for call in r.gh.calls
                            if 'query Claims' in ' '.join(call))),
                       ([], ['no-work 1'], 1))

            world = World().add(
                'o/a', ready=[], assigned={7: {'comments': [], 'assignees': ('m',)}},
                parts={7: [{'number': 24, 'state': 'OPEN', 'headRefName': 'lane/7-x',
                            'body': '**Lane:** `lane/7-x`\n\nPart of o/a#7',
                            'mergedAt': None, 'repository': {'nameWithOwner': 'o/a'}}]})
            expect('pass lapsed claim open lane pull does not seat',
                   second_round(world), ([], ['no-work 1']))

            with scratch():
                world = inbox({1: {}})
                r = seat_pass(world)
                expect('pass no assigned issue reads no claim',
                       (seated_in(r),
                        sum(1 for call in r.gh.calls
                            if 'query Claims' in ' '.join(call)),
                        world.read_issues),
                       (['o/a'], 0, ['o/a']))

            def failing_claim_world(mode):
                world = inbox({1: {}})
                world.repos['o/a']['assigned'] = assigned_world(
                    ('MERGED', '2026-11-30T00:00:00Z')).repos['o/a']['assigned']
                world.claims_fail = mode
                world.repos['o/a']['claim_pulls'] = {}
                return world

            with scratch():
                r = seat_pass(failing_claim_world(True))
                expect('pass lapsed claim read fails untriaged still seats',
                       (seated_in(r), said(r, 'lapsed-unread')),
                       (['o/a'], ['lapsed-unread 1 (o/a#7)']))
            with scratch():
                r = seat_pass(failing_claim_world('malformed'))
                expect('pass malformed claim read is counted',
                       (seated_in(r), said(r, 'lapsed-unread')),
                       (['o/a'], ['lapsed-unread 1 (o/a the claim read is malformed)']))

            with scratch():
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                first = two_seats(world)
                third = pass_at(world, 2 * turn)
                expect('pass lapsed claim two seats then rests',
                       (first, outcome(third)), ([seated] * 2, rests_now))

            with scratch():
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                two_seats(world)
                world.repos['o/a']['claim_pulls']['o/a#24'] = (
                    'CLOSED', '2026-11-30T00:00:00Z')
                expect('pass changed lapsed claim seats again',
                       outcome(pass_at(world, 2 * turn)), seated)

            def seats_kept():
                return memory()['untriaged'].get('o/a', {}).get('seats')

            with scratch():
                remember(untriaged={'o/a': {
                    'issues': hashlib.sha256(json.dumps([[1, 'b', []]]).encode()).hexdigest(),
                    'seats': 2, 'at': ago(hours=1)}})
                r = seat_pass(inbox({1: {'body': 'b'}}))
                entry = memory()['untriaged']['o/a']
                expect('pass digest without claims stays',
                       (seated_in(r), said(r, 'untriaged-rests'),
                        entry.get('claims')),
                       (*rests_now, []))

            with scratch():
                world = inbox({1: {}})
                world.repos['o/a']['assigned'] = assigned_world(
                    ('MERGED', '2026-11-30T00:00:00Z')).repos['o/a']['assigned']
                world.repos['o/a']['claim_pulls'] = {
                    'o/a#24': ('MERGED', '2026-11-30T00:00:00Z')}
                first = two_seats(world)
                world.claims_fail = 'malformed'
                failed = outcome(pass_at(world, 2 * turn))
                expect('pass unread lapsed claim keeps the rest: the failed read',
                       (failed, seats_kept()), (rests_now, 2))
                world.claims_fail = False
                good = outcome(pass_at(world, 2 * turn + RECHECK_MINUTES))
                expect('pass unread lapsed claim keeps the rest: the good read',
                       (good, seats_kept()), (rests_now, 2))
                expect('pass unread lapsed claim keeps the rest',
                       (first, failed, good, seats_kept()),
                       ([seated, seated], rests_now, rests_now, 2))

            with scratch():
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                two_seats(world)
                world.claims_fail = 'malformed'
                failed = outcome(pass_at(world, 2 * turn))
                world.claims_fail = False
                good = outcome(pass_at(world, 2 * turn + RECHECK_MINUTES))
                expect('pass unread read alone keeps the rest',
                       (failed, good), (rests_now, rests_now))

            with scratch():
                remember(untriaged={'o/a': {
                    'issues': hashlib.sha256(json.dumps([[1, '', []]]).encode()).hexdigest(),
                    'seats': 2, 'at': ago(hours=1)}})
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                world.repos['o/a']['untriaged'] = {1: {}}
                world.claims_fail = 'malformed'
                r = seat_pass(world)
                expect('pass legacy entry with unread claims keeps the rest',
                       (seated_in(r), said(r, 'untriaged-rests'),
                        memory()['untriaged']['o/a']['seats']),
                       (*rests_now, 2))

            with scratch():
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                issue = world.repos['o/a']['assigned'][7]
                world.repos['o/a']['assigned'] = {9: issue, 7: issue}
                seat_pass(world)
                expect('pass lapsed claim lines are in number order',
                       [line.split()[0] for line in
                        memory()['untriaged']['o/a']['claims']],
                       ['o/a#7', 'o/a#9'])

            with scratch():
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                repo = world.repos['o/a']
                claim = repo['assigned'][7]
                # the pull request of issue 9 gives no state, so its claim cannot be read
                unread = {**claim, 'comments': [{**claim['comments'][0], 'body':
                          claim['comments'][0]['body'].replace('o/a#24', 'o/a#25')}]}
                repo['assigned'] = {7: claim, 9: unread}
                first = two_seats(world)
                repo['assigned'] = {5: claim, 7: claim, 9: unread}
                got = [outcome(pass_at(world, n * turn)) for n in (2, 3, 4)]
                expect('pass new lapsed claim beside an unread one seats',
                       (first, got), ([seated] * 2, [seated, seated, rests_now]))

            with scratch():
                remember(untriaged={'o/a': {
                    'issues': 'x', 'seats': 1, 'at': ago(hours=25)}})
                world = assigned_world(('MERGED', '2026-11-30T00:00:00Z'))
                world.repos['o/a']['untriaged'] = {1: {}}
                world.claims_fail = 'malformed'
                r = seat_pass(world)
                expect('pass old legacy entry gains its lines on an unread pass',
                       (seated_in(r), memory()['untriaged']['o/a'].get('claims')),
                       (['o/a'], []))

            got = []
            entry = {'issues': 'x', 'seats': 1, 'at': ago(minutes=1)}
            damaged = ([], {'o/a': []}, {'o/a': dict(entry, issues=1)},
                       {'o/a': dict(entry, seats='1')}, {'o/a': dict(entry, seats=True)},
                       {'o/a': dict(entry, at='x')},
                       {'o/a': dict(entry, claims=[1])})
            for value in damaged:
                with scratch():
                    remember(untriaged=value)
                    r = once(gh=Allowance(world=World(*one)))
                    got.append((r.code, r.commands.calls,
                                'cannot parse: not the record of a pass' in r.err))
            expect('pass damaged untriaged memory refuses', got, [(1, [], True)] * len(damaged))

            # -- the order by the wait of the startable work --

            def since_of(left_out=(), **fields):
                at = startable_since(ready_node(1, **fields), shipped.settings['labels'],
                                     left_out, shipped.triage, now)
                return None if at is None else stamp(at)

            born, moved = ago(days=3), ago(hours=1)
            expect('startable since',
                   [since_of(created=born)]
                   + [since_of(created=born, events=[(kind, moved, label)])
                      for kind, label in (('LabeledEvent', 'triaged'),
                                          ('LabeledEvent', 'agent-ready'),
                                          ('UnlabeledEvent', 'needs-bench'),
                                          ('UnassignedEvent', None),
                                          ('LabeledEvent', 'enhancement'),
                                          ('UnlabeledEvent', 'triaged'))]
                   + [since_of(created=born, blockers=[moved, born])],
                   [born, moved, moved, moved, moved, born, born, moved])
            expect('startable since none',
                   [since_of(**fields) for fields in (
                       {'assigned': 1}, {'labels': ('triaged', 'needs-architect')},
                       {'labels': ('triaged', 'wontfix')},
                       {'labels': ('triaged', 'repo-owners')},
                       {'labels': ('triaged', 'security'), 'left_out': ('security',)},
                       {'blockers': [None]})],
                   [None] * 6)
            expect('startable since Not before',
                   [since_of(created=born,
                             body='Not before: 2026-12-02; next weekly run'),
                    since_of(created=born,
                             body='Not before: 2026-12-01; next weekly run'),
                    since_of(created=born,
                             body='Not before: no date; next weekly run'),
                    since_of(created=born,
                             body='```\nNot before: 2026-12-02; next weekly run\n```'),
                    since_of(created=born,
                             body='Not before: 2026-12-01; first\n'
                                  'Not before: 2026-12-02; later'),
                    since_of(created=born,
                             body='Not before: 2026-12-01; first\n'
                                  'Not before: 2026-11-30; earlier')],
                   [None, '2026-12-01T00:00:00Z', None, born, None,
                    '2026-12-01T00:00:00Z'])

            def waits(**repos):
                """A world of `o/<name>`, each with the issues that its value lists as `(hours
                startable, fields)`; a number alone is one issue with no other field."""
                world = World()
                for name, issues in repos.items():
                    issues = issues if isinstance(issues, list) else [issues]
                    issues = [each if isinstance(each, tuple) else (each, {}) for each in issues]
                    world.add(f'o/{name}', ready=list(range(1, len(issues) + 1)), fields={
                        number: {'created': ago(hours=hours), **fields}
                        for number, (hours, fields) in enumerate(issues, 1)})
                return world

            low, medium, high, urgent = ({'priority': word}
                                         for word in ('Low', 'Medium', 'High', 'Urgent'))

            def two_waits():
                remember(seats={'o/a': {'at': ago(hours=1)}, 'o/b': {'at': ago(hours=5)}})
                return waits(b=(2, medium), a=(3, medium))

            with scratch():
                expect('pass longest startable first', seated_in(seat_pass(two_waits())),
                       ['o/a', 'o/b'])

            def ordered(**repos):
                with scratch():
                    return seated_in(seat_pass(waits(**repos)))

            expect('pass high before an older medium', ordered(a=(3, medium), b=(2, high)),
                   ['o/b', 'o/a'])
            with scratch():
                world = waits(a=(1, medium))
                world.repos['o/a']['fields'][1]['body'] = (
                    'Not before: 2026-12-02; next weekly run')
                expect('pass seats no owner before a Not before day',
                       seated_in(seat_pass(world)), [])
            with scratch():
                world = waits(a=(1, medium))
                world.repos['o/a']['fields'][1]['body'] = (
                    'Not before: 2026-12-01; next weekly run')
                expect('pass seats an owner on a Not before day',
                       seated_in(seat_pass(world)), ['o/a'])
            expect('pass a day raises a medium to high', ordered(a=(2, high), b=(25, medium)),
                   ['o/b', 'o/a'])
            expect('pass a day raises a low to medium',
                   [ordered(a=(3, medium), b=(25, low)), ordered(a=(25, low), b=(2, high))],
                   [['o/b', 'o/a'], ['o/b', 'o/a']])
            expect('pass the days raise no further than high',
                   [ordered(a=(120, low), b=(1, urgent)), ordered(a=(1, high), b=(120, low))],
                   [['o/b', 'o/a'], ['o/b', 'o/a']])
            expect('pass no Priority comes after low', ordered(a=3, b=(2, low)), ['o/b', 'o/a'])
            expect('pass the Priority is read from the field alone',
                   ordered(a=(3, medium), b=(2, {'body': 'Priority: high'}),
                           c=(1, {'priority': 'High', 'body': 'Priority: low'})),
                   ['o/c', 'o/a', 'o/b'])
            expect('pass a text high with a medium field orders as medium',
                   ordered(a=(3, {'priority': 'Medium', 'body': 'Priority: high'}),
                           b=(2, {'priority': 'Low', 'body': 'Priority: high'})),
                   ['o/a', 'o/b'])
            expect('pass an escaped defect with Severity high and no field has no level',
                   ordered(a=(2, low), b=(3, {'labels': ('escaped-defect',),
                                              'body': 'Severity: high'})),
                   ['o/a', 'o/b'])
            with scratch():
                r = seat_pass(waits(a=[(5, medium), (1, high)], b=(0.5, high), c=(2, high)))
                expect('pass the best issue gives the place, the oldest is named',
                       (seated_in(r), 'waited o/a#1 300m' in r.parts),
                       (['o/c', 'o/a', 'o/b'], True))

            def many(count):
                """`o/a`, whose `count` ready issues are held but the newest, and `o/b`, with ten
                ready issues."""
                held = ('needs-architect',)
                return waits(a=[(200 - number, {'labels': held}) for number in range(1, count)]
                             + [(2, {})], b=[(1, {})] * STARTABLE_ISSUES)

            def read_all(count):
                with scratch():
                    r = seat_pass(many(count))
                    return seated_in(r), r.gh.pages(), said(r, 'waited')[0]

            expect('pass reads every ready issue', read_all(12),
                   (['o/a', 'o/b'], [('o/a', '10')], 'waited o/a#12 120m'))
            expect('pass reads every page of ready issues',
                   read_all(STARTABLE_ISSUES + READY_PAGE + 1),
                   (['o/a', 'o/b'], [('o/a', '10'), ('o/a', '60')], 'waited o/a#61 120m'))
            for label, fails, word in (
                    ('pass a failed page of ready issues', True, 'page refused'),
                    ('pass a repeated cursor of ready issues', 'cursor',
                     'the probe answer is malformed')):
                with scratch():
                    world = many(12)
                    world.page_fails = fails
                    r = seat_pass(world)
                    expect(label, (seated_in(r), r.parts[-1], memory()['repositories']),
                           ([], f'github-failed {word}', {}))

            def beside_an_ask(**policy):
                """`two_waits` and `o/c`, which has only an ask and was seated 4 hours ago, with
                `o/d`, `o/e` and `o/f`, which have waited 1 hour."""
                world = two_waits()
                kept = memory()['seats']
                remember(seats={**kept, 'o/c': {'at': ago(hours=4)}})
                world.add('o/c', ready=[], held=1, asks=['o/c#4 owner https://x'])
                for name in ('o/d', 'o/e', 'o/f'):
                    world.add(name, fields={1: {'created': ago(hours=1)}})
                world.repos['o/f']['red'] = {5: {}}
                write_directions('Issues first: o/e#1\n')
                return seated_in(seat_pass(world, **policy))

            with scratch():
                expect('pass longest startable first, an ask',
                       beside_an_ask(seat_first=['o/d']),
                       ['o/f', 'o/d', 'o/e', 'o/a', 'o/b', 'o/c'])

            with scratch():
                remember(seats={'o/b': {'at': ago(hours=4)}, 'o/c': {'at': ago(hours=9)},
                                'o/e': {'at': ago(hours=1)}})
                world = waits(e=(1, medium))
                for name in ('o/b', 'o/c', 'o/d'):
                    world.add(name, ready=[], held=1, asks=[f'{name}#4 owner https://x'])
                expect('pass nothing startable comes last', seated_in(seat_pass(world)),
                       ['o/e', 'o/d', 'o/c', 'o/b'])

            def triage_seats(rounds):
                """`o/a` and `o/b`, seated 10 and 5 hours ago, get `rounds` triage-only seats each.
                Then each has a medium issue startable, `o/a` after `o/b`. Returns the `triage` of
                their entries, the order of the pass that finds those, their entries after it and
                the order of the pass after that."""
                with scratch():
                    remember(seats={'o/a': {'at': ago(hours=10)}, 'o/b': {'at': ago(hours=5)}})
                    world = World()
                    for name in ('o/a', 'o/b'):
                        world.add(name, ready=[], untriaged={1: {}})
                    for turn_number in range(rounds):
                        minute = 40 * turn_number
                        for repo in world.repos.values():
                            repo['untriaged'] = {turn_number + 1: {}}
                        pass_at(world, minute)
                        for session, name in zip((str(turn_number), str(turn_number + 4)),
                                                 ('o/a', 'o/b')):
                            seat_ran(session, name, -(minute + 2), started=-(minute + 1))
                    kept = [memory()['seats'][name].get('triage') for name in ('o/a', 'o/b')]
                    last = 40 * rounds - 40
                    for name, at in (('o/a', last + 2), ('o/b', last + 1)):
                        world.repos[name].update(ready=[9], untriaged={}, fields={9: {
                            'priority': 'Medium',
                            'events': [('LabeledEvent', stamp(later(at)), 'triaged')]}})
                    first = seated_in(pass_at(world, last + 5))
                    entries = [sorted(memory()['seats'][name]) for name in ('o/a', 'o/b')]
                    for session, name in (('2', 'o/a'), ('3', 'o/b')):
                        seat_ran(session, name, -(last + 7), started=-(last + 6))
                    return kept, first, entries, seated_in(pass_at(world, last + 45))

            places = [ago(hours=10), ago(hours=5)]
            expect('pass a triage seat keeps the first place', triage_seats(1),
                   (places, ['o/a', 'o/b'], [['at'], ['at']], ['o/b', 'o/a']))
            expect('pass a second triage seat keeps the first place', triage_seats(2)[:2],
                   (places, ['o/a', 'o/b']))

            with scratch():
                days = 24 * 60
                remember(seats={'o/a': {'at': ago(days=3, minutes=20), 'triage': ago(days=20)}})
                seat_ran('1', 'o/a', 3 * days, lane=False, started=3 * days + 19)
                expect('pass a kept place moves only what its seat saw',
                       seated_in(seat_pass(waits(b=(20, medium), a=(1, medium)))), ['o/b', 'o/a'])

            with scratch():
                remember(seats={'o/a': {'at': ago(hours=2), 'triage': ago(days=2)}})
                seat_ran('1', 'o/a', 30, lane=False, started=119)
                expect('pass a kept place does not raise the rank',
                       seated_in(seat_pass(waits(a=(1, medium), b=(2, high)))), ['o/b', 'o/a'])

            with scratch():
                world = waits(a=(1, low), b=(2, medium))
                world.repos['o/a']['untriaged'][2] = {'priority': 'High'}
                world.repos['o/a']['edges'].append(('o/a#1', 'o/a#2'))
                expect('pass a low blocker takes the Priority of the high issue behind it',
                       seated_in(seat_pass(world)), ['o/a', 'o/b'])

            with scratch():
                world = waits(a=(1, medium), b=(5, medium))
                world.repos['o/a']['untriaged'].update(
                    {2: {'priority': 'Low'}, 3: {'priority': 'Low'}})
                world.repos['o/a']['edges'].extend(
                    [('o/a#1', 'o/a#2'), ('o/a#1', 'o/a#3')])
                expect('pass more issues behind break the tie before waiting time',
                       seated_in(seat_pass(world)), ['o/a', 'o/b'])

            with scratch():
                world = waits(a=(1, medium), b=(1, medium), c=(1, medium))
                r = seat_pass(world)
                expect('pass reads the waiting graph once for several repositories',
                       (seated_in(r), world.waiting_reads), (['o/a', 'o/b', 'o/c'], 1))

            with scratch():
                world = World().add('o/a', ready=[], untriaged={1: {}})
                r = seat_pass(world)
                expect('pass with nothing startable reads no waiting graph',
                       (seated_in(r), world.waiting_reads), (['o/a'], 0))

            with scratch():
                world = waits(a=(1, medium))
                world.repos['o/a']['ready'] = [1, 2]
                world.repos['o/a']['fields'][2] = {'created': ago(hours=1),
                                                   'priority': 'Medium'}
                world.repos['o/a']['edges'] = [('o/a#1', 'o/a#2'), ('o/a#2', 'o/a#1')]
                r = seat_pass(world)
                expect('pass notes a circle once',
                       (seated_in(r),
                        [part for part in r.parts if part.startswith('circle ')]),
                       ([], ['circle o/a#1 -> o/a#2 -> o/a#1']))

            with scratch():
                world = waits(a=(1, medium))
                world.repos['o/a']['ready'] = [1, 2]
                world.repos['o/a']['fields'][2] = {'created': ago(hours=1), 'private': True}
                world.repos['o/a']['edges'] = [('o/a#1', 'o/a#2'), ('o/a#2', 'o/a#1')]
                expect('pass masks a private issue in the note of a circle',
                       [part for part in seat_pass(world).parts if part.startswith('circle ')],
                       ['circle o/a#1 -> a private repository -> o/a#1'])

            with scratch():
                world = World().add('o/a', ready=[1], red={5: {}})
                world.waiting_fails = 'boom'
                r = seat_pass(world)
                expect('pass failed waiting graph still seats a due main-red issue once',
                       (seated_in(r), said(r, 'waiting-unread'), world.waiting_reads),
                       (['o/a'], ['waiting-unread boom'], 1))

            with scratch():
                remember(seats={'o/a': {'at': ago(hours=2), 'triage': ago(hours=2)}})
                seat_ran('1', 'o/a', 60, lane=False, started=120)
                seat_ran('2', 'o/a', 5, lane=False, started=4)
                world = waits(a=(0.5, medium), b=(0.75, medium))
                expect('pass kept place ends at the first ended seat after the entry at',
                       seated_in(seat_pass(world)), ['o/b', 'o/a'])

            def after_triage(entry=None, ended=5, code=0, since=10):
                """A pass over `o/r` after a seat that the pass started 20 minutes ago."""
                with scratch():
                    remember(seats={'o/r': {'at': ago(minutes=20), 'triage': ago(hours=2)}
                                    if entry is None else entry})
                    seat_ran('1', 'o/r', ended, code=code, lane=False, started=19)
                    world = World().add('o/r', fields={1: {
                        'created': ago(days=1),
                        'events': [('LabeledEvent', ago(minutes=since), 'triaged')]}})
                    r = seat_pass(world)
                    return seated_in(r), said(r, 'waited', 'resting')

            expect('pass triage seat keeps its place', after_triage(),
                   (['o/r'], ['waited o/r#1 10m']))
            expect('pass triage seat rests',
                   [after_triage(**fields) for fields in (
                       {'code': 1}, {'entry': {'at': ago(minutes=20)}}, {'since': 30},
                       {'ended': 25})],
                   [([], ['resting 1'])] * 4)

            with scratch():
                remember(checked={'o/a': {'at': ago(days=1), 'activity': '-'}})
                world = inbox({1: {}})
                first = seated_in(pass_at(world, 0))
                marked = (memory()['seats']['o/a'].get('triage'), 'o/a' in memory()['checked'])
                seat_ran('1', 'o/a', -3, lane=False, started=-1)
                world.repos['o/a'].update(ready=[1], untriaged={}, fields={1: {
                    'events': [('LabeledEvent', stamp(later(2)), 'triaged')]}})
                second = seated_in(pass_at(world, 5))
                entry = memory()['seats']['o/a']
                seat_ran('2', 'o/a', -8, lane=False, started=-6)
                world.repos['o/a']['fields'][1]['events'] = [
                    ('LabeledEvent', stamp(later(7)), 'triaged')]
                third = pass_at(world, 10)
                expect('pass triage seat lifts one rest',
                       (first, marked, second, entry, seated_in(third),
                        'resting 1' in third.parts),
                       (['o/a'], (stamp(now), False), ['o/a'], {'at': stamp(later(5))}, [], True))

            def noted(dry):
                with scratch():
                    set_policy(slots=16)
                    world = waits(a=3)
                    world.repos['o/a']['fields'][2] = {'created': ago(minutes=90)}
                    world.repos['o/a']['ready'].append(2)
                    world.add('o/b', ready=[], held=1, asks=['o/b#4 owner https://x'])
                    r = once(gh=Allowance(world=world), dry=dry)
                    return said(r, 'waited'), len(r.commands.calls)

            expect('pass names the wait',
                   [noted(False), noted(True)],
                   [(['waited o/a#1 180m'], 2), (['waited o/a#1 180m'], 0)])

            # -- the order of the starts --

            def kinds(result):
                return [call[2] for call in result.commands.calls]

            def would_seat(result):
                return [line.split()[2] for line in result.lines
                        if line.startswith('would seat ')]

            def refused_answer():
                ran('8', minutes=5, code=1,
                    summary=f'session {sid("8")}\nexit 1\nerror provider.quota: x\n')

            with scratch():
                set_policy(slots=6)
                state_with(reviews=[waiting_review(1)],
                           queue=[queued_entry(seat_owner('o/x'))])
                hand_off(a)
                r = once(gh=Allowance(world=World(*one)))
                log = os.path.join(folder(module), f'drain-{os.getpid()}-1.log')
                said = [re.sub(r'^queued ses_[0-9]{26} ', 'queued ', line)
                        for line in r.lines[:-1]]
                expect('pass order',
                       (kinds(r), said, r.commands.calls[0], r.commands.calls[2],
                        r.commands.spawned, os.path.exists(log)),
                       (['next', 'junior-start', 'drain', 'start'],
                        ['review o/r#1', f'junior {a} o/r#3', 'queued l',
                         f'seat {seat_session} o/r'],
                        [sys.executable, os.path.join(detached, 'script', 'review_wait'), 'next'],
                        [sys.executable, script, 'drain'], [(log, START_SECONDS)], False))

            with scratch():
                state_with(rows=4, queue=[queued_entry(seat_owner('o/r'))])
                first = once()
                state = module.snapshot()
                state['rows'].pop()
                module.save_state(module.default_state_path(), state)
                second = once()
                state = module.snapshot()
                expect('pass queued seat starts when a run ends',
                       (first.commands.calls, first.parts[-1], second.commands.made(),
                        state['rows'][-1]['owner'], state['queue']),
                       ([], 'slots-full', [('drain',)], seat_owner('o/r'), []))

            with scratch():
                state_with(rows=3, reviews=[waiting_review(1)], queue=[queued_entry()])
                hand_off(a)
                expect('pass one slot goes to the review', once().commands.made(), [('next',)])
            with scratch():
                state_with(rows=3, queue=[queued_entry()])
                hand_off(a)
                expect('pass hand-off before a queued start', once().commands.made(),
                       [('junior-start', a)])

            def both_runs(slots, repositories, **state):
                """A dry run and a real pass over one state."""
                with scratch():
                    set_policy(slots=slots)
                    state_with(**state)
                    dry = once(gh=Allowance(world=World(*repositories)), dry=True)
                    return dry, once(gh=Allowance(world=World(*repositories)))

            dry, r = both_runs(5, three, queue=[queued_entry('p1'), queued_entry('p2')])
            expect('pass started work is subtracted once',
                   (would_seat(dry), kinds(r)), (['o/a'], ['drain', 'drain', 'start']))
            dry, r = both_runs(4, one, reviews=[waiting_review(1), waiting_review(2)])
            expect('pass started work is subtracted once',
                   (would_seat(dry), kinds(r), r.lines[:2]),
                   (one, ['next', 'start'], ['review o/r#1', 'review o/r#2']))

            for slots, seated in ((4, one), (3, [])):
                dry, r = both_runs(slots, one, queue=[queued_entry(seat_owner('o/x'))])
                expect('pass queued seat keeps a slot for its lane',
                       (would_seat(dry), 'seat-slots' in dry.parts, seats_of(r),
                        'seat-slots' in r.parts, kinds(r)[0]),
                       (seated, not seated, seated, not seated, 'drain'))

            with scratch():
                set_policy(slots=2)
                state_with(reviews=[waiting_review(1, failures=1, failed_at=module.utc_now())])
                r = once(gh=Allowance(world=World(*one)))
                expect('pass resting review holds no slot', (kinds(r), seats_of(r)),
                       (['start'], one))

            with scratch():
                refused_answer()
                state_with(reviews=[waiting_review(1)])
                hand_off(a)
                r = once()
                expect('pass reviews ignore the credit word',
                       (r.commands.made(), r.skips(), r.parts[-1]),
                       ([('next',)], [f'skip {a} credit-refused'], 'credit-refused'))

            with scratch():
                state_with(reviews=[waiting_review(1)])
                r = once(gh=Allowance(remaining=GITHUB_FLOOR - 1))
                expect('pass github low starts no review', (r.commands.calls, r.parts[-1]),
                       ([], 'github-low'))

            with scratch():
                set_policy(limit=1)
                state_with(reviews=waiting)
                r = once()
                expect('pass daily limit starts no review',
                       (r.commands.calls, r.parts[-1], memory()['starts']),
                       ([], 'daily-limit', []))

            got = []
            for owners in (('p1', 'p2'), ('p1', 'p1')):
                with scratch():
                    state_with(reviews=[waiting_review(number, owner)
                                        for number, owner in enumerate(owners, 1)])
                    once()
                    got.append(memory()['starts'])
            expect('pass reviews count as starts', got, [[stamp(now)] * 2, [stamp(now)]])

            with scratch():
                set_policy(slots=3)
                state_with(reviews=waiting)
                hand_off(a)
                r = once(Commands({('next',): lambda _argv: (-2, '', '', True)}))
                expect('pass review time limit',
                       (r.commands.made(), 'review-timeout 1' in r.parts, len(memory()['starts'])),
                       ([('next',), ('junior-start', a)], True, 3))

            for out, err, said in (
                    ('', 'x\nreview_wait: the fleet is paused since x\n',
                     'review_wait: the fleet is paused since x'),
                    ('reviews waiting 1 (spawn failed: x)\n', '',
                     'reviews waiting 1 (spawn failed: x)')):
                with scratch():
                    state_with(reviews=[waiting_review(1)])
                    hand_off(a)
                    r = once(Commands({('next',): lambda _argv: (2, out, err, False)}))
                    expect('pass review next failed goes on',
                           (r.commands.made(), f'review-failed 1 ({said})' in r.parts,
                            len(memory()['starts'])),
                           ([('next',), ('junior-start', a)], True, 1))

            with scratch():
                state_with(reviews=[waiting_review(1)])
                said = 'event o/r#1 review-dropped merged\nreviews waiting 0\n'
                r = once(Commands({('next',): lambda _argv: (0, said, '', False)}))
                expect('pass review dropped is logged',
                       ('review-dropped 1 (o/r#1 merged)' in r.parts, memory()['starts']),
                       (True, []))

            two_entries = [queued_entry('p1', 'm'), queued_entry('p2', 'n')]

            with scratch():
                state_with(queue=two_entries)
                r = once()
                expect('pass two queued starts',
                       (kinds(r), [line.split()[-1] for line in r.lines[:-1]],
                        len(memory()['starts']), module.snapshot()['queue']),
                       (['drain', 'drain'], ['m', 'n'], 2, []))

            with scratch():
                state_with(rows=1, queue=[queued_entry('o'), queued_entry('p2')])
                r = once()
                expect('pass queue blocked by a capped owner',
                       (kinds(r), 'queue-waits 1 (per_owner cap 1/1 for o)' in r.parts,
                        memory()['starts'], len(module.snapshot()['queue'])),
                       (['drain'], True, [], 2))

            for code, said, part, counted in (
                    (1, 'opencode_junior: bad brief\n', 'queue-failed 1 (p1 m bad brief)', 1),
                    (0, 'something else\n', 'queue-failed 1 (p1 m)', 2)):
                with scratch():
                    state_with(queue=two_entries)
                    r = once(Commands({('drain',): lambda _argv: (code, said)}),
                             Allowance(world=World(*one)))
                    expect('pass queue failed ends the queue and not the seats',
                           (kinds(r), part in r.parts, len(memory()['starts'])),
                           (['drain', 'start'], True, counted))

            for code, reason, message in (
                    (1, 'host-refused', 'disk below floor'),
                    (1, 'host-refused', 'remaining credit 0.50 USD is under reserve 1.00 USD'),
                    (2, 'paused', 'the fleet is paused since x; a person runs '
                                  'script/orchestrator start')):
                with scratch():
                    state_with(queue=two_entries)
                    said = f'opencode_junior: {message}\n'
                    r = once(Commands({('drain',): lambda _argv: (code, said)}),
                             Allowance(world=World(*one)))
                    expect('pass queue refused by the host seats nobody',
                           (kinds(r), f'{reason} 1 ({message})' in r.parts, memory()['starts'],
                            memory()['seats']),
                           (['drain'], True, [], {}))

            def still_running(*entries):
                """A pass whose first `drain` outlives its limit."""
                state_with(queue=list(entries))
                commands = Commands({('drain',): lambda _argv: (None, '')})
                return once(commands), os.path.join(folder(module), f'drain-{os.getpid()}-1.log')

            with scratch():
                r, log = still_running(*two_entries)
                expect('pass queue time limit',
                       (kinds(r), f'queue-timeout 1 ({log})' in r.parts, r.commands.spawned,
                        len(memory()['starts']), os.path.exists(log)),
                       (['drain'], True, [(log, START_SECONDS)], 1, True))

            with scratch():
                r, log = still_running(queued_entry('p1', 'm', detach=False),
                                       queued_entry('p2', 'n', detach=False))
                expect('pass queued foreground is not waited for',
                       (kinds(r), 'queued foreground m' in r.parts,
                        f'queue-foreground 1 ({log})' in r.parts, r.commands.spawned,
                        len(memory()['starts'])),
                       (['drain'], True, True, [(log, 30)], 1))

            with scratch():
                state_with(rows=1, queue=[queued_entry('o', detach=False)])
                r = once()
                expect('pass queued foreground refused is not counted',
                       ('queue-waits 1 (per_owner cap 1/1 for o)' in r.parts, memory()['starts']),
                       (True, []))

            with scratch() as home:
                state_with(queue=[queued_entry()])
                tools = os.path.join(home, 'tools')
                os.makedirs(tools)
                os.symlink(shutil.which('git'), os.path.join(tools, 'git'))
                former_environment = {name: os.environ.get(name) for name in ('PATH', 'HOME')}
                del os.environ['OPENCODE_BIN']
                os.environ['PATH'], os.environ['HOME'] = tools, home
                try:
                    r = once()
                finally:
                    os.environ.update(former_environment)
                expect('pass queue keeps its entries without opencode',
                       (r.commands.calls, r.parts[-1], memory()['starts'],
                        len(module.snapshot()['queue'])),
                       ([], 'host-refused 1 (opencode not found)', [], 1))

            with scratch():
                state_with(queue=[queued_entry()])
                hand_off(a)
                behind = refuse(f'not admitted (queued behind deadline {ago(hours=1)}); the '
                                'hand-off waits')
                r = once(Commands({('junior-start', a): behind}),
                         Allowance(world=World(*one)))
                expect('pass behind queue drains', r.commands.made(),
                       [('junior-start', a), ('drain',)])

            with scratch():
                set_policy(order='earliest-deadline-first')
                state_with(queue=[queued_entry('p', minutes=5),
                                  queued_entry('q', detach=False)])
                state = module.snapshot()
                state['rows'].append(row('p', gone.pid))
                module.save_state(module.default_state_path(), state)
                r = once()
                expect('pass queue index ignores a dead row',
                       [seconds for _log, seconds in r.commands.spawned], [START_SECONDS, 30])

            with scratch() as home:
                marker = os.path.join(home, 'pid')
                log = os.path.join(home, 'drain.log')
                child = ('import os, sys, time\nprint("up", flush=True)\n'
                         'with open(sys.argv[1], "w") as f:\n    f.write(str(os.getpid()))\n'
                         'time.sleep(60)\n')
                code, said = spawn_command([sys.executable, '-c', child, marker], log, 1)
                pid = int(contents(marker) or 0)
                alive = False
                with contextlib.suppress(ChildProcessError):
                    alive = pid > 0 and os.waitpid(pid, os.WNOHANG) == (0, 0)
                    if alive:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                quick = ('import sys\nprint("out", flush=True)\nprint("err", file=sys.stderr)\n'
                         'sys.exit(3)\n')
                ended = spawn_command([sys.executable, '-c', quick],
                                      os.path.join(home, 'ended.log'), 30)
                expect('pass drain is never stopped',
                       (code, said, alive, mode(log), ended),
                       (None, 'up\n', True, 0o600, (3, 'out\nerr\n')))

            def state_bytes():
                with open(module.default_state_path(), 'rb') as f:
                    return f.read()

            def dry_of(queue, **state):
                """A dry run: its lines, the commands it ran and whether the state is unchanged."""
                with scratch():
                    set_policy(slots=16)
                    state_with(queue=queue, **state)
                    module.snapshot()
                    before = state_bytes()
                    hand_off(a)
                    r = once(gh=Allowance(world=World(*one)), dry=True)
                    return r.lines[:-1], r.commands.calls, state_bytes() == before

            seat_x = seat_owner('o/x')
            expect('pass dry run starts nothing',
                   dry_of([queued_entry(seat_x, 'x'), queued_entry('p', 'm'),
                           queued_entry('p', 'n')], reviews=[waiting_review(1)]),
                   (['would start review o/r#1', f'would start junior {a} o/r#3',
                     f'would start queued {seat_x} x', 'would start queued p m',
                     'would seat o/r (o/r#1)'], [], True))
            expect('pass dry run starts nothing',
                   dry_of([queued_entry('p1', 'm', detach=False), queued_entry('p2', 'n')]),
                   ([f'would start junior {a} o/r#3', 'would start queued p1 m',
                     'would seat o/r (o/r#1)'], [], True))

            loaded = seat_scripts(junior)
            expect('pass real scripts load',
                   [f'{name}.{function}' for name, functions in (
                       ('lease', ('find_issue', 'parse_table', 'live')),
                       ('triage', ('issues', 'ready', 'untriaged', 'for_owner', 'author_login',
                                   'severity_word', 'LEVELS', 'priority_for', 'not_before',
                                   'set_filed_priority', '_issue_from_node', 'CLEANUP_TITLE')),
                       ('deps', ('graph', 'refs', 'read_refusals', 'merged_parts', 'refusals',
                                 'read_refusals_of', 'edges_and_withheld', 'Failure',
                                 'waiting_graph')),
                       ('trust', ('load_trust', 'item', 'acceptance', 'TRUSTED', 'ACCEPTED',
                                  'author_trusted', 'wait_trust')),
                       ('ruling', ('asks', 'LABEL', 'OWNER_HOLD', 'HOLD')))
                    for function in functions
                    if not hasattr(getattr(loaded, name), function)]
                   + sorted({'labels', 'lease', 'trust'} - set(loaded.settings)), [])

            def limit_of(text):
                set_policy()
                with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'a', encoding='utf-8') as f:
                    f.write(text)
                try:
                    return module.load_policy()['starts_per_day']
                except module.Error as err:
                    return str(err).split(': ', 1)[1]

            with scratch():
                unnamed = limit_of('')
                del os.environ['AGENT_WORKFLOW_ORCHESTRATOR']
                builtin = module.load_policy(announce=False)['starts_per_day']
                expect('policy starts_per_day default', (unnamed, builtin), (200, 200))
            with scratch():
                expect('policy starts_per_day read',
                       (limit_of('[pass]\nstarts_per_day = 7\n'),
                        limit_of('[pass]\nstarts_per_day = 0\n')), (7, 0))
                expect('policy starts_per_day refused',
                       [limit_of(f'[pass]\nstarts_per_day = {value}\n')
                        for value in ('-1', 'true', '"5"')],
                       ['starts_per_day must be an integer at least 0'] * 3)

            stable_script = os.path.join(detached, 'script', 'stable_worktree')

            def answer(out='', err='', code=0, timed_out=False):
                return lambda _argv: (code, out, err, timed_out)

            runs_in_it = answer('not moved: ses_x runs in it\n', code=1)

            def moving(moved, queue=(), waits=True):
                """A pass in a world with one repository that qualifies."""
                with scratch():
                    state_with(queue=list(queue))
                    if waits:
                        hand_off(a)
                    return once(Commands({('move',): moved}), Allowance(world=World(*one)))

            def warned(result):
                return [part for part in result.parts if part.startswith(('move-', 'not-moved'))]

            r = moving(answer(f'already at {"0" * 40}\n'))
            expect('pass move already at',
                   (r.commands.made()[:1], r.commands.moves, warned(r), seats_of(r)),
                   ([('junior-start', a)], [[sys.executable, stable_script, 'move']], [], one))

            r = moving(answer(f'moved {"1" * 40} to {"2" * 40}\n'))
            expect('pass move ends it when the checkout moved',
                   (r.code, r.commands.calls, r.gh.calls, r.parts[-1]),
                   (0, [], [], f'checkout-moved {"1" * 12} {"2" * 12}'))

            r = moving(answer('not moved: it is on branch x\n', code=1))
            expect('pass move on a branch', (r.commands.calls, r.parts[-1]), ([], 'on-branch'))

            r = moving(runs_in_it, queue=[queued_entry('p')])
            expect('pass move reports not-moved and goes on',
                   (r.commands.made()[:2], seats_of(r), 'checkout-behind' in r.parts,
                    'not-moved (ses_x runs in it)' in r.parts, len(r.commands.moves)),
                   ([('junior-start', a), ('drain',)], one, False, True, 1))

            r = moving(runs_in_it, waits=False)
            expect('pass move reports not-moved and goes on with nothing waiting',
                   (seats_of(r), warned(r)), (one, ['not-moved (ses_x runs in it)']))

            got = []
            for moved in (answer('not moved: it has changes: M a, M b\n', code=1),
                          answer(err='x\nstable_worktree: boom\n', code=1),
                          answer(code=2)):
                r = moving(moved)
                got.append((r.commands.calls, r.gh.calls, r.parts[-1]))
            expect('pass move ends it on changes and failures', got,
                   [([], [], 'checkout-changed (M a, M b)'), ([], [], 'move-failed (boom)'),
                    ([], [], 'move-failed (exit 2)')])

            r = moving(answer('not moved: it is one of the worktrees\n', code=1))
            expect('pass move goes on when not moved for another reason',
                   (r.commands.made()[:1], warned(r)),
                   ([('junior-start', a)], ['not-moved (it is one of the worktrees)']))

            failed_fetch = 'stable_worktree: git fetch: boom\n'
            got = []
            for out, code in ((f'already at {"0" * 40}\n', 0),
                              ('not moved: ses_x runs in it\n', 1)):
                r = moving(answer(out, failed_fetch, code))
                got.append((r.commands.made()[:1], warned(r)))
            expect('pass move warns', got,
                   [([('junior-start', a)], ['move-warned (git fetch: boom)']),
                    ([('junior-start', a)], ['not-moved (ses_x runs in it)',
                                           'move-warned (git fetch: boom)'])])

            r = moving(answer(code=-2, timed_out=True))
            expect('pass move time limit', (r.commands.calls, r.gh.calls, r.parts[-1]),
                   ([], [], 'move-timeout'))

            got = []
            for out, code in ((f'already at {"0" * 40}\n', 0),
                              ('not moved: ses_x runs in it\n', 1),
                              (f'moved {"1" * 40} to {"2" * 40}\n', 0)):
                r = moving(answer('modes-restored 24\n' + out, code=code))
                got.append((r.commands.made()[:1], 'modes-restored 24' in r.parts))
            expect('pass move restored modes', got,
                   [([('junior-start', a)], True)] * 2 + [([], True)])
            expect('pass move restored modes and moved', r.parts[-1],
                   f'checkout-moved {"1" * 12} {"2" * 12}')
            r = moving(answer('modes-restored 2\n', code=-2, timed_out=True))
            expect('pass move restored modes, then the time limit', r.parts[-2:],
                   ['modes-restored 2', 'move-timeout'])

            def stuck(*lines):
                """`not_moved_since` over a `pass.log` of `lines`, each `(minutes ago, why)`, or
                text as it is."""
                with scratch():
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), 'pass.log'), 'w',
                              encoding='utf-8') as f:
                        for line in lines:
                            if not isinstance(line, str):
                                minutes, why = line
                                part = '' if why is None else f' \u00b7 not-moved ({why})'
                                line = (f'{ago(minutes=minutes)} pass: started 0{part}'
                                        ' \u00b7 seat-slots')
                            f.write(line + '\n')
                    return not_moved_since(junior, module)

            runs_a, runs_b = 'ses_a runs in it', 'ses_b runs in it'
            expect('checkout not moved',
                   stuck((31, runs_a), (15, runs_a), '', (0, runs_b)),
                   (ago(minutes=31), runs_b))
            expect('checkout not moved: the lines of a hold say nothing of it',
                   [stuck((31, runs_a), f'{ago(minutes=15)} {said}', (0, runs_b)) for said in
                    (f'ORCHESTRATOR {PROVIDER_ROUTES} token-pass: x; nothing starts on it until it '
                     'answers or flash_host changes', 'provider token-pass answers')],
                   [(ago(minutes=31), runs_b)] * 2)
            expect('checkout not moved',
                   [stuck((30, runs_a), (0, runs_b)),
                    stuck((90, runs_a), (60, None), (31, runs_a), (0, runs_b)),
                    stuck((90, runs_a), (60, None), (30, runs_a), (0, runs_b)),
                    stuck((40, runs_a), (0, None)),
                    stuck(f'x pass: started 0 \u00b7 not-moved ({runs_a})', (0, runs_b)),
                    stuck((40, runs_a), f'x pass: started 0 \u00b7 not-moved ({runs_a})')],
                   [None, (ago(minutes=31), runs_b), None, None, None, None])
            with scratch():
                expect('checkout not moved', not_moved_since(junior, module), None)

            def branched(*ends):
                """`on_branch_since` after passes with these `ends`, five minutes apart."""
                with scratch():
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), 'pass.log'), 'w',
                              encoding='utf-8') as f:
                        for at, end in zip(range(5 * len(ends), 0, -5), ends):
                            f.write(f'{ago(minutes=at)} {end}\n')
                    return on_branch_since(module)

            ended, went_on = 'pass: started 0 \u00b7 on-branch', 'pass: started 1'
            expect('checkout on a branch since',
                   [branched(), branched(ended), branched(ended, went_on),
                    branched(ended, went_on, ended, 'provider token-pass answers', ended),
                    branched('pass: started 0 \u00b7 on-branch \u00b7 seat-slots')],
                   [None, ago(minutes=5), None, ago(minutes=15), None])

            def changed(*ends):
                """`checkout_changed` after passes with these `ends`, five minutes apart."""
                with scratch():
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), 'pass.log'), 'w',
                              encoding='utf-8') as f:
                        for at, end in zip(range(5 * len(ends), 0, -5), ends):
                            f.write(f'{ago(minutes=at)} {end}\n')
                    return checkout_changed(module)

            ends_a, ends_b = (f'pass: started 0 \u00b7 checkout-changed (M {name})'
                              for name in 'ab')
            expect('checkout changed',
                   [changed(), changed(ends_a), changed(ends_a, went_on),
                    changed(went_on, ends_a, 'provider token-pass answers', ends_b),
                    changed('pass: started 0 \u00b7 checkout-changed')],
                   [None, (1, ago(minutes=5), 'M a'), None, (2, ago(minutes=15), 'M b'),
                    (1, ago(minutes=5), 'files not named')])

            got = []
            for options in ({'paused': True}, {'checkout': branch}, {'dry': True}):
                with scratch():
                    if options.pop('paused', False):
                        state_with(gate={'state': 'paused', 'since': ago(hours=1)})
                    hand_off(a)
                    got.append(once(**options).commands.moves)
            expect('pass move not run when paused, on a branch or dry', got, [[], [], []])

            got = []
            for before, meanwhile in (
                    ({'rows': 4}, {}),
                    ({}, {'gate': {'state': 'paused', 'since': ago(minutes=1)}})):
                with scratch():
                    state_with(**before)
                    hand_off(a)

                    def slow_move(argv, meanwhile=meanwhile):
                        state_with(**meanwhile)
                        return answer(f'already at {"0" * 40}\n')(argv)

                    r = once(Commands({('move',): slow_move}))
                    got.append((r.commands.made()[:1], r.parts[-1] == 'paused'))
            expect('pass move reads the state again', got,
                   [([('junior-start', a)], False), ([], True)])

            def real_worktree():
                """This checkout's `script/stable_worktree`, with no `__pycache__` left."""
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stable_worktree')
                saved_bytecode, sys.dont_write_bytecode = sys.dont_write_bytecode, True
                try:
                    loader = importlib.machinery.SourceFileLoader('pass_stable_worktree', path)
                    loaded = importlib.util.module_from_spec(
                        importlib.util.spec_from_loader(loader.name, loader))
                    loader.exec_module(loaded)
                finally:
                    sys.dont_write_bytecode = saved_bytecode
                return loaded

            with scratch() as home:
                origin = os.path.join(home, 'origin.git')
                work = os.path.join(home, 'work')
                clone = os.path.join(home, 'clone')

                def commit():
                    git('-C', work, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                        'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x')
                    git('-C', work, 'push', '-q', 'origin', 'main')
                    return git('-C', work, 'rev-parse', 'HEAD')

                git('init', '-q', '--bare', '-b', 'main', origin)
                git('init', '-q', '-b', 'main', work)
                git('-C', work, 'remote', 'add', 'origin', origin)
                commit()
                git('clone', '-q', origin, clone)
                git('-C', clone, 'checkout', '-q', '--detach')
                worktree = real_worktree()
                worktree.ROOT = clone

                def real_command(given):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = worktree.run(
                            given[2], env={'XDG_STATE_HOME': os.environ['XDG_STATE_HOME']},
                            table=worktree.ALONE, pid=50)
                    return code, out.getvalue(), err.getvalue(), False

                def real_pass(at=now, answers=None):
                    hand_off(a)
                    return once(Commands({('move',): real_command, **(answers or {})}),
                                Allowance(world=World(*one)), at=at, checkout=clone)

                r = real_pass()
                expect('pass real move goes on', (r.commands.made()[:1], warned(r)),
                       ([('junior-start', a)], []))
                head = commit()
                before = git('-C', clone, 'rev-parse', 'HEAD')
                r = real_pass()
                expect('pass real move moves',
                       (r.parts[-1], git('-C', clone, 'rev-parse', 'HEAD')),
                       (f'checkout-moved {before[:12]} {head[:12]}', head))
                git('-C', clone, 'checkout', '-q', 'main')
                before, head = git('-C', clone, 'rev-parse', 'HEAD'), commit()
                r = real_pass()
                expect('pass real move detaches a clean main',
                       (r.parts[-1], checkout_word(clone)),
                       (f'checkout-moved {before[:12]} {head[:12]}', None))
                git('-C', clone, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                    'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'own')
                git('-C', clone, 'checkout', '-q', '-B', 'main')
                r = real_pass()
                expect('pass real move keeps a main with its own commit',
                       (r.parts[-1], checkout_word(clone)), ('on-branch', 'on-branch'))
                tracked = os.path.join(clone, 'f')
                with open(os.path.join(work, 'f'), 'w', encoding='utf-8') as f:
                    f.write('x\n')
                git('-C', work, 'add', 'f')
                commit()
                git('-C', clone, 'fetch', '-q', 'origin')
                git('-C', clone, 'checkout', '-q', '--detach', 'origin/main')
                os.chmod(tracked, 0o755)
                r = real_pass()
                expect('pass real move restores a mode and starts work',
                       (r.commands.made()[:1], warned(r), 'modes-restored 1' in r.parts,
                        os.stat(tracked).st_mode & 0o111),
                       ([('junior-start', a)], [], True, 0))
                with open(tracked, 'w', encoding='utf-8') as f:
                    f.write('changed\n')
                os.chmod(tracked, 0o755)
                told = []
                for minutes in (5, 10, 15):
                    r = real_pass(at=later(minutes))
                    told.append((r.commands.calls, r.parts[-1],
                                 [line for line in r.lines if 'ORCHESTRATOR' in line]))
                ended = 'checkout-changed (M f)'
                line = CHANGED_TEXT.format(stamp(later(5)), 'M f')
                expect('pass real move names a changed file, and the second in a row reports it',
                       told, [([], ended, []),
                              ([], ended, [f'{stamp(later(10))} ORCHESTRATOR {line}']),
                              ([], ended, [])])
                expect('pass real move leaves the content',
                       (checkout_changed(module), git('-C', clone, 'diff', '--numstat')),
                       ((3, stamp(later(5)), 'M f'), '1\t1\tf'))
                git('-C', clone, 'checkout', '-q', '--force', 'HEAD')
                commit()
                state_with()
                state = module.snapshot()
                state['rows'].append({'session': 'ses_live', 'owner': 'o', 'lane': 'l',
                                      'pid': os.getpid(), 'dir': clone})
                module.save_state(module.default_state_path(), state)
                said = []

                def real_make(given):
                    answered = real_command(given)
                    said.append(answered[1])
                    return answered

                r = real_pass(at=later(45), answers={('make',): real_make})
                root = said[0].removeprefix('worktree ').strip() if said else ''
                expect('pass real move held by a session',
                       (warned(r), seats_of(r), os.path.isdir(root),
                        [(call[1], call[3]) for call in r.commands.calls if call[2] == 'start']),
                       (['not-moved (ses_live runs in it)'], one, True,
                        [(os.path.join(root, 'script', 'opencode_junior'), root)]))

            # -- the sweep --

            swept_session = 'ses_' + 'v' * 26
            sweep_brief = 'sweep the board\n'

            def sweep_started(_argv):
                """`start` for a sweep, which writes its ledger row."""
                launch_row(swept_session)
                return 0, f'session {swept_session}\nstate /s\n', '', False

            def sweep_commands(answer=sweep_started):
                return Commands({('start', detached): answer})

            def brief_path():
                return os.path.join(folder(module), 'pass-briefs', 'sweep.md')

            def sweep_argv():
                return [sys.executable, script, 'start', detached, brief_path(), '--agent',
                        'shepherd', '--parent', 'none', '--detach']

            def lose_ledger():
                """Put a directory where the ledger is, which cannot be read."""
                path = ids.default_ledger()
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(path)
                os.makedirs(path)

            for minutes in (None, 61):
                with scratch(swept=minutes):
                    r = once(sweep_commands())
                    expect(f'sweep due (previous {minutes})',
                           (r.code, r.commands.calls, contents(brief_path()), mode(brief_path()),
                            f'sweep {swept_session}' in r.lines,
                            f'sweep {swept_session}' in r.parts, memory()['sweep'],
                            memory()['starts']),
                           (0, [sweep_argv()], sweep_brief, 0o600, True, True,
                            {'at': stamp(now)}, [stamp(now)]))

            def live_row():
                module.save_state(module.default_state_path(),
                                  {'rows': [dict(row('o'), session=previous)], 'queue': [],
                                   'last_prune': None})

            def queued_sweep():
                entry = queued_entry('o')
                entry['args'].update(agent='shepherd', pull_request=None)
                state_with(queue=[entry])

            def not_due(label, word, minutes=120, arrange=lambda: None, lock=False):
                """A dry run names `word`, and a real pass over the same state starts no sweep."""
                with scratch(swept=minutes):
                    arrange()
                    lock_path = junior.session_path(previous, '.lock')
                    with held(lock_path) if lock else contextlib.nullcontext():
                        waits = {('drain',): lambda _argv: (0, 'orchestrator: queued 1 (x)\n')}
                        dry = once(dry=True)
                        r = once(Commands(waits))
                    expect(f'sweep not due: {label}',
                           ([line for line in dry.lines if line.startswith('skip sweep ')],
                            [call for call in r.commands.calls if call[2] == 'start'],
                            f'{word} 1' in r.parts),
                           ([] if word == 'sweep-later' else [f'skip sweep {word}'], [],
                            word != 'sweep-later'))

            not_due('59 minutes', 'sweep-later', minutes=59)
            not_due('a live row', 'sweep-runs', arrange=live_row)
            not_due('a held session lock', 'sweep-runs', lock=True)
            not_due('a queued entry', 'sweep-queued', arrange=queued_sweep)
            not_due('an attempt 5 minutes ago', 'sweep-rests',
                    arrange=lambda: remember(sweep={'at': ago(minutes=5)}))
            not_due('a start that does not parse', 'sweep-unread', minutes=None,
                    arrange=lambda: launch_row(previous, start='x'))
            not_due('a start in the future', 'sweep-unread', minutes=-2)

            documented = re.search(r'^  ```\n(  python3 -c .*?)^  ```$', contents(skill),
                                   re.MULTILINE | re.DOTALL)
            with scratch(swept=None):
                old, newer, watch = ('ses_' + letter * 26 for letter in 'xyz')
                launch_row(old, 180)
                launch_row(newer, 90)
                junior.write_state(junior.session_path(newer, '.json'), {'pull_request': None})
                launch_row(watch, 30)
                junior.write_state(junior.session_path(watch, '.json'),
                                   {'pull_request': 'o/r#7'})
                launch_row('ses_' + 'q' * 26, 5, agent_type=None)
                launch_row('ses_' + 'r' * 26, 4, harness='claude-code')
                words = shlex.split(textwrap.dedent(documented[1])) if documented else []
                command_line = [sys.executable, *words[1:3], ids.default_ledger(),
                                os.path.dirname(junior.session_path(old, '.json'))]
                said = subprocess.run(command_line, capture_output=True, text=True).stdout
                found = previous_sweep(junior)
                expect('sweep row as the skill finds it',
                       (found and found[0]['handle'], said and json.loads(said)['handle']),
                       (newer, newer))
                launch_row('not-a-session', 1)
                found = previous_sweep(junior)
                expect('sweep row as the skill finds it: a handle that is no session',
                       found and found[0]['handle'], newer)

            with scratch(swept=None):
                lose_ledger()
                hand_off(a)
                r = once()
                expect('sweep ledger unreadable',
                       (r.code, r.commands.calls,
                        (read('pass.log') or '').startswith(f'{stamp(now)} pass: failed ')),
                       (1, [], True))

            with scratch(swept=None):
                state_with(rows=3)
                r = once(sweep_commands(), Allowance(world=World(*one)))
                expect('sweep before seats', (r.commands.calls, r.parts[-1]),
                       ([sweep_argv()], 'seat-slots'))

            with scratch(swept=None):
                commands = sweep_commands()
                once(commands)
                once(commands, at=later(5))
                expect('sweep second pass', commands.calls, [sweep_argv()])

            with scratch(swept=None):
                commands = sweep_commands(refuse('nope'))
                r = once(commands)
                first = ('sweep-failed 1 (nope)' in r.parts, memory()['starts'])
                r = once(commands, at=later(5))
                expect('sweep refused',
                       (first, len(commands.calls), 'sweep-rests 1' in r.parts),
                       ((True, []), 1, True))

            with scratch(swept=None):
                hand_off(a)

                def lose_then_start(argv):
                    lose_ledger()
                    return started(argv)

                r = once(Commands({('junior-start', a): lose_then_start}))
                expect('sweep ledger lost midway',
                       (r.code, r.commands.made(), f'junior {a} o/r#3' in r.parts,
                        'sweep-ledger-unread 1' in r.parts),
                       (0, [('junior-start', a)], True, True))

            got = []
            for waits in (True, False):
                with scratch(swept=None):
                    if waits:
                        hand_off(a)
                    r = once(Commands({('move',): runs_in_it}), Allowance(world=World(*one)))
                    got.append(([call[call.index('--agent') + 1]
                                 for call in r.commands.calls if '--agent' in call],
                                'checkout-behind' in r.parts))
            expect('sweep checkout behind', got, [(['shepherd', 'repo-owner'], False)] * 2)

            got = []
            for label, answered, limit, starts, waits in (
                    ('at the daily limit', True, 1, [ago(hours=1)], False),
                    ('a hand-off takes the last start', True, 1, [], True),
                    ('credit refused', False, None, [], False),
                    ('a hand-off takes the credit', False, None, [], True)):
                with scratch(answered=answered, swept=None):
                    set_policy(limit=limit)
                    remember(starts=starts)
                    if label == 'credit refused':
                        refused_answer()
                    if waits:
                        hand_off(a)
                    r = once(sweep_commands())
                    got.append([call[2] for call in r.commands.calls])
            expect('sweep limits', got, [[], ['junior-start'], [], ['junior-start']])

            def folder_bytes():
                found = {}
                for directory, _directories, files_in in os.walk(folder(module)):
                    for name in files_in:
                        with open(os.path.join(directory, name), 'rb') as f:
                            found[os.path.join(directory, name)] = f.read()
                return found

            got = []
            for minutes, kept in ((None, {}), (120, {'sweep': {'at': ago(minutes=5)}})):
                with scratch(swept=minutes):
                    remember(**kept)
                    state_with()
                    module.snapshot()
                    before = folder_bytes()
                    r = once(dry=True)
                    got.append((r.lines[:-1], r.commands.calls, folder_bytes() == before,
                                os.path.exists(brief_path())))
            expect('sweep dry run', got,
                   [(['would sweep'], [], True, False),
                    (['skip sweep sweep-rests'], [], True, False)])

            with scratch(swept=None):
                state_with(rows=3)
                hand_off(a)
                r = once(sweep_commands())
                expect('sweep needs a slot', r.commands.made(), [('junior-start', a)])

            with scratch(swept=None):
                r = once(sweep_commands(refuse('nope')), Allowance(world=World(*one)))
                expect('sweep refused ends the pass', r.commands.calls, [sweep_argv()])

            with scratch(answered=False, swept=None):
                r = once(sweep_commands(), Allowance(world=World(*one)))
                expect('sweep takes the credit', r.commands.calls, [sweep_argv()])

            with scratch(swept=None):
                entry = queued_entry()
                entry['args'].update(agent='shepherd', pull_request='o/r#7')
                state_with(queue=[entry])
                expect('sweep due beside a queued watch run',
                       'would sweep' in once(dry=True).lines, True)

            # -- the watch runs --

            watch_numbers = itertools.count()

            def watch_start(_argv):
                return 0, f'session ses_{next(watch_numbers):026}\nstate /s\n', '', False

            def start_adding_row(argv):
                """`watch_start` that also adds the live row that a start adds."""
                state = module.snapshot()
                state['rows'].append(row('none'))
                module.save_state(module.default_state_path(), state)
                return watch_start(argv)

            def watching(answer=watch_start, world=(), **options):
                commands = Commands({('start', detached): answer, **options.pop('answers', {})})
                return once(commands, Allowance(world=World(*world)), **options)

            def watch_policy(**options):
                set_policy(**{'slots': 16, 'per_owner': 16, **options})

            def pr(number, repository='nifeos/r'):
                return f'{repository}#{number}'

            def asks(*numbers):
                return [f'WAITING watch {pr(number)}' for number in numbers]

            def source(name, lines, minutes=30, code=0, agent='shepherd', **fields):
                """An ended run whose last message has `lines`."""
                said = ''.join(line + '\n' for line in lines)
                ran(name, minutes=minutes, code=code, agent=agent,
                    summary=f'session {sid(name)}\nexit {code}\nlog /l\n\n{said}', **fields)

            def runner(name, number, started, **fields):
                """An ended run that names a pull request and asks for nothing."""
                ran(name, minutes=5, agent='shepherd', pull_request=pr(number),
                    started=started, **fields)

            def watched(result):
                """The pull requests that `start` was run for, in order."""
                return [call[-1] for call in result.commands.calls
                        if call[2] == 'start' and '--pull-request' in call]

            def watch_brief(number):
                return os.path.join(folder(module), 'pass-briefs',
                                    f'watch--nifeos--r--{number}.md')

            def watch_argv(number):
                return [sys.executable, script, 'start', detached, watch_brief(number), '--agent',
                        'shepherd', '--parent', 'none', '--detach', '--pull-request', pr(number)]

            def refused_part(result):
                return [part for part in result.parts if part.startswith('watch-refused')]

            def trial_pass(said='event o/r#7 trial-started\n', code=0, err='', timed_out=False,
                           dry=False, slots=16, limit=None, unowned=0, per_owner=16, **pair):
                """What a pass with one pair of the trial does: its calls of `trial_review.py`, the
                parts of its line that name the trial and the starts that it counted."""
                with scratch():
                    watch_policy(slots=slots, limit=limit, per_owner=per_owner)
                    if unowned:
                        module.save_state(module.default_state_path(), {
                            'rows': [row('none') for _ in range(unowned)], 'queue': [],
                            'last_prune': None})
                    path = os.path.join(folder(module), 'trial', 'pairs.json')
                    module.save_state(path, {'pairs': [{
                        'pull_request': 'o/r#7', 'pid': None, 'held': None, 'timeout': 60,
                        'failed_at': None, 'tries': 0, 'comment': None, 'score': None, **pair}]})
                    r = watching(dry=dry, answers={('next',): lambda _argv: (
                        code, said, err, timed_out)})
                    return ([call for call in r.commands.calls if 'trial_review.py' in call[1]],
                            [part for part in r.parts if 'trial' in part],
                            len(memory()['starts']))

            trial = [[sys.executable, os.path.join(detached, 'script', 'trial_review.py'), 'next']]
            expect('trial review started', trial_pass(), (trial, ['trial review o/r#7'], 1))
            expect('trial review waits', trial_pass('trial waits: no row\n'),
                   (trial, ['trial-waits 1 (trial waits: no row)'], 0))
            expect('trial review failed', trial_pass('', 1, 'trial_review: bad\n'),
                   (trial, ['trial-failed 1 (trial_review: bad)'], 0))
            expect('trial review timeout', trial_pass('', timed_out=True),
                   (trial, ['trial-timeout 1'], 1))
            expect('trial review dry', trial_pass(dry=True),
                   ([], ['trial review'], 0))
            expect('trial review not due',
                   [trial_pass(comment='u'), trial_pass(slots=1), trial_pass(limit=0)],
                   [([], [], 0)] * 3)
            expect('trial review owner cap',
                   [trial_pass(unowned=15, slots=32, per_owner=16),
                    trial_pass(unowned=14, slots=32, per_owner=16)],
                   [([], ['trial-waits 1 (owner cap)'], 0),
                    (trial, ['trial review o/r#7'], 1)])

            with scratch(swept=55):
                watch_policy()
                source('w', asks(1, 2, 1), minutes=50)
                first = watching()
                said = [f'watch ses_{number:026} {pr(number + 1)}' for number in range(2)]
                expect('watch started',
                       (first.commands.calls, contents(watch_brief(1)), contents(watch_brief(2)),
                        mode(watch_brief(1)), first.lines[:-1], first.parts[-3:],
                        memory()['starts']),
                       ([watch_argv(1), watch_argv(2)], f'watch {pr(1)}\n', f'watch {pr(2)}\n',
                        0o600, said, said + ['idle-skipped 1 (no-ended-senior)'],
                        [stamp(now)] * 2))
                runner('x', 1, ago(minutes=40))
                runner('y', 2, ago(minutes=40))
                expect('watch started', watched(watching()), [])

            with scratch(swept=55):
                watch_policy()
                source('a', [f'**WAITING watch {pr(1)}**', f'- WAITING watch {pr(2)}',
                             f'`WAITING watch {pr(3)}`', '**WAITING watch:** none.',
                             f'it said WAITING watch {pr(4)} before'])
                r = watching()
                expect('watch line forms', (watched(r), refused_part(r)),
                       ([pr(1), pr(2), pr(3)], []))

            with scratch(swept=55):
                watch_policy()
                source('a', ['WAITING watch otherorg/r#1', f'WAITING watch {pr(2)} PLANTED',
                             'WAITING watch nifeos/r#07', 'WAITING watch nifeos/r#1234567890',
                             'WAITING watch https://github.com/nifeos/r/issues/5'])
                r = watching()
                text = r.out + r.err + (read('pass.log') or '')
                expect('watch lines refused',
                       (refused_part(r), r.commands.calls,
                        [word for word in ('otherorg', 'PLANTED', 'nifeos/r', 'github.com')
                         if word in text],
                        os.path.exists(os.path.join(folder(module), 'pass-briefs'))),
                       (['watch-refused 5'], [], [], False))

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1), minutes=40, agent='senior-engineer', pull_request=pr(1))
                source('b', asks(2), minutes=39, agent='lane', pull_request=pr(2))
                source('c', asks(4), minutes=38, agent='senior-engineer', pull_request=pr(3))
                source('d', [f'WAITING watch {pr(5, "nifeos/s")}',
                             f'WAITING watch {pr(6, "nifeos/t")}'],
                       minutes=37, agent='senior-engineer', issue='nifeos/s#9')
                source('e', asks(7), minutes=36, agent='lane')
                source('f', asks(8), minutes=35, agent='repo-owner')
                source('g', asks(9), minutes=34, agent='junior-engineer')
                r = watching()
                expect('watch senior', (watched(r), refused_part(r)),
                       ([pr(1), pr(2), pr(5, 'nifeos/s')], ['watch-refused 3']))

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1, 2), pull_request=pr(1))
                r = watching()
                expect('watch shepherd of a pull request', (watched(r), refused_part(r)),
                       ([pr(1)], ['watch-refused 1']))

            got = []
            for label, swept, minutes, code, began in (
                    ('exit 1', 55, 30, 1, None), ('exit null', 55, 30, None, None),
                    ('121 minutes', 130, 121, 0, None),
                    ('before the sweep', 20, 30, 0, None),
                    ('a sweep start that does not parse', None, 30, 0, 'x'),
                    ('120 minutes', 130, 120, 0, None)):
                with scratch(swept=swept):
                    watch_policy()
                    if began is not None:
                        launch_row(previous, start=began)
                    if swept == 130:
                        remember(sweep={'at': ago(minutes=10)})
                    source('a', asks(1), minutes=minutes, code=code)
                    r = watching()
                    got.append((label, watched(r), 'sweep-rests 1' in r.parts))
            expect('watch stale', got,
                   [('exit 1', [], False), ('exit null', [], False), ('121 minutes', [], True),
                    ('before the sweep', [], False),
                    ('a sweep start that does not parse', [], False),
                    ('120 minutes', [pr(1)], True)])

            def stays_queued(_argv):
                """What `drain` says of an entry that stays queued."""
                return 0, 'orchestrator: queued 1 (x)\n'

            def a_queued_entry():
                entry = queued_entry('o')
                entry['args'].update(agent='lane', pull_request=pr(1))
                state_with(queue=[entry])

            def a_starting_hand_off():
                junior.write_state(junior.session_path(a, junior.HAND_OFF_STARTING),
                                   {'session': a, 'pull_request': pr(1)})

            def dropped(arrange=lambda: None, lock=None):
                """The pull requests that a pass starts for one line, after `arrange`."""
                with scratch(swept=55):
                    watch_policy()
                    source('a', asks(1))
                    arrange()
                    with held(lock()) if lock else contextlib.nullcontext():
                        return watched(watching(answers={('drain',): stays_queued}))

            def a_running_run():
                ran('b', status='running', ended=None, exit=None, agent='junior-engineer',
                    pull_request=pr(1), started=ago(hours=5))

            def a_later_run(seconds):
                ran('b', code=1, agent='lane', pull_request=pr(1),
                    started=stamp(now - datetime.timedelta(minutes=30, seconds=seconds)))

            expect('watch dropped',
                   [dropped(a_running_run, lambda: junior.session_path(sid('b'), '.lock')),
                    dropped(lambda: a_later_run(0)), dropped(a_queued_entry),
                    dropped(lambda: hand_off(a, pull_request=pr(1)),
                            lambda: junior.session_path(senior, '.lock')),
                    dropped(a_starting_hand_off),
                    dropped(lock=lambda: junior.session_path(sid('a'), '.lock')),
                    dropped(lambda: a_later_run(1))],
                   [[], [], [], [], [], [], [pr(1)]])

            with scratch(swept=55):
                watch_policy(slots=32, per_owner=32)
                source('a', asks(*range(1, 12)))
                r = watching()
                first = (watched(r), 'watch-over-limit 1' in r.parts)
                for number, name in enumerate('mnopqrstuv', 1):
                    runner(name, number, ago(minutes=20))
                expect('watch limits', (first, watched(watching())),
                       (([pr(number) for number in range(1, 11)], True), []))

            got = []
            for per_owner, rows, lines, answer in (
                    (1, 0, 2, watch_start), (3, 1, 2, watch_start), (4, 0, 5, start_adding_row)):
                with scratch(swept=55):
                    watch_policy(per_owner=per_owner)
                    if rows:
                        only_row(row('none'))
                    source('a', asks(*range(1, lines + 1)))
                    r = watching(answer)
                    got.append((len(watched(r)), 'watch-owner-cap 1' in r.parts))
            expect('watch limits', got, [(0, True), (1, True), (3, True)])

            got = []
            for slots in (2, 1):
                with scratch(swept=55):
                    watch_policy(slots=slots)
                    source('a', asks(1, 2))
                    r = watching(world=one)
                    got.append((watched(r), len(r.commands.calls)))
            expect('watch limits', got, [([pr(1)], 1), ([], 0)])

            with scratch(swept=55):
                watch_policy(limit=2)
                remember(starts=[ago(hours=1)])
                source('a', asks(1, 2))
                expect('watch limits', watched(watching()), [pr(1)])

            with scratch(answered=False, swept=55):
                watch_policy()
                source('a', asks(1, 2), minutes=50)
                ran('8', minutes=40, code=1,
                    summary=f'session {sid("8")}\nexit 1\nerror provider.quota: x\n')
                r = watching()
                expect('watch limits', ('credit unproven' in r.parts, watched(r)),
                       (True, [pr(1)]))

            got = []
            for runs in (8, 7):
                with scratch(swept=55):
                    watch_policy()
                    source('a', asks(1))
                    for name in 'mnopqrst'[:runs]:
                        runner(name, 1, ago(hours=2))
                    runner('u', 1, ago(hours=25))
                    r = watching()
                    got.append((watched(r), f'watch-held 1 ({pr(1)})' in r.parts))
            expect('watch held', got, [([], True), ([pr(1)], False)])

            other_case = pr(1, 'nifeos/R')
            got = []
            with scratch(swept=55):
                watch_policy()
                source('a', [f'WAITING watch {pr(1)}', f'WAITING watch {other_case}'])
                got.append(watched(watching()))
            with scratch(swept=55):
                watch_policy()
                source('a', [f'WAITING watch {other_case}'])
                ran('b', status='running', ended=None, exit=None, agent='senior-engineer',
                    pull_request=pr(1))
                with held(junior.session_path(sid('b'), '.lock')):
                    got.append(watched(watching()))
            with scratch(swept=55):
                watch_policy()
                source('a', [f'WAITING watch {other_case}'])
                for name in 'mnopqrst':
                    runner(name, 1, ago(hours=2))
                got.append(watched(watching()))
            with scratch(swept=55):
                watch_policy()
                source('a', asks(1))
                watching(refuse('nope'))
                source('a', [f'WAITING watch {other_case}'])
                got.append(watched(watching()))
            expect('watch letter case', got, [[pr(1)], [], [], []])

            with scratch(swept=None):
                watch_policy()
                source('a', asks(1), minutes=0)
                r = once(sweep_commands(), Allowance(world=World(*one)))
                expect('watch and sweep', (r.commands.calls[0], watched(r)), (sweep_argv(), []))

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1))
                hand_off(a)
                r = watching(answers={('move',): runs_in_it}, world=one)
                expect('watch and sweep',
                       (r.commands.made()[0], watched(r),
                        [call[call.index('--repository') + 1]
                         for call in r.commands.calls if '--repository' in call],
                        'checkout-behind' in r.parts),
                       (('junior-start', a), [pr(1)], one, False))

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1))
                r = watching(world=one)
                expect('watch and sweep',
                       [next(word for word in ('--pull-request', '--repository') if word in call)
                        for call in r.commands.calls],
                       ['--pull-request', '--repository'])

            with scratch(swept=None):
                watch_policy()
                source('a', asks(1))
                r = once(dry=True)
                expect('watch and sweep',
                       [line for line in r.lines if line.startswith(('would sweep',
                                                                     'would watch'))],
                       ['would sweep'])

            def rest_the_sweep(minutes):
                """A sweep was tried ten minutes before the pass `minutes` from now."""
                kept = memory()
                kept['sweep'] = {'at': stamp(later(minutes - 10))}
                remember(**kept)

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1, 2), minutes=50)
                r = watching(refuse('nope'), world=one)
                expect('watch rests',
                       (len(r.commands.calls), f'watch-failed 1 ({pr(1)} nope)' in r.parts,
                        memory()['starts'], memory()['watches']),
                       (1, True, [], {pr(1): {'at': stamp(now)}}))
                rest_the_sweep(59)
                r = watching(at=later(59))
                expect('watch rests',
                       (watched(r), f'watch-rests 1 ({pr(1)})' in r.parts,
                        'sweep-rests 1' in r.parts),
                       ([pr(2)], True, True))
                rest_the_sweep(60)
                r = watching(at=later(60))
                expect('watch rests',
                       (watched(r), 'sweep-rests 1' in r.parts, memory()['watches']),
                       ([pr(1), pr(2)], True, {}))

            got = []
            for answer in (lambda _argv: (0, 'orchestrator: queued 1 (x)\n', '', False),
                           lambda _argv: (-2, '', '', True)):
                with scratch(swept=55):
                    watch_policy()
                    source('a', asks(1, 2))
                    r = watching(answer, world=one)
                    got.append((len(r.commands.calls), memory()['watches'],
                                len(memory()['starts']),
                                [part.split(' (')[0] for part in r.parts
                                 if part.startswith('watch-')]))
            expect('watch rests', got,
                   [(1, {}, 1, ['watch-queued 1']),
                    (1, {pr(1): {'at': stamp(now)}}, 1, ['watch-timeout 1'])])

            got = []
            for value in ([], {pr(1): {}}):
                with scratch(swept=55):
                    remember(watches=value)
                    r = watching()
                    got.append((r.code, r.commands.calls,
                                'cannot parse: not the record of a pass' in r.err))
            expect('watch damaged memory', got, [(1, [], True)] * 2)

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1, 2))
                state_with()
                module.snapshot()
                before = folder_bytes()
                r = watching(dry=True)
                expect('watch dry run',
                       (r.lines[:-1], r.commands.calls, folder_bytes() == before,
                        os.path.exists(os.path.join(folder(module), 'pass-briefs'))),
                       ([f'would watch {pr(1)}', f'would watch {pr(2)}'], [], True, False))

            with scratch(swept=55):
                watch_policy()
                source('a', asks(1))
                real_previous = previous_sweep

                def lost_for_the_watches(launcher):
                    if sys._getframe(1).f_code.co_name == 'watch_targets':
                        raise junior.Failure('lost')
                    return real_previous(launcher)

                globals()['previous_sweep'] = lost_for_the_watches
                try:
                    r = watching(world=one)
                finally:
                    globals()['previous_sweep'] = real_previous
                expect('watch ledger lost',
                       (r.code, 'watch-ledger-unread 1' in r.parts, r.commands.calls),
                       (0, True, []))

            # -- the holds --

            marker = 'PRIVATE-MARKER'
            title = 'Unattended passes hold this repository: two owner seats in a row failed'

            def seat_state(letter, minutes, code=1, head='', **fields):
                """The state of an ended seat of `o/r`, as a dict; `head` is a further line of
                the launcher's part of its summary."""
                state = {'session': sid(letter), 'status': 'ended', 'agent': 'repo-owner',
                         'repository': 'o/r', 'exit': code, 'ended': ago(minutes=minutes),
                         'summary': f'session {sid(letter)}\nexit {code}\n{head}\n\nlast\n'}
                state.update(fields)
                return state

            def answered(gap, **fields):
                """A run that was answered `gap` minutes before a seat that ended 100 ago."""
                state = seat_state('e', 100 + gap, 0, agent='lane', model='vercel/x')
                state.update(fields)
                return state

            def verdict(code, head='', lane=False, others=(), **fields):
                state = seat_state('a', 100, code, head, **fields)
                with_lane = {sid('a')} if lane else set()
                return seat_failed(junior, state, [state, *others], with_lane)

            expect('hold ends',
                   [verdict(1, session='nope'), verdict(1, session=None),
                    verdict(1, ended='x'), verdict(0),
                    *(verdict(code) for code in ('launcher error', 'signal SIGTERM', -9, 130,
                                                 137, 143))],
                   [None, None, None, False] + [None] * 6)
            expect('hold ends',
                   [verdict(1), verdict(2), verdict('odd'), verdict(None), verdict(True),
                    verdict(1, 'error provider.quota: spent'),
                    verdict(1, 'error provider.transport: reset'),
                    verdict(1, summary=f'session {sid("a")}\nexit 1\n\n'
                                       'error provider.invalid-request: quoted\n')],
                   [True, True, None, None, None, None, None, True])
            local = 'error unknown: Failed to execute statement'
            expect('hold ends',
                   [verdict(1, local), verdict(1, local, others=[answered(30)]),
                    verdict(1, summary='exit 1\nlog /l\nboom\n')],
                   [None, None, None])
            bad_request = 'error provider.invalid-request: too long'
            evidence = [answered(30)]
            expect('hold ends',
                   [verdict('timeout', lane=True, others=evidence),
                    verdict('timeout', others=evidence), verdict('timeout'),
                    verdict(1, bad_request, others=evidence), verdict(1, bad_request)],
                   [False, True, None, True, None])
            expect('hold ends',
                   [verdict('timeout', others=[other]) for other in (
                       answered(0), answered(60), answered(61), answered(-1),
                       answered(30, model='claude-code/claude-opus-5.6'),
                       answered(30, exit=1), answered(30, status='running'),
                       answered(30, session=sid('a')))],
                   [True, True, None, None, None, None, None, None])

            # a summary or an end that cannot be read says nothing and shows nothing
            expect('hold ends',
                   [verdict(1, summary=None),
                    verdict('timeout', others=[answered(30, ended='x')])],
                   [None, None])

            def in_a_row(*states, since=1000):
                found = failed_seats(junior, 'o/r', list(states), set(),
                                     now - datetime.timedelta(minutes=since))
                return ''.join(state['session'][4] for state in found)

            expect('hold two in a row',
                   [in_a_row(seat_state('b', 20), seat_state('a', 30)),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, 0), seat_state('c', 10)),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, 'signal SIGTERM'),
                             seat_state('c', 10)),
                    in_a_row(seat_state('a', 30)),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, 'signal SIGTERM')),
                    in_a_row(seat_state('d', 40), seat_state('a', 30), seat_state('b', 20))],
                   ['ab', '', 'ac', '', '', 'ab'])
            expect('hold two in a row',
                   [in_a_row(seat_state('a', 30), seat_state('b', 20), since=30),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, repository='o/s')),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, agent='lane')),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, status='running')),
                    in_a_row(seat_state('a', 30), seat_state('b', 20, ended='x'))],
                   [''] * 5)

            def failed_seat(name, minutes, code=1, repository='o/r', **fields):
                ran(name, minutes=minutes, code=code, agent='repo-owner', repository=repository,
                    **fields)

            def two_failed(repository='o/r'):
                """Two failed seats, past the rest of a failed one."""
                failed_seat('a', 200, repository=repository)
                failed_seat('b', 150, repository=repository)

            def held_since(repositories=None, since=None):
                return {'since': since or ago(days=3), 'repositories': repositories or {}}

            def hold_of(issue=None, since=None, tried=None):
                return {'since': since or ago(days=3), 'issue': issue, 'tried': tried}

            class Tracker(Allowance):
                """`gh` with issues: the query of a hold, the two writes and the read of one."""

                def __init__(self, *names, **fields):
                    super().__init__(world=World(*(names or one)), **fields)
                    self.issues, self.number = {}, 7
                    self.query_fails = self.post_fails = self.view_fails = None
                    self.field_fails = None
                    self.view_answer = self.on_post = self.on_view = None

                def add(self, number, name='o/r', **fields):
                    issue = {'number': number, 'title': title, 'viewerDidAuthor': True,
                             'state': 'open', 'closed_at': None}
                    issue.update(fields)
                    self.issues.setdefault(name, []).append(issue)

                def of_holds(self):
                    return [call for call in self.calls
                            if call[:2] == ('api', '-X')
                            or (call[0] == 'api' and call[1].startswith('repos/'))
                            or 'viewerDidAuthor' in call[-1]]

                def writes(self):
                    return [call for call in self.calls if call[:2] == ('api', '-X')]

                def __call__(self, *args):
                    if args[:2] == ('api', 'graphql') and 'viewerDidAuthor' in args[-1]:
                        self.calls.append(args)
                        if self.query_fails:
                            raise junior.Failure(self.query_fails)
                        owner, name = re.search(r'owner:"([^"]*)",name:"([^"]*)"',
                                                args[-1]).groups()
                        nodes = [{key: issue[key]
                                  for key in ('number', 'title', 'viewerDidAuthor')}
                                 for issue in self.issues.get(f'{owner}/{name}', ())
                                 if issue['state'] == 'open']
                        return json.dumps({'data': {'repository': {'issues': {'nodes': nodes}}}})
                    if args[:3] == ('api', '-X', 'POST'):
                        self.calls.append(args)
                        if self.on_post:
                            self.on_post()
                        if self.post_fails:
                            raise junior.Failure(self.post_fails)
                        if args[3].endswith('/comments'):
                            return '{}'
                        number, self.number = self.number, self.number + 1
                        self.add(number, args[3].split('/', 1)[1].rsplit('/', 1)[0])
                        return f'{number}\n'
                    if args[0] == 'api' and args[1].startswith('repos/'):
                        self.calls.append(args)
                        if self.on_view:
                            self.on_view()
                        if self.view_fails:
                            raise junior.Failure(self.view_fails)
                        if self.view_answer is not None:
                            return self.view_answer
                        _repos, owner, name, _issues, number = args[1].split('/')
                        return json.dumps(next(
                            issue for issue in self.issues[f'{owner}/{name}']
                            if issue['number'] == int(number)))
                    if args[:2] == ('api', 'graphql') and (
                            'query=' + shipped.triage.NATIVE_QUERY in args
                            or 'query=' + shipped.triage.SET_PRIORITY_MUTATION in args):
                        self.calls.append(args)
                        if 'query=' + shipped.triage.SET_PRIORITY_MUTATION in args:
                            if self.field_fails:
                                raise junior.Failure(self.field_fails)
                            return '{}'
                        given = dict(word.split('=', 1) for word in args if '=' in word)
                        owner, name = given['owner'], given['name']
                        number = int(given['number'])
                        field = {'id': 'F_priority', 'name': 'Priority',
                                 'options': [{'id': f'F_priority_{name}', 'name': name}
                                             for name in ('Urgent', 'High', 'Medium', 'Low')]}
                        return json.dumps({'data': {'repository': {
                            'owner': {'issueTypes': {'nodes': []},
                                      'issueFields': {'nodes': [field]}},
                            'issue': {'id': f'I_{owner}/{name}#{number}',
                                      'viewerCanSetFields': True,
                                      'issueType': None,
                                      'issueFieldValues': {'nodes': []}}}}})
                    if args[:2] == ('issue', 'comment'):
                        self.calls.append(args)
                        return ''
                    return super().__call__(*args)

            def table(*rows):
                return ('| session | ended (UTC) | exit |\n'
                        '|---|---|---|\n'
                        + ''.join(f'| `{sid(name)}` | {ago(minutes=minutes)} | {code} |\n'
                                  for name, minutes, code in rows)
                        + '\n`script/opencode_junior wait <session>` on that host prints what '
                          'each one said last.')

            def issue_body(*rows):
                return ('**Customer:** the maintainer of this repository\n'
                        '**Driver:** passes start no repository owner here until this issue is '
                        'closed\n'
                        '**Scope:** find why the seats below failed, and remove the cause\n'
                        '**Acceptance:** the cause is gone and this issue is closed\n'
                        '**Dependencies:** none\n'
                        '\n'
                        'The last two repository owner seats for this repository on one host '
                        'failed, so `script/orchestrator pass` there (nifeos/agent_workflow) '
                        'starts no more of them.\n'
                        '\n' + table(*rows) + '\n'
                        '\n'
                        'Close this issue once the cause is gone; passes then seat this '
                        'repository again. If two more seats fail after that, a pass opens a new '
                        'one.')

            query = ('query=query{repository(owner:"o",name:"r"){issues(states:OPEN,first:100,'
                     'orderBy:{field:CREATED_AT,direction:DESC}){nodes{number title '
                     'viewerDidAuthor}}}}')
            asked = ('api', 'graphql', '-f', query)
            viewed = ('api', 'repos/o/r/issues/7')
            both_rows = (('a', 200, 1), ('b', 150, 1))

            with scratch():
                two_failed()
                remember(holds=held_since({'o/gone': hold_of(3)}))
                gh = Tracker()
                r = once(gh=gh)
                expect('hold files one issue',
                       (gh.of_holds(), mode(os.path.join(folder(module), 'pass.json')),
                        memory()['holds'], seats_of(r), 'hold o/r#7' in r.lines,
                        [part for part in r.parts if part.startswith('hold')
                         or part.startswith('held')],
                        [dict(a.split('=', 1) for a in call if '=' in a).get('option')
                         for call in gh.calls
                         if 'query=' + shipped.triage.SET_PRIORITY_MUTATION in call],
                        [call[-1] for call in gh.calls if call[:2] == ('issue', 'comment')]),
                       ([asked,
                         ('api', '-X', 'POST', 'repos/o/r/issues', '-f', f'title={title}', '-f',
                          'body=' + issue_body(*both_rows), '--jq', '.number'),
                         viewed],
                        0o600, held_since({'o/gone': hold_of(3), 'o/r': hold_of(7)}), [], True,
                        ['hold 1 (o/r#7)', 'held 1 (o/r#7)'],
                        ['F_priority_High'],
                        ['Priority set to high: seat failures hold']))
                gh.calls = []
                r = once(gh=gh, at=later(5))
                expect('hold files one issue', (gh.of_holds(), seats_of(r)), ([viewed], []))

            with scratch():
                two_failed()
                remember(holds=held_since())
                gh = Tracker()
                gh.field_fails = 'gh: refused'
                r = once(gh=gh)
                expect('hold issue keeps its number when the field write is refused',
                       (memory()['holds']['repositories']['o/r']['issue'], seats_of(r),
                        [part for part in r.parts if part.startswith('hold-unprioritized')]),
                       (7, [], ['hold-unprioritized 1 (o/r#7)']))

            with scratch():
                ran('e', minutes=210)
                failed_seat('a', 200, 'timeout')
                failed_seat('b', 150)
                remember(holds=held_since())
                gh = Tracker()
                gh.add(9)
                gh.add(5)
                gh.add(3, viewerDidAuthor=False)
                gh.add(2, title='another')
                r = once(gh=gh)
                expect('hold updates the open one',
                       (gh.writes(), memory()['holds']['repositories']['o/r']['issue']),
                       ([('api', '-X', 'POST', 'repos/o/r/issues/5/comments', '-f',
                          'body=' + table(('a', 200, 'timeout'), ('b', 150, 1)))], 5))

            with scratch():
                two_failed()
                remember(holds=held_since())
                gh = Tracker()
                gh.add(3, viewerDidAuthor=False)
                once(gh=gh)
                expect('hold updates the open one',
                       ([call[3] for call in gh.writes()],
                        memory()['holds']['repositories']['o/r']['issue']),
                       (['repos/o/r/issues'], 7))

            # the previous sweep is in the future, so that none is due at the later passes
            with scratch(swept=-600):
                two_failed()
                remember(holds=held_since())
                gh = Tracker()
                first = once(gh=gh)
                second = once(gh=gh, at=later(5))
                expect('hold open',
                       (seats_of(first), seats_of(second), 'held 1 (o/r#7)' in second.parts),
                       ([], [], True))
                gh.issues['o/r'][0].update(state='closed', closed_at=stamp(later(6)))
                gh.calls = []
                r = once(gh=gh, at=later(10))
                expect('hold closed',
                       (seats_of(r), gh.of_holds(), memory()['holds']['repositories']['o/r'],
                        'hold-cleared 1 (o/r)' in r.parts),
                       (['o/r'], [viewed], hold_of(since=stamp(later(6))), True))
                gh.calls = []
                r = once(gh=gh, at=later(200))
                expect('hold closed', (seats_of(r), gh.of_holds()), (['o/r'], []))
                failed_seat('c', -300)
                failed_seat('d', -310)
                r = once(gh=gh, at=later(500))
                expect('hold closed',
                       (seats_of(r), [call[3] for call in gh.writes()],
                        memory()['holds']['repositories']['o/r']),
                       ([], ['repos/o/r/issues'], hold_of(8, since=stamp(later(6)))))

            got = []
            for view_fails, view_answer in (
                    ('HTTP 410: gone', None), (None, '{}'),
                    (None, '{"state": "locked", "closed_at": "2026-12-01T11:00:00Z"}'),
                    (None, '{"state": "closed", "closed_at": null}'),
                    (None, '{"state": "closed", "closed_at": "x"}')):
                with scratch():
                    remember(holds=held_since({'o/a': hold_of(4)}))
                    gh = Tracker('o/a', 'o/b')
                    gh.view_fails, gh.view_answer = view_fails, view_answer
                    r = once(gh=gh)
                    got.append((seats_of(r), 'hold-unread 1' in r.parts,
                                memory()['holds']['repositories']['o/a'] == hold_of(4)))
            expect('hold unread', got, [(['o/b'], True, True)] * 5)

            with scratch():
                two_failed('o/a')
                remember(holds=held_since())
                gh = Tracker('o/a', 'o/b')
                gh.post_fails = 'Issues are disabled for this repo'
                r = once(gh=gh)
                expect('hold cannot be written',
                       (seats_of(r), memory()['holds']['repositories']['o/a'],
                        [part for part in r.parts if part.startswith('hold')
                         or part.startswith('held')]),
                       (['o/b'], hold_of(tried=stamp(now)),
                        ['hold-failed 1 (o/a Issues are disabled for this repo)',
                         'held 1 (o/a)']))
                gh.calls = []
                r = once(gh=gh, at=later(REST_MINUTES - 1))
                expect('hold cannot be written',
                       (gh.of_holds(), seats_of(r), 'held 1 (o/a)' in r.parts), ([], [], True))
                gh.post_fails = None
                once(gh=gh, at=later(REST_MINUTES))
                expect('hold cannot be written',
                       (len(gh.writes()), memory()['holds']['repositories']['o/a']['issue']),
                       (1, 7))

            got = []
            for failure in ('query_fails', 'number'):
                with scratch():
                    two_failed()
                    remember(holds=held_since())
                    gh = Tracker()
                    if failure == 'number':
                        gh.add('5')
                    else:
                        gh.query_fails = 'refused'
                    r = once(gh=gh)
                    got.append((gh.writes(), seats_of(r),
                                memory()['holds']['repositories']['o/r']['tried']))
            expect('hold cannot be written', got, [([], [], stamp(now))] * 2)

            with scratch():
                two_failed()
                remember(holds=held_since({'o/r': hold_of()}))
                gh = Tracker()
                gh.add(7)
                once(gh=gh)
                expect('hold after a cut',
                       ([call[3] for call in gh.writes()],
                        memory()['holds']['repositories']['o/r']['issue']),
                       (['repos/o/r/issues/7/comments'], 7))

            with scratch():
                two_failed()
                gh = Tracker()
                r = once(gh=gh)
                expect('hold starts now', (gh.of_holds(), seats_of(r), memory()['holds']),
                       ([], ['o/r'], held_since(since=stamp(now))))

            with scratch():
                state_with(gate={'state': 'paused', 'since': ago(hours=1)})
                once()
                expect('hold starts now', memory()['holds'], held_since(since=stamp(now)))

            got = []
            for kept in (held_since({'o/r': hold_of()}, since=ago(minutes=100)),
                         held_since({'o/r': hold_of(since=ago(minutes=100))})):
                with scratch():
                    two_failed()
                    remember(holds=kept)
                    gh = Tracker()
                    r = once(gh=gh)
                    got.append((gh.of_holds(), seats_of(r)))
            expect('hold starts now', got, [([], ['o/r'])] * 2)

            with scratch():
                two_failed()
                remember(holds=held_since())
                state_with()
                module.snapshot()
                before = read('pass.json')
                gh = Tracker()
                r = once(gh=gh, dry=True)
                expect('hold dry run',
                       ([line for line in r.lines[:-1] if 'o/r' in line], gh.of_holds(), r.code,
                        read('pass.json') == before),
                       ([f'would hold o/r ({sid("a")} {sid("b")})', 'skip o/r held'], [asked], 0,
                        True))

            with scratch():
                two_failed()
                gh = Tracker()
                r = once(gh=gh, dry=True)
                expect('hold dry run', (gh.of_holds(), read('pass.json')), ([], None))

            got = []
            fine = hold_of()
            damaged = (None, [], {'repositories': {}}, held_since(since='x'),
                       {'since': ago(days=3), 'repositories': []},
                       held_since({'o/r': []}), held_since({'o/r': dict(fine, since='x')}),
                       held_since({'o/r': {'since': ago(days=3), 'tried': None}}),
                       held_since({'o/r': dict(fine, issue='7')}),
                       held_since({'o/r': dict(fine, issue=True)}),
                       held_since({'o/r': {'since': ago(days=3), 'issue': None}}),
                       held_since({'o/r': dict(fine, tried='x')}))
            for value in damaged:
                with scratch():
                    remember(holds=value)
                    r = once(gh=Tracker())
                    got.append((r.code, r.commands.calls,
                                'cannot parse: not the record of a pass' in r.err))
            expect('hold memory', got, [(1, [], True)] * len(damaged))

            def running_seat_ends():
                failed_seat('c', 0, repository='o/b')
                state_with()

            with scratch():
                two_failed('o/a')
                remember(holds=held_since())
                ran('c', status='running', ended=None, summary=None, exit=None,
                    agent='repo-owner', repository='o/b')
                state_with()
                add_row(sid('c'), seat_owner('o/b'))
                gh = Tracker('o/a', 'o/b')
                gh.on_post = running_seat_ends
                r = once(gh=gh)
                expect('hold written while a seat ends',
                       (len(gh.writes()), seats_of(r), 'resting 1' in r.parts), (1, [], True))

            with scratch():
                set_policy(slots=2)
                remember(holds=held_since({'o/b': hold_of(4)}))
                gh = Tracker('o/a', 'o/b')
                gh.add(4, 'o/b')
                r = once(gh=gh)
                expect('hold after the limits', (seats_of(r), gh.of_holds(), r.parts[-1]),
                       (['o/a'], [], 'seat-slots'))

            with scratch():
                remember(holds=held_since({'o/a': hold_of(4)}))
                gh = Tracker('o/a')
                gh.world = inbox({1: {}})
                gh.add(4, 'o/a', state='closed', closed_at=ago(minutes=5))
                r = once(gh=gh)
                expect('pass untriaged after a closed hold',
                       (seats_of(r), [part for part in r.parts if part.startswith('hold')
                                      or part.startswith('held')]),
                       (['o/a'], ['hold-cleared 1 (o/a)']))

            with scratch():
                two_failed()
                remember(holds=held_since())
                gh = Tracker()
                seen = []
                gh.on_view = lambda: seen.append(memory()['holds']['repositories'])
                once(gh=gh)
                expect('hold saved at once', seen, [{'o/r': hold_of(7)}])

            with scratch():
                private = {'model': f'vercel/{marker}', 'worktree': f'/{marker}',
                           'title': marker, 'owner': f'opencode@{marker}/x'}
                ran('e', minutes=210)
                failed_seat('a', 200, 'timeout', summary=(
                    f'session {sid("a")}\nexit timeout\nlog /{marker}\n\n{marker}\n'),
                    **private)
                failed_seat('b', 150, summary=(
                    f'session {sid("b")}\nexit 1\nlog /{marker}\n'
                    f'error provider.invalid-request: {marker}\n\n{marker}\n'), **private)
                remember(holds=held_since())
                gh = Tracker()
                once(gh=gh)
                expect('hold says nothing private',
                       (len(gh.writes()), marker in repr(gh.calls)), (1, False))

            # -- the returns --

            pr, other_pr = 'nifeos/r#3', 'nifeos/r#4'
            stopped_line = 'STOP sonnet-fallback'
            now_minutes = now.strftime('%Y-%m-%dT%H:%MZ')

            def passed(commands=None, gh=None, **options):
                """`once`, with a pass that raises reported in its result, so that the case that
                ran it fails by its name and the rest run."""
                try:
                    return once(commands, gh, **options)
                except Exception as raised:
                    return Result(f'raised {raised!r}', '', '', commands, gh)

            may_arm = ('Mark this pull request ready and arm it once its final review is clean on '
                       'the current head, or it needs none, as "Ready and arm" of '
                       'agents/senior-engineer.md says. Do neither while one of the reasons it '
                       'lists holds: read them again just before.')

            def may_not_arm(labels):
                return ('You may not mark this pull request ready and you may not arm it: it '
                        f'carries {labels}.')

            def worktree_of():
                path = os.path.join(os.environ['XDG_STATE_HOME'], 'worktree')
                os.makedirs(path, exist_ok=True)
                return path

            def agent_row(agent, parent, handle, agent_type, harness='opencode',
                          model='vercel/x', start=None, host='h'):
                ids.append_row(ids.default_ledger(), {
                    'row': 'launch', 'agent': agent, 'parent': parent, 'harness': harness,
                    'handle': handle, 'model': model, 'agent_type': agent_type, 'host': host,
                    'start': ago(hours=2) if start is None else start, 'tool_use_id': None})

            def parent_of(name):
                return sid(name.upper())

            def ended(name='j', minutes=30, pull_request=pr, parent=None, rows=True, **fields):
                """An ended junior and its ledger rows; `parent` changes the parent's row, and
                `rows=False` leaves that row out. Returns the junior's state."""
                senior_id, junior_id = ids.uuid7(), ids.uuid7()
                if rows:
                    row_of = {'agent_type': 'senior-engineer'}
                    row_of.update(parent or {})
                    agent_row(senior_id, None, row_of.pop('handle', parent_of(name)), **row_of)
                agent_row(junior_id, senior_id, sid(name), 'junior-engineer')
                state = {'agent': 'junior-engineer', 'owner': f'opencode@h/{junior_id}',
                         'pull_request': pull_request, 'worktree': worktree_of(),
                         'branch': 'b', 'base': 'abc', 'runs': 1}
                state.update(fields)
                ran(name, minutes=minutes,
                    summary=f'session {sid(name)}\nexit 0\nlog /l\n\nOutcome: done\nall of it\n',
                    **state)
                return dict(junior.read_state(junior.session_path(sid(name), '.json')),
                            senior=senior_id)

            def lane_line(owner, since='2026-12-01T09:00Z'):
                return (f'**Lane:** `lane/x` \u00b7 **Fleet:** `h` \u00b7 **Owner:** '
                        f'`{owner}` since {since}')

            def body_of(owner, since='2026-12-01T09:00Z'):
                return (lane_line(owner, since)
                        + '\r\n\r\nThe rest, `kept` since 2026-12-01T00:00Z.\r\n')

            def minute(**span):
                """The time that long ago, as a lane line has it."""
                return (now - datetime.timedelta(**span)).strftime('%Y-%m-%dT%H:%MZ')

            class Pulls(Allowance):
                """`gh` with pull requests: the query of the returns, `pr view` and `pr edit`."""

                def __init__(self, *states, **fields):
                    super().__init__(**fields)
                    self.pulls, self.edits, self.hooks = {}, [], {}
                    self.queries_fail = self.answer = None
                    # per pull request the message of a query that names one GitHub does not
                    # know, and of a query for it alone that fails
                    self.unknown, self.broken = {}, {}
                    for state in states:
                        self.open(state)

                def open(self, found, **fields):
                    pull = {'state': 'OPEN', 'body': body_of(found['owner']), 'labels': [],
                            'comments': [], 'total': None, 'null': False}
                    pull.update(fields)
                    self.pulls[found['pull_request']] = pull
                    return self

                def queries(self):
                    return [call for call in self.calls if 'pullRequest(number:' in call[-1]]

                def views(self):
                    return [call for call in self.calls if call[:2] == ('pr', 'view')]

                def body(self, name=pr):
                    return self.pulls[name]['body']

                def __call__(self, *args):
                    if args[:2] == ('pr', 'view'):
                        self.calls.append(args)
                        name = f'{args[4]}#{args[2]}'
                        self.hooks.get('view', lambda _name: None)(name)
                        return json.dumps({'body': self.body(name)})
                    if args[:2] == ('pr', 'edit'):
                        self.calls.append(args)
                        name = f'{args[4]}#{args[2]}'
                        with open(args[-1], encoding='utf-8', newline='') as f:
                            text = f.read()
                        self.hooks.get('before edit', lambda _name: None)(name)
                        self.edits.append((name, text))
                        self.pulls[name]['body'] = text
                        self.hooks.get('edit', lambda _name: None)(name)
                        return ''
                    if 'pullRequest(number:' not in args[-1]:
                        return super().__call__(*args)
                    self.calls.append(args)
                    self.hooks.get('query', lambda _name: None)(None)
                    if self.queries_fail:
                        raise junior.Failure(self.queries_fail)
                    if self.answer is not None:
                        return self.answer
                    data = {}
                    form = (r'(r[0-9]+):repository\(owner:"([^"]*)",name:"([^"]*)"\)'
                            r'\{pullRequest\(number:([0-9]+)\)')
                    asked_for = re.findall(form, args[-1])
                    for _alias, owner, name, number in asked_for:
                        full = f'{owner}/{name}#{number}'
                        if full in self.unknown:
                            raise junior.Failure(self.unknown[full] + '\nmore')
                        if full in self.broken and len(asked_for) == 1:
                            raise junior.Failure(self.broken[full])
                    for alias, owner, name, number in asked_for:
                        pull = self.pulls[f'{owner}/{name}#{number}']
                        total = pull['total']
                        data[alias] = {'pullRequest': None if pull['null'] else {
                            'state': pull['state'], 'body': pull['body'],
                            'labels': {'nodes': [{'name': each} for each in pull['labels']]},
                            'closingIssuesReferences': pull.get(
                                'closingIssuesReferences', {'nodes': []}),
                            'comments': {
                                'totalCount': len(pull['comments']) if total is None else total,
                                'nodes': [{'body': each} for each in pull['comments']]}}}
                    return json.dumps({'data': data})

            def waited(argv):
                state = junior.read_state(junior.session_path(argv[3], '.json'))
                return 0, junior.return_brief(state, 'def'), '', False

            def returning(start=None, wait=waited, drain=None):
                """Commands whose waiter is the launcher's own and whose `start` of a senior
                answers `start`."""
                answers = {('start', worktree_of()): start or seat_started}
                if drain is not None:
                    answers[('drain',)] = drain
                commands = Commands(answers)
                for name in 'abcdefghijklmnopq':
                    commands.answers[('wait', sid(name))] = wait
                return commands

            def seniors(result):
                return [call for call in result.commands.calls
                        if call[2] == 'start' and call[6] == 'senior-engineer']

            def starts_of(result):
                return [call for call in result.commands.calls if call[2] == 'start']

            def returns_brief(name='j'):
                return os.path.join(folder(module), 'pass-briefs', f'return--{sid(name)}.md')

            def record(state, step='releasing', failures=0, minutes=61, **fields):
                entry = {'ended': state['ended'], 'at': ago(minutes=minutes), 'step': step,
                         'failures': failures}
                if step in ('releasing', 'started'):
                    entry['written'] = minute(minutes=minutes)
                entry.update(fields)
                return entry

            def recorded(name='j'):
                entry = memory().get('returns', {}).get(sid(name))
                return None if entry is None else (entry['step'], entry['failures'])

            def parts_of(result):
                return [part for part in result.parts if part.startswith(('return', 'github-'))]

            def start_argv(state, name='j'):
                return [sys.executable, script, 'start', state['worktree'], returns_brief(name),
                        '--agent', 'senior-engineer', '--parent', state['senior'], '--detach',
                        '--pull-request', state['pull_request']]

            with scratch():
                state = ended()
                gh = Pulls(state)
                commands = returning()
                expected = junior.return_brief(state, 'def') + '\n' + may_arm + '\n'
                r = passed(commands, gh)
                expect('return started',
                       (commands.calls, gh.edits, contents(returns_brief()),
                        mode(returns_brief()), recorded(), r.parts[-2:], memory()['starts']),
                       ([[sys.executable, script, 'wait', sid('j'), '--timeout', '0'],
                         start_argv(state)],
                        [(pr, lane_line('none', now_minutes)
                          + body_of('x')[len(lane_line('x')):])],
                        expected, 0o600, ('started', 0),
                        [f'return {seat_session} {pr}', 'idle-skipped 1 (no-ended-senior)'],
                        [stamp(now)]))
                expect('return started',
                       (len(gh.queries()), len(gh.views()),
                        sorted(name for name in os.listdir(folder(module))
                               if name.startswith('.body-'))),
                       (1, 1, []))
                commands, gh.calls = returning(), []
                with running('a', agent='senior-engineer', pull_request=pr, started=stamp(now)):
                    r = passed(commands, gh, at=later(61))
                expect('return started', (seniors(r), gh.queries(), gh.views()), ([], [], []))

            with scratch():
                state = ended()
                older = f'**Lane:** `lane/x` \u00b7 **Owner:** `{state["owner"]}` (older)\nbody\n'
                gh = Pulls().open(state, body=older)
                passed(returning(), gh)
                expect('return started: a line with no time', gh.edits,
                       [(pr, f'**Lane:** `lane/x` \u00b7 **Fleet:** `h` \u00b7 **Owner:** '
                             f'`none` since {now_minutes} (older)\nbody\n')])

            got, want = [], []
            for labels, line in (
                    ([], may_arm), (['triaged'], may_arm),
                    (['needs-architect'], may_not_arm('needs-architect')),
                    (['needs-bench'], may_not_arm('needs-bench')),
                    (['needs-bench', 'x', 'needs-architect'],
                     may_not_arm('needs-architect and needs-bench'))):
                with scratch():
                    state = ended()
                    r = passed(returning(), Pulls().open(state, labels=labels))
                    got.append((contents(returns_brief()), len(seniors(r))))
                    want.append((junior.return_brief(state, 'def') + '\n' + line + '\n', 1))
            expect('return brief may arm', got, want)

            def ends(**options):
                """One pass over one ended junior: whether it was read, and the senior starts."""
                with scratch():
                    state = ended(**options)
                    gh = Pulls(state)
                    r = passed(returning(), gh)
                    return len(gh.queries()), len(seniors(r))

            expect('return waits ten minutes',
                   [ends(minutes=9), ends(minutes=10), ends(minutes=24 * 60),
                    ends(minutes=25 * 60)], [(0, 0), (1, 1), (1, 1), (0, 0)])

            expect('return which ends',
                   [ends(agent='senior-engineer'), ends(status='stale'),
                    ends(pull_request='nifeos/r'), ends(pull_request='o/r#3'),
                    ends(owner=None), ends(ended='x'), ends(session='nope'),
                    ends(session=None), ends(pull_request=None),
                    ends(pull_request='partsfoundry/r#3')],
                   [(0, 0)] * 9 + [(1, 1)])

            with scratch():
                first, second = ended('j', minutes=30), ended('k', 40, other_pr)
                gh = Pulls(first, second)
                r = passed(returning(), gh)
                expect('return oldest end first',
                       ([call[-1] for call in seniors(r)], len(gh.queries())),
                       ([other_pr, pr], 1))

            got = []
            for owner in ('opencode@h/someone', 'none'):
                with scratch():
                    state = ended()
                    gh = Pulls().open(state, body=body_of(owner))
                    r = passed(returning(), gh)
                    passed(returning(), gh, at=later(61))
                    got.append((seniors(r), gh.edits, gh.views(), len(gh.queries()), recorded()))
            expect('return already taken', got, [([], [], [], 1, ('done', 0))] * 2)

            got = []
            for waits in (False, True):
                with scratch(swept=None):
                    state = ended()
                    gh = Pulls(state, world=World(*one))
                    if waits:
                        hand_off(a)
                    commands = returning()
                    commands.answers.update({('move',): runs_in_it})
                    r = passed(commands, gh)
                    got.append((len(seniors(r)),
                                [call[6] for call in starts_of(r)],
                                'checkout-behind' in r.parts))
            # with a hand-off too, no slot is left for a seat
            expect('return checkout behind', got,
                   [(1, ['senior-engineer', 'shepherd', 'repo-owner'], False),
                    (1, ['senior-engineer', 'shepherd'], False)])

            with scratch():
                state_with(rows=3)
                state = ended()
                r = passed(returning(), Pulls(state, world=World(*one)))
                expect('return takes the slot kept for a seat',
                       (len(seniors(r)), len(starts_of(r)), r.parts[-1]), (1, 1, 'seat-slots'))

            def live_session(name, **fields):
                return running(name, **fields)

            def blocked(arrange, lock=None, drain=None, **fields):
                """An ended junior beside something that `arrange` makes: whether it was read."""
                with scratch(swept=120 if lock == previous else 10):
                    state = ended(**fields)
                    held_lock = arrange() or (held(junior.session_path(lock, '.lock'))
                                              if lock else contextlib.nullcontext())
                    gh = Pulls(state)
                    cap = refuse('not admitted (per_owner cap 1/1 for o); the hand-off waits')
                    commands = returning(drain=drain or (
                        lambda _argv: (0, 'orchestrator: queued 1 (x)\n')))
                    commands.answers[('junior-start', a)] = cap
                    with held_lock:
                        r = passed(commands, gh)
                    return len(gh.queries()), len(seniors(r)), parts_of(r)

            def queue_of(pull_request, **args):
                entry = queued_entry('o')
                entry['args'].update(pull_request=pull_request, **args)
                return lambda: state_with(queue=[entry])

            def starting_of(pull_request):
                def arrange():
                    junior.write_state(junior.session_path(b, junior.HAND_OFF_STARTING),
                                       {'session': b, 'pull_request': pull_request})
                return arrange

            def queued_beside_a_sweep():
                queued_sweep()

            expect('return lane runs',
                   [blocked(lambda: live_session('l', pull_request=pr)),
                    blocked(queue_of(pr)),
                    blocked(lambda: hand_off(a, pull_request=pr)),
                    blocked(starting_of(pr)),
                    blocked(lambda: None, lock=parent_of('j')),
                    blocked(lambda: None, lock=sid('j'))],
                   [(0, 0, [])] * 6)
            expect('return beside a sweep',
                   [blocked(lambda: None, lock=previous)[:2],
                    blocked(queued_beside_a_sweep, lock=previous)[:2]],
                   [(1, 1)] * 2)
            expect('return beside other work',
                   [blocked(lambda: live_session('l', pull_request=other_pr))[:2],
                    blocked(queue_of(other_pr))[:2],
                    blocked(lambda: hand_off(a, pull_request=other_pr))[:2],
                    blocked(starting_of(other_pr))[:2],
                    blocked(lambda: ran('l', pull_request=pr))[:2]],
                   [(1, 1)] * 5)

            def holds(pull=None, parent=None, rows=True, seniors_before=(), **fields):
                """One ended junior under one reason to hold: the reason counted, the starts,
                whether the body changed and the record."""
                with scratch():
                    state = ended(parent=parent, rows=rows, **fields)
                    for index, (agent, minutes, name) in enumerate(seniors_before):
                        began = 'x' if minutes is None else ago(minutes=minutes)
                        ran('abcdefg'[index], agent=agent, pull_request=name, started=began,
                            minutes=minutes or 100)
                    gh = Pulls().open(state, **(pull or {}))
                    commands = returning()
                    r = passed(commands, gh)
                    why = [part[len(f'return-held {pr} ('):-1] for part in parts_of(r)
                           if part.startswith(f'return-held {pr} (')]
                    if seniors(r):
                        return 'started'
                    return (why, [call[2] for call in commands.calls], gh.edits, recorded())

            def kept(why):
                return ([why], [], [], ('done', 0))

            six = [('senior-engineer', 100, pr)] * 6
            expect('return held',
                   [holds(parent={'harness': 'claude-code'}),
                    holds(parent={'model': 'claude-code/claude-opus-5.6'}),
                    holds(rows=False),
                    holds(parent={'agent_type': None}),
                    holds(parent={'agent_type': 'repo-owner'}),
                    holds(parent={'model': None})],
                   [kept('claude lane')] * 2 + [kept('unknown parent')] * 4)
            expect('return held',
                   [holds({'labels': [f'l{n}' for n in range(100)]}),
                    holds({'comments': ['a\r\n  ' + stopped_line + ' \r\nb']}),
                    holds({'comments': ['x'], 'total': 101}),
                    holds(worktree='/no/such/folder'),
                    holds(worktree=None),
                    holds(seniors_before=six),
                    holds(seniors_before=[('lane', 100, pr)] * 6)],
                   [kept('too many labels')] + [kept('sonnet fallback')] * 2
                   + [kept('no worktree')] * 2 + [kept('over the limit')] * 2)
            expect('return held',
                   [holds(parent={'agent_type': 'lane'}),
                    holds({'labels': [f'l{n}' for n in range(99)]}),
                    holds({'comments': [f'we do not say {stopped_line} here']}),
                    holds({'comments': ['x'], 'total': 100}),
                    holds(seniors_before=six[:5]),
                    holds(seniors_before=[('senior-engineer', 25 * 60, pr)] * 6),
                    holds(seniors_before=[('senior-engineer', 100, other_pr)] * 6),
                    holds(seniors_before=[('pull-request-reviewer', 100, pr)] * 6)],
                   ['started'] * 8)

            silent = {'exit': junior.NO_EVENT, 'no_event': [ago(minutes=30)]}
            again = dict(silent, no_event=[ago(minutes=90), ago(minutes=30)])
            old = dict(silent, no_event=[ago(hours=25), ago(minutes=30)])
            expect('return held: no event twice',
                   [holds(**again), holds({'labels': ['security']}, **again), holds(**silent),
                    holds(**old), holds(**dict(again, exit='timeout'))],
                   [kept('no event twice')] * 2 + ['started'] * 3)

            expect('return held: a start that does not parse',
                   holds(seniors_before=six[:5] + [('senior-engineer', None, pr)]), 'started')

            with scratch():
                state = ended()
                path = ids.default_ledger()
                with open(path, encoding='utf-8') as f:
                    kept_rows = [line for line in f if sid('j') not in line]
                with open(path, 'w', encoding='utf-8') as f:
                    f.writelines(kept_rows)
                r = passed(returning(), Pulls(state))
                expect('return held: a junior with no ledger row',
                       (r.code, seniors(r), parts_of(r)),
                       (0, [], [f'return-held {pr} (unknown parent)']))

            with scratch():
                state = ended()
                bare = body_of(state['owner']).replace(f"`{state['owner']}`", state['owner'])
                gh = Pulls().open(state, body=bare)
                r = passed(returning(), gh)
                expect('return an owner line without backticks', (len(seniors(r)), gh.edits),
                       (1, [(pr, lane_line('none', now_minutes)
                             + body_of('x')[len(lane_line('x')):])]))
                own = 'opencode@h/x since 2026-12-01T09:00Z, and more'
                found = [f'**Lane:** `lane/x` · **Owner:** {text}' for text in
                         (own, own.replace('opencode@h/x', '`opencode@h/x`'), 'none since x')]
                expect('reowned keeps the rest of the line, with and without backticks',
                       [reowned(body, junior.OWNER_LINE.search(body), 'none', 'T')
                        for body in found],
                       ['**Lane:** `lane/x` · **Fleet:** `h` · **Owner:** `none` since T, '
                        'and more'] * 2
                       + [f'**Lane:** `lane/x` · **Fleet:** `{load_fleet_owner().local_fleet()}` '
                          '· **Owner:** `none` since T since x'])
                elsewhere = ('**Lane:** `lane/x` · **Fleet:** `elsewhere` · **Owner:** '
                             '`opencode@h/x` since 2026-12-01T09:00Z, and more')
                expect('reowned keeps an existing fleet',
                       reowned(elsewhere, junior.OWNER_LINE.search(elsewhere), 'none', 'T'),
                       '**Lane:** `lane/x` · **Fleet:** `elsewhere` · **Owner:** `none` since T, '
                       'and more')

            got = []
            for body in ('', 'no lane line\n'):
                with scratch():
                    state = ended()
                    gh = Pulls().open(state, body=body)
                    r = passed(returning(), gh)
                    got.append((parts_of(r), r.commands.calls, gh.edits, recorded()))
            expect('return no owner line', got,
                   [(['return-held (no owner line)'], [], [], ('done', 0))] * 2)

            with scratch():
                state = ended()
                gh = Pulls(state)
                lose_ledger()
                r = passed(returning(), gh)
                first = (r.code, r.commands.calls, list(gh.edits),
                         (read('pass.log') or '').startswith(f'{stamp(now)} pass: failed '))
                os.rmdir(ids.default_ledger())
                launch_row(previous, 10)
                senior_id = ids.uuid7()
                agent_row(senior_id, None, parent_of('j'), 'senior-engineer')
                agent_row(state['owner'].split('/')[1], senior_id, sid('j'), 'junior-engineer')
                r = passed(returning(), gh, at=later(1))
                expect('return ledger unreadable', (first, len(seniors(r))),
                       ((1, [], [], True), 1))

            with scratch():
                state = ended()
                gh = Pulls(state)
                hand_off(a)

                def lose_then_start_it(argv):
                    lose_ledger()
                    return started(argv)

                commands = returning()
                commands.answers[('junior-start', a)] = lose_then_start_it
                r = passed(commands, gh)
                expect('return ledger unreadable',
                       (r.code, commands.made(), parts_of(r), gh.queries()),
                       (0, [('junior-start', a)], ['return-ledger-unread 1'], []))

            got = []
            for fields in ({'state': 'MERGED'}, {'state': 'CLOSED'}):
                with scratch():
                    state = ended()
                    gh = Pulls().open(state, **fields)
                    r = passed(returning(), gh)
                    got.append((r.commands.calls, gh.edits, recorded()))
            expect('return closed', got, [([], [], ('done', 0))] * 2)

            def released(minutes=61, failures=0, age=30, senior_since=None, owner='none',
                         answer=None):
                """A pass over a `releasing` record `minutes` old whose end is `age` old."""
                with scratch():
                    state = ended(minutes=age)
                    remember(returns={sid('j'): record(state, failures=failures,
                                                       minutes=minutes)})
                    if senior_since is not None:
                        ran('a', agent='senior-engineer', pull_request=pr,
                            started=ago(minutes=senior_since), minutes=senior_since)
                    gh = Pulls().open(state, body=body_of(
                        state['owner'] if owner == 'junior' else owner, minute(minutes=minutes)))
                    r = passed(returning(start=answer), gh)
                    return (len(seniors(r)), [text.split('`')[5:6] == [state['owner']]
                                              for _name, text in gh.edits],
                            recorded(), parts_of(r))

            done = f'return {seat_session} {pr}'
            back = (0, [True], ('done', 0), [f'return-given-up {pr}'])
            expect('return cut short',
                   [released(), released(senior_since=20), released(senior_since=61),
                    released(senior_since=90), released(minutes=59), released(owner='junior'),
                    released(owner='opencode@h/someone')],
                   [(1, [], ('started', 0), [done]), back, back, (1, [], ('started', 0), [done]),
                    (0, [], ('releasing', 0), []), (1, [False], ('started', 0), [done]),
                    (0, [], ('done', 0), [])])

            with scratch():
                state = ended()
                gh = Pulls().open(state, body=body_of('opencode@h/someone'))
                remember(returns={sid('j'): record(state)})
                r = passed(returning(), gh)
                expect('return already taken: a released end',
                       (r.commands.calls, gh.views(), recorded()), ([], [], ('done', 0)))

            def held_release(pull=None, owner='none', fails=False, dry=False, **fields):
                """A `releasing` record under a hold: per pass the senior starts, the owners
                written, the record and the counts. With `fails` the first edit is refused."""
                with scratch():
                    state = ended(**fields)
                    remember(returns={sid('j'): record(state)})
                    line = state['owner'] if owner == 'junior' else owner
                    gh = Pulls().open(state, **dict(pull or {},
                                                    body=body_of(line, minute(minutes=61))))
                    if fails:
                        gh.hooks['before edit'] = refusing
                    got = []
                    for minutes in (0, 1) if fails else (0,):
                        r = passed(returning(), gh, dry=dry, at=later(minutes))
                        owners = [text.split('`')[5:6] == [state['owner']]
                                  for _name, text in gh.edits]
                        got.append((len(seniors(r)), owners, recorded(), parts_of(r)))
                        gh.hooks.pop('before edit', None)
                    return got

            def refusing(_name):
                raise junior.Failure('gh refused')

            def given_back(why):
                return (0, [True], ('done', 0),
                        [f'return-given-up {pr}', f'return-held {pr} ({why})'])

            many = {'labels': [f'l{n}' for n in range(100)]}
            expect('return held after a release',
                   [held_release(many), held_release(worktree='/no/such/folder'),
                    held_release({'comments': [stopped_line]})],
                   [[given_back('too many labels')], [given_back('no worktree')],
                    [given_back('sonnet fallback')]])
            expect('return held after a release', held_release(many, fails=True),
                   [(0, [], ('releasing', 0), [f'return-failed 1 ({pr})']),
                    given_back('too many labels')])
            expect('return held after a release',
                   [held_release(many, owner='junior'), held_release(many, dry=True)],
                   [[(0, [], ('done', 0), [f'return-held {pr} (too many labels)'])],
                    [(0, [], ('releasing', 0), [])]])

            class Cut(BaseException):
                """A pass that ends at the edit."""

            with scratch():
                state = ended()
                gh = Pulls(state)

                def cut(_name):
                    raise Cut()

                gh.hooks['edit'] = cut
                try:
                    passed(returning(), gh)
                except Cut:
                    pass
                del gh.hooks['edit']
                after = (recorded(), gh.body().startswith(lane_line('none', now_minutes)))
                r = passed(returning(), gh, at=later(61))
                expect('return cut short',
                       (after, len(seniors(r)), len(gh.edits), recorded(),
                        memory().get('returns', {}).get(sid('j'), {}).get('written')),
                       ((('releasing', 0), True), 1, 1, ('started', 0), now_minutes))

            got = []
            for owner in ('opencode@h/someone', 'none'):
                with scratch():
                    state = ended()
                    gh = Pulls(state)

                    def change(name, gh=gh, owner=owner):
                        gh.pulls[name]['body'] = body_of(owner)

                    gh.hooks['view'] = change
                    r = passed(returning(), gh)
                    got.append((seniors(r), gh.edits, recorded(), memory()['starts']))
            expect('return changed under it', got, [([], [], ('done', 0), [])] * 2)

            with scratch():
                state = ended()
                gh = Pulls(state)
                gh.hooks['view'] = lambda name: gh.pulls[name].update(body='')
                r = passed(returning(), gh)
                expect('return empty body',
                       (seniors(r), [call for call in gh.calls if call[:2] == ('pr', 'edit')],
                        recorded(), parts_of(r)),
                       ([], [], ('done', 0), ['return-held (no owner line)']))

            with scratch(swept=None):
                first, second = ended('j', 40), ended('k', 30, other_pr)
                gh = Pulls(first, second, world=World(*one))
                no = refuse('nope')
                r = passed(returning(start=no), gh)
                one_try = (len(seniors(r)), len(starts_of(r)), recorded(), recorded('k'),
                           gh.body(other_pr) == body_of(second['owner']), parts_of(r),
                           memory()['starts'])
                expect('return start refused', one_try,
                       (1, 1, ('releasing', 1), None, True, [f'return-failed 1 ({pr} nope)'], []))

            with scratch():
                state = ended()
                gh = Pulls(state)
                got = []
                for minutes in (0, 59, 60, 120):
                    r = passed(returning(start=refuse('nope')), gh, at=later(minutes))
                    got.append((len(seniors(r)), recorded()))
                expect('return start refused',
                       (got, parts_of(r)[:1], gh.body(), len(gh.edits)),
                       ([(1, ('releasing', 1)), (0, ('releasing', 1)), (1, ('releasing', 2)),
                         (1, ('done', 3))], [f'return-given-up {pr}'],
                        lane_line(state['owner'], later(120).strftime('%Y-%m-%dT%H:%MZ'))
                        + body_of('x')[len(lane_line('x')):], 2))

            got = []
            for answer in (lambda _argv: (-2, '', '', True),
                           lambda _argv: (0, 'something else\n', '', False)):
                with scratch(swept=None):
                    state = ended()
                    r = passed(returning(start=answer), Pulls(state, world=World(*one)))
                    got.append((len(starts_of(r)), recorded()))
            expect('return start refused', got, [(1, ('releasing', 1))] * 2)

            got = []
            for hook in ('view', 'before edit'):
                with scratch(swept=None):
                    first, second = ended('j', 40), ended('k', 30, other_pr)
                    gh = Pulls(first, second, world=World(*one))
                    gh.hooks[hook] = refusing
                    r = passed(returning(), gh)
                    got.append((starts_of(r), recorded(), recorded('k'), parts_of(r)))
            expect('return start refused', got,
                   [([], ('releasing', 1), None, [f'return-failed 1 ({pr})'])] * 2)

            got = []
            for tries in (2, 3):
                got.append(released(failures=tries, minutes=61 if tries == 2 else 0,
                                    answer=refuse('nope')))
            expect('return start refused', got,
                   [(1, [True], ('done', 3), [f'return-given-up {pr}',
                                              f'return-failed 1 ({pr} nope)']),
                    (0, [True], ('done', 3), [f'return-given-up {pr}'])])

            with scratch():
                state = ended()
                gh = Pulls(state)
                remember(returns={sid('j'): record(state, failures=3, minutes=1)})
                gh.pulls[pr]['body'] = body_of('none', minute(minutes=1))
                gh.hooks['before edit'] = refusing
                r = passed(returning(), gh)
                first = (recorded(), parts_of(r))
                del gh.hooks['before edit']
                r = passed(returning(), gh, at=later(1))
                expect('return put back fails', (first, recorded(), len(gh.edits), parts_of(r)),
                       ((('releasing', 3), [f'return-failed 1 ({pr})']), ('done', 3), 1,
                        [f'return-given-up {pr}']))

            got = []
            for body in ('', body_of('opencode@h/someone')):
                with scratch():
                    state = ended()
                    gh = Pulls().open(state, body=body_of('none', minute(minutes=1)))
                    remember(returns={sid('j'): record(state, failures=3, minutes=1)})
                    gh.hooks['view'] = lambda name, body=body: gh.pulls[name].update(body=body)
                    r = passed(returning(), gh)
                    got.append((gh.edits, recorded(), parts_of(r)))
            expect('return put back left alone', got,
                   [([], ('done', 3), ['return-held (no owner line)']), ([], ('done', 3), [])])

            with scratch():
                state = ended(minutes=24 * 60)
                remember(returns={sid('j'): record(state, 'resting')})
                r = passed(returning(), Pulls(state))
                expect('return resting record is not given up',
                       (len(seniors(r)), parts_of(r)), (1, [f'return {seat_session} {pr}']))

            def senior_appears(_argv):
                ran('a', agent='senior-engineer', pull_request=pr, started=ago(minutes=-1),
                    minutes=0)
                return -2, '', '', True

            expect('return third failure ran',
                   released(failures=2, answer=senior_appears),
                   (1, [], ('started', 3), [f'return-timeout 1 ({pr})']))

            bad_waits = (lambda _argv: (1, f'junior {sid("j")} done {pr}\n', '', False),
                         lambda _argv: (0, f'junior {sid("k")} done {pr}\n', '', False),
                         lambda _argv: (0, f'junior {sid("j")} running {pr}\n', '', False),
                         lambda _argv: (0, f'junior {sid("j")} done {other_pr}\n', '', False),
                         lambda _argv: (0, f'junior {sid("j")} done {pr}\n', '', True))
            got = []
            for bad in bad_waits:
                with scratch():
                    state = ended()
                    gh = Pulls(state)
                    r = passed(returning(wait=bad), gh)
                    got.append((seniors(r), gh.edits, gh.views(), recorded(), parts_of(r)))
            expect('return waiter fails', got,
                   [([], [], [], ('resting', 0), [f'return-failed 1 ({pr})'])] * 5)

            got = []
            for word in ('done', 'stopped', 'failed', 'refused'):
                with scratch():
                    state = ended()
                    said = f'junior {sid("j")} {word} {pr}\n'
                    r = passed(returning(wait=lambda _argv: (0, said, '', False)), Pulls(state))
                    got.append((len(seniors(r)), contents(returns_brief())))
            expect('return waiter words', got,
                   [(1, f'junior {sid("j")} {word} {pr}\n\n{may_arm}\n')
                    for word in ('done', 'stopped', 'failed', 'refused')])

            with scratch():
                first, second = ended('j', 40), ended('k', 30, other_pr)
                gh = Pulls(first, second)
                commands = returning()
                commands.answers[('wait', sid('j'))] = bad_waits[0]
                r = passed(commands, gh)
                before = (len(seniors(r)), recorded(), recorded('k'))
                early = passed(returning(wait=bad_waits[0]), gh, at=later(59))
                gh.pulls[pr]['body'] = body_of('none', now_minutes)
                r = passed(returning(), gh, at=later(60))
                expect('return waiter fails',
                       (before, parts_of(early), seniors(r), recorded(), recorded('k')),
                       ((1, ('resting', 0), ('started', 0)), [f'return-given-up {other_pr}'], [],
                        ('done', 0), ('done', 0)))

            with scratch():
                state = ended()
                gh = Pulls().open(state, body=body_of('none', minute(minutes=61)))
                remember(returns={sid('j'): record(state, failures=1)})
                r = passed(returning(wait=bad_waits[0]), gh)
                first = recorded()
                r = passed(returning(), gh, at=later(60))
                expect('return waiter fails', (first, len(seniors(r)), gh.edits),
                       (('releasing', 1), 1, []))

            queued_answer = (0, 'orchestrator: queued 1 (slots full 4/4)\n', '', False)

            def queues(argv):
                entry = queued_entry('o')
                entry['args'].update(pull_request=argv[-1])
                state_with(queue=[entry])
                return queued_answer

            with scratch(swept=None):
                first, second = ended('j', 40), ended('k', 30, other_pr)
                gh = Pulls(first, second, world=World(*one))
                r = passed(returning(start=queues), gh)
                expect('return start queued',
                       (len(starts_of(r)), recorded(), recorded('k'), len(memory()['starts']),
                        parts_of(r)),
                       (1, ('releasing', 0), None, 1,
                        [f'return-queued 1 ({pr} 1 (slots full 4/4))']))

            with scratch():
                state = ended()
                gh = Pulls(state)
                passed(returning(start=queues), gh)
                waits = lambda _argv: (0, 'orchestrator: queued 1 (x)\n')
                standing = passed(returning(drain=waits), gh, at=later(120))
                state_with()
                lost_early = passed(returning(), gh, at=later(59))
                lost = passed(returning(), gh, at=later(60))
                expect('return start queued',
                       (seniors(standing), seniors(lost_early), len(seniors(lost)),
                        recorded()),
                       ([], [], 1, ('started', 0)))

            with scratch():
                state = ended()
                gh = Pulls(state)
                passed(returning(start=queues), gh)
                state_with()
                ran('a', agent='senior-engineer', pull_request=pr,
                    started=stamp(later(1)), minutes=-2)
                r = passed(returning(), gh, at=later(61))
                expect('return start queued', (seniors(r), recorded(), parts_of(r), len(gh.edits)),
                       ([], ('done', 0), [f'return-given-up {pr}'], 2))

            expect('return given up by age',
                   [released(age=24 * 60), released(age=30 * 60, minutes=1),
                    released(age=24 * 60 - 1),
                    released(age=30 * 60, owner='opencode@h/someone'),
                    released(age=30 * 60, senior_since=20),
                    released(age=30 * 60, owner='junior')],
                   [back, back, (1, [], ('started', 0), [done]),
                    (0, [], ('done', 0), []), back,
                    (0, [], ('done', 0), [f'return-given-up {pr}'])])

            with scratch():
                state = ended()
                gh = Pulls(state)
                passed(returning(), gh)
                again = dict(junior.read_state(junior.session_path(sid('j'), '.json')),
                             ended=stamp(later(1)))
                junior.write_state(junior.session_path(sid('j'), '.json'), again)
                gh.open(state)
                r = passed(returning(), gh, at=later(61))
                expect('return again', (len(seniors(r)), len(gh.edits), recorded()),
                       (1, 2, ('started', 0)))

            with scratch():
                old, fresh, going_on, taken = (ended(name, 25 * 60) for name in 'jkln')
                new = ended('m', 24 * 60)
                remember(returns={sid('j'): record(old, 'done'),
                                  sid('k'): record(fresh, 'resting'),
                                  sid('l'): record(going_on, minutes=1),
                                  sid('m'): record(new, 'done'),
                                  sid('n'): record(taken, 'started')})
                passed(returning(), Pulls())
                expect('return drops old records', sorted(memory().get('returns', {})),
                       [sid('l'), sid('m'), sid('n')])

            got = []
            for label in ('no slot', 'daily limit', 'credit'):
                with scratch():
                    state = ended()
                    if label == 'no slot':
                        state_with(rows=4)
                    if label == 'daily limit':
                        set_policy(limit=1)
                        remember(starts=[ago(hours=1)])
                    if label == 'credit':
                        refused_answer()
                    gh = Pulls(state)
                    r = passed(returning(), gh)
                    got.append((seniors(r), gh.edits, gh.views()))
            expect('return limits', got, [([], [], [])] * 3)

            got = []
            for label in ('slot', 'daily limit', 'credit'):
                with scratch(answered=label != 'credit'):
                    first, second = ended('j', 40), ended('k', 30, other_pr)
                    if label == 'slot':
                        state_with(rows=3)
                    if label == 'daily limit':
                        set_policy(limit=1)
                    if label == 'credit':
                        ran('j', minutes=200, **{key: first[key] for key in (
                            'agent', 'owner', 'pull_request', 'worktree', 'branch', 'base',
                            'runs', 'summary')})
                        ran('k', minutes=190, **{key: second[key] for key in (
                            'agent', 'owner', 'pull_request', 'worktree', 'branch', 'base',
                            'runs', 'summary')})
                    gh = Pulls(first, second)
                    r = passed(returning(), gh)
                    got.append((len(seniors(r)), [name for name, _text in gh.edits]))
            expect('return limits', got, [(1, [pr])] * 3)

            with scratch(swept=None):
                first, second = ended('j', 40), ended('k', 30, other_pr)
                hand_off(a)
                gh = Pulls(first, second)
                set_policy(limit=1)
                r = passed(returning(), gh)
                expect('return limits', (seniors(r), gh.queries(), gh.edits), ([], [], []))

            got = []
            for fails, answer in (('gh broke', None), (None, '{"data": {}}'),
                                  (None, '{"data": {"r0": {"pullRequest": {"state": 1}}}}')):
                with scratch(swept=None):
                    state = ended()
                    gh = Pulls(state)
                    gh.queries_fail, gh.answer = fails, answer
                    r = passed(returning(), gh)
                    got.append((seniors(r), gh.edits, len(starts_of(r)), recorded(),
                                [part.split(' ')[0] for part in parts_of(r)]))
            expect('return read fails', got, [([], [], 1, None, ['github-failed'])] * 3)

            got = []
            whole = {'state': 'OPEN', 'body': '', 'labels': {'nodes': []},
                     'comments': {'totalCount': 0, 'nodes': []}}
            for broken in ({'state': 1}, {'body': 1}, {'labels': {'nodes': [{'name': 1}]}},
                           {'comments': {'totalCount': 0, 'nodes': [{'body': 1}]}},
                           {'comments': {'totalCount': '0', 'nodes': []}}):
                with scratch():
                    state = ended()
                    gh = Pulls(state)
                    pull = dict(whole, body=body_of(state['owner']))
                    pull.update(broken)
                    gh.answer = json.dumps({'data': {'r0': {'pullRequest': pull}}})
                    r = passed(returning(), gh)
                    got.append((r.code, seniors(r), recorded(),
                                [part.split(' ')[0] for part in parts_of(r)]))
            expect('return read fails: a malformed answer', got,
                   [(0, [], None, ['github-failed'])] * 5)

            unknown = 'gh: Could not resolve to a PullRequest with the number of 7.'
            no_repository = "gh: Could not resolve to a Repository with the name 'nifeos/r'."
            held_unknown = f'return-held {pr} (unknown to GitHub)'
            third_pr = 'nifeos/r#5'

            with scratch():
                first = ended('j', 40)
                second, third = ended('k', 30, other_pr), ended('l', 20, third_pr)
                gh = Pulls(first, second, third)
                gh.unknown[pr] = unknown
                r = passed(returning(), gh)
                expect('return unknown to GitHub',
                       ([call[-1] for call in seniors(r)], held_unknown in r.parts, recorded(),
                        len(gh.queries())),
                       ([other_pr, third_pr], True, None, 4))

            got = []
            for step in ('releasing', 'started'):
                with scratch():
                    state = ended()
                    entry = record(state, step)
                    remember(returns={sid('j'): entry})
                    gh = Pulls(state)
                    gh.unknown[pr] = unknown
                    r = passed(returning(), gh)
                    got.append((json.dumps(memory()['returns'][sid('j')], sort_keys=True)
                                == json.dumps(entry, sort_keys=True),
                                seniors(r), gh.edits, gh.views()))
            expect('return unknown to GitHub', got, [(True, [], [], [])] * 2)

            got = []
            for message in (unknown, no_repository):
                with scratch():
                    state = ended()
                    gh = Pulls(state)
                    gh.unknown[pr] = message
                    r = passed(returning(), gh)
                    got.append((len(gh.queries()), seniors(r), recorded(), parts_of(r)))
            expect('return unknown to GitHub', got, [(1, [], None, [held_unknown])] * 2)

            got = []
            for answer in ('{"data": {"r0": null}}', '{"data": {"r0": {"pullRequest": null}}}'):
                with scratch():
                    state = ended()
                    gh = Pulls(state)
                    gh.answer = answer
                    r = passed(returning(), gh)
                    got.append((r.code, seniors(r), recorded(), parts_of(r)))
            expect('return unknown to GitHub', got, [(0, [], None, [held_unknown])] * 2)

            with scratch():
                first, second = ended('j', 40), ended('k', 30, other_pr)
                gh = Pulls(first, second)
                gh.unknown[pr] = unknown
                gh.broken[other_pr] = 'boom'
                r = passed(returning(), gh)
                expect('return unknown to GitHub',
                       (seniors(r), recorded(), recorded('k'), parts_of(r)),
                       ([], None, None, ['github-failed boom']))

            with scratch():
                state = ended()
                gh = Pulls(state)
                gh.unknown[pr] = unknown
                r = passed(returning(), gh, dry=True)
                expect('return unknown to GitHub',
                       (f'skip return {pr} unknown to GitHub' in r.lines, r.commands.calls),
                       (True, []))

            with scratch(swept=None):
                state = ended()
                hand_off(a)
                state_with(queue=[queued_entry()])
                r = passed(returning(), Pulls(state, world=World(*one)))
                expect('return order',
                       [(call[2], call[6] if call[2] == 'start' else '')
                        for call in r.commands.calls],
                       [('junior-start', ''), ('drain', ''), ('wait', ''),
                        ('start', 'senior-engineer'), ('start', 'shepherd')])

            with scratch():
                state = ended()
                hand_off(a)
                gh = Pulls(state)
                commands = returning()
                commands.answers[('junior-start', a)] = refuse('disk below floor')
                r = passed(commands, gh)
                expect('return waits after a stop', (commands.made(), gh.queries()),
                       ([('junior-start', a)], []))

            with scratch():
                first, second = ended('j', 40), ended('k', 30, other_pr)
                state_with(rows=3)
                r = passed(returning(), Pulls(first, second), dry=True)
                expect('return dry run', r.lines[:-1], [f'would return {pr}'])

            got = []
            for pull in ({}, {'labels': ['security']}, {'state': 'MERGED'}, {'body': ''},
                         {'body': body_of('opencode@h/someone')}):
                with scratch():
                    state = ended()
                    gh = Pulls().open(state, **pull)
                    remember()
                    state_with()
                    module.snapshot()
                    before = folder_bytes()
                    commands = returning()
                    r = passed(commands, gh, dry=True)
                    got.append((r.lines[:-1], commands.calls, gh.edits, gh.views(),
                                folder_bytes() == before, len(gh.queries())))
            expect('return dry run', got,
                   [([line], [], [], [], True, 1) for line in (
                       f'would return {pr}', f'would return {pr}',
                       f'skip return {pr} closed', f'skip return {pr} no owner line',
                       f'skip return {pr} taken')])

            with scratch():
                state = ended()
                gh = Pulls().open(state, body=body_of('none', minute(minutes=61)))
                remember(returns={sid('j'): record(state, failures=3)})
                before = read('pass.json')
                r = passed(returning(), gh, dry=True)
                expect('return dry run',
                       (r.lines[:-1], r.commands.calls, gh.edits, read('pass.json') == before),
                       ([f'skip return {pr} given up'], [], [], True))

            def dies(kind, after, fails=False):
                """A senior that ended without taking the lane: the passes while it runs and
                after. `kind` is how the first pass's start went."""
                with scratch():
                    state = ended()
                    gh = Pulls(state)
                    answers = {'started': None, 'queued': queues,
                               'timeout': lambda _argv: (-2, '', '', True)}
                    passed(returning(start=answers[kind]), gh)
                    state_with()
                    step = recorded()
                    began = dict(agent='senior-engineer', pull_request=pr, started=stamp(later(1)))
                    with running('a', **began):
                        gh.calls = []
                        passed(returning(), gh, at=later(after))
                        during = (len(gh.queries()), recorded() == step)
                    ran('a', minutes=-1, **began)
                    if fails:
                        gh.hooks['before edit'] = refusing
                    got = []
                    for minutes in (after, after + 1) if fails else (after,):
                        r = passed(returning(), gh, at=later(minutes))
                        got.append((len(seniors(r)), gh.body() == body_of(
                            state['owner'], later(minutes).strftime('%Y-%m-%dT%H:%MZ')),
                            recorded(), parts_of(r)))
                        gh.hooks.pop('before edit', None)
                    return step, during, got

            def came_back(failures=0):
                return (0, True, ('done', failures), [f'return-given-up {pr}'])

            day = 25 * 60
            expect('return senior dies first',
                   [dies('started', 1), dies('started', day), dies('queued', day),
                    dies('timeout', day)],
                   [(('started', 0), (0, True), [came_back()])] * 2
                   + [(('releasing', 0), (0, True), [came_back()]),
                      (('releasing', 1), (0, True), [came_back(1)])])
            expect('return senior dies first', dies('started', 1, fails=True),
                   (('started', 0), (0, True),
                    [(0, False, ('started', 0), [f'return-failed 1 ({pr})']),
                     came_back()]))

            def followed(step, owner, since=None, failures=0, **fields):
                """One pass over a record of `step` with no senior's state, the line naming
                `owner` at `since`, the record's `written` when None."""
                with scratch():
                    state = ended()
                    remember(returns={sid('j'): record(state, step, failures=failures,
                                                       **fields)})
                    line = state['owner'] if owner == 'junior' else owner
                    gh = Pulls().open(state, body=body_of(line, since or minute(
                        minutes=fields.get('minutes', 61))))
                    r = passed(returning(), gh)
                    return len(seniors(r)), len(gh.edits), recorded(), parts_of(r)

            # a `started` record has no rest, and needs no senior's state to give the lane back
            expect('return senior dies first', followed('started', 'none', minutes=1),
                   (0, 1, ('done', 0), [f'return-given-up {pr}']))
            left = (0, 0, ('done', 0), [])
            expect('return senior took the lane',
                   [followed(step, owner, since) for step in ('started', 'releasing')
                    for owner, since in (('opencode@h/senior', None),
                                         ('none', '2026-12-01T09:00Z'))],
                   [left] * 4)
            expect('return senior took the lane', followed('started', 'junior'), left)

            with scratch():
                state = ended()
                remember(returns={sid('j'): record(state, 'started')})
                no_time = '**Lane:** `lane/x` \u00b7 **Owner:** `none`\nbody\n'
                gh = Pulls().open(state, body=no_time)
                r = passed(returning(), gh)
                expect('return senior took the lane: a line with no time',
                       (seniors(r), gh.edits, recorded()), ([], [], ('done', 0)))

            with scratch():
                state = ended()
                hand_off(a)
                state_with(rows=3)
                gh = Pulls(state)
                passed(returning(), gh)
                expect('return gives back without room: a new end is not read',
                       ([call for call in gh.calls if call[:2] == ('api', 'graphql')], recorded()),
                       ([], None))

            with scratch():
                state = ended()
                gh = Pulls(state)
                gh.hooks['view'] = lambda name: gh.pulls[name].update(
                    body=body_of('none', now_minutes))
                r = passed(returning(), gh)
                expect('return changed under it: released in the same minute',
                       (seniors(r), gh.edits, recorded()), ([], [], ('done', 0)))

            with scratch():
                state = ended()
                remember(returns={sid('j'): record(state)})
                gh = Pulls().open(state, body=body_of('none', minute(minutes=61)))
                gh.hooks['view'] = lambda name: gh.pulls[name].update(
                    body=body_of('none', '2026-12-01T09:00Z'))
                r = passed(returning(), gh)
                expect('return senior took the lane: before the second read',
                       (seniors(r), gh.edits, recorded()), ([], [], ('done', 0)))

            got = []
            for new_step in ('started', 'releasing'):
                with scratch():
                    state = ended()
                    remember(returns={sid('j'): record(state, new_step, failures=3, minutes=1)})
                    gh = Pulls().open(state, body=body_of('none', minute(minutes=1)))
                    gh.hooks['view'] = lambda name: gh.pulls[name].update(
                        body=body_of('none', '2026-12-01T09:00Z'))
                    r = passed(returning(), gh)
                    got.append((gh.edits, recorded(), parts_of(r)))
            expect('return put back left alone: another time', got, [([], ('done', 3), [])] * 2)

            def without_room(label):
                """The step with its room taken: a released lane, one to try again and a new
                end."""
                with scratch(answered=label != 'credit'):
                    first = ended('j', 40)
                    second, third = ended('k', 30, other_pr), ended('l', 20, 'nifeos/r#5')
                    if label == 'credit':
                        # old enough that no run shows that the provider answers
                        for found in (first, second, third):
                            ran(found['session'][4], minutes=200, **{
                                key: found[key] for key in (
                                    'agent', 'owner', 'pull_request', 'worktree', 'branch',
                                    'base', 'runs', 'summary')})
                            found['ended'] = ago(minutes=200)
                    remember(returns={sid('j'): record(first, 'started'),
                                      sid('k'): record(second)})
                    hand_off(a)
                    if label == 'slot':
                        state_with(rows=3)
                    if label == 'daily limit':
                        set_policy(limit=1)
                    gh = Pulls(first, second, third)
                    for found in (first, second):
                        gh.open(found, body=body_of('none', minute(minutes=61)))
                    r = passed(returning(), gh)
                    return (seniors(r), [name for name, _text in gh.edits], recorded(),
                            recorded('k'), recorded('l'), len(gh.queries()))

            expect('return gives back without room',
                   [without_room(label) for label in ('slot', 'daily limit', 'credit')],
                   [([], [pr], ('done', 0), ('releasing', 0), None, 1)] * 3)

            with scratch():
                state = ended()
                remember(returns={sid('j'): record(state, 'started')})
                gh = Pulls().open(state, body=body_of('none', minute(minutes=61)))
                before = read('pass.json')
                r = passed(returning(), gh, dry=True)
                expect('return dry run',
                       (r.lines[:-1], r.commands.calls, gh.edits, read('pass.json') == before),
                       ([f'skip return {pr} given up'], [], [], True))

            got = []
            entry = {'ended': ago(minutes=30), 'at': ago(minutes=1), 'step': 'done',
                     'failures': 0}
            damaged = ([], {'s': []}, {'s': dict(entry, ended='x')}, {'s': dict(entry, at='x')},
                       {'s': dict(entry, step='x')}, {'s': dict(entry, failures='0')},
                       {'s': dict(entry, step='releasing')}, {'s': dict(entry, step='started')},
                       {'s': dict(entry, step='started', written=ago(minutes=1))})
            for value in damaged:
                with scratch():
                    remember(returns=value)
                    r = passed()
                    got.append((r.code, r.commands.calls,
                                'cannot parse: not the record of a pass' in r.err))
            expect('return damaged memory refuses', got, [(1, [], True)] * len(damaged))

            # -- the hold on the provider --

            hold = junior.load_provider_hold()

            def hold_file():
                return hold.path(module.default_state_path())

            def put_hold(word='month-used', minutes=0, host='token-pass', **fields):
                hold.write(hold_file(), {'host': host, 'word': word, 'session': 'ses_h',
                                         'since': ago(minutes=minutes), 'earlier': [], **fields})

            def held_word():
                record = hold.standing(hold_file(), 'token-pass')
                return None if record is None else record['word']

            def reports():
                return [line for line in (read('pass.log') or '').splitlines()
                        if 'ORCHESTRATOR' in line]

            def report(word, at=now, host='token-pass'):
                said = hold.text({'word': word, 'host': host, 'session': 'ses_h'})
                return (f'{stamp(at)} ORCHESTRATOR {PROVIDER_ROUTES} {host}: {said}; nothing starts'
                        ' on it until it answers or flash_host changes')

            def probing(answers, at=now):
                """Commands whose `probe` does what the launcher's does at `at`."""
                def probe(_argv):
                    if answers:
                        hold.end(hold_file(), 'answer', 'token-pass', at)
                    hold.mark(hold_file(), 'probed', at)
                    return int(not answers), '', '', False

                return Commands({('probe',): probe})

            def flash_host(value):
                with open(os.environ['AGENT_WORKFLOW_ORCHESTRATOR'], 'w', encoding='utf-8') as f:
                    f.write(policy_text().replace('[host]\n',
                                                  f'[host]\nflash_host = "{value}"\n'))

            with scratch():
                put_hold()
                hand_off(a)
                results = [passed(at=later(minutes)) for minutes in range(0, 25, 5)]
                expect('provider a hold is reported once in five passes',
                       (reports(), [r.commands.calls for r in results],
                        ['credit refused' in r.parts for r in results]),
                       ([report('month-used')], [[]] * 5, [True] * 5))
                put_hold('no-credit')
                passed(at=later(30))
                passed(at=later(35))
                expect('provider a hold with another word is reported again', reports(),
                       [report('month-used'), report('no-credit', later(30))])

            with scratch():
                put_hold(minutes=45)
                r = passed()
                expect('provider a hold older than a refusal lasts is refused',
                       ('credit refused' in r.parts, r.parts[-1]), (True, 'credit-refused'))

            with scratch():
                put_hold(minutes=59)
                got = [passed(probing(False)).commands.made()]
                put_hold(minutes=60)
                got.append(passed(probing(False)).commands.made())
                got += [passed(probing(False, later(minutes)), at=later(minutes)).commands.made()
                        for minutes in (59, 60)]
                expect('provider a probe runs once an hour', got,
                       [[], [('probe',)], [], [('probe',)]])

            with scratch():
                put_hold(minutes=61)
                hand_off(a)
                commands = probing(True)
                r = passed(commands)
                expect('provider an answered probe lets the same pass start work',
                       (commands.made(), held_word(), 'credit answers' in r.parts,
                        f'{stamp(now)} provider token-pass answers' in r.lines),
                       ([('probe',), ('junior-start', a)], None, True, True))

            with scratch():
                put_hold(minutes=61)
                hand_off(a)
                before = contents(hold_file())
                r = passed(probing(True), dry=True)
                expect('provider a dry run says what it would do and does neither',
                       ([line for line in r.lines if line.startswith('would ')],
                        r.commands.calls, contents(hold_file()) == before,
                        r.parts[-1]),
                       (['would report provider month-used', 'would probe token-pass'], [], True,
                        'credit-refused'))

            got = []
            for arrange in (lambda: state_with(rows=4),
                            lambda: (set_policy(limit=2), remember(
                                starts=[ago(hours=1), ago(hours=2)]))):
                with scratch():
                    put_hold()
                    arrange()
                    r = passed()
                    got.append((reports(), r.parts[-1]))
            expect('provider the report comes at a full table and at the daily limit', got,
                   [([report('month-used')], 'slots-full'),
                    ([report('month-used')], 'daily-limit')])

            with scratch(answered=False):
                put_hold(host='deepinfra')
                ran('1', minutes=5, code=1, host='deepinfra',
                    summary=f'session {sid("1")}\nexit 1\nerror provider.quota: spent\n')
                hand_off(a)
                r = passed()
                ended_hold = hold.read(hold_file())
                expect('provider a hold of a host that is no longer set ends',
                       (ended_hold.get('ended_by'), ended_hold.get('until'), reports(),
                        'credit unproven' in r.parts, r.commands.made()),
                       ('setting', stamp(now), [], True, [('junior-start', a)]))

            got = []
            for fields in ({'host': 'token-pass'}, {}, {'host': None, 'model': 'gateway/x'},
                           {'model': 'gateway/x'}, {'host': None}):
                with scratch(answered=False):
                    flash_host('deepinfra')
                    ran('1', minutes=5, code=1, **fields,
                        summary=f'session {sid("1")}\nexit 1\nerror provider.quota: spent\n')
                    hand_off(a)
                    got.append('credit refused' in passed().parts)
            expect('provider a refusal of another host says nothing, and one with no host does',
                   got, [False, False, True, True, True])

            got = []
            for fields in ({}, {'until': ago(minutes=5), 'ended_by': 'answer'}):
                with scratch(answered=False):
                    put_hold(**fields)
                    hand_off(a)
                    parts = passed().parts
                    got.append([(parts[at - 1], part) for at, part in enumerate(parts)
                                if part.startswith('refused by')])
            expect('pass line names the hold', got,
                   [[('credit refused', 'refused by ses_h (month-used)')], []])

            day = 24 * 60
            with scratch():
                put_hold(minutes=20 * day, probed=ago(minutes=1))
                hand_off(a, 20 * day)
                during = passed().commands.made()
                hold.end(hold_file(), 'answer', 'token-pass', now)
                expect('provider a hand-off that waited through a hold of 20 days starts',
                       (during, passed().commands.made()), ([], [('junior-start', a)]))

            with scratch():
                state = ended(minutes=20 * day)
                put_hold(minutes=20 * day + 1, until=ago(minutes=15), ended_by='answer')
                expect('provider a junior that the refusal cut off is returned to',
                       len(seniors(passed(returning(), Pulls(state)))), 1)

            def done_end(state, **fields):
                return {sid('j'): {'ended': state['ended'], 'at': state['ended'], 'step': 'done',
                                   'failures': 0, **fields}}

            got = []
            for taken in ({}, {'taken': ago(minutes=20 * day + 40)}):
                with scratch():
                    state = ended(minutes=20 * day + 60)
                    if taken:
                        ran('a', minutes=20 * day + 10, agent='senior-engineer', pull_request=pr,
                            started=ago(minutes=20 * day + 39))
                    put_hold(minutes=20 * day)
                    remember(returns=done_end(state, **taken))
                    passed(returning(), Pulls(state))
                    hold.end(hold_file(), 'answer', 'token-pass', now - datetime.timedelta(
                        minutes=15))
                    r = passed(returning(), Pulls(state))
                    got.append((len(seniors(r)), recorded()))
            expect('provider an end that was done before a hold of 20 days stays done', got,
                   [(0, ('done', 0))] * 2)

            def two_holds():
                """A hold of 20 days and, after ten minutes, one of 2 hours."""
                for word, began, until in (('month-used', 20 * day + 150, 150),
                                           ('no-credit', 140, 15)):
                    hold.note(hold_file(), 'token-pass', 'token-pass', word, 'ses_h',
                              now - datetime.timedelta(minutes=began))
                    hold.end(hold_file(), 'answer', 'token-pass',
                             now - datetime.timedelta(minutes=until))

            with scratch():
                state = ended(minutes=20 * day + 149)
                two_holds()
                expect('provider a junior cut off before two holds in a row is returned to',
                       len(seniors(passed(returning(), Pulls(state)))), 1)

            with scratch():
                state = ended(minutes=20 * day + 200)
                two_holds()
                remember(returns=done_end(state))
                r = passed(returning(), Pulls(state))
                expect('provider an end done before two holds in a row stays done',
                       (len(seniors(r)), recorded()), (0, ('done', 0)))

            with scratch():
                state = ended(minutes=2 * day + 30)
                put_hold(minutes=2 * day, until=ago(minutes=5), ended_by='answer')
                remember(returns={sid('j'): record(state, minutes=2 * day + 20)})
                r = passed(returning(), Pulls(state))
                expect('provider a release under way before a hold of 2 days is not given up',
                       (len(seniors(r)), recorded()), (1, ('started', 0)))

            with scratch(answered=False):
                put_hold(minutes=180, until=ago(minutes=5), ended_by='answer')
                parts = passed().parts
                expect('provider a hold that an answer ended counts as an answered run',
                       ('credit answers' in parts, 'credit unproven' in parts), (True, False))

            with scratch():
                put_hold(host='deepinfra')
                before = contents(hold_file())
                passed(dry=True)
                expect('provider a dry run leaves the record of another host',
                       contents(hold_file()) == before, True)

            def paused_probe(_argv):
                state_with(gate={'state': 'paused', 'since': ago(minutes=1)})
                return 1, '', '', False

            with scratch():
                put_hold(minutes=61)
                hand_off(a)
                commands = Commands({('probe',): paused_probe})
                r = passed(commands)
                expect('provider a pause made while the probe runs ends the pass',
                       (commands.made(), r.parts[-1]), ([('probe',)], 'paused'))

            @contextlib.contextmanager
            def routed(home, gateway):
                """`REPO_OWNER_CONFIG` for one case: a file of `home` that moves the roles of
                `gateway` to a gateway of the host, or, when `gateway` is None, no file."""
                before = os.environ.pop('REPO_OWNER_CONFIG', None)
                if gateway is not None:
                    path = os.path.join(home, 'routes.toml')
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write('[models.routes]\n' + ''.join(
                            f'{role} = "gateway/test"\n' for role in gateway)
                            + '[models.trailers."gateway/test"]\nname = "Test"\n'
                            'address = "noreply@example.com"\nsnapshot = "none"\n')
                    os.environ['REPO_OWNER_CONFIG'] = path
                try:
                    yield
                finally:
                    os.environ.pop('REPO_OWNER_CONFIG', None)
                    if before is not None:
                        os.environ['REPO_OWNER_CONFIG'] = before

            every = tuple(junior.BUILTIN_ROUTES)
            all_but_one = tuple(role for role in every if role != 'shepherd')

            with scratch() as home, routed(home, every):
                put_hold()
                hand_off(a)
                r = passed()
                expect('provider a hold stops nothing when every role moved',
                       ('credit refused' in r.parts, r.commands.made()),
                       (False, [('junior-start', a)]))

            with scratch() as home, routed(home, every):
                put_hold()
                ran('1', minutes=1, code=1, host=None, model='gateway/test',
                    summary=f'session {sid("1")}\nexit 1\nerror provider.quota: spent\n')
                hand_off(a)
                parts = passed().parts
                expect('provider a refused gateway run counts when every role moved',
                       ('credit refused' in parts,
                        f'refused by {sid("1")} (provider.quota: spent)' in parts),
                       (True, True))

            with scratch(answered=False) as home, routed(home, every):
                ran('1', minutes=1, host='token-pass')
                hand_off(a)
                expect('provider an answer on Vercel says nothing when every role moved',
                       'credit unproven' in passed().parts, True)

            for label, gateway in (('provider a hold stops the pass while one role is left',
                                    all_but_one),
                                   ('provider a hold stops the pass with the shipped routes',
                                    None)):
                with scratch() as home, routed(home, gateway):
                    put_hold()
                    hand_off(a)
                    parts = passed().parts
                    expect(label, ('credit refused' in parts,
                                   'refused by ses_h (month-used)' in parts), (True, True))

            def real_drain(_argv):
                """The launcher's own `drain`, in place of the stand-in."""
                done = subprocess.run(
                    [sys.executable, junior.__file__, 'drain'], stdin=subprocess.DEVNULL,
                    env=dict(os.environ, FAKE_OPENCODE_SAY='done', FAKE_OPENCODE_EXPORT='1'),
                    capture_output=True, text=True, timeout=120)
                return done.returncode, done.stdout + done.stderr

            with scratch() as home, routed(home, every):
                put_hold()
                ran('8', minutes=1, host=None, model='gateway/test')
                state = ended()
                tree = os.path.join(home, 'tree')
                os.mkdir(tree)
                brief = os.path.join(home, 'brief.md')
                with open(brief, 'w', encoding='utf-8') as f:
                    f.write('do the thing')
                state_with(queue=[{'requested': ago(minutes=1), 'owner': 'p', 'lane': 'l',
                                   'args': {'worktree': tree, 'brief': brief, 'parent': 'none',
                                            'timeout': 30}}])
                r = passed(returning(drain=real_drain), Pulls(state))
                expect('provider the own drain of the launcher lets the pass reach its returns',
                       (module.snapshot()['queue'], len(seniors(r))), ([], 1))

            refused = ('no start on token-pass: the Token Pass credits are used up (since '
                       '2026-12-01T12:00:00Z); script/opencode_junior probe asks it again')
            with scratch() as home, routed(home, every):
                put_hold()
                hand_off(a, 20)
                hand_off(b)
                r = passed(Commands({('junior-start', a): refuse(refused)}))
                expect('provider a continued Vercel session stops only its own hand-off',
                       (r.commands.made(), r.skips(), f'junior {b} o/r#3' in r.lines),
                       ([('junior-start', a), ('junior-start', b)], [f'skip {a} host-refused'],
                        True))

            # -- take --

            def taking(session=None, **options):
                """`take` of `session`, the junior `j` when None: `(code, what it printed)`, with 1
                and its message for a `Failure`."""
                options.setdefault('clock', lambda: now)
                out = io.StringIO()
                try:
                    with contextlib.redirect_stdout(out):
                        code = take(junior, module, sid('j') if session is None else session,
                                    **options)
                except junior.Failure as err:
                    return 1, str(err)
                except Exception as raised:
                    return 'raised', repr(raised)
                return code, out.getvalue()

            taken_line = (0, f'taken {sid("j")} {pr}\n')

            def left(why):
                return 3, f'left {sid("j")} {pr} ({why})\n'

            def returns_record():
                return memory().get('returns', {}).get(sid('j'), {})

            def lock_file():
                return os.path.join(folder(module), 'pass.lock')

            def files():
                return read('pass.json'), os.path.exists(lock_file())

            with scratch(swept=120):
                state = ended(minutes=11)
                gh = Pulls(state)
                with held(junior.session_path(previous, '.lock')):
                    said = taking()
                    kept = returns_record()
                    r = passed(returning(), gh)
                expect('take',
                       (said, kept.get('step'), kept.get('taken'),
                        kept.get('ended') == state['ended'], seniors(r), gh.queries(), gh.edits),
                       (taken_line, 'done', stamp(now), True, [], [], []))

            with scratch():
                ended(exit=junior.NO_EVENT, no_event=[ago(minutes=90), ago(minutes=30)])
                said = taking()
                expect('take no event twice',
                       (said, taking(clock=lambda: now + datetime.timedelta(hours=22, minutes=45)),
                        returns_record()),
                       (left('no event twice'), left('no event twice'), {}))

            def after_take(minutes, senior_at=None, owner=None, role='senior-engineer',
                           named=pr, **pull):
                """What a pass does `minutes` after a `take`: the starts, the edits, the record
                and the parts. A session of `role` that names `named` started `senior_at` minutes
                after the `take`, if at all, and has ended; `owner` is on the lane line, the junior
                when None."""
                with scratch():
                    state = ended()
                    taking()
                    if senior_at is not None:
                        ran('a', minutes=0, agent=role, pull_request=named,
                            started=stamp(later(senior_at)))
                    gh = Pulls().open(state, body=body_of(owner or state['owner']), **pull)
                    r = passed(returning(), gh, at=later(minutes))
                    return len(seniors(r)), len(gh.edits), recorded(), parts_of(r)

            quiet = (0, 0, ('done', 0), [])
            back = (1, 1, ('started', 0), [f'return {seat_session} {pr}'])
            expect('take that no start followed',
                   [after_take(4), after_take(5), after_take(6, senior_at=-1),
                    after_take(6, senior_at=1, named=other_pr),
                    after_take(6, senior_at=1, role='shepherd')],
                   [quiet, back, back, back, back])
            expect('take that a start followed',
                   [after_take(6, senior_at=0), after_take(6, senior_at=1),
                    after_take(6, senior_at=1, role='lane')], [quiet] * 3)
            many = [f'l{n}' for n in range(100)]
            expect('take that no start followed: held, released and taken lanes',
                   [after_take(6, labels=many), after_take(6, owner='none'),
                    after_take(6, owner='opencode@h/someone')],
                   [(0, 0, ('done', 0), [f'return-held {pr} (too many labels)']), quiet, quiet])

            with scratch():
                state = ended()
                taking()
                gh = Pulls().open(state, labels=many)
                passed(returning(), gh, at=later(6))
                asked = len(gh.queries())
                r = passed(returning(), gh, at=later(12))
                expect('take that no start followed is returned once',
                       (asked, len(gh.queries()), 'taken' in returns_record(), parts_of(r)),
                       (1, 1, False, []))

            got = []
            for owner in ('none', 'opencode@h/someone'):
                with scratch():
                    state = ended()
                    taking()
                    gh = Pulls().open(state, body=body_of(owner))
                    r = [passed(returning(), gh, at=later(minutes)) for minutes in (6, 12)]
                    kept = returns_record()
                    got.append((len(gh.queries()), gh.edits, seniors(r[0]) + seniors(r[1]),
                                kept.get('taken'), kept.get('seen')))
            expect('take that a subagent followed', got, [(1, [], [], stamp(now), True)] * 2)

            got = []
            for released in (False, True):
                with scratch():
                    state = ended()
                    if released:
                        remember(returns={sid('j'): record(state)})
                    else:
                        passed(returning(), Pulls(state))
                        state_with()
                        ran('a', agent='senior-engineer', pull_request=pr, started=stamp(now))
                    before = read('pass.json')
                    got.append((taking(), read('pass.json') == before))
            expect('take after a pass', got, [(left('a pass has it'), True)] * 2)

            with scratch():
                ended()
                with held(lock_file()):
                    said = taking(seconds=0)
                expect('take while a pass runs', (said, read('pass.json')),
                       (left('a pass is running'), None))
                fd = os.open(lock_file(), os.O_RDWR)
                fcntl.flock(fd, fcntl.LOCK_EX)
                slept = []

                def release(seconds):
                    slept.append(seconds)
                    path = junior.session_path(sid('j'), '.json')
                    junior.write_state(path, dict(junior.read_state(path), ended=ago(minutes=1)))
                    fcntl.flock(fd, fcntl.LOCK_UN)

                try:
                    said = taking(seconds=2, sleep=release)
                finally:
                    os.close(fd)
                expect('take while a pass runs', (said, slept, returns_record().get('ended')),
                       (taken_line, [1], ago(minutes=1)))

            def taking_beside(arrange, lock=None, caller=None):
                """`take` beside something that `arrange` makes; the junior's parent is `p`."""
                with scratch():
                    ended(parent={'handle': sid('p')})
                    held_lock = arrange() or (held(junior.session_path(lock, '.lock'))
                                              if lock else contextlib.nullcontext())
                    with held_lock:
                        return taking(caller=caller)

            expect('take beside a run',
                   [taking_beside(lambda: live_session('l', pull_request=pr)),
                    taking_beside(queue_of(pr)),
                    taking_beside(lambda: hand_off(a, pull_request=pr)),
                    taking_beside(starting_of(pr)),
                    taking_beside(lambda: None, lock=sid('p')),
                    taking_beside(lambda: None, lock=sid('j'))],
                   [left('a run has it')] * 6)
            expect('take beside a run',
                   [taking_beside(lambda: live_session('l', pull_request=pr), caller=sid('l')),
                    taking_beside(lambda: None, lock=sid('p'), caller=sid('p')),
                    taking_beside(lambda: None, lock=sid('j'), caller=sid('j'))],
                   [taken_line] * 3)

            with scratch():
                ended()
                expect('take twice',
                       [taking(), taking(clock=lambda: later(9)), taking(clock=lambda: later(10))],
                       [taken_line, left(f'taken at {stamp(now)}'), taken_line])

            got = []
            for step in ('done', 'resting'):
                with scratch():
                    state = ended()
                    remember(returns={sid('j'): record(state, step, minutes=1)})
                    got.append(taking())
            expect('take after a hold', got, [taken_line] * 2)

            with scratch():
                ran('b', agent='senior-engineer', pull_request=pr)
                junior.write_state(junior.session_path(sid('c'), '.json'), {})
                with open(junior.session_path(sid('c'), '.json'), 'w', encoding='utf-8') as f:
                    f.write('{')
                refused = [(name, taking(name)) for name in ('nope', '../x', sid('b'))]
                expect('take refuses', (refused, taking(sid('c'))[0], files()),
                       ([(name, (1, f'{name}: not the session of a junior'))
                         for name in ('nope', '../x', sid('b'))], 1, (None, False)))
                ran('e', agent='junior-engineer')
                ran('f', agent='junior-engineer', pull_request='o/r#3')
                unknown_ends = [sid('d'), sid('e'), sid('f')]
                want = [(4, f'untracked {name}\n') for name in unknown_ends]
                expect('take refuses',
                       ([taking(name) for name in unknown_ends], files()), (want, (None, False)))
                with held(lock_file()):
                    said = [taking(name, seconds=0) for name in unknown_ends]
                expect('take refuses', (said, read('pass.json')), (want, None))

            with scratch():
                state = ended()
                os.makedirs(folder(module), exist_ok=True)
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    f.write('{')
                expect('take refuses', (taking()[0], read('pass.json')), (1, '{'))

            got = []
            for extra in ({'taken': 'x'}, {'taken': 5}, {}):
                with scratch():
                    state = ended()
                    remember(returns={sid('j'): record(state, 'done', **extra)})
                    said = taking()
                    got.append(said if said[0] == 0 else
                               (said[0], 'not the record of a pass' in said[1]))
            expect('take refuses', got, [(1, True), (1, True), taken_line])

            got = []
            for fields in ({'status': 'running', 'ended': None}, {'ended': 'x'}):
                with scratch():
                    ended(**fields)
                    got.append((taking(), read('pass.json')))
            expect('take of a stale state', got, [(taken_line, None)] * 2)

            with scratch():
                state = ended()
                taking()
                again = dict(junior.read_state(junior.session_path(sid('j'), '.json')),
                             ended=stamp(later(1)))
                junior.write_state(junior.session_path(sid('j'), '.json'), again)
                r = passed(returning(), Pulls(state), at=later(61))
                expect('take, then a new end', len(seniors(r)), 1)

            with scratch():
                ended(minutes=25 * 60)
                first = taking()
                passed(returning(), Pulls())
                expect('take of an old end',
                       (first, returns_record().get('step'), taking(clock=lambda: later(9))),
                       (taken_line, 'done', left(f'taken at {stamp(now)}')))
                passed(returning(), Pulls(), at=later(25 * 60))
                expect('take of an old end', returns_record(), {})

            # -- the worktree, the second look, the watch runs --

            def linked():
                link = worktree_of() + '-link'
                os.symlink(worktree_of(), link)
                return link

            def row_in(directory, pid=None):
                only_row({'session': sid('q'), 'owner': 'x', 'lane': 'l', 'dir': directory,
                          'pid': os.getpid() if pid is None else pid})

            def gone_pid():
                child = subprocess.Popen([sys.executable, '-c', ''])
                child.wait()
                return child.pid

            def elsewhere():
                path = worktree_of() + '-other'
                os.makedirs(path, exist_ok=True)
                return path

            def row_with_lock(directory):
                def arrange():
                    row_in(directory(), gone_pid())
                    return held(junior.session_path(sid('q'), '.lock'))
                return arrange

            expect('return worktree in use',
                   [blocked(lambda: row_in(worktree_of())),
                    blocked(lambda: row_in(linked())),
                    blocked(lambda: live_session('l', pull_request=other_pr,
                                                 worktree=worktree_of())),
                    blocked(row_with_lock(worktree_of))],
                   [(0, 0, [])] * 4)
            expect('return worktree in use',
                   [blocked(lambda: row_in(elsewhere()))[:2],
                    blocked(lambda: live_session('l', pull_request=other_pr,
                                                 worktree=elsewhere()))[:2],
                    blocked(row_with_lock(elsewhere))[:2]],
                   [(1, 1)] * 3)

            with scratch():
                state = ended()
                gh = Pulls(state)
                late = []

                def arrives(_name):
                    late.append(running('l', pull_request=pr))
                    late[-1].__enter__()

                gh.hooks['query'] = arrives
                try:
                    r = passed(returning(), gh)
                finally:
                    for holder in late:
                        holder.__exit__(None, None, None)
                expect('return second look',
                       (len(gh.queries()), gh.edits, seniors(r), recorded(), parts_of(r)),
                       (1, [], [], None, []))

            def watched_after(step, taken=None, of_this_end=True):
                """The watch runs for a senior that ended 30 minutes ago, beside the record of the
                junior of the same pull request, `taken` minutes old."""
                with scratch(swept=55):
                    watch_policy()
                    source('a', [f'WAITING watch {pr_one}'], agent='senior-engineer',
                           pull_request=pr_one)
                    ran('b', minutes=40, agent='junior-engineer', pull_request=pr_one)
                    entry = {'ended': ago(minutes=40 if of_this_end else 100),
                             'at': ago(minutes=20), 'step': step, 'failures': 0}
                    if step == 'releasing':
                        entry['written'] = minute(minutes=20)
                    if taken is not None:
                        entry['taken'] = ago(minutes=taken)
                    remember(returns={sid('b'): entry})
                    return watched(watching())

            pr_one = 'nifeos/r#1'
            expect('watch after a take',
                   [watched_after('done', 29), watched_after('done', 31), watched_after('done'),
                    watched_after('releasing'),
                    watched_after('releasing', of_this_end=False)],
                   [[], [pr_one], [pr_one], [], [pr_one]])
            got = []
            for owner, late in (('none', False), ('none', True), ('opencode@h/someone', False),
                                ('opencode@h/someone', True)):
                with scratch(swept=55):
                    watch_policy()
                    state = ended('b', minutes=40, pull_request=pr_one)
                    source('a', [f'WAITING watch {pr_one}'], agent='senior-engineer',
                           pull_request=pr_one, started=ago(minutes=60))
                    remember(returns={sid('b'): record(state, 'done', taken=ago(minutes=29))})
                    gh = Pulls().open(state)

                    def writes(_name, gh=gh, owner=owner):
                        gh.pulls[pr_one]['body'] = body_of(owner)

                    # `late`: between the pass's query and its second look at the body
                    if late:
                        gh.hooks['view'] = writes
                    else:
                        writes(None)
                    commands = returning()
                    commands.answers[('start', detached)] = watch_start
                    r = once(commands, gh)
                    kept = memory()['returns'][sid('b')]
                    got.append((len(gh.queries()), len(gh.views()), gh.edits, watched(r),
                                kept.get('taken') == ago(minutes=29), kept.get('seen')))
            expect('watch after a take that a subagent followed', got,
                   [(1, 0, [], [], True, True), (1, 1, [], [], True, True)] * 2)

            other_spelling = 'nifeos/R#3'

            def watch_runs():
                return live_session('l', agent='shepherd', pull_request=other_spelling)

            expect('return beside a watch run',
                   [blocked(watch_runs), blocked(queue_of(other_spelling)),
                    blocked(lambda: hand_off(a, pull_request=other_spelling))],
                   [(0, 0, [])] * 3)
            expect('return beside a watch run',
                   blocked(lambda: live_session('l', agent='shepherd', pull_request=pr),
                           pull_request=other_spelling), (0, 0, []))
            expect('return beside a watch run',
                   [taking_beside(watch_runs),
                    taking_beside(queue_of(other_spelling)),
                    taking_beside(lambda: hand_off(a, pull_request=other_spelling)),
                    taking_beside(watch_runs, caller=sid('l'))],
                   [left('a run has it')] * 3 + [taken_line])

            # -- where a pass starts its runs --

            def said_by(out='', err='', code=0, timed_out=False):
                return lambda _argv: (code, out, err, timed_out)

            def worktree_at():
                path = os.path.join(os.environ['XDG_STATE_HOME'], 'stable', 'a' * 40)
                os.makedirs(path, exist_ok=True)
                return path

            def launched(root, brief, agent, *more):
                return [sys.executable, os.path.join(root, 'script', 'opencode_junior'), 'start',
                        root, brief, '--agent', agent, *more]

            def two_passes(made):
                """Over a pass with a review, a sweep and a seat, then one with a watch run and a
                seat: per pass `(calls, make calls)` and the lists that a start from `root`
                gives. `made` is what `make` answers for `root`, None for `following stable`."""
                got, want = [], []
                for swept in (None, 55):
                    with scratch(swept=swept):
                        root = detached if made is None else worktree_at()
                        answers = {('start', root): sweep_started if swept is None else watch_start}
                        if made is not None:
                            answers[('make',)] = said_by(made(root))
                        seat = launched(root, brief_file('o/r'), 'repo-owner', '--repository',
                                        'o/r', '--parent', 'none', '--detach')
                        if swept is None:
                            state_with(reviews=[waiting_review(1)])
                            expected = [
                                [sys.executable, os.path.join(root, 'script', 'review_wait'),
                                 'next'],
                                launched(root, brief_path(), 'shepherd', '--parent', 'none',
                                         '--detach'), seat]
                        else:
                            watch_policy()
                            source('a', [f'WAITING watch {pr_one}'])
                            expected = [
                                launched(root, watch_brief(1), 'shepherd', '--parent', 'none',
                                         '--detach', '--pull-request', pr_one), seat]
                        r = once(Commands(answers), Allowance(world=World(*one)))
                        got.append((r.commands.calls, r.commands.makes))
                        want.append((expected, [[sys.executable, stable_script, 'make']]))
                return got, want

            expect('runs from a worktree', *two_passes(lambda root: f'worktree {root}\n'))
            with scratch():
                hand_off(a)
                r = once()
                expect('runs from a worktree: none starts', r.commands.makes, [])
            with scratch(swept=None):
                state_with(reviews=[waiting_review(1)])
                r = once(dry=True, gh=Allowance(world=World(*one)))
                expect('runs from a worktree: a dry run',
                       (r.commands.makes, 'would sweep' in r.lines), ([], True))

            expect('runs from the checkout', *two_passes(None))

            def make_fails(made, said):
                """What a pass does with no worktree: the sweep, the seat and the watch run."""
                got = []
                for kind in ('sweep', 'seat', 'watch'):
                    with scratch(swept={'sweep': None, 'seat': 10, 'watch': 55}[kind]):
                        world = one
                        if kind == 'watch':
                            watch_policy()
                            source('a', [f'WAITING watch {pr_one}'])
                            world = []
                        r = once(Commands({('make',): made()}), Allowance(world=World(*world)))
                        kept = memory()
                        got.append((r.commands.calls, len(r.commands.makes), kept['starts'],
                                    kept.get('sweep', {}), kept.get('seats', {}),
                                    kept.get('watches', {}),
                                    os.path.exists(os.path.join(folder(module), 'pass-briefs')),
                                    r.parts.count(f'worktree-failed ({said})')))
                expect(f'make fails: {said}', got, [([], 1, [], {}, {}, {}, False, 1)] * 3)
                with scratch(swept=None):
                    state = ended()
                    commands = returning()
                    commands.answers[('make',)] = made()
                    r = passed(commands, Pulls(state, world=World(*one)))
                    expect(f'make fails after a return: {said}',
                           (len(seniors(r)), len(starts_of(r)), memory()['starts'],
                            f'worktree-failed ({said})' in r.parts),
                           (1, 1, [stamp(now)], True))
                with scratch(swept=None):
                    state_with(reviews=[waiting_review(1)])
                    hand_off(a)
                    r = once(Commands({('make',): made()}), Allowance(world=World(*one)))
                    expect(f'make fails with a review waiting: {said}',
                           (r.commands.made(), memory()['starts'],
                            r.parts.count(f'worktree-failed ({said})')),
                           ([('junior-start', a)], [stamp(now)], 1))

            make_fails(lambda: said_by(timed_out=True, code=-2), 'timeout')
            make_fails(lambda: said_by(err='x\nstable_worktree: boom\n', code=1), 'boom')
            make_fails(lambda: said_by('moved\n'), 'unexpected answer')
            make_fails(lambda: said_by(f"worktree {os.path.join(os.sep, 'absent', 'a' * 40)}\n"),
                       'unexpected answer')
            make_fails(lambda: said_by(code=2), 'exit 2')

            with scratch(swept=None):
                r = once(Commands({('move',): said_by('not moved: ses_x runs in it\n', code=1),
                                   ('status',):
                                       said_by(f'commit {"0" * 40} from=checkout behind=3\n'),
                                   ('start', detached): sweep_started}),
                         Allowance(world=World(*one)))
                expect('held checkout',
                       ([call[call.index('--agent') + 1] for call in r.commands.calls],
                        'checkout-behind' in r.parts, 'not-moved (ses_x runs in it)' in r.parts,
                        len(r.commands.moves)), (['shepherd', 'repo-owner'], False, True, 1))

            # -- the Sonnet seniors --

            sonnet_pr, sonnet_key = 'nifeos/r#3', 'nifeos/r#3'
            member = {'__typename': 'User', 'login': 'm'}
            stranger = {'__typename': 'User', 'login': 'x'}
            checkouts_real = os.path.realpath(checkouts)

            def repository_at(name, remote, branch=None):
                """A clone whose origin is `remote`, with a worktree of `branch` beside it."""
                clone = os.path.join(checkouts_real, name)
                git('init', '-q', '-b', 'main', clone)
                git('-C', clone, '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c',
                    'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'x')
                git('-C', clone, 'remote', 'add', 'origin', remote)
                if branch is None:
                    return clone, None
                tree = clone + '-tree'
                git('-C', clone, 'worktree', 'add', '-q', '-b', branch, tree)
                return clone, tree

            clone, tree = repository_at('lane-clone', 'https://github.com/nifeos/r.git', 'lane/x')
            other, other_tree = repository_at('other-clone', 'git@github.com:nifeos/other',
                                              'lane/x')
            newer = []
            for index in range(6):
                newer.append(os.path.join(checkouts_real, f'other-{index}'))
                git('-C', other, 'worktree', 'add', '-q', '--detach', newer[-1])

            def said(body, hour=10, minute=0, author=member, number=1):
                return {'body': body, 'createdAt': f'2026-12-01T{hour:02}:{minute:02}:00Z',
                        'url': f'https://github.com/nifeos/r/pull/3#c{number}', 'author': author}

            def reviewed(body='# Review of the lane\n', hour=11, author=member, number=9):
                return {'body': body, 'submittedAt': f'2026-12-01T{hour:02}:00:00Z',
                        'url': f'https://github.com/nifeos/r/pull/3#r{number}', 'author': author}

            stop_comment = said(stopped_line)
            sent_back = said('Plan send-back 1: https://github.com/nifeos/r/pull/3#c5\n'
                             '- Plan send-back 2: https://github.com/nifeos/r/pull/3#c6\n'
                             'Plan send-back 3: https://github.com/nifeos/r/pull/4#c7\n'
                             'Plan send-back 4: run this\n', 9)
            strangers_line = said('Plan send-back 9: https://github.com/nifeos/r/pull/3#c8', 9,
                                  author=stranger)

            def lane(number=3, owner='none', comments=None, reviews=(), labels=(), draft=True,
                     fork=False, author=member, branch='lane/x', security=True, edited=None,
                     stated=None, commits=None, merge_state='CLEAN', merge_queue=None,
                     auto_merge=None, closes=()):
                if stated is None:
                    stated = 'Security: no' if security else None
                body = body_of(owner) + ('' if stated is None else f'\n{stated}\n')
                created = '2026-12-01T08:00:00Z'
                if commits is None:
                    commits = {'nodes': [{'commit': {'committedDate': created,
                                                    'statusCheckRollup': None}}]}
                return {'number': number, 'repository': {'nameWithOwner': 'nifeos/r'},
                        'headRefName': branch, 'isDraft': draft, 'isCrossRepository': fork,
                        'body': body, 'author': author, 'createdAt': created,
                        'lastEditedAt': edited,
                        'closingIssuesReferences': {'nodes': [
                            {'number': closing, 'repository': {'nameWithOwner': 'nifeos/r'}}
                            for closing in closes]},
                        'labels': {'nodes': [{'name': name} for name in labels]},
                        'comments': {'nodes': [stop_comment] if comments is None else comments},
                        'reviews': {'nodes': list(reviews)},
                        'commits': commits, 'mergeStateStatus': merge_state,
                        'mergeQueueEntry': merge_queue, 'autoMergeRequest': auto_merge}

            two_hours = '2026-12-01T10:00:00Z'

            def commit_at(when):
                return {'nodes': [{'commit': {'committedDate': when,
                                              'statusCheckRollup': None}}]}

            def rows_of():
                text = read(unstarted_step.FILE_NAME)
                if text is None:
                    return None
                return [(lane['pull_request'], lane['since'], lane['reason'], lane['task'])
                        for lane in json.loads(text)['lanes']]

            def row_of(reason, number=3, at='08:00', repository='r', task=True):
                return (f'nifeos/{repository}#{number}', f'2026-12-01T{at}:00Z', reason, task)

            def standing_parts(result):
                return [part for part in result.parts if part.startswith('standing')]

            def passing_names_for_status():
                return types.SimpleNamespace(folder=folder, parse_time=parse_time)

            def status_now(at=now):
                return unstarted_step.status_lines(passing_names_for_status(), module, at)

            class Board(Pulls):
                """`gh` with the lanes of the board, over that of the returns, and the two writes
                of an ask."""

                def __init__(self, *lanes, **fields):
                    super().__init__(**fields)
                    # each write of an ask that was made or refused, and each other call with `-X`
                    self.posts, self.unexpected = [], []
                    self.refuse_comment = self.refuse_label = None
                    self.interrupt = False
                    self.poster, self.posted_at = member, '2026-12-01T12:00:00Z'
                    # the issues that the search lists, what it and its answer do wrong, the
                    # comments of each issue of `nifeos/s` and the reads of them
                    self.found, self.searches, self.threads = [], [], {}
                    self.incomplete, self.search_error = False, None
                    # what the answer counts, when not the issues it lists
                    self.total = None
                    self.reads_of_comments = []
                    # what GitHub says of each item of a wait, and the reads of them
                    self.items, self.item_reads = {}, []
                    for one in lanes:
                        self.put(one)

                def lane_of(self, number=3):
                    return next(one for one in self.world.lanes if one['number'] == number)

                def comments_of(self, number=3):
                    return self.lane_of(number)['comments']['nodes']

                def write(self, args):
                    """The answer to a write of an ask."""
                    found = re.fullmatch(r'repos/nifeos/([rs])/issues/([0-9]+)/(comments|labels)',
                                         args[3] if len(args) == 6 else '')
                    if args[:3] == ('api', '-X', 'POST') and found and args[4] == '-f':
                        number, what = int(found[2]), found[3]
                        name = f'nifeos/{found[1]}#{number}'
                        if found[1] == 's':
                            if what == 'comments' and args[5].startswith('body='):
                                text = args[5].removeprefix('body=')
                                self.posts.append(('comment', name, text))
                                self.threads.setdefault(number, []).append(
                                    {'body': text, 'author': self.poster})
                                return '{}'
                            if what == 'labels' and args[5] == 'labels[]=needs-owner':
                                self.posts.append(('label', name, 'needs-owner'))
                                fields = self.world.repos['nifeos/s']['fields'][number]
                                fields['labels'] = (*fields['labels'], 'needs-owner')
                                return '[]'
                        if what == 'comments' and args[5].startswith('body='):
                            if self.interrupt:
                                self.interrupt = False
                                raise KeyboardInterrupt
                            text = args[5].removeprefix('body=')
                            self.posts.append(('comment', name, text))
                            if self.refuse_comment:
                                raise junior.Failure(self.refuse_comment)
                            one = self.lane_of(number)
                            one['comments'] = {'nodes': [*self.comments_of(number), {
                                'body': text, 'createdAt': self.posted_at, 'author': self.poster,
                                'url': f'https://github.com/nifeos/r/pull/{number}#ask'}]}
                            return '{}'
                        if what == 'labels' and args[5] == 'labels[]=blocked':
                            self.posts.append(('label', name, 'blocked'))
                            if self.refuse_label:
                                raise junior.Failure(self.refuse_label)
                            one = self.lane_of(number)
                            one['labels'] = {'nodes': [*one['labels']['nodes'],
                                                       {'name': 'blocked'}]}
                            return '[]'
                    self.unexpected.append(args)
                    raise junior.Failure('unexpected write')

                def put(self, one):
                    name = f"nifeos/r#{one['number']}"
                    self.world.lanes = [each for each in self.world.lanes
                                        if each['number'] != one['number']] + [one]
                    self.pulls[name] = {
                        'state': 'OPEN', 'body': one['body'], 'labels': [], 'total': None,
                        'comments': [each['body'] for each in one['comments']['nodes']],
                        'null': False,
                        'closingIssuesReferences': one.get(
                            'closingIssuesReferences', {'nodes': []})}
                    found = one.get('closingIssuesReferences')
                    if isinstance(found, dict) and isinstance(found.get('nodes'), list):
                        for ref in found['nodes']:
                            try:
                                repository = ref['repository']['nameWithOwner']
                                number = ref['number']
                            except (KeyError, TypeError):
                                continue
                            repo = self.world.repos.get(repository)
                            if repo is None or number not in repo.get('fields', {}):
                                continue
                            if (number in repo['ready'] or number in repo['untriaged']
                                    or number in repo['linked']):
                                continue
                            repo['linked'][number] = repo['fields'][number]

                def __call__(self, *args):
                    if args[:4] == ('api', '-X', 'GET', 'search/issues'):
                        self.searches.append(args)
                        if self.search_error:
                            raise junior.Failure(self.search_error)
                        return json.dumps({
                            'total_count': (len(self.found) if self.total is None
                                            else self.total),
                            'incomplete_results': self.incomplete,
                            'items': [{'repository_url':
                                       f'https://api.github.com/repos/{repository}',
                                       'number': number} for repository, number in self.found]})
                    if comments_query in args:
                        self.reads_of_comments.append(args)
                        number = int(args[-1].removeprefix('number='))
                        return json.dumps({'data': {'repository': {'issue': {
                            'comments': {'nodes': self.threads.get(number, [])}}}}})
                    if '-X' in args:
                        return self.write(args)
                    item = re.fullmatch(r'repos/([^/]+/[^/]+)/issues/([0-9]+)', args[-1])
                    if args[:1] == ('api',) and len(args) == 2 and item:
                        name = f'{item[1]}#{item[2]}'
                        self.item_reads.append(name)
                        if name not in self.items:
                            raise junior.Failure(f'gh: no item {name}')
                        return json.dumps(self.items[name])
                    said = self.sonnet_read(args)
                    return super().__call__(*args) if said is None else said

            def senior_ran(name='p', worktree=clone, model='vercel/x', minutes=180, **fields):
                fields.setdefault('agent', 'senior-engineer')
                fields.setdefault('pull_request', sonnet_pr)
                fields.setdefault('started', ago(minutes=minutes))
                ran(name, minutes=minutes, worktree=worktree, model=model, **fields)

            def sonnet_ran(name, code=0):
                senior_ran(name, tree, junior.CLAUDE_SONNET, 0, code=code)

            def passing(gh, commands=None, **options):
                return passed(Commands() if commands is None else commands, gh, **options)

            @contextlib.contextmanager
            def lanes(per_owner=3, seniors=True, claude_seniors=None, **options):
                with scratch(**options):
                    set_policy(per_owner=per_owner, claude_seniors=claude_seniors)
                    if seniors:
                        senior_ran()
                    yield

            def sonnet_starts_in(result):
                return [call for call in result.commands.calls
                        if call[2] == 'start' and junior.CLAUDE_SONNET in call]

            def sonnet_parts(result):
                return [part for part in result.parts
                        if part.startswith(('sonnet', 'github-', 'ask'))]

            def sonnet_brief(number=3):
                return os.path.join(folder(module), 'pass-briefs',
                                    f'sonnet--nifeos--r--{number}.md')

            def sonnet_argv(worktree=tree, number=3):
                return [sys.executable, script, 'start', worktree, sonnet_brief(number),
                        '--agent', 'senior-engineer', '--parent', 'none', '--model',
                        junior.CLAUDE_SONNET, '--detach', '--pull-request', f'nifeos/r#{number}']

            def entries():
                return memory().get('sonnets', {})

            with lanes():
                gh = Board(lane(comments=[strangers_line, sent_back, stop_comment]))
                r = passing(gh)
                want = ('The event is STOP sonnet-fallback on nifeos/r#3: its plan was sent back '
                        'twice, and you take the lane over.\n'
                        'Plan send-back 1: https://github.com/nifeos/r/pull/3#c5\n'
                        'Plan send-back 2: https://github.com/nifeos/r/pull/3#c6\n'
                        '\n' + may_arm + '\n')
                expect('sonnet first STOP',
                       (r.commands.calls, contents(sonnet_brief()), mode(sonnet_brief()),
                        entries(), r.parts[-3:], memory()['starts'], gh.edits),
                       ([sonnet_argv()], want, 0o600,
                        {sonnet_key: {'event': 'stop 2026-12-01T10:00:00Z', 'since': stamp(now),
                                      'at': stamp(now)}},
                        [f'sonnet {seat_session} {sonnet_pr}',
                         'standing 1 (0 tasks, oldest nifeos/r#3 120m)',
                         'idle-skipped 1 (none-due)'],
                        [stamp(now)], []))
                with running('s', agent='senior-engineer', pull_request=sonnet_pr,
                             model=junior.CLAUDE_SONNET, started=stamp(now)):
                    got = [len(sonnet_starts_in(passing(gh, at=later(minutes))))
                           for minutes in (1, 61, 600)]
                expect('sonnet again while its senior runs', got, [0, 0, 0])

            with lanes():
                gh = Board(lane())
                passing(gh)
                r = passing(gh, at=later(59))
                expect('sonnet again in the next pass',
                       (len(sonnet_starts_in(r)), sonnet_parts(r)),
                       (0, [f'sonnet-rests 1 ({sonnet_pr})']))
                expect('sonnet again after the rest',
                       len(sonnet_starts_in(passing(gh, at=later(61)))), 1)

            got, want = [], []
            for kind in ('plan-review', 'final-review'):
                for edited in (None, '2026-12-01T11:30:00Z'):
                    with lanes():
                        wait = said(f'WAITING {kind} x', 10, 30, number=2)
                        gh = Board(lane(comments=[stop_comment, wait], reviews=[reviewed()],
                                        edited=edited))
                        r = passing(gh)
                        got.append((len(sonnet_starts_in(r)), contents(sonnet_brief()),
                                    entries().get(sonnet_key, {}).get('event')))
                    url = 'https://github.com/nifeos/r/pull/3#r9'
                    want.append((1, f'{kind} {url} {sonnet_pr}\n\n{may_arm}\n', f'{kind} {url}'))
            expect('sonnet answered review', got, want)

            with lanes():
                wait = said('WAITING plan-review x', 10, 30)
                r = passing(Board(lane(comments=[stop_comment, wait],
                                       reviews=[reviewed(author=stranger)])))
                expect('sonnet untrusted review does not answer',
                       (sonnet_starts_in(r), entries()), ([], {}))

            def junior_ended(owner_is_junior=False, minutes=30, worktree=tree, **fields):
                """A STOP, a hand-off and the end of its junior: `(gh, state)`."""
                state = ended('e', minutes=minutes, worktree=worktree, **fields)
                line = said(f"WAITING junior-start {state['session']} on {sonnet_pr}", 10, 30)
                gh = Board(lane(comments=[stop_comment, line],
                                owner=state['owner'] if owner_is_junior else 'none'))
                return gh, state

            with lanes():
                gh, state = junior_ended()
                r = passing(gh, returning())
                expect('sonnet junior end',
                       (sonnet_starts_in(r), contents(sonnet_brief()),
                        entries().get(sonnet_key, {}).get('event')),
                       ([sonnet_argv()], junior.return_brief(state, 'def') + '\n' + may_arm + '\n',
                        f"junior {sid('e')} {state['ended']}"))

            with lanes():
                gh, state = junior_ended(owner_is_junior=True)
                r = passing(gh, returning())
                expect('sonnet release',
                       (sonnet_starts_in(r), gh.body().split('\r\n')[0], sonnet_parts(r),
                        entries(), recorded('e')),
                       ([], lane_line('none', now_minutes), [f'sonnet-released {sonnet_pr}'], {},
                        ('done', 0)))
                r = passing(gh, returning(), at=later(1))
                expect('sonnet release then start', sonnet_starts_in(r), [sonnet_argv()])

            got = []
            for killed in (False, True):
                with lanes():
                    if killed:
                        # a killed launcher leaves `running` in the state file of an older run
                        senior_ran('q', minutes=300, status='running', ended=None, exit=None)
                    gh, state = junior_ended(owner_is_junior=True, exit=junior.NO_EVENT,
                                             started=ago(minutes=45),
                                             no_event=[ago(minutes=90), ago(minutes=30)])
                    for minutes in (0, 1):
                        r = passing(gh, returning(), at=later(minutes))
                        got.append((sonnet_starts_in(r), gh.edits, sonnet_parts(r)))
            held_part = [f'sonnet-held 1 ({sonnet_pr} no event twice)']
            expect('sonnet no event twice', got, [([], [], held_part)] * 4)

            got = []
            for case in ('taken', 'running', 'unmarked'):
                with lanes():
                    gh, state = junior_ended(owner_is_junior=True,
                                             minutes=5 if case == 'unmarked' else 30)
                    if case == 'taken':
                        os.makedirs(folder(module), exist_ok=True)
                        with open(os.path.join(folder(module), 'pass.json'), 'w',
                                  encoding='utf-8') as f:
                            json.dump({'hand_offs': {}, 'starts': [], 'returns': {
                                sid('e'): record(state, 'done', taken=ago(minutes=4))}}, f)
                    busy = (held(junior.session_path(sid('e'), '.lock')) if case == 'running'
                            else contextlib.nullcontext())
                    with busy:
                        r = passing(gh, returning())
                    got.append((sonnet_starts_in(r), gh.edits, entries()))
            expect('sonnet not releasable', got, [([], [], {})] * 3)

            with lanes():
                gh, state = junior_ended(owner_is_junior=True)
                os.makedirs(folder(module), exist_ok=True)
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    json.dump({'hand_offs': {}, 'starts': [], 'returns': {
                        sid('e'): record(state, 'done', taken=ago(minutes=20))}}, f)
                r = passing(gh, returning())
                expect('sonnet release after an untaken take',
                       (sonnet_starts_in(r), gh.body().split('\r\n')[0], sonnet_parts(r)),
                       ([], lane_line('none', now_minutes), [f'sonnet-released {sonnet_pr}']))

            with lanes():
                state = ended('e', worktree=tree)
                line = said(f'WAITING junior-start {state["session"]} on {sonnet_pr}', 10, 30)

                class ManyFiles(Board):
                    'A board whose proof read shows more files than it holds.'

                    def sonnet_read(self, args):
                        answer = super().sonnet_read(args)
                        if answer is None or 'query=' + proof_query not in args:
                            return answer
                        found = json.loads(answer)
                        found['data']['repository']['pullRequest']['files']['totalCount'] = 101
                        return json.dumps(found)

                gh = ManyFiles(lane(comments=[stop_comment, line], owner=state['owner']))
                r = passing(gh, returning())
                refusal = 'it has more files than one read shows'
                expect('sonnet release refused by the proof',
                       (gh.edits, sonnet_starts_in(r), sonnet_parts(r)),
                       ([], [], [f'sonnet-held 1 ({sonnet_pr} {refusal})',
                                 f'asked 1 ({sonnet_pr} list)']))
                r = passing(gh, returning(), at=later(30))
                expect('sonnet release refused rests', sonnet_parts(r), [])

            got = {}
            unknown = said(f'WAITING junior {sid("f")} on {sonnet_pr}', 10, 30)
            for case, one in (
                    ('fork', lane(fork=True)), ('ready', lane(draft=False)),
                    ('stranger', lane(comments=[said(stopped_line, author=stranger)])),
                    ('fence', lane(comments=[said(f'```\n{stopped_line}\n```')])),
                    ('held', lane(labels=['needs-architect'])),
                    ('bench', lane(labels=['needs-bench'])),
                    ('ask', lane(comments=[stop_comment, said('Ask: which?', 10, 30)])),
                    ('unanswered', lane(comments=[stop_comment,
                                                  said('WAITING plan-review x', 10, 30)])),
                    ('unknown junior', lane(comments=[stop_comment, unknown])),
                    ('another owner', lane(owner='claude-code@h/y')),
                    ('untrusted author', lane(author=stranger))):
                with lanes():
                    gh = Board(one)
                    r = passing(gh)
                    got[case] = (len(sonnet_starts_in(r)), len(gh.edits), r.code)
            expect('sonnet not due', got, dict.fromkeys(got, (0, 0, 0)))

            with lanes():
                gh = Board(lane())
                refused = Commands({('start', tree): refuse('nope')})
                r = passing(gh, refused)
                expect('sonnet refused start',
                       (sonnet_parts(r), memory()['starts'], gh.edits),
                       ([f'sonnet-failed 1 ({sonnet_pr} nope)'], [], []))
                got = [len(sonnet_starts_in(passing(gh, at=later(minutes))))
                       for minutes in (59, 61)]
                expect('sonnet refused start rests', got, [0, 1])

            with lanes():
                gh = Board(lane())
                passing(gh)
                kept = entries()
                gh.put(lane(labels=['needs-bench']))
                r = passing(gh, at=later(61))
                expect('sonnet held label keeps the entry',
                       (sonnet_starts_in(r), entries() == kept, list(kept)),
                       ([], True, [sonnet_key]))
                gh.world.lanes = []
                passing(gh, at=later(62))
                expect('sonnet entry is dropped with its lane', entries(), {})

            with lanes(seniors=False):
                senior_ran(worktree=other, pull_request=None, repository='nifeos/r', minutes=10)
                senior_ran('q', pull_request=None, issue='nifeos/r#1')
                r = passing(Board(lane()))
                expect('sonnet senior started with an issue', sonnet_starts_in(r),
                       [sonnet_argv()])

            got = []
            for url in ('ssh://git@github.com/nifeos/r', 'ssh://git@github.com/nifeos/r.git',
                        'ssh://git@github.com.example/nifeos/r.git'):
                with lanes(seniors=False):
                    senior_ran(pull_request=None, issue='nifeos/r#1')
                    git('-C', clone, 'remote', 'set-url', 'origin', url)
                    try:
                        got.append(len(sonnet_starts_in(passing(Board(lane())))))
                    finally:
                        git('-C', clone, 'remote', 'set-url', 'origin',
                            'https://github.com/nifeos/r.git')
            expect('sonnet ssh origin', got, [1, 1, 0])

            with lanes():
                for index, directory in enumerate(newer):
                    senior_ran(str(index), directory, pull_request=None, repository='nifeos/r',
                               minutes=10)
                r = passing(Board(lane()))
                expect('sonnet newer directories of another repository', sonnet_starts_in(r),
                       [sonnet_argv()])

            with lanes():
                gh, state = junior_ended()
                commands = returning(wait=lambda argv: (1, '', '', False))
                r = passing(gh, commands)
                expect('sonnet no waiter output', (sonnet_starts_in(r), sonnet_parts(r)),
                       ([], [f'sonnet-failed 1 ({sonnet_pr} no waiter output)']))
                expect('sonnet no waiter output rests',
                       sonnet_parts(passing(gh, at=later(1))), [f'sonnet-rests 1 ({sonnet_pr})'])

            with lanes(seniors=False):
                senior_ran(worktree=os.path.join(checkouts_real, 'gone'))
                gh = Board(lane())
                r = passing(gh)
                expect('sonnet no worktree',
                       (sonnet_starts_in(r), sonnet_parts(r),
                        sonnet_parts(passing(gh, at=later(1)))),
                       ([], [f'sonnet-held 1 ({sonnet_pr} no worktree)',
                             f'asked 1 ({sonnet_pr} worktree)'], []))

            with lanes():
                gh = Board(lane())
                passing(gh)
                sonnet_ran('s', 'launcher error')
                sonnet_ran('t', 'launcher error')
                got = [len(sonnet_starts_in(passing(gh, at=later(minutes))))
                       for minutes in (59, 61)]
                expect('sonnet usage limit does not count', got, [0, 1])

            with lanes():
                gh = Board(lane())
                passing(gh)
                sonnet_ran('s')
                sonnet_ran('t')
                r = passing(gh, at=later(61))
                expect('sonnet two runs', (sonnet_starts_in(r), sonnet_parts(r)),
                       ([], [f'sonnet-held 1 ({sonnet_pr} 2 runs did not move it)',
                             f'asked 1 ({sonnet_pr} runs)']))
                gh.put(lane(comments=[stop_comment, said('WAITING plan-review x', 10, 30)],
                            reviews=[reviewed()]))
                r = passing(gh, at=later(62))
                expect('sonnet two runs, a new event', len(sonnet_starts_in(r)), 1)

            got = []
            for author in (member, stranger):
                with lanes():
                    comments = [stop_comment]
                    gh = Board(lane(comments=comments))
                    starts = [len(sonnet_starts_in(passing(gh)))]
                    for round_, name in enumerate(('s', 't'), 1):
                        sonnet_ran(name)
                        ruler = member if round_ == 1 else author
                        comments = [*comments, said('Ask: which?', 10, 20 * round_),
                                    said('Ruling: this one.', 10, 20 * round_ + 10,
                                         author=ruler)]
                        gh.put(lane(comments=comments))
                        starts.append(len(sonnet_starts_in(passing(gh, at=later(round_)))))
                    got.append(starts)
            expect('sonnet two asks, each ruled', got, [[1, 1, 1], [1, 1, 0]])

            got = []
            for author in (member, stranger):
                with lanes():
                    gh = Board(lane())
                    starts = [len(sonnet_starts_in(passing(gh)))]
                    sonnet_ran('s')
                    gh.put(lane(comments=[stop_comment,
                                          said('Ruling: go on.', 10, 20, author=author)]))
                    starts.append(len(sonnet_starts_in(passing(gh, at=later(1)))))
                    got.append(starts)
            expect('sonnet a ruling with no ask', got, [[1, 1], [1, 0]])

            def limit(rows=0, arrange=lambda: None, per_owner=3, **options):
                """`(Sonnet starts, reads for it)` of a pass under a limit."""
                with lanes(per_owner, **options):
                    if rows:
                        state_with(rows=rows)
                    arrange()
                    gh = Board(lane())
                    r = passing(gh)
                    return len(sonnet_starts_in(r)), bool(gh.reads), sonnet_parts(r)

            def day_used():
                set_policy(limit=1, per_owner=3)
                os.makedirs(folder(module), exist_ok=True)
                with open(os.path.join(folder(module), 'pass.json'), 'w', encoding='utf-8') as f:
                    json.dump({'hand_offs': {}, 'starts': [ago(hours=1)]}, f)

            expect('sonnet limits', [
                limit(rows=4), limit(rows=3, arrange=lambda: hand_off(a)),
                limit(arrange=day_used),
                limit(answered=False, arrange=lambda: hand_off(a)),
                limit(per_owner=1), limit(rows=3),
            ], [(0, False, []), (0, False, []), (0, False, []), (0, False, []),
                (0, True, [f'sonnet-owner-cap 1']), (1, True, [f'sonnet {seat_session} '
                                                                f'{sonnet_pr}'])])

            with lanes(answered=False, swept=None):
                r = passing(Board(lane()))
                expect('sonnet unproven leaves the allowance',
                       (len(sonnet_starts_in(r)), len(starts_of(r))), (1, 2))

            with scratch():
                set_policy(per_owner=4)
                senior_ran()
                senior_ran('q', pull_request='nifeos/r#4')

                def refuse_the_first(argv):
                    if argv[-1] == sonnet_pr:
                        return refuse('nope')(argv)
                    return seat_started(argv)

                r = passing(Board(lane(3), lane(4)), Commands({('start', tree): refuse_the_first}))
                expect('sonnet a refused lane does not hold the next',
                       [call[-1] for call in sonnet_starts_in(r)],
                       [sonnet_pr, 'nifeos/r#4'])
            with scratch():
                set_policy(per_owner=4)
                senior_ran()
                senior_ran('q', pull_request='nifeos/r#4')
                queued = Commands({('start', tree): lambda argv: (
                    0, 'orchestrator: queued 1 (slots)\n', '', False)})
                r = passing(Board(lane(3), lane(4)), queued)
                expect('sonnet a queued start ends the pass',
                       len(sonnet_starts_in(r)), 1)

            def answered_board(answer):
                class Odd(Board):
                    def sonnet_read(self, args):
                        if 'query=' + stale_query in args:
                            return answer()
                        return super().sonnet_read(args)
                return Odd

            def failing():
                raise junior.Failure('gh: no page')

            got, want = [], []
            for answer, note in (
                    (failing, 'gh: no page'), (lambda: '{"data": {}}', "'search'"),
                    (lambda: '{"errors": [1]}', 'the search answered with errors'),
                    (None, 'the trusted reviewers could not be read: gh: no members')):
                with lanes(swept=10):
                    kept = {sonnet_key: {'event': 'e', 'since': ago(hours=1), 'at': ago(hours=1)}}
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), 'pass.json'), 'w',
                              encoding='utf-8') as f:
                        json.dump({'hand_offs': {}, 'starts': [], 'sonnets': kept}, f)
                    kind = Board if answer is None else answered_board(answer)
                    gh = kind(lane(), world=World('o/r'))
                    gh.world.members_fail = answer is None
                    r = passing(gh)
                    got.append((sonnet_starts_in(r), sonnet_parts(r), entries() == kept,
                                len(starts_of(r))))
                want.append(([], [f'github-failed {note}'], True, 1))
            expect('sonnet GitHub fails', got, want)

            with lanes(seniors=False):
                r = passing(Board(lane(branch='lane/none')))
                expect('sonnet elsewhere', (sonnet_starts_in(r), sonnet_parts(r)),
                       ([], [f'sonnet-elsewhere 1 ({sonnet_pr})']))

            def dry(gh, commands):
                """The lines on Sonnet seniors of a dry run, its calls of the launcher, the git
                words and the writes."""
                before = read('pass.json')
                r = passing(gh, commands, dry=True)
                return ([line for line in r.lines if line.startswith(('would', 'skip sonnet'))],
                        r.commands.calls, {tuple(call[3:]) for call in r.commands.gits},
                        gh.edits, read('pass.json') == before,
                        os.path.exists(os.path.join(folder(module), 'pass-briefs')))

            git_reads = {('remote', 'get-url', 'origin'), ('worktree', 'list', '--porcelain')}
            with lanes(seniors=False):
                senior_ran(pull_request=None, issue='nifeos/r#1')
                got = dry(Board(lane()), Commands())
                expect('sonnet dry run', got,
                       ([f'would start sonnet {sonnet_pr}'], [], git_reads, [], True, False))
                got = dry(Board(lane(owner='claude-code@h/y')), Commands())
                expect('sonnet dry run: no state of the lane', got[0],
                       [f'skip sonnet {sonnet_pr} its owner line names claude-code@h/y'])

            with lanes():
                gh, state = junior_ended(owner_is_junior=True)
                got = dry(gh, returning())
                expect('sonnet dry run of a release',
                       ([line for line in got[0] if 'return' not in line], got[3]),
                       ([f'would release {sonnet_pr}'], []))

            for case in ('per_owner', 'run_root'):
                with lanes():
                    gh = Board(lane())
                    passing(gh)
                    blocked_commands = Commands()
                    if case == 'per_owner':
                        state_with(rows=2)
                        state = module.snapshot()
                        for row in state['rows']:
                            row['owner'] = 'none'
                        module.save_state(module.default_state_path(), state)
                    else:
                        blocked_commands = Commands({('make',): lambda argv: (1, '', 'x', False)})
                    r = passing(gh, blocked_commands, at=later(61))
                    state_with()
                    expect(f'sonnet {case} met, then free',
                           (len(sonnet_starts_in(r)),
                            len(sonnet_starts_in(passing(gh, at=later(62))))), (0, 1))

            with lanes():
                os.makedirs(folder(module), exist_ok=True)
                path = os.path.join(folder(module), 'pass.json')
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump({'hand_offs': {}, 'starts': []}, f)
                r = passing(Board(lane()))
                expect('sonnet pass.json with no key', len(sonnet_starts_in(r)), 1)
                got = []
                for bad in ([], {'x': 1}, {'x': {'event': 1, 'since': stamp(now),
                                                 'at': stamp(now)}},
                            {'x': {'event': 'e', 'since': 'x', 'at': stamp(now)}}):
                    with open(path, 'w', encoding='utf-8') as f:
                        json.dump({'hand_offs': {}, 'starts': [], 'sonnets': bad}, f)
                    r = passing(Board(lane()))
                    got.append((r.code, sonnet_starts_in(r)))
                expect('sonnet pass.json malformed', got, [(1, [])] * 4)

            # -- the idle lanes --

            aw_tree = repository_at('aw-clone', 'https://github.com/nifeos/agent_workflow.git',
                                    'lane/x')[1]
            blocked_clone, blocked_tree = repository_at(
                'blocked-clone', 'https://github.com/nifeos/nifefs.git', 'lane/x')

            def idle_senior(name='p', minutes=30, began=180, **fields):
                """An ended senior and its ledger row: `(agent ID, owner)`."""
                agent = ids.uuid7()
                agent_row(agent, None, sid(name), 'senior-engineer')
                fields.setdefault('owner', f'opencode@h/{agent}')
                senior_ran(name, minutes=minutes, started=ago(minutes=began), **fields)
                return agent, fields['owner']

            def idle_brief(number=3, repository='r'):
                return os.path.join(folder(module), 'pass-briefs',
                                    f'idle--nifeos--{repository}--{number}.md')

            def idle_argv(parent, number=3, worktree=tree, repository='nifeos/r'):
                return [sys.executable, script, 'start', worktree,
                        idle_brief(number, repository.partition('/')[2] or repository),
                        '--agent', 'senior-engineer', '--parent', parent, '--detach',
                        '--pull-request', f'{repository}#{number}']

            def idle_starts_in(result):
                return [call for call in result.commands.calls if call[2] == 'start'
                        and os.path.basename(call[4] or '').startswith('idle--')]

            def idle_parts(result):
                return [part for part in result.parts
                        if part.startswith(('idle', 'github-'))]

            def idle_lane_of(body='', **fields):
                """A lane with no comment; `body` is added to its body."""
                fields.setdefault('comments', [])
                node = lane(**fields)
                node['body'] += body
                return node

            def idle_text(ended, owner=None, name='p', items=None, pull_request=sonnet_pr):
                left = (' and left no WAITING line, no STOP line and no open Ask:.'
                        if items is None else
                        f'. It waited for {items}, and each has merged or closed.')
                taken = '' if items is None else (
                    'Take each `Blocked on:` or `Blocked-by:` line that names only these out of '
                    'the body.\n\n')
                said_owner = '' if owner is None else (
                    f'The owner line still names `{owner}`, whose session has ended. Take the line '
                    f'from it (`script/pull_request_body owner {pull_request} --from '
                    f'{owner} --to <your owner>`).\n\n')
                return (f'The event is idle-lane on {pull_request}: its last senior, '
                        f'{sid(name)}, ended at {ended}{left} No other session works on it on this '
                        'host.\n\n'
                        + taken + said_owner +
                        'Take the lane as `skills/queue/senior.md` says, read the specification, '
                        'the comments and the branch, and go on from where it stands. End with the '
                        'lane finished, handed off, or on a `WAITING` or `Ask:` line that names '
                        'what it waits on. A lane that ends with none of these is returned at most '
                        'twice in 24 hours.\n\n' + may_arm + '\n')

            with lanes(seniors=False):
                agent, _owner = idle_senior()
                gh = Board(idle_lane_of())
                r = passing(gh)
                expect('idle ended senior',
                       (idle_starts_in(r), contents(idle_brief()), mode(idle_brief()),
                        memory().get('idle'), memory()['starts'], idle_parts(r), gh.edits),
                       ([idle_argv(agent)], idle_text(ago(minutes=30)), 0o600,
                        {sonnet_pr: [stamp(now)]}, [stamp(now)],
                        [f'idle {seat_session} {sonnet_pr}'], []))

            with lanes(seniors=False):
                agent, owner = idle_senior()
                gh = Board(idle_lane_of(owner=owner))
                r = passing(gh)
                expect('idle interrupted senior',
                       (idle_starts_in(r), contents(idle_brief()), gh.edits),
                       ([idle_argv(agent)], idle_text(ago(minutes=30), owner), []))

            with lanes(seniors=False):
                agent, owner = idle_senior(pull_request=None, issue='nifeos/r#1')
                r = passing(Board(idle_lane_of(owner=owner)))
                expect('idle issue senior', idle_starts_in(r), [idle_argv(agent)])

            with lanes(seniors=False):
                idle_senior()
                gh = Board(idle_lane_of())
                got = [len(idle_starts_in(passing(gh)))]
                with running('u', agent='senior-engineer', pull_request=sonnet_pr,
                             started=stamp(now), worktree=clone):
                    got.append(len(idle_starts_in(passing(gh, at=later(11)))))
                idle_senior('u', minutes=-20, began=0)
                got.append(len(idle_starts_in(passing(gh, at=later(31)))))
                idle_senior('v', minutes=-90, began=-31)
                r = passing(gh, at=later(101))
                got.append((len(idle_starts_in(r)), idle_parts(r)))
                got.append(len(idle_starts_in(passing(gh, at=later(24 * 60 + 80)))))
                expect('idle senior again', got,
                       [1, 0, 1, (0, [f'idle-held {sonnet_pr} (over the limit)']), 1])

            got = []
            for times in ((30,), (90, 30)):
                with lanes(seniors=False):
                    idle_senior(exit=junior.NO_EVENT, no_event=[ago(minutes=n) for n in times])
                    r = passing(Board(idle_lane_of()))
                    got.append((len(idle_starts_in(r)), idle_parts(r)))
                    if len(times) > 1:
                        r = passing(Board(idle_lane_of()), at=later(22 * 60 + 45))
                        got.append((len(idle_starts_in(r)), idle_parts(r)))
            expect('idle no event twice', got,
                   [(1, [f'idle {seat_session} {sonnet_pr}']),
                    (0, [f'idle-held {sonnet_pr} (no event twice)']),
                    (0, [f'idle-held {sonnet_pr} (no event twice)'])])

            def merged(minutes=60):
                return {'state': 'closed', 'closed_at': ago(minutes=minutes),
                        'pull_request': {'merged_at': ago(minutes=minutes)}}

            def closed(reason='completed', minutes=60, closer=member):
                return {'state': 'closed', 'closed_at': ago(minutes=minutes),
                        'state_reason': reason, 'closed_by': closer}

            open_item = {'state': 'open', 'closed_at': None, 'state_reason': None}

            def idle_not_due(senior=None, arrange=lambda: None, claude_seniors=None,
                             number_of=3, items=(), **fields):
                """`(idle starts, exit code)` of a pass over one lane and its senior."""
                with lanes(seniors=False, claude_seniors=claude_seniors):
                    senior = dict(senior or {})
                    idle_senior(**senior)
                    arrange()
                    body = fields.pop('body', '')
                    node = idle_lane_of(body, **fields)
                    gh = Board(node)
                    gh.items.update(items)
                    r = passing(gh)
                    return len(idle_starts_in(r)), r.code

            def blocked_lane(repository, worktree):
                """A pass over one lane of `repository`, whose worktree is `worktree`:
                `(starts, exit code)`."""
                def run(labels):
                    with lanes(seniors=False):
                        idle_senior(pull_request=f'{repository}#3', worktree=worktree)
                        node = idle_lane_of(labels=labels)
                        node['repository'] = {'nameWithOwner': repository}
                        r = passing(Board(node))
                        return len(idle_starts_in(r)), r.code
                return run

            def no_owner_line():
                with lanes(seniors=False):
                    idle_senior()
                    node = idle_lane_of()
                    node['body'] = '**Lane:** `lane/x`\n\nSecurity: no\n'
                    r = passing(Board(node))
                    return len(idle_starts_in(r)), r.code

            def stop_mark():
                junior.write_state(junior.session_path(sid('p'), junior.STOP_MARK),
                                   {'pid': 77, 'by': 'x'})

            def newer_junior():
                ran('j', minutes=50, agent='junior-engineer', pull_request=sonnet_pr,
                    started=ago(minutes=100), worktree=clone)

            def live_shepherd():
                return running('q', agent='shepherd', pull_request=sonnet_pr)

            def old_end():
                # another lane's senior, so that the step has a candidate and reads the board
                idle_senior('o', pull_request='nifeos/r#9')

            def waiting(line):
                return [said(line, 10, 30)]

            def edited_last(one, editor):
                return [dict(one, lastEditedAt='2026-12-01T09:00:00Z', editor=editor)]

            an_app = {'__typename': 'Bot', 'login': 'an-app'}
            recently = {'body': 'here', 'createdAt': ago(minutes=5), 'author': member,
                        'url': 'https://github.com/nifeos/r/pull/3#c2'}
            got = {
                'plan-review': idle_not_due(comments=waiting('WAITING plan-review x')),
                'junior-start': idle_not_due(
                    comments=waiting(f'WAITING junior-start {sid("f")} on {sonnet_pr}')),
                'watch': idle_not_due(comments=waiting(f'WAITING watch {sonnet_pr}')),
                'to merge': idle_not_due(comments=waiting('WAITING nifeos/r#2 to merge'),
                                         items={'nifeos/r#2': open_item}),
                'words': idle_not_due(comments=waiting('WAITING the next part')),
                'ask': idle_not_due(comments=[said('Ask: which?', 8, 10)]),
                'stop': idle_not_due(comments=[said(stopped_line, 8)]),
                'edited comment': idle_not_due(comments=edited_last(said('Pushed.', 8), an_app)),
                'edited review': idle_not_due(reviews=edited_last(reviewed(hour=8), an_app)),
                **{label: idle_not_due(labels=[label]) for label in (
                    'needs-architect', 'needs-bench', 'parked', 'held-by-lane',
                    'held-for-red-trunk')},
                'blocked': blocked_lane('nifeos/agent_workflow', aw_tree)(['blocked']),
                'blocked nifeos/nife': blocked_lane('nifeos/nife', tree)(['blocked']),
                'blocked nifeos/r': blocked_lane('nifeos/r', tree)(['blocked']),
                'claude senior': idle_not_due({'model': junior.CLAUDE_SONNET}),
                'stop mark': idle_not_due({'code': 130, 'launcher_pid': 77}, stop_mark),
                'newer junior': idle_not_due(arrange=newer_junior),
                'unknown owner': idle_not_due(owner='claude-code@h/y'),
                'no owner line': no_owner_line(),
                'body edited': idle_not_due(edited=ago(minutes=5)),
                'comment': idle_not_due(comments=[recently]),
                'ended 9 minutes ago': idle_not_due({'minutes': 9}),
                'no worktree': idle_not_due({'worktree': os.path.join(checkouts_real, 'gone')}),
                'blocked-by': idle_not_due(body='\nBlocked-by: nifeos/r#2\n',
                                           items={'nifeos/r#2': open_item}),
                'blocked on': idle_not_due(body='\nBlocked on: the final review\n'),
                'held on': idle_not_due(body='\nHeld on a ruling.\n'),
                'ready': idle_not_due(draft=False),
                'fork': idle_not_due(fork=True),
                'untrusted author': idle_not_due(author=stranger),
            }
            with lanes(seniors=False):
                idle_senior()
                with live_shepherd():
                    r = passing(Board(idle_lane_of()))
                got['live launcher'] = len(idle_starts_in(r)), r.code
            expect('idle not due', {row: found for row, found in got.items() if found != (0, 0)},
                   {})
            expect('idle not due: the control lanes start',
                   [blocked_lane('nifeos/agent_workflow', aw_tree)([]), idle_not_due()],
                   [(1, 0), (1, 0)])

            def idle_count(labels=(), comments=(), body='', repository='nifeos/r', worktree=tree):
                with lanes(seniors=False):
                    idle_senior(pull_request=f'{repository}#3', worktree=worktree)
                    node = idle_lane_of(body, labels=labels, comments=list(comments))
                    node['repository'] = {'nameWithOwner': repository}
                    r = passing(Board(node))
                    return len(idle_starts_in(r))

            got = {
                'old wait': idle_count(comments=[said('WAITING plan-review x', 8, 30)]),
                'untrusted wait': idle_count(
                    comments=[said('WAITING plan-review x', 10, 30, author=stranger)]),
                'ruled ask': idle_count(comments=[said('Ask: which?', 8, 10),
                                                  said('Ruling: this one.', 8, 20)]),
                "a member's edit": idle_count(comments=edited_last(said('Pushed.', 8), member)),
                "a stranger's edited comment": idle_count(
                    comments=edited_last(said('Pushed.', 8, author=stranger), an_app)),
                'blocked-by none': idle_count(body='\nBlocked-by: none\n'),
                'blocked on nothing': idle_count(body='\n**Blocked on:** nothing.\n'),
                'blocked elsewhere': idle_count(labels=['blocked'], repository='nifeos/nifefs',
                                                worktree=blocked_tree),
            }
            expect('idle old wait', got, dict.fromkeys(got, 1))

            def idle_wait(items, line=None, body='', senior=None, arrange=lambda: None):
                """`(idle starts, reads of items)` of a pass over one lane that waits."""
                with lanes(seniors=False):
                    idle_senior(**(senior or {}))
                    arrange()
                    comments = [] if line is None else waiting(f'WAITING {line}')
                    gh = Board(idle_lane_of(body, comments=comments))
                    gh.items.update(items)
                    r = passing(gh)
                    return len(idle_starts_in(r)), len(gh.item_reads)

            one = {'nifeos/r#2': merged()}
            two = {**one, 'nifeos/s#4': closed()}
            aged = {'minutes': 25 * 60, 'began': 27 * 60}
            link = 'https://github.com/nifeos/r/pull/2'
            got = {
                'on merging': idle_wait(one, 'nifeos/r#2 on merging into main'),
                'run id': idle_wait(one, 'nifeos/r:51882739607 on the merge of nifeos/r#2'),
                'blocked-by': idle_wait(one, body='\nBlocked-by: nifeos/r#2\n'),
                'bare number': idle_wait(one, body='\nBlocked-by: #2\n'),
                'link': idle_wait(one, body=f'\n**Blocked on:** {link}\n'),
                'two lines': idle_wait(two, 'nifeos/r#2 to merge',
                                       body='\nBlocked-by: nifeos/s#4\n'),
                'completed': idle_wait({'nifeos/r#2': closed()}, 'nifeos/r#2 to close'),
                'old senior': idle_wait(one, 'nifeos/r#2', senior=aged, arrange=old_end),
                'both old': idle_wait({'nifeos/r#2': merged(25 * 60)}, 'nifeos/r#2',
                                      senior=aged, arrange=old_end),
            }
            expect('idle wait is over', {row: found[0] for row, found in got.items()},
                   dict.fromkeys(got, 1))

            eleven = [f'nifeos/r#{number}' for number in range(11, 22)]
            unread = {
                'itself': idle_wait({}, sonnet_pr),
                'another organization': idle_wait({'o/r#2': merged()}, 'o/r#2 to merge'),
                'bumps': idle_wait(one, 'nifeos/r#2 on the bumps'),
                'ruling': idle_wait(one, 'ruling on nifeos/r#2'),
                'plan-review': idle_wait(one, 'plan-review on nifeos/r#2'),
                'soak': idle_wait(one, body='\nBlocked-by: nifeos/r#2 and a week of soak\n'),
                'held on': idle_wait(one, body='\nHeld on nifeos/r#2\n'),
                'next step': idle_wait(one, 'nifeos/r#2 on its merge to main, then the junior '
                                            'hand-off of nifeos/r#3'),
                '11 items': idle_wait({name: merged() for name in eleven}, ' and '.join(eleven)),
            }
            read_one = {
                'open': idle_wait({'nifeos/r#2': open_item}, 'nifeos/r#2'),
                'not merged': idle_wait(
                    {'nifeos/r#2': {'state': 'closed', 'closed_at': ago(minutes=60),
                                    'pull_request': {'merged_at': None}}}, 'nifeos/r#2'),
                'not planned': idle_wait({'nifeos/r#2': closed('not_planned')}, 'nifeos/r#2'),
                'closed by a stranger': idle_wait({'nifeos/r#2': closed(closer=stranger)},
                                                  'nifeos/r#2'),
                'closed by nobody': idle_wait({'nifeos/r#2': closed(closer=None)}, 'nifeos/r#2'),
                'one of two': idle_wait({**one, 'nifeos/s#4': open_item},
                                        'nifeos/r#2 and nifeos/s#4'),
            }
            expect('idle wait still holds',
                   ({row: found for row, found in unread.items() if found != (0, 0)},
                    {row: found[0] for row, found in read_one.items() if found[0] != 0}),
                   ({}, {}))

            def stands(**fields):
                with lanes(seniors=False):
                    old_end()
                    agent, _owner = idle_senior('p', minutes=25 * 60, began=27 * 60)
                    r = passing(Board(idle_lane_of(**fields)))
                    return idle_starts_in(r), contents(idle_brief()), idle_argv(agent)

            got = {
                'edit 59': stands(edited=ago(minutes=59)),
                'edit 60': stands(edited=ago(minutes=60)),
                'commit 59': stands(edited='2026-12-01T08:00:00Z',
                                    commits=commit_at(ago(minutes=59))),
                'commit 60': stands(edited='2026-12-01T08:00:00Z',
                                    commits=commit_at(ago(minutes=60))),
                'commit ahead': stands(edited='2026-12-01T08:00:00Z',
                                       commits=commit_at('2026-12-01T13:00:00Z')),
            }
            expect('idle stands an hour',
                   {name: (starts, brief) for name, (starts, brief, _argv) in got.items()},
                   {
                       'edit 59': ([], None),
                       'edit 60': ([got['edit 60'][2]],
                                   idle_text(ago(minutes=25 * 60))),
                       'commit 59': ([], None),
                       'commit 60': ([got['commit 60'][2]],
                                     idle_text(ago(minutes=25 * 60))),
                       'commit ahead': ([got['commit ahead'][2]],
                                        idle_text(ago(minutes=25 * 60))),
                   })

            with lanes(seniors=False):
                idle_senior()
                gh = Board(lane(number=2, draft=False),
                           idle_lane_of('\nBlocked-by: nifeos/r#2\n'))
                gh.items['nifeos/r#2'] = open_item
                r = passing(gh)
                expect('idle open item', (idle_starts_in(r), gh.item_reads), ([], []))

            with lanes(seniors=False):
                agent, _owner = idle_senior(pull_request='nifeos/agent_workflow#3',
                                            worktree=aw_tree)
                node = idle_lane_of(labels=['blocked'], edited=two_hours)
                node['repository'] = {'nameWithOwner': 'nifeos/agent_workflow'}
                gh = Board(node)
                blocked = passing(gh)
                node['labels'] = {'nodes': []}
                gh.put(node)
                unblocked = passing(gh)
                expect('idle unblocked',
                       (len(idle_starts_in(blocked)), idle_starts_in(unblocked),
                        contents(idle_brief(3, 'agent_workflow'))),
                       (0,
                        [idle_argv(agent, worktree=aw_tree,
                                   repository='nifeos/agent_workflow')],
                        idle_text(ago(minutes=30),
                                  pull_request='nifeos/agent_workflow#3')))

            with lanes(seniors=False):
                agent, _owner = idle_senior()
                gh = Board(idle_lane_of(edited=two_hours))
                r = passing(gh)
                first_argv = idle_argv(agent)
                first = (rows_of(), idle_starts_in(r))
                with running('s', agent='senior-engineer', pull_request=sonnet_pr,
                             started=stamp(now), worktree=tree):
                    passing(gh, at=later(5))
                    second = (rows_of(), status_now(later(5)))
            with lanes(seniors=False):
                idle_senior()
                with running('s', agent='senior-engineer', pull_request=sonnet_pr,
                             started=stamp(now), worktree=tree):
                    gh = Board(idle_lane_of())
                    passing(gh)
                    third = rows_of()
                    gh.put(idle_lane_of(edited=stamp(later(6))))
                    passing(gh, at=later(10))
                    fourth = rows_of()
            expect('idle moved leaves the list',
                   (first, second, third, fourth),
                   (([row_of('it waits for a senior that a pass starts', at='10:00',
                             task=False)], [first_argv]),
                    ([], ['standing 0, read 2026-12-01T12:05:00Z']),
                    [row_of('a run on this host holds it', at='08:00')],
                    []))

            def two_waits(second, items, state=lambda: None):
                """A pass over two lanes that wait, the senior of `nifeos/r#3` the older one."""
                with lanes(seniors=False, swept=120):
                    idle_senior(minutes=40)
                    idle_senior('q', pull_request='nifeos/r#4')
                    state()
                    gh = Board(idle_lane_of('\nBlocked-by: nifeos/r#2\n'),
                               idle_lane_of(f'\nBlocked-by: {second}\n', number=4))
                    gh.items.update(items)
                    r = passing(gh)
                    return ([call[-1] for call in idle_starts_in(r)], gh.item_reads,
                            idle_parts(r), r.code)

            starts, reads, parts, code = two_waits('nifeos/r#5', {'nifeos/r#5': merged()})
            expect('idle wait unread',
                   (starts, reads, [part for part in parts if 'wait' in part], code),
                   (['nifeos/r#4'], ['nifeos/r#2', 'nifeos/r#5'],
                    ['idle-wait-unread 1 (nifeos/r#3)'], 0))

            def last_start():
                state_with(rows=2)
                hand_off(a)

            both = two_waits('nifeos/r#2', one)
            last = two_waits('nifeos/r#5', {**one, 'nifeos/r#5': merged()}, last_start)
            expect('idle wait read once',
                   (both[0], both[1], last[0], last[1]),
                   (['nifeos/r#3', 'nifeos/r#4'], ['nifeos/r#2'], ['nifeos/r#3'],
                    ['nifeos/r#2', 'nifeos/r#5']))

            def briefed(owned):
                with lanes(seniors=False):
                    _agent, owner = idle_senior()
                    gh = Board(idle_lane_of('\nBlocked-by: nifeos/s#4\n',
                                            comments=waiting('WAITING nifeos/r#2'),
                                            **({'owner': owner} if owned else {})))
                    gh.items.update(two)
                    passing(gh)
                    said_owner = owner if owned else None
                    return (contents(idle_brief()),
                            idle_text(ago(minutes=30), said_owner,
                                      items='nifeos/r#2, nifeos/s#4'))

            got = [briefed(False), briefed(True)]
            expect('idle wait brief', [text for text, _ in got], [text for _, text in got])

            with lanes(seniors=False):
                idle_senior()
                for name in '12345':
                    senior_ran(name, started=ago(hours=5), minutes=240)
                gh = Board(idle_lane_of('\nBlocked-by: nifeos/r#2\n'))
                gh.items['nifeos/r#2'] = open_item
                r = passing(gh)
                expect('idle wait over the limit',
                       (len(idle_starts_in(r)), idle_parts(r), gh.item_reads),
                       (0, ['idle-skipped 1 (none-due)'], ['nifeos/r#2']))

            with lanes(seniors=False, swept=120):
                idle_senior()
                gh = Board(idle_lane_of())
                got = []
                for minutes in (0, 1, 2):
                    r = passing(gh, Commands({('start', tree): refuse('nope')}),
                                at=later(minutes))
                    got.append((len(idle_starts_in(r)), len(starts_of(r)), idle_parts(r),
                                len(memory().get('idle', {}).get(sonnet_pr, []))))
                failed = [f'idle-failed 1 ({sonnet_pr} nope)']
                expect('idle failed start', got,
                       [(1, 1, failed, 1), (1, 1, failed, 2),
                        (0, 1, [f'idle-held {sonnet_pr} (over the limit)'], 2)])

            with lanes(seniors=False):
                idle_senior()
                for name in '12345':
                    senior_ran(name, started=ago(hours=5), minutes=240,
                               pull_request='Nifeos/R#3' if name == '1' else sonnet_pr)
                r = passing(Board(idle_lane_of()))
                expect('idle over all starts', (len(idle_starts_in(r)), idle_parts(r)),
                       (0, [f'idle-held {sonnet_pr} (over the limit)']))

            def board_reads(senior=None, rows=0, fails=False):
                """The reads of the board in one pass: one is that of the Claude seniors."""
                asked = []

                def failing_page():
                    asked.append(None)
                    raise junior.Failure('gh: no page')

                with lanes(seniors=False):
                    if senior is not None:
                        idle_senior(**senior)
                    if rows:
                        state_with(rows=rows)
                        hand_off(a)
                    gh = (answered_board(failing_page) if fails else Board)(idle_lane_of())
                    passing(gh)
                    return len(asked) if fails else sum(
                        1 for args in gh.reads if 'query=' + stale_query in args)

            expect('idle reads nothing',
                   [board_reads({}), board_reads(),
                    board_reads({'minutes': 25 * 60, 'began': 27 * 60}),
                    board_reads({}, rows=3), board_reads({}, fails=True)],
                   [2, 1, 1, 0, 1])

            with lanes(seniors=False, answered=False, swept=None):
                # an exit of 1 says nothing of the provider, so the credit word stays `unproven`
                idle_senior(code=1)
                agent, _owner = idle_senior('q', minutes=60, pull_request='nifeos/r#4', code=1)
                r = passing(Board(idle_lane_of(), idle_lane_of(number=4)))
                expect('idle unproven', starts_of(r), [idle_argv(agent, 4)])

            with lanes(seniors=False, swept=120):
                idle_senior()
                gh = Board(idle_lane_of(), world=World('o/r'))
                gh.world.members_fail = True
                r = passing(gh)
                expect('idle trust list fails',
                       (len(idle_starts_in(r)), idle_parts(r),
                        sum(1 for call in starts_of(r) if 'shepherd' in call)),
                       (0, ['github-failed the trusted reviewers could not be read: gh: no '
                            'members'], 1))

            with lanes(seniors=False):
                idle_senior()
                gh = Board(idle_lane_of())
                before = read('pass.json')
                r = passing(gh, dry=True)
                expect('idle dry run',
                       ([line for line in r.lines if line.startswith('would')],
                        len(starts_of(r)), r.commands.calls, gh.edits,
                        read('pass.json') == before,
                        os.path.exists(os.path.join(folder(module), 'pass-briefs'))),
                       ([f'would return idle {sonnet_pr}'], 0, [], [], True, False))

            def fresh_row(minutes=9, handle=None, agent_type='senior-engineer', parent=None,
                          **fields):
                """A ledger row that began `minutes` ago, as a `subagent` call writes it."""
                fields.setdefault('start', ago(minutes=minutes))
                agent = ids.uuid7()
                agent_row(agent, parent, handle, agent_type, **fields)
                return agent

            with lanes(seniors=False):
                agent, _owner = idle_senior()
                fresh_row(minutes=11)
                with held(junior.session_path(previous, '.lock')):
                    r = passing(Board(idle_lane_of()))
                expect('idle beside a sweep', idle_starts_in(r), [idle_argv(agent)])

            def under_a_shepherd():
                shepherd = ids.uuid7()
                agent_row(shepherd, None, sid('s'), 'shepherd')
                ran('s', minutes=5, agent='shepherd', pull_request='nifeos/r#9')
                fresh_row(parent=shepherd)

            def beside(arrange):
                """The idle starts and words of a pass over one due lane, after `arrange`."""
                with lanes(seniors=False):
                    idle_senior()
                    arrange()
                    r = passing(Board(idle_lane_of()))
                    return len(idle_starts_in(r)), idle_parts(r)

            expect('idle after a subagent',
                   [beside(fresh_row), beside(lambda: fresh_row(handle=sid('f'))),
                    beside(under_a_shepherd), beside(lambda: fresh_row(minutes=-5))],
                   [(0, ['idle-skipped 1 (subagent)'])] * 4)

            def known_handle():
                fresh_row(handle=sid('q'))
                ran('q', minutes=5, agent='senior-engineer', pull_request='nifeos/r#9')

            expect('idle beside other rows',
                   [beside(lambda: fresh_row(agent_type='pull-request-reviewer'))[0],
                    beside(lambda: fresh_row(harness='claude-code'))[0],
                    beside(known_handle)[0], beside(lambda: fresh_row(start='x'))[0]],
                   [1] * 4)

            def late(what):
                """A pass in which `what` happens after the read of the board for the idle lanes and
                before the start."""
                happened = []

                class Late(Board):
                    def sonnet_read(self, args):
                        if 'query=' + stale_query in args:
                            happened.append(None)
                            if len(happened) == 2 and what == 'row':
                                fresh_row(minutes=0)
                        return super().sonnet_read(args)

                def lost(real):
                    def read_or_fail(junior_):
                        if len(happened) == 2:
                            raise junior.Failure('lost')
                        return real(junior_)
                    return read_or_fail

                real_names = Round.passing_names

                def names_of(round_):
                    names = real_names(round_)
                    if what != 'row':
                        setattr(names, what, lost(getattr(names, what)))
                    return names

                with lanes(seniors=False, swept=120):
                    idle_senior()
                    Round.passing_names = names_of
                    try:
                        r = passing(Late(idle_lane_of()))
                    finally:
                        Round.passing_names = real_names
                    return (r.code, len(idle_starts_in(r)), len(starts_of(r)),
                            [part for part in r.parts
                             if part.startswith(('idle', 'return-ledger'))])

            expect('idle subagent late',
                   [late(what) for what in ('row', 'ledger_agents', 'session_states')],
                   [(0, 0, 1, ['idle-skipped 1 (subagent)']),
                    (0, 0, 0, ['return-ledger-unread 1']),
                    (0, 0, 0, ['return-ledger-unread 1'])])

            def unread_ledger():
                """A pass over one due lane whose step cannot read the agent ledger."""
                real_names = Round.passing_names

                def names_of(round_):
                    names = real_names(round_)

                    def lost(_junior):
                        raise junior.Failure('lost')
                    names.ledger_agents = lost
                    return names

                with lanes(seniors=False, swept=120):
                    idle_senior()
                    Round.passing_names = names_of
                    try:
                        r = passing(Board(idle_lane_of()))
                    finally:
                        Round.passing_names = real_names
                    return (len(starts_of(r)),
                            [part for part in r.parts
                             if part.startswith(('idle', 'return-ledger'))])

            expect('idle ledger unread beside an ended senior', unread_ledger(),
                   (0, ['return-ledger-unread 1']))

            def skipped(arrange=lambda: None, senior=True, node=None, answer=None, found=False):
                """The idle starts and words of a pass; `answer` is that of the launcher to the
                start, and `found` finds a run of the lane just before the start."""
                real_names = Round.passing_names
                asked = []

                def names_of(round_):
                    names = real_names(round_)
                    real = names.lane_runs

                    def runs(*args):
                        asked.append(None)
                        return len(asked) > 1 or real(*args)
                    if found:
                        names.lane_runs = runs
                    return names

                with lanes(seniors=False, swept=120):
                    if senior:
                        idle_senior()
                    arrange()
                    commands = None if answer is None else Commands(
                        {('start', tree): lambda _argv: answer})
                    Round.passing_names = names_of
                    try:
                        r = passing(Board(node or idle_lane_of()), commands)
                    finally:
                        Round.passing_names = real_names
                    return len(idle_starts_in(r)), [
                        part.split(' (nifeos')[0] for part in idle_parts(r)]

            def no_room():
                state_with(rows=3)
                hand_off(a)

            def all_starts():
                for name in '12345':
                    senior_ran(name, started=ago(hours=5), minutes=240)

            expect('idle skipped',
                   [skipped(no_room), skipped(senior=False), skipped(fresh_row),
                    skipped(node=idle_lane_of(labels=['held-by-lane'])),
                    skipped(lambda: state_with(reviews=[{'pull_request': sonnet_pr}])),
                    skipped(found=True), skipped(all_starts),
                    skipped(answer=(1, '', 'nope', False)),
                    skipped(answer=(0, QUEUED_PREFIX + '1 (slots)\n', '', False)),
                    skipped(answer=(0, '', '', True)), skipped()],
                   [(0, ['idle-skipped 1 (no-room)']), (0, ['idle-skipped 1 (no-ended-senior)']),
                    (0, ['idle-skipped 1 (subagent)']), (0, ['idle-skipped 1 (none-due)']),
                    (0, ['idle-skipped 1 (none-due)']), (0, ['idle-skipped 1 (none-due)']),
                    (0, [f'idle-held {sonnet_pr} (over the limit)']), (1, ['idle-failed 1']),
                    (1, ['idle-queued 1']), (1, ['idle-timeout 1']),
                    (1, [f'idle {seat_session} {sonnet_pr}'])])

            def subagent_senior(host=None, **fields):
                """The row of a `subagent` senior under a new shepherd row, `sid('s')`: its agent ID
                and the owner string that it writes."""
                host = junior.local_host() if host is None else host
                shepherd = ids.uuid7()
                agent_row(shepherd, None, sid('s'), 'shepherd')
                fields.setdefault('minutes', 120)
                agent = fresh_row(handle=sid('p'), parent=shepherd, host=host, **fields)
                return agent, f'opencode@{host}/{agent}'

            def parent_state(minutes=20, **fields):
                ran('s', minutes=minutes, agent='shepherd', **fields)

            with lanes(seniors=False):
                # a state that names the repository, by which the pass finds the worktree
                idle_senior('o', pull_request='nifeos/r#9')
                agent, owner = subagent_senior()
                parent_state()
                gh = Board(idle_lane_of(owner=owner))
                r = passing(gh)
                expect('idle subagent senior ended with its parent',
                       (idle_starts_in(r), contents(idle_brief()), idle_parts(r), gh.edits),
                       ([idle_argv(agent)], idle_text(ago(minutes=20), owner),
                        [f'idle {seat_session} {sonnet_pr}'], []))

            def subagent_lane(parent=parent_state, lock=False, later_junior=False, **row):
                """The idle starts and words of a pass over the lane of a `subagent` senior, beside
                an ended senior of another lane."""
                with lanes(seniors=False):
                    idle_senior('o', pull_request='nifeos/r#9')
                    _agent, owner = subagent_senior(**row)
                    parent()
                    if later_junior:
                        ran('j', agent='junior-engineer', pull_request=sonnet_pr,
                            started=ago(minutes=60))
                    with (held(junior.session_path(sid('s'), '.lock')) if lock
                          else contextlib.nullcontext()):
                        r = passing(Board(idle_lane_of(owner=owner)))
                    return len(idle_starts_in(r)), idle_parts(r)

            def parent_stopped():
                parent_state(code=1, launcher_pid=7)
                junior.write_state(junior.session_path(sid('s'), junior.STOP_MARK),
                                   {'pid': 7, 'by': 'x'})

            got = {
                'parent running': subagent_lane(lambda: parent_state(status='running')),
                'parent lock held': subagent_lane(lock=True),
                'no parent state': subagent_lane(lambda: None),
                'another host': subagent_lane(host='elsewhere'),
                'claude row': subagent_lane(harness='claude-code'),
                'parent stopped': subagent_lane(parent_stopped),
                'parent ended just now': subagent_lane(lambda: parent_state(minutes=5)),
                'a later junior': subagent_lane(later_junior=True),
            }
            expect('idle subagent senior not due', got,
                   dict.fromkeys(got, (0, ['idle-skipped 1 (none-due)'])))

            with lanes(seniors=False):
                _agent, owner = subagent_senior()
                parent_state()
                gh = Board(idle_lane_of(owner=owner, labels=['held-by-lane']))
                r = passing(gh)
                expect('idle subagent senior alone reads the board',
                       (sum(1 for args in gh.reads if 'query=' + stale_query in args),
                        idle_parts(r)),
                       (2, ['idle-skipped 1 (none-due)']))

            def young_subagent(parent, lock=False):
                """The idle starts and words of a pass over one due lane, beside a `subagent` senior
                that is 3 minutes old."""
                with lanes(seniors=False):
                    idle_senior('q')
                    subagent_senior(minutes=3)
                    parent()
                    with (held(junior.session_path(sid('s'), '.lock')) if lock
                          else contextlib.nullcontext()):
                        r = passing(Board(idle_lane_of()))
                    return len(idle_starts_in(r)), idle_parts(r)

            expect('idle beside a young subagent senior whose parent ended',
                   young_subagent(lambda: parent_state(minutes=1)),
                   (1, [f'idle {seat_session} {sonnet_pr}']))
            expect('idle after a young subagent senior whose parent runs',
                   [young_subagent(lambda: parent_state(status='running', ended=None), lock=True),
                    young_subagent(lambda: parent_state(minutes=1), lock=True)],
                   [(0, ['idle-skipped 1 (subagent)'])] * 2)

            # -- the reviews that a lane waits for --

            waiting_line_of = f'WAITING final-review on {sonnet_pr}'

            def waited(body=waiting_line_of, hour=11, minute=30, **fields):
                return said(body, hour, minute, **fields)

            def waiting_lane(*comments, body='', **fields):
                return idle_lane_of(body, comments=list(comments) or [waited()], **fields)

            def asks_in(result):
                return [call for call in result.commands.calls if call[2] == 'add']

            def asking(code=4, err='', timed_out=False):
                return Commands({('add', sonnet_pr): lambda _argv: (code, '', err, timed_out)})

            def ask_argv(parent, kind='final'):
                return [sys.executable, os.path.join(detached, 'script', 'review_wait'), 'add',
                        sonnet_pr, kind, tree, '--parent', parent]

            def ask_parts(result):
                return [part for part in result.parts if part.startswith('review-ask')]

            got, want = [], []
            for kind in ('plan', 'final'):
                with lanes(seniors=False):
                    agent, _owner = idle_senior(minutes=35)
                    r = passing(Board(waiting_lane(
                        waited(f'WAITING {kind}-review on {sonnet_pr}'))), asking())
                    got.append((asks_in(r), memory().get('review_asks'),
                                r.parts[0].endswith('started 0'),
                                ask_parts(r), f'review-asked {sonnet_pr} {kind}' in r.lines,
                                memory()['starts'], idle_starts_in(r)))
                want.append(([ask_argv(agent, kind)], {sonnet_pr: ago(minutes=30)}, True,
                             [f'review-asked 1 ({sonnet_pr} {kind})'], True, [], []))
            expect('ask review', got, want)

            # -- the level order of the open pull requests --

            def level_node(closes=(), body='', number=500, repository='nifeos/r'):
                return {'number': number, 'pull_request': f'{repository}#{number}',
                        'repository': {'nameWithOwner': repository}, 'body': body,
                        'closingIssuesReferences': {'nodes': [
                            {'number': closing,
                             'repository': {'nameWithOwner': repository}}
                            for closing in closes]}}

            def level_world(linked=None):
                return World().add('nifeos/r', ready=[], untriaged={},
                                   linked={} if linked is None else linked)

            def level_of(node, world):
                gh = Board(world=world)
                round_ = Round(junior, module, None, False, now, gh, None, None, None,
                               gh.world.scripts)
                return round_.pull_level(node)

            issues = {
                1: {'priority': 'Urgent'},
                2: {'priority': 'Low'}, 3: {'priority': 'Urgent'},
                4: {'priority': 'High', 'body': 'Blocked-by: #501'},
                6: {'priority': 'Low'}, 7: {'priority': 'Urgent'},
                9: {'priority': 'Low'}, 10: {},
                11: {'priority': 'Urgent', 'labels': ('needs-bench',),
                     'body': 'Blocked-by: #502'},
                12: {}, 13: {'priority': 'Urgent'},
                15: {'priority': 'Low'}, 16: {'priority': 'Medium'},
                17: {'priority': 'Urgent'}, 18: {'priority': 'High'},
                19: {'priority': 'High'},
            }
            level_w = World().add('nifeos/r', ready=[], untriaged={}, linked=issues,
                                  edges=[('nifeos/r#2', 'nifeos/r#3')])
            malformed = level_node([1])
            malformed['closingIssuesReferences'] = {}
            got = {
                'closes urgent': level_of(level_node([1]), level_w),
                'malformed closing references': level_of(malformed, level_w),
                'part of': level_of(level_node(body='\nPart of #19\n'), level_w),
                'urgent waits on low': level_of(level_node([2]), level_w),
                'blocked-by the pull request': level_of(level_node(number=501), level_w),
                'own blocked-by ignored': level_of(
                    level_node([6], '\nBlocked-by: nifeos/r#7\n'), level_w),
                'closed or absent': level_of(level_node([8]), level_w),
                'low and no priority': level_of(level_node([9, 10]), level_w),
                'excluded issue naming it': level_of(level_node(number=502), level_w),
                'no priority and urgent': level_of(level_node([12, 13]), level_w),
                'no issue': level_of(level_node(), level_w),
                'most urgent of several': level_of(
                    level_node([15, 16, 17, 18]), level_w),
            }
            expect('pull level', got, {
                'closes urgent': 'urgent', 'malformed closing references': 'medium',
                'part of': 'high',
                'urgent waits on low': 'urgent', 'blocked-by the pull request': 'high',
                'own blocked-by ignored': 'low', 'closed or absent': 'medium',
                'low and no priority': 'medium', 'excluded issue naming it': 'medium',
                'no priority and urgent': 'urgent', 'no issue': 'medium',
                'most urgent of several': 'urgent'})

            def graph_issue(number, accepted=True, title='', body=''):
                return {'ref': f'nifeos/r#{number}', 'repository': 'nifeos/r',
                        'number': number, 'accepted': accepted, 'title': title,
                        'body': body, 'labels': []}

            def waiting_world(issues, order):
                world = level_world()
                world.waiting = {'issues': issues, 'order': order, 'cycles': []}
                return world

            not_list = level_node([1])
            not_list['closingIssuesReferences'] = {'nodes': {}}
            rejected = waiting_world(
                {'nifeos/r#8': graph_issue(8, accepted=False, body='Blocked-by: #503')},
                {'nifeos/r#8': {'level': 'urgent'}})
            cleanup = waiting_world(
                {'nifeos/r#9': graph_issue(
                    9, title=shipped.triage.CLEANUP_TITLE, body='Blocked-by: #504')},
                {'nifeos/r#9': {'level': 'urgent'}})
            bad_level = waiting_world(
                {'nifeos/r#1': graph_issue(1)}, {'nifeos/r#1': {'level': 'bogus'}})
            expect('pull level guards',
                   (level_of(not_list, level_w),
                    level_of(level_node(number=503), rejected),
                    level_of(level_node(number=504), cleanup),
                    level_of(level_node([1]), bad_level)),
                   ('medium', 'medium', 'medium', 'medium'))

            with scratch():
                gh = Board(world=level_world({1: {'priority': 'Urgent'},
                                              9: {'priority': 'Low'}}))
                round_ = Round(junior, module, None, False, now, gh, None, None, None,
                               gh.world.scripts)
                missing = round_.pull_level({'number': 1})
                first = round_.pull_level(level_node([1]))
                second = round_.pull_level(level_node([9]))
                expect('pull level missing number and cache',
                       (missing, first, second, round_.pull_levels.get('nifeos/r#500')),
                       ('medium', 'urgent', 'urgent', 'urgent'))

            with scratch():
                gh = Board(world=level_world())

                def no_scripts():
                    raise junior.Failure('no scripts')

                round_ = Round(junior, module, None, False, now, gh, None, None, None,
                               no_scripts)
                expect('pull rank without scripts',
                       (round_.default_rank(), round_.pull_rank(level_node())), (1, 1))

            with scratch():
                world = level_world({3: {'priority': 'High'}})
                gh = Board(lane(3, comments=[], closes=[3]), world=world)
                round_ = Round(junior, module, None, False, now, gh, None, None, None,
                               gh.world.scripts)
                round_.pull_levels['nifeos/r#3'] = 'high'
                cached = round_.pull_rank_for('nifeos/r#3')
                no_reads = (len(gh.reads), world.waiting_reads)

                def broken_board():
                    raise junior.Failure('board broke')

                round_.board_nodes = broken_board
                broken = round_.pull_rank_for('nifeos/r#9')

                def broken_rank(_item):
                    raise junior.Failure('rank broke')

                items = ['b', 'a', 'c']
                expect('pull rank cached, broken board and order',
                       (cached, no_reads, broken, round_.ordered_by_level(items, broken_rank)),
                       (2, (0, 0), 1, items))

            with scratch():
                world = level_world({3: {'priority': 'High'}})
                gh = Board(lane(3, comments=[], closes=[3]), world=world)

                class NotString:
                    lowered = False

                    def lower(self):
                        NotString.lowered = True
                        return 'nifeos/r#3'

                round_ = Round(junior, module, None, False, now, gh, None, None, None,
                               gh.world.scripts)
                got = [round_.pull_rank_for(None), round_.pull_rank_for(42),
                       round_.pull_rank_for(NotString())]
                expect('pull rank for a non-string reads nothing',
                       (got, NotString.lowered, len(gh.reads), world.waiting_reads),
                       ([1, 1, 1], False, 0, 0))

            def returns_order(world, bad_closing=False):
                with scratch():
                    set_policy(slots=2)
                    state_with(rows=1)
                    older = ended('j', minutes=40, pull_request='nifeos/r#3')
                    newer = ended('k', minutes=30, pull_request='nifeos/r#4')
                    first = lane(3, owner=older['owner'], comments=[], closes=[3])
                    second = lane(4, owner=newer['owner'], comments=[], closes=[4])
                    if bad_closing:
                        second['closingIssuesReferences'] = {}
                    gh = Board(first, second, world=world)
                    r = passed(returning(), gh)
                    return (r.code, [call[-1] for call in seniors(r)],
                            [part for part in r.parts
                             if 'waiting' in part or 'level' in part])

            normal = level_world({3: {'priority': 'Medium'},
                                  4: {'priority': 'High'}})
            expect('pass high pull request before an older medium',
                   returns_order(normal), (0, ['nifeos/r#4'], []))
            failed = level_world({3: {'priority': 'Medium'},
                                  4: {'priority': 'High'}})
            failed.waiting_fails = 'boom'
            bad = level_world({3: {'priority': 'Medium'},
                               4: {'priority': 'High'}})
            expect('pass level unreadable leaves medium',
                   (returns_order(failed), returns_order(bad, bad_closing=True)),
                   ((0, ['nifeos/r#3'], ['waiting-unread boom']),
                    (0, ['nifeos/r#3'], [])))

            with scratch():
                world = level_world({3: {'priority': 'Medium'},
                                     4: {'priority': 'High'}})
                gh = Board(lane(3, comments=[], closes=[3]),
                           lane(4, comments=[], closes=[4]), world=world)
                hand_off(a, 20, pull_request='nifeos/r#3')
                hand_off(b, 10, pull_request='nifeos/r#4')
                hand_off(c, 15, pull_request=42)
                r = once(gh=gh)
                expect('pass hand-offs go by level',
                       (r.code, r.commands.made(), [line for line in r.skips()
                                                    if 'bad-record' in line]),
                       (0, [('junior-start', b), ('junior-start', a)],
                        [f'skip {c} bad-record']))

            with scratch():
                set_policy(per_owner=4)
                senior_ran()
                senior_ran('q', pull_request='nifeos/r#4')
                world = level_world({3: {'priority': 'Medium'},
                                     4: {'priority': 'High'}})
                gh = Board(lane(3, closes=[3]), lane(4, closes=[4]), world=world)
                r = passing(gh)
                expect('pass Sonnet seniors go by level',
                       [call[-1] for call in sonnet_starts_in(r)],
                       ['nifeos/r#4', 'nifeos/r#3'])

            with lanes(seniors=False, swept=120):
                idle_senior(minutes=40)
                idle_senior('q', pull_request='nifeos/r#4')
                world = level_world({3: {'priority': 'Medium'},
                                     4: {'priority': 'High'}})
                gh = Board(idle_lane_of(number=3, closes=[3]),
                           idle_lane_of(number=4, closes=[4]), world=world)
                r = passing(gh)
                expect('pass idle lanes go by level',
                       [call[-1] for call in idle_starts_in(r)],
                       ['nifeos/r#4', 'nifeos/r#3'])

            with lanes(seniors=False):
                idle_senior(minutes=40)
                idle_senior('q', pull_request='nifeos/r#4')
                world = level_world({3: {'priority': 'Medium'},
                                     4: {'priority': 'High'}})
                gh = Board(
                    waiting_lane(waited('WAITING final-review on nifeos/r#3'), closes=[3]),
                    waiting_lane(waited('WAITING final-review on nifeos/r#4'),
                                 number=4, closes=[4]), world=world)
                commands = Commands({
                    ('add', 'nifeos/r#3'): lambda _argv: (4, '', '', False),
                    ('add', 'nifeos/r#4'): lambda _argv: (4, '', '', False)})
                r = passing(gh, commands)
                expect('pass idle review asks go by level',
                       [call[3] for call in asks_in(r)],
                       ['nifeos/r#4', 'nifeos/r#3'])

            def hang(*_args):
                try:
                    time.sleep(5)
                except Exception:
                    pass

            with lanes(seniors=False, swept=120):
                idle_senior(minutes=40)
                idle_senior('q', pull_request='nifeos/r#4')
                world = level_world({3: {'priority': 'Medium'},
                                     4: {'priority': 'High'}})
                gh = Board(idle_lane_of(number=3, closes=[3]),
                           idle_lane_of(number=4, closes=[4]), world=world)
                world.waiting_graph = hang

                class SlowTriage:
                    def __init__(self, triage):
                        self.triage = triage

                    @property
                    def LEVELS(self):
                        time.sleep(0.05)
                        return self.triage.LEVELS

                    def __getattr__(self, name):
                        return getattr(self.triage, name)

                base = world.scripts()
                slow = types.SimpleNamespace(**vars(base))
                slow.triage = SlowTriage(base.triage)
                world.scripts = lambda: slow
                before = signal.signal(signal.SIGALRM, lambda *_args: None)
                seconds = READ_SECONDS
                globals()['READ_SECONDS'] = 0.2
                try:
                    r = passing(gh)
                finally:
                    globals()['READ_SECONDS'] = seconds
                    signal.signal(signal.SIGALRM, before)
                expect('idle graph timeout',
                       (r.code, [call[-1] for call in idle_starts_in(r)]),
                       (0, ['nifeos/r#3', 'nifeos/r#4']))

            class FailingBoard(Board):
                def __init__(self, *lanes, **fields):
                    super().__init__(*lanes, **fields)
                    self.open_board_calls = self.failed = 0

                def sonnet_read(self, args):
                    if ('query=' + stale_query in args
                            and 'q=' + open_board_text in args):
                        self.open_board_calls += 1
                        if self.open_board_calls == 1:
                            self.failed += 1
                            raise junior.Failure('gh: no board')
                    return super().sonnet_read(args)

            with scratch(swept=120):
                set_policy(slots=8, per_owner=4)
                idle_senior(minutes=40)
                idle_senior('q', pull_request='nifeos/r#4')
                world = level_world({3: {'priority': 'Medium'},
                                     4: {'priority': 'High'}})
                gh = FailingBoard(idle_lane_of(number=3, closes=[3]),
                                  idle_lane_of(number=4, closes=[4]), world=world)
                hand_off(a, 20, pull_request='nifeos/r#5')
                hand_off(b, 10, pull_request='nifeos/r#6')
                r = once(gh=gh)
                expect('failed first board read',
                       (r.code, gh.failed, gh.open_board_calls,
                        [call[-1] for call in idle_starts_in(r)]),
                       (0, 1, 2, ['nifeos/r#4', 'nifeos/r#3']))

            def alone(kind):
                with scratch():
                    world = level_world({3: {'priority': 'High'}})
                    gh = Board(lane(3, comments=[], closes=[3]), world=world)
                    if kind == 'hand-off':
                        hand_off(a, 10, pull_request='nifeos/r#3')
                        r = once(gh=gh)
                    else:
                        state = ended('j', minutes=30, pull_request='nifeos/r#3')
                        gh.open(state)
                        r = passed(returning(), gh)
                    reads = sum(1 for args in gh.reads
                                if 'q=' + open_board_text in args)
                    return (r.code, reads, world.waiting_reads)

            expect('one open pull request reads no board and no graph',
                   [alone('hand-off'), alone('return')],
                   [(0, 0, 0), (0, 0, 0)])

            # -- the chain --

            def chain_cases():
                """In a function, so that its names stay out of the other cases."""
                class Chained(Board):
                    """A `Board` that also names the branch of a pull request."""

                    def __call__(self, *args):
                        if args[0] == 'api' and args[1].startswith('repos/') and args[3:] == (
                                '.head.ref',):
                            self.calls.append(args)
                            return self.lane_of()['headRefName'] + '\n'
                        return super().__call__(*args)

                def ended_senior(line, name='p', **fields):
                    """A senior that ended just now, whose last message ends with `line`."""
                    return idle_senior(name, minutes=0, began=20, summary=(
                        f'session {sid(name)}\nexit 0\nlog /l\n\nIt is done.\n\n{line}\n'),
                        **fields)

                def queue_review(_argv):
                    """What `review_wait add` leaves on the list."""
                    state = module.snapshot()
                    state['reviews'] = [{'pull_request': sonnet_pr, 'owner': 'p', 'accepted': True,
                                         'requested': stamp(now), 'queued': stamp(now), 'pid': None,
                                         'held': None, 'timeout': 60, 'failures': 0}]
                    module.save_state(module.default_state_path(), state)
                    return 4, '', '', False

                def chaining(gh, commands=None, name='p', checkout=detached, **options):
                    """`(exit code, calls, line)` of a chain after the senior `name`."""
                    commands = commands or Commands({('add', sonnet_pr): queue_review})
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        code = chain(junior, module, checkout, sid(name), clock=lambda: now,
                                     gh_read=gh, command=commands,
                                     credit_state=lambda: (None, None), **options)
                    line = out.getvalue().splitlines()[-1]
                    assert read('chain.log').splitlines()[-1] == line
                    return code, commands.calls, line.split(' \u00b7 ')[1:]

                just_now = f'WAITING final-review on {sonnet_pr}'
                chain_junior = f'WAITING junior-start {a} on {sonnet_pr}'

                def chain_record(session=a, by=sid('p'), **fields):
                    hand_off(session, by=by, pull_request=sonnet_pr, **fields)

                start_a = [sys.executable, os.path.join(detached, 'script', 'opencode_junior'),
                           'junior-start', a]
                with lanes(seniors=False):
                    ended_senior(chain_junior)
                    chain_record()
                    hand_off(b, minutes=60)
                    got = chaining(Chained(), Commands({('junior-start', a): started}))
                    expect('chain junior', (got, memory()['starts'], mode(os.path.join(
                        folder(module), 'chain.log'))),
                        ((0, [start_a], [f'junior {a} {sonnet_pr}']), [stamp(now)], 0o600))
                    r = passing(Chained(), Commands({('junior-start', b): started}))
                    expect('chain then pass', [call[3] for call in r.commands.calls
                                               if call[2] == 'junior-start'], [b])

                with lanes(seniors=False):
                    ended_senior(chain_junior)
                    chain_record()
                    r = passing(Chained(), Commands({('junior-start', a): started}))
                    expect('pass then chain',
                           (len(r.commands.calls), chaining(Chained())),
                           (1, (0, [], ['left to a pass: no-hand-off'])))

                got, want = [], []
                for kind in ('plan', 'final'):
                    for issue in (False, True):
                        with lanes(seniors=False):
                            line = f'WAITING {kind}-review on {sonnet_pr}'
                            # an older senior of the lane is not the parent
                            idle_senior('q', minutes=300, began=320)
                            agent, _owner = ended_senior(line, **(
                                {'pull_request': None, 'issue': 'nifeos/r#9'} if issue else {}))
                            got.append((chaining(Chained(waiting_lane(waited(line, 12, 0)))),
                                        len(memory()['starts']), memory()['review_asks']))
                        want.append(((0, [ask_argv(agent, kind),
                                          [sys.executable, os.path.join(detached, 'script',
                                                                        'review_wait'), 'next']],
                                      [f'review {sonnet_pr}',
                                       f'review-asked ({sonnet_pr} {kind})']),
                                     1, {sonnet_pr: stamp(now)}))
                expect('chain review', got, want)

                other = 'nifeos/r#77'

                def with_other(argv):
                    """`add` finds another review on the list, for which a slot is free too."""
                    answer = queue_review(argv)
                    state = module.snapshot()
                    state['reviews'].insert(0, dict(state['reviews'][0], pull_request=other))
                    module.save_state(module.default_state_path(), state)
                    return answer

                got = []
                for begun in ([other], [other, sonnet_pr]):
                    with lanes(seniors=False):
                        ended_senior(just_now)
                        got.append(chaining(
                            Chained(waiting_lane(waited(just_now, 12, 0))),
                            Commands({('add', sonnet_pr): with_other,
                                      ('next',): lambda _argv, begun=begun: (0, ''.join(
                                          f'event {name} review-started\n' for name in begun),
                                          '', False)}))[2])
                asked = f'review-asked ({sonnet_pr} final)'
                expect('chain other review', got, [
                    [f'review {other}', asked, 'left to a pass: not-started'],
                    [f'review {other}', f'review {sonnet_pr}', asked]])

                def left(line=just_now, node=None, arrange=lambda: None, **options):
                    """`(calls that start, why)` of a chain that leaves its step."""
                    fields = options.pop('fields', {})
                    with lanes(seniors=False, **options.pop('policy', {})):
                        ended_senior(line, **fields)
                        arrange()
                        gh = options.pop('gh', None) or Chained(node or waiting_lane(
                            waited(hour=12, minute=0)))
                        code, calls, said_ = chaining(gh, **options)
                        return code, [call[2] for call in calls], said_[-1], len(gh.calls) > 0

                def limited(**options):
                    return lambda: set_policy(**options)

                def paused():
                    module.set_gate(module.PAUSED)

                def empty_ledger():
                    with open(ids.default_ledger(), 'w', encoding='utf-8'):
                        pass

                class NoHead(Chained):
                    """A `Chained` whose read of the branch of a pull request fails."""

                    def __call__(self, *args):
                        if args[3:] == ('.head.ref',):
                            raise junior.Failure('gh: no head')
                        return super().__call__(*args)

                def refused_answer(message):
                    return Commands({('junior-start', a): refuse(message)})

                why = 'left to a pass: '
                got = {
                    'limit': left(arrange=limited(limit=0)),
                    'paused': left(arrange=paused),
                    'branch': left(checkout=branch),
                    'github': left(gh=Allowance(remaining=GITHUB_FLOOR - 1)),
                    'another hand-off': left(chain_junior, arrange=lambda: chain_record(by=senior)),
                    'no slot': left(chain_junior, arrange=lambda: (
                        state_with(rows=4), chain_record())),
                    'older work': left(chain_junior, arrange=lambda: (
                        state_with(rows=3), hand_off(b, minutes=60), chain_record())),
                    'review without a slot': left(arrange=lambda: state_with(rows=4)),
                    'old line': left(node=waiting_lane(waited(hour=11, minute=0))),
                    'answered': left(node=waiting_lane(waited(hour=11, minute=50),
                                                       reviews=[reviewed(hour=12)])),
                    'stranger': left(node=waiting_lane(waited(hour=12, minute=0, author=stranger))),
                    'owner': left(node=waiting_lane(waited(hour=12, minute=0),
                                                    owner='claude-code@h/y')),
                    'label': left(node=waiting_lane(waited(hour=12, minute=0),
                                                   labels=['needs-architect'])),
                    'other kind': left(f'WAITING plan-review on {sonnet_pr}'),
                    'other lane': left(fields={'pull_request': 'nifeos/r#4'}),
                    'other repository': left(fields={'pull_request': None, 'issue': 'nifeos/s#4'}),
                    'no ledger row': left(arrange=empty_ledger),
                    'no head': left(gh=NoHead(waiting_lane(waited(hour=12, minute=0)))),
                    'not asked': left(commands=Commands({('add', sonnet_pr): refuse('no')})),
                    'hold': left(chain_junior, arrange=lambda: (chain_record(), put_hold())),
                    'refused': left(chain_junior, arrange=chain_record, commands=refused_answer(
                        'remaining credit 0.10 USD is under reserve 1.00 USD')),
                }
                expect('chain leaves the step', got, {
                    'limit': (0, [], why + 'daily-limit', False),
                    'paused': (0, [], why + 'paused', False),
                    'branch': (0, [], why + 'on-branch', False),
                    'github': (0, [], why + 'github-low', True),
                    'another hand-off': (0, [], why + 'no-hand-off', False),
                    'no slot': (0, [], why + 'slots-short', True),
                    'older work': (0, [], why + 'slots-short', True),
                    'review without a slot': (0, ['add'], why + 'slots-short', True),
                    **dict.fromkeys(('old line', 'answered', 'stranger', 'owner', 'label',
                                     'other kind'), (0, [], why + 'review-not-due', True)),
                    **dict.fromkeys(('other lane', 'other repository'),
                                    (0, [], why + 'another-lane', True)),
                    'no ledger row': (0, [], why + 'no-ledger-row', True),
                    'no head': (0, [], why + 'github-failed gh: no head', True),
                    'not asked': (0, ['add'], why + 'review-not-asked', True),
                    'refused': (0, ['junior-start'], why + 'not-started', True),
                    'hold': (0, [], why + 'not-started', True)})

                with lanes(seniors=False):
                    ended_senior(chain_junior)
                    chain_record()
                    slept = []
                    with held(os.path.join(folder(module), 'pass.lock')):
                        got = chaining(Chained(), seconds=3, sleep=slept.append)
                    expect('chain beside a pass', (got, slept, len(junior.hand_offs())),
                           ((0, [], [why + 'a pass is running']), [1, 1, 1], 1))

                with lanes(seniors=False), tempfile.TemporaryDirectory() as folder_:
                    ended_senior(chain_junior)
                    chain_record()
                    moving_checkout = os.path.join(folder_, 'moving')
                    git('clone', '-q', detached, moving_checkout)
                    git('-C', moving_checkout, 'checkout', '-q', '--detach')

                    def after_wait(change):
                        """A chain that waits a second for a pass, which does `change` meanwhile."""
                        with contextlib.ExitStack() as a_pass:
                            a_pass.enter_context(held(os.path.join(folder(module), 'pass.lock')))

                            def sleep(_seconds):
                                change()
                                a_pass.close()
                            return chaining(Chained(), Commands({('junior-start', a): started}),
                                            checkout=moving_checkout, sleep=sleep)

                    def commit_there():
                        git('-C', moving_checkout, '-c', 'user.name=t', '-c',
                            'user.email=t@example.com', '-c', 'commit.gpgsign=false', 'commit',
                            '-q', '--allow-empty', '-m', 'y')

                    def remove_it():
                        os.rename(moving_checkout, moving_checkout + '-gone')

                    got = [after_wait(commit_there), after_wait(lambda: None),
                           after_wait(remove_it)]
                    start_there = [sys.executable, os.path.join(moving_checkout, 'script',
                                                                'opencode_junior'),
                                   'junior-start', a]
                    expect('chain after a move', got,
                           [(0, [], [why + 'checkout-moved']),
                            (0, [start_there], [f'junior {a} {sonnet_pr}']),
                            (0, [], [why + 'checkout-unread'])])

                with lanes(seniors=False):
                    ended_senior(chain_junior)
                    chain_record()
                    lock_path = os.path.join(folder(module), 'pass.lock')
                    real_flock = fcntl.flock

                    def no_lock(fd, operation):
                        """`fcntl.flock`, which fails on `pass.lock` alone."""
                        if os.path.exists(lock_path) and os.path.samestat(
                                os.fstat(fd), os.stat(lock_path)):
                            raise OSError('no locks')
                        return real_flock(fd, operation)

                    fcntl.flock = no_lock
                    try:
                        got = [chaining(Chained())]
                    finally:
                        fcntl.flock = real_flock
                    with open(os.path.join(folder(module), 'pass.json'), 'w',
                              encoding='utf-8') as f:
                        f.write('{')
                    code, calls, said_ = chaining(Chained())
                    got.append((code, calls, ['cannot parse' in part for part in said_]))
                    expect('chain fails', (got, len(junior.hand_offs())),
                           ([(1, [], [why + 'failed no locks']), (1, [], [True])], 1))

                def refused_chain(name='p', line=just_now, **fields):
                    with lanes(seniors=False):
                        ended_senior(line, **fields)
                        try:
                            chaining(Chained(), name=name)
                        except junior.Failure as err:
                            return str(err).partition(': ')[2]

                no_senior = 'not the session of a senior that has ended'
                expect('chain refused',
                       [refused_chain('q'), refused_chain(agent='junior-engineer'),
                        refused_chain(status='running'), refused_chain(line='Done.')],
                       [no_senior] * 3 + ['its last message waits for no step of a launcher'])

            chain_cases()

            with lanes(seniors=False):
                idle_senior(minutes=35)
                gh = Board(waiting_lane())
                got = [len(asks_in(passing(gh, asking()))),
                       len(asks_in(passing(gh, asking(), at=later(5))))]
                gh.put(waiting_lane(waited(), waited(hour=12, minute=5)))
                got.append(len(asks_in(passing(gh, asking(), at=later(15)))))
                expect('ask review once', got, [1, 0, 1])

            def asked_with_owner(line_owner):
                """The asks of a pass over a lane that no state names, with `lane.owner` set."""
                with lanes(seniors=False):
                    idle_senior('o', minutes=35, pull_request='nifeos/r#9')
                    agent = ids.uuid7()
                    agent_row(agent, None, sid('f'), 'senior-engineer')
                    git('-C', clone, 'config', 'extensions.worktreeConfig', 'true')
                    if line_owner:
                        git('-C', tree, 'config', '--worktree', 'lane.owner',
                            f'opencode@h/{agent}')
                    try:
                        r = passing(Board(waiting_lane()), asking())
                    finally:
                        if line_owner:
                            git('-C', tree, 'config', '--worktree', '--unset', 'lane.owner')
                        git('-C', clone, 'config', '--unset', 'extensions.worktreeConfig')
                    return asks_in(r) == [ask_argv(agent)], len(asks_in(r)), [
                        part for part in r.parts if part.startswith('review-ask-held')]

            with lanes(seniors=False):
                idle_senior(minutes=35, began=240)
                claude = ids.uuid7()
                agent_row(claude, None, 'session-' + junior.claude_session_id(sid('c')),
                          'senior-engineer', harness='claude-code', model='claude-code/x')
                senior_ran('c', model=junior.CLAUDE_SONNET, minutes=35, started=ago(minutes=100))
                r = passing(Board(waiting_lane()), asking())
                claude_asks = asks_in(r) == [ask_argv(claude)]
            expect('ask review parent',
                   (asked_with_owner(True), asked_with_owner(False), claude_asks),
                   ((True, 1, []),
                    (False, 0, [f'review-ask-held {sonnet_pr} (no senior in the ledger)']), True))

            def asked(comments=(), arrange=lambda: None, lane_row=contextlib.nullcontext,
                      **fields):
                """`(asks, exit code)` of a pass over one waiting lane."""
                with lanes(seniors=False):
                    idle_senior(minutes=35)
                    arrange()
                    with lane_row():
                        r = passing(Board(waiting_lane(*comments, **fields)), asking())
                    return len(asks_in(r)), r.code

            def row_in_worktree():
                state_with(rows=1)
                state = module.snapshot()
                state['rows'][0]['dir'] = tree
                module.save_state(module.default_state_path(), state)

            def listed(name):
                return lambda: state_with(reviews=[{'pull_request': name}])

            other_line = 'WAITING final-review on nifeos/r#4'
            got = {
                'answered': asked([waited(minute=0, hour=10)], reviews=[reviewed()]),
                'on the list': asked(arrange=listed(sonnet_pr)),
                'on the list in another case': asked(arrange=listed('Nifeos/R#3')),
                'live launcher': asked(lane_row=lambda: running(
                    'q', agent='shepherd', pull_request=sonnet_pr)),
                'row in the worktree': asked(arrange=row_in_worktree),
                '9 minutes old': asked([waited(minute=51)]),
                'untrusted line': asked([waited(author=stranger)]),
                'untrusted author': asked(author=stranger),
                'another pull request': asked([waited(other_line)]),
                'older line names it, newer another': asked([
                    waited(hour=10), waited(other_line)]),
                'no target': asked([waited('WAITING final-review')]),
                'other case': asked([waited(f'WAITING Final-review on {sonnet_pr}')]),
                'body only': asked([said('here')], body=f'\n{waiting_line_of}\n'),
                'owner': asked(owner='claude-code@h/y'),
                **{label: asked(labels=[label]) for label in (
                    'needs-architect', 'needs-bench', 'held-by-lane', 'held-for-red-trunk')},
                'ask': asked([waited(minute=0), said('Ask: which?', 11, 10)]),
                'stop': asked([waited(hour=10), said(stopped_line, 11)]),
                'ready': asked(draft=False),
                'fork': asked(fork=True),
                'no worktree': asked(branch='lane/none'),
                'no room': asked(arrange=lambda: state_with(rows=4)),
                'edited line': asked(edited_last(waited(), an_app)),
                'edited review': asked(reviews=edited_last(reviewed(hour=8), an_app)),
            }
            expect('ask review not due',
                   {row: found for row, found in got.items() if found != (0, 0)}, {})

            with lanes(seniors=False):
                idle_senior(minutes=35)
                idle_senior('q', minutes=35, pull_request='nifeos/r#4')
                gh = Board(waiting_lane(), idle_lane_of(number=4))
                agent_row(ids.uuid7(), None, None, 'senior-engineer', start=ago(minutes=5))
                with held(junior.session_path(previous, '.lock')):
                    r = passing(gh, asking())
                swept_asks = len(asks_in(r)), len(idle_starts_in(r))
            got = {
                'label security': asked(labels=['security']),
                'older STOP': asked([said(stopped_line, 9), waited(hour=10)]),
                'target with a stop': asked([waited(waiting_line_of + '.')]),
                'untrusted review': asked([waited(hour=10)],
                                          reviews=[reviewed(author=stranger)]),
                'edited by its author': asked(edited_last(waited(hour=10), member)),
            }
            expect('ask review still due', (swept_asks, got),
                   ((1, 0), dict.fromkeys(got, (1, 0))))

            class Changed(Board):
                """A `Board` whose fresh read of a pull request is changed by `change`."""

                def __init__(self, change, *nodes):
                    super().__init__(*nodes)
                    self.change = change

                def sonnet_read(self, args):
                    out = super().sonnet_read(args)
                    if out is None or 'query=' + proof_query not in args:
                        return out
                    answer = json.loads(out)
                    self.change(answer['data']['repository']['pullRequest'])
                    return json.dumps(answer)

            got = []
            for change in (
                    lambda node: node.update(body=body_of('claude-code@h/y')),
                    lambda node: node.update(state='CLOSED'),
                    lambda node: node['reviews']['nodes'].append(reviewed()),
                    lambda node: node['comments'].update(
                        nodes=edited_last(node['comments']['nodes'][0], an_app))):
                with lanes(seniors=False):
                    idle_senior(minutes=35)
                    r = passing(Changed(change, waiting_lane(waited(hour=10))), asking())
                    got.append((len(asks_in(r)), memory().get('review_asks')))
            expect('ask review changed', got, [(0, None)] * 4)

            got, want = [], []
            for answer, part in (
                    ({'code': 3}, f'review-ask-parked 1 ({sonnet_pr})'),
                    ({'code': 1, 'err': 'x\nnope\n'},
                     f'review-ask-failed 1 ({sonnet_pr} nope)'),
                    ({'timed_out': True}, f'review-ask-failed 1 ({sonnet_pr} timeout)')):
                with lanes(seniors=False):
                    idle_senior(minutes=35)
                    idle_senior('q', minutes=35, pull_request='nifeos/r#4')
                    gh = Board(waiting_lane(), idle_lane_of(number=4))
                    r = passing(gh, asking(**answer))
                    got.append((len(asks_in(r)), ask_parts(r), len(idle_starts_in(r)),
                                len(asks_in(passing(gh, asking(**answer), at=later(5))))))
                want.append((1, [part], 1, 0))

            failures_left = [True]

            def fails_once(_node):
                if failures_left:
                    failures_left.pop()
                    raise junior.Failure('gh: no')

            with lanes(seniors=False):
                idle_senior(minutes=35)
                gh = Changed(fails_once, waiting_lane())
                r = passing(gh, asking())
                got.append((len(asks_in(r)), ask_parts(r), memory().get('review_asks'),
                            len(asks_in(passing(gh, asking(), at=later(5))))))
            want.append((0, [f'review-ask-failed 1 ({sonnet_pr} gh: no)'], None, 1))
            expect('ask review refused', got, want)

            with lanes(seniors=False):
                idle_senior(minutes=35)
                before = read('pass.json')
                r = passing(Board(waiting_lane()), asking(), dry=True)
                expect('ask review dry run',
                       ([line for line in r.lines if line.startswith('would')], r.commands.calls,
                        read('pass.json') == before),
                       ([f'would ask review {sonnet_pr} final'], [], True))

            with lanes(seniors=False):
                idle_senior(minutes=35)
                gh = Board(waiting_lane())
                passing(gh, asking())
                had = memory().get('review_asks')
                gh.world.lanes = []
                passing(gh, asking(), at=later(5))
                expect('ask review forgets', (list(had), memory().get('review_asks')),
                       ([sonnet_pr], None))

            with lanes(seniors=False):
                idle_senior(minutes=35)
                os.makedirs(folder(module), exist_ok=True)
                got = []
                for bad in ([], {sonnet_pr: 'x'}):
                    with open(os.path.join(folder(module), 'pass.json'), 'w',
                              encoding='utf-8') as f:
                        json.dump({'hand_offs': {}, 'starts': [], 'review_asks': bad}, f)
                    r = passing(Board(waiting_lane()), asking())
                    got.append((r.code, asks_in(r)))
                expect('ask review pass.json malformed', got, [(1, [])] * 2)

            got = []
            with lanes(seniors=False):
                idle_senior(minutes=35, began=60)
                gh = Board(waiting_lane(waited(hour=10)))
                r = passing(gh, asking(), dry=True)
                got.append([line for line in r.lines if line.startswith('would')])
                r = passing(gh, asking())
                got.append((len(asks_in(r)), len(idle_starts_in(r))))
            for code in (1, 3):
                with lanes(seniors=False):
                    idle_senior(minutes=35, began=60)
                    r = passing(Board(waiting_lane(waited(hour=10))), asking(code))
                    got.append((len(asks_in(r)), len(idle_starts_in(r))))
            with lanes(seniors=False):
                idle_senior(minutes=35)
                listed('Nifeos/R#3')()
                got.append(len(idle_starts_in(passing(Board(idle_lane_of()), asking()))))
            expect('ask review or senior', got,
                   [[f'would ask review {sonnet_pr} final'], (1, 0), (1, 1), (1, 1), 0])

            # -- the standing lanes --

            host = junior.local_host()
            other_host = host + '-other'

            def local_owner(agent='y'):
                return f'claude-code@{host}/{agent}'

            def listed_of(senior=None, arrange=lambda: None, body='', repository='r',
                          replace=None, items=None, parts=None, reads=None, claude_seniors=0,
                          **fields):
                """The rows of a pass over one lane and its senior; None: no senior. `parts`
                takes the parts of the pass's line, and `reads` the items read."""
                with lanes(seniors=False, claude_seniors=claude_seniors):
                    if senior is not False:
                        idle_senior(**(senior or {}))
                    arrange()
                    node = idle_lane_of(body, **fields)
                    node['repository'] = {'nameWithOwner': f'nifeos/{repository}'}
                    if replace is not None:
                        node['body'] = replace
                    gh = Board(node)
                    gh.items.update({'nifeos/r#2': open_item, 'nifeos/s#4': open_item}
                                    if items is None else items)
                    r = passing(gh)
                    if parts is not None:
                        parts.extend(r.parts)
                    if reads is not None:
                        reads.extend(gh.item_reads)
                    return rows_of()

            def other_senior():
                """An ended senior of another lane, so that the step reads the board."""
                idle_senior('o', pull_request='nifeos/r#9')

            def dead_run():
                ran('j', agent='senior-engineer', pull_request=sonnet_pr, status='running',
                    ended=None, exit=None, summary=None, started=ago(minutes=100), worktree=clone)

            def unknown_senior():
                senior_ran()

            def twice():
                remember(idle={sonnet_pr: [ago(hours=5), ago(hours=4)]})

            def early(line):
                return [said(line, 9, 30)]

            many = ''.join(
                '\nBlocked-by: ' + ' '.join(f'nifeos/r#{n}' for n in range(first, first + 6))
                for first in (11, 21)) + '\n'
            got = {
                'label': listed_of(labels=['held-for-red-trunk', 'held-by-lane']),
                'blocked': listed_of({'pull_request': 'nifeos/agent_workflow#3',
                                      'worktree': aw_tree}, labels=['blocked'],
                                     repository='agent_workflow'),
                'no owner line': listed_of(replace='**Lane:** `lane/x`\n\nSecurity: no\n'),
                'no run': listed_of(False, other_senior),
                'junior ended': listed_of(arrange=newer_junior),
                'dead run': listed_of(arrange=dead_run),
                'claude': listed_of({'model': junior.CLAUDE_SONNET}),
                'stopped': listed_of({'code': 130, 'launcher_pid': 77}, stop_mark),
                'silent twice': listed_of(
                    {'exit': junior.NO_EVENT, 'no_event': [ago(minutes=90), ago(minutes=30)]}),
                'silent once': listed_of(
                    {'exit': junior.NO_EVENT, 'no_event': [ago(minutes=30)]}),
                'no ledger entry': listed_of(False, unknown_senior),
                'unknown owner': listed_of(owner=local_owner()),
                'held body': listed_of(body='\nHeld on a ruling.\n'),
                'edited': listed_of(comments=edited_last(said('Pushed.', 8), an_app)),
                'stop': listed_of(comments=[said(stopped_line, 8)]),
                'ask': listed_of(comments=[said('Ask: which?', 8, 10)]),
                'review': listed_of(comments=early('WAITING plan-review on x')),
                'landed': listed_of(comments=early('WAITING plan-review x'),
                                    reviews=[reviewed(hour=10)]),
                'words': listed_of(comments=early('WAITING the next part')),
                'many': listed_of(body=many),
                'old': listed_of({'minutes': 25 * 60, 'began': 27 * 60}, other_senior),
                'no worktree': listed_of({'worktree': os.path.join(checkouts_real, 'gone')}),
                'items': listed_of(body='\nBlocked-by: nifeos/r#2, nifeos/s#4\n'),
                'twice': listed_of(arrange=twice),
                'all starts': listed_of(arrange=all_starts),
                'four items': listed_of(
                    body='\nBlocked-by: nifeos/r#2, nifeos/s#4, nifeos/s#5, nifeos/s#6\n',
                    items=dict.fromkeys(
                        ('nifeos/r#2', 'nifeos/s#4', 'nifeos/s#5', 'nifeos/s#6'), open_item)),
                'ended long ago': listed_of(
                    {'minutes': 25 * 60, 'began': 27 * 60}, other_senior,
                    body='\nBlocked-by: nifeos/r#2\n',
                    items={'nifeos/r#2': merged(minutes=25 * 60)}),
            }
            want = {
                'label': 'it has the label `held-by-lane`',
                'blocked': 'it has the label `blocked`',
                'no owner line': 'its body has no owner line',
                'no run': 'no run of it is known on this host',
                'junior ended': 'its junior ended and no senior followed',
                'dead run': 'its last run is gone and left no end',
                'claude': 'its last senior ran on Claude',
                'stopped': 'its last senior was stopped',
                'silent twice':
                    'its runs printed no event twice, and only a person clears that hold',
                'silent once': 'it waits for a senior that a pass starts',
                'no ledger entry': 'the ledger has no entry for its last senior',
                'unknown owner': 'its owner line names a run that this host does not know',
                'held body': 'a line of its body holds it',
                'edited': 'another account edited a comment',
                'stop': 'it waits for a Claude Sonnet senior',
                'ask': 'an `Ask:` has no ruling',
                'review': 'it waits for a review',
                'landed': 'its review landed and no senior followed',
                'words': 'its `WAITING` line names more than items that can end',
                'many': 'it waits for too many items',
                'old': 'it waits for a senior that a pass starts',
                'no worktree': 'this host has no clean worktree of its branch',
                'items': 'it waits for `nifeos/r#2`, `nifeos/s#4`',
                'twice': 'two starts in 24 hours did not move it',
                'all starts': '6 senior starts in 24 hours did not move it',
                'four items': 'it waits for `nifeos/r#2`, `nifeos/s#4`, `nifeos/s#5` and 1 more',
                'ended long ago': 'it waits for a senior that a pass starts',
            }
            times = {'ask': '08:10', 'review': '09:30', 'landed': '10:00', 'words': '09:30'}
            expect('unstarted rows', got, {
                name: [row_of(reason, at=times.get(name, '08:00'),
                              repository='agent_workflow' if name == 'blocked' else 'r')]
                for name, reason in want.items()})

            def holder():
                return running('q', agent='senior-engineer', owner=local_owner(),
                               pull_request='nifeos/r#9')

            got = {
                'fork': listed_of(fork=True, edited=two_hours),
                'untrusted author': listed_of(author=stranger, edited=two_hours),
                'ended 9 minutes ago': listed_of({'minutes': 9}, edited=two_hours),
                'comment 5 minutes ago': listed_of(comments=[recently], edited=two_hours),
                'needs-architect': listed_of(labels=['needs-architect', 'held-by-lane'],
                                             edited=two_hours),
                'needs-bench': listed_of(labels=['needs-bench'], edited=two_hours),
                'starts': listed_of(edited=two_hours),
            }
            with lanes(seniors=False):
                idle_senior()
                with live_shepherd():
                    gh = Board(idle_lane_of(labels=['held-by-lane'], edited=two_hours))
                    passing(gh)
                    got['runs'] = rows_of()
            with lanes(seniors=False):
                idle_senior()
                with holder():
                    gh = Board(idle_lane_of(owner=local_owner(), edited=two_hours))
                    passing(gh)
                    got['running holder'] = rows_of()
            expect('unstarted not listed', got, {
                **dict.fromkeys(got, []),
                'starts': [row_of('it waits for a senior that a pass starts', at='10:00',
                                  task=False)],
            })

            def quiet(minute, arrange=lambda: None):
                return listed_of(arrange=arrange, labels=['held-by-lane'],
                                 comments=[said('here', 11, minute)])

            expect('unstarted quiet, on the list or running',
                   [quiet(0), quiet(1), quiet(0, listed(sonnet_pr))],
                   [[row_of('it has the label `held-by-lane`', at='11:00')], [], []])

            hostile = '| @someone <b>'

            def marked(number, **fields):
                node = idle_lane_of(number=number, **fields)
                node['title'] = hostile
                return node

            with lanes(seniors=False, claude_seniors=0):
                idle_senior()
                idle_senior('q', pull_request='nifeos/r#4')
                idle_senior('o', pull_request='nifeos/r#5')
                wait = early(f'WAITING {hostile}')
                gh = Board(marked(3, comments=wait), marked(4, branch=hostile),
                           marked(5, comments=wait, stated='Security: yes'))
                r = passing(gh)
                text = read(unstarted_step.FILE_NAME) or ''
                status_text = '\n'.join(status_now())
                expect('standing quotes nothing',
                       ([word for word in ('@someone', '<b>')
                         if word in text or word in r.line or word in status_text],
                        rows_of()),
                       ([], [row_of('it waits for a senior that a pass starts', number=4),
                             row_of('its `WAITING` line names more than items that can end',
                                    at='09:30'),
                             row_of('its `WAITING` line names more than items that can end',
                                    number=5, at='09:30')]))

            with lanes(seniors=False):
                idle_senior()
                gh = Board(idle_lane_of(labels=['held-by-lane']))
                before = read('pass.json')
                r = passing(gh, dry=True)
                expect('standing dry run',
                       ([line for line in r.lines if line.startswith('standing ')],
                        os.path.exists(os.path.join(folder(module), unstarted_step.FILE_NAME)),
                        read('pass.json') == before),
                       ([f'standing {sonnet_pr} 240m task it has the label `held-by-lane`'],
                        False, True))

            with lanes(seniors=False):
                idle_senior()
                remember(unstarted={'at': ago(minutes=1)})
                r = passing(Board(idle_lane_of(edited=two_hours)))
                expect('standing old memory',
                       (r.code, 'unstarted' in memory(),
                        'unstarted' in (read('pass.json') or '')),
                       (0, False, False))

            # standing quiet, ready, named wait, other host, claude, comes back, file,
            # reads and three hours follow below.

            # -- standing quiet --
            def at_minutes(minute, **fields):
                """A lane whose last progress was `minute` minutes ago, as a label held lane."""
                when = stamp(now - datetime.timedelta(minutes=minute))
                return listed_of(labels=['held-by-lane'], edited=when, **fields)

            def bot_said(minute=55, hour=11):
                return {'body': 'hi', 'createdAt': f'2026-12-01T{hour:02d}:{minute:02d}:00Z',
                        'url': 'https://github.com/nifeos/r/pull/3#b', 'author': an_app}

            def review_at(hour, minute):
                return {'body': '# Review of x\n',
                        'submittedAt': f'2026-12-01T{hour:02d}:{minute:02d}:00Z',
                        'url': 'https://github.com/nifeos/r/pull/3#r1', 'author': member}

            expect('standing quiet: 59 minutes is not listed, 60 is',
                   (at_minutes(59), at_minutes(60)),
                   ([], [row_of('it has the label `held-by-lane`', at='11:00')]))

            got = {}
            for name, early_fields, at_fields in (
                    ('comment', {'comments': [said('here', 11, 1)]},
                     {'comments': [said('here', 11, 0)]}),
                    ('review', {'reviews': [review_at(11, 1)]},
                     {'reviews': [review_at(11, 0)]}),
                    ('edit', {'edited': '2026-12-01T11:01:00Z'},
                     {'edited': '2026-12-01T11:00:00Z'}),
                    ('commit', {'edited': '2026-12-01T08:00:00Z',
                                'commits': commit_at('2026-12-01T11:01:00Z')},
                     {'edited': '2026-12-01T08:00:00Z',
                      'commits': commit_at('2026-12-01T11:00:00Z')})):
                got[name] = (listed_of(labels=['held-by-lane'], **early_fields),
                             [row[1] for row in
                              listed_of(labels=['held-by-lane'], **at_fields)])
            expect('standing quiet: comment, review, edit of the body and head commit each',
                   got, {name: ([], ['2026-12-01T11:00:00Z']) for name in got})

            expect('standing quiet: a commit dated after now does not hide a lane',
                   listed_of(labels=['held-by-lane'], edited=two_hours,
                             commits=commit_at('2026-12-01T12:30:00Z')),
                   [row_of('it has the label `held-by-lane`', at='10:00')])

            expect('standing quiet: a bot comment 59 minutes ago hides a lane under three hours',
                   listed_of(labels=['held-by-lane'], edited=two_hours,
                             comments=[bot_said(hour=11, minute=1)]),
                   [])

            # -- standing ready --
            def ready_lane(**fields):
                return listed_of(draft=False, edited=two_hours, **fields)

            failing_rollup = {'contexts': {
                'checkRunCountsByState': [{'state': 'FAILURE', 'count': 1}],
                'statusContextCountsByState': []}}
            failing_commit = {'nodes': [{'commit': {
                'committedDate': '2026-12-01T08:00:00Z', 'statusCheckRollup': failing_rollup}}]}
            passing_rollup = {'contexts': {
                'checkRunCountsByState': [{'state': 'SUCCESS', 'count': 1}],
                'statusContextCountsByState': []}}
            passing_commit = {'nodes': [{'commit': {
                'committedDate': '2026-12-01T08:00:00Z', 'statusCheckRollup': passing_rollup}}]}
            running_rollup = {'contexts': {
                'checkRunCountsByState': [{'state': 'IN_PROGRESS', 'count': 1}],
                'statusContextCountsByState': []}}
            running_commit = {'nodes': [{'commit': {
                'committedDate': '2026-12-01T08:00:00Z', 'statusCheckRollup': running_rollup}}]}
            got = {
                'queue': ready_lane(merge_queue={'state': 'AWAITING_CHECKS'}),
                'checks': ready_lane(commits=running_commit),
                'label': ready_lane(labels=['held-for-red-trunk', 'held-by-lane']),
                'body': ready_lane(body='\nHeld on a ruling.\n'),
                'dirty': ready_lane(merge_state='DIRTY'),
                'failed': ready_lane(commits=failing_commit),
                'passed': ready_lane(commits=passing_commit),
                'armed': ready_lane(auto_merge={'enabledAt': '2026-12-01T09:00:00Z'}),
                'plain': ready_lane(),
            }
            expect('standing ready', got, {
                'queue': [],
                'checks': [],
                'label': [row_of('it has the label `held-by-lane`', at='10:00')],
                'body': [row_of('a line of its body holds it', at='10:00')],
                'dirty': [row_of('it is ready and conflicts with its base', at='10:00')],
                'failed': [row_of('it is ready and a check failed', at='10:00')],
                'passed': [row_of('it is ready and nobody armed it', at='10:00')],
                'armed': [row_of('it is armed and has not merged', at='10:00')],
                'plain': [row_of('it is ready and nobody armed it', at='10:00')],
            })

            # -- standing named wait --
            got = {}
            for label in ('needs-architect', 'needs-bench', 'parked'):
                got[f'label {label}'] = listed_of(labels=[label], edited=two_hours)
            expect('standing named wait: labels', got,
                   {f'label {label}': [] for label in
                    ('needs-architect', 'needs-bench', 'parked')})

            with lanes(seniors=False, claude_seniors=0):
                other_senior()
                gh = Board(
                    lane(number=2, fork=True, edited=two_hours),
                    idle_lane_of(number=3, edited=two_hours,
                                 body='\nBlocked-by: nifeos/r#2\n'))
                passing(gh)
                expect('standing named wait: an open pull request of the board reads no item',
                       (rows_of(), gh.item_reads), ([], []))

            reads = []
            got = {
                'body issue': listed_of(False, other_senior, edited=two_hours,
                                        body='\nBlocked-by: nifeos/r#2\n',
                                        items={'nifeos/r#2': open_item}, reads=reads),
            }
            expect('standing named wait: an open issue', (got, reads),
                   ({'body issue': []}, ['nifeos/r#2']))

            plain_wait = functools.partial(
                listed_of, False, other_senior, edited=two_hours,
                comments=[said('WAITING nifeos/r#2', 10, 0)],
                items={'nifeos/r#2': open_item})
            stop_wait = functools.partial(
                listed_of, edited=two_hours,
                comments=[said(stopped_line, 9, 0), said('WAITING nifeos/r#2', 10, 0)],
                items={'nifeos/r#2': open_item})
            got = {
                'opus': listed_of(stated='Security: yes', edited=two_hours,
                                  comments=[said('WAITING nifeos/r#2', 10, 0)],
                                  items={'nifeos/r#2': open_item}),
                'sonnet': stop_wait(),
                'plain': plain_wait(),
                'unread': listed_of(False, other_senior, edited=two_hours,
                                    body='\nBlocked-by: nifeos/r#2\n', items={}),
            }
            expect('standing named wait: open item on a WAITING line and one unread',
                   got, dict.fromkeys(got, []))

            reads = []
            expect('standing named wait: listed once the item has ended',
                   listed_of(False, other_senior, edited=two_hours,
                             comments=[said('WAITING nifeos/r#2', 10, 0)],
                             items={'nifeos/r#2': merged()}, reads=reads),
                   [row_of('no run of it is known on this host', at='10:00')])

            def unmerged():
                return {'state': 'closed', 'closed_at': ago(minutes=60),
                        'pull_request': {'merged_at': None}}

            dead_items = {
                'pull request': unmerged(),
                'not planned': closed('not_planned'),
                'stranger closed': closed('completed', closer=stranger),
            }
            got = {}
            for name, item in dead_items.items():
                reads = []
                got[f'body {name}'] = (listed_of(
                    False, other_senior, edited=two_hours,
                    body='\nBlocked-by: nifeos/r#2\n',
                    items={'nifeos/r#2': item}, reads=reads), reads)
                reads = []
                got[f'waiting {name}'] = (plain_wait.__call__(
                    items={'nifeos/r#2': item}, reads=reads), reads)
            want = {}
            for name in dead_items:
                for where in ('body', 'waiting'):
                    want[f'{where} {name}'] = (
                        [row_of('`nifeos/r#2` closed without ending its wait', at='10:00')],
                        ['nifeos/r#2'])
            expect('standing named wait: closed without ending its wait', got, want)

            # -- standing other host --
            expect('standing other host',
                   listed_of(owner=f'claude-code@{other_host}/y', edited=two_hours), [])

            # -- standing claude --
            plan_2h = said('WAITING plan-review x', 8, 30, number=2)
            review_2h = reviewed(hour=10)
            stop_2h = said(stopped_line, 10, 0)

            def sonnet_lane(**fields):
                fields.setdefault('comments', [stop_2h])
                return idle_lane_of(**fields)

            def claude_rows(nodes, claude_seniors, arrange=lambda: None, commands=None,
                            refuse_comment=None):
                with lanes(seniors=False, claude_seniors=claude_seniors):
                    arrange()
                    gh = Board(*nodes)
                    gh.refuse_comment = refuse_comment
                    r = passing(gh, commands)
                    return rows_of(), r

            gone_path = os.path.join(checkouts_real, 'gone')

            def claude_held(node, claude_seniors):
                # the ask about the worktree is refused, so that its comment does not restart
                # the lane's hour
                return claude_rows([node], claude_seniors,
                                   arrange=lambda: idle_senior(
                                       'q', pull_request=sonnet_pr, worktree=gone_path),
                                   refuse_comment='boom')

            def claude_elsewhere(node, claude_seniors):
                return claude_rows([node], claude_seniors, arrange=other_senior)

            def claude_failed(node, claude_seniors):
                commands = Commands({('start', tree): refuse('nope')})
                return claude_rows([node], claude_seniors, arrange=other_senior,
                                   commands=commands)

            def claude_rests(node, claude_seniors):
                with lanes(seniors=False, claude_seniors=claude_seniors):
                    other_senior()
                    gh = Board(node)
                    passing(gh)
                    passing(gh, at=later(1))
                    return rows_of()

            def claude_none(node, claude_seniors):
                return claude_rows([node], claude_seniors, arrange=other_senior)

            sonnet_plain = sonnet_lane()
            got = {
                'sonnet elsewhere': claude_elsewhere(
                    sonnet_lane(branch='lane/none'), 0)[0],
                'sonnet held': claude_held(sonnet_lane(branch='lane/none'), 0)[0],
                'sonnet failed': claude_failed(sonnet_plain, 0)[0],
                'sonnet rests': claude_rests(sonnet_plain, 0),
                'sonnet none': claude_none(sonnet_plain, 0)[0],
            }
            expect('standing claude', got, {
                'sonnet elsewhere': [row_of(
                    'this host has no run of it and no worktree on its branch, so no pass can '
                    'start its Claude senior', at='10:00')],
                'sonnet held': [row_of('a pass holds its Claude senior; `pass.log` says why',
                                       at='10:00')],
                'sonnet failed': [row_of('the launcher refused its Claude senior; `pass.log` says '
                                         'why', at='10:00')],
                'sonnet rests': [row_of('a pass tried its Claude senior in the last hour and the '
                                        'lane did not move', at='10:00')],
                'sonnet none': [row_of('it waits for a Claude Sonnet senior', at='10:00',
                                       task=False)],
            })

            # -- standing comes back --
            with lanes(seniors=False, claude_seniors=0):
                idle_senior()
                gh = Board(idle_lane_of(labels=['held-by-lane'], edited=two_hours))
                passing(gh)
                first = (rows_of(), status_now())
                passing(gh, at=later(5))
                second = (rows_of(), status_now(later(5)))
                gh.put(idle_lane_of(labels=['held-by-lane'], edited=two_hours,
                                    comments=[said('here', 12, 5)]))
                passing(gh, at=later(6))
                third = (rows_of(), status_now(later(6)))
            expect('standing comes back: same row and greater age, then empty after a comment',
                   (first, second, third),
                   (([row_of('it has the label `held-by-lane`', at='10:00')],
                     ['standing 1, oldest nifeos/r#3 120m, read 2026-12-01T12:00:00Z',
                      'task nifeos/r#3 120m it has the label `held-by-lane`']),
                    ([row_of('it has the label `held-by-lane`', at='10:00')],
                     ['standing 1, oldest nifeos/r#3 125m, read 2026-12-01T12:05:00Z',
                      'task nifeos/r#3 125m it has the label `held-by-lane`']),
                    ([], ['standing 0, read 2026-12-01T12:06:00Z'])))

            with lanes(seniors=False, claude_seniors=0):
                state_with(rows=3)
                idle_senior()
                idle_senior('q', pull_request='nifeos/r#4')
                gh = Board(idle_lane_of(number=3, edited=two_hours),
                           idle_lane_of(number=4, edited=two_hours))
                r = passing(gh)
                expect('standing comes back: two due lanes with one free slot',
                       (rows_of(), len(idle_starts_in(r))),
                       ([row_of('it waits for a senior that a pass starts', number=3,
                                at='10:00', task=False),
                         row_of('it waits for a senior that a pass starts', number=4,
                                at='10:00', task=False)], 1))

            # -- standing file --
            with lanes(seniors=False, claude_seniors=0):
                idle_senior()
                gh = Board(idle_lane_of(labels=['held-by-lane'], edited=two_hours))
                passing(gh)
                path = os.path.join(folder(module), unstarted_step.FILE_NAME)
                file_mode = os.stat(path).st_mode & 0o777
                first = rows_of()
                gh.world.members_fail = True
                r = passing(gh, at=later(1))
                got = (file_mode, rows_of() == first, standing_parts(r))
            want = (0o600, True, ['standing-failed 1 (the trusted reviewers could not be read: '
                                  'gh: no members)'])
            expect('standing file', got, want)

            with lanes(seniors=False, claude_seniors=0):
                idle_senior()
                path = os.path.join(folder(module), unstarted_step.FILE_NAME)
                os.makedirs(path)
                gh = Board(idle_lane_of())
                r = passing(gh)
                failed = [part for part in r.parts if part.startswith('standing-failed')]
                expect('standing file: a directory gives standing-failed and the start happens',
                       (len(failed), failed[0].startswith('standing-failed 1 (') if failed
                        else False, len(idle_starts_in(r)), r.code, os.path.isdir(path)),
                       (1, True, 1, 0, True))

            # -- standing reads --
            with lanes(seniors=False, claude_seniors=1):
                set_policy(slots=2, per_owner=3, claude_seniors=1)
                idle_senior()
                gh = Board(
                    idle_lane_of(number=3, labels=['held-by-lane'], edited=two_hours),
                    idle_lane_of(number=4, stated='Security: yes', edited=two_hours,
                                 comments=[plan_2h], reviews=[review_2h]),
                    idle_lane_of(number=5, edited=two_hours, comments=[stop_2h]))
                passing(gh)
                words = [arg for call in (*gh.calls, *gh.reads, *gh.searches) for arg in call]
                trust = sorted(call[2] for call in gh.reads
                               if call[:2] == ('api', '--paginate'))
                forbidden = [word for word in words
                             if 'repo-ledger' in word or word in ('POST', 'PATCH')]
                expect('standing reads',
                       (trust, forbidden, gh.unexpected, gh.posts),
                       (['orgs/nifeos/members?per_page=100',
                         'orgs/partsfoundry/members?per_page=100'], [], [], []))

            # -- standing three hours --
            under = '2026-12-01T09:01:00Z'
            over = '2026-12-01T09:00:00Z'

            def at_age(age, **fields):
                return listed_of(edited=age, **fields)

            got = {}

            def held_pair(name, make):
                got[f'{name} 179'] = make(under)
                got[f'{name} 180'] = make(over)

            held_pair('fork', lambda age: at_age(age, fork=True))
            for label in ('needs-architect', 'needs-bench', 'parked'):
                held_pair(f'label {label}',
                          lambda age, label=label: at_age(age, labels=[label]))
            held_pair('review', lambda age: at_age(age, arrange=listed(sonnet_pr)))
            held_pair('untrusted', lambda age: at_age(age, author=stranger))
            held_pair('other host',
                      lambda age: at_age(age, owner=f'claude-code@{other_host}/y'))

            def on_host(age):
                with lanes(seniors=False, claude_seniors=0):
                    idle_senior()
                    with running('q', agent='senior-engineer', owner=local_owner(),
                                 pull_request=sonnet_pr):
                        gh = Board(idle_lane_of(owner=local_owner(), edited=age))
                        passing(gh)
                        return rows_of()

            got['run on this host 179'] = on_host(under)
            got['run on this host 180'] = on_host(over)
            held_pair('body item', lambda age: listed_of(
                False, other_senior, edited=age, body='\nBlocked-by: nifeos/r#2\n',
                items={'nifeos/r#2': open_item}))
            held_pair('waiting item', lambda age: listed_of(
                False, other_senior, edited=age, comments=[said('WAITING nifeos/r#2', 8, 30)],
                items={'nifeos/r#2': open_item}))
            held_pair('merge queue', lambda age: at_age(
                age, draft=False, merge_queue={'state': 'AWAITING_CHECKS'}))
            held_pair('nothing says what is next',
                      lambda age: listed_of({'minutes': 9}, edited=age))
            expect('standing three hours', got, {
                **{key: [] for key in got if key.endswith(' 179')},
                'fork 180': [row_of('it is from a fork', at='09:00')],
                'label needs-architect 180': [row_of(
                    'it has the label `needs-architect`', at='09:00')],
                'label needs-bench 180': [row_of(
                    'it has the label `needs-bench`', at='09:00')],
                'label parked 180': [row_of('it has the label `parked`', at='09:00')],
                'review 180': [row_of('its review is on the list', at='09:00')],
                'untrusted 180': [row_of('its author is not trusted', at='09:00')],
                'other host 180': [row_of('its owner line names another host', at='09:00')],
                'run on this host 180': [row_of('a run on this host holds it', at='09:00')],
                'body item 180': [row_of('it waits for `nifeos/r#2`', at='09:00')],
                'waiting item 180': [row_of('it waits for `nifeos/r#2`', at='09:00')],
                'merge queue 180': [row_of('it is in the merge queue or its checks run',
                                           at='09:00')],
                'nothing says what is next 180': [row_of('nothing says what is next',
                                                         at='09:00')],
            })

            expect('standing three hours: a waits lane is a task at 180',
                   (listed_of(edited=under), listed_of(edited=over)),
                   ([row_of('it waits for a senior that a pass starts', at='09:01', task=False)],
                    [row_of('it waits for a senior that a pass starts', at='09:00')]))

            baseline = listed_of(fork=True, edited=over)
            with_bot = listed_of(fork=True, edited=over, comments=[bot_said()])
            with_member = listed_of(fork=True, edited=over, comments=[recently])
            expect('standing three hours: a bot comment changes neither row nor since; a member '
                   'comment hides the lane',
                   (with_bot, with_member, with_bot == baseline),
                   (baseline, [], True))

            expect('standing three hours: a name that NAME refuses is never listed',
                   listed_of(fork=True, edited=over, repository='bad name/r'), [])

            # -- blockers of open work --

            blocker_checked = {'at': ago(minutes=5),
                               'activity': '2026-11-30T00:00:00Z -'}

            def blocker_comment(body, author=member, editor=None,
                                created='2026-12-01T10:00:00Z'):
                return {'body': body, 'createdAt': created,
                        'url': 'https://github.com/nifeos/r/pull/9#c1', 'author': author,
                        'lastEditedAt': None if editor is None else '2026-12-01T11:00:00Z',
                        'editor': editor}

            def blocker_draft(body='\nBlocked-by: nifeos/s#1\n', number=9, **fields):
                created = fields.pop('createdAt', None)
                fields.setdefault('branch', f'lane/{number}-x')
                node = idle_lane_of(body, number=number, **fields)
                if created is not None:
                    node['createdAt'] = created
                return node

            def blocker_refusals(gh, owner, name, number):
                return sum(1 for call in gh.calls
                           if call[-1] == 'query=' + shipped.deps.REFUSALS_QUERY
                           and f'owner={owner}' in call[:-1]
                           and f'name={name}' in call[:-1]
                           and f'number={number}' in call[:-1])

            def blocker_pass(world, gh=None, dry=False, at=now, opener=None, **policy):
                if at != now:
                    blocker_past = int((now - at).total_seconds() // 60) + 10
                    ran('8', minutes=blocker_past)
                    launch_row('ses_' + 'v' * 26, blocker_past)
                blocker_delta = int((at - now).total_seconds() // 60)
                idle_senior('z', pull_request='nifeos/r#9', minutes=30 - blocker_delta,
                            began=180 - blocker_delta)
                set_policy(**{'slots': 16, **policy})
                return once(gh=gh or Allowance(world=world), dry=dry, at=at, opener=opener)

            def blocker_no_seat(result):
                return (seated_in(result),
                        [part for part in result.parts if part.startswith('unblocks')])

            class blocker_answer:
                status = 200

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

                def read(self, size):
                    return b'{"start_new_work": false}'[:size]

            def blocker_opener(request, timeout):
                return blocker_answer()

            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked},
                         seats={'nifeos/s': {'at': ago(hours=2)}})
                seat_ran('1', 'nifeos/s', minutes=60, lane=False, started=120)
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker is started',
                       (seated_in(blocker_r), contents(brief_file('nifeos/s')),
                        'unblocks nifeos/s#1 for nifeos/r#9' in blocker_r.parts,
                        memory()['blockers']),
                       (['nifeos/s'],
                        brief_of('nifeos/s') + BLOCKER_BRIEF.format(
                            issues='nifeos/s#1 (for nifeos/r#9)'),
                        True, {'nifeos/s#1': {'at': stamp(now), 'seats': 1}}))

            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked},
                         seats={'nifeos/s': {'at': ago(hours=2)}})
                seat_ran('1', 'nifeos/s', minutes=60, lane=False, started=120)
                blocker_gh = Board(blocker_draft(
                    body='', comments=[blocker_comment('WAITING on nifeos/s#1 to merge')]),
                    world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker is started from a WAITING comment',
                       (seated_in(blocker_r), contents(brief_file('nifeos/s')),
                        'unblocks nifeos/s#1 for nifeos/r#9' in blocker_r.parts,
                        memory()['blockers']),
                       (['nifeos/s'],
                        brief_of('nifeos/s') + BLOCKER_BRIEF.format(
                            issues='nifeos/s#1 (for nifeos/r#9)'),
                        True, {'nifeos/s#1': {'at': stamp(now), 'seats': 1}}))

            blocker_got = []
            with lanes():
                blocker_world = World().add(
                    'nifeos/s', ready=[], assigned={1: {'labels': ('triaged',)}})
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World().add(
                    'nifeos/s', ready=[], assigned={1: {'labels': ('triaged',)}})
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(
                    body='', comments=[blocker_comment('WAITING on nifeos/s#1')]),
                    world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                only_row({'session': sid('7'), 'owner': 'o', 'lane': 'nifeos/s#1',
                          'pid': os.getpid()})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                state_with(queue=[dict(queued_entry('o'), lane='nifeos/s#1')])
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World().add('nifeos/r', ready=[1])
                remember(checked={'nifeos/r': blocker_checked})
                blocker_gh = Board(blocker_draft(body='\nBlocked-by: nifeos/r#1\n'),
                                   idle_lane_of(number=8, branch='lane/1-x'),
                                   world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                blocker_world.repos['nifeos/s']['native'] = {1: ['OPEN']}
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            expect('blocker with a live lane', blocker_got, [([], [])] * 6)

            with lanes():
                blocker_world = World().add('nifeos/r', ready=[1])
                remember(checked={'nifeos/r': blocker_checked})
                blocker_gh = Board(blocker_draft(body='\nBlocked-by: nifeos/r#1\n'),
                                   idle_lane_of(number=8, branch='lane/1-x', fork=True),
                                   world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker with a fork branch',
                       (seated_in(blocker_r),
                        'unblocks nifeos/r#1 for nifeos/r#9' in blocker_r.parts),
                       (['nifeos/r'], True))

            blocker_got = []
            blocker_edges = [('nifeos/a#2', 'nifeos/a#1', True),
                             ('nifeos/s#3', 'nifeos/a#2', True)]
            with lanes():
                blocker_world = World('nifeos/a', 'nifeos/s')
                blocker_world.repos['nifeos/a']['ready'] = [1, 2]
                blocker_world.repos['nifeos/s']['ready'] = [3]
                blocker_world.repos['nifeos/a']['edges'] = blocker_edges
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                                   world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                blocker_got.append(
                    (seated_in(blocker_r),
                     'nifeos/s#3 (for nifeos/r#9)' in (contents(
                         brief_file('nifeos/s')) or ''),
                     'unblocks nifeos/s#3 for nifeos/r#9' in blocker_r.parts))
            with lanes():
                blocker_world = World('nifeos/a', 'nifeos/s')
                blocker_world.repos['nifeos/a']['ready'] = [1, 2]
                blocker_world.repos['nifeos/s']['ready'] = [3]
                blocker_world.repos['nifeos/a']['edges'] = blocker_edges
                remember(checked={'nifeos/s': blocker_checked})
                only_row({'session': sid('7'), 'owner': 'o', 'lane': 'nifeos/a#2',
                          'pid': os.getpid()})
                blocker_gh = Board(blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                                   world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/a', 'nifeos/s')
                blocker_world.repos['nifeos/a']['ready'] = [1]
                blocker_world.repos['nifeos/a']['assigned'] = {2: {'assignees': ('m',)}}
                blocker_world.repos['nifeos/s']['ready'] = [3]
                blocker_world.repos['nifeos/a']['edges'] = blocker_edges
                remember(checked={'nifeos/a': blocker_checked,
                                  'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                                   world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            expect('blocker at the end of a chain', blocker_got,
                   [(['nifeos/s'], True, True), ([], []), ([], [])])

            with lanes():
                blocker_world = World().add(
                    'nifeos/a', ready=[1, 2],
                    edges=[('nifeos/a#2', 'nifeos/a#1', True),
                           ('nifeos/a#1', 'nifeos/a#2', True)])
                remember(checked={'nifeos/a': blocker_checked})
                blocker_gh = Board(blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                                   world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker circle', (blocker_r.code, seated_in(blocker_r)), (0, []))

            def blocker_cap_pass(world, draft, pull_body):
                world.pulls = [lane_pull(number=9, body=pull_body)]
                blocker_gh = Board(draft, world=world)
                return blocker_pass(world, gh=blocker_gh, unfinished_limit=1)

            blocker_got = []
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_r = blocker_cap_pass(
                    blocker_world, blocker_draft(),
                    '**Lane:** x\nBlocked-by: nifeos/s#1\n')
                blocker_got.append(blocker_no_seat(blocker_r))
            with lanes():
                blocker_world = World('nifeos/a', 'nifeos/s')
                blocker_world.repos['nifeos/a']['ready'] = [1, 2]
                blocker_world.repos['nifeos/s']['ready'] = [3]
                blocker_world.repos['nifeos/a']['edges'] = blocker_edges
                remember(checked={'nifeos/s': blocker_checked})
                blocker_r = blocker_cap_pass(
                    blocker_world, blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                    '**Lane:** x\nBlocked-by: nifeos/a#1\n')
                blocker_got.append(blocker_no_seat(blocker_r))
                blocker_chain_brief = 'nifeos/s#3 (for nifeos/r#9)' in (
                    contents(brief_file('nifeos/s')) or '')
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_node = blocker_draft(body='')
                blocker_node['body'] = '**Lane:** x'
                blocker_r = blocker_cap_pass(blocker_world, blocker_node, '**Lane:** x\n')
                blocker_got.append(blocker_no_seat(blocker_r))
            with lanes():
                blocker_world = World('nifeos/a', 'nifeos/s')
                blocker_world.repos['nifeos/a']['ready'] = [1, 2]
                blocker_world.repos['nifeos/s']['ready'] = [3]
                blocker_world.repos['nifeos/a']['edges'] = [
                    ('nifeos/a#2', 'nifeos/a#1', True),
                    ('nifeos/s#3', 'nifeos/a#2', False)]
                remember(checked={'nifeos/s': blocker_checked})
                blocker_r = blocker_cap_pass(
                    blocker_world, blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                    '**Lane:** x\nBlocked-by: nifeos/a#1\n')
                blocker_got.append(blocker_no_seat(blocker_r))
            with lanes():
                blocker_world = World('nifeos/a', 'nifeos/s')
                blocker_world.repos['nifeos/a']['ready'] = [1, 2, 3, 4]
                blocker_world.repos['nifeos/s']['ready'] = [5]
                blocker_world.repos['nifeos/a']['edges'] = [
                    ('nifeos/a#2', 'nifeos/a#1', True),
                    ('nifeos/a#3', 'nifeos/a#2', True),
                    ('nifeos/a#4', 'nifeos/a#3', True),
                    ('nifeos/s#5', 'nifeos/a#4', True)]
                remember(checked={'nifeos/s': blocker_checked})
                blocker_r = blocker_cap_pass(
                    blocker_world, blocker_draft(body='\nBlocked-by: nifeos/a#1\n'),
                    '**Lane:** x\nBlocked-by: nifeos/a#1\n')
                blocker_got.append(blocker_no_seat(blocker_r))
            expect('blocker at the cap', blocker_got,
                   [(['nifeos/s'], ['unblocks nifeos/s#1 for nifeos/r#9']),
                    (['nifeos/s'], ['unblocks nifeos/s#3 for nifeos/r#9']),
                    ([], []), ([], []), ([], [])])
            expect('blocker at the cap names the third issue', blocker_chain_brief, True)

            blocker_got = []
            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                blocker_world.repos['o/a']['fields'] = {
                    1: {'created': ago(hours=5), 'priority': 'Urgent'}}
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh, slots=2,
                                         seat_first=['o/a'])
                blocker_got.append(seated_in(blocker_r))
            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                blocker_world.add('o/c', ready=[], red={5: {}})
                blocker_world.repos['o/a']['fields'] = {
                    1: {'created': ago(hours=5), 'priority': 'Urgent'}}
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh, slots=2,
                                         seat_first=['o/a'])
                blocker_got.append(seated_in(blocker_r))
            expect('blocker before a new issue', blocker_got,
                   [['nifeos/s'], ['o/c']])

            blocker_got = []
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(
                    body='', comments=[blocker_comment('WAITING on nifeos/s#1',
                                                       author=stranger)]),
                    world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(
                    body='', comments=[blocker_comment('WAITING on nifeos/s#1',
                                                       author=member, editor=stranger)]),
                    world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(author=stranger), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(
                    body='', comments=[
                        blocker_comment('WAITING on nifeos/s#1', author=member,
                                        created='2026-12-01T10:00:00Z'),
                        blocker_comment('WAITING none', author=stranger,
                                        created='2026-12-01T11:00:00Z')]),
                    world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            expect('blocker named by a stranger', blocker_got,
                   [([], []), ([], []), ([], []),
                    (['nifeos/s'], ['unblocks nifeos/s#1 for nifeos/r#9'])])

            blocker_got = []
            with lanes():
                blocker_world = World().add('nifeos/s', ready=[], untriaged={1: {}})
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                blocker_world.repos['nifeos/s']['fields'] = {
                    1: {'labels': ['needs-bench']}}
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                blocker_world.repos['nifeos/s']['fields'] = {
                    1: {'body': 'Not before: 2026-12-02; later'}}
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World().add('nifeos/s', untrusted=(1,))
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(blocker_no_seat(blocker_pass(blocker_world, gh=blocker_gh)))
            expect('blocker that may not start', blocker_got, [([], [])] * 4)

            blocker_got = []
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(seated_in(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(seated_in(blocker_pass(
                    blocker_world, gh=blocker_gh, seat_skip=['nifeos/s'])))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(seated_in(blocker_pass(
                    blocker_world, gh=blocker_gh, seats_max=0)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked},
                         holds={'since': ago(days=3),
                                'repositories': {
                                    'nifeos/s': {'since': ago(days=3), 'issue': 7,
                                                 'tried': None}}})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_gh.items['nifeos/s#7'] = {'state': 'open', 'closed_at': None}
                blocker_got.append(seated_in(blocker_pass(blocker_world, gh=blocker_gh)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked},
                         starts=[ago(hours=1)] * 4)
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(seated_in(blocker_pass(
                    blocker_world, gh=blocker_gh, limit=5)))
            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_got.append(seated_in(blocker_pass(
                    blocker_world, gh=blocker_gh,
                    new_work_status='https://gateway.invalid/status',
                    opener=blocker_opener)))
            expect('blocker keeps the limits', blocker_got,
                   [['nifeos/s'], [], [], [], [], []])

            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_seats = []
                blocker_seen = []
                for blocker_at in (now, later(10), later(60), later(120),
                                   later(24 * 60 + 61)):
                    if blocker_at == later(120):
                        blocker_kept = memory()
                        blocker_kept['checked']['nifeos/s'] = {
                            'at': stamp(later(115)),
                            'activity': '2026-11-30T00:00:00Z -'}
                        with open(os.path.join(folder(module), 'pass.json'), 'w',
                                  encoding='utf-8') as blocker_file:
                            json.dump(blocker_kept, blocker_file)
                    blocker_r = blocker_pass(blocker_world, gh=blocker_gh, at=blocker_at)
                    blocker_seats.append(seated_in(blocker_r))
                    blocker_seen.append(memory().get('blockers'))
                expect('blocker seats twice',
                       (blocker_seats, blocker_seen),
                       ([['nifeos/s'], [], ['nifeos/s'], [], ['nifeos/s']],
                        [{'nifeos/s#1': {'at': stamp(now), 'seats': 1}},
                         {'nifeos/s#1': {'at': stamp(now), 'seats': 1}},
                         {'nifeos/s#1': {'at': stamp(later(60)), 'seats': 2}},
                         {'nifeos/s#1': {'at': stamp(later(60)), 'seats': 2}},
                         {'nifeos/s#1': {'at': stamp(later(24 * 60 + 61)),
                                         'seats': 1}}]))

            blocker_got = []
            for blocker_bad in (
                    [], {'nifeos/s#1': {'at': 'x', 'seats': 1}},
                    {'nifeos/s#1': {'at': stamp(now), 'seats': 0}},
                    {'nifeos/s#1': {'at': stamp(now), 'seats': True}},
                    {'nifeos/s#1': {'seats': 1}}):
                with lanes():
                    remember(blockers=blocker_bad)
                    blocker_before = read('pass.json')
                    blocker_world = World('nifeos/s')
                    blocker_r = blocker_pass(blocker_world)
                    blocker_got.append(
                        (blocker_r.code,
                         'cannot parse: not the record of a pass' in blocker_r.err,
                         read('pass.json') == blocker_before))
            expect('blocker blockers of another shape', blocker_got,
                   [(1, True, True)] * 5)

            with lanes():
                blocker_first = World().add('nifeos/s', ready=[])
                blocker_first.trust_fails = True
                blocker_node = blocker_draft(body='')
                blocker_node['body'] = '**Lane:** x'
                blocker_gh = Board(blocker_node, world=blocker_first)
                blocker_first_r = blocker_pass(blocker_first, gh=blocker_gh)
            with lanes():
                blocker_second = World().add('nifeos/s', ready=[])
                blocker_gh = Board(world=blocker_second)
                blocker_second_r = blocker_pass(blocker_second, gh=blocker_gh)
            expect('blocker reads: no item named',
                   (blocker_first_r.gh.calls == blocker_second_r.gh.calls,
                    blocker_first.waiting_reads == 0,
                    not any(part.startswith('unblock-unread')
                            for part in blocker_first_r.parts + blocker_second_r.parts)),
                   (True, True, True))

            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker reads: one named issue',
                       (blocker_world.waiting_reads,
                        blocker_refusals(blocker_gh, 'nifeos', 's', 1)),
                       (1, 1))

            with lanes():
                blocker_world = World().add('o/s', ready=list(range(1, 9)))
                blocker_world.repos['o/s']['native'] = {
                    number: ['OPEN'] for number in range(1, 9)}
                remember(checked={'o/s': blocker_checked})
                blocker_body = ('\nBlocked-by: o/s#1 o/s#2 o/s#3 o/s#4 o/s#5 o/s#6 o/s#7 '
                                'o/s#8\n')
                blocker_gh = Board(blocker_draft(body=blocker_body), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker reads: eight refused cost five',
                       (seated_in(blocker_r), blocker_world.waiting_reads,
                        sum(1 for call in blocker_r.gh.calls
                            if call[-1] == 'query=' + shipped.deps.REFUSALS_QUERY)),
                       ([], 1, 5))

            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                blocker_world.trust_fails = 1
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker unread: trust',
                       (any(part.startswith('unblock-unread') for part in blocker_r.parts),
                        'o/a' in seated_in(blocker_r), blocker_r.code),
                       (True, True, 0))

            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                blocker_world.repos['nifeos/s']['closers'] = {1: None}
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker unread: test four',
                       (any(part.startswith('unblock-unread 1 (nifeos/s#1')
                            for part in blocker_r.parts),
                        'o/a' in seated_in(blocker_r), blocker_r.code),
                       (True, True, 0))

            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(comments=[], draft=False),
                                   world=blocker_world)
                blocker_node = next(one for one in blocker_world.lanes
                                    if one['number'] == 9)
                blocker_node['comments'] = {'nodes': [None]}
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker unread: null comment',
                       (any(part.startswith('unblock-unread') for part in blocker_r.parts),
                        'o/a' in seated_in(blocker_r), blocker_r.code),
                       (True, True, 0))

            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                blocker_world.waiting_fails = True
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker unread: graph',
                       (any(part.startswith('unblock-unread') for part in blocker_r.parts),
                        'o/a' in seated_in(blocker_r), blocker_r.code),
                       (True, True, 0))

            with lanes():
                blocker_world = World('nifeos/s', 'o/a')
                remember(checked={'nifeos/s': blocker_checked})
                blocker_gh = Board(
                    blocker_draft(),
                    blocker_draft(body='', number=8, draft=False),
                    world=blocker_world)
                blocker_node = next(one for one in blocker_world.lanes
                                    if one['number'] == 8)
                blocker_node['repository'] = {'nameWithOwner': 'nifeos/s'}
                del blocker_node['headRefName']
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker unread: chain ends',
                       (any(part.startswith('unblock-unread') for part in blocker_r.parts),
                        'o/a' in seated_in(blocker_r), blocker_r.code,
                        not any(part.startswith('unblocks') for part in blocker_r.parts)),
                       (True, True, 0, True))

            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                seat_ran('1', 'nifeos/s', minutes=10, lane=False, started=120)
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_r = blocker_pass(blocker_world, gh=blocker_gh)
                expect('blocker rests after an ended seat',
                       blocker_no_seat(blocker_r), ([], []))

            with lanes():
                blocker_world = World('nifeos/s')
                remember(checked={'nifeos/s': blocker_checked})
                set_policy(slots=16)
                blocker_gh = Board(blocker_draft(), world=blocker_world)
                blocker_before = read('pass.json')
                blocker_r = passing(blocker_gh, dry=True)
                blocker_lines = blocker_r.lines[:-1]
                expect('blocker dry run',
                       ([line for line in blocker_lines
                         if line in ('unblocks nifeos/s#1 for nifeos/r#9',
                                     'would seat nifeos/s (nifeos/s#1)')],
                        read('pass.json') == blocker_before,
                        seated_in(blocker_r)),
                       (['unblocks nifeos/s#1 for nifeos/r#9',
                         'would seat nifeos/s (nifeos/s#1)'],
                        True, []))

            # -- the `ORCHESTRATOR` lines of an ended sweep --

            def report(*lines):
                """The summary of the sweep `previous` that said `lines` last."""
                return f'session {previous}\nexit 0\nlog /l\n\n' + ''.join(
                    line + '\n' for line in lines)

            def orchestrator_parts(result):
                return [part for part in result.parts if part.startswith('orchestrator')]

            two = ('**ORCHESTRATOR https://github.com/o/r/pull/1 a credential**',
                   '- ORCHESTRATOR https://github.com/o/r/pull/2 a bench session',
                   'The ORCHESTRATOR lines are above.')
            with lanes(seniors=False):
                ran('w', agent='shepherd', summary=report(*two))
                r = passing(Board())
                got = [orchestrator_parts(r), memory().get('sweep_counted')]
                got.append(orchestrator_parts(passing(Board(), at=later(1))))
            expect('orchestrator lines counted once', got,
                   [[f'orchestrator 2 ({previous})'], previous, []])

            with lanes(seniors=False):
                ran('w', agent='shepherd', summary=report('nothing to say'))
                r = passing(Board())
                expect('orchestrator lines, none',
                       (orchestrator_parts(r), memory().get('sweep_counted')), ([], previous))

            with lanes(seniors=False):
                ran('w', agent='shepherd', status='running', ended=None, exit=None,
                    summary=report(*two))
                with held(junior.session_path(previous, '.lock')):
                    r = passing(Board())
                expect('orchestrator lines of a running sweep',
                       (orchestrator_parts(r), memory().get('sweep_counted')), ([], None))

            with lanes(seniors=False):
                ran('w', agent='shepherd', summary=report(*two))
                before = read('pass.json')
                r = passing(Board(), dry=True)
                expect('orchestrator lines in a dry run',
                       (orchestrator_parts(r), read('pass.json') == before),
                       ([f'orchestrator 2 ({previous})'], True))

            with lanes(seniors=False):
                remember(sweep_counted=7)
                r = passing(Board())
                expect('orchestrator pass.json malformed', (r.code, r.commands.calls), (1, []))

            # -- the Opus seniors --

            def opus_starts_in(result):
                return [call for call in result.commands.calls
                        if call[2] == 'start' and junior.CLAUDE_OPUS in call]

            def opus_parts(result):
                return [part for part in result.parts
                        if part.startswith(('opus', 'claude-', 'github-'))]

            plan_wait = said('WAITING plan-review x', 10, 30, number=2)

            def secure(number=3, **changes):
                '''An Opus lane with an answered plan review.'''
                return lane(number, **dict({'security': False, 'stated': 'Security: yes',
                                            'comments': [plan_wait], 'reviews': [reviewed()]},
                                           **changes))

            def labelled(number=3, **changes):
                return secure(number, **dict({'stated': None, 'labels': ['security']}, **changes))

            def sonnet_lane(number=5):
                return lane(number)


            got = []
            for bound_of in (None, 0):
                with lanes(claude_seniors=bound_of):
                    empty = Board()
                    passing(empty)
                for one in (secure(), labelled()):
                    with lanes(claude_seniors=bound_of):
                        gh = Board(one)
                        r = passing(gh)
                        def without_members(reads):
                            return [args for args in reads
                                    if args[:2] != ('api', '--paginate')]
                        got.append((r.commands.calls, entries(), opus_parts(r),
                                    without_members(gh.reads) == without_members(empty.reads),
                                    gh.posts))
            expect('opus at a bound of 0', got, [([], {}, [], True, [])] * 4)

            got = {}
            for case, one in (
                    ('no wait line', secure(comments=[], reviews=[])),
                    ('unanswered', secure(reviews=[])),
                    ('a stranger reviews', secure(reviews=[reviewed(author=stranger)])),
                    ('unknown junior', secure(comments=[said(
                        f'WAITING junior {sid("f")} on {sonnet_pr}', 10, 30)])),
                    ('ask', secure(comments=[plan_wait, said('Ask: which?', 10, 40)])),
                    ('held', labelled(labels=['security', 'needs-architect'])),
                    ('bench', labelled(labels=['security', 'needs-bench'])),
                    ('fork', secure(fork=True)), ('ready', secure(draft=False)),
                    ('untrusted author', secure(author=stranger)),
                    ('not security', secure(stated='Security: no')),
                    ('both lines', secure(stated='Security: yes\nSecurity: no')),
                    ('a sentence', secure(stated='It is not Security: yes work.')),
                    ('another owner', secure(owner='claude-code@h/y'))):
                with lanes(claude_seniors=1):
                    gh = Board(one)
                    r = passing(gh)
                    got[case] = (len(starts_of(r)), len(gh.edits), r.code)
            expect('opus not due', got, dict.fromkeys(got, (0, 0, 0)))

            def waits(line, body='', comments=(), **changes):
                '''An Opus lane whose `WAITING` line is `line`, with `body` added to its body.'''
                first = [] if line is None else [said(f'WAITING {line}', 9, 30)]
                one = secure(comments=[*first, *comments], reviews=[], **changes)
                one['body'] += body
                return one

            hour = ago(minutes=60)
            ran_out = {name: merged() for name in
                       ('nifeos/r#2', 'nifeos/r#3', 'o/r#2',
                        *(f'nifeos/r#{number}' for number in range(11, 22)))}
            first_six = ' and '.join(f'nifeos/r#{number}' for number in range(11, 17))
            last_five = ' '.join(f'nifeos/r#{number}' for number in range(17, 22))
            got = {}
            for case, one, items in (
                    ('open', waits('nifeos/r#2'), {'nifeos/r#2': open_item}),
                    ('closed unmerged', waits('nifeos/r#2'), {'nifeos/r#2': {
                        'state': 'closed', 'closed_at': hour,
                        'pull_request': {'merged_at': None}}}),
                    ('not planned', waits('nifeos/r#2'), {'nifeos/r#2': closed('not_planned')}),
                    ('closed by a stranger', waits('nifeos/r#2'),
                     {'nifeos/r#2': closed(closer=stranger)}),
                    ('closed by nobody', waits('nifeos/r#2'),
                     {'nifeos/r#2': closed(closer=None)}),
                    ('another word', waits('nifeos/r#2 on the bumps'), ran_out),
                    ('another organization', waits('o/r#2 to merge'), ran_out),
                    ('itself', waits(sonnet_pr), ran_out),
                    ('eleven items', waits(first_six, f'\nBlocked-by: {last_five}\n'), ran_out),
                    ('blocked-by open', waits('nifeos/r#2', '\nBlocked-by: nifeos/s#4\n'),
                     {**ran_out, 'nifeos/s#4': open_item}),
                    ('held on', waits('nifeos/r#2', '\nHeld on a ruling.\n'), ran_out),
                    ('ask', waits('nifeos/r#2', comments=[said('Ask: which?', 10, 40)]), ran_out),
                    ('another owner', waits('nifeos/r#2', owner='claude-code@h/y'), ran_out),
                    ('a stranger waits', waits(None, comments=[
                        said('WAITING nifeos/r#2', 9, 30, author=stranger)]), ran_out)):
                with lanes(claude_seniors=1):
                    gh = Board(one)
                    gh.items.update(items)
                    r = passing(gh)
                    got[case] = (len(starts_of(r)), len(gh.edits), r.code)
            expect('opus wait still holds', got, dict.fromkeys(got, (0, 0, 0)))

            got = []
            for item in (merged(), open_item):
                with lanes():
                    gh = Board(lane(comments=[stop_comment,
                                              said('WAITING nifeos/r#2', 10, 30)]))
                    gh.items['nifeos/r#2'] = item
                    r = passing(gh)
                    got.append((len(sonnet_starts_in(r)),
                                entries().get(sonnet_key, {}).get('event')))
            expect('sonnet ended wait', got, [(1, f'wait nifeos/r#2 {hour}'), (0, None)])

            def proofs(item, reader=True):
                '''`(the answer of the Opus proof, of the Sonnet one, the reads of items)` on the
                node that `read` gives over a stand-in `run`, without its reader if not
                `reader`.'''
                proof = junior.load_sonnet_fallback()
                sweep = junior.load_beside('stale_lanes', junior.STALE_LANES_PATH)
                sweep.wait_author_trusted = sweep.review_author_trusted = (
                    lambda author: author == member)
                classes = junior.load_beside('senior_model', junior.SENIOR_MODEL_PATH)
                security = junior.load_beside('security_senior', junior.SECURITY_SENIOR_PATH)
                answers, reads = [], []
                for one in (waits('nifeos/r#2'),
                            lane(comments=[stop_comment, said('WAITING nifeos/r#2', 10, 30)])):
                    one['state'] = 'OPEN'
                    for key in ('labels', 'files', 'closingIssuesReferences'):
                        found = one.get(key, {'nodes': []})['nodes']
                        one[key] = {'totalCount': len(found), 'nodes': found}

                    def run(*args, one=one):
                        if args[:2] == ('api', 'graphql'):
                            return json.dumps({'data': {'repository': {'pullRequest': one}}})
                        reads.append(args[-1])
                        if item is None:
                            raise junior.Failure('gh: no item')
                        return json.dumps(item)

                    node = proof.read(sonnet_pr, run)
                    if not reader:
                        del node['item_end'], node['pull_request']
                    try:
                        if not answers:
                            answers.append(security.refusal(
                                node, sonnet_pr, proof, sweep, sweep.wait_author_trusted, classes,
                                lambda session: 'unknown'))
                        else:
                            answers.append(proof.refusal(
                                node, sonnet_pr, sweep, sweep.wait_author_trusted,
                                lambda session: 'unknown'))
                    except junior.Failure as err:
                        answers.append(str(err))
                return (*answers, reads)

            asked_for = ['repos/nifeos/r/issues/2'] * 2
            stands = 'it waits on nifeos/r#2'
            expect('launcher proofs of a named wait',
                   [proofs(merged()), proofs(open_item), proofs(None), proofs(merged(), False)],
                   [(None, None, asked_for), (stands, stands, asked_for),
                    ('gh: no item', 'gh: no item', asked_for), (stands, stands, [])])

            did_not_start = 'Claude Code did not start the senior-engineer: x'

            def refusal_of(bound_of, minutes, model=junior.CLAUDE_OPUS, after=None,
                           summary=f'launcher error: {did_not_start}', refused=False):
                '''A pass after a Claude senior that did not start `minutes` ago, `after` being how
                long ago a later one ran: `(Claude starts, seats, parts)`.'''
                with lanes(5, claude_seniors=bound_of):
                    senior_ran('q', tree, model, minutes, code='launcher error', summary=summary)
                    if after is not None:
                        senior_ran('s', tree, model, after)
                    gh = Board(secure(3), secure(4), sonnet_lane(), world=World('o/r'))
                    calls = {('start', tree): refuse('nope')} if refused else {}
                    r = passing(gh, Commands(calls))
                    claude = opus_starts_in(r) + sonnet_starts_in(r)
                    seats = [call for call in starts_of(r) if '--repository' in call]
                    return len(claude), len(seats), opus_parts(r), gh.edits

            rests = [f'claude-rests 1 ({did_not_start})']
            expect('opus subscription refused',
                   [refusal_of(2, 10), refusal_of(2, 10, junior.CLAUDE_SONNET),
                    refusal_of(2, 10, summary='\n')],
                   [(0, 1, rests, []), (0, 1, rests, []),
                    (0, 1, ['claude-rests 1 (no reason given)'], [])])
            # -- the asks about a Sonnet senior --

            asks = junior.load_beside('orchestrator_asks', os.path.join(
                os.path.dirname(os.path.abspath(__file__)), 'orchestrator_asks.py'))
            stop_event = 'stop 2026-12-01T10:00:00Z'
            review_url = 'https://github.com/nifeos/r/pull/3#r9'
            gone = os.path.join(checkouts_real, 'gone')
            security_reasons = {
                'security-label': 'it carries the security label',
                'security-issue': 'its issue is nifeos/agent_workflow#156, a security lane',
                'security-file': 'it changes script/hooks/x, which the security test lists',
                'security-body': 'its body says Security: yes'}
            refusals = dict(security_reasons, **{'class-line': (
                'its body has no Security: no line; apply the test in script/senior_model, then '
                'add the line'), 'list': (
                'it has more files than one read shows')})

            def refusing(message):
                return Commands({('start', tree): refuse(message)})

            def refused_for(key):
                return refusing('sonnet senior refused: ' + refusals[key])

            def both(text, name=sonnet_pr):
                """The two writes of one ask."""
                return [('comment', name, text), ('label', name, 'blocked')]

            def told(gh):
                """The causes of the asks that `gh` was sent, by their `Cause:` lines; a text
                that is no cause stands for itself."""
                by_text = {asks.cause_text(kind, key): key
                           for kind in asks.NAMES for key in asks.CAUSES}
                found = [re.search(r'^Cause: (.*)\.$', one[2], re.MULTILINE)[1]
                         for one in gh.posts if one[0] == 'comment']
                return [by_text.get(text, text) for text in found]

            def ruled(gh, minute=10, author=member, number=3):
                """The lane with a ruling after its ask, as it is put back on the board."""
                return [*gh.comments_of(number),
                        said('Ruling: B.', 12, minute, author=author, number=7)]

            def put_back(gh, comments=None, labels=(), reviews=()):
                gh.put(lane(comments=gh.comments_of() if comments is None else comments,
                            labels=labels, reviews=reviews))

            worktree_text = """Ask: how does this lane go on, since an unattended pass cannot start its Claude Sonnet senior?

Standing rulings: `skills/queue/SKILL.md` and any earlier ruling here; they do not say how this lane goes on after this event.

Background: the lane has a `STOP sonnet-fallback` that is due, and nothing else moves it. A pass tries again once a `Ruling:` answers this comment. It does not ask twice about one cause of one event.

Cause: the host that runs the pass has no worktree of the lane.

Event: `stop 2026-12-01T10:00:00Z`.

Options:
- A. Clear the cause, then post the ruling, and a pass starts the Sonnet senior. For a missing security line, apply the test in `script/senior_model` of nifeos/agent_workflow first, and add the line only when it passes. Cost to reverse: one edit of the body.
- B. A person takes the lane over, and puts the new owner on the owner line before the ruling is posted. Cost to reverse: nothing outside this pull request.
- C. Close the pull request. Cost to reverse: reopening it.

Recommendation: A, because the work so far stays and only this cause holds it.
"""
            file_text = """Ask: how does this lane go on, since an unattended pass cannot start its Claude Sonnet senior?

Fails the two-way test: security and trust; only a person starts the senior of a security lane.

Standing rulings: `skills/queue/SKILL.md` and any earlier ruling here; they do not say how this lane goes on after this event.

Background: the lane has a `STOP sonnet-fallback` that is due, and nothing else moves it. A pass tries again once a `Ruling:` answers this comment. It does not ask twice about one cause of one event.

Cause: the lane changes a file that the security test lists.

Event: `stop 2026-12-01T10:00:00Z`.

Options:
- A. Clear the cause, then post the ruling, and a pass starts the Sonnet senior. For a missing security line, apply the test in `script/senior_model` of nifeos/agent_workflow first, and add the line only when it passes. Cost to reverse: one edit of the body.
- B. A person takes the lane over, and puts the new owner on the owner line before the ruling is posted. Cost to reverse: nothing outside this pull request.
- C. Close the pull request. Cost to reverse: reopening it.

Recommendation: B, because the Sonnet senior may not have a security lane.
"""
            got, want = {}, {}
            for key in asks.CAUSES:
                with lanes(seniors=key != 'worktree'):
                    if key == 'worktree':
                        senior_ran(worktree=gone)
                    gh = Board(lane())
                    commands = [Commands()]
                    if key in refusals:
                        commands = [refused_for(key)]
                    elif key == 'starts':
                        commands = [refusing('nope') for _ in range(3)]
                    if key == 'runs':
                        passing(gh)
                        sonnet_ran('s')
                        sonnet_ran('t')
                        results = [passing(gh, at=later(61))]
                    else:
                        results = [passing(gh, one, at=later(61 * index))
                                   for index, one in enumerate(commands)]
                    named = any('needs-architect' in str(part)
                                for call in (*gh.posts, *gh.calls) for part in call)
                    got[key] = (gh.posts, sonnet_parts(results[-1])[-1], named, gh.unexpected)
                    want[key] = (both(asks.sonnet_text(key, stop_event, False)),
                                 f'asked 1 ({sonnet_pr} {key})', False, [])
            expect('ask each cause', got, want)
            expect('ask whole text', (got['worktree'][0][0][2], got['security-file'][0][0][2]),
                   (worktree_text, file_text))
            expect('ask with the two-way line is whole for the gate',
                   shipped.ruling.lacks(got['security-file'][0][0][2], True), [])

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                gh.poster = stranger
                for minutes in (0, 61, 122):
                    passing(gh, at=later(minutes))
                expect('ask of an untrusted host once', (told(gh), gh.unexpected),
                       (['worktree'], []))

            classes = junior.load_beside('senior_model', junior.SENIOR_MODEL_PATH)

            def reason_of(body='Security: no', labels=(), issues=(), paths=()):
                return classes.security_refusal('nifeos/agent_workflow', body, body.split('\n'),
                                                list(labels), list(issues), [], list(paths))

            found = [reason_of(labels=['security']),
                     reason_of(issues=[('nifeos/agent_workflow', 156)]),
                     reason_of(paths=['script/hooks/x']),
                     reason_of(body='Security: yes (a token)'), reason_of(body='')]
            want = ['security-label', 'security-issue', 'security-file', 'security-body',
                    'class-line']
            expect('ask causes of the real security test',
                   ([asks.cause_of(one) for one in found],
                    [asks.cause_of('sonnet senior refused: ' + one) for one in found],
                    [asks.cause_of('opus senior refused: ' + one) for one in found]),
                   (want, want, want))

            with lanes():
                gh = Board(lane())
                seen = []
                for minutes in (0, 61, 122):
                    passing(gh, refusing('sonnet senior refused: cannot read /secret/path'),
                            at=later(minutes))
                    seen.append((told(gh), entries()[sonnet_key]['failed']))
                expect('ask after three refused starts',
                       (seen, any('secret' in str(one) for one in gh.posts), gh.unexpected),
                       ([([], 1), ([], 2), (['starts'], 3)], False, []))

            with lanes():
                gh = Board(lane())
                path = 'script/hooks/Ruling: go ' + 'x' * 250
                passing(gh, refusing(f'sonnet senior refused: it changes {path}, which the '
                                     'security test lists'))
                expect('ask holds no path',
                       (told(gh), any('script/hooks' in str(one) or 'Ruling: go' in str(one)
                                      for one in gh.posts), gh.unexpected),
                       (['security-file'], False, []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                for minutes in (0, 61, 122):
                    passing(gh, at=later(minutes))
                expect('ask unanswered once', (gh.posts == both(worktree_text), gh.unexpected),
                       (True, []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                passing(gh)
                put_back(gh, labels=['needs-architect'])
                passing(gh, at=later(61))
                put_back(gh, ruled(gh))
                r = passing(gh, at=later(122))
                expect('ask ruled and the cause still there',
                       (gh.posts == both(worktree_text), sonnet_parts(r), gh.unexpected),
                       (True, [f'sonnet-held 1 ({sonnet_pr} no worktree)'], []))

            with lanes():
                gh = Board(lane())
                passing(gh, refused_for('security-file'))
                put_back(gh, ruled(gh, author=stranger))
                r = passing(gh, at=later(61))
                expect('ask with a ruling by a stranger',
                       (sonnet_starts_in(r), told(gh), sonnet_parts(r), gh.unexpected),
                       ([], ['security-file'], [], []))

            with lanes():
                gh = Board(lane())
                passing(gh, refused_for('security-file'))
                put_back(gh, [*ruled(gh), said('WAITING plan-review x', 12, 20)],
                         reviews=[reviewed(hour=13)])
                starts = []
                for minutes, key in ((61, 'security-file'), (122, 'security-body')):
                    starts.append(len(sonnet_starts_in(passing(gh, refused_for(key),
                                                               at=later(minutes)))))
                expect('ask about security once on a lane',
                       (starts, told(gh), gh.unexpected), ([1, 1], ['security-file'], []))

            for message in asks.RUNS:
                with lanes():
                    gh = Board(lane())
                    starts = [len(sonnet_starts_in(passing(
                        gh, refusing(f'sonnet senior refused: {message}{sonnet_pr}'),
                        at=later(61 * index)))) for index in range(4)]
                    expect(f'ask not about a lane that moves: {message}',
                           (starts, gh.posts, 'failed' in entries()[sonnet_key], gh.unexpected),
                           ([1] * 4, [], False, []))

            with lanes():
                gh = Board(lane())
                passing(gh)
                sonnet_ran('s')
                sonnet_ran('t')
                passing(gh, at=later(61))
                put_back(gh, ruled(gh))
                starts = [len(sonnet_starts_in(passing(gh, at=later(62))))]
                senior_ran('u', tree, junior.CLAUDE_SONNET, -63)
                senior_ran('v', tree, junior.CLAUDE_SONNET, -63)
                r = passing(gh, at=later(123))
                asked_of = [told(gh)]
                held_part = sonnet_parts(r)
                put_back(gh, [*gh.comments_of(), said('WAITING plan-review x', 12, 20)],
                         reviews=[reviewed(hour=13)])
                starts.append(len(sonnet_starts_in(passing(gh, at=later(124)))))
                senior_ran('y', tree, junior.CLAUDE_SONNET, -125)
                senior_ran('z', tree, junior.CLAUDE_SONNET, -125)
                passing(gh, at=later(185))
                asked_of.append(told(gh))
                expect('ask about the runs again only for a new event',
                       (starts, held_part, asked_of, gh.unexpected),
                       ([1, 1], [f'sonnet-held 1 ({sonnet_pr} 2 runs did not move it)'],
                        [['runs'], ['runs', 'runs']], []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                passing(gh)
                put_back(gh, ruled(gh))
                os.remove(os.path.join(folder(module), 'pass.json'))
                r = passing(gh, at=later(61))
                expect('ask known without pass.json',
                       (told(gh), sonnet_parts(r), gh.unexpected),
                       (['worktree'], [f'sonnet-held 1 ({sonnet_pr} no worktree)'], []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                copied = said(worktree_text, 11, author=stranger)
                gh = Board(lane(comments=[stop_comment, copied]))
                passing(gh)
                expect('ask of a stranger does not count',
                       (gh.posts == both(worktree_text), gh.unexpected), (True, []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                gh.refuse_comment = 'boom'
                r = passing(gh)
                first = (sonnet_parts(r)[-1], [one[0] for one in gh.posts],
                         'asked' in entries()[sonnet_key])
                gh.refuse_comment = None
                passing(gh, at=later(59))
                early = len(gh.posts)
                passing(gh, at=later(61))
                expect('ask with the comment refused',
                       (first, early, [one[0] for one in gh.posts], gh.unexpected),
                       ((f'ask-failed 1 ({sonnet_pr} boom)', ['comment'], False), 1,
                        ['comment', 'comment', 'label'], []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                gh.interrupt = True
                try:
                    passing(gh)
                    interrupted = False
                except KeyboardInterrupt:
                    interrupted = True
                first = (interrupted, list(gh.posts), 'asked' in entries()[sonnet_key])
                passing(gh, at=later(61))
                expect('ask interrupted before the comment',
                       (first, gh.posts == both(worktree_text), gh.unexpected),
                       ((True, [], False), True, []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                gh.refuse_label = 'boom'
                r = passing(gh)
                first = (sonnet_parts(r)[1:], entries()[sonnet_key].get('asked'))
                for minutes in (61, 122):
                    passing(gh, at=later(minutes))
                expect('ask with the label refused',
                       (first, [one[0] for one in gh.posts], gh.unexpected),
                       (([f'ask-label-failed 1 ({sonnet_pr} boom)',
                          f'asked 1 ({sonnet_pr} worktree)'], 'worktree'),
                        ['comment', 'label'], []))

            class Changed(Board):
                """A board that changes between its search and the read of one lane."""

                change = None

                def sonnet_read(self, args):
                    if 'query=' + proof_query in args:
                        self.change(self)
                    return super().sonnet_read(args)

            def read_fails(_gh):
                raise junior.Failure('gh: no')

            posted_ask = said(worktree_text, 11)
            got, want = {}, {}
            for case, change, bound_of, parts in (
                    ('owner', lambda gh: gh.put(lane(owner='claude-code@h/y')), None, []),
                    ('ready', lambda gh: gh.put(lane(draft=False)), None, []),
                    ('ask', lambda gh: gh.put(lane(comments=[stop_comment, posted_ask])), None,
                     []),
                    ('read', read_fails, None, [f'ask-failed 1 ({sonnet_pr} gh: no)'])):
                with lanes(seniors=False, claude_seniors=bound_of):
                    senior_ran(worktree=gone)
                    gh = Changed(lane())
                    gh.change = change
                    r = passing(gh)
                    got[case] = (any('query=' + proof_query in call for call in gh.reads)
                                 or case == 'read', gh.posts, sonnet_parts(r)[1:],
                                 gh.unexpected)
                    want[case] = (True, [], parts, [])
            expect('ask read again before the post', got, want)

            with lanes(seniors=False):
                for number in range(3, 8):
                    senior_ran(str(number), gone, pull_request=f'nifeos/r#{number}')
                gh = Board(*(lane(number) for number in range(3, 8)))

                def asked_and_capped(result):
                    return [part for part in sonnet_parts(result) if part.startswith('ask')]

                first = asked_and_capped(passing(gh))
                second = asked_and_capped(passing(gh, at=later(61)))
                expect('ask at most three in a pass', (first, second, gh.unexpected),
                       ([*(f'asked 1 (nifeos/r#{n} worktree)' for n in (3, 4, 5)),
                         *(f'ask-cap 1 (nifeos/r#{n})' for n in (6, 7))],
                        [f'asked 1 (nifeos/r#{n} worktree)' for n in (6, 7)], []))

            got = {}
            for case in ('launcher error', 'queued', 'timeout', 'no waiter output'):
                with lanes():
                    if case == 'no waiter output':
                        gh, state = junior_ended()
                    else:
                        gh = Board(lane())
                    if case == 'launcher error':
                        passing(gh)
                        for name in ('s', 't', 'u'):
                            sonnet_ran(name, 'launcher error')
                    starts = 0
                    for index in (1, 2, 3):
                        commands = Commands()
                        if case == 'queued':
                            commands = Commands({('start', tree): lambda argv: (
                                0, 'orchestrator: queued 1 (slots)\n', '', False)})
                        elif case == 'timeout':
                            commands = Commands({('start', tree): lambda argv: (0, '', '', True)})
                        elif case == 'no waiter output':
                            commands = returning(wait=lambda argv: (1, '', '', False))
                        r = passing(gh, commands, at=later(61 * index))
                        starts += len(sonnet_starts_in(r)) + sum(
                            'no waiter output' in part for part in sonnet_parts(r))
                    got[case] = (starts, gh.posts, 'failed' in entries()[sonnet_key],
                                 gh.unexpected)
            expect('ask not about these outcomes', got, dict.fromkeys(got, (3, [], False, [])))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                gh = Board(lane())
                before = read('pass.json')
                r = passing(gh, dry=True)
                expect('ask in a dry run',
                       ([line for line in r.lines if line.startswith('would ask')], gh.posts,
                        read('pass.json') == before, gh.unexpected),
                       ([f'would ask {sonnet_pr} worktree'], [], True, []))

            got = []
            for bad in ('x', True, -4):
                with lanes():
                    os.makedirs(folder(module), exist_ok=True)
                    with open(os.path.join(folder(module), 'pass.json'), 'w',
                              encoding='utf-8') as f:
                        json.dump({'hand_offs': {}, 'starts': [], 'sonnets': {sonnet_key: {
                            'event': stop_event, 'since': ago(hours=2), 'at': ago(hours=2),
                            'failed': bad}}}, f)
                    gh = Board(lane())
                    r = passing(gh, refusing('nope'))
                    got.append((r.code, gh.posts, entries()[sonnet_key]['failed'],
                                gh.unexpected))
            expect('ask with a malformed count', got, [(0, [], 1, [])] * 3)

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                ran('e', ended='x y')
                gh = Board(lane(comments=[stop_comment, said(
                    f'WAITING junior-start {sid("e")} on {sonnet_pr}', 10, 30)]))
                r = passing(gh)
                expect('ask with an event that is not published',
                       (gh.posts, sonnet_parts(r)[1:], gh.unexpected),
                       ([], [f'ask-failed 1 ({sonnet_pr} no event)'], []))

            with lanes(seniors=False):
                senior_ran(worktree=gone)
                ran('e', status='running', ended=None, summary=None, exit=None)
                gh = Board(lane(comments=[stop_comment, said(
                    f'WAITING junior-start {sid("e")} on {sonnet_pr}', 10, 30)]))
                for minutes in (0, 61, 122):
                    passing(gh, at=later(minutes))
                text = gh.posts[0][2] if gh.posts else ''
                expect('ask after a junior whose launcher died',
                       (gh.posts == both(text), f'Event: `junior {sid("e")} None`.' in
                        text.split('\n'), gh.unexpected),
                       (True, True, []))

            # -- the Opus seniors of security issues (#495) --

            def security_world(*numbers):
                """`nifeos/s` with the ready issues `numbers`, each with the label `security`."""
                return World().add('nifeos/s', ready=list(numbers), fields={
                    number: {'labels': ('security',), 'title': 'secret title',
                             'body': 'secret body'} for number in numbers})

            def issue_board(*numbers, lanes_of=(), world=None):
                """`gh` whose search lists the issues `numbers` of `nifeos/s`, over the lanes."""
                gh = Board(*lanes_of, world=world or security_world(*numbers))
                gh.found = [('nifeos/s', number) for number in numbers]
                return gh

            def issue_starts_in(result):
                return [call for call in result.commands.calls if '--issue' in call]

            def issue_pass(gh, minutes=0, commands=None, **options):
                """A pass `minutes` from now, when the provider has just answered and a sweep has
                just begun, so that neither holds back what the case is about."""
                if minutes:
                    ran('9', minutes=-minutes)
                    launch_row(previous, -minutes)
                return passing(gh, commands, at=later(minutes), **options)

            # -- what the two security steps found (#556) --

            def round_fields(gh, commands=None, minutes=0):
                '''`(security_lanes, security_issues, claude_live)` of the round of one pass
                `minutes` from now.'''
                rounds, real = [], Round.finish

                def finish(self, ended=None):
                    rounds.append(self)
                    return real(self, ended)

                Round.finish = finish
                try:
                    issue_pass(gh, minutes, commands)
                finally:
                    Round.finish = real
                if not rounds:
                    return 'the pass failed'
                return (rounds[-1].security_lanes, rounds[-1].security_issues,
                        rounds[-1].claude_live)

            def lanes_word(gh, commands=None, minutes=0):
                return round_fields(gh, commands, minutes)[0]

            def loose(name, own=True, folder_of=None):
                """A clone of nifeos/r and a detached worktree at the tip of lane/<name>, with two
                own commits that change `f`, or none when `own` is False, and the remote refs."""
                branch = f'lane/{name}'
                clone, tree = repository_at(f'loose-{name}', 'https://github.com/nifeos/r.git',
                                            branch)
                if folder_of is not None:
                    moved = os.path.join(checkouts_real, folder_of, f'{name}-tree')
                    os.makedirs(os.path.dirname(moved), exist_ok=True)
                    git('-C', clone, 'worktree', 'move', tree, moved)
                    tree = moved

                def commit(message):
                    git('-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                        '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', message)

                if own:
                    with open(os.path.join(tree, '.gitignore'), 'w', encoding='utf-8') as fh:
                        fh.write('ignored\n')
                    with open(os.path.join(tree, 'f'), 'w', encoding='utf-8') as fh:
                        fh.write('one\n')
                    git('-C', tree, 'add', '.gitignore', 'f')
                    commit('one')
                    with open(os.path.join(tree, 'f'), 'w', encoding='utf-8') as fh:
                        fh.write('two\n')
                    with open(os.path.join(tree, 'ignored'), 'w', encoding='utf-8') as fh:
                        fh.write('tracked\n')
                    git('-C', tree, 'add', 'f')
                    git('-C', tree, 'add', '-f', 'ignored')
                    commit('two')
                tip = git('-C', clone, 'rev-parse', f'refs/heads/{branch}')
                main = git('-C', clone, 'rev-parse', 'refs/heads/main')
                git('-C', clone, 'update-ref', 'refs/remotes/origin/main', main)
                git('-C', clone, 'update-ref', f'refs/remotes/origin/{branch}', tip)
                git('-C', tree, 'checkout', '-q', '--detach')
                return clone, tree, branch

            def loose_states(clone, last):
                senior_ran('q', clone, pull_request='nifeos/r#9', minutes=200)
                senior_ran('p', last, pull_request='nifeos/r#3', minutes=180)

            def gone(name):
                return os.path.join(checkouts_real, f'gone-{name}')

            def git_state(tree):
                env = {key: value for key, value in os.environ.items()
                       if not key.startswith('GIT_')}

                def one(*words):
                    done = subprocess.run(['git', '-C', tree, *words], env=env,
                                          capture_output=True, text=True)
                    return done.returncode, done.stdout.strip()

                return (one('rev-parse', 'HEAD'), one('symbolic-ref', '-q', 'HEAD'),
                        one('status', '--porcelain'))

            def branch_of(tree):
                code, out = git_state(tree)[1]
                return out if code == 0 else None

            def ignored_text(tree):
                try:
                    with open(os.path.join(tree, 'ignored'), encoding='utf-8') as fh:
                        return fh.read()
                except FileNotFoundError:
                    return None

            def put_back_case(case, name):
                clone, tree, branch = loose(name)
                if case == 'the local branch one commit behind':
                    first = git('-C', clone, 'rev-parse', f'{branch}~1')
                    git('-C', clone, 'branch', '-f', branch, first)
                elif case == 'HEAD one commit behind':
                    git('-C', tree, 'checkout', '-q', '--detach', 'HEAD~1')
                elif case == 'no local branch':
                    git('-C', clone, 'branch', '-D', branch)
                elif case == 'no local branch and HEAD one commit behind':
                    git('-C', clone, 'branch', '-D', branch)
                    git('-C', tree, 'checkout', '-q', '--detach', 'HEAD~1')
                elif case == 'a worktree under pr-review beside the lane':
                    reviewer = os.path.join(checkouts_real, 'pr-review', f'{name}-reviewer')
                    os.makedirs(os.path.dirname(reviewer), exist_ok=True)
                    tip = git('-C', clone, 'rev-parse', f'refs/remotes/origin/{branch}')
                    git('-C', clone, 'worktree', 'add', '-q', '--detach', reviewer, tip)
                return clone, tree, branch

            got, want = {}, {}
            for case, name in (
                    ('everything at one commit', 'pb-one'),
                    ('the local branch one commit behind', 'pb-behind-branch'),
                    ('HEAD one commit behind', 'pb-behind-head'),
                    ('no local branch', 'pb-no-branch'),
                    ('no local branch and HEAD one commit behind', 'pb-no-branch-behind'),
                    ('a worktree under pr-review beside the lane', 'pb-scratch')):
                with lanes(seniors=False):
                    clone, tree, branch = put_back_case(case, name)
                    tip = git('-C', clone, 'rev-parse', f'refs/remotes/origin/{branch}')
                    loose_states(clone, gone(name))
                    gh = Board(lane(branch=branch))
                    r = passing(gh)
                    got[case] = (sonnet_starts_in(r), branch_of(tree),
                                 git('-C', tree, 'rev-parse', 'HEAD') == tip,
                                 f'put-back {sonnet_pr}' in r.parts)
                    want[case] = ([sonnet_argv(worktree=tree)], f'refs/heads/{branch}', True,
                                  True)
            expect('loose worktree put back', got, want)

            def left_clone(case, name):
                folder = 'pr-review' if case == 'one under pr-review' else None
                clone, tree, branch = loose(name, own=case != 'no commit of its own',
                                             folder_of=folder)
                tip = git('-C', clone, 'rev-parse', f'refs/remotes/origin/{branch}')
                if case == 'a changed file':
                    with open(os.path.join(tree, 'f'), 'w', encoding='utf-8') as fh:
                        fh.write('changed\n')
                elif case == 'an unpushed commit':
                    with open(os.path.join(tree, 'f'), 'w', encoding='utf-8') as fh:
                        fh.write('unpushed\n')
                    git('-C', tree, 'add', 'f')
                    git('-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                        '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'unpushed')
                elif case == 'a diverged local branch':
                    first = git('-C', clone, 'rev-parse', f'{branch}~1')
                    git('-C', tree, 'checkout', '-q', '--detach', first)
                    with open(os.path.join(tree, 'f'), 'w', encoding='utf-8') as fh:
                        fh.write('diverged\n')
                    git('-C', tree, 'add', 'f')
                    git('-C', tree, '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                        '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'diverged')
                    head = git('-C', tree, 'rev-parse', 'HEAD')
                    git('-C', clone, 'update-ref', f'refs/remotes/origin/{branch}', head)
                elif case == 'two candidates':
                    other = os.path.join(checkouts_real, f'{name}-other')
                    git('-C', clone, 'worktree', 'add', '-q', '--detach', other, tip)
                elif case == 'a locked one':
                    git('-C', clone, 'worktree', 'lock', tree)
                elif case == 'one of another repository':
                    copied = f'{clone}-copied'
                    shutil.copytree(clone, copied)
                    git('-C', copied, 'remote', 'set-url', 'origin',
                        'https://github.com/nifeos/other.git')
                    with open(os.path.join(tree, '.git'), encoding='utf-8') as fh:
                        link = fh.read()
                    with open(os.path.join(tree, '.git'), 'w', encoding='utf-8') as fh:
                        fh.write(link.replace(f'{clone}/', f'{copied}/'))
                elif case == 'an ignored file':
                    git('-C', tree, 'checkout', '-q', '--detach', f'{tip}~1')
                    with open(os.path.join(tree, 'ignored'), 'w', encoding='utf-8') as fh:
                        fh.write('kept\n')
                return clone, tree, branch

            got, want = {}, {}
            for case, name in (
                    ('a changed file', 'left-changed'),
                    ('an unpushed commit', 'left-unpushed'),
                    ('no commit of its own', 'left-none'),
                    ('a diverged local branch', 'left-diverged'),
                    ('two candidates', 'left-two'),
                    ('a locked one', 'left-locked'),
                    ('one under pr-review', 'left-scratch'),
                    ('one of another repository', 'left-other'),
                    ('an ignored file', 'left-ignored')):
                ignored = case == 'an ignored file'
                for scenario in ('gone', 'loose'):
                    clone, tree, branch = left_clone(case, f'{name}-{scenario}')
                    before = (git_state(tree), ignored_text(tree))
                    with lanes(seniors=False):
                        loose_states(clone, gone(f'{name}-{scenario}')
                                     if scenario == 'gone' else tree)
                        gh = Board(lane(branch=branch))
                        r = passing(gh)
                        after = (git_state(tree), ignored_text(tree))
                        if ignored:
                            parts, posted = [
                                f'sonnet-held 1 ({sonnet_pr} its worktree could not be put '
                                'back)'], False
                        elif scenario == 'gone':
                            parts, posted = [
                                f'sonnet-held 1 ({sonnet_pr} no worktree)',
                                f'asked 1 ({sonnet_pr} worktree)'], True
                        else:
                            parts, posted = [
                                f'sonnet-held 1 ({sonnet_pr} its worktree is on no branch and '
                                'was not put back)'], False
                        got[case, scenario] = (sonnet_starts_in(r), after == before,
                                               sonnet_parts(r), bool(gh.posts))
                        want[case, scenario] = ([], True, parts, posted)
            expect('loose worktree left', got, want)

            with lanes(seniors=False, claude_seniors=1):
                clone, tree, branch = loose('opus-holds')
                with open(os.path.join(tree, 'f'), 'w', encoding='utf-8') as fh:
                    fh.write('changed\n')
                loose_states(clone, tree)
                expect('loose worktree left holds no other work',
                       lanes_word(Board(secure(branch=branch))), True)

            with lanes(seniors=False):
                clone, tree, branch = loose('dry-run')
                before = (git_state(tree), read('pass.json'))
                loose_states(clone, gone('dry-run'))
                gh = Board(lane(branch=branch))
                r = passing(gh, dry=True)
                expect('loose worktree, dry run',
                       ([line for line in r.lines
                         if line.startswith(('would put back', 'would start sonnet'))],
                        any('switch' in call for call in r.commands.gits),
                        (git_state(tree), read('pass.json')) == before,
                        os.path.exists(os.path.join(folder(module), 'pass-briefs'))),
                       ([f'would put back {sonnet_pr}', f'would start sonnet {sonnet_pr}'],
                        False, True, False))

            class ChangedBetween(Commands):
                """A file of `tree` changes after the pass chose it and before the switch."""

                def __init__(self, tree):
                    super().__init__()
                    self.tree = tree

                def __call__(self, argv, seconds, stop_seconds):
                    if argv[3:4] == ['rev-list'] and any(
                            'rev-list' in call for call in self.gits):
                        with open(os.path.join(self.tree, 'f'), 'w', encoding='utf-8') as fh:
                            fh.write('changed\n')
                    return super().__call__(argv, seconds, stop_seconds)

            with lanes(seniors=False):
                clone, tree, branch = loose('changed-between')
                loose_states(clone, gone('changed-between'))
                r = passing(Board(lane(branch=branch)), ChangedBetween(tree))
                expect('loose worktree changed before the switch',
                       (sonnet_starts_in(r), branch_of(tree), sonnet_parts(r)),
                       ([], None, [f'sonnet-held 1 ({sonnet_pr} its worktree could not be put '
                                   'back)']))

            with lanes(seniors=False):
                clone, tree, branch = loose('dash')
                loose_states(clone, gone('dash'))
                r = passing(Board(lane(branch='-x')))
                expect('loose worktree, a branch that git would read as an option',
                       (sonnet_starts_in(r), any('rev-list' in call for call in r.commands.gits),
                        sonnet_parts(r)),
                       ([], False, [f'sonnet-held 1 ({sonnet_pr} no worktree)',
                                    f'asked 1 ({sonnet_pr} worktree)']))

            with lanes(seniors=False):
                clone, tree, branch = loose('another-branch')
                git('-C', tree, 'switch', '-q', branch)
                loose_states(clone, tree)
                r = passing(Board(lane(branch='lane/not-here')))
                expect("the last run's directory on another branch",
                       (sonnet_starts_in(r), branch_of(tree)),
                       ([sonnet_argv(worktree=tree)], f'refs/heads/{branch}'))

            with lanes(seniors=False):
                loose_clone, loose_tree, loose_branch = loose('idle-put')
                idle_senior('o', pull_request='nifeos/r#9', worktree=loose_clone)
                agent, _owner = idle_senior('p', worktree=gone('idle-put'), minutes=180)
                r = passing(Board(idle_lane_of(branch=loose_branch)))
                expect('idle loose worktree put back',
                       (idle_starts_in(r), branch_of(loose_tree),
                        f'put-back {sonnet_pr}' in r.parts,
                        contents(idle_brief())),
                       ([idle_argv(agent, worktree=loose_tree)],
                        f'refs/heads/{loose_branch}', True,
                        idle_text(ago(minutes=180))))

            got = {}
            for scenario, name in (('gone', 'idle-dirty-gone'), ('tree', 'idle-dirty-tree')):
                loose_clone, loose_tree, loose_branch = loose(name)
                with open(os.path.join(loose_tree, 'f'), 'w', encoding='utf-8') as fh:
                    fh.write('changed\n')
                before = git_state(loose_tree)
                with lanes(seniors=False):
                    if scenario == 'gone':
                        idle_senior('o', pull_request='nifeos/r#9', worktree=loose_clone)
                        idle_senior('p', worktree=gone(name), minutes=180)
                    else:
                        idle_senior('p', worktree=loose_tree, minutes=180)
                    r = passing(Board(idle_lane_of(branch=loose_branch)))
                    got[scenario] = (idle_starts_in(r), rows_of(),
                                     git_state(loose_tree) == before, branch_of(loose_tree))
            expect('idle loose worktree left', got, {
                'gone': ([], [row_of('this host has no clean worktree of its branch')],
                         True, None),
                'tree': ([], [row_of('its worktree is on no branch and was not put back')],
                         True, None),
            })

            with lanes(seniors=False):
                loose_clone, loose_tree, loose_branch = loose('idle-dry')
                before = (git_state(loose_tree), read('pass.json'))
                idle_senior('o', pull_request='nifeos/r#9', worktree=loose_clone)
                idle_senior('p', worktree=gone('idle-dry'), minutes=180)
                r = passing(Board(idle_lane_of(branch=loose_branch)), dry=True)
                expect('idle loose worktree dry run',
                       ([line for line in r.lines if line.startswith('would put back')],
                        any('switch' in call for call in r.commands.gits),
                        (git_state(loose_tree), read('pass.json')) == before,
                        os.path.exists(os.path.join(folder(module), 'pass-briefs'))),
                       ([f'would put back {sonnet_pr}'], False, True, False))

            with lanes(seniors=False):
                loose_clone, loose_tree, loose_branch = loose('idle-changed')
                idle_senior('o', pull_request='nifeos/r#9', worktree=loose_clone)
                idle_senior('p', worktree=gone('idle-changed'), minutes=180)
                r = passing(Board(idle_lane_of(branch=loose_branch)),
                            ChangedBetween(loose_tree))
                expect('idle loose worktree changed before the switch',
                       (idle_starts_in(r), branch_of(loose_tree), idle_parts(r)),
                       ([], None, [f'idle-loose 1 ({sonnet_pr})',
                                   'idle-skipped 1 (none-due)']))

            # -- new work while only a dearer route is open (#696) --

            address = 'http://secret-host.invalid:81/s'
            waits, goes = {'start_new_work': False}, {'start_new_work': True}

            class Answered:
                """An answer of the status, as `urlopen` gives it."""

                def __init__(self, code, body, sizes):
                    self.status, self.body, self.sizes = code, body, sizes

                def read(self, size):
                    self.sizes.append(size)
                    return self.body[:size]

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

            class Status:
                """The stand-in for the opener: `answer` is the object or the bytes of a 200, a
                `(code, bytes)` of another answer, or what the call raises."""

                def __init__(self, answer=waits):
                    self.answer, self.calls, self.sizes = answer, [], []

                def __call__(self, request, timeout):
                    self.calls.append((request.full_url, request.get_method(),
                                       request.header_items(), timeout))
                    if isinstance(self.answer, BaseException):
                        raise self.answer
                    code, body = 200, self.answer
                    if isinstance(body, tuple):
                        code, body = body
                    if isinstance(body, dict):
                        body = json.dumps(body).encode()
                    return Answered(code, body, self.sizes)

            def http_error(code):
                return urllib.error.HTTPError(address, code, f'no {address}', {}, None)

            def due(red=False, **policy):
                """A board with an Opus issue and, in `o/r`, a seat that are due."""
                set_policy(slots=16, per_owner=3, claude_seniors=1, new_work_status=address,
                           **policy)
                world = security_world(1).add('o/r')
                if red:
                    world.add('o/q', ready=[], red={5: {}})
                return issue_board(1, world=world)

            def started_new(result):
                """The Opus issues and the repositories that a senior or an owner started for."""
                return ([call[-1] for call in issue_starts_in(result)], seated_in(result))

            both = ([], ['nifeos/s', 'o/r'])
            neither = ([], [])

            def held_word(result):
                return (result.parts[-1] == 'cheap-routes-busy',
                        'cheap-routes-busy-too-long' in result.parts)

            def since():
                return memory().get('new_work_held_since')

            def newest():
                return memory().get('new_work_held_at')

            with lanes(claude_seniors=1):
                status = Status(goes)
                r = issue_pass(due(), opener=status)
                expect('new work goes at true',
                       (started_new(r), status.calls, status.sizes, held_word(r), since()),
                       (both, [(address, 'GET', [], 5)], [65537], (False, False), None))

            with lanes(claude_seniors=1):
                status = Status()
                r = issue_pass(due(), opener=status)
                expect('new work waits at false',
                       (started_new(r), len(status.calls), held_word(r), since()),
                       (neither, 1, (True, False), stamp(now)))

            with lanes(claude_seniors=1):
                state = ended()
                gh = due()
                gh.open(state)
                state_with(reviews=[waiting_review(1)])
                commands = returning()
                r = issue_pass(gh, commands=commands, opener=Status())
                expect('new work waits, work under way does not',
                       (started_new(r), len(seniors(r)),
                        [part for part in r.parts if part.startswith(('review ', 'return '))],
                        held_word(r)),
                       (neither, 1, ['review o/r#1', f'return {seat_session} {pr}'],
                        (True, False)))

            with lanes(claude_seniors=1):
                r = issue_pass(due(red=True), opener=Status())
                expect('new work waits, a red main does not',
                       (started_new(r), 'main-red o/q#5' in r.parts, held_word(r)),
                       (([], ['o/q']), True, (True, False)))

            got = []
            for minutes in (119, 120):
                with lanes(claude_seniors=1):
                    gh = due()
                    for between in (0, 29, 58, 87, 116):
                        issue_pass(gh, between, opener=Status())
                    r = issue_pass(gh, minutes, opener=Status())
                    got.append((started_new(r), held_word(r), since()))
            expect('new work waits for two hours at most', got,
                   [(neither, (True, False), stamp(now)), (both, (False, True), stamp(now))])

            with lanes(claude_seniors=1):
                gh = due()
                issue_pass(gh, opener=Status())
                issue_pass(gh, 10, opener=Status(goes))
                removed = (since(), newest())
                r = issue_pass(gh, 20, opener=Status())
                expect('new work: true starts the hours again',
                       (removed, since(), held_word(r)),
                       ((None, None), stamp(later(20)), (True, False)))

            with lanes(claude_seniors=1):
                gh = due()
                issue_pass(gh, opener=Status())
                state_with(rows=16)
                status = Status(goes)
                issue_pass(gh, 60, opener=status)
                state_with()
                r = issue_pass(gh, 180, opener=Status())
                expect('new work: an old false starts no hours',
                       (status.calls, started_new(r), held_word(r), since()),
                       ([], neither, (True, False), stamp(later(180))))

            got = []
            for minutes in (29, 30):
                with lanes(claude_seniors=1):
                    gh = due()
                    issue_pass(gh, opener=Status())
                    issue_pass(gh, minutes, opener=Status())
                    got.append((since(), newest()))
            expect('new work: a gap of 30 minutes starts the hours again', got,
                   [(stamp(now), stamp(later(29))), (stamp(later(30)), stamp(later(30)))])

            first_false = ago(minutes=30)
            unread = (
                (OSError(f'no route to {address}'), 'no answer'),
                (TimeoutError(), 'no answer'),
                (http_error(503), 'http 503'),
                (http_error(302), 'http 302'),
                ((204, b''), 'http 204'),
                (b' ' * 65537, 'too long'),
                (b'nope', 'not a status'),
                (b'[' * 60000, 'not a status'),
                (b'[]', 'not a status'),
                (b'{}', 'not a status'),
                (b'{"start_new_work": "false"}', 'not a status'),
                (b'{"start_new_work": null}', 'not a status'),
                (b'{"start_new_work": 0}', 'not a status'),
            )
            got, want = [], []
            for answer, cause in unread:
                with lanes(claude_seniors=1):
                    remember(new_work_held_since=first_false, new_work_held_at=first_false)
                    r = issue_pass(due(), opener=Status(answer))
                    named = address in r.out + r.err + read('pass.log')
                    got.append((started_new(r), f'new-work-status-unread ({cause})' in r.parts,
                                held_word(r), since(), newest(), named,
                                'secret-host' in r.out + r.err))
                    want.append((both, True, (False, False), first_false, first_false, False,
                                 False))
            expect('new work: an unreadable status holds nothing', got, want)

            with lanes(claude_seniors=1):
                body = json.dumps(waits).encode()
                r = issue_pass(due(), opener=Status(body + b' ' * (65536 - len(body))))
                expect('new work: a status of 65536 bytes is read', held_word(r), (True, False))

            with lanes(claude_seniors=1):
                status = Status()
                gh = due()
                set_policy(slots=16, per_owner=3, claude_seniors=1)
                r = issue_pass(gh, opener=status)
                expect('new work: no address, no request',
                       (started_new(r), status.calls), (both, []))

            with lanes(claude_seniors=1):
                remember(new_work_held_since=ago(hours=3), new_work_held_at=ago(minutes=1))
                gh = due()
                set_policy(slots=16, per_owner=3, claude_seniors=1)
                issue_pass(gh, opener=Status())
                expect('new work: no address forgets both times', (since(), newest()), (None, None))

            with lanes(claude_seniors=1):
                status = Status()
                gh = due()
                state_with(rows=15)
                r = issue_pass(gh, opener=status)
                expect('new work waits with one free slot',
                       (started_new(r), len(status.calls), r.parts[-1]),
                       (neither, 1, 'seat-slots'))

            with lanes(claude_seniors=1):
                status = Status()
                gh = due()
                state_with(rows=16)
                r = issue_pass(gh, opener=status)
                expect('new work: no free slot, no request',
                       (r.parts[-1], status.calls), ('slots-full', []))

            with lanes(claude_seniors=1):
                remember()
                before = read('pass.json')
                status = Status()
                r = issue_pass(due(), opener=status, dry=True)
                expect('new work dry run',
                       ([line for line in r.lines if line.startswith('would ')
                         and 'sweep' not in line],
                        [part for part in r.parts if part.startswith('would ')],
                        held_word(r), len(status.calls), read('pass.json') == before,
                        r.commands.calls),
                       (['would hold back nifeos/s (nifeos/s#1)', 'would hold back o/r (o/r#1)'], [],
                        (True, False), 1, True, []))

            expect('new work: the status follows no redirect',
                   NoRedirect().redirect_request(None, None, 302, '', {}, address), None)

            # -- the kept slots --

            def admit_one(session, owner='p9', queue=True, **request):
                """One start through the real `admit`, at the present time."""
                return module.admit(module.load_policy(announce=False), module.default_state_path(),
                                    request, session, owner, 'l', os.getpid(), out=io.StringIO(),
                                    queue=queue)

            def note_of(slots=1, **span):
                return {'slots': slots, 'at': ago(**span)}

            def present_note(slots=1):
                """A note that `admit` takes, whose clock is the present one."""
                return {'slots': slots, 'at': module.utc_now()}

            def drop_rows(number=1):
                state = module.snapshot()
                del state['rows'][:number]
                module.save_state(module.default_state_path(), state)

            def add_live(owner='o9'):
                state = module.snapshot()
                state['rows'].append({'session': sid('6'), 'owner': owner, 'lane': 'l',
                                      'pid': os.getpid()})
                module.save_state(module.default_state_path(), state)

            def kept_part(result):
                return [part for part in result.parts if part.startswith('kept ')]

            def kept_in_state():
                return module.snapshot().get('kept', {}).get('slots')

            with scratch():
                state_with(rows=4, reviews=[waiting_review(1)])
                r = once()
                kept = (kept_part(r), kept_in_state(), r.parts[5])
                drop_rows()
                refused = admit_one(a, owner=seat_owner('o/r'), queue=False, issue='o/r#1')
                rows = len(module.snapshot()['rows'])
                queued = module.snapshot()['queue']
                reviewer = admit_one(b, queue=False)
                expect('kept review before a new-issue lane',
                       (kept, refused, rows, queued, reviewer),
                       ((['kept 1'], 1, 'kept 1'),
                        {'admitted': False, 'position': None,
                         'reason': 'slots kept 1 for waiting work, 1 free'}, 3, [],
                        {'admitted': True}))

            def admitted_beside(free, **fields):
                """Whether `admit` takes one start with 1 slot kept and `free` slots free, and how
                many starts it queued."""
                with scratch():
                    state_with(rows=4 - free, kept=present_note())
                    result = admit_one(a, **fields)
                    return result['admitted'], len(module.snapshot()['queue'])

            kinds_of_start = (
                {'queue': False},                                           # a reviewer
                {'queue': False, 'agent': 'junior-engineer'},               # handed off
                {'queue': False, 'issue': 'o/r#1'},                         # a seat lane
                {'owner': seat_owner('o/r')},                               # a seat
                {'agent': 'senior-engineer'})
            expect('kept refuses new work only',
                   [admitted_beside(1, **fields) for fields in kinds_of_start],
                   [(True, 0), (True, 0), (False, 0), (False, 1), (False, 1)])
            expect('kept refuses new work only',
                   [admitted_beside(2, **fields) for fields in kinds_of_start], [(True, 0)] * 5)

            def kept_at(note):
                return module.kept_slots({'kept': note}, now)

            expect('kept expires', [kept_at(note_of(minutes=10, seconds=-1)),
                                    kept_at(note_of(minutes=10))], [1, 0])
            expect('kept damaged is none',
                   [kept_at(note) for note in (
                       ['slots', 1], {'slots': 0, 'at': stamp(now)},
                       {'slots': True, 'at': stamp(now)}, {'slots': 1},
                       {'slots': 1, 'at': 'x'}, note_of(minutes=-1))], [0] * 6)

            got = []
            for note in (note_of(minutes=1), None):
                with scratch():
                    if note is not None:
                        state_with(kept=note)
                    r = once()
                    got.append((kept_part(r), 'kept' in module.snapshot()))
            with scratch():
                module.keep_slots(0)
                got.append(os.path.exists(module.default_state_path()))
            expect('kept cleared when nothing waits', got, [([], False), ([], False), False])

            def asking(answer, session):
                """A stand-in for a `start` that goes through the real `admit`."""
                def start(argv):
                    owner = (seat_owner(argv[argv.index('--repository') + 1])
                             if '--repository' in argv else 'none')
                    result = admit_one(session, owner=owner)
                    if not result['admitted']:
                        return (0, f"orchestrator: queued {result['position']} "
                                   f"({result['reason']})\n", '', False)
                    return answer(argv)
                return start

            def old_note_with(rows):
                state_with(rows=rows, kept=present_note())

            with scratch():
                set_policy(slots=4)
                state = ended()
                old_note_with(3)
                r = passed(returning(asking(seat_started, a)), Pulls(state))
                got = [(len(seniors(r)), recorded(), kept_in_state())]
            with scratch(swept=None):
                old_note_with(3)
                r = once(sweep_commands(asking(sweep_started, a)))
                got.append((f'sweep {swept_session}' in r.parts, kept_in_state()))
            with scratch():
                old_note_with(2)
                commands = Commands({('start', detached): asking(seat_started, a)})
                r = once(commands, Allowance(world=World('o/r')))
                got.append((seats_of(r), f'seat {seat_session} o/r' in r.parts, kept_in_state()))
            with lanes():
                old_note_with(3)
                r = passing(Board(lane()), Commands({('start', tree): asking(seat_started, a)}))
                got.append((f'sonnet {seat_session} {sonnet_pr}' in r.parts, kept_in_state()))
            expect('kept does not refuse the pass\'s own starts', got,
                   [(1, ('started', 0), None), (True, None), (['o/r'], True, None),
                    (True, None)])

            with scratch():
                set_policy(slots=2)
                state_with(rows=2, reviews=[waiting_review(1), waiting_review(
                    2, failures=1, failed_at=module.utc_now())],
                    queue=[queued_entry()])
                hand_off(a)                                     # could start
                hand_off(b)                                     # rests
                hand_off(c, by=sid('6'))                        # its senior runs
                hand_off(sid('d'), pull_request=3)              # a bad record
                remember(hand_offs={b: {'at': stamp(now)}},
                         returns={sid('k'): record(ended('k'), 'started'),
                                  sid('m'): record(ended('m', pull_request='nifeos/r#5'),
                                                   'releasing', failures=RETURN_TRIES)})
                ended('j')
                with running('6'):
                    r = once()
                expect('kept counts only what could start',
                       (r.parts[-1], kept_part(r), kept_in_state()), ('slots-full', ['kept 4'], 4))

            with scratch():
                state_with(rows=4, reviews=[waiting_review(1)])
                ended('j')                      # or the pass would not read the ledger
                lose_ledger()
                r = passed()
                expect('kept with an unreadable ledger',
                       (r.code, r.parts[-1], kept_part(r), kept_in_state()),
                       (0, 'slots-full', ['kept 1'], 1))

            with scratch():
                state_with(rows=1, queue=[queued_entry('o')], kept=note_of(minutes=1))
                r = once()
                expect('kept nothing with a slot free',
                       (kept_part(r), 'kept' in module.snapshot(),
                        'queue-waits 1 (per_owner cap 1/1 for o)' in r.parts), ([], False, True))

            with scratch():
                set_policy(limit=1)
                remember(starts=[ago(hours=1)])
                state_with(rows=4, queue=[queued_entry()], kept=note_of(minutes=1))
                r = once()
                expect('kept nothing on a used day',
                       (kept_part(r), 'kept' in module.snapshot()), ([], False))

            def taken_first(said):
                """A stand-in that adds a row before it answers, as another start would."""
                def answer(argv):
                    add_live()
                    return said(argv)
                return answer

            def full_message(argv):
                return refuse('not admitted (slots full 4/4); the hand-off waits')(argv)

            def queue_full(_argv):
                add_live()
                return 0, 'orchestrator: queued 1 (slots full 4/4)\n'

            def review_full(_argv):
                add_live()
                return 0, 'reviews waiting 1 (slots full 4/4)\n', '', False

            for note in (None, present_note()):
                got = []
                for arrange, answers in (
                        (lambda: (hand_off(a, 20), hand_off(b, 10)),
                         {('junior-start', a): taken_first(full_message)}),
                        (lambda: None, {('drain',): queue_full}),
                        (lambda: None, {('next',): review_full})):
                    with scratch():
                        waits = {'queue': [queued_entry()]} if ('drain',) in answers else {}
                        if ('next',) in answers:
                            waits = {'reviews': [waiting_review(1)]}
                        if note is not None:
                            waits['kept'] = note
                        state_with(rows=3, **waits)
                        arrange()
                        r = once(Commands(answers))
                        got.append((kept_part(r), kept_in_state()))
                expect('kept when the slot is lost during the pass', got,
                       [(['kept 2'], 2), (['kept 1'], 1), (['kept 1'], 1)])

            with scratch():
                first = ended('j', minutes=40)
                second = ended('k', minutes=30, pull_request=other_pr)
                state_with(rows=3)

                def adds_its_row(argv):
                    add_live('none')
                    return seat_started(argv)

                r = passed(returning(adds_its_row), Pulls(first, second))
                expect('kept when the slot is lost during the returns',
                       (len(seniors(r)), kept_part(r), kept_in_state()), (1, ['kept 1'], 1))

            with scratch():
                set_policy(order='earliest-deadline-first')
                state_with(rows=3, queue=[queued_entry(minutes=120)])
                hand_off(a)
                behind = refuse(f'not admitted (queued behind deadline {ago(hours=1)}); the '
                                'hand-off waits')

                def takes_the_slot(argv):
                    said = drained(argv)
                    add_live()
                    return said

                r = once(Commands({('junior-start', a): behind, ('drain',): takes_the_slot}))
                expect('kept behind the queue',
                       (r.commands.made(), kept_part(r), kept_in_state()),
                       ([('junior-start', a), ('drain',)], ['kept 1'], 1))

            with scratch():
                refused_answer()
                set_policy(slots=1)
                state_with(reviews=[waiting_review(1), waiting_review(2)])
                r = once()
                expect('kept after a credit end',
                       (r.commands.made(), r.parts[-1], kept_part(r), kept_in_state()),
                       ([('next',)], 'credit-refused', ['kept 1'], 1))

            def unchanged(arrange, dry=False, commands=None, **options):
                """A pass over the state that `arrange` writes: its `kept` part, its last part
                and whether the state file is the same bytes."""
                with scratch():
                    arrange()
                    module.snapshot()
                    before = state_bytes()
                    r = once(commands, dry=dry, **options)
                    return kept_part(r), r.parts[-1], state_bytes() == before

            expect('pass paused leaves kept',
                   unchanged(lambda: state_with(rows=4, kept=note_of(minutes=1),
                                                gate={'state': 'paused', 'since': ago(hours=1)})),
                   ([], 'paused', True))
            expect('pass moved leaves kept',
                   unchanged(lambda: state_with(rows=4, kept=note_of(minutes=1)),
                             commands=Commands({('move',): lambda _argv: (
                                 0, f'moved {"1" * 40} to {"2" * 40}\n', '', False)})),
                   ([], f'checkout-moved {"1" * 12} {"2" * 12}', True))

            def two_hand_offs(**fields):
                state_with(rows=3, **fields)
                hand_off(a, 20)
                hand_off(b, 10)

            expect('pass dry run keeps nothing',
                   unchanged(lambda: two_hand_offs(reviews=[waiting_review(1)]), dry=True)[::2],
                   (['kept 2'], True))
            got = [unchanged(two_hand_offs, dry=True)[::2]]
            with scratch():
                first = ended('j', minutes=40)
                second = ended('k', minutes=30, pull_request=other_pr)
                state_with(rows=3)
                before = state_bytes()
                r = passed(returning(), Pulls(first, second), dry=True)
                got.append((kept_part(r), state_bytes() == before))
                got.append([line for line in r.lines if line.startswith('would ')])
            expect('pass dry run keeps nothing', got,
                   [(['kept 1'], True), (['kept 1'], True), [f'would return {pr}']])

            with scratch():
                state_with(rows=3, queue=[queued_entry()], kept=present_note())
                r = once()
                expect('pass drain ignores kept',
                       (r.commands.made(), module.snapshot()['queue']), ([('drain',)], []))

            # -- the share of the day's starts at which seats stop --

            def day_starts(*hours):
                """Starts made that many hours ago, in the order given."""
                return [ago(hours=each) for each in hours]

            def back_at(hours):
                """When a start made `hours` ago leaves the count."""
                return stamp(now + datetime.timedelta(hours=24 - hours))

            def starts_said(result):
                return [part for part in result.parts if part.startswith('starts ')]

            # not in order of time
            made = (3, 20, 1, 5, 7, 9, 11, 18, 2, 4)

            # `one` names something else by here
            repository = ['o/r']

            def limited_pass(count, limit=10, world=None):
                """One pass after `count` starts of the day, over `world` or one repository."""
                with scratch():
                    set_policy(limit=limit)
                    remember(starts=day_starts(*made[:count]))
                    return once(gh=Allowance(world=world or World(*repository)))

            expect('seats under the share', seats_of(limited_pass(7)), repository)
            world = World(*repository)
            r = limited_pass(8, world=world)
            expect('seats stop at the share with a ready issue',
                   (seats_of(r), r.parts[-1], r.gh.calls, world.lease_reads),
                   ([], 'seat-daily-limit', [('api', 'rate_limit')], 0))
            r = limited_pass(8, world=World().add('o/a', ready=[], untriaged={1: {}}))
            expect('seats stop at the share with untriaged issues',
                   (seats_of(r), r.parts[-1]), ([], 'seat-daily-limit'))

            with scratch(swept=None):
                set_policy(slots=16, limit=20)
                remember(starts=[ago(hours=1)] * 16)
                state = ended()
                hand_off(a)
                r = passed(returning(), Pulls(state, world=World(*repository)))
                expect('seats stop, a hand-off, a return and a sweep go on',
                       (r.commands.made()[:1], [call[6] for call in starts_of(r)], r.parts[-1]),
                       ([('junior-start', a)], ['senior-engineer', 'shepherd'],
                        'seat-daily-limit'))

            with scratch(swept=55):
                watch_policy(limit=10)
                remember(starts=day_starts(*made[:8]))
                source('w', ['WAITING watch nifeos/r#1'], minutes=50)
                r = watching()
                expect('seats stop, a watch run goes on', watched(r), ['nifeos/r#1'])

            with scratch():
                set_policy(limit=10)
                remember(starts=day_starts(*made[:8]))
                state_with(queue=[queued_entry(seat_owner('o/r'))])
                r = once(gh=Allowance(world=World(*repository)))
                expect('seats stop, a queued seat starts',
                       (r.commands.made(), module.snapshot()['queue']), ([('drain',)], []))

            r = limited_pass(7, world=World('o/a', 'o/b'))
            expect('seats stop in the middle of a pass',
                   (seats_of(r), r.parts[-1], starts_said(r)),
                   (['o/a'], 'seat-daily-limit', [f'starts 8/10, seats back {back_at(20)}']))
            r = limited_pass(9)
            expect('seats back after the second oldest start',
                   (seats_of(r), starts_said(r)),
                   ([], [f'starts 9/10, seats back {back_at(18)}']))
            r = limited_pass(10)
            expect('starts back at the limit', (r.parts[-1], starts_said(r)),
                   ('daily-limit', [f'starts 10/10, back {back_at(20)}']))
            r = limited_pass(10, limit=5)
            expect('starts back under a lowered limit', starts_said(r),
                   [f'starts 10/5, back {back_at(5)}'])
            expect('seats under a limit of 1', seats_of(limited_pass(0, limit=1)), repository)
            r = limited_pass(0, limit=0)
            expect('seats under a limit of 0', (seats_of(r), starts_said(r)), ([], ['starts 0/0']))

            with scratch():
                set_policy(limit=10)
                remember(starts=day_starts(*made[:8]))
                state_with(gate={'state': 'paused', 'since': ago(hours=1)})
                r = once()
                expect('a paused pass says when seats come back', r.parts[-2:],
                       [f'starts 8/10, seats back {back_at(20)}', 'paused'])

            expect('no part under the share', starts_said(limited_pass(6, world=World())), [])

            with scratch():
                set_policy(limit=10)
                remember(starts=[*day_starts(*range(1, 8)), ago(hours=23, minutes=59)])
                world = World(*repository)
                before = once(gh=Allowance(world=world),
                              at=now + datetime.timedelta(seconds=59))
                then = once(gh=Allowance(world=world), at=later(1))
                expect('seats come back at the named time',
                       (seats_of(before), before.parts[-1], starts_said(before), seats_of(then)),
                       ([], 'seat-daily-limit',
                        [f'starts 8/10, seats back {stamp(later(1))}'], repository))

            # -- the proof of a security issue (#495) --

            security = junior.load_beside('security_senior', junior.SECURITY_SENIOR_PATH)
            proof_triage, proof_deps, proof_trust = (junior.load_repo_script(name)
                                                     for name in ('triage', 'deps', 'trust'))
            lists = proof_trust.Trust(
                members=frozenset(('m',)),
                bots=frozenset(shipped.settings['trust']['bots']),
                settings=shipped.settings['trust'])
            set_at = '2026-11-30T10:00:00Z'

            def event(actor='m', what='labeled', at=set_at, label='security'):
                return {'event': what, 'created_at': at, 'label': label,
                        'actor': {'login': actor, 'type': 'User'}, 'app': False}

            class ProofGh:
                """`gh` for what the proof of an issue reads, of the one issue `o/r#1`."""

                def __init__(self, labels=('triaged', 'security'), author='m', body='',
                             events=None, listed=True, closers=(), fails=False, over=False,
                             status=None, sub_issues=(), assignees=()):
                    self.labels, self.author, self.body = list(labels), author, body
                    self.events = [event()] if events is None else events
                    self.listed, self.closers = listed, list(closers)
                    self.fails, self.over = fails, over
                    self.status = status
                    self.sub_issues, self.assignees = list(sub_issues), list(assignees)

                def __call__(self, *args, input_text=None):
                    if self.fails:
                        raise junior.Failure('gh: no')
                    names = [{'name': name} for name in self.labels]
                    if 'query=' + proof_triage.ISSUES_QUERY in args:
                        node = {'number': 1, 'title': 't', 'labels': {'nodes': names},
                                'assignees': {'nodes': [{'login': login}
                                                        for login in self.assignees]},
                                'createdAt': set_at,
                                'status': {'name': self.status},
                                'subIssues': {'totalCount': len(self.sub_issues),
                                              'nodes': [{'state': state}
                                                        for state in self.sub_issues]},
                                'body': self.body, 'comments': {'nodes': []},
                                'author': {'__typename': 'User', 'login': self.author}}
                        return json.dumps([{'data': {'repository': {'issues': {
                            'nodes': [node] if self.listed else []}}}}])
                    if 'query=' + proof_deps.REFUSALS_QUERY in args:
                        return json.dumps({'data': {'repository': {'issue': {
                            'blockedBy': {'nodes': []},
                            'closedByPullRequestsReferences': {'nodes': []},
                            'timelineItems': {'nodes': [
                                {'source': one} for one in self.closers]}}}}})
                    if args[:2] == ('issue', 'list'):
                        return json.dumps([{
                            'number': 1, 'body': self.body, 'blockedBy': {'nodes': []},
                            'author': {'login': self.author, 'is_bot': False}, 'labels': names}])
                    if args[:2] == ('pr', 'list'):
                        return '[]'
                    if args[:2] == ('api', 'repos/o/r/issues/2'):
                        return json.dumps({'state': 'open', 'state_reason': None,
                                           'closed_at': None, 'pull_request': None})
                    if args[:2] == ('api', 'repos/o/r/issues/1'):
                        return json.dumps({
                            'number': 1, 'author': self.author, 'author_type': 'User',
                            'labels': self.labels, 'pull_request': False})
                    path = 'repos/o/r/issues/1/timeline?per_page=100&page='
                    if args[:1] == ('api',) and args[1].startswith(path):
                        events = self.events
                        if self.over:
                            events = events * proof_trust.PAGE_SIZE
                        return ''.join(json.dumps(one) + '\n' for one in [len(events), *events])
                    raise AssertionError(f'the proof made an unknown call: {args}')

            def proved(gh, withheld=None):
                real = proof_triage.gh, proof_deps.gh, proof_deps.edges_and_withheld
                proof_triage.gh = proof_deps.gh = gh
                if withheld is not None:
                    proof_deps.edges_and_withheld = lambda *_args: ([], withheld)
                try:
                    reason, at, issue = security.issue_refusal(
                        'o/r', 1, proof_triage, proof_deps, proof_trust, shipped.settings,
                        lists, gh)
                    return reason, at, None if issue is None else issue['number']
                except Exception as err:
                    return 'raised', type(err).__name__, str(err)
                finally:
                    proof_triage.gh, proof_deps.gh, proof_deps.edges_and_withheld = real

            def started(gh, start_backlog=True, withheld=None):
                real = proof_triage.gh, proof_deps.gh, proof_deps.edges_and_withheld
                proof_triage.gh = proof_deps.gh = gh
                if withheld is not None:
                    proof_deps.edges_and_withheld = lambda *_args: ([], withheld)
                try:
                    reason, at, issue = security.issue_start_refusal(
                        'o/r', 1, proof_triage, proof_deps, proof_trust, shipped.settings, lists,
                        gh, start_backlog=start_backlog)
                    return reason, at, None if issue is None else issue['number']
                except Exception as err:
                    return 'raised', type(err).__name__, str(err)
                finally:
                    proof_triage.gh, proof_deps.gh, proof_deps.edges_and_withheld = real

            def refused_as(reason):
                return reason, None, None

            untrusted = refused_as('the label security was not set by a trusted account')
            unset = refused_as('no event shows who set the label security')
            part_of = {'state': 'OPEN', 'body': '**Lane:** x\n\nPart of #1\n', 'number': 9,
                       'headRefName': 'x', 'repository': {'nameWithOwner': 'o/r'}}
            expect('issue proof: a sound issue', proved(ProofGh()), (None, set_at, 1))
            expect('issue proof: labelled by a wait bot',
                   proved(ProofGh(events=[event('nifeos-agents[bot]')])), (None, set_at, 1))
            expect('issue proof: no label',
                   proved(ProofGh(labels=['triaged'])),
                   refused_as('it does not carry the label security'))
            expect('issue proof: labelled by an outsider',
                   proved(ProofGh(events=[event('x')])), untrusted)
            expect('issue proof: labelled by a bot that is no wait bot',
                   proved(ProofGh(events=[event('nife-smelter[bot]')])), untrusted)
            expect('issue proof: removed and set again by an outsider',
                   proved(ProofGh(events=[
                       event(at='2026-11-28T10:00:00Z'),
                       event(what='unlabeled', at='2026-11-29T10:00:00Z'), event('x')])),
                   untrusted)
            expect('issue proof: removed after it was set',
                   proved(ProofGh(events=[
                       event(at='2026-11-29T10:00:00Z'), event(what='unlabeled')])), unset)
            expect('issue proof: a timeline over the limit',
                   proved(ProofGh(over=True)), refused_as('its history is too long to read'))
            expect('issue proof: an unaccepted issue of an outsider',
                   proved(ProofGh(author='x')),
                   refused_as('its author is not trusted and nobody has accepted it'))
            expect('issue proof: a body line and no label',
                   proved(ProofGh(labels=['triaged'], body='Security: yes\n')),
                   refused_as('it does not carry the label security'))
            expect('issue proof: held',
                   proved(ProofGh(labels=['triaged', 'security', 'needs-bench'])),
                   refused_as('it is not ready: it is not triaged, is held, or is claimed'))
            expect('issue proof: a closed issue',
                   proved(ProofGh(listed=False)), refused_as('it is not an open issue'))
            expect('issue proof: an edge into it',
                   proved(ProofGh(body='Blocked by: #2\n')), refused_as('another issue blocks it'))
            expect('issue proof: withheld',
                   proved(ProofGh(), withheld=['o/r#1']),
                   refused_as('its Dependencies field was not read'))
            expect('issue proof: an open pull request',
                   proved(ProofGh(closers=[part_of])),
                   refused_as('test 4 refuses it: o/r#9 OPEN'))
            many = [dict(part_of, number=number) for number in range(100, 130)]
            expect('issue proof: a long test 4 refusal is cut',
                   len(proved(ProofGh(closers=many))[0] or ''), len('test 4 refuses it: ') + 200)
            expect('issue proof: gh fails',
                   proved(ProofGh(fails=True))[0], 'raised')

            ready_event = event(label='triaged')
            not_ready = refused_as('it is not ready: it is not triaged, is held, or is claimed')
            expect('issue start proof: a sound issue',
                   started(ProofGh(labels=('triaged',), events=[ready_event])),
                   (None, set_at, 1))
            expect('issue start proof: a sound issue with the security label',
                   started(ProofGh(labels=('triaged', 'security'), events=[ready_event])),
                   (None, set_at, 1))
            backlog = ProofGh(labels=('triaged',), events=[ready_event], status='Backlog')
            expect('issue start proof: an issue in Backlog with start_backlog false',
                   started(backlog, start_backlog=False), refused_as('it is in Backlog'))
            expect('issue start proof: an issue in Backlog with start_backlog true',
                   started(backlog), (None, set_at, 1))
            expect('issue start proof: an open sub-issue',
                   started(ProofGh(labels=('triaged',), events=[ready_event],
                                   sub_issues=('OPEN',))),
                   refused_as('it has open sub-issues'))
            expect('issue start proof: an outsider set the ready label',
                   started(ProofGh(labels=('triaged',),
                                   events=[event(actor='x', label='triaged')])),
                   refused_as('the ready label was not set by a trusted account'))
            no_event = refused_as('no event shows who set a ready label')
            expect('issue start proof: no ready label event',
                   (started(ProofGh(labels=('triaged',), events=[])),
                    started(ProofGh(labels=('triaged',),
                                    events=[event(what='unlabeled', label='triaged')]))),
                   (no_event, no_event))
            expect('issue start proof: agent-ready removed leaves the triaged time',
                   started(ProofGh(labels=('triaged',), events=[
                       event(label='agent-ready', at='2026-11-28T10:00:00Z'),
                       event(label='triaged', at=set_at),
                       event(what='unlabeled', label='agent-ready',
                             at='2026-12-01T10:00:00Z')])),
                   (None, set_at, 1))
            expect('issue start proof: an assignee and hold labels are not ready',
                   (started(ProofGh(labels=('triaged',), events=[ready_event],
                                    assignees=('x',))),
                    started(ProofGh(labels=('triaged', 'needs-architect'),
                                    events=[ready_event])),
                    started(ProofGh(labels=('triaged', 'needs-bench'),
                                    events=[ready_event]))),
                   (not_ready, not_ready, not_ready))
            expect('issue start proof: an unaccepted author',
                   started(ProofGh(labels=('triaged',), events=[ready_event], author='x')),
                   refused_as('its author is not trusted and nobody has accepted it'))
            expect('issue start proof: an open blocker',
                   started(ProofGh(labels=('triaged',), events=[ready_event],
                                   body='Blocked by: #2\n')),
                   refused_as('another issue blocks it'))
            expect('issue start proof: withheld Dependencies field',
                   started(ProofGh(labels=('triaged',), events=[ready_event]),
                           withheld=['o/r#1']),
                   refused_as('its Dependencies field was not read'))
            expect('issue start proof: an open pull request',
                   started(ProofGh(labels=('triaged',), events=[ready_event],
                                   closers=[part_of])),
                   refused_as('test 4 refuses it: o/r#9 OPEN'))
            expect('issue start proof: a label removed then set again at one time',
                   started(ProofGh(labels=('triaged',), events=[
                       event(what='unlabeled', label='triaged', at=set_at),
                       event(label='triaged', at=set_at)])),
                   (None, set_at, 1))
            expect('issue start proof: an outsider labelled last at one time',
                   started(ProofGh(labels=('triaged',), events=[
                       event(label='triaged', at=set_at),
                       event(what='unlabeled', label='triaged', at=set_at),
                       event(actor='x', label='triaged', at=set_at)])),
                   refused_as('the ready label was not set by a trusted account'))

            # -- silent runs --
            def pass_log_path(at, suffix='.jsonl'):
                directory = junior.cache_dir()
                os.makedirs(directory, exist_ok=True)
                return os.path.join(directory, at.strftime('%Y%m%dT%H%M%SZ')
                                    + f'-{os.getpid()}{suffix}')

            def put_pass_log(at, when, text=''):
                path = pass_log_path(at)
                with open(path, 'w', encoding='utf-8') as handle:
                    handle.write(text)
                stamp = when.timestamp()
                os.utime(path, (stamp, stamp))
                return path

            def live_row_state():
                module.save_state(module.default_state_path(), {
                    'rows': [{'session': sid('1'), 'owner': 'o', 'lane': 'nifeos/r#1',
                              'started': ago(minutes=61), 'pid': os.getpid()}],
                    'queue': [], 'last_prune': None})

            def pass_store(sessions, messages):
                path = os.environ['OPENCODE_DB']
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with contextlib.closing(sqlite3.connect(path)) as db:
                    db.execute('create table session_v2 (id text, parent_id text)')
                    db.execute('create table session_message (id text, session_id text, '
                               'type text, seq integer, time_created integer, data text)')
                    db.executemany('insert into session_v2 values (?, ?)', sessions)
                    db.executemany('insert into session_message values (?, ?, ?, ?, ?, ?)',
                                   messages)
                    db.commit()

            def no_output_parts(result):
                return [part for part in result.parts if part.startswith('no-output')]

            def ms(when):
                return int(when.timestamp() * 1000)

            at = now - datetime.timedelta(minutes=61)

            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, at)
                r = passing(Board())
                log_61 = (r.code, 'no-output 1' in r.parts, r.parts[-1], r.gh.calls)
            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, now - datetime.timedelta(minutes=59))
                r = passing(Board())
                log_59 = (r.code, no_output_parts(r))
            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, at)
                module.snapshot()

                def files():
                    found = {}
                    for name in sorted(os.listdir(folder(module))):
                        with open(os.path.join(folder(module), name), 'rb') as handle:
                            found[name] = handle.read()
                    return found

                before = files()
                r = passing(Board(), dry=True)
                after = files()
                dry_run = (r.code, 'no-output 1' in r.parts, no_output_parts(r),
                           after == before)
            expect('silent pass line',
                   (log_61, log_59, dry_run),
                   ((0, True, 'slots-full', []), (0, []),
                    (0, True, ['no-output 1'], True)))

            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, at)
                pass_store([(sid('1'), None), (sid('2'), sid('1'))],
                           [('m1', sid('1'), 'user', 1, ms(at), None),
                            ('m2', sid('2'), 'user', 1,
                             ms(now - datetime.timedelta(minutes=1)), None)])
                r = passing(Board())
                child_active = (r.code, no_output_parts(r))
            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, at)
                pass_store([(sid('1'), None), (sid('2'), sid('1'))],
                           [('m1', sid('1'), 'user', 1, ms(at), None),
                            ('m2', sid('2'), 'user', 1, ms(at), None)])
                r = passing(Board())
                child_over = (r.code, 'no-output 1' in r.parts)

            def tool_store(timeout_minutes):
                entry = {'type': 'tool',
                         'state': {'status': 'running',
                                   'input': {'timeout': timeout_minutes * 60 * 1000}},
                         'time': {'ran': ms(at)}}
                pass_store([(sid('1'), None)],
                           [('m1', sid('1'), 'assistant', 1, ms(at),
                             json.dumps({'content': [entry]}))])

            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, at)
                tool_store(90)
                r = passing(Board())
                tool_within = (r.code, no_output_parts(r))
            with scratch():
                set_policy(slots=1)
                live_row_state()
                put_pass_log(at, at)
                tool_store(60)
                r = passing(Board())
                tool_over = (r.code, 'no-output 1' in r.parts)

            with scratch():
                set_policy(slots=1)
                live_row_state()
                with open(os.environ['OPENCODE_DB'], 'w', encoding='utf-8') as handle:
                    handle.write('not a database\n')
                put_pass_log(at, at, text='not json\n')
                r = passing(Board())
                bad_store = (r.code, 'no-output 1' in r.parts)
            with scratch():
                set_policy(slots=1)
                live_row_state()
                with open(os.environ['OPENCODE_DB'], 'w', encoding='utf-8') as handle:
                    handle.write('not a database\n')
                put_pass_log(at, now - datetime.timedelta(minutes=59), text='not json\n')
                r = passing(Board())
                old_log = (r.code, no_output_parts(r))
            expect('silent pass line opencode',
                   (child_active, child_over, tool_within, tool_over, bad_store, old_log),
                   ((0, []), (0, True), (0, []), (0, True), (0, True), (0, [])))

            # -- the security tests of the passes --

            with scratch():
                state = ended()
                gh = Pulls().open(state, labels=['security'])
                r = passed(returning(), gh)
                expect('security: a return starts',
                       (seniors(r), parts_of(r)),
                       ([start_argv(state)], [f'return {seat_session} {pr}']))

            expect('security: the return of a lane that an Opus senior specified',
                   [holds(parent={'harness': 'claude-code', 'model': junior.CLAUDE_OPUS}),
                    holds(parent={'harness': 'claude-code', 'model': junior.CLAUDE_SONNET})],
                   ['started', (['claude lane'], [], [], ('done', 0))])

            with lanes(seniors=False):
                agent, _owner = idle_senior()
                r = passing(Board(idle_lane_of(labels=['security'])))
                expect('security: an idle draft starts',
                       (idle_starts_in(r), idle_parts(r)),
                       ([idle_argv(agent)], [f'idle {seat_session} {sonnet_pr}']))
            with lanes(seniors=False):
                claude = ids.uuid7()
                agent_row(claude, None, 'session-' + junior.claude_session_id(sid('c')),
                          'senior-engineer', harness='claude-code', model=junior.CLAUDE_OPUS)
                senior_ran('c', model=junior.CLAUDE_OPUS, minutes=30, started=ago(minutes=180))
                r = passing(Board(idle_lane_of(labels=['security'])))
                expect('security: an idle draft starts',
                       (idle_starts_in(r), idle_parts(r)),
                       ([idle_argv(claude)], [f'idle {seat_session} {sonnet_pr}']))

            with scratch():
                world = World().add('o/a', ready=[1], fields={1: {'labels': ('security',)}})
                world.add('o/z')
                probe = seated_in(seat_pass(world, claude_seniors=1, seats_max=1))
            with scratch():
                world = World().add('o/a', ready=[1], fields={1: {'labels': ('security',)}})
                work = seated_in(seat_pass(world, claude_seniors=1))
            with scratch():
                world = World().add('o/a', ready=[], red={
                    5: {'labels': ['main-red', 'security']}})
                main_red = seated_in(seat_pass(world, claude_seniors=1))
            expect('security: the seats count it', (probe, work, main_red),
                   (['o/a'], ['o/a'], ['o/a']))

            with lanes(claude_seniors=1):
                gh = Board(lane(labels=['security']))
                r = passing(gh)
                expect('security: a STOP starts the Sonnet senior',
                       (sonnet_starts_in(r), sonnet_parts(r)),
                       ([sonnet_argv()], [f'sonnet {seat_session} {sonnet_pr}']))

            _review_clone, review_tree = repository_at(
                'review-clone', 'https://github.com/nifeos/r.git', 'lane/x')
            with lanes(seniors=False):
                agent, _owner = idle_senior(minutes=35, worktree=review_tree)
                ask_commands = Commands({
                    ('add', sonnet_pr): lambda _argv: (4, '', '', False)})
                r = passing(Board(waiting_lane(
                    waited(f'WAITING plan-review on {sonnet_pr}'),
                    labels=['security'])), ask_commands)
                review_list = (asks_in(r), ask_parts(r))
            review_ask = [sys.executable, os.path.join(detached, 'script', 'review_wait'), 'add',
                          sonnet_pr, 'plan', review_tree, '--parent', agent]
            review_wait = junior.load_beside('review_wait', junior.REVIEW_WAIT_PATH)
            real_fetch, real_stale = review_wait.fetch_pull_request, review_wait.load_stale_lanes
            many = {'totalCount': 0, 'nodes': [],
                    'pageInfo': {'hasNextPage': False, 'endCursor': None}}
            node = dict(lane(labels=['security']), state='OPEN', lastEditedAt=None,
                        labels={'totalCount': 1, 'nodes': [{'name': 'security'}]},
                        files=dict(many), closingIssuesReferences=dict(many),
                        headRefOid='a' * 40, changedFiles=0)

            class Trusted:
                @staticmethod
                def wait_author_trusted(_author):
                    return True

            def read_review(*args):
                if args[:2] == ('api', 'graphql'):
                    return json.dumps({'data': {'repository': {'pullRequest': node}}})
                raise junior.Failure('the review test reads no other path')

            try:
                review_wait.fetch_pull_request = lambda _pr: {'comments': [], 'reviews': []}
                review_wait.load_stale_lanes = lambda: Trusted
                plan = review_wait.review_model(
                    'plan https://github.com/nifeos/r/pull/3\n', run=read_review)
                final = review_wait.review_model(
                    'final https://github.com/nifeos/r/pull/3\n', run=read_review,
                    pr='nifeos/r#3')
            finally:
                review_wait.fetch_pull_request = real_fetch
                review_wait.load_stale_lanes = real_stale
            expect('security: its reviews go to Opus',
                   (review_list, plan, final),
                   (([review_ask], [f'review-asked 1 ({sonnet_pr} plan)']),
                    (junior.CLAUDE_OPUS, 'it carries the security label'),
                    (junior.CLAUDE_OPUS, 'it carries the security label')))
        finally:
            junior.resolve_models = resolve
            signal.signal(signal.SIGINT, interrupt)
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
    return cases, failures
