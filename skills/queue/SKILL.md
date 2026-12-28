---
name: queue
description: >-
  How a pull request in the nifeos and partsfoundry organizations reaches merge: how each
  repository arms one, what counts as armed, the watcher that waits on one (script/pr_wait), the
  routing table from a watcher's event to the action that clears it, the ownership table, the
  hourly board sweep, the owner seats each sweep check starts, the report line the orchestrator
  writes at each cycle start, before a long blocking command and at the end of every report, how
  it answers a refused GitHub read, and the repo-owner rollout's order, entry criteria and gate
  between seats.
  Load before arming, re-running, routing a stall, seating an owner or sweeping the board.
---

# The queue

An adopter outside nifeos and partsfoundry uses only the owner-line format below; its repository's
own `AGENTS.md` says how its pull requests are armed and swept.

Every open pull request in both organizations has something moving it to merge. This skill says
how to tell, and what to do when nothing is.

Small related changes of documents, issue forms and pins of our own repositories that are ready at
the same time in one repository go into one pull request, within the usual size limit
(`agents/repo-owner.md`, "Bundles"). One final review then reads them all.

## The roles

Three names say who acts, and a text uses the one it means:

- the **orchestrator** is the session that runs the queue: it seats lanes, arms pull requests and
  rules two-way doors. An ask on an item is ruled by the owner of its repository
  (`skills/writing/SKILL.md`, "Asking for a ruling");
- the **principal** is the session that starts what the orchestrator cannot, such as an Opus senior
  under Claude Code;
- the **architect** is the person who rules one-way doors. He also does what only a person can, such
  as a credential, a crates.io step or the desk of a bench session.

An agent that the orchestrator launched reports to the orchestrator. Its report names the principal
or the architect when the step is theirs, and the orchestrator passes that item on. The orchestrator
takes every other item itself and leaves none for someone else: where a row or a table says "report
it to the orchestrator" and the orchestrator is the one that acts on it, it keeps the item and does
the step. Its own reports go to the architect. A step of the principal goes in the same report,
named as the principal's, since an opencode session cannot message a Claude Code one.

A `WAITING` line does not wait on a role that no step has answer it (`agents/senior-engineer.md`,
"Work", step 9): the step goes in the report, or on the item as an `Ask:`. A line that does name a
role names one of these three. "Maintainer" is the ordinary word for a person who maintains a
project, in text for outside readers, and names no role.

## Arming, per repository

Read the repository's own `AGENTS.md` first; it wins over this table.

A workflow comment that says it does not arm, or that a person merges its pull request, is not a
hold and not an architect fork: arm any ready, green pull request by this table, including one a
bot or a workflow opened (a pin bump, generated pages, metrics). The holds are:

- a hold label: `needs-architect`, `needs-bench`, `blocked`, `held-by-lane` or
  `held-for-red-trunk`;
- a body line that opens `Do not mark this pull request ready`;
- a body line that opens `Held on` or `Blocked-by:`, or `Blocked on` or `Blocked by` and an issue or a
  pull request, even one inside a code block;
- an unresolved review thread, in every repository ("Routing"). `mergeStateStatus` does not name it;
- a draft, a red check or any other unmet branch rule (`mergeStateStatus` is not CLEAN).

| repository | how to arm |
|---|---|
| nifeos/nife | `helpers/arm.sh <N>`, after `gh pr ready <N>` and once the ready run's lint has passed (nife's lint fails a draft on purpose); the owner line is kept until then, as below |
| nifeos/record | `gh pr merge <N> --auto --merge`; the merge queue takes it from there |
| nifeos/basalt | `gh pr merge <N> --auto --merge` |
| nifeos/agent_workflow | `gh pr merge <N> --auto --merge` |
| nifeos/fuzz-host | `gh pr merge <N> --auto --merge` |
| a partsfoundry crate | `gh pr merge <N> --auto --merge` |

In a repository whose row waits for the ready run (`nifeos/nife`), the session that marks a pull
request ready keeps its owner line until it has armed it or routed the failure. It runs `gh pr ready
<N>`, then `script/pr_wait <owner>/<repo>#<N> --timeout 3000` ("The watcher"), arms on the `unarmed`
event, routes any other event by "Routing", and only then sets the owner to `none`. On `timeout` it
sets the owner to `none` and leaves the arming to the sweep's `arm` route ("Armed"). This binds a
Claude Code lane and an owner. An opencode senior cannot wait, so it releases the owner line after
`gh pr ready <N>` and ends with a `WAITING watch` line (`agents/senior-engineer.md`, "Ready and
arm"). A sweep starts no watcher and follows "The finished draft" instead.

## Armed

A pull request is armed when its checks are running or green and either it sits in a merge queue
(GraphQL `mergeQueueEntry` is not null) or auto-merge is set (`autoMergeRequest` is not null),
whatever its merge state. GitHub clears `autoMergeRequest` when a pull request enters a queue, so a queue entry
alone counts. Armed and CLEAN but not queued for two sweeps in a row is not armed: arm it again. A
pull request Dependabot opened is never armed again by this rule; it routes by "Dependency
reviews".

Marking a pull request ready asks for it to be armed. The sweep arms one that is ready, CLEAN, not
held and not armed, whoever its owner line names, and changes no owner line: `script/stale_lanes`
prints it with the route `arm`, and its header gives the exact test. It never prints one whose author
is not trusted, one from a fork, or one that waits for a review nobody has answered. Seven kinds are
not armed by this rule:

- a pull request Dependabot opened routes by "Dependency reviews";
- a ready one from a fork is reported to the orchestrator;
- a ready one by any other author who is not trusted, such as a workflow's pin bump, routes by
  "Routing";
- one with an unresolved review thread, which the script does not read, takes the threads-open row in
  "Routing";
- one recorded `parked: sweep (main red)`, or that the merge queue removed for the failure that an
  open `main-red` issue names, while such an issue by a trusted author (by the test in "Seating
  owners") stands in its repository, takes the `main-red` row in "Routing" (`agents/shepherd.md`,
  "Stalled lanes", says how to read the removal);
- one whose review wait was answered by anything but a final review that is clean on the current head
  (`agents/senior-engineer.md`, "Ready and arm") goes to a senior. The shepherd reads the review first
  (`agents/shepherd.md`, "Stalled lanes");
- one where a body line or a comment by a trusted author keeps the arming for someone is reported to
  the orchestrator.

## The owner line

The first line of every lane's pull request body is
`` **Lane:** `<branch>` · **Owner:** `<owner>` since <UTC time> ``, the time written as
`2026-12-13T18:00Z`. `<owner>` is `<harness>@<host>/<agent>`, or `none` when nobody owns it.

- `<harness>` is `claude-code`, `opencode` or `hermes`.
- `<host>` is the machine's short hostname, lowercased (`hostname -s`).
- `<agent>` is the id that names you: your UUID in this machine's agent ledger (README, "Agent
  IDs"), or, where the ledger has no row for you, the handle, session id or fixed string your
  launcher writes at the top of the brief.

A claim passes the owner in `NIFE_CLAIM_OWNER`, which the repository's claim command (for example
nife's `script/claim`) checks against the harness the shell runs under. Each harness sets a
different variable, so each reaches the string its own way:

| harness | what it sets | the owner string |
|---|---|---|
| `claude-code` | `CLAUDECODE=1` | `claude-code@<host>/<uuid>` |
| `opencode` | `OPENCODE=1` and `OPENCODE_SESSION_ID` | `opencode@<host>/<uuid>` |
| `hermes` | `HERMES_SESSION_ID` | `hermes@<host>/<id>`, fixed for the agent |

- Under **Claude Code**, `: lane-owner` in Bash answers with the string: the rule hook reads the
  ledger and gives your UUID, or your handle where the ledger has no row for you. Without an
  answer the hook is not wired on this machine; stop and report.
- Under **opencode**, `: lane-owner` answers the same way when opencode runs with this
  repository's configuration (`script/opencode_junior`): the plugin sends the session's first
  message and its parent session, so the hook binds your row, or mints it under its parent, before
  it answers. Where opencode runs without that configuration, no rule hook sees the command, and
  the `<agent>` part is `$OPENCODE_SESSION_ID`, the `ses_...` value its shell holds.
- Under **Hermes**, no rule hook sees the command, and its tools run one command at a time, so
  `: lane-owner` is not available. The owner is fixed for the agent rather than for the session,
  and the launcher writes it at the top of the brief, as `hermes@<host>/<id>`. The lane passes
  that string in `NIFE_CLAIM_OWNER`. When nothing names one, and neither `CLAUDECODE` nor
  `OPENCODE` is 1, the claim command derives `hermes@<host>/$HERMES_SESSION_ID`, and refuses the
  claim with a line naming the variable when it is unset. The derivation is the fallback: a lane
  that has the fixed string uses it, so a resumed session keeps its owner.

Rules:

- **Edit** a pull request's body only with `script/pull_request_body`, from a checkout of
  nifeos/agent_workflow, whichever role you have. `read <owner>/<repo>#<N> <file>` gets the body,
  and `write <owner>/<repo>#<N> <file>` sends your edit of that file. `write` refuses (exit 3) when
  the body changed since the read: read it again into another file and make your edit there. Never
  send a body from an older draft. `owner` changes the owner line alone.
- **Check** before any edit in a worktree: read the line
  (`gh pr view <N> --json body --jq .body | head -1`). Take the lane only when it names `none`,
  names you, or the line is missing its owner part (an older claim). A line that names you by a
  handle while you have a UUID is yours: take it again with the UUID. A line that names another
  agent by a handle is refused as missing its UUID; its owner takes it again with the UUID, and
  anyone else stops and reports it. Any other owner is live until the orchestrator or the shepherd
  releases it: stop and report the line. An owner that the brief of a pass names as ended
  (`idle-lane`) is released: take the line from it, with `--from` that owner. When the line names
  anyone else by then, stop and report it.
- **Take** the lane: rewrite the line with your owner and the time (`script/pull_request_body owner
  <owner>/<repo>#<N> --from <the owner you read, or none when the line has no owner part> --to <your
  owner>`, which leaves the rest of the body unchanged and refuses (exit 3) when another agent has
  written the line since: check it again), then record it in the worktree, where git hooks can read
  it: `git config extensions.worktreeConfig true` and `git config --worktree lane.owner <owner>`.
  Run both in the lane's own worktree, never in the main checkout: `git worktree add` copies that
  setting from the checkout it runs in, so a value there names an ended owner in every later
  worktree.
- **Hand off**: a lane that ends sets `none` with the time (`script/pull_request_body owner ...
  --from <the present owner> --to none`). The shepherd releases a lane the same way on a `new-lane`
  or `release` route (`agents/shepherd.md`, "Stalled lanes"), or when `continue` refuses the owner's
  session because it is over the token ceiling ("Routing"), and the orchestrator one whose owner it
  knows has ended; the next agent takes it. Nobody writes another agent's id onto the line, except
  that a bracketed lane's specifying senior writes the owner string that `script/opencode_junior
  mint` printed for the junior it is about to start (`agents/senior-engineer.md`, step 6). In a
  bracketed lane, whoever runs the junior waiter releases the junior's owner when the junior ends
  and `script/orchestrator take` lets it go on ("The junior waiter"), or a pass, for an end that
  nobody took in ten minutes, or whose taker started no senior within five. A pull request parked
  for the architect or the bench has its owner set to `none`, with the time, when it is parked.
- **A remote owner goes stale.** An owner on another host cannot be asked whether it still runs, so
  its pull request answers for it. It is stale when its `since` time and the newest push, body edit,
  and comment or review by a trusted author ("Routing") are all more than two hours old.
  `script/stale_lanes` prints `release` for a stale one and `leave` for a live one, and neither for a
  pull request whose own author is not trusted. On `release` the shepherd reads the pull request
  again, posts `Owner stale: <owner> idle since <time>; released`, with the newest of those times,
  sets the owner to `none`, and routes the pull request in the same turn as one that nobody owns. A
  line that ends in `waiting a comment was edited by another account` is the exception: the shepherd
  releases the owner and goes no further (`agents/shepherd.md`, "Stalled lanes"). One that is armed
  and can still move is left to the queue, and a fork's owner line is never read this way.
- **Juniors** work under the owner their brief names: the senior's, or in a bracketed lane their
  own string. They read the line, confirm it, and never rewrite it or set `lane.owner`. Where the
  rule hook is wired, it lets a `junior-engineer` commit under an owner whose UUID is among its
  ancestors in the ledger, or under any owner named by a handle. In a bracketed lane the line
  names the junior itself, so the hook's ledger allows it; the senior takes the line back for its
  own string when it returns.
- The ownership table's owner column copies the line, except on a pull request that is not accepted
  ("The ownership table").

## The watcher

Agents never poll. `script/pr_wait <owner>/<repo>#<N>` polls for them and exits on the first
event. Its header holds the contract: at least 300 seconds between polls, GraphQL only except one
branch rules read for the pull request's base branch with
`gh api repos/<owner>/<repo>/rules/branches/<base>`, `mergeQueueEntry { state }` for the queue,
never `gh run watch`, and it changes nothing. Exit 0 prints `merged <target> <sha>`. Exit 2 prints
`event <target> <kind> <detail>`, and `<kind>` keys the table below. Start it again after acting on
its event.

A watcher wakes only an agent that is still there to receive its exit, so where it runs depends on
the harness:

- Under **Claude Code**, start it as a background command and end the turn: the harness wakes the
  session that started it when it exits.
- Under **opencode**, a background command's exit reaches nobody once the run ends (on Linux the
  launcher also kills it). A shepherd runs a watcher only in the foreground of its turn, as one
  shell call whose tool timeout is 600 seconds longer than the watcher's (`script/pr_wait
  <owner>/<repo>#<N> --timeout 3000`, with a tool timeout of 3600000 milliseconds), and only on
  the one pull request its brief names with `watch <owner>/<repo>#<N>`. The event line returns to
  the same turn. Every other pull request that needs a watch run gets the row
  `parked: sweep (no watch run)` ("The watch run"), and the watched one gets
  `parked: sweep (watcher timeout)` when its watcher exits `timeout`: the shepherd records the
  row in the local state with `script/ownership_table set parked <owner>/<repo>#<N> sweep
  "<reason>"`.

