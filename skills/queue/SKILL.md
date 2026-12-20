---
name: queue
description: >-
  How a pull request in the nifeos and partsfoundry organizations reaches merge: how each
  repository arms one, what counts as armed, the watcher that waits on one (script/pr_wait), the
  routing table from a watcher's event to the action that clears it, the ownership table, and the
  hourly board sweep. Load before arming, re-running, routing a stall or sweeping the board.
---

# The queue

An adopter outside nifeos and partsfoundry uses only the owner-line format below; its repository's
own `AGENTS.md` says how its pull requests are armed and swept.

Every open pull request in both organizations has something moving it to merge. This skill says
how to tell, and what to do when nothing is.

## Arming, per repository

Read the repository's own `AGENTS.md` first; it wins over this table.

A workflow comment that says it does not arm, or that a person merges its pull request, is not a
hold and not an architect fork: arm any ready, green pull request by this table, including one a
bot or a workflow opened (a pin bump, generated pages, metrics). The holds are the ones the
repository's checks enforce: a hold label such as `needs-architect`, a `Held on` or `Blocked-by:`
line, a draft, or a red check.

| repository | how to arm |
|---|---|
| nifeos/nife | `helpers/arm.sh <N>`, after `gh pr ready <N>` and once the ready run's lint has passed (nife's lint fails a draft on purpose) |
| nifeos/record | `gh pr merge <N> --auto --merge`; the merge queue takes it from there |
| nifeos/basalt | `gh pr merge <N> --auto --merge` |
| nifeos/agent_workflow | `gh pr merge <N> --auto --merge` |
| a partsfoundry crate | `gh pr merge <N> --auto --merge` |

## Armed

A pull request is armed when its checks are running or green and either it sits in a merge queue
(GraphQL `mergeQueueEntry` is not null) or it is CLEAN with auto-merge set (`autoMergeRequest` is
not null). GitHub clears `autoMergeRequest` when a pull request enters a queue, so a queue entry
alone counts. Armed and CLEAN but not queued for two sweeps in a row is not armed: arm it again. A
pull request Dependabot opened is never armed again by this rule; it routes by "Dependency
reviews".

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

- **Check** before any edit in a worktree: read the line
  (`gh pr view <N> --json body --jq .body | head -1`). Take the lane only when it names `none`,
  names you, or the line is missing its owner part (an older claim). A line that names you by a
  handle while you have a UUID is yours: take it again with the UUID. A line that names another
  agent by a handle is refused as missing its UUID; its owner takes it again with the UUID, and
  anyone else stops and reports it. Any other owner is live until the maintainer or the shepherd
  releases it: stop and report the line.
- **Take** the lane: rewrite the line with your owner and the time (`gh pr edit <N> --body-file
  <file>`, the rest of the body unchanged), then record it in the worktree, where git hooks can
  read it: `git config extensions.worktreeConfig true` and
  `git config --worktree lane.owner <owner>`.
- **Hand off**: a lane that ends sets `none` with the time. The shepherd releases a lane the same
  way on a `new-lane` route (`agents/shepherd.md`, "Stalled lanes"), and the maintainer one whose
  owner it knows has ended; the next agent takes it. Nobody writes another agent's id onto the
  line, except that a bracketed lane's specifying senior writes the owner string that
  `script/opencode_junior mint` printed for the junior it is about to start
  (`agents/senior-engineer.md`, step 6), and that a shepherd starting a Claude Opus
  `pull-request-reviewer` on the `review` route writes the reviewer's owner string on the line
  while it runs (`agents/shepherd.md`, "Stalled lanes"). A pull request parked for the architect
  or the bench has its owner set to `none`, with the time, when it is parked.
- **Juniors** work under the owner their brief names: the senior's, or in a bracketed lane their
  own string. They read the line, confirm it, and never rewrite it or set `lane.owner`. Where the
  rule hook is wired, it lets a `junior-engineer` commit under an owner whose UUID is among its
  ancestors in the ledger, or under any owner named by a handle. In a bracketed lane the line
  names the junior itself, so the hook's ledger allows it; the senior takes the line back for its
  own string when it returns.
- The ownership table's owner column copies the line.

## The watcher

