"""Verify packaged integrations and install the skill from the wheel alone."""

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_bundled_skill(tmp_path: Path) -> None:
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("Packaging test requires uv")
    source = tmp_path / "source"
    source.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copyfile(ROOT / name, source / name)
    for name in ("src", "skills"):
        shutil.copytree(
            ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    subprocess.run(
        [uv, "build", "--offline", "--python", sys.executable],
        check=True,
        cwd=source,
        timeout=90,
    )
    dist = source / "dist"
    (wheel,) = dist.glob("*.whl")
    (archive,) = dist.glob("*.tar.gz")
    # Keep the application away from the editable checkout and the build tree.
    installed = tmp_path / "installed"
    with zipfile.ZipFile(wheel) as package, tarfile.open(archive) as sdist:
        package.extractall(installed)
        names = {path.split("/", 1)[1] for path in sdist.getnames() if "/" in path}
        assert "src/termseries/terminal/panes/layer.lua" in names
        # Resources next to the modules that read them.
        for resource in (
            "render/styles/dark.mplstyle",
            "render/styles/light.mplstyle",
            "browser/assets/viewer.html",
            "browser/assets/viewer.js",
            "browser/assets/viewer.css",
            "browser/assets/ticks.js",
        ):
            assert f"src/termseries/{resource}" in names
            assert (installed / "termseries" / resource).is_file()
        assert (installed / "termseries/terminal/panes/layer.lua").read_bytes() == (
            ROOT / "src/termseries/terminal/panes/layer.lua"
        ).read_bytes()
        for path in (ROOT / "skills/termseries").rglob("*"):
            if path.is_file():
                assert path.relative_to(ROOT).as_posix() in names
                rel = path.relative_to(ROOT / "skills/termseries")
                assert (
                    installed / "termseries/_skill" / rel
                ).read_bytes() == path.read_bytes()
    project = tmp_path / "project"
    project.mkdir()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "termseries",
            "skills",
            "install",
            "--project",
            "--agent",
            "codex",
        ],
        env={**os.environ, "PYTHONPATH": str(installed)},
        cwd=project,
        check=True,
        timeout=60,
    )
    target = project / ".agents/skills/termseries"
    for path in (installed / "termseries/_skill").rglob("*"):
        if path.is_file():
            assert (
                target / path.relative_to(installed / "termseries/_skill")
            ).read_bytes() == path.read_bytes()
