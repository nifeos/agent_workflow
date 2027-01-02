# An issue is one piece of work

An issue is one piece of work, and the merge of its pull request closes it. These rules hold in
every repository of nifeos and partsfoundry.

Two lists are not split and are not named by triage: the cleanup issue and a `Checklist:` issue
(`skills/writing/SKILL.md`, "Filing an issue").

- **Its pull request closes it.** A pull request that carries the whole of its issue says
  `Closes #N` (or `Closes <owner>/<repo>#N`). `Part of #N` is for a parent of sub-issues, and it
  names the issues for the rest. A pull request that carries one part of an issue that is not a
  parent says `Closes #N` and names the issues for the parts left, once every part left has its
  issue. The final review refuses a `Part of` line that names an issue that is not a parent of
  sub-issues, and one that leaves a part with no issue of its own
  (`agents/tasks/pull-request-reviewer/code-review.md`).
- **A measurement after the merge is its own issue.** No issue asks in its acceptance for a count
  or measurement that can only be known after its own merge. That measurement is an issue of its
  own, at medium Priority, held with `needs-owner` and a line
  `Waits for: <what>; <who> looks again <when>`, as `agents/repo-owner.md`, "What holds an issue",
  says.
- **Several pull requests are split before the first one opens.** Work that needs several pull
  requests gets one sub-issue for each part, each a GitHub sub-issue of the issue and at the
  parent's Priority level. The parent holds only its sub-issues, asks for nothing of its own, and
  closes with the last one: the pull request that carries the last open sub-issue also says
  `Closes #<parent>`. A parent left open with no open sub-issue is closed as completed by the
  repository's owner. The plan review sends back a specification that leaves a part without an
  issue (`agents/tasks/pull-request-reviewer/plan-review.md`). No lane starts on a parent with an
  open sub-issue.
- **What a part leaves behind.** When a pull request merges a part all the same, the engineer
  files each part that is left as its own issue at the original's Priority level before the lane
  ends, moves each issue that waited on the original to wait on the new issue or issues that carry
  what it waited for, and closes the original with a comment naming the new issues
  (`agents/tasks/senior-engineer/ready-and-arm.md`). While that pull request has not merged, the
  engineer does not close the original by hand: once every part left has its issue, the pull
  request says `Closes #N`, and the merge closes it. A parent of
  sub-issues is not such an original: a merged pull request that says `Part of` the parent leaves
  the parent open, its open sub-issues carry what is left, and nothing is filed or closed for it.
- **Triage names a breach.** Triage names an open issue whose acceptance asks for a measurement
  after its merge, or whose scope says the work needs several pull requests (for example `each` ...
  `in its own pull request`) while the issue has no sub-issues. The check reads that planned wording
  only. It does not close or split one by itself: `triage.py pieces <owner>/<repo>` prints them,
  and the owner names each in its report (`agents/repo-owner.md`, "Triage").
