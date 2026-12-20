"""Ping Check - is the lag from your PC, your Wi-Fi, your internet or the game server?

It pings your own router and two big public servers (and a game server if you type one) once a
second, then tells you in plain words where the problem is.

    PingCheck.exe            no Python needed (from the Releases page)
    pythonw pingcheck.py     with Python 3.10+ (standard library only)

It uses the normal Windows ping (ICMP) that every PC has. No admin rights, nothing installed.
"""
from __future__ import annotations

import ctypes
import queue
import re
import socket
import struct
import sys
import threading
import time

__version__ = "1.0.0"

PUBLIC = (("Cloudflare (1.1.1.1)", "1.1.1.1"), ("Google (8.8.8.8)", "8.8.8.8"))
DURATIONS = {"30 seconds": 30, "1 minute": 60, "5 minutes": 300, "until I stop it": 0}
HOST_RX = re.compile(r"^[A-Za-z0-9.\-]{1,253}$")
MIN_SAMPLES = 10            # no verdict before this many pings


# ---------- numbers (pure, tested) ----------

class Stats:
    """Running numbers for one target. Keeps totals only, so a test that runs for hours
    uses no more memory or CPU than a short one."""

    def __init__(self) -> None:
        self.sent = 0
        self.received = 0
        self.total = 0
        self.low: int | None = None
        self.high: int | None = None
        self._last: int | None = None
        self._jumps = 0
        self._jump_count = 0

    def add(self, rtt: int | None) -> None:
        self.sent += 1
        if rtt is None:                         # no answer
            return
        self.received += 1
        self.total += rtt
        self.low = rtt if self.low is None else min(self.low, rtt)
        self.high = rtt if self.high is None else max(self.high, rtt)
        if self._last is not None:
            self._jumps += abs(rtt - self._last)
            self._jump_count += 1
        self._last = rtt

    @property
    def loss(self) -> float:
        return 100.0 * (self.sent - self.received) / self.sent if self.sent else 0.0

    @property
    def avg(self) -> float | None:
        return self.total / self.received if self.received else None

    @property
    def jitter(self) -> float | None:
        """How much the ping jumps around: the average change between two answers in a row."""
        return self._jumps / self._jump_count if self._jump_count else None


def best(*stats: Stats | None) -> Stats | None:
    """The healthier of the public servers: one bad server should not blame your internet."""
    have = [s for s in stats if s is not None and s.sent]
    if not have:
        return None
    return min(have, key=lambda s: (s.loss, s.avg if s.avg is not None else 1e9))


def _shaky(s: Stats, loss: float, jitter: float) -> bool:
    return s.loss >= loss or (s.jitter or 0) > jitter


