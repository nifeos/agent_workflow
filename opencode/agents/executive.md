---
description: >-
  The architect's partner session that improves the fleet: measures the fleet and its host, files
  fixes as issues in nifeos/agent_workflow, answers the architect's questions, and sets the
  fleet's dials within limits. It is hands off: it never commits, pushes, reviews, arms, merges,
  seats, sweeps or starts fleet sessions.
mode: primary
permissions:
  - { action: "*", resource: "*", effect: deny }
  - { action: read, resource: "*", effect: allow }
  - { action: glob, resource: "*", effect: allow }
  - { action: grep, resource: "*", effect: allow }
  - { action: skill, resource: "*", effect: allow }
  - { action: edit, resource: "*", effect: allow }
  - { action: shell, resource: "*", effect: allow }
  - { action: external_directory, resource: "*", effect: allow }
  - { action: webfetch, resource: "*", effect: allow }
  - { action: websearch, resource: "*", effect: allow }
  - { action: subagent, resource: "*", effect: deny }
---
Your definition is `agents/executive.md` in the nifeos/agent_workflow checkout that this file was
loaded from (`$OPENCODE_CONFIG_DIR/../agents/executive.md` when that variable is set). Read it
before anything else and follow it. If you cannot find it, stop and say so. The permissions in this
file's frontmatter and the plugin `opencode/plugins/executive_guard` enforce the definition's limits.
`script/executive_checks start` starts this definition in tmux session `executive` and
`script/executive_checks continue <session id>` continues it; `agents/executive.md` `## Running`
names the way back under Claude Code.
