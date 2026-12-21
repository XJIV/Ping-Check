"""Ping Check MED: the terminal-look window. Starts nothing until the user presses START."""
from __future__ import annotations

import os
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
for _p in (getattr(sys, "_MEIPASS", None), str(_here.parent), str(_here)):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from PySide6.QtWidgets import QApplication, QCheckBox, QMessageBox

import pingcheck
import pingcheck_page
from xvkit import platform as xvplatform
from xvkit.store import SettingsStore
from xvkit.theme import build_qss, THEMES, load_fonts
from xvkit.widgets import TermWindow

APP = "PingCheck"
MUTEX = r"Local\XV-PingCheck-MED"
RUN_NAME = "XV PingCheck"


def data_dir() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / f"{APP}-MED"


def run_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else sys.executable}" "{Path(__file__).resolve()}"'


def build_window(folder: Path):
    """Window + page. Pings nothing and creates no threads."""
    store = SettingsStore(Path(folder) / "settings.json", pingcheck_page.clean_settings)
    page = pingcheck_page.PingCheckPage(store)
    win = TermWindow("PING CHECK", "IDLE", theme=page.settings["theme"])
    win.body.addWidget(page, 1)
    boot = QCheckBox("START WITH WINDOWS")
    boot.setToolTip("Open Ping Check when you sign in to Windows. It still pings nothing until you press START.")
    boot.setChecked(page.settings["start_with_windows"])
    win.body.addWidget(boot)

    def set_boot(on: bool) -> None:
        try:
            xvplatform.start_with_windows(RUN_NAME, run_command() if on else None)
        except OSError:
            win.status.show("COULD NOT CHANGE STARTUP", True)
            return
        page.update_setting("start_with_windows", bool(on))

    boot.toggled.connect(set_boot)
    win.theme_changed.connect(lambda name: page.update_setting("theme", name))
    win.theme_changed.connect(lambda _n: page.refresh())
    page.mode_changed.connect(win.set_mode)
    page.status.connect(lambda text, alert: win.status.show(text, alert))
    win.resize(760, 860)
    win._boot_box = boot
    return win, page


def main() -> int:
    if sys.platform != "win32":
        print("Ping Check needs Windows.", file=sys.stderr)
        return 1
    app = QApplication(sys.argv)
    load_fonts()
    app.setStyleSheet(build_qss(THEMES["PHOSPHOR"]))
    if not xvplatform.single_instance(MUTEX):
        QMessageBox.information(None, "PING CHECK", "Ping Check is already running.")
        return 0
    win, page = build_window(data_dir())
    win.show()
    code = app.exec()
    page.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
