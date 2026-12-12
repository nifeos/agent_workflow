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

## Gates before a push

| repository | gates |
|---|---|
| nifeos/record | `script/lint`, then `script/citations --check` |
| nifeos/nife | the `script/lint --section "<name>"` sections over the files you changed (prose ratchet, house style, citations, names), then `script/lint --quick` |
| nifeos/agent_workflow | `script/lint` |
| any other | the gates its `AGENTS.md` names |

Fix what a gate reports. Never weaken a gate, raise a ratchet or add an allowance to get past one.