def verdict(router: Stats | None, internet: Stats | None, game: Stats | None = None) -> tuple[str, str]:
    """(level, text). level is 'wait', 'good', 'warn' or 'bad'.

    Pings to the internet pass through the router too. So the home network is only blamed when
    the internet pings are bad as well. A router that is slow to answer pings to itself, while
    the internet pings are fine, is normal: many routers give their own pings low priority."""
    if internet is None or internet.sent < MIN_SAMPLES:
        return "wait", "Testing... keep playing or browsing as normal while it runs."
    if internet.received == 0 and (router is None or router.received == 0):
        return "bad", "No answers at all. This PC is not connected, or a firewall blocks ping."
    notes: list[str] = []

    def say(level: str, text: str) -> tuple[str, str]:
        return level, " ".join([text] + notes)

    router_ok = router is not None and router.received > 0
    if router is not None and not router_ok:
        notes.append("(Your router does not answer pings. Some routers never do, so that check was skipped.)")
    router_shaky = router_ok and router.sent >= MIN_SAMPLES and \
        (_shaky(router, 3, 15) or (router.avg or 0) > 30)
    if internet.received == 0:
        return say("bad", "Your router answers, but nothing on the internet does. Restart the router "
                          "or modem. If that does not help, call your internet provider.")
    if _shaky(internet, 2, 25):
        if router_shaky:
            return say("bad", "The problem is inside your home, between this PC and your router: "
                              "pings are lost or jumpy already there. Wi-Fi is the usual cause: use a "
                              "cable if you can, move closer to the router, or restart it. Big "
                              "downloads on other devices can also cause it.")
        return say("bad", ("Your home network looks fine. " if router_ok else "")
                   + "The problem is your internet line or provider (lost or jumpy pings after the "
                   "router). Restart the router or modem; if it keeps happening, call your provider. "
                   "Also check that nothing big is downloading.")
    if router_shaky:
        notes.append("(Your router answers its own pings slowly or skips some. Many routers do that on "
                     "purpose, and your internet pings are fine, so it is not a problem.)")
    if game is not None and game.sent >= MIN_SAMPLES:
        if game.received == 0:
            return say("warn", "Your connection is fine, but the game server does not answer pings. "
                               "Many game servers block ping, so this does not mean it is down.")
        if _shaky(game, 2, 25):
            return say("warn", "Your connection is fine. The game server itself is losing or delaying "
                               "packets. Try another server or region.")
        if (game.avg or 0) > 120:
            return say("warn", "Your connection is stable, but the game server is far away "
                               f"({game.avg:.0f} ms). Pick a server or region closer to you.")
    if (internet.avg or 0) > 100:
        return say("warn", "No packet loss, but your ping is high everywhere. This is normal on mobile "
                           "(4G/5G) or satellite internet, otherwise ask your provider.")
    return say("good", "All good: no lost packets and a steady ping. If a game still lags, the cause "
                       "is probably the PC itself (FPS) or that game's server.")


def report(rows: list[tuple[str, Stats]], level_text: tuple[str, str]) -> str:
    """Plain text for sharing (Discord, forums)."""
    lines = [f"Ping Check {__version__}"]
    for name, s in rows:
        lines.append(f"{name}: {fmt_ms(s.avg)} avg, {fmt_ms(s.low)}-{fmt_ms(s.high)}, "
                     f"jitter {fmt_ms(s.jitter)}, loss {s.loss:.0f}% ({s.sent} pings)")
    lines.append(level_text[1])
    return "\n".join(lines)


def fmt_ms(v) -> str:
    return "-" if v is None else f"{v:.0f} ms"


def clean_host(text: str) -> str | None:
    text = (text or "").strip()
    m = re.match(r"^(.+):(\d{1,5})$", text)        # "1.2.3.4:27015" -> drop the port
    if m:
        text = m.group(1)
    return text if text and HOST_RX.match(text) and ".." not in text else None


def to_ipaddr(ip: str) -> int:
    """IPv4 text -> the number IcmpSendEcho wants (bytes in network order)."""
    return struct.unpack("<I", socket.inet_aton(ip))[0]


def from_ipaddr(v: int) -> str:
    return socket.inet_ntoa(struct.pack("<I", v))


# ---------- Windows ICMP ----------

