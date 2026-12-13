"""Offline distribution of the termseries skill. No agent process is started."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

MANIFEST = ".termseries-skill.json"
SHARED = ".agents"
# CLI executable, configuration directory, discovery directory.
AGENTS = {
    "codex": ("codex", ".codex", SHARED),
    "gemini": ("gemini", ".gemini", SHARED),
    "cursor": ("cursor-agent", ".cursor", SHARED),
    "copilot": ("copilot", ".copilot", SHARED),
    "claude-code": ("claude", ".claude", ".claude"),
}


def bundle() -> dict[str, bytes]:
    """The wheel carries a copy. Editable installs use the repository source."""
    root = Path(__file__).parent / "_skill"
    if not root.is_dir():
        root = Path(__file__).resolve().parents[2] / "skills" / "termseries"
    if not (root / "SKILL.md").is_file():
        raise RuntimeError("The termseries skill is missing. Reinstall termseries.")
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink() and not path.name.startswith(".")
    }


def agent_paths(project: bool) -> dict[str, Path]:
    base = Path.cwd() if project else Path.home()
    return {
        name: base / directory / "skills" / "termseries"
        for name, (_, _, directory) in AGENTS.items()
    }


def detected(name: str) -> bool:
    exe, config, _ = AGENTS[name]
    return (Path.home() / config).is_dir() or shutil.which(exe) is not None


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Installation:
    path: Path
    state: str
    installed_version: str | None = None
    modified: tuple[str, ...] = ()


def inspect(path: Path, files: dict[str, bytes]) -> Installation:
    """Compare installed bytes with their recorded hashes and the current bundle."""
    marker = path / MANIFEST
    roots = [path.parent]
    if path.parent.parent.name in {".agents", ".claude"}:
        roots.append(path.parent.parent)
    for parent in roots:
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            return Installation(path, "unsafe")
    if path.is_symlink() or marker.is_symlink():
        return Installation(path, "unsafe")
    if not path.exists():
        return Installation(path, "missing")
    if not path.is_dir() or not marker.is_file():
        return Installation(path, "unmanaged")
    try:
        record = json.loads(marker.read_text(encoding="utf-8"))
        hashes = record["sha256"]
        installed = record["version"]
        if (
            record["owner"] != "termseries"
            or not isinstance(installed, str)
            or not isinstance(hashes, dict)
            or "SKILL.md" not in hashes
            or not hashes.keys() <= files.keys()
            or any(
                not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value)
                for value in hashes.values()
            )
        ):
            return Installation(path, "unmanaged")
    except (ValueError, KeyError, TypeError):
        return Installation(path, "unmanaged")

    modified = []
    for name in files:
        target = path / name
        # Never follow links out of the installation, including a linked
        # references/ directory whose leaf files are ordinary files.
        parents = (path / part for part in Path(name).parents)
        if target.is_symlink() or any(
            parent.is_symlink() or (parent.exists() and not parent.is_dir())
            for parent in parents
        ):
            return Installation(path, "unsafe", installed)
        if name not in hashes:
            if target.exists():
                return Installation(path, "unmanaged", installed)
            continue
        if target.exists() and not target.is_file():
            return Installation(path, "unsafe", installed)
        if not target.exists() or _digest(target.read_bytes()) != hashes[name]:
            modified.append(name)
    if modified:
        return Installation(path, "modified", installed, tuple(modified))
    current = installed == version("termseries") and hashes == {
        name: _digest(data) for name, data in files.items()
    }
    return Installation(path, "current" if current else "outdated", installed)


def plan(action: str, item: Installation, force: bool) -> str:
    if action == "status":
        return "none"
    if item.state == "missing":
        return "install" if action == "install" else "none"
    if item.state in {"unmanaged", "unsafe"}:
        return "blocked"
    if item.state == "modified" and not force:
        return "blocked"
    if action == "remove":
        return "remove"
    return "none" if item.state == "current" else "update"


def apply(path: Path, action: str, files: dict[str, bytes]) -> None:
    """Only touch the known payload. Never recursively remove a user directory."""
    if action == "none":
        return
    if action == "remove":
        for name in files:
            (path / name).unlink(missing_ok=True)
        (path / MANIFEST).unlink()
        parents = {(path / name).parent for name in files} | {path}
        for folder in sorted(parents, key=lambda p: len(p.parts), reverse=True):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        return
    if action not in {"install", "update"}:
        raise ValueError(f"Invalid installation action: {action}")
    manifest = {
        "owner": "termseries",
        "version": version("termseries"),
        "sha256": {name: _digest(data) for name, data in files.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        staged = Path(temp) / "termseries"
        for name, data in files.items():
            dest = staged / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        (staged / MANIFEST).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        if action == "install":
            staged.rename(path)
        else:
            for name in [*files, MANIFEST]:
                (path / name).parent.mkdir(parents=True, exist_ok=True)
                (staged / name).replace(path / name)
