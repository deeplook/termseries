"""Compatibility alias: `termseries.yahoo` is now `termseries.sources.yahoo`."""

import sys

from termseries.sources import yahoo as _yahoo

sys.modules[__name__] = _yahoo
