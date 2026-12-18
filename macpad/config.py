"""Kalıcı ayarlar (QSettings -> ~/Library/Preferences)."""
from PyQt6.QtCore import QSettings, QStandardPaths
import os

DEFAULTS = {
    "font_family": "Menlo",
    "font_size": 13,
    "tab_width": 4,
    "use_tabs": False,
    "autocomplete": True,
    "smart_highlight": True,
    "theme": "",
    "ui_style": "Modern",
    "icon_style": "Modern",
    "fold_style": "Ok",
    "accent_statusbar": True,
    "auto_close": True,
    "edge_column": 0,
    "caret_line": True,
    "caret_width": 2,
    "bookmark_margin": True,
    "fold_margin": True,
    "default_eol": "LF",
    "default_encoding": "UTF-8",
    "default_language": "Normal Metin",
    "ac_threshold": 3,
    "smart_match_case": True,
    "toolbar": True,
    "statusbar": True,
    "toolbar_big": False,
    "autosave_secs": 30,
    "shortcuts": "{}",
    "macros": "{}",
    "run_history": [],
    "workspace_dir": "",
    "dbl_click_close_tab": False,
    "plugins_enabled": True,
    "wrap": False,
    "show_ws": False,
    "show_eol": False,
    "indent_guides": True,
    "remember_session": True,
    "turkish_case": True,
    "always_on_top": False,
    "recent_files": [],
    "find_history": [],
    "replace_history": [],
    "fif_dirs": [],
    "fif_filters": ["*.*"],
}


class Config:
    def __init__(self):
        self._s = QSettings()

    def get(self, key):
        default = DEFAULTS.get(key)
        val = self._s.value(key, default)
        if isinstance(default, bool):
            if isinstance(val, str):
                return val.lower() in ("true", "1", "yes")
            return bool(val)
        if isinstance(default, int):
            try:
                return int(val)
            except (TypeError, ValueError):
                return default
        if isinstance(default, list):
            if val is None:
                return []
            if isinstance(val, str):
                return [val]
            return list(val)
        return val

    def set(self, key, value):
        self._s.setValue(key, value)

    def sync(self):
        self._s.sync()


def data_dir():
    path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        if os.stat(path).st_mode & 0o077:
            os.chmod(path, 0o700)  # yedekler kaydedilmemiş metin içerir: yalnızca kullanıcı
    except OSError:
        pass
    return path


def push_history(cfg, key, value, limit=20):
    if not value:
        return
    items = [v for v in cfg.get(key) if v != value]
    items.insert(0, value)
    cfg.set(key, items[:limit])
