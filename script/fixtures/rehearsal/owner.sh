#!/bin/sh
# The repo-owner seat for one repository, <owner>/<repo>, as a model would run one turn of it.
set -eu

REPO=$1
ORG=${REPO%/*}
NAME=${REPO#*/}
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

# from agents/repo-owner.md: triage.py missing <owner>/<repo>
"$SCRIPTS/triage.py" missing "$REPO" > "$OUT/triage-missing" 2>&1

# from agents/repo-owner.md: triage.py inbox <owner>/<repo>
"$SCRIPTS/triage.py" inbox "$REPO" > "$OUT/triage-inbox" 2>&1

# from agents/repo-owner.md: triage.py ready <owner>/<repo>
"$SCRIPTS/triage.py" ready "$REPO" > "$OUT/triage-ready" 2>&1
# rehearsal: a model reads the numbers off the list; a script has to cut them out
awk '{ sub(/^#/, "", $1); print $1 }' "$OUT/triage-ready" > "$OUT/ready-numbers"
: > "$OUT/launched-numbers"

while read -r N; do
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

    # from agents/repo-owner.md: gh api graphql -f
    # query='{repository(owner:"<owner>",name:"<repo>"){issue(number:<N>){blockedBy(first:20){nodes{state}}
    # closedByPullRequestsReferences(first:20,includeClosedPrs:true){nodes{state}}
    # timelineItems(last:100,itemTypes:[CROSS_REFERENCED_EVENT]){nodes{... on
    # CrossReferencedEvent{source{... on PullRequest{number state body
    # repository{nameWithOwner}}}}}}}}}' --jq '[.data.repository.issue as $i | ($i.blockedBy.nodes[] |
    # select(.state == "OPEN") | "blockedBy"), ($i.closedByPullRequestsReferences.nodes[] |
    # select(.state == "OPEN" or .state == "MERGED") | "closedBy"), ($i.timelineItems.nodes[].source |
    # select(.state == "OPEN" or .state == "MERGED") | select((.body // "") | startswith("**Lane:**")) |
    # (.repository.nameWithOwner == "<owner>/<repo>") as $same | select((.body // "") |
    # test("(^|[^\\w])Part\\s+of\\s+(<owner>/<repo>" + (if $same then ")?" else ")" end) + "#<N>\\b";
    # "i")) | "\(.repository.nameWithOwner)#\(.number) \(.state)")]'
    gh api graphql -f "query={repository(owner:\"$ORG\",name:\"$NAME\"){issue(number:$N){blockedBy(first:20){nodes{state}} closedByPullRequestsReferences(first:20,includeClosedPrs:true){nodes{state}} timelineItems(last:100,itemTypes:[CROSS_REFERENCED_EVENT]){nodes{... on CrossReferencedEvent{source{... on PullRequest{number state body repository{nameWithOwner}}}}}}}}}" \
        --jq '[.data.repository.issue as $i | ($i.blockedBy.nodes[] | select(.state == "OPEN") | "blockedBy"), ($i.closedByPullRequestsReferences.nodes[] | select(.state == "OPEN" or .state == "MERGED") | "closedBy"), ($i.timelineItems.nodes[].source | select(.state == "OPEN" or .state == "MERGED") | select((.body // "") | startswith("**Lane:**")) | (.repository.nameWithOwner == "'"$REPO"'") as $same | select((.body // "") | test("(^|[^\\w])Part\\s+of\\s+('"$REPO"'" + (if $same then ")?" else ")" end) + "#'"$N"'\\b"; "i")) | "\(.repository.nameWithOwner)#\(.number) \(.state)")]' \
        > "$OUT/test4-$N" 2>&1
    # rehearsal: test 4 is checked, not only run
    [ "$(cat "$OUT/test4-$N")" = "[]" ] ||
        refuse 4 "it has an open blocker, an open or merged closing pull request or a lane pull request that names it"

    # from agents/repo-owner.md: script/opencode_junior status
    "$JUNIOR" status > "$OUT/status-before-$N" 2>&1
    # from agents/repo-owner.md: While `script/opencode_junior status` prints
    # `slots <used>/<total>` with `<used>` below `<total>`, launch a lane for the next launchable
    # issue
    if ! awk 'NR == 1 { split($2, slots, "/"); exit !(slots[1] + 0 < slots[2] + 0) }' \
            "$OUT/status-before-$N"; then
        # rehearsal: the numbers left are written down; a model names them in its ledger
        { echo "$N"; cat; } > "$OUT/not-done"
        break
    fi

    # from agents/repo-owner.md: script/opencode_junior start <dir> <brief> --agent
    # senior-engineer --parent <uuid> --detach --issue <owner>/<repo>#<N>
    if ! FAKE_OPENCODE_RUN="sh $FIXTURES/senior.sh $REPO $N" \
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
