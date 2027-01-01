# The duties of the repo-owner and their new places

This is the list that part 4 of
[nifeos/agent_workflow#821](https://github.com/nifeos/agent_workflow/issues/821) requires before
anything of `agents/repo-owner.md` is removed. Every duty of the role is here with the place that
takes it in the one queue. A place marked **new** is built in part 4; the others exist. Once this
list is reviewed, each row is carried out and part 5 removes the role.

## The role, its load and its limits

| Duty in `agents/repo-owner.md` | New place |
|---|---|
| Hold the single-threaded seat of one repository, and take, heartbeat and release its lease. | Gone. No seat and no lease. A start takes the next free slot from the one list (`#943`, `#853`, `#772`). |
| Be the repository's leader for its roadmap, customers, dependencies, settings and record. | Divided: order is `Priority` and the order of work (`#853`); dependencies are `deps.py` and the issue-state step; settings are settings-request issues and a pass job; the record is a lane's senior and `technical-writer`; customers and requests go to the triage job. |
| Never write code, resolve a conflict, arm or merge by hand. | Every lane role keeps its own limits. There is no owner role to hold this one. |
| The hard limits: no minted section, milestone or name; no secret read; no membership, access or ruleset change; no kill of another's process; no CI polling; leave nothing undone. | They stay in the roles they bind: `senior-engineer`, `pull-request-reviewer`, `executive`, `organization-steward`, `shepherd`, `bench-operator` and the writing skills. The seat's own limits go with it. |
| Load the repository's `AGENTS.md`, `config.toml`, the queue and writing skills, the escaped-defects skill, and the record and settings. | Every role still reads the target repository's `AGENTS.md` and its skills. `config.toml` remains the shared configuration for trust, labels, models, triage, outbox and governance; its `[lease]` and `ledger` keys go in part 5. |

## Start of every turn

| Duty | New place |
|---|---|
| `lease.py status`, `acquire` and `heartbeat`. | Gone in part 5. |
| Read the ledger issue, settle its `requested` lines, and update its sections. | Gone. `ledger.py render` prints a repository's state on demand and writes nothing. `Not doing` reasons become issue comments; `Health` notes become host state or the issue a check files; `Next` is the order of work. `requested` lines are the launcher queue's (`#943`). |
| Render the ownership table and name open drafts with owner `none`. | `script/ownership_table` and the shepherd's sweep. "The stalled draft" in `skills/queue/SKILL.md` gives a stalled draft its ask; the pass `status` names what stands still. |
| Read the inbox (`inbox.py read`) and read one item (`inbox.py item`). | The triage job (`script/orchestrator_triage.py` with `triage.py inbox`, part 2 of `#821`), and `issue-triager` for missing fields (`#1035`). |
| Run `script/app_installations report` once a day on the report repository and record the result in Health. | **New pass job**: once a UTC day on the host, run the report for the configured `report_repository` and file or name the mismatch issue; its state lives in a host file, not in a ledger. |
| Handle asks and rulings: `ruling.py asks`, `ruling.py pending`, apply a ruling, record it. | One-way asks and rulings: the pass ask labeler (`script/orchestrator_asks.py`), the architect, and a **new pass job** that runs `ruling.py pending` and `apply` and has a lane or `technical-writer` record the decision. Two-way doors: the lane's senior rules provisionally and its reviewer checks the ruling. Labeler holds remain the architect's alone. |
| Check the hold labels (`needs-owner`, `needs-settings`, `needs-bench`, `batching`), ask whether each wait is still true, and release one that is over with `triage.py release`. | The issue-state step (`script/orchestrator_issue_states.py`) classifies each wait; a **new pass job** releases a hold label whose wait is over, with `triage.py hold`/`release`. Part 5 removes `needs-owner` and gives each issue its real wait. |
| Run `deps.py migrate` for the repository. | **New pass job** (with the issue-state or triage job) runs `deps.py migrate` per repository, or the lane's senior runs it. |
| Top up the repository with lanes for its launchable issues, and request a start when the slots are full. | The pass `THE ISSUE STARTS` (`#943`), the order of work (`#853`), the slot model (`#772`), queued starts and `script/opencode_junior drain`. |
| Drain the inbox and release the seat. | The triage job drains the inbox. Releasing the seat is gone in part 5. |

## The roadmap

| Duty | New place |
|---|---|
| Every request becomes an issue; sources include the roadmap, checks, users, the decision-maker, security and other repositories. | Whoever files uses the Work or escaped-defect form. The triage job labels and fills it; the lane's senior writes the brief from it. |
| Triage an issue and set its level; add the ready label. | `issue-triager` (`#1035`) with `triage.py`; `Priority` is the level. |
| Record-shaped work goes to the repository's own record. | The lane's senior or `technical-writer` edits the owning record; no other record is edited. |
| Keep the ledger's `Now`, `Next`, `Blocked`, `Requests from`, `Dependencies`, `Not doing` and `Health` sections. | Gone. `ledger.py render` prints what GitHub records on demand. `Not doing` reasons become issue comments; a standing order that still stands becomes `Priority`, a native dependency or a `Not before:` line. |
| `ledger.py render --write`, its counts and its body edits. | `ledger.py render` alone, with no write. |
| `Next` is authoritative; keep the architect's order and the directions file; never change Priority. | The one order of work (`#853`) and the native `Priority` field decide. The directions file's `Issues first:` line is read by the pass (`script/orchestrator_directions.py`). |
| Give every refusal a reason in `Not doing`, close with a reason and say where the work landed. | A comment on the issue gives the reason; `issue-triager`, a lane's senior or the merge records close it with its evidence. |
| Order work so two lanes in flight do not change the same file, and keep work in progress within the queue. | The pass order and the shared-files limit that part 5 keeps; `script/orchestrator_issue_states.py` reports the wait. |
| Treat an empty ready queue as a finding. | The issue-state `free-waiting` alarm and pass `status`. |

## Triage

| Duty | New place |
|---|---|
| Ask the four questions at triage and again before a lane starts. | `issue-triager` at triage; the lane's senior before a start. |
| Close, rewrite or hold a fleet-filed issue that no longer applies, and comment with evidence on one that cannot be closed. | **New triage job** (the `issue-triager` role and the pass triage step) with the same limits: a person's issue, an outside issue, and an issue with `needs-architect` or `architect-ruled` get a comment, not a close. |
| `triage.py revisit`: up to three old open issues each run. | The same triage job. |
| Act within the triage budget; skip an issue with a trusted `Triage: missing` comment; fill a fleet-agent issue's missing fields. | The triage job's budget, `triage.py missing` and `issue-triager` (`#1035`, `#1158`). |
| Report lapsed claims (`triage.py claimed`) and release a lane claim. | The issue-state step settles a lapsed lane claim (`#1136`); the pass's second-round claim seat goes in part 4. A hand assignment is left alone. |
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
| Be the independent reviewer of asks and rule two-way doors provisionally. | The lane's senior rules a two-way door provisionally, and the pull request's reviewer checks the ruling. A one-way door still goes to the architect; the pass ask labeler labels it (`script/orchestrator_asks.py`). |
| Read a labeler hold, test it with the repository's rules, and post a recommendation. | The lane's senior and its reviewer; the shepherd or pass routes a pull request whose owner line is `none`. Only the architect's ruling releases a labeler hold, through `ruling.py release`. |
| Act on `ruling.py asks` verdicts (`owner`, `review`, `architect`, `no-ask`), swap labels, withdraw an ask, or post the confirmation form. | The pass ask labeler, the lane's senior, its reviewer and the shepherd, by the same rules. The `architect-ruled` and labeler-hold rules stay. |
| Keep the two confirmations (outward step, and steps only the architect can do). | The same, on the item; the decision-maker replies with `Ruling:`. |
| Apply a standing ruling and the two-way test to the options left. | The lane's senior and its reviewer, in `skills/writing/SKILL.md`. |
| Record a ruling where the repository keeps decisions, and unblock or launch the work. | A lane or `technical-writer` records it; the pass issue starts launch the unblocked issue; the shepherd arms an unblocked pull request; a senior briefed with the ruling edits its draft. |
| Run `ruling.py pending` and `ruling.py apply`, and remove the ask's hold. | **New pass job** (or the lane's senior for its item), with `ruling.py`; the hold is released by the same job. |

