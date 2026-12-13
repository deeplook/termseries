"""Register the CLI callback and commands in help display order."""

from __future__ import annotations

import typer

from termseries.cli.commands.csv import csv_cmd
from termseries.cli.commands.hass import hass
from termseries.cli.commands.obsidian import obsidian
from termseries.cli.commands.polymarket import polymarket
from termseries.cli.commands.utility import demo, info
from termseries.cli.commands.yahoo import yahoo
from termseries.cli.options import main

app = typer.Typer(
    help="Render time-series data as terminal plots.",
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=(
        "Examples:\n\n"
        "  termseries yahoo TSLA AAPL MSFT\n\n"
        "  termseries --mode indexed yahoo --last 1mo TSLA AAPL\n\n"
        "  termseries --mode drawdown yahoo --last 1y TSLA AAPL\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026\n\n"
        "  termseries csv data.csv --last 30d\n\n"
        "  termseries hass sensor.temperature --last 7d\n\n"
        "  termseries obsidian ~/vault/Daily:mood,weight --last 90d\n"
    ),
)


app.callback()(main)
app.command(
    epilog=(
        "Examples:\n\n"
        "  termseries yahoo TSLA\n\n"
        "  termseries yahoo TSLA AAPL MSFT --last 1mo\n\n"
        "  termseries --mode indexed yahoo --last 1y TSLA AAPL\n\n"
        "  termseries yahoo TSLA --interval 1d --last max\n"
    )
)(yahoo)
app.command(
    epilog=(
        "Examples:\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026 --outcome no\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026 --last 30d\n"
    )
)(polymarket)
app.command(
    name="csv",
    epilog=(
        "Examples:\n\n"
        "  termseries csv data.csv\n\n"
        "  termseries csv data.csv --last 30d --unit °C\n\n"
        "  termseries csv heart.csv --last 1mo --resample 1m --aggregate mean\n\n"
        "  termseries csv temp.csv humidity.csv --last 7d\n\n"
        "  termseries csv sensors.csv --last 7d  (plots every column)\n\n"
        "  termseries csv sensors.csv:temp,humidity --last 7d\n"
    ),
)(csv_cmd)
app.command(
    epilog=(
        "Examples:\n\n"
        "  termseries hass sensor.temperature\n\n"
        "  termseries hass sensor.temperature sensor.humidity --last 30d\n\n"
        "  termseries --mode absolute hass sensor.power --unit W\n"
    )
)(hass)
app.command(
    name="obsidian",
    epilog=(
        "Examples:\n\n"
        "  termseries obsidian ~/vault/Daily:mood,weight\n\n"
        "  termseries obsidian ~/vault/Daily:mood --last 90d\n\n"
        "  termseries obsidian ~/vault/Daily:weight --unit kg --last 1y\n"
    ),
)(obsidian)
app.command()(info)
app.command()(demo)
