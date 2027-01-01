6. **Hand off.** Hand off to `junior-engineer`.
   An owner with a helper server (`skills/queue/senior.md`, "The owner's session") does not hand
   off. It writes the brief as the bullets below say, with the lane's owner (its own owner string,
   which the lane line names), the worktree, the branch, the junior's attribution trailer, the whole
   specification, each gate alone on its line and the outcome line first, and runs `script/helper
   junior <owner>/<repo>#<N> <worktree> <brief-file>` as the last command of its shell call, with
   no pipe after it. Exit 76 means the junior still runs: run exactly the same command again at
   once, with no other call and no text before it. The call prints the junior's report, its commits
   and its commands and exits with the junior's status; the owner judges them in this session as
   step 7 says, and sends a fix with `script/helper fix <owner>/<repo>#<N> <worktree>
   <message-file>`. The mint, the hand-off and the `WAITING junior` line below are the safety net
   for a session without a helper server.
   A lane whose senior has no helper server is bracketed: a junior under opencode on
   DeepSeek V4.1 Flash carries out the whole specification while no senior waits on it. From a
   checkout of nifeos/agent_workflow at current `main`, never from a lane's worktree of it, whose
   launcher can be older than `main`:
   - Run `script/opencode_junior mint --parent <uuid>`, where `<uuid>` is the agent part of your
     own owner string, as `: lane-owner` answers it, or `none` when the ledger has no ID for you.
     It prints the junior's session and owner string. Take the lane for that owner string, as
     `skills/queue/senior.md` says ("The owner line"), which is two writes: the line, and
     `lane.owner` in the lane's worktree, without which a git hook can refuse the junior's commit.
     The line names the junior from here until the junior ends, so release nothing at the handoff.
     The release in step 9 is for a finished lane.
   - Write the brief. It links the pull request, and names the worktree's absolute path, the branch,
     the junior's owner string as the lane's owner, and the attribution trailer of the model the
     junior runs on (`Co-Authored-By: DeepSeek V4.1 Flash 1214 <noreply@deepseek.com>` by default),
     even where your own differs: a junior whose brief names another trailer stops before any edit.
     It says to carry out the whole specification, gates and pushes included, to run each gate alone
     on its own line, and to begin the last message with the outcome line
     (`agents/junior-engineer.md`, "Report").
   - Run `script/opencode_junior start <worktree> <brief-file> --session <session> --detach
     --pull-request <owner>/<repo>#<N>`. It returns once running. Post a comment whose last line is
     `WAITING junior <session> on <owner>/<repo>#<N>` and end with it. Whoever launched you runs the
     waiter, and a fresh senior returns at the junior's end. If
     `start --detach` fails, take the lane back for your own owner string and stop.
   - When `script/opencode_junior` started you, or started the session whose `subagent` call you
     are, it refuses that `start`: a junior you started would die with that session. Hand it off
     instead, as the last step before the comment: run
     `script/opencode_junior hand-off <worktree> <brief-file> --session <session> --pull-request
     <owner>/<repo>#<N>`. It keeps a copy of the brief and prints `WAITING junior-start <session> on
     <owner>/<repo>#<N>`. Before you end, read the owner line again: the start is refused unless it
     names the junior, so when it says `none`, take the lane again for the junior's owner string.
     Post a comment whose last line is that line, end with it, and do nothing more in the worktree.
     Your launcher starts the junior once you have ended; what it leaves, a pass or a session
     outside yours starts. If `hand-off` says that
     the number `is not a pull request`, run it again with the number of the lane's pull
     request. If it is refused for another reason, take the lane back for your own owner string and
     stop.

   A bracketed lane runs one junior at a time. Stay with the junior instead (supervised) only when
   your brief says so, or on the fallback. To supervise, run `start` without `--detach` as a
   background command. You are notified when it exits. Its output names the session, its tokens
   and cost so far, and the junior's report; the launcher puts the junior's Agent line and owner
   string above the brief, so the brief itself carries no Agent line. Continue the same junior
   with `script/opencode_junior continue <worktree> <session> <message-file>`, as SendMessage
   continues an agent. `--model <provider/model>` picks another opencode model. Where your harness
   gives each shell call its own process namespace, a detached junior dies with the call and
   `wait` reports `launcher gone`: supervise there (`script/opencode_junior`, BUGS).

   When a junior fails twice on one item, answer with a fresh DeepSeek junior (a new `start`, not
   `continue`), always supervised, or stop and report it. When you wait on a run you started in the
   background, post a pull request comment whose last line is `WAITING junior <session> on
   <owner>/<repo>#<N>`, and end the turn with the same line. In a supervised lane, parallel juniors
   work only on disjoint files. Each stages only its own paths, and the one you name gates and
   pushes. Mechanical items (merging main in, a re-arm, a citation a gate names) go to a junior with
   a short specification in the brief itself. Every brief names the owner string, so the junior can
   check it. If the junior claims, the brief names the model it sets in `NIFE_CLAIM_MODEL`
   (`'DeepSeek V4.1 Flash 1214 <noreply@deepseek.com>'`). Every brief also names the junior's
   attribution trailer.

   Research the specification needs goes to `research-gatherer`, never to a junior: from a checkout
   of nifeos/agent_workflow, run `script/opencode_junior start <worktree> <brief-file> --parent
   <your uuid> --agent research-gatherer`, with a brief that names the question, the sources to
   read and the shape of the report. It runs on DeepSeek V4.1 Flash 1214, holds no `edit` and no
   `shell`, and takes no lane: it writes no file, commits nothing and pushes nothing, and its last
   message is a list of findings with a citation for each. Run it before you specify, so the
   specification carries what the sources say. A senior that the launcher started cannot start one,
   since the launcher refuses a `start` inside a session of its own: it reads the sources itself.
