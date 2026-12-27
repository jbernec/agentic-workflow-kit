"""What the task tool and the guards share: settings, task records, reading specs and tests.

Settings: kit.toml. Records: specs/records/<task>.json, one per task, committed, sealed with a
fingerprint so a hand edit shows. Python 3.11 or later; standard library only.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import tomllib
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "specs/records/"
NBC = "no-behaviour-change"


class Refused(Exception):
    def __init__(self, why: str, next_step: str):
        super().__init__(why)
        self.why, self.next_step = why, next_step


# --- git and settings ---------------------------------------------------------------------

def git(*args: str, check: bool = True) -> str:
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and out.returncode != 0:
        raise Refused(f"git {args[0]} failed: {(out.stderr or out.stdout).strip()[-1500:]}", "fix what it reports, then try again")
    return out.stdout


def paths_from(*args: str) -> list[str]:
    """The paths a git command lists with -z: never quoted, spaces kept."""
    return [p for p in git(*args).split("\0") if p]


def load() -> dict:
    return tomllib.loads((ROOT / "kit.toml").read_text())


def matches(path: str, patterns: list[str]) -> bool:
    return any(path.startswith(p) if p.endswith("/") else fnmatch(path, p) for p in patterns)


def is_test(path: str, cfg: dict) -> bool:
    return matches(path, cfg["paths"]["tests"])


def is_code(path: str, cfg: dict) -> bool:
    return matches(path, cfg["paths"]["code"]) and not is_test(path, cfg)


def is_protected(path: str, cfg: dict) -> bool:
    return matches(path, cfg["paths"]["protected"])


def branch() -> str:
    return git("symbolic-ref", "--short", "-q", "HEAD", check=False).strip()


def main_branch(cfg: dict) -> str:
    return cfg["project"]["main"].split("/", 1)[-1]


# --- records ------------------------------------------------------------------------------

def record_path(task_id: str) -> Path:
    return ROOT / RECORDS / (task_id.replace("/", "-") + ".json")


def grouped(digits: str) -> str:
    """A hash in groups of five, so no run of digits in a record can look like an account number."""
    return "-".join(digits[i:i + 5] for i in range(0, len(digits), 5))


def started(record: dict) -> str:
    """The commit a task started from."""
    return record["started_at"].replace("-", "")


def fingerprint(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != "fingerprint"}
    return "sha256:" + grouped(hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest())


def unseal(text: str, where: str) -> dict:
    record = json.loads(text)
    if record.get("fingerprint") != fingerprint(record):
        raise Refused(f"{where} was changed by hand", f"restore it (git checkout -- {where}); only the task tool writes records")
    return record


def save(record: dict) -> None:
    path = record_path(record["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    record["fingerprint"] = fingerprint(record)
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


def records() -> list[dict]:
    return [unseal(p.read_text(), p.relative_to(ROOT).as_posix()) for p in sorted((ROOT / RECORDS).glob("*.json"))]


def last(record: dict) -> str:
    """Where the task is; allowances, looks and stops do not move it."""
    return [s["step"] for s in record["steps"] if s["step"] in ("opened", "red", "retest", "green")][-1]


def add(record: dict, step: str, by: str, **details) -> None:
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record["steps"].append({"step": step, "at": at, "by": by, **({"details": details} if details else {})})


def live(recs: list[dict]) -> dict | None:
    return next((r for r in recs if last(r) != "green"), None)


def allowed(record: dict | None, path: str, since_proof: bool = False) -> bool:
    """The approver allowed this task to change path; for the task's own tests, since they were last proven."""
    steps = record["steps"] if record else []
    if since_proof:
        proofs = [i for i, s in enumerate(steps) if s["step"] in ("red", "retest")]
        steps = steps[proofs[-1]:] if proofs else steps
    return any(s["step"] == "allowed" and matches(path, s["details"]["paths"]) for s in steps)


def file_hash(data: bytes) -> str:
    return "sha256:" + grouped(hashlib.sha256(data).hexdigest())


def proven(record: dict) -> set[str]:
    return {i for s in record["steps"] if s["step"] in ("red", "retest") for i in s["details"]["failed"]}


def changed_proofs(record: dict, path: str, before: str, after: str) -> list[str]:
    """The tests this finished task proved that a new version of the file changes or drops; added ones are free."""
    old, new = test_bodies(before, path), test_bodies(after, path)
    return sorted(i for i in proven(record) if i in old and new.get(i) != old[i])


# --- specs --------------------------------------------------------------------------------

SCENARIO = re.compile(r"\bUS\d+-AS\d+\b")


def approved(spec_text: str) -> bool:
    m = re.search(r"^\*\*Status\*\*:\s*(\w+)", spec_text, re.M)
    return bool(m) and m.group(1).lower() in ("approved", "building", "done")


def task_line(tasks_text: str, name: str) -> str | None:
    m = re.search(rf"^- \[[ xX]\] {re.escape(name)}\b(.*)$", tasks_text, re.M)
    return m.group(1) if m else None


# --- tests, read from their text ----------------------------------------------------------

JS_TEST = re.compile(r"""(?<![\w.])(?:it|test)(?:\.\w+)?\(\s*(['"`])(?P<name>(?:\\.|(?!\1).)*)\1""")
TEST_FILES = (".py", ".js", ".mjs", ".ts", ".mts")


def test_bodies(text: str, path: str) -> dict[str, str]:
    """{`file::test`: its source}, so a changed test can be told from an old one."""
    out: dict[str, str] = {}
    if path.endswith(".py"):
        lines = text.splitlines()

        def visit(nodes, prefix):
            for n in nodes:
                if isinstance(n, ast.ClassDef):
                    visit(n.body, [*prefix, n.name])
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
                    start = min([n.lineno, *(d.lineno for d in n.decorator_list)]) - 1
                    out["::".join([path, *prefix, n.name])] = "\n".join(lines[start:n.end_lineno])
        try:
            visit(ast.parse(text).body, [])
        except SyntaxError as e:
            raise Refused(f"{path} has a syntax error (line {e.lineno})", "fix the test; a typo is not a red") from e
        return out
    for m in JS_TEST.finditer(text):
        key = f"{path}::" + re.sub(r"\\(.)", r"\1", m.group("name"))
        out[key] = out.get(key, "") + text[m.start():_call_end(text, m.end())]
    return out


def _call_end(text: str, i: int) -> int:
    """Where the call opened before i closes: brackets counted, strings and comments skipped."""
    depth = 1
    while i < len(text):
        c = text[i]
        if c in "'\"`":
            i += 1
            while i < len(text) and text[i] != c:
                i += 2 if text[i] == "\\" else 1
        elif text.startswith("//", i):
            i = text.find("\n", i) if "\n" in text[i:] else len(text)
        elif text.startswith("/*", i):
            i = text.find("*/", i) + 1 if "*/" in text[i:] else len(text)
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def scenarios_named(test_id: str, body: str, prefix: str) -> set[str]:
    """The scenarios a test says it proves: in its name, or a Python test's docstring; an ID used as data is not one."""
    text = test_id
    if test_id.split("::")[0].endswith(".py"):
        text += " " + " ".join(re.findall(r'"""(.*?)"""', body, re.S)[:1])
    return set(re.findall(rf"(?<![\w/]){prefix}/(US\d+-AS\d+)\b", text))
