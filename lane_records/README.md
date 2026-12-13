# Lane records

A lane record holds what only the lane knows: how often its junior engineers stopped and why, and
how many findings each review made and how many of those were real. `script/lane_measures summary`
joins the records to what GitHub shows about the pull requests (pushes before green, failed runs,
draft-to-merge time, follow-ups, reverts) and prints a weekly summary for the architect. The aim
(nifeos/agent_workflow#29) is to learn whether reviews and junior engineers pay for themselves.

## The format

A record is the file `lane_records/<owner>/<repo>/<N>.txt` holding exactly one line, ending in a
newline, with fields in this order separated by single spaces:

```
<owner>/<repo>#<N> junior_stops=<stops> plan_findings=<v> plan_real=<v> code_findings=<v> code_real=<v>
```

- `<owner>/<repo>#<N>` equals the path's owner, repository and number.
- `<stops>` is `none`, or one cause per stop joined by commas, each one of `specification-gap`,
  `wrong-code`, `environment`, `other`. A cause may repeat; order is free.
- `<v>` is a decimal integer `0` or more, or `-` when that review was not required. A review's
  `findings` and `real` are both `-` or both integers, and `real` is at most `findings`.
- A record may name a pull request without a `**Lane:**` line; the summary groups it by its record
  all the same.
- The values are totals over the pull request's whole life. A lane resumed after it recorded
  records again, and the new line replaces the old.

Example:

```
nifeos/nife#4900 junior_stops=specification-gap,environment plan_findings=3 plan_real=2 code_findings=- code_real=-
```

## Recording a lane

From a checkout of this repository, the senior engineer runs `record` with its own model and the
lane's totals:

```
script/lane_measures record nifeos/nife#4900 --model 'Claude Opus 5.5' \
    --junior-stops specification-gap,environment --plan-findings 3 --plan-real 2 \
    --code-findings - --code-real -
```

It opens a pull request titled `Lane record: nifeos/nife#4900` on the branch
`lane-record/nifeos-nife-4900`, so the lane needs no worktree here; the shepherd arms it. Add
`--dry-run` to check the line without any network call. A record of a pull request in a private
repository is refused. A spelling of `<owner>/<repo>` other than GitHub's is refused, since the
summary keys on GitHub's spelling.

A record holds no machine-local fact: no machine name, no path, no address. It is public text.

`script/lint` runs `script/lane_measures check`, which parses every record in this directory.
