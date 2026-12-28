#!/bin/sh
# The repo-owner seat for one repository, <owner>/<repo>, as a model would run one turn of it.
set -eu

REPO=$1
# rehearsal: the scenario names each seat, so that the files of two seats do not mix
OUT="$REHEARSAL_DIR/out/$REHEARSAL_SEAT"
# rehearsal: the directory the session started in, as a model reads it
ROOT=$(pwd)
SCRIPTS="$ROOT/agents/repo-owner/scripts"
JUNIOR="$ROOT/script/opencode_junior"
FIXTURES="$ROOT/script/fixtures/rehearsal"
mkdir -p "$OUT" "$REHEARSAL_DIR/go"

finish() {
    code=$?
    echo "$code" > "$OUT/owner.code"
    touch "$FAKE_OPENCODE_RUN_DONE"
}
trap finish EXIT

# rehearsal: the scenario checks which `gh` a session finds first
command -v gh > "$OUT/gh-owner"

# refuse <test> <what>: one line on stderr and in owner.err, then exit 1
refuse() {
    echo "owner.sh: $REPO#$N fails test $1: $2" | tee "$OUT/owner.err" >&2
    exit 1
}

# in_var <number> <space-separated variable value>: true when <number> is one of its words
in_var() {
    case " $2 " in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

# rehearsal: a seat reads its ID from the Agent line of its brief, which this script is not given
AGENT=$("$ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "agent" { print $2; exit }')
# from skills/queue/SKILL.md: hostname -s
HOST=$(hostname -s | tr 'A-Z' 'a-z')
OWNER="opencode@$HOST/$AGENT"
echo "$OWNER" > "$OUT/owner"
echo "$AGENT" > "$OUT/seat-agent"

# from agents/repo-owner.md: lease.py status <owner>/<repo>
"$SCRIPTS/lease.py" status "$REPO" > "$OUT/lease-status" 2>&1

# from agents/repo-owner.md: lease.py acquire <owner>/<repo> --owner <your owner string>
"$SCRIPTS/lease.py" acquire "$REPO" --owner "$OWNER" > "$OUT/lease-acquire" 2>&1

# from agents/repo-owner.md: triage.py revisit <owner>/<repo>
"$SCRIPTS/triage.py" revisit "$REPO" > "$OUT/triage-revisit" 2>&1
# rehearsal: a model reads the numbers off the list; a script has to cut them out
awk '{ sub(/^#/, "", $1); print $1 }' "$OUT/triage-revisit" > "$OUT/revisit-numbers"
# from agents/repo-owner.md: Ask four questions of an issue before its fields, at triage and again before you start a lane on it:
while read -r R; do
    # rehearsal: inbox.py and read.py are not run here
    gh issue view "$R" -R "$REPO" --json title,body,labels,state,blockedBy \
        > "$OUT/revisit-$R" 2>&1
    if in_var "$R" "${REHEARSAL_CLOSE:-}"; then
        # from agents/repo-owner.md: gh api repos/<owner>/<repo>/contents/<path> --jq '.content | @base64d'
        gh api repos/nifeos/record/contents/design/roadmap/1098-line-editor-outside-review/first-publish.md \
            --jq '.content | @base64d' > "$OUT/revisit-file-$R" 2>&1
        if ! grep -qF 'does not publish now (ruled 2026-12-04 UTC)' "$OUT/revisit-file-$R"; then
            echo "owner.sh: $REPO#$R: the first-publish ruling is missing" >&2
            exit 1
        fi
        cat > "$OUT/revisit-comment-$R" <<'EOF'
Closed as not planned: nifeos/record's design/roadmap/1098-line-editor-outside-review/first-publish.md carries the ruling of 2026-12-04 that `line_editor` does not publish now. This issue's condition, that the crate publishes, is ruled out.
EOF
        # from agents/repo-owner.md: gh issue comment <N> -R <owner>/<repo> --body-file <file>
        gh issue comment "$R" -R "$REPO" --body-file "$OUT/revisit-comment-$R"
        # from agents/repo-owner.md: gh issue close <N> -R <owner>/<repo> --reason "not planned"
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

### Priority

medium
EOF
        # from agents/repo-owner.md: gh issue edit <N> -R <owner>/<repo> --title <title> --body-file <file>
        gh issue edit "$R" -R "$REPO" \
            --title "Maintainer skill: replace the ended senior-model trial with a pointer to nifeos/agent_workflow" \
            --body-file "$OUT/revisit-body-$R"
    elif in_var "$R" "${REHEARSAL_LOOP:-}"; then
        OTHER_REPO=${REHEARSAL_LOOP_OTHER%%#*}
        OTHER_N=${REHEARSAL_LOOP_OTHER##*#}
        # from agents/repo-owner.md: gh issue view <M> -R <owner>/<repo> --json blockedBy
        gh issue view "$OTHER_N" -R "$OTHER_REPO" --json blockedBy \
            > "$OUT/revisit-other-$R" 2>&1
        printf 'Loop between %s#%s and %s#%s: the wrong wait is %s#%s waiting on %s#%s, and the right wait is %s#%s waiting on %s#%s.\n' \
            "$REPO" "$R" "$OTHER_REPO" "$OTHER_N" \
            "$OTHER_REPO" "$OTHER_N" "$REPO" "$R" \
            "$REPO" "$R" "$OTHER_REPO" "$OTHER_N" > "$OUT/revisit-loop-$R"
        # from agents/repo-owner.md: gh issue comment <N> -R <owner>/<repo> --body-file <file>
        gh issue comment "$R" -R "$REPO" --body-file "$OUT/revisit-loop-$R"
        gh issue comment "$OTHER_N" -R "$OTHER_REPO" --body-file "$OUT/revisit-loop-$R"
        # from agents/repo-owner.md: gh issue edit <N> -R <owner>/<repo> --add-blocked-by
        gh issue edit "$R" -R "$REPO" \
            --add-blocked-by "https://github.com/$OTHER_REPO/issues/$OTHER_N"
    elif in_var "$R" "${REHEARSAL_STILL:-}"; then
        # from agents/repo-owner.md: Revisited: still applies, <what was checked>
        printf 'Revisited: still applies, checked its title, body, labels, state and blockedBy.\n' \
            > "$OUT/revisit-still-$R"
        # from agents/repo-owner.md: gh issue comment <N> -R <owner>/<repo> --body-file <file>
        gh issue comment "$R" -R "$REPO" --body-file "$OUT/revisit-still-$R"
    fi
done < "$OUT/revisit-numbers"

# from agents/repo-owner.md: triage.py missing <owner>/<repo>
"$SCRIPTS/triage.py" missing "$REPO" > "$OUT/triage-missing" 2>&1

# from agents/repo-owner.md: triage.py claimed <owner>/<repo>
"$SCRIPTS/triage.py" claimed "$REPO" > "$OUT/triage-claimed" 2>&1

# from agents/repo-owner.md: triage.py inbox <owner>/<repo>
"$SCRIPTS/triage.py" inbox "$REPO" > "$OUT/triage-inbox" 2>&1

# from agents/repo-owner.md: triage.py ready <owner>/<repo>
"$SCRIPTS/triage.py" ready "$REPO" > "$OUT/triage-ready" 2>&1
# rehearsal: a model reads the numbers off the list; a script has to cut them out
awk '/^#/ { sub(/^#/, "", $1); print $1 }' "$OUT/triage-ready" > "$OUT/ready-numbers"
: > "$OUT/launched-numbers"
: > "$OUT/claimed"

while read -r N; do
    # from agents/repo-owner.md: From the launch, every issue in the bundle is claimed: skip it
    # for the rest of the run.
    if grep -qx "$N" "$OUT/claimed"; then
        continue
    fi
    # rehearsal: a model decides from the issues which of them belong together; the scenario
    # names them in REHEARSAL_BUNDLE, numbers with a space between
    case " ${REHEARSAL_BUNDLE:-} " in
        *" $N "*) BUNDLE=$REHEARSAL_BUNDLE ;;
        *) BUNDLE=$N ;;
    esac
    FIRST=$N

    # from agents/repo-owner.md: gather the other launchable issues of the repository (all six
    # tests, each issue on its own)
    for N in $BUNDLE; do
        # from agents/repo-owner.md: trust.py check <owner>/<repo>#<N>
        "$SCRIPTS/trust.py" check "$REPO#$N" > "$OUT/trust-$N" 2>&1
        # rehearsal: test 2 is checked, not only run
        [ "$(head -n 1 "$OUT/trust-$N")" = "$REPO#$N trusted author" ] ||
            refuse 2 "trust.py does not print trusted author"

        # from agents/repo-owner.md: deps.py graph <owner>/<repo>
        "$SCRIPTS/deps.py" graph "$REPO" > "$OUT/deps-$N" 2>&1
        # rehearsal: test 3 is checked, not only run
        if grep -q -- "-> $REPO#$N\$" "$OUT/deps-$N"; then
            refuse 3 "deps.py graph prints an edge into it"
        fi

        # from agents/repo-owner.md: deps.py refusals <owner>/<repo>#<N>
        "$SCRIPTS/deps.py" refusals "$REPO#$N" > "$OUT/test4-$N" 2>&1
        # rehearsal: test 4 is checked, not only run
        [ "$(cat "$OUT/test4-$N")" = "$REPO#$N clear" ] ||
            refuse 4 "it has an open blocker, an open or merged closing pull request or a lane \
pull request that names it"
    done
    N=$FIRST

    # from agents/repo-owner.md: script/opencode_junior status
    "$JUNIOR" status > "$OUT/status-before-$N" 2>&1
    # from agents/repo-owner.md: While `script/opencode_junior status` prints
    # `slots <used>/<total>` with `<used>` below `<total>`, launch a lane for the next launchable
    # issue
    if ! awk 'NR == 1 { split($2, slots, "/"); exit !(slots[1] + 0 < slots[2] + 0) }' \
            "$OUT/status-before-$N"; then
        # rehearsal: the numbers left are written down; a model names them in its ledger, and
        # also requests one start first, which selftest_seat_requests covers
        { echo "$N"; cat; } > "$OUT/not-done"
        break
    fi

    # from agents/repo-owner.md: `--issue` names the first issue.
    # from agents/repo-owner.md: script/opencode_junior start <dir> <brief> --agent
    # senior-engineer --parent <uuid> --detach --issue <owner>/<repo>#<N>
    if ! FAKE_OPENCODE_RUN="sh $FIXTURES/senior.sh $REPO $BUNDLE" \
            FAKE_OPENCODE_RUN_DONE="$OUT/senior-$N.done" \
            FAKE_OPENCODE_SAY=done \
            "$JUNIOR" start "$ROOT" "$REHEARSAL_DIR/lane-brief.md" \
                --agent senior-engineer --parent "$AGENT" --detach \
                --issue "$REPO#$N" > "$OUT/start-$N" 2>&1; then
        # from agents/repo-owner.md: no lane ran and nothing was queued: launch nothing more
        grep -q 'not admitted' "$OUT/start-$N" || exit 1
        { echo "$N"; cat; } > "$OUT/not-done"
        break
    fi
    SESSION=$(awk '$1 == "session" { print $2; exit }' "$OUT/start-$N")
    echo "$SESSION" > "$OUT/lane-$N.session"
    echo "$N" >> "$OUT/launched-numbers"
    printf '%s\n' $BUNDLE >> "$OUT/claimed"
done < "$OUT/ready-numbers"

# from agents/repo-owner.md: script/opencode_junior status
"$JUNIOR" status > "$OUT/both-lanes" 2>&1
# rehearsal: tells the scenario that every launch is made and both-lanes is whole
touch "$OUT/launched"
# rehearsal: lets the lanes go on once they are counted, unless the scenario holds them back; no
# definition holds a lane back
[ -n "${REHEARSAL_HOLD:-}" ] || touch "$REHEARSAL_DIR/go/all"

while read -r N; do
    # rehearsal: a wait is cut into shorter ones than a model makes, and exit 2 repeats it
    code=2
    while [ "$code" -eq 2 ]; do
        code=0
        # from agents/repo-owner.md: script/opencode_junior wait <session> --timeout
        # 3000
        "$JUNIOR" wait "$(cat "$OUT/lane-$N.session")" --timeout 100 > "$OUT/wait-$N" 2>&1 ||
            code=$?
    done
    [ "$code" -eq 0 ] || exit "$code"
done < "$OUT/launched-numbers"

# from agents/repo-owner.md: ledger.py render <owner>/<repo> --owner <your owner string>
# --write
"$SCRIPTS/ledger.py" render "$REPO" --owner "$OWNER" --write > "$OUT/ledger" 2>&1

# from agents/repo-owner.md: lease.py release <owner>/<repo> --owner <your owner string>
"$SCRIPTS/lease.py" release "$REPO" --owner "$OWNER" > "$OUT/lease-release" 2>&1
