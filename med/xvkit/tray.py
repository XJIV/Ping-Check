"""Tray icon with a small menu."""
from __future__ import annotations

from typing import Callable

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class Tray:
    def __init__(self, icon: QIcon, title: str, actions: list[tuple[str, Callable]],
                 on_activate: Callable | None = None):
        self.icon = QSystemTrayIcon(icon)
        self.icon.setToolTip(title)
        self.menu = QMenu()
        self.actions: list[QAction] = []
        for text, fn in actions:
            act = self.menu.addAction(text)
            act.triggered.connect(lambda _checked=False, f=fn: f())
            self.actions.append(act)
        self.icon.setContextMenu(self.menu)
        if on_activate is not None:
            self.icon.activated.connect(
                lambda reason: on_activate()
                if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)

    @staticmethod
    def available() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show(self) -> bool:
        """Show the icon. False when this desktop has no tray."""
        if not self.available():
            return False
        self.icon.show()
        return True

    def hide(self) -> None:
        self.icon.hide()

    def message(self, title: str, text: str) -> None:
        if self.icon.isVisible():
            self.icon.showMessage(title, text)