Agents never poll. `script/pr_wait <owner>/<repo>#<N>` polls for them and exits on the first
event. Its header holds the contract: at least 300 seconds between polls, GraphQL only,
`mergeQueueEntry { state }` for the queue, never `gh run watch`, and it changes nothing. Exit 0
prints `merged <target> <sha>`. Exit 2 prints `event <target> <kind> <detail>`, and `<kind>` keys
the table below. Start it again after acting on its event.

A watcher wakes only an agent that is still there to receive its exit, so where it runs depends on
the harness:

- Under **Claude Code**, start it as a background command and end the turn: the harness wakes the
  session that started it when it exits.
- Under **opencode**, a background command's exit reaches nobody once the run ends (on Linux the
  launcher also kills it). A shepherd runs a watcher only in the foreground of its turn, as one
  shell call whose tool timeout is 600 seconds longer than the watcher's (`script/pr_wait
  <owner>/<repo>#<N> --timeout 3000`, with a tool timeout of 3600000 milliseconds), and only on
  the one pull request its brief names with `watch <owner>/<repo>#<N>`. The event line returns to
  the same turn. Every other pull request it leaves waiting gets the mover `parked: sweep` ("The
  ownership table"), and so does the watched one when its watcher exits `timeout`: the shepherd
  records it in the local state with `script/ownership_table set parked <owner>/<repo>#<N> sweep`.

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
reports `watcher not recorded` to the maintainer.

## The junior waiter

A senior that ends with `WAITING junior <session> on <owner>/<repo>#<N>` has left a junior running
in a bracketed lane. Whoever it reported to runs `script/opencode_junior wait <session>` from a
checkout of nifeos/agent_workflow on the junior's host: in the background where its harness wakes
it when a background command ends, and in the foreground of a turn where the harness wakes nobody,
as under opencode. It reads only a local file, so it can run for hours without a network. It exits
0 when the junior ends, and its first line is `junior <session> <done|stopped|failed>` and then the
pull request, as `<owner>/<repo>#<N>`. It exits 2, printing `running`, at its timeout; start it
again. Its output is the next senior's brief: never trim it, and never add the junior's log to it.

## Routing

Read the pull request before acting, because an event can be a moment stale. Each event gets one
action: the first row that matches it.

| event | action |
|---|---|
| `check-failed`, and the log shows a flake or an infrastructure failure (a lost runner, a network timeout, a rate limit, or an `actions/checkout` that could not reach github.com) | re-run the failed jobs once (`gh run rerun <run> --failed`); a second failure on the same check routes as a real one, unless its log still shows the infrastructure signature. A job that failed in checkout did not read the change, so its name is not evidence about it |
| `behind`, `dirty`, `check-failed`, `queue-unmergeable` or `ejected`, on a pull request Dependabot opened | `behind` or `dirty`: first run the command test under "Dependency reviews"; when it finds nothing pending, comment `@dependabot rebase` on it, and its new head waits for a new review. Any other: report it to the maintainer. Never push to it, and never brief an agent to push to it or arm it |
| `unarmed` or `auto-merge-off`, and the pull request is ready and green, and Dependabot did not open it | arm it, by the table above |
| `unarmed` or `auto-merge-off` on a pull request Dependabot opened (`dependabot[bot]`) | "Dependency reviews" below |
| `behind` or `dirty` with a mechanical cause (main to merge in, a CHANGELOG conflict, a pin bump) | a `junior-engineer`, with a short specification in its brief |
| `check-failed` on a real test, proof or design failure; `queue-unmergeable` or `ejected` with a cause in the code | resume the agent the owner line names where its harness has a way to message it (SendMessage, or `script/opencode_junior continue`); otherwise, or when nobody owns the lane, start a `senior-engineer` with the event in its brief |
| a draft | read its hold paragraph (`Held on`, `Blocked-by:`, `## What I need from you`); every item it waits on needs a mover. A reviewed draft is never held for demand: route it to finish and merge |
| an architect fork, a credential, a bench session or a crates.io step | report to the maintainer and park it; never route these to a lane. A bench session runs under `bench-operator` (`agents/bench-operator.md`), with the architect at the desk |
| the waiter on a session started with `--agent senior-engineer` or `--agent lane` exits 0 (`script/agent_id show <session>` names its `agent_type`) | read the pull request's newest `WAITING` or `STOP` line: `WAITING junior <session>` starts that junior's waiter; `WAITING plan-review` or `WAITING final-review` does nothing, since the `review` route takes it; `STOP sonnet-fallback` starts a Claude Code `senior-engineer` with `model: sonnet`, whose brief names the pull request and the two send-backs; anything else goes to the maintainer |
| the junior waiter exits 0 (`junior <session> done`, `stopped` or `failed`) | release the junior's owner (`none`, with the time), then launch a fresh `senior-engineer` on the lane's arm (`sonnet` when the pull request carries a `STOP sonnet-fallback` line, `opus` for a security lane, else `flash`) with the waiter's whole output as its brief, plus one line saying whether it may mark ready and arm (as the first senior's brief said; without that brief, it may not); a shepherd under opencode reports a security lane's senior, or an `opus` or `sonnet` arm, to the maintainer instead of launching it |
| the junior waiter exits 2 (`running`) | not an event; start the waiter again |
| a `review` route, or `new-lane` on an answered review wait | as `agents/shepherd.md` ("Stalled lanes") says |
| `closed` | drop the row |
| `merged` | drop the row, then run `script/merge_records list <owner>/<repo>#<N>` and give each record it names to its consumer ("The records a merge leaves"); a record it refuses has no consumer and is reported to the maintainer |
| `timeout` | not an event; start the watcher again, except under opencode, where the row becomes `parked: sweep` ("The watcher") |

