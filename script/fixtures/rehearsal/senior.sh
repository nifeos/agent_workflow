#!/bin/sh
# One senior-engineer lane, <owner>/<repo> <N> [<N>...], as a model would run it, up to the merge,
# or up to a refused final review when REHEARSAL_REVIEW is set. The first <N> names the lane; the
# others are the rest of its bundle.
set -eu

REPO=$1
shift
N=$1
ISSUES=$*
OUT="$REHEARSAL_DIR/out/$REHEARSAL_SEAT"
# rehearsal: the directory the session started in, as a model reads it
ROOT=$(pwd)

finish() {
    code=$?
    echo "$code" > "$OUT/senior-$N.code"
    touch "$FAKE_OPENCODE_RUN_DONE"
}
trap finish EXIT

# rehearsal: the scenario checks which `gh` a session finds first
command -v gh > "$OUT/gh-senior-$N"

# rehearsal: a lane reads its ID from the Agent line of its brief, which this script is not given
AGENT=$("$ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "agent" { print $2; exit }')
# from skills/queue/senior.md: hostname -s
HOST=$(hostname -s | tr 'A-Z' 'a-z')
OWNER="opencode@$HOST/$AGENT"
BRANCH="rehearsal-$(printf '%s' "$REPO" | tr / -)-$N"
BODY="$OUT/senior-$N.body"
# from skills/queue/senior.md: **Lane:** `<branch>` · **Fleet:** `<host>` · **Owner:** `<owner>` since <UTC time>
{
    printf '**Lane:** `%s` · **Fleet:** `%s` · **Owner:** `%s` since %s\n\n' \
        "$BRANCH" "$HOST" "$OWNER" "$(date -u +%Y-%m-%dT%H:%MZ)"
    # from agents/repo-owner.md: Its pull request has one `Closes #<N>` line for each
    for ISSUE in $ISSUES; do
        printf 'Closes #%s\n' "$ISSUE"
    done
} > "$BODY"

# rehearsal: the lane opens its pull request as a draft, as its definition does
gh pr create -R "$REPO" --draft --head "$BRANCH" \
    --title "Rehearsal: $REPO#$N" --body-file "$BODY" \
    > "$OUT/pr-create-$N" 2>&1
PR=$(sed -n 's#.*/pull/##p' "$OUT/pr-create-$N" | head -1)

# rehearsal: the lane stays in flight until the seat or the scenario lets it go on
end=$(($(date +%s) + 120))
while [ ! -e "$REHEARSAL_DIR/go/all" ] && [ ! -e "$REHEARSAL_DIR/go/${REPO#*/}-$N" ]; do
    [ "$(date +%s)" -lt "$end" ] || exit 1
    sleep 0.1
done

# rehearsal: the scenario asks for the lane that is refused its final reviewer
if [ -n "${REHEARSAL_REVIEW:-}" ]; then
    # rehearsal: the brief of the final review, which a model writes
    printf 'final https://github.com/%s/pull/%s\n' "$REPO" "$PR" > "$OUT/final-brief"

    # from agents/tasks/senior-engineer/specify.md: script/review_wait run <owner>/<repo>#<N> -- start
    # <worktree> <brief-file> --agent pull-request-reviewer --parent <your uuid>
    # --line --timeout 3000
    code=0
    "$ROOT/script/review_wait" run "$REPO#$PR" -- start "$ROOT" "$OUT/final-brief" \
        --agent pull-request-reviewer --parent "$AGENT" \
        --line --timeout 3000 > "$OUT/review-wait-$N" 2> "$OUT/review-wait-error-$N" || code=$?
    # rehearsal: no slot is free, so the review is queued and the exit is 4
    [ "$code" -eq 4 ] || exit 1

    # from agents/tasks/senior-engineer/answer-a-review.md: `WAITING plan-review on <owner>/<repo>#<N>` or
    # `WAITING final-review on <owner>/<repo>#<N>`, releases the owner line (`none`, with the time) and then, unless `review_wait` printed `review-queued`, runs `script/review_wait add <owner>/<repo>#<N> plan|final <worktree> --parent <your uuid>` as its last step, and ends its turn
    printf 'WAITING final-review on %s#%s\n' "$REPO" "$PR" > "$OUT/waiting-$N"
    gh pr comment "$PR" -R "$REPO" --body-file "$OUT/waiting-$N" > "$OUT/pr-comment-$N" 2>&1
    gh pr view "$PR" -R "$REPO" --json body --jq .body > "$BODY"
    sed "1s/\*\*Owner:\*\* \`[^\`]*\` since .*/**Owner:** \`none\` since $(date -u +%Y-%m-%dT%H:%MZ)/" \
        "$BODY" > "$BODY.released"
    gh pr edit "$PR" -R "$REPO" --body-file "$BODY.released" > "$OUT/pr-edit-$N" 2>&1
    exit 0
fi

# from skills/queue/senior.md: gh pr ready <N>
gh pr ready "$PR" -R "$REPO" > "$OUT/pr-ready-$N" 2>&1

# from skills/queue/senior.md: gh pr merge <N> --auto --merge
gh pr merge "$PR" -R "$REPO" --auto --merge > "$OUT/pr-merge-$N" 2>&1
