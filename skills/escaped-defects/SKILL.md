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

A `high` or `medium` escaped defect gets its own issue. A `low` one is a small finding
(`skills/writing/SKILL.md`, "Filing an issue"): it is fixed in the open pull request that already
changes its file, or it is one line on the repository's cleanup issue. A `low` one that blocks other
work or that a person asked for still gets its own issue.

In nifeos/agent_workflow and partsfoundry/crate-workflows, a `high` or `medium` one gets its own
issue only when it also shows the harm, and the issue says how (`skills/writing/SKILL.md`, "The
stopping rules"). One that does not is handled as a `low` one is, here and below, and keeps its
true severity in its Severity field. The owner may leave it unfixed under stopping rule 3. The
label and the fields stay on an issue closed that way, so it is still counted.

The issue for an escaped defect, in the repository that owns the code, is filed with the
escaped-defect issue form of nifeos/agent_workflow at its default branch
(`.github/ISSUE_TEMPLATE/escaped-defect.yml`), in whatever repository the issue is filed, whatever
form that repository holds; the body is that form's `### <label>` sections, in order. The form
carries the `escaped-defect` label, the Severity dropdown, the Origin field (which names the pull
request that brought the defect in, or says `unknown` with the reason), the Should have caught
dropdown and the Work form's fields. The label applies only on GitHub's new-issue page: from a
command line, file with `gh issue create --label escaped-defect --body-file <file>`. When the
repository has no such label, create it first with
`agents/repo-owner/scripts/palette.py create <owner>/<repo> escaped-defect`.

An issue filed through the API skips the form. The repository owner runs `triage.py escaped
<owner>/<repo>` in the triage step of every turn; it reports each open issue with the label
`escaped-defect` created on or after 2026-12-31 that lacks Severity, Origin or Should have caught.
For an `outside author, comment, do not edit` line, the owner does not edit the body; it comments
the exact text, as "Who files, and who completes" says of a lane. It posts no second comment on
either line: when a trusted comment already gives the text, or already says that the owner cannot
fill the field, it leaves the line.

The form asks no Priority. In the same step, set the issue's native `Priority` field with
`triage.py set-priority <owner>/<repo> <N> --priority <word> --reason "filed as an escaped defect"`:
`urgent` for Severity `high`, else the Severity.

A line on the cleanup issue carries Severity and Origin at its end, in this line form, and the
cleanup issue does not carry the label:

```markdown
- [ ] `<path>`: <what is wrong>; <the change>. Agent ID: <uuid>. Severity: <level>. Origin: <owner>/<repo>#<N> (merge <sha7>); senior: <model>
```

One fixed in an open pull request is named in that pull request's body, with the same Severity and
Origin lines. So is one that a pull request records in a `BUGS` section and leaves unfixed, when it
has no issue.

A count by the label therefore finds each defect that has its own issue, open or closed. These two
searches give candidates for the rest, not a count:

```sh
gh search issues --limit 1000 --owner nifeos --owner partsfoundry --match comments Severity Origin
gh search prs --limit 1000 --owner nifeos --owner partsfoundry --match body Severity Origin
```

Read each result, and count a defect once, only when it has the two lines in the form
above and no labelled issue of its own. A line moved to the next cleanup issue is still one defect.

Severity gives an escaped defect its first level when the native `Priority` field is unset: `urgent`
for `high`, else the Severity. A level set later, by a person or by `set-priority`, is kept and not
raised again.

A trusted `main-red` label (`nifeos-agents[bot]` included) makes any issue `urgent`, and nothing lowers it while it stands.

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
   lane that two reviews of one kind rejected moves to a stronger engineer that makes its own empty `claim:`
   commit with its trailer:
   `gh pr view <N> -R <owner>/<repo> --json commits --jq '[.commits[] | select(.messageHeadline | test("^[Cc]laim[: ]"))] | last | .messageHeadline, .messageBody'`,
   and read the commit whose headline begins `Claim ` or `claim:`. Write the model as the trailer
   names it, such as `Claude Opus 5.6`. A pull request with no claim commit, a person's or a
   bot's, is `senior: none`. A claim commit whose trailer names no model (`Claude Code` alone, or
   no trailer) is `senior: unknown`; the architect may fill it in from the private trial log. A
   lane a junior claimed for mechanical work names that junior's model.

When the bug lies in how two pull requests meet, name the later one: its review was the one that
could have seen both. When the bug came in with no pull request, put
`<owner>/<repo>@<sha7> (no pull request); senior: none` in the Origin field. When blame cannot
settle the pull request, put `unknown (<why, in one clause>)` in the Origin field.

Should have caught is the earliest step that had in front of it what it needed to see the
defect; `STEPS` in `script/agent_id` names the steps and says what each does. When Origin is
`unknown`, judge it from the defect alone.

## Who files, and who completes

- Whoever finds the bug files it, as "The issue" says, with the escaped-defect form and its label,
  in the repository that owns the code.