When the Claude week is exhausted, no reviewer is launched: a review wait stays on the line and
the sweep leaves it standing until the week resets. THE CLAUDE WEEK. The Claude week is exhausted
when `claude -p "/usage"`, run with stdin from `/dev/null`, prints a line
`Current week (all models): <N>% used · day <d> of 7 · resets <when>` (the separator is U+00B7)
whose integer before `% used` is 100, or when a Claude Code launch fails with the usage-limit
error. The text at 100% is assumed, not observed. Neither condition may be assumed: run the
command, or see the launch fail. A review answers the wait as `script/stale_lanes` ("RULE 5")
says. The shepherd runs the test at each sweep before it launches a reviewer; a wait held by a
failed launch is tried again at the next sweep.

## Dependency reviews

The arm workflow of partsfoundry/crate-workflows (`arm.yml`) labels a Dependabot pull request it
cannot arm `dependency-review`, and never arms one while the label is on: it disarms it at each
push. The shepherd moves every Dependabot pull request that is not armed, labelled or not, since a
repository without the arm workflow, or a pull request whose label is missing or was removed, has
no other mover that reads the code. From a checkout of nifeos/agent_workflow, run
`script/dependency_verdict read <owner>/<repo>#<N>` and act on the first word it prints:

| first word | action |
|---|---|
| `none`, with `no-review` or `older-head` | launch a `pull-request-reviewer` with the brief `dependency <pull request URL>`; the mover is `lane <its agent id>`; when it ends, run `read` again. One review per head: when a reviewer you launched for this head has ended and `read` still gives `none`, report the pull request to the maintainer and launch no other |
| `none`, with `malformed` | report the review's URL to the maintainer; launch no second review |
| `nothing-flagged` | when the repository calls the arm workflow (`gh api repos/<owner>/<repo>/contents/.github/workflows/arm.yml` succeeds), arm at the commit it names: `gh pr merge <N> -R <owner>/<repo> --auto --<method> --match-head-commit <sha>`, with `--merge` or `--squash` as the table under "Arming, per repository" gives; then start `script/pr_wait` where its exit reaches you ("The watcher"), and the mover is `queue`. Otherwise, or in a repository whose row there is not a `gh pr merge` command, report it to the maintainer instead: without the arm workflow nothing disarms the pull request when Dependabot pushes a newer version to it |
| `flagged` | report the review's URL to the maintainer and park it, `parked: architect <review URL>`; never arm it |
| `refused` | report it to the maintainer: Dependabot did not open it; never arm it by this table |
| `closed` | drop the row |
| no line, exit 1 or 2 | report the error line to the maintainer; launch nothing and arm nothing |

Leave the label on: a push disarms the pull request and needs a new review, which `read` reports
as `older-head`. Arm a pull request with the label on only by this table. In
partsfoundry/crate-workflows, `arm.yml` is the reusable workflow itself and
`arm-this-repository.yml` calls it, so the same test holds there.

