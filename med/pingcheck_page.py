"""Ping Check MED page. Light's pingcheck.py does all the pinging and the verdict."""
from __future__ import annotations

import collections
import queue
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

import pingcheck
from pingcheck_history import History
from xvkit.text import spike_marks, text_graph
from xvkit.theme import THEMES
from xvkit.widgets import DotRow, FirstRunHint, LogBox

SAMPLES = 60            # graph width: the last 60 answers
GRAPH_ROWS, GRAPH_MAX_MS, SPIKE_MS = 10, 80, 60
POLL_MS, REPAINT_S = 500, 1.0
DEFAULT_DURATION = "1 minute"


def clean_settings(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    host = raw.get("host")
    host = pingcheck.clean_host(host) if isinstance(host, str) else None
    duration = raw.get("duration")
    theme = raw.get("theme")
    return {
        "host": host or "",
        "duration": duration if isinstance(duration, str) and duration in pingcheck.DURATIONS
        else DEFAULT_DURATION,
        "theme": theme if isinstance(theme, str) and theme in THEMES else "PHOSPHOR",
        "start_with_windows": raw.get("start_with_windows") is True,
    }


def _panel() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setProperty("panel", True)
    lay = QVBoxLayout(f)
    lay.setContentsMargins(12, 10, 12, 10)
    lay.setSpacing(4)
    return f, lay


def _repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class PingCheckPage(QWidget):
    mode_changed = Signal(str)
    status = Signal(str, bool)

    def __init__(self, store, history_path: Path | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.store = store
        self.settings = clean_settings(store.load())
        self.history = History(history_path or Path(store.path).parent / "history.json")
        # run state: nothing is created until START
        self.run: pingcheck.Run | None = None
        self.events: queue.Queue = queue.Queue()
        self.rows: list[tuple[str, pingcheck.Stats]] = []
        self.kinds: list[str] = []
        self.errors: dict[int, str] = {}
        self.finished: set[int] = set()
        self.samples: list[collections.deque] = []
        self.running = 0
        self.level = "wait"
        self.verdict_text = ""
        self.hint_alert = False
        self._logged = True
        self._last_paint = 0.0
        self._dot_rows: list[DotRow] = []
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.poll)
        self._build()
        self.apply_settings()
        QShortcut(QKeySequence("F5"), self, activated=self.defaults)

    # ---------- layout ----------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)
        self.hint = FirstRunHint("FIND OUT IF LAG COMES FROM YOUR WI-FI, YOUR INTERNET OR THE GAME SERVER. "
                                 "PRESS START, THEN KEEP PLAYING. (CLICK TO HIDE)", "pingcheck",
                                 store=self.store)
        root.addWidget(self.hint)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        lab = QLabel("GAME SERVER")
        lab.setToolTip("Optional address of the game server, like 1.2.3.4 or eu.example.com.")
        controls.addWidget(lab)
        self.host = QLineEdit()
        self.host.setPlaceholderText("OPTIONAL")
        self.host.setToolTip("Optional address of the game server, like 1.2.3.4 or eu.example.com. "
                             "A port after a colon is ignored.")
        self.host.setMinimumWidth(220)
        self.host.editingFinished.connect(self.save_settings)
        controls.addWidget(self.host, 1)
        lab2 = QLabel("TEST FOR")
        lab2.setToolTip("How long the test runs.")
        controls.addWidget(lab2)
        self.duration = QComboBox()
        self.duration.addItems([k.upper() for k in pingcheck.DURATIONS])
        self.duration.setToolTip("How long the test runs.")
        self.duration.currentIndexChanged.connect(lambda _i: self.save_settings())
        controls.addWidget(self.duration)
        self.go = QPushButton("START")
        self.go.setToolTip("Start or stop the test. Nothing is pinged until you press this.")
        self.go.clicked.connect(self.toggle)
        controls.addWidget(self.go)
        root.addLayout(controls)

        gp, gl = _panel()
        self.graph_title = QLabel("PING GRAPH")
        self.graph_title.setProperty("dim", True)
        self.graph_title.setToolTip("The last 60 answers, one column each. Taller is slower.")
        gl.addWidget(self.graph_title)
        self.graph = QLabel("")
        self.graph.setToolTip("The last 60 answers, one column each. Taller is slower.")
        self.graph.setTextFormat(Qt.PlainText)
        self.graph.setStyleSheet("font-size: 16px;")
        gl.addWidget(self.graph)
        self.spikes = QLabel("")
        self.spikes.setToolTip("^ marks a ping over 60 ms. x marks a lost ping.")
        gl.addWidget(self.spikes)
        axis = QLabel(f"0 .. {GRAPH_MAX_MS} MS   ^ OVER {SPIKE_MS} MS   X LOST")
        axis.setProperty("dim", True)
        axis.setToolTip("The scale: the graph is 80 ms tall.")
        gl.addWidget(axis)
        root.addWidget(gp)

        tp, self.targets_lay = _panel()
        head = QLabel("TARGETS")
        head.setProperty("dim", True)
        head.setToolTip("Every address that is being pinged.")
        self.targets_lay.addWidget(head)
        self.empty_label = QLabel("NO TEST RUNNING")
        self.empty_label.setProperty("dim", True)
        self.empty_label.setToolTip("Targets show here after you press START.")
        self.targets_lay.addWidget(self.empty_label)
        root.addWidget(tp)

        self.verdict_label = QLabel(">> VERDICT: PRESS START. FOR THE BEST ANSWER, TEST WHILE THE LAG HAPPENS.")
        self.verdict_label.setWordWrap(True)
        self.verdict_label.setProperty("status", True)
        self.verdict_label.setToolTip("Where the problem most likely is. Red means a problem was found.")
        root.addWidget(self.verdict_label)
        self.timer_label = QLabel("")
        self.timer_label.setProperty("dim", True)
        self.timer_label.setToolTip("How long the test has been running.")
        root.addWidget(self.timer_label)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.copy_button = QPushButton("COPY FOR DISCORD")
        self.copy_button.setToolTip("Copy the results as plain text to paste in Discord or a forum.")
        self.copy_button.clicked.connect(self.copy_for_discord)
        self.save_button = QPushButton("SAVE AS IMAGE")
        self.save_button.setToolTip("Save a picture of these results as a PNG file.")
        self.save_button.clicked.connect(self.save_image_dialog)
        self.defaults_button = QPushButton("DEFAULTS (F5)")
        self.defaults_button.setToolTip("Put the settings back to how they were at the start.")
        self.defaults_button.clicked.connect(self.defaults)
        self.export_button = QPushButton("EXPORT")
        self.export_button.setToolTip("Save these settings to a .json file.")
        self.export_button.clicked.connect(self.export_dialog)
        self.import_button = QPushButton("IMPORT")
        self.import_button.setToolTip("Load settings from a .json file made by EXPORT.")
        self.import_button.clicked.connect(self.import_dialog)
        for b in (self.copy_button, self.save_button):
            row.addWidget(b)
        row.addStretch(1)
        for b in (self.defaults_button, self.export_button, self.import_button):
            row.addWidget(b)
        root.addLayout(row)

        hh = QLabel("HISTORY")
        hh.setProperty("dim", True)
        hh.setToolTip("The last 50 finished tests.")
        root.addWidget(hh)
        self.history_box = LogBox(max_lines=60)
        self.history_box.setToolTip("The last 50 finished tests, newest at the bottom.")
        self.history_box.setMinimumHeight(70)
        root.addWidget(self.history_box, 1)
        self._fill_history()

    # ---------- settings ----------
    def apply_settings(self) -> None:
        s = self.settings
        self.host.setText(s["host"])
        self.duration.setCurrentIndex(list(pingcheck.DURATIONS).index(s["duration"]))

    def save_settings(self) -> None:
        host = pingcheck.clean_host(self.host.text())
        self.settings.update(host=host or "", duration=list(pingcheck.DURATIONS)[self.duration.currentIndex()])
        self.settings = clean_settings(self.settings)
        self.store.save_soon(self.settings)

    def update_setting(self, key: str, value) -> None:
        self.settings[key] = value
        self.settings = clean_settings(self.settings)
        self.store.save_soon(self.settings)

    def defaults(self) -> None:
        keep = {"theme": self.settings["theme"], "start_with_windows": self.settings["start_with_windows"]}
        self.settings = clean_settings(keep)
        self.apply_settings()
        self.store.save(self.settings)

    def export_settings(self, path) -> None:
        self.save_settings()
        self.store.export_to(Path(path))

    def import_settings(self, path) -> None:
        """IMPORT never changes the theme or start-with-Windows: both stay as they are."""
        keep = {"theme": self.settings["theme"], "start_with_windows": self.settings["start_with_windows"]}
        imported = self.store.import_from(Path(path))
        imported.update(keep)
        self.settings = clean_settings(imported)
        self.store.save(self.settings)                  # at once: the file never holds the imported values
        self.apply_settings()

    def export_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export settings", "pingcheck-settings.json", "JSON (*.json)")
        if path:
            self.export_settings(path)
            self.status.emit("SETTINGS EXPORTED", False)

    def import_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import settings", "", "JSON (*.json)")
        if path:
            self.import_settings(path)
            self.status.emit("SETTINGS IMPORTED", False)

    # ---------- running ----------
    def toggle(self) -> None:
        self.stop() if self.run else self.start()

    def start(self) -> None:
        if self.run:
            return
        targets: list[tuple[str, str]] = []
        kinds: list[str] = []
        try:
            gw = pingcheck.router_ip()
        except Exception:
            gw = None
        if gw:
            targets.append((f"YOUR ROUTER ({gw})", gw))
            kinds.append("router")
        for name, ip in pingcheck.PUBLIC:
            targets.append((name.upper(), ip))
            kinds.append("internet")
        raw = self.host.text()
        if raw.strip():
            host = pingcheck.clean_host(raw)
            if not host:
                self.hint_alert = True
                self.verdict_label.setText(">> VERDICT: THAT GAME SERVER ADDRESS DOES NOT LOOK RIGHT. "
                                           "USE AN IP LIKE 1.2.3.4 OR A NAME LIKE EU.EXAMPLE.COM.")
                self._set_alert(True)
                self.status.emit("BAD ADDRESS", True)
                return
            targets.append((f"GAME SERVER ({host.upper()})", host))
            kinds.append("game")
        self.hint_alert = False
        self.prepare(targets, kinds)
        self.begin_run(targets, pingcheck.DURATIONS[list(pingcheck.DURATIONS)[self.duration.currentIndex()]])

    def begin_run(self, targets: list[tuple[str, str]], seconds: int) -> None:
        self.events = queue.Queue()
        self.run = pingcheck.Run(targets, seconds, self.events)
        self._logged = False
        self.run.start()
        self.go.setText("STOP")
        self.timer.setInterval(POLL_MS if self.isVisible() or self.window().isVisible() else 1000)
        self.timer.start()
        self.mode_changed.emit("TESTING")
        self.refresh()

    def stop(self) -> None:
        if self.run:
            self.run.stop()
            self.go.setText("STOPPING")
            self.go.setEnabled(False)       # until the done/error events arrive

    def shutdown(self) -> None:
        self.timer.stop()
        self.store.flush()
        if self.run:
            if not self._logged and any(s.sent for _n, s in self.rows):
                self._logged = True
                _lvl, text = self.current_verdict()
                self.history.add("warn", "Stopped before the test finished. " + text, datetime.now())
            self.run.stop()
            self.run = None

    def prepare(self, targets: list[tuple[str, str]], kinds: list[str]) -> None:
        """Set up empty stats for these targets. Creates no Run and pings nothing."""
        self.rows = [(name, pingcheck.Stats()) for name, _h in targets]
        self.kinds = list(kinds)
        self.errors = {}
        self.finished: set[int] = set()
        self.samples = [collections.deque(maxlen=SAMPLES) for _ in targets]
        self.running = len(targets)
        self._logged = False
        self.level, self.verdict_text = "wait", ""
        for r in self._dot_rows:
            r.setParent(None)
            r.deleteLater()
        self._dot_rows = []
        self.empty_label.setVisible(not targets)
        for name, _h in targets:
            r = DotRow(name)
            r.set_value("-")
            self.targets_lay.addWidget(r)
            self._dot_rows.append(r)
        self.refresh()

    def handle_event(self, ev) -> None:
        kind, i, value = ev
        if not 0 <= i < len(self.rows):
            return
        if kind == "ping":
            self.rows[i][1].add(value)
            self.samples[i].append(value)
        elif kind == "error":
            if i not in self.finished:
                self.finished.add(i)
                self.running -= 1
            self.errors[i] = str(value)
        elif kind == "done":
            if i not in self.finished:
                self.finished.add(i)
                self.running -= 1
        if kind in ("error", "done") and self.running <= 0:
            self._finish()

    def poll(self) -> None:
        try:
            while True:
                self.handle_event(self.events.get_nowait())
        except queue.Empty:
            pass
        if self.run is not None and self.events.empty() and not any(t.is_alive() for t in self.run.threads):
            self._finish()                  # fallback: the threads are gone, so STOPPING cannot stick
            return
        if time.monotonic() - self._last_paint >= REPAINT_S - 0.1:
            self.refresh()

    def _finish(self) -> None:
        self.timer.stop()
        self.run = None
        self.go.setText("START")
        self.go.setEnabled(True)
        self.mode_changed.emit("IDLE")
        self.refresh()
        if not self._logged:
            self._logged = True
            if self.level != "wait":
                self.history.add(self.level, self.verdict_text, datetime.now())
                self._fill_history()

    # ---------- numbers ----------
    def _by(self, kind: str) -> list[pingcheck.Stats]:
        return [s for (_n, s), k in zip(self.rows, self.kinds) if k == kind]

    def current_verdict(self) -> tuple[str, str]:
        router = (self._by("router") or [None])[0]
        game = (self._by("game") or [None])[0]
        if "game" in self.kinds and self.kinds.index("game") in self.errors:
            game = None
        return pingcheck.verdict(router, pingcheck.best(*self._by("internet")), game)

    def graph_index(self) -> int | None:
        if "game" in self.kinds:
            g = self.kinds.index("game")
            if g not in self.errors and self.rows[g][1].received > 0:
                return g
        b = pingcheck.best(*self._by("internet"))
        for i, (_n, s) in enumerate(self.rows):
            if s is b:
                return i
        return None

    def graph_target_name(self) -> str:
        i = self.graph_index()
        return self.rows[i][0] if i is not None else ""

    def graph_values(self) -> list:
        i = self.graph_index()
        return list(self.samples[i]) if i is not None else []

    def graph_text(self) -> str:
        return "\n".join(text_graph(self.graph_values(), GRAPH_ROWS, GRAPH_MAX_MS))

    # ---------- painting ----------
    def _set_alert(self, alert: bool) -> None:
        if self.verdict_label.property("alert") != alert:
            self.verdict_label.setProperty("alert", alert)
            _repolish(self.verdict_label)

    def refresh(self) -> None:
        self._last_paint = time.monotonic()
        vals = self.graph_values()
        self.graph.setText(self.graph_text() if vals else "")
        self.spikes.setText(spike_marks(vals, SPIKE_MS))
        name = self.graph_target_name()
        self.graph_title.setText(f"PING GRAPH: {name}   (LAST {SAMPLES} ANSWERS)" if name else "PING GRAPH")
        for i, (r, (_n, s)) in enumerate(zip(self._dot_rows, self.rows)):
            if i in self.errors:
                r.set_value(self.errors[i].upper() or "-", True)
                continue
            fm = pingcheck.fmt_ms
            bad = s.sent >= pingcheck.MIN_SAMPLES and s.loss >= 2
            r.set_value(f"{fm(s.avg).upper()}  JIT {fm(s.jitter).upper()}  LOSS {s.loss:.0f}%", bad)
        if self.rows:
            self.level, text = self.current_verdict()
            self.verdict_text = text
            self.verdict_label.setText(f">> VERDICT: {text.upper()}")
            self._set_alert(self.level == "bad")
        if self.run:
            secs = int(time.monotonic() - self.run.started)
            total = self.run.seconds
            self.timer_label.setText(f"{secs} S" + (f" OF {total} S" if total else ""))
        self.status.emit(self.level.upper() if self.rows else "", self.level == "bad")

    def _fill_history(self) -> None:
        self.history_box.clear()
        for e in self.history.items():
            self.history_box.add(f"{e['when'].replace('T', ' ')}  {e['level'].upper():5} {e['text'][:80].upper()}")

    # ---------- share ----------
    def copy_for_discord(self) -> None:
        if not self.rows:
            self.status.emit("NOTHING TO COPY YET", False)
            return
        QApplication.clipboard().setText(pingcheck.report(self.rows, self.current_verdict()))
        self.timer_label.setText("COPIED. PASTE IT ANYWHERE (CTRL+V).")

    def save_image(self, path) -> bool:
        return bool(self.grab().save(str(path), "PNG"))

    def save_image_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save image", "pingcheck.png", "PNG (*.png)")
        if path:
            ok = self.save_image(path)
            self.status.emit("IMAGE SAVED" if ok else "COULD NOT SAVE", not ok)

    # ---------- idle cost ----------
    def hideEvent(self, e) -> None:
        if self.timer.isActive():
            self.timer.setInterval(1000)
        super().hideEvent(e)

    def showEvent(self, e) -> None:
        if self.timer.isActive():
            self.timer.setInterval(POLL_MS)
        super().showEvent(e)
