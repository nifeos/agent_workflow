#!/usr/bin/env python3
"""The host's owner: admit sessions, queue requests, remediate the disk, read the credit.

`script/opencode_junior` imports this module through `load_orchestrator()`; it is not a command.

THE POLICY. `POLICY_ENV` (`AGENT_WORKFLOW_ORCHESTRATOR`) names an explicit TOML path. When the
variable is unset, the policy is `$XDG_CONFIG_HOME/agent_workflow/orchestrator.toml`, with
`~/.config` when `XDG_CONFIG_HOME` is unset or empty. A policy that is absent falls back to
`DEFAULTS` and says so once on stderr. A found file overlays `DEFAULTS` key by key; an unknown
section or key, or a value of the wrong type or range, is refused. The keys are `slots`,
`per_owner`, `disk_floor_gb`, `reserve_usd`, `claude_seniors`,
`claude_standard_until`, `claude_week_limit`, `claude_week_reset`,
`claude_seniors_at_limit`, `flash_host`, `run_memory`, `helpers_per_slot`,
`prune_command`, `starts_per_day`, `seat_first`, `seat_skip`, `seats_max`, `new_work_status`,
`start_backlog`, `start_blockers_in_seat_skip`, `help_waits` and `session_tokens`; `load_policy` adds `source`, the path it read or
`built-in-defaults`. The retired keys `order` and `minutes_per_rank` in `[queue]` are accepted,
ignored whatever their value, and named in one line on stderr when `announce` is true:
`orchestrator: ignoring [queue] order and minutes_per_rank; the order of work is fixed
(skills/queue/order-of-work.md)`. They are not in the flat policy.

The retired `[host]` keys `unfinished_limit` and `unfinished_exempt` are accepted, ignored
whatever their value, and named in one line on stderr when `announce` is true: the slots bound
the work.

`[host]` `claude_seniors` is an integer at least 0 and is 0 when absent, from `CAP_DEFAULTS`. Over
0 it bounds the live Claude seniors (Sonnet and Opus together) on the host, and a pass rests its
Claude Sonnet starts for 60 minutes after the Claude subscription refused one
(`script/orchestrator_sonnets.py`, "A REFUSAL BY THE SUBSCRIPTION"); 0 (absent) leaves Sonnet
starts unbounded as today and no Opus senior runs. While the Claude week limit applies the bound
is `claude_seniors_at_limit` instead, and the refusal rest applies over a `claude_seniors` of 0
too. A checkout older than the key refuses a whole policy file that holds
it (`unknown key`), so a person adds it only once every checkout on the host that starts runs has
this code, and takes it out before one goes back behind it. The name `claude_seniors` is
provisional, minted 2026-12-23 (UTC) in nifeos/agent_workflow#495.

`[host]` `claude_week_limit` is a number at least 0 and is `0.90` when absent, from
`CAP_DEFAULTS`. From that share of the Claude week on, a pass and `script/review_wait` start a
Claude review or a Claude Sonnet senior only for urgent work, a repair of a red `main`, and
security work whose issue is urgent or high (`script/claude_week.py`). `claude_week_reset` is the
UTC time of the reset, of the form `2027-01-02T00:00:00Z`, or None when absent; a usage record
read before a reset that has passed counts as old. `claude_seniors_at_limit` is an integer at
least 0 and is 1 when absent: the most live Claude seniors while the week limit applies, 0
starting none while limited. A checkout older than one of these keys refuses a whole policy file
that holds it (`unknown key`), so a person adds it only once every checkout on the host that
starts runs has this code, and takes it out before one goes back behind it. The names
`claude_week_limit`, `claude_week_reset` and `claude_seniors_at_limit` are provisional, minted
2026-12-30 (UTC) by lane/1092-claude-usage-limit in nifeos/agent_workflow#1092.

`[host]` `claude_standard_until` is a UTC time of the form `2027-01-03T23:00:00Z`, and it is None
when absent, from `CAP_DEFAULTS`. Absent is off, and a time in the past means off. It is read and
starts nothing (nifeos/agent_workflow#556). A checkout older than the key refuses a
whole policy file that holds it (`unknown key`), so a person adds it only once every checkout on
the host that starts runs has this code, and takes it out before one goes back behind it. The name
`claude_standard_until` is provisional, minted 2026-12-25 (UTC) in nifeos/agent_workflow#556.

`[host]` `flash_host` names what on the Vercel AI Gateway serves both Flash models: a key of
`FLASH_HOSTS`, which gives the hosts it allows. It is `token-pass` when absent, from
`CAP_DEFAULTS`: the Token Pass alone. Each other value spends prepaid AI Gateway Credits. Any
value outside `FLASH_HOSTS` makes the whole policy file bad. A checkout older than the key refuses
a whole policy file that holds it (`unknown key`), so a person adds it only once every checkout on
the host that starts runs has this code, and takes it out before one goes back behind it. The name
`flash_host`, its values and `FLASH_HOSTS` are provisional, minted by lane/429-provider-setting.

`[host]` `run_memory` is the most memory that one run of the launcher may use, a size such as `16G`
or `512M` in units of 1024 (`MemoryMax` of systemd), and is `16G` when absent, from `CAP_DEFAULTS`.
A checkout older than the key refuses a whole policy file that holds it (`unknown key`), so a person
adds it only once every checkout on the host that starts runs has this code, and takes it out before
one goes back behind it. The name `run_memory` is provisional, minted 2026-12-28 (UTC) by
lane/629-run-memory-limit.

`[host]` `helpers_per_slot` is an integer at least 0 and is 2 when absent, from `CAP_DEFAULTS`.
Over 0 a detached senior gets a helper server beside its session and may run reviews, juniors,
fixes and watches in its slot (`script/helper`, README "Helpers in a slot"). The fleet runs with
helper servers on, and a host turns them off with `helpers_per_slot = 0`. A checkout older than
the key refuses a whole policy
file that holds it (`unknown key`), so a person adds it only once every checkout on the host that
starts runs has this code, and takes it out before one goes back behind it. The name
`helpers_per_slot` is provisional, minted 2026-12-29 (UTC) by lane/772-slot-is-an-issue.

`[pass]` `starts_per_day` is read by `script/orchestrator pass` and `chain`, is an integer at least 0
(0 means that neither starts anything) and is 200 when absent, from `PASS_DEFAULTS`. It counts the
starts that passes and chains made in the last 24 hours. It does not count what a started run starts
in turn itself, nor a start that a person makes, so it stops a loop that runs away and is not a
budget. Passes seat
no owner once 80 percent of it is used ("THE SEATS" in script/orchestrator_pass.py). It is 200
because the 24 hours before it was chosen had 99 senior runs and 65 owner seats on one host, about
165 starts that passes would make. A launcher from a checkout older than the one that added
`[pass]` refuses a policy file that holds it (`unknown section`), so a person adds the section only
after the checkout that the fleet runs from has this key. The names `starts_per_day` and `[pass]`
are provisional.

`[pass]` `seat_first`, `seat_skip` and `seats_max` are read by `script/orchestrator pass`, for the
repository owners it seats, from `PASS_DEFAULTS`. `seat_first` and `seat_skip` are lists of
`<owner>/<repo>` strings, compared without case, and are `[]` when absent: a pass seats the
repositories of `seat_first` before the others, in that order, save a repository with a due
`main-red` issue, which comes before them, and one with an issue that open pull requests wait for,
which comes after it, and seats none of `seat_skip`, which wins over
`seat_first`, save for a due `main-red` issue, which gets a seat that starts that lane alone.
`seat_skip` keeps passes from seating there otherwise, and the issue-start step does not read it
(it covers every repository of both organizations; nifeos/agent_workflow#943).
The launcher does not read it, so a start by hand is not refused for it.
`script/opencode_junior status --line` leaves the repositories of `seat_skip` out of its launchable
count.
`seats_max` is an integer at least 0 (0 seats nobody) and is no limit when absent: a pass starts no
seat while that many run or are queued on the host, whoever started them. A launcher and a pass from
a checkout older than the one that added these keys refuse a policy file that holds one (`unknown
key`), so a person adds them only once every checkout on the host that starts runs has this code,
and takes them out again before one goes back behind it.

`[pass]` `new_work_status` is read by `script/orchestrator pass` alone. It is the address of the
gateway's status, a string that starts with `http://` or `https://` and has a host, and is no
address when absent, from `PASS_DEFAULTS`: a pass then asks nothing. With one, a pass can hold back
new work while the gateway says that only a dearer route is open ("NEW WORK" in
script/orchestrator_pass.py). A launcher and a pass from a checkout older than the key refuse a
policy file that holds it (`unknown key`), so a person adds it only once every checkout that the
host runs from has this code, and takes it out before one goes back behind it.

`[pass]` `start_backlog` is read by `script/orchestrator pass` and the launcher's issue proof. It
is true when absent, from `PASS_DEFAULTS`, and false keeps issues whose status is `Backlog` from
starting. It is the switch for nifeos/agent_workflow#853 part 6 once the open issues are sorted. A
checkout from before the key refuses the whole file (`unknown key`) as with the other pass keys.
The name is provisional, minted 2026-12-29 (UTC) in nifeos/agent_workflow#943.

`[pass]` `start_blockers_in_seat_skip` is read by `script/orchestrator pass` alone. It is false
when absent, from `PASS_DEFAULTS`, and true lets a pass start directly, as a blocker of open work,
an issue in a repository that `seat_skip` lists. The ruling on nifeos/agent_workflow#872 chose it
over ignoring `seat_skip` on every host or keeping the list always. A checkout from before the key
refuses the whole file (`unknown key`) as with the other pass keys. The name is provisional, minted
2027-01-01 (UTC) in nifeos/agent_workflow#872.

`[host]` `help_waits` is read by `script/helper help` alone. It is false when absent, from
`CAP_DEFAULTS`, and true lets the owner of a slot help the item its issue waits for, by the rules of
nifeos/agent_workflow#896. A checkout older than the key refuses a whole policy file that holds it
(`unknown key`). The name is provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896.

`[budget]` `session_tokens` is the most weighted input-equivalent tokens that one opencode session
with the sessions below it, or one Claude Code session, may use over all its runs, with the input,
output, reasoning, cache read and cache write tokens weighed at the fleet model's Token Pass
list-price ratios (input and cache write 1, output and reasoning 4, cache read 0.02). The launcher
ends either run when it passes the ceiling, and refuses `continue` and `hand-off` of an opencode
session over the ceiling; a Claude Code session is never continued. The default 150000000 is about
$22.50 at the fleet model's Token Pass list
prices. It is an integer at least 1 and is 150000000 when absent, from `BUDGET_DEFAULTS`. On one
host's store 8 of 3778 launched sessions from 2026-12-13 to 2026-12-26 passed 150000000 as a raw
sum of the five counts with the sessions below them counted (0.2 percent, and 1 counted alone). A
launcher from a checkout older than the one that added `[budget]` refuses a
whole policy file that holds it (`unknown section`), so a person adds it only once every checkout
on the host that starts runs has this code, and takes it out before one goes back behind it.

`[budget]` `call_seconds` is the limit in seconds of a short call in a Flash session, 110 when
absent, from `BUDGET_DEFAULTS`; 0 turns short calls off. A checkout that knows `[budget]` and not
this key refuses the whole file (`unknown key`), so a person adds it only once every checkout on
the host that starts runs has this code. The default needs no line in a policy file, and 0 is the
way back if seniors end their turn instead of calling again.

Name: provisional, `starts_per_day`, minted 2026-12-22 (UTC) by lane/388-orchestrator-pass;
`seat_first`, `seat_skip` and `seats_max`, minted 2026-12-23 (UTC) by lane/388-pass-seat-policy;
`new_work_status`, minted 2026-12-26 (UTC) by lane/696-hold-new-work; `start_backlog`, minted
2026-12-29 (UTC) in nifeos/agent_workflow#943; `start_blockers_in_seat_skip`, minted
2027-01-01 (UTC) in nifeos/agent_workflow#872; `help_waits`, minted 2027-01-01 (UTC) in
nifeos/agent_workflow#896; `[budget]` and
`session_tokens`, minted 2026-12-26 (UTC) by lane/375-spend-limits; `call_seconds`, minted
2026-12-29 (UTC) by lane/763-short-calls; `SHUTDOWN_REASON`,
`set_shutdown`, `stopped_reason` and the gate key `reason` with its value `shutdown`, minted
2026-12-29 (UTC) by lane/849-shutdown; `REVIEW_RANK_DEFAULT`, `REVIEW_RANK_MAX`, `review_rank` and
`set_review_ranks`, minted 2026-12-29 (UTC) by lane/952-review-queue-rank in
nifeos/agent_workflow#952, are removed by nifeos/agent_workflow#979, which adds `RETIRED_QUEUE_KEYS`,
`queue_item`, `review_item`, `set_order_fields` and `behind_queue`, and gives the order to
`script/order_of_work.py` and `skills/queue/order-of-work.md`.

THE STATE. `default_state_path()` is `$XDG_STATE_HOME/agent_workflow/orchestrator.json`, else
`~/.local/state/agent_workflow/orchestrator.json`. Every read-modify-write holds an exclusive
`fcntl.flock` on `orchestrator.json.lock` beside it. The directory is created 0700 and the files
0600; `save_state` writes atomically through a temporary file and `os.replace`. The state is
`{"rows": [...], "queue": [...], "last_prune": null-or-object}`. `gate` is absent until it is
first set, and an object after that; a null one refuses, as THE GATE says. `reviews` is absent
until it is first written, and a list after that, as THE REVIEWS says; an entry of it has
`failed_at` once a run of it has failed. `kept` is `{"slots": <integer over 0>, "at": <time>}`,
the slots kept for the work that waits, and is absent when nothing is kept. A row is
`{"session", "owner", "lane", "started", "heartbeat", "pid"}`; a queue entry is `{"requested",
"owner", "lane", "args"}`, where `args` holds what a `start` needs to run again. `helpers` is
absent until it is first written, and a list of rows with one more key, `slot`, the session whose
slot the helper runs in. It is not part of `rows`, so every count of slots and of `per_owner` stays
as it is. The row of `rows` is the record of one slot: `started` is when it took the slot, and its
issue, owner, present step and helper are read from the row, the session state beside it and
`helpers`. `waiting` is absent until it is first written, and a list after that of the issues that
wait outside the factory, one record each: `{"issue", "owner", "session", "worktree",
"pull_request", "wait", "since"}`, where `wait` is `{"kind", "target", "date"}` with `kind` one of
`WAIT_KINDS`, and `since` is the UTC time the wait began. `waiting(state)` gives the list,
`wait_text(wait)` its words for status, `waiting_for(state, pull_request, issue, sessions)` the
first record that matches any of them, `add_waiting(path, record)` appends a record and removes the
row of its session in the same write, freeing the slot, and `remove_waiting(path, issue, session)`
takes a record away. None of them refuses a closed gate, since giving up a slot starts nothing.
`lost` is absent until first written, and a map from the lower-case issue or pull request to
`{"count", "keys", "notified", "claim"}`: the losses of a slot's owner, each loss keyed by its
session, runs, start and launcher pid, its outcome in `keys`, and the claim of the starter that is
picking it up. `script/orchestrator_lost.py` owns it; a third loss goes to the maintainer instead
of a fourth start.
Name: provisional, `ISSUE_FORM`, `WAIT_KINDS`, `WAIT_REFUSED`, `waiting`, `wait_text`,
`waiting_for`, `add_waiting` and `remove_waiting`, minted 2026-12-31 (UTC) by lane/893-slot-record. `taken` is absent until it is first written, and a list after that of
the items that a slot holds while it helps its issue: `{"item", "session", "owner", "kind",
"since"}`, where `kind` is `issue` or `pull_request`. `taken(state)` gives the list, `taken_for`
the first record matching an item or a session, `add_taken(path, record)` appends one under the
lock and refuses a malformed one, and `remove_taken(path, item, session)` removes a matching
record. Name: provisional, `taken`, `taken_for`, `add_taken` and `remove_taken`, minted 2027-01-01
(UTC) in nifeos/agent_workflow#896.
The state key `lost`, `script/orchestrator_lost.py` and its names are provisional, minted
2027-01-01 (UTC) by lane/894-lost-sessions. The `replace_session` option of `admit` is provisional,
minted 2027-01-01 (UTC) by lane/894-lost-sessions.

THE GATE. `gate(state)` reads the state's `gate`: no key is `(STARTED, None)`, the fleet started.
The value must be an object whose `state` is `STARTED` or `PAUSED` and whose `since` is a
string, and anything else raises `Error`, so a damaged or newer state refuses. `refuse_closed`
raises `GateClosed` unless the fleet is started, naming the command a person runs to open it.
`require_open(path)` reads a snapshot of `path` and refuses it. `set_gate(word, path)` writes
`{"state": word, "since": utc_now()}` under the lock and returns `(word, since, changed)`, keeping
the time and writing nothing when the state already names that word. `admit` and `drain` refuse a
closed gate right after they load the state, before they reclaim, queue or save anything, so a start
refused while the fleet is paused is not queued.

A stopped fleet is a paused fleet with a mark: the gate is `{"state": "paused", "since": ...}` with
`"stopped": <time>` beside them. `set_stopped(path)` writes it, for `script/orchestrator stop`, and
returns that time: over a pause it keeps `since`, and over a stop it writes nothing. `set_gate`
keeps the mark when it pauses a stopped fleet and drops it when it starts one.
`stopped_since(state)` gives the time, None without the mark, and an `Error` when the value is not a
string. The mark is not a third word because every reader of the gate then refuses as it does for a
pause, with the same line, and so does a checkout from before the mark, to which a third word is an
unknown gate.

A gate that the host's shutdown closed carries `"reason": "shutdown"` beside `stopped`, which
`set_shutdown(path)` writes, for `script/orchestrator shutdown`, and `stopped_reason(state)` gives
when the gate is paused and has one. It tells that close from a pause or stop by a person, for
nifeos/agent_workflow#387. `set_shutdown` writes it over a started fleet only: a gate that a person
paused or stopped keeps its `since` and `stopped` and gets no reason. A person's `stop` or `pause`
removes the reason and keeps `since` and `stopped`, and a `start` drops all of it. A `reason` that
is not a string damages the gate as another bad value does.

ADMISSION AND THE QUEUE. `admit` reclaims rows whose launch pid is gone, then admits when a
slot and the requester's `per_owner` cap allow and, with `behind_queue` true, no queued request
whose owner is under `per_owner` has a place at or before the new request's in the one order of
work (`skills/queue/order-of-work.md`, `script/order_of_work.py`). Otherwise it appends the
request to the queue and names its position, with the reason (`slots full`, `per_owner cap`,
`slots kept` or `queued behind <ref or lane>`); the launcher prints that line and exits 0. With
`queue` false, a refusal records nothing and returns the same reason with no position; the
launcher uses it for a seat lane, which is never queued. `enqueue` records a request without
trying to admit it; the launcher uses it for a senior that a launched shepherd starts and for one
that a seat requests, whose owner's live rows and queued requests it bounds with `most`. `drain`
starts the request `next_index` names when a slot frees, or reports the same refusal with
the queue unchanged. `next_index` is the index of the queued entry with the smallest
`order_of_work.place(queue_item(entry))` whose owner has fewer than `per_owner` live rows, and
when every owner is at its cap the index of the smallest entry. `queue_item` builds the plain item
for `place` from a queue entry, with its stored `level`, `status`, `created`, `red` and `started`
fields; an entry with none of them is medium with its queued time. A `requested` time that does
not parse is still kept as it is; `place` puts an empty age last. `register_pid` and `release`
set and remove a row; `continue` resumes a session and takes no slot.

Name: provisional, `enqueue`, minted 2026-12-26 (UTC) in nifeos/agent_workflow#727.

A pass that leaves work waiting for want of a slot writes `kept` with `keep_slots`, and `admit`
then refuses new work those slots: after the tests of `slots` and `per_owner` and before that of
the queue order, a new start is refused as `slots kept <kept> for waiting work, <free> free` when
the free slots are no more than `kept_slots` gives. New work is a request with `queue` true or one
that names an `issue`, so a reviewer and a handed-off junior still take a kept slot. A start so
refused goes where one for full slots goes. The note lasts `KEPT_MINUTES`, so it goes away by
itself where no pass runs. It is an order of work and not a safety limit, so a damaged or old note
refuses nothing. `drain` does not read it: a queued start waits already.

Name: provisional, `kept`, `keep_slots`, `kept_slots` and `KEPT_MINUTES`, minted 2026-12-23 (UTC)
by lane/451-kept-slots.

THE REVIEWS. `reviews` holds the plan and final reviews that wait, apart from `queue`: those that
found no slot and those that `script/review_wait add` queued. `drain` and `next_index` never read
it, and `admit` does not change. `script/review_wait` writes it.
An entry is a dict: `pull_request` (`<owner>/<repo>#<N>`, unique in the list), `worktree`
(absolute), `parent` and `owner` (the agent that asked and its owner string), `model`, `effort`
(one of the five levels; absent means the model's default effort) and `timeout` (the start's
`--model`, `--effort` and `--timeout`), `brief` (the brief's text, at most `REVIEW_BRIEF_BYTES` in
UTF-8), `requested` (when this review was last asked for), `queued` (when the pull request first
entered the list), `level`, `status`, `created`, `red` and `started` (the order fields a pass
writes for the one order of work), `accepted` (true once a start that found no slot (the
launcher answered `not admitted`) or `add` has put it there), `pid` and `held` (the process that
runs it and since when, both null while it waits), `detached` (true while a short-wait run of the
review goes on, with `pid` the launcher of the session that waits for it), `resume` (the session id
the first call continues), `why` (the reason of the first call's model decision), `kind_line` (the
`Review kind:` line of a final brief's first call), `said` (the fallback line that the delivered
review must hold), `added` (true when the first call created the entry and the review has not moved
model or tried, so a refusal drops it), `began` (a UTC time string: the start of the first short
run, from which the timeout and review search count), `failures`, `failed_at` (when it failed),
`capability` (the capability name chosen for the review), `waiting` (why no model can answer for
the capability, a non-empty string while the review waits for a model; `model` is null then),
`tried` (the list of entry keys already run for this review), `rest_until` (a UTC time string
(`%Y-%m-%dT%H:%M:%SZ`) that a review holds after a GitHub rate-limit refusal or while it waits for
a model, instead of counting a failure) and `week_reason` (a non-empty string while the Claude week
limit holds the review, naming the limit and the reset; it rests the review without a failure and
clears after the reset). An entry is held while its `pid` is alive and `held` is
less than its `timeout` plus `REVIEW_GRACE_SECONDS` ago, the time bound so that a reused pid cannot
hold it for ever. One that is not held and is accepted waits. `waiting_reviews` orders the waiting
entries ascending by `order_of_work.place(review_item(entry))`; `review_item` builds the plain
item from a review entry, with the ref `''` when `pull_request` is missing or damaged.
`hold_review` takes an entry for a direct run; with `adopt` (a pid), when another entry holds that
pull request's review and it has `detached` true, its `pid` equals `adopt` and it is held, it
takes that entry for `pid` and returns `waiting` instead of `running`. `return_review` puts it
back; with `holder` (a pid), the entry stays held by `holder` with `detached` true instead of
waiting. `drop_review` removes
it and `store_review` replaces the model, capability, tried and waiting fields of the entry a pid
holds, copies `effort` when the new entry has it and removes it when the entry names a model with
none, and sets or removes its `week_reason`. `set_order_fields` writes the stored order fields of
the matching queue and review entries under the lock, once, and returns how many changed;
`set_week_reasons` sets or removes each matching entry's `week_reason` and `clear_week_reasons`
removes every `week_reason`, each saving once when any entry changed and returning how many
changed; `return_review` keeps a stored `level`, `status`, `created`, `red` or `started` when its
new entry has none. `start_reviews`
removes the damaged and the never accepted, counts a failure for a holder
that is gone (and removes its `detached`), and starts the waiting entries without a `waiting` text first and those with one
after, each group in the order `waiting_reviews` gives, while `slots` and `per_owner` allow,
counting the live rows and what it has started. With `only`, it starts only the entry whose
`pull_request` equals it without case when that entry is startable, and starts nothing when it
names no startable review. An entry is removed at `REVIEW_TRIES` failures.

A failed review rests `REVIEW_REST_MINUTES` before its next try (`review_rests`), so that a Claude
limit or another failure does not use all its tries in minutes. A failure that `script/review_wait`
reads as GitHub's rate limit does not count and sets `rest_until`; a later ordinary failure clears
`rest_until`. `review_rests` rests while now is before a parseable `rest_until`, and otherwise
rests under `REVIEW_REST_MINUTES` from `failed_at`; an entry with a non-empty `week_reason` rests
before both tests. `startable_reviews` gives those
that wait and do not rest, and `start_reviews` starts only these; when one waits and does not
start, its reason is `the Claude week limit` when any waiting entry carries a `week_reason`, else
`resting after a failure`. A holder that is gone sets no
`failed_at`, so a review that a reboot cut short starts again at once, and `hold_review` does not
look at the rest, so a direct run may start a resting review.

Name: provisional, `REVIEW_REST_MINUTES`, `review_rests`, `startable_reviews` and `failed_at`,
minted 2026-12-22 (UTC) by lane/451-pass-order; `rest_until`, minted 2026-12-28 (UTC) by
lane/797-rate-limit-rest; `store_review`, `capability`, `waiting` and `tried`, minted 2026-12-28
(UTC) by lane/858-capability-models; `week_reason`, `set_week_reasons` and `clear_week_reasons`,
minted 2026-12-30 (UTC) by lane/1092-claude-usage-limit in nifeos/agent_workflow#1092; `effort`,
minted 2027-01-02 (UTC) by lane/1011-effort in nifeos/agent_workflow#1011.
Name: provisional, `detached`, `resume`, `why`, `kind_line`, `said`, `added` and `began`, the
`adopt` parameter of `hold_review` and the `holder` parameter of `return_review`, minted
2027-01-02 (UTC) by lane/835-review-wait-short-wait in nifeos/agent_workflow#835.

THE DISK. `disk_free_gb` measures the state file's directory. Below `disk_floor_gb`, a configured
`prune_command` runs once and the disk is measured again. If it is now above the floor, admission
continues. If not, the dry run is derived by deleting every whitespace-bounded `--remove` token,
never adding `--force`, and its stdout (the held list) is printed before `Error`. With no prune
command, the free-space line is printed before `Error`. A refused disk inserts no row and queues
nothing; `last_prune` records `at`, `before_gb`, `after_gb` and `freed_gb`.

The state's lock is not held while the prune command or its dry run runs, so the command may read
the state (`snapshot`, `script/opencode_junior status`), and starts, releases and reviews go on
meanwhile. The state can change in that time, so `admit` and `drain` then read it again and make
every test again but the disk's: the start can still be queued, or refused by a closed gate. On a
full disk the state cannot be written, and the command runs all the same.

One caller prunes at a time, under an exclusive `fcntl.flock` on `orchestrator.json.prune.lock`
beside the state. Another caller that finds the disk low waits for it `PRUNE_WAIT_SECONDS` at most,
and is then refused as for a disk below its floor. When `last_prune` changed while it waited, it
does not run the command: it measures the disk, and goes on or is refused by that. A caller that is
killed frees the lock at once, though the command it started may still run. A prune command that
itself starts a run is that other caller, so its start is refused after the wait.

A list of the live runs that a prune command reads can be old before it ends: a start that finds the
disk above its floor is admitted meanwhile, and a start that waits for the prune, the one that runs
the command included, has no row yet. So the command reads the state again just before it deletes
each directory. A start admitted after that read can still lose its directory.

Name: provisional, `PRUNE_WAIT_SECONDS` and `orchestrator.json.prune.lock`, minted 2026-12-25 (UTC)
by lane/650-prune-without-the-lock.

THE CREDIT. `credit_state` reads OpenRouter's `GET /api/v1/credits` and `GET /api/v1/key` when
`OPENROUTER_API_KEY` is set, takes the smallest numeric answer, and never prints the key. With no
key it returns `(None, measured_cost())` silently. `measured_cost` sums the `cost <value>` lines of
the launcher's own session state files, the smallest fallback available (`script/trial_cost` reads
no agent ledger). A failed read prints `credit unread` and the measured cost, and never refuses.
`start` and `drain` refuse a remaining credit under `reserve_usd`; `status` only reports it. The
routes run on Vercel's Token Pass, whose allowance this does not read (nifeos/agent_workflow#429),
so leave the key unset: with it set, an empty OpenRouter balance refuses every start.

A `bool` is not a number here. Times are UTC `%Y-%m-%dT%H:%M:%SZ`. GB is 1024 cubed bytes.

Requires Python 3.11 or newer for `tomllib`.
"""

