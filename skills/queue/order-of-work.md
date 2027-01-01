# The order of work

This page is the one home of the order of work that every start and every list uses.

## The order

The order is:

1. a red `main`;
2. urgent work, started or not;
3. started work, high to low;
4. work not started, high to low;
5. oldest first within each set.

The level is the native `Priority` field alone (`agents/repo-owner/priority.md`), and an issue
without one counts as medium. The age is that of the issue; a pull request has the age of the issue
it serves, or its own when it names none. Started means the native status is `In progress` or `In
review`, or an open pull request.

What started work waits for goes with it whatever its own status. An issue takes the highest
level, and the started state, of every issue that waits for it; a pull request takes the level of
the most urgent open issue it serves. An item that can only wait gives its place to the next one.
An issue that is held or has an assignee is passed over until that ends.

It decides every start: reviews, returns of juniors and seniors, queued starts, first starts of
Claude and ordinary seniors, and an owner's choice of its next issue, and it is the default with no
setting.

## `Backlog`

The rules of #853 part 6 are:

- our agents start nothing from `Backlog`;
- work not started is taken from `Todo` only;
- accepted without a question are an issue with `main-red`, a defect in merged code, a sub-issue or
  part of an accepted issue, what an accepted issue waits for, and what calef filed or approved
  (his approval is a ruling on the issue or the move to `Todo` by a session that quotes his word;
  authorship is no proof);
- everything else waits in `Backlog` as one short list for calef, and what he declines is closed
  as `Not planned`;
- `triaged` still means complete and understood;
- the rule binds our agents and nobody else;
- it is switched on by setting `[pass] start_backlog = false` after one sorting of the open
  issues, and until then issues start as today.

## EXAMPLES

A repository has a red `main` issue, an urgent `Todo` issue, a started `high` issue and a `low` open
pull request. The order is the red `main` issue, then the urgent `Todo` issue, then the started
`high` issue, then the `low` open pull request.

With `[pass] start_backlog = false`, an issue in `Todo` comes before an issue in `Backlog` of the
same level, because no issue starts from `Backlog`.
