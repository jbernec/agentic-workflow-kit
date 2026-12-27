#!/usr/bin/env python3
"""The guards on this machine (docs/how-we-build.md). A guard that breaks blocks; it never allows.

    pre-commit | commit-msg FILE                  git, through .githooks/ (make hooks-on)
    edit | command | tool | stop | session        Claude Code, through .claude/settings.json; JSON on stdin

These stop mistakes and shortcuts, not a determined forger: the proof is repeated on GitHub.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules  # noqa: E402
import task  # noqa: E402
from rules import NBC, RECORDS, ROOT, Refused, git  # noqa: E402

HOOKS_DIR = ".githooks"


# --- git ----------------------------------------------------------------------------------

def staged() -> dict[str, bytes | None]:
    """{path: its staged content, None if removed}; a move is a removal and an addition.
    During a merge, a path staged exactly as the other side has it is that side's work, not a change here."""
    merging = (ROOT / git("rev-parse", "--git-path", "MERGE_HEAD").strip()).exists()
    out = {}
    for path in rules.paths_from("diff", "--cached", "--no-renames", "--name-only", "-z"):
        blob = git("rev-parse", "-q", "--verify", f":0:{path}", check=False)
        if merging and blob == git("rev-parse", "-q", "--verify", f"MERGE_HEAD:{path}", check=False):
            continue
        out[path] = subprocess.run(["git", "cat-file", "blob", blob.strip()], cwd=ROOT, capture_output=True, check=True).stdout if blob else None
    return out


def commit_msg(message_file: str) -> None:
    cfg = rules.load()
    code = [p for p in staged() if rules.is_code(p, cfg)]
    if not code:
        return
    text = "\n".join(line for line in Path(message_file).read_text().splitlines() if not line.startswith("#"))
    m = re.search(r"^Task:\s*(\S+)\s*$", text, re.M)
    if not m:
        raise Refused(f"this commit changes code ({', '.join(code[:5])}) but names no task", "add a line 'Task: 002/T010'")
    rec = next((r for r in rules.records() if r["id"] == m.group(1)), None)
    if rec is None:
        raise Refused(f"{m.group(1)} has no record", f"make task-open T={m.group(1)}")
    if rules.last(rec) == "green":
        raise Refused(f"{rec['id']} is finished: its green covers the code as it was", "open a new task for this change")
    if rules.last(rec) == "opened" and rec["kind"] != NBC:
        raise Refused(f"{rec['id']} has no red yet", "write its tests, failing, then make task-red")


def pre_commit() -> None:
    cfg = rules.load()
    changes, recs = staged(), rules.records()
    for path, data in changes.items():
        if path.startswith(RECORDS) and data is not None:
            rules.unseal(data.decode(), path)
        elif path.startswith(RECORDS):
            raise Refused(f"{path} is a task's record and would be deleted", "records stay")
    rec = rules.live(recs)
    for path, data in changes.items():
        if rules.is_protected(path, cfg) and not rules.allowed(rec, path):
            raise Refused(f"{path} is protected", task.ask_allow(cfg, [path]))
        for r in recs:
            if path not in r["tests"] or (data is not None and rules.file_hash(data) == r["tests"][path]):
                continue
            if rules.last(r) != "green":
                raise Refused(f"{path} is locked by {r['id']} since its red", task.ask_allow(cfg, [path]))
            before = git("show", f"HEAD:{path}", check=False)
            changed = rules.changed_proofs(r, path, before, (data or b"").decode())
            if changed and not rules.allowed(rec, path):
                raise Refused(f"this changes tests {r['id']} proved: {', '.join(changed)}", task.ask_allow(cfg, [path]))
    if cfg["commands"]["secret_scan"]:
        secret_scan()
    for command in cfg["commands"]["commit"]:
        out = subprocess.run(command, shell=True, cwd=ROOT, capture_output=True, text=True)
        if out.returncode != 0:
            raise Refused(f"'{command}' refuses this commit:\n{(out.stdout + out.stderr).strip()[-1500:]}", "fix it, then commit again")


