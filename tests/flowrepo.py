"""A throwaway project with the kit's real tools copied in, driven the way an agent or the approver would."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
TEMPLATES = KIT / "templates"
FLOW = "scripts/flow"

SPEC = """# Demo

**Status**: {status}

1. **US1-AS1**: **Given** a, **When** b, **Then** c.
2. **US1-AS2**: **Given** a, **When** b, **Then** d.
"""
TASKS = "- [ ] T010 [US1] Build the answer (US1-AS1, US1-AS2)\n- [ ] T011 Wire it in\n"
CONFIG = """[project]
name = "Demo"
approver = "Sam"
main = "main"
worktrees = false

[paths]
code = ["src/", "kit.toml"]
tests = ["tests/"]
protected = ["checks/", "kit.toml", "scripts/flow/", ".githooks/"]
seen = ["src/screens/"]

[commands]
green = ["true"]
commit = []
secret_scan = false
"""
TEST = """import test from 'node:test'
import assert from 'node:assert'
const demo = () => import('../src/demo.mjs')

test('002/US1-AS1 the answer is 42', async () => { assert.equal((await demo()).answer(), 42) })
test('002/US1-AS2 the answer is a number', async () => { assert.equal(typeof (await demo()).answer(), 'number') })
"""
CODE = "export const answer = () => 42\n"


def env(agent: bool) -> dict:
    out = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "NODE_TEST"))}
    return dict(out, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1") if agent else out


class Repo:
    def __init__(self, path: Path):
        self.path = path

    def write(self, rel: str, text: str) -> None:
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def read(self, rel: str) -> str:
        return (self.path / rel).read_text()

    def run(self, *cmd: str, agent: bool = True, stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=self.path, capture_output=True, text=True, env=env(agent), input=stdin)

    def git(self, *args: str) -> str:
        r = self.run("git", *args)
        assert r.returncode == 0, r.stderr
        return r.stdout

    def raw_commit(self, message: str) -> None:
        """History the guards never saw, as if it came from elsewhere."""
        self.git("add", "-A")
        self.git("-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", message)

    def commit(self, message: str, *paths: str) -> subprocess.CompletedProcess:
        self.git("add", "-A", "--", *paths)
        return self.run("git", "commit", "-q", "-m", message)

    def task(self, *args: str, agent: bool = True) -> subprocess.CompletedProcess:
        return self.run(sys.executable, f"{FLOW}/task.py", *args, agent=agent)

    def hook(self, name: str, payload: dict | str) -> subprocess.CompletedProcess:
        data = payload if isinstance(payload, str) else json.dumps({"cwd": str(self.path), "session_id": "s1", **payload})
        return self.run(sys.executable, f"{FLOW}/hooks.py", name, stdin=data)

    def edit(self, rel: str, tool: str = "Write") -> subprocess.CompletedProcess:
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        return self.hook("edit", {"tool_name": tool, "tool_input": {key: str(self.path / rel)}})

    def bash(self, command: str) -> subprocess.CompletedProcess:
        return self.hook("command", {"tool_name": "Bash", "tool_input": {"command": command}})

    def record(self, name: str = "002-T010") -> dict:
        return json.loads(self.read(f"specs/records/{name}.json"))

    def steps(self, name: str = "002-T010") -> list[str]:
        return [s["step"] for s in self.record(name)["steps"]]

    def red(self) -> None:
        ok(self.task("open", "002/T010"))
        self.write("tests/demo.test.mjs", TEST)
        ok(self.task("red"))

    def build(self) -> None:
        self.write("src/demo.mjs", CODE)
        ok(self.commit("Build\n\nTask: 002/T010", "src/demo.mjs"))


def make(path: Path, status: str = "Approved") -> Repo:
    r = Repo(path)
    path.mkdir(parents=True)
    shutil.copytree(TEMPLATES / FLOW, path / FLOW, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(TEMPLATES / ".githooks", path / ".githooks")
    r.write("specs/002-demo/spec.md", SPEC.format(status=status))
    r.write("specs/002-demo/tasks.md", TASKS)
    r.write("kit.toml", CONFIG)
    r.write("src/other.mjs", "export const x = 1\n")
    r.write("checks/money.mjs", "// a guard\n")
    r.write(".gitignore", "__pycache__/\n")
    r.git("init", "-q", "-b", "main")
    r.git("config", "user.email", "t@example.com")
    r.git("config", "user.name", "Test")
    r.raw_commit("start")
    r.git("config", "core.hooksPath", ".githooks")
    r.git("switch", "-q", "-c", "work")
    return r


def ok(r: subprocess.CompletedProcess) -> subprocess.CompletedProcess:
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def refused(r: subprocess.CompletedProcess, *words: str) -> None:
    """A real refusal, not a crash: it says so, names the next step and says the expected thing."""
    assert r.returncode != 0, "it was allowed: " + r.stdout
    assert "Refused:" in r.stderr and "Next:" in r.stderr, r.stderr
    assert "failed to run" not in r.stderr, r.stderr
    for w in words:
        assert w in r.stderr, r.stderr
