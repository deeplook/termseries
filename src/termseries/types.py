"""Shared type aliases and enums for termseries."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

TimeSeries = list[tuple[datetime, float]]


class Backend(str, Enum):
    matplotlib = "matplotlib"
    plotly = "plotly"


class DataFormat(str, Enum):
    """File formats for the values of a chart, instead of a picture."""

    csv = "csv"
    json = "json"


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


class TimeAxis(str, Enum):
    calendar = "calendar"
    trading = "trading"


class Market(str, Enum):
    """The trading calendar a CSV declares for ``--time-axis trading``."""

    us = "us"


class StatisticsPeriod(str, Enum):
    """How coarse Home Assistant's long-term statistics are drawn."""

    hour = "hour"
    day = "day"
    week = "week"
    month = "month"


class StatisticType(str, Enum):
    mean = "mean"
    min = "min"
    max = "max"
    state = "state"
    sum = "sum"


class Axes(str, Enum):
    """Whether series in two units may share a chart on two y-axes."""

    auto = "auto"
    single = "single"


class LegendLoc(str, Enum):
    """Where a legend goes: the spot covering least data, or a fixed place."""

    auto = "auto"
    below = "below"
    top = "top"
    middle = "middle"
    bottom = "bottom"
    upper_left = "upper-left"
    upper_right = "upper-right"
    center_left = "center-left"
    center_right = "center-right"
    lower_left = "lower-left"
    lower_right = "lower-right"


class LineStyle(str, Enum):
    linear = "linear"
    step_pre = "step-pre"
    step_post = "step-post"
    step_mid = "step-mid"