def secret_scan() -> None:
    tool = shutil.which("gitleaks") or shutil.which("gitleaks", path=str(Path.home() / ".local/bin"))
    if not tool:
        raise Refused("gitleaks is not installed, so this commit cannot be checked for secrets", "install gitleaks, then commit again")
    out = subprocess.run([tool, "git", "--pre-commit", "--staged", "--redact", "--no-banner", "--verbose", "--exit-code", "1", str(ROOT)],
                         cwd=ROOT, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise Refused("a secret is in this commit:\n" + (out.stdout + out.stderr).strip()[-1500:],
                      "take it out, and replace it if it is real; a checked false alarm goes in .gitleaksignore")


# --- Claude Code: edits -------------------------------------------------------------------

def edit(data: dict) -> None:
    ti = data["tool_input"]
    target = Path(data.get("cwd") or ROOT, ti.get("file_path") or ti.get("notebook_path") or "").resolve()
    if not target.is_relative_to(ROOT):
        return
    path = target.relative_to(ROOT).as_posix()
    if path.split("/")[0] == ".git":
        raise Refused("git's own files are not edited by hand", "use git commands")
    if path.startswith(RECORDS):
        raise Refused(f"{path} is a task's record; only the task tool writes it", "make task-status shows where the task is")
    cfg, rec = rules.load(), rules.live(rules.records())
    if rules.is_protected(path, cfg) and not rules.allowed(rec, path):
        raise Refused(f"{path} is protected", ("" if rec else "open a task, then ") + task.ask_allow(cfg, [path]))
    if rec and path in rec["tests"] and not rules.allowed(rec, path, since_proof=True):
        raise Refused(f"{path} is locked by {rec['id']} since its red", task.ask_allow(cfg, [path]))
    if not rules.is_code(path, cfg):
        return
    if rec is None:
        raise Refused(f"{path} is code and no task is open", "make task-open T=002/T010 (or T=bug/<name>), write its tests, make task-red")
    if rules.last(rec) == "opened" and rec["kind"] != NBC:
        raise Refused(f"{path} is code and {rec['id']} has no red yet", "write its tests, failing, then make task-red")


# --- Claude Code: commands ----------------------------------------------------------------

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)\n\s*\2\s*(?=\n|$|\))", re.S)
INNER = re.compile(r"\$\(((?:[^()]|\([^()]*\))*)\)|`([^`]*)`")
SHELLS = {"bash", "sh", "zsh", "dash"}
CHECKED = SHELLS | {"git", "gh", "make", "gmake", "task.py", "eval"}
TEXT = {"grep", "rg", "sed", "awk", "echo", "printf", "cat", "ls", "head", "tail", "wc", "which", "man", "type", "less", "jq", "tee"}
SKIPPED = {"if", "then", "elif", "else", "do", "while", "until", "!", "{", "}"}
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
RISKY = re.compile(r"\b(git|gh)\b.*\b(push|commit|config|merge|worktree|api|review)\b|task-allow|task\.py", re.S)


def name_of(word: str) -> str:
    return word.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".exe").lower()


def tokens(text: str) -> list[str]:
    for attempt in (text, re.sub(r"(?m)(^|\s)#.*$", r"\1", text)):  # an apostrophe in a comment is not a quote
        lex = shlex.shlex(attempt, posix=True, punctuation_chars=";&|()\n")
        lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
        try:
            return list(lex)
        except ValueError:
            continue
    if RISKY.search(text):
        raise Refused("this command could not be read (a quote is not closed)", "close the quotes, or run its parts one at a time")
    return text.split()


def segments(text: str) -> list[list[str]]:
    out: list[list[str]] = [[]]
    for tok in tokens(text):
        if tok and set(tok) <= set(";&|()\n"):
            out.append([])
        else:
            out[-1].append(tok)
    return [s for s in out if s]


