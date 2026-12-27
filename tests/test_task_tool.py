"""The task tool: a task opens on an approved spec, its tests fail first, and green means proven."""

from __future__ import annotations

import pytest
from flowrepo import CODE, CONFIG, SPEC, TEST, make, ok, refused

# --- open ---------------------------------------------------------------------------------


def test_open_reads_the_approval_from_main_not_from_the_working_copy(tmp_path):
    repo = make(tmp_path / "r", status="Draft")
    refused(repo.task("open", "002/T010"), "not approved")
    repo.write("specs/002-demo/spec.md", SPEC.format(status="Approved"))
    refused(repo.task("open", "002/T010"), "not approved")
    repo.raw_commit("an agent marks its own spec approved")
    refused(repo.task("open", "002/T010"), "not approved")
    repo.git("branch", "-f", "main", "work")  # the approver merges it
    ok(repo.task("open", "002/T010"))


@pytest.mark.parametrize("status", ["Building", "Done"])
def test_open_accepts_a_spec_past_approval(tmp_path, status):
    ok(make(tmp_path / "r", status=status).task("open", "002/T010"))


def test_open_refuses_an_unknown_task_and_a_second_one(repo):
    refused(repo.task("open", "002/T099"), "T099")
    refused(repo.task("open", "../x"), "task ID")
    ok(repo.task("open", "002/T010"))
    refused(repo.task("open", "bug/late"), "002/T010")
    assert "002/T010" in repo.task("status").stdout


def test_open_refuses_to_work_on_main(repo):
    repo.git("switch", "-q", "main")
    refused(repo.task("open", "002/T010"), "branch")


# --- red ----------------------------------------------------------------------------------


def test_red_records_the_failing_tests_and_commits_them(repo):
    repo.red()
    assert repo.steps() == ["opened", "red"]
    assert list(repo.record()["tests"]) == ["tests/demo.test.mjs"]
    assert "Task: 002/T010" in repo.git("log", "-1", "--format=%B")
    assert "tests/demo.test.mjs" in repo.git("show", "--name-only", "--format=", "HEAD")


def test_red_refuses_a_passing_a_skipped_and_an_unnamed_test(repo):
    ok(repo.task("open", "002/T010"))
    refused(repo.task("red"), "test")
    for extra, word in (("test('002/US1-AS1 weak', () => {})", "weak"),
                        ("test.skip('002/US1-AS1 later', () => { throw 1 })", "later"),
                        ("test('no scenario', () => { throw 1 })", "no scenario"),
                        ("test('002/US9-AS9 unknown', () => { throw 1 })", "US9-AS9")):
        repo.write("tests/demo.test.mjs", TEST + extra + "\n")
        refused(repo.task("red"), word)
    assert repo.steps() == ["opened"]


def test_red_refuses_a_scenario_with_no_test(repo):
    ok(repo.task("open", "002/T010"))
    repo.write("tests/demo.test.mjs", TEST.split("test('002/US1-AS2")[0])
    refused(repo.task("red"), "002/US1-AS2")


def test_red_refuses_a_test_file_that_is_only_broken(repo):
    """A typo is not a red."""
    ok(repo.task("open", "002/T010"))
    repo.write("tests/demo.test.mjs", TEST + "test('002/US1-AS1 oops', () => {\n")
    refused(repo.task("red"), "syntax")


def test_red_refuses_a_file_that_cannot_load_because_it_would_hide_a_weak_test(repo):
    """Importing code that does not exist yet fails the whole file, the worthless test in it included."""
    ok(repo.task("open", "002/T010"))
    repo.write("tests/demo.test.mjs", TEST.replace("const demo = () => import('../src/demo.mjs')",
                                                   "import * as code from '../src/demo.mjs'\nconst demo = () => code"))
    refused(repo.task("red"), "could not load", "inside each test")
    repo.git("clean", "-fdq", "tests")
    repo.write("tests/test_demo.py", 'import nowhere\n\ndef test_a():\n    """002/US1-AS1 002/US1-AS2"""\n    assert True\n')
    refused(repo.task("red"), "could not load")


def test_red_refuses_a_file_that_ends_before_its_tests_run(repo):
    ok(repo.task("open", "002/T010"))
    repo.write("src/demo.mjs", CODE)
    repo.write("tests/demo.test.mjs", TEST + "process.exit(0)\n")
    refused(repo.task("red"), "do not fail")


def test_red_refuses_a_test_that_changes_its_mind(repo, tmp_path):
    ok(repo.task("open", "002/T010"))
    flag = tmp_path / "flag"
    repo.write("tests/demo.test.mjs", TEST + f"""
import fs from 'node:fs'
test('002/US1-AS2 flaky', () => {{ const first = !fs.existsSync('{flag}'); fs.writeFileSync('{flag}', 'x'); assert.ok(!first) }})
""")
    repo.write("src/demo.mjs", "export const answer = () => 0\n")
    refused(repo.task("red"), "unreliable", "flaky")