A `@dependabot rebase` or `@dependabot recreate` comment is answered when Dependabot pushes a new
head. One without a new head after one sweep is a stall, not a wait, whether or not Dependabot
reacted to it. Read the newest such comment or stall note, and the head:

```
gh api repos/<owner>/<repo>/issues/<N>/comments --paginate --jq '.[] | select(.body | test("^(@dependabot (rebase|recreate)|Dependabot stall:)")) | "\(.id) \(.created_at) \(.body | split("\n")[0])"' | tail -1
gh pr view <N> -R <owner>/<repo> --json commits --jq '.commits[-1].committedDate'
```

Run this test before `script/dependency_verdict read`, and before any new command:

- The newest is a `Dependabot stall:` note, and the head is older than it: the stall is already
  reported and the row stays `parked: architect <that note's URL>`. Change nothing.
- The newest is a command, the head's `committedDate` is older than its `created_at`, and it is
  under 60 minutes old: the pull request waits for Dependabot. The row reads `parked: sweep`; post
  nothing and launch no review.
- The same, at least 60 minutes old: it is a stall. A stalled `@dependabot rebase` gets one comment
  `@dependabot recreate`, and the row stays `parked: sweep`. For a stalled `@dependabot recreate`,
  comment `Dependabot stall: recreate at <created_at> got no new head`, report the pull request to
  the maintainer, and park it, `parked: architect <that comment's URL>`; post no third command.
- Otherwise (no such comment, or a head newer than it) nothing is pending: go on to the table
  above, or post the command the routing table gives.

## The ownership table

Every open pull request in the two organizations has one row, so that nothing depends on a
session's memory:

| pull request | owner | mover | since (UTC) |
|---|---|---|---|

The table lives in host-local state, never committed, at
`$XDG_STATE_HOME/agent_workflow/ownership-table.json` (default
`~/.local/state/agent_workflow/ownership-table.json`), and `script/ownership_table` in
nifeos/agent_workflow renders it. The owner column copies the pull request's owner line (above,
"The owner line"), `none` included. The mover is exactly one of: `lane <agent id>`; `queue`
(armed: the merge queue or auto-merge moves it, whether or not a watcher runs); `watcher on
<owner>/<repo>#<M> by <owner string>` (a watcher on `<M>`, the row's own pull request or a
blocker, whose exit reaches the agent the owner string names; "The watcher" says when it holds);
`parked: sweep` (nothing runs on it: the next sweep reads it and routes it); `parked: architect
<link>` (a decision already brought); `parked: bench <issue>` (a `needs-bench` item); `none
(unclaimed)` (no owner line, or one that names `none`). A `parked: sweep` row keeps its owner line;
only a pull request parked for the architect or the bench has its owner released ("The owner
line"). A running junior waiter is not recorded in local state; its pull request renders
`lane <session>` from the owner line the senior wrote.

The renderer derives `queue` and `lane <agent id>`, and the owner column, from GitHub on every
render. The shepherd records the two movers GitHub does not record in the local state file with
`script/ownership_table set parked <pr> (sweep | architect <link> | bench <issue>)` and
`script/ownership_table set watcher <pr> --target <pr> --by <owner string> --pid <int> --host
<host> --start <YYYY-MM-DDTHH:MMZ>`, and removes an annotation with
`script/ownership_table clear <pr>`. The precedence is: an armed pull request renders `queue`;
otherwise `parked` renders its string; otherwise `watcher` renders `watcher on <target> by <by>`;
otherwise the GitHub-derived mover renders. An entry whose pull request is no longer open is
ignored.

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

## The hourly sweep

The session that runs the orchestrator starts the sweeps, from its own session, for as long as it
runs; no timer, service or scheduled job starts them. Each sweep is one shepherd session, started
from a checkout of nifeos/agent_workflow with `script/opencode_junior start <checkout> <brief>
--agent shepherd --parent <uuid|none>`, whose brief says `sweep the board`. Anything else the
orchestrator has for the shepherd (an arm, a route, a `watch`) goes into that brief, so every
shepherd session the orchestrator starts is a sweep.

A sweep is due one hour after the previous sweep began. The orchestrator checks at that time, or,
when it is not acting then, the next time it acts. When the previous sweep has ended, it starts the
next sweep. When the previous sweep is still running, that slot is skipped, no second sweep starts,
and the next check falls one hour later. Two records the orchestrator's host already keeps answer
both questions, and the cadence keeps no state of its own:

- The previous sweep began at the `start` of the newest opencode `shepherd` launch row in the
  host's agent ledger (README, "Agent IDs"; the path is in `script/agent_id`'s docstring). The
  ledger appends rows in launch order, so it is the last such row, and its `handle` is the sweep's
  session:

  ```
  grep '"agent_type":"shepherd"' <ledger path> | grep '"harness":"opencode"' | tail -1
  ```

