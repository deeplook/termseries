"""Shorter series labels for legends."""

from __future__ import annotations

from collections.abc import Sequence
from os.path import commonprefix

_SEPARATORS = ".:/_- "


def strip_common_prefix(names: Sequence[str]) -> tuple[dict[str, str], str]:
    """Drop the prefix shared by all *names*, cutting only after a separator.

    Returns the shortened label of every name and the prefix that was removed
    (empty if nothing was). A prefix is kept when removing it would leave an
    empty label or make two labels equal.
    """
    unchanged = {name: name for name in names}
    if len(set(names)) < 2:
        return unchanged, ""
    prefix = commonprefix(list(names))
    # Cut after the last separator of the prefix; if that leaves bare numbers or
    # clashing labels, try an earlier one.
    for cut in sorted(
        {i + 1 for i, char in enumerate(prefix) if char in _SEPARATORS}, reverse=True
    ):
        labels = {name: name[cut:] for name in names}
        values = list(labels.values())
        if (
            all(value.strip() for value in values)
            and len(set(values)) == len(values)
            and not all(value.isdigit() for value in values)
        ):
            return labels, prefix[:cut]
    return unchanged, ""
