---
name: queue
description: >-
  How a pull request in the nifeos and partsfoundry organizations reaches merge: how each
  repository arms one, what counts as armed, the watcher that waits on one (script/pr_wait), the
  routing table from a watcher's event to the action that clears it, the ownership table, and the
  hourly board sweep. Load before arming, re-running, routing a stall or sweeping the board.
---

# The queue

Every open pull request in both organizations has something moving it to merge. This skill says
how to tell, and what to do when nothing is.

## Arming, per repository

Read the repository's own `AGENTS.md` first; it wins over this table.

| repository | how to arm |
|---|---|
| nifeos/nife | `helpers/arm.sh <N>`, after `gh pr ready <N>` and once the ready run's lint has passed (nife's lint fails a draft on purpose) |
| nifeos/record | its own merge queue, as its `AGENTS.md` says |
| nifeos/basalt | `gh pr merge <N> --auto --squash` |
| nifeos/agent_workflow | `gh pr merge <N> --auto --merge` |
| a partsfoundry crate | `gh pr merge <N> --auto --merge` |

## Armed

A pull request is armed when its checks are running or green and either it sits in a merge queue
(GraphQL `mergeQueueEntry` is not null) or it is CLEAN with auto-merge set (`autoMergeRequest` is
not null). GitHub clears `autoMergeRequest` when a pull request enters a queue, so a queue entry
alone counts. Armed and CLEAN but not queued for two sweeps in a row is not armed: arm it again.

## The owner line

The first line of every lane's pull request body is
`` **Lane:** `<branch>` · **Owner:** `<owner>` since <UTC time> ``, the time written as
`2026-12-13T18:00Z`. `<owner>` is `<harness>@<host>/<agent>`, or `none` when nobody owns it.

- `<harness>` is `claude-code` or `opencode`.
- `<host>` is the machine's short hostname, lowercased (`hostname -s`).
- `<agent>` is your UUID in this machine's agent ledger (README, "Agent IDs"). Run
  `: lane-owner` in Bash: the rule hook answers with your owner string. Without an answer the hook
  is not wired on this machine; stop and report. It answers under opencode too when opencode runs
  with agent_workflow's configuration (`script/opencode_junior`).
- Where the ledger has no ID for you (the hook wired on Bash alone), `: lane-owner` says so and
  answers with your handle, which is then your `<agent>`: under Claude Code, the agent id of a
  subagent, or `session-<session id>` for a top-level session; under opencode, the session id
  (`ses_...`, `$OPENCODE_SESSION_ID` in its shell).

Rules:

- **Check** before any edit in a worktree: read the line
  (`gh pr view <N> --json body --jq .body | head -1`). Take the lane only when it names `none`,
  names you, or the line is missing its owner part (an older claim). A line that names you by your
  handle while `: lane-owner` gives your UUID is yours: take it again with the UUID. Any other owner
  is live until the maintainer or the shepherd releases it: stop and report the line.
- **Take** the lane: rewrite the line with your owner and the time (`gh pr edit <N> --body-file
  <file>`, the rest of the body unchanged), then record it in the worktree, where git hooks can
  read it: `git config extensions.worktreeConfig true` and
  `git config --worktree lane.owner <owner>`.
- **Hand off**: a lane that ends sets `none` with the time. The shepherd releases a lane the same
  way on a `new-lane` route (`agents/shepherd.md`, "Stalled lanes"), and the maintainer one whose
  owner it knows has ended; the next agent takes it. Nobody writes another agent's id onto the
  line. A pull request parked for the architect or the bench has its owner set to `none`, with the
  time, when it is parked.
- **Juniors** work under the senior's ownership: they read the line, confirm it names the owner
  their brief gives, and never rewrite it or set `lane.owner`. The rule hook lets a
  `junior-engineer` commit under an owner whose UUID is among its ancestors in the ledger, or under
  any owner named by a handle.
- The ownership table's owner column copies the line.

## The watcher

