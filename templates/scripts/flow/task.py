#!/usr/bin/env python3
"""The task tool: one task at a time, its tests failing before the code and passing after.

    open 002/T010 | bug/<name> | nbc/<name> --reason "why nothing behaves differently"
    red                              the task's tests exist and every one fails
    allow PATH... --reason "why"     the approver only: this task may change a locked test or a protected file
    retest                           an allowed test change fails on the code from before the task
    seen --note "what you saw"       a changed screen was looked at in the running app
    green                            the task's tests, then the whole suite, pass on committed code
    wait --reason "why" | --clear    the task waits on the approver
    status

docs/how-we-build.md explains the cycle. A refusal exits 1 and names the next step.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import xml.etree.ElementTree as ET  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules  # noqa: E402
from rules import NBC, ROOT, Refused, git  # noqa: E402

TEST_TIMEOUT = 300


def in_agent() -> bool:
    return bool(os.environ.get("CLAUDECODE"))


def who() -> str:
    return "agent" if in_agent() else git("config", "user.name", check=False).strip() or "unknown"


def approver(cfg: dict) -> str:
    return cfg["project"]["approver"]


def session_note() -> Path:
    return ROOT / git("rev-parse", "--git-path", "flow-session").strip()


def open_task() -> dict:
    rec = rules.live(rules.records())
    if rec is None:
        raise Refused("no task is open", "make task-open T=002/T010 (or T=bug/<name>)")
    return rec


# --- the task's tests ---------------------------------------------------------------------

def touched(since: str) -> list[str]:
    """Files changed or added since a commit, committed or not."""
    return sorted({*rules.paths_from("diff", "--name-only", "-z", since),
                   *rules.paths_from("ls-files", "-o", "--exclude-standard", "-z")})


def task_tests(rec: dict, cfg: dict) -> dict[str, str]:
    """{`file::test`: its source} for every test new or changed since the task opened."""
    out: dict[str, str] = {}
    for path in touched(rules.started(rec)):
        if not (ROOT / path).is_file() or not rules.is_test(path, cfg) or not path.endswith(rules.TEST_FILES):
            continue
        before = git("show", f"{rules.started(rec)}:{path}", check=False)
        old = rules.test_bodies(before, path) if before else {}
        out |= {i: b for i, b in rules.test_bodies((ROOT / path).read_text(), path).items() if old.get(i) != b}
    return out


def files_of(ids) -> list[str]:
    return sorted({i.split("::", 1)[0] for i in ids})


def run_file(root: Path, path: str) -> dict[str, set[str]]:
    """Run one test file; {test name: its results}. The file's own name stands for a failure to load."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NODE_TEST")}
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.xml"
        if path.endswith(".py"):
            cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}", path]
        else:
            if path.endswith((".js", ".mjs")) and (
                    bad := subprocess.run(["node", "--check", path], cwd=root, capture_output=True, text=True, env=env)).returncode:
                raise Refused(f"{path} has a syntax error:\n{bad.stderr.strip()[:600]}", "fix the test; a typo is not a red")
            cmd = ["node", "--test", "--test-reporter=junit", f"--test-reporter-destination={report}", path]
        try:
            out = subprocess.run(cmd, cwd=root, capture_output=True, text=True, env=env, timeout=TEST_TIMEOUT)
        except subprocess.TimeoutExpired as e:
            raise Refused(f"{path} ran longer than {TEST_TIMEOUT} seconds", "make the test finish") from e
        if not report.exists():
            raise Refused(f"{path} gave no report: {(out.stderr or out.stdout).strip()[-600:]}", "install the test runner, then try again")
        results: dict[str, set[str]] = {}
        for case in ET.parse(report).getroot().iter("testcase"):
            name = case.get("name", "").split("[", 1)[0] if path.endswith(".py") else case.get("name", "")
            status = "failed" if case.find("failure") is not None or case.find("error") is not None else \
                "skipped" if case.find("skipped") is not None else "passed"
            unloaded = name == path or name.endswith("/" + path) or (path.endswith(".py") and ("." in name or not name))
            results.setdefault("<file>" if unloaded else name, set()).add(status)
        return results


