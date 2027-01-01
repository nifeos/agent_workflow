# The duties of the repo-owner and their new places

This is the list part 4 of
[nifeos/agent_workflow#821](https://github.com/nifeos/agent_workflow/issues/821) requires before
anything of `agents/repo-owner.md` is removed: every duty and its new place in the queue. **new**
marks a place built in part 4; others exist. Once reviewed, each row is carried out; part 5
removes the role.

## The role, its load and its limits

| Duty in `agents/repo-owner.md` | New place |
|---|---|
| Hold the single-threaded seat of one repository, and take, heartbeat and release its lease. | Gone. No seat and no lease. A start takes the next free slot from the one list (`#943`, `#853`, `#772`). |
| Lead the roadmap, customers, dependencies, settings and record. | Order is `Priority` and the order of work (`#853`); dependencies are `deps.py` and the issue-state step; settings are settings-request issues and a pass job; the record is a lane's senior and `technical-writer`; requests go to triage. |
| Never write code, resolve a conflict, arm or merge by hand. | Every lane role keeps its own limits. There is no owner role to hold this one. |
| Hard limits: no minted section, milestone or name; no secret read; no membership, access, visibility, plan or bill change; no ruleset or branch protection weakening without recorded approval; no kill of others; no CI polling; leave nothing undone. | Every role keeps them; the seat's go. |
| Load the repository's `AGENTS.md`, `config.toml`, the skills, and the record and settings. | Every role reads the target `AGENTS.md` and its skills; `config.toml` stays shared, without its `[lease]` and `ledger` keys in part 5. |

## Start of every turn

| Duty | New place |
|---|---|
| `lease.py status`, `acquire` and `heartbeat`. | Gone in part 5. |
| Read the ledger issue, settle `requested` lines, and update its sections. | Gone. `ledger.py render` prints state on demand, writes nothing. `Not doing` reasons become issue comments; `Health` notes become host state or the check's issue; `Next` is the order of work; `requested` lines are the queue's (`#943`). |
| Render the ownership table and name open drafts with owner `none`. | `ownership_table` and the shepherd's sweep; "The stalled draft" in `skills/queue/SKILL.md` gives it an ask; the pass `status` names what stands still. |
| Read the inbox (`inbox.py read`) and read one item (`inbox.py item`). | The triage job (`script/orchestrator_triage.py` with `triage.py inbox`, part 2 of `#821`), and `issue-triager` for missing fields (`#1035`). |
| Run `app_installations report` daily on the report repository and record its result in Health. | **New pass job**: once a UTC day, run it for `report_repository` and file or name the mismatch issue; state is a host file. |
| Handle asks and rulings with `ruling.py asks`/`pending`, apply and record a ruling. | One-way asks: the pass ask labeler, the architect, and a **new pass job** for `ruling.py pending`/`apply`; a lane or writer records the decision. Two-way doors: the lane's senior rules provisionally; its reviewer checks it. Labeler holds stay his alone. |
| Check hold labels, ask whether each wait is still true, and release one that is over with `triage.py release`. | The issue-state step classifies waits; a **new pass job** releases an over hold with `triage.py hold`/`release`. Part 5 removes `needs-owner` and gives each issue its real wait. |
| Run `deps.py migrate` for the repository. | **New pass job** (with the issue-state or triage job) runs `deps.py migrate` per repository, or the lane's senior runs it. |
| Run `triage.py migrate`: dry run each turn; `--write` only under a non-provisional `Ruling:` on `#314` or later. | **New work** of the triage job: it runs the dry run each turn; a live write waits for that ruling. |
| Top up with lanes for launchable issues, and request a start when slots are full. | The pass `THE ISSUE STARTS` (`#943`), order of work (`#853`), slot model (`#772`), queued starts and `opencode_junior drain`. |
| Follow the executive's temporary directions in a brief; leave undone and report one that goes against the definition, names no end, or whose end has come. | Every role that receives the brief; the brief's limits remain. |
| Drain the inbox and release the seat. | The triage job drains the inbox. Releasing the seat is gone in part 5. |

## The roadmap

| Duty | New place |
|---|---|
| Every request becomes an issue; sources include roadmap, checks, users, the decision-maker, security and other repositories. | Whoever files uses the Work or escaped-defect form; the triage job labels and fills it; the lane's senior writes the brief. |
| Triage an issue and set its level; add the ready label. | `issue-triager` (`#1035`) with `triage.py`; `Priority` is the level. |
| Keep Priority true at triage and when it changes with `triage.py set-priority`; run `text-priority` each turn; a trusted `main-red` label makes it urgent. | **New work** of the triage job and issue-state step; `triage.py` stays. |
| Record-shaped work goes to the repository's own record. | The lane's senior or `technical-writer` edits the owning record; no other record is edited. |
| Keep the ledger's seven sections: `Now`, `Next`, `Blocked`, `Requests from`, `Dependencies`, `Not doing` and `Health`. | Gone. `ledger.py render` prints what GitHub records; `Not doing` reasons become issue comments; standing orders become `Priority`, a dependency or `Not before:`. |
| `ledger.py render --write`, its counts and its body edits. | `ledger.py render` alone, with no write. |
| `Next` is authoritative; keep the architect's order and directions file; never change Priority. | The order of work (`#853`) and `Priority` decide; the pass reads `Issues first:` in the directions file (`orchestrator_directions.py`). |
| Give every refusal a reason in `Not doing`, close with a reason and say where the work landed. | A comment on the issue gives the reason; `issue-triager`, a lane's senior or the merge records close it with its evidence. |
| Order work so two lanes in flight do not change the same file, and keep work in progress within the queue. | The pass order and the shared-files limit that part 5 keeps; `script/orchestrator_issue_states.py` reports the wait. |
| Treat an empty ready queue as a finding. | The issue-state `free-waiting` alarm and pass `status`. |
| Run the name census, group items, and put each question on its item as an ask that fails the two-way test (a public name). | The lane's senior or the executive runs the census; the ask goes to the architect. |

## Triage

| Duty | New place |
|---|---|
| Ask the four questions at triage and again before a lane starts. | `issue-triager` at triage; the lane's senior before a start. |
| Close, rewrite or hold a stale fleet-filed issue; comment with evidence on one that cannot be closed. | **New work** of the existing triage job (`issue-triager`, pass triage step); a person's, outside, or `needs-architect`/`architect-ruled` issue gets a comment. |
| `triage.py revisit`: up to three old open issues each run. | **New work** of the same triage job. |
| Act within the triage budget; skip an issue with a trusted `Triage: missing` comment; fill a fleet-agent issue's missing fields. | The triage job's budget, `triage.py missing` and `issue-triager` (`#1035`, `#1158`). |
| When a field cannot be filled without inventing a fact, do not guess: ask and hold; fill only what the text and trusted links support. | **New work** of the triage job and `issue-triager`; the wait becomes an `Ask:` hold. |
| Report lapsed claims (`triage.py claimed`) and release a lane claim. | The issue-state step settles a lapsed claim (`#1148`, part 1 of `#1136`); `#1149` (part 2) removes the pass's second-round claim seating. A hand assignment stays. |
| Report `triage.py pieces`. | The triage job and lane's senior. |
| Open the release tag and soak issues before a release pull request. | The lane's senior opens them as issues in the list; a release step is an issue or a job in the list. |
| Take an escaped defect's first level from its Severity, and set its issue type. | `triage.py inbox` in the triage job, with the escaped-defects skill. |
| Keep the cleanup issue, hold it with `batching`, and move or close its lines. | The triage job and lane's senior; the `batching` hold stays. |
| Apply the trust gate before reading any text; accept or withhold an outside item. | `trust.py` and the intake role. |
| Apply the host-account filer rule and the stale-repository trigger. | The triage job (`script/orchestrator_triage.py` and `triage.py`). |
| A triage-only owner run. | Gone. Triage is a job in every pass. |

## Asks and rulings

| Duty | New place |
|---|---|
| Be the independent reviewer of asks and rule two-way doors provisionally. | The lane's senior rules a two-way door provisionally; its reviewer checks it. A one-way door goes to the architect; the pass ask labeler labels it. |
| Read a labeler hold, test it with the repository's rules, and post a recommendation. | The lane's senior and reviewer; the shepherd or pass routes one whose owner line is `none`. Only his ruling releases it, through `ruling.py release`. |
| Act on `ruling.py asks` verdicts (`owner`, `review`, `architect`, `no-ask`), swap labels, withdraw an ask, or post the confirmation form. | The pass ask labeler, lane senior, reviewer and shepherd; the `architect-ruled` and labeler-hold rules stay. |
| Keep the two confirmations (outward step, and steps only the architect can do). | The same, on the item; the decision-maker replies with `Ruling:`. |
| Apply a standing ruling and the two-way test to the options left. | The lane's senior and its reviewer, in `skills/writing/SKILL.md`. |
| Record a ruling where the repository keeps decisions, and unblock or launch the work. | A lane or `technical-writer` records it; the pass starts the unblocked issue; the shepherd arms an unblocked pull request; a briefed senior edits its draft. |
| Run `ruling.py pending` and `ruling.py apply`, and remove the ask's hold. | **New pass job** (or the lane's senior for its item), with `ruling.py`; the hold is released by the same job. |

