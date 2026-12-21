"""Render the Ping Check MED page offscreen in both themes, with fake data."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "med"):
    sys.path.insert(0, str(p))

import math
from datetime import datetime

from PySide6.QtWidgets import QApplication

import pingcheck_med
from xvkit.theme import THEMES, build_qss, load_fonts


def main() -> None:
    app = QApplication([])
    load_fonts()
    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    for name in THEMES:
        with tempfile.TemporaryDirectory() as tmp:
            win, page = pingcheck_med.build_window(Path(tmp))
            win.set_theme(name)
            page.history.add("good", "All good: no lost packets and a steady ping.", datetime(2026, 12, 19, 21, 5))
            page.history.add("warn", "Your connection is fine, but the game server is far away.", datetime(2026, 12, 20, 9, 40))
            page._fill_history()
            page.host.setText("203.0.113.5")
            page.prepare([("YOUR ROUTER (192.168.0.1)", "192.168.0.1"), ("CLOUDFLARE (1.1.1.1)", "1.1.1.1"),
                          ("GOOGLE (8.8.8.8)", "8.8.8.8"), ("GAME SERVER (203.0.113.5)", "203.0.113.5")],
                         ["router", "internet", "internet", "game"])
            for n in range(70):
                page.handle_event(("ping", 0, 2 + n % 3))
                page.handle_event(("ping", 1, 14 + n % 4))
                page.handle_event(("ping", 2, 15 + n % 5))
                v = None if n in (30, 31) else int(38 + 20 * math.sin(n / 5) + (45 if n in (20, 48) else 0))
                page.handle_event(("ping", 3, v))
            page.refresh()
            win.show()
            app.processEvents()
            win.grab().save(str(out / f"pingcheck-med-{name.lower()}.png"))
            page.shutdown()
            win.close()
    print("ok")


if __name__ == "__main__":
    main()
