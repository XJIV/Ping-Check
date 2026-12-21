"""Windows helpers: dark title bar, single instance, hotkeys, start with Windows."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import winreg

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY = 0x0312
ERROR_ALREADY_EXISTS = 183
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [ctypes.wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
_user32.RegisterHotKey.restype = ctypes.wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = ctypes.wintypes.BOOL
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.wintypes.BOOL, ctypes.wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = ctypes.wintypes.HANDLE

_mutexes: dict[str, int] = {}


def single_instance(name: str) -> bool:
    """True if this is the first instance with this mutex name. The handle stays open."""
    if name in _mutexes:
        return False
    ctypes.set_last_error(0)
    handle = _kernel32.CreateMutexW(None, False, name)
    err = ctypes.get_last_error()
    if handle:
        _mutexes[name] = handle
    return not (err == ERROR_ALREADY_EXISTS)


def dark_title_bar(hwnd: int) -> None:
    """Ask Windows for a dark title bar. Any failure is ignored."""
    try:
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.wintypes.HWND(int(hwnd)), 20, ctypes.byref(value), 4)
    except Exception:
        pass


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, owner: "Hotkeys"):
        super().__init__()
        self._owner = owner

    def nativeEventFilter(self, event_type, message):
        try:
            if bytes(event_type) == b"windows_generic_MSG" or str(event_type) == "windows_generic_MSG":
                addr = message if isinstance(message, int) else int(message)
                msg = ctypes.wintypes.MSG.from_address(addr)
                if msg.message == WM_HOTKEY and not msg.hWnd and msg.wParam in self._owner._ids:
                    self._owner.pressed.emit(int(msg.wParam))
                    return True, 0
        except Exception:
            pass
        return False, 0


class Hotkeys(QObject):
    """Global hotkeys registered on the GUI thread (RegisterHotKey with no window).

    WM_HOTKEY arrives in the thread's queue and is read by a native event filter
    installed on the QCoreApplication. A key another program already holds makes
    register() return False; nothing is stolen.
    """

    pressed = Signal(int)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._ids: set[int] = set()
        self._filter = _HotkeyFilter(self)
        self._installed = False
        self._closed = False

    def register(self, id: int, mods: int, vk: int) -> bool:
        if self._closed or id in self._ids:
            return False
        if not self._installed:
            app = QCoreApplication.instance()
            if app is None:
                raise RuntimeError("create QApplication first")
            app.installNativeEventFilter(self._filter)
            self._installed = True
        if _user32.RegisterHotKey(None, id, mods | MOD_NOREPEAT, vk):
            self._ids.add(id)
            return True
        return False

    def unregister(self, id: int) -> None:
        if id in self._ids:
            _user32.UnregisterHotKey(None, id)
            self._ids.discard(id)

    def close(self) -> None:
        self._closed = True
        for i in list(self._ids):
            self.unregister(i)
        app = QCoreApplication.instance()
        if app is not None and self._installed:
            app.removeNativeEventFilter(self._filter)
            self._installed = False


def start_with_windows(name: str, command: str | None, root: str | None = None) -> None:
    """Write (command) or remove (None) the HKCU Run value `name`. `root` is for tests."""
    if root is not None and not root.strip():
        raise ValueError("root must not be empty")
    path = root if root is not None else RUN_KEY
    if command is None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
        except OSError:
            pass
        return
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command)