- That sweep is still running while `script/opencode_junior status` prints a `row <session>` line
  for its session whose `pid=` is alive (`ps -p <pid>` exits 0). The launcher holds that row for the
  whole run and releases it when the run ends, so no row, or a row whose pid is gone, means the
  sweep has ended.

Each sweep runs these steps:

1. List every open pull request: `gh search prs --owner nifeos --owner partsfoundry --state open
   --limit 200`.
2. Run `script/stale_lanes` from a checkout of nifeos/agent_workflow. Each pull request it lists
   is routed by its route, the word after `idle <minutes>m`, in step 9, as `agents/shepherd.md`
   ("Stalled lanes") says, whatever its row says. A listing alone never releases an owner line;
   only a `new-lane` route does, in the turn that starts the next agent. A pull request labelled
   `stalled` ("The stalled label") is read the same way;
   `gh search prs --owner nifeos --owner partsfoundry --state open --label stalled` lists them.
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
   `parked: sweep` row is routed the same way and its local annotation updated. Check too that its
   owner is live (`script/owner_state show <owner>`); release an owner only on a `new-lane` route
   (step 2). For an owner `opencode@<host>/<session>` on this host, run
   `script/opencode_junior wait <session> --timeout 0`: `running` keeps the owner live, and an
   ended junior routes by the routing table. An owner on another host is that host's to check.
5. For each draft, read its hold paragraph and check every item it waits on.
6. List the open pull requests Dependabot opened (`gh search prs --owner nifeos --owner partsfoundry
   --state open --author app/dependabot`). Route each that is not armed by "Dependency reviews",
   the command test there first. Check each that is armed as follows; when a `gh` call or the
   script fails (exit 1 or 2), report the error line to the maintainer and change nothing.
   - Labelled `dependency-review`, or in a repository that does not call the arm workflow (the
     test under "Dependency reviews"): run `script/dependency_verdict read`. Unless it prints
     `nothing-flagged`, disarm it (`gh pr merge <N> -R <owner>/<repo> --disable-auto`) and route
     it by "Dependency reviews".
   - Otherwise the arm workflow armed it as our own. Read the newest run of the repository's caller
     (`arm.yml`, or `arm-this-repository.yml` in partsfoundry/crate-workflows) for its head:
     `gh run list -R <owner>/<repo> --workflow <caller> --commit <head sha> --limit 1 --json
     databaseId,status,conclusion,attempt`. A run still in progress, or one that finished with
     `success`, leaves it armed. Otherwise disarm it; then, when that run exists and its `attempt`
     is 1, re-run it (`gh run rerun <databaseId>`) so that the arm workflow judges the head again,
     and when there is no run or it was already re-run, report it to the maintainer.
7. Run `script/merge_records sweep` from a checkout of nifeos/agent_workflow. Each line is an open
   issue whose body names a pull request that merged after the issue was last updated: close it
   when its named work landed, or comment why it stays open (a hardware run, a later release, a
   condition the pull request did not meet). Closing the issue, commenting or any edit moves its
   update time past the merge, so the row leaves the next sweep.
8. Open `weekly-failure` issues in both organizations each need a lane. Which crate repositories
   are behind the newest crate-workflows tag is read from the open `pin-drift` issue in
   nifeos/agent_workflow, not remembered: the weekly pin drift workflow maintains it.
9. Any row without a mover gets one in the same turn, by the routing table. A pull request
   `script/stale_lanes` listed is such a row. When the routing table gives a mover GitHub does not
   record (`parked: ...` or `watcher on ...`), record it in the local state with
   `script/ownership_table set ...`; when the mover is one GitHub records, clear any stale local
   annotation with `script/ownership_table clear <pr>`. Nothing waits for the next sweep.
10. Update the local state for every annotation the sweep changed, run `script/ownership_table` to
    render the table (the table is not written to any issue), and report one line: open, armed,
    with a lane, parked, and what moved.
