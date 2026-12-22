#!/bin/sh
# One senior-engineer lane for nifeos/example, as a model would run it, up to the merge.
set -eu

N=$1
OUT="$REHEARSAL_DIR/out"
ROOT="$REHEARSAL_ROOT"
REPO=nifeos/example

finish() {
    code=$?
    echo "$code" > "$OUT/senior-$N.code"
    touch "$FAKE_OPENCODE_RUN_DONE"
}
trap finish EXIT

# rehearsal: both lanes must be running when the seat reads its status
count=0
while [ ! -e "$REHEARSAL_DIR/lanes.go" ]; do
    count=$((count + 1))
    [ "$count" -le 300 ] || exit 1
    sleep 0.1
done

# rehearsal: a lane reads its ID from the Agent line of its brief, which this script is not given
AGENT=$("$ROOT/script/agent_id" show "$FAKE_OPENCODE_SESSION" |
    awk '$1 == "agent" { print $2; exit }')
# from skills/queue/SKILL.md: hostname -s
HOST=$(hostname -s | tr 'A-Z' 'a-z')
OWNER="opencode@$HOST/$AGENT"
BRANCH="rehearsal-nifeos-example-$N"
BODY="$OUT/senior-$N.body"
# from skills/queue/SKILL.md: **Lane:** `<branch>` · **Owner:** `<owner>` since <UTC time>
{
    printf '**Lane:** `%s` · **Owner:** `%s` since %s\n\n' \
        "$BRANCH" "$OWNER" "$(date -u +%Y-%m-%dT%H:%MZ)"
    printf 'Closes #%s\n' "$N"
} > "$BODY"

# rehearsal: the lane opens its pull request as a draft, as its definition does
gh pr create -R "$REPO" --draft --head "$BRANCH" \
    --title "Rehearsal: nifeos/example#$N" --body-file "$BODY" \
    > "$OUT/pr-create-$N" 2>&1
PR=$(sed -n 's#.*/pull/##p' "$OUT/pr-create-$N" | head -1)

# from skills/queue/SKILL.md: gh pr ready <N>
gh pr ready "$PR" -R "$REPO" > "$OUT/pr-ready-$N" 2>&1

# from skills/queue/SKILL.md: gh pr merge <N> --auto --merge
gh pr merge "$PR" -R "$REPO" --auto --merge > "$OUT/pr-merge-$N" 2>&1
