# Design decisions

Why {{PROJECT}} is built the way it is. Append-only: a change of mind is a
new decision that replaces an old one, which is marked replaced and kept.

A plan needs a decision here when it chooses between real options or makes
something hard to undo: where data lives, a new service or dependency, how
money or identity works.

## #1 Use the agentic workflow kit's development process

- **Date:**
- **Options:** an ad hoc process; the kit's spec-first, test-first cycle.
- **Choice:** the kit (`docs/how-we-build.md`).
- **Why:** agents do much of the work, and a claim of "done" must be proven
  by a check that failed first, on the machine and again on GitHub.
- **Cost:** each task takes a few extra minutes to open, prove red and close.
