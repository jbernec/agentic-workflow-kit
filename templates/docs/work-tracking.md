# Work tracking

All work for {{PROJECT}} is GitHub issues on one project board.

## The levels

| Level | Is | Has |
|---|---|---|
| Epic | a goal | no milestone; Features under it |
| Feature | one spec folder `specs/NNN-name/` | a parent Epic, a milestone, a sequence number |
| Task | one line of a spec's `tasks.md` | a parent Feature, a milestone, a sequence number, its blockers |
| Bug | something broken | a parent, a milestone, a sequence number |

Every Feature, Task and Bug has its type, parent, milestone, sequence number
and blockers from the moment it is created.

## Order

Milestones run in order. Within a milestone, the lowest sequence number that
is not blocked comes next: `make next` names it.

## Keeping it honest

- `make board-check` lists every item that breaks the method, and every
  worktree or branch whose pull request has merged. It runs at the start of
  every session.
- A pull request closes the issue of every task it builds (`Closes #n`).
- Never delete an issue; close it with a reason.
