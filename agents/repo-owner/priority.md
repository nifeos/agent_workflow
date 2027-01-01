# Priority levels

What starts next follows the one order of work in `skills/queue/order-of-work.md`.

An issue's Priority says what happens if the work waits. When in doubt, take the lower one.

- `urgent`: a repository's `main` is red (it carries an issue labelled `main-red`), or it
  stopped the whole fleet, or broke something that worked for users, and it can happen again.
- `high`: it holds up work in another repository, a milestone or a release that is being worked on
  now, or it wastes much of what is short: the Claude allowance, or time that work spends waiting.
- `medium`: everything else, security work included, unless somebody could use the hole today.
- `low`: nobody would notice for a month.

An issue states its Priority in the native `Priority` field alone, never in its text. Whoever files
an issue sets that field in the same step with `triage.py set-priority`. An issue that arrives
without it gets it at triage, by this document.
