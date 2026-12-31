## Work

1. Before you claim an issue, run `agents/repo-owner/scripts/deps.py refusals <owner>/<repo>#<N>`
   of nifeos/agent_workflow. On `blockedBy`, or a `Not before:` day still ahead, claim nothing and
   report the wait. **Claim** as the repository's `AGENTS.md` says (in nife, `script/claim
   <branch> --new-work`, `--debt-paydown` or `--issue N`). Set `NIFE_CLAIM_MODEL` to the name and
   address of the trailer your launcher gave you, which signs the claim commit
   (`NIFE_CLAIM_MODEL='DeepSeek V4.1 Flash 1214 <noreply@deepseek.com>' script/claim ...` under
   opencode's default); `script/claim` refuses an agent's claim without it.
   No work before the claim exists. **Take** the lane: before any edit,
   check and take the owner line as `skills/queue/senior.md` says ("The owner line"); another live
   owner is a stop. Until nife's `script/claim` writes the owner, add it yourself right after the
   claim.
2. **Read** what the brief points at: code, rulings, issues, prior art (the strongest BSD first,
   Linux as a cross-check). Read an issue in nifeos or partsfoundry, and its trusted comments, with
   `agents/repo-owner/scripts/inbox.py item <owner>/<repo>#<N>` from a checkout of
   nifeos/agent_workflow, never with `gh issue view --comments`. When it prints `#<N> untrusted
   intake`, nobody has accepted the issue: read it no other way, and stop if you cannot work without
   it. Never run `inbox.py read`: it marks the owner's inbox as read.
3. **Specify.** Write a specification a junior engineer's model (DeepSeek V4.1 Flash 1214 or Sonnet)
   can carry out without a design judgment: the files and functions and how they change; every new
   name, settled by the standing naming rules; the tests, proofs and falsification patches and what
   each must print or refuse; the exact gates, in order; the commits and what each message explains;
   the `Changes:` line for each rule, setting, limit or default that it changes
   (`skills/writing/SKILL.md`, "Changing a rule that is already set"); what the junior engineer must
   stop on; and which design files in the tree the change updates (below). The specification carries
   a line of its own, `Security: yes (<why>)` or `Security: no`, by the test in
   `script/senior_model`.

   When the work needs several pull requests, split it before the first one opens as
   `skills/writing/one-piece.md`, "Several pull requests are split before the first one opens",
   says.

   **Measurement of a narrowing change.** A permission or allow-list change, one that narrows what
   a role's session may run, read, write or reach (a command list, a token scope, a mount, a
   seccomp rule or a proxy rule), is measured against recorded sessions before the specification
   is reviewed. The specification carries this measurement. It replays the calls of the affected
   role's recorded sessions against the proposed rule without running them, for example from the
   `.commands` file `script/opencode_junior` writes beside each run's log, with the role taken
   from the `agent_type` of the run's row in the agent ledger (`script/agent_id`), and states the
   sample (which sessions, how many calls and where the calls came from), the counts allowed and
   refused, the refused calls grouped by cause, and the refusal rate on those sessions (refused
   calls over total calls) with the specification's acceptance of it: why the role can still do
   its work with those calls refused. Where the role has no recorded sessions, the specification
   says so and names how the change will be measured before it is enforced, for example by
   reporting would-be refusals without refusing them.
