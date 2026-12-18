"""Uygulama arayüzü (chrome) için modern stil: tema renklerinden QSS + QPalette üretir."""
import os

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication, QStyleFactory

from . import icons
from .config import data_dir

_native_style = None


def mix(a, b, t):
    ca, cb = QColor(a), QColor(b)
    r = ca.redF() + (cb.redF() - ca.redF()) * t
    g = ca.greenF() + (cb.greenF() - ca.greenF()) * t
    bl = ca.blueF() + (cb.blueF() - ca.blueF()) * t
    return QColor.fromRgbF(r, g, bl).name()


def rgba(c, alpha):
    q = QColor(c)
    return f"rgba({q.red()},{q.green()},{q.blue()},{alpha})"


def chrome_palette(t):
    paper, text, accent = t["paper"], t["text"], t["accent"]
    dark = t["dark"]
    if dark:
        window = mix(paper, "#000000", 0.22)
        surface = mix(paper, "#000000", 0.10)
    else:
        window = mix(paper, "#000000", 0.035)
        surface = mix(paper, text, 0.015)
    return {
        "dark": dark, "paper": paper, "text": text, "accent": accent,
        "window": window, "surface": surface,
        "hover": mix(window, text, 0.08),
        "pressed": mix(window, text, 0.14),
        "border": mix(window, text, 0.13 if not dark else 0.16),
        "dim": mix(text, window, 0.42),
        "faint": mix(text, window, 0.62),
        "sel": mix(paper, accent, 0.20 if not dark else 0.30),
        "scroll": mix(paper, text, 0.25 if not dark else 0.28),
        "scroll_hover": mix(paper, text, 0.42),
        "accent_text": "#FFFFFF" if QColor(accent).lightnessF() < 0.62 else "#111111",
        "tooltip_bg": mix(text, "#000000", 0.1) if not dark else mix(paper, "#FFFFFF", 0.12),
        "tooltip_fg": paper if not dark else text,
    }


def _icon_files(p):
    d = os.path.join(data_dir(), "style")
    os.makedirs(d, exist_ok=True)
    key = (p["dim"] + p["text"] + p["accent"]).replace("#", "")
    files = {}
    for name, color in (("close_x", p["faint"]), ("close_x_hover", p["text"]),
                        ("chevron", p["dim"]), ("check", p["accent_text"]), ("check_menu", p["text"]),
                        ("chevron_right", p["dim"])):
        path = os.path.join(d, f"{name}_{key}.svg")
        if not os.path.exists(path):
            icons.write_svg(path, name.replace("_hover", "").replace("_menu", "")
                            if name != "chevron_right" else name, color, p["accent"])
        files[name] = path.replace("\\", "/")
    return files


