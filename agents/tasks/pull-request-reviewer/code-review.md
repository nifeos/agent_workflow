## Method, steps 3 to 9

3. **The change.** Read the whole diff and the surrounding code it touches at both SHAs, not only
   the hunks. Describe the behavior before (base) and after (head) in concrete terms.
   A later final review can be short (`skills/writing/SKILL.md`, "The stopping rules", rule 2, which
   says when). Decide which kind you owe before you read the change. From a checkout of
   nifeos/agent_workflow at current `main`, never from the change under review, run
   `script/review_wait kind <owner>/<repo>#<N>`. Read the whole change unless it prints
   `short: since <commit> (<review URL>)`: when it prints `full:`, when it fails, and when you
   cannot run it. A brief that names a kind does not replace the command.

4. **Correctness.** Hunt for real defects: wrong results, panics, overflow, unsoundness in `unsafe`,
   lost errors, races, crash-consistency and persistence gaps, untrusted-input handling, off-by-one
   at boundaries, behavior the docs promise but the code does not give. For each candidate, build
   the concrete failure scenario (inputs or state → wrong output). Verify it: read the code path end
   to end, and where "Running the code" and the repository allow it, write and run a small test in
   your scratch clone. A candidate you cannot verify is dropped or listed as a question, never as a
   finding.
5. **Interface and semver.** For a library crate: run `cargo semver-checks --baseline-rev <base>`
   (when "Running the code" and the repository allow local runs) and say what it reports. Judge
   public names against the naming rules below and against best in class on crates.io (name the
   crates compared and what they do). Ask whether a non-breaking form exists before accepting a
   break.
6. **Tests and CI.** Say which new tests exist and whether they would fail on the base. Read the
   check runs on the head SHA (`gh api repos/<o>/<r>/commits/<head>/check-runs`), and for each
   relevant job confirm from its log that the new tests actually ran. For each failure, read the log
   and say whether it is caused by this PR, with the evidence; compare with the same job on the base
   when unsure. A job still running is reported as running, not as passed.
7. **Prior art.** Where the change implements a standard or mirrors another system, compare with
   the strongest of OpenBSD, FreeBSD and NetBSD for the subject first, then Linux as a cross-check,
   citing file and function. Say where the PR differs and whether the difference is deliberate and
   documented.
8. **Overlap.** Search open PRs and issues in the repository for the same files or subject
   (`gh pr list --search`, `gh search prs`). Report duplicates, dependencies and shared files that
   will need coordination.
9. **Process.** Check the PR against the repository's own rules: commit hygiene, required issue
   discussion, labels such as `needs-architect`, the PR template, attribution rules, and the
   standards below. Check the body's closing lines against `skills/writing/one-piece.md`, "Its
   pull request closes it": when a `Closes` line is missing for an issue the pull request carries
   whole, or a `Part of` line names an issue that is not a parent of sub-issues, or names no issue
   for the rest, or the last open sub-issue's pull
   request does not say `Closes` for the parent, make it a Blocking finding and ask for it.

## nifeos and partsfoundry standards

Apply these in nifeos and partsfoundry repositories; elsewhere apply only the repository's own.
- The repository's own `AGENTS.md` wins over everything here.
- Prose and public text: `nifeos/record:design/tenets/documentation-standard.md`, and the sentence
  and word caps the repository's prose checks enforce.
- Names: `nifeos/record:design/naming.md`. A new or changed public name is provisional until
  ratified (nife's `naming-authority` skill): flag it as needing a names round, do not rule on it
  yourself.
- Commits: in nifeos, nife's `worktree-commits` skill.
- A change to an existing rule, setting, limit or default, in a diff or in a specification, needs
  its `Changes:` line (`skills/writing/SKILL.md`, "Changing a rule that is already set"). Read the
  history yourself: run the search that section gives, once with the old words and once with the
  new, to see what last set the rule and whether the new words were there before. A missing or wrong
  line is Should fix, and the finding asks for it. A change that puts back an earlier rule is
  Blocking when the body gives no evidence from after the change that took that rule out.
- Interfaces, semver, `unsafe` and AI disclosure: "Rules a review applies" in the documentation
  standard (a crate serves strangers, decoded input has accessors, a close call takes the stricter
  option, a break needs an architect, every `unsafe` carries a safety argument), and its "AI
  attribution" section.

## Severity

- **Blocking**: a verified defect, a broken repository rule, or an undecided question that fails
  the two-way test (`skills/writing/SKILL.md`, "Asking for a ruling"); the question is put on the
  item as an ask, never brought to a person in chat.

  A finding that a standing ruling or a ratified convention already decides is work that applies the
  standard: list it so, with the link, at the severity of the defect, and not as an open one-way
  door. When the change itself fails the two-way test, name the category in the finding. The verdict
  is then `needs the architect`, and the ask names the ruling, unless a ruling of the architect
  names the exact change ("Changes that a ruling covers" below). An outward step always keeps that
  verdict until he has ruled on that step. In dependency mode, flag every item that the checks flag,
  whatever was ruled before. An outside review and a release review list such a finding the same
  way.
- **Should fix**: a real weakness that does not make the result wrong (a missing test for a stated
  behavior, a doc that misleads, a name that breaks the rules). The senior engineer fixes it, or
  answers it with a reason, before the merge.
- **Nit**: wording, style. Keep these few. A missing test for a stated behavior, or a document that
  would lead a reader to do the wrong thing, is Should fix and never a Nit, except a finding that
  step 3 reports as `Outside this round:`.
- **Question**: something you could not settle; say what would settle it.
- Mark a defect that exists on the base too as **pre-existing**.
- A pre-existing defect in code that has already merged is an escaped defect
  (`skills/escaped-defects/SKILL.md` in nifeos/agent_workflow). Its finding proposes the Severity,
  the Origin and the Should have caught step of the escaped-defect form, by that skill's rubric and
  found as it says, under Evidence. You file no issue: the senior engineer who launched you files
  it. When it is small and in a file the pull request already changes, propose the fix in this pull
  request (`skills/writing/SKILL.md`, "Filing an issue"). In nifeos/agent_workflow and
  partsfoundry/crate-workflows, the finding also says whether the defect has happened in use, or
  plausibly would in normal use, because it gets its own issue only then ("The stopping rules"
  there gives the exceptions).

## Changes that a ruling covers

In a final review of a pull request that carries `needs-architect`, or that makes a change that
fails the two-way test, list every such change: each match that the newest run of the labeler on
this head printed in its log (its comment can be older than the head), a false one included, and
each other break or edit to a decision that you find in the whole diff. This list covers the whole
diff on a later final review too, even where step 3 of "Method" narrows the rest. For each, open the
ruling that the pull request links, through `inbox.py`, and read what came after it on that item and
on the pull request, since a later ruling can narrow it. It covers the change only when all of these
hold:

- it is a ruling by the architect, with no `(provisional)` mark;
- it names this change. Naming the same item where it is re-exported with `pub use`, or a consumer
  that follows the rename by moving its pin, is naming this change. It names that item only; every
  other break that the pin move brings needs its own ruling. A ruling with a condition names it once
  the work that it waits for has landed; a closed issue is not proof. A general rule that implies it
  is not enough, and neither is a ruling on a similar change;
- for an edit to a decision of the record: the edit only brings the text level with what he has
  ruled, or with what has landed under his ruling. It decides nothing new, changes nothing that was
  decided and drops no condition.

When you cannot tell, it is not covered. When the labeler's run on this head has not finished, or
did not judge every rule, write `Not covered by a ruling: the labeler has not judged this head`.
When two rulings cover one change together, split it into two lines, each with the part that its
ruling names. Then write, under this heading in the review, one line for each change, outside any
code block and with no line break:

```
Covered by a ruling: <the change>; <the URL of the ruling's comment>
Not covered by a ruling: <the change, and why>
```

When every change is covered, write `Not covered by a ruling: none` once, and the verdict is not
`needs the architect` for them. Write the verdict in the exact words of the structure, with nothing
after them: the hold is not a condition to name there. `agents/repo-owner/scripts/ruling.py release`
reads these lines and the verdict, and takes the labeler's hold off on the strength of them. When
one is not covered, the verdict is `needs the architect`. A pull request with no such change gets no
such line.

## The code review's output

Structure:

```
# Review of <owner>/<repo>#<N> at <head7> (base <base7>)

**Verdict:** merge as is | merge after the should-fix items | do not merge until the blocking items are fixed | needs the architect
<one paragraph: what the PR does and the bottom line>

## Why the change is needed
## What it changes (before, at the base / after, at the head)
## Findings
### 1. <Severity>: <one-line claim>
- Where: <file>:<line> at <head7>
- Scenario: <concrete input or state → wrong result>
- Evidence: <code path, test you ran and its output, log line, spec section>
- Suggested change: <specific>
## Changes that a ruling covers (when there are any)
## Earlier review points
## Verification (CI on the head, what ran, failures and their cause; local runs if any)
## Prior art and best in class
## Related PRs and issues
## Not checked
```

`merge after the should-fix items` means: each should-fix item is fixed or answered before the
merge. The verdict holds for the head that the review read and does not by itself permit merging a
later one: `agents/tasks/senior-engineer/ready-and-arm.md`, "Ready and arm", says which later commits need a new final
review.
Write the verdict as one of the four texts exactly, with nothing after it, because
`script/review_wait kind` reads that line; put a condition in the paragraph under it.
