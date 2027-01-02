## Answer a stop

An owner with a helper server (`skills/queue/senior.md`, "The owner's session") gets a junior's stop
from its `script/helper junior` or `fix` call, whose exit status and printed report carry the
outcome line, and answers it in its own session: it edits the specification in place, then calls
`script/helper fix <owner>/<repo>#<N> <worktree> <message-file>` (or `script/helper junior` with a
fresh brief after a token ceiling or two failures, as below), and posts `Junior stop: <cause>` on
the pull request as below. The brief, `continue` and `--detach` below are the safety net for a
session without a helper server.

A brief whose first line, after any `Agent:` line, is `junior <session> stopped ...`, `junior
<session> failed ...` or `junior <session> refused ...` wakes you for one answer. Your context is
the brief, the specification and the worktree. Never read the junior's log or its session. Post a
comment on the pull request, `Junior stop: <cause>`, so that the final senior counts it in the
`Lane measures:` line.

Read the session line first. When it says `stopped by`, none of the bullets below applies: the
run's parent ended it on purpose. Never continue or replace the run. Post who stopped it as an ask
(`skills/writing/SKILL.md`, "Asking for a ruling") that says what is left, release the owner line
(`none`, with the time) and end reporting it.

When `<cache>/agent_workflow/opencode/sessions/<session>.warn` exists, never continue the session;
hand what is left to a freshly minted junior, as for `exit stopped: token ceiling`.

- **Stopped.** When the specification, a ruling or a standing rule settles the stop, edit the
  specification in place. Write the answer as a message file. Take the lane for the junior's owner
  string. Run `continue ... --detach`, as step 5 of "Return" says, and end your turn with `WAITING
  junior`. When nothing settles it, the stop is the lane's (below, "Stop").
- **Failed** (a timeout, an error, a dead launcher, or no outcome line). Read the exit and `error`
  lines. For `exit launcher gone`, first confirm that no opencode still runs on that session (`ps -A
  -o pid=,command= | grep <session>`); one that does is a stop. For `exit stopped: token ceiling`,
  never continue the session, which the launcher refuses: hand what is left to a freshly minted
  junior as step 6 of "Work" says, with a brief that says what the branch already holds. A second
  such end in one lane is a stop: the work is too large for one session, so put how to split it as
  an ask. For `exit stopped: no event`, never continue the session; hand what is left to a freshly
  minted junior as step 6 of "Work" says, with a brief that says what the branch already holds (the
  whole brief when it holds nothing of the junior's). Otherwise continue the same session once,
  detached, with a message that says what is left.
  A second failure on one item goes to a fresh DeepSeek junior, supervised (step 6).
- **Refused** (the provider refused the junior's first request). The junior did nothing, so the
  branch is as the handoff left it. Do as for **Failed**; the message says to carry out the whole
  brief.
