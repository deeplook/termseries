"""Optional browser charts and portable HTML output."""

import webbrowser as webbrowser

from termseries.browser.figure import build_figure as build_figure
from termseries.browser.figure import require_plotly as require_plotly
from termseries.browser.html import _FILL_BACKGROUND as _FILL_BACKGROUND
from termseries.browser.html import _TICKS as _TICKS
from termseries.browser.html import _fill_style as _fill_style
from termseries.browser.html import output_html as output_html
from termseries.browser.html import render_html as render_html
