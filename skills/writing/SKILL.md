---
name: writing
description: >-
  How to write for the nifeos and partsfoundry repositories: load the documentation standard and
  the naming guide, apply them to record prose, READMEs, skills, pull request bodies, issues,
  CHANGELOGs and drafts of upstream text, and run each repository's prose gates before a push.
  Load before writing or revising any of those.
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
- Mint no name. A name the standing rules do not settle goes to the maintainer as a question.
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
- Each issue or pull request it waits on also gets its own line, `Blocked-by: <owner>/<repo>#<N>`,
  which the owner's dependency graph reads (`agents/repo-owner.md`, "Dependencies").
- What the issue says beyond the six (what is wrong, the change) follows the block. An escaped
  defect's `Severity:` and `Origin:` lines go above it (`skills/escaped-defects/SKILL.md`).
- On GitHub's new-issue page, the Work form asks for the same six, each required, and triage
  reads what it renders.

## Gates before a push

| repository | gates |
|---|---|
| nifeos/record | `script/lint`, then `script/citations --check` |
| nifeos/nife | the `script/lint --section "<name>"` sections over the files you changed (prose ratchet, house style, citations, names), then `script/lint --quick` |
| nifeos/agent_workflow | `script/lint` |
| any other | the gates its `AGENTS.md` names |

Fix what a gate reports. Never weaken a gate, raise a ratchet or add an allowance to get past one.