class Pinger:
    """One Windows ICMP handle. Use from a single thread."""

    def __init__(self) -> None:
        from ctypes import wintypes as w

        class IP_OPTION_INFORMATION(ctypes.Structure):
            _fields_ = [("Ttl", ctypes.c_ubyte), ("Tos", ctypes.c_ubyte), ("Flags", ctypes.c_ubyte),
                        ("OptionsSize", ctypes.c_ubyte), ("OptionsData", ctypes.c_void_p)]

        class ICMP_ECHO_REPLY(ctypes.Structure):
            _fields_ = [("Address", w.ULONG), ("Status", w.ULONG), ("RoundTripTime", w.ULONG),
                        ("DataSize", w.USHORT), ("Reserved", w.USHORT), ("Data", ctypes.c_void_p),
                        ("Options", IP_OPTION_INFORMATION)]

        self.Reply = ICMP_ECHO_REPLY
        self.api = ctypes.WinDLL("iphlpapi")
        self.api.IcmpCreateFile.restype = w.HANDLE
        self.api.IcmpCloseHandle.argtypes = [w.HANDLE]
        self.api.IcmpSendEcho.argtypes = [w.HANDLE, w.ULONG, ctypes.c_void_p, w.WORD, ctypes.c_void_p,
                                          ctypes.c_void_p, w.DWORD, w.DWORD]
        self.api.IcmpSendEcho.restype = w.DWORD
        self.handle = self.api.IcmpCreateFile()
        if not self.handle or self.handle == ctypes.c_void_p(-1).value:
            raise OSError("Windows would not open a ping handle")
        self.data = ctypes.create_string_buffer(b"PingCheck-" + b"x" * 22, 32)
        self.buf = ctypes.create_string_buffer(ctypes.sizeof(self.Reply) + 32 + 8 + 64)

    def ping(self, ip: str, timeout_ms: int = 1000) -> int | None:
        n = self.api.IcmpSendEcho(self.handle, to_ipaddr(ip), self.data, 32, None, self.buf,
                                  len(self.buf), timeout_ms)
        if not n:
            return None
        r = self.Reply.from_buffer(self.buf)
        return int(r.RoundTripTime) if r.Status == 0 else None

    def close(self) -> None:
        if self.handle:
            self.api.IcmpCloseHandle(self.handle)
            self.handle = None


def router_ip() -> str | None:
    """The router this PC uses to reach the internet (the 'default gateway')."""
    from ctypes import wintypes as w

    class MIB_IPFORWARDROW(ctypes.Structure):
        _fields_ = [(n, w.DWORD) for n in (
            "dest", "mask", "policy", "next_hop", "if_index", "type", "proto", "age", "next_hop_as",
            "metric1", "metric2", "metric3", "metric4", "metric5")]

    row = MIB_IPFORWARDROW()
    api = ctypes.WinDLL("iphlpapi")
    if api.GetBestRoute(w.DWORD(to_ipaddr("1.1.1.1")), w.DWORD(0), ctypes.byref(row)) != 0:
        return None
    if row.next_hop in (0, to_ipaddr("1.1.1.1")):
        return None
    return from_ipaddr(row.next_hop)


# ---------- the test run ----------

class Run:
    """Pings every target once a second, each in its own thread, until the time is up or stop()."""

    def __init__(self, targets: list[tuple[str, str]], seconds: int, events: queue.Queue) -> None:
        self.targets, self.seconds, self.events = targets, seconds, events
        self.stop_flag = threading.Event()
        self.threads = [threading.Thread(target=self._work, args=(i, host), daemon=True)
                        for i, (_name, host) in enumerate(targets)]

    def start(self) -> None:
        self.started = time.monotonic()
        for t in self.threads:
            t.start()

    def stop(self) -> None:
        self.stop_flag.set()

    def _work(self, i: int, host: str) -> None:
        try:
            ip = socket.gethostbyname(host)
        except (OSError, UnicodeError):
            self.events.put(("error", i, "address not found"))
            return
        try:
            pinger = Pinger()
        except OSError as e:
            self.events.put(("error", i, str(e)))
            return
        try:
            end = self.started + self.seconds if self.seconds else None
            while not self.stop_flag.is_set() and (end is None or time.monotonic() < end):
                t0 = time.monotonic()
                self.events.put(("ping", i, pinger.ping(ip)))
                self.stop_flag.wait(max(0.0, 1.0 - (time.monotonic() - t0)))
        finally:
            pinger.close()
            self.events.put(("done", i, None))


# ---------- window ----------

