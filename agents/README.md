# Agents

One role per file. A definition is thin: role, model, tools, hard limits, report, and the skills
it loads. Procedures shared between roles live in `../skills/`; rules live in
`nifeos/record:design/tenets/documentation-standard.md`.

| agent | model | role | loads |
|---|---|---|---|
| `senior-engineer` | opus | runs a lane: claims, specifies, hands off, reviews | nife's lane skills |
| `lane` | opus | the same definition under its older launch name | nife's lane skills |
| `junior-engineer` | sonnet | carries out a specification exactly | nife's lane skills |
| `shepherd` | sonnet | carries every open pull request to merge | `queue` |
| `technical-writer` | opus | record and repository prose, drafts of upstream text | `writing` |
| `pull-request-reviewer` | opus | reviews one pull request, read-only, and posts one comment review | `writing` |
