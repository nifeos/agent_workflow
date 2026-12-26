#!/bin/sh
# The shepherd that `script/review_wait` wakes for one pull request, <owner>/<repo>#<N>, as a model
# would run it: it routes the answered review wait to a fresh senior.
set -eu

TARGET=$1
REPO=${TARGET%#*}
PR=${TARGET#*#}
OUT="$REHEARSAL_DIR/out/$REHEARSAL_SEAT"
# rehearsal: the directory the session started in, as a model reads it
ROOT=$(pwd)

finish() {
    code=$?
    echo "$code" > "$OUT/shepherd.code"
    touch "$FAKE_OPENCODE_RUN_DONE"
}
trap finish EXIT

# rehearsal: a shepherd reads its ID from the Agent line of its brief, found here in the ledger
AGENT=$("$ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "agent" { print $2; exit }')
echo "$AGENT" > "$OUT/shepherd-agent"

# from agents/shepherd.md: review-ended <owner>/<repo>#<N> landed <url>
printf '%s\n' "$FAKE_OPENCODE_PROMPT" | grep '^review-ended ' > "$OUT/shepherd-brief"
[ "$(grep -c . "$OUT/shepherd-brief")" -eq 1 ] || exit 1
read -r WORD NAMED STATE URL < "$OUT/shepherd-brief"
[ "$WORD $NAMED $STATE" = "review-ended $TARGET landed" ] && [ -n "$URL" ] || exit 1

# rehearsal: the lane released its owner line before it ended, so there is nothing to release
gh pr view "$PR" -R "$REPO" --json body --jq .body > "$OUT/shepherd-body"
head -n 1 "$OUT/shepherd-body" | grep -q '\*\*Owner:\*\* `none`' || exit 1

# from script/agent_id: script/agent_id new --parent <its own uuid> --line
# rehearsal: the shepherd's queued start is not rehearsed, and `selftest_shepherd_seniors` covers
# it, so the shepherd mints the child's ID and runs the returning senior as its own child process
"$ROOT/script/agent_id" new --parent "$AGENT" --harness opencode --agent-type senior-engineer \
    --line > "$OUT/returning-brief"
# from agents/shepherd.md: final-review <review URL> <owner>/<repo>#<N>
printf 'final-review %s %s\n' "$URL" "$TARGET" >> "$OUT/returning-brief"

sh "$ROOT/script/fixtures/rehearsal/returning.sh" "$OUT/returning-brief"