import contextlib
import datetime
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

import tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import order_of_work  # noqa: E402

POLICY_ENV = 'AGENT_WORKFLOW_ORCHESTRATOR'
CREDITS_URL = 'https://openrouter.ai/api/v1/credits'
KEY_URL = 'https://openrouter.ai/api/v1/key'
DEFAULTS = {
    'slots': 4,
    'per_owner': 1,
    'disk_floor_gb': 10,
    'reserve_usd': 1.0,
    'prune_command': '',
}
# The keys only `script/orchestrator pass` reads, apart from DEFAULTS, which the launcher's
# self-test compares.
PASS_DEFAULTS = {'starts_per_day': 200, 'seat_first': [], 'seat_skip': [], 'seats_max': None,
                 'new_work_status': None, 'start_backlog': True,
                 'start_blockers_in_seat_skip': False}
# The launcher's bounds, apart from DEFAULTS for the same reason.
CAP_DEFAULTS = {'claude_seniors': 0,
                'claude_standard_until': None, 'claude_week_limit': 0.90,
                'claude_week_reset': None, 'claude_seniors_at_limit': 1,
                'flash_host': 'token-pass', 'run_memory': '16G',
                'helpers_per_slot': 2, 'help_waits': False}
# The launcher's token ceiling and short-call limit, apart from DEFAULTS for the same reason.
# Names: provisional, minted 2026-12-26 (UTC) by lane/375-spend-limits, and `call_seconds`
# minted 2026-12-29 (UTC) by lane/763-short-calls.
BUDGET_DEFAULTS = {'session_tokens': 150000000, 'call_seconds': 110}
REPOSITORY_ENTRY = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')
RETIRED_HOST_KEYS = ('unfinished_limit', 'unfinished_exempt')
SECTIONS = {
    'host': ('slots', 'per_owner', 'disk_floor_gb', 'reserve_usd', 'claude_seniors',
             'claude_standard_until', 'claude_week_limit', 'claude_week_reset',
             'claude_seniors_at_limit', 'flash_host', 'run_memory', 'helpers_per_slot',
             'help_waits'),
    'remediate': ('prune_command',),
    'queue': (),
    'pass': ('starts_per_day', 'seat_first', 'seat_skip', 'seats_max', 'new_work_status',
             'start_backlog', 'start_blockers_in_seat_skip'),
    'budget': ('session_tokens', 'call_seconds'),
}
RETIRED_QUEUE_KEYS = ('order', 'minutes_per_rank')
# Each value of `flash_host`, and the hosts on the Vercel gateway it allows, in the order they are
# tried. `token-pass` is paid by the Token Pass, any other host by prepaid credit. The first entry is
# the default. A host is added only after a check that it serves both pinned snapshots.
FLASH_HOSTS = {'token-pass': ('token-pass',),
               'token-pass-then-deepinfra': ('token-pass', 'deepinfra'),
               'deepinfra': ('deepinfra',)}
