#!/usr/bin/env python3
"""Put the agentic workflow kit's process into a project.

    python3 adopt.py ../wealthframe --project "Wealth Frame" --approver Charles \
        --approver-github jbernec --repo jbernec/wealthframe

Copies every file under templates/ into the project and fills its settings.
A file the project already has is kept and reported, never overwritten.
Standard library only; Python 3.11 or later.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent / "templates"
SETTING = re.compile(r"\{\{([A-Z_]+)\}\}")


def settings(args: argparse.Namespace) -> dict[str, str]:
    return {
        "PROJECT": args.project,
        "APPROVER": args.approver,
        "APPROVER_GITHUB": args.approver_github,
        "REPO": args.repo,
        "REPO_NAME": args.repo.split("/")[-1],
    }


def fill(text: str, values: dict[str, str], rel: Path) -> str:
    def one(m: re.Match[str]) -> str:
        if m.group(1) not in values:
            raise SystemExit(f"{rel}: unknown setting {m.group(0)}")
        return values[m.group(1)]
    return SETTING.sub(one, text)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("target", type=Path, help="the project's folder")
    p.add_argument("--project", required=True, help="the project's name, as people say it")
    p.add_argument("--approver", required=True, help="the person who approves specs, plans and high-risk changes")
    p.add_argument("--approver-github", required=True, help="that person's GitHub login")
    p.add_argument("--repo", required=True, help="owner/name of the project's GitHub repository")
    args = p.parse_args(argv)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        p.error("--repo must look like owner/name")
    values = settings(args)

    files = sorted(f for f in TEMPLATES.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    planned = [(f.relative_to(TEMPLATES), fill(f.read_text(), values, f.relative_to(TEMPLATES))) for f in files]
    added, kept = [], []
    for rel, text in planned:
        dest = args.target / rel
        if dest.exists():
            kept.append(rel)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
        dest.chmod((TEMPLATES / rel).stat().st_mode & 0o777)
        added.append(rel)

    for rel in added:
        print(f"added {rel}")
    for rel in kept:
        print(f"kept  {rel} (the project already has it; compare with templates/{rel} by hand)")
    print(f"\n{len(added)} added, {len(kept)} kept. Next: fill the mission and stack in the constitution,"
          " the product definition, and start the first feature with /speckit-specify.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
