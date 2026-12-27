# How we build: the cycle and how it is enforced

The development process for {{PROJECT}}, from the agentic workflow kit. The
rules live only here; the constitution (Principle III) and `AGENTS.md` point
to this file.

One idea runs through all of it: **whoever does the work does not grade the
work.** An agent saying "done" proves nothing. A check that failed before the
work and passes after it proves something. So every step is held by a tool
that refuses to go on, first on the machine where the work happens, then
again on GitHub, where nobody can skip it.

## The lifecycle at a glance

```mermaid
flowchart TD
  R["0. Rules<br/>constitution, REVIEW.md, standards"]
  S["1. Spec<br/>specify, clarify, plan, tasks"]
  C1(["{{APPROVER}} approves<br/>spec and plan by pull request"])
  subgraph IN["2. Inner loop, per task, on the machine"]
    O["Open task"] --> T["Write tests"] --> RED{"Red: every test fails?"}
    RED -- yes --> B["Build"] --> G{"Green: tests, suite, lint pass;<br/>changed screens seen?"}
    G -- no --> B
  end
  subgraph OUT["3. Outer loop, per pull request, on GitHub"]
    CK["Checks: the proof re-run, tests,<br/>integration, end to end, secrets"]
    RV["Review agents: bugs, risk, security"]
    MG{"Merge gate: risk from paths"}
  end
  D["4. Done<br/>converge: code matches spec"]
  R --> S --> C1 --> O
  G -- yes --> CK & RV
  CK & RV --> MG
  MG -- "low or medium" --> M(["Merges itself"])
  MG -- high --> C2(["{{APPROVER}} approves"]) --> M
  M --> D
  B -. "case the spec missed" .-> S
```

Two paths lead back. A case found while building goes into the spec before
its test. A mistake that could recur becomes a check if a machine can catch
it, otherwise a rule in the file that owns it.

## 1. Spec before code

Every feature gets a folder `specs/NNN-name/` before any code, built with
GitHub's Spec Kit:

1. `/speckit-specify`: `spec.md`, what and why, no technology. Every
   acceptance scenario (Given / When / Then) gets an ID such as `US1-AS2`.
2. `/speckit-clarify`, then `/speckit-plan`: `plan.md`, which must pass the
   constitution check, has a Threats section, and names the design
   decisions it records (`**ADR**: #4` or `**ADR**: none needed (why)`).
3. **{{APPROVER}} approves the spec and the plan by merging their pull
   request.** No code before.
4. `/speckit-tasks`: `tasks.md`, tests first; each task becomes an issue.
5. `/speckit-analyze` before building: critical findings block, high ones
   are fixed first, medium and low ones are triaged once into the first
   build task (the analysis is not rerun to chase them).
6. `/speckit-converge` after building. A spec is not Done until the code
   matches it.

Specs are living: when built behaviour changes, its spec changes first.

## What counts as code

`kit.toml` says, in one place: which paths are code, which are tests, which
are protected, which are screens, and the commands green runs. Specs, plans,
docs and tests are not code and are never blocked, or tests could not be
written first.

## Three kinds of task

| Kind | Opened as | Red needed? |
|---|---|---|
| **Feature task** | `T=004/T015`, a line in `specs/004-name/tasks.md` | yes |
| **Fix** | `T=bug/<name>` | yes: a test that shows the bug, failing |
| **No behaviour change** | `T=nbc/<name> REASON="why nothing behaves differently"` | no; the reason is on the record, and {{APPROVER}} judges it in the pull request |

## 2. The inner loop: one task

One task at a time, on a branch.

