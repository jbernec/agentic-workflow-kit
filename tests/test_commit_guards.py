"""The git guards: what a commit must prove, whoever makes it."""

from __future__ import annotations

import json
import shutil

import pytest
from flowrepo import CODE, CONFIG, TEST, ok, refused


def test_code_names_a_task_whose_red_is_recorded(repo):
    repo.write("src/demo.mjs", CODE)
    refused(repo.commit("add it", "src"), "Task:")
    refused(repo.commit("add it\n\nTask: 002/T010", "src"), "no record")
    ok(repo.task("open", "002/T010"))
    refused(repo.commit("add it\n\nTask: 002/T010", "src"), "no red")
    repo.git("reset", "-q")
    repo.write("tests/demo.test.mjs", TEST)
    (repo.path / "src/demo.mjs").unlink()
    ok(repo.task("red"))
    repo.write("src/demo.mjs", CODE)
    ok(repo.commit("add it\n\nTask: 002/T010", "src"))


def test_a_finished_task_takes_no_more_code(repo):
    repo.red()
    repo.build()
    ok(repo.task("green"))
    repo.write("src/other.mjs", "export const x = 2\n")
    refused(repo.commit("one more thing\n\nTask: 002/T010", "src"), "finished")


def test_docs_specs_and_tests_need_no_task(repo):
    for p in ("docs/a.md", "specs/002-demo/plan.md", "tests/x.test.mjs"):
        repo.write(p, "x\n")
    ok(repo.commit("notes", "docs", "specs", "tests"))


def test_a_code_path_with_a_space_is_still_code(repo):
    repo.write("src/my module.mjs", "x\n")
    refused(repo.commit("add", "src"), "Task:")


def test_a_hand_edited_record_refuses_every_commit(repo):
    repo.red()
    rec = repo.record()
    rec["steps"].append({"step": "green", "at": "x", "by": "me"})
    repo.write("specs/records/002-T010.json", json.dumps(rec))
    repo.write("README.md", "hello\n")
    refused(repo.commit("readme", "README.md"), "by hand")


def test_a_locked_test_cannot_change_move_or_vanish(repo):
    repo.red()
    repo.write("tests/demo.test.mjs", TEST.replace("42)", "answer())"))
    refused(repo.commit("weaken", "tests"), "locked")
    repo.git("reset", "-q", "--hard")
    repo.git("rm", "-q", "tests/demo.test.mjs")
    refused(repo.run("git", "commit", "-qm", "drop"), "locked")
    repo.git("reset", "-q", "--hard")
    repo.git("mv", "tests/demo.test.mjs", "tests/moved.test.mjs")
    refused(repo.run("git", "commit", "-qm", "move"), "locked")


def test_a_proven_test_outlives_its_task_but_new_ones_may_join_it(repo):
    repo.red()
    repo.build()
    ok(repo.task("green"))
    repo.write("tests/demo.test.mjs", TEST + "test('another', () => {})\n")
    ok(repo.commit("a new test beside it", "tests"))
    repo.write("tests/demo.test.mjs", TEST.replace("42)", "answer())"))
    refused(repo.commit("weaken a finished proof", "tests"), "002/T010")


def test_a_protected_file_needs_the_approvers_allowance_in_an_open_task(repo):
    repo.write("checks/money.mjs", "// weaker\n")
    refused(repo.commit("loosen", "checks"), "protected")
    repo.git("reset", "-q", "--hard")
    refused(repo.task("allow", "checks/money.mjs", "--reason", "new rule", agent=False), "task")
    ok(repo.task("open", "nbc/guard", "--reason", "rewords a comment in one guard"))
    ok(repo.task("allow", "checks/money.mjs", "--reason", "new rule", agent=False))
    repo.write("checks/money.mjs", "// reworded\n")
    ok(repo.commit("Reword\n\nTask: nbc/guard", "checks"))
    repo.write("checks/other.mjs", "// not allowed\n")
    refused(repo.commit("Slip one in\n\nTask: nbc/guard", "checks"), "checks/other.mjs")


def test_a_merge_brings_main_in_untouched_but_not_a_change_slipped_into_it(repo):
    repo.red()
    repo.git("switch", "-q", "main")
    repo.write("checks/money.mjs", "// main's own\n")
    repo.write("src/other.mjs", "export const x = 3\n")
    repo.raw_commit("main moves on")
    repo.git("switch", "-q", "work")
    ok(repo.run("git", "merge", "-q", "--no-ff", "-m", "merge main", "main"))
    repo.git("reset", "-q", "--hard", "HEAD~1")
    ok(repo.run("git", "merge", "-q", "--no-ff", "--no-commit", "main"))
    repo.write("checks/money.mjs", "// slipped in\n")
    refused(repo.commit("merge main", "checks"), "protected")


def test_the_projects_own_commit_commands_run_and_can_refuse(repo):
    repo.write("kit.toml", CONFIG.replace("commit = []", 'commit = ["echo private-path; false"]'))
    repo.raw_commit("a project guard")
    repo.write("docs/a.md", "a\n")
    refused(repo.commit("docs", "docs"), "private-path")


@pytest.mark.skipif(not shutil.which("gitleaks"), reason="gitleaks is not installed")
def test_a_secret_is_refused_and_a_clean_file_is_not(repo):
    repo.write("kit.toml", CONFIG.replace("secret_scan = false", "secret_scan = true"))
    repo.raw_commit("scan on")
    repo.write("docs/a.md", "clean\n")
    ok(repo.commit("docs", "docs"))
    repo.write("docs/key.md", "token = ghp_" + "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY3zA5" + "\n")
    refused(repo.commit("oops", "docs"), "secret")


def test_a_guard_that_breaks_blocks(repo):
    repo.write("kit.toml", "not toml [")
    repo.write("docs/a.md", "a\n")
    r = repo.commit("docs", "docs")
    assert r.returncode != 0 and "Refused" in r.stderr
