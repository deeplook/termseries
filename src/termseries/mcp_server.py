"""The MCP server: three typed tools on top of :mod:`termseries.service`."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from termseries.service.comparing import CompareResult
from termseries.service.comparing import compare as compare_series
from termseries.service.fetching import FetchResult
from termseries.service.fetching import fetch as fetch_series
from termseries.service.plotting import PlotResult
from termseries.service.plotting import plot as plot_series
from termseries.service.store import Store
from termseries.types import Mode

INSTRUCTIONS = """\
Time series from Yahoo Finance, Polymarket, Home Assistant, CSV files and \
Obsidian daily notes. Call fetch once per item. It returns a reference. Pass \
references to plot for a PNG chart and to compare for numbers. plot and compare \
use the stored observations and never fetch. The same arguments always give the \
same reference and chart path."""

Source = Literal["yahoo", "polymarket", "csv", "hass", "obsidian"]
References = Annotated[
    list[str], Field(min_length=1, description="References returned by fetch.")
]
Names = Annotated[
    list[str] | None,
    Field(description="Only these series, by exact name. Default: all."),
]


@contextmanager
def _tool_errors() -> Iterator[None]:
    """Show expected failures to the agent. Anything else is a bug."""
    try:
        yield
    except (ValueError, RuntimeError, OSError) as exc:
        raise ToolError(str(exc)) from exc


def build_server(root: Path) -> MCPServer:
    """Create a server that keeps series and charts in *root*."""
    store = Store(root)
    server = MCPServer("termseries", instructions=INSTRUCTIONS)

    @server.tool(
        title="Fetch a time series",
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=False, open_world_hint=True
        ),
    )
    def fetch(
        source: Annotated[Source, Field(description="Where the data comes from.")],
        item: Annotated[
            str,
            Field(
                description="One ticker (TSLA), Polymarket slug, CSV path with "
                "optional columns (data.csv:temp,humidity), Home Assistant entity "
                "(sensor.temperature, * allowed) or notes folder with fields "
                "(~/vault/Daily:mood)."
            ),
        ],
        last: Annotated[
            str | None,
            Field(
                description="Period up to now: 5d, 2w, 3mo, 1y, ytd or max. Default "
                "7d, or max for csv and obsidian."
            ),
        ] = None,
        first: Annotated[
            str | None,
            Field(description="Period from the first observation, instead of last."),
        ] = None,
        from_date: Annotated[
            str | None,
            Field(description="Start as ISO date or time, instead of last."),
        ] = None,
        to_date: Annotated[
            str | None, Field(description="Inclusive end as ISO date or time.")
        ] = None,
        tz: Annotated[
            str, Field(description="UTC, local or an IANA time zone.")
        ] = "UTC",
        interval: Annotated[
            str | None,
            Field(description="Sampling for yahoo (5m, 60m, 1d) or polymarket."),
        ] = None,
        outcome: Annotated[
            str | None, Field(description="Polymarket outcome. Default: yes.")
        ] = None,
        refresh: Annotated[
            bool, Field(description="Fetch again even if a recent copy is stored.")
        ] = False,
        max_points: Annotated[
            int,
            Field(
                ge=0,
                le=10000,
                description="Most observations to return per series. All of them are "
                "stored. 0 returns statistics only.",
            ),
        ] = 500,
    ) -> FetchResult:
        """Fetch one item and store it. Returns its reference and observations."""
        with _tool_errors():
            return fetch_series(
                store,
                source,
                item,
                last=last,
                first=first,
                from_date=from_date,
                to_date=to_date,
                tz=tz,
                interval=interval,
                outcome=outcome,
                refresh=refresh,
                max_points=max_points,
            )

    @server.tool(
        title="Draw a chart",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    def plot(
        references: References,
        mode: Annotated[
            Mode,
            Field(
                description="absolute values, indexed to 100, log scale, drawdown from "
                "the peak, returns in percent, relative (two series), cumulative sum, "
                "delta per step, seasonal or ridge by cycle, aligned on events, rank."
            ),
        ] = Mode.absolute,
        series: Names = None,
        width: Annotated[int, Field(ge=100, le=4000, description="Pixels.")] = 1200,
        height: Annotated[int, Field(ge=100, le=4000, description="Pixels.")] = 400,
        theme: Annotated[
            Literal["light", "dark"], Field(description="Chart background.")
        ] = "light",
        title: Annotated[str | None, Field(description="Replaces the title.")] = None,
        right: Annotated[
            list[str] | None,
            Field(
                description="Series for a second y-axis. Series in exactly two units "
                "are split without it."
            ),
        ] = None,
        right_unit: Annotated[
            str | None, Field(description="Label of the second y-axis.")
        ] = None,
        baseline: Annotated[
            str | None,
            Field(description="For indexed: start, end or a date (YYYY-MM-DD)."),
        ] = None,
        cycle: Annotated[
            str | None,
            Field(description="For seasonal and ridge: year, quarter or 4w, 90d."),
        ] = None,
        align: Annotated[
            dict[str, str] | None,
            Field(description="For aligned: the ISO time of each series' event."),
        ] = None,
        aligned_values: Annotated[
            Literal["raw", "indexed"] | None, Field(description="For aligned.")
        ] = None,
        ridge_values: Annotated[
            Literal["raw", "returns", "delta"] | None, Field(description="For ridge.")
        ] = None,
        ridge_layout: Annotated[
            Literal["stacked", "overlay"] | None, Field(description="For ridge.")
        ] = None,
        rank_one: Annotated[
            Literal["top", "bottom"] | None,
            Field(description="For rank: where first place is."),
        ] = None,
        rank_ties: Annotated[
            Literal["dashed", "curved"] | None, Field(description="For rank.")
        ] = None,
    ) -> PlotResult:
        """Draw stored series as a PNG. Returns its path and a short summary."""
        with _tool_errors():
            return plot_series(
                store,
                references,
                series=series,
                mode=mode.value,
                width=width,
                height=height,
                theme=theme,
                title=title,
                right=right,
                right_unit=right_unit,
                baseline=baseline,
                cycle=cycle,
                align=align,
                aligned_values=aligned_values,
                ridge_values=ridge_values,
                ridge_layout=ridge_layout,
                rank_one=rank_one,
                rank_ties=rank_ties,
            )

    @server.tool(
        title="Compare series",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def compare(
        references: References,
        series: Names = None,
        resample: Annotated[
            str | None,
            Field(
                description="Bucket width such as 1h or 1d. Default: the coarsest "
                "typical spacing among the series."
            ),
        ] = None,
    ) -> CompareResult:
        """Compare every pair of 2 to 10 stored series on their shared dates.

        Returns correlation, ratio (first/second) and spread (first - second).
        Trends alone can correlate, so check correlation_of_changes as well.
        """
        with _tool_errors():
            return compare_series(store, references, series=series, resample=resample)

    return server
