"""Shared type aliases and enums for termseries."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

TimeSeries = list[tuple[datetime, float]]


class Backend(str, Enum):
    matplotlib = "matplotlib"
    plotly = "plotly"


class Mode(str, Enum):
    absolute = "absolute"
    indexed = "indexed"
    log = "log"
    drawdown = "drawdown"
    returns = "returns"
    relative = "relative"
    cumulative = "cumulative"
    delta = "delta"
    seasonal = "seasonal"
    ridge = "ridge"
    aligned = "aligned"
    rank = "rank"


class ColorCycle(str, Enum):
    tab10 = "tab10"
    Set1 = "Set1"
    Set2 = "Set2"
    Dark2 = "Dark2"
    Accent = "Accent"
    Pastel1 = "Pastel1"
    tab20 = "tab20"


class YahooInterval(str, Enum):
    auto = "auto"
    m1 = "1m"
    m5 = "5m"
    m15 = "15m"
    m30 = "30m"
    m60 = "60m"
    m90 = "90m"
    d1 = "1d"


class TimeAxis(str, Enum):
    calendar = "calendar"
    trading = "trading"


class Market(str, Enum):
    """The trading calendar a CSV declares for ``--time-axis trading``."""

    us = "us"


class PolymarketInterval(str, Enum):
    auto = "auto"
    max = "max"
    all = "all"
    m1 = "1m"
    h1 = "1h"
    h6 = "6h"
    d1 = "1d"
    w1 = "1w"


class LineStyle(str, Enum):
    linear = "linear"
    step_pre = "step-pre"
    step_post = "step-post"
    step_mid = "step-mid"
