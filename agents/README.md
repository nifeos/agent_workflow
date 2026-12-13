# Agents

One role per file. A definition is thin: role, model, tools, hard limits, report, and the skills
it loads. Procedures shared between roles live in `../skills/`; rules live in
`nifeos/record:design/tenets/documentation-standard.md`.

| agent | model | role | loads |
|---|---|---|---|
| `senior-engineer` | opus | runs a lane: claims, specifies, gets a risky specification and final head reviewed, splits large work, hands off, reviews, records the lane | nife's lane skills |
| `lane` | opus | the same definition under its older launch name | nife's lane skills |
| `junior-engineer` | DeepSeek V4.1 Flash under opencode, or sonnet | carries out a specification exactly | nife's lane skills |
| `shepherd` | sonnet | carries every open pull request to merge | `queue` |
| `technical-writer` | opus | record and repository prose, drafts of upstream text | `writing` |
| `pull-request-reviewer` | opus | reviews one pull request, read-only, and posts one comment review; with `plan`, a lane's specification and its size before handoff; also a risky lane's final head before arming | `writing` |
| `stranger` | sonnet | tests a repository from its public text alone, as an outside developer | nothing; run only by script/stranger_run |

A junior runs under opencode through `script/opencode_junior`, which reads `opencode/`; its
definition there is generated from `junior-engineer.md`.

`stranger` is never launched as a subagent. A subagent inherits the session's instructions, memory
and checkouts, and a stranger that knows them is not one. `script/stranger_run <owner>/<repo> --out
<path>` runs it in a fresh stock Ubuntu container, with no user memory, no workspace instructions
and no MCP servers, and writes its report to `<path>`. The calling lane commits that report beside
the repository's `docs/stranger-test.md`, sets `Last run:` there and summarizes the result, and
files each finding as an issue in that repository. `script/stranger_run --probe` checks the
isolation alone.