## Dependencies

| Duty | New place |
|---|---|
| Own the issue and pull request graph: native edges, `Blocked-by:`/`Blocks:`, cross-repository edges, clearing rules, `deps.py migrate`, `graph` and `check`. | The triage job, issue-state step and a **new pass job** run `deps.py`; a lane's senior edits its pull request body. |
| Give every hold its readable reason: native dependency, `needs-architect` with `Ask:`, `needs-settings`, `needs-bench`, `Not before:`, or `Waits for:` with who and when. | The triage job and issue-state step; part 5 removes `needs-owner` and gives each issue its real wait or no hold. |
| File an issue that a pull request closes when it closes none, and add `Closes #N`. | The lane's senior; `request.py open` files it in another repository. |
| When a lane stops on another issue, record that issue as a native dependency and check for a loop. | The lane's senior; `deps.py` and the findings check report circles. |
| Never point a pin at an unmerged branch; the bump lands after the upstream merge in its own pull request. | The lane's senior and reviewer; a pin bump is its own issue or pull request. |
| When a lane pull request cannot merge until a wait its issue does not name, record the wait on the issue and close the pull request with `script/close_pull_request`; its branch stays. | The lane's senior and the shepherd. |
| Report circles and waits that need an owner (`findings.py`). | A **new pass job** turns an unread finding into an issue or a job in the list, or hands it to the issue-state alarm engineer. |