## Dependencies

| Duty | New place |
|---|---|
| Own the issue and pull request graph: native edges, `Blocked-by:` and `Blocks:` lines, cross-repository edges, clearing rules, `deps.py migrate`, `graph` and `check`. | The triage job, the issue-state step and a **new pass job** run `deps.py`; a lane's senior edits its pull request body. |
| Give every hold its readable reason: a native dependency, `needs-architect` with an `Ask:`, `needs-settings`, `needs-bench`, `Not before:`, or `Waits for:` with its who and when. | The triage job and the issue-state step. `needs-owner` goes in part 5: each issue that carries it gets the wait it really has, or no hold at all. |
| File an issue that a pull request closes when it closes none, and add `Closes #N`. | The lane's senior; `request.py open` files it in another repository. |
| When a lane stops on another issue, record that issue as a native dependency and check for a loop. | The lane's senior; `deps.py` and the findings check report circles. |
| Report circles and waits that need an owner (`findings.py`). | A **new pass job** turns an unread finding into an issue or a job in the list, or hands it to the issue-state alarm engineer. |

## Delegation and the top-up

| Duty | New place |
|---|---|
| Write the brief from the issue, choose the role, and start a senior or junior on a lane. | The pass issue starts (`#943`), the lane's senior for its hand-off, and the shepherd for an open pull request; the slot model is `#772`. |
| Review a lane's report and its pull request's specification; route a red check that read nothing to the shepherd; put a lane's child in the agent ledger. | The reviewer roles, the shepherd and the launcher's `agent_id` line, as today. |
| Carry the checklist line of a `crate-workflows` pin move, and start a junior for a Dependabot check that a line names. | The lane's senior and the shepherd, as today. |
| Say how a lane ends and withhold arming in the brief's words. | Every senior and its brief, as today. |
| Bundle small related issues into one lane. | `issue-triager` proposes the bundle (part 2 of `#821`); the pass order and the lane's senior carry it out. |
| Top up while slots are free; use the order of work; keep the cap and slots; request one start at the cap; report what was not launched. | The pass `THE ISSUE STARTS` (`#943`), the order of work (`#853`), the slot model (`#772`), `script/opencode_junior drain` and `status`. The cap goes with `#772`. |
| Act on `script/stale_lanes` lines for `review` and `new-lane (review answered)`. | The pass, the sweep and the shepherd, as today. |
| Apply the six tests of the launchable test and the launchable count. | `triage.py`, `trust.py`, `deps.py` and the pass; the tracked repository list replaces the ledger label. |
| Handle an issue that only merged parts hold. | The issue-state step and the pass, with `#1150`. |
| Hold an issue that a lane returned without a pull request, and write every refusal reason. | The triage job, the issue-state step and the pass `status`; the reason is an issue comment. |
| Read and clear `requested` lines. | The launcher queue and the pass. |