Agents never poll. `script/pr_wait <owner>/<repo>#<N>` polls for them, run in the background, and
exits on the first event. Its header holds the contract: at least 300 seconds between polls, GraphQL
only, `mergeQueueEntry { state }` for the queue, never `gh run watch`, and it changes nothing. Exit 0
prints `merged <target> <sha>`. Exit 2 prints `event <target> <kind> <detail>`, and `<kind>` keys the
table below. Start it again after acting on its event.

## Routing

Read the pull request before acting, because an event can be a moment stale. Each event gets one
action.

| event | action |
|---|---|
| `check-failed`, and the log shows a flake or an infrastructure failure (a lost runner, a network timeout, a rate limit) | re-run the failed jobs once (`gh run rerun <run> --failed`); a second failure on the same check routes as a real one |
| `unarmed` or `auto-merge-off`, and the pull request is ready and green | arm it, by the table above |
| `behind` or `dirty` with a mechanical cause (main to merge in, a CHANGELOG conflict, a pin bump) | a `junior-engineer`, with a short specification in its brief |
| `check-failed` on a real test, proof or design failure; `queue-unmergeable` or `ejected` with a cause in the code | resume the agent the owner line names with SendMessage, or start a `senior-engineer` when nobody owns it |
| a draft | read its hold paragraph (`Held on`, `Blocked-by:`, `## What I need from you`); every item it waits on needs a mover. A reviewed draft is never held for demand: route it to finish and merge |
| an architect fork, a credential, a bench session or a crates.io step | report to the maintainer and park it; never route these to a lane. A bench session runs under `bench-operator` (`agents/bench-operator.md`), with the architect at the desk |
| `closed` | drop the row |
| `merged` | drop the row; the merge cleanup goes to a `junior-engineer` |
| `timeout` | not an event; start the watcher again |

## The ownership table

One open issue in nifeos/agent_workflow, labeled `ownership-table`, holds one row per open pull
request in both organizations, so that nothing depends on a session's memory:

| pull request | owner | mover | since (UTC) |
|---|---|---|---|

The owner column copies the pull request's owner line (above, "The owner line"), `none` included.
The mover is exactly one of: `lane <agent id>`; `queue` (armed, with a watcher on it);
`watcher on <owner>/<repo>#<M>` (a blocker that has its own mover); `parked: architect <link>` (a
decision already brought); `parked: bench <issue>` (a `needs-bench` item). Edit the issue body in
place each time a row changes, from a file kept outside every repository.

## The stalled label

A repository that calls agent_workflow's `stale-pull-requests.yml` (README, "Stale pull requests")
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

1. List every open pull request: `gh search prs --owner nifeos --owner partsfoundry --state open
   --limit 200`.
2. Run `script/stale_lanes` from a checkout of nifeos/agent_workflow. Each pull request it lists
   is routed by its route, the word after `idle <minutes>m`, in the step that gives a mover to
   each row without one, as `agents/shepherd.md` ("Stalled lanes") says, whatever its row says. A
   listing alone never releases an owner line; only a `new-lane` route does, in the turn that
   starts the next agent. A pull request labelled `stalled` ("The stalled label") is read the same
   way; `gh search prs --owner nifeos --owner partsfoundry --state open --label stalled` lists
   them.
3. Add a row for each pull request step 1 found that the table lacks.
4. For each row, check that its mover still holds: the lane is alive, the queue entry exists with
   checks running or green, the blocker has its own mover, the parked item still waits on what it
   names. Check too that its owner is live (`script/owner_state show <owner>`); release an owner
   only on a `new-lane` route (step 2).
5. For each draft, read its hold paragraph and check every item it waits on.
6. Open `weekly-failure` issues in both organizations each need a lane.
7. Any row without a mover gets one in the same turn, by the routing table. A pull request
   `script/stale_lanes` listed is such a row. Nothing waits for the next sweep.
8. Write the table back and report one line: open, armed, with a lane, parked, and what moved.
