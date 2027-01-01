# The senior's page of the queue

What a senior looks up during a lane. `skills/queue/SKILL.md` holds the rest, for those who run the
queue, and points here without repeating it. A section that this page names in quotes and does not
have is in that file, and a senior does not need to open it: where a text here says "Routing", a
senior reads "Routing for a senior".

## The owner line

The first line of every lane's pull request body is
`` **Lane:** `<branch>` · **Fleet:** `<host>` · **Owner:** `<owner>` since <UTC time> ``, the time
written as `2026-12-13T18:00Z`. `<owner>` is `<harness>@<host>/<agent>`, or `none` when nobody
owns it. Fleet is set once.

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
  (`idle-lane`, `plan-review` or `final-review`) is released: take the line from it, with `--from`
  that owner. When the line names anyone else by then, stop and report it.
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
  mint` printed for the junior it is about to start (`agents/tasks/senior-engineer/hand-off.md`,
  step 6). In a
  bracketed lane, whoever runs the junior waiter releases the junior's owner when the junior ends
  and `script/orchestrator take` lets it go on ("The junior waiter"), or a pass, for an end that
  nobody took in ten minutes, or whose taker started no senior within five. A pull request parked
  for the architect or the bench has its owner set to `none`, with the time, when it is parked.
- **Juniors** work under the owner their brief names: the senior's, or in a bracketed lane their
  own string. They read the line, confirm it, and never rewrite it or set `lane.owner`. Where the
  rule hook is wired, it lets a `junior-engineer` commit under an owner whose UUID is among its
  ancestors in the ledger, or under any owner named by a handle. In a bracketed lane the line
  names the junior itself, so the hook's ledger allows it; the senior takes the line back for its
  own string when it returns.

## The owner's session

A senior that `script/opencode_junior` started detached with a helper server (`helpers_per_slot`
over 0; README, "Helpers in a slot") keeps its session and its slot from the claim to the merge:
plan, code, reviews, fixes, checks and the merge queue. It makes each step a `script/helper` call in
that session: `review plan` and `review final` for the reviews, `junior` and `fix` for the code, and
`watch` for the checks and the merge queue (`script/helper watch <owner>/<repo>#<N> <worktree>`),
which runs `script/pr_wait` and prints and exits as it does: 0 merged, 2 an event, 1 a failure. It
stays alive while a call runs and runs the same call again at exit 76. It routes each event of the
watch itself by "Routing for a senior", with "Ready and arm" and "Review threads": on `unarmed` or
`auto-merge-off` it arms the pull request as "Ready and arm" says; on `threads-open` it answers and
resolves the threads; on a `check-failed` flake it re-runs the failed jobs once; on `check-failed`,
`queue-unmergeable` or `ejected` with a cause in the change, or `behind` or `dirty` with a
mechanical cause, it makes the pull request a draft first ("A fix to a ready pull request"), then
uses `script/helper fix` and a new final review through `script/helper review final`; on `timeout`
it calls `watch` again and keeps the owner line; on `merged` it does what a merge leaves and
finishes as step 9 of `agents/tasks/senior-engineer/ready-and-arm.md` says; on `closed` it releases
the owner line and reports; on any other event, or when the arming command refuses, it releases the
owner line and names the event in its report, and the hourly sweep routes it. On exit 1 it calls
`watch` once more; on a second exit 1 it releases the owner line and ends with `WAITING watch
<owner>/<repo>#<N>`. On exit 3 of `watch` the server refused the call. When the message begins
`helper: GitHub did not answer`, it calls `watch` again, and takes the next step only at the third
such refusal in a row. At any other refusal, or at that third one, it releases the owner line if
that still names it, reports the message, and, unless another owner has the line, ends with that
same line. When something in "Ready and arm" withholds the arming, it does not call `watch`, or
calls it no more: it releases the owner line, names the hold in its report and ends as step 9 says,
with no `WAITING watch` line. After an event that it handled and that left it the owner line, it
calls `watch` again while the pull request is not merged. It does not hand off, post a `WAITING`
line or end while it can make the next call. The hand-off, the `WAITING` lines and the chain are
the safety net for a session without a helper server, and for one that is lost, is over the token
ceiling or has to change its model. A wait outside the factory (an answer from the architect, the
bench, a date or another issue) is given up with `script/helper wait`, which frees the slot and ends
the session; checks and the merge queue keep the slot.

A new senior takes the lane only when the session is lost, is over the token ceiling, or has to
change its model. Until then the owner line names the owner and the owner's session runs on. An
opencode owner's time limit is one of quiet, and each growth of its log moves the deadline out
again (README, "Heavy commands"). A Claude Sonnet owner keeps the wall-clock limit, since Claude
Code runs have no token ceiling.

## Arming, per repository

Read the repository's own `AGENTS.md` first; it wins over this table.

