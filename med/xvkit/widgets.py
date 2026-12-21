"""Terminal-look widgets. Styling lives in theme.build_qss(); palettes mirror it for code that reads them."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QAbstractButton, QAbstractSlider, QAbstractSpinBox, QApplication,
                               QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QPlainTextEdit, QPushButton, QScrollBar, QSizePolicy,
                               QTextEdit, QVBoxLayout, QWidget)

from . import platform as _platform
from .theme import PHOSPHOR, THEMES, Theme, build_qss, load_fonts

# Colours of the theme that is active right now (updated by set_active_theme).
TAB_BG = PHOSPHOR.text
RED = PHOSPHOR.red
_active: Theme = PHOSPHOR


def set_active_theme(theme: Theme) -> None:
    global TAB_BG, RED, _active
    _active = theme
    TAB_BG = theme.text
    RED = theme.red


def _repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def _set_color(w: QWidget, role: QPalette.ColorRole, colour: str) -> None:
    p = w.palette()
    p.setColor(role, QColor(colour))
    w.setPalette(p)


class StatusLine(QLabel):
    """One line of status text; alert=True turns it red."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__("", parent)
        self.setProperty("status", True)
        self.setToolTip("Status messages show here. Red means something needs attention.")
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

    def show(self, text: str | None = None, alert: bool = False) -> None:  # type: ignore[override]
        if text is None:  # plain QWidget.show()
            super().show()
            return
        self.setText(text)
        self.setProperty("alert", bool(alert))
        _repolish(self)
        _set_color(self, QPalette.WindowText, _active.red if alert else _active.text)


