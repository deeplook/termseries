"""The MCP tools, through an in-memory client and a real process."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from termseries.cli import app
from termseries.types import Mode
from tests.cli.support import runner

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def sample(tmp_path: Path) -> str:
    path = tmp_path / "sample.csv"
    path.write_text("date,up,down\n2024-01-01,1,4\n2024-01-02,2,3\n2024-01-03,3,1\n")
    return str(path)


def call(root: Path, *calls: tuple[str, dict[str, Any]]) -> list[Any]:
    pytest.importorskip("mcp")
    from mcp import Client

    from termseries.mcp_server import build_server

    async def session() -> list[Any]:
        async with Client(build_server(root)) as client:
            return [await client.call_tool(name, args) for name, args in calls]

    return asyncio.run(session())


def test_tools_are_typed(tmp_path: Path) -> None:
    pytest.importorskip("mcp")
    from mcp import Client

    from termseries.mcp_server import build_server

    async def listing() -> Any:
        async with Client(build_server(tmp_path)) as client:
            return (await client.list_tools()).tools

    tools = {tool.name: tool for tool in asyncio.run(listing())}
    assert set(tools) == {"fetch", "plot", "compare"}
    for tool in tools.values():
        assert tool.description and tool.output_schema
        for name, schema in tool.input_schema["properties"].items():
            assert schema.get("description"), (tool.name, name)
    assert tools["compare"].annotations.read_only_hint
    assert not tools["plot"].annotations.open_world_hint
    assert all(mode.value in json.dumps(tools["plot"].input_schema) for mode in Mode)


def test_fetch_plot_compare(tmp_path: Path, sample: str) -> None:
    root = tmp_path / "data"
    (fetched,) = call(root, ("fetch", {"source": "csv", "item": sample}))
    assert not fetched.is_error
    references = [fetched.structured_content["reference"]]
    plotted, compared = call(
        root,
        ("plot", {"references": references, "mode": "indexed"}),
        ("compare", {"references": references}),
    )
    assert Path(plotted.structured_content["path"]).is_file()
    assert compared.structured_content["pairs"][0]["correlation"] < 0


def test_errors_reach_the_agent(tmp_path: Path) -> None:
    bad, invalid = call(
        tmp_path,
        ("plot", {"references": ["csv/a-0123456789"]}),
        ("plot", {"references": []}),
    )
    assert bad.is_error and "Call fetch first" in bad.content[0].text
    assert invalid.is_error


def test_server_process_speaks_only_the_protocol(tmp_path: Path, sample: str) -> None:
    pytest.importorskip("mcp")
    from mcp import Client, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "termseries", "--no-config", "mcp", "--root", str(tmp_path / "d")],
        cwd=str(tmp_path),
    )

    async def session() -> Any:
        async with Client(stdio_client(server)) as client:
            return await client.call_tool("fetch", {"source": "csv", "item": sample})

    assert not asyncio.run(session()).is_error


def test_skill_reference_is_current() -> None:
    """Run ``python tools/skill_mcp_reference.py`` after changing a tool."""
    pytest.importorskip("mcp")
    script = ROOT / "tools/skill_mcp_reference.py"
    result = subprocess.run(
        [sys.executable, str(script), "--check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_skill_explains_every_mode() -> None:
    path = ROOT / "skills/termseries/references/chart-modes.md"
    text = path.read_text(encoding="utf-8")
    assert [mode.value for mode in Mode if f"`{mode.value}`" not in text] == []


def test_missing_extra() -> None:
    with patch("termseries.cli.commands.mcp.find_spec", return_value=None):
        result = runner.invoke(app, ["--no-config", "mcp"])
    assert result.exit_code == 2
    assert "termseries[mcp]" in result.output


def test_cli_does_not_import_the_sdk() -> None:
    code = "import sys, termseries.cli; sys.exit('mcp' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