## Delegation and the top-up

| Duty | New place |
|---|---|
| Write the brief from the issue, choose the role, and start a senior or junior on a lane. | The pass issue starts (`#943`), the lane's senior for its hand-off, and the shepherd for an open pull request; the slot model is `#772`. |
| Review a lane's report and specification; route a red check that read nothing to the shepherd; put a lane's child in the agent ledger. | The reviewer roles, shepherd and launcher's `agent_id` line. |
| Carry the checklist line of a `crate-workflows` pin move, and start a junior for a Dependabot check that a line names. | The lane's senior and the shepherd, as today. |
| Say how a lane ends and withhold arming in the brief's words. | Every senior and its brief, as today. |
| Bundle small related issues into one lane. | `issue-triager` proposes the bundle (part 2 of `#821`); the pass order and the lane's senior carry it out. |
| Top up while slots are free; keep the cap and slots; request one start at the cap; report what was not launched. | The pass `THE ISSUE STARTS` (`#943`), order of work (`#853`), slot model (`#772`), `opencode_junior drain` and `status`; the cap goes with `#772`. |
| Act on `script/stale_lanes` lines for `review` and `new-lane (review answered)`. | The pass, the sweep and the shepherd, as today. |
| Launch nothing that outlives your run, except a requested start. | Only the pass's queue starts outlive a session; a requested start is the one exception. |
| Apply the six tests of the launchable test and the launchable count. | `triage.py`, `trust.py`, `deps.py` and the pass; the tracked repository list replaces the ledger label. |
| Handle an issue that only merged parts hold. | The issue-state step and the pass, with `#1150`. |
| Hold an issue that a lane returned without a pull request, and write every refusal reason. | The triage job, the issue-state step and the pass `status`; the reason is an issue comment. |
| Read and clear `requested` lines. | The launcher queue and the pass. |

## Drain, cross-repository requests, settings and the record

| Duty | New place |
|---|---|
| Drain the inbox, write the ledger, release the lease. | The triage job reads the inbox; the ledger and lease are gone in part 5. |
| Open a request issue in another repository, or draft and post third-party correspondence with the approver. | A lane's senior or the executive uses `request.py` and `outbound.py` with the same approval; the target's triage job triages it. |
| Treat settings as code; open a `Settings request:` issue for drift held `needs-settings`; repair labels with `label_repair.py`. | A lane's senior opens the settings PR or issue. **New** settings and labels check job files or names the issue; the orchestrator session applies it; label repair is **new** pass or lane work, no lease. |
| Record the settings and labels reading in Health. | Host state, or a comment on the issue the check filed. |
| Own the repository's own record. | The lane's senior and `technical-writer`; no role edits another record. |

## Reporting

| Duty | New place |
|---|---|
| Keep the ledger as the standing report, updated every turn; put a decision for the decision-maker on its item. | `status`, `standing.json`, `deadline.json`, `issue_status`, `findings.py` and `pull_request_figures` report; `ledger.py render` prints on demand; decisions stay asks. |
| Measure routed issues, triaged and untriaged counts, ready depth, work in progress, slots, drift, weekly reds, escaped defects and attention. | The same scripts and pass `status`; `triage.py blockers` stays. |
| Report in the fixed form, with `Result: <turn> <the ledger issue's URL>`, and release the seat before the report is final. | Each role keeps its own report form and `Result` line; the ledger URL and seat release go with them. |
| Leave nothing undone: do it, or capture it in an issue, request, brief or pull request. | Every role keeps this limit. |

## The new jobs part 4 builds

The **new** places name seven jobs: daily `app_installations report`; `ruling.py
pending`/`apply`; hold release; `deps.py migrate`; triage close, rewrite and revisit; findings
into issues; and settings/labels checks. Lapsed-claim settlement: `#1148` and `#1149` (parts 1 and
2 of `#1136`).