STARTED = 'started'
PAUSED = 'paused'
GATES = (STARTED, PAUSED)
SHUTDOWN_REASON = 'shutdown'
# A review's brief is kept in the state, so it has a cap.
REVIEW_BRIEF_BYTES = 20000
# How long past its timeout a review is held by a live pid.
REVIEW_GRACE_SECONDS = 600
# The failed runs after which a waiting review is removed.
REVIEW_TRIES = 3
# How long a failed review rests: three tries then take five hours, the length of the
# subscription's shorter limit.
REVIEW_REST_MINUTES = 150
# how long the slots that a pass keeps for the work that waits stay kept: two passes of the timer
KEPT_MINUTES = 10
# How long a caller waits for another one's prune: under the 120 seconds after which an agent's
# shell call ends by default, as `script/heavy` waits.
PRUNE_WAIT_SECONDS = 90
# The kinds of wait outside the factory that a slot may give itself up for, and the two it refuses
# because they keep the slot. Names: provisional, minted 2026-12-31 (UTC) by lane/893-slot-record.
WAIT_KINDS = ('architect', 'bench', 'date', 'issue')
WAIT_REFUSED = ('checks', 'merge-queue')
ISSUE_FORM = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+$')


class Error(Exception):
    """A refusal the launcher turns into its own `Failure` at the call site."""


