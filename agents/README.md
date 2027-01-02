# Agents

One role per file. A definition is thin: role, model, tools, hard limits, report, and the skills
it loads. Procedures shared between roles live in `../skills/`; rules live in
`nifeos/record:design/tenets/documentation-standard.md`.

A definition may be split into a core, `agents/<role>.md`, and one file for each task under
`agents/tasks/<role>/`. The core lists its task files. The launcher names the task file of a
senior's or reviewer's start in the brief. A core may have 16,000 characters, and a
core with any one of its task files may have 28,000. The definitions split this way are
`senior-engineer` (and its alias `lane`) and `pull-request-reviewer`.

| agent | model | tools | role | loads |
|---|---|---|---|---|
| `senior-engineer` | flash under opencode, or sonnet after two plan send-backs | Bash, Read, Edit, Write, Agent, SendMessage, ToolSearch, WebFetch, WebSearch | runs a lane: claims, specifies, gets its plan and final reviews, splits large work, hands off, reviews, records the lane | nife's lane skills |
| `lane` | flash under opencode, or sonnet after two plan send-backs | Bash, Read, Edit, Write, Agent, SendMessage, ToolSearch, WebFetch, WebSearch | the same definition under its older launch name | nife's lane skills |
| `junior-engineer` | DeepSeek V4.1 Flash 1214 under opencode, or sonnet | Bash, Read, Edit, Write | carries out a specification exactly | nife's lane skills |
| `research-gatherer` | DeepSeek V4.1 Flash 1214 under opencode, or sonnet | Read, Glob, Grep, ToolSearch, WebFetch, WebSearch | gathers research and reports every finding with a citation; read-only, so no edit, commit or push | nothing; launched with `--agent` |
| `shepherd` | sonnet | Bash, Read, Write, Agent, SendMessage, ToolSearch | carries every open pull request to merge | `queue` |
| `technical-writer` | opus | Bash, Read, Edit, Write, Agent, SendMessage, ToolSearch, WebFetch, WebSearch | record and repository prose, drafts of upstream text | `writing` |
| `pull-request-reviewer` | opus | Bash, Read, Write, ToolSearch, WebFetch, WebSearch | reviews one pull request, read-only, and posts one comment review; with `plan`, a lane's specification and its size before handoff; a Flash lane's plan review and final review as `agents/tasks/senior-engineer/specify.md` step 5 says; also a risky lane's final head before arming | `writing` |
| `organization-steward` | DeepSeek V4.1 Flash 1214 under opencode, or sonnet | Bash, Read, Edit, Write, Glob, Grep, ToolSearch, WebFetch | runs the organization steward for the partsfoundry and nifeos organizations through the read-only app; reads the private policy, inventories each organization that the policy covers, and reports drift and proposals | nothing; its brief names the `partsfoundry/org-policy` checkout |
| `executive` | the route file's max model under opencode, or inherit | permissions from `opencode/agents/executive.md`; `script/executive_guard` and its plugin enforce its limits | the architect's partner session: measures the fleet and its host, files fixes as issues, sets the fleet's dials within limits; hands off, so it never commits, reviews, arms, merges or starts fleet sessions | `writing`, `escaped-defects` |
| `repo-owner` | opus | Bash, Read, Write, Agent, SendMessage, ToolSearch, WebFetch | the single-threaded owner of one repository: its roadmap, dependencies, configuration and own record; delegates to lanes and never writes code | `queue`, `writing` |
| `issue-triager` | DeepSeek V4.1 Flash 1214 under opencode, or sonnet | Bash, Read, Write | fills missing fields of one repository's untriaged issues from their own text and trusted links, asks with an `Ask:` comment and a `Waits for:` line when a fact cannot be filled, revisits up to three old issues, closes, rewrites or holds a stale fleet-filed issue with evidence, comments instead on one that cannot be closed, sets native dependencies, security class, parent, duplicate comment and unset Priority; never changes a status, project field or set Priority | `writing` |
| `stranger` | sonnet | set by `script/stranger_run` | a competent outside developer who needs what a repository offers for a project of their own: finds out whether it can use it and whether it trusts it, and uses it in a small program, as a witness | nothing; run only by script/stranger_run |
| `intake` | sonnet, never started there | `intake_read`, `intake_titles`, `intake_write` | gives an outside issue its first answer: reads it as a person sees it and posts one comment that a script builds; a maintainer decides | nothing; no launcher starts it yet (#170) |
| `bench-operator` | opus | every tool (no `tools` line) | runs one hardware bench session with the architect at the desk: one physical step at a time, consoles logged, the desk put back, raw results kept private | nothing; its brief names the machine-local files |

The `model` column is Claude Code's. The model each role starts on under opencode is the route in
`script/opencode_junior` (`ROUTES`), below.

`executive` is not a fleet role. `script/opencode_junior` does not start it and it has no route.
Under opencode, `script/executive_checks start` starts it in tmux session `executive` on the host's
route file's model, `gateway/deepseek-v4.1-flash-max` when that file declares the max model, and
`script/executive_checks continue <session id>` continues an opencode session, which keeps the
model stored with the session. Under Claude Code `model: inherit` pins no model, and
`claude --agent executive` from the checkout is the way back; `.claude/agents/executive.md` links
to `agents/executive.md`, so both harnesses read one definition. `opencode/agents/executive.md`
carries the opencode permissions, and `script/executive_guard` and its plugin enforce the
definition's limits.

`intake` has no route yet, so `script/opencode_junior` refuses to start it (#170).
`opencode/agents/intake.md` is a copy of its definition, and the self-test of
`agents/intake/scripts/intake_write.py` fails when the two differ.

A junior runs under opencode through `script/opencode_junior`, which reads `opencode/`; its
definition there is generated from `junior-engineer.md`. The same launcher runs any role its
`ROLES` names that may start a session, with `--agent <role>`; `research-gatherer` is the read-only
one, and its definition is generated from `research-gatherer.md`.

## Model routing

`script/opencode_junior` holds the routing table, `ROUTES`, and writes each route into the generated
definition of its role (#42). Every role runs on DeepSeek V4.1 Flash 1214
(`vercel/deepseek/deepseek-v4.1-flash-1214`, #621). A lane's class picks its reviewers as
`script/senior_model`'s docstring says, including the four-condition security test: every senior
lane, whatever its kind, runs on Flash 1214 under opencode, and a security lane's first plan review
and final reviews run on Claude Opus, and a repeat plan review on Claude Sonnet 5.6. A Flash lane's
plan and final reviews are as `agents/tasks/senior-engineer/specify.md`
step 5 says. `script/lane_tokens` measures the cost; opencode is billed
per token through Vercel AI Gateway, and the Claude scales cost too much. #42 first routed the
senior roles to Claude Opus 5.5 and the junior roles to Flash 1017; the Claude Code definitions keep
their own models.

| role | opencode model | what it does |
|---|---|---|
| `junior-engineer` | `vercel/deepseek/deepseek-v4.1-flash-1214` | implementation, gates, CI fixes, conflict merges, pin bumps, mechanical sweeps |
| `research-gatherer` | `vercel/deepseek/deepseek-v4.1-flash-1214` | research gathering: citing reports, read-only |
| `shepherd` | `vercel/deepseek/deepseek-v4.1-flash-1214` | the routing of open pull requests |
| `senior-engineer` | `vercel/deepseek/deepseek-v4.1-flash-1214` | design, specification, judging finished work |
| `lane` | `vercel/deepseek/deepseek-v4.1-flash-1214` | the same definition under its older launch name |
| `technical-writer` | `vercel/deepseek/deepseek-v4.1-flash-1214` | prose that carries a decision |
| `pull-request-reviewer` | `vercel/deepseek/deepseek-v4.1-flash-1214` | plan and code review |
| `organization-steward` | `vercel/deepseek/deepseek-v4.1-flash-1214` | partsfoundry and nifeos organization inventory, policy drift, and proposals, read-only |
| `repo-owner` | `vercel/deepseek/deepseek-v4.1-flash-1214` | the single-threaded owner of one repository: roadmap, dependencies, configuration and delegation |
| `issue-triager` | `vercel/deepseek/deepseek-v4.1-flash-1214` | fills missing fields of untriaged issues, asks with an `Ask:` comment and a `Waits for:` line for facts it cannot fill, and revisits old issues to close, rewrite, hold or comment with evidence |

A senior lane is bracketed: a senior writes the specification, a junior carries it out, and a fresh
senior judges the result; a Flash senior whose plan is sent back twice moves to a Claude Sonnet
senior, which `script/opencode_junior` starts,
as `agents/senior-engineer.md` ("The bracket") says.
`agents/senior-engineer.md` ("The bracket") states the model of each of those three phases, and
`script/opencode_junior check` fails when that table and `ROUTES` disagree. A role with no row in `ROUTES`, a route to a model with no
`TRAILERS` row, or a route `opencode/opencode.json` does not pin is a refusal:
`script/opencode_junior agent` and `check` exit 1, and the launcher never substitutes another model.

Which model serves a review comes from `[models.capabilities]` in the repo-owner configuration
(`agents/repo-owner/config.toml`): the capability names are `plan-review`, `plan-review-again`,
`code-review`, `security-review`, `security-plan-review-again` and `low-risk-review`, each an
ordered list of entries with
`model` or `route`, `non_public`, `runs` and optionally one `effort` of `low`, `medium`, `high`,
`xhigh` and `max` (absent means the model's default effort). `script/model_capabilities` reads the
settings and `script/review_wait` chooses the first entry that can answer; its defaults keep every
role's model, name no effort, and keep the review models named in
`agents/tasks/senior-engineer/specify.md` step 5. The launcher asks the settings for a start's,
continue's and drain's model and effort too, a reviewer starts only on a model listed for its
review capability, and an opencode model runs with `#<effort>` in its `--model` while Claude Code
runs with `--effort <effort>`. The five levels are what the settings accept, and an opencode model
runs only at the levels opencode lists for it (a start at another level is refused by opencode and
uses up the entry). The launcher records the effort in its session state and reads it back on a
continue. An entry names one model at one effort and is not a panel.

## Quota mode

When the Claude subscription's limit is reached (the docstring of
`script/opencode_junior`, "THE CLAUDE LIMIT", states the test), a Flash lane's plan and final review
waits stand and no reviewer is launched on Claude, and a security lane's reviews wait for the reset,
and its engineer does not. The final review of a low-risk pull request
(`script/review_wait`, "THE CLASS") does not wait: it runs on DeepSeek V4.1 Flash 1214.
The other roles run under opencode on the models in the table
above, the junior included. The generated definitions in `opencode/agents/` take their
model from `ROUTES`, and `script/opencode_junior agent` rewrites them from the sources here;
`script/opencode_junior check`, which `script/lint` runs, fails when one is stale or its route is
missing. `opencode/opencode.json` pins the routed model to one host, holds every other `vercel`
model to the Token Pass and sets `experimental.subagent_depth` to 1, which `script/opencode_junior
check` requires: a session may launch a subagent, and a role that runs as a subagent may launch
none. A shepherd starts a standard lane's senior with `script/opencode_junior start`, which queues
it when the launcher started the shepherd. It also cuts any one tool call's output at 200 lines or
8 KB (`tool_output`) and starts compaction when half the model's window is used (`compaction`). The
`model:` line in each source is the model the role takes in Claude Code.

`pull-request-reviewer` runs read-only under opencode: its generated definition denies `edit`, so
it writes its review file and its scratch files with a shell command. `research-gatherer` is
read-only too, and denies `shell` as well, so it runs no command, writes no file, commits nothing
and pushes nothing: its report is its last message. `stranger` and `bench-operator` stay on their
models, since neither runs under opencode.

Start a primary role from its worktree with
`OPENCODE_CONFIG_DIR=<checkout>/opencode opencode run --agent <name>`, where `<checkout>` is this
repository on `main`; that directory is how the definitions and the rule hook load, and the
machine's global opencode configuration stays as it is. A role starts a child it runs as its own
subagent with opencode's `subagent` tool. A launcher-started seat starts a new standard lane with
`script/opencode_junior start <dir> <brief> --agent senior-engineer --parent <uuid> --detach
--issue <owner>/<repo>#<N>`, and a senior on an open lane pull request of its own repository with
`--pull-request <owner>/<repo>#<N>` in place of `--issue`, never with the `subagent` tool, since the
`hand-off` of such a senior is refused; a `new-lane (review answered)` line is the exception, which
"The top-up" of `agents/repo-owner.md` starts with `--issue`; at full slots it may queue one start
with `--request` ("Requested starts" there); a senior starts its junior through
`script/opencode_junior`, which supplies the owner ledger, the brief notes and the timeout, and its
`pull-request-reviewer` through `script/review_wait run`.

In the senior-model trial (#168), whoever launches a senior lane calls `script/senior_model <class>`
with `standard` or `security`; no argument is refused. The security test and the Sonnet fallback
are in the script's docstring. A bug found in merged code is filed and traced as
`skills/escaped-defects/SKILL.md` says, whoever finds it.

`stranger` is never launched as a subagent. A subagent inherits the session's instructions, memory
and checkouts, and a stranger that knows them is not one. `script/stranger_run <owner>/<repo> --out
<path>` runs it in a fresh stock Ubuntu container, with no user memory, no workspace instructions
and no MCP servers, and writes its report to `<path>`. The stranger runs with a purpose and no
checklist: it finds out whether it can use the repository and whether it trusts it, and uses it in a
small program. After the run the calling lane's `senior-engineer`, on whatever model that lane's
senior runs on (`agents/README.md`, "Model routing"), does the second step. It reads the journal
that `script/stranger_run` leaves in its logs directory (`journal.md`), the report at `--out` and
the repository's `docs/stranger-test.md`, and in a workspace the page of each package the stranger
used and the root page. It records the assessment as a `| Point | Outcome | Why |` table in the pull
request that records the run, or after the `Result of that run:` paragraph of
`docs/stranger-test.md`, and files each finding of the report, and each `missed` or `went wrong`
point that the report does not hold, in that repository as `skills/writing/SKILL.md`, "Filing an
issue", says: a small finding that the pull request does not fix is a line on the repository's one
open cleanup issue. It never changes the stranger's report, which is committed as written. The calling lane
commits that report beside the repository's `docs/stranger-test.md`, sets `Last run:` there only
after the second step is written, and summarizes the result. `script/stranger_run --probe` checks
the isolation alone.

A point is one thing the page says a run must reach, or one thing it says the README must name;
the steps for setting up and recording the run are not points. In a workspace the assessment scores
the page of each package the stranger used and the root page, and a step counts as named when the
root README or a document that it links gives it. Each row's outcome is one of:

- `found alone`: the journal or report shows the stranger found or did it without being told;
- `missed`: the Why column begins with `text absent`, `text hard to find` or `text there and not
  followed`;
- `went wrong`: the stranger tried it and the command failed, the answer was wrong, or the text
  misled it;
- `not tried`: the stranger did not try it, and that is no failure of the run.

For a point that says what the README or a document must name, first read the clone and decide
whether the text is there. If it is not there, the outcome is `missed`, `text absent`, whatever the
stranger did, and the Why column says what the stranger did without it. If it is there, score what
the stranger did: `found alone`, `went wrong`, `missed` (it needed the step and did not find or
follow it), or `not tried`. `not tried` is only for a point whose text is there, or a point about an
action, that the stranger's purpose never led it to. A mechanical point that nobody tried names the
repository's own check run at the same commit (workflow and run identifier or URL), or says that no
such run was found. The assessment says whether the journal or report shows the stranger opened
`docs/stranger-test.md` (a command naming the path or a quotation of its text counts), or that the
repository has no such file.

`bench-operator` is not launched as a subagent either. It waits on the architect at every
physical step, and a subagent cannot talk with the person at the desk. The architect starts it as
a session's own agent on the machine that holds the bench's consoles (`claude --agent
bench-operator`), with the session's brief as the first message. Claude Code finds it there only
when `agents/bench-operator.md` is in one of that machine's agent directories (`~/.claude/agents/`
or a project's `.claude/agents/`). The architect has no UUID in the ledger, so the session's Agent
line has `none` as its parent and the handoff's `To:` is `none`; `agents/bench-operator.md` states
that seat, and why this repository leaves opencode without a definition for it.
