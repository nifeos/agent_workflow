7. **Review**, in a supervised lane and on a return, the diff (`git log -p <base>..HEAD`), not the
   summary, and every gate's exit code.
   Send fixes back with `script/opencode_junior continue`.
   With a helper server the junior's result is a `script/helper junior` or `fix` call in this
   session: judge it here as "Return" says, and send a fix with `script/helper fix
   <owner>/<repo>#<N> <worktree> <message-file>` instead of `continue` (exit 76: run the same
   command again at once). The "Return" brief, `continue` and `hand-off` below are the safety net
   for a bracketed lane without a helper server.
   Answer a junior's stop when the specification, a ruling or a standing rule settles it, and edit
   the specification in place when the answer changes it.
8. **Final review.** Before you start it on a pull request that carries a crate labeler's
   `needs-architect`, compare each finding that the labeler printed with the rulings that the pull
   request or its issue links, as `agents/repo-owner.md`, "Rulings that name the change", says. Link
   in the body each ruling that names one, and leave the label on. For a Flash lane, or a Sonnet
   stronger engineer that took one over, unless step 5 makes the work mechanical, a `pull-request-reviewer`
   on the model that step 5 gives reads the head before the pull request is marked ready (later
   commits:
   "Ready and arm"); start it through the launcher as step 5 says, and post the final-review wait
   there when the launcher refuses. Otherwise run the code review when step 5's scope calls for it.
   An owner with a helper server starts the final review with `script/helper review final
   <owner>/<repo>#<N> <worktree>` in this session as step 5 says of the plan review, answers its
   findings here, and sends a fix with `script/helper fix` and another `script/helper review final`
   when one is needed.
   The final code review of a lane handed off under the rule in step 5 for `n = 3` or more checks
   that each applied text matches the review's text verbatim. A mismatch is a Blocking finding, and
   the lane goes to an ask, as the otherwise case in step 5 says, instead of to a junior fix. A
   final review is clean when every finding is answered on the pull request and no Blocking finding
   is left open. One whose `state` on GitHub is `CHANGES_REQUESTED` is never clean: when its Blocking
   findings are answered, ask for another final review, also when no commit was needed, since only a
   later review takes the request back. When a final review has only nits, make no commit for them:
   fix one that is in the pull request body, and give each of the others one line on the cleanup
   issue or in the answer.
   When another finding needs a commit, the nits may go in it.
   A review that was posted as a comment because an unsubmitted review stopped it does not count.
   Answer its findings, and ask for no other final review until the unsubmitted review is gone. Post
   an ask (`skills/writing/SKILL.md`, "Asking for a ruling") that names the review's login and asks
   for the review to be submitted or deleted, with this line, copied in one piece:

   ```
   Fails the two-way test: security and trust; only the person who uses that login can say whether the review is theirs
   ```

   Then release the owner line (`none`, with the time) and end with no `WAITING` line. The senior
   that returns after the ruling asks for the final review.

## Return

A brief whose first line, after any `Agent:` line, is `junior <session> done <owner>/<repo>#<N>`
brings you back to a bracketed lane as its returning senior. A senior with a helper server gets its
review result from the `script/helper` call in its own session and goes on as step 5 or step 8
says; the return briefs below are the safety net for a bracketed lane without a helper server. Your
context is the brief, the
specification in the pull request body and the worktree. Never read the junior's log or its
session: the brief carries everything the junior said.

1. Take the lane, as `skills/queue/senior.md` says. The agent that launched you has released the
   junior's owner.
2. Read the specification, then the diff the brief names (`git -C <worktree> log -p
   <base>..<head>`). Judge the diff against the specification, item by item.
3. Read the commands file the brief's summary names. Each gate the specification names must appear
   there with exit 0, after the last commit it covers, alone on its line. Run a gate that is
   missing or red there yourself, in the worktree.
4. Confirm that the remote head is the head the brief names (`git ls-remote`), and read the head's
   checks.
5. Send each fix back to the same junior. Write the fix as a message file. Take the lane again for
   the junior's owner string (the brief's `Junior:` line), with both writes of step 6. Run
   `script/opencode_junior continue <worktree> <session> <message-file> --detach`, adding `--model`
   with the `vercel` model of the junior's own snapshot when the junior began on `openrouter`, post
   a comment whose last line is `WAITING junior <session> on <owner>/<repo>#<N>` and end with it.
   Code review answers go back the same way. When `script/opencode_junior` started you, or started
   the session whose `subagent` call you are, run `script/opencode_junior hand-off <worktree>
   <message-file> --session <session> --pull-request <owner>/<repo>#<N>` in place of `continue`, and
   post and end with the `WAITING junior-start` line it prints, as step 6 of "Work" says. `hand-off`
   takes no `--model`, so when the junior began on `openrouter`, mint a new one and hand off what is
   left. This holds wherever this definition says `continue ... --detach`. When `continue` or
   `hand-off` refuses the session because it is over the token ceiling, mint a new junior and hand
   off the fix to it. When `<cache>/agent_workflow/opencode/sessions/<session>.warn` exists, never
   `continue` or `hand-off` the session; mint a new junior and hand the fix to it.
6. With nothing to send back, continue at step 8; record the lane (below) only when step 9
   finishes in the same turn.