A row whose mover is a watcher names it with its evidence, `watcher on <owner>/<repo>#<M> by
<owner string>`. `<M>` is the pull request the watcher runs on, the row's own or a blocker, and the
owner string is the agent that receives its exit, written as on an owner line ("The owner line").
The row is the local state annotation recorded with `script/ownership_table set watcher
<owner>/<repo>#<N> --target <owner>/<repo>#<M> --by <owner string> --pid <pid> --host <host>
--start <time>`, for a watcher you started, once it has started: it names `<M>`, the owner string
that receives the exit, and its pid, host and start. `--host` is the host part of the owner string,
the text between `@` and the first `/`. It holds while both are true:

1. `script/owner_state show <owner string>` prints `running`, or `idle` for a `claude-code` owner;
2. on the owner's host, `pgrep -f '[p]r_wait <owner>/<repo>#<M>( |$)'` exits 0 (the bracket keeps
   the pattern from matching the shell that runs it).

`unknown` from the first test does not hold.

An owner on another host is that host's to check. A row that fails either test names a watcher
nobody runs: the sweep records the replacement or `clear`s the local annotation, routes the pull
request (step 4), and records `parked: sweep` when `pgrep` still finds a watcher on `<M>` failing
the first test, so no second watcher starts on `<M>`.

Start a watcher with its target first and any option after it
(`script/pr_wait <owner>/<repo>#<N> --timeout 3000`), so the second test finds it. Record it by
the recipe for the harness, and only once it has started:

- Under **opencode**, start and record the watcher in the one foreground shell call (the 3600000
  millisecond tool timeout):

  ```sh
  script/pr_wait <owner>/<repo>#<M> --timeout 3000 & w=$!
  script/ownership_table set watcher <owner>/<repo>#<N> --target <owner>/<repo>#<M> --by <own owner string> --pid "$w" --host <host part of the owner string> --start "$(date -u +%Y-%m-%dT%H:%MZ)" || { kill "$w"; echo 'watcher not recorded'; }
  wait "$w"
  ```

  The call stays in the foreground until `wait` returns the event line, so the shell call does not
  return while the watcher runs.
- Under **Claude Code**, run the same commands as the one background command of the turn, then
  end the turn:

  ```sh
  script/pr_wait <owner>/<repo>#<M> --timeout 3000 & w=$!; script/ownership_table set watcher <owner>/<repo>#<N> --target <owner>/<repo>#<M> --by <own owner string> --pid "$w" --host <host part of the owner string> --start "$(date -u +%Y-%m-%dT%H:%MZ)" || { kill "$w"; echo 'watcher not recorded'; }; wait "$w"
  ```

  `$!` is the watcher's own pid, so no `pgrep` pid lookup is used; the harness wakes the session
  when `wait` returns the watcher's exit.

If `set watcher` fails, the `||` stops the watcher so it does not run unrecorded, and the shepherd
reports `watcher not recorded` to the orchestrator.

## The watch run

An opencode shepherd starts no watcher except on the one pull request its brief names with
`watch <owner>/<repo>#<N>` ("The watcher"). On a sweep, and on any brief other than `watch`, it
leaves each pull request that needs a watch run and that it does not route to another mover in the
same turn with the row `parked: sweep (no watch run)`, recorded with `script/ownership_table set
parked <owner>/<repo>#<N> sweep "no watch run"` ("The ownership table"), and ends its report with
one line for each: `WAITING watch <owner>/<repo>#<N>`. A pull request needs a watch run when no
live lane or junior owns it, no watcher annotation on its local state row holds by the two tests
under "The watcher" (an armed pull request renders `queue` before its annotation, so read the
state row), and either it is armed (`queue`), or it is ready with checks running and
`script/pr_wait` would report no event on it now (not BEHIND, not DIRTY, no failed check). A
Dependabot pull request that waits on a command's answer gets no `WAITING watch` line:
`script/pr_wait` has no new-head event, so the next sweep's `script/dependency_verdict stall` is its
mover, and its row is `parked: sweep (dependabot command)`, recorded with
`script/ownership_table set parked <owner>/<repo>#<N> sweep "dependabot command"`. The parked
annotation renders in place of a GitHub-derived `lane <agent id>` mover; an armed pull request still
renders `queue`. A pull request whose local state row holds a `watcher` annotation that holds by
both tests keeps it and gets no line. A shepherd gives no `WAITING watch` line for a pull request
whose local state row holds `parked: sweep (watch queued)` while `script/opencode_junior status`
prints a `queued` line whose `owner=` is its launcher's owner string (it ends in its parent's UUID,
or reads `none` when its parent is `none`): a queued request starts a watch run later.

Whoever launched the shepherd reads its report, and whoever launched a senior reads the same line in
its last comment (`agents/senior-engineer.md`, "Ready and arm"). For each `WAITING watch
<owner>/<repo>#<N>` line it starts one `watch` run from a checkout of nifeos/agent_workflow on its
host. Before each start, run `script/opencode_junior status`. Start nothing, and record that pull
request's row `parked: sweep (no launcher slot)` when the `slots` line shows every slot in use
(`<n>/<n>`), or `parked: sweep (per_owner cap)` when the `policy` line's `per_owner` is under 2 or
the `row` lines whose `owner=` is the launcher's owner string (`<harness>@<host>/<uuid>`, or `none`
when it has no UUID) leave fewer than 2 free admissions, in the local state with
`script/ownership_table set parked <owner>/<repo>#<N> sweep "<reason>"`; report it to the architect,
or to the orchestrator when you are not the orchestrator, and when `per_owner` is under 2 say that
the policy needs `per_owner` at least 2 so one watch run leaves the launcher an admission for the
next sweep or a Flash senior it starts. Otherwise write a file outside every repository whose only
line is `watch <owner>/<repo>#<N>`, and run, with `<uuid>` your own agent UUID from your Agent line,
or `none` when you have none:

```
script/opencode_junior start <checkout> <brief-file> --agent shepherd --parent <uuid> --detach --pull-request <owner>/<repo>#<N>
```

A start that prints `session <session>` has a watch run. The watch run starts `script/pr_wait
<owner>/<repo>#<N> --timeout 3000` in the foreground of its turn and records the row `watcher on
<owner>/<repo>#<N> by <its owner string>` in the same shell call that starts the watcher, by the
harness recipe in "The watcher": run `script/pr_wait <owner>/<repo>#<N> --timeout 3000 & w=$!`, run
`script/ownership_table set watcher ... --pid "$w" ...`, then run `wait "$w"`. A start that prints
`orchestrator: queued <position> (<reason>)` leaves a request that `script/opencode_junior drain`
starts later, and no command removes it: record that pull request's row `parked: sweep (watch
queued)` in the local state with `script/ownership_table set parked <owner>/<repo>#<N> sweep "watch
queued"` and report the printed line and its reason to the architect, or to the orchestrator when
you are not the orchestrator. A start that exits non-zero or is refused records `parked: sweep
(start refused)` with the same `set parked` command and reports it to the architect, or to the
orchestrator when the launcher is not the orchestrator. A launcher that cannot start a watch run,
because `script/opencode_junior start` is refused (an opencode session with this repository's
configuration, or any session a launcher started) or because its harness gives each shell call its
own process namespace and a detached run dies with the call, reports every `WAITING watch` line as a
step of the principal, which starts the watch runs from a Claude Code session or a shell on the
host; the rows stay `parked: sweep (no watch run)` until then. Under Claude Code the launcher runs
`script/opencode_junior wait <session>` in the background for each watch run, and reads its last
message as a shepherd report: it starts the `WAITING watch` lines it names, and acts on every
`ORCHESTRATOR` line as "The roles" says.

`script/orchestrator pass` starts them too, from the last messages of the shepherds and seniors that
ended on its host in the last two hours (`script/orchestrator_pass.py`, "THE WATCH RUNS"). It
records no row for one that it does not start: its line in `pass.log` says why, and the row stays as
the sweep left it. While `script/orchestrator status` says `timer on`, the orchestrator's session
starts none of them, whatever the waiter rows of "Routing" say.

A watch run holds one launcher slot and one of its requester's `per_owner` admissions until it
ends; the launcher starts one only with `per_owner` at least 2 and two of its owner's admissions
free, so one stays for the next sweep or a Flash senior it starts. On a route that gives the
pull request another mover, it clears the watcher annotation and applies the route, as the watcher
bullet and the routing table say, and ends; on a route that leaves the row
`parked: sweep`, it records the row that route gives and ends; when its watcher exits `timeout`,
it records `parked: sweep (watcher timeout)` with `script/ownership_table set parked
<owner>/<repo>#<N> sweep "watcher timeout"` and ends, and the next sweep routes the row. In a
watch run, a route it cannot launch from its session, as when `script/opencode_junior start` is
refused, gets a pull request comment naming the route and the row `parked: sweep (<route>)`,
recorded with the same `set parked` command, where `<route>` is the routing table's event kind
(for example `parked: sweep (behind)`). No timer and no polling agent runs.

## The junior hand-off

A session that `script/opencode_junior` started cannot start a junior: the launcher refuses it,
because every process under a launched session ends with that session. Such a senior (or a shepherd,
for a mechanical cause) mints the junior, takes the lane for it and runs `script/opencode_junior
hand-off`, which records the start on that host and prints `WAITING junior-start <session> on
<owner>/<repo>#<N>`. The senior posts that line and ends.

On a lane the trial of #768 picks, the senior makes the change itself and starts no junior
(`agents/senior-engineer.md`, "Making the change itself"): it makes no hand-off, keeps the owner
line while it works, and starts the final review, which stays with Claude in a session of its own.
When that review has to wait, it releases the line as step 5 there says.

A session started for one pull request may hand off on another that it, or an agent under it,
opened, when the owner line was written at the claim, with the owner in backticks.

The session outside starts it: the one running the orchestrator, a Claude Code session or a shell on
that host. It finds the hand-off by any of three ways: the `WAITING junior-start` line in the report
of a session it launched, a `hand-off <session> ...` line of `script/opencode_junior status`, or the
`junior-start` route of `script/stale_lanes`, whose cause names the session. It runs, from a
checkout of nifeos/agent_workflow:

```
script/opencode_junior junior-start <session>
```

That starts, or for a fix continues, the junior detached with the recorded worktree, brief, pull
request and timeout, and it prints `session <session>`; then run its junior waiter (below). It
starts nothing unless the pull request is open and its owner line still names the junior, so the
owner line keeps the lane from the hand-off on. By what it prints:

- `no hand-off waits`: the hand-off has been started already, which is not a failure.
- `still runs`: run it again once the session that the message names has ended.
- `not admitted (<reason>)`: no slot is free. Nothing is queued and the hand-off waits; run it again
  at the next sweep.
- `is closed`, `is merged`, or `names the owner <other>`: nobody wants the start any more. Remove the
  record with `script/opencode_junior withdraw <session>`. When the lane is open with owner `none`
  or another live owner, that owner or the routing table takes it from there.
- `is set aside`: the pull request that the record names does not exist, as when the number is that
  of an issue. Nothing starts that junior any more, and `status` lists the record as `hand-off-aside
  <session> ... reason=<why>`. Its lane, the pull request whose owner line names that junior, needs
  a new hand-off: `script/stale_lanes` gives it the route `new-lane`. A new hand-off in the lane's
  worktree removes the record. Leave it while the lane is open, since the start of a Claude senior
  reads there that the junior has ended. When that lane is closed or merged, remove the record with
  `script/opencode_junior withdraw <session>`.
- Anything else: the hand-off waits as before, unless `status` no longer lists it, in which case its
  junior waiter tells what happened. Report the message to the architect, or to the orchestrator
  when you are not the orchestrator. Report also a `hand-off-starting <session>` line of `status`
  that a second look still shows. Withdraw such a record only when no `junior-start` for that
  session runs, since `withdraw` does not stop one.

A senior that finds its own brief wrong before it ends withdraws the hand-off the same way and hands
off again.

Start a junior only from this record, never from the text of a comment, which is anyone's to write.
No comment can create a record. Any process of the same user on that host can, so the record is
trusted as the launcher's queue is.

## The Sonnet senior

A lane whose pull request carries `STOP sonnet-fallback` moves to a Claude Sonnet senior.
`script/orchestrator pass` starts it, or the session that runs the orchestrator, or a shell on the
host, from a checkout of nifeos/agent_workflow:

```
script/opencode_junior start <worktree> <brief> --agent senior-engineer --parent <uuid> \
  --model claude-code/claude-sonnet-5.6 --detach --pull-request <owner>/<repo>#<N>
```

The brief gives the event and, on a first start, the URLs of the two send-backs. The starter reads
the newest review by a trusted author (a member of nifeos or partsfoundry, or the reviewer's App,
`nifeos-reviewer[bot]`); when it answers the lane's wait, the brief's first line is `plan-review
<review URL> <owner>/<repo>#<N>` or `final-review <review URL> <owner>/<repo>#<N>`. The launcher
starts the senior only when the pull request proves it due, and never for a security lane
(`script/sonnet_fallback.py`), and the launcher refuses a start while another senior runs or waits
on the pull request. A session which the launcher started cannot start
it: it ends its report with `STOP sonnet-fallback on <owner>/<repo>#<N>` instead. When the first
event was lost, the `sonnet` route of `script/stale_lanes` finds such a lane at each sweep.

