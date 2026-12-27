"""The proof repeated on GitHub: an honest branch passes, and each way of faking one is refused."""

from __future__ import annotations

import re
import sys

import pytest
from flowrepo import CODE, FLOW, ok, refused


def proof(repo):
    return repo.run(sys.executable, f"{FLOW}/proof.py", "main")


@pytest.fixture
def done(repo):
    repo.red()
    repo.build()
    ok(repo.task("green"))
    return repo


def test_an_honest_task_passes(done):
    assert "2 new or changed test(s) fail on main's old code" in ok(proof(done)).stdout


def test_an_unfinished_task_is_refused(repo):
    repo.red()
    repo.build()
    refused(proof(repo), "not finished", "002/T010")


def test_a_test_that_passes_on_the_old_code_is_refused(done):
    done.write("tests/demo.test.mjs", done.read("tests/demo.test.mjs") + "test('worthless', () => {})\n")
    done.raw_commit("slip a test in")
    refused(proof(done), "worthless", "old code")


def test_code_broken_after_green_is_refused(done):
    done.write("src/demo.mjs", CODE.replace("42", "41"))
    done.raw_commit("Break it\n\nTask: 002/T010")
    refused(proof(done), "fail on the new code")


def test_code_with_no_finished_task_is_refused(done):
    done.write("src/other.mjs", "export const x = 2\n")
    done.raw_commit("sneak\n\nTask: bug/unknown")
    refused(proof(done), "src/other.mjs", "no task finished")


def test_an_edited_record_is_refused(done):
    path = "specs/records/002-T010.json"
    done.write(path, done.read(path).replace("answer", "reply"))
    done.raw_commit("edit the record")
    refused(proof(done), "changed by hand")


def test_a_deleted_record_is_refused(done):
    done.git("branch", "-f", "main", "work")
    done.git("rm", "-q", "specs/records/002-T010.json")
    done.raw_commit("drop it")
    refused(proof(done), "deleted")


def test_settings_come_from_main(done):
    done.write("kit.toml", done.read("kit.toml").replace('code = ["src/", "kit.toml"]', "code = []"))
    done.write("src/other.mjs", "export const x = 2\n")
    done.raw_commit("loosen the settings")
    refused(proof(done), "no task finished")


def test_docs_alone_pass_and_a_protected_file_is_announced(repo):
    repo.write("docs/a.md", "hello\n")
    repo.write("checks/money.mjs", "// changed\n")
    repo.raw_commit("docs")
    out = ok(proof(repo)).stdout
    assert "::warning::" in out and "checks/money.mjs" in out


def test_a_record_holds_no_long_run_of_digits(done):
    assert not re.search(r"\d{6,}", done.read("specs/records/002-T010.json"))
