"""Compatibility exports for the original termseries.cli module.

Commands look up source and rendering hooks here at invocation time so callers
can still substitute them without rebuilding the Typer application."""

import subprocess as subprocess

from termseries.chart.modes.seasonal import parse_cycle as parse_cycle
from termseries.chart.modes.seasonal import prepare_seasonal as prepare_seasonal
from termseries.cli.app import app as app
from termseries.cli.commands.csv import csv_cmd as csv_cmd
from termseries.cli.commands.hass import hass as hass
from termseries.cli.commands.obsidian import obsidian as obsidian
from termseries.cli.commands.polymarket import polymarket as polymarket
from termseries.cli.commands.utility import demo as demo
from termseries.cli.commands.utility import info as info
from termseries.cli.commands.yahoo import yahoo as yahoo
from termseries.cli.diagnostics import _debug_echo as _debug_echo
from termseries.cli.options import _version_callback as _version_callback
from termseries.cli.options import main as main
from termseries.cli.pipeline import _run_source as _run_source
from termseries.cli.preferences import _load_config as _load_config
from termseries.cli.validation import _VALID_PROTOCOLS as _VALID_PROTOCOLS
from termseries.cli.validation import _VALID_THEMES as _VALID_THEMES
from termseries.cli.validation import _parse_ratio as _parse_ratio
from termseries.cli.validation import _parse_reload as _parse_reload
from termseries.cli.validation import _parse_time_bound as _parse_time_bound
from termseries.cli.validation import _resolve_pixel_size as _resolve_pixel_size
from termseries.cli.validation import _resolve_time_range as _resolve_time_range
from termseries.cli.validation import _validate_cycle as _validate_cycle
from termseries.cli.validation import _validate_first as _validate_first
from termseries.cli.validation import _validate_gaps as _validate_gaps
from termseries.cli.validation import _validate_output as _validate_output
from termseries.cli.validation import _validate_period as _validate_period
from termseries.cli.validation import _validate_protocol as _validate_protocol
from termseries.cli.validation import _validate_resample as _validate_resample
from termseries.cli.validation import _validate_theme as _validate_theme
from termseries.cli.validation import _validate_tz as _validate_tz
from termseries.render import _render_png as _render_png
from termseries.render.output import _output_png as _output_png
from termseries.sources.csv import fetch_csv_series as fetch_csv_series
from termseries.sources.hass import _detect_unit as _detect_unit
from termseries.sources.hass import expand_entities as expand_entities
from termseries.sources.hass import fetch_hass_series as fetch_hass_series
from termseries.sources.hass import (
    fetch_hass_statistics as fetch_hass_statistics,
)
from termseries.sources.hass import hass_series_units as hass_series_units
from termseries.sources.obsidian import fetch_obsidian_series as fetch_obsidian_series
from termseries.sources.polymarket import PolymarketInterval as PolymarketInterval
from termseries.sources.polymarket import (
    fetch_polymarket_series as fetch_polymarket_series,
)
from termseries.sources.polymarket import (
    polymarket_auto_interval as polymarket_auto_interval,
)
from termseries.sources.polymarket import (
    polymarket_covering_range as polymarket_covering_range,
)
from termseries.sources.yahoo import YahooInterval as YahooInterval
from termseries.sources.yahoo import fetch_yahoo_series as fetch_yahoo_series
from termseries.sources.yahoo import yahoo_auto_interval as yahoo_auto_interval
from termseries.terminal.detect import (
    supports_iterm2_inline_images as supports_iterm2_inline_images,
)
from termseries.terminal.detect import (
    supports_kitty_graphics as supports_kitty_graphics,
)
from termseries.terminal.detect import supports_sixel as supports_sixel
from termseries.terminal.environment import _is_docker as _is_docker
from termseries.terminal.environment import _is_iterm2 as _is_iterm2
from termseries.terminal.environment import _is_kitty as _is_kitty
from termseries.terminal.environment import _is_sixel_terminal as _is_sixel_terminal
from termseries.terminal.environment import _is_ssh_session as _is_ssh_session
from termseries.terminal.geometry import _terminal_pixel_width as _terminal_pixel_width
from termseries.timeseries.periods import TUI_PERIOD_CHOICES as TUI_PERIOD_CHOICES
from termseries.timeseries.periods import parse_period as parse_period
from termseries.timeseries.periods import parse_time_bound as parse_time_bound
from termseries.timeseries.periods import resolve_tz as resolve_tz
from termseries.timeseries.periods import xlim_now as xlim_now
from termseries.timeseries.resampling import resample_series as resample_series
from termseries.timeseries.windows import fetch_window as fetch_window
from termseries.timeseries.windows import filtered_data as filtered_data
from termseries.tui import _run_interactive as _run_interactive
from termseries.types import Backend as Backend
from termseries.types import ColorCycle as ColorCycle
from termseries.types import LineStyle as LineStyle
from termseries.types import Mode as Mode
from termseries.types import TimeSeries as TimeSeries
