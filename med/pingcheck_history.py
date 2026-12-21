"""Ping Check MED: the last 50 test results, kept in a small JSON file."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

KEEP = 50


def _clean(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        return []
    out = []
    for e in raw:
        if isinstance(e, dict) and isinstance(e.get("level"), str) and isinstance(e.get("text"), str) \
                and isinstance(e.get("when"), str):
            out.append({"level": e["level"][:10], "text": e["text"][:600], "when": e["when"][:32]})
    return out[-KEEP:]


class History:
    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            raw = []
        self._items = _clean(raw)

    def add(self, level: str, text: str, when: datetime) -> None:
        self._items = _clean(self._items + [{"level": str(level), "text": str(text),
                                              "when": when.isoformat(timespec="minutes")}])
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(self._items, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass            # losing the history file must never stop a test

    def items(self) -> list[dict]:
        return [dict(e) for e in self._items]
