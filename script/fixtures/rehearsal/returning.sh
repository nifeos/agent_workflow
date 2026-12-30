#!/bin/sh
# The senior that returns to an answered final review, <brief>, as a model would run it, up to the
# merge.
set -eu

BRIEF=$1
OUT="$REHEARSAL_DIR/out/$REHEARSAL_SEAT"
# rehearsal: the directory the session started in, as a model reads it
ROOT=$(pwd)

finish() {
    echo "$?" > "$OUT/returning.code"
}
trap finish EXIT

AGENT=$(sed -n 's/^Agent: \([^ ]*\) .*/\1/p' "$BRIEF")
[ -n "$AGENT" ] || exit 1
echo "$AGENT" > "$OUT/returning-agent"
# from agents/tasks/senior-engineer/answer-a-review.md: final-review <review URL> <owner>/<repo>#<N>
URL=$(awk '$1 == "final-review" { print $2; exit }' "$BRIEF")
TARGET=$(awk '$1 == "final-review" { print $3; exit }' "$BRIEF")
[ -n "$URL" ] && [ -n "$TARGET" ] || exit 1
REPO=${TARGET%#*}
PR=${TARGET#*#}
BODY="$OUT/returning.body"

# owner_line <owner>: set the owner in the first line of the body, with the time
owner_line() {
    gh pr view "$PR" -R "$REPO" --json body --jq .body > "$BODY"
    sed "1s|\*\*Owner:\*\* \`[^\`]*\` since .*|**Owner:** \`$1\` since $(date -u +%Y-%m-%dT%H:%MZ)|" \
        "$BODY" > "$BODY.new"
    gh pr edit "$PR" -R "$REPO" --body-file "$BODY.new" >> "$OUT/returning-edits" 2>&1
}

# from skills/queue/senior.md: hostname -s
HOST=$(hostname -s | tr 'A-Z' 'a-z')
# rehearsal: the returning senior takes the lane before any edit, as its definition does
owner_line "opencode@$HOST/$AGENT"

# rehearsal: a model reads the review at the URL; this one has no finding to answer
gh api --paginate --slurp "repos/$REPO/pulls/$PR/reviews" > "$OUT/returning-reviews"
jq -e --arg url "$URL" 'any(.[][]; .html_url == $url)' "$OUT/returning-reviews" \
    > "$OUT/returning-found"

# from agents/tasks/senior-engineer/specify.md: Code review: <the review's URL>; each finding answered.
gh pr view "$PR" -R "$REPO" --json body --jq .body > "$BODY"
printf 'Code review: %s; each finding answered.\n' "$URL" >> "$BODY"
gh pr edit "$PR" -R "$REPO" --body-file "$BODY" >> "$OUT/returning-edits" 2>&1

# from skills/queue/senior.md: gh pr ready <N>
gh pr ready "$PR" -R "$REPO" > "$OUT/returning-ready" 2>&1

# from skills/queue/senior.md: gh pr merge <N> --auto --merge
gh pr merge "$PR" -R "$REPO" --auto --merge > "$OUT/returning-merge" 2>&1

# from agents/tasks/senior-engineer/ready-and-arm.md: Release the lane (owner `none`, with the time) as the last edit
# to the body
owner_line none