def run_tests(root: Path, ids) -> dict[str, str]:
    """{test: passed | failed | skipped | mixed | missing | could not load}."""
    out = {}
    for path in files_of(ids):
        results = run_file(root, path)
        for i in (i for i in ids if i.split("::", 1)[0] == path):
            name = i.rsplit("::", 1)[1] if path.endswith(".py") else i.split("::", 1)[1]
            got = results.get(name) or ({"could not load"} if results.get("<file>") == {"failed"} else {"missing"})
            out[i] = next(iter(got)) if len(got) == 1 else "mixed"
    return out


def run_twice(root: Path, ids) -> dict[str, str]:
    first, second = run_tests(root, ids), run_tests(root, ids)
    if flaky := [i for i in ids if first[i] != second[i]]:
        raise Refused("unreliable, a different result each time: " + ", ".join(flaky), "make each test give one result")
    return first


def all_fail(ids, results: dict[str, str], where: str) -> None:
    if unloaded := [f for f in files_of(ids) if any(results[i] == "could not load" for i in ids if i.split("::", 1)[0] == f)]:
        raise Refused(f"could not load: {', '.join(unloaded)}; a file that fails whole hides a test that checks nothing",
                      "import new code inside each test (JavaScript: await import('...')), so each fails by itself")
    if wrong := [f"{i} ({results[i]})" for i in ids if results[i] != "failed"]:
        raise Refused(f"these tests do not fail {where}: " + ", ".join(wrong), "a test must fail without the change; fix the test")


def commit(paths: list[str], message: str, task_id: str) -> None:
    git("add", "-A", "--", *paths)
    git("commit", "-q", "-m", f"{message}\n\nTask: {task_id}", "--", *paths)


def seal_and_commit(rec: dict, paths: list[str], message: str) -> None:
    """Save the record and commit it; if the commit is refused, the step did not happen."""
    path = rules.record_path(rec["id"])
    before = path.read_bytes()
    rules.save(rec)
    try:
        commit([*paths, path.relative_to(ROOT).as_posix()], message, rec["id"])
    except Refused:
        path.write_bytes(before)
        raise


def old_code(commit_id: str, old: Path, cfg: dict) -> Path:
    """The code as it was at a commit, with today's tests: plain files, not a worktree, never a second checkout."""
    old.mkdir()
    tar = subprocess.run(["git", "archive", commit_id], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(old)], input=tar, check=True)
    for f in touched(commit_id):
        if rules.is_test(f, cfg) and (ROOT / f).is_file():
            (old / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, old / f)
    for nm in [ROOT / "node_modules", *ROOT.glob("*/node_modules")]:
        if nm.is_dir() and (old / nm.relative_to(ROOT)).parent.is_dir():
            (old / nm.relative_to(ROOT)).symlink_to(nm)
    return old


# --- the commands -------------------------------------------------------------------------