def build_qss(t, accent_statusbar=True):
    p = chrome_palette(t)
    f = _icon_files(p)
    sb_bg = p["accent"] if accent_statusbar else p["window"]
    sb_fg = p["accent_text"] if accent_statusbar else p["dim"]
    sb_hover = rgba("#FFFFFF", 0.18) if accent_statusbar else p["hover"]
    return f"""
QMainWindow, QDialog {{ background: {p['window']}; }}
QMainWindow::separator {{ background: {p['border']}; width: 1px; height: 1px; }}
QWidget {{ color: {p['text']}; }}
QLabel {{ background: transparent; }}

/* ---------- araç çubuğu ---------- */
QToolBar {{ background: {p['window']}; border: none; border-bottom: 1px solid {p['border']};
           padding: 4px 8px; spacing: 2px; }}
QToolBar::separator {{ background: {p['border']}; width: 1px; margin: 5px 7px; }}
QToolBar QToolButton {{ background: transparent; border: none; border-radius: 7px; padding: 5px; }}
QToolBar QToolButton:hover {{ background: {p['hover']}; }}
QToolBar QToolButton:pressed {{ background: {p['pressed']}; }}
QToolBar QToolButton:checked {{ background: {p['sel']}; }}
QToolBar QToolButton:disabled {{ background: transparent; }}

/* ---------- editör sekmeleri ---------- */
QTabWidget#EditorView::pane {{ border: none; border-top: 1px solid {p['border']}; top: -1px; }}
QTabWidget#EditorView > QTabBar {{ background: {p['window']}; }}
QTabBar {{ qproperty-drawBase: 0; background: {p['window']}; }}
QTabBar::tab {{ background: transparent; color: {p['dim']}; border: none;
               border-right: 1px solid {p['border']}; border-top: 2px solid transparent;
               padding: 7px 8px 7px 12px; min-width: 70px; max-width: 240px; }}
QTabBar::tab:hover:!selected {{ background: {p['hover']}; color: {p['text']}; }}
QTabBar::tab:selected {{ background: {p['paper']}; color: {p['text']}; border-top: 2px solid {p['accent']}; }}
QTabBar::close-button {{ image: url({f['close_x']}); subcontrol-position: right;
                        border-radius: 4px; margin: 1px 2px; padding: 1px; }}
QTabBar::close-button:hover {{ image: url({f['close_x_hover']}); background: {p['pressed']}; }}
QTabBar QToolButton {{ background: {p['window']}; border: none; border-left: 1px solid {p['border']}; }}
QTabWidget#EditorView QToolButton#NewTabButton {{ background: transparent; border: none; border-radius: 6px;
               font-size: 16px; color: {p['dim']}; padding: 0 8px; margin: 3px; }}
QTabWidget#EditorView QToolButton#NewTabButton:hover {{ background: {p['hover']}; color: {p['text']}; }}

/* diyaloglardaki sekme kutuları */
QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 8px; background: {p['surface']}; top: -1px; }}

/* ---------- durum çubuğu ---------- */
QStatusBar {{ background: {sb_bg}; color: {sb_fg}; border-top: 1px solid {p['border'] if not accent_statusbar else sb_bg}; min-height: 24px; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {sb_fg}; padding: 0 10px; }}
QStatusBar QToolButton {{ color: {sb_fg}; background: transparent; border: none; border-radius: 0;
                         padding: 2px 10px; }}
QStatusBar QToolButton:hover {{ background: {sb_hover}; }}
QStatusBar QToolButton::menu-indicator {{ image: none; width: 0; }}

/* ---------- paneller ---------- */
QDockWidget {{ color: {p['dim']}; titlebar-close-icon: url({f['close_x']}); }}
QDockWidget::title {{ background: {p['window']}; padding: 7px 10px; border-bottom: 1px solid {p['border']};
                     text-align: left; }}
QDockWidget::close-button, QDockWidget::float-button {{ border: none; background: transparent;
                     border-radius: 4px; padding: 2px; }}
QDockWidget::close-button:hover, QDockWidget::float-button:hover {{ background: {p['hover']}; }}
QDockWidget > QWidget {{ background: {p['surface']}; }}

QTreeView, QTreeWidget, QListWidget, QListView, QTableWidget, QTableView, QPlainTextEdit#Output {{
    background: {p['surface']}; border: none; outline: 0; selection-background-color: {p['sel']};
    selection-color: {p['text']}; alternate-background-color: {p['window']}; }}
QDialog QTreeView, QDialog QListWidget, QDialog QTableWidget, QDialog QPlainTextEdit {{
    border: 1px solid {p['border']}; border-radius: 8px; background: {p['paper']}; }}
QTreeView::item, QListWidget::item, QListView::item {{ padding: 3px 4px; border-radius: 5px; }}
QTreeView::item:hover, QListWidget::item:hover, QListView::item:hover {{ background: {p['hover']}; }}
QTreeView::item:selected, QListWidget::item:selected, QListView::item:selected {{
    background: {p['sel']}; color: {p['text']}; }}
QTreeView::branch {{ background: transparent; }}
QTreeView::branch:has-children:!has-siblings:closed, QTreeView::branch:closed:has-children:has-siblings {{
    image: url({f['chevron_right']}); }}
QTreeView::branch:open:has-children:!has-siblings, QTreeView::branch:open:has-children:has-siblings {{
    image: url({f['chevron']}); }}
QHeaderView::section {{ background: {p['window']}; color: {p['dim']}; border: none;
                       border-bottom: 1px solid {p['border']}; padding: 5px 8px; }}
QTableWidget {{ gridline-color: {p['border']}; }}

/* ---------- giriş alanları ---------- */
QLineEdit, QComboBox, QSpinBox, QKeySequenceEdit, QFontComboBox {{
    background: {p['paper']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 7px;
    padding: 5px 8px; selection-background-color: {p['accent']}; selection-color: {p['accent_text']};
    min-height: 18px; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: {p['faint']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QKeySequenceEdit:focus {{ border: 1px solid {p['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({f['chevron']}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px;
    padding: 4px; outline: 0; selection-background-color: {p['accent']}; selection-color: {p['accent_text']}; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 16px; background: transparent; }}

QPushButton {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 7px;
              padding: 5px 16px; min-height: 18px; }}
QPushButton:hover {{ background: {p['hover']}; }}
QPushButton:pressed {{ background: {p['pressed']}; }}
QPushButton:default {{ background: {p['accent']}; color: {p['accent_text']}; border: 1px solid {p['accent']}; }}
QPushButton:default:hover {{ background: {mix(p['accent'], '#FFFFFF', 0.12)}; }}
QPushButton:disabled {{ color: {p['faint']}; background: {p['window']}; }}
QDockWidget QToolButton, QDialog QToolButton, QWidget#FindBar QToolButton {{
    background: transparent; border: none; border-radius: 6px; padding: 3px 6px; }}
QDockWidget QToolButton:hover, QDialog QToolButton:hover, QWidget#FindBar QToolButton:hover {{
    background: {p['hover']}; }}
QDockWidget QToolButton:checked {{ background: {p['sel']}; }}

QCheckBox, QRadioButton {{ spacing: 7px; background: transparent; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {p['faint']};
    background: {p['paper']}; border-radius: 4px; }}
QRadioButton::indicator {{ width: 13px; height: 13px; border: 1px solid {p['faint']};
    background: {p['paper']}; border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {p['accent']}; }}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; image: url({f['check']}); }}
QRadioButton::indicator:checked {{ width: 5px; height: 5px; background: {p['paper']};
    border: 5px solid {p['accent']}; border-radius: 8px; }}

QGroupBox {{ border: 1px solid {p['border']}; border-radius: 10px; margin-top: 16px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 5px; color: {p['dim']}; }}

/* ---------- menüler ---------- */
QMenu {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 9px; padding: 5px; }}
QMenu::item {{ padding: 5px 26px 5px 22px; border-radius: 5px; background: transparent; }}
QMenu::item:selected {{ background: {p['accent']}; color: {p['accent_text']}; }}
QMenu::item:disabled {{ color: {p['faint']}; }}
QMenu::separator {{ height: 1px; background: {p['border']}; margin: 4px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 4px; }}
QMenu::indicator:checked {{ image: url({f['check_menu']}); }}
QMenuBar {{ background: {p['window']}; border-bottom: 1px solid {p['border']}; }}
QMenuBar::item {{ padding: 4px 10px; border-radius: 5px; background: transparent; }}
QMenuBar::item:selected {{ background: {p['hover']}; }}

/* ---------- kaydırma çubukları ---------- */
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; border: none; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; border: none; }}
QScrollBar::handle:vertical {{ background: {p['scroll']}; border-radius: 4px; min-height: 36px; margin: 2px 3px; }}
QScrollBar::handle:horizontal {{ background: {p['scroll']}; border-radius: 4px; min-width: 36px; margin: 3px 2px; }}
QScrollBar::handle:hover {{ background: {p['scroll_hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QAbstractScrollArea::corner {{ background: transparent; border: none; }}

QSplitter::handle {{ background: {p['border']}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}

QToolTip {{ background: {p['tooltip_bg']}; color: {p['tooltip_fg']}; border: none; padding: 5px 9px;
           border-radius: 6px; }}

QWidget#FindBar {{ background: {p['window']}; border-top: 1px solid {p['border']}; }}
QPlainTextEdit#Output {{ background: {p['paper']}; padding: 4px; }}
"""


