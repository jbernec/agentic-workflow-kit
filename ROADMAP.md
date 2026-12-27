# Roadmap

Each version is adopted by Wealth Frame first, then by the second project,
and fixes flow back into the kit.

## 0.1: the process and its documents (done)

`adopt.py` and the templates.

## 0.2: the inner loop, enforced on the machine (this version)

The task tool, the Claude Code hooks and the git guards, set by `kit.toml`.
Written from the source project's `task.py`, `build_rules.py`, `specs.py`
and `hooks.py`, without its cloud guard, app runners and provider rules.

Changed on the way, and worth carrying back to the source project:

- An agent cannot allow its own changes. There, `BY=<approver>` was enough.
- A spec's approval is read from main, not from the working copy.
- Each test must fail by itself. There, a file that failed to load counted
  every test in it as red, one that checks nothing included.
- Green covers committed code only, and a finished task takes no more code.
- The old code for a retest is unpacked, not checked out as a worktree.

Not brought over: Jest, the `next` and `board-check` targets (with the board,
in 0.3), and installing gitleaks.

## 0.3: the outer loop, enforced on GitHub

| Part | Comes from |
|---|---|
| red-green check: the new tests fail on main's old code, pass on the pull request's | `scripts/red_green.py`, `red-green.yml` |
| risk and security reviews reading `REVIEW.md`, and their planted-change evals | `risk-review.yml`, `scripts/review_gate.py`, `review-evals.yml` |
| merge gate by risk from paths | `scripts/merge_gate.py`, `merge-gate.yml` |
| correction agent | `scripts/correct.py`, `correct.yml` |
| board: next item, board check, tasks to issues | `scripts/next_work.py`, `scripts/check_board.py`, `scripts/tasks_to_issues.py` |

## Later, once understood

- **A "proven" tier** from GitHub Next's proof-driven development kit, for
  the few pure rules where every input matters (money, limits). Held until
  the approver has learned it; it is a research prototype.
- Upgrades: `adopt.py --update` shows what changed in the templates since a
  project adopted them.
