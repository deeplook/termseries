"""Skill operations run against isolated home and project trees."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from termseries import skills
from termseries.cli import app
from tests.cli.support import runner


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    project = tmp_path / "project"
    home.mkdir()
    project.mkdir()
    monkeypatch.chdir(project)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(skills.shutil, "which", lambda exe: None)
    return home


def invoke(*args, expected=0):
    result = runner.invoke(app, ["skills", *args, "--json"])
    assert result.exit_code == expected, result.output
    return json.loads(result.stdout)


def test_list_and_show_do_not_install(home, monkeypatch):
    monkeypatch.setattr(
        skills.shutil, "which", lambda exe: exe if exe == "codex" else None
    )
    agents = invoke("list")["agents"]
    assert {row["name"] for row in agents if row["detected"]} == {"codex"}
    assert invoke("show")["content"] == skills.bundle()["SKILL.md"].decode("utf-8")
    assert not list(home.iterdir())


def test_detection_and_preview(home):
    assert len(invoke("install", "--dry-run")["destinations"]) == 1
    (home / ".claude").mkdir()
    preview = invoke("install", "--dry-run")
    assert len(preview["destinations"]) == 2
    assert all(not row["applied"] for row in preview["destinations"])
    assert not (home / ".agents").exists()
    assert not (home / ".claude/skills").exists()
    assert runner.invoke(app, ["--dry-run", "skills", "install"]).exit_code == 0
    assert not (home / ".agents").exists()
    actual = invoke("install")
    assert all(row["applied"] for row in actual["destinations"])
    assert all(row["state"] == "current" for row in invoke("status")["destinations"])


def test_shared_agents_install_once_and_are_idempotent(home):
    args = [
        "--agent",
        "codex",
        "--agent",
        "gemini",
        "--agent",
        "cursor",
        "--agent",
        "copilot",
    ]
    (row,) = invoke("install", *args)["destinations"]
    path = home / ".agents/skills/termseries"
    assert row["path"] == str(path)
    for name, data in skills.bundle().items():
        assert (path / name).read_bytes() == data
    stamp = (path / skills.MANIFEST).stat().st_mtime_ns
    assert invoke("install", *args)["destinations"][0]["action"] == "none"
    assert (path / skills.MANIFEST).stat().st_mtime_ns == stamp
    invoke("remove", "--agent", "gemini")
    assert not path.exists()
    assert invoke("remove", "--agent", "codex")["destinations"][0]["action"] == "none"


def test_project_all_and_custom(home):
    invoke("install", "--project", "--all")
    assert Path(".agents/skills/termseries/SKILL.md").is_file()
    assert Path(".claude/skills/termseries/SKILL.md").is_file()
    invoke("install", "--path", "my skills")
    assert Path("my skills/termseries/SKILL.md").is_file()
    assert not list(home.iterdir())


def test_update_from_changed_bundle_does_not_create_missing_target(home, monkeypatch):
    invoke("install", "--agent", "codex")
    data = skills.bundle()
    data["SKILL.md"] += b"\nNew instructions\n"
    monkeypatch.setattr(skills, "bundle", lambda: data)
    assert (
        invoke("status", "--agent", "codex")["destinations"][0]["state"] == "outdated"
    )
    invoke("update", "--dry-run")
    entry = home / ".agents/skills/termseries/SKILL.md"
    assert entry.read_bytes() != data["SKILL.md"]
    invoke("update")
    assert entry.read_bytes() == data["SKILL.md"]
    assert not (home / ".claude").exists()
    monkeypatch.setattr(skills, "version", lambda _: "next")
    assert (
        invoke("status", "--agent", "codex")["destinations"][0]["state"] == "outdated"
    )


@pytest.mark.parametrize("operation", ["install", "update", "remove"])
def test_modifications_block_every_destination_until_forced(home, operation):
    invoke("install", "--all")
    path = home / ".claude/skills/termseries"
    entry = path / "references/examples.md"
    entry.write_bytes(b"custom")
    extra = path / "extra.txt"
    extra.write_bytes(b"keep")
    result = invoke(operation, "--all", expected=1)
    assert result["status"] == "blocked"
    assert not any(row["applied"] for row in result["destinations"])
    assert (home / ".agents/skills/termseries/SKILL.md").exists()
    assert entry.read_bytes() == b"custom"
    invoke(operation, "--force", "--all")
    if operation == "remove":
        assert not entry.exists()
        assert not (path / skills.MANIFEST).exists()
    else:
        assert entry.read_bytes() == skills.bundle()["references/examples.md"]
    assert extra.read_bytes() == b"keep"


@pytest.mark.parametrize(
    "manifest",
    [
        None,
        "broken",
        json.dumps(
            {
                "owner": "termseries",
                "version": "old",
                "sha256": {"../outside": "0" * 64, "SKILL.md": "1" * 64},
            }
        ),
    ],
)
def test_never_take_over_unmanaged_tree(home, manifest):
    path = home / ".agents/skills/termseries"
    path.mkdir(parents=True)
    (path / "SKILL.md").write_bytes(b"private")
    if manifest:
        (path / skills.MANIFEST).write_text(manifest, encoding="utf-8")
    for action in ("install", "update", "remove"):
        (row,) = invoke(action, "--agent", "codex", "--force", expected=1)[
            "destinations"
        ]
        assert row["state"] == "unmanaged"
    assert (path / "SKILL.md").read_bytes() == b"private"


def test_reject_linked_directories(home):
    try:
        (home / ".agents").symlink_to(Path.cwd(), target_is_directory=True)
    except OSError:
        pytest.skip("Symlinks unavailable")
    invoke("install", "--agent", "codex", "--force", expected=1)
    assert not Path("skills").exists()
    invoke("install", "--agent", "claude-code")
    skill = home / ".claude/skills/termseries"
    (skill / "references").rename("refs")
    (skill / "references").symlink_to(Path.cwd() / "refs", target_is_directory=True)
    invoke("remove", "--agent", "claude-code", "--force", expected=1)
    assert Path("refs/examples.md").exists()


@pytest.mark.parametrize(
    "options",
    [
        ["--agent", "unknown"],
        ["--agent", "codex", "--all"],
        ["--project", "--path", "other"],
        ["--agent", "codex", "--path", "other"],
    ],
)
def test_bad_options_are_usage_errors(home, options):
    result = runner.invoke(app, ["skills", "install", *options])
    assert result.exit_code == 2
    assert not list(home.iterdir())


def test_human_skill_reports_and_local_changes(home):
    listing = runner.invoke(app, ["skills", "list"])
    assert listing.exit_code == 0 and "not detected" in listing.stdout
    shown = runner.invoke(app, ["skills", "show"])
    assert shown.stdout == skills.bundle()["SKILL.md"].decode("utf-8")
    args = ["skills", "install", "--agent", "codex"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0 and "installed" in result.stdout
    path = home / ".agents/skills/termseries/SKILL.md"
    path.write_text("custom", encoding="utf-8")
    result = runner.invoke(app, ["skills", "remove", "--agent", "codex"])
    assert result.exit_code == 1
    assert "Local changes: SKILL.md" in result.stdout
    assert "No files changed." in result.stdout
    assert "--force" in result.stderr
    assert path.read_text(encoding="utf-8") == "custom"


@pytest.mark.parametrize("as_json", [True, False])
def test_skill_write_error(monkeypatch, as_json):
    def denied(*args):
        raise PermissionError("write denied")

    monkeypatch.setattr(skills, "apply", denied)
    args = ["skills", "install", "--agent", "codex"]
    result = runner.invoke(app, args + (["--json"] if as_json else []))
    assert result.exit_code == 1
    if as_json:
        payload = json.loads(result.stdout)
        assert payload["status"] == "error" and payload["message"] == "write denied"
    else:
        assert "Error: write denied" in result.stderr