def check_command(text: str, cfg: dict, depth: int = 0) -> None:
    if depth > 4:
        raise Refused("this command is nested too deep to read", "run its parts one at a time")
    inner = []

    def heredoc(m: re.Match) -> str:
        line = text[:m.start()].rsplit("\n", 1)[-1] + " " + m.group(3)
        if any(name_of(w) in SHELLS for w in re.split(r"[\s;|&(]+", line)):
            inner.append(m.group(4))
        return "<<TEXT" + m.group(3)

    plain = HEREDOC.sub(heredoc, text)
    inner += [m.group(1) or m.group(2) or "" for m in INNER.finditer(plain)]
    parts = segments(plain)
    for words in parts:
        if (words[0] in ("env", "unset", "export") and "CLAUDECODE" in words) or any(w.startswith("CLAUDECODE=") for w in words):
            raise Refused("this hides that an agent is running the command", "run it as it is")
        while words and (words[0] in SKIPPED or ASSIGNMENT.match(words[0])):
            words = words[1:]
        if not words or name_of(words[0]) in TEXT:
            continue
        starts = [0] if name_of(words[0]) in CHECKED else [i for i, w in enumerate(words) if name_of(w) in CHECKED]
        for i in starts:  # behind sudo, env, xargs, find -exec or anything else unknown: look at each tool named
            name, args = name_of(words[i]), words[i + 1:]
            if name == "git":
                check_git(args, cfg)
            elif name == "gh":
                check_gh(args, cfg)
            elif (name in ("make", "gmake") and "task-allow" in args) or (name == "task.py" and args[:1] == ["allow"]):
                raise Refused(f"only {task.approver(cfg)} can allow this", f"ask {task.approver(cfg)} to run it in their own terminal")
            elif name == "eval":
                inner.append(" ".join(args))
            elif name in SHELLS:
                inner += [after for flag, after in zip(args, args[1:]) if re.fullmatch(r"-[a-z]*c", flag)][:1]
                inner += [" ".join([w[3:], *args[n + 1:]]) for n, w in enumerate(args) if w.startswith("<<<")]
                if all(w.startswith("-") for w in args):  # it reads its commands from a pipe
                    inner += [" ".join(s[1:]) for s in parts if name_of(s[0]) in ("echo", "printf")]
    for body in inner:
        check_command(body, cfg, depth + 1)


def check_git(args: list[str], cfg: dict) -> None:
    on = "commit normally; the guards must run"
    while args and args[0].startswith("-"):
        if args[0] in ("-c", "--config-env") and "hookspath" in "".join(args[1:2]).lower():
            raise Refused("overriding core.hooksPath skips the commit guards", on)
        args = args[2:] if args[0] in ("-c", "-C", "--git-dir", "--work-tree", "--config-env", "--namespace") else args[1:]
    if not args:
        return
    sub, rest = args[0], args[1:]
    if sub == "commit" and skips_guards(rest) or sub in ("merge", "am") and any(w.startswith("--no-v") for w in rest):
        raise Refused("--no-verify skips the commit guards", on)
    if sub == "config" and any("hookspath" in w.lower() for w in rest) and not {"--get", "--get-all", "--get-regexp", "get"} & set(rest):
        values = [w for w in rest if not w.startswith("-") and "hookspath" not in w.lower() and w != "set"]
        if any("unset" in w for w in rest) or values not in ([HOOKS_DIR], [str(ROOT / HOOKS_DIR)]):
            raise Refused("changing core.hooksPath switches the commit guards off", "make hooks-on sets it")
    if sub == "worktree" and rest[:1] == ["add"] and not cfg["project"]["worktrees"]:
        raise Refused("this project has one checkout: a second one can serve old code over live data", "work on a branch here")
    if sub == "push":
        check_push(rest, cfg)


def skips_guards(rest: list[str]) -> bool:
    """--no-verify or -n among commit's own options, not inside a message."""
    i = 0
    while i < len(rest):
        w = rest[i]
        if w.startswith("--no-v"):
            return True
        if w in ("--message", "--file", "--author", "--date", "--template", "--reuse-message", "--reedit-message", "--trailer"):
            i += 1
        elif re.match(r"-[a-zA-Z]", w):
            letters = re.match(r"-([^mFCct]*)([mFCct]?)(.*)", w, re.S)
            if "n" in letters.group(1):
                return True
            if letters.group(2) and not letters.group(3):
                i += 1
        i += 1
    return False


