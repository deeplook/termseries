"""Tests for the saved configuration file."""

from pathlib import Path

import pytest

from termseries.cli.preferences import _load_config

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class TestLoadConfig:
    def test_no_file_returns_empty(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        assert _load_config() == {}

    def test_cwd_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        (tmp_path / ".termseries.env").write_text("THEME=dark\n")
        assert _load_config().get("theme") == "dark"

    def test_global_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        home = tmp_path / "home"
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: home)
        global_conf = home / ".config" / "termseries" / "termseries.env"
        global_conf.parent.mkdir(parents=True)
        global_conf.write_text("THEME=light\n")
        assert _load_config().get("theme") == "light"

    def test_cwd_overrides_global(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        home = tmp_path / "home"
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: home)
        (tmp_path / ".termseries.env").write_text("THEME=dark\n")
        global_conf = home / ".config" / "termseries" / "termseries.env"
        global_conf.parent.mkdir(parents=True)
        global_conf.write_text("THEME=light\n")
        assert _load_config().get("theme") == "dark"

    def test_unknown_keys_present_in_result(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        (tmp_path / ".termseries.env").write_text("THEME=dark\nFOO=bar\n")
        cfg = _load_config()
        assert cfg.get("theme") == "dark"
        assert "foo" in cfg  # unknown keys are lowercased and returned, just unused

    def test_keys_are_lowercased(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        (tmp_path / ".termseries.env").write_text("THEME=light\n")
        assert _load_config().get("theme") == "light"