A workflow comment that says it does not arm, or that a person merges its pull request, is not a
hold and not an architect fork: arm any ready, green pull request by this table, including one a
bot or a workflow opened (a pin bump, generated pages, metrics). The holds are:

- a hold label: `needs-architect`, `needs-bench`, `needs-owner`, `held-by-lane` or
  `held-for-red-trunk`;
- a body line that opens `Do not mark this pull request ready`;
- a body line that opens `Held on` or `Blocked-by:`, or `Blocked on` or `Blocked by` and an issue or a
  pull request, even one inside a code block; a `Blocked-by:` or `Blocked on:` line ends by itself
  when each pull request it names has merged and each issue it names is closed as completed by a
  trusted account;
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
request ready keeps its owner line until it has armed it or routed the failure. It runs `gh pr
ready <N>`, then `script/pr_wait <owner>/<repo>#<N> --timeout 3000` ("The watcher"), arms on the
`unarmed` event, routes any other event by "Routing", and only then sets the owner to `none`. On
`timeout` a session without a helper server sets the owner to `none` and leaves the arming to the
sweep's `arm` route ("Armed by the sweep"); an owner with one calls `watch` again ("The owner's
session"). This binds a Claude Code lane and an owner. An opencode senior with a helper server
keeps the owner line, calls `script/helper watch <owner>/<repo>#<N> <worktree>` after `gh pr ready
<N>`, arms on `unarmed` and watches on ("The owner's session"). An opencode senior without a helper
server cannot wait, so it releases the owner line after `gh pr ready <N>` and ends with a `WAITING
watch` line (`agents/tasks/senior-engineer/ready-and-arm.md`, "Ready and arm"). A sweep starts no
watcher and follows "The finished draft" instead.

## Armed

A pull request is armed when its checks are running or green and either it sits in a merge queue
(GraphQL `mergeQueueEntry` is not null) or auto-merge is set (`autoMergeRequest` is not null),
whatever its merge state. GitHub clears `autoMergeRequest` when a pull request enters a queue, so a queue entry
alone counts. Armed and CLEAN but not queued for two sweeps in a row is not armed: arm it again. A
pull request Dependabot opened is never armed again by this rule; it routes by "Dependency
reviews".

## Trusted authors

A `WAITING`, `STOP` or `Plan send-back` line on a pull request counts only from a trusted author: a
member of nifeos or partsfoundry, or the agents' App, `nifeos-agents[bot]`. Read the author with the
line, ignore any other author's, and take the newest trusted one.

## Routing for a senior

Once its pull request is ready, a senior takes the first row below that matches a failed check or an
event of `script/pr_wait`. On a draft it takes the flake row too; it names any other failure whose
cause is not in the change in its report, keeps the owner line and goes on with the lane. A failure
or a conflict whose cause is in the change is the senior's own work. `unarmed`, `threads-open` and
`merged` go as `agents/tasks/senior-engineer/ready-and-arm.md` says ("Ready and arm",
"Review threads"), and
`auto-merge-off` goes as `unarmed` does. On any other event of a ready pull request, or when the
arming command refuses, an owner with a helper server routes the event in its session ("The owner's
session"); any other senior starts nothing, sets the owner to `none` and names the event in its
report, and the hourly sweep routes it.

| event | action |
|---|---|
| `check-failed`, and the log shows a flake or an infrastructure failure (a lost runner, a network timeout, a rate limit, or an `actions/checkout` that could not reach github.com) | re-run the failed jobs once (`gh run rerun <run> --failed`); a second failure on the same check routes as a real one, unless its log still shows the infrastructure signature. A job that failed in checkout did not read the change, so its name is not evidence about it |
| `behind` or `dirty` with a mechanical cause (main to merge in, a CHANGELOG conflict, a pin bump) | a `junior-engineer`, with a short specification in its brief. When the pull request is ready and the junior will push a commit after which the final review runs again (a merge with a resolved conflict, a pin bump), the session that starts or hands off the junior first disarms it and makes it a draft (`agents/tasks/senior-engineer/ready-and-arm.md`, "A fix to a ready pull request"), and it gets a new final review |

## A senior's hand-off

A session may also hand off on any pull request that it or an agent under it opened with its owner
line in backticks. A session a seat started on an issue stays in the issue's repository.

A senior that finds its own brief wrong before it ends withdraws the hand-off with
`script/opencode_junior withdraw <session>` and hands off again.

On a lane the trial of #768 picks, the senior makes the change itself and starts no junior
(`agents/senior-engineer.md`, "Making the change itself"): it keeps the owner line while it works,
and starts the final review. When that review has to wait, it releases the line as step 5 there
says.

An owner with a helper server does not hand off: it keeps its session ("The owner's session"). The
hand-off is for a session without a helper server, or one that cannot go on.
