---
name: escaped-defects
description: >-
  How a bug found in merged code is filed and traced in the nifeos and partsfoundry
  organizations: the escaped-defect issue form, the one rubric every reporter uses, the Origin
  field that names the pull request that introduced the bug and that lane's senior model, the
  fix lane that completes it, and the private advisory a security finding keeps. Load before
  filing or fixing a bug in code that has already merged, and before reporting one found in
  review.
---

# Escaped defects

An escaped defect is a bug found in code that has already merged to a repository's default
branch. Each one is traced to the pull request that let it through, so that the rate at which lanes
let bugs escape can be counted for every kind of lane and every model. This holds in every nifeos
and partsfoundry repository.

## What counts

- A bug: the code does what its documentation, its specification or a standard it implements says
  it must not, or fails to do what they say it does.
- In merged code: on the default branch, released or not.
- Not an escaped defect: a finding on an open pull request's own diff; a limitation that the code's
  `BUGS` section or documentation stated when it merged; a feature not yet built; a runner or
  service outage with no cause in the code.

## The issue

The issue for an escaped defect, in the repository that owns the code, is filed with the
repository's escaped-defect issue form (`.github/ISSUE_TEMPLATE/escaped-defect.yml`); the body
is that form's `### <label>` sections, in order. The form carries the `escaped-defect` label,
the Severity dropdown, the Origin field and the Work form's fields. When the repository that
owns the issue has no such form, read it from nifeos/agent_workflow's
`.github/ISSUE_TEMPLATE/` and write its sections the same way. The label applies only on
GitHub's new-issue page: from a command line, file with
`gh issue create --label escaped-defect --body-file <file>`. When the repository has no such
label, create it first with `gh label create escaped-defect`.

Severity sets the floor for Priority: an escaped defect with no Priority takes its Priority from
its Severity, and a stated Priority may be higher but not lower.

## Severity

One rubric for every reporter. When two levels fit, take the higher.

- **high**: it loses or corrupts data; breaks a trust boundary or isolation; crashes or hangs the
  kernel, a service, or a published crate's caller in ordinary use; or lets a test, proof or gate
  pass on code that carries a high defect of the kind that check exists to catch.
- **medium**: a wrong result or a failure that has a workaround or needs uncommon input; an error
  where the call should succeed; a gate that passes on code it should refuse, where what it misses
  is not high, or that fails on correct code; a script or an instruction that leads a lane into
  wrong work.
- **low**: no wrong result: a misleading message or document, a missing check that no caller
  reaches today, or a loss of speed with no effect on correctness.

A serious defect, in the senior-model trial (nifeos/agent_workflow#168), is a `high` one.

## Finding the origin

1. Find the lines that carry the bug, at the commit where it was found. For a missing check, take
   the lines where the check belongs.
2. `git blame -w -C -L <first>,<last> <commit> -- <file>` names the commit that wrote them. Read it
   (`git show <sha>`) and confirm that it brought the wrong behavior in. A commit that only moved
   or reformatted the lines is not the origin: blame again from its parent,
   `git blame -w -C -L <first>,<last> <sha>^ -- <file>`.
3. The pull request that carried that commit:
   `gh api repos/<owner>/<repo>/commits/<sha>/pulls --jq '.[].number'`. Its merge commit:
   `gh pr view <N> -R <owner>/<repo> --json mergeCommit --jq .mergeCommit.oid`.
4. The senior model: the model that the `Co-Authored-By:` trailer of the pull request's claim
   commit names. When a lane has several claim commits, read the **last** one, because a Flash
   lane whose plan is sent back twice moves to a Sonnet senior that makes its own empty `claim:`
   commit with its trailer:
   `gh pr view <N> -R <owner>/<repo> --json commits --jq '[.commits[] | select(.messageHeadline | test("^[Cc]laim[: ]"))] | last | .messageHeadline, .messageBody'`,
   and read the commit whose headline begins `Claim ` or `claim:`. Write the model as the trailer
   names it, such as `Claude Opus 5.6`. A pull request with no claim commit, a person's or a
   bot's, is `senior: none`. A claim commit whose trailer names no model (`Claude Code` alone, or
   no trailer) is `senior: unknown`; the maintainer may fill it in from the private trial log. A
   lane a junior claimed for mechanical work names that junior's model.

When the bug lies in how two pull requests meet, name the later one: its review was the one that
could have seen both. When the bug came in with no pull request, put
`<owner>/<repo>@<sha7> (no pull request); senior: none` in the Origin field. When blame cannot
settle it, put `unknown (<why, in one clause>)` in the Origin field.

## Who files, and who completes

- Whoever finds the bug files the issue, with the escaped-defect form and its label, in the
  repository that owns the code.
- A junior engineer files nothing: it names the bug in its report, with the file, the line and
  the evidence, and its senior engineer files it.
- A pull request reviewer files nothing: its finding marks the defect pre-existing and proposes
  the Severity and Origin for the form, and the senior engineer who launched it files it.
- A lane that fixes an escaped defect reads the issue first. When the label, the Severity field
  or the Origin field is missing, or its value is not in the shape the form's Origin placeholder
  and "Finding the origin" give, it adds it or rewrites it before its first commit: the label
  with `gh issue edit <N> --add-label escaped-defect`, the fields by editing the body from
  `gh issue view <N> --json body --jq .body`. A fix with no issue opens one first. The fix's
  pull request body says `Fixes <owner>/<repo>#<N>`.

## Security findings

A bug that breaks a trust boundary or is otherwise a vulnerability is never filed as a public
issue, labeled or not. It goes through the repository's private security advisory, and its Severity
and Origin go in the advisory's text. The maintainers count escaped defects
from the advisories as well as from the label.
