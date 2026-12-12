# agent_workflow

Agent definitions and workflow skills for working on the nifeos repositories: nife, record,
basalt and the rest, and the library crates in the partsfoundry organization.

It is for two readers. An agent harness (Claude Code, or any tool that reads Agent Skills
`SKILL.md` files) loads the definitions and skills from here. A person who wants to know how work
on those repositories is split between agents reads them as the job descriptions they are.

## What is here

- `agents/<name>.md`: one role each. A definition is thin: the role, its model, its tools, its hard
  limits, its report and the skills it loads.
- `skills/<name>/SKILL.md`: procedures that more than one role follows.
- `script/`: the checks this repository runs on itself, and the scripts the agents run.

The rules every text follows (spelling, contractions, citations, how a decision is recorded) are
not here. They live in the nifeos design record, in
[design/tenets/documentation-standard.md](https://github.com/nifeos/record/blob/main/design/tenets/documentation-standard.md)
and [design/naming.md](https://github.com/nifeos/record/blob/main/design/naming.md). A definition or
skill links to them and never restates them.

## Checks

`script/lint` checks that each definition's frontmatter parses, that its `name` matches its file,
that an agent sets `model`, and that no Markdown file holds a contraction or an em dash. CI runs it
on every pull request, and a pull request merges only when it passes. `script/stranger_run
--selftest` checks the stranger runner's verdicts without starting a container. A pull request
merges with a merge commit whose message is the pull request's title and body, so the specification
at the top of the body lands in git history; every nifeos repository uses the same setting.

## License

Dual licensed under the MIT license ([LICENSE-MIT](LICENSE-MIT)) and the Apache License, version
2.0 ([LICENSE-APACHE](LICENSE-APACHE)), at your option.