class GateClosed(Error):
    """A start refused because the fleet is paused."""


# ---- the policy --------------------------------------------------------------------------------

def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def policy_path(env=None):
    """The policy path the environment names, or the default path when it names none."""
    env = os.environ if env is None else env
    explicit = env.get(POLICY_ENV)
    if explicit:
        return explicit
    base = env.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    return os.path.join(base, 'agent_workflow', 'orchestrator.toml')


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_address(value):
    """Whether `value` is a string that starts with `http://` or `https://` and has a host."""
    if not isinstance(value, str) or not value.startswith(('http://', 'https://')):
        return False
    try:
        return bool(urllib.parse.urlsplit(value).hostname)
    except ValueError:
        return False


def _defaults_line(values):
    return ('orchestrator: using built-in defaults (slots={slots} per_owner={per_owner} '
            'disk_floor_gb={disk_floor_gb} reserve_usd={reserve_usd} '
            'prune_command={prune})').format(
                slots=values['slots'], per_owner=values['per_owner'],
                disk_floor_gb=values['disk_floor_gb'], reserve_usd=values['reserve_usd'],
                prune=json.dumps(values['prune_command']))


def _check_value(path, key, value):
    if key in ('slots', 'per_owner'):
        if not _is_int(value) or value < 1:
            raise Error(f'{path}: {key} must be an integer at least 1')
    elif key in ('disk_floor_gb', 'reserve_usd'):
        if not _is_number(value) or value < 0:
            raise Error(f'{path}: {key} must be a number at least 0')
    elif key == 'prune_command':
        if not isinstance(value, str):
            raise Error(f'{path}: prune_command must be a string')
    elif key == 'starts_per_day':
        if not _is_int(value) or value < 0:
            raise Error(f'{path}: starts_per_day must be an integer at least 0')
    elif key == 'session_tokens':
        if not _is_int(value) or value < 1:
            raise Error(f'{path}: session_tokens must be an integer at least 1')
    elif key == 'call_seconds':
        if not _is_int(value) or value < 0:
            raise Error(f'{path}: call_seconds must be an integer at least 0')
    elif key in ('seat_first', 'seat_skip'):
        if not isinstance(value, list) or not all(
                isinstance(entry, str) and '#' not in entry and REPOSITORY_ENTRY.fullmatch(entry)
                for entry in value):
            raise Error(f"{path}: {key} must be a list of '<owner>/<repo>' strings")
    elif key == 'seats_max':
        if not _is_int(value) or value < 0:
            raise Error(f'{path}: seats_max must be an integer at least 0')
    elif key == 'new_work_status':
        if not _is_address(value):
            raise Error(f'{path}: new_work_status must be an http:// or https:// address with a '
                        'host')
    elif key == 'start_backlog':
        if not isinstance(value, bool):
            raise Error(f'{path}: start_backlog must be true or false')
    elif key == 'start_blockers_in_seat_skip':
        if not isinstance(value, bool):
            raise Error(f'{path}: start_blockers_in_seat_skip must be true or false')
    elif key == 'help_waits':
        if not isinstance(value, bool):
            raise Error(f'{path}: help_waits must be true or false')
    elif key == 'claude_seniors':
        if not _is_int(value) or value < 0:
            raise Error(f'{path}: claude_seniors must be an integer at least 0')
    elif key == 'claude_week_limit':
        if not _is_number(value) or value < 0:
            raise Error(f'{path}: claude_week_limit must be a number at least 0')
    elif key == 'claude_week_reset':
        valid = isinstance(value, str) and bool(re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', value))
        if valid:
            try:
                datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ')
            except ValueError:
                valid = False
        if not valid:
            raise Error(f'{path}: claude_week_reset must be a UTC time such as '
                        '"2027-01-02T00:00:00Z"')
    elif key == 'claude_seniors_at_limit':
        if not _is_int(value) or value < 0:
            raise Error(f'{path}: claude_seniors_at_limit must be an integer at least 0')
    elif key == 'helpers_per_slot':
        if not _is_int(value) or value < 0:
            raise Error(f'{path}: helpers_per_slot must be an integer at least 0')
    elif key == 'claude_standard_until':
        valid = isinstance(value, str) and bool(re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', value))
        if valid:
            try:
                datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ')
            except ValueError:
                valid = False
        if not valid:
            raise Error(f'{path}: claude_standard_until must be a UTC time such as '
                        '"2027-01-03T23:00:00Z"')
    elif key == 'flash_host':
        if not isinstance(value, str) or value not in FLASH_HOSTS:
            raise Error(f'{path}: flash_host must be one of '
                        + ', '.join(repr(host) for host in FLASH_HOSTS))
    elif key == 'run_memory':
        if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]{0,5}[MG]', value):
            raise Error(f'{path}: run_memory must be a size such as "16G" or "512M"')


def _overlay(path, document, values, retired=None, retired_host=None):
    for section, body in document.items():
        if section not in SECTIONS:
            raise Error(f'{path}: unknown section [{section}]')
        if not isinstance(body, dict):
            raise Error(f'{path}: [{section}] must be a table')
        for key, value in body.items():
            if section == 'queue' and key in RETIRED_QUEUE_KEYS:
                if retired is not None:
                    retired.append(key)
                continue
            if section == 'host' and key in RETIRED_HOST_KEYS:
                if retired_host is not None:
                    retired_host.append(key)
                continue
            if key not in SECTIONS[section]:
                raise Error(f'{path}: unknown key {key!r} in [{section}]')
            _check_value(path, key, value)
            values[key] = value


def load_policy(env=None, announce=True):
    """The flat policy: every key and `source`. A missing default file falls back to
    DEFAULTS, PASS_DEFAULTS, CAP_DEFAULTS and BUDGET_DEFAULTS and says so on stderr; an explicit
    file that is missing or bad is an Error."""
    env = os.environ if env is None else env
    explicit = env.get(POLICY_ENV)
    path = policy_path(env)
    if not os.path.exists(path):
        if explicit:
            raise Error(f'{path}: no such policy file')
        values = {**DEFAULTS, **PASS_DEFAULTS, **CAP_DEFAULTS, **BUDGET_DEFAULTS}
        values['source'] = 'built-in-defaults'
        if announce:
            print(_defaults_line(DEFAULTS), file=sys.stderr)
        return values
    try:
        with open(path, 'rb') as f:
            document = tomllib.load(f)
    except OSError as err:
        raise Error(f'{path}: cannot read: {err.strerror}')
    except (tomllib.TOMLDecodeError, ValueError) as err:
        raise Error(f'{path}: cannot parse: {err}')
    values = {**DEFAULTS, **PASS_DEFAULTS, **CAP_DEFAULTS, **BUDGET_DEFAULTS}
    retired = []
    retired_host = []
    _overlay(path, document, values, retired, retired_host)
    if retired and announce:
        print('orchestrator: ignoring [queue] order and minutes_per_rank; the order of work is '
              'fixed (skills/queue/order-of-work.md)', file=sys.stderr)
    if retired_host and announce:
        print('orchestrator: ignoring retired [host] keys '
              + ', '.join(retired_host) + '; the slots bound the work', file=sys.stderr)
    values['source'] = path
    return values


# ---- the state ---------------------------------------------------------------------------------

def default_state_path(env=None):
    env = os.environ if env is None else env
    base = env.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state')
    return os.path.join(base, 'agent_workflow', 'orchestrator.json')


def empty_state():
    return {'rows': [], 'queue': [], 'last_prune': None}


def _directory(path):
    return os.path.dirname(os.path.abspath(path))


def _lock_path(path):
    return os.path.join(_directory(path), os.path.basename(path) + '.lock')


@contextlib.contextmanager
def locked(path):
    """Hold the state's exclusive lock for a read-modify-write."""
    os.makedirs(_directory(path), mode=0o700, exist_ok=True)
    fd = os.open(_lock_path(path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def load_state(path):
    """The state at `path`; an absent file is an empty state, a corrupt one is an Error."""
    try:
        with open(path, encoding='utf-8') as f:
            state = json.load(f)
    except FileNotFoundError:
        return empty_state()
    except OSError as err:
        raise Error(f'{path}: cannot read: {err.strerror}')
    except ValueError as err:
        raise Error(f'{path}: not JSON: {err}')
    if not isinstance(state, dict):
        raise Error(f'{path}: the state is not an object')
    state.setdefault('rows', [])
    state.setdefault('queue', [])
    state.setdefault('last_prune', None)
    return state


def helpers(state):
    """The state's list of helpers, [] when it has none."""
    value = state.get('helpers', [])
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise Error("the state's helpers are not a list of objects")
    return value


def live_rows(state):
    """The state's rows and its helpers."""
    return state['rows'] + helpers(state)


def waiting(state):
    """The state's list of issues that wait outside, [] when it has none. Name: provisional,
    minted 2026-12-31 (UTC) by lane/893-slot-record."""
    value = state.get('waiting', [])
    if not isinstance(value, list) or not all(isinstance(record, dict) for record in value):
        raise Error("the state's waiting records are not a list of objects")
    return value


def wait_text(wait):
    """The words of one `wait` object for status. Name: provisional, minted 2026-12-31 (UTC) by
    lane/893-slot-record."""
    if not isinstance(wait, dict):
        raise Error('a waiting record has no wait object')
    kind = wait.get('kind')
    if kind == 'architect' or kind == 'bench':
        return kind
    if kind == 'date':
        date = wait.get('date')
        if not isinstance(date, str) or not date:
            raise Error('a date wait names no date')
        return f'date {date}'
    if kind == 'issue':
        target = wait.get('target')
        if not isinstance(target, str) or not target:
            raise Error('an issue wait names no target')
        return f'issue {target}'
    raise Error(f'unknown wait kind {kind!r}')


def waiting_for(state, pull_request=None, issue=None, sessions=()):
    """The first waiting record that names `pull_request`, `issue` or one of `sessions`, compared
    without case, or None. Name: provisional, minted 2026-12-31 (UTC) by lane/893-slot-record."""
    wanted_pull = str(pull_request).lower() if pull_request is not None else None
    wanted_issue = str(issue).lower() if issue is not None else None
    wanted_sessions = {str(session) for session in sessions if session is not None}
    for record in waiting(state):
        if wanted_pull is not None and str(record.get('pull_request') or '').lower() == wanted_pull:
            return record
        if wanted_issue is not None and str(record.get('issue') or '').lower() == wanted_issue:
            return record
        if record.get('session') in wanted_sessions:
            return record
    return None


def _valid_waiting(record):
    """Why `record` is not a waiting record, or None when it is one."""
    keys = ('issue', 'owner', 'session', 'worktree', 'pull_request', 'wait', 'since')
    if not isinstance(record, dict) or any(key not in record for key in keys):
        return f'a waiting record needs the keys {", ".join(keys)}'
    issue = record.get('issue')
    if not isinstance(issue, str) or not ISSUE_FORM.fullmatch(issue):
        return f'a waiting record names no issue: {issue!r}'
    if not isinstance(record.get('owner'), str) or not record['owner']:
        return 'a waiting record names no owner'
    if not isinstance(record.get('session'), str) or not record['session']:
        return 'a waiting record names no session'
    if not isinstance(record.get('worktree'), str) or not record['worktree']:
        return 'a waiting record names no worktree'
    pull = record.get('pull_request')
    if pull is not None and (not isinstance(pull, str) or not ISSUE_FORM.fullmatch(pull)):
        return f'a waiting record names a bad pull request: {pull!r}'
    if not isinstance(record.get('since'), str) or not record['since']:
        return 'a waiting record names no time'
    wait = record.get('wait')
    if not isinstance(wait, dict) or wait.get('kind') not in WAIT_KINDS:
        return f'a waiting record names a bad wait: {wait!r}'
    for key in ('target', 'date'):
        value = wait.get(key)
        if value is not None and not isinstance(value, str):
            return f'a waiting record names a bad {key}: {value!r}'
    return None


def add_waiting(path, record):
    """Record the wait of `record` and remove the row of its session, freeing its slot, under the
    lock. Name: provisional, minted 2026-12-31 (UTC) by lane/893-slot-record."""
    problem = _valid_waiting(record)
    if problem is not None:
        raise Error(problem)
    with locked(path):
        state = load_state(path)
        issue = record['issue'].lower()
        state['waiting'] = [old for old in waiting(state)
                            if str(old.get('issue') or '').lower() != issue]
        state['waiting'].append(record)
        state['rows'] = [row for row in state['rows']
                         if row.get('session') != record['session']]
        save_state(path, state)
    return record


def remove_waiting(path, issue, session=None):
    """Remove the waiting record of `issue`, and of `session` when given; return it or None. Name:
    provisional, minted 2026-12-31 (UTC) by lane/893-slot-record."""
    wanted = str(issue).lower()
    with locked(path):
        state = load_state(path)
        kept, removed = [], None
        for record in waiting(state):
            if (removed is None and str(record.get('issue') or '').lower() == wanted
                    and (session is None or record.get('session') == session)):
                removed = record
                continue
            kept.append(record)
        if removed is not None:
            state['waiting'] = kept
            save_state(path, state)
        return removed


def taken(state):
    """The state's list of items that slots hold while they help, [] when it has none. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    value = state.get('taken', [])
    if not isinstance(value, list) or not all(isinstance(record, dict) for record in value):
        raise Error("the state's taken records are not a list of objects")
    return value


def taken_for(state, item=None, session=None):
    """The first taken record matching `item` or `session`, compared without case for the item,
    else None. Name: provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    wanted = str(item).lower() if item is not None else None
    for record in taken(state):
        if wanted is not None and str(record.get('item') or '').lower() == wanted:
            return record
        if session is not None and record.get('session') == session:
            return record
    return None


def _valid_taken(record):
    keys = ('item', 'session', 'owner', 'kind', 'since')
    if not isinstance(record, dict) or any(key not in record for key in keys):
        return f'a taken record needs the keys {", ".join(keys)}'
    item = record.get('item')
    if not isinstance(item, str) or not ISSUE_FORM.fullmatch(item):
        return f'a taken record names no item: {item!r}'
    if not isinstance(record.get('session'), str) or not record['session']:
        return 'a taken record names no session'
    if not isinstance(record.get('owner'), str) or not record['owner']:
        return 'a taken record names no owner'
    if record.get('kind') not in ('issue', 'pull_request'):
        return f"a taken record names a bad kind: {record.get('kind')!r}"
    if not isinstance(record.get('since'), str) or not record['since']:
        return 'a taken record names no time'
    return None


def add_taken(path, record):
    """Record that a slot holds `record['item']` under the lock; replace a record of the same item
    and refuse a malformed one. Name: provisional, minted 2027-01-01 (UTC) in
    nifeos/agent_workflow#896."""
    problem = _valid_taken(record)
    if problem is not None:
        raise Error(problem)
    with locked(path):
        state = load_state(path)
        item = record['item'].lower()
        state['taken'] = [old for old in taken(state)
                          if str(old.get('item') or '').lower() != item]
        state['taken'].append(record)
        save_state(path, state)
    return record


def remove_taken(path, item, session=None):
    """Remove the taken record of `item`, and of `session` when given; return it or None. Name:
    provisional, minted 2027-01-01 (UTC) in nifeos/agent_workflow#896."""
    wanted = str(item).lower()
    with locked(path):
        state = load_state(path)
        kept, removed = [], None
        for record in taken(state):
            if (removed is None and str(record.get('item') or '').lower() == wanted
                    and (session is None or record.get('session') == session)):
                removed = record
                continue
            kept.append(record)
        if removed is not None:
            state['taken'] = kept
            save_state(path, state)
        return removed


def save_state(path, state):
    """Write the state atomically: a temporary file in the same directory, then `os.replace`."""
    directory = _directory(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.orchestrator-', suffix='.tmp')
    try:
        os.chmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(state, sort_keys=True, indent=2) + '\n')
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def snapshot(path=None):
    """Read the state under the lock without reclaiming or writing it."""
    path = default_state_path() if path is None else path
    with locked(path):
        return load_state(path)


def gate(state):
    """The state's gate: `(word, since)`, and `(STARTED, None)` when it names none. A `reason`,
    when present, must be a string."""
    if 'gate' not in state:
        return STARTED, None
    value = state['gate']
    if (isinstance(value, dict) and value.get('state') in GATES
            and isinstance(value.get('since'), str)
            and ('reason' not in value or isinstance(value['reason'], str))):
        return value['state'], value['since']
    raise Error(f'the state names no known gate: {json.dumps(value)}')


def refuse_closed(state):
    """Raise `GateClosed` unless the fleet is started, naming the command that opens it."""
    word, since = gate(state)
    if word == STARTED:
        return
    raise GateClosed(f'the fleet is paused since {since}; a person runs script/orchestrator start')


def require_open(path=None):
    """Refuse a snapshot of `path` when the fleet is paused; a damaged gate is an `Error`."""
    refuse_closed(snapshot(path))


def set_gate(word, path=None):
    """Set the state's gate to `word`; return `(word, since, changed)`.

    The word the state already names keeps its `since` and writes nothing, except that a pause
    removes a `reason` and saves. A damaged gate raises, for every word.
    """
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        old_word, old_since = gate(state)
        if old_word == word:
            if word == PAUSED and 'reason' in state['gate']:
                del state['gate']['reason']
                save_state(path, state)
                return old_word, old_since, True
            return old_word, old_since, False
        state['gate'] = {'state': word, 'since': utc_now()}
        save_state(path, state)
        return word, state['gate']['since'], True


def stopped_since(state):
    """The time of the gate's `stopped` mark; None unless the gate is paused and has one."""
    word, _since = gate(state)
    if word != PAUSED or 'stopped' not in state['gate']:
        return None
    value = state['gate']['stopped']
    if isinstance(value, str):
        return value
    raise Error(f"the state names no known gate: {json.dumps(state['gate'])}")


def stopped_reason(state):
    """The gate's `reason` when it is paused and has one; else None."""
    word, _since = gate(state)
    if word != PAUSED:
        return None
    return state['gate'].get('reason')


def set_shutdown(path=None):
    """Pause the fleet because the host is shutting down; return the time it closed with.

    A stopped gate keeps its time and writes nothing, and a pause by a person keeps its `since` and
    writes nothing. A started fleet or no gate gets `stopped` and the shutdown reason.
    """
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        word, since = gate(state)
        already = stopped_since(state)
        if already is not None:
            return already
        if word == PAUSED:
            return since
        now = utc_now()
        state['gate'] = {'state': PAUSED, 'since': now, 'stopped': now,
                         'reason': SHUTDOWN_REASON}
        save_state(path, state)
        return now


def set_stopped(path=None):
    """Pause the fleet and mark it stopped; return the time of the mark.

    A pause keeps its `since`, and a stopped fleet keeps its mark; a reason is removed and saved. A
    damaged gate raises.
    """
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        word, _since = gate(state)
        already = stopped_since(state)
        if already is not None:
            if 'reason' in state['gate']:
                del state['gate']['reason']
                save_state(path, state)
            return already
        now = utc_now()
        if word == STARTED:
            state['gate'] = {'state': PAUSED, 'since': now}
        state['gate']['stopped'] = now
        save_state(path, state)
        return now


def is_alive(pid):
    """Whether `pid` is a live process: `PermissionError` means alive, a missing pid dead."""
    if not _is_int(pid) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def reclaim_stale(state, alive=is_alive, out=sys.stderr):
    """Drop rows whose pid is gone, and helpers too, and heartbeat the rest; return how many were
    dropped."""
    dropped = 0
    for key in ('rows', 'helpers'):
        if key == 'helpers' and 'helpers' not in state:
            continue
        rows = state['rows'] if key == 'rows' else helpers(state)
        kept = []
        for row in rows:
            pid = row.get('pid')
            if not alive(pid):
                print(f"orchestrator: reclaimed stale row {row.get('session')} "
                      f"(pid {pid} gone)", file=out)
                dropped += 1
                continue
            row['heartbeat'] = utc_now()
            kept.append(row)
        state[key] = kept
    return dropped


# ---- the disk ----------------------------------------------------------------------------------

def disk_free_gb(path):
    return shutil.disk_usage(path).free / (1024 ** 3)


def run_shell(command):
    """Run a policy command through `sh -c`, capturing its output and never timing out."""
    return subprocess.run(['sh', '-c', command], capture_output=True, text=True)


class _DiskLow(Exception):
    """The disk is below its floor and there is a prune command to run without the state's lock.

    `before` is the free space measured, and `last_prune` what the state held at that time.
    """

    def __init__(self, before, last_prune):
        super().__init__(before, last_prune)
        self.before = before
        self.last_prune = last_prune


def _check_disk(policy, path, state, measure, out):
    """Return on free space. Below the floor, raise `_DiskLow`, or `Error` with no command."""
    floor = policy['disk_floor_gb']
    before = float(measure(_directory(path)))
    if before >= floor:
        return
    if policy['prune_command']:
        raise _DiskLow(before, state['last_prune'])
    print(f'orchestrator: disk free {before:.1f} GB below floor {floor:g} GB; '
          f'no prune command configured', file=out)
    raise Error('disk below floor')


@contextlib.contextmanager
def _prune_locked(path, out):
    """Hold the prune lock, waiting `PRUNE_WAIT_SECONDS` at most for a caller that holds it."""
    fd = os.open(os.path.join(_directory(path), os.path.basename(path) + '.prune.lock'),
                 os.O_RDWR | os.O_CREAT, 0o600)
    try:
        end = time.monotonic() + PRUNE_WAIT_SECONDS
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    print(f'orchestrator: disk below floor, and another start still prunes it '
                          f'after {PRUNE_WAIT_SECONDS} seconds', file=out)
                    raise Error('disk below floor') from None
            time.sleep(0.2)
        yield
    finally:
        os.close(fd)


def _prune_disk(policy, path, low, measure, run_shell, out):
    """Prune once, or take the result of the caller that did meanwhile; refuse if still below.

    The state's lock is held only to read and to write `last_prune`, never while a command runs.
    """
    command = policy['prune_command']
    floor = policy['disk_floor_gb']
    with _prune_locked(path, out):
        ours = snapshot(path)['last_prune'] == low.last_prune
        if ours:
            run_shell(command)
        after = float(measure(_directory(path)))
        freed = after - low.before
        if ours:
            with locked(path):
                state = load_state(path)
                state['last_prune'] = {'at': utc_now(), 'before_gb': low.before,
                                       'after_gb': after, 'freed_gb': freed}
                # a disk that is still full must not hide the held list and the refusal
                with contextlib.suppress(OSError):
                    save_state(path, state)
    if after >= floor:
        done = f'pruned disk: freed {freed:.1f} GB' if ours else 'another start pruned the disk'
        print(f'orchestrator: {done} (free {after:.1f} GB, floor {floor:g} GB)', file=out)
        return
    if ours:
        result = run_shell(re.sub(r'(?<!\S)--remove(?!\S)', '', command))
        out.write(result.stdout)
        out.flush()
    print(f'orchestrator: disk free {after:.1f} GB still below floor {floor:g} GB', file=out)
    raise Error('disk still below floor')


def _with_disk(policy, path, attempt, measure, run_shell, out):
    """Give `attempt(check_disk)`, which holds the state's lock while it runs. When it finds the
    disk low, prune without that lock, then make the whole attempt again on the state as it is by
    then, with no second test of the disk."""
    try:
        return attempt(lambda state: _check_disk(policy, path, state, measure, out))
    except _DiskLow as err:
        low = err
    _prune_disk(policy, path, low, measure, run_shell, out)
    return attempt(lambda state: None)


# ---- admission, release and drain --------------------------------------------------------------

def _requested(owner, lane, request):
    return {'requested': utc_now(), 'owner': owner, 'lane': lane, 'args': request}


def _row(session, owner, lane, pid):
    now = utc_now()
    return {'session': session, 'owner': owner, 'lane': lane, 'started': now,
            'heartbeat': now, 'pid': pid}


def _count_owner(rows, owner):
    return sum(1 for row in rows if row.get('owner') == owner)


def queue_item(entry):
    """A plain item for `order_of_work.place` from a queue entry."""
    args = entry.get('args') or {}
    ref = (args.get('issue') or args.get('pull_request') or entry.get('lane') or '')
    status = entry.get('status')
    level = entry.get('level') if entry.get('level') in order_of_work.LEVELS else None
    created = (entry.get('created') if isinstance(entry.get('created'), str)
               and entry.get('created') else entry.get('requested') or '')
    red = entry.get('red') is True
    started = (entry.get('started') is True or status in order_of_work.STARTED
               or args.get('pull_request') is not None)
    open_pull_request = args.get('pull_request') is not None
    return {'ref': str(ref).lower(), 'status': status, 'level': level, 'created': created,
            'red': red, 'started': started, 'open_pull_request': open_pull_request}


def review_item(entry):
    """A plain item for `order_of_work.place` from a review entry."""
    name = entry.get('pull_request')
    name = name if isinstance(name, str) else ''
    return order_of_work.pull_request_item(
        name, level=entry.get('level'),
        created=entry.get('created') or entry.get('queued') or '')


def next_index(policy, state):
    """The queue position `drain` starts next: the entry with the smallest place whose owner is
    under `per_owner`, else the smallest entry; 0 when the queue is empty."""
    queue = state['queue']
    if not queue:
        return 0
    ordered = sorted(range(len(queue)),
                     key=lambda i: (order_of_work.place(queue_item(queue[i])), i))
    for i in ordered:
        if _count_owner(state['rows'], queue[i].get('owner')) < policy['per_owner']:
            return i
    return ordered[0]


def _refuse(state, path, queue, owner, lane, request, reason):
    """Record a refused start in the queue when `queue` is true; save the state either way."""
    if not queue:
        save_state(path, state)
        return {'admitted': False, 'position': None, 'reason': reason}
    state['queue'].append(_requested(owner, lane, request))
    save_state(path, state)
    return {'admitted': False, 'position': len(state['queue']), 'reason': reason}


def keep_slots(count, path=None):
    """Keep `count` slots from new work from now; 0 keeps none. With 0 and nothing kept, it
    writes nothing."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        if count:
            state['kept'] = {'slots': count, 'at': utc_now()}
        elif 'kept' in state:
            del state['kept']
        else:
            return
        save_state(path, state)


def kept_slots(state, now=None):
    """The slots that `state` keeps from new work at `now`, an aware time that is the present one
    when None. A note that is absent, damaged, in the future or `KEPT_MINUTES` old keeps none."""
    note = state.get('kept')
    if not isinstance(note, dict):
        return 0
    count = note.get('slots')
    try:
        at = datetime.datetime.strptime(note.get('at'), '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return 0
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    if (not _is_int(count) or count <= 0
            or not datetime.timedelta() <= now - at < datetime.timedelta(minutes=KEPT_MINUTES)):
        return 0
    return count


def admit(policy, path, request, session, owner, lane, pid, measure=disk_free_gb,
          run_shell=run_shell, out=sys.stderr, queue=True, behind_queue=True,
          replace_session=None):
    """Admit a start, or queue it and name its position.

    Admit a start when a slot and the owner cap allow, the slot is not one kept from new work and,
    with `behind_queue`, no queued request whose owner is under `per_owner` has a place at or
    before the new request's in the one order of work; else queue it and name its position. With
    `replace_session`, the row of that session is replaced in the same lock, so a lost slot's
    resume does not free its slot for another start in between.
    """
    return _with_disk(policy, path,
                      lambda check_disk: _admit(policy, path, request, session, owner, lane, pid,
                                                out, queue, behind_queue, check_disk,
                                                replace_session),
                      measure, run_shell, out)


def _admit(policy, path, request, session, owner, lane, pid, out, queue, behind_queue,
           check_disk, replace_session=None):
    """One attempt of `admit` under the state's lock; `check_disk(state)` raises on a low disk."""
    with locked(path):
        state = load_state(path)
        refuse_closed(state)
        reclaim_stale(state, out=out)
        rows = state['rows']
        if replace_session is not None:
            rows = [row for row in rows if row.get('session') != replace_session]
        slots = policy['slots']
        if len(rows) >= slots:
            reason = f'slots full {len(rows)}/{slots}'
            return _refuse(state, path, queue, owner, lane, request, reason)
        count = _count_owner(rows, owner)
        per_owner = policy['per_owner']
        if count >= per_owner:
            reason = f'per_owner cap {count}/{per_owner} for {owner}'
            return _refuse(state, path, queue, owner, lane, request, reason)
        new_work = queue or request.get('issue') is not None
        kept = kept_slots(state)
        if new_work and slots - len(rows) <= kept:
            reason = f'slots kept {kept} for waiting work, {slots - len(rows)} free'
            return _refuse(state, path, queue, owner, lane, request, reason)
        if behind_queue:
            new = queue_item(_requested(owner, lane, request))
            new_place = order_of_work.place(new)
            eligible = [queued for queued in state['queue']
                        if _count_owner(rows, queued.get('owner')) < per_owner]
            if eligible:
                best = min(eligible, key=lambda queued: order_of_work.place(queue_item(queued)))
                if order_of_work.place(queue_item(best)) <= new_place:
                    args = best.get('args') or {}
                    ref = (args.get('issue') or args.get('pull_request') or best.get('lane')
                           or '')
                    reason = f'queued behind {ref}'
                    return _refuse(state, path, queue, owner, lane, request, reason)
        try:
            check_disk(state)
        except _DiskLow:
            # a full disk must not keep the prune from running
            with contextlib.suppress(OSError):
                save_state(path, state)
            raise
        except Error:
            save_state(path, state)
            raise
        state['rows'] = rows + [_row(session, owner, lane, pid)]
        save_state(path, state)
        return {'admitted': True}


def admit_helper(policy, path, session, slot, owner, lane, pid, measure=disk_free_gb,
                 run_shell=run_shell, out=sys.stderr):
    """Admit a helper into `slot`, or refuse it; it never queues."""
    return _with_disk(policy, path,
                      lambda check_disk: _admit_helper(policy, path, session, slot, owner, lane,
                                                       pid, out, check_disk),
                      measure, run_shell, out)


def _admit_helper(policy, path, session, slot, owner, lane, pid, out, check_disk):
    """One attempt of `admit_helper` under the state's lock; `check_disk(state)` raises on a low
    disk."""
    with locked(path):
        state = load_state(path)
        refuse_closed(state)
        reclaim_stale(state, out=out)
        if not any(row.get('session') == slot for row in state['rows']):
            return _refuse(state, path, False, owner, lane, {}, f'{slot} holds no slot')
        current = [row for row in helpers(state) if row.get('slot') == slot]
        limit = policy['helpers_per_slot']
        if len(current) >= limit:
            return _refuse(state, path, False, owner, lane, {},
                           f'helpers full {len(current)}/{limit} for {slot}')
        try:
            check_disk(state)
        except _DiskLow:
            # a full disk must not keep the prune from running
            with contextlib.suppress(OSError):
                save_state(path, state)
            raise
        except Error:
            save_state(path, state)
            raise
        row = _row(session, owner, lane, pid)
        row['slot'] = slot
        state.setdefault('helpers', []).append(row)
        save_state(path, state)
        return {'admitted': True}


def enqueue(path, request, owner, lane, reason, most=None):
    """Queue `request` without trying to admit it, under `reason`. With `most`, a request of an
    `owner` whose live rows and queued requests are `most` or more is refused and not recorded:
    its answer has no position."""
    with locked(path):
        state = load_state(path)
        refuse_closed(state)
        if most is not None:
            reclaim_stale(state)
            count = _count_owner(state['rows'], owner) + _count_owner(state['queue'], owner)
            if count >= most:
                return _refuse(state, path, False, owner, lane, request,
                               f'per_owner cap {count}/{most} for {owner}, queued starts included')
        return _refuse(state, path, True, owner, lane, request, reason)


def register_pid(session, pid, path=None):
    """Set the matching row's pid and heartbeat, a helper's too; no row, no write."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        changed = False
        for key in ('rows', 'helpers'):
            if key == 'helpers' and 'helpers' not in state:
                continue
            rows = state['rows'] if key == 'rows' else helpers(state)
            for row in rows:
                if row.get('session') == session:
                    row['pid'] = pid
                    row['heartbeat'] = utc_now()
                    changed = True
        if changed:
            save_state(path, state)
        return changed


def release(session, path=None):
    """Remove the matching row, a helper's too; no row, no write."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        changed = False
        for key in ('rows', 'helpers'):
            if key == 'helpers' and 'helpers' not in state:
                continue
            rows = state['rows'] if key == 'rows' else helpers(state)
            kept = [row for row in rows if row.get('session') != session]
            if len(kept) != len(rows):
                state[key] = kept
                changed = True
        if changed:
            save_state(path, state)
        return changed


def drain(policy, path, make_session, measure=disk_free_gb, run_shell=run_shell,
          out=sys.stderr):
    """Start the queued request `next_index` names when the slot table and the owner cap allow."""
    return _with_disk(policy, path,
                      lambda check_disk: _drain(policy, path, make_session, out, check_disk),
                      measure, run_shell, out)


def _drain(policy, path, make_session, out, check_disk):
    """One attempt of `drain` under the state's lock; `check_disk(state)` raises on a low disk."""
    with locked(path):
        state = load_state(path)
        refuse_closed(state)
        reclaim_stale(state, out=out)
        if not state['queue']:
            save_state(path, state)
            return {'empty': True}
        index = next_index(policy, state)
        entry = state['queue'][index]
        rows = state['rows']
        slots = policy['slots']
        if len(rows) >= slots:
            save_state(path, state)
            return {'started': False, 'reason': f'slots full {len(rows)}/{slots}',
                    'position': index + 1}
        count = _count_owner(rows, entry['owner'])
        per_owner = policy['per_owner']
        if count >= per_owner:
            save_state(path, state)
            return {'started': False,
                    'reason': f'per_owner cap {count}/{per_owner} for {entry["owner"]}',
                    'position': index + 1}
        try:
            check_disk(state)
        except _DiskLow:
            # a full disk must not keep the prune from running
            with contextlib.suppress(OSError):
                save_state(path, state)
            raise
        except Error:
            save_state(path, state)
            raise
        state['queue'].pop(index)
        args = entry.get('args') or {}
        session = args.get('session') or make_session()
        worktree = args.get('worktree')
        lane = entry.get('lane') or (os.path.basename(os.path.realpath(worktree)) if worktree
                                     else '')
        state['rows'].append(_row(session, entry['owner'], lane, os.getpid()))
        save_state(path, state)
        return {'started': True, 'request': entry, 'session': session}


# ---- the waiting reviews -----------------------------------------------------------------------

def reviews(state):
    """The state's list of reviews, `[]` when it has none."""
    value = state.get('reviews', [])
    if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
        raise Error('the state\'s reviews are not a list of objects')
    return value


def review_held(entry, alive=is_alive):
    """Whether a live process holds `entry`, within the time its run can take."""
    timeout = entry.get('timeout')
    if not _is_int(timeout) or not alive(entry.get('pid')):
        return False
    try:
        since = datetime.datetime.strptime(entry.get('held'), '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return False
    age = datetime.datetime.now(datetime.timezone.utc) - since
    return age.total_seconds() < timeout + REVIEW_GRACE_SECONDS


def waiting_reviews(state):
    """The accepted entries that no process holds, ascending by the one order of work."""
    waiting = [entry for entry in reviews(state)
               if not review_held(entry) and entry.get('accepted') is True]
    return sorted(waiting, key=lambda entry: order_of_work.place(review_item(entry)))


def review_rests(entry, now=None):
    """Whether `entry` rests at `now`, an aware time that is the present one when None: while it
    has a non-empty `week_reason`, while now is before a parseable `rest_until`, and otherwise for
    `REVIEW_REST_MINUTES` after a `failed_at` that parses and is not in the future."""
    if isinstance(entry.get('week_reason'), str) and entry['week_reason']:
        return True
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    try:
        until = datetime.datetime.strptime(entry.get('rest_until'), '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        until = None
    if until is not None:
        return now < until
    try:
        failed = datetime.datetime.strptime(entry.get('failed_at'), '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return False
    rest = datetime.timedelta(minutes=REVIEW_REST_MINUTES)
    return datetime.timedelta() <= now - failed < rest


def startable_reviews(state):
    """The waiting reviews that do not rest, entries without a `waiting` text first."""
    ready = [entry for entry in waiting_reviews(state) if not review_rests(entry)]
    return ([entry for entry in ready if not entry.get('waiting')]
            + [entry for entry in ready if entry.get('waiting')])


def _failures(entry):
    value = entry.get('failures')
    return value if _is_int(value) and value >= 0 else 0


def _same_review(entries, pull_request):
    return [entry for entry in entries if entry.get('pull_request') == pull_request]


def hold_review(entry, pid, path=None, adopt=None):
    """Take `entry` for a direct run by `pid`: `running` when another holds that pull request's
    review, `waiting` when it was waiting already, and `new` when it was added. With `adopt` (a
    pid), a held entry with `detached` true and that pid is adopted for `pid` and returns
    `waiting`."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        entries = reviews(state)
        found = _same_review(entries, entry['pull_request'])
        for other in found:
            if not review_held(other):
                continue
            if adopt is not None and other.get('detached') is True \
                    and other.get('pid') == adopt:
                other.update(pid=pid, held=utc_now())
                other.pop('detached', None)
                state['reviews'] = entries
                save_state(path, state)
                return 'waiting'
            return 'running'
        waiting = [other for other in found if other.get('accepted') is True]
        if waiting:
            waiting[0].update(pid=pid, held=utc_now())
            word = 'waiting'
        else:
            entries = [other for other in entries if other not in found]
            entries.append(dict(entry, accepted=False, pid=pid, held=utc_now()))
            word = 'new'
        state['reviews'] = entries
        save_state(path, state)
        return word


def return_review(pull_request, pid, failed=False, entry=None, path=None, rest_until=None,
                  holder=None):
    """Make the review that `pid` holds wait again, and give its position among those that wait,
    or None when it is gone. `entry` replaces it as an accepted one that keeps its place. A
    `rest_until` time with no `failed` sets `rest_until` and `failed_at` and counts no failure.
    With `holder` (a pid), the entry stays held by `holder` with `detached` true."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        entries = reviews(state)
        for index, held in enumerate(entries):
            if held.get('pull_request') == pull_request and held.get('pid') == pid:
                break
        else:
            return None
        if entry is not None:
            new = dict(entry, accepted=True)
            for field in ('level', 'status', 'created', 'red', 'started'):
                if field not in new and field in held:
                    new[field] = held[field]
            if isinstance(held.get('queued'), str):
                new['queued'] = held['queued']
            if _is_int(held.get('failures')) and held['failures'] >= 0:
                new['failures'] = held['failures']
            if isinstance(held.get('failed_at'), str):
                new['failed_at'] = held['failed_at']
            waiting_text = held.get('waiting')
            if isinstance(held.get('rest_until'), str) and 'rest_until' not in new \
                    and not (isinstance(waiting_text, str) and waiting_text):
                new['rest_until'] = held['rest_until']
            held = entries[index] = new
        if holder is not None:
            held.update(pid=holder, held=utc_now(), detached=True)
        else:
            held.update(pid=None, held=None)
            held.pop('detached', None)
        if failed:
            held['failures'] = _failures(held) + 1
            held['failed_at'] = utc_now()
            held.pop('rest_until', None)
            if held['failures'] >= REVIEW_TRIES:
                del entries[index]
        elif rest_until is not None:
            held['failed_at'] = utc_now()
            held['rest_until'] = rest_until
        state['reviews'] = entries
        save_state(path, state)
        for position, waiting in enumerate(waiting_reviews(state), 1):
            if waiting.get('pull_request') == pull_request:
                return position
        return None


def set_order_fields(queue_fields, review_fields, path=None):
    """Update the matching queue and review entries with the stored order fields, under the
    state's lock; keys are lower-cased refs. Save once when any entry changed and return how
    many changed."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        changed = 0
        for entry in state['queue']:
            args = entry.get('args') or {}
            name = args.get('issue') or args.get('pull_request')
            if not isinstance(name, str):
                continue
            fields = queue_fields.get(name.lower())
            if fields is None:
                continue
            before = dict(entry)
            entry.update(fields)
            if entry != before:
                changed += 1
        entries = reviews(state)
        for entry in entries:
            name = entry.get('pull_request')
            if not isinstance(name, str):
                continue
            fields = review_fields.get(name.lower())
            if fields is None:
                continue
            before = dict(entry)
            entry.update(fields)
            if entry != before:
                changed += 1
        if changed:
            state['queue'] = state['queue']
            state['reviews'] = entries
            save_state(path, state)
        return changed


def set_week_reasons(reasons, path=None):
    """Set or remove each matching entry's `week_reason` from `reasons`, whose keys are pull
    requests in lower case and whose values are a non-empty reason string or None; ignore other
    entries and values; return how many entries changed. Saves once when any entry changed, and
    writes nothing when none did."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        entries = reviews(state)
        changed = 0
        for entry in entries:
            pull_request = entry.get('pull_request')
            if not isinstance(pull_request, str):
                continue
            key = pull_request.lower()
            if key not in reasons:
                continue
            value = reasons[key]
            if value is None:
                if 'week_reason' in entry:
                    entry.pop('week_reason', None)
                    changed += 1
            elif isinstance(value, str) and value:
                if entry.get('week_reason') != value:
                    entry['week_reason'] = value
                    changed += 1
        if changed:
            state['reviews'] = entries
            save_state(path, state)
        return changed


def clear_week_reasons(path=None):
    """Remove `week_reason` from every review entry; return how many entries changed. Saves once
    when any entry changed, and writes nothing when none did."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        entries = reviews(state)
        changed = 0
        for entry in entries:
            if 'week_reason' in entry:
                entry.pop('week_reason', None)
                changed += 1
        if changed:
            state['reviews'] = entries
            save_state(path, state)
        return changed


def store_review(pull_request, pid, entry, path=None):
    """Replace the model, capability, tried and waiting fields of the entry `pid` holds, copy
    `effort` when the entry has it, remove it when the entry names a model with none, and set or
    remove its `week_reason`."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        entries = reviews(state)
        for held in entries:
            if held.get('pull_request') == pull_request and held.get('pid') == pid:
                for field in ('model', 'capability', 'tried'):
                    if field in entry:
                        held[field] = entry[field]
                if 'effort' in entry:
                    held['effort'] = entry['effort']
                elif 'model' in entry:
                    held.pop('effort', None)
                if 'week_reason' in entry:
                    held['week_reason'] = entry['week_reason']
                else:
                    held.pop('week_reason', None)
                held.pop('waiting', None)
                save_state(path, state)
                return True
        return False


def drop_review(pull_request, pid, path=None):
    """Remove the review that `pid` holds; none, no write."""
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        entries = reviews(state)
        kept = [entry for entry in entries
                if not (entry.get('pull_request') == pull_request and entry.get('pid') == pid)]
        if len(kept) != len(entries):
            state['reviews'] = kept
            save_state(path, state)


def start_reviews(policy, spawn, path=None, only=None):
    """Start the waiting reviews that fit, with `spawn(pull_request)`, which gives a pid. With
    `only`, start only the entry whose `pull_request` equals it without case when that entry is
    startable; start nothing when it names no startable review.

    Returns `(started, dropped, waiting, reason)`: the pull requests started, `(pull request,
    cause)` for each entry removed, how many still wait, and why one of them did not start.
    """
    path = default_state_path() if path is None else path
    with locked(path):
        state = load_state(path)
        refuse_closed(state)
        dropped = []
        kept = []
        for entry in reviews(state):
            name = entry.get('pull_request')
            strings = ('pull_request', 'owner', 'requested', 'queued')
            if (not all(isinstance(entry.get(key), str) for key in strings)
                    or not _is_int(entry.get('failures')) or entry['failures'] < 0):
                dropped.append((name if isinstance(name, str) else '-', 'a damaged entry'))
                continue
            if not review_held(entry):
                if entry.get('accepted') is not True:
                    dropped.append((name, 'never accepted'))
                    continue
                if entry.get('pid') is not None:
                    entry.update(pid=None, held=None, failures=entry['failures'] + 1)
                    entry.pop('detached', None)
                    if entry['failures'] >= REVIEW_TRIES:
                        dropped.append((name, f'{entry["failures"]} failures'))
                        continue
            kept.append(entry)
        if 'reviews' in state:
            state['reviews'] = kept
        rows = [row for row in state['rows'] if is_alive(row.get('pid'))]
        slots = policy['slots']
        per_owner = policy['per_owner']
        waiting = waiting_reviews(state)
        startable = startable_reviews(state)
        if only is not None:
            startable = [entry for entry in startable
                         if isinstance(entry.get('pull_request'), str)
                         and entry['pull_request'].lower() == str(only).lower()]
        started = []
        owners = []
        reason = None
        for entry in startable:
            if len(rows) + len(started) >= slots:
                reason = f'slots full {len(rows) + len(started)}/{slots}'
                break
            owner = entry['owner']
            count = _count_owner(rows, owner) + owners.count(owner)
            if count >= per_owner:
                reason = f'per_owner cap {count}/{per_owner} for {owner}'
                continue
            try:
                pid = spawn(entry['pull_request'])
            except OSError as err:
                reason = f'spawn failed: {err}'
                break
            entry.update(pid=pid, held=utc_now())
            started.append(entry['pull_request'])
            owners.append(owner)
        if reason is None and len(startable) < len(waiting):
            if any(isinstance(entry.get('week_reason'), str) and entry['week_reason']
                   for entry in waiting):
                reason = 'the Claude week limit'
            else:
                reason = 'resting after a failure'
        save_state(path, state)
        return started, dropped, len(waiting) - len(started), reason


# ---- the money ---------------------------------------------------------------------------------

def measured_cost(env=None):
    """Sum the `cost <value>` lines in the launcher's own session state files, to two decimals."""
    env = os.environ if env is None else env
    cache = env.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    directory = os.path.join(cache, 'agent_workflow', 'opencode', 'sessions')
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return 0.0
    total = 0.0
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(directory, name), encoding='utf-8') as f:
                state = json.load(f)
        except (OSError, ValueError):
            continue
        summary = state.get('summary') if isinstance(state, dict) else None
        if not isinstance(summary, str):
            continue
        for line in summary.split('\n'):
            if line.startswith('cost '):
                try:
                    total += float(line[len('cost '):].strip())
                except ValueError:
                    continue
    return round(total, 2)


def _numeric(value):
    return float(value) if _is_number(value) else None


def _credits_answer(payload):
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return None
    total = _numeric(data.get('total_credits'))
    used = _numeric(data.get('total_usage'))
    if total is None or used is None:
        return None
    return total - used


def _key_answer(payload):
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return None
    remaining = _numeric(data.get('limit_remaining'))
    if remaining is not None:
        return remaining
    limit = _numeric(data.get('limit'))
    used = _numeric(data.get('usage'))
    if limit is None or used is None:
        return None
    return limit - used


def _fetch_json(opener, url, key, timeout):
    request = urllib.request.Request(
        url, headers={'Authorization': f'Bearer {key}', 'Accept': 'application/json'})
    response = opener(request, timeout=timeout)
    try:
        body = response.read()
    finally:
        close = getattr(response, 'close', None)
        if close is not None:
            close()
    if isinstance(body, bytes):
        body = body.decode('utf-8')
    return json.loads(body)


def credit_state(env=None, opener=urllib.request.urlopen, timeout=5, out=sys.stderr):
    """The remaining provider credit, and the launcher's measured cost. A failed read is None."""
    env = os.environ if env is None else env
    cost = measured_cost(env)
    key = env.get('OPENROUTER_API_KEY')
    if not key:
        return None, cost
    answers = []
    for url, parse in ((CREDITS_URL, _credits_answer), (KEY_URL, _key_answer)):
        try:
            payload = _fetch_json(opener, url, key, timeout)
        except Exception:
            continue
        value = parse(payload)
        if value is not None:
            answers.append(value)
    if answers:
        return min(answers), cost
    print('orchestrator: credit unread', file=out)
    print(f'orchestrator: measured cost {cost:.2f} USD', file=out)
    return None, cost
