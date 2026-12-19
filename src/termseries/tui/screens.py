"""Help and date-range dialogs."""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Input, Static

_HELP_TEXT = """\
[bold]termseries — interactive mode[/bold]

[bold cyan]Controls[/bold cyan]
  [bold]Tab[/bold]             Move focus between controls
  [bold]←  →[/bold]            Move focus between controls
  [bold]↑  ↓[/bold]            Navigate dropdown options
  [bold]Enter[/bold]           Select current option

[bold cyan]Chart[/bold cyan]
  [bold]Ctrl + y[/bold]        Copy current plot to clipboard
  [bold]Ctrl + r[/bold]        Toggle auto-reload or watch

[bold cyan]Help & Quit[/bold cyan]
  [bold]?  Ctrl + h[/bold]     Show this help screen
  [bold]Escape[/bold]          Quit
  [bold]Ctrl + d[/bold]        Quit
  [bold]Ctrl + c[/bold]        Quit (press twice to confirm)

[dim]Press any key to close[/dim]\
"""


class HelpScreen(ModalScreen[None]):
    CSS = """
    HelpScreen {
        align: center middle;
    }
    #help-panel {
        background: $surface;
        border: round $primary;
        padding: 1 3;
        width: auto;
        height: auto;
    }
    """

    def compose(self) -> ComposeResult:
        yield Static(_HELP_TEXT, id="help-panel")

    def on_key(self, event: events.Key) -> None:
        event.stop()
        self.dismiss()


class FromToScreen(ModalScreen[tuple[str, str] | None]):
    """Modal dialog collecting a --from/--to date range.

    Dismisses with a ``(from_value, to_value)`` tuple on submit (either
    value may be an empty string, meaning "unbounded"/"now"), or ``None``
    if cancelled with Escape.
    """

    CSS = """
    FromToScreen {
        align: center middle;
    }
    #from-to-panel {
        background: $surface;
        border: round $primary;
        padding: 1 3;
        width: auto;
        height: auto;
    }
    #from-to-panel Input {
        width: 30;
        margin-bottom: 1;
    }
    """

    def compose(self) -> ComposeResult:
        from textual.containers import Vertical

        with Vertical(id="from-to-panel"):
            yield Static(
                "[bold]From / To[/bold]  "
                "[dim](YYYY-MM-DD, partial dates zero-fill; "
                "e.g. 2024-05 or 2024)[/dim]"
            )
            yield Input(placeholder="From (blank = earliest)", id="from-input")
            yield Input(placeholder="To (blank = now)", id="to-input")

    AUTO_FOCUS = "#from-input"

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if event.input.id == "from-input":
            self.query_one("#to-input", Input).focus()
        else:
            self._submit()

    def _submit(self) -> None:
        from_value = self.query_one("#from-input", Input).value.strip()
        to_value = self.query_one("#to-input", Input).value.strip()
        self.dismiss((from_value, to_value))

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            event.stop()
            event.prevent_default()
            self.dismiss(None)
