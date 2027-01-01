"""Find the end of each chain of blockers from an issue that a seat waits on.

THE RULE. `chain_ends(items, graph, taken)` returns a dict from the end of each chain, in lower
case, to the tuple of the issues between it and the item named, in lower case, that item included
and the end left out, in the order walked. It is what a pass computes for the pass that seats an
owner for an issue an open pull request waits for: it walks the chain of blockers from that issue
to the issue at its end, which has no blocker in the graph. `items` is the list of refs the pass
asks about. `graph` is what `deps.waiting_graph` gives: `issues`, keyed by the lower-case ref, each
issue carrying `accepted`, and `edges`, the sorted list of `(blocker, blocked, native)` triples,
where an edge means that `blocker` blocks `blocked`. A missing `issues` or a missing `edges` reads
as empty, and the refs of `edges` are lowered before they are compared. `taken(key, issue)` is
called with the lower-case ref and the graph's issue dict, and a true answer means that somebody
works on it and its own pull request says what it waits for. Each item is walked in sorted order,
compared in lower case and once each, to the issues that block it, taking the blockers of one
issue from `graph['edges']` in the edges' order: an item that is not an open, accepted issue of
the graph stops that walk with no end, and so does one for which `taken` holds; each issue is
walked once across the whole call, so a circle yields no end, and an issue that has blockers in
the graph is never an end, whatever their state; an issue with no blocker in the graph is an end,
and the first walk that reaches it records `end -> between`, where `between` is the tuple of the
lower-case keys walked from the item down to but not including the end, empty when the item itself
has no blocker; if an issue has several blockers, they are followed in the edges' order, and each
chain that reaches an end is recorded. `script/orchestrator_pass.py` (`Round.waited_for`) calls
it, and the limitations under BUGS that speak of a pass or a seat are those of that caller.

WHAT IS LEFT ALONE. It reads no GitHub and changes no pass behavior by itself. The seat still goes
through the launcher and the same launchable tests. An open pull request that is waited for needs
nothing new. An issue with the label `security` is an end like any other, since a seat starts it
like any other (`script/orchestrator_pass.py`, BUGS). A taken issue and a circle are left alone.

BUGS. An owner that already runs in the repository is not told, so the issue waits until that seat
ends. A repository of `seat_skip` is seated only for a due `main-red` issue, so a blocker there
gets no lane from a seat and the standing list shows the pull request. A pass that reads no board
(no slot, or no senior that ended here in 24 hours) starts nothing for a blocker. An untriaged
blocker with a missing field starts nothing until an issue-triager fills its fields and a later
pass labels it. An issue behind a circle is started although the circle still stands. The wait of
a lane that wrote a later comment without a `WAITING` line still counts. An issue whose only open
blocker is not accepted has no edge in the graph, so it is an end. `chain_ends` does not show that
it waits, and the caller's launchable tests decide.

Name: provisional, `script/orchestrator_blockers.py` and `chain_ends`, minted 2026-12-28 (UTC) in
[#843](https://github.com/nifeos/agent_workflow/issues/843).
"""


def chain_ends(items, graph, taken):
    issues = graph.get('issues') or {}
    edges = graph.get('edges') or []
    blockers_of = {}
    for blocker, blocked, _native in edges:
        blockers_of.setdefault(blocked.lower(), []).append(blocker.lower())
    ends = {}
    walked = set()

    def walk(key, between):
        if key in walked:
            return
        walked.add(key)
        issue = issues.get(key)
        if issue is None or not issue.get('accepted'):
            return
        if taken(key, issue):
            return
        blockers = blockers_of.get(key)
        if not blockers:
            ends.setdefault(key, between)
            return
        for blocker in blockers:
            walk(blocker, between + (key,))

    seen_items = set()
    for item in sorted(items, key=str.lower):
        key = item.lower()
        if key in seen_items:
            continue
        seen_items.add(key)
        walk(key, ())
    return ends
