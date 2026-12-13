# Agents

One role per file. A definition is thin: role, model, tools, hard limits, report, and the skills
it loads. Procedures shared between roles live in `../skills/`; rules live in
`nifeos/record:design/tenets/documentation-standard.md`.

| agent | model | role | loads |
|---|---|---|---|
| `senior-engineer` | opus, or sonnet in the senior-model trial | runs a lane: claims, specifies, gets a risky specification and final head reviewed, splits large work, hands off, reviews, records the lane | nife's lane skills |
| `lane` | opus, or sonnet in the senior-model trial | the same definition under its older launch name | nife's lane skills |
| `junior-engineer` | DeepSeek V4.1 Flash under opencode, or sonnet | carries out a specification exactly | nife's lane skills |
| `shepherd` | sonnet | carries every open pull request to merge | `queue` |
| `technical-writer` | opus | record and repository prose, drafts of upstream text | `writing` |
| `pull-request-reviewer` | opus | reviews one pull request, read-only, and posts one comment review; with `plan`, a lane's specification and its size before handoff; also a risky lane's final head before arming | `writing` |
| `stranger` | sonnet | tests a repository from its public text alone, as an outside developer | nothing; run only by script/stranger_run |
| `bench-operator` | opus | runs one hardware bench session with the architect at the desk: one physical step at a time, consoles logged, the desk put back, raw results kept private | nothing; its brief names the machine-local files |

A junior runs under opencode through `script/opencode_junior`, which reads `opencode/`; its
definition there is generated from `junior-engineer.md`.

In the senior-model trial (#60), whoever launches a new lane picks its senior's model with
`script/senior_model <agent-uuid> <kind>`; excluded lanes stay on opus, and the documentation at
the top of the script lists them. A bug found in merged code is filed and traced as
`skills/escaped-defects/SKILL.md` says, whoever finds it.

`stranger` is never launched as a subagent. A subagent inherits the session's instructions, memory
and checkouts, and a stranger that knows them is not one. `script/stranger_run <owner>/<repo> --out
<path>` runs it in a fresh stock Ubuntu container, with no user memory, no workspace instructions
and no MCP servers, and writes its report to `<path>`. The calling lane commits that report beside
the repository's `docs/stranger-test.md`, sets `Last run:` there and summarizes the result, and
files each finding as an issue in that repository. `script/stranger_run --probe` checks the
isolation alone.

`bench-operator` is not launched as a subagent either. It waits on the architect at every
physical step, and a subagent cannot talk with the person at the desk. The architect starts it as
a session's own agent on the machine that holds the bench's consoles (`claude --agent
bench-operator`), with the session's brief as the first message. Claude Code finds it there only
when `agents/bench-operator.md` is in one of that machine's agent directories (`~/.claude/agents/`
or a project's `.claude/agents/`).
