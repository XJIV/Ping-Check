"""Pure text helpers for the terminal look. No Qt here."""
from __future__ import annotations

FULL = "\u2588"
EMPTY = "\u2591"


def block_bar(value: float, vmax: float, cells: int = 10) -> str:
    if vmax <= 0:
        filled = 0
    else:
        filled = int(value / vmax * cells + 0.5)
    filled = max(0, min(cells, filled))
    return "[" + FULL * filled + EMPTY * (cells - filled) + "]"


def dotted(key: str, value: str, width: int) -> str:
    """'KEY ..... VALUE', always width + 1 characters with at least 3 dots."""
    total = width + 1
    room = total - 5  # two spaces and three dots
    if len(value) > max(room - 1, 0):
        value = value[: max(room - 1, 0)]
    key = key[: max(room - len(value), 0)]
    dots = total - len(key) - len(value) - 2
    return f"{key} {'.' * dots} {value}"


def text_graph(values: list[float | None], rows: int, vmax: float) -> list[str]:
    """Column graph, top row first, then an axis line. None columns stay blank."""
    heights: list[int | None] = []
    for v in values:
        if v is None:
            heights.append(None)
        elif vmax <= 0:
            heights.append(0)
        else:
            heights.append(max(0, min(rows, int(v / vmax * rows + 0.5))))
    lines = []
    for r in range(rows, 0, -1):
        lines.append("".join(FULL if h is not None and h >= r else " " for h in heights))
    lines.append("\u2500" * len(values))
    return lines


def spike_marks(values: list[float | None], limit: float) -> str:
    out = []
    for v in values:
        if v is None:
            out.append("x")
        elif v > limit:
            out.append("^")
        else:
            out.append(" ")
    return "".join(out)
