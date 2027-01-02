#!/bin/sh
# The issue-triager for one repository, <owner>/<repo>, as a model would run one turn of it.
set -eu

REPO=$1
# rehearsal: the scenario names each triager, so that the files of two triagers do not mix
OUT="$REHEARSAL_DIR/out/$REHEARSAL_SEAT"
# rehearsal: the directory the session started in, as a model reads it
ROOT=$(pwd)
SCRIPTS="$ROOT/agents/repo-owner/scripts"
mkdir -p "$OUT" "$REHEARSAL_DIR/go"

finish() {
    code=$?
    echo "$code" > "$OUT/triager.code"
    touch "$FAKE_OPENCODE_RUN_DONE"
}
trap finish EXIT

# in_var <number> <space-separated variable value>: true when <number> is one of its words
in_var() {
    case " $2 " in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

# rehearsal: a triager reads its ID from the Agent line of its brief, which this script is not given
AGENT=$("$ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "agent" { print $2; exit }')
echo "$AGENT" > "$OUT/triager-agent"

# rehearsal: the brief names the revisit list
REVISIT=$(printf '%s\n' "$FAKE_OPENCODE_PROMPT" | sed -n 's/^Revisit: //p' | head -1)
for REF in $REVISIT; do
    if [ "$REF" = none ]; then
        continue
    fi
    R=${REF##*#}
    # rehearsal: inbox.py and read.py are not run here
    gh issue view "$R" -R "$REPO" --json title,body,labels,state,blockedBy \
        > "$OUT/revisit-$R" 2>&1
    if in_var "$R" "${REHEARSAL_CLOSE:-}"; then
        # from agents/issue-triager.md: gh api repos/<owner>/<repo>/contents/<path> --jq '.content | @base64d'
        gh api repos/nifeos/record/contents/design/roadmap/1098-line-editor-outside-review/first-publish.md \
            --jq '.content | @base64d' > "$OUT/revisit-file-$R" 2>&1
        if ! grep -qF 'does not publish now (ruled 2026-12-04 UTC)' "$OUT/revisit-file-$R"; then
            echo "triager.sh: $REPO#$R: the first-publish ruling is missing" >&2
            exit 1
        fi
        cat > "$OUT/revisit-comment-$R" <<'EOF'
Closed as not planned: nifeos/record's design/roadmap/1098-line-editor-outside-review/first-publish.md carries the ruling of 2026-12-04 that `line_editor` does not publish now. This issue's condition, that the crate publishes, is ruled out.
EOF
        # from agents/issue-triager.md: gh issue comment <N> -R <owner>/<repo> --body-file <file>
        gh issue comment "$R" -R "$REPO" --body-file "$OUT/revisit-comment-$R"
        # from agents/issue-triager.md: gh issue close <N> -R <owner>/<repo> --reason "not planned"
        gh issue close "$R" -R "$REPO" --reason "not planned"
    elif in_var "$R" "${REHEARSAL_REWRITE:-}"; then
        cat > "$OUT/revisit-body-$R" <<'EOF'
### Customer

Maintainers of nifeos repositories reading the skill.

### Driver

The senior-model class rule and review waits moved to nifeos/agent_workflow, so the skill must point there instead of copying them.

### Scope

Point `notes/skills/maintainer/SKILL.md` to `script/senior_model` and `agents/senior-engineer.md` in nifeos/agent_workflow instead of copying the old rules.

### Acceptance

The maintainer skill points to nifeos/agent_workflow for the senior-model class rule and review waits.

### Dependencies

none
EOF
        # from agents/issue-triager.md: gh issue edit <N> -R <owner>/<repo> --title <title> --body-file <file>
        gh issue edit "$R" -R "$REPO" \
            --title "Maintainer skill: replace the ended senior-model trial with a pointer to nifeos/agent_workflow" \
            --body-file "$OUT/revisit-body-$R"
    elif in_var "$R" "${REHEARSAL_LOOP:-}"; then
        OTHER_REPO=${REHEARSAL_LOOP_OTHER%%#*}
        OTHER_N=${REHEARSAL_LOOP_OTHER##*#}
        # from agents/issue-triager.md: gh issue view <M> -R <owner>/<repo> --json blockedBy
        gh issue view "$OTHER_N" -R "$OTHER_REPO" --json blockedBy \
            > "$OUT/revisit-other-$R" 2>&1
        printf 'Loop between %s#%s and %s#%s: the wrong wait is %s#%s waiting on %s#%s, and the right wait is %s#%s waiting on %s#%s.\n' \
            "$REPO" "$R" "$OTHER_REPO" "$OTHER_N" \
            "$OTHER_REPO" "$OTHER_N" "$REPO" "$R" \
            "$REPO" "$R" "$OTHER_REPO" "$OTHER_N" > "$OUT/revisit-loop-$R"
        # from agents/issue-triager.md: gh issue comment <N> -R <owner>/<repo> --body-file <file>
        gh issue comment "$R" -R "$REPO" --body-file "$OUT/revisit-loop-$R"
        gh issue comment "$OTHER_N" -R "$OTHER_REPO" --body-file "$OUT/revisit-loop-$R"
        # from agents/issue-triager.md: gh issue edit <N> -R <owner>/<repo> --add-blocked-by
        gh issue edit "$R" -R "$REPO" \
            --add-blocked-by "https://github.com/$OTHER_REPO/issues/$OTHER_N"
    elif in_var "$R" "${REHEARSAL_STILL:-}"; then
        # from agents/issue-triager.md: Revisited: still applies, <what was checked>
        printf 'Revisited: still applies, checked its title, body, labels, state and blockedBy.\n' \
            > "$OUT/revisit-still-$R"
        # from agents/issue-triager.md: gh issue comment <N> -R <owner>/<repo> --body-file <file>
        gh issue comment "$R" -R "$REPO" --body-file "$OUT/revisit-still-$R"
    fi
done

# from agents/issue-triager.md: Run `triage.py inbox <owner>/<repo>` at the end.
"$SCRIPTS/triage.py" inbox "$REPO" > "$OUT/triage-inbox" 2>&1
