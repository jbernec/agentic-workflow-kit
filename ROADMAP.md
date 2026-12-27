# Roadmap

Each version is adopted by Wealth Frame first, then by the second project,
and fixes flow back into the kit.

## 0.1: the process and its documents (this version)

`adopt.py` and the templates. The process is written down and installed;
following it is still up to the agents and the approver.

## 0.2: the inner loop, enforced on the machine

Made settings-driven (one `kit.toml` per project: approver, repository, what
counts as code, the test commands) and installed by `adopt.py`:

| Part | Comes from (source project) |
|---|---|
| task tool: open, red, build, retest, green, the state file | `scripts/task.py`, `scripts/build_rules.py`, `build-rules.json` |
| spec helpers: scenario IDs, analysis fingerprints | `scripts/specs.py`, `scripts/spec_report.py` |
| edit, command, end-of-turn and session hooks | `scripts/hooks.py`, `.claude/settings.json` |
| git commit guards and the secret scan | `.githooks/`, the `hooks-on` make target |
| make targets | the `task-*`, `next`, `board-check` targets of the `Makefile` |

Left behind: the source project's cloud guard, its app runners and its
provider rules.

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
