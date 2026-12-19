"""Register the CLI callback and commands in help display order."""

from __future__ import annotations

import typer

from termseries.cli.automation import AutomationGroup
from termseries.cli.commands.csv import csv_cmd
from termseries.cli.commands.hass import hass
from termseries.cli.commands.mcp import mcp_command
from termseries.cli.commands.obsidian import obsidian
from termseries.cli.commands.polymarket import polymarket
from termseries.cli.commands.show import show
from termseries.cli.commands.skills import app as skills_app
from termseries.cli.commands.utility import capabilities, config, demo_command, info
from termseries.cli.commands.yahoo import yahoo
from termseries.cli.options import main


def _example(command: str, args: str = "", *, options: str = "") -> str:
    """Keep global options before the command and source arguments after it."""
    parts = ("[bold cyan]termseries[/]", options, f"[green]{command}[/]", args)
    return " ".join(part for part in parts if part)


def _examples(*lines: str) -> str:
    # Typer folds single newlines within each epilog paragraph.
    return "\n\n".join(("[bold]Examples[/]", *lines))


app = typer.Typer(
    cls=AutomationGroup,
    rich_markup_mode="rich",
    help="Render time-series data as terminal plots. Run [bold]termseries config[/] "
    "to inspect defaults from .termseries.env or ~/.config/termseries/termseries.env.",
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=_examples(
        "[bold]Yahoo Finance[/]",
        _example("yahoo", "TSLA AAPL MSFT"),
        _example("yahoo", "--last 1mo TSLA AAPL", options="--mode indexed"),
        _example("yahoo", "--last 1y TSLA AAPL", options="--mode drawdown"),
        "\n\n[bold]Other data sources[/]",
        _example("polymarket", "will-bitcoin-reach-55k-in-december-2026"),
        _example("csv", "data.csv --last 30d"),
        _example("hass", "sensor.temperature --last 7d"),
        _example("obsidian", "~/vault/Daily:mood,weight --last 90d"),
    ),
)


app.callback()(main)
app.command(
    epilog=_examples(
        _example("yahoo", "TSLA"),
        _example("yahoo", "TSLA AAPL MSFT --last 1mo"),
        _example("yahoo", "--last 1y TSLA AAPL", options="--mode indexed"),
        _example("yahoo", "TSLA --interval 1d --last max"),
        _example("yahoo", "AAPL --extended-hours --last 2d --interval 5m"),
        _example("yahoo", "AAPL --time-axis trading --last 5d --interval 15m"),
        _example("yahoo", "--last 1y TSLA AAPL", options="--legend-loc upper-left"),
        _example("yahoo", "--last 1y BTC-USD ETH-USD", options="--right ETH-USD"),
    )
)(yahoo)
app.command(
    epilog=_examples(
        _example("polymarket", "will-bitcoin-reach-55k-in-december-2026"),
        _example("polymarket", "will-bitcoin-reach-55k-in-december-2026 --outcome no"),
        _example("polymarket", "will-bitcoin-reach-55k-in-december-2026 --last 30d"),
    )
)(polymarket)
app.command(
    name="csv",
    epilog=_examples(
        _example("csv", "data.csv"),
        _example("csv", "data.csv --last 30d --unit °C"),
        _example("csv", "heart.csv --last 1mo --resample 1m --aggregate mean"),
        _example("csv", "temp.csv humidity.csv --last 7d"),
        "\n\n[bold]All columns or selected columns[/]",
        _example("csv", "sensors.csv --last 7d"),
        _example("csv", "sensors.csv:temp,humidity --last 7d"),
    ),
)(csv_cmd)
app.command(
    epilog=_examples(
        _example("hass", "sensor.temperature"),
        _example("hass", "sensor.temperature sensor.humidity --last 30d"),
        _example("hass", "sensor.power --unit W", options="--mode absolute"),
        _example("hass", "sensor.temperature --last 6mo --statistics day"),
        _example(
            "hass", "sensor.temp --last 90d --statistics day --statistics-type max"
        ),
    )
)(hass)
app.command(
    name="obsidian",
    epilog=_examples(
        _example("obsidian", "~/vault/Daily:mood,weight"),
        _example("obsidian", "~/vault/Daily:mood --last 90d"),
        _example("obsidian", "~/vault/Daily:weight --unit kg --last 1y"),
    ),
)(obsidian)
app.command(
    epilog=_examples(
        _example("show", "chart.png"),
        _example("show", "chart.png", options="--pane rex"),
        _example("show", "chart.html"),
    )
)(show)
app.command(epilog=_examples(_example("info")))(info)
app.command(name="demo", epilog=_examples(_example("demo")))(demo_command)

app.command(
    epilog=_examples(_example("config"), _example("config", options="--no-config"))
)(config)
app.command(epilog=_examples(_example("capabilities", "--json")))(capabilities)

app.command(
    name="mcp",
    epilog=_examples(_example("mcp"), _example("mcp", "--root ~/charts")),
)(mcp_command)

app.add_typer(
    skills_app,
    name="skills",
    epilog=_examples(
        _example("skills", "list"), _example("skills", "install --dry-run")
    ),
)

pane_app = typer.Typer(help="Control floating charts.", no_args_is_help=True)


@pane_app.command("toggle")
def toggle(ctx: typer.Context) -> None:
    """Hide or restore the latest floating chart from this Rex block."""
    from termseries.terminal.panes import rex_chart

    try:
        typer.echo(rex_chart.toggle(ctx.obj))
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Could not toggle floating chart: {exc}", err=True)
        raise typer.Exit(1) from exc


app.add_typer(pane_app, name="pane", epilog=_examples(_example("pane", "toggle")))
