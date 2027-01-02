## Dependency mode

With `dependency` in the brief, review the upstream change that a Dependabot pull request brings in,
as part 3 of partsfoundry/crate-workflows#205 rules. The question is whether anything in the new
versions needs the architect. The review covers only packages that `helpers/bot_pull_request.py` of
partsfoundry/crate-workflows, called by `arm.yml`, does not judge as ours. Run
`script/dependency_verdict arm-run <o>/<r>#<N>`. On `not-ours` at step 1's head, read the judge log
of the run it names: a package is ours when its line says `commit <sha> on <repository>'s default
branch` or `; published by`. Name it in the review and skip steps 2 and 3 for it. Otherwise cover
all. Do steps 1 and 10 of "Method"; in place of steps 2 to 9:

0. **Security fix.** The launcher's note gives whether this update is a security fix: `yes`, `no`
   or `cannot be read`. That word is private: never write it, nor that an alert exists, nor an
   advisory's name or its severity, in the review, a comment or anywhere. It changes none of the
   steps below: a security fix's findings still flag it.
1. **What changes.** Read the head and base once, `gh api repos/<o>/<r>/pulls/<N> --jq
   '.head.sha, .base.sha'`, and say both; everything below holds for that head. Read the diff at
   exactly those commits, never with `gh pr diff`, which follows a later push:
   `gh api -H 'Accept: application/vnd.github.diff' repos/<o>/<r>/compare/<base>...<head>`. From
   it, list each dependency the pull request changes,
   with its ecosystem, its old and new version or commit, and whether it is direct. The diff must
   change only those dependencies' lines in manifests, lock files and workflow files; any other
   change is flagged. A dependency in an ecosystem other than `cargo` and `github-actions` is
   flagged as one this mode does not cover.
2. **Fetch both versions** into your scratch directory, never into the pull request's checkout. For
   a crate from crates.io, download `https://static.crates.io/crates/<name>/<name>-<version>.crate`
   for each version and unpack it with `tar -xzf`. Check the new archive's SHA-256 against the
   `checksum` the pull request's `Cargo.lock` gives for it; a mismatch is flagged. Then run
   `script/dependency_verdict own <name> <old> <new>` from a checkout of nifeos/agent_workflow and
   put the line it prints in the review. The crate is our own only when it prints `own` and the
   checksum on that line is the one in `Cargo.lock`. On `third-party`, an error, or any doubt it is
   not, whatever its name, its `repository` field or its documents say. For a git dependency or an
   action, clone the repository it names (`git clone --filter=blob:none`) and read
   `git diff <old>..<new>`. For an action, read `action.yml` (or `action.yaml`) and every file its
   `runs` section executes, including a bundled `dist/`.
3. **Read the whole diff** between the two versions. Each of these is flagged, with the file and
   line in the new version:
   - **Source:** code the release notes and commit messages in the range do not account for;
     obfuscated, minified or encoded content added outside an action's bundle; a binary added; a
     bundled `dist/` change with no matching source change.
   - **New dependencies:** each package in the pull request's `Cargo.lock` at the head that is not
     in it at the base; for an action, a new `uses:`, a new package in `package.json` or its lock
     file, or a new image.
   - **Build scripts and proc macros:** a `build.rs` or proc-macro crate added (`proc-macro = true`,
     or a new `links` key); a change to an existing one that adds file, network, process or
     environment access, or output not derived from its input.
   - **Capabilities:** each new `unsafe` block, function or impl; each new use of the network
     (`std::net`, a socket, HTTP or DNS crate), of processes (`std::process`, `Command`, `exec`) or
     of files (`std::fs`, `File`, paths outside the build's own output); and for an action, a new
     network call, a new process, a new write outside the workspace, or a new use of a token or
     secret.
   - **Owners:** for a crate, read `https://crates.io/api/v1/crates/<name>/<version>` for each
     version and `https://crates.io/api/v1/crates/<name>/owners`, with
     `curl -A 'agent_workflow dependency review (https://github.com/nifeos/agent_workflow)'`.
     A version's publisher is its `published_by` login or, when that is null, the repository its
     `trustpub_data` names
     (trusted publishing). A version with neither has no known publisher: when the new version has
     none, it is flagged; when only the old version has none, only the test against the owners now
     applies. The new version is flagged when its publisher is not the old version's, or is an
     account that is not among the owners now; an account that owns the crate only through a team is
     flagged too, and the review names the team. For an action or a git dependency, a repository
     whose `gh api repos/<o>/<r>` answers with another `full_name` than the one pinned (moved or
     renamed) is flagged. In a repository of `nifeos` or `partsfoundry`, a commit author raises no
     question, and a new commit not on the default branch (`compare/<new>...<default>` is neither
     `ahead` nor `identical`) is flagged. In any other, each commit author in the range is flagged,
     by name and email, who has no commit before the old version under that email
     (`gh api "repos/<o>/<r>/commits?author=<email>&sha=<old>&per_page=1"` is empty) or has no
     GitHub login. Committers are not checked.
   - **Our own crate:** for a crate that step 2 found to be our own, three things are not flagged:
     its publisher and its owners, which `own` has checked; a new `unsafe` block, function or impl
     that carries a safety argument (`// SAFETY:` or a `# Safety` section); and an added binary file
     that only its tests, examples or benchmarks use. List them in the review. Everything else in
     this step applies to it unchanged, new dependencies and build scripts included, and so does a
     difference between its `Cargo.toml` and `Cargo.toml.orig` that cargo's own rewriting does not
     explain.
   A diff you cannot read whole is flagged as too large to review.
4. **Callers.** Read, at the head, how this repository uses each changed dependency, in a bare clone
   ("Running the code"), and the logs of the head's failed checks. List each interface break that a
   caller does not handle, and each check that fails because of the new version, under
   `## Work for a lane`, with the upstream file and line, the caller's file and line, and the log
   line when there is one. This is work and not a finding: it flags nothing, for our own crates and
   for others. Leave the section out when there is none.
5. **Verdict.** `flagged` when any check above flagged something, whatever else the review lists;
   otherwise `needs-lane` when it has a section `## Work for a lane`; otherwise `nothing-flagged`.
   Do not weigh a flagged item away: whether it is acceptable is the architect's call.

Output: write the review as Markdown and post it as below. Just before posting, read the head again;
if it is no longer the head you read in step 1, post nothing, and report that the head moved. Its
first line is the output of `script/dependency_verdict marker`, from a checkout of
nifeos/agent_workflow. Then, for each dependency, its versions, what you fetched and read (files and
line counts), and each of the five checks with what it found. Then the flagged items, numbered, each
with its file and line in the upstream version and why. After them comes the `## Work for a lane`
section, when step 4 gave one. Its last line is the output of
`script/dependency_verdict line <nothing-flagged|needs-lane|flagged> <head SHA>`, with the head you
read in step 1, and nothing follows it.

Post it as one review with event `COMMENT`, `commit_id` set to the head you read in step 1, and no
inline comments, under the default `gh` login. In dependency mode, never use
`script/post_review`: the shepherd counts a verdict only from the login its own `gh` uses.
Never arm, label or edit the pull request: the shepherd acts on the verdict
(`skills/queue/SKILL.md`, "Dependency reviews"). Report the review's URL and the verdict.