| # | Step | What refuses a skipped step | Leaves behind |
|---|---|---|---|
| 1 | **Open** (`make task-open T=004/T015`). The approval is read from main, so marking a spec Approved on a branch counts for nothing | the edit hook: no code edit without an open task | the record, `specs/records/004-T015.json` |
| 2 | **Write the tests.** Each starts with the scenario it proves: `004/US1-AS2` | nothing: tests come first | the tests |
| 3 | **Red** (`make task-red`): the tests run twice and **every one must fail by itself**. A passing, skipped, unreliable or broken test is refused, and so is a file that cannot load, because it would hide a test that checks nothing. New code is imported inside each test | until red is recorded, the edit hook refuses every code edit | the red and the tests' fingerprints, committed |
| 4 | **Build** the smallest change and **commit** it with a line `Task: 004/T015` | the tests are locked; the commit hook wants a task with a red | the code |
| 5 | **Retest**, only if a locked test must change: {{APPROVER}} allows it, then `make task-retest` shows it failing on the code from before the task | the edit and commit hooks | the allowance, its reason, and the retest |
| 6 | **Look**, only if a screen changed: open it in the running app, then `make task-seen NOTE="what you saw"` | green, which also wants a new look if the screen changes again | the note |
| 7 | **Green** (`make task-green`): the task's tests, then every command in `kit.toml`, on committed code | the end-of-turn hook stops an agent ending its reply while the task's tests fail | the green record. A finished task takes no more code |

**A hook that crashes blocks; it never allows.**

## 3. The outer loop: one pull request

The kit has the first step, `python3 scripts/flow/proof.py origin/main`, for the
project's own GitHub workflow to run. It does not install the rest yet (its
version 0.3). Until then, {{APPROVER}} reads the pull request and the task's record.

| Step | What happens |
|---|---|
| The proof again | GitHub takes main's old code, adds only the pull request's new or changed tests and runs them: **they must fail**. Then on the pull request's code: **they must pass**. A faked red cannot survive this |
| Checks | build, lint, tests, integration tests against real databases, a secret scan, end-to-end journeys |
| Traceability | every code commit names a task whose spec is approved; every feature test names a scenario its spec has; the pull request closes each task's issue (`Closes #n`) |
| Reviews | AI reviewers read the change against `REVIEW.md` and the constitution: bugs, risk, security. An Important finding blocks until fixed, or dismissed with a reason by a person |
| Scope | each task states its scope and blast radius; a change outside it is flagged, and so is a weakened check |
| Merge gate | risk comes from the changed paths. Low and medium merge by themselves once every required check passes. High (money, identity, data, infrastructure, and the process itself: its checks, rules and what agents are told) waits for {{APPROVER}} |
| Corrections | a review finding starts a fix through the inner loop, at most three times; then a person is told |

The reviewers are tested too: planted changes they must reject, and clean
ones they must pass, run weekly. A real miss found later becomes a new case.

## What only {{APPROVER}} does

- **Approves a spec and plan** by merging their pull request, with
  `**Status**: Approved` in the spec.
- **Allows a change to a locked test, a finished task's proven test, or a
  protected file**, in their own terminal, not through an agent:

      make task-allow P="path/of/the/file" REASON="why it must change"

  The task tool refuses this inside an agent session, and the command hook
  refuses to run it. The allowance covers the open task only.
- **Merges**, as {{APPROVER_GITHUB}} on GitHub. Agents push a branch and open a pull request. They never merge,
  approve, push to main or force a push.

## Gaps, and what catches them

The guards on the machine stop mistakes and shortcuts. They do not stop
someone set on forging a record; the proof repeated on GitHub is for that.

| Gap | Caught by |
|---|---|
| A file changed through a shell command, not the edit tool | the commit hook |
| A person edits code directly | the commit hook |
| `git commit --no-verify` | the command hook (agents); GitHub |
| The record edited by hand | its fingerprint |
| The record forged with a matching fingerprint; a red faked by breaking a test | GitHub's re-run on main's old code |
| A change that breaks a principle no test covers | the review, reading the constitution |

## Tracing code to its purpose

| From | To | Held by |
|---|---|---|
| a line of code | its commit | git |
| the commit | its task | the `Task:` line (pre-commit hook; GitHub) |
| the task | its spec | `tasks.md` and the record |
| the spec | the constitution | the plan's constitution check; the analysis |
