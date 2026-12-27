#!/usr/bin/env python3
"""The proof repeated on GitHub, where no one can skip it (docs/how-we-build.md).

    python3 scripts/flow/proof.py origin/main

On main's old code this branch's new tests must fail; on this branch's code they must pass.
Code must come with a finished task. Settings are read from main, so a branch cannot loosen them.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import re  # noqa: E402
import tempfile  # noqa: E402
import tomllib  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules  # noqa: E402
import task  # noqa: E402
from rules import NBC, RECORDS, ROOT, Refused, git  # noqa: E402


def check_records(base: str, changed: list[str], cfg: dict) -> list[dict]:
    if gone := [p for p in rules.paths_from("diff", "--no-renames", "--diff-filter=D", "--name-only", "-z", base, "HEAD") if p.startswith(RECORDS)]:
        raise Refused("task records were deleted: " + ", ".join(gone), "restore them; records stay")
    recs = [rules.unseal((ROOT / p).read_text(), p) for p in changed if p.startswith(RECORDS)]
    if open_ := [r["id"] for r in recs if rules.last(r) != "green"]:
        raise Refused("not finished: " + ", ".join(open_), "make task-green, then push")
    ids = {r["id"] for r in recs}
    for commit in git("rev-list", "--no-merges", f"{base}..HEAD").split():
        files = rules.paths_from("diff-tree", "--root", "--no-commit-id", "--no-renames", "--name-only", "-r", "-z", commit)
        code = [p for p in files if rules.is_code(p, cfg)]
        named = set(re.findall(r"^Task:\s*(\S+)\s*$", git("show", "-s", "--format=%B", commit), re.M))
        if code and not named & ids:
            raise Refused(f"commit {commit[:9]} changes code ({', '.join(code[:3])}) with no task finished here",
                          "every code change belongs to a task: make task-open")
    return recs


def prove(ref: str) -> str:
    base = git("merge-base", ref, "HEAD").strip()
    settings = git("show", f"{base}:kit.toml", check=False)
    if not settings:
        return f"{ref} does not have this process yet, so there is nothing to repeat."
    cfg = tomllib.loads(settings)
    changed = rules.paths_from("diff", "--no-renames", "--diff-filter=d", "--name-only", "-z", base, "HEAD")
    if protected := [p for p in rules.paths_from("diff", "--no-renames", "--name-only", "-z", base, "HEAD") if rules.is_protected(p, cfg)]:
        print(f"::warning::Protected files change here, so {task.approver(cfg)} must read them: {', '.join(protected)}")
    recs = check_records(base, changed, cfg)
    tests = task.task_tests({"started_at": base}, cfg)
    if not tests:
        if any(r["kind"] != NBC for r in recs):
            raise Refused("a task here changes behaviour, but no test is new or changed", "write the test that shows it")
        return "No behaviour change and no new test: nothing to repeat."
    with tempfile.TemporaryDirectory() as tmp:
        old = task.old_code(base, Path(tmp) / "old", cfg)
        task.all_fail(tests, task.run_twice(old, tests), "on main's old code")
    results = task.run_tests(ROOT, tests)
    if failing := [f"{i} ({results[i]})" for i in tests if results[i] != "passed"]:
        raise Refused("these fail on the new code: " + ", ".join(failing), "fix the code, not the test")
    return f"{len(tests)} new or changed test(s) fail on main's old code and pass here."


def main(argv: list[str]) -> int:
    try:
        print(prove(argv[0] if argv else "origin/main"))
    except Refused as e:
        print(f"Refused: {e.why}\nNext: {e.next_step}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
