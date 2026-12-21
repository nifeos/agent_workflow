---
name: writing
description: >-
  How to write for the nifeos and partsfoundry repositories: load the documentation standard and
  the naming guide, apply them to record prose, READMEs, skills, pull request bodies, issues, the
  ask-comment form for a ruling, CHANGELOGs and drafts of upstream text, and run each repository's
  prose gates before a push. Load before writing or revising any of those.
---

# Writing

The rules are not here. They are in the nifeos design record, and this skill says how to apply
them.

## Load the standard

At the start of any writing work, read:

- `nifeos/record:design/tenets/documentation-standard.md`. It holds every rule a text follows,
  among them contractions, how a record states a decision and its date, attribution, machine names,
  crates that stand alone, cross-repository citations, and reviewed upstream text.
- `nifeos/record:design/naming.md`, for every name a text uses or introduces.
- The `AGENTS.md` of the repository the text lives in, and its Style section.

## Apply it

- One home per fact. Before writing a rule or a fact, find where it already lives and link there.
  Restating it makes two homes, and they drift.
- State what is in force now. How it got that way goes in the commit message and the pull request
  body.
- Gloss every citation the first time a file makes it, in the target's own words: `§298 (a document
  states what is in force now)`, `milestone 24 (a second aarch64 board)`. Read the target before
  glossing it.
- Qualify a citation that crosses repositories: `nifeos/record:design/naming.md`,
  `nifeos/nife#4803`.
- Mint no name. A name the standing rules do not settle is a question for a ruling ("Asking for a
  ruling").
- Upstream text (an issue, a pull request or a reply to another project) is a draft until the
  architect reviews it whole and exact; then it goes out unchanged.

## Filing an issue

An issue in a nifeos or partsfoundry repository opens with six labelled lines, each with text
after its colon. The repository's owner triages on them (`agents/repo-owner.md`, "Triage"): an
issue that carries all six is labelled ready for a lane, and one that lacks any gets a
`Triage: missing` comment naming them, and waits. Copy the block and fill every line:

```markdown
**Customer:** <who needs it: a person, a project or a role>
**Driver:** <what calls it, or what it saves, in one sentence>
**Scope:** <the work, bounded so that a lane can finish it>
**Acceptance:** <how the repository's owner judges it done>
**Dependencies:** <none, or what it waits on>
**Priority:** <high, medium or low>
```

- Priority is `high`, `medium` or `low`, the priority vocabulary of every nifeos and partsfoundry
  repository. A reason may follow it after a semicolon: `high; #169 reads only through it`.
- An issue it waits on is a native dependency: add it with
  `gh issue edit <N> --add-blocked-by https://github.com/<owner>/<repo>/issues/<M>` (or `<M>`
  alone for an issue in the same repository) when filing, or the owner adds it while triaging.
  Write no `Blocked-by:` line for an issue it waits on, except a `Blocked-by: <owner>/<repo>#<N>`
  line when GitHub refuses a cross-repository native add. An issue that waits on a pull request is
  blocked natively by the issue that pull request closes; it keeps a `Blocked-by: <owner>/<repo>#<N>`
  line only when the pull request closes no issue. A pull request that waits on anything carries a
  `Blocked-by: <owner>/<repo>#<N>` line in its body (`deps.py` also reads `Blocked on:`), since
  GitHub has no native form (nifeos/record §201 (one roadmap until a citation has to cross, and the
  blocked side declares the dependency)).
- What the issue says beyond the six (what is wrong, the change) follows the block. An escaped
  defect's `Severity:` and `Origin:` lines go above it (`skills/escaped-defects/SKILL.md`).
- On GitHub's new-issue page, the Work form asks for the same six, each required, and triage
  reads what it renders.

## Asking for a ruling

`needs-architect` means a decision is ready to rule. The decision-maker reads
`label:needs-architect org:nifeos org:partsfoundry` and picks items in their own order. No session
brings a decision in chat or keeps a buffer of them.

Add `needs-architect` only after an independent review of the ask, and only for a decision that
fails the two-way test: one-way doors, security and trust, money, outward steps, public names, and
standing approvals. The independent review is a review of the ask by a role other than the ask's
author, such as a fresh `pull-request-reviewer` or the repository owner. The maintainer still rules
two-way doors provisionally and lists them on the item.

A crate's review package has its own test, [clearing a
package](https://github.com/nifeos/record/blob/main/notes/crate-reviews.md#clearing-a-package). A
package it clears, and the repository for a move already ruled, are not asked again, although
creating a repository is an outward step.

The ask comment stands alone on the item in one fixed form and opens with `Ask:`:

```markdown
Ask: <the decision, in one sentence>

Background: <two to four short paragraphs in plain words: what the thing is, why it matters now, what constrains it>

Options:
- A. <option> Cost to reverse: <what reversing it takes and who has acted on it>
- B. <option> Cost to reverse: <what reversing it takes and who has acted on it>

Recommendation: <option>, because <reason>.
```

Write one ask per item, with no lane jargon. Each option states what reversing it costs. The ask
comment is the one form for a decision; a pull request body carries no separate section of
questions.

The decision-maker replies on the item with a line that starts `Ruling:`. The repository owner
handles it under the trust gate: a `Ruling:` line from an untrusted author is ignored. When a
ruling needs discussion, the decision-maker may open a short session on that one item, discuss it,
post the ruling on the item and exit. That is optional and not the main path.

## Gates before a push

| repository | gates |
|---|---|
| nifeos/record | `script/lint`, then `script/citations --check` |
| nifeos/nife | the `script/lint --section "<name>"` sections over the files you changed (prose ratchet, house style, citations, names), then `script/lint --quick` |
| nifeos/agent_workflow | `script/lint` |
| any other | the gates its `AGENTS.md` names |

Fix what a gate reports. Never weaken a gate, raise a ratchet or add an allowance to get past one.