def check_push(rest: list[str], cfg: dict) -> None:
    main, who = rules.main_branch(cfg), task.approver(cfg)
    words = [w for w in rest if not w.startswith("-")]
    if any(w.startswith("--force") or w == "--mirror" or re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*", w) for w in rest) or any(w.startswith("+") for w in words):
        raise Refused("a forced push rewrites what is on GitHub", f"ask {who}, who can run it in their own terminal")
    targets = [w.split(":")[-1].removeprefix("refs/heads/") for w in words[1:]] or ["HEAD"]
    if "--all" in rest or main in [rules.branch() if t in ("HEAD", "@") else t for t in targets]:
        raise Refused(f"this pushes to {main}, which changes only when {who} merges a pull request", "push your branch and open a pull request")


def check_gh(args: list[str], cfg: dict) -> None:
    text = " ".join(args)
    words = [w for i, w in enumerate(args) if not w.startswith("-") and (i == 0 or args[i - 1] not in ("-R", "--repo"))]
    merges = words[:2] == ["pr", "merge"] or (words[:1] == ["api"] and re.search(r"/merges?\b|mergePullRequest|PullRequestAutoMerge", text))
    if merges or (words[:2] == ["pr", "review"] and {"-a", "--approve"} & set(args)):
        raise Refused(f"only {task.approver(cfg)} approves and merges", f"tell {task.approver(cfg)} the pull request is ready")


def command(data: dict) -> None:
    check_command(data["tool_input"]["command"], rules.load())


def tool(data: dict) -> None:
    if re.search(r"merge_?(pull|pr)|auto_?merge", data["tool_name"], re.I):
        who = task.approver(rules.load())
        raise Refused(f"only {who} approves and merges", f"tell {who} the pull request is ready")


# --- Claude Code: the end of a turn, the start of a session -------------------------------

def stop(data: dict) -> None:
    note, counter = task.session_note(), ROOT / git("rev-parse", "--git-path", "flow-stops").strip()
    rec = rules.live(rules.records())
    ours = not note.exists() or note.read_text() == data["session_id"]
    if rec is None or not ours or rec["waiting"] or rules.last(rec) not in ("red", "retest"):
        return
    tests = task.task_tests(rec, rules.load())
    results = task.run_tests(ROOT, tests)
    failing = [i for i in tests if results[i] != "passed"]
    count = int(counter.read_text()) + 1 if counter.exists() else 1
    if failing and count <= 3:
        counter.write_text(str(count))
        raise Refused(f"{rec['id']} is not done, these tests still fail: {', '.join(failing)}",
                      'keep building until they pass; if you need the approver, make task-wait REASON="..."')
    counter.unlink(missing_ok=True)
    if failing:
        rules.add(rec, "stopped", "agent", failing=failing)
        rules.save(rec)


def session(data: dict) -> None:
    print("How we build: " + task.status())
    if git("config", "--get", "core.hooksPath", check=False).strip() not in (HOOKS_DIR, str(ROOT / HOOKS_DIR)):
        print("Warning: the commit guards are off. Switch them on: make hooks-on")


CLAUDE = {"edit": edit, "command": command, "tool": tool, "stop": stop, "session": session}


def main(argv: list[str]) -> int:
    name = argv[0] if argv else ""
    blocks = 2 if name in CLAUDE else 1
    try:
        if name in CLAUDE:
            CLAUDE[name](json.loads(sys.stdin.read()))
        elif name == "pre-commit":
            pre_commit()
        elif name == "commit-msg":
            commit_msg(argv[1])
        else:
            raise Refused(f"'{name}' is not a guard", "see the top of scripts/flow/hooks.py")
    except Refused as e:
        print(f"Refused: {e.why}\nNext: {e.next_step}", file=sys.stderr)
        return blocks
    except Exception as e:  # noqa: BLE001
        print(f"Refused: the {name} guard failed to run ({type(e).__name__}: {e})\nNext: fix the cause; a broken guard blocks", file=sys.stderr)
        return 0 if name == "session" else blocks
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
