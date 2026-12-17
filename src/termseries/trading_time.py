"""Compatibility alias: `termseries.trading_time` is `termseries.timeseries.trading`."""

import sys

from termseries.timeseries import trading as _trading

sys.modules[__name__] = _trading
