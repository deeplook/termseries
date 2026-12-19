"""Non-interactive validation, output receipts and machine-readable errors."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from contextlib import redirect_stderr
from enum import Enum
from io import StringIO
from pathlib import Path
from typing import Any

import typer
from typer.core import TyperGroup

from termseries.cli.config import CliConfig
from termseries.cli.reports import emit_json


class ErrorFormat(str, Enum):
    text = "text"
    json = "json"


def _json_requested(args: Sequence[str]) -> bool:
    # Parse errors can occur before Typer invokes the global callback.
    selected = "text"
    for index, arg in enumerate(args):
        if arg == "--":
            break
        if arg == "--error-format" and index + 1 < len(args):
            selected = args[index + 1]
        elif arg.startswith("--error-format="):
            selected = arg.partition("=")[2]
    return selected == "json"


class AutomationGroup(TyperGroup):
    """Use Typer's normal parser and exit codes for both error formats."""

    def main(
        self,
        args: Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: Any,
    ) -> Any:
        options = dict(
            args=args,
            prog_name=prog_name,
            complete_var=complete_var,
            windows_expand_args=windows_expand_args,
            **extra,
        )
        if not _json_requested(sys.argv[1:] if args is None else args):
            return super().main(standalone_mode=standalone_mode, **options)
        # Keep diagnostics such as config warnings out of a failed JSON response.
        diagnostics = StringIO()
        try:
            with redirect_stderr(diagnostics):
                result = super().main(standalone_mode=False, **options)
        except (RuntimeError, ValueError, OSError) as exc:
            code, message = 1, str(exc)
        except Exception as exc:
            # Typer ships both standalone and vendored Click versions. Use
            # their shared error interface without importing private modules.
            format_message = getattr(exc, "format_message", None)
            exit_code = getattr(exc, "exit_code", None)
            if not callable(format_message) or not isinstance(exit_code, int):
                raise
            code, message = exit_code, format_message()
        else:
            sys.stderr.write(diagnostics.getvalue())
            if standalone_mode:
                raise SystemExit(result or 0)
            return result
        typer.echo(
            json.dumps(
                {
                    "schema_version": 1,
                    "status": "error",
                    "error": {
                        "kind": "usage" if code == 2 else "runtime",
                        "message": message,
                        "exit_code": code,
                    },
                }
            ),
            err=True,
        )
        if standalone_mode:
            raise SystemExit(code)
        return code


def _same_path(left: Path, right: Path) -> bool:
    return left.resolve() == right.resolve() or (
        left.exists() and right.exists() and left.samefile(right)
    )


def check_paths(opts: CliConfig, source: str, items: list[str]) -> None:
    """Check local paths before fetching data or writing any artifacts."""
    from termseries.sources.csv import _parse_csv_arg, _sniff_header_columns
    from termseries.sources.obsidian import _parse_obsidian_arg

    if opts.style is not None and not opts.style.is_file():
        raise typer.BadParameter(f"Style file not found: {opts.style}")
    destinations = []
    if opts.output not in ("auto", "-", "inline", "pane"):
        destinations.append(Path(opts.output))
    if opts.automation.metadata is not None:
        destinations.append(opts.automation.metadata)
    seen: list[Path] = []
    for path in destinations:
        if path.is_dir() or not path.parent.is_dir():
            raise typer.BadParameter(f"Invalid output path: {path}")
        if any(_same_path(path, other) for other in seen):
            raise typer.BadParameter("--metadata and --output must be different files.")
        seen.append(path.resolve())
    if source == "csv":
        for raw in items:
            name, columns = _parse_csv_arg(raw)
            if any(_same_path(Path(name), other) for other in seen):
                raise typer.BadParameter(f"Output would overwrite CSV input: {name}")
            if opts.automation.dry_run:
                header = _sniff_header_columns(name)
                for column in columns or []:
                    if not header or column not in header[1:]:
                        raise typer.BadParameter(f"Unknown CSV column: {column}")
    if source == "obsidian" and opts.automation.dry_run:
        for raw in items:
            folder, _ = _parse_obsidian_arg(raw)
            if not Path(folder).is_dir():
                raise typer.BadParameter(f"Directory not found: {folder}")


def preview(opts: CliConfig, source: str, items: list[str], period: str) -> None:
    extra: dict[str, Any] = {}
    if opts.chart.baseline != "start":
        extra["baseline"] = opts.chart.baseline
    if opts.data_format is not None:
        extra["format"] = opts.data_format.value
    if opts.output == "pane":
        placement: dict[str, Any] = {"host": opts.pane.host, "new": opts.pane.new}
        if opts.pane.floating:
            placement["floating"] = True
        else:
            placement.update(split=opts.pane.split, size=opts.pane.percent)
        extra["pane"] = placement
    if opts.watch:
        extra["watch"] = True
    emit_json(
        status="dry-run",
        source=source,
        items=items,
        period=period,
        backend=None if opts.data_format else opts.backend.value,
        mode=opts.chart.mode.value,
        output=opts.output,
        interactive=opts.interactive,
        serve=opts.browser.serve,
        metadata=str(opts.automation.metadata) if opts.automation.metadata else None,
        **extra,
    )


def write_metadata(
    opts: CliConfig,
    output: str,
    series: list[str],
    period: str,
    pixels: tuple[int, int] | None,
    warnings: list[str],
    *,
    page: str | None = None,
) -> None:
    path = opts.automation.metadata
    if path is None:
        return
    if output not in ("inline", "pane", "-") and _same_path(path, Path(output)):
        raise RuntimeError("Metadata path collides with the generated chart.")
    payload = {
        "schema_version": 1,
        "status": "success",
        "backend": None if opts.data_format else opts.backend.value,
        "mode": opts.chart.mode.value,
        "output": output,
        "period": period,
        "width": pixels[0] if pixels else None,
        "height": pixels[1] if pixels else None,
        "series": series,
        "warnings": warnings,
    }
    if opts.chart.baseline != "start":
        payload["baseline"] = opts.chart.baseline
    if opts.data_format is not None:
        payload["format"] = opts.data_format.value
    if page is not None:
        payload["html"] = page
    path.write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