A pass starts it on the STOP, after an answered plan or final review, after its junior's end and
after the end of a named wait (`script/sonnet_fallback.py`, "WHAT ENDS A WAIT"), and releases the
owner line of an ended junior first (`script/orchestrator_sonnets.py`, "THE SONNET
SENIORS"). After a refusal, a run that Claude Code did not start, or a lane it holds, it tries again
after 60 minutes, and the reason is in `pass.log`. When only a person or another agent can clear the
reason, a pass also posts one `Ask:` on the pull request and adds `blocked`
(`script/orchestrator_asks.py`), and the lane waits for its ruling. The repository owner reads it as
any other ask: it clears a cause that an agent can clear, such as a missing `Security: no` line, by
the test in `script/senior_model`, and then posts the ruling. A pass records no row. The table is
for a start that a session, a shell or a shepherd makes:

| outcome | next |
|---|---|
| started | run `script/opencode_junior wait <session>`, never with `--line`, which can cut off why Claude Code did not start; its exit is the senior-waiter row |
| `orchestrator: queued` | record `parked: sweep (sonnet start)`. `drain` starts it, and tests the pull request again. The next sweep clears the row when the owner line names the senior, leaves it while `script/opencode_junior status` prints the queued line, and otherwise runs the command again |
| `the <role> <session> still runs in <directory>; nothing started` | leave the owner line as it is, and record `parked: sweep (sonnet start)`; the next sweep runs the command again |
| `sonnet senior refused` for a missing `Security: no` line | apply the test in `script/senior_model`; add the line and start again, or report a security lane to the orchestrator as a step of the principal |
| `sonnet senior refused` for a cause that ends without this start: another senior runs or waits there; the owner line names an agent; it waits on `needs-architect` or `needs-bench`; an `Ask:` waits for its ruling; it waits on a review that nobody has answered, on a named wait that has not ended, or on a junior that still runs on this host; or GitHub could not be read | leave the lane as it is, and record `parked: sweep (sonnet start)`, unless its row already reads `parked: architect` or `parked: bench` |
| `sonnet senior refused: it is not an open draft`, and the pull request is closed or merged | clear its row |
| any other `sonnet senior refused`, such as a security lane, a ready pull request, a list longer than one read shows, 10 starts in 24 hours, or a wait on a junior for which `script/opencode_junior wait <session> --timeout 0` prints `no detached session` | report it to the orchestrator with the reason, and name the principal when it is a security lane, clear any `parked: sweep (sonnet start)` row, and record none. The `sonnet` route lists the lane again at each sweep while its STOP stands, unless the body was edited after a review that followed the STOP: then record `parked: sweep (sonnet start)` instead of clearing it. Do not start it again for a cause that still holds: name it in the report with that cause |
| ended with `Claude Code did not start the senior-engineer` | record `parked: sweep (sonnet start)`; the next sweep runs the command again |

## The Opus senior

Over a `claude_seniors` of 0 in the host policy's `[host]` (0 when absent),
`script/orchestrator pass` starts the Claude Opus senior of a security lane, one labelled `security`
or whose body states `Security: yes`, after an answered plan or final review, after its junior's end
and after the end of a named wait (`script/sonnet_fallback.py`, "WHAT ENDS A WAIT"), and releases
the owner line of an ended junior first (`script/orchestrator_sonnets.py`, "THE OPUS SENIORS").
At 0 the principal starts it as before. In `pass.log`, `claude-rests` says that a
Claude senior did not start within the last 60 minutes, so the pass starts none; `opus-bound` that
as many Claude seniors run as the host allows; `opus-held` why the pass holds the lane or the
issue. For an issue that has no pull request, `opus-rests` says that it was tried or refused within
the last 60 minutes, `opus-failed` that its proof or its start failed, and `opus-owner-cap` that the
pass's own owner has no admission to spare. The launcher
refuses a second senior on the pull request. When only a person or another agent can clear what
holds the lane (no worktree on this host, two runs that did not move it, three refused starts, or a
list on the pull request that is longer than one read shows), a pass also posts one `Ask:` on the
pull request and adds `blocked`, and the lane waits for its ruling, which the repository owner gives
as for any other ask.

A sweep still reports such a lane to the orchestrator as a step of the principal. On a host whose
policy sets `claude_seniors`, the principal leaves it to the pass, save a lane that the pass will
not start, whose senior the principal still starts by hand, after taking the owner line. Such a lane
is, for example, security work only by a file or by the issue it closes, until it has the label
`security`; or its owner line names an ended senior; or the pass holds it (`opus-held`) and no
`Ask:` on it waits for a ruling; or the pass counts it as `opus-elsewhere`, since this host has no
session or worktree of it, and no pass on its own host starts it. While an `Ask:` waits, the
principal starts the senior only to take its option B: the new owner goes on the owner line first,
and the ruling is posted after that. `script/orchestrator pass --dry-run` prints `skip opus` with
the reason for a lane that is not due or whose owner line names an agent.

On such a host, the agent that routes an `opus` arm, or whose start with `--pull-request` the
launcher answers with `senior refused: <reason>; a security lane takes a Claude Opus senior`, makes
the lane one that a pass finds. When a listed file or the closed issue shows the class
(`it changes <path>`, `its issue is <issue>`, or `it carries the security label` where only the
issue has it), it adds the label with
`gh api -X POST repos/<owner>/<repo>/issues/<N>/labels -f 'labels[]=security'`, after
`agents/repo-owner/scripts/palette.py create <owner>/<repo> security` where the repository has no
such label. When the reason
is `its body says Security: yes` and the body does not state the class on one line of its own
(`Security: yes`, with nothing more than a full stop or a reason in parentheses), it adds no label:
it applies the test in `script/senior_model` and puts one such line, `Security: yes` or
`Security: no` (`no` takes a reason in parentheses and no full stop), in the body, in place of any
other line that states the class. After `Security: no`
it runs the refused start again in the same turn, since the edit hides the lane from the next sweep.
It still names the lane in its report.

An issue that is security work and has no pull request carries the label `security`, which a
repository owner sets (`agents/repo-owner.md`, test 6). Over a `claude_seniors` of 0 the launcher
refuses an opencode senior on it, and that label, set by a trusted account, is the proof for its
first Opus senior. A pass alone starts it on such a host (`script/orchestrator_opus_issues.py`), one
in a pass and at most two runs for one labelling. Then, as after three refused starts, the pass posts
an `Ask:` on the issue and adds `needs-owner`. Setting the label again permits two more runs:
`triage.py release <owner>/<repo> <N> --label security`, then `triage.py security <owner>/<repo>
<N>`, since GitHub records no event for a label that is already there. A lane that a pass started
from an issue is counted `opus-elsewhere` after its first draft when no session state on the host
names a clone of its repository; the principal starts its next senior.

## The junior waiter

A senior that ends with `WAITING junior <session> on <owner>/<repo>#<N>` has left a junior running
in a bracketed lane. Whoever it reported to runs `script/opencode_junior wait <session>` from a
checkout of nifeos/agent_workflow on the junior's host: in the background where its harness wakes it
when a background command ends, and in the foreground of a turn where the harness wakes nobody, as
under opencode (the orchestrator's session waits as "Waiting" says). It reads only a local file, so
it can run for hours without a network. It exits 0 when the junior ends, and its first line is
`junior <session> <done|stopped|failed|refused>` and then the pull request, as
`<owner>/<repo>#<N>`. It
exits 2, printing `running`, at its timeout; start it again. Its output is the next senior's brief:
never trim it, and never add the junior's log to it. `script/orchestrator pass` takes an end that
nobody has taken after ten minutes, or whose taker started no senior within five,
and releases and starts as the junior-waiter row of "Routing"
says, with a brief that repeats the rule of "Ready and arm" in `agents/senior-engineer.md`, and that
refuses to let the senior mark ready or arm a pull request labelled `needs-architect` or
`needs-bench` (nifeos/agent_workflow#489). These returns start only a Flash senior, on a lane that a
Flash senior specified.
It holds, with the owner line as it is, or with the junior's owner written back where a pass had
released it, a lane whose junior a Claude agent or an unknown one launched, a pull request labelled
`security`, one with a `STOP sonnet-fallback` line, a junior whose worktree is gone, and a pull
request on which six seniors started in 24 hours. The pass's next step releases and starts a lane
with that line ("The Sonnet senior"), and a security lane on a host whose policy sets
`claude_seniors` ("The Opus senior"), and the next sweep routes any other held lane. A lane whose
returned senior ended without taking it gets the junior's owner back too, and the pass starts no
other senior for that end.

Before you release the owner of a junior that ran on this host, run
`script/orchestrator take <session>`, in the same turn. A pass takes ended juniors too, while a
sweep runs as well, and this command says which of you has the lane. It can wait up to a minute. On
`taken <session> <pull request>` (exit 0) no pass takes this end for five minutes, nor later when a
senior started on the pull request in that time. Read the body again now. When its
owner line still names the junior, release the owner and start the senior in the same turn. When it
names anyone else, or `none`, change nothing and start nothing. On `untracked <session>` (exit 4),
go on as for `taken` once `script/owner_state show <owner>` says `ended`. On `left <session> <pull
request> (<why>)` (exit 3) a pass or another run has it: change nothing on the pull request, start
nothing for it, leave its row as it is and go on. On any other exit, do as for `left` and report the
line.

When the start of the returning Flash senior prints `orchestrator: queued`, or `the <role> <session>
still runs in <directory>; nothing started`, leave the owner line as it is and record `parked: sweep
(senior start)`. A launched shepherd's start always prints `orchestrator: queued`, and a sweep
leaves the row while `script/opencode_junior status` prints a `queued` line whose `worktree=` is the
pull request's. The next sweep reads the pull request first. The junior's line is the newest
`WAITING junior <session>` or `WAITING junior-start <session>` line by a trusted author, and its
session is the junior's in both forms. The sweep clears the row, starts nothing for it and routes
the pull request as usual in each of these cases: it is closed, merged or armed; its owner line
names an owner; it has no junior's line; or a trusted author's `WAITING`, `STOP` or `Ask:` line is
newer than the junior's line, since a senior has then answered this end. Otherwise it runs
`script/orchestrator take <junior session>`. On `left` it leaves the row. On `taken` it reads the
pull request again and makes the same tests. When none of them clears the row, it starts the senior
again, with the output of `script/opencode_junior wait <junior session> --timeout 0` as the brief;
here an owner line that names `none` is what it expects, and no reason to stop. On any other answer
it leaves the row and reports the line to the orchestrator.

Record the same row when a Flash senior started on an answered review wait prints either line. When
the newest `WAITING` line is a review wait, this paragraph decides the row, not the one above. The
next sweep leaves the row while `script/opencode_junior status` prints the queued line. It clears
the row and routes the pull request as usual in each of these cases: it is closed, merged or armed;
its owner line names an owner; or a trusted author's `WAITING`, `STOP` or `Ask:` line is newer than
the review, since a senior has then answered it. Otherwise it follows the `new-lane` route of
`agents/shepherd.md` for that pull request in the same turn, and clears the row once the senior
starts. `script/stale_lanes` does not list a lane whose body was edited after the review.

The same command waits on a session of another role that names a pull request, a senior or a watch
run. Its first line is then `<role> <session> <ended|failed|refused> <owner>/<repo>#<N>`, for
example `senior-engineer <session> ended ...`. `ended` says only that the session exited 0, or
recovered from an error and finished. `failed` says
that it timed out, was killed or ended in an error. `refused` says that the provider refused its
first request, or Claude Code ended before it did any work. None is a junior's end, so its output is
no senior's brief: route it by the row for that role in "Routing". Read only a `WAITING` or `STOP` line
newer than the start that the output's last line names, since an older one is an earlier session's.

## Routing

Read the pull request before acting, because an event can be a moment stale. Each event gets one
action: the first row that matches it.

An unresolved review thread holds the arming in every repository: route the pull request by the
threads-open row instead of arming it. List the threads with the first query in
`agents/senior-engineer.md`, "Review threads"; `mergeStateStatus` does not name them.

| event | action |
|---|---|
| `check-failed`, and the log shows a flake or an infrastructure failure (a lost runner, a network timeout, a rate limit, or an `actions/checkout` that could not reach github.com) | re-run the failed jobs once (`gh run rerun <run> --failed`); a second failure on the same check routes as a real one, unless its log still shows the infrastructure signature. A job that failed in checkout did not read the change, so its name is not evidence about it |
| `behind`, `dirty`, `check-failed`, `queue-unmergeable`, `ejected` or `threads-open`, on a pull request Dependabot opened | `behind` or `dirty`: first run `script/dependency_verdict stall` ("Dependency reviews"); when it prints `clear`, run `script/dependency_verdict arm-run`. When that prints anything but `none`, act on its row there. On `none`, when `script/dependency_verdict read` does not print `flagged` or `needs-lane`, comment `@dependabot rebase` on it, and its new head waits for a new review. When `read` prints `flagged`, act on that row, and comment `@dependabot rebase` only once its ruling accepts the head. `check-failed`: run `script/dependency_verdict stall`, `arm-run` and then, on `none`, `read`, as "Dependency reviews" says. When `read` prints `needs-lane`, `flagged` or `none`, act on that row. On `nothing-flagged`, do not arm it: when the log shows that code in this repository fails to compile or fails a test because of the new version, act on the `needs-lane` row; for any other cause, report it to the orchestrator. Any other event: report it to the orchestrator. Never push to it, and never brief an agent to push to it or arm it |
| `check-failed`, `queue-unmergeable` or `ejected`, and an open `main-red` issue by a trusted author (by the test in "Seating owners") in that repository names the failure in the log: the same check and, where the issue names a section or a test, the same one; or a sweep reads an open pull request recorded `parked: sweep (main red)` that has one of these events, or that `script/stale_lanes` prints with the route `arm` | the exceptions first: a pull request Dependabot opened takes the row above, not this one; a pull request that closes such an issue or whose body says `Part of` it, and one whose log shows another failure too, take their own rows below. While any open `main-red` issue by a trusted author stands in that repository, start nothing, arm nothing, and record `parked: sweep (main red)`. At the first sweep that finds none open, act as follows, and clear the record only once the junior has started or the pull request is armed; when a start is refused, keep the record for the next sweep. When the head already contains the fix, or the pull request is a draft, clear the record at once and route it by its own row. For `check-failed`, start a `junior-engineer` to merge main in, and arm the pull request when its checks are green; for `queue-unmergeable` or `ejected` with green checks on the head, arm it again by the table above; when GitHub reports a conflict, use the `dirty` row. A failure after that takes its own row |
| `unarmed` or `auto-merge-off`, and the pull request is ready and green, and Dependabot did not open it | report one from a fork to the orchestrator; otherwise arm it, by the table above; with an unresolved review thread, take the threads-open row instead |
| `unarmed` or `auto-merge-off` on a pull request Dependabot opened (`dependabot[bot]`) | "Dependency reviews" below |
| `behind` or `dirty` with a mechanical cause (main to merge in, a CHANGELOG conflict, a pin bump) | a `junior-engineer`, with a short specification in its brief |
| `check-failed` on a real test, proof or design failure; `queue-unmergeable` or `ejected` with a cause in the code | resume the agent the owner line names where its harness has a way to message it (SendMessage, or `script/opencode_junior continue`); otherwise, or when nobody owns the lane, start a `senior-engineer` with the event in its brief. When `continue` refuses the session because it is over the token ceiling, that agent has ended: start a fresh `senior-engineer` with the event in its brief, and release the owner line in that turn, as for the `new-lane` route (`agents/shepherd.md`, "Stalled lanes"). |
| `threads-open` | resume the senior the owner line names where its harness has a way to message it (SendMessage, or `script/opencode_junior continue`); otherwise, or when nobody owns the lane, start a `senior-engineer` with the event in its brief. When `continue` refuses the session because it is over the token ceiling, that agent has ended: start a fresh `senior-engineer` with the event in its brief, and release the owner line in that turn, as for the `new-lane` route (`agents/shepherd.md`, "Stalled lanes"). The senior replies on each open thread and resolves each thread whose finding is answered (`agents/senior-engineer.md`, "Review threads"); a shepherd never resolves a thread. When a senior's comment by a trusted author already names every open thread as one with an untrusted author, start no senior: report the pull request to the orchestrator |
| a draft | read its hold paragraph (`Held on`, `Blocked on:`, `Blocked-by:`, `needs-architect` and its `Ask:` comment); every item it waits on needs a mover. A stalled draft ("The stalled draft") gets an ask, never a lane. A reviewed draft is never held for demand: route it to finish and merge |
| a decision, an architect fork included | the item carries an ask (`skills/writing/SKILL.md`, "Asking for a ruling"); put one on it when it has none. With `needs-architect`, park it `parked: architect <the ask's URL>`; without, the repository owner reviews it at its next turn, and the row is `parked: sweep (owner ask)`. Never route it to a lane before its ruling |
| a credential, a bench session or a crates.io step | report to the orchestrator, which takes it to the architect, and park it; never route these to a lane. A bench session runs under `bench-operator` (`agents/bench-operator.md`), with the architect at the desk |
| a senior ended on an open draft and left no `WAITING`, `STOP` or open `Ask:` line, or left a wait whose named items have all ended | a pass on its host starts the next senior ten minutes later, where the draft has no hold and its owner line names nobody else (`script/orchestrator_idle.py`). For a lane with a `STOP sonnet-fallback` or a security lane, a pass starts its Claude senior on such a wait too (`script/sonnet_fallback.py`, "WHAT ENDS A WAIT"). The repeats end at two such starts in 24 hours, or at six senior starts of any kind |
| the waiter on a session started with `--agent senior-engineer` or `--agent lane` exits 0 (`script/agent_id show <session>` names its `agent_type`) | first, before any line is read: when the waiter's output says `Claude Code did not start the <who>`, record `parked: sweep (sonnet start)` and start nothing in this turn. Then, when the pull request is armed or has merged, do nothing, whatever its older lines say; otherwise read its newest `WAITING` or `STOP` line by a trusted author (below) that is newer than the start the output's last line names ("The junior waiter"): `WAITING junior-start <session>` starts that junior ("The junior hand-off"); `WAITING junior <session>` starts that junior's waiter; `WAITING watch <owner>/<repo>#<N>` starts a watch run ("The watch run"); `WAITING plan-review` or `WAITING final-review` does nothing, since the `review` route takes it; `STOP sonnet-fallback` starts the Sonnet senior ("The Sonnet senior"), which a pass does too, so do it only where no timer runs; anything else goes to the orchestrator |
| the waiter on a session started with `--agent shepherd` exits 0 (`script/agent_id show <session>` names its `agent_type` `shepherd`) | read its last message as a shepherd report: start each `WAITING watch` line and each `WAITING junior-start` line it names, start the Sonnet senior for each `STOP sonnet-fallback on <pull request>` line ("The Sonnet senior") where no timer runs, since a pass does it otherwise, and act on every `ORCHESTRATOR` line as "The roles" says; where no timer runs passes, each `orchestrator: queued` line in the report means running `script/opencode_junior drain` as "Seating owners" says, with a waiter for each `session` it prints; no other senior is launched from a report |
| the junior waiter exits 0 (`junior <session> done`, `stopped`, `failed` or `refused`) | run `script/orchestrator take <session>` ("The junior waiter"), and only when "The junior waiter" lets you go on: release the junior's owner (`none`, with the time), then launch a fresh `senior-engineer` on the lane's arm (`sonnet` when the pull request carries a `STOP sonnet-fallback` line, `opus` for a security lane, else `flash`) with the waiter's whole output as its brief, and nothing about marking ready or arming (below the table); a `sonnet` arm starts as "The Sonnet senior" says, where no timer runs, since a pass starts it otherwise; a shepherd under opencode reports a security lane's senior, or an `opus` arm, to the orchestrator as a step of the principal instead of launching it; or a pass does it, for an end that nobody took in ten minutes, or whose taker started no senior within five, and starts the `sonnet` arm, or the `flash` arm on a lane that a Flash senior specified, the latter with a brief that says when that senior may mark ready and arm ("The junior waiter"); a returning Flash senior's start that is queued or finds its worktree busy waits for the next sweep, as "The junior waiter" says |
| the junior waiter exits 2 (`running`) | not an event; start the waiter again |
| `script/review_wait` prints `review-landed <url>` (exit 0), or a shepherd's brief opens `review-ended <owner>/<repo>#<N> landed <url>` | the reviewer ended and its review is on the pull request: take the `new-lane` route for that one pull request in the same turn, without waiting for the sweep or for the lane to read as idle, and read no other pull request |
| `script/review_wait` prints `review-missing <result line>` (exit 2), or a brief opens `review-ended <owner>/<repo>#<N> missing` | the reviewer ended and left no review that counts: it posted none, or another account edited it last. It is a failure, never an answered wait. A review that Opus 5.6 declined has already run once more on Opus 5.5 when its time allowed, and a Sonnet or DeepSeek run that left no review that counts has already run once more on Opus, or waits for it as `review-queued`, so start no second reviewer for this wait; record `parked: sweep (review missing)` and report the result line to the orchestrator |
| `script/review_wait` prints `review-refused <message>` (exit 3) | the launcher started no reviewer, or a run left no review and the launcher refused the next one: the run on Opus 5.5 after a decline, or the run on Opus after Sonnet or DeepSeek (stderr names the run that ended). A Sonnet or DeepSeek run whose Opus run was not refused has already run once more on Opus, or waits for it as `review-queued`. Leave the wait standing for the sweep, which starts the review again on the model that `review_wait` picks. A message that begins `parked:` comes from `add`: a reviewer ended without posting a review under 24 hours ago and nothing was queued, so leave the row as it is, with its time, and report the line |
| `script/review_wait` prints `review-queued <position> (<reason>)` or `review-queued running` (exit 4) | the review waits on this host, or runs already, and starts without you. A shepherd wakes when a queued one ends; one that already runs in someone's own foreground run is acted on by its starter. Start no other reviewer, and leave the wait standing |
| a `junior-start` route, or a `hand-off` line in `script/opencode_junior status` | "The junior hand-off" |
| a `review` or `sonnet` route, or `new-lane` on an answered review wait | as `agents/shepherd.md` ("Stalled lanes") says |
| `closed` | drop the row |
| `merged` | drop the row, then run `script/merge_records list <owner>/<repo>#<N>` and give each record it names to its consumer ("The records a merge leaves"); a record it refuses has no consumer and is reported to the orchestrator |
| `timeout` | not an event; start the watcher again, except under opencode, where the row becomes `parked: sweep (watcher timeout)` ("The watch run") |

A senior marks its pull request ready and arms it by default, once the final review is clean on the
current head or it needs none (`agents/senior-engineer.md`, "Ready and arm"). So whoever writes a senior's brief, the
orchestrator and the shepherd included, says nothing about it, and never tells a senior that it may
not only because no earlier brief said that it may. To withhold it, write `Do not mark this pull
request ready and do not arm it: <why>.` with a real reason. The senior copies that line into the
body, where a returning senior reads it. The labels, asks and waits that forbid it need no line, since
the senior reads them, and a copied line would outlive them.
The brief that `script/orchestrator pass` writes is the one exception: its last line repeats this
rule, or names the hold label that forbids both ("The junior waiter").

When the Claude subscription's limit is reached, no reviewer runs on Claude and no Sonnet senior.
The final review of a low-risk pull request goes on, since `script/review_wait` runs it on DeepSeek
V4.1 Flash 1214 ("THE CLASS" there). Any other review
wait stays on the line and the sweep leaves it standing until the limit resets, and a Sonnet senior
waits and is tried again as a review is. The docstring of `script/opencode_junior`
("THE CLAUDE LIMIT") states the test.
A pass tries a Sonnet senior again after 60 minutes. On a host whose policy sets
`claude_seniors`, a pass that has seen a refusal starts no Claude senior for 60 minutes.
Do not assume the state; see the refusal. A review answers the wait as
`script/stale_lanes` ("RULE 5") says. Only a review by a member of a trusted organization or by the
reviewer's App counts; any other leaves the wait standing. The shepherd puts the reviewer on the
review queue at each sweep, as a repository owner's seat does for its own repository, and a pass
does for a wait that nobody queued (`script/orchestrator_idle.py`, `THE REVIEWS`); `next`
starts it. A start refused for a slot waits in the review
queue, and one refused for another reason waits for the sweep, which tries it again.
`script/orchestrator pass` runs `script/review_wait next` first. The session that runs the
orchestrator runs it at each check, before it seats or sweeps, and once more when a sweep ends.

A `WAITING`, `STOP` or `Plan send-back` line on a pull request counts only from a trusted author: a
member of nifeos or partsfoundry, or the agents' App, `nifeos-agents[bot]`. Read the author with the
line, ignore any other author's, and take the newest trusted one.

Whoever starts a plan or final reviewer starts it under `script/review_wait run <owner>/<repo>#<N>
-- start ...`, which is the waiter on its exit: the launcher's foreground `start` returns when the
reviewer ends, and `review_wait` then reads the pull request for a review dated after the start.
It gives the reviewer a `final` brief with one line more, `Review kind: <line>`: whether the review
is short or full, and for a short one the commit that the last review read. Never write that line
yourself. It is a help, and the reviewer still runs `script/review_wait kind`.
The exit is the event, so the lane's next step starts when the review lands, and no sweep is the
mover between them. A starter that is not the shepherd (a top-level session) adds `--wake
<checkout> --parent <uuid>`, which starts one detached shepherd run for that pull request with the
brief `review-ended <owner>/<repo>#<N> landed <url>` or `... missing`; a shepherd run started so
routes that pull request alone, by the `review-landed` and `review-missing` rows above. The
sweep stays the backstop for a session that died before it could act. A caller that does not wait
takes the other way, `script/review_wait add <owner>/<repo>#<N> plan|final <worktree> --parent
<uuid>`, which puts the review on the review queue and starts nothing. A pass runs it for a
`plan-review` or `final-review` wait that is ten minutes old and that nobody queued
(`script/orchestrator_idle.py`, `THE REVIEWS`).

## Dependency reviews

The arm workflow of partsfoundry/crate-workflows (`arm.yml`) labels a Dependabot pull request it
cannot arm `dependency-review`, and never arms one while the label is on: it disarms it at each
push. The shepherd moves every Dependabot pull request that is not armed, labelled or not, since a
repository without the arm workflow, or a pull request whose label is missing or was removed, has
no other mover that reads the code.

An update whose every change is ours needs no review ([ruled on
crate-workflows#205](https://github.com/partsfoundry/crate-workflows/issues/205)): the arm workflow
judges that and arms it, and it alone does both. Such an update can still be unarmed for another
reason, and that reason is what you route. So, from a checkout of nifeos/agent_workflow, after
`stall` (below) prints `clear`, first run `script/dependency_verdict arm-run <owner>/<repo>#<N>`,
which reads the arm workflow's own judgment of this head. Act on the first word it prints. Never
judge from a dependency's name whether it is ours, and never arm on this table:

| first word | action |
|---|---|
| `none` | the arm workflow did not judge that every change is ours, or it judged nothing: go on to `read`, below |
| `wait` | the arm workflow is still judging this head: launch no review; the row is `parked: sweep (arm run)` |
| `held` | every change is ours, and a draft or a label holds it. For each trusted `Ask:` about a flagged review or a stalled command that has no ruling, comment `Ask withdrawn: <the ask's URL> is about a dependency review or an older head; every change is ours by <the arm run's URL>`, with both URLs exactly as printed. When the newest such ask about a flagged review has its ruling: on one that says to close, close the pull request and stop; on one that says neither to accept nor to close, change nothing and stop, since it is the repository owner's to carry out; on one that accepts, go on. Then, when no other ask waits, remove `needs-architect` unless it is a labeler hold (`agents/repo-owner.md`, "Asks"), remove `blocked` when no other hold in "Arming" explains it (a failed check, a conflict, a branch that is behind, or a draft that this row marks ready does not explain it here, since `arm-run` names each of the first three once the label is off), mark the pull request ready if it is a draft and nothing else holds it, and nothing more in this turn when you marked it ready: the arm workflow judges it again, the row is `parked: sweep (arm run)`, and the next sweep runs `arm-run`. Otherwise run `arm-run` again now. A hold in the body (`body`), `held-by-lane` or `held-for-red-trunk` stands, and you never edit or remove it: report it to the orchestrator, and the row is `parked: sweep (held)`. Any other hold stands too: route it as "a decision" or by its own row in "Routing" |
| `rebase` | comment `@dependabot rebase`; the row is `parked: sweep (dependabot command)` |
| `check` | read the failed checks' logs. A flake or an infrastructure failure is re-run once, by its row in "Routing". A check that fails on the default branch too is a bug that has already merged. When an open `main-red` issue by a trusted author (by the test in "Seating owners") names the failure, start nothing and push nothing; the row is `parked: sweep (main red)`, and this row, not the `main-red` row in "Routing", decides at the next sweep. Otherwise, when a trusted comment on the pull request opens `Escaped defect:` and names the check, start nothing; when, besides, no open `escaped-defect` issue names the check and `script/owner_state show <the owner string in that comment>` prints neither `running` nor `idle`, report it to the orchestrator. When no such comment is there, route it as an escaped defect and, only once the senior has started, comment `Escaped defect: <the failed checks> in <the arm run's URL>, with <the senior's owner string>`. When the start is refused, post no comment, and the next sweep tries again. The row is `parked: sweep (escaped defect)`. When the default branch has the fix and this head does not contain it, comment `@dependabot rebase`; the row is `parked: sweep (dependabot command)`. Any other failure is work for a lane: file the issue and the `Dependency lane:` comment as the `needs-lane` row below says, with the arm run's URL as printed in place of the review's in the `Dependency lane:` comment, with the failed runs linked in the issue, and with a lane ordered to make the bump and to fix what fails. The row is `parked: sweep (lane issue)` |
| `armed` | the mover is `queue` |
| `setting` | the arm workflow arms only where the repository allows auto-merge and exactly one merge method. When no trusted comment on the pull request opens `Arming setting:`, file an issue in the repository with the Work form, titled `Settings request: auto-merge and one merge method`, then hold it with `agents/repo-owner/scripts/triage.py hold <owner>/<repo> <M> --label needs-settings`. It links the pull request and the arm run and gives what the line prints as allowed ("Settings requests"). Then comment `Arming setting: <the issue's URL>`. The row is `parked: sweep (setting issue)`. When the issue in that comment is closed and the word is still `setting`, report it to the orchestrator |
| `label` | the label is left from an older head or an older judgment, and the arm workflow does not arm while it is on: remove `dependency-review`, then `gh run rerun <run id> -R <owner>/<repo>`; the row is `parked: sweep (arm run)` |
| `rerun` | `gh run rerun <run id> -R <owner>/<repo>`, without `--failed`, so that it judges the head again; the row is `parked: sweep (arm run)`. When GitHub refuses the re-run, report it to the orchestrator |
| `stuck` | the arm workflow ran twice and did not arm it: report the run's URL to the orchestrator |
| `closed`, `refused`, or no line with exit 1 or 2 | as the table below says |

On `none`, run `script/dependency_verdict read <owner>/<repo>#<N>` and act on the first word it
prints. Run `arm-run` again just before you act on that word: when it no longer prints `none`, act
on its row instead, so that no review is started and no `Ask:` is posted for an update that is ours.

| first word | action |
|---|---|
| `none`, with `no-review` or `older-head` | launch a `pull-request-reviewer` with the brief `dependency <pull request URL>`; the mover is `lane <its agent id>`; when it ends, run `read` again. A reviewer start refused for a slot is not queued: start it again at the next check. One review per head: when a reviewer you launched for this head has ended and `read` still gives `none`, report the pull request to the orchestrator and launch no other |
| `none`, with `malformed`: the newest review at the head has no verdict line, or another account edited it last | report the review's URL to the orchestrator; launch no second review |
| `nothing-flagged` | first withdraw an overtaken ask, as below the table; then when the repository calls the arm workflow (`gh api repos/<owner>/<repo>/contents/.github/workflows/arm.yml` succeeds), arm at the commit it names: `gh pr merge <N> -R <owner>/<repo> --auto --<method> --match-head-commit <sha>`, with `--merge` or `--squash` as the table under "Arming, per repository" gives; then start `script/pr_wait` where its exit reaches you ("The watcher"), and the mover is `queue`. Otherwise, or in a repository whose row there is not a `gh pr merge` command, report it to the orchestrator instead: without the arm workflow nothing disarms the pull request when Dependabot pushes a newer version to it |
| `flagged` | never arm it on the verdict. First look for a ruling that covers the head `read` prints. A ruling counts when its `Ruling:` line is by a trusted person, has no `(provisional)` mark, is newer than the trusted `Ask:` it answers and than every other trusted `Ask:` for a flagged review on the pull request, and the item carries `architect-ruled`. It covers the head that ask names, and a newer head whose own `flagged` review names the same dependencies, old and new versions, checksums or commits, and flagged items. An ask with no ruling yet covers a newer head by the same test: comment the new review's URL and head, post no second ask, and change no label. When neither a ruling nor a waiting ask covers the head, post one (`skills/writing/SKILL.md`, "Asking for a ruling") with `Fails the two-way test: security and trust; <why>` and a `Standing rulings:` line. The ask gives the review's URL, the head, each dependency with its old and new version and checksum or commit, and each flagged item, and asks whether to accept the bump at that head or to close the pull request; then add `blocked`. When an ask waits for its ruling, route it as "a decision" in "Routing". When it accepts and covers the head `read` prints: when the review has a section `## Work for a lane`, act as the `needs-lane` row says; otherwise mark the pull request ready if it is a draft, remove `blocked` when no other hold in "Arming" explains it, and act as the `nothing-flagged` row says. Any other newer head needs a new review and a new ask. When the ruling that answers the newest such ask says to close the pull request, close it. Any other ruling is the repository owner's to carry out |
| `needs-lane` | nothing is flagged, and callers in this repository must change for the new version. First withdraw an overtaken ask, as below the table. Never arm it, never push to it and never park it as `architect`. When no trusted comment on it opens `Dependency lane:`, file an issue in its repository with the Work form: it links the pull request and the review, names each dependency with its new version and `Cargo.lock` checksum or commit, and orders a lane to make the bump and fix the callers in a pull request of its own. Copy no upstream text into it. Then comment `Dependency lane: <the issue's URL> for <the review's URL>`. When such a comment is there but its newest names another review, comment the new versions, checksums or commits and the new review's URL on that issue, or file a new one if it is closed, and post the line again with the new review's URL. The row is `parked: sweep (lane issue)`; Dependabot closes its pull request once the default branch has the version |
| `refused` | report it to the orchestrator: Dependabot did not open it; never arm it by this table |
| `closed` | drop the row |
| no line, exit 1 or 2 | report the error line to the orchestrator; launch nothing and arm nothing |

A clean review does not clear a flagged item. When an `Ask:` about a flagged review, ruled or not
but not withdrawn, names a dependency with a flagged item, and the new review names that dependency
at the same new version and checksum or commit, act as the `flagged` row says, whatever word `read`
prints: in that row's tests, the items flagged in the older review count as flagged in the new one.
Once a ruling that covers the head accepts them, the row of the word `read` prints applies.

An `Ask:` is overtaken when it still waits for its ruling, `read` prints `nothing-flagged` or
`needs-lane` at a newer head than the one it is about, and it is about a stalled command, or about a
flagged review of which the paragraph above holds nothing. Before you act on either row, withdraw
each overtaken ask with a comment of its own:
`Ask withdrawn: <the ask's URL> is about <the older head>; <the new review's URL> judges <the head>`,
with the URL exactly as GitHub gives it, since `ruling.py asks` reads this line and lists the ask no
more. When no other ask waits, remove `needs-architect` unless it is a labeler hold
(`agents/repo-owner.md`, "Asks"), and remove `blocked` when no other hold in "Arming" explains it.
On `nothing-flagged`, then mark the pull request ready if it is a draft, before arming it. An ask
about anything else is not overtaken, and holds the pull request as before. A withdrawn ask neither
waits nor covers a head. A ruling that comes after the withdrawal is the repository owner's to carry
out.

An ask that is already ruled is not withdrawn, and its hold still has to come off. This paragraph
never applies while the first paragraph above holds a flagged item: the `flagged` row alone decides
then. Otherwise, when the word is `nothing-flagged` or `needs-lane`, and the newest `Ask:` about a
flagged review or a stalled command has its ruling and is about an older head, act on that ruling
first. When it answers a flagged review and says to close the pull request, close it and stop. When
it answers a flagged review and says neither to accept nor to close, it is the repository owner's to
carry out: change no label, arm nothing and stop. A ruling to accept an older version, or about a
stalled command, has nothing left to do at this head. Then, when no other ask waits, remove
`blocked` when no other hold in "Arming" explains it and, on `nothing-flagged`, mark the pull
request ready if it is a draft, before arming it.

On a pull request that `read` judges, leave the label on: a push disarms the pull request and needs
a new review, which `read` reports as `older-head`. Arm a pull request with the label on only by
this table. In partsfoundry/crate-workflows, `arm.yml` is the reusable workflow itself and
`arm-this-repository.yml` calls it, so the same test holds there.

Dependabot answers a `@dependabot rebase` or `@dependabot recreate` comment by pushing a new head. A
command with no new head after 60 minutes is a stall. Before `script/dependency_verdict arm-run` and
`read`, and before any new command, run `script/dependency_verdict stall <owner>/<repo>#<N>` and act
on the first word it prints:

| first word | action |
|---|---|
| `clear` | nothing is pending: run `arm-run`, above, or post the command the routing table gives |
| `wait` | post nothing and launch no review; the row is `parked: sweep (dependabot command)` |
| `recreate` | comment `@dependabot recreate`; the same row |
| `note` | a first stall, which waits for the base branch to move: comment the text after the target, exactly; the row is `parked: sweep (dependabot stall)` |
| `parked` | the base branch has not moved since the note: change nothing; the same row |
| `rebase` | it has moved: comment `@dependabot rebase`, and the test runs again from the start; the row is `parked: sweep (dependabot command)` |
| `ask` | a second stall: post an `Ask:` (`skills/writing/SKILL.md`, "Asking for a ruling") that names the commands and times it prints, and asks whether to close the pull request (A) or to keep it open and try `@dependabot rebase` again (B). For a group update the next scheduled Dependabot run opens it again. For one dependency Dependabot does not propose a closed version again, so the option to close comes with an issue for a lane, as the `needs-lane` row files it. It is a two-way door: leave out the `Fails the two-way test:` line, add `blocked`, and the repository owner rules it. The row is `parked: sweep (owner ask)` |
| `asked` | when no trusted `Ruling:` is newer than the ask, route it as "a decision" in "Routing". When one is, remove `blocked` when no other hold in "Arming" explains it, and carry the ruling out: close the pull request, after filing the lane's issue where the `ask` row requires one; or, when it stays open, mark it ready if it is a draft and comment `@dependabot rebase`, and the test runs again from the start |
| `closed`, `refused`, or no line with exit 1 or 2 | as the table above says. Exit 1 is also the answer when another account edited last a comment by your login that is newer than the head; the error line names it |

The cause of a stall is a command that never reached Dependabot. It puts a thumbs-up on a command
within seconds of receiving it. In 18 commands on 12 pull requests (2026-11-25 to 2026-12-21), each
of the 11 with a thumbs-up got a new head or a reply, and none of the 7 without one did. The account
and the text were the same: on 2026-12-20 a command at 18:16:46Z on
[extensible_host_controller_interface#72](https://github.com/partsfoundry/extensible_host_controller_interface/pull/72)
got no reaction, and one a second later on
[generational_table#57](https://github.com/partsfoundry/generational_table/pull/57) did. A branch
that someone else changed is not the cause: Dependabot answers that with a thumbs-up and a comment.
So the same command, posted again, can work.

## The ownership table

Every open pull request in the two organizations has one row, so that nothing depends on a
session's memory:

| pull request | owner | mover | since (UTC) |
|---|---|---|---|

The table lives in host-local state, never committed, at
`$XDG_STATE_HOME/agent_workflow/ownership-table.json` (default
`~/.local/state/agent_workflow/ownership-table.json`), and `script/ownership_table` in
nifeos/agent_workflow renders it. The owner column copies the pull request's owner line (above,
"The owner line"), `none` included. On a pull request that is not accepted it reads
`untrusted intake` instead, with `-` as the time, and nothing from the body is printed. A pull
request is accepted when its author is a member of either organization or a bot that `[trust]` in
`agents/repo-owner/config.toml` names in `bots` or `wait_bots`, or when a member's review accepts
its head commit (`agents/repo-owner/scripts/trust.py`). The mover is exactly one of:
`lane <agent id>`; `queue` (armed: the merge queue or auto-merge moves it, whether or not a watcher
runs); `watcher on <owner>/<repo>#<M> by <owner string>` (a watcher on `<M>`, the row's own pull
request or a blocker, whose exit reaches the agent the owner string names; "The watcher" says when
it holds); `parked: sweep` (nothing runs on it: the next sweep reads it and routes it; the reason
may follow in parentheses as `parked: sweep (<reason>)`, for example `parked: sweep (no watch
run)`, `parked: sweep (no launcher slot)`, `parked: sweep (per_owner cap)`, `parked: sweep (watch
queued)`, `parked: sweep (start refused)`, `parked: sweep (watcher timeout)`, `parked: sweep
(dependabot command)`, `parked: sweep (main red)`, `parked: sweep (behind)`, `parked: sweep (arm
run)`, `parked: sweep (setting issue)`, `parked: sweep (escaped defect)` or `parked: sweep (held)`);
`parked: architect <link>` (a decision waiting on its ruling); `parked: bench <issue>` (a
`needs-bench` item); `none (unclaimed)` (no owner line, one that names `none`, or a pull request
that is not accepted). A `parked: sweep` row keeps its owner line; only a pull request parked for
the architect or the bench has its owner released ("The owner line"). A running junior waiter is not
recorded in local state; its pull request renders `lane <session>` from the owner line the senior
wrote.

The renderer derives `queue` and `lane <agent id>`, and the owner column, from GitHub on every
render. The shepherd and its launcher record the two movers GitHub does not record in the local
state file with `script/ownership_table set parked <pr> (sweep [<reason>] | architect <link> |
bench <issue>)` and `script/ownership_table set watcher <pr> --target <pr> --by <owner string>
--pid <int> --host <host> --start <YYYY-MM-DDTHH:MMZ>`, and remove an annotation with
`script/ownership_table clear <pr>`. `<reason>` is one shell argument of lower-case words
separated by single spaces, each word of `a-z`, `0-9`, `_` or `-`, stored as
`parked: sweep (<reason>)`. The precedence is: an armed pull request renders `queue`; otherwise
`parked` renders its string; otherwise `watcher` renders `watcher on <target> by <by>`; otherwise
the GitHub-derived mover renders. An entry whose
pull request is no longer open is ignored.

The file is written atomically, 0600 in a directory created 0700, with no GitHub call. A missing
state file is empty state, and a malformed state file is a named error, with a non-zero exit and no
table. A repository that cannot be read is printed `unreachable <owner>/<repo> (<reason>)` and the
run exits 1, and no table is printed when nothing could be read (exit 2).

`script/ownership_table` is print-only and has no `--write`. Issue #86 is closed and is no longer
the table.

## The records a merge leaves

A merge leaves records outside its diff. Each one has a consumer; `script/merge_records list
<owner>/<repo>#<N>` prints one line per record, `<kind> <where> -> <consumer>`, reading the table
below. A record kind with no row here is refused with exit 3, so a kind cannot accumulate without
a consumer. `script/merge_records sweep` lists the open issues whose body names a pull request
that merged, and the shepherd runs it with the hourly sweep.

| record | consumer |
|---|---|
| `issue` | `shepherd`: close it when its named work landed, or comment why it stays open |
| `block` | `nifeos/record`: move the block's status and its delivery citation, or name the pull request that carries them |
| `ruling` | `nifeos/record`: the decision file under `design/decisions/` |
| `ownership-row` | `sweep`: drop the row |
| `ledger-entry` | `git log`: the merge commit holds the specification |
| `changelog` | `release`: the entry ships with the release |

The kinds, as the tool finds them: `issue` is each issue the pull request closes; `block` is each
file under `design/roadmap/` the diff changes; `ruling` is the body's `Ruling:` line;
`ownership-row` is the pull request's own row; `ledger-entry` is the merge commit; `changelog` is
each `CHANGELOG.md` the diff changes. A repository without that file owes no changelog.

## The stalled label

A repository that calls crate-workflows' `stale-pull-requests.yml` (README, "Stale pull requests")
labels a pull request `stalled` when nothing has happened on it for the idle period, and comments
asking the owner on its owner line to report progress or release the lane. The label is the
repository-local sign of a quiet lane. `script/stale_lanes` is the finer test: it also reads the
owner line, running checks and the merge queue, over a far shorter idle time.

- The owner it names reports progress on the pull request, or releases the lane (owner `none`,
  with the time). Either removes the label on the workflow's next run, and so does a hold label
  (`needs-architect`, `needs-bench`, or one the repository passes in `exempt-labels`).
- Anyone else reads a `stalled` pull request as one `script/stale_lanes` lists (the sweep, step
  2): it is routed by its owner's state (`agents/shepherd.md`, "Stalled lanes"), and the label
  alone never releases an owner line.
- A pull request waiting in a merge queue can carry the label, since the workflow cannot exempt a
  queue entry. Its mover is the queue while the entry holds.

## The stuck label

The same workflow puts a second label on a pull request that conflicts with its base, is armed and
BEHIND, is armed with a failing required check, or is a draft whose body has no `Blocked on:` line.
It takes the label off when none of these holds. The caller's `blocked-label` input names the label.

- **The sweep puts `stuck`** where the caller passes `stuck`, as `nifeos/agent_workflow` does, or
  names no label and pins a crate-workflows release after v36. There `stuck` holds nothing, and
  nobody adds it or takes it off by hand. The workflow never touches `blocked` there, so `blocked`
  is a hold that somebody set. Take it off only when its reason is over, such as an `Ask:` whose
  ruling lets the work go on or a blocker that has merged, and say so in a comment. When no comment
  by a trusted author ("Routing") and no line of the body gives a reason, leave it on: the draft can
  be a stalled one (below).
- **The sweep puts `blocked`** where the caller passes `blocked`, or names no label and pins v36 or
  an earlier release. There the label alone does not say whether somebody holds the pull request.
  The asks and the hold lines do.
- **The sweep puts neither** where the caller names this repository's own older workflow, as
  `nifeos/nife`, `nifeos/record`, `nifeos/basalt` and `nifeos/nifeos.org` do, or where the
  repository has no sweep. There `blocked` is a hold that somebody set, as in the first case.

When a repository's pin moves past v36, no run takes off a `blocked` that an earlier one put on. The
repository's owner reads each open pull request that carries it and takes it off when no reason
remains (`docs/stale-pull-requests.md` in crate-workflows). Until then it counts as a hold.

To see which holds, read the caller on the default branch, the file in `.github/workflows/` whose
`uses:` names a `stale-pull-requests.yml`: the repository that owns that workflow, the
`blocked-label` input, and the release in the comment after the pin.

The word `stuck` that `script/dependency_verdict arm-run` prints ("Dependency reviews") is not this
label: it says that the arm workflow ran twice and did not arm the pull request. Neither `arm-run`
nor the arm workflow reads the label.

## The stalled draft

Neither `stuck` nor `blocked` alone means that a draft is parked, since the workflow puts its label
on every draft whose body has no `Blocked on:` line ("The stuck label"). A draft is stalled when all
of these hold:

- it carries `stuck` or `blocked`, and no `needs-architect` or `needs-bench`;
- no blocker is active: `agents/repo-owner/scripts/deps.py graph <owner>/<repo>` prints no edge
  into it, and its hold paragraph (`Held on`, `Blocked on:`, `Blocked-by:`) names no open item;
- its owner line has named `none` for more than two hours;
- no other rule gives it a next agent: the newest of its `WAITING`, `STOP` and `Plan send-back`
  lines by a trusted author ("Routing") is not a review wait, answered or not, a junior wait or
  `STOP sonnet-fallback`; it has no `Ask:` waiting for its ruling, and no ruling by a trusted
  person newer than its newest `Ask:` (a line that starts `Ruling:`, or a heading that starts
  `Ruling`).

A pass returns a draft whose senior ended on its host with no line, or with a wait whose named items
have all ended (`script/sonnet_fallback.py`, "WHAT ENDS A WAIT"), at most twice in 24 hours
(`script/orchestrator_idle.py`), so one that still fits this list after two hours is one that no
pass has returned, or one that it has returned twice. A stalled draft is a decision nobody has
written down. The sweep's shepherd writes it: it reads the comments again just before posting, then
puts an ask on the pull request (`skills/writing/SKILL.md`, "Asking for a ruling") from the newest
review's open findings, with what to do about each, or from the specification and the last comment
when there is no review. The row becomes `parked: sweep (owner ask)`. Never route a stalled draft to
a lane.

## The finished draft

A senior marks its own draft ready and arms it (`agents/senior-engineer.md`, "Ready and arm"). When
its session stopped before it did, the sweep's shepherd does. A draft is finished when all of these
hold, with a comment counted only from a trusted author ("Routing"):

- its author is trusted (`agents/shepherd.md`, "Work", first bullet), it is not from a fork, and its
  owner line names `none`;
- its `Plan review:` line says `each finding answered` or `not required (<why>)`, and its
  `Code review:` line says `each finding answered`;
- its final review is clean on the current head, as `agents/senior-engineer.md` ("Ready and arm")
  defines it;
- its checks are green: `mergeStateStatus` is CLEAN. In `nifeos/nife`, whose lint fails a draft on
  purpose, the newest run of every check but `lint` is SUCCESS, SKIPPED or NEUTRAL, and `lint` failed
  with `draft: lint not run`;
- it has no hold ("Arming, per repository") but the draft itself, so no review thread on it is
  unresolved. In `nifeos/nife` the `lint` above is no hold either. `stuck` is not a hold. Where the
  sweep puts `blocked` ("The stuck label"), that label alone is not a hold here either. In every
  other repository `blocked` is a hold until its reason is over. A `Blocked on:` line in prose also
  holds the draft while what it names has not happened. `nothing`, or only the marking ready or the
  arming that this section does, does not hold it;
- it has no `Ask:` that waits for its ruling, no review wait that nobody has answered, and no brief,
  comment or body line that keeps the arming for someone.

Mark it ready in one turn, in this order: take the owner line, remove the `blocked` label if it has
one, run `gh pr ready <N>`, arm it by its row, and set the owner to `none`. In `nifeos/nife` the row
waits for the ready run, and a sweep starts no watcher, so set the owner to `none` right after `gh
pr ready <N>`, record `parked: sweep (no watch run)` and report `WAITING watch <owner>/<repo>#<N>`:
the watch run arms it ("The watch run"), and the `arm` route is the backstop.

Two drafts that are nearly finished are left as they are. One whose `Code review:` line says `not
required (<why>)` is reported to the orchestrator as `finished, no code review`, since no reviewed
head exists to compare. One held only by an unresolved review thread, and by the BLOCKED state it
causes where the branch rules require resolution, takes the threads-open row ("Routing"), and the
next sweep reads it again. A draft whose line begins `Code review: not required (mechanical` and
that meets every condition above, but for the `each finding answered` of its `Code review:` line and
the clean final review, is not reported: the sweep's shepherd starts a fresh senior on its lane's
arm, which reads the whole diff at the current head and arms it as "Ready and arm" says. A shepherd
resolves no thread.

## The hourly sweep

The session that runs the orchestrator starts the sweeps, from its own session, for as long as it
runs. `script/orchestrator pass` starts a due sweep too, as the orchestrator's session does and by
the same two records below. A person turns on the timer that runs passes with `script/orchestrator
timer on`; no agent does. While `script/orchestrator status` says `timer on`, the orchestrator's
session starts no sweep, no seat, no queued start, no watch run and no Claude senior that a pass
starts, since the passes do. It still writes the report line, and it runs the waiter for each sweep
that `script/orchestrator status` lists, to read its `ORCHESTRATOR` lines. Each sweep is one
shepherd session, started from a checkout of nifeos/agent_workflow with `script/opencode_junior
start <checkout> <brief> --agent shepherd --parent <uuid|none> --detach`, whose brief says `sweep
the board`. A `watch` run is the other kind of shepherd session ("The watch run"). Both start
detached; a watch run names its pull request with `--pull-request <owner>/<repo>#<N>` and its brief
says `watch <owner>/<repo>#<N>`, and a sweep names none. Anything else the orchestrator has for a
sweep (an arm, a route) goes into that brief, so every shepherd session the orchestrator starts
without `--pull-request` is a sweep.

A sweep is due one hour after the previous sweep began. The orchestrator checks at that time, or,
when it is not acting then, the next time it acts. Each check is one cycle, and begins with step 0
of "Seating owners". After step 0, before it seats or sweeps and before any `start` or `wait`, it
writes the report line as assistant text ("The report line"). When the previous sweep has ended,
it starts the next sweep. When the previous sweep is still running, that slot is skipped, no
second sweep starts, and the next check falls one hour later. Two records the orchestrator's host
already keeps answer both questions, and the cadence keeps no state of its own:

- The previous sweep began at the `start` of the newest opencode `shepherd` launch row in the
  host's agent ledger whose session state names no `pull_request` (README, "Agent IDs"; the ledger
  path is in `script/agent_id`'s docstring, and a detached session's state file is
  `<cache>/agent_workflow/opencode/sessions/<session>.json`, from `script/opencode_junior`'s
  docstring, where `<cache>` is `$XDG_CACHE_HOME` or `~/.cache`). A watch run's state names its pull
  request; a sweep's state names none. The ledger appends rows in launch order, so
  read it from the newest row back and take the first launch row with a `handle`, `agent_type`
  `shepherd`, `harness` `opencode` and no `pull_request` in its session state; its `handle` is the
  sweep's session:

  ```
  python3 -c 'import json,os,sys
  try: lines = open(sys.argv[1]).read().splitlines()
  except OSError: lines = []
  for line in reversed(lines):
      try: row = json.loads(line)
      except ValueError: continue
      if not (isinstance(row, dict) and row.get("row") == "launch"
              and row.get("agent_type") == "shepherd"
              and row.get("harness") == "opencode"
              and row.get("handle")):
          continue
      try:
          state = json.load(open(os.path.join(sys.argv[2],
                                              str(row.get("handle")) + ".json")))
      except (OSError, ValueError):
          state = {}
      if not (isinstance(state, dict) and state.get("pull_request")):
          print(json.dumps(row))
          break' <ledger path> <sessions directory>
  ```

  With no such row, or a missing ledger file, no sweep has run.
- That sweep is still running while `script/opencode_junior status` prints a `row <session>` line
  for its session whose `pid=` is alive (`ps -p <pid>` exits 0). The launcher holds that row for the
  whole run and releases it when the run ends, so no row, or a row whose pid is gone, means the
  sweep has ended.

A sweep start that prints `orchestrator: queued <position> (<reason>)` has not started: it writes no
shepherd ledger row, so the previous sweep stays the one these records name. The orchestrator
reports the printed line to the architect. While `script/opencode_junior status` prints a `queued`
line whose `owner=` is the orchestrator's own owner string (`<harness>@<host>/<uuid>`) or `none`,
which a sweep that a pass left in the queue has, the orchestrator starts no new sweep: at each act
it runs `script/opencode_junior drain` instead and reports the queued line to the architect. The
queued request stays in the launcher's queue until drain starts it, and then its ledger row begins
that sweep.

Each sweep runs these steps:

1. List every open pull request: `gh search prs --owner nifeos --owner partsfoundry --state open
   --limit 200`.
2. Run `script/stale_lanes` from a checkout of nifeos/agent_workflow. Each pull request it lists
   is routed by its route, the word after `idle <minutes>m`, in step 9, as `agents/shepherd.md`
   ("Stalled lanes") says, whatever its row says. A listing alone never releases an owner line; only
   a `new-lane` route or a `continue` refused because the session is over the token ceiling
   ("Routing"), each in the turn that starts the next agent, or a `release` route does. A pull
   request labelled `stalled` ("The stalled label") is read the same way; `gh search prs --owner
   nifeos --owner partsfoundry --state open --label stalled` lists them.
3. When the state file exists, list its row keys with

   ```
   python3 -c 'import json,os,sys; p=sys.argv[1]; print(*json.load(open(p))["rows"] if os.path.exists(p) else [], sep="\n")' <state path>
   ```

   (`<state path>` is the state file path in "The ownership table"). A missing state file has no
   keys. List the keys before the render, so a key recorded in between is not cleared. Then
   render the table with `script/ownership_table`, from a checkout of nifeos/agent_workflow.
   Every open pull request step 1 found has a row, annotated from the local state file. The render
   exits 0 only when every repository was read: a render that exits 1 leaves out every row of a
   repository it names `unreachable` and every row past the first 100 of one it names
   `incomplete`, while one that exits 2 leaves out every row. So only after a render that exits 0,
   clear each listed key the rendered table lacks with `script/ownership_table clear
   <owner>/<repo>#<N>`; after a render that exits 1 or 2, clear no key (the renderer ignores stale
   entries meanwhile).
4. For each row, check that its mover still holds as now: the lane is alive, the queue entry exists
   with checks running or green, the blocker has its own mover, the parked item still waits on what
   it names. A `watcher on` row holds only by the two tests under "The watcher"; a row that fails
   them, or that names no owner string after `by`, is routed as step 9 says and its local
   annotation is replaced or cleared with `script/ownership_table set ...` or `clear ...`. A
   `parked: sweep` row, with or without a reason after it in parentheses, is routed the same way
   and its local annotation updated. A row `parked: sweep (senior start)` is handled as "The junior
   waiter" says. A row `parked: sweep (review missing)` under 24 hours old keeps its time. Check too
   that its owner is live (`script/owner_state show <owner>`); release an owner only as step 2 says.
   For an owner `opencode@<host>/<session>` on this host, run `script/opencode_junior wait <session>
   --timeout 0`: `running` keeps the owner live, and an ended run routes by its role's row in the
   table, which for a junior begins with `script/orchestrator take <session>`. An owner on another
   host is live unless `script/stale_lanes` printed `release` for it ("The owner line").
5. For each draft, read its hold paragraph and check every item it waits on. Mark each finished draft
   ready ("The finished draft"), and put an ask on each stalled one ("The stalled draft"). A draft
   that "The finished draft" calls finished or nearly finished is never a stalled one.
6. List the open pull requests Dependabot opened
   (`gh search prs --owner nifeos --owner partsfoundry --state open --author app/dependabot`). Route
   each that is not armed, or that is armed and has a failed check, by "Dependency reviews",
   `script/dependency_verdict stall` first, then `arm-run`, then on `none` `read`. One that `read`
   calls `nothing-flagged` and that has a failed check takes the `check-failed` row in "Routing"
   instead of being armed. Check each that is armed as follows; when a `gh` call or the script fails
   (exit 1 or 2), report the error line to the orchestrator and change nothing.
   - Labelled `dependency-review`, or in a repository that does not call the arm workflow (the test
     under "Dependency reviews"): run `script/dependency_verdict read`. Unless it prints
     `nothing-flagged`, or prints `flagged` and its ruling accepts and covers this head as the
     `flagged` row says, disarm it (`gh pr merge <N> -R <owner>/<repo> --disable-auto`) and route it
     by "Dependency reviews".
   - Otherwise the arm workflow armed it as our own. Read the newest run of the repository's caller
     (`arm.yml`, or `arm-this-repository.yml` in partsfoundry/crate-workflows) for its head:
     `gh run list -R <owner>/<repo> --workflow <caller> --commit <head sha> --limit 1 --json
     databaseId,status,conclusion,attempt`. A run still in progress, or one that finished with
     `success`, leaves it armed. Otherwise disarm it; then, when that run exists and its `attempt`
     is 1, re-run it (`gh run rerun <databaseId>`) so that the arm workflow judges the head again,
     and when there is no run or it was already re-run, report it to the orchestrator.
7. Run `script/merge_records sweep` from a checkout of nifeos/agent_workflow. Each line is an open
   issue whose body names a pull request that merged after the issue was last updated: close it
   when its named work landed, or comment why it stays open (a hardware run, a later release, a
   condition the pull request did not meet). Closing the issue, commenting or any edit moves its
   update time past the merge, so the row leaves the next sweep. A comment never ends a hold. Leave
   a hold label to the repository's owner. Until nifeos/agent_workflow#810, a pass seats the owner,
   where it may, for an issue that still carries `blocked`, once every blocker of it that a script
   can read has landed ("Seating owners").
8. Open `weekly-failure` issues in both organizations each need a lane. Which crate repositories are
   behind the newest crate-workflows tag is read from the open `pin-drift` issue in
   nifeos/agent_workflow, not remembered: the weekly pin drift workflow maintains it. List the open
   settings requests with
   `gh search issues --owner nifeos --owner partsfoundry --state open --label needs-settings "Settings request" in:title`,
   and once more with `--label blocked` for a request from before that label, and report each as
   `ORCHESTRATOR <issue URL> settings request` ("Settings requests").
9. Any row without a mover gets one in the same turn, by the routing table. A pull request
   `script/stale_lanes` listed is such a row. When the routing table gives a mover GitHub does not
   record (`parked: ...` or `watcher on ...`), record it in the local state with
   `script/ownership_table set ...`; when the mover is one GitHub records, clear any stale local
   annotation with `script/ownership_table clear <pr>`. Under opencode, a pull request that needs
   a watch run and that the sweep leaves waiting gets the row `parked: sweep (no watch run)`,
   recorded with `script/ownership_table set parked <owner>/<repo>#<N> sweep "no watch run"`, and
   a `WAITING watch <owner>/<repo>#<N>` line in the report, as "The watch run" says. A row whose
   local state holds `parked: sweep (watch queued)` while `script/opencode_junior status` prints a
   `queued` line whose `owner=` is its launcher's owner string keeps its row and gets no line.
   Nothing waits for the next sweep. A review on the review queue is a mover that needs no row.
10. Update the local state for every annotation the sweep changed, run `script/ownership_table` to
    render the table (the table is not written to any issue), and report one line: open, armed,
    with a lane, parked, and what moved. Under opencode, end the report with the `WAITING watch`
    lines "The watch run" gives, one per line.

### Waiting

The orchestrator never holds one shell call open for more than 5 minutes, because opencode
delivers a message from the architect only between calls. The one exception is `drain` of a queued
start that was not detached, which holds the call until that run ends. It waits on any run it
started (a seat, a sweep, a watch run or a junior) with `script/opencode_junior wait <session>
--timeout 280`, in a shell call whose tool timeout is 300000 milliseconds, because opencode ends a
foreground call after 120000 by default, and runs it again on exit 2. For a seat, a sweep or a watch
run the command takes `--line` too. A junior's `wait` takes no `--line`, because its whole output is
the next senior's brief ("The junior waiter"). While several runs are up, it waits on one and reads
the others with `--timeout 0` between calls. It answers a message that arrived before it waits
again. The repeated calls are one wait: the report line comes before the first of them. The `wait`
that ends prints the run's report. A sweep whose `wait` was cut short is read with
`script/opencode_junior wait <session> --line --timeout 0`.

### Settings requests

An issue titled `Settings request: ...` asks for a repository's settings to be applied. A repository
owner opens it for drift that is not a label, and a sweep opens it for the `setting` row. The
session that runs the orchestrator answers it; no seat, lane or sweep does. At each check for a due
sweep, that session lists the open requests with the search in step 8 of "The hourly sweep" and
answers each one it has not answered yet.

1. Read it with `agents/repo-owner/scripts/inbox.py item`, and leave one that prints
   `untrusted intake`.
2. In a fresh clone of partsfoundry/crate-workflows, check out the commit that the repository's
   `weekly.yml` pins, or `main` when it pins none, to read only, and run
   `script/check-settings <owner>/<repo>`, with `--member <crate>` for each crate of a workspace.
   When it exits 0, say so on the issue and close it. When it exits 2, nothing was judged: comment
   that, and leave the issue open. Otherwise put its whole output on the issue as a comment; step 3
   counts it as part of the issue.
3. Apply only when the repository pins a commit, the issue names every difference and the apply does
   not weaken a ruleset or a branch protection. Otherwise comment what is in the way; a weakening is
   an ask (`skills/writing/SKILL.md`, "Asking for a ruling").
4. Run `script/apply-settings` with the same arguments and `--dry-run`, read the plan, and run it
   again without `--dry-run`. After an apply from a pinned commit, run
   `script/apply-settings <owner>/<repo> --labels-only` from `main`, because releases up to v36 set
   old label colors.
5. Run `check-settings` again, comment its output and the commit of crate-workflows, and close the
   issue when it reports no difference. When a difference is left that the apply cannot clear, such
   as an environment to remove, name it on the issue, leave the issue open, and report it to the
   architect as `<issue URL> <the difference>`. Do not write the setting by hand.

## Seating owners

A repository whose ready issues wait for a free lane gets an owner run even when nobody has an
item for it. The configured decision-maker asked for this cadence in #269, and it stands until the
dispatcher (#156, #164) seats owners on activity. Each time the orchestrator checks for a due
sweep ("The hourly sweep"), whether or not that check starts a sweep, it also starts a seating
pass, unless the previous pass has not ended: then no pass starts, and the next check falls one
hour later. A pass has not ended while `script/opencode_junior status` prints a `row` line whose
`owner=` begins `repo-owner:` and whose process is alive (`ps -p <pid>` exits 0). The cadence
keeps no state of its own. There is no per-repository lane limit. The throttle is the
organization's launcher slot pool and the launcher's cap on unfinished pull requests: an owner
seat's top-up fills the free slots with its repository's launchable issues, so one busy repository
can take all the free slots it has launchable issues for.

A seat's lanes are its children: it launches each as a seat lane (`agents/repo-owner.md`, "The
top-up"), which `script/opencode_junior status` lists as a `row` whose `owner=` is the seat's own
owner string and whose `lane=` is the issue, and which `slots` and `per_owner` count while it runs.
It launches a senior on an open lane pull request the same way, with `--pull-request` in place of
`--issue` (`agents/repo-owner.md`, "Delegation"), except for a `new-lane (review answered)` line,
which "The top-up" starts with `--issue`; its row names the pull request as `target=`.
The seat's run lasts until its lanes end, bounded by the seat's own `--timeout` (7200 seconds by
default); the launcher stops any lane still running when the seat's run ends, so a seat's `wait`
prints `succeeded`, `failed` or `refused` only after its lanes have ended. A seat runs at most
`per_owner`
lanes at once, the same value that bounds seats per repository; a host whose `per_owner` is below
the free slots fills a seat's lanes only that far. A seat's lane can also be refused while
`status` shows free slots, when a pass keeps those slots for the work that waits
(`slots kept <n> for waiting work, <m> free`). The seat then launches nothing more, as at
`slots full`. At `slots full` a seat may queue one start with `--request`. It is then no seat lane:
it starts from the queue, outlives the seat, and counts under the seat's owner string for
`per_owner` (`agents/repo-owner.md`, "Requested starts").

A seating pass reads the repositories that have a ledger issue, in name order:

```
gh search issues --owner nifeos --owner partsfoundry --label repo-ledger --state open --limit 200 --json repository --jq '.[].repository.nameWithOwner' | sort -u
```

It seats an owner for a repository when all four tests hold, from a checkout of
nifeos/agent_workflow. Step 0 comes first, once for each check and before that check starts a sweep:

0. Move the checkout to the commit the fleet runs, so that every run started from it follows the
   rules that have merged and passed the rehearsal. Run `script/stable_worktree move` and put what
   it prints in the report. It fetches, then checks the checkout out at the promoted commit, or at
   current main on a host where following `stable` is off; a checkout on `main` with no change and
   no commit of its own is detached first. When it prints `not moved: <why>`, the
   checkout stays where it is, and the report gives that line and the `commit` line of
   `script/opencode_junior status`, which says how far behind main the runs are. When it exits 1
   with only a line that begins `stable_worktree:`, the report gives that line for the architect.
   When `script/orchestrator status` prints `checkout changed since <time>: <files>`, no pass starts
   anything. The report gives that line for the principal, and nobody puts a file back unread.
   The pass goes on, and a start that is refused for the same reason ends it.
   `script/orchestrator pass` runs `move` itself: it ends when it moved the checkout, and it starts
   its reviews, seats and sweeps in a worktree of current main, so a checkout that stays behind
   holds none of them back; the pass itself, its hand-offs, its queued starts and the seniors it
   returns still use the checkout's code. The `commit` line of `script/opencode_junior status`
   above says how far behind main those last runs are, and no others of the pass.
1. `agents/repo-owner/scripts/lease.py status <owner>/<repo>` prints `<owner>/<repo>: free`, or a
   line that ends `, stale`.
2. `script/opencode_junior status` prints no `queued` line, and no `row` line with `alive=yes`, with
   `owner=repo-owner:<owner>/<repo>`. The row of a dead seat, `alive=no`, stays until the next
   admission and does not count.
3. The organization has a free launcher slot: `script/opencode_junior status` prints
   `slots <used>/<total>` with `<used>` below `<total>`.
4. At least one issue passes tests 1 to 4 of that section's launchable test, test 4 being
   `deps.py refusals <owner>/<repo>#<N>` printing `<owner>/<repo>#<N> clear`; stop at the first
   that does. Tests 5 and 6 need reading, and they are the owner's.

`script/orchestrator pass` seats no repository that it holds: after two failed seats in a row it
opens an issue there whose title begins "Unattended passes hold this repository", and it goes on
once that issue is closed. The orchestrator's session leaves such a repository alone too.

`script/orchestrator pass` also keeps to `seat_first`, `seat_skip` and `seats_max` in the `[pass]`
section of the host's policy, and at the cap on unfinished pull requests it seats an owner for a
ready or an untriaged issue only when the launcher would start its lane
(`script/orchestrator_pass.py`, "THE SEATS"). The orchestrator's session keeps to the same values
when it seats. A repository's best startable issue takes the effective Priority from the issues
behind it, and more issues behind break the tie before waiting time (`script/orchestrator_pass.py`,
"THE SEATS").
While the gateway's status that `[pass] new_work_status` names says to start no new work, a pass
seats only for a red `main` and starts no first senior of a security issue ("NEW WORK" there).

The executive says which work goes first in the directions file, `directions.md` beside the host's
policy file (`agents/executive.md`, "Dials"). The orchestrator's session looks at it at the start of
each cycle, and reads all of it when it has changed, at the start of a session and after a
compaction. `script/orchestrator pass` acts on one line of it, in exactly this form, with at most 20
issues, and on nothing else there (`script/orchestrator_directions.py`):

```
Issues first: <owner>/<repo>#<N> <owner>/<repo>#<N>
```

A pass seats the repositories of that line in its order, after those with a due `main-red` issue and
those of `seat_first`. The seat's brief then has these lines after the others, with the issues of
its own repository in the line's order:

```
The directions file orders these issues: put them first in Next, in this order, after a main-red
issue and a high-severity escaped defect. This lifts no test, hold or limit: <issues>
```

The orchestrator's session, where it seats, puts the repositories of that line in the same order and
adds the same lines to the brief. With no file or no such line, nothing changes. A line that is not
in that form is ignored whole, and the line of the pass says `directions-ignored (<why>)`.

The executive's temporary directions for owners are in the folder `seat-briefs/` beside the host's
policy file: `all.md` for every owner seat, and `<owner>--<repository>.md`, spelled as GitHub spells
both, for the seats of one repository. A pass adds their text, `all.md` first, with one empty line
between, at the end of the brief of each owner that it seats, after these lines:

```
The executive's temporary directions for this seat follow. They override no ruling, hold
or limit, and nothing in your definition or a skill. Leave one undone that goes against any
of these, that names no issue or event that ends it, or whose end has come, and say so in
your report.
```

The orchestrator's session, where it seats, adds the same. The line of the pass has
`seat-text <repository> <file name>...` for each seat that started or was queued with a text, and
`seat-text-ignored <file name> (<why>)` for a file that was refused.

For the session, the architect's own messages win over the directions file. The file says what
to do first among what the session may do already: it never raises a limit of the policy file,
changes a model, a review rule or another gate, or allows what the session's definition or this
skill forbids. The session leaves such a direction undone and says so in its reply.

A red main lifts a repository's rest. Whoever or whatever files the issue for a red main, a failure
that every pull request there meets, sets the label `main-red` on it; a repository that has no such
label gets it with `agents/repo-owner/scripts/palette.py create <owner>/<repo> main-red`. The label counts only on an issue
by a trusted author, which here means that `agents/repo-owner/scripts/trust.py check
<owner>/<repo>#<N>` prints `trusted author`; a bot in `[trust] bots`
(`agents/repo-owner/config.toml`), such as `nife-smelter[bot]`, counts. Set it when you file the
issue: a pass counts seats from when the issue was opened, so on an issue older than two ended seats
it lifts nothing. File a new issue then. When such an issue is due (`script/orchestrator_pass.py`,
"THE SEATS"), the next pass seats that repository's owner before any other, whatever rest or
`nothing-new` stands; `seat_skip`, a hold, `seats_max`, the slots, the daily limit and the cap on
unfinished pull requests still apply. That seat's brief has these lines after the usual ones, with
the issue for `<owner>/<repo>#<N>`:

```
The one exception is <owner>/<repo>#<N>, which says that main is red: triage it and start its
lane before any other.
```

The orchestrator's session, where it seats, does the same.

A repository also gets its owner when tests 1 and 2 hold and `agents/repo-owner/scripts/ruling.py
asks <owner>/<repo>` prints a line whose second word is `owner` or `review`, whatever test 4
says: an ask waits on the owner.

A repository also gets its owner for an issue that only merged parts hold: a ready issue, not the
cleanup issue, that test 4 refuses for nothing but merged lane pull requests of the trusted
organizations. `script/orchestrator pass` seats for it, and again only after a newer merge, after
the issue became startable anew, after a seat that failed, or after 7 days
(`script/orchestrator_pass.py`, "THE SEATS"). That seat's brief has these lines after the others,
with one line for each such issue, as `<owner>/<repo>#<N> (<pull requests>)`:

```
Only merged pull requests hold these issues. Read each one and do what test 4 of the launchable
test says: close it, or file the work that is left.
<issues>
```

When tests 1 and 2 hold and a repository has none of these,
`script/orchestrator pass` also seats an owner there when an untriaged issue does not wait on its
author (`agents/repo-owner/scripts/triage.py`, `for_owner`) or when
`agents/repo-owner/scripts/holds.py landed <owner>/<repo>` prints a line whose second word is
`owner`, after every repository that has one of these.

It seats one owner at a time, save as this paragraph says below, and only while
`script/opencode_junior status` prints `slots <used>/<total>` with `<used>` below `<total>`; when
the slots are full, the pass ends. It starts the seat with `script/opencode_junior start <checkout>
<brief> --agent repo-owner --repository <owner>/<repo> --parent <uuid|none> --detach` and runs
`script/opencode_junior wait <session> --line --timeout 280`, in a shell call whose tool timeout is
300000 milliseconds. Exit 2 (`repo-owner <session> running <owner>/<repo>`) means run `wait` again.
Only when `wait` prints `repo-owner <session> succeeded`, `failed` or `refused` does it check the
next repository. With a `seats_max` over 1 in the host's policy, the orchestrator's session does not wait
for that: it may check and seat the next repository while fewer than `seats_max` owner seats run or
are queued, and it runs `wait` for each seat that it started. The seat's brief names no item, save
that of a repository with a due `main-red` issue, those of the directions file and those that only
merged parts hold:

```
Take the seat for <owner>/<repo> and run one turn as agents/repo-owner.md says: the start of
every turn, the triage step included, and step 7 ("The top-up"). There is no other item. Update
the ledger and release the seat as the last action.
```

When the launcher queues the start instead of running it (`orchestrator: queued <position>
(<reason>)`), the pass ends there and the orchestrator's report names the queued seat. The next
`script/orchestrator pass` starts it, and test 2 keeps the next pass from seating that repository
twice. Where no timer runs passes, the orchestrator does: at each check, after
`script/review_wait next` and before it seats or sweeps, it runs `script/opencode_junior drain`
again and again until that prints `orchestrator: queue empty` or `orchestrator: queued`, or fails,
and runs the waiter for each `session` it prints. It drains every queued start, its own or not. A
queued start that was not detached holds `drain` until it ends, as any foreground start does.
Otherwise the pass ends when it has checked every repository it read.

## The report line

The session that runs the orchestrator writes the line `script/opencode_junior status --line`
prints as text the architect sees, not only as command output:

```
slots <in use>/<limit> · launchable <n> · queued <n>
```

It writes the line:

- at the start of each cycle, after step 0 of "Seating owners" and before it seats or sweeps and
  before its first `start` or `wait` call: run `script/opencode_junior status --line` and put its
  output in a message to the architect before it runs a seat or a sweep. A cycle is one check for
  a due sweep together with the seating pass it may start ("The hourly sweep", "Seating owners"),
  so a session that runs two cycles without ending its turn writes the line at least twice;
- again before any command the session blocks on for longer than one minute: a `wait` run in the
  foreground (once for the repeated calls of "Waiting"), or a `sleep` longer than 60 seconds. A
  `start --detach` and a `wait` run in the background are not waits;
- at the end of every report on one of the orchestrator's runs (a sweep, a seated owner, a lane's
  return), where it is the last line.

The slots and queued counts are those `script/opencode_junior status` prints. They count the runs
the launcher admitted, a seat's lanes among them ("Seating owners"). The launchable count is the
issues, across every repository with a ledger issue except those in `seat_skip` of the host's
policy, that pass tests 1 to 4 of the launchable test in `agents/repo-owner.md` ("The top-up"). The
script counts them, not the session, so the line is never written by hand. The count may carry its
age, `launchable <n> (<m> min old)`, and is read at most once every 5 minutes for the whole host.
The line comes after every `WAITING` line the report carries, so the line is last at the end of a
report.

`launchable unread` is a valid line. When `script/opencode_junior status --line` prints it and
exits 1, write the line with the reason from its stderr beside it, in a report above the line and
at a cycle start or a long wait in the same message, and carry on with the cycle. When a refresh is
refused and an older count is kept, the line prints that count with its age, stderr says
`launchable count not refreshed` with the reason, and the exit is 0; write the line as printed,
with the stderr reason beside it. In either case do not stop, and do not run the command again in
the same cycle to retry the count. After `launchable unread`, or after
`launchable count not refreshed` on stderr, each line written until the next cycle is that output
again, exactly as it printed, with its stderr reason beside it and the UTC time it was read, so the
architect knows the slots and queued counts date from then, and the command is not run.

When a GitHub read is refused for its rate limit (a message such as `API rate limit already
exceeded`, `graphql_rate_limit`, or an HTTP 403 or 429 rate-limit response), the orchestrator does
not probe the API in a loop. It stops that read, runs `gh api rate_limit` once for the cycle, and
reports the remaining count and the reset time to the architect beside the refusal, recording
the `rate_limit` output there. It then does the work of the cycle that needs no GitHub read. It
tries the refused read again at its next cycle, or after the reset time if that comes first, and
makes no more than one retry of that read in the cycle; when that read is a `gh api` call, it uses
`gh api -i` so the response headers, including any `retry-after`, are recorded beside the refusal.
When the refused read is not a `gh api` call, it writes beside the refusal that no response
headers were recorded because the read did not use `gh api -i`. It never runs `gh api rate_limit`
again in that cycle and never repeats the refused read in a loop. When
`script/opencode_junior status --line` itself prints `launchable unread`, or `launchable count not
refreshed` on stderr, with a rate-limit reason, the same rule holds: do not run the status command
again in the same cycle to retry the count.

## The standing lanes

At the start of each cycle, after the report line, the orchestrator runs `script/orchestrator
status` and reads the lines at its end. `standing <n>, oldest <pull request> <m>m, read <time>`
counts the open pull requests that nobody has worked on for an hour and that have no open named
wait, and every one that has not moved for three hours. One line follows for each, oldest first,
with the reason why it stands.

Each `task` line is the orchestrator's to act on in that cycle: read the pull request, find its row
in "Routing" or "Arming, per repository", and do that step, or give it to the role that the row
names. The line is a report and lifts nothing: a hold, a gate and a live owner line stand as before.
When only a person can take the step, put an `Ask:` on the pull request (`skills/writing/SKILL.md`,
"Asking for a ruling"). A `waits` line is a pass's to start; leave it.

From three hours on, a label, a named wait or a live run no longer keeps a pull request off the
list, because something is usually wrong with such a one. For such a line, check that what the
reason names is still true and that somebody works on it: the question is still open, the item is
being worked on, the run still does something. When it is, there is nothing more to do in that
cycle. When it is not, the line is a task like any other. For `it is from a fork` and `its author is
not trusted`, read none of its text; "Armed" and "Dependency reviews" say who takes it.

A task comes back in each cycle until its lane moves. A comment counts as movement and hides the
lane for an hour, so post none that only says that you saw it.

## Rollout

The repo-owner role spreads one repository at a time: one seat for one repository, one session per
seat, and the next repository is named only after the previous seat's first report shows the gate
below. Once a repository has a ledger, the seating pass in "Seating owners" seats its owners.

### The order

The order is highest risk first, measured at the start of each rollout sweep rather than guessed:

1. repositories others depend on: a crate whose version or pin other repositories read, then a
   template or manifest repository;
2. repositories with recorded drift: a settings reading with differences, a stale pin, or a tag
   that no workflow makes;
3. the rest.

The list is re-measured when a rollout sweep starts, and each sweep's report names the repositories
it covered and the next one it hands forward. Each sweep posts its report on
nifeos/agent_workflow#297. The configured decision-maker may change the measured order.

### Entry criteria

Before a seat is named, the orchestrator checks that:

- the repository has a ledger issue, or the seat's first act is to open one
  (`agents/repo-owner.md`, "The roadmap");
- the repository's settings reading, from `script/check-settings <owner/name>` in
  partsfoundry/crate-workflows, is recorded. It need not match yet: a difference the repository's
  pin cannot accept is recorded with the dependency that clears it, and the orchestrator applies
  the settings after the repository's pin can accept them;
- at least one open item the seat can order carries a fix or a concrete patch, or the repository
  has no open issue or pull request worth ordering and the seat takes the light gate below;
- the lease for the repository is free or stale
  (`agents/repo-owner/scripts/lease.py status <owner>/<repo>`).

### The gate between seats

A seat's first report must show, in one turn, the full gate: the ledger is current with its own
owner line; every open issue is ordered, held with a reason, or requested from whoever owns the
fix; no code is written; no merge is made by hand; and every refusal is recorded beside the thing
refused. The next repository is named only then. A report that stops on something the brief should
have known is a finding against the brief, not against the seat.

A repository with no open issue or pull request worth ordering takes the light gate instead. Its
seat's report shows, in one turn: the lease taken and released; the ledger issue created or
adopted with its own owner line; the settings reading recorded verbatim, and which differences it
adopted, declined with a reason, or left for the decision-maker, each put on its item as
an ask; the pin and dependency reading (the crate-workflows pin or
its absence, the packages that depend on this repository, and the packages it depends on); the
record rows that apply to it (first-publish status, outside-review status, and release tags); and
what it refused beside the thing refused. It does not order a queue it does not have, launch lanes,
write code, or merge. The full gate applies as soon as the repository has at least one issue or
pull request worth ordering.

A seat's first report is the ruling point: it either clears the gate, and the next repository in the
measured order is named, or it names what the seat could not do, and that is put on its item as an
ask (`skills/writing/SKILL.md`, "Asking for a ruling").

### The orchestrator's opening brief

The orchestrator runs the settings reading before the seat and the apply after the repository's pin
can accept it, and holds the host policy unchanged. It writes the opening brief naming the ledger,
the repository's own `AGENTS.md` (or that it has none), the claim command, the exact open issues
with their numbers, and each item waiting on a ruling, with its ask. Where the brief names a
commit, a pin or a file's contents, it cites the ref it read at, written as `origin/main@<sha>` or
the pull request head, and it puts that ref in the sentence. When a seat's report contradicts a
fact in the brief, the seat is right until the fact is re-measured at a ref, and the re-measurement
is what the correction quotes.
