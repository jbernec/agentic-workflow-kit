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
    RED -- yes --> B["Build"] --> G{"Green: tests, suite, lint pass;<br/>app seen working?"}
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

- **Code:** the folders listed in `build-rules.json` (for example `src/`,
  `apps/`, `infra/`, `scripts/`). Changing that list is itself a task.
- **Not code:** specs, plans, tasks, tests, docs, prompts. They are never
  blocked, or tests could not be written first.

## Three kinds of task

| Kind | Example | Red needed? |
|---|---|---|
| **Feature task** | a T-number in `specs/NNN-name/tasks.md` | yes |
| **Fix** | a Bug issue | yes: a test that shows the bug, failing |
| **No behaviour change** | a rename, a refactor, a dependency bump | no: each code commit carries `No-behaviour-change: <why>`, which {{APPROVER}} approves in the pull request |

## 2. The inner loop: one task

| # | Step | What refuses a skipped step | Leaves behind |
|---|---|---|---|
| 1 | **Open the task** (`make task-open T=<spec>/<task>`; a fix: `T=bug/<n>`) | the edit hook: no code edit without an open task | the state file `specs/NNN-name/state/<task>.json` |
| 2 | **Write the tests.** Each names the scenario it proves (`004/US1-AS2`) | nothing: tests come first | the tests |
| 3 | **Red** (`make task-red`): only the task's tests run, and **every one must fail**, or red is refused | until red is recorded, the edit hook refuses every code edit | the red record and the tests' fingerprints, committed |
| 4 | **Build** the smallest change | the task's tests are now locked | the code |
| 5 | **Retest**, only if a test changes after red: it must fail again on the code from before the task | the edit hook; the GitHub check wants {{APPROVER}}'s comment | the retest record |
| 6 | **Green** (`make task-green`): the task's tests pass, then the whole suite and lint; app code is seen working (the verify step) | the end-of-turn hook stops an agent ending its reply while the task's tests fail | the green record |
| 7 | **Commit**, naming the task (`Task: 004/T015`) | the git pre-commit hook: a code commit names a task with a recorded red; no secret may be staged | the commit |

A spec changed after it was approved goes back through step 1. A test
changed after red goes through step 5. Nothing is changed quietly.

**A hook that crashes blocks; it never allows.**

## 3. The outer loop: one pull request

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

## Approvals only {{APPROVER}} gives

On the pull request, one comment line each, from {{APPROVER}}'s own GitHub
account ({{APPROVER_GITHUB}}); then the checks are re-run:

    Approved no-behaviour-change: <short commit hash>
    Approved unlock: <task>
    Approved retest: <task>

Also: approving a spec and plan (by merging), changing the constitution,
and approving high-risk pull requests. Agents act on GitHub as their own
app, never under a person's name, and never approve, label or merge by
hand; they may only turn on auto-merge, which still waits for every check.

## Gaps, and what catches them

| Gap | Caught by |
|---|---|
| A file changed through a shell command, not the edit tool | the git pre-commit hook; GitHub |
| A person edits code directly | the git pre-commit hook; GitHub |
| `git commit --no-verify` | the command hook (agents); GitHub |
| The state file edited by hand | its fingerprint check |
| A red faked by breaking a test, then fixing it | GitHub's re-run on main's old code |
| A weak test that passes on the old code | GitHub's re-run |
| A change that breaks a principle no test covers | the risk review, reading the constitution |

## Tracing code to its purpose

| From | To | Held by |
|---|---|---|
| a line of code | its commit | git |
| the commit | its task | the `Task:` line (pre-commit hook; GitHub) |
| the task | its spec | `tasks.md` and the state file |
| the spec | the constitution | the plan's constitution check; the analysis |
