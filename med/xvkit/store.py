"""Settings file: atomic JSON that always passes through the app's clean()."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Callable


class SettingsStore:
    def __init__(self, path: Path, clean: Callable[[object], dict]):
        self.path = Path(path)
        self._clean = clean
        self._data: dict | None = None
        self._pending: dict | None = None
        self._timer = None
        from PySide6.QtCore import QCoreApplication

        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.flush)

    def _safe_clean(self, raw: object) -> dict:
        try:
            return self._clean(raw)
        except Exception:
            return self._clean({})

    def _read(self, path: Path) -> dict:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            return self._safe_clean({})
        return self._safe_clean(raw if isinstance(raw, dict) else {})

    def load(self) -> dict:
        self._data = self._read(self.path)
        return dict(self._data)

    def _write(self, path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)

    def save(self, data: dict) -> None:
        clean = self._safe_clean(data)
        self._data = clean
        self._write(self.path, clean)

    def save_soon(self, data: dict, ms: int = 500) -> None:
        """Debounced save: the last call within `ms` wins."""
        from PySide6.QtCore import QTimer

        self._pending = copy.deepcopy(data)
        if self._timer is None:
            self._timer = QTimer()
            self._timer.setSingleShot(True)
            self._timer.timeout.connect(self.flush)
        self._timer.start(ms)

    def flush(self) -> None:
        if self._pending is not None:
            data, self._pending = self._pending, None
            if self._timer is not None:
                self._timer.stop()
            try:
                self.save(data)
            except OSError:
                pass

    def export_to(self, path: Path) -> None:
        if self._pending is not None:
            data = self._pending
        else:
            data = self._data if self._data is not None else self.load()
        self._write(Path(path), self._safe_clean(data))

    def import_from(self, path: Path) -> dict:
        data = self._read(Path(path))
        self._pending = None  # a waiting save_soon must not overwrite what was just imported
        if self._timer is not None:
            self._timer.stop()
        self.save(data)
        return dict(data)