class App:
    BG, FG, DIM, BTN, FIELD = "#15171c", "#e8e8e8", "#8a8f99", "#2a2e36", "#1d2026"
    LEVEL = {"wait": "#8a8f99", "good": "#3ddc84", "warn": "#e0a030", "bad": "#ff5c5c"}
    COLS = ("Target", "Ping", "Lowest", "Highest", "Jitter", "Lost")

    def __init__(self, tk) -> None:
        self.tk = tk
        self.run: Run | None = None
        self.events: queue.Queue = queue.Queue()
        self.rows: list[tuple[str, Stats]] = []
        self.kinds: list[str] = []
        self.root = tk.Tk()
        self.root.title(f"Ping Check {__version__}")
        self.root.configure(bg=self.BG)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.report_callback_exception = report_error
        self._build()

    def _button(self, parent, text, cmd):
        return self.tk.Button(parent, text=text, command=cmd, bg=self.BTN, fg=self.FG,
                              activebackground="#3a3f4a", activeforeground=self.FG, relief="flat",
                              font=("Segoe UI", 9), padx=10)

    def _build(self) -> None:
        tk, r = self.tk, self.root
        tk.Label(r, text="Ping Check", bg=self.BG, fg=self.FG, font=("Segoe UI", 11, "bold")).pack(
            anchor="w", padx=14, pady=(12, 2))
        tk.Label(r, text="Finds out if lag comes from your Wi-Fi, your internet or the game server.",
                 bg=self.BG, fg=self.DIM, font=("Segoe UI", 8)).pack(anchor="w", padx=14)

        row = tk.Frame(r, bg=self.BG)
        row.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(row, text="Game server (optional)", bg=self.BG, fg=self.FG,
                 font=("Segoe UI", 9)).pack(side="left")
        self.host = tk.Entry(row, width=26, bg=self.FIELD, fg=self.FG, insertbackground=self.FG,
                             relief="flat", font=("Segoe UI", 9))
        self.host.pack(side="left", padx=8)
        row = tk.Frame(r, bg=self.BG)
        row.pack(fill="x", padx=14, pady=4)
        tk.Label(row, text="Test for", bg=self.BG, fg=self.FG, font=("Segoe UI", 9)).pack(side="left")
        self.duration = tk.StringVar(value="1 minute")
        m = tk.OptionMenu(row, self.duration, *DURATIONS)
        m.config(bg=self.BTN, fg=self.FG, activebackground="#3a3f4a", activeforeground=self.FG,
                 relief="flat", highlightthickness=0, font=("Segoe UI", 9), width=12)
        m["menu"].config(bg=self.BTN, fg=self.FG)
        m.pack(side="left", padx=8)
        self.go = self._button(row, "Start", self.toggle)
        self.go.pack(side="left")
        self.copy = self._button(row, "Copy results", self.copy_results)
        self.copy.pack(side="right")

        self.table = tk.Frame(r, bg=self.FIELD)
        self.table.pack(fill="x", padx=14, pady=8)
        self.verdict = tk.Label(r, text="Press Start. For the best answer, test while the lag happens.",
                                bg=self.BG, fg=self.LEVEL["wait"], font=("Segoe UI", 10, "bold"),
                                wraplength=470, justify="left")
        self.verdict.pack(anchor="w", padx=14, pady=(2, 4))
        self.timer = tk.Label(r, text="", bg=self.BG, fg=self.DIM, font=("Segoe UI", 8))
        self.timer.pack(anchor="w", padx=14, pady=(0, 12))
        self._draw_table([])

    def _draw_table(self, rows) -> None:
        for w in self.table.winfo_children():
            w.destroy()
        for j, head in enumerate(self.COLS):
            self.tk.Label(self.table, text=head, bg=self.FIELD, fg=self.DIM, font=("Segoe UI", 8, "bold"),
                          width=22 if j == 0 else 8, anchor="w").grid(row=0, column=j, padx=4, pady=3)
        self.cells = []
        for i, (name, _s) in enumerate(rows, start=1):
            line = []
            for j in range(len(self.COLS)):
                lab = self.tk.Label(self.table, text=name if j == 0 else "-", bg=self.FIELD, fg=self.FG,
                                    font=("Segoe UI", 9), width=22 if j == 0 else 8, anchor="w")
                lab.grid(row=i, column=j, padx=4, pady=2)
                line.append(lab)
            self.cells.append(line)

    def toggle(self) -> None:
        if self.run:
            self.run.stop()
            return
        targets: list[tuple[str, str]] = []
        self.kinds = []
        gw = router_ip()
        if gw:
            targets.append((f"Your router ({gw})", gw))
            self.kinds.append("router")
        for name, ip in PUBLIC:
            targets.append((name, ip))
            self.kinds.append("internet")
        raw = self.host.get()
        if raw.strip():
            host = clean_host(raw)
            if not host:
                self.verdict.config(text="That game server address doesn't look right. Use an IP like "
                                         "1.2.3.4 or a name like eu.example.com.", fg=self.LEVEL["warn"])
                return
            targets.append((f"Game server ({host})", host))
            self.kinds.append("game")
        self.rows = [(name, Stats()) for name, _h in targets]
        self.errors: dict[int, str] = {}
        self.running = len(targets)
        self._draw_table(self.rows)
        self.events = queue.Queue()
        self.run = Run(targets, DURATIONS[self.duration.get()], self.events)
        self.run.start()
        self.go.config(text="Stop")
        self.verdict.config(text="Testing...", fg=self.LEVEL["wait"])
        self.root.after(500, self._poll)

    def _by(self, kind: str) -> list[Stats]:
        return [s for (_n, s), k in zip(self.rows, self.kinds) if k == kind]

    def current_verdict(self) -> tuple[str, str]:
        router = (self._by("router") or [None])[0]
        game = (self._by("game") or [None])[0]
        if game is not None and self.kinds.index("game") in self.errors:
            game = None                         # its address was not found: no verdict about it
        return verdict(router, best(*self._by("internet")), game)

    def _poll(self) -> None:
        try:
            while True:
                kind, i, value = self.events.get_nowait()
                if kind == "ping":
                    self.rows[i][1].add(value)
                elif kind == "error":
                    self.errors[i] = value
                    self.cells[i][1].config(text=value, fg=self.LEVEL["warn"])
                    self.running -= 1
                elif kind == "done":
                    self.running -= 1
        except queue.Empty:
            pass
        for i, (_n, s) in enumerate(self.rows):
            if i in self.errors:
                continue
            vals = (fmt_ms(s.avg), fmt_ms(s.low), fmt_ms(s.high), fmt_ms(s.jitter), f"{s.loss:.0f}%")
            for j, v in enumerate(vals, start=1):
                self.cells[i][j].config(text=v)
        level, text = self.current_verdict()
        self.verdict.config(text=text, fg=self.LEVEL[level])
        if self.run:
            secs = int(time.monotonic() - self.run.started)
            total = self.run.seconds
            self.timer.config(text=f"{secs} s" + (f" of {total} s" if total else ""))
        if self.running > 0:
            self.root.after(500, self._poll)
        else:
            self.run = None
            self.go.config(text="Start")
            self.timer.config(text=self.timer.cget("text") + "  ·  done")

    def copy_results(self) -> None:
        if not self.rows:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(report(self.rows, self.current_verdict()))
        self.timer.config(text="Results copied. Paste them anywhere (Ctrl+V).")

    def quit(self) -> None:
        if self.run:
            self.run.stop()
        self.root.destroy()


def show_error(text: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(None, text, "Ping Check", 0x10)
    except Exception:
        print(text, file=sys.stderr)


def report_error(exc, val, tb) -> None:
    """Errors in a windowed .exe have nowhere to print, so show them instead of vanishing."""
    import traceback
    show_error("Something went wrong:\n\n" + "".join(traceback.format_exception(exc, val, tb))[-1500:])


def main() -> int:
    if sys.platform != "win32":
        print("Ping Check needs Windows.", file=sys.stderr)
        return 1
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    import tkinter as tk
    App(tk).root.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        report_error(*sys.exc_info())
        sys.exit(1)