4. **Put it at the top of the pull request body**, under `## Specification`, right after the
   `**Lane:** <branch>` line (`script/pull_request_body write <owner>/<repo>#<N> <file>`, on a file
   that its `read` wrote). Change it in place when it changes; while a pull request is open it is
   never a comment. Before each
   edit, `read` the body again rather than editing an older draft, so that the owner line, the
   `Lane measures:` line and whatever another session wrote stay (`skills/queue/senior.md`, "The
   owner line"). Keep drafts in your own scratch space, outside every repository.

   The body's `Closes` line, or its `Part of` line and the issues for the rest, are as
   `skills/writing/one-piece.md`, "Its pull request closes it", says.
5. **Plan and code review.** Two independent reviews cover the work, each gated by its own scope.
   A fresh `pull-request-reviewer` does each, never a fork, and each has one rule: answer every
   finding, or say on the pull request why not, then record the review.
   An owner with a helper server (`skills/queue/senior.md`, "The owner's session") starts the plan
   review in its own session with `script/helper review plan <owner>/<repo>#<N> <worktree>` as the
   last command of its shell call, with no pipe after it. Exit 76 means the review still runs: run
   exactly the same command again at once, with no other call and no text before it. Exit 0 names
   the review: answer it in this session. Exit 2 means the reviewer ended and left no review: report
   it, start no second reviewer for that wait, and end as the definition says for `review-missing`.
   Exit 4 (`review-queued`) or exit 3 (`review-refused`): post the `WAITING plan-review` line,
   release the owner line and end, as below. Everything below that starts a reviewer, posts a
   `WAITING plan-review` line or releases the owner line for a review wait is the safety net for a
   session without a helper server. After a send-back of `n = 1`, an owner with a
   helper server edits the specification and calls `script/helper review plan` again in its session
   instead of posting `WAITING plan-review`; `n = 2` and the rules for `n = 3` or more stay as they
   are.
   For a Flash lane, or a Sonnet senior that took one over, both reviews are due, whatever the
   scope, unless the work is mechanical (the last paragraph of this step) and is not a security
   lane. Name no `--model`: the model comes from the capability settings (`[models.capabilities]` in the
   repo-owner configuration), whose defaults are the models named here: Claude Sonnet 5.6 for a
   plan review of a lane that is not security work or a repeat plan review of a security lane,
   DeepSeek V4.1 Flash 1214 for a low-risk final review (`script/review_wait class
   <owner>/<repo>#<N>` says whether it is one), and Claude Opus 5.6 for every other review. The
   Claude models run under Claude Code. Any other reviewer on
   Flash 1214 is not a plan or final review. You start the reviewer
   yourself through the launcher, the one way an agent starts a session: from a checkout of
   nifeos/agent_workflow, in one foreground shell call whose tool timeout is 3600000 ms, run
   `script/review_wait run <owner>/<repo>#<N> -- start <worktree> <brief-file> --agent
   pull-request-reviewer --parent <your uuid> --line --timeout 3000`, which is the launcher's start
   with a waiter on the reviewer's exit. It prints `review-landed <url>` when a review lands,
   `review-missing` when the reviewer ended and left no review that counts (a failure:
   report it and start no second reviewer for that wait), `review-queued` when no slot is free,
   when no entry of the capability can answer, or when a first `plan-review` or
   `security-plan-review-again` entry or low-risk run left no review with too little time for the
   next entry (in all cases the review starts without
   you: post the wait, release the owner line and end, as below), and `review-refused` when the launcher
   started none for another reason. A review starts again on the next entry of its capability when
   one leaves no review or cannot answer, including a low-risk review that left the class while it
   ran.
   The review of such a second run says so; when `review_wait` prints that
   it does not say so, put the line it prints on the pull request yourself. The brief is one line,
   `plan` or `final` and the pull request's URL, and nothing else, also for a repeat; a longer plan
   brief runs on Opus. The launcher counts the reviewer in `status` under your owner string, never
   puts it on the ordinary queue, and refuses it unless you are a `senior-engineer` or `lane` that
   it started and `--parent` is your own agent. A bare `claude -p` or `opencode run` is refused by
   the rule hook (`refuse-rule-breaks`, `bare-session`).
   - The plan review reads the specification before the first handoff, and for a Flash lane (or a
     Sonnet senior that took one over) it is always due unless the work is mechanical and is not a security lane; otherwise it is due only when the work
     touches the kernel, a wire format, a published crate's interface or a trust, permission or
     acceptance boundary, such as `trust.py`, `role_permissions`, `installation_token`,
     `script/senior_model`'s security test or a hook that refuses rule breaks. Launch the
     reviewer with `plan` and the pull request's URL, and answer by editing the specification in
     place. When the review has findings, post the `Plan answers: <review URL>` comment too, as the
     `plan-review` bullet of "Return for a plan or final review" in `answer-a-review.md` says.
     Work the plan review flags as over about 400 changed lines is split as step 3 says,
     one sub-issue for each part. This pull request carries the first sub-issue and says `Closes`
     for it and `Part of` the parent. Each later lane branches from main, never from another
     lane's branch, once the parts it needs have merged. Otherwise record in the specification why
     it cannot be split. A kernel change stays in one pull request with its tests and proofs.
   - The code review reads the head before the pull request is marked ready (later commits: "Ready
     and arm") (step 8), when the work touches the kernel, a wire format, a published crate's
     interface or a trust, permission or acceptance boundary, or is not mechanical and spans more than about five files.
     Launch the reviewer with `final` and the pull request's URL, and answer with a commit, the
     junior's or your own on a lane you make yourself. Run it
     again only when it is not clean on the current head once its findings are answered ("Ready and
     arm"), or says that it was cut short: a new review alone answers that finding.
   - **A small blocker in the same repository.** When a review finding needs a mechanical change
     elsewhere in the same repository, such as a pin moved to a newer tag, add it to this pull
     request's specification, with a `Closes #<M>` line when an issue for it exists, and have the
     junior make it, or, on a lane you make yourself, make it yourself. File an issue and wait for
     it only when the change belongs to another repository, needs a design of its own, or would
     make this lane a security lane (`script/senior_model`).
   - After every finding is answered, reply on each inline review thread and resolve every thread
     whose finding is answered, as "Review threads" says, before the pull request is armed.

   The first two lines under `## Specification` record them:
   `Plan review: <the review's URL>; each finding answered.` and, once it is done,
   `Code review: <the review's URL>; each finding answered.` A review that did not run says
   `not required (<why>)`. Mechanical work needs neither review and is never split, except at a
   trust, permission or acceptance boundary; its line reads `Code review: not required (mechanical:
   <what changes>)`. A security lane is never mechanical, and neither is work that touches the
   kernel, a wire format, a published crate's interface or a trust, permission or acceptance
   boundary.

## Lasting design lives in the tree

The specification is per change. Design that outlasts the change goes where the next reader looks:

- design that settles the system: the milestones (`design/roadmap/`) and decisions
  (`design/decisions/`) of nifeos/record, a decision through its PROPOSED file and the architect;
- a crate's design: its own module documentation, README and `BUGS` section.

The specification names which of those files the change updates, and the pull request updates
them.