def palette_for(t):
    p = chrome_palette(t)
    pal = QPalette()
    C = QPalette.ColorRole
    pal.setColor(C.Window, QColor(p["window"]))
    pal.setColor(C.WindowText, QColor(p["text"]))
    pal.setColor(C.Base, QColor(p["paper"]))
    pal.setColor(C.AlternateBase, QColor(p["surface"]))
    pal.setColor(C.Text, QColor(p["text"]))
    pal.setColor(C.Button, QColor(p["surface"]))
    pal.setColor(C.ButtonText, QColor(p["text"]))
    pal.setColor(C.Highlight, QColor(p["accent"]))
    pal.setColor(C.HighlightedText, QColor(p["accent_text"]))
    pal.setColor(C.ToolTipBase, QColor(p["tooltip_bg"]))
    pal.setColor(C.ToolTipText, QColor(p["tooltip_fg"]))
    pal.setColor(C.PlaceholderText, QColor(p["faint"]))
    pal.setColor(C.Link, QColor(p["accent"]))
    pal.setColor(C.Mid, QColor(p["border"]))
    pal.setColor(C.Midlight, QColor(p["hover"]))
    pal.setColor(C.Dark, QColor(p["pressed"]))
    for role in (C.Text, C.WindowText, C.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(p["faint"]))
    return pal


def apply(app: QApplication, t, mode="Modern", accent_statusbar=True):
    global _native_style
    if _native_style is None:
        _native_style = app.style().name()
    if mode == "Modern":
        if "Fusion" in QStyleFactory.keys() and app.style().name().lower() != "fusion":
            app.setStyle("Fusion")
        app.setPalette(palette_for(t))
        app.setStyleSheet(build_qss(t, accent_statusbar))
    else:
        if _native_style and app.style().name() != _native_style:
            app.setStyle(_native_style)
        app.setPalette(app.style().standardPalette())
        app.setStyleSheet("")
    return chrome_palette(t)
