# AGENTS.md: how to work on {{PROJECT}}

The one manual for every agent and person here. It starts with the
constitution (`.specify/memory/constitution.md`); `CLAUDE.md` loads both.
Keep it under 200 lines.

## What {{PROJECT}} is

One paragraph: what it does, for whom, and why it matters. The detail and
every product decision: `docs/product-definition.md`.

## 1. The file map: read first, and what each file is for

Each fact has one home; every other file links to it, never restates it.
Read 1 to 3 before any work; the rest when the work touches them. A doc
that is not on this map is either added here or deleted.

| # | File | Holds | Update when |
|---|---|---|---|
| 1 | `.specify/memory/constitution.md` | mission, principles, stack, governance; wins any conflict | a principle changes: {{APPROVER}} approves the pull request |
| 2 | `docs/product-definition.md` | what {{PROJECT}} is and every product decision, dated, with who made it | a product decision |
| 3 | `specs/NNN-name/` | the feature you are on: spec, plan, contracts, tasks | its behaviour changes (spec first) |
| 4 | `docs/how-we-build.md` | the development cycle and how each step is enforced | the method changes |
| 5 | `docs/work-tracking.md` | how work is tracked on the board | the method changes |
| 6 | `docs/design-decisions.md` | why: decisions (ADRs), append-only | a design choice is made or reversed |
| 7 | `REVIEW.md` | what "broken" means here, for the AI reviewers | a new kind of breakage is found |
| 8 | `.github/pull_request_template.md` | what every pull request says | the review changes |
| 9 | `README.md`, `CLAUDE.md` | front door; loader | rarely |

## 2. Session start

```bash
git worktree list && git status   # someone else in the main folder? use a worktree (section 3)
make next                         # what to work on: earliest milestone, lowest sequence, unblocked
make board-check                  # board method and stray worktrees; fix what it lists
```

## 3. Parallel sessions: one worktree each

The main folder belongs to whoever is already in it: never switch its
branch, stash or reset there.

```bash
git fetch origin
git worktree add -b agents/<short-name> ../{{REPO_NAME}}-wt/<short-name> origin/main
# ... work, push, open the pull request, turn on auto-merge ...
git worktree remove ../{{REPO_NAME}}-wt/<short-name>   # as soon as it merges
git branch -D agents/<short-name>
```

## 4. Golden rules (non-negotiable)

- **No secrets in code.** Credentials come from the environment or a vault.
- **Agents act as their own GitHub app**, never as {{APPROVER}}; they never
  approve, label or merge by hand.
- **No personal data in logs.**
- **Strict types**; no untyped escape hatches in money, identity or data code.
- **No SQL built from strings.**
- **The constitution changes only with {{APPROVER}}'s explicit approval.**
- No network calls at module load; fail fast with a clear error, never a
  silent fallback.
- Never work around a guard. A guard that is wrong is fixed through a bug.

## 5. How a feature is built (spec first)

`docs/how-we-build.md`, section 1. In short: specify, clarify, plan;
{{APPROVER}} approves spec and plan by pull request; tasks; analyze; build
task by task; converge. Small changes that are not features (a fix, a
dependency bump) skip the spec.

## 6. Working loop, every task

1. **Plan**: restate the task; find the smallest change inside its stated
   scope.
2. **Prove it broken first**: `make task-open`, write the tests,
   `make task-red`. Never fake a red.
3. **Implement** the minimal change, reusing existing patterns; every code
   commit names its task (`Task: 003/T015`).
4. **Validate**: `make task-green` (task tests, the whole suite, lint, and
   for app code the app seen working).
5. **Pull request**: `Closes #n`; how it was tested end to end; how to undo
   it. The file that owns the behaviour changes with it.
6. **Compound**: a mistake that could recur becomes a check if a machine can
   catch it, otherwise a rule in the file that owns it.

## 7. Tests

- **Test first, always.** The test states the behaviour from the spec.
- **Pick the level that matches the claim:** unit for a rule in one
  function; integration for behaviour behind an endpoint, against real
  databases; end to end for a whole journey.
- **Fake outside providers** at their interface; never fake the database in
  an integration test. No test makes a real network call.

## 8. Definition of done

- Criteria met; lint and the whole suite pass; evidence shown.
- Red before green on the task's record, and GitHub's proof agrees.
- Every review finding answered; every required check green.
- No secret added; docs updated where behaviour changed.
- The issue closed by the merge; the worktree and branch removed.

## 9. Answering {{APPROVER}}

- **Under 150 words by default. Answer first.** Plain words, no jargon.
- One line per decision for {{APPROVER}}, then stop.
- End every report with **What I assumed without asking**: one line per
  choice nobody asked for, or "nothing".
- An approval request goes last, in its own paragraph, with the exact
  commands or comment lines.

## 10. If unsure

Search for an existing pattern and follow it. Prefer the more restrictive
security choice. Ask {{APPROVER}} when the answer is a product decision.
