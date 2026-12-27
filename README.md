# agentic-workflow-kit

A development process for building software with AI coding agents, where
nothing counts as done until a check proves it. Extracted from a production
project where agents do most of the building, and hardened over months of
daily use: every rule exists because something broke without it.

**The idea:** whoever does the work does not grade the work. Every task is
proven by tests that fail before the code exists and pass after, checked on
the machine where the work happens and again on GitHub, where nobody can
skip it. Specs come before code, a person approves specs and risky changes,
and AI reviewers read every pull request against the project's own rules.

The process in full: [templates/docs/how-we-build.md](templates/docs/how-we-build.md).

## Quick start

```bash
python3 adopt.py ../myproject --project "My Project" --approver Charles \
    --approver-github jbernec --repo jbernec/myproject
```

This adds, without overwriting anything the project already has:

| File | Holds |
|---|---|
| `AGENTS.md`, `CLAUDE.md` | the agent manual: file map, golden rules, working loop, how agents report |
| `.specify/memory/constitution.md` | the project's principles; fill in the mission and stack |
| `docs/how-we-build.md` | the cycle: spec first, red then green, the outer loop, approvals |
| `kit.toml` | what counts as code, tests, protected files and screens; the commands green runs |
| `scripts/flow/`, `.githooks/`, `.claude/settings.json` | the task tool and the guards |
| `Makefile`, `flow.mk` | the `make task-*` commands |
| `docs/work-tracking.md` | the board: Epic, Feature, Task, Bug; order by milestone and sequence |
| `docs/product-definition.md`, `docs/design-decisions.md` | product truth and decisions, one home each |
| `REVIEW.md` | what "broken" means, for the AI reviewers |
| `.github/pull_request_template.md` | what every pull request says |

Then set the paths and commands in `kit.toml`, and run `make hooks-on`. If the
project already had a `Makefile`, add `include flow.mk` to it; if it had a
`.claude/settings.json`, copy the hooks into it.

Then install GitHub's Spec Kit in the project (`specify init`) for the
`/speckit-*` commands.

## What is in this version, and what is next

Version 0.2 enforces the inner loop on the machine: the task tool, the Claude
Code hooks and the git commit guards, set by one `kit.toml`. It runs tests
written for pytest and for Node's built-in runner. It needs Python 3.11,
git, make and gitleaks.

The GitHub half (the red-green check, the reviews, the merge gate and the
board tooling) still lives in the project it came from: [ROADMAP.md](ROADMAP.md).

## Tests

```bash
python3 -m pytest -q
```