def cmd_open(cfg: dict, task_id: str, reason: str) -> str:
    if not re.fullmatch(r"\d{3}/T\d+[a-z]?|(bug|nbc)/[a-z0-9][a-z0-9-]*", task_id):
        raise Refused(f"'{task_id}' is not a task ID", "use 002/T010, bug/<name> or nbc/<name> (small letters, digits, hyphens)")
    if rec := rules.live(rules.records()):
        raise Refused(f"task {rec['id']} is still open", "finish it first (make task-green)")
    if rules.record_path(task_id).exists():
        raise Refused(f"{task_id} is already finished", "open a new task, for example T=bug/<name>")
    if rules.branch() in ("", rules.main_branch(cfg)):
        raise Refused(f"work happens on a branch, not on {rules.main_branch(cfg)}", "git switch -c <short-name>")
    prefix, name = task_id.split("/")
    rec = {"id": task_id, "kind": {"bug": "fix", "nbc": NBC}.get(prefix, "feature"), "spec": None, "scenarios": [],
           "started_at": rules.grouped(git("rev-parse", "HEAD").strip()), "tests": {}, "steps": [], "waiting": None}
    if rec["kind"] == "feature":
        rec["spec"], line = find_task(cfg, prefix, name)
        rec["scenarios"] = list(dict.fromkeys(f"{prefix}/{s}" for s in rules.SCENARIO.findall(line)))
    elif rec["kind"] == NBC and len(reason.split()) < 5:
        raise Refused("a no-behaviour-change task needs a reason of at least five words", 'REASON="what changes and why nothing behaves differently"')
    rules.add(rec, "opened", who(), **({"reason": reason} if reason else {}))
    rules.save(rec)
    return f"Opened {task_id}. Next: {NEXT[NBC if rec['kind'] == NBC else 'opened']}."


def find_task(cfg: dict, prefix: str, name: str) -> tuple[str, str]:
    """(spec folder, the task's line). Approval is what main holds: only the approver merges there."""
    main = cfg["project"]["main"]
    folders = [f for f in git("ls-tree", "-d", "--name-only", main, "specs/").split("\n") if f.startswith(f"specs/{prefix}-")]
    if not folders or not rules.approved(git("show", f"{main}:{folders[0]}/spec.md", check=False)):
        raise Refused(f"spec {prefix} is not approved on {main}", f"{approver(cfg)} approves it by merging its pull request with Status: Approved (then git fetch)")
    tasks = ROOT / folders[0] / "tasks.md"
    line = rules.task_line(tasks.read_text(), name) if tasks.exists() else None
    if line is None:
        raise Refused(f"{name} is not in {folders[0]}/tasks.md", "check the task ID")
    return folders[0], line


def check_scenarios(rec: dict, cfg: dict, tests: dict[str, str]) -> None:
    prefix = rec["id"].split("/")[0]
    known = set(rules.SCENARIO.findall(git("show", f"{cfg['project']['main']}:{rec['spec']}/spec.md")))
    named: set[str] = set()
    for i, body in tests.items():
        here = rules.scenarios_named(i, body, prefix)
        if not here:
            raise Refused(f"'{i}' names no scenario", f"start its name with the scenario it proves, for example {prefix}/US1-AS1")
        if here - known:
            raise Refused(f"'{i}' names {', '.join(sorted(here - known))}, which the approved spec does not have", "add it to the spec first")
        named |= {f"{prefix}/{s}" for s in here}
    if missing := [s for s in rec["scenarios"] if s not in named]:
        raise Refused("no new test names " + ", ".join(missing), "write a failing test for each scenario")


def cmd_red(cfg: dict) -> str:
    rec = open_task()
    if rec["kind"] == NBC:
        raise Refused(f"{rec['id']} changes no behaviour, so it has no red", NEXT[NBC])
    if rules.last(rec) != "opened":
        raise Refused(f"the red for {rec['id']} is already recorded", "a changed test goes through make task-retest")
    tests = task_tests(rec, cfg)
    if not tests:
        raise Refused("there is no new " + ("test that shows the bug" if rec["kind"] == "fix" else "test"), "write it, failing, then make task-red")
    if rec["kind"] == "feature":
        check_scenarios(rec, cfg, tests)
    all_fail(tests, run_twice(ROOT, tests), "yet")
    return prove(rec, cfg, tests, "red", f"Red for {rec['id']}: its tests fail")


def prove(rec: dict, cfg: dict, tests: dict[str, str], step: str, message: str) -> str:
    rec["tests"] = {f: rules.file_hash((ROOT / f).read_bytes()) for f in files_of(tests)}
    rules.add(rec, step, who(), failed=sorted(tests))
    helpers = [f for f in touched(rules.started(rec)) if rules.is_test(f, cfg)]
    seal_and_commit(rec, helpers, message)
    return f"{step.title()} recorded for {rec['id']}: {len(tests)} failing. Next: {NEXT[step]}."