- A junior engineer files nothing: it names the bug in its report, with the file, the line and the
  evidence, and its senior engineer files it.
- A pull request reviewer files nothing: its finding marks the defect pre-existing and proposes the
  Severity, Origin and Should have caught for the form, and the senior engineer who launched it
  files it.
- A lane that fixes an escaped defect that has its own issue reads the issue first. When the label,
  the Severity field, the Origin field or the Should have caught field is missing, or the Origin
  value is not in the shape the form's Origin placeholder and "Finding the origin" give, it adds it
  or rewrites it before its first commit: the label with
  `gh issue edit <N> --add-label escaped-defect`, the fields by editing the body from
  `gh issue view <N> --json body --jq .body`. A fix of a `high` or `medium` defect with no issue
  opens one first. The fix's pull request body says `Fixes <owner>/<repo>#<N>`. Should have caught
  is required only of an issue created on or after 2026-12-31.
- A lane that fixes a `low` one with no issue of its own, from the cleanup issue or in its open
  pull request, writes its Severity and Origin lines in its pull request body, and completes them
  there when the cleanup line lacks one. It opens no issue for it and does not label the cleanup
  issue.
- The exception is an accepted issue whose author is outside `[trust]`
  (`agents/repo-owner/config.toml`), one for which
  `agents/repo-owner/scripts/trust.py check <owner>/<repo>#<N>` prints `accepted` and not
  `trusted author`. The lane never edits its body, because any body edit voids the acceptance. It
  still adds a missing `escaped-defect` label, which is not a body edit. It comments on the issue
  with the exact text for the form's Severity, Origin and Should have caught fields, asks a member
  to add them or rewrite the wrong one and then reapply the accepted label, and goes on with the
  fix without waiting.
- A lane that fixes a failure of the fleet itself, in nifeos/agent_workflow, adds the scenario that
  would have caught it to `script/rehearsal`, and shows that the scenario fails without the fix.
  When the rehearsal cannot show it, the pull request body says why and proposes the check that the
  canary (README, "The canary") would need. This holds for a defect with an issue of its own and
  for one without.

## Security findings

A bug that breaks a trust boundary or is otherwise a vulnerability is never filed with the
escaped-defect form, labeled or not. It goes through the repository's private security advisory, and
its Severity and Origin go in the advisory's text. The maintainers count escaped defects from the
advisories as well as from the label.

Every open security advisory in draft or triage and every open code scanning, Dependabot or secret
scanning alert is a finding. One rule holds for every finding, our own as well as one that somebody
else reports: it is private until its fix has merged. No public branch, issue, pull request or
ledger line speaks of it before that, and this holds for code scanning and Dependabot alerts too.
A finding still gets a level, an order and an agent: the report itself is the item in the queue, not
a copy of it. An advisory in nifeos/nife is a held finding until it is published or closed
(nifeos/record milestone 1003, "Disclosure"); its fix lane follows nifeos/nife's developer-lane
skill, "A fix lane for a held finding", and nifeos/nife keeps its own route. In a public repository
outside nifeos/nife, a report is fixed in the private copy GitHub gives its advisory (its temporary
private fork): the plan, the branch, the code and the reviews stay there until the fix has merged. A
code scanning or Dependabot alert has no advisory of its own. Before any work on one, open a draft
advisory in its repository that links the alert, and work it in that advisory's private copy (in
nifeos/nife, by the developer-lane skill). The draft and the alert are one report: start one lane
for the two. If the draft cannot be opened, push nothing, and stop and report what was refused.
Ordinary engineers and reviewers do the work, as for any other security work; no principal is
involved. GitHub runs no checks in that copy, so the engineer runs every check that the repository
requires on its own machine, on the exact commit that merges, and records the commands and exits
there. After the merge, check `main` at once; a red `main` is urgent as always. Until
nifeos/agent_workflow#1037 has merged, the launcher refuses an engineer in that copy: start no other
lane for the report, push nothing public, and report the refusal without the text of the report.
After it has merged, the first report worked this way is one of low severity, which shows whether
the fleet's access reaches the copy (create, push, pull request, merge); if it does not, stop and
report what was refused. The pull request of #1037 removes these two sentences or says that the
trial has passed.
When the fix has merged, check it on `main` and close
the report; a false alarm is dismissed with its reason.

A secret scanning alert gets no public issue. It goes to calef at once, because the key must be
revoked first.

`agents/repo-owner/scripts/security_findings.py` reads every repository of the configured
organizations for these reports and alerts. It names each repository where a source is off or
cannot be read, and never counts that as none. Its output names no detail of a finding beyond its
number, repository, severity and link. A pass runs it at most once an hour, hands each report that
is the item in the queue and each report ready to close to the repository's owner seat, and writes
a secret scanning alert to calef at once. `script/orchestrator status` prints how many findings are
open and the age of the oldest.
