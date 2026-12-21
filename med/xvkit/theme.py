"""Colour constants for the two themes."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Theme:
    bg: str
    panel: str
    text: str
    dim: str
    border: str
    red: str
    art_brightness: float


PHOSPHOR = Theme("#010201", "#000100", "#5fe6b0", "#2f8f6c", "#123a2d", "#ff2a40", 1.0)
VOID = Theme("#000000", "#000000", "#48c996", "#2a8462", "#0b2a20", "#e0283b", 0.72)

THEMES: dict[str, Theme] = {"PHOSPHOR": PHOSPHOR, "VOID": VOID}


HEADING_FAMILY = "VT323"
BODY_FAMILY = "IBM Plex Mono"
_fonts_loaded = False


def fonts_dir() -> Path:
    """Folder with the bundled fonts, also when frozen by PyInstaller."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        frozen = Path(meipass) / "xvkit" / "fonts"
        if frozen.is_dir():
            return frozen
    return Path(__file__).parent / "fonts"


def load_fonts() -> tuple[str, str]:
    """Register the bundled fonts with Qt. Returns (heading family, body family)."""
    global _fonts_loaded
    if _fonts_loaded:
        return HEADING_FAMILY, BODY_FAMILY
    from PySide6.QtGui import QFontDatabase, QGuiApplication

    if QGuiApplication.instance() is None:  # Qt crashes if fonts are added before the app exists
        return HEADING_FAMILY, BODY_FAMILY
    ids = [QFontDatabase.addApplicationFont(str(fonts_dir() / name))
           for name in ("VT323-Regular.ttf", "IBMPlexMono-Regular.ttf", "IBMPlexMono-Medium.ttf")]
    _fonts_loaded = all(i >= 0 for i in ids)  # stays False before the QGuiApplication exists
    return HEADING_FAMILY, BODY_FAMILY


def build_qss(theme: Theme) -> str:
    """Application style sheet. Only the theme's own colours, square corners, no effects."""
    t = theme
    h, b = HEADING_FAMILY, BODY_FAMILY
    return f"""
* {{ font-family: "{b}", "Consolas", monospace; font-size: 13px; }}
QWidget {{ background: {t.bg}; color: {t.text}; selection-background-color: {t.text}; selection-color: {t.bg}; }}
QMainWindow, QDialog {{ background: {t.bg}; }}
QLabel {{ background: transparent; }}
QLabel[dim="true"] {{ color: {t.dim}; }}
QLabel[alert="true"] {{ color: {t.red}; }}
QLabel[heading="true"] {{ font-family: "{h}", monospace; font-size: 30px; }}
QLabel[status="true"] {{ font-family: "{h}", monospace; font-size: 22px; letter-spacing: 1px; }}
QLabel[bankName="true"] {{ font-family: "{h}", monospace; font-size: 20px; color: {t.dim}; }}
QLabel[bankItem="true"] {{ font-family: "{h}", monospace; font-size: 24px; padding: 0 8px; }}
QLabel[bankItem="true"][inverted="true"] {{ background: {t.text}; color: {t.bg}; }}
QLabel[hint="true"] {{ color: {t.dim}; border: 1px solid {t.border}; padding: 4px 8px; }}
QFrame[panel="true"] {{ background: {t.panel}; border: 1px solid {t.border}; border-radius: 0px; }}
QFrame[panel="true"] QLabel {{ border: none; }}
QFrame[tabs="true"] {{ border: 1px solid {t.text}; padding: 0px; }}
QPushButton {{ background: transparent; color: {t.text}; border: 1px solid {t.border}; border-radius: 0px; padding: 2px 10px; min-height: 22px; }}
QPushButton:hover {{ border: 1px solid {t.text}; }}
QPushButton:focus {{ border: 1px solid {t.text}; }}
QPushButton:pressed {{ background: {t.text}; color: {t.bg}; }}
QPushButton:disabled {{ color: {t.dim}; border: 1px solid {t.border}; }}
QPushButton[alert="true"] {{ color: {t.red}; }}
QPushButton[tab="true"] {{ font-family: "{h}", monospace; font-size: 26px; border: none; min-height: 40px; padding: 0 8px; }}
QPushButton[tab="true"]:checked {{ background: {t.text}; color: {t.bg}; }}
QPushButton[step="true"] {{ padding: 0px; min-width: 28px; min-height: 26px; }}
QPushButton[heading="true"] {{ font-family: "{h}", monospace; font-size: 20px; }}
QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 12px; height: 12px; border: 1px solid {t.text}; background: {t.bg}; }}
QCheckBox::indicator:checked {{ background: {t.text}; }}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{ background: {t.panel}; color: {t.text}; border: 1px solid {t.border}; border-radius: 0px; padding: 2px 4px; }}
QPlainTextEdit[log="true"] {{ color: {t.dim}; font-size: 11px; }}
QComboBox QAbstractItemView {{ background: {t.panel}; color: {t.text}; border: 1px solid {t.border}; selection-background-color: {t.text}; selection-color: {t.bg}; }}
QSlider::groove:horizontal {{ height: 2px; background: {t.border}; }}
QSlider::handle:horizontal {{ width: 8px; height: 14px; margin: -6px 0; background: {t.text}; border-radius: 0px; }}
QScrollBar:vertical {{ background: {t.bg}; width: 10px; border: none; }}
QScrollBar::handle:vertical {{ background: {t.border}; min-height: 20px; border-radius: 0px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; }}
QToolTip {{ background: {t.panel}; color: {t.text}; border: 1px solid {t.text}; padding: 2px 4px; }}
QMenu {{ background: {t.panel}; color: {t.text}; border: 1px solid {t.border}; }}
QMenu::item:selected {{ background: {t.text}; color: {t.bg}; }}
"""
