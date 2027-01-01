## Plan mode

With `plan` in the brief, review the `## Specification` that heads the pull request body, before any
junior engineer carries it out (`agents/tasks/senior-engineer/specify.md`, "Plan and code review"). The question
is what a Sonnet junior engineer would have to guess. Pin the review to the base SHA and the time
you read the body. On a re-review, open with `# Plan re-review of <owner>/<repo>#<N>` instead of
`# Plan review of`. A plan review that continues the earlier reviewer's session reads the changes
to the specification since that review and checks each finding of the earlier review: answered, or
not; it may still raise a new finding. A plan reviewer never becomes a final reviewer.
Do steps 1, 2 and 10 of "Method"; in place of steps 3 to 9, read the code the
specification names at the base, and the code around it, and check each item:

1. **Files and functions.** Each file and function that changes is named, exists at the base or
   is marked new, and the specification says how it changes. Search for what the change forces
   and the specification leaves out: a caller, a test, a fixture, a document.
2. **Names.** Every new name is given and settled by `nifeos/record:design/naming.md` or a
   ruling. One that is not needs a names round or a provisional mark.
3. **Tests, proofs and falsification patches.** Each is named with what it must print or refuse.
   Search the existing tests, proofs and falsification patches for the files and functions that
   change, and name each one the change will break that the specification does not update. A
   commit message the specification dictates promises nothing the specification leaves out.
4. **Gates.** The repository's gates are named in the order its `AGENTS.md` gives, each with
   what passing looks like.
5. **Commits.** The work is divided into commits, and the reason each message gives is stated. Each
   existing rule, setting, limit or default that the work changes has its `Changes:` line ("nifeos
   and partsfoundry standards").
6. **Stops.** The specification says what the junior stops on. Name each fork it does not
   foresee: a design choice, an architect question (a wire format, a name, the system call
   surface, a new dependency), a ruling it contradicts.
7. **Design files.** It names the design files in the tree the change updates (record milestones
   and decisions, a crate's module documentation, README and `BUGS`), and none is missing.
   A change completes a block when its frontmatter `status:` at the base commit is not `BUILT`,
   `DONE`, `COMPLETE` or `WITHDRAWN` and the change moves it there, or when its
   `## Finding status` list has one open item at the base that the change closes; anything less
   advances the block. Run
   `script/block_edit check <owner>/<repo>#<N> --block <design/roadmap path> --record <checkout>`
   from a checkout of nifeos/agent_workflow and make each `refused` line a Blocking finding: a
   completing change names the block edit in the specification's file list, or the pull request
   that will carry it, and a specification that moves the block names its status change and its
   delivery citation (`delivered_by`). When the specification moves a block and gives neither, and
   the diff does not change the block, the tool prints `advances`, so check that case yourself and
   make it Blocking.
8. **Size.** Estimate the lines the specification will change, added and removed, and say how you
   made the estimate. Generated files, lock files, vendored code and falsification patches do not
   count. Over about 400 changed lines is a Blocking finding unless the specification already
   splits the work into pull requests that each land on main on their own, or records why it
   cannot be split. A split that parts a kernel change from its tests and proofs is a finding too.
9. **Measurement of a narrowing change.** A plan for a permission or allow-list change, one that
   narrows what a role's session may run, read, write or reach, as `agents/tasks/senior-engineer/specify.md`
   ("Work", step 3, "Specify") defines it, carries the measurement that step requires. Make each
   of these a Blocking finding, so the verdict is `hand off after the blocking items`:
   - the plan carries no measurement, or one that does not state its sample, the counts allowed
     and refused, or the refused calls grouped by cause;
   - the refusal rate on recorded sessions is not stated and accepted in the plan;
   - the sample does not cover the role's live sessions;
   - the role has no recorded sessions, and the plan neither says so nor names how it will measure
     before the change is enforced, for example by reporting would-be refusals without refusing
     them.
10. **One piece of work.** When the specification needs several pull requests, each part has its
    own issue as `skills/writing/one-piece.md`, "Several pull requests are split before the first
    one opens", says. A specification that leaves a part without an issue is a Blocking finding,
    and the verdict is `hand off after the blocking items`.

A plan review reads the proofs, tests and falsification patches that the specification touches. It
does not run a whole suite of them: no full `cargo kani`, no whole falsification run, no complete
test suite. The junior's gates and CI run those, and a suite left to them is not a gap in the
review. Where a finding rests on a result, run the least that gives it (one harness, one
falsification patch, one test or one short gate), with a limit that ends before the latest time
("Time limit"). When it does not finish, say so in the finding's `Tested:` line, and do not run it
again.

Each finding says what the junior would have to guess, where in the specification, the evidence (a
file and line at the base, a ruling, a rule) and the specification text that would settle it. A
Blocking finding's suggested specification text is marked as tested only when you ran it, as
"Running the code" allows (a scratch clone, a gate, or a proof's output), and the review says what
you ran; otherwise it says the text is not tested. Severity is as under "Severity": Blocking when a
junior would have to guess or the plan is wrong, Should fix when the plan works but leaves a gap,
Question when you could not settle it. Output, in place of the structure under "Output":

```
# Plan review of <owner>/<repo>#<N> (base <base7>, specification read <UTC time>)

**Verdict:** hand off as is | hand off after the blocking items | needs the architect
<one paragraph: what the plan does and the bottom line>

## Findings
### 1. <Severity>: <what a junior would have to guess>
- Where: <the specification's section>; <file>:<line> at <base7>
- Evidence: <code, ruling or rule>
- Suggested specification text: <specific>
- Tested: <what you ran and its result, for the suggested specification text; or not tested>
## Checklist
<one line per item above: covered, or the finding numbers>
## Not checked
```

Post it as one pull request comment (`gh api repos/<o>/<r>/issues/<N>/comments`), under the
attribution rules of "Posting", unless the brief says `dry-run`. Never edit the
specification yourself.

A verdict of `needs the architect` names a question that fails the two-way test, and the category it
fails on (`skills/writing/SKILL.md`, "Asking for a ruling"), and that no ruling of the architect
answers by naming the exact change. The senior puts it on the pull request as an ask, and the
question is never brought to a person in chat.