def test_python_tests_are_proven_too(repo):
    ok(repo.task("open", "bug/rounding"))
    repo.write("tests/test_round.py", "def test_rounding():\n    assert 1 == 2\n")
    ok(repo.task("red"))
    assert repo.record("bug-rounding")["steps"][-1]["details"]["failed"] == ["tests/test_round.py::test_rounding"]


def test_a_fix_needs_a_failing_test_but_no_spec(repo):
    ok(repo.task("open", "bug/net-worth"))
    refused(repo.task("red"), "test that shows the bug")
    repo.write("tests/bug.test.mjs", "import test from 'node:test'\ntest('shows it', () => { throw new Error('x') })\n")
    ok(repo.task("red"))


def test_red_counts_only_tests_new_or_changed_in_this_task(repo):
    repo.write("tests/older.test.mjs", "import test from 'node:test'\ntest('002/US1-AS1 older', () => {})\n")
    repo.raw_commit("an earlier proof")
    repo.red()
    assert not any("older" in i for i in repo.record()["steps"][-1]["details"]["failed"])


# --- the approver's allowance, and retest -------------------------------------------------


def test_only_a_person_outside_an_agent_session_can_allow(repo):
    repo.red()
    refused(repo.task("allow", "tests/demo.test.mjs", "--reason", "a missing case"), "Sam")
    refused(repo.task("allow", "tests/demo.test.mjs", "--reason", " ", agent=False), "reason")
    ok(repo.task("allow", "tests/demo.test.mjs", "--reason", "a missing case", agent=False))


def test_a_retest_needs_the_allowance_and_must_fail_on_the_old_code(repo):
    repo.red()
    repo.build()
    more = "test('002/US1-AS1 more', async () => { assert.ok((await demo()).answer() > 0) })\n"
    repo.write("tests/demo.test.mjs", TEST + more)
    refused(repo.task("retest"), "Sam")
    ok(repo.task("allow", "tests/demo.test.mjs", "--reason", "a missing case", agent=False))
    repo.write("tests/demo.test.mjs", TEST + "test('002/US1-AS1 more', () => { assert.ok(true) })\n")
    refused(repo.task("retest"), "more", "before the task")
    repo.write("tests/demo.test.mjs", TEST + more)
    ok(repo.task("retest"))
    assert repo.steps()[-1] == "retest"
    assert repo.git("worktree", "list").count("\n") == 1, "the old code is never a second checkout"


# --- green --------------------------------------------------------------------------------


def test_green_refuses_until_the_tests_and_every_command_pass(repo):
    repo.red()
    refused(repo.task("green"), "the answer is 42")
    repo.build()
    repo.write("kit.toml", CONFIG.replace('green = ["true"]', 'green = ["true", "echo broken-sum; false"]'))
    repo.raw_commit("a failing suite")
    refused(repo.task("green"), "broken-sum")
    repo.write("kit.toml", CONFIG.replace('green = ["true"]', "green = []"))
    repo.raw_commit("no suite at all")
    refused(repo.task("green"), "green")


def test_green_is_recorded_only_for_committed_code(repo):
    repo.red()
    repo.write("src/demo.mjs", CODE)
    refused(repo.task("green"), "src/demo.mjs", "commit")
    repo.build()
    ok(repo.task("green"))
    assert repo.steps() == ["opened", "red", "green"]
    assert repo.git("status", "--porcelain") == ""


def test_green_refuses_a_test_changed_after_the_red(repo):
    repo.red()
    repo.build()
    repo.write("tests/demo.test.mjs", TEST.replace("42)", "answer())"))
    refused(repo.task("green"), "changed after the red")


def test_a_changed_screen_must_be_looked_at_and_looked_at_again(repo):
    repo.red()
    repo.build()
    repo.write("src/screens/home.mjs", "export const a = 1\n")
    ok(repo.commit("Screen\n\nTask: 002/T010", "src/screens"))
    refused(repo.task("green"), "seen")
    ok(repo.task("seen", "--note", "opened the home page, total shows"))
    repo.write("src/screens/home.mjs", "export const a = 2\n")
    ok(repo.commit("Screen again\n\nTask: 002/T010", "src/screens"))
    refused(repo.task("green"), "seen")
    ok(repo.task("seen", "--note", "opened it again, total shows"))
    ok(repo.task("green"))


def test_no_behaviour_change_needs_a_reason_and_no_red(repo):
    refused(repo.task("open", "nbc/rename", "--reason", "a rename"), "five words")
    ok(repo.task("open", "nbc/rename", "--reason", "renames a helper; nothing runs differently"))
    refused(repo.task("red"), "no red")
    repo.write("src/other.mjs", "export const y = 1\n")
    ok(repo.commit("Rename\n\nTask: nbc/rename", "src/other.mjs"))
    ok(repo.task("green"))


def test_wait_records_and_clears_the_reason(repo):
    repo.red()
    ok(repo.task("wait", "--reason", "Sam decides the rule"))
    assert repo.record()["waiting"]["reason"] == "Sam decides the rule"
    ok(repo.task("wait", "--clear"))
    assert repo.record()["waiting"] is None
