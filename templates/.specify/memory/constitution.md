# {{PROJECT}} Constitution

## Mission

One paragraph: what {{PROJECT}} does, for whom, and the one thing that makes
it worth building.

This constitution holds what does not change from feature to feature. Each
principle points to the file that holds the detail and, where one exists,
the check that enforces it. Delete a principle that does not apply; add one
when the project needs it.

## Core Principles

### I. One Source of Product Truth
What {{PROJECT}} is, who it serves and every product decision live in
`docs/product-definition.md`, dated and attributed. A product change lands
there in the same pull request.

### II. Spec Before Code (Living Specs)
Every feature has a folder `specs/NNN-name/` before any code: `spec.md` (what
and why), clarified, then `plan.md` (how; passes the constitution check and
names its design decisions), then `tasks.md`. {{APPROVER}} approves the spec
and plan by pull request. When built behaviour changes, its spec changes
first.

### III. Test First, Proven Red (NON-NEGOTIABLE)
A change is proven by a check that fails before it and passes after. How,
and how it is enforced: `docs/how-we-build.md`. A red is never faked.

### IV. Integration First
Behaviour that depends on a database is tested against the real database.
Invariants that matter are held by the database itself.

### V. Privacy and Safety by Design
Every personal field is listed before it is merged; no personal data reaches
a log. Users can delete their account and get their data.

### VI. Outside Providers Behind Interfaces
Every outside provider sits behind an interface with a development fake, has
a timeout, verifies what it receives, and keeps its secrets out of the code.

### VII. Simplicity
Use the framework directly. Add a dependency, a service or a layer only when
a feature needs it, and say why in the plan.

### VIII. Contract Before Code
No API endpoint is added or changed before its written contract: request,
response, errors and who may call it.

### IX. Infrastructure as Code
Every environment is built from code. Nothing in the cloud is created or
changed by hand; agents read and preview, and a change goes through a pull
request {{APPROVER}} approves.

## Technology and Structure

| Layer | Choice |
|---|---|
| Language | |
| Data | |
| Hosting | |
| Quality | |

## Workflow and Quality Gates

- **Work tracking:** GitHub issues by `docs/work-tracking.md`.
- **Agent manual:** `AGENTS.md`.
- **Every pull request:** build, lint, tests, the red-green proof, the
  reviews (`REVIEW.md`), the merge gate (`docs/how-we-build.md`). A red check
  is never merged.
- **Plans live in the repository**, never only in a session.

## Governance

This constitution takes precedence over every other practice document. An
amendment is a pull request {{APPROVER}} approves, with a version bump and a
dated line saying what changed.

**Version**: 1.0.0 | **Ratified**: | **Last Amended**:
