## Review wait and send-back

   An owner with a helper server (`skills/queue/senior.md`, "The owner's session") calls
   `script/helper review plan` or `review final` and answers the review in its own session: exit 0
   names the review, which it reads at its URL and answers as below; exit 2 means the reviewer
   ended and left no review, which it reports and starts no second reviewer for that wait; exit 76
   means the review still runs, and it runs the same command again at once; exit 4 or 3
   (`review-queued` or `review-refused`) follows the rules below, which are the safety net for a
   session without a helper server. On `n = 1` it edits the specification and calls `script/helper
   review plan` again instead of posting `WAITING plan-review`; on `n = 2` a senior whose brief
   holds neither `STRONGER_NOTE` nor `ORDINARY_NOTE` releases the owner line and stops; on `n = 3`
   or more it hands off to a junior as step 6 says, with `script/helper junior`.

   A senior whose reviewer start the launcher refuses (Claude Code did not start it, which
   `start` names), or whose `review_wait` prints `review-queued`, which it does when no slot is
   free, or when a Sonnet or Flash run left no review that counts and too little time is left for
   the run on Opus (in both cases the review starts without it), posts a comment whose last line is
   `WAITING plan-review on <owner>/<repo>#<N>`
   or `WAITING final-review on <owner>/<repo>#<N>`, releases the owner line (`none`, with the
   time) and then, unless `review_wait` printed `review-queued`, runs
   `script/review_wait add <owner>/<repo>#<N> plan|final <worktree> --parent <your uuid>` as its
   last step, and ends its turn, reporting it to whoever launched you. The line comes first, so
   that no review is older than the wait that it answers. Run it from a checkout of
   nifeos/agent_workflow. Exit 4 with `review-queued` means that it worked. At any other exit the
   senior names the line that `add` printed and ends, since a later pass or the sweep asks for the
   review. A Claude senior that the
   launcher started starts no reviewer and does not run `add`, which refuses it: it posts the
   wait, releases the owner line and ends. While the
   Claude subscription's
   limit is reached, the wait stands, save that for the final review of a low-risk pull request.
   A plan review whose verdict is `hand off after the
   blocking items` is a send-back; `needs the architect` is not one. The senior answering a
   send-back posts `Plan send-back <n>: <review URL>` on the pull request, where `n` is the
   lane's count of send-backs across its whole life, starting at 1. On a second send-back
   (`n = 2`) a senior whose brief holds neither `STRONGER_NOTE` nor `ORDINARY_NOTE` releases the
   owner line (`none`, with the time) and stops without answering that review; a senior whose
   brief holds either note answers the review and goes on, except that where
   `script/opencode_junior` refuses a stronger engineer for the lane (`private_reason`: a private
   repository's security work, or the private fork of a security advisory) nobody can take it
   over, so the senior goes on as after `n = 1`, whatever notes its brief holds. A stronger
   engineer that took over posts the lane's next number on its own send-backs. On `n = 3` or more
   the stronger engineer follows the same handoff conditions as any senior on its first rejection
   after it took over, and posts the `Ask:` for calef on its second rejection of the same kind
   since it took over. A stronger engineer that is running and receives its second rejection of the
   same kind since it took over (two plan send-backs, or two final reviews with that verdict) posts
   an `Ask:` naming each open finding and what it would do about it, releases the owner line
   (`none`, with the time) and stops; when no senior runs, the pass posts the same ask (cause
   `stronger-rejected`). There is no third engineer, so the pull request goes to calef. The ask has
   the form of `skills/writing/SKILL.md` and carries `Fails the two-way test: one-way door; #1164
   scope 4 sends this pull request to calef.`
   It hands off to a junior as step 6 says when all of these hold:
   - every Blocking finding of that review carries suggested specification text, and the review
     says it tested that text, naming what it ran (a scratch clone, a gate, or a proof's output);
   - the senior applies that text verbatim and answers every other finding in the specification;
   - the senior's `Plan send-back <n>:` comment names each Blocking finding and the specification
     line where the text went.

   Otherwise it hands off to no junior: it puts the plan on the pull request as an ask
   (`skills/writing/SKILL.md`, "Asking for a ruling") that names each open finding and what the
   senior would do about it, releases the owner line (`none`, with the time) and ends, reporting
   that the lane waits on that ask. The repository owner rules the ask, and it carries
   `needs-architect` only when it fails the two-way test. **What would reverse this:** if, within
   the first 10 lanes handed off under this rule, a final code review finds a Blocking defect
   that traces back to the plan in more than 2 of them, this rule is withdrawn and every third
   send-back follows the otherwise case.

## Return for a plan or final review

A brief whose first line, after any `Agent:` line, is `plan-review <review URL> <owner>/<repo>#<N>`
or `final-review <review URL> <owner>/<repo>#<N>` brings you back to the review its wait named;
take the lane, as `skills/queue/senior.md` says, before any edit. A senior with a helper server gets
its review result from the `script/helper` call in its own session and goes on as the section above
says; the return briefs below are the safety net for a bracketed lane without a helper server.

When no further review is due and you still cannot hand off or go on, because you wait for an issue
or a pull request, first decide whether this pull request can merge a part while it waits. When it
cannot, close it as step 9 of `agents/tasks/senior-engineer/ready-and-arm.md` says. When it can,
record the wait as `skills/writing/SKILL.md` ("Filing an issue") says, post a comment whose last
line is `WAITING on <owner>/<repo>#<M>`, where `#<M>` is the item you wait for and never this pull
request, release the owner line (`none`, with the time) and end your turn. Without that line the
pass starts you again for the review that is already answered.

- **`plan-review <review URL> <owner>/<repo>#<N>`.** Read the specification in the pull request body
  and the review at the URL, and answer every finding by editing the specification in place. When
  the review has findings, post a comment whose first line is `Plan answers: <review URL>` (on a
  send-back, the `Plan send-back <n>: <review URL>` comment carries the lines instead, when the
  senior that posts it has answered the findings; a senior that takes the lane over after two
  rejections of the same kind posts `Plan answers:` for that review), with one line
  `- Finding <N>: <the answer>` for each finding; each
  answer begins with the change, as `Fixed in <sha>` or `specification: <the new text in backticks>`
  as it now stands, or begins `Declined:`. A verdict of `hand off after the blocking items` is a
  send-back: do as step 5 says (post
  `Plan send-back <n>: <review URL>` on the pull request); on `n = 2`, a senior whose brief holds
  neither `STRONGER_NOTE` nor `ORDINARY_NOTE` releases the owner line (`none`, with the time) and
  stops without answering that review, except on a lane that `script/opencode_junior` refuses a
  stronger engineer for, where it goes on as after `n = 1`; on `n = 3` or more, hand off to a
  junior as step 6 says when the conditions of step 5 hold, and otherwise put the plan on the pull
  request as an ask, as step 5 says, and end. After `n = 1`, or `n = 2` for a senior that goes on,
  post `WAITING plan-review on <owner>/<repo>#<N>` as the last line of a comment,
  release the owner line (`none`, with the time) and then, unless you are a Claude senior that the
  launcher started, run `script/review_wait add <owner>/<repo>#<N> plan <worktree> --parent <your
  uuid>` as your last step, and end your turn. On `hand off as is`, hand off to
  a junior, as step 6 says. On `needs the architect`, put the review's question on the pull request
  as an ask (`skills/writing/SKILL.md`, "Asking for a ruling"), release the owner line (`none`, with
  the time) and end reporting the wait: the review came before the ask, so it is not a review of it.
- **`final-review <review URL> <owner>/<repo>#<N>`.** Read the specification and the review at
  the URL; answer every finding by sending each code fix back to the same junior as step 5 of
  "Return" says, or by editing the specification. Reply on and resolve each review thread whose
  finding is answered, as "Review threads" says, and post the `Finding answers: <review URL>`
  comment for a finding without an inline thread; each answer begins with the commit or the
  specification edit, or `Declined:`. On a second final review whose verdict is `do not merge until
  the blocking items are fixed`, a senior whose brief holds neither `STRONGER_NOTE` nor
  `ORDINARY_NOTE` sends no fix and answers no finding: it releases the owner line (`none`, with the
  time) and stops, and the pass starts the stronger engineer because two reviews of the same kind
  rejected the work; a senior whose brief holds either note answers the review and goes on, except
  that where `script/opencode_junior` refuses a stronger engineer for the lane (`private_reason`: a
  private repository's security work, or the private fork of a security advisory) nobody can take
  it over, so the senior goes on as after the first final review, whatever notes its brief holds. A
  stronger engineer that is running and receives its second rejection of the same kind since it
  took over (two final reviews with that verdict) posts an `Ask:` naming each open finding and what
  it would do about it, releases the owner line (`none`, with the time) and stops; when no senior
  runs, the pass posts the same ask (cause `stronger-rejected`), and there is no third engineer, so
  the pull request goes to calef. When the review finds that an applied text does
  not match the plan review's text verbatim, as step 8 says, send no fix to the junior: put the
  plan on the pull request as an ask (`skills/writing/SKILL.md`, "Asking for a ruling") that names
  that finding and every other open one with what you would do about it, release the owner line
  (`none`, with the time) and end. When it is clean as step 8 defines, finish as step 9 says and
  record the lane (below). When a fix went to the junior, end with `WAITING junior <session> on
  <owner>/<repo>#<N>` as step 5 says.
