"""The Claude Code hooks: what an agent may edit and run, and when it may stop. Exit 2 is what blocks."""

from __future__ import annotations

import json
import time

import pytest
from flowrepo import KIT, TEMPLATES, TEST, ok, refused


def blocked(r, *words):
    assert r.returncode == 2, f"exit {r.returncode}: {r.stderr}"
    refused(r, *words)


# --- edit ---------------------------------------------------------------------------------


def test_code_waits_for_a_task_and_its_red_then_the_tests_lock(repo):
    blocked(repo.edit("src/demo.mjs"), "task-open")
    ok(repo.edit("docs/a.md"))
    ok(repo.edit("specs/002-demo/plan.md"))
    ok(repo.task("open", "002/T010"))
    blocked(repo.edit("src/demo.mjs", tool="Edit"), "task-red")
    ok(repo.edit("tests/demo.test.mjs"))
    repo.write("tests/demo.test.mjs", TEST)
    ok(repo.task("red"))
    ok(repo.edit("src/demo.mjs"))
    blocked(repo.edit("tests/demo.test.mjs"), "locked")
    ok(repo.task("allow", "tests/demo.test.mjs", "--reason", "a missing case", agent=False))
    ok(repo.edit("tests/demo.test.mjs"))


def test_protected_files_records_and_git_itself_are_refused(repo):
    repo.red()
    blocked(repo.edit("checks/money.mjs"), "protected")
    blocked(repo.edit("kit.toml"), "protected")
    blocked(repo.edit("specs/records/002-T010.json"), "record")
    blocked(repo.edit(".git/config"), "git")
    blocked(repo.edit("src/../checks/money.mjs"), "protected")
    ok(repo.task("allow", "checks/money.mjs", "--reason", "new rule", agent=False))
    ok(repo.edit("checks/money.mjs"))
    blocked(repo.edit("kit.toml"), "protected")


def test_files_outside_the_project_are_not_its_business(repo, tmp_path):
    ok(repo.hook("edit", {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "x.txt")}}))


# --- command ------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [
    "git commit --no-verify -m x", "git commit -nm x", "git -c core.hooksPath=/dev/null commit -m x",
    "git config core.hooksPath /tmp/none", "git config --unset core.hooksPath",
    "git push --force", "git push -f origin work", "git push --force-with-lease", "git push origin +work",
    "git push origin main", "git push origin HEAD:main", "git push origin work:refs/heads/main",
    "git push --mirror", "git push --all", "git push origin --delete main", "git push origin :main",
    "git worktree add ../x",
    "gh pr merge 12", "gh pr merge 12 --auto --squash", "gh pr review 12 --approve",
    "gh api -X PUT repos/o/r/pulls/12/merge", "gh api graphql -f query='mutation{mergePullRequest(x)}'",
    "make task-allow P=kit.toml REASON='because'", "python3 scripts/flow/task.py allow kit.toml --reason x",
    "env -u CLAUDECODE make task-allow P=kit.toml REASON=x", "env -u CLAUDECODE ./anything.sh", "unset CLAUDECODE; ./anything.sh",
    "bash -c 'git push --force'", "bash -lc \"git commit --no-verify -m x\"", "echo $(git push origin main)",
    "cd /tmp && git push origin main", "FOO=1 sudo -u me git push origin main", "timeout 5 gh pr merge 3",
    "bash <<'EOF'\ngit push origin main\nEOF", "eval 'git push origin main'", "/usr/bin/git push origin main",
    "if true; then git push origin main; fi", "echo x | xargs git push origin main",
])
def test_ways_round_the_process_are_refused(repo, command):
    blocked(repo.bash(command))


@pytest.mark.parametrize("command", [
    "git commit -m 'x'", "git commit -m \"do not use --no-verify or git push --force\"", "git commit -am 'note'",
    "git config --get core.hooksPath", "git config core.hooksPath .githooks", "git push -u origin work", "git push",
    "git push origin HEAD", "git worktree list", "git log main", "gh pr create --title t --body 'then gh pr merge it'",
    "gh pr view 12", "gh pr checks 12", "make task-open T=002/T010", "make task-red", "grep -rn 'gh pr merge' docs",
    "cat > notes.md <<'EOF'\ngit push --force is refused\nEOF", "echo hello # don't worry", "ls -la",
])
def test_ordinary_commands_and_text_are_allowed(repo, command):
    ok(repo.bash(command))


def test_a_bare_push_from_main_is_a_push_to_main(repo):
    repo.git("switch", "-q", "main")
    blocked(repo.bash("git push"), "main")
    blocked(repo.bash("git push origin HEAD"), "main")


def test_a_connector_cannot_merge_either(repo):
    blocked(repo.hook("tool", {"tool_name": "mcp__github__merge_pull_request", "tool_input": {}}), "Sam")
    blocked(repo.hook("tool", {"tool_name": "mcp__ccd_pr__set_auto_merge", "tool_input": {}}), "Sam")
    ok(repo.hook("tool", {"tool_name": "mcp__github__get_pull_request", "tool_input": {}}))


# --- stop and session ---------------------------------------------------------------------


def test_an_agent_keeps_working_while_its_tests_fail_then_is_let_go_on_the_record(repo):
    ok(repo.hook("stop", {}))
    repo.red()
    ok(repo.hook("stop", {"session_id": "another"}))
    for _ in range(3):
        blocked(repo.hook("stop", {}), "the answer is 42")
    ok(repo.hook("stop", {}))
    assert repo.steps()[-1] == "stopped"


def test_an_agent_may_stop_when_it_waits_on_the_approver_or_the_tests_pass(repo):
    repo.red()
    ok(repo.task("wait", "--reason", "Sam decides"))
    ok(repo.hook("stop", {}))
    ok(repo.task("wait", "--clear"))
    repo.build()
    ok(repo.hook("stop", {}))


def test_the_session_starts_with_the_open_task_and_says_if_the_guards_are_off(repo):
    repo.red()
    out = ok(repo.hook("session", {})).stdout
    assert "002/T010" in out and "hooks-on" not in out
    repo.git("config", "--unset", "core.hooksPath")
    assert "hooks-on" in repo.hook("session", {}).stdout


# --- broken, slow, wired ------------------------------------------------------------------


@pytest.mark.parametrize("name", ["edit", "command", "tool", "stop"])
def test_a_hook_that_cannot_read_its_input_blocks(repo, name):
    r = repo.hook(name, "{ not json")
    assert r.returncode == 2 and "Next:" in r.stderr


def test_the_guards_answer_quickly(repo):
    repo.red()
    start = time.monotonic()
    repo.edit("src/demo.mjs")
    repo.bash("ls")
    assert (time.monotonic() - start) / 2 < 1


def test_every_hook_is_wired_and_blocks_even_when_python_cannot_start():
    hooks = json.loads((TEMPLATES / ".claude/settings.json").read_text())["hooks"]
    wired = {e: " ".join(h["command"] for m in ms for h in m["hooks"]) for e, ms in hooks.items()}
    for event, names in {"PreToolUse": ("edit", "command", "tool"), "Stop": ("stop",), "SessionStart": ("session",)}.items():
        for n in names:
            assert f"hooks.py\" {n}" in wired[event]
    for event in ("PreToolUse", "Stop"):
        for m in hooks[event]:
            assert all(h["command"].endswith("|| exit 2") for h in m["hooks"])
    assert (KIT / "templates/flow.mk").exists()