class MenuTabs(QFrame):
    """Row of tabs; the selected one is drawn inverted."""

    changed = Signal(int)

    def __init__(self, labels: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("tabs", True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._tabs: list[QPushButton] = []
        self._current = -1
        for i, text in enumerate(labels):
            b = QPushButton(text)
            b.setProperty("tab", True)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setToolTip(f"Open the {text.title()} tab.")
            b.setAccessibleName(text)
            b.clicked.connect(lambda _c=False, n=i: self.select(n))
            self._group.addButton(b, i)
            lay.addWidget(b)
            self._tabs.append(b)
        if self._tabs:
            self._apply(0)

    def tab(self, i: int) -> QPushButton:
        return self._tabs[i]

    def current(self) -> int:
        return self._current

    def select(self, i: int) -> None:
        if not 0 <= i < len(self._tabs) or i == self._current:
            if 0 <= i < len(self._tabs):
                self._tabs[i].setChecked(True)
            return
        self._apply(i)
        self.changed.emit(i)

    def _apply(self, i: int) -> None:
        self._current = i
        self._tabs[i].setChecked(True)
        self.refresh_theme()

    def refresh_theme(self) -> None:
        for n, b in enumerate(self._tabs):
            on = n == self._current
            _repolish(b)  # let the style sheet settle first, then mirror it in the palette
            _set_color(b, QPalette.Button, _active.text if on else _active.bg)
            _set_color(b, QPalette.ButtonText, _active.bg if on else _active.text)


class _Dots(QLabel):
    """A long run of dots that is clipped to whatever room the row has."""

    def __init__(self):
        super().__init__("." * 240)
        self.setProperty("dim", True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def minimumSizeHint(self) -> QSize:
        return QSize(8, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:
        return QSize(60, super().sizeHint().height())


class DotRow(QWidget):
    """KEY ........ < VALUE >  (buttons only when callbacks are given)."""

    def __init__(self, key: str, on_dec: Callable | None = None, on_inc: Callable | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)
        self.key_label = QLabel(key)
        self.key_label.setMinimumWidth(150)
        lay.addWidget(self.key_label)
        lay.addWidget(_Dots(), 1)
        self.value_label = QLabel("")
        self.value_label.setMinimumWidth(150)
        self.value_label.setAlignment(Qt.AlignCenter)
        self.dec_button = self.inc_button = None
        if on_dec is not None:
            self.dec_button = self._step("<", f"Decrease {key.title()}", on_dec)
            lay.addWidget(self.dec_button)
        else:
            lay.addSpacing(28)  # keep the dots and values aligned across rows
        lay.addWidget(self.value_label)
        if on_inc is not None:
            self.inc_button = self._step(">", f"Increase {key.title()}", on_inc)
            lay.addWidget(self.inc_button)
        else:
            lay.addSpacing(28)
        self.setToolTip(f"{key.title()}.")
        self.value_label.setToolTip(f"Current value of {key.title()}.")
        self.key_label.setToolTip(f"{key.title()}.")
        self._alert = False
        self.refresh_theme()

    def _step(self, glyph: str, name: str, fn: Callable) -> QPushButton:
        b = QPushButton(glyph)
        b.setProperty("step", True)
        b.setMinimumSize(28, 26)
        b.setAccessibleName(name)
        b.setToolTip(name + ".")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _c=False: fn())
        return b

    def set_value(self, text: str, alert: bool = False) -> None:
        self.value_label.setText(text)
        self._alert = bool(alert)
        self.refresh_theme()

    def refresh_theme(self) -> None:
        self.value_label.setProperty("alert", self._alert)
        _repolish(self.value_label)
        _set_color(self.value_label, QPalette.WindowText, _active.red if self._alert else _active.text)


class BootLog(QWidget):
    """Dim boot-style lines such as 'XV> LOADING CROSSHAIR ..... [ OK ]'."""

    def __init__(self, lines: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for text in lines:
            lab = QLabel(text)
            lab.setProperty("dim", True)
            lay.addWidget(lab)
        self.setToolTip("Start-up messages.")


class BankRow(QWidget):
    """BANK 1  [GAME MODE: ARMED] CROSSHAIR: ON ... (True = inverted)."""

    def __init__(self, name: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(22)
        self.name_label = QLabel(name)
        self.name_label.setProperty("bankName", True)
        self.name_label.setMinimumWidth(80)
        self._lay.addWidget(self.name_label)
        self._lay.addStretch(1)
        self._items: list[QLabel] = []
        self.setToolTip(f"{name.title()}: quick status of the tools.")

    def set_items(self, items: list[tuple[str, bool]]) -> None:
        for lab in self._items:
            self._lay.removeWidget(lab)
            lab.setParent(None)
            lab.deleteLater()
        self._items = []
        for n, (text, inverted) in enumerate(items):
            lab = QLabel(text)
            lab.setProperty("bankItem", True)
            lab.setProperty("inverted", bool(inverted))
            lab.setToolTip(f"{text.title()}.")
            self._lay.insertWidget(1 + n, lab)
            self._items.append(lab)


class LogBox(QPlainTextEdit):
    def __init__(self, max_lines: int = 200, parent: QWidget | None = None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(max_lines)
        self.setProperty("log", True)
        self.setToolTip("Recent events, newest at the bottom.")

    def add(self, text: str) -> None:
        self.appendPlainText(text)


class FirstRunHint(QLabel):
    """A one-time hint line. Click it to hide it.

    With a store, the flag lives in its own `firstrun.json` next to the settings file,
    so the page's own saves can never overwrite it.
    """

    def __init__(self, text: str, store_key: str, store=None, parent: QWidget | None = None):
        super().__init__(text, parent)
        self._key = store_key
        self._store = store
        self.setProperty("hint", True)
        self.setWordWrap(True)
        self.setToolTip("Click to hide this hint. It will not come back.")
        self.setCursor(Qt.PointingHandCursor)
        if self._seen():
            self.hide()

    def _flag_file(self) -> Path | None:
        if self._store is None:
            return None
        return Path(self._store.path).parent / "firstrun.json"

    def _seen(self) -> bool:
        f = self._flag_file()
        if f is None:
            return False
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            return isinstance(data, dict) and data.get(self._key) is True
        except Exception:
            return False

    def dismiss(self) -> None:
        self.hide()
        f = self._flag_file()
        if f is None:
            return
        try:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                data = {}
            if not isinstance(data, dict):
                data = {}
            data[self._key] = True
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, f)
        except OSError:
            pass

    def mousePressEvent(self, event) -> None:
        self.dismiss()


class TermWindow(QMainWindow):
    """Main window: top status line, theme button, then the page."""

    theme_changed = Signal(str)

    def __init__(self, title: str, mode: str, theme: str = "PHOSPHOR"):
        super().__init__()
        load_fonts()
        self._title, self._mode = title, mode
        self.setWindowTitle(title)
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(24)
        self.title_label = QLabel(self.header_text())
        self.title_label.setProperty("status", True)
        self.title_label.setToolTip("Tool name and the current mode.")
        head.addWidget(self.title_label)
        head.addStretch(1)
        self.status = StatusLine()
        head.addWidget(self.status)
        self.theme_button = QPushButton()
        self.theme_button.setProperty("heading", True)
        self.theme_button.setAccessibleName("Switch theme")
        self.theme_button.setToolTip("Switch between the PHOSPHOR and VOID colour themes.")
        self.theme_button.clicked.connect(self.cycle_theme)
        head.addWidget(self.theme_button)
        root.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        root.addLayout(self.body, 1)
        self._theme_name = theme if theme in THEMES else "PHOSPHOR"
        self.set_theme(self._theme_name)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.title_label.setText(self.header_text())

    def header_text(self) -> str:
        return f"{self._title}   MODE: {self._mode}"

    def theme_name(self) -> str:
        return self._theme_name

    def set_theme(self, name: str, emit: bool = False) -> None:
        if name not in THEMES:
            name = "PHOSPHOR"
        self._theme_name = name
        theme = THEMES[name]
        set_active_theme(theme)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_qss(theme))
        self.theme_button.setText(f"THEME: {name}")
        for kind in (MenuTabs, DotRow):
            for w in self.findChildren(kind):
                w.refresh_theme()
        _repolish(self.status)
        if emit:
            self.theme_changed.emit(name)

    def cycle_theme(self) -> None:
        names = list(THEMES)
        self.set_theme(names[(names.index(self._theme_name) + 1) % len(names)], emit=True)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _platform.dark_title_bar(int(self.winId()))


_CONTROLS = (QAbstractButton, QAbstractSlider, QAbstractSpinBox, QComboBox,
             QLineEdit, QPlainTextEdit, QTextEdit)


def assert_all_tooltips(widget: QWidget) -> list[str]:
    """Names of controls under `widget` that have no tooltip (empty list = good)."""
    missing = []
    for w in widget.findChildren(QWidget):
        if not isinstance(w, _CONTROLS):
            continue
        parent = w.parent()
        if isinstance(parent, (QAbstractSpinBox, QComboBox)) or isinstance(w, QScrollBar):
            continue  # internal parts of a bigger control
        if not w.toolTip().strip():
            name = w.objectName() or (w.text() if isinstance(w, QAbstractButton) else "") or type(w).__name__
            missing.append(name)
    return missing
