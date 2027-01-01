#!/bin/sh
# The senior-engineer with a helper server in `script/rehearsal`, run as
# `sh helper-senior.sh <owner>/<repo> <N>`: it takes the lane, runs the plan review, the junior, a
# fix, the final review and the watch through `script/helper`, and releases the lane. As a
# `junior-engineer` it commits one line to `helper-work` instead.
# Name: provisional, minted 2026-12-31 (UTC) by lane/1120-helper-canary.
set -eu

REPO=$1
PR=$2
WORKTREE=$(pwd)
OUT="$REHEARSAL_DIR/out/$REHEARSAL_SEAT"
mkdir -p "$OUT"

finish() {
    code=$?
    echo "$code" > "$OUT/helper.code"
    if [ -n "${FAKE_OPENCODE_RUN_DONE:-}" ]; then
        touch "$FAKE_OPENCODE_RUN_DONE"
    fi
}
trap finish EXIT

# rehearsal: a role reads its type from the Agent line of its brief, found here in the ledger
TYPE=$("$REHEARSAL_ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "type" { print $2; exit }')

if [ "$TYPE" = junior-engineer ]; then
    # rehearsal: the junior commits a file, since the scenario has no model to make a change
    echo "helper junior" >> "$WORKTREE/helper-work"
    git -C "$WORKTREE" add helper-work
    git -C "$WORKTREE" -c user.name=rehearsal -c user.email=rehearsal@example.invalid \
        commit -m "helper junior"
    # rehearsal: the scenario reads the junior's status and session
    "$REHEARSAL_ROOT/script/opencode_junior" status > "$OUT/status-junior" 2>&1
    printf '%s\n' "$FAKE_OPENCODE_SESSION" > "$OUT/junior-session"
    exit 0
fi

# rehearsal: a senior reads its agent id from the ledger
AGENT=$("$REHEARSAL_ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "agent" { print $2; exit }')
# from skills/queue/senior.md: hostname -s
HOST=$(hostname -s | tr 'A-Z' 'a-z')
OWNER="opencode@$HOST/$AGENT"

# rehearsal: take the lane, as the owner line says
gh pr view "$PR" -R "$REPO" --json state,body |
    python3 -c 'import json, sys; sys.stdout.write(json.load(sys.stdin)["body"])' > "$OUT/body"
sed "1s|\*\*Owner:\*\* \`[^\`]*\` since .*|**Owner:** \`$OWNER\` since $(date -u +%Y-%m-%dT%H:%MZ)|" \
    "$OUT/body" > "$OUT/body.owner"
gh pr edit "$PR" -R "$REPO" --body-file "$OUT/body.owner" > "$OUT/pr-edit-take" 2>&1

# rehearsal: the socket of the helper server beside the senior's session
if [ -e "$XDG_CACHE_HOME/agent_workflow/opencode/sessions/$FAKE_OPENCODE_SESSION.helper" ]; then
    echo yes > "$OUT/socket"
else
    echo no > "$OUT/socket"
fi

call() {
    name=$1
    shift
    code=0
    "$@" > "$OUT/$name.out" 2> "$OUT/$name.err" || code=$?
    echo "$code" > "$OUT/$name.code"
    [ "$code" -eq 0 ] || exit 1
}

# from agents/tasks/senior-engineer/specify.md: script/helper review plan <owner>/<repo>#<N> <worktree>
call plan "$REHEARSAL_ROOT/script/helper" review plan "$REPO#$PR" "$WORKTREE"

printf 'Carry out the work.\n' > "$OUT/junior.md"
# from agents/tasks/senior-engineer/hand-off.md: script/helper junior <owner>/<repo>#<N> <worktree> <brief-file>
call junior "$REHEARSAL_ROOT/script/helper" junior "$REPO#$PR" "$WORKTREE" "$OUT/junior.md"

printf 'Apply the fix.\n' > "$OUT/fix.md"
# from agents/tasks/senior-engineer/judge.md: script/helper fix <owner>/<repo>#<N> <worktree> <message-file>
call fix "$REHEARSAL_ROOT/script/helper" fix "$REPO#$PR" "$WORKTREE" "$OUT/fix.md"

# from agents/tasks/senior-engineer/judge.md: script/helper review final <owner>/<repo>#<N> <worktree>
call final "$REHEARSAL_ROOT/script/helper" review final "$REPO#$PR" "$WORKTREE"

# from skills/queue/senior.md: gh pr ready <N>
gh pr ready "$PR" -R "$REPO" > "$OUT/pr-ready" 2>&1
# from skills/queue/senior.md: gh pr merge <N> --auto --merge
gh pr merge "$PR" -R "$REPO" --auto --merge > "$OUT/pr-merge" 2>&1
# from agents/tasks/senior-engineer/ready-and-arm.md: script/helper watch <owner>/<repo>#<N> <worktree>
call watch "$REHEARSAL_ROOT/script/helper" watch "$REPO#$PR" "$WORKTREE"
if ! grep -q "^merged $REPO#$PR " "$OUT/watch.out"; then
    exit 1
fi

# rehearsal: release the lane, owner none with the time
gh pr view "$PR" -R "$REPO" --json state,body |
    python3 -c 'import json, sys; sys.stdout.write(json.load(sys.stdin)["body"])' > "$OUT/body"
sed "1s|\*\*Owner:\*\* \`[^\`]*\` since .*|**Owner:** \`none\` since $(date -u +%Y-%m-%dT%H:%MZ)|" \
    "$OUT/body" > "$OUT/body.released"
gh pr edit "$PR" -R "$REPO" --body-file "$OUT/body.released" > "$OUT/pr-edit-release" 2>&1
exit 0
