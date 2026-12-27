"""adopt.py puts the process into a project: every template copied, every setting filled, nothing overwritten."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
TEMPLATES = KIT / "templates"
SETTINGS = ["--project", "Wealth Frame", "--approver", "Charles", "--approver-github", "jbernec",
            "--repo", "jbernec/wealthframe"]


def adopt(target: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(KIT / "adopt.py"), str(target), *SETTINGS, *extra],
                          capture_output=True, text=True)


def templates() -> list[Path]:
    return sorted(p.relative_to(TEMPLATES) for p in TEMPLATES.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def test_every_template_lands_with_every_setting_filled(tmp_path):
    r = adopt(tmp_path)
    assert r.returncode == 0, r.stderr
    assert templates(), "the kit has templates"
    for rel in templates():
        text = (tmp_path / rel).read_text()
        assert not re.search(r"\{\{[A-Z_]+\}\}", text), f"{rel} still has a setting to fill"
    assert "Wealth Frame" in (tmp_path / "AGENTS.md").read_text()
    assert "jbernec" in (tmp_path / "docs/how-we-build.md").read_text()


def test_an_existing_file_is_never_overwritten(tmp_path):
    (tmp_path / "AGENTS.md").write_text("mine\n")
    r = adopt(tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "AGENTS.md").read_text() == "mine\n"
    assert "AGENTS.md" in r.stdout and "kept" in r.stdout


def test_a_missing_setting_is_refused_and_nothing_is_written(tmp_path):
    r = subprocess.run([sys.executable, str(KIT / "adopt.py"), str(tmp_path), "--project", "X"],
                       capture_output=True, text=True)
    assert r.returncode != 0
    assert not any(tmp_path.iterdir())


def test_every_template_doc_is_on_the_file_map():
    """One home per fact: the file map in AGENTS.md lists every doc the kit installs."""
    agents = (TEMPLATES / "AGENTS.md").read_text()
    for rel in templates():
        if rel.suffix == ".md" and rel.name != "AGENTS.md":
            assert f"`{rel.as_posix()}`" in agents, f"{rel} is not on the file map in templates/AGENTS.md"


def test_nothing_the_kit_ships_names_ifetch_or_uses_em_dashes():
    for p in [*(q for q in TEMPLATES.rglob("*") if "__pycache__" not in q.parts), KIT / "README.md", KIT / "ROADMAP.md"]:
        if p.is_file():
            text = p.read_text()
            assert "\u2014" not in text, f"{p.relative_to(KIT)} has an em dash"
            if p.parent.is_relative_to(TEMPLATES):
                assert "ifetch" not in text.lower(), f"{p.relative_to(KIT)} names ifetch"


def test_the_tools_arrive_ready_to_run(tmp_path):
    """0.2: the hooks keep their run bit, kit.toml carries the settings, and nothing compiled is copied."""
    assert adopt(tmp_path).returncode == 0
    for hook in ("pre-commit", "commit-msg"):
        assert (tmp_path / ".githooks" / hook).stat().st_mode & 0o111, f"{hook} cannot run"
    assert 'approver = "Charles"' in (tmp_path / "kit.toml").read_text()
    assert (tmp_path / "scripts/flow/task.py").exists() and not list(tmp_path.rglob("__pycache__"))
