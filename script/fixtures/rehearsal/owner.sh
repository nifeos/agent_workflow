#!/bin/sh
# The repo-owner seat for nifeos/example, as a model would run one turn of it.
set -eu

OUT="$REHEARSAL_DIR/out"
ROOT="$REHEARSAL_ROOT"
SCRIPTS="$ROOT/agents/repo-owner/scripts"
JUNIOR="$ROOT/script/opencode_junior"
FIXTURES="$ROOT/script/fixtures/rehearsal"
REPO=nifeos/example

finish() {
    code=$?
    echo "$code" > "$OUT/owner.code"
    touch "$FAKE_OPENCODE_RUN_DONE"
}
trap finish EXIT

# refuse <test> <what>: one line on stderr and in out/owner.err, then exit 1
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
    gh api graphql -f "query={repository(owner:\"nifeos\",name:\"example\"){issue(number:$N){blockedBy(first:20){nodes{state}} closedByPullRequestsReferences(first:20,includeClosedPrs:true){nodes{state}} timelineItems(last:100,itemTypes:[CROSS_REFERENCED_EVENT]){nodes{... on CrossReferencedEvent{source{... on PullRequest{number state body repository{nameWithOwner}}}}}}}}}" \
        --jq '[.data.repository.issue as $i | ($i.blockedBy.nodes[] | select(.state == "OPEN") | "blockedBy"), ($i.closedByPullRequestsReferences.nodes[] | select(.state == "OPEN" or .state == "MERGED") | "closedBy"), ($i.timelineItems.nodes[].source | select(.state == "OPEN" or .state == "MERGED") | select((.body // "") | startswith("**Lane:**")) | (.repository.nameWithOwner == "nifeos/example") as $same | select((.body // "") | test("(^|[^\\w])Part\\s+of\\s+(nifeos/example" + (if $same then ")?" else ")" end) + "#'"$N"'\\b"; "i")) | "\(.repository.nameWithOwner)#\(.number) \(.state)")]' \
        > "$OUT/test4-$N" 2>&1
    # rehearsal: test 4 is checked, not only run
    [ "$(cat "$OUT/test4-$N")" = "[]" ] ||
        refuse 4 "it has an open blocker, an open or merged closing pull request or a lane pull request that names it"

    # from agents/repo-owner.md: script/opencode_junior status
    "$JUNIOR" status > "$OUT/status-before-$N" 2>&1

    # from agents/repo-owner.md: script/opencode_junior start <dir> <brief> --agent
    # senior-engineer --parent <uuid> --detach --issue <owner>/<repo>#<N>
    FAKE_OPENCODE_RUN="sh $FIXTURES/senior.sh $N" \
    FAKE_OPENCODE_RUN_DONE="$OUT/senior-$N.done" \
    FAKE_OPENCODE_SAY=done \
        "$JUNIOR" start "$ROOT" "$REHEARSAL_DIR/lane-brief.md" \
            --agent senior-engineer --parent "$AGENT" --detach \
            --issue "$REPO#$N" > "$OUT/start-$N" 2>&1
    SESSION=$(awk '$1 == "session" { print $2; exit }' "$OUT/start-$N")
    echo "$SESSION" > "$OUT/lane-$N.session"
done < "$OUT/ready-numbers"

# from agents/repo-owner.md: script/opencode_junior status
"$JUNIOR" status > "$OUT/both-lanes" 2>&1
# rehearsal: lets the lanes go on once both are counted; no definition holds a lane back
touch "$REHEARSAL_DIR/lanes.go"

while read -r N; do
    # from agents/repo-owner.md: script/opencode_junior wait <session> --timeout
    # 3000
    "$JUNIOR" wait "$(cat "$OUT/lane-$N.session")" --timeout 60 > "$OUT/wait-$N" 2>&1
done < "$OUT/ready-numbers"

# from agents/repo-owner.md: ledger.py render <owner>/<repo> --owner <your owner string>
# --write
"$SCRIPTS/ledger.py" render "$REPO" --owner "$OWNER" --write > "$OUT/ledger" 2>&1

# from agents/repo-owner.md: lease.py release <owner>/<repo> --owner <your owner string>
"$SCRIPTS/lease.py" release "$REPO" --owner "$OWNER" > "$OUT/lease-release" 2>&1