## Drain, cross-repository requests, settings and the record

| Duty | New place |
|---|---|
| Drain the inbox, write the ledger, release the lease. | The triage job reads the inbox; the ledger and lease are gone in part 5. |
| Open a request issue in another repository, or draft and post third-party correspondence with the approver. | A lane's senior or the executive uses `request.py` and `outbound.py`, with the same approval; the target's triage job triages the request. |
| Treat settings as code, open a `Settings request:` issue for live drift held `needs-settings`, and let the orchestrator session apply it; repair labels with the palette and `label_repair.py`. | A lane's senior opens the settings pull request or the settings-request issue. The settings check job files or names the issue; the orchestrator session applies it (`skills/queue/SKILL.md`, "Settings requests"). Label repair becomes a pass job or a lane's work, without a lease. |
| Record the settings and labels reading in Health. | Host state, or a comment on the issue the check filed. |
| Own the repository's own record. | The lane's senior and `technical-writer`; no role edits another record. |

## Reporting

| Duty | New place |
|---|---|
| Keep the ledger as the standing report and update it every turn; put a decision for the decision-maker on its item. | `script/orchestrator status`, `standing.json`, `deadline.json`, `issue_status`, `findings.py` and `pull_request_figures` report the fleet; `ledger.py render` prints one repository on demand; decisions stay asks on their item. |
| Measure routed issues, triaged and untriaged counts, ready depth, work in progress, slots, drift, weekly reds, escaped defects and attention. | The same scripts and pass `status`; `triage.py blockers` stays. |
| Report in the fixed form, with `Result: <turn> <the ledger issue's URL>`, and release the seat before the report is final. | Each role keeps its own report form and `Result` line; the ledger URL and seat release go with them. |
| Leave nothing undone: do it, or capture it in an issue, request, brief or pull request. | Every role keeps this limit. |

## The new jobs part 4 builds

The rows marked **new** are these jobs in the one list. Each is a pass step or a short-lived agent
with its own brief, reads only what the pass already read where it can, and files an issue when it
finds work:

1. The daily `script/app_installations report` job.
2. The `ruling.py pending` and `apply` job.
3. The hold-release job for a hold label whose wait is over.
4. The `deps.py migrate` job.
5. The triage job's close, rewrite, revisit and lapsed-claim work, with `#1136`.
6. The findings job for an unread `findings.py` finding.
7. The settings and labels check job.
