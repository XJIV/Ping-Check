"""Tests for the Ping Check MED page. Nothing here pings except one 127.0.0.1 smoke test."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "med"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from PySide6.QtWidgets import QApplication

import pingcheck
import pingcheck_page
from pingcheck_history import History
from xvkit.store import SettingsStore
from xvkit.widgets import assert_all_tooltips

GRAPH_LINES = 10
HANDLE = "XJ" + "IV"
app = QApplication.instance() or QApplication([])


def make_page(tmp):
    store = SettingsStore(Path(tmp) / "settings.json", pingcheck_page.clean_settings)
    store.load()
    return pingcheck_page.PingCheckPage(store), store


class PageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.page, self.store = make_page(self.tmp)

    def tearDown(self):
        self.page.shutdown()
        self.page.deleteLater()
        self._tmp.cleanup()

    def feed(self, i, values):
        for v in values:
            self.page.handle_event(("ping", i, v))

    def test_no_ping_until_start(self):
        before = threading.active_count()
        self.assertIsNone(self.page.run)
        self.assertFalse(self.page.timer.isActive())
        self.assertEqual(threading.active_count(), before)

    def test_graph_uses_last_60_samples(self):
        self.page.prepare([("ROUTER", "192.0.2.1"), ("CF", "1.1.1.1"), ("G", "8.8.8.8")],
                          ["router", "internet", "internet"])
        data = list(range(1, 76))
        self.feed(1, data)
        self.feed(2, [200] * 75)            # the worse public server must not be drawn
        self.assertEqual(self.page.graph_values(), data[-60:])
        lines = self.page.graph_text().split("\n")
        self.assertEqual(len(lines[0]), 60)  # one column per sample

    def test_graph_prefers_game_server(self):
        self.page.prepare([("CF", "1.1.1.1"), ("GAME", "203.0.113.5")], ["internet", "game"])
        self.feed(0, [10] * 5)
        self.feed(1, [None, 40, 41])
        self.assertEqual(self.page.graph_values(), [None, 40, 41])
        self.assertEqual(self.page.graph_target_name(), "GAME")
        self.page.refresh()
        self.assertEqual(self.page.spikes.text(), "x  ")    # the lost one is marked

    def test_graph_falls_back_when_game_silent(self):
        self.page.prepare([("CF", "1.1.1.1"), ("GAME", "203.0.113.5")], ["internet", "game"])
        self.feed(0, [10] * 5)
        self.feed(1, [None] * 5)
        self.assertEqual(self.page.graph_target_name(), "CF")

    def test_verdict_line_red_on_bad(self):
        self.page.prepare([("ROUTER", "192.0.2.1"), ("CF", "1.1.1.1")], ["router", "internet"])
        self.feed(0, [2] * 12)
        self.feed(1, [None] * 12)
        self.page.refresh()
        self.assertEqual(self.page.level, "bad")
        self.assertTrue(self.page.verdict_label.property("alert"))
        self.assertTrue(self.page.verdict_label.text().startswith(">> VERDICT:"))

    def test_verdict_not_red_when_good(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.feed(0, [12] * 15)
        self.page.refresh()
        self.assertEqual(self.page.level, "good")
        self.assertFalse(self.page.verdict_label.property("alert"))

    def test_export_png_writes_file(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.feed(0, [12] * 15)
        self.page.refresh()
        out = Path(self.tmp) / "shot.png"
        self.assertTrue(self.page.save_image(out))
        self.assertGreater(out.stat().st_size, 0)
        self.assertEqual(out.read_bytes()[:4], b"\x89PNG")

    def test_copy_uses_light_report(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.feed(0, [12] * 15)
        self.page.copy_for_discord()
        text = QApplication.clipboard().text()
        self.assertTrue(text.startswith("Ping Check "))
        self.assertIn("loss 0%", text)

    def test_stop_writes_history_once(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.feed(0, [12] * 15)
        self.page.handle_event(("done", 0, None))
        self.page.handle_event(("done", 0, None))
        self.assertEqual(len(self.page.history.items()), 1)
        self.assertEqual(self.page.history.items()[0]["level"], "good")

    def test_error_event_marks_row(self):
        self.page.prepare([("CF", "1.1.1.1"), ("GAME", "nope.invalid")], ["internet", "game"])
        self.page.handle_event(("error", 1, "address not found"))
        self.assertIn(1, self.page.errors)

    def test_tooltips_everywhere(self):
        self.assertEqual(assert_all_tooltips(self.page), [])

    def test_defaults_export_import(self):
        self.page.host.setText("203.0.113.5:27015")
        self.page.save_settings()
        self.assertEqual(self.page.settings["host"], "203.0.113.5")
        f = Path(self.tmp) / "exp.json"
        self.page.export_settings(f)
        self.page.defaults()
        self.assertEqual(self.page.host.text(), "")
        self.page.import_settings(f)
        self.assertEqual(self.page.host.text(), "203.0.113.5")

    def test_bad_game_host_is_refused(self):
        self.page.host.setText("not a host!!")
        self.page.start()
        self.assertIsNone(self.page.run)
        self.assertTrue(self.page.hint_alert)

    def test_loopback_smoke(self):
        self.page.prepare([("LOOPBACK", "127.0.0.1")], ["internet"])
        self.page.begin_run([("LOOPBACK", "127.0.0.1")], 3)
        end = time.monotonic() + 6
        while time.monotonic() < end and self.page.rows[0][1].sent < 2:
            self.page.poll()
            time.sleep(0.1)
        run = self.page.run
        self.page.stop()
        end = time.monotonic() + 6
        while time.monotonic() < end and self.page.run is not None:
            self.page.poll()
            time.sleep(0.05)
        self.assertIsNone(self.page.run)
        for t in run.threads:
            t.join(timeout=5)
        self.assertFalse(any(t.is_alive() for t in run.threads))
        self.assertGreaterEqual(self.page.rows[0][1].sent, 2)

    def test_stop_shows_stopping_and_disables_button(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.page.run = pingcheck.Run([("CF", "1.1.1.1")], 5, self.page.events)   # never started
        self.page.go.setText("STOP")
        self.page.stop()
        self.assertEqual(self.page.go.text(), "STOPPING")
        self.assertFalse(self.page.go.isEnabled())
        self.page.handle_event(("done", 0, None))
        self.assertEqual(self.page.go.text(), "START")
        self.assertTrue(self.page.go.isEnabled())

    def test_stopping_cannot_stick_when_threads_died_silently(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.page.run = pingcheck.Run([("CF", "1.1.1.1")], 5, self.page.events)   # threads never alive
        self.page.stop()
        self.assertFalse(self.page.go.isEnabled())
        self.page.poll()                      # no done event ever arrives
        self.assertIsNone(self.page.run)
        self.assertEqual(self.page.go.text(), "START")
        self.assertTrue(self.page.go.isEnabled())

    def test_repaint_not_skipped_by_timer_jitter(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.page.refresh()
        self.page._last_paint = time.monotonic() - 0.95     # a 1 s timer that fired a bit early
        self.page.events.put(("ping", 0, 30))
        self.page.poll()
        self.assertEqual(self.page.graph_values(), [30])
        self.assertEqual(self.page.graph.text().count(chr(10)), GRAPH_LINES)

    def test_shutdown_logs_half_done_run(self):
        self.page.prepare([("CF", "1.1.1.1")], ["internet"])
        self.feed(0, [12] * 15)
        self.page.run = pingcheck.Run([("CF", "1.1.1.1")], 5, self.page.events)   # never started
        self.page.shutdown()
        items = self.page.history.items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["level"], "warn")
        self.assertIn("stopped", items[0]["text"].lower())
        self.page.shutdown()
        self.assertEqual(len(self.page.history.items()), 1)

    def test_defaults_keeps_theme_and_autostart(self):
        self.page.update_setting("theme", "VOID")
        self.page.update_setting("start_with_windows", True)
        self.page.host.setText("203.0.113.5")
        self.page.defaults()
        self.assertEqual(self.page.settings["theme"], "VOID")
        self.assertIs(self.page.settings["start_with_windows"], True)
        self.assertEqual(self.page.host.text(), "")

    def test_import_never_changes_theme_or_autostart(self):
        f = Path(self.tmp) / "in2.json"
        f.write_text(json.dumps({"host": "203.0.113.9", "start_with_windows": True, "theme": "VOID"}),
                     encoding="utf-8")
        self.page.import_settings(f)
        self.assertEqual(self.page.host.text(), "203.0.113.9")
        for d in (self.page.settings, json.loads(self.store.path.read_text(encoding="utf-8"))):
            self.assertEqual(d["theme"], "PHOSPHOR")
            self.assertIs(d["start_with_windows"], False)

    def test_import_never_changes_autostart(self):
        f = Path(self.tmp) / "in.json"
        f.write_text(json.dumps({"host": "203.0.113.9", "start_with_windows": True,
                                 "theme": "VOID"}), encoding="utf-8")
        self.page.import_settings(f)
        self.assertEqual(self.page.host.text(), "203.0.113.9")
        self.assertIs(self.page.settings["start_with_windows"], False)
        self.assertIs(self.store.load()["start_with_windows"], False)
        self.page.update_setting("start_with_windows", True)
        f.write_text(json.dumps({"start_with_windows": False}), encoding="utf-8")
        self.page.import_settings(f)
        self.assertIs(self.page.settings["start_with_windows"], True)
        self.assertIs(self.store.load()["start_with_windows"], True)


class SettingsTests(unittest.TestCase):
    def test_garbage_gives_defaults(self):
        for raw in (None, 5, "x", [], {"host": 5, "duration": "forever", "theme": 3, "zzz": 1}):
            c = pingcheck_page.clean_settings(raw)
            self.assertEqual(c["host"], "")
            self.assertIn(c["duration"], pingcheck.DURATIONS)
            self.assertEqual(c["theme"], "PHOSPHOR")
            self.assertIs(c["start_with_windows"], False)
            self.assertNotIn("zzz", c)


class HistoryTests(unittest.TestCase):
    def test_history_keeps_50_and_survives_garbage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            h = History(path)
            for n in range(60):
                h.add("good", f"run {n}", datetime(2026, 12, 20, 12, n))
            items = h.items()
            self.assertEqual(len(items), 50)
            self.assertEqual(items[-1]["text"], "run 59")
            self.assertEqual(items[0]["text"], "run 10")
            self.assertEqual(len(History(path).items()), 50)       # it was saved
            for junk in ("not json{", "[1, 2, 3]", '{"a": 1}', '[{"level": 5}]', ""):
                path.write_text(junk, encoding="utf-8")
                self.assertEqual(History(path).items(), [])
            path.write_text(json.dumps([{"level": "good", "text": "ok", "when": "x"}, 7]), encoding="utf-8")
            self.assertEqual(len(History(path).items()), 1)

    def test_history_unwritable_path_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "file"
            blocker.write_text("x")
            h = History(blocker / "sub" / "history.json")
            h.add("good", "x", datetime.now())
            self.assertEqual(len(h.items()), 1)


class MainTests(unittest.TestCase):
    def test_main_window_starts_no_run(self):
        import pingcheck_med
        before = threading.active_count()
        with tempfile.TemporaryDirectory() as tmp:
            win, page = pingcheck_med.build_window(Path(tmp))
            self.assertIsNone(page.run)
            self.assertEqual(threading.active_count(), before)
            self.assertNotIn(HANDLE, win.windowTitle().upper())
            win.theme_button.click()
            win.close()
            page.shutdown()
            saved = json.loads((Path(tmp) / "settings.json").read_text())
            self.assertEqual(saved["theme"], "VOID")

    def test_no_handle_in_med_source(self):
        for f in (ROOT / "med").rglob("*.py"):
            if "xvkit" in f.parts:
                continue
            self.assertNotIn(HANDLE, f.read_text(encoding="utf-8").upper(), f)


if __name__ == "__main__":
    unittest.main()
