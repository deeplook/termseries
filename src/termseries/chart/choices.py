"""Mode choices of the interactive UIs and their interpretation."""

from __future__ import annotations

from termseries.chart.transforms import baseline_date
from termseries.types import Mode


def mode_choices(baseline: str) -> dict[str, str]:
    """Selectable mode identifiers and labels shared by both interactive UIs."""
    choices = {}
    for mode in Mode:
        if mode == Mode.indexed:
            choices["indexed"] = "Indexed (start)"
            choices["indexed-end"] = "Indexed (end)"
            if baseline_date(baseline):
                choices[f"indexed-{baseline}"] = f"Indexed ({baseline})"
        else:
            choices[mode.value] = mode.value.title()
    return choices


def mode_choice(mode: str, baseline: str) -> str:
    if mode == "indexed" and baseline != "start":
        return f"indexed-{baseline}"
    return mode


def split_mode_choice(choice: str) -> tuple[str, str]:
    if choice.startswith("indexed-"):
        baseline = choice.removeprefix("indexed-")
        baseline_date(baseline)
        return "indexed", baseline
    return choice, "start"
