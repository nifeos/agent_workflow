# Repo ledger: <owner>/<repo>

Updated: <YYYY-MM-DDTHH:MMZ> by `<owner string>`

## Now (WIP <n>)

- #<N> <title>: lane `<owner string>`, since <YYYY-MM-DDTHH:MMZ>

## Next (ordered)

1. #<N> <title>
2. #<N> <title>

## Blocked

- #<N>: Blocked-by: <owner>/<repo>#<M>; clears when <condition>

## Requests from

- <owner>/<repo>#<N>: <what it needs>, opened <YYYY-MM-DD>

## Dependencies

- <issue or pull request>: waits on <blocker> (<what clears it>)

## Not doing

- #<N>: <reason>

## Health

- settings drift: <none or issue>
- labels: <last reading>; last repair of each label: <none, or its entry and date>
- weekly: <green or issue>
- ready queue: <depth>
- untriaged: <n>
- priority: urgent <n>, high <n>, medium <n>, low <n>
- unowned: <n>
