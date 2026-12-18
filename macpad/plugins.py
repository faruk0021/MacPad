"""Basit Python eklenti sistemi.

Eklentiler: ~/Library/Application Support/Cihan/MacPad/plugins/*.py
Her eklenti şunları tanımlar:
    PLUGIN_NAME = "Eklentim"
    def register(api): api.add_command("Komut adı", fonksiyon, "Ctrl+Alt+K")
"""
import importlib.util
import os
import traceback

from PyQt6.QtGui import QAction, QKeySequence

from . import msgbox
from .config import data_dir

EXAMPLE = '''"""Örnek MacPad eklentisi — bu dosyayı kopyalayıp kendi eklentinizi yazabilirsiniz."""
import datetime

PLUGIN_NAME = "Örnek Eklenti"


def register(api):
    api.add_command("Seçimi ters çevir", lambda: api.replace_selection(api.selected_text()[::-1]))
    api.add_command("Kelime sayısı", lambda: api.message(
        f"Kelime: {len(api.text().split())}   Karakter: {len(api.text())}"))
    api.add_command("ISO zaman damgası ekle",
                    lambda: api.insert(datetime.datetime.now().isoformat(timespec="seconds")))
    api.add_command("Satırları numaralandır", lambda: api.set_text(
        "\\n".join(f"{i + 1}. {s}" for i, s in enumerate(api.text().split("\\n")))))
'''


class PluginAPI:
    def __init__(self, window, menu, name):
        self._win = window
        self._menu = menu
        self.name = name

    # -- menü
    def add_command(self, title, callback, shortcut=None):
        a = QAction(title, self._win)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))

        def run():
            try:
                callback()
            except Exception as e:  # noqa: BLE001
                msgbox.warning(self._win, self.name, f"Eklenti hatası:\n{e}")
        a.triggered.connect(run)
        self._menu.addAction(a)
        return a

    # -- editör erişimi
    def editor(self):
        return self._win.current_editor()

    def text(self):
        ed = self.editor()
        return ed.text() if ed else ""

    def set_text(self, text):
        ed = self.editor()
        if ed:
            ed.beginUndoAction()
            ed.selectAll()
            ed.replaceSelectedText(text)
            ed.endUndoAction()

    def selected_text(self):
        ed = self.editor()
        return ed.selectedText() if ed else ""

    def replace_selection(self, text):
        ed = self.editor()
        if ed:
            ed.replaceSelectedText(text)

    def insert(self, text):
        ed = self.editor()
        if ed:
            ed.removeSelectedText()
            line, idx = ed.getCursorPosition()
            ed.insert(text)
            ed.setCursorPosition(line, idx + len(text))

    def file_path(self):
        ed = self.editor()
        return ed.file_path if ed else None

    def new_document(self, text="", language=None):
        ed = self._win.new_tab()
        ed.setText(text)
        if language:
            ed.set_language(language)
        return ed

    def open_file(self, path):
        return self._win.open_file(path)

    def message(self, text):
        msgbox.information(self._win, self.name, text)

    def status(self, text, ms=4000):
        self._win.statusBar().showMessage(text, ms)


def plugins_dir():
    d = os.path.join(data_dir(), "plugins")
    os.makedirs(d, mode=0o700, exist_ok=True)
    example = os.path.join(d, "ornek_eklenti.py")
    marker = os.path.join(d, ".ornek_yazildi")
    if not os.path.exists(marker):
        fd = os.open(example, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(EXAMPLE)
        open(marker, "w").close()
    return d


def _is_trusted(path):
    """Eklenti yalnızca kullanıcıya aitse ve başkaları yazamıyorsa yüklenir."""
    try:
        st = os.lstat(path)
    except OSError:
        return False, "okunamadı"
    if not os.path.isfile(path) or os.path.islink(path):
        return False, "sembolik bağlantı / normal dosya değil"
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        return False, "dosya size ait değil"
    if st.st_mode & 0o022:
        return False, "grup/başkaları yazabiliyor (chmod 600 önerilir)"
    dst = os.stat(os.path.dirname(path))
    if dst.st_mode & 0o022:
        return False, "eklenti klasörüne başkaları yazabiliyor"
    return True, ""


def load_plugins(window, parent_menu):
    """Eklentileri yükler; (yüklenen, hatalar) döndürür."""
    loaded, errors = [], []
    if not window.cfg.get("plugins_enabled"):
        return loaded, errors
    d = plugins_dir()
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        path = os.path.join(d, fn)
        ok, why = _is_trusted(path)
        if not ok:
            errors.append(f"{fn}: güvenlik nedeniyle yüklenmedi — {why}")
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"macpad_plugin_{fn[:-3]}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            name = getattr(mod, "PLUGIN_NAME", fn[:-3])
            menu = parent_menu.addMenu(name)
            mod.register(PluginAPI(window, menu, name))
            loaded.append(name)
        except Exception:  # noqa: BLE001
            errors.append(f"{fn}:\n{traceback.format_exc(limit=3)}")
    return loaded, errors