def cmd_allow(cfg: dict, paths: list[str], reason: str) -> str:
    if in_agent():
        raise Refused(f"only {approver(cfg)} can allow this, outside an agent session", f"ask {approver(cfg)} to run it in their own terminal")
    if not reason.strip():
        raise Refused("an allowance needs a reason", 'REASON="why this must change"')
    rec = open_task()
    rules.add(rec, "allowed", who(), paths=paths, reason=reason)
    rules.save(rec)
    return f"{rec['id']} may change {', '.join(paths)}. A changed test then needs make task-retest."


def cmd_retest(cfg: dict) -> str:
    rec = open_task()
    if rules.last(rec) not in ("red", "retest"):
        raise Refused("a retest comes after the red", "make task-red first")
    tests = task_tests(rec, cfg)
    changed = [f for f in files_of(tests) if rec["tests"].get(f) != rules.file_hash((ROOT / f).read_bytes())]
    if not changed:
        raise Refused("no test changed since the last proof", "nothing to retest")
    if locked := [f for f in changed if f in rec["tests"] and not rules.allowed(rec, f, since_proof=True)]:
        raise Refused("locked since the red: " + ", ".join(locked), ask_allow(cfg, locked))
    if rec["kind"] == "feature":
        check_scenarios(rec, cfg, tests)
    ids = [i for i in tests if i.split("::", 1)[0] in changed]
    with tempfile.TemporaryDirectory() as tmp:
        old = old_code(rules.started(rec), Path(tmp) / "old", cfg)
        all_fail(ids, run_twice(old, ids), "on the code from before the task")
    return prove(rec, cfg, tests, "retest", f"Retest for {rec['id']}: changed tests fail on the old code")


def ask_allow(cfg: dict, paths: list[str]) -> str:
    return f"ask {approver(cfg)} to run: make task-allow P=\"{' '.join(paths)}\" REASON=\"...\" (then make task-retest for a test)"


def screens(cfg: dict) -> str:
    """The committed state of the screens, so a look at older ones does not count."""
    return rules.file_hash(git("ls-tree", "-r", "HEAD", "--", *cfg["paths"]["seen"]).encode())


def uncommitted(cfg: dict) -> list[str]:
    files = {*rules.paths_from("diff", "--name-only", "-z", "HEAD"), *rules.paths_from("ls-files", "-o", "--exclude-standard", "-z")}
    return sorted(f for f in files if rules.is_code(f, cfg) or rules.is_test(f, cfg) or rules.is_protected(f, cfg))


def need_committed(cfg: dict, rec: dict) -> None:
    if dirty := uncommitted(cfg):
        raise Refused("not committed yet: " + ", ".join(dirty), f"commit it with a line 'Task: {rec['id']}', then try again")


def cmd_seen(cfg: dict, note: str) -> str:
    rec = open_task()
    if len(note.split()) < 3:
        raise Refused("say what you saw", 'NOTE="which screen you opened and what it showed"')
    need_committed(cfg, rec)
    rules.add(rec, "seen", who(), note=note, screens=screens(cfg))
    rules.save(rec)
    return f"Seen recorded for {rec['id']}. Next: make task-green."


def cmd_green(cfg: dict) -> str:
    rec = open_task()
    if rules.last(rec) not in (("opened",) if rec["kind"] == NBC else ("red", "retest")):
        raise Refused("green comes after the red", "make task-red first")
    if not cfg["commands"]["green"]:
        raise Refused("kit.toml names no green command, so nothing checks the rest of the project", "set [commands] green to the suite and lint")
    tests = {} if rec["kind"] == NBC else task_tests(rec, cfg)
    if changed := [f for f in {*files_of(tests), *rec["tests"]}
                   if not (ROOT / f).is_file() or rec["tests"].get(f) != rules.file_hash((ROOT / f).read_bytes())]:
        raise Refused("changed after the red: " + ", ".join(sorted(changed)), "make task-retest")
    results = run_tests(ROOT, tests)
    if failing := [f"{i} ({results[i]})" for i in tests if results[i] != "passed"]:
        raise Refused("not passing yet: " + ", ".join(failing), "keep building, then make task-green")
    need_committed(cfg, rec)
    if cfg["paths"]["seen"] and any(rules.matches(f, cfg["paths"]["seen"]) for f in touched(rules.started(rec))):
        looks = [s["details"]["screens"] for s in rec["steps"] if s["step"] == "seen"]
        if looks[-1:] != [screens(cfg)]:
            raise Refused("a screen changed and has not been seen working since", 'open it in the running app, then make task-seen NOTE="what you saw"')
    for command in cfg["commands"]["green"]:
        out = subprocess.run(command, shell=True, cwd=ROOT, capture_output=True, text=True)
        if out.returncode != 0:
            raise Refused(f"'{command}' fails:\n{(out.stdout + out.stderr).strip()[-1500:]}", "fix it, then make task-green")
    need_committed(cfg, rec)
    rec["waiting"] = None
    rules.add(rec, "green", who())
    seal_and_commit(rec, [], f"Green for {rec['id']}")
    return f"Green recorded for {rec['id']}. Next: {NEXT['green']}."


def cmd_wait(cfg: dict, reason: str, clear: bool) -> str:
    rec = open_task()
    if not clear and not reason.strip():
        raise Refused("waiting needs a reason", f'REASON="what {approver(cfg)} must decide"')
    rec["waiting"] = None if clear else {"on": approver(cfg), "reason": reason}
    rules.save(rec)
    return f"{rec['id']} " + ("is no longer waiting." if clear else f"waits on {approver(cfg)}: {reason}")


NEXT = {"opened": "write its tests, failing, then make task-red", "red": "build and commit until they pass, then make task-green",
        "retest": "build and commit until they pass, then make task-green", "green": "push the branch and open the pull request",
        NBC: "make the change, commit it, then make task-green"}


def status() -> str:
    rec = rules.live(rules.records())
    if rec is None:
        return "no task is open. Next: make task-open T=002/T010 (or T=bug/<name>)."
    step = rules.last(rec)
    waits = f" Waiting on {rec['waiting']['on']}: {rec['waiting']['reason']}." if rec["waiting"] else ""
    return f"{rec['id']} is at {step}.{waits} Next: {NEXT[NBC if rec['kind'] == NBC else step]}."


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("open", "red", "allow", "retest", "seen", "green", "wait", "status"):
        s = sub.add_parser(name)
        if name == "open":
            s.add_argument("task")
        if name == "allow":
            s.add_argument("paths", nargs="+")
        if name in ("open", "allow", "wait"):
            s.add_argument("--reason", default="")
        if name == "seen":
            s.add_argument("--note", default="")
        if name == "wait":
            s.add_argument("--clear", action="store_true")
    a = p.parse_args(argv)
    try:
        cfg = rules.load()
        if a.cmd != "status" and (session := os.environ.get("CLAUDE_CODE_SESSION_ID")):
            session_note().write_text(session)  # the end-of-turn guard holds this session to the task, and no other
        print({"open": lambda: cmd_open(cfg, a.task, a.reason), "red": lambda: cmd_red(cfg),
               "allow": lambda: cmd_allow(cfg, a.paths, a.reason), "retest": lambda: cmd_retest(cfg),
               "seen": lambda: cmd_seen(cfg, a.note), "green": lambda: cmd_green(cfg),
               "wait": lambda: cmd_wait(cfg, a.reason, a.clear), "status": status}[a.cmd]())
    except Refused as e:
        print(f"Refused: {e.why}\nNext: {e.next_step}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
